# Rafale EH

Our own Rafale EH (`claude/plans/air-rafale.md`), built as Blender scripts from cited facts and photo measurements: the
Indian Air Force's single-seater, painted as BS 028 of 101 Squadron, with its pylons, tanks, launchers and the MICA
missile, the HAMMER bomb, the SCALP and the AT730 rack that holds three HAMMERs. The one dimensioned drawing published is of the two-seater, so the shape comes from 24 photos solved together
with their cameras, the overall length alone cited; the drawing serves the wing's outline and what the seats leave alike.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json [--draft | --small] [--whole] [--cache DIR] [--images DIR]
blender -b --factory-startup --python-exit-code 1 -P mica.py -- infrared|radar OUT.glb OUT.json [--draft] [--whole] [--cache DIR] [--images DIR]
blender -b --factory-startup --python-exit-code 1 -P hammer.py|scalp.py|rack.py -- OUT.glb OUT.json [--draft] [--whole] [--cache DIR] [--images DIR]
python3 -I pack.py OUT.glb OUT.json GAME.glb        # the jet's or a store's pictures and geometry packed, and held to the build
python3 ../texswap.py OUT.glb GAME.glb uastc "" 3   # the cockpit's pictures packed, all else left alone
python3 check.py MODEL.glb MODEL.json
python3 sky.py MODEL.glb MODEL.json OUT_DIR [--only ID,ID] [--jobs N]
```

Run each through `claude/scripts/heavy.py` (3 for a small build or a missile). `--draft` gives each finish a flat colour;
`--small` paints the sheets at a quarter of their size; `--cache` keeps the baked occlusion between builds; `--images`
writes the sheets out to look at. `../fa18c/fetch.py --catalogue references.json` fetches the references.

`mica.py`, `hammer.py`, `scalp.py` and `rack.py` take the shapes that stores share from `../typhoon/stores.py`. The stores'
wings unfold on their `open` drive, and the rack's points file has a seat for each bomb.

## Frame

The scripts work in millimetres: `s` aft of the radome's tip, `y` out to starboard, `z` up from the tip. The model's own
origin is 9,050 aft and 80 up (`build.py`, `ORIGIN`), in metres: x forward, y up, z starboard. Stations are numbered 1 to
14 from the port wingtip, as Dassault publishes no numbers.

## Files

- `references.json`: every source and photo, its licence and how it may be used, fetched into `references/` (ignored).
- `facts.json`: every number the build uses, with the photos it was read from. `layout.guesses` lists what no source or
  photo gives, each with what it rests on.
- `photos.json`: the solved cameras and the points they were solved from. `marking.md`: the names and rules their marks
  follow.
- `airframe.py`: the outer shape as functions, the skin's charts among them. `mesh.py`: faces gathered, lofted and capped.
- `exterior.py`: every node and what is cut into the skin. It calls `fittings.py` (what stands on it), `gear.py`,
  `carriage.py` (pylons, tanks, launchers) and `crew.py` (what shows through the glass). `stations.py`: where stores hang.
- `rig.py`: how each joint moves, and the pose each part was drawn in.
- `sheets.py`: lays the faces on the painted sheets and bakes their occlusion. `paint.py`: the colour of each texel, drawn
  on flat charts with `drawing.py`. `blend.py`, `build.py`: the Blender end of all this.
- `check.py`: measures a build: its joints against the scripts' own poses, its points, its mirrored pairs, that what rides
  the wing bends with it and the bent skin's shading turns with its faces, that what a round can hit inside (`facts.json`, `layout.vitals`) lies inside the skin, and that
  no part shows from behind, where the engine draws nothing.
- `thin.py`: the same shape in fewer triangles, each corner shaded as before, before the sheets are laid. `unseen.py`: which
  faces nobody can see however the jet stands (gear, doors, stores, canopy, surfaces, a wing torn off); the build leaves
  them out. `build.py --whole` keeps every triangle of what shows, and `same.py WHOLE.glb FEWER.glb POINTS.json` compares
  the two builds pixel by pixel from all round.
- `sky.py`: measures the jet's outline against the sky of 21 of the solved photos (`../verify/skyline.py`), and names every
  region most of them put more than 25 mm out. What each photo shows (gear, stores, seats, what stands behind the jet) is
  its table.

To look at a shape without a build:

- `far.py`: the distant stages, cut from the painted build with the F/A-18C's scripts; its header has the commands. A missile's
  is `../fa18c/stages.py rounds` and `../fa18c/decimate.py`, a file each.
- `land.py`: puts a finished build where the game loads it, keeping the sizes measured there for its distant stages.
- `look.py` draws the parts shaded, from any side or through a photo's camera beside and over the photo.
- `chart.py` unrolls a photo onto the skin, so lines and fittings read off in the skin's own coordinates.

## The cockpit

`cockpit/` builds the detailed cockpit the player sits in, a file of its own drawn inside this exterior. Places come from
eleven photos of a Rafale B's front seat solved together, and from photos of a single-seater; `panels.json` says which.

```
blender -b --factory-startup --python-exit-code 1 -P cockpit/build.py -- OUT.glb OUT.json [--quick] [--whole] [--cache DIR] [--images DIR]
python3 cockpit/reach.py
python3 cockpit/sight.py [PICTURE_FOLDER]
python3 cockpit/backs.py
```

- `panels.json`, laid by `panels.py`: every panel, its outline, and each control, lamp, screen and legend on it.
- `front.py` (the coaming, displays and head-up display), `shell.py` (walls, sills, consoles, the canopy's frame),
  `seat.py` and `hands.py` (the seat, stick, throttle and pedals), of the shapes in `kit.py` and `forms.py`.
- `lining.py`: the finishes and how they are painted. `look.py`: draws it without Blender, from the eye or a photo's camera.
- `reach.py`: every control can be clicked from the seat, every screen and lamp read, and nothing stands up through the coaming.
- `sight.py`: no line of sight from anywhere the head goes gets out but through glass.
- `backs.py`: no wall is first met from behind, which the game would not draw.
- `unseen.py`: which faces the pilot can never see, wherever the head and the controls are; the build leaves them out, after
  `../thin.py` has drawn the rest in fewer triangles. `--whole` keeps every one, and `same.py WHOLE.glb FEWER.glb` compares
  the two from the seat, pixel by pixel.

`shell.EYE` is the game's one eye, 68 mm (2.7 in) behind where the photos put the helmet's: from there it sees about as
much of the side displays as a pilot's two eyes do.
