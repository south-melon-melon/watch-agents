"""ProcessProbe: 枚举进程名,用于 CLI 工具的兜底活跃判定。

仅作兜底: 进程存在只能证明工具"可能在运行",无法可靠区分 WORKING / IDLE。
当会话日志数据源不可用时,用它把状态从"未发现数据源"提升为"运行中/状态未知"。

仅支持 Windows(通过 tasklist)。跨平台入口以 TODO 标记。
"""
import subprocess


def list_process_names() -> set[str]:
    """返回当前所有进程名(小写,去掉路径)。

    通过 `tasklist` 取进程列表;任何异常都吞掉返回空集合,
    因为这只是兜底判定,失败不应影响主流程。
    """
    try:
        # /FO CSV /NH: 无表头 CSV,首列为 "进程名"
        out = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return set()

    names: set[str] = set()
    for line in out.stdout.splitlines():
        line = line.strip()
        if not line.startswith('"'):
            continue
        # 首个 CSV 字段: "image name.exe"
        first = line.split('","', 1)[0].strip('"').strip().lower()
        if first:
            names.add(first)
    return names


def any_process_matches(keywords: list[str], names: set[str] | None = None) -> bool:
    """判断是否存在进程名包含任一关键字(子串,大小写不敏感)。"""
    if names is None:
        names = list_process_names()
    return any(any(kw.lower() in name for name in names) for kw in keywords)
