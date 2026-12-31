# Parked aircraft

The light models of the aircraft that stand on Midway's airfield (`claude/plans/air-kc30a.md`, Parked at Midway) and on
the carriers' decks (`claude/plans/air-ships.md`, Parked on deck), one of each type and one more of each that stands
somewhere folded, `<type>-folded`, made from the game's own models. Nothing is modelled or painted afresh: to change one, change the
type's own model and build its light one again.

## Files

- `build.py`: poses the game's model standing on its wheels at the height and pitch `world/games/air/parked/stances.json`
  gives, each leg closed until its tyres meet the ground, with nobody aboard; keeps the faces that can be seen from
  outside and those that touch one, facing much as it does (a sliver no line met would leave a hairline of sky
  at a hinge); thins them; and lays their paint, cut from the model's sheets, on one sheet, with a surface map at half its
  size. An island under 20 square centimetres takes one flat colour from rows of swatches along the foot of the
  sheet, or thousands of specks would coarsen the rest; so do faces of one colour, and slivers whose corners merge,
  which Blender's packing never comes back from. A finish drawn from both sides gets faces of its own for its backs,
  kept only where they see more than a five-thousandth of the sky: a hollow nose lets a few lines out through its wells.
  The farther versions leave out those that see less than a hundredth, the walls of slots narrower than their pixels.
  `TYPES` holds what differs between the types: how far a face may move, the sheet's size, the pylons hung, and for a
  folded one the drives that fold it, `fold` at 1; it stands as its type does, by its type's row in `stances.json`.
- `lay.py`: packs the islands on the sheet, in Blender.
- `pictures.mjs`: decodes the model's compressed sheets.
- `check.py`: draws the light model and the game's one from all round and compares outline, depth and colour, each of
  the three shapes at the size of a pixel it is first drawn at. Given a folder, it leaves a picture there of the view
  each shape is worst in.

## Nodes

`body` and `legs` are the aircraft, `far_` and `dim_` ones the same in fewer faces (the light aircraft have no `dim_`), which the game takes from further
off by how far their faces are out (`moved` in their extras, metres; `web/src/game/parked.ts`). A `dim_` face wears one colour, the mean of what
shows there from all round. `glass` is what is seen through
and `registration` what the game letters. A wreck is drawn without its `legs`, `glass` and `registration`.

## Building one

```
python3 build.py fa18c GAME.glb GAME.json STANCES.json fa18c-parked.glb
python3 check.py fa18c GAME.glb GAME.json STANCES.json fa18c-parked.plain.glb
```

A folded one is built and checked in the same way, `fa18c-folded` in place of `fa18c` but for the game's own model.

The last step packs it, and fails if the packed file does not hold all the unpacked one does; `build.py --pack
OUT.plain.glb OUT.glb` does that step alone. `check.py` reads the unpacked one.

It takes about five minutes and 4 GB, so through `claude/scripts/remote.py` or `heavy.py`. The packed model goes to
`web/src/assets/<type>-parked.glb`. One not yet approved lies beside it as `<type>-parked-new.glb`, out of git, and is
used where there is no finished one. Build a type's again, its folded one with it, when its own model changes, and all of them
when a flight model's gear does (`stances.json`; `parked_test.go` fails when it is out of date).
