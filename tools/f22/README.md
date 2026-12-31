# F-22A Raptor

Our own F-22A (`claude/plans/air-f22.md`), built as Blender scripts from cited facts and photo measurements: a combat
Block 30/35 jet as in the 2020s, painted as 08-4169 of the 1st Fighter Wing. No dimensioned drawing is public beyond a
small three-view, so the shape comes from 27 photos solved together with their cameras; the cited span and the
three-view's planform give the scale.

## Building

```
blender -b --factory-startup --python-exit-code 1 -P build.py -- \
  OUT.glb OUT.json [--draft | --small] [--whole] [--cache DIR] [--images DIR]
python3 plain.py PLAIN.glb                      # the same shape without Blender or paint, in two minutes
python3 check.py PLAIN.glb PLAIN.json
python3 check.py OUT.glb OUT.json PLAIN.glb     # the painted build, its finishes told from the plain copy
python3 check.py guesses
python3 -B same.py WHOLE.glb OUT.glb OUT.json   # the build looks like one made with --whole; --view K/N shares the views out; --backs GLB JSON: no face shows its back
python3 -I pack.py OUT.glb OUT.json GAME.glb    # its pictures and geometry packed, and held to the build
python3 -I ../texswap.py PIT.glb GAME.glb uastc "" 3     # the detailed cockpit's pictures
python3 -I install.py GAME.glb OUT.json         # into the client's assets, with the distant stages' measured sizes kept
```

Run the builds through `claude/scripts/remote.py` (from this folder, `--send ..`), the checks through `claude/scripts/heavy.py`. `--draft` gives each finish a flat colour; `--small` paints the sheets
at a quarter of their size; `--whole` keeps every triangle, to compare with; `--cache` keeps the baked occlusion between builds; `--images` writes the sheets out to look
at. `../fa18c/fetch.py --catalogue references.json` fetches the references.

## Frame

The scripts work in inches from the nose's tip: `s` aft, `y` out to starboard, `z` up. `airframe.py`, `parts.py`,
`fit.py`, `surface.py`, `chart.py` and `look.py` order them station, waterline, buttline; the rest aft, starboard, up.
The model's own origin is station 445.7, waterline 4 (`build.py`, `ORIGIN`), in metres: x forward, y up, z starboard.
Weapon stations are numbered 1 to 8 from the port side bay; that numbering is ours.

## Files

- `references.json`: every source and photo, its licence and how it may be used, fetched into `references/` (ignored).
- `facts.json`: every number the build uses, with its source. `layout.solved` holds the points the photos fix,
  `layout.guessed` what no source or photo gives, each with what it rests on; `check.py` counts them.
- `photos.json`: the solved cameras, and where each named point falls in each photo.
- `shape.json`: the lines the skins are lofted through. `fit.py` moves them onto the photos' points, outlines and
  `surface.py`'s readings of the skin itself.
- `airframe.py`: the outer shape as functions. `mesh.py`: faces gathered, lofted, cut and capped.
- `exterior.py`: every node and what is cut into the skin. It calls `bays.py` (weapon bays and launchers), `gear.py`,
  `canopy.py`, `crew.py` (what shows through the glass), `fittings.py` (what stands on the skin) and `stores.py`.
  `limbs.py`: the bars, webs, jacks, wheels and wells they share.
- What comes away when a wing is torn is `wing_outer_left` or `_right` with all that hangs on it (`exterior.py` `BREAK`,
  `torn`), and what a round can hit inside is `facts.json` `layout.guessed.vitals`; the server's `aircraft/f22/vitals.go`
  holds the same places and its tests read them from the points file.
- `thin.py`: as few faces as look the same, each keeping its place on its sheet and the shading it had: 0.5 mm
  is asked of a surface, 0.2 mm on what the pilot has before him, and none moves over twice that, since the faces there are
  left as they were. `unseen.py`: drops the faces no camera can reach in any pose, with
  either wing torn off or the tanks away, but for those that alone shade one that shows. `same.py` compares the two builds
  a pixel at a time. `pack.py`: the files as the game loads them. `install.py`: puts them there.
- `rig.py`: how each joint moves, and the pose each part was drawn in.
- `sheets.py`: lays the faces on the painted sheets and bakes their occlusion. `paint.py`: each texel's colour, drawn
  on flat charts with `drawing.py`. `blend.py`, `build.py`: the Blender end of all this; the
  bent wing's shading is written after the export, from the bend itself. `plain.py`:
  the shape alone, without Blender. `render.py`: pictures of a
  build. `far.py`: the distant stages, by the F/A-18C's scripts; its header has the commands.
- `stores.py`: the pylons and 600 gallon tanks under the wings, hidden until the `stores` drive shows them.
- `check.py`: measures a build: cited sizes, the photos' points against its skin, its joints against the scripts' own
  poses, its mirrored pairs, the wing's bend, what lies inside it for the damage model, both ends of a torn wing, and that no
  part shows from behind, where the engine draws nothing.

To look at a shape without a build:

- `look.py` draws the parts shaded, from any side or through a photo's camera beside and over the photo.
- `chart.py` unrolls a photo onto the skin, so lines and fittings read off in the skin's own coordinates.
- `clear.py` sweeps every moving part through its travel and names each pair that meets, less the contacts it lists as
  meant. A new contact is fixed or entered there with its reason.

## The cockpit

```
blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P cockpit/build.py -- \
  OUT.glb OUT.json [--quick] [--whole] [--cache DIR] [--images DIR]
python3 -B cockpit/sight.py [FOLDER]            # no sight line meets the inside of the skin or a face's back, the seat at rest, down and up, and nothing stands outside the skin
python3 -B cockpit/reach.py                     # the pointer can work every control
python3 -B cockpit/same.py WHOLE.glb OUT.glb    # it looks like one made with --whole, over the head's travel and from above
```

`cockpit/` builds what the pilot sees from the seat, one skinned mesh a sheet with every control a bone, and the points
file the game's `cockpit.ts` reads. It works in millimetres on the scripts' own axes: `s` aft of the nose's tip, `y` out
to starboard, `z` up; what is measured on the jet is in inches in the scripts and `panels.json`.

- `place.py`: where it stands in the jet, the eye, and how wide the jet is there (`wide`), which `shell.py`'s walls keep
  inside of. `panels.json`, `panels.py`: every panel, what stands on it and its
  legends. `kit.py`, `forms.py`: the keys, knobs, guards, plates and cushions they are made of. `front.py`, `shell.py`,
  `hands.py`, `seat.py`: the rest. `lining.py`: the finishes and how they wear. `worn.py`: how far each texel lies from a corner
  that stands out, where paint chips, and the relief as a normal map. `shade.py`: the baked shade smoothed in its depths and shared between the surface and colour sheets. `look.py`: a drawing of it without Blender.
- Which control stands where on the consoles, its kind and its words are a simulator manual's (`look-topmach-manual`), held to the
  groups the one photo of an in-service cockpit sees (`mit-slides` p. 3) by laying that photo flat on each panel's plane; the scripts
  are kept in `references/research/panels-2026-12-30/`: `flat.py` draws a panel face on or from the eye, `tips.py` names the legend each
  switch's positions point at, `keys-main.py` and `keys-low.py` put that photo's keys back on the main panel's and the pedestal's
  faces and `keys-fits.py` holds each drawn key to its own there, `over-front.py` draws the panel over the photo, and `zed.py` shows
  any part from the eye in seconds, a face's back in magenta.
- The seat's headbox is read from three photos together, one from each side and one from above (facts.json `layout.headbox`),
  since the F-16's, wider and with no box behind, is another shape. Below it the seat is an in-service one's, read from a
  photo of one out of its jet (`layout.seat`): the museum's development jet has a handle at each side where that has one
  between the thighs.
- `unseen.py`: the faces seen from no head position, nor from round and above, however the controls stand, which the build leaves out once `../thin.py`
  has run, to 0.1 mm here. A face under 1.5 mm high can lie between its sight lines, and stays with the seen one along its longest edge. `same.py` compares it with a `--whole` build, and sees what `sight.py`, which reads the scripts'
  own shapes, cannot: a hole the thinning made. The `--whole` build is painted with `--quick`, on sheets a quarter the size, and that alone
  shows some 8,000 to 19,000 pixels in 70 million of another colour, by how the small sheets are packed; no other kind of difference may show.
  Where one part's count jumps, compare its paint on the full sheets with the last build's before passing it.
- `ms33558.json`: the lettering, the client's own (`web/src/assets/ms33558.json`).
- `aboard.py`, a folder up, takes what the other views see through the glass from it, less the pieces under 9 mm, so a
  change here wants both models built again.
- What stands behind the seat is `crew.py`'s `behind`, from three photos (facts.json `layout.oxygen`): an oxygen bottle a
  side with its valve, gauge and hose, the frames outboard of them, the mesh-topped cases, the air duct to port and the
  braided hose and wires to starboard. The valve is the same part on both sides, not mirrored. The canopy's jack between the
  cases is `canopy.py`'s `jack`, on the exterior alone, since it moves with the canopy.
- What closes it against the outside views as well as the seat's: the glareshield's `skirt` down to the sill (guessed), the
  sill tucked under the skin's edge, and the deck's rear points. `check.py` fails on any place over 6.2 sq in (40 cm²)
  seen from behind.
- The game's side is `web/src/game/raptor-station.ts` (switches), `raptor-screens.ts` (displays) and `raptor-hud.ts`.

## Known misses

Each is under the 2 in (51 mm) agreed for this jet and does not show close up:

- **Wing**: against the skin read from pairs of photos, its top stands within 0.5 in (13 mm) at the median and up to
  1.4 in (34 mm) along the outer trailing edge; its underside lies 1.3 in (33 mm) off at the median, read from one pair
  alone, so either the wing or that pair's cameras may be out.
- **Forward body's side**: up to 1.7 in (43 mm) off ahead of the inlets.
