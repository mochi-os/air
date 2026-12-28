# HMS Defender's missiles

Aster 30 and Sea Ceptor (the CAMM missile), built from `facts.json` as Blender scripts we own
(`claude/plans/air-type45.md`, Her missiles). Millimetres in the facts, metres in the models; x forward, y up, the origin at
the round's centre of gravity.

```
python3 round.py make FOLDER [--draft] [--cache DIR]                  # both, checked: FOLDER/aster30.glb and ceptor.glb, each with its .json
python3 -I round.py check NAME FOLDER/NAME-part.glb FOLDER/NAME-part.json    # one part as built: aster30, booster or ceptor
python3 -I round.py whole NAME FOLDER/NAME.glb FOLDER/NAME.json              # a round as it ships
python3 -I round.py ledger                                                   # the guesses in facts.json against GUESSES
python3 -P far.py FOLDER aster30=FOLDER/aster30.glb ceptor=FOLDER/ceptor.glb                  # their distant stages
```

- **`round.py`** runs the shared missile build (`../../missiles/build.py`) without changing it, and adds what a round fired
  from a tube has beside: fins whose outer halves fold, round bars and hoses, nozzles that stand off the axis, and Aster's
  booster, built as a round of its own and joined on behind as the node `booster`.
- **Bands' edges**: the shared build gives each texel the paint its middle lies on, so a band's edge stepped up to 0.8 mm where
  the atlas's pieces meet; `round.py` shares out each texel an edge crosses, and `check` holds every edge to its station all round.
- **Drives**: `control` turns the steering fins, `open` unfolds the folding ones (0 folded, 1 open, the model resting open),
  `part` draws Aster's booster away aft.
- **Points file**: as every missile's, and for Aster `terminal` and `booster`: each stage's length, diameter and centre of
  gravity, where they part, and where each one's flame leaves it.
- **`far.py`** makes each one's distant stage as every missile's is made (`../../j15t/missiles/far.py`), then cuts the thinned
  body round at its paint's edges and gives each band its own mean colour, compared with the missile's every 5 cm: uncut, the
  black booster came out grey and Aster's dark bands were gone.
- **The booster's materials** are named `booster` and `booster_...`: the game refills textures by a material's name, so no
  two atlases may share one.

`references/research/` (not in git) holds the sources, each with its manifest, and the scripts that measured them
(`aster-shape-2026-12-25/`, `camm-shape-2026-12-25/`). What nobody publishes is guessed, says so in its entry of
`facts.json`, and is listed in `round.py`'s `GUESSES`.
