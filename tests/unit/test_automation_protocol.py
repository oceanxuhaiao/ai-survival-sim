"""M5: McpAction / queue 协议测试"""

import threading
import time

from src.automation.protocol import McpAction, make_queue


def test_make_queue_returns_queue():
    import queue
    q = make_queue()
    assert isinstance(q, queue.Queue)


def test_mcp_action_default_state():
    a = McpAction(name="foo", args={"x": 1})
    assert a.name == "foo"
    assert a.args == {"x": 1}
    assert a.result is None
    assert a.error is None
    assert isinstance(a.done, threading.Event)
    assert not a.done.is_set()


def test_mcp_action_set_done():
    a = McpAction(name="x", args={})
    a.result = {"ok": True}
    a.done.set()
    assert a.done.wait(timeout=0.1)
    assert a.result == {"ok": True}


def test_queue_put_get_done_roundtrip():
    q = make_queue()
    a = McpAction(name="tick", args={"n": 5})
    q.put(a)
    got = q.get_nowait()
    assert got is a
    # 模拟主循环处理
    got.result = {"ok": True, "new_tick": 5}
    got.done.set()
    assert a.done.wait(timeout=0.1)
    assert a.result == {"ok": True, "new_tick": 5}
