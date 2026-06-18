"""核心链路集成测试: Detector + LogFileSource。

用法:
    python test_core_chain.py            # 持续监听(Ctrl+C 退出)
    python test_core_chain.py --seconds 15   # 监听 15 秒后退出
"""
import argparse
import sys
import threading
import time

from src.detector import Detector
from src.log_source import LogFileSource


def main() -> int:
    parser = argparse.ArgumentParser(description="TRAE 核心链路测试")
    parser.add_argument("--seconds", type=int, default=0,
                        help="监听秒数,0 表示持续直到 Ctrl+C")
    args = parser.parse_args()

    # 1. 探测实例(不强制前台,因为 AI 可能在后台工作)
    instance = Detector().detect(prefer_foreground=True)
    if instance is None:
        print("[X] 未发现任何 TRAE 实例")
        return 1

    src_desc = "前台窗口" if instance.window_title else "最近活跃实例"
    print(f"[OK] 检测到: {instance.product}  ({src_desc})")
    print(f"     数据目录: {instance.user_data_root}")
    if instance.window_title:
        print(f"     窗口标题: {instance.window_title}")

    # 2. 启动日志源
    source = LogFileSource(instance)
    print("\n开始监听状态事件 (Ctrl+C 退出)...\n")

    # 可选: 定时停止
    if args.seconds > 0:
        threading.Timer(args.seconds, source.stop).start()

    count = 0
    try:
        for event in source.start():
            count += 1
            ts = event.timestamp.strftime("%H:%M:%S")
            print(f"  [{ts}] {event.event_type:15s} | {event.raw_line[:70]}")
    except KeyboardInterrupt:
        source.stop()
        print("\n已停止。")

    print(f"\n共捕获 {count} 个事件。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
