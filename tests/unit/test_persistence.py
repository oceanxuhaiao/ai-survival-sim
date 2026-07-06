"""Persistence 单元测试（M3 Task 27）"""

import json
import os
import tempfile

import pytest

from src.world.world import World
from src.persistence import save_world, load_world


def test_save_load_roundtrip():
    """完整 roundtrip：保存 → 加载 → 关键状态应一致"""
    w = World()
    w.tick()
    w.tick()
    w.player.hunger = 42
    w.player.memory.append({
        "name": "a",
        "type": "food_tree",
        "pos": (3, 3),
        "last_seen_tick": 1,
    })
    w.history.append({
        "tick": 1,
        "action_name": "move",
        "params": {"dir": "north"},
        "status": "executed",
    })
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "save.json")
        save_world(w, path)
        w2 = load_world(path)
        assert w2.player.hunger == 42
        assert len(w2.player.memory) == 1
        assert w2.player.memory[0]["name"] == "a"
        assert w2.tick_count == w.tick_count
        assert w2.decision_count == w.decision_count
        assert w2.real_elapsed_seconds == w.real_elapsed_seconds
        # time
        assert w2.time.total_minutes == w.time.total_minutes
        # tiles 仍为合法 TileType
        from src.world.tiles import TileType
        assert w2.tiles[15][5] == TileType.WATER
        # entities
        food_trees = [e for e in w2.entities if e.type == "food_tree"]
        assert len(food_trees) == 3
        # history
        assert len(w2.history) == 1


def test_load_missing_file_raises():
    """缺文件应 FileNotFoundError"""
    with pytest.raises(FileNotFoundError):
        load_world("/tmp/nonexistent_save_xyz_12345.json")


def test_version_mismatch_raises():
    """version 不一致应 ValueError"""
    w = World()
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "save.json")
        save_world(w, path)
        # 修改 version 字段
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["version"] = "99.0.0"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        with pytest.raises(ValueError):
            load_world(path)
