"""CLI Agent 会话日志发现与只读监控。

覆盖 CODEX-CLI / CLAUDE-CLI。第一阶段采用"只读会话日志 + 进程兜底",
不修改用户配置、不接入 Hook。状态判定保守:

- 找到最近活跃的会话 JSONL 且短窗口内有更新 -> WORKING
- 找到会话 JSONL 但长时间无更新           -> IDLE
- 无会话日志但发现进程                     -> OTHER · 运行中/状态未知
- 无会话日志也无进程                       -> OTHER · 未发现数据源

跨平台入口以 TODO 标记;路径解析基于用户主目录,Windows 优先。
"""
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from .models import StateEvent
from .process_probe import any_process_matches, list_process_names

# 短窗口内有写入视为 WORKING(秒)
_ACTIVE_SECONDS = 8.0


def _codex_home() -> Path:
    """CODEX 数据目录: 优先 CODEX_HOME,否则 ~/.codex。"""
    env = os.environ.get("CODEX_HOME")
    if env:
        return Path(env)
    return Path.home() / ".codex"


def _claude_home() -> Path:
    """CLAUDE 数据目录: ~/.claude。"""
    return Path.home() / ".claude"


def _newest_jsonl(roots: list[Path]) -> Path | None:
    """在若干候选目录下递归找最近修改的 .jsonl 会话文件。"""
    candidates: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for f in root.rglob("*.jsonl"):
            if f.is_file():
                candidates.append(f)
    if not candidates:
        return None
    return max(candidates, key=lambda f: f.stat().st_mtime)


# 每个 CLI 工具的会话发现配置: 候选会话目录 + 进程关键字
def _codex_session_roots() -> list[Path]:
    home = _codex_home()
    return [home / "sessions", home]


def _claude_session_roots() -> list[Path]:
    home = _claude_home()
    return [home / "projects", home]


_CLI_CONFIG = {
    "CODEX-CLI": {
        "session_roots": _codex_session_roots,
        "process_keywords": ["codex"],
    },
    "CLAUDE-CLI": {
        "session_roots": _claude_session_roots,
        "process_keywords": ["claude"],
    },
}


class CliMonitor:
    """CODEX-CLI / CLAUDE-CLI 的只读轮询监控。

    与 TraeMonitor 一样对外暴露 name / start / stop / current,
    主循环只需读取 current() 即可。内部用后台线程定期轮询会话日志和进程。
    """

    def __init__(self, name: str, poll_interval: float = 1.0):
        if name not in _CLI_CONFIG:
            raise ValueError(f"未知 CLI 工具: {name}")
        self.name = name
        self.poll_interval = poll_interval
        self._cfg = _CLI_CONFIG[name]
        self._running = False
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._state = StateEvent(
            status="OTHER", label="未发现数据源", timestamp=datetime.now()
        )

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False

    def current(self) -> StateEvent:
        with self._lock:
            return self._state

    def _set(self, status: str, label: str, ts: datetime | None = None) -> None:
        with self._lock:
            self._state = StateEvent(
                status=status, label=label, timestamp=ts or datetime.now()
            )

    def _run(self) -> None:
        roots_fn = self._cfg["session_roots"]
        keywords = self._cfg["process_keywords"]
        while self._running:
            self._poll_once(roots_fn(), keywords)
            time.sleep(self.poll_interval)

    def _poll_once(self, roots: list[Path], keywords: list[str]) -> None:
        log = _newest_jsonl(roots)
        if log is not None:
            mtime = log.stat().st_mtime
            ts = datetime.fromtimestamp(mtime)
            if time.time() - mtime <= _ACTIVE_SECONDS:
                self._set("WORKING", "", ts)
            else:
                self._set("IDLE", "", ts)
            return

        # 无会话日志: 用进程兜底
        names = list_process_names()
        if any_process_matches(keywords, names):
            self._set("OTHER", "运行中/状态未知")
        else:
            self._set("OTHER", "未发现数据源")
