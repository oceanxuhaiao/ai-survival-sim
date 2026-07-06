"""M5: 游戏状态 + 截图采集

只从游戏主循环线程调用(由 actions 处理器在主循环内排空队列时触发)
"""

import base64
import os

import pygame

from src.config import WINDOW_WIDTH, WINDOW_HEIGHT, PANEL_WIDTH


# panel 在屏幕上的几何(M5 截图区域 + 自动化反查用)
PANEL_X = WINDOW_WIDTH - PANEL_WIDTH
STATUS_RECT = (PANEL_X, 0, PANEL_WIDTH, 200)
DECISION_RECT = (PANEL_X, 200, PANEL_WIDTH, 320)
EXPERIMENTER_RECT = (PANEL_X, 520, PANEL_WIDTH, 200)


def get_game_state(game) -> dict:
    """采集当前游戏状态为 JSON 友好 dict"""
    w = game.world
    p = w.player
    return {
        "tick": w.tick_count,
        "real_elapsed_seconds": round(w.real_elapsed_seconds, 2),
        "game_over": w.is_game_over(),
        "game_over_cause": game.game_over_cause if game.game_over else "",
        "player": {
            "pos": list(p.pos),
            "hunger": round(p.hunger, 1),
            "thirst": round(p.thirst, 1),
            "energy": round(p.energy, 1),
            "inventory_count": len(p.inventory),
            "memory_count": len(p.memory),
        },
        "time": {
            "day": w.time.day,
            "hour": w.time.hour,
            "phase": w.time.phase,
        },
        "decision_count": w.decision_count,
        "last_decision": _last_decision(w),
        "experimenter": {
            "paused": game.paused,
            "time_multiplier": game.time_multiplier,
            "selected_entity_id": game.selected_entity_id,
            "injected_instruction": game.injected_instruction or "",
            "input_mode": game.input_mode,
        },
    }


def _last_decision(world) -> dict:
    """最后一次决策的简要视图"""
    if not world.history:
        return None
    h = world.history[-1]
    return {
        "tick": h.get("tick"),
        "action": h.get("action_name"),
        "status": h.get("status"),
        "reason": h.get("reason", ""),
    }


def get_screenshot_png(game, region: str = "full") -> bytes:
    """截取 pygame 屏幕为 PNG bytes

    region:
      - 'full': 整张屏幕(场景 + 三面板)
      - 'scene': 左侧场景
      - 'status' / 'decision' / 'experimenter': 右侧单面板

    实现: pygame.image.save(BytesIO) 没有文件扩展名会默认 TGA,
    所以走 NamedTemporaryFile(suffix='.png') 让 pygame 选 PNG 编码。
    """
    import tempfile
    screen = game.screen
    if region == "full":
        rect = pygame.Rect(0, 0, screen.get_width(), screen.get_height())
    elif region == "scene":
        rect = pygame.Rect(0, 0, WINDOW_WIDTH - PANEL_WIDTH, WINDOW_HEIGHT)
    elif region == "status":
        rect = pygame.Rect(*STATUS_RECT)
    elif region == "decision":
        rect = pygame.Rect(*DECISION_RECT)
    elif region == "experimenter":
        rect = pygame.Rect(*EXPERIMENTER_RECT)
    else:
        raise ValueError(f"unknown region: {region!r}")

    snapshot = screen.subsurface(rect).copy()
    # pygame.image.save 需要文件扩展名才能选 PNG 编码器
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    tmp_path = tmp.name
    tmp.close()
    try:
        pygame.image.save(snapshot, tmp_path)
        with open(tmp_path, "rb") as f:
            return f.read()
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def get_screenshot_b64(game, region: str = "full") -> dict:
    """截屏并 base64 编码,返回 {region, mimeType, data, size_bytes}"""
    png = get_screenshot_png(game, region)
    return {
        "region": region,
        "mimeType": "image/png",
        "data": base64.b64encode(png).decode("ascii"),
        "size_bytes": len(png),
    }
