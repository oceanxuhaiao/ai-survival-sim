from src.world.time_system import GameTime, phase_for_hour


def test_phase_boundaries():
    assert phase_for_hour(5) == "dawn"
    assert phase_for_hour(7) == "morning"
    assert phase_for_hour(12) == "afternoon"
    assert phase_for_hour(17) == "evening"
    assert phase_for_hour(19) == "night"
    assert phase_for_hour(3) == "night"


def test_game_time_init():
    t = GameTime(total_minutes=0)
    assert t.hour == 0
    assert t.day == 1
    assert t.phase == "night"


def test_game_time_advance():
    t = GameTime(total_minutes=0)
    t.advance(60)  # 1 游戏小时
    assert t.total_minutes == 60
    assert t.hour == 1
    assert t.day == 1


def test_game_time_full_day():
    t = GameTime(total_minutes=0)
    t.advance(24 * 60)
    assert t.day == 2
    assert t.hour == 0


def test_game_time_phase():
    t = GameTime(total_minutes=14 * 60 + 30)  # 14:30
    assert t.phase == "afternoon"


def test_game_time_at_8am():
    """新游戏起始时间是 8:00 (phase=morning) 而非 0:00 (phase=night)"""
    from src.config import GAME_START_HOUR
    assert GAME_START_HOUR == 8, "期望 GAME_START_HOUR=8 (早上 8 点)"
    t = GameTime(total_minutes=GAME_START_HOUR * 60)
    assert t.hour == 8
    assert t.phase == "morning"
