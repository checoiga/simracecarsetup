"""Generic cars: fixed specification plus the upgrades chosen before a session.

A car file gives the chassis (layout, mass, weight split, dimensions), the
naturally aspirated torque curve, the aerodynamic limits and the upgrades:
forced induction, intake and exhaust, engine work, weight reduction, body
rigidity, flywheel, brakes and steering. ``build`` turns all that into the
effective car that the vehicle model will drive.

All cars and numbers are invented for illustration.
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

LAYOUTS = ("front_engine_fwd", "front_engine_rwd", "mid_engine_rwd", "rear_engine_rwd", "all_wheel_drive")

# forced induction: rpm where boost starts, rpm where it is full, extra torque, spool lag (s)
TURBO_SIZES = {
    "low_rpm": (1800.0, 3200.0, 0.35, 0.30),
    "mid_rpm": (2800.0, 4300.0, 0.45, 0.50),
    "high_rpm": (3800.0, 5600.0, 0.60, 0.80),
}
ANTILAG_LAG_FACTOR = {"off": 1.0, "weak": 0.6, "strong": 0.3}
SUPERCHARGER_GAIN = 0.25
INTERCOOLER_GAIN = 0.05
INTAKE_EXHAUST_GAIN_PER_STAGE = 0.02
ENGINE_TUNING_GAIN_PER_STAGE = 0.05
ENGINE_TUNING_REDLINE_PER_STAGE = 250.0
WEIGHT_REDUCTION_PER_STAGE = 0.02
FLYWHEEL_INERTIA = {"standard": 0.25, "light": 0.18, "racing": 0.12}       # kg m2
BRAKE_DISC_DECEL = {"standard": 1.00, "slotted": 1.06, "carbon": 1.15}     # factor on brake torque
BRAKE_DISC_FADE_C = {"standard": 450.0, "slotted": 550.0, "carbon": 900.0}
BRAKE_PAD_MU = {"standard": 0.38, "sport": 0.43, "racing": 0.48}


@dataclass(frozen=True)
class Upgrades:
    turbo: str = "none"              # none, low_rpm, mid_rpm, high_rpm
    antilag: str = "off"             # off, weak, strong
    intercooler: bool = False
    supercharger: bool = False
    intake_exhaust_stage: int = 0    # 0..3
    engine_tuning_stage: int = 0     # 0..3
    weight_reduction_stage: int = 0  # 0..5
    body_rigidity: bool = False
    flywheel: str = "standard"
    brake_discs: str = "standard"
    brake_pads: str = "standard"
    steering_lock_deg: float = 32.0
    rear_steer_level: int = 0        # 0 off .. 10

    def problems(self) -> list[str]:
        out = []
        if self.turbo != "none" and self.turbo not in TURBO_SIZES:
            out.append(f"unknown turbo size {self.turbo!r}")
        if self.antilag not in ANTILAG_LAG_FACTOR:
            out.append(f"unknown antilag {self.antilag!r}")
        if self.antilag != "off" and self.turbo == "none":
            out.append("antilag needs a turbo")
        if self.turbo != "none" and self.supercharger:
            out.append("choose a turbo or a supercharger, not both")
        for name, v, hi in (("intake_exhaust_stage", self.intake_exhaust_stage, 3),
                            ("engine_tuning_stage", self.engine_tuning_stage, 3),
                            ("weight_reduction_stage", self.weight_reduction_stage, 5),
                            ("rear_steer_level", self.rear_steer_level, 10)):
            if not 0 <= v <= hi:
                out.append(f"{name} must be 0..{hi}")
        for name, v, table in (("flywheel", self.flywheel, FLYWHEEL_INERTIA),
                               ("brake_discs", self.brake_discs, BRAKE_DISC_DECEL),
                               ("brake_pads", self.brake_pads, BRAKE_PAD_MU)):
            if v not in table:
                out.append(f"unknown {name} {v!r}; known: {', '.join(table)}")
        if not 20.0 <= self.steering_lock_deg <= 60.0:
            out.append("steering_lock_deg must be 20..60")
        return out


@dataclass(frozen=True)
class CarSpec:
    name: str
    layout: str
    mass_kg: float
    weight_front_pct: float
    wheelbase_m: float
    track_front_m: float
    track_rear_m: float
    cg_height_m: float
    torque_curve: tuple[tuple[float, float], ...]   # (rpm, N m), naturally aspirated
    idle_rpm: float
    redline_rpm: float
    drag_area_m2: float                             # Cd x frontal area
    downforce_range: tuple[tuple[float, float], tuple[float, float]]
    wheel_radius_m: float
    upgrades: Upgrades = field(default_factory=Upgrades)

    def problems(self) -> list[str]:
        out = []
        if self.layout not in LAYOUTS:
            out.append(f"unknown layout {self.layout!r}; known: {', '.join(LAYOUTS)}")
        if not 30.0 <= self.weight_front_pct <= 70.0:
            out.append("weight_front_pct must be 30..70")
        rpms = [r for r, _ in self.torque_curve]
        if len(rpms) < 3 or rpms != sorted(rpms):
            out.append("torque curve needs 3+ points in increasing rpm")
        if rpms and (rpms[0] > self.idle_rpm or rpms[-1] < self.redline_rpm):
            out.append("torque curve must span idle to redline")
        for axle, (lo, hi) in zip(("front", "rear"), self.downforce_range):
            if lo > hi:
                out.append(f"downforce range {axle}: low above high")
        out.extend(self.upgrades.problems())
        return out


@dataclass(frozen=True)
class BuiltCar:
    """The car after upgrades: what the vehicle model works with."""

    spec: CarSpec
    mass_kg: float
    redline_rpm: float
    engine_inertia: float
    boost_lag_s: float
    brake_force_factor: float
    brake_pad_mu: float
    brake_fade_c: float
    torque_scale: float
    rigidity_factor: float

    @property
    def driven_axles(self) -> str:
        lay = self.spec.layout
        if lay == "all_wheel_drive":
            return "both"
        return "front" if lay.endswith("fwd") else "rear"

    def boost_factor(self, rpm: float) -> float:
        """Steady-state torque multiplier from forced induction at this rpm."""
        u = self.spec.upgrades
        if u.supercharger:
            return 1.0 + SUPERCHARGER_GAIN * (1.0 + (INTERCOOLER_GAIN if u.intercooler else 0.0))
        if u.turbo == "none":
            return 1.0
        start, full, gain, _ = TURBO_SIZES[u.turbo]
        if u.intercooler:
            gain += INTERCOOLER_GAIN
        x = min(1.0, max(0.0, (rpm - start) / (full - start)))
        smooth = x * x * (3.0 - 2.0 * x)
        return 1.0 + gain * smooth

    def torque_nm(self, rpm: float) -> float:
        """Full-throttle engine torque (N m) at rpm, steady state."""
        pts = self.spec.torque_curve
        if rpm > self.redline_rpm:
            return 0.0                       # rev limiter
        if rpm <= pts[0][0]:
            base = pts[0][1]
        else:
            base = _interp(pts, min(rpm, pts[-1][0]))
        return base * self.torque_scale * self.boost_factor(rpm)

    def power_kw(self, rpm: float) -> float:
        return self.torque_nm(rpm) * rpm * 2.0 * math.pi / 60.0 / 1000.0

    def peak_power(self) -> tuple[float, float]:
        """(kW, rpm) of the full-throttle power peak, scanned every 25 rpm."""
        best = (0.0, 0.0)
        rpm = self.spec.idle_rpm
        while rpm <= self.redline_rpm:
            p = self.power_kw(rpm)
            if p > best[0]:
                best = (p, rpm)
            rpm += 25.0
        return best

    def speed_at_rpm(self, rpm: float, gear_ratio: float, final_drive: float) -> float:
        """Vehicle speed (km/h) at engine rpm in a gear, no wheel slip."""
        wheel_rad_s = rpm * 2.0 * math.pi / 60.0 / (gear_ratio * final_drive)
        return wheel_rad_s * self.spec.wheel_radius_m * 3.6


def _interp(pts, x):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def build(spec: CarSpec, ballast_kg: float = 0.0, engine_output_pct: float = 100.0,
          power_limiter_pct: float = 100.0) -> BuiltCar:
    probs = spec.problems()
    if probs:
        raise ValueError("; ".join(probs))
    u = spec.upgrades
    mass = spec.mass_kg * (1.0 - WEIGHT_REDUCTION_PER_STAGE * u.weight_reduction_stage) + ballast_kg
    scale = (1.0 + INTAKE_EXHAUST_GAIN_PER_STAGE * u.intake_exhaust_stage
             + ENGINE_TUNING_GAIN_PER_STAGE * u.engine_tuning_stage)
    scale *= engine_output_pct / 100.0 * power_limiter_pct / 100.0
    lag = 0.0
    if u.turbo != "none":
        lag = TURBO_SIZES[u.turbo][3] * ANTILAG_LAG_FACTOR[u.antilag]
    return BuiltCar(
        spec=spec, mass_kg=mass,
        redline_rpm=spec.redline_rpm + ENGINE_TUNING_REDLINE_PER_STAGE * u.engine_tuning_stage,
        engine_inertia=FLYWHEEL_INERTIA[u.flywheel], boost_lag_s=lag,
        brake_force_factor=BRAKE_DISC_DECEL[u.brake_discs], brake_pad_mu=BRAKE_PAD_MU[u.brake_pads],
        brake_fade_c=BRAKE_DISC_FADE_C[u.brake_discs], torque_scale=scale,
        rigidity_factor=1.1 if u.body_rigidity else 1.0,
    )


def from_dict(data: dict) -> CarSpec:
    c = dict(data["car"])
    up = Upgrades(**data.get("upgrades", {}))
    df = c.pop("downforce_range")
    curve = tuple((float(rpm), float(nm)) for rpm, nm in c.pop("torque_curve"))
    return CarSpec(upgrades=up, torque_curve=curve,
                   downforce_range=((float(df[0][0]), float(df[0][1])), (float(df[1][0]), float(df[1][1]))),
                   **c)


def load(path: str | Path) -> CarSpec:
    with open(path, "rb") as fh:
        return from_dict(tomllib.load(fh))
