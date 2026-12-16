"""Class rating: one number that sums up how fast a car and setup can be,
used to keep cars inside a racing category.

The formula is this project's own, simple and transparent, invented for
illustration. Everything that makes a car faster enters it:

    effective power = 0.7 x peak power + 0.3 x mean power from 50 % to 100 %
                      of the rev limit (so the shape of the curve counts: a
                      small early turbo and a big late one rate differently)
    rating = 300
           + 1.3 x effective power-to-weight (W/kg) x tyre factor
           x (1 - 0.05 x turbo lag in s)
           + 200 x total downforce at 200 km/h / mass  (kgf/kg)
           + 40 x (brake capacity - 1)

Power comes from the torque curve after every upgrade (turbo, intercooler or
supercharger, intake and exhaust, engine work), the engine map output and the
power limiter; mass is after weight reduction and ballast. The tyre factor is
the mean dry grip of the front and rear tyres relative to the hard compound; brake capacity is the disc factor
times the pad friction relative to standard pads. Categories cap the
rating; a setup is legal for a category when its rating is at or below the
cap. Engine output, power limiter, ballast, tyre compound and downforce are
the levers to bring a car under a cap, and choosing them well is part of the
setup search.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import car as car_mod
from .setup import Setup
from .tyres import TYRES

# tyre factor: dry grip relative to the hard compound
TYRE_FACTOR = {name: t.grip_dry / TYRES["hard"].grip_dry for name, t in TYRES.items()}

CATEGORIES = {
    "class_d": 500.0,
    "class_c": 650.0,
    "class_b": 800.0,
    "class_a": 950.0,
    "open": float("inf"),
}


@dataclass(frozen=True)
class Rating:
    value: float
    power_to_weight_w_kg: float
    tyre_factor: float
    downforce_per_mass: float
    lag_factor: float = 1.0
    brake_capacity: float = 1.0

    def legal(self, category: str) -> bool:
        return self.value <= cap(category) + 1e-9


def cap(category: str) -> float:
    if category not in CATEGORIES:
        raise ValueError(f"unknown category {category!r}; known: {', '.join(CATEGORIES)}")
    return CATEGORIES[category]


def rate(spec: car_mod.CarSpec, setup: Setup) -> Rating:
    built = car_mod.build(spec, setup["ballast"], setup["engine_output"], setup["power_limiter"])
    pw = effective_power_kw(built) * 1000.0 / built.mass_kg
    tyre = (TYRE_FACTOR[setup.compound_front] + TYRE_FACTOR[setup.compound_rear]) / 2.0
    df = (setup["downforce_front"] + setup["downforce_rear"]) / built.mass_kg
    lag = 1.0 - 0.05 * built.boost_lag_s
    brakes = built.brake_force_factor * built.brake_pad_mu / car_mod.BRAKE_PAD_MU["standard"]
    value = 300.0 + 1.3 * pw * tyre * lag + 200.0 * df + 40.0 * (brakes - 1.0)
    return Rating(value, pw, tyre, df, lag, brakes)


def effective_power_kw(built: car_mod.BuiltCar) -> float:
    """0.7 x peak power + 0.3 x mean power over the top half of the rev range."""
    peak, _ = built.peak_power()
    lo = 0.5 * built.redline_rpm
    n = 40
    mean = sum(built.power_kw(lo + (built.redline_rpm - lo) * i / n) for i in range(n + 1)) / (n + 1)
    return 0.7 * peak + 0.3 * mean
