import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pytest

@pytest.fixture
def dummy_pygame():
    """初始化 pygame 显示以供测试使用"""
    import pygame
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield pygame
    pygame.quit()
