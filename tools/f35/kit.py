# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the cockpit is made of (interior.py): flat faces, and the toggles, guards, knobs, rockers, keys, wheels, lamps, windows and
# lettering that stand on them, each control a joint with the way a hand works it. Drawn from tools/typhoon's kit. Triangles (n, 3, 3)
# facing out in the measuring frame, inches. numpy only.
import numpy as np

import forms
from solids import closed, eared, quads, real, rings, round_, unit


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
	radius = min(radius, width * 0.45, height * 0.45)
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
	p = q + by * (inward + before) / np.maximum(1 + (inward * before).sum(1), 0.3)[:, None]
	n = len(p)
	for _ in range(6):        # a corner rounded tighter than this turns itself inside out: draw it to the point where its two sides meet
		along = ((np.roll(p, -1, 0) - p) * edge).sum(1)
		turned = along <= 1e-9
		if not (along < -1e-9).any() or turned.all():
			break
		first = int(np.flatnonzero(~turned)[0])
		k = 1
		while k < n:
			if not turned[(first + k) % n]:
				k += 1
				continue
			run = k
			while turned[(first + k) % n]:
				k += 1
			a, b, u, v = p[(first + run - 1) % n], p[(first + k) % n], edge[(first + run - 1) % n], edge[(first + k) % n]
			cross = u[0] * v[1] - u[1] * v[0]
			if abs(cross) > 1e-9:
				p[[(first + j) % n for j in range(run, k + 1)]] = a + u * ((b - a)[0] * v[1] - (b - a)[1] * v[0]) / cross
	return p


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


def ball(neck, middle, radius, steps=6):
	# The profile [(radius, out), ...] of a round end: a ball's surface from where it is `neck` across to its top
	low = -np.arccos(min(neck / radius, 1.0))
	return [(max(radius * np.cos(a), 0.002), middle + radius * np.sin(a)) for a in np.linspace(low, np.pi / 2, forms.coarser(steps, 3) + 1)]


def eased_edge(radius, high, by, steps=3):
	# The profile of a turned part's upper edge, rounded over `by`
	return [(radius - by + by * np.cos(a), high - by + by * np.sin(a)) for a in np.linspace(0, np.pi / 2, forms.coarser(steps, 2) + 1)]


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

	def frame(self, node, face, outer, inner, low, high, finish, deep=None, bevel=0.0, lining=None, lip=0.0):
		# A plate with an opening: outlines of as many points, its top at `high`, down to `low` outside and to `deep` inside. bevel, lip: how
		# much its outer and its inner edge are rounded off
		a, b = np.asarray(outer, float), np.asarray(inner, float)
		if len(a) != len(b):
			raise ValueError(f"a frame's outlines have {len(a)} and {len(b)} points")
		middle = face.at(*a.mean(0), (low + high) / 2)
		self.band(node, [face.ring(a, low), face.ring(a, high - bevel)] + ([face.ring(inset(a, bevel), high)] if bevel else []), finish, middle)
		p, q = face.ring(inset(a, bevel) if bevel else a, high), face.ring(inset(b, -lip) if lip else b, high)
		t = real(quads(p, np.roll(p, -1, 0), np.roll(q, -1, 0), q))
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) @ face.normal
		self.put(node, np.where((n < 0)[:, None, None], t[:, ::-1], t), finish)
		self.band(node, ([face.ring(inset(b, -lip), high)] if lip else []) + [face.ring(b, high - lip), face.ring(b, low if deep is None else deep)], lining or finish, face.at(*b.mean(0), high), True)

	def turned(self, node, face, u, v, profile, finish, columns=16):
		# A round thing standing on the face: profile [(radius, out), ...] from its foot
		self.put(node, round_(face.at(u, v), face.normal, [(o, r) for r, o in profile], columns), finish)

	def hazard(self, node, face, outline, out, pitch=0.34, lean=35.0, colours=("black", "yellow"), share=0.5, start=None):
		# Yellow and black stripes laid over a convex outline, `pitch` from one to the next square across them, the second colour's `share` of
		# it. They run down to the right where `lean` is above 0, up to the right below it. start: where on the face they are counted from
		q, a = np.asarray(outline, float), np.radians(lean)
		way = np.array([np.cos(a), np.sin(a)])
		at = q @ way
		first = at.min() - pitch if start is None else np.floor((at.min() - start) / pitch) * pitch + start
		low = first
		for k in range(2 * int(np.ceil((at.max() - first) / pitch)) + 2):
			high = low + pitch * (share if k % 2 else 1 - share)
			strip = clipped(q, way * high, way)
			strip = clipped(strip, way * low, -way) if len(strip) else strip
			if len(strip) > 2 and abs(np.sum(strip[:, 0] * np.roll(strip[:, 1], -1) - strip[:, 1] * np.roll(strip[:, 0], -1))) > 1e-4:
				self.flat(node, face, strip, out, colours[k % 2])
			low = high

	def screw(self, node, face, u, v, radius=0.125, finish="screw", proud=0.035):
		# A fastener's domed head and the cross cut in it, turned as its place has it
		self.turned(node, face, u, v, [(radius, -0.02), (radius, proud * 0.45), (radius * 0.93, proud * 0.8), (radius * 0.72, proud)], finish, forms.coarser(14, 8))
		a = np.radians(number(f"{u:.2f} {v:.2f}") % 180)
		for k in (0, 1):
			d = np.array([np.cos(a + k * np.pi / 2), np.sin(a + k * np.pi / 2)])
			n = np.array([-d[1], d[0]])
			self.flat(node, face, np.array([d * radius * 0.56 + n * 0.008, n * 0.017, -d * radius * 0.56 + n * 0.008, -d * radius * 0.56 - n * 0.008, -n * 0.017, d * radius * 0.56 - n * 0.008]) + [u, v], proud + 0.003 + 0.002 * k, "dark")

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
	def toggle(self, name, face, u, v, points=(-1, 1), rest=0, throw=17.0, tall=0.95, turn=0.0, tip="bat", seal="red", nut=0.23, finish="metal", **how):
		# A lever switch: its positions as shares of its throw, from its lowest (or, turned, its left) to its highest. It stands in a bright
		# rolled collar, a domed seal round its foot (dvDem5993323, dvFms2390272). tip: bat, a plain bat; ball, a grey bat swelling to a
		# bright ball (dvSim7797785); slim, a dark stem with a small bright ball; club, a long bat with a fat round end; bar, a stem that
		# spreads into a wide cap with three bumps on it
		f = face.moved(u, v, 0, turn)
		n = forms.coarser(28, 12)
		self.turned("fixed", f, 0, 0, [(nut * 1.05, -0.02), (nut * 1.08, 0.03), (nut * 1.06, 0.07), (nut, 0.1), (nut * 0.92, 0.112), (nut * 0.84, 0.1), (nut * 0.79, 0.07), (nut * 0.78, 0.0)], "metal", n)
		stem = {"bat": 0.055, "ball": 0.08, "slim": 0.07, "club": 0.07, "bar": 0.085}[tip]
		self.turned("fixed", f, 0, 0, [(nut * 0.8, 0.02), (nut * 0.76, 0.06), (nut * 0.64, 0.105), (nut * 0.5, 0.14), (stem + 0.035, 0.17), (stem + 0.012, 0.2), (stem * 0.9, 0.205)], seal, forms.coarser(20, 8))
		self.joint(name, f.at(0, 0, 0.08), "rotate", f.across, [[i, float(np.radians(p * throw))] for i, p in enumerate(points)], grip=(f.at(0, 0, tall * 0.8), 0.22), positions=len(points), rest=rest, **how)
		up, t, n = f.moved(0, 0, 0.08), tall, forms.coarser(18, 8)
		if tip == "bar":
			columns = forms.coarser(36, 16)
			shape = lambda x, y, power, out: up.ring(forms.oval(x, y, power, columns), out)
			rows = [shape(0.085, 0.085, 2, 0), shape(0.08, 0.08, 2, t * 0.3), shape(0.1, 0.085, 2, t * 0.44), shape(0.17, 0.1, 2.2, t * 0.56), shape(0.27, 0.12, 3, t * 0.62), shape(0.37, 0.145, 4, t * 0.65), shape(0.4, 0.165, 4, t * 0.71), shape(0.4, 0.165, 4, t * 0.88), shape(0.385, 0.15, 4, t * 0.94), shape(0.35, 0.12, 4, t * 0.97)]
			self.put(name, rings(rows), finish)
			for x in (-0.22, 0.0, 0.22):        # the bumps a fingertip finds on its top
				bump = lambda k, out: up.ring(forms.oval(0.065 * k, 0.1 * k, 2.4, forms.coarser(16, 8)) + [x, 0], out)
				self.put(name, rings([bump(1, t * 0.94), bump(0.96, t * 0.985), bump(0.75, t * 1.02), bump(0.4, t * 1.035)]), finish)
			return f
		line = {
			"bat": [(stem, 0), (stem, t * 0.25), (0.066, t * 0.5), (0.09, t * 0.75)] + ball(0.1, t - 0.106, 0.106),
			"ball": [(stem, 0), (stem, t * 0.2), (0.1, t * 0.5), (0.128, t * 0.74), (0.13, t * 0.78), (0.1, t * 0.8)],
			"slim": [(stem, 0), (stem, t * 0.8), (0.05, t * 0.82)],
			"club": [(stem, 0), (stem, t * 0.12), (0.082, t * 0.3), (0.115, t * 0.52), (0.155, t * 0.74)] + ball(0.168, t - 0.172, 0.172),
		}[tip]
		self.turned(name, up, 0, 0, line, {"ball": "fitting", "slim": "black"}.get(tip, finish), n)
		if tip in ("ball", "slim"):
			r = 0.155 if tip == "ball" else 0.09
			self.turned(name, up, 0, 0, [(0.05, t * 0.76)] + ball(r * 0.62, t - r, r, 9), finish, n)
		return f

	def ear(self, face, u, v, out, thick=0.07, radius=0.1):
		# A round-headed lug standing off the face, a pin through it at `out`
		s = Face(face.at(0, 0), face.up, face.normal)
		sign = float(np.sign(s.normal @ face.across))
		a = np.linspace(0, np.pi, forms.coarser(13, 6))
		side = np.concatenate([[(v + radius * 1.25, -0.02)], np.stack([v + radius * np.cos(a), out + radius * np.sin(a)], 1), [(v - radius * 1.25, -0.02)]])
		self.solid_through("fixed", s, side, (u - thick / 2) * sign, (u + thick / 2) * sign, "metal", 0.015)

	def cage(self, name, face, u, v, wide, long, tall, finish="red", opening=100.0, **how):
		# An open guard of bent wire over a switch, hinged on a bright pin at its upper edge, a lip along its foot to lift it by (dvFms2390272,
		# dvDem5529869)
		f = face.moved(u, v)
		self.joint(name, f.at(0, long / 2, 0.14), "rotate", f.across, [[0, 0], [1, float(np.radians(opening))]], grip=(f.at(0, -long * 0.25, tall), wide * 0.55), positions=2, rest=0, **how)
		w, h, r = wide / 2 - 0.04, long / 2, 0.036
		e = 0.15
		turn = np.linspace(0, np.pi / 2, 5)
		bend = lambda x: [f.at(x, h, 0.14), *(f.at(x, h - e + e * np.cos(a), tall - e + e * np.sin(a)) for a in turn), *(f.at(x, -h + e - e * np.sin(a), tall - e + e * np.cos(a)) for a in turn), f.at(x, -h, 0.06)]
		for x in (-w, 0.0, w):        # its wires, up from the pin, over and down to the panel
			forms.piped(self, name, bend(x), r, finish, 9, 26)
		for y, out in ((0.0, tall), (-h, 0.12)):
			forms.piped(self, name, [f.at(-w, y, out), f.at(w, y, out)], r, finish, 9)
		forms.piped(self, name, [f.at(-w - 0.02, -h + 0.02, tall * 0.62), f.at(-w * 0.6, -h - 0.05, tall * 0.66), f.at(0, -h - 0.075, tall * 0.67), f.at(w * 0.6, -h - 0.05, tall * 0.66), f.at(w + 0.02, -h + 0.02, tall * 0.62)], 0.058, finish, 10, 14)        # the bowed lip
		forms.piped(self, name, [f.at(-w - 0.02, h, 0.14), f.at(w + 0.02, h, 0.14)], 0.068, finish, 12)        # its sleeve round the pin
		forms.piped(self, "fixed", [f.at(-wide / 2 - 0.13, h, 0.14), f.at(wide / 2 + 0.13, h, 0.14)], 0.04, "metal", 10)
		for x in (-1, 1):        # the lugs that hold the pin
			self.ear(f, x * (wide / 2 + 0.07), h, 0.14)
		return f

	def guard(self, name, face, u, v, wide, long, tall, finish="red", opening=95.0, **how):
		# A pressed cover over a switch, hollow, hinged between two ears at its upper edge: its front falls to the hinge in a slope and its foot
		# turns out for a finger (dvFms2390272)
		f = face.moved(u, v)
		self.joint(name, f.at(0, long / 2, tall * 0.3), "rotate", f.across, [[0, 0], [1, float(np.radians(opening))]], grip=(f.at(0, -long * 0.3, tall), wide * 0.75), positions=2, rest=0, **how)
		h, t, thick = long / 2, tall, 0.05
		skin = forms.smooth([(h - 0.14, t * 0.42), (h - 0.24, t * 0.62), (h - 0.42, t * 0.88), (h - 0.6, t * 0.98), (0, t), (-h + 0.35, t * 0.98), (-h + 0.12, t * 0.95), (-h - 0.02, t * 1.02), (-h - 0.09, t * 1.12)], forms.coarser(26, 12))
		way = np.gradient(skin, axis=0)
		way /= np.linalg.norm(way, axis=1)[:, None]
		under = skin + np.stack([-way[:, 1], way[:, 0]], 1) * thick
		s = Face(f.at(0, 0), f.up, f.normal)        # it looks along the panel's own way across
		sign = float(np.sign(s.normal @ f.across))
		ends = [(skin[i] + under[i]) / 2 + way[i] * k * thick * 0.35 for i, k in ((-1, 1), (0, -1))]        # its two free edges, rolled
		near = [under[i] + (skin[i] - under[i]) * 0.18 for i in (-1, 0)], [under[i] + (skin[i] - under[i]) * 0.82 for i in (-1, 0)]
		self.solid_through(name, s, np.concatenate([skin[:-1], [skin[-1] - way[-1] * thick * 0.2, near[1][0] + way[-1] * thick * 0.18, ends[0], near[0][0] + way[-1] * thick * 0.18, under[-1] - way[-1] * thick * 0.2], under[-2:0:-1], [under[0] + way[0] * thick * 0.2, near[0][1] - way[0] * thick * 0.18, ends[1], near[1][1] - way[0] * thick * 0.18]]), -wide / 2 * sign, wide / 2 * sign, finish, 0.012)
		cheek = rounded(np.array([(h + 0.07, t * 0.3 + 0.1), (h - 0.14, t * 0.42 + 0.02), (h - 0.42, t * 0.86), (h - 0.6, t * 0.96), (-h + 0.12, t * 0.93), (-h, t * 0.8), (-h, 0.04), (h - 0.2, 0.04), (h + 0.07, t * 0.3 - 0.1)]), 0.06)
		for x in (-1, 1):
			a, b = sorted((x * wide / 2, x * (wide / 2 - thick)))
			self.solid_through(name, s, cheek, a * sign, b * sign, finish, 0.012)
			self.ear(f, x * (wide / 2 + 0.06), h, t * 0.3)
		forms.piped(self, "fixed", [f.at(-wide / 2 - 0.12, h, t * 0.3), f.at(wide / 2 + 0.12, h, t * 0.3)], 0.045, "metal", 10)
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

	def knob(self, name, face, u, v, radius, tall, points=None, sweep=270.0, rest=0, finish="knob", flutes=0, form="plain", line="dark", **how):
		# A knob: smooth over `sweep` degrees, or stepping through `points`, degrees clockwise from up. flutes: the hollows round it. form:
		# plain; tall, a slim barrel out of a fluted skirt (dvSim7797785); grip, a wedge across a low round foot, its thin end the pointer
		# (dvFms2390272, dvDem5993320)
		f = face.moved(u, v)
		if points is None:
			keys, more = [[0, -np.radians(sweep / 2)], [1, np.radians(sweep / 2)]], {"smooth": True, "rest": rest or 0.6}
		else:
			keys, more = [[i, float(np.radians(p))] for i, p in enumerate(points)], {"positions": len(points), "rest": rest}
		self.joint(name, f.middle, "rotate", f.normal, [[a, float(b)] for a, b in keys], grip=(f.at(0, 0, tall * 0.7), radius), **more, **how)
		each = forms.coarser(8, 3)
		n = flutes * each if flutes else forms.coarser(40, 14)
		a = np.arange(n) * 2 * np.pi / n
		way, hollow = np.stack([np.cos(a), np.sin(a)], 1), np.clip(0.45 - 0.9 * np.cos(a * max(flutes, 1)), 0, 1) ** 1.3 * bool(flutes)

		def fluted(profile, deep):        # rings round it, each [(radius, out, share of the hollows' depth), ...]
			return [f.ring(way * (r - deep * k * hollow)[:, None], out) for r, out, k in profile]
		if form == "grip":
			r, t = radius, tall
			self.turned(name, f, 0, 0, [(r, 0.0), (r, t * 0.14), (r * 0.985, t * 0.18), (r * 0.9, t * 0.23), (r * 0.6, t * 0.28), (r * 0.3, t * 0.3)], finish, forms.coarser(48, 16))
			rows = []
			for v_, w, h in ((1.02, 0.15, 0.17), (0.97, 0.19, 0.24), (0.55, 0.38, 0.62), (0.2, 0.54, 0.93), (0.13, 0.565, 0.975), (0.06, 0.575, 0.995), (-0.1, 0.575, 1.0), (-0.8, 0.545, 0.97), (-0.96, 0.53, 0.945), (-1.03, 0.5, 0.9), (-1.06, 0.45, 0.82)):
				w, h, e = w * r, h * t, 0.09 * r
				e = min(e, w * 0.45, h * 0.45)
				q = np.array([(w * 1.03, 0.02)] + [(w - e + e * np.cos(b), h - e + e * np.sin(b)) for b in np.linspace(0, np.pi / 2, 4)])
				q = np.concatenate([q, q[::-1] * [-1, 1]])
				rows.append(f.at(q[:, 0], v_ * r, q[:, 1]))
			self.put(name, rings(rows), finish)
			slope = np.arctan2(0.69 * t, 0.77 * r)        # the pointer lies on the slope: a strip between two fine lines
			top = Face(f.at(0, 0.585 * r, 0.587 * t + 0.004), f.across, f.up * np.cos(slope) - f.normal * np.sin(slope))
			long = 0.74 * r / np.cos(slope)
			for x in (-0.075, 0.075):
				self.flat(name, top, rectangle(0.035 * r, long) + [x * r, 0], 0.003, line)
			return f
		if form == "tall":
			r, high, low = radius, tall, tall * 0.42
			rows = fluted([(r * 0.96, 0.0, 0.6), (r, 0.03, 1), (r, low - 0.13, 1), (r * 0.97, low - 0.06, 0.9), (r * 0.88, low - 0.015, 0.6), (r * 0.74, low, 0.0), (r * 0.6, low + 0.005, 0.0)], r * 0.14)
			self.band(name, rows, finish, f.at(0, 0, low / 2))
			self.turned(name, f, 0, 0, [(r * 0.66, low - 0.02), (r * 0.66, low + 0.03), (r * 0.61, low + 0.05)] + eased_edge(r * 0.61, high, 0.03), "fitting", forms.coarser(28, 10))
			self.turned(name, f, 0, 0, [(r * 0.5, high - 0.01)] + eased_edge(r * 0.5, high + 0.025, 0.015, 2), "pale", forms.coarser(24, 10))
			self.flat(name, f, rectangle(0.035, r * 0.36) + [0, r * 0.24], high + 0.028, "dark")
			self.put(name, round_(f.at(-r * 0.61, 0, low + 0.16), -f.across, [(-0.02, 0.036), (0.004, 0.036)], 10), "dark")        # its set screw
			return f
		r, t = radius, tall
		self.band(name, fluted([(r * 1.06, 0.0, 0), (r * 1.08, 0.02, 0), (r * 1.08, 0.055, 0), (r * 1.03, 0.075, 0.3), (r, 0.1, 1), (r * 0.97, t - 0.1, 1), (r * 0.955, t - 0.055, 0.9), (r * 0.91, t - 0.018, 0.6), (r * 0.83, t, 0.2), (r * 0.76, t, 0), (r * 0.72, t - 0.02, 0)], r * 0.13), finish, f.at(0, 0, t / 2))
		self.flat(name, f, circle(r * 0.72, n), t - 0.02, finish)
		self.flat(name, f, rectangle(0.04, r * 0.55) + [0, r * 0.41], t - 0.016, "white")
		return f

	def rocker(self, name, face, u, v, wide=0.42, tall=0.84, proud=0.17, **how):
		# A rocker switch that springs back to level, hollowed for a fingertip, an arrow at each end (dvFms2390272)
		f = face.moved(u, v)
		self.frame("fixed", f, rectangle(wide + 0.12, tall + 0.12, 0.09), rectangle(wide + 0.03, tall + 0.03, 0.07), -0.02, 0.05, "black", -0.05, 0.015)
		self.flat("fixed", f, rectangle(wide + 0.035, tall + 0.035, 0.07), 0.004, "dark")
		self.joint(name, f.at(0, 0, 0.0), "rotate", f.across, [[-1, -0.11], [0, 0], [1, 0.11]], grip=(f.at(0, 0, proud), wide * 0.9), momentary=True, **how)
		s = Face(f.at(0, 0), f.up, f.normal)
		sign = float(np.sign(s.normal @ f.across))
		x = np.linspace(-1, 1, forms.coarser(17, 7))
		top = np.stack([x * (tall / 2 - 0.02 * (np.abs(x) > 0.99)), proud * (0.62 + 0.36 * np.abs(x) ** 1.8)], 1)
		side = [(-tall / 2, -0.05), (-tall / 2, proud * 0.86), *top, (tall / 2, proud * 0.86), (tall / 2, -0.05)]
		self.solid_through(name, s, side, -wide / 2 * sign, wide / 2 * sign, "fitting", 0.03)
		for way in (1, -1):
			lean = np.degrees(np.arctan(0.36 * proud * 1.8 * 0.6**0.8 / (tall / 2)))
			top = f.moved(0, way * tall * 0.3, proud * (0.62 + 0.36 * 0.6**1.8) + 0.012).tilted(-way * lean)
			self.mark([[(-0.09, -0.05 * way), (0, 0.05 * way), (0.09, -0.05 * way)]], top, 0.13, name, 0.0)
		return f

	def key(self, name, face, u, v, wide, tall=None, proud=0.12, travel=0.06, finish="key", words=None, height=0.09, lit=None, **how):
		# A push key in a dark well: words on it, lit where `lit` names a colour
		tall = tall or wide
		f = face.moved(u, v)
		self.frame("fixed", f, rectangle(wide + 0.13, tall + 0.13, 0.08), rectangle(wide + 0.03, tall + 0.03, 0.06), -0.02, 0.045, "black", -0.05, 0.015)
		self.flat("fixed", f, rectangle(wide + 0.035, tall + 0.035, 0.06), 0.004, "dark")
		self.joint(name, f.middle, "slide", f.normal, [[0, 0], [1, -travel]], grip=(f.at(0, 0, proud), np.hypot(wide, tall) * 0.4), momentary=True, **how)
		q = rectangle(wide, tall, 0.06, 4)        # its edge rolled over, its face hollowed a little
		rows = [(q, -0.08), (q, proud - 0.045), (inset(q, 0.008), proud - 0.02), (inset(q, 0.024), proud - 0.004), (inset(q, 0.045), proud), (inset(q, 0.075), proud - 0.008)]
		self.band(name, [f.ring(a, o) for a, o in rows], finish, f.at(0, 0, proud / 2 - 0.04))
		self.flat(name, f, rows[-1][0], proud - 0.008, finish)
		if words:
			self.text(words, f, 0, 0, height, name, lamp=name if lit else None, colour=lit, out=proud, gap=1.35)
		if lit:
			self.lamps[name] = {"at": f.at(0, 0, proud), "normal": f.normal, "right": f.across, "up": f.up, "size": [wide * 0.8, tall * 0.8], "colour": lit, "joint": name}
		return f

	def lamp(self, name, face, u, v, wide, tall, colour, node=None, proud=0.03, round=False):
		f = face.moved(u, v)
		self.solid(node or "fixed", f, circle(wide / 2, 14) if round else rectangle(wide, tall, min(wide, tall) * 0.12), -0.02, proud, "lens", 0.012)
		self.lamps[name] = {"at": f.at(0, 0, proud), "normal": f.normal, "right": f.across, "up": f.up, "size": [wide * 0.92, tall * 0.92], "colour": colour, "joint": node}

	def loop(self, face, u, v, wide, tall, turn=0.0, thick=0.17, finish="metal"):
		# A finger's guard beside a switch: a half round arch of oval bar out of the panel, a flat bar across its foot (dvDem5993323)
		f = face.moved(u, v, 0, turn)
		columns, steps = forms.coarser(16, 8), forms.coarser(30, 10)
		a = np.linspace(0, np.pi, steps + 1)
		x, y = wide / 2 - 0.05, tall - 0.05
		line = [(x, -0.03)] + [(x * np.cos(k), 0.08 + (y - 0.08) * np.sin(k)) for k in a] + [(-x, -0.03)]
		way = np.gradient(np.array(line), axis=0)
		way /= np.linalg.norm(way, axis=1)[:, None]
		around = forms.oval(thick / 2, 0.05, 2.3, columns)
		self.put("fixed", rings([[f.at(px + dy * e, w, pz - dx * e) for w, e in around] for (px, pz), (dx, dy) in zip(line, way)]), finish)
		self.solid("fixed", f, rounded(rectangle(wide - 0.12, thick * 0.8), 0.03), -0.01, 0.09, finish, 0.02)
