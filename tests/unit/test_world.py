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
    w = World()
    h0 = w.player.hunger
    t0 = w.player.thirst
    e0 = w.player.energy
    w.tick()
    # 默认未移动，仅 REST 衰减
    assert math.isclose(w.player.hunger, h0 - 0.3, abs_tol=0.01)
    assert math.isclose(w.player.thirst, t0 - 0.4, abs_tol=0.01)
    assert math.isclose(w.player.energy, e0 - 0.1, abs_tol=0.01)


def test_world_tick_move_increases_energy_decay():
    w = World()
    # 让玩家处于 move 状态
    w.player.current_action = MoveAction(dir="north")
    e0 = w.player.energy
    w.tick()
    # 0.2 energy/tick（move 衰减）
    assert math.isclose(w.player.energy, e0 - 0.2, abs_tol=0.01)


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
    w = World()
    w.player.hunger = 0.1
    w.player.thirst = 0.2
    w.player.energy = 0.05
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
    w = World()
    w.player.pos = (10, 10)
    # 设为 22:00（night）
    w.time.total_minutes = 22 * 60
    snap = w.snapshot_for_ai(vision_radius=6)
    for e in snap.entities:
        d = abs(e.pos[0] - 10) + abs(e.pos[1] - 10)
        assert d <= 3
    assert snap.vision_radius == 3


def test_snapshot_is_deepcopy_safe():
    """修改 snapshot 不应影响 world"""
    w = World()
    snap = w.snapshot_for_ai(vision_radius=6)
    snap.player.hunger = 999
    assert w.player.hunger != 999
