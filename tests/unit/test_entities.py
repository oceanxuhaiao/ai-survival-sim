from src.world.entities import (
    FoodTree, Bush, WaterSource, RestSpot, make_default_world,
    PlayerState, MoveAction, ConsumeAction, WaitAction, SleepAction,
    RememberLocationAction, ExploreModeAction, PickupAction,
)

def test_food_tree_init():
    ft = FoodTree(entity_id="ft_1", pos=(10, 11), food_amount=3)
    assert ft.food_amount == 3
    assert ft.type == "food_tree"
    assert ft.pos == (10, 11)

def test_food_tree_consume():
    ft = FoodTree(entity_id="ft_1", pos=(10, 11), food_amount=2)
    assert ft.try_consume() is True
    assert ft.food_amount == 1
    assert ft.try_consume() is True
    assert ft.try_consume() is False

def test_food_tree_regrow():
    ft = FoodTree(entity_id="ft_1", pos=(10, 11), food_amount=0, last_regrow_min=0)
    ft.regrow_tick(current_min=61)
    assert ft.food_amount == 1
    ft.regrow_tick(current_min=120)
    assert ft.food_amount == 2

def test_food_tree_regrow_cap():
    ft = FoodTree(entity_id="ft_1", pos=(10, 11), food_amount=5, last_regrow_min=0)
    ft.regrow_tick(current_min=120)
    assert ft.food_amount == 5

def test_bush_regrow_cap():
    b = Bush(entity_id="b_1", pos=(5, 5), food_amount=3, last_regrow_min=0)
    b.regrow_tick(current_min=120)
    assert b.food_amount == 3

def test_water_source():
    ws = WaterSource(entity_id="w_1", pos=(5, 15))
    assert ws.type == "water"
    assert ws.is_finite is False

def test_rest_spot():
    rs = RestSpot(entity_id="r_1", pos=(2, 2), comfort=30, kind="cave")
    assert rs.comfort == 30
    assert rs.type == "rest_spot"

def test_make_default_world_creates_expected_entities():
    from src.world.entities import make_default_world
    world = make_default_world()
    food_trees = [e for e in world if e.type == "food_tree"]
    bushes = [e for e in world if e.type == "bush"]
    assert len(food_trees) == 3
    assert len(bushes) == 2

def test_player_state_init():
    p = PlayerState(pos=(20, 15))
    assert p.hunger == 70
    assert p.thirst == 70
    assert p.energy == 100
    assert p.pos == (20, 15)
    assert p.current_action is None
    assert p.action_ticks_left == 0

def test_move_action_required_fields():
    a = MoveAction(dir="north")
    assert a.action_name() == "move"
    assert a.params() == {"dir": "north"}

def test_consume_action():
    a = ConsumeAction(type="food")
    assert a.action_name() == "consume"
    assert a.params() == {"type": "food"}

def test_wait_action():
    a = WaitAction()
    assert a.action_name() == "wait"
    assert a.params() == {}

def test_sleep_action():
    a = SleepAction()
    assert a.action_name() == "sleep"

def test_remember_location_action():
    a = RememberLocationAction(name="north_food", type="food_tree")
    assert a.action_name() == "remember_location"

def test_explore_mode_action():
    a = ExploreModeAction()
    assert a.action_name() == "explore_mode"

def test_pickup_action():
    a = PickupAction(item_id="x_1")
    assert a.action_name() == "pickup"
