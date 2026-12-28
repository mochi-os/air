# Type 055 destroyer

Our own model of the Chinese Type 055 destroyer, second batch: Zhuhai, hull 183, as opened to the public in
December 2026, and Anqing, hull 110, and Dongguan, hull 109, each by another marks sheet (`claude/plans/air-type055.md`). The first batch has
other bridge windows and a stepped gun house. Metres; x forward, y up, z starboard; origin on the
centreline at the waterline, midway along her length.

## Sources

```
python3 -I fetch.py [ID ...]   # checks each reference in references/ (ignored by git) by hash, and fetches the missing
```

- **`references.json`** - every source with its licence and its use: `trace` (published by the navy, the ministry
  or state media: used completely), `facts` (its facts are cited) and `measure` (other photos: the ship's shape is
  read off them through a solved camera, the picture itself never used or published). An entry with an `address`
  and no `url` is kept by hand, since its site refuses a plain request.
- **`facts.json`** - every number the build uses. Cited ones carry their source; those under `layout` say in their
  `note` which photos they were read from, how closely, and what is guessed. No drawing of the class is public, so
  nearly all of her is measured from photos, on a scale set by the published 180 m length and proved by her own
  draught figures. Every guess is entered in `check.GUESSES`.
- **`photos.json`** - nineteen photos and the marks on them, for the photo match.

## Build

```
python3 build.py OUT.glb OUT.json [--draft] [--cache DIR]    # through claude/scripts/remote.py
python3 -I pack.py OUT.glb OUT.json GAME.glb                 # for the game: fewer calls, KTX2 images, compressed
python3 -I far.py OUT.glb OUT.json FAR.glb                   # what is drawn once she is small on screen
```

The shape, its sheets and its paint are worked out in numpy. Blender only traces the occlusion, which `--draft`
leaves out, with the sheets at half size. `pack.py` also carries into `OUT.json` the size her distant model was last
measured to stand in at (`stages`): measure it again once a new build is served. `OUT.glb` wears Zhuhai's marks; `OUT-anqing.jpg`
and `OUT-dongguan.jpg` beside it are the marks sheet's colour for Anqing and Dongguan, which `pack.py` writes in KTX2 beside the packed
model (`pack.py --marks OUT.glb GAME.glb` does those alone). A further ship is an entry in `layout.ships` of `facts.json`. `--cache` keeps the shape and the occlusion between builds, by a hash of
all they are made from.

In the distant model everything under a shut launch-cell lid or behind a shut torpedo door wears that lid's or door's
colour (`far.py`, `shut()`): simplifying drops parts so small and thin, and what they hid would show pale or dark.

- **`shape.py`** - solids and plates: a face's own frame to build on, slabs, rings, lofts, tubes, sweeps.
- **`ship.py`** - the hull, the decks and the houses; the hull's lines, which everything else is placed on. The stem
  is a plate rolled round between two welds (`nose()`), the flare behind it a surface of its own up to the knuckle.
  `S.anchor()` stands each of the two anchors in its place; `fittings.bower()` is the one casting both are.
- **`below.py`** - what she carries under water: the bow dome, the bilge keels and the skeg; and what moves there, each a
  node on its own axis: the propellers with their shafts, the rudders and the stabiliser fins.
- **`fittings.py`** - what stands fixed on them: windows, radar faces, doors, louvres, aerials, rafts, rails, nets.
- **`arms.py`** - the 130 mm gun, the 30 mm gun, the HQ-10 launcher and the decoy launchers, each a part that
  trains and a part that elevates. `mounts()` gives their pivots, trunnions and muzzles.
- **`parts.py`** - the nodes of the model, each on its hinge.
- **`thin.py`** - the clean-up, before the sheets are laid: leaves out the faces nobody can see however her mounts, radars,
  doors and lids stand (`../shown.py`), then lays the rest in fewer triangles for the same shape, no surface moved by
  more than about 0.5 mm (`../fewer.py`).
- **`atlas.py`** - lays the triangles on six sheets: `hull`, `deck`, `house`, `fittings`, `mounts`, and `marks`,
  which holds what identifies the ship and nothing else does: the number on each bow and on the flight deck, and the
  cone her port anchor lies against, which each ship paints her own way.
- **`paint.py`** - each sheet's colour, roughness and relief: the greys, the deck's lines, the numbers, the
  welds and thicker plates of her side (each fitted to a photo laid flat on it), the dents, the rust and the wear.
- **`occlude.py`** - how much sky each texel sees, kept in the surface map and never in the paint. A sheet is
  traced a tile at a time, which holds the memory down; `atlas.settled()` takes out the noise so few rays leave.
  A texel of the hull, a deck or a house lying under or inside a part fixed over it is shut in and bakes black, and
  showed as dark points and a ragged edge round every door, frame and strip: `build.shaded()` gives it the shade of
  the open plating within 5 cm.
- **`../seams.py`** - the build's last step: gives every plate's edge the corners that lie along it, so that nothing behind
  shows between them.
- **`points.py`** - the points file (`claude/plans/air-defences.md`): mounts, radars, cells, lines of fire, damage
  regions, lights and joints.
- **`look.py`** - draws the shape without building it, or its edges over a photo.

## Checks

```
python3 -I check.py OUT.glb OUT.json [NAME ...]                                          # the model and its points file
python3 -I test_check.py [OUT.glb OUT.json]                                              # each check fails on a ship broken its way
python3 -I landmarks.py OUT.glb FEATURES.json
python3 -I ../verify/photos.py photos.json OUT.glb OUT.json FEATURES.json --check        # the photo match
python3 -I fights.py OUT.glb OUT.json                                                    # faces too close to tell apart in the game
python3 -B lost.py OUT.glb                                                               # whether the clean-up took anything that shows
python3 -B specks.py OUT.glb                                                             # lone dark points on her plating
```

- **`check.py`** - the checks any ship takes (`../shipcheck.py`: names and hinges, a sound mesh, muzzles in their
  barrels, lines of fire clear of the ship, damage regions), and her own: the cited sizes measured back off the
  built triangles, faces joined to the wrong corners, plates that do not meet corner to corner, the openings in her side, radar faces, cells and lids, every ship's marks
  whole on their own sheet, and that the propellers drive her ahead and the rudders and fins turn as their drives say.
- **`landmarks.py`** - where the build puts each corner, opening and mark that the photos were marked at. One the
  plating does not reach fails.
- **`lost.py`** - casts lines a few centimetres apart at the shape before the clean-up and at the built model, from all
  round in three poses, and fails where one meets the first and not the second.
- **`specks.py`** - draws her from 72 places and counts the lone dark points on her plating. What is left is meant to be
  dark: the joints round her doors, gratings, slots. It needs a painted build.
- The photo match solves the cameras from the marks alone, then holds each landmark to where the photos put it.

## Left out, and simplified

- What she wears only in harbour or for visitors: flags and banners, the gangway and its net, the barred panels
  between the bow's stanchions, fenders, mooring lines, notices, the temporary mount on the waist (openday-649).
- The dome house's top edge is as wide at its fore end as at its after one, and its upper weld is not drawn.
- Two stubs on the bridge wing's rim, a lifebuoy hung on a rail, the hoses and small lamps inside the forward
  hood's fore plate, the light patch inside the after funnel (openday-1644), a white disc a hand wide beside the
  starboard sight on the bridge's roof, a red dot on the casing's after face and a white stud on the hangar's after
  corner (openday-1413), a rod 12 cm long on the bow's plating (openday-1546) and the wedge under the 30 mm gun's
  shroud (openday-985) are left out, as is the white box on the gun platform's rail in openday-649, which no other
  photo has. Slotted lamps are drawn as the plain ones.
- Her doors are drawn shut, though several stood open for visitors.
- What no photo or source shows is guessed, each guess listed with its reason in `check.GUESSES`.
