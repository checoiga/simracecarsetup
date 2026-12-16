"""The setup sheet: every adjustable parameter, its unit, range and step.

A setup is a flat mapping of parameter names to values. Axle-dependent
parameters have a ``_front`` and a ``_rear`` entry. The schema below is the
single source of truth for names, limits and defaults; the optimizer will
search inside these bounds and snap to these steps.
"""

from __future__ import annotations

import random
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .tyres import COMPOUNDS


@dataclass(frozen=True)
class Param:
    name: str
    group: str
    unit: str
    low: float
    high: float
    step: float
    default: float
    help: str

    def snap(self, value: float) -> float:
        v = min(self.high, max(self.low, value))
        n = round((v - self.low) / self.step)
        snapped = self.low + n * self.step
        return round(min(self.high, snapped), 6)

    def valid(self, value: float) -> bool:
        if not self.low - 1e-9 <= value <= self.high + 1e-9:
            return False
        k = (value - self.low) / self.step
        return abs(k - round(k)) < 1e-6


def _axle(name, group, unit, low, high, step, default, help_, default_rear=None):
    rear = default if default_rear is None else default_rear
    return [
        Param(f"{name}_front", group, unit, low, high, step, default, help_ + " (front)"),
        Param(f"{name}_rear", group, unit, low, high, step, rear, help_ + " (rear)"),
    ]


SCHEMA: tuple[Param, ...] = tuple(
    # suspension
    _axle("ride_height", "suspension", "mm", 40, 150, 1, 70, "static ride height", 75)
    + _axle("anti_roll_bar", "suspension", "level", 1, 10, 1, 5, "anti-roll bar stiffness")
    + _axle("damper_bump", "suspension", "%", 20, 60, 1, 30, "damper compression")
    + _axle("damper_rebound", "suspension", "%", 20, 70, 1, 40, "damper rebound")
    + _axle("spring_frequency", "suspension", "Hz", 1.5, 5.0, 0.05, 3.0, "natural frequency of the spring")
    + _axle("camber", "suspension", "deg", 0.0, 6.0, 0.1, 2.5, "negative camber", 2.0)
    + _axle("toe", "suspension", "deg", -1.0, 1.0, 0.05, 0.0, "toe (+ in, - out)", 0.15)
    # differential
    + _axle("diff_preload", "differential", "level", 0, 60, 1, 10, "initial locking torque")
    + _axle("diff_accel", "differential", "level", 0, 60, 1, 25, "locking under acceleration")
    + _axle("diff_decel", "differential", "level", 0, 60, 1, 20, "locking under braking")
    + [Param("torque_split_front", "differential", "%", 0, 50, 1, 0,
             "share of drive torque to the front axle (all-wheel drive only)")]
    # aerodynamics: level = downforce in kgf at 200 km/h; the car limits the range
    + _axle("downforce", "aero", "level", 0, 1500, 5, 300, "downforce at 200 km/h (kgf)", 450)
    # engine and weight
    + [
        Param("engine_output", "engine", "%", 70, 100, 1, 100, "engine map output"),
        Param("power_limiter", "engine", "%", 70, 100, 1, 100, "power limiter"),
        Param("ballast", "weight", "kg", 0, 200, 1, 0, "added ballast"),
        Param("ballast_position", "weight", "%", -50, 50, 1, 0, "ballast position (-50 front, +50 rear)"),
        # transmission
        Param("final_drive", "transmission", "ratio", 2.0, 6.0, 0.01, 3.8, "final drive ratio"),
        # brakes and driver aids
        Param("brake_bias", "brakes", "level", -5, 5, 1, 0, "brake balance (- front, + rear)"),
        Param("abs_level", "aids", "level", 0, 5, 1, 2, "anti-lock braking (0 off)"),
        Param("tc_level", "aids", "level", 0, 5, 1, 2, "traction control (0 off)"),
    ]
)

BY_NAME = {p.name: p for p in SCHEMA}


@dataclass
class Setup:
    values: dict[str, float]
    compound_front: str = "medium"
    compound_rear: str = "medium"
    gear_ratios: tuple[float, ...] = (3.20, 2.30, 1.80, 1.45, 1.20, 1.02)

    def __getitem__(self, name: str) -> float:
        return self.values[name]

    def problems(self, downforce_range: tuple[tuple[float, float], tuple[float, float]] | None = None,
                 all_wheel_drive: bool = False) -> list[str]:
        out = []
        for name, v in self.values.items():
            p = BY_NAME.get(name)
            if p is None:
                out.append(f"unknown parameter {name!r}")
            elif not p.valid(v):
                out.append(f"{name} = {v} outside {p.low}..{p.high} or off the {p.step} step")
        for c in (self.compound_front, self.compound_rear):
            if c not in COMPOUNDS:
                out.append(f"unknown tyre compound {c!r}")
        if len(self.gear_ratios) < 2:
            out.append("need at least two gears")
        if any(a <= b for a, b in zip(self.gear_ratios, self.gear_ratios[1:])):
            out.append("gear ratios must decrease from first to top gear")
        if downforce_range:
            for axle, (lo, hi) in zip(("front", "rear"), downforce_range):
                v = self.values[f"downforce_{axle}"]
                if not lo <= v <= hi:
                    out.append(f"downforce_{axle} = {v} outside this car's range {lo}..{hi}")
        split = self.values.get("torque_split_front", 0)
        if not all_wheel_drive and split != 0:
            out.append("torque_split_front only applies to all-wheel drive cars")
        if all_wheel_drive and split == 0:
            out.append("all-wheel drive needs torque_split_front above 0")
        return out

    def summary(self) -> str:
        lines = [f"tyres: {self.compound_front} / {self.compound_rear}",
                 "gears: " + " ".join(f"{g:.2f}" for g in self.gear_ratios)
                 + f", final {self.values['final_drive']:.2f}"]
        group = None
        for p in SCHEMA:
            if p.name.endswith("_rear"):
                continue
            if p.group != group:
                group = p.group
                lines.append(f"[{group}]")
            if p.name.endswith("_front") and p.name != "torque_split_front":
                base = p.name[: -len("_front")]
                lines.append(f"  {base:<18} {self.values[p.name]:>8g} / {self.values[base + '_rear']:<8g} {p.unit}")
            else:
                lines.append(f"  {p.name:<18} {self.values[p.name]:>8g} {p.unit}")
        return "\n".join(lines)


def default_setup() -> Setup:
    return Setup({p.name: p.default for p in SCHEMA})


def random_setup(rng: random.Random) -> Setup:
    """A random valid setup inside the schema (the car may narrow some ranges)."""
    vals = {}
    for p in SCHEMA:
        k = rng.randint(0, round((p.high - p.low) / p.step))
        vals[p.name] = p.snap(p.low + k * p.step)
    dry = [c for c in COMPOUNDS if not c.endswith("_rain")]
    s = Setup(vals, rng.choice(dry), rng.choice(dry))
    return s


def from_dict(data: dict) -> Setup:
    s = default_setup()
    tyres = data.get("tyres", {})
    s.compound_front = tyres.get("front", s.compound_front)
    s.compound_rear = tyres.get("rear", s.compound_rear)
    gearbox = data.get("gearbox", {})
    if "ratios" in gearbox:
        s.gear_ratios = tuple(float(g) for g in gearbox["ratios"])
    for section, items in data.items():
        if section in ("tyres", "gearbox"):
            continue
        if not isinstance(items, dict):
            raise ValueError(f"[{section}] must be a table")
        for key, v in items.items():
            if isinstance(v, list):
                if len(v) != 2:
                    raise ValueError(f"{key}: give [front, rear]")
                s.values[f"{key}_front"], s.values[f"{key}_rear"] = float(v[0]), float(v[1])
            else:
                s.values[key] = float(v)
    if "final_drive" in gearbox:
        s.values["final_drive"] = float(gearbox["final_drive"])
    return s


def load(path: str | Path) -> Setup:
    with open(path, "rb") as fh:
        return from_dict(tomllib.load(fh))
