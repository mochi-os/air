# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Closed solids as triangles (n, 3, 3) facing out, in the measuring frame, for the gear, bays and fittings; and a rig that
# folds them from the pose they are measured in to the pose the model rests in. numpy only.
import numpy as np


def triangles(grid, closed=False):
	# A grid's faces as triangles: (n, 3, 3)
	g = np.concatenate([grid, grid[:, :1]], 1) if closed else grid
	a, b, c, d = g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]
	t = np.concatenate([np.stack([a, b, c], -2).reshape(-1, 3, 3), np.stack([a, c, d], -2).reshape(-1, 3, 3)])
	return t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-7]


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


def closed(t):
	# A solid's faces turned out, by its signed volume
	o = t.reshape(-1, 3).mean(0)
	return t if (np.cross(t[:, 0] - o, t[:, 1] - o) * (t[:, 2] - o)).sum() > 0 else t[:, ::-1]


def quads(a, b, c, d):
	return np.concatenate([np.stack([a, b, c], -2).reshape(-1, 3, 3), np.stack([a, c, d], -2).reshape(-1, 3, 3)])


def real(t):
	return t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-7]


def across(d):
	# Two directions square to one
	d = unit(d)
	a = unit(np.cross(d, [0, 0, 1.0] if abs(d[2]) < 0.9 else [1.0, 0, 0]))
	return a, np.cross(d, a)


def rings(rows, caps=True):
	# Closed rings one after another as a solid: (rows, columns, 3)
	r = np.asarray(rows, float)
	n = np.roll(r, -1, 1)
	t = [quads(r[:-1], r[1:], n[1:], n[:-1])]
	if caps:
		for q, flip in ((r[0], True), (r[-1], False)):
			f = np.stack([np.broadcast_to(q.mean(0), q.shape), np.roll(q, -1, 0), q], 1)
			t.append(f if not flip else f[:, ::-1])
	return closed(real(np.concatenate(t)))


def round_(origin, direction, profile, n=20):
	# A body of revolution: profile [(along, radius), ...] from an origin along a direction
	a, b = across(direction)
	d, o = unit(direction), np.asarray(origin, float)
	turn = np.linspace(0, 2 * np.pi, n, endpoint=False)
	edge = np.cos(turn)[:, None] * a + np.sin(turn)[:, None] * b
	return rings([o + d * u + edge * max(r, 1e-4) for u, r in profile])


def tube(a, b, ra, rb=None, n=16, bevel=0.0):
	a, b = np.asarray(a, float), np.asarray(b, float)
	long, rb = np.linalg.norm(b - a), ra if rb is None else rb
	e = min(bevel, long / 3)
	line = [(0, ra - e), (e, ra), (long - e, rb), (long, rb - e)] if e else [(0, ra), (long, rb)]
	return round_(a, b - a, line, n)


def hose(points, r, n=8, times=6):
	# A pipe along a smooth curve through places
	p = np.asarray(points, float)
	if len(p) > 2 and times > 1:
		q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
		t = np.linspace(0, 1, times, endpoint=False)[:, None]
		p = np.concatenate([0.5 * (2 * q[i] + (q[i + 1] - q[i - 1]) * t + (2 * q[i - 1] - 5 * q[i] + 4 * q[i + 1] - q[i + 2]) * t**2 + (3 * q[i] - q[i - 1] - 3 * q[i + 1] + q[i + 2]) * t**3) for i in range(1, len(q) - 2)] + [p[-1:]])
	d = np.gradient(p, axis=0)
	d /= np.linalg.norm(d, axis=1)[:, None]
	a = across(d[0])[0]
	turn = np.linspace(0, 2 * np.pi, n, endpoint=False)
	out = []
	for c, u in zip(p, d):
		a = unit(a - (a @ u) * u)
		out.append(c + r * (np.cos(turn)[:, None] * a + np.sin(turn)[:, None] * np.cross(u, a)))
	return rings(out)


def alike(t, turned):
	# Strips wound alike, all turned or none, as most of their area is in `turned`, the same faces turned one by one: on a lip that
	# rolls over, a face past the turn looks away from the place the rest look at
	area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
	return t if area[(t == turned).all((1, 2))].sum() * 2 >= area.sum() else t[:, ::-1]


def eared(polygon):
	# A simple polygon (n, 2) cut into triangles: rows of three indices
	p, left, out = np.asarray(polygon, float), list(range(len(polygon))), []
	cross = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	if sum(p[i - 1, 0] * p[i, 1] - p[i, 0] * p[i - 1, 1] for i in range(len(p))) < 0:
		left = left[::-1]
	while len(left) > 3:
		best = None
		for k in range(len(left)):
			i, j, m = left[k - 1], left[k], left[(k + 1) % len(left)]
			area = cross(p[i], p[j], p[m])
			if area <= 1e-12:
				continue
			if any(cross(p[i], p[j], p[q]) > -1e-12 and cross(p[j], p[m], p[q]) > -1e-12 and cross(p[m], p[i], p[q]) > -1e-12 for q in left if q not in (i, j, m)):
				continue
			long = max(np.hypot(*(p[i] - p[j])), np.hypot(*(p[j] - p[m])), np.hypot(*(p[m] - p[i])))
			if best is None or area / long**2 > best[0]:
				best = area / long**2, k
		if best is None:        # only slivers are left
			left.pop(min(range(len(left)), key=lambda k: abs(cross(p[left[k - 1]], p[left[k]], p[left[(k + 1) % len(left)]]))))
			continue
		k = best[1]
		out.append((left[k - 1], left[k], left[(k + 1) % len(left)]))
		left.pop(k)
	return np.array(out + [tuple(left)])


def plate(origin, u, v, outline, thick, middle=True, bevel=0.0):
	# A flat plate: its outline in the directions u and v from an origin, `thick` through (about the plane, or on its u x v side)
	o, u, v, p = np.asarray(origin, float), unit(u), unit(v), np.asarray(outline, float)
	n = unit(np.cross(u, v))
	low, high = (-thick / 2, thick / 2) if middle else (0.0, thick)
	if (p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]).sum() < 0:        # its edges run round it the way eared() turns its faces
		p = p[::-1]
	face = o + p[:, :1] * u + p[:, 1:] * v
	i = eared(p)
	a, b = face + n * low, face + n * high
	if bevel:
		c = p.mean(0)
		small = o + (c + (p - c) * (1 - bevel / np.maximum(np.hypot(*(p - c).T), 1e-6))[:, None]) @ np.stack([u, v])
		s, e = small + n * low, small + n * high
		a, b = face + n * (low + bevel), face + n * (high - bevel)
		sides = [quads(s, a, np.roll(a, -1, 0), np.roll(s, -1, 0)), quads(b, e, np.roll(e, -1, 0), np.roll(b, -1, 0))]
	else:
		s, e, sides = a, b, []
	return closed(real(np.concatenate([s[i], e[i][:, ::-1], quads(a, b, np.roll(b, -1, 0), np.roll(a, -1, 0))] + sides)))


def box(middle, u, v, size, bevel=0.0):
	# A block: its middle, two directions, and its size along them and across both
	a, b, c = np.asarray(size, float)
	return plate(middle, u, v, [(-a / 2, -b / 2), (a / 2, -b / 2), (a / 2, b / 2), (-a / 2, b / 2)], c, bevel=bevel)


def bar(a, b, side, wide, thick, ends=None, bevel=0.0):
	# A flat arm from place to place: `wide` toward `side` at one end and ends[0] at the other, round-ended
	a, b = np.asarray(a, float), np.asarray(b, float)
	u = unit(b - a)
	v = unit(np.asarray(side, float) - (np.asarray(side, float) @ u) * u)
	long, w0, w1 = np.linalg.norm(b - a), wide / 2, (wide if ends is None else ends) / 2
	turn = np.radians(np.arange(-90, 91, 30))
	line = [(long + w1 * np.cos(t), w1 * np.sin(t)) for t in turn] + [(-w0 * np.cos(t), -w0 * np.sin(t)) for t in turn]
	return plate(a, u, v, line, thick, bevel=bevel)


def beam(a, b, side, sections, bevel=0.25):
	# A member of changing width and depth from place to place: sections [(share of the way, width toward side, depth), ...], its corners cut
	a, b = np.asarray(a, float), np.asarray(b, float)
	u = unit(b - a)
	v = unit(np.asarray(side, float) - (np.asarray(side, float) @ u) * u)
	w = np.cross(u, v)
	rows = []
	for t, wide, deep in sections:
		x, y = wide / 2, deep / 2
		c = min(bevel, x * 0.6, y * 0.6)
		ring = [(x - c, y), (c - x, y), (-x, y - c), (-x, c - y), (c - x, -y), (x - c, -y), (x, c - y), (x, y - c)]
		rows.append([a + (b - a) * t + v * p + w * q for p, q in ring])
	return rings(rows)


def mirrored(t):
	return (t * [1, -1, 1])[:, ::-1]


def turning(axis, angle):
	k, c, s = unit(axis), np.cos(angle), np.sin(angle)
	x = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
	return np.eye(3) + s * x + (1 - c) * x @ x


def angle(a, b, axis):
	# The turn about an axis that takes a's direction, seen along the axis, to b's
	k = unit(axis)
	a, b = a - (a @ k) * k, b - (b @ k) * k
	return float(np.arctan2(np.cross(a, b) @ k, a @ b))


class Rig:
	# Joints in the pose the parts are measured in. Each has its parent, its place and axis there, the drive that moves it and
	# amount(value of the drive) in radians or inches from that pose; at rest every drive stands at 0
	def __init__(self):
		self.joints = {}

	def add(self, name, place, axis, drive, amount, parent=None, motion="rotate", steps=(0, 1)):
		self.joints[name] = {"parent": parent, "place": np.asarray(place, float), "axis": unit(axis), "drive": drive, "amount": amount, "motion": motion, "steps": steps}

	def matrix(self, name, drives, skip=False):
		# Where a joint takes places of the measured pose, with drives {name: value}, those not named at 0; `skip` leaves out its own turn
		if name is None:
			return np.eye(4)
		j = self.joints[name]
		m = self.matrix(j["parent"], drives)
		if skip:
			return m
		amount, own = j["amount"](drives.get(j["drive"], 0.0)), np.eye(4)
		if j["motion"] == "show":        # it stays where it is, drawn or not
			return m
		if j["motion"] == "slide":
			own[:3, 3] = j["axis"] * amount
		else:
			own[:3, :3] = turning(j["axis"], amount)
			own[:3, 3] = j["place"] - own[:3, :3] @ j["place"]
		return m @ own

	def moved(self, t, name, drives, rest=False):
		# Triangles taken to where drives put a joint: from the measured pose, or from the model's rest
		m = self.matrix(name, drives)
		if rest:
			m = m @ np.linalg.inv(self.matrix(name, {}))
		return t @ m[:3, :3].T + m[:3, 3]

	def entries(self):
		# {node: (its place at rest, its axis at rest, its keys from rest, the joint)}
		out = {}
		for name, j in self.joints.items():
			m = self.matrix(name, {}, skip=True)
			keys = [[float(v), float(j["amount"](v) - j["amount"](0.0))] for v in j["steps"]]
			out[name] = m[:3, :3] @ j["place"] + m[:3, 3], m[:3, :3] @ j["axis"], keys, j
		return out
