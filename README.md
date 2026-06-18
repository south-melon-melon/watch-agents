# Agent 状态监控

在终端 + 桌面悬浮面板中实时监控 `TRAE`、`TRAE-CN`、`CODEX-CLI`、`CLAUDE-CLI` 四类 Agent 工具状态。

## 原理

- TRAE / TRAE-CN：读取用户数据目录下的 `ai-agent_*_stdout.log`，解析 `SessionControlStatus` 状态机事件。
- CODEX-CLI：只读扫描 `CODEX_HOME` 或 `~/.codex` 下的会话 JSONL 文件，进程探测作为兜底。
- CLAUDE-CLI：只读扫描 `~/.claude/projects` 下的 transcript JSONL 文件，进程探测作为兜底。

默认不修改 Codex / Claude 配置，不安装 hooks，不连接 IPC，不读取加密数据库。

## 安装

需要 Python 3.11+，依赖 tkinter（Python 自带）和 colorama:

```bash
pip install colorama
```

## 使用

```bash
python -m src.main
# 或
python watch_agents.py
```

启动后同时显示终端四行状态和桌面悬浮面板。悬浮面板：
- 无标题栏、始终置顶、半透明（默认 85%）。
- 纵向四行，每行显示状态指示灯、完整软件名和状态文字。
- 支持鼠标拖动位置，位置自动保存到 `config/floating.json`。
- 支持右下角拖拽调整宽度和高度，尺寸自动保存到 `config/floating.json`。
- 右键悬浮面板可调整字体大小、透明度或退出程序。

### 参数

| 参数 | 说明 | 默认 |
|---|---|---|
| `--no-color` | 禁用终端颜色输出 | 关闭(即默认带色) |
| `--interval N` | 刷新间隔(秒) | 1.0(1Hz) |
| `--max-seconds N` | 运行 N 秒后自动退出(测试用) | 0(持续运行) |
| `--mock` | 循环模拟状态，不连接真实监控 | 关闭 |

`Ctrl+C` 或右键悬浮面板退出。

### 配置文件

悬浮面板配置保存在 `config/floating.json`：

```json
{
  "version": 1,
  "position": {
    "x": 1200,
    "y": 80
  },
  "appearance": {
    "opacity": 0.85,
    "width": 260,
    "height": 132,
    "font_size": 12
  }
}
```

- `opacity` 范围 `0.2 ~ 1.0`，默认 `0.85`。
- 右键菜单提供透明度预设档位：`60%`、`75%`、`85%`、`95%`。
- `width` 范围 `180 ~ 600`，默认 `260`。
- `height` 范围 `100 ~ 500`，默认 `132`。
- `font_size` 使用预设档位：`12`、`14`、`16`、`18`，默认 `12`。
- 配置缺失或损坏时自动使用默认值。
- 首次启动默认位于屏幕右上角。

### 悬浮面板交互

| 操作 | 行为 |
|---|---|
| 左键拖动面板 | 移动悬浮面板，位置写入 `position.x` 和 `position.y` |
| 右下角拖拽 | 调整面板宽度和高度，写入 `appearance.width` 和 `appearance.height` |
| 右键 → 字体大小 | 从 `12` / `14` / `16` / `18` 中选择，立即生效并写入 `appearance.font_size` |
| 右键 → 透明度 | 从 `60%` / `75%` / `85%` / `95%` 中选择，立即生效并写入 `appearance.opacity` |
| 右键 → 退出 | 关闭悬浮面板、终端刷新和后台监控 |

面板高度变化后，四行状态内容保持显示，并在面板内垂直居中。

## 输出示例

终端固定四行展示：

```text
[14:32:07] ● WORKING              (AGENT) | TRAE
[14:32:07] ● IDLE                         | TRAE-CN
[14:32:07] ● OTHER · 未发现数据源          | CODEX-CLI
[14:32:07] ● OTHER · 未发现数据源          | CLAUDE-CLI
```

状态颜色:

| 状态 | 颜色 | 含义 |
|---|---|---|
| IDLE | 黄色 | 会话空闲,无进行中请求 |
| WORKING | 绿色 | AI 正在处理(思考 / 生成 / 工具调用) |
| OTHER | 红色 | 其他需关注情形(等待确认 · 取消中 · 错误 · 未发现数据源) |

## 架构

```text
CLI Entry (main.py / watch_agents.py)
    ├── TraeMonitor     tail ai-agent 日志,产出 TRAE / TRAE-CN 状态
    ├── CliMonitor      只读扫描 Codex / Claude 会话 JSONL,进程兜底
    ├── StateMachine    RawEvent → IDLE/WORKING/OTHER
    ├── AnsiRenderer    固定四行原地刷新 + 颜色
    └── FloatingPanel   Tkinter 桌面悬浮面板 (无标题栏/置顶/半透明/右键菜单/尺寸拖拽)
```

- 状态采集层不依赖 UI，终端和悬浮面板消费同一份状态快照。
- 真实监控器在后台线程更新状态，Tkinter 主循环通过 `after()` 调度刷新。
- 悬浮面板外观配置由 `floating_config.py` 管理，缺失或损坏时回退默认值。
- 数据源缺失不会导致程序退出,对应工具行显示 `OTHER · 未发现数据源`。

## 已知限制

1. CODEX-CLI / CLAUDE-CLI 第一阶段是保守只读监控,未安装 hooks 时无法精确区分所有等待/运行状态。
2. CLI 工具发现进程但无会话日志时,只显示 `OTHER · 运行中/状态未知`。
3. TRAE 模式推断简化: WORKING 时统一标记为 AGENT,暂不区分 CHAT/SOLO。
4. 当前实现主要面向 Windows；macOS/Linux 需补充进程探测与路径细节。

## 打包为 EXE

支持使用 PyInstaller 将项目打包为单文件 EXE，无需目标机器安装 Python。详见 [打包为 EXE](docs/打包为exe.md)。

## 文档

- [需求和分析](docs/需求和分析.md)
- [技术调研](docs/技术调研.md)
- [v2 悬浮球需求讨论](docs/v2-悬浮球需求讨论.md)
- [v2 实现计划](docs/v2-实现计划.md)
- [v2 开发测试记录](docs/v2-开发测试记录.md)
- [打包为 EXE](docs/打包为exe.md)
