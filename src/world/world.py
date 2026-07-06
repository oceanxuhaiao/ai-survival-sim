"""World：地图、实体、玩家、时间、tick、动作分发"""

from copy import deepcopy

from src.world.tiles import TileType, is_walkable
from src.world.entities import (
    PlayerState,
    make_default_world,
    FoodTree, Bush, WaterSource, RestSpot,
    MoveAction, ConsumeAction, SleepAction, WaitAction,
    RememberLocationAction, ExploreModeAction, PickupAction,
)
from src.world.time_system import GameTime
from src.ai.snapshot import WorldSnapshot
from src.config import (
    MAP_WIDTH, MAP_HEIGHT,
    PLAYER_START_X, PLAYER_START_Y,
    VISION_RADIUS_DAY, VISION_RADIUS_NIGHT,
    FOOD_RESTORE, WATER_RESTORE,
    HUNGER_MAX, THIRST_MAX, ENERGY_MAX,
    HUNGER_DECAY, THIRST_DECAY,
    ENERGY_DECAY_REST, ENERGY_DECAY_MOVE,
    HISTORY_SAVE_SIZE,
    GAME_START_HOUR,
)


_DIR_OFFSETS = {
    "north": (0, -1),
    "south": (0, 1),
    "west": (-1, 0),
    "east": (1, 0),
}


class World:
    """完整游戏世界：地图+实体+玩家+时间+历史"""

    def __init__(self):
        self.width = MAP_WIDTH
        self.height = MAP_HEIGHT
        # 初始化为全 GRASS
        self.tiles: list[list[TileType]] = [
            [TileType.GRASS] * self.width for _ in range(self.height)
        ]
        self._build_default_layout()
        self.entities: list = make_default_world()
        self.player = PlayerState(pos=(PLAYER_START_X, PLAYER_START_Y))
        self.time = GameTime(total_minutes=GAME_START_HOUR * 60)
        self.tick_count = 0
        self.decision_count = 0
        self.real_elapsed_seconds = 0.0
        self.history: list = []  # list of dict

    # ------------------------------------------------------------------ #
    # 地图
    # ------------------------------------------------------------------ #

    def _build_default_layout(self) -> None:
        # 河流：横贯 y=15
        for x in range(self.width):
            self.tiles[15][x] = TileType.WATER
        # 池塘：左下 (28,28) ~ (30,30) 3x3
        for x in range(28, 31):
            for y in range(28, 31):
                if 0 <= x < self.width and 0 <= y < self.height:
                    self.tiles[y][x] = TileType.WATER
        # 洞穴：左上 (0,0) ~ (1,1) 2x2
        for x in range(2):
            for y in range(2):
                self.tiles[y][x] = TileType.CAVE
        # 大树休息点占格（视觉标记，不影响走路——休息点是实体不是 tile）
        # 但 Tree 类型本身不可走，留单格让玩家视觉上不能穿过
        # 实际休息点使用 RestSpot 实体，不放 TREE tile（保留 TREE tile 仅作装饰）
        # 为与 plan 任务说明一致，添加装饰树 tile
        self.tiles[5][35] = TileType.TREE
        self.tiles[27][6] = TileType.TREE

    def get_tile(self, x: int, y: int) -> TileType | None:
        if x < 0 or x >= self.width or y < 0 or y >= self.height:
            return None
        return self.tiles[y][x]

    # ------------------------------------------------------------------ #
    # tick + 数值
    # ------------------------------------------------------------------ #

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
        # 当前动作步进
        self._step_action()
        # 数值衰减（move 时 energy 多衰减 0.1）
        p = self.player
        move_bonus = ENERGY_DECAY_MOVE - ENERGY_DECAY_REST  # 0.1
        if isinstance(p.current_action, MoveAction):
            p.energy = max(0, p.energy - ENERGY_DECAY_MOVE)
        else:
            p.energy = max(0, p.energy - ENERGY_DECAY_REST)
        p.hunger = max(0, p.hunger - HUNGER_DECAY)
        p.thirst = max(0, p.thirst - THIRST_DECAY)
        # 资源再生
        current_min = self.time.total_minutes
        for e in self.entities:
            if isinstance(e, (FoodTree, Bush)):
                e.regrow_tick(current_min)

    def _step_action(self) -> None:
        """持续执行的 action 步进"""
        p = self.player
        if p.current_action is None:
            return
        if p.action_ticks_left > 0:
            p.action_ticks_left -= 1
            if p.action_ticks_left == 0:
                p.current_action = None

    # ------------------------------------------------------------------ #
    # action 分发
    # ------------------------------------------------------------------ #

    def apply_ai_action(self, action, tick: int) -> str:
        """返回 action_status: executed / blocked / failed / noop"""
        p = self.player

        if isinstance(action, MoveAction):
            return self._apply_move(action, tick)
        if isinstance(action, WaitAction):
            p.current_action = action
            self._record_decision(tick, action, status="executed")
            return "executed"
        if isinstance(action, ConsumeAction):
            return self._apply_consume(action, tick)
        if isinstance(action, SleepAction):
            return self._apply_sleep(action, tick)
        if isinstance(action, RememberLocationAction):
            return self._apply_remember(action, tick)
        if isinstance(action, ExploreModeAction):
            p.current_action = action
            self._record_decision(tick, action, status="executed")
            return "executed"
        if isinstance(action, PickupAction):
            self._record_decision(
                tick, action, status="noop",
                reason="pickup not active in v1",
            )
            return "noop"

        # 兜底
        self._record_decision(tick, action, status="failed", reason="unknown action")
        return "failed"

    def _apply_move(self, action: MoveAction, tick: int) -> str:
        p = self.player
        if action.dir not in _DIR_OFFSETS:
            self._record_decision(
                tick, action, status="blocked",
                reason=f"invalid dir {action.dir!r}",
            )
            return "blocked"
        dx, dy = _DIR_OFFSETS[action.dir]
        nx, ny = p.pos[0] + dx, p.pos[1] + dy
        tile = self.get_tile(nx, ny)
        if tile is None or not is_walkable(tile):
            self._record_decision(
                tick, action, status="blocked",
                reason=f"blocked at ({nx},{ny}) tile={tile}",
            )
            return "blocked"
        # 占格检查：v1 简化，实体占据不阻挡
        if self._is_occupied(nx, ny):
            self._record_decision(
                tick, action, status="blocked",
                reason="entity occupies tile",
            )
            return "blocked"
        p.pos = (nx, ny)
        p.current_action = action
        p.action_ticks_left = 0  # 一次性移动
        self._record_decision(tick, action, status="executed")
        return "executed"

    def _is_occupied(self, x: int, y: int) -> bool:
        # v1 简化：仅 tiles 控制占据，实体不阻挡
        return False

    def _apply_consume(self, action: ConsumeAction, tick: int) -> str:
        p = self.player
        if action.type == "food":
            for e in self.entities:
                if isinstance(e, (FoodTree, Bush)) and self._is_adjacent(p.pos, e.pos):
                    if e.try_consume():
                        p.hunger = min(HUNGER_MAX, p.hunger + FOOD_RESTORE)
                        self._record_decision(tick, action, status="executed")
                        return "executed"
            self._record_decision(tick, action, status="failed", reason="no food adjacent")
            return "failed"
        if action.type == "water":
            for e in self.entities:
                if isinstance(e, WaterSource) and self._is_adjacent(p.pos, e.pos):
                    p.thirst = min(THIRST_MAX, p.thirst + WATER_RESTORE)
                    self._record_decision(tick, action, status="executed")
                    return "executed"
            self._record_decision(tick, action, status="failed", reason="no water adjacent")
            return "failed"
        self._record_decision(tick, action, status="failed", reason="unknown consume type")
        return "failed"

    def _apply_sleep(self, action: SleepAction, tick: int) -> str:
        p = self.player
        for e in self.entities:
            if isinstance(e, RestSpot) and tuple(p.pos) == tuple(e.pos):
                p.energy = min(ENERGY_MAX, p.energy + e.comfort)
                self._record_decision(tick, action, status="executed")
                return "executed"
        self._record_decision(tick, action, status="failed", reason="not on rest_spot")
        return "failed"

    def _apply_remember(self, action: RememberLocationAction, tick: int) -> str:
        p = self.player
        p.memory.append({
            "name": action.name,
            "type": action.type,
            "pos": tuple(p.pos),
            "last_seen_tick": self.tick_count,
        })
        self._record_decision(tick, action, status="executed")
        return "executed"

    @staticmethod
    def _is_adjacent(pos_a, pos_b) -> bool:
        return abs(pos_a[0] - pos_b[0]) + abs(pos_a[1] - pos_b[1]) == 1

    # ------------------------------------------------------------------ #
    # 历史
    # ------------------------------------------------------------------ #

    def _record_decision(self, tick: int, action, status: str, reason: str = "") -> None:
        self.history.append({
            "tick": tick,
            "action_name": action.action_name(),
            "params": action.params(),
            "status": status,
            "reason": reason,
            "hunger": round(self.player.hunger, 1),
            "thirst": round(self.player.thirst, 1),
            "energy": round(self.player.energy, 1),
        })
        self.decision_count += 1

    # ------------------------------------------------------------------ #
    # snapshot
    # ------------------------------------------------------------------ #

    def snapshot_for_ai(
        self,
        vision_radius: int = VISION_RADIUS_DAY,
        known_resources: dict | None = None,
    ) -> WorldSnapshot:
        actual_radius = vision_radius
        if self.time.phase == "night":
            actual_radius = VISION_RADIUS_NIGHT
        px, py = self.player.pos
        visible = []
        for e in self.entities:
            ex, ey = e.pos
            if abs(ex - px) + abs(ey - py) <= actual_radius:
                visible.append(deepcopy(e))
        # 玩家 4 邻居 walkability(让 _decide 知道 immediate 是否被墙阻)
        # out-of-bounds 视为不可达
        def _walk(dir_name):
            dx, dy = _DIR_OFFSETS[dir_name]
            nx, ny = px + dx, py + dy
            t = self.get_tile(nx, ny)
            return t is not None and is_walkable(t)
        walkable_dirs = {d: _walk(d) for d in _DIR_OFFSETS}
        # 浅拷贝 caller 的 known_resources: 防 caller 后续修改污染 snapshot
        return WorldSnapshot(
            player=deepcopy(self.player),
            entities=visible,
            memory=list(self.player.memory),
            time=self.time.to_dict(),
            vision_radius=actual_radius,
            known_resources=dict(known_resources) if known_resources else {},
            walkable_dirs=walkable_dirs,
        )

    # ------------------------------------------------------------------ #
    # persistence（M3 Task 27）
    # ------------------------------------------------------------------ #

    def to_dict(self) -> dict:
        """序列化为 JSON 友好 dict（顶层不含 version，由 persistence 注入）"""
        return {
            "width": self.width,
            "height": self.height,
            "tiles": [[t.value for t in row] for row in self.tiles],
            "entities": [
                {
                    "id": e.entity_id,
                    "type": e.type,
                    "pos": list(e.pos),
                    "food_amount": getattr(e, "food_amount", None),
                    "last_regrow_min": getattr(e, "last_regrow_min", None),
                    "is_finite": getattr(e, "is_finite", None),
                    "comfort": getattr(e, "comfort", None),
                    "kind": getattr(e, "kind", None),
                }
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

    def from_dict(self, data: dict) -> None:
        """从 dict 就地恢复（保持 self.time 引用不变以便 Game 不感知）"""
        from src.world.tiles import TileType
        from src.world.entities import FoodTree, Bush, WaterSource, RestSpot

        # tiles
        self.tiles = [[TileType(v) for v in row] for row in data["tiles"]]
        # entities
        type_map = {
            "food_tree": FoodTree,
            "bush": Bush,
            "water": WaterSource,
            "rest_spot": RestSpot,
        }
        self.entities = []
        for ed in data["entities"]:
            cls = type_map[ed["type"]]
            kwargs: dict = {
                "entity_id": ed["id"],
                "pos": tuple(ed["pos"]),
            }
            if ed.get("food_amount") is not None:
                kwargs["food_amount"] = ed["food_amount"]
                kwargs["last_regrow_min"] = ed.get("last_regrow_min", 0)
            if ed.get("is_finite") is not None:
                kwargs["is_finite"] = ed["is_finite"]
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
        # time: 就地恢复以保持 self.time 引用
        self.time.restore_from_dict(data["time"])
        # counters
        self.tick_count = data.get("tick_count", 0)
        self.decision_count = data.get("decision_count", 0)
        self.real_elapsed_seconds = data.get("real_elapsed_seconds", 0)
        self.history = data.get("history", [])
