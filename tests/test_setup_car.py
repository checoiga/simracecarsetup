import math
import random
from pathlib import Path

import pytest

from simracecarsetup import car, setup

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_schema_is_consistent():
    names = [p.name for p in setup.SCHEMA]
    assert len(names) == len(set(names))
    for p in setup.SCHEMA:
        assert p.low < p.high and p.step > 0
        assert p.valid(p.default), p.name
        if p.name.endswith("_front") and p.name != "torque_split_front":
            assert p.name[:-6] + "_rear" in setup.BY_NAME


def test_snap_and_valid():
    p = setup.BY_NAME["spring_frequency_front"]
    assert p.snap(3.333) == pytest.approx(3.35)
    assert p.snap(99) == p.high and p.snap(-5) == p.low
    assert p.valid(3.35) and not p.valid(3.33) and not p.valid(7.0)


def test_random_setups_are_valid():
    rng = random.Random(1)
    for _ in range(200):
        s = setup.random_setup(rng)
        s.values["torque_split_front"] = 0
        assert s.problems() == []


def test_setup_problems():
    s = setup.default_setup()
    assert s.problems() == []
    s.values["camber_front"] = 9.0
    s.gear_ratios = (3.0, 3.2, 1.0)
    s.compound_rear = "slick"
    probs = " ".join(s.problems(downforce_range=((0, 100), (0, 100))))
    assert "camber_front" in probs and "decrease" in probs and "slick" in probs and "downforce" in probs
    awd = setup.default_setup()
    assert any("above 0" in p for p in awd.problems(all_wheel_drive=True))


@pytest.mark.parametrize("name", sorted(p.name for p in (EXAMPLES / "setups").glob("*.toml")))
def test_example_setups(name):
    s = setup.load(EXAMPLES / "setups" / name)
    car_file = "awd_turbo.toml" if name.startswith("awd") else "mid_turbo_rwd.toml"
    spec = car.load(EXAMPLES / "cars" / car_file)
    assert s.problems(spec.downforce_range, spec.layout == "all_wheel_drive") == []


@pytest.mark.parametrize("name", sorted(p.name for p in (EXAMPLES / "cars").glob("*.toml")))
def test_example_cars(name):
    spec = car.load(EXAMPLES / "cars" / name)
    assert spec.problems() == []
    built = car.build(spec)
    kw, rpm = built.peak_power()
    assert 80 < kw < 600 and spec.idle_rpm < rpm <= built.redline_rpm
    assert built.torque_nm(built.redline_rpm + 100) == 0.0     # rev limiter


def test_every_layout_is_represented():
    layouts = {car.load(p).layout for p in (EXAMPLES / "cars").glob("*.toml")}
    assert layouts == set(car.LAYOUTS)


def mid_car(**upgrades):
    spec = car.load(EXAMPLES / "cars" / "mid_turbo_rwd.toml")
    up = car.Upgrades(**{**spec.upgrades.__dict__, **upgrades})
    return car.CarSpec(**{**spec.__dict__, "upgrades": up})


def test_turbo_size_moves_the_boost():
    low = car.build(mid_car(turbo="low_rpm"))
    high = car.build(mid_car(turbo="high_rpm"))
    na = car.build(mid_car(turbo="none", antilag="off", intercooler=False))
    assert na.boost_factor(5000) == 1.0
    # a small turbo is in full boost early; a big one gives more at the top
    assert low.boost_factor(3000) > high.boost_factor(3000)
    assert high.boost_factor(7000) > low.boost_factor(7000)
    assert high.boost_lag_s > low.boost_lag_s


def test_antilag_cuts_lag():
    off = car.build(mid_car(antilag="off")).boost_lag_s
    weak = car.build(mid_car(antilag="weak")).boost_lag_s
    strong = car.build(mid_car(antilag="strong")).boost_lag_s
    assert off > weak > strong > 0


def test_upgrade_validation():
    with pytest.raises(ValueError):
        car.build(mid_car(turbo="none", antilag="strong"))
    with pytest.raises(ValueError):
        car.build(mid_car(supercharger=True))
    with pytest.raises(ValueError):
        car.build(mid_car(weight_reduction_stage=9))


def test_build_applies_weight_output_and_ballast():
    spec = car.load(EXAMPLES / "cars" / "gt_front_rwd.toml")
    base = car.build(spec)
    assert base.mass_kg == pytest.approx(spec.mass_kg * (1 - 0.02 * 2))
    heavy = car.build(spec, ballast_kg=50)
    assert heavy.mass_kg == pytest.approx(base.mass_kg + 50)
    detuned = car.build(spec, engine_output_pct=90, power_limiter_pct=90)
    assert detuned.torque_nm(5000) == pytest.approx(base.torque_nm(5000) * 0.81)


def test_speed_at_rpm():
    built = car.build(car.load(EXAMPLES / "cars" / "hatch_fwd.toml"))
    v = built.speed_at_rpm(6000, 1.0, 4.0)
    wheel = 6000 / 4.0 * 2 * math.pi / 60
    assert v == pytest.approx(wheel * built.spec.wheel_radius_m * 3.6)
