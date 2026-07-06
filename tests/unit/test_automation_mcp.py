"""M5: MCP server 端到端测试

测试范围:
1. McpServerThread 启动/停止生命周期
2. build_server 接收 game, 同步 dispatch tool call
3. tool schema 注册正确(12 个)
"""

import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import argparse

import pygame
import pytest

from src.main import Game


@pytest.fixture
def game(dummy_pygame):
    args = argparse.Namespace(
        hunger=None, thirst=None, energy=None,
        pos=None, real_ai=False, model=None,
        headless=True, m5=True,  # M5 模式
    )
    g = Game(args)
    yield g
    pygame.quit()


def test_mcp_server_thread_start_stop(game):
    """McpServerThread 启动和停止(不连真 stdio)"""
    from src.automation.mcp_server import McpServerThread

    srv = McpServerThread(game)
    srv.start()
    assert srv._thread is not None
    assert srv._thread.is_alive()
    srv.stop(timeout=2.0)
    # 停止后线程已 join
    assert srv._thread is None


def test_build_server_takes_game(game):
    """build_server 接受 game 参数(同步 dispatch)"""
    from src.automation.mcp_server import build_server

    app = build_server(game)
    assert app is not None
    assert app.name == "ai-survival-sim-automation"


def test_tool_schemas_count():
    """_TOOL_SCHEMAS 包含 12 个 Tool 定义"""
    from src.automation.mcp_server import _TOOL_SCHEMAS
    assert len(_TOOL_SCHEMAS) == 12
    names = {t.name for t in _TOOL_SCHEMAS}
    expected = {
        "get_game_state", "get_screenshot", "list_buttons",
        "click_button", "click_pixel", "press_key", "type_text",
        "set_time_mult", "inject_instruction",
        "save_game", "load_game", "tick",
    }
    assert names == expected


def test_drain_mcp_queue_is_noop(game):
    """_drain_mcp_queue 当前是 no-op(预留 hook)"""
    # 调一次不能崩
    game._drain_mcp_queue()
    # 队列为空, 无副作用
    assert game._mcp_queue.empty()
