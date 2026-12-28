# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands on the Rafale's skin or is cut into it, in the working frame of
# airframe.py. Places are read off photos laid on the skin (chart.py) or
# straightened on a plane through a feature (marks-2026-12-22/rect.py); heights
# no view shows, and what lies inside the openings, are guessed. Skin, smooth,
# mound, patch, sunk and fin are the Typhoon's.
import math

import numpy as np

import airframe as A
import drawing
import mesh

SIDES = ((1, "right"), (-1, "left"))
UP, DOWN, OUT = np.array([0, 0, 1.0]), np.array([0, 0, -1.0]), np.array([0, 1.0, 0])


class Skin:
	# The skin as built, asked where a line meets it
	def __init__(self, m, nodes=("airframe",), finishes=None):
		found = [mesh.triangles(m.parts[n]) for n in nodes]
		self.laid = {}
		self.t = np.concatenate([t[np.array([finishes is None or k in finishes for k in f])] for t, f in found])

	def _laid(self, way):
		# The skin laid flat along a direction, kept for the next line that way
		key = tuple(np.round(way, 9))
		if key not in self.laid:
			u = np.cross(way, np.eye(3)[np.argmin(np.abs(way))])
			u /= np.linalg.norm(u)
			v = np.cross(way, u)
			flat = np.stack([self.t @ u, self.t @ v], -1)
			self.laid[key] = (u, v, flat, flat.min(1), flat.max(1))
		return self.laid[key]

	def meet(self, points, way, last=False):
		# Where lines from `points` along `way` first (or last) meet the skin, nan where they miss, and the skin's normal there
		p, way = np.asarray(points, float).reshape(-1, 3), np.asarray(way, float) / np.linalg.norm(way)
		u, v, flat, low, high = self._laid(way)
		at = np.stack([p @ u, p @ v], -1)
		near = ((high >= at.min(0) - 1) & (low <= at.max(0) + 1)).all(1)
		t, flat = self.t[near], flat[near]
		a, b, c = flat[:, 0], flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
		area = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]
		ok = np.abs(area) > 1e-9
		t, a, b, c, area = t[ok], a[ok], b[ok], c[ok], area[ok]
		deep = t @ way
		out, normal = np.full((len(p), 3), np.nan), np.zeros((len(p), 3))
		for i, q in enumerate(at):
			d = q - a
			x, y = (d[:, 0] * c[:, 1] - d[:, 1] * c[:, 0]) / area, (b[:, 0] * d[:, 1] - b[:, 1] * d[:, 0]) / area
			far = deep[:, 0] + (deep[:, 1] - deep[:, 0]) * x + (deep[:, 2] - deep[:, 0]) * y - p[i] @ way
			hit = np.flatnonzero((x >= -1e-6) & (y >= -1e-6) & (x + y <= 1 + 1e-6) & (far > -1e-6))
			if len(hit):
				k = hit[np.argmax(far[hit]) if last else np.argmin(far[hit])]
				out[i] = p[i] + way * far[k]
				n = np.cross(t[k, 1] - t[k, 0], t[k, 2] - t[k, 0])
				normal[i] = n / np.linalg.norm(n) * (-1 if n @ way > 0 else 1)
		return out.reshape(np.shape(points)), normal.reshape(np.shape(points))


def smooth(points, count, closed=True):
	# A smooth line through corners, evenly spaced
	p = np.asarray(points, float)
	if closed:
		p = np.vstack([p, p[:1]])
	n = len(p)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	way = np.zeros_like(p)
	way[1:-1] = (p[2:] - p[:-2]) / (step[2:] - step[:-2])[:, None]
	way[0], way[-1] = ((p[1] - p[-2]) / (step[1] - step[0] + step[-1] - step[-2]),) * 2 if closed else ((p[1] - p[0]) / (step[1] - step[0]), (p[-1] - p[-2]) / (step[-1] - step[-2]))
	at = np.linspace(0, step[-1], count, endpoint=not closed)
	i = np.clip(np.searchsorted(step, at, "right") - 1, 0, n - 2)
	h = (step[i + 1] - step[i])[:, None]
	t = ((at - step[i]) / h[:, 0])[:, None]
	return p[i] * (1 + 2 * t) * (1 - t) ** 2 + way[i] * h * t * (1 - t) ** 2 + p[i + 1] * t * t * (3 - 2 * t) + way[i + 1] * h * t * t * (t - 1)


def mound(m, node, name, outline, normal, height, finish, count=28, sharp=1.0, levels=7, top=None, middle=None, sunk=14.0):
	# A blister on the skin: from its foot outline up a rounded side to its crown
	foot = smooth(outline, count)
	normal = np.asarray(normal, float) / np.linalg.norm(normal)
	middle = foot.mean(0) if middle is None else np.asarray(middle, float)
	rows = [foot - normal * sunk]
	for a in np.linspace(0, np.pi / 2, levels + 1)[:-1]:
		k = np.cos(a) ** sharp
		rows.append(middle + (foot - middle) * k + normal * height * np.sin(a))
	m.loft(node, name, np.array(rows), finish, closed=True)
	m.cap(node, f"{name}.crown", rows[-1], top or finish, middle - normal * 1000, smooth=True)
	return middle + normal * height


def patch(m, node, name, outline, normal, finish, lift=2.0):
	# A flat dark or lit shape laid on the skin
	p = np.asarray(outline, float) + np.asarray(normal, float) / np.linalg.norm(normal) * lift
	m.cap(node, name, p, finish, p.mean(0) - np.asarray(normal, float) * 100)


def sunk(m, node, name, outline, project, chosen, lower, walls, floor):
	# An opening cut through the skin along an outline laid on it by project(points) -> (n, 2), with walls that run
	# in to a floor: lower(points round its edge) -> theirs on the floor
	piece = mesh.cut(m.part(node), np.asarray(outline, float), project, chosen)
	loop = max(mesh.rim(piece), key=len)
	deep = lower(loop)
	m.loft(node, f"{name}.walls", np.array([loop, deep]), walls, closed=True, inside=loop.mean(0), inward=True, smooth=False)
	m.cap(node, f"{name}.floor", deep, floor, deep.mean(0) * 2 - loop.mean(0))


def fin(m, node, name, corners, across, thick, finish, tip=0.4, copy=0):
	# A small blade: its outline (root front, root rear, tip rear, tip front) with its thickness across, thinner at the tip
	a, b, c, d = (np.asarray(v, float) for v in corners)
	across = np.asarray(across, float) / np.linalg.norm(across)
	rows = []
	for t in (0, 0.5, 1):
		f, r = a + (d - a) * t, b + (c - b) * t
		w = thick / 2 * (1 + (tip - 1) * t)
		line = [f] + [f + (r - f) * k + across * w * q for k, q in ((0.15, 0.7), (0.45, 1.0), (0.9, 0.45))] + [r] + [f + (r - f) * k - across * w * q for k, q in ((0.9, 0.45), (0.45, 1.0), (0.15, 0.7))]
		rows.append(line)
	m.loft(node, name, np.array(rows), finish, closed=True, copy=copy)
	m.cap(node, f"{name}.tip", rows[-1], finish, rows[0][0], copy=copy)


# --- places on the unrolled skin -----------------------------------------------------
SHEETS = {"spine": lambda s: A.spine(s, 120), "fore": A.fore, "up": lambda s: A.aft(s)[0], "low": lambda s: A.aft(s)[1]}


def place(sheet, s, v, side=1):
	# Points on a sheet of the starboard skin (or its mirror image): how far aft, and how far along the section from its first point as chart.py reads it
	s, v = np.broadcast_arrays(np.asarray(s, float), np.asarray(v, float))
	out = np.empty((s.size, 3))
	for i, (a, b) in enumerate(zip(s.ravel(), v.ravel())):
		ring = SHEETS[sheet](np.array([a]))[0]
		step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
		out[i] = [np.interp(b, step, ring[:, k]) for k in range(3)]
	return out.reshape(*s.shape, 3) * [1, side, 1]


def frame(sheet, s, v, side=1):
	# A place on the skin with its directions: aft along it, across it (the way v grows) and out of it
	at = place(sheet, s, v, side)
	along, across = place(sheet, s + 20, v, side) - place(sheet, s - 20, v, side), place(sheet, s, v + 15, side) - place(sheet, s, v - 15, side)
	along /= np.linalg.norm(along)
	across -= along * (across @ along)
	across /= np.linalg.norm(across)
	out = np.cross(along, across)
	middle = np.array([at[0], 0, 150.0])
	return at, along, across, out * np.sign(out @ (at - middle))


def dense(corners, step=40.0):
	# More points along the sides of a shape given by its corners
	p = np.asarray(corners, float)
	return np.vstack([a + (b - a) * np.linspace(0, 1, max(1, int(np.ceil(np.linalg.norm(b - a) / step))), endpoint=False)[:, None] for a, b in zip(p, np.roll(p, -1, 0))])


def decal(m, name, sheet, corners, finish, side=1, lift=2.0, node="airframe", copy=0):
	# A thin shape laid on the skin, following it: a strip between the outline's two long sides (corners: first side's ends, then the other's, going round)
	a, b, c, d = np.asarray(corners, float)
	n = max(2, int(np.linalg.norm(b - a) / 45) + 1)
	k = np.linspace(0, 1, n)[:, None]
	rows = []
	for t in np.linspace(0, 1, 4):
		line = (a + (b - a) * k) * (1 - t) + (d + (c - d) * k) * t
		rows.append(place(sheet, line[:, 0], line[:, 1], side))
	middle = np.asarray(corners, float).mean(0)
	way = frame(sheet, *middle, side)[3]
	m.loft(node, name, np.array(rows) + way * lift, finish, facing=way, copy=copy)


def well(m, name, sheet, corners, depth, walls, floor, side=1, slats=0, turn=0.5, slat="paint", way=None, copy=0):
	# An opening through the skin with walls and a floor, and slats across it from its fore side to its aft
	corners = np.asarray(corners, float)
	p = place(sheet, corners[:, 0], corners[:, 1], side)
	at, along, across, out = frame(sheet, *corners.mean(0), side)
	if way is not None:
		out = np.asarray(way, float) * [1, side, 1] / np.linalg.norm(way)
		along = along - out * (along @ out)
		along /= np.linalg.norm(along)
		across = np.cross(out, along)
	reach = np.linalg.norm(p - p.mean(0), axis=1).max() + 150
	lay = lambda q: np.stack([(np.asarray(q) - at) @ along, (np.asarray(q) - at) @ across], -1)
	sunk(m, "airframe", name, lay(p), lay, lambda f, n, c: f == "paint" and np.linalg.norm(c - at) < reach and n @ out > 0.25, lambda q: q - out * ((q - at) @ out + depth)[:, None], walls, floor)
	if slats:
		lows, highs = corners[:, 0].min(), corners[:, 0].max()
		wide = (highs - lows) / slats
		for i in range(slats):
			x = lows + (i + 0.5) * wide
			hit = [a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]) for a, b in zip(corners, np.roll(corners, -1, 0)) if (a[0] - x) * (b[0] - x) <= 0 and a[0] != b[0]]
			rows = []
			for y in np.linspace(min(hit) + 1, max(hit) - 1, max(3, int((max(hit) - min(hit)) / 30) + 1)):
				at_, along_, _, out_ = frame(sheet, x, y, side)
				rows.append([at_ + along_ * a + out_ * b for a, b in ((-0.42 * wide, -depth * turn), (0.42 * wide, -2.0), (0.42 * wide + 2, -6.0), (-0.42 * wide + 2, -depth * turn - 4))])
			m.loft("airframe", f"{name}.slat", np.array(rows), slat, closed=True, smooth=False, copy=100 * copy + i)


# --- nose ------------------------------------------------------------------------
def probe(m):
	# The refuelling probe, fixed: a level tube on a bladed arm (ex-FR118GLc, ex-FR24b)
	tip, bend, foot_ = np.array([1287, 536, 1039.0]), np.array([1860, 553, 1100.0]), np.array([2404, 405, 513.0])
	level = (bend - tip) / np.linalg.norm(bend - tip)
	arm = (foot_ - bend) / np.linalg.norm(foot_ - bend)
	across = np.cross(arm, [1.0, 0, 0])
	across /= np.linalg.norm(across)
	# the line it follows: level, round the bend, down the arm
	line, way = [], []
	for t in np.linspace(0, 1, 6):
		line.append(tip + level * (130 + (np.linalg.norm(bend - tip) - 330) * t)); way.append(level)
	a, b = line[-1], bend + arm * 210
	for t in np.linspace(0, 1, 10)[1:]:
		line.append((1 - t) ** 2 * a + 2 * (1 - t) * t * bend + t * t * b); w = (1 - t) * (bend - a) + t * (b - bend); way.append(w / np.linalg.norm(w))
	for t in np.linspace(0, 1, 9)[1:]:
		line.append(b + (foot_ + arm * 60 - b) * t); way.append(arm)
	line, way = np.array(line), np.array(way)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	turn = np.linspace(0, 2 * np.pi, 28, endpoint=False)
	rows = []
	for p, w, d in zip(line, way, step):
		v = across - w * (across @ w)
		v /= np.linalg.norm(v)
		u = np.cross(v, w)
		k = A.ease(d, 420, 950)
		half, chord = 47 + (25 - 47) * k, 47 + (66 - 47) * k + 55 * A.ease(d, step[-1] - 230, step[-1])
		rows.append(p + np.outer(np.sin(turn) * half, v) + np.outer(np.cos(turn) * chord, u))
	m.loft("airframe", "probe", np.array(rows), "paint", closed=True)
	nose = lambda d, r: tip + level * d + r * (np.outer(np.sin(turn), across) + np.outer(np.cos(turn), np.cross(across, level)))
	m.loft("airframe", "probe.collar", np.array([nose(d, r) for d, r in ((130, 47), (128, 50), (92, 50), (90, 44))]), "metal", closed=True)
	m.loft("airframe", "probe.tip", np.array([nose(d, r) for d, r in ((92, 40), (78, 42), (40, 40), (12, 33), (0, 24))]), "aerial", closed=True)
	m.cap("airframe", "probe.end", nose(0, 24), "metal", tip + level * 100)


def optics(m):
	# Ahead of the windscreen: the infrared ball to starboard, the housing of the camera and laser to port (ex-FR118GLc, ex-FR24b, ex-INamb1, ex-IN8468333)
	ball, radius, base = np.array([1930.0, 137.5, 586]), 71.0, 546.0     # its middle fitted to eight photos within 3 mm; cut flat below
	turn = np.linspace(0, 2 * np.pi, 48, endpoint=False)
	low = math.asin((base - ball[2]) / radius)
	level = lambda a: ball + radius * np.column_stack([-np.cos(a) * np.cos(turn), np.cos(a) * np.sin(turn), np.full(48, np.sin(a))])
	rows = np.array([level(a) for a in np.linspace(low, np.pi / 2 - 0.04, 20)])
	m.loft("airframe", "infrared.ball", rows, "radome", closed=True)
	m.cap("airframe", "infrared.ball.tip", rows[-1], "radome", ball)
	m.cap("airframe", "infrared.ball.base", rows[0], "gap", ball)
	def skin(s, y):
		at = (A.front if s < A.GLASS else A.fore)(np.array([s]))[0][:, 1:]
		return float(np.interp(abs(y), *at[: at[:, 0].argmax() + 1].T))
	round_ = lambda r, z: np.column_stack([ball[0] - r * np.cos(turn), ball[1] + r * np.sin(turn), np.full(48, float(z))])
	m.loft("airframe", "infrared.neck", np.array([round_(54, base + 1), round_(54, base - 4)]), "gap", closed=True)
	# its tail, off the ball's back and drawn in to a point on the skin as that climbs to the windscreen (ex-FR4GX, ex-IN8468424, ex-FR24a, ex-FR130)
	line = np.array([[1946, 68.6, 654.4], [1960, 66.5, 654.8], [1975, 64, 652], [1998, 59.5, 645], [2029, 53, 636], [2065, 45, 627], [2100, 34.5, 620], [2128, 22, 617.5], [2146, 9, 617]])     # station, half width, crown
	rows = []
	for s in np.linspace(1946, 2146, 24):
		half, crown = np.interp(s, line[:, 0], line[:, 1]), np.interp(s, line[:, 0], line[:, 2])
		ring = np.column_stack([np.full(48, s), ball[1] + half * np.sin(turn), crown - half + half * np.cos(turn)])
		ring[:, 2] = np.maximum(ring[:, 2], base + 1 - 70 * float(A.ease(np.array([s]), 1975, 2020)[0]))
		rows.append(ring)
	m.loft("airframe", "infrared.tail", np.array(rows), "radome", closed=True)
	# the pad it sits on, a thin dark line under it, run out ahead onto the skin (ex-FR24a, ex-FR24b, ex-FR118IS)
	out = 79 + 24 * np.maximum(np.cos(turn), 0) ** 4
	pad = []
	for k, drop in ((0.0, 0.0), (0.12, 0.03), (0.35, 0.22), (0.65, 0.58), (0.9, 0.93), (1.0, 1.04)):
		r = 58 + (out - 58) * k
		x, y = ball[0] - r * np.cos(turn), ball[1] + r * np.sin(turn)
		foot = np.array([skin(s, q) for s, q in zip(ball[0] - out * np.cos(turn), ball[1] + out * np.sin(turn))])
		pad.append(np.column_stack([x, y, base - 2.5 + (np.minimum(foot, base - 2.5) - 2 - (base - 2.5)) * drop]))
	m.loft("airframe", "infrared.pad", np.array([round_(20, base - 2.5), *pad]), "paint", closed=True)
	# the outlet's lip under its outboard edge (ex-FR24a, ex-FR24b, ex-FR130)
	a = np.linspace(-np.pi / 2, np.pi / 2, 15)
	lip = lambda grow, z: np.column_stack([1904 + (42 + grow) * np.sin(a), 166 + (44 + grow) * np.cos(a) ** 0.7, np.full(15, float(z))])
	m.loft("airframe", "infrared.lip", np.array([lip(-41, 538), lip(-2, 538), lip(0, 537), lip(0, 533.5), lip(-2, 532.5), lip(-7, 532.5)]), "paint", inside=(1900, 160, 535))
	m.loft("airframe", "infrared.outlet", np.array([lip(-7, 533), lip(-7, 495)]), "gap", inside=(1900, 160, 515))
	housing(m, skin)


def housing(m, skin):
	# The camera's and laser's housing to port, looking ahead: a drum turning about an axis across, its front painted, a flat pane over
	# that from drum to drum, a pane leaning in on each side of it, and a painted back that narrows; its sides swell a little. Corners
	# solved from eleven photos, 2 to 5 mm apart (facts layout.optics)
	hub, radius, middle = np.array([1969.0, 466.0]), 174.0, -107.0
	over = lambda a: hub + radius * np.array([-math.cos(math.radians(a)), math.sin(math.radians(a))])
	twin = lambda p: np.asarray(p, float) * [1, -1, 1] + [0, 2 * middle, 0]
	fore, low, back = np.array([1869.0, -170, 607]), np.array([1953.0, -181, 571]), np.array([1993.0, -158, 618])     # its port pane's corners: at the painted front's top, below, behind
	high = np.array([1954.0, -150, 639])     # and at the top
	rim = np.array([high, [1972, -154, 631], back, [2006, -165, 598], [2020, -170, 581], [2036, -172, 555], [2044, -172, 500]])     # the painted back's edge
	crown = np.array([[1954, 639.5], [1985, 639], [2012, 635], [2036, 626], [2058, 615.5], [2076, 604], [2092, 560]])     # and its middle, on the drum's round
	arc = np.array([over(a) for a in np.linspace(-14, math.degrees(math.atan2(fore[2] - hub[1], hub[0] - fore[0])), 19)])
	arc[-1] = fore[[0, 2]]
	m.loft("airframe", "camera.front", np.array([np.column_stack([arc[:, 0], np.full(len(arc), y), arc[:, 1]]) for y in (fore[1], middle, twin(fore)[1])]), "paint", inside=(hub[0], middle, hub[1]))
	m.loft("airframe", "camera.pane", np.array([[fore, twin(fore)], [high, twin(high)]]), "sensor", facing=(-0.4, 0, 1), smooth=False)
	across = np.linspace(-1, 1, 13)
	rows = [[[c[0] + (r[0] - c[0]) * abs(u) ** 3, middle + (r[1] - middle) * u, c[1] + (r[2] - c[1]) * abs(u) ** 3] for u in across] for r, c in zip(rim, crown)]
	m.loft("airframe", "camera.back", np.array(rows), "paint", inside=(hub[0], middle, hub[1]))
	m.tube("airframe", "camera.frame.fore", [fore + [-1, 0, 1], twin(fore) + [-1, 0, 1]], 2.6, "metal", columns=6)
	m.tube("airframe", "camera.frame.aft", [high + [1, 0, 0], twin(high) + [1, 0, 0]], 1.8, "metal", columns=6)
	side = [[s, fore[1], z] for s, z in arc[:-1]] + [fore, (fore + low) / 2, low] + list(rim[4:]) + [[2044, -172, 440], [1969, -170, 425], [1840, -170, 425]]
	side = np.array(side, float)
	for word, turned in (("port", lambda p: np.asarray(p, float)), ("starboard", twin)):
		out = -1.0 if word == "port" else 1.0
		m.cap("airframe", f"camera.pane.{word}", turned(np.array([fore, low, back, rim[1], high])), "sensor", (hub[0], middle, 540))
		for name, line in (("low", [fore, low, back]), ("high", [fore, high])):
			m.tube("airframe", f"camera.frame.{word}.{name}", turned(np.array(line)) + [0, out * 0.5, 0], 1.8, "metal", columns=6)
		m.cap("airframe", f"camera.notch.{word}", turned(np.array([low, back, rim[3], rim[4]])), "gap", (hub[0], middle, 540), middle=turned([2000, -152, 588]))     # the dark hollow behind it (ex-FR30GE, ex-IN028a)
		swell = lambda f: np.column_stack([hub[0] + (side[:, 0] - hub[0]) * f, side[:, 1] * f * f - 190 * (1 - f * f), hub[1] + (side[:, 2] - hub[1]) * f])
		m.loft("airframe", f"camera.side.{word}", np.array([turned(swell(f)) for f in (0.25, 0.5, 0.75, 1.0)]), "paint", closed=True, inside=(hub[0], middle, hub[1]))
	# The fairing over the skin's cut outboard of it: up from the drum's front corner, level along its side, and down past a sharp crest
	# to a straight edge, its aft end lost in the skin before the windscreen's joint (ex-FRosf, ex-FR118IS, ex-FR118GLc, ex-FR24a)
	inner = np.array([[1800, 508], [1822, 524], [1852, 540], [1885, 558], [1905, 568], [1930, 571], [1966, 572], [1988, 574], [2005, 580], [2035, 580], [2062, 580]], float)
	crest = np.array([[1820, -218, 0], [1826, -219, 494], [1860, -219, 532], [1890, -219, 558], [1896, -220, 561], [1915, -225, 551], [1952, -231, 540], [1981, -236, 536], [2010, -242, 0]], float)
	crest[[0, -1], 2] = [skin(s, y) + 1 for s, y in crest[[0, -1], :2]]
	base = lambda s: np.where(s < 1820, -170 - 48 * (s - 1802) / 18, -218 - 30 * (s - 1820) / 239)
	top, face = [], []
	for s in np.unique(np.concatenate([np.linspace(1802, 1820, 4), np.linspace(1820, 2062, 25), [1826, 1890, 1896, 1915, 2010]])):
		foot = float(base(min(s, 2010))) + 55 * max(s - 2010, 0) / 52
		ridge = np.array([s, foot, skin(s, foot) + 1.0]) if s <= 1820 or s >= 2010 else np.array([s, np.interp(s, crest[:, 0], crest[:, 1]), np.interp(s, crest[:, 0], crest[:, 2])])
		ridge[2] = max(ridge[2], skin(s, ridge[1]) + 1.0) if s < 2010 else skin(s, foot) - 2.5     # past the corner it runs out into the skin
		sunk = 3.5 * float(A.ease(np.array([s]), 2010, 2045)[0])
		height = max(float(np.interp(s, *inner.T)), skin(s, 166) + 0.5) - sunk
		lost = float(A.ease(np.array([s]), 1990, 2035)[0])
		start = np.array([s, -166.0, height])
		under = np.array([s, -125.0, height + (skin(s, 125) - 6 - height) * lost])
		steps_ = [start + (ridge - start) * k for k in (0.25, 0.5, 0.75)]
		for q in steps_:
			q[2] = max(q[2], skin(s, q[1]) + 0.6 - sunk)
		top.append([under, start, *steps_, ridge])
		low_ = np.array([s, foot, skin(s, foot) - 0.5])
		if s <= 2010:
			face.append([ridge, (ridge + low_) / 2 + [0, -0.8, 0], low_, low_ + [0, 4, -9]])
	m.loft("airframe", "camera.fairing", np.array(top), "paint", inside=(1930, -190, 300))
	m.loft("airframe", "camera.fairing.face", np.array(face), "paint", inside=(1930, -190, 440))
	line = crest[1:-1] + [0, -0.4, 0.3]
	m.tube("airframe", "camera.fairing.joint", line, 1.3, "gap", columns=6)


def steps(a, b, step):
	return np.linspace(a, b, max(2, int(np.ceil(abs(b - a) / step)) + 1))


def blade(m, node):
	# The second blade under the nose, which rides on the wheel's door; the French jets carry theirs further aft on it (solved with the first, in aerials)
	keel = lambda s: float(A.KEEL(float(s)))
	fin(m, node, "blade.belly", [(3249, 0, keel(3249) + 8), (3357, 0, keel(3357) + 8), (3333, 0, -556), (3254, 0, -553)], OUT, 22, "paint")


def aerials(m, skin):
	# Blades on the middle line, and the vanes and plates on the nose
	fin(m, "airframe", "blade.spine", [(7200, 0, 1008), (7473, 0, 995), (7650, 0, 1294), (7537, 0, 1304)], OUT, 26, "paint")
	flat = [(7631 + 56 * np.cos(t), 30 * np.sin(t), A.CROWN(7631 + 56 * np.cos(t))) for t in np.linspace(0, 2 * np.pi, 25)[:-1]]
	mound(m, "airframe", "dome.spine", np.array(flat, float), (0, 0, 1), 11, "paint")
	keel = lambda s: float(A.KEEL(float(s)))
	# the blades under the nose, solved on the middle line from ex-IN8468424, ex-IN028a and ex-IN028b to 10 mm; the second is on the wheel's door (blade)
	fin(m, "airframe", "blade.chin", [(2474, 0, keel(2474) + 12), (2548, 0, keel(2548) + 12), (2547, 0, -380), (2502, 0, -380)], OUT, 14, "aerial")
	for side, word in SIDES:
		# the black aerial box ahead of the foreplane's root, bevelled, and the pale fairing behind it (ex-IN8468424, ex-FR118GLc)
		rows = []
		for s, k in ((4896, 0.80), (4912, 1.0), (5118, 1.0), (5140, 0.88)):
			inner = 1000.0
			rows.append([[s, inner, 512 - 52], [s, 1150 + 36 * k, 512 - 52 * k], [s, 1188 * (0.985 + 0.015 * k), 512 - 34 * k], [s, 1188 * (0.985 + 0.015 * k), 512 + 34 * k], [s, 1150 + 26 * k, 512 + 52 * k], [s, inner, 512 + 52]])
		rows = np.array(rows) * [1, side, 1]
		m.loft("airframe", f"aerial.box.{word}", rows, "aerial", inside=(5020, side * 1050, 512), smooth=False)
		for k in (0, -1):
			m.cap("airframe", f"aerial.box.{word}.{k}", rows[k], "aerial", (5020, side * 1100, 512))
		tail = np.array([[[s, 1000, 512 - 46], [s, y - 14, 512 - 44], [s, y, 512 - 24], [s, y, 512 + 24], [s, y - 14, 512 + 44], [s, 1000, 512 + 46]] for s, y in ((5141, 1180), (5300, 1172), (5520, 1150), (5800, 1090))]) * [1, side, 1]
		m.loft("airframe", f"aerial.fairing.{word}", tail, "paint", inside=(5400, side * 1040, 512))
		m.cap("airframe", f"aerial.fairing.{word}.aft", tail[-1], "paint", (5400, side * 1040, 512))
		plate(m, side, word)
		vane(m, side, word)


def vane(m, side, word):
	# The two airflow vanes on each side of the nose, each a swept plate behind a thick front edge, turning on its base: drooped on
	# the ground, along the air in flight, as drawn. Both ends of each solved from ex-IN8468424, ex-IN028a and ex-FR113IW, all in flight
	for k, (s, v, turn) in enumerate(A.FACTS["layout"]["vanes"]["at"]):
		at, along, across, out = frame("fore", s, v, side)
		along = np.array([1.0, 0, 0]) - out * out[0]
		along /= np.linalg.norm(along)
		up = np.cross(out, along) * side
		along = along * math.cos(math.radians(turn)) + up * math.sin(math.radians(turn))
		put = lambda a, h: at + along * a + out * h
		m.tube("airframe", f"airflow.base.{word}", [put(0, -4), put(0, 3), put(0, 5)], [23, 23, 20], "metal", columns=20, copy=k)
		fin(m, "airframe", f"airflow.plate.{word}", [put(-84, 5), put(81, 5), put(98, 60), put(92, 60)], np.cross(along, out), 7, "paint", 0.8, copy=k)
		m.tube("airframe", f"airflow.edge.{word}", [put(-90, 4), put(-60, 14), put(96, 62), put(112, 67)], [2.5, 5, 6, 6], "metal", columns=10, copy=k)


def plate(m, side, word):
	# The jammer's aerial on each intake's flank: a bolted black plate looking ahead and outboard, its fairing drawn down to a point aft
	shape = A.FACTS["layout"]["plate"]
	mirror = np.array([1, side, 1])

	def skin(s, z):     # the cowl's side at a height, starboard
		ring = (A.cowl(np.array([float(s)])) if s < A.JOIN else A.aft(np.array([float(s)]))[1])[0]
		low = ring[(ring[:, 2] < 60) & (ring[:, 1] > 500)]
		low = low[np.argsort(low[:, 2])]
		return float(np.interp(z, low[:, 2], low[:, 1]))

	def bent(corner, before, after, reach):     # a corner turned round
		a, b = (corner + (q - corner) / np.linalg.norm(q - corner) * reach for q in (before, after))
		return [a, (a + b) / 4 + corner / 2, b]

	tip, left, right, under, heel_ = (np.array(shape["corners"][k], float) for k in ("tip", "top_inner", "top_outer", "bottom_outer", "bottom_inner"))
	ring = lambda tip, left, right, under, heel, reach: np.array([tip, left, *bent(right, left, under, reach), *bent(under, right, heel, reach), heel])
	sunk_ = lambda s, z, deep=22: np.array([s, skin(s, z) - deep, z])
	front = ring(tip, left, right, under, heel_, 20)
	rows = [front]
	top, bottom = (A.curved([[*map(float, q)] for q in line]) for line in ([right, *shape["top"]], [under, *shape["bottom"]]))
	for t, s in ((0.35, 5460.0), (0.7, 5560.0), (1, 5661.0), (1, 5780.0), (1, 5895.0), (1, 6000.0), (1, 6080.0)):
		(y0, z0), (y1, z1) = top(np.array(s)), bottom(np.array(s))
		back = lambda p: p[0] + (s - p[0]) * t     # the plate's inner edge leans, the seams aft stand square
		rows.append(ring(sunk_(back(tip), (z0 + z1) / 2), sunk_(back(left), z0), np.array([s, y0, z0]), np.array([s, y1, z1]), sunk_(back(heel_), z1), 20 if s < 5900 else 9))
	end = np.array(shape["tail"], float)
	rows.append(np.tile(end - [0, 14, 0], (len(front), 1)) + (rows[-1] - rows[-1].mean(0)) * [0, 0.05, 0.05])
	rows = np.array(rows) * mirror
	inside = np.array([5600, side * 980, -380.0])
	m.loft("airframe", f"plate.side.{word}", rows, "paint", closed=True, inside=inside)
	front = front * mirror
	hub = front.mean(0)
	way = np.cross(right - left, heel_ - left)
	way = way / np.linalg.norm(way) * np.sign(-way[0]) * mirror     # ahead and outboard
	drawn_in = lambda d: hub + (front - hub) * (1 - d / np.linalg.norm(front - hub, axis=1))[:, None]
	inner = drawn_in(11)
	m.loft("airframe", f"plate.frame.{word}", np.array([front, inner]), "paint", facing=way, closed=True, smooth=False)
	m.loft("airframe", f"plate.edge.{word}", np.array([inner, inner - way * 3]), "gap", closed=True, inside=hub, inward=True, smooth=False)
	m.cap("airframe", f"plate.{word}", inner - way * 3, "black", hub - way * 50)
	line = drawn_in(23)
	line = np.vstack([line, line[:1]])
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	bolts = [np.array([np.interp(d, step, line[:, k]) for k in range(3)]) for d in np.linspace(0, step[-1], 17)[:-1]]
	bolts += [hub + (front[k] - hub) * q for k, q in ((1, 0.35), (3, 0.40), (6, 0.42), (8, 0.38))]
	u = np.cross(way, [0, 0, 1.0])
	u /= np.linalg.norm(u)
	v = np.cross(way, u)
	for k, b in enumerate(bolts):
		m.cap("airframe", f"plate.bolt.{word}", np.array([b - way * 1.6 + (u * np.cos(t) + v * np.sin(t)) * 4.2 for t in np.linspace(0, 2 * np.pi, 7)[:-1]]), "steel", hub - way * 50, copy=k)
	for k in (3, 5):     # the seams round the fairing, and the drain ahead of them
		hoop = rows[k][1:]
		out = hoop - rows[k].mean(0)
		out[:, 0] = 0
		hoop = hoop + out / np.linalg.norm(out, axis=1, keepdims=True) * 0.8
		m.loft("airframe", f"plate.seam.{word}", np.array([hoop - [1.8, 0, 0], hoop + [1.8, 0, 0]]), "gap", inside=rows[k].mean(0), copy=k)
	y, z = (top(np.array(5480.0)) + bottom(np.array(5480.0))) / 2
	m.cap("airframe", f"plate.drain.{word}", np.array([[5480 + 7 * np.cos(t), side * (y + 1.5), z + 30 + 7 * np.sin(t)] for t in np.linspace(0, 2 * np.pi, 11)[:-1]]), "dark", (5480, 0, z))


def outlet(m):
	# The air outlet under the port rear side with the plate that shields it, and the round vents near it, one a side
	shape = A.FACTS["layout"]["outlet"]

	def skin(s, y):     # the lower skin's height
		ring = A.aft(np.array([float(s)]))[1][0]
		ring = ring[np.argsort(-ring[:, 1])]
		return float(np.interp(-abs(y), -ring[:, 1], ring[:, 2]))

	(fore, front), (aft, back) = shape["outer"]
	thick = shape["thick"]
	corner = lambda s: front + (back - front) * (s - fore) / (aft - fore)
	deep = lambda s: np.interp(s, [fore, aft], shape["deep"])
	plan = [(fore + 16, 0), (fore + 4, -4), (fore, -thick / 2), (fore + 4, 4 - thick), (fore + 16, -thick), (aft, -thick), (aft, 0)]     # its section, round ahead
	row = lambda t: np.array([[s, -(corner(s) + y), skin(s, corner(s)) + 14 - (14 + deep(s)) * t] for s, y in plan])
	rows = np.array([row(0), row(1)])
	inside = rows.mean((0, 1))
	m.loft("airframe", "outlet.plate", rows, "paint", closed=True, inside=inside, smooth=False)
	m.cap("airframe", "outlet.plate.foot", rows[1], "paint", inside)

	def round_(s, y, long, wide, drop):     # an oval laid on the skin
		z, along, slope = skin(s, y), (skin(s + 40, y) - skin(s - 40, y)) / 80, (skin(s, y + 20) - skin(s, y - 20)) / 40
		return np.array([[s + long * np.cos(t), y + wide * np.sin(t), z + along * long * np.cos(t) + slope * wide * np.sin(t) - drop] for t in np.linspace(0, 2 * np.pi, 25)[:-1]])

	for k, (s, y, long, wide, lip, finish) in enumerate(shape["vents"]):
		up = (s, y, skin(s, y) + 100)
		ring = lambda cut, drop: round_(s, y, long / 2 - cut, wide / 2 - cut, drop)
		m.loft("airframe", "vent.rim", np.array([ring(0, -6), ring(0, 3), ring(2, 4.5)]), finish, closed=True, inside=up, copy=k)
		m.loft("airframe", "vent.face", np.array([ring(2, 4.5), ring(lip, 4.5)]), finish, closed=True, facing=(0, 0, -1), smooth=False, copy=k)
		m.loft("airframe", "vent.bore", np.array([ring(lip, 4.5), ring(lip, 1)]), "dark", closed=True, inside=(s, y, skin(s, y) - 2), inward=True, smooth=False, copy=k)
		m.cap("airframe", "vent.floor", ring(lip, 1), "dark", up, copy=k)


def gun(m):
	# The 30 mm gun in the starboard intake's flank: its closed round nose lying in a trough scooped ahead of it, the hood
	# its spent cases leave by behind and below, square and open aft, and the flush intake behind that (measured in
	# ex-INcockpit, ex-FR130 and ex-FR4FLb together, to 5-15 mm; its rear from ex-INRB005)
	flat = lambda pts: np.array([place("low", s, v) for s, v in pts])
	at, along, across, out = frame("low", 6000, 118)
	lay = lambda q: np.stack([(np.asarray(q) - at) @ along, (np.asarray(q) - at) @ across], -1)
	# the trough
	mouth = [(5752, 60), (5746, 90), (5752, 117), (5861, 147), (5995, 173), (6090, 188), (6180, 200), (6236, 206), (6236, 104), (6180, 94), (6100, 83), (6014, 74), (5900, 62), (5800, 57)]
	piece = mesh.cut(m.part("airframe"), lay(flat(mouth)), lay, lambda f, n, c: f == "paint" and np.linalg.norm(c - at) < 420 and n @ out > 0.25)
	edge = max(mesh.rim(piece), key=len)
	keys = np.array([(5746, 88, 0), (5764, 89, 3), (5800, 91, 9), (5900, 100, 23), (6000, 110, 36), (6100, 127, 48), (6236, 150, 58)], float)
	s = np.clip(edge[:, 0], 5764, 6236)
	line = np.linspace(5764, 6236, 44)
	low = np.array([frame("low", a, np.interp(a, keys[:, 0], keys[:, 1])) for a in line])
	low = low[:, 0] - low[:, 3] * np.interp(line, keys[:, 0], keys[:, 2])[:, None]
	low = np.stack([np.interp(s, line, low[:, k]) for k in range(3)], -1)
	rows = []
	for t in (0, 0.04, 0.12, 0.25, 0.42, 0.62, 0.82, 1.0):
		straight = edge + (low - edge) * t
		rows.append(straight + ((low - edge) @ out * (np.sqrt(1 - (1 - t) ** 2) - t))[:, None] * out)
	m.loft("airframe", "gun.trough", np.array(rows), "paint", closed=True, facing=out)
	# the nose, its joint, the collar and the body running out into the skin
	keys = np.array([(5998, 1200, -26), (6030, 1203, -32), (6060, 1208, -39), (6120, 1226, -52), (6180, 1248, -63), (6240, 1270, -72)], float)
	turn = np.linspace(0, 2 * np.pi, 36, endpoint=False)
	hoop = lambda s, y, z, r: np.stack([np.full(len(turn), float(s)), y + r * np.cos(turn), z + r * np.sin(turn)], -1)
	path = A.curved(keys)
	nose = [hoop(a, *path(a), r) for a, r in ((6128 - 130 * np.cos(b), 55.5 * np.sin(b)) for b in np.linspace(0.12, np.pi / 2, 12))]
	nose += [hoop(a, *path(a), 55.8) for a in (6150, 6180, 6210, 6239)]
	m.loft("airframe", "gun.nose", np.array(nose), "paint", closed=True)
	m.cap("airframe", "gun.nose.tip", nose[0], "paint", nose[4].mean(0), smooth=True)
	joint = [nose[-1], hoop(6239.5, 1270, -72, 52), hoop(6242, 1270.5, -72.2, 52), hoop(6242.5, 1270.5, -72.2, 56)]
	m.loft("airframe", "gun.joint", np.array(joint), "gap", closed=True, smooth=False)
	body = [joint[-1]]
	for a, v, proud in ((6280, 153, 46), (6320, 157, 42), (6360, 163, 37.5), (6400, 169, 32.5), (6440, 175, 27), (6480, 180, 21.5), (6520, 184, 16), (6560, 187, 11), (6600, 189, 6.5), (6640, 190, 2.5), (6680, 191, -1), (6720, 192, -5)):
		p, _, _, o = frame("low", a, v)
		p = p + o * (proud - 56)
		body.append(hoop(a, p[1], p[2], 56))
	m.loft("airframe", "gun.body", np.array(body), "paint", closed=True)
	p, _, _, o = frame("low", 6060, 112)
	hit = np.array([6060, 1208, -39]) + np.array([0, 1, -0.12]) / np.linalg.norm([1, 0.12]) * 44
	lean = np.array([-0.42, 0.9, -0.11]) / np.linalg.norm([0.42, 0.9, 0.11])
	u = np.cross(lean, UP) / np.linalg.norm(np.cross(lean, UP))
	m.cap("airframe", "gun.hole", np.array([hit + lean * 5 + 6.5 * (np.cos(b) * u + np.sin(b) * np.cross(lean, u)) for b in turn[::3]]), "dark", hit - lean * 100)
	# the hood: its flat outer face, its ridge and its round underside, from the skin at its fore end to its open rear
	keys = np.array([     # s; v of its head and its foot on the skin; the ridge's y and z; how far each face bows
		(6390, 232, 238, 0, 0, 0, 0), (6430, 218, 257, 1268, -154, 1, 1), (6470, 207, 279, 1272, -166, 2, 3), (6514, 197, 303, 1277, -181, 4, 5), (6552, 191, 330, 1284, -190, 6, 9), (6590, 189, 357, 1293, -195, 7, 15),
		(6640, 190, 378, 1308, -201, 8, 20), (6681, 193, 387, 1320, -205, 8, 23), (6740, 200, 397, 1339, -210, 8, 25), (6800, 208, 403, 1355, -214, 8, 26)], float)
	t = np.linspace(0, 1, 9)[:, None]
	outer, under = [], []
	for a, head, foot, y, z, bow, round_ in keys:
		(h, _, _, up), (f, _, _, down), o = frame("low", a, head), frame("low", a, foot), frame("low", a, (head + foot) / 2)[3]
		r = np.array([a, y, z]) if y else place("low", a, 235)
		for rows, b, c, deep in ((outer, h - up * 3, r, bow), (under, r, f - down * 6, round_)):
			bulge = np.array([0, b[2] - c[2], c[1] - b[1]]) / np.linalg.norm(c - b)
			rows.append(b + (c - b) * t + bulge * np.sign(bulge @ o) * deep * np.sin(np.pi * t))
	fine = np.concatenate([np.linspace(6390, 6590, 11), np.linspace(6620, 6800, 7)])
	outer, under = (np.stack([[A.curved(np.column_stack([keys[:, 0], np.array(rows)[:, j]]))(a) for j in range(9)] for a in fine]) for rows in (outer, under))
	m.loft("airframe", "gun.hood.outer", outer, "paint", facing=frame("low", 6650, 240)[3])
	m.loft("airframe", "gun.hood.under", under, "paint", facing=frame("low", 6650, 360)[3])
	end = np.vstack([outer[-1], under[-1][1:]])
	centre = end.mean(0)
	rim = np.array([centre + (end - centre) * k for k in (1.0, 0.94)])
	m.loft("airframe", "gun.hood.rim", rim, "paint", facing=(1, 0, 0), smooth=False)
	deep = np.vstack([outer[-3], under[-3][1:]])     # 60 mm in, within the hood's own section there
	deep = deep.mean(0) + (deep - deep.mean(0)) * 0.8
	m.loft("airframe", "gun.hood.inside", np.array([rim[1], deep]), "dark", closed=True, inside=centre - [50, 0, 0], inward=True, smooth=False)
	m.cap("airframe", "gun.hood.back", deep, "dark", centre - [400, 0, 0])
	# the flush intake behind it: a ramp from its point down to a dark mouth
	corners = [(6845, 335), (6962, 318), (6967, 349), (6970, 380)]
	at, along, across, out = frame("low", 6930, 347)
	lay = lambda q: np.stack([(np.asarray(q) - at) @ along, (np.asarray(q) - at) @ across], -1)
	piece = mesh.cut(m.part("airframe"), lay(flat(corners)), lay, lambda f, n, c: f == "paint" and np.linalg.norm(c - at) < 260 and n @ out > 0.25)
	edge = max(mesh.rim(piece), key=len)
	floor = edge - out * np.interp(edge[:, 0], [6845, 6965], [1.0, 32.0])[:, None]
	m.loft("airframe", "gun.intake.walls", np.array([edge, floor]), "paint", closed=True, inside=edge.mean(0), inward=True, smooth=False)
	m.cap("airframe", "gun.intake.floor", floor, "paint", floor.mean(0) - out * 100)
	back = flat([(6959.5, 321.5), (6966.5, 377.5)])
	m.cap("airframe", "gun.intake.mouth", np.array([back[0] - out * 2, back[1] - out * 2, back[1] - out * 31, back[0] - out * 31]), "dark", back.mean(0) + along * 100)


def covers(m):
	# What opens under the engines (layout.covers): both engines wear the same covers, so the two sides are copies and not mirror images
	lay = A.FACTS["layout"]["covers"]
	turn = np.linspace(0, 2 * np.pi, 24, endpoint=False)
	plan = lambda q: np.asarray(q, float)[..., :2]

	def opening(name, outline, deep, walls, floor):
		outline = np.asarray(outline, float)
		(s0, y0), (s1, y1) = outline.min(0) - 60, outline.max(0) + 60
		near = lambda f, n, c: f == "paint" and n[2] < -0.3 and s0 < c[0] < s1 and y0 < c[1] < y1
		sunk(m, "airframe", name, outline, plan, near, lambda q: q + np.column_stack([np.zeros((len(q), 2)), deep(q)]), walls, floor)

	for k, (s, y) in enumerate(lay["drains"]["at"]):
		r = lay["drains"]["radius"]
		opening(f"drain.{k}", [(s + r * np.cos(t), y + r * np.sin(t)) for t in turn], lambda q: np.full(len(q), 75.0), "gap", "dark")
	for k, (s, y) in enumerate(lay["taps"]["at"]):
		r = lay["taps"]["radius"]
		opening(f"tap.{k}", [(s + r * np.cos(t), y + r * np.sin(t)) for t in turn], lambda q: np.full(len(q), 22.0), "gap", "gap")
		top = float(Skin(m, ["airframe"], finishes=("paint",)).meet(np.array([[s, y + r + 12, -1500.0]]), (0, 0, 1))[0][0, 2])
		m.tube("airframe", "tap.pipe", [(s - 4, y - 6, top + 26), (s - 2, y - 3, top + 8), (s + 8, y + 4, top + 1), (s + 20, y + 10, top + 3)], [9, 9, 8, 7], "steel", columns=10, copy=k)
	for k, (s0, s1, y, half) in enumerate(lay["inlets"]):
		opening(f"inlet.{k}", [(s0, y), (s1, y - half), (s1, y + half)], lambda q: 1.5 + 40 * np.clip((q[:, 0] - s0) / (s1 - s0), 0, 1) ** 1.3, "gap", "dark")
	for k, outline in enumerate(lay["scoops"]):
		y = np.array(outline)[:, 1]
		opening(f"scoop.{k}", outline, lambda q: 9 + 42 * (q[:, 1] - y.min()) / np.ptp(y), "gap", "paint")


def openings(m):
	# Windows, vents and louvres: cut last, once all that lies on the skin is there
	for side, word in SIDES:
		well(m, f"window.{word}", "fore", [(3368, 452), (3424, 450), (3426, 500), (3370, 502)], 16, "metal", "sensor", side)
		# the pair of air openings behind the canopy, the strut between them, and the louvre aft (ex-IN8468424 and ex-IN028a, 25 apart along the spine)
		well(m, f"spine.intake.fore.{word}", "spine", [(6198, 8), (6330, 8), (6312, 171), (6198, 173)], 90, "duct", "duct", side, way=(0, 0, 1))     # straight down, or the two meet under the middle
		well(m, f"spine.intake.aft.{word}", "spine", [(6354, 8), (6502, 8), (6460, 166), (6334, 171)], 90, "duct", "duct", side, way=(0, 0, 1))
		well(m, f"spine.slats.{word}", "spine", [(6532, 12), (6666, 10), (6656, 197), (6532, 288)], 40, "paint", "dark", side, slats=6, turn=0.6, copy=1)
		for i, (a, b, c, d, n) in enumerate(((10056, 10244, 284, 348, 7), (10486, 10744, 206, 364, 10), (10826, 10944, 266, 354, 5))):
			well(m, f"spine.louvre.{word}.{i}", "spine", [(a, c), (b, c), (b, d), (a, d)], 26, "paint", "dark", side, slats=n, copy=2 + i)
		well(m, f"vent.{word}", "up", [(9934, 1094), (10046, 1094), (10046, 1186), (9934, 1186)], 40, "paint", "dark", side, slats=5, copy=6)
		for i in range(6):     # the louvre in each flank and the slot under it (ex-FR4FLb, ex-FR4GH, ex-FR4IRa)
			b = 7544 + 30 * i
			well(m, f"flank.louvre.{word}.{i}", "low", [(b, 272 + 2 * i), (b + 11, 273 + 2 * i), (b + 37, 424), (b + 26, 423)], 16, "paint", "dark", side)
		well(m, f"flank.slot.{word}", "low", [(7566, 488), (7752, 484), (7752, 506), (7576, 503)], 24, "paint", "dark", side)
		well(m, f"outlet.{word}", "low", [(5992, 604), (6178, 630), (6178, 1000), (5992, 996)], 120, "paint", "dark", side, copy=11)
	dispensers(m)
	covers(m)
	fin_louvres(m)
	round_ = lambda s, v, a, b, n=20: [(s + a * np.cos(t), v + b * np.sin(t)) for t in np.linspace(0, 2 * np.pi, n, endpoint=False)]
	for side, word in SIDES:
		well(m, f"exhaust.{word}", "spine", round_(11296, 256, 136, 130), 90, "metal", "dark", side)


def fin_louvres(m):
	# The two louvres in the fin's root on each side: slots leaning with the fin, the rear ones crossed by a rib
	for side, word in SIDES:
		out = np.array([0, side, 0.0])
		lay = lambda q: np.asarray(q)[..., [0, 2]]
		for k, group in enumerate(A.FACTS["layout"]["fin_louvres"]["groups"]):
			(a, low), (b, low_) = group["foot"]
			(c, high), (d, high_) = group["head"]
			count, wide, deep = group["slots"], group["wide"], group["deep"]
			for i in range(count):
				t = i / (count - 1)
				s0, z0, s1, z1 = a + (b - wide - a) * t, low + (low_ - low) * t, c + (d - wide - c) * t, high + (high_ - high) * t
				spans = [(0, 1)] if not group["rib"] else [(0, 0.5 - group["rib"] / 2 / (z1 - z0)), (0.5 + group["rib"] / 2 / (z1 - z0), 1)]
				for n, (p, q) in enumerate(spans):
					at = lambda u: (s0 + (s1 - s0) * u, z0 + (z1 - z0) * u)
					line = np.array([at(p), (at(p)[0] + wide, at(p)[1]), (at(q)[0] + wide, at(q)[1]), at(q)])
					middle = line.mean(0)
					sunk(m, "airframe", f"fin.louvre.{word}.{k}.{i}.{n}", line, lay, lambda f, n_, c_: f == "paint" and np.hypot(c_[0] - middle[0], c_[2] - middle[1]) < 1200 and n_ @ out > 0.6 and abs(c_[1]) < 130,
						lambda r: r - out * deep, "paint", "dark")


def dispensers(m):
	# The decoy dispensers over each wing root: blue caps a little down in their shelf's windows, and the white mark behind them (ex-IN028a, ex-IN8468424)
	import exterior
	shape = exterior.DISPENSER
	wide = lambda s: np.linalg.norm(exterior.on_shelf(s, 1.0) - exterior.on_shelf(s, 0.0))
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		for i, (a, b) in enumerate(shape["windows"]):
			lay = lambda s, x: exterior.on_shelf(s, np.asarray(x, float) / wide((a + b) / 2)) * mirror
			first, last = shape["across"]
			p = lay([a, b, b, a], [first, first, last, last])
			at = p.mean(0)
			along = (p[1] + p[2] - p[0] - p[3]) / np.linalg.norm(p[1] + p[2] - p[0] - p[3])
			across = p[3] - p[0]
			across -= along * (across @ along)
			across /= np.linalg.norm(across)
			out = np.cross(along, across)
			out *= np.sign(out[2])
			flat = lambda q: np.stack([(np.asarray(q) - at) @ along, (np.asarray(q) - at) @ across], -1)
			sunk(m, "airframe", f"dispenser.{word}.{i}", flat(p), flat, lambda f, n, c: f == "paint" and np.linalg.norm(c - at) < 320 and n @ out > 0.6, lambda q: q - out * ((q - at) @ out + 15)[:, None], "aerial", "blue")
			spot = lambda s, x: at + along * (s - (a + b) / 2) + across * (x - (first + last) / 2) - out * 15
			long, high = b - a, last - first
			for k, (s0, s1, x, h) in enumerate(((0.46, 0.90, 0.34, 0.13), (0.40, 0.90, 0.68, 0.13), (0.30, 0.42, 0.10, 0.09))):     # the ribs in the cap's rear half, and a catch
				q = [[spot(a + long * u, first + high * (x + h * w)) + out * 1.6 for u in (s0, s1)] for w in (-0.5, 0.5)]
				m.loft("airframe", f"dispenser.{word}.{i}.rib", np.array(q), "dark", facing=out, copy=10 * i + k)
			m.loft("airframe", f"dispenser.{word}.{i}.end", np.array([[spot(b - w, x) + out * lift for x in (first + 1, last - 1)] for w, lift in ((14, 2), (14, 11), (0.5, 11))]), "primer", inside=spot(b - 5, (first + last) / 2) - out * 30, smooth=False)
		for i, (s, v) in enumerate(shape["mark"]):
			n = np.linspace(-1, 1, 11)
			high = 28 / wide(s) * np.sqrt(np.clip(1 - n**2, 0.02, 1))
			rows = np.array([exterior.on_shelf(s + 34 * n, v + w * high) for w in (-1, 0, 1)])
			m.loft("airframe", f"dispenser.{word}.mark", (rows + [0, 1.3, 1.6]) * mirror, "helmet", facing=np.array([0, 0.6, 0.8]) * mirror, copy=i)
		(a, u), (b, w) = shape["mark"]
		middle, t = (a + b) / 2 - 2, np.linspace(-1, 1, 7)
		rows = np.array([exterior.on_shelf(middle + 26 * t + q * 3.0, (u + w) / 2 + 0.19 * t - q * 0.012) for q in (-1, 1)])
		m.loft("airframe", f"dispenser.{word}.mark", (rows + [0, 1.9, 2.3]) * mirror, "black", facing=np.array([0, 0.6, 0.8]) * mirror, copy=2)


def strip_line(where, long, wide, radius):
	# A rounded box about a formation light's middle, in its sheet's own places
	lay = A.FACTS["layout"]["strips"][where]
	along = np.array(lay["way"], float) / np.linalg.norm(lay["way"])
	box = np.array(drawing.box(-long / 2, long / 2, -wide / 2, wide / 2, radius))
	return np.array(lay["middle"]) + box[:, :1] * along + box[:, 1:] * [-along[1], along[0]]


def strips(m):
	# The formation lights' strips, lit at night: the same part on the nose, the rear body and the fin, its bolted frame painted (paint.py)
	lay = A.FACTS["layout"]["strips"]
	long, wide, radius = lay["light"]
	for side, word in SIDES:
		for where, sheet in (("fore", "fore"), ("aft", "up"), ("fin", None)):
			along = np.array(lay[where]["way"], float) / np.linalg.norm(lay[where]["way"])
			turn = np.linspace(0, np.pi / 2, 5)
			rows = []
			for w in np.concatenate([-wide / 2 + radius * (1 - np.cos(turn)), wide / 2 - radius * (1 - np.cos(turn[::-1]))]):
				over = max(abs(w) - (wide / 2 - radius), 0)
				half = long / 2 - radius + np.sqrt(max(radius ** 2 - over ** 2, 0))
				u = np.concatenate([[-half], np.linspace(-long / 2 + radius, long / 2 - radius, 9), [half]])
				q = np.array(lay[where]["middle"]) + u[:, None] * along + w * np.array([-along[1], along[0]])
				rows.append(place(sheet, q[:, 0], q[:, 1], side) if sheet else [A.fin(np.array(z), np.array((s - A.FIN_LEADING(z)) / (A.FIN_TRAILING(z) - A.FIN_LEADING(z))), side) for s, z in q])
			way = frame(sheet, *lay[where]["middle"], side)[3] if sheet else np.array([0.0, side, 0.0])
			m.loft("airframe", f"strip.{where}.{word}", np.array(rows) + way * 2, "strip", facing=way)


# --- wing ------------------------------------------------------------------------
def pod(m, node, name, line, half, deep, finish, side, first=None, last=None):
	# A keel hanging under the wing along a line of (aft, out, up) places, its half width and depth at each: near flat sides round a full bottom
	rows = []
	turn = np.linspace(0, np.pi, 21)
	full = lambda v: np.sign(v) * np.abs(v) ** 0.87
	for p, w, d in zip(line, half, deep):
		rows.append([[p[0], p[1] - w * full(np.cos(a)), p[2] - (d + 10) * full(np.sin(a))] for a in turn])
	rows = np.array(rows) * [1, side, 1]
	m.loft(node, name, rows, finish, inside=np.asarray(line).mean(0) * [1, side, 1] + [0, 0, 40])
	for k, other in ((0, first), (-1, last)):
		if other:
			m.cap(node, f"{name}.{k}", rows[k], other, rows.mean((0, 1)))


def wing(m):
	# The outer elevon's jack under each wing: its fairing's front on the wing, its rear on the elevon
	shape = A.FACTS["layout"]["jack"]
	line, out = A.curved(shape["line"]), shape["out"]
	under = lambda s: np.array([s, out, float(A.wing_at(s, out, -1)) + 10])
	for side, word in SIDES:
		for node, name, s, first, last in (
			(f"wing_outer_{word}", f"jack.{word}", np.concatenate([[10170, 10182, 10205, 10240], steps(10290, 11780, 75)]), "paint", "dark"),
			(f"elevon_outer_{word}", f"jack.aft.{word}", steps(11796, 12470, 75), "dark", "paint"),
		):
			half, deep = np.array([line(float(x)) for x in s]).T
			pod(m, node, name, [under(x) for x in s], half, deep, "paint", side, first, last)
		# lights in the leading edge's root: a frosted one below, as bright as the skin when unlit (ex-FR24a, ex-FR30GE), and red to port or green to starboard outboard of it (ex-FR24b, ex-FR4GX)
		for name, y0, y1, finish in (("landing", 1722, 1858, "lens"), ("position", 1905, 2046, "green" if side > 0 else "red")):
			rows = []
			for y in np.linspace(y0, y1, 7):
				k = np.array([0.026, 0.017, 0.010, 0.0045, 0.001])
				edge = np.vstack([A.wing(np.array(y), k, 1), A.wing(np.array(y), np.array([0.0]), 1), A.wing(np.array(y), k[::-1], -1)])
				rows.append(edge + [-2.5, 0, 0])
			m.loft(f"wing_{word}", f"light.{name}.{word}", np.array(rows) * [1, side, 1], finish, inside=(9000, side * 1900, 0))


# --- tail ------------------------------------------------------------------------
def stern(m):
	# What stands round the nozzles: the fairings beside them with their twin tubes, the stepped plates under the box, the dark plates on the box's flanks (ex-IN028b, ex-IN8468424, ex-FR4GX)
	last = A.sections(np.array([A.END]))[0]
	# the skin's end round the box's foot, in two steps down over the wall between the nozzles, clear of their petals open
	# (triangulated in ex-IN028a, ex-IN028b and ex-IN8468424)
	for i, (deep, line) in enumerate(((34, [(13530, 0, 556), (13530, 232, 528), (13640, 214, 509), (13895, 183, 456), (13927, 108, 526), (13927, 0, 545)]), (16, [(13870, 0, 520), (13870, 196, 446), (14116, 182, 426), (14150, 100, 490), (14150, 0, 512)]))):
		line = np.array(line, float)
		line = np.vstack([line, line[-2:0:-1] * [1, -1, 1]])
		rows = np.array([line, line - [0, 0, deep]])
		m.loft("airframe", f"stern.shelf.{i}", rows, "paint", closed=True, smooth=False)
		for k in (0, 1):
			m.cap("airframe", f"stern.shelf.{i}.{k}", rows[k], "paint", rows[1 - k].mean(0))
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		a, b = last[5], last[6]
		ring = lambda s, y0, y1, z0, z1, k=8: [[s, y0, z0 + k], [s, y0 + k, z0], [s, y1 - k, z0], [s, y1, z0 + k], [s, y1, z1 - k], [s, y1 - k, z1], [s, y0 + k, z1], [s, y0, z1 - k]]
		rows = np.array([ring(13560, 1030, max(a[0], b[0]) - 2, -150, -14), ring(13700, 1048, 1172, -148, -16), ring(13812, 1058, 1168, -144, -20)]) * mirror
		m.loft("airframe", f"stern.block.{word}", rows, lambda i, j: "paint" if i < 1 else "metal", closed=True, smooth=False)
		m.cap("airframe", f"stern.block.{word}.end", rows[-1], "metal", rows[0].mean(0))
		m.box("airframe", f"stern.socket.{word}", np.array([13822, 1113, -82]) * mirror, (14, 40, 54), "steel", bevel=6)
		for k, z in enumerate((-56.0, -108.0)):
			m.tube("airframe", f"stern.tube.{word}", [np.array([x, 1116, z]) * mirror for x in (13826, 13906, 13916, 13921)], [24, 24, 20, 12], "metal", columns=18, copy=k)
		# the plate on the box's flank
		levels = np.array([514, 525, 540, 560, 585, 610, 640, 668, 690, 712, 737.0])
		fore, aft = np.interp(levels, [500, 505, 610, 738], [14088, 14090, 14112, 14216]), np.interp(levels, [500, 560, 668, 738], [14436, 14428, 14398, 14216])
		grid = np.array([[(s, side * 900.0, z) for s in np.linspace(p, q, 9)] for z, p, q in zip(levels, fore, aft)])
		flank, _ = Skin(m, ["airframe"], finishes=("paint",)).meet(grid.reshape(-1, 3), (0, -side, 0))
		flank = flank.reshape(grid.shape)
		face = flank + [0, side * 9, 0]
		m.loft("airframe", f"stern.plate.{word}", face, "aerial", facing=(0, side, 0))
		round_ = lambda q: np.vstack([q[0], q[1:, -1], q[-1, ::-1][1:], q[1:-1, 0][::-1]])
		m.loft("airframe", f"stern.plate.{word}.edge", np.array([round_(face), round_(flank) - [0, side * 6, 0]]), "aerial", closed=True, smooth=False, inside=face.reshape(-1, 3).mean(0) - [0, side * 4, 0])


def top(m):
	# On the fin: the vane ahead of the block, the dark glass domes on its sides, the white light at its rear (ex-FR24b, ex-IN028a, ex-IN8468424)
	for side, word in SIDES:
		# its corners solved from ten photos, 5 to 15 mm, and the flange it is bolted to the fin by (ex-FR4IU, ex-FR30GE, ex-FR130, ex-INamb1)
		q = np.array([(13638, side * 8, 2609), (13944, side * 8, 2612), (13998, side * 180, 2623), (13697, side * 180, 2618)], float)
		line, inside = np.array([q[0], (q[0] + q[3]) / 2, q[3], (q[2] + q[3]) / 2, q[2], (q[1] + q[2]) / 2, q[1]]), q.mean(0)
		m.loft("airframe", f"vane.edge.{word}", np.array([line + [0, 0, h] for h in (-3.5, 3.5)]), "hub", inside=inside, smooth=False)     # its square rim is pale in every photo
		for h in (-3.5, 3.5):
			m.loft("airframe", f"vane.face.{word}.{int(h > 0)}", np.array([[q[0], q[1]], [q[3], q[2]]]) + [0, 0, h], "paint", facing=(0, 0, h), smooth=False)
		rows = []
		for s, k in ((13704, 0.0), (13713, 0.75), (13724, 1.0), (13886, 1.0), (13897, 0.75), (13906, 0.0)):
			rows.append([[s, side * (30 + h * k), 2611 + z] for h, z in ((0, -22), (0, 22), (5, 22), (14, 13), (16, 0), (14, -13), (5, -22))])     # off the fin's skin, 32 from the middle here
		m.loft("airframe", f"vane.flange.{word}", np.array(rows), "paint", closed=True, inside=(13800, side * 20, 2611), smooth=False)
		# the rounded cover of each of the rudder's hinge bolts, open and dark behind (ex-FR118IS, ex-FR130, ex-IN8468424, ex-IN028a)
		for k, (s, out, z) in enumerate(((13676.0, 28.5, 1772.0), (14274.0, 25.5, 2731.0))):
			bend, way, over = np.linspace(0, np.pi, 13), np.array([0.849, 0, -0.528]), np.array([0.528, 0, 0.849])     # lying across the hinge
			seat = np.array([s, side * (out - 5), z])
			rows = np.array([[seat + way * along + over * 17 * share * np.cos(t) + np.array([0, side * 24 * share * np.sin(t), 0]) for t in bend] for along, share in ((-50, 0.10), (-49, 0.36), (-46, 0.60), (-40, 0.82), (-31, 0.96), (-20, 1.0), (-4, 1.0), (4, 0.80), (13, 0.74))])
			m.loft("airframe", f"rudder.bolt.{word}", rows, lambda i, j: "paint" if i < 7 else "dark", inside=seat - [0, side * 5, 0], copy=k)
			m.cap("airframe", f"rudder.bolt.{word}.rear", rows[-1], "dark", seat - way * 10, copy=k)
		at = np.array([14535.0, side * 76, 3033])
		turn = np.linspace(0, 2 * np.pi, 24, endpoint=False)
		rows = [[at + [50 * k * np.cos(t), side * h, 50 * k * np.sin(t)] for t in turn] for h, k in [(-6, 1.0)] + [(61 * np.sin(e), np.cos(e)) for e in np.linspace(0, 1.5, 10)]]
		m.loft("airframe", f"dome.{word}", np.array(rows), "sensor", closed=True)
		m.cap("airframe", f"dome.{word}.crown", rows[-1], "sensor", at, smooth=True)
	# the tail light at the end of its tube under the blade, and the block's rear: the bolted aerial facing aft and to port, a decoy's box
	# above it on the port side alone (ex-IN028a and ex-IN8468424, 10 to 40 apart fore and aft; ex-FR130 for the starboard side)
	m.tube("airframe", "light.tail.tube", [(14930, 0, 3180), (14990, 0, 3202), (15120, 0, 3209), (15274, 0, 3219), (15284, 0, 3220)], [5, 17, 21, 21, 19], "paint", columns=16)
	m.tube("airframe", "light.tail", [(15282, 0, 3220), (15292, 0, 3221), (15304, 0, 3222), (15312, 0, 3222), (15316, 0, 3222)], [18, 19, 16, 9, 3], "lamp", columns=16)
	low, high = 2908.0, 3084.0
	plan = [(15250, -76), (15264, -76), (15317, 68), (15317, 76), (15250, 76)]
	rows = np.array([[(s, y, z) for s, y in plan] for z in (low, high)], float)
	inside = rows.mean((0, 1))
	m.loft("airframe", "aerial.tail", rows, lambda i, j: "aerial" if j == 1 else "paint", closed=True, inside=inside, smooth=False)
	m.cap("airframe", "aerial.tail.low", rows[0], "paint", inside)
	m.cap("airframe", "aerial.tail.high", rows[1], "paint", inside)
	a, b = (np.array([*p, 0.0]) for p in plan[1:3])
	way = np.cross(b - a, (0, 0, 1.0))
	way *= np.sign(way[0]) / np.linalg.norm(way)
	along = (b - a) / np.linalg.norm(b - a)
	for k, (u, w) in enumerate(((0.17, 0.20), (0.74, 0.25), (0.16, 0.44), (0.35, 0.40), (0.64, 0.42), (0.94, 0.46), (0.93, 0.67), (0.14, 0.76), (0.55, 0.73), (0.91, 0.88), (0.13, 0.96), (0.57, 0.96))):
		at = a + (b - a) * u + [0, 0, high + (low - high) * w] + way * 1.5
		m.cap("airframe", "aerial.tail.bolt", np.array([at + (along * np.cos(t) + np.array([0, 0, 1.0]) * np.sin(t)) * 5 for t in np.linspace(0, 2 * np.pi, 7)[:-1]]), "steel", at - way * 50, copy=k)
	for side, word in SIDES:     # the vent ahead of the block's rear on each side, and the slot behind it
		for name, finish, fore, aft in (("vent", "groove", (14795, 3108, 3146), (15037, 3121, 3160)), ("slot", "gap", (15058, 3108, 3165), (15068, 3109, 3166))):
			grid = np.array([[(s, side * 400.0, a + (b - a) * t) for s, a, b in (fore, [(p + q) / 2 for p, q in zip(fore, aft)], aft)] for t in np.linspace(0, 1, 7)])
			met = Skin(m, ["airframe"], finishes=("paint",)).meet(grid.reshape(-1, 3), (0, -side, 0))[0].reshape(grid.shape) + [0, side * 1.0, 0]
			m.loft("airframe", f"block.{name}.{word}", met, finish, facing=(0, side, 0), smooth=False)
	m.box("airframe", "decoy.box", (15286, -44, 3143), (69, 33, 33), "paint", bevel=3)
	patch(m, "airframe", "decoy.aft", [(15355, y, z) for y, z in ((-72, 3115), (-16, 3115), (-16, 3171), (-72, 3171))], (1, 0, 0), "dark", 1.5)
	patch(m, "airframe", "decoy.side", [(s, -77, z) for s, z in ((15306, 3118), (15346, 3118), (15346, 3168), (15306, 3168))], (0, -1, 0), "dark", 1.5)


def rails(m):
	# The wingtip rails' lamps, a clear dome above and one below on their plates, a bulb of its side's colour in each (rfan-img-0325)
	import stations
	a, b = stations.RAIL
	along = (b - a) / np.linalg.norm(b - a)
	shape = A.FACTS["layout"]["rail"]
	d, inboard, length, width, height = shape["lamp"]
	low = np.radians(shape["roll"])
	out, up = np.array([0, np.cos(low), -np.sin(low)]), np.array([0, np.sin(low), np.cos(low)])
	stand = float(A.curved(shape["tall"])(d))
	for side, word in SIDES:
		mirror, colour = np.array([1, side, 1]), "green" if side > 0 else "red"
		for k, way in enumerate((1, -1)):
			at = a + along * d - out * inboard + up * way * stand
			turn = np.linspace(0, 2 * np.pi, 24, endpoint=False)
			ring = lambda h, r: (at + along * (length * r * np.cos(turn))[:, None] + out * (width * r * np.sin(turn))[:, None] + up * way * h) * mirror
			m.loft(f"rail_{word}", f"rail.foot.{word}", np.array([ring(-6, 1.0), ring(8, 0.995)]), "lamp", closed=True, copy=k)
			m.cap(f"rail_{word}", f"rail.foot.{word}.face", ring(8, 0.995), "lamp", (at - up * way * 20) * mirror, copy=k)
			bulb = np.array([(at - along * length * 0.2 + along * (0.30 * length * np.cos(t) * np.cos(turn))[:, None] + out * (0.42 * width * np.cos(t) * np.sin(turn))[:, None] + up * way * (8 + (height - 8) * 0.62 * np.sin(t))) * mirror for t in np.linspace(0, 1.5, 7)])
			m.loft(f"rail_{word}", f"rail.lamp.{word}", bulb, colour, closed=True, copy=k)
			m.cap(f"rail_{word}", f"rail.lamp.{word}.crown", bulb[-1], colour, at * mirror, copy=k, smooth=True)
			dome = np.array([ring(8 + (height - 8) * np.sin(t), 0.995 * np.cos(t)) for t in np.linspace(0, 1.5, 9)])
			m.loft(f"rail_{word}", f"rail.dome.{word}", dome, "lamp_glass", closed=True, copy=k)
			m.cap(f"rail_{word}", f"rail.dome.{word}.crown", dome[-1], "lamp_glass", at * mirror, copy=k, smooth=True)
			m.box(f"rail_{word}", f"rail.plate.{word}.{k}", (at - along * 18 + up * way * 1) * mirror, (104, 36, 3), "paint", axes=np.array([along, out, up]) * mirror, bevel=1.5)


def hook(m):
	# The emergency arrester hook, stowed in the valley between the engines: its pivot behind a wedge-shaped fairing, its bar held by two brackets,
	# its claw just ahead of the nozzles, and on Indian jets a skid behind the claw (layout.hook)
	lay = A.FACTS["layout"]["hook"]
	skin = Skin(m, ["airframe"], finishes=("paint",))
	over = lambda s, y: skin.meet(np.array([[s, y, -1500.0]], float), (0, 0, 1))[0][0, 2]
	(s0, w0, z0), (s1, w1, z1) = lay["fairing"]
	rows = []
	for t in np.linspace(0, 1, 15):
		s, w, z = s0 + (s1 - s0) * t, w0 + (w1 - w0) * t, z0 + (z1 - z0) * t
		top = max(over(s, w + 8), z) + 14
		half = [(w + 9, top), (w + 1, min(z + 12, top)), (w - 1, min(z + 4, top)), (w - 6, z), (w * 0.5, z)]
		rows.append([(s, y, h) for y, h in half] + [(s, 0, z)] + [(s, -y, h) for y, h in half[::-1]])
	rows = np.array(rows)
	centre = np.array([rows[:, 0, 0].mean(), 0, -430.0])
	m.loft("airframe", "hook.fairing", rows, "paint", inside=centre)
	m.cap("airframe", "hook.fairing.back", rows[-1], "paint", centre)
	turn = np.linspace(0, 2 * np.pi, 20, endpoint=False)
	flat = lambda s: z0 + (z1 - z0) * (s - s0) / (s1 - s0)
	patch(m, "airframe", "hook.fairing.hole", [(11646 + 34 * np.cos(t), 24 * np.sin(t), flat(11646 + 34 * np.cos(t))) for t in turn], (-0.15, 0, -1), "gap", 1.5)
	pivot = np.array([lay["pivot"][0], 0, lay["pivot"][1]])
	end = np.array([lay["end"][0], 0, lay["end"][1]])
	node = m.joint("hook", pivot, None, "rotate", (0, 1, 0), "hook", [[0, 0], [1, lay["swing"]]])
	for side, word in SIDES:
		m.box("airframe", f"hook.lug.{word}", pivot + [-4, side * 25, 4], (24, 6, 24), "gear", bevel=4)
		for k, s in enumerate(lay["brackets"]):
			bar = pivot[2] + (end[2] - pivot[2]) * (s - pivot[0]) / (end[0] - pivot[0])
			top = over(s, side * 27) + 6
			m.box("airframe", f"hook.bracket.{word}", (s, side * 27, (top + bar - 16) / 2), (32, 6, (top - bar + 16) / 2), "aerial", bevel=3, copy=k)
			m.box("airframe", f"hook.bracket.foot.{word}", (s, side * 38, over(s, side * 38) - 2), (32, 14, 5), "aerial", bevel=2, copy=k)
	m.tube("airframe", "hook.pin", [pivot + [0, -35, 0], pivot + [0, 35, 0]], 10, "steel", columns=12)
	at = lambda s: pivot + (end - pivot) * (s - pivot[0]) / (end[0] - pivot[0])
	m.tube(node, "hook.bar", [at(11690.0), at(11730.0), at(11760.0), at(lay["thick"] - 20), at(lay["thick"] + 10), at(13250.0), end], [17, 17, 12, 12, 21, 22, 22], "gear", columns=14)
	# the claw: a broad shoe turned down and forward at its lip
	path = [((13268, -340), 20, 20), ((13305, -337), 22, 30), ((13334, -352), 21, 43), ((13344, -385), 17, 46), ((13328, -418), 13, 46), ((13296, -438), 5, 44)]
	path = [(np.array(p, float), a, b) for p, a, b in path]
	rows = []
	for k, (p, thick, wide) in enumerate(path):
		way = path[min(k + 1, len(path) - 1)][0] - path[max(k - 1, 0)][0]
		out = np.array([way[1], -way[0]]) / np.linalg.norm(way)
		ring = [(1, -1 + 0.2), (1, 1 - 0.2), (0.6, 1), (-0.6, 1), (-1, 1 - 0.2), (-1, -1 + 0.2), (-0.6, -1), (0.6, -1)]
		rows.append([(p[0] + out[0] * thick * a, wide * b, p[1] + out[1] * thick * a) for a, b in ring])
	rows = np.array(rows)
	m.loft(node, "hook.claw", rows, "steel", closed=True)
	for k in (0, -1):
		m.cap(node, f"hook.claw.{k}", rows[k], "steel", rows[k + 1 if k == 0 else -2].mean(0))
	outline = np.array(lay["skid"], float)
	middle = outline.mean(0)
	rows = np.array([[(s, y, z) for s, z in middle + (outline - middle) * k] for y, k in ((-22, 0.95), (-17, 1), (17, 1), (22, 0.95))])
	m.loft("airframe", "skid", rows, "paint", closed=True, smooth=False)
	for k in (0, -1):
		m.cap("airframe", f"skid.{k}", rows[k], "paint", (middle[0], 0, middle[1]))
	return end


def fit(m):
	skin = None
	probe(m)
	optics(m)
	aerials(m, skin)
	gun(m)
	strips(m)
	wing(m)
	stern(m)
	top(m)
	rails(m)
	hook(m)
	outlet(m)
	openings(m)
