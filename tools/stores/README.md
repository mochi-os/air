# Stores

Our own models of the stores that belong to no one aircraft, for Air (claude/plans/air-a10.md), built as Blender scripts from
cited facts and photo measurements, each its own file with its own points file. The Air Force's cluster bombs: `cbu87` and
`cbu97` on their plain tail, `cbu103` and `cbu105` with the wind corrected munitions dispenser's tail kit. The TER-9/A triple
ejector rack, `ter9a`. The A-10's twin Sidewinder launcher, `lau105`: two LAU-105s on one adapter. The triple Maverick
launcher, `lau88`, an LAU-88A/A. The SUU-25 flare dispenser,
`suu25`, with the eight flares in its tubes, and one of them by itself, `luu2`, an LUU-2 with its parachute. The ALQ-184 jammer
pod with its three bands, `alq184`. The A-10C's 600 gallon drop tank, `tank600`. The A-10's refuelling probe, `probe`, which
bolts over its receptacle. Plain and guided bombs are in `../bombs`, the Navy's racks in `../racks`, the Maverick in `../maverick`.

## Files

- `references.json`: the sources and photos and their tiers, fetched by `../fa18c/fetch.py --catalogue references.json` into
  `references/` (ignored), each checked by its hash.
- `facts.json`: every cited size, `layout`, what the photos measure, and `finishes`, each one's colour, roughness and metalness.
  Each entry names its source and where in it; what is guessed says so, and `check.py`'s `GUESSES` lists it.
- `forms.py`: the shapes, on the A-10C cockpit's kit (`../a10/cockpit/kit.py`): bodies of revolution, plates of any outline, the
  MS3314 lug, hexagonal heads, bars laid along the top, and a folding fin's own frame. Inches: aft, starboard, up.
- `cluster.py`: the cluster bombs. One dispenser (nose cap, sensor, cable channel, lugs) and two tails, `corrected()` and
  `plain()`, whose four fins turn on their bolts on the `open` drive, 0 folded to 1 open. The plain tail's `strap` holds its
  fins shut and goes as they open.
- `rack.py`: the rack. A beam between two fairings, and one ejector unit built three times, below and 45 degrees down from each
  shoulder, off the side view in the weapons file (its pixels, scaled by the printed sizes). Each unit's four brace screws and
  pads close on its store on `braces.left`, `.centre` and `.right`, metres across the store, 0 empty; `seats` in the points file
  is where the top of each store comes. The plain rack's round nose, not the faceted one of the TER-9/A MOD.
- `launcher.py`: the twin launcher, its rails facing out; `seats` in the points file is where a round lies on each.
- `triple.py`: the triple Maverick launcher. Three rails, one below and one out from each shoulder, on two arched frames, sized by
  the weapons file and placed by its sketch and one photo from ahead through solved cameras; the bars, plugs and housings that
  meet a round are the LAU-117's. `seats` is where a round's mount comes on each. Rounds go outboard, bottom, inboard.
- `dispenser.py`: the flare dispenser. The `flares` drive is how many are left, 8 to 0, and each flare is a node of its own that
  goes in the order the points file's `flares` lists them. The flare by itself: its `open` drive throws off the timer's housing and
  opens the canopy, 0 to 1; its points file gives the `flame`'s place and the `canopy`'s foot. It hangs lit end down, which is
  forward as it is laid here.
- `jammer.py`: the jammer pod: a tube with a deep box and a canoe under its fore half and a shallow canoe under its aft half, off
  four photos' solved cameras, its stations drawn in by 0.7% to the published length.
- `tank.py`: the drop tank: one body of revolution fitted to its outline in three photos of the aircraft whose cameras are solved,
  with four fins. It is shaped along its own axis, then turned (`hung`) to hang 1 degree nose up from the pylon's foot, as the
  photos have it.
- `probe.py`: the refuelling probe, off four photos whose cameras are solved: a nozzle, an elbow and a tube on two side plates with
  a lid between, and the plug that fills the receptacle's socket. The points file's `seat` is where its origin lies on the jet,
  station and waterline, and `nozzle` gives its tip and the way it points.
- `paint.py`: the finishes' unevenness, and the lettering, labels, bands and rivet rows, drawn on a chart of each side.
  `python3 -B paint.py FOLDER [KIND ...]` writes the charts for a look.
- `lean.py`: a store in as few triangles as look the same, and without the faces its own shape hides, by the A-10C's `thin.py` and
  `unseen.py`; `build.py` does it unless given `--whole`.
- `far.py`: a store's distant model, shaped by `../fa18c/decimate.py` from the closed solid a flood leaves of it: collapsed as it
  is, a store of many open panels breaks into shards. Made from a build before its pictures are packed, held to it by
  `../fa18c/farcheck.py`, packed by `../gltfpack-native -i FAR.glb -o PACKED.glb -cc -kn` and installed as `KIND-far-new.glb`.
  `claude/scripts/air/stagemeasure.py --write rounds=KIND` then finds in the game where it takes over and writes `stages` into the
  installed points file: carry that over when a new build is installed. The LUU-2 has none, being 2,622 triangles.
- `build.py`: `blender -b --factory-startup --python-exit-code 1 -P build.py -- KIND OUT.glb OUT.json [--draft] [--whole] [--size N]
  [--cache DIR] [--images DIR]`. One atlas of colour and one of occlusion, roughness and metalness, on the material `paint`.
- `look.py`: draws a store from any side or through a photo's camera, without Blender.
- `swing.py`: swings the fins through their drive and fails on anything they pass through.
- `check.py`: measures a built model back against the cited sizes. `test_stores.py`: the shapes and facts without Blender.

What hangs on a round only while it is on the ground (safing pins, streamers, a load crew's stencils) is left off. The four are
told apart by their tails and their stencils: the bodies are one shape.
