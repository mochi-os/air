# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The SR22's and SR22T's cockpit as the pilot sees it (claude/plans/air-sr22.md, Contract: the cockpit), from cockpit.json: every
# control a node with its joint, on kit.py's shapes, in the working frame [FS, WL, BL], inches. The skin, windows, doors and hood are
# exterior.py's own, so nothing here is placed against a copy of them. numpy only.
import json
from pathlib import Path

import numpy as np

import airframe as A
import exterior as E
from kit import Face, Pit, box, circle, eared, hose, inset, plate, quads, real, rectangle, round_, rounded, tube, turning, unit

F = json.loads((Path(__file__).resolve().parent / "cockpit.json").read_text())["panels"]
WALL = 1.35   # how far inside the skin the trim's face stands: a quarter inch inside the exterior's own lining
AFT, UP, RIGHT = np.eye(3)


def tone(r, g, b):
	"""A paint's colour from the screen's 0-255 to linear light."""
	return tuple(round(float((v / 255 / 12.92) if v < 10.3 else ((v / 255 + 0.055) / 1.055) ** 2.4), 4) for v in (r, g, b))


# each finish: (its colour in linear light, roughness, metal, the engine's material)
FINISHES = {
	"trim": (tone(52, 56, 60), 0.78, 0.0, "cockpit"), "hood": (tone(40, 43, 46), 0.88, 0.0, "cockpit"), "dark": (tone(16, 17, 18), 0.9, 0.0, "cockpit"),
	"black": (tone(26, 28, 30), 0.6, 0.0, "cockpit"), "bezel": (tone(58, 63, 68), 0.55, 0.0, "cockpit"), "key": (tone(48, 52, 56), 0.5, 0.0, "cockpit"),
	"knob": (tone(38, 41, 44), 0.5, 0.0, "cockpit"), "grey": (tone(108, 114, 119), 0.6, 0.0, "cockpit"), "speckle": (tone(88, 92, 96), 0.7, 0.0, "cockpit"),
	"gloss": (tone(14, 15, 16), 0.18, 0.0, "cockpit"), "rubber": (tone(34, 35, 36), 0.85, 0.0, "cockpit"), "headliner": (tone(196, 194, 188), 0.92, 0.0, "fabric"),
	"carpet": (tone(40, 41, 43), 0.96, 0.0, "fabric"), "belt": (tone(24, 25, 27), 0.8, 0.0, "fabric"), "leather": (tone(206, 196, 178), 0.55, 0.0, "leather"),
	"seam": (tone(150, 140, 124), 0.7, 0.0, "leather"), "charcoal": (tone(56, 57, 60), 0.6, 0.0, "leather"),
	"silver": (tone(176, 180, 184), 0.36, 0.6, "metal"), "brushed": (tone(150, 150, 148), 0.34, 0.6, "metal"), "steel": (tone(168, 170, 172), 0.3, 0.75, "metal"),
	"screw": (tone(70, 74, 78), 0.45, 0.5, "metal"), "white": (tone(232, 234, 234), 0.6, 0.0, "cockpit"), "red": (tone(186, 26, 28), 0.42, 0.0, "red"),
	"placard": (tone(196, 34, 32), 0.6, 0.0, "red"), "yellow": (tone(222, 178, 40), 0.6, 0.0, "cockpit"), "green": (tone(40, 120, 70), 0.6, 0.0, "cockpit"),
	"blue": (tone(40, 110, 190), 0.6, 0.0, "cockpit"), "screen": (tone(8, 10, 13), 0.12, 0.0, "display"), "lens": (tone(120, 128, 134), 0.2, 0.0, "lights"),
}


def face(name):
	"""A panel's plane, from its origin and its lean: the way across it is to starboard, up it is up or, on a level one, forward."""
	q = F[name]
	if "slope" in q:
		a = np.radians(q["slope"])
		return Face([*q["origin"], 0], RIGHT, [-np.cos(a), -np.sin(a), 0])
	a = np.radians(q["lean"])
	return Face([*q["origin"], 0], RIGHT, [-np.sin(a), np.cos(a), 0])


def room(s, w, by=WALL):
	"""How far out from the middle a part may reach at a place inside the cabin."""
	return max(A.skin(round(float(s), 1), round(float(w), 1)) - by, 0.5)


def held(name, panel):
	return next(c for c in F[panel]["controls"] if c["name"] == name)


# --- controls -------------------------------------------------------------------------------------
def key(m, f, name, u, v, wide, tall, words=None, height=0.13, mark=None, proud=0.1, travel=0.05, finish="key", round_key=False, well=0.05, lit=None, **how):
	"""A push key in its dark well, lettered or marked."""
	q = f.moved(u, v)
	shape = circle(wide / 2, 24) if round_key else rectangle(wide, tall, min(0.06, wide * 0.2))
	m.flat("fixed", q, circle(wide / 2 + well, 24) if round_key else rectangle(wide + 2 * well, tall + 2 * well, 0.08), 0.006, "dark")
	m.joint(name, q.middle, "slide", q.normal, [[0, 0], [1, -travel]], grip=(q.at(0, 0, proud), np.hypot(wide, tall) * 0.42), momentary=how.pop("momentary", True) or None, **how)
	m.solid(name, q, shape, -0.03, proud, finish, 0.03)
	if words:
		m.text(words, q, 0, 0, height, name, out=proud + 0.004, lamp=name if lit else None, colour=lit)
	if mark == "triangle":
		m.flat(name, q, np.array([(-0.075, -0.05), (0.075, -0.05), (0, 0.07)]), proud + 0.003, "white")
	if mark == "dash":
		m.flat(name, q, rectangle(0.3, 0.03), proud + 0.003, "white")
	return q


def rocker(m, f, name, u, v, wide, tall, points=(-1, 1), rest=0, tilt=10.0, proud=0.13, **how):
	"""A rocker: its far end pressed in at its last position."""
	q = f.moved(u, v)
	m.frame("fixed", q, rectangle(wide + 0.1, tall + 0.1, 0.04), rectangle(wide + 0.02, tall + 0.02, 0.02), -0.02, 0.03, "black", -0.12, 0.01, "dark")
	m.flat("fixed", q, rectangle(wide + 0.03, tall + 0.03, 0.02), -0.11, "dark")
	m.joint(name, q.at(0, 0, 0), "rotate", q.across, [[i, float(np.radians(tilt * p))] for i, p in enumerate(points)], grip=(q.at(0, 0, proud), max(wide, 0.3) * 0.8), positions=len(points), rest=rest, **how)
	s = Face(q.middle, q.up, q.normal)
	way = float(np.sign(s.normal @ q.across))
	side = [(tall / 2, -0.06), (tall / 2, proud), (tall * 0.25, proud * 0.8), (0, proud * 0.72), (-tall * 0.25, proud * 0.8), (-tall / 2, proud), (-tall / 2, -0.06)]
	m.solid_through(name, s, side, -wide / 2 * way, wide / 2 * way, "key", 0.02)
	return q


def knob(m, f, name, u, v, radius, tall, points=None, rest=0, endless=False, sweep=270.0, flutes=24, finish="knob", foot=0.0, cap=None, line=False, parent=None, low=0.0, smooth_rest=0.6, **how):
	"""A knob: stepping through `points`, degrees clockwise from up, or turning over `sweep`, or without end."""
	q = f.moved(u, v)
	if points is not None:
		keys, more = [[i, float(np.radians(p))] for i, p in enumerate(points)], {"positions": len(points), "rest": rest}
	elif endless:
		keys, more = [[0, 0.0], [1, float(2 * np.pi)]], {"endless": True}
	else:
		keys, more = [[0, float(-np.radians(sweep / 2))], [1, float(np.radians(sweep / 2))]], {"smooth": True, "rest": smooth_rest}
	m.joint(name, q.middle, "rotate", q.normal, keys, parent=parent, grip=(q.at(0, 0, low + (tall - low) * 0.7), radius), **more, **how)
	n = flutes * 4
	a = np.arange(n) * 2 * np.pi / n
	way = np.stack([np.cos(a), np.sin(a)], 1)
	grip = (1 - (0.07 * (np.arange(n) % 4 >= 2)))[:, None]
	rows = [q.ring(way * (radius + foot), low), q.ring(way * (radius + foot), low + 0.08)] if foot else []
	rows += [q.ring(way * radius * grip, low + (0.08 if foot else 0)), q.ring(way * radius * 0.96 * grip, tall - 0.07), q.ring(way * radius * 0.88, tall - 0.015), q.ring(way * radius * 0.8, tall)]
	m.band(name, rows, finish, q.at(0, 0, (low + tall) / 2))
	m.flat(name, q, circle(radius * 0.8, n), tall, cap or finish)
	if line:
		m.flat(name, q, rectangle(0.04, radius * 0.5) + [0, radius * 0.5], tall + 0.004, "white")
	return q


def ringed(m, f, name, u, v, outer, inner, high, side=1):
	"""A knob's grip, off its shaft on the ring that what stands in its middle leaves, toward the pilot's eye (or away: side -1), so that
	the pointer tells the two apart; it rides the panel, not the knob, and stays there as the knob turns."""
	away = np.array(F["eye"]["at"]) - f.at(u, v)
	way = np.array([away @ f.across, away @ f.up]) * side
	way *= (outer + inner) / 2 / np.linalg.norm(way)
	m.grips[name] = f.at(u + way[0], v + way[1], high + 0.02), max((outer - inner) / 2, 0.1), "fixed"


def push(m, f, name, parent, u, v, radius, at, finish="knob", travel=0.06, lit=None, **how):
	"""A button in a knob's end, or one alone."""
	q = f.moved(u, v)
	if parent and m.joints[parent]["motion"] == "rotate" and np.allclose(m.joints[parent]["place"], q.middle):
		ringed(m, f, parent, u, v, m.grips[parent][1], radius, at)
	m.joint(name, q.middle, "slide", q.normal, [[0, 0], [1, -travel]], parent=parent, grip=(q.at(0, 0, at), radius), momentary=how.pop("momentary", True) or None, **how)
	m.solid(name, q, circle(radius, 24), at - 0.08, at + 0.02, finish, 0.02)
	return q


def wheel(m, f, name, u, v, radius, wide, share=0.42, finish="knob", ribs=28):
	"""A thumbwheel let into its panel, its axle across it, turning without end."""
	q = f.moved(u, v)
	own = Face(q.at(0, 0, -radius * (1 - share)), q.up, q.normal)
	m.joint(name, own.middle, "rotate", q.across, [[0, 0.0], [1, float(2 * np.pi)]], grip=(q.at(0, 0, radius * share), max(radius * 0.6, 0.2)), endless=True)
	n = ribs * 4
	a = np.arange(n) * 2 * np.pi / n
	way = np.stack([np.cos(a), np.sin(a)], 1)
	rim = way * radius * (1 - 0.05 * (np.arange(n) % 4 >= 2))[:, None]
	rows = [own.ring(way * 0.02, -wide / 2), own.ring(way * radius * 0.93, -wide / 2), own.ring(rim, -wide / 2 + 0.03), own.ring(rim, wide / 2 - 0.03), own.ring(way * radius * 0.93, wide / 2), own.ring(way * 0.02, wide / 2)]
	m.band(name, rows, finish, own.middle)
	long = 2 * radius * np.sqrt(1 - (1 - share) ** 2)
	m.frame("fixed", q, rectangle(wide + 0.16, long + 0.18, 0.05), rectangle(wide + 0.05, long + 0.06, 0.03), -0.02, 0.012, "black", -0.3, 0.005, "dark")


def block(middle, size):
	"""A box square to the frame."""
	return box(middle, AFT, UP, size)


def loft(m, node, rows, finish, caps=(True, True)):
	"""Closed rings one after another; finish: one, or one for each gap between rings."""
	rows = np.asarray(rows, float)
	names = [finish] * (len(rows) - 1) if isinstance(finish, str) else list(finish)
	middle = rows.mean(1)
	step = np.roll(rows, -1, 1)
	t = np.concatenate([quads(rows[:-1], rows[1:], step[1:], step[:-1])])
	inside = np.concatenate([np.repeat(((middle[:-1] + middle[1:]) / 2)[:, None], rows.shape[1], 1).reshape(-1, 3)] * 2)
	own = np.concatenate([np.repeat(np.arange(len(rows) - 1), rows.shape[1])] * 2)
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	if (n * (t.mean(1) - inside)).sum() < 0:
		t, n = t[:, ::-1], -n
	good = np.linalg.norm(n, axis=1) > 1e-7
	for name in dict.fromkeys(names):
		m.put(node, t[good & np.isin(own, [i for i, k in enumerate(names) if k == name])], name)
	for end, row, before in ((0, rows[0], middle[1]), (1, rows[-1], middle[-2])):
		if caps[end]:
			c = row.mean(0)
			_, _, v = np.linalg.svd(row - c)
			flat = np.stack([(row - c) @ v[0], (row - c) @ v[1]], 1)
			turn_ = np.roll(flat, -1, 0) - flat
			bend = turn_[:, 0] * np.roll(turn_[:, 1], -1) - turn_[:, 1] * np.roll(turn_[:, 0], -1)
			if (bend > 1e-6).any() and (bend < -1e-6).any():
				f = row[eared(flat)]
			else:
				f = np.stack([np.broadcast_to(c, row.shape), row, np.roll(row, -1, 0)], 1)
			if (np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0]).sum(0) @ (c - before)) < 0:
				f = f[:, ::-1]
			m.put(node, real(f), names[0 if end == 0 else -1])


def bent(path, wide, deep, side, columns=20, power=2.4):
	"""Rings along a path, `wide` toward `side` and `deep` across it, rounded squares by `power`."""
	p = np.asarray(path, float)
	along = np.gradient(p, axis=0)
	along /= np.linalg.norm(along, axis=1, keepdims=True)
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	c, s = np.sign(np.cos(a)) * np.abs(np.cos(a)) ** (2 / power), np.sign(np.sin(a)) * np.abs(np.sin(a)) ** (2 / power)
	rows = []
	for q, t, w, d in zip(p, along, np.broadcast_to(wide, len(p)), np.broadcast_to(deep, len(p))):
		u = unit(np.asarray(side, float) - (np.asarray(side, float) @ t) * t)
		v = np.cross(t, u)
		rows.append(q + np.outer(c, u) * w / 2 + np.outer(s, v) * d / 2)
	return np.array(rows)


def eased(points, times=5):
	"""A smooth line through points of any width, their columns all carried."""
	p = np.asarray(points, float)
	q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	t = np.linspace(0, 1, times, endpoint=False)[:, None]
	return np.vstack([0.5 * (2 * q[i] + (q[i + 1] - q[i - 1]) * t + (2 * q[i - 1] - 5 * q[i] + 4 * q[i + 1] - q[i + 2]) * t**2 + (3 * q[i] - q[i - 1] - 3 * q[i + 1] + q[i + 2]) * t**3) for i in range(1, len(q) - 2)] + [p[-1:]])


def turning(points, times=4):
	"""`eased`, for a line whose points stand close at a corner and far apart beyond it: each stretch is given time by the root of its
	length, so that the line neither swings past a point nor runs back on itself."""
	p = np.asarray(points, float)
	q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	at = np.concatenate([[0], np.cumsum(np.sqrt(np.maximum(np.linalg.norm(np.diff(q, axis=0), axis=1), 1e-9)))])
	rows = []
	for i in range(1, len(q) - 2):
		t = (at[i] + (at[i + 1] - at[i]) * np.linspace(0, 1, times, endpoint=False))[:, None]
		mix = lambda a, b, s, e: (a * (e - t) + b * (t - s)) / (e - s)
		a = [mix(q[k], q[k + 1], at[k], at[k + 1]) for k in range(i - 1, i + 2)]
		b = [mix(a[0], a[1], at[i - 1], at[i + 1]), mix(a[1], a[2], at[i], at[i + 2])]
		rows.append(mix(b[0], b[1], at[i], at[i + 1]))
	return np.vstack(rows + [p[-1:]])


def beside(line, out, by):
	"""A flat line's points moved `by` along `out`; where that carries them past the inside of a corner, gathered at the corner instead."""
	q = line + out * np.asarray(by, float).reshape(-1, 1)
	a, b = line[:-1], np.diff(line, axis=0)
	t = np.clip(((q[:, None] - a) * b).sum(-1) / np.maximum((b * b).sum(-1), 1e-12), 0, 1)
	good = np.nonzero(np.linalg.norm(q[:, None] - a - b * t[..., None], axis=-1).min(1) > np.abs(by) * 0.97 - 1e-9)[0]
	return np.column_stack([np.interp(np.arange(len(q)), good, q[good, k]) for k in (0, 1)])


def sheet(m, node, grid, finish, out):
	"""An open sheet through rows of points, facing the way `out` points, a finish for all or for each row's gap."""
	g = np.asarray(grid, float)
	names = [finish] * (len(g) - 1) if isinstance(finish, str) else list(finish)
	for name in dict.fromkeys(names):
		for i in [k for k, n in enumerate(names) if n == name]:
			a, b, c, d = g[i, :-1], g[i + 1, :-1], g[i + 1, 1:], g[i, 1:]
			t = real(quads(a, b, c, d))
			if len(t):
				n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
				m.put(node, t if (n @ np.asarray(out, float)).sum() > 0 else t[:, ::-1], name)


# --- the panel ------------------------------------------------------------------------------------
def hood(m):
	"""The glareshield: over the displays to the windscreen's foot, its rolled rim, and its inside down to the displays' plane."""
	m.region = "hood"
	fore, edge, _ = E.glareshield()
	d = face("display")
	lean = np.tan(np.radians(F["display"]["lean"]))
	plane = lambda w: d.middle[0] - (w - d.middle[1]) * lean
	rim = edge.copy()
	rim[:, 0] = plane(rim[:, 1]) + np.interp(rim[:, 1], [112.4, 115.0, 116.5, 118.9], [0.35, 0.5, 1.1, 1.8])   # it stands off the displays most at its top, and dies away down its flanks
	fine = turning(rim, 4)
	far = eased(fore, 4)
	step = np.gradient(fine[:, 1:], axis=0)
	step /= np.maximum(np.linalg.norm(step, axis=1, keepdims=True), 1e-9)
	out = np.stack([step[:, 1], -step[:, 0]], 1)   # across the rim, away from the displays: the rim runs to starboard
	out *= np.sign(out[len(out) // 2, 0])
	r = np.interp(fine[:, 1], [112.4, 115.5, 117.5], [0.17, 0.22, 0.3])
	rows = [far + (fine - far) * t + np.outer(np.full(len(fine), 0.9 * np.sin(np.pi * t)), UP) * np.clip(1 - np.abs(fine[:, 2:]) / 24, 0, 1) for t in np.linspace(0, 1, 13)[:-1]]
	for a in np.radians((0, 30, 60, 90, 120, 150, 180)):
		rows.append(np.column_stack([fine[:, 0] - r + r * np.sin(a) + 0.15, beside(fine[:, 1:], -out, r * (1 - np.cos(a)))]))
	reach = r * 2 + 0.3
	z_ = np.linspace(fine[0, 2], fine[-1, 2], 400)
	top = np.interp(z_, np.maximum.accumulate(fine[:, 2]) + np.arange(len(fine)) * 1e-6, fine[:, 1])

	def drawn(z, by):   # how high the panel's face may reach at a buttline to keep that far inside the rim
		near = np.abs(z_ - z) <= by
		return (top[near] - np.sqrt(by**2 - (z_[near] - z) ** 2)).min()
	across_ = np.maximum.accumulate((fine[:, 1:] - out * reach[:, None])[:, 1])
	across_ += np.arange(len(fine)) * 1e-4
	inner = np.array([[drawn(np.clip(z, z_[0], z_[-1]), by), z] for z, by in zip(across_, reach)])
	inside = np.column_stack([plane(inner[:, 0]) + 0.02, inner])
	half = len(rows)
	rows.append(inside)
	g = np.array(rows)
	sheet(m, "fixed", g[:half - 6], "hood", UP)
	sheet(m, "fixed", g[:half - 6], "hood", -UP)   # its underside, seen past its ends
	tris = quads(g[half - 7:-1, :-1], g[half - 6:, :-1], g[half - 6:, 1:], g[half - 7:-1, 1:])
	n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	middle = np.concatenate([np.repeat(np.column_stack([fine[:, 0] - r, fine[:, 1:] - out * r[:, None]])[None, :-1], len(g) - half + 6, 0).reshape(-1, 3)] * 2)
	flip = (n * (tris.mean(1) - middle)).sum(1) < 0
	last = np.concatenate([np.repeat(np.arange(len(g) - half + 6), len(fine) - 1)] * 2) == len(g) - half + 5
	flip = np.where(last, n @ [1, 0, 0] < 0, flip)
	tris = real(np.where(flip[:, None, None], tris[:, ::-1], tris))
	m.put("fixed", tris, "hood")
	lip = inside - [0.35, 0, 0]   # and on past the panel's face, so that no light shows between the two
	tris = quads(inside[:-1], lip[:-1], lip[1:], inside[1:])
	n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	m.put("fixed", real(np.where(((n * (d.middle - tris.mean(1))).sum(1) < 0)[:, None, None], tris[:, ::-1], tris)), "hood")
	for ring in (g[:, 0], g[:, -1]):   # each end runs on into the pillar, so that no gap shows past it
		wall = np.array([[s_, w_, np.sign(z_) * max(abs(z_), room(s_, w_, 0.6))] for s_, w_, z_ in ring])
		t = real(quads(ring[:-1], ring[1:], wall[1:], wall[:-1]))
		m.put("fixed", np.concatenate([t, t[:, ::-1]]), "hood")
	over = real(quads(g[:half - 7, :-1], g[1:half - 6, :-1], g[1:half - 6, 1:], g[:half - 7, 1:]))
	over = over[np.abs(over[..., 2]).max(1) > np.abs(fine[:, 2]).max() - 2.5]   # there it folds aft and down to the windscreen's foot, and both its sides show
	m.put("fixed", np.concatenate([over, over[:, ::-1]]), "hood")
	# the plate the displays stand on, from the hood's inside down to the switches' shelf
	low = F["dash"]["section"][0][1] - 0.15
	plan = np.column_stack([inside[:, 2], (inside[:, 1] - d.middle[1]) / d.up[1]])
	end = [(z, (low - d.middle[1]) / d.up[1]) for z in (plan[-1, 0], plan[0, 0])]
	m.region = "display"
	m.flat("fixed", d, np.vstack([plan, end]), -0.02, "trim")
	for z, w in (plan[0], plan[-1]):   # and on outboard to the wall, under the windscreen's foot
		far = np.sign(z) * room(118, 110, 1.2)
		side = [(z - np.sign(z) * 0.05, end[0][1] - 0.4), (z - np.sign(z) * 0.05, w + 0.1), (z, w + 0.1), (far, w - 1.4), (far, end[0][1] - 0.4)]
		m.flat("fixed", d, side, -0.05, "trim")


def displays(m):
	"""Both display units, the strip between them, the ignition and the fresh air vents."""
	m.region = "display"
	d, q = face("display"), F["display"]
	for name, middle in (("pfd", -10.185), ("mfd", 4.83)):
		s = q["screens"][name]
		opening = rectangle(s["opening"][1] - s["opening"][0], s["opening"][3] - s["opening"][2], 0.12) + [middle, (s["opening"][2] + s["opening"][3]) / 2]
		outer, wide = rectangle(13.98, 9.75, 0.35) + [middle, 3.87], rectangle(12.75, 8.2, 0.25) + [middle, 3.86]
		m.frame("fixed", d, outer, wide, -0.3, 0.3, "bezel", 0.3, 0.07)
		m.band("fixed", [d.ring(wide, 0.3), d.ring(opening, 0.17), d.ring(opening, 0.1)], "bezel", d.at(middle, 3.8, 0.3), True)
		m.flat("fixed", d, rectangle(*(np.ptp(opening, 0) + 0.02), 0.12) + opening.mean(0), 0.12, "screen")
		a = s["active"]
		m.screens[name] = [d.at(u, v, 0.125) for u, v in ((a[0], a[3]), (a[1], a[3]), (a[1], a[2]), (a[0], a[2]))]
		for u, v in ((-6.62, 8.35), (6.62, 8.35), (-6.62, -0.72), (6.62, -0.72)):
			m.screw("fixed", d.moved(0, 0, 0.3), middle + u, v, 0.11)
		m.turned("fixed", d.moved(0, 0, 0.3), middle - 6.62, 7.9, [(0.1, -0.02), (0.1, 0.008)], "lens", 14)   # the light sensor
		arc = np.array([(u, 8.72 - 0.42 * np.cos(np.pi / 2 * u / 1.5) ** 0.7) for u in np.linspace(-1.49, 1.49, 15)])
		m.solid("fixed", d, np.vstack([arc, [(1.49, 8.74), (-1.49, 8.74)]]) + [middle, 0], 0.29, 0.325, "bezel", 0.01)
		m.text("GARMIN", d, middle, 8.53, 0.15, out=0.33)
		edge = middle + 6.72 if name == "mfd" else -3.63
		for v, long in ((6.02, 1.04), (4.62, 1.1)):
			m.frame("fixed", d.moved(edge, v, 0.3), rectangle(0.2, long + 0.1, 0.04), rectangle(0.1, long, 0.02), -0.01, 0.02, "bezel", -0.02, 0.005)
			m.flat("fixed", d.moved(edge, v, 0.3), rectangle(0.11, long + 0.01), 0.004, "dark")
	for c in q["controls"]:
		if "softkey" in c["name"]:
			key(m, d.moved(0, 0, 0.3), c["name"], *c["at"], *c["size"], mark="triangle")
	m.solid("fixed", d, rectangle(0.92, 9.75, 0.06) + [-2.675, 3.87], -0.3, 0.14, "bezel", 0.04)
	strip = d.moved(0, 0, 0.14)
	for u in (-2.9, -2.45):
		m.screw("fixed", strip, u, 8.3, 0.1)
	m.text("DISPLAY\nBACKUP", strip, -2.675, 7.72, 0.105)
	c = held("display_backup", "display")
	key(m, strip, "display_backup", *c["at"], 0.42, 0.42, round_key=True, finish="red", proud=0.2, momentary=False, positions=2, rest=0)
	m.text("BARO", strip, -2.675, 6.17, 0.11)
	m.text("PUSH STD", strip, -2.675, 5.98, 0.08)
	c = held("barometer", "display")
	knob(m, strip, "barometer", *c["at"], c["radius"], 0.62, endless=True, flutes=18, foot=0.05)
	push(m, strip, "barometer_push", "barometer", *c["at"], c["radius"] * 0.7, 0.62)
	ignition(m, d)
	for side, sign in (("left", -1), ("right", 1)):
		vent(m, side, sign)


def ignition(m, d):
	q, c = F["dash"]["ignition"], held("ignition", "display")
	m.solid("fixed", d, rounded(q["outline"], q["radius"], 4), -0.05, 0.08, "bezel", 0.03)
	f = d.moved(*c["at"], 0.08)
	m.turned("fixed", f, 0, 0, [(0.86, -0.02), (0.86, 0.06), (0.8, 0.1)], "dark", 40)
	knob(m, f, "ignition", 0, 0, c["radius"], c["high"] - 0.1, points=c["angles"], rest=3, flutes=30, foot=0.12, finish="bezel", cap="bezel")
	m.solid("ignition", f, rounded([(-0.17, 0.55), (0.17, 0.55), (0.1, 0.98), (-0.1, 0.98)], 0.06), 0.1, c["high"] - 0.22, "bezel", 0.04)
	m.flat("ignition", f, rectangle(0.05, 0.3) + [0, 0.8], c["high"] - 0.215, "white")
	m.frame("ignition", f, circle(0.52, 32), circle(0.4, 32), c["high"] - 0.14, c["high"] - 0.02, "silver", None, 0.03)
	m.lamps["ignition_ring"] = {"at": f.at(0, 0, c["high"] - 0.01), "normal": f.normal, "right": f.across, "up": f.up, "size": [1.04, 1.04], "colour": "white", "joint": "ignition"}
	push(m, f, "ignition_start", None, 0, 0, 0.39, c["high"] - 0.04, "silver", 0.08)
	ringed(m, f, "ignition", 0, 0, c["radius"], 0.39, c["high"] - 0.04)
	for word, turn in zip(("OFF", "RIGHT", "LEFT", "BOTH"), c["angles"]):
		a = np.radians(turn)
		way = np.array([np.sin(a), np.cos(a)])
		m.mark([[tuple(way * 0.98), tuple(way * 1.14)]], f, 0.2)
		m.text(word, f, *(way * {"OFF": 1.42, "RIGHT": 1.5, "LEFT": 1.42, "BOTH": 1.32}[word]), 0.13)
	m.text("ENGINE", d, -20.35, 2.62, 0.2, out=0.086)
	m.text("PUSH TO START", d, -20.1, 2.3, 0.115, out=0.086)


def vent(m, side, sign):
	q = F["vent"]
	f = Face([q["at"][0] - 0.6, q["at"][1], sign * q["at"][2]], RIGHT, face("display").up)
	r = q["radius"]
	m.turned("fixed", f, 0, 0, [(r + 0.12, 0.0), (r + 0.12, 0.3), (r + 0.02, 0.45), (r - 0.18, 0.42), (r - 0.24, 0.25)], "silver", 48)
	m.joint(f"vent_{side}", f.middle, "rotate", f.normal, [[0, 0.0], [1, float(np.radians(270))]], grip=(f.at(0, 0, 0.4), r * 0.8), smooth=True, rest=0.5)
	m.turned(f"vent_{side}", f, 0, 0, [(r - 0.25, 0.1), (r - 0.27, 0.3), (r - 0.4, 0.4), (r - 0.5, 0.3), (0.55, 0.22), (0.5, 0.36), (0.38, 0.42), (0.0, 0.42)], "silver", 48)
	for k in range(3):   # its vanes
		m.solid(f"vent_{side}", f.moved(0, 0, 0.24, 60 * k), rectangle(0.07, 2 * r - 0.9), 0, 0.09, "silver", 0.02)


def switches(m):
	"""The switches' shelf under the pilot's display, the dimmer and the checklist's wheel."""
	m.region = "display"
	f, q = face("switch"), F["switch"]
	a, b, c, d = q["panel"]
	m.solid("fixed", f, rectangle(b - a, d - c, 0.12) + [(a + b) / 2, (c + d) / 2], -0.05, 0.05, "black", 0.02)
	p = f.moved(0, 0, 0.05)
	momentary = ("ice_maximum", "ice_windshield")
	on = ("battery_1", "battery_2", "alternator_1", "alternator_2", "strobe")
	groups = {}
	for s in q["controls"]:
		if s["kind"] != "rocker":
			continue
		if s["name"] in momentary:
			rocker(m, p, s["name"], *s["at"], *s["size"], points=(0, 1), rest=0, momentary=True)
		else:
			rocker(m, p, s["name"], *s["at"], *s["size"], rest=int(s["name"] in on))
		m.text(s["lettering"], p, *s["legend"], 0.13)
		groups.setdefault(s["group"], []).append(s["legend"][0])
	for name, at in groups.items():
		if name:
			low, high, middle = min(at) - 0.22, max(at) + 0.22, (min(at) + max(at)) / 2
			gap = len(name) * 0.056 + 0.08
			m.text(name, p, middle, -0.84, 0.13)
			m.mark([[(low, -0.66), (low + 0.06, -0.82), (middle - gap, -0.82)], [(middle + gap, -0.82), (high - 0.06, -0.82), (high, -0.66)]], p, 0.13)
	for word, u, low, high in (("ON", -16.5, -17.6, -15.5), ("ON", -14.45, -15.3, -13.65), ("ON", -12.65, -12.9, -12.4), ("ON", -12.0, -12.25, -11.8), ("HIGH", -11.45, None, None), ("ON", -10.5, -10.75, -10.25)):
		m.text(word, p, u, 1.18, 0.12)
		if low is not None:
			gap = 0.14
			m.mark([[(low, 1.18), (u - gap, 1.18)], [(u + gap, 1.18), (high, 1.18)]], p, 0.1)
	c = held("dimmer", "switch")
	knob(m, p, "dimmer", *c["at"], c["radius"], c["high"], flutes=20, line=True, foot=0.04)
	m.text("INST\nLIGHTS", p, c["at"][0], -0.55, 0.13)
	c = held("checklist", "switch")
	wheel(m, p, "checklist", *c["at"], 0.55, c["size"][0])
	push(m, p, "checklist_push", None, c["at"][0], c["at"][1] - 0.78, 0.09, 0.03)
	m.text("CHECKLIST", p, c["at"][0], -0.84, 0.115)


def swept(z):
	"""How far aft of its middle the dash's face stands at a buttline."""
	return np.interp(np.abs(z), *np.array(F["dash"]["sweep"]["line"], float).T)


def fine(knots, times=6, closed=False):
	"""A smooth line through points, closed on itself or not."""
	p = np.asarray(knots, float)
	q = np.vstack([p[-1:], p, p[:2]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	t = np.linspace(0, 1, times, endpoint=False)[:, None]
	out = [0.5 * (2 * q[i] + (q[i + 1] - q[i - 1]) * t + (2 * q[i - 1] - 5 * q[i] + 4 * q[i + 1] - q[i + 2]) * t**2 + (3 * q[i] - q[i - 1] - 3 * q[i + 1] + q[i + 2]) * t**3) for i in range(1, len(q) - 2)]
	return np.vstack(out + ([] if closed else [p[-1:]]))


def cup(sign):
	"""A stick housing's rim, its middle, the way it opens and its two axes."""
	rim = fine(np.array(F["dash"]["cup"]["rim"]) * [1, 1, -sign], 4, True)
	middle = rim.mean(0)
	_, _, v = np.linalg.svd(rim - middle)
	n = v[2] * np.sign(v[2][1])
	return rim, middle, n, v[0], v[1]


def dash(m):
	"""The panel's lower half: shelf, brushed band and roll, its ends swept aft to the doors, and the housings the sticks' shafts come out of."""
	m.region = "dash"
	q = F["dash"]
	section, band = np.array(q["section"], float), q["band"]
	rows = [section[0]]
	for a, b in zip(section, section[1:]):   # no row further from the next than a fifth of an inch where the housings cut it
		steps = max(1, int(np.ceil(np.linalg.norm(b - a) / 0.3))) if a[0] > 122 and b[1] > 103.3 else 1
		rows += [a + (b - a) * k / steps for k in range(1, steps + 1)]
	rows = np.array(rows)
	share = np.clip(np.where(np.arange(len(rows)) < 8, (rows[:, 0] - 118.3) / 3.5, (rows[:, 0] - 106) / 15), 0, 1)   # the shelf's root and the underside keep their stations
	line = np.array(q["sweep"]["line"], float)
	z = np.unique(np.concatenate([np.linspace(0, 14, 8), np.arange(14, 20.8, 0.35), line[line[:, 0] > 20, 0]]))
	z = np.concatenate([-z[::-1], z[1:]])
	limit = np.array([room(s, w) for s, w in rows])
	grid = np.array([np.column_stack([s + swept(z) * k, np.full(len(z), w), np.clip(z * e / 24.6, -e, e) if abs(e - 24.6) > 0.01 else z]) for (s, w), k, e in zip(rows, share, limit)])
	openings = [cup(sign) for sign in (-1, 1)]
	for name in ("trim", "brushed"):
		faces = []
		for i in range(len(rows) - 1):
			bright = band[1][1] - 1e-6 <= rows[i + 1][1] and rows[i][1] <= band[0][1] + 1e-6 and rows[i][0] > 122.2
			if bright != (name == "brushed"):
				continue
			a, b, c, d = grid[i, :-1], grid[i + 1, :-1], grid[i + 1, 1:], grid[i, 1:]
			t = quads(a, b, c, d)
			for rim, middle, n, u, v in openings:   # cut to the housing's own wall, which narrows as it goes deeper, under its rolled edge
				p, r = t.reshape(-1, 3), np.stack([(rim - middle) @ u, (rim - middle) @ v], 1)
				deep = (p - middle) @ n
				k = np.interp(deep, [-2.9, -2.3, -1.3, -0.35], [0.45, 0.88, 1.08, 1.12])
				field = np.minimum.reduce([E.within((p - middle) @ u / k, (p - middle) @ v / k, r), deep + 2.85, 4 - deep, 107.6 - p[:, 1]])
				_, (p, f) = E.cut(p, np.arange(len(p)).reshape(-1, 3), field)
				t = p[f]
			t = real(t)
			out = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
			way = UP if i < 4 else AFT if rows[i][1] > 103 else -UP
			if len(t):
				faces.append(t if (out @ way).sum() > 0 else t[:, ::-1])
		m.put("fixed", real(np.concatenate(faces)), name)
	for sign, (rim, middle, n, u, v) in zip((-1, 1), openings):
		grown = lambda k, h: middle + (rim - middle) * k + n * h
		loft(m, "fixed", [grown(0.55, -2.6), grown(0.85, -2.2), grown(0.97, -0.9), grown(0.985, -0.1), grown(1.02, 0.08), grown(1.1, 0.1), grown(1.17, -0.02), grown(1.21, -0.35), grown(1.16, -1.3), grown(0.95, -2.3), grown(0.6, -2.9)], ["dark", "dark", "dark", "bezel", "bezel", "bezel", "bezel", "trim", "trim", "trim"], (False, True))
		foot, height = grown(1.12, 0.0), np.zeros(len(rim))   # where the dash stands above the rim, a wall from the cut's edge down to it
		whole = quads(grid[:-1, :-1], grid[1:, :-1], grid[1:, 1:], grid[:-1, 1:])
		whole = whole[(np.linalg.norm(whole.mean(1) - middle, axis=1) < 6)]
		a_, e, g_ = whole[:, 0], whole[:, 1] - whole[:, 0], whole[:, 2] - whole[:, 0]
		side = np.cross(n, g_)
		size = (e * side).sum(1)
		size = np.where(np.abs(size) < 1e-9, 1e-9, size)
		for k, p in enumerate(foot):
			x = ((p - a_) * side).sum(1) / size
			y = (np.cross(p - a_, e) @ n) / size
			h = (g_ * np.cross(p - a_, e)).sum(1) / size
			hit = (x > -1e-6) & (y > -1e-6) & (x + y < 1 + 1e-6) & (h > 0) & (h < 2)
			height[k] = h[hit].max() if hit.any() else 0
		up_, down = foot + np.outer(height, n) * 1.02, grown(1.12, -0.4)
		j = np.nonzero((height > 0.02) | (np.roll(height, -1) > 0.02))[0]
		i = (j + 1) % len(rim)
		t = real(quads(up_[j], down[j], down[i], up_[i]))
		m.put("fixed", np.concatenate([t, t[:, ::-1]]), "trim")
		c = grown(0.55, -2.6)
		t = np.stack([np.broadcast_to(c.mean(0), c.shape), c, np.roll(c, -1, 0)], 1)
		m.put("fixed", t if (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) @ n).sum() > 0 else t[:, ::-1], "dark")
		top = [grown(1.05, 0.11)[k] for k in np.argsort(-rim[:, 1])[:9]]   # the roll trim's marks on the rim's top
		top = sorted(top, key=lambda p: p[0])
		g = pointed(np.mean(top, 0), n)
		for k, p in enumerate(top[1:8]):
			x, y = (p - g.middle) @ g.across, (p - g.middle) @ g.up
			m.mark([[(x, y - (0.12 if k == 3 else 0.07)), (x, y + 0.07)]], g, 0.35 if k == 3 else 0.2, out=0.02)


# --- the sticks -----------------------------------------------------------------------------------
def sticks(m):
	"""Each side stick: a shaft that slides for pitch and turns for roll, and a handle leaning inboard from its end."""
	q = F["stick"]
	for side, sign in (("left", 1), ("right", -1)):   # the left one's numbers, mirrored for the right
		m.region = "stick"
		put = lambda p: np.array([p[0], p[1], p[2] * sign], float)
		(s0, w0), (s1, w1) = q["shaft"]
		line = q["line"] * sign
		slide, roll = f"stick_{side}_pitch", f"stick_{side}_roll"
		path = fine(q["path"], 5)
		centre = path[:, :3] * [1, 1, sign]
		grip = centre[int(len(centre) * 0.55)]
		m.joint(slide, [s1, w1, line], "slide", AFT, [[-1, q["travel"]["pitch"][0]], [0, 0], [1, q["travel"]["pitch"][1]]], flown=True, rest=0)
		m.joint(roll, [s1, w1, line], "rotate", AFT, [[-1, float(np.radians(q["travel"]["roll"][0]))], [0, 0], [1, float(np.radians(q["travel"]["roll"][1]))]], parent=slide, flown=True, rest=0)
		half = rectangle(q["wide"], q["tall"], 0.12, 3)
		loft(m, roll, [[[s, w0 + y, line + x] for x, y in half] for s in (s0, s1)], "silver")
		a, b, r = q["collar"]
		f = Face([0, w1, line], RIGHT, UP)
		m.turned(roll, f, 0, 0, [(r * 0.8, a), (r * 0.97, a + 0.06), (r, a + 0.2), (r, b - 0.05), (r * 0.95, b)], "bezel", 28)
		scale = Face([125.4, w0 + q["tall"] / 2, line], -AFT * sign, RIGHT * -sign)   # the pitch trim's scale along the shaft's top, read from its own seat
		m.solid(roll, scale, rectangle(2.6, 0.42, 0.05), -0.02, 0.012, "black")
		m.text("TRIM\nDN", scale, -0.95 * sign, 0, 0.13, roll, out=0.018)
		m.mark([[((-0.55 + 0.22 * k) * sign, 0.08), ((-0.4 + 0.22 * k) * sign, 0.08)] for k in range(7)] + [[(0.2 * sign, -0.05), (0.2 * sign, 0.17)]], scale, 0.3, roll, out=0.018)
		plane = unit([0, 0.75, -0.66 * sign])   # across the handle in the plane it leans in, its outboard edge positive
		rows = bent(centre, path[:, 3], path[:, 4], plane, 32, 2.3)
		whole = Pit()
		loft(whole, "handle", rows, "gloss")
		whole = np.concatenate([part for part, _ in whole.nodes["handle"]])
		hat, red, talk = ((put(at), put(way)) for at, way in (q["trim"], q["disconnect"], q["talk"]))
		d = pointed(*stood(whole, *red))
		away = whole.reshape(-1, 3) - d.middle   # the disconnect button lies in a dish: the handle is cut open under its rim
		_, (p, f) = E.cut(whole.reshape(-1, 3), np.arange(len(away)).reshape(-1, 3), np.maximum(0.33 - np.linalg.norm(away - np.outer(away @ d.normal, d.normal), axis=1), -9) - 9 * (np.abs(away @ d.normal) > 0.5))
		m.put(roll, real(p[f]), "gloss")
		# The rubber on its back: its upper end reaches further along the lobe's side than along the other
		g0, g1 = (v * (len(rows) - 1) for v in q["grip"])
		n, columns = np.arange(len(rows)), rows.shape[1]
		reach = g1 + 0.035 * len(rows) * np.clip(-((rows[len(rows) // 2] - centre[len(rows) // 2]) @ plane) / 0.6, 0, 1)
		share = np.linspace(0, 1, 26)
		grown = np.stack([np.stack([np.interp(g0 + (reach[k] - g0) * share, n, rows[:, k, a]) for a in range(3)], 1) for k in range(columns)], 1)
		middle = np.stack([np.interp(g0 + (g1 - g0) * share, n, centre[:, a]) for a in range(3)], 1)
		way = np.gradient(middle, axis=0)
		way = AFT - way * ((way @ AFT) / (way * way).sum(1))[:, None]
		way /= np.linalg.norm(way, axis=1, keepdims=True)
		edge = np.where((share > 0) & (share < 1), 1.0, -0.5)[:, None, None]
		loft(m, roll, grown + (grown - middle[:, None]) * 0.03 * edge + way[:, None] * 0.09 * np.clip(edge, 0, 1), "rubber")
		h = pointed(*stood(whole, *hat))
		for name, axis, spread, off in (("trim_longitudinal", h.across, 0.2, 0.17), ("trim_lateral", h.up, 0.2, -0.17)):   # their grips apart on the one hat
			m.joint(f"stick_{side}_{name}", h.at(0, 0, -0.1), "rotate", axis, [[-1, -spread], [0, 0], [1, spread]], parent=roll if name.endswith("longitudinal") else f"stick_{side}_trim_longitudinal", grip=(h.at(0, off, 0.5), 0.17), momentary=True, rest=0)
		own = f"stick_{side}_trim_lateral"
		m.turned(roll, h, 0, 0, [(0.29, -0.3), (0.29, 0.03), (0.26, 0.07), (0.2, 0.08)], "black", 28)
		m.turned(own, h, 0, 0, [(0.15, 0.0), (0.25, 0.1), (0.25, 0.24), (0.31, 0.28), (0.31, 0.44), (0.28, 0.48)], "black", 28)
		for k in range(6):   # its ribs, each standing a little lower than the one before
			m.solid(own, h, rectangle(0.38 - 0.03 * abs(2 * k - 5), 0.035) + [0, (2.5 - k) * 0.062], 0.46, 0.535 - 0.01 * k, "black", 0.012)
		for letter, u, v in (("U", 0, 0.24), ("D", 0, -0.24), ("L", -0.245, 0), ("R", 0.245, 0)):
			m.text(letter, h, u, v, 0.055, own, out=0.486)
		m.turned(roll, d, 0, 0, [(0.33, -0.3), (0.345, 0.0), (0.32, 0.035), (0.285, 0.02), (0.13, -0.17), (0.125, -0.24)], "black", 32)
		push(m, d, f"stick_{side}_disconnect", roll, 0, 0, 0.105, 0.0, "red")
		at, way = stood(whole, put(q["label"]), AFT * 0.5 + np.array([0, 0.66, 0.75 * sign]))
		k = pointed(at, way, -AFT)
		a, b, c = (stood(whole, k.at(u, v), way)[0] for u, v in ((-0.22, -0.05), (0.22, -0.05), (0, 0.06)))   # as the skin lies under it
		lies = np.cross(b - a, c - a)
		m.text("A/P DISC", pointed((a + b + c) / 3, lies * np.sign(lies @ way), -AFT), 0, 0, 0.07, roll, out=0.03)
		t = pointed(*stood(whole, *talk))
		m.turned(roll, t, 0, 0, [(0.25, -0.2), (0.25, 0.02), (0.22, 0.03), (0.2, 0.0)], "black", 24)
		push(m, t, f"stick_{side}_talk", roll, 0, 0, 0.18, 0.05, "black")


def stood(t, at, way):
	"""Where a line along `way` through a place first meets triangles from outside, and `way` itself."""
	way = unit(way)
	eye = np.asarray(at, float) + way * 3
	e1, e2, s = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0], eye - t[:, 0]
	h = np.cross(-way, e2)
	size = (e1 * h).sum(1)
	size = np.where(np.abs(size) < 1e-12, 1e-12, size)
	u, across = (s * h).sum(1) / size, np.cross(s, e1)
	v, r = (across @ -way) / size, (e2 * across).sum(1) / size
	hit = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (r > 0)
	if not hit.any():
		raise ValueError("nothing there to stand on")
	return eye - way * r[hit].min(), way


# --- the footwell ---------------------------------------------------------------------------------
def footwell(m):
	"""Pedals on their tubes, the wall they stand before, and what hangs under the dash."""
	m.region = "footwell"
	q = F["pedals"]
	wide, tall, whole = q["plate"]
	a = np.radians(q["lean"])
	s, w = q["foot"]
	ts, tw, r = q["tube"]
	for side, (left, right) in {"": q["lines"][:2], "copilot_": q["lines"][2:]}.items():
		m.put("fixed", tube([ts, tw, left - 3.4], [ts, tw, right + 3.4], r / 2, r / 2, 14), "steel")
		for end in (left - 3.4, right + 3.4):
			m.put("fixed", block([ts, tw - 0.6, end], [1.6, 2.6, 0.4]), "bezel")
		for name, z in (("left", left), ("right", right)):
			own, brake = f"pedal_{side}{name}", f"pedal_{side}{name}_brake"
			m.joint(own, [s, w, z], "slide", -AFT, [[-1, q["travel"][0]], [0, 0], [1, q["travel"][1]]], flown=True, rest=0, drive=f"cockpit.pedal_{name}")
			f = Face([s, w, z], RIGHT, [-np.sin(a), np.cos(a), 0])
			m.put(own, tube([ts, tw, z], f.at(0, 0.4, -0.35), 0.32, 0.28, 12), "steel")
			m.solid(own, f, rounded(rectangle(wide, whole - tall - 0.25), 0.15, 3) + [0, (whole - tall) / 2 - 0.35], -0.3, 0.12, "bezel", 0.05)
			for k in range(5):
				m.solid(own, f, rectangle(wide - 0.4, 0.1) + [0, 0.05 + 0.33 * k], 0.11, 0.19, "rubber", 0.02)
			hinge = f.at(0, whole - tall)
			m.joint(brake, hinge, "rotate", f.across, [[0, 0.0], [1, float(np.radians(q["brake"][1]))]], parent=own, flown=True, rest=0, drive=f"cockpit.pedal_{name}_brake")
			low, high = whole - tall + 0.05, whole
			plate_ = rounded([(-wide / 2, low), (wide / 2, low), (wide / 2 * 0.96, low + 3.2), (wide / 2 * 0.72, high), (-wide / 2 * 0.72, high), (-wide / 2 * 0.96, low + 3.2)], 0.45, 4)
			m.solid(brake, f, plate_, -0.25, 0.12, "bezel", 0.06)
			ring = np.array([0, high - 1.65])
			for radius, h in ((1.15, 0.17), (0.72, 0.17)):
				m.frame(brake, f, circle(radius, 28) + ring, circle(radius - 0.14, 28) + ring, 0.1, h, "steel", None, 0.02)
			m.turned(brake, f, *ring, [(0.34, 0.1), (0.34, 0.17), (0.28, 0.19)], "steel", 20)
			for k, v in enumerate((low + 0.45, low + 1.05, low + 1.65)):
				for u in ((-1.25, 1.25) if k == 1 else (-1.0, 1.0)):
					m.solid(brake, f, rounded(rectangle(1.1, 0.3), 0.08, 3) + [u, v], 0.1, 0.2, "rubber", 0.03)
	low = F["lower"]
	z, w, s = low["parking_brake"]
	f = Face([s + 1.2, w + 0.6, z], RIGHT, [-0.35, 0.94, 0])
	m.solid("fixed", f, rounded(rectangle(1.5, 1.0), 0.25, 4), -1.0, 0.0, "bezel", 0.08)
	m.joint("parking_brake", f.middle, "slide", f.normal, [[0, 0], [1, 1.8]], grip=(f.at(0, 0, 1.0), 0.9), positions=2, rest=0)
	m.put("parking_brake", tube(f.at(0, 0, -1.5), f.at(0, 0, 0.75), 0.16, 0.16, 12), "steel")
	m.put("parking_brake", hose([f.at(u, 0.12 * np.cos(u * 1.5) - 0.12, 0.85) for u in np.linspace(-1.15, 1.15, 9)], 0.24, 12), "black")
	p = Face([123.75, 104.55, z + 1.1], RIGHT, [np.sin(0.36), np.cos(0.36), 0])
	m.solid("fixed", p, rounded(rectangle(1.9, 0.42), 0.2, 4), -0.02, 0.03, "grey", 0.01)
	m.text("PARKING BRAKE", p, 0, 0, 0.15, out=0.036)
	b = Face([123.85, 105.0, -6.5], RIGHT, [np.sin(0.3), np.cos(0.3), 0])
	m.turned("fixed", b, 0, 0, [(0.42, -0.05), (0.42, 0.08), (0.34, 0.12)], "bezel", 24)
	push(m, b, "brake_reset", None, 0, 0, 0.3, 0.16, "green")
	m.text("BRAKE RESET", b, 0, -0.62, 0.11, out=0.05)
	# the fire extinguisher in its niche on the right, and its placard on the roll above
	z, w, s = low["extinguisher"]
	c = np.array([s - 0.2, w - 1.2, z])
	m.put("fixed", round_(c, RIGHT, [(0.8, 0.5), (1.2, 1.15), (1.7, 1.5), (9.2, 1.5), (9.8, 1.2), (10.0, 0.6)], 24), "red")
	m.put("fixed", round_(c, RIGHT, [(-0.6, 0.42), (0.6, 0.42), (0.9, 0.6), (1.0, 0.6)], 16), "steel")
	m.put("fixed", block(c + [0.35, 0.35, -0.7], [0.5, 0.5, 1.7]), "black")
	for k, tilt in enumerate((0.35, -0.25)):
		m.put("fixed", hose([c + [0.3 + tilt * t * 0.8, 0.55 + tilt * t, -0.4 - 1.9 * t] for t in np.linspace(0, 1, 5)], 0.2, 8), "silver" if k == 0 else "black")
	m.put("fixed", round_(c + RIGHT * 2.0, RIGHT, [(0, 1.56), (0.8, 1.56)], 24), "belt")
	n = 32   # the niche it lies in, open toward the middle
	t = np.arange(n) * 2 * np.pi / n
	shroud = lambda x, r, k=1.0: c + RIGHT * x + np.outer(np.cos(t), AFT) * r + np.outer(np.sin(t), UP) * r * k
	loft(m, "fixed", [shroud(9.5, 1.75), shroud(3.6, 1.8), shroud(3.3, 1.9), shroud(3.3, 2.2), shroud(3.6, 2.35), shroud(9.5, 2.5), shroud(11.5, 1.6)], "trim", (False, False))
	p = Face([124.0, 105.45, 7.6], RIGHT, [np.sin(0.2), np.cos(0.2), 0])
	m.solid("fixed", p, rectangle(2.7, 0.42, 0.05), -0.02, 0.02, "placard", 0.005)
	m.text("FIRE EXTINGUISHER", p, 0, 0, 0.15, out=0.026)
	for sign in (-1, 1):   # the footwell's own air outlets
		v = Face([120.4, 101.2, sign * 10.6 + (0 if sign < 0 else 6)], RIGHT, [-0.5, 0.86, 0])
		m.turned("fixed", v, 0, 0, [(0.95, -0.3), (0.95, 0.1), (0.8, 0.2), (0.62, 0.12), (0.6, -0.2), (0, -0.2)], "black", 24)
	t = pointed([123.4, 98.6, -F["body"]["half"]], -RIGHT)
	knob(m, t, "static_source", 0, 0, 0.36, 0.5, points=(0, 90), rest=0, finish="grey", foot=0.08)
	m.text("ALT STATIC", t, 0, 0.7, 0.13)


# --- trim -----------------------------------------------------------------------------------------
def lined(s, a, by):
	"""A place inside the skin by a distance, at an angle round the body from its foot."""
	return A.place(s, min(a, 2 * np.pi - a)) * [1, 1, 1 if a <= np.pi else -1] - A.way(s, min(a, 2 * np.pi - a)) * [1, 1, 1 if a <= np.pi else -1] * by


def trim(m):
	"""The headliner, pillars, sidewalls and doors' insides over the skin's lining, cut round the windows, each edge closed by its seal."""
	m.region = "trim"
	stations = np.unique(np.concatenate([np.arange(104, 118, 2.0), np.arange(118, 142, 1.0), np.arange(142, 206.1, 2.0)]))
	angles = np.unique(np.concatenate([np.linspace(0.62, 1.7, 16), np.linspace(1.7, np.pi, 46)]))
	place = {}
	shape = lambda s, a, by: place.setdefault((s, a, by), lined(s, a, by))
	spread = np.array([[[s, a * E.GIRTH] for a in angles] for s in stations])
	p = np.array([[shape(s, a, WALL) for a in angles] for s in stations])
	n, k = p.shape[:2]
	i, j = np.meshgrid(np.arange(n - 1), np.arange(k - 1), indexing="ij")
	a, b, c, d = i * k + j, (i + 1) * k + j, (i + 1) * k + j + 1, i * k + j + 1
	faces = np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])
	flat = spread.reshape(-1, 2)
	points = np.hstack([p.reshape(-1, 3), flat])
	edge = 0.95
	for name in ("windscreen", "window door", "window rear"):
		_, (points, faces) = E.cut(points, faces, E.within(points[:, 3], points[:, 4], E.outline(name)) + edge)
	above, below = E.cut(points, faces, points[:, 4] - np.interp(points[:, 3], [104, 128, 132, 165, 206], [90, 90, 64.0, 63.2, 62.5]))   # the headliner over the windows, dark trim under and between
	for (q, f), finish in ((above, "headliner"), (below, "trim")):
		t = q[f][:, :, :3]
		keep = (t[:, :, 0].mean(1) > 117.4) | (t[:, :, 1].mean(1) < 109)   # nothing on the hood's side of the windscreen
		t = t[keep]
		out = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		inward = ([0, A.AXIS, 0] - t.mean(1)) * [0, 1, 1]
		t = np.where(((out * inward).sum(1) < 0)[:, None, None], t[:, ::-1], t)
		m.put("fixed", real(t), finish)
		m.put("fixed", real((t * [1, 1, -1])[:, ::-1]), finish)
	for name, grow, radius, finish in (("window door", edge, 0.3, "speckle"), ("window rear", edge, 0.3, "speckle"), ("windscreen", edge, 0.32, "trim"), ("door", 0.0, 0.34, "speckle")):
		line = E.outline(name)
		if name == "windscreen":
			line = line[line[:, 1] <= np.pi * E.GIRTH + 0.01]
		step = np.gradient(line, axis=0) if name == "windscreen" else (np.roll(line, -1, 0) - np.roll(line, 1, 0))
		step /= np.maximum(np.linalg.norm(step, axis=1, keepdims=True), 1e-9)
		out = np.stack([step[:, 1], -step[:, 0]], 1)
		out *= np.sign(((line - line.mean(0)) * out).sum())
		ring = line + out * grow
		length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
		count = max(24, int(length[-1] / 1.1))
		ring = np.stack([np.interp(np.linspace(0, length[-1], count), length, ring[:, x]) for x in (0, 1)], 1)
		path = np.array([lined(s, a / E.GIRTH, WALL - 0.02) for s, a in ring])
		if name == "windscreen":
			path = path[(path[:, 0] > 117.4)]
		else:
			path = np.vstack([path, path[:1]])
		for sign in (1, -1):
			m.put("fixed", hose(path * [1, 1, sign], radius, 8), finish)
	doors(m)
	floor(m)
	overhead(m)


def doors(m):
	"""What stands on each door's inside: armrest, handle and pocket; and the footwell's side pockets ahead of the seats."""
	for side, sign in (("left", -1), ("right", 1)):
		wall = lambda s, w, by: np.array([s, w, sign * (room(s, w) - by)])
		rows, section = [], fine([(-1, 0.0), (-0.95, 0.4), (-0.75, 0.78), (-0.4, 0.96), (0.1, 1.0), (0.55, 0.96), (0.85, 0.78), (0.98, 0.4), (1, 0.0)], 4)
		for s in np.concatenate([np.linspace(137.5, 140.7, 9), np.linspace(143, 154, 4), np.linspace(156.8, 160, 9)]):
			t = np.clip(min((s - 137.4) / 3.2, (160.1 - s) / 3.2), 0, 1)
			k = np.sqrt(1 - (1 - t) ** 2)
			deep, half = 0.1 + 2.5 * k, 0.35 + 1.25 * k
			rows.append([wall(s, 105.8 + h * half, d * deep) for h, d in section])
		loft(m, "fixed", rows, "leather")
		f = Face(wall(134.6, 105.8, 0.1), [sign, 0, 0], UP)   # its latch, ahead of the armrest
		f = f if f.normal[2] * sign < 0 else Face(f.middle, -f.across, UP)
		m.frame("fixed", f, rounded(rectangle(5.2, 1.9), 0.6, 5), rounded(rectangle(4.6, 1.4), 0.5, 5), -0.05, 0.12, "bezel", -0.6, 0.05, "dark")
		m.flat("fixed", f, rounded(rectangle(4.6, 1.4), 0.5, 5), -0.55, "dark")
		name = f"door_{side}_handle_inside"
		m.joint(name, f.at(1.9 * f.across[0], 0, 0.0), "rotate", f.up, [[0, 0.0], [1, float(-0.7 * np.sign(f.across[0]))]], grip=(f.at(-0.9 * f.across[0], 0, 0.2), 0.7), positions=2, rest=0)
		m.solid(name, f, rounded(rectangle(3.9, 0.75), 0.3, 5), -0.12, 0.12, "steel", 0.06)
		pocket = np.array([(126.5, 87.0), (138.0, 85.6), (139.4, 93.0), (133.0, 98.6), (127.4, 95.0)])
		q = rounded(pocket, 1.0, 5)
		deep = 1.9
		inner = q + (q.mean(0) - q) * 0.1
		out = [np.array([wall(s, w, d) for s, w in o]) for o, d in ((q, 0.0), (q, deep - 0.25), (q + (q.mean(0) - q) * 0.03, deep), (inner, deep), (inner, 0.35))]
		loft(m, "fixed", out, ["trim", "trim", "bezel", "dark"], (False, False))
		c = out[-1]
		t = np.stack([np.broadcast_to(c.mean(0), c.shape), c, np.roll(c, -1, 0)], 1)
		m.put("fixed", t if (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2].sum() * sign) < 0 else t[:, ::-1], "dark")
	k = Face([133.4, 91.0, -room(133.4, 90.3) + 0.62], -AFT, UP)   # on a plate on the pocket's back, low enough to be seen over its lip
	m.solid("fixed", k, rectangle(0.8, 1.6, 0.1) + [0, -0.72], -0.5, 0.0, "bezel", 0.02)
	rocker(m, k, "cabin_light", 0, -1.0, 0.4, 0.8, points=(-1, 0, 1), rest=1, tilt=11)
	m.text("CABIN", k, 0, -0.4, 0.1)


def floor(m):
	"""Carpet over the floor, up the firewall and over the spar's box, and the shelf behind the rear seats."""
	low = E.FACTS["cabin"]
	w = low["floor"] + 0.12
	at = np.arange(108, 188.1, 4.0)
	sheet(m, "fixed", [[[s, w, z * room(s, w + 1.5, 1.6)] for z in np.linspace(-1, 1, 9)] for s in at], "carpet", UP)
	wall = [(104.6, 104.0), (104.8, 96.0), (105.4, 89.0), (108.0, w)]
	sheet(m, "fixed", [[[s, h, z * room(s, max(h, w + 1.5), 1.6)] for z in np.linspace(-1, 1, 9)] for s, h in wall], ["dark", "carpet", "carpet"], AFT)
	(a, b), (_, top), half = low["spar"]["at"], low["spar"]["high"], low["spar"]["half"]
	sheet(m, "fixed", [[[s, h, z] for z in np.linspace(-half, half, 5)] for s, h in ((a - 0.8, w), (a - 0.3, top + 0.1), (b + 0.3, top + 0.1), (b + 0.8, w))], "carpet", UP)
	c, d, shelf = low["baggage"]
	sheet(m, "fixed", [[[s, h, z * room(s, h + 1, 1.6)] for z in np.linspace(-1, 1, 9)] for s, h in ((188.0, w), *((s, shelf + 0.1) for s in (189.0, 194.0, *np.arange(200, 228.1, 4))))], "carpet", UP)   # in with the tail as it narrows
	for sign in (-1, 1):   # a kick plate each side ahead of the door
		m.put("fixed", hose([[s, w + 0.5, sign * room(s, w + 1.5, 1.7)] for s in np.arange(110, 186, 6.0)], 0.35, 6), "black")


def overhead(m):
	"""The module along the headliner's middle: lights, placard, the parachute's handle under its cover, Safe Return; and the compass."""
	m.region = "overhead"
	q, o = F["roof"], F["overhead"]
	s0, s1 = q["from"], q["to"]
	crown = lambda s: float(A.place(round(float(s), 2), np.pi)[1]) - WALL
	base = lambda s: crown(s) - q["deep"] * min(1.0, 0.25 + (s - s0) / 5, 0.25 + (s1 - s) / 4)
	rows = []
	for s in np.linspace(s0, s1, 18):
		half, h = np.interp(s, [s0, s1], q["half"]), base(s)
		wide = half + q["slope"]
		rows.append([[s, y, z] for z, y in rounded([(-wide, crown(s) + 0.4), (wide, crown(s) + 0.4), (half, h), (-half, h)], 0.45, 4)])
	loft(m, "fixed", rows, "bezel")

	def under(s, z=0.0):   # a face looking down, read from the seat by an eye turned up to it, whose top is then aft
		up = unit([1, base(s + 0.5) - base(s - 0.5), 0])
		across = RIGHT if Face([0, 0, 0], RIGHT, up).normal[1] < 0 else -RIGHT
		return Face([s, base(s), z], across, up)
	lights = [(q["task"][0], sign * q["task"][1], name) for sign, name in ((-1, "left"), (1, "right"))] + [(o["task_rear"][0][0] - 2.2, sign * 1.35, name) for sign, name in ((-1, "rear_left"), (1, "rear_right"))]
	for s, z, name in lights:
		f = under(s, z)
		m.turned("fixed", f, 0, 0, [(0.85, -0.2), (0.85, 0.08), (0.7, 0.14)], "black", 28)
		m.joint(f"task_{name}", f.middle, "rotate", f.normal, [[0, 0.0], [1, float(np.radians(270))]], grip=(f.at(0, 0, 0.35), 0.62), smooth=True, rest=0)
		m.turned(f"task_{name}", f, 0, 0, [(0.62, 0.1), (0.62, 0.5), (0.52, 0.58), (0.4, 0.5)], "black", 28)
		m.turned("fixed", f, 0, 0, [(0.42, 0.45), (0.3, 0.53), (0.0, 0.56)], "lens", 20)
		m.lamps[f"task_{name}_light"] = {"at": f.at(0, 0, 0.57), "normal": f.normal, "right": f.across, "up": f.up, "size": [0.8, 0.8], "colour": "white", "joint": None}
	a, b, wide = o["placard"]
	f = under((a + b) / 2)
	m.solid("fixed", f, rounded(rectangle(2 * F["roof"]["half"][0] - 0.5, b - a), 0.2, 4), -0.02, 0.05, "black", 0.02)
	for k, (row, h) in enumerate((("CIRRUS AIRFRAME", 0.17), ("PARACHUTE SYSTEM", 0.17), ("EMERGENCY USE ONLY", 0.13), ("SEAT BELTS MUST BE WORN AT ALL TIMES", 0.1), ("TO ACTIVATE", 0.13), ("PULL HANDLE DOWN STEADILY", 0.11), ("WITH BOTH HANDS", 0.11), ("MAXIMUM DEMONSTRATED", 0.1), ("DEPLOYMENT SPEED 140 KIAS", 0.1))):
		m.text(row, f, 0, 1.45 - 0.35 * k, h, out=0.056)
	a, b, wide = o["handle"]
	f = under((a + b) / 2)
	tall = b - a
	m.frame("fixed", f, rounded(rectangle(wide + 0.4, tall + 0.4), 0.4, 5), rounded(rectangle(wide - 0.1, tall - 0.1), 0.35, 5), -0.4, 0.1, "black", -1.3, 0.04, "dark")
	m.flat("fixed", f, rounded(rectangle(wide, tall), 0.35, 5), -1.25, "dark")
	hinge = f.at(0, tall / 2 - 0.1, 0.1)
	m.joint("parachute_cover_inside", hinge, "rotate", f.across, [[0, 0.0], [1, float(np.radians(100))]], grip=(f.at(0, -tall / 2 + 0.5, 0.15), 0.8), positions=2, rest=0)
	lid = rounded(rectangle(wide - 0.16, tall - 0.16), 0.32, 5)
	m.solid("parachute_cover_inside", f, lid, 0.0, 0.16, "placard", 0.05)
	m.flat("parachute_cover_inside", Face(f.middle, -f.across, f.up), lid, 0.0, "black")   # its back, which shows once it hangs
	m.solid("parachute_cover_inside", f, rounded(rectangle(1.6, 0.4), 0.15, 4) + [0, -tall / 2 + 0.3], 0.14, 0.3, "black", 0.05)
	m.text("CAPS", f, 0, 0.7, 0.55, "parachute_cover_inside", out=0.168)
	m.text("PULL COVER DOWN", f, 0, -0.5, 0.2, "parachute_cover_inside", out=0.168)
	m.joint("parachute_handle", f.at(0, 0, -0.6), "slide", -UP, [[0, 0], [1, 5.0]], grip=(f.at(0, 0, -0.4), 1.2), positions=2, rest=0)
	m.put("parachute_handle", hose([f.at(u, 0, -0.55) for u in np.linspace(-1.9, 1.9, 7)], 0.36, 14), "red")
	m.put("parachute_handle", tube(f.at(0, 0, -0.55), f.at(0, 1.2, -1.2), 0.22, 0.2, 12), "red")
	m.joint("parachute_pin", f.at(0, 1.0, -1.0), "slide", f.across, [[0, 1.1], [1, 0.0]], grip=(f.at(0.9, 1.0, -0.8), 0.4), positions=2, rest=1)
	m.put("parachute_pin", tube(f.at(-0.6, 1.0, -1.0), f.at(0.7, 1.0, -1.0), 0.06, 0.06, 8), "steel")
	loop = np.linspace(0, 2 * np.pi, 17)
	m.put("parachute_pin", hose([f.at(1.02 + 0.32 * np.cos(t + np.pi), 1.0, -1.0 + 0.32 * np.sin(t)) for t in loop], 0.045, 6), "steel")
	m.solid("parachute_pin", f.moved(0.9, 0.35, -0.72), rectangle(0.5, 1.0, 0.05), -0.02, 0.03, "red", 0.005)
	s, half = o["safe_return"]
	f = under(s)
	m.solid("fixed", f, rounded(rectangle(3.9, 3.2), 0.3, 5), -0.02, 0.06, "black", 0.02)
	m.frame("fixed", f, circle(1.0, 36), circle(0.72, 36), 0.05, 0.2, "bezel", None, 0.05)
	push(m, f, "safe_return", None, 0, 0, half, 0.2, "red", 0.12)
	m.text("SAFE RETURN", f, 0, 1.28, 0.19, out=0.066)
	m.text("EMERGENCY AUTOLAND", f, 0, -1.2, 0.13, out=0.066)
	for u, name in ((-1.5, "left"), (1.5, "right")):
		m.lamp(f"safe_return_{name}", f, u, 0, 0.3, 0.3, "white", proud=0.09, round=True)
	# the compass under the windscreen's top edge
	c = np.array([130.2, 128.35, 0.0])
	m.put("fixed", tube([132.2, crown(132.2) - 0.1, 0], c + [0.1, 0.9, 0], 0.22, 0.22, 10), "black")
	g = Face(c, RIGHT, UP)
	m.put("fixed", round_(c, AFT, [(-1.15, 0.3), (-1.0, 0.75), (-0.5, 1.12), (0.0, 1.2), (0.55, 1.2)], 28), "black")
	m.frame("fixed", g, circle(1.2, 28), circle(1.0, 28), 0.5, 0.62, "black", 0.3, 0.05, floor=False)   # its window, open to the card
	lining = round_(c, AFT, [(-0.95, 0.3), (-0.85, 0.7), (-0.45, 1.05), (0.3, 1.1)], 28)[:, ::-1]
	m.put("fixed", lining[lining.mean(1)[:, 0] < c[0] + 0.29], "dark")
	m.joint("compass", c, "rotate", UP, [[0, 0.0], [360, float(-2 * np.pi)]], flown=True, rest=0)
	m.put("compass", round_(c - UP * 0.38, UP, [(0.0, 0.3), (0.0, 0.86), (0.62, 0.86), (0.7, 0.5)], 48), "black")
	for k, word in enumerate(("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33")):
		t = np.radians(30 * k)
		n = np.array([np.cos(t), 0, -np.sin(t)])
		card = pointed(c + n * 0.862 - UP * 0.05, n)
		m.text(word, card, 0, 0.12, 0.22, "compass", out=0.006)
		m.mark([[(0, -0.24), (0, -0.1)]], card, 0.2, "compass")
	m.mark([[(0, -0.62), (0, 0.62)]], g.moved(0, 0, 0.94), 0.14)


# --- seats ----------------------------------------------------------------------------------------
def unfolded(q, out, by):
	"""How far to move each point of a closed outline along its normal, held back wherever a tight bend would fold the moved outline over itself."""
	step = np.roll(q, -1, 0) - q
	for _ in range(200):
		moved = q + out * by[:, None]
		folds = ((np.roll(moved, -1, 0) - moved) * step).sum(1) < 0.15 * (step**2).sum(1)
		if not folds.any():
			return by
		near = folds | np.roll(folds, 1)
		by = np.where(near | np.roll(near, 1) | np.roll(near, -1), by * 0.93, by)
	raise ValueError("an outline folds over however little it is moved")


def cushioned(m, node, outline, line, half, finish, bolster=0.0, rim=1.1, columns=33, seams=()):   # 17 columns turned the rim in three flats, which showed from the seat
	"""A cushion: its side outline [FS, WL] carried across it, drawn in at its edges and swelled toward them; `half` one width or a function of a point."""
	q = fine(outline, 3, True)
	area = np.sum(q[:, 0] * np.roll(q[:, 1], -1) - q[:, 1] * np.roll(q[:, 0], -1))
	step = np.roll(q, -1, 0) - np.roll(q, 1, 0)
	out = np.stack([step[:, 1], -step[:, 0]], 1) * np.sign(area) / np.maximum(np.linalg.norm(step, axis=1), 1e-9)[:, None]
	wide = np.array([half(p) if callable(half) else half for p in q])
	thick = np.array([np.abs((q - p) @ n).max() for p, n in zip(q, out)])
	rows = []
	for t in np.sin(np.linspace(-np.pi / 2, np.pi / 2, columns)):
		edge = np.clip((1 - abs(t)) * wide / rim, 0, 1)
		inward = np.minimum(rim, thick * 0.3) * (1 - np.sqrt(1 - (1 - edge) ** 2))
		swell = bolster * np.exp(-(((abs(t) - 0.78) / 0.14) ** 2))
		p = q + out * unfolded(q, out, swell - inward)[:, None]
		rows.append(np.column_stack([p, line + t * wide]))
	loft(m, node, rows, finish, (False, False))
	for row, way in ((rows[0], -1), (rows[-1], 1)):   # each end cut into triangles by its own outline: a fan from the middle of a curved back folds over
		e = row[eared(row[:, :2])]
		n = np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0])[:, 2] * way
		m.put(node, real(np.where((n < 0)[:, None, None], e[:, ::-1], e)), finish)
	for t in seams:
		swell = bolster * np.exp(-(((abs(t) - 0.78) / 0.14) ** 2))
		p = q + out * (swell + 0.02)
		path = np.column_stack([p, line + t * wide])
		m.put(node, hose(np.vstack([path, path[:1]]), 0.045, 5), "seam")


def seats(m):
	m.region = "seat"
	g = E.FACTS["cabin"]["seats"]
	front, rear, q = g["front"], g["rear"], F["seat"]
	table = np.array(front["half"], float)
	slope = np.radians(q["slope"])
	for side, sign in (("left", -1), ("right", 1)):
		own, back = f"seat_{side}_travel", f"seat_{side}_recline"
		line = sign * front["line"]
		m.joint(own, [146, 92, line], "slide", [-np.cos(slope), np.sin(slope), 0], [[0, q["travel"][0]], [1, q["travel"][1]]], grip=([133, 95, line], 1.5), smooth=True, rest=round(-q["travel"][0] / (q["travel"][1] - q["travel"][0]), 4))
		pivot = [153.0, 95.5, line]
		m.joint(back, pivot, "rotate", RIGHT, [[0, float(np.radians(25))], [1, float(np.radians(-20))]], parent=own, grip=([152, 108, line], 1.5), smooth=True, rest=0.5556)
		half, corner = q["cushion"]
		nose = min(p[0] for p in front["cushion"])
		cushioned(m, own, front["cushion"], line, lambda p: half - corner * (1 - np.sqrt(1 - np.clip(1 - (p[0] - nose) / corner, 0, 1) ** 2)), "leather", 0.55, 1.4, seams=(-0.6, 0.6))
		cushioned(m, back, front["back"], line, lambda p: float(np.interp(p[1], table[:, 0], table[:, 1])), "leather", 0.5, 1.1, seams=(-0.6, 0.6))
		for z in (-6.5, 6.5):   # its rails
			m.put("fixed", block([145, 84.0, line + z], [30, 0.9, 1.1]), "steel")
			for s in (138, 151):
				m.put(own, block([s, 87.6, line + z], [2.0, 7.0, 0.7]), "black")
		harness(m, own, back, line)
	for name, line, half in rear["backs"]:
		cushioned(m, "fixed", rear["cushion"], line, half, "leather", 0.35, 1.3, seams=(-0.5, 0.5))
		cushioned(m, "fixed", rear["back"], line, half, "leather", 0.35, 1.1, seams=(-0.5, 0.5))


def harness(m, seat, back, line):
	"""Shoulder straps down the seat's back, each sewn to its lap strap beside the buckle, which lies on the cushion."""
	def strap(node, path, side, wide=1.75):
		p = fine(path, 5)
		along = np.gradient(p, axis=0)
		across = np.array([unit(np.asarray(side, float) - t / (t @ t) * (np.asarray(side, float) @ t)) for t in along])
		out = np.cross(across, along)
		out /= np.linalg.norm(out, axis=1, keepdims=True)
		loft(m, node, [[a + u * wide / 2 + n * 0.05, a - u * wide / 2 + n * 0.05, a - u * wide / 2 - n * 0.05, a + u * wide / 2 - n * 0.05] for a, u, n in zip(p, across, out)], "belt")
	for sign in (-1, 1):
		strap(back, [[158.0, 122.2, line + sign * 2.4], [156.6, 123.35, line + sign * 2.4], [155.0, 123.0, line + sign * 2.45], [153.7, 121.6, line + sign * 2.5], [153.3, 118.0, line + sign * 2.6], [152.4, 113.0, line + sign * 2.6], [151.9, 109.2, line + sign * 2.5], [150.6, 105.0, line + sign * 2.3], [149.1, 100.9, line + sign * 2.1], [148.1, 99.35, line + sign * 2.1], [147.3, 98.72, line + sign * 2.15], [146.5, 98.56, line + sign * 2.2]], RIGHT)
		strap(seat, [[150.5, 95.8, line + sign * 9.2], [148.6, 98.0, line + sign * 7.4], [147.4, 98.6, line + sign * 4.5], [147.0, 98.4, line + sign * 0.8]], AFT)
	f = Face([147.2, 98.75, line], RIGHT, -AFT)
	m.solid(seat, f, rounded(rectangle(2.2, 2.0), 0.5, 5), -0.25, 0.25, "steel", 0.12)
	m.solid(seat, f, rounded(rectangle(0.9, 0.8), 0.15, 4), 0.24, 0.32, "red", 0.04)


FONT = json.loads((Path(__file__).resolve().parents[2] / "web" / "src" / "assets" / "ms33558.json").read_text())["glyphs"]
EXTRA = {".": (0.2, [[(0.1, 0.02), (0.1, 0.06)]]), "%": (0.8, [[(0.1, 0.0), (0.7, 1.0)], [(0.05, 0.75), (0.15, 0.95), (0.3, 0.95), (0.35, 0.75), (0.25, 0.6), (0.1, 0.6), (0.05, 0.75)], [(0.45, 0.25), (0.5, 0.4), (0.65, 0.4), (0.75, 0.2), (0.65, 0.05), (0.5, 0.05), (0.45, 0.25)]])}


def words(m, text, f, u, v, height, node=None, out=0.006, gap=1.45, **how):
	"""Lettering, any character the game's font lacks drawn by hand with the rest of its line."""
	rows = text.split("\n")
	for k, row in enumerate(rows):
		up = v + ((len(rows) - 1) / 2 - k) * height * gap
		if not set(row) & set(EXTRA):
			m.text(row, f, u, up, height, node, out=out, **how)
			continue
		lines, x, end = [], 0.0, 0.0
		for c in row:
			wide, advance, strokes = (*(EXTRA[c][0] * n for n in (1, 1.2)), EXTRA[c][1]) if c in EXTRA else (FONT[c].get("width", 0), FONT[c]["advance"], FONT[c].get("strokes", []))
			lines += [np.array(line, float) + [x, -0.5] for line in strokes]
			end, x = x + wide, x + advance
		m.mark([(line - [end / 2, 0]) * height + [u, up] for line in lines], f, height, node, out)


def pointed(at, toward, up=UP):
	"""A face at a place looking along `toward`, its own up as near `up` as it can be, its across as the kit's faces have it."""
	n = unit(toward)
	u = unit(np.asarray(up, float) - n * (np.asarray(up, float) @ n))
	return Face(at, np.cross(n, u), u)


# --- the middle -----------------------------------------------------------------------------------
def controllers(m):
	"""The two touch controllers in their bright housing."""
	f, q = face("controller"), F["controller"]
	a, b, c, d = q["housing"]
	wide, tall, middle = b - a, d - c, np.array([(a + b) / 2, (c + d) / 2])
	outer = rounded(rectangle(wide, tall) + middle, 0.55, 6)
	back = lambda less: rounded(rectangle(wide - less, tall - less) + middle, 0.1, 6)   # set in past the corners' own radius, which would cross itself
	loft(m, "fixed", [f.ring(back(1.8), -2.7), f.ring(back(1.5), -2.2), f.ring(inset(outer, 0.12), -0.75), f.ring(outer, -0.55), f.ring(outer, -0.18), f.ring(inset(outer, 0.1), 0.0)], ["trim", "trim", "trim", "silver", "silver"], (True, False))
	inner = rounded(rectangle(wide - 0.75, tall - 0.8) + middle + [0, 0.1], 0.3, 6)
	m.frame("fixed", f, inset(outer, 0.1), inner, -0.01, 0.0, "silver", -0.1, 0)
	m.flat("fixed", f, inner, -0.1, "dark")
	for side, (left, right) in {"left": (-7.5, -0.14), "right": (-0.06, 7.3)}.items():
		s = q["screens"][side]
		o, v = s["opening"], s["active"]
		plate = rectangle(right - left, tall - 0.95, 0.22) + [(left + right) / 2, middle[1] + 0.1]
		opening = rectangle(o[1] - o[0], o[3] - o[2], 0.22) + [(o[0] + o[1]) / 2, (o[2] + o[3]) / 2]
		m.frame("fixed", f, plate, opening, -0.1, 0.05, "bezel", -0.06, 0.05)
		m.flat("fixed", f, rectangle(o[1] - o[0] + 0.02, o[3] - o[2] + 0.02, 0.22) + [(o[0] + o[1]) / 2, (o[2] + o[3]) / 2], -0.05, "screen")
		m.screens[f"controller_{side}"] = [f.at(x, y, -0.045) for x, y in ((v[0], v[3]), (v[1], v[3]), (v[1], v[2]), (v[0], v[2]))]
		m.text("GARMIN", f, (o[0] + o[1]) / 2 + 0.4, o[3] + 0.28, 0.13, out=0.056)
		p = f.moved(0, 0, 0.05)
		for u, w in ((left + 0.2, plate[:, 1].max() - 0.2), (right - 0.2, plate[:, 1].max() - 0.2), (left + 0.2, plate[:, 1].min() + 0.2), (right - 0.2, plate[:, 1].min() + 0.2)):
			m.screw("fixed", p, u, w, 0.085)
		own = {k["name"].removeprefix(f"controller_{side}_"): k for k in q["controls"] if f"controller_{side}_" in k["name"]}
		k = own["upper"]
		knob(m, p, f"controller_{side}_upper", *k["at"], k["radius"], 0.45, endless=True, flutes=20)
		knob(m, p, f"controller_{side}_inner", *k["at"], k["inner"], k["high"], endless=True, flutes=14, low=0.44)
		push(m, p, f"controller_{side}_push", f"controller_{side}_inner", *k["at"], k["inner"] * 0.75, k["high"])
		ringed(m, p, f"controller_{side}_inner", *k["at"], k["inner"], k["inner"] * 0.75, k["high"], -1)
		ringed(m, p, f"controller_{side}_upper", *k["at"], k["radius"], k["inner"], 0.45)
		k = own["lower"]
		knob(m, p, f"controller_{side}_lower", *k["at"], k["radius"], k["high"], endless=True, flutes=14)
		push(m, p, f"controller_{side}_lower_push", f"controller_{side}_lower", *k["at"], k["radius"] * 0.75, k["high"])
		for n in (1, 2, 3):
			key(m, p, f"controller_{side}_softkey_{n}", *own[f"softkey_{n}"]["at"], *own[f"softkey_{n}"]["size"], proud=0.12, mark="dash")


def autopilot(m):
	"""The autopilot's panel on its own box under the controllers."""
	f, q = face("autopilot"), F["autopilot"]
	a, b, c, d = q["panel"]
	middle = np.array([(a + b) / 2, (c + d) / 2])
	outer = rounded(rectangle(b - a + 0.5, d - c + 0.5) + middle, 0.25, 5)
	loft(m, "fixed", [f.ring(outer, -2.6), f.ring(outer, -0.12), f.ring(inset(outer, 0.1), -0.02)], "trim")
	m.solid("fixed", f, rectangle(b - a, d - c, 0.12) + middle, -0.03, 0.04, "bezel", 0.03)
	p = f.moved(0, 0, 0.04)
	for u in (-1.08, 0.44):
		m.mark([[(u, c + 0.12), (u, d - 0.12)]], p, 0.06)
	for u, v in ((a + 0.16, d - 0.16), (b - 0.16, d - 0.16), (a + 0.16, c + 0.16), (b - 0.16, c + 0.16)):
		m.screw("fixed", p, u, v, 0.07)
	m.turned("fixed", p, *q["sensor"], [(0.09, -0.02), (0.09, 0.02), (0.05, 0.05)], "yellow", 12)
	for k in q["controls"]:
		name, at = k["name"], k["at"]
		if k["kind"] == "knob":
			knob(m, p, name, *at, k["radius"], k["high"], endless=True, flutes=14, foot=0.05)
			push(m, p, f"{name}_push", name, *at, k["radius"] * 0.7, k["high"])
			m.text(k["lettering"].split(" / ")[0], p, at[0], at[1] + 0.52, 0.12)
			m.text("PUSH SYNC", p, at[0], at[1] - 0.5, 0.075)
		elif k["kind"] == "key":
			key(m, p, name, *at, *k["size"], k["lettering"], 0.13, proud=0.13)
			if name != "mode_level":   # the light over a key, a blunt arrow down to it: dark until its mode flies
				light, arrow = p.moved(at[0], at[1] + k["size"][1] / 2 + 0.11), np.array([(-0.075, 0.035), (-0.075, 0.01), (0, -0.045), (0.075, 0.01), (0.075, 0.035)])
				m.flat("fixed", light, inset(arrow, -0.008), 0.005, "dark")
				m.frame("fixed", light, np.array([(-0.1, 0.06), (-0.1, -0.058), (0, -0.058), (0.1, -0.058), (0.1, 0.06)]), arrow, 0.0, 0.016, "bezel")   # wide enough to hold its glow
				m.lamps[f"{name}_light"] = {"at": light.at(0, -0.005, 0.003), "normal": light.normal, "right": light.across, "up": light.up, "size": [0.16, 0.09], "colour": "white", "joint": None}
	k = held("pitch", "autopilot")
	wheel(m, p, "pitch", *k["at"], 0.56, k["size"][0], ribs=22)
	m.text("DN", p, k["at"][0], 0.55, 0.1)
	m.text("UP", p, k["at"][0], -0.98, 0.1)
	m.lamps["mode_level_light"] = {"at": p.at(*held("mode_level", "autopilot")["at"], 0.135), "normal": p.normal, "right": p.across, "up": p.up, "size": [0.44, 0.29], "colour": "blue", "joint": "mode_level"}


def pedestal(m):
	"""The console from the dash to its aft end: the open cubby, the upright switch panel's block, the levers' tray and the side trim."""
	q = F["body"]
	half, cubby = q["half"], q["cubby"]
	line = [np.array(p, float) for p in q["forward"]]
	low, high = cubby["high"]
	whole = []
	for a, b in zip(line, line[1:]):
		whole.append(a)
		for w in (high, low):
			if b[1] < w - 1e-9 < a[1] - 1e-9 and a[0] > 120:
				whole.append(a + (b - a) * (a[1] - w) / (a[1] - b[1]))
	whole.append(line[-1])
	o = cubby["half"]
	for a, b in zip(whole[1:], whole[2:]):
		opening = b[1] >= low - 1e-6 and a[1] <= high + 1e-6 and a[0] > 120
		spans = [(-half, -o), (o, half)] if opening else [(-half, half)]
		for c, d in spans:
			sheet(m, "fixed", [[[*a, z] for z in np.linspace(c, d, 3)], [[*b, z] for z in np.linspace(c, d, 3)]], "trim", AFT if a[1] > b[1] else UP)
	outline = np.array(line)
	side = Face([0, 0, 0], AFT, UP)   # a view from port: aft to its right
	for z, name in ((-half, "trim"), (half, "trim")):
		t = np.column_stack([outline, np.full(len(outline), z)])[eared(outline)]
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2]
		m.put("fixed", np.where((n * z < 0)[:, None, None], t[:, ::-1], t), name)
		sheet(m, "fixed", [[[103.0, 82.5, z], [103.0, 104.0, z]], [[118.0, 82.5, z], [118.0, 104.0, z]]], "trim", RIGHT * z)
	s = np.interp((low, high), [p[1] for p in whole[::-1] if 100 < p[1] < 106 and p[0] > 120], [p[0] for p in whole[::-1] if 100 < p[1] < 106 and p[0] > 120])
	mouth = Face([s.mean(), (low + high) / 2, 0], RIGHT, [s[1] - s[0], high - low, 0])
	hole = rounded(rectangle(2 * o, np.hypot(s[1] - s[0], high - low)), 0.3, 4)
	m.band("fixed", [mouth.ring(hole, 0.0), mouth.ring(hole, -cubby["deep"])], "dark", mouth.middle, True)
	m.flat("fixed", mouth, hole, -cubby["deep"], "dark")
	m.frame("fixed", mouth, rectangle(2 * o + 0.02, np.hypot(s[1] - s[0], high - low) + 0.02, 0.01), rectangle(2 * o - 0.08, high - low - 0.06, 0.3), -0.02, 0.04, "trim", -0.1, 0.02)
	t = mouth.moved(0.1, (high - low) / 2 - 0.77, -0.55)   # its height and its sockets' spacing as the night picture's camera has them at this depth
	m.solid("fixed", t, rectangle(4.6, 0.56, 0.08) + [0.35, 0], -0.1, 0.04, "black", 0.02)
	for u, word, at in ((-1.35, "60W", -0.82), (2.08, "15W", 1.42)):
		m.frame("fixed", t.moved(u, 0, 0.04), rounded(rectangle(0.5, 0.28), 0.13, 4), rounded(rectangle(0.36, 0.14), 0.065, 4), -0.02, 0.02, "steel", -0.15, 0.005)
		m.flat("fixed", t.moved(u, 0, 0.04), rounded(rectangle(0.35, 0.15), 0.07, 4), -0.1, "dark")
		m.text(word, t, at, 0, 0.15, out=0.046)
		m.lamps[f"socket_{'left' if u < 0 else 'right'}"] = {"at": t.at(u, 0, 0.062), "normal": t.normal, "right": t.across, "up": t.up, "size": [0.5, 0.3], "colour": "white", "joint": None}
	# the upright panel's own block
	f, c = face("console"), F["console"]
	a, b, _, top = c["frame"]
	loose = -1.9
	outer = rounded([(a, loose), (b, loose), (b, top), (a, top)], 0.5, 6)
	loft(m, "fixed", [f.ring(inset(outer, 0.25), -2.2), f.ring(inset(outer, 0.05), -0.5), f.ring(outer, -0.36), f.ring(outer, -0.1), f.ring(inset(outer, 0.1), 0.02)], ["trim", "trim", "silver", "silver"], (True, False))
	p0, p1, _, high = c["panel"]
	inner = rounded([(p0, loose + 0.35), (p1, loose + 0.35), (p1, high), (p0, high)], 0.3, 6)
	m.frame("fixed", f, inset(outer, 0.1), inner, 0.0, 0.02, "silver", -0.08, 0)
	m.flat("fixed", f, inner, -0.05, "bezel")
	top_ = f.moved(0, 0, -0.05)
	for u, v in ((p0 + 0.22, high - 0.22), (p1 - 0.22, high - 0.22), (p0 + 0.22, -1.1), (p1 - 0.22, -1.1)):
		m.screw("fixed", top_, u, v, 0.09)
	console(m, top_)
	tray(m)
	breakers(m)


def console(m, f):
	"""The upright panel's controls: air, fuel pump, flaps."""
	c = F["console"]
	m.solid("fixed", f, rounded([(-2.5, 1.1), (2.35, 1.1), (2.65, 1.45), (2.65, 2.25), (2.35, 2.5), (1.2, 2.5), (0.95, 2.16), (-1.1, 2.16), (-1.35, 2.5), (-2.5, 2.5), (-2.8, 2.25), (-2.8, 1.45)], 0.12, 3), -0.02, 0.05, "black", 0.03)
	p = f.moved(0, 0, 0.05)
	for name, mark in (("airflow", "turn"), ("temperature", "cold")):
		k = held(name, "console")
		q = knob(m, p, name, *k["at"], k["radius"], k["high"], sweep=270, flutes=34, foot=0.05)
		push(m, p, k["push"], name, *k["at"], k["radius"] * 0.74, k["high"], "key")
		h = k["high"] + 0.026
		if mark == "turn":
			m.mark([[(-0.16, 0.16), (0.12, 0.16), (0.2, 0.08), (0.2, -0.02), (0.12, -0.1), (-0.12, -0.1)], [(-0.03, -0.01), (-0.14, -0.1), (-0.03, -0.19)]], q, 0.26, k["push"], h)
		else:
			m.mark([[(0.24 * np.cos(t), 0.24 * np.sin(t)), (-0.24 * np.cos(t), -0.24 * np.sin(t))] for t in np.radians((30, 90, 150))] + [[(0.15 * np.cos(t) + 0.08 * np.cos(t + e), 0.15 * np.sin(t) + 0.08 * np.sin(t + e)), (0.15 * np.cos(t), 0.15 * np.sin(t))] for t in np.radians(range(30, 390, 60)) for e in (0.9, -0.9)], q, 0.2, k["push"], h)
		m.lamps[f"{k['push']}_light"] = {"at": q.at(0, 0.32, h), "normal": q.normal, "right": q.across, "up": q.up, "size": [0.16, 0.05], "colour": "amber", "joint": k["push"]}
		m.mark([[(0, k["radius"] * 0.8), (0, k["radius"] * 0.98)]], q, 0.24, name, k["high"] - 0.02)
	k = held("airflow", "console")
	for n in range(8):   # its bars grow with the flow
		t = np.radians(-10 + 17 * n)
		m.mark([[(k["at"][0] + (0.76 + r) * np.sin(t), k["at"][1] + (0.76 + r) * np.cos(t)) for r in (0, 0.03 + 0.012 * n)]], p, 0.3)
	k = held("temperature", "console")
	for finish, start, end in (("red", 15, 130), ("blue", -130, -15)):
		t = np.radians(np.linspace(start, end, 12))
		r = np.concatenate([np.stack([0.78 * np.sin(t), 0.78 * np.cos(t)], 1), np.stack([0.7 * np.sin(t), 0.7 * np.cos(t)], 1)[::-1]])
		m.flat("fixed", p, r + k["at"], 0.012, finish)
	person = [[(-0.02, 0.1), (0.0, -0.06), (0.12, -0.08), (0.17, -0.17)], [(0.015, 0.155), (0.02, 0.15)]]
	glass = [[(-0.17, 0.0), (-0.13, 0.14), (0.13, 0.14), (0.17, 0.0), (-0.17, 0.0)]] + [[(x, -0.1), (x + 0.03, -0.03), (x, 0.03), (x + 0.02, 0.09)] for x in (-0.1, 0.0, 0.1)]
	arrow = lambda x, y, s=0.12: [[(x - s, y), (x, y)], [(x - 0.05, y + 0.04), (x, y), (x - 0.05, y - 0.04)]]
	icons = {"vent_panel": person + arrow(-0.06, 0.09), "vent_foot": person + arrow(-0.06, 0.09) + arrow(0.1, -0.15), "vent_windshield_foot": [np.array(line) * 0.7 + [-0.08, 0.04] for line in glass] + [np.array(line) * 0.75 + [0.12, -0.04] for line in person], "vent_windshield": glass}
	for name, icon in icons.items():
		k = held(name, "console")
		q = key(m, p, name, *k["at"], *k["size"], proud=0.1)
		m.mark(icon, q, 0.14, name, 0.106)
		m.lamps[f"{name}_light"] = {"at": p.at(k["at"][0], k["at"][1] + 0.33, 0.012), "normal": p.normal, "right": p.across, "up": p.up, "size": [0.16, 0.05], "colour": "amber", "joint": None}
		m.flat("fixed", p, rectangle(0.18, 0.06) + [k["at"][0], k["at"][1] + 0.33], 0.008, "lens")
	k = held("pump", "console")
	m.mark([[(k["at"][0] + x * 0.52, k["at"][1] + y * 0.86) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))]], f, 0.06)
	rocker(m, f, "pump", *k["at"], k["size"][0] * 0.62, k["size"][1] * 0.86, points=(-1, 0, 1), rest=1, tilt=13, proud=0.24, springs=[0, 1])
	for name, low, tall in (("sr22", "PRIME", 1), ("sr22t", "HIGH\nBOOST\nPRIME", 3)):
		m.joint(f"variant_{name}", f.middle, "show", AFT, [[0, 0], [1, 1]], drive=f"variant.{name}", rest=int(name == "sr22t"))
		m.text(low, f, k["at"][0] - 0.92, k["at"][1] - (0.66 if tall == 1 else 0.6), 0.115, f"variant_{name}")
	m.text("BOOST", f, k["at"][0] - 0.92, k["at"][1] + 0.72, 0.115)
	m.text("FUEL\nPUMP", f, k["at"][0] - 0.92, k["at"][1] + 0.1, 0.115)
	k = held("flap", "console")
	at, r = k["at"], k["radius"]
	# an aerofoil on edge, its nose round and its thin end pointing where the flaps are asked to go
	q = f.moved(*at)
	m.turned("fixed", q, 0, 0, [(0.5, -0.02), (0.5, 0.03), (0.45, 0.05)], "black", 28)
	m.joint("flap", q.middle, "rotate", q.normal, [[i, float(np.radians(-a))] for i, a in enumerate(k["angles"])], grip=(q.at(0.2, 0, 0.5), 0.7), positions=3, rest=0)
	x = np.linspace(0, 1, 13) ** 1.6
	thick = 0.62 * (1.4845 * np.sqrt(x) - 0.63 * x - 1.758 * x**2 + 1.4215 * x**3 - 0.518 * x**4)
	camber = 0.14 * np.sin(np.pi * x)
	foil = np.concatenate([np.stack([x * 1.62 - 0.62, camber + thick * 0.62], 1), np.stack([x * 1.62 - 0.62, camber - thick * 0.62], 1)[::-1][:-1]])
	m.solid("flap", q, foil, 0.04, 0.72, "key", 0.09)
	for word, a, near in zip(("UP", "50%", "100%"), k["angles"], (1.62, 1.66, 1.45)):
		w = np.array([np.cos(np.radians(a)), np.sin(np.radians(a))])
		m.mark([[tuple(at + w * 1.12), tuple(at + w * 1.24)]], f, 0.12)
		words(m, word, f, *(at + w * near), 0.13)
	m.text("FLAPS", f, at[0], at[1] + 0.8, 0.14)


def tray(m):
	"""The levers' top between its bright rails, the levers, the fuel selector under its cover, the jacks and the armrest."""
	q, lever = F["body"], F["lever"]
	half, line = q["aft_half"], np.array(q["aft"], float)
	flank = Face([0, 0, 0], AFT, UP)
	for z in (-half, half):
		t = np.column_stack([line, np.full(len(line), z)])[eared(line)]
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2]
		m.put("fixed", np.where((n * z < 0)[:, None, None], t[:, ::-1], t), "trim")
	(s0, w0), (s1, w1) = lever["rail"]["line"]
	r = lever["rail"]["half"]
	end = lever["selector"]["cover"][3] + 0.3   # the levers' tray lies sunk between its rails, to just aft of the fuel selector
	stops = [line[1], *[p for p in line[2:] if p[0] < end - 1e-6]]
	stops.append(np.array([end, np.interp(end, line[1:-2, 0], line[1:-2, 1])]))
	for a, b in zip(stops, stops[1:]):
		for c, d in ((-half, -r), (r, half)):
			sheet(m, "fixed", [[[*a, z] for z in (c, d)], [[*b, z] for z in (c, d)]], "trim", UP)
	for a, b in zip([stops[-1], *line[4:]], line[4:]):
		sheet(m, "fixed", [[[*a, z] for z in np.linspace(-half, half, 3)], [[*b, z] for z in np.linspace(-half, half, 3)]], "trim", AFT if b[1] < a[1] - 1 else UP)
	slope = np.degrees(np.arctan2(w1 - w0, s1 - s0))
	a = np.radians(slope)
	top = Face([s0, w0, 0], RIGHT, [-np.cos(a), -np.sin(a), 0])   # up it is forward
	at = lambda z, s: (z, -(s - s0) / np.cos(a))
	long = (s1 - s0) / np.cos(a) + 1.6
	for sign in (-1, 1):   # the rails, with the tray's inner walls
		loft(m, "fixed", [[top.at(sign * r + x, y, h) for x, h in ((-0.3 * sign, -0.55), (-0.26 * sign, 0.04), (-0.18 * sign, 0.12), (0.18 * sign, 0.12), (0.3 * sign, 0.0), (0.34 * sign, -0.55))] for y in (0.9, -long)], "silver")
	p = top.moved(0, 0, -0.35)
	deck = (end - p.middle[0]) / np.cos(a)   # to the step up at its aft end
	m.flat("fixed", p, rectangle(2 * r, deck + 1.1) + [0, 0.55 - deck / 2], 0, "bezel")
	foot = p.at(0, -deck)[:2]
	sheet(m, "fixed", [[[*foot, z] for z in (-r, r)], [[*stops[-1], z] for z in (-r, r)]], "trim", -AFT)
	for sign in (-1, 1):
		sheet(m, "fixed", [[[*p.at(0, -(long - 0.6))[:2], sign * r], [*foot, sign * r]], [[s, w, sign * r] for s, w in ((p.at(0, -(long - 0.6))[0], np.interp(p.at(0, -(long - 0.6))[0], line[1:-2, 0], line[1:-2, 1])), stops[-1])]], "trim", RIGHT * -sign)
	for name in ("power", "mixture"):
		z, near, far = lever["slot"][name]
		middle, tall = (at(z, near)[1] + at(z, far)[1]) / 2, abs(at(z, far)[1] - at(z, near)[1])
		m.frame("fixed", p, rounded(rectangle(0.52, tall + 0.4), 0.2, 4) + [z, middle], rounded(rectangle(0.3, tall + 0.2), 0.14, 4) + [z, middle], -0.02, 0.03, "black", -0.8, 0.01, "dark")
		m.flat("fixed", p, rounded(rectangle(0.31, tall + 0.21), 0.14, 4) + [z, middle], -0.6, "dark")
	for word, z, near, far in (("POWER", 0.12, 133.6, 136.1), ("MIXTURE", 2.0, 133.4, 136.1)):
		for k, c in enumerate(word):
			m.text(c, p, *at(z, near + (far - near) * k / (len(word) - 1)), 0.13)
	for word, z, s in (("MAX", 0.7, 132.75), ("IDLE", 0.12, 136.72), ("RICH", 1.62, 132.7), ("CUTOFF", 2.07, 136.72)):
		m.text(word, p, *at(z, s), 0.12)
	levers(m)
	selector(m, p, at)
	jacks(m)


def levers(m):
	c = {k["name"]: k for k in F["lever"]["controls"]}
	k = c["power"]
	pivot, head = np.array([*k["pivot"], k["line"]]), np.array([*k["head"], k["line"]])
	swing = lambda one: -np.degrees(np.arctan2(one["pivot"][0] - one["head"][0], one["head"][1] - one["pivot"][1]))
	for one in (k, c["mixture"]):   # full forward is 1; at rest as drawn
		now, (forward, aft) = swing(one), one["swing"]
		one["keys"] = [[0, float(np.radians(now - aft))], [1, float(np.radians(now - forward))]]
		one["rest"] = round((aft - now) / (aft - forward), 4)
	red = c["mixture"]["keys"]   # drawn at full rich, so its travel ends there
	red[0][1], red[1][1] = red[0][1] - red[1][1], 0.0
	m.joint("power", pivot, "rotate", RIGHT, k["keys"], smooth=True, flown=True, rest=k["rest"])
	up = unit(head - pivot)
	g = Face(head, RIGHT, up)   # out of it is aft
	loft(m, "power", [[g.at(x * w, y, z * t) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for y, w, t in ((-7.0, 0.13, 0.32), (-2.2, 0.13, 0.34), (-1.2, 0.15, 0.42), (-0.4, 0.17, 0.5))], "steel")
	near, wide = k["half"]
	profile = rounded([(1.08, 0.12), (1.0, 0.55), (0.55, 0.62), (-0.95, 0.3), (-1.08, 0.05), (-0.95, -0.22), (0.2, -0.55), (0.85, -0.5)], 0.16, 4)   # its side: aft and up
	turn = lambda x, scale: np.array([head + RIGHT * x * (near + (wide - near) * (1 - o / 1.08) / 2) + g.normal * o * scale + up * h * scale for o, h in profile])
	loft(m, "power", [turn(x, s) for x, s in ((-1.0, 0.88), (-0.97, 0.97), (-0.9, 1.0), (0.9, 1.0), (0.97, 0.97), (1.0, 0.88))], ["silver", "silver", "gloss", "silver", "silver"])
	for sign in (-1, 1):
		for o in (0.72, -0.72):
			spot = head + RIGHT * sign * (near + (wide - near) * (1 - o / 1.08) / 2) + g.normal * o + up * 0.06
			m.put("power", round_(spot, RIGHT * sign, [(-0.02, 0.1), (0.015, 0.1), (0.03, 0.07)], 12), "screw")
	b = Face(head + g.normal * 1.0 + up * 0.25 - RIGHT * near * 0.5, RIGHT, up)
	m.joint("power_goaround", b.middle, "slide", b.normal, [[0, 0], [1, -0.05]], parent="power", grip=(b.at(0, 0, 0.08), 0.18), momentary=True)
	m.solid("power_goaround", b, circle(0.15, 16), -0.05, 0.13, "black", 0.03)
	k = c["mixture"]
	z = F["lever"]["slot"]["mixture"][0]
	pivot, head = np.array([*k["pivot"], z]), np.array([*k["head"], k["line"]])
	m.joint("mixture", pivot, "rotate", RIGHT, k["keys"], grip=(head, k["radius"]), smooth=True, rest=1)
	foot = pivot + (np.array([*k["head"], z]) - pivot) * 0.8
	m.put("mixture", tube(pivot, foot, 0.11, 0.11, 10), "steel")
	m.put("mixture", tube(foot, head, 0.11, 0.11, 10), "steel")
	d = unit([0.75, 0.62, 0.12])
	s = pointed(head, d)
	t = np.arange(64) * 2 * np.pi / 64
	star = lambda r, deep: np.stack([np.cos(t), np.sin(t)], 1) * (r * (1 - deep * (0.5 - 0.5 * np.cos(8 * t)) ** 1.6))[:, None]
	loft(m, "mixture", [s.ring(star(k["radius"] * a, 0.2), h) for a, h in ((0.5, -0.46), (0.9, -0.42), (1.0, -0.3), (1.0, 0.24), (0.9, 0.38), (0.62, 0.42))], "red")
	m.turned("mixture", s, 0, 0, [(0.36, 0.4), (0.36, 0.43), (0.3, 0.44)], "black", 24)
	m.screw("mixture", s.moved(0, 0, 0.44), 0, 0, 0.13)


def selector(m, p, at):
	q = F["lever"]["selector"]
	a, b, near, far = q["cover"]
	c, e = at(0, near)[1], at(0, far)[1]
	middle, wide, tall = np.array([(a + b) / 2, (c + e) / 2]), b - a, c - e
	rim, hole = rounded(rectangle(wide + 0.4, tall + 0.4), 0.22, 4) + middle, rounded(rectangle(wide, tall), 0.16, 4) + middle
	m.frame("fixed", p, rim, hole, -0.02, 0.05, "black", -0.85, 0.02, "dark")
	m.flat("fixed", p, rounded(rectangle(wide + 0.01, tall + 0.01), 0.16, 4) + middle, -0.8, "bezel")
	f = p.moved(*middle, -0.8)
	for word, u, v, h in (("L", -1.45, 1.1, 0.24), ("R", 1.45, 1.1, 0.24), ("FUEL SHUTOFF", 0, 1.3, 0.13), ("OFF", -1.4, -1.2, 0.13), ("OFF", 1.4, -1.2, 0.13)):
		m.text(word, f, u, v, h)
	s = f.moved(0, -0.15)
	m.joint("selector", s.middle, "rotate", s.normal, [[i, float(np.radians(t))] for i, t in enumerate((-130, -42, 42, 130))], grip=(s.at(0, -0.25, 0.34), 0.5), positions=4, rest=1)   # held by its broad end, clear of the button in its point
	drop = [(0.42 * np.cos(t), 0.42 * np.sin(t) - 0.25) for t in np.radians(np.linspace(200, 340, 9))] + [(0.24 * np.cos(t), 0.24 * np.sin(t) + 0.8) for t in np.radians(np.linspace(20, 160, 7))]
	m.solid("selector", s, drop, 0.0, 0.34, "red", 0.06)
	m.joint("selector_lift", s.at(0, 0.62), "slide", s.normal, [[0, 0], [1, 0.12]], parent="selector", grip=(s.at(0, 0.62, 0.45), 0.25), momentary=True)
	m.turned("selector_lift", s, 0, 0.62, [(0.2, 0.3), (0.2, 0.5), (0.24, 0.52), (0.24, 0.58), (0.18, 0.61)], "black", 20)
	hinge = p.at(middle[0], e, 0.06)
	m.joint("selector_cover", hinge, "rotate", p.across, [[0, 0.0], [1, float(np.radians(-105))]], grip=(p.at(middle[0], c - 0.2, 0.08), 0.7), positions=2, rest=0)
	lid = rounded(rectangle(wide - 0.06, tall - 0.06), 0.16, 4)
	m.solid("selector_cover", p, lid + middle, -0.02, 0.09, "key", 0.03)
	back = p.moved(*middle)
	m.flat("selector_cover", Face(back.middle, -p.across, p.up), lid, 0.02, "dark")   # its back, which shows once it stands open
	m.solid("selector_cover", p, rounded(rectangle(0.9, 0.18), 0.08, 4) + [middle[0], c - 0.2], 0.08, 0.18, "key", 0.04)
	m.text("FUEL SHUTOFF", p, middle[0], middle[1] + 0.45, 0.16, "selector_cover", out=0.096)
	m.text("LIFT COVER FOR\nFUEL SELECTOR", p, middle[0], middle[1] - 0.25, 0.13, "selector_cover", out=0.096)


def jacks(m):
	"""The sockets' well and the armrest's lid aft of the fuel selector."""
	r = F["lever"]["armrest"]
	a = Face([141.6, 100.62, 0], RIGHT, -AFT)
	m.flat("fixed", a, rounded(rectangle(4.6, 2.2), 0.2, 4), 0.01, "bezel")
	for word, u, v, wide in (("MIC", -1.45, 0.55, 0.16), ("MIC", 1.45, 0.55, 0.16), ("PILOT", -1.45, -0.5, 0.2), ("PAX", 0, -0.5, 0.2), ("COPILOT", 1.45, -0.5, 0.2)):
		m.turned("fixed", a, u, v, [(wide + 0.08, 0.0), (wide + 0.08, 0.08), (wide * 0.75, 0.12), (wide * 0.55, 0.06), (wide * 0.55, -0.2), (0, -0.2)], "steel", 12)
		m.text(word, a, u, v + 0.38, 0.11, out=0.016)
	start, end, half, high = r["from"] + 3.0, r["to"], r["half"], r["high"]
	m.joint("armrest", [end - 0.4, high - 1.1, 0], "rotate", RIGHT, [[0, 0.0], [1, float(np.radians(-70))]], grip=([start + 0.4, high - 0.3, 0], 1.0), smooth=True, rest=0)
	rise = 0.8 * np.linspace(0, 1, 7) ** 2   # its ends turn in over 0.8 in
	drawn = lambda s: 1 - np.sqrt(np.clip(min(s - start, end - s) / 0.8, 0, 1))
	rows = []
	for s in np.concatenate([start + rise, np.linspace(start, end, 5)[1:-1], end - rise[::-1]]):
		w, h = half * (1 - 0.1 * drawn(s)), high - 0.35 * drawn(s)
		ring = rounded([(-w, 100.7), (w, 100.7), (w, h), (-w, h)], 0.5, 5)
		rows.append([[s, y, x] for x, y in ring])
	loft(m, "armrest", rows, "leather")
	for sign in (-1, 1):
		m.put("armrest", hose([[s, high - 0.35 * drawn(s) - 0.01, sign * (half - 0.75)] for s in np.concatenate([np.linspace(start + 0.2, start + 0.8, 5), np.linspace(start, end, 5)[1:-1], np.linspace(end - 0.8, end - 0.2, 5)])], 0.035, 6), "seam")


def breakers(m):
	"""The breakers' panel on the console's left side, read from the front: row 1 forward, column A at the top."""
	q = F["breakers"]
	a = np.radians(q["lean"])
	f = Face([q["at"][0] + 7.5 * q["pitch"][0], q["at"][1], -F["body"]["half"] - 0.45], [0, np.cos(a), np.sin(a)], -AFT)
	rows, columns = q["pitch"]
	wide, tall = 4 * columns, 16 * rows + 0.2
	def plate(less, high):   # the corner under column A's last row cut off
		a, b, cut_ = wide / 2 - less, tall / 2 - less, 1.0
		return f.ring(rounded(np.array([(-a, -b), (a - cut_, -b), (a, cut_ - b), (a, b), (-a, b)]), 0.15, 3), high)
	loft(m, "fixed", [plate(-0.2, -0.9), plate(-0.05, -0.04), plate(0.0, 0.0)], "trim", (False, True))
	ends = lambda k: (columns * (k - 1.5) - 0.22 * columns, columns * (k - 1.5) + 0.49 * columns)   # each column's labels, their buttons before them
	last = lambda k: 14 if k == 3 else 16
	m.mark([[(u, (8 - r) * rows) for u in ends(k)] for k in range(4) for r in range(last(k) + 1)] + [[(u, 8 * rows), (u, (8 - last(k)) * rows)] for k in range(4) for u in ends(k)], f, 0.07)
	for k, name in enumerate("DCBA"):
		m.text(name, f, ends(k)[0] + 0.09, 8 * rows - 0.09, 0.1)
	for b in q["list"]:
		k = "DCBA".index(b["column"])
		u, v = columns * (k - 1.5) - 0.33 * columns, (8.5 - b["row"]) * rows
		if b["lettering"] == "blank":
			m.turned("fixed", f, u, v, [(0.2, 0.0), (0.2, 0.03), (0.17, 0.05)], "bezel", 14)
			continue
		name = f"breaker_{b['column'].lower()}{b['row']}"
		collar = 0.24 if b["row"] % 2 == 0 else 0.19   # neighbours stand alternately with a ring and without
		m.turned("fixed", f, u, v, [(collar, 0.0), (collar, 0.07), (0.17, 0.09), (0.17, 0.02)], "steel", 16)
		m.joint(name, f.at(u, v), "slide", f.normal, [[0, 0], [1, 0.22]], grip=(f.at(u, v, 0.3), 0.2), positions=2, rest=0)
		m.turned(name, f, u, v, [(0.1, -0.2), (0.1, 0.16), (0.17, 0.2), (0.17, 0.32), (0.14, 0.35)], "black", 16)
		if isinstance(b["amperes"], (int, float)):
			words(m, f"{b['amperes']:g}", f, u, v, 0.11, name, out=0.356)
		lines = b["lettering"].split("\n")
		words(m, b["lettering"], f, columns * (k - 1.5) + 0.14 * columns, v, min(0.12, 1.25 / max(map(len, lines))))
	side = Face([*q["side"], -F["body"]["aft_half"]], AFT, UP)
	m.solid("fixed", side, rectangle(1.6, 3.6, 0.12), -0.02, 0.05, "bezel", 0.02)
	g = side.moved(0, 0, 0.05)
	rocker(m, g, "beacon", 0, 0.9, 0.42, 0.9, points=(-1, 0, 1), rest=1, tilt=11)
	m.text("ON", g, 0.52, 1.25, 0.1)
	m.text("ARM", g, 0.52, 0.9, 0.1)
	m.text("TEST", g, 0.52, 0.55, 0.1)
	m.text("ARTEX ELT", g, 0, 1.6, 0.12)
	m.lamp("beacon_light", g, -0.5, 1.25, 0.14, 0.14, "red", round=True)
	knob(m, g, "starter_disable", 0, -0.9, 0.26, 0.2, points=(0, 90), rest=0, finish="steel")
	m.solid("starter_disable", g, rectangle(0.07, 0.34) + [0, -0.9], 0.2, 0.62, "steel", 0.02)
	m.text("STARTER\nDISABLE", g, 0, -0.35, 0.1)
	v = Face([q["at"][0] + 13.6 * 0.95 + 3.4, q["at"][1] + 1.0, -F["body"]["aft_half"]], AFT, UP)
	m.joint("induction", v.middle, "slide", v.normal, [[0, 0], [1, 1.2]], parent="variant_sr22", grip=(v.at(0, 0, 0.6), 0.45), positions=2, rest=0)
	m.turned("variant_sr22", v, 0, 0, [(0.42, 0.0), (0.42, 0.1), (0.3, 0.16)], "steel", 20)
	m.turned("induction", v, 0, 0, [(0.12, -1.0), (0.12, 0.45), (0.42, 0.5), (0.45, 0.62), (0.4, 0.74), (0.14, 0.75), (0.12, 0.82)], "black", 24)
	m.text("ALT AIR - PULL", v, 0, -0.7, 0.11, "variant_sr22")


PARTS = {"hood": hood, "displays": displays, "switches": switches, "dash": dash, "controllers": controllers, "autopilot": autopilot, "pedestal": pedestal, "sticks": sticks, "footwell": footwell, "trim": trim, "seats": seats}


def assemble(only=None):
	m = Pit()
	for name, part in PARTS.items():
		if only is None or name in only:
			m.region = name
			part(m)
	m.cut = m.pierce()
	return m
