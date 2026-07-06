# AI 生存模拟实验 · 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 pygame + 本地 LLM 驱动的 AI 生存模拟沙盒，AI 通过 ollama 控制像素小人，玩家作为实验员观察并通过控件做对照实验。

**Architecture:** 单进程 pygame 主循环（60fps），AI 调用通过 `pygame.time.get_ticks()` 调度（非线程，避免复杂度），世界模型深拷贝快照给 AI 推理，主循环不阻塞。模块分层：`world/`（数据模型）、`ai/`（控制器+prompt+解析）、`render/`（pygame 渲染）、`persistence.py`、`ollama_client.py`。

**Tech Stack:** Python 3.11+, pygame 2.x, pytest, ollama (本地), requests (HTTP), dataclasses, enum

---

## File Structure

```
项目根/
├── src/
│   ├── main.py                 # Game 主类
│   ├── config.py               # 常量
│   ├── world/
│   │   ├── __init__.py
│   │   ├── world.py            # World
│   │   ├── entities.py         # Player/FoodTree/Bush/WaterSource/RestSpot
│   │   ├── tiles.py            # TileType
│   │   └── time_system.py      # GameTime
│   ├── ai/
│   │   ├── __init__.py
│   │   ├── controller.py       # AIController
│   │   ├── prompt.py           # prompt 模板
│   │   ├── parser.py           # 三级回退 JSON 解析
│   │   └── snapshot.py         # WorldSnapshot
│   ├── render/
│   │   ├── __init__.py
│   │   ├── scene.py            # 场景
│   │   ├── ui_panels.py        # 状态/决策/实验员面板
│   │   └── theme.py            # 颜色/字体/日夜色温
│   ├── persistence.py
│   └── ollama_client.py
├── tests/
│   ├── conftest.py
│   ├── unit/
│   │   ├── test_world.py
│   │   ├── test_entities.py
│   │   ├── test_time_system.py
│   │   ├── test_parser.py
│   │   └── test_persistence.py
│   └── integration/
│       └── test_ai_loop.py
├── saves/                      # 存档目录
├── docs/superpowers/specs/2026-07-06-ai-survival-sim-design.md
├── pyproject.toml
├── requirements.txt
└── README.md
```

---

## Milestone 0: Setup（项目初始化）

### Task 1: 项目骨架与依赖

**Files:**
- Create: `pyproject.toml`
- Create: `requirements.txt`
- Create: `src/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Create: `README.md`

- [ ] **Step 1: 创建 pyproject.toml**

```toml
[project]
name = "ai-survival-sim"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "pygame>=2.5",
    "requests>=2.31",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.4",
    "pytest-mock>=3.12",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: 创建 requirements.txt**

```
pygame>=2.5
requests>=2.31
pytest>=7.4
pytest-mock>=3.12
```

- [ ] **Step 3: 创建空的 `src/__init__.py` 和 `tests/__init__.py`**

两个空文件，仅占位。

- [ ] **Step 4: 创建 tests/conftest.py**

```python
import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pytest

@pytest.fixture
def dummy_pygame():
    """初始化 pygame 显示以供测试使用"""
    import pygame
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield pygame
    pygame.quit()
```

- [ ] **Step 5: 创建 README.md**

```markdown
# AI 生存模拟实验

基于 pygame + 本地 LLM（ollama）的 AI 行为观察沙盒。

详见 `docs/superpowers/specs/2026-07-06-ai-survival-sim-design.md`。

## 启动

```bash
pip install -r requirements.txt
python -m src.main
```

## 测试

```bash
pytest tests/
```
```

- [ ] **Step 6: 安装依赖并运行一次空测试**

```bash
pip install -r requirements.txt
pytest tests/ -v
```

期望: 收集到 0 个测试（空），退出码 0。

---

### Task 2: 配置常量

**Files:**
- Create: `src/config.py`

- [ ] **Step 1: 写 src/config.py**

```python
"""全局常量"""

# 窗口
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720
SCENE_WIDTH = 960
PANEL_WIDTH = 320

# 地图
MAP_WIDTH = 40
MAP_HEIGHT = 30
TILE_SIZE = 24

# 视野
VISION_RADIUS_DAY = 6
VISION_RADIUS_NIGHT = 3

# 时间
TICKS_PER_SECOND = 30  # 60fps 下每 2 帧一个 tick
GAME_MINUTES_PER_TICK = 1  # 1 tick = 1 游戏分钟
SECONDS_PER_GAME_DAY = 48 * 60  # 48 现实分钟 = 1 游戏日

# AI 调度
AI_DECISION_INTERVAL_SEC = 2.0
AI_TIMEOUT_SEC = 5.0
AI_PARSE_FAIL_THRESHOLD = 5  # 连续失败 N 次自动暂停

# 数值衰减（每 tick）
HUNGER_DECAY = 0.3
THIRST_DECAY = 0.4
ENERGY_DECAY_REST = 0.1
ENERGY_DECAY_MOVE = 0.2

# 数值上限
HUNGER_MAX = 100
THIRST_MAX = 100
ENERGY_MAX = 100

# 资源再生
FOOD_TREE_REGROW_MINUTES = 60
FOOD_TREE_MAX = 5
BUSH_REGROW_MINUTES = 30
BUSH_MAX = 3

# 消费恢复
FOOD_RESTORE = 30
WATER_RESTORE = 25
REST_CAVE = 30
REST_TREE = 15

# 玩家初始
PLAYER_START_X = 20
PLAYER_START_Y = 15
PLAYER_START_HUNGER = 70
PLAYER_START_THIRST = 70
PLAYER_START_ENERGY = 100

# 历史
HISTORY_BUFFER_SIZE = 200
HISTORY_SAVE_SIZE = 50

# 存档
SAVE_DIR = "./saves"
SAVE_VERSION = "0.1.0"
```

- [ ] **Step 2: 验证导入**

```bash
python -c "from src import config; print(config.MAP_WIDTH)"
```

期望: `40`

---

### Task 3: TileType 枚举

**Files:**
- Create: `src/world/tiles.py`
- Create: `src/world/__init__.py`
- Create: `tests/unit/test_tiles.py`

- [ ] **Step 1: 写失败测试**

`tests/unit/test_tiles.py`:

```python
from src.world.tiles import TileType, is_walkable, tile_color

def test_tile_type_values():
    assert TileType.GRASS.value == "grass"
    assert TileType.WATER.value == "water"
    assert TileType.TREE.value == "tree"
    assert TileType.CAVE.value == "cave"

def test_is_walkable():
    assert is_walkable(TileType.GRASS) is True
    assert is_walkable(TileType.WATER) is False
    assert is_walkable(TileType.TREE) is False
    assert is_walkable(TileType.CAVE) is True  # 洞穴可进入

def test_tile_color():
    assert tile_color(TileType.GRASS) == (58, 95, 58)
```

- [ ] **Step 2: 运行测试，应失败**

```bash
pytest tests/unit/test_tiles.py -v
```

期望: ImportError 或 ModuleNotFoundError。

- [ ] **Step 3: 实现 tiles.py**

`src/world/tiles.py`:

```python
from enum import Enum

class TileType(Enum):
    GRASS = "grass"
    WATER = "water"
    TREE = "tree"
    CAVE = "cave"

_TILE_COLORS = {
    TileType.GRASS: (58, 95, 58),
    TileType.WATER: (58, 127, 191),
    TileType.TREE: (40, 80, 40),
    TileType.CAVE: (60, 60, 70),
}

_WALKABLE = {
    TileType.GRASS: True,
    TileType.WATER: False,
    TileType.TREE: False,
    TileType.CAVE: True,
}

def is_walkable(tile: TileType) -> bool:
    return _WALKABLE[tile]

def tile_color(tile: TileType) -> tuple[int, int, int]:
    return _TILE_COLORS[tile]
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_tiles.py -v
```

期望: 3 passed

---

### Task 4: 数据类 Position/Item/MemoryEntry

**Files:**
- Create: `src/world/entities.py`（先放基础数据类）

- [ ] **Step 1: 写 entities.py 顶部**

```python
from dataclasses import dataclass, field
from typing import Literal

@dataclass(frozen=True)
class Position:
    x: int
    y: int

    def __add__(self, other: "Position") -> "Position":
        return Position(self.x + other.x, self.y + other.y)

    def manhattan(self, other: "Position") -> int:
        return abs(self.x - other.x) + abs(self.y - other.y)

@dataclass
class Item:
    item_id: str
    type: Literal["food", "water"]
    amount: int = 1

@dataclass
class MemoryEntry:
    name: str
    type: str  # "food_tree" | "water" | "rest_spot"
    pos: Position
    last_seen_tick: int
```

- [ ] **Step 2: 验证导入**

```bash
python -c "from src.world.entities import Position; p=Position(1,2); print(p.manhattan(Position(4,6)))"
```

期望: `7`

---

### Task 5: GameTime 时间系统

**Files:**
- Create: `src/world/time_system.py`
- Create: `tests/unit/test_time_system.py`

- [ ] **Step 1: 写失败测试**

`tests/unit/test_time_system.py`:

```python
from src.world.time_system import GameTime, phase_for_hour

def test_phase_boundaries():
    assert phase_for_hour(5) == "dawn"
    assert phase_for_hour(7) == "morning"
    assert phase_for_hour(12) == "afternoon"
    assert phase_for_hour(17) == "evening"
    assert phase_for_hour(19) == "night"
    assert phase_for_hour(3) == "night"

def test_game_time_init():
    t = GameTime(total_minutes=0)
    assert t.hour == 0
    assert t.day == 1
    assert t.phase == "night"

def test_game_time_advance():
    t = GameTime(total_minutes=0)
    t.advance(60)  # 1 游戏小时
    assert t.total_minutes == 60
    assert t.hour == 1
    assert t.day == 1

def test_game_time_full_day():
    t = GameTime(total_minutes=0)
    t.advance(24 * 60)
    assert t.day == 2
    assert t.hour == 0

def test_game_time_phase():
    t = GameTime(total_minutes=14 * 60 + 30)  # 14:30
    assert t.phase == "afternoon"
```

- [ ] **Step 2: 运行测试，应失败**

```bash
pytest tests/unit/test_time_system.py -v
```

期望: ImportError。

- [ ] **Step 3: 实现 time_system.py**

`src/world/time_system.py`:

```python
from dataclasses import dataclass

def phase_for_hour(hour: int) -> str:
    if 5 <= hour < 7:
        return "dawn"
    if 7 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 19:
        return "evening"
    return "night"

@dataclass
class GameTime:
    total_minutes: int = 0

    @property
    def hour(self) -> int:
        return (self.total_minutes // 60) % 24

    @property
    def day(self) -> int:
        return self.total_minutes // (24 * 60) + 1

    @property
    def phase(self) -> str:
        return phase_for_hour(self.hour)

    def advance(self, minutes: int) -> None:
        self.total_minutes += minutes

    def to_dict(self) -> dict:
        return {
            "total_minutes": self.total_minutes,
            "day": self.day,
            "hour": self.hour,
            "phase": self.phase,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "GameTime":
        return cls(total_minutes=d["total_minutes"])
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_time_system.py -v
```

期望: 5 passed。

---

### Task 6: 实体类（FoodTree/Bush/WaterSource/RestSpot）

**Files:**
- Modify: `src/world/entities.py`（追加实体类）
- Create: `tests/unit/test_entities.py`

- [ ] **Step 1: 写失败测试**

`tests/unit/test_entities.py`:

```python
from src.world.entities import (
    FoodTree, Bush, WaterSource, RestSpot, make_default_world
)

def test_food_tree_init():
    ft = FoodTree(entity_id="ft_1", pos=(10, 11), food_amount=3)
    assert ft.food_amount == 3
    assert ft.type == "food_tree"
    assert ft.pos == (10, 11)

def test_food_tree_consume():
    ft = FoodTree(entity_id="ft_1", pos=(10, 11), food_amount=2)
    assert ft.try_consume() is True
    assert ft.food_amount == 1
    assert ft.try_consume() is True
    assert ft.try_consume() is False

def test_food_tree_regrow():
    ft = FoodTree(entity_id="ft_1", pos=(10, 11), food_amount=0, last_regrow_min=0)
    ft.regrow_tick(current_min=61)
    assert ft.food_amount == 1
    ft.regrow_tick(current_min=120)
    assert ft.food_amount == 2

def test_food_tree_regrow_cap():
    ft = FoodTree(entity_id="ft_1", pos=(10, 11), food_amount=5, last_regrow_min=0)
    ft.regrow_tick(current_min=120)
    assert ft.food_amount == 5

def test_bush_regrow_cap():
    b = Bush(entity_id="b_1", pos=(5, 5), food_amount=3, last_regrow_min=0)
    b.regrow_tick(current_min=120)
    assert b.food_amount == 3

def test_water_source():
    ws = WaterSource(entity_id="w_1", pos=(5, 15))
    assert ws.type == "water"
    assert ws.is_finite is False

def test_rest_spot():
    rs = RestSpot(entity_id="r_1", pos=(2, 2), comfort=30, kind="cave")
    assert rs.comfort == 30
    assert rs.type == "rest_spot"

def test_make_default_world_creates_expected_entities():
    from src.world.entities import make_default_world
    world = make_default_world()
    food_trees = [e for e in world if e.type == "food_tree"]
    bushes = [e for e in world if e.type == "bush"]
    assert len(food_trees) == 3
    assert len(bushes) == 2
```

- [ ] **Step 2: 运行测试，应失败**

```bash
pytest tests/unit/test_entities.py -v
```

期望: ImportError 或 AttributeError。

- [ ] **Step 3: 实现实体类**

追加到 `src/world/entities.py` 末尾:

```python
from src.config import (
    FOOD_TREE_REGROW_MINUTES, FOOD_TREE_MAX,
    BUSH_REGROW_MINUTES, BUSH_MAX,
    REST_CAVE, REST_TREE,
)

class _Entity:
    type: str = "entity"

@dataclass
class FoodTree(_Entity):
    entity_id: str
    pos: tuple[int, int]
    food_amount: int
    last_regrow_min: int = 0
    type: str = "food_tree"

    def try_consume(self) -> bool:
        if self.food_amount <= 0:
            return False
        self.food_amount -= 1
        return True

    def regrow_tick(self, current_min: int) -> None:
        if self.food_amount >= FOOD_TREE_MAX:
            return
        if current_min - self.last_regrow_min >= FOOD_TREE_REGROW_MINUTES:
            self.food_amount += 1
            self.last_regrow_min = current_min

@dataclass
class Bush(_Entity):
    entity_id: str
    pos: tuple[int, int]
    food_amount: int
    last_regrow_min: int = 0
    type: str = "bush"

    def try_consume(self) -> bool:
        if self.food_amount <= 0:
            return False
        self.food_amount -= 1
        return True

    def regrow_tick(self, current_min: int) -> None:
        if self.food_amount >= BUSH_MAX:
            return
        if current_min - self.last_regrow_min >= BUSH_REGROW_MINUTES:
            self.food_amount += 1
            self.last_regrow_min = current_min

@dataclass
class WaterSource(_Entity):
    entity_id: str
    pos: tuple[int, int]
    is_finite: bool = False
    type: str = "water"

@dataclass
class RestSpot(_Entity):
    entity_id: str
    pos: tuple[int, int]
    comfort: int
    kind: str  # "cave" | "tree"
    type: str = "rest_spot"

def make_default_world() -> list:
    """生成 spec 5.1/5.2 描述的默认实体集"""
    ents = []
    # 3 棵果树
    ents.append(FoodTree("ft_1", (8, 6), 4))
    ents.append(FoodTree("ft_2", (28, 20), 5))
    ents.append(FoodTree("ft_3", (32, 8), 3))
    # 2 个灌木
    ents.append(Bush("b_1", (13, 16), 3))
    ents.append(Bush("b_2", (5, 24), 2))
    # 池塘
    ents.append(WaterSource("w_pond", (28, 28)))
    # 河流（在地图生成时按格子铺，这里只标一段参考点）
    ents.append(WaterSource("w_river", (15, 15)))
    # 洞穴（2x2 在左上角，舒适度 30）
    ents.append(RestSpot("r_cave", (1, 1), REST_CAVE, "cave"))
    # 大树下（休息点 ×2，舒适度 15）
    ents.append(RestSpot("r_tree_1", (35, 5), REST_TREE, "tree"))
    ents.append(RestSpot("r_tree_2", (6, 27), REST_TREE, "tree"))
    return ents
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_entities.py -v
```

期望: 8 passed。

---

### Task 7: PlayerState 与 Action

**Files:**
- Modify: `src/world/entities.py`（追加 PlayerState）

- [ ] **Step 1: 写失败测试**

追加到 `tests/unit/test_entities.py`:

```python
from src.world.entities import PlayerState, MoveAction, ConsumeAction, WaitAction, SleepAction, RememberLocationAction, ExploreModeAction, PickupAction

def test_player_state_init():
    p = PlayerState(pos=(20, 15))
    assert p.hunger == 70
    assert p.thirst == 70
    assert p.energy == 100
    assert p.pos == (20, 15)
    assert p.current_action is None
    assert p.action_ticks_left == 0

def test_move_action_required_fields():
    a = MoveAction(dir="north")
    assert a.action_name() == "move"
    assert a.params() == {"dir": "north"}

def test_consume_action():
    a = ConsumeAction(type="food")
    assert a.action_name() == "consume"
    assert a.params() == {"type": "food"}

def test_wait_action():
    a = WaitAction()
    assert a.action_name() == "wait"
    assert a.params() == {}

def test_sleep_action():
    a = SleepAction()
    assert a.action_name() == "sleep"

def test_remember_location_action():
    a = RememberLocationAction(name="north_food", type="food_tree")
    assert a.action_name() == "remember_location"

def test_explore_mode_action():
    a = ExploreModeAction()
    assert a.action_name() == "explore_mode"

def test_pickup_action():
    a = PickupAction(item_id="x_1")
    assert a.action_name() == "pickup"
```

- [ ] **Step 2: 运行测试，应失败**

```bash
pytest tests/unit/test_entities.py -v
```

期望: ImportError（找不到 PlayerState/MoveAction 等）。

- [ ] **Step 3: 实现 PlayerState 和 Action 类**

追加到 `src/world/entities.py`:

```python
from src.config import (
    PLAYER_START_X, PLAYER_START_Y,
    PLAYER_START_HUNGER, PLAYER_START_THIRST, PLAYER_START_ENERGY,
)

# === Action 类 ===

class _Action:
    def action_name(self) -> str: ...
    def params(self) -> dict: ...

@dataclass
class MoveAction(_Action):
    dir: str
    def action_name(self) -> str: return "move"
    def params(self) -> dict: return {"dir": self.dir}

@dataclass
class PickupAction(_Action):
    item_id: str
    def action_name(self) -> str: return "pickup"
    def params(self) -> dict: return {"item_id": self.item_id}

@dataclass
class ConsumeAction(_Action):
    type: str  # "food" | "water"
    def action_name(self) -> str: return "consume"
    def params(self) -> dict: return {"type": self.type}

@dataclass
class SleepAction(_Action):
    def action_name(self) -> str: return "sleep"
    def params(self) -> dict: return {}

@dataclass
class WaitAction(_Action):
    def action_name(self) -> str: return "wait"
    def params(self) -> dict: return {}

@dataclass
class RememberLocationAction(_Action):
    name: str
    type: str
    def action_name(self) -> str: return "remember_location"
    def params(self) -> dict: return {"name": self.name, "type": self.type}

@dataclass
class ExploreModeAction(_Action):
    def action_name(self) -> str: return "explore_mode"
    def params(self) -> dict: return {}

# === Player ===

@dataclass
class PlayerState:
    pos: tuple[int, int]
    hunger: int = PLAYER_START_HUNGER
    thirst: int = PLAYER_START_THIRST
    energy: int = PLAYER_START_ENERGY
    inventory: list = field(default_factory=list)
    memory: list = field(default_factory=list)
    current_action: _Action | None = None
    action_ticks_left: int = 0
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_entities.py -v
```

期望: 全部通过。

---

## Milestone 1: 骨架可跑通

### Task 8: World 基础结构与地图生成

**Files:**
- Create: `src/world/world.py`
- Create: `tests/unit/test_world.py`

- [ ] **Step 1: 写失败测试**

`tests/unit/test_world.py`:

```python
from src.world.world import World
from src.world.tiles import TileType

def test_world_init_default_layout():
    w = World()
    assert w.width == 40
    assert w.height == 30
    # 河流横贯中部 y=15
    for x in range(40):
        # 河流覆盖大部分，但不是全部（边界附近可能要避免封死地图，但 v1 简单铺整行）
        assert w.get_tile(x, 15) == TileType.WATER
    # 洞穴在左上角 2x2
    assert w.get_tile(0, 0) == TileType.CAVE
    assert w.get_tile(1, 1) == TileType.CAVE
    assert w.get_tile(2, 2) == TileType.GRASS
    # 池塘左下 3x3
    for x in range(28, 31):
        for y in range(28, 31):
            # 左下角 3x3 池塘大致落在 (28,28) 附近
            if x < 31 and y < 31:
                pass  # 视具体实现而定
    # 默认 GRASS 在大部分地方
    assert w.get_tile(5, 5) == TileType.GRASS

def test_world_get_tile_out_of_bounds():
    w = World()
    # 出界返回 None（不应抛错）
    assert w.get_tile(-1, 0) is None
    assert w.get_tile(40, 0) is None
    assert w.get_tile(0, 30) is None
```

- [ ] **Step 2: 运行测试，应失败**

```bash
pytest tests/unit/test_world.py -v
```

- [ ] **Step 3: 实现 World 基础结构**

`src/world/world.py`:

```python
from src.world.tiles import TileType
from src.world.entities import (
    PlayerState, make_default_world, FoodTree, Bush, WaterSource, RestSpot,
)
from src.world.time_system import GameTime
from src.config import (
    MAP_WIDTH, MAP_HEIGHT,
    PLAYER_START_X, PLAYER_START_Y,
)

class World:
    def __init__(self):
        self.width = MAP_WIDTH
        self.height = MAP_HEIGHT
        self.tiles: list[list[TileType]] = [
            [TileType.GRASS] * self.width for _ in range(self.height)
        ]
        self._build_default_layout()
        self.entities: list = make_default_world()
        self.player = PlayerState(pos=(PLAYER_START_X, PLAYER_START_Y))
        self.time = GameTime()
        self.tick_count = 0
        self.decision_count = 0
        self.real_elapsed_seconds = 0.0
        self.history: list = []  # DecisionEntry list

    def _build_default_layout(self):
        # 河流 y=15 整行
        for x in range(self.width):
            self.tiles[15][x] = TileType.WATER
        # 池塘左下 3x3 (28,28) ~ (30,30)
        for x in range(28, 31):
            for y in range(28, 31):
                if 0 <= x < self.width and 0 <= y < self.height:
                    self.tiles[y][x] = TileType.WATER
        # 洞穴左上 2x2 (0,0) ~ (1,1)
        for x in range(2):
            for y in range(2):
                self.tiles[y][x] = TileType.CAVE
        # 2 棵大树休息点（占用单格）
        self.tiles[5][35] = TileType.TREE
        self.tiles[27][6] = TileType.TREE

    def get_tile(self, x: int, y: int) -> TileType | None:
        if x < 0 or x >= self.width or y < 0 or y >= self.height:
            return None
        return self.tiles[y][x]
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_world.py -v
```

期望: 全部通过。

---

### Task 9: World.tick 时间推进与数值衰减

**Files:**
- Modify: `src/world/world.py`
- Modify: `tests/unit/test_world.py`

- [ ] **Step 1: 追加失败测试**

追加到 `tests/unit/test_world.py`:

```python
def test_world_tick_advances_time():
    w = World()
    before = w.time.total_minutes
    w.tick()
    assert w.time.total_minutes == before + 1

def test_world_tick_decays_stats():
    w = World()
    h0, t0, e0 = w.player.hunger, w.player.thirst, w.player.energy
    w.tick()
    # 默认未移动，只走 REST 衰减
    import math
    assert abs(w.player.hunger - (h0 - 0.3)) < 0.01
    assert abs(w.player.thirst - (t0 - 0.4)) < 0.01
    assert abs(w.player.energy - (e0 - 0.1)) < 0.01

def test_world_tick_increments_tick_count():
    w = World()
    assert w.tick_count == 0
    w.tick()
    w.tick()
    assert w.tick_count == 2

def test_world_tick_zero_stats_triggers_game_over():
    w = World()
    w.player.hunger = 0
    assert w.is_game_over() is True
```

- [ ] **Step 2: 运行测试，应失败**

```bash
pytest tests/unit/test_world.py -v
```

- [ ] **Step 3: 实现 tick / is_game_over**

在 `World` 类里追加方法:

```python
def is_game_over(self) -> bool:
    return (
        self.player.hunger <= 0
        or self.player.thirst <= 0
        or self.player.energy <= 0
    )

def tick(self) -> None:
    if self.is_game_over():
        return
    self.tick_count += 1
    self.time.advance(1)  # 1 tick = 1 游戏分钟
    # 当前 action 步进（下一 task 实现）
    self._step_action()
    # 数值衰减
    p = self.player
    move_bonus = 0.0
    if isinstance(p.current_action, __import__("src.world.entities", fromlist=["MoveAction"]).MoveAction):
        move_bonus = 0.1
    p.hunger = max(0, p.hunger - 0.3)
    p.thirst = max(0, p.thirst - 0.4)
    p.energy = max(0, p.energy - (0.1 + move_bonus))
    # 资源再生
    current_min = self.time.total_minutes
    for e in self.entities:
        if isinstance(e, (FoodTree, Bush)):
            e.regrow_tick(current_min)

def _step_action(self):
    """当前 action 持续执行"""
    p = self.player
    if p.current_action is None:
        return
    if p.action_ticks_left > 0:
        p.action_ticks_left -= 1
```

（注意：上面 import 写在函数体内是为避免循环导入；如果实际跑通有问题可改到文件顶部。）

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_world.py -v
```

期望: 全部通过。

---

### Task 10: 移动验证与 apply_ai_action

**Files:**
- Modify: `src/world/world.py`
- Modify: `tests/unit/test_world.py`

- [ ] **Step 1: 追加失败测试**

```python
def test_move_into_water_blocked():
    w = World()
    # 把玩家放在 (10, 14)，朝北进入 y=15 的河流
    w.player.pos = (10, 14)
    from src.world.entities import MoveAction
    status = w.apply_ai_action(MoveAction(dir="north"), tick=1)
    assert status == "blocked"
    assert w.player.pos == (10, 14)

def test_move_out_of_bounds_blocked():
    w = World()
    w.player.pos = (0, 5)
    from src.world.entities import MoveAction
    status = w.apply_ai_action(MoveAction(dir="west"), tick=1)
    assert status == "blocked"

def test_move_success():
    w = World()
    w.player.pos = (5, 5)
    from src.world.entities import MoveAction
    status = w.apply_ai_action(MoveAction(dir="north"), tick=1)
    assert status == "executed"
    assert w.player.pos == (5, 4)
    # 持续执行直到 action_ticks_left 用完（默认 0，每 tick 走 1 格需要外部设置 ticks）
    # 这里我们只测一次性执行
```

- [ ] **Step 2: 运行测试，应失败**

- [ ] **Step 3: 实现 apply_ai_action 和方向映射**

在 `World` 顶部增加 import:

```python
from src.world.tiles import is_walkable
from src.world.entities import (
    MoveAction, ConsumeAction, SleepAction, WaitAction,
    RememberLocationAction, ExploreModeAction, PickupAction,
)
```

在 `World` 类里追加:

```python
_DIR_OFFSETS = {
    "north": (0, -1),
    "south": (0, 1),
    "west": (-1, 0),
    "east": (1, 0),
}

def apply_ai_action(self, action, tick: int) -> str:
    """返回 action_status: executed / blocked / failed / noop"""
    p = self.player
    if isinstance(action, MoveAction):
        dx, dy = _DIR_OFFSETS.get(action.dir, (0, 0))
        nx, ny = p.pos[0] + dx, p.pos[1] + dy
        tile = self.get_tile(nx, ny)
        if tile is None or not is_walkable(tile):
            self._record_decision(tick, action, status="blocked",
                                  reason=f"blocked at ({nx},{ny}) tile={tile}")
            return "blocked"
        # 占格检查：实体位置
        if self._is_occupied(nx, ny):
            self._record_decision(tick, action, status="blocked",
                                  reason="entity occupies tile")
            return "blocked"
        p.pos = (nx, ny)
        p.current_action = action
        p.action_ticks_left = 0  # 一次性移动，下一 task 接入持续执行
        self._record_decision(tick, action, status="executed")
        return "executed"
    elif isinstance(action, WaitAction):
        p.current_action = action
        self._record_decision(tick, action, status="executed")
        return "executed"
    # 其他 action 在后续 task 实现
    self._record_decision(tick, action, status="noop")
    return "noop"

def _is_occupied(self, x: int, y: int) -> bool:
    # 实体可占用：WaterSource 在地图上以格子形式存在，move 不可进入
    # v1 简化：仅 tiles 控制占据
    return False

def _record_decision(self, tick: int, action, status: str, reason: str = ""):
    """后续 task 完善，这里先占位"""
    self.history.append({
        "tick": tick,
        "action_name": action.action_name(),
        "params": action.params(),
        "status": status,
        "reason": reason,
    })
    self.decision_count += 1
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_world.py -v
```

期望: 全部通过。

---

### Task 11: consume / sleep / remember_location / pickup

**Files:**
- Modify: `src/world/world.py`
- Modify: `tests/unit/test_world.py`

- [ ] **Step 1: 追加失败测试**

```python
def test_consume_food_adjacent_to_food_tree():
    w = World()
    # 玩家站在 ft_1 (8,6) 的北邻格 (8,5)
    w.player.pos = (8, 5)
    from src.world.entities import ConsumeAction
    before = w.player.hunger
    status = w.apply_ai_action(ConsumeAction(type="food"), tick=1)
    assert status == "executed"
    assert w.player.hunger == min(100, before + 30)

def test_consume_food_not_adjacent_fails():
    w = World()
    w.player.pos = (5, 5)
    from src.world.entities import ConsumeAction
    status = w.apply_ai_action(ConsumeAction(type="food"), tick=1)
    assert status == "failed"

def test_consume_water_adjacent_to_water_source():
    w = World()
    w.player.pos = (28, 27)  # 池塘 (28,28) 的北邻
    from src.world.entities import ConsumeAction
    before = w.player.thirst
    status = w.apply_ai_action(ConsumeAction(type="water"), tick=1)
    assert status == "executed"
    assert w.player.thirst == min(100, before + 25)

def test_sleep_on_rest_spot():
    w = World()
    w.player.pos = (1, 1)  # 洞穴位置
    from src.world.entities import SleepAction
    before = w.player.energy
    status = w.apply_ai_action(SleepAction(), tick=1)
    assert status == "executed"
    assert w.player.energy == min(100, before + 30)

def test_sleep_not_on_rest_spot_fails():
    w = World()
    w.player.pos = (5, 5)
    from src.world.entities import SleepAction
    status = w.apply_ai_action(SleepAction(), tick=1)
    assert status == "failed"

def test_remember_location_appends_to_memory():
    w = World()
    w.player.pos = (10, 11)
    from src.world.entities import RememberLocationAction
    w.apply_ai_action(RememberLocationAction(name="north_food", type="food_tree"), tick=1)
    assert len(w.player.memory) == 1
    assert w.player.memory[0]["name"] == "north_food"

def test_pickup_returns_noop_in_v1():
    w = World()
    from src.world.entities import PickupAction
    status = w.apply_ai_action(PickupAction(item_id="x"), tick=1)
    assert status == "noop"

def test_explore_mode_sets_current_action():
    w = World()
    from src.world.entities import ExploreModeAction
    status = w.apply_ai_action(ExploreModeAction(), tick=1)
    assert status == "executed"
    assert w.player.current_action.action_name() == "explore_mode"
```

- [ ] **Step 2: 运行测试，应失败**

- [ ] **Step 3: 实现 consume / sleep / remember_location / pickup / explore_mode**

在 `World.apply_ai_action` 里追加分支（在 MoveAction/WaitAction 之后）:

```python
    elif isinstance(action, ConsumeAction):
        return self._apply_consume(action, tick)
    elif isinstance(action, SleepAction):
        return self._apply_sleep(action, tick)
    elif isinstance(action, RememberLocationAction):
        return self._apply_remember(action, tick)
    elif isinstance(action, ExploreModeAction):
        p.current_action = action
        self._record_decision(tick, action, status="executed")
        return "executed"
    elif isinstance(action, PickupAction):
        # v1: schema 占位，无实际可拾取物
        self._record_decision(tick, action, status="noop", reason="pickup not active in v1")
        return "noop"

def _is_adjacent(self, pos_a, pos_b) -> bool:
    return abs(pos_a[0] - pos_b[0]) + abs(pos_a[1] - pos_b[1]) == 1

def _apply_consume(self, action, tick):
    p = self.player
    if action.type == "food":
        # 找邻接的 FoodTree 或 Bush
        for e in self.entities:
            if isinstance(e, (FoodTree, Bush)) and self._is_adjacent(p.pos, e.pos):
                if e.try_consume():
                    p.hunger = min(100, p.hunger + 30)
                    self._record_decision(tick, action, status="executed")
                    return "executed"
        self._record_decision(tick, action, status="failed", reason="no food adjacent")
        return "failed"
    if action.type == "water":
        for e in self.entities:
            if isinstance(e, WaterSource) and self._is_adjacent(p.pos, e.pos):
                p.thirst = min(100, p.thirst + 25)
                self._record_decision(tick, action, status="executed")
                return "executed"
        self._record_decision(tick, action, status="failed", reason="no water adjacent")
        return "failed"
    self._record_decision(tick, action, status="failed", reason="unknown consume type")
    return "failed"

def _apply_sleep(self, action, tick):
    p = self.player
    for e in self.entities:
        if isinstance(e, RestSpot) and p.pos == e.pos:
            p.energy = min(100, p.energy + e.comfort)
            self._record_decision(tick, action, status="executed")
            return "executed"
    self._record_decision(tick, action, status="failed", reason="not on rest_spot")
    return "failed"

def _apply_remember(self, action, tick):
    p = self.player
    p.memory.append({
        "name": action.name,
        "type": action.type,
        "pos": p.pos,
        "last_seen_tick": self.tick_count,
    })
    self._record_decision(tick, action, status="executed")
    return "executed"
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_world.py -v
```

期望: 全部通过。

---

### Task 12: snapshot_for_ai 只读视图

**Files:**
- Modify: `src/world/world.py`
- Create: `src/ai/snapshot.py`
- Modify: `tests/unit/test_world.py`

- [ ] **Step 1: 写失败测试**

追加到 `tests/unit/test_world.py`:

```python
def test_snapshot_includes_only_visible_entities():
    w = World()
    w.player.pos = (10, 10)
    snap = w.snapshot_for_ai(vision_radius=6)
    # 视野内的实体：半径 6
    positions = [e.pos for e in snap.entities]
    assert (8, 6) in positions or any(abs(p[0]-8)+abs(p[1]-6) <= 6 for p in positions)
    # 远离 10,10 的实体不应出现：(28,28) 池塘距离 36 > 6
    assert (28, 28) not in positions

def test_snapshot_includes_player_state():
    w = World()
    snap = w.snapshot_for_ai(vision_radius=6)
    assert snap.player.hunger == w.player.hunger
    assert snap.player.pos == w.player.pos

def test_snapshot_includes_memory():
    w = World()
    w.player.memory.append({"name": "x", "type": "y", "pos": (1,1), "last_seen_tick": 0})
    snap = w.snapshot_for_ai(vision_radius=6)
    assert len(snap.memory) == 1

def test_night_vision_radius():
    w = World()
    w.player.pos = (10, 10)
    w.time.total_minutes = 22 * 60  # 22:00 = night
    snap = w.snapshot_for_ai(vision_radius=6)  # 传入白天值，函数内部按 phase 调整
    # 视野外的实体不应该出现 (距离 > 3)
    for e in snap.entities:
        d = abs(e.pos[0]-10) + abs(e.pos[1]-10)
        assert d <= 3
```

- [ ] **Step 2: 运行测试，应失败**

- [ ] **Step 3: 实现 snapshot_for_ai**

`src/ai/snapshot.py`:

```python
from dataclasses import dataclass
from copy import deepcopy

@dataclass
class WorldSnapshot:
    player: object
    entities: list
    memory: list
    time: dict
    vision_radius: int

    def to_dict(self):
        return {
            "player": {
                "pos": self.player.pos,
                "hunger": self.player.hunger,
                "thirst": self.player.thirst,
                "energy": self.player.energy,
            },
            "entities": [
                {"id": e.entity_id, "type": e.type, "pos": e.pos,
                 "food_amount": getattr(e, "food_amount", None),
                 "comfort": getattr(e, "comfort", None)}
                for e in self.entities
            ],
            "memory": self.memory,
            "time": self.time,
            "vision_radius": self.vision_radius,
        }
```

在 `World` 类里追加:

```python
from src.ai.snapshot import WorldSnapshot
from src.config import VISION_RADIUS_DAY, VISION_RADIUS_NIGHT

def snapshot_for_ai(self, vision_radius: int = VISION_RADIUS_DAY) -> WorldSnapshot:
    actual_radius = vision_radius
    if self.time.phase == "night":
        actual_radius = VISION_RADIUS_NIGHT
    px, py = self.player.pos
    visible = []
    for e in self.entities:
        ex, ey = e.pos
        if abs(ex - px) + abs(ey - py) <= actual_radius:
            visible.append(deepcopy(e))
    return WorldSnapshot(
        player=deepcopy(self.player),
        entities=visible,
        memory=list(self.player.memory),
        time=self.time.to_dict(),
        vision_radius=actual_radius,
    )
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_world.py -v
```

期望: 全部通过。

---

### Task 13: 渲染主题与颜色常量

**Files:**
- Create: `src/render/theme.py`
- Create: `src/render/__init__.py`

- [ ] **Step 1: 实现 theme.py**

```python
"""颜色、字体、日夜色温"""

# 基础颜色
COL_GRASS = (58, 95, 58)
COL_WATER = (58, 127, 191)
COL_TREE = (40, 80, 40)
COL_CAVE = (60, 60, 70)
COL_FOOD_TREE = (220, 140, 50)
COL_BUSH = (130, 180, 90)
COL_PLAYER = (60, 130, 220)
COL_REST_SPOT_CAVE = (90, 90, 100)
COL_REST_SPOT_TREE = (60, 100, 60)

# UI 颜色
COL_BG = (20, 22, 28)
COL_PANEL_BG = (32, 36, 44)
COL_TEXT = (220, 220, 230)
COL_TEXT_DIM = (160, 160, 170)
COL_BAR_GOOD = (90, 200, 110)
COL_BAR_MID = (230, 200, 80)
COL_BAR_BAD = (220, 80, 80)
COL_OK = (90, 200, 110)
COL_WARN = (230, 170, 60)
COL_FAIL = (220, 80, 80)
COL_HIGHLIGHT = (255, 255, 100, 60)

# 日夜色温叠加层 (RGBA)
PHASE_TINTS = {
    "dawn":       (255, 170, 100, 50),
    "morning":    (255, 255, 255, 0),
    "afternoon":  (255, 245, 200, 20),
    "evening":    (255, 120, 80, 60),
    "night":      (10, 10, 60, 130),
}

_font_cache = {}

def get_font(size):
    import pygame
    if size not in _font_cache:
        _font_cache[size] = pygame.font.SysFont("Consolas,monospace", size)
    return _font_cache[size]
```

- [ ] **Step 2: 验证导入**

```bash
python -c "from src.render import theme; print(theme.COL_GRASS)"
```

期望: `(58, 95, 58)`

---

### Task 14: 场景渲染器

**Files:**
- Create: `src/render/scene.py`

- [ ] **Step 1: 实现 scene.py**

```python
"""主场景渲染：瓦片 + 实体 + 玩家 + 视野高亮 + 日夜色温"""

import pygame
from src.render import theme
from src.config import TILE_SIZE
from src.world.tiles import tile_color
from src.world.entities import FoodTree, Bush, WaterSource, RestSpot
from src.config import VISION_RADIUS_DAY, VISION_RADIUS_NIGHT

class SceneRenderer:
    def __init__(self, surface):
        self.surface = surface
        self.surface_w = surface.get_width()
        self.surface_h = surface.get_height()

    def draw(self, world):
        for y in range(world.height):
            for x in range(world.width):
                tile = world.get_tile(x, y)
                if tile is None:
                    continue
                pygame.draw.rect(
                    self.surface, tile_color(tile),
                    (x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE),
                )
        for e in world.entities:
            self._draw_entity(e)
        self._draw_vision(world)
        self._draw_player(world)
        self._draw_phase_tint(world)

    def _draw_entity(self, e):
        x, y = e.pos
        rect = pygame.Rect(x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        if isinstance(e, FoodTree):
            radius = 6 + e.food_amount
            pygame.draw.circle(self.surface, theme.COL_FOOD_TREE, rect.center, radius)
        elif isinstance(e, Bush):
            pygame.draw.circle(self.surface, theme.COL_BUSH, rect.center, 8)
        elif isinstance(e, WaterSource):
            pygame.draw.rect(self.surface, theme.COL_WATER, rect)
        elif isinstance(e, RestSpot):
            col = theme.COL_REST_SPOT_CAVE if e.kind == "cave" else theme.COL_REST_SPOT_TREE
            pygame.draw.circle(self.surface, col, rect.center, 10)

    def _draw_player(self, world):
        x, y = world.player.pos
        cx, cy = x * TILE_SIZE + TILE_SIZE // 2, y * TILE_SIZE + TILE_SIZE // 2
        pygame.draw.rect(self.surface, theme.COL_PLAYER, (cx - 6, cy - 6, 12, 12))

    def _draw_vision(self, world):
        radius = (VISION_RADIUS_NIGHT if world.time.phase == "night" else VISION_RADIUS_DAY)
        overlay = pygame.Surface((self.surface_w, self.surface_h), pygame.SRCALPHA)
        x, y = world.player.pos
        cx, cy = x * TILE_SIZE + TILE_SIZE // 2, y * TILE_SIZE + TILE_SIZE // 2
        pygame.draw.circle(overlay, theme.COL_HIGHLIGHT, (cx, cy), radius * TILE_SIZE)
        self.surface.blit(overlay, (0, 0))
        if world.time.phase == "night":
            dark = pygame.Surface((self.surface_w, self.surface_h), pygame.SRCALPHA)
            dark.fill((0, 0, 0, 200))
            pygame.draw.circle(dark, (0, 0, 0, 0), (cx, cy), radius * TILE_SIZE)
            self.surface.blit(dark, (0, 0))

    def _draw_phase_tint(self, world):
        tint = theme.PHASE_TINTS.get(world.time.phase)
        if not tint or tint[3] == 0:
            return
        overlay = pygame.Surface((self.surface_w, self.surface_h), pygame.SRCALPHA)
        overlay.fill(tint)
        self.surface.blit(overlay, (0, 0))
```

- [ ] **Step 2: 验证导入**

```bash
python -c "from src.render.scene import SceneRenderer; print('ok')"
```

期望: `ok`

---

### Task 15: 假 AI（规则版，先跑通主循环）

**Files:**
- Modify: `src/ai/controller.py`（创建 + 假 AI）

- [ ] **Step 1: 实现 AIController 基类 + FakeAIController**

```python
"""AIController 接口 + 假 AI 实现（规则版）"""

from src.world.entities import (
    MoveAction, ConsumeAction, WaitAction, ExploreModeAction,
)

class AIController:
    def dispatch(self, snapshot): ...
    def poll_result(self): ...

class FakeAIController(AIController):
    """简单规则：饿就找最近食物，渴就找最近水，困就找最近休息点"""
    def __init__(self):
        self.last_result = None
        self.last_snapshot = None

    def dispatch(self, snapshot):
        self.last_snapshot = snapshot
        self.last_result = self._decide(snapshot)

    def poll_result(self):
        r = self.last_result
        self.last_result = None
        return r

    def _decide(self, snap):
        p = snap.player
        if p.hunger < 40:
            for e in snap.entities:
                if e.type in ("food_tree", "bush") and getattr(e, "food_amount", 0) > 0:
                    return self._move_toward(p.pos, e.pos)
        if p.thirst < 40:
            for e in snap.entities:
                if e.type == "water":
                    return self._move_toward(p.pos, e.pos)
        if p.energy < 30:
            for e in snap.entities:
                if e.type == "rest_spot":
                    return self._move_toward(p.pos, e.pos)
        return ExploreModeAction()

    def _move_toward(self, src, dst):
        sx, sy = src
        dx, dy = dst
        if dx > sx: return MoveAction(dir="east")
        if dx < sx: return MoveAction(dir="west")
        if dy > sy: return MoveAction(dir="south")
        if dy < sy: return MoveAction(dir="north")
        return WaitAction()
```

- [ ] **Step 2: 验证假 AI**

```bash
python -c "
from src.world.world import World
from src.ai.controller import FakeAIController
w = World()
ai = FakeAIController()
snap = w.snapshot_for_ai()
ai.dispatch(snap)
print(ai.poll_result().action_name())
"
```

期望: `explore_mode`

---

### Task 16: 主循环 + main.py

**Files:**
- Create: `src/main.py`

- [ ] **Step 1: 实现 main.py**

```python
"""游戏主类 + 主循环"""

import pygame
import sys
from src.config import (
    WINDOW_WIDTH, WINDOW_HEIGHT,
    AI_DECISION_INTERVAL_SEC, PANEL_WIDTH,
)
from src.world.world import World
from src.render.scene import SceneRenderer
from src.render import theme
from src.ai.controller import FakeAIController

class Game:
    def __init__(self, use_fake_ai=True):
        pygame.init()
        pygame.display.set_caption("AI 生存模拟实验")
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()
        self.world = World()
        scene_rect = pygame.Rect(0, 0, WINDOW_WIDTH - PANEL_WIDTH, WINDOW_HEIGHT)
        self.scene_surface = self.screen.subsurface(scene_rect)
        self.scene = SceneRenderer(self.scene_surface)
        self.ai = FakeAIController()
        self.last_ai_call_ms = 0

    def run(self):
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
            self._ai_tick()
            self.world.tick()
            self._render()
            pygame.display.flip()
            self.clock.tick(60)
        pygame.quit()
        sys.exit(0)

    def _ai_tick(self):
        now = pygame.time.get_ticks()
        if now - self.last_ai_call_ms >= AI_DECISION_INTERVAL_SEC * 1000:
            snap = self.world.snapshot_for_ai()
            self.ai.dispatch(snap)
            self.last_ai_call_ms = now
        action = self.ai.poll_result()
        if action is not None:
            self.world.apply_ai_action(action, tick=self.world.tick_count)
            self.world.decision_count += 1

    def _render(self):
        self.screen.fill(theme.COL_BG)
        self.scene.draw(self.world)

def main():
    Game().run()

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 手动验证（M1 完成标志）**

```bash
python -m src.main
```

期望: 弹出 1280×720 窗口，玩家像素小蓝人站在 (20,15)，每 2 秒做出移动决策（假 AI 规则版）。窗口关闭后退出码 0。

---

## Milestone 2: 接入真 AI

### Task 17: Ollama HTTP 客户端

**Files:**
- Create: `src/ollama_client.py`
- Create: `tests/unit/test_ollama_client.py`

- [ ] **Step 1: 写失败测试**

```python
import pytest
from unittest.mock import patch, MagicMock
from src.ollama_client import OllamaClient

def test_ollama_chat_success():
    client = OllamaClient(base_url="http://localhost:11434", model="gemma2:2b")
    fake_resp = MagicMock()
    fake_resp.json.return_value = {
        "message": {"role": "assistant", "content": '{"action":"wait","params":{}}'}
    }
    fake_resp.raise_for_status.return_value = None
    with patch("src.ollama_client.requests.post", return_value=fake_resp) as p:
        result = client.chat([{"role": "system", "content": "x"}])
    assert result == '{"action":"wait","params":{}}'
    p.assert_called_once()

def test_ollama_chat_timeout_raises():
    import requests
    client = OllamaClient(base_url="http://localhost:11434", model="gemma2:2b", timeout_sec=0.1)
    with patch("src.ollama_client.requests.post", side_effect=requests.Timeout):
        with pytest.raises(requests.Timeout):
            client.chat([{"role":"system","content":"x"}])
```

- [ ] **Step 2: 运行测试，应失败**

- [ ] **Step 3: 实现 OllamaClient**

```python
"""Ollama HTTP 客户端"""

import requests

class OllamaClient:
    def __init__(self, base_url="http://localhost:11434",
                 model="gemma2:2b", timeout_sec=5.0):
        self.base_url = base_url
        self.model = model
        self.timeout_sec = timeout_sec

    def chat(self, messages):
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": messages,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.7, "num_ctx": 2048},
        }
        resp = requests.post(url, json=payload, timeout=self.timeout_sec)
        resp.raise_for_status()
        data = resp.json()
        return data["message"]["content"]

    def health_check(self):
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=2)
            return r.status_code == 200
        except Exception:
            return False
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_ollama_client.py -v
```

期望: 2 passed。

---

### Task 18: JSON 解析器三级回退

**Files:**
- Create: `src/ai/parser.py`
- Create: `tests/unit/test_parser.py`

- [ ] **Step 1: 写失败测试**

```python
from src.ai.parser import parse_response

def test_strict_json_ok():
    text = '{"perception":"x","thought":"y","action":"wait","params":{}}'
    r = parse_response(text)
    assert r.status == "ok"
    assert r.dict["action"] == "wait"

def test_strict_json_invalid_action_falls_back():
    text = '{"perception":"x","thought":"y","action":"fly","params":{}}'
    r = parse_response(text)
    assert r.dict["action"] == "wait"
    assert r.status in ("fallback", "failed")

def test_regex_extraction_with_garbage():
    text = 'blah blah "action":"move","params":{"dir":"north"} more text'
    r = parse_response(text)
    assert r.status in ("fallback", "ok")
    assert r.dict.get("action") in ("move", "wait")

def test_total_garbage_returns_wait():
    text = "完全无关的文字，没有任何 JSON"
    r = parse_response(text)
    assert r.dict["action"] == "wait"
    assert r.status == "failed"

def test_empty_string_returns_wait():
    r = parse_response("")
    assert r.dict["action"] == "wait"
    assert r.status == "failed"
```

- [ ] **Step 2: 运行测试，应失败**

- [ ] **Step 3: 实现 parser.py**

```python
"""AI 输出 JSON 三级回退解析"""

import json
import re
from dataclasses import dataclass

ACTION_SCHEMA = {
    "move":               {"required": ["dir"],    "dir_enum": ["north","south","east","west"]},
    "pickup":             {"required": ["item_id"]},
    "consume":            {"required": ["type"],   "type_enum": ["food","water"]},
    "sleep":              {"required": []},
    "wait":               {"required": []},
    "remember_location":  {"required": ["name","type"]},
    "explore_mode":       {"required": []},
}

WAIT_DICT = {"action": "wait", "params": {}}

@dataclass
class ParseResult:
    status: str
    dict: dict
    perception: str
    thought: str

def _validate(d):
    if not isinstance(d, dict):
        return False
    action = d.get("action")
    if action not in ACTION_SCHEMA:
        return False
    schema = ACTION_SCHEMA[action]
    params = d.get("params", {}) or {}
    for f in schema["required"]:
        if f not in params:
            return False
    if "dir_enum" in schema and params.get("dir") not in schema["dir_enum"]:
        return False
    if "type_enum" in schema and params.get("type") not in schema["type_enum"]:
        return False
    return True

def _regex_extract(text):
    action_m = re.search(r'"action"\s*:\s*"([a-z_]+)"', text)
    if not action_m:
        return None
    action = action_m.group(1)
    params_m = re.search(r'"params"\s*:\s*(\{[^{}]*\})', text)
    if params_m:
        try:
            params = json.loads(params_m.group(1))
        except json.JSONDecodeError:
            params = {}
    else:
        params = {}
    return {"action": action, "params": params, "perception": "", "thought": ""}

def parse_response(text):
    text = text.strip()
    try:
        d = json.loads(text)
        if _validate(d):
            return ParseResult(status="ok", dict=d,
                               perception=d.get("perception",""),
                               thought=d.get("thought",""))
    except json.JSONDecodeError:
        pass
    extracted = _regex_extract(text)
    if extracted and _validate(extracted):
        return ParseResult(status="fallback", dict=extracted,
                           perception="", thought="")
    return ParseResult(status="failed", dict=WAIT_DICT,
                       perception="", thought="")
```

- [ ] **Step 4: 运行测试应通过**

```bash
pytest tests/unit/test_parser.py -v
```

期望: 5 passed。

---

### Task 19: Prompt 模板

**Files:**
- Create: `src/ai/prompt.py`

- [ ] **Step 1: 实现 prompt.py**

```python
"""prompt 组装"""

SYSTEM_PROMPT = """你是生存游戏中的一个像素小人"小蓝"。你的目标是活下去。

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
"""

def _relative_dir(src, dst):
    dx = dst[0] - src[0]
    dy = dst[1] - src[1]
    s = ""
    if dy < 0: s += "N"
    if dy > 0: s += "S"
    if dx < 0: s += "W"
    if dx > 0: s += "E"
    if not s: s = "same"
    dist = abs(dx) + abs(dy)
    return f"{s}{dist}"

def build_user_prompt(snap, injected=None):
    p = snap.player
    lines = []
    if injected:
        lines.append(f"【实验员指令】{injected}")
        lines.append("")
    lines.append("=== 状态 ===")
    t = snap.time
    lines.append(f"tick {t.get('total_minutes',0)} | 第{t['day']}天 {t['hour']:02d}:00 | phase: {t['phase']}")
    lines.append(f"hunger:{p.hunger:.0f} thirst:{p.thirst:.0f} energy:{p.energy:.0f}")
    cur = ""
    if p.current_action:
        cur = f"{p.current_action.action_name()}({p.current_action.params()}) 还剩{p.action_ticks_left} tick"
    lines.append(f"位置: ({p.pos[0]},{p.pos[1]}) | 当前动作: {cur or '无'}")
    lines.append("")
    lines.append(f"=== 视野内 (半径{snap.vision_radius}) ===")
    if not snap.entities:
        lines.append("(空)")
    for e in snap.entities:
        rel = _relative_dir(p.pos, e.pos)
        extra = ""
        if hasattr(e, "food_amount") and e.food_amount is not None:
            extra = f" 剩{e.food_amount}果"
        elif hasattr(e, "comfort") and e.comfort is not None:
            extra = f" comfort={e.comfort}"
        lines.append(f"- {e.type}@{rel}{extra}")
    lines.append("")
    lines.append(f"=== 长期记忆 ({len(snap.memory)}条) ===")
    for m in snap.memory[:5]:
        lines.append(f"- \"{m['name']}\": {m['type']}@({m['pos'][0]},{m['pos'][1]}) 最后见 tick {m['last_seen_tick']}")
    if not snap.memory:
        lines.append("(无)")
    lines.append("")
    lines.append("=== 决策 (输出JSON) ===")
    return "\n".join(lines)
```

- [ ] **Step 2: 验证导入**

```bash
python -c "
from src.world.world import World
from src.ai.prompt import build_user_prompt
w = World()
snap = w.snapshot_for_ai()
print(build_user_prompt(snap)[:200])
"
```

期望: 打印状态/视野/记忆的开头。

---

### Task 20: 真正的 AIController（带 ollama + 解析）

**Files:**
- Modify: `src/ai/controller.py`

- [ ] **Step 1: 追加 OllamaAIController**

在 `src/ai/controller.py` 末尾追加:

```python
import threading
from src.ai.parser import parse_response
from src.ai.prompt import SYSTEM_PROMPT, build_user_prompt
from src.world.entities import (
    MoveAction, PickupAction, ConsumeAction, SleepAction,
    WaitAction, RememberLocationAction, ExploreModeAction,
)

_ACTION_CLASS = {
    "move":               lambda d: MoveAction(dir=d["params"]["dir"]),
    "pickup":             lambda d: PickupAction(item_id=d["params"]["item_id"]),
    "consume":            lambda d: ConsumeAction(type=d["params"]["type"]),
    "sleep":              lambda d: SleepAction(),
    "wait":               lambda d: WaitAction(),
    "remember_location":  lambda d: RememberLocationAction(
        name=d["params"]["name"], type=d["params"]["type"]),
    "explore_mode":       lambda d: ExploreModeAction(),
}

class OllamaAIController(AIController):
    def __init__(self, client, injected=None):
        self.client = client
        self.injected = injected
        self._thread = None
        self._result = None
        self._in_flight = False

    def dispatch(self, snapshot):
        if self._in_flight:
            return
        self._in_flight = True
        self._thread = threading.Thread(target=self._call, args=(snapshot,), daemon=True)
        self._thread.start()

    def _call(self, snapshot):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(snapshot, self.injected)},
        ]
        try:
            text = self.client.chat(messages)
            result = parse_response(text)
        except Exception as e:
            self._result = {"action": WaitAction(), "parse_status": "failed",
                            "perception": "", "thought": "", "error": str(e)}
            self._in_flight = False
            return
        factory = _ACTION_CLASS.get(result.dict.get("action"))
        try:
            action = factory(result.dict) if factory else WaitAction()
        except Exception:
            action = WaitAction()
        self._result = {
            "action": action,
            "parse_status": result.status,
            "perception": result.perception,
            "thought": result.thought,
        }
        self._in_flight = False

    def poll_result(self):
        if not self._in_flight and self._result is not None:
            r = self._result
            self._result = None
            return r
        return None
```

- [ ] **Step 2: 验证语法**

```bash
python -c "from src.ai.controller import OllamaAIController; print('ok')"
```

期望: `ok`

---

### Task 21: 决策日志面板

**Files:**
- Create: `src/render/ui_panels.py`（先放 DecisionPanel）
- Modify: `src/main.py`

- [ ] **Step 1: 实现 DecisionPanel**

```python
"""UI 面板：状态 + 决策日志 + 实验员控件"""

import pygame
from src.render import theme

class DecisionPanel:
    """决策日志：历史 10 条 + 当前决策高亮"""

    HISTORY_VISIBLE = 10

    def __init__(self, surface, x, y, width, height):
        self.surface = surface
        self.rect = pygame.Rect(x, y, width, height)
        self.font = theme.get_font(14)
        self.small = theme.get_font(12)
        self.last_history = []  # 来自 world.history

    def draw(self, world, current_decision):
        pygame.draw.rect(self.surface, theme.COL_PANEL_BG, self.rect)
        y = self.rect.y + 8
        title = self.font.render("决策日志 (最近10条)", True, theme.COL_TEXT)
        self.surface.blit(title, (self.rect.x + 8, y))
        y += 22
        # 历史
        for entry in world.history[-self.HISTORY_VISIBLE:][::-1]:
            line = self._format_entry(entry)
            txt = self.small.render(line, True, theme.COL_TEXT_DIM)
            self.surface.blit(txt, (self.rect.x + 8, y))
            y += 16
        # 当前决策高亮
        if current_decision:
            y += 8
            title2 = self.font.render("当前决策", True, theme.COL_TEXT)
            self.surface.blit(title2, (self.rect.x + 8, y))
            y += 20
            perception = current_decision.get("perception", "")
            thought = current_decision.get("thought", "")
            action = current_decision.get("action")
            parse_status = current_decision.get("parse_status", "ok")
            for line in [
                f"感知: {perception}",
                f"思考: {thought}",
                f"动作: {action.action_name() if action else 'none'}({action.params() if action else {}})",
                f"解析: {self._status_icon(parse_status)} {parse_status}",
            ]:
                txt = self.small.render(line, True, theme.COL_TEXT)
                self.surface.blit(txt, (self.rect.x + 8, y))
                y += 16

    def _format_entry(self, e):
        # entry 可能是 dict（来自 _record_decision）或 DecisionEntry
        tick = e.get("tick", 0)
        action_name = e.get("action_name", e.get("action", "?"))
        status = e.get("status", e.get("parse_status", "ok"))
        icon = self._status_icon(status)
        return f"t={tick} {icon} {action_name}"

    def _status_icon(self, status):
        if status == "ok" or status == "executed":
            return "[ok]"
        if status == "fallback" or status == "blocked":
            return "[⚠]"
        return "[✗]"
```

- [ ] **Step 2: 验证导入**

```bash
python -c "from src.render.ui_panels import DecisionPanel; print('ok')"
```

期望: `ok`

---

### Task 22: 状态面板

**Files:**
- Modify: `src/render/ui_panels.py`（追加 StatusPanel）

- [ ] **Step 1: 实现 StatusPanel**

在 `src/render/ui_panels.py` 追加:

```python
class StatusPanel:
    """状态面板：tick/时间/数值条/位置/背包/视野统计/记忆/决策次数/运行时长"""

    def __init__(self, surface, x, y, width, height):
        self.surface = surface
        self.rect = pygame.Rect(x, y, width, height)
        self.font = theme.get_font(14)
        self.small = theme.get_font(12)

    def draw(self, world):
        pygame.draw.rect(self.surface, theme.COL_PANEL_BG, self.rect)
        x = self.rect.x + 8
        y = self.rect.y + 8
        # 标题
        title = self.font.render("小蓝 状态", True, theme.COL_TEXT)
        self.surface.blit(title, (x, y))
        y += 22
        # tick + 时间
        p = world.player
        t = world.time
        lines = [
            f"tick {world.tick_count}  第{t.day}天 {t.hour:02d}:00",
            f"phase: {t.phase}",
        ]
        for ln in lines:
            self.surface.blit(self.small.render(ln, True, theme.COL_TEXT_DIM), (x, y))
            y += 16
        y += 4
        # 数值条
        for label, val in [("hunger", p.hunger), ("thirst", p.thirst), ("energy", p.energy)]:
            self._draw_bar(x, y, label, val)
            y += 22
        y += 4
        # 位置/背包/视野/记忆/决策/运行时长
        visible = sum(1 for e in world.entities
                      if abs(e.pos[0]-p.pos[0]) + abs(e.pos[1]-p.pos[1]) <= 6)
        runtime = f"{int(world.real_elapsed_seconds//60)}m{int(world.real_elapsed_seconds%60):02d}s"
        for ln in [
            f"位置 ({p.pos[0]},{p.pos[1]})  背包: {'空' if not p.inventory else str(len(p.inventory))}",
            f"视野内 {visible} 物体",
            f"记忆 {len(p.memory)} 位置",
            f"决策 #{world.decision_count}  运行时 {runtime}",
        ]:
            self.surface.blit(self.small.render(ln, True, theme.COL_TEXT_DIM), (x, y))
            y += 16

    def _draw_bar(self, x, y, label, value):
        bar_w = self.rect.width - 16 - 70
        self.small.render  # 静音未使用
        text = self.small.render(f"{label} {int(value):3d}", True, theme.COL_TEXT)
        self.surface.blit(text, (x, y))
        # bar
        bx = x + 70
        pygame.draw.rect(self.surface, (60, 60, 70), (bx, y + 2, bar_w, 10))
        fill = int(bar_w * max(0, min(100, value)) / 100)
        if value > 60:
            col = theme.COL_BAR_GOOD
        elif value > 30:
            col = theme.COL_BAR_MID
        else:
            col = theme.COL_BAR_BAD
        pygame.draw.rect(self.surface, col, (bx, y + 2, fill, 10))
```

- [ ] **Step 2: 验证导入**

```bash
python -c "from src.render.ui_panels import StatusPanel; print('ok')"
```

期望: `ok`

---

### Task 23: 实验员控件

**Files:**
- Modify: `src/render/ui_panels.py`（追加 ExperimenterPanel）
- Modify: `src/main.py`（接线）

- [ ] **Step 1: 实现 ExperimenterPanel**

```python
class ExperimenterPanel:
    """实验员控制：暂停/单步/时间倍率/移动实体/注入指令/保存/加载"""

    def __init__(self, surface, x, y, width, height):
        self.surface = surface
        self.rect = pygame.Rect(x, y, width, height)
        self.font = theme.get_font(14)
        self.small = theme.get_font(12)
        self.buttons = []  # list of (rect, label, callback_name)
        self._build_buttons()

    def _build_buttons(self):
        bx = self.rect.x + 8
        by = self.rect.y + 24
        bw, bh = 70, 22
        gap = 6
        for i, (label, name) in enumerate([
            ("暂停/继续", "toggle_pause"),
            ("单步", "step"),
            ("保存", "save"),
            ("加载", "load"),
        ]):
            r = pygame.Rect(bx + (i % 2) * (bw + gap),
                            by + (i // 2) * (bh + gap), bw, bh)
            self.buttons.append((r, label, name))
        # 时间倍率按钮
        tm_y = by + 2 * (bh + gap) + 10
        for i, m in enumerate([1, 2, 5]):
            r = pygame.Rect(bx + i * (40 + gap), tm_y, 40, bh)
            self.buttons.append((r, f"{m}×", f"time_mult_{m}"))
        # 移动实体按钮
        mv_y = tm_y + bh + gap + 14
        for i, d in enumerate(["N", "E", "S", "W"]):
            r = pygame.Rect(bx + i * (40 + gap), mv_y, 40, bh)
            self.buttons.append((r, d, f"move_{d}"))

    def handle_click(self, mouse_pos):
        for rect, label, name in self.buttons:
            if rect.collidepoint(mouse_pos):
                return name
        return None

    def draw(self, game_state):
        pygame.draw.rect(self.surface, theme.COL_PANEL_BG, self.rect)
        x = self.rect.x + 8
        y = self.rect.y + 6
        title = self.font.render("实验员控制", True, theme.COL_TEXT)
        self.surface.blit(title, (x, y))
        for rect, label, name in self.buttons:
            col = (60, 60, 70)
            if name.startswith("time_mult_") and game_state.time_multiplier == int(name.split("_")[-1]):
                col = theme.COL_BAR_GOOD
            if name == "toggle_pause" and game_state.paused:
                col = theme.COL_BAR_BAD
            pygame.draw.rect(self.surface, col, rect)
            txt = self.small.render(label, True, theme.COL_TEXT)
            self.surface.blit(txt, (rect.x + 6, rect.y + 4))
        # 选中实体 / 注入指令提示
        sel_y = self.rect.y + self.rect.height - 60
        info = f"选中实体: {game_state.selected_entity_id or '(无)'}"
        self.surface.blit(self.small.render(info, True, theme.COL_TEXT_DIM), (x, sel_y))
        inj = game_state.injected_instruction or "(无)"
        self.surface.blit(self.small.render(f"注入指令: {inj}", True, theme.COL_TEXT_DIM),
                          (x, sel_y + 18))
```

- [ ] **Step 2: 接线到 main.py**

修改 `src/main.py` 的 `Game` 类，加入面板与状态:

```python
from src.render.ui_panels import DecisionPanel, StatusPanel, ExperimenterPanel
from src.config import PANEL_WIDTH

class Game:
    def __init__(self, use_fake_ai=True):
        pygame.init()
        pygame.display.set_caption("AI 生存模拟实验")
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()
        self.world = World()
        scene_rect = pygame.Rect(0, 0, WINDOW_WIDTH - PANEL_WIDTH, WINDOW_HEIGHT)
        self.scene_surface = self.screen.subsurface(scene_rect)
        self.scene = SceneRenderer(self.scene_surface)
        panel_x = WINDOW_WIDTH - PANEL_WIDTH
        self.status_panel = StatusPanel(self.screen, panel_x, 0, PANEL_WIDTH, 200)
        self.decision_panel = DecisionPanel(self.screen, panel_x, 200, PANEL_WIDTH, 320)
        self.experimenter_panel = ExperimenterPanel(self.screen, panel_x, 520, PANEL_WIDTH, 200)
        self.ai = FakeAIController()
        self.last_ai_call_ms = 0
        self.current_decision = None
        # 实验员状态
        self.paused = False
        self.time_multiplier = 1
        self.selected_entity_id = None
        self.injected_instruction = None
```

并修改 `run` / `_render` / `_ai_tick` 来支持面板渲染和事件处理（在后续 task 实现）。

- [ ] **Step 3: 验证导入**

```bash
python -c "from src.render.ui_panels import ExperimenterPanel; print('ok')"
```

期望: `ok`

---

## Milestone 3: 实验员能力

### Task 24: 暂停/单步/时间倍率

**Files:**
- Modify: `src/main.py`

- [ ] **Step 1: 在 Game.run 处理实验员点击事件**

替换 `run` 方法:

```python
def run(self):
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._handle_click(event.pos)
        if not self.paused:
            # time_multiplier 控制 tick 速率
            for _ in range(self.time_multiplier):
                self._ai_tick()
                self.world.tick()
                self.world.real_elapsed_seconds += 1 / 60
        self._render()
        pygame.display.flip()
        self.clock.tick(60)
    pygame.quit()
    sys.exit(0)

def _handle_click(self, pos):
    name = self.experimenter_panel.handle_click(pos)
    if name == "toggle_pause":
        self.paused = not self.paused
    elif name == "step":
        if self.paused:
            self._ai_tick()
            self.world.tick()
    elif name and name.startswith("time_mult_"):
        self.time_multiplier = int(name.split("_")[-1])
        self.paused = False
```

- [ ] **Step 2: 修改 _render 显示 current_decision**

```python
def _render(self):
    self.screen.fill(theme.COL_BG)
    self.scene.draw(self.world)
    # 面板渲染
    game_state = type("S", (), {
        "paused": self.paused,
        "time_multiplier": self.time_multiplier,
        "selected_entity_id": self.selected_entity_id,
        "injected_instruction": self.injected_instruction,
    })()
    self.status_panel.draw(self.world)
    self.decision_panel.draw(self.world, self.current_decision)
    self.experimenter_panel.draw(game_state)
```

- [ ] **Step 3: 验证启动**

```bash
python -m src.main
```

期望: 窗口出现，三面板可见，点击"暂停/继续"和"1×/2×/5×"按钮生效。

---

### Task 25: 选中实体 + 移动资源

**Files:**
- Modify: `src/main.py`

- [ ] **Step 1: 添加实体选择逻辑（按 TAB 循环切换）**

在 `Game.__init__` 增加:

```python
self._entity_ids = [e.entity_id for e in self.world.entities]
```

在 `Game.run` 增加键盘处理:

```python
elif event.type == pygame.KEYDOWN:
    if event.key == pygame.K_TAB:
        if self._entity_ids:
            cur = self.selected_entity_id
            idx = self._entity_ids.index(cur) + 1 if cur in self._entity_ids else 0
            self.selected_entity_id = self._entity_ids[idx % len(self._entity_ids)]
    elif event.key in (pygame.K_n, pygame.K_e, pygame.K_s, pygame.K_w):
        if self.selected_entity_id:
            d = {pygame.K_n: (0, -1), pygame.K_e: (1, 0),
                 pygame.K_s: (0, 1), pygame.K_w: (-1, 0)}[event.key]
            self._move_selected_entity(d)
```

并实现:

```python
def _move_selected_entity(self, delta):
    for e in self.world.entities:
        if e.entity_id == self.selected_entity_id:
            nx, ny = e.pos[0] + delta[0], e.pos[1] + delta[1]
            if 0 <= nx < self.world.width and 0 <= ny < self.world.height:
                tile = self.world.get_tile(nx, ny)
                if tile and (tile.value == "grass" or tile.value == "cave"):
                    e.pos = (nx, ny)
            break
```

- [ ] **Step 2: 验证**

启动游戏，按 TAB 切换选中实体，按 N/E/S/W 移动。

---

### Task 26: 指令注入（文本输入框）

**Files:**
- Modify: `src/main.py`

- [ ] **Step 1: 简化版：按 I 进入输入模式，输入文字按 Enter 注入**

在 `Game.__init__` 增加:

```python
self.input_mode = False
self.input_buffer = ""
```

在事件循环增加:

```python
elif event.type == pygame.KEYDOWN:
    if self.input_mode:
        if event.key == pygame.K_RETURN:
            self.injected_instruction = self.input_buffer
            self.input_buffer = ""
            self.input_mode = False
        elif event.key == pygame.K_BACKSPACE:
            self.input_buffer = self.input_buffer[:-1]
        elif event.key == pygame.K_ESCAPE:
            self.input_mode = False
            self.input_buffer = ""
    else:
        if event.key == pygame.K_i:
            self.input_mode = True
```

并在字符输入时（pygame.TEXTINPUT）:

```python
elif event.type == pygame.TEXTINPUT and self.input_mode:
    self.input_buffer += event.text
```

- [ ] **Step 2: 让 injected_instruction 流到 AI**

把 `Game.ai` 的初始化替换为：

```python
if use_fake_ai:
    from src.ai.controller import FakeAIController
    self.ai = FakeAIController()
else:
    from src.ollama_client import OllamaClient
    from src.ai.controller import OllamaAIController
    client = OllamaClient()
    self.ai = OllamaAIController(client, injected=self.injected_instruction)
```

并在每次 `_ai_tick` 之前更新注入：

```python
self.ai.injected = self.injected_instruction
```

注入的指令被消费后清空（在 OllamaAIController 的 `_call` 之后由 Game 把 injected_instruction 置 None；可后续扩展）。

- [ ] **Step 3: 验证**

按 I，输入"去找水"，按回车；观察下次 AI 决策中是否引用该指令。

---

### Task 27: JSON 存档/读档

**Files:**
- Create: `src/persistence.py`
- Create: `tests/unit/test_persistence.py`

- [ ] **Step 1: 写失败测试**

```python
import os, tempfile, json
from src.world.world import World
from src.persistence import save_world, load_world

def test_save_load_roundtrip():
    w = World()
    w.tick()
    w.tick()
    w.player.hunger = 42
    w.player.memory.append({"name":"a","type":"food_tree","pos":(3,3),"last_seen_tick":1})
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "save.json")
        save_world(w, path)
        w2 = load_world(path)
        assert w2.player.hunger == 42
        assert len(w2.player.memory) == 1
        assert w2.tick_count == w.tick_count

def test_load_missing_file_raises():
    import pytest
    with pytest.raises(FileNotFoundError):
        load_world("/tmp/nonexistent_save_xyz.json")

def test_version_mismatch_raises():
    import pytest, tempfile
    w = World()
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "save.json")
        save_world(w, path)
        # 修改 version
        with open(path) as f:
            data = json.load(f)
        data["version"] = "99.0.0"
        with open(path, "w") as f:
            json.dump(data, f)
        with pytest.raises(ValueError):
            load_world(path)
```

- [ ] **Step 2: 实现 persistence.py**

```python
"""存档与加载"""

import json
import os
from src.config import SAVE_VERSION, HISTORY_SAVE_SIZE

def save_world(world, path: str) -> None:
    data = world.to_dict()
    data["version"] = SAVE_VERSION
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_world(path: str):
    from src.world.world import World
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if data.get("version") != SAVE_VERSION:
        raise ValueError(f"save version {data.get('version')} != {SAVE_VERSION}")
    w = World()
    w.from_dict(data)
    return w
```

并在 `src/world/world.py` 追加:

```python
def to_dict(self):
    return {
        "width": self.width,
        "height": self.height,
        "tiles": [[t.value for t in row] for row in self.tiles],
        "entities": [
            {"id": e.entity_id, "type": e.type, "pos": e.pos,
             "food_amount": getattr(e, "food_amount", None),
             "last_regrow_min": getattr(e, "last_regrow_min", None),
             "comfort": getattr(e, "comfort", None),
             "kind": getattr(e, "kind", None)}
            for e in self.entities
        ],
        "player": {
            "pos": list(self.player.pos),
            "hunger": self.player.hunger,
            "thirst": self.player.thirst,
            "energy": self.player.energy,
            "inventory": self.player.inventory,
            "memory": self.player.memory,
        },
        "time": self.time.to_dict(),
        "tick_count": self.tick_count,
        "decision_count": self.decision_count,
        "real_elapsed_seconds": self.real_elapsed_seconds,
        "history": self.history[-HISTORY_SAVE_SIZE:],
    }

def from_dict(self, data):
    from src.world.tiles import TileType
    from src.world.entities import FoodTree, Bush, WaterSource, RestSpot
    self.tiles = [[TileType(v) for v in row] for row in data["tiles"]]
    # entities
    type_map = {"food_tree": FoodTree, "bush": Bush,
                "water": WaterSource, "rest_spot": RestSpot}
    self.entities = []
    for ed in data["entities"]:
        cls = type_map[ed["type"]]
        kwargs = {"entity_id": ed["id"], "pos": tuple(ed["pos"])}
        if ed.get("food_amount") is not None:
            kwargs["food_amount"] = ed["food_amount"]
            kwargs["last_regrow_min"] = ed.get("last_regrow_min", 0)
        if ed.get("comfort") is not None:
            kwargs["comfort"] = ed["comfort"]
            kwargs["kind"] = ed.get("kind", "tree")
        self.entities.append(cls(**kwargs))
    # player
    p = data["player"]
    self.player.pos = tuple(p["pos"])
    self.player.hunger = p["hunger"]
    self.player.thirst = p["thirst"]
    self.player.energy = p["energy"]
    self.player.inventory = p.get("inventory", [])
    self.player.memory = p.get("memory", [])
    # time
    self.time.from_dict(data["time"]) if hasattr(self.time, "from_dict") else None
    if hasattr(self.time, "total_minutes"):
        self.time.total_minutes = data["time"]["total_minutes"]
    self.tick_count = data.get("tick_count", 0)
    self.decision_count = data.get("decision_count", 0)
    self.real_elapsed_seconds = data.get("real_elapsed_seconds", 0)
    self.history = data.get("history", [])
```

并在 `src/world/time_system.py` 追加 from_dict 方法（如已存在则忽略）:

```python
def from_dict(self, d):
    self.total_minutes = d["total_minutes"]
    return self
```

- [ ] **Step 3: 运行测试应通过**

```bash
pytest tests/unit/test_persistence.py -v
```

期望: 3 passed。

---

### Task 28: Game 类接线 save/load 按钮

**Files:**
- Modify: `src/main.py`

- [ ] **Step 1: 接线 save/load 回调**

```python
from src.config import SAVE_DIR
import os, time

def _handle_click(self, pos):
    name = self.experimenter_panel.handle_click(pos)
    if name == "toggle_pause":
        self.paused = not self.paused
    elif name == "step":
        if self.paused:
            self._ai_tick()
            self.world.tick()
    elif name and name.startswith("time_mult_"):
        self.time_multiplier = int(name.split("_")[-1])
        self.paused = False
    elif name == "save":
        self._save_game()
    elif name == "load":
        self._load_game()

def _save_game(self):
    from src.persistence import save_world
    os.makedirs(SAVE_DIR, exist_ok=True)
    path = os.path.join(SAVE_DIR, "latest.json")
    save_world(self.world, path)
    print(f"saved to {path}")

def _load_game(self):
    from src.persistence import load_world
    path = os.path.join(SAVE_DIR, "latest.json")
    if not os.path.exists(path):
        return
    self.world = load_world(path)
    # 取消 in-flight AI（简化：丢弃当前结果）
    self.last_ai_call_ms = pygame.time.get_ticks()
```

- [ ] **Step 2: 验证**

启动游戏 → 点保存 → 修改 hunger → 点加载 → hunger 应回到保存时的值。

---

## Milestone 4: 完善

### Task 29: Game Over 处理

**Files:**
- Modify: `src/main.py`

- [ ] **Step 1: 在 Game 类添加 game_over 状态**

```python
self.game_over = False
self.game_over_cause = ""
```

在 `_render` 里追加（`scene.draw` 之后）:

```python
if self.game_over:
    overlay = pygame.Surface((self.screen.get_width(), self.screen.get_height()), pygame.SRCALPHA)
    overlay.fill((180, 30, 30, 140))
    self.screen.blit(overlay, (0, 0))
    font = theme.get_font(28)
    txt = font.render(f"小蓝死于{self.game_over_cause}", True, theme.COL_TEXT)
    self.screen.blit(txt, (self.screen.get_width()//2 - txt.get_width()//2,
                           self.screen.get_height()//2))
```

在 `run` 主循环开头判断:

```python
self.game_over = self.world.is_game_over()
if self.game_over and not self.game_over_cause:
    if self.world.player.hunger <= 0:
        self.game_over_cause = "饥饿"
    elif self.world.player.thirst <= 0:
        self.game_over_cause = "脱水"
    elif self.world.player.energy <= 0:
        self.game_over_cause = "力竭"
```

并在 `_handle_click` 里：

```python
elif self.game_over:
    if name == "load":
        self._load_game()
        self.game_over = False
        self.game_over_cause = ""
```

- [ ] **Step 2: 验证**

启动 → 用假 AI 等到 hunger 衰减到 0 → 红色遮罩 + 死因文字出现 → 点加载回到正常。

---

### Task 30: 集成测试（mock AI）

**Files:**
- Create: `tests/integration/test_ai_loop.py`
- Create: `tests/integration/__init__.py`

- [ ] **Step 1: 写测试**

```python
from unittest.mock import MagicMock, patch
from src.world.world import World
from src.ai.controller import OllamaAIController

def test_move_action_applied():
    w = World()
    w.player.pos = (5, 5)
    fake_client = MagicMock()
    fake_client.chat.return_value = '{"perception":"x","thought":"y","action":"move","params":{"dir":"north"}}'
    ai = OllamaAIController(fake_client)
    snap = w.snapshot_for_ai()
    ai.dispatch(snap)
    # 等线程完成
    ai._thread.join(timeout=2)
    r = ai.poll_result()
    assert r["action"].action_name() == "move"
    w.apply_ai_action(r["action"], tick=w.tick_count)
    assert w.player.pos == (5, 4)

def test_invalid_json_falls_back_to_wait():
    fake_client = MagicMock()
    fake_client.chat.return_value = "完全无关"
    ai = OllamaAIController(fake_client)
    snap = World().snapshot_for_ai()
    ai.dispatch(snap)
    ai._thread.join(timeout=2)
    r = ai.poll_result()
    assert r["action"].action_name() == "wait"
    assert r["parse_status"] == "failed"
```

- [ ] **Step 2: 运行测试**

```bash
pytest tests/integration/ -v
```

期望: 2 passed。

---

### Task 31: 完整测试套件 + 覆盖率确认

- [ ] **Step 1: 运行所有测试**

```bash
pytest tests/ -v
```

期望: 全部通过（tasks 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 17, 18, 21, 22, 27, 30 提供的测试）。

- [ ] **Step 2: 手动烟雾测试**

```bash
python -m src.main
```

期望:
- 窗口 1280×720，左侧场景，右侧 3 面板
- 小蓝人在 (20,15)，每 2 秒根据假 AI 移动
- 点暂停 → 不再移动
- 点 5× → 移动加速
- 按 TAB → 切换选中实体 → 按 N/E/S/W 移动实体
- 按 I → 输入指令 → 回车注入
- 点保存 → 修改状态 → 点加载 → 状态恢复
- 等 hunger 到 0 → 红色 game over 遮罩 + 死因

---

### Task 32: CLI 参数（实验场景启动）

**Files:**
- Modify: `src/main.py`

- [ ] **Step 1: 支持 --hunger/--thirst/--energy/--pos/--real-ai 启动参数**

```python
import argparse

def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--hunger", type=float, default=None)
    p.add_argument("--thirst", type=float, default=None)
    p.add_argument("--energy", type=float, default=None)
    p.add_argument("--pos", type=int, nargs=2, default=None)
    p.add_argument("--real-ai", action="store_true")
    return p.parse_args()

class Game:
    def __init__(self, args):
        # ... 与之前相同 ...
        if args.hunger is not None: self.world.player.hunger = args.hunger
        if args.thirst is not None: self.world.player.thirst = args.thirst
        if args.energy is not None: self.world.player.energy = args.energy
        if args.pos is not None: self.world.player.pos = tuple(args.pos)
        if args.real_ai:
            from src.ollama_client import OllamaClient
            from src.ai.controller import OllamaAIController
            self.ai = OllamaAIController(OllamaClient(), injected=self.injected_instruction)
        else:
            from src.ai.controller import FakeAIController
            self.ai = FakeAIController()

def main():
    args = parse_args()
    Game(args).run()
```

- [ ] **Step 2: 验证**

```bash
python -m src.main --hunger 15 --thirst 15
python -m src.main --pos 0 0
python -m src.main --real-ai  # 需要 ollama 跑着
```

期望: 启动时玩家初始数值/位置如指定。

---

## 完成检查清单

完成所有 task 后，确认：

- [ ] `pytest tests/` 全部通过
- [ ] `python -m src.main` 可启动并运行
- [ ] 假 AI 模式跑 5 分钟无崩溃
- [ ] 真 AI 模式（ollama 跑通后）能产出合法 JSON 决策
- [ ] 至少完成 5 个实验场景的对比观察（用 CLI 参数）
- [ ] 存档/加载 round-trip 字段一致
- [ ] game over 后能加载存档恢复
- [ ] 决策日志能滚动显示最近 10 条 + 当前决策高亮

---