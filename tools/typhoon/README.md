# Typhoon FGR4

Our own Eurofighter Typhoon (`claude/plans/air-typhoon.md`): the RAF's single-seat ZK343 as photographed in July 2019,
its player's cockpit, its pylons, launchers and tank, its braking parachute, and the Meteor and ASRAAM. Built as Blender
scripts from cited facts and photo measurements. No manual is a source, so the shape comes from photos solved together
with their cameras, and the plan of the wing from Eurofighter's own Technical Guide.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json [--draft] [--cache DIR] [--images DIR]
blender -b --factory-startup --python-exit-code 1 -P cockpit.py -- OUT.glb OUT.json [--quick] [--cache DIR] [--images DIR]
blender -b --factory-startup --python-exit-code 1 -P meteor.py -- OUT.glb OUT.json [--draft] [--cache DIR] [--images DIR]
python3 -B parachute.py OUT.glb OUT.json
python3 -B check.py MODEL.glb MODEL.json [--only GROUP,...]
python3 -B controls.py MODEL.glb MODEL.json [--only GROUP,...]
python3 -B sighted.py COCKPIT.glb COCKPIT.json
```

`asraam.py` takes `meteor.py`'s arguments. Run each through `claude/scripts/heavy.py`: 5 for a full painted airframe or
cockpit, 3.5 for a missile. `--draft` gives each finish a flat colour; `--quick` paints small sheets; `--cache` keeps the
baked occlusion between builds; `--images` writes the sheets out to look at.
`../fa18c/fetch.py --catalogue references.json` fetches the references.

The game loads packed files: their pictures in KTX2, which take about a quarter of the graphics memory. Keep the builds,
which the checks and the distant stages read.

```
python3 -I pack.py OUT.glb OUT.json GAME.glb          # the exterior's pictures and geometry packed, and held to the build
python3 -I ../texswap.py COCKPIT.glb GAME.glb uastc "" 3   # the detailed cockpit's pictures alone
python3 -I ../texswap.py MISSILE.glb GAME.glb uastc "" 3   # each missile's pictures alone
```

The distant stages come from a painted build:

```
python3 -I far.py MODEL.glb MODEL.json PARTS.glb POSE.json
blender -b --factory-startup --python-exit-code 1 -P ../fa18c/decimate.py -- PARTS.glb FAR.glb
python3 -I ../fa18c/farcheck.py -v FAR.glb POSE.json
```

## Frame

Millimetres: `s` aft of the radome's tip, `y` out to starboard, `z` up from the tip. The model's own origin is 8,960 aft
and 200 down (`build.py`, `ORIGIN`), in metres: x forward, y up, z starboard. Stations are numbered 1 to 12, odd to
starboard: 1 and 2 the outermost rails, 3 and 4 the next, 5 and 6 the tanks' pylons, 9 to 12 the troughs under the body.

## Files

- `references.json`: every source and photo, its licence and how it may be used, fetched into `references/` (ignored).
- `facts.json`: every number the build uses and where it was read. `layout` holds what photos or guesses gave.
- `markings.json`: the paint's marks, read from photos laid flat on the skin. One mark a line: edit it as text.
- `cockpit.json`: the cockpit's panels and what stands on each. `marking.md`: the names and rules photos are marked by.

**Airframe**

- `airframe.py`: the outer shape as functions. `mesh.py`: faces gathered, lofted, cut and capped.
- `exterior.py`: every node, and what is cut into the skin. It calls `fittings.py` (what stands on it), `gear.py`,
  `carriage.py` (pylons, launchers, tanks) and `crew.py` (what shows through the glass, taken from the cockpit's parts).
- `rig.py`: how each joint moves, and the pose each part was drawn in. `flex.py`: the wing's bend under load.
- `places.py`: the points file's places. `paint.py`: the colour of each texel, on `chart.py`'s flat charts.
- `sheets.py` lays the faces on the painted sheets; `blend.py` is the Blender end of all this.
- `parachute.py`: the braking parachute, a model of its own: its strap, lines, canopy and drawing parachute, each stage of
  its filling a morph shape.
- `stores.py`: the shapes stores share, used by the Rafale's and the F-16's stores too. Tell their sessions before
  changing an argument.

**Cockpit**

- `panels.py` lays `cockpit.json`'s panels with `kit.py`'s keys, knobs and lamps. `front.py`: displays, head-up unit and
  shield. `shell.py`: what closes it round. `seat.py`, `hands.py`: seat, stick, throttles, pedals. `lining.py` paints it.

## Checks

`check.py` measures the built file, posed by its own joints: `shape`, `roots` and `legs` against the photos' points,
`pairs` for mirrored parts, `rigged` for joints, `places` for the points file and a clear way ahead of the gun, `dressed` for materials, and `closed`, which
looks from 40 sides in three poses for a face seen from behind (slow: allow it half an hour). `held` follows every separate
piece back to the airframe through what it touches (`touching.py`), and takes the detailed cockpit's file too. `vitals`
holds what a round can hit inside (the points file's engines, tanks, drum and legs) within the skin and clear of the ducts.
`torn` takes a wing's outer half away as the game does: all that rides on it goes, and both broken ends are closed. `ledger` needs no model: it
counts every guess in the facts, panels, paint and scripts against `GUESSES`, so a new guess must be entered there.

`controls.py` puts each check's fault into a copy of the built model and asks that the check fails on it. `sighted.py`
measures a built cockpit as the player's eye meets it: which controls something stands in front of (`cockpit.json`,
`leaned`), and how far each corner's shading leans off its own face.
