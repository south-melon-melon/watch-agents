# Agent 状态监控

在终端中实时监控 `TRAE`、`TRAE-CN`、`CODEX-CLI`、`CLAUDE-CLI` 四类 Agent 工具状态。

## 原理

- TRAE / TRAE-CN：读取用户数据目录下的 `ai-agent_*_stdout.log`，解析 `SessionControlStatus` 状态机事件。
- CODEX-CLI：只读扫描 `CODEX_HOME` 或 `~/.codex` 下的会话 JSONL 文件，进程探测作为兜底。
- CLAUDE-CLI：只读扫描 `~/.claude/projects` 下的 transcript JSONL 文件，进程探测作为兜底。

默认不修改 Codex / Claude 配置，不安装 hooks，不连接 IPC，不读取加密数据库。

## 安装

需要 Python 3.11+ 和 colorama:

```bash
pip install colorama
```

## 使用

```bash
python -m src.main
# 或
python watch_agents.py
```

### 参数

| 参数 | 说明 | 默认 |
|---|---|---|
| `--no-color` | 禁用颜色输出 | 关闭(即默认带色) |
| `--interval N` | 刷新间隔(秒) | 1.0(1Hz) |
| `--max-seconds N` | 运行 N 秒后自动退出(测试用) | 0(持续运行) |

`Ctrl+C` 退出。

## 输出示例

固定四行展示：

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
    └── AnsiRenderer    固定四行原地刷新 + 颜色
```

- 主线程按固定频率渲染,各监控源在后台线程更新状态。
- 数据源缺失不会导致程序退出,对应工具行显示 `OTHER · 未发现数据源`。

## 已知限制

1. CODEX-CLI / CLAUDE-CLI 第一阶段是保守只读监控,未安装 hooks 时无法精确区分所有等待/运行状态。
2. CLI 工具发现进程但无会话日志时,只显示 `OTHER · 运行中/状态未知`。
3. TRAE 模式推断简化: WORKING 时统一标记为 AGENT,暂不区分 CHAT/SOLO。
4. 当前实现主要面向 Windows；macOS/Linux 需补充进程探测与路径细节。

## 文档

- [需求和分析](docs/需求和分析.md)
- [技术调研](docs/技术调研.md)
- [实施计划 - 核心链路](docs/实施计划-核心链路.md)
- [实施计划 - 完整 CLI](docs/实施计划-完整CLI.md)
