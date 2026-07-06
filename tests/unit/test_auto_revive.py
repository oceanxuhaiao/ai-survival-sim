"""死亡自动重启 (M5 lifecycle 增强)

行为契约:
- 玩家死亡瞬间, 落档 Life 到 lives.json (已有 _update_game_over 做)
- 短暂延迟 (2.5s) 后自动 _auto_revive(), 创建新世界, 重建 AI(按前史调整阈值)
- 玩家在延迟中点 "加载" 可取消自动复活 (手动覆盖)

测试分两组:
- _next_life_state(): 纯函数, 给 store + prev_life_id → 新 life_id / 阈值 / 已知资源
- _auto_revive(): 通过 SDL_VIDEODRIVER=dummy 起 Game, 验证状态重置
"""

import argparse
import os

import pytest


# 让 pygame 在测试环境无窗口运行 — 必须在 Game 构造前设置
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402


def _make_args(**overrides):
    return argparse.Namespace(
        hunger=overrides.get("hunger"),
        thirst=overrides.get("thirst"),
        energy=overrides.get("energy"),
        pos=overrides.get("pos"),
        real_ai=False,
        model=None,
        headless=True,
        m5=False,
    )


def _game_with_lives_at(tmp_path, **overrides):
    """起一个用 tmp_path 下 lives.json 的 Game 实例"""
    from src.main import Game
    p = tmp_path / "lives.json"
    Game.__init__.__globals__["_lives_path"] = lambda: str(p)
    # 上面这行不可靠 — 用更稳的 monkeypatch 模式:
    from src import main as main_mod
    orig = main_mod._lives_path
    main_mod._lives_path = lambda: str(p)
    try:
        g = Game(_make_args(**overrides))
    finally:
        main_mod._lives_path = orig
    return g


@pytest.fixture
def lives_in_tmp(monkeypatch, tmp_path):
    """每个测试用临时 lives.json, 不污染项目 saves/lives.json"""
    from src import main as main_mod
    p = tmp_path / "lives.json"
    monkeypatch.setattr(main_mod, "_lives_path", lambda: str(p))
    return p


# ---------------------------------------------------------------------- #
# 纯函数: _next_life_state
# ---------------------------------------------------------------------- #

def test_next_life_state_increments_id_from_store(tmp_path):
    from src.lifecycle.lives import LivesStore, Life
    from src.main import _next_life_state
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=5, death_cause="thirst", duration_ticks=10, decision_count=1))
    state = _next_life_state(store, prev_life_id=0)
    assert state["life_id"] == 6


def test_next_life_state_uses_prev_if_store_empty(tmp_path):
    from src.lifecycle.lives import LivesStore
    from src.main import _next_life_state
    store = LivesStore(tmp_path / "lives.json")  # 空
    state = _next_life_state(store, prev_life_id=3)
    assert state["life_id"] == 4


def test_next_life_state_computes_adjusted_thresholds(tmp_path):
    """thirst 死过 2 次 → 本局 THIRST 阈值 +10"""
    from src.lifecycle.lives import LivesStore, Life
    from src.main import _next_life_state
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1))
    store.record(Life(life_id=2, death_cause="thirst", duration_ticks=20, decision_count=1))
    base = {"thirst": 75, "hunger": 60, "energy": 50}
    state = _next_life_state(store, prev_life_id=2, base_thresholds=base)
    assert state["adjusted_thresholds"]["thirst"] == 85   # 75 + 10
    assert state["adjusted_thresholds"]["hunger"] == 60   # 不变


def test_next_life_state_returns_known_resources(tmp_path):
    from src.lifecycle.lives import LivesStore, Life
    from src.main import _next_life_state
    store = LivesStore(tmp_path / "lives.json")
    store.record(Life(
        life_id=1, death_cause="thirst", duration_ticks=10, decision_count=1,
        seen_resources={"water": [(10, 15)], "food_tree": [(8, 6)]},
    ))
    state = _next_life_state(store, prev_life_id=1)
    assert "water" in state["known_resources"]
    assert tuple(state["known_resources"]["water"][0]) == (10, 15)


def test_next_life_state_returns_wall_clock_iso(tmp_path):
    from src.lifecycle.lives import LivesStore
    from src.main import _next_life_state
    store = LivesStore(tmp_path / "lives.json")
    state = _next_life_state(store, prev_life_id=0)
    assert isinstance(state["wall_clock_start"], str)
    assert "T" in state["wall_clock_start"]


# ---------------------------------------------------------------------- #
# 集成: Game._auto_revive 通过 SDL_VIDEODRIVER=dummy 验证状态重置
# ---------------------------------------------------------------------- #

def test_auto_revive_resets_player_stats(lives_in_tmp, tmp_path):
    """_auto_revive 后玩家状态应回到默认 70/70/100"""
    from src.main import Game
    g = Game(_make_args())
    # 模拟死亡
    g.world.player.hunger = 0.0
    g.world.player.thirst = 0.0
    g.world.player.energy = 0.0
    g._auto_revive()
    assert g.world.player.hunger == 70
    assert g.world.player.thirst == 70
    assert g.world.player.energy == 100
    assert g.game_over is False
    assert g.game_over_cause == ""


def test_auto_revive_increments_life_id(lives_in_tmp, tmp_path):
    """_auto_revive 应让 current_life_id += 1"""
    from src.main import Game
    g = Game(_make_args())
    start_id = g.current_life_id
    g.world.player.hunger = 0.0
    g._update_game_over()
    assert g.game_over is True
    assert len(g.lives_store.lives) == 1
    g._auto_revive()
    assert g.current_life_id == start_id + 1


def test_auto_revive_recomputes_adjusted_thresholds(lives_in_tmp, tmp_path):
    """_auto_revive 后 AI 阈值应反映前史"""
    from src.main import Game
    g = Game(_make_args())
    g.world.player.hunger = 0.0
    g._update_game_over()
    g._auto_revive()
    assert g.adjusted_thresholds["hunger"] == 65  # 60 + 5


def test_auto_revive_resets_throttle(lives_in_tmp, tmp_path):
    """_auto_revive 后 AI 节流应重置"""
    from src.main import Game
    g = Game(_make_args())
    g.last_ai_call_ms = 999999
    g._auto_revive()
    assert abs(g.last_ai_call_ms - pygame.time.get_ticks()) < 5000


def test_auto_revive_clears_revive_at_ms(lives_in_tmp, tmp_path):
    """_auto_revive 后应自清 _revive_at_ms"""
    from src.main import Game
    g = Game(_make_args())
    g.world.player.thirst = 0.0
    g._update_game_over()
    assert g._revive_at_ms is not None
    g._auto_revive()
    assert g._revive_at_ms is None


def test_update_game_over_sets_revive_timer(lives_in_tmp, tmp_path):
    """game over 触发瞬间应设置 _revive_at_ms"""
    from src.main import Game
    g = Game(_make_args())
    assert g._revive_at_ms is None
    g.world.player.hunger = 0.0
    g._update_game_over()
    assert g._revive_at_ms is not None
    assert g._revive_at_ms >= pygame.time.get_ticks()


def test_check_auto_revive_triggers_when_timer_elapsed(lives_in_tmp, tmp_path):
    """_check_auto_revive 见计时到点应调 _auto_revive"""
    from src.main import Game
    g = Game(_make_args())
    g.world.player.hunger = 0.0
    g._update_game_over()
    g._revive_at_ms = 0  # 强制过期
    g._check_auto_revive()
    assert g.game_over is False
    assert g.world.player.hunger == 70


def test_check_auto_revive_no_op_when_timer_not_elapsed(lives_in_tmp, tmp_path):
    """计时未到点时 _check_auto_revive 不应动"""
    from src.main import Game
    g = Game(_make_args())
    g.world.player.hunger = 0.0
    g._update_game_over()
    # _revive_at_ms 是未来, _check_auto_revive 不应清 game_over
    g._check_auto_revive()
    assert g.game_over is True


def test_load_cancels_auto_revive(lives_in_tmp, tmp_path, monkeypatch):
    """玩家在 countdown 期间点 "加载" 应取消 auto revive"""
    from src.main import Game
    monkeypatch.setattr("src.main.SAVE_DIR", str(tmp_path))
    monkeypatch.setattr("src.config.SAVE_DIR", str(tmp_path))
    g = Game(_make_args())
    g.world.player.hunger = 0.0
    g._update_game_over()
    assert g._revive_at_ms is not None
    # _load_game: 没存档时 skip, 但应同时清掉 _revive_at_ms
    g._load_game()
    assert g._revive_at_ms is None
