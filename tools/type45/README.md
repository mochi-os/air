# HMS Defender (D36)

Our own model of the Royal Navy's Type 45 destroyer HMS Defender, as she returns from refit in 2027, with the
24-cell Sea Ceptor silo ahead of her Sylver launcher (`claude/plans/air-type45.md`). Metres; x forward, y up,
z starboard; origin on the centreline at the waterline, midway along her length.

## Sources

```
python3 -I fetch.py [ID ...]   # checks each reference in references/ (ignored by git) by hash, and fetches the missing
```

- **`references.json`** - every source with its licence and its use: `trace` (published by the navy, the ministry or
  the builder: used completely), `facts` (its facts are cited), `measure` (other photos: the ship's shape is read off
  them through a solved camera, the picture itself never used or published) and `look`. An entry with an `address`
  and no `url` is kept by hand, since its site refuses a plain request.
- **`facts.json`** - every number the build uses. Cited ones carry their source; those under `layout` say in their
  `note` which photos they were read from, how closely, and what is guessed. No drawing of the class is public, so
  nearly all of her is measured from photos, on a scale set by the published 152.4 m length. What the refit changes
  is read from photos of it, and guessed where none shows it. Every guess is entered in `check.GUESSES`.
- **`photos.json`** - eleven photos and the marks on them, for the photo match.

## Build

```
python3 build.py OUT.glb OUT.json [--draft] [--cache DIR]    # through claude/scripts/heavy.py
```

The shape, its sheets and its paint are worked out in numpy. Blender only traces the occlusion, which `--draft`
leaves out, with the sheets at half size. `--cache` keeps the shape and the occlusion between builds, by a hash of
all they are made from. Before the occlusion is traced, every sheet is
painted once at 512 texels, so that a slip in the painter shows in a minute and not after the bake.

The shading is settled on whole faces, the hull's on its skin before any opening is cut, and carried along every cut
the sheets' grid makes. A corner added by a cut would otherwise take its flat face's normal and show as a facet.
A plate's rounded corners shade as curves by themselves (`shape.arcs`); a side meant to read as flat has to turn 40
degrees or more, or be laid with `lathe(..., smooth=False)`, as the gun directors' ten-sided barrels are.

- **`shape.py`, `kit.py`** - solids and plates; and the fittings used in more than one place.
- **`ship.py`** - the hull, the decks and the houses; the hull's lines, which everything else is placed on.
- **`below.py`** - what she carries under water: bilge keels, skeg and shaft brackets, which stand still, and her propellers
  with their shafts, rudders and fins, which turn; their joints too. Each rudder's and fin's root is cut to clear the
  plating however far it turns.
- **`walls.py`, `houses.py`** - the walls by name, and what is fixed to them and on the roofs.
- **`foredeck.py`, `fore.py`** - the breakwater, both silos and the deck's gear; the bow, its anchors and rails.
- **`masts.py`** - the bridge's roof and front, the foremast, its yards, radars' shelves and satellite domes.
- **`aft.py`** - the hangar and its door, the flight deck's edge and nets, the stern.
- **`arms.py`** - the 4.5 inch gun, the 30 mm guns, the Phalanxes, the gun directors and the radars that turn,
  Sampson's ball among them.
  `mounts()` gives their pivots, trunnions and muzzles.
  The Phalanx's shape is the Ford's, read from `../ford/arms.py` and `../ford/facts.json` as she is built.
- **`parts.py`** - the nodes of the model, each on its hinge.
- **`thin.py`** - the clean-up, before the sheets are laid: leaves out the faces nobody can see however her mounts, radars,
  hangar door, lids and caps stand (`../shown.py`), then lays the rest in fewer triangles for the same shape
  (`../fewer.py`). The simplifier, asked to move no surface by more than 2 mm, moved some by 18 (thin wires, domes, plating at the bow): so
  Blender measures what it moved, and any connected piece that went further than 4 mm (1 mm for glass, badges and rails) is done
  again, asked for less, and at last left alone.
- **`atlas.py`** - lays the triangles on five sheets (`hull`, `deck`, `house`, `fittings` at 4096 texels, `mounts` at 2048). A face is painted
  on every texel it touches, so that a strip thinner than a texel is painted all along; the bake reaches only the texels
  whose middles lie on a face, and `lent()` gives the rest their neighbours' occlusion. `settled()` then takes out the
  bake's noise, island by island. The surface maps are saved as PNG: JPEG spread the bronze's one metalness over 40 levels.
  `build.py` gives the gaps between the pieces the paint nearest them (`../sheets.py`, `filled()`), or their colour would
  come into her edges as she is drawn smaller.
  Last of all it gives every plate's edge the corners that lie along it (`../seams.py`, `sewn()`), or what is behind shows
  through the seam as single dark points. Then it draws in by 2 mm each plate that ends exactly on another's face
  (`../tuck.py`), or its edge shows through the face as a dotted line.
- **`paint.py`** - each sheet's colour, roughness and relief: the greys, the deck's lines, the numbers, the crest,
  the plating's seams, the rust and the wear.
- **`occlude.py`** - how much sky each texel sees, kept in the surface map and never in the paint. It bakes a band of rows at a time: Cycles holds about 190 bytes a texel.
- **`points.py`** - the points file (`claude/plans/air-defences.md`): mounts, directors, radars, cells, lines of
  fire, damage regions, lights and joints, the hangar door's folding among them.
- **`look.py`** - draws the shape without building it, or its edges over a photo.

## Checks

```
python3 -I check.py OUT.glb OUT.json [NAME ...]                                          # the model and its points file
python3 -I test_check.py [OUT.glb OUT.json]                                              # each check fails on a ship broken its way
python3 -I landmarks.py OUT.glb FEATURES.json
python3 -I ../verify/photos.py photos.json OUT.glb OUT.json FEATURES.json --check        # the photo match
python3 -I ../ford/stacks.py OUT.glb OUT.json                                            # faces too close to tell apart in the game
python3 -B lost.py OUT.glb                                                              # whether the clean-up took anything that shows
blender -b --factory-startup --python-exit-code 1 -P ../sweep.py -- OUT.glb OUT.json SWEEP.json    # what each moving part meets on its way
```

- **`check.py`** - the names and hinges, a sound mesh, no face in another's own plane over it where it can be seen (each
  shuts the other from the sky, and the paint bakes one black: `../ford/stacks.py` finds them) nor laid twice, no plate's corner part way along
  another's edge, the cited sizes measured back off the built triangles, her
  bow's outline under the water against four photos of her sisters out of it (their cameras and marks are
  `layout.below.seen` in `facts.json`), muzzles in their barrels, lines of fire clear of the ship, every mount,
  director and radar turned through its whole travel without meeting it, each one's tilting half through its own
  against the turntable that carries it, cells and lids, each cell and exhaust open to its foot and walled all the way down once its
  lid is off, the hangar door's folding,
  her propellers driving the water aft on shafts that run true in their brackets, her rudders and fins turning the way their drives say,
  the bronze's one metalness, and the damage regions: her plating lies inside them, and no face of theirs stands over
  1.4 m from her.
- **`test_check.py`** - breaks a copy of the ship one way at a time and expects the check to say so. Without a model it
  runs only the tests on the scripts: pieces that meet share their corners, the breakwater's lengths are flat, no
  fitting stands in the place of another of its kind, each side of her outline is read by itself, and paint drawn small
  keeps its colour.
- **`landmarks.py`** - where the build puts each corner, dome and mark that the photos were marked at. One the
  plating does not reach fails.
- **`lost.py`** - casts lines a few centimetres apart at the shape before the clean-up and at the built model, from all
  round in three poses, and fails where one meets the first and not the second, or where one passes a face's back and
  so sees through her. Then measures how far each part's faces lie from the shape before, which the lines step over on a wire, and
  fails over 4 mm.
- **`../sweep.py`** - turns every moving part as the viewer's Motion button does. Two pairs meet farther from their axis
  than at rest, neither a fault: each 30 mm mount's tilting half against its own turning half (0.36 m, 0.31 at rest).
- The photo match solves the cameras from the marks alone, then holds each landmark to where the photos put it.

## Into the game

```
python3 -I pack.py OUT.glb OUT.json GAME.glb          # merged, compressed, then decoded and compared
python3 -I far.py OUT.glb OUT.json FAR.glb            # the distant model
```

Both run here through `heavy.py`, or on a build machine through `remote.py`, sent a copy of `apps/air/tools`, `web/src/assets/ford.json`
and three.js's `libs`. `far.py` paints for the size `stagemeasure.py` last measured her swap at, which it keeps in her points file as
`stages`. A new build's points file has none: measure her again. It leaves out the insides of the launch cells, which stay under
their lids from afar, with a sheet beneath each block of them for where the simplifier takes a lid away (`fallen()` looks down each),
and keeps 2% of the triangles: at 15,000 she stood in unseen up to the same size as at 95,000 (2026-12-26).

`pack.py` keeps every picture as UASTC: ETC1S left squares on the flat paint of her fittings and mounts, up to 10 of 255 yellower or bluer
than the build's. It keeps them at 6 of the encoder's 10: at 3 the shade along one deck edge came out in ticks.

Run both from inside `apps/air`: the build sandbox writes only to the project it is started in.
