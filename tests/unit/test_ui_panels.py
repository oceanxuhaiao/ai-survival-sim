"""ui_panels.py 单元测试 (不调用 render,只校验布局/缓存)"""

import sys
import os
from unittest.mock import MagicMock

# dummy 驱动避免真 SDL 初始化;conftest 里 fixture 已会设置;此处兜底
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest


@pytest.fixture
def experimenter_panel(dummy_pygame):
    """构造一个实验员面板(用最小的 surface 类型)"""
    surface = MagicMock()
    from src.render.ui_panels import ExperimenterPanel
    # 与 main.py 保持一致: PANEL_WIDTH 480 (默认), panel height 200
    panel = ExperimenterPanel(surface, x=0, y=520, width=240, height=200)
    return panel


def test_experimenter_info_area_is_below_buttons(experimenter_panel):
    """实验员面板里的"选中实体 / 注入指令"文字不能与 N/E/S/W 等按钮重叠"""
    panel = experimenter_panel
    max_btn_bottom = max(rect.y + rect.height for rect, _, _ in panel.buttons)
    assert hasattr(panel, "info_y"), (
        "ExperimenterPanel 应该暴露 info_y 属性以表示 info 文本起绘 y"
    )
    assert panel.info_y >= max_btn_bottom, (
        f"info_y ({panel.info_y}) 必须 >= 最底按钮下沿 ({max_btn_bottom})"
    )


def test_experimenter_info_area_has_two_lines_space(experimenter_panel):
    """info 区要留两行(选中实体 + 注入指令),间距 >= 16px"""
    panel = experimenter_panel
    assert panel.info_y + 18 <= panel.rect.bottom, (
        f"info 第 2 行 (y={panel.info_y + 18}) 不能超出面板底沿 ({panel.rect.bottom})"
    )
