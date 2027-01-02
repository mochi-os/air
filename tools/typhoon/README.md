# Typhoon FGR4

Our own Eurofighter Typhoon (`claude/plans/air-typhoon.md`): the RAF's single-seat ZK343 as photographed in July 2019,
its player's cockpit, its pylons, launchers and tank, its braking parachute, and the Meteor and ASRAAM. Built as Blender
scripts from cited facts and photo measurements. No manual is a source, so the shape comes from photos solved together
with their cameras, and the plan of the wing from Eurofighter's own Technical Guide.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json [--draft [--thin] | --whole] [--cache DIR] [--images DIR]
blender -b --factory-startup --python-exit-code 1 -P cockpit.py -- OUT.glb OUT.json [--quick] [--whole] [--cache DIR] [--images DIR]
blender -b --factory-startup --python-exit-code 1 -P meteor.py -- OUT.glb OUT.json [--draft | --whole] [--cache DIR] [--images DIR]
python3 -B parachute.py OUT.glb OUT.json
python3 -B check.py MODEL.glb MODEL.json [--only GROUP,...]
python3 -B controls.py MODEL.glb MODEL.json [--only GROUP,...]
python3 -B sighted.py COCKPIT.glb COCKPIT.json
python3 -B same.py WHOLE.glb FEWER.glb FEWER.json     # the jet or a missile, simplified, against every face
python3 -B seated.py WHOLE.glb FEWER.glb [--backs]    # the detailed cockpit, the same, from the seat
```

`asraam.py` takes `meteor.py`'s arguments. Run each through `claude/scripts/heavy.py`: 5 for a full painted airframe or
cockpit, 3.5 for a missile. `--draft` gives each finish a flat colour; `--quick` paints small sheets; `--cache` keeps the
baked occlusion and what `unseen.py` found between builds; `--images` writes the sheets out to look at.

Every build is simplified (`lean.py`) and loses the faces nobody can see (`unseen.py`); `--whole` keeps them all, and so
does `--draft` without `--thin`. A moving part that shows a face in a new pose needs that pose in `unseen.py`, `POSES`.
`../fa18c/fetch.py --catalogue references.json` fetches the references.

The game loads packed files: their pictures in KTX2, which take about a quarter of the graphics memory. Keep the builds,
which the checks and the distant stages read.

```
python3 -I pack.py OUT.glb OUT.json GAME.glb          # the exterior joined into few meshes, packed, and held to the build
python3 -I ../texswap.py COCKPIT.glb GAME.glb uastc "" 3   # the detailed cockpit's pictures alone
python3 -I ../texswap.py MISSILE.glb GAME.glb uastc "" 3   # each missile's pictures alone, and the parachute's cloth
```

`pack.py` is the F-35's (`../f35/pack.py`): what moves becomes the bones of one mesh, `moving`, and the legs with their
bays another, `wells`, which the game draws only while the gear's doors stand open. It writes the points file beside the
model too.

The distant stages come from a painted build with every face (`--whole`), since a missing wall lets the flood in. `far.py`
cuts them, holds them to the jet from all round and draws `FAR.png` to look at; the missiles' come from their own builds:

```
python3 -B far.py MODEL.glb MODEL.json FAR.glb
python3 -B ../far.py meteor meteor.glb meteor.json meteor-far.glb        # and asraam
~/bin/bwrap-build ../gltfpack-native -i FAR.glb -o PACKED.glb -cc -kn        # both files inside the repository
```

Install each as `<name>-far-new.glb` beside the model (`<name>-far.glb` once the model has its finished name), build the client, and let `claude/scripts/air/stagemeasure.py --write
jet=typhoon` and `rounds=meteor,asraam` find the sizes they take over at, written into the points files as `stages`. A
rebuild carries them over (`stores.py` `measured`); measure again once the model or its stages change.

## Frame

Millimetres: `s` aft of the radome's tip, `y` out to starboard, `z` up from the tip. The model's own origin is 8,960 aft
and 200 down (`build.py`, `ORIGIN`), in metres: x forward, y up, z starboard. Stations are numbered 1 to 13, the odd
ones but 13 to starboard: 1 and 2 the outermost rails, 3 and 4 the next, 5 and 6 the tanks' pylons, 7 and 8 the bombs'
pylons inboard of them, 9 to 12 the troughs under the body, 13 the targeting pod's pylon on the centreline.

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
- `lean.py` draws each part in fewer faces, no surface moving more than 0.5 mm (0.2 mm near the pilot); `unseen.py` leaves
  out what no pose shows. The cockpit uses the A-10's look from the seat (`../a10/cockpit/unseen.py`) for the second.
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
`pairs` for mirrored parts, `rigged` for joints, `places` for the points file and a clear way ahead of the gun,
`slung` for the bombs' pylon and the pod's, and how a store sits under the five that take one, `dressed` for materials, and `closed`, which
looks from 48 sides in three poses for a face seen from behind (slow: allow it half an hour). `lined` holds what the main doors carry
inside their skins, and `sewn` finds surfaces that meet without sharing their corners. `held` follows every separate
piece back to the airframe through what it touches (`touching.py`), and takes the detailed cockpit's file too. `vitals`
holds what a round can hit inside (the points file's engines, tanks, drum and legs) within the skin and clear of the ducts.
`torn` takes a wing's outer half away as the game does: all that rides on it goes, and both broken ends are closed. `shaded` holds
each corner's shading to its own face's, at rest and with the wing bent at full load. `ledger` needs no model: it
counts every guess in the facts, panels, paint and scripts against `GUESSES`, so a new guess must be entered there.

A simplified build has no faces where one part covers another, so `pairs`, `lined`, `sewn`, `held` and `torn` judge a `--whole`
build and `--fewer` leaves them out for the one that ships.

`same.py` and `seated.py` draw a simplified build and a whole one from all round, and from the seat, and list what looks
different: another finish, a surface moved or shaded another way, another colour. `seated.py` also lists what the sun
reaches in one and not the other: a part keeps no back that the pilot cannot see, so its shadow needs the engine to cast
it from both sides (`engine.ts`, `pit_new_attach`); `--backs` casts it from the backs alone, as three.js does unless told.
`same.py` leaves out what the game does while the gear's doors are shut. Neither sees a face that points the wrong way in
both builds: `check.py` given a missile and its points file looks for those (`behind`), as `closed` does for the jet. A
flat ring's side is stated (`facing`), since `mesh.loft` can only guess at it and warns.

`controls.py` puts each check's fault into a copy of the built model and asks that the check fails on it. `sighted.py`
measures a built cockpit as the player's eye meets it: which controls something stands in front of (`cockpit.json`,
`leaned`), how much of each lamp is in sight with the seat low, middle and high, whether a mark painted on a control is
larger than it, and how far each corner's shading leans off its own face.
