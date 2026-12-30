# The Gerald R. Ford's missiles

The RIM-162D Evolved Sea Sparrow (`rim162`, Block 1, for her two Mk 29 launchers) and the RIM-116C Rolling Airframe Missile
(`rim116`, Block 2, for her two Mk 49s), built from `facts.json` as Blender scripts we own (`claude/plans/air-ford.md`).
Millimetres in the facts, metres in the models; x forward, y up, the origin at the round's centre of gravity. Her launchers fire
them (`world/games/air/ships/missile.go`); both fly on the AIM-120C's figures.

```
python3 round.py make FOLDER [NAME ...] [--draft] [--cache DIR]              # both, or one, checked: FOLDER/rim162.glb and rim116.glb, each with its .json
python3 -I round.py check NAME FOLDER/NAME-part.glb FOLDER/NAME-part.json    # a round as built
python3 -I round.py whole NAME FOLDER/NAME.glb FOLDER/NAME.json              # a round as it ships
python3 -I round.py ledger                                                   # the guesses in facts.json against GUESSES
python3 -P far.py FOLDER rim162=FOLDER/rim162.glb rim116=FOLDER/rim116.glb   # their distant stages
python3 -B ../../bombs/pack.py FOLDER/NAME.glb FOLDER/NAME.json ../../../web/src/assets/NAME.glb   # packed for the game
```

- **`round.py`** runs the shared missile build (`../../missiles/build.py`) without changing it, and adds what a round fired
  from a cell has beside: fins and canards whose outer halves fold, rings turned about the body (`ring`), covers laid along it
  (`cover`), one section drawn along it (`drawn`, the Sea Sparrow's strakes), round bars (`pipe`), panels with their screws, and
  rows of screw heads.
- **Drives**: `control` turns the steering fins (the Sea Sparrow's tail fins, the Rolling Airframe Missile's canards), `open`
  unfolds what folds (0 folded, 1 open, the model resting open).
- **Shared with the type 45's missiles**: `check` reads the paint's edges with `../../type45/missiles/round.py`, and `far.py`
  is its `far.py` over these facts, with the body cut at a nozzle rim's forward face too.
- **Packed** last, by the bombs' packer (`../../bombs/README.md`, Pack), which holds the packed file to the build. Keep the build
  (`references/research/whole/`): the checks and the distant stages read it, and cannot read a packed one.
- **In the game's files** they sit as `rim162.glb` and `rim116.glb` with their `.json` and `-far.glb`, which the model viewer
  lists (`web/src/game/ford.ts`).

Every source is in `references.json`; the files themselves, and the scripts that measured them (`references/research/`), are not in
git. A carrier's Rolling Airframe Missiles are handled only in sealed canisters, so its bare round is known from launch photos
alone. What nobody publishes is guessed, says so in its entry of `facts.json`, and is listed in `round.py`'s `GUESSES`.
