# KC-30A

Our own model of the RAAF's KC-30A tanker, A39-005 as it stood in the early 2020s, and of the drogue its hoses trail, built as Blender
scripts from Airbus's own drawings and public photos (`claude/plans/air-kc30a.md`, which holds the design, the contract and what was
measured). The exterior only.

## Sources

`references.json` lists every source with its licence and use (`trace`, `facts`, `measure` or `look`). `facts.json` holds every number the
build uses, each with its source and where in it; placements measured from photos are under `layout`, with the slack the build may take, and
say what in them is guessed. `cad.json` holds Airbus's lines, read from its airport planning drawings by `cad.py`. It stays out of git, since Airbus gives no licence to
reproduce them, and the build and the paint need it. To make it, download the drawing `references.json` names `cadA330vtp88`, unzip it, and:

```
dwg2dxf Airbus_A330_200_VTP88.dwg     # LibreDWG's
python3 -I cad.py Airbus_A330_200_VTP88.dxf cad.json
```

`markings.json` holds the paint: markings traced from the photos (`trace.py`), and joints and small marks with the photo each was read in.
`photos.json` holds the photos' marks and edges, for `../verify/photos.py`, and `marking.md` says what each name means. An edge is judged
against the nodes its `parts` names alone: a node split off one of them has to be named there too.

The documents, photos, camera solves and the scripts that measured stay in `references/`, out of git. Each entry of `facts.json` that a
script measured names it, under `references/research/`.

## Build

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft [--clean] | --whole] [--cache DIR]
blender -b --factory-startup --python-exit-code 1 -P drogue.py -- OUT.glb OUT.json [--draft [--clean] | --whole]
python3 -I check.py aircraft|drogue OUT.glb OUT.json [WHOLE.glb]
python3 -B same.py WHOLE.glb OUT.glb OUT.json
blender -b --factory-startup --python-exit-code 1 -P test_clean.py
python3 -B test_aircraft.py          # check.py failing on a build broken in each way it is there to catch
python3 -B test_drogue.py
python3 paint.py FOLDER              # the paint's charts as images, without Blender
python3 far.py OUT.glb OUT.json DROGUE.glb FAR.glb --plain PLAIN.glb && python3 far.py --check PLAIN.glb OUT.glb OUT.json DROGUE.glb
python3 -B test_far.py PLAIN.glb OUT.glb OUT.json DROGUE.glb     # that check failing on one broken in each way
python3 -I pack.py OUT.glb OUT.json GAME.glb                     # the build, or the drogue's, as the game takes it
```

A build is painted and cleaned up: `thin.py` makes each part of fewer triangles, no place on it moved more than 1 mm (0.2 mm on the drogue),
and `unseen.py` leaves out the faces nobody can see, however the tanker stands and whatever is shot off it. `--draft` leaves out the paint and
the clean-up, `--draft --clean` the paint alone, and `--whole` the clean-up alone. `same.py` holds a cleaned build to the whole one, pixel by
pixel from all round, which is what shows a visible face lost. Give `check.py` the whole build too: what runs into what out of sight is
measured on it, since a cleaned one has no faces there.

`far.py` makes the one far model of the tanker, its boom and its drogue from the finished builds. It is laid out for their sheets and wears
them in the game, so build it again whenever either is painted again, then measure what sizes it stands in at with
`claude/scripts/air/stagemeasure.py --write tanker`: that writes `stages` into the points files in the assets.
A new build carries them over from there, so a build on another machine needs those two files sent beside it.

`pack.py` comes last: the pictures in KTX2, which stay compressed on the graphics card, and the geometry meshopt-compressed. It decodes the packed
file as the game does and holds it to the build, triangle by triangle. Keep the build: `check.py`, `same.py` and `far.py` read that, not the packed
file. Through `remote.py`, name `web/node_modules/three/examples/jsm/libs` with a `--send` of its own, for the decoder.

All go through `claude/scripts/heavy.py`, or `remote.py` for a build or a check. A painted build takes some
twenty minutes without its cached bakes.

- **`airframe.py`** - the outer shape as functions, in millimetres aft, to port and up from the nose's datum, and how the wing bends.
- **`mesh.py`** - faces gathered for a node, and lofts. **`cuts.py`** - outlines cut out of the built skin, and what stands behind them.
- **`surfaces.py`** - slats, flaps, spoilers, ailerons and the flap tracks. **`tail.py`** - the tailplane that tilts whole, its elevators
  and the rudder. **`reverser.py`** - the cowls' halves that slide back, and the cascades they bare.
- **`gear.py`** - the landing gear hanging, and how it folds. **`bays.py`** - its doors, wells and joints. The model rests with the gear up.
- **`boom.py`** - the boom, its housing and its nozzle, in its own frame.
- **`torn.py`** - the wings' outer halves, the fin, the tailplanes, the engines and the boom, each cut free as a node with all that goes
  with it, and both sides of each break closed (`layout.breaks`). The points file's `sheds` names the nodes.
- **`build.py`** - the meshes, joints, points file and features file. **`sheets.py`** and **`atlas.py`** - the atlases and their paint.
- **`paint.py`** - each surface's paint, drawn on a flat chart in the coordinates its marks were measured in.
- **`voice.py`** - the crew's recorded calls, which are not part of the model.

numpy and Pillow run everything but `build.py`, `drogue.py`, `bays.py`, `cuts.py` and `torn.py`, so a shape or a motion can be measured without Blender.

The packed build is `../../web/src/assets/kc30a.glb` and `.json`, the drogue `drogue.glb` and `.json`, and the far model `kc30a-far.glb`. A rebuild
waits beside them as `<name>-new.glb`, out of git, which the model viewer lists too, until the user has approved it.
