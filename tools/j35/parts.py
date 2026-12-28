# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-35's nodes: the shapes of airframe.py, surfaces.py and aft.py as faces,
# cut into the parts that move, with the joints they move on
# (claude/plans/air-j35.md, Contract). A node's faces stand where they are on the
# jet at rest (gear stowed, surfaces neutral, wings spread, doors, bay and canopy
# shut), in Blender's axes; build.py sets each on its joint. Places here are in the
# facts' frame: metres aft of the nose tip, up, out to starboard. numpy only.
import functools
import math

import numpy as np

import airframe as shape
import aft, bays, cockpit, fittings, folds, gear, hook, mesh, probe, stores, surfaces, wells
from mesh import Part, cap, ladder, loft
from shapes import Maker

ORIGIN = 10.5      # the engine's origin: metres aft of the nose tip, at its height, on the centreline (Contract, Frame)
FACTS = shape.FACTS
SIDES = {"left": -1, "right": 1}
END = aft.END


def metres(p):
	# The facts' frame (aft, up, out) in Blender's axes: x forward, y to port, z up
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], -p[..., 2], p[..., 1]], -1)


def back(p):
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], p[..., 2], -p[..., 1]], -1)


def turned(grid, side):
	# A starboard grid on its own side
	return np.asarray(grid, float) * [1, 1, SIDES[side]]


def take(part, *others):
	# Other parts' faces added to one
	part.__dict__.update(mesh.joining(part, *others).__dict__)


def solid(part, name, grid, finish, start, along=1, round_=1, ends=(True, True)):
	# A closed loft with both its ends shut by rungs either side of column `start`; with none, by the outline's own triangles
	p = metres(grid)
	loft(part, name, p, finish, along, round_, closed=True)
	middle = p.mean((0, 1))
	for ring, wanted, end in ((p[0], ends[0], "fore"), (p[-1], ends[1], "aft")):
		if wanted and start is None:
			mesh.lid(part, f"{name}.{end}", ring, finish, middle)
		elif wanted:
			ladder(part, f"{name}.{end}", ring, start, finish if not callable(finish) else finish(0, 0), middle)


def flat(part, name, corners, finish, facing, copy=0):
	# One flat face looking a given way, places in the facts' frame
	v, way = metres(corners), metres(facing) - metres([0, 0, 0])
	n = np.cross(v[1] - v[0], v[2] - v[0])
	if len(v) > 3:
		n = n + np.cross(v[2] - v[0], v[3] - v[0])
	face = list(range(len(v)))
	u = (v[1] - v[0]) / np.linalg.norm(v[1] - v[0])
	w = np.cross(n / np.linalg.norm(n), u)
	if n @ way < 0:
		face = face[::-1]
	at = [(float((x - v[0]) @ u), float((x - v[0]) @ w)) for x in v]
	part.add(v, [face], finish, [[at[i] for i in face]], name, copy, False)


def pane(part, name, corners, finish, glass, rim, depth, inside):
	# A flat many-sided face in a frame: the frame's face, its reveal, and the glass set back in it
	p = np.asarray(corners, float)
	middle = p.mean(0)
	n = np.cross(p - middle, np.roll(p, -1, 0) - middle).sum(0)
	n /= np.linalg.norm(n)
	n *= np.sign(n @ (middle - np.asarray(inside, float)))
	q = []
	for k in range(len(p)):      # each side moved in by the frame's width
		a, b, c = p[k - 1], p[k], p[(k + 1) % len(p)]
		u, v = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
		one, two = np.cross(n, u), np.cross(n, v)
		one, two = (w * np.sign(w @ (middle - b)) for w in (one, two))
		q.append(b + (one + two) * rim / (1 + one @ two))
	q = np.array(q)
	behind = q - n * depth
	for k in range(len(p)):
		m = (k + 1) % len(p)
		for name_, quad, away in (("rim", [p[k], p[m], q[m], q[k]], n), ("reveal", [q[k], q[m], behind[m], behind[k]], middle - (q[k] + q[m]) / 2)):
			flat(part, f"{name}.{name_}.{k}", quad, finish, away)
	flat(part, f"{name}.glass", behind, glass, n)


# --- body ---------------------------------------------------------------------------------------------------------
LIPS = np.round(np.arange(4.9, 6.35, 0.03), 4)        # where the two skins hand over, on the same stations
NOSE = np.unique(np.round(np.concatenate([[0.004, 0.012, 0.025, 0.045, 0.07, 0.1, 0.14, 0.19, 0.25, 0.32], np.arange(0.4, 2.1, 0.1), np.arange(2.1, 4.9, 0.05), LIPS]), 4))


def cowl_stations():
	nose, box = surfaces.rooted()
	last = float(shape.trailing(FACTS["wing"]["root"]))
	return np.unique(np.round(np.concatenate([LIPS, np.arange(6.4, nose[0] - 0.02, 0.1), nose, box, np.linspace(box[-1], last, 9), FACTS["shelf"]["rings"], np.arange(last + 0.1, END - 0.03, 0.1), [END]]), 5))


def columns(which):
	# Where each named corner of a half section lies among its columns: its middle one. The cowl's edge stands twice
	return shape.slot(shape.HULL if which == "nose" else shape.COWL)


@functools.lru_cache(maxsize=1)
def skins():
	# The hull's and the cowl's half skins, starboard
	return shape.Body("nose").grid(NOSE), aft.reshaped(shape.Body("cowl").grid(cowl_stations()))


def lips(p):
	# How far points in Blender's axes lie behind the intakes' lips
	q = back(p)
	return q[..., 0] - shape.lip(np.abs(q[..., 2]), q[..., 1])


def crossing(grid, finely=()):
	# Where each column of a starboard grid passes the lips, between the rings either side as a cut puts it; and past the
	# columns named, where each ring does on its way to the next column
	d = lips(metres(grid))
	out = []
	for j in range(grid.shape[1]):
		i = int(np.flatnonzero(d[:-1, j] * d[1:, j] <= 0)[0])
		t = d[i, j] / (d[i, j] - d[i + 1, j])
		out.append(grid[i, j] + (grid[i + 1, j] - grid[i, j]) * t)
		if j in finely:
			met = np.flatnonzero(d[:, j] * d[:, j + 1] < 0)
			t = (d[met, j] / (d[met, j] - d[met, j + 1]))[:, None]
			out.extend(sorted(grid[met, j] + (grid[met, j + 1] - grid[met, j]) * t, key=lambda p: np.linalg.norm(p - out[-1])))
	return np.array(out)


def mouth():
	# The intake's rim, starboard: from the chin out along the lower lip, up the side to the tip, in along the upper one
	# to the notch, and back down the bump. (points, which of them lie on the cowl's edge)
	hull, cowl = skins()
	h, c = columns("nose"), columns("cowl")
	first = h["heel"]                                      # up to here the two skins are one
	one, two = crossing(cowl[:, first : c["chine"] + 1], range(c["edge_over"] - first, c["chine"] - first)), crossing(hull[:, first : h["chine"] + 1])[::-1][1:-1]
	keep = lambda p: p[np.concatenate([[True], np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6])]
	one, two = keep(one), keep(two)
	return np.vstack([one, two]), np.arange(len(one) + len(two)) < len(one)


def onward(angle):
	# The angles round a passage made to run one way throughout: where the lip's notch turns them back they are drawn level, a
	# quarter of an even step apart, so the passage behind it does not fold
	way = 1 if angle[-1] > angle[0] else -1
	n = len(angle)
	round_ = np.concatenate([angle * way + 2 * math.pi * k for k in (-1, 0, 1)])      # three times about, so its ends meet as its middle does
	rise = np.arange(3 * n) * math.pi / 2 / n
	pools = []
	for x in round_ - rise:
		pools.append([x, 1])
		while len(pools) > 1 and pools[-2][0] > pools[-1][0]:
			(a, m), (b, k) = pools[-2:]
			pools[-2:] = [[(a * m + b * k) / (m + k), m + k]]
	return (np.repeat([p[0] for p in pools], [p[1] for p in pools]) + rise)[n : 2 * n] * way


def distance(p, line):
	# From a point to a line of points
	a, b = line[:-1], line[1:]
	along = np.maximum(((b - a) ** 2).sum(1), 1e-12)
	t = np.clip(((p - a) * (b - a)).sum(1) / along, 0, 1)
	return float(np.linalg.norm(a + (b - a) * t[:, None] - p, axis=1).min())


def drawn_in(ring, reach=0.01):
	# Which way each point of a closed ring goes, in its section, for the ring to be drawn in by one: square to the line, and at
	# a corner along what halves it, longer by the corner's angle. Read a little way off, so a corner's own points go together
	p = ring[:, 1:]
	n = len(p)
	gone = np.concatenate([[0], np.cumsum(np.linalg.norm(np.roll(p, -1, 0) - p, axis=1))])
	loop, whole = np.vstack([p, p[:1]]), gone[-1]
	at = lambda s: np.stack([np.interp(s % whole, gone, loop[:, k]) for k in (0, 1)], -1)
	unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=1), 1e-9)[:, None]
	square = lambda v: np.stack([v[:, 1], -v[:, 0]], -1)
	before, after = square(unit(p - at(gone[:n] - reach))), square(unit(at(gone[:n] + reach) - p))
	half = unit(before + after)
	out = half / np.maximum((half * before).sum(1), 0.5)[:, None]
	return np.concatenate([np.zeros((n, 1)), out], 1)


def intake(part):
	# The lip and the passage behind it to the engine's face, both sides
	d = FACTS["duct"]
	ring, edge = mouth()
	middle = ring.mean(0)
	n = len(ring)
	inward = drawn_in(ring) * [0, 1, 1]
	inward *= np.sign(((middle - ring) * inward)[:, 1:].sum(1).mean())
	bump = np.vstack([ring[edge][-1:], ring[~edge], ring[:1]])
	room = np.array([distance(p, bump) for p in ring])
	lip = np.clip((room - 0.06) / 0.15, 0, 1)                # the lip thins away where the bump leaves it no room
	lip = np.where(edge, lip * lip * (3 - 2 * lip), 0.0)
	step = lambda by, behind: ring + (inward * by + [behind, 0, 0]) * lip[:, None]
	thick = d["lip"]
	rings = [ring, step(thick * 0.3, -thick * 0.35), step(thick * 0.8, 0.0), step(thick * 1.6, 0.05), step(thick * 2.6, 0.14) + [0.10, 0, 0] * (1 - lip[:, None])]
	start = rings[-1]
	angle = onward(np.unwrap(np.arctan2(ring[:, 1] - middle[1], ring[:, 2] - middle[2])))
	def oval(at, high, wide):
		return np.stack([np.full(n, at[0]), at[1] + high * np.sin(angle), at[2] + wide * np.cos(angle)], -1)
	b, w, f = d["bend"], d["waist"], d["face"]
	bend, waist, face = oval(b["at"], *b["radius"]), oval(w["at"], *w["radius"]), oval(f["at"], f["radius"], f["radius"])
	level = oval([w["until"], *w["at"][1:]], *w["radius"])      # it runs on level past the wheel and the leg before it opens out to the engine
	ease = lambda t: t * t * (3 - 2 * t)
	for t in np.linspace(0, 1, 19)[1:]:
		p = start + (bend - start) * ease(t)
		p[:, 0] = start[:, 0] + (bend[:, 0] - start[:, 0]) * t
		rings.append(p)
	for a, c, steps in ((bend, waist, 11), (waist, level, 3), (level, face, 11)):
		for t in np.linspace(0, 1, steps)[1:]:
			p = a + (c - a) * ease(t)
			p[:, 0] = a[:, 0] + (c[:, 0] - a[:, 0]) * t
			rings.append(p)
	rings = np.array(rings)
	for side in SIDES:
		g = metres(turned(rings, side))
		loft(part, f"duct_{side}", g, lambda i, j: "edge" if i < 3 and edge[j] and edge[(j + 1) % n] else "duct", closed=True, inward=True)
		cap(part, f"face_{side}", g[-1], "dark", metres(turned(np.array(f["at"]) + [2, 0, 0], side)))


def sensor(part):
	# The faceted window under the chin: three panes a side and one below
	f = {k: np.array(v, float) for k, v in FACTS["sensor"].items() if isinstance(v, list)}
	inside, rim = np.array([2.06, -0.55, 0]), FACTS["sensor"]["rim"]
	up = np.array([0, 0.03, 0])                              # its upper edge ends in the skin
	for side, sign in SIDES.items():
		p = {k: v * [1, 1, sign] for k, v in f.items()}
		pane(part, f"sensor_front_{side}", [p["front"] + up, p["high"] + up, p["corner"], p["low"]], "seal", "sensor", rim, 0.004, inside)
		pane(part, f"sensor_side_{side}", [p["high"] + up, p["rear"] + up, p["corner"]], "seal", "sensor", rim * 0.8, 0.004, inside)
		pane(part, f"sensor_rear_{side}", [p["rear"] + up, p["aft"] + up, p["bottom"], p["corner"]], "seal", "sensor", rim, 0.004, inside)
		flat(part, f"sensor_floor_{side}", [p["low"], p["corner"], p["bottom"]], "sensor", [0, -1, 0])


# --- the canopy's outline ------------------------------------------------------------------------------------------
def outline(corners):
	# Planes round a region of the skin over the cockpit: each a function of points in Blender's axes, below zero inside.
	# corners: [aft, out, up], front to back: straight in plan ahead of the first corner, in the side view behind it
	c = np.array(corners, float)
	k = max(i for i in range(len(c)) if (c[: i + 1, 1] > c[: i + 1, 1] - 1).all() and np.all(np.diff(c[: i + 1, 1]) > 0) and i < len(c) - 2 and c[i, 0] < 2.75)
	planes = []
	for a, b in zip(c[:k], c[1 : k + 1]):                   # the front, seen from above
		d = np.array([b[0] - a[0], b[1] - a[1]]) / math.hypot(b[0] - a[0], b[1] - a[1])
		planes.append(lambda q, a=a, d=d: -((q[..., 0] - a[0]) * d[1] - (np.abs(q[..., 2]) - a[1]) * d[0]))
	for a, b in zip(c[k:], c[k + 1 :]):                     # the sill and the back, seen from the side
		d = np.array([b[0] - a[0], b[2] - a[2]]) / math.hypot(b[0] - a[0], b[2] - a[2])
		planes.append(lambda q, a=a, d=d: -((q[..., 1] - a[2]) * d[0] - (q[..., 0] - a[0]) * d[1]))
	return [lambda p, f=f: f(back(p)) for f in planes]


def cut(part, planes):
	# A part's faces within every plane, and the rest
	rest = []
	for f in planes:
		part, out = mesh.clip(part, f)
		rest.append(out)
	return part, mesh.joining(*rest)


@functools.lru_cache(maxsize=1)
def nosed():
	# The hull ahead of the intakes, cut along the canopy: (skin, frame, glass), both sides
	hull, _ = skins()
	out = [], [], []
	for side in SIDES:
		whole = Part()
		loft(whole, f"nose_{side}", metres(turned(hull, side)), "skin", along=3, round_=2, inside=metres([3.5, 0, 0]))
		front, _ = mesh.clip(whole, lips)
		over, below = mesh.clip(front, lambda p: 0.35 - back(p)[..., 1])
		lid, skin = cut(over, outline(FACTS["canopy"]["frame"]))
		glass, frame = cut(lid, outline(FACTS["canopy"]["glass"]))
		out[0].extend([below, skin]), out[1].append(frame), out[2].append(glass)
	return tuple(mesh.joining(*p) for p in out)


def body():
	part = Part()
	_, cowl = skins()
	under, over = columns("cowl")["edge_under"], columns("cowl")["edge_over"]
	st = cowl_stations()
	box = surfaces.rooted()[1]
	# the seam across the wing's root is shut by the wing
	band = lambda i, j: None if under <= j < over and shape.WING["leading"][0][0] < (st[i] + st[i + 1]) / 2 < box[-1] else "skin"
	skin, _, _ = nosed()
	take(part, skin)
	for side in SIDES:
		whole = Part()
		loft(whole, f"cowl_{side}", metres(turned(cowl, side)), band, along=4, round_=2, inside=metres([11, -0.1, 0]))
		_, rear = mesh.clip(whole, lips)
		take(part, rear)
	hull = skins()[0]
	tip = np.vstack([hull[0], turned(hull[0], "left")[::-1][1:-1]])
	cap(part, "tip", metres(tip), "skin", metres([1.0, 0, 0]), True, middle=metres([0.0, 0.0, 0.0]))
	intake(part)
	sensor(part)
	tail(part, cowl[-1])
	return part


def tail(part, last):
	# What the skin parts into: the booms, the strip between the nozzles, the housings' toothed ends and the pipes
	closing(part, last)
	solid(part, "wedge", aft.wedge(float(last[0, 1]), float(last[-1, 1])), "skin", 0, ends=(False, True))
	boom = joining(surfaces.boom(np.concatenate([[END - 0.02], np.linspace(END, 17.4, 24), np.linspace(17.42, 17.7, 8)])), last)
	skin, seal = aft.collar()
	inside, shelf = aft.pipe()
	for side, sign in SIDES.items():
		solid(part, f"boom_{side}", turned(boom, side), "skin", 0, ends=(False, True))
		loft(part, f"housing_{side}", metres(turned(skin, side)), lambda i, j: "skin" if i < 2 else "seal", closed=True)
		loft(part, f"seal_{side}", metres(turned(seal, side)), lambda i, j: "seal" if i < 3 else "dark", closed=True)
		loft(part, f"pipe_{side}", metres(turned(inside, side)), lambda i, j: "petal_inner" if i < 3 else "burner", closed=True, inward=True)
		cap(part, f"pipe_{side}.fore", metres(turned(inside, side)[-1]), "dark", metres(turned(inside, side)[-1].mean(0) - [1, 0, 0]))
		hoops, cone, struts = aft.burner()
		for k, g in enumerate(hoops):
			loft(part, f"gutter_{side}.{k}", metres(turned(np.concatenate([g, g[:1]]), side)), "metal", closed=True)
		loft(part, f"cone_{side}", metres(turned(cone, side)), "metal", closed=True)
		for k, g in enumerate(struts):
			solid(part, f"strut_{side}.{k}", turned(g, side), "metal", 0)
		up, out = FACTS["nozzle"]["middle"]
		loft(part, f"shelf_{side}", metres(turned(np.concatenate([shelf, shelf[:, :1]], 1), side)), "dark", inside=metres([15.0, up, out * sign]))


def joining(boom, last, run=0.6, tuck=0.004):
	# The boom drawn in to the skin's last section where it stands outside it, the two being fitted apart, and eased back to
	# its own lines over `run`; its first ring, ahead of that section, a little inside the skin
	a = last[:, [2, 1]]
	a = a[np.append(True, np.linalg.norm(np.diff(a, axis=0), axis=1) > 1e-6)]
	b = np.roll(a, -1, 0) - a
	q = boom[1][:, [2, 1]]
	share = np.clip(((q[:, None] - a) * b).sum(2) / np.maximum((b * b).sum(1), 1e-18), 0, 1)
	foot = a + share[..., None] * b
	off = np.linalg.norm(q[:, None] - foot, axis=2)
	foot = foot[np.arange(len(q)), off.argmin(1)]
	with np.errstate(divide="ignore", invalid="ignore"):
		over = ((a[:, 1] > q[:, 1, None]) != (a[:, 1] + b[:, 1] > q[:, 1, None])) & (q[:, 0, None] < a[:, 0] + b[:, 0] * (q[:, 1, None] - a[:, 1]) / b[:, 1])
	outside = over.sum(1) % 2 == 0
	shift = np.where(outside[:, None], foot - q, 0.0)
	t = np.clip((boom[:, 0, 0] - boom[1, 0, 0]) / run, 0, 1)
	out = boom.copy()
	out[..., [2, 1]] += (1 - t * t * (3 - 2 * t))[:, None, None] * shift
	inward = out[0].mean(0) - out[0]
	out[0] += inward / np.linalg.norm(inward, axis=1)[:, None] * tuck
	return out


def closing(part, ring):
	# The skin's last section shut outside the engine housings: each stretch of its outline that runs off a housing closed
	# by the housing's own arc, cut into triangles by ears
	s = float(ring[0, 0])
	half = ring[:, [2, 1]]
	outline_ = np.array([p for k, p in enumerate(half) if k == 0 or np.hypot(*(p - half[k - 1])) > 1e-6])
	round_ = aft.housing(720)
	off = np.array([np.hypot(*(round_ - p).T).min() for p in outline_]) > 0.004
	n = len(outline_)
	runs, k0 = [], int(np.flatnonzero(~off)[0])
	order = [(k0 + k) % n for k in range(n + 1)]                    # from a point on the housing, round past the middle line
	for k in order:
		if off[k] and not (runs and runs[-1][-1] == (k - 1) % n):
			runs.append([k])
		elif off[k]:
			runs[-1].append(k)
	for index, run in enumerate(runs):
		first, last = (int(np.hypot(*(round_ - outline_[k]).T).argmin()) for k in ((run[0] - 1) % n, (run[-1] + 1) % n))
		span = (first - last + 360) % 720 - 360                      # back along the housing the short way
		arc = round_[(last + np.linspace(0, span, max(abs(span) // 10, 2) + 1).round().astype(int)) % 720]
		shape_ = np.vstack([outline_[run], arc])
		faces = mesh.ears(shape_)
		for side, sign in SIDES.items():
			v = metres(np.stack([np.full(len(shape_), s), shape_[:, 1], shape_[:, 0] * sign], -1))
			made = faces
			i, j, m = max(faces, key=lambda f: np.linalg.norm(np.cross(v[f[1]] - v[f[0]], v[f[2]] - v[f[0]])))
			if np.cross(v[j] - v[i], v[m] - v[i])[0] > 0:             # x runs forward: these faces look aft
				made = [f[::-1] for f in faces]
			part.add(v, made, "skin", [[tuple(shape_[i]) for i in f] for f in made], f"closing_{index}_{side}", smooth=False)


def height(part, aft, out):
	# How high a skin stands over a place in plan
	v = back(np.array(part.vertices))
	for f in part.faces:
		for k in range(1, len(f) - 1):
			a, b, c = v[f[0]], v[f[k]], v[f[k + 1]]
			d = (b[0] - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (b[2] - a[2])
			if abs(d) > 1e-12:
				s = ((aft - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (out - a[2])) / d
				t = ((b[0] - a[0]) * (out - a[2]) - (aft - a[0]) * (b[2] - a[2])) / d
				if s >= -1e-6 and t >= -1e-6 and s + t <= 1 + 1e-6:
					return float(a[1] + (b[1] - a[1]) * s + (c[1] - a[1]) * t)
	raise ValueError(f"no skin over {aft}, {out}")


def canopy():
	# One piece: its glass, both faces of it, the deep frame round it, the bow inside it, its locks' hooks and the two arms
	# it lifts on
	_, frame, glass = nosed()
	part, c = Part(), FACTS["canopy"]
	q = mesh.stitched(mesh.cleaned(mesh.joining(frame)))
	q.finishes = ["frame"] * len(q.faces)
	take(part, mesh.thick(q, "frame", c["deep"], "black", "seal"))
	q = mesh.stitched(mesh.cleaned(mesh.joining(glass)))
	q.finishes = ["glass"] * len(q.faces)
	take(part, q)
	centre = metres([3.6, 0.55, 0])
	glass_ = q
	inner = mesh.joining(q)
	v = np.array(q.vertices)
	inner.vertices = [tuple(map(float, x)) for x in v + (centre - v) * 0.010 / np.linalg.norm(centre - v, axis=1)[:, None]]
	inner.faces = [f[::-1] for f in q.faces]
	inner.flat = [f[::-1] for f in q.flat]
	inner.islands = [f"{i}.inner" for i in q.islands]
	take(part, inner)
	b = c["bow"]
	top, foot = np.array(b["top"], float), np.array(b["foot"], float)
	d = np.array([foot[2] - top[2], -(foot[0] - top[0])]) / math.hypot(foot[0] - top[0], foot[2] - top[2])   # across the bow in the side view
	near, _ = mesh.clip(glass, lambda p: (back(p)[..., 0] - top[0]) * d[0] + (back(p)[..., 1] - top[2]) * d[1] - b["width"] / 2)
	bow, _ = mesh.clip(near, lambda p: -((back(p)[..., 0] - top[0]) * d[0] + (back(p)[..., 1] - top[2]) * d[1]) - b["width"] / 2)
	bow.finishes = ["black"] * len(bow.faces)
	v = np.array(bow.vertices)
	v = v + (centre - v) * 0.012 / np.linalg.norm(centre - v, axis=1)[:, None]
	bow.vertices = [tuple(map(float, x)) for x in v]
	take(part, mesh.thick(mesh.stitched(mesh.cleaned(bow)), "bow", 0.045, "black"))
	line = np.array(c["frame"], float)[1:4][:, [0, 2, 1]]                 # the frame's lower edge, from its front corner aft
	for sign in SIDES.values():
		make = Maker(part, sign)
		for s in FACTS["cockpit"]["locks"]:
			p = np.array([s, np.interp(s, line[:, 0], line[:, 1]), np.interp(s, line[:, 0], line[:, 2])])
			for piece in (((-0.012, 0.04), (0.018, 0.04), (0.020, -0.036), (-0.002, -0.036)), ((0.020, -0.034), (0.012, -0.052), (-0.012, -0.057), (-0.032, -0.046), (-0.034, -0.032))):
				make.plate("lock.hook", [p + [a, h, -0.040] for a, h in piece], [0, 0, 0.010], "black")
		run = cockpit.smooth([[a, 0, o] for a, o in c["cord"]["at"]], 90)     # the cord that breaks the glass, in waves behind the bow
		make.tube("cord", [[a, height(glass_, a, o * sign) - 0.016, o] for a, _, o in run], 0.0045, "black", 6)
		z, arm = c["open"]["out"], np.array(c["open"]["arm"], float)
		make.plate("arm", [[a, h, z] for a, h in arm], [0, 0, 0.022], "leg")
		for a, h in ((2.44, 0.475), (2.455, 0.40), (2.462, 0.325)):
			make.turned("arm.bolt", [a, h, z - 0.003], [0, 0, 1], [(0, 0.011), (0.028, 0.011)], "metal", sides=12)
	return part


def closed():
	# Every part but the legs', the skin still whole
	out = {"body": body(), "canopy": canopy()}
	w = FACTS["wing"]
	e, k = w["slat_ends"], w["aileron_ends"]
	inner = surfaces.inner()
	some, tip = surfaces.outer()
	pieces = {
		"flap_leading_inner": surfaces.slat(e[0] + 0.004, e[1] - 0.005, 12), "flap_leading_outer": surfaces.slat(e[1] + 0.005, e[2], 14),
		"flap_trailing": surfaces.flap(surfaces.flap_hinge, *w["flap_ends"], 14, corner=w["flap_corner"]), "aileron": surfaces.flap(surfaces.aileron_hinge, *k, 11),
		"stabilator": surfaces.tailplane()[0], "rudder": surfaces.fin()[2],
	}
	rubber = surfaces.slat(e[1] - 0.0055, e[1] + 0.0035, 2)      # what all but fills the gap to the folding flap, a little inside the outline
	around = rubber.mean(1, keepdims=True)
	rubber = around + (rubber - around) * [0.985, 0.94, 1]
	blades, top, _, stub, _ = surfaces.fin()
	fore, rear = surfaces.blister()
	for side in SIDES:
		solid(out["body"], f"wing_{side}", turned(inner, side), "skin", 0, along=2, ends=(False, False))
		loft(out["body"], f"wing_heel_{side}", metres(turned(surfaces.heel(), side)), "skin", inside=metres([13.16, 0.06, 0]))
		p = out[f"wing_{side}"] = Part()
		solid(p, f"wing_outer_{side}", turned(some, side), "skin", None, ends=(False, True))
		solid(p, f"wing_tip_{side}", turned(tip, side), "skin", None)
		solid(p, f"wing_tab_{side}", turned(surfaces.tab(), side), "skin", None)
		solid(p, f"blister_{side}", turned(fore, side), "skin", 9)
		solid(out["body"], f"fin_{side}", turned(blades, side), "skin", None, ends=(False, True))
		solid(out["body"], f"fin_top_{side}", turned(top, side), "tip", 0)
		solid(out["body"], f"fin_stub_{side}", turned(stub, side), "skin", 0)
		for name, grid in pieces.items():
			p = out[f"{name}_{side}"] = Part()
			solid(p, f"{name}_{side}", turned(grid, side), "skin", 21 if name == "flap_trailing" else 0)      # its inner end is cut on a bend: rungs from its trailing edge
		solid(out[f"flap_leading_inner_{side}"], f"flap_rubber_{side}", turned(rubber, side), "seal", 0, ends=(False, True))
		solid(out[f"aileron_{side}"], f"blister_aft_{side}", turned(rear, side), "skin", 9)
	folds.add(out)
	cockpit.add(out)
	fittings.add(out)
	stores.add(out)
	stores.reflector(out)
	out = {name: mesh.stitched(mesh.cleaned(p)) for name, p in out.items() if p.faces}
	return out | {f"nozzle_{side}": nozzle(side) for side in SIDES}


def nozzle(side):
	# One engine's petals, open, with where every corner stands when they are shut (`shut`): one mesh, whose faces stay as
	# they are made so that the two match corner by corner
	both = []
	for shut in (False, True):
		p = Part()
		for n in range(FACTS["nozzle"]["petals"]):
			for name, made, finish in (("petal", aft.petal(n, shut), "petal"), ("inner", aft.inner(n, shut), "petal_inner")):
				for m, g in enumerate(made):
					solid(p, f"{name}_{m}_{side}_{n}", turned(g, side), finish if m == 0 else "petal_strip", 0)
		both.append(p)
	if both[0].faces != both[1].faces:
		raise RuntimeError("the nozzle's petals are cut differently open and shut")
	both[0].shut = {"closed": both[1].vertices}
	return both[0]


def rigs():
	return [gear.nose(), gear.main("left"), gear.main("right")]


@functools.lru_cache(maxsize=1)
def whole():
	# (every node's part, the rigs of the legs, the bay's doors and the hook)
	out, legs = closed(), rigs()
	wells.nose(out["body"], legs[0])
	for rig, side in zip(legs[1:], ("left", "right")):
		wells.main(out["body"], rig, side)
	legs = [*legs, *bays.build(out["body"]), *hook.build(out["body"]), *probe.build(out["body"])]
	for rig in legs:
		out.update({name: mesh.stitched(mesh.cleaned(p)) for name, p in rig.parts.items() if p.faces})
	return out, legs


def assemble():
	return whole()[0]


# --- joints -------------------------------------------------------------------------------------------------------
class Joint:
	# A node that moves: its entry in the points file (None for one that only stands there), its place and the node it rides on
	def __init__(self, entry, origin, parent=None):
		self.entry, self.origin, self.parent = entry, np.asarray(origin, float), parent


def engine(p, digits=5):
	# A place in the engine's axes: x forward, y up, z to starboard
	s, h, z = (float(v) for v in p)
	return [round(v, digits) + 0.0 for v in (ORIGIN - s, h, z)]


def heading(v):
	# A direction in the engine's axes, unit length
	d = np.array([-v[0], v[1], v[2]], float)
	return [round(float(x), 5) + 0.0 for x in d / np.linalg.norm(d)]


SHOWN = {"motion": "show", "drive": "stores", "keys": [[0, 0], [1, 1]]}      # hidden until a load carries it
FULL = [[-math.pi, -math.pi], [math.pi, math.pi]]      # a surface turns by the angle the game gives it


def turn(axis, drive, keys=None):
	return {"motion": "rotate", "axis": heading(axis), "drive": drive, "keys": keys or FULL}


def hinged(line, sides, side):
	# A hinge along the wing: its middle, and its direction from port to starboard. The wing's middle bows a few millimetres
	# between a hinge's ends, so the straight axis runs midway through the bow
	out = np.linspace(*sides, 9)
	p = np.array([[float(line(y)), float(surfaces.height(float(line(y)), y)[0]), y * SIDES[side]] for y in out])
	bow = p[:, 1] - np.interp(out, sides, p[[0, -1], 1])
	return (p[0] + p[-1]) / 2 + [0, (bow.max() + bow.min()) / 2, 0], (p[-1] - p[0]) * SIDES[side]


def joints():
	out, w = {}, FACTS["wing"]
	blade, tail = surfaces.fin()[4], FACTS["tailplane"]["pivot"]["at"]
	low, high = (blade.place(*blade.flat(FACTS["fin"][k]), 0.0) for k in ("rudder_bottom", "rudder_top"))
	for side, sign in SIDES.items():
		own = [1, 1, sign]
		out[f"wing_{side}"] = Joint(turn([sign, 0, 0], "fold", [[0, 0], [1, round(math.radians(FACTS["fold"]["angle"]), 5)]]), np.array(folds.AXIS) * own)
		e = w["slat_ends"]
		for name, line, sides, way, drive, parent in (
			("flap_leading_inner", surfaces.slat_hinge, (e[0], e[1]), -1, "slat", None),
			("flap_leading_outer", surfaces.slat_hinge, (e[1], e[2]), -1, "slat", f"wing_{side}"),
			("flap_trailing", surfaces.flap_hinge, w["flap_ends"], 1, f"trailing.{side}", None),
			("aileron", surfaces.aileron_hinge, w["aileron_ends"], 1, f"aileron.{side}", f"wing_{side}"),
		):
			at, along = hinged(line, sides, side)
			out[f"{name}_{side}"] = Joint(turn(along * way, drive), at, parent)
		out[f"rudder_{side}"] = Joint(turn((low - high) * own, "rudder"), low * own)
		out[f"stabilator_{side}"] = Joint(turn([0, 0, 1], f"stabilator.{side}"), np.array(tail) * own)
		up, z = FACTS["nozzle"]["middle"]
		out[f"nozzle_{side}"] = Joint({"motion": "morph", "morphs": {"closed": {"drive": "nozzle", "keys": [[0, 0], [1, 1]]}}}, [FACTS["nozzle"]["plate"][0], up, z * sign])
	c = FACTS["canopy"]
	out["canopy"] = Joint(turn([0, 0, -1], "canopy", [[0, 0], [1, round(math.radians(c["open"]["angle"]), 5)]]), [c["hinge"][0], c["hinge"][2], 0])
	for name, (at, parent) in stores.origins().items():
		out[name] = Joint(dict(SHOWN) if stores.part(name) else None, at, parent)
	out["reflector"] = Joint(dict(SHOWN), [*FACTS["fittings"]["reflector"]["middle"], 0])
	for rig in whole()[1]:
		for name, (motion, way, drive, keys, place, parent) in rig.joints.items():
			out[name] = Joint({"motion": motion, "axis": heading(way), "drive": drive, "keys": keys}, place, parent)
	return out
