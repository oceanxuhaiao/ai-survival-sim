"""M5: 12 个 MCP tool 的纯函数实现

每个函数签名 act_<tool_name>(game, args: dict) -> dict
只在游戏主循环线程调用(由 main loop 排空 MCP 队列时触发)
抛出的异常会被 mcp_server 捕获并转为 error response
"""

import os

import pygame

from src.config import SAVE_DIR
from src.automation.snapshot import (
    get_game_state,
    get_screenshot_b64,
)


# === 读 ===

def act_get_game_state(game, args) -> dict:
    return get_game_state(game)


def act_get_screenshot(game, args) -> dict:
    region = args.get("region", "full")
    return get_screenshot_b64(game, region)


def act_list_buttons(game, args) -> dict:
    panel = game.experimenter_panel
    buttons = []
    for rect, label, name in panel.buttons:
        buttons.append({
            "name": name,
            "label": label,
            "rect": [rect.x, rect.y, rect.width, rect.height],
            "center": [rect.x + rect.width // 2, rect.y + rect.height // 2],
        })
    return {"buttons": buttons, "count": len(buttons)}


# === 写(操作) ===

# pygame key code 字符串映射
_KEY_MAP = {
    "Tab": pygame.K_TAB,
    "Enter": pygame.K_RETURN,
    "Escape": pygame.K_ESCAPE,
    "Backspace": pygame.K_BACKSPACE,
    "i": pygame.K_i,
    "n": pygame.K_n,
    "e": pygame.K_e,
    "s": pygame.K_s,
    "w": pygame.K_w,
}

_VALID_TIME_MULTS = {1, 2, 4, 5, 8}


def act_click_button(game, args) -> dict:
    name = args.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("'name' (str) is required")
    panel = game.experimenter_panel
    target = None
    for rect, _label, n in panel.buttons:
        if n == name:
            target = rect
            break
    if target is None:
        available = [n for _r, _l, n in panel.buttons]
        raise ValueError(f"button {name!r} not found; available: {available}")
    # 复用 main.py 的 _handle_click(处理 game over 锁定 + 副作用)
    game._handle_click(target.center)
    return {"ok": True, "name": name, "center": list(target.center)}


def act_click_pixel(game, args) -> dict:
    x = int(args["x"])
    y = int(args["y"])
    if x < 0 or y < 0:
        raise ValueError("x, y must be non-negative")
    if x >= game.screen.get_width() or y >= game.screen.get_height():
        raise ValueError("x, y out of screen bounds")
    game._handle_click((x, y))
    return {"ok": True, "x": x, "y": y}


def act_press_key(game, args) -> dict:
    key = args.get("key")
    if key not in _KEY_MAP:
        raise ValueError(f"unsupported key: {key!r}; supported: {sorted(_KEY_MAP)}")
    event = pygame.event.Event(pygame.KEYDOWN, {"key": _KEY_MAP[key]})
    game._handle_key(event)
    return {"ok": True, "key": key}


def act_type_text(game, args) -> dict:
    text = args.get("text", "")
    if not isinstance(text, str):
        raise ValueError("'text' must be a string")
    if not game.input_mode:
        raise ValueError("not in input mode; call press_key('i') first")
    # 直接追加到 input_buffer(等价于 TEXTINPUT 事件在 input_mode 下的行为)
    game.input_buffer += text
    return {"ok": True, "text": text, "buffer_len": len(game.input_buffer)}


def act_set_time_mult(game, args) -> dict:
    n = int(args["n"])
    if n not in _VALID_TIME_MULTS:
        raise ValueError(f"unsupported time multiplier: {n}; valid: {sorted(_VALID_TIME_MULTS)}")
    game.time_multiplier = n
    game.paused = False
    return {"ok": True, "time_multiplier": n, "paused": False}


def act_inject_instruction(game, args) -> dict:
    text = args.get("text", "")
    if not isinstance(text, str):
        raise ValueError("'text' must be a string")
    game.injected_instruction = text
    return {"ok": True, "injected_instruction": text}


def act_save_game(game, args) -> dict:
    from src.persistence import save_world
    os.makedirs(SAVE_DIR, exist_ok=True)
    path = os.path.join(SAVE_DIR, "latest.json")
    save_world(game.world, path)
    return {"ok": True, "path": path}


def act_load_game(game, args) -> dict:
    from src.persistence import load_world
    path = os.path.join(SAVE_DIR, "latest.json")
    if not os.path.exists(path):
        raise FileNotFoundError(f"no save at {path}")
    game.world = load_world(path)
    # 取消 in-flight AI 状态(沿用 main.py _load_game 的清理逻辑)
    if hasattr(game.ai, "_in_flight"):
        game.ai._in_flight = False
    if hasattr(game.ai, "_result"):
        game.ai._result = None
    game._entity_ids = [e.entity_id for e in game.world.entities]
    if game.game_over and not game.world.is_game_over():
        game.game_over = False
        game.game_over_cause = ""
    return {"ok": True, "path": path, "tick": game.world.tick_count}


def act_tick(game, args) -> dict:
    n = int(args.get("n", 1))
    if n < 1:
        raise ValueError("n must be >= 1")
    for _ in range(n):
        if game.game_over:
            break
        game._ai_tick()
        game.world.tick()
        game.world.real_elapsed_seconds += 1 / 60
    return {"ok": True, "advanced": n, "new_tick": game.world.tick_count,
            "game_over": game.world.is_game_over()}


# === tool 名 → handler 的注册表 ===
TOOL_REGISTRY = {
    "get_game_state": act_get_game_state,
    "get_screenshot": act_get_screenshot,
    "list_buttons": act_list_buttons,
    "click_button": act_click_button,
    "click_pixel": act_click_pixel,
    "press_key": act_press_key,
    "type_text": act_type_text,
    "set_time_mult": act_set_time_mult,
    "inject_instruction": act_inject_instruction,
    "save_game": act_save_game,
    "load_game": act_load_game,
    "tick": act_tick,
}


def dispatch(game, name: str, args: dict) -> dict:
    """单条 MCP action 的派发入口(主循环线程调用).

    每次 MCP tool call 前都跑一次 lifecycle 钩子, 这样 M5 模式(游戏主循环
    因 paused=True 不会主动 pump)也能:
    - 检测新死亡 (_update_game_over): 落档 Life, 设 _revive_at_ms
    - 检测自动复活 (_check_auto_revive): 计数到点自动重启世界

    注意: 读类工具 (get_game_state / get_screenshot) 也调, 让 screenshot 能
    拍到刚复活后的画面.
    """
    # lifecycle 钩子 — 即使失败也不阻塞主工具调用
    try:
        game._update_game_over()
        game._check_auto_revive()
    except Exception:
        import traceback
        traceback.print_exc()
    handler = TOOL_REGISTRY.get(name)
    if handler is None:
        raise ValueError(f"unknown tool: {name!r}")
    return handler(game, args or {})
