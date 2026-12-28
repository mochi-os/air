# F-35 Lightning II

Our own F-35A, and after it the C and the B (`claude/plans/air-f35.md`): the exterior with its moving parts, bays
and simple cockpit, and the player's cockpit. Plain numpy and Pillow; Blender runs only to shade the finished sheets.

## Frame

Inches: stations aft of the radome's tip, out to port, up from the tip. No source ties Lockheed's own stations to the
nose, so these are ours. **The frame is left-handed and the engine's is right-handed**: a cross product taken here points
the other way, and `build.py` reverses every rotation axis and winding as it writes. The engine's origin is station
351.6 on the A and 350.5 on the C, a quarter of the wing's mean chord.

## Files

- `references.json`: the sources and their tiers, fetched into `references/` (ignored). Never opened: flight,
  maintenance and weapons manuals, anything marked for limited distribution or export control, and the forum threads
  that quote them.
- `facts.json`: every size with its source and place in it. `source: "photo match"` is a measurement of ours, `"guess"`
  a guess that says what from. `f35c.json` lists only where the C differs, laid over it key by key; it is written by
  `references/research/solve-c-2026-12-23/facts.py`, so edit that. `JET=f35c` before any command below picks the C.
- `marks.json`, `stamps/`: the markings and joints, as marked in photos laid flat on the skin. A mark with `only` is one variant's.

**Exterior**

- `airframe.py`: the body's, wings' and tails' lines and surfaces, the hinges, and what stands under the belly.
- `fit.py`: fits the body's lines to the photos' points and outlines (`--write`). `fairings.py`: fits the gun's and
  the small inlet's fairings over the fitted body, so it runs after.
- `nozzle.py`, `bays.py`, `doors.py`, `dorsal.py` (receptacle, gun door, small inlet), `gear.py`, `fitout.py` (what
  stands in the bays and wells), `hook.py`, `pylon.py` (the outer pylon and its rail), `flex.py` (the wing's bend),
  `solids.py` (tubes, plates, rams), and the C's `fold.py`, `naval.py` (nose leg, launch bar) and `refuelling.py`.
- `cockpit.py`: the canopy, the pilot, and the cockpit outside views see, taken from the detailed one.
- `parts.py`: `nodes()`, every node as triangles by finish, and `rig()`, every joint with its keys.
- `paint.py`: colours, joints, markings and wear. `python3 -B paint.py OUT.jpg CHART u0 u1 v0 v1 WIDTH` draws a piece of the
  skin's paint without a build. `shade.py`, `occlude.py`: the shading. `build.py`: sheets, paint, model and points file.
- `lift.py`: the B's fan, vanes, doors and turning nozzle. `pod.py`: the B's and C's gun pods.
- `unseen.py`, `skies.py`: what nobody can ever see, left out of a build unless it is given `--whole`. `flat.py`: the reliefs
  too flat to see, left out of every build.
- `far.py`: the distant models, cut from a `--whole` build. Then `../fa18c/decimate.py`, `far.py --grey` and `../fa18c/farcheck.py` in turn, and packed by `../gltfpack-native -i FAR.glb -o f35a-far-new.glb -cc -kn` in the build sandbox, with a scratch folder holding the tool and the model as its `BWRAP_PROJECT` (it cannot write here). `pack.py`: a build packed for the game, in fewer draws.
- `look.py`: pictures and overlays on the photos without Blender (`--drive NAME=SHARE`, `--bare`).
- `check.py`: poses the built file as the engine does and compares it with the rig; fails sections that cross, dips at
  the middle line, anything inside that stands through the skin, any part of the body that is missing, and faces turned
  inside out. The missing-body row leaves out the rear 18 in, drawn in to the nozzle's collar, and allows the hook's
  trough 15 in of depth. `wound` fails a part whose faces that share an edge are not wound alike.
  `bores` fails a gun whose line of fire meets the jet.
- `clear.py`: moves everything at once, at settings drawn at random that can come together, and names each pair of moving
  parts that meet. `behind.py`, in Blender: the faces the open sky sees from behind, which the engine leaves undrawn.

**The player's cockpit**

- `interior.json`: every part's place, size and kind, with its source or guess. `kit.py`: knobs, switches, keys,
  bezels, belts and their joints. `interior.py`: the cockpit assembled from both.
- `interior_look.py`: the view from the pilot's eye, or through a solved photo's camera.
- `interior_build.py`: one skeleton, a bone a control, in five meshes (`panels`, `panels_shell`, `panels_seat`,
  `screens`, `lenses`), and the points file `cockpit.ts` reads.
- `interior_check.py`: every line of sight from the head's travel ends on the cockpit or crosses glass, and nothing
  stands through the skin.
- `apps/air/web/src/game/lightning.test.ts`: the engine's own reader takes the built file, reaches every control, and
  moves the stick, throttle, pedals and gear handle the right way.

## Build

    python3 -B fit.py --write && python3 -B fairings.py --write
    python3 -B build.py OUT.glb OUT.json [--draft] [--lean | --whole] [--cache DIR]
    python3 -B check.py OUT.glb OUT.json
    python3 -B clear.py OUT.glb OUT.json
    python3 -B interior_build.py OUT.glb OUT.json [--draft] [--cache DIR]
    python3 -B interior_check.py
    python3 -B ../texswap.py OUT.glb ../../web/src/assets/f35-cockpit-new.glb uastc "" 3        (the cockpit's pictures packed for the graphics card: 90 MB there instead of 358)

`--draft` skips the occlusion, and keeps every face unless given `--lean`. The checks want every face, so run them on a
`--draft` or `--whole` build. The points file carries over the shipped one's `stages`: measure them again after a change. Run each through `claude/scripts/heavy.py`: 3 GB for the painted exterior, 1.5 for the
cockpit, 1 for a check (measured peaks 2.6, 1.2 and 0.6).

## After a change

- The skin moved: refit the fairings, then check the doors, gear (`references/research/gear-2026-12-23/gearsweep.py`),
  canopy and cockpit, all of which are placed on it.
- `interior.json` moved: the exterior changes too, since its cockpit is made from it.
