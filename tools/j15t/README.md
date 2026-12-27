# J-15T

Our own J-15T (claude/plans/air-j15t.md), built as Blender scripts from cited facts and photo measurements: the
catapult-launched single-seater with WS-10 nozzles, in the paint and marks of 1518, with its pylons, launchers, racks and ejectors.
No manual or dimensioned drawing is public, so its shape comes from photos solved together against one given length,
21.9 m from the radome's tip to the sting's.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft] [--small] [--cache DIR] [--images DIR] [--parts FILE]
python3 -B check.py MODEL.glb MODEL.json [--only GROUP,...] [--parts FILE]
python3 -B check.py COCKPIT.glb COCKPIT.json --only shading
python3 -B check.py --only ledger
python3 -B clear.py [SWEEP ...]
blender -b --factory-startup --python-exit-code 1 -P interior_build.py -- OUT.glb OUT.json [--quick] [--cache DIR] [--images DIR]
python3 -P sight.py [OUT.jpg] [--heads 0,3]
python3 -P sweep.py [--part K/N]
python3 -I pack.py OUT.glb OUT.json GAME.glb          # the jet's pictures and geometry packed, and held to the build
python3 -I pack.py OUT.glb GAME.glb                   # the cockpit's pictures, or a missile's
~/bin/bwrap-build ../gltfpack-native -i FAR.glb -o GAME-FAR.glb -cc -kn   # each distant stage, both files inside this repository
```

The game loads the packed files. Keep the builds in `references/built/`: `check.py`, `far.py` and `same.py` read those.

Run each through `claude/scripts/heavy.py` (4 for a draft or a small build, 5 for the full sheets). `--draft` gives each
finish a flat colour; `--small` paints sheets a quarter of their size; `--cache` keeps the baked occlusion between
builds. `../fa18c/fetch.py --catalogue references.json` fetches the references.

## Frame

Metres throughout. The scripts work in `frame.py`'s: stations aft of the radome's tip, heights over a reference line
level with the wing at its fold and passing through the sting's tip, sides to starboard. The model's own origin lies
13.46 aft of the tip on that line. `parts.py` turns one into the other: `metres`, `back`, `engine`, `heading`.

## Files

- `references.json`: every source and photo, its licence and how it may be used, fetched into `references/` (ignored).
- `photos.json`: the solved cameras and the points they were solved from. `corners.py` reads a mark to a fraction of
  a pixel; `frame.py` loads the cameras and projects through them.
- `facts.json`: every number the build uses, with the photos it was read from. An entry whose source is a guess is named
  in `check.py`'s ledger with its basis.
- `marks.json`: 1518's panel lines, fasteners and markings, on flat charts.
- `airframe.py`: the outer shape. `mesh.py`: sections joined, faces gathered, lofted and cut. `shapes.py`: the solids
  the fittings are made of.
- `parts.py`: every node, its joint and the points file. It calls `wings.py`, `folds.py`, `fins.py`, `tail.py`,
  `canopy.py`, `cockpit.py`, `wells.py`, `gear.py`, `nozzle.py`, `fittings.py` and `stores.py`.
- `sheets.py`: lays the faces out on the painted sheets and bakes their occlusion. `paint.py`: the colour of each texel.
  `build.py`: the Blender end of all this.
- `stores.py` makes what hangs at stations 2 to 11 and the points file's `hardpoints`, in the engine's format
  (`web/src/game/hang.ts`); `wings.py` makes the wing tips' rails (1, 12). `stores.py` reads the missiles' diameters from
  `missiles/facts.json`, because a round's `mount` is on its back.
- `missiles/`: the PL-10, PL-15 and YJ-83K: their facts, `convert.py`, which turns those into the shared missile build's
  (../missiles/build.py --facts), their `check.py`, run on that build, and last `merge.py`, which joins what never moves
  and finishes that look alike, so that a round costs 6 or 7 draw calls in place of 12 to 17. The merged one goes into the game. `far.py` makes
  each one's distant stage from it.
- `thin.py`: as few faces as look the same. It leaves a face as it was where the cut would fold its sheet over itself or
  smear its paint. `unseen.py`: leaves out what nobody can see, however the doors, surfaces, legs
  and stores stand and with either wing gone. `build.py` runs both but for a draft.
- `same.py`: holds a thinned build to the one before it, a pixel at a time, by finish, place, shading and colour.
- `far.py`: cuts the distant stages from the painted build with the F/A-18C's scripts.
- `pack.py`: packs a build for the game, and holds the jet to its build triangle by triangle and part by part.
- `ship.py`: puts a finished build, packed, where the game loads it, with the sizes its distant stages were measured at.
- `check.py`: measures a build: its outline, its joints, its mirrored pairs, its shading, its legs' lengths, the sky beside the ends
  of its moving panels, that its solids close, that what a round can hit lies inside the skin, what goes with a torn wing, and that the gun fires
  from its drawn barrel and clear of the jet.
- `clear.py`: sweeps each moving part through its travel and names the pieces that pass through one another; contacts
  meant to be there are listed in it with their reasons.

The cockpit the pilot sits in is a model of its own; `cockpit.py` is what everyone else sees through the glass.

- `interior.json`: its panels, each control's place, kind, lettering ("Chinese|English"), positions and rest, millimetres.
- `interior.py`: puts it together, its control parts from `kit.py`, the panels of `panels.py`, the stick, throttles and
  pedals of `hands.py`, the seat of `seat.py` and the walls and floor of `lining.py`, and writes its points file.
  `interior_build.py` paints it in Blender, `interior_render.py` lights it.
- `unseen_seat.py`: leaves out of the cockpit what its pilot can never see, from anywhere the head goes or in the mirrors, however
  the controls stand.
- `sight.py`: looks from eight places of the head's travel, and four more with the seat at each end of its own, for a line of
  sight that ends on the back of a face.
- `sweep.py`: moves every control through its travel and names any that passes through something.
- `sit.py`: draws the view from the seat without a build, in either language.
- Its screens, head-up display and what each control does are the game's: `web/src/game/j15t-station.ts`,
  `j15t-screens.ts`, `j15t-hud.ts` and `j15t-words.ts`. `../chinese.py` writes the characters the screens fill, and
  `strokes.py` those the head-up display draws, a line along the middle of each stroke.

To look at a shape without a build:

- `cracks.py`: the hairlines between two pieces of the skin that light shows through, from 24 views all round.
- `look.py` draws the parts shaded, through a photo's camera beside the photo or from any place, posed by their drives.
  It keeps the assembled parts and makes them again when a script or the facts change.
- `overlay.py` draws the outline over a photo; `flat.py` lays photos flat on the skin; `lay.py` finds where marks read in
  a photo fall on it; `paint.py` draws a chart.
- `render.py` lights a built model in Blender.
