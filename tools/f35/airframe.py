# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's outer shape as functions and grids of points, in the measuring
# frame: inches aft of the radome's tip, to port, and up from it (left-handed;
# claude/plans/air-f35.md, Contract). The numbers are facts.json's `body`, `wing`,
# `tailplane`, `fin` and `nozzle`. numpy only, so shapes can be measured and
# drawn over the photos without Blender (look.py).
#
# The body is two skins: the hull, from the radome's tip on into the intakes'
# ducts as their inner walls, and the cowl, everything behind the intakes' lips.
# A half section is a polygon of named lines run along the body from the keel
# round the side to the spine. Each corner is rounded by its own share of the way
# to its neighbours: 0 is sharp, 1 a smooth curve through the sides' middles.
import json, os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
JET = os.environ.get("JET", "f35a")      # which variant is built or measured


def overlaid(base, more):
	# A table with another laid over it, key by key: null leaves a key out, a list replaces the whole list
	if not (isinstance(base, dict) and isinstance(more, dict)):
		return more
	out = {k: overlaid(base[k], more[k]) if k in more else v for k, v in base.items() if more.get(k, v) is not None}
	return {**out, **{k: v for k, v in more.items() if k not in base and v is not None}}


FACTS = json.load(open(os.path.join(HERE, "facts.json")))
if JET != "f35a":        # the A's facts, and over them only what the variant changes (f35c.json, f35b.json)
	FACTS = overlaid(FACTS, json.load(open(os.path.join(HERE, JET + ".json"))))
BODY = FACTS["body"]
HULL = ("keel", "belly", "bilge", "lower", "chine", "brow", "sill", "shoulder", "crown", "spine")
SENSE = {"flap_leading": -1, "flap_leading_inner": -1, "flap_leading_outer": -1, "flaperon": 1, "flap_trailing": 1, "aileron": 1, "rudder": 1}        # which way each hinged surface's positive is
TAIL = "flaperon" if "flaperon" in FACTS["joints"] else "flap_trailing"        # the trailing surface beside the body, which carries the wheel fairing's tail
FOLDS = ("wing_outer", "flap_leading_outer", "aileron") if "fold" in FACTS["joints"] else ()        # what goes up with a folding wing
BREAK = None if FOLDS else FACTS["break"]["at"]        # where a wing that does not fold is torn off when it is shot through (world/games/air/battle, shed)
SHED = {} if FOLDS else {"wing_outer": "wing", "flap_leading_outer": "flap_leading", "flaperon_outer": "flaperon"}        # what comes away there, and what it was part of
COWL = ("keel", "crest", "foot", "trough", "belly", "split", "bilge", "corner", "wall", "edge", "root", "deck", "brow", "shoulder", "crown", "spine")
SPLIT = 6      # columns round each corner
RUN = 4        # columns along each flat between two


def curved(points, column=1):
	# A monotone cubic (Fritsch-Carlson) through points, held level past its ends
	p = np.asarray(points, float)
	x, y = p[:, 0], p[:, column]
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	inner = np.where(d[:-1] * d[1:] > 0, 2 * d[:-1] * d[1:] / np.where(d[:-1] + d[1:] == 0, 1, d[:-1] + d[1:]), 0)
	m = np.concatenate([[d[0]], inner, [d[-1]]])

	def at(v):
		v = np.clip(np.asarray(v, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, v, side="right") - 1, 0, len(h) - 1)
		t = (v - x[i]) / h[i]
		return (1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h[i] * m[i + 1]

	return at


class Body:
	# One of the two skins, "hull" or "cowl", from a table of knots: {skin: {line: [[aft, out, up, round], ...]}}
	def __init__(self, which, table=None):
		self.names = HULL if which == "hull" else COWL
		self.lines = {n: [curved((table or BODY)[which][n], k) for k in (1, 2, 3)] for n in self.names}

	def corners(self, s):
		return np.stack([np.stack([f(s) for f in self.lines[n]], -1) for n in self.names], -2)

	def half(self, s, shelf=True):
		# The port half sections at stations, keel to spine: (..., columns, 2), out and up; the B's without its shelf on request
		h = self.rounded(self.corners(s))
		return shelved(h, np.asarray(s, float)) if shelf and self.names is COWL and FACTS.get("shelf") else h

	def rounded(self, c):
		# Half sections from their corners (..., lines, 3), out, up and rounding: linear in the first two
		p, r = c[..., :2], np.clip(c[..., 2:], 0, 1)
		count, mirror = p.shape[-2], np.array([-1.0, 1.0])
		before = np.concatenate([p[..., 1:2, :] * mirror, p[..., :-1, :]], -2)
		after = np.concatenate([p[..., 1:, :], p[..., -2:-1, :] * mirror], -2)
		start, end, out = p + (before - p) * r / 2, p + (after - p) * r / 2, []
		for k in range(count):
			span = np.linspace(0, 1, SPLIT + 1)
			span = span[SPLIT // 2 :] if k == 0 else span[: SPLIT // 2 + 1] if k == count - 1 else span
			for t in span:
				out.append((1 - t) ** 2 * start[..., k, :] + 2 * t * (1 - t) * p[..., k, :] + t * t * end[..., k, :])
			if k < count - 1:
				for t in np.linspace(0, 1, RUN + 1)[1:-1]:
					out.append(end[..., k, :] * (1 - t) + start[..., k + 1, :] * t)
		return np.stack(out, -2)

	def grid(self, stations):
		# The port half skin: (stations, columns, 3) as aft, out, up
		s = np.asarray(stations, float)
		h = self.half(s)
		return np.concatenate([np.broadcast_to(s[:, None], h.shape[:-1])[..., None], h], -1)


# The intake's lips run between four measured corners, which do not lie in one plane: their station over the plane across the
# body is the bilinear surface through the four. Inboard of the lips the hull hands over to the cowl at one station, the seam
_corner = np.array([BODY["mouth"][n] for n in ("upper", "lower", "lower_inner", "inner")], float)
_lip = np.linalg.solve(np.stack([np.ones(4), _corner[:, 1], _corner[:, 2], _corner[:, 1] * _corner[:, 2]], 1), _corner[:, 0])
SEAM = BODY["mouth"]["seam"]


def behind(points):
	# How far points (aft, out, up; either side) lie behind the intakes' lips or, inboard, the seam: below zero ahead of it
	p = np.asarray(points, float)
	y, z = np.abs(p[..., 1]), p[..., 2]
	return p[..., 0] - np.minimum(_lip[0] + _lip[1] * y + _lip[2] * z + _lip[3] * y * z, SEAM)


def shelved(half, s):
	# The B's wheel fairing beside the roll post's door: between the wheel door's edge and the wing the skin climbs a hollow wall in place of the
	# A's long slope, so that the wing's underside, door and all, lies clear of it. Half sections (stations, columns, 2) in and out
	f = FACTS["shelf"]
	table, at = np.array(f["stations"], float), slot(COWL)
	first, last, deck = at["edge"] + SPLIT // 2, at["root"] + SPLIT // 2, at["deck"] - SPLIT // 2
	out = half.copy()
	for i in np.flatnonzero((s > table[0, 0]) & (s < table[-1, 0])):
		y, z, own, steep = (float(curved(table[:, [0, k]], 1)(s[i])) for k in (1, 2, 3, 4))
		foot, tip = half[i, first], half[i, last]
		end = tip + (np.array([y, z]) - tip) * own        # where it goes in behind the wing's skin
		run = (end - foot) / 3
		one, two = foot + run + (np.array(f["rise"]) - run) * steep, end - run - (np.array(f["land"]) - run) * steep
		t = np.linspace(0, 1, last - first + 1)
		share = np.minimum(np.arange(last - first + 1) / RUN, 1)        # the A's own spacing, which its slope ends on
		t = (share + (t - share) * own)[:, None]
		out[i, first : last + 1] = (1 - t) ** 3 * foot + 3 * t * (1 - t) ** 2 * one + 3 * t * t * (1 - t) * two + t ** 3 * end
		back = np.linspace(1, 0, deck - last + 1)[:, None]
		out[i, last : deck + 1] = half[i, last : deck + 1] + (end - tip) * back
	return out


def slot(names):
	# Each named line's middle column in a half section
	out, at = {}, 0
	for i, n in enumerate(names):
		out[n] = 0 if i == 0 else at + SPLIT // 2
		at += (SPLIT // 2 if i in (0, len(names) - 1) else SPLIT) + RUN
	return out


def onto(p, chain):
	# The nearest place on an open line (columns, 2) to each point (n, 2)
	a, d = chain[:-1], np.diff(chain, axis=0)
	t = np.clip(((p[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
	q = a + d * t[..., None]
	return q[np.arange(len(p)), ((q - p[:, None]) ** 2).sum(2).argmin(1)]


def hull(stations, table=None):
	# The hull's port half, eased onto the cowl's own skin as it comes to the seam above its sharp edge and under the bilge, so
	# that the two meet; between them it runs on into the duct
	s, at = np.asarray(stations, float), slot(HULL)
	grid, cowl = Body("hull", table).grid(s), Body("cowl", table)
	low, high, column = at["bilge"], at["chine"], np.arange(grid.shape[1])
	ease = lambda v: np.clip(v, 0, 1) ** 2 * (3 - 2 * np.clip(v, 0, 1))
	foot, head = ease(1 - (column - low) / (0.7 * (at["lower"] - low))), ease(1 - (high - column) / 4)
	for i in np.nonzero(s > SEAM - 30)[0]:
		move = onto(grid[i, :, 1:], cowl.half(s[i : i + 1])[0]) - grid[i, :, 1:]
		move[low + 1 : high] = (foot[:, None] * move[low] + head[:, None] * move[high])[low + 1 : high]        # the bump goes with its foot and head
		grid[i, :, 1:] += move * ease((s[i] - (SEAM - 30)) / 24)
	return grid


def within(half, thick):
	# Sections of the cowl (stations, columns, 2) drawn in by so much, square to the skin
	step = np.roll(half, -3, 1) - np.roll(half, 3, 1)
	step /= np.maximum(np.linalg.norm(step, axis=2), 1e-9)[..., None]
	return half + np.stack([-step[..., 1], step[..., 0]], -1) * np.asarray(thick)[..., None]


def crossing(a, b):
	# Where two open lines cross: (index along a, index along b), the first found from a's start; None if they do not
	for i in range(len(a) - 1):
		d, e = a[i + 1] - a[i], np.diff(b, axis=0)
		w = b[:-1] - a[i]
		det = d[0] * e[:, 1] - d[1] * e[:, 0]
		det = np.where(np.abs(det) < 1e-12, 1e-12, det)
		t, u = (w[:, 0] * e[:, 1] - w[:, 1] * e[:, 0]) / det, (w[:, 0] * d[1] - w[:, 1] * d[0]) / det
		hit = np.nonzero((t >= 0) & (t <= 1) & (u >= 0) & (u <= 1))[0]
		if len(hit):
			return i + t[hit[0]], hit[0] + u[hit[0]]
	return None


def unfolded(line, reach=14):
	# A wall drawn in from a sharp edge runs past itself there: what lies beyond the crossing is gathered onto it
	line = line.copy()
	for i in range(len(line) - 3):
		for j in range(min(i + reach, len(line) - 2), i + 1, -1):
			p, r = line[i, -2:], line[i + 1, -2:] - line[i, -2:]
			q, t = line[j, -2:], line[j + 1, -2:] - line[j, -2:]
			d = r[0] * t[1] - r[1] * t[0]
			if abs(d) < 1e-9:
				continue
			a, b = ((q[0] - p[0]) * t[1] - (q[1] - p[1]) * t[0]) / d, ((q[0] - p[0]) * r[1] - (q[1] - p[1]) * r[0]) / d
			if 0 < a < 1 and 0 < b < 1:
				line[i + 1 : j + 1] = line[i] + (line[i + 1] - line[i]) * a
				break
	return line


def spaced(line, count, shut=False):
	# A line's points laid out evenly along it
	p = np.concatenate([line, line[:1]]) if shut else line
	at = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	want = np.linspace(0, at[-1], count + 1)[:-1] if shut else np.linspace(0, at[-1], count)
	return np.stack([np.interp(want, at, p[:, k]) for k in range(p.shape[1])], 1)


def duct(rows=9, deep=26, columns=96):
	# The port intake's inside: its lip (2, columns, 3) and the outer walls' inner skin back to the seam (rows, columns, 3), then the
	# closed rings of the duct from the seam to the engine's face (deep, columns, 3)
	f, cowl = FACTS["duct"], Body("cowl")
	fine = np.arange(150.0, SEAM + 0.01, 0.25)
	ahead = behind(cowl.grid(fine))
	first = np.array([fine[np.argmax(ahead[:, j] > 0)] if (ahead[:, j] > 0).any() else SEAM for j in range(ahead.shape[1])])
	some = np.nonzero(first < SEAM - 0.3)[0]
	some = np.arange(some.min(), some.max() + 1)
	for _ in range(3):        # to the mouth's own edge
		p = cowl.grid(first[some])[np.arange(len(some)), some]
		first[some] -= behind(p)
	first[some] = np.minimum(first[some], SEAM)
	skin = lambda depth: f["lip"]["edge"] + (f["lip"]["skin"] - f["lip"]["edge"]) * (1 - np.exp(-np.maximum(depth, 0) / f["lip"]["over"]))
	inner = []
	for v in np.linspace(0, 1, rows) ** 1.4:
		s = first[some] + (SEAM - first[some]) * v
		h = cowl.half(s)
		q = within(h, np.repeat(skin(s - first[some])[:, None], h.shape[1], 1))[np.arange(len(some)), some]
		inner.append(unfolded(np.concatenate([s[:, None], q], 1)))
		if not len(inner) - 1:
			lip = np.stack([np.concatenate([s[:, None], h[np.arange(len(some)), some]], 1), inner[0]])
	inner = np.stack(inner)
	wall, at = hull(np.array([SEAM]))[0][:, 1:], slot(HULL)
	wall = wall[at["bilge"] - 4 : at["chine"] + 9]
	outer = inner[-1][:, 1:]
	run = lambda p, q: p + (p - q) * (2.0 / np.hypot(*(p - q)))        # each end run on, so that it reaches the hull's wall
	outer = np.concatenate([[run(outer[0], outer[1])], outer, [run(outer[-1], outer[-2])]])
	low, high = crossing(outer, wall), crossing(outer[::-1], wall)
	cut = lambda line, a, b: np.concatenate([[line[int(a)] + (line[min(int(a) + 1, len(line) - 1)] - line[int(a)]) * (a % 1)], line[int(a) + 1 : int(np.ceil(b))], [line[int(b)] + (line[min(int(b) + 1, len(line) - 1)] - line[int(b)]) * (b % 1)]])
	loop = np.concatenate([cut(outer, low[0], len(outer) - 1 - high[0]), cut(wall, low[1], high[1])[::-1][1:-1]])
	loop = spaced(loop, columns, True)
	g = f["face"]
	a = np.arctan2(loop[:, 1] - loop[:, 1].mean(), loop[:, 0] - loop[:, 0].mean())
	turn = np.linspace(0, 2 * np.pi, columns, endpoint=False) * np.sign(np.sin(a[1] - a[0]))
	shift = np.angle(np.exp(1j * (a - turn)).mean())
	to = np.stack([g["y"] + g["radius"] * np.cos(turn + shift), g["z"] + g["radius"] * np.sin(turn + shift)], 1)
	rings = []
	for v in np.linspace(0, 1, deep):
		w = v * v * (3 - 2 * v)
		rings.append(np.concatenate([np.full((columns, 1), SEAM + (g["s"] - SEAM) * v), loop * (1 - w) + to * w], 1))
	return lip, inner, np.stack(rings)


def under(s, y):
	# The height of the cowl's underside at one station, at places out from the middle
	h = Body("cowl").half(np.array([float(s)]))[0]
	k = int(np.argmax(h[:, 0]))
	return np.interp(np.abs(y), h[:k, 0], h[:k, 1])


def lump(name, rings=25, columns=19):
	# A closed body under the belly (facts `lumps`): rings, each from its foot on one side round the bottom to the other, sunk an inch into the skin
	f = FACTS["lumps"][name]
	t = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, rings))
	end = np.clip(np.minimum(t, 1 - t) / f["ends"], 0, 1)
	full = np.sqrt(np.clip(1 - (1 - end) ** 2, 0, 1)).clip(0.04)
	a = np.linspace(0, np.pi, columns)
	out = np.zeros((rings, columns + 2, 3))
	for i in range(rings):
		s = f["from"] + (f["to"] - f["from"]) * t[i]
		c, d = np.cos(a), np.sin(a)
		y = f["out"] + f["half"] * full[i] ** 0.7 * np.sign(c) * np.abs(c) ** (2 / f["square"])
		skin = under(s, y)
		z = skin - f["depth"] * full[i] * d ** (2 / f["square"])
		z[[0, -1]] = skin[[0, -1]]
		out[i, 1:-1] = np.stack([np.full(columns, s), y, z], 1)
		out[i, 0], out[i, -1] = [s, y[0], z[0] + 1], [s, y[-1], z[-1] + 1]
	return out


def swollen(points, side):
	# Points of the upper skin (aft, out, up; out positive on either side) lifted by the fairings of one side
	p = np.array(points, float)
	for f in FACTS["fairings"].values():
		if not isinstance(f, dict) or f["side"] != side:
			continue
		inner, crest, outer, height = (curved([[r[0], r[k]] for r in f["stations"]], 1)(p[..., 0]) for k in (1, 2, 3, 4))
		u = np.where(p[..., 1] < crest, (crest - p[..., 1]) / (crest - inner), (p[..., 1] - crest) / (outer - crest))
		within = (p[..., 0] > f["stations"][0][0]) & (p[..., 0] < f["stations"][-1][0])
		p[..., 2] += np.where(within, height * np.clip(1 - u * u, 0, 1) ** 2, 0)
	return p


def aerofoil(x, crest=0.42):
	# Half thickness along a chord as a share of its crest: a thin section, its nose and tail nearly sharp
	x = np.clip(np.asarray(x, float), 0, 1) ** (np.log(0.3) / np.log(crest))
	return np.maximum(2.969 * np.sqrt(x) - 1.26 * x - 3.516 * x**2 + 2.843 * x**3 - 1.036 * x**4, 0) / 1.0003


def beneath(name, s, y):
	# The height of a panel's underside at a station and places along its span
	out = []
	for v, at in zip(*np.broadcast_arrays(np.asarray(y, float), np.asarray(s, float))):
		r = Panel(name).ring(v)
		low = r[len(r) // 2 :][::-1]
		out.append(np.interp(at, low[:, 0], low[:, 1]))
	return np.array(out)


def scoop(rows=18, columns=15):
	# The scoop beside the wheel's door, port: its cover (rows, columns, 3) from the lip's front edge over its bevel and aft, what closes the cover
	# down to the body or up to the wing, the dark faces of the hollow its mouth opens on, and the outline cut in the body's skin for it
	f = FACTS["scoop"]
	at, body = slot(COWL), Body("cowl")
	tip, inner = np.array(f["tip"]), np.array(f["inner"])
	fore = np.array([inner[1] - tip[1], tip[0] - inner[0]]) / np.hypot(*(inner - tip))        # square to the lip, forward and in
	u = np.linspace(0, 1, columns)
	shape = np.sin(np.pi * (0.04 + 0.9 * u)) ** 0.7
	eased = lambda v: np.clip(v, 0, 1) ** 2 * (3 - 2 * np.clip(v, 0, 1))
	lip = tip + (inner - tip) * u[:, None]
	crease = lip - fore * (f["bevel"] * eased(0.25 + u * 6))[:, None]
	foot = np.array(f["foot"], float) if "foot" in f else None        # the B's cover, a flat plate, ends along the roll post's door: [aft, out, up]
	foot = foot[0] + (foot[1] - foot[0]) * u[:, None] if foot is not None else None

	def on(s, y):
		# The body's own skin at a place, whole: its height and the way out of it
		h = body.half(np.array([s]), False)[0, at["wall"] : at["root"] + 1]
		h = h[np.append(True, np.diff(h[:, 0]) > 1e-6)]
		k = int(np.clip(np.searchsorted(h[:, 0], y) - 1, 0, len(h) - 2))
		d = h[k + 1] - h[k]
		return h[k, 1] + d[1] * (y - h[k, 0]) / d[0], np.array([d[1], -d[0]]) / np.hypot(*d), h[-1, 0]

	v = np.linspace(0, 1, rows) ** 1.3
	cover = np.zeros((rows + 1, columns, 3))
	for j in range(columns):
		z, away, _ = on(*lip[j])
		cover[0, j] = lip[j, 0], *(np.array([lip[j, 1], z]) + away * f["proud"] * f["lead"] * shape[j])
		start = on(*crease[j])[0]
		for i in range(rows):
			if foot is None:
				s = crease[j, 0] + (f["to"] - crease[j, 0]) * v[i]
				most = on(s, crease[j, 1])[2] - 0.3
				y = crease[j, 1] + (most - 10.2 * u[j] - crease[j, 1]) * eased(v[i] / 0.35)
				z, away, _ = on(s, y)
			else:
				s, y, z = crease[j, 0] + (foot[j, 0] - crease[j, 0]) * v[i], crease[j, 1] + (foot[j, 1] - crease[j, 1]) * v[i], start + (foot[j, 2] - start) * v[i]
				away = on(*crease[j])[1]
			rise = f["proud"] * shape[j] * (1 - v[i]) ** 1.5 - (0.1 * (v[i] > 0.98) if foot is None else 0)
			cover[i + 1, j] = s, *(np.array([y, z]) + away * rise)
	skirts = []
	if foot is not None:        # its sides run up into the body, its end up into the wing
		up = lambda line, out, far: np.stack([line, line + [0, out, far]])
		skirts = [up(cover[:, 0], 2.0, 1.2), up(cover[:, -1], 0, 1.6), up(cover[-1], 0, 2.4)]
	# The hollow: the body falls away from a curved edge ahead of the lip, down behind it
	share = curved(np.array(f["mouth"], float), 1)(u)
	edge = lip + fore * share[:, None]
	depth = np.sqrt(np.clip(share / share.max(), 0, 1))[:, None]
	brink = np.array([[*p, on(*p)[0]] for p in edge])
	floor = np.array([[*p, on(*p)[0]] for p in lip]) + np.array([0, 0, f["deep"]]) * depth
	back = np.array([[*p, on(*p)[0]] for p in lip - fore * 3.5 * depth]) + np.array([0, 0, f["deep"] + 0.8]) * depth
	last = rows if foot is not None else int(np.argmax(v > 0.45))
	side = cover[: last + 1, :, :2]
	inset = lambda i, j: side[i, j] + (side[i, columns // 2] - side[i, j]) * 0.5 / np.hypot(*(side[i, columns // 2] - side[i, j]))
	outer = [inset(i, 0) for i in range(last - 1, 1, -1)] if foot is None else [[side[last - 1, 0, 0], 103.0], [tip[0] + 5, 103.0]]        # the B's own skirt runs out to the wing in the body's place
	outline = np.array([*edge, *(inset(i, -1) for i in range(2, last)), *side[last - 1, columns - 2 : 0 : -1], *outer])
	return cover, skirts, [np.stack([brink, floor]), np.stack([floor, back]), np.stack([cover[0], back])], outline


def trail(columns=25, spacing=2.0):
	# The wheel fairing's tail under the flaperon, port: rings from its inner edge across to its outer one, the first ones a drum
	# about the flaperon's hinge that goes on into the body, then from the body's own section at the hinge aft. And the line over its
	# inner edge that its side runs up to
	f, at = FACTS["trail"], slot(COWL)
	stations = np.array(f["stations"], float)
	inner = lambda v: float(np.interp(v, *np.array(f["inner"], float).T))
	h = Body("cowl").half(np.array([f["hinge"]]))[0, at["corner"] : at["root"] + 1]
	start = stations[0, 0]
	first = np.linspace(inner(start), h[-1, 0], columns)
	depth = beneath("wing", f["hinge"], first) - np.interp(first, h[:, 0], h[:, 1])
	span = np.arange(60, 100, 5.0)
	ends = lambda y: np.interp(y, span, [Panel("wing").ring(v)[:, 0].max() - 0.3 for v in span])        # it stops under the trailing edge
	out = []
	for v in np.unique(np.concatenate([np.arange(start, stations[-1, 0], spacing), stations[:, 0]])):
		outer, share = (float(curved(stations, k)(v)) for k in (1, 2))
		y = inner(v) + (first - first[0]) * (outer - inner(v)) / (first[-1] - first[0])
		s = np.minimum(v, ends(y))
		out.append(np.stack([s, y, beneath("wing", s, y) + 0.2 - (depth + 0.2) * share], 1))
	drum = [turned(out[0], TAIL + "_left", a) for a in np.linspace(f["drum"], 0, 10)[:-1]]
	place, along = hinges()[TAIL + "_left"]
	over = [place + along * ((r[0, 1] - place[1]) / along[1]) for r in drum] + [np.array([r[0, 0], r[0, 1], beneath("wing", r[0, 0], [r[0, 1]])[0] + 0.5]) for r in out]
	return np.stack(drum + out), np.stack(over)


class Cut:
	# A hinge line across a panel (facts joints): where it runs, how far it leans, the height or place out of its straight axis
	def __init__(self, name):
		f = FACTS["joints"][name]
		(s0, v0), (s1, v1) = f["hinge"]
		self.slope = (s1 - s0) / (v1 - v0)
		self.at = lambda v: s0 + (np.asarray(v, float) - v0) * self.slope
		self.lean = float(np.hypot(1, self.slope))
		self.lip = np.radians(f["lip"])
		self.panel = Panel("fin" if name == "rudder" else "wing")
		self.span = sorted((v0, v1))
		v = np.linspace(*self.span, 25)
		self.axis = np.polyfit(v, sum(self.panel.skins(self.at(v), v, bare=True)) / 2, 1)
		self.up = lambda v: np.polyval(self.axis, v)


def hinges():
	# {moving part: (a place on its hinge, the unit vector it turns about)} in the measuring frame, which is left-handed: `turned`
	out = {}
	for name, sense in SENSE.items():
		if name not in FACTS["joints"]:
			continue
		c = Cut(name)
		ends = [np.array([float(c.at(v)), v, c.up(v)]) for v in c.span]
		if name == "rudder":
			ends = [e[[0, 2, 1]] for e in ends]
		out[name] = (ends[0] + ends[1]) / 2, (ends[1] - ends[0]) / np.linalg.norm(ends[1] - ends[0]) * sense
	f = FACTS["tailplane"]["pivot"]
	out["tailplane"] = np.array(f["at"]), np.array([0, f["tilt"][1], f["tilt"][0]]) / np.hypot(*f["tilt"])
	if FOLDS:
		out["wing"] = creased()[:2]
	out.update({outer: out[whole] for outer, whole in SHED.items() if whole in out})
	for name in list(out):        # to starboard a surface is the mirror of port's, but a rudder's positive is to port on both sides
		(place, along), mirror = out.pop(name), np.array([1, -1, 1])
		out[name + "_left"], out[name + "_right"] = (place, along), (place * mirror, along * mirror * (1 if name == "rudder" else -1))
	return out


def turned(p, name, degrees):
	# Places on a moving part with it turned so far: positive as the plan's table of joints has it
	if name.startswith("nozzle_petal"):
		import nozzle
		place, k = nozzle.hinges()[name]
	else:
		place, k = hinges()[name]
	a, q = np.radians(degrees), np.asarray(p, float) - place
	return place + q * np.cos(a) + np.cross(k, q) * np.sin(a) + (q @ k)[..., None] * k * (1 - np.cos(a))


class Panel:
	# A wing, tailplane or fin: straight lines run through stations along its span, each [along, front, back, middle height, thickness
	# as a share of the chord, and for a wing how far the nose is lifted, how much higher the trailing edge stands than the leading one, and
	# how far the middle arches over the line between them]. For a fin `along` is height and the middle its place out
	def __init__(self, name):
		self.facts = FACTS[name]
		at = np.array(self.facts["stations"], float)
		self.line = [lambda v, k=k: np.interp(v, at[:, 0], at[:, k]) for k in range(1, 5)]
		cut = self.facts.get("cut")
		self.lift = at[:, [0, 5]] if at.shape[1] > 5 and not cut else None
		self.turn = at[:, [0, 6, 7]] if at.shape[1] > 7 else None
		self.cut = at[:, [0, 5]] if cut else None
		self.first, self.last, self.breaks = at[0, 0], at[-1, 0], at[:, 0]
		if name == "wing" and BREAK:
			self.breaks = np.unique(np.append(self.breaks, BREAK))
		if "swell" in self.facts:
			w = np.array(self.facts["swell"]["stations"], float)
			self.swell = [curved(w, k) for k in range(1, 5)], w[0, 0], w[-1, 0]
			self.breaks = np.unique(np.concatenate([self.breaks, np.arange(np.floor(w[:, 1].min()), w[:, 3].max() + 1, 2.0)]))

	def skins(self, s, v, bare=False):
		# The heights (a fin's places out) of the upper and lower skins at places: aft, and along the span
		front, back, middle, thick = (f(v) for f in self.line)
		x = np.clip((s - front) / (back - front), 0, 1)
		half = np.maximum(aerofoil(x) * thick * (back - front) / 2, 0.06)
		up = middle + self.facts.get("slope", 0.0) * (x - 0.5) * (back - front)
		if self.turn is not None:
			up = up + np.interp(v, self.turn[:, 0], self.turn[:, 1]) * (x - 0.5) - np.interp(v, self.turn[:, 0], self.turn[:, 2]) * (2 * x - 1) ** 2
		if self.lift is not None:
			up = up + np.interp(v, *self.lift.T) * np.clip(1 - x / 0.2, 0, 1) ** 2
		low = up - half
		if "swell" in self.facts and not bare:        # a fairing under the wing: [aft, inner foot, crest, outer foot, depth]
			(inner, crest, outer, deep), start, end = self.swell
			a, b, c = inner(s), crest(s), outer(s)
			u = np.where(v < b, (b - v) / (b - a), (v - b) / (c - b))
			low = low - np.where((s > start) & (s < end), deep(s) * np.clip(1 - u * u, 0, 1) ** 2, 0)
		return up + half, low

	def ring(self, v, front=None, back=None, count=22, close=9):
		# The section at one place along the span, closed: the upper (or outer) skin front to back, its rear end, the lower skin forward,
		# its front end. An end is the panel's own edge, or at a hinge: ("round", cut) the moving part's knuckle about the hinge's axis,
		# ("hollow", cut) the fixed part's hollow round it
		first, last = float(self.line[0](v)), float(self.line[1](v))
		begin = self.cut[max(np.searchsorted(self.cut[:, 0], v, side="right") - 1, 0), 1] if self.cut is not None else 0
		ends, arcs = [[begin or first] * 2, [last] * 2], []
		for k, end in enumerate((front, back)):
			if not end:
				arcs.append(None)
				continue
			kind, c = end
			h, axis = float(c.at(v)), float(c.up(v))
			top, low = (float(z) for z in self.skins(h, v))
			gap, lip = (FACTS["joints"]["gap"], c.lip) if kind == "hollow" else (0.0, (0.0, 0.0))
			away = (1 if k else -1) * (-1 if kind == "hollow" else 1)        # which way the end bulges
			a = np.linspace(np.pi / 2 - lip[0], lip[1] - np.pi / 2, close + 2)
			share = (np.sin(a) + 1) / 2
			r = (low - axis) * -1 * (1 - share) + (top - axis) * share + gap
			s = h + away * c.lean * r * np.cos(a)
			z = np.clip(axis + r * np.sin(a), *(q + d for q, d in zip(self.skins(s, v)[::-1], (0.03, -0.03))))
			ends[k] = [s[0], s[-1]]
			arcs.append(np.stack([s, z], 1)[1:-1])
		x = (1 - np.cos(np.linspace(0, np.pi, count))) / 2
		upper, lower = (ends[0][k] + x * (ends[1][k] - ends[0][k]) for k in (0, 1))
		upper, lower = np.stack([upper, self.skins(upper, v)[0]], 1), np.stack([lower, self.skins(lower, v)[1]], 1)[::-1]
		flat = lambda a, b: a + (b - a) * np.linspace(0, 1, close + 2)[1:-1, None]
		tail = arcs[1] if arcs[1] is not None else flat(upper[-1], lower[0])
		nose = arcs[0][::-1] if arcs[0] is not None else flat(lower[-1], upper[0])
		return np.concatenate([upper, tail, lower, nose])

	def grid(self, spans=None, shear=None, spacing=8.0, follow=None):
		# Rings along spans [(from, to, front end, back end), ...], a wall where one span's ends differ from the next's. `shear`
		# (stations, places) moves each place that far along the span, for an end that is not square to it; `follow` (stations, places,
		# share of the way from lower skin to upper) does the same and keeps to the lines that run out along the span, its edges and hinges
		out = []
		for a, b, front, back in spans or [(self.first, self.last, None, None)]:
			at = np.array([a, *self.breaks[(self.breaks > a + 0.01) & (self.breaks < b - 0.01)], b])
			for v in np.unique(np.concatenate([np.linspace(p, q, max(2, int(np.ceil((q - p) / spacing)) + 1)) for p, q in zip(at, at[1:])])):
				r = self.ring(v, front, back)
				if follow:
					out.append(self.led(r, v, front, back, follow))
					continue
				to = np.full(len(r), v) + (shear(r[:, 0], v) if shear else 0)
				z = r[:, 1] + (sum(self.skins(r[:, 0], to)) - sum(self.skins(r[:, 0], v))) / 2
				out.append(np.stack([r[:, 0], to, z], 1))
		out = np.stack(out)
		return out if not self.facts.get("upright") else out[..., [0, 2, 1]]


	def led(self, r, v, front, back, follow):
		# A ring with its places moved along the span, each on its own line from the front edge or hinge to the rear one
		edge = lambda end, k, at: end[1].at(at) if end else self.line[k](at)
		top, low = self.skins(r[:, 0], v)
		share, s = np.clip((r[:, 1] - low) / np.maximum(top - low, 1e-6), 0, 1), r[:, 0]
		x = (s - edge(front, 0, v)) / (edge(back, 1, v) - edge(front, 0, v))
		for _ in range(6):
			to = v + follow(s, v, share)
			s = edge(front, 0, to) + x * (edge(back, 1, to) - edge(front, 0, to))
		upper, lower = self.skins(s, to)
		over = (r[:, 1] - low) / np.maximum(top - low, 1e-6)
		return np.stack([s, to, lower + over * (upper - lower)], 1)


def plinth(fin, top, count=26):
	# The fin's foot under the rudder, its rear end blunt: closed rings from inside the body up to the rudder's lower edge
	f = FACTS["fin"]["foot"]
	s = np.linspace(500.0, f["aft"], count)
	out = []
	for share in (0.0, 0.5, 1.0):
		z = f["low"] + (top(s) - f["low"]) * share
		over, under = fin.skins(s, z)
		beyond = f["half"] * np.clip((s - 500) / 12, 0.2, 1) - (over - under) / 2
		beyond = np.where(beyond < 0, np.maximum(beyond * 4, -0.35), beyond)        # where the fin itself is the thicker, held clear under its skin
		z = z + np.minimum(beyond, 0) * (share == 1)
		middle, half = (over + under) / 2, (over - under) / 2 + beyond
		out.append(np.concatenate([np.stack([s, middle + half, z], 1), np.stack([s, middle - half, z], 1)[::-1]]))
	return np.stack(out)


def surfaces():
	# The port wing, fin and tailplane, fixed and moving parts apart: {node: rings}
	wing, fin, rear = Panel("wing"), Panel("fin"), Cut("rudder")
	f, gap = FACTS["joints"], FACTS["joints"]["gap"]
	(s0, foot), (s1, low) = f["rudder"]["foot"]
	below = lambda s, v: np.clip((s - s0) / (s1 - s0), 0, 1.02) * (low - foot) * np.clip(1 - abs(v - foot) / 9.0, 0, 1)
	tails = {
		"foot": plinth(fin, lambda s: foot - gap + below(s, foot)),
		"fin": fin.grid([(fin.first, foot - gap, None, None), (foot - gap, fin.last, None, ("hollow", rear))], below),
		"rudder": fin.grid([(foot + gap, fin.last, ("round", rear), None)], below),
		"tailplane": Panel("tailplane").grid(),
	}
	if "fold" in f:
		return {**folding(wing), **tails}
	lead, tail = Cut("flap_leading"), Cut("flaperon")
	inner, outer, ends = f["flap_leading"]["inner"], f["flaperon"]["outer"], np.array(FACTS["trail"]["inner"], float)
	near = lambda s, v: (np.interp(s, *ends.T) - ends[0, 1]) * np.clip((inner - v) / (inner - ends[0, 1]), 0, 1)
	return {
		"wing": wing.grid([(wing.first, inner, None, ("hollow", tail)), (inner, outer, ("hollow", lead), ("hollow", tail)), (outer, wing.last, ("hollow", lead), None)]),
		"flap_leading": wing.grid([(inner + 2 * gap, wing.last, None, ("round", lead))]),
		"flaperon": wing.grid([(ends[0, 1], outer - 2 * gap, ("round", tail), None)], near),
		**tails,
	}


def seam(which):
	# Where one side of the fold ends: a function of (stations, share of the way up from the lower skin to the upper) giving the place out
	f = FACTS["joints"]["fold"]
	low, high = (np.array(f[k], float).T for k in ("lower", "upper"))
	off = f["gap"] if which == "outer" else 0.0
	past = np.array(f["past"], float)        # behind the flap's hinge the outer panel's own end stands further out
	extra = (lambda s: np.interp(s, *past.T)) if which == "outer" else (lambda s: 0.0)
	return lambda s, share: np.interp(s, *low) * (1 - share) + np.interp(s, *high) * share + off + extra(s)


def folding(wing):
	# The wing of a jet that folds it: the part that stays, the panel that goes up, and the surfaces on each
	f, gap = FACTS["joints"], FACTS["joints"]["gap"]
	cut = {n: Cut(n) for n in ("flap_leading_inner", "flap_leading_outer", "flap_trailing", "aileron")}
	first, split = f["flap_leading_inner"]["inner"], f["flap_leading_outer"]["inner"]
	at, reach = f["fold"]["at"], f["fold"]["reach"]
	edge = np.array(f["flap_trailing"]["inner"], float)
	ends = {k: seam(k) for k in ("inner", "outer")}
	to_inner = lambda s, v, share: (ends["inner"](s, share) - at) * np.clip((v - at + reach) / reach, 0, 1)
	to_outer = lambda s, v, share: (ends["outer"](s, share) - at) * np.clip((at + reach - v) / reach, 0, 1)
	fade = f["flap_trailing"]["fade"]
	near = lambda s, v, share: (np.interp(s, *edge.T) - edge[0, 1]) * np.clip((fade - v) / (fade - edge[0, 1]), 0, 1)
	hollow, round_ = (lambda n: ("hollow", cut[n])), (lambda n: ("round", cut[n]))
	return {
		"wing_inner": wing.grid([(wing.first, first, None, hollow("flap_trailing")), (first, at, hollow("flap_leading_inner"), hollow("flap_trailing"))], follow=to_inner),
		"wing_outer": wing.grid([(at, wing.last, hollow("flap_leading_outer"), hollow("aileron"))], follow=to_outer),
		"flap_leading_inner": wing.grid([(first + 2 * gap, split - 2 * gap, None, round_("flap_leading_inner"))]),
		"flap_leading_outer": wing.grid([(split, wing.last, None, round_("flap_leading_outer"))]),
		"flap_trailing": wing.grid([(edge[0, 1], f["flap_trailing"]["outer"], round_("flap_trailing"), None)], follow=near),
		"aileron": wing.grid([(f["aileron"]["inner"], wing.last, round_("aileron"), None)]),
	}


def creased():
	# The line the outer panel folds about, over the drums' middles: (a place on it, the unit vector, how far it goes in degrees)
	f, wing = FACTS["joints"]["fold"], Panel("wing")
	s = np.linspace(*f["span"], 25)
	top = wing.skins(s, np.full(25, float(f["at"])))[0]
	slope, level = np.polyfit(s, top, 1)
	level -= f["under"] + (slope * s + level - top).max()
	a, b = (np.array([v, f["at"], slope * v + level]) for v in f["span"])
	return (a + b) / 2, (b - a) / np.linalg.norm(b - a), f["open"]


STERN = 523.0          # where the body's skin ends


def boom(moving=False, spacing=2.0):
	# The port tail boom's rings, closed: (stations, columns, 3). As far as the seam it is the body's; behind it, the tailplane's root fairing
	f, at = FACTS["boom"], Body("cowl")
	first = dict(zip(at.names, at.corners(np.array([STERN]))[0, :, :2]))
	(_, low, high), (then, low_, high_) = f["front"]["inner"]
	start = [[low, float(under(STERN, low))], *(first[n] for n in ("corner", "wall", "edge", "root", "deck")), high]
	stations = np.array([STERN] + [r[0] for r in f["sections"]])
	corner = np.array([start] + [r[1] for r in f["sections"]], float)
	share = (then - STERN) / (stations[1] - STERN)          # one more section where its inner side has swung out from the collar
	between = corner[0] + (corner[1] - corner[0]) * share
	between[0, 0], between[-1] = low_, high_
	stations, corner = np.insert(stations, 1, then), np.insert(corner, 1, between, 0)
	seam, count, r = np.array(f["seam"], float), len(f["lines"]), np.array(f["round"], float)[:, None]

	def ring(s):
		p = np.stack([[float(curved(np.stack([stations, corner[:, k, c]], 1))(s)) for c in (0, 1)] for k in range(count)])
		start, end, out = p + (np.roll(p, 1, 0) - p) * r / 2, p + (np.roll(p, -1, 0) - p) * r / 2, []
		for k in range(count):
			for t in np.linspace(0, 1, 6):
				out.append((1 - t) ** 2 * start[k] + 2 * t * (1 - t) * p[k] + t * t * end[k])
			for t in np.linspace(0, 1, 7)[1:-1]:
				out.append(end[k] * (1 - t) + start[(k + 1) % count] * t)
		return np.array(out)

	span = np.arange(STERN, 592.1, 0.5)
	rings = np.stack([ring(v) for v in span])
	skin, first = at.half(np.array([STERN]))[0], rings[0]          # it leaves the body on the body's own section, and has its own shape a foot on
	step = np.diff(skin, axis=0)
	along = np.clip(((first[:, None] - skin[:-1]) * step).sum(2) / np.maximum((step**2).sum(1), 1e-9), 0, 1)
	near = skin[:-1] + step * along[..., None]
	near = near[np.arange(len(first)), np.linalg.norm(near - first[:, None], axis=2).argmin(1)] - first
	near *= np.clip(3 - np.linalg.norm(near, axis=1), 0, 1)[:, None]
	fade = np.clip((span - STERN) / 12, 0, 1)
	rings = rings + near * (1 - fade * fade * (3 - 2 * fade))[:, None, None]
	column = np.arange(rings.shape[1])
	place = lambda v: np.stack([np.array([np.interp(v[c], span, rings[:, c, k]) for c in column]) for k in (0, 1)], 1)
	end = np.interp(rings[60, :, 0], seam[:, 0], seam[:, 1])
	for _ in range(3):
		end = np.interp(place(end)[:, 0], seam[:, 0], seam[:, 1])
	low, high = (end + f["gap"], np.full(len(column), 592.0)) if moving else (np.full(len(column), STERN), end)
	steps = int(np.ceil((high - low).max() / spacing)) + 1
	return np.stack([np.concatenate([v[:, None], place(v)], 1) for v in (low + (high - low) * u for u in np.linspace(0, 1, steps))])
