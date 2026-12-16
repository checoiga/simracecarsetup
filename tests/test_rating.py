from pathlib import Path

import pytest

from simracecarsetup import car, cli, rating, setup

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def mid():
    return car.load(EXAMPLES / "cars" / "mid_turbo_rwd.toml"), setup.load(EXAMPLES / "setups" / "mid_turbo_dry.toml")


def test_formula_by_hand():
    spec, s = mid()
    r = rating.rate(spec, s)
    assert r.value == pytest.approx(300 + 1.3 * r.power_to_weight_w_kg * r.tyre_factor * r.lag_factor
                                    + 200 * r.downforce_per_mass + 40 * (r.brake_capacity - 1))
    built = car.build(spec)
    peak, _ = built.peak_power()
    assert rating.effective_power_kw(built) < peak
    assert r.downforce_per_mass == pytest.approx((420 + 600) / car.build(spec).mass_kg)


@pytest.mark.parametrize("name,value,direction", [
    ("power_limiter", 85, -1), ("engine_output", 90, -1), ("ballast", 60, -1),
    ("downforce_rear", 900, +1), ("downforce_front", 300, -1),
])
def test_levers_move_the_rating_the_right_way(name, value, direction):
    spec, s = mid()
    before = rating.rate(spec, s).value
    s.values[name] = value
    after = rating.rate(spec, s).value
    assert (after - before) * direction > 0


def test_softer_tyres_and_upgrades_raise_the_rating():
    spec, s = mid()
    base = rating.rate(spec, s).value
    s.compound_front = s.compound_rear = "soft"
    assert rating.rate(spec, s).value > base
    s.compound_front = s.compound_rear = "hard"
    assert rating.rate(spec, s).value < base


def test_turbo_and_components_count():
    spec, s = mid()
    base = rating.rate(spec, s).value

    def with_upgrades(**changes):
        up = car.Upgrades(**{**spec.upgrades.__dict__, **changes})
        return rating.rate(car.CarSpec(**{**spec.__dict__, "upgrades": up}), s).value

    assert with_upgrades(intake_exhaust_stage=3) > base
    assert with_upgrades(engine_tuning_stage=2) > base
    assert with_upgrades(intercooler=False) < base
    assert with_upgrades(antilag="strong") > base > with_upgrades(antilag="off")
    assert with_upgrades(brake_pads="standard", brake_discs="standard") < base
    # same car with a small early turbo or a big late one: different ratings
    assert with_upgrades(turbo="low_rpm") != pytest.approx(with_upgrades(turbo="high_rpm"))


def test_category_caps():
    spec, s = mid()
    assert not rating.rate(spec, s).legal("class_a")
    legal = setup.load(EXAMPLES / "setups" / "mid_turbo_class_a.toml")
    r = rating.rate(spec, legal)
    assert r.legal("class_a") and r.value > 940          # close to the cap, not far below it
    assert rating.rate(spec, s).legal("open")
    with pytest.raises(ValueError):
        rating.cap("class_z")
    caps = [rating.cap(category) for category in ("class_d", "class_c", "class_b", "class_a")]
    assert caps == sorted(caps)


def test_cli_category(capsys):
    args = ["setup", str(EXAMPLES / "setups" / "mid_turbo_dry.toml"),
            "--car", str(EXAMPLES / "cars" / "mid_turbo_rwd.toml"), "--category", "class_a"]
    assert cli.main(args) == 1
    args[1] = str(EXAMPLES / "setups" / "mid_turbo_class_a.toml")
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "above the class_a cap" in out and "legal for class_a" in out
