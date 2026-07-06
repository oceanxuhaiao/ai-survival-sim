"""theme.py 单元测试（仅结构/缓存；render 在 dummy 驱动下会 crash,跳过）"""

import sys
from unittest.mock import patch

import pytest


def test_get_font_returns_object(dummy_pygame):
    from src.render.theme import get_font
    f = get_font(16)
    assert f is not None


def test_get_font_caches_same_size(dummy_pygame):
    from src.render.theme import get_font
    f1 = get_font(16)
    f2 = get_font(16)
    assert f1 is f2


def test_get_font_different_sizes(dummy_pygame):
    from src.render.theme import get_font
    f_small = get_font(12)
    f_large = get_font(24)
    assert f_small is not f_large


@pytest.mark.skipif(sys.platform != "win32", reason="pygame Win 注册表 bug 仅影响 Windows")
def test_get_font_uses_windows_ttf_path_directly(dummy_pygame):
    """pygame 2.6.1 + Win + Py3.13 在 SysFont / get_fonts 上有 ntpath.splitext TypeError 回归。
    get_font 必须直接走 Font(ttf 路径) 而不依赖 SysFont,这样才能避开 bug 并加载 CJK。
    """
    from unittest.mock import MagicMock
    from src.render import theme
    from src.render.theme import get_font

    theme._font_cache.clear()
    captured = []

    def fake_font_class(*args, **kwargs):
        captured.append((args, kwargs))
        return MagicMock()

    with patch("pygame.font.Font", side_effect=fake_font_class):
        theme._font_cache.clear()
        get_font(18)

    # 至少有一次 Font 调用带了 .ttf 或 .ttc 文件路径
    paths = [a[0][0] for a in captured if a[0] and isinstance(a[0][0], str)]
    cjk_paths = [p for p in paths if isinstance(p, str) and p.lower().endswith((".ttf", ".ttc"))]
    assert cjk_paths, f"expect TTF path used, got calls: {captured!r}"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 字体路径表仅 Win 有效")
def test_windows_ttf_paths_includes_cjk(dummy_pygame):
    """theme 必须暴露至少一个 Windows 上的 CJK TTF 路径 (msyh.ttc / simhei.ttf / NotoSansSC-VF.ttf)"""
    from src.render import theme
    paths = theme._FONT_TTF_PATHS
    cjk_keywords = ("msyh", "simhei", "simsun", "notosanssc", "pingfang", "stheiti", "notosanscjk")
    assert any(any(k in p.lower() for k in cjk_keywords) for p in paths), \
        f"need at least one CJK TTF path, got: {paths}"
