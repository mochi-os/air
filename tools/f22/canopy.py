# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The canopy: one pane in a wide frame, cut from the top skin along the edges two photos show (dvids9954806 and dvids9954847
# unrolled, within half an inch of each other), hinged at its aft end. exterior.py's frame, inches.
import numpy as np

import crew
import exterior as X
import limbs as L
import mesh
import rig

A = X.A


def faired(half, first, last, firm=0.1):
	# A half outline, its run between two of its points passed smoothly by them, a point each inch: read every 5 in off the photos and
	# joined straight, it turned up to 8 degrees at once along the rail beside the pilot's head. firm: what a miss counts beside a bend: at this they are 0.18 in at the most
	h = np.array(half, float)
	i, j = (int(np.flatnonzero(np.isclose(h[:, 0], s))[0]) for s in (first, last))
	s = np.linspace(first, last, int(round(last - first)) + 1)
	n, step = len(s), s[1] - s[0]
	bend = np.zeros((n, n))
	for k in range(1, n - 1):
		bend[k, k - 1:k + 2] = 1, -2, 1
	aim, slope = np.zeros(n), lambda a, b: (h[b, 1] - h[a, 1]) / (h[b, 0] - h[a, 0]) * step
	bend[0, :2], aim[0] = (-1, 1), slope(i, i + 1)                       # its ends keep their first and last points' own way
	bend[-1, -2:], aim[-1] = (-1, 1), slope(j - 1, j)
	near = np.array([np.interp(a, s, np.arange(n)) for a in h[i:j + 1, 0]])
	hold = np.zeros((len(near), n))
	for row, a in zip(hold, near):
		k = min(int(a), n - 2)
		row[k], row[k + 1] = k + 1 - a, a - k
	weigh = np.full(len(near), firm)
	weigh[[0, -1]] = 1e3
	v = np.linalg.lstsq(np.vstack([bend, hold * weigh[:, None]]), np.concatenate([aim, h[i:j + 1, 1] * weigh]), rcond=None)[0]
	return tuple(map(tuple, np.vstack([h[:i], np.column_stack([s, v]).round(4), h[j + 1:]]).tolist()))


# half outlines from the front round to the back: station and distance round the section from the centreline
GLASS = faired(((100.6, 0.0), (104.0, 5.0), (107.2, 9.0), (109.2, 11.6), (111.2, 13.6), (115.0, 16.2), (120.0, 19.4), (125.0, 22.3), (130.0, 25.0), (135.0, 27.3), (140.0, 29.1), (145.0, 30.1), (150.0, 30.5), (155.0, 30.7), (160.0, 30.6), (165.0, 30.4), (170.0, 29.9), (175.0, 29.1), (180.0, 28.0), (185.0, 26.6), (190.0, 25.1), (195.0, 23.6), (200.0, 22.2), (205.0, 20.8), (208.2, 19.6), (209.7, 18.0), (211.7, 13.8), (215.4, 8.5), (219.0, 3.4), (220.7, 0.0)), 111.2, 205.0)
FRAME = faired(((94.4, 0.0), (100.5, 7.0), (104.0, 11.0), (107.6, 18.5), (110.0, 21.0), (115.0, 23.8), (120.0, 26.4), (125.0, 29.0), (130.0, 31.8), (135.0, 34.3), (140.0, 36.0), (145.0, 37.1), (150.0, 37.8), (155.0, 38.0), (160.0, 37.8), (165.0, 37.3), (170.0, 36.5), (175.0, 35.5), (180.0, 34.3), (190.0, 32.0), (200.0, 29.8), (212.9, 27.6), (217.2, 18.0), (221.9, 10.0), (227.6, 3.0), (230.0, 0.0)), 110.0, 212.9)
JOINTS = (((147.0, 30.4), (142.0, 36.4)), ((183.0, 27.2), (178.0, 34.7)))     # the frame's seams, painted
# What it turns about and how far, from its corners, seams and glass's edge in three photos (dvids7062361, dvids7092310 and dvids4414297):
# within an inch or two and a degree, its aft tip riding in over the spine's seal
HINGE = (231.7, 39.6)
OPEN = np.radians(22.0)
SLIDE = 0.6                                              # closing, it comes down, then slides forward onto its pins (facts.json canopy.motion): how far is guessed
# The jack that raises it, in the same photos: the pin on the open canopy, and the line its screw runs down to a foot behind the seat (guessed)
PIN, FOOT = (201.0, 59.0), (185.8, 41.0)


class Round:
	# The top skin unrolled round its section: at(s, v) -> places, and places -> (s, v)
	def __init__(self, first=86.0, last=236.0):
		self.first, self.s = first, np.arange(first, last + 0.5)
		g = X.E(A.Skin("top").grid(self.s))[:, ::-1]          # out from the centreline
		self.line = g[..., 1:]
		self.v = np.concatenate([np.zeros((len(g), 1)), np.cumsum(np.linalg.norm(np.diff(self.line, axis=1), axis=2), 1)], 1)

	def section(self, s):
		k = np.clip(np.asarray(s, float) - self.first, 0, len(self.s) - 1.001)
		i = k.astype(int)
		t = (k - i)[..., None]
		return self.line[i] * (1 - t[..., None]) + self.line[i + 1] * t[..., None], self.v[i] * (1 - t) + self.v[i + 1] * t

	def at(self, s, v, deep=0.0):
		# Places on the skin, or `deep` under it, square to it across the jet; v below 0 to port
		s, v, deep = (np.atleast_1d(q).astype(float) for q in np.broadcast_arrays(s, v, deep))
		line, along = self.section(s)
		out = np.empty((len(s), 3))
		for i in range(len(s)):
			a = abs(v[i])
			p, q = (np.array([np.interp(b, along[i], line[i, :, k]) for k in (0, 1)]) for b in (max(a - 0.6, 0), a + 0.6))
			n = np.array([-(q - p)[1], (q - p)[0]]) if a > 0.01 else np.array([0, 1.0])
			n /= np.linalg.norm(n)
			here = np.array([np.interp(a, along[i], line[i, :, k]) for k in (0, 1)]) - n * deep[i]
			out[i] = s[i], here[0] * (1 if v[i] >= 0 else -1), here[1]
		return out

	def flat(self, points, first=None, last=None):
		# (s, v) of places on the skin, nan for what is not on it, so that no face half on it is cut; first, last: the stations asked for
		p = np.asarray(points, float)
		out = np.full((len(p), 2), np.nan)
		near = np.flatnonzero((p[:, 0] > max(self.first, first or 0)) & (p[:, 0] < min(self.s[-1], last or 1e9)) & (p[:, 2] > 0))
		for part in np.array_split(near, max(1, len(near) // 4000)):
			q = np.stack([np.abs(p[part, 1]), p[part, 2]], -1)
			line, along = self.section(p[part, 0])
			a, d = line[:, :-1], np.diff(line, axis=1)
			t = np.clip(((q[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(2), 1e-12), 0, 1)
			miss = np.linalg.norm(a + d * t[..., None] - q[:, None], axis=2)
			k, i = miss.argmin(1), np.arange(len(part))
			v = along[i, k] + t[i, k] * (along[i, k + 1] - along[i, k])
			on = miss[i, k] < 0.2
			out[part[on]] = np.stack([p[part, 0], v * np.where(p[part, 1] < 0, -1, 1)], -1)[on]
		return out


def whole(half):
	h = np.array(half)
	return np.vstack([h, (h[1:-1] * [1, -1])[::-1]])


def offset(outline, by):
	# A closed outline drawn in by a distance (or out, below 0)
	p = np.asarray(outline, float)
	way = np.roll(p, -1, 0) - np.roll(p, 1, 0)
	n = np.stack([way[:, 1], -way[:, 0]], 1) / np.linalg.norm(way, axis=1, keepdims=True)
	turn = np.sign((p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]).sum())
	return p - n * turn * by


def fit(m):
	r = Round()
	skin = lambda f, n, c: f == "paint" and n[2] > -0.2
	node = m.joint("canopy", (HINGE[0], 0, HINGE[1]), m.joint("canopy_slide", (HINGE[0], 0, HINGE[1]), None, "slide", (1, 0, 0), "canopy", [[0, 0], [0.12, SLIDE], [1, SLIDE]]), "rotate", (0, 1, 0), "canopy", [[0, 0], [0.1, 0]] + [[round(0.1 + 0.9 * a, 5), b] for a, b in rig.eased(OPEN)][1:])
	glass, frame = (L.carved(m.part("airframe"), whole(q), r.flat, skin) for q in (GLASS, FRAME))
	glass.finishes = ["glass"] * len(glass.faces)
	mesh.merge(m.part(node), glass)
	mesh.plate(frame, "canopy.frame", 0.7, "black", "gap")
	mesh.merge(m.part(node), frame)
	# the frame's inner beam: an apron down from the glass's edge, and a shelf back out to the frame's own
	inner, outer = whole(GLASS), whole(FRAME)
	n = 240      # seen from a foot away in the seat, where half as many show as corners
	even = lambda p: np.stack([np.interp(np.linspace(0, 1, n, endpoint=False), np.linspace(0, 1, len(p) + 1), np.append(p[:, k], p[0, k])) for k in (0, 1)], 1)
	bearing = lambda p: np.arctan2(p[:, 1] / 38.0, (p[:, 0] - 160.0) / 62.0)

	def ringed(p):
		# points at even bearings round the opening, so that both outlines' columns face each other
		p = L.dense(p, 1.0)
		b = bearing(p)
		k = np.argsort(b)
		t = np.linspace(-np.pi, np.pi, n, endpoint=False)
		return np.stack([np.interp(t, np.concatenate([b[k] - 2 * np.pi, b[k], b[k] + 2 * np.pi]), np.tile(p[k, j], 3)) for j in (0, 1)], 1)

	a, b = ringed(inner), ringed(outer)
	middle = a + (b - a) * 0.64
	on = lambda q, deep: r.at(q[:, 0], q[:, 1], deep)
	lip = on(offset(a, 0.6), 0.35)                                           # far enough in that its apron stands clear of its outer band, or the band shows its back through the glass
	foot = on(offset(a, 0.8), 0.35) - [0, 0, 3.6]
	rows = [on(a, 0.2), lip, foot, foot * 0.75 + on(middle, 2.0) * 0.25 - [0, 0, 0.5], on(middle, 2.0), on(middle, 0.6)]
	m.loft(node, "canopy.beam", np.array(rows), "frame", closed=True, inside=(160, 0, 1e4), smooth=False)       # its foot faces down
	# the seal round its foot, and the row of holes along each side of it (dvids7062361)
	m.loft(node, "canopy.seal", np.array([on(offset(a, 0.8 + 0.45 * np.cos(t)), 0.35) - [0, 0, 3.7 + 0.45 * np.sin(t)] for t in np.linspace(0, 2 * np.pi, 9)]), "pipe", closed=True)

	def wall(s, side, down, z=None):
		# A place on the beam's inner side: at a share of its height, or at a height
		top, low = (np.array([np.interp(s, *q[np.argsort(q[:, 0])][:, [0, j]].T) for j in range(3)]) for q in (e[e[:, 1] * side > 0] for e in (lip, foot)))
		return top + (low - top) * (down if z is None else (z - top[2]) / (low[2] - top[2]))

	for side in (-1, 1):
		for k, s in enumerate(np.arange(113.0, 199.0, 3.4)):
			at, ahead = wall(s, side, 0.5), wall(s - 0.6, side, 0.5)
			along, down = L.unit(ahead - at), np.array([0, 0, -1.0])
			t = np.linspace(0, 2 * np.pi, 24, endpoint=False)
			away = L.unit(np.cross(along, down))
			away = away if away[1] * side > 0 else -away
			ring = at + 0.55 * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * down)
			ring = np.array([wall(p[0], side, None, p[2]) for p in ring]) - away * 0.02
			m.cap(node, f"canopy.hole.{side}", ring, "dark", at + away, copy=k)
	# the white tubes behind its nose
	mid = a + (b - a) * 0.36
	mid = mid[mid[:, 0] < 111]
	mid = mid[np.argsort(mid[:, 1])]
	line = on(mid, 2.1)[:: max(1, len(mid) // 8)]
	m.tube(node, "canopy.tube", L.curve(line, 8), 0.8, "gear", columns=20)
	for k, i in enumerate((0, len(line) // 3, len(line) - 1 - len(line) // 3, len(line) - 1)):
		way = L.unit(line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)])
		m.tube(node, "canopy.collar", [line[i] - way * 0.5, line[i] + way * 0.5], 1.05, "gear", columns=20, copy=k)
	for side in (-1, 1):                          # the pilot's two handles on it
		for s in (128.0, 150.0)[1:]:
			v = float(np.interp(s, *np.array(GLASS).T)) - 1.0
			ends = [r.at(s + d, side * v, k)[0] for d, k in ((-3.0, 2.4), (-2.4, 4.0), (2.4, 4.0), (3.0, 2.4))]
			ends[1][1] -= side * 1.4
			ends[2][1] -= side * 1.4
			m.tube(node, f"canopy.handle.{side}", L.curve(ends, 12), 0.35, "frame", columns=20)
	jack(m, node)


def jack(m, node):
	# The canopy's jack: a cylinder and a fork that ride under the canopy's aft end, and from the fork's pin a screw down to a foot
	# behind the seat, sliding out of its sleeve and body as it lifts
	hinge, foot = np.array([HINGE[0], 0, HINGE[1]]), np.array([FOOT[0], 0, FOOT[1]])
	shut = hinge + rig.turning((0, 1, 0), -OPEN) @ (np.array([PIN[0], 0, PIN[1]]) - hinge - [SLIDE, 0, 0])
	aft = rig.turning((0, 1, 0), -OPEN) @ L.unit(np.array([13.6, 0, 0.7]))
	up = np.cross(aft, [0, 1.0, 0])
	up = up * np.sign(up[2])
	at = lambda a, b=0.0, y=0.0: shut + aft * a + up * b + [0, y, 0]
	m.tube(node, "canopy.jack.case", [at(1.9), at(2.0), at(3.2), at(3.3), at(10.6), at(11.0)], [1.5, 1.95, 1.95, 1.75, 1.75, 1.3], "black", columns=28)
	for side in (-1, 1):
		m.box(node, "canopy.jack.fork", at(0.7, 0, side * 0.95), (1.6, 0.22, 0.75), "black", axes=[aft, (0, 1, 0), up], bevel=0.1, copy=side)
		m.tube(node, "canopy.jack.nut", [at(0, 0, side * 1.17), at(0, 0, side * 1.62)], 0.5, "steel", columns=8, copy=side)
		# the horn that carries it, back to the frame
		crew.slab(m, node, f"canopy.horn.{side}", [tuple(at(a, b)[[0, 2]]) for a, b in ((3.6, -1.1), (3.6, 1.0), (12.5, 1.5), (24.6, -1.4), (24.4, -3.2), (12.0, -2.0))], 1.7, 2.1, "black", side)
	m.box(node, "canopy.horn.web", at(13.4, -0.1), (1.6, 1.75, 0.8), "black", axes=[aft, (0, 1, 0), up], bevel=0.1)
	m.tube(node, "canopy.jack.pin", [at(0, 0, -1.2), at(0, 0, 1.2)], 0.36, "steel", columns=12)
	slide, turn = (np.array(m.joints[j]["keys"], float) for j in ("canopy_slide", "canopy"))
	first, keys, slid = shut - foot, [], []
	for t in np.linspace(0, 1, 41):
		v = hinge + [np.interp(t, *slide.T), 0, 0] + rig.turning((0, 1, 0), np.interp(t, *turn.T)) @ (shut - hinge) - foot
		keys.append([round(float(t), 4), round(float(np.arctan2(np.cross(first, v)[1], first @ v)), 5)])
		slid.append([round(float(t), 4), round(float(np.linalg.norm(v) - np.linalg.norm(first)), 4)])
	long, way, side = float(np.linalg.norm(first)), L.unit(first), np.array([0, 1.0, 0])
	body = m.joint("canopy_jack", foot, None, "rotate", (0, 1, 0), "canopy", keys)
	sleeve = m.joint("canopy_jack_sleeve", foot, body, "slide", way, "canopy", [[t, round(v / 2, 4)] for t, v in slid])
	screw = m.joint("canopy_jack_screw", foot, body, "slide", way, "canopy", slid)
	m.tube(body, "canopy.jack.body", [foot - way * 0.9, foot - way * 0.8, foot + way * (long - 2.5), foot + way * (long - 2.4)], [0.9, 1.15, 1.15, 0.95], "black", columns=20)
	m.tube(sleeve, "canopy.jack.sleeve", [foot + way * 0.6, foot + way * (long - 1.9), foot + way * (long - 1.8)], [0.86, 0.86, 0.75], "steel", columns=18)
	turns = np.arange(0.8, long - 1.4, 0.13)
	m.tube(screw, "canopy.jack.screw", [foot + way * a for a in turns], [0.66 if k % 2 else 0.56 for k in range(len(turns))], "steel", columns=14)
	m.tube(screw, "canopy.jack.collar", [foot + way * a for a in (long - 1.7, long - 1.6, long - 0.9, long - 0.8)], [0.7, 0.95, 0.95, 0.7], "steel", columns=20)
	m.box(screw, "canopy.jack.lug", shut - way * 0.3, (0.95, 0.6, 0.62), "steel", axes=[way, side, np.cross(way, side)], bevel=0.1)
