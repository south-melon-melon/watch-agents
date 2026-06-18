"""AnsiRenderer: 终端单行原地刷新渲染 AI 状态。"""
import sys

try:
    import colorama
    colorama.init()  # Windows ANSI 初始化
except ImportError:
    pass  # 无 colorama,颜色输出会失效但不影响功能

from .models import StateEvent, TraeInstance

# 状态背景色 + 粗体白字(高对比度)
# IDLE:    亮黄背景 + 黑色粗体字
# WORKING: 亮绿背景 + 黑色粗体字
# OTHER:   亮红背景 + 白色粗体字
_BG_COLORS = {
    "IDLE": "\033[1;30;103m",    # 粗体 + 黑字 + 亮黄背景
    "WORKING": "\033[1;30;102m", # 粗体 + 黑字 + 亮绿背景
    "OTHER": "\033[1;37;101m",   # 粗体 + 白字 + 亮红背景
}
_RESET = "\033[0m"


class AnsiRenderer:
    """单行或多行原地刷新渲染器。

    单实例模式: render() 单行原地刷新
    多实例模式: render_all() 多行原地刷新

    渲染格式: [14:32:07] ● WORKING   (AGENT) | TRAE
    颜色: IDLE 亮黄背景黑字 / WORKING 亮绿背景黑字 / OTHER 亮红背景白字
    """

    def __init__(self, no_color: bool = False):
        self.no_color = no_color
        self._last_line_count = 0  # 记录上次渲染的行数,用于多行清空

    def render(self, state: StateEvent, instance: TraeInstance | None = None) -> None:
        """原地刷新渲染单个状态(单实例模式,向后兼容)。"""
        self._render_line(state, instance, clear_previous=True)

    def render_all(
        self,
        states: dict[str, StateEvent],
        instances: dict[str, TraeInstance] | None = None,
        order: list[str] | None = None,
    ) -> None:
        """原地刷新渲染所有实例状态(多实例模式)。

        Args:
            states: {product: StateEvent},如 {"TRAE": state1, "TRAE-CN": state2}
            instances: {product: TraeInstance}
            order: 固定输出顺序,如 ["TRAE", "TRAE-CN", "CODEX-CLI", "CLAUDE-CLI"]
        """
        instances = instances or {}
        # 清空上次的所有行
        self._clear_lines(self._last_line_count)

        products = order if order is not None else sorted(states.keys())
        for product in products:
            state = states[product]
            instance = instances.get(product)
            self._render_line(
                state,
                instance,
                clear_previous=False,
                product_suffix=True,
                product_name=product,
            )

        self._last_line_count = len(products)
        sys.stdout.flush()

    def _render_line(
        self,
        state: StateEvent,
        instance: TraeInstance | None,
        clear_previous: bool,
        product_suffix: bool = False,
        product_name: str | None = None,
    ) -> None:
        """渲染单行状态。

        Args:
            clear_previous: 是否清空上一行(单实例模式用)
            product_suffix: 是否在行尾显示产品名(多实例模式用)
            product_name: 无 instance 时使用的产品名
        """
        timestamp_str = state.timestamp.strftime("%H:%M:%S")
        status = state.status
        label_suffix = f" · {state.label}" if state.label else ""
        mode_str = f" ({state.mode})" if state.mode else ""

        # 背景色 + 粗体包裹状态文本
        if not self.no_color:
            color = _BG_COLORS.get(status, "")
            status = f"{color} {status} {_RESET}"

        # 多实例模式: 行尾加产品标识
        name = instance.product if instance else product_name
        product_str = f" | {name}" if product_suffix and name else ""

        line = f"[{timestamp_str}] ● {status:20s}{label_suffix}{mode_str}{product_str}"

        if clear_previous:
            sys.stdout.write(f"\r\033[K{line}")
        else:
            sys.stdout.write(f"{line}\n")
        sys.stdout.flush()

    def _clear_lines(self, n: int) -> None:
        """向上移动并清空 n 行。"""
        if n > 0:
            # 光标上移 n 行并清空这些行
            for _ in range(n):
                sys.stdout.write("\033[F\033[K")  # 上移一行 + 清空
