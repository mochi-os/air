# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Su-57's missiles, each a model of its own, as patches (mesh.py) from the
# measurements in arms.json: metres aft of the nose, to starboard and up. Each
# is laid with its centre of gravity on the working frame's origin, so rig.py
# and build.py take it as they take the aircraft. Rest is flying: wings and fins
# open, controls straight. numpy alone.
import json
import math
from pathlib import Path

import numpy as np

import airframe as shape
import letters
import paint
from mesh import flat, grid, unit
from parts import Node
from sheets import LONGEST
from solids import lathe, plate, rod

SPEC = json.loads((Path(__file__).resolve().parent / "arms.json").read_text())
FACTS = shape.FACTS["missiles"]
CORNERS = (("upper_right", 45), ("lower_right", 135), ("lower_left", 225), ("upper_left", 315))   # the four fins' rolls, from the top toward starboard
COLUMNS = 48


class Missile:
	# One missile's faces, laid from its own numbers: v(name) reads arms.json
	def __init__(self, name):
		self.name, self.spec = name, SPEC[name]
		self.nodes, self.square = {"body": Node()}, "half" in self.spec
		self.body = self.nodes["body"].part
		self.folds = []   # each fold: where it starts, where it ends, and the way out along the fin
		self.gravity, self.cited = self.v("gravity"), FACTS["kh58ushk" if name == "kh58" else name]
		self.length = self.cited["length"]
		self.length = self.length["value"] * (0.001 if self.length["unit"] == "mm" else 1)

	def v(self, key):
		return self.spec[key]["value"]

	def laid(self, p):
		# Metres aft of the nose, to starboard and up, in the working frame
		return np.asarray(p, float) + [shape.ORIGIN[0] - self.gravity, shape.ORIGIN[1], shape.ORIGIN[2]]

	def polar(self, s, r, roll):
		# A place by its station, distance off the axis and roll from the top toward starboard, degrees
		s, r, t = np.broadcast_arrays(np.asarray(s, float), r, np.radians(roll))
		return self.laid(np.stack([s, r * np.sin(t), r * np.cos(t)], -1))

	def radius(self, s):
		profile = np.array(self.v("profile" if "profile" in self.spec else "deck"))   # a box's top, where it is not round
		return np.interp(s, profile[:, 0], profile[:, 1])

	def turned(self, name, profile, finish, columns=COLUMNS):
		self.body.add(name, lathe(self.laid([0, 0, 0]), [1.0, 0, 0], profile, columns), finish)

	def tube(self):
		# The body from its nose to its end, cut where its finish changes, and the nozzle in its base
		profile, bore = np.array(self.v("profile")), self.v("bore")
		cuts = [0.0, *[c[0] for c in self.spec["finishes"]["value"][1:]], profile[-1, 0]]
		for (_, finish), a, b in zip(self.spec["finishes"]["value"], cuts, cuts[1:]):
			inner = profile[(profile[:, 0] > a) & (profile[:, 0] < b)]
			run = np.concatenate([[[a, self.radius(a)]], inner, [[b, self.radius(b)]]]) if a > 0 else np.concatenate([profile[:1], inner, [[b, self.radius(b)]]])
			self.body.add("tube." + finish, self.shell(run), finish)
		self.body.add("lip", self.shell([profile[-1], bore[0]], inward=True), self.spec["finishes"]["value"][-1][1])
		self.body.add("bore", self.shell(bore, inward=True), "bore")

	def shell(self, run, inward=False):
		# A turned surface of one run, open at both ends: the solid it bounds, closed on the axis or on a cylinder
		# round it, without what closes it
		run, edge = np.asarray(run, float), 0.5 if inward else 0.0
		long = np.hypot(*np.diff(run, axis=0).T)   # no face longer than an island of the sheet may be
		run = np.concatenate([np.linspace(a, b, max(1, math.ceil(d / LONGEST)), endpoint=False) for a, b, d in zip(run, run[1:], long)] + [run[-1:]])
		solid = lathe(self.laid([0, 0, 0]), [1.0, 0, 0], np.concatenate([run, [[run[-1, 0], edge], [run[0, 0], edge]]]), COLUMNS)
		ends = [self.laid([s, 0, 0])[0] for s in run[[0, -1], 0]]
		off = lambda f: np.abs(np.hypot(f[:, 1] - shape.ORIGIN[1], f[:, 2] - shape.ORIGIN[2]) - edge)
		closes = lambda f: off(f).min() < 1e-6 and any(np.abs(f[:, 0] - e).max() < 1e-7 for e in ends) or inward and off(f).max() < 1e-6
		return [f for f in solid if not closes(f)]

	def blade(self, roll, plan, thick, wedge=0.03, shut=()):
		# A fin or a wing through the axis: its plan (root front, tip front, tip back, root back) as (station, radius),
		# a sharp section, flat between its two wedges. thick: (at the root, at the tip); wedge: how deep each is;
		# shut: which of its ends (0 the root, 1 the tip) lie shut against another's
		(a, ra), (b, rb), (c, rc), (d, rd) = plan
		side = np.array([0, math.cos(math.radians(roll)), -math.sin(math.radians(roll))])
		def ring(front, back, r0, r1, t):
			chord = back - front
			at = lambda x: self.polar(front + chord * x, r0 + (r1 - r0) * x, roll)
			w = min(0.35, wedge / max(chord, 1e-6))
			top = [at(0) + side * 0.0006, at(w) + side * t / 2, at(1 - w * 0.7) + side * t / 2, at(1) + side * 0.0006]
			low = [p - 2 * ((p - at(0)) @ side) * side for p in top]
			return np.array(top + low[::-1])
		one, two = ring(a, d, ra, rd, thick[0]), ring(b, c, rb, rc, thick[1])
		middle = (one.mean(0) + two.mean(0)) / 2
		faces = []
		for i in range(8):
			j = (i + 1) % 8
			q = np.array([one[i], one[j], two[j], two[i]])
			faces += flat(q[:3], q.mean(0) - middle) + flat(q[[0, 2, 3]], q.mean(0) - middle)
		away = unit(two.mean(0) - one.mean(0))
		return faces + ends(one, two, away, shut)

	def fins(self, name, plan, thick, finish, drive=None, pivot=None, wedge=0.03, shut=()):
		# Four of a kind; with a drive, each a joint about its own spindle, outward
		for side, roll in CORNERS:
			faces = self.blade(roll, plan, thick, wedge, shut)
			if drive:
				node = self.nodes[f"{name}_{side}"] = Node(self.polar(pivot, self.radius(pivot), roll), [0, math.sin(math.radians(roll)), math.cos(math.radians(roll))], drive=drive)
				node.part.add(name, faces, finish)
			else:
				self.body.add(f"{name}.{side}", faces, finish)

	def folding(self, name, plan, line, thick, finish, open_, drive=None, pivot=None, pod=None):
		# Four that fold at a line of one radius: the root as it is, or a joint of its own, and the panel outside it a joint
		# about that line, the upper pair turning down the sides and the lower pair under the belly
		(_, ra), (_, rb) = plan[:2]
		cut = lambda p, q: (p[0] + (q[0] - p[0]) * (line - p[1]) / (q[1] - p[1]), line)
		front, back = cut(plan[0], plan[1]), cut(plan[3], plan[2])
		t = thick[0] + (thick[1] - thick[0]) * (line - ra) / (rb - ra)
		self.fins(name, [plan[0], front, back, plan[3]], (thick[0], t), finish, drive, pivot, shut=(1,))
		for side, roll in CORNERS:
			right, upper = side.endswith("right"), side.startswith("upper")
			way = -1.0 if right else 1.0   # about a line running fore and aft: positive folds, whichever corner it is
			node = self.nodes[f"{name}_panel_{side}"] = Node(self.polar(front[0], line, roll), [way, 0, 0], parent=f"{name}_{side}" if drive else None, drive="fold", keys=[[0.0, 0.0], [1.0, open_[0 if upper else 1]]])
			self.folds.append((self.polar(front[0], line, roll), self.polar(back[0], line, roll), np.array([0, math.sin(math.radians(roll)), math.cos(math.radians(roll))])))
			node.part.add(name + ".panel", self.blade(roll, [front, plan[1], plan[2], back], (t, thick[1]), shut=(0,)), finish)   # shut on the root's own edge: a gap a millimetre wide flickers as dashes
			if pod:   # the hinge's barrel, on the side it folds toward
				out = np.array([0, math.cos(math.radians(roll)), -math.sin(math.radians(roll))]) * (1 if upper == right else -1)
				holder = self.nodes[f"{name}_{side}"].part if drive else self.body
				p, q = self.polar(pod[0], line, roll) + out * t * 0.3, self.polar(pod[1], line, roll) + out * t * 0.3
				e = unit(q - p) * pod[2] * 2.2
				holder.add(f"{name}.pod.{side}", lathe(p, q - p, [(0, 0), (0.004, pod[2] * 0.5), (np.linalg.norm(e), pod[2]), (np.linalg.norm(q - p) - np.linalg.norm(e), pod[2]), (np.linalg.norm(q - p) - 0.004, pod[2] * 0.5), (np.linalg.norm(q - p), 0)], 12), finish)

	def ridge(self, name, rows, finish="body", mirrored=False, columns=9):
		# A cover standing on the skin: rows of (station, roll from, roll to, height), its sides leaning in
		rows = np.array(rows, float)
		for sign in ((1, -1) if mirrored else (1,)):
			label = name + (".port" if sign < 0 else "")
			top, sides, foot = [], ([], []), 0.002
			for s, a, b, h in rows:
				r = float(self.radius(s))
				lean = math.degrees(min(h * 0.6, 0.02) / r)
				rolls = np.linspace(a + lean, b - lean, columns)
				top.append(self.polar(s, r + h, rolls * sign))
				sides[0].append(np.stack([self.polar(s, r - foot, a * sign), self.polar(s, r + h, (a + lean) * sign)]))
				sides[1].append(np.stack([self.polar(s, r - foot, b * sign), self.polar(s, r + h, (b - lean) * sign)]))
			top, sides = np.array(top), [np.array(q) for q in sides]
			inside = self.laid([rows[:, 0].mean(), 0, 0])
			middle = top.mean((0, 1))
			faces = grid(top, inside=inside)
			for q in sides:
				faces += grid(q, out=q.mean((0, 1)) - middle)
			for i, way in ((0, [-1, 0, 0]), (-1, [1, 0, 0])):
				if rows[i, 3] > 0.002:
					edge = np.concatenate([sides[0][i][:1], top[i], sides[1][i][:1]])
					foot_ = self.polar(rows[i, 0], self.radius(rows[i, 0]) - foot, np.linspace(rows[i, 1], rows[i, 2], columns) * sign)
					line = np.concatenate([edge[:1], top[i], edge[-1:]])
					low = np.concatenate([foot_[:1], foot_, foot_[-1:]])
					for k in range(len(line) - 1):
						q = np.array([line[k], line[k + 1], low[k + 1], low[k]])
						q = q[[np.linalg.norm(x - y) > 1e-7 for x, y in zip(q, np.roll(q, 1, 0))]]
						if len(q) > 2:
							faces += flat(q, way)
			self.body.add(label, faces, finish)

	def hooks(self, rows, finish, saddle=False):
		# Pairs of launch hooks on the top: rows of (station, length, half their spacing, height, width); saddle: on a plate across the skin
		for k, (s, long, apart, high, wide) in enumerate(rows):
			foot = math.sqrt(max(float(self.radius(s)) ** 2 - (apart + wide / 2) ** 2, 0)) - 0.004
			top = float(self.radius(s)) + high
			for side, m in (("right", 1), ("left", -1)):
				stem, head = wide * 0.45, min(0.008, high * 0.45)   # a stem, and the head that hangs in the rail turned outward
				self.body.add(f"hook{k}.stem.{side}", plate([(s - long / 2, foot), (s + long / 2, foot), (s + long / 2 - 0.004, top - head), (s - long / 2 + 0.004, top - head)], self.laid([0, m * (apart - stem / 2), 0]), [1.0, 0, 0], [0, 0, 1.0], stem, 0.0008), finish)
				self.body.add(f"hook{k}.head.{side}", plate([(s - long / 2 + 0.004, top - head), (s + long / 2 - 0.004, top - head), (s + long / 2 - 0.007, top), (s - long / 2 + 0.007, top)], self.laid([0, m * apart, 0]), [1.0, 0, 0], [0, 0, 1.0], wide, 0.0008), finish)
			if saddle:
				self.ridge(f"hook{k}.saddle", [(s - long / 2, -math.degrees((apart + wide) / self.radius(s)), math.degrees((apart + wide) / self.radius(s)), 0.003), (s + long / 2, -math.degrees((apart + wide) / self.radius(s)), math.degrees((apart + wide) / self.radius(s)), 0.003)], finish)

	def stadium(self, name, s0, s1, half, height, roll, finish):
		# A long cover with round ends, standing on the skin at a roll
		n = 9
		turn = np.linspace(-math.pi / 2, math.pi / 2, n)
		ring = [(s1 - half + half * math.cos(t), half * math.sin(t)) for t in turn] + [(s0 + half - half * math.cos(t), -half * math.sin(t)) for t in turn]
		t = math.radians(roll)
		r = float(self.radius((s0 + s1) / 2))
		low = r * math.cos(half / r) - 0.002
		high = r + height
		self.body.add(name, plate(ring, self.laid([0, math.sin(t) * (low + high) / 2, math.cos(t) * (low + high) / 2]), [1.0, 0, 0], [0, math.cos(t), -math.sin(t)], high - low, 0.004), finish)

	def document(self, rig):
		# Its points file
		return {"frame": {"origin": {"station": self.gravity, "about": "on the axis at the centre of gravity; stations are metres aft of the nose's tip"}}, "joints": {name: rig.entries[name] for name in sorted(rig.entries)}, "points": self.points()}

	def points(self):
		# What the engine needs of it, in its own axes
		top = lambda s: [s, 0.0, float(self.radius(s))]
		ahead = lambda p: [round(float(v), 5) + 0.0 for v in (self.gravity - p[0], p[2], p[1])]
		hooks = [q[0] for q in self.v("hooks")]
		size = self.cited.get("diameter") or self.cited["width"]
		return {"length": round(self.length, 4), "diameter": round(size["value"] * (0.001 if size["unit"] == "mm" else 1), 4), "nose": ahead([0, 0, 0]), "exit": ahead([self.length if self.name != "r74m2" else self.v("exit"), 0, 0]), "gravity": [0.0, 0.0, 0.0], "mount": ahead(top(hooks[0])), "lugs": [ahead(top(s)) for s in hooks]}


def r77m():
	m = Missile("r77m")
	m.tube()
	m.fins("wing", m.v("wing"), m.v("wing_thickness"), "body", wedge=0.014)
	m.fins("fin", m.v("fin"), m.v("fin_thickness"), "fin", "control", m.v("spindle"), wedge=0.014)
	for side, roll in CORNERS:   # each control's spindle, a boss half sunk in the skin
		p = m.polar(m.v("spindle"), 0.088, roll)
		m.body.add(f"boss.{side}", rod(p, m.polar(m.v("spindle"), 0.1035, roll), 0.017, 0.014, 16, 0.001), "metal")
	m.hooks(m.v("hooks"), "metal", True)
	m.stadium("cover", *m.v("cover"), 0.0, "body")
	m.ridge("conduit", m.v("conduit"))
	return m


def r74m2():
	m = Missile("r74m2")
	m.tube()
	m.fins("strake", m.v("strake"), m.v("strake_thickness"), "body")
	m.fins("canard", m.v("canard"), m.v("canard_thickness"), "body", "control", m.v("spindle"))
	m.fins("wing", m.v("wing"), m.v("wing_thickness"), "body")
	for side, roll in CORNERS:   # what holds each wing on, and its aileron's hinge
		t = math.radians(roll)
		out, across = np.array([0, math.sin(t), math.cos(t)]), np.array([0, math.cos(t), -math.sin(t)])
		for k, (s, long, high, thick) in enumerate(m.v("brackets")):
			low = float(m.radius(s)) - 0.004
			m.body.add(f"bracket{k}.{side}", plate([(s - long / 2, low), (s + long / 2, low), (s + long / 2 - 0.003, low + high), (s - long / 2 + 0.003, low + high)], m.laid([0, 0, 0]), [1.0, 0, 0], out, thick, 0.002), "body")
	m.hooks(m.v("hooks"), "black")
	m.ridge("cover", m.v("cover"), mirrored=True)
	inner, exit_ = m.v("nozzle"), m.v("exit")
	m.turned("nozzle", [(inner[0], inner[1]), (exit_ - 0.02, inner[2]), (exit_, inner[2]), (exit_, inner[3]), (exit_ - 0.05, inner[3] * 0.8), (exit_ - 0.09, 0.0), (inner[0], 0.0)], "metal", 32)
	m.turned("throat", [(exit_ - 0.049, inner[3] * 0.79), (exit_ - 0.0485, 0.0), (exit_ - 0.05, 0.0)], "bore", 32)
	for side, roll in CORNERS:   # the vanes that turn the jet, each on an arm from the body's end
		t = math.radians(roll)
		out, across = np.array([0, math.sin(t), math.cos(t)]), np.array([0, math.cos(t), -math.sin(t)])
		vane, arm = m.v("vane"), m.v("arm")
		m.body.add(f"vane.{side}", plate([(vane[0], -vane[2]), (vane[1], -vane[2] * 0.8), (vane[1], vane[2] * 0.8), (vane[0], vane[2])], m.laid([0, 0, 0]) + out * (inner[2] + vane[3] / 2), [1.0, 0, 0], across, vane[3], 0.002), "metal")
		for w in (-1, 1):
			turned = roll + w * arm[2]
			m.body.add(f"arm.{side}.{w}", rod(m.polar(arm[0], arm[1], turned), m.polar(vane[0] + 0.012, inner[2] + vane[3] * 0.5, roll + w * arm[3]), 0.0085, 0.007, 8), "metal")
	return m


def kh58():
	m = Missile("kh58")
	m.tube()
	m.folding("wing", m.v("wing"), m.v("wing_fold"), m.v("wing_thickness"), "body", m.v("wing_turn"), pod=m.v("wing_pod"))
	m.folding("fin", m.v("fin"), m.v("fin_fold"), m.v("fin_thickness"), "body", m.v("fin_turn"), "control", m.v("spindle"), pod=m.v("fin_pod"))
	m.hooks(m.v("hooks"), "metal")
	m.ridge("strake", m.v("strake"), mirrored=True)
	m.ridge("connector", m.v("connector"))
	m.stadium("cap", *m.v("cap"), 0.0, "body")
	return m


def rounded(half, top, low, radius, crown=None, n=6):
	# The box's section as its four sides and four corners, each its own run of (offset, height), from the top's port end round by starboard
	# crown: the upper corners' own radius
	r, c = (max(min(q, half * 0.98, (top - low) * 0.49), 1e-4) for q in (radius, radius if crown is None else crown))
	turn = np.linspace(0, math.pi / 2, n)
	arc = lambda y, z, a, r: np.stack([y + r * np.sin(a + turn), z + r * np.cos(a + turn)], -1)
	corners = [arc(half - c, top - c, 0, c), arc(half - r, low + r, math.pi / 2, r), arc(-half + r, low + r, math.pi, r), arc(-half + c, top - c, 1.5 * math.pi, c)]
	run = lambda p, q: p + (q - p) * np.linspace(0, 1, 5)[:, None]
	return [run(corners[3][-1], corners[0][0]), corners[0], run(corners[0][-1], corners[1][0]), corners[1], run(corners[1][-1], corners[2][0]), corners[2], run(corners[2][-1], corners[3][0]), corners[3]]


def kh69():
	m = Missile("kh69")
	nose = m.v("nose")
	reach = lambda s, a, p: 1 - np.clip(1 - np.asarray(s, float) / a, 0, 1) ** p
	half_, tail = m.v("half"), np.array(m.v("tail"))
	deck = np.array(m.v("deck"))

	def section(s):
		half = (nose["blunt"] + (half_ - nose["blunt"]) * reach(s, *nose["side"])) * np.interp(s, tail[:, 0], tail[:, 1])
		top = nose["edge"][1] + (np.interp(s, deck[:, 0], deck[:, 1]) - nose["edge"][1]) * reach(s, *nose["top"])
		low = nose["edge"][0] + (-half_ - nose["edge"][0]) * reach(s, *nose["belly"])
		low = low * np.interp(s, tail[:, 0], tail[:, 1])
		return rounded(half, top, low, m.v("corner") * float(np.clip((s - 0.2) / 0.35, 0.0, 1.0)))

	def skin(name, stations):
		rings = [section(s) for s in stations]
		for k in range(8):
			p = np.array([[m.laid([s, y, z]) for y, z in r[k]] for s, r in zip(stations, rings)])
			out = {0: [0, 0, 1], 2: [0, 1, 0], 4: [0, 0, -1], 6: [0, -1, 0]}.get(k, [0, [0, 1, 0, 1, 0, -1, 0, -1][k], [0, 1, 0, -1, 0, -1, 0, 1][k]])
			faces = grid(p, out=out)
			m.body.add(f"{name}.{k}", faces, "body")
		return [np.concatenate(r) for r in (rings[0], rings[-1])]

	def wall(s, big, small, way):
		# The step between two sections of one ring each
		lay = lambda q: m.laid(np.concatenate([np.full((len(q), 1), s), q], 1))
		a, b = lay(big), lay(small)
		faces = []
		for i in range(len(a)):
			j = (i + 1) % len(a)
			q = np.array([a[i], a[j], b[j], b[i]])
			q = q[[np.linalg.norm(x - y) > 1e-7 for x, y in zip(q, np.roll(q, 1, 0))]]
			if len(q) > 2 and np.linalg.norm(np.cross(q[1:-1] - q[0], q[2:] - q[0]).sum(0)) > 1e-9:
				faces += flat(q, way)
		return faces

	slot = m.v("slot")
	ahead = np.concatenate([[0.0, 0.004, 0.012, 0.025], np.linspace(0.045, 0.6, 24), np.linspace(0.65, slot[0], 24)])
	front = skin("fore", ahead)
	tip = m.laid(np.concatenate([np.zeros((len(front[0]), 1)), front[0]], 1))
	m.body.add("tip", sum((flat(np.array([tip.mean(0), a, b]), [-1, 0, 0]) for a, b in zip(tip, np.roll(tip, -1, 0)) if np.linalg.norm(a - b) > 1e-7), []), "body")
	base = section
	low = slot[2]

	def lowered(s):
		runs = base(s)
		half = max(abs(r[:, 0]).max() for r in runs)
		return rounded(half, low, min(r[:, 1].min() for r in runs), m.v("corner"), 0.012)
	section = lowered
	middle = skin("slot", np.linspace(slot[0], slot[1], 14))
	section = base
	back = skin("aft", np.concatenate([np.linspace(slot[1], 3.8, 10), np.linspace(3.84, m.length, 12)]))
	m.body.add("step.fore", wall(slot[0], front[1], middle[0], [1, 0, 0]), "body")
	m.body.add("step.aft", wall(slot[1], back[0], middle[1], [-1, 0, 0]), "body")
	bore = m.v("bore")   # the tail: a flat base with the engine's round pipe in it
	ring = back[1]
	turn = np.arctan2(ring[:, 0], ring[:, 1] - bore["height"])
	pipe = np.stack([bore["radius"] * np.sin(turn), bore["height"] + bore["radius"] * np.cos(turn)], -1)
	m.body.add("base", wall(m.length, ring, pipe, [1, 0, 0]), "body")
	n = 32
	circle = np.stack([np.sin(np.linspace(0, 2 * math.pi, n, endpoint=False)), np.cos(np.linspace(0, 2 * math.pi, n, endpoint=False))], -1) * bore["radius"]
	hole = lambda s, k: m.laid(np.concatenate([np.full((n, 1), s), circle * k + [0, bore["height"]]], 1))
	m.body.add("bore", inward(np.stack([hole(m.length, 1.0), hole(m.length - 0.05, 0.96), hole(m.length - 0.3, 0.9)])), "bore")
	deep = hole(m.length - 0.3, 0.9)
	m.body.add("bore.end", sum((flat(np.array([deep.mean(0), a, b]), [1, 0, 0]) for a, b in zip(deep, np.roll(deep, -1, 0))), []), "bore")

	wing = m.v("wing")
	for side, sign in (("right", 1), ("left", -1)):   # the wings lie folded aft one over the other in the slot
		pivot = m.laid([wing["pivot"][0], sign * wing["pivot"][1], wing["height"][0 if sign > 0 else 1]])
		node = m.nodes[f"wing_main_{side}"] = Node(pivot, [0, 0, -float(sign)], drive="fold", keys=[[0.0, 0.0], [1.0, math.radians(wing["turn"])]])
		node.part.add("wing", foil(m, wing, sign, pivot), "body")
	fin = m.v("fin")
	for side, roll in CORNERS:
		y, z = (1 if side.endswith("right") else -1), (1 if side.startswith("upper") else -1)
		root, tip = np.array(fin["root"]) * [1, y, z], np.array(fin["tip"]) * [1, y, z]
		out = unit((tip - root) * [0, 1, 1])
		node = m.nodes[f"fin_{side}"] = Node(m.laid([fin["spindle"], root[1], root[2]]), out, drive="control")
		foot = fin["foot"]
		base_ = root + [0, *(out[1:] * foot)]
		node.part.add("fin.foot", surface(m, root - [0, *(out[1:] * 0.006)], base_, fin["root_chord"], fin["root_chord"], fin["thickness"][0], fin["thickness"][0], shut=(1,)), "body")
		panel = m.nodes[f"fin_panel_{side}"] = Node(m.laid([fin["spindle"], base_[1], base_[2]]), [1.0, 0, 0], parent=f"fin_{side}", drive="fold", keys=[[0.0, 0.0], [1.0, math.radians(fin["turn"][0 if y == z else 1])]])   # all one way round, each onto a face of the box to itself
		m.folds.append((*(m.laid([s, base_[1], base_[2]]) for s in fin["root_chord"]), out))
		panel.part.add("fin.panel", surface(m, base_, tip, fin["root_chord"], fin["tip_chord"], fin["thickness"][0], fin["thickness"][1], shut=(0,)), "body")
	for k, (s, long, apart, high, wide) in enumerate(m.v("hooks")):
		top = float(np.interp(s, deck[:, 0], deck[:, 1]))
		for side, sign in (("right", 1), ("left", -1)):
			m.body.add(f"hook{k}.{side}", plate([(s - long / 2, top - 0.004), (s + long / 2, top - 0.004), (s + long / 2 - 0.006, top + high), (s - long / 2 + 0.006, top + high)], m.laid([0, sign * apart, 0]), [1.0, 0, 0], [0, 0, 1.0], wide, 0.002), "metal")
	return m


def inward(rings):
	# A pipe's inside
	faces = grid(rings, inside=rings.mean((0, 1)), closed=True)
	flip = np.array([1, 1, 1, -1, -1, -1, 1, 1.0])
	return [f[::-1] * flip for f in faces]


def surface(m, root, tip, root_chord, tip_chord, thick, thin, shut=()):
	# A flat surface from one line to another, each at its own (front, back) stations: a sharp section, wedges fore and aft
	out = unit((tip - root) * [0, 1, 1])
	side = np.array([0, -out[2], out[1]])
	def ring(at, chord, t):
		w = min(0.35, 0.03 / (chord[1] - chord[0]))
		p = lambda x: m.laid([chord[0] + (chord[1] - chord[0]) * x, at[1], at[2]])
		top = [p(0) + side * 0.0006, p(w) + side * t / 2, p(1 - w) + side * t / 2, p(1) + side * 0.0006]
		return np.array(top + [q - 2 * ((q - p(0)) @ side) * side for q in top][::-1])
	return hexagonal(ring(root, root_chord, thick), ring(tip, tip_chord, thin), shut)


def ends(one, two, away, shut=()):
	# The two ends of a blade of eight corners a ring. One that lies shut against another's stands back from it, and inside its own
	# skin: where such a face reaches the skin's edge it shows through as dashes along the fold
	faces = []
	for k, (r, other, way) in enumerate(((one, two, -away), (two, one, away))):
		if k in shut:
			r = r + (other - r) * 0.002 / np.linalg.norm(away)      # each corner along its own edge, which may be swept
			middle = (r + r[::-1]) / 2
			half, chord = r - middle, unit(middle[3] - middle[0])
			thin = np.linalg.norm(half, axis=1, keepdims=True)
			r = middle + half * np.maximum(1 - 0.001 / thin, 0.25) + 0.001 * chord * np.array([1, 0, 0, -1, -1, 0, 0, 1.0])[:, None]
		for i in range(3):
			faces += flat(r[[i, i + 1, 6 - i, 7 - i]], way)
	return faces


def hexagonal(one, two, shut=()):
	middle, faces = (one.mean(0) + two.mean(0)) / 2, []
	for i in range(8):
		j = (i + 1) % 8
		q = np.array([one[i], one[j], two[j], two[i]])
		faces += flat(q[:3], q.mean(0) - middle) + flat(q[[0, 2, 3]], q.mean(0) - middle)
	return faces + ends(one, two, two.mean(0) - one.mean(0), shut)


def foil(m, wing, sign, pivot):
	# A long wing with a round nosed section, from beside its pivot to its tip, open
	rows = []
	x = np.concatenate([0.5 * (1 - np.cos(np.linspace(0, math.pi, 13)))])
	half = lambda x: 2.97 * np.sqrt(x) - 1.26 * x - 3.52 * x**2 + 2.84 * x**3 - 1.02 * x**4
	for y, front, back, t in wing["sections"]:
		top = np.stack([front + (back - front) * x, np.full(len(x), y * sign), t / 2 * half(x)], -1)
		low = top[::-1][1:-1] * [1, 1, -1]
		rows.append(np.concatenate([top, low]) + [0, 0, 0])
	rows = np.array(rows) + [0, 0, wing["height"][0 if sign > 0 else 1]]
	p = np.array([[m.laid(q) for q in r] for r in rows])
	faces = grid(p, inside=p.mean((0, 1)), closed=True)
	for r, way in ((p[0], [0, -sign, 0]), (p[-1], [0, sign, 0])):
		n = len(x)
		for i in range(n - 1):
			a, b = i, i + 1
			c, d = (-(i + 1)) % len(r), (-i) % len(r)
			q = r[[a, b, c, d]]
			q = q[[np.linalg.norm(u - v) > 1e-7 for u, v in zip(q, np.roll(q, 1, 0))]]
			if len(q) > 2:
				faces += flat(q, way)
	return faces


BUILD = {"r77m": r77m, "r74m2": r74m2, "kh58": kh58, "kh69": kh69}


def build(name):
	# (its nodes, the missile)
	m = BUILD[name]()
	return m.nodes, m


# --- paint ------------------------------------------------------------------------
class Paint:
	# Colours a missile's sheet by place, as build.py asks a worker to: joints, bands, screws and stencils on the
	# body's own finishes, light wear on all
	encoded = staticmethod(paint.encoded)

	def __init__(self, missile, texel=0.001):
		self.m, self.texel, self.marks = missile, texel, missile.spec["marks"]["value"]
		self.colours = missile.spec["colours"]["value"]

	def fitting(self, p, finish):
		base, rough, metal = self.colours[finish]
		colour = np.broadcast_to(np.array(base), (len(p), 3)).astype(np.float32)
		cloud, fine = paint.noise(p * 7, 11), paint.noise(p * 60, 12)
		tone, sheen = 1 + 0.03 * cloud + 0.02 * fine, rough + 0.04 * cloud
		if finish in ("body", "radome", "nose", "seeker"):
			q = p - self.m.laid([0, 0, 0])
			dark, ink = self.drawn(q)
			tone = tone * (1 - np.maximum(dark, self.shut(p)))
			colour = colour * (1 - ink[:, None]) + np.array([0.02, 0.02, 0.022], np.float32) * ink[:, None]
		if finish == "bore":
			tone = tone * np.clip(1 + 0.4 * paint.noise(p * 25, 13), 0.4, 1.4)
		return colour * tone[:, None].astype(np.float32), np.stack([np.clip(sheen, 0.05, 1), np.full(len(p), metal)], -1).astype(np.float32)

	def drawn(self, q):
		# (how far a joint or a screw darkens, how far a mark's ink covers) at places given from the nose
		s, y, z = q.T
		square = self.m.square
		if square:   # a box: round its section by the side faced, from the top's middle toward starboard
			half = self.m.v("half")
			side = (np.abs(y) > np.abs(z) * 1.0)
			round_ = np.where(side, np.sign(y) * (2 * half - z), np.where(z > 0, y, np.sign(y + 1e-9) * (4 * half - np.abs(y))))
		else:
			r = np.maximum(self.m.radius(s), 0.02)
			round_ = np.arctan2(y, z) * r
		on = np.ones(len(s), bool) if square else np.hypot(y, z) < self.m.radius(s) + 0.022
		for name in ("wing", "fin"):   # what is drawn on the body ends at the foot of a fin that folds
			if not square and f"{name}_fold" in self.m.spec:
				plan, turns = self.m.v(name), np.radians([roll for _, roll in CORNERS])
				beside = np.abs(np.outer(y, np.cos(turns)) - np.outer(z, np.sin(turns))).min(1)
				on &= ~((s > plan[0][0]) & (s < plan[3][0]) & (np.hypot(y, z) > self.m.radius(s) + 0.002) & (beside < self.m.v(f"{name}_thickness")[0] / 2 + 0.001))
		t = self.texel
		cover = lambda d, w: np.clip((w / 2 + t / 2 - d) / t, 0, 1) * min(1.0, w / t)
		dark, ink = np.zeros(len(s)), np.zeros(len(s))
		for at in self.marks.get("joints", []):
			dark = np.maximum(dark, 0.6 * cover(np.abs(s - at), 0.0012) * on)
		for at, wide in self.marks.get("bands", []):
			ink = np.maximum(ink, cover(np.abs(s - at), wide) * on)
		for corners in self.marks.get("windows", []):   # a dark pane let into the top, by its corners (station, offset)
			c = np.array(corners)
			e = np.roll(c, -1, 0) - c
			n = np.stack([e[:, 1], -e[:, 0]], -1) / np.linalg.norm(e, axis=1, keepdims=True)
			n = n if ((c.mean(0) - c) * n).sum(1).max() < 0 else -n
			ink = np.maximum(ink, 0.6 * np.clip(0.5 - (np.stack([s, y], -1) @ n.T - (c * n).sum(1)).max(1) / t, 0, 1) * (z > 0))
		for a, b, c, d in self.marks.get("fins", []):   # lines on the fins and wings, station and distance off the axis at each end
			out, way = np.hypot(y, z), np.array([c - a, d - b])
			k = np.clip(((s - a) * way[0] + (out - b) * way[1]) / (way @ way), 0, 1)
			dark = np.maximum(dark, 0.6 * cover(np.hypot(s - a - k * way[0], out - b - k * way[1]), 0.002) * ~on)
		place = lambda at, roll: (s - at, round_ - (roll if square else math.radians(roll) * float(self.m.radius(at))))
		for a, b, roll, tall in self.marks.get("panels", []):   # an access panel's edge and its screws
			for m in (1, -1):
				u, v = place((a + b) / 2, roll * m)
				du, dv = np.abs(u) - (b - a) / 2, np.abs(v) - tall / 2
				edge = np.where((du > 0) & (dv > 0), np.hypot(du, dv), np.maximum(du, dv))
				dark = np.maximum(dark, 0.55 * cover(np.abs(edge), 0.0012) * on)
				for x in np.linspace(-1, 1, max(2, int((b - a) / 0.09) + 1)):
					for w in np.linspace(-1, 1, max(2, int(tall / 0.09) + 1)):
						if max(abs(x), abs(w)) > 0.999:
							d = np.hypot(u - x * ((b - a) / 2 - 0.012), v - w * (tall / 2 - 0.012))
							dark = np.maximum(dark, 0.5 * cover(np.abs(d - 0.004), 0.0014) * on)
		for at, roll, size in self.marks.get("circles", []):
			for m in (1, -1):
				u, v = place(at, roll * m)
				ink = np.maximum(ink, cover(np.abs(np.hypot(u, v) - size), size * 0.28) * on)
		for at, roll, tall, text in self.marks.get("texts", []):
			long = letters.long(text) * tall
			for m in (1, -1):   # upright with the top up, reading from the nose to port and to the nose to starboard
				u, v = place(at, roll * m)
				x, up = (u if m < 0 else -u) + long / 2, (v if m < 0 else -v) + tall / 2
				near = np.flatnonzero((x > -0.01) & (x < long + 0.01) & (up > -0.3 * tall) & (up < 1.3 * tall) & on)
				if len(near):
					a, b, best = x[near] / tall, up[near] / tall, np.full(len(near), 9.0)
					for line in letters.lines(text):
						for (x0, y0), (x1, y1) in zip(line, line[1:]):
							dx, dy = x1 - x0, y1 - y0
							k = np.clip(((a - x0) * dx + (b - y0) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
							best = np.minimum(best, np.hypot(a - x0 - dx * k, b - y0 - dy * k))
					ink[near] = np.maximum(ink[near], cover(best * tall, 0.13 * tall))
		return dark, ink * 0.92

	def shut(self, p):
		# How far the seams where the fins and wings fold darken: a line along each on both sides of it
		dark = np.zeros(len(p))
		for a, b, out in self.m.folds:
			way, off = unit(b - a), p - a
			along = off @ way
			near = (along > -0.001) & (along < np.linalg.norm(b - a) + 0.001) & (np.abs(off @ np.cross(way, out)) < 0.02)
			dark = np.maximum(dark, 0.6 * np.clip((0.001 + self.texel / 2 - np.abs(off @ out)) / self.texel, 0, 1) * min(1.0, 0.002 / self.texel) * near)
		return dark
