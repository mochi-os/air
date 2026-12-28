# The Arleigh Burkes' Standard Missile 2

The RIM-66M-5, Block IIIB (`sm2`): the long-range missile of the Burkes' Mk 41 cells, built from `facts.json` as Blender scripts we
own (`claude/plans/air-burke.md`). One model for Ted Stevens, Jack H. Lucas and Jeremiah Denton. Their Sea Sparrow is the Ford's
(`../../ford/missiles`). Millimetres in the facts, metres in the model; x forward, y up, the origin at the round's centre of
gravity. Her cells fire it (`world/games/air/ships/missile.go`); how it flies is `world/games/air/round/kind.go`'s.

```
python3 round.py make FOLDER [--draft] [--cache DIR]                      # built, checked and merged: FOLDER/sm2.glb with its .json
python3 -I round.py check sm2 FOLDER/sm2-part.glb FOLDER/sm2-part.json    # as built, before what never moves is merged
python3 -I round.py whole sm2 FOLDER/sm2.glb FOLDER/sm2.json              # as it ships
python3 -I round.py ledger                                                # the guesses in facts.json against GUESSES
python3 -P far.py FOLDER sm2=FOLDER/sm2.glb                               # its distant stage
```

- **`round.py`** runs the shared missile build (`../../missiles/build.py`) without changing it, through the Ford's missiles'
  helpers (`../../ford/missiles/round.py`), and adds what is this round's own: ridges whose section changes along the body
  (`ridge`), the seeker's fairing (`fairing`), sheets on a fin's face (`sheet`), rows of screw heads on a ridge's sides (`studs`),
  and marks given by the rolls they lie between (`round`), repeated at each turn `at` round the body.
- **Drives**: `control` turns the four tail fins, `open` unfolds their outer halves (0 folded, 1 open, the model resting open).
- **In the game's files** it is `sm2.glb` with its `.json` and `sm2-far.glb`, which the model viewer lists
  (`web/src/game/burke.ts`) and the game draws (`web/src/game/hang.ts`).

No drawing of it is published with dimensions beyond its length, body and span. Its shape is measured from four photos whose
cameras were solved together: a round leaving a ship, another seen from above as it leaves its cell, one in a workshop, and an inert
one in a museum, whose blue bands are not copied. Every source is in `references.json`; the files themselves, and the scripts that
measured them (`references/research/`), are not in git. What no photo shows is guessed, says so in its entry of `facts.json`, and is
listed in `round.py`'s `GUESSES`.
