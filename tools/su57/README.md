# Su-57

Our own Su-57 (claude/plans/air-su57.md), built as Blender scripts from cited facts and photo measurements: the
single-seat production aircraft with AL-41F1 nozzles, in the paint of red 52 (RF-81775), and the four missiles it
carries, each a file of its own.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft] [--cache FOLDER]
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json --missile r77m|r74m2|kh58|kh69 [--draft] [--cache FOLDER]
blender -b --factory-startup --python-exit-code 1 -P cockpit/build.py -- OUT.glb OUT.json [--quick] [--cache FOLDER] [--images FOLDER]
python3 -B cockpit/sight.py [FOLDER] [--part K/N]
python3 -I check.py guesses | aircraft OUT.glb OUT.json MISSILES | missile NAME OUT.glb OUT.json
python3 -I ../fa18c/fetch.py --catalogue references.json [ID ...]
python3 -B far.py aircraft OUT.glb OUT.json FAR.glb
python3 -B far.py missiles FOLDER NAME=OUT.glb [...]
python3 -I pack.py OUT.glb OUT.json GAME.glb
python3 -B parachute.py OUT.glb OUT.json
```

`--draft` leaves the sheets out, and keeps every face; `--quick` paints the cockpit small; `--cache` keeps the baked
occlusion, and which faces are never seen, between builds. Run a build on another machine with
`claude/scripts/remote.py --send .. --keep CACHE --back OUT.glb --back OUT.json -- blender ...` from this folder (`..`
for the shared `tools/*.py`), its outputs outside `tools/`; or here through `claude/scripts/heavy.py`: 5 for the painted
airframe, 3 for a draft. The checks run on either; `far.py` needs `--send ../verify` too. `pack.py` runs here alone (1).

## Frame

Metres throughout. The scripts work in stations aft of the nose's tip, offsets to starboard and heights above the
tip. `airframe.ORIGIN` is where the model's own origin lies in that frame; `rig.exported` turns one into the other.
A missile is laid with its centre of gravity on the same origin.

## Files

- `references.json`: the sources and their tiers, fetched into `references/` (ignored), each checked by its hash.
- `facts.json`: every cited size, and the shape's lines, joints and fittings as the photos measure them.
  `arms.json`: the same for the missiles. An entry says where it was read; one whose source is `guess` is named in
  `check.py`'s ledger.
- `points.json`: the features marked in the photos and where the photos together put them. `marking.md` says how a
  photo is marked. `patent.json`: Sukhoi's patent drawings, traced.
- `pattern.json`, `marks.json`: the camouflage, and what is painted over it, on flat charts.
- `airframe.py`: the outer shape as functions. `fit.py`: moves its lines onto the photos' points.
- `parts.py`: every node, its faces and its hinge. It calls `gear.py`, `bays.py`, `nozzles.py` and `details.py`.
- `arms.py`: the missiles' nodes, and their painter.
- `parachute.py`: the two braking parachutes on their rope, made by the J-20's script (`../j20/parachute.py`) from this
  jet's sizes and colours, with the layout the game hangs them by. It needs no Blender. Their packs in the well are the
  airframe's own node, `parachute_packs`, gone once the door is half open.
- `mesh.py`, `solids.py`: faces cut and gathered with numpy, and closed bodies made of them.
- `sheets.py`: lays the triangles out on the sheets and bakes their occlusion. `paint.py`: the colour of each texel.
  `nozzles.heat` shares out the light the game gives the `burner` finish.
  `letters.py`: the stencils' letters.
- `rig.py`: the joints and the points file, its weapon stations numbered as the flight model numbers them: 1 the left
  side bay, 2 and 3 the left of the forward and aft main bays, 4 and 5 the right of the aft and forward, 6 the right
  side bay. `build.py`: the Blender end of all this.
- `cockpit/`: the cockpit, in millimetres in the same frame. `cockpit.json` lists its controls and their legends, and
  `cockpit/panels.json` where each stands. `shell.py`, `front.py`, `panels.py`, `hands.py`, `seat.py` and `fittings.py` make the
  parts with `kit.py` and `forms.py`; `lining.py` paints them, `blend.py` is the Blender end and `build.py` its main.
  `crew.py`: the pilot, and what an outside view sees through the glass, which the airframe's build carries.
  `sight.py` fails on a line of sight that slips past the lining, from the pilot's eye or from outside, and on a panel,
  a control or a legend that something lies over. So does a lamp the pilot cannot see from his seat, and a closed cover that
  a click would pass through to its switch.
- `shading.py`: how the light on a wing turns as the wing bends, written into the model after Blender's export; every
  corner's shading held to what it was given, before the paint and again in the file; and the edges Cycles needs marked
  sharp, without which it bakes one direction over both sides of a crease.
- `thin.py`, `unseen.py`: a painted build in fewer triangles, asked to stay within 0.2 mm of the shape (0.5 mm inside an opening); held against an unthinned draft it is up to 3.3 mm off on the jet (the body beside the intakes, 91 triangles over 2 mm) and 2.0 mm on the missiles' fins, which `fewer.held()` would stop at the next build, a
  pair's two sides cut as one; and without the faces that show in none of ten poses, from doors shut to a wing torn off.
  `cockpit/seated.py`: the cockpit's own, without what nobody sees from its seat or from a dome over it. What it leaves out
  still shades the rest.
- `far.py`: the distant stages, cut from a painted build with the F/A-18C's scripts and held to it. Pack each with
  `~/bin/bwrap-build ../gltfpack-native -i FAR.glb -o PACKED.glb -cc -kn`, run in this repository, into
  `../../web/src/assets/su57-far.glb` and each missile's `NAME-far.glb`; then build Air and measure where each stands
  in unseen with `claude/scripts/air/stagemeasure.py --write jet=su57` and
  `rounds=r77m,r74m2,kh58_open,kh69_open`: the folding missiles' distant models are named for their wings being open.
- `pack.py`: a painted build packed for the game, its pictures compressed on the graphics card too, and held to the build.
  The cockpit, the missiles and the parachutes take `../texswap.py OUT.glb GAME.glb uastc "" 3`. The checks and `far.py` read the build.
- `check.py`: measures a build: its sizes, its joints, its mirrored pairs, and the backs of faces seen from outside,
  which show an opening in the skin, the seams whose two sides are painted in different shades, the engines' insides
  glowing unevenly, as the game's one light over them needs, the folding fins' end faces, which stand inside their own skin
  and are not painted black, and the shade on the Kh-69's top under its folded wings. `aircraft` also hangs each missile
  on its launcher, from their models in the folder MISSILES (`apps/air/web/src/assets`), and fails where one touches the
  jet or shows outside it, doors shut or open, at any point of the launcher's travel; takes each wing's outer half off, as
  a hit does, and fails on a face's back seen at the break, or on the break seen while the wing is whole; and holds the
  engines, tanks and gun's drum a hit can reach (`facts.json`, `vitals`) inside the skin and clear of everything built, and
  the gun's line ahead clear of the jet.

Only `build.py` and the baking in `sheets.py` need Blender. The rest runs under plain Python with numpy, so a shape
or a paint can be looked at without a build.
