"""M5: Claude Code 自动化接入包

包内模块:
- protocol: MCP server ↔ 游戏主循环通信协议
- snapshot: 游戏状态/截图采集
- actions: 12 个 MCP tool 的纯函数实现
- mcp_server: stdio MCP server 入口

设计要点:
- 所有 MCP 请求通过 queue.Queue 投递到主循环线程,主循环排空后处理
- 主循环是唯一能安全修改游戏状态的线程
- MCP server 跑在 daemon 线程,stdio 走 mcp Python SDK
- 不修改 src/ai/* 和 src/ollama_client.py
"""
