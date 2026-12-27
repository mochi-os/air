# Rockets

Our own 2.75 in rocket and its launcher pod for Air (claude/plans/air-ground.md), built as Blender scripts from
cited facts and photo measurements, each its own file with its own points file: `hydra70`, a Hydra 70 with the M423
fuze, M151 warhead and Mk 66 Mod 4 motor; and `lau61`, the LAU-61C/A, the Navy's 19-tube launcher for it. The pod's
points file lists its tubes in firing order and where a rocket's origin stands in each, so the pod is modelled empty
and its rounds are copies of the rocket. The LAU-61G/A, 16.7 in (425 mm) longer, is the APKWS's launcher, not this one.

## Files

- `references.json`: the sources and photos and their tiers (`trace`, `facts`), fetched by
  `../fa18c/fetch.py --catalogue references.json` into `references/` (ignored), each checked by its hash.
- `facts.json`: every cited size (the rocket's length, parts, weight, centre of gravity and fins; the pod's length,
  diameter, weight, tubes and MS3314 lugs) and `layout`, what the photos and the manuals' drawings measure: the
  outlines, the nozzle's lobed mouth, the tubes' pattern, the bulkheads' fittings, the finishes, bands, stencils,
  plates' lettering and wear.
- `build.py`: the model and its points file. The rocket's `body` is one closed surface from the fuze's tip into the
  nozzle's throat, its mouth nine flutes canted to spin it (`scallop()`); `fin_1` to `fin_3` lie wrapped round the
  nozzle and turn about their hinges on the `open` drive, 0 folded to 1 open; and `seal`, the red tape and the foil
  pressed into the mouth, shows while the `hung` drive is 1, since firing takes it away. The pod is one node, `body`:
  its skin, end rings, bulkheads and tubes one closed surface, seen through when empty, with the lugs and
  receptacles, breaker, access panel, plates, contact arms, switches and rivets on it. Then the faces no view can
  see go (`../hidden.py`).
- `paint.py`: the paint over the atlas's bakes, plain numpy and Pillow: the bands, the stencils, the plates' and
  bulkheads' lettering, the foil's holes, stains, sealer and dirt, and the coating's mottle, grain and bumps. A
  stencil reads aft on the left and forward on the right; `aft` ones read aft on both, as a rocket's do; `upward` ones
  run round the body. The bakes' occlusion, cleared of its grain and of the black line round each fitting's foot
  (`../shading.py`), and each finish's roughness and metalness (`layout.<kind>.surfaces`) go in a surface map of their own (red, green and blue), and the colour carries no shade but a tube's, which darkens down its
  depth: the sun's light needs that too, since the engine casts no store's own shadow.
- `check.py`: the facts check, each cited size measured back off the build, every fact measured or exempt with its
  reason, a painted build's atlas searched for faces that read another's paint, and `GUESSES`: each facts text that
  says it guessed, with what was guessed and why no source served.

## Build

    blender -b --factory-startup --python-exit-code 1 -P build.py -- KIND OUT.glb OUT.json [--draft] [--cache DIR] [--bakes BAKES.npz] [--facts FILE] [--whole]
    python3 -I check.py KIND OUT.glb OUT.json      (KIND: hydra70 or lau61)

The painted build wears one material, `paint`, so each node draws in one call. `../bombs/pack.py` makes it ready for the
game (`../bombs/README.md`, Pack). The pod's
bakes peak at 2.9 GB: run it through `claude/scripts/heavy.py 3 -- ...`. `--draft` leaves the atlas out and keeps a
material to each finish; `--cache DIR` keeps the UVs and bakes between builds (`../cache.py`); `--bakes` keeps the
bakes for a look at the paint without Blender; `--facts FILE` builds from another facts file; `--whole` keeps the
hidden faces, every part a closed solid.

The frame: x forward, y up toward the pod's lugs, z to its right, metres, origin on the axis at the centre of
gravity, the rocket's before firing and the pod's with a rocket in every tube. Both points files give `length`,
`diameter`, `nose`, `tail`, `gravity` and `mount`; the pod's also `empty` (its centre of gravity with no rockets),
`lugs` and `tubes`.

## Tests

    python3 -I test_check.py
    python3 -I test_paint.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 1800 python3 -I test_build.py

`test_build.py` builds both with Blender and probes their solids by winding number, a contact arm over each tube, the
nozzle's lobes and the foil in them, the paint through the model's own UVs, that no part's texels are another's, that
two builds make the same bytes, and what the atlas's cache hangs on.
