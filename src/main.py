"""CLI 入口: 终端四行 + Tkinter 悬浮面板双显监控 Agent 工具状态。"""
import argparse
import sys
import time
from pathlib import Path

from .cli_source import CliMonitor
from .floating_panel import FloatingPanel
from .mock_source import AGENT_ORDER, MockStateProvider
from .monitors import create_trae_monitors
from .renderer import AnsiRenderer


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
    parser.add_argument(
        "--mock", action="store_true", help="使用循环模拟状态,不连接真实监控"
    )
    args = parser.parse_args()

    # 打包为 EXE 后 sys.frozen 为 True，__file__ 指向临时解压目录；
    # 改用 sys.executable 的父目录，确保 config/ 始终写在 EXE 旁边。
    if getattr(sys, "frozen", False):
        project_root = Path(sys.executable).resolve().parent
    else:
        project_root = Path(__file__).resolve().parent.parent

    if args.mock:
        provider = MockStateProvider()
        monitors: list = []
    else:
        provider = None
        monitors = [
            *create_trae_monitors(),
            CliMonitor("CODEX-CLI", poll_interval=args.interval),
            CliMonitor("CLAUDE-CLI", poll_interval=args.interval),
        ]

    for monitor in monitors:
        monitor.start()

    print("[启动] 固定四行监控: TRAE / TRAE-CN / CODEX-CLI / CLAUDE-CLI")
    print(f"       刷新间隔: {args.interval}s, 颜色: {'关闭' if args.no_color else '开启'}")
    if args.mock:
        print("       模式: Mock 模拟")
    print("       Ctrl+C 或右键悬浮面板退出\n")

    renderer = AnsiRenderer(no_color=args.no_color)
    panel = FloatingPanel(
        order=AGENT_ORDER,
        on_exit=lambda: None,  # 清理逻辑在 mainloop 之后统一处理
        project_root=project_root,
    )
    panel.start()

    start_time = time.monotonic()

    def tick() -> None:
        # 收集状态
        if args.mock:
            states = provider.current_states()
        else:
            states = {m.name: m.current() for m in monitors}

        # 终端渲染
        renderer.render_all(states, order=AGENT_ORDER)

        # 悬浮面板更新
        panel.update_states(states)

        # 检查最大运行时间
        if args.max_seconds > 0 and time.monotonic() - start_time >= args.max_seconds:
            panel.save_position()
            panel.stop()
            return

        # 调度下一次刷新
        panel.after(int(args.interval * 1000), tick)

    # 启动首次刷新
    panel.after(0, tick)

    try:
        panel.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        for monitor in monitors:
            monitor.stop()
        panel.save_position()
        print("\n[退出] 已停止监控。")

    return 0


if __name__ == "__main__":
    sys.exit(main())