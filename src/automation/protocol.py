"""M5: MCP server 与游戏主循环之间的通信协议

单条 action 的生命周期:
1. MCP server 线程构造 McpAction 并 put 到队列
2. 主循环帧首 drain 队列,逐条处理
3. 处理完填充 result / error, set done Event
4. MCP server 线程在 done Event 上 wait, 拿到结果后返回 MCP response
"""

import queue
import threading
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class McpAction:
    """单个 MCP 请求,MCP server 线程 → 游戏主循环"""
    name: str
    args: dict
    result: Any = None
    error: Optional[str] = None
    done: threading.Event = field(default_factory=threading.Event)


def make_queue() -> queue.Queue:
    """构造一个 MCP action 队列(无界,正常用法下不会积压)"""
    return queue.Queue()
