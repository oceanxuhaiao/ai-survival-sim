"""parser 三级回退测试"""

from src.ai.parser import parse_response, WAIT_DICT


def test_strict_json_ok():
    text = '{"perception":"x","thought":"y","action":"wait","params":{}}'
    r = parse_response(text)
    assert r.status == "ok"
    assert r.dict["action"] == "wait"
    assert r.perception == "x"
    assert r.thought == "y"


def test_strict_json_invalid_action_falls_back():
    text = '{"perception":"x","thought":"y","action":"fly","params":{}}'
    r = parse_response(text)
    assert r.dict["action"] == "wait"
    assert r.status in ("fallback", "failed")


def test_regex_extraction_with_garbage():
    text = 'blah blah "action":"move","params":{"dir":"north"} more text'
    r = parse_response(text)
    assert r.status in ("fallback", "ok")
    assert r.dict.get("action") in ("move", "wait")
    if r.dict.get("action") == "move":
        assert r.dict["params"].get("dir") == "north"


def test_total_garbage_returns_wait():
    text = "完全无关的文字，没有任何 JSON"
    r = parse_response(text)
    assert r.dict["action"] == "wait"
    assert r.status == "failed"


def test_empty_string_returns_wait():
    r = parse_response("")
    assert r.dict == WAIT_DICT
    assert r.dict["action"] == "wait"
    assert r.status == "failed"
