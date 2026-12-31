# AGM-84D Harpoon

The AGM-84D Harpoon the F/A-18C carries for Air (claude/plans/air-ground.md), built by the shared missiles' script
(`../missiles/build.py`) from cited facts and photo measurements.

## Files

- `references.json`: the sources and photos and their tiers, fetched by `../fa18c/fetch.py --catalogue references.json`
  into `references/` (ignored), each checked by its hash.
- `facts.json`: the cited sizes and the layout, measured off three photos solved on the Navy's own stations and diameter.
  Stations are the Navy's, in inches, whose zero lies 9.63 in ahead of the nose; rolls are degrees from the top toward
  starboard.
- `convert.py`: writes the facts out as the shared build reads them, inches aft of the nose, with the shapes that build has
  no name for as lofts: the belly's fairing, the spine, the altimeter's housing, the wings' roots and the screw heads on
  faces that lean.
- `check.py`: measures a built model against the facts, and `GUESSES`: each facts text that says it guessed, with what was
  guessed.

The shared build draws two things for this round alone: `ramp`, the intake's flush ramp let into the belly, and a wing's
or fin's `section.tip`, its own thickness at the tip.

## Build

    python3 convert.py FACTS.json
    blender -b --factory-startup --python-exit-code 1 -P ../missiles/build.py -- agm84d OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR]
    python3 -I check.py agm84d OUT.glb OUT.json

`../bombs/pack.py` makes it ready for the game and `../far.py` makes its distant model (`../bombs/README.md`, Pack and
Distant model).

The points file's `mount` is on the top of the body midway between its lugs, which a pylon's BRU-32 hangs it by, as a bomb.

Its serial numbers are made up; the joint and part numbers it wears are drawing numbers.

## Tests

    python3 -I test_check.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 1200 python3 -I test_build.py
