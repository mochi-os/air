# Fujian (hull 18)

Our own model of the Chinese carrier Fujian, in service, November 2025 on, built from cited sources and photos (`claude/plans/air-fujian.md`,
which holds the design and the contract). Her length is good to 3 m and her corners to 0.05-0.3 m against each other; nothing
official gives a drawing of her.

## Sources

`references.json` lists every source with its licence and use (`trace`, `facts`, `measure` or `look`). `facts.json` holds every number the
build uses: cited ones with their source, and placements under `layout`, each group with a note in `layout.notes` saying what it was measured
on, how closely, and what in it is guessed. `check.GUESSES` lists each guess with its reason; `test_check.py` fails on one not listed.

The photos, film frames, camera solves and the scripts that write `layout` stay in `references/`, out of git.
`references/research/regenerate.py` runs those scripts in order on a copy and replaces `facts.json` only when all of them finish; edit the
scripts, not `layout`.

## Build

```
python3 -B build.py OUT.glb OUT.json [--draft] [--cache FOLDER]                              # through claude/scripts/heavy.py; --draft paints at half size, unshaded
python3 -B check.py MODEL.glb POINTS.json [CHECK ...]
python3 -B test_check.py [MODEL.glb POINTS.json [CASE ...]]                                  # without a model, only the facts
python3 -I pack.py OUT.glb OUT.json GAME.glb [--work DIR]                                    # and far.py the same way; through heavy.py
python3 -B lost.py MODEL.glb [POSE ...]                                                      # minutes a pose; through claude/scripts/remote.py, 10 GB
python3 -I look.py PHOTO OUT.jpg [--box X0,Y0,X1,Y1] [--width W]                             # her edges drawn over a photo, through its camera
```

- **`shape.py`** - every vertex, in plain Python from `facts.json`: the hull's fair surface, the plated solids, openings cut as recesses, rails,
  nets and pipes, each part on the node it moves with. **`arms.py`** - the gun mounts, launchers and decoys on theirs, each
  launcher's caps in a mesh apart from it, with an open tube behind every one.
- **`thin.py`** - which faces nobody can see, however her mounts, radars, lifts, screws and rudders stand, left out before the sheets are laid: looked
  for over each face, along its edges, and past other faces' backs. It names each part that is never seen, which is in the wrong place or not needed.
  **`lost.py`** - whether it took anything that shows: the shape before it and the built model met by lines 4 cm apart from all round, by the Type 45's
  tool (`../type45/lost.py`). Known and left: behind the bow starboard cannon turned 70 degrees one way, four lines side by side; on lines
  4 mm apart they are single ones along the joints, 0.5 cm2 together from any side.
- **`build.py`** ends by giving each plate's edge the corners that lie along it (`../ford/sew.py`), so that nothing shows through the joints: about 1,900
  triangles more, half an hour on a slow machine. `check.py seams` counts what is left.
- **`atlas.py`** - which sheet each part wears (`deck`, `hull`, `sides`, `island`, `fittings`, `gear`) and how it is laid there; the deck is
  one straight-down map, 40 mm a texel.
- **`paint.py`** - each finish's colour, roughness and wear, the plating's seams, the hull number and draught marks, and the deck's markings.
- **`photos.json`** - the points the photos fix on her, solved together, with each one's uncertainty; `check.py photos` holds the built ship to them,
  within 0.3 m, its known misses listed with their reasons.
- **`points.py`** - the ship file the engine and the server read: catapults, wires, landing aid, lights, elevators, mounts with the
  bearings and elevations they can fire at, radar faces, damage regions, joints.
- **`pack.py`** and **`far.py`** - the build packed for the game, and the model drawn in place of all but her flight deck once she is small on screen,
  both by the Ford's tools (`../ford/`). The two go into the game together: only the packed model has the `deck` node that stays drawn at a
  distance. Every picture is packed finely (UASTC): the coarser kind (ETC1S) left
  coloured patches on her flat paint. The distant one carries her deck as a second part, drawn only until the full model is there. It takes over at 13.2 pixels of length, about
  22 km (`stagemeasure.py carrier=fujian`); her whole shape in the packed model's own order passes no larger, so finer simplifying gains nothing.
- **`check.py`** - the built model against `facts.json` and the ship file. `backs` (some minutes, four processes) looks for gaps: wherever a wall's back is
  the nearest thing to the eye, from 232 ways round her; **`test_check.py`** - each check failing on a model broken in the
  way it is there to catch.

Shared with the other ships, one folder up: `plating.py` (the kinds of part a plated ship is made of: solids, panels, bars, rails, nets, holes, joints), `shown.py` (what the open air sees), `sheets.py` (gathering, hidden faces, laying out, writing the glTF file), `occlude.py` (the shading,
traced in Blender), `brush.py` (painting), `firing.py` (lines of fire and sections), `shipcheck.py` (the checks any ship takes).
