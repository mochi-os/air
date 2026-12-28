# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the cockpit is made of (cockpit.py): flat faces, and the keys, rockers, knobs, wheels, lamps, windows and lettering that stand
# on them, each control a joint with the way a hand works it. Drawn from tools/f35's kit and solids, whose names it keeps. Triangles
# (n, 3, 3) facing out in the working frame [FS, WL, BL], inches, which is left-handed as theirs is. numpy only.
import numpy as np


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


def area(t):
	return float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2)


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


def turning(axis, angle):
	k, c, s = unit(axis), np.cos(angle), np.sin(angle)
	x = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
	return np.eye(3) + s * x + (1 - c) * x @ x


class Face:
	# A flat face to put things on: its middle, the way across it to the pilot's right and the way up it. A place on it is (across, up)
	# from its middle, `out` toward the pilot. The measuring frame is left-handed, so up x across comes out of the face
	def __init__(self, middle, across, up):
		self.middle, self.across = np.asarray(middle, float), unit(across)
		self.up = unit(np.asarray(up, float) - self.across * (np.asarray(up, float) @ self.across))
		self.normal = np.cross(self.up, self.across)

	def at(self, u, v, out=0.0):
		u, v, out = np.broadcast_arrays(np.asarray(u, float), np.asarray(v, float), np.asarray(out, float))
		return self.middle + u[..., None] * self.across + v[..., None] * self.up + out[..., None] * self.normal

	def ring(self, outline, out=0.0):
		q = np.asarray(outline, float)
		return self.at(q[:, 0], q[:, 1], out)

	def moved(self, u=0.0, v=0.0, out=0.0, turn=0.0):
		# The same face about another place on it, turned `turn` degrees clockwise as the pilot sees it
		a = np.radians(turn)
		return Face(self.at(u, v, out), self.across * np.cos(a) - self.up * np.sin(a), self.up * np.cos(a) + self.across * np.sin(a))

	def tilted(self, back=0.0, right=0.0):
		# The same face leaning its top back, away from the pilot, and turned to the right, degrees
		a, b = np.radians(back), np.radians(right)
		f = Face(self.middle, self.across, self.up * np.cos(a) - self.normal * np.sin(a))
		return Face(self.middle, f.across * np.cos(b) - f.normal * np.sin(b), f.up)


def rectangle(width, height, radius=0.0, steps=3):
	# A rectangle about its middle, its corners rounded, anticlockwise from its lower right
	if not radius:
		return np.array([(width / 2, -height / 2), (width / 2, height / 2), (-width / 2, height / 2), (-width / 2, -height / 2)], float)
	out = []
	for k, (x, y) in enumerate(((1, -1), (1, 1), (-1, 1), (-1, -1))):
		for a in np.radians(np.linspace(-90, 0, steps + 1) + 90 * k):
			out.append((x * (width / 2 - radius) + radius * np.cos(a), y * (height / 2 - radius) + radius * np.sin(a)))
	return np.array(out)


def circle(radius, columns=20):
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	return np.stack([np.cos(a), np.sin(a)], 1) * radius


def inset(outline, by):
	# An outline drawn in by a distance (out where it is negative)
	q = np.asarray(outline, float)
	area = np.sum(q[:, 0] * np.roll(q[:, 1], -1) - q[:, 1] * np.roll(q[:, 0], -1))
	edge = np.roll(q, -1, 0) - q
	inward = np.stack([-edge[:, 1], edge[:, 0]], 1) * np.sign(area) / np.maximum(np.linalg.norm(edge, axis=1), 1e-9)[:, None]
	before = np.roll(inward, 1, 0)
	return q + by * (inward + before) / np.maximum(1 + (inward * before).sum(1), 0.3)[:, None]


def rounded(corners, radius, steps=3):
	# A shape's corners rounded
	q = np.asarray(corners, float)
	out = []
	for i in range(len(q)):
		a, b, c = q[i - 1], q[i], q[(i + 1) % len(q)]
		u, v = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b)
		half = np.arccos(np.clip(u @ v, -1, 1)) / 2
		if radius <= 0 or half > np.pi / 2 - 0.02:
			out.append(b)
			continue
		reach = min(radius / np.tan(half), np.linalg.norm(a - b) * 0.49, np.linalg.norm(c - b) * 0.49)
		for t in np.linspace(0, 1, steps + 1):
			out.append(b + u * reach * (1 - t) ** 2 + v * reach * t**2)
	return np.array(out)


def number(text):
	# A steady number from a name
	out = 7
	for c in str(text):
		out = (out * 131 + ord(c)) % 1000003
	return out


def beyond(p, outline):
	"""How far points lie outside a convex outline, negative within it."""
	q = np.asarray(outline, float)
	way = np.roll(q, -1, 0) - q
	long = np.linalg.norm(way, axis=1)
	q, way = q[long > 1e-9], way[long > 1e-9] / long[long > 1e-9][:, None]
	n = np.stack([way[:, 1], -way[:, 0]], 1)
	n *= np.sign((n * (q - q.mean(0))).sum(1))[:, None]
	return ((np.asarray(p, float)[:, None] - q[None]) * n[None]).sum(-1).max(1)


def outside(t, edges):
	"""What is left of triangles outside a convex outline: t (n, 3, 3) with the outline's plane coordinates in edges, rows of a normal in
	space and its limit, a point being inside where every normal . p is under its limit."""
	left, out = t, []
	for n, limit in edges:   # what lies beyond this edge is kept; what lies within it goes on to the next
		if not len(left):
			break
		d = left @ n - limit
		beyond, within = (d >= -1e-9).all(1), (d <= 1e-9).all(1)
		out.append(left[beyond & ~within])
		go = [left[within]]
		for one, e in zip(left[~beyond & ~within], d[~beyond & ~within]):
			parts = {1: [], -1: []}
			for i in range(3):
				a, b, p, q = one[i], one[(i + 1) % 3], e[i], e[(i + 1) % 3]
				if p >= -1e-9: parts[1].append(a)
				if p <= 1e-9: parts[-1].append(a)
				if p * q < 0 and abs(p) > 1e-9 and abs(q) > 1e-9:
					c = a + (b - a) * p / (p - q)
					parts[1].append(c)
					parts[-1].append(c)
			for side, keep in ((1, out), (-1, go)):
				v = parts[side]
				if len(v) >= 3:
					keep.append(np.array([[v[0], v[i], v[i + 1]] for i in range(1, len(v) - 1)]))
		left = np.concatenate(go) if go else left[:0]
	return real(np.concatenate(out)) if out else t[:0]


class Pit:
	# The cockpit: nodes {joint: [(triangles, finish), ...]}, what rides none under `fixed`; joints {name: its place, axis, drive, keys
	# (radians or inches), parent and how a hand works it}; grips {joint: (middle, radius, the joint it rides instead, or None)}; legends the game letters; screens {name: four
	# corners, top left round}; lamps. `region` names the part being built, kept for each of a node's pieces in `regions`
	def __init__(self):
		self.region, self.regions = None, {}
		self.nodes, self.joints, self.grips, self.legends, self.screens, self.lamps = {}, {}, {}, [], {}, {}
		self.openings = []   # frames with a depth, for `pierce`

	def put(self, node, t, finish):
		if len(t):
			self.nodes.setdefault(node, []).append((np.asarray(t, float), finish))
			self.regions.setdefault(node, []).append(self.region)

	def joint(self, name, place, motion, axis, keys, parent=None, grip=None, drive=None, **how):
		if name in self.joints:
			raise ValueError(f"two joints named {name}")
		self.joints[name] = {"place": np.asarray(place, float), "motion": motion, "axis": unit(axis), "keys": keys, "parent": parent, "drive": drive or f"cockpit.{name}", "how": how}
		if grip:
			self.grips[name] = np.asarray(grip[0], float), float(grip[1]), None

	def flat(self, node, face, outline, out, finish):
		p = face.ring(outline, out)
		t = p[eared(outline)]
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) @ face.normal
		self.put(node, np.where((n < 0)[:, None, None], t[:, ::-1], t), finish)

	def solid(self, node, face, outline, low, high, finish, bevel=0.0, top=None):
		# An outline raised from the face from `low` to `high`, its upper edge bevelled; its foot is left open, unseen
		q = np.asarray(outline, float)
		rows = [face.ring(q, low), face.ring(q, high - bevel)]
		if bevel:
			q = inset(q, bevel)
			rows.append(face.ring(q, high))
		self.band(node, rows, finish, face.at(*np.mean(outline, 0), (low + high) / 2))
		self.flat(node, face, q, high, top or finish)

	def band(self, node, rows, finish, inside, inward=False):
		# Closed rings one after another, their faces turned away from a place within (or toward it)
		r = np.asarray(rows, float)
		n = np.roll(r, -1, 1)
		t = real(quads(r[:-1], r[1:], n[1:], n[:-1]))
		away = (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) * (t.mean(1) - inside)).sum() > 0
		self.put(node, t if away != inward else t[:, ::-1], finish)

	def frame(self, node, face, outer, inner, low, high, finish, deep=None, bevel=0.0, lining=None, floor=True):
		# A plate with an opening: outlines of as many points, its top at `high`, down to `low` outside and to `deep` inside
		a, b = np.asarray(outer, float), np.asarray(inner, float)
		if len(a) != len(b):
			raise ValueError(f"a frame's outlines have {len(a)} and {len(b)} points")
		if deep is not None and high - deep > 0.06:
			own = len(self.nodes.get(node, []))
			self.openings.append((node, face, a, b, deep, high, range(own, own + 3), floor, self.region))
		middle = face.at(*a.mean(0), (low + high) / 2)
		self.band(node, [face.ring(a, low), face.ring(a, high - bevel)] + ([face.ring(inset(a, bevel), high)] if bevel else []), finish, middle)
		p, q = face.ring(inset(a, bevel) if bevel else a, high), face.ring(b, high)
		t = real(quads(p, np.roll(p, -1, 0), np.roll(q, -1, 0), q))
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) @ face.normal
		self.put(node, np.where((n < 0)[:, None, None], t[:, ::-1], t), finish)
		self.band(node, [face.ring(b, high), face.ring(b, low if deep is None else deep)], lining or finish, face.at(*b.mean(0), high), True)

	def pierce(self):
		"""Cuts away whatever plate or skin runs across a frame's opening, over its floor: the frame alone only draws its rim. What stands
		in an opening does not reach past its rim, and stays. The openings cut, with what was in the way."""
		cut = []
		for node, face, outer, inner, deep, high, own, floor, region in self.openings:
			low, top = inner.min(0), inner.max(0)
			edge = np.minimum((outer.max(0) - top), (low - outer.min(0))) * 0.4   # under the rim
			low, top = low - np.maximum(edge, 0.004), top + np.maximum(edge, 0.004)
			was, floored = len(cut), False
			corners = np.array([(low[0], low[1]), (top[0], low[1]), (top[0], top[1]), (low[0], top[1])])
			if beyond(corners, outer).max() > 0:   # a round opening: along its own outline
				corners = inner + (inner - inner.mean(0)) * edge.min() / np.linalg.norm(inner - inner.mean(0), axis=1)[:, None]
			sides = np.roll(corners, -1, 0) - corners
			n = np.stack([sides[:, 1], -sides[:, 0]], 1) / np.maximum(np.linalg.norm(sides, axis=1), 1e-9)[:, None]
			n *= np.sign((n * (corners - corners.mean(0))).sum(1))[:, None]
			edges = [(k[0] * face.across + k[1] * face.up, k @ c + (k[0] * face.across + k[1] * face.up) @ face.middle) for k, c in zip(n, corners)]
			for i, (t, finish) in enumerate(self.nodes[node]):
				if i in own:
					continue
				p = t - face.middle
				u, v, h = p @ face.across, p @ face.up, p @ face.normal
				near = (u.max(1) > low[0]) & (u.min(1) < top[0]) & (v.max(1) > low[1]) & (v.min(1) < top[1]) & (h.min(1) > deep * 0.6) & (h.max(1) < max(high, 0) + 0.05 + 0.05 * min(top - low))   # a skin the frame lies on may bow
				n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
				n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
				past = (beyond(np.stack([u, v], -1).reshape(-1, 2), corners).reshape(-1, 3) > 0.02).any(1)
				level = abs(n @ face.normal) > 0.97
				floored |= bool((level & (h.max(1) < deep * 0.6) & (h.min(1) > deep - 0.05) & (u.min(1) < inner[:, 0].mean()) & (u.max(1) > inner[:, 0].mean())).any())
				over = near & level
				if not (over & past).any():   # a piece that stops within the opening stands in it; one that goes on past it runs across
					continue
				if over.any():
					left = outside(t[over], edges)
					if area(t[over]) - area(left) > 1e-4:
						cut.append((node, face, finish, area(t[over]) - area(left), float(h[over].mean())))
						self.nodes[node][i] = np.concatenate([t[~over], left]), finish
			if floor and len(cut) > was and not floored:   # nothing else closed it
				self.region = region
				self.flat(node, face, inner, deep + 0.002, "dark")
		return cut

	def turned(self, node, face, u, v, profile, finish, columns=16):
		# A round thing standing on the face: profile [(radius, out), ...] from its foot
		self.put(node, round_(face.at(u, v), face.normal, [(o, r) for r, o in profile], columns), finish)

	def screw(self, node, face, u, v, radius=0.125, finish="screw", proud=0.035):
		# A fastener's head and its slots, turned as its place has it
		self.turned(node, face, u, v, [(radius, -0.02), (radius, proud * 0.5), (radius * 0.75, proud)], finish, 10)
		a = np.radians(number(f"{u:.2f} {v:.2f}") % 180)
		for k in (0, 1):
			d = np.array([np.cos(a + k * np.pi / 2), np.sin(a + k * np.pi / 2)])
			n = np.array([-d[1], d[0]])
			self.flat(node, face, np.array([d * radius * 0.6 + n * 0.014, -d * radius * 0.6 + n * 0.014, -d * radius * 0.6 - n * 0.014, d * radius * 0.6 - n * 0.014]) + [u, v], proud + 0.003 + 0.002 * k, "dark")

	def text(self, words, face, u, v, height=0.1, node=None, turn=0.0, group="panel", lamp=None, colour=None, out=0.006, gap=1.5):
		rows = words.split("\n")
		f = face.moved(u, v, out, turn)
		for k, row in enumerate(rows):
			if row:
				self.legends.append({"text": row, "at": f.at(0, ((len(rows) - 1) / 2 - k) * height * gap), "right": f.across, "up": f.up, "height": height, "group": group, "joint": node} | ({"lamp": lamp, "colour": colour} if lamp else {}))

	def mark(self, lines, face, height=0.1, node=None, out=0.006):
		# White lines on a panel: polylines of places on the face, drawn as wide as lettering of `height`
		self.legends.append({"text": "", "at": face.at(0, 0, out), "right": face.across, "up": face.up, "height": height, "group": "panel", "joint": node, "strokes": [np.asarray(line, float) / height for line in lines]})

	def solid_through(self, node, face, outline, a, b, finish, bevel=0.0):
		# An outline carried through from one side of its face to the other, closed both ends, its edges bevelled
		q = np.asarray(outline, float)
		small = inset(q, bevel) if bevel else q
		way = np.sign(b - a) * bevel
		rows = [face.ring(small, a), face.ring(q, a + way), face.ring(q, b - way), face.ring(small, b)] if bevel else [face.ring(q, a), face.ring(q, b)]
		r = np.asarray(rows)
		n = np.roll(r, -1, 1)
		i = eared(small)
		self.put(node, closed(real(np.concatenate([quads(r[:-1], r[1:], n[1:], n[:-1]), *self._ends(r, i)]))), finish)

	def lamp(self, name, face, u, v, wide, tall, colour, node=None, proud=0.03, round=False):
		f = face.moved(u, v)
		self.solid(node or "fixed", f, circle(wide / 2, 14) if round else rectangle(wide, tall, min(wide, tall) * 0.12), -0.02, proud, "lens", 0.012)
		self.lamps[name] = {"at": f.at(0, 0, proud), "normal": f.normal, "right": f.across, "up": f.up, "size": [wide * 0.92, tall * 0.92], "colour": colour, "joint": node}

	def window(self, name, face, u, v, wide, tall, deep=0.06, rim=0.08, finish="black", radius=0.04, lift=0.0, screen=True):
		# A screen behind a rim that stands `deep` over it
		f = face.moved(u, v, lift + deep + 0.012)
		self.frame("fixed", f, rectangle(wide + 2 * rim, tall + 2 * rim, radius + rim), rectangle(wide, tall, radius), -deep - 0.03, 0.012, finish, -deep - 0.004, 0.01)
		self.flat("fixed", f, rectangle(wide + 0.01, tall + 0.01, radius), -deep, "screen")
		if screen:
			self.screens[name] = [f.at(x * wide / 2, y * tall / 2, -deep) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]

	@staticmethod
	def _ends(r, i):
		# A tube's ends over an outline cut into triangles, wound to follow its sides
		first, last = r[0][i], r[-1][i]
		side = np.cross(r[1, 0] - r[0, 0], r[1, 1] - r[0, 0])
		inside = r[0].mean(0) - r[0, 0]
		along = r[-1].mean(0) - r[0].mean(0)
		up = np.cross(first[:, 1] - first[:, 0], first[:, 2] - first[:, 0]).sum(0) @ along > 0
		area = 0.0
		for k in range(len(r) - 1):
			a, b, c, d = r[k], r[k + 1], np.roll(r[k + 1], -1, 0), np.roll(r[k], -1, 0)
			t = quads(a, b, c, d)
			area += (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) * (t.mean(1) - (r[0].mean(0) + r[-1].mean(0)) / 2)).sum()
		out = area > 0        # the sides already face out
		return [first[:, ::-1] if up == out else first, last if up == out else last[:, ::-1]] if side @ inside != 0 else [first, last]
