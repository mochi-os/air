# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds a parked aircraft's light model (build.py's plain one) to the game's model standing as it does: both drawn from all round, each of
# its three shapes for the size of a pixel it is drawn at when it is first met, in finer ones, so that a rotor's blade seen from its edge is
# not a matter of luck. Three rows a shape:
#   outline   the share of what either shows that the other does not within a pixel round it
#   surface   the share of what both show that lies apart, square to the surface, by more than the shape's faces may be out and a pixel
#   colour    how far apart the two are, in linear light, over blocks of eight pixels: the mean, and what one block in a hundred passes
#
# usage: python3 check.py TYPE GAME.glb POINTS.json STANCES.json LIGHT.plain.glb [FOLDER]
# FOLDER: where to leave, for each shape, a picture of the view it is worst in: the game's model, the light one, and what is wrong
# (red: only one of them shows there; yellow: their depths are apart)
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import same  # noqa: E402

MET = 0.6     # reference pixels a far shape's faces are out by where it takes over (parked.ts MOVED)
NEAR = 0.008     # metres to a pixel for the near one: a fighter filling a screen
MOST = {"outline": 0.004, "surface": 0.01, "mean": 0.02, "worst": 0.12}
WAYS = [(a + 11, e) for e, step in ((-8, 60), (12, 60), (45, 90)) for a in range(0, 360, step)]
BLOCK = 8


def side(places, ways, flat, finish):
	return places, ways / np.maximum(np.linalg.norm(ways, axis=2, keepdims=True), 1e-9), flat, [("aircraft", f) for f in finish]


def light(path, shape):
	"""One of the light model's shapes, and its sheet."""
	glb, parts = same.Glb(path), []
	for name in ("body", "legs"):
		p = glb.document["meshes"][glb.nodes[shape + name]["mesh"]]["primitives"][0]
		index = glb.array(p["indices"])[:, 0].astype(int).reshape(-1, 3)
		parts.append([glb.array(p["attributes"][k]).astype(float)[index] for k in ("POSITION", "NORMAL", "TEXCOORD_0")])
	return side(*(np.concatenate(v) for v in zip(*parts)), ["paint"] * sum(len(p[0]) for p in parts)), same.painted(glb)


def blocks(values, wide):
	n = len(values) // wide * wide
	return values[:n, :n].reshape(n // wide, wide, n // wide, wide, *values.shape[2:])


def widened(mask, by):
	"""What is shown within so many places of it, along either side of the picture."""
	for axis in (0, 1):
		done = 0
		while done < by:
			step = min(by - done, 2 * done + 1)     # what is widened by so many already meets itself again one further on
			mask = mask | np.roll(mask, step, axis) | np.roll(mask, -step, axis)
			done += step
	return mask


def compared(one, two, paints, pixel, off, finer=1, picture=None):
	"""pixel: metres; each is drawn as so many finer ones across."""
	most, pixel = off + pixel, pixel / finer
	finishes = sorted({m for _, m in one[3]} | {"paint"})
	kinds = [np.array([finishes.index(m) for _, m in s[3]] + [-1]) for s in (one, two)]
	corners = one[0].reshape(-1, 3)
	middle, size = (corners.min(0) + corners.max(0)) / 2, same.WINDOW
	either = outline = both = surface = 0
	worst = 0
	tones = []
	for way in WAYS:
		turn, up = np.radians(way)
		eye = np.array([np.cos(turn) * np.cos(up), np.sin(up), np.sin(turn) * np.cos(up)], np.float32)     # as same.looked has it
		views = [same.looked(s, np.zeros(len(s[0]), bool), way, middle, pixel) for s in (one, two)]
		low, high = views[0][1].min((0, 1)) - 4, views[0][1].max((0, 1)) + 4
		for x in np.arange(low[0], high[0], size - 4):
			for y in np.arange(low[1], high[1], size - 4):
				a, b = (same.drawn(s, k, finishes, p, v, np.array([x, y]), size) for s, k, p, v in zip((one, two), kinds, paints, views))
				shows = [v[0] >= 0 for v in (a, b)]
				if not (shows[0] | shows[1]).any():
					continue
				near = [widened(s, finer) for s in shows]
				either += int((shows[0] | shows[1]).sum())
				outline += int((shows[0] & ~near[1]).sum() + (shows[1] & ~near[0]).sum())
				on = shows[0] & shows[1]
				both += int(on.sum())
				close, facing = np.zeros(on.shape, bool), np.abs(a[2] @ eye)
				with np.errstate(invalid="ignore"):
					for depth in same.nearby(b[1]):
						close |= np.abs(depth - a[1]) * facing < most
				surface += int((on & ~close).sum())
				amiss = np.stack([shows[0] & ~near[1] | shows[1] & ~near[0], on & ~close])
				if picture and amiss.sum() > worst:
					worst = amiss.sum()
					faults = np.where(on[..., None], np.uint8(70), np.uint8(20)).repeat(3, 2)
					faults[amiss[1]], faults[amiss[0]] = (255, 220, 0), (255, 40, 40)
					row, column = (np.flatnonzero((shows[0] | shows[1]).any(k)) for k in (1, 0))
					Image.fromarray(np.concatenate([np.clip(v[4], 0, 255).astype(np.uint8)[row[0] : row[-1] + 1, column[0] : column[-1] + 1] for v in (a, b)] + [faults[row[0] : row[-1] + 1, column[0] : column[-1] + 1]], 0)).save(picture)
				full = blocks(on, BLOCK * finer).all((1, 3))
				if full.any():
					shade = [blocks(build.LINEAR[np.clip(v[4], 0, 255)], BLOCK * finer).mean((1, 3))[full] for v in (a, b)]
					tones.append(np.abs(shade[0] - shade[1]).max(1))
	tones = np.concatenate(tones) if tones else np.zeros(1)
	return {"outline": outline / either, "surface": surface / both, "mean": tones.mean(), "worst": np.quantile(tones, 0.99)}, either


def main():
	name, game, points, stances, made, *folder = sys.argv[1:]
	kind, points = build.TYPES[name], json.loads(Path(points).read_text())
	rig, pictures, finish, at, way, flat, _, _ = build.stood(kind, Path(game).resolve(), points, json.loads(Path(stances).read_text())[name])
	finishes = [build.finished(rig.glb.document, m) for m in rig.materials]
	solid = np.array([m.get("alphaMode", "OPAQUE") == "OPAQUE" and not build.UNSEEN.fullmatch(m["name"]) for m in rig.materials])[finish]
	whole = side(at[solid], way[solid], flat[solid], finish[solid].astype(str).tolist())
	paints = {}
	for k, f in enumerate(finishes):
		sheet = build.LINEAR[pictures[f["paint"]]] if f["paint"] is not None else np.ones((1, 1, 3), np.float32)
		paints[str(k)] = (build.encoded(np.clip(sheet * np.array(f["colour"][:3], np.float32), 0, 1)) * 255 + 0.5).astype(np.uint8)
	wrong = 0
	for shape, off in (("", kind.off), ("far_", kind.afar), ("dim_", kind.dim)):
		if not off:
			continue
		two, sheet = light(made, shape)
		fine = NEAR * max(1, kind.off / 0.004)
		pixel = off / MET if shape else fine
		finer = max(1, round(pixel / fine / 1.5))
		found, pixels = compared(whole, two, [paints, sheet], pixel, off, finer, Path(folder[0]) / f"{name}-{shape or 'near_'}amiss.png" if folder else None)
		for row, value in found.items():
			good = value <= MOST[row]
			wrong += not good
			print(f"{'ok  ' if good else 'FAIL'} {name} {shape or 'near_'}{row}: {value:.4f} of {MOST[row]} at most, over {pixels // finer**2} pixels of {pixel * 1000:.0f} mm", flush=True)
	sys.exit(bool(wrong))


if __name__ == "__main__":
	main()
