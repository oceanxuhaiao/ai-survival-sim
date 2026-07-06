"""M5: snapshot 测试(get_game_state + get_screenshot)"""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import argparse
import base64

import pygame
import pytest

from src.config import WINDOW_WIDTH, WINDOW_HEIGHT
from src.main import Game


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


def test_get_game_state_basic_shape(game):
    from src.automation.snapshot import get_game_state
    state = get_game_state(game)
    # 顶层字段
    assert state["tick"] == 0
    assert state["game_over"] is False
    assert state["player"]["pos"] == [20, 14]
    assert state["player"]["hunger"] == 70
    assert state["time"]["phase"] in ("dawn", "morning", "afternoon", "evening", "night")
    assert state["experimenter"]["paused"] is False
    assert state["experimenter"]["input_mode"] is False


def test_get_game_state_after_tick(game):
    from src.automation.snapshot import get_game_state
    from src.config import ENERGY_DECAY_REST  # 比 hunger 衰减大,round 后不会回原值
    game._ai_tick()
    game.world.tick()
    state = get_game_state(game)
    assert state["tick"] == 1
    # 至少一个数值衰减被观察到(用 energy,round(99.9, 1) != 100)
    assert state["player"]["energy"] < 100 - ENERGY_DECAY_REST + 0.05
    assert state["player"]["thirst"] <= 70.0
    assert state["player"]["hunger"] <= 70.0


def test_get_screenshot_full_returns_valid_png(game):
    from src.automation.snapshot import get_screenshot_png
    png = get_screenshot_png(game, "full")
    # PNG magic number
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    # 至少几 KB
    assert len(png) > 1000


def test_get_screenshot_b64_roundtrip(game):
    from src.automation.snapshot import get_screenshot_b64
    res = get_screenshot_b64(game, "full")
    assert res["mimeType"] == "image/png"
    assert res["region"] == "full"
    # base64 合法
    decoded = base64.b64decode(res["data"])
    assert decoded[:8] == b"\x89PNG\r\n\x1a\n"


def test_get_screenshot_regions(game):
    from src.automation.snapshot import get_screenshot_png
    for region in ("full", "scene", "status", "decision", "experimenter"):
        png = get_screenshot_png(game, region)
        assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_get_screenshot_invalid_region(game):
    from src.automation.snapshot import get_screenshot_png
    with pytest.raises(ValueError, match="unknown region"):
        get_screenshot_png(game, "nope")
