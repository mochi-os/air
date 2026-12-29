# Airbus H125

Our own H125 (`claude/plans/air-h125.md`), built as Blender scripts from cited facts and photo measurements: the
current-production VFR helicopter (type certificate AS350 B3, Arriel 2D) with Garmin's G500H TXi, in red over white.
The shape comes from photos of three aircraft solved together with their cameras; the reference for fittings is serial
9238, as Airbus photographed it.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- PLAIN.glb OUT.json FEATURES.json [--draft]
python3 -I paint.py PLAIN.glb OUT.glb --points OUT.json --cockpit COCKPIT.glb [--draft] [--skin TEXELS] [--parts TEXELS] [--cache DIR] [--scratch DIR]
blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P compare.py -- PLAIN.glb OUT.glb OUT.json COCKPIT.glb
python3 -I check.py PLAIN.glb OUT.json [--only GROUP,...]
python3 -I test_check.py PLAIN.glb OUT.json
python3 -I ../verify/photos.py photos.json PLAIN.glb OUT.json FEATURES.json --check
```

Run each through `claude/scripts/heavy.py` (3 GB), or the Blender ones and the checks through `claude/scripts/remote.py`.
`build.py` makes the shape, each finish a flat colour. `paint.py` lays it on three painted sheets, for the white skin, the
cabin's trim and every other finish, with the shading the sky gives (`--draft` leaves the shading out): each part as it rests, but
the insides of the holds' doors as they stand open. Given the cockpit,
it first lays the faces in fewer triangles and leaves out those nobody can see (`unseen.py`); `compare.py` holds what is
left to the plain build along lines of sight, and tells of faces turned away that leave a gap: a panel that faces the
wrong way hides nothing in the game, though the clean-up takes what lies behind it for covered. No face of the skin may
lie so steep in its island that a texel covers 1.4 times as far one way as the other (`paint.py` STEEP). `check.py` and the photos judge the plain build, `check.py --only painted`
the painted one. `../fa18c/fetch.py --catalogue references.json` fetches the references.

The same machine builds the same bytes. Another make of processor numbers some of `out.glb`'s vertices in another order,
with the same shapes: compare builds made on one machine.

### Cockpit

```
blender -b --factory-startup --python-exit-code 1 -P cockpit/build.py -- PLAIN.glb OUT.json [--quick] [--cache DIR] [--images DIR]
python3 -I cockpit/thin.py PLAIN.glb OUT.glb
blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P compare.py -- --cockpit PLAIN.glb OUT.glb
python3 cockpit/reach.py
python3 cockpit/sight.py EXTERIOR.glb [FOLDER]
python3 -I cockpit/buried.py COCKPIT.glb COCKPIT.json EXTERIOR.glb
```

A detailed cockpit of its own for the pilot's view, with the exterior drawn round it. `--quick` paints small sheets.
`thin.py` lays it in fewer triangles, its painted sheets untouched, turns the edge under any sliver that comes out folded,
and leaves out what neither seat sees.
`reach.py` checks that every control's grip can be picked from the seat; `sight.py` casts lines from eight places of the
head all round, and counts those that meet a face from behind or leave without crossing glass (over ten minutes).
`buried.py` finds what lies on the airframe's own lining but just behind it, as seen from the pilot's seat: a card, a plate.

### Distant models

```
python3 -I far.py PAINTED.glb OUT.json FAR.glb [--plain FILE.glb]
```

The medium stage and the last before a dot, in flat colours, with the blades and the discs they turn into apart from both.
Made from the finished near model, and again whenever that changes. It borrows the SR22's (`../sr22/far.py`).
The game lays these stages matte, so a metal's or metallic paint's colour is taken darker by how metallic it is.

Where each takes over is measured in the game (`claude/scripts/air/stagemeasure.py jet=h125`) and kept in the points file's
`stages`, which the build carries over. The bandit is never given an unarmed aircraft, so the measure needs a page that lifts
that rule: `../sr22/references/research/canopy/patch/private/private.py`, with `PATCH` set to its `unarmed.json`.

```
python3 -I pack.py PAINTED.glb OUT.json GAME.glb          # the exterior's pictures and geometry packed, and held to the build
python3 -I pack.py COCKPIT.glb COCKPIT.json GAME.glb      # the cockpit's pictures alone
```

The game loads packed files: their pictures in KTX2, which take about a quarter of the graphics memory. Keep the builds,
which the checks and the distant stages read, and pack again after each.

Packing takes the smallest copies off the exterior's pictures (`../levels.py`), and `centroid` in the game's row for the H125
has its paint read inside each face: without both, its red, white and blue run together when it is a few pixels long.

## Frame

The scripts work in millimetres in the certificate's own frame: X aft from its datum, 3,400 ahead of the main rotor's
centre; Y to starboard; Z up from flat ground under the high skids. The model's origin is X 3,320, Z 1,500, in metres:
x forward, y up, z starboard.

## Files

- `references.json`: every source and photo, its licence and how it may be used, fetched into `references/` (ignored).
- `facts.json`: the numbers the sources state, for the flight model too, with where each is found.
- `photos.json`: the solved cameras and marks; `marking.md` says what each mark's name means.
- `shape.json`: the skin, as `form.py` reads it: a smooth surface fitted to the photos' outlines and marks.
- `layout.json`: where everything on the skin lies and how it is made, each entry with what it was measured from or
  guessed by. The scripts in `references/research/cameras/` write it from the photos' marks (`chain.sh`).
- `interior.json`, `interior.py`: the cabin's measured places, and the plain cabin seen from outside through the glass.
- `sound.py`: measures what a real AS350 sounds like, from recordings kept in `references/sound/`, for the game's own sound
  (`web/src/game/rotorcraft.ts`). Nothing recorded goes into the game. `tones.py` makes its gong and chimes.
- `cut.py`: cuts panes, doors, seams and lettering into the skin along their outlines. `mesh.py`: lofts, tubes and boxes.
- `parts.py`: fins, stabiliser, skids, exhaust, cutters. `rotor.py`: both rotors with their moving parts.
- `build.py`: every node, joint and landmark. `glb.py` reads a build back; `paint.py` paints it.
- `livery.py`: the red over white scheme and its lines, and the clear faces the engine letters with the player's
  registration. `check.py --only painted` holds both, on the model `paint.py` made.
- `cockpit/`: the pilot's view. `place.py` holds the places shared by all of it and `fittings.json` the small parts'
  measurements; `front.py` (panel), `console.py`, `hands.py` (sticks, collectives, pedals), `cabin.py` (hood, trays, floor
  boxes, walls), `seats.py` and `ceiling.py` each make their part in numpy, `kit.py` and `forms.py` what they share.
  `build.py` puts them together, writes the points file and hands them to `blend.py` and `sheets.py`, which paint and
  export them; `lining.py` says what each finish is. `look.py` draws the parts without Blender. The toolkit began as a copy
  of the F-16's.
- `unseen.py`, `seat.py`: the clean-up: what may be thinned and by how much, how the helicopter can stand, and which faces
  are then seen from outside or from either front seat.
- `check.py`: measures a build: joints, printed sizes, both sides alike, nothing seen from behind, nothing but its lining
  seen in an open hold, doors and rotors clear of what they pass, every guess in the ledger. `test_check.py` breaks each and sees it caught.

## Credit

What `facts.json` marks `heli-archive` (the first AS350B's tail rotor speed, chord, section and mass among it) comes
from heli-archive Bazzani - Sementina/Switzerland (https://www.heli-archive.ch), used for a non-commercial purpose as its
terms allow.
