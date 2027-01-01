# Rockets

Our own 2.75 in and 5 in rockets and their launcher pods for Air (claude/plans/air-ground.md), built as Blender
scripts from cited facts and photo measurements, each its own file with its own points file: `hydra70`, a Hydra 70 with
the M423 fuze, M151 warhead and Mk 66 Mod 4 motor; `lau61`, the LAU-61C/A, the Navy's 19-tube launcher for it; `zuni`,
a 5 in Zuni with the Mk 24 general-purpose warhead and Mk 71 Mod 1 motor; `lau10`, the LAU-10C/A, its four-tube
launcher, as it flies with its nose and tail fairings left off; `apkws`, the laser-guided Hydra 70, the same fuze, warhead
and motor with the WGU-59/B guidance section between them; `lau131`, the LAU-131A/A, the Air Force's seven-tube
launcher, long enough for either rocket; and `lau68`, the LAU-68F/A, the Navy's twin of it under a thermal coating, for
the APKWS. A pod's points file lists its tubes in firing order and
where a rocket's origin stands in each, so the pod is modelled empty and its rounds are copies of the rocket. The
LAU-61G/A, 16.7 in (425 mm) longer, is the Navy's launcher for the APKWS, not this one.

The LAU-131 takes two rockets, so its points file gives its Hydra 70's `tubes` and under `loads.apkws` the APKWS's:
the longer rocket stands 11.4 in (0.29 m) further forward in the same tubes. `../bombs/pack.py` writes that load out as a
points file of its own, `lau131-apkws.json`, and the game hangs it as a second store on the one model. The LAU-68 takes the APKWS alone here, so its
`tubes` are that rocket's.

## Files

- `references.json`: the sources and photos and their tiers (`trace`, `facts`), fetched by
  `../fa18c/fetch.py --catalogue references.json` into `references/` (ignored), each checked by its hash.
- `facts.json`: every cited size (a rocket's length, parts, weight, centre of gravity and fins; a pod's length,
  diameter, weight, tubes and MS3314 lugs, which both pods hang by) and `layout`, what the photos and the manuals'
  drawings measure: the outlines, the nozzle's lobed mouth, the tubes' pattern, the bulkheads' fittings, the finishes,
  bands, stencils, plates' lettering and wear.
- `build.py`: the model and its points file. A rocket's `body` is one closed surface from the fuze's tip into the
  nozzle's throat (`hydra()`, `zuni()`), its mouth flutes canted to spin it (`scallop()`: nine, or the Zuni's 17);
  `fin_1` to `fin_3`, or the Zuni's four, lie wrapped round the nozzle and turn about their hinges on the `open` drive,
  0 folded to 1 open; and `seal`, what firing takes away (the Hydra 70's red tape and the foil pressed into its mouth,
  the Zuni's foam plug), shows while the `hung` drive is 1. A pod is one node, `body`: its skin, end rings, bulkheads
  and tubes one closed surface, seen through when empty, with the lugs and receptacles, breaker, access panel, plates
  and rivets on it, and at its ends the LAU-61's contact arms and switches (`contacts()`) or the LAU-10's detent arms,
  cover plate and switch (`detents()`). Then the faces no view can
  see go (`../hidden.py`). The APKWS's `wing_1` to `wing_4` lie inside its closed skin and open on the same `open` drive
  as its fins; its slots are not cut, so an opening wing passes through the skin. The LAU-131's rings have the bayonet
  slots its fairings lock into (`slotted()`), the aft ring's running on behind a strip of its edge.
- `layout.py`: a kind's `layout` as the build, the check and the tests read it. One that names another as its `base` (the
  APKWS, the Hydra 70) takes that one's outlines, marks and wear, moved to where the part now stands, and lays its own
  over them; a variant with another warhead or nose is made the same way. A pod on another (the LAU-68, the LAU-131)
  takes its parts where they stand, with lettering of its own.
- `paint.py`: the paint over the atlas's bakes, plain numpy and Pillow: the bands, the stencils, the plates' and
  bulkheads' lettering, the foil's holes, stains, sealer and dirt, and the coating's mottle, grain and bumps. A
  stencil reads aft on the left and forward on the right; `aft` ones read aft on both, as a rocket's do; `upward` ones
  run round the body. The bakes' occlusion, cleared of its grain and of the black line round each fitting's foot
  (`../shading.py`), and each finish's roughness and metalness (`layout.<kind>.surfaces`) go in a surface map of their own (red, green and blue), and the colour carries no shade but a tube's, which darkens down its
  depth: the sun's light needs that too, since the engine casts no store's own shadow.
- `check.py`: the facts check, each cited size measured back off the build, every fact measured or exempt with its
  reason, a painted build's atlas searched for faces that read another's paint and for places that wear the same, and `GUESSES`: each facts text that
  says it guessed, with what was guessed and why no source served.

## Build

    blender -b --factory-startup --python-exit-code 1 -P build.py -- KIND OUT.glb OUT.json [--draft] [--cache DIR] [--bakes BAKES.npz] [--facts FILE] [--whole]
    python3 -I check.py KIND OUT.glb OUT.json      (KIND: hydra70, apkws, lau61, lau131, lau68, zuni or lau10)

The painted build wears one material, `paint`, so each node draws in one call. `../bombs/pack.py` makes it ready for the
game (`../bombs/README.md`, Pack), and
`../far.py` makes its distant model (the same, Distant model). The pod's
bakes peak at 2.9 GB: run it through `claude/scripts/heavy.py 3 -- ...`. `--draft` leaves the atlas out and keeps a
material to each finish; `--cache DIR` keeps the UVs and bakes between builds (`../cache.py`); `--bakes` keeps the
bakes for a look at the paint without Blender; `--facts FILE` builds from another facts file; `--whole` keeps the
hidden faces, every part a closed solid.

The frame: x forward, y up toward the pod's lugs, z to its right, metres, origin on the axis at the centre of
gravity, a rocket's before firing and a pod's with a rocket in every tube. The points files give `length`,
`diameter`, `nose`, `tail`, `gravity` and `mount`; a pod's also `empty` (its centre of gravity with no rockets),
`lugs` and `tubes`.

## Tests

    python3 -I test_check.py
    python3 -I test_paint.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 1800 python3 -I test_build.py

`test_build.py` builds every kind with Blender and probes their solids by winding number, the arm over or beside each
tube, the nozzles' lobes and the foil or plug in them, the Zuni's folded fins, the APKWS's folded wings, the paint through the model's own UVs, that no part's texels are another's, that
two builds make the same bytes, and what the atlas's cache hangs on.
