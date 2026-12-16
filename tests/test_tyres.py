import math

import pytest

from simracecarsetup import rating, setup, track, tyres


def test_dry_compounds_trade_grip_for_life():
    soft, medium, hard = (tyres.tyre(n) for n in ("soft", "medium", "hard"))
    assert soft.grip() > medium.grip() > hard.grip()
    assert soft.life_km() < medium.life_km() < hard.life_km()


def test_rain_tyres_lose_on_dry_and_win_on_wet():
    assert tyres.best_for(0.0) == "soft"
    assert tyres.best_for(0.8) == "light_rain"
    assert tyres.best_for(2.5) == "heavy_rain"
    for name in ("light_rain", "heavy_rain"):
        assert tyres.tyre(name).grip(0.0) < tyres.tyre("hard").grip(0.0)
        # on a dry track rain tyres overheat: shortest life of all
        assert tyres.tyre(name).life_km(0.0) < tyres.tyre("soft").life_km(0.0)


def test_heavy_rain_clears_more_water():
    light, heavy = tyres.tyre("light_rain"), tyres.tyre("heavy_rain")
    assert heavy.water_clearance_mm > light.water_clearance_mm
    assert heavy.aquaplaning_speed_kmh(2.0) == math.inf
    assert light.aquaplaning_speed_kmh(2.0) < math.inf
    assert tyres.tyre("soft").aquaplaning_speed_kmh(1.5) < light.aquaplaning_speed_kmh(1.5)


def test_rain_tyres_last_longer_in_water():
    t = tyres.tyre("heavy_rain")
    assert t.life_km(3.0) > 3 * t.life_km(0.0)


def test_grip_falls_with_water_and_wear():
    t = tyres.tyre("medium")
    assert t.grip(0.5) < t.grip(0.0)
    assert t.grip(0.0, 1.0) == pytest.approx(t.grip_dry * (1 - t.worn_grip_loss))
    assert t.grip(0.0, 1.5) < t.grip(0.0, 1.0)
    with pytest.raises(ValueError):
        t.grip(-1.0)
    with pytest.raises(ValueError):
        tyres.tyre("slick")


def test_track_water_and_setup_compounds():
    assert set(setup.COMPOUNDS) == {"soft", "medium", "hard", "light_rain", "heavy_rain"}
    half = track.Segment("arc", radius_m=50, angle_deg=180)
    t = track.Track("t", 12.0, [half, half], "flooded")
    assert t.water_mm == 3.5 and t.problems() == []
    assert track.Track("t", 12.0, t.segments, "snow").problems()


def test_rating_uses_dry_grip():
    assert rating.TYRE_FACTOR["hard"] == 1.0
    assert rating.TYRE_FACTOR["soft"] > rating.TYRE_FACTOR["medium"] > 1.0 > rating.TYRE_FACTOR["light_rain"]
