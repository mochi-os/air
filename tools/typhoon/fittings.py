# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands on the Typhoon's skin, in the working frame of airframe.py: the
# infrared ball, the refuelling probe, vanes and aerials, the lips of the
# intake, the ducts and lamps of the belly, the wing's actuator fairings, the
# hook and the airbrake's well. Places are cast from the solved photos onto the
# skin (research/cameras-2026-12-21/castmesh.py, under.py); heights no view
# shows, and everything inside the wells, are guessed.
import numpy as np

import airframe as A
import mesh
import rig

SIDES = ((1, "right"), (-1, "left"))
UP, DOWN, OUT = np.array([0, 0, 1.0]), np.array([0, 0, -1.0]), np.array([0, 1.0, 0])


class Skin:
	# The skin as built, asked where a line meets it
	def __init__(self, m, nodes=("airframe",), finishes=None):
		found = [mesh.triangles(m.parts[n]) for n in nodes]
		self.laid = {}
		self.t = np.concatenate([t[np.array([finishes is None or k in finishes for k in f])] for t, f in found])

	def around(self, low, high):
		# The skin that reaches into a box, for a part that asks along many directions
		part = object.__new__(Skin)
		part.t, part.laid = self.t[((self.t.max(1) >= low) & (self.t.min(1) <= high)).all(1)], {}
		return part

	def _laid(self, way):
		# The skin laid flat along a direction, kept for the next line that way
		key = tuple(np.round(way, 9))
		if key not in self.laid:
			while len(self.laid) >= 24:
				del self.laid[next(iter(self.laid))]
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
			for aside in ((0, 0), (0.3, 0.1), (-0.3, -0.1), (0.1, -0.3), (-0.1, 0.3)):     # a line down the very edge between two faces may miss both
				d = q + aside - a
				x, y = (d[:, 0] * c[:, 1] - d[:, 1] * c[:, 0]) / area, (b[:, 0] * d[:, 1] - b[:, 1] * d[:, 0]) / area
				far = deep[:, 0] + (deep[:, 1] - deep[:, 0]) * x + (deep[:, 2] - deep[:, 0]) * y - p[i] @ way
				hit = np.flatnonzero((x >= -1e-6) & (y >= -1e-6) & (x + y <= 1 + 1e-6) & (far > -1e-6))
				if len(hit):
					break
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


def fin(m, node, name, corners, across, thick, finish, tip=0.4):
	# A small blade: its outline (root front, root rear, tip rear, tip front) with its thickness across, thinner at the tip
	a, b, c, d = (np.asarray(v, float) for v in corners)
	across = np.asarray(across, float) / np.linalg.norm(across)
	rows = []
	for t in (0, 0.5, 1):
		f, r = a + (d - a) * t, b + (c - b) * t
		w = thick / 2 * (1 + (tip - 1) * t)
		line = [f] + [f + (r - f) * k + across * w * q for k, q in ((0.15, 0.7), (0.45, 1.0), (0.9, 0.45))] + [r] + [f + (r - f) * k - across * w * q for k, q in ((0.9, 0.45), (0.45, 1.0), (0.15, 0.7))]
		rows.append(line)
	m.loft(node, name, np.array(rows), finish, closed=True)
	m.cap(node, f"{name}.tip", rows[-1], finish, rows[0][0])


# --- nose ------------------------------------------------------------------------
def nose(m, skin):
	for side in (1, -1):
		for k, (turn, high) in enumerate(((165, 84), (146, 118))):   # the four air data vanes, their barbs at the tips
			a = np.radians(turn)
			at = lambda s: np.array([s, *(np.array(A.nose(s, a)) * [side, 1])])
			root = [at(2076.0), at(2222.0)]
			way = np.array([0, side * np.sin(a), np.cos(a)])
			tip = at(2238.0) + way * high
			copy = 2 * k + (side < 0)
			fin(m, "airframe", "vane", [root[0] - way * 6, root[1] - way * 6, tip + [4, 0, 0], tip - [16, 0, 0]], np.cross(way, [1, 0, 0]), 13, "vane", 0.5)
			m.tube("airframe", f"vane.barb.{copy}", [tip - [26, 0, 0], tip - [14, 0, 0], tip + [18, 0, 0]], [2, 5, 5], "vane", columns=8)
		# the bare metal dome behind the radome, faired forward to a blunt front (four photos)
		line = [(2128, 287), (2150, 278), (2160, 255), (2150, 232), (2128, 223), (2108, 227), (2093, 237), (2091, 256), (2093, 276), (2108, 284)]
		foot, n = skin.meet([(s, side * 1500.0, z) for s, z in line], (0, -side, 0))
		centre = skin.meet([(2132, side * 1500.0, 255)], (0, -side, 0))[0][0]
		mound(m, "airframe", f"dome.{side}", foot, n.mean(0), 28, "steel", 32, sharp=0.9, middle=centre, sunk=5.0)
	low = lambda s: np.array([s, 5.0, float(A.KEEL(s))])
	fin(m, "airframe", "aerial.nose", [low(2566) + [0, 0, 8], low(2644) + [0, 0, 8], low(2639) - [0, 0, 74], low(2571) - [0, 0, 74]], OUT, 16, "aerial", 0.8)
	# the small blade on its long foot, low on the port side (six photos), and the one on the crown ahead of the windscreen (four)
	line = [(2863, 0), (2870, -14), (2885, -19), (3001, -19), (3016, -14), (3023, 0), (3016, 14), (3001, 19), (2885, 19), (2870, 14)]
	foot, n = skin.meet([(s, -383 + y, -1600.0) for s, y in line], UP)
	away = n.mean(0) / np.linalg.norm(n.mean(0))
	mound(m, "airframe", "aerial.small.foot", foot, away, 7, "aerial", 24, sharp=0.3, levels=3)
	root, _ = skin.meet([(2910, -383, -1600.0), (2990, -383, -1600.0)], UP)
	fin(m, "airframe", "aerial.small", [root[0], root[1], root[1] + away * 58 - [18, 0, 0], root[0] + away * 58 + [36, 0, 0]], np.cross(away, [1.0, 0, 0]), 13, "aerial", 0.7)
	high = lambda s, up: np.array([s, 6.0, float(A.CROWN(s)) + up])
	fin(m, "airframe", "aerial.crown", [high(2070, -5), high(2137, -5), high(2121, 8), high(2079, 8)], OUT, 17, "aerial", 0.95)
	fin(m, "airframe", "aerial.crown.blade", [high(2077, 5), high(2124, 5), high(2117, 44), high(2098, 45)], OUT, 16, "aerial", 0.7)
	m.tube("airframe", "temperature", [low(2280) + [0, 0, 4], low(2296) - [0, 0, 18], low(2306) - [0, 0, 24]], [9, 8, 6], "steel", columns=8)


def bosses(m, skin):
	# The round swelling over each canard's spigot, and the inlet ahead of the port one, sunk into the skin
	turn = np.linspace(0, 2 * np.pi, 36, endpoint=False)
	foot, n = skin.meet(np.column_stack([2930 + 178 * np.cos(turn), np.full(36, 1500.0), -42 + 178 * np.sin(turn)]), (0, -1, 0))
	way = n.mean(0)
	for side, word in SIDES:
		q = np.array([1, side, 1])
		mound(m, "airframe", f"canard.boss.{word}", foot * q, way * q, 60, "paint", 40, sharp=1.35, middle=(foot.mean(0) + [92, 0, 6]) * q)
	apex, top, low = (2441.0, 121.0), (2620.0, 156.0), (2620.0, 87.0)
	mesh.cut(m.part("airframe"), np.array([apex, top, low]), lambda v: np.asarray(v)[:, [0, 2]], lambda f, k, c: f == "paint" and c[1] < -300 and k[1] < -0.3)
	at = lambda s, z: np.stack([s, np.full(np.shape(s), -1500.0), z], -1)
	s = np.linspace(apex[0], top[0], 10)
	edges = [skin.meet(at(s, apex[1] + (e[1] - apex[1]) * (s - s[0]) / (s[-1] - s[0])), (0, 1, 0))[0] for e in (top, low)]
	deep = np.column_stack([s * 0, 42 * ((s - s[0]) / (s[-1] - s[0])) ** 1.3, s * 0])
	m.loft("airframe", "inlet.floor", np.stack([edges[0] + deep, edges[1] + deep], 1), "paint", facing=(0, -1, 0))
	for k, way in ((0, (0, -0.2, -1)), (1, (0, -0.2, 1))):
		m.loft("airframe", f"inlet.side.{k}", np.stack([edges[k], edges[k] + deep], 1), "paint", facing=way, smooth=False)
	m.loft("airframe", "inlet.mouth", np.array([[edges[0][-1], edges[1][-1]], [(edges[0] + deep)[-1], (edges[1] + deep)[-1]]]), "dark", facing=(-1, 0, 0), smooth=False)


# The infrared sensor's hood: its section at stations, from the foot against the
# windscreen over the crest to the lower foot, (out, up). The crest is read in
# dvids8904926 (its height) and mod45164209 (how far out it stands); the ball,
# the straight lip under it and the tail's point are triangulated from those and
# dvids5411829. The inner side, which no photo sees, is guessed
HOOD = [
	[2184, 252, 548, 281, 571, 345, 553, 405, 531, 425, 478],
	[2204, 254, 570, 288, 625, 355, 628, 414, 590, 430, 500],
	[2228, 256, 600, 300, 672, 368, 690, 426, 652, 434, 520],
	[2262, 262, 610, 308, 674, 374, 687, 431, 650, 440, 524],
	[2340, 284, 618, 338, 664, 396, 675, 440, 642, 452, 528],
	[2500, 350, 590, 398, 630, 446, 642, 480, 616, 490, 512],
	[2700, 424, 534, 464, 564, 498, 573, 519, 551, 524, 474],
	[2900, 484, 468, 510, 484, 531, 490, 544, 474, 545, 432],
	[3000, 508, 430, 524, 442, 538, 446, 546, 438, 546, 416]]
BALL, WINDOW = np.array([2217.0, -354, 598]), 80.0


def ball(m, skin):
	# The infrared search sensor: a dark glass ball behind a window cut in the front of its hood
	onto = lambda s, y=None, z=None: skin.meet([[s, y, 1500.0]] if z is None else [[s, -1500.0, z]], (0, 0, -1) if z is None else (0, 1, 0))[0][0]
	table = []
	for s, *q in HOOD:
		inner = np.interp(s, [2184, 2300, 2500, 2800, 3000], [246, 262, 332, 440, 500])
		p = np.reshape(q, (5, 2)) * [-1, 1]
		a, b = onto(s, y=-inner), onto(s, z=float(np.interp(s, [2114, 2563, 2817, 3006], [400, 395, 395, 407])))
		table.append([s, *(a[1:] - [0, 14]), *p.ravel(), *(b[1:] + [16, 0])])
	for s, rise in ((2076.0, (-4,) * 7), (2100.0, (-10, 7, 11, 12, 11, 5, -10)), (3086.0, (-5,) * 7)):   # its two ends run out just under the skin; the front's columns straight fore and aft, for one plain slope up to the window
		row = [onto(s, y=k) for k in (-246, -254, -284, -345, -400, -414)] + [onto(s, z=330)] if s < 2200 else [onto(s, z=k) for k in (440, 434, 428, 422, 416, 410, 404)]
		table.append([s, *np.ravel([p[1:] * (1 + r / np.hypot(*p[1:])) for p, r in zip(row, rise)])])
	table = np.array(sorted(table, key=lambda r: r[0]))
	s = np.concatenate([np.linspace(2076, 2262, 48), np.linspace(2270, 3086, 44)])
	section = A.through(A.curved(table)(s).reshape(len(s), -1, 2), (3, 5, 6, 6, 5, 4))
	hood = mesh.Part()
	mesh.loft(hood, "infrared.hood", A.rings(s, section), "paint", inside=(2600, -330, 300))
	a, b = np.array([-281.0, 569]), np.array([-405.0, 532])     # the window's straight lower edge
	level = np.array([-(b - a)[1], (b - a)[0]]) / np.linalg.norm(b - a) * -1
	turn = np.linspace(0, 2 * np.pi, 48, endpoint=False)
	ring = BALL[1:] + (WINDOW + 6) * np.stack([np.cos(turn), np.sin(turn)], -1)
	short = (ring - a) @ level
	ring = np.where((short < 0)[:, None], ring - short[:, None] * level, ring)
	ring = ring[np.unique(np.round(ring, 3), axis=0, return_index=True)[1]]
	corner = lambda p: np.arctan2(p[:, 1] - BALL[2], p[:, 0] - BALL[1])
	low = ring[np.abs((ring - a) @ level) < 1e-6]
	keep = np.vstack([ring[np.abs((ring - a) @ level) >= 1e-6], low[[np.argmin(low[:, 0]), np.argmax(low[:, 0])]]])
	keep = keep[np.argsort(corner(keep))]
	mesh.cut(hood, keep, lambda v: np.asarray(v)[:, 1:], lambda f, n, c: c[0] < 2262)
	for loop in mesh.rim(hood):
		if np.abs(loop[:, 0].mean() - 2215) < 50 and np.ptp(loop[:, 0]) < 200 and np.ptp(loop[:, 1]) > 100:      # the window's, not a crack where the cut's edges meet
			back = loop.copy()
			back[:, 0] = 2256
			mesh.loft(hood, "infrared.frame", np.array([loop, loop + [9, 0, 0]]), "frame", closed=True, inside=BALL, inward=True)
			mesh.loft(hood, "infrared.collar", np.array([loop + [9, 0, 0], back]), "seal", closed=True, inside=BALL, inward=True)
			mesh.cap(hood, "infrared.back", back, "seal", (2600, -354, 598))
	mesh.merge(m.part("airframe"), hood)
	def round_(t):   # the ball, cut off flat at the window's lower edge
		p = np.array([BALL + WINDOW * np.array([-np.cos(t), np.sin(t) * np.cos(a), np.sin(t) * np.sin(a)]) for a in np.linspace(0, 2 * np.pi, 64, endpoint=False)])
		under = np.minimum((p[:, 1:] - a) @ level, 0)
		p[:, 1:] -= under[:, None] * level
		return p
	middle, r = BALL[1:] - ((BALL[1:] - a) @ level) * level, np.sqrt(WINDOW ** 2 - ((BALL[1:] - a) @ level) ** 2)
	across = (b - a) / np.linalg.norm(b - a)
	m.tube("airframe", "infrared.lip", [np.array([BALL[0] - r * np.cos(t), *(middle + across * r * np.sin(t) - level * 2)]) for t in np.linspace(-1.35, 1.35, 15)], 4, "steel", columns=8)
	m.loft("airframe", "infrared.ball", [round_(t) for t in np.linspace(0.02, 2.2, 20)], "sensor", closed=True)
	m.cap("airframe", "infrared.ball.front", round_(0.02), "sensor", BALL)


# The probe's long fairing: its upper and lower feet on the skin and how far it stands out
PROBE_TOP = A.curved([[2427, 352, 498], [2527, 346, 526], [2731, 403, 522], [3130, 497, 486], [3324, 536, 464], [3420, 566, 426], [3449, 575, 400]])
PROBE_LOW = A.curved([[2427, 372, 474], [2489, 405, 441], [2597, 451, 407], [3036, 548, 350], [3231, 580, 321], [3344, 590, 328], [3420, 585, 362], [3449, 579, 392]])
PROBE_OUT = A.curved([[2427, 2], [2480, 24], [2600, 50], [2800, 66], [3150, 72], [3320, 66], [3400, 44], [3449, 4]])
PROBE_SPLIT = 2775.0     # dvids9117878 2760, dvids4112016 2780, mod45152551 about 2785


def fairing(s, deep=0.0):
	a, b = PROBE_TOP(s), PROBE_LOW(s)
	n = np.array([a[1] - b[1], b[0] - a[0]])
	n = n / np.linalg.norm(n)
	return [[s, *(a + (b - a) * t + n * ((PROBE_OUT(s) - deep) * np.sin(np.pi * t) ** 0.62 - (9 if t in (0.0, 1.0) and not deep else 0)))] for t in np.linspace(0, 1, 17)]


def probe(m, skin):
	inside = (3000, 300, 420)
	front = np.concatenate([np.linspace(2428, 2500, 7), np.linspace(2520, PROBE_SPLIT, 10)])
	m.loft("airframe", "probe.nose", np.array([fairing(s) for s in front]), "paint", inside=inside)
	m.cap("airframe", "probe.nose.back", np.array(fairing(PROBE_SPLIT, 1.0)), "dark", (2500, 520, 420))     # closed behind, as an open probe shows it
	pivot = np.array([3392.0, 548, 392])
	stowed = np.array([-1.0, -0.128, 0.10])
	stowed /= np.linalg.norm(stowed)
	# out, the elbow stands at (2470, 950, 788) and the drogue end level with it, straight ahead (mod45152551; how far to the side is guessed)
	elbow = np.array([2470.0, 950, 760])
	raised = (elbow - pivot) / np.linalg.norm(elbow - pivot)
	axis = np.cross(stowed, raised)
	swing = float(np.arcsin(np.linalg.norm(axis)))
	arm = m.joint("probe", pivot, None, "rotate", axis, "probe", [[0, 0], [0.1, 0.02], [0.3, round(swing * 0.42, 4)], [0.5, round(swing * 0.85, 4)], [0.6, round(swing, 4)], [1, round(swing, 4)]])
	rear = np.concatenate([np.linspace(PROBE_SPLIT + 3, 3330, 14), np.linspace(3345, 3449, 9)])
	shell = np.array([fairing(s) for s in rear])
	m.loft(arm, "probe.cover", shell, "paint", inside=inside)
	ends = (PROBE_SPLIT - 14, PROBE_SPLIT + 16)
	m.loft("airframe", "probe.lip", np.array([fairing(s, 5.0) for s in ends]), "dark", inside=inside)
	m.loft("airframe", "probe.lip.back", np.array([fairing(ends[0], 5.0), fairing(PROBE_SPLIT + 1, 6.5), fairing(ends[1], 5.0)]), "dark", inside=inside, inward=True)     # its inside, seen past it when the cover is open
	lined = shell.copy()     # down to its edges, which show from ahead when it is out
	for row, s in zip(lined, rear):
		a, b = PROBE_TOP(s), PROBE_LOW(s)
		square = np.array([a[1] - b[1], b[0] - a[0]])
		row[1:-1, 1:] -= square / np.linalg.norm(square) * min(6.0, float(PROBE_OUT(s)) * 0.2)
	m.loft(arm, "probe.cover.inside", lined, "bay", facing=(0, -1, -0.4))
	m.loft(arm, "probe.cover.rim", np.array([shell[0], lined[0]]), "paint", facing=(-1, 0, 0), smooth=False)
	at = lambda d: pivot + stowed * d
	m.tube(arm, "probe.arm", [at(60), at(75), at(130), at(300), at(560), at(570)], [20, 32, 42, 45, 44, 50], "gear", columns=20)
	m.tube(arm, "probe.collar", [at(545), at(550), at(585), at(590)], [48, 56, 56, 48], "metal", columns=20)
	# the sliding tube, its elbow and the nozzle, turned so that the nozzle looks straight ahead when out
	reach = float(np.linalg.norm(elbow - pivot))
	travel = reach - 470.0
	tube = m.joint("probe_arm", at(400), arm, "slide", stowed, "probe", [[0, 0], [0.5, 0], [0.75, round(travel * 0.5, 1)], [1, round(travel, 1)]])
	m.tube(tube, "probe.tube", [at(-20), at(470)], 36, "metal", columns=18)
	back = rig.turning(axis, swing).T
	ahead = back @ np.array([-1.0, 0, 0.0])
	bend = at(470)
	line = [bend, bend + stowed * 26 + ahead * 14, bend + stowed * 34 + ahead * 50]
	m.tube(tube, "probe.elbow", [at(462), *line, line[-1] + ahead * 170], [36, 41, 42, 41, 38], "gear", columns=18)
	base = line[-1] + ahead * 170
	m.tube(tube, "probe.band", [base, base + ahead * 86, base + ahead * 130], [40, 40, 40], "gear", columns=18)
	m.tube(tube, "probe.nozzle", [base + ahead * k for k in (128, 134, 150, 210, 226, 240, 262, 280)], [40, 47, 47, 42, 38, 34, 22, 6], "metal", columns=18)
	# the bay under the cover, and the dark hollow it leaves
	s = np.linspace(PROBE_SPLIT, 3440, 12)
	a, b = np.column_stack([s, PROBE_TOP(s)]), np.column_stack([s, PROBE_LOW(s)])
	floor = np.stack([a * 0.86 + b * 0.14 + [0, 4, 3], (a + b) / 2 + [0, 8, 5], a * 0.14 + b * 0.86 + [0, 5, 2]], 1)
	m.loft("airframe", "probe.bay", floor, "dark", facing=(0, 1, 0.4))
	m.loft("airframe", "probe.bay.back", floor - np.array([[0, 0, 0], [0, 1.4, 0.6], [0, 0, 0]]), "dark", facing=(0, -1, -0.4))     # its other side, past its edges


# --- intake ------------------------------------------------------------------------
LIP = (58.0, 800.0, 5055.0)     # an intake lip's inner and outer ends, and the station it hinges at


def lips(m, skin):
	# The two panels of the intake's floor that droop to open it wider
	y0, y1, rear = LIP
	across, stations = np.linspace(y0, y1, 22), np.concatenate([np.linspace(A.MOUTH + 8, 4800, 4), np.linspace(4830, rear, 8)])
	grid = np.array([[[s, y, -1500.0] for s in stations] for y in across])
	low, _ = skin.meet(grid, UP)
	floor, _ = Skin(m, finishes=("duct",)).meet(grid * [1, 1, 0] + [0, 0, -800.0], DOWN)
	for k in (low, floor):   # the first few millimetres behind the mouth's edge
		for j in range(len(stations) - 2, -1, -1):
			lost = ~np.isfinite(k[:, j, 2])
			k[lost, j] = grid[lost, j] * [1, 1, 0] + [0, 0, 1] * k[lost, j + 1][:, 2:]
	outline = np.array([(A.MOUTH - 60, y0), (rear, y0), (rear, y1), (A.MOUTH - 60, y1)])
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		plan = lambda v: np.asarray(v)[:, :2]
		mesh.cut(m.part("airframe"), outline * mirror[:2], plan, lambda f, n, c: f in ("paint", "duct") and c[2] < -930 and abs(n[2]) > 0.2)
		part, rows = m.part("airframe"), []
		for a, b in zip(low, floor):
			front = (a[0] + b[0]) / 2 - [24, 0, 0]
			rows.append(np.vstack([a[::-1], [a[0] * 0.75 + b[0] * 0.25 - [15, 0, 0], front, a[0] * 0.25 + b[0] * 0.75 - [15, 0, 0]], b]))
		rows = np.array(rows) * mirror
		rows[0, :, 1] += side * 2     # clear of the walls beside it
		rows[-1, :, 1] -= side * 2
		hinge = np.array([rear, side * (y0 + y1) / 2, float(np.nanmean(low[:, -1, 2])) + 20])
		way = (rows[-1][0] - rows[0][0]) * [0, 1, 1]
		lip = m.joint(f"intake_lip_{word}", hinge, None, "rotate", -side * way, "intake", [[0, 0], [1, 0.42]])
		m.loft(lip, f"lip.{word}", rows, "paint", closed=True)
		m.cap(lip, f"lip.end.inner.{word}", rows[0], "paint", rows[1].mean(0))
		m.cap(lip, f"lip.end.outer.{word}", rows[-1], "paint", rows[-2].mean(0))
		m.loft("airframe", f"lip.wall.{word}", np.array([low[:, -1] * mirror, floor[:, -1] * mirror]), "dark", facing=(-1, 0, 0))
		for k, facing in ((0, (0, side, 0)), (-1, (0, -side, 0))):
			m.loft("airframe", f"lip.side.{word}.{k}", np.array([low[k] * mirror, floor[k] * mirror]), "paint", facing=facing)
			y = side * across[k]     # and on to the mouth's rounded front
			front = np.array([part.vertices[i] for f, name in zip(part.faces, part.islands) if name.startswith(f"mouth.{word}") for i in f])
			front = front[(np.abs(front[:, 1] - y) < 0.05) & (front[:, 0] < A.MOUTH + 0.5) & (front[:, 2] < -900)]
			front = np.vstack([np.unique(front.round(6), axis=0), low[k, 0] * mirror, floor[k, 0] * mirror])
			centre = front.mean(0)
			front = front[np.argsort(np.arctan2(front[:, 2] - centre[2], front[:, 0] - centre[0]))]
			m.cap("airframe", f"lip.side.front.{word}.{k}", front, "paint", centre - np.array(facing) * 50.0)
		for y in (253.0, 654.0):   # the hinges' bumps along the seam
			z = float(np.interp(y, across, low[:, -1, 2]))
			spot = np.array([rear, side * y, z])
			up = np.array([rear - 6, side * y, float(np.interp(y, across, floor[:, -1, 2]))])
			mound(m, lip, f"lip.plate.{word}.{y:.0f}", [up + [a, b, 0] for a, b in ((-62, 0), (-14, 84), (8, 94), (8, -94), (-14, -84))], UP, 7, "paint", 24, sunk=5.0)
			mound(m, lip, f"lip.dome.{word}.{y:.0f}", [up + [a, b, 0] for a, b in ((-46, 0), (-20, 49), (6, 57), (6, -57), (-20, -49))], UP, 30, "paint", 20, sunk=5.0)
			mound(m, "airframe", f"lip.hinge.{word}.{y:.0f}", [spot + [a, b, 0] for a, b in ((-62, 0), (-30, 22), (30, 22), (66, 0), (30, -22), (-30, -22))], DOWN, 13, "paint", 16)


def diverter(m, skin):
	# What the slot between the ramp and the body shows: the dark opening in the wall behind it
	wall = Skin(m, finishes=("paint",))
	hit, _ = wall.meet([[4200, y, z] for y, z in ((-125, -400), (85, -400), (85, -474), (-125, -474))], (1, 0, 0))
	if np.isfinite(hit).all():
		patch(m, "airframe", "diverter.opening", hit, (-1, 0, 0), "dark", 3)


BLEED = {     # the slots across each duct's roof that take the ramp's slow air: their front and rear edges (station, across), read alike on both sides in commons8e3f3157ea and commons37c4f91293
	"inner": ([(5002, 66), (4957, 478)], [(5061, 78), (5052, 290), (5022, 494)]),
	"outer": ([(4943, 514), (4902, 697)], [(5014, 541), (4974, 704)]),
}
WEBS = {"inner": (116, 216, 342), "outer": (605,)}     # and the ribs across them
THROAT = [(4700, 20), (4915, 20), (4906, 200), (4890, 400), (4865, 600), (4832, 840), (4700, 840)]     # the roof as far back as the outside's grey runs


def bleed(m):
	plan = lambda v: np.asarray(v)[:, :2]
	for side, word in SIDES:
		mirror = np.array([1, side])
		roof = lambda f, n, c: f == "duct" and n[2] < -0.5 and c[2] > -720 and c[1] * side > 0
		grey = mesh.cut(m.part("airframe"), np.array(THROAT) * mirror, plan, roof)
		grey.finishes = ["paint"] * len(grey.finishes)
		grey.islands = [f"throat.{word}"] * len(grey.islands)
		mesh.merge(m.part("airframe"), grey)
		lined = Skin(m, finishes=("duct",))
		on = lambda s, y: lined.meet([[s, side * y, -800.0]], UP)[0][0]
		for name, edges in BLEED.items():
			front, line = (np.array(edge, float) for edge in edges)
			sunk(m, "airframe", f"bleed.{name}.{word}", np.vstack([front, line[::-1]]) * mirror, plan, roof, lambda p: p + UP * 62 + [16, 0, 0], "dark", "dark")
			for k, y in enumerate(WEBS[name]):
				a, b = (float(np.interp(y, edge[:, 1], edge[:, 0])) for edge in (front, line))
				s = np.linspace(a - 2, b + 2, 7)
				low = np.array([on(a - 6, y) + (on(b + 8, y) - on(a - 6, y)) * t + UP * (5 + 26 * max(np.sin(np.pi * t), 0) ** 0.8) for t in (s - a) / (b - a)])     # scooped out between its ends
				low[:, 0] = s
				top = low * [1, 1, 0] + [0, 0, 1] * (low[:1] + UP * 58)
				m.loft("airframe", f"bleed.web.{name}.{k}.{word}", np.stack([low - [0, 4, 0], low + [0, 4, 0], top + [0, 4, 0], top - [0, 4, 0]], 1), "duct", closed=True, smooth=False)
			# the lip behind it, standing down into the duct and fading at both ends
			across = np.linspace(max(line[0, 1] - 6, 90), line[-1, 1] + 4, 26)
			rows = []
			for y in across:
				edge = float(np.interp(y, line[:, 1], line[:, 0]))
				tall = 13 * float(A.ease(min(y - across[0], across[-1] - y), 0, 34)) + 0.6
				foot, tail = on(edge + 2.5, y), on(edge + 40, y)
				rows.append([foot + UP * 6, foot - UP * tall * 0.6, foot - UP * tall + [3, 0, 0], foot - UP * tall + [9, 0, 0], foot * 0.55 + tail * 0.45 - UP * tall * 0.62, tail - UP * 0.4, tail + UP * 4])
			m.loft("airframe", f"bleed.lip.{name}.{word}", np.array(rows), "duct", facing=(-0.4, 0, -1))


# --- belly -------------------------------------------------------------------------
def belly(m, skin):
	# the row of round holes along the middle, ahead of the nose wheel's bay
	for k, s in enumerate((4879.0, 4950.0, 5026.0, 5201.0, 5256.0)):
		at, _ = skin.meet(np.array([[s + 15 * np.cos(t), 15 * np.sin(t), -1600.0] for t in np.linspace(0, 2 * np.pi, 16, endpoint=False)]), UP)
		patch(m, "airframe", f"keel.hole.{k}", at, DOWN, "dark", 2.0)
	for side, word in SIDES:
		at = lambda *v: np.array(v, float) * [1, side, 1]
		# the ducts behind the wheel wells: open at the front behind raked walls, and at the rear
		g = A.FACTS["layout"]["ducts"]
		line = A.curved(g["line"]["line"])
		first, last = g["line"]["line"][0][0], g["line"]["line"][-1][0]
		def ring(s, thin=0.0, roof=False):
			inner, outer, deep = line(s)
			lean = -g["rake"]["fore"] * (1 - A.ease(s, first, first + 90)) + g["rake"]["aft"] * A.ease(s, last - 60, last)     # how far its foot stands aft of its floor
			turn = np.radians([0, 22.5, 45, 67.5, 90])
			bend = 10.0 - thin * 0.8
			wide = [(inner + thin, None), *((inner + thin + bend * (1 - np.sin(q)), bend * (1 - np.cos(q))) for q in turn[::-1]), *((outer - thin - bend * (1 - np.sin(q)), bend * (1 - np.cos(q))) for q in turn), (outer - thin, None)]
			points = []
			for y, up in wide:
				share = 0 if up is None else 1 - up / deep
				x = s + lean * (1 - share)
				z = float(skin.meet([[x, side * y, -1600.0]], UP)[0][0, 2])
				points.append(at(x, y, z + (8 if up is None and not roof else 0) - (deep - thin) * share - (2 if roof and up is None else 0)))
			return np.array(points)
		stations = [first, 9798, 9812, 9830, 9850, 9875, 9900, 9930, 9960, 10060, 10200, last - 60, last - 30, last]
		m.loft("airframe", f"duct.{word}", np.array([ring(s) for s in stations]), "paint", inside=at(10050, 750, -1150))
		for name, way in (("fore", 1), ("aft", -1)):
			mouth = first if way > 0 else last
			run = np.array([ring(mouth + way * d, 7.0, True) for d in (0, 40, 90, 180)])
			m.loft("airframe", f"duct.lining.{name}.{word}", run, "dark", closed=True, inside=run.mean((0, 1)), inward=True)
			m.cap("airframe", f"duct.end.{name}.{word}", run[-1], "dark", run[-1].mean(0) + [way * 100, 0, 0])
			m.loft("airframe", f"duct.edge.{name}.{word}", np.array([ring(mouth), ring(mouth, 7.0, True)]), "paint", facing=(-way, 0, 0))
		inner, outer = 645.0, 848.0
		lip = [at(10396, inner + 10, -1196), at(10500, inner + 6, -1192), at(10500, outer - 6, -1160), at(10396, outer - 10, -1166)]
		flat, n = skin.meet(np.array(lip) * [1, 1, 0] + [0, 0, -1600.0], UP)
		patch(m, "airframe", f"exhaust.scar.{word}", flat, DOWN, "bare", 2.5)
		# small scoops sunk in the skin, deepening aft to a dark back
		tip, a, b = at(10667, 445 if side > 0 else 398, 0), at(10898, 491 if side > 0 else 459, 0), at(10898, 377 if side > 0 else 355, 0)
		mesh.cut(m.part("airframe"), np.array([tip, a, b])[:, :2], lambda v: np.asarray(v)[:, :2], lambda f, n, c: f == "paint" and n[2] < -0.4 and c[2] < -1100)
		share = np.linspace(0, 1, 9)
		rims = [skin.meet(np.array([tip + (c - tip) * k for k in share]) + [0, 0, -1600.0], UP)[0] for c in (a, b)]
		floors = [r + UP * (34 * share[:, None] ** 1.3 + 26 * A.ease(share, 0.5, 0.63)[:, None]) for r in rims]
		m.loft("airframe", f"scoop.belly.floor.{word}", np.array(floors), lambda i, j: "dark" if j > 3 else "paint", facing=DOWN)     # a ramp, then the hole
		for k, (rim, deep) in enumerate(zip(rims, floors)):
			m.loft("airframe", f"scoop.belly.side.{word}.{k}", np.array([rim[1:], deep[1:]]), "paint", facing=(0, side * (-1 if k == 0 else 1), 0), smooth=False)
		m.loft("airframe", f"scoop.belly.back.{word}", np.array([[rims[0][-1], rims[1][-1]], [floors[0][-1], floors[1][-1]]]), "dark", facing=(-1, 0, 0), smooth=False)
		# a pale dome beside the aft trough, on both sides (two photos to 5 mm)
		foot, n = skin.meet([at(12258 + 42 * np.cos(t), 1206 + 34 * np.sin(t), -1600) for t in np.linspace(0, 2 * np.pi, 16, endpoint=False)], UP)
		mound(m, "airframe", f"dome.belly.{word}", foot, n.mean(0), 24, "panel", 28, levels=6)
		if side > 0:     # two short louvres beside the recess, on this side alone (three photos)
			for k, (one, two) in enumerate((((13286, 919), (13449, 939)), ((13286, 900), (13452, 921)))):
				one, two = np.array(one, float), np.array(two, float)
				sunk(m, "airframe", f"louvre.tail.{k}", [one + [0, -4], two + [0, -4], two + [0, 4], one + [0, 4]], lambda v: np.asarray(v)[:, :2], lambda f, n, c: f == "paint" and n[2] < -0.2 and c[2] < -1000, lambda p: p + UP * 3, "dark", "dark")     # no deeper than the lining behind the skin
		# lamp and sensor housings either side of the hook's root
		y = 734 if side > 0 else 281
		line = [(11582, 0), (11622, 44), (11674, 64), (11760, 56), (11870, 26), (11960, 0), (11870, -26), (11760, -56), (11674, -64), (11622, -44)]
		foot, n = skin.meet([at(a, y + b, -1600) for a, b in line], UP)
		mound(m, "airframe", f"drop.{word}", foot, n.mean(0), 11, "tan", 30, middle=foot[[1, 2, 8, 9]].mean(0) + (foot[5] - foot[0]) * 0.08)
		hole, n = skin.meet([at(11652 + 26 * np.cos(t), y + 26 * np.sin(t), -1600) for t in np.linspace(0, 2 * np.pi, 14, endpoint=False)], UP)
		patch(m, "airframe", f"drop.hole.{word}", hole, n.mean(0), "dark", 12)
		for name, s, y, r in (("drain", 11908, 496, 24),):
			hole, n = skin.meet([at(s + r * np.cos(t), y + r * np.sin(t), -1600) for t in np.linspace(0, 2 * np.pi, 16, endpoint=False)], UP)
			mound(m, "airframe", f"{name}.{word}", hole, n.mean(0), 9, "gap", 18, top="dark", levels=3, sharp=0.4)
		# drain masts: a plate standing off the belly that narrows to a tail
		for k, (s, y, long) in enumerate(((12250, 484, 260), (12963, 490, 329)) if side > 0 else ((12341, 507, 260),)):
			z = [float(v) for v in skin.meet([[s, side * y, -1600.0], [s + long * 0.64, side * y, -1600.0]], UP)[0][:, 2]]
			rows = []
			for t, half, top, deep in ((0, 5, -8, 3), (0.08, 15, -8, 22), (0.2, 22, -8, 42), (0.58, 22, -8, 52), (0.66, 12, 10, 52), (1, 8, 20, 40)):
				skin_ = z[0] + (z[1] - z[0]) * min(t / 0.64, 1)
				rows.append([at(s + t * long, y + u * half, skin_ - top - v * (deep - top)) for u, v in ((-1, 0), (-1, 0.75), (-0.6, 1), (0.6, 1), (1, 0.75), (1, 0))])
			m.loft("airframe", f"mast.{word}.{k}", np.array(rows), "paint", closed=True, smooth=False)
			m.cap("airframe", f"mast.end.{word}.{k}", rows[-1], "dark", rows[0][0])
	# port's aft one is only a stub, cut off aslant at the back (commons8e3f3157ea, commons37c4f91293)
	(foot,), _ = skin.meet([[13120.0, -608.0, -1600.0]], UP)
	round_ = np.linspace(0, 2 * np.pi, 20, endpoint=False)
	rows = [np.stack([13120 + 46 * k * np.cos(round_) - lean * (np.cos(round_) + 1) / 2, -608 + 27 * k * np.sin(round_), np.full(20, foot[2] - d) + rise * (np.cos(round_) + 1) / 2], -1) for k, d, lean, rise in ((1.06, -8, 0, 0), (1, 6, 0, 0), (0.94, 40, 22, 12), (0.86, 45, 24, 14), (0.74, 45, 24, 14))]
	m.loft("airframe", "stub", np.array(rows), "paint", closed=True, inside=foot)
	m.loft("airframe", "stub.bore", np.array([rows[-1], rows[-1] * [1, 1, 0] + [0, 0, foot[2] - 8]]), "dark", closed=True, inside=rows[-1].mean(0), inward=True)
	m.cap("airframe", "stub.end", rows[-1] * [1, 1, 0] + [0, 0, foot[2] - 8], "dark", foot + UP * 60)
	# the anti-collision lamp under the starboard corner of the intake
	foot, n = skin.meet([(5331 + 187 * a, 605 + 55 * b, -1600) for a, b in ((0, 0), (0.2, 0.8), (0.5, 1), (0.8, 0.8), (1, 0), (0.8, -0.8), (0.5, -1), (0.2, -0.8))], UP)
	mound(m, "airframe", "beacon.belly", foot, n.mean(0), 42, "steel", 24, top="strobe")
	# the blade aerial to port, canted out a little as the belly is (four photos)
	root, _ = skin.meet([(5512, -600, -1600), (5722, -600, -1600)], UP)
	fin(m, "airframe", "aerial.belly", [root[0] + [0, 0, 8], root[1] + [0, 0, 8], (5698, -648, -1344), (5520, -648, -1344)], (0, 1, -0.2), 27, "aerial", tip=0.75)
	hole, n = skin.meet([(7469 + 20 * np.cos(t), -770 + 20 * np.sin(t), -1600) for t in np.linspace(0, 2 * np.pi, 14, endpoint=False)], UP)
	patch(m, "airframe", "hole.belly", hole, n.mean(0), "dark", 2.5)


def flank(m, skin):
	# The outlet over the port wing's root, sooty inside (flickr48390065017, flickr48379482936 and dvids8904926 agree to 10 mm)
	line = [(8342, -501), (8341, -477), (8357, -452), (8380, -436), (8416, -428), (8478, -430), (8518, -448), (8541, -478), (8554, -517), (8490, -514), (8415, -509)]
	sunk(m, "airframe", "outlet.flank", line, lambda v: np.asarray(v)[:, [0, 2]], lambda f, n, c: f == "paint" and c[1] < -850 and n[1] < 0, lambda p: np.column_stack([p[:, 0] - 40, np.full(len(p), -893.0), p[:, 2] - 6]), "soot", "dark")     # the duct passes just behind


def hook(m, skin):
	# The emergency hook: a straight bar in a groove under the belly, wide at its end over a claw that faces aft, let down by
	# its own spring. Its end's corners are crossed from mod45166135's original and ppBertinelli38 (to 3 mm), its hinge's
	# stations are from two photos from below. How far it is let down is a guess: until the claw would meet the runway under free legs
	pin = np.array([12165.0, 0, -1150])
	node = m.joint("hook", pin, None, "rotate", (0, 1, 0), "hook", [[0, 0], [1, 1.157]])
	bar = [(12143, 12, -1138, -1160), (12150, 24, -1131, -1167), (12168, 27, -1127, -1172), (12190, 26.5, -1124, -1168), (12206, 20, -1121, -1150), (12222, 18, -1118, -1140), (12262, 13.5, -1110, -1130), (12330, 11.5, -1103, -1121), (13340, 11.5, -1040, -1060), (13849, 11.5, -1010, -1030)]
	end = [(13846, 21.5, -985, -1032), (13849, 22.5, -978, -1032), (13880, 23.5, -960, -1016), (13909, 24, -950, -1002), (13914, 23, -948, -998)]
	toe = [(13906, 16, -988, -1003), (13928, 13.5, -970, -985), (13958, 10.5, -946, -959), (13978, 8, -930, -941), (13983, 6, -929, -937)]
	for name, line, finish in (("bar", bar, "hook"), ("end", end, "hook"), ("toe", toe, "hook")):
		rows = []
		for s, half, high, low in line:
			c = min(3.0, half * 0.3)
			rows.append([[s, y, z] for y, z in ((-half, low + c), (-half, high - c), (-half + c, high), (half - c, high), (half, high - c), (half, low + c), (half - c, low), (-half + c, low))])
		rows = np.array(rows, float)
		m.loft(node, f"hook.{name}", rows, finish, closed=True, smooth=False)
		m.cap(node, f"hook.{name}.front", rows[0], finish, rows[2].mean(0))
		m.cap(node, f"hook.{name}.back", rows[-1], finish, rows[-3].mean(0))
	m.tube(node, "hook.toe.hole", [(13924, 0, -978), (13930.5, 0, -987.5)], 2.6, "gap", columns=8)
	# the claw across it: a groove for the cable between two lips, the lower the wider and round at its ends
	for name, line, half, finish in (
		("lip.low", [(13950, -943), (13953, -949), (13948, -955), (13889, -961), (13880, -955), (13882, -940), (13925, -937)], 63.0, "hook"),
		("groove", [(13931, -910), (13913, -917), (13904, -926), (13904, -936), (13912, -943), (13880, -943), (13876, -910)], 53.0, "shoe"),
		("lip.high", [(13938, -880), (13942, -886), (13940, -907), (13931, -913), (13876, -912), (13884, -884)], 56.0, "hook"),
	):
		line, rows = np.array(line, float), []
		middle = line.mean(0)
		ends = [(half, 0.3), (half - 0.8, 0.52), (half - 2.6, 0.76), (half - 5, 0.93), (half - 8, 1.0)]
		for y, k in [(-y, k) for y, k in ends] + ends[::-1]:
			p = middle + (line - middle) * k
			rows.append(np.column_stack([p[:, 0], np.full(len(p), y), p[:, 1]]))
		rows = np.array(rows)
		m.loft(node, f"hook.{name}", rows, finish, closed=True)
		m.cap(node, f"hook.{name}.left", rows[0], finish, rows[3].mean(0))
		m.cap(node, f"hook.{name}.right", rows[-1], finish, rows[-4].mean(0))
	for side in (-1, 1):
		m.box(node, f"hook.cheek.{side}", (13888, side * 29, -968), (20, 1.6, 26), "shoe", bevel=0.8)
		m.box(node, f"hook.eye.{side}", (12158, side * 11, -1171), (6, 4, 3), "gap")
	m.tube(node, "hook.pin", [pin - [0, 30, 0], pin + [0, 30, 0]], 9, "steel", columns=12)
	top = lambda s, y: float(skin.meet([[s, y, -1600.0]], UP)[0][0, 2])
	# its hinge: two cheeks either side of a dark pocket, and outside each a cup, open aft, over the pin's head
	zs = {(s, y): top(s, y) for s in (12098, 12128, 12205, 12330) for y in (34, 40, 63)}
	for side in (-1, 1):
		word = "left" if side < 0 else "right"
		plate = np.array([(12128, zs[12128, 34] + 6), (12131, -1160), (12142, -1172), (12160, -1174), (12200, -1165), (12328, zs[12330, 34] - 2), (12330, zs[12330, 34] + 6)], float)
		sheet = lambda y: np.column_stack([plate[:, 0], np.full(7, side * y), plate[:, 1]])
		m.loft("airframe", f"hook.lug.{word}", np.array([sheet(29.0), sheet(38.5)]), "paint", closed=True, smooth=False)
		for y, back in ((29.0, 50), (38.5, 10)):
			m.cap("airframe", f"hook.lug.{word}.{y}", sheet(y), "paint", (12180, side * back, -1145))
		rows, inner = [], []
		for s, a, b in ((12098, zs[12098, 40] - 1, 0), (12112, -1149, 1), (12130, -1157, 1), (12205, -1159, 1)):
			up, out = zs[12205, 63] + 6 if s == 12205 else zs[12128, 63] + 6 if s >= 12112 else zs[12098, 63] + 6, 63 - (0 if b else 6)
			rows.append([[s, side * y, z] for y, z in ((38, up), (38, a), (out - 6, a), (out - 1.5, a + 2), (out, a + 7), (out, up))])
		rows = np.array(rows, float)
		m.loft("airframe", f"hook.cup.{word}", rows, "paint", inside=(12150, side * 50, -1130), smooth=False)
		lip = rows[-1] * [1, 1, 1] + np.array([[0, side * k, up] for k, up in ((2.5, 0), (2.5, 2.5), (-1, 2.5), (-2, 2), (-2.5, 0), (-2.5, 0))])
		m.loft("airframe", f"hook.cup.lip.{word}", np.array([rows[-1], lip]), "paint", facing=(1, 0, 0), smooth=False)
		deep = lip - [66, 0, 0]
		m.loft("airframe", f"hook.cup.inside.{word}", np.array([lip, deep]), "dark", inside=(12170, side * 50, -1130), inward=True, smooth=False)
		m.cap("airframe", f"hook.cup.back.{word}", deep, "dark", (12100, side * 50, -1135))
		m.loft("airframe", f"hook.cup.roof.{word}", np.array([[[s, side * y, top(s, y) - 1.5] for y in (38, 50, 62)] for s in (12112, 12150, 12190, 12232)]), "dark", facing=(0, 0, -1), smooth=False)
		m.tube("airframe", f"hook.pin.head.{word}", [(12165, side * v, -1144) for v in (38, 50, 53)], [9, 9, 6], "steel", columns=8)
	# the strut that lies ahead of its hinge, on a dark fitting (mod45157164 and dvids5605044, both RAF; ppBertinelli38's Italian jet has none)
	z = top(11944, 0)
	m.tube("airframe", "hook.strut", [(11936, 0, z - 12), (11944, 0, z - 14), (12100, 0, -1153), (12141, 0, -1153)], [7, 10, 10, 8], "hook", columns=12)
	m.box("airframe", "hook.strut.foot", (11944, 0, z - 8), (15, 14, 14), "gap", bevel=4)

	def opening(name, line, high):
		# cut through the skin and its dark inside, with walls up to high(points round it)
		line = np.array(line, float)
		loop = [line[0]]
		for a, b in zip(line, np.roll(line, -1, 0)):
			n = max(int(np.ceil(np.linalg.norm(b - a) / 60)), 1)
			loop += [a + (b - a) * k / n for k in range(1, n + 1)]
		loop = np.array(loop[:-1])
		foot, _ = skin.meet(np.column_stack([np.minimum(loop[:, 0], 13519.9), loop[:, 1], np.full(len(loop), -1600.0)]), UP)
		for finish in ("paint", "dark"):
			mesh.cut(m.part("airframe"), line, lambda v: np.asarray(v)[:, :2], lambda f, n, c: f == finish and (abs(n[2]) > 0.6 or c[0] > 13500) and -1150 < c[2] < -990, spare=finish == "dark")
		return foot, np.column_stack([foot[:, :2], high(foot)])

	# the pocket and the groove its bar lies in, and its slot through the skin's end
	for name, line in (("pocket", [(12134, -29), (12134, 29), (12332, 29), (12332, -29)]), ("groove", [(12331, -18), (12331, 18), (13340, 18), (13340, -18)])):
		foot, roof = opening(name, line, lambda p: p[:, 2] + 36)
		m.loft("airframe", f"hook.{name}", np.array([foot, roof]), "dark", closed=True, inside=foot.mean(0), inward=True, smooth=False)
		if name == "groove":
			aft = [[13341.0, y, z] for y in (-18, 18) for z in (foot[foot[:, 0] > 13339, 2].min(), roof[foot[:, 0] > 13339, 2].max())]
			m.loft("airframe", "hook.groove.aft", np.array(aft).reshape(2, 2, 3), "dark", facing=(1, 0, 0), smooth=False)     # its end's other side, seen up the slot
		a = np.linspace(line[0][0], line[2][0], 14)
		m.loft("airframe", f"hook.{name}.roof", np.array([[[s, y, top(s, 0) + 36] for y in (-line[2][1], line[2][1])] for s in a]), "dark", facing=(0, 0, -1), smooth=False)
	line = np.array([(13337, -46), (13337, 46), (13343, 56), (13356, 60), (13530, 52.5), (13530, -52.5), (13356, -60), (13343, -56)], float)
	foot, roof = opening("slot", line, lambda p: np.maximum(p[:, 2] + 4, np.interp(p[:, 0], [13340, 13850], [-1029, -944]) + 14 * np.interp(p[:, 0], [13340, 13400], [0.4, 1])))
	keep = foot[:, 0] < 13519
	order = np.argsort(np.arctan2(foot[keep, 1], 13420 - foot[keep, 0]))
	m.loft("airframe", "slot.wall", np.array([foot[keep][order], roof[keep][order]]), "dark", inside=(13450, 0, foot[:, 2].mean() + 5), inward=True, smooth=False)


# The half sunk rounds' noses and their axes' slopes out and up along them (starboard). The aft pair from AIM-120s in
# mod45157164. The fore pair where its trough's walls leave it room from end to end, its launcher's straps still reach
# round it and its inner fin lies as close under the belly as the aft's: the same photo shows a round there, along the one
# line that would tell its height from its distance out
RECESSED = {"fore": ((4875.0, 916.5, -1060.0), (0.0162, -0.0213)), "aft": ((9616.0, 1050.0, -1215.8), (-0.0016, 0.026))}
# Each pair's launcher: where its fore strap stands and the lip it hinges on, which wall carries it (1 the inner, -1 the
# outer), and in the wall windows, their corners as (station aft of the fore strap, degrees round the round's axis from
# straight up toward that wall), how deep and what lies behind; and how far round its round hangs, a fin upright in the
# tail's slot. Fore from dvids9117878 and three photos from below, aft
# from the same three (commons37c4f91293, dvids5605044, commons8e3f3157ea), which show it the fore's turned to the other wall
STRAPS = (0.0, 825.0)
box = lambda a, b, low, high: [(a, low), (b, low), (b, high), (a, high)]
LAUNCHER = {
	"fore": {"base": 6470.0, "wall": 1, "roll": 53.7, "hinge": 3, "straps": (-62, 90), "links": (), "bars": ((28, 262, 39, 21, 0, 9), (502, 775, 61, 23, 28, 9)), "ram": 72, "pin": 56, "shoe": 93, "knob": (268, 812), "plate": (490, 695, 812, 20), "rear": (42, 87), "steps": (1721, 2100),
		"windows": {"slot": ([(224, 61), (229, 76), (200, 76)], 14, "dark"), "foot": ([(246, 48), (344, 44.5), (352, 73.5), (345, 94), (252, 94)], 34, "dark"), "end": (box(456, 500, 58, 77), 14, "dark"),
			"roof": (box(141, 478, 4, 16), 45, "dark"), "tail": (box(1742, 2090, 1.5, 16), 95, "dark")}},
	"aft": {"base": 11157.0, "wall": -1, "roll": 45.0, "hinge": 4, "straps": (-68, 60), "links": (-20.0, 48.0), "bars": ((530, 775, 38, 15, 10, 16),), "ram": 38, "pin": 24, "shoe": 57, "knob": (283, 1182), "plate": (528, 733, 1188, 18), "rear": (18, 60), "steps": (),
		"windows": {"beam": (box(28, 173, 11, 21), 6, "amber"), "foot": ([(175, 14), (296, 12), (314, 34), (300, 54), (182, 54)], 34, "dark"), "end": (box(475, 527, 36, 50), 14, "dark"),
			"roof": (box(159, 490, -12.5, -1.5), 30, "dark"), "tail": (box(1773, 2125, -7, 3), 115, "dark")}},
}


def launchers(m, whole):
	# The four ejectors behind the troughs' walls: two pale straps that hold the round from above, hinged in a notch of the
	# trough's far lip, and between them an amber beam, the foot that thrusts the round out and the bar aft of it; slots in
	# the roof for the round's hangers and its upper fin; and on the belly beside the lip a sunk plate of connectors
	for name, spec in LAUNCHER.items():
		(nose, out, up), slope = RECESSED[name]
		base, turn = spec["base"], spec["wall"]
		for side, word in SIDES:
			tag = f"{name}.{word}"
			skin = whole.around([base - 100, min(side * 650, side * 1400), -1400], [base + 2300, max(side * 650, side * 1400), -850])
			middle = lambda s: np.stack([s, side * (out + slope[0] * (s - nose)), up + slope[1] * (s - nose)], -1)
			ray = lambda a: np.stack([0 * a, -side * turn * np.sin(np.radians(a)), np.cos(np.radians(a))], -1)

			def wall(s, a, sunk=0.0):     # on the trough's wall round the round's axis, or as far behind it
				at, way = middle(np.float64(s)), ray(np.float64(a))
				return skin.meet([at], way)[0][0] + way * sunk

			def polar(v):
				v = np.asarray(v, float)
				off = (v - middle(v[:, 0]))[:, 1:] * [-side * turn, 1]
				return np.column_stack([v[:, 0], 1.75 * np.degrees(np.arctan2(off[:, 0], off[:, 1]))])

			def near(finish, normal, at):
				off = at - middle(at[0])
				if finish == "dark":     # the lining inside the skin's end, which would stand across a window
					return at[0] > 12800 and np.linalg.norm(off) < 190 and normal @ off > 40
				return finish == "paint" and np.linalg.norm(off) < 185 and normal @ off < 0

			for part, (corners, deep, behind) in spec["windows"].items():
				at = np.array([(base + s, a) for s, a in corners], float)
				mesh.cut(m.part("airframe"), at * [1, 1.75], polar, near)
				line = np.vstack([a + (b - a) * np.linspace(0, 1, max(int(np.ceil(np.hypot(*((b - a) * [1, 1.75])) / 14)), 1), endpoint=False)[:, None] for a, b in zip(at, np.roll(at, -1, 0))])
				loop, floor = (np.array([wall(s, a, d) for s, a in line]) for d in (0, deep))
				m.loft("airframe", f"launcher.{part}.wall.{tag}", np.array([loop, floor]), "paint" if behind == "amber" else "dark", closed=True, inside=floor.mean(0), inward=True, smooth=False)
				rows = np.unique(np.concatenate([np.linspace(at[:, 0].min(), at[:, 0].max(), 9), at[:, 0]]))
				low, high = [], []
				for s in rows:     # the outline's reach at each station
					cross = [a[1] + (b[1] - a[1]) * (s - a[0]) / (b[0] - a[0]) for a, b in zip(at, np.roll(at, -1, 0)) if a[0] != b[0] and min(a[0], b[0]) - 1e-6 <= s <= max(a[0], b[0]) + 1e-6]
					low.append(min(cross)), high.append(max(cross))
				grid = np.array([[wall(s, a, deep) for a in np.linspace(l, h, 5)] for s, l, h in zip(rows, low, high)])
				m.loft("airframe", f"launcher.{part}.floor.{tag}", grid, behind, facing=-ray(at[:, 1].mean()))

			for k, s in enumerate(STRAPS):
				angles = np.linspace(*spec["straps"], 33)
				reach = [wall(base + s, a)[1:] - middle(base + s)[1:] for a in angles]
				reach = np.array([min(np.linalg.norm(r) - 1.0, 100.0) if np.isfinite(r).all() else 100.0 for r in reach])
				reach = np.maximum(np.convolve(np.pad(reach, 2, "edge"), np.ones(5) / 5, "valid"), 95.0)
				rings = []
				for a, r in zip(angles, reach):
					wide = 12.5 * min(1, 0.55 + 0.45 * np.sqrt(min(a - angles[0], angles[-1] - a) / 6))     # round at both ends
					rings.append([middle(base + s) + ray(a) * (r - d) + [x, 0, 0] for x, d in ((-wide, 6), (-wide, 2), (-wide + 2, 0), (wide - 2, 0), (wide, 2), (wide, 6), (wide - 2, 8), (-wide + 2, 8))])
				rings = np.array(rings)
				m.loft("airframe", f"launcher.strap.{tag}.{k}", rings, "gear", closed=True)
				for end, ring, on in (("a", rings[0], rings[1]), ("b", rings[-1], rings[-2])):
					m.cap("airframe", f"launcher.strap.{tag}.{k}.{end}", ring, "gear", on.mean(0))
				at = middle(base + s) + ray(46.0) * (reach[np.argmin(np.abs(angles - 46))] - 8)
				m.tube("airframe", f"launcher.bolt.{tag}.{k}", [at + ray(46.0) * 2, at - ray(46.0) * 1.5], 5.0, "dark", columns=10)
				for a in spec["links"]:     # and what it hangs on, its wall standing off it
					foot, top = wall(base + s, a, 4), middle(base + s) + ray(a) * (reach[np.argmin(np.abs(angles - a))] - 4)
					if np.linalg.norm(foot - top) > 14:
						m.box("airframe", f"launcher.link.{tag}.{k}.{'hinge' if a < 0 else 'brace'}", (foot + top) / 2, (np.linalg.norm(foot - top) / 2, 9, 4.5), "gear", axes=[ray(a), [1, 0, 0], np.cross(ray(a), [1, 0, 0])], bevel=1.5)
				lip = A._lower(np.array([base + s]))[0][spec["hinge"]]
				m.box("airframe", f"launcher.hinge.{tag}.{k}", (base + s, side * (lip[0] - 5 * turn), lip[1] + 9), (21, 9, 8), "dark", bevel=2)
				if not spec["links"]:     # its end turned in to the hinge
					m.tube("airframe", f"launcher.hinge.arm.{tag}.{k}", [rings[1].mean(0), np.array([base + s, side * (lip[0] - 5 * turn), lip[1] + 9])], 5.0, "gear", columns=8)

			# the bars fore and aft of the foot, standing off the wall, the aft one's fore end pale
			for n, (first, last, a, proud, pale, half) in enumerate(spec["bars"]):
				for part, one, two, finish, grow in (("bar", first + pale, last, "amber", 0), ("bar.fore", first, first + pale, "gear", 1.5)):
					if one == two:
						continue
					rings = []
					for s in np.linspace(base + one, base + two, 6 if part == "bar" else 2):
						at, way = wall(s, a), ray(np.float64(a))
						across = np.cross(way, [1.0, 0, 0])
						rings.append([at + way * d + across * x for x, d in ((-half - grow, 12), (-half - grow, 2 - proud), (2 - half - grow, -proud - grow), (half - 2 + grow, -proud - grow), (half + grow, 2 - proud), (half + grow, 12))])
					m.loft("airframe", f"launcher.{part}.{tag}.{n}", np.array(rings), finish, closed=True, smooth=False)
					for end, ring, on in (("a", rings[0], rings[1]), ("b", rings[-1], rings[-2])):
						m.cap("airframe", f"launcher.{part}.{end}.{tag}.{n}", np.array(ring), finish, np.mean(on, 0))
			# the dark clamp close behind the aft strap, two pads on a pale link
			low, high = spec["rear"]
			rings = [[wall(base + 868, a, -d) + [x, 0, 0] for x, d in ((-7, 4), (-7, 14), (7, 14), (7, 4))] for a in np.linspace(low, high, 9)]
			m.loft("airframe", f"launcher.rear.{tag}", np.array(rings), "gear", closed=True)
			for k, a in enumerate((low, high)):
				at, way = wall(base + 868, a), ray(np.float64(a))
				m.box("airframe", f"launcher.rear.pad.{tag}.{k}", at - way * 7, (13, 12, 13), "dark", axes=[[1, 0, 0], np.cross(way, [1, 0, 0]), way], bevel=3)

			foot = spec["ram"]
			way, at = ray(np.float64(foot)), middle(base + 296)
			m.tube("airframe", f"launcher.ram.{tag}", [wall(base + 296, foot, 33), at + way * 99, at + way * 96], 20.0, "gap", columns=18)
			m.tube("airframe", f"launcher.pad.{tag}", [at + way * 98, at + way * 95, at + way * 92, at + way * 91], [24, 25, 25, 23], "linkage", columns=20)
			pin = spec["pin"]
			m.tube("airframe", f"launcher.pin.{tag}", [wall(base + 322, pin, 33), wall(base + 322, pin, 6), wall(base + 322, pin, 4)], [14, 14, 12], "steel", columns=16)
			m.tube("airframe", f"launcher.pin.eye.{tag}", [wall(base + 322, pin, 5), wall(base + 322, pin, 3.4)], 5.5, "dark", columns=12)
			# its arm over the lip to a round foot on the belly
			s, y = spec["knob"]
			(seat,), (way,) = skin.meet([[base + s, side * y, -1600.0]], UP)
			m.tube("airframe", f"launcher.arm.{tag}", [wall(base + s, spec["shoe"] - 6, -4), (wall(base + s, spec["shoe"] - 6, -4) + seat) / 2 + way * 9, seat + way * 9], [7, 7, 7], "linkage", columns=10)
			m.tube("airframe", f"launcher.knob.{tag}", [seat - way * 2, seat + way * 10, seat + way * 14, seat + way * 15], [19, 19, 16, 12], "gap", columns=20)
			# the connectors, two rows under red caps in a sunk plate
			one, two, y, half = spec["plate"]
			corners = [(base + one + 14, y - half), (base + two - 14, y - half), (base + two, y - half + 10), (base + two, y + half - 10), (base + two - 14, y + half), (base + one + 14, y + half), (base + one, y + half - 10), (base + one, y - half + 10)]
			sunk(m, "airframe", f"launcher.plate.{tag}", np.array(corners) * [1, side], lambda v: np.asarray(v)[:, :2], lambda f, n, c: f == "paint" and n[2] < -0.4 and c[2] < -1040, lambda p: p + UP * 12, "paint", "gear")
			for k in range(7):
				spot = [base + one + 26 + (two - one - 52) * k / 6, side * (y + (half - 11) * (1 if k % 2 else -1)), -1600.0]
				(at,), (way,) = skin.meet([spot], UP)
				m.tube("airframe", f"launcher.plug.{tag}.{k}", [at - way * 13, at - way * 1, at + way * 1], [9.5, 9.5, 7], "red", columns=12)

			for k, s in enumerate(spec["steps"]):     # the frame round the tail slot stands a little proud of the wall
				rings = np.array([[wall(base + s, a, -d) + [x, 0, 0] for x, d in ((-6, -2), (-5, 3), (5, 3), (6, -2))] for a in np.linspace(-62, 62, 25)])
				rings = rings[np.isfinite(rings).all((1, 2))]     # the trough's far lip ends it
				m.loft("airframe", f"launcher.step.{tag}.{k}", np.array(rings), "paint", closed=True)


# --- wing ---------------------------------------------------------------------------
# The fairings over the flaperons' jacks: a deep U under the wing. Station -> its middle and half width; station -> its depth; the round of
# its lower edges as a share of what they can take; and how much wider it is at its foot. Each was fitted as one shape to its outline in four
# photos from below, two from the side, one from ahead and one from behind, 5 to 10 mm (references/research/fairings-2026-12-24)
INNER = {"nose": 9345.0, "tail": 12577.0, "line": [[9345, 2100, 3], [9450, 2100, 28], [9600, 2101, 51], [9790, 2103, 70], [10100, 2105, 80], [10600, 2107, 82], [11100, 2107, 85], [11600, 2107, 84], [12000, 2108, 78], [12150, 2109, 72], [12350, 2108, 62], [12500, 2107, 45], [12560, 2107, 26], [12577, 2107, 4]], "deep": [[9345, 3], [9450, 19], [9600, 66], [9790, 122], [10100, 174], [10600, 178], [11100, 178], [11600, 178], [12000, 158], [12150, 126], [12350, 62], [12500, 26], [12577, 4]], "round": [[9345, 0.95], [9800, 0.36], [10800, 0.4], [12100, 0.95], [12577, 0.9]], "flare": 0.02}
OUTER = {"nose": 10689.0, "tail": 12680.0, "line": [[10689, 3745, 3], [10780, 3745, 32], [10900, 3745, 53], [11050, 3745, 72], [11250, 3745, 84], [11550, 3746, 88], [11850, 3748, 82], [12080, 3749, 69], [12200, 3749, 61], [12350, 3748, 46], [12530, 3747, 26], [12680, 3747, 4]], "deep": [[10689, 3], [10780, 31], [10900, 67], [11050, 106], [11250, 142], [11550, 168], [11850, 163], [12080, 149], [12200, 138], [12350, 99], [12530, 50], [12680, 5]], "round": [[10689, 0.95], [11050, 0.75], [11600, 0.7], [12200, 0.95], [12680, 0.95]], "flare": 0.17}
TUBES = {"pitch": 92.8, "rows": ((11024.0, 2100.0), (10976.0, 2154.0))}     # the flares' two staggered rows of eight in the inner one: the last tube's station and how far out each row lies (two photos, both sides, 10 mm)


def actuators(m, wings):
	# Each fairing in two, its tail riding on the flaperon
	quarter = np.linspace(0, np.pi / 2, 8)
	for spec, name in ((INNER, "inner"), (OUTER, "outer")):
		line, deep, turn = A.curved(spec["line"]), A.curved(spec["deep"]), np.array(spec["round"]).T
		def sizes(s):
			y, w = line(s)
			d = float(deep(s))
			return y, w, d, float(np.interp(s, *turn)) * min(w, d)
		for side, word in SIDES:
			skin = wings[word]
			hinge = float(np.interp(line(11800.0)[0], [1319, 3241, 5219], [12057, 12170, 12287]))
			for node, first, last in ((f"wing_{word}" if name == "inner" else f"wing_outer_{word}", spec["nose"], hinge - 6), (f"flaperon_{name}_{word}", hinge + 4, spec["tail"])):
				if node.startswith("wing"):
					stations = np.concatenate([[first, first + 14, first + 34], np.linspace(first + 60, last, 34)])
				else:
					stations = np.concatenate([np.linspace(first, last - 60, 12), [last - 40, last - 24, last - 11, last - 3, last]])
				rows = []
				for s in stations:
					y, w, d, r = sizes(s)
					if not node.startswith("wing"):     # the tail's front end a little within the fixed part, which it turns into as the flaperon goes down
						tuck = 5 * (1 - A.ease(s, first, first + 180))
						w, d, r = w - tuck, d - tuck, r - tuck
					out = np.concatenate([[-w * (1 + spec["flare"])], -w + r * (1 - np.cos(quarter)), (w - r * (1 - np.cos(quarter)))[::-1], [w * (1 + spec["flare"])]])
					down = np.concatenate([[-10.0], d - r + r * np.sin(quarter), (d - r + r * np.sin(quarter))[::-1], [-10.0]])     # its foot inside the wing
					rows.append([[s, side * (y + a), skin.under(s, side * (y + a)) - b] for a, b in zip(out, down)])
				rows = np.array(rows)
				middle = (float(stations.mean()), side * float(line(stations.mean())[0]), -780.0)
				part = f"jack.{name}.{'fore' if node.startswith('wing') else 'aft'}.{word}"
				m.loft(node, part, rows, "paint", inside=middle)
				m.cap(node, f"{part}.end", rows[-1] if node.startswith("wing") else rows[0], "gap", rows[len(rows) // 2].mean(0))
			if name == "inner":   # the dispenser's tubes, open below and round the outer edge
				def laid(s, y):     # a place on the fairing's own skin
					c, w, d, r = sizes(s)
					over = np.clip(abs(y - c) - (w - r), 0, r * 0.995)
					return [s, side * y, skin.under(s, side * y) - (d - r) - float(np.sqrt(r * r - over * over)) - 2.5]
				for k, (last, y) in enumerate(TUBES["rows"]):
					for i in range(8):
						s = last - TUBES["pitch"] * i
						rings = [[laid(s + 36 * u * np.cos(t), y + 30 * u * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 18, endpoint=False)] for u in (1, 0.75, 0.5, 0.25, 0.02)]
						m.loft(f"wing_{word}", f"dispenser.{word}.{k}.{i}", np.array(rings), "dark", closed=True, facing=(0, 0, -1), smooth=False)


class Wing:
	# The wing's underside, asked how high it is at a place
	def __init__(self, side):
		self.y, self.s = np.concatenate([np.linspace(960, 1400, 60)[:-1], np.linspace(1400, 5200, 56)]), np.linspace(0.002, 0.999, 120)
		y, k = np.broadcast_arrays(self.y[:, None], self.s[None])
		self.p = A.wing(y, k, -1)

	def under(self, s, y):
		y = abs(y)
		k = int(np.clip(np.searchsorted(self.y, y), 1, len(self.y) - 1))
		low, high = (np.interp(s, r[:, 0], r[:, 2]) for r in self.p[[k - 1, k]])
		return float(low + (high - low) * np.clip((y - self.y[k - 1]) / (self.y[k] - self.y[k - 1]), 0, 1))


def slats(m, wings):
	# The slots the slats' tracks come out of, and the plates beside three of them
	for side, word in SIDES:
		out, back = np.array([0.796, 0.605 * side, 0]), np.array([0.605, -0.796 * side, 0])
		place = lambda p: np.array([p[0], p[1], wings[word].under(p[0], p[1])])
		node = lambda y: f"wing_{word}" if y < A.SHAPE["slat"]["cuts"]["split"] else f"wing_outer_{word}"     # either side of where a wing breaks
		for k, (s, y) in enumerate(A.SHAPE["slat"]["covers"]):
			m.box(node(y), f"track.cover.{word}.{k}", place([s, side * y]) + [0, 0, -4], (75, 46, 6), "paint", axes=[back, out, UP], bevel=2)
		for k, (s, y, length, width) in enumerate(A.SHAPE["slat"]["tracks"]):
			at, a, b = np.array([s, side * y, 0]), length / 2 + 7, width / 2 + 7
			patch(m, node(y), f"track.slot.{word}.{k}", [place(at + back * u + out * v) for u, v in ((-a, -b), (a, -b), (a, b), (-a, b))], DOWN, "dark", 1.5)


def pods(m):
	for side, word in SIDES:
		node = f"pod_{word}"
		middle = np.array([12041.0, side * 5376, -835])
		out = np.array([0, side, 0.0])
		foot = [middle + [a, side * (112 - abs(b) * 0.2), b] for a, b in ((-150, 0), (-90, 22), (0, 30), (90, 22), (170, 0), (90, -22), (0, -30), (-90, -22))]
		mound(m, node, f"pod.light.{word}", foot, out, 34, "pod", 24)
		lens = [middle + [a, side * 136, b] for a, b in ((-66, -8), (-30, -17), (10, -17), (10, 17), (-30, 17), (-66, 8))]
		mound(m, node, f"pod.lens.{word}", lens, out, 16, "starboard" if side > 0 else "port", 18)
		# two blisters on the outer side, high on the port pod and low on the starboard (dvids8904926, flickr52055024731)
		shape = A.SHAPE[node]
		axis, radius = A.curved(shape["axis"]), A.curved(shape["radius"])
		# and four formation strips, two above the light and two below it (dvids8904926's pod, the lower two on flickr52055024731's)
		for k, (first, last, turn) in enumerate(((12092, 12188, 0.80), (12242, 12382, 0.80), (12092, 12188, -0.68), (12242, 12382, -0.68))):
			rows = []
			for s in np.linspace(first, last, 5):
				(y, up), r = axis(s), float(radius(s)) + 2.0
				rows.append([[s, side * (y + r * np.cos(a)), up + r * np.sin(a)] for a in turn + np.linspace(-0.26, 0.26, 7)])
			m.loft(node, f"pod.strip.{word}.{k}", np.array(rows), "lights", inside=[(first + last) / 2, side * 5360, -835])
		for k, (s, z) in enumerate(((11230, -773), (12722, -743)) if side < 0 else ((11225, -900), (12985, -878))):
			(y, up), r = axis(s), float(radius(s))
			rise = np.clip((z - up) / r, -0.9, 0.9)
			away = np.array([0, side * np.sqrt(1 - rise * rise), rise])
			round_ = np.array([0, -side * rise, np.sqrt(1 - rise * rise)])
			foot = [np.array([s, side * y, up]) + away * (r - b * b / (2 * r)) + round_ * b + [a, 0, 0] for a, b in ((-70, 0), (-40, 26), (0, 32), (40, 26), (74, 0), (40, -26), (0, -32), (-40, -26))]
			mound(m, node, f"pod.blister.{word}.{k}", foot, away, 26, "pod", 20)
		fin(m, node, "pod.mast", [middle + [-60, 0, -108], middle + [90, 0, -108], middle + [110, 0, -168], middle + [40, 0, -168]], OUT, 30, "paint", 0.8)
		if side > 0:   # the decoys' two covers in the flat rear end
			for k, (y, z, r) in enumerate(((26, -46, 62), (-34, 52, 48))):
				at = np.array([13168.0, side * 5352 + y, -806 + z])
				ring = [at + r * np.array([0, np.cos(t), np.sin(t)]) for t in np.linspace(0, 2 * np.pi, 20, endpoint=False)]
				mound(m, node, f"pod.cover.{k}", ring, (1, 0, 0), 16, "gap" if k else "steel", 20, sharp=0.6, sunk=4)
				m.cap(node, f"pod.cover.back.{k}", smooth(ring, 20) - [4, 0, 0], "gap" if k else "steel", at + [1000, 0, 0])


# --- spine ---------------------------------------------------------------------------
def vents(m, skin):
	# The shallow outlets either side of the tail, under the rudder: five photos fix the port one, two the other
	for side, word in SIDES:
		line = [(13586, 40), (13661, 34), (13655, -62), (13580, -58)]
		foot, n = skin.meet([(s, side * 900.0, z) for s, z in line], (0, -side, 0))
		sunk(m, "airframe", f"vent.tail.{word}", line, lambda v: np.asarray(v)[:, [0, 2]], lambda f, n, c: f == "paint" and c[1] * side > 0 and n[1] * side > 0.3,
			lambda p: p + np.column_stack([np.full(len(p), 3.0), -side * np.interp(p[:, 0], [13580, 13661], [9, 46]), np.zeros(len(p))]), "bay", "bay")
		edge = foot[1:3] + [2, side * 3, 0]
		m.tube("airframe", f"vent.tail.lip.{word}", [edge[0], edge[1]], 4, "bare", columns=8)


def spine(m, skin):
	ring = lambda s, r, z: [np.array([s + r * np.cos(t), r * np.sin(t), z]) for t in np.linspace(0, 2 * np.pi, 22, endpoint=False)]
	mound(m, "airframe", "beacon.spine.base", ring(9262, 62, 494), UP, 16, "steel", 24, sharp=0.5, levels=3)
	mound(m, "airframe", "beacon.spine", ring(9264, 42, 508), UP, 62, "strobe", 24, sharp=0.7)
	# the pale disc lies along the spine, which falls away aft: laid level, its front went under the skin
	fore, aft = (np.array([s, 0.0, float(A.CROWN(s))]) for s in (6273 - 38, 6273 + 38))
	along = (aft - fore) / np.linalg.norm(aft - fore)
	out = np.array([-along[2], 0.0, along[0]])
	foot = [(fore + aft) / 2 - out + 38 * (np.cos(t) * along + np.sin(t) * np.array([0, 1.0, 0])) for t in np.linspace(0, 2 * np.pi, 22, endpoint=False)]
	mound(m, "airframe", "spine.disc", foot, out, 7, "lens", 20, sharp=0.5, levels=3)


def airbrake(m):
	# The well under the airbrake, the plate's ribbed inner face and its jack
	import exterior as E
	share = np.linspace(0, 0.985, 13)
	rows, floor = [], []
	for k in np.linspace(0, 1, 24):
		s = E.BRAKE_LOBE(share) + 20 + (E.BRAKE_WELL - E.BRAKE_LOBE(share) - 20) * k     # from the plate's front, lobes and all
		top = E.on_spine(s, share)
		rows.append(top - [0, 0, 10] - np.column_stack([share * 0, top[:, 1] * 0.03, share * 0]))
		low = top.copy()
		depth = np.interp(s, [6330, 6500, 7600, E.BRAKE_WELL], [70, 150, 190, 90])
		low[:, 1] *= 0.80
		low[:, 2] = np.minimum(top[:, 2] - 40, top[0, 2] - depth - 40 * share ** 2)
		floor.append(low)
	rows, floor = np.array(rows), np.array(floor)
	m.pair("airframe", "brake.floor", floor, "bay", inside=(7300, 0, -3000))
	for side, word in SIDES:
		q = np.array([1, side, 1])
		m.loft("airframe", f"brake.side.{word}", np.stack([floor[:, -1] * q, rows[:, -1] * q], 1), "bay", facing=(0, -side, 0.2))
		for k, way in ((0, (1, 0, 0)), (-1, (-1, 0, 0))):
			m.loft("airframe", f"brake.end.{word}.{k}", np.stack([floor[k] * q, rows[k] * q]), "bay", facing=way)
	# its rim: a black seal down from the skin's edge, then in to the well's wall
	along = np.linspace(0, 1, 24)
	beside = E.BRAKE_LOBE(0.985) + 20 + (E.BRAKE_WELL - E.BRAKE_LOBE(0.985) - 20) * along
	rims = {"front": (E.BRAKE_LOBE(share), share, rows[0], (1, 0, 0.4)), "rear": (E.BRAKE_REAR(share), share, rows[-1], (-1, 0, 0.4)), "side": (beside, np.ones(24), rows[:, -1], (0, -1, 0.4))}
	for name, (s, v, wall, way) in rims.items():
		skin = E.on_spine(s, v)
		edge = np.array([skin, skin * [1, 0.985, 1] - [0, 0, 16], wall])
		for side, word in SIDES:
			m.loft("airframe", f"brake.rim.{name}.{word}", edge * [1, side, 1], lambda i, j: ("seal", "bay")[i], facing=np.array(way) * [1, side, 1])
	panel = m.part("airbrake")
	mesh.plate(mesh.whole(panel, "airbrake"), "airbrake", 14.0, "bay", "seal")
	for s in np.linspace(6700, 8200, 9):   # its ribs
		top = E.on_spine(np.full(13, s), np.linspace(0, 0.93, 13)) - [0, 0, 15]
		for side, word in SIDES:
			q = np.array([1, side, 1])
			a = np.stack([top * q, (top - [0, 0, 26]) * q])
			for way in (-1, 1):
				m.loft("airbrake", f"brake.rib.{word}.{s:.0f}.{way}", a + [way * 5, 0, 0], "bay", facing=(way, 0, 0))
			m.loft("airbrake", f"brake.rib.foot.{word}.{s:.0f}", np.array([a[1] - [5, 0, 0], a[1] + [5, 0, 0]]), "bay", facing=DOWN)
			m.loft("airbrake", f"brake.rib.end.{word}.{s:.0f}", np.array([a[:, -1] - [5, 0, 0], a[:, -1] + [5, 0, 0]]), "bay", facing=(0, side, 0))
	foot, pin = np.array([7990.0, 0, 560]), np.array([7040.0, 0, float(A.CROWN(7040)) - 42])
	hinge = m.joints["airbrake"]
	turn = lambda t: rig.turning(hinge["axis"], t) @ (pin - hinge["at"]) + hinge["at"]
	first = pin - foot
	keys, slid = [], []
	for t, out in hinge["keys"]:
		v = turn(out) - foot
		keys.append([t, round(float(np.arctan2(np.cross(first, v)[1], first @ v)), 5)])
		slid.append([t, round(float(np.linalg.norm(v) - np.linalg.norm(first)), 3)])
	way = first / np.linalg.norm(first)
	jack = m.joint("airbrake_actuator", foot, None, "rotate", (0, 1, 0), "speedbrake", keys)
	rod = m.joint("airbrake_actuator_rod", foot, jack, "slide", way, "speedbrake", slid)
	length = float(np.linalg.norm(first))
	m.tube(jack, "brake.jack", [foot - way * 30, foot + way * (length - 60)], 38, "gear", columns=16)
	m.tube(rod, "brake.rod", [foot + way * 60, foot + way * length], 24, "oleo", columns=14)
	m.box("airframe", "brake.jack.foot", foot - [0, 0, 50], (60, 60, 60), "bay", bevel=8)


def gills(m, skin):
	# The louvres over each wing's root, cut through the skin: a floor rising aft behind each, dark under its front edge
	g = A.FACTS["layout"]["gills"]
	fronts = np.array([*g["front"][:2], *(g["front"][2] + g["pitch"] * np.arange(g["count"]))])
	share = np.clip((fronts - g["front"][2]) / (g["pitch"] * (g["count"] - 1)), 0, 1)
	tops = g["top"]["first"] + (g["top"]["last"] - g["top"]["first"]) * share
	tops[:2] = g["top"]["short"]
	feet = g["foot"]["first"] + (g["foot"]["last"] - g["foot"]["first"]) * share
	wide, deep = g["wide"], g["deep"]
	turn = np.radians([0, 30, 60, 90])
	for side, word in SIDES:
		inward = np.array([0, -side, 0.0])
		for k, (front, top, foot) in enumerate(zip(fronts, tops, feet)):
			round_ = 9.0
			outline = np.array([[a + round_ * (x * np.cos(q) - y * np.sin(q)), b + round_ * (x * np.sin(q) + y * np.cos(q))]
				for (a, b), (x, y) in (((front + wide - round_, top - round_), (1, 0)), ((front + round_, top - round_), (0, 1)), ((front + round_, foot + round_), (-1, 0)), ((front + wide - round_, foot + round_), (0, -1))) for q in turn])
			mesh.cut(m.part("airframe"), outline, lambda v: np.asarray(v)[:, [0, 2]], lambda f, n, c: f == "paint" and n[1] * side > 0.5 and c[1] * side > 700)
			edge = np.vstack([a + (b - a) * np.linspace(0, 1, max(int(np.ceil(np.linalg.norm(b - a) / 12)), 1), endpoint=False)[:, None] for a, b in zip(outline, np.roll(outline, -1, 0))])
			loop = skin.meet([[s, side * 1500.0, z] for s, z in edge], inward)[0]
			fall = lambda s: 2 + deep * np.clip(1 - (s - front) / wide, 0, 1)
			floor = loop + inward * (fall(loop[:, 0]) + 1)[:, None]
			ahead = (loop[:, 0] + np.roll(loop[:, 0], -1)) / 2 < front + 5
			m.loft("airframe", f"gills.wall.{word}.{k}", np.array([loop, floor]), lambda i, j: "dark" if ahead[j % len(ahead)] else "paint", closed=True, inside=floor.mean(0), inward=True)
			across = [0, 2.5, 8, 9, 13, 18, 23.5, wide]     # the air comes out along the deep edge, dark
			rows = []
			for d in across:
				short = round_ - np.sqrt(max(round_ ** 2 - max(round_ - d, d - wide + round_, 0) ** 2, 0))
				at = skin.meet([[front + d, side * 1500.0, z] for z in np.linspace(foot + short, top - short, 7)], inward)[0]
				rows.append(at + inward * fall(front + d))
			m.loft("airframe", f"gills.floor.{word}.{k}", np.array(rows), lambda i, j: "dark" if i < 3 else "paint", facing=-inward)
		(a, b), (c, d) = g["rod"]
		m.tube("airframe", f"gills.rod.{word}", [skin.meet([[s, side * 1500.0, z]], (0, -side, 0))[0][0] + inward * 6 for s, z in ((a - 4, b), (c + 6, d))], 2.5, "paint", columns=6)


def inlet(m, skin):
	# The small inlet on the slope behind the gun: a blister whose open front faces forward
	g = A.FACTS["layout"]["inlet"]
	up = np.array([0, *g["across"]], float) / np.linalg.norm(g["across"])
	out = np.array([0, up[2], -up[1]])
	share = np.linspace(-1, 1, 15)
	def arch(s, above, below, height, inset=0.0):
		w = np.where(share > 0, share * (above - inset), share * (below - inset))
		foot = skin.meet(np.array([s, *g["middle"]]) + up * w[:, None] + out * 150, -out)[0]
		return foot, foot + out * (height * (1 - share ** 2) - (0 if inset else 1.5 * np.abs(share) ** 8))[:, None]
	m.loft("airframe", "inlet", np.array([arch(*k)[1] for k in g["line"]]), "paint", facing=out)
	rows = []
	for s in (0, 45):
		first = g["line"][0]
		foot, over = arch(first[0] + s, *first[1:3], first[3] - 2.5, 3.0)
		rows.append(np.vstack([over + out, (foot + out * 1.2)[::-1][1:-1]]))
	m.loft("airframe", "inlet.throat", np.array(rows), "dark", closed=True, inside=rows[0].mean(0), inward=True)
	m.cap("airframe", "inlet.end", rows[1], "dark", rows[1].mean(0) + [100, 0, 0])
	lip = arch(*g["line"][0])[1]
	m.loft("airframe", "inlet.lip", np.array([lip, rows[0][:len(share)]]), "paint", facing=(-1, 0, 0))


def fit(m):
	skin = Skin(m, finishes=("paint", "radome"))
	wings = {word: Wing(side) for side, word in SIDES}
	nose(m, skin)
	bosses(m, skin)
	ball(m, skin)
	probe(m, skin)
	diverter(m, skin)
	bleed(m)
	belly(m, skin)
	flank(m, skin)
	gills(m, skin)
	inlet(m, skin)
	vents(m, skin)
	hook(m, skin)
	launchers(m, skin)
	actuators(m, wings)
	slats(m, wings)
	pods(m)
	spine(m, skin)
	airbrake(m)
	lips(m, skin)
