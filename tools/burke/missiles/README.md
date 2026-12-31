# The Arleigh Burkes' Standard Missiles

The long-range missiles of the Burkes' Mk 41 cells, built from `facts.json` as Blender scripts we own
(`claude/plans/air-burke.md`): the RIM-66M-5 Standard Missile 2, Block IIIB (`sm2`), and the RIM-174A Standard Missile 6 (`sm6`),
the same motor and tail behind a longer body and a nose that carries a radar of its own, on a Mk 72 booster. One model of each for
Ted Stevens, Jack H. Lucas and Jeremiah Denton. Their Sea Sparrow is the Ford's (`../../ford/missiles`). Millimetres in the facts,
metres in the model; x forward, y up, the origin at the round's centre of gravity. Her cells fire the 2
(`world/games/air/ships/missile.go`); how it flies is `world/games/air/round/kind.go`'s. Nothing fires the 6 yet.

```
python3 round.py make FOLDER [sm2|sm6] [--draft] [--cache DIR]            # built, checked and merged: FOLDER/sm2.glb, sm6.glb, each with its .json
python3 -I round.py check sm2 FOLDER/sm2-part.glb FOLDER/sm2-part.json    # as built, before what never moves is merged
python3 -I round.py whole sm2 FOLDER/sm2.glb FOLDER/sm2.json              # as it ships
python3 -I round.py ledger                                                # the guesses in facts.json against GUESSES
python3 -P far.py FOLDER sm2=FOLDER/sm2.glb sm6=FOLDER/sm6.glb            # their distant stages
python3 -B ../../texswap.py FOLDER/sm2.glb ../../../web/src/assets/sm2.glb uastc "" 3    # packed for the game, and the 6 the same
```

- **`round.py`** runs the shared missile build (`../../missiles/build.py`) without changing it, through the Ford's missiles'
  helpers (`../../ford/missiles/round.py`), and adds what is these rounds' own: ridges whose section changes along the body
  (`ridge`), flat-topped ones laid over a shoulder (`rib`), the seeker's fairing (`fairing`), sheets on a fin's face (`sheet`; its
  `tuck` carries one on inside the blade above it, thinner, so that no face lies on another) and tubes through it (`oval`), pegs
  standing on a flat (`peg`), nozzles off the axis (`bell`), rows of screw heads on a ridge's sides (`studs`) or a fin's face
  (`places`), lines drawn from place to place on a fin's faces (`path`), and marks given by the rolls they lie between (`round`),
  repeated at each turn `at` round the body. A line thinner than 3 mm is drawn that wide and as much paler, since the 6's sheet has
  a texel of 1.65 mm: one along a `path`, or one that names the `ground` it lies on.
- **The Standard Missile 6** is built as two rounds, the missile (`sm6`) and its booster (`booster`), and joined as Aster 30 is
  (`../../type45/missiles/round.py`), the booster's clamp closing over the last 32 mm of the missile.
- **The 6's distant stage** is thinned from a closed body: `far.py` keeps the skin that the strakes, the fins' feet and the booster's
  clamp cover, which the shared steps drop, since the thinning draws the edges left there apart into gaps, and lays a strip of body
  under the eight tail covers, where the model has none. Faces that look aft take the colour of the missile's own that do: the plate
  its nozzles stand in is black. `far.py` fails a stage with a fin that has lost the faces of one side, which the game then leaves out
  of every view of that side: at 650 triangles the 6 lost one, and at 300 the 2 lost three. The thinning comes out a little different
  from machine to machine, so a change to it or to its budget (`../../fa18c/decimate.py`) is tried on two.
- **Drives**: `control` turns the four tail fins, `open` unfolds their outer halves (0 folded, 1 open, the model resting open),
  and the 6's `part` draws its booster away.
- **Packed** last: their pictures in KTX2, which stay compressed on the graphics card (a quarter of the memory there), every
  shape and part left alone. Keep the build (`references/research/whole/`): the checks and the distant stages read it, and
  cannot read a packed picture.
- **In the game's files** they are `sm2.glb` and `sm6.glb` with their `.json` and `-far.glb`, which the model viewer lists
  (`web/src/game/burke.ts`); the game draws the 2 (`web/src/game/hang.ts`).

No drawing of either is published with dimensions beyond its length, body and span. The 2's shape is measured from four photos whose
cameras were solved together: a round leaving a ship, another seen from above as it leaves its cell, one in a workshop, and an inert
one in a museum, whose blue bands are not copied. The 6's is measured from four of the round on show at White Sands, solved together
in the same way; its black and white blocks, a test round's, are not copied, and its colours are a live round's. Every source is in
`references.json`; the files themselves, and the scripts that measured them (`references/research/`), are not in git. What no photo
shows is guessed, says so in its entry of `facts.json`, and is listed in `round.py`'s `GUESSES`.
