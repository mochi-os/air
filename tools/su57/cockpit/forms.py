# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Forms the shell, the seat and what the hands work are made of: frames of their own, plates, cushions, straps, rounded
# bodies, buttons and hats. The Typhoon's cockpit tools' own (../../typhoon: seat.py, hands.py, fittings.py, rig.py).
# Millimetres. numpy only.
import numpy as np

from cockpit import kit

SIDES = ((1, "right"), (-1, "left"))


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


def eased(end, count=17, start=0.0):
	# Keys that ease a whole travel from 0 to `end` over a drive's 0 to 1
	t = np.linspace(0, 1, count)
	return [[round(float(a), 5), round(float(start + (end - start) * a * a * (3 - 2 * a)), 6)] for a in t]


class Frame:
	def __init__(self, at, tilt):
		a = np.radians(tilt)
		self.at_, self.aft, self.out, self.up = np.asarray(at, float), np.array([np.cos(a), 0, -np.sin(a)]), np.array([0, 1.0, 0]), np.array([np.sin(a), 0, np.cos(a)])

	def __call__(self, p):
		q = np.asarray(p, float)
		return self.at_ + q[..., :1] * self.aft + q[..., 1:2] * self.out + q[..., 2:3] * self.up

	def way(self, v):
		return np.asarray(v, float) @ np.array([self.aft, self.out, self.up])

	def face(self, middle, across, up):
		return kit.Face(self(middle), self.way(across), self.way(up))

	def back(self, p):
		return (np.asarray(p, float) - self.at_) @ np.array([self.aft, self.out, self.up]).T


def slab(m, f, node, name, outline, y0, y1, finish, bevel=2.0):
	# A plate standing fore and aft: an outline of (aft, up) that bulges everywhere, between two places out
	low, high = sorted((y0, y1))
	face = f.face((0, low, 0), (-1, 0, 0), (0, 0, 1))
	q = np.array([(-a, u) for a, u in outline], float)
	m.solid(node, name, face, q, 0, high - low, finish, bevel, foot=True)


def across(m, f, node, name, sections, finish, ends=True, smooth=True):
	# A body lofted across the seat: [(out, [(aft, up), ...]), ...], every outline of as many points
	rows = np.array([[(a, y, u) for a, u in q] for y, q in sections], float)
	m.loft(node, name, f(rows), finish, closed=True, smooth=smooth)
	if ends:
		m.cap(node, f"{name}.a", f(rows[0]), finish, f(rows[1]).mean(0), smooth=smooth)
		m.cap(node, f"{name}.b", f(rows[-1]), finish, f(rows[-2]).mean(0), smooth=smooth)


def cushion(m, f, node, name, middle, along, over, wide, long, thick, finish, round_=22.0, crown=0.35, rows=14, columns=18, taper=(1.0, 1.0)):
	# A stuffed pad lying on a plane: `along` its length, `over` the way it faces; taper: its width at its start and end
	along, over = np.asarray(along, float) / np.linalg.norm(along), np.asarray(over, float) / np.linalg.norm(over)
	side = np.cross(along, over)
	side *= np.sign(side[1]) or 1
	t, w = np.linspace(-1, 1, rows + 1), np.linspace(-1, 1, columns + 1)
	t, w = np.sign(t) * (1 - (1 - np.abs(t)) ** 1.6), np.sign(w) * (1 - (1 - np.abs(w)) ** 1.6)
	top = []
	for a in t:
		k = taper[0] + (taper[1] - taper[0]) * (a + 1) / 2
		row = []
		for b in w:
			edge = min((1 - abs(a)) * long / 2, (1 - abs(b)) * wide * k / 2) / round_
			lift = thick * (np.sqrt(max(0, 1 - (1 - min(edge, 1)) ** 2)) * (1 - crown) + crown * (1 - a * a) * (1 - b * b) * 1.0)
			row.append(np.asarray(middle, float) + along * a * long / 2 + side * b * wide * k / 2 + over * lift)
		top.append(row)
	m.loft(node, name, f(np.array(top)), finish, inside=f(np.asarray(middle, float) - over * 400))
	rim = [r for r in top[0]] + [r[-1] for r in top[1:]] + [r for r in top[-1][-2::-1]] + [r[0] for r in top[-2:0:-1]]
	low = [np.asarray(r) - over * thick * 0.5 for r in rim]
	m.loft(node, f"{name}.edge", f(np.array([rim, low])), finish, closed=True, smooth=False)
	top = np.array(top)

	def on(a, b):
		# Places on the pad as it is built, by how far along and across it they are, each from -1 to 1
		i, j = (np.clip(np.searchsorted(g, v, "right") - 1, 0, len(g) - 2) for g, v in ((t, a), (w, b)))
		p, q = ((v - g[k]) / (g[k + 1] - g[k]) for g, v, k in ((t, a, i), (w, b, j)))
		p, q = p[:, None], q[:, None]
		return top[i, j] * (1 - p) * (1 - q) + top[i + 1, j] * p * (1 - q) + top[i, j + 1] * (1 - p) * q + top[i + 1, j + 1] * p * q

	return on


def padded(m, node, name, place, half, low, high, thick, finish, round_=26.0, crown=0.25, seams=(), pins=(), bands=(), columns=20, rows=18, piping="pad", skirt=18.0, bulge=None):
	# A stuffed pad of any outline: `half` as wide either side of its middle, from low(y) to high(y) along it. place(y, v, h) gives
	# its places, h the way it faces. seams: [(polyline of (y, v), how deep, how wide), ...] sewn into it; pins, bands: columns and
	# rows the seams need. Gives back height(y, v), the pad's own over its base
	level = lambda e: e if callable(e) else (lambda y: np.full_like(np.asarray(y, float), e))
	low, high = level(low), level(high)
	ease = lambda n: (lambda t: np.sign(t) * (1 - (1 - np.abs(t)) ** 1.7))(np.linspace(-1, 1, n + 1))
	y = np.unique(np.round(np.concatenate([ease(columns) * half, [p + o for p in pins for o in (-7, -2.5, 0, 2.5, 7)]]), 3))
	t = np.unique(np.round(np.concatenate([(ease(rows) + 1) / 2, [p + o for p in bands for o in (-0.02, -0.006, 0, 0.006, 0.02)]]), 5))
	e = np.linspace(-half, half, 161)
	s = np.linspace(0, 1, 121)
	ends = lambda x: np.stack([np.full_like(s, x), low(np.array([x])) * (1 - s) + high(np.array([x])) * s], 1)
	rim = np.concatenate([np.stack([e, low(e)], 1), ends(half), np.stack([e, high(e)], 1)[::-1], ends(-half)[::-1]])

	def near(a, b, line):
		# How far places are from a line of places
		q, line = np.stack([np.ravel(a), np.ravel(b)], 1), np.asarray(line, float)
		best = np.full(len(q), 1e9)
		for c, d in zip(line[:-1], line[1:]):
			w = d - c
			k = np.clip(((q - c) @ w) / max(w @ w, 1e-9), 0, 1)
			best = np.minimum(best, np.hypot(*(q - c - k[:, None] * w).T))
		return best.reshape(np.shape(a))

	def height(a, b):
		a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
		d = near(a, b, np.vstack([rim, rim[:1]])[::4])
		h = thick * ((1 - crown) * np.sqrt(np.clip(1 - (1 - np.minimum(d / round_, 1)) ** 2, 0, 1)) + crown * np.sin(np.pi / 2 * np.minimum(d / (half * 0.85), 1)))
		if bulge:
			h = h + bulge(a, b) * np.minimum(d / round_, 1)
		for line, deep, wide in seams:
			h = h - deep * np.exp(-(near(a, b, line) / wide) ** 2) * np.minimum(d / 8, 1)
		return h
	b = low(y)[None] * (1 - t[:, None]) + high(y)[None] * t[:, None]
	a = np.broadcast_to(y, b.shape)
	middle = place(np.array(0.0), np.array((low(np.zeros(1))[0] + high(np.zeros(1))[0]) / 2), np.array(-400.0))
	m.loft(node, name, place(a, b, height(a, b)), finish, inside=middle)
	line = np.concatenate([np.stack([a[0], b[0]], 1), np.stack([a[1:, -1], b[1:, -1]], 1), np.stack([a[-1, -2::-1], b[-1, -2::-1]], 1), np.stack([a[-2:0:-1, 0], b[-2:0:-1, 0]], 1)])
	m.loft(node, f"{name}.edge", np.array([place(line[:, 0], line[:, 1], np.full(len(line), h)) for h in (0.0, -skirt)]), finish, closed=True, smooth=False)
	if piping:
		ring = place(line[:, 0], line[:, 1], np.full(len(line), 0.6))
		m.tube(node, f"{name}.piping", np.vstack([ring, ring[:2]]), 2.3, piping, 6)
	return height


def ribbon(m, node, name, places, faces, wide, finish, thick=2.2, count=0):
	# Webbing laid along places on a surface, each with the way the surface looks there
	n = count or max(len(places) * 4, 8)
	places, faces = np.asarray(places, float), np.asarray(faces, float)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(places, axis=0), axis=1))])
	p, f = smooth(places, n, closed=False), np.stack([np.interp(np.linspace(0, step[-1], n), step, faces[:, k]) for k in range(3)], 1)
	way = np.gradient(p, axis=0)
	side = np.cross(way, f)
	side /= np.linalg.norm(side, axis=1, keepdims=True)
	over = np.cross(side, way)
	over *= (np.sign((over * f).sum(1)) / np.linalg.norm(over, axis=1))[:, None]
	w = side * wide / 2
	rows = np.stack([p + w + over * thick, p - w + over * thick, p - w, p + w], 1)
	m.loft(node, name, rows, finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", rows[0], finish, p[1])
	m.cap(node, f"{name}.b", rows[-1], finish, p[-2])
	return p, over, side


def strap(m, f, node, name, line, wide, finish, over=None, thick=2.4):
	# A webbing band along a line of places, its flat side facing `over` (a way, or one a place)
	p = smooth(np.asarray(line, float), max(len(line) * 5, 8), closed=False)
	way = np.gradient(p, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	over = np.broadcast_to(np.asarray([-1.0, 0, 0] if over is None else over, float), p.shape) if np.ndim(over) != 2 else np.stack([np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(over)), np.asarray(over, float)[:, k]) for k in range(3)], 1)
	side = np.cross(way, over)
	side /= np.linalg.norm(side, axis=1, keepdims=True)
	face = np.cross(side, way)
	face *= np.sign((face * over).sum(1))[:, None]
	rows = np.stack([p + side * wide / 2 + face * thick / 2, p - side * wide / 2 + face * thick / 2, p - side * wide / 2 - face * thick / 2, p + side * wide / 2 - face * thick / 2], 1)
	m.loft(node, name, f(rows), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", f(rows[0]), finish, f(p[1]))
	m.cap(node, f"{name}.b", f(rows[-1]), finish, f(p[-2]))
	return p


def buckle(m, f, node, name, at, along, over, wide=54, long=30):
	# A strap's black adjuster: a frame with its bar
	face = f.face(at, np.cross(along, over), along)
	m.frame(node, name, face, kit.rectangle(wide, long, 3), kit.rectangle(wide - 12, long - 14, 2), -2, 6, "black", -2, 1.0)
	m.solid(node, f"{name}.bar", face, kit.rectangle(wide - 8, 6), 0, 7.5, "black", 1.0)


def unit(v):
	return np.asarray(v, float) / np.linalg.norm(v)


def oval(a, b, power=2.4, columns=28, left=1.0, ahead=1.0):
	# A rounded outline, half as wide as `a` across and `b` deep; left, ahead: how far its port and forward halves reach
	t = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	c, s = np.cos(t), np.sin(t)
	u, v = a * np.sign(c) * np.abs(c) ** (2 / power), b * np.sign(s) * np.abs(s) ** (2 / power)
	return np.stack([np.where(u < 0, u * left, u), np.where(v < 0, v * ahead, v)], 1)


def body(m, f, node, name, sections, finish, foot=True, top=True, rows=0):
	# A body through outlines each at its own middle, across and deep ways: [(middle, across, deep, outline), ...]
	p = np.array([f(np.asarray(c, float) + q[:, :1] * unit(a) + q[:, 1:2] * unit(b)) for c, a, b, q in sections])
	if rows:      # eased through the sections by curves along each column
		p = np.stack([smooth(p[:, k], rows, closed=False) for k in range(p.shape[1])], 1)
	m.loft(node, name, p, finish, closed=True)
	if foot:
		m.cap(node, f"{name}.foot", p[0], finish, p[1].mean(0), smooth=True)
	if top:
		m.cap(node, f"{name}.top", p[-1], finish, p[-2].mean(0), smooth=True)
	return p


def hat(m, name, face, u, v, node, radius=8.0, tall=15.0, ribbed=True):
	# A small lever worked four ways: ribs across its head, a skirt round its foot
	f = face.moved(u, v)
	m.turned(node, f"hat.{name}.seat", f, 0, 0, [(radius * 1.35, -1), (radius * 1.35, 1.2), (radius * 1.1, 2.4)], "black", 20)
	m.control(f"{name}_vertical", f.at(0, 0, 1), "rotate", f.across, [[-1, 0.21], [0, 0], [1, -0.21]], parent=node, momentary=True, grip=(f.at(0, 0, tall), radius))
	m.control(f"{name}_lateral", f.at(0, 0, 1), "rotate", f.up, [[-1, -0.21], [0, 0], [1, 0.21]], parent=f"{name}_vertical", momentary=True)
	own = f"{name}_lateral"
	rows = [f.ring(kit.rectangle(radius * k * 1.5, radius * k * 1.8, radius * k * 0.35), tall * t) for t, k in ((0.05, 0.62), (0.4, 0.66), (0.62, 0.95), (0.9, 1.0), (1.0, 0.86))]
	m.loft(own, f"hat.{name}", np.array(rows), "grip", closed=True, smooth=False)
	m.cap(own, f"hat.{name}.top", rows[-1], "grip", f.middle)
	if ribbed:
		for k in range(5):
			m.solid(own, f"hat.{name}.rib.{k}", f, kit.rectangle(radius * 1.3, radius * 0.16) + [0, (k - 2) * radius * 0.34], tall * 0.97, tall * 1.08, "grip", 0.3)


def button(m, name, face, u, v, node, radius=4.0, tall=4.0, finish="grip", collar=True):
	f = face.moved(u, v)
	if collar:
		m.turned(node, f"button.{name}.collar", f, 0, 0, [(radius * 1.45, -1), (radius * 1.45, tall * 0.35), (radius * 1.15, tall * 0.5), (radius * 1.08, -0.4)], "dark", 18)
	m.control(name, f.middle, "slide", f.normal, [[0, 0], [1, -1.4]], parent=node, momentary=True, grip=(f.at(0, 0, tall), max(radius, 4)))
	m.turned(name, f"button.{name}", f, 0, 0, [(radius, -0.8), (radius, tall * 0.8), (radius * 0.72, tall)], finish, 18)
