"""简易启动脚本。

用法:
    python watch_agents.py [--no-color] [--interval 1.0]

固定展示 TRAE / TRAE-CN / CODEX-CLI / CLAUDE-CLI 四行状态。
"""
import sys

from src.main import main


if __name__ == "__main__":
    sys.exit(main())
