# Maverick

Our own AGM-65 Maverick and its launcher for Air (claude/plans/air-a10.md), built as Blender scripts from cited facts
and photo measurements. A shared weapon: any jet may carry it. Five rounds with one body: `agm65d` (infrared), `agm65h`
(television), `agm65l` (the Air Force's laser), `agm65e` (the Marine Corps' laser) and `agm65g` (infrared, with the
E's heavier warhead, for the KF-16C); and `lau117`, the single-rail launcher.

## Files

- `references.json`: the sources and photos and their tiers, fetched by `../fa18c/fetch.py --catalogue references.json`
  into `references/` (ignored), each checked by its hash.
- `facts.json`: the rounds' cited sizes, weights and centres of gravity, and `layout`: the body they share (`body`), and
  each round's own nose, bands, paint and markings, measured off eight photos solved together.
- `convert.py`: those facts as the shared missile build reads them, each round the body with its own parts laid over it.
  It also writes out the shapes that build has no name for: the nose faired between its knots, the launch shoes'
  hooked section cut to their side outline, the skins laid on the body and the wings' root fillets.
- `launcher.json`: the LAU-117's cited sizes and its layout, measured in the frame of the missile hung on it.
- `launcher.py`, `launcher_paint.py`: the launcher's model and points file, and its paint, whose noise, lettering and
  sampling are `../racks/paint.py`'s. It wears one material, `paint`: its colour, with no shading in it, and one map of
  occlusion (red), roughness (green) and metalness (blue), as the engine reads it.
- `check.py`: the facts check for the rounds and the launcher, and `GUESSES`: each facts text that says it guessed, with
  what was guessed.

## Build

    python3 convert.py FACTS.json
    blender -b --factory-startup --python-exit-code 1 -P ../missiles/build.py -- agm65d OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR] [--whole]
    blender -b --factory-startup --python-exit-code 1 -P launcher.py -- lau117 OUT.glb OUT.json [--draft] [--cache DIR] [--whole] [--bakes FILE] [--facts FILE]
    python3 -I check.py KIND OUT.glb OUT.json

The frame of every model: x forward, y up, z to the right, metres, origin at the centre of gravity. A round's points file
is the shared missiles'. The launcher's gives `length`, `width`, `nose`, `tail`, `gravity`, `mount` (on the shelves'
crowns, midway between its lugs), `lugs` (forward first), `seats.centre` (where a round's own `mount` goes, and the way
it faces and its top points), and for a pylon's sway braces `shelves` (each lug fitting's two ends along x) and `arch`
(its face as distance out from the middle and height from the crown).

## Tests

    python3 -I test_check.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 3 -- timeout 900 python3 -I test_build.py

`test_build.py` builds every round and the launcher as drafts and tests that the launcher's openings are open and every
piece of it is held by another, that a hung round shares no space with it and its hooks are caught over the rail, and that
the same inputs build the same bytes.
