# A-10C

Our own A-10C (`claude/plans/air-a10.md`), built as Blender scripts from cited facts and photo measurements: the shape of
78-0696, as photographed on 30 August 2026, its gear and ground details from 80-0188, and the paint of 81-0981 of the 354th
Fighter Squadron, Davis-Monthan, in August 2021. Two official three-views and the wind tunnel's reports give its stations
and planform; solved photos give the rest. What none shows is guessed, and `facts.json` says so beside the number. The jet's
flight, maintenance and weapons manuals are not opened.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json [--draft [--thin] | --whole] [--size N] [--cache DIR] [--images DIR]
python3 -B look.py OUT.jpg VIEW [VIEW ...] [--parts yes] [--pose drive=value,...] [--paint yes]
python3 -B sweep.py [--check] [nose|right|surfaces]
python3 -B joins.py
python3 -B loads.py [--check] [STATION ...] | --braces
python3 paint.py FOLDER
```

Builds run on another machine through `claude/scripts/remote.py` (a painted one needs `--memory 11`, which only yuzu
gives), everything else through `claude/scripts/heavy.py`. `--draft` gives each finish a flat colour, `--size` paints
smaller sheets, `--cache` keeps the baked occlusion between builds. A painted build goes in as few triangles as look the
same (`thin.py`, which measures each piece after it and does again, asked for less, any that moved over twice its reach, or 2 mm outside) and without the faces nobody can see (`unseen.py`, which looks along each long face's edges again in a strip
1 mm wide: a rim that thin shows past a neighbour and no wider step finds it); `--whole` keeps them all, to compare with, and
`--draft --thin` tries both without the paint. The game's copy is packed last, from the build, which the checks and the far
models read: `python3 -B pack.py OUT.glb GAME.glb OUT.json`, and for the cockpit and each store `python3 -B pack.py OUT.glb GAME.glb`,
which pack their pictures alone. It holds the shape to the build, and each picture, decoded as the game decodes it (`decode.mjs`),
to the build's.
`../fa18c/fetch.py --catalogue references.json` fetches the references.

## Frame

Inches in the jet's own stations: FS aft, WL up, BL out, starboard positive. The nose is FS 130, the reference line
WL 100. `airframe.py`, `surfaces.py`, `nacelle.py` and `look.frame()` take points as (FS, WL, BL), the other scripts as
(FS, BL, WL). The model's origin is FS 432.3, WL 100, BL 0; the points file and the GLB are in metres.

## Files

- `references.json`: every source and photo, its licence and how it may be used, fetched into `references/` (ignored).
- `facts.json`: every number the build uses, with its source or what it was guessed from.
- `airframe.py`, `surfaces.py`, `nacelle.py`: the skin's sections: body, wings and tail, engines. `drawing.py` reads the
  three-views, `solve.py` the photos' cameras, `match.py` finds a feature in several photos, `fit.py` moves the body's
  lines onto them. `marking.md` says what each marked point is.
- `exterior.py`: every node and its joint. It calls `canopy.py`, `wing.py`, `tail.py`, `pods.py`, `pylons.py`, `gun.py`,
  `gear.py`, `legs.py` and `details.py` (the refuelling slipway, aerials, sensors, lamps). `fittings.py` seats a fitting on the
  skin and holds the solids they are made of. `mesh.py`: sections joined, faces lofted and cut. `rig.py`: the joints.
  `flex.py`: the wings' bend. `places.py`: the points file.
- `cabin.py`, `crew.py`: what the glass shows from outside: the detailed cockpit's own pieces, all but the smallest, and the
  pilot. Of the frames' linings it keeps the strip round the canopy's glass alone, with a side facing out, for the mirrors and
  handles to stand on. `cockpit/` is the detailed cockpit the player sits in, a model of its own, in millimetres. `cockpit/lining.py` gives
  each finish its colour, grain, wear and dirt, `cockpit/worn.py` finds the corners that stand out, where paint chips, and
  makes the relief map; both work without Blender. `cockpit/shell.py` holds the canopy's frames clear of the exterior's, which
  the seat sees too, and lays one strip round the glass (`beading`) that the mirrors, snaps, handles and shrouds stand on.
- `markings.json`: every seam, row of rivets, stencil, badge, stain and scuff, by the part of the skin and the way it is looked at,
  read off photos `laid.py` lays flat on the model. `pens.py` draws them, `paint.py` gives each texel its colour, `sheets.py`
  lays the faces out, `blend.py` and `build.py` are the Blender end. The occlusion is baked at half a sheet's size with no
  margin, and each patch is read from its own baked texels alone (`sheets.finer`): none is laid narrower than `LEAST`, and one
  left no more than slivers is measured by rays (`../slivers.py`). Each patch of paint is named for one part alone:
  `sheets.py` fails the build where two faces that stand apart claim one texel. The name's first word says which part of the
  skin, and so which markings, it takes (`REGIONS`): `waist` is the body between the wings, `middle` a wing's inner panel. A
  pylon's side takes its kind's (`pylon_tip` and so on), laid in inches aft of its lug and up from its foot.
- `far.py`: the jet's distant stages, by `../fa18c/stages.py`, from a painted `--whole` build before its pictures are packed:
  `python3 -B -I far.py MODEL.glb MODEL.json PARTS.glb POSE.json`, `../fa18c/decimate.py`, then `far.py --check FAR.glb POSE.json`
  and `../gltfpack-native -i FAR.glb -o PACKED.glb -cc -kn`.
- `look.py` draws the assembled parts without Blender, through a photo's camera or from any side, a face seen from behind in
  magenta. `render.py` lights a built model in Blender, and leaves out the faces turned away
  and the shade of what lies within a millimetre, as the game does.

## Where parts meet

- **Round the cockpit** the skin is one piece: `canopy.py` lofts it with the windscreen's and canopy's frames, and `exterior.py`
  `mated` lays its ends on the body's columns, so that the two share an edge. The windscreen's posts die away into the nose
  at FS 206.
- **On a wing's outer half** hangs all that goes with it when it is torn off: its flap, aileron and pylons (1 to 3, 9 to 11).
  `web/src/game/torn.test.ts` holds the pylons to the stations the flight model says are lost.
- **Under a pylon** a store hangs with its top 1.1 in below the pylon's foot (`hardpoints[N].store` in the points file), its
  lugs up in the rack, and the pylon's two pairs of sway braces run down their screws until their pads bear on it
  (`hardpoints[N].braces`, for each store that hangs straight from a pylon; the client's `hang.ts` closes them). `loads.py
  --braces` solves how far from the stores' built files and writes it to `facts.json`: run it, and build again, when a store
  that hangs there is new or changes shape.

- **Lamps** are lit by their finish's name (`LENSES` in `web/src/game/engine.ts`): `port`, `starboard`, `tail` and the spine's
  white `flash`, and the formation strips' `lights`. No sheet of paint may take one of those names.

## Checking

- `sweep.py --check`: every moving part through its travel against what it neither carries nor rides.
- `joins.py`: faces laid twice, which Blender would drop, and what stands inside a shut door but comes out through its skin.
- `loads.py --check`: every store on every station that takes it, against the jet's moving parts through their travel, the
  stores beside it and the ground. Its `MEANT` contacts, none of them seen: the jammer pod's tail duct, 0.8 in (20 mm) into the
  brake opened wide, with the brake's 57 degrees the least its photo allows; the twin
  launcher's roof, 0.6 in (15 mm) over the ejector's feet; and the GBU-31's strake saddle, 0.4 in (10 mm) over them. A lug and the hook through it are left out.
- `cracks.py`: hairlines and slots in one part's skin, from 32 views all round, and faces seen from behind; `--near` looks for
  those from 8 m along the whole jet, with the wheels up and down (`gear.nose=1 gear.main=1 gear.doors=1`).
- `aboard.py`: no line of sight in through the glass meets the back of a face, the canopy shut and open.
- `look.py`: no magenta from any side, in any pose, and the model's edges on the photo's.
- The flight model reads its points from the points file (`world/games/air/aircraft/a10c/points_test.go`).
