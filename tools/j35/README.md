# J-35

Our own J-35 (`claude/plans/air-j35.md`), built as Blender scripts from cited facts and photo measurements: the Chinese
navy's carrier jet as it flies from the Fujian, in the paint and marks of No. 10. No manual or dimensioned drawing is
public, so its shape comes from 22 photos solved together against one given length, 17.7 m. What no photo shows (the bay's
and the wells' insides, most of the cockpit, the probe) is guessed, and counted.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft] [--small] [--whole] [--cache DIR] [--images DIR]
python3 -P check.py [MODEL.glb MODEL.json] [--only GROUP,...] [--pose POSE] [--views N]
python3 -P sweep.py [NAME,...] [--steps N]
blender -b --factory-startup --python-exit-code 1 -P interior_build.py -- OUT.glb OUT.json [--quick] [--cache DIR] [--images DIR]
python3 -P sight.py [OUT.jpg]
python3 -I pack.py BUILDS OUT [exterior|cockpit|round|far ...]
```

Run each through `claude/scripts/heavy.py` (4 for a draft or a small build, 5 for the full sheets, 3 for a check or a
sweep). `check.py`'s `doors` group fails anything inside a door that comes out through its panel. `--draft` gives each finish a flat colour, `--small` paints sheets a quarter of their size, `--whole` keeps every face, `--cache` keeps the
baked occlusion between builds. `../fa18c/fetch.py --catalogue references.json` fetches the references.

`pack.py` is the last step on every file the game loads (`j35.glb`, `j35-far.glb`, `pl15e.glb` and `j35-cockpit.glb`): it compresses the pictures, and the exterior's and distant stages' geometry, and fails on any difference
in shape from the build. Keep the builds, in `references/research/built-<date>/`: the checks and `far.py` read those, never
the packed files.

## Frame

Metres throughout. The scripts work in the facts' frame: aft of the nose's tip, up from it, out to starboard. The model's
origin lies 10.5 aft of the tip. `parts.py` turns one into the other (`metres`, `back`, `heading`). The facts' frame
mirrors the engine's, so a normal worked out in it by a cross product points inward.

## Files

- `references.json`: every source and photo, its licence and how it may be used, fetched into `references/` (ignored).
- `photos.json`: the solved cameras and points. `marking.md`: what each point is.
- `facts.json`: every number the build uses, with its source. One that is a guess is named in `check.py`'s ledger.
- `marks.json`: No. 10's panel lines, fasteners and markings, on flat charts. A mark with a `seam` in place of its corners
  runs along that main door's own cut edge (`wells.seam`), so it moves with the door.
- `airframe.py`, `surfaces.py`, `aft.py`: the outer shape: the body and canopy, the wings and tails, the engines' housings.
  `mesh.py`: sections joined, faces lofted and cut. `shapes.py`: the solids the fittings are made of.
- `flex.py`: the wing's bend under load: the shape key's places and the joints that carry the surfaces, panels and pylons.
- `parts.py`: every node and its joint. It calls `folds.py`, `cockpit.py`, `fittings.py`, `stores.py`, `wells.py`,
  `gear.py`, `bays.py`, `hook.py` and `probe.py`. `points.py`: the points file.
- `sheets.py` lays the faces out on the painted sheets and bakes their occlusion, `paint.py` gives each texel its colour,
  `build.py` is the Blender end of it all.
- What a painted build leaves out: `thin.py` joins the flat faces into fewer, each corner still shaded as before (`sheets.given`),
  and `unseen.py` drops the faces no line of sight from outside reaches, however the parts stand. `unseen_seat.py` does the same
  for the cockpit, from everywhere the pilot's head goes.
- `far.py`: the distant stages, cut from the painted build. `claude/scripts/air/stagemeasure.py jet=j35 --write` measures in the
  game where each takes over and records it in the installed points file, and the next build carries that over (`measured`).

## The folding PL-15

The bay carries the PL-15 whose tail fins fold (`round.json`: what differs from the fixed fins' round in
`../j15t/missiles`). `round.py` runs the shared missile build (`../missiles/build.py`) and gives each tail fin a hinged
outer half, which the drive `spread` swings out:

    python3 -I round.py facts FACTS.json
    blender -b --factory-startup --python-exit-code 1 -P round.py -- pl15e OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR]
    python3 -I round.py check OUT.glb OUT.json
    python3 -I round.py merge OUT.glb OUT.json pl15e.glb      ten draw calls, every triangle as it was; the checks need the round as built. Then pack.py

## The cockpit

What the pilot sees from the seat is a model of its own, one skinned mesh a sheet with a bone for each control, and a
points file the game's `cockpit.ts` reads. Its working frame is millimetres: aft of the nose, out to starboard, up.

- `interior.json`: the panels, and everything on them: what kind, where, its lettering in Chinese and English.
- `panels.py` lays them and the three displays, `hands.py` the stick, throttles and pedals. `kit.py`: the keys, knobs,
  switches and guards they are made of. Beside the controls a panel takes black screwed units (`unit`), breakers,
  connectors, grilles, stencilled plates (`placard`), warning lights and approach lamps; the scale round a knob is drawn
  by itself. A lamp added there needs its entry in the game's `j35cockpit.ts` (`LAMPS`), and a Chinese word
  `../chinese.py` run again.
- `interior.py` gathers them with what every other view shares (`cockpit.py`'s tub, coaming, head-up display and seat),
  adds the walls' lining, ducts, looms, struts, the seat's piping and the pilot's leads, and writes the points file. `lining.py` paints them, `interior_build.py` is the Blender end.
- `sit.py` draws it from the seat in seconds, lettering and all. `interior_render.py` draws the built model lit.
- `sight.py` fails any line of sight from the head's travel that reaches the back of a face: the game would show the
  ground there. A face turned away with a drawn one within 4 mm behind it is a fold, counted but passed.

## Checking

- `check.py`: the guesses' ledger, the outline, mirrored pairs, the legs, the joints, the wings bent under load, every free edge of the skin from close to (`cracks`, minutes), what shows through its shut seams (`seams`, minutes), the volumes a round can hit inside against the skin and what fills it (`vitals`), and the whole jet from all round in
  four poses: no face seen from behind, nothing outside shut doors. With no model named it measures the parts as they are
  assembled, before Blender.
- `sweep.py`: drives each mechanism over its range and names what passes through what, each part's edges tried against the
  other's faces both ways. Hinge knuckles and pins that share space by design are listed too.
- `solids.py`: which pieces are closed and which way they are wound.

The shading is baked with nothing hung outside, so no pylon or reflector leaves its shade on a clean jet; the stores'
own sheet is baked with them in place. `render.py --clean 1` draws the jet without them.

To look at a shape without a build: `look.py` draws the parts through a photo's camera or from any place, `overlay.py` the
outline over a photo, `render.py` a built model in Blender. `fit.py` moves the body's lines onto the photos.
