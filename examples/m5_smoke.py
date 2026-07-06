"""M5: smoke demo 脚本

不连 Claude Code,直接启动 headless 游戏 + 同步调 actions.dispatch 走通主链路。
验证 M5 接入的端到端正确性(跟 mcp_server._call_tool 用的是同一条代码路径)。

用法:
    python -m examples.m5_smoke
"""

import argparse
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import sys

from src.main import Game, parse_args
from src.automation.actions import dispatch


def send(game, name, args=None) -> dict:
    """同步调 actions.dispatch,模拟 MCP server 调 tool 的行为"""
    try:
        result = dispatch(game, name, args or {})
        return {"ok": True, "result": result}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def main():
    args = parse_args(["--headless", "--m5"])
    game = Game(args)
    print("=== M5 smoke demo ===", file=sys.stderr)
    print(f"  Game constructed, _m5_enabled={game._m5_enabled}", file=sys.stderr)
    print(f"  paused (M5 default) = {game.paused}", file=sys.stderr)

    # 1. 读状态
    s = send(game, "get_game_state")
    print(f"\n[1] get_game_state:", file=sys.stderr)
    print(f"    tick={s['result']['tick']} pos={s['result']['player']['pos']}", file=sys.stderr)

    # 2. 列按钮
    b = send(game, "list_buttons")
    print(f"\n[2] list_buttons: {b['result']['count']} buttons", file=sys.stderr)
    print(f"    names: {[x['name'] for x in b['result']['buttons']]}", file=sys.stderr)

    # 3. 注入指令
    r = send(game, "inject_instruction", {"text": "smoke test instruction"})
    print(f"\n[3] inject_instruction: {r}", file=sys.stderr)

    # 4. 切时间倍率
    r = send(game, "set_time_mult", {"n": 5})
    print(f"\n[4] set_time_mult(5): time_mult={game.time_multiplier} paused={game.paused}", file=sys.stderr)

    # 5. 推进 60 tick
    r = send(game, "tick", {"n": 60})
    print(f"\n[5] tick(60): new_tick={r['result']['new_tick']}", file=sys.stderr)

    # 6. 截图
    r = send(game, "get_screenshot", {"region": "full"})
    print(f"\n[6] get_screenshot(full): {r['result']['size_bytes']} bytes (base64 encoded)", file=sys.stderr)

    # 7. 点击 toggle_pause
    r = send(game, "click_button", {"name": "toggle_pause"})
    print(f"\n[7] click_button(toggle_pause): game.paused={game.paused}", file=sys.stderr)

    # 8. 错误路径
    r = send(game, "click_button", {"name": "no_such_button"})
    print(f"\n[8] click_button(no_such_button): ok={r['ok']} error={r.get('error')}", file=sys.stderr)

    print("\n=== smoke ok ===", file=sys.stderr)
    # 干净退出(不启动 main loop)
    import pygame
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
