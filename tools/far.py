#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""A store's, rack's or pod's distant model, which the game draws in one call from the size on screen where nobody can
tell it from the model (engine.ts round_stage). It is shaped by fa18c/decimate.py from the closed solid a flood from
outside leaves of the model, since a store of many open panels collapses into shards, coloured from the model's own
paint, and checked against it. One file holds a store's two shapes where its tail, wings or fins open: KIND, as it hangs,
and KIND_open. A rocket has the open one alone, under its own name: hung, it is out of sight in its pod. A pod's KIND
has every rocket in its tubes, whose model lies beside its own, and its KIND_open none.

Usage: far.py KIND MODEL.glb POINTS.json FAR.glb      MODEL.glb the build before its pictures are packed, its Blender in $BLENDER
       far.py --check KIND MODEL.glb POINTS.json FAR.glb      an unpacked one already made
Then pack it (gltfpack-native -i FAR.glb -o PACKED.glb -cc -kn), install it as KIND-far-new.glb beside the model (KIND-far.glb once that has shipped as KIND.glb), build the
client, and let claude/scripts/air/stagemeasure.py --write rounds=KIND find the size it takes over at."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def loaded(name):
	spec = importlib.util.spec_from_file_location(name, HERE / "fa18c" / f"{name}.py")
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


stages, farcheck = loaded("stages"), loaded("farcheck")

GRID = 0.012       # metres, the flood's at most: a sheet fin is a cell or two thick, and a body two dozen across
ACROSS = 40        # the flood's cells across the narrowest way through a small store, a rocket, whose grid is finer
FLOOD = {"lau61": 0.006}     # and where that is too coarse: the arm in each of its empty tubes grows to a cell across and stops the tube
TRIANGLES = 600     # a shape's, where BUDGET does not say: what one draw call holds hardly counts beside the call
BUDGET = {"hydra70": 160, "zuni": 200, "apkws": 600, "lau61": 8500, "lau61_open": 2400, "lau10": 2100, "lau10_open": 600, "lau131": 3500, "lau131_open": 900, "lau131-apkws": 3500, "lau131-apkws_open": 900, "lau68": 3500, "lau68_open": 900, "bru33": 1000, "bru55": 1000, "bsu86": 1000}
ROCKET = {"lau61": "hydra70", "lau10": "zuni", "lau131": "hydra70", "lau131-apkws": "apkws", "lau68": "apkws"}     # what each pod is loaded with
BANDS = {"lau61": 12, "lau10": 12, "lau131": 12, "lau131-apkws": 12, "lau68": 12}     # pods whose rockets show in their tubes, each drawn as a round body of so many bands
                   # (turned): shaped with the pod, their noses lose the rings their paint changes at
SIDES = 10         # a round body's: less than SMOOTH (fa18c/decimate.py) from one to the next, so that it shades round
VIEWS = [(a, 0) for a in range(0, 360, 45)] + [(a, e) for e in (-50, 50) for a in range(45, 360, 90)] + [(0, 90), (0, -90)]     # degrees round it and above it, that it is compared from
ASTRAY = 0.02       # how much of an outline may stand more than a cell of the grid off the model's, or be missing by more: a sheet
                   # fin seen edge on is thinner than a cell
SHADE = 0.03       # linear: how far its mean colour may stray from the model's in any view
FINER = 2          # pixels to a cell of the grid that colours are compared by: a face narrower than a pixel counts as one across, as
                   # the rims of a pod's tubes are at a cell each


def shapes(kind, document):
	"""Each shape the kind is drawn in at a distance, by its name in the file: the drives that pose the model for it."""
	drives = {joint["drive"] for joint in document.get("joints", {}).values()}
	if "seal" in document.get("joints", {}):
		return {kind: {"open": 1}}
	return {kind: {}, f"{kind}_open": {"open": 1}} if "open" in drives or "tubes" in document["points"] else {kind: {}}


def rocket_of(kind, source):
	"""The file of the rocket a pod is loaded with, beside the pod's own: the finished one where there is one, or <name>-new.glb while it is made."""
	finished = Path(source).with_name(f"{ROCKET[kind]}.glb")
	return finished if finished.exists() else finished.with_name(f"{ROCKET[kind]}-new.glb")


def loaded_with(rocket, tubes):
	"""A rocket's triangles and their colours in each of a pod's tubes."""
	tris, colours = rocket
	return np.concatenate([tris + np.array(tube["place"]) for tube in tubes]), np.tile(colours, (len(tubes), 1, 1))


def turned(tris, colours, bands):
	"""A round body along x as a closed shape of so many bands, cut where its outline and its paint turn, each in its own mean colour."""
	points, paint, ways = samples = sampled(tris, colours, 0.0007)
	radius = np.hypot(points[:, 1], points[:, 2])
	outward = (ways[:, 1:] * points[:, 1:]).sum(1) >= 0
	points, paint, radius = points[outward], paint[outward], radius[outward]
	first, last = points[:, 0].min(), points[:, 0].max()
	cells = int((last - first) / 0.003)
	places = np.linspace(first, last, cells + 1)
	at = np.clip(((points[:, 0] - first) / (last - first) * cells).astype(int), 0, cells - 1)
	edge = np.zeros(cells)
	np.maximum.at(edge, at, radius)
	outer = radius > edge[at] - 0.004     # not what lies under the skin, a nozzle in its tube
	count = np.bincount(at[outer], minlength=cells)
	shade = np.stack([np.bincount(at[outer], paint[outer][:, k], cells) for k in range(3)], 1) / np.maximum(count, 1)[:, None]
	edge, shade = (np.array([k[max(np.flatnonzero(count[:n + 1]), default=np.flatnonzero(count)[0])] for n in range(cells)]) for k in (edge, shade))
	# the cuts that leave the least astray: how far each cell's radius lies off its band's straight side, as a share of the
	# body's, and its paint off the band's mean
	ends = np.r_[edge[0], np.maximum(edge[:-1], edge[1:]), edge[-1]]
	sums = np.vstack([np.zeros(4), np.cumsum(np.c_[shade, (shade ** 2).sum(1)], 0)])
	cost = np.full((cells + 1, cells + 1), np.inf)
	for start in range(cells):
		for end in range(start + 1, cells + 1):
			side = np.interp(np.arange(start, end) + 0.5, [start, end], [edge[start], edge[end - 1]])
			total = sums[end] - sums[start]
			cost[start, end] = (((edge[start:end] - side) / edge.max()) ** 2).sum() + total[3] - (total[:3] ** 2).sum() / (end - start)
	best, back = cost[0].copy(), []
	for _ in range(bands - 1):
		through = best[:, None] + cost
		back.append(through.argmin(0))
		best = through.min(0)
	cuts = [cells]
	for step in reversed(back):
		cuts.append(step[cuts[-1]])
	cuts = [0] + cuts[::-1]
	angles = np.arange(SIDES) * 2 * np.pi / SIDES
	round_as = np.sqrt(2 * np.pi / SIDES / np.sin(2 * np.pi / SIDES))     # as much in its section as the circle has
	across = round_as * np.stack([np.cos(angles), np.sin(angles)], 1)

	def ring(place, size):
		return np.c_[np.full(SIDES, place), across * size]

	out, worn = [], []

	def close(a, b, colour):
		for n in range(SIDES):
			m = (n + 1) % SIDES
			out.extend([[a[n], a[m], b[m]], [a[n], b[m], b[n]]])
			worn.extend([colour] * 2)

	middle = [np.array([[places[k], 0.0, 0.0]] * SIDES) for k in (0, -1)]
	before = middle[0]
	caps = []
	for way, rim in ((180, edge[0]), (0, edge[-1])):     # an end wears what an eye behind or ahead sees within its rim
		there, picture = seen(samples, (way, 0), np.array([(first + last) / 2, 0.0, 0.0]), 0.001, 200)
		caps.append(picture[there & (np.hypot(*(np.indices(there.shape) - 99.5)) * 0.001 < rim)].mean(0))
	for start, end in zip(cuts, cuts[1:]):
		here, there = ring(places[start], edge[start]), ring(places[end], edge[end - 1])
		close(before, here, caps[0] if start == 0 else shade[start])     # the step up or down to it
		close(here, there, shade[start:end].mean(0))
		before = there
	close(before, middle[1], caps[1])
	out, worn = np.array(out), np.repeat(np.array(worn)[:, None], 3, 1)
	held = np.linalg.norm(np.cross(out[:, 1] - out[:, 0], out[:, 2] - out[:, 0]), axis=1) > 1e-9
	return out[held], worn[held]


def faces(model, document, drives, pictures):
	"""The model's triangles so posed, and their colours."""
	shown = stages.posed(model, stages.mod.joints({"joints": {}, **document}), drives, pictures)
	return stages.joined([(t, c) for _, t, c, _, _ in shown])


def grid(tris):
	return round(min(GRID, float(np.ptp(tris.reshape(-1, 3), 0).min()) / ACROSS), 4)


def flood(kind, tris):
	"""The grid a shape is flooded and remeshed on; it is checked on the usual one."""
	return FLOOD.get(kind.removesuffix("_open")) or grid(tris)


def budget(kind):
	return BUDGET.get(kind, BUDGET.get(kind.removesuffix("_open"), TRIANGLES))


def sampled(tris, colours, spacing):
	"""Points over every triangle, no further apart than spacing, their colours and their triangle's way out."""
	turned = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	across = np.linalg.norm(np.roll(tris, -1, 1) - np.roll(tris, 1, 1), axis=2).argmax(1)     # the corner across from the longest edge, which the grid runs from
	turn = (across[:, None] + np.arange(3)) % 3
	tris, colours = (np.take_along_axis(k, turn[..., None], 1) for k in (tris, colours))
	cuts = np.ceil(np.linalg.norm(tris[:, 1:] - tris[:, :1], axis=2) / spacing)
	cuts = np.ceil(2 ** (np.ceil(2 * np.log2(np.maximum(cuts, 1))) / 2)).astype(int)     # by steps of a root of two, so that many triangles share a grid
	points, paint, ways = [], [], []
	for n, m in np.unique(cuts, axis=0):
		mine = (cuts == (n, m)).all(1)
		u, v = (k.ravel() for k in np.meshgrid(np.arange(n + 1) / n, np.arange(m + 1) / m))
		shares = np.stack([1 - u - v, u, v], 1)[u + v <= 1 + 1e-9]
		points.append((shares @ tris[mine]).reshape(-1, 3))
		paint.append((shares @ colours[mine]).reshape(-1, 3))
		ways.append(np.repeat(turned[mine], len(shares), 0))
	return np.concatenate(points), np.concatenate(paint), np.concatenate(ways)


def seen(samples, view, middle, pixel, side):
	"""What an eye far off sees of sampled faces, of those turned to it alone as the game draws them: which pixels, and their colours."""
	points, paint, ways = samples
	a, e = np.radians(view)
	toward = np.array([np.cos(e) * np.cos(a), np.sin(e), np.cos(e) * np.sin(a)])
	right = np.array([-np.sin(a), 0.0, np.cos(a)])
	facing = ways @ toward > 0
	points, paint = points[facing] - middle, paint[facing]
	order = np.argsort(points @ toward)
	at = np.floor(np.stack([points @ right, points @ np.cross(toward, right)], 1)[order] / pixel + side / 2).astype(int)
	picture, there = np.zeros((side, side, 3)), np.zeros((side, side), bool)
	picture[at[:, 0], at[:, 1]] = paint[order]     # the nearest last, over what it hides
	there[at[:, 0], at[:, 1]] = True
	return there, picture


def spread(picture):
	"""An outline a pixel wider all round."""
	for axis in (0, 1):
		picture = picture | np.roll(picture, 1, axis) | np.roll(picture, -1, axis)
	return picture


def solid(tris):
	"""Whether triangles close round every piece of themselves, all facing out."""
	places, corners = np.unique(np.round(tris.reshape(-1, 3), 6), axis=0, return_inverse=True)
	corners = corners.reshape(-1, 3)
	corners, tris = (k[(corners != np.roll(corners, 1, 1)).all(1)] for k in (corners, tris))
	edges = np.stack([corners, np.roll(corners, -1, 1)], -1).reshape(-1, 2)
	ways = [np.sort(one * len(places) + other) for one, other in (edges.T, edges.T[::-1])]
	if not np.array_equal(*ways):     # each edge run along as often one way as the other
		return False
	piece = np.arange(len(places))
	while True:
		least = piece[corners].min(1)
		grown = piece.copy()
		np.minimum.at(grown, corners.ravel(), np.repeat(least, 3))
		if np.array_equal(grown, piece):
			break
		piece = grown
	held = np.einsum("ij,ij->i", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])) / 6
	return all(held[piece[corners[:, 0]] == k].sum() > 0 for k in np.unique(piece[corners[:, 0]]))


def judge(kind, far, made):
	"""What is wrong with the far file's shapes against the model's, made as {name: (every face, its colours)}."""
	failures = []
	if sorted(far) != sorted(made):
		return [f"{kind}: holds {sorted(far)}, not {sorted(made)}"]
	for name, (whole, colours) in made.items():
		tris, paint = far[name]
		if not 0 < len(tris) <= budget(name) * 1.05:
			failures.append(f"{name}: {len(tris)} triangles, for {budget(name)}")
			continue
		if not solid(tris):
			failures.append(f"{name}: not closed, or a piece of it inside out")
		corners = whole.reshape(-1, 3)
		frame = (corners.max(0) + corners.min(0)) / 2, grid(whole), int(np.linalg.norm(np.ptp(corners, 0)) / grid(whole)) + 8
		close = frame[0], frame[1] / FINER, frame[2] * FINER
		astray, strays = [], []
		ours, theirs = (sampled(*k, 0.7 * close[1]) for k in ((tris, paint), (whole, colours)))
		for view in VIEWS:
			(here, mine), (there, its) = seen(ours, view, *close), seen(theirs, view, *close)
			strays.append(np.abs((mine - its)[here & there].mean(0)).max() if (here & there).any() else np.inf)
			here, there = (k.reshape(frame[2], FINER, frame[2], FINER).any((1, 3)) for k in (here, there))
			astray.append(((here & ~spread(there)).sum() + (there & ~spread(here)).sum()) / there.sum())
		worst = int(np.argmax(astray))
		if not astray[worst] <= ASTRAY:
			failures.append(f"{name}: {astray[worst]:.1%} of its outline from {VIEWS[worst]} is off the model's")
		dull = int(np.argmax(strays))
		if not strays[dull] <= SHADE:
			failures.append(f"{name}: its colour from {VIEWS[dull]} is {strays[dull]:.3f} off the model's")
		print(f"far: {name}: {len(tris)} triangles for {len(whole)}; at most {astray[worst]:.1%} of an outline astray, from {VIEWS[worst]}, and {strays[dull]:.3f} of colour, from {VIEWS[dull]}")
	return failures


def main(kind, source, points, target, make=True):
	document = json.loads(Path(points).read_text())
	model, pictures = stages.mod.Model(source), stages.atlases(source)
	made = {name: faces(model, document, drives, pictures) for name, drives in shapes(kind, document).items()}
	if kind in ROCKET:
		rocket = rocket_of(kind, source)
		tubes, one = document["points"]["tubes"], faces(stages.mod.Model(rocket), json.loads(rocket.with_suffix(".json").read_text()), {}, stages.atlases(rocket))
		rockets = loaded_with(one, tubes)
		made[kind] = tuple(np.concatenate(pair) for pair in zip(made[kind], rockets))
	if make:
		with tempfile.TemporaryDirectory() as folder:
			def reduced(parts, names):
				stages.write(f"{folder}/parts.glb", parts)
				Path(target).unlink(missing_ok=True)
				subprocess.run([os.environ.get("BLENDER", "blender"), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE / "fa18c" / "decimate.py"), "--",
					f"{folder}/parts.glb", str(target), *(f"{name}={budget(name)}" for name in names)], check=True, stdout=subprocess.DEVNULL)

			parts, shaped = {}, [name for name in made if name not in BANDS]
			for name in shaped:
				whole, colours = made[name]
				cell = flood(name, whole)
				outside, solid = stages.exterior(whole, cell), stages.hull(whole, cell)
				parts |= {name: (whole[outside], colours[outside]), f"{name} solid {cell}": (solid, np.full((len(solid), 3, 3), 0.5, np.float32))}
			reduced(parts, shaped)
			if kind in BANDS:     # its rockets set in the empty pod's shape, and the two written again as they are
				empty = farcheck.load(target)
				reduced({kind: tuple(np.concatenate(pair) for pair in zip(empty[f"{kind}_open"], loaded_with(turned(*one, BANDS[kind]), tubes))), **empty}, made)
	failures = judge(kind, farcheck.load(target), made)
	for failure in failures:
		print("FAIL", failure)
	return failures


if __name__ == "__main__":
	given = [a for a in sys.argv[1:] if a != "--check"]
	if len(given) != 4:
		sys.exit(__doc__)
	sys.exit(1 if main(*given, make="--check" not in sys.argv) else 0)
