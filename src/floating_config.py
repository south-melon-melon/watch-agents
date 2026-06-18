"""悬浮面板配置管理。

读取/写入 config/floating.json，提供默认值、范围修正和损坏容错。
"""
import json
from dataclasses import dataclass
from pathlib import Path

CONFIG_FILENAME = "floating.json"
CONFIG_VERSION = 1

# 默认值
DEFAULT_OPACITY = 0.85
DEFAULT_WIDTH = 260
DEFAULT_HEIGHT = 132
DEFAULT_FONT_SIZE = 12

# 范围限制
MIN_OPACITY = 0.2
MAX_OPACITY = 1.0
MIN_WIDTH = 180
MAX_WIDTH = 600
MIN_HEIGHT = 100
MAX_HEIGHT = 500

# 预设档位
FONT_SIZE_PRESETS = [12, 14, 16, 18]
OPACITY_PRESETS = [0.60, 0.75, 0.85, 0.95]


@dataclass
class FloatingConfig:
    """悬浮面板可持久化配置。"""

    x: int | None = None
    y: int | None = None
    opacity: float = DEFAULT_OPACITY
    width: int = DEFAULT_WIDTH
    height: int = DEFAULT_HEIGHT
    font_size: int = DEFAULT_FONT_SIZE


def _config_path(project_root: Path) -> Path:
    return project_root / "config" / CONFIG_FILENAME


def _clamp(value: float | int, lo: float | int, hi: float | int) -> float | int:
    return max(lo, min(hi, value))


def _clamp_font_size(value: int) -> int:
    """将字号限制到最近的预设档位。"""
    if value in FONT_SIZE_PRESETS:
        return value
    return min(FONT_SIZE_PRESETS, key=lambda p: abs(p - value))


def load_floating_config(project_root: Path) -> FloatingConfig:
    """读取配置，缺失或损坏时返回默认值。"""
    path = _config_path(project_root)
    if not path.is_file():
        return FloatingConfig()

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return FloatingConfig()

    if not isinstance(data, dict):
        return FloatingConfig()

    position = data.get("position", {}) if isinstance(data.get("position"), dict) else {}
    appearance = data.get("appearance", {}) if isinstance(data.get("appearance"), dict) else {}

    x = position.get("x")
    y = position.get("y")
    opacity = float(appearance.get("opacity", DEFAULT_OPACITY))
    width = int(appearance.get("width", DEFAULT_WIDTH))
    height = int(appearance.get("height", DEFAULT_HEIGHT))
    font_size = int(appearance.get("font_size", DEFAULT_FONT_SIZE))

    opacity = _clamp(opacity, MIN_OPACITY, MAX_OPACITY)
    width = int(_clamp(width, MIN_WIDTH, MAX_WIDTH))
    height = int(_clamp(height, MIN_HEIGHT, MAX_HEIGHT))
    font_size = _clamp_font_size(font_size)

    return FloatingConfig(
        x=int(x) if isinstance(x, (int, float)) else None,
        y=int(y) if isinstance(y, (int, float)) else None,
        opacity=opacity,
        width=width,
        height=height,
        font_size=font_size,
    )


def save_floating_config(project_root: Path, config: FloatingConfig) -> None:
    """写入配置，自动创建 config/ 目录。"""
    config_dir = project_root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)

    data = {
        "version": CONFIG_VERSION,
        "position": {
            "x": config.x,
            "y": config.y,
        },
        "appearance": {
            "opacity": config.opacity,
            "width": config.width,
            "height": config.height,
            "font_size": config.font_size,
        },
    }
    _config_path(project_root).write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )