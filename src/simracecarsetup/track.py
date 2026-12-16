"""Invented circuits built from straights and constant-radius arcs.

A track is a closed centre line plus a width. Segments are listed in driving
order; an arc turns left or right by an angle at a radius. ``sample`` returns
points every ``ds`` metres with heading and signed curvature (left positive).
The racing line can use the width: it stays within half the width (minus a
margin for the car) on either side of the centre line.
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .tyres import SURFACE_WATER_MM


@dataclass(frozen=True)
class Segment:
    kind: str            # "straight" or "arc"
    length_m: float = 0.0
    radius_m: float = 0.0
    angle_deg: float = 0.0
    direction: str = "left"

    @property
    def length(self) -> float:
        if self.kind == "straight":
            return self.length_m
        return self.radius_m * math.radians(self.angle_deg)

    @property
    def curvature(self) -> float:
        if self.kind == "straight":
            return 0.0
        k = 1.0 / self.radius_m
        return k if self.direction == "left" else -k


@dataclass(frozen=True)
class Point:
    s: float             # distance along the centre line
    x: float
    y: float
    heading: float       # radians, 0 = +x
    curvature: float     # 1/m, left positive


@dataclass(frozen=True)
class Corner:
    index: int
    start_m: float
    length_m: float
    radius_m: float
    angle_deg: float
    direction: str


@dataclass
class Track:
    name: str
    width_m: float
    segments: list[Segment]
    surface: str = "dry"            # dry, damp, wet, flooded

    @property
    def water_mm(self) -> float:
        """Water film on the surface (mm), which decides which tyre works."""
        return SURFACE_WATER_MM[self.surface]

    @property
    def length(self) -> float:
        return sum(seg.length for seg in self.segments)

    def problems(self, tol_m: float = 0.5, tol_deg: float = 0.5) -> list[str]:
        out = []
        if self.width_m < 6.0:
            out.append("track narrower than 6 m")
        for i, seg in enumerate(self.segments):
            if seg.kind not in ("straight", "arc"):
                out.append(f"segment {i}: unknown kind {seg.kind!r}")
            elif seg.kind == "straight" and seg.length_m <= 0:
                out.append(f"segment {i}: straight needs a positive length")
            elif seg.kind == "arc":
                if seg.radius_m < self.width_m / 2.0 + 1.0:
                    out.append(f"segment {i}: radius {seg.radius_m} m too tight for a {self.width_m} m track")
                if not 0 < seg.angle_deg <= 270:
                    out.append(f"segment {i}: angle must be in (0, 270] degrees")
                if seg.direction not in ("left", "right"):
                    out.append(f"segment {i}: direction must be left or right")
        if self.surface not in SURFACE_WATER_MM:
            out.append(f"unknown surface {self.surface!r}")
        if not out:
            gap, turn = self.closure()
            if gap > tol_m or abs(turn) > tol_deg:
                out.append(f"track does not close: end is {gap:.2f} m from the start, heading off by {turn:.2f} deg")
        return out

    def closure(self) -> tuple[float, float]:
        """(distance from the end back to the start in m, heading error in deg).

        A closed circuit must come back to its start and turn exactly one full
        revolution (+360 deg anticlockwise or -360 deg clockwise).
        """
        x = y = h = 0.0
        for seg in self.segments:
            x, y, h = self._advance(x, y, h, seg.curvature, seg.length)
        total = math.degrees(h)
        turn = total - math.copysign(360.0, total) if total else -360.0
        return math.hypot(x, y), turn

    @staticmethod
    def _advance(x, y, h, k, ds):
        if k == 0.0:
            return x + ds * math.cos(h), y + ds * math.sin(h), h
        h2 = h + k * ds
        return x + (math.sin(h2) - math.sin(h)) / k, y - (math.cos(h2) - math.cos(h)) / k, h2

    def sample(self, ds: float = 2.0) -> list[Point]:
        if ds <= 0:
            raise ValueError("ds must be positive")
        pts = []
        x = y = h = 0.0
        s_total = 0.0
        for seg in self.segments:
            k = seg.curvature
            n = max(1, round(seg.length / ds))
            step = seg.length / n
            for _ in range(n):
                pts.append(Point(s_total, x, y, h, k))
                x, y, h = self._advance(x, y, h, k, step)
                s_total += step
        return pts

    def corners(self) -> list[Corner]:
        out = []
        s = 0.0
        for seg in self.segments:
            if seg.kind == "arc":
                out.append(Corner(len(out) + 1, s, seg.length, seg.radius_m, seg.angle_deg, seg.direction))
            s += seg.length
        return out

    def summary(self) -> str:
        lines = [f"{self.name}: {self.length:,.0f} m, width {self.width_m} m, surface {self.surface}, "
                 f"{len(self.corners())} corners, water film {self.water_mm} mm"]
        for c in self.corners():
            lines.append(f"  T{c.index:<3} at {c.start_m:7.0f} m  {c.direction:<5} {c.angle_deg:5.0f} deg "
                         f"radius {c.radius_m:6.1f} m")
        gap, turn = self.closure()
        lines.append(f"closure: {gap:.3f} m, {turn:.3f} deg")
        return "\n".join(lines)


def from_dict(data: dict) -> Track:
    t = data["track"]
    segs = []
    for raw in data.get("segment", []):
        segs.append(Segment(**raw))
    return Track(t["name"], float(t.get("width_m", 12.0)), segs, t.get("surface", "dry"))


def load(path: str | Path) -> Track:
    with open(path, "rb") as fh:
        return from_dict(tomllib.load(fh))
