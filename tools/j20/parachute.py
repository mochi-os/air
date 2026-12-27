# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the J-20's braking parachutes (claude/plans/air-j20.md): one rope out of the drum in its spine, and from its end
# two canopies side by side, each a cross of two strips with every arm split down its middle, on four straps. Sizes are
# facts.json's "parachute". numpy and Pillow.
#
# Frame, metres: y down the pair's own axis from the drum, x up and z to starboard as the jet stands. The filled canopies
# are the mesh and each stage of their filling a morph shape of it (game/drogue.ts draws them).
#
# usage: python3 -B parachute.py OUT.glb OUT.json
import io
import json
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import numpy as np
from PIL import Image

C = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())["parachute"]
PANEL, HALF, LONG = C["panel"], C["wide"] / 2, C["long"] / 2     # a panel's side, and half a strip's width and length in panels
ROPE, STRAP = C["rope"], C["strap"]
STEP = 0.25     # panels between the points of the cloth
# How they fill, guessed: each stage's time from the handle (the flight core's: drawn out by 0.7 s, full 0.9 after); the way the
# cloth runs, degrees from square across the line, at KNOTS panels from the vent; how far each line leans out; and how much of
# its width an arm keeps at its hem
KNOTS = (0, 1.5, 3.5, 5, 6.5, 8, LONG)
STAGES = {
	"drawn": (0.7, (62, 86, 89, 90, 90, 90, 90), 0.06, 0.8),
	"mouth": (0.95, (30, 58, 80, 89, 94, 96, 95), 0.25, 0.7),
	"half": (1.25, (10, 26, 50, 72, 90, 97, 99), 0.7, 0.7),
	"full": (1.6, C["turn"], 1.0, C["hem"]),
}
GROUND = "ground"     # the shape they lie in once they have been let go
# Shares of light in linear light, against the white straps beside them in j20-61025-drag-parachutes, taken as 0.75: the cloth's
# inside 0.54, 0.043, 0.014 and its outside the same between sun and shade; the lines' where they lie together
CLOTH, SEAM, PALE, LINE, WEBBING, BAG = (0.6, 0.05, 0.016), (0.035, 0.012, 0.01), (0.66, 0.26, 0.12), (0.7, 0.42, 0.17), (0.75, 0.73, 0.7), (0.05, 0.07, 0.04)
SHEET = (512, 1536)     # half a strip's width by half its length


def smooth(t):
	t = np.clip(t, 0, 1)
	return t * t * (3 - 2 * t)


def profile(shape):
	# How far out from the vent and how far back toward the jet the cloth has run at each length along it, panels
	fine = np.linspace(0, LONG + 2, 4001)
	turn = np.radians(monotone(KNOTS, STAGES[shape][1], fine))
	run = lambda f: np.concatenate([[0], np.cumsum((f[1:] + f[:-1]) / 2 * np.diff(fine))])
	out, deep = run(np.cos(turn)), run(np.sin(turn))
	return lambda s: (np.interp(s, fine, out), np.interp(s, fine, deep), np.interp(s, fine, turn))


def monotone(x, y, at):
	# A monotone cubic through the knots (Fritsch-Carlson), held past its ends
	x, y = np.array(x, float), np.array(y, float)
	d = np.diff(y) / np.diff(x)
	m = np.concatenate([[d[0]], np.where(d[1:] * d[:-1] > 0, 2 * d[1:] * d[:-1] / np.where(d[1:] + d[:-1] == 0, 1, d[1:] + d[:-1]), 0), [d[-1]]])
	at = np.clip(at, x[0], x[-1])
	i = np.clip(np.searchsorted(x, at, "right") - 1, 0, len(d) - 1)
	h, t = x[i + 1] - x[i], (at - x[i]) / (x[i + 1] - x[i])
	return (1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h * m[i] + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h * m[i + 1]


def spread(shape, along, across):
	# Where cloth `along` an arm and `across` it (panels from the middle of the cross, the arm the longer way) stands: out along the
	# arm, across it, and back toward the jet. Between two tapes it swells out; beside its split it curls away from the middle
	run, keep = profile(shape), STAGES[shape][3]
	side, across = np.where(across < 0, -1.0, 1.0), np.abs(across)
	base = np.hypot(np.minimum(along, HALF), across)
	on = np.maximum(along - HALF, 0)
	s = base + on
	s = s - (base - np.minimum(along, HALF)) * 0.6 * smooth(on / (LONG - HALF))     # the lines draw an arm's hem nearly level
	out0, _, _ = run(base)
	out, deep, turn = run(s)
	share = np.where(base > 1e-9, 1 / np.maximum(base, 1e-9), 0)
	x = np.minimum(along, HALF) * share * out0 + np.where(on > 0, out - run(base)[0], 0)
	narrow = 1 - (1 - keep) * smooth(on / (LONG - HALF) * 1.15)
	# full panels stand between tapes at a half, one and a half and so on; the two halves at the middle hang free along the split
	cell = np.where(across > 0.5, (across - 0.5) % 1.0, 0)
	chord = narrow * np.where(base > 0, share * out0, 1)
	chord = np.where(across > 0.5, np.minimum(chord, 1), 1)
	lift = np.minimum(np.sqrt(np.maximum(3 * chord * (1 - chord), 0) / 8), 0.3 * np.maximum(chord, 0.3)) * 4 * cell * (1 - cell)
	loose = smooth(on / 2.5) * np.where(across < 0.5, 1 - across / 0.5, 0)
	lift = lift + 0.12 * loose + 0.05 * 4 * cell * (1 - cell)
	draw = smooth((on - (LONG - HALF - 1)) / 1) * np.where(across > 0.5, 4 * cell * (1 - cell), 0)     # between two lines the hem stands back
	y = across * share * out0 * narrow + C["split"] / 2 * loose * np.minimum(chord, 1)
	x, deep = x + lift * np.sin(turn) - C["scallop"] * draw * np.cos(turn), deep - lift * np.cos(turn) - C["scallop"] * draw * np.sin(turn)
	return x, side * y, deep


def cross():
	# The cloth as it lies flat, in panels: its points, which side of a split each is on, its triangles, and each point's place on
	# the sheet. Its middle is cut round for the vent
	index, points, faces = {}, [], []

	def at(u, v, side=0):
		key = (round(u * 1000), round(v * 1000), side)
		if key not in index:
			index[key] = len(points)
			points.append((u, v, side))
		return index[key]

	n = round(HALF / STEP)
	for i in range(-n, n):
		for j in range(-n, n):
			if abs(i + 0.5) * STEP < 0.5 and abs(j + 0.5) * STEP < 0.5:
				continue
			a, b, c, d = (at(p * STEP, q * STEP) for p, q in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)))
			u, v = (i + 0.5) * STEP, (j + 0.5) * STEP
			down = u * v > 0 if abs(abs(u) - abs(v)) < 1e-6 else (i + j) % 2     # the paint folds back at the diagonals, which no triangle may cross
			faces += [(a, b, c), (a, c, d)] if down else [(a, b, d), (b, c, d)]
	for way in ((1, 0), (0, 1), (-1, 0), (0, -1)):
		for i in range(round((LONG - HALF) / 0.5)):
			for j in range(-n, n):
				half = 1 if j >= 0 else -1
				corner = []
				for p, q in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
					along, across = HALF + p * 0.5, q * STEP
					corner.append(at(along * way[0] - across * way[1], along * way[1] + across * way[0], half * (1 + 2 * abs(way[1])) if q == 0 and p > 0 else 0))
				a, b, c, d = corner
				faces += [(a, b, c), (a, c, d)] if (i + j) % 2 else [(a, b, d), (b, c, d)]
	ring, square = [], [(-0.5 + k * STEP, -0.5) for k in range(4)] + [(0.5, -0.5 + k * STEP) for k in range(4)] + [(0.5 - k * STEP, 0.5) for k in range(4)] + [(-0.5, 0.5 - k * STEP) for k in range(4)]
	for u, v in square:
		r = C["vent"] / PANEL / np.hypot(u, v)
		ring.append((at(u * r, v * r), at(u, v)))
	for (a, b), (d, c) in zip(ring, ring[1:] + ring[:1]):
		faces += [(a, b, c), (a, c, d)]
	points = np.array(points, float)
	p = points[np.array(faces)][:, :, :2]
	turn = (p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0])
	faces = np.array([f if t > 0 else f[::-1] for f, t in zip(faces, turn)])
	flat = np.abs(points[:, :2])
	return points, faces, np.stack([flat.min(1) / HALF, flat.max(1) / LONG], 1)


FLAT, FACES, PLACES = cross()


def filled(shape, flat):
	# Points of the flat cross as one canopy stands in a shape: about its own line, metres, y back toward the jet from its vent
	u, v, side = flat[:, 0], flat[:, 1], flat[:, 2] if flat.shape[1] > 2 else np.zeros(len(flat))
	up = np.abs(v) > np.abs(u)     # on an arm that runs this way
	along, way = np.where(up, np.abs(v), np.abs(u)), np.where(up, np.sign(v), np.sign(u))
	across = np.where(up, -u * way, v * way)
	across = np.where((across == 0) & (side != 0), np.sign(side) * 1e-9, across)
	middle = (across == 0) & (along > HALF)
	x, y, deep = spread(shape, along, across)
	y = np.where(middle, 0, y)
	return np.stack([np.where(up, -y * way, x * way), deep, np.where(up, x * way, y * way)], 1) * PANEL


def lines(shape):
	# Where one canopy's lines are made fast: by arm, at its hem on the tapes
	tapes = [k + 0.5 for k in range(round(HALF - 0.5) + 1)]
	out = []
	for way in ((1, 0), (0, 1), (-1, 0), (0, -1)):
		flat = np.array([(LONG * way[0] - q * way[1], LONG * way[1] + q * way[0], 0) for q in [-t for t in reversed(tapes)] + tapes], float)
		out.append(filled(shape, flat))
	return np.array(out)


def hem(shape):
	points = lines(shape).reshape(-1, 3)
	return points[:, 1].mean(), np.hypot(points[:, 0], points[:, 2]).mean()


def placed(shape, which):
	# How one of the pair stands: a turn about its own line, then the line's lean from the rope's end, and how far its vent lies
	# from there. What holds it is as long in every shape
	aside, rise, roll = (C["canopies"][which][k] for k in ("aside", "rise", "roll"))
	lean, deep = STAGES[shape][2], hem(shape)
	full = hem("full")
	length = np.hypot(C["reach"] - ROPE, full[1])     # from the rope's end to a hem
	far = np.sqrt(length ** 2 - deep[1] ** 2) + deep[0]     # from there to the vent
	way = np.array([lean * rise, C["reach"] - ROPE + full[0], lean * aside])
	way /= np.linalg.norm(way)
	across = np.cross([1.0, 0, 0], way)
	across /= np.linalg.norm(across)
	top = np.cross(way, across)
	q = np.radians(roll)
	return np.stack([top * np.cos(q) + across * np.sin(q), -way, across * np.cos(q) - top * np.sin(q)], 1), np.array([0, ROPE, 0]) + way * far


def stood(shape, which, points):
	turn, at = placed(shape, which)
	return points @ turn.T + at


def fallen(p):
	# Let go and lying on its side: x is up from the ground, guessed
	return np.stack([0.05 * p[:, 0] + 0.09 + 0.04 * np.sin(p[:, 2] / 0.19 + p[:, 1] / 0.27) * np.minimum(np.hypot(p[:, 0], p[:, 2]) / 0.3, 1), p[:, 1], 1.1 * p[:, 2]], 1)


def cords(paths, radius, sides=3):
	# Cords along paths of points
	points, faces, places = [], [], []
	for path in np.asarray(paths, float):
		way = np.gradient(path, axis=0)
		way /= np.linalg.norm(way, axis=1, keepdims=True) + 1e-9
		aside = np.cross(way, np.where(np.abs(way[:, 2:]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]]))
		aside /= np.linalg.norm(aside, axis=1, keepdims=True)
		other = np.cross(way, aside)
		base = len(points) * sides
		for i, p in enumerate(path):
			points.append([p + radius * (np.cos(q) * aside[i] + np.sin(q) * other[i]) for q in 2 * np.pi * np.arange(sides) / sides])
			places += [(k / sides, i % 2) for k in range(sides)]
			if i:
				for k in range(sides):
					a, b = base + (i - 1) * sides + k, base + (i - 1) * sides + (k + 1) % sides
					faces += [(a, a + sides, b + sides), (a, b + sides, b)]
	return np.array(points).reshape(-1, 3), np.array(faces), np.array(places, float)


def webbing(paths, wide, thick):
	# Flat straps along straight runs, broad side up, closed at their ends
	points, faces, places = [], [], []
	for start, end in paths:
		way = (end - start) / np.linalg.norm(end - start)
		across = np.cross([1.0, 0, 0], way)
		across /= np.linalg.norm(across)
		up = np.cross(way, across)
		corner = [across * a * wide / 2 + up * b * thick / 2 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
		for a, b, c, d in [(start + corner[k], start + corner[(k + 1) % 4], end + corner[(k + 1) % 4], end + corner[k]) for k in range(4)] + [tuple(start + c for c in corner[::-1]), tuple(end + c for c in corner)]:
			base = len(points)
			points += [a, b, c, d]
			places += [(0, 0), (1, 0), (1, 8), (0, 8)]
			faces += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
	points, faces = np.array(points), np.array(faces).reshape(len(paths), 12, 3)
	for k in range(len(paths)):
		middle = points[24 * k:24 * k + 24].mean(0)
		p = points[faces[k]] - middle
		if np.einsum("ij,ij->i", np.cross(p[:, 0], p[:, 1]), p[:, 2]).sum() < 0:
			faces[k] = faces[k][:, ::-1]
	return points, faces.reshape(-1, 3), np.array(places, float)


def ribbons(shape, which):
	# The tapes across every split, and the two across the vent
	points, faces, places = [], [], []
	low = "half" if shape == GROUND else shape
	rows = [HALF + 1 + k for k in range(round(LONG - HALF) - 1)]
	pairs = [[(a * way[0] - s * w * way[1], a * way[1] + s * w * way[0], s * (1 + 2 * abs(way[1]))) for s, w in ((-1, 0), (1, 0))] for way in ((1, 0), (0, 1), (-1, 0), (0, -1)) for a in rows]
	vent = C["vent"] / PANEL
	pairs += [[(-vent, 0, 0), (vent, 0, 0)], [(0, -vent, 0), (0, vent, 0)]]
	ends = stood(low, which, filled(low, np.array(pairs, float).reshape(-1, 3))).reshape(-1, 2, 3)
	turn, _ = placed(low, which)
	for a, b in ends:
		over = b - a
		size = np.linalg.norm(over)
		over = over / size if size > 1e-6 else turn[:, 0]
		aside = np.cross(over, turn[:, 1])
		aside = aside / max(np.linalg.norm(aside), 1e-9) * C["tie"] / 2
		base = len(points)
		points += [a - aside, a + aside, b + aside, b - aside]
		places += [(0, 0), (0, 1), (1, 1), (1, 0)]
		faces += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
	points = np.array(points)
	return (fallen(points) if shape == GROUND else points), np.array(faces), np.array(places, float)


def limp(start, way, length, radius, seed, turns=5, columns=12, rows=10):
	# The bag and small parachute that drew one out: empty cloth hanging along a line, in folds
	grain = np.random.default_rng(seed)
	phase = grain.uniform(0, 2 * np.pi, 3)
	size = radius * np.interp(np.linspace(0, 1, rows), [0, 0.1, 0.35, 0.5, 0.6, 0.85, 1], [0.15, 0.8, 1.0, 0.7, 0.35, 0.9, 0.3])
	across = np.cross([1.0, 0, 0], way)
	across /= np.linalg.norm(across)
	up, q = np.cross(way, across), np.linspace(0, 2 * np.pi, columns, endpoint=False)
	rings = []
	for i, s in enumerate(size):
		t = i / (rows - 1)
		r = s * (1 + 0.25 * np.cos(turns * q / 2 + phase[0] + 2.2 * t) + 0.15 * np.cos(turns * q + phase[1] - 3 * t))
		rings.append(start + way * length * t + r[:, None] * (np.cos(q)[:, None] * across + 0.8 * np.sin(q)[:, None] * up))
	rings, faces = np.array(rings), []
	for i in range(rows - 1):
		for k in range(columns):
			b, c = i * columns + k, i * columns + (k + 1) % columns
			faces += [(b, b + columns, c + columns), (b, c + columns, c)]
	points, faces = rings.reshape(-1, 3), np.array(faces)
	middle = points.mean(0)
	if np.einsum("ij,ij->i", np.cross(points[faces[:, 0]] - middle, points[faces[:, 1]] - middle), points[faces[:, 2]] - middle).sum() < 0:
		faces = faces[:, ::-1]
	return points, faces, np.stack([np.tile(np.arange(columns) / columns, rows), np.repeat(np.linspace(0, 1, rows), columns)], 1)


def assembled(shape):
	# {part: (points, faces, places)} in one shape; the parts' faces are the same in all
	low = "half" if shape == GROUND else shape
	end, joined = np.array([0, ROPE, 0.0]), lambda parts: (np.concatenate([p for p, _, _ in parts]), np.concatenate([f + sum(len(q[0]) for q in parts[:i]) for i, (_, f, _) in enumerate(parts)]), np.concatenate([u for _, _, u in parts]))
	cloth, strings, straps, tapes, bags = [], [], [(np.array([0, -0.1, 0.0]), end)], [], []
	for which in range(2):
		cloth.append((stood(low, which, filled(low, FLAT)), FACES, PLACES))
		for arm in lines(low):
			made = stood(low, which, arm)
			way = made.mean(0) - end
			gather = end + way / np.linalg.norm(way) * STRAP
			straps.append((end, gather))
			strings += [np.array([gather, m]) for m in made]
		tapes.append(ribbons(low, which))
		turn, vent = placed(low, which)
		way = -turn[:, 1] + np.array([-0.35, 0, 0]) * (low in ("half", "full"))     # it hangs a little once the air behind the canopy is still
		way /= np.linalg.norm(way)
		strings.append(np.array([vent, vent + way * 0.7]))
		bags.append(limp(vent + way * 0.65, way, C["bag"], 0.16, 3 + which))
	cloth = joined(cloth)
	parts = {"parachute_inside": cloth, "parachute_outside": (cloth[0], cloth[1][:, ::-1], cloth[2]), "parachute_line": cords(strings, C["line"] / 2), "parachute_tape": joined(tapes),
		"parachute_strap": webbing(straps, C["webbing"][0], C["webbing"][1]), "parachute_bag": joined(bags)}
	return {name: (fallen(p), f, u) for name, (p, f, u) in parts.items()} if shape == GROUND else parts


def normals(p, faces):
	n, turned = np.zeros_like(p), np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
	for k in range(3):
		np.add.at(n, faces[:, k], turned)
	return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def encoded(linear):
	c = np.clip(np.asarray(linear, float), 0, 1)
	return np.round(255 * np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)).astype(np.uint8)


def painted(inside):
	# Half a strip's width by half its length: the cloth, each panel its own shade, and on the inside the black tapes round every
	# panel and up its middle, on the outside their pale stitching
	across, down = SHEET
	grain = np.random.default_rng(6)
	u, v = (np.arange(across) + 0.5) / across * HALF, (np.arange(down) + 0.5) / down * LONG
	texel = LONG / down
	cover = lambda distance, half: np.clip((half - distance) / texel + 0.5, 0, 1)
	near = lambda x: np.abs(x - np.floor(x) - 0.5)     # the tapes lie at a half, one and a half and so on
	tape = C["tape"] / PANEL / 2 * (1 if inside else 0.45)
	mark = np.maximum(np.maximum(cover(near(u), tape), cover(u, tape))[None], cover(near(v), tape)[:, None])
	binding = np.maximum(cover(HALF - u, 0.05)[None] * (v > HALF)[:, None], cover(LONG - v, 0.05)[:, None])
	tone = grain.normal(1, 0.035, (round(LONG) + 1, round(HALF) + 1))[np.floor(v + 0.5).astype(int)][:, np.floor(u + 0.5).astype(int)]
	coarse = np.asarray(Image.fromarray(grain.normal(0, 1, (down // 24, across // 24)).astype(np.float32)).resize((across, down), Image.BICUBIC))
	shade = tone * (1 + 0.03 * coarse + 0.012 * grain.normal(0, 1, (down, across)))
	colour = np.array(CLOTH) * shade[..., None]
	colour = colour + (np.array(SEAM if inside else PALE) - colour) * mark[..., None]
	return colour + (np.array(PALE) - colour) * binding[..., None]


def plain(tone, seed, ribs=0):
	# A small sheet of woven stuff
	grain = np.random.default_rng(seed)
	coarse = np.asarray(Image.fromarray(grain.normal(0, 1, (6, 6)).astype(np.float32)).resize((64, 64), Image.BICUBIC))
	share = 1 + 0.05 * coarse + 0.02 * grain.normal(0, 1, (64, 64)) + (0.07 * np.cos(2 * np.pi * ribs * (np.arange(64) + 0.5) / 64)[None] if ribs else 0)
	return np.array(tone)[None, None] * share[..., None]


SHEETS = {"parachute_inside": lambda: painted(True), "parachute_outside": lambda: painted(False), "parachute_line": lambda: plain(LINE, 1), "parachute_tape": lambda: plain(SEAM, 2),
	"parachute_strap": lambda: plain(WEBBING, 3, 6), "parachute_bag": lambda: plain(BAG, 4)}


def written(out):
	blob, views, accessors, meshes, materials, images = bytearray(), [], [], [], [], []

	def view(data, target=None):
		while len(blob) % 4:
			blob.append(0)
		views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), **({"target": target} if target else {})})
		blob.extend(data)
		return len(views) - 1

	def accessor(array, kind, target=34962):
		a = np.asarray(array)
		a = a.astype(np.uint32 if a.dtype.kind in "iu" else np.float32)
		entry = {"bufferView": view(a.tobytes(), target), "componentType": 5125 if a.dtype == np.uint32 else 5126, "count": len(a), "type": kind}
		if kind == "VEC3":
			entry |= {"min": a.min(0).tolist(), "max": a.max(0).tolist()}
		accessors.append(entry)
		return len(accessors) - 1

	base, shapes = assembled("full"), {name: assembled(name) for name in [*(s for s in STAGES if s != "full"), GROUND]}
	for name, (points, faces, places) in base.items():
		image = io.BytesIO()
		Image.fromarray(encoded(SHEETS[name]())).save(image, "PNG", optimize=True)
		images.append({"bufferView": view(image.getvalue()), "mimeType": "image/png", "name": name})
		materials.append({"name": name, "doubleSided": name == "parachute_tape", "pbrMetallicRoughness": {"baseColorTexture": {"index": len(images) - 1}, "metallicFactor": 0, "roughnessFactor": 0.85}})
		rest = normals(points, faces)
		meshes.append({"name": name, "primitives": [{"attributes": {"POSITION": accessor(points, "VEC3"), "NORMAL": accessor(rest, "VEC3"), "TEXCOORD_0": accessor(places, "VEC2")},
			"indices": accessor(faces.reshape(-1), "SCALAR", 34963), "material": len(materials) - 1,
			"targets": [{"POSITION": accessor(shapes[s][name][0] - points, "VEC3"), "NORMAL": accessor(normals(shapes[s][name][0], faces) - rest, "VEC3")} for s in shapes]}],
			"weights": [0.0] * len(shapes), "extras": {"targetNames": list(shapes)}})
	while len(blob) % 4:
		blob.append(0)
	document = {"asset": {"version": "2.0", "generator": "Mochi", "copyright": "© 2026 Mochisoft OÜ, AGPL-3.0-only"}, "scene": 0, "scenes": [{"nodes": [0]}],
		"nodes": [{"name": "parachute", "children": list(range(1, len(meshes) + 1))}, *({"name": m["name"], "mesh": i} for i, m in enumerate(meshes))],
		"meshes": meshes, "materials": materials, "images": images, "samplers": [{"wrapS": 10497, "wrapT": 10497}],
		"textures": [{"source": i, "sampler": 0} for i in range(len(images))], "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
	text = json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode()
	text += b" " * (-len(text) % 4)
	Path(out).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))
	return sum(len(f) for _, f, _ in base.values())


def layout():
	# What the engine draws them by, in metres and seconds (drogue.ts Layout): the hem's plane and the least the pair clears the
	# ground by are the filled cloth's own
	cloth, drawn = assembled("full")["parachute_inside"][0], assembled("drawn")["parachute_inside"][0]
	made = np.concatenate([stood("full", k, lines("full").reshape(-1, 3)) for k in range(2)])
	radius, plane = float(-cloth[:, 0].min()), float(made[:, 1].mean())
	at = ROPE + STRAP
	vent = np.mean([placed("full", k)[1][1] for k in range(2)])
	return {"stages": [[at_, name] for name, (at_, *_) in STAGES.items()], "ground": GROUND, "strap": round(at, 3), "lines": round(float(np.hypot(plane - at, radius)), 3), "radius": round(radius, 3),
		"crown": round(float(vent), 3), "drawn": round(float(drawn[:, 1].max()), 3)}


if __name__ == "__main__":
	count = written(sys.argv[1])
	Path(sys.argv[2]).write_text(json.dumps(layout(), indent="\t") + "\n")
	run = profile("full")
	fine = np.linspace(0, LONG, 500)
	x, _, deep = spread("full", fine, np.full(500, 1.0))
	area = (2 * C["wide"] * C["long"] - C["wide"] ** 2) * PANEL ** 2
	print(f"{count} triangles; {area:.1f} m² of cloth in each; {2 * PANEL * x.max():.2f} m across, its hems {2 * PANEL * x[-1]:.2f} m, {PANEL * deep.max():.2f} m deep")
