"""M5: stdio MCP server

职责:
- 注册 12 个 tool
- 直接同步调用 actions.dispatch() 处理 tool call
- 把结果转成 MCP response 返回

进程模型: 跑在 daemon 线程, 主循环在主线程。
设计: actions 处理器都是轻量短操作(读状态、按钮点击、tick 等),
在 MCP 线程同步调用不会有显著线程安全问题(Python GIL + 简单属性读写)。
这是为了避免 queue 跨线程的 asyncio 调度开销。
如未来 actions 变重(>50ms), 可改回 queue 模式。
"""

import asyncio
import threading
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    ImageContent,
    TextContent,
    Tool,
)


SERVER_NAME = "ai-survival-sim-automation"
SERVER_VERSION = "0.1.0"


# === tool schema 定义(给 Claude Code 看) ===

_TOOL_SCHEMAS: list[Tool] = [
    Tool(
        name="get_game_state",
        description=(
            "读取当前游戏状态: tick / 玩家属性 / 时间 / 实验员面板 / 最后一次决策。"
            "白盒读,不渲染。结构化 JSON。"
        ),
        inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    Tool(
        name="get_screenshot",
        description=(
            "截取当前 pygame 屏幕为 PNG(base64)。region: "
            "full=整屏(含场景+三面板), scene=左侧地图, status/decision/experimenter=右单面板。"
            "Claude Code 可直接看图。"
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "region": {
                    "type": "string",
                    "enum": ["full", "scene", "status", "decision", "experimenter"],
                    "default": "full",
                }
            },
            "additionalProperties": False,
        },
    ),
    Tool(
        name="list_buttons",
        description=(
            "列出实验员面板当前所有可点击按钮(名称 + 标签 + rect + 中心坐标)。"
            "用 click_button(name) 触发;坐标可作 click_pixel 兜底用。"
        ),
        inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    Tool(
        name="click_button",
        description="按名字点击实验员面板的按钮(如 toggle_pause, move_N, time_mult_5)。",
        inputSchema={
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
            "additionalProperties": False,
        },
    ),
    Tool(
        name="click_pixel",
        description="按屏幕像素坐标点击(兜底,用于点非按钮区域)。",
        inputSchema={
            "type": "object",
            "properties": {
                "x": {"type": "integer", "minimum": 0},
                "y": {"type": "integer", "minimum": 0},
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    ),
    Tool(
        name="press_key",
        description=(
            "模拟键盘按键。支持: Tab / Enter / Escape / Backspace / i / n / e / s / w。"
            "n/e/s/w 移动选中实体(需先用 Tab 选中), i 进入指令注入模式。"
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "key": {
                    "type": "string",
                    "enum": ["Tab", "Enter", "Escape", "Backspace", "i", "n", "e", "s", "w"],
                }
            },
            "required": ["key"],
            "additionalProperties": False,
        },
    ),
    Tool(
        name="type_text",
        description=(
            "输入文本(append 到 input_buffer)。需先 press_key('i') 进入输入模式,"
            "输入完后 press_key('Enter') 提交。"
        ),
        inputSchema={
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
            "additionalProperties": False,
        },
    ),
    Tool(
        name="set_time_mult",
        description="设置时间倍率(1/2/4/5/8);同时取消暂停。",
        inputSchema={
            "type": "object",
            "properties": {"n": {"type": "integer", "enum": [1, 2, 4, 5, 8]}},
            "required": ["n"],
            "additionalProperties": False,
        },
    ),
    Tool(
        name="inject_instruction",
        description=(
            "注入 AI 指令(下次 AI tick 时由 in-game AI 看到)。"
            "不影响 MCP server;只影响 gemma2:2b 内脑。"
        ),
        inputSchema={
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
            "additionalProperties": False,
        },
    ),
    Tool(
        name="save_game",
        description="保存当前世界到 ./saves/latest.json。",
        inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    Tool(
        name="load_game",
        description="从 ./saves/latest.json 加载世界。无存档则报错。",
        inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    Tool(
        name="tick",
        description=(
            "确定性推进 n 个 tick(主循环外手动调,适合自动化测试 / 步进)。"
            "每 tick 包含一次 _ai_tick + world.tick。"
        ),
        inputSchema={
            "type": "object",
            "properties": {"n": {"type": "integer", "minimum": 1, "default": 1}},
            "additionalProperties": False,
        },
    ),
]


# === MCP server ===

def build_server(game) -> Server:
    """构造 MCP Server 实例(传入 game 用于同步 dispatch)"""
    app = Server(SERVER_NAME, SERVER_VERSION)

    @app.list_tools()
    async def _list_tools() -> list[Tool]:
        return _TOOL_SCHEMAS

    @app.call_tool()
    async def _call_tool(name: str, arguments: dict[str, Any]) -> list:
        # 同步调 actions.dispatch, 不用 queue + Event
        from src.automation.actions import dispatch
        import json
        try:
            result = dispatch(game, name, arguments or {})
        except Exception as e:
            return [TextContent(
                type="text",
                text=json.dumps(
                    {"ok": False, "error": f"{type(e).__name__}: {e}"},
                    ensure_ascii=False,
                ),
            )]
        # 截图工具: 返回 image content
        if name == "get_screenshot" and isinstance(result, dict) and "data" in result:
            return [ImageContent(
                type="image",
                mimeType=result.get("mimeType", "image/png"),
                data=result["data"],
            )]
        # 其余: 文本 JSON
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]

    return app


class McpServerThread:
    """管理 MCP server 的生命周期(线程 + 启停)

    用法:
        server = McpServerThread(game)
        server.start()
        ...
        server.stop()
    """

    def __init__(self, game):
        self._game = game
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stopping = threading.Event()

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._serve, name="m5-mcp-server", daemon=True
        )
        self._thread.start()

    def _serve(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            app = build_server(self._game)
            init_opts = app.create_initialization_options()

            async def _run():
                async with stdio_server() as (read_stream, write_stream):
                    await app.run(read_stream, write_stream, init_opts)

            self._loop.run_until_complete(_run())
        except Exception:
            # stdio 关掉时(父进程断连)正常抛异常; daemon 线程结束即可
            if not self._stopping.is_set():
                import traceback
                traceback.print_exc()
        finally:
            try:
                self._loop.close()
            except Exception:
                pass

    def stop(self, timeout: float = 2.0) -> None:
        self._stopping.set()
        if self._loop is not None and not self._loop.is_closed():
            # 取消所有 task
            try:
                for task in asyncio.all_tasks(self._loop):
                    task.cancel()
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        self._thread = None
        self._loop = None
