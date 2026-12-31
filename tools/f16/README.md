# F-16C Block 52 and Block 52+

Our own F-16C (`claude/plans/air-f16.md`), built as Blender scripts from cited facts and photo measurements, in two
versions: the Block 52 painted as a KF-16C of the Republic of Korea Air Force, 93-069, and the Block 52+ as 10904 of the
Pakistan Air Force's No. 5 Squadron, with conformal fuel tanks. The Block 52's shape was read mostly from US jets of the
same block; its paint is Korea's. Beside them stand the cockpit the two share and the
AGM-88 HARM. No dimensioned fuselage section of any F-16 is public, so the body comes from photos solved together with
their cameras; NASA TP-3355 gives the planform.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json [--plus] [--draft [--thin] | --whole] [--size N] [--cache DIR] [--images DIR]
blender -b --factory-startup --python-exit-code 1 -P cockpit/build.py -- OUT.glb OUT.json [--quick] [--cache DIR] [--images DIR]
blender -b --factory-startup --python-exit-code 1 -P agm88.py -- OUT.glb OUT.json [--draft] [--cache DIR] [--images DIR]
python3 -I pack.py OUT.glb OUT.json GAME.glb          # a jet's pictures and geometry packed, and held to the build
python3 -B ../texswap.py OUT.glb GAME.glb uastc "" 3  # the pictures of the cockpit, the HARM, the Mk 82 and the Mk 84
```

`--plus` builds the Block 52+; `--draft` gives each finish a flat colour and keeps every face, unless `--thin` is given too;
`--whole` keeps every triangle of what shows in a painted one; `--size` is the texels a side of each painted
sheet, 4096 unless given; `--quick` paints the cockpit's sheets small; `--cache` keeps the baked occlusion between builds,
one folder a version; `--images` writes the sheets out to look at. Run each through `claude/scripts/heavy.py`, or on a
build machine through `claude/scripts/remote.py`. `../fa18c/fetch.py --catalogue references.json` fetches the references.

The game loads the packed files. The checks and the distant models read the builds they were packed from, kept in
`references/builds/`, which stays out of git.

## Frame

The exterior works in inches: fuselage station (FS, aft), buttline (BL, out to starboard) and waterline (WL, up), in that
order. The model's origin is FS 320.655, WL 99.105, in metres: x forward, y up, z starboard. The cockpit works in
millimetres on the same axes and origin of stations; `panels.json` is in inches. Stations for stores count 1 to 9 from the
port wingtip, then 10 and 11 at the intake's port and starboard sides, and 12 for the conformal tanks.

## Checking

```
python3 -B joins.py
python3 -B sweep.py --check
python3 -B check.py MODEL.glb MODEL.json [--plus] [--only GROUP,...]
python3 -B controls.py MODEL.glb MODEL.json [--plus] [--only GROUP,...]
python3 -B cockpit/reach.py
python3 -B cockpit/sight.py [PICTURE_FOLDER]
```

- `joins.py`: faces Blender would drop as it joins the parts. No build needed.
- `sweep.py`: the room the gear has, stowed and on its way, against the skin, the duct and the doors. No build needed.
- `check.py`: a built jet, looked at from all round in four poses, its joints, legs, mirrored pairs and points; a wing torn
  off, both sides of its break closed (`torn`); the wing's shading as it bends (`loaded`); what a round can hit inside, within the skin and clear of the duct
  (`vitals`); what stands in the tailpipe, against the photo's own proportions
  (`tailpipe`); and every guess in the facts against the ledger in the script (`GUESSES`). A new guess has to be entered there with its reason.
- `same.py WHOLE.glb FEWER.glb POINTS.json [--plus] [--view K/N]`: whether the jet in fewer triangles looks the same as one built with
  `--whole`, a pixel of 5 mm at a time, from all round, at rest, open, with its stores and torn. `--view` takes a share of the views;
  each run holds about 1.5 GB, more on painted sheets.
- `controls.py`: whether `check.py` would notice: one fault at a time in a copy of the model.
- `cockpit/reach.py`: whether a click reaches every control from the pilot's eye, whether the eye can read every screen and dial, and
  whether anything comes through the glare shield's top or sides, and whether the seat rides to both ends of its rails without
  striking anything. No build needed.
- `cockpit/controls.py`: whether `reach.py` would notice: one fault at a time in the cockpit's numbers.
- `cockpit/sight.py`: whether any line from the head's whole travel leaves through a gap in the cockpit. No build needed.

The game's own reading of the files is tested in `web/src/game/falcon.test.ts` (`AIR_FALCON_COCKPIT` names another
cockpit build, less its endings). What the cockpit's displays and dials show is drawn by `falcon-hud.ts`,
`falcon-screens.ts` and `falcon-dials.ts` there, each with its test; `falcon-station.ts` ties them and the switches to the
game, by the joint, lamp and glass names of the cockpit's points file.

## Files

- `references.json`: every source and photo, its licence and how it may be used, fetched into `references/` (ignored).
- `facts.json`: every number the exterior uses, with its source or the photos it was read from. `agm88.json`,
  `cockpit/panels.json` and `markings.json` are the same for the missile, the cockpit's panels and the paint.
  `marking.md`: the names and rules the photos' marks follow.
- `airframe.py`, `surfaces.py`, `aft.py`: the outer shape as functions. `mesh.py`: faces gathered, lofted and capped.
- `exterior.py`: every node and what is cut into the skin. It calls `details.py` and `fittings.py` (what stands on it),
  `gear.py`, `stores.py` (launchers, pylons, tanks, pods), `conformal.py`, `parachute.py` (the 52+'s fin base), `pit.py`
  (the cockpit seen from outside, made from `cockpit/`) and `crew.py`.
- `rig.py`: how each joint moves. `flex.py`: the wing under load, its shape and how its shading turns. `places.py`: the points file.
  `hides.py`: what the jet hides from its targeting pod, for the points file.
- `thin.py`: the same shape in fewer triangles, each corner shaded as before. `unseen.py`: which faces nobody can see however the jet
  stands, moves or is torn, which the build leaves out. Both work once the sheets are laid out, on what `../fewer.py` and `../shown.py` do.
  The simplifier keeps to its 0.5 mm (0.2 mm by the pilot) on the whole, not everywhere: measured piece by piece on both jets, 44 and 49 of
  2,400 moved over 1 mm and none over 3.6, the furthest in the main wheel wells and the cockpit's dark structure
  (`references/research/thinning-2026-12-26/`). `../fewer.py` `held()` would hold each piece, at the cost of more triangles.
  `fair()`'s edge swaps may move a surface 2 mm of that by themselves: at the next rebuild pass it `step=min(by, fewer.STEP)`, measure
  again with `stray.py`, and look for slivers shading as scratches, since fewer edges are then swapped.
- `far.py`: the parts of the distant models, cut from a painted build and closed by a draft of the same jet. A painted build
  alone lets the flood that finds the outside into the body, and the script refuses it. `../fa18c/decimate.py` thins the
  parts and `../fa18c/farcheck.py -v` holds them to the jet; look at the picture it draws too, since it passed a black tail.
- `sheets.py`, `blend.py`, `build.py`: the Blender end. `paint.py`: the colour of each texel, on `chart.py`'s charts.
- `cockpit/`: `shell.py` (walls, floor, sills), `front.py` (hood, displays, head-up display), `panels.py`, `hands.py`
  (stick, throttle, pedals, handles), `seat.py`, `lining.py` (its finishes), `worn.py` (how far each place lies from a worn edge, and the relief map), `kit.py` and `forms.py` (what these are made
  of).

To measure and to look:

- `solve.py` solves the cameras and marked points together, tested by `test_solve.py`; `fit.py` fits the body's lines to
  them; `match.py` finds a place in several photos; `laid.py` lays a photo on a surface; `drawing.py` reads TP-3355's
  three-view.
- `look.py` and `cockpit/look.py` draw the parts without Blender, from any side or through a photo's camera; `render.py`
  draws a built model, lit and posed.
