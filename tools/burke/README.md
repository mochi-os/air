# Arleigh Burke, Flight III (USS Ted Stevens, DDG-128, and her sisters)

Our own model of a Flight III Arleigh Burke destroyer, as commissioned in October 2026
(`claude/plans/air-burke.md`). Metres; x forward, y up, z starboard; origin on the centreline at the waterline,
midway along her length.

## Sources

```
python3 -I ../fa18c/fetch.py --catalogue ../burke/references.json [ID ...]   # checks references/ (ignored by git) by hash, and fetches the missing
```

- **`references.json`** - every source with its licence and its use: `trace` (the Navy's and the builder's: used
  completely), `facts` (its facts are cited) and `measure` (other photos: her shape is read off them through a
  solved camera, the picture itself never used or published). `ship` says which ship a photo shows: DDG-125 fills in
  only where no photo of DDG-128 serves.
- **`facts.json`** - every number the build uses. Cited ones carry their source; those under `layout` say in their
  `note` which photos they were read from and what is guessed. No drawing of a Flight III ship is public, so nearly
  all of her above water is measured from photos, on a scale set by the cited 155.3 m length. Every guess is entered
  in `check.GUESSES`. `landmarks` are the corners the photos place, for the check, and `dome.marks` what
  they show of the stem, the sonar dome and the keel (`references/research/dome-2026-12-24`: the cameras and readings).
  `bow` is the shared check that the dome is one smooth skin with the hull (`shipcheck.check_bow`).
- `layout` is written by `references/research/marking/layout.py`, kept with the marks and the solved cameras: change
  a number there and run `python3 -I references/research/marking/layout.py facts.json`. `mounts`, `travel` and `regions`
  have been changed in `facts.json` itself since, and the script leaves them alone.
- `layout.below` is measured from three photos of her stern ashore (`references/research/screws-2026-12-26`: `solve.py` the
  cameras, `fit.py`, `rudder.py` and `hull.py` the readings, `parts_over.py` the built parts drawn over the photos).

Heights in `layout`, and in the scripts that read it, are above the top edge of her black band, as the photos give
them. `parts.py` lifts the whole ship to the waterline, once.

## Build

```
python3 -B build.py OUT.glb OUT.json [--draft] [--cache FOLDER]    # through claude/scripts/heavy.py
```

The shape, its sheets and its paint are worked out in numpy. Blender only traces the occlusion, which `--draft`
leaves out, with the sheets at half size.

- **`shape.py`** - solids and plates: a face's own frame to build on, slabs, rings, lofts, tubes, sweeps.
- **`ship.py`** - the hull, the decks, the houses and the stacks, which everything else is placed on. Forward of
  `AHEAD` her side below the band is one skin with the sonar dome in it (`forefoot`), its rows laid along the lines
  the photos give: the fairing's seam, the edges of the dome's dark window, its widest line and its foot.
- **`below.py`** - what she carries under water: bilge keels, skeg, stern flap, bossings, struts and the rudders' stubs,
  which stand still; two propellers with their shafts and two rudders, which move, with their joints.
- **`mast.py`** - the mast, its yards and what stands on it.
- **`arms.py`** - the gun, the close-in gun (the Ford's, `../ford/arms.py`, whose shape was measured in a close view), the machine guns, the illuminators, the launch cells, the torpedo tubes,
  the decoy launchers and the jammers, each with its pivots and muzzles.
- **`fittings.py`** - what stands fixed on her: covers, windows, louvres, rafts, rails, nets, boats, the hangar doors.
- **`parts.py`** - the nodes of the model, each on its hinge.
- **`thin.py`** - the clean-up, before the sheets are laid: leaves out the faces nobody can see however her mounts,
  radars, hangar doors and lids stand (`../shown.py`), then lays the rest in fewer triangles for the same shape, no
  surface asked to move more than 2 mm and none left more than 4 from where it was (`../fewer.py` `held()`). Once
  all is painted, `build.py` `sewn()` gives every plate's edge the corners that lie along it (`../seams.py`).
- **`atlas.py`** - lays the triangles on six sheets (`hull`, `house`, `deck`, `gear`, `fittings`, and `marks` for what
  identifies the ship). A face that would lie over another of its own island gets one of its own. Paints of unlike colour (`FAMILIES`) lie 32 texels apart, or one runs into another drawn small.
- **`far.py`** - the far model, from the built one, by HMS Defender's tool (`../type45/far.py`).
  It and `pack.py` give a new build's points file the size she swaps at (`stages`), as measured in the game on the last.
- **`pack.py`** - the build packed for the game: her pictures and each other ship's marks in KTX2, her geometry compressed, then compared
  with the build. A build machine can run it (`remote.py`: send `apps/air/tools`, the build's folder and `apps/air/web/node_modules/three/examples/jsm/libs`).
- **`paint.py`** - each finish's colour, roughness and relief: the greys, the markings, the plating's seams, the wear.
- **Another ship of her class** wears the same model: the build writes the `marks` sheet's colour once for each ship in
  `layout.paint.ships`, as `OUT-<ship>.jpg` (`lucas`, USS Jack H. Lucas, DDG-125; `denton`, USS Jeremiah Denton, DDG-129; `plain`, no marks), and fails if anything else
  would differ. A new one needs her number, her name and her gun house's back there, any figure not yet drawn in
  `layout.paint.number.figures` and `ROUND`, and her badge in `paint.EMBLEMS`. The game reads it as `pack.py` leaves it, `burke-<ship>-new.ktx2`, and `web/src/game/burke.ts`
  dresses the viewer's model.
- **`points.py`** - the points file (`claude/plans/air-defences.md`): mounts, radars, cells, lines of fire, damage
  regions, lights and joints.
- **`look.py`** - draws her without building her, from any place or over a photo; `--painted` with her paint.

Shared with the other ships, in `../`: `sheets.py`, `brush.py`, `occlude.py`, `firing.py`, `shipcheck.py`.

## Checks

```
python3 -B check.py OUT.glb OUT.json [NAME ...]     # the model and its points file
python3 -B test_check.py [OUT.glb OUT.json]         # each check fails on a ship broken its way; with no model, only the facts
python3 -B lost.py OUT.glb [POSE ...]               # whether the clean-up took anything that shows
```

- **`check.py`** - the names and hinges, a sound mesh, the cited sizes, the photos' corners and the bow under water
  measured back off the built triangles, her stern under water, her propellers and rudders and the way they turn, muzzles in their barrels, lines of fire clear of the ship, cells and lids, damage regions, every
  ship's marks whole on their own sheet, and no paint bled into another at an eighth of its size.
- **`lost.py`** - casts lines a few centimetres apart at the shape before the clean-up and at the built model, from all
  round and in several poses: what a line met on the one, it must meet on the other (`../type45/lost.py`).

## Left out, and simplified

- What she wore only on trials or for visitors: the containers and spare rafts on the after deck, flags, bunting,
  awnings, the covers on her guns and tubes.
- Her hangar doors are drawn shut, and her flight deck is empty.
- The starboard wall behind the boats is hidden by them in every solved photo, so it is guessed.
- What no photo or source shows is guessed, each guess listed with its reason in `check.GUESSES`.
