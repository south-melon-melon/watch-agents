"""Detector: 定位当前活动的 TRAE / TRAE-CN 实例及其用户数据目录。

仅支持 Windows。跨平台入口以 TODO 标记。
"""
import ctypes
import os
from ctypes import wintypes
from pathlib import Path

from .models import TraeInstance

# 安装路径片段 -> (产品名, 用户数据目录名)
# 注意: 用 \Trae CN\ 优先于 \Trae\ 判断,避免误判
_PRODUCT_MAP = [
    ("\\Programs\\Trae CN\\", "TRAE-CN", "Trae CN"),
    ("\\Programs\\Trae\\", "TRAE", "Trae"),
]


def _user_data_root(data_dir_name: str) -> Path:
    """根据用户数据目录名拼出 %APPDATA% 下的根目录。"""
    appdata = os.environ.get("APPDATA", "")
    return Path(appdata) / data_dir_name


def _product_from_exe_path(exe_path: str) -> tuple[str, Path] | None:
    """从进程可执行文件路径推断产品和用户数据目录。"""
    for fragment, product, data_dir in _PRODUCT_MAP:
        if fragment in exe_path:
            return product, _user_data_root(data_dir)
    return None


# ---- Windows API (ctypes) ----

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _get_foreground_window() -> int:
    """返回当前前台窗口句柄(HWND)。"""
    return ctypes.windll.user32.GetForegroundWindow()


def _get_window_title(hwnd: int) -> str:
    """读取窗口标题文本。"""
    length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _get_window_pid(hwnd: int) -> int:
    """读取窗口所属进程 ID。"""
    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _get_process_exe_path(pid: int) -> str:
    """根据进程 ID 读取可执行文件完整路径。"""
    handle = ctypes.windll.kernel32.OpenProcess(
        PROCESS_QUERY_LIMITED_INFORMATION, False, pid
    )
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buf))
        ok = ctypes.windll.kernel32.QueryFullProcessImageNameW(
            handle, 0, buf, ctypes.byref(size)
        )
        return buf.value if ok else ""
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


class Detector:
    """定位要监控的 TRAE 实例。

    注意: ai-agent 日志是全局服务日志,AI 在后台/最小化时仍会写入。
    因此默认策略是"找最近活跃的实例",而不是要求 TRAE 处于前台。
    前台窗口仅在能识别为 TRAE 时,作为多实例下的优先提示。
    """

    def detect(self, prefer_foreground: bool = True) -> TraeInstance | None:
        """定位要监控的 TRAE 实例(单实例模式,向后兼容)。

        Args:
            prefer_foreground: 若为 True 且当前前台窗口恰好是 TRAE,
                优先返回该实例;否则回退到最近活跃的实例。

        Returns:
            最合适的 TRAE 实例;若本机没有任何 TRAE 数据目录则返回 None。
        """
        if prefer_foreground:
            fg = self._detect_foreground()
            if fg is not None:
                return fg
        return self._most_recent_active()

    def detect_all(self) -> list[TraeInstance]:
        """列出所有可监控的 TRAE 产品实例(多实例模式)。

        返回所有能找到 ai-agent 日志的产品实例,按产品名排序(TRAE 优先)。
        同产品只返回一个实例(因为同产品共享一个 ai-agent 日志)。
        """
        # 延迟导入避免循环依赖
        from .log_source import find_ai_agent_log

        instances = []
        for _, product, data_dir in _PRODUCT_MAP:
            root = _user_data_root(data_dir)
            log = find_ai_agent_log(root)
            if log is not None:
                instances.append(TraeInstance(product=product, user_data_root=root))
        return instances

    def _detect_foreground(self) -> TraeInstance | None:
        """若当前前台窗口属于 TRAE / TRAE-CN,返回该实例,否则 None。"""
        hwnd = _get_foreground_window()
        if not hwnd:
            return None
        pid = _get_window_pid(hwnd)
        if not pid:
            return None
        exe_path = _get_process_exe_path(pid)
        if not exe_path:
            return None
        result = _product_from_exe_path(exe_path)
        if not result:
            return None
        product, user_data_root = result
        return TraeInstance(
            product=product,
            user_data_root=user_data_root,
            process_id=pid,
            window_title=_get_window_title(hwnd),
        )

    def _most_recent_active(self) -> TraeInstance | None:
        """从已知数据目录中找到 ai-agent 日志最近被写入的实例。

        注意: 用日志文件本身的 mtime 判断活跃度,而不是目录 mtime。
        追加写会更新文件 mtime,但不更新所在目录的 mtime。
        """
        # 延迟导入避免循环依赖
        from .log_source import find_ai_agent_log

        candidates = []
        for _, product, data_dir in _PRODUCT_MAP:
            root = _user_data_root(data_dir)
            log = find_ai_agent_log(root)
            if log is not None:
                candidates.append((log.stat().st_mtime, product, root))

        if not candidates:
            return None

        candidates.sort(reverse=True)
        _, product, root = candidates[0]
        return TraeInstance(product=product, user_data_root=root)

