import math
from pathlib import Path

import pytest

from simracecarsetup import cli, track
from simracecarsetup.track import Segment, Track

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def S(length):
    return Segment("straight", length_m=length)


def A(radius, angle, direction="left"):
    return Segment("arc", radius_m=radius, angle_deg=angle, direction=direction)


def test_circle_closes_and_has_the_right_length():
    t = Track("circle", 12.0, [A(100, 360)])
    gap, turn = t.closure()
    assert gap == pytest.approx(0.0, abs=1e-6) and turn == pytest.approx(0.0, abs=1e-9)
    assert t.length == pytest.approx(2 * math.pi * 100)


def test_open_track_is_reported():
    t = Track("open", 12.0, [S(100), A(50, 90), S(100)])
    assert any("does not close" in p for p in t.problems())


def test_sampling_follows_the_arc():
    t = Track("circle", 12.0, [A(50, 360)])
    pts = t.sample(1.0)
    for p in pts[::20]:
        # a left circle starting east at the origin is centred at (0, 50)
        assert math.hypot(p.x, p.y - 50.0) == pytest.approx(50.0, abs=1e-6)
        assert p.curvature == pytest.approx(1 / 50)
    assert pts[-1].s < t.length


def test_right_turns_are_negative():
    assert A(40, 90, "right").curvature == pytest.approx(-1 / 40)


def test_segment_checks():
    t = Track("bad", 12.0, [A(4, 90), Segment("spiral")])
    probs = " ".join(t.problems())
    assert "too tight" in probs and "unknown kind" in probs


@pytest.mark.parametrize("name", sorted(p.name for p in (EXAMPLES / "tracks").glob("*.toml")))
def test_example_tracks_close(name):
    t = track.load(EXAMPLES / "tracks" / name)
    assert t.problems() == []
    assert t.length > 1000 and len(t.corners()) >= 4


def test_corners_listed_in_order():
    t = track.load(EXAMPLES / "tracks" / "technical_loop.toml")
    starts = [c.start_m for c in t.corners()]
    assert starts == sorted(starts)
    assert min(c.radius_m for c in t.corners()) == 18


def test_cli(capsys):
    assert cli.main(["car", str(EXAMPLES / "cars" / "mid_turbo_rwd.toml")]) == 0
    assert cli.main(["track", str(EXAMPLES / "tracks" / "technical_loop_wet.toml")]) == 0
    assert cli.main(["setup", str(EXAMPLES / "setups" / "mid_turbo_dry.toml"),
                     "--car", str(EXAMPLES / "cars" / "mid_turbo_rwd.toml")]) == 0
    out = capsys.readouterr().out
    assert "peak power" in out and "surface wet" in out and "gear 6" in out
