"""Mock 状态源：为 --mock 提供循环变化的四类 Agent 状态。"""
import time
from datetime import datetime

from .models import StateEvent

AGENT_ORDER = ["TRAE", "TRAE-CN", "CODEX-CLI", "CLAUDE-CLI"]

# 循环状态序列：每个工具依次经过 IDLE -> WORKING -> OTHER -> ...
_CYCLE_STATES = [
    ("IDLE", ""),
    ("WORKING", ""),
    ("OTHER", "等待确认"),
    ("WORKING", ""),
    ("IDLE", ""),
    ("OTHER", "未发现数据源"),
]


class MockStateProvider:
    """Mock 模式：循环变化四类 Agent 状态，不启动真实监控。"""

    def __init__(self):
        self._start_time = time.monotonic()

    def current_states(self) -> dict[str, StateEvent]:
        """返回当前周期四类 Agent 的状态快照。"""
        # 用时间偏移让四个工具的状态错开
        t = int(time.monotonic() - self._start_time)
        states: dict[str, StateEvent] = {}
        for i, name in enumerate(AGENT_ORDER):
            idx = (t + i * 2) % len(_CYCLE_STATES)
            status, label = _CYCLE_STATES[idx]
            states[name] = StateEvent(
                status=status,
                label=label,
                timestamp=datetime.now(),
            )
        return states