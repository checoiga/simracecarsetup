"""Generic tyres: three dry compounds and two rain tyres.

Dry compounds trade grip for life: soft grips most and wears fastest, hard
grips least and lasts longest. Rain tyres carry tread that clears water:
light rain for a damp track or a thin film, heavy rain for standing water.
On a dry track rain tyres overheat and wear quickly; on a wet track slicks
lose most of their grip and aquaplane early.

Every number is invented for illustration. Grip is a friction coefficient
on a dry track with the tyre new and in its temperature window.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# water film on the track surface, mm
SURFACE_WATER_MM = {"dry": 0.0, "damp": 0.3, "wet": 1.5, "flooded": 3.5}


@dataclass(frozen=True)
class Tyre:
    name: str
    kind: str                 # "dry" or "rain"
    grip_dry: float           # friction coefficient, dry track, new tyre
    water_clearance_mm: float # water depth the tread clears before grip collapses
    life_km_dry: float        # distance to the end of its useful life on a dry track
    worn_grip_loss: float     # share of grip lost at the end of its life
    temp_window_c: tuple[float, float]
    warmup_laps: float

    def grip(self, water_mm: float = 0.0, wear: float = 0.0) -> float:
        """Friction coefficient for a water film (mm) and wear (0 new .. 1 end of life).

        Water: grip falls as the film rises above what the tread clears; a
        slick (clearance about zero) loses grip as soon as there is water.
        Wear: grip falls linearly to (1 - worn_grip_loss) at the end of life
        and keeps falling, faster, beyond it.
        """
        if water_mm < 0 or wear < 0:
            raise ValueError("water depth and wear must be >= 0")
        g = self.grip_dry
        cleared = min(water_mm, self.water_clearance_mm)
        excess = water_mm - cleared
        # water the tread clears still costs a little (up to 7 % at full clearance);
        # water it cannot clear costs a lot
        share = cleared / self.water_clearance_mm if self.water_clearance_mm > 0 else 0.0
        g *= (1.0 - 0.07 * share) * math.exp(-0.55 * excess)
        if wear <= 1.0:
            g *= 1.0 - self.worn_grip_loss * wear
        else:
            g *= (1.0 - self.worn_grip_loss) * math.exp(-1.5 * (wear - 1.0))
        return g

    def life_km(self, water_mm: float = 0.0) -> float:
        """Useful life: rain tyres last far longer when water cools them."""
        if self.kind == "rain":
            cooling = min(1.0, water_mm / max(self.water_clearance_mm, 1e-9))
            return self.life_km_dry * (1.0 + 4.0 * cooling)
        return self.life_km_dry * (1.0 + 0.5 * min(1.0, water_mm))

    def aquaplaning_speed_kmh(self, water_mm: float) -> float:
        """Speed above which the tyre rides on the water film (infinite if it clears it)."""
        if water_mm <= self.water_clearance_mm:
            return math.inf
        return 90.0 + 160.0 * (self.water_clearance_mm + 0.5) / water_mm


TYRES: dict[str, Tyre] = {
    "soft": Tyre("soft", "dry", 1.70, 0.0, 90.0, 0.12, (85.0, 110.0), 1.0),
    "medium": Tyre("medium", "dry", 1.62, 0.0, 160.0, 0.10, (90.0, 115.0), 1.5),
    "hard": Tyre("hard", "dry", 1.54, 0.0, 260.0, 0.08, (95.0, 125.0), 2.5),
    "light_rain": Tyre("light_rain", "rain", 1.36, 1.0, 45.0, 0.10, (55.0, 85.0), 1.0),
    "heavy_rain": Tyre("heavy_rain", "rain", 1.22, 3.0, 35.0, 0.10, (45.0, 75.0), 1.0),
}

COMPOUNDS = tuple(TYRES)


def tyre(name: str) -> Tyre:
    if name not in TYRES:
        raise ValueError(f"unknown tyre {name!r}; known: {', '.join(TYRES)}")
    return TYRES[name]


def best_for(water_mm: float, wear: float = 0.0) -> str:
    """The tyre with the most grip for a water film, ignoring life."""
    return max(TYRES, key=lambda n: TYRES[n].grip(water_mm, wear))
