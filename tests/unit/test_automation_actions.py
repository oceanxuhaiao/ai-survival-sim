"""M5: actions 测试(12 个 tool 的纯函数)"""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import argparse

import pygame
import pytest

from src.config import SAVE_DIR
from src.main import Game
from src.automation import actions


@pytest.fixture
def game(dummy_pygame):
    args = argparse.Namespace(
        hunger=None, thirst=None, energy=None,
        pos=None, real_ai=False, model=None,
        headless=True, m5=False,
    )
    g = Game(args)
    yield g
    pygame.quit()


# === 读 ===

def test_act_get_game_state(game):
    s = actions.act_get_game_state(game, {})
    assert s["tick"] == 0
    assert s["player"]["pos"] == [20, 14]


def test_act_get_screenshot_full(game):
    r = actions.act_get_screenshot(game, {"region": "full"})
    assert r["region"] == "full"
    assert r["mimeType"] == "image/png"
    assert len(r["data"]) > 100


def test_act_list_buttons(game):
    r = actions.act_list_buttons(game, {})
    names = {b["name"] for b in r["buttons"]}
    expected = {
        "toggle_pause", "step", "save", "load",
        "time_mult_1", "time_mult_2", "time_mult_5",
        "move_N", "move_E", "move_S", "move_W",
    }
    assert expected.issubset(names)
    # 每个 button 都有 rect + center
    for b in r["buttons"]:
        assert len(b["rect"]) == 4
        assert len(b["center"]) == 2


# === 写(操作) ===

def test_act_click_button_toggle_pause(game):
    r = actions.act_click_button(game, {"name": "toggle_pause"})
    assert r["ok"] is True
    assert game.paused is True
    # 第二次点回 false
    actions.act_click_button(game, {"name": "toggle_pause"})
    assert game.paused is False


def test_act_click_button_unknown_raises(game):
    with pytest.raises(ValueError, match="button .* not found"):
        actions.act_click_button(game, {"name": "nope_does_not_exist"})


def test_act_click_button_missing_name_raises(game):
    with pytest.raises(ValueError, match="'name' .* required"):
        actions.act_click_button(game, {})


def test_act_click_pixel_in_bounds(game):
    r = actions.act_click_pixel(game, {"x": 100, "y": 100})
    assert r["ok"] is True
    assert r == {"ok": True, "x": 100, "y": 100}


def test_act_click_pixel_out_of_bounds_raises(game):
    with pytest.raises(ValueError, match="out of screen bounds"):
        actions.act_click_pixel(game, {"x": 99999, "y": 0})


def test_act_click_pixel_negative_raises(game):
    with pytest.raises(ValueError, match="non-negative"):
        actions.act_click_pixel(game, {"x": -1, "y": 0})


def test_act_press_key_supported(game):
    r = actions.act_press_key(game, {"key": "Tab"})
    assert r["ok"] is True


def test_act_press_key_unsupported_raises(game):
    with pytest.raises(ValueError, match="unsupported key"):
        actions.act_press_key(game, {"key": "F1"})


def test_act_type_text_requires_input_mode(game):
    with pytest.raises(ValueError, match="not in input mode"):
        actions.act_type_text(game, {"text": "hello"})


def test_act_type_text_appends_when_in_input_mode(game):
    # 模拟 input 模式
    game.input_mode = True
    game.input_buffer = ""
    r = actions.act_type_text(game, {"text": "hello"})
    assert r["ok"] is True
    assert game.input_buffer == "hello"
    actions.act_type_text(game, {"text": " world"})
    assert game.input_buffer == "hello world"


def test_act_set_time_mult_valid(game):
    r = actions.act_set_time_mult(game, {"n": 5})
    assert game.time_multiplier == 5
    assert game.paused is False


def test_act_set_time_mult_unpause(game):
    game.paused = True
    actions.act_set_time_mult(game, {"n": 1})
    assert game.paused is False


def test_act_set_time_mult_invalid_raises(game):
    with pytest.raises(ValueError, match="unsupported time multiplier"):
        actions.act_set_time_mult(game, {"n": 3})


def test_act_inject_instruction(game):
    r = actions.act_inject_instruction(game, {"text": "去找水"})
    assert game.injected_instruction == "去找水"
    assert r["injected_instruction"] == "去找水"


def test_act_inject_instruction_clear(game):
    game.injected_instruction = "old"
    actions.act_inject_instruction(game, {"text": ""})
    assert game.injected_instruction == ""


def test_act_save_game_writes_file(game, tmp_path, monkeypatch):
    # 重定向 SAVE_DIR 到 tmp_path(同时 patch 顶层 config 和 actions 的本地 import)
    monkeypatch.setattr("src.config.SAVE_DIR", str(tmp_path))
    monkeypatch.setattr("src.automation.actions.SAVE_DIR", str(tmp_path))
    r = actions.act_save_game(game, {})
    assert r["ok"] is True
    assert os.path.exists(r["path"])
    import json
    with open(r["path"], encoding="utf-8") as f:
        data = json.load(f)
    assert "version" in data
    assert data["tick_count"] == 0


def test_act_load_game_no_file_raises(game, tmp_path, monkeypatch):
    monkeypatch.setattr("src.config.SAVE_DIR", str(tmp_path))
    monkeypatch.setattr("src.automation.actions.SAVE_DIR", str(tmp_path))
    with pytest.raises(FileNotFoundError):
        actions.act_load_game(game, {})


def test_act_load_game_roundtrip(game, tmp_path, monkeypatch):
    monkeypatch.setattr("src.config.SAVE_DIR", str(tmp_path))
    monkeypatch.setattr("src.automation.actions.SAVE_DIR", str(tmp_path))
    # 先 save
    actions.act_save_game(game, {})
    # 改玩家位置
    game.world.player.pos = (1, 1)
    # load 回去
    r = actions.act_load_game(game, {})
    assert r["ok"] is True
    # 玩家位置应回到存档里的 (20, 14)
    assert game.world.player.pos == (20, 14)


def test_act_tick_advances_world(game):
    r = actions.act_tick(game, {"n": 10})
    assert r["new_tick"] == 10
    assert game.world.tick_count == 10


def test_act_tick_default_n_is_1(game):
    r = actions.act_tick(game, {})
    assert r["new_tick"] == 1


def test_act_tick_stops_at_game_over(game):
    # 让 hunger 几 tick 内归零(用 HUNGER_DECAY 半值单 tick 就够)
    from src.config import HUNGER_DECAY
    game.world.player.hunger = HUNGER_DECAY / 2
    # tick 一下 -> game over
    r = actions.act_tick(game, {"n": 5})
    assert r["game_over"] is True
    # game over 后再 tick 不应再推进
    tick_before = game.world.tick_count
    actions.act_tick(game, {"n": 3})
    assert game.world.tick_count == tick_before


def test_dispatch_unknown_tool_raises(game):
    from src.automation.actions import dispatch
    with pytest.raises(ValueError, match="unknown tool"):
        dispatch(game, "fake_tool_xyz", {})


def test_dispatch_dispatches_all_12_tools(game):
    """12 个 tool 都能通过 dispatch 找到 handler"""
    from src.automation.actions import TOOL_REGISTRY
    assert len(TOOL_REGISTRY) == 12
    expected = {
        "get_game_state", "get_screenshot", "list_buttons",
        "click_button", "click_pixel", "press_key", "type_text",
        "set_time_mult", "inject_instruction",
        "save_game", "load_game", "tick",
    }
    assert set(TOOL_REGISTRY.keys()) == expected


def test_dispatch_routes_to_correct_handler(game):
    """dispatch 真的调到对应 handler(get_game_state)"""
    from src.automation.actions import dispatch
    r = dispatch(game, "get_game_state", {})
    assert r["tick"] == 0
    assert r["player"]["pos"] == [20, 14]


def test_fake_ai_decisions_per_tick_not_per_real_second(game):
    """FakeAI 同步,决策应基于 tick 节流,不被 AI_DECISION_INTERVAL_SEC=2 真实秒卡住。
    跑 N 个 tick 后应至少产生 ≥ AI_DECISION_INTERVAL_TICKS 次决策。
    """
    from src.config import AI_DECISION_INTERVAL_TICKS
    n_ticks = AI_DECISION_INTERVAL_TICKS * 3  # 跑 3 个决策周期
    before = game.world.decision_count
    for _ in range(n_ticks):
        game._ai_tick()
        game.world.tick()  # 推进 tick_count,模拟真实主循环节奏
    after = game.world.decision_count
    new_decisions = after - before
    assert new_decisions >= AI_DECISION_INTERVAL_TICKS, (
        f"FakeAI 在 {n_ticks} tick 中只做了 {new_decisions} 决策"
        f"(应 ≥ {AI_DECISION_INTERVAL_TICKS});疑似仍被真实秒节流卡住"
    )


# ---------------------------------------------------------------------- #
# dispatch() 必须在每次 tool call 前 pump lifecycle 钩子.
# 否则 M5 模式 paused=True 下 Game.run() 不会主动推进,
# _check_auto_revive 永远不触发 → 死亡后卡死.
# ---------------------------------------------------------------------- #

def test_dispatch_calls_lifecycle_hooks(monkeypatch, game):
    """dispatch() 调任意 tool 前, 应先触发 _update_game_over + _check_auto_revive"""
    from src.automation.actions import dispatch
    calls = {"update": 0, "check": 0}
    orig_update = game._update_game_over
    orig_check = game._check_auto_revive

    def spy_update():
        calls["update"] += 1
        return orig_update()

    def spy_check():
        calls["check"] += 1
        return orig_check()

    monkeypatch.setattr(game, "_update_game_over", spy_update)
    monkeypatch.setattr(game, "_check_auto_revive", spy_check)
    dispatch(game, "get_game_state", {})
    assert calls["update"] >= 1
    assert calls["check"] >= 1


def test_dispatch_swallows_lifecycle_exceptions(monkeypatch, game):
    """lifecycle 钩子抛异常不应阻塞主工具调用"""
    from src.automation.actions import dispatch

    def boom():
        raise RuntimeError("simulated lifecycle failure")

    monkeypatch.setattr(game, "_update_game_over", boom)
    # dispatch 应仍返回 get_game_state 的结果(不该传播异常)
    result = dispatch(game, "get_game_state", {})
    assert isinstance(result, dict)
    assert "tick" in result


def test_dispatch_invokes_revive_after_death(monkeypatch, game):
    """dispatch() 应在 _check_auto_revive 内部自动触发 _auto_revive (timer=0 模拟已到期)"""
    from src.automation.actions import dispatch
    # 玩家饿死
    game.world.player.hunger = 0.0
    game._update_game_over()
    assert game.game_over is True
    # 强制 timer 已过期
    game._revive_at_ms = 0
    # 再调一次 get_game_state (走 dispatch), 应触发 revive
    dispatch(game, "get_game_state", {})
    # revive 后 game_over 应被清 + 玩家状态应回默认
    assert game.game_over is False
    assert game.world.player.hunger == 70
