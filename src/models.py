"""核心数据模型定义。"""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class TraeInstance:
    """一个 TRAE / TRAE-CN 实例。"""

    product: str  # "TRAE" | "TRAE-CN"
    user_data_root: Path  # 例: C:\Users\xxx\AppData\Roaming\Trae
    process_id: int | None = None
    window_title: str | None = None


@dataclass
class RawEvent:
    """从日志中解析出的一条原始状态事件。"""

    timestamp: datetime
    event_type: str  # "RUN" | "FINISH" | "STOP" | "CONFIRM_NEEDED" | "ERROR"
    raw_line: str  # 原始日志行(已截断)
    metadata: dict = field(default_factory=dict)  # session_id / task_id 等


@dataclass
class StateEvent:
    """聚合后的 AI 状态。"""

    status: str  # "IDLE" | "WORKING" | "OTHER"
    label: str = ""  # OTHER 时的细分标签: "等待确认" / "错误" / "取消中"
    timestamp: datetime = field(default_factory=datetime.now)
    mode: str | None = None  # "CHAT" | "AGENT" | "SOLO" | None

