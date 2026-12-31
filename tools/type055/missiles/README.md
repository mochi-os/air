# The HHQ-9

The long-range missile of the Type 055 destroyers' launch cells, built from `facts.json` as Blender scripts we own
(`claude/plans/air-type055.md`, "Her missiles"). One model for Zhuhai, Anqing and Dongguan. Their short-range missile, the
HQ-10, is the Fujian's (`../../fujian/missiles`). Millimetres in the facts, metres in the model; x forward, y up, the origin at
the round's centre of gravity. The model only: no cell fires it yet, and it has no flight figures of its own.

```
python3 round.py make FOLDER [--draft] [--cache DIR]                         # built, checked and merged: FOLDER/hhq9.glb with its .json
python3 -I round.py check hhq9 FOLDER/hhq9-part.glb FOLDER/hhq9-part.json    # as built, before what never moves is merged
python3 -I round.py whole hhq9 FOLDER/hhq9.glb FOLDER/hhq9.json              # as it ships
python3 -I round.py ledger                                                   # the guesses in facts.json against GUESSES
python3 -P far.py FOLDER hhq9=FOLDER/hhq9.glb                                # its distant stage
python3 -B ../../a10/pack.py FOLDER/hhq9.glb ../../../web/src/assets/hhq9.glb   # packed for the game
```

- **`round.py`** runs the shared missile build (`../../missiles/build.py`) without changing it, through the Ford's missiles'
  helpers (`../../ford/missiles/round.py`), and adds what is this round's own: marks given once and laid in each quarter of a
  body that widens along its length, and vanes in the motor's jet. The shared build has two sets of fins, `fins` and `wings`;
  the vanes are its `wings`, renamed `vane_...` in the finished model and points file.
- **Drive**: `control` turns the four fins and the four vanes together, in degrees.
- **Packed** last: its pictures in KTX2, which stay compressed on the graphics card (a quarter of the memory there), every
  other byte as built. `../../a10/pack.py` does it and compares the two.
- **In the game's files** it sits as `hhq9.glb` with its `.json` and `hhq9-far.glb`, which the model viewer lists
  (`web/src/game/type055.ts`).

No drawing of it is published. Its shape is measured from one photo of a round leaving a Type 055 beside her own bridge, whose
camera is solved from the ship's corners and the round's fin tips, and from two photos of the export round, the FD-2000, on show in
2012, whose body, fins and tail are the same: its fins, pads, end ring, jet vanes and their arms are read there. Every source is in `references.json`; the files
themselves, and the scripts that measured them (`references/research/`), are not in git. What no photo shows is guessed, says so
in its entry of `facts.json`, and is listed in `round.py`'s `GUESSES`.
