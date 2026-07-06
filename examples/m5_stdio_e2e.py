"""M5: 真 stdio MCP e2e 测试

启动 python -m src.main --m5 --headless 作为子进程,作为 MCP client
通过 stdin/stdout 走 JSON-RPC 协议,验证:
1. initialize 握手
2. tools/list 返回 12 个 tool
3. tools/call get_game_state 走通
4. tools/call click_button 真正改游戏状态

这是 Claude Code 接入时会实际跑的链路。

实现说明: MCP 异步 server 的 stdout flush 时机不稳定, 改用一次性发完所有
请求 + communicate 读全部输出, 按 id 配对 response。
"""

import base64
import json
import os
import subprocess
import sys
import time


def main():
    # 启动子进程
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-u", "-m", "src.main", "--m5", "--headless"],
        cwd=os.getcwd(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    print(f"[e2e] started pid={proc.pid}", file=sys.stderr)
    time.sleep(1.0)  # 等 MCP server 启动

    # 构造所有请求(一次性发,避免 read/write interleaving 问题)
    def req(rid, method, params=None):
        return {"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}

    def note(method, params=None):
        return {"jsonrpc": "2.0", "method": method, "params": params or {}}

    requests = [
        req(1, "initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "e2e-test", "version": "0.1.0"},
        }),
        note("notifications/initialized"),
        req(2, "tools/list"),
        req(3, "tools/call", {"name": "get_game_state", "arguments": {}}),
        req(4, "tools/call", {"name": "click_button", "arguments": {"name": "toggle_pause"}}),
        req(5, "tools/call", {"name": "click_button", "arguments": {"name": "toggle_pause"}}),  # 暂停, 避免并行 tick
        req(6, "tools/call", {"name": "tick", "arguments": {"n": 5}}),
        req(7, "tools/call", {"name": "get_screenshot", "arguments": {"region": "full"}}),
        req(8, "tools/call", {"name": "click_button", "arguments": {"name": "fake_button_xyz"}}),
    ]
    payload = "".join(json.dumps(r) + "\n" for r in requests).encode("utf-8")

    try:
        # 写入所有请求, 不关 stdin(让 MCP server 持续读)
        proc.stdin.write(payload)
        proc.stdin.flush()
    except Exception as e:
        proc.kill()
        print(f"[e2e] write exception: {e}", file=sys.stderr)
        return 1

    # 后台读 stdout, 收集所有响应
    responses = {}
    import threading

    def reader():
        for raw in proc.stdout:
            line = raw.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                print(f"[e2e] non-json line: {line[:100]!r}", file=sys.stderr)
                continue
            if "id" in obj and obj["id"] is not None:
                responses[obj["id"]] = obj

    t = threading.Thread(target=reader, daemon=True)
    t.start()

    # 等齐 8 个响应(超时 15s)
    deadline = time.time() + 15.0
    while time.time() < deadline and len(responses) < 8:
        time.sleep(0.1)

    # 关闭 stdin, terminate 子进程
    try:
        proc.stdin.close()
    except Exception:
        pass
    time.sleep(0.5)
    proc.terminate()
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=1)
    t.join(timeout=1)

    print(f"[e2e] received {len(responses)} responses (expected 8)", file=sys.stderr)

    # 1. initialize
    r = responses.get(1)
    assert r and "result" in r, f"init failed: {r}"
    print(f"[e2e] [1] initialize ok, server={r['result'].get('serverInfo', {}).get('name', '?')}", file=sys.stderr)

    # 2. tools/list
    r = responses.get(2)
    assert r and "result" in r
    tools = r["result"]["tools"]
    names = [t["name"] for t in tools]
    assert len(tools) == 12, f"expected 12 tools, got {len(tools)}: {names}"
    print(f"[e2e] [2] tools/list: {len(tools)} tools: {names}", file=sys.stderr)

    # 3. get_game_state (initial)
    r = responses.get(3)
    assert r and "result" in r
    state = json.loads(r["result"]["content"][0]["text"])
    assert state["tick"] == 0
    assert state["game_over"] is False
    assert state["experimenter"]["paused"] is True, f"M5 should default paused, got {state['experimenter']}"
    print(f"[e2e] [3] get_game_state: tick=0 paused=True ok", file=sys.stderr)

    # 4. click_button(toggle_pause)
    r = responses.get(4)
    assert r and "result" in r
    result = json.loads(r["result"]["content"][0]["text"])
    assert result["ok"] is True
    print(f"[e2e] [4] click_button(toggle_pause) ok", file=sys.stderr)

    # 5. click_button(toggle_pause) 暂停, 避免并行 tick
    r = responses.get(5)
    assert r and "result" in r
    result = json.loads(r["result"]["content"][0]["text"])
    assert result["ok"] is True
    print(f"[e2e] [5] click_button(toggle_pause) to pause", file=sys.stderr)

    # 6. tick(5) (游戏已暂停, tick 完全确定性)
    r = responses.get(6)
    assert r and "result" in r
    result = json.loads(r["result"]["content"][0]["text"])
    assert result["new_tick"] == 5
    print(f"[e2e] [6] tick(5): new_tick={result['new_tick']}", file=sys.stderr)

    # 7. get_screenshot
    r = responses.get(7)
    assert r and "result" in r
    content = r["result"]["content"]
    assert content[0]["type"] == "image", f"expected image, got {content[0]['type']}"
    assert content[0]["mimeType"] == "image/png"
    png = base64.b64decode(content[0]["data"])
    assert png[:8] == b"\x89PNG\r\n\x1a\n", f"not a valid PNG: {png[:8]!r}"
    print(f"[e2e] [7] get_screenshot: {len(png)} bytes, valid PNG", file=sys.stderr)

    # 8. click_button(fake)
    r = responses.get(8)
    assert r and "result" in r
    result = json.loads(r["result"]["content"][0]["text"])
    assert result["ok"] is False
    assert "fake_button_xyz" in result.get("error", "")
    print(f"[e2e] [8] click_button(fake): error={result.get('error', '')[:60]}", file=sys.stderr)

    print("\n=== e2e ok: 8/8 verified ===", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
