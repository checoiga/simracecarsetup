"""Command line: ``simracecarsetup car``, ``track`` and ``setup``."""

from __future__ import annotations

import argparse
import sys

from . import __version__, car, rating, setup, track


def cmd_car(args) -> int:
    spec = car.load(args.file)
    built = car.build(spec)
    u = spec.upgrades
    print(f"{spec.name}: {spec.layout}, {built.mass_kg:.0f} kg "
          f"({spec.weight_front_pct:.0f} % front), driven axle(s): {built.driven_axles}")
    fi = "none"
    if u.turbo != "none":
        fi = f"turbo {u.turbo}, antilag {u.antilag}, lag {built.boost_lag_s:.2f} s"
    elif u.supercharger:
        fi = "supercharger"
    print(f"forced induction: {fi}; intercooler: {'yes' if u.intercooler else 'no'}")
    kw, rpm = built.peak_power()
    print(f"peak power {kw:.0f} kW ({kw * 1.341:.0f} hp) at {rpm:.0f} rpm, redline {built.redline_rpm:.0f} rpm")
    print(f"{'rpm':>6} {'torque N m':>11} {'power kW':>9}")
    rpm_now = 1000.0
    while rpm_now <= built.redline_rpm:
        if rpm_now >= spec.idle_rpm:
            print(f"{rpm_now:>6.0f} {built.torque_nm(rpm_now):>11.0f} {built.power_kw(rpm_now):>9.0f}")
        rpm_now += 1000.0
    lo, hi = spec.downforce_range
    print(f"downforce range: front {lo[0]:g}..{lo[1]:g}, rear {hi[0]:g}..{hi[1]:g} (kgf at 200 km/h)")
    print(f"brakes: {u.brake_discs} discs, {u.brake_pads} pads; flywheel {u.flywheel}; "
          f"steering lock {u.steering_lock_deg:g} deg, rear steer {u.rear_steer_level}")
    return 0


def cmd_track(args) -> int:
    t = track.load(args.file)
    print(t.summary())
    for p in t.problems():
        print(f"PROBLEM: {p}")
    return 1 if t.problems() else 0


def cmd_setup(args) -> int:
    s = setup.load(args.file)
    spec = car.load(args.car) if args.car else None
    print(s.summary())
    probs = s.problems(spec.downforce_range if spec else None,
                       spec.layout == "all_wheel_drive" if spec else False)
    if spec:
        built = car.build(spec, s["ballast"], s["engine_output"], s["power_limiter"])
        print(f"gear speeds at redline ({built.redline_rpm:.0f} rpm), no wheel slip:")
        for i, g in enumerate(s.gear_ratios, 1):
            print(f"  gear {i}: {built.speed_at_rpm(built.redline_rpm, g, s['final_drive']):6.1f} km/h")
        r = rating.rate(spec, s)
        print(f"class rating {r.value:.1f} (power-to-weight {r.power_to_weight_w_kg:.0f} W/kg, "
              f"tyre factor {r.tyre_factor:.2f}, downforce {r.downforce_per_mass:.2f} kgf/kg)")
        if args.category:
            limit = rating.cap(args.category)
            if r.legal(args.category):
                print(f"legal for {args.category} (cap {limit:g})")
            else:
                probs.append(f"rating {r.value:.1f} is above the {args.category} cap of {limit:g}")
    for p in probs:
        print(f"PROBLEM: {p}")
    return 1 if probs else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="simracecarsetup", description=__doc__)
    parser.add_argument("--version", action="version", version=f"simracecarsetup {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("car", help="show a car after its upgrades")
    c.add_argument("file")
    c.set_defaults(func=cmd_car)
    t = sub.add_parser("track", help="show a track and check that it closes")
    t.add_argument("file")
    t.set_defaults(func=cmd_track)
    s = sub.add_parser("setup", help="check a setup sheet, optionally against a car")
    s.add_argument("file")
    s.add_argument("--car", help="car file, to check its limits and show gear speeds")
    s.add_argument("--category", choices=list(rating.CATEGORIES),
                   help="check the class rating against a category cap (needs --car)")
    s.set_defaults(func=cmd_setup)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
