# Bombs

Our own general-purpose bombs for Air (claude/plans/air-ground.md), built as Blender scripts from cited facts and
photo measurements, each its own file with its own points file. So far the BLU-111A/B with the BSU-33 conical fin,
the BLU-110A/B with the Mk 83's and the BLU-117A/B with the Mk 84's (its tube open aft, `fin.bore`), each with a
DSU-33 proximity sensor in its nose and the Mk 122 arming safety switch; `bsu86`, the BLU-111A/B on its BSU-86A/B
retarding fin, whose blades open on its `open` drive; `gbu38`, the BLU-111A/B with the JDAM kit (a KMU-572 tail
kit and a strake kit round its nose); and `gbu32` and `gbu31`, the BLU-110A/B and BLU-117A/B with theirs (KMU-559/B
and KMU-556/B tail kits, the strakes on a saddle round the case's middle); and `gbu12`, `gbu16` and `gbu10`, the BLU-111A/B,
BLU-110A/B and BLU-117A/B with the Paveway II laser kit (its guidance group and forward fairing on the nose, the
MXU-650, MXU-667 or MXU-651 wing group on the tail, whose wings open on its `open` drive); and `gbu54`, the `gbu38`
with the laser JDAM's guidance set (a seeker in place of the sensor, its cable's cover along the belly, three straps
round the body). The F/A-18C's BRU-32 racks are part of `fa18c.glb`
(../fa18c), not these.

## Files

- `references.json`: the sources and photos and their tiers (`trace`, `facts`, `look`), fetched by
  `../fa18c/fetch.py --catalogue references.json` into `references/` (ignored), each checked by its hash. Each photo
  names its round's side: its lugs taken as up, with its nose to the viewer's right the photo sees its right.
- `facts.json`: every cited size (the case's diameter, the lugs' spacing and MS3314 lug, the centre of gravity and
  charging receptacle aft of the forward lug, the sensor, the fin's span) and `layout`, what the photos measure: the
  case's profile, the joint, the lugs' station, the sensor's parts, the switch's parts, the fin's cone and blades, the
  arming wire's and switch cable's paths, the finishes, bands, stencils, the coating's bumps and its wear. A kind
  built on another's case names it as `base`, in its facts and its layout alike: it takes the base's entries, each of
  its own replacing the base's whole and one it sets to null leaving the base's out (`build.py` and `check.py`
  `kind()`), so `bsu86` holds only its tail, span, length, weight, opening, finishes and hung wires, and `gbu12`'s
  facts drop the DSU-33, whose nose well its guidance group fills.
- `photos.json`: the single photos measured and their marks and guides, which `measure.py` reads, each naming the
  bomb it shows (`bomb`, the BLU-111 if none).
- `outlines.json`: what `measure.py --trace` followed in those photos, so the rest runs without the images.
- `measure.py`: reads a photo's marks, outline, rings, fins and traces as stations (inches aft of the nose face) and
  distances off the axis. The stations come from the missiles' projective map (`../missiles/measure.py`), pinned by
  the lugs' cited spacing (or an entry's own cited length between two other marks, or, for a round square to the line of
  sight with neither, the cited diameter's scale); its perspective from the stretch's widths, a ring of known station, or the lens: through a
  known focal length each ring's near half bulges by the round's turn, which gives the perspective and the scale
  across without the cited diameter. A fin's planform comes from two opposite fins, whose like corners' mean is the
  axis. A trace marked `dome` (the MXU-735 plug's head, which the model wore before its sensor) is fitted by a
  sphere on the axis; `test_measure.py` holds every such trace to running over its tip and the plug's to its cited
  width. The sensor's sizes are numbers read off its maker's side-on picture against its cited diameter
  (`references/research/sensor-2026-12-18/`), the picture being the maker's and never traced. `--stipple` reads the coating's stipple off a patch
  of plain paint, and off the shading `paint.py`'s bumps give.
- `build.py`: the model and its points file: the case on its profile, the MS3314 lugs (three outlines of a solid,
  as the specification draws it), the sensor (its radome, lobed collar, tabs, pocketed screw bosses and ribs), the switch's rings and
  unit, the BSU-33's cone and blades, and the
  `hung` node (a show joint: what stays with the jet when the bomb falls). A fin with no cone is a retarding tail
  (`retarding()`): the band, its dish, the support tube, the cast hub and its pins, the shock absorber and the band's
  latch on the `fin` node; the `collar` sliding on the tube; four `strut_` pairs riding it; and four `blade_` nodes,
  each two hairpin walls and two wings (one full, one tapered with the 25 deg wedge), with its origin on its pin. All
  run on the `open` drive, 0 shut to 1 open: the blades turn in proportion to the cited angle, the collar and struts
  as the linkage solves them (`linkage()`). Its bakes are made open, where what only an open tail shows is seen. A
  fin with a `tail` is a guided kit's (`guided()`): its shroud and cone on their profile with the screws round the
  forward edge and the joint, the tube's dark `cap`, four bevelled fins with clamp plates, the umbilical connector's
  plate, block, connector and cap holder, and its label, all on the `fin` node; the layout's `end` cuts the case
  short at the shroud's edge, and its `strakes` add the strake kit to the body (`strakes()`): the saddles as one sheet
  laid off the skin with windows cut through it (`shell()`: round the nose, or round the middle with the lugs through
  cut-outs and the bottom left open), the strakes, the straps and their latches. A kit whose connector stands on the
  case ahead of it carries the harness's `cover` along the top to it. A layout with a `seeker` builds a laser kit's
  guidance group on the nose in place of the sensor (`seeker()`): the glass dome and head, the ring on its struts, the
  cone and body with a groove at each joint of its sections, the forward fairing seated on the case, the canards and
  their bosses; a fin with `arms` is its wing group (`wings()`): the tube, four arms each a core, a head and two
  leaves round the slot its wing folds into, the pivots' bosses and the latch release on the fin node, and four
  `wing_` nodes on the `open` drive, each turning about its pivot until the wings' tips stand the cited span apart.
  A layout with a `laser` is the laser JDAM's (`laser()`): the steel ring, the seeker's body, dome and flat window in
  place of the sensor, the cable's cover swept along the belly over the strake kit to a foot on the tail kit, and the
  straps, each run over the cover (`belt()`), the strake kit's two as well.
  Then the faces no view can see go
  (`../hidden.py`): the lugs' and switch's feet in the case, the sensor's neck and body in its well, the blades' roots in the
  cone.
- `paint.py`: the paint over the atlas's bakes, plain numpy and Pillow: the yellow bands round the nose and on its
  face, the stencils (each on the sides it names, `upward` lettering running round the body as the missiles'),
  the coating's mottle and grain and its bumps as a normal map, and on the sensor's radome the disc at its tip and the screw heads in its bosses' pockets.
- `check.py`: the facts check, each cited size measured back off the build, every fact measured or exempt with its
  reason, and `GUESSES`: each facts text that says it guessed, with what was guessed and why no source served.

## Build

    blender -b --factory-startup --python-exit-code 1 -P build.py -- BOMB OUT.glb OUT.json [--draft] [--cache DIR] [--bakes BAKES.npz] [--facts FILE] [--whole]
    python3 -I check.py BOMB OUT.glb OUT.json      (BOMB: blu111, bsu86, gbu38, gbu12, blu110, gbu32, gbu16, blu117, gbu31, gbu10 or gbu54)

The build paints an atlas (`layout.atlas` texels a side): every part's UVs unique, the case's and cone's skins
unrolled in pieces, Cycles' bakes of ambient occlusion, normals, each material's colour, each texel's place and
part, and `paint.py` over them, saved as JPEG, with a normal map of the coating's bumps. At 2048 it peaks near
2.1 GB: run it through `claude/scripts/heavy.py 3 -- ...`; at the BLU-117's 2560, its kits' too, near 3.2: `4`.
`--draft` leaves the atlas out; `--cache DIR` keeps the UVs and bakes between builds (`../cache.py`) under a key of everything they come from, and a build that takes them
from there makes the same model a cold build makes, byte for byte; `--bakes` keeps the bakes for a look at the
paint without Blender; `--facts FILE` builds from another facts file; `--whole` keeps the hidden faces, every part
a closed solid, for `test_build.py`'s probes.

The frame: x forward along the bomb, y up toward its lugs, z to its right, metres, origin on the axis at the
centre of gravity. The points file gives `length`, `diameter`, `nose` (the sensor's tip), `tail` (the fin's end),
`gravity`, `mount` (the case's top midway between the lugs) and `lugs`; a retarding tail's also `open.area`, its
open blades' and struts' frontal area outside the case (m²), which the world's open drag is reckoned from (`battle`
`bomb.go`, tested against this file in `aircraft/fa18c` `points_test.go`).

## Tests

    python3 -I test_measure.py
    python3 -I test_check.py
    python3 -I test_paint.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 3 -- timeout 3600 python3 -I test_build.py

`test_build.py` builds the BLU-111 with Blender and probes its lugs, switch, sensor and blades by the winding number
of a draft built `--whole`, that every closed island faces outward, that the shipped build keeps no face no view can
see (the whole draft shows the check finding them), its paint through the case's own UVs, and the atlas's cache on
builds at a 512 atlas.
