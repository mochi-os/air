# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands on the F-16's skin or hangs from it: the arresting hook, blades, vents, lights, the receptacle.
# Inches, in exterior.py's frame (FS, BL, WL). Places from facts.json `fittings`.
import numpy as np

import airframe
import fittings as F
import mesh
import rig
import surfaces

FACTS = airframe.FACTS["fittings"]
at = lambda p: np.array([p[0], p[2], p[1]], float)     # facts give FS, WL, BL
hull, housing = airframe.Skin("body"), airframe.Skin("housing")


def low(s, b=0.0):
	"""The waterline of the skin's underside at a station and buttline, aft of the main wheels."""
	s, b = np.broadcast_arrays(np.asarray(s, float), np.abs(np.asarray(b, float)))
	out = np.empty(s.shape)
	for i in np.ndindex(s.shape):
		h = (hull if s[i] < airframe.BODY["aft"] else housing).half(np.array([s[i]]))[0]
		n = int(np.argmax(np.diff(h[:, 0]) < -1e-6)) or len(h) - 1
		out[i] = np.interp(b[i], h[: n + 1, 0], h[: n + 1, 1])
	return out


def outward(s, b, d=0.3):
	"""The way out of the underside there."""
	n = np.array([float(low(s + d, b) - low(s - d, b)) / (2 * d), float(low(s, b + d) - low(s, b - d)) / (2 * d), -1.0])
	return F.unit(n)


# --- the arresting hook ----------------------------------------------------------------------------------------------
def hook(m, opened, outlined):
	"""A flat spring strap from a fork under the belly, a shoe on its upper side that stows in a recess."""
	h = FACTS["hook"]
	pivot = at(h["pivot"])
	rest = np.radians(h["rests"])
	way = np.array([np.cos(rest), 0, np.sin(rest)])     # stowed, aft and a little up
	up = np.array([-way[2], 0, way[0]])
	side = np.array([0, 1.0, 0])
	place = lambda along, high=0.0, across=0.0: pivot + way * along + up * high + side * across
	m.joint("hook", pivot, None, "rotate", (0, 1, 0), "hook", rig.eased(np.radians(h["swings"])))
	long, wide = h["length"], h["wide"] / 2
	first, last = h["shoe"]
	# the strap: thick and deep at its root, thinned by a step half way, its end a round plate under the shoe
	run = np.array([5.5, 8.5, 9.5, 14.0, h["step"] - 1.0, h["step"] + 0.6, first - 1.5, first + 0.4, first + 1.6, first + 2.9, first + 4.0, first + 4.9, first + 5.4])
	half = np.interp(run, [5.5, 9.5, 14.0, first - 1.5], [1.25, 1.25, wide, wide])
	round_ = run > first
	half[round_] = h["plate"] / 2 * np.sqrt(np.clip(1 - ((run[round_] - first - 2.0) / 3.45) ** 2, 0.02, 1))
	thick = np.interp(run, [5.5, 9.5, 14.0, h["step"] - 1.0, h["step"] + 0.6, first, long], [2.4, 2.2, 1.25, 1.05, 0.62, 0.55, 0.5])
	ring = np.array([(-1, -0.7), (-0.93, -1), (0.93, -1), (1, -0.7), (1, 0.7), (0.93, 1), (-0.93, 1), (-1, 0.7)])
	rows = np.array([[place(x, q[1] * t / 2, q[0] * w) for q in ring] for x, w, t in zip(run, half, thick)])
	m.loft("hook", "hook.strap", rows, lambda i, j: "black" if run[i] > first - 1.6 else "steel", closed=True, smooth=False)
	m.cap("hook", "hook.strap.fore", rows[0], "steel", rows[1].mean(0))
	m.cap("hook", "hook.strap.aft", rows[-1], "black", rows[-2].mean(0))
	# the shoe: a round nose the cable bears on, a waist round it, and a body with its rear corners cut
	nose = h["plate"] / 2 * 0.92
	turn = np.linspace(np.pi / 2, 3 * np.pi / 2, 15)
	def outline(k, back, cut):
		front = np.column_stack([first + nose + nose * k * np.cos(turn), nose * k * np.sin(turn)])
		tail = np.array([(back, -nose * k * 0.62), (back, nose * k * 0.62), (back - cut, nose * k)])
		return np.vstack([front, [(back - cut, -nose * k)], tail])
	tall = h["high"]
	levels = [(0.2, 1.0, last - 2.6), (0.42, 1.0, last - 2.5), (0.55, 0.86, last - 2.2), (1.2, 0.82, last - 2.0), (1.45, 0.95, last - 1.4), (1.6, 1.0, last - 0.9), (tall - 0.15, 1.0, last), (tall, 0.95, last - 0.1)]
	rows = np.array([[place(x, z, y) for x, y in outline(k, back, 2.2)] for z, k, back in levels])
	m.loft("hook", "hook.shoe", rows, "black", closed=True, smooth=False)
	m.cap("hook", "hook.shoe.top", rows[-1], "black", rows[0].mean(0))
	m.cap("hook", "hook.shoe.foot", rows[0], "black", rows[-1].mean(0))
	for k, (x, y) in enumerate(((first + 1.6, 0.8), (first + 1.6, -0.8), (first + 3.4, 0))):
		m.tube("hook", "hook.shoe.bolt", [place(x, tall - 0.05, y), place(x, tall + 0.03, y)], 0.32, "steel", columns=10, copy=k)
	# its root: a fork's two arms round the pivot, bolted to the strap
	for k, y in enumerate((-1, 1)):
		line = [place(-1.4, 0.3), place(-0.9, 1.15), place(0.6, 1.4), place(6.2, 1.3), place(9.4, 1.15), place(9.8, 0.5), place(9.8, -0.7), place(9.2, -1.25), place(4.0, -1.35), place(-0.6, -1.3), place(-1.35, -0.7)]
		F.web(m, "hook", "hook.fork", np.array(line) + side * y * 1.55, side, 0.55, "steel", copy=k)
	for k, x in enumerate((6.6, 8.8)):
		F.pin(m, "hook", "hook.bolt", place(x), side, 2.05, 0.42, copy=k)
	m.box("hook", "hook.block", place(7.6), (2.0, 1.27, 1.0), "steel", axes=np.array([way, side, up]), bevel=0.15)
	F.pin(m, "airframe", "hook.pivot", pivot, side, 2.9, 0.8, "steel", columns=16)
	# what carries it: two cheeks down from the belly, a plate along them, and the jack that lowers it ahead
	for k, y in enumerate((-1, 1)):
		b = y * 2.3
		s = np.array([pivot[0] - 9.5, pivot[0] - 4, pivot[0] + 2.2, pivot[0] + 4.5])
		top = low(s, b) + 0.4
		line = [(s[0], b, top[0]), (s[1], b, top[1]), (s[2], b, top[2]), (s[3], b, top[3]), (s[3] - 1.4, b, pivot[2] - 0.4), (pivot[0] + 1.2, b, pivot[2] - 1.75), (pivot[0] - 1.2, b, pivot[2] - 1.75), (pivot[0] - 5.0, b, pivot[2] - 1.0), (s[0] + 0.8, b, float(low(s[0] + 0.8, b)) - 0.6)]
		F.web(m, "airframe", "hook.cheek", line, side, 0.6, "gear", copy=k)
	s = np.linspace(pivot[0] - 13.5, pivot[0] - 3.0, 5)
	rows = np.array([[(x, y, float(low(x, y)) - d) for y, d in ((-2.6, -0.1), (-2.35, 0.55), (2.35, 0.55), (2.6, -0.1))] for x in s])
	m.loft("airframe", "hook.housing", rows, "gear", inside=(pivot[0], 0, 90), smooth=False)
	for i, k in ((0, 1), (-1, -2)):
		m.cap("airframe", f"hook.housing.{k}", rows[i], "gear", rows[k].mean(0))
	m.tube("airframe", "hook.damper", [(pivot[0] - 11.5, 0, float(low(pivot[0] - 11.5)) - 0.9), (pivot[0] - 5.0, 0, pivot[2] - 0.2), (pivot[0] - 4.9, 0, pivot[2] - 0.2), (pivot[0] - 1.0, 0, pivot[2])], [0.95, 0.95, 0.5, 0.5], "oleo", columns=14)
	# the recess its shoe lies in, cut through the skin
	a, b = place(first - 0.9)[0], place(last + 1.0)[0]
	w = h["plate"] / 2 + 0.55
	corners = [(a, -w), (b, -w), (b, w), (a, w)]
	opened(m, outlined(corners), lambda c, n: (n[:, 2] < -0.3) & (np.abs(c[:, 1]) < 9) & (c[:, 0] > a - 6) & (c[:, 0] < b + 6) & (c[:, 2] < 80))
	n = np.vstack([p + (q - p) * np.linspace(0, 1, 7)[:-1, None] for p, q in zip(np.array(corners, float), np.roll(np.array(corners, float), -1, 0))])
	edge = low(n[:, 0], n[:, 1])
	roof = float(place(last, tall)[2]) + 0.5
	rows = np.array([np.column_stack([n, edge + 0.02]), np.column_stack([n, (edge + roof) / 2]), np.column_stack([n, np.full(len(n), roof)])])
	m.loft("airframe", "hook.well", rows, "bay", closed=True, inside=((a + b) / 2, 0, (roof + edge.min()) / 2), inward=True, smooth=False)
	m.cap("airframe", "hook.well.roof", rows[-1], "bay", ((a + b) / 2, 0, roof + 20))


def blade(m):
	"""The blade antenna under the tail, starboard of the hook."""
	b = FACTS["blade"]
	near, far = b["buttline"]
	(f0, _), (a0, _) = b["root"]
	(f1, w1), (a1, _) = b["tip"]
	rows = []
	for k in (0, 0.5, 0.94, 0.985, 1.0):
		fore, back, y = f0 + (f1 - f0) * k, a0 + (a1 - a0) * k, near + (far - near) * k
		top = float(low((f0 + a0) / 2, near)) + 0.5
		z, thin = top + (w1 - top) * k, b["thick"] / 2 * (1 - 0.35 * k) * (0.45 if k == 1 else 1)
		fore += 0.35 * (k > 0.97) + 0.25 * (k == 1)
		back -= 0.25 * (k > 0.97) + 0.25 * (k == 1)
		c = back - fore
		rows.append([(fore + c * x, y + s * thin, z) for x, s in ((0, 0), (0.08, 0.55), (0.25, 1), (0.8, 1), (1, 0.3), (1, -0.3), (0.8, -1), (0.25, -1), (0.08, -0.55))])
	rows = np.array(rows)
	m.loft("airframe", "blade.tail", rows, "paint", closed=True)
	m.cap("airframe", "blade.tail.tip", rows[-1], "paint", rows[0].mean(0))
	s = np.array([f0 - 0.9, f0 - 0.3, a0 + 0.3, a0 + 0.9])     # its foot's plate
	y = np.array([near - 1.6, near - 1.2, near + 1.2, near + 1.6])
	grid = np.array([[(x, v, float(low(x, v)) - (0.12 if 0 < i < 3 and 0 < j < 3 else -0.05)) for j, v in enumerate(y)] for i, x in enumerate(s)])
	m.loft("airframe", "blade.tail.foot", grid, "paint", inside=((f0 + a0) / 2, near, 90), smooth=False)


# --- what stands on the skin --------------------------------------------------------------------------------------------
class Skin:
	"""The built skin's triangles, to cast fittings onto."""
	def __init__(self, m, keep):
		p = m.part("airframe")
		v = np.array(p.vertices)
		self.t = np.array([(v[f[0]], v[f[k]], v[f[k + 1]]) for f, i in zip(p.faces, p.islands) if i.startswith(keep) for k in range(1, len(f) - 1)])
		self.middle = self.t.mean(1)

	def close(self, at, reach):
		# The triangles within reach of a place: any too long to be found by their middles alone are kept
		size = np.linalg.norm(self.t - self.middle[:, None], axis=2).max(1)
		return self.t[np.linalg.norm(self.middle - at, axis=1) < reach + size]

	@staticmethod
	def cast(t, o, d):
		"""The first of the triangles each ray meets: its distance, nan where it meets none."""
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
			held = r[(u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (r > -1e-6)]     # nothing behind where it starts
			if len(held):
				out[i] = held.min()
		return out


class Seat:
	"""A flat frame laid on the skin at a place: x aft, y up it (to port on top), z out of it. at(x, y, z) stands z over the skin itself."""
	def __init__(self, skin, place, look, reach=20.0, wide=2.0, above=10.0):
		# place: a point near the skin; look: the way in to it; above: how far off the skin its rays start, less where something overhangs
		self.above = above
		look = F.unit(look)
		self.t = skin.close(np.asarray(place, float), reach + 12)
		o = np.asarray(place, float) - look * 12
		d = skin.cast(self.t, o[None], look)[0]
		if np.isnan(d):
			raise ValueError(f"no skin at {place}")
		self.o = o + look * d
		u, v = F.around(look)
		ring = [self.o + wide * (np.cos(a) * u + np.sin(a) * v) - look * 12 for a in np.linspace(0, 2 * np.pi, 8, endpoint=False)]
		far = skin.cast(self.t, np.array(ring), look)
		p = np.array([r + look * k for r, k in zip(ring, far) if not np.isnan(k)])
		n = np.linalg.svd(p - p.mean(0))[2][2]
		self.n = n * -np.sign(n @ look)
		self.x = F.unit(np.array([1.0, 0, 0]) - self.n * self.n[0])
		self.y = np.cross(self.n, self.x)
		if self.y[2] < -1e-6 or (abs(self.y[2]) < 0.2 and self.y[1] > 0):
			self.y = -self.y

	def flat(self, x, y, z=0.0):
		x, y, z = np.broadcast_arrays(*(np.asarray(a, float) for a in (x, y, z)))
		return self.o + x[..., None] * self.x + y[..., None] * self.y + z[..., None] * self.n

	def seen(self, p):
		# Places given in the jet's frame, in this one: x, y
		p = np.asarray(p, float) - self.o
		return np.stack([p @ self.x, p @ self.y], -1)

	def spot(self, s, b, way=(0, 0, -1.0)):
		# Where the skin is at a station and buttline, in this frame
		way = np.asarray(way, float)
		o = np.array([s, b, self.o[2]], float) - way * 40
		return self.seen(o + way * Skin.cast(self.t, o[None], way)[0])

	def lift(self, x, y):
		"""How far the skin stands off the flat frame there."""
		p = self.flat(x, y, self.above)
		d = Skin.cast(self.t, p.reshape(-1, 3), -self.n).reshape(p.shape[:-1])
		if np.isnan(d).any():
			raise ValueError(f"a fitting at {self.o.round(1)} runs off the skin")
		return self.above - d

	def at(self, x, y, z=0.0):
		x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
		return self.flat(x, y, self.lift(x, y) + z)


def smoothed(outline, count):
	"""A closed outline of a few corners as a smooth, evenly spaced one that never turns inward."""
	p = np.asarray(outline, float)
	n = len(p)
	out = []
	for i in range(n):
		a, b, c, d = p[i - 1], p[i], p[(i + 1) % n], p[(i + 2) % n]
		for k in np.linspace(0, 1, 8, endpoint=False):
			out.append(0.5 * (2 * b + (c - a) * k + (2 * a - 5 * b + 4 * c - d) * k * k + (3 * b - a - 3 * c + d) * k ** 3))
	out = np.array(out)
	hull = []     # its convex hull, walked round
	for q in sorted(map(tuple, out)) + sorted(map(tuple, out), reverse=True):
		while len(hull) > 1 and (hull[-1][0] - hull[-2][0]) * (q[1] - hull[-2][1]) - (hull[-1][1] - hull[-2][1]) * (q[0] - hull[-2][0]) <= 1e-9:
			hull.pop()
		hull.append(q)
	hull = np.array([h for i, h in enumerate(hull) if i == 0 or h != hull[i - 1]])
	ring = np.vstack([hull, hull[:1]]) if tuple(hull[0]) != tuple(hull[-1]) else hull
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
	t = np.linspace(0, run[-1], count, endpoint=False)
	return np.column_stack([np.interp(t, run, ring[:, 0]), np.interp(t, run, ring[:, 1])])


def oval(long, wide, count=20, middle=(0, 0)):
	a = np.linspace(0, 2 * np.pi, count, endpoint=False)
	return np.column_stack([middle[0] + long * np.cos(a), middle[1] + wide * np.sin(a)])


def drop(nose, tail, half, fattest, count=14):
	"""A drop's outline along x: a round nose, a pointed tail."""
	k = (1 - np.cos(np.linspace(0, np.pi, count))) / 2
	w = np.where(k < fattest, np.sqrt(np.clip(1 - (1 - k / fattest) ** 2, 0, 1)), np.cos(np.clip((k - fattest) / (1 - fattest), 0, 1) * np.pi / 2) ** 1.15)
	x = nose + (tail - nose) * k
	return np.vstack([np.column_stack([x, half * w]), np.column_stack([x, -half * w])[-2:0:-1]])


def swell(m, node, name, seat, outline, middle, high, finish, rows=7, shape=2.0, **how):
	"""A smooth swelling inside an outline, highest over `middle`."""
	outline, middle = np.asarray(outline, float), np.asarray(middle, float)
	k = np.cos(np.linspace(0, np.pi / 2, rows))[:-1]
	rings = []
	for r in k:
		q = middle + (outline - middle) * r
		rings.append(seat.at(q[:, 0], q[:, 1], high * (1 - r ** shape) ** (1 / shape) - (0.06 if r == 1 else 0)))
	m.loft(node, name, np.array(rings), finish, closed=True, inside=seat.o - seat.n * 6, **how)
	top = seat.at(*middle, high)
	m.cap(node, f"{name}.top", rings[-1], finish, seat.o - seat.n * 6, middle=top, smooth=True)


def mound(m, node, name, seat, rows, finish, around=1.3):
	"""A smooth swelling along x: rows of [x, its middle, half its breadth, height]; its foot spread `around` times as wide."""
	rows = np.asarray(rows, float)
	run = np.linspace(rows[0, 0], rows[-1, 0], 40)
	mid, wide, high = (airframe.curved(rows[:, [0, k]])(run) for k in (1, 2, 3))
	across = np.linspace(-1, 1, 17)
	grid = []
	for x, c, w, h in zip(run, mid, wide, high):
		z = h * (1 - across ** 2) ** 2 * (1 + 0.9 * across ** 2) - 0.04 * (np.abs(across) > 0.99)
		grid.append(seat.at(np.full(17, x), c + across * max(w, 0.05) * around, z))
	m.loft(node, name, np.array(grid), finish, inside=seat.o - seat.n * 6)
	return lambda x, y: np.interp(x, run, high) * np.where(np.abs(y - np.interp(x, run, mid)) < np.maximum(np.interp(x, run, wide), 0.05) * around, (lambda q: (1 - q ** 2) ** 2 * (1 + 0.9 * q ** 2))((y - np.interp(x, run, mid)) / (np.maximum(np.interp(x, run, wide), 0.05) * around)), 0)


def plate(m, node, name, seat, outline, high, finish, bevel=0.08, inner=(0.6, 0.25), copy=0):
	"""A thin plate lying on the skin."""
	outline = np.asarray(outline, float)
	middle = outline.mean(0)
	size = np.linalg.norm(outline - middle, axis=1).mean()
	rings = [seat.at(*(middle + (outline - middle) * r).T, z) for r, z in ((1, -0.06), (1, high * 0.6), (1 - bevel / size, high), *((q, high) for q in inner))]
	m.loft(node, name, np.array(rings), finish, closed=True, inside=seat.o - seat.n * 6, smooth=False, copy=copy)
	m.cap(node, f"{name}.top", rings[-1], finish, seat.o - seat.n * 6, middle=seat.at(*middle, high), copy=copy)


def fin(m, node, name, foot, tip, side, thick, finish, copy=0, sunk=0.35):
	"""A blade antenna: foot and tip each its fore and aft corners, `side` the way across it."""
	(a, b), (c, d) = (np.asarray(v, float) for v in (foot, tip))
	side = F.unit(side)
	down = F.unit((a + b) / 2 - (c + d) / 2) * sunk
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


def hole(m, name, seat, outline, deep, finish, reach=14.0, lean=(0.0, 0.0), small=1.0, floor=True, rows=3, over=None):
	"""An opening cut in the skin with walls down to a floor. deep: a depth, or a function of x and y; returns the piece cut out."""
	outline = np.asarray(outline, float)
	piece, rest = mesh.window(m.part("airframe"), outline, seat.seen, lambda c, n: (n @ seat.n > 0.3) & (np.linalg.norm(c - seat.o, axis=1) < reach) & ((c - seat.o) @ seat.n > -9))     # the skin only, not what lies behind it
	if not piece.faces:
		raise ValueError(f"{name} cuts nothing")
	m.parts["airframe"] = rest
	line = np.vstack([a + (b - a) * np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 0.8) + 1))[:-1, None] for a, b in zip(outline, np.roll(outline, -1, 0))])
	middle = line.mean(0)
	depth = deep if callable(deep) else (lambda x, y: np.full(np.shape(x), float(deep)))
	top = seat.lift(line[:, 0], line[:, 1])
	raised = over(line[:, 0], line[:, 1]) if over else np.zeros(len(line))
	rings = []
	for k in np.linspace(0, 1, rows):
		q = middle + (line - middle) * (1 + (small - 1) * k) + np.asarray(lean) * k
		rings.append(seat.flat(line[:, 0], line[:, 1], top + raised) * (1 - k) + seat.flat(q[:, 0], q[:, 1], top - depth(line[:, 0], line[:, 1])) * k)
	middle3 = np.array(rings[-1]).mean(0)
	m.loft("airframe", f"{name}.walls", np.array(rings), finish, closed=True, inside=np.array(rings).mean((0, 1)), inward=True, smooth=False)
	if floor:
		m.cap("airframe", f"{name}.floor", rings[-1], finish, middle3 - seat.n * 20)
	return piece


SKINS = ("body", "fore", "radome", "housing", "fairing", "intake", "nose", "shelf", "glove")


def nose(m, skin):
	"""The boom, the probes, the lightning strips, the fairings and blades ahead of the canopy."""
	b = FACTS["boom"]
	a, z = (at(p) for p in b["axis"])
	way, run = F.unit(z - a), np.array(b["profile"], float)
	(first, last), middle = b["dark"], (run[1:, 0] + run[:-1, 0]) / 2
	m.tube("airframe", "boom", [a + way * x for x in run[:, 0]], run[:, 1], lambda i, j: "steel" if middle[i] < first else "black" if middle[i] < last else "bare", columns=16, ends=False)
	m.cap("airframe", "boom.tip", np.array([a + way * run[0, 0] + run[0, 1] * (np.cos(q) * u + np.sin(q) * w) for u, w in [F.around(way)] for q in np.linspace(0, 2 * np.pi, 17)[:-1]]), "steel", z)
	m.cap("airframe", "boom.end", np.array([a + way * run[-1, 0] + run[-1, 1] * (np.cos(q) * u + np.sin(q) * w) for u, w in [F.around(way)] for q in np.linspace(0, 2 * np.pi, 17)[:-1]]), "bare", a)
	v = FACTS["vane"]
	for side in (1, -1):
		s = Seat(skin, (v["at"][0], side * 19, v["at"][1]), (0, -side, 0))
		(fore, tall), (aft, _) = v["plate"]
		plate(m, "airframe", f"vane.plate.{side}", s, oval((aft - fore) / 2, tall, 20, ((fore + aft) / 2, 0)), 0.08, "bare")
		foot = s.at(0, 0, 0)
		m.tube("airframe", f"vane.{side}", [foot + s.n * d for d in (-0.1, 0.5, 0.55, v["long"] - 0.12, v["long"])], [0.55, 0.52, v["radius"], 0.11, 0.04], "steel", columns=12)
	p = FACTS["side_probe"]
	(fore, high), (aft, _) = p["foot"]
	s = Seat(skin, ((fore + aft) / 2, 18, high), (0, -1, 0.35))
	half = (aft - fore) / 2
	plate(m, "airframe", "probe.plate", s, oval(half + 0.7, 1.0, 14), 0.1, "steel")
	elbow, tip = at(p["elbow"]), at(p["tip"])
	r = p["radius"]
	m.tube("airframe", "probe.tube", [tip, tip + (0.05, 0, 0), tip + (0.9, 0, 0), elbow, elbow + (0.5, 0, 0)], [r * 0.55, r * 0.8, r, r, r * 0.6], "steel", columns=14)
	F.web(m, "airframe", "probe.strut", [s.at(-half, 0, -0.1), s.at(half, 0, -0.1), elbow + (0.1, -0.1, 0.1), elbow - (2.4, 0.1, -0.1)], np.cross(s.x, s.n) * 1.0, 0.42, "steel")
	for side in (1, -1):
		b = FACTS["blister"]
		(x0, w0), (x1, w1) = b["nose"], b["tail"]
		mid = ((x0 + x1) / 2, side * 19.5, (w0 + w1) / 2)
		s = Seat(skin, mid, (0, -side, 0))
		one, two = s.seen(np.array([(x0, side * 19, w0), (x1, side * 20, w1)]))
		line = drop(0, 1, 1, b["fattest"])
		way = two - one
		square = np.array([-way[1], way[0]]) / np.linalg.norm(way)
		swell(m, "airframe", f"blister.{side}", s, one + line[:, :1] * way + line[:, 1:] * b["half"] * square, one + way * b["fattest"] * 1.05, b["high"], "paint", rows=8, shape=1.7)
	c = FACTS["slicer"]
	x0, x1 = c["plate"]
	mid = (x0 + x1) / 2
	for k, y in enumerate((-c["buttlines"][1], -c["buttlines"][0], *c["buttlines"])):
		s = Seat(skin, (mid, y, 113), (0, -0.12 * np.sign(y) * (abs(y) > 5), -1))
		h, w, (long, e), bead = (x1 - x0) / 2, c["wide"] / 2, c["taper"], c["bead"]
		eight = lambda h, w: [(-h, -w + e), (-h + long, -w), (h - long, -w), (h, -w + e), (h, w - e), (h - long, w), (-h + long, w), (-h, w - e)]
		plate(m, "airframe", "slicer.bead", s, eight(h, w), bead["high"], "paint", bevel=bead["wide"], inner=(0.8, 0.5), copy=k)     # the sealant round its base plate
		plate(m, "airframe", "slicer.plate", s, eight(h - bead["wide"], w - bead["wide"]), bead["high"] + 0.1, "paint", copy=k)
		f0, f1, t0, t1 = (v - mid for v in (*c["foot"], *c["top"]))
		up = np.array([0, 0.06 * np.sign(y) * (abs(y) > 5), 1.0])
		rise = lambda x: s.at(x, 0, 0) + up * c["high"]
		fin(m, "airframe", "slicer", (s.at(f0, 0), s.at(f1, 0)), (rise(t0), rise(t1)), (0, 1, 0), c["thick"], "paint", copy=k)
	c = FACTS["chin"]
	x0, x1 = c["stations"]
	for k, side in enumerate((1, -1)):
		y = side * c["buttline"]
		m.box("airframe", "chin.blade", ((x0 + x1) / 2, y, (c["foot"] + 82.4) / 2), ((x1 - x0) / 2, c["thick"] / 2, (82.4 - c["foot"]) / 2), "paint", axes=None, bevel=0.1, copy=k)
	c = FACTS["strips"]
	for k, ((x0, w0), (x1, w1)) in enumerate(c["lines"]):
		for side in (1,) if not w0 else (1, -1):
			rows = _strip(((x0, abs(w0)), (x1, abs(w1))), side if w0 else None, c)
			m.loft("airframe", f"strip.{k}.{side}", rows, "bare", inside=(40, 0, 90), smooth=False)


def _strip(ends, side, c):
	"""A strip along the radome from one [FS, WL] to another, at a place round it that turns evenly between them; along its top with no side."""
	radome = airframe.Skin("nose")
	axis = lambda x: np.interp(x, (-7, 64), (86, 96.4))
	(x0, w0), (x1, w1) = ends
	def round_(x, w):
		h = radome.half(np.array([x]))[0]     # BL, WL from the keel round to the top
		k = int(np.argmax(h[:, 1] > w))
		return np.arctan2(np.interp(w, h[k - 1 : k + 1, 1], h[k - 1 : k + 1, 0]), w - axis(x))
	turn = (0, 0) if side is None else (round_(x0, w0), round_(x1, w1))
	rows = []
	for x in np.linspace(x0, x1, int((x1 - x0) / 2) + 1):
		h = radome.half(np.array([x]))[0]
		q = np.arctan2(h[:, 0], h[:, 1] - axis(x))[::-1]
		a = np.interp(x, (x0, x1), turn)
		o = np.array([np.interp(a, q, h[::-1, 0]), np.interp(a, q, h[::-1, 1])])
		n = np.array([np.sin(a), np.cos(a)])
		t = np.array([n[1], -n[0]])
		rows.append([(x, (side or 1) * p[0], p[1]) for p in (o + t * u * c["wide"] / 2 + n * z for u, z in ((-1, -0.05), (-1, c["high"]), (1, c["high"]), (1, -0.05)))])
	return np.array(rows)


def back(m, skin, plus):
	"""Along the spine and on the fin: the disc, the lamp, the rod, the receptacle, the blade, the fin's rod, light and scoops."""
	c = FACTS["spine"]
	(x0, x1), w, h = c["disc"]
	s = Seat(skin, ((x0 + x1) / 2, 0, 128), (0, 0, -1))
	plate(m, "airframe", "spine.disc", s, oval((x1 - x0) / 2, w, 32), h, "radome", bevel=0.35)
	(x0, x1), w, h = c["lamp"]
	s = Seat(skin, ((x0 + x1) / 2, 0, 129), (0, 0, -1))
	plate(m, "airframe", "spine.lamp.plate", s, oval((x1 - x0) / 2 + 0.8, w, 24), 0.12, "paint")
	swell(m, "airframe", "spine.lamp", s, drop(-(x1 - x0) / 2, (x1 - x0) / 2, 1.05, 0.35, 10), (-0.4, 0), h, "paint", rows=6)
	(x0, x1), w, foot, tip, h = c["rod"]
	mid = (x0 + x1) / 2
	s = Seat(skin, (mid, 0, 128), (0, 0, -1))
	plate(m, "airframe", "spine.rod.plate", s, [((x0 - mid), -w), (x1 - mid, -w), (x1 - mid, w), (x0 - mid, w)], 0.3, "steel")
	m.tube("airframe", "spine.rod", [s.at(foot - mid, 0, 0.1), s.at(tip - mid, 0, h)], [0.3, 0.2], "steel", columns=10)
	c = FACTS["fin_blade"]
	ridge = Seat(skin, (sum(c["foot"]) / 2, 0, 129), (0, 0, -1))
	mid = sum(c["foot"]) / 2
	fin(m, "airframe", "spine.blade", [ridge.at(x - mid, 0) for x in c["foot"]], [(x, 0, c["top"]) for x in c["tip"]], (0, 1, 0), c["thick"], "paint", sunk=0.7)
	c = FACTS["fin_rod"]
	a, b, w, r = c["from"], c["to"], c["waterline"], c["radius"]
	m.tube("airframe", "fin.rod", [(a + (b - a) * k, 0, w) for k in (0, 0.02, 0.12, 0.3, 0.85, 1)], r * np.array([0.15, 0.45, 0.85, 1.3, 1.3, 0.1]), "steel", columns=12)
	c = FACTS["fin_light"]
	x0, x1 = c["stations"]
	mid, top = (x0 + x1) / 2, 228.0
	rings = [[(mid + (x1 - x0) / 2 * k * np.cos(q), c["half"] * k * np.sin(q), z) for q in np.linspace(0, 2 * np.pi, 20, endpoint=False)] for k, z in ((1, top - 0.4), (1, top + 0.15), (0.72, top + 0.35), (0.6, top + 0.35))]
	m.loft("airframe", "fin.light.base", np.array(rings), "paint", closed=True, inside=(mid, 0, top - 5))
	k = np.cos(np.linspace(0, np.pi / 2, 6))[:-1]
	rings = [[(mid - 0.2 + 2.0 * j * np.cos(q), c["half"] * 0.6 * j * np.sin(q), top + 0.3 + (c["top"] - top - 0.3) * np.sqrt(1 - j * j)) for q in np.linspace(0, 2 * np.pi, 20, endpoint=False)] for j in k]
	m.loft("airframe", "fin.light.lens", np.array(rings), "flash", closed=True, inside=(mid, 0, top - 5))
	m.cap("airframe", "fin.light.lens.top", rings[-1], "flash", (mid, 0, top - 5), middle=(mid - 0.2, 0, c["top"]), smooth=True)
	(a, w0), (b, w1) = c["wire"]
	m.tube("airframe", "fin.wire", [(a, 0, w0 - 0.3), (b, 0, w1)], [0.1, 0.05], "steel", columns=6)
	for side in (1, -1):
		c = FACTS["fin_scoop"]
		low, high = c["waterlines"]
		a, z = c["fore"], c["aft"]
		s = Seat(skin, ((a + z[1]) / 2, side * 7, (low + high) / 2), (0, -side, 0))
		p = s.seen(np.array([(a, side * 7, low), (a, side * 7, high), (z[1], side * 7, high), (z[0], side * 7, low)]))
		foot = np.array([s.at(*q, -0.1) for q in p])
		rise = np.array([s.at(*p[0], 0.05), s.at(*p[1], 0.05), s.at(*p[2], c["high"]), s.at(*p[3], c["high"])])     # level with the skin ahead, open aft
		for k, (i, j) in enumerate(((3, 0), (0, 1), (1, 2))):
			m.loft("airframe", f"fin.scoop.{side}.{k}", np.array([[foot[i], foot[j]], [rise[i], rise[j]]]), "paint", inside=s.at(*p.mean(0), 0.2), smooth=False)
		m.loft("airframe", f"fin.scoop.{side}.top", np.array([[rise[0], rise[1]], [rise[3], rise[2]]]), "paint", facing=s.n, smooth=False)
		m.loft("airframe", f"fin.scoop.{side}.mouth", np.array([[foot[3], foot[2]], [rise[3], rise[2]]]) - s.x * 0.35, "dark", facing=s.x, smooth=False)
		if plus:     # no Pakistani jet shows the bulge
			continue
		c = FACTS["fin_bulge"]
		a, z = c["nose"], c["tail"]
		s = Seat(skin, ((a + z) / 2, side * 7, c["waterline"]), (0, -side, 0))
		swell(m, "airframe", f"fin.bulge.{side}", s, oval((z - a) / 2, c["half"], 28), (0, 0), c["high"], "paint", rows=7, shape=1.6)
	receptacle(m, skin)
	vents(m, skin)


def c_deep(u, a, z):
	low, high = FACTS["vent_shoulder"]["deep"]
	return low + (high - low) * np.clip((np.asarray(u, float) - a) / (z - a), 0, 1) ** 1.3


def vents(m, skin):
	"""The openings in the tops of the strakes, dark within, bars and slats across them level with the skin."""
	for c in FACTS["vents"]["rows"]:
		corners = np.array(c["corners"], float)
		mid = corners.mean(0)
		s = Seat(skin, (*mid, 108), (0, 0, -1), reach=14, wide=2.5)
		q = np.array([s.spot(*p) for p in corners])
		hole(m, f"vent.{c['name']}", s, q, c["deep"], "dark", reach=14, rows=2)
		between = lambda i, j, k: q[i] + (q[j] - q[i]) * k
		for n, (one, two, half) in enumerate([((0, 3), (1, 2), 0.14)] * c["bars"] + [((0, 1), (3, 2), 0.10)] * c["slats"]):
			count, i = (c["bars"], n) if n < c["bars"] else (c["slats"], n - c["bars"])
			k = (i + 1) / (count + 1)
			a, b = between(*one, k), between(*two, k)
			way = F.unit(b - a)
			side = np.array([-way[1], way[0]]) * half
			line = np.linspace(0, 1, 6)[:, None]
			lay = lambda off, z: s.at(*(a + (b - a) * line + off).T, z)
			drop_ = 0.02 if n < c["bars"] else 0.12
			m.loft("airframe", f"vent.{c['name']}.bar", np.stack([lay(-side, -0.25 - drop_), lay(-side, -drop_), lay(side, -drop_), lay(side, -0.25 - drop_)], 1), "paint", inside=s.o - s.n * 3, smooth=False, copy=n)


def receptacle(m, skin):
	"""The boom's receptacle: a slipway door hinged ahead and let down to a ramp, the socket's mouth at its foot under a fixed plate."""
	c = FACTS["receptacle"]
	a, z = c["mouth"]
	wide, thin = c["half"]
	mid = (a + z) / 2
	s = Seat(skin, (mid, 0, 126), (0, 0, -1))
	x0, x1 = s.seen(np.array([(a, 0, 125.0), (z, 0, 125.0)]))[:, 0]
	deep = lambda x, y: 1.1 + (c["depth"] - 1.1) * np.clip((x - x0) / (x1 - x0), 0, 1)
	outline = [(x0, -wide), (x0, wide), (x1, thin), (x1, -thin)]
	piece = hole(m, "receptacle", s, outline, deep, "bay", reach=22)
	hinge = s.at(x0, 0, -0.35)
	m.joint("receptacle_door", hinge, None, "rotate", (0, 1, 0), "receptacle", rig.eased(np.radians(c["opens"])))
	m.add("receptacle_door", mesh.thick(piece, "receptacle.door", 0.3, "bay"))
	low, top = s.lift(x1, 0) - c["depth"] + 0.1, s.lift(x1, thin) - c["lip"]
	q = [s.flat(x1 - 0.06, y, z) for y, z in smoothed([(-thin + 0.5, low), (thin - 0.5, low), (thin - 0.4, top - 0.8), (thin - 1.4, top), (-thin + 1.4, top), (-thin + 0.4, top - 0.8)], 28)]
	m.cap("airframe", "receptacle.throat", q, "dark", s.flat(x1 + 9, 0, low))


def sides(m, skin):
	"""The gun's port, the outlet plate across from it, the scoop under the strake, the lights on the intake and under the belly."""
	under = Skin(m, ("fore", "body"))
	g = FACTS["gun"]
	x, w = g["at"]
	s = Seat(skin, (x, -29.5, w), (0, 0.75, -0.66), reach=26, wide=3.0)
	over = mound(m, "airframe", "gun.mound", s, g["mound"]["rows"], "paint")
	hole_ = smoothed(g["hole"], 44)
	low, high = hole_[:, 0].min(), hole_[:, 0].max()
	deep = lambda x_, y_: 0.3 + 3.4 * np.clip((x_ - low) / (high - low), 0, 1) ** 0.8
	hole(m, "gun.port", s, hole_, deep, "dark", reach=26, small=0.86, lean=(1.6, 0), rows=5, over=over)
	for k, (a, b) in enumerate(g["slots"]):
		p, q = g["slot_span"]
		hole(m, f"gun.slot.{k}", s, [(a, p + 0.3), (a + 0.3, p), (b - 0.3, p), (b, p + 0.3), (b, q - 0.3), (b - 0.3, q), (a + 0.3, q), (a, q - 0.3)], 1.4, "dark", reach=26, rows=2, over=over)
	c = FACTS["scoop_plate"]
	foot, free = (np.array([at(p) for p in c[k]]) for k in ("foot", "free"))
	s = Seat(skin, (foot.mean(0) + free.mean(0)) / 2, (0, -0.8, -0.6))
	base = np.array([s.at(*s.seen(p), -0.08) for p in (*foot, free[1] - s.x * 0.4, free[0] - s.x * 0.4)])
	top = np.array([s.at(*s.seen(foot[0]), 0.08), s.at(*s.seen(foot[1]), 0.08), free[1], free[0]])
	for k, (i, j) in enumerate(((0, 1), (1, 2), (3, 0))):
		m.loft("airframe", f"outlet.side.{k}", np.array([[base[i], base[j]], [top[i], top[j]]]), "paint", inside=(base.mean(0) + top.mean(0)) / 2, smooth=False)
		lean = 0.04 * ((base.mean(0) + top.mean(0)) / 2 - (base[i] + top[j]) / 2) / np.linalg.norm((base.mean(0) + top.mean(0)) / 2 - (base[i] + top[j]) / 2)
		m.loft("airframe", f"outlet.inside.{k}", np.array([[base[i], top[i]], [base[j], top[j]]]) + lean, "dark", inside=(base.mean(0) + top.mean(0)) / 2, inward=True, smooth=False)      # its inner face, seen aft of the mouth
	m.loft("airframe", "outlet.under", np.array([[top[0], top[3]], [top[1], top[2]]]) - s.n * 0.04, "dark", facing=-s.n, smooth=False)      # its corners taken the other way round, so that a sheet that is not flat folds along the same line
	m.loft("airframe", "outlet.plate", np.array([[top[0], top[1]], [top[3], top[2]]]), "paint", facing=s.n, smooth=False)
	m.loft("airframe", "outlet.mouth", np.array([[base[3], base[2]], [top[3], top[2]]]) - s.x * 0.5, "dark", facing=s.x, smooth=False)
	c = FACTS["port_scoop"]
	x, w = c["at"]
	s = Seat(under, (x + 2, -23.5, w), (0, 0.8, 0.6))
	q = s.seen(np.array([x, -23.5, w]))
	turn = np.linspace(0, np.pi, 13)
	rows = []
	for k in (0, 0.35, 0.7, 1.0):
		h, b, along = c["high"] * (1 - k) ** 0.7, c["half"] * (1 - 0.45 * k), q[0] + (c["tail"] - x) * k
		rows.append([s.at(along, q[1] + b * np.cos(t), max(h, 0.02) * np.sin(t) - 0.05) for t in turn])
	rows = np.array(rows)
	m.loft("airframe", "scoop.port", rows, "paint", inside=s.at(q[0] + 3, q[1], 0.1))
	inner = np.array([[p + (r[0] + r[-1] - 2 * p) / 2 * k for p in r] for r, k in ((rows[0], 0.12), (rows[1], 0.2))])     # inside the shell as it draws in
	m.loft("airframe", "scoop.port.lip", np.array([rows[0], inner[0]]), "paint", facing=-s.x, smooth=False)
	m.loft("airframe", "scoop.port.throat", inner, "dark", inside=inner.mean((0, 1)), inward=True)
	m.cap("airframe", "scoop.port.end", inner[1], "dark", inner[1].mean(0) + s.x * 9)
	for side, lens in ((1, "starboard"), (-1, "port")):
		c = FACTS["intake_light"]
		a, z = c["stations"]
		mid = (a + z) / 2
		s = Seat(skin, (mid, side * 28, c["waterline"]), (0, -side, 0))
		held = Model_()
		swell(held, "x", f"light.intake.{side}", s, drop(-(z - a) / 2, (z - a) / 2, c["half"], 0.36), (-1.6, 0), c["high"], "paint", rows=9, shape=1.8)
		p, q = (v - mid for v in c["lens"])
		part = held.parts["x"]
		one, rest = mesh.clip(part, lambda v: np.maximum.reduce([p - (v - s.o) @ s.x, (v - s.o) @ s.x - q]))
		one.finishes = [lens] * len(one.faces)
		m.add("airframe", mesh.joining(rest, one))
	c = FACTS["belly_light"]
	s = Seat(skin, (c["at"][0], c["at"][1], 60), (0, 0, 1))
	swell(m, "airframe", "light.belly", s, oval(c["half"], c["half"], 16), (0, 0), c["high"], "formation", rows=6)


def small(m, skin):
	"""The wedge and the vents under the belly, the lights on the shelves, the swellings on the wing's roots."""
	c = FACTS["outlet_belly"]
	x0, y0 = c["point"]
	s = Seat(skin, (c["mouth"] - 3, (c["outer"] + c["inner"]) / 2, 62), (0, 0.45, 0.9), reach=22, wide=5)
	corner = lambda x, y: s.spot(x, y, (0, 0, 1.0))
	point, outer, inner = corner(x0, y0), corner(c["mouth"], c["outer"]), corner(c["mouth"], c["inner"])
	rows, foot = [], []
	for k in np.linspace(0.02, 1, 7):
		line = [point + (q - point) * k for q in (outer, inner)]
		across = np.array([line[0] + (line[1] - line[0]) * t for t in np.linspace(0, 1, 9)])
		skinned = s.at(across[:, 0], across[:, 1], -0.1)
		top = s.at(across[:, 0], across[:, 1], c["high"] * k)
		rows.append(np.vstack([skinned[:1], top[:1], top[1:-1], top[-1:] * 0.5 + top[-2:-1] * 0.5 - s.n * 0.1 * k, skinned[-1:]]))
	rows = np.array(rows)
	m.loft("airframe", "outlet.belly", rows, "paint", inside=rows.mean((0, 1)) - s.n, smooth=False)
	back = [s.at(*corner(c["open"], y), 0.03) for y in np.linspace(c["inner"] - 1.5, c["outer"] + 0.3, 7)]
	m.cap("airframe", "outlet.belly.mouth", np.vstack([rows[-1][1:-1] * 0.99 + rows[-1][1:-1].mean(0) * 0.01, back]), "dark", rows[-1].mean(0) - s.n * 9)
	for word, lip, sunk, end, other in (("outer", rows[-1][1], rows[-1][0], back[-1], back[0]), ("inner", rows[-1][-2], rows[-1][-1], back[0], back[-1])):     # its sides, from the lip back to the skin
		m.cap("airframe", f"outlet.belly.side.{word}", np.array([lip, sunk, end - s.n * 0.2, end]), "dark", other)
	for v in FACTS["belly_vents"]["list"]:
		q = np.array(v["outline"], float)
		mid = q.mean(0)
		s = Seat(skin, (*mid, 62), (0, 0, 1), reach=14)
		hole(m, f"vent.belly.{v['name']}", s, [s.spot(x, y, (0, 0, 1.0)) for x, y in q], v["deep"], "dark", reach=14, rows=2)
	for k, (x, y, r) in enumerate(FACTS["belly_vents"]["drains"]):
		s = Seat(skin, (x, y, 62), (0, 0, 1), reach=14)
		m.tube("airframe", "drain.belly", [s.at(0, 0, -0.1), s.at(0, 0, 0.3), s.at(0.25, 0, 0.6)], [r, r * 0.9, r * 0.6], "steel", columns=10, copy=k)
	c = FACTS["vent_shoulder"]
	q = np.array(c["outline"], float)[:, [0, 2, 1]]
	for side, word in ((1, "right"), (-1, "left")):
		s = Seat(skin, q.mean(0) * [1, side, 1] + [0, side * 3, 0], (0, -side, 0), reach=14, above=2.5)
		x = s.seen(q * [1, side, 1])
		a, z = x[:, 0].min(), x[:, 0].max()
		hole(m, f"vent.shoulder.{word}", s, x, lambda u, v, a=a, z=z: c_deep(u, a, z), "gap", reach=14, rows=3)
	c = FACTS["strake_under"]
	s = Seat(skin, (*c["mast"]["at"], 105.5), (0, 0, 1), reach=14)
	r, long = c["mast"]["radius"], c["mast"]["long"]
	m.tube("airframe", "mast.strake", [s.at(0, 0, -0.2), s.at(0, 0, long * 0.8)], [r, r * 0.85], "paint", columns=10)
	m.tube("airframe", "mast.strake.foot", [s.at(0, 0, long * 0.8), s.at(0, 0, long)], [r * 1.25, r * 1.1], "black", columns=10)
	for k, v in enumerate(c["slots"]):
		q = np.array(v["outline"], float) * [1, v["side"]]
		s = Seat(skin, (*q.mean(0), 90), (0, 0, 1), reach=14)
		plate(m, "airframe", f"slot.strake.{k}", s, [s.spot(x, y, (0, 0, 1.0)) for x, y in q], 0.05, "dark", bevel=0.02)
	c = FACTS["shelf_light"]
	w = FACTS["wing_swelling"]
	for side in (1, -1):
		s = Seat(skin, (c["at"][0], side * c["at"][1], 109), (0, 0, -1), reach=14)
		out = s.y * np.array([0, side, 0]) @ np.array([0, 1.0, 0])
		out = 1.0 if out > 0 else -1.0     # which way along the seat is outboard
		swell(m, "airframe", f"light.shelf.fairing.{side}", s, oval(*c["half"], 24), (0, 0), c["high"], "paint", rows=5)
		y, r = c["lens"]
		plate(m, "airframe", f"light.shelf.{side}", s, oval(r, r, 16, (0, out * y)), c["high"] + 0.12, "formation")
		s = Seat(skin, (w["at"][0], side * w["at"][1], 108), (0, 0, -1), reach=14)
		swell(m, "airframe", f"swelling.wing.{side}", s, oval(*w["half"], 28), (0, 0), w["high"], "paint", rows=8, shape=1.6)


class Model_:
	"""A few parts gathered apart from the model, to be cut before they join it."""
	def __init__(self):
		self.parts = {}

	def part(self, node):
		return self.parts.setdefault(node, mesh.Part())

	def loft(self, node, name, rings, finish, **how):
		mesh.loft(self.part(node), name, rings, finish, **how)

	def cap(self, node, name, ring, finish, inside, **how):
		mesh.cap(self.part(node), name, ring, finish, inside, **how)


def dischargers(m):
	"""The static wicks behind the fin and the wings, each on the part it trails from."""

	c = FACTS["dischargers"]
	def wick(node, name, root, way, long, copy=0):
		way = F.unit(way)
		m.tube(node, name, [root - way * 0.5, root + way * 0.6, root + way * 0.7, root + way * long], [0.16, 0.16, c["radius"], c["radius"] * 0.6], "black", columns=6, copy=copy)
	p = surfaces.Plate("fin")
	for w in c["fin"]:
		wick("rudder", "wick.fin", np.array([surfaces.line(p.trailing, w), 0, w]), (1, 0, 0), c["long"])
	p = surfaces.Wing()
	for k, b in enumerate(c["wing"]):
		for side, word in ((1, "right"), (-1, "left")):
			q = np.asarray(p.point(1.0, b, 1), float).reshape(-1, 3)[0]
			wick(f"wing_outer_{word}", "wick.wing", np.array([q[0], side * abs(q[2]), q[1]]), (1, 0, 0), c["wing_long"], k)


def fit(m, opened, outlined, plus=False):
	hook(m, opened, outlined)
	blade(m)
	skin = Skin(m, SKINS)
	nose(m, skin)
	back(m, skin, plus)
	sides(m, skin)
	small(m, skin)
	dischargers(m)
