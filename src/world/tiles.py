from enum import Enum

class TileType(Enum):
    GRASS = "grass"
    WATER = "water"
    TREE = "tree"
    CAVE = "cave"

_TILE_COLORS = {
    TileType.GRASS: (58, 95, 58),
    TileType.WATER: (58, 127, 191),
    TileType.TREE: (40, 80, 40),
    TileType.CAVE: (60, 60, 70),
}

_WALKABLE = {
    TileType.GRASS: True,
    TileType.WATER: False,
    TileType.TREE: False,
    TileType.CAVE: True,
}

def is_walkable(tile: TileType) -> bool:
    return _WALKABLE[tile]

def tile_color(tile: TileType) -> tuple[int, int, int]:
    return _TILE_COLORS[tile]
