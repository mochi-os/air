# J-20

Our own J-20 (`claude/plans/air-j20.md`), built as Blender scripts from cited facts and photo measurements: the standard
single-seat aircraft with WS-10C engines, in the paint and marks of 63106 as it stood at Changchun in September 2025. No
manual or dimensioned drawing is public, so its shape comes from photos solved together and scaled to the three sizes on
its makers' board. What no photo shows (the bays' and wells' insides, most of the cockpit) is guessed, and counted.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft] [--small] [--cache DIR] [--images DIR]
python3 -P check.py [MODEL.glb MODEL.json] [--only GROUP,...] [--pose POSE] [--views N]
python3 -P clear.py [NAME,...]
blender -b --factory-startup --python-exit-code 1 -P interior_build.py -- OUT.glb OUT.json [--quick] [--cache DIR] [--images DIR]
python3 -P sight.py [OUT.jpg]
python3 -I pack.py OUT.glb OUT.json GAME.glb          # the exterior's pictures and geometry packed, and held to the build
python3 ../texswap.py OUT.glb GAME.glb uastc "" 3     # the cockpit's pictures, and the parachutes'
python3 -B parachute.py OUT.glb OUT.json
```

The game loads the packed files (`web/src/assets/j20.glb`, `j20-cockpit.glb`, `j20-parachute.glb`). Keep the builds: the checks, `far.py`
and `flex.py` read those.

Builds run on another machine through `claude/scripts/remote.py`, everything else through `claude/scripts/heavy.py`.
`--draft` gives each finish a flat colour, `--small` paints sheets a quarter of their size, `--cache` keeps the baked
occlusion between builds. `../fa18c/fetch.py --catalogue references.json` fetches the references.

## Frame

Metres, but for the cockpit's own scripts. They work in the facts' frame: aft of the nose's tip, up from it, out to
starboard. The model's origin lies 12.4 aft of the tip. `parts.py` turns one into the other (`metres`, `back`, `engine`,
`heading`). The facts' frame mirrors the engine's, so a normal worked out in it by a cross product points inward.
`canopy.frame`, `glass`, `seal` and `opening` in `facts.json` are aft, OUT, UP.

## Files

- `references.json`: every source and photo, its licence and how it may be used, fetched into `references/` (ignored).
- `photos.json`: the solved cameras and the points they were solved from. `points.json`: the points as the build uses them. `marking.md`: what each point is.
- `facts.json`: every number the build uses, with its source. One that is a guess is named in `check.py`'s ledger.
- `airframe.py`, `nose.py`, `surfaces.py`, `aft.py`: the outer shape: the body and canopy, the wings, canards and fins, the
  engines' housings. `mesh.py`: sections joined, faces lofted and cut. `shapes.py`: the solids the fittings are made of.
- `parts.py`: every node and its joint. It calls `fairings.py`, `fittings.py`, `wells.py`, `gear.py`, `bays.py`, `stores.py`
  and `cockpit.py`. `points.py`: the points file.
- `flat.py` and `sheets.py` lay the faces out on the painted sheets and bake their occlusion, each sheet with the jet at rest and
  again in each pose that uncovers something (`build.py` `OPEN`): what the shut canopy covers (`lid.py` `COVERED`) wears the
  open one's. The glass stays in its place for the bake and lets all light through, and each texel takes the shade of its own
  island alone, a face too thin to hold one being measured by rays (`../slivers.py`). What no face wears takes the
  sheet's average, colour, gloss and metal alike, since a part seen small wears that average. `marks.py` holds the panel
  lines, fasteners and markings, `paint.py` gives each texel its colour, `build.py` is the Blender end of it all.
  Which chart of `marks.py` a face wears goes by the way it faces and where it is (`paint.py`, `facing`). The skin's own
  paints are part metal (`facts.json` `paint.sheen`): `paint.colours` holds what each scatters, and the texel's colour is
  raised by the share that mirrors instead. The distant stages are as metallic all over as the skin is on average, so `far.py`
  darkens what has less metal in it than that, and lightens what has more, to give back as much light.
  Its share of metal and `web/src/game/j20.ts`'s `shine` must agree. `CANOPY` and `MOUTH` there are the glass and the nozzles
  as the game shows the full model's, out of reheat.
- `thin.py` takes out the faces nobody can tell are gone (`../fewer.py`), `unseen.py` those no line of sight from the open
  air or the pilot's seat reaches in any pose (`../shown.py`). Both run in the build, but for `--draft`.
  A thinned face never lies over another on its sheet, where both would wear the paint of one: an island is parted where one
  place on the part stands twice on the sheet (a tube's seam), and the faces round a fold that is left are kept uncut, as are
  those round a face the thinning would stretch on its sheet past what its island's were (its paint would smear).
  A thinned face carries the whole one's shading, which Blender loses twice: `build.py` marks the creases the occlusion's
  bake would smooth (`creased()`), keeps the exporter from working out its own for what bends, and reads the file's corners
  back against what they were given (`upheld()`).
- `flex.py` holds how the wing's bend moves each mesh, and writes the shading that goes with it into the exported file. It also
  runs by itself on a finished model.
- `parachute.py`: the two braking parachutes, a model of their own: rope, straps, lines and cloth, each stage of their filling a
  shape of it, and one lying on the runway. Its second file tells `web/src/game/drogue.ts` how to draw them.
- `far.py` cuts the distant stages from the painted build with the F/A-18C's scripts, the stowed gear and its shut doors' insides left out, the wheel wells in the skin's paint and the intakes' ducts and the pipes shut just inside, or the flood that finds the outside runs down one of them.

## The cockpit

What the pilot sees from the seat is a model of its own, one skinned mesh a sheet with a bone for each control, and a
points file the game's `cockpit.ts` reads. Its working frame is millimetres: aft of the nose, out to starboard, up.

- `interior.json`: the panels, and everything on them: what kind, where, its lettering in Chinese and English.
- `panels.py` lays them and the displays, `hands.py` the stick, throttles and pedals. `kit.py`: the keys, knobs, switches
  and guards they are made of.
- `interior.py` gathers them with what every other view shares (`cockpit.py`'s tub, hood and head-up display, `seat.py`'s
  seat, `lid.py`'s inside of the canopy) and writes the points file. `cockpit.py` takes the panels the other views see through the glass from it.
  `lining.py` paints them, `interior_build.py` is the Blender end. `seated.py` finds the faces nobody in the seat can see,
  which its build leaves out of the model but not out of its shading; one that alone keeps the sun off a face they see stays.
- `sit.py` draws it from the seat in a minute or so, lettering and all. `interior_render.py` draws the built model lit, with
  the airframe round it if given it (`--around`).
- `sight.py` fails any line of sight from the head's travel that reaches the back of a face: the game would show the
  ground there. It also fails any lettering, and any control, that something hides from every place the head can be, and any
  warning lamp less than 0.6 of whose face shows from the eye at rest, wherever the throttles stand.

## Checking

- `check.py`: the guesses' ledger, the measured points, where two painted charts meet (`charts`), ripples, the intakes' side lips (`mouth`), mirrored pairs, the legs, the joints, and the whole jet from
  all round in several poses: no face seen from behind, and no solid with a face turned inward. With no model named it measures the parts as they are assembled.
  A built model's parts are held to the scripts' in each pose by the box round them or, where the clean-up took an end nobody
  sees, by their outermost corners' distance from the scripts' surface.
  Its shading is held too: no value may be worn at many places far apart whose faces lie another way.
  Broken 59 ways, one at a time, the model fails the row meant to catch each (25 December;
  `references/research/fitting-2026-12-24/last/negatives/`, and the canopy's seal in `references/research/lid-2026-12-25/checks/`). The photos hold the main wheels' station only to 0.23 m.
- `cracks.py`: looks for hairlines from all round, pixels of what lies behind the skin showing through it.
- `clear.py`: drives each mechanism over its range, and then all of them at once at settings drawn at random (`together`), and names what passes through what. What shares space by design is listed.
  `clear.py seat` runs the detailed cockpit's seat down and up its tubes.
- `solids.py`: which pieces are closed and which way they are wound.

The whole outline is held to the photos by `../verify/skyline.py`, each photo's moving surfaces fitted first by `poses.py`:
the catalogue, cameras and results are in `references/research/outline-2026-12-25/`, the paint's measurements in
`references/research/sheen-2026-12-25/`. It judges no inner edge, nor what a mask covers: for those, lay a photo flat beside
the painted chart, region by region.

To look at a shape without a build: `look.py` draws the parts through a photo's camera or from any place, `overlay.py` the
outline over a photo, `render.py` a built model in Blender. `fit.py` moves the body's lines onto the photos.
