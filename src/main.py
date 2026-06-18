"""CLI 入口: 串联所有模块,实现 1Hz 状态刷新。

用法:
    python -m src.main [--no-color] [--interval 1.0]

设计: 后台线程读日志喂状态机,主线程按固定频率渲染当前状态。
渲染与事件读取解耦,因此即使 AI 空闲(无新事件)也能持续 1Hz 刷新。
"""
import argparse
import sys
import threading
import time

from .detector import Detector
from .log_source import LogFileSource
from .renderer import AnsiRenderer
from .state_machine import StateMachine


def _consume_events(
    source: LogFileSource, state_machine: StateMachine, lock: threading.Lock
) -> None:
    """后台线程: 持续读取日志事件并喂入状态机。"""
    for raw_event in source.start():
        with lock:
            state_machine.feed(raw_event)


def main() -> int:
    parser = argparse.ArgumentParser(description="TRAE AI 状态监控")
    parser.add_argument("--no-color", action="store_true", help="禁用颜色输出")
    parser.add_argument(
        "--interval", type=float, default=1.0, help="刷新间隔(秒),默认 1.0(1Hz)"
    )
    parser.add_argument(
        "--max-seconds", type=float, default=0,
        help="运行指定秒数后自动退出(0=持续运行,主要用于测试)",
    )
    parser.add_argument(
        "--multi", action="store_true",
        help="多实例模式:同时监控所有产品(TRAE + TRAE-CN),多行显示"
    )
    args = parser.parse_args()

    # 1. 探测实例
    detector = Detector()
    if args.multi:
        instances = detector.detect_all()
        if not instances:
            print("[错误] 未发现任何 TRAE 实例", file=sys.stderr)
            return 1
        print(f"[启动] 多实例模式,监控 {len(instances)} 个产品:")
        for inst in instances:
            print(f"       - {inst.product} @ {inst.user_data_root}")
    else:
        instance = detector.detect(prefer_foreground=True)
        if instance is None:
            print("[错误] 未发现任何 TRAE 实例", file=sys.stderr)
            return 1
        instances = [instance]
        print(f"[启动] 监控 {instance.product} @ {instance.user_data_root}")

    print(f"       刷新间隔: {args.interval}s, 颜色: {'关闭' if args.no_color else '开启'}")
    print("       Ctrl+C 退出\n")

    # 2. 为每个实例创建 source + state_machine
    sources: dict[str, LogFileSource] = {}
    state_machines: dict[str, StateMachine] = {}
    locks: dict[str, threading.Lock] = {}

    for inst in instances:
        sources[inst.product] = LogFileSource(inst)
        state_machines[inst.product] = StateMachine()
        locks[inst.product] = threading.Lock()

    # 3. 后台线程读日志(每个实例一个线程)
    workers = []
    for inst in instances:
        worker = threading.Thread(
            target=_consume_events,
            args=(sources[inst.product], state_machines[inst.product], locks[inst.product]),
            daemon=True
        )
        worker.start()
        workers.append(worker)

    # 4. 主线程: 固定频率渲染
    renderer = AnsiRenderer(no_color=args.no_color)
    start_time = time.monotonic()
    try:
        while True:
            if args.multi:
                # 多实例模式: 收集所有状态
                current_states = {}
                instances_map = {}
                for inst in instances:
                    with locks[inst.product]:
                        current_states[inst.product] = state_machines[inst.product].current()
                    instances_map[inst.product] = inst
                renderer.render_all(current_states, instances_map)
            else:
                # 单实例模式(向后兼容)
                with locks[instances[0].product]:
                    current = state_machines[instances[0].product].current()
                renderer.render(current, instances[0])

            time.sleep(args.interval)

            # 可选: 测试用自动退出
            if args.max_seconds > 0:
                if time.monotonic() - start_time >= args.max_seconds:
                    break
    except KeyboardInterrupt:
        pass
    finally:
        for src in sources.values():
            src.stop()
        print("\n[退出] 已停止监控。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
