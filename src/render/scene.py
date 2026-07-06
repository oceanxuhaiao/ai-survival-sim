"""主场景渲染：瓦片 + 实体 + 玩家 + 视野高亮 + 日夜色温"""

import pygame

from src.render import theme
from src.config import TILE_SIZE, VISION_RADIUS_DAY, VISION_RADIUS_NIGHT
from src.world.tiles import tile_color
from src.world.entities import FoodTree, Bush, WaterSource, RestSpot


class SceneRenderer:
    def __init__(self, surface):
        self.surface = surface
        self.surface_w = surface.get_width()
        self.surface_h = surface.get_height()

    def draw(self, world):
        self._draw_tiles(world)
        for e in world.entities:
            self._draw_entity(e)
        self._draw_vision(world)
        self._draw_player(world)
        self._draw_phase_tint(world)

    # ------------------------------------------------------------------ #

    def _draw_tiles(self, world):
        for y in range(world.height):
            for x in range(world.width):
                tile = world.get_tile(x, y)
                if tile is None:
                    continue
                pygame.draw.rect(
                    self.surface,
                    tile_color(tile),
                    (x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE),
                )

    def _draw_entity(self, e):
        x, y = e.pos
        rect = pygame.Rect(x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE)
        if isinstance(e, FoodTree):
            radius = 6 + e.food_amount
            pygame.draw.circle(self.surface, theme.COL_FOOD_TREE, rect.center, radius)
        elif isinstance(e, Bush):
            pygame.draw.circle(self.surface, theme.COL_BUSH, rect.center, 8)
        elif isinstance(e, WaterSource):
            pygame.draw.rect(self.surface, theme.COL_WATER, rect)
        elif isinstance(e, RestSpot):
            col = theme.COL_REST_SPOT_CAVE if e.kind == "cave" else theme.COL_REST_SPOT_TREE
            pygame.draw.circle(self.surface, col, rect.center, 10)

    def _draw_player(self, world):
        x, y = world.player.pos
        cx = x * TILE_SIZE + TILE_SIZE // 2
        cy = y * TILE_SIZE + TILE_SIZE // 2
        pygame.draw.rect(self.surface, theme.COL_PLAYER, (cx - 6, cy - 6, 12, 12))

    def _draw_vision(self, world):
        radius = (
            VISION_RADIUS_NIGHT if world.time.phase == "night"
            else VISION_RADIUS_DAY
        )
        x, y = world.player.pos
        cx = x * TILE_SIZE + TILE_SIZE // 2
        cy = y * TILE_SIZE + TILE_SIZE // 2
        overlay = pygame.Surface((self.surface_w, self.surface_h), pygame.SRCALPHA)
        pygame.draw.circle(overlay, theme.COL_HIGHLIGHT, (cx, cy), radius * TILE_SIZE)
        self.surface.blit(overlay, (0, 0))
        if world.time.phase == "night":
            dark = pygame.Surface((self.surface_w, self.surface_h), pygame.SRCALPHA)
            dark.fill((0, 0, 0, 200))
            pygame.draw.circle(dark, (0, 0, 0, 0), (cx, cy), radius * TILE_SIZE)
            self.surface.blit(dark, (0, 0))

    def _draw_phase_tint(self, world):
        tint = theme.PHASE_TINTS.get(world.time.phase)
        if not tint or tint[3] == 0:
            return
        overlay = pygame.Surface((self.surface_w, self.surface_h), pygame.SRCALPHA)
        overlay.fill(tint)
        self.surface.blit(overlay, (0, 0))
