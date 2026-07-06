from src.world.tiles import TileType, is_walkable, tile_color

def test_tile_type_values():
    assert TileType.GRASS.value == "grass"
    assert TileType.WATER.value == "water"
    assert TileType.TREE.value == "tree"
    assert TileType.CAVE.value == "cave"

def test_is_walkable():
    assert is_walkable(TileType.GRASS) is True
    assert is_walkable(TileType.WATER) is False
    assert is_walkable(TileType.TREE) is False
    assert is_walkable(TileType.CAVE) is True  # 洞穴可进入

def test_tile_color():
    assert tile_color(TileType.GRASS) == (58, 95, 58)
