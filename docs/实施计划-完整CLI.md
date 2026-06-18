# 实施计划 - 完整 v1 CLI 工具

## 目标

在核心链路(Detector + LogFileSource)基础上,实现:
1. **State Machine**: 原始事件 → IDLE/WORKING/OTHER 三态聚合
2. **AnsiRenderer**: 终端单行原地刷新 + 颜色
3. **CLI Entry**: 参数解析 + 1Hz 主循环

最终输出可运行的命令行工具,形如:
```bash
python -m src.main
# 或
python watch_trae.py
```

## 模块设计

### 1. State Machine (状态聚合器)

**职责**: 将 LogFileSource 吐出的 `RawEvent` 聚合为 IDLE/WORKING/OTHER 三态。

**输入**: `Iterator[RawEvent]`(来自 LogFileSource)

**输出**:
```python
@dataclass
class StateEvent:
    status: str  # "IDLE" | "WORKING" | "OTHER"
    label: str  # OTHER 时的细分标签,如 "等待确认" / "错误" / "取消中"
    timestamp: datetime  # 最后一次状态更新的时间
    mode: str | None  # "CHAT" | "AGENT" | "SOLO" | None
```

**核心方法**:
```python
class StateMachine:
    def __init__(self):
        self._current: StateEvent = StateEvent(
            status="IDLE", label="", timestamp=datetime.now(), mode=None
        )
    
    def feed(self, event: RawEvent) -> StateEvent | None:
        """喂入一个原始事件,若状态发生变化则返回新状态,否则 None。"""
        ...
```

**状态转换规则**:

| 原始事件 | 新状态 | 标签 |
|---|---|---|
| RUN | WORKING | (推断模式) |
| FINISH | IDLE | 空 |
| STOP | OTHER | "取消中" |
| CONFIRM_NEEDED | OTHER | "等待确认" |
| ERROR | OTHER | "错误" |

**模式推断**(v1 简化版):
- 暂不做精细推断,`mode` 留空或固定为 `"AGENT"`(因为大部分状态事件都来自 agent 链路)
- v2 可根据日志上下文(solo_agent / do_create_cloud_agent_task 等信号)细化

### 2. AnsiRenderer (终端渲染器)

**职责**: 将 `StateEvent` 渲染为终端单行原地刷新 + 颜色。

**核心方法**:
```python
class AnsiRenderer:
    def render(self, state: StateEvent, instance: TraeInstance) -> None:
        """原地刷新渲染一行状态。"""
        ...
```

**渲染格式**(需求文档 §2.2 示例):
```
[14:32:07] ● WORKING   (AGENT)
```

**颜色映射**:
- IDLE → 黄色
- WORKING → 绿色
- OTHER → 红色

**实现要点**:
- 使用 `\r` 回到行首 + 清空当前行(`\033[K`)实现原地刷新
- 使用 `colorama` 初始化 Windows ANSI 颜色支持
- 每次渲染前输出 `\r\033[K`,避免上次内容残留

### 3. CLI Entry (命令行入口)

**职责**: 参数解析 + 1Hz 主循环,串联所有模块。

**参数**:
```
python -m src.main [--no-color] [--interval 1.0]
```

**主循环伪代码**:
```python
detector = Detector()
instance = detector.detect()
if not instance:
    print("未发现 TRAE 实例")
    exit(1)

source = LogFileSource(instance)
state_machine = StateMachine()
renderer = AnsiRenderer(no_color=args.no_color)

last_render_time = 0
for raw_event in source.start():
    new_state = state_machine.feed(raw_event)
    
    # 1Hz 节流:即使有新事件,也最多每秒刷新一次
    now = time.monotonic()
    if now - last_render_time >= args.interval:
        last_render_time = now
        current = state_machine.current()
        renderer.render(current, instance)
```

**关键点**:
- 1Hz 节流在 CLI 层,而不是 LogFileSource 层(Source 应该尽快吐出事件)
- State Machine 内部缓存 `_current`,即使没有新事件,CLI 也能周期性调用 `renderer.render()`(例如显示"已 IDLE 5 分钟")
- `Ctrl+C` 捕获:`signal` / `KeyboardInterrupt`,优雅退出

## 项目结构(新增)

```
src/
├── __init__.py
├── models.py           # TraeInstance, RawEvent, StateEvent
├── detector.py         # ✅ 已完成
├── log_source.py       # ✅ 已完成
├── state_machine.py    # 新增
├── renderer.py         # 新增
└── main.py             # 新增: CLI 入口
```

可选:顶层 `watch_trae.py` 作为简易启动脚本,内容为 `from src.main import main; main()`。

## 实施步骤

### 阶段 1: 扩展数据模型,实现 State Machine ✅
- [x] 在 `models.py` 中定义 `StateEvent`
- [x] 创建 `src/state_machine.py`
- [x] 实现状态转换规则(RUN/FINISH/STOP/CONFIRM_NEEDED/ERROR → IDLE/WORKING/OTHER)
- [x] 验证: 手动构造 RawEvent 序列,状态转换与去重正确

### 阶段 2: 实现 AnsiRenderer ✅
- [x] 创建 `src/renderer.py`
- [x] 实现单行原地刷新(`\r\033[K`)
- [x] 实现颜色映射(IDLE 黄 / WORKING 绿 / OTHER 红)
- [x] 初始化 `colorama`(Windows ANSI 支持)

### 阶段 3: 实现 CLI Entry ✅
- [x] 创建 `src/main.py`
- [x] 参数解析(`argparse`: --no-color / --interval / --max-seconds)
- [x] 主循环:Detector → LogFileSource → StateMachine → AnsiRenderer
- [x] 1Hz 刷新逻辑(线程解耦,见下方修正)
- [x] `KeyboardInterrupt` 捕获,优雅退出
- [x] 创建顶层 `watch_trae.py` 启动脚本

### 阶段 4: 端到端测试 ✅
- [x] 运行 `python -m src.main`,观察实时状态刷新
- [x] 空闲状态持续 1Hz 刷新(验证线程解耦修复)
- [x] 测试颜色(默认开启)
- [x] 测试 `--no-color`(无 ANSI 码,文本干净)

### 阶段 5: 文档和收尾 ✅
- [x] 创建 `README.md` 使用说明
- [x] 更新 `需求和分析.md` 待办项
- [x] 记录已知限制

## 实施中发现并修正的问题

1. **渲染必须与事件读取解耦**(重要): 初版主循环完全由事件驱动(`for event in source.start()`),AI 空闲无新事件时 `source.start()` 阻塞在 sleep,导致状态行永不刷新,违反 §2.2 的 1Hz 持续刷新要求。修正为: 后台线程读日志喂状态机,主线程按固定频率渲染当前状态。用 `threading.Lock` 保护状态机的并发读写。

## 下一阶段扩展: Agent 四工具监控 ✅

已在 v1 CLI 基础上完成从 TRAE 专用监控到 Agent 工具监控的扩展。

### 目标

固定展示四类工具状态:

```text
TRAE
TRAE-CN
CODEX-CLI
CLAUDE-CLI
```

找不到数据源时不退出,对应行显示 `OTHER · 未发现数据源`。

### 实现内容

- [x] 将入口从 `watch_trae.py` 改为 `watch_agents.py`,旧入口不保留兼容别名。
- [x] `src/main.py` 改为固定四工具监控循环,移除 `--multi` 入口分支。
- [x] 新增 `src/monitors.py`,把 TRAE / TRAE-CN 的现有日志监控包装为统一 Monitor。
- [x] 新增 `src/cli_source.py`,实现 CODEX-CLI / CLAUDE-CLI 只读会话 JSONL 监控。
- [x] 新增 `src/process_probe.py`,在 CLI 会话日志缺失时通过 Windows 进程名做兜底判定。
- [x] `src/renderer.py` 支持固定输出顺序和无 `TraeInstance` 的产品名渲染。
- [x] `src/state_machine.py` 增加 `set_state`,用于未发现数据源等无法由 RawEvent 推断的状态。
- [x] 更新 `README.md`、`docs/需求和分析.md`、`docs/技术调研.md` 记录新行为和技术路径。

### 状态判定策略

| 工具 | 主数据源 | 兜底策略 | 数据源缺失 |
|---|---|---|---|
| TRAE | `%APPDATA%\Trae\logs\**\Modular\ai-agent_*_stdout.log` | 无 | `OTHER · 未发现数据源` |
| TRAE-CN | `%APPDATA%\Trae CN\logs\**\Modular\ai-agent_*_stdout.log` | 无 | `OTHER · 未发现数据源` |
| CODEX-CLI | `CODEX_HOME` 或 `~/.codex` 下的 `.jsonl` 会话文件 | 进程名包含 `codex` | `OTHER · 未发现数据源` |
| CLAUDE-CLI | `~/.claude/projects` 或 `~/.claude` 下的 `.jsonl` transcript | 进程名包含 `claude` | `OTHER · 未发现数据源` |

CLI 工具当前采用保守只读策略: 最近会话 JSONL 在短窗口内有写入时显示 `WORKING`,否则显示 `IDLE`;无日志但发现进程时显示 `OTHER · 运行中/状态未知`。

### 验证结果

已通过以下命令验证:

```bash
python -m compileall src watch_agents.py
python watch_agents.py --no-color --interval 0.2 --max-seconds 0.6
```

短时运行输出确认固定四行展示正常,CODEX / CLAUDE 数据源缺失或历史 transcript 场景均能兜底显示。

## 验收标准

1. ✅ 运行 `python -m src.main` 后,终端单行原地刷新显示 TRAE AI 状态
2. ✅ 状态包含:时间戳、圆点、状态(带颜色)、模式
3. ✅ IDLE 黄色、WORKING 绿色、OTHER 红色
4. ✅ 在 TRAE 中触发 AI 操作时,状态在 2 秒内从 IDLE 变为 WORKING
5. ✅ 1Hz 刷新频率,CPU 占用低
6. ✅ `Ctrl+C` 能优雅退出

## 依赖

需要安装:
```bash
pip install colorama
```

## 已知限制(v1 容忍)

1. **模式推断简化**: 当前不区分 CHAT/AGENT/SOLO,统一显示 AGENT 或留空。v2 可用日志上下文细化。
2. **事件分类误报**: `_classify` 会误判 JSON payload 中的 `task_failed` 字面量。State Machine 层已按 RUN/FINISH 主链路聚合,误报率可接受。
3. **无多实例列表**: 只监控最近活跃的单个实例,不展示所有运行中的 TRAE。
4. **Windows 专属**: 仅支持 Windows,macOS/Linux 需重新实现 Detector。

## 预期时间

总计约 70 分钟(1 小时 10 分钟),完成 v1 可运行工具。
