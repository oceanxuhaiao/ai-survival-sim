"""prompt.py 单元测试"""

import pytest


def test_system_prompt_mentions_survival_goal():
    from src.ai.prompt import SYSTEM_PROMPT
    assert "活下" in SYSTEM_PROMPT or "生存" in SYSTEM_PROMPT


def test_system_prompt_mentions_thirst_priority():
    """thirst 应被强调为最高优先级（因为衰减最快 0.4/tick）"""
    from src.ai.prompt import SYSTEM_PROMPT
    assert "thirst" in SYSTEM_PROMPT
    # 应有"优先级"或类似关键词
    assert "优先" in SYSTEM_PROMPT or "立即" in SYSTEM_PROMPT


def test_system_prompt_lists_thresholds():
    """应有明确的数值阈值（thirst/hunger/energy 各有一个）"""
    from src.ai.prompt import SYSTEM_PROMPT
    # 至少出现两个具体阈值（"<" + 数字）
    import re
    thresholds = re.findall(r"<\s*\d+", SYSTEM_PROMPT)
    assert len(thresholds) >= 3, f"expected >=3 thresholds, got {thresholds}"


def test_system_prompt_documents_all_actions():
    """每个动作名应在 prompt 里出现"""
    from src.ai.prompt import SYSTEM_PROMPT
    for action in ("move", "consume", "sleep", "wait", "remember_location", "explore_mode"):
        assert action in SYSTEM_PROMPT, f"missing action: {action}"


def test_build_user_prompt_contains_state():
    from src.ai.prompt import build_user_prompt
    snap = _make_snap(hunger=50, thirst=40, energy=80)
    out = build_user_prompt(snap)
    assert "状态" in out
    assert "hunger:50" in out
    assert "thirst:40" in out
    assert "energy:80" in out


def test_build_user_prompt_includes_injected():
    from src.ai.prompt import build_user_prompt
    snap = _make_snap()
    out = build_user_prompt(snap, injected="先去找水")
    assert "先去找水" in out


def test_build_user_prompt_handles_empty_memory():
    from src.ai.prompt import build_user_prompt
    snap = _make_snap(memory=[])
    out = build_user_prompt(snap)
    assert "记忆" in out  # 应展示（无）


# ---------------------------------------------------------------------- #
# M5 lifecycle: adapter overlay (跨生命策略 + 资源记忆)
# ---------------------------------------------------------------------- #

def test_build_user_prompt_without_overlay_works():
    """向后兼容: 不传 overlay 也能正常输出"""
    from src.ai.prompt import build_user_prompt
    snap = _make_snap()
    out = build_user_prompt(snap)
    # 不应有"前世"或"本局策略"等生命周期相关字段
    assert "本局策略" not in out


def test_build_user_prompt_includes_adapted_thresholds():
    """传入 adapted_thresholds 时, 应在 user prompt 里追加本局策略段落"""
    from src.ai.prompt import build_user_prompt
    snap = _make_snap()
    overlay = {"thirst": 80, "hunger": 65, "energy": 55}
    out = build_user_prompt(snap, adapted_thresholds=overlay)
    assert "本局策略" in out or "策略" in out
    # 应包含具体阈值
    assert "80" in out and "65" in out and "55" in out


def test_build_user_prompt_includes_known_resources():
    """传入 known_resources 时, 应在 user prompt 里告知 AI 前世见过的资源"""
    from src.ai.prompt import build_user_prompt
    snap = _make_snap()
    known = {"water": [(10, 15), (28, 28)], "food_tree": [(8, 6)]}
    out = build_user_prompt(snap, known_resources=known)
    # 资源类型和位置都应出现
    assert "water" in out
    assert "food_tree" in out
    assert "(10,15)" in out or "(28,28)" in out or "(8,6)" in out


def test_build_user_prompt_known_resources_section_is_optional():
    """缺省时不应出现'本局已知资源'或'前世'字样, 避免污染基础 prompt"""
    from src.ai.prompt import build_user_prompt
    snap = _make_snap()
    out = build_user_prompt(snap)
    assert "前世" not in out
    assert "已知资源" not in out


def _make_snap(hunger=70, thirst=70, energy=100, memory=None):
    """构造一个最小可用的 WorldSnapshot mock"""
    from types import SimpleNamespace
    p = SimpleNamespace(
        hunger=hunger, thirst=thirst, energy=energy,
        pos=(10, 15), current_action=None, action_ticks_left=0,
    )
    snap = SimpleNamespace(
        player=p,
        time={"total_minutes": 100, "day": 1, "hour": 10, "phase": "morning"},
        entities=[],
        memory=memory if memory is not None else [],
        vision_radius=6,
    )
    return snap
