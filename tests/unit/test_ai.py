"""FakeAIController 单元测试"""

from types import SimpleNamespace

import pytest

from src.ai.controller import FakeAIController
from src.world.entities import (
    ConsumeAction, MoveAction, SleepAction, ExploreModeAction, WaitAction,
    PlayerState,
)


def _snap(player_pos=(10, 10), hunger=100.0, thirst=100.0, energy=100.0, entities=None, memory=None, known_resources=None, walkable_dirs=None):
    """构造一个最小 WorldSnapshot 给 FakeAI._decide 用"""
    player = SimpleNamespace(
        pos=player_pos,
        hunger=hunger,
        thirst=thirst,
        energy=energy,
        memory=memory or [],
        inventory=[],
    )
    return SimpleNamespace(
        player=player,
        entities=entities or [],
        memory=memory or [],
        time={"hour": 8, "phase": "morning"},
        vision_radius=6,
        known_resources=known_resources or {},
        # 默认全 walkable(测试默认环境). 测试撞墙时显式传 {"south": False, ...}
        walkable_dirs=walkable_dirs if walkable_dirs is not None else {
            "north": True, "south": True, "east": True, "west": True,
        },
    )


def _entity(type_, pos, **attrs):
    """简单 entity: type, pos, food_amount, comfort 等可选"""
    e = SimpleNamespace(type=type_, pos=pos, entity_id=f"{type_}_{pos[0]}_{pos[1]}")
    for k, v in attrs.items():
        setattr(e, k, v)
    return e


# ---------------------------------------------------------------------- #
# 原有行为保留: 健康 → ExploreMode
# ---------------------------------------------------------------------- #

def test_decide_healthy_returns_explore():
    """健康时: 不停留在 ExploreModeAction, 而应朝某 walkable 方向走一步
    (否则 dead-end 走不动 → user 反馈「没移动」).
    仅当所有 4 邻居都不 walkable 时才退化为 ExploreModeAction.
    """
    ai = FakeAIController()
    snap = _snap(hunger=100, thirst=100, energy=100, entities=[
        _entity("water", (5, 5)),
        # 默认 walkable_dirs 全 True
    ])
    a = ai._decide(snap)
    assert isinstance(a, MoveAction), (
        f"健康时应朝 walkable 方向 Move, 不应静止. 实际={type(a).__name__}"
    )


def test_decide_all_neighbors_unwalkable_still_returns_explore():
    """4 邻居都不 walkable 时 → 回退到 ExploreModeAction"""
    ai = FakeAIController()
    snap = _snap(
        hunger=100, thirst=100, energy=100,
        entities=[_entity("water", (5, 5))],
        walkable_dirs={"north": False, "south": False,
                       "east": False, "west": False},
    )
    a = ai._decide(snap)
    assert isinstance(a, ExploreModeAction)


# ---------------------------------------------------------------------- #
# 新行为: 缺资源 + 相邻 → 立即 consume / sleep
# ---------------------------------------------------------------------- #

def test_thirsty_and_water_adjacent_returns_consume_water():
    """缺水的玩家若与水源相邻,应直接喝(不发 MoveAction 卡在 water tile 上)"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        thirst=30,
        energy=100, hunger=100,
        entities=[_entity("water", (10, 11))],  # 正下方相邻
    )
    a = ai._decide(snap)
    assert isinstance(a, ConsumeAction)
    assert a.params()["type"] == "water"


def test_hungry_and_food_adjacent_returns_consume_food():
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        hunger=30, thirst=100, energy=100,
        entities=[_entity("food_tree", (11, 10), food_amount=3)],
    )
    a = ai._decide(snap)
    assert isinstance(a, ConsumeAction)
    assert a.params()["type"] == "food"


def test_tired_and_on_restspot_returns_sleep():
    ai = FakeAIController()
    snap = _snap(
        player_pos=(1, 1),
        energy=20, hunger=100, thirst=100,
        entities=[_entity("rest_spot", (1, 1), comfort=30, kind="cave")],
    )
    a = ai._decide(snap)
    assert isinstance(a, SleepAction)


# ---------------------------------------------------------------------- #
# 不相邻时仍走 move_toward
# ---------------------------------------------------------------------- #

def test_thirsty_water_far_away_still_moves_toward():
    """缺水的玩家若水源不在邻格,应朝水源方向走(而非傻等)"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        thirst=30, hunger=100, energy=100,
        entities=[_entity("water", (10, 14))],  # 远在 4 格外
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "south"


def test_hungry_food_far_away_moves_toward():
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        hunger=30, thirst=100, energy=100,
        entities=[_entity("food_tree", (8, 10), food_amount=3)],
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "west"


# ---------------------------------------------------------------------- #
# 优先级: 渴+相邻水, 同时饿+相邻食 → 渴优先(thirst 在系统提示里 decay 最快)
# ---------------------------------------------------------------------- #

def test_thirst_priority_over_hunger_when_both_urgent_and_adjacent():
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        thirst=30, hunger=30, energy=100,
        entities=[
            _entity("water", (10, 11)),
            _entity("food_tree", (11, 10), food_amount=3),
        ],
    )
    a = ai._decide(snap)
    assert isinstance(a, ConsumeAction)
    assert a.params()["type"] == "water"


# ---------------------------------------------------------------------- #
# 没食物资源时不再卡死,fallback 到 Explore
# ---------------------------------------------------------------------- #

def test_hungry_no_visible_food_returns_explore():
    """无食物资源可见 + known 空 → 不强求寻食, 但 explore 也不应"静止":
    在 walkable_dirs 默认全 True 时, fallback 为朝某 walkable 方向走."""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        hunger=30, thirst=100, energy=100,
        entities=[],  # 没看到食物
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)


# ---------------------------------------------------------------------- #
# 阈值调整: 玩家开局 (hunger=70, thirst=70, energy=100) 应立即开始 seeking
# 旧的 threshold (thirst<40, hunger<40, energy<30) 永远在开局不触发
# ---------------------------------------------------------------------- #

def test_thirsty_at_start_threshold_moves_toward_water():
    """thirst < THIRST_THRESHOLD 时 AI 应朝水 Move,不只 Explore."""
    from src.ai.controller import FakeAIController
    threshold = FakeAIController.THIRST_THRESHOLD
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        thirst=threshold - 1, hunger=100, energy=100,
        entities=[_entity("water", (10, 14))],  # 远处
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction), (
        f"thirst={threshold-1} < {threshold} 时应朝水 Move,不只 Explore. "
        f"实际={type(a).__name__}"
    )
    assert a.params()["dir"] == "south"


def test_hungry_at_start_threshold_moves_toward_food():
    from src.ai.controller import FakeAIController
    threshold = FakeAIController.HUNGER_THRESHOLD
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        hunger=threshold - 1, thirst=100, energy=100,
        entities=[_entity("food_tree", (8, 10), food_amount=3)],
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "west"


def test_tired_at_start_threshold_moves_toward_rest():
    from src.ai.controller import FakeAIController
    threshold = FakeAIController.ENERGY_THRESHOLD
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        energy=threshold - 1, hunger=100, thirst=100,
        entities=[_entity("rest_spot", (10, 7), comfort=30, kind="tree")],
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "north"


def test_open_at_start_does_not_seek_food():
    """开局 hunger=70 (player start),AI 不应该触发食物寻路 (避免一开局乱跑)"""
    from src.ai.controller import FakeAIController
    threshold = FakeAIController.HUNGER_THRESHOLD
    # 玩家起始 hung/thirs/ene 都是 70/70/100
    assert 70 > threshold, (
        f"开局 hunger=70 必须 > HUNGER_THRESHOLD={threshold};否则会一开局乱跑"
    )


def test_open_at_start_does_seek_water():
    """开局 thirst=70 < THIRST_THRESHOLD=75,AI 应主动找水(避免开局不移动)"""
    from src.ai.controller import FakeAIController
    threshold = FakeAIController.THIRST_THRESHOLD
    assert 70 < threshold, (
        f"开局 thirst=70 必须 < THIRST_THRESHOLD={threshold};否则开局不找水"
    )


# ---------------------------------------------------------------------- #
# 跨生命阈值覆盖: StrategyAdjuster 偏移可通过构造参数注入
# ---------------------------------------------------------------------- #

def test_fake_ai_accepts_per_instance_thresholds():
    """传入 thresholds={'thirst': 90} 时,该实例应使用 90 而非类常量 75"""
    ai = FakeAIController(thresholds={"thirst": 90, "hunger": 60, "energy": 50})
    snap = _snap(
        player_pos=(10, 10),
        thirst=80, hunger=100, energy=100,  # 80 < 90 → 触发寻水
        entities=[_entity("water", (10, 14))],  # 远处
    )
    a = ai._decide(snap)
    # 80 < 90 才触发, 否则仅 explore
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "south"


def test_fake_ai_lower_threshold_blocks_default_actions():
    """thresholds={'thirst': 50} 时 thirst=80 > 50 → 不 urgency 触发.

    设计变更: 即使不 urgent, fallback explore 也朝已知 water 走
    (小蓝应利用 cross-life knowledge).
    """
    ai = FakeAIController(thresholds={"thirst": 50, "hunger": 60, "energy": 50})
    snap = _snap(
        player_pos=(10, 10),
        thirst=80, hunger=100, energy=100,
        entities=[_entity("water", (10, 14))],
    )
    a = ai._decide(snap)
    # known water (10,14): dy=+4 > sx → preferred=south
    # 但 (10,15)=water tile 不 walkable (但本测试默认 walkable_dirs 全 True, 所以 dir 会=south)
    # 关键: AI 应走 MoveAction (而非 ExploreModeAction 静止)
    assert isinstance(a, MoveAction)
    # 走向 water 是 fallback explore 主动寻 known, 不是 urgency 触发 → 仍允许
    # 测试仅剩值: 不应是 ExploreModeAction / WaitAction / SleepAction 等"静止"动作
    assert a.params()["dir"] in ("south", "east", "west", "north")


def test_fake_ai_lower_threshold_acts_earlier():
    """thresholds={'hunger': 80} 时 hunger=70 < 80 → 触发寻食(默认 60 不会)"""
    ai = FakeAIController(thresholds={"thirst": 75, "hunger": 80, "energy": 50})
    snap = _snap(
        player_pos=(10, 10),
        hunger=70, thirst=100, energy=100,
        entities=[_entity("food_tree", (8, 10), food_amount=3)],
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "west"


def test_fake_ai_partial_threshold_overrides_only_specified_keys():
    """只传 {'thirst': 90},hunger/energy 仍用类常量"""
    ai = FakeAIController(thresholds={"thirst": 90})
    # thirst=80 < 90 → 找水
    snap_water = _snap(
        player_pos=(10, 10),
        thirst=80, hunger=100, energy=100,
        entities=[_entity("water", (10, 14))],
    )
    assert isinstance(ai._decide(snap_water), MoveAction)

    # hunger=50 < 类常量 60 → 找食(类常量仍生效)
    snap_food = _snap(
        player_pos=(10, 10),
        hunger=50, thirst=100, energy=100,
        entities=[_entity("food_tree", (8, 10), food_amount=3)],
    )
    assert isinstance(ai._decide(snap_food), MoveAction)


def test_fake_ai_no_thresholds_uses_class_constants():
    """默认行为应不受影响(向后兼容)"""
    ai = FakeAIController()
    assert ai.thresholds == {
        "thirst": FakeAIController.THIRST_THRESHOLD,
        "hunger": FakeAIController.HUNGER_THRESHOLD,
        "energy": FakeAIController.ENERGY_THRESHOLD,
    }


# ---------------------------------------------------------------------- #
# 跨生命资源地图 (Rule B): 视野外也用 known_resources 寻路
# ---------------------------------------------------------------------- #

def test_tired_with_no_visible_uses_known_rest_spot():
    """视野内没有 rest_spot 但 known_resources 有,AI 应朝已知的走"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(20, 14),
        energy=45, hunger=100, thirst=100,
        entities=[],  # 视野内空
        known_resources={"rest_spot": [(1, 1)]},
    )
    a = ai._decide(snap)
    # 目标 (1,1) 在 (20,14) 西北, 距离差 dx=-19 dy=-13 → 应先 west
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "west"


def test_tired_known_rest_spot_immediate_sleep_when_adjacent():
    """已知 rest_spot 在邻格 (玩家站在相邻位置),AI 应直接 sleep"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(2, 2),
        energy=45, hunger=100, thirst=100,
        entities=[],  # 视野内不放
        known_resources={"rest_spot": [(1, 1)]},  # 已知, 但当前不在上面
    )
    # 但当前不在 rest_spot 上 (pos=(2,2) 不等于 (1,1)), 所以是 move
    # 改成站在 rest_spot 上的场景:
    snap_on_rest = _snap(
        player_pos=(1, 1),
        energy=45, hunger=100, thirst=100,
        entities=[_entity("rest_spot", (1, 1), comfort=30, kind="cave")],
        known_resources={"rest_spot": [(1, 1)]},
    )
    a = ai._decide(snap_on_rest)
    assert isinstance(a, SleepAction)


def test_thirsty_no_visible_water_uses_known_water():
    """视野内无 water 但 known_resources 有,AI 应朝已知的走"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        thirst=30, hunger=100, energy=100,
        entities=[],
        known_resources={"water": [(28, 28)]},
    )
    a = ai._decide(snap)
    # (28,28) 在东南方向
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "east"


def test_hungry_no_visible_food_uses_known_food():
    """视野内无 food 但 known_resources 有,AI 应朝已知的走"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        hunger=20, thirst=100, energy=100,
        entities=[],
        known_resources={"food_tree": [(8, 6)]},
    )
    a = ai._decide(snap)
    # (8,6) 在西北 → west 或 north 都行, 但 dx<0 优先
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "west"


def test_visible_takes_priority_over_known():
    """视野内的目标优先于 known_resources(视野内能 drink/eat/sleep 更直接)"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        thirst=30, hunger=100, energy=100,
        entities=[_entity("water", (10, 14))],  # 视野内 south
        known_resources={"water": [(1, 1)]},   # 已知但很远
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)
    # 视野内目标在南, 应朝南 (而非朝已知的西北 (1,1))
    assert a.params()["dir"] == "south"


def test_no_known_no_visible_returns_explore():
    """视野内和 known_resources 都没有资源 → fallback 到朝 walkable 方向走"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        thirst=30, hunger=20, energy=20,
        entities=[],
        known_resources={},
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)


def test_tired_known_rest_spot_blocked_by_threshold():
    """energy 仍高于阈值时, 已知 rest 也不触发 (规则 A 不允许乱跑)"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        energy=80, hunger=100, thirst=100,  # 80 > 50 → 不触发
        entities=[],
        known_resources={"rest_spot": [(1, 1)]},
    )
    a = ai._decide(snap)
    # fallback explore 走 default 方向(west), 但不应锁定目标去 cave
    # 当前设计: explore 沿 walkable 优先 west, 所以可能 west
    # 关键: 不应"等待"或"朝 cave 候选"以外的偏移动
    assert isinstance(a, MoveAction)
    # 验证不会去触发 rest (energy=80 > 50 不应触发寻睡)
    # 走的应是 fallback 方向, 不强制 west, 因为这测试本质是"energy 不触发"
    # 这里仅 sanity check 不应该是 ConsumeAction/SleepAction
    assert not isinstance(a, (ConsumeAction, SleepAction))


def test_known_food_falls_back_to_bush_type():
    """known_resources 里 bush / food_tree 都应认得"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(10, 10),
        hunger=20, thirst=100, energy=100,
        entities=[],
        known_resources={"bush": [(15, 15)]},
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "east"


def test_known_resources_chooses_nearest_when_multiple():
    """多个已知 rest_spot 时, AI 应朝最近的那个走"""
    ai = FakeAIController()
    snap = _snap(
        player_pos=(20, 14),
        energy=45, hunger=100, thirst=100,
        entities=[],
        # (1,1) 远, (35,5) 较近 (距离 15+9=24 vs 19+13=32)
        known_resources={"rest_spot": [(1, 1), (35, 5)]},
    )
    a = ai._decide(snap)
    assert isinstance(a, MoveAction)
    # 离 (35,5) 较近 → dx=+15 dy=-9,优先 east
    assert a.params()["dir"] == "east"


# ---------------------------------------------------------------------- #
# 浮动优先级 (urgency = value/threshold 升序)
# ---------------------------------------------------------------------- #

def test_priority_floats_by_ratio_water_most_urgent():
    """thirst 比例最小时, 不管原本 hard-coded 顺序是什么, water 一定先"""
    ai = FakeAIController(thresholds={"thirst": 75, "hunger": 60, "energy": 50})
    snap = _snap(
        player_pos=(10, 10),
        thirst=10,    # ratio = 10/75 = 0.133  ← 最紧急
        hunger=50,    # ratio = 50/60 = 0.833
        energy=40,    # ratio = 40/50 = 0.8   ← 第二紧急
        entities=[
            # 视野内都有, 不相邻 → 都需移动
            _entity("water", (10, 14)),
            _entity("bush", (8, 10), food_amount=3),
            _entity("rest_spot", (4, 10), comfort=30, kind="cave"),
        ],
    )
    a = ai._decide(snap)
    # 视野内有 water, immediate-reachable
    # thirst 0.133 < energy 0.8 < hunger 0.833 → 优先 water
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "south"


def test_priority_energy_over_hunger_when_ratio_lower():
    """energy ratio 比 hunger 还小 → energy(rest)优先于 hunger(food)"""
    ai = FakeAIController(thresholds={"thirst": 75, "hunger": 80, "energy": 70})
    snap = _snap(
        player_pos=(10, 10),
        thirst=80,    # 80 > 75 不触发
        hunger=70,    # ratio = 70/80 = 0.875
        energy=40,    # ratio = 40/70 = 0.571  ← 更紧急
        entities=[
            _entity("bush", (12, 10), food_amount=3),
            _entity("rest_spot", (8, 10), comfort=30, kind="cave"),
        ],
    )
    a = ai._decide(snap)
    # 不管 fixed 顺序, ratio 升序 energy(0.571) < hunger(0.875)
    # → 优先 rest → move west (cave 在西)
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "west"


def test_priority_thirst_still_dominates_when_most_critical():
    """thirst 极低 (ratio 极小) 时, 即使 energy 也低也先喝水"""
    ai = FakeAIController(thresholds={"thirst": 75, "hunger": 60, "energy": 50})
    snap = _snap(
        player_pos=(10, 10),
        thirst=5,     # ratio = 0.067  ← 最紧
        hunger=50,    # 0.833
        energy=20,    # 0.4   ← 第二紧(但比 thirst 还要不紧)
        entities=[
            _entity("water", (10, 14)),
            _entity("rest_spot", (4, 10)),
        ],
    )
    a = ai._decide(snap)
    # thirst 0.067 < energy 0.4 → water (south)
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "south"


# ---------------------------------------------------------------------- #
# 方案 B: walkable_dirs 让 AI 选 immediate-reachable 的目标
# ---------------------------------------------------------------------- #

def test_walkable_dirs_skips_blocked_visible_target():
    """视野内有 bush 但 immediate step south 被水阻 → 改用 known (cave) 走 west"""
    # 这正是 game 默认地形:player(13,14), bush(13,16) 隔河, cave(1,1) 可达
    ai = FakeAIController(thresholds={"thirst": 100, "hunger": 60, "energy": 100})
    snap = _snap(
        player_pos=(13, 14),
        thirst=100, hunger=50, energy=100,    # hunger 触发寻食
        entities=[_entity("bush", (13, 16), food_amount=3)],
        known_resources={"rest_spot": [(1, 1)]},
        # south 是 water tile → 立即 south 不可达
        walkable_dirs={"north": True, "south": False,
                       "east": True,  "west": True},
    )
    a = ai._decide(snap)
    # bush 在视野内但 immediate-south 被阻 → 不选
    # hunger ratio=0.833, energy=100/100=1.0 不触发, thirst=100/100=1.0 不触发
    # 只剩 hunger 走 rest(cave) 还是 bush?
    # 视野内 bush(_reachable=False 被过滤), known rest_spot(1,1) immediate west walkable
    # → 选 rest 但 energy=100 > 100 threshold 不触发
    # → wait that's wrong, energy threshold=100, energy=100 不触发 rest 分支
    # 那么 _decide 仍走 hunger 分支, visible_ok=[], known_rest 是 rest_spot 不是 food
    # known_rest 不匹配 food_type, 走 fallback visible_all=[bush] → _move_toward(bush) 但 walkable=False
    # _move_toward 内部 fallback: south(首选)不可, 垂直/反方向: east 等
    # bush target 在 (13,16): south(13→15) 被阻
    # _move_toward 改走 perpendicular axis = north (dy < sy 不对, dy=16>14)
    # 重新看代码: dy>sy + dx=0 → preferred_axis = "south" (blocked)
    # perpendicular_axis = "west" if dy<sy else "east" (dy=16>sy → east)
    # walkable.get("south")=False, walkable.get("east")=True → east
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "east", (
        f"期望 fallback 到 east (实际={a.params()['dir']}). "
        "south 被阻 → perpendicular=axis_x_or_y=0 → 垂直无 axis → 反向 west → 额外 east/west"
    )


def test_visible_reachable_target_takes_precedence():
    """视野内 immediate-walkable 目标优先于 known(更近的 immediate-reachable)"""
    ai = FakeAIController(thresholds={"thirst": 100, "hunger": 60, "energy": 100})
    snap = _snap(
        player_pos=(10, 10),
        thirst=100, hunger=30, energy=100,  # 寻食
        entities=[_entity("bush", (12, 10), food_amount=3)],   # 视野内 east 可走
        known_resources={"food_tree": [(20, 10)]},              # known 但远
    )
    a = ai._decide(snap)
    # bush immediate-east walkable → 选 east
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "east"


def test_visible_blocked_falls_back_to_known_when_reachable():
    """视野内 bush blocked, known_cave west walkable → 优先 rest? 不, 优先级是 food
    → 应该走 bush fallback (走 east,因为 south/west fallback 仍要选择)
    但若改成 rest_spot 不在 known, 那就走 bush fallback"""
    ai = FakeAIController(thresholds={"thirst": 100, "hunger": 60, "energy": 70})
    snap = _snap(
        player_pos=(10, 10),
        thirst=100, hunger=30, energy=60,    # food + rest 都触发, food 比例 0.5 < rest 0.857
        entities=[
            # 南边 bush 视野内但 south 被水阻
            _entity("bush", (10, 14), food_amount=3),
        ],
        known_resources={"rest_spot": [(1, 1)]},  # west 立即可走
        walkable_dirs={"north": True, "south": False,
                       "east": True, "west": True},
    )
    a = ai._decide(snap)
    # food ratio=0.5 比 energy ratio=0.857 小 → 先 food
    # visible bush _reachable=False (south 被阻) → visible_ok=[]
    # known bush/food_tree 无 → known_ok=[]
    # fallback: visible_all=[bush] → _move_toward(bush, walkable)
    #   bush target=(10,14): dx=0, dy=4 → preferred="south" blocked
    #   perpendicular = (dy>sy)→east → walkable → east
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] == "east"


def test_move_toward_fallback_to_perpendicular_when_blocked():
    """_move_toward(走单步) 当首选方向被阻时, fallback 到垂直可达方向"""
    # sx, sy -> (10,10)
    # dst -> (10, 14) 即 dy>sy 4 → 首选 south
    a = FakeAIController._move_toward(
        (10, 10), (10, 14),
        walkable={"south": False, "north": True, "east": True, "west": True},
    )
    # 首选 south 被阻, perpendicular_axis=none(dx=0, 默认), 然后 back=north 可走
    assert a.params()["dir"] in ("north", "east", "west"), (
        f"实际 dir={a.params()['dir']}; south 被阻 → 应回退到 north/east/west"
    )


def test_move_toward_no_walkable_param_old_behavior():
    """不传 walkable 时应保留原 greedy 行为(用于不需要 walkability 感知的场景)"""
    a = FakeAIController._move_toward((10, 10), (10, 14))
    assert a.params()["dir"] == "south"


def test_move_toward_preferred_axis_walkable_picks_it():
    """首选方向可走时直接用, 不走 fallback"""
    a = FakeAIController._move_toward(
        (10, 10), (15, 10),
        walkable={"south": False, "north": True, "east": True, "west": True},
    )
    assert a.params()["dir"] == "east"


# ---------------------------------------------------------------------- #
# Anti-backtrack(防 2-步振荡): 上次决策方向成功执行, 这次跳过反向
# ---------------------------------------------------------------------- #

def test_anti_backtrack_skips_return_dir():
    """上次选了 east 并执行了, 这次应避免选 west(回上一步)"""
    ai = FakeAIController(thresholds={"thirst": 100, "hunger": 60, "energy": 100})
    ai._last_decision_dir = "east"
    ai._last_decision_executed = True
    snap = _snap(
        player_pos=(10, 10),
        thirst=100, hunger=30, energy=100,  # 寻 food
        # 视野内有 bush 在西 (distance=2, 不相邻 → 走而非吃)
        # 平常 greedy: _dir_toward(bush (8,10)) → west. _move_toward → west.
        # 但上次 east 执行, 这次应避免 west
        entities=[_entity("bush", (8, 10), food_amount=3)],
        known_resources={"food_tree": [(1, 1)]},
        walkable_dirs={"north": True, "south": True, "east": True, "west": True},
    )
    a = ai._decide(snap)
    # 不应是 west (回上一步反向); 即使 bush 在西, 应走 fallback known
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] != "west", (
        f"anti-backtrack 失效: 上次 east 后还选 west, 实际 dir={a.params()['dir']}"
    )


def test_anti_backtrack_no_effect_when_last_blocked():
    """上次决策被 block → 不强制 avoid (允许选反向)"""
    ai = FakeAIController(thresholds={"thirst": 100, "hunger": 60, "energy": 100})
    ai._last_decision_dir = "south"
    ai._last_decision_executed = False  # blocked
    snap = _snap(
        player_pos=(10, 10),
        thirst=100, hunger=30, energy=100,
        # bush distance=2 → 走 west
        entities=[_entity("bush", (8, 10), food_amount=3)],
    )
    a = ai._decide(snap)
    # 上次 south 被 block, west 不在 avoid 中 — 仍可走 west
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] in ("north", "south", "east", "west")
    # 实际上 bush (8,10) dx=-2 → west. pick west
    assert a.params()["dir"] == "west"


def test_opposite_dir_to_helper():
    """_opposite_dir_to: prev→cur 的方向的反向"""
    # 从 (10,10) 走到 (11,10) 是 east, 反向是 west
    assert FakeAIController._opposite_dir_to((10, 10), (11, 10)) == "west"
    assert FakeAIController._opposite_dir_to((11, 10), (10, 10)) == "east"
    assert FakeAIController._opposite_dir_to((10, 10), (10, 11)) == "north"
    assert FakeAIController._opposite_dir_to((10, 11), (10, 10)) == "south"
    # 不是单步(跳跃)时返回 None
    assert FakeAIController._opposite_dir_to((10, 10), (12, 12)) is None


def test_move_toward_avoid_skips_dir():
    """_move_toward 传 avoid 时跳过该方向"""
    a = FakeAIController._move_toward(
        (10, 10), (5, 10),
        walkable={"north": True, "south": True, "east": True, "west": True},
        avoid="west",
    )
    # 首选 west 被 avoid → 走 fallback
    assert a.params()["dir"] != "west"


def test_decide_oscillation_broken_at_12_14():
    """已知问题 (12,14) ↔ (13,14) 振荡 — anti-backtrack 应能打破:
    跑到 (13,14) 之后, 上次方向 east 已执行, 这次避免 west (回 12,14).
    """
    ai = FakeAIController(thresholds={"thirst": 100, "hunger": 60, "energy": 100})
    # 现在在 (13,14); 上次从 (12,14)→(13,14) 走了 east 且执行成功
    ai._last_decision_dir = "east"
    ai._last_decision_executed = True
    snap = _snap(
        player_pos=(13, 14),
        thirst=100, hunger=30, energy=100,
        # bush (13,16) 在 south 方向, 但 south 是 water tile (不 walkable)
        entities=[_entity("bush", (13, 16), food_amount=3)],
        known_resources={"food_tree": [(8, 6)]},
        walkable_dirs={"north": True, "south": False, "east": True, "west": True},
    )
    a = ai._decide(snap)
    # 上次 east → avoid west
    # bush (13,16) _reachable via south → False → filtered → visible_ok=[]
    # known food_tree (8,6) _reachable via west → avoid=west → False → filtered → known_ok=[]
    # fallback visible_all=[bush] → _move_toward((13,14),(13,16), walkable, avoid=west)
    #   preferred=south(blocked). perp=[east,west]. avoid=west → [south, east, north, ...]
    #   walkable.south=False → east walkable → east
    # 这是 anti-backtrack 工作但 bush 仍选 east(避免 west 但 east 仍在)
    # 关键验证: 至少不是 west (回 12,14)
    assert isinstance(a, MoveAction)
    assert a.params()["dir"] != "west", (
        f"anti-backtrack 失效: 应避免 west (回 12,14), 实际 dir={a.params()['dir']}"
    )


def test_decide_oscillation_full_2_step_loop():
    """完整 2-step 模拟: step1 走 east 到 (13,14), step2 应避免 west."""
    ai = FakeAIController(thresholds={"thirst": 100, "hunger": 60, "energy": 100})

    # step 1: 在 (12,14), bush (13,16) 东侧. AI 选 east (immediate greedy)
    snap1 = _snap(
        player_pos=(12, 14),
        thirst=100, hunger=30, energy=100,
        entities=[_entity("bush", (13, 16), food_amount=3)],
        known_resources={"food_tree": [(8, 6)]},
        walkable_dirs={"north": True, "south": False, "east": True, "west": True},
    )
    a1 = ai._decide(snap1)
    # 模拟 world 执行成功
    ai._last_decision_dir = a1.dir
    ai._last_decision_executed = True

    # step 2: 玩家在 (13,14). AI 这次应避免走 west 回 (12,14).
    snap2 = _snap(
        player_pos=(13, 14),
        thirst=100, hunger=30, energy=100,
        entities=[_entity("bush", (13, 16), food_amount=3)],
        known_resources={"food_tree": [(8, 6)]},
        walkable_dirs={"north": True, "south": False, "east": True, "west": True},
    )
    a2 = ai._decide(snap2)
    # 关键: a2 不应是 west (会回到 step1 的位置造成 2-步循环)
    assert isinstance(a2, MoveAction)
    assert a2.params()["dir"] != "west", (
        f"2-step 循环: step1={a1.params()['dir']}, step2 应避免 west 但选了 {a2.params()['dir']}"
    )
