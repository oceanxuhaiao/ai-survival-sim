"""main.py 中纯函数式 helper 的单元测试(避免启动 pygame)"""

import pytest


def test_format_history_line_basic():
    from src.main import _format_history_line
    h = {
        "tick": 100,
        "action_name": "move",
        "params": {"dir": "north"},
        "status": "executed",
        "hunger": 30.0, "thirst": 25.0, "energy": 80.0,
    }
    out = _format_history_line(h)
    assert "t=100" in out
    assert "move" in out
    assert "north" in out
    assert "H:30.0" in out or "H:30" in out
    assert "T:25.0" in out or "T:25" in out
    assert "ok" in out


def test_format_history_line_blocked():
    from src.main import _format_history_line
    h = {
        "tick": 50, "action_name": "move", "params": {"dir": "south"},
        "status": "blocked", "reason": "out of bounds",
        "hunger": 50, "thirst": 50, "energy": 50,
    }
    out = _format_history_line(h)
    assert "blk" in out


def test_format_history_line_failed_with_reason():
    from src.main import _format_history_line
    h = {
        "tick": 80, "action_name": "consume", "params": {"type": "water"},
        "status": "failed", "reason": "no water adjacent",
        "hunger": 30, "thirst": 5, "energy": 50,
    }
    out = _format_history_line(h)
    assert "fail" in out
    assert "no water" in out


def test_format_history_line_handles_missing_fields():
    from src.main import _format_history_line
    h = {"tick": 1, "action_name": "wait", "params": {}, "status": "executed"}
    out = _format_history_line(h)
    assert "wait" in out
    assert "ok" in out
    # 缺字段不应抛异常
    assert "t=1" in out
