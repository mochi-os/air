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
round the body). The Air Force's plain bombs are `mk82` and `mk84`, on the BLU-111A/B's and BLU-117A/B's lugs, sensor and
fin: the bare case on its own profile, smooth olive paint with one yellow band, and a closure in the charging well where
the Navy's switch stands. `bsu49` is that Mk 82 on the BSU-49/B inflatable retarder (the Mk 82 AIR), whose lid goes and
whose ballute fills on its `open` drive; `gbu12_plain`, `gbu38_plain`, `gbu54_plain`, `gbu10_plain` and `gbu31_plain` are
the Air Force's guided bombs, the same kits on the plain Mk 82 and Mk 84. `paveway4` is the Typhoon's 500 lb Paveway IV
(claude/plans/air-typhoon.md): the Enhanced Paveway II's guidance group with its two antennas, its cable run inside a cover
along the top, and the `gbu12`'s wing group. The F/A-18C's BRU-32 racks are part of `fa18c.glb`
(../fa18c), not these.

## Files

- `references.json`: the sources and photos and their tiers (`trace`, `facts`, `look`), fetched by
  `../fa18c/fetch.py --catalogue references.json` into `references/` (ignored), each checked by its hash. Each photo
  names its round's side: its lugs taken as up, with its nose to the viewer's right the photo sees its right.
- `facts.json`: every cited size (the case's diameter, the lugs' spacing and MS3314 lug, the centre of gravity and
  charging receptacle aft of the forward lug, the sensor, the fin's span) and `layout`, what the photos measure: the
  case's profile, the joint, the lugs' station, the sensor's parts, the switch's parts, the fin's cone and blades, the
  arming wire's and switch cable's paths, the finishes, bands, stencils, the coating's bumps and its wear. `surfaces`
  gives every finish's roughness and metalness, a kind's own over it in its layout's `surfaces`: two finishes of one
  colour must shine alike, since the paint tells a texel's finish by its colour. A kind
  built on another's case names it as `base`, in its facts and its layout alike: it takes the base's entries, each of
  its own replacing the base's whole and one it sets to null leaving the base's out (`build.py` and `check.py`
  `kind()`), so `bsu86` holds only its tail, span, length, weight, opening, finishes and hung wires, and `gbu12`'s
  facts drop the DSU-33, whose nose well its guidance group fills. A kind's `body` puts the kit it takes from its base on
  another case: `gbu12_plain` is the `gbu12` with every BLU-111 entry read from the `mk82`.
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
  strap with its clamp and release latch on the `fin` node; the `collar` sliding on the tube; four `strut_` pairs riding
  it; and four `blade_` nodes, each one pressed sheet (`pressed()`): a floor, two hollow walls that stand over the hub's
  fingers and two wings alike, with the 25 deg wedge on the wing toward increasing roll and, on the top one, the arming
  wire's box, its origin on its pin. All run on the `open` drive, 0 shut to 1 open: the blades turn in proportion to the cited angle, the collar and struts
  as the linkage solves them (`linkage()`). Its bakes are made open, where what only an open tail shows is seen. A
  `cone` with a `drum` is the inflatable retarder's (`drum()`): its screws, hatch, straps, open pipe and pad on the `fin`
  node; its `ballute` (`ballute()`) the packed lid and the nylon ballute on nodes of their own, the lid sliding aft and
  the ballute growing from the drum's mouth on the `open` drive. The ballute is built, baked and painted full, clear of the
  bomb (`apart()`), and shrunk to `rest` of its size as it is exported, so a bomb nothing poses shows it packed; its
  joint's `scale` multiplies that. A
  fin with a `tail` is a guided kit's (`guided()`): its shroud and cone on their profile with the screws round the
  forward edge and the joint, the tube's dark `cap`, four bevelled fins with clamp plates, the umbilical connector's
  plate with a tab either side, block, connector and cap holder, its label, the `doors` cut into its skin and its small
  `holes`, all on the `fin` node; the layout's `end` cuts the case
  short at the shroud's edge, and its `strakes` add the strake kit to the body: round the nose (`strakes()`: two saddles
  with their windows and notches, one strake a side, two straps tightened by a T-bolt and tabs over them), or round the
  middle (`panels()`: a side panel folded into two strakes a side, the sheet over the top with the lugs and the switch
  through its cut-outs, the straps, latches and the bands under the belly). Each sheet is an outline of (station, roll)
  corners with its holes, laid off the skin and cut from a grid that follows both (`sheet()`). A kit whose connector
  stands on the case ahead of it has its housing on the strakes' sheet and a second cover aft. A layout with a `seeker`
  builds a laser kit's guidance group on the nose in place of the sensor (`seeker()`): the glass dome or the metal nose
  cone with its window, the ring on its gussets, the cone and body with a groove at each joint of its sections, the
  coloured control section, its dark `ports` where the layout gives them, the canards and their bosses, and the adapter seated on the case, its aft edge square; its
  `raceway` is the cable channel along the case's right side, its straps and the saddle that carries the umbilical's
  port (`raceway()`); a fin with `arms` is its wing group (`wings()`): the tube with its joint, ribs, doors and screws,
  a dark lining past its open end's lip, the GBU-10's flat aft plate in its two halves (`closed()`), four arms (`arm()`) each lofted in plan sections from its sharp leading edge
  through its nose and its thinning skins, the slot its wing folds into let in from its tip, and behind them, where the
  group has one, its aft casting's wedge, the pivots' covers and the latch release (`release()`) on the fin node, and four `wing_` nodes on the `open` drive, each turning about its pivot until
  the wings' tips stand the cited span apart.
  A guidance group with `enhanced` is the Enhanced Paveway's (`enhanced()`): the two antennas' round covers with their lids,
  the computer's panel and its screws, the cable's cover along the right side and the release switch on top; and a
  layout with a `hardback` has the cover over the top of the case (`hardback()`), lofted from its two edges and its crown at
  each station, the lugs standing through it, a flat for each sway brace, the dark slots beside its tongue and the connector at
  its tail.
  A layout with a `laser` is the laser JDAM's (`laser()`): the steel ring, the seeker's body, dome and flat window in
  place of the sensor, the cable's cover swept along the belly over the strake kit to a sheet bolted to the tail kit, its
  branch round the left side and the box it ends in over the kit's door, and the straps, each run over the cover (`belt()`), the strake kit's two as well.
  The JDAMs' fins, the Paveways' canards and wings are plates ground flat (`Ground`): every edge between two of their
  facets stays crisp, however little it turns, and a twisted facet is split along the diagonal that folds neither half.
  A layout with a `plug` has the solid ogive nose plug in the sensor's place (`plug()`), as the Air Force's JDAMs carry.
  Then the faces no view can see go
  (`../hidden.py`): the lugs' and switch's feet in the case, the sensor's neck and body in its well, the blades' roots in the
  cone.
- `paint.py`: the paint over the atlas's bakes, plain numpy and Pillow: the yellow bands round the nose and on its
  face, the stencils (each on the sides it names, `upward` lettering running round the body as the missiles'; beside words a
  marking may be a dot code or `bars` from its `seed`, a `filled` box or six-sided sign, or `strokes` and an `oval` drawn in lines),
  the coating's mottle and grain and its bumps as a normal map (a layout without `bumps` is smooth and builds none), the
  case's `wear` where a layout has its `specks` (`weathered()` draws it once on the skin unrolled: rust specks in
  clusters, thicker downward, brown stain, places rubbed pale and level, scrapes by the lugs, scuffs under straps; and
  the white ring, bands and stencils worn with it), how far a kit's flat paint shows handling (`handled`, 0 to 1), the
  lettering on canards and arms (`plates`) and on a guidance group (`groups`), on
  the sensor's radome the disc at its tip and the screw heads in its bosses' pockets, and on a fin's cone what the
  layout's `tail` gives it: its joints, covers, holes or screws, a tape round it, a label and lettering of its own; and
  the ballute's hems and stitching (`cloth`, `sewn()`).
  With each texel's colour it gives its roughness and metalness: its finish's, and those of the tape, label and screw
  heads painted on it. The colour never carries the bake's shade: the surface map does, and the engine dims the sky's
  light by it.
- `check.py`: the facts check, each cited size measured back off the build, every fact measured or exempt with its
  reason; the paint's (every material's shade, roughness and metalness in one map, each finish's as the facts give
  them, its colour no darker where the shade is deep), left out with `--draft` for a build that has none;
  `layers()`, that no face lies on another turned the same way, where both would bake black (ends that meet stand a
  few hundredths of an inch off each other); `strips()`, that no island of the atlas is too thin to hold paint of its
  own, `smeared()`, that no face lies on it nearer edge-on than flat, and `../islands.py` `doubled()`, that no two
  places wear the same paint; `lettering()`, that the
  words on a kit lie on texels fine enough to read, and that each is in the finished paint; and `GUESSES`: each facts text that says it guessed, with what was guessed and why no source served.
- `seen.py`: which parts of a build show anyone the back of a face, wherever its moving parts stand and whatever stays with
  the jet gone, down a slit a third of a millimetre wide.
- `pack.py`: a checked build made ready for the game, for the rockets, racks and targeting pods too (Pack, below).

## Build

    blender -b --factory-startup --python-exit-code 1 -P build.py -- BOMB OUT.glb OUT.json [--draft] [--cache DIR] [--bakes BAKES.npz] [--facts FILE] [--whole]
    python3 -I check.py BOMB OUT.glb OUT.json [--draft]      (BOMB: blu111, bsu86, gbu38, gbu12, blu110, gbu32, gbu16, blu117, gbu31, gbu10, gbu54, paveway4, mk82, mk84, bsu49, or gbu12, gbu38, gbu54, gbu10 or gbu31 with _plain)

The build paints an atlas (`layout.atlas` texels a side): every part's UVs unique, the case's and cone's skins
unrolled in pieces, all laid out at the case's own scale (`DENSITY`, and a layout's own `density`, sets a finish coarser, and the
faces under a kit's lettering, cut out by `lettered()`, are `LETTERED` times as fine), a sheet's edge
thinner than two texels stretched across until it holds some (`stretched()`), Cycles' bakes of ambient occlusion, normals, each material's colour, each texel's place and
part, and `paint.py` over them (its wear takes some 20 s a bomb, a minute at 2,000 lb), the occlusion first cleared of the black line the
bake leaves round each fitting's foot and of its grain (`../shading.py`), saved as JPEG, the surface map as PNG without
loss: the colour, a surface map of the occlusion, roughness and metalness (red, green and blue, as glTF packs them) and a normal map of the coating's bumps. At 2048 it peaks near
2.1 GB: run it through `claude/scripts/heavy.py 3 -- ...`; at the BLU-117's 2560, its kits' too, near 3.2: `4`.
`--draft` leaves the atlas out; `--cache DIR` keeps the UVs and bakes between builds (`../cache.py`) under a key of everything they come from, and a build that takes them
from there makes the same model a cold build makes, byte for byte; `--bakes` keeps the bakes for a look at the
paint without Blender; `--facts FILE` builds from another facts file; `--whole` keeps the hidden faces, every part
a closed solid, for `test_build.py`'s probes.

The frame: x forward along the bomb, y up toward its lugs, z to its right, metres, origin on the axis at the
centre of gravity. The points file gives `length`, `diameter`, `nose` (the sensor's tip), `tail` (the fin's end),
`gravity`, `mount` (the case's top midway between the lugs) and `lugs`; a retarding tail's also `open.area`, its
open blades' and struts', or full ballute's, frontal area outside the case (m²), which the world's open drag is reckoned from (`battle`
`bomb.go`, tested against this file in `aircraft/fa18c` `points_test.go`).

## Pack

    python3 -B pack.py OUT.glb OUT.json ../../web/src/assets/BOMB-new.glb

The last step on a build of a bomb, rocket, pod or rack, after its checks, which find parts by their finishes' names: each
part's finishes are joined so that it draws in one call (a targeting pod's glass keeps its name, by which the game knows it), a part drawn on its back only where that shows, the pictures put
in KTX2 (a quarter of the memory on the graphics card) and the geometry compressed. Every face of the build is kept:
those nobody sees are 1 to 12% of a model, cost nothing that can be measured, and a search for them that misses a slit
leaves the sky showing through it. It then holds the packed file to the build, triangle by triangle and picture by picture, and fails on any
difference. It puts the points file beside the packed one, with the `stages` measured into the last one there (below).
Keep the build (`references/research/whole/`): the checks and the distant models read it.

## Distant model

    python3 -B ../far.py BOMB OUT.glb OUT.json references/BOMB-far.glb
    ~/bin/bwrap-build ../gltfpack-native -i references/BOMB-far.glb -o ../../web/src/assets/BOMB-far-new.glb -cc -kn
    python3 /home/alistair/mochi/claude/scripts/air/stagemeasure.py --write rounds=BOMB,BOMB_open

Also for a rocket, pod or rack, after each change to its shape or paint. `../far.py` makes the model the game draws from
the size on screen where nobody can tell the two apart, in one call of 160 to 8,500 triangles with its colours in them,
and fails on one whose outline, colours or closed surface stray from the build's from any of 18 sides. A kind whose tail
or wings open has a second shape in the same file, `BOMB_open`. A rocket pod has every rocket in it in its first shape,
from the rocket's build beside its own, and none in its `_open`; part used, it is drawn in full. One whose
rockets show in their tubes (`BANDS`) draws each as a round body, cut where its outline or its paint changes. With the client built and instance 2 up,
`stagemeasure.py` finds that size in the game and writes it into the installed points file (`stages.far`, and
`stages.open` for the open shape); a kind without one is drawn in full at any distance. Its kinds are listed in
the script. Build the client again for the game to take it.

## Tests

    python3 -I test_measure.py
    python3 -I test_check.py
    python3 -I test_paint.py
    python3 -I ../test_far.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 2 -- timeout 600 python3 -B test_pack.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 3 -- timeout 3600 python3 -I test_build.py

`test_build.py` builds the BLU-111 with Blender and probes its lugs, switch, sensor and blades by the winding number
of a draft built `--whole`, that every closed island faces outward, that the shipped build keeps no face no view can
see (the whole draft shows the check finding them), the retarding and inflatable tails and the kits by probes of their
own, that two builds make the same bytes, that no slit shows the back of a face (`seen.py`), its paint through the
case's own UVs, and the atlas's cache on builds at a 512 atlas.
