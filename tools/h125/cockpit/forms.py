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


def slab(m, f, node, name, outline, y0, y1, finish, bevel=2.0, edge=None):
	# A plate standing fore and aft: an outline of (aft, up) that bulges everywhere, between two places out
	low, high = sorted((y0, y1))
	face = f.face((0, low, 0), (-1, 0, 0), (0, 0, 1))
	q = np.array([(-a, u) for a, u in outline], float)
	m.solid(node, name, face, q, 0, high - low, finish, bevel, foot=True)


def across(m, f, node, name, sections, finish, ends=True, smooth=True, columns=None):
	# A body lofted across the seat: [(out, [(aft, up), ...]), ...], every outline of as many points
	rows = np.array([[(a, y, u) for a, u in q] for y, q in sections], float)
	m.loft(node, name, f(rows), finish, closed=True, smooth=smooth)
	if ends:
		m.cap(node, f"{name}.a", f(rows[0]), finish, f(rows[1]).mean(0), smooth=smooth)
		m.cap(node, f"{name}.b", f(rows[-1]), finish, f(rows[-2]).mean(0), smooth=smooth)


def cushion(m, f, node, name, middle, along, over, wide, long, thick, finish, round_=22.0, crown=0.35, rows=14, columns=18, taper=(1.0, 1.0), notch=None):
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


def hat(m, name, face, u, v, node, radius=8.0, tall=15.0, ribbed=True, words=None):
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


def castle(m, name, face, u, v, node, radius=9.0, tall=7.0):
	# A hat with a tooth each way
	f = face.moved(u, v)
	m.turned(node, f"hat.{name}.seat", f, 0, 0, [(radius * 1.2, -1), (radius * 1.2, 0.8)], "dark", 20)
	m.control(f"{name}_vertical", f.middle, "rotate", f.across, [[-1, 0.21], [0, 0], [1, -0.21]], parent=node, momentary=True, grip=(f.at(0, 0, tall), radius))
	m.control(f"{name}_lateral", f.middle, "rotate", f.up, [[-1, -0.21], [0, 0], [1, 0.21]], parent=f"{name}_vertical", momentary=True)
	own = f"{name}_lateral"
	m.turned(own, f"hat.{name}", f, 0, 0, [(radius * 0.8, 0.5), (radius, tall * 0.45), (radius * 0.72, tall * 0.55), (radius * 0.66, tall * 0.35)], "grip", 20)
	for k in range(4):
		a = np.pi / 2 * k + 0.12
		at = f.moved(np.cos(a) * radius * 0.86, np.sin(a) * radius * 0.86)
		m.turned(own, f"hat.{name}.tooth.{k}", at, 0, 0, [(radius * 0.34, tall * 0.3), (radius * 0.34, tall * 0.85), (radius * 0.2, tall)], "grip", 10)


def button(m, name, face, u, v, node, radius=4.0, tall=4.0, finish="grip", collar=True):
	f = face.moved(u, v)
	if collar:
		m.turned(node or "fixed", f"button.{name}.collar", f, 0, 0, [(radius * 1.45, -1), (radius * 1.45, tall * 0.35), (radius * 1.15, tall * 0.5), (radius * 1.08, -0.4)], "dark", 18)
	m.control(name, f.middle, "slide", f.normal, [[0, 0], [1, -1.4]], parent=node, momentary=True, grip=(f.at(0, 0, tall), max(radius, 4)))
	m.turned(name, f"button.{name}", f, 0, 0, [(radius, -0.8), (radius, tall * 0.8), (radius * 0.72, tall)], finish, 18)


def sheet(m, node, name, ring, facing, finish):
	# A flat plate whose outline does not bulge everywhere
	p = np.asarray(ring, float)
	m.cap(node, name, p, finish, p.mean(0) - np.asarray(facing, float) * 100)


def stencil(m, node, name, words, face, u, v, height, finish):
	# Words painted on, which no light behind them shows: the engine's own letters, stroke by stroke
	x = -sum(kit.GLYPHS[c]["advance"] for c in words) / 2
	for i, c in enumerate(words):
		g = kit.GLYPHS[c]
		for j, line in enumerate(g["strokes"]):
			for k, (a, b) in enumerate(zip(line[:-1], line[1:])):
				a, b = (np.array([u + (x + q[0]) * height, v + (q[1] - 0.5) * height]) for q in (a, b))
				way = (b - a) / max(np.linalg.norm(b - a), 1e-9) * height * 0.07
				side = np.array([-way[1], way[0]])
				m.flat(node, f"{name}.{i}.{j}.{k}.{int(v)}", face, np.array([a - way - side, b + way - side, b + way + side, a - way + side]), 0.08, finish)
		x += g["advance"]


def around(line, count, middle=(153.0, 1480.0)):
	# A curve over the panel from its port foot to its starboard one, at even turns about a place in its middle
	fine = smooth(line, 600, closed=False)
	turn = np.unwrap(np.arctan2(fine[:, 2] - middle[1], fine[:, 1] - middle[0]))
	turn = np.minimum.accumulate(turn) - np.arange(len(turn)) * 1e-9
	at = np.linspace(turn[0], turn[-1], count)
	return np.stack([np.interp(-at, -turn, fine[:, k]) for k in range(3)], 1)


def reaching(skin, inside, outside, count):
	# How far each line runs before it meets the airframe's skin: outside(far) gives its places, `far` one number a line
	low, high = np.array(np.broadcast_to(inside, count), float), np.array(np.broadcast_to(outside[0], count), float)
	for _ in range(40):
		middle = (low + high) / 2
		within = skin.distance(*outside[1](middle)) < 0
		low, high = np.where(within, middle, low), np.where(within, high, middle)
	return low


def shell(cabin, at, skin, count):
	# The hood, one thin shell over the panel and down both its sides to the bar. Rows of `count` points from the port foot
	# over to the starboard one: the panel's edge, the free edge aft of it, the same two on the outside, and the rows by
	# which the outside and the inside run on forward from the panel to the windscreen's foot, held inside the airframe's
	# skin. cabin: ../interior.json's; at(x, y, out): a place on the panel; skin: form.Skin
	h = cabin["hood"]
	foot, crest = h["free"][0][2], np.array(h["crest"], float)
	edge, free = around([at(x, y, -3) for x, y in cabin["panel"]["outline"]], count), around(h["free"], count)

	def out(line, far):
		run = np.gradient(line, axis=0)
		way = np.stack([np.zeros(len(line)), -run[:, 2], run[:, 1]], 1)
		way /= np.linalg.norm(way, axis=1)[:, None]
		return line + way * far

	high = lambda x: np.interp(x, crest[:, 0], crest[:, 1]) - foot
	edge_, free_ = out(edge, h["thick"]), out(free, h["thick"])
	outside, inside = [], []
	for share in (0.06, 0.15, 0.27, 0.4, 0.55, 0.7, 0.85, 1.0):
		x = edge_[:, 0] + (500 - edge_[:, 0]) * share
		z = foot + (edge_[:, 2] - foot) * high(x) / high(edge_[:, 0])
		reach = np.maximum(reaching(skin, 0, (1200, lambda far: (x, far, z)), count) - h["clear"], 60)
		y = np.clip(edge_[:, 1], -reach, reach)
		z = np.minimum(z, reaching(skin, skin.centre(x), (3200, lambda far: (x, y, far)), count) - h["clear"])
		outside.append(np.stack([x, y, z], 1))
		inside.append(out(outside[-1], -h["thick"] - 20))      # deeper, where nothing sees how thick it is: 5 mm apart its two sides crossed
	return edge, free, edge_, free_, outside, inside
