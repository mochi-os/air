# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Su-57's outer shape as functions, in the working frame: metres, station
# aft of the nose point, offset to starboard of the middle, height above the
# nose point's level (claude/plans/air-su57.md, Contract). Its lines are
# measured in photos solved together (points.json) and fitted to them (facts.json,
# body), with Sukhoi's own drawings (patent.json) for what lies between. numpy
# only: build.py makes the mesh.
import json, math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
PATENT = json.loads((HERE / "patent.json").read_text())
POINTS = json.loads((HERE / "points.json").read_text())
DRAWN = FACTS["overall"]["drawn"]["value"]


def point(name, pose=None):
	# A solved point as [station, offset, height]
	s, up, out = (POINTS["moving"][pose] if pose else POINTS["fixed"])[name][:3]
	return np.array([s, out, up])


# the corners seen from above, [station, offset]: the photos' where they show one, else the drawing's
CORNER = {k: DRAWN * np.array(v) for k, v in PATENT["plan"]["corners"].items()}
for corner, name, pose in (("extension_root", "extension_root_right", "rolling"), ("extension_corner", "extension_corner_right", "flying"), ("extension_hinge_inner", "extension_hinge_inner_right", None), ("extension_hinge_outer", "extension_outer_right", None),
	("wing_root_leading", "wing_root_right", None), ("tip_front", "wing_tip_front_right", None), ("tip_back", "wing_tip_back_right", None), ("tip_trailing", "wing_tip_trailing_right", None),
	("aileron_flaperon", "aileron_hinge_inner_right", "flying"), ("aileron_hinge_outer", "aileron_hinge_outer_right", "flying"), ("aileron_inner", "aileron_inner_right", "flying"), ("flaperon_inner", "flaperon_inner_right", None), ("wing_root_trailing", "wing_trailing_root_right", None),
	("flap_hinge_inner", "flap_hinge_inner_right", None), ("flap_hinge_outer", "flap_hinge_outer_right", None), ("flap_outer", "flap_outer_right", None),
	("tailplane_tip_front", "tailplane_tip_front_right", "flying"), ("tailplane_tip_back", "tailplane_tip_back_right", "flying"), ("tailplane_root_front", "tailplane_root_front_right", "flying"), ("tailplane_root_aft", "tailplane_root_aft_right", "flying")):
	CORNER[corner] = point(name, pose)[:2]
SWEEP = {k: math.radians(v["value"]) for k, v in FACTS["sweep"].items() if k != "about"}


def line(point, sweep, forward=False):
	# An edge seen from above through a corner [station, offset]: its station at
	# an offset. Swept back from the middle, or forward
	slope = math.tan(sweep) * (-1 if forward else 1)
	return lambda offset: point[0] + (np.asarray(offset, float) - point[1]) * slope


def between(a, b):
	# The straight edge through two corners, its station at an offset
	return lambda offset: a[0] + (np.asarray(offset, float) - a[1]) * (b[0] - a[0]) / (b[1] - a[1])


# --- wing, root extension and tailplane, seen from above ----------------------
TIP = float((CORNER["tip_front"][1] + CORNER["tip_back"][1]) / 2)
ROOT = float(CORNER["wing_root_leading"][1])
WING_LEADING = between(CORNER["wing_root_leading"], CORNER["tip_front"])
WING_TRAILING = between(CORNER["flaperon_inner"], CORNER["tip_trailing"])
FLAP_HINGE = between(CORNER["flap_hinge_inner"], CORNER["flap_hinge_outer"])
AILERON_HINGE = between(CORNER["aileron_flaperon"], CORNER["aileron_hinge_outer"])   # aft toward the tip
FLAPERON_HINGE = line(CORNER["aileron_flaperon"], SWEEP["flaperon_hinge"], forward=True)
TAILPLANE_LEADING = between(CORNER["tailplane_root_front"], CORNER["tailplane_tip_front"])
TAILPLANE_TRAILING = between(CORNER["tailplane_root_aft"], CORNER["tailplane_tip_back"])


# --- fin: a flat plane leaning out ---------------------------------------------
def _fin():
	# Its lean from the front view and its edges from the side one: the tip's
	# offset is the plan's, its height the side view's
	side, front = PATENT["side"], np.array(PATENT["front"]["rows"])
	x, top = DRAWN * np.array(side["station"]), DRAWN * np.array(side["top"])
	tip = float(top.max())
	up = (front[:, 0] > 0.375) & (front[:, 0] < 0.465) & (front[:, 1] > 0.12)
	lean = math.atan(1 / np.polyfit(front[up, 0], front[up, 1], 1)[0])
	offset = float((CORNER["fin_tip_front"][1] + CORNER["fin_tip_back"][1]) / 2)
	# station against height along each edge, clear of the tip's and the root's corners
	rise = (x > 0.752 * DRAWN) & (x < 0.822 * DRAWN)
	fall = (x > 0.862 * DRAWN) & (x < 0.882 * DRAWN)
	return dict(tip=tip, lean=lean, offset=offset, leading=np.polyfit(top[rise], x[rise], 1), trailing=np.polyfit(top[fall], x[fall], 1))


FIN = _fin()


def fin(height, share):
	# A point on the starboard fin's middle plane at a height above the nose
	# point's level, share 0 its leading edge and 1 its trailing one
	height = np.asarray(height, float)
	front, back = np.polyval(FIN["leading"], height), np.polyval(FIN["trailing"], height)
	return np.stack(np.broadcast_arrays(front + (back - front) * share, FIN["offset"] - (FIN["tip"] - height) * math.tan(FIN["lean"]), height), -1)


# --- sections -------------------------------------------------------------------
SPLIT = 8      # columns round each corner
RUN = 4        # columns along each flat between two
ORIGIN = np.array(FACTS["layout"]["origin"]["value"], float) if "origin" in FACTS["layout"] else np.zeros(3)   # station, offset, height of the model's own origin


def metres(points):
	# From the working frame (station, offset, height) to Blender's axes about
	# the model's origin: x forward, y port, z up
	return (np.asarray(points, float) - ORIGIN) * [-1.0, -1.0, 1.0]


def flexed(points, load=1.0):
	# Points of a wing as the load factor bends it: up as the square of the distance out from the body's side
	p, spec = np.array(points, float), FACTS["body"]["wing"]["flex"]
	out = np.maximum(np.abs(p[..., 1]) - spec["root"], 0) / (TIP - spec["root"])
	p[..., 2] += spec["tip"] * load / spec["load"] * out ** 2
	return p


def curved(points, column=1):
	# A monotone cubic (Fritsch-Carlson) through rows of numbers, held level past its ends
	p = np.asarray(points, float)
	x, y = p[:, 0], p[:, column]
	if len(x) == 1:
		return lambda v: np.full(np.shape(v), y[0])
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	both = d[:-1] + d[1:]
	inner = np.where(d[:-1] * d[1:] > 0, 2 * d[:-1] * d[1:] / np.where(both == 0, 1, both), 0)
	m = np.concatenate([[d[0]], inner, [d[-1]]])

	def at(v):
		v = np.clip(np.asarray(v, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, v, side="right") - 1, 0, len(h) - 1)
		u = (v - x[i]) / h[i]
		return (1 + 2 * u) * (1 - u) ** 2 * y[i] + u * (1 - u) ** 2 * h[i] * m[i] + u * u * (3 - 2 * u) * y[i + 1] + u * u * (u - 1) * h[i] * m[i + 1]

	return at


def rounded(corners, share, closed=False, split=SPLIT, run=RUN):
	# A section through corners (..., count, 2) as offset and height, each rounded
	# by its share of the way to its neighbours: 0 sharp, 1 an ellipse's quarter
	# touching both sides at their middles, so four square corners make a true
	# ellipse. An open one runs from the middle line to the middle line, its first
	# and last corners rounded with their mirror images
	p, r = np.asarray(corners, float), np.clip(np.asarray(share, float), 0, 1)[..., None]
	count, mirror = p.shape[-2], np.array([-1.0, 1.0])
	if closed:
		before, after = np.roll(p, 1, -2), np.roll(p, -1, -2)
	else:
		before = np.concatenate([p[..., 1:2, :] * mirror, p[..., :-1, :]], -2)
		after = np.concatenate([p[..., 1:, :], p[..., -2:-1, :] * mirror], -2)
	start, end = p + (before - p) * r / 2, p + (after - p) * r / 2
	out, weight = [], math.sqrt(0.5)
	for k in range(count):
		span = np.linspace(0, 1, split + 1)
		if not closed:
			span = span[split // 2:] if k == 0 else span[: split // 2 + 1] if k == count - 1 else span
		for u in span:
			a, b, c = (1 - u) ** 2, 2 * u * (1 - u) * weight, u * u
			out.append((a * start[..., k, :] + b * p[..., k, :] + c * end[..., k, :]) / (a + b + c))
		if k < count - 1 or closed:
			for u in np.linspace(0, 1, run + 1)[1:-1]:
				out.append(end[..., k, :] * (1 - u) + start[..., (k + 1) % count, :] * u)
	return np.stack(out, -2)


# --- flying surfaces: a thin section laid along each chord ---------------------
def thin(x, crest=0.45, nose=1.2):
	# Half thickness along a chord as a share of its crest: a thin supersonic
	# section, its leading edge's radius (nose * half thickness) ** 2 / 2 as shares of
	# the chord, level over the crest and falling to a closed trailing edge
	x = np.clip(np.asarray(x, float), 0, 1)
	front = np.clip(1 - x / crest, 0, 1)
	back = np.clip((1 - x) / (1 - crest), 0, 1)
	return np.where(x < crest, 1 - front**2 + nose * np.sqrt(x) * front**3, back * (2 - back))


def panel(leading, trailing, offsets, thickness, middle, chords, crest=0.45):
	# A flat surface's grid at offsets: (offsets, columns, 3) round from the
	# trailing edge over the top to the leading edge and back under. leading, trailing:
	# station at an offset; thickness: the whole, as a share of the chord, and middle: the height, at an offset
	y = np.asarray(offsets, float)[:, None]
	x = np.concatenate([np.asarray(chords)[::-1], np.asarray(chords)[1:]])[None]
	side = np.concatenate([np.ones(len(chords)), -np.ones(len(chords) - 1)])[None]
	front, chord = leading(y), trailing(y) - leading(y)
	height = middle(y) + side * thin(x, crest) * thickness(y) * chord / 2
	return np.stack(np.broadcast_arrays(front + chord * x, y, height), -1)


# --- wing: heights and thickness -----------------------------------------------
WING = FACTS["body"]["wing"]
_front, _back, _thick = (curved(WING[k]) for k in ("leading_height", "trailing_height", "thickness"))


def wing(s, y):
	# The wing at stations and offsets: the height of its middle and half its
	# thickness, as if its trailing edge ran straight on to the root
	s, y = np.asarray(s, float), np.asarray(y, float)
	front, chord = WING_LEADING(y), WING_TRAILING(y) - WING_LEADING(y)
	x = np.clip((s - front) / chord, 0, 1)
	return _front(y) * (1 - x) + _back(y) * x, thin(x, WING["crest"], WING["nose"]) * _thick(y) * chord / 2


# --- body: three sheets that share their edges -----------------------------------
# upper: the skin above, from the body's sharp edge in to the spine
# hull: below, ahead of the intakes' lips, from the keel out to the edge; it runs on into the ducts as their inner walls and roof
# cowl: below, behind the lips, from the keel over the trough and the nacelle out to the edge
SHEETS = {"upper": ("edge", "deck", "outer", "inner", "valley", "spine"), "hull": ("keel", "belly", "bilge", "side", "roof", "edge"), "cowl": ("keel", "flank", "trough", "inner_low", "outer_low", "gutter", "under", "edge")}


def edge(s, below=False, table=None):
	# The body's edge at stations: offset and height; behind the wing's leading
	# edge the wing's own skin at its root, above or below
	table = (table or FACTS["body"])["edge"]
	s, side = np.asarray(s, float), np.array(table["side"], float)   # behind the nose, straight runs between corners
	y = np.where(s < side[0, 0], curved(table["nose"])(s), np.interp(s, side[:, 0], side[:, 1]))
	z = np.where(s < side[0, 0], curved(table["nose"], 2)(s), np.interp(s, side[:, 0], side[:, 2]))
	middle, half = wing(s, np.minimum(y, ROOT))
	blend = np.clip((s - CORNER["wing_root_leading"][0]) / 0.3, 0, 1)
	half = np.where(s > CORNER["wing_root_leading"][0], np.maximum(half, np.where(s > 14, 0.03, 0)), 0)
	blunt = curved(table["blunt"]["at"])(s) if "blunt" in table else 0
	return np.stack([y, z * (1 - blend) + middle * blend + half * (-1 if below else 1) + blunt * (-0.25 if below else 0.75)], -1)


class Sheet:
	# One of the body's sheets over the half section, from a table of knots:
	# {line: [[station, offset, height, share], ...]}
	def __init__(self, which, table=None):
		table = table or FACTS["body"]
		self.which, self.names, self.table = which, SHEETS[which], table
		self.lines = {n: [curved(table["lines"][n]["at"], k) for k in (1, 2, 3)] for n in self.names if n != "edge"}

	def corners(self, s):
		s = np.asarray(s, float)
		return np.stack([np.concatenate([edge(s, self.which != "upper", self.table), np.zeros((*s.shape, 1))], -1) if n == "edge" else np.stack([f(s) for f in self.lines[n]], -1) for n in self.names], -2)

	def section(self, s, split=SPLIT, run=RUN):
		# (stations, columns, 2), offset and height. The end on the middle line is
		# rounded with its mirror image, the end on the edge is sharp
		c = self.corners(s)
		p, r = c[..., :2], c[..., 2].copy()
		full = rounded(p, r, split=split, run=run)
		root = self.table.get("root") if self.which == "upper" else None
		return shoulder(full, np.asarray(s, float), root, self.names, split, run) if root else full

	def grid(self, stations):
		s = np.asarray(stations, float)
		h = self.section(s)
		return np.concatenate([np.broadcast_to(s[:, None, None], (*h.shape[:-1], 1)), h], -1)


def ease(x, a, b):
	x = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
	return x * x * (3 - 2 * x)


def shoulder(full, s, spec, names, split, run):
	# The upper skin beside the engine: the wing root's own surface, sloping out from the nacelle to the
	# wing, laid over the sheet from its edge to the end of its outer corner. spec: heights along
	# the body at a few offsets, and how far in from the edge the skin has rounded up onto them
	last = split // 2 + names.index("outer") * (split + run)   # the column where the outer corner ends
	shares, inner = np.array(spec["columns"], float), np.array(spec["inner"], float)

	def even(p, n):   # columns by share from the edge, then at set distances from the fuselage, whose fold they follow
		held = inner * min(1, n[-1] / 2 / inner[0])
		at = np.concatenate([shares * (n[-1] - held[0]), n[-1] - held])
		return np.stack([np.interp(at, n, p[:, k]) for k in (0, 1)], -1)

	flat, out = full.reshape(-1, *full.shape[-2:]), []
	offsets = np.array(spec["offsets"], float)
	heights = np.stack([curved(spec["at"], k + 1)(s.ravel()) for k in range(len(offsets))], -1)
	reach = curved(spec["reach"])(s.ravel())
	fillet = curved(spec["fillet"])(s.ravel())
	a, b = spec["start"]
	for q, at, z, wide, soft in zip(flat, s.ravel(), heights, reach, fillet):
		old = q[: last + 1]
		long = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(old, axis=0), axis=1))])
		new = even(old, long) if long[-1] > 0 else np.repeat(old[:1], len(shares) + len(inner), 0)
		w = float(ease(at, a, b))
		if w > 0:
			y = old[0, 0] + (old[-1, 0] - old[0, 0]) * np.concatenate([np.linspace(0, 0.12, 60, endpoint=False) ** 1.5 / 0.12**0.5, np.linspace(0.12, 1, 120)])
			near = np.clip(offsets[0] - y, 0, spec["level"])   # inboard of the first offset, its slope running out to level
			top = curved(np.stack([offsets, z], -1).tolist())(y) + (near - near**2 / 2 / spec["level"]) * (z[0] - z[1]) / (offsets[1] - offsets[0])
			was = np.interp(y, old[::-1, 0], old[::-1, 1])
			rise = was - top
			blend = soft * ease(y, old[-1, 0], old[-1, 0] + spec["turn"])   # none where the lift ends
			top = top + (rise + np.sqrt(rise * rise + 4 * blend**2)) / 2 * (1 - ease(y, *spec["inboard"]))
			t = np.clip((old[0, 0] - y) / wide, 0, 1)
			top = old[0, 1] + (top - old[0, 1]) * np.sqrt(1 - (1 - t) ** 2)
			line = np.stack([y, top], -1)
			gone = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
			new = new * (1 - w) + even(line, gone) * w
		out.append(np.concatenate([new, q[last + 1:]]))
	return np.array(out).reshape(*full.shape[:-2], -1, 2)


def middle(k, split=SPLIT, run=RUN):
	# The column at the middle of an open section's corner k
	return 0 if k == 0 else split // 2 + run + (k - 1) * (split + run) + split // 2


def column(which, name):
	# The column at the middle of a sheet's corner, by its name
	return middle(SHEETS[which].index(name))


LAND = FACTS["body"]["intake"]["land"]   # where the intake's box has closed onto the body


def under(stations):
	# The body's skin below, ahead of LAND, from the keel out to the edge: the hull,
	# eased onto the cowl's own belly and underside, over which the intake's box stands
	hull, cowl = Sheet("hull"), Sheet("cowl")
	s = np.asarray(stations, float)
	h, c = hull.section(s), cowl.section(s)
	trough, gutter = column("cowl", "trough"), column("cowl", "gutter")
	for i in np.flatnonzero(s > 7.6):
		y, at = h[i, :, 0], c[i]
		inner, outer = at[trough, 0], at[gutter, 0]
		miss = lambda q, part: np.interp(q, part[:, 0], part[:, 1]) - np.interp(q, h[i, :, 0], h[i, :, 1])
		belly = ease(s[i], 8.4, LAND - 0.1)
		wide = ease(s[i], 7.85, 8.35) if y[-1] > outer else 0
		one, two = belly * miss(inner, at[: trough + 1]), wide * miss(outer, at[gutter:])
		move = np.where(y <= inner, belly * miss(y, at[: trough + 1]), np.where(y >= outer, wide * miss(y, at[gutter:]), one + (two - one) * np.clip((y - inner) / (outer - inner), 0, 1)))
		h[i, :, 1] = h[i, :, 1] + move
	return np.concatenate([np.broadcast_to(s[:, None, None], (*h.shape[:-1], 1)), h], -1)


def below(s, y):
	# The height of the skin below at points seen from above: the body's, and the wing's outboard of its edge
	s, y = np.broadcast_arrays(np.atleast_1d(np.asarray(s, float)), np.asarray(y, float))
	out = np.empty(s.shape)
	for i in np.ndindex(s.shape):
		h = under([s[i]])[0][:, 1:] if s[i] < LAND else Sheet("cowl").section(np.array([s[i]]))[0]
		if y[i] >= h[-1, 0]:
			middle_, half = wing(s[i], y[i])
			out[i] = middle_ - half if s[i] > WING_LEADING(y[i]) else h[-1, 1]
		else:
			h = h[column("cowl", "gutter"):] if s[i] >= LAND else h
			out[i] = np.interp(y[i], h[:, 0], h[:, 1])
	return out


def bulge(p):
	# How far the wing's underside swells down over the stowed main wheel, at points of the skin
	spec = FACTS["gear"]["main"]["bulge"]
	a, b, c, d = spec["stations"]
	s, y = p[..., 0], np.clip((p[..., 1] - spec["inner"]) / (spec["outer"] - spec["inner"]), 0, 1)
	return spec["depth"] * np.sin(math.pi * y) ** 2 * ease(s, a, b) * (1 - ease(s, c, d))


def side_bay(stations, columns=5):
	# The side weapon bay under the wing's root: rings from its outer edge on the
	# skin over the ridge to its inner edge, the ridge just rounded
	spec, s = FACTS["body"]["side_bay"], np.asarray(stations, float)
	ridge = np.stack([s, curved(spec["ridge"])(s), curved(spec["ridge"], 2)(s)], -1)
	sides = []
	for k in ("outer", "inner"):
		y = curved(spec[k])(s)
		low = below(s, y)
		over = np.array([np.interp(v, u[:, 0], u[:, 1]) for v, u in zip(y, Sheet("upper").section(s)[:, ::-1])])
		# let into the skin, less where the strake thins to a blade ahead
		sides.append(np.stack([s, y, low + np.clip((over - low) * 0.3, 0.001, 0.008)], -1))
	near = [p + (ridge - p) * 0.88 for p in sides]
	bend = [near[0] * (1 - u) ** 2 + ridge * 2 * u * (1 - u) + near[1] * u * u for u in np.linspace(0, 1, columns)]
	return np.stack([sides[0], *bend, sides[1]], 1)


def pod(which, shares, columns=17):
	# An actuator's fairing under the wing: rings along it at shares from its front, half round below the skin
	spec = FACTS["body"]["pods"]
	one, t = spec[which], np.asarray(shares, float)
	front, aft = np.array(one["front"]), np.array(one["aft"])
	line_ = front + (aft - front) * t[:, None]
	size = np.maximum(curved(spec["profile"])(t), 0)
	turn = np.linspace(0, math.pi, columns)
	y = line_[:, 1:] + size[:, None] * one["width"] / 2 * np.cos(turn)
	middle_, half = wing(line_[:, :1], y)
	return np.stack([np.broadcast_to(line_[:, :1], y.shape), y, middle_ - half + 0.004 - size[:, None] * one["depth"] * np.sin(turn) ** 0.9], -1)


# --- intake: a six-sided box from its lip onto the body, and the duct inside it ---
SIDES = (14, 3, 16, 3, 14, 16)   # columns along the outer side, a chamfer, the floor, a chamfer, the inner side and the top


def along(points, shares):
	# Points at shares of a line's length
	p = np.asarray(points, float)
	far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	return np.stack([np.interp(np.asarray(shares) * far[-1], far, p[:, k]) for k in range(p.shape[1])], -1)


def lip(inset=0.0, back=0.0):
	# The intake's lip, a closed ring on its plane, drawn in by `inset` and set back
	p = np.array([point(n) for n in FACTS["body"]["intake"]["corners"]])
	centre = p.mean(0)
	normal = np.linalg.svd(p - centre)[2][2]
	normal *= np.sign(normal[0])
	p = p - np.outer((p - centre) @ normal, normal)
	d = np.roll(p, -1, 0) - p
	d /= np.linalg.norm(d, axis=1, keepdims=True)
	side = np.cross(normal, d)
	if ((centre - p) * side).sum() < 0:
		side = -side
	corner = []
	for i in range(6):   # where the sides, moved in, meet
		a, u, b, v = p[i - 1] + side[i - 1] * inset, d[i - 1], p[i] + side[i] * inset, d[i]
		corner.append(a + u * np.linalg.lstsq(np.stack([u, -v], -1), b - a, rcond=None)[0][0])
	out = [corner[k] + (corner[(k + 1) % 6] - corner[k]) * j / n for k, n in enumerate(SIDES) for j in range(n)]
	return np.array(out) + [back, 0, 0]


def landing():
	# The outlines the skins meet along at LAND: the body's below with the box's top on it, keel
	# outward, and the box's own, closed. (station, offset, height)
	cowl, over = Sheet("cowl").section(np.array([LAND]))[0], under([LAND])[0][:, 1:]
	trough, gutter = column("cowl", "trough"), column("cowl", "gutter")
	top = over[(over[:, 0] > cowl[trough, 0] + 1e-3) & (over[:, 0] < cowl[gutter, 0] - 1e-3)]
	placed = lambda q: np.concatenate([np.full((len(q), 1), LAND), q], 1)
	return placed(np.concatenate([cowl[: trough + 1], top, cowl[gutter:]])), placed(np.concatenate([cowl[trough: gutter + 1], top[::-1], cowl[trough: trough + 1]]))


def box(shares):
	# The box's outer skin: rings from the lip (0) to where it lies on the body (1), a closed section
	first, s = lip(), LAND
	cowl, over = Sheet("cowl").section(np.array([s]))[0][column("cowl", "trough"): column("cowl", "gutter") + 1][::-1], under([s])[0][:, 1:]
	fine = along(cowl, np.linspace(0, 1, 1200))
	starts = np.cumsum((0,) + SIDES)
	marks = [0] + [int(np.argmin(np.linalg.norm(fine - first[starts[k], 1:], axis=1))) for k in (1, 2, 3, 4)]
	last = [along(fine[marks[k]: (marks + [1199])[k + 1] + 1], np.arange(SIDES[k]) / SIDES[k]) for k in range(4)]
	# the inner side and the top close on the body's own skin
	trough, gutter = fine[-1], fine[0]
	skin = np.concatenate([[trough], over[(over[:, 0] > trough[0] + 1e-3) & (over[:, 0] < gutter[0] - 1e-3)], [gutter]])
	turn = int(np.argmin(np.abs(skin[:, 0] - first[starts[5], 1])))
	inner = along(np.concatenate([fine[marks[4]:], skin[1: turn + 1]]), np.arange(SIDES[4]) / SIDES[4])
	last = np.concatenate(last[:4] + [inner, along(skin[turn:], np.arange(SIDES[5]) / SIDES[5])])
	last = np.concatenate([np.full((len(last), 1), s), last], 1)
	# arriving with the cowl's own slope
	t = np.asarray(shares, float)[:, None, None]
	a, b = Sheet("cowl").section(np.array([s, s + 0.05]))[:, column("cowl", "trough"): column("cowl", "gutter") + 1][:, ::-1]
	slope = np.zeros((len(last), 2))
	low = slice(0, int(starts[4]))
	slope[low] = [((b - a) / 0.05)[np.argmin(np.linalg.norm(a - q, axis=1))] for q in last[low, 1:]]
	chord = last - first
	arrive = np.concatenate([chord[:, :1], np.where(np.arange(len(last))[:, None] < starts[4], slope * chord[:, :1], chord[:, 1:])], 1)
	return (2 * t**3 - 3 * t**2 + 1) * first + (t**3 - 2 * t**2 + t) * chord + (3 * t**2 - 2 * t**3) * last + (t**3 - t**2) * arrive


def duct(shares, face):
	# The duct's inside: inside the box as far as LAND, at shares of its length, then on
	# to the engine's round face, at shares of the rest. Closed rings
	spec = FACTS["body"]["intake"]
	rings = box(shares)
	d = np.roll(rings, -1, 1) - np.roll(rings, 1, 1)
	inward = np.stack([np.zeros(d.shape[:2]), -d[..., 2], d[..., 1]], -1)
	inward /= np.linalg.norm(inward, axis=-1, keepdims=True)
	middle = rings.mean(1, keepdims=True)
	inward *= np.sign((inward * (middle - rings)).sum((1, 2), keepdims=True))
	near = rings + inward * spec["lip"]
	for _ in range(6):   # a sharp corner moved in stands past its neighbours: drawn together there, no fold is left
		step = np.roll(near, -1, 1) - near
		back = (step * (np.roll(rings, -1, 1) - rings)).sum(-1) < 0.1 * (step ** 2).sum(-1) ** 0.5 * ((np.roll(rings, -1, 1) - rings) ** 2).sum(-1) ** 0.5
		if not back.any():
			break
		joint = (np.roll(near, 1, 1) + np.roll(near, -2, 1)) / 2   # between the pair's own neighbours
		near = np.where(back[..., None], joint * 0.98 + np.roll(near, 1, 1) * 0.02, near)
		after = np.roll(back, 1, 1) & ~back
		near = np.where(after[..., None], np.roll(joint, 1, 1) * 0.98 + np.roll(near, -1, 1) * 0.02, near)
	near[0] = lip(spec["lip"], spec["lip"])
	(s, y, z), radius, last = spec["face"]["at"], spec["face"]["radius"], near[-1]
	centre = last.mean(0)
	turn = np.unwrap(np.arctan2(last[:, 2] - centre[2], last[:, 1] - centre[1]))
	end = np.stack([np.full(len(last), s), y + radius * np.cos(turn), z + radius * np.sin(turn)], -1)
	t = np.asarray(face, float)[1:, None, None]
	k = ease(t, 0, 1)
	far = np.concatenate([last[None, :, :1] * (1 - t) + end[None, :, :1] * t, last[None, :, 1:] * (1 - k) + end[None, :, 1:] * k], -1)
	# drawn inboard past the stowed main wheel
	waist = spec["waist"]
	a, b, c, d = waist["stations"]
	hold = (ease(far[..., 0], a, b) * (1 - ease(far[..., 0], c, d)))[..., None]
	round_ = np.stack([waist["at"][0] + waist["size"][0] * np.cos(turn), waist["at"][1] + waist["size"][1] * np.sin(turn)], -1)
	far[..., 1:] += (round_ - far[..., 1:]) * hold
	return np.concatenate([near, far])


# --- root extension: a flat wedge hinged on the body's blunt edge ------------------
def extension(across, forward):
	# (middle, half thickness): points at shares along the hinge from its inner end and
	# shares of the way ahead to its sharp edge
	q, c = np.broadcast_arrays(np.asarray(across, float), np.asarray(forward, float))
	inner, outer = CORNER["extension_hinge_inner"], CORNER["extension_hinge_outer"]
	hinge = inner + (outer - inner) * q[..., None]
	top, low = edge(hinge[..., 0]), edge(hinge[..., 0], True)
	root, corner = point("extension_root_right", "rolling"), point("extension_corner_right", "flying")
	end = np.array([*outer, float(edge(np.array([outer[0]]))[0, 1] + edge(np.array([outer[0]]), True)[0, 1]) / 2])
	bend = 0.8   # the share of the hinge that faces the leading edge; the rest faces the side
	ahead = np.where((q < bend)[..., None], root + (corner - root) * np.minimum(q / bend, 1)[..., None], corner + (end - corner) * np.clip((q - bend) / (1 - bend), 0, 1)[..., None])
	root[2] = edge(root[:1])[0, 1]   # flush with the body where the two part
	start = np.concatenate([hinge, ((top + low) / 2)[..., 1:]], -1)
	return start + (ahead - start) * c[..., None], (top - low)[..., 1] / 2 * (1 - c) ** 0.8


# --- behind the sheets: nacelle, nozzle, boom, and the fairing under the fin ------
AFT = FACTS["body"]["aft"]
END = AFT["end"]


def tube(which, s, angles):
	# A round body's surface: (stations, angles, 3); angle 0 outboard, a quarter turn up
	at = AFT[which]["at"]
	s, angles = np.asarray(s, float)[:, None], np.asarray(angles, float)[None]
	y, z, r = (curved(at, k)(s) for k in (1, 2, 3))
	return np.stack(np.broadcast_arrays(s, y + r * np.cos(angles), z + r * np.sin(angles)), -1)


def lines(part, s):
	# The corners of a part of the aft body at stations: (stations, corners, 3), offset, height, share
	s, table = np.asarray(s, float), AFT[part]
	return np.stack([np.stack([curved(table["lines"][n], k)(s) for k in (1, 2, 3)], -1) for n in table["corners"]], -2)


def boom(s, split=SPLIT, run=RUN):
	# The tail boom, over the half section from the crown to the keel
	c = lines("boom", s); h = rounded(c[..., :2], c[..., 2], split=split, run=run)
	return np.concatenate([np.broadcast_to(np.asarray(s, float)[:, None, None], (*h.shape[:-1], 1)), h], -1)


def fairing(s, side="starboard", split=SPLIT, run=RUN):
	# The fairing under a fin and the beam behind it, drawn to starboard, a closed section; the first is the edge of
	# that side's air mouth, whose corners lie at their own stations and draw back to one as the loft runs aft
	s, table = np.atleast_1d(np.asarray(s, float)), AFT["fairing"]
	start, end, edge = (table["mouth"][side][k] for k in ("from", "to", "edge"))
	c = np.stack([np.stack([curved([[start, *edge[n][1:]]] + table["lines"][n], k)(s) for k in (1, 2, 3)], -1) for n in table["corners"]], -2)
	lean = np.array([[edge[n][0] - start, 0] for n in table["corners"]])
	h = rounded(c[..., :2], c[..., 2], closed=True, split=split, run=run)
	aft = rounded(lean, [edge[n][3] for n in table["corners"]], closed=True, split=split, run=run)[:, 0]
	at = s[:, None] + aft * (1 - ease(s, start, end))[:, None]
	return np.concatenate([at[..., None], h], -1)


def point_fairing(shares, split=SPLIT, run=RUN):
	# The tailplane's own pointed fairing: the beam's section at the joint, drawn to the root's aft corner
	first, apex = fairing(AFT["fairing"]["joint"], split=split, run=run)[0], np.array(AFT["fairing"]["apex"])
	k = np.asarray(shares, float)[:, None, None]
	return first * (1 - k) + apex * k


def notch():
	# Where the flaperon's hinge meets the wing's inner trailing edge
	(a, y0), (b, y1) = CORNER["wing_root_trailing"], CORNER["flaperon_inner"]
	slope, drop = (b - a) / (y1 - y0), -math.tan(SWEEP["flaperon_hinge"])
	(s, y) = CORNER["aileron_flaperon"]
	at = (s - drop * y - a + slope * y0) / (slope - drop)
	return np.array([a + slope * (at - y0), at])


def outlines():
	# Each flying surface's outline from above, starboard, as [station, offset]
	c = CORNER
	corners = lambda *names: np.array([c[n] for n in names])
	return {
		"extension": corners("extension_root", "extension_corner", "extension_hinge_outer", "extension_hinge_inner"),
		"wing": corners("wing_root_leading", "tip_front", "tip_back", "tip_trailing", "flaperon_inner", "wing_root_trailing"),
		"flap_leading": corners("wing_root_leading", "flap_outer", "flap_hinge_outer", "flap_hinge_inner"),
		"flaperon": np.array([c["aileron_flaperon"], c["aileron_inner"], c["flaperon_inner"], notch()]),
		"aileron": corners("aileron_flaperon", "aileron_hinge_outer", "tip_trailing", "aileron_inner"),
		"tailplane": corners("tailplane_root_front", "tailplane_tip_front", "tailplane_tip_back", "tailplane_root_aft"),
	}
