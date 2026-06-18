"""LogFileSource: 从 ai-agent stdout 日志中 tail 出状态事件。

基于技术调研结论: 日志为 ISO 8601 时间戳,事件形如 [SessionControlStatus::run]。
批次回退是刚需 —— 最新批次目录下未必有 ai-agent 日志。
"""
import re
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .models import RawEvent, TraeInstance

# 启动批次目录名,形如 20260617T125928
_BATCH_RE = re.compile(r"^\d{8}T\d{6}$")
# ai-agent stdout 日志文件名
_LOG_RE = re.compile(r"^ai-agent_.*_stdout\.log$")
# ISO 8601 时间戳: 2026-06-17T13:42:04.xxx+08:00
_TS_RE = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})")


def _parse_timestamp(line: str) -> datetime | None:
    """从日志行提取 ISO 8601 时间戳(精确到秒)。"""
    m = _TS_RE.search(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


def _classify(line: str) -> str | None:
    """将一行日志分类为事件类型,无关行返回 None。
    
    注意: 当前实现会有误报(如 JSON payload 中出现 'task_failed' 字样)。
    State Machine 层会做更精确的状态聚合,v1 核心链路阶段容忍少量误报。
    """
    if "[SessionControlStatus::run]" in line:
        return "RUN"
    if "[SessionControlStatus::finish]" in line and "-> idle" in line:
        return "FINISH"
    if "[SessionControlStatus::stop]" in line:
        return "STOP"
    if "need_manual_confirm: true" in line:
        return "CONFIRM_NEEDED"
    if "task_failed" in line or ("ERROR" in line and "do_chat" in line):
        return "ERROR"
    return None


def _parse_line(line: str) -> RawEvent | None:
    """将一行日志解析为 RawEvent,无关行返回 None。"""
    event_type = _classify(line)
    if event_type is None:
        return None
    ts = _parse_timestamp(line) or datetime.now()
    return RawEvent(timestamp=ts, event_type=event_type, raw_line=line.strip()[:300])


def find_ai_agent_log(user_data_root: Path) -> Path | None:
    """在用户数据目录下找到最近活跃的 ai-agent stdout 日志。

    批次回退是刚需: 最新批次目录下未必有 ai-agent 日志。
    因此遍历所有批次,直接按"日志文件本身的 mtime"取最新的那个,
    而不是只取名称最大的批次。

    Returns:
        最近被写入的 ai-agent stdout 日志路径,找不到则 None。
    """
    logs_dir = user_data_root / "logs"
    if not logs_dir.exists():
        return None

    candidates: list[Path] = []
    for batch in logs_dir.iterdir():
        if not (batch.is_dir() and _BATCH_RE.match(batch.name)):
            continue
        modular = batch / "Modular"
        if not modular.exists():
            continue
        for f in modular.iterdir():
            if f.is_file() and _LOG_RE.match(f.name):
                candidates.append(f)

    if not candidates:
        return None

    # 直接按文件 mtime 取最新 —— 追加写会更新文件 mtime,但不更新目录 mtime
    return max(candidates, key=lambda f: f.stat().st_mtime)


class LogFileSource:
    """从 ai-agent 日志中 tail 出状态事件。

    首次启动时回扫文件尾部恢复最近状态,之后增量读取新追加内容。
    定期重新发现最新日志,以应对 TRAE 重启切换批次。
    """

    def __init__(
        self,
        instance: TraeInstance,
        poll_interval: float = 1.0,
        tail_bytes: int = 2 * 1024 * 1024,  # 回读尾部 2MB
        rediscover_interval: float = 10.0,
    ):
        self.instance = instance
        self.poll_interval = poll_interval
        self.tail_bytes = tail_bytes
        self.rediscover_interval = rediscover_interval
        self._running = False
        self._cur_log: Path | None = None
        self._pos = 0

    def stop(self) -> None:
        """请求停止 tail 循环。"""
        self._running = False

    def _seek_to_tail(self, f, log_path: Path) -> list[str]:
        """定位到文件尾部最近 tail_bytes 字节,返回这些行用于状态恢复。

        f 为二进制模式文件对象,按字节 seek 后解码。
        注意: 按固定字节回读,而非按行数估算 —— 不同实例的日志行长差异很大
        (TRAE-CN 平均 500+ 字节/行),按行数估算容易回读不足导致漏掉状态事件。
        """
        f.seek(0, 2)
        size = f.tell()
        back = min(size, self.tail_bytes)
        f.seek(size - back)
        raw = f.read()
        self._pos = f.tell()
        text = raw.decode("utf-8", errors="ignore")
        lines = text.splitlines()
        if back < size and lines:
            lines = lines[1:]  # 丢弃可能被截断的首行
        return lines

    def start(self) -> Iterator[RawEvent]:
        """启动 tail,持续 yield 解析出的 RawEvent。"""
        self._running = True
        last_rediscover = time.monotonic()

        log_path = find_ai_agent_log(self.instance.user_data_root)
        if log_path is None:
            return  # 当前实例无日志,数据源不可用

        self._cur_log = log_path
        # 首次: 回扫尾部恢复最近状态
        with open(log_path, "rb") as f:
            for line in self._seek_to_tail(f, log_path):
                ev = _parse_line(line)
                if ev is not None:
                    yield ev

        # 增量循环
        while self._running:
            time.sleep(self.poll_interval)

            # 定期重新发现最新日志(应对批次切换)
            now = time.monotonic()
            if now - last_rediscover >= self.rediscover_interval:
                last_rediscover = now
                newest = find_ai_agent_log(self.instance.user_data_root)
                if newest is not None and newest != self._cur_log:
                    self._cur_log = newest
                    self._pos = 0  # 新文件从头读

            if self._cur_log is None or not self._cur_log.exists():
                continue

            try:
                with open(self._cur_log, "rb") as f:
                    f.seek(self._pos)
                    raw = f.read()
                    self._pos = f.tell()
            except OSError:
                continue

            text = raw.decode("utf-8", errors="ignore")
            for line in text.splitlines():
                ev = _parse_line(line)
                if ev is not None:
                    yield ev



