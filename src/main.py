"""CLI 入口: 固定四行监控 Agent 工具状态。"""
import argparse
import sys
import time

from .cli_source import CliMonitor
from .monitors import create_trae_monitors
from .renderer import AnsiRenderer


AGENT_ORDER = ["TRAE", "TRAE-CN", "CODEX-CLI", "CLAUDE-CLI"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Agent 工具状态监控")
    parser.add_argument("--no-color", action="store_true", help="禁用颜色输出")
    parser.add_argument(
        "--interval", type=float, default=1.0, help="刷新间隔(秒),默认 1.0(1Hz)"
    )
    parser.add_argument(
        "--max-seconds",
        type=float,
        default=0,
        help="运行指定秒数后自动退出(0=持续运行,主要用于测试)",
    )
    args = parser.parse_args()

    monitors = [
        *create_trae_monitors(),
        CliMonitor("CODEX-CLI", poll_interval=args.interval),
        CliMonitor("CLAUDE-CLI", poll_interval=args.interval),
    ]

    for monitor in monitors:
        monitor.start()

    print("[启动] 固定四行监控: TRAE / TRAE-CN / CODEX-CLI / CLAUDE-CLI")
    print(f"       刷新间隔: {args.interval}s, 颜色: {'关闭' if args.no_color else '开启'}")
    print("       Ctrl+C 退出\n")

    renderer = AnsiRenderer(no_color=args.no_color)
    start_time = time.monotonic()
    try:
        while True:
            states = {monitor.name: monitor.current() for monitor in monitors}
            renderer.render_all(states, order=AGENT_ORDER)

            time.sleep(args.interval)
            if args.max_seconds > 0 and time.monotonic() - start_time >= args.max_seconds:
                break
    except KeyboardInterrupt:
        pass
    finally:
        for monitor in monitors:
            monitor.stop()
        print("\n[退出] 已停止监控。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
