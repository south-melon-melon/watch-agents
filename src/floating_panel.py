"""Tkinter 悬浮状态面板。

无标题栏、始终置顶、半透明、纵向四行状态面板。
每行显示状态指示灯、完整软件名称和状态文字。
支持鼠标拖动、右键退出、位置记忆、右键调整字体大小和透明度、右下角拖拽调整尺寸。
"""
import tkinter as tk
from pathlib import Path
from typing import Callable

from .floating_config import (
    DEFAULT_HEIGHT,
    DEFAULT_OPACITY,
    DEFAULT_WIDTH,
    FONT_SIZE_PRESETS,
    MAX_HEIGHT,
    MAX_WIDTH,
    MIN_HEIGHT,
    MIN_WIDTH,
    OPACITY_PRESETS,
    FloatingConfig,
    load_floating_config,
    save_floating_config,
)
from .models import StateEvent

# 柔和色系状态颜色
_STATUS_COLORS = {
    "IDLE": "#E6B422",
    "WORKING": "#5DAA68",
    "OTHER": "#E07060",
}

_DOT_RADIUS = 5
_DOT_SIZE = _DOT_RADIUS * 2 + 4
_ROW_PADY = 2
_MAX_STATUS_LEN = 14
_FONT_FAMILY = "Microsoft YaHei UI"


class FloatingPanel:
    """Tkinter 悬浮状态面板。"""

    def __init__(
        self,
        order: list[str],
        on_exit: Callable[[], None],
        project_root: Path,
    ):
        self._order = order
        self._on_exit = on_exit
        self._project_root = project_root
        self._config = load_floating_config(project_root)

        self._root: tk.Tk | None = None
        self._name_labels: dict[str, tk.Label] = {}
        self._status_labels: dict[str, tk.Label] = {}
        self._dot_canvases: dict[str, tk.Canvas] = {}
        self._center_frame: tk.Frame | None = None
        self._grip: tk.Label | None = None

        # 拖动状态
        self._drag_x = 0
        self._drag_y = 0

        # 尺寸拖拽状态
        self._resize_start_x = 0
        self._resize_start_y = 0
        self._resize_start_w = 0
        self._resize_start_h = 0

        # 右键菜单 radio 变量（在 start() 中创建）
        self._font_size_var: tk.IntVar | None = None
        self._opacity_var: tk.DoubleVar | None = None

    # ---- 公开接口 ----

    def start(self) -> None:
        self._root = tk.Tk()
        self._root.withdraw()  # 先隐藏，避免闪烁

        self._root.overrideredirect(True)
        self._root.attributes("-topmost", True)
        self._root.attributes("-alpha", self._config.opacity)
        self._root.configure(bg="#2B2B2B")

        # 右键菜单 radio 变量
        self._font_size_var = tk.IntVar(value=self._config.font_size)
        self._opacity_var = tk.DoubleVar(value=self._config.opacity)

        # 设置窗口位置
        self._set_initial_position()

        # 外层容器填满窗口
        outer = tk.Frame(self._root, bg="#2B2B2B")
        outer.pack(fill=tk.BOTH, expand=True)

        # 居中容器
        self._center_frame = tk.Frame(outer, bg="#2B2B2B")
        self._center_frame.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        # 创建四行
        for name in self._order:
            self._create_row(self._center_frame, name)

        # 右下角尺寸拖拽热区
        self._grip = tk.Label(
            outer,
            text="╲",
            bg="#444444",
            fg="#888888",
            cursor="bottom_right_corner",
            font=("", 10),
            padx=2,
            pady=0,
        )
        self._grip.place(relx=1.0, rely=1.0, anchor=tk.SE)
        self._grip.bind("<Button-1>", self._on_resize_start)
        self._grip.bind("<B1-Motion>", self._on_resize_move)
        self._grip.bind("<ButtonRelease-1>", self._on_resize_end)

        # 绑定拖动事件
        outer.bind("<Button-1>", self._on_drag_start)
        outer.bind("<B1-Motion>", self._on_drag_move)
        self._center_frame.bind("<Button-1>", self._on_drag_start)
        self._center_frame.bind("<B1-Motion>", self._on_drag_move)
        for child in self._center_frame.winfo_children():
            child.bind("<Button-1>", self._on_drag_start)
            child.bind("<B1-Motion>", self._on_drag_move)

        # 右键菜单
        self._root.bind("<Button-3>", self._on_right_click)

        # 窗口关闭事件
        self._root.protocol("WM_DELETE_WINDOW", self.stop)

        self._root.deiconify()
        # 不主动抢占焦点
        self._root.after(100, lambda: self._root.focus_set() if False else None)

    def update_states(self, states: dict[str, StateEvent]) -> None:
        """更新所有行的状态显示。"""
        if self._root is None:
            return
        for name in self._order:
            state = states.get(name)
            if state is None:
                continue
            self._update_row(name, state)

    def stop(self) -> None:
        """停止面板，退出 Tkinter 主循环。"""
        if self._root is not None:
            try:
                self._root.destroy()
            except tk.TclError:
                pass
            self._root = None
        self._on_exit()

    def mainloop(self) -> None:
        """进入 Tkinter 主循环。"""
        if self._root is not None:
            self._root.mainloop()

    def after(self, ms: int, callback: Callable[[], None]) -> None:
        """在 Tkinter 事件循环中延迟调度回调。"""
        if self._root is not None:
            self._root.after(ms, callback)

    def save_position(self) -> None:
        """持久化当前配置到配置文件。"""
        save_floating_config(self._project_root, self._config)

    # ---- 内部方法 ----

    def _font_for_name(self) -> tuple:
        return (_FONT_FAMILY, self._config.font_size)

    def _font_for_status(self) -> tuple:
        return (_FONT_FAMILY, max(8, self._config.font_size - 1))

    def _set_initial_position(self) -> None:
        """设置窗口初始位置：优先配置，否则右上角。"""
        self._root.update_idletasks()
        w = self._config.width
        h = self._config.height
        screen_w = self._root.winfo_screenwidth()
        screen_h = self._root.winfo_screenheight()

        if self._config.x is not None and self._config.y is not None:
            x = max(0, min(self._config.x, screen_w - w))
            y = max(0, min(self._config.y, screen_h - h))
        else:
            x = screen_w - w - 20
            y = 40

        self._root.geometry(f"{w}x{h}+{x}+{y}")

    def _create_row(self, parent: tk.Frame, name: str) -> None:
        """创建一行：状态点 + 软件名 + 状态文字。"""
        row_frame = tk.Frame(parent, bg="#2B2B2B")
        row_frame.pack(fill=tk.X, pady=_ROW_PADY)

        # 状态指示灯 (Canvas 画圆)
        canvas = tk.Canvas(
            row_frame,
            width=_DOT_SIZE,
            height=_DOT_SIZE,
            bg="#2B2B2B",
            highlightthickness=0,
        )
        canvas.pack(side=tk.LEFT, padx=(0, 6))
        canvas.create_oval(
            2, 2, _DOT_SIZE - 2, _DOT_SIZE - 2,
            fill="#555555",
            outline="",
            tags="dot",
        )
        self._dot_canvases[name] = canvas

        # 软件名
        name_label = tk.Label(
            row_frame,
            text=name,
            font=self._font_for_name(),
            fg="#CCCCCC",
            bg="#2B2B2B",
            anchor=tk.W,
            width=10,
        )
        name_label.pack(side=tk.LEFT)
        self._name_labels[name] = name_label

        # 状态文字
        status_label = tk.Label(
            row_frame,
            text="...",
            font=self._font_for_status(),
            fg="#888888",
            bg="#2B2B2B",
            anchor=tk.W,
        )
        status_label.pack(side=tk.LEFT, padx=(4, 0))
        self._status_labels[name] = status_label

    def _update_row(self, name: str, state: StateEvent) -> None:
        """更新单行状态。"""
        color = _STATUS_COLORS.get(state.status, "#555555")

        # 更新圆点颜色
        canvas = self._dot_canvases.get(name)
        if canvas is not None:
            canvas.itemconfig("dot", fill=color)

        # 更新状态文字
        label = self._status_labels.get(name)
        if label is not None:
            text = self._status_text(state)
            label.config(text=text, fg=color)

    @staticmethod
    def _status_text(state: StateEvent) -> str:
        """生成状态显示文字。"""
        if state.status == "OTHER" and state.label:
            return _truncate(f"OTHER · {state.label}", _MAX_STATUS_LEN)
        return state.status

    # ---- 拖动 ----

    def _on_drag_start(self, event: tk.Event) -> None:
        """记录拖动起点（跳过尺寸拖拽热区）。"""
        if event.widget is self._grip:
            return
        self._drag_x = event.x_root
        self._drag_y = event.y_root

    def _on_drag_move(self, event: tk.Event) -> None:
        if self._root is None:
            return
        dx = event.x_root - self._drag_x
        dy = event.y_root - self._drag_y
        x = self._root.winfo_x() + dx
        y = self._root.winfo_y() + dy
        self._root.geometry(f"+{x}+{y}")
        self._drag_x = event.x_root
        self._drag_y = event.y_root
        self._config.x = x
        self._config.y = y

    # ---- 尺寸拖拽 ----

    def _on_resize_start(self, event: tk.Event) -> None:
        """记录尺寸拖拽起点。"""
        if self._root is None:
            return
        self._resize_start_x = event.x_root
        self._resize_start_y = event.y_root
        self._resize_start_w = self._root.winfo_width()
        self._resize_start_h = self._root.winfo_height()

    def _on_resize_move(self, event: tk.Event) -> None:
        """拖拽中实时更新窗口尺寸。"""
        if self._root is None:
            return
        dw = event.x_root - self._resize_start_x
        dh = event.y_root - self._resize_start_y

        new_w = max(MIN_WIDTH, min(MAX_WIDTH, self._resize_start_w + dw))
        new_h = max(MIN_HEIGHT, min(MAX_HEIGHT, self._resize_start_h + dh))

        self._root.geometry(f"{new_w}x{new_h}")

    def _on_resize_end(self, event: tk.Event) -> None:
        """拖拽结束后持久化宽高。"""
        if self._root is None:
            return
        self._config.width = self._root.winfo_width()
        self._config.height = self._root.winfo_height()
        save_floating_config(self._project_root, self._config)

    # ---- 右键菜单 ----

    def _on_right_click(self, event: tk.Event) -> None:
        """右键弹出设置菜单。"""
        if self._root is None:
            return

        menu = tk.Menu(self._root, tearoff=0)

        # 字体大小子菜单
        font_menu = tk.Menu(menu, tearoff=0)
        for size in FONT_SIZE_PRESETS:
            font_menu.add_radiobutton(
                label=str(size),
                variable=self._font_size_var,
                value=size,
                command=lambda s=size: self._set_font_size(s),
            )
        menu.add_cascade(label="字体大小", menu=font_menu)

        # 透明度子菜单
        opacity_menu = tk.Menu(menu, tearoff=0)
        for opacity in OPACITY_PRESETS:
            opacity_menu.add_radiobutton(
                label=f"{int(opacity * 100)}%",
                variable=self._opacity_var,
                value=opacity,
                command=lambda o=opacity: self._set_opacity(o),
            )
        menu.add_cascade(label="透明度", menu=opacity_menu)

        menu.add_separator()
        menu.add_command(label="退出", command=self.stop)

        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _set_font_size(self, size: int) -> None:
        """更新字体大小并立即生效。"""
        if self._root is None:
            return
        self._config.font_size = size

        # 更新所有标签字体
        for label in self._name_labels.values():
            label.config(font=self._font_for_name())
        for label in self._status_labels.values():
            label.config(font=self._font_for_status())

        # 根据内容高度调整窗口高度
        self._root.update_idletasks()
        if self._center_frame is not None:
            req_h = self._center_frame.winfo_reqheight() + 20
        else:
            req_h = DEFAULT_HEIGHT
        new_h = max(MIN_HEIGHT, req_h)
        self._config.height = new_h
        x = self._root.winfo_x()
        y = self._root.winfo_y()
        w = self._config.width
        self._root.geometry(f"{w}x{new_h}+{x}+{y}")

        save_floating_config(self._project_root, self._config)

    def _set_opacity(self, opacity: float) -> None:
        """更新透明度并立即生效。"""
        if self._root is None:
            return
        self._config.opacity = opacity
        self._root.attributes("-alpha", opacity)
        save_floating_config(self._project_root, self._config)


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"