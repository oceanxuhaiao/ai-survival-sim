"""M4 Task 30: 集成测试(mock ollama chat)"""

from unittest.mock import MagicMock

from src.world.world import World
from src.ai.controller import OllamaAIController


def test_move_action_applied():
    """mock ollama 返回合法 move JSON -> 决策应用到世界后玩家位置改变"""
    w = World()
    w.player.pos = (5, 5)
    fake_client = MagicMock()
    fake_client.chat.return_value = (
        '{"perception":"x","thought":"y",'
        '"action":"move","params":{"dir":"north"}}'
    )
    ai = OllamaAIController(fake_client)
    snap = w.snapshot_for_ai()
    ai.dispatch(snap)
    # 等线程完成
    assert ai._thread is not None
    ai._thread.join(timeout=2)
    r = ai.poll_result()
    assert r is not None
    assert r["action"].action_name() == "move"
    assert r["parse_status"] == "ok"
    w.apply_ai_action(r["action"], tick=w.tick_count)
    assert w.player.pos == (5, 4)


def test_invalid_json_falls_back_to_wait():
    """mock ollama 返回完全乱码 -> 回退为 wait + parse_status=failed"""
    fake_client = MagicMock()
    fake_client.chat.return_value = "\u5b8c\u5168\u65e0\u5173\u7684\u6587\u5b57\uff0c\u6ca1\u6709\u4efb\u4f55 JSON"
    ai = OllamaAIController(fake_client)
    snap = World().snapshot_for_ai()
    ai.dispatch(snap)
    assert ai._thread is not None
    ai._thread.join(timeout=2)
    r = ai.poll_result()
    assert r is not None
    assert r["action"].action_name() == "wait"
    assert r["parse_status"] == "failed"
