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
            self.last_regrow_min += FOOD_TREE_REGROW_MINUTES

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
            self.last_regrow_min += BUSH_REGROW_MINUTES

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
