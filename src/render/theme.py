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

# TTF 文件路径表: 直接加载可避开 pygame 2.6.1 + Win + Py3.13 的注册表 bug
# (SysFont/get_fonts 在 Windows 上调 ntpath.splitext 时 int 会炸)
_FONT_TTF_PATHS = (
    # Windows (优先 msyh; simhei/simsun 兜底;Noto Sans SC 也装了)
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\NotoSansSC-VF.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    # Linux / 跨平台
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/wqy-microhei/wqy-microhei.ttc",
)

# 字体回退链: 中文字体优先,确保中文面板正常显示 (SysFont 在 Win 上已废,仅作他平台兜底)
_FONT_FALLBACK = (
    # Windows
    "microsoftyaheiui",
    "microsoftyahei",
    "simhei",
    "simsun",
    # macOS
    "pingfangsc",
    "stheiti",
    # Linux / 跨平台
    "notosanscjksc",
    "wenquanyimicrohei",
    "msgothic",  # 日文 Gothic,含 CJK
    # 英文 fallback
    "consolas",
    "monospace",
)


def get_font(size: int):
    """带缓存的 pygame 字体获取

    优先级:
      1) 直接加载 _FONT_TTF_PATHS 列出的 TTF/TTC (freetype,不依赖 OS 注册表)
      2) SysFont 按 _FONT_FALLBACK 逐个尝试 (Linux/Mac 正常)
      3) pygame.font.Font(None) 默认 Latin 字体 (无 CJK,保底)
    """
    import pygame
    if size in _font_cache:
        return _font_cache[size]

    # 1) TTF 直加载
    for path in _FONT_TTF_PATHS:
        try:
            font = pygame.font.Font(path, size)
            if font is not None:
                _font_cache[size] = font
                return font
        except Exception:
            continue

    # 2) SysFont 兜底 (Win 上一般会 TypeError,但 try/except 吞掉)
    for name in _FONT_FALLBACK:
        try:
            font = pygame.font.SysFont(name, size)
            if font is None:
                raise RuntimeError("SysFont returned None")
            _font_cache[size] = font
            return font
        except Exception:
            continue

    # 3) 终极兜底
    font = pygame.font.Font(None, size)
    _font_cache[size] = font
    return font

