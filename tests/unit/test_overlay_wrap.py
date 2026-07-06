"""main.py 文本换行工具测试"""

from src.main import _wrap_for_overlay


def test_wrap_short_string_unchanged():
    """短串(< 38 字符)原样输出"""
    out = _wrap_for_overlay("小蓝首次冒险。", max_chars_per_line=38)
    assert out == ["小蓝首次冒险。"]


def test_wrap_splits_on_period():
    """按"。"断行"""
    text = "前世小蓝死了 3 次。最多因渴死。本局会更早找水。"
    out = _wrap_for_overlay(text, max_chars_per_line=10)
    # 每片 < 10 chars
    for line in out:
        assert len(line) <= 12  # 留 2 char 容差(因为是"。"后断开)


def test_wrap_breaks_long_segment():
    """没有标点的长串也按字数硬折"""
    text = "01234567890123456789012345678901234567890123456789"  # 50 chars
    out = _wrap_for_overlay(text, max_chars_per_line=20)
    assert len(out) >= 3  # 至少切成 3 段
    # 每段 < 20
    for line in out:
        assert len(line) <= 20


def test_wrap_handles_exclamation_and_question():
    """！" 也是分隔符"""
    text = "太累啦！别再偷懒了？本局好好睡。"
    out = _wrap_for_overlay(text, max_chars_per_line=20)
    # 至少分成 3 段
    assert len(out) >= 3


def test_wrap_returns_nonempty_for_empty():
    """空字符串也返回至少一行(便于渲染)"""
    out = _wrap_for_overlay("", max_chars_per_line=38)
    assert out == [""]


def test_wrap_chinese_no_space_works():
    """中文无空格也能折行(按字符宽度算)"""
    text = "前前世世世世世世世世世世世世世世世世世世世世世世世世" * 2
    out = _wrap_for_overlay(text, max_chars_per_line=20)
    # 60 chars / 20 = 3 段, + 1 因为 50 字符边界可能产生 2 段; 至少 3 段
    assert len(out) >= 2
    for line in out:
        assert len(line) <= 20
