"""颜色、字体、日夜色温"""

# 基础颜色
COL_GRASS = (58, 95, 58)
COL_WATER = (58, 127, 191)
COL_TREE = (40, 80, 40)
COL_CAVE = (60, 60, 70)
COL_FOOD_TREE = (220, 140, 50)
COL_BUSH = (130, 180, 90)
COL_PLAYER = (60, 130, 220)
COL_REST_SPOT_CAVE = (90, 90, 100)
COL_REST_SPOT_TREE = (60, 100, 60)

# UI 颜色
COL_BG = (20, 22, 28)
COL_PANEL_BG = (32, 36, 44)
COL_TEXT = (220, 220, 230)
COL_TEXT_DIM = (160, 160, 170)
COL_BAR_GOOD = (90, 200, 110)
COL_BAR_MID = (230, 200, 80)
COL_BAR_BAD = (220, 80, 80)
COL_OK = (90, 200, 110)
COL_WARN = (230, 170, 60)
COL_FAIL = (220, 80, 80)
COL_HIGHLIGHT = (255, 255, 100, 60)

# 日夜色温叠加层 (RGBA)
PHASE_TINTS = {
    "dawn":       (255, 170, 100, 50),
    "morning":    (255, 255, 255, 0),
    "afternoon":  (255, 245, 200, 20),
    "evening":    (255, 120, 80, 60),
    "night":      (10, 10, 60, 130),
}

_font_cache = {}


def get_font(size: int):
    """带缓存的 pygame 字体获取

    注:pygame 2.6.1 + Windows + Python 3.13 在 SysFont("Consolas,monospace", ...)
    的多字体名上会触发 ntpath.splitext 的 TypeError 回归,所以这里先用单名,
    失败则回退到默认字体 (Font(None, ...))。
    """
    import pygame
    if size in _font_cache:
        return _font_cache[size]
    try:
        font = pygame.font.SysFont("Consolas", size)
        # 确保字体能正常渲染 (避免空字体对象)
        if font is None:
            raise RuntimeError("SysFont returned None")
        _font_cache[size] = font
        return font
    except Exception:
        try:
            font = pygame.font.SysFont("monospace", size)
            if font is None:
                raise RuntimeError("SysFont returned None")
            _font_cache[size] = font
            return font
        except Exception:
            font = pygame.font.Font(None, size)
            _font_cache[size] = font
            return font
