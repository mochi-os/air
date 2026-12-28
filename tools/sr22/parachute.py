# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the parachute both SR22s carry (claude/plans/air-sr22.md, The parachute's model): the canopy with its lines and slider, filled,
# and as morph shapes each stage of its filling and how it lies on the ground; the riser under it, the straps to the aircraft, the
# rocket and the bag. Every number is facts.json's "parachute shape". numpy and Pillow.
#
# Each finish has two sheets, its colour and its surface: roughness in green, metalness in blue and the light its own piece keeps from
# it in red. The cloth's surface carries no red: one gore's sheet paints every gore, both its faces and all six shapes, and what shades
# one lies open in another.
#
# Frame, inches until written: y up the canopy's axis from the point where the straps meet, so the lines meet at the riser's length.
# A gore is one cut of cloth from the vent to the hem, between two seams. Cloth and lines keep their lengths through every shape.
#
# usage: python3 -I parachute.py OUT.glb OUT.json
import io, json, struct, sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
C, INCH = FACTS["parachute shape"], 0.0254
RINGS, GORES = np.array(C["rings"], float), C["gores"]
STAGES = ("stretched", "reefed", "opening", "half")
SHAPES = ("full", *STAGES, "ground")
COLUMNS, SHEET = 5, (192, 2048)
WHITE, RED, TAPE = (226, 224, 221), (205, 47, 26), (238, 236, 232)
ALONG = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(RINGS, axis=0).T))])   # the cloth's length from the vent to each colour's edge
CLOTH = ALONG[-1]
LINE = np.hypot(RINGS[-1][0] - C["slider"]["outer"], RINGS[-1][1] - C["slider"]["height"]) + np.hypot(C["slider"]["outer"], C["slider"]["height"])
ROWS = np.unique(np.round(np.concatenate([np.linspace(a, b, n) for a, b, n in zip(ALONG[:-1], ALONG[1:], (7, 5, 5, 4, 2))]), 6)) / CLOTH


def through(x, y, at):
	"""A smooth curve through points that never overshoots them (Fritsch-Carlson)."""
	x, y, at = np.asarray(x, float), np.asarray(y, float), np.asarray(at, float)
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	m = np.concatenate([[d[0]], np.where(d[:-1] * d[1:] <= 0, 0, 3 * (h[:-1] + h[1:]) / np.where(d[:-1] * d[1:] <= 0, 1, (2 * h[1:] + h[:-1]) / np.where(d[:-1] == 0, 1, d[:-1]) + (h[1:] + 2 * h[:-1]) / np.where(d[1:] == 0, 1, d[1:]))), [d[-1]]])
	i = np.clip(np.searchsorted(x, at, side="right") - 1, 0, len(h) - 1)
	t = (at - x[i]) / h[i]
	return y[i] * (1 + 2 * t) * (1 - t) ** 2 + m[i] * h[i] * t * (1 - t) ** 2 + y[i + 1] * t * t * (3 - 2 * t) + m[i + 1] * h[i] * t * t * (t - 1)


def profile(shape):
	"""A shape's radius and height at each row of the cloth, and its slider's: the radii are the shape's, the heights what the cloth's and
	the lines' lengths leave."""
	fine = np.linspace(0, 1, 1601)
	full = shape == "full"
	stage = None if full else C["ground"] if shape == "ground" else C["stages"][shape]
	r = through(ALONG / CLOTH, RINGS[:, 0], fine) if full else through(C["stages"]["at"], stage["radii"], fine)
	step = CLOTH / 1600
	out = np.diff(r)
	if not full and np.abs(out).max() > step:
		raise ValueError(f"{shape}: the cloth cannot spread so fast ({np.abs(out).max() / step:.2f})")
	fall = np.concatenate([[0], np.cumsum(np.sqrt(np.maximum(step ** 2 - out ** 2, 0)))])
	if full:
		slide, ring, hem = C["slider"]["height"], C["slider"]["outer"], RINGS[-1][1]
		drop = through(ALONG / CLOTH, RINGS[0][1] - RINGS[:, 1], fine)
		return np.interp(ROWS, fine, r), hem + np.interp(ROWS, fine, drop[-1] - drop), ring, slide
	upper = stage["slider"]                         # the lines' length from the slider to the hem
	ring = min(C["slider"]["outer"], r[-1])
	slide = np.sqrt((LINE - upper) ** 2 - ring ** 2)
	hem = slide + np.sqrt(upper ** 2 - (r[-1] - ring) ** 2)
	return np.interp(ROWS, fine, r), hem + np.interp(ROWS, fine, fall[-1] - fall), ring, slide


WIDTH = 2 * np.pi * np.maximum(profile("full")[0], 1) / GORES * 1.04    # the cloth's own width across a gore, row by row


def hung(name):
	"""From where the straps meet to where one is fixed, x forward, y up, z to starboard, as the aircraft hangs level: the flight core
	puts the meeting point over the empty centre of gravity, FS 145 WL 91, this far along and up (sr22.go caps)."""
	place = FACTS["rig"]["straps"]["aft" if name == "aft" else "fore"]
	tilt, high = np.radians(C["hang"]["tilt"]), C["hang"]["high"]
	x, y = 145 + high * np.sin(tilt) - place[0], place[1] - 91 - high * np.cos(tilt)
	return np.array([x * np.cos(tilt) + y * np.sin(tilt), y * np.cos(tilt) - x * np.sin(tilt), place[2] * (-1 if name == "left" else 1)])


def laid(points, shape):
	"""On the ground the canopy lies on its side, pressed flat: what stood towards z is squeezed to a low heap over z 0."""
	if shape != "ground":
		return points
	p = points.copy()
	high = C["ground"]["high"]
	spread = np.hypot(points[:, 0], points[:, 2]) + 1e-9
	fold = 0.5 + 0.5 * np.sin(points[:, 0] * 0.11 + points[:, 1] * 0.043) * np.cos(points[:, 1] * 0.071 - points[:, 0] * 0.027)
	p[:, 2] = high * np.minimum(spread / 60, 1) * (0.12 + 0.55 * (1 + points[:, 2] / spread) / 2 + 0.75 * fold * (points[:, 2] > 0))
	return p


STRAPS = {name: hung(name) for name in ("left", "right", "aft")}


def round_(radius, angle, height):
	return np.stack([radius * np.cos(angle), np.broadcast_to(height, np.shape(radius * np.cos(angle))), radius * np.sin(angle)], -1)


def grid(rows, columns, base=0):
	"""The triangles of a sheet of points laid row by row, turned to face the way rows cross columns."""
	i = np.arange((rows - 1) * columns).reshape(rows - 1, columns)[:, :-1].reshape(-1) + base
	return np.concatenate([np.stack([i, i + 1, i + columns + 1], 1), np.stack([i, i + columns + 1, i + columns], 1)])


def canopy(shape):
	"""Every gore's points, gore by gore, row by row: seams on the shape, the cloth between them billowing out."""
	r, h, _, _ = profile(shape)
	across = np.linspace(-1, 1, COLUMNS)
	chord = 2 * np.pi * r / GORES
	billow = np.minimum(np.sqrt(np.maximum(3 * chord * (WIDTH - chord), 0) / 8) + C["billow"] * chord * np.minimum(r / 120, 1), 0.3 * WIDTH)
	slope = np.stack([np.gradient(r, ROWS * CLOTH), np.gradient(h, ROWS * CLOTH)], 1)
	slope /= np.linalg.norm(slope, axis=1, keepdims=True)
	outward = np.stack([-slope[:, 1], slope[:, 0]], 1)            # square to the cloth, away from the air under it
	out = []
	for g in range(GORES):
		angle = 2 * np.pi * (g + 0.5 + across / 2) / GORES
		swell = billow[:, None] * (1 - across ** 2)[None]
		out.append(round_(r[:, None] + swell * outward[:, :1], angle[None], h[:, None] + swell * outward[:, 1:]).reshape(-1, 3))
	return laid(np.concatenate(out), shape)


def tubes(ends, radius):
	"""Three-sided cords from one point to the next of each path: [path, point, xyz]."""
	out = []
	for path in ends:
		for a, b in zip(path[:-1], path[1:]):
			way = (b - a) / (np.linalg.norm(b - a) + 1e-9)
			side = np.cross(way, [0.0, 0.0, 1.0] if abs(way[2]) < 0.9 else [1.0, 0.0, 0.0])
			side /= np.linalg.norm(side)
			other = np.cross(way, side)
			ring = [side * np.cos(q) + other * np.sin(q) for q in (np.pi / 2, np.pi * 7 / 6, np.pi * 11 / 6)]
			out += [a + radius * v for v in ring] + [b + radius * v for v in ring]
	return np.array(out)


def cords(shape):
	"""The lines, hem to slider to where they meet; the vent's, straight across it; the slider's."""
	r, h, ring, slide = profile(shape)
	angle = 2 * np.pi * np.arange(GORES) / GORES
	ends = np.stack([round_(np.full(GORES, r[-1]), angle, h[-1]), round_(np.full(GORES, ring), angle, slide), round_(np.full(GORES, 0.8), angle, 0.0)], 1)
	shy = laid(ends.reshape(-1, 3), shape).reshape(ends.shape)
	turn = np.pi * np.arange(8) / 8
	vent = np.stack([round_(np.full(8, r[0]), turn, h[0]), round_(np.full(8, r[0]), turn + np.pi, h[0])], 1)
	hub = np.stack([round_(np.full(8, ring * 0.77), turn, slide), round_(np.full(8, ring * 0.77), turn + np.pi, slide)], 1)
	both = laid(np.concatenate([vent, hub]).reshape(-1, 3), shape).reshape(16, 2, 3)
	return np.concatenate([tubes(shy, C["line"]), tubes(both, C["line"] * 0.8)])


def slider(shape):
	"""The ring the lines run through: cloth, dished a little by the air."""
	_, _, ring, slide = profile(shape)
	inner = ring * C["slider"]["inner"] / C["slider"]["outer"]
	angle = np.linspace(0, 2 * np.pi, GORES + 1)
	return laid(np.concatenate([round_(np.full(GORES + 1, q), angle, slide + lift) for q, lift in ((ring, 0.0), ((ring + inner) / 2, 0.08 * (ring - inner)), (inner, 0.02 * (ring - inner)))]), shape)


def cloth_places():
	"""Each gore's place on the one gore the sheet paints; the slider's on its white."""
	across = (np.linspace(-1, 1, COLUMNS) + 1) / 2
	one = np.stack([np.tile(across, len(ROWS)), np.repeat(ROWS, COLUMNS)], 1)
	white = (ALONG[2] + ALONG[3]) / 2 / CLOTH
	ring = np.stack([np.tile(np.arange(GORES + 1) % 2 * 1.0, 3), np.repeat(white + np.array([-0.02, 0, 0.02]), GORES + 1)], 1)
	return np.tile(one, (GORES, 1)), ring


TURN = 20   # sides round a turned body


def normals(points, faces, turn=0):
	"""Smooth over the faces that share a point; round a turned body also over the last point of each ring, which is its first come round."""
	one = np.arange(len(points))
	if turn:
		one[turn::turn + 1] -= turn
	n = np.zeros_like(points)
	f = np.cross(points[faces[:, 1]] - points[faces[:, 0]], points[faces[:, 2]] - points[faces[:, 0]])
	for k in range(3):
		np.add.at(n, one[faces[:, k]], f)
	n = n[one]
	return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def painted():
	"""One gore: its colours, its tapes at the seams, the cross seams between its panels, the weave's faint unevenness."""
	across, down = SHEET
	v = (np.arange(down) + 0.5) / down * CLOTH
	width = np.interp(v / CLOTH, ROWS, WIDTH)
	u = np.abs((np.arange(across) + 0.5) / across - 0.5)[None] * width[:, None]     # in from the gore's middle
	edge = width[:, None] / 2 - u
	texel = CLOTH / down
	colour = np.empty((down, across, 3))
	band = np.clip(np.searchsorted(ALONG, v, side="right") - 1, 0, 4)
	tone = np.array([RED if name == "red" else WHITE for name in C["bands"]], float)
	soft = np.clip((v[:, None] - ALONG[1:-1][None]) / texel + 0.5, 0, 1)
	base = tone[0] + sum(soft[:, k, None] * (tone[k + 1] - tone[k]) for k in range(4))
	colour[:] = base[:, None]
	across_seams = [*ALONG[1:-1], *(14, 28, 42, 56, 72, 90, 110), *((ALONG[1:-2] + ALONG[2:-1]) / 2)]
	cover = lambda distance, half, size: np.clip((half - distance) / size + 0.5, 0, 1)
	grain = np.random.default_rng(22)
	coarse = np.asarray(Image.fromarray(grain.normal(0, 1, (down // 32, 6)).astype(np.float32)).resize((across, down), Image.BICUBIC))
	colour *= (1 + 0.012 * coarse + 0.006 * grain.normal(0, 1, (down, across)))[..., None]
	for s in across_seams:                                        # two rows of stitches through doubled cloth, which lets less light by
		c = cover(np.abs(v - s), 0.45, texel)[:, None, None]
		colour *= 1 - 0.13 * c
	wide = width[:, None] / across
	colour *= 1 - 0.16 * cover(edge, 0.55, wide)[..., None]       # the seams the lines are sewn to
	for at, half in ((0.0, 1.6), (CLOTH, 1.1)):                   # the vent's and the hem's bands
		c = cover(np.abs(v - at), half, texel)[:, None, None]
		colour = colour * (1 - c) + np.array(TAPE) * 0.96 * c
	doubled = np.maximum.reduce([cover(np.abs(v - s), 0.45, texel)[:, None] * np.ones(across) for s in across_seams] + [cover(edge, 0.55, wide)])
	bound = np.maximum(cover(v, 1.6, texel), cover(CLOTH - v, 1.1, texel))[:, None]
	rough = C["cloth"]["rough"] + 0.02 * coarse + (C["cloth"]["doubled"] - C["cloth"]["rough"]) * np.maximum(doubled, bound)
	return sheet(colour), surface(rough, np.zeros_like(rough))


def sheet(colour):
	return Image.fromarray(np.clip(np.round(colour), 0, 255).astype(np.uint8))


def surface(rough, metal, open_=1.0):
	return sheet(np.stack([np.broadcast_to(open_, rough.shape), np.clip(rough, 0, 1), np.clip(metal, 0, 1)], -1) * 255)


WEB, WEB_SHEET = {"outer": (0, 56), "edge": (56, 72), "inner": (72, 128)}, (128, 256)   # across the webbing's sheet: its faces, open and turned to the other strap
BAG, BAG_SHEET = {"face": (0, 192), "side": (192, 336), "end": (336, 512)}, (512, 384)
ROCKET_SHEET = (256, 384)


def on(part, whole, across, down):
	"""A face's places on its part of a sheet, half a texel in from the edge of it."""
	a, b = part
	return np.stack([(a + 0.5 + np.asarray(across) * (b - a - 1)) / whole[0], (0.5 + np.asarray(down) * (whole[1] - 1)) / whole[1]], -1)


def bow(y):
	"""How far each half of the riser stands out from its middle, up it."""
	return C["riser"]["apart"] / 2 * np.minimum(1, np.sin(np.pi * np.clip(y / C["riser"]["long"], 0, 1)) * 1.6)


def webbed():
	"""Woven strap: ribs along it, a bound edge, a faint weave across; and how open to the light the riser's inner faces lie."""
	across, down = WEB_SHEET
	tone, y = np.array(MATERIALS["strap"][0], float), (np.arange(down) + 0.5) / down
	colour, rough, light = np.empty((down, across, 3)), np.empty((down, across)), np.ones((down, across))
	for name, (a, b) in WEB.items():
		x = (np.arange(b - a) + 0.5) / (b - a)
		rib = np.cos(2 * np.pi * x * (3 if name == "edge" else 11))
		bound = np.clip(1.5 - np.minimum(x, 1 - x) * (b - a) / 2, 0, 1)
		weave = np.where(np.arange(down) % 4 < 2, 1.0, -1.0)
		colour[:, a:b] = tone * (1 + 0.035 * rib[None] - 0.07 * bound[None] + 0.012 * weave[:, None] * np.sign(rib)[None])[..., None]
		rough[:, a:b] = C["strap"]["rough"] - 0.04 * rib[None] + 0.03 * bound[None]
		if name == "inner":   # the other strap fills this share of what the face looks at: a strip as wide, square before it
			wide, gap = C["riser"]["wide"], (2 * bow(y * C["riser"]["long"]) + 0.2 * C["riser"]["thick"])[:, None]
			left, right = x[None] * wide, (1 - x[None]) * wide
			light[:, a:b] = 1 - (left / np.hypot(left, gap) + right / np.hypot(right, gap)) / 2
	return sheet(colour), surface(rough, np.zeros_like(rough), light)


def bagged():
	"""Heavy woven cloth: its weave, the seams sewn along its edges, two bands of webbing down each broad face and over the ends."""
	across, down = BAG_SHEET
	tone, grain = np.array(MATERIALS["bag"][0], float), np.random.default_rng(7)
	colour, rough = np.empty((down, across, 3)), np.empty((down, across))
	size = {"face": (C["bag"]["wide"], C["bag"]["long"]), "side": (C["bag"]["deep"], C["bag"]["long"]), "end": (C["bag"]["wide"], C["bag"]["deep"])}
	for name, (a, b) in BAG.items():
		wide, long = size[name]
		x, y = np.meshgrid((np.arange(b - a) + 0.5) / (b - a) * wide, (np.arange(down) + 0.5) / down * long)
		edge = np.minimum(np.minimum(x, wide - x), np.minimum(y, long - y))
		soft = max(wide / (b - a), long / down)
		cover = lambda distance, half: np.clip((half - distance) / soft + 0.5, 0, 1)
		band = np.zeros_like(x) if name == "side" else np.maximum(*(cover(np.abs(x - wide * q), 0.75) for q in (0.25, 0.75)))
		sewn = np.maximum(cover(np.abs(edge - 0.5), 0.06), cover(np.abs(edge - 0.85), 0.06)) * (np.modf((x + y) * 2.5)[0] < 0.6) * (1 - band)
		rib = np.cos(2 * np.pi * x / 0.25)
		worn = np.asarray(Image.fromarray(grain.normal(0, 1, (12, 8)).astype(np.float32)).resize((b - a, down), Image.BICUBIC))
		weave = (np.add.outer(np.arange(down), np.arange(b - a)) % 2) * 2.0 - 1
		share = 1 + 0.05 * worn + 0.05 * weave * (1 - band) - band * (0.2 - 0.06 * rib) - 0.12 * cover(np.abs(edge - 0.68), 0.35) * (1 - band) + 0.7 * sewn
		colour[:, a:b] = tone * share[..., None]
		rough[:, a:b] = C["bag"]["rough"] + 0.015 * worn - 0.08 * band * (1 + 0.4 * rib) / 1.4
	return sheet(colour), surface(rough, np.zeros_like(rough))


def shone(knots, rays=192):
	"""How open each row down a turned body's sheet lies to the light: rays from it against the body itself."""
	points, faces, _ = turned(knots)
	a, b, c = (points[faces[:, k]] for k in range(3))
	along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(np.array(knots), axis=0).T))])
	at = (np.arange(ROCKET_SHEET[1]) + 0.5) / ROCKET_SHEET[1] * along[-1]
	k = np.clip(np.searchsorted(along, at, side="right") - 1, 0, len(knots) - 2)
	q = np.array(knots, float)
	way = (q[k + 1] - q[k]) / (along[k + 1] - along[k])[:, None]
	place, out = q[k] + way * (at - along[k])[:, None], np.stack([-way[:, 1], way[:, 0]], 1)
	i = np.arange(rays) + 0.5
	high, turn = np.sqrt(1 - i / rays), np.pi * (1 + 5 ** 0.5) * i
	flat = np.sqrt(1 - high ** 2)
	light = np.empty(len(at))
	middle = np.pi / 20   # half way between two of the body's edges, where its facets lie furthest in
	for n, (p, o) in enumerate(zip(place, out)):
		normal, up = np.array([o[0] * np.cos(middle), o[1], o[0] * np.sin(middle)]), np.array([way[n][0] * np.cos(middle), way[n][1], way[n][0] * np.sin(middle)])
		d = high[:, None] * normal + (flat * np.cos(turn))[:, None] * up + (flat * np.sin(turn))[:, None] * np.cross(normal, up)
		start = np.array([p[0] * np.cos(np.pi / 20) * np.cos(middle), p[1], p[0] * np.cos(np.pi / 20) * np.sin(middle)]) + normal * 0.004
		e, f = b - a, c - a
		h = np.cross(d[:, None], f[None])
		det = (h * e).sum(-1)
		det = np.where(np.abs(det) < 1e-12, np.inf, det)
		s = start - a
		u, g = (h * s).sum(-1) / det, np.cross(s, e)
		v, t = (d @ g.T) / det, (f * g).sum(-1) / det
		light[n] = 1 - ((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4)).any(1).mean()
	return light


def fired():
	"""The rocket down its length: a drawn case with a turned ring at each end, its cap, and the nozzle, sooted inside."""
	across, down = ROCKET_SHEET
	knots, grain = rocket_knots(), np.random.default_rng(11)
	along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(np.array(knots), axis=0).T))])
	at = ((np.arange(down) + 0.5) / down * along[-1])[:, None]
	case, soot = np.array(MATERIALS["rocket"][0], float), np.array(C["rocket"]["soot"], float)
	bare = np.clip((at - along[3]) / 0.05 + 0.5, 0, 1)                         # the nozzle, of plain steel
	burnt = np.clip((at - along[6]) / 0.1 + 0.5, 0, 1)                          # and its mouth
	ring = np.maximum(*(np.clip((0.22 - np.abs(at - q)) / 0.05 + 0.5, 0, 1) for q in (along[2] + 0.35, along[3] - 0.35)))
	streak = np.pad(grain.normal(0, 1, (4, across // 2)), ((0, 0), (8, 8)), mode="wrap")                                   # streaks along it, as a drawn tube has,
	drawn = np.asarray(Image.fromarray(streak.astype(np.float32)).resize((across + 32, down), Image.BICUBIC))[:, 16:-16]   # which meet where the sheet comes round to itself
	tone = case * (1 - bare)[..., None] + np.array(C["rocket"]["steel"], float) * bare[..., None]
	tone = tone * (1 - burnt)[..., None] + soot * burnt[..., None]
	colour = tone * (1 + 0.02 * drawn - 0.1 * ring)[..., None]
	rough = C["rocket"]["rough"] + 0.03 * drawn - 0.08 * ring + (0.5 - C["rocket"]["rough"]) * bare + 0.45 * burnt
	return sheet(colour), surface(rough, C["rocket"]["metal"] * np.ones_like(rough) * (1 - burnt), shone(knots)[:, None])


def rocket_knots():
	a, long = C["rocket"]["radius"], C["rocket"]["long"]
	return [(0, long + 1.2), (a * 0.55, long + 0.9), (a, long), (a, 1.6), (a * 0.8, 1.2), (a * 0.5, 0.9), (a * 0.72, 0), (a * 0.55, 0), (0, 0.9)]


def box(low, high):
	x, y, z = zip(low, high)
	p = np.array([(i, j, k) for i in x for j in y for k in z], float)
	quads = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
	return apart(p, np.array([t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]))


def apart(points, faces):
	"""Every face its own corners, for sharp edges."""
	return points[faces].reshape(-1, 3), np.arange(faces.size).reshape(-1, 3)


def turned(knots, count=TURN):
	"""A body of revolution about y from [radius, height], sharp at every knot, unrolled on its sheet from its top down."""
	points, faces, places, base = [], [], [], 0
	along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(np.array(knots), axis=0).T))])
	for k, ((a, y0), (b, y1)) in enumerate(zip(knots[:-1], knots[1:])):
		t = np.linspace(0, 2 * np.pi, count + 1)
		points.append(np.concatenate([round_(np.full(count + 1, a), t, y0), round_(np.full(count + 1, b), t, y1)]))
		faces.append(grid(2, count + 1, base)[:, ::-1])
		places += [np.stack([t / 2 / np.pi, np.full(count + 1, along[q] / along[-1])], 1) for q in (k, k + 1)]
		base += 2 * (count + 1)
	points, faces, places = np.concatenate(points), np.concatenate(faces), np.concatenate(places)
	size = np.linalg.norm(np.cross(points[faces[:, 1]] - points[faces[:, 0]], points[faces[:, 2]] - points[faces[:, 0]]), axis=1)
	return points, faces[size > 1e-6], places


def rope(shape, count):
	base = np.arange(count) * 6
	one = np.array([(0, 1, 4), (0, 4, 3), (1, 2, 5), (1, 5, 4), (2, 0, 3), (2, 3, 5)])
	return (base[:, None, None] + one[None]).reshape(-1, 3)


def webbing(long, wide, thick, twin=False):
	"""A strap up y from the origin, or the riser's two side by side that meet at both ends; and its places on the webbing's sheet."""
	corners, f = box((-wide / 2, 0, -thick / 2), (wide / 2, 1, thick / 2))
	face, share = np.repeat(np.arange(6), 6), corners / [wide, 1, thick] + [0.5, 0, 0.5]   # box()'s faces: low and high x, y, z
	broad, ends = face >= 4, (face == 2) | (face == 3)

	def places(inner, low, high):
		"""inner: which of the two broad faces looks at the other strap, or None"""
		down = low + (high - low) * share[:, 1]
		out = on(WEB["edge"], WEB_SHEET, share[:, 2], down)
		out[broad] = on(WEB["outer"], WEB_SHEET, share[:, 0], down)[broad]
		out[ends] = on(WEB["outer"], WEB_SHEET, share[:, 0], np.abs(down - 0.02 * share[:, 2]))[ends]
		if inner is not None:
			out[face == inner] = on(WEB["inner"], WEB_SHEET, share[:, 0], down)[face == inner]
		return out
	if not twin:
		return corners * [1, long, 1], f, places(None, 0, 1)
	points, spots = [], []
	y = np.linspace(0, 1, 13)
	for side in (-1, 1):
		for low, high in zip(y[:-1], y[1:]):
			up = low + (high - low) * share[:, 1]
			seen = ~ends | (face == 2) & (low == 0) | (face == 3) & (high == 1)   # no wall where one length runs on into the next
			points.append(np.stack([corners[:, 0], up * long, corners[:, 2] + side * (thick * 0.6 + bow(up * long))], 1)[seen])
			spots.append(places(5 if side < 0 else 4, low, high)[seen])
	points = np.concatenate(points)
	return points, np.arange(len(points)).reshape(-1, 3), np.concatenate(spots)


def outward(points, faces):
	"""A closed piece turned to face out, by its volume."""
	a, b, c = (points[faces[:, k]] for k in range(3))
	return faces if (np.cross(a, b) * c).sum() > 0 else faces[:, ::-1]


MATERIALS = {"canopy": (None, 0.85, 0.0), "line": ((214, 212, 206), 0.8, 0.0), "strap": ((201, 176, 118), 0.85, 0.0), "bag": ((58, 60, 58), 0.9, 0.0), "rocket": ((196, 198, 200), 0.5, 0.0)}
SHEETS = {"canopy": painted, "strap": webbed, "bag": bagged, "rocket": fired}   # the lines, a fifth of an inch thick, are plain
SHADED = ("strap", "rocket")   # whose surface carries how open to the light it lies; the bag bulges everywhere, and hides nothing of itself


def pieces():
	"""Each node: what it hangs on, where, and its meshes as (material, points by shape, faces, places on the sheet)."""
	riser, rocket, bag = C["riser"], C["rocket"], C["bag"]
	gore = grid(len(ROWS), COLUMNS)
	cloth = np.concatenate([gore + g * COLUMNS * len(ROWS) for g in range(GORES)])
	gores, ring = cloth_places()
	base = len(gores)
	faces = np.concatenate([cloth, grid(3, GORES + 1, base)[:, ::-1]])
	# cloth faces out and up: away from the axis at the hem, and upward on the slider
	sheet = {s: np.concatenate([canopy(s), slider(s)]) for s in SHAPES}
	full = sheet["full"]
	middle, n = full[cloth].mean(1), np.cross(full[cloth[:, 1]] - full[cloth[:, 0]], full[cloth[:, 2]] - full[cloth[:, 0]])
	if (n * (middle - [0, RINGS[-1][1], 0])).sum() < 0:
		faces[:len(cloth)] = faces[:len(cloth), ::-1]
	r = faces[len(cloth):]
	if np.cross(full[r[:, 1]] - full[r[:, 0]], full[r[:, 2]] - full[r[:, 0]])[:, 1].sum() < 0:
		faces[len(cloth):] = r[:, ::-1]
	ropes = {s: cords(s) for s in SHAPES}
	still = lambda shape: (lambda p, f, at: ({"full": p}, outward(p, f), at))(*shape)
	nodes = {
		"parachute": (None, [0, 0, 0], []),
		"parachute_canopy": ("parachute", [0, riser["long"], 0], [("canopy", sheet, faces, np.concatenate([gores, ring])), ("line", ropes, rope(None, len(ropes["full"]) // 6), None)]),
		"parachute_riser": ("parachute", [0, 0, 0], [("strap", *still(webbing(riser["long"], riser["wide"], riser["thick"], True)))]),
	}
	for name in STRAPS:                                           # one metre long, turned and drawn out to where each is fixed
		nodes[f"parachute_strap_{name}"] = ("parachute", [0, 0, 0], [("strap", *still(webbing(1 / INCH, C["strap"]["wide"], C["strap"]["thick"])))])
	lanyard, f, _ = webbing(rocket["lanyard"], 0.5, 0.12)
	lanyard = lanyard * [1, -1, 1]                                # it trails under it
	nodes["parachute_rocket"] = ("parachute", [0, 0, 0], [("rocket", *still(turned(rocket_knots()))), ("line", {"full": lanyard}, outward(lanyard, f), None)])
	low, high = (-bag["wide"] / 2, 0, -bag["deep"] / 2), (bag["wide"] / 2, bag["long"], bag["deep"] / 2)
	nodes["parachute_bag"] = ("parachute", [0, 0, 0], [("bag", *still(pillow(low, high)))])
	return nodes


def pillow(low, high, count=9):
	"""A soft bag: a box whose faces swell and whose corners are drawn in."""
	low, high = np.array(low, float), np.array(high, float)
	t = np.linspace(-1, 1, count)
	points, faces, places, base = [], [], [], 0
	for axis, part in enumerate(("side", "end", "face")):
		for side in (-1, 1):
			a, b = np.meshgrid(t, t, indexing="ij")
			q = np.zeros((count * count, 3))
			q[:, axis], q[:, (axis + 1) % 3], q[:, (axis + 2) % 3] = side, a.reshape(-1), b.reshape(-1)
			ball = q / np.linalg.norm(q, ord=5, axis=1, keepdims=True)
			points.append((low + high) / 2 + ball * (high - low) / 2)
			x, y, z = (q.T + 1) / 2
			places.append(on(BAG[part], BAG_SHEET, z if part == "side" else x, z if part == "end" else 1 - y))
			f = grid(count, count, base)
			faces.append(f if side > 0 else f[:, ::-1])
			base += count * count
	return np.concatenate(points), np.concatenate(faces), np.concatenate(places)


def linear(tone):
	v = np.array(tone) / 255
	return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def write(nodes, path):
	document = {"asset": {"version": "2.0", "generator": "apps/air/tools/sr22/parachute.py"}, "scene": 0, "scenes": [{"name": "parachute", "nodes": [0]}], "nodes": [], "meshes": [],
		"materials": [], "accessors": [], "bufferViews": [], "buffers": [{}], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]}
	data = bytearray()

	def view(raw, target=None):
		data.extend(b"\0" * (-len(data) % 4))
		document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), **({"target": target} if target else {})})
		data.extend(raw)
		return len(document["bufferViews"]) - 1

	def accessor(array, kind, component, target, bounds=False):
		entry = {"bufferView": view(array.tobytes(), target), "componentType": component, "count": len(array), "type": kind}
		if bounds:
			entry.update(min=array.min(0).tolist(), max=array.max(0).tolist())
		document["accessors"].append(entry)
		return len(document["accessors"]) - 1
	document["images"], document["textures"], names = [], [], list(MATERIALS)

	def texture(name, image):
		held = io.BytesIO()
		image.save(held, "PNG", optimize=True)
		document["images"].append({"name": name, "mimeType": "image/png", "bufferView": view(held.getvalue())})
		document["textures"].append({"sampler": 0, "source": len(document["images"]) - 1})
		return {"index": len(document["textures"]) - 1}
	for name, (tone, rough, metal) in MATERIALS.items():
		if name in SHEETS:
			colour, worn = SHEETS[name]()
			surface_ = texture(f"{name}_surface", worn)
			look = {"baseColorTexture": texture(name, colour), "metallicRoughnessTexture": surface_}   # both factors 1, the format's own: written out, the packer drops them and its comparison takes that for a change
		else:
			look = {"baseColorFactor": [*(round(float(v), 4) for v in linear(tone)), 1.0], "metallicFactor": metal, "roughnessFactor": rough}
		document["materials"].append({"name": name, "pbrMetallicRoughness": look, **({"occlusionTexture": surface_} if name in SHADED else {}), **({"doubleSided": True} if name == "canopy" else {})})
	order = list(nodes)
	for name, (parent, at, meshes) in nodes.items():
		entry = {"name": name}
		if any(at):
			entry["translation"] = [round(v * INCH, 6) for v in at]
		if name.startswith("parachute_strap_"):
			way = STRAPS[name.removeprefix("parachute_strap_")]
			long = np.linalg.norm(way)
			half = np.array([way[2], 0, -way[0], long + way[1]]) / long      # the least turn that takes y to the strap's way
			entry.update(rotation=[round(float(v), 7) for v in half / np.linalg.norm(half)], scale=[1, round(float(long * INCH), 6), 1])
		primitives = []
		for material, shapes, faces, places in meshes:
			at_ = {s: (p * INCH).astype(np.float32) for s, p in shapes.items()}
			turned_ = {s: normals(p, faces, TURN if material == "rocket" else 0).astype(np.float32) for s, p in shapes.items()}
			attributes = {"POSITION": accessor(at_["full"], "VEC3", 5126, 34962, True), "NORMAL": accessor(turned_["full"], "VEC3", 5126, 34962)}
			if places is not None:
				attributes["TEXCOORD_0"] = accessor(places.astype(np.float32), "VEC2", 5126, 34962)
			one = {"attributes": attributes, "indices": accessor(faces.astype(np.uint32).reshape(-1), "SCALAR", 5125, 34963), "material": names.index(material)}
			if len(shapes) > 1:
				one["targets"] = [{"POSITION": accessor(at_[s] - at_["full"], "VEC3", 5126, 34962, True), "NORMAL": accessor(turned_[s] - turned_["full"], "VEC3", 5126, 34962)} for s in SHAPES[1:]]
			primitives.append(one)
		if primitives:
			mesh = {"name": name, "primitives": primitives}
			if "targets" in primitives[0]:
				mesh.update(weights=[0.0] * (len(SHAPES) - 1), extras={"targetNames": list(SHAPES[1:])})
			entry["mesh"] = len(document["meshes"])
			document["meshes"].append(mesh)
		children = [order.index(n) for n, (above, _, _) in nodes.items() if above == name]
		if children:
			entry["children"] = children
		document["nodes"].append(entry)
	data.extend(b"\0" * (-len(data) % 4))
	document["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)


def points():
	"""What the game reads: when each shape stands, s from the pull, and how it is hung."""
	stages = [[C["stages"][s]["seconds"], s] for s in STAGES] + [[C["full"], "full"]]
	return {"stages": stages, "ground": "ground", "riser": round(C["riser"]["long"] * INCH, 4), "lines": round(RINGS[-1][1] * INCH, 4), "radius": round(RINGS[-1][0] * INCH, 4),
		"height": round(RINGS[0][1] * INCH, 4), "lanyard": round(C["rocket"]["lanyard"] * INCH, 4),
		"bag": round(C["bag"]["long"] * INCH, 4), "drawn": round(float(profile("stretched")[1][0]) * INCH, 4)}


if __name__ == "__main__":
	made = pieces()
	write(made, sys.argv[1])
	Path(sys.argv[2]).write_text(json.dumps(points(), indent="\t") + "\n")
	print(sum(len(f) for _, _, meshes in made.values() for _, _, f, _ in meshes), "triangles")
