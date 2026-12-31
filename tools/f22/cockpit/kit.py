# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the cockpit's panels are made of: flat faces, and the keys, knobs, toggles, guards, vents, lamps, windows and
# lettering that stand on them. After the Su-57's (../../su57/cockpit/kit.py). It works in millimetres: aft along the
# fuselage stations, out to starboard along the buttlines, up along the waterlines; what is measured on the aircraft is in
# inches in panels.json and in the modules, and `I` turns it. numpy only.
import json
from pathlib import Path

import numpy as np

from cockpit import mesh

I = 25.4
GLYPHS = json.loads((Path(__file__).resolve().parent / "ms33558.json").read_text())["glyphs"]
LETTERS = set(GLYPHS)      # what the engine's own face draws, MS33558C's


class Face:
	# A flat face to put things on: its middle, the way across it to the pilot's right and the way up it. A place on it
	# is (across, up) from its middle, `out` toward the pilot
	def __init__(self, middle, across, up):
		self.middle, self.across = np.asarray(middle, float), np.asarray(across, float) / np.linalg.norm(across)
		up = np.asarray(up, float) - self.across * (np.asarray(up, float) @ self.across)
		self.up = up / np.linalg.norm(up)
		self.normal = np.cross(self.across, self.up)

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

	def of(self, p):
		# Where a place stands on the face: (across, up, out)
		d = np.asarray(p, float) - self.middle
		return np.stack([d @ self.across, d @ self.up, d @ self.normal], -1)


def fitted(corners):
	# The face through four corners, top left round to bottom left as the pilot sees them: (face, width, height)
	a, b, c, d = (np.asarray(p, float) for p in corners)
	face = Face((a + b + c + d) / 4, (b - a) + (c - d), (a - d) + (b - c))
	return face, (np.linalg.norm(b - a) + np.linalg.norm(c - d)) / 2, (np.linalg.norm(a - d) + np.linalg.norm(b - c)) / 2


# --- outlines -------------------------------------------------------------------
def rectangle(width, height, radius=0.0, steps=3):
	# A rectangle about its middle, its corners rounded, anticlockwise from its lower right
	if not radius:
		return np.array([(width / 2, -height / 2), (width / 2, height / 2), (-width / 2, height / 2), (-width / 2, -height / 2)], float)
	out = []
	for k, (x, y) in enumerate(((1, -1), (1, 1), (-1, 1), (-1, -1))):
		for a in np.radians(np.linspace(-90, 0, steps + 1) + 90 * k):
			out.append((x * (width / 2 - radius) + radius * np.cos(a), y * (height / 2 - radius) + radius * np.sin(a)))
	return np.array(out)


def circle(radius, columns=20, start=0.0):
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False) + start
	return np.stack([np.cos(a), np.sin(a)], 1) * radius


def inset(outline, by):
	# An outline that bulges everywhere, drawn in by a distance (out where it is negative)
	q = np.asarray(outline, float)
	area = np.sum(q[:, 0] * np.roll(q[:, 1], -1) - q[:, 1] * np.roll(q[:, 0], -1))
	edge = np.roll(q, -1, 0) - q
	inward = np.stack([-edge[:, 1], edge[:, 0]], 1) * np.sign(area) / np.maximum(np.linalg.norm(edge, axis=1), 1e-9)[:, None]
	before = np.roll(inward, 1, 0)
	turn = 1 + (inward * before).sum(1)
	return q + by * (inward + before) / np.maximum(turn, 0.3)[:, None]


def rounded(corners, radius, steps=3):
	# A shape's corners rounded, each by its own radius or one for all
	q = np.asarray(corners, float)
	radii = np.broadcast_to(np.asarray(radius, float), len(q))
	out = []
	for i in range(len(q)):
		a, b, c = q[i - 1], q[i], q[(i + 1) % len(q)]
		u, v = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b)
		half = np.arccos(np.clip(u @ v, -1, 1)) / 2
		if radii[i] <= 0 or half > np.pi / 2 - 0.02:
			out.append(b)
			continue
		reach = min(radii[i] / np.tan(half), np.linalg.norm(a - b) * 0.49, np.linalg.norm(c - b) * 0.49)
		for t in np.linspace(0, 1, steps + 1):
			out.append(b + u * reach * (1 - t) ** 2 + v * reach * t ** 2)
	return np.array(out)


def clipped(polygon, point, normal):
	# What of a polygon lies on the side of a line its normal points away from
	q, out = list(np.asarray(polygon, float)), []
	for i, a in enumerate(q):
		b = q[(i + 1) % len(q)]
		da, db = (a - point) @ normal, (b - point) @ normal
		if da <= 0:
			out.append(a)
		if (da < 0) != (db < 0) and da != db:
			out.append(a + (b - a) * da / (da - db))
	return np.array(out)


def star(outer, inner):
	# Two outlines about one middle, each given a point on every ray that meets a corner of either
	a, b = np.asarray(outer, float), np.asarray(inner, float)
	turn = np.unique(np.round(np.concatenate([np.arctan2(q[:, 1], q[:, 0]) for q in (a, b)]), 6))
	keep = np.concatenate([[True], np.diff(turn) > 2e-3])
	turn = turn[keep]

	def meet(q, t):
		d = np.array([np.cos(t), np.sin(t)])
		p, r = q, np.roll(q, -1, 0) - q
		cross = r[:, 0] * d[1] - r[:, 1] * d[0]
		with np.errstate(divide="ignore", invalid="ignore"):
			k = (p[:, 1] * d[0] - p[:, 0] * d[1]) / cross
			reach = ((p + r * k[:, None]) @ d)
		good = (np.abs(cross) > 1e-9) & (k >= -1e-6) & (k <= 1 + 1e-6) & (reach > 0)
		return d * reach[good].max()

	return np.array([meet(a, t) for t in turn]), np.array([meet(b, t) for t in turn])


# --- the model ------------------------------------------------------------------
class Model:
	# parts: {joint: Part}; joints: {name: its place, parent and motion}
	def __init__(self):
		self.parts, self.joints = {}, {}

	def part(self, node):
		return self.parts.setdefault(node, mesh.Part())

	def joint(self, name, at, parent=None, motion=None, axis=None, drive=None, keys=None, built=0.0):
		# A moving part's node: its hinge, the node it rides on and how it moves; `built` is the value of its drive it is drawn at
		if parent is not None and parent not in self.joints:
			raise ValueError(f"{name} rides on {parent}, which is no joint")
		self.joints[name] = {"at": np.asarray(at, float), "parent": parent}
		if motion:
			self.joints[name] |= {"motion": motion, "drive": drive, "keys": keys, "built": built} | ({"axis": np.asarray(axis, float) / np.linalg.norm(axis)} if axis is not None else {})
		return name

	def loft(self, node, name, rings, finish, **how):
		mesh.loft(self.part(node), name, rings, finish, **how)

	def cap(self, node, name, ring, finish, inside, **how):
		mesh.cap(self.part(node), name, ring, finish, inside, **how)

	def pair(self, node, name, rings, finish, inside=None, **how):
		# A starboard sheet and its mirror image on one part
		for side, word in ((1, "right"), (-1, "left")):
			p = np.asarray(rings, float) * [1, side, 1]
			self.loft(node, f"{name}.{word}", p, finish, inside=None if inside is None else np.asarray(inside, float) * [1, side, 1], **how)

	def tube(self, node, name, line, radius, finish, columns=12, ends=True, **how):
		# A round bar along a line of points; radius one or one a point
		p = np.asarray(line, float)
		r = np.broadcast_to(np.asarray(radius, float), len(p))
		way = np.gradient(p, axis=0)
		way /= np.linalg.norm(way, axis=1, keepdims=True)
		u = np.cross(way[0], np.eye(3)[np.argmin(np.abs(way[0]))])
		u /= np.linalg.norm(u)
		a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
		rings = []
		for i in range(len(p)):
			u = u - way[i] * (u @ way[i])
			u /= np.linalg.norm(u)
			rings.append(p[i] + r[i] * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * np.cross(way[i], u)))
		self.loft(node, name, rings, finish, closed=True, **how)
		if ends:
			for k, at, other in ((0, "a", 1), (-1, "b", -2)):
				self.cap(node, f"{name}.{at}", rings[k], finish, p[other], copy=how.get("copy", 0))

	def box(self, node, name, middle, half, finish, axes=None, bevel=0.0, **how):
		# A block about a place, its half sizes along axes (rows; the frame's by default), its long edges bevelled
		axes = np.eye(3) if axes is None else np.asarray(axes, float)
		a, b, c = half
		k = bevel
		out = [(b - k, -c), (b, -c + k), (b, c - k), (b - k, c), (-b + k, c), (-b, c - k), (-b, -c + k), (-b + k, -c)] if k else [(b, -c), (b, c), (-b, c), (-b, -c)]
		rings = [np.asarray(middle, float) + np.array([[s, y, z] for y, z in out]) @ axes for s in (-a, a)]
		self.loft(node, name, rings, finish, closed=True, smooth=False, **how)
		self.cap(node, f"{name}.a", rings[0], finish, middle)
		self.cap(node, f"{name}.b", rings[1], finish, middle)


class Pit(Model):
	# A cockpit: parts and joints as the exterior's, each control's way of being worked, and what the game draws on it.
	# grips: {joint: (middle, radius)}; legends: lettering and marks the game draws; screens: {name: four corners, top left
	# round}; soft: {name: (corners, joint)}, the keys with a small screen of their own; lamps; dials; mirrors; combiner
	def __init__(self):
		super().__init__()
		self.lit = "panel"      # the lighting group new lettering joins: the instrument panel's, or the consoles'
		self.controls, self.grips, self.legends, self.screens, self.soft, self.lamps, self.dials, self.mirrors, self.combiner = {}, {}, [], {}, {}, {}, {}, [], []

	def control(self, name, at, motion, axis, keys, parent=None, grip=None, drive=None, **kind):
		# A control's joint, drawn where its keys are 0. grip: (middle, radius) of what the hand works
		if name in self.joints:
			raise ValueError(f"two controls named {name}")
		self.joint(name, at, parent, motion, axis, drive or f"cockpit.{name}", keys)
		self.controls[name] = kind
		if grip:
			self.grips[name] = (np.asarray(grip[0], float), float(grip[1]))
		return name

	# solids on a face
	def solid(self, node, name, face, outline, low, high, finish, bevel=0.0, top=None, foot=False, smooth=False, middle=None):
		# An outline raised from the face: its sides from `low` to `high`, its upper edge bevelled, closed over
		q = np.asarray(outline, float)
		rows = [face.ring(q, low), face.ring(q, high - bevel)] + ([face.ring(inset(q, bevel), high)] if bevel else [])
		at = face.at(*q.mean(0), low - 1000 if high >= low else low + 1000)
		self.loft(node, name, np.array(rows), finish, closed=True, smooth=smooth)
		self.cap(node, f"{name}.top", rows[-1], top or finish, at, middle=None if middle is None else face.at(*middle, high))
		if foot:
			self.cap(node, f"{name}.foot", rows[0], finish, face.at(*q.mean(0), high))
		return rows[-1]

	def frame(self, node, name, face, outer, inner, low, high, finish, deep=None, bevel=0.0, lining=None):
		# A plate with an opening: outer and inner outlines of as many points, its top at `high`, its sides down to `low`
		# outside and to `deep` inside
		a, b = np.asarray(outer, float), np.asarray(inner, float)
		if len(a) != len(b):
			raise ValueError(f"{name}: its outlines have {len(a)} and {len(b)} points")
		inside = face.at(*b.mean(0), high - 1000)
		rows = [face.ring(a, low), face.ring(a, high - bevel)] + ([face.ring(inset(a, bevel), high)] if bevel else [])
		self.loft(node, f"{name}.side", np.array(rows), finish, closed=True, inside=face.at(*a.mean(0), (low + high) / 2), smooth=False)
		self.loft(node, name, np.array([rows[-1], face.ring(b, high)]), finish, closed=True, inside=inside, smooth=False)
		self.loft(node, f"{name}.lining", np.array([face.ring(b, high), face.ring(b, low if deep is None else deep)]), lining or finish, closed=True, inside=face.at(*b.mean(0), high), inward=True, smooth=False)

	def flat(self, node, name, face, outline, out, finish):
		self.cap(node, name, face.ring(outline, out), finish, face.at(*np.mean(outline, 0), out - 1000))

	def turned(self, node, name, face, u, v, profile, finish, columns=20, top=None, smooth=True):
		# A round thing standing on the face: profile [(radius, out), ...] from its foot, closed over
		rows = [face.ring(circle(max(r, 0.01), columns) + [u, v], o) for r, o in profile]
		self.loft(node, name, np.array(rows), finish, closed=True, inside=face.at(u, v, (profile[0][1] + profile[-1][1]) / 2), smooth=smooth)
		if profile[-1][0] > 0.05:
			self.cap(node, f"{name}.top", rows[-1], top or finish, face.at(u, v, profile[-1][1] - 1000))

	def hazard(self, node, name, face, outline, out, pitch=9.0, lean=35.0, first=0.0):
		# Yellow and black stripes laid over an outline that bulges everywhere
		q = np.asarray(outline, float)
		a = np.radians(lean)
		way = np.array([np.cos(a), np.sin(a)])
		at = q @ way
		k, lines = 0, np.arange(at.min() - pitch + first, at.max() + pitch, pitch / 2)
		for low, high in zip(lines[:-1], lines[1:]):
			strip = clipped(clipped(q, way * high, way), way * low, -way) if len(q) else q
			if len(strip) > 2 and abs(np.sum(strip[:, 0] * np.roll(strip[:, 1], -1) - strip[:, 1] * np.roll(strip[:, 0], -1))) > 0.4:
				self.flat(node, f"{name}.{k}", face, strip, out, "yellow" if k % 2 else "black")
			k += 1

	def screw(self, node, name, face, u, v, radius=3.2, finish="screw", proud=0.8):
		self.turned(node, name, face, u, v, [(radius, -0.2), (radius, proud * 0.5), (radius * 0.75, proud)], finish, 10)
		a = (hash_(name) % 180) * np.pi / 180
		for k in (0, np.pi / 2):
			d = np.array([np.cos(a + k), np.sin(a + k)])
			n = np.array([-d[1], d[0]])
			self.flat(node, f"{name}.slot.{int(k > 0)}", face, np.array([d * radius * 0.6 + n * 0.35, -d * radius * 0.6 + n * 0.35, -d * radius * 0.6 - n * 0.35, d * radius * 0.6 - n * 0.35]) + [u, v], proud + 0.06 + 0.04 * (k > 0), "black")

	def fastener(self, node, name, face, u, v, radius=4.6, finish="screw"):
		# A plate's quarter-turn stud: a broad slotted head lying low in a dark ring
		self.flat(node, f"{name}.ring", face, circle(radius * 1.16, 18) + [u, v], 0.05, "dark")
		self.turned(node, name, face, u, v, [(radius, -0.2), (radius, 0.35), (radius * 0.86, 0.75), (radius * 0.4, 0.95)], finish, 18)
		a = (hash_(name) * 2654435761 >> 7) % 180 * np.pi / 180      # each left at an angle of its own
		d = np.array([np.cos(a), np.sin(a)])
		n = np.array([-d[1], d[0]]) * 0.5
		self.flat(node, f"{name}.slot", face, np.array([d * radius * 0.8 + n, -d * radius * 0.8 + n, -d * radius * 0.8 - n, d * radius * 0.8 - n]) + [u, v], 1.0, "dark")

	# lettering
	def text(self, words, face, u, v, height=3.0, node=None, turn=0.0, group=None, lamp=None, colour=None, out=0.15):
		if set(words.upper()) - LETTERS:
			raise ValueError(f"legend {words!r}: the engine's face has no {sorted(set(words.upper()) - LETTERS)}")
		f = face.moved(u, v, out, turn)
		self.legends.append({"text": words, "at": f.middle, "right": f.across, "up": f.up, "height": height, "group": group or self.lit, "joint": node} | ({"lamp": lamp, "colour": colour} if lamp else {}))

	def painted(self, words, face, u, v, height, node="fixed", finish="black", out=0.1, bold=0.17):
		# Lettering painted dark on a light placard, which the game's own white lettering cannot be: flat strokes
		f = face.moved(u, v)
		glyphs = [GLYPHS[c] for c in words.upper()]
		x = -(sum(g["advance"] for g in glyphs) - glyphs[-1]["advance"] + glyphs[-1]["width"]) / 2
		for i, g in enumerate(glyphs):
			for j, line in enumerate(g["strokes"]):
				p = np.array([(x + a, b - 0.5) for a, b in line]) * height
				for k, (a, b) in enumerate(zip(p[:-1], p[1:])):
					way = (b - a) / max(np.linalg.norm(b - a), 1e-9)
					n = np.array([-way[1], way[0]]) * bold * height / 2
					a, b = a - way * bold * height * 0.3, b + way * bold * height * 0.3
					self.flat(node, f"painted.{words[:6]}.{i}.{j}", f, np.array([a - n, b - n, b + n, a + n]), out, finish)
			x += g["advance"]

	def mark(self, lines, face, height=3.0, node=None, group=None, out=0.15):
		# White lines on a panel: polylines of places on the face, drawn as wide as lettering of `height`
		self.legends.append({"text": "", "at": face.at(0, 0, out), "right": face.across, "up": face.up, "height": height, "group": group or self.lit, "joint": node, "strokes": [np.asarray(line, float) for line in lines]})

	# controls
	def key(self, name, face, u, v, size=17.0, tall=None, proud=3.0, finish="key", well="black", travel=1.6, lit=None, words=None, height=2.6, soft=False, rim=1.4, lamp=None, turn=0.0, round=False, ink=None, arrow=None):
		# A square push key in a dark well: words on it (painted, where `ink` names a finish), lit by a lamp of its own where `lit` names a colour, the words white where
		# the key wears that colour, on which they would not show; soft: its face
		# is a small screen the game writes on; arrow: one painted on it, degrees clockwise from up
		tall = tall or size
		f = face.moved(u, v, 0, turn)
		r = min(size, tall) * 0.12
		if round:      # or a round one in a pale ring
			self.frame("fixed", f"well.{name}", f, circle(size / 2 + rim, 28), circle(size / 2 + 0.35, 28), -0.5, 0.9, "metal", 0.2)
			self.flat("fixed", f"well.{name}.floor", f, circle(size / 2 + 0.4, 28), 0.25, "dark")
		elif rim:
			self.frame("fixed", f"well.{name}", f, rectangle(size + 2 * rim, tall + 2 * rim, r + rim), rectangle(size + 0.7, tall + 0.7, r), -0.5, 0.9, well, 0.2)
			self.flat("fixed", f"well.{name}.floor", f, rectangle(size + 0.9, tall + 0.9, r), 0.25, "dark")
		self.control(name, f.middle, "slide", f.normal, [[0, 0], [1, -travel]], momentary=True, grip=(f.at(0, 0, proud), np.hypot(size, tall) / 2 * 0.8))
		self.solid(name, f"key.{name}", f, circle(size / 2, 28) if round else rectangle(size, tall, r), -3.0, proud, finish, 0.9 if round else min(0.9, r * 0.65), "screen" if soft else None)      # a bevel as deep as the corner's radius leaves the top no corner
		corners = lambda k: [f.at(x * size * k / 2, y * tall * k / 2, proud) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
		if soft:
			self.soft[name] = (corners(0.8), name)
		if arrow is not None:
			self.painted("\u2191", f.moved(0, 0, 0, arrow), 0, 0, height, name, ink, proud + 0.1)
		if words:
			rows = words.split("\n")
			for i, row in enumerate(rows):
				v_ = ((len(rows) - 1) / 2 - i) * height * 1.45
				if ink:      # a white key's own dark lettering
					self.painted(row, f, 0, v_, height, name, ink, proud + 0.1)
				else:
					self.text(row, f, 0, v_, height, name, lamp=lamp or (name if lit else None), colour="white" if lit == finish else lit, out=proud + 0.1)
		if lit:
			self.lamps[lamp or name] = {"at": f.at(0, 0, proud), "normal": f.normal, "right": f.across, "up": f.up, "size": [size * 0.8, tall * 0.8], "colour": lit, "joint": name}
		return f

	def knob(self, name, face, u, v, radius=8.0, tall=13.0, finish="knob", sweep=270.0, points=None, rest=0, start=None, flutes=16, pointer=True, skirt=0.0, ring=None, endless=False, bar=False, beside=False):
		# A ribbed knob, or a pointed `bar` across a disc: smooth over `sweep` degrees, turning without stops, or stepping
		# through `points`, degrees clockwise from up. beside: held by its near edge, another knob standing on it
		f = face.moved(u, v)
		if points is not None and not min(points) <= 0 <= max(points):      # drawn where it rests, where none of its places is straight up
			f, points = face.moved(u, v, 0, points[rest]), [p - points[rest] for p in points]
		spin = lambda degrees: float(-np.radians(degrees))
		if endless:
			self.control(name, f.middle, "rotate", f.normal, [[0, 0.0], [1, spin(360)]], smooth=True, endless=True, grip=(f.at(0, 0, tall * 0.7), radius))
		elif points is None:
			start = -sweep / 2 if start is None else start
			self.control(name, f.middle, "rotate", f.normal, [[0, spin(start)], [1, spin(start + sweep)]], smooth=True, rest=rest or 0.6, grip=(f.at(0, 0, tall * 0.7), radius))
		else:
			self.control(name, f.middle, "rotate", f.normal, [[i, spin(p)] for i, p in enumerate(points)], positions=len(points), rest=rest, grip=(face.at(u, v - radius * 0.93, tall * 0.9) if beside else f.at(0, 0, tall * 0.7), radius * (0.4 if beside else 1)))
		if ring:
			self.turned("fixed", f"seat.{name}", f, 0, 0, [(ring, -0.5), (ring, 1.0), (ring - 0.8, 1.6)], "metal", 20)
		if bar:
			self.turned(name, f"knob.{name}.foot", f, 0, 0, [(radius * 0.98, 0.5), (radius, 1.0), (radius, 2.6), (radius * 0.92, 3.4)], finish, 28)
			q = np.array([(0.56, -0.86), (0.56, 0.42), (0.0, 1.04), (-0.56, 0.42), (-0.56, -0.86)]) * radius
			self.loft(name, f"knob.{name}", np.array([f.ring(q * k, out) for k, out in ((1.0, 3.0), (0.97, tall - 1.2), (0.86, tall))]), finish, closed=True, smooth=False)
			self.cap(name, f"knob.{name}.top", f.ring(q * 0.86, tall), finish, f.at(0, 0, 0))
			self.flat(name, f"knob.{name}.edge", f, rectangle(2.2, radius * 0.86) + [0, radius * 0.38], tall + 0.06, "ink")
			self.flat(name, f"knob.{name}.pointer", f, rectangle(1.1, radius * 0.8) + [0, radius * 0.38], tall + 0.14, "white")
			return f
		n = flutes * 4
		a = np.arange(n) * 2 * np.pi / n
		grip = 1 - 0.07 * (np.arange(n) % 4 >= 2)
		way = np.stack([np.cos(a), np.sin(a)], 1)
		rows = [f.ring(way * radius * (1 + skirt), 0.6), f.ring(way * radius * (1 + skirt), 2.0)] if skirt else []
		rows += [f.ring(way * radius * grip[:, None], 2.0 if skirt else 0.6), f.ring(way * radius * 0.96 * grip[:, None], tall - 1.6), f.ring(way * radius * 0.84, tall - 0.4), f.ring(way * radius * 0.74, tall)]
		self.loft(name, f"knob.{name}", np.array(rows), finish, closed=True, smooth=False)
		self.cap(name, f"knob.{name}.top", rows[-1], finish, f.at(0, 0, 0))
		if pointer:
			self.flat(name, f"knob.{name}.edge", f, rectangle(2.2, radius * 0.76) + [0, radius * 0.37], tall + 0.06, "ink")
			self.flat(name, f"knob.{name}.pointer", f, rectangle(1.1, radius * 0.7) + [0, radius * 0.37], tall + 0.14, "white")
			self.solid(name, f"knob.{name}.line", f, rectangle(1.1, 0.7) + [0, radius * 0.94], 3.0, tall - 1.8, "white")
		return f

	def toggle(self, name, face, u, v, points=(-1, 1), rest=0, throw=20.0, tall=20.0, radius=2.6, turn=0.0, shape="bat", finish="metal", springs=None, nut=5.5, cap=None, holds=None):
		# A lever switch: its positions as shares of its throw, from its lowest (or, turned, its left) to its highest.
		# shape: bat, paddle (flat), block (square head), lever (its tip a tab), tip (a metal stem with a coloured cap), wedge
		# (a broad pointed head), lobed (three balls in a row) or gooseneck (bent over to one side, a tab at its end)
		f = face.moved(u, v, 0, turn)
		self.turned("fixed", f"nut.{name}", f, 0, 0, [(nut, -0.5), (nut, 2.0), (nut * 0.86, 2.5), (nut * 0.74, 2.5), (nut * 0.70, 4.4), (nut * 0.52, 4.7)], "metal", 14, smooth=False)
		kind = {"positions": len(points), "rest": rest} | ({"springs": springs} if springs else {}) | ({"holds": holds} if holds else {})
		self.control(name, f.at(0, 0, 2.0), "rotate", -f.across, [[i, float(np.radians(p * throw))] for i, p in enumerate(points)], grip=(f.at(0, 0, tall * 0.8), max(radius * 2.2, 5.0)), **kind)
		up = Face(f.at(0, 0, 2.0), f.across, f.up)
		if shape == "bat":
			self.turned(name, f"toggle.{name}", up, 0, 0, [(radius * 0.62, 0), (radius * 0.62, tall * 0.35), (radius, tall * 0.8), (radius * 0.92, tall * 0.93), (radius * 0.5, tall)], finish, 12)
		elif shape == "tip":
			self.turned(name, f"toggle.{name}", up, 0, 0, [(radius * 0.8, 0), (radius * 0.95, tall * 0.62)], "metal", 12)
			self.turned(name, f"toggle.{name}.tip", up, 0, 0, [(radius * 0.95, tall * 0.58), (radius * 1.25, tall * 0.62), (radius * 1.25, tall * 0.95), (radius, tall)], cap or "yellow", 14)
		elif shape == "wedge":
			self.turned(name, f"toggle.{name}", up, 0, 0, [(radius * 0.8, 0), (radius * 0.8, tall * 0.4)], "metal", 10)
			q = np.array([(0.5, -0.42), (0.5, 0.16), (0.0, 0.58), (-0.5, 0.16), (-0.5, -0.42)]) * radius * 5.4
			rows = [up.ring(q * k, tall * t) for t, k in ((0.32, 0.8), (0.4, 0.96), (1.05, 1.0), (1.12, 0.9))]
			self.loft(name, f"toggle.{name}.head", np.array(rows), finish, closed=True, smooth=False)
			self.cap(name, f"toggle.{name}.head.top", rows[-1], finish, up.middle)
			self.cap(name, f"toggle.{name}.head.foot", rows[0], finish, up.at(0, 0, tall * 2))
		elif shape == "lobed":
			self.turned(name, f"toggle.{name}", up, 0, 0, [(radius * 0.8, 0), (radius * 0.8, tall * 0.6)], "metal", 10)
			ball, apart = radius * 1.35, radius * 2.0
			x = np.concatenate([np.linspace(-apart - ball * 0.985, -apart / 2, 10), np.linspace(-apart / 2, apart / 2, 11)[1:-1], np.linspace(apart / 2, apart + ball * 0.985, 10)])
			wide = np.sqrt(np.maximum(ball ** 2 - np.min([(x - k * apart) ** 2 for k in (-1, 0, 1)], 0), 0.02))
			t = np.linspace(0, 2 * np.pi, 16, endpoint=False)
			rows = np.array([up.at(a, np.cos(t) * r, tall * 0.62 + ball * 0.8 + np.sin(t) * r) for a, r in zip(x, wide)])
			self.loft(name, f"toggle.{name}.head", rows, finish, closed=True)
			for k, other in ((0, 1), (-1, -2)):
				self.cap(name, f"toggle.{name}.head.{k}", rows[k], finish, rows[other].mean(0))
		elif shape == "gooseneck":
			t = np.linspace(0, 1, 12)
			line = np.array([up.at(-radius * 5.0 * k ** 2.2, 0, tall * 0.8 * (1 - (1 - k) ** 2.2)) for k in t])
			self.tube(name, f"toggle.{name}", line, np.linspace(radius * 1.25, radius * 1.05, 12), finish, columns=14)
			tab = Face(up.at(-radius * 5.0, 0, tall * 0.8), up.across, up.up)
			self.solid(name, f"toggle.{name}.tab", tab, rectangle(radius * 3.0, radius * 3.6, radius * 0.8), -radius * 1.9, radius * 1.2, finish, 1.2, foot=True)
		else:
			self.turned(name, f"toggle.{name}", up, 0, 0, [(radius * 0.7, 0), (radius * 0.7, tall * 0.5)], "metal", 10)
			wide, deep = {"paddle": (radius * 3.4, radius * 1.1), "block": (radius * 2.6, radius * 2.6), "lever": (radius * 1.9, radius * 1.3)}[shape]
			rows = [up.ring(rectangle(wide * k, deep * k, deep * k * 0.3), tall * t) for t, k in ((0.42, 0.6), (0.55, 0.95), (0.9, 1.0), (1.0, 0.82))]
			self.loft(name, f"toggle.{name}.head", np.array(rows), cap or finish, closed=True, smooth=False)
			self.cap(name, f"toggle.{name}.head.top", rows[-1], cap or finish, up.middle)
			self.cap(name, f"toggle.{name}.head.foot", rows[0], cap or finish, up.at(0, 0, tall * 2))
		return f

	def guarded(self, name, face, u, v, wide, long, tall, turn=0.0, inner="toggle", lit=None, switch=None, **how):
		# A cover and what it holds: `name` is the switch or lit key under it, `name`_guard the cover; switch: how the one
		# under it differs from the usual, held where it rests
		switch = switch or {}
		f = face.moved(u, v, 0, turn)
		if inner == "toggle":
			self.toggle(name, f, 0, -long * 0.08, tall=min(tall - 3.5, 14), throw=16, nut=5, shape="bat", **({"rest": 0} | switch))
		else:
			self.key(name, f, 0, 0, size=min(wide, long) - 7, rim=0.8, proud=3, lit=lit or "red", words=None)
		self.guard(f"{name}_guard", f, 0, 0, wide, long, tall, holds={"drive": f"cockpit.{name}", "value": switch.get("rest", 0)}, **how)
		return f

	def guard(self, name, face, u, v, wide, long, tall, opening=95.0, turn=0.0, finish="yellow", stripes=True, holds=None, wall=1.4, tabs=None):
		# A cover hinged at its upper edge over a switch, striped yellow and black or plain; tabs: two colours of a flash down its face
		f = face.moved(u, v, 0, turn)
		hinge = f.at(0, long / 2, tall * 0.35)
		self.control(name, hinge, "rotate", -f.across, [[0, 0], [1, float(np.radians(opening))]], positions=2, rest=0, grip=(f.at(0, -long * 0.2, tall), wide * 0.6), **({"holds": holds} if holds else {}))
		q = rectangle(wide, long)
		low, high = 0.8, tall
		slope = [(wide / 2, -long / 2), (wide / 2, long / 2), (-wide / 2, long / 2), (-wide / 2, -long / 2)]
		rows = [f.ring(slope, low), f.ring(slope, high - 1.2), f.ring(inset(q, 1.2), high)]
		self.loft(name, f"guard.{name}", np.array(rows), finish, closed=True, smooth=False)
		self.cap(name, f"guard.{name}.top", rows[-1], finish, f.middle)
		inner = [f.ring(inset(q, wall), low), f.ring(inset(q, wall), high - wall)]
		self.loft(name, f"guard.{name}.inside", np.array(inner), "black", closed=True, inside=f.at(0, 0, high / 2), inward=True, smooth=False)
		self.cap(name, f"guard.{name}.inside.top", inner[1], "black", f.at(0, 0, high * 3))
		if stripes:
			self.hazard(name, f"guard.{name}.stripe", f, inset(q, 1.3), high + 0.1)
		if tabs:
			strip = wide * 0.42
			self.flat(name, f"guard.{name}.flash", f, rectangle(strip, long - 4) + [-wide * 0.2, 0], high + 0.1, tabs[1])
			for k in (-1, 1):
				self.flat(name, f"guard.{name}.flash.{k}", f, rectangle(strip - 3, long * 0.26) + [-wide * 0.2, k * long * 0.27], high + 0.2, tabs[0])
			self.flat(name, f"guard.{name}.flash.middle", f, rectangle(strip, long * 0.2) + [-wide * 0.2, 0], high + 0.2, "black")
		for x in (-1, 1):
			self.solid("fixed", f"guard.{name}.ear.{x}", f, rectangle(2.0, 6.0) + [x * (wide / 2 + 1.6), long / 2], -0.5, tall * 0.35 + 3, "metal", 0.4)
		return f

	def lamp(self, name, face, u, v, wide, tall, colour, node="fixed", proud=1.0, body="lens", outline=None):
		f = face.moved(u, v)
		self.solid(node, f"lens.{name}", f, rectangle(wide, tall, min(wide, tall) * 0.12) if outline is None else outline, -1.0, proud, body, min(0.5, proud * 0.4))
		self.lamps[name] = {"at": f.at(0, 0, proud), "normal": f.normal, "right": f.across, "up": f.up, "size": [wide * 0.92, tall * 0.92], "colour": colour, "joint": None if node == "fixed" else node}

	def window(self, name, face, u, v, wide, tall, deep=1.2, rim=1.6, finish="black", radius=0.8, screen=True, lift=0.0):
		# A small screen behind a rim that stands `deep` over it, the panel's own plate unbroken beneath
		f = face.moved(u, v, lift + deep + 0.25)
		self.frame("fixed", f"window.{name}", f, rectangle(wide + 2 * rim, tall + 2 * rim, radius + rim), rectangle(wide, tall, radius), -deep - 0.75, 0.3, finish, -deep - 0.1, 0.25)
		self.flat("fixed", f"window.{name}.glass", f, rectangle(wide + 0.2, tall + 0.2, radius), -deep, "screen")
		if screen:
			self.screens[name] = [f.at(x * wide / 2, y * tall / 2, -deep) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]

	def port(self, name, face, u, v, radius, finish="black", deep=1.4):
		# A round window: its rim a square plate, under whose corners the screen's own run
		f = face.moved(u, v, deep + 0.25)
		n = 32
		a = np.linspace(0, 2 * np.pi, n, endpoint=False) + np.pi / n
		way = np.stack([np.cos(a), np.sin(a)], 1)
		square = way / np.maximum(np.abs(way[:, :1]), np.abs(way[:, 1:])) * (radius + 2.2)
		self.frame("fixed", f"window.{name}", f, square, way * radius, -deep - 0.75, 0.3, finish, -deep - 0.1)
		self.flat("fixed", f"window.{name}.glass", f, rectangle(2 * radius + 0.4, 2 * radius + 0.4), -deep, "screen")
		self.screens[name] = [f.at(x * radius, y * radius, -deep) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]

	def dial(self, name, face, u, v, radius, rim=2.4, high=2.2, finish="black", ground="dial", deep=0.35):
		# A round instrument: a dark ring standing on the panel round a face the game draws
		f = face.moved(u, v)
		n = 40
		self.turned("fixed", f"dial.{name}", f, 0, 0, [(radius + rim, -0.5), (radius + rim, high * 0.6), (radius + rim * 0.75, high), (radius + rim * 0.2, high), (radius, high * 0.6), (radius, deep)], finish, n, top=ground, smooth=False)
		self.dials[name] = {"centre": f.at(0, 0, deep + 0.1), "normal": f.normal, "up": f.up, "radius": radius}
		return f

	def wheel(self, name, face, u, v, tall, wide, finish="knob", sweep=2.6):
		# A thumbwheel let into a panel's edge, its ribbed rim toward the hand
		f = face.moved(u, v)
		r = tall * 0.62
		own = Face(f.at(0, 0, -r * 0.42), f.up, f.normal)      # it looks along the panel's own way across
		self.control(name, own.middle, "rotate", own.normal, [[0, -sweep / 2], [1, sweep / 2]], smooth=True, rest=0.6, grip=(f.at(0, 0, r * 0.5), max(r * 0.6, 6)))
		n = 144
		a = np.arange(n) * 2 * np.pi / n
		way = np.stack([np.cos(a), np.sin(a)], 1)
		rim = way * r * (1 - 0.05 * (np.arange(n) % 4 >= 2))[:, None]
		rows = [own.ring(way * r * 0.93, -wide / 2), own.ring(rim, -wide / 2 + 0.7), own.ring(rim, wide / 2 - 0.7), own.ring(way * r * 0.93, wide / 2), own.ring(way * r * 0.72, wide / 2), own.ring(way * r * 0.66, wide / 2 - 1.4)]
		self.loft(name, f"wheel.{name}", np.array(rows), finish, closed=True, smooth=False)
		self.cap(name, f"wheel.{name}.a", rows[0], finish, own.at(0, 0, 100))
		self.cap(name, f"wheel.{name}.b", rows[-1], finish, own.at(0, 0, -100))

	def vent(self, name, face, u, v, radius=33.0, lugs=(45, 135, 225, 315), proud=9.0, tilt=0.0):
		# A round air vent: a ring on four lugs, closed by a louvred disc that turns in it
		f = face.moved(u, v)
		for k, a in enumerate(lugs):
			d = np.array([np.sin(np.radians(a)), np.cos(np.radians(a))])
			n = np.array([d[1], -d[0]])
			tip = [d * radius * 0.9 + n * 11, d * (radius + 6) + n * 7, d * (radius + 10.5) + n * 2.5, d * (radius + 10.5) - n * 2.5, d * (radius + 6) - n * 7, d * radius * 0.9 - n * 11]
			self.solid("fixed", f"vent.{name}.lug.{k}", f, tip, -0.5, 3.4, "black", 0.8)
			self.screw("fixed", f"vent.{name}.screw.{k}", f.moved(0, 0, 3.3), *(d * (radius + 4.0)), 3.0, "bronze")
		self.loft("fixed", f"vent.{name}.ring", np.array([f.ring(circle(r, 40), o) for r, o in ((radius + 1.5, -0.5), (radius + 1.5, proud * 0.6), (radius, proud), (radius - 3.0, proud), (radius - 4.0, proud * 0.6), (radius - 4.0, -14))]), "black", closed=True, inside=f.at(0, 0, proud / 2), smooth=False)
		self.control(name, f.at(0, 0, proud * 0.45), "rotate", f.normal, [[0, 0], [1, -1.6]], smooth=True, rest=0.0, grip=(f.at(0, 0, proud), radius * 0.6))
		disc = f.moved(0, 0, proud * 0.45)
		rows = [disc.ring(circle(r, 40), o) for r, o in ((radius - 4.4, -4), (radius - 4.4, 1.6), (radius - 6.0, 2.4), (radius - 7.5, 0.8), (radius * 0.55, 0.8), (radius * 0.55 - 1.2, 2.2), (radius * 0.55 - 2.4, 0.8))]
		self.loft(name, f"vent.{name}.disc", np.array(rows), "black", closed=True, inside=disc.at(0, 0, -200), smooth=False)
		self.cap(name, f"vent.{name}.disc.middle", rows[-1], "black", disc.at(0, 0, -200))
		for k in (-1, 0, 1):   # its louvres
			half = np.sqrt(max((radius * 0.55 - 3) ** 2 - (k * 7.5) ** 2, 1))
			self.solid(name, f"vent.{name}.louvre.{k}", disc, rectangle(2 * half, 2.4) + [0, k * 7.5], 0.6, 2.2, "black", 0.6)


class Inches:
	# The model taking places and sizes in inches, and another set of finishes' names: what lets a shape drawn for the
	# exterior (../pit.py) stand here as it stands there
	def __init__(self, model, finishes=None, node=None):
		self.model, self.finishes, self.node = model, finishes or {}, node

	def named(self, finish):
		return (lambda i, j: self.finishes.get(finish(i, j), finish(i, j))) if callable(finish) else self.finishes.get(finish, finish)

	def on(self, node):
		return self.node.get(node, node) if self.node else node

	@staticmethod
	def big(how):
		return {k: np.asarray(v, float) * I if k in ("inside", "middle") and v is not None else v for k, v in how.items()}

	def loft(self, node, name, rings, finish, **how):
		self.model.loft(self.on(node), name, np.asarray(rings, float) * I, self.named(finish), **self.big(how))

	def cap(self, node, name, ring, finish, inside, **how):
		self.model.cap(self.on(node), name, np.asarray(ring, float) * I, self.named(finish), np.asarray(inside, float) * I, **self.big(how))

	def tube(self, node, name, line, radius, finish, columns=12, ends=True, **how):
		self.model.tube(self.on(node), name, np.asarray(line, float) * I, np.asarray(radius, float) * I, self.named(finish), columns, ends, **how)

	def box(self, node, name, middle, half, finish, axes=None, bevel=0.0, **how):
		self.model.box(self.on(node), name, np.asarray(middle, float) * I, np.asarray(half, float) * I, self.named(finish), axes, bevel * I, **how)

	def joint(self, name, at, parent=None, motion=None, axis=None, drive=None, keys=None, **how):
		return self.model.joint(name, np.asarray(at, float) * I, parent, motion, axis, drive, keys, **how)


def hash_(text):
	# A steady number from a name
	out = 7
	for c in str(text):
		out = (out * 131 + ord(c)) % 1000003
	return out


def wall(m, node, name, corners, finish, toward, thick=0.0):
	# A flat panel through corners that bulge everywhere, facing a place; with a thickness, a slab behind it
	p = np.asarray(corners, float)
	m.cap(node, name, p, finish, p.mean(0) * 2 - np.asarray(toward, float))
	if thick:
		n = np.cross(p[1] - p[0], p[2] - p[0])
		n *= np.sign(n @ (np.asarray(toward, float) - p.mean(0))) / np.linalg.norm(n)
		back = p - n * thick
		m.loft(node, f"{name}.edge", np.array([p, back]), finish, closed=True, smooth=False)
		m.cap(node, f"{name}.back", back, finish, p.mean(0))
