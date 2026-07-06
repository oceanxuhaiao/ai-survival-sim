# M5: Claude Code 自动化接入

> 让 Claude Code (开发者 AI) 通过 MCP 协议直接看到并操控本游戏界面,方便调试 UI 行为。
> 跟游戏内 NPC 用的 gemma2:2b 完全解耦 —— 两个 AI 各管各的。

## 架构

```
┌─────────────────┐  stdio (MCP 协议)  ┌──────────────────────┐
│  Claude Code    │ ◄────────────────► │  python -m src.main  │
│  (VS Code/CLI)  │                    │   --m5 --headless    │
└─────────────────┘                    └──────────┬───────────┘
                                                  │ in-proc (daemon 线程)
                                                  ▼
                                        ┌──────────────────────┐
                                        │  Game (pygame)        │
                                        │  - 主循环(主线程)    │
                                        │  - MCP server(daemon)│
                                        │    └─ 同步 dispatch   │
                                        │  - gemma2:2b AI(独立)│
                                        └──────────────────────┘
```

- **MCP server** 跑在 daemon 线程,stdio 跟 Claude Code 通信
- **同步 dispatch**:actions 都是轻量短操作(<50ms),MCP 线程直接调 `actions.dispatch(game, ...)` 处理 tool call
- **白盒优先**:`get_game_state()` 拿结构化 JSON,`click_button("name")` 按名字触发,避免 OCR/DPI
- **截图兜底**:`get_screenshot(region)` 给 Claude Code 自己视觉确认(返回 base64 PNG)
- **游戏默认暂停**:`--m5` 启动后 `paused=True`,所有时间推进由 `tick(n)` 控制;`set_time_mult(n)` 才会 unpause

## 安装

```bash
pip install -r requirements.txt
# 装好 mcp>=1.0
```

## 启动游戏(M5 模式)

```bash
python -m src.main --headless --m5
```

启动后:
- 游戏无窗口(headless)
- 默认暂停(`self.paused = True`),所有时间推进由 Claude Code 通过 `tick(n)` 触发
- MCP server 在 stdio 上监听,等待 Claude Code 接入
- 诊断输出走 stderr(避免污染 MCP 协议的 stdout 流)

## 挂到 Claude Code

把 `mcp/game-mcp.json` 内容复制到 Claude Code 的 MCP 配置里:

| Claude Code 客户端 | 配置文件位置 |
|---|---|
| VS Code 扩展 | `.vscode/mcp.json`(工作区)或 User settings |
| Claude Code CLI | `~/.claude/mcp.json` 或 `~/.config/claude/mcp.json` |

配置内容:
```json
{
  "mcpServers": {
    "ai-survival-sim": {
      "command": "python",
      "args": ["-m", "src.main", "--m5", "--headless"],
      "cwd": "<项目根目录>",
      "env": {
        "SDL_VIDEODRIVER": "dummy",
        "PYTHONUNBUFFERED": "1"
      }
    }
  }
}
```

挂上后,Claude Code 工具列表会出现 `ai-survival-sim::xxx` 12 个 tool。

## 12 个 tool 速查

| Tool | 类别 | 说明 |
|---|---|---|
| `get_game_state()` | 读 | 返回 tick / 玩家属性 / 时间 / 实验员状态 / 最后决策 |
| `get_screenshot(region)` | 读 | base64 PNG。region ∈ {full, scene, status, decision, experimenter} |
| `list_buttons()` | 读 | 列出所有可点击按钮(name + rect + center) |
| `click_button(name)` | 写 | 按名字点实验员面板按钮 |
| `click_pixel(x, y)` | 写 | 兜底:按屏幕像素点 |
| `press_key(key)` | 写 | Tab/Enter/Escape/Backspace/i/n/e/s/w |
| `type_text(text)` | 写 | 输入文本(需先 `press_key("i")` 进 input mode) |
| `set_time_mult(n)` | 写 | n ∈ {1,2,4,5,8},同时 unpause |
| `inject_instruction(text)` | 写 | 注入 gemma2:2b AI 指令(下次 AI tick 看到) |
| `save_game()` | 写 | 存到 `./saves/latest.json` |
| `load_game()` | 写 | 从 `./saves/latest.json` 读 |
| `tick(n)` | 写 | 确定性推进 n tick(主循环外手动) |

## 典型调试场景

### 场景 1: 我改了一个面板颜色,要看效果

> "把游戏跑起来,截图给我看,确认实验员面板的 '暂停' 按钮在 paused 状态是红色"

Claude Code 内部会:
1. 启动游戏(`--m5 --headless`)
2. `get_screenshot(region="experimenter")` → 看图
3. `set_time_mult(1)` 保持运行
4. `click_button("toggle_pause")` → 触发 paused
5. `get_screenshot(region="experimenter")` → 再次看图,对比颜色

### 场景 2: 玩家饿死后 UI 表现对吗

> "把玩家 hunger 设成 0,推进几 tick,截图看 Game Over 界面"

```python
# Claude Code 自己拼出来的 tool call 序列:
set_time_mult(1)
click_button("step")  # 或 tick(n) 多步
# 等 game over 触发
get_screenshot(region="full")
```

### 场景 3: 验证 save/load 往返

> "存档,改玩家位置到 (1,1),再读档,确认位置回到 (20,14)"

```python
save_game()
# 通过内部机制改 world(不暴露 tool 给外部改 world,只能靠 tick 累积)
# 这里 Claude Code 会用 tick 推进 + 截图对比
# 或者直接用 click_button("save") + click_button("load") 验证流程
```

## 自己跑 smoke

不连 Claude Code,直接看主链路通不通:

```bash
python -m examples.m5_smoke
```

输出 8 步验证:
1. `get_game_state` 拿初始状态
2. `list_buttons` 列 11 个按钮
3. `inject_instruction` 注入文本
4. `set_time_mult(5)` 切到 5x
5. `tick(60)` 推进 60 tick
6. `get_screenshot(full)` 截全屏
7. `click_button(toggle_pause)` 触发暂停
8. 错误路径 `click_button(no_such_button)` 验证 error 字段

## 设计约束 / 已知限制

- **默认暂停**:`--m5` 启动后 `paused=True`,所有时间推进由 Claude Code 控制。`set_time_mult` 才会 unpause。
- **pygame banner 污染 stdout**:`pygame.init()` 会向 stdout 输出版本号 banner,代码用 OS 级 `dup2` 临时把 fd 1 指向 fd 2 屏蔽。Claude Code 端应忽略无法解析为 JSON 的行(本项目 `examples/m5_stdio_e2e.py` 就是这么做的)
- **输入模式**:`type_text` 前必须 `press_key("i")`;输完 `press_key("Enter")` 提交,`press_key("Escape")` 取消
- **视角解耦**:MCP 工具操控的是 UI 层(实验员面板),不影响 gemma2:2b 的内部决策循环;`inject_instruction` 是唯一让两边交互的桥梁
- **同步 dispatch 假设**:MCP 线程直接同步调 actions 处理器,依赖 actions 都是轻量短操作(<50ms)。如果未来加长任务(>50ms),需改回 queue + 主循环 drain 模式
- **VLM 暂未集成**:复杂视觉理解(模糊字体、动画帧)目前由 Claude Code 自带视觉能力处理;后续如果需要本地 VLM 兜底,在 `src/automation/snapshot.py` 加 `describe_screenshot()` 即可

## 单元测试

```bash
pytest tests/unit/test_automation_*.py -v
```

测试覆盖:
- `test_automation_protocol.py` (4): McpAction 数据结构 + queue 基础
- `test_automation_snapshot.py` (6): 状态采集 + 5 个 region 截图
- `test_automation_actions.py` (27): 12 个 tool 的纯函数行为
- `test_automation_mcp.py` (4): server 线程启停 + schema 数量

## e2e 测试

```bash
python -m examples.m5_stdio_e2e
```

启动真子进程,走 MCP 协议,验证 8 步:initialize / tools/list / get_game_state / click_button / 二次 get_game_state / tick(5) / get_screenshot / 错误路径。

## 文件清单

```
src/automation/
├── __init__.py          # 包说明
├── protocol.py          # McpAction 数据类 + queue(预留 hook)
├── snapshot.py          # get_game_state + get_screenshot
├── actions.py           # 12 个 act_<tool>(game, args) + dispatch
└── mcp_server.py        # stdio MCP server (build_server + McpServerThread)

src/main.py              # +--headless --m5 旗标 + stdout dup2 + MCP server 启停
examples/m5_smoke.py     # 直接调 dispatch 的 smoke demo
examples/m5_stdio_e2e.py # 真 stdio MCP e2e
mcp/game-mcp.json        # Claude Code MCP 配置示例
tests/unit/test_automation_*.py  # 单元测试
```

## 升级路径(后续可能)

| 需求 | 方案 |
|---|---|
| 多客户端同时连 | MCP server 拆成独立子进程 + socket 通信 |
| 长任务 action(>50ms,如"等 N tick") | 改回 queue + 主循环 drain 模式(预留 hook `_drain_mcp_queue` 已就位) |
| 视觉描述本地化 | snapshot.py 加 `describe_screenshot()` 调本地 VLM(Qwen2.5-VL) |
| 视觉回归测试 | screenshot 加 hash + 跟 golden image 对比 |
| MCP server 想拿游戏内部状态 | 在 actions.py 加专用 tool,白盒返回即可 |
| 跨平台(headless 在 macOS/Linux) | `pygame` + `SDL_VIDEODRIVER=dummy` 跨平台已支持,无需改动 |
| 屏蔽 pygame banner 给 stdout 客户端 | 客户端需忽略非 JSON 行;或加 `outfilter` 在 MCP server 入口过滤 |
