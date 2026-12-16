# simracecarsetup

Find the fastest racing line and the fastest setup for a race car on a given
track and weather, instead of moving every setting by hand and testing lap
after lap.

A setup sheet has dozens of coupled settings: ride height, anti-roll bars,
dampers, spring frequency, camber and toe on each axle; a limited-slip
differential; front and rear downforce; gearing; brake balance; ABS and
traction control. Each one trades something: more rear wing helps the fast
corners and costs top speed, a stiffer front bar calms the rear and adds
understeer, a short final drive helps the exits and runs out of gear on the
straight. The right answer changes with the car's layout (front, mid or rear
engine, front, rear or all-wheel drive), its engine (a small turbo that
boosts early or a big one that lags) and with rain.

Python 3.11+, standard library only. All cars, tracks and setups are invented.

## What is here (v0.1.0)

- **Setup sheet** (`simracecarsetup.setup`): every adjustable parameter with
  unit, range, step and default; validation, snapping to the step, random
  valid setups for the search.

  | Group | Parameters (front / rear where it applies) |
  |---|---|
  | Tyres | soft, medium, hard, light_rain, heavy_rain (front and rear) |
  | Suspension | ride height, anti-roll bar, damper bump and rebound, spring natural frequency, camber, toe |
  | Differential | preload, locking under acceleration and under braking, front torque share (all-wheel drive) |
  | Aero | front and rear downforce (kgf at 200 km/h), limited per car |
  | Engine and weight | engine map output, power limiter, ballast and its position |
  | Transmission | gear ratios, final drive |
  | Brakes and aids | brake balance, ABS level, traction control level |

- **Tyres** (`simracecarsetup.tyres`): three dry compounds that trade grip
  for life (soft grips most and wears fastest, hard grips least and lasts
  longest) and two rain tyres whose tread clears water: light rain for a damp
  track or a thin film, heavy rain for standing water. Grip falls with the
  water the tread cannot clear and with wear; rain tyres overheat and wear on
  a dry track and last far longer in water; slicks aquaplane early. Tracks
  carry a water film by surface: dry, damp, wet or flooded.
- **Cars** (`simracecarsetup.car`): five invented cars, one per layout:
  front-engine front-drive, front-engine rear-drive, mid-engine rear-drive,
  rear-engine rear-drive and all-wheel drive. Each has mass and weight split,
  dimensions, a torque curve, drag and downforce limits, and upgrades chosen
  before a session: turbo size (low, mid or high rpm) with spool lag, antilag,
  intercooler or supercharger, intake and exhaust, engine work, weight
  reduction, body rigidity, flywheel, brake discs and pads, steering lock and
  rear-wheel steering. `build` applies them: mass, torque curve with boost,
  rev limit, engine inertia, boost lag and brake capacity.
- **Tracks** (`simracecarsetup.track`): invented circuits made of straights
  and arcs, with width and surface (dry, damp, wet, flooded); exact closure check,
  sampling of the centre line with curvature, corner list.
- **Class rating** (`simracecarsetup.rating`): one number for how fast a car
  and setup can be, with this project's own invented formula. Everything
  enters it: effective power (peak and the shape of the curve, so turbo size,
  intercooler or supercharger, intake and exhaust and engine work all count),
  turbo lag, mass after weight reduction and ballast, tyre grip, downforce and
  brake capacity. Category caps: class D 500, C 650, B 800, A 950, open. A
  setup is legal for a category only at or below its cap.
- **Command line**: `car`, `track` and `setup` (gear speeds at the rev limit,
  class rating and, with `--category`, the cap check).

```bash
pip install -e ".[dev]"
simracecarsetup car examples/cars/mid_turbo_rwd.toml
simracecarsetup track examples/tracks/technical_loop.toml
simracecarsetup setup examples/setups/mid_turbo_class_a.toml --car examples/cars/mid_turbo_rwd.toml --category class_a
pytest -q
```

## The hard problem

Two searches, one inside the other, over a physical model that has to be right:

1. **Vehicle model.** Turn a car plus a setup into behaviour: load transfer
   from the springs, bars and centre of gravity; tyre grip from load, camber,
   compound, temperature and surface water; downforce and drag with speed;
   the differential's locking; engine torque with turbo lag through the gears;
   brake balance, ABS and traction control. The model must react to every
   setting in the direction a driver feels on track.
2. **Optimal racing line and speed profile.** Within the track width, find
   the line and the speed at every point that minimise the lap time for that
   car: a non-linear optimisation with the car's grip, power and braking
   limits as constraints.
3. **Setup optimisation under a category cap.** Search the setup sheet
   (over 30 coupled parameters, each with its own range and step) for the
   setup whose optimal lap is fastest, for each car, track and weather, while
   the class rating stays at or below the category cap. The cap turns it into
   a trade-off: spend the allowed rating on power, on grip (softer tyres) or
   on downforce, and use the limiter and ballast to land just under it.
   Every candidate needs a full optimal lap, so the search has to be smart
   about where it spends them.

## How success is checked

| Stage | Check |
|---|---|
| Setup sheet, cars, tracks, class rating (done) | Every default and random setup valid; turbo size moves the boost the right way; antilag cuts lag; tracks close within 1 cm; limiter, ballast, tyres and downforce move the rating the right way |
| Vehicle model | Steady cornering on a fixed radius matches the closed form for the grip available; braking distance matches v^2 / (2 mu g) without aero; more rear downforce raises high-speed lateral g and lowers top speed; a stiffer front bar moves the balance toward understeer |
| Performance metrics | Standing 400 m and 1,000 m times, 100 to 150 km/h time, lateral g at 60, 120 and 240 km/h, understeer index at low and high speed, all moving the right way when one setting changes |
| Racing line | On a single constant-radius corner the line and speed match the analytic answer; the optimal lap is never slower than driving the centre line |
| Setup search | On a reduced sheet small enough to try every combination, the search finds the same best setup; on the full sheet it beats the default setup and a random search with the same budget; every setup it returns is legal for the category, and the best one sits close to the cap |
| Tyres (done) | Soft > medium > hard in grip and the reverse in life; soft on dry, light rain on a damp film, heavy rain in standing water; slicks aquaplane first |
| Weather | On a wet track the optimal lap picks the rain tyre the film calls for; the best wet setup has more downforce and softer springs than the dry one |

## Sessions

1. Point-mass lap simulation on the centre line: braking, cornering and
   acceleration limits, gears and power curve.
2. Load transfer and a tyre model; per-axle grip; understeer and oversteer.
3. Setup effects: springs, bars, dampers, camber, toe, differential, aero.
4. Engine details: turbo lag and antilag, traction control, ABS, brake balance.
5. Optimal racing line within the track width.
6. Setup optimiser with the category cap, checked against brute force on a
   reduced sheet.
7. Tyre wear and temperature over a stint; wet tracks and the choice
   between light and heavy rain tyres; studies per car layout.

## Provenance

All code was written from scratch for this project. The physics is textbook
material (load transfer, tyre friction, aerodynamic drag and downforce,
gearing). No third-party code, data, tables or text are included. Every car,
track, setup and numerical parameter is invented for illustration.

## License

Apache-2.0
