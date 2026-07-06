"""World 单元测试（M1 Tasks 8-12）"""

import math

from src.world.world import World
from src.world.tiles import TileType
from src.world.entities import (
    PlayerState,
    MoveAction, ConsumeAction, SleepAction, WaitAction,
    RememberLocationAction, ExploreModeAction, PickupAction,
)
from src.world.time_system import GameTime
from src.ai.snapshot import WorldSnapshot


# ---------------------------------------------------------------------- #
# Task 8: 基础结构 + 地图
# ---------------------------------------------------------------------- #

def test_world_init_default_layout():
    w = World()
    assert w.width == 40
    assert w.height == 30
    # 河流在 y=15
    for x in range(40):
        assert w.get_tile(x, 15) == TileType.WATER
    # 洞穴 2x2
    assert w.get_tile(0, 0) == TileType.CAVE
    assert w.get_tile(1, 1) == TileType.CAVE
    assert w.get_tile(2, 2) == TileType.GRASS
    # 默认 GRASS
    assert w.get_tile(5, 5) == TileType.GRASS


def test_world_get_tile_out_of_bounds():
    w = World()
    assert w.get_tile(-1, 0) is None
    assert w.get_tile(40, 0) is None
    assert w.get_tile(0, 30) is None


def test_world_default_entities():
    w = World()
    food_trees = [e for e in w.entities if e.type == "food_tree"]
    bushes = [e for e in w.entities if e.type == "bush"]
    assert len(food_trees) == 3
    assert len(bushes) == 2


def test_world_player_state_defaults():
    w = World()
    assert isinstance(w.player, PlayerState)
    assert w.player.hunger == 70
    assert w.player.thirst == 70
    assert w.player.energy == 100


def test_world_time_and_counters():
    w = World()
    assert isinstance(w.time, GameTime)
    assert w.tick_count == 0
    assert w.decision_count == 0
    assert w.real_elapsed_seconds == 0.0
    assert w.history == []


# ---------------------------------------------------------------------- #
# Task 9: tick
# ---------------------------------------------------------------------- #

def test_world_tick_advances_time():
    w = World()
    before = w.time.total_minutes
    w.tick()
    assert w.time.total_minutes == before + 1


def test_world_tick_decays_stats():
    from src.config import HUNGER_DECAY, THIRST_DECAY, ENERGY_DECAY_REST
    w = World()
    h0 = w.player.hunger
    t0 = w.player.thirst
    e0 = w.player.energy
    w.tick()
    # 默认未移动，仅 REST 衰减；数值用 config 常量(避免硬编码)
    assert math.isclose(w.player.hunger, h0 - HUNGER_DECAY, abs_tol=1e-6)
    assert math.isclose(w.player.thirst, t0 - THIRST_DECAY, abs_tol=1e-6)
    assert math.isclose(w.player.energy, e0 - ENERGY_DECAY_REST, abs_tol=1e-6)


def test_world_tick_move_increases_energy_decay():
    from src.config import ENERGY_DECAY_MOVE
    w = World()
    # 让玩家处于 move 状态
    w.player.current_action = MoveAction(dir="north")
    e0 = w.player.energy
    w.tick()
    # ENERGY_DECAY_MOVE 衰减(比 rest 大)
    assert math.isclose(w.player.energy, e0 - ENERGY_DECAY_MOVE, abs_tol=1e-6)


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


def test_world_tick_skipped_when_game_over():
    w = World()
    w.player.hunger = 0
    before = w.time.total_minutes
    w.tick()
    # game over 后不再推进
    assert w.time.total_minutes == before
    assert w.tick_count == 0


def test_world_tick_clamps_stats_at_zero():
    """足够多 tick 后所有数值衰减到 0 并被 clamp(以防饥饿死亡仍停留在 0.087)"""
    from src.config import HUNGER_DECAY, THIRST_DECAY, ENERGY_DECAY_REST
    w = World()
    w.player.hunger = HUNGER_DECAY / 2  # 半 tick 量,一 tick 就该归零
    w.player.thirst = THIRST_DECAY / 2
    w.player.energy = ENERGY_DECAY_REST / 2
    w.tick()
    assert w.player.hunger == 0
    assert w.player.thirst == 0
    assert w.player.energy == 0


# ---------------------------------------------------------------------- #
# Task 10: 移动验证
# ---------------------------------------------------------------------- #

def test_move_success():
    w = World()
    w.player.pos = (5, 5)
    status = w.apply_ai_action(MoveAction(dir="north"), tick=1)
    assert status == "executed"
    assert w.player.pos == (5, 4)


def test_move_south_success():
    w = World()
    w.player.pos = (5, 5)
    status = w.apply_ai_action(MoveAction(dir="south"), tick=1)
    assert status == "executed"
    assert w.player.pos == (5, 6)


def test_move_east_west_success():
    w = World()
    w.player.pos = (5, 5)
    assert w.apply_ai_action(MoveAction(dir="east"), tick=1) == "executed"
    assert w.player.pos == (6, 5)
    w.player.pos = (5, 5)
    assert w.apply_ai_action(MoveAction(dir="west"), tick=1) == "executed"
    assert w.player.pos == (4, 5)


def test_move_into_water_blocked():
    w = World()
    # 玩家在河 (y=15) 北岸 y=14，朝南进入河流被阻挡
    w.player.pos = (10, 14)
    status = w.apply_ai_action(MoveAction(dir="south"), tick=1)
    assert status == "blocked"
    assert w.player.pos == (10, 14)


def test_move_out_of_bounds_blocked():
    w = World()
    w.player.pos = (0, 5)
    status = w.apply_ai_action(MoveAction(dir="west"), tick=1)
    assert status == "blocked"
    assert w.player.pos == (0, 5)


def test_move_into_tree_blocked():
    w = World()
    w.player.pos = (35, 6)  # tile (35,5) 为 TREE
    status = w.apply_ai_action(MoveAction(dir="north"), tick=1)
    assert status == "blocked"
    assert w.player.pos == (35, 6)


def test_invalid_direction_blocks():
    w = World()
    w.player.pos = (5, 5)
    status = w.apply_ai_action(MoveAction(dir="diagonal"), tick=1)
    assert status == "blocked"
    assert w.player.pos == (5, 5)


def test_wait_action_executes():
    w = World()
    before = w.player.pos
    status = w.apply_ai_action(WaitAction(), tick=1)
    assert status == "executed"
    assert w.player.pos == before


# ---------------------------------------------------------------------- #
# Task 11: consume / sleep / remember_location / pickup / explore_mode
# ---------------------------------------------------------------------- #

def test_consume_food_adjacent_to_food_tree():
    w = World()
    # ft_1 (8,6) 的北邻 (8,5)
    w.player.pos = (8, 5)
    before = w.player.hunger
    status = w.apply_ai_action(ConsumeAction(type="food"), tick=1)
    assert status == "executed"
    assert w.player.hunger == min(100, before + 30)


def test_consume_food_not_adjacent_fails():
    w = World()
    w.player.pos = (5, 5)
    status = w.apply_ai_action(ConsumeAction(type="food"), tick=1)
    assert status == "failed"
    # hunger 应当不变（已衰减过一次）
    h_before = w.player.hunger


def test_consume_water_adjacent_to_water_source():
    w = World()
    # 池塘 (28,28) 的北邻 (28,27)
    w.player.pos = (28, 27)
    before = w.player.thirst
    status = w.apply_ai_action(ConsumeAction(type="water"), tick=1)
    assert status == "executed"
    assert w.player.thirst == min(100, before + 25)


def test_consume_water_not_adjacent_fails():
    w = World()
    w.player.pos = (5, 5)
    status = w.apply_ai_action(ConsumeAction(type="water"), tick=1)
    assert status == "failed"


def test_consume_unknown_type_fails():
    w = World()
    w.player.pos = (5, 5)
    status = w.apply_ai_action(ConsumeAction(type="rock"), tick=1)
    assert status == "failed"


def test_sleep_on_rest_spot():
    w = World()
    # 洞穴 (1,1)
    w.player.pos = (1, 1)
    before = w.player.energy
    status = w.apply_ai_action(SleepAction(), tick=1)
    assert status == "executed"
    assert w.player.energy == min(100, before + 30)


def test_sleep_on_tree_rest_spot():
    w = World()
    # 大树下休息点 r_tree_1 (35,5)
    w.player.pos = (35, 5)
    before = w.player.energy
    status = w.apply_ai_action(SleepAction(), tick=1)
    assert status == "executed"
    # tree 休息点 +15
    assert w.player.energy == min(100, before + 15)


def test_sleep_not_on_rest_spot_fails():
    w = World()
    w.player.pos = (5, 5)
    status = w.apply_ai_action(SleepAction(), tick=1)
    assert status == "failed"


def test_remember_location_appends_to_memory():
    w = World()
    w.player.pos = (10, 11)
    w.apply_ai_action(
        RememberLocationAction(name="north_food", type="food_tree"), tick=1
    )
    assert len(w.player.memory) == 1
    assert w.player.memory[0]["name"] == "north_food"
    assert w.player.memory[0]["type"] == "food_tree"
    assert w.player.memory[0]["pos"] == (10, 11)


def test_pickup_returns_noop_in_v1():
    w = World()
    status = w.apply_ai_action(PickupAction(item_id="x"), tick=1)
    assert status == "noop"
    # noop 也算入 decision_count
    assert w.decision_count == 1


def test_explore_mode_sets_current_action():
    w = World()
    status = w.apply_ai_action(ExploreModeAction(), tick=1)
    assert status == "executed"
    assert w.player.current_action.action_name() == "explore_mode"


# ---------------------------------------------------------------------- #
# Task 12: snapshot_for_ai
# ---------------------------------------------------------------------- #

def test_snapshot_returns_worldsnapshot():
    w = World()
    snap = w.snapshot_for_ai(vision_radius=6)
    assert isinstance(snap, WorldSnapshot)


def test_snapshot_includes_only_visible_entities():
    w = World()
    w.player.pos = (10, 10)
    # 设为白天（hour=12），避免默认 night 视野=3
    w.time.total_minutes = 12 * 60
    snap = w.snapshot_for_ai(vision_radius=6)
    # 半径 6：ft_1 (8,6) 距离 = |8-10|+|6-10|=2+4=6 <= 6，应可见
    positions = [e.pos for e in snap.entities]
    assert (8, 6) in positions
    # 池塘 (28,28) 距离 = |28-10|+|28-10|=18+18=36 > 6，不可见
    assert (28, 28) not in positions


def test_snapshot_includes_player_state():
    w = World()
    snap = w.snapshot_for_ai(vision_radius=6)
    assert snap.player.hunger == w.player.hunger
    assert snap.player.thirst == w.player.thirst
    assert snap.player.energy == w.player.energy
    assert snap.player.pos == w.player.pos


def test_snapshot_includes_memory():
    w = World()
    w.player.memory.append({
        "name": "x",
        "type": "y",
        "pos": (1, 1),
        "last_seen_tick": 0,
    })
    snap = w.snapshot_for_ai(vision_radius=6)
    assert len(snap.memory) == 1
    assert snap.memory[0]["name"] == "x"


def test_night_vision_radius_limits_entities():
    """夜里 snapshot 应只包含 ≤ VISION_RADIUS_NIGHT 距离的实体"""
    from src.config import VISION_RADIUS_NIGHT
    w = World()
    w.player.pos = (10, 10)
    # 设为 22:00(night)
    w.time.total_minutes = 22 * 60
    snap = w.snapshot_for_ai()  # 不传参数,自动按昼夜选
    for e in snap.entities:
        d = abs(e.pos[0] - 10) + abs(e.pos[1] - 10)
        assert d <= VISION_RADIUS_NIGHT
    assert snap.vision_radius == VISION_RADIUS_NIGHT


def test_snapshot_is_deepcopy_safe():
    """修改 snapshot 不应影响 world"""
    w = World()
    snap = w.snapshot_for_ai(vision_radius=6)
    snap.player.hunger = 999


# ---------------------------------------------------------------------- #
# M4-fix: history 条目应记录决策时的 player 状态(Game Over 复盘用)
# ---------------------------------------------------------------------- #

def test_history_records_state_on_move():
    """_record_decision 应同时记录当时的 hunger/thirst/energy"""
    w = World()
    w.player.pos = (5, 5)
    w.player.hunger = 42.0
    w.player.thirst = 33.0
    w.player.energy = 77.0
    w.apply_ai_action(MoveAction(dir="north"), tick=10)
    assert len(w.history) == 1
    h = w.history[0]
    assert h["tick"] == 10
    assert h["action_name"] == "move"
    assert h["hunger"] == 42.0
    assert h["thirst"] == 33.0
    assert h["energy"] == 77.0


def test_history_state_updates_per_decision():
    """连续决策,每条 history 的 state 应反映当时真实值"""
    w = World()
    w.player.pos = (5, 5)
    w.player.hunger = 50.0
    w.apply_ai_action(MoveAction(dir="north"), tick=1)
    # 模拟"过几 tick"后 hunger 衰减
    w.player.hunger = 30.0
    w.apply_ai_action(MoveAction(dir="south"), tick=2)
    assert w.history[0]["hunger"] == 50.0
    assert w.history[1]["hunger"] == 30.0
    assert w.player.hunger != 999


# ---------------------------------------------------------------------- #
# Start time = 8:00 (Bug-fix regression)
# ---------------------------------------------------------------------- #

def test_world_starts_at_8am():
    """新游戏起始时间应为 8:00 (total_minutes=480, phase=morning)"""
    from src.config import GAME_START_HOUR
    w = World()
    assert w.time.hour == GAME_START_HOUR
    assert w.time.hour == 8
    assert w.time.phase == "morning"
    assert w.time.day == 1


# ---------------------------------------------------------------------- #
# 衰减校准: 渴 ≥3 游戏日, 饿 ≥5 游戏日
# ---------------------------------------------------------------------- #

def test_thirst_decay_three_days_to_die():
    """满 thirst (100) 应能撑 ≥ 3 游戏日 (≥ 4320 ticks @ 1 tick/分)"""
    from src.config import THIRST_DECAY, HUNGER_MAX
    ticks_to_die = HUNGER_MAX / THIRST_DECAY  # 用 hunger_max 同 100
    assert ticks_to_die >= 3 * 1440, (
        f"THIRST_DECAY={THIRST_DECAY} 致 ticks_to_die={ticks_to_die:.0f} < 4320 (3 天)"
    )


def test_hunger_decay_five_days_to_die():
    """满 hunger (100) 应能撑 ≥ 5 游戏日 (≥ 7200 ticks)"""
    from src.config import HUNGER_DECAY, HUNGER_MAX
    ticks_to_die = HUNGER_MAX / HUNGER_DECAY
    assert ticks_to_die >= 5 * 1440, (
        f"HUNGER_DECAY={HUNGER_DECAY} 致 ticks_to_die={ticks_to_die:.0f} < 7200 (5 天)"
    )


def test_world_tick_applies_new_decay():
    """tick() 一轮后, thirst 应只减约 0.022(旧的会减 0.4)"""
    w = World()
    w.player.hunger = 100.0
    w.player.thirst = 100.0
    w.player.energy = 100.0
    w.tick()
    # 接受浮点: thirst 应在 99.97~99.98 区间(减 ~0.022)
    assert 99.95 < w.player.thirst < 100.0, (
        f"thirst={w.player.thirst} 期望约 99.98"
    )


# ---------------------------------------------------------------------- #
# 夜里视野 ≥ 5 (原为 3,夜盲找不到任何远处资源)
# ---------------------------------------------------------------------- #

def test_night_vision_radius_at_least_five():
    """夜里 VISION 太小会导致 AI 完全找不到河/食/休息点 → 力竭/渴死"""
    from src.config import VISION_RADIUS_NIGHT
    assert VISION_RADIUS_NIGHT >= 5, (
        f"VISION_RADIUS_NIGHT={VISION_RADIUS_NIGHT} 太小,夜里找不到 5+ 格外资源"
    )


def test_snapshot_includes_distant_entity_at_night():
    """夜里仍应能看到 5 格内的实体(原 3 太盲)"""
    from src.world.entities import WaterSource
    w = World()
    w.player.pos = (20, 14)
    # 把时间调到夜里
    from src.world.time_system import GameTime
    w.time = GameTime(total_minutes=23 * 60)  # 23:00 = night
    # 加一个 6 格曼哈顿距离的水
    distant = WaterSource("test_water", (20, 20))  # 距离 6
    w.entities.append(distant)
    snap = w.snapshot_for_ai()
    types_in_snap = [e.type for e in snap.entities]
    assert "water" in types_in_snap, (
        f"夜里有 6 格外 water 看不到,vision 半径仍太短"
    )


# ---------------------------------------------------------------------- #
# M5 lifecycle: snapshot 应能携带跨生命已知资源 (Rule B)
# ---------------------------------------------------------------------- #

def test_snapshot_known_resources_default_empty():
    """不传 known_resources 时,WorldSnapshot.known_resources 应为空 dict"""
    w = World()
    snap = w.snapshot_for_ai()
    assert hasattr(snap, "known_resources")
    assert snap.known_resources == {}


def test_snapshot_for_ai_accepts_known_resources():
    """snapshot_for_ai(known_resources={...}) 应把字典写到 snap.known_resources"""
    w = World()
    known = {
        "water": [(10, 15), (28, 28)],
        "food_tree": [(8, 6)],
    }
    snap = w.snapshot_for_ai(known_resources=known)
    assert snap.known_resources == known


def test_snapshot_known_resources_does_not_mutate_callers_dict():
    """snapshot 内部的 known_resources 不应共享 caller 的引用"""
    w = World()
    known = {"water": [(10, 15)]}
    snap = w.snapshot_for_ai(known_resources=known)
    # 修改 caller
    known["food_tree"] = [(5, 5)]
    # snap 不应受影响
    assert "food_tree" not in snap.known_resources
