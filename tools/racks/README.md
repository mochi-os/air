# Racks

Our own store racks for Air (claude/plans/air-ground.md), built as Blender scripts from cited facts and photo
measurements, each its own file with its own points file. Both hang two stores of up to 1,000 lb from one pylon of the
F/A-18C:

- `bru33`, the BRU-33A/A canted vertical ejector rack (CVER).
- `bru55`, the BRU-55/A smart rack, the same rack with a round connector for each store's guidance. Its specification
  allows no other change of shape but a second cable channel and cable holders.

Few photos name either, so each one's shape is measured on photos of both.

## Files

- `references.json`: the sources and photos and their tiers (`trace`, `facts`), fetched by
  `../fa18c/fetch.py --catalogue references.json` into `references/` (ignored), each checked by its hash.
- `facts.json`: every cited size (length, width, height, weight, balance, lugs, hooks, the stores it takes, its cant)
  and `layout`, what the photos and the specification's exploded drawing measure: the strongback and its walls, the
  fairings' lines, an ejector unit and everything on its plate, the finishes, placards, lettering and wear. A rack
  with a `base` takes its base's facts with its own laid over them, key by key, and `null` leaves one out
  (`paint.kind`); the rows it repeats fail a test.
- `build.py`: the model and its points file. `body` is the strongback, the two ejector units, the nose and tail
  fairings and all that is fixed to them; `brace_left` and `brace_right` are each unit's four sway brace pads, which
  slide down onto the store on the `braces.left` and `braces.right` drives, the store's width in metres (0: none
  hung), as the jet's own pylons' do; `piston_left` and `piston_right` are each unit's two ejector pistons, down as the
  photos show them with none hung and drawn up to a store's top on the same drives. The BRU-55's connectors, their
  cables and what holds them are part of `body`, where a hung GBU-38's connector meets them. The faces no view can see
  go last (`../hidden.py`).
- `paint.py`: the paint over the atlas's bakes, plain numpy and Pillow: the finishes, the plates' placards, the
  handle's fan, the nose's lettering, dirt, chips and grain. The bakes' occlusion, cleared of its grain and of
  the black line round each fitting's foot (`../shading.py`), and each finish's roughness and
  metalness (`layout.bru33.surfaces`) go in a surface map of their own (red, green and blue), and the colour carries
  no shade.
- `check.py`: the facts check, each cited size measured back off the build, every fact measured or exempt with its
  reason, that no face lies on another turned the same way (`../verify/layers.py`), a painted build's atlas
  searched for faces that read another's paint and for places that wear the same, and `GUESSES`: each facts text that
  says it guessed, with what was guessed and why no source served.

## Build

    blender -b --factory-startup --python-exit-code 1 -P build.py -- RACK OUT.glb OUT.json [--draft] [--cache DIR] [--bakes BAKES.npz] [--facts FILE] [--whole]
    python3 -I check.py RACK OUT.glb OUT.json

The options are `../rockets/README.md`'s. The painted build takes 2.1 GB. `../bombs/pack.py` makes it ready for the game
(`../bombs/README.md`, Pack), and
`../far.py` makes its distant model (the same, Distant model).

The frame: x forward, y up toward the rack's lugs, z to its right, metres, origin at the centre of gravity. The points
file gives `length`, `width`, `nose`, `tail`, `gravity`, `mount` (on the crown between the lugs), `lugs`, and
`seats`: for `left` and `right`, where a hung store's upper surface comes under the hooks (`top`), and its `forward`
and `up`, leaned with the ejectors.

In the scripts and facts, inches: x forward and y to port from midway between the rack's lugs, z up from the crown. An
ejector unit's own places are v, along its outer plate to the right as it is faced, from the unit's middle; d, down
from the plate's top edge; and p, out from the plate. Both units are the same part turned round, so v runs forward on
one and aft on the other.

## Tests

    python3 -I test_check.py
    python3 -I test_paint.py
    python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 1800 python3 -I test_build.py

`test_build.py` builds both racks with Blender and probes their solids by winding number, that every piece is held by
another, their open holes, that the BRU-55's plugs stand over a hung GBU-38's connector, the paint through the model's
own UVs, that two builds make the same bytes, and what the atlas's cache hangs on.
