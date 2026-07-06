"""Lifecycle 模块单元测试

覆盖:
- Life dataclass: to_dict / from_dict 往返
- LivesStore: 增/查/聚合/持久化/边界
"""

import json
import os
import tempfile
from pathlib import Path

import pytest

from src.lifecycle.lives import Life, LivesStore, now_iso


# ---------------------------------------------------------------------- #
# Life dataclass
# ---------------------------------------------------------------------- #

def test_life_to_dict_contains_all_fields():
    life = Life(
        life_id=1,
        death_cause="thirst",
        duration_ticks=4321,
        decision_count=200,
        last_10_decisions=[{"tick": 1, "action": "move"}],
        seen_resources={"water": [(10, 15)]},
        final_stats={"hunger": 30, "thirst": 0, "energy": 80},
        wall_clock_start="2026-07-06T10:00:00",
        wall_clock_end="2026-07-06T11:00:00",
    )
    d = life.to_dict()
    assert d["life_id"] == 1
    assert d["death_cause"] == "thirst"
    assert d["duration_ticks"] == 4321
    assert d["decision_count"] == 200
    assert d["last_10_decisions"] == [{"tick": 1, "action": "move"}]
    assert d["seen_resources"] == {"water": [(10, 15)]}
    assert d["final_stats"] == {"hunger": 30, "thirst": 0, "energy": 80}


def test_life_from_dict_roundtrip():
    life = Life(
        life_id=7,
        death_cause="hunger",
        duration_ticks=1234,
        decision_count=42,
        last_10_decisions=[{"tick": 1, "action": "consume"}],
        seen_resources={"food_tree": [(8, 6)]},
        final_stats={"hunger": 0, "thirst": 50, "energy": 100},
    )
    d = life.to_dict()
    restored = Life.from_dict(d)
    assert restored.life_id == 7
    assert restored.death_cause == "hunger"
    assert restored.duration_ticks == 1234
    assert restored.decision_count == 42
    assert restored.last_10_decisions == [{"tick": 1, "action": "consume"}]
    assert restored.seen_resources == {"food_tree": [(8, 6)]}
    assert restored.final_stats == {"hunger": 0, "thirst": 50, "energy": 100}


def test_life_defaults_are_empty_collections():
    """仅传必填字段时,可选 list/dict 应为空(不共享)"""
    life = Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=0)
    assert life.last_10_decisions == []
    assert life.seen_resources == {}
    assert life.final_stats == {}
    assert life.wall_clock_start == ""
    assert life.wall_clock_end == ""


def test_life_defaults_not_shared_between_instances():
    """dataclass 默认 mutable 字段不应在不同实例间共享"""
    a = Life(life_id=1, death_cause="thirst", duration_ticks=1, decision_count=0)
    b = Life(life_id=2, death_cause="hunger", duration_ticks=2, decision_count=0)
    a.last_10_decisions.append({"x": 1})
    a.seen_resources["water"] = [(1, 1)]
    assert b.last_10_decisions == []
    assert b.seen_resources == {}


# ---------------------------------------------------------------------- #
# LivesStore: 基础查询
# ---------------------------------------------------------------------- #

def test_store_empty_on_missing_file(tmp_path):
    """不存在文件时,store 应优雅初始化为空列表"""
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    assert store.lives == []
    assert store.last() is None
    assert store.recent(5) == []
    assert store.cause_counts() == {}


def test_store_empty_on_corrupt_json(tmp_path):
    """JSON 损坏时,store 应降级为空"""
    path = tmp_path / "lives.json"
    path.write_text("{ this is not valid json", encoding="utf-8")
    store = LivesStore(path)
    assert store.lives == []


def test_store_empty_on_empty_dict(tmp_path):
    """空 JSON {} 应解析为空 lives"""
    path = tmp_path / "lives.json"
    path.write_text("{}", encoding="utf-8")
    store = LivesStore(path)
    assert store.lives == []


# ---------------------------------------------------------------------- #
# LivesStore: record / last / recent
# ---------------------------------------------------------------------- #

def test_record_then_last_returns_same_life(tmp_path):
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    life = Life(
        life_id=1,
        death_cause="thirst",
        duration_ticks=100,
        decision_count=5,
    )
    store.record(life)
    last = store.last()
    assert last is not None
    assert last.life_id == 1
    assert last.death_cause == "thirst"


def test_record_persists_immediately(tmp_path):
    """record() 后应立即落盘(开新 store 应能读出)"""
    path = tmp_path / "lives.json"
    s1 = LivesStore(path)
    s1.record(Life(life_id=1, death_cause="thirst", duration_ticks=100, decision_count=5))
    s1.record(Life(life_id=2, death_cause="hunger", duration_ticks=200, decision_count=10))

    s2 = LivesStore(path)
    assert len(s2.lives) == 2
    assert s2.lives[0].life_id == 1
    assert s2.lives[1].life_id == 2


def test_recent_returns_slice(tmp_path):
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    for i in range(5):
        store.record(Life(
            life_id=i, death_cause="thirst",
            duration_ticks=i * 100, decision_count=i,
        ))
    recent = store.recent(3)
    assert len(recent) == 3
    assert [l.life_id for l in recent] == [2, 3, 4]


def test_recent_with_fewer_than_n(tmp_path):
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    store.record(Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1))
    assert len(store.recent(10)) == 1


# ---------------------------------------------------------------------- #
# LivesStore: 聚合
# ---------------------------------------------------------------------- #

def test_cause_counts_aggregation(tmp_path):
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    store.record(Life(life_id=1, death_cause="thirst",   duration_ticks=100, decision_count=1))
    store.record(Life(life_id=2, death_cause="hunger",   duration_ticks=200, decision_count=1))
    store.record(Life(life_id=3, death_cause="thirst",   duration_ticks=300, decision_count=1))
    store.record(Life(life_id=4, death_cause="energy",   duration_ticks=400, decision_count=1))

    counts = store.cause_counts()
    assert counts == {"thirst": 2, "hunger": 1, "energy": 1}


def test_cause_counts_empty_store(tmp_path):
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    assert store.cause_counts() == {}


def test_counts_by_cause_specific(tmp_path):
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    for _ in range(3):
        store.record(Life(life_id=1, death_cause="thirst", duration_ticks=1, decision_count=1))
    store.record(Life(life_id=2, death_cause="hunger", duration_ticks=1, decision_count=1))
    assert store.counts_by_cause("thirst") == 3
    assert store.counts_by_cause("hunger") == 1
    assert store.counts_by_cause("energy") == 0


def test_all_seen_resources_aggregates_across_lives(tmp_path):
    """同 type 的资源位置应合并去重"""
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    life_a = Life(
        life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1,
        seen_resources={"water": [(10, 15), (28, 28)], "food_tree": [(8, 6)]},
    )
    life_b = Life(
        life_id=2, death_cause="hunger", duration_ticks=20, decision_count=1,
        seen_resources={"water": [(10, 15), (15, 15)], "rest_spot": [(1, 1)]},
    )
    store.record(life_a)
    store.record(life_b)
    merged = store.all_seen_resources()
    # water 4 个去重位置
    assert set(tuple(p) for p in merged["water"]) == {(10, 15), (28, 28), (15, 15)}
    assert set(tuple(p) for p in merged["food_tree"]) == {(8, 6)}
    assert set(tuple(p) for p in merged["rest_spot"]) == {(1, 1)}


def test_all_seen_resources_sorted(tmp_path):
    """聚合结果应排序(snapshot 喂给 AI 稳定)"""
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    store.record(Life(
        life_id=1, death_cause="thirst", duration_ticks=1, decision_count=1,
        seen_resources={"water": [(20, 20), (5, 5), (10, 10)]},
    ))
    merged = store.all_seen_resources()
    positions = [tuple(p) for p in merged["water"]]
    assert positions == sorted(positions)


def test_all_seen_resources_empty(tmp_path):
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    assert store.all_seen_resources() == {}


# ---------------------------------------------------------------------- #
# LivesStore: 修改与上限
# ---------------------------------------------------------------------- #

def test_clear_empties_lives(tmp_path):
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    store.record(Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1))
    store.clear()
    assert store.lives == []
    # 重新加载仍为空
    s2 = LivesStore(path)
    assert s2.lives == []


def test_max_lives_cap(tmp_path):
    """超过 MAX_LIVES 条时,只保留最新的 MAX_LIVES 条"""
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    n = LivesStore.MAX_LIVES + 10
    for i in range(n):
        store.record(Life(
            life_id=i, death_cause="thirst",
            duration_ticks=i, decision_count=1,
        ))
    assert len(store.lives) == LivesStore.MAX_LIVES
    # 留下的应是最新 MAX_LIVES 条 (life_id = n - MAX_LIVES ... n-1)
    assert store.lives[0].life_id == n - LivesStore.MAX_LIVES
    assert store.lives[-1].life_id == n - 1


def test_save_creates_parent_dir(tmp_path):
    """save() 应自动 mkdir parent"""
    nested = tmp_path / "a" / "b" / "c" / "lives.json"
    store = LivesStore(nested)
    store.record(Life(life_id=1, death_cause="thirst", duration_ticks=1, decision_count=1))
    assert nested.exists()


def test_save_format_is_json_wrapped(tmp_path):
    """持久化文件应带顶层 {version, lives:[...]}"""
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    store.record(Life(
        life_id=42, death_cause="hunger", duration_ticks=99, decision_count=7,
        seen_resources={"food_tree": [(8, 6)]},
        final_stats={"hunger": 0, "thirst": 60, "energy": 100},
    ))
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert data["version"] == "1.0"
    assert isinstance(data["lives"], list)
    assert data["lives"][0]["life_id"] == 42
    # JSON 无 tuple 类型,落盘为数组; Life.from_dict() 读回时位置仍 OK
    assert data["lives"][0]["seen_resources"]["food_tree"] == [[8, 6]]


def test_save_uses_utf8(tmp_path):
    """中文死因等应能正常存读"""
    path = tmp_path / "lives.json"
    store = LivesStore(path)
    store.record(Life(
        life_id=1, death_cause="渴死", duration_ticks=10, decision_count=1,
        last_10_decisions=[{"note": "中文备注"}],
    ))
    # 不抛异常 + 文字完整
    s2 = LivesStore(path)
    assert s2.lives[0].death_cause == "渴死"
    assert s2.lives[0].last_10_decisions[0]["note"] == "中文备注"


# ---------------------------------------------------------------------- #
# now_iso 工具
# ---------------------------------------------------------------------- #

def test_now_iso_returns_string():
    s = now_iso()
    assert isinstance(s, str)
    # ISO 格式: 'YYYY-MM-DDTHH:MM:SS'
    assert "T" in s
    assert len(s) >= 19
