# Missiles

Our own AIM-9M, AIM-120C and AIM-9X (claude/plans/air-fa18c.md #9, claude/plans/air-f35.md), built as Blender scripts from cited facts and photo
measurements. Each is its own file with its own points file, so another aircraft can carry it later. The F/A-18C's
own launchers, racks and pylons are part of `fa18c.glb` (../fa18c), not these.

## Files

- `references.json`: the sources and their tiers (`trace`, `facts`, `look`), fetched by `../fa18c/fetch.py
  --catalogue references.json` into `references/` (ignored), each checked by its hash. The NAVAIR pages are live and
  local-only.
- `facts.json`: every cited size (length, diameter, span, the AIM-120's centre of gravity) and `layout`, what the
  photos measure: the body's profile, each fin's planform, the rollerons, lugs, bands and the mount, and the
  bare-metal `finishes`: each part's colour measured against the paint in the same photo, and their sheen (the
  game's loader keeps it for these names, `model.ts` `SHEEN`).
- `photos.json`: the single photos of each missile and their marks, which `measure.py` reads.
- `measure.py`: reads a photo's marks as stations (inches aft of the nose) and distances off the axis. The axis and
  the scale across it come from the body's outline in pairs and its cited diameter; the stations through a pinhole's
  projective map, scaled by the nose and tail, by a launcher of cited length beside the body (`"scale"`), or by the
  width alone when the body lies across the line of sight; a photo without the nose or tail takes its origin from a
  mark of known station (`"anchor"`). A photo square to the body is `"level"`: its widths change only where the
  body's sections do (the AIM-120's armament section is 2% wider), so the scale across is held constant; a slope
  fitted to such a step reads as perspective and skews the stations mid-body by inches. A photo at a slant
  `"pin"`s its perspective instead, with a mark of known station (a joint ring) besides the nose and tail. A `tail` mark is the end's aftmost outline point, moved back to the end's
  centre by how far the body is seen off its side. A photo well off the side is `"oblique"` (a body with nothing of
  known length along it is left out) and lists in `"planform"` the bodies whose fins span square to the line of
  sight; the others' fins stay out of the medians. Average a round's opposite fins: a pair rolled off square reads
  its tips apart along the axis in opposite senses (the AIM-120's wings, 3-5 in). A part seen close up with no axis in frame
  (a wing's trailing corner) is read on its own plane: the photo's `"plane"` names the part, its four corners
  marked in the photo fit a projective map onto the part's planform, and marks along its edges check the map
  (four corners fit any quadrilateral exactly, so a misplaced one shows only there).
- `build.py`: the model and its points file. Besides the body, wings and fins: `fittings`, each one of a side
  profile extruded to a width at a roll (a hook's stem, the harness cover), an outline on the body's surface as
  (station, roll) (wing fittings, fin-shaft sockets), a cross-section along the body (the forward hook's railed
  flange), a loft of cross-sections that change along it (an air intake's fairing), a box with its top corners rounded seen from the side (the C-hangers), a level plate with rounded
  corners and holes (the aft shoe's flange) or a round post, stood at several `rolls` round the body, mirrored to the other side where the missile is
  symmetric, and `bevel`led where the part is machined; a rolleron's flap, bearing bracket, tip block and toothed
  wheel; a nozzle's liner recessed in the aft face. A fitting laid along the body (`"cut": true`, the harness
  cover) cuts the body's skin just inside its sides and ends, so the skin under it is whole faces. Then the faces
  no view can see go (`../hidden.py`): inside or against another part that moves with them, such as the fittings'
  feet sunk in the body, the fixed wings' roots and the skin under the harness cover; a movable fin's root stays,
  since turned it stands off the body. A fitting behind the seeker's glass is marked `"glazed": true`: it is a
  node of its own (`seeker`), kept whole, and the sky's shading reaches it through the glass. A round's `sides` gives its
  body another count of flat sides than 24 (the Maverick, twice as thick, has 48). Its `ramp` lets a flush intake's
  floor into the skin (the Harpoon's), rows of station, half its width in degrees and depth; a wing's `section.tip` thins it
  to the thickness given at its tip. `"even": true` lays the whole atlas
  at one scale: without it a skin whose rings lie far apart is one island the body's whole length, and the fins and
  fittings come out about a third as fine as the body, or less.
- `paint.py`: the paint over the atlas's bakes, plain numpy and Pillow: the joints, screw rows, stencils, placards,
  symbols, covers and ports of `layout.markings`, each given for the left side as (station, arc round the surface
  from the side's middle) and painted on the right mirrored, its lettering upright with the lugs up, reading aft on
  the left and forward on the right (`inverted`: read with the lugs down, as crews see it on a stand; `upward`: read up round the body, or down it with
  `downward` as well), and `plates` on
  the flat faces of fittings and fins, each given as (station, inches across); and `layout.wear`'s light service wear (a round's own `wear` entry replaces any of its shares): each section's own shade, a mottle
  and a fine grain at the spreads the photos measure, grime by the joints and lugs, smudges round the lifting
  points, scuffs, the wings' and fins' leading edges and tips worn toward bare metal, faded stencils. A stencil's or
  plate's `stencil` breaks its closed letters down the middle as a spray stencil's bridges do (their width as a share
  of the letters' size) and `spacing` stands them further apart, a plate's `turn` tilts it to lie along a swept edge, `smooth` averages every
  marking over a texel's width, so that a line finer than one fades rather than break into dashes, and a screw row's `head` gives its screws
  a colour of their own inside a dark rim. `bands` paint the body between two stations in any finish, and a fin's
  `paint` names its own.
- The surface map, for a round whose layout has `surface`: a second image worn by every material but the glass, its red
  the ambient occlusion, its green the roughness, its blue the metalness. `finishes` gives each material's
  [roughness, metalness], and the build refuses a material left out; `bare` is the metal's where the paint is worn off
  the fins' edges, and `mottle` how far the paint's roughness wanders. The colour then carries no shading of its own. A
  round without `surface` is built as before, its occlusion in its colour.
- `check.py`: the facts check, each cited size measured back off the build.

## Build

    blender -b --factory-startup --python-exit-code 1 -P build.py -- aim9m OUT.glb OUT.json [--draft] [--bakes BAKES.npz] [--cache DIR]
    python3 -I check.py aim9m OUT.glb OUT.json

The build paints an atlas (`layout.atlas` texels a side, the base colour of every material but the glass): the
body's skin unrolled in pieces between its joints and the fins' rolls, every other part projected flat, then
Cycles' bakes of ambient occlusion, normals, and by emission each material's colour, each texel's place and the part
it lies on, each island's carried on up to 16 texels round it (`paint.spread()`: Blender's own margin runs over the faces of
islands lying closer than that), its places running on past its edge (`paint.onward()`) so that a joint's line lying on a
cut of the sheet is painted whole; an island or bevel thinner than 2.3 texels is stretched across to that, or it could
hold no texel's middle and wear the paint between the islands (`packed()`), a ramp's floor lies apart from the skin
beside it, and a hooked rail's two lips, which the projection lays one on the other, lie apart (`../islands.py`
`unfolded()`, which the bombs', racks', rockets', pods' and Maverick launchers' builds call too). One fault is left: a
strip ending in a point narrower than a texel for more than those 16 (a ramp's side wall, where it deepens over inches)
reads another place's paint at the point. The AIM-9M, AIM-120C, AIM-9X, Harpoon and Mavericks have none. Over the bakes comes `paint.py`, a texel where one finish of the body meets the next sharing
both by how much of it each covers (`paint.edged()`), saved as JPEG (quality 90, full colour resolution: a quarter of PNG's size,
the mottle and grain being what PNG compresses worst). That takes one to four minutes; `--draft` leaves it out, and `--bakes` keeps the
bakes for a look at the paint without Blender. `--cache DIR` keeps the atlas's UVs and bakes between builds (`../cache.py`),
under a key of every part's faces, what the unwrap lays the body's skin by, the colours and part indices baked, and the code:
a build whose parts are unchanged takes them from there (the AIM-9M in 4 s instead of 26, the AIM-120C in 45 instead of 150, most
of it `paint.py`'s), and makes the model a cold build makes, byte for byte. `--facts FILE` builds from another facts file. `--whole` keeps the hidden faces, every part a closed solid, for
`test_build.py`'s probes.

Run Blender under `systemd-run --user --scope --slice=probe.slice -p MemoryMax=6G -p MemorySwapMax=0`. The frame:
x forward along the missile, y up toward its lugs, z to its right, metres, origin on the axis at the centre of gravity.
The points file gives `nose`, `exit`, `gravity`, `mount` (the top of the body at the station its launcher seats) and
`lugs`; the joints are the movable fins (`control`) and the rollerons (`rolleron`).

Copy `OUT.glb` and `OUT.json` to `../../web/src/assets/<missile>.glb` and `.json`. A committed copy adds the whole
file to the public repository's history every time.

Last of all, pack the pictures for the graphics card, which changes nothing else in the file:

    python3 -B ../texswap.py OUT.glb PACKED.glb uastc "" 3

Keep `OUT.glb`: `../fa18c/stages.py` reads its pictures for the rounds' distant models and cannot read packed ones.

## Tests

    python3 -I test_measure.py
    python3 -I test_check.py
    python3 -I test_paint.py
    python3 -I test_build.py

`test_build.py` builds the AIM-120C with Blender (run it under the memory cap above) and probes its hooks, points
the layout makes solid and points it leaves empty, by the winding number of a draft built `--whole` (the shipped
build leaves the solids open where they meet); its paint, by the atlas the body's own UVs show where the markings
and joints are; and that the shipped build keeps no face no view can see, which the whole draft shows the check
finding; and, on the AIM-9M's sheet too, that every lookup reads the place it looks at, that no fitting reads the
plain paint between the islands, that a band's edge lies at its station on every piece of the sheet, and that a
joint's line is whole where the sheet is cut. `../test_hidden.py` tests the hidden-face test itself on boxes, in Blender:

    blender -b --factory-startup --python-exit-code 1 -P ../test_hidden.py
