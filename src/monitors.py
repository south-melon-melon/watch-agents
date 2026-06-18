"""统一监控适配器。"""
import os
import threading
from pathlib import Path

from .log_source import LogFileSource, find_ai_agent_log
from .models import StateEvent, TraeInstance
from .state_machine import StateMachine


def _appdata_root(data_dir_name: str) -> Path:
    return Path(os.environ.get("APPDATA", "")) / data_dir_name


def _consume_trae_events(
    source: LogFileSource, state_machine: StateMachine, lock: threading.Lock
) -> None:
    for raw_event in source.start():
        with lock:
            state_machine.feed(raw_event)


class TraeMonitor:
    """TRAE / TRAE-CN 监控适配器。"""

    def __init__(self, product: str, data_dir_name: str):
        self.name = product
        self.instance = TraeInstance(
            product=product, user_data_root=_appdata_root(data_dir_name)
        )
        self._lock = threading.Lock()
        self._state_machine = StateMachine()
        self._source: LogFileSource | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if find_ai_agent_log(self.instance.user_data_root) is None:
            with self._lock:
                self._state_machine.set_state("OTHER", "未发现数据源")
            return

        self._source = LogFileSource(self.instance)
        self._thread = threading.Thread(
            target=_consume_trae_events,
            args=(self._source, self._state_machine, self._lock),
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        if self._source is not None:
            self._source.stop()

    def current(self) -> StateEvent:
        with self._lock:
            return self._state_machine.current()


def create_trae_monitors() -> list[TraeMonitor]:
    return [
        TraeMonitor("TRAE", "Trae"),
        TraeMonitor("TRAE-CN", "Trae CN"),
    ]
