# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Forms the shell, the seat and what the hands work are made of: frames of their own, plates, cushions, straps, rounded
# bodies, buttons and hats. The F-16C's (../../f16/cockpit/forms.py), after the Typhoon's.
# Millimetres. numpy only.
import numpy as np

from cockpit import kit

SIDES = ((1, "right"), (-1, "left"))


def toward(middle, across, up, way):
	# A face that looks the way it is asked to
	f = kit.Face(middle, across, up)
	return f if f.normal @ np.asarray(way, float) > 0 else kit.Face(f.middle, -f.across, f.up)


def quad(m, name, corners, finish, way, node="fixed", thick=0.0):
	# A flat plate through corners in inches, facing a way (or, a place given in inches)
	p = np.asarray(corners, float) * kit.I
	kit.wall(m, node, name, p, finish, p.mean(0) + np.asarray(way, float) * 1000, thick * kit.I)


def bar(m, name, line, wide, deep, finish, over, node="fixed", bevel=0.0):
	# A flat bar along places in inches, `wide` across the way it faces (`over`) and `deep` through, each one or one a place
	p = np.asarray(line, float) * kit.I
	way = np.gradient(p, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	over = np.broadcast_to(np.asarray(over, float), p.shape)
	side = np.cross(way, over)
	side /= np.linalg.norm(side, axis=1, keepdims=True)
	face = np.cross(side, way)
	w, d = (np.broadcast_to(np.asarray(v, float) * kit.I / 2, len(p))[:, None] for v in (wide, deep))
	k = np.minimum(np.minimum(w, d) * 0.6, bevel * kit.I)
	corners = [(1, 1, 0, -1), (1, 1, -1, 0), (-1, 1, 1, 0), (-1, 1, 0, -1), (-1, -1, 0, 1), (-1, -1, 1, 0), (1, -1, -1, 0), (1, -1, 0, 1)] if bevel else [(1, 1, 0, 0), (-1, 1, 0, 0), (-1, -1, 0, 0), (1, -1, 0, 0)]
	rows = np.stack([p + side * (a * w + c * k) + face * (b * d + e * k) for a, b, c, e in corners], 1)
	m.loft(node, name, rows, finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", rows[0], finish, p[1])
	m.cap(node, f"{name}.b", rows[-1], finish, p[-2])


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
	def __init__(self, at, tilt, roll=0.0, twist=0.0):
		# leaned aft by `tilt`, its top to port by `roll`, and turned about its own length by `twist`, its back to starboard
		a, r, t = np.radians([tilt, roll, twist])
		aft, out, up = np.array([np.cos(a), 0, -np.sin(a)]), np.array([0, 1.0, 0]), np.array([np.sin(a), 0, np.cos(a)])
		out, up = np.cos(r) * out + np.sin(r) * up, np.cos(r) * up - np.sin(r) * out
		self.at_, self.aft, self.out, self.up = np.asarray(at, float), np.cos(t) * aft + np.sin(t) * out, np.cos(t) * out - np.sin(t) * aft, up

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


def cushion(m, f, node, name, middle, along, over, wide, long, thick, finish, round_=22.0, crown=0.35, rows=14, columns=18, taper=(1.0, 1.0), notch=None, back=False):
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
	if back:      # one seen from behind
		m.cap(node, f"{name}.back", f(np.array(low)), finish, f(np.asarray(middle, float) + over * 400))


LAID = {}      # each strap's run, for its weave and its stitching (lining.py): places along its middle, the ways along and across it, half its width, and where it is sewn


def strap(m, f, node, name, line, wide, finish, over=None, thick=2.4, sewn=(), lay=None):
	# A webbing band along a line of places, its flat side facing `over` (a way, or one a place); or as `lay` has it already,
	# (places, the ways across it). sewn: the lengths of it, (from, to) in mm from its first end or, below zero, its last, that are stitched to themselves
	if lay is None:
		p = smooth(np.asarray(line, float), max(len(line) * 5, 8), closed=False)
		way = np.gradient(p, axis=0)
		way /= np.linalg.norm(way, axis=1, keepdims=True)
		over = np.broadcast_to(np.asarray([-1.0, 0, 0] if over is None else over, float), p.shape) if np.ndim(over) != 2 else np.stack([np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(over)), np.asarray(over, float)[:, k]) for k in range(3)], 1)
		side = np.cross(way, over)
	else:
		p, side = lay
		way = np.gradient(p, axis=0)
		way /= np.linalg.norm(way, axis=1, keepdims=True)
		over = np.array([0, 0, 1.0])
	side = side / np.linalg.norm(side, axis=1, keepdims=True)
	face = np.cross(side, way)
	face *= np.sign((face * over).sum(1))[:, None]
	LAID[name] = (f(p), way, side, wide / 2, tuple(sewn))
	# its edges are woven thicker than its middle, and it lies a little unevenly
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	ends = np.clip(np.minimum(run, run[-1] - run) / 30, 0, 1)[:, None]
	lie = lambda phase: face * ends * (0.9 + 0.9 * np.sin(run[:, None] / 23 + phase)) * (1 if lay is None else 0.35)
	section = [(0.5, 0.0, 0.10), (0.5, -0.8, 0.52), (0.5, -2.6, 0.66), (0.5, -4.4, 0.44)]      # of the width, in from the edge (mm), of the thickness
	rows = np.stack([p + s * side * (a * wide + b) + face * c * thick + lie(0.0 if s > 0 else 1.7) for s, part in ((1, section), (-1, section[::-1])) for a, b, c in part]
		+ [p - side * wide / 2 - face * thick / 2, p + side * wide / 2 - face * thick / 2], 1)
	m.loft(node, name, f(rows), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", f(rows[0]), finish, f(p[1]))
	m.cap(node, f"{name}.b", f(rows[-1]), finish, f(p[-2]))
	return p


def buckle(m, f, node, name, at, along, over, wide=54, long=30):
	# A strap's metal adjuster: a frame with its bar
	face = f.face(at, np.cross(along, over), along)
	m.frame(node, name, face, kit.rectangle(wide, long, 5), kit.rectangle(wide - 11, long - 11, 2.5), -1.5, 5.2, "buckle", -1.5, 1.4)
	m.solid(node, f"{name}.bar", face, kit.rectangle(wide - 8, 5.5), 0, 6.6, "buckle", 1.3)
	for k in (-1, 0, 1):      # knurled, to hold the webbing
		m.solid(node, f"{name}.bar.ridge.{k}", face, kit.rectangle(wide - 14, 0.7) + [0, k * 1.4], 6.4, 7.0, "steel_dark", 0)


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


def fourway(m, name, face, u, v, node="fixed", radius=6.4, tall=13.0):
	# A panel's small lever worked four ways: a square tip on a stem, out of a dark boot, broken white arcs round it
	f = face.moved(u, v)
	m.turned(node, f"fourway.{name}.boot", f, 0, 0, [(radius, -0.5), (radius, 0.7), (radius * 0.8, 1.5), (radius * 0.36, 3.2)], "boot", 24)
	for k in range(4):
		t = np.pi / 2 * k + np.pi / 4 + np.linspace(-0.5, 0.5, 7)
		ring = np.concatenate([np.stack([np.cos(t), np.sin(t)], 1) * radius * 1.16, np.stack([np.cos(t[::-1]), np.sin(t[::-1])], 1) * radius * 1.05])
		m.flat(node, f"fourway.{name}.arc.{k}", f, ring, 0.05, "white")
	m.control(f"{name}_vertical", f.at(0, 0, 1), "rotate", f.across, [[-1, 0.21], [0, 0], [1, -0.21]], parent=None if node == "fixed" else node, momentary=True, grip=(f.at(0, 0, tall), radius))
	m.control(f"{name}_lateral", f.at(0, 0, 1), "rotate", f.up, [[-1, -0.21], [0, 0], [1, 0.21]], parent=f"{name}_vertical", momentary=True)
	own = f"{name}_lateral"
	m.turned(own, f"fourway.{name}.stem", f, 0, 0, [(radius * 0.2, 1), (radius * 0.2, tall * 0.7)], "metal", 10)
	rows = [f.ring(kit.rectangle(4.2 * k, 3.6 * k, 0.5), tall * t) for t, k in ((0.62, 0.8), (0.68, 1.0), (0.96, 1.0), (1.0, 0.88))]
	m.loft(own, f"fourway.{name}.tip", np.array(rows), "key_pale", closed=True, smooth=False)
	m.cap(own, f"fourway.{name}.tip.top", rows[-1], "key_pale", f.middle)
	m.cap(own, f"fourway.{name}.tip.foot", rows[0], "key_pale", f.at(0, 0, tall * 2))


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
