# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How a fitting is laid on the built skin (details.py has the A-10's own): the skin's triangles to cast onto, a flat
# frame seated on them, and the shapes made in that frame. exterior.py's frame, inches: FS, BL, WL.
import numpy as np

import airframe
import mesh


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


def around(way, near=(0, 0, 1.0)):
	"""Two directions square to a way and to each other, the first leaning toward `near`."""
	way, near = unit(way), np.asarray(near, float)
	if abs(way @ unit(near)) > 0.98:
		near = np.array([1.0, 0, 0])
	u = unit(near - way * (near @ way))
	return u, np.cross(way, u)


class Skin:
	"""One node's built skin, or the islands of it whose names begin with `keep`."""

	def __init__(self, m, node, keep=""):
		p = m.part(node)
		v = np.array(p.vertices)
		self.node = node
		self.t = np.array([(v[f[0]], v[f[k]], v[f[k + 1]]) for f, i in zip(p.faces, p.islands) if i.startswith(keep) for k in range(1, len(f) - 1)])
		self.middle = self.t.mean(1)
		self.size = np.linalg.norm(self.t - self.middle[:, None], axis=2).max(1)

	def close(self, at, reach):
		return self.t[np.linalg.norm(self.middle - at, axis=1) < reach + self.size]

	@staticmethod
	def cast(t, o, d):
		"""How far along each ray the first of the triangles lies, nan where it meets none."""
		one, two = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
		h = np.cross(d, two)
		a = (one * h).sum(1)
		some = np.abs(a) > 1e-12
		t, one, two, h, a = t[some], one[some], two[some], h[some], a[some]
		out = np.full(len(o), np.nan)
		for i, p in enumerate(o):
			s = p - t[:, 0]
			u = (s * h).sum(1) / a
			q = np.cross(s, one)
			v = q @ d / a
			r = (two * q).sum(1) / a
			held = r[(u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (r > -1e-6)]
			if len(held):
				out[i] = held.min()
		return out


class Seat:
	"""A flat frame laid on the skin at a place: x aft, y up it (to starboard on top and below), z out of it.
	at(x, y, z) stands z over the skin itself, flat(x, y, z) over the frame."""

	def __init__(self, skin, place, look, reach=20.0, wide=2.0, above=10.0):
		# place: a point near the skin; look: the way in to it; above: how far off it its rays start
		self.above, self.node = above, skin.node
		look = unit(look)
		self.t = skin.close(np.asarray(place, float), reach + 12)
		o = np.asarray(place, float) - look * 12
		d = skin.cast(self.t, o[None], look)[0]
		if np.isnan(d):
			raise ValueError(f"no skin at {place}")
		self.o = o + look * d
		u, v = around(look)
		ring = [self.o + wide * (np.cos(a) * u + np.sin(a) * v) - look * 12 for a in np.linspace(0, 2 * np.pi, 8, endpoint=False)]
		far = skin.cast(self.t, np.array(ring), look)
		p = np.array([r + look * k for r, k in zip(ring, far) if not np.isnan(k)])
		n = np.linalg.svd(p - p.mean(0))[2][2]
		self.n = n * -np.sign(n @ look)
		x = np.array([1.0, 0, 0]) if abs(self.n[0]) < 0.9 else np.array([0, 1.0, 0])
		self.x = unit(x - self.n * (self.n @ x))
		self.y = np.cross(self.n, self.x)
		if self.y[2] < -0.3 or (abs(self.y[2]) <= 0.3 and self.y[1] < 0):
			self.y = -self.y

	def turned(self, out):
		"""The same seat, its frame facing another way: for a part that stands askew on the skin."""
		self.n = unit(np.asarray(out, float))
		self.x = unit(self.x - self.n * (self.n @ self.x))
		self.y = np.cross(self.n, self.x) * np.sign(np.cross(self.n, self.x) @ self.y)
		return self

	def flat(self, x, y, z=0.0):
		x, y, z = np.broadcast_arrays(*(np.asarray(a, float) for a in (x, y, z)))
		return self.o + x[..., None] * self.x + y[..., None] * self.y + z[..., None] * self.n

	def seen(self, p):
		p = np.asarray(p, float) - self.o
		return np.stack([p @ self.x, p @ self.y], -1)

	def lift(self, x, y):
		p = self.flat(x, y, self.above)
		d = Skin.cast(self.t, p.reshape(-1, 3), -self.n).reshape(p.shape[:-1])
		if np.isnan(d).any():
			raise ValueError(f"a fitting at {self.o.round(1)} runs off the skin")
		return self.above - d

	def at(self, x, y, z=0.0):
		x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
		return self.flat(x, y, self.lift(x, y) + z)


def oval(long, wide, count=24, middle=(0, 0)):
	a = np.linspace(0, 2 * np.pi, count, endpoint=False)
	return np.column_stack([middle[0] + long * np.cos(a), middle[1] + wide * np.sin(a)])


def swell(m, seat, name, outline, high, finish, middle=(0, 0), rows=7, shape=2.0):
	"""A smooth swelling inside an outline, highest over its middle."""
	outline, middle = np.asarray(outline, float), np.asarray(middle, float)
	rings = []
	for r in np.cos(np.linspace(0, np.pi / 2, rows))[:-1]:
		q = middle + (outline - middle) * r
		rings.append(seat.at(q[:, 0], q[:, 1], high * (1 - r ** shape) ** (1 / shape) - (0.06 if r == 1 else 0)))
	m.loft(seat.node, name, np.array(rings), finish, closed=True, inside=seat.o - seat.n * 6)
	m.cap(seat.node, f"{name}.top", rings[-1], finish, seat.o - seat.n * 6, middle=seat.at(*middle, high), smooth=True)


def mound(m, seat, name, rows, finish, around=1.25):
	"""A smooth swelling along x: rows of [x, its middle, half its breadth, height], its foot spread `around` times as wide."""
	rows = np.asarray(rows, float)
	run = np.linspace(rows[0, 0], rows[-1, 0], 40)
	mid, wide, high = (airframe.curved(rows[:, [0, k]])(run) for k in (1, 2, 3))
	across = np.linspace(-1, 1, 17)
	grid = [seat.at(np.full(17, x), c + across * max(w, 0.05) * around, h * (1 - across ** 2) ** 2 * (1 + 0.9 * across ** 2) - 0.04 * (np.abs(across) > 0.99)) for x, c, w, h in zip(run, mid, wide, high)]
	m.loft(seat.node, name, np.array(grid), finish, inside=seat.o - seat.n * 6)
	for k in (0, -1):
		m.cap(seat.node, f"{name}.end.{k}", np.array(grid[k]), finish, seat.at(run[20], mid[20], -1))


def plate(m, seat, name, outline, high, finish, bevel=0.08, sunk=0.06, copy=0):
	"""A thin plate lying on the skin."""
	outline = np.asarray(outline, float)
	middle = outline.mean(0)
	size = np.linalg.norm(outline - middle, axis=1).mean()
	line = split(outline, 1.5)
	rings = [seat.at(*(middle + (line - middle) * r).T, z) for r, z in ((1, -sunk), (1, high * 0.6), (1 - bevel / size, high), (0.6, high), (0.25, high))]
	m.loft(seat.node, name, np.array(rings), finish, closed=True, inside=seat.o - seat.n * 6, smooth=False, copy=copy)
	m.cap(seat.node, f"{name}.top", rings[-1], finish, seat.o - seat.n * 6, middle=seat.at(*middle, high), copy=copy)


def drum(m, seat, name, profile, finish, middle=(0, 0), columns=24):
	"""A round head standing square to the skin: a profile of [radius, height]; the last ring is closed."""
	rings = [seat.flat(*oval(r, r, columns, middle).T, z) for r, z in profile]
	base = seat.lift(*(np.array([v], float) for v in middle))[0]
	rings = [r + seat.n * base for r in rings]
	pick = finish if callable(finish) else lambda i, j: finish
	m.loft(seat.node, name, np.array(rings), pick, closed=True, inside=seat.flat(*middle, base + profile[-1][1] * 0.3 - 0.5), smooth=False)
	m.cap(seat.node, f"{name}.top", rings[-1], pick(len(profile) - 2, 0), seat.flat(*middle, base - 6))


def blade(m, node, name, foot, tip, side, thick, finish, sunk=0.5, copy=0):
	"""A blade aerial: foot and tip each its fore and aft corners, `side` the way across it."""
	(a, b), (c, d) = (np.asarray(v, float) for v in (foot, tip))
	side = unit(side)
	down = unit((a + b) / 2 - (c + d) / 2) * sunk
	rows = []
	for k, slim, cut in ((0, 1, 0), (0.5, 0.85, 0), (0.94, 0.7, 0), (0.985, 0.6, 0.1), (1, 0.3, 0.2)):
		p, q = a + (c - a) * k, b + (d - b) * k
		if k == 0:
			p, q = p + down, q + down
		way = q - p
		p, q = p + way * cut * 0.5, q - way * cut * 0.5
		rows.append([p + (q - p) * x + side * thick / 2 * slim * s for x, s in ((0, 0), (0.06, 0.5), (0.22, 1), (0.8, 1), (1, 0.3), (1, -0.3), (0.8, -1), (0.22, -1), (0.06, -0.5))])
	rows = np.array(rows)
	m.loft(node, name, rows, finish, closed=True, copy=copy)
	m.cap(node, f"{name}.tip", rows[-1], finish, rows[0].mean(0), copy=copy)


def split(outline, step):
	"""A closed outline with its long sides divided."""
	p = np.asarray(outline, float)
	return np.vstack([a + (b - a) * np.linspace(0, 1, max(2, int(np.ceil(np.linalg.norm(b - a) / step)) + 1))[:-1, None] for a, b in zip(p, np.roll(p, -1, 0))])


def hole(m, seat, name, outline, deep, finish, floor=None, reach=14.0, behind=9.0):
	"""An opening cut in the skin with walls down to a floor; deep is a depth, or a function of x and y; floor is its finish, or "open" for none. Returns the piece cut out."""
	outline = np.asarray(outline, float)
	near = lambda c, n: (n @ seat.n > 0.3) & (np.linalg.norm(c - seat.o, axis=1) < reach) & ((c - seat.o) @ seat.n > -behind)
	piece, rest = mesh.window(m.part(seat.node), outline, seat.seen, near)
	if not piece.faces:
		raise ValueError(f"{name} cuts nothing")
	m.parts[seat.node] = rest
	line = split(outline, 0.8)
	top = seat.lift(*line.T)
	depth = deep(*line.T) if callable(deep) else np.full(len(line), float(deep))
	rings = np.array([seat.flat(*line.T, top - depth * k) for k in (0, 0.5, 1)])
	m.loft(seat.node, f"{name}.walls", rings, finish, closed=True, inside=rings.mean((0, 1)), inward=True, smooth=False)
	if floor != "open":
		m.cap(seat.node, f"{name}.floor", rings[-1], floor or finish, rings[-1].mean(0) - seat.n * 20)
	return piece


def bars(m, seat, name, outline, count, finish, half=0.12, sunk=0.15):
	"""Slats standing across an opening of four corners, or of a circle [x, y, radii], evenly spaced along it."""
	q = np.asarray(outline, float)
	for i in range(count):
		k = (i + 1) / (count + 1)
		a, b = q[0] + (q[1] - q[0]) * k, q[3] + (q[2] - q[3]) * k
		way = unit(b - a)
		side = np.array([-way[1], way[0]]) * half
		line = np.linspace(0, 1, 5)[:, None]
		lay = lambda off, z: seat.at(*(a + (b - a) * line + off).T, z)
		m.loft(seat.node, f"{name}.bar", np.stack([lay(-side, -0.5 - sunk), lay(-side, -sunk), lay(side, -sunk), lay(side, -0.5 - sunk)], 1), finish, inside=seat.o - seat.n * 3, smooth=False, copy=i)
