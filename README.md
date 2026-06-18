# TRAE AI 状态监控

在终端中实时监控 TRAE / TRAE-CN IDE 内 AI 的运行状态(空闲 / 工作中 / 其他)。

## 原理

TRAE 的 `ai-agent` 服务会在用户数据目录下持续写入运行日志。本工具通过 tail 这些日志、解析其中的 `SessionControlStatus` 状态机事件,实时推断 AI 状态。详见 [技术调研](docs/技术调研.md)。

只读本地日志文件,不注入进程、不连接 IPC、不破解数据库,侵入性最低。

## 安装

需要 Python 3.11+ 和 colorama:

```bash
pip install colorama
```

## 使用

### 单实例模式(默认)

监控最近活跃的一个 TRAE 实例:

```bash
python -m src.main
# 或
python watch_trae.py
```

### 多实例模式

同时监控所有产品(TRAE 国际版 + TRAE-CN 国内版),多行显示:

```bash
python -m src.main --multi
# 或
python watch_trae.py --multi
```

**注意**: 多实例模式按**产品**区分(TRAE 一行、TRAE-CN 一行),同一产品开多个窗口时合并为一行显示最新活跃状态。

### 参数

| 参数 | 说明 | 默认 |
|---|---|---|
| `--multi` | 多实例模式:同时监控所有产品 | 关闭(单实例) |
| `--no-color` | 禁用颜色输出 | 关闭(即默认带色) |
| `--interval N` | 刷新间隔(秒) | 1.0(1Hz) |
| `--max-seconds N` | 运行 N 秒后自动退出(测试用) | 0(持续运行) |

`Ctrl+C` 退出。

## 输出示例

### 单实例模式

```
[09:46:10] ● WORKING    (AGENT)
```

### 多实例模式

```
[10:14:56] ● WORKING     (AGENT) | TRAE
[10:13:04] ● OTHER       · 等待确认 (AGENT) | TRAE-CN
```

状态颜色:

| 状态 | 颜色 | 含义 |
|---|---|---|
| IDLE | 黄色 | 会话空闲,无进行中请求 |
| WORKING | 绿色 | AI 正在处理(思考 / 生成 / 工具调用) |
| OTHER | 红色 | 其他需关注情形(等待确认 · 取消中 · 错误) |

## 架构

```
CLI Entry (main.py)
    ├── Detector       定位最近活跃的 TRAE 实例
    ├── LogFileSource  tail ai-agent 日志,产出 RawEvent
    ├── StateMachine   RawEvent → IDLE/WORKING/OTHER
    └── AnsiRenderer   单行原地刷新 + 颜色
```

- 后台线程读日志喂状态机,主线程按固定频率渲染,渲染与事件读取解耦。
- 因此即使 AI 空闲(无新事件)也能持续 1Hz 刷新。

## 已知限制(v1)

1. **模式推断简化**: WORKING 时统一标记为 AGENT,暂不区分 CHAT/SOLO。
2. **仅 Windows**: macOS/Linux 需重新实现 Detector。
3. **单实例**: 只监控最近活跃的一个 TRAE,不列出全部实例。
4. **日志格式依赖**: TRAE 升级若改变日志字段名,解析规则需同步更新。

## 文档

- [需求和分析](docs/需求和分析.md)
- [技术调研](docs/技术调研.md)
- [实施计划 - 核心链路](docs/实施计划-核心链路.md)
- [实施计划 - 完整 CLI](docs/实施计划-完整CLI.md)
