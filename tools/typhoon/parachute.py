# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Typhoon's braking parachute (claude/plans/air-typhoon.md): the strap, its lines, six rings of cloth held apart by
# tapes, and the small parachute and bag that drew it out, loose behind. Sizes are facts.json's "parachute". numpy and Pillow.
#
# Frame, millimetres until written: y down its own axis from the mouth of its housing on the jet, x and z across. The filled
# canopy is the mesh and each stage of its filling a morph shape of it, cloth and lines keeping their lengths through all.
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
GORES, STRAP = C["gores"], C["strap"]["length"]
# How it fills, guessed: each stage's time from the handle (the flight core's: drawn out by 0.7 s, full 0.9 after) and its cloth's
# radius over the gore's own length, at even steps from the vent to the rim
STAGES = {"drawn": (0.7, (0.02, 0.028, 0.03, 0.03, 0.028)), "mouth": (0.95, (0.03, 0.15, 0.19, 0.17, 0.12)), "half": (1.25, (0.035, 0.24, 0.38, 0.4, 0.33))}
FULL = 1.6
GROUND = "ground"     # the shape it lies in once it has been let go
SAG = {"half": 0.08, "full": 0.17}     # how the loose parts fall away behind it, metres in the first, as fastairZJ936 has them
ACROSS, WITHIN = 7, 4     # points across a gore, and along one ring of it
SHEET = (128, 1024)
# Shares of light in linear light: the cloth's against the jet's side in the same photo, whose own paint is 0.31, by the mean of
# three (commons3248bc458e 0.30, 0.23, 0.11; mod45147966 0.70, 0.62, 0.27; fastairZJ936 0.48, 0.39, 0.16), the rest beside it
CLOTH, TAPE, WEBBING, LIMP, BAG, WHITE = (0.52, 0.42, 0.19), (0.5, 0.43, 0.24), (0.55, 0.52, 0.44), (0.58, 0.55, 0.47), (0.36, 0.27, 0.09), (0.62, 0.6, 0.55)


def full(n=4001):
	# The filled canopy down one seam: how far along the cloth from the vent, how far out, and how far behind the hem, which
	# the cloth reaches a little before it would be at its widest
	h = np.concatenate([np.linspace(0, 0.9, n // 2, endpoint=False), 1 - np.linspace(0.1 ** 0.5, 0, n - n // 2) ** 2])
	r = (1 - h ** C["power"]) ** (1 / C["power"])
	h, r = h[::-1] * C["depth"], r[::-1] * C["rim"]
	along = np.concatenate([[0], np.cumsum(np.hypot(np.diff(h), np.diff(r)))])
	at = np.linspace(C["vent"], C["vent"] + C["rings"] * C["ring"] - C["short"] + (C["rings"] - 1) * C["gap"], n)
	return at - at[0], np.interp(at, along, r), np.interp(at, along, h) - np.interp(at[-1], along, h)


ALONG, OUT, BEHIND = full()
CLOTHED = ALONG[-1]
LINE = float(np.hypot(C["axial"], OUT[-1]))
RINGS = [(k * (C["ring"] + C["gap"]), min(k * (C["ring"] + C["gap"]) + C["ring"], CLOTHED)) for k in range(C["rings"])]     # the last is the shorter
ROWS = np.concatenate([np.linspace(a, b, WITHIN) for a, b in RINGS])


def profile(shape, at):
	# How far out and how far down the axis each place along the cloth stands in a shape
	if shape == "full":
		return np.interp(at, ALONG, OUT), STRAP + C["axial"] + np.interp(at, ALONG, BEHIND)
	knots = np.array(STAGES[shape][1]) * CLOTHED
	fine = np.linspace(0, CLOTHED, 1201)
	u = fine / CLOTHED * (len(knots) - 1)
	i = np.minimum(u.astype(int), len(knots) - 2)
	w = u - i
	slope = np.gradient(knots)
	r = knots[i] * (1 + 2 * w) * (1 - w) ** 2 + slope[i] * w * (1 - w) ** 2 + knots[i + 1] * w * w * (3 - 2 * w) + slope[i + 1] * w * w * (w - 1)
	step = CLOTHED / 1200
	out = np.diff(r)
	if np.abs(out).max() > step:
		raise ValueError(f"{shape}: the cloth cannot spread so fast")
	back = np.concatenate([[0], np.cumsum(np.sqrt(step ** 2 - out ** 2))])
	rim = STRAP + np.sqrt(LINE ** 2 - r[-1] ** 2)
	return np.interp(at, fine, r), rim + np.interp(at, fine, back[-1] - back)


def fallen(p):
	# Cloth or cord that stands about the axis, let go and lying on its side: x is up from the ground, guessed
	return np.stack([0.05 * p[:, 0] + 75 + 30 * np.sin(p[:, 2] / 170 + p[:, 1] / 240) * np.minimum(np.hypot(p[:, 0], p[:, 2]) / 300, 1), p[:, 1], 1.25 * p[:, 2]], 1)


def around(r, angle, y):
	return np.stack([r * np.cos(angle), np.broadcast_to(y, np.shape(r * np.cos(angle))), r * np.sin(angle)], -1)


def canopy(shape):
	if shape == GROUND:
		return fallen(canopy("half"))
	# Every gore's points, gore by gore, row by row: the seams on the shape, the cloth between them swelling out
	r, y = profile(shape, ROWS)
	width = 2 * np.pi * np.interp(ROWS, ALONG, OUT) / GORES * (1 + C["swell"] * np.minimum(ROWS / 900, 1))
	chord = 2 * np.pi * r / GORES
	swell = np.minimum(np.sqrt(np.maximum(3 * chord * (width - chord), 0) / 8), 0.3 * width)
	slope = np.stack([np.gradient(r, ROWS), np.gradient(y, ROWS)], 1)
	slope /= np.linalg.norm(slope, axis=1, keepdims=True)
	outward = np.stack([-slope[:, 1], slope[:, 0]], 1)
	across, out = np.linspace(-1, 1, ACROSS), []
	for g in range(GORES):
		angle = 2 * np.pi * (g + 0.5 + across / 2) / GORES
		s = swell[:, None] * (1 - across ** 2)[None]
		out.append(around(r[:, None] + s * outward[:, :1], angle[None], y[:, None] + s * outward[:, 1:]).reshape(-1, 3))
	return np.concatenate(out)


def cloth():
	# The triangles and the sheet's places of every gore's rings, none across a gap
	faces, places = [], []
	for g in range(GORES):
		for k in range(len(RINGS)):
			for i in range(WITHIN - 1):
				for j in range(ACROSS - 1):
					a = (g * len(ROWS) + k * WITHIN + i) * ACROSS + j
					faces += [(a, a + 1, a + ACROSS + 1), (a, a + ACROSS + 1, a + ACROSS)]
		places.append(np.stack([np.tile(np.linspace(0, 1, ACROSS), len(ROWS)), np.repeat(ROWS / CLOTHED, ACROSS)], 1))
	return np.array(faces), np.concatenate(places)


def cords(paths, radius, sides=3):
	# Cords along paths of points: [path, point, xyz]
	points, faces, places = [], [], []
	for path in paths:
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


def lines(shape):
	if shape == GROUND:
		points, faces, places = lines("half")
		return fallen(points) + [4, 0, 0], faces, places
	# From where they meet to the rim, then up every seam over the cloth and its gaps to the vent, and across that
	at = np.linspace(CLOTHED, 0, 17)
	r, y = profile(shape, at)
	low = np.array([0.0, STRAP, 0.0])
	paths = []
	for g in range(GORES):
		angle = 2 * np.pi * g / GORES
		seam = around(r + 3.0, angle, y)
		paths.append(np.concatenate([[low + around(np.array(14.0), angle, 0.0)], seam]))
	return cords(paths, 4.0)


def ribbons(shape, tapes):
	# Flat tapes on the canopy, both faces: (how far across which gore, as a pair, down the cloth from and to, wide)
	low = "half" if shape == GROUND else shape
	points, faces, places = [], [], []
	for (g, start, end), a, b, wide in tapes:
		at = np.linspace(a, b, 3)
		r, y = profile(low, np.clip(at, 0, CLOTHED))
		over = np.maximum(at - CLOTHED, 0)     # past the hem, along the line there
		r, y = r - over * OUT[-1] / LINE, y - over * C["axial"] / LINE
		width = 2 * np.pi * np.interp(at, ALONG, OUT) / GORES * (1 + C["swell"] * np.minimum(at / 900, 1))
		chord = 2 * np.pi * r / GORES
		slope = np.gradient(np.stack([r, y], 1), axis=0)
		slope /= np.linalg.norm(slope, axis=1, keepdims=True)
		x = 2 * np.linspace(start, end, 3) - 1
		lift = np.minimum(np.sqrt(np.maximum(3 * chord * (width - chord), 0) / 8), 0.3 * width) * (1 - x ** 2) + 1.5
		angle = 2 * np.pi * (g + 0.5 + x / 2) / GORES
		middle = around(r - lift * slope[:, 1], angle, y + lift * slope[:, 0])
		aside = np.stack([-np.sin(angle), 0 * angle, np.cos(angle)], 1) * wide / 2
		base = sum(len(q) for q in points)
		points.append(np.stack([middle - aside, middle + aside], 1).reshape(-1, 3))
		places.append(np.stack([np.tile([0, 1], 3), np.repeat(np.arange(3) / 2, 2)], 1))
		for i in range(2):
			k = base + 2 * i
			faces += [(k, k + 1, k + 3), (k, k + 3, k + 2)]
	points = np.concatenate(points)
	return (fallen(points) + [6, 0, 0] if shape == GROUND else points), np.array(faces), np.concatenate(places).astype(float)


def bands(shape):
	# The white tape that runs down the middle of every gore, bare where it crosses a gap, and the loops the lines are made
	# fast by at the hem
	gaps = [(RINGS[k][1] - 12, RINGS[k + 1][0] + 12) for k in range(len(RINGS) - 1)]
	return ribbons(shape, [((g, 0.5, 0.5), a, b, 24) for g in range(GORES) for a, b in gaps] + [((g, 0.0, 0.0), CLOTHED - 50, CLOTHED + 70, 26) for g in range(GORES)])


def ties(shape):
	# The cloth's own tapes over every gap: a broad one on each seam, and a narrow one aslant beside the white
	gaps = [(RINGS[k][1] - 12, RINGS[k + 1][0] + 12) for k in range(len(RINGS) - 1)]
	return ribbons(shape, [t for g in range(GORES) for a, b in gaps for t in (((g, 0.0, 0.0), a, b, 22), ((g, 0.76, 0.66), a, b, 9))])


def vent(shape):
	if shape == GROUND:
		points, faces, places = vent("half")
		return fallen(points) + [4, 0, 0], faces, places
	r, y = profile(shape, np.array([0.0]))
	return cords([np.array([around(r[0], np.pi * k / 12 + s, y[0]) for s in (0, np.pi)]) for k in range(12)], 3.5)


def strap():
	# A flat strap with an eye at its fore end, thickened where the lines are gathered into it
	wide, thick = C["strap"]["wide"] / 2, C["strap"]["thick"] / 2
	at = [(-130, 1.0, 1.0), *((s, 1.0, 1.0) for s in np.linspace(700, STRAP - 300, 5)), (STRAP - 260, 1.0, 3.4), (STRAP - 60, 0.9, 5.0), (STRAP + 20, 0.6, 4.4)]
	rings = np.array([[(x * wide * a, y, z * thick * b) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for y, a, b in at])
	return tube(rings)


def tube(rings):
	# A closed body through rings of corners, each face its own so that its edges stay sharp
	points, faces, places = [], [], []
	n = rings.shape[1]
	length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rings.mean(1), axis=0), axis=1))]) / 400
	quads = [((rings[i, k], rings[i, (k + 1) % n], rings[i + 1, (k + 1) % n], rings[i + 1, k]), ((0, length[i]), (1, length[i]), (1, length[i + 1]), (0, length[i + 1])))
		for i in range(len(rings) - 1) for k in range(n)]
	for ring, back in ((rings[0], True), (rings[-1], False)):
		quads += [((ring[0], ring[i], ring[i + 1], ring[i + 1])[:: -1 if back else 1], ((0, 0), (1, 0), (1, 1), (0, 1))) for i in range(1, n - 1)]
	for corners, uv in quads:
		a = len(points)
		points += list(corners)
		places += list(uv)
		faces += [(a, a + 2, a + 1), (a, a + 3, a + 2)]
	points, faces = np.array(points, float), np.array(faces)
	faces = faces[np.linalg.norm(np.cross(points[faces[:, 1]] - points[faces[:, 0]], points[faces[:, 2]] - points[faces[:, 0]]), axis=1) > 1e-6]
	middle = points.mean(0)
	if (np.cross(points[faces[:, 0]] - middle, points[faces[:, 1]] - middle) * (points[faces[:, 2]] - middle)).sum() < 0:
		faces = faces[:, ::-1]
	return points, faces, np.array(places, float)


def limp(start, length, radius, seed, taper=0.45, turns=6, points=16):
	# Empty cloth drawn along by one end: folds down its length, from start along the axis
	grain = np.random.default_rng(seed)
	n = 14
	phase, sizes = grain.uniform(0, 2 * np.pi, 3), radius * np.interp(np.linspace(0, 1, n), [0, 0.12, 0.45, 0.8, 1], [0.25, 0.75, 1.0, 0.85, taper])
	rings = []
	for i, size in enumerate(sizes):
		q, t = np.linspace(0, 2 * np.pi, points, endpoint=False), i / (n - 1)
		r = size * (1 + 0.28 * np.cos(turns * q / 2 + phase[0] + 2.2 * t) + 0.16 * np.cos(turns * q + phase[1] - 3 * t))
		drift = size * 0.25 * np.sin(5 * t + phase[2])
		rings.append(np.stack([r * np.cos(q) + drift, np.full(points, start + length * t), 0.7 * r * np.sin(q)], 1))
	rings = np.array(rings)
	p = np.concatenate([rings.reshape(-1, 3), rings[[0, -1]].mean(1)])
	faces, a = [], n * points
	for i in range(n - 1):
		for k in range(points):
			b, c = i * points + k, i * points + (k + 1) % points
			faces += [(b, b + points, c + points), (b, c + points, c)]
	faces += [(a, k, (k + 1) % points) for k in range(points)] + [(a + 1, (n - 1) * points + (k + 1) % points, (n - 1) * points + k) for k in range(points)]
	faces = np.array(faces)
	if (np.cross(p[faces[:, 0]] - p[a], p[faces[:, 1]] - p[a]) * (p[faces[:, 2]] - p[a])).sum() < 0:
		faces = faces[:, ::-1]
	return p, faces, np.concatenate([np.stack([np.tile(np.arange(points) / points, n), np.repeat(np.linspace(0, 1, n), points)], 1), [[0.5, 0], [0.5, 1]]])


def loose(shape):
	# The small parachute and the bag behind the crown, on their cords
	crown = profile("half" if shape == GROUND else shape, np.array([0.0]))[1][0]
	p = C["pilot"]
	first, last = crown + 160, crown + 160 + p["length"] + p["cord"]
	bag = last + p["bag"]
	string = cords([np.array([(0, y, 0) for y in np.linspace(a, b, 5)], float) for a, b in ((crown, first + 20), (first + p["length"] - 20, last + 20))], 6.0)
	hang = SAG.get(shape, 0.0)     # x is up as the jet stands
	droop = lambda part: (part[0] - np.stack([hang * np.maximum(part[0][:, 1] - crown, 0) ** 2 / 1000, 0 * part[0][:, 0], 0 * part[0][:, 0]], 1), *part[1:])
	parts = droop(string), droop(limp(first, p["length"], 150, 3)), droop(limp(last, p["bag"], 190, 8, taper=0.9, turns=4))
	return [(p * [0.5, 1, 1] + [75, 0, 0], f, u) for p, f, u in parts] if shape == GROUND else parts


def normals(p, faces):
	n, cross = np.zeros_like(p), np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
	for k in range(3):
		np.add.at(n, faces[:, k], cross)
	return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def encoded(linear):
	c = np.clip(np.asarray(linear, float), 0, 1)
	return np.round(255 * np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)).astype(np.uint8)


def painted():
	# One gore from the vent to the rim: the cloth, darker where doubled at its hems and seams, and the weave's unevenness
	across, down = SHEET
	grain = np.random.default_rng(805)
	v = (np.arange(down) + 0.5) / down * CLOTHED
	width = 2 * np.pi * np.interp(v, ALONG, OUT) / GORES
	edge = (0.5 - np.abs((np.arange(across) + 0.5) / across - 0.5))[None] * width[:, None]
	texel = CLOTHED / down
	cover = lambda distance, half, size: np.clip((half - distance) / size + 0.5, 0, 1)
	coarse = np.asarray(Image.fromarray(grain.normal(0, 1, (down // 24, 5)).astype(np.float32)).resize((across, down), Image.BICUBIC))
	shade = 1 + 0.03 * coarse + 0.012 * grain.normal(0, 1, (down, across))
	hem = np.max([cover(np.abs(v - q), 16, texel) for ring in RINGS for q in (ring[0] + 12, ring[1] - 12)], 0)[:, None]
	seam = cover(edge, 14, width[:, None] / across)
	shade *= 1 - 0.13 * np.maximum(hem, seam)
	band = 0.6 * cover(np.abs((np.arange(across) + 0.5) / across - 0.5)[None] * width[:, None], 12, width[:, None] / across)[..., None]     # the white tape under it shows through
	return (np.array(CLOTH) * (1 - band) + np.array(WHITE) * band) * shade[..., None]


def plain(tone, seed, ribs=0):
	# A small sheet of woven stuff
	grain = np.random.default_rng(seed)
	coarse = np.asarray(Image.fromarray(grain.normal(0, 1, (6, 6)).astype(np.float32)).resize((128, 128), Image.BICUBIC))
	x = (np.arange(128) + 0.5) / 128
	share = 1 + 0.05 * coarse + 0.02 * grain.normal(0, 1, (128, 128)) + (0.07 * np.cos(2 * np.pi * ribs * x)[None] if ribs else 0)
	return np.array(tone)[None, None] * share[..., None]


def assembled(shape):
	# {part: (points, faces, places)} in one shape; the parts' faces are the same in all
	string, pilot, bag = loose(shape)
	faces, places = cloth()
	joined = lambda *parts: (np.concatenate([p for p, _, _ in parts]), np.concatenate([f + sum(len(q[0]) for q in parts[:i]) for i, (_, f, _) in enumerate(parts)]), np.concatenate([u for _, _, u in parts]))
	return {"parachute_cloth": (canopy(shape), faces, places), "parachute_line": joined(lines(shape), vent(shape), string), "parachute_tie": ties(shape), "parachute_band": bands(shape),
		"parachute_strap": strap(), "parachute_pilot": pilot, "parachute_bag": bag}


SHEETS = {"parachute_cloth": painted, "parachute_line": lambda: plain(TAPE, 1), "parachute_tie": lambda: plain(TAPE, 5), "parachute_band": lambda: plain(WHITE, 6), "parachute_strap": lambda: plain(WEBBING, 2, 9),
	"parachute_pilot": lambda: plain(LIMP, 3), "parachute_bag": lambda: plain(BAG, 4)}
ROUGH = {"parachute_cloth": 0.85, "parachute_line": 0.8, "parachute_tie": 0.8, "parachute_band": 0.8, "parachute_strap": 0.8, "parachute_pilot": 0.9, "parachute_bag": 0.9}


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
		whole = a.dtype.kind in "iu"
		a = a.astype(np.uint32 if whole else np.float32)
		entry = {"bufferView": view(a.tobytes(), target), "componentType": 5125 if whole else 5126, "count": len(a.reshape(-1)) if kind == "SCALAR" else len(a), "type": kind}
		if kind == "VEC3":
			entry |= {"min": a.min(0).tolist(), "max": a.max(0).tolist()}
		accessors.append(entry)
		return len(accessors) - 1

	base, shapes = assembled("full"), {name: assembled(name) for name in [*STAGES, GROUND]}
	for name, (points, faces, places) in base.items():
		image = io.BytesIO()
		Image.fromarray(encoded(SHEETS[name]())).save(image, "PNG", optimize=True)
		images.append({"bufferView": view(image.getvalue()), "mimeType": "image/png", "name": name})
		materials.append({"name": name, "doubleSided": name in ("parachute_cloth", "parachute_tie", "parachute_band"), "pbrMetallicRoughness": {"baseColorTexture": {"index": len(images) - 1}, "metallicFactor": 0, "roughnessFactor": ROUGH[name]}})
		rest = normals(points, faces)
		primitive = {"attributes": {"POSITION": accessor(points / 1000, "VEC3"), "NORMAL": accessor(rest, "VEC3"), "TEXCOORD_0": accessor(places, "VEC2")},
			"indices": accessor(faces.reshape(-1), "SCALAR", 34963), "material": len(materials) - 1}
		mesh = {"name": name, "primitives": [primitive]}
		if any(not np.array_equal(shapes[s][name][0], points) for s in shapes):
			primitive["targets"] = [{"POSITION": accessor((shapes[s][name][0] - points) / 1000, "VEC3"), "NORMAL": accessor(normals(shapes[s][name][0], faces) - rest, "VEC3")} for s in shapes]
			mesh |= {"weights": [0.0] * len(shapes), "extras": {"targetNames": list(shapes)}}
		meshes.append(mesh)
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
	# What the engine draws it by, in metres and seconds (drogue.ts Layout)
	return {"stages": [[at, name] for name, (at, _) in STAGES.items()] + [[FULL, "full"]], "ground": GROUND, "strap": STRAP / 1000, "lines": round(LINE / 1000, 3), "radius": round(OUT[-1] / 1000, 3),
		"crown": round((STRAP + C["axial"] + BEHIND[0]) / 1000, 3), "drawn": round(float(profile("drawn", np.array([0.0]))[1][0]) / 1000, 3)}


if __name__ == "__main__":
	count = written(sys.argv[1])
	Path(sys.argv[2]).write_text(json.dumps(layout(), indent="\t") + "\n")
	print(f"{count} triangles, a gore {CLOTHED:.0f} mm from the vent to the rim, rings {C['ring']} wide, {C['gap']} apart, {2 * OUT[-1]:.0f} across the hem")
