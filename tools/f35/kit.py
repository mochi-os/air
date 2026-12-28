# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the cockpit is made of (interior.py): flat faces, and the toggles, guards, knobs, rockers, keys, wheels, lamps, windows and
# lettering that stand on them, each control a joint with the way a hand works it. Drawn from tools/typhoon's kit. Triangles (n, 3, 3)
# facing out in the measuring frame, inches. numpy only.
import numpy as np

from solids import closed, eared, quads, real, round_, unit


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


def clipped(polygon, point, normal):
	# What of a convex polygon lies on the side of a line its normal points away from
	q, out = list(np.asarray(polygon, float)), []
	for i, a in enumerate(q):
		b = q[(i + 1) % len(q)]
		da, db = (a - point) @ normal, (b - point) @ normal
		if da <= 0:
			out.append(a)
		if (da < 0) != (db < 0) and da != db:
			out.append(a + (b - a) * da / (da - db))
	return np.array(out)


def number(text):
	# A steady number from a name
	out = 7
	for c in str(text):
		out = (out * 131 + ord(c)) % 1000003
	return out


class Pit:
	# The cockpit: nodes {joint: [(triangles, finish), ...]}, what rides none under `fixed`; joints {name: its place, axis, drive, keys
	# (radians or inches), parent and how a hand works it}; grips {joint: (middle, radius)}; legends the game letters; screens {name: four
	# corners, top left round}; lamps. `region` names the part of the cockpit being built, kept for each of a node's pieces in `regions`
	def __init__(self):
		self.region, self.regions = None, {}
		self.nodes, self.joints, self.grips, self.legends, self.screens, self.lamps = {}, {}, {}, [], {}, {}

	def put(self, node, t, finish):
		if len(t):
			self.nodes.setdefault(node, []).append((np.asarray(t, float), finish))
			self.regions.setdefault(node, []).append(self.region)

	def joint(self, name, place, motion, axis, keys, parent=None, grip=None, drive=None, **how):
		if name in self.joints:
			raise ValueError(f"two joints named {name}")
		self.joints[name] = {"place": np.asarray(place, float), "motion": motion, "axis": unit(axis), "keys": keys, "parent": parent, "drive": drive or f"cockpit.{name}", "how": how}
		if grip:
			self.grips[name] = np.asarray(grip[0], float), float(grip[1])

	# --- shapes on a face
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

	def frame(self, node, face, outer, inner, low, high, finish, deep=None, bevel=0.0, lining=None):
		# A plate with an opening: outlines of as many points, its top at `high`, down to `low` outside and to `deep` inside
		a, b = np.asarray(outer, float), np.asarray(inner, float)
		if len(a) != len(b):
			raise ValueError(f"a frame's outlines have {len(a)} and {len(b)} points")
		middle = face.at(*a.mean(0), (low + high) / 2)
		self.band(node, [face.ring(a, low), face.ring(a, high - bevel)] + ([face.ring(inset(a, bevel), high)] if bevel else []), finish, middle)
		p, q = face.ring(inset(a, bevel) if bevel else a, high), face.ring(b, high)
		t = real(quads(p, np.roll(p, -1, 0), np.roll(q, -1, 0), q))
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) @ face.normal
		self.put(node, np.where((n < 0)[:, None, None], t[:, ::-1], t), finish)
		self.band(node, [face.ring(b, high), face.ring(b, low if deep is None else deep)], lining or finish, face.at(*b.mean(0), high), True)

	def turned(self, node, face, u, v, profile, finish, columns=16):
		# A round thing standing on the face: profile [(radius, out), ...] from its foot
		self.put(node, round_(face.at(u, v), face.normal, [(o, r) for r, o in profile], columns), finish)

	def hazard(self, node, face, outline, out, pitch=0.34, lean=35.0, colours=("black", "yellow")):
		# Yellow and black stripes laid over a convex outline
		q, a = np.asarray(outline, float), np.radians(lean)
		way = np.array([np.cos(a), np.sin(a)])
		at = q @ way
		lines = np.arange(at.min() - pitch, at.max() + pitch, pitch / 2)
		for k, (low, high) in enumerate(zip(lines[:-1], lines[1:])):
			strip = clipped(q, way * high, way)
			strip = clipped(strip, way * low, -way) if len(strip) else strip
			if len(strip) > 2 and abs(np.sum(strip[:, 0] * np.roll(strip[:, 1], -1) - strip[:, 1] * np.roll(strip[:, 0], -1))) > 1e-4:
				self.flat(node, face, strip, out, colours[k % 2])

	def screw(self, node, face, u, v, radius=0.125, finish="screw", proud=0.035):
		# A fastener's head and its slots, turned as its place has it
		self.turned(node, face, u, v, [(radius, -0.02), (radius, proud * 0.5), (radius * 0.75, proud)], finish, 10)
		a = np.radians(number(f"{u:.2f} {v:.2f}") % 180)
		for k in (0, 1):
			d = np.array([np.cos(a + k * np.pi / 2), np.sin(a + k * np.pi / 2)])
			n = np.array([-d[1], d[0]])
			self.flat(node, face, np.array([d * radius * 0.6 + n * 0.014, -d * radius * 0.6 + n * 0.014, -d * radius * 0.6 - n * 0.014, d * radius * 0.6 - n * 0.014]) + [u, v], proud + 0.003 + 0.002 * k, "dark")

	# --- lettering
	def text(self, words, face, u, v, height=0.1, node=None, turn=0.0, group="panel", lamp=None, colour=None, out=0.006, gap=1.5):
		rows = words.split("\n")
		f = face.moved(u, v, out, turn)
		for k, row in enumerate(rows):
			if row:
				self.legends.append({"text": row, "at": f.at(0, ((len(rows) - 1) / 2 - k) * height * gap), "right": f.across, "up": f.up, "height": height, "group": group, "joint": node} | ({"lamp": lamp, "colour": colour} if lamp else {}))

	def mark(self, lines, face, height=0.1, node=None, out=0.006):
		# White lines on a panel: polylines of places on the face, drawn as wide as lettering of `height`
		self.legends.append({"text": "", "at": face.at(0, 0, out), "right": face.across, "up": face.up, "height": height, "group": "panel", "joint": node, "strokes": [np.asarray(line, float) / height for line in lines]})

	# --- controls
	def toggle(self, name, face, u, v, points=(-1, 1), rest=0, throw=17.0, tall=0.95, radius=0.1, turn=0.0, tip="round", nut=0.22, finish="metal", cap=None, seat=None, **how):
		# A lever switch: its positions as shares of its throw, from its lowest (or, turned, its left) to its highest. tip: round, or bar
		f = face.moved(u, v, 0, turn)
		if seat:        # a coloured boot round its foot
			self.turned("fixed", f, 0, 0, [(nut * 1.25, -0.02), (nut * 1.25, 0.05), (nut * 1.05, 0.07)], "metal", 18)
			self.turned("fixed", f, 0, 0, [(nut * 1.0, 0), (nut * 0.95, 0.09), (radius * 1.2, 0.16)], seat, 16)
		else:
			self.turned("fixed", f, 0, 0, [(nut, -0.02), (nut, 0.09), (nut * 0.72, 0.11), (nut * 0.6, 0.2), (nut * 0.45, 0.21)], "metal", 6 * 2)
		self.joint(name, f.at(0, 0, 0.08), "rotate", f.across, [[i, float(np.radians(p * throw))] for i, p in enumerate(points)], grip=(f.at(0, 0, tall * 0.8), max(radius * 2.2, 0.2)), positions=len(points), rest=rest, **how)
		up = f.moved(0, 0, 0.08)
		if tip == "bar":        # a round stem and a flat bar across it
			self.turned(name, up, 0, 0, [(radius * 0.7, 0), (radius * 0.7, tall * 0.62)], finish, 12)
			rows = [up.ring(rectangle(w, d, d * 0.4), o) for w, d, o in ((0.3, 0.12, tall * 0.55), (0.62, 0.2, tall * 0.68), (0.62, 0.2, tall * 0.94), (0.54, 0.12, tall))]
			self.band(name, rows, cap or finish, up.at(0, 0, tall * 0.8))
			self.flat(name, up, rectangle(0.54, 0.12, 0.048), tall, cap or finish)
		else:
			self.turned(name, up, 0, 0, [(radius * 0.6, 0), (radius * 0.6, tall * 0.3), (radius, tall * 0.72), (radius * 1.08, tall * 0.88), (radius * 0.9, tall * 0.97), (radius * 0.5, tall)], finish, 14)
		return f

	def cage(self, name, face, u, v, wide, long, tall, finish="red", opening=100.0, **how):
		# An open guard of flat wire over a switch, hinged at its upper edge
		f = face.moved(u, v)
		self.joint(name, f.at(0, long / 2, 0.12), "rotate", f.across, [[0, 0], [1, float(np.radians(opening))]], grip=(f.at(0, -long * 0.25, tall), wide * 0.55), positions=2, rest=0, **how)
		w = 0.075
		for y in (-long / 2 + w / 2, 0.0, long / 2 - w / 2):        # rungs over the top
			self.solid(name, f, rectangle(wide, w) + [0, y], tall - 0.05, tall, finish, 0.012)
		for x in (-wide / 2 + w / 2, 0.0, wide / 2 - w / 2):
			self.solid(name, f, rectangle(w, long) + [x, 0], tall - 0.055, tall - 0.004, finish, 0.012)
		for x in (-1, 1):        # its sides, down to the panel
			for y in (-long / 2 + w / 2, 0.0, long / 2 - w / 2):
				self.solid(name, f, rectangle(0.05, w) + [x * (wide / 2 - 0.025), y], 0.03, tall - 0.03, finish)
			self.solid(name, f, rectangle(0.05, long) + [x * (wide / 2 - 0.025), 0], 0.03, 0.09, finish)
			self.solid("fixed", f, rectangle(0.09, 0.24, 0.03) + [x * (wide / 2 + 0.06), long / 2], -0.02, 0.24, "metal", 0.02)
		self.turned("fixed", Face(f.at(-wide / 2 - 0.12, long / 2, 0.12), f.up, f.normal), 0, 0, [(0.035, 0), (0.035, wide + 0.24)] if np.cross(f.normal, f.up) @ f.across > 0 else [(0.035, 0), (0.035, -wide - 0.24)], "metal", 8)
		return f

	def guard(self, name, face, u, v, wide, long, tall, finish="red", opening=95.0, **how):
		# A solid cover over a switch, hinged at its upper edge, its lower end lipped for a finger
		f = face.moved(u, v)
		self.joint(name, f.at(0, long / 2, tall * 0.4), "rotate", f.across, [[0, 0], [1, float(np.radians(opening))]], grip=(f.at(0, -long * 0.3, tall), wide * 0.75), positions=2, rest=0, **how)
		side = [(long / 2, 0.05), (long / 2, tall * 0.62), (long / 2 - 0.16, tall * 0.92), (long * 0.1, tall), (-long / 2 + 0.2, tall * 0.94), (-long / 2 - 0.02, tall * 1.02), (-long / 2 - 0.05, tall * 0.86), (-long / 2, 0.05)]
		s = Face(f.at(0, 0), f.up, f.normal)        # it looks along the panel's own way across
		sign = float(np.sign(s.normal @ f.across))
		p = np.array(side)
		self.solid_through(name, s, p, -wide / 2 * sign, wide / 2 * sign, finish, 0.03)
		for x in (-1, 1):
			self.solid("fixed", f, rectangle(0.07, 0.3, 0.03) + [x * (wide / 2 + 0.05), long / 2 - 0.02], -0.02, tall * 0.4 + 0.12, "metal", 0.02)
		return f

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

	def knob(self, name, face, u, v, radius, tall, points=None, sweep=270.0, rest=0, finish="knob", flutes=0, bar=False, line=True, foot=0.0, **how):
		# A knob: smooth over `sweep` degrees, or stepping through `points`, degrees clockwise from up. flutes: grooves round it; bar: a
		# grip across a round foot, its pointer along it
		f = face.moved(u, v)
		if points is None:
			keys, more = [[0, -np.radians(sweep / 2)], [1, np.radians(sweep / 2)]], {"smooth": True, "rest": rest or 0.6}
		else:
			keys, more = [[i, float(np.radians(p))] for i, p in enumerate(points)], {"positions": len(points), "rest": rest}
		self.joint(name, f.middle, "rotate", f.normal, [[a, float(b)] for a, b in keys], grip=(f.at(0, 0, tall * 0.7), radius), **more, **how)
		if bar:
			self.turned(name, f, 0, 0, [(radius, 0.02), (radius, tall * 0.3), (radius * 0.9, tall * 0.4)], finish, 28)
			self.solid(name, f, rounded([(radius * 0.4, -radius * 1.35), (radius * 0.4, radius * 0.75), (radius * 0.16, radius * 1.0), (-radius * 0.16, radius * 1.0), (-radius * 0.4, radius * 0.75), (-radius * 0.4, -radius * 1.35)], radius * 0.12), tall * 0.3, tall, finish, radius * 0.1)
			self.flat(name, f, rectangle(0.045, radius * 0.95) + [0, radius * 0.42], tall + 0.004, "dark")
		else:
			n = max(flutes * 4, 24)
			a = np.arange(n) * 2 * np.pi / n
			grip = 1 - (0.09 * (np.arange(n) % 4 >= 2) if flutes else 0)
			way = np.stack([np.cos(a), np.sin(a)], 1)
			low = 0.02
			rows = [f.ring(way * (radius + foot), low), f.ring(way * (radius + foot), low + 0.07)] if foot else []
			rows += [f.ring(way * radius * np.reshape(grip, (-1, 1)), low + (0.07 if foot else 0)), f.ring(way * radius * 0.97 * np.reshape(grip, (-1, 1)), tall - 0.06), f.ring(way * radius * 0.86, tall - 0.01), f.ring(way * radius * 0.74, tall)]
			self.band(name, rows, finish, f.at(0, 0, tall / 2))
			self.flat(name, f, circle(radius * 0.74, n), tall, finish)
			if line:
				self.flat(name, f, rectangle(0.04, radius * 0.62) + [0, radius * 0.4], tall + 0.004, "white")
		return f

	def rocker(self, name, face, u, v, wide=0.36, tall=0.95, proud=0.16, **how):
		# A rocker switch that springs back to level, an arrow at each end
		f = face.moved(u, v)
		self.frame("fixed", f, rectangle(wide + 0.1, tall + 0.1, 0.05), rectangle(wide + 0.02, tall + 0.02, 0.03), -0.02, 0.045, "black", -0.05, 0.01)
		self.flat("fixed", f, rectangle(wide + 0.03, tall + 0.03, 0.03), 0.004, "dark")
		self.joint(name, f.at(0, 0, 0.0), "rotate", f.across, [[-1, -0.11], [0, 0], [1, 0.11]], grip=(f.at(0, 0, proud), wide * 0.9), momentary=True, **how)
		s = Face(f.at(0, 0), f.up, f.normal)
		sign = float(np.sign(s.normal @ f.across))
		side = [(tall / 2, -0.05), (tall / 2, proud * 0.95), (tall * 0.25, proud * 0.72), (0, proud * 0.62), (-tall * 0.25, proud * 0.72), (-tall / 2, proud * 0.95), (-tall / 2, -0.05)]
		self.solid_through(name, s, side, -wide / 2 * sign, wide / 2 * sign, "knob", 0.02)
		for way in (1, -1):
			top = f.moved(0, way * tall * 0.36, proud * 0.86 + 0.02).tilted(-way * 13)
			self.mark([[(-0.07, -0.045 * way), (0, 0.055 * way), (0.07, -0.045 * way)]], top, 0.11, name, 0.0)
		return f

	def key(self, name, face, u, v, wide, tall=None, proud=0.12, travel=0.06, finish="key", words=None, height=0.09, lit=None, **how):
		# A push key in a dark well: words on it, lit where `lit` names a colour
		tall = tall or wide
		f = face.moved(u, v)
		self.frame("fixed", f, rectangle(wide + 0.12, tall + 0.12, 0.05), rectangle(wide + 0.025, tall + 0.025, 0.03), -0.02, 0.04, "black", -0.05, 0.01)
		self.flat("fixed", f, rectangle(wide + 0.03, tall + 0.03, 0.03), 0.004, "dark")
		self.joint(name, f.middle, "slide", f.normal, [[0, 0], [1, -travel]], grip=(f.at(0, 0, proud), np.hypot(wide, tall) * 0.4), momentary=True, **how)
		self.solid(name, f, rectangle(wide, tall, 0.03), -0.08, proud, finish, 0.03)
		if words:
			self.text(words, f, 0, 0, height, name, lamp=name if lit else None, colour=lit, out=proud + 0.004, gap=1.35)
		if lit:
			self.lamps[name] = {"at": f.at(0, 0, proud), "normal": f.normal, "right": f.across, "up": f.up, "size": [wide * 0.8, tall * 0.8], "colour": lit, "joint": name}
		return f

	def lamp(self, name, face, u, v, wide, tall, colour, node=None, proud=0.03, round=False):
		f = face.moved(u, v)
		self.solid(node or "fixed", f, circle(wide / 2, 14) if round else rectangle(wide, tall, min(wide, tall) * 0.12), -0.02, proud, "lens", 0.012)
		self.lamps[name] = {"at": f.at(0, 0, proud), "normal": f.normal, "right": f.across, "up": f.up, "size": [wide * 0.92, tall * 0.92], "colour": colour, "joint": node}

	def wheel(self, name, face, u, v, radius, wide, share=0.42, finish="knob", ribs=30):
		# A thumbwheel let into a panel, its axle across it: `share` of its radius stands proud
		f = face.moved(u, v)
		own = Face(f.at(0, 0, -radius * (1 - share)), f.up, f.normal)
		self.joint(name, own.middle, "rotate", f.across, [[0, -1.3], [1, 1.3]], grip=(f.at(0, 0, radius * share), max(radius * 0.5, 0.2)), smooth=True, rest=0.5)
		n = ribs * 4
		a = np.arange(n) * 2 * np.pi / n
		way = np.stack([np.cos(a), np.sin(a)], 1)
		rim = way * radius * (1 - 0.05 * (np.arange(n) % 4 >= 2))[:, None]
		rows = [own.ring(way * 0.02, -wide / 2), own.ring(way * radius * 0.93, -wide / 2), own.ring(rim, -wide / 2 + 0.03), own.ring(rim, wide / 2 - 0.03), own.ring(way * radius * 0.93, wide / 2), own.ring(way * 0.02, wide / 2)]
		self.band(name, rows, finish, own.middle)

	def window(self, name, face, u, v, wide, tall, deep=0.06, rim=0.08, finish="black", radius=0.04, lift=0.0, screen=True):
		# A screen behind a rim that stands `deep` over it
		f = face.moved(u, v, lift + deep + 0.012)
		self.frame("fixed", f, rectangle(wide + 2 * rim, tall + 2 * rim, radius + rim), rectangle(wide, tall, radius), -deep - 0.03, 0.012, finish, -deep - 0.004, 0.01)
		self.flat("fixed", f, rectangle(wide + 0.01, tall + 0.01, radius), -deep, "screen")
		if screen:
			self.screens[name] = [f.at(x * wide / 2, y * tall / 2, -deep) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]

	def loop(self, face, u, v, wide, tall, turn=0.0, thick=0.17, finish="metal"):
		# A guard loop beside a switch: a half hoop of flat strip standing on a foot
		f = face.moved(u, v, 0, turn)
		s = Face(f.middle, f.across, f.normal)
		sign = float(np.sign(s.normal @ f.up))
		a = np.linspace(0, np.pi, 13)
		out, in_ = np.stack([np.cos(a) * wide / 2, np.sin(a) * tall], 1), np.stack([np.cos(a) * (wide / 2 - 0.07), np.sin(a) * (tall - 0.07)], 1)
		for k in range(12):
			q = np.array([out[k], out[k + 1], in_[k + 1], in_[k]])
			self.solid_through("fixed", s, q, -thick / 2 * sign, thick / 2 * sign, finish)
		self.solid("fixed", f, rectangle(wide, thick, 0.03), -0.01, 0.05, finish, 0.012)
