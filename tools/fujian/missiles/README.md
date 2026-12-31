# The HQ-10

The missile of the Fujian's four close-in launchers (export name FL-3000N), built from `facts.json` as Blender scripts we own
(`claude/plans/air-fujian.md`). One model for every ship that carries it: the Fujian, and the Type 055 destroyers Zhuhai,
Anqing and Dongguan (`../../type055`). Millimetres in the facts, metres in the model; x forward, y up, the origin at the round's centre of
gravity. The model only: no launcher fires it yet, and it has no flight figures of its own.

```
python3 round.py make FOLDER [--draft] [--cache DIR]                    # built, checked and merged: FOLDER/hq10.glb with its .json
python3 -I round.py check FOLDER/hq10-part.glb FOLDER/hq10-part.json    # as built, before what never moves is merged
python3 -I round.py whole FOLDER/hq10.glb FOLDER/hq10.json              # as it ships
python3 -I round.py ledger                                              # the guesses in facts.json against GUESSES
python3 -P far.py FOLDER hq10=FOLDER/hq10.glb                           # its distant stage
python3 -B ../../a10/pack.py FOLDER/hq10.glb ../../../web/src/assets/hq10.glb   # packed for the game
```

- **`round.py`** runs the shared missile build (`../../missiles/build.py`) without changing it, through the helpers of the
  Ford's missiles (`../../ford/missiles/round.py`), and adds what is this round's own: two canards instead of four, turned
  together; tail fins on rolls of their own; and black panes laid on its skin.
- **Drives**: `control` turns the canards, `open` unfolds the canards and the tail fins (0 folded, 1 open, the model resting
  open).
- **`far.py`** draws the distant stage from the same facts as closed solids, in the painted missile's mean colours: thinned from
  the missile, as the other ships' rounds are, it tore open at the nose. Its check refuses any open edge.
- **Packed** last: its pictures in KTX2, which stay compressed on the graphics card (a quarter of the memory there), every
  other byte as built. `../../a10/pack.py` does it and compares the two.
- **In the game's files** it sits as `hq10.glb` with its `.json` and `hq10-far.glb`, which the model viewer lists
  (`web/src/game/fujian.ts`).

No drawing of it is published. Its shape is measured from four photos of rounds on show, through cameras solved from their
marks, and its paint, canards and fins from launches of the navy's own rounds. Every source is in `references.json`; the files
themselves, and the scripts that measured them (`references/research/`), are not in git. What no photo shows is guessed, says so
in its entry of `facts.json`, and is listed in `round.py`'s `GUESSES`.
