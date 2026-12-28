# Cirrus SR22 G7+ and SR22T G7+

Our own model of both, by scripts, from the sources in `references.json`. The design, the decisions and the contract
(frame, joints, points file, materials) are in `claude/plans/air-sr22.md`. Plain Python with numpy and Pillow; Blender
traces the occlusion alone.

```
python3 -I build.py sr22|sr22t OUT.glb OUT.json [--draft] [--cache DIR] [--scratch DIR] --cockpit COCKPIT.glb
python3 -I cockpit_build.py OUT.glb OUT.json [--draft] [--cache DIR] [--scratch DIR]
python3 -I parachute.py OUT.glb OUT.json
python3 -I far.py MODEL.glb POINTS.json FAR.glb
python3 -I match.py [--cache DIR] [--all yes]
python3 -I check.py [--variant sr22|sr22t] [--cache DIR] [--pose drive=value,...] [--part K/N]
python3 -I smooth.py
python3 -I same.py sr22|sr22t MODEL.glb COCKPIT.glb [--lines COUNT] [--scratch DIR]
python3 -I swing.py MODEL.glb POINTS.json
python3 -I look.py OUT.jpg VIEW [VIEW ...] [--variant sr22] [--paint yes] [--clear yes] [--pose drive=value,...] [--cache DIR]
python3 -I solve.py OUT.json [--marks FILE]
python3 -B test_build.py     (and test_check, test_cockpit, test_far, test_parachute, test_smooth, test_unseen, and ../test_fewer, ../test_shown)
```

The cockpit is built first: the exterior leaves out what nobody sees, from the seats too. A painted build runs on another
machine through `claude/scripts/remote.py`, or here through `heavy.py`.

- **`facts.json`** - every number the build uses, in inches (FS, WL, BL), with its source or what it was guessed from.
  `match` names the photo points the model stays off, and why.
- **`airframe.py`** - the shape: sections of the body, wing, fin and tailplane, fairings, wheel fairings, legs, blades. The body's
  lines run fair through their knots, each within the slack its `fair` gives (`faired`); the body, the fin's fairing and the fin
  are three skins that share the points they meet at (`foot`, `dorsal`, `finlet`), and none runs on under another.
- **`exterior.py`** - the parts: openings cut from the skin, gear, fittings, lamps, the cabin the windows show, and the
  joints. `Model.recess` closes a hole behind a pane, `Model.twin` gives a thin sheet its other face.
- **`paint.py`** - the finishes and both schemes. A side is drawn square on and laid across the body; the crown, which
  that stretches, has pictures of its own six times as fine in height.
- **`build.py`** - gathers the parts, thins them, leaves out what nobody can see, lays the rest on two sheets (`paint` for the
  body, `wings` for the rest), bakes the occlusion through `../sheets.py`, paints, and writes the model and its points file.
- **`../fewer.py`** - fewer triangles for the same shape, before the sheets are laid; shared with the J-20.
- **`../shown.py`** - which triangles of any model some line of sight reaches from the open air, as it stands.
- **`unseen.py`**, **`unseen_seat.py`** - which faces nobody can see, however the doors, surfaces and legs stand, whichever wing is
  lost, and from either seat.
- **`build.py` `joined`** - brings the wing's skins to the same points where they meet, after the thinning: whatever lies behind a crack
  shows through it as dots. Only a stretch's own rim is cut.
- **`same.py`** - whether a painted build still shows what the whole shape does, after both, and whether the thinning let one finish
  come through another.
- **`far.py`** - the distant models, from the painted build.
- **`../h125/pack.py`** - last of all, `python3 -I pack.py OUT.glb OUT.json GAME.glb` for each aircraft, the cockpit and the
  parachute: its pictures in KTX2, which stay compressed on the graphics card, held to the build triangle by triangle. Every
  other script here reads the unpacked build, kept in `references/research/builds/`. The parachute's points file names no
  joints: hand the packer a copy with `"joints": {}`.
- **`../levels.py`** - after the packer, `paint=6 wings=6 paint_surface=4 wings_surface=4` on each aircraft: takes off the pictures'
  smallest copies, in which the red, the white and the wheel wells' dark run together, and the aircraft greys and darkens with
  distance. The distant models take their colours from the full-size pictures, so they match only a model packed this way.
- **`cockpit.json`**, **`cockpit.py`**, **`kit.py`** - the cockpit both share: its measures, its parts and what they are made of.
- **`swing.py`** - swings every door, handle and surface of a built model over its travel, and fails where one passes through
  another deeper than its row allows. Run it on each painted build. A door's edge and its opening's are tapered (`exterior.py`
  `DRAWN`, `JAMB`), as real ones are, or the cabin doors' top corners meet as they start to open.
- **`cockpit_build.py`**, **`cockpit_check.py`**, **`cockpit_look.py`** - builds it, looks round it for holes and planes that
  flicker and, with `--seen all`, for controls no head can see, and draws it from the seat or through a picture's camera.
- **`parachute.py`** - the parachute: canopy, slider, lines, riser, straps, rocket and bag, with the stages of its filling, and
  each finish's colour and surface sheet.
- **`match.py`** - each point the photos fixed against the part it names, within the plan's precision (Decided 9).
- **`check.py`** - looks from all round, without the panes, for a face seen from its inside: a hole, a slit, or a part
  wound the wrong way, for a part that nothing holds up, and for a small part left open in its middle. Run it for both variants, and with the surfaces deflected and the doors open.
- **`smooth.py`** - looks along the body's skin for a fold or a wave, which a polished surface shows and no hole or misplaced edge
  does, for one painted skin lying a hair over another, and for the registration's faces standing clear of the thinned skin.
  Its tests also hold the wall ahead of the rudder inside the skin.
- **`look.py`** - a draft beside a photo through the photo's camera, or from any place round the aircraft.
- **`photos.json`**, **`solve.py`**, **`marking.md`**, **`drawing.py`** - the photos' marks, made by the rules in `marking.md`, and
  the cameras and points solved from them, started from the flight manual's three-view, whose outlines `drawing.py` reads into
  `outlines.json`, out of git. A new solve's cameras, points and misses go into `photos.json` by hand.
- **`propulsion.py`** - fits the engine's and propellers' figures to the flight manuals' tables, and writes the propellers'
  charts for the flight core (`--go world/games/air/aircraft/sr22`).

`--cache` keeps the gathered shape between runs, for as long as nothing that makes it changes.

`references/` is out of git. Nothing in `references/held/` is opened, measured or relied on: those files are from Cirrus's
website and wait for its permission.
