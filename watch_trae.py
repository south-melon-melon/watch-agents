"""简易启动脚本。

用法:
    python watch_trae.py [--no-color] [--interval 1.0]
    
默认启用 --multi 模式(监控所有 TRAE 实例)
"""
import sys
from src.main import main

if __name__ == "__main__":
    # 默认添加 --multi 参数(如果用户没有显式指定)
    if "--multi" not in sys.argv and "--no-multi" not in sys.argv:
        sys.argv.append("--multi")
    main()
