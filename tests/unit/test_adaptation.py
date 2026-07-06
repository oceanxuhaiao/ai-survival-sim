"""StrategyAdjuster 单元测试 (lifecycle/adaptation.py)

设计目的: 让 AI 跨死亡累积经验
- Rule A: 死因 → 阈值偏移 (渴死过 → 找水阈值更高,更早动手)
- Rule B: 跨生命资源地图 (在 snapshot 里塞 all_seen_resources), 由
  LivesStore.all_seen_resources() 直接喂, 不在 adaptation.py 里实现

测试覆盖:
- 空历史 → 无偏移
- 单死因多次 → 阈值按阶梯式上调
- 上限 MAX_BUMP cap
- 多死因 → 各偏移独立
- 建议摘要含人类可读信息
"""

import pytest

from src.lifecycle.lives import Life, LivesStore
from src.lifecycle.adaptation import StrategyAdjuster


# ---------------------------------------------------------------------- #
# 基础: 无历史
# ---------------------------------------------------------------------- #

def test_no_history_returns_base_thresholds(tmp_path):
    """空 store → 阈值与 base 完全一致"""
    store = LivesStore(tmp_path / "lives.json")
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    assert adj.adjusted_thresholds(base) == base


def test_no_history_suggestion_is_neutral(tmp_path):
    adj = StrategyAdjuster(LivesStore(tmp_path / "lives.json"))
    summary = adj.suggestion_summary()
    # 空历史 → 友好提示但无具体调整
    assert "无" in summary or "首次" in summary or "新" in summary
    assert "渴" not in summary
    assert "饿" not in summary


# ---------------------------------------------------------------------- #
# 单死因 → 阈值偏移
# ---------------------------------------------------------------------- #

def test_one_thirst_death_bumps_thirst_threshold(tmp_path):
    """渴死过一次 → THIRST 阈值 +5"""
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    adj_thresholds = adj.adjusted_thresholds(base)
    assert adj_thresholds["thirst"] == 80  # 75 + 5
    assert adj_thresholds["hunger"] == 60   # 不变
    assert adj_thresholds["energy"] == 50   # 不变


def test_one_hunger_death_bumps_hunger_threshold(tmp_path):
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="hunger", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    adj_thresholds = adj.adjusted_thresholds(base)
    assert adj_thresholds["hunger"] == 65  # 60 + 5
    assert adj_thresholds["thirst"] == 75
    assert adj_thresholds["energy"] == 50


def test_one_energy_death_bumps_energy_threshold(tmp_path):
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="energy", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    adj_thresholds = adj.adjusted_thresholds(base)
    assert adj_thresholds["energy"] == 55  # 50 + 5


# ---------------------------------------------------------------------- #
# 多次死因 → 阶梯式上调
# ---------------------------------------------------------------------- #

def test_three_thirst_deaths_bump_more(tmp_path):
    """渴死 3 次 → THIRST 阈值 +15 (3 * BUMP)"""
    store = LivesStore(tmp_path / "lives.json")
    for _ in range(3):
        store.record(Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    adj_thresholds = adj.adjusted_thresholds(base)
    assert adj_thresholds["thirst"] == 90  # 75 + 15


def test_max_bump_caps_threshold(tmp_path):
    """多次死亡时,偏移被 MAX_BUMP cap,不会无限大"""
    store = LivesStore(tmp_path / "lives.json")
    for _ in range(100):
        store.record(Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    adj_thresholds = adj.adjusted_thresholds(base)
    cap = adj.MAX_BUMP
    assert adj_thresholds["thirst"] == 75 + cap


# ---------------------------------------------------------------------- #
# 多死因 → 各阈值独立
# ---------------------------------------------------------------------- #

def test_multiple_causes_each_independent(tmp_path):
    """渴死 2 次 + 饿死 1 次 → THIRST +10, HUNGER +5, ENERGY 不变"""
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1))
    store.record(Life(life_id=2, death_cause="thirst", duration_ticks=10, decision_count=1))
    store.record(Life(life_id=3, death_cause="hunger", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    adj_thresholds = adj.adjusted_thresholds(base)
    assert adj_thresholds["thirst"] == 85  # 75 + 10
    assert adj_thresholds["hunger"] == 65  # 60 + 5
    assert adj_thresholds["energy"] == 50


# ---------------------------------------------------------------------- #
# 死因之外的 life 不会误算
# ---------------------------------------------------------------------- #

def test_abandoned_cause_does_not_affect_thresholds(tmp_path):
    """被放弃(abandoned) 不是缺资源, 不应触发阈值偏移"""
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="abandoned", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    assert adj.adjusted_thresholds(base) == base


def test_unknown_cause_does_not_crash(tmp_path):
    """未知死因也不应让程序崩溃"""
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="alien_invasion", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    assert adj.adjusted_thresholds(base) == base


# ---------------------------------------------------------------------- #
# 建议摘要 (UI / 前世遗言用)
# ---------------------------------------------------------------------- #

def test_suggestion_summary_mentions_thirst_when_died_of_thirst(tmp_path):
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    summary = adj.suggestion_summary()
    assert "渴" in summary or "水" in summary


def test_suggestion_summary_mentions_hunger_when_died_of_hunger(tmp_path):
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="hunger", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    summary = adj.suggestion_summary()
    assert "饿" in summary or "食" in summary


def test_suggestion_summary_lists_recent_lives(tmp_path):
    """摘要应提到上一局死的局数, 让玩家有连续感"""
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="thirst", duration_ticks=123, decision_count=5))
    store.record(Life(life_id=2, death_cause="hunger", duration_ticks=234, decision_count=10))
    adj = StrategyAdjuster(store)
    summary = adj.suggestion_summary()
    # 至少出现一次"上" "前" "之前" 等表过去的词
    assert any(kw in summary for kw in ("上", "前", "曾", "之前", "曾经"))


# ---------------------------------------------------------------------- #
# 不变性: 调多次阈值, base 不变
# ---------------------------------------------------------------------- #

def test_adjusted_thresholds_does_not_mutate_base(tmp_path):
    """adjusted_thresholds 是新 dict, 不改原 base"""
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1))
    adj = StrategyAdjuster(store)
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    base_copy = dict(base)
    adj.adjusted_thresholds(base)
    assert base == base_copy


# ---------------------------------------------------------------------- #
# 资源提示 (Rule B 接口, 实际聚合在 LivesStore)
# ---------------------------------------------------------------------- #

def test_known_resource_types_returns_aggregated_map(tmp_path):
    """known_resource_positions 应聚合所有生命的资源位置(规则 B)"""
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(
        life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1,
        seen_resources={"water": [(10, 15)], "food_tree": [(8, 6)]},
    ))
    store.record(Life(
        life_id=2, death_cause="hunger", duration_ticks=10, decision_count=1,
        seen_resources={"water": [(15, 15)], "rest_spot": [(1, 1)]},
    ))
    adj = StrategyAdjuster(store)
    known = adj.known_resource_positions()
    # water 2 个去重位置
    assert set(tuple(p) for p in known["water"]) == {(10, 15), (15, 15)}
    assert set(tuple(p) for p in known["food_tree"]) == {(8, 6)}
    assert set(tuple(p) for p in known["rest_spot"]) == {(1, 1)}


def test_known_resource_positions_empty_when_no_history(tmp_path):
    adj = StrategyAdjuster(LivesStore(tmp_path / "lives.json"))
    assert adj.known_resource_positions() == {}
