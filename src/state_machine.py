"""StateMachine: 将 RawEvent 聚合为 IDLE / WORKING / OTHER 三态。"""
from datetime import datetime

from .models import RawEvent, StateEvent

# 原始事件类型 -> (状态, 标签)
_TRANSITIONS: dict[str, tuple[str, str]] = {
    "RUN": ("WORKING", ""),
    "FINISH": ("IDLE", ""),
    "STOP": ("OTHER", "取消中"),
    "CONFIRM_NEEDED": ("OTHER", "等待确认"),
    "ERROR": ("OTHER", "错误"),
}


class StateMachine:
    """根据原始事件序列维护当前 AI 状态。

    v1 模式推断简化: WORKING 时统一标记为 AGENT(大部分状态事件来自
    agent 执行链路);CHAT/SOLO 的精细区分留待 v2。
    """

    def __init__(self) -> None:
        self._current = StateEvent(
            status="IDLE", label="", timestamp=datetime.now(), mode=None
        )

    def current(self) -> StateEvent:
        """返回当前状态。"""
        return self._current

    def set_state(
        self, status: str, label: str = "", mode: str | None = None
    ) -> None:
        """外部直接覆盖当前状态。

        用于数据源不可用等无法由 RawEvent 推断的情形,
        例如未发现 CLI 会话日志时设为 OTHER · 未发现数据源。
        """
        self._current = StateEvent(
            status=status, label=label, timestamp=datetime.now(), mode=mode
        )

    def feed(self, event: RawEvent) -> StateEvent | None:
        """喂入一个原始事件。

        Returns:
            若状态(status 或 label)发生变化,返回新状态;否则 None。
        """
        mapping = _TRANSITIONS.get(event.event_type)
        if mapping is None:
            return None

        status, label = mapping
        mode = "AGENT" if status == "WORKING" else self._current.mode

        changed = status != self._current.status or label != self._current.label
        self._current = StateEvent(
            status=status,
            label=label,
            timestamp=event.timestamp,
            mode=mode,
        )
        return self._current if changed else None
