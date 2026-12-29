# HARM launcher

The LAU-118 for Air (claude/plans/air-ground.md), the single launcher an AGM-88 HARM hangs from on the F/A-18C, built as
a Blender script from cited facts and photo measurements. The missile is `../f16/agm88.py`'s.

## Files

- `references.json`: the sources and photos and their tiers, fetched by `../fa18c/fetch.py --catalogue references.json`
  into `references/` (ignored), each checked by its hash.
- `launcher.json`: the cited sizes and the layout, measured off photos solved together, in the frame of the missile hung
  on it: inches, stations aft of its nose, out from its axis to the right, up.
- `launcher.py`, `paint.py`: its model and points file, and its paint. Its solids are `../maverick/launcher.py`'s; the
  paint's noise, lettering and sampling are `../racks/paint.py`'s. It wears one material, `paint`: its colour, with no
  shading in it, and one map of occlusion (red), roughness (green) and metalness (blue), as the engine reads it.
- `check.py`: the facts check, and `GUESSES`: each facts text that says it guessed, with what was guessed.

## Build

    blender -b --factory-startup --python-exit-code 1 -P launcher.py -- lau118 OUT.glb OUT.json [--draft] [--cache DIR] [--whole] [--bakes FILE] [--facts FILE]
    python3 -I check.py lau118 OUT.glb OUT.json

The painted build takes 1.9 GB. `../bombs/pack.py` makes it ready for the game and `../far.py` makes its distant model
(`../bombs/README.md`, Pack and Distant model).

The points file is the Maverick launcher's (`../maverick/README.md`): `mount` is on the skirt's crown midway between its
lugs, `seats.centre` where the missile's own `mount`, its forward hanger, goes, and `shelves` and `arch` the skirt's two
ends and its face, for a pylon's sway braces.

## Tests

    python3 -I test_check.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 2 -- timeout 600 python3 -I test_build.py
