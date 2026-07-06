# AI 生存模拟实验 · 设计文档

**日期**：2026-07-06
**状态**：设计完成，待实现

---

## 1. 项目目标

基于 pygame 构建一个 AI 生存模拟沙盒，AI 角色由本地语言模型（计划 `gemma2:2b`，待用户最终确认）控制。玩家作为**实验员**观察 AI 在多种条件（基础需求、资源分布、昼夜循环、记忆）影响下的自主行为，并通过实验员控件调整环境做对照实验。

## 2. 验收清单

### 2.1 核心展示（用户原始要求）

1. ✅ 2D 俯视角游戏场景
2. ✅ 像素小人角色形象（12×12 像素，4 方向行走帧）
3. ✅ 角色状态显示界面（hunger/thirst/energy + 位置 + 背包 + 视野统计 + 记忆 + 决策次数 + 运行时长）
4. ✅ 角色所有决策过程显示界面（历史 10 条滚动 + 当前决策高亮，含感知/思考/动作 + 解析状态）

### 2.2 AI 真实性（实验核心）

5. ✅ **角色由真实本地大语言模型驱动**（不是规则版假 AI）。通过 ollama HTTP API 调用，约每 2 秒决策一次；模型选择 `gemma2:2b` 或同等规模的本地模型（待用户最终确认）。

### 2.3 实验员能力

6. ✅ **实验员控制面板**：暂停/继续、单步、时间倍率（1×/2×/5×）、资源位置移动、AI 指令注入。

### 2.4 持久化

7. ✅ **存档与加载**：完整游戏状态（地图、实体、玩家、记忆、决策历史）可序列化为 JSON 读档。

### 2.5 游戏完整性

8. ✅ **完整游戏循环**：hunger/thirst/energy 任一归零触发 game over，显示死因并提供"重开/加载存档"选项；资源有再生机制；昼夜循环可正常推进（1 tick = 1 游戏分钟，1 游戏日 ≈ 48 现实分钟）。

---

## 3. 头脑风暴决策摘要（13 题）

| # | 议题 | 决定 |
|---|---|---|
| 1 | 初始场景 | A. 生存向（hunger/thirst/energy 三个核心数值） |
| 2 | 感知方式 | C. 混合感知（局部视野 6 格 + 抽象状态 + 长期记忆） |
| 3 | 动作集 | C. 富动作集（move/pickup/consume/sleep/wait/remember_location/explore_mode + schema 占位 talk/build） |
| 4 | 世界内容 | B. 资源散布（果树×3、灌木×2、池塘×1、河流×1、洞穴×1、大树下×2） |
| 5 | 决策节奏 | A 起步迭代到 C（固定间隔 2 秒，v2 加事件触发） |
| 6 | 玩家角色 | C. 实验员（暂停/单步/调时间倍率/移动资源/注入指令） |
| 7 | 决策显示 UI | B. 分层实时面板（上方历史 10 条 + 下方当前决策高亮） |
| 8 | 状态面板内容 | B. 完整数值（数值 + 位置 + 背包 + 视野统计 + 记忆 + 决策次数 + 运行时长） |
| 9 | 地图布局 | A. 网格 + 瓦片渲染，中等大小 40×30 |
| 10 | 模型输出 | A. JSON 结构 + 三级容错回退 |
| 11 | 视野半径 | 6 格 |
| 12 | 时间系统 | B. 游戏内时间（1 tick = 1 游戏分钟，含日夜色温与 night 视野缩短） |
| 13 | 存档 | B. JSON 手动存档/加载 |

---

## 4. 整体架构

### 4.1 模块清单

```
src/
├── main.py            # Game 主类，启动 + 主循环
├── config.py          # 常量（地图大小、视野半径、tick 间隔等）
├── world/
│   ├── world.py       # World 状态（地图、时间、历史）
│   ├── entities.py    # Player / FoodTree / Bush / Water / RestSpot
│   └── tiles.py       # 地图格子类型（草地/水/树/洞穴）
├── ai/
│   ├── controller.py  # AIController：调度、prompt、解析
│   ├── prompt.py      # prompt 模板与组装
│   └── parser.py      # AI 输出 JSON 容错解析
├── render/
│   ├── scene.py       # 主场景渲染（瓦片地图 + 角色 + 物体）
│   ├── ui_panels.py   # 状态面板 + 决策日志 + 实验员控件
│   └── theme.py       # 颜色、字体、日夜色温
├── persistence.py     # JSON 存档/读档
└── ollama_client.py   # 调 ollama HTTP API
```

### 4.2 主循环（每帧 60fps）

```
[frame N]
  1. events = pygame.event.get()
  2. world.apply_inputs(events)            # 实验员控制写入 World
  3. world.tick()                          # 时间推进 + 数值衰减 + AI 移动
  4. if (now - last_ai_call) >= 2秒 且 AI 空闲:
       ai_controller.dispatch(snapshot)    # 异步发起 AI 调用
       last_ai_call = now
  5. ai_controller.poll_result()
     if 有结果: world.apply_ai_action(action); history.append(decision)
  6. render_scene(world)
  7. render_panels(world)
  8. pygame.display.flip()
```

### 4.3 关键设计点

- **快照**：AI 调用时 deep-copy 一份 `WorldSnapshot`（只读视图：视野内物体 + 抽象状态 + 记忆），AI 工作期间不阻塞主循环
- **持续动作**：AI 返回 `move(north)` 后，角色在两个 AI 决策之间持续向北走（每 tick 一格），直到新决策覆盖
- **AI 调度**：用 `pygame.time.get_ticks()` 而非线程——更可控，更易调试
- **历史**：决策日志只保留最近 200 条环形缓冲，存档时只写入最近 50 条

---

## 5. World 数据模型

### 5.1 地图与格子

- **结构**：`tiles[y][x]` 是 `TileType` 枚举：`GRASS` / `WATER` / `TREE` / `CAVE`
- **默认布局**（40×30）：
  - 整张地图默认 `GRASS`
  - 1 条河流横贯中部（`y=15` 一行连续 `WATER`，约 20 格长）
  - 1 个池塘（左下角 3×3 的 `WATER` 块）
  - 1 个洞穴（左上角 2×2 的 `CAVE` 块）
  - 2 棵大树（`TREE` 单格，仅作为休息点）
  - 其余资源是 `Entity`，叠在静态格子之上
- **边界**：硬墙（走到地图边缘的 `move` 被拒绝，记入决策日志）

### 5.2 实体

| 类型 | 数量 | 关键属性 | 备注 |
|---|---|---|---|
| `FoodTree` | 3 | `food_amount: int` | 初始 3-5 个，吃光后 60 游戏分钟再生 1 个 |
| `Bush` | 2 | `food_amount: int` | 初始 2-3 个，再生 30 分钟 |
| `WaterSource` | 1（池塘）+ 1（河流） | `is_finite: bool = False` | 无限水，但每次 `consume(water)` 只解渴 25 点 |
| `RestSpot` | 1（洞穴）+ 2（大树下） | `comfort: int` | 洞穴 +30/次，大树下 +15/次 |

### 5.3 Player 状态

```python
@dataclass
class PlayerState:
    position: Position          # 当前格 (x, y)
    hunger: int = 70            # 0-100，100=饱，0=饿死
    thirst: int = 70
    energy: int = 100           # 0-100，0=累死
    inventory: list[Item]       # 拾取但未消费的物品
    memory: list[MemoryEntry]   # 记住的位置
    current_action: Action      # 当前持续执行的动作
    action_ticks_left: int      # 还剩多少 tick 执行当前动作
```

**衰减**（每游戏分钟 = 每 tick）：
- `hunger -= 0.3`
- `thirst -= 0.4`
- `energy -= 0.1`（移动时 `-0.2`）

任一数值到 0 触发 game over。

**初始位置**：`(20, 15)`（地图中央，靠河）。初始数值：hunger=70, thirst=70, energy=100。

**v1 交互规则**（避免 `pickup` 歧义）：
- 站到 `FoodTree`/`Bush` 邻格（4-邻接）→ 可用 `consume(food)`，每次消耗该实体 1 份食物，hunger +=30
- 站到 `WaterSource` 邻格 → 可用 `consume(water)`，thirst +=25（水不消耗）
- 站到 `RestSpot` 上 → 可用 `sleep()`，energy += comfort（30 或 15）
- `pickup(item_id)` 在 v1 **无实际物品可拾取**，保留 schema 占位，触发时返回 `action_status="noop"`（v2 接入动物尸体/掉落物后激活）

### 5.4 时间

```python
@dataclass
class GameTime:
    total_minutes: int
    hour: int       # 0-23
    day: int        # 第几天
    phase: str      # dawn/morning/afternoon/evening/night
```

日夜配色：

| 阶段 | 游戏小时 | 背景色 | 视野效果 |
|---|---|---|---|
| dawn | 5-7 | 淡橙 | 正常 |
| morning | 7-12 | 亮 | 正常 |
| afternoon | 12-17 | 暖白 | 正常 |
| evening | 17-19 | 橙红 | 正常 |
| night | 19-5 | 深蓝 | 视野半径 6 → 3 |

### 5.5 World 关键方法

- `world.tick()` — 推进时间、衰减数值、执行当前 action 的 1 tick 步进
- `world.snapshot_for_ai() -> WorldSnapshot` — 深拷贝一帧只读视图
- `world.apply_ai_action(action)` — 解析 action、写回 player state、记入 history
- `world.to_dict() / from_dict()` — 存档用

### 5.6 History 条目

```python
@dataclass
class DecisionEntry:
    tick: int
    game_time_minutes: int
    snapshot_summary: str      # 当时的关键状态
    perception: str            # AI 看到的（视野摘要）
    thought: str               # AI 的思考过程
    action: dict               # AI 决定的动作 + 参数
    parse_status: str          # "ok" / "fallback" / "failed"
    state_snapshot: dict       # 决策时完整状态（离线分析用）
    action_status: str         # "executed" / "blocked" / "failed"
```

---

## 6. AI 控制器

### 6.1 Prompt 结构（两段式）

**System 段**（每次会话固定，约 400 tokens）：

```
你是生存游戏中的一个像素小人"小蓝"。你的目标是活下去。

【核心数值】
- hunger: 0-100, 100=饱, 0=饿死
- thirst: 0-100, 100=不渴, 0=渴死
- energy: 0-100, 100=精力充沛, 0=累死

【世界规则】
- 40x30 网格,你只能在格子间移动
- 视野半径6格,只能看到这范围内的物体(用相对坐标)
- 每2秒你会重新决策一次,两次决策之间你会持续执行上一个动作

【可用动作】必须严格输出JSON:
{"perception":"<1句:你看到什么>",
 "thought":"<2-3句:推理,包括对状态的判断>",
 "action":"<动作名>",
 "params":{...}}

动作清单:
  move(dir)         dir ∈ {north,south,east,west}
  pickup(item_id)   拾取脚下或视野内的可拾取物
  consume(type)     type ∈ {food,water},吃一个食物/喝一次水
  sleep()           在脚下必须是 rest_spot,恢复 energy
  wait()            原地等待1 tick
  remember_location(name,type) 把当前位置和 type 记入长期记忆
  explore_mode()    进入主动探索模式:优先往未探索方向走

【示例】
输入: hunger=30, 视野内有 food_tree@N2
输出: {"perception":"北边2格有果树,3个果实",
       "thought":"饥饿值30偏低,需要立即进食,走过去摘果子",
       "action":"move","params":{"dir":"north"}}
```

**User 段**（每 2 秒重组一次，约 300-600 tokens 视记忆长度）：

```
=== 状态 ===
tick 1234 | 第2天 14:30 | phase: afternoon
hunger:62 thirst:45 energy:88
位置: (10,15) | 背包:[] | 当前动作:move(north) 还剩3 tick

=== 视野内 (半径6) ===
- food_tree@(10,11) 距离N4 剩3果
- bush@(13,16) 距离E3R1 剩2果
- rest_spot@(8,15) 距离W2 (大树下,comfort=15)
- water@(5,15) 距离W5 (河流段)

=== 长期记忆 (3条) ===
- "north_food": food_tree@(10,11) 最后见 tick 1200
- "home_cave": rest_spot@(2,2) 最后见 tick 500
- "east_pond": water@(28,28) 最后见 tick 800

=== 决策 (输出JSON) ===
```

### 6.2 视野编码

```python
def encode_visible(world, player, radius=6):
    lines = []
    for e in entities_in_radius(player.pos, radius):
        rel = relative_direction(player.pos, e.pos)  # "N4", "E3R1", etc.
        lines.append(f"- {e.type}@{rel} {e.summary()}")
    return "\n".join(lines) or "(空)"
```

`relative_direction` 输出紧凑形式：`N`, `S`, `E`, `W`, `NE3`, `SW2` 等。

### 6.3 输出 JSON Schema（强校验）

```python
ACTION_SCHEMA = {
    "move":               {"required": ["dir"],    "dir_enum": ["north","south","east","west"]},
    "pickup":             {"required": ["item_id"]},
    "consume":            {"required": ["type"],   "type_enum": ["food","water"]},
    "sleep":              {"required": [],         "tile_required": "rest_spot"},
    "wait":               {"required": []},
    "remember_location":  {"required": ["name","type"]},
    "explore_mode":       {"required": []},
}
```

### 6.4 解析与容错（三级回退）

1. 尝试 `json.loads` → 校验字段 → 校验 action 在白名单 → 返回
2. 失败 → 正则提取 `"action":"xxx"` 和 `"params":{...}` → 重新组装
3. 失败 → 写入 history `parse_status="failed"`，本轮 `action=wait`

每级失败在决策面板高亮（橙色 `⚠` 或红色 `✗`）。

### 6.5 Ollama 客户端

- HTTP POST `http://localhost:11434/api/chat`
- 参数：`model="gemma2:2b"`（待最终确认）、`format="json"`、`stream=false`、`options={"temperature":0.7,"num_ctx":2048}`
- 超时：5 秒
- 调用：`ai_controller.dispatch(snapshot)` 立即返回 Future；`ai_controller.poll_result()` 在主循环每帧调用

---

## 7. UI 与渲染

### 7.1 窗口布局

```
+----------------------------------+----------------------+
|                                  |   状态面板 (上)      |
|                                  |                      |
|     游戏场景                      |----------------------|
|     (左, 960×720)                |   决策日志 (中)      |
|     40 格宽 × 30 格高             |                      |
|     每格 24×24 像素              |----------------------|
|     视野高亮叠加                  |   实验员控件 (下)    |
+----------------------------------+----------------------+
```

总窗口 **1280×720**。左侧游戏场景 960×720，右侧面板 320×720。

### 7.2 瓦片与实体渲染（v1 色块，v2 换 sprite）

| 元素 | 渲染 |
|---|---|
| `GRASS` | 深绿 `#3a5f3a` |
| `WATER` | 蓝 `#3a7fbf`，轻微波纹动画 |
| `TREE`（休息点） | 深绿圆冠 + 棕干 |
| `CAVE` | 深灰半圆 + 黑洞口 |
| `FoodTree` | 橙色树冠（果实数越多冠越大） |
| `Bush` | 浅绿小丛 |
| `Player` | **12×12 像素小蓝人**，4 方向行走帧（v1 用 2 帧切换） |

### 7.3 视野半径可视化

玩家周围 6 格范围：半透明黄色高亮叠加层。

### 7.4 状态面板

```
┌─ 小蓝 状态 ─────────────┐
│ tick 1234  第2天 14:30   │
│ phase: afternoon         │
│ ────────────────────    │
│ hunger  ██████░░░  62   │
│ thirst  ████░░░░░  45   │
│ energy  █████████  88   │
│ ────────────────────    │
│ 位置 (10,15)  背包: 空  │
│ 视野内 4 物体            │
│ 记忆 3 位置              │
│ 决策 #617  运行时 41m12s │
└────────────────────────┘
```

数值条配色：>60 绿 / 30-60 黄 / <30 红。

### 7.5 决策日志面板

```
┌─ 历史 (最近10条) ──────────────────────┐
│ t=1234 [ok]  move(N)  饥饿下降,先去果子│
│ t=1232 [ok]  move(N)  继续北上靠近果树  │
│ t=1230 [⚠]   consume  喝水解渴          │
│ ...                                       │
├─ 当前决策 ──────────────────────────────┤
│ 感知: N4 果树3果, E3 灌木2果, W2 大树下│
│ 思考: 饥饿62不急,先去近处摘果子         │
│ 动作: move(north)                        │
│ 解析: ok                                  │
└──────────────────────────────────────────┘
```

状态图标：`[ok]` 绿 / `[⚠]` 橙（解析回退）/ `[✗]` 红（解析失败）。

### 7.6 实验员控件

```
┌─ 实验员控制 ─────────────────────┐
│ [暂停/继续]  [单步]               │
│ 时间倍率:  [1×] [2×] [5×]         │
│ [保存]      [加载]                │
│ ──────────────────────────       │
│ 选中实体: food_tree #1            │
│   [N] [E] [S] [W] 移动选中物体    │
│ ──────────────────────────       │
│ 注入指令:                         │
│ [______________________] [发送]   │
└──────────────────────────────────┘
```

- **暂停**：游戏不动 + AI 不调用（冻结）
- **单步**：触发一次 AI 决策 + 推进一帧
- **时间倍率**：加速 tick 速率（5× = 0.4 现实秒/tick）
- **移动资源**：选中实体后方向键瞬移
- **注入指令**：把字符串塞进 AI 下次 user prompt 顶部

### 7.7 日夜渲染

整张场景按 `phase` 叠加 alpha 30% 的色温层：

| 阶段 | 叠加层 | 额外效果 |
|---|---|---|
| dawn | 淡橙 | — |
| morning | 透明 | — |
| afternoon | 极淡黄 | — |
| evening | 橙红 | — |
| night | 深蓝 | 视野外 6 格全暗（黑色 alpha 70%） |

---

## 8. 持久化

### 8.1 存档内容（JSON）

```json
{
  "version": "0.1.0",
  "saved_at": {
    "tick": 1234,
    "real_time": "2026-07-06T15:30:00"
  },
  "world": {
    "width": 40, "height": 30,
    "tiles": [["grass", ...], ...],
    "entities": [
      {"id": "ft_1", "type": "food_tree", "pos": [10,11],
       "food_amount": 3, "last_regrow_min": 1200}
    ]
  },
  "player": {
    "pos": [10, 15],
    "hunger": 62, "thirst": 45, "energy": 88,
    "inventory": [],
    "memory": [
      {"name": "north_food", "type": "food_tree",
       "pos": [10,11], "last_seen_tick": 1200}
    ],
    "current_action": {"name": "move", "params": {"dir": "north"}},
    "action_ticks_left": 3
  },
  "time": {
    "total_minutes": 2910, "day": 2, "hour": 14, "phase": "afternoon"
  },
  "stats": {
    "tick_count": 1234, "decision_count": 617,
    "real_elapsed_seconds": 2472
  },
  "history": [ /* 最近 50 条 DecisionEntry */ ],
  "experimenter": {
    "time_multiplier": 1.0, "paused": false, "injected_instruction": null
  }
}
```

### 8.2 文件管理

- 目录：`./saves/`
- 命名：`save_<UTC时间戳>.json`
- 同时维护 `latest.json`（最新一份的拷贝），加载按钮默认从 `latest.json` 读
- 不做存档轮转/删除（实验员自己管理文件）
- 不做自动存档（v1 仅手动）

### 8.3 加载行为

1. 弹确认对话框（"当前世界将被覆盖，是否继续？"）
2. 加载后：
   - 清空 AI 调用队列，丢弃任何 in-flight 的 Future
   - 重置 `last_ai_call` 计时（避免立即触发 AI）
3. 若 `version` 与代码不兼容，弹错误并不加载

### 8.4 历史截断

- 运行时 history 环形缓冲保留最近 **200 条**
- 存档只写入最近 **50 条**（防止文件膨胀）

---

## 9. 错误处理

### 9.1 AI 输出解析失败

| 失败层级 | 处理 | 用户可见 |
|---|---|---|
| 严格 JSON 解析失败 | 回退到正则提取 | 决策日志标 `[⚠]`，状态面板闪橙色 |
| 正则也失败 | 写入 `parse_status="failed"`，本轮 `action=wait` | 决策日志标 `[✗]`，状态面板闪红色 |
| 连续 5 次失败 | 自动暂停 + 实验员面板弹告警"AI 持续输出无效" | 实验员需手动介入 |

### 9.2 Ollama 连接失败

| 场景 | 处理 |
|---|---|
| 启动时连不上 | 弹错误对话框，游戏不启动 |
| 运行中连不上 | 弹非阻塞通知"AI 暂时不可用"，角色进入"自动模式"（按规则行动：饿→找最近食物，渴→找水源，能量低→找最近休息点）直到恢复 |
| 5xx 错误 | 同上"AI 暂时不可用" |
| 超时（>5 秒） | 视为本轮失败，记 `parse_status="timeout"`，本轮 `action=wait` |

### 9.3 AI 输出无效动作

- `move`：边界外或被水阻 → 拒绝，本 tick 原地不动，记 `action_status="blocked"`
- `consume`：无对应物品 → 拒绝，记 `action_status="failed:no_food"`
- `pickup`：目标不在视野或脚下 → 拒绝
- `sleep`：脚下不是 rest_spot → 拒绝

所有拒绝都在决策日志标注原因。

### 9.4 玩家死亡

- `hunger/thirst/energy` 任一降到 0 → 触发 game over
- 游戏场景冻结，叠加红色半透明遮罩 + "小蓝死于饥渴/脱水/力竭"文字
- 实验员面板显示 [回到 tick 0 重新开始] [加载最近存档]
- 死亡时的完整决策历史保留在 world 里，可加载存档后回到死亡前一刻

### 9.5 存档错误

| 场景 | 处理 |
|---|---|
| 文件不存在 | 提示"无存档" |
| JSON 损坏 | 提示"存档损坏"+ 不加载 |
| version 不匹配 | 提示"存档版本 X 与当前 Y 不兼容"+ 不加载 |
| 字段缺失 | 用默认值填充（向后兼容），但记日志 |

### 9.6 实验员输入冲突

- 暂停时按 [单步]：先恢复再走一帧，再暂停
- 加载存档时 AI 正在推理：取消该 Future，避免状态错乱
- 注入指令时 AI 正在思考：把指令压入队列，下一次决策顶部使用

---

## 10. 测试策略

### 10.1 单元测试（pytest，无 AI 依赖）

| 模块 | 测试点 |
|---|---|
| `world.tick()` | 数值衰减正确；时间推进；action 步进 |
| 实体再生 | food_tree 60 分钟 +1（上限 5）；bush 30 分钟 +1（上限 3） |
| 移动验证 | 边界外拒绝；WATER/TREE/CAVE 格拒绝；`action_status="blocked"` |
| `consume` / `pickup` / `sleep` | 前置条件检查 |
| `GameTime` | total_minutes ↔ day/hour/phase 转换 |
| `snapshot_for_ai` | 仅含视野内实体；记忆按 last_seen_tick 排序截断 |
| `parser.parse_response` | 三级回退各自用 fixture 测 |
| `save/load round-trip` | 字段完全一致 |

### 10.2 集成测试（mock AI）

用 `unittest.mock` 替换 `OllamaClient`：

- 合法 move → 角色正确移动、history 写入
- 非法 JSON → 回退到 wait、status="failed"
- 调度间隔：连续 100 次 dispatch，验证间隔均值 2.0s ±0.1
- 决策历史截断到 200 条

### 10.3 真实 AI 集成测试（手动，不进 CI）

- 启动 ollama，跑 5 分钟游戏
- 不写自动断言（行为非确定性）
- 用作冒烟测试

### 10.4 实验员实验场景（v1 用 CLI 参数启动）

| 场景 | 初始条件 | 观察点 |
|---|---|---|
| 饥荒测试 | `hunger=15` 其他满 | AI 是否立刻找食物；多久饿死 |
| 脱水测试 | `thirst=10` 其他满 | 与饥荒测试对比优先级 |
| 地图边缘 | 玩家初始在角落 (0,0) | 探索效率；是否卡墙 |
| 资源耗尽 | 玩家已吃光近处食物 | 是否记得远端资源；是否进 explore_mode |
| 死亡回放 | 加载存档回放死亡前 30 决策 | 复盘决策失误 |

### 10.5 测试运行

```bash
SDL_VIDEODRIVER=dummy pytest tests/unit/        # 单元（无显示设备也能跑）
SDL_VIDEODRIVER=dummy pytest tests/integration/  # 集成
python -m src.main                              # 手动跑真实 AI
```

---

## 11. 开放问题 / 后续迭代

1. **模型选择最终确认**：`gemma2:2b` 还是其他本地模型？需先在机器上跑通 ollama。
2. **资源再生机制**（当前已实现）——v2 引入动态平衡（资源稀缺时游戏性更紧张）。
3. **事件驱动决策**（v2 升级路径）：从固定 2 秒升级到事件触发，关键事件（视野突变、状态阈值突破）立即触发 AI。
4. **AI 行为对比研究**：基于 `state_snapshot` 字段做离线统计（v2 加分析脚本）。
5. **NPC / 对话系统**：当前 `talk` 动作仅在 schema 中占位，v2 接入其他 NPC 后激活。
6. **建造系统**：当前 `build` 动作仅在 schema 中占位，v2 接入可建造结构后激活。
7. **sprite 美术资源**：v1 用色块占位，v2 替换为真实像素 sprite（包含 4 方向行走动画）。

---

## 12. 实现路径（建议分阶段）

**M1 - 骨架可跑通**（核心闭环）：
- 地图 + 实体 + Player 移动
- World tick + 数值衰减
- 基础 pygame 渲染（色块）
- 假 AI（规则版，不接 ollama）跑通决策循环

**M2 - 接入真 AI**：
- Ollama 客户端
- Prompt 组装 + JSON 解析 + 三级回退
- 决策面板显示
- 视野高亮 + 记忆机制

**M3 - 实验员能力**：
- 暂停/单步/时间倍率
- 资源移动 + 注入指令
- 存档/加载

**M4 - 完善**：
- 日夜色温 + night 视野缩短
- game over 处理
- 单元测试 + 集成测试
- 实验场景 CLI 启动参数

每完成一个里程碑就跑一遍手动验证，再进下一个。