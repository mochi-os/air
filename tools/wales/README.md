# HMS Prince of Wales (R09)

Our own model of the Royal Navy carrier HMS Prince of Wales as on Operation Firecrest, 2026, built from cited sources and photos
(`claude/plans/air-wales.md`, which holds the design and the contract). The flat deck's lines are good to 0.03 m, her deck's outline to 0.1 m,
the ski jump's height to 0.05 m, the islands to 0.05-0.25 m and the hull above the water to 0.05-0.25 m. Under the water her bow, back to 80 m,
is good to 0.5 m; at the stern her brackets, rudders and hull are her sister's, from the builders' photos, to about 0.5 m; between the two, and
in where her fins stand, she is a guess.

## Sources

`references.json` lists every source with its licence and use (`trace`, `facts`, `measure` or `look`). `facts.json` holds what sources state
about her, each figure with its source and words, and every number the build uses, under `layout`; `layout.notes` says for each part what it
was measured on, how closely, and what in it is guessed.
`check.GUESSES` lists each guess with its reason; `test_check.py` fails on one not listed.

The photos, film frames, camera solves and the scripts that write `layout` stay in `references/`, out of git. Edit the scripts in
`references/research/layout/` and run its `write.py`, not `layout` itself.

Places were measured in the deck's own marks: s, metres aft of the runway figures' zero, w, metres to starboard of the runway's middle, and h,
metres above the flat deck. `references/research/layout/frame.py` turns them into the ship's frame (x forward, y up from the water, z
starboard).

## Build

```
python3 -B build.py OUT.glb OUT.json [--draft] [--cache FOLDER]                              # through claude/scripts/heavy.py; --draft paints at half size, unshaded
python3 -B check.py MODEL.glb POINTS.json [CHECK ...]
python3 -B test_check.py [MODEL.glb POINTS.json]                                             # without a model, only the facts
python3 -I overlaps.py OUT.glb OUT.json                                                      # nothing drawn through the face in front; through heavy.py
blender -b --factory-startup --python-exit-code 1 -P ../sweep.py -- OUT.glb OUT.json SWEEP.json   # what the guns, radars and lifts meet as they move; through remote.py
python3 -I pack.py OUT.glb OUT.json GAME.glb [--work DIR]                                    # and far.py the same way; through heavy.py
python3 -I look.py PHOTO OUT.jpg [--box X0,Y0,X1,Y1] [--width N] [--solid | --beside | --lines]   # her shape over or beside a photo, through its camera
python3 -I look.py --from X,Y,Z --at X,Y,Z OUT.jpg [--field DEGREES]                         # her shape from a place in the ship's frame
```

- **`shape.py`** - every vertex, in plain Python from `facts.json`: the hull's fair surface, the ramp, the plated solids, openings cut as
  recesses, rails, nets and pipes, each part on the node it moves with. A plate whose measured corners do not lie in one plane is cut into
  a grid between its own edges and shaded as one (`eased`), unless its entry says `folded`: the photos show the fold. A plate over 10 m2 is cut from a fold of half
  a degree, a smaller one from two (`shows`): across a whole wall a slight fold is a line from corner to corner. **`arms.py`** - the three guns: the Type 45's
  own mount, on her own table, trunk and locker (`layout.stand`).
- **`atlas.py`** - which sheet each part wears (`deck`, `hull`, `sides`, `island`, `fittings`, `gear`) and how it is laid there; the deck is
  one straight-down map, 35 mm a texel. It also takes out the faces no side sees, straight below included,
  as she lists and sinks, and cuts a large face that is mostly hidden down to the pieces
  that show (`trimmed`). After each, depth pictures of what is kept and what went put back whatever would leave a hole (`bare`):
  a strip thinner than the points looked at stand apart. Paints far apart in tone are packed 32 texels apart (`FAMILIES`), as a sheet drawn small
  mixes neighbours. **`parted.py`** - moves two fittings' faces in one plane apart by the few millimetres the game's camera needs,
  once the faces no side sees are gone: a block's hidden foot moved off its neighbour's lifts its walls off what it stands on (`build.settled`).
  **`build.py`** leaves out a relief picture that is flat all over (`smoothed`), and gives each 16-texel square of a sheet that no part
  covers one colour (`blocked`): the blends that fill the blanks took 2.7 MB of the packed model. Surface pictures are kept at JPEG quality 100,
  since at 96 a bare metal's metalness was up to 20 levels in 255 off.
- **`paint.py`** - each finish's colour, roughness and wear, the plating's seams, the name, badge and draught marks, and the deck's markings.
- **`photos.json`** - the points the photos fix on her, solved together, with each one's uncertainty; `check.py photos` holds the built ship to them,
  within 0.3 m.
- **`points.py`** - the ship file the engine and the server read: the ramp's curve, the takeoff lane, landing spots, the rolling landing and
  its lights, lifts, mounts with the bearings and elevations they can fire at, damage regions (each gun and each radar one of its own), joints.
- **`pack.py`** and **`far.py`** - the build packed for the game, and the model drawn in place of all but her flight deck once she is small on screen,
  by the Fujian's and the Ford's tools (`../fujian/`, `../ford/far.py`). Pack first: the distant model lays its paints in the order the game draws the packed one's. Her finely encoded pictures are packed at texswap's quality 3 (the 27th build: 40 MB instead of 48), with
  nothing to see beside the build, enlarged; at quality 6 (4.8 MB more on the 49th) the shade's few texels more than 40 of 255 off, 3,800 at most on a sheet, nearly all go, but
  the four worst places, judged on the sheets enlarged and not on the ship, differ by nothing that would show (the worst, a dashed line on the hull's, lies between its islands); ETC1S, as on the Ford's deck, smears her stripes and shifts the browns, and left faint yellow squares on her side plates. `far.py` colours each corner by the mean
  paint of the triangles it joins; by the paint at the corner alone her lifts came out yellow all over (`test_far.py`). Her occlusion goes
  beside the colours, in their fourth value, and the engine takes it off the sky's light alone (`ship_occlude`), as it does the full model's: baked into the colours at any
  strength it left her shaded sides too light or her sunlit ones too dark, and that, not the thinning, showed when the two models changed places. It reads
  her sheets at half size, which keeps it under 2 GB. Where it swaps in is measured in the game (`claude/scripts/air/stagemeasure.py --write carrier=wales`), again
  after either model changes. `../rafale/land.py wales GAME.glb OUT.json` puts a build where the game loads it and keeps the size measured before; then run
  `claude/scripts/air/ships.py` for the server's copy.
- **`check.py`** - the built model against `facts.json` and the ship file; **`test_check.py`** - each check failing on a model broken in the
  way it is there to catch. `check.py bleed` holds the sheets to their own paints at an eighth of their size, and `check.py shaded` the hull under the
  water to one smooth curve. `check.py below` turns her propellers, rudders and fins: each the way its drive says, close under
  what carries it and through nothing. `check.py manned` holds the six machine guns to their published lengths, each on its sill with a clear line ahead and the plate before it cut down, and
  the walks' floors to their measured height, round the stern right in to the wall under the deck's edge. `check.py backs` looks for holes, in four processes: a wall's back that is nearest to the eye, from 232 directions that the removal of
  hidden faces (`atlas.hidden`) does not look from, since from its own a hole shows only walls it kept. `check.py open` lets water in from outside, in cells of
  0.25 m, on the whole shape (`shape.py`, before hidden faces go), and fails where it stands out of sight of every way out: a wall never built (the 32nd
  build: 1,400 m3 by a slot 0.75 m wide). The tests take
  twelve directions. `check.py edges` looks at both corners of her after face and along its foot from 18 ways, and fails where anything but the two plates
  shows between them (a bracket on the side wall seen past the corner is outside both): `corners` looks from dead astern alone, and passed a wall ending 55 mm short, which was a dark line from beside. `check.py seams` fails where a
  plate's corner lies part way along another's edge and nothing closes the two, where single dark points showed: the build's last step before writing (`sewn`, by `../seams.py`) gives such an edge the corner, or fills the sliver between. Then it draws in by 2 mm each plate that ends exactly on another's face (`../tuck.py`), or its edge shows through the face as a dotted line, as it did along the foot of the port bow coaming; `check.py ends` counts what is left. **`overlaps.py`** - the Ford's check for faces too close behind others for the depth buffer (`../ford/stacks.py`), which counts
  but doesn't fail a place under 0.1 m whose two faces lie in one plane and one colour.

A wall shut in close behind another counts as seen (`sheets.seen` looks at 6 cm a pixel) and keeps its place on the sheets, black. It takes the shade of the plate beside
it (`build.lifted`): packed in blocks of four by four texels, that black showed on the plate as a dark line up her stern's corner and soft patches beside it.

Shared with the other ships, one folder up: `sheets.py` (gathering, hidden faces, laying out, writing the glTF file), `occlude.py` (the shading,
traced in Blender), `brush.py` (painting), `firing.py` (lines of fire and sections), `shipcheck.py` (the checks any ship takes). The shape's
solids and plates come from the shared `../plating.py`. `seams.py` cuts plates so that they meet corner to corner; `tuck.py` ends a plate just behind the face it meets.
