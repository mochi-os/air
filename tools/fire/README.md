# Fire

The pictures the game draws bursts, fires, smoke and columns of water from (`web/src/game/billow.ts`): burning fuel and smoke
simulated in Blender, and what the sea throws up as falling drops. Each picture keeps how the smoke takes the light from six
sides, how much it hides and how hot it glows, so that the game lights it by its own sun, moon and flames.

- `sim.py`: one burst simulated in Blender (Mantaflow): `fuel`, `crack` (a warhead), `billow`, `flame`, `earth`. Its table holds
  each kind's settings, chosen by eye against film of the real thing: guesses.
- `throw.py`: `spout`, the column a bomb raises at sea.
- `bake.py`: what a burst shows from its side, frame by frame, as the game's pictures or as one sheet to look at.
- `burst.sh`: both of those for one burst, into `bursts/` (ignored).
- `sheets.json`: the bursts packed, how many frames of each, its height over its width and where its foot is.
- `pack.py`: the pictures as two compressed arrays, `web/public/effects/billow-shape.ktx2` and `billow-light.ktx2`, and the list
  of what is where, `web/src/game/billow.json`.

## Rebuild

A burst takes from two to fifteen minutes. Each runs by itself, here through `heavy.py` or on another machine:

    claude/scripts/remote.py --send apps/air/tools/fire --back apps/air/tools/fire/bursts/fuel-5-1.npz --memory 6 -- apps/air/tools/fire/burst.sh fuel 5 88 64 80 1.2

The rest: `fuel 6 88 64 80 1.2`, `crack 5 104 40 45 1.0`, `billow 3` and `billow 4 96 48 45 1.0`, `earth 3 96 48 60 1.0`,
`flame 3 80 72 60 1.0` (its thinnest, `flame-3-0.6.npz`, is the one packed), `spout 7 0 48 16`. Then, two processes side by side:

    claude/scripts/heavy.py 1.5 -- python3 apps/air/tools/fire/pack.py apps/air/tools/fire/sheets.json apps/air/web/public/effects apps/air/web/src/game/billow.json shape
    claude/scripts/heavy.py 1.5 -- python3 apps/air/tools/fire/pack.py apps/air/tools/fire/sheets.json apps/air/web/public/effects apps/air/web/src/game/billow.json light

`fire.ts` holds how each burst is put together from these, in metres and seconds; its figures are guesses but where one says
its source. `claude/scripts/air/boomcheck.py` looks at them in the game.
