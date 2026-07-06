"""AI 输出 JSON 三级回退解析"""

import json
import re
from dataclasses import dataclass


ACTION_SCHEMA = {
    "move":               {"required": ["dir"],    "dir_enum": ["north", "south", "east", "west"]},
    "pickup":             {"required": ["item_id"]},
    "consume":            {"required": ["type"],   "type_enum": ["food", "water"]},
    "sleep":              {"required": []},
    "wait":               {"required": []},
    "remember_location":  {"required": ["name", "type"]},
    "explore_mode":       {"required": []},
}

WAIT_DICT = {"action": "wait", "params": {}}


@dataclass
class ParseResult:
    status: str
    dict: dict
    perception: str
    thought: str


def _validate(d) -> bool:
    """校验 dict 是否符合 ACTION_SCHEMA"""
    if not isinstance(d, dict):
        return False
    action = d.get("action")
    if action not in ACTION_SCHEMA:
        return False
    schema = ACTION_SCHEMA[action]
    params = d.get("params", {}) or {}
    if not isinstance(params, dict):
        return False
    for f in schema["required"]:
        if f not in params:
            return False
    if "dir_enum" in schema and params.get("dir") not in schema["dir_enum"]:
        return False
    if "type_enum" in schema and params.get("type") not in schema["type_enum"]:
        return False
    return True


def _regex_extract(text: str):
    """从乱码中尽力抽取 action + params"""
    action_m = re.search(r'"action"\s*:\s*"([a-z_]+)"', text)
    if not action_m:
        return None
    action = action_m.group(1)
    params_m = re.search(r'"params"\s*:\s*(\{[^{}]*\})', text)
    if params_m:
        try:
            params = json.loads(params_m.group(1))
        except json.JSONDecodeError:
            params = {}
    else:
        params = {}
    return {"action": action, "params": params, "perception": "", "thought": ""}


def parse_response(text: str) -> ParseResult:
    """三级回退:严格 JSON -> 正则抽取 -> 失败(wait)"""
    text = (text or "").strip()

    # Level 1: 严格 JSON
    try:
        d = json.loads(text)
        if _validate(d):
            return ParseResult(
                status="ok",
                dict=d,
                perception=d.get("perception", ""),
                thought=d.get("thought", ""),
            )
    except json.JSONDecodeError:
        pass

    # Level 2: 正则抽取
    extracted = _regex_extract(text)
    if extracted and _validate(extracted):
        return ParseResult(
            status="fallback",
            dict=extracted,
            perception="",
            thought="",
        )

    # Level 3: 失败
    return ParseResult(status="failed", dict=WAIT_DICT, perception="", thought="")
