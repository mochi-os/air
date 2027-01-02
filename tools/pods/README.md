# Targeting pods

Our own AN/AAQ-28(V)4 Litening targeting pod for Air (claude/plans/air-ground.md), built as Blender scripts from cited
facts and photo measurements, each model its own file with its own points file: `litening-left`, the Marine Corps' G4 with its
cooling duct on its left side, as F/A-18Cs carry it; `litening-right`, the same with the duct on its right, for the
A-10C; `litening-british`, the first in the Royal Air Force's coat, as its Typhoons carry it; and `litening-pylon`, the
short pylon that holds it off the F/A-18C's left cheek in the LAU-116's place.

## Files

- `references.json`: the sources and photos and their tiers, fetched by `../fa18c/fetch.py --catalogue references.json`
  into `references/` (ignored), each checked by its hash.
- `facts.json`: the cited sizes (length, diameter, weight, the MS3314 lugs and their spacing) and `layout`, what the
  photos measure: the turret and its two windows, the nose section's cheeks, the ring joint, latches, bolts, duct, tail,
  plates, the finishes, seams, screws and stencils; the pod's place on the jet's two stations; and the pylon. `layout.coats`
  holds what a kind wears in place of the shared entries: the British pod's near-black paint, no Marine lettering, and its
  coloured labels (`paint.label`).
- `build.py`: the models and their points files. The pod has three painted parts and two panes: `body`, which never
  moves; `nose`, the section ahead of the ring joint, which turns about the pod's length on the `roll` drive (degrees,
  positive carrying its top to the right); and `ball`, the turret in it, which turns on `pitch`, from 0, its windows
  turned in against the pod, up to 245, `turret.ahead` in the points file bringing them ahead. `pane_laser` and `pane_infrared` ride
  on the ball. The pylon is one node, `pylon`. Then the faces no view can see go (`../hidden.py`).
- `paint.py`: the paint over the atlas's bakes, plain numpy and Pillow, as the rocket pods' (`../rockets/README.md`).
- `check.py`: the sizes measured back off a build, where the windows look and what stands before them, the turret's room
  as it turns, the pylon against the pod and the nacelle, the points files, a painted build's atlas, and `GUESSES`: each
  facts text that says it guessed, with what was guessed and why no source served.
- `sights.py`: what each jet hides from its pod on every station that takes one, clean and laden, with where the pod
  looks from and its fields of view, written to `web/src/game/litening.json` for the game's picture of it. It reads the
  finished models unpacked, so run it again when a jet's outside, the pod's or its pylon's changes:

      for name in $(python3 -I sights.py --names); do node ../ford/unpack.mjs ../../web/src/assets/$name.glb FOLDER/$name.glb; done
      python3 -I sights.py FOLDER ../../web/src/game/litening.json

## Build

    blender -b --factory-startup --python-exit-code 1 -P build.py -- KIND OUT.glb OUT.json [--draft] [--cache DIR] [--bakes BAKES.npz] [--facts FILE] [--whole]
    python3 -I check.py KIND OUT.glb OUT.json      (KIND: litening-left, litening-right, litening-british or litening-pylon)

The options are `../rockets/README.md`'s. The painted build wears `paint` and, on the panes, `glass` (the laser's) and
`infrared`, which the game draws as glass: the base colour is what a pane lets through and the specular colour how much
more than plain glass it throws back. `../bombs/pack.py` makes it ready for the game (`../bombs/README.md`, Pack) and
leaves those two names as they are. `../far.py` makes its distant model (the same, Distant model); the pylon, hidden
between pod and jet, has none.

## Frames

The pod's: x forward, y up toward its lugs, z to its right, metres, origin on the axis at the centre of gravity, midway
between the lugs. The pylon is built in the frame of the pod it holds, so the two go on the jet by one seat and one
`mount`. Its points file's `stations` give, in the F/A-18C's frame, where the pod's top comes on each station that takes
it (`top`, and the ways `forward` and `up` point), and its `middle` the middle of the pylon: the client and the server
read both.

The pylon's foot follows the nacelle's skin, 0.12 in (3 mm) under it. That skin is a table in `facts.json`
(`layout.pylon.skin`, buttlines by station and waterline) read off the F/A-18C's own build by
`references/research/table.py`: if the nacelle is reshaped, run it again and rebuild the pylon.

## Tests

    python3 -I test_check.py
    python3 -I test_sights.py
    python3 -I test_paint.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 3600 python3 -I test_build.py
