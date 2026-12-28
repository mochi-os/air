# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's undercarriage (exterior.py's Model), all three legs swinging forward and up: legs, oleos, torque links, braces,
# jacks, wheels, lamps, and the doors with the wells they shut. Drawn as it stands on the ground and rested stowed (rig.py):
# `gear.nose` and `gear.main` run 0 stowed to 1 down, `gear.doors` the big nose door, `oleo.*` metres of wheel travel up from
# hanging. In exterior.py's order: FS, BL, WL. The numbers are facts.json's `gear`.
import numpy as np

import airframe
import legs
import mesh
import pods
import rig
from legs import BEAM, FACTS, METRE, SIDES, Main, angle, drawn, rounded, swing, turned, unit

SPIN = [[-np.pi, -np.pi], [np.pi, np.pi]]


def wheel(m, node, name, middle, f, out):
	"""A tyre with its grooves, a dished rim with a ring of round holes, a hub cap; `out` the side the rim faces."""
	radius, width, rim = f["radius"], f["width"], f["rim"]
	w, deep = width / 2, radius - rim
	grooves = [(k + d, radius - g) for k in f["grooves"] for d, g in ((-0.05, 0), (-0.03, 0.3), (0.03, 0.3), (0.05, 0))]
	side = [(0.60, 0), (0.68, 0.05), (0.86, 0.13), (0.96, 0.25), (1.0, 0.37), (0.975, 0.51), (0.92, 0.64), (0.84, 0.775), (0.73, 0.894), (0.58, 0.955), (0.5, 0.985)]       # its share of the width and depth
	profile = [(-a, rim + deep * r) for a, r in side] + grooves + [(a, rim + deep * r) for a, r in side[::-1]]
	a = np.linspace(0, 2 * np.pi, 60, endpoint=False)
	ring = lambda y, r: np.stack([middle[0] + r * np.sin(a), np.full(len(a), middle[1] + y), middle[2] + r * np.cos(a)], -1)
	m.loft(node, f"{name}.tyre", [ring(k * w, r) for k, r in profile], "tyre", closed=True)
	face = 0.42 * w
	outer = [(0.60 * w, rim), (0.72 * w, rim * 1.01), (0.73 * w, rim * 0.96), (0.60 * w, rim * 0.90), (face, rim * 0.86), (face * 0.94, rim * 0.50), (face * 1.12, rim * 0.40), (face * 1.12, 0.05)]
	inner = [(0.60 * w, rim), (0.70 * w, rim * 1.01), (0.70 * w, rim * 0.95), (0.35 * w, rim * 0.90), (0.30 * w, 0.05)]
	m.loft(node, f"{name}.rim.outer", [ring(out * k, r) for k, r in outer], "wheel", closed=True, inside=middle - [0, out * 4 * w, 0])
	m.loft(node, f"{name}.rim.inner", [ring(-out * k, r) for k, r in inner], lambda i, j: "wheel" if i < 3 else "brake", closed=True, inside=middle + [0, out * 4 * w, 0])
	q = np.linspace(0, 2 * np.pi, 12, endpoint=False)
	n, at, size = f["holes"]
	for i in range(n):
		t = 2 * np.pi * i / n
		r = at + size * np.cos(q)
		along = size * np.sin(q)
		y = middle[1] + out * (np.interp(at, [rim * 0.50, rim * 0.86], [face * 0.94, face]) + 0.05)
		hole = np.stack([middle[0] + r * np.sin(t) + along * np.cos(t), np.full(12, y), middle[2] + r * np.cos(t) - along * np.sin(t)], -1)
		m.cap(node, f"{name}.hole", hole, "gap", hole.mean(0) - [0, out, 0], copy=i)
	cap = f["cap"]
	m.tube(node, f"{name}.cap", [middle + [0, out * y, 0] for y in (face * 0.9, face + 1.0, face + 1.35)], [cap, cap, cap * 0.8], f["capped"], columns=20)


def turned_on(m, node, name, base, way, profile, finish="gear", columns=24):
	"""A part of revolution along a line: (distance, radius) pairs."""
	base, way = np.asarray(base, float), unit(way)
	m.tube(node, name, [base + way * d for d, _ in profile], [r for _, r in profile], finish, columns=columns)


def bar(m, node, name, a, b, half, finish="gear", ends=None, bevel=0.35, across=BEAM, copy=0):
	"""A member of rectangular section between two places: half sizes (along the beam, square to it), `ends` those at b."""
	a, b = np.asarray(a, float), np.asarray(b, float)
	way = unit(b - a)
	y = unit(across - way * (across @ way))
	x = np.cross(way, y)
	ring = lambda p, h: np.array([p + y * u * h[0] + x * v * h[1] for u, v in ((1 - bevel, -1), (1, -1 + bevel), (1, 1 - bevel), (1 - bevel, 1), (-1 + bevel, 1), (-1, 1 - bevel), (-1, -1 + bevel), (-1 + bevel, -1))])
	rings = np.array([ring(a, half), ring(b, ends or half)])
	m.loft(node, name, rings, finish, closed=True, smooth=False, copy=copy)
	m.cap(node, f"{name}.a", rings[0], finish, b, copy=copy)
	m.cap(node, f"{name}.b", rings[1], finish, a, copy=copy)


def pin(m, node, name, at, way, long, r, finish="steel", copy=0):
	way = unit(way)
	m.tube(node, name, [np.asarray(at, float) - way * long / 2, np.asarray(at, float) + way * long / 2], r, finish, columns=12, copy=copy)


def oleo(m, name, at, up, parent, drive, drop):
	"""The sliding half of a leg: up the strut's line by the wheel's travel, drawn `drop` inches up from hanging."""
	return m.joint(name, at, parent, "slide", up, drive, [[0.0, 0.0], [1.0, round(1 / METRE, 5)]], built=drop * METRE)


def scissors(m, name, a, b, longs, parent, slide, up, drive, drop, stroke, bend, half):
	"""Two torque links between a lug on the cylinder (a) and one on the piston (b), turning as the oleo works."""
	a, b, up = np.asarray(a, float), np.asarray(b, float), unit(up)
	axis = unit(np.cross(up, [1.0, 0, 0])) if abs(up[0]) < 0.9 else BEAM
	axis = BEAM if abs(axis @ BEAM) > 0.9 else axis
	travel = np.linspace(0, stroke, 9)
	place = lambda d: b + up * (d - drop)
	knee = [rig.elbow(a, place(d), *longs, axis, bend) for d in travel]
	now = rig.elbow(a, b, *longs, axis, bend)
	one = [[round(d * METRE, 6), round(angle(now - a, k - a, axis), 6)] for d, k in zip(travel, knee)]
	two = [[round(d * METRE, 6), round(angle(now - b, k - place(d), axis), 6)] for d, k in zip(travel, knee)]
	high = m.joint(f"{name}_link_upper", a, parent, "rotate", axis, drive, one, built=drop * METRE)
	low = m.joint(f"{name}_link_lower", b, slide, "rotate", axis, drive, two, built=drop * METRE)
	w, t = half
	for node, root, part in ((high, a, "upper"), (low, b, "lower")):
		for k, side in enumerate((1, -1)):       # each link is a fork: two arms drawing together at the knee
			bar(m, node, f"{name}.link.{part}", root + axis * side * w, now + axis * side * w * 0.45, (0.32, t), ends=(0.3, t * 0.55), across=axis, copy=k)
		along = unit(np.cross(now - root, axis))
		sheet = lambda at, wide, d: np.array([root + (now - root) * at + axis * v * wide + along * d for v in (-1, 1)])
		for d in (-0.12, 0.12):              # its web
			m.loft(node, f"{name}.link.web.{part}", np.array([sheet(0.16, w * 0.92, d), sheet(1.0, w * 0.45, d)]), "gear", facing=along * d, smooth=False, copy=d > 0)
		m.loft(node, f"{name}.link.web.end.{part}", np.array([sheet(0.16, w * 0.92, -0.12), sheet(0.16, w * 0.92, 0.12)]), "gear", facing=root - now, smooth=False)
	pin(m, high, f"{name}.link.pin", now, axis, w * 1.7, 0.42)
	pin(m, parent, f"{name}.link.root", a, axis, w * 2.6, 0.5)
	pin(m, slide, f"{name}.link.foot", b, axis, w * 2.6, 0.5)


def aimed(m, name, foot, lug, pivot, turn, leg, drive):
	"""A member between a fixed place and a lug on a leg that swings about `pivot`: a node at each end, each turned to face the
	other through the whole swing, so a barrel and its rod slide one in the other, or one bar serves where the length holds."""
	foot, lug = np.asarray(foot, float), np.asarray(lug, float)
	keys = rig.eased(-turn, 25)                                    # the leg's own turn, from stowed
	t = [k for k, _ in keys]
	stand = [turned(lug, pivot, turn + v) for _, v in keys]         # the lug's place through the swing; drawn at the last
	one = np.unwrap([angle(lug - foot, p - foot, BEAM) for p in stand])
	# in the leg's own frame the foot is what moves
	seen = [turned(foot, pivot, -(turn + v)) for _, v in keys]
	two = np.unwrap([angle(foot - lug, p - lug, BEAM) for p in seen])
	barrel = m.joint(f"{name}_barrel", foot, None, "rotate", BEAM, drive, [[a, round(float(b), 6)] for a, b in zip(t, one)], built=1.0)
	rod = m.joint(f"{name}_rod", lug, leg, "rotate", BEAM, drive, [[a, round(float(b), 6)] for a, b in zip(t, two)], built=1.0)
	return barrel, rod


def lamp(m, node, name, middle, way, r, deep=2.6, finish="lamp", case="black", dome=False):
	"""A landing lamp: a dark case, a drum or domed behind, its rim and a many-element face."""
	middle, way = np.asarray(middle, float), unit(way)
	back = [(-deep, 0.35), (-deep * 0.8, 0.62), (-deep * 0.4, 0.88), (-0.35, 0.97)] if dome else [(-deep, 0.9), (-deep + 0.15, 0.96)]
	u = unit(np.cross(way, [0, 0, 1.0]))
	v = np.cross(u, way)
	disc = lambda q, s, k, c: q + s * (np.cos(np.linspace(0, 2 * np.pi, k, endpoint=False))[:, None] * u + np.sin(np.linspace(0, 2 * np.pi, k, endpoint=False))[:, None] * v) + way * c
	m.loft(node, f"{name}.case", np.array([disc(middle, r * k, 28, d) for d, k in back + [(-0.3, 1.0), (0.0, 1.0), (0.12, 0.96), (0.12, 0.92), (0.02, 0.9)]]), case, closed=True)
	m.cap(node, f"{name}.back", disc(middle, r * back[0][1], 28, -deep), case, middle)
	m.cap(node, f"{name}.face", disc(middle, r * 0.91, 28, 0.02), "lens", middle - way)
	for i in range(12):
		t = 2 * np.pi * i / 12
		at = middle + r * 0.74 * (np.cos(t) * u + np.sin(t) * v)
		m.cap(node, f"{name}.cell", disc(at, r * 0.15, 10, 0.06), finish, at - way, copy=i)
	m.cap(node, f"{name}.core", disc(middle, r * 0.5, 20, 0.06), "amber", middle - way)
	m.cap(node, f"{name}.heart", disc(middle, r * 0.13, 10, 0.09), finish, middle - way)


# --- nose ---------------------------------------------------------------------------------------------------------------
class Nose:
	f = FACTS["nose"]
	pivot, hub, across = np.array(f["pivot"], float), np.array(f["hub"], float), f["hub"][1]
	up = unit([f["lean"], 0, 1.0])
	drop, stroke, trail = f["drop"], f["stroke"], f["trail"]
	turn = swing(pivot, hub - up * drop, f["stowed"])
	opens = np.radians(f["doors"]["rear_opens"])

	def on(self, w):
		"""The strut's middle at a waterline as it stands."""
		return self.hub - [self.trail, 0, 0] + self.up * ((w - self.hub[2]) / self.up[2])

	def at(self, w, s=0.0, b=0.0):
		return self.on(w) + [s, b, 0]

	def rear(self):
		"""The rear door's hinge, across its aft edge."""
		s = self.f["doors"]["rear_hinge"]
		return np.array([s, self.f["rod"]["leg"][1], belly(s, self.across) + 0.4])


def openings(m, part):
	"""The two nose doors cut from the body's skin (a mesh.Part), and what is left of it."""
	n = Nose()
	lift = lambda p, up: np.array([[s, y, belly(s, y) + up] for s, y in p])
	for name, node in (("door", "gear_nose_door"), ("rear", "gear_nose_rear_door")):
		outline = np.array(n.f["doors"][name], float)
		some, rest = mesh.chosen(part, lambda c, w: (w[:, 2] < -0.2) & (c[:, 2] < 84))
		some, other = mesh.clip(mesh.scored(some, lambda v: v[:, :2], outline), lambda v: mesh.distance(v[:, :2], outline))
		part = mesh.joining(rest, other)
		piece = mesh.thick(some, f"nose.{name}", 0.3, "bay", "bay")
		if name == "door":              # a shallow box, smooth but for one pocket down to the skin
			rim, pocket = np.minimum(drawn(outline, 0.9), [outline[:, 0].max() - 2.2, 99]), np.array(n.f["doors"]["pocket"], float)
			box, _ = mesh.clip(mesh.scored(some, lambda v: v[:, :2], rim), lambda v: mesh.distance(v[:, :2], rim))
			_, box = mesh.clip(mesh.scored(box, lambda v: v[:, :2], pocket), lambda v: mesh.distance(v[:, :2], pocket))
			box = mesh.thick(box, "nose.door.box", 1.35, "bay", "bay")
			box, _ = mesh.chosen(box, lambda c, w: np.array([k.startswith("nose.door.box") for k in box.islands]))
			piece = mesh.joining(piece, box)
		else:                           # a flange all round and beads pressed across it
			p = pods.edge(rounded(outline, 1.2, 4), 2.0)
			tall = np.interp(p[:, 0], [259, 263], [1, 0])[:, None] * [0, 0, 1.7]                 # low by the hinge, which it would swing into
			rings = np.array([lift(drawn(p, by), up) + tall * (up > 0.3) for by, up in ((0.35, 0.25), (0.4, 0.6), (0.65, 0.6), (0.7, 0.25))])
			mesh.loft(piece, f"nose.{name}.flange", rings, "bay", closed=True, facing=(0, 0, 1), smooth=False)
			low, high = outline[:, 0].min(), outline[:, 0].max()
			for i, s in enumerate(np.arange(low + 3.5, high - 2.5, 4.3)):
				inner = [q for q in np.linspace(outline[:, 1].min(), outline[:, 1].max(), 60) if mesh.distance(np.array([[s, q]]), outline)[0] < -1.9]
				if len(inner) < 8:
					continue
				run = np.linspace(inner[0], inner[-1], 17)
				t = np.linspace(0, np.pi, 7)
				size = 0.55 * np.sin(np.linspace(0.12, np.pi - 0.12, 17)) ** 0.4
				bead = np.array([[lift([(s + r * np.cos(a) * 1.3, y)], 0.15 + r * np.sin(a))[0] for a in t] for y, r in zip(run, size)])          # each point on the door under it, its foot within the door's thickness
				mesh.loft(piece, f"nose.{name}.bead", bead, "bay", facing=(0, 0, 1), copy=i)
				for k in (0, -1):
					mesh.cap(piece, f"nose.{name}.bead.end", bead[k], "bay", bead[8].mean(0), copy=2 * i - k)
		m.add(node, piece)
	h = n.f["doors"]["hinge"]
	at, way = np.array(h["at"], float), unit(h["way"])
	m.joint("gear_nose_door", at, None, "rotate", way, "gear.doors", rig.eased(np.radians(n.f["doors"]["opens"])))
	outline = np.array(n.f["doors"]["door"], float)
	for i, s in enumerate(h["arms"]):               # its goosenecks: from the box, round the opening's edge, to the hinge
		ends = [y for y in np.linspace(15, 24, 400) if mesh.distance(np.array([[s, y]]), outline)[0] < 0]
		edge = np.array([ends[-1], belly(s, ends[-1])])
		pin_ = (at + way * (s - at[0]) / way[0])[1:]
		reach = np.hypot(*(edge - pin_))              # the skin's edge swings past at this distance: the arm goes round it
		ring = lambda r, t: pin_ + r * np.column_stack([np.cos(np.radians(t)), np.sin(np.radians(t))])
		sunk = lambda q: q[: 1 + int(np.argmax([w < belly(s, y) + 0.5 for y, w in q]))]
		outside, inside = sunk(ring(reach + 1.9, np.linspace(112, 262, 40))), sunk(ring(reach + 0.5, np.linspace(150, 270, 36)))
		side = np.vstack([ring(0.45, np.array([-40, 0, 40, 80])), outside, inside[::-1], ring(0.45, np.array([200, 260]))])
		plate = lambda q, d: np.array([[s + d, y, w] for y, w in q])
		rings = np.array([plate(drawn(side, 0.1), -0.65), plate(side, -0.55), plate(side, 0.55), plate(drawn(side, 0.1), 0.65)])
		m.loft("gear_nose_door", "nose.door.arm", rings, "bay", closed=True, smooth=False, copy=i)
		for j, (ring, towards) in enumerate(((0, 1), (-1, -1))):
			m.cap("gear_nose_door", f"nose.door.arm.{j}", rings[ring], "bay", rings[ring].mean(0) + [towards * 9.0, 0, 0], copy=i)
	keys, _, turned_by = legs.led(n.pivot, n.turn, n.f["rod"]["leg"], n.rear(), n.f["rod"]["door"], n.opens)
	m.joint("gear_nose_rear_door", n.rear(), None, "rotate", BEAM, "gear.nose", [[k, round(float(v), 6)] for k, v in zip(keys, turned_by)])
	return part


hull = airframe.Skin("body")


def belly(s, b):
	q = hull.half(float(s))
	k = int(np.argmax(q[:, 0])) + 1
	return float(np.interp(abs(b), q[:k, 0], q[:k, 1]))


def breadth(s, w):
	"""The skin's furthest buttline at a station and waterline."""
	q = hull.half(float(s))
	a, b = q[:-1], q[1:]
	over = (a[:, 1] - w) * (b[:, 1] - w) <= 0
	k = np.divide(w - a[over, 1], b[over, 1] - a[over, 1], out=np.zeros(over.sum()), where=b[over, 1] != a[over, 1])
	return float((a[over, 0] + (b[over, 0] - a[over, 0]) * k).max()) if over.any() else 0.0


def nose_well(m, whole):
	"""One space over both doors, no wider than they are at the skin and out to the nose's side above it."""
	n = Nose()
	fore, aft = (np.array(n.f["doors"][k], float) for k in ("door", "rear"))
	mouth = np.vstack([fore[:-1], aft[1:]])
	lip = pods.edge(mouth)
	p = drawn(lip, -0.3)
	p[p[:, 0] > 265.9, 0] += 0.8                # room for the rear door's edge to turn in
	outer = np.vstack([fore[1:-1], aft[1:-1]])
	outer = outer[np.argsort(outer[:, 0], kind="stable")]
	inner = mouth[:, 1].min()
	share = np.clip((p[:, 1] - inner) / (np.interp(p[:, 0], outer[:, 0], outer[:, 1]) - inner), 0, 1)
	foot = np.array([[s, y, belly(s, y) + 0.06] for s, y in p])
	low = foot + [0, 0, 1.4]
	high = np.interp(p[:, 0], [225, 245], n.f["roof"])
	rings = [np.column_stack([lip, mesh.heights(whole, lip)]), foot, low]
	for k in np.linspace(0.02, 1, 9):          # out to the side, then up it, inside the skin
		w = low[:, 2] + (high - low[:, 2]) * k
		room = np.array([breadth(s, z) for s, z in zip(p[:, 0], w)]) - 1.0
		rings.append(np.column_stack([p[:, 0], inner - 0.6 + share * (room - inner + 0.6), w]))
	middle = foot.mean(0)
	m.loft("airframe", "nose.well", np.array(rings), "bay", closed=True, inside=middle, inward=True, smooth=False)
	mesh.lid(m.part("airframe"), "nose.well.roof", rings[-1], "bay")          # level, then down aft: a cap about its middle would sag there


def nose(m):
	n = Nose()
	f, up = n.f, n.up
	leg = m.joint("gear_nose_strut", n.pivot, None, "rotate", BEAM, "gear.nose", rig.eased(-n.turn, 25), built=1.0)
	turn = m.joint("gear_nose_steering", n.on(41), leg, "rotate", up, "steering", SPIN)
	slide = oleo(m, "gear_nose_oleo", n.on(34), up, turn, "oleo.nose", n.drop)
	spin = m.joint("gear_nose_wheel", n.hub, slide, "rotate", -BEAM, "wheel.nose", SPIN)
	at = n.at
	square = np.array([up[2], 0, -up[0]])                     # aft, square to the strut
	# the leg: one forging, a deep tapered body over the plate at its foot, a web out to port and an arm to starboard
	rings = []
	for w, front, back, port, starboard in np.array(f["body"], float):
		half, middle = np.array([back - front, starboard - port]) / 2, np.array([back + front, starboard + port]) / 2
		t = np.linspace(0, 2 * np.pi, 28, endpoint=False)
		q = np.column_stack([np.sign(np.cos(t)) * np.abs(np.cos(t)) ** 0.8, np.sign(np.sin(t)) * np.abs(np.sin(t)) ** 0.8]) * half + middle
		rings.append([at(w, s, b) for s, b in q])
	m.loft(leg, "nose.body", np.array(rings), "gear", closed=True)
	m.cap(leg, "nose.body.low", np.array(rings[0]), "gear", at(60)), m.cap(leg, "nose.body.high", np.array(rings[-1]), "gear", at(30))
	arm = np.array(f["arm"], float)
	line = np.array([at(w, s, b) for w, s, b in arm])
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	line = np.column_stack([airframe.curved(np.column_stack([run, line[:, k]]))(np.linspace(0, run[-1], 18)) for k in range(3)])
	way, rings = np.gradient(line, axis=0), []
	for p, d in zip(line, way):
		d = unit(d)
		x = unit(np.array([1.0, 0, 0]) - d * d[0])
		y = np.cross(d, x)
		rings.append([p + x * 1.6 * u + y * 1.0 * v for u, v in ((1, -0.5), (1, 0.5), (0.72, 1), (-0.72, 1), (-1, 0.5), (-1, -0.5), (-0.72, -1), (0.72, -1))])
	m.loft(leg, "nose.arm", np.array(rings), "gear", closed=True, smooth=False)
	k = 12
	for i, (a, b) in enumerate(((k, k + 1), (k + 2, k + 3))):          # the placards on it
		face = np.array([[r[j] + 0.02 * unit(np.mean(r[j] - np.mean(r, 0), 0)) for j in (2, 3)] for r in (np.array(rings[a]), np.array(rings[b]))])
		out = np.cross(way[a], face[0, 1] - face[0, 0])
		out *= np.sign(out @ (face.mean((0, 1)) - line[a]))
		m.loft(leg, "nose.placard", face + unit(out) * 0.03, "red", facing=out, smooth=False, copy=i)
	port, starboard = f["bearings"]
	turned_on(m, leg, "nose.trunnion", [n.pivot[0], port - 1.6, n.pivot[2]], BEAM, [(0, 1.1), (0.2, 1.4), (1.6, 1.4), (1.7, 2.1), (starboard - port + 1.5, 2.1), (starboard - port + 1.6, 1.4), (starboard - port + 3.0, 1.4), (starboard - port + 3.2, 1.1)], columns=20)
	# the plate across its foot, swelling ahead under the steering unit
	big, reach = f["unit"]["foot"], n.on(43.0) + square * -7.9 + [0, f["unit"]["across"], 0]
	outline = lambda grow: hulled([(0.0, 0.0, 3.75 + grow), (-7.9, f["unit"]["across"], big + grow)])
	place = lambda q, d: np.array([n.on(43.0) + square * s + [0, b, 0] + up * d for s, b in q])
	rings = np.array([place(outline(-0.25), -1.95), place(outline(0), -1.7), place(outline(0), 0), place(outline(-0.2), 0.2)])
	m.loft(leg, "nose.plate", rings, "gear", closed=True, smooth=False)
	m.cap(leg, "nose.plate.low", rings[0], "gear", at(60)), m.cap(leg, "nose.plate.high", rings[-1], "gear", at(30))
	for i, t in enumerate(np.linspace(0.5, 2 * np.pi - 0.5, 9)):       # its bolts
		turned_on(m, leg, f"nose.plate.bolt.{i}", n.on(43.0) + square * 3.3 * np.cos(t) + [0, 3.3 * np.sin(t), 0] + up * 0.1, up, [(0, 0.32), (0.45, 0.32), (0.5, 0.2)], "steel", 6)
	r = f["unit"]["radius"]
	turned_on(m, leg, "nose.unit", reach + up * 0.1, up, [(0, r + 0.45), (0.5, r + 0.45), (0.6, r), (6.4, r), (6.6, r + 0.12), (7.1, r + 0.12), (7.3, r - 0.3), (7.9, r - 0.7), (8.0, 0.8), (8.9, 0.8), (9.0, 0.45), (9.8, 0.45)], columns=30)
	b0 = n.on(45.4) + square * -6.2 + [0, f["valve"]["across"], 0]
	turned_on(m, leg, "nose.valve", b0, up, [(0, 0.5), (0.6, 0.5), (0.7, 1.15), (1.3, 1.5), (6.3, 1.5), (6.6, 1.25), (6.9, 1.6), (8.0, 1.55), (8.6, 1.0), (8.9, 0.6)], columns=22)
	m.box(leg, "nose.block", n.on(52.6) + square * -4.6 + [0, 0.6, 0], (1.3, 1.6, 0.8), "gear", bevel=0.2)
	m.box(leg, "nose.block.low", n.on(47.0) + square * -4.0 + [0, -0.6, 0], (1.5, 1.4, 1.1), "gear", bevel=0.2)
	top, second = reach + up * 9.6, b0 + up * 8.8
	m.tube(leg, "nose.pipe.a", [second, second + up * 1.2 + square * -0.6, second + up * 1.6 + square * -2.4, top + up * 0.9 + square * -2.4, top + up * -1.0 + square * -3.3, top + up * -2.6 + square * -2.6], 0.34, "black", columns=8)
	m.tube(leg, "nose.pipe.b", [top, top + up * 0.8 + square * 1.0, n.on(54) + square * -3.6 + [0, 1.0, 0], n.on(52.8) + square * -4.0 + [0, 0.8, 0]], 0.26, "gear", columns=8)
	for i, (b, r_, finish) in enumerate(((-1.7, 0.30, "hose"), (-0.9, 0.22, "gear"), (1.9, 0.36, "hose"), (2.6, 0.26, "black"))):       # pipes up the front of the leg
		m.tube(leg, f"nose.pipe.up.{i}", [at(48.5, -3.0, b * 0.8), at(52, -2.4, b), at(57, -2.2, b), at(63, -1.9, b), at(72, -1.6, b)], r_, finish, columns=8)
	# the upper lamp on its bracket
	lamp(m, leg, "nose.lamp.upper", f["lamps"]["upper"], [-1.0, 0, -0.29], f["lamp"], 3.0)
	head = np.array(f["lamps"]["upper"], float)
	bar(m, leg, "nose.lamp.arm", head + [2.2, -0.2, -1.6], at(57.2, -1.6, 1.0), (1.1, 0.45))
	m.tube(leg, "nose.lamp.wire", [head + [2.8, 0, 1.6], head + [4.4, -0.2, 2.4], head + [5.2, -0.6, 0.4], at(56.6, -2.2, 1.4)], 0.22, "black", columns=8)
	# what steers: the collar, its lugs for the links, the lower lamp to starboard
	turned_on(m, turn, "nose.collar", n.on(35.9), up, [(0, 2.35), (0.3, 2.6), (1.2, 2.6), (1.25, 2.72), (2.0, 2.72), (2.05, 2.6), (4.6, 2.6), (5.2, 2.6)], columns=28)
	high, low = at(38.3, 4.9), at(29.3, 4.2)
	for k, b in enumerate((-1, 1)):
		lug(m, turn, "nose.collar.lug", n, [(1.0, 36.6), (4.4, 37.2), (5.7, 37.4), (6.1, 38.4), (5.4, 39.3), (1.0, 40.2)], b * 2.05 - 0.45, b * 2.05 + 0.45, 0.9, k)
		lug(m, slide, "nose.foot.lug", n, [(1.0, 27.4), (4.2, 28.1), (5.2, 28.7), (5.3, 29.8), (4.4, 30.4), (1.0, 30.9)], b * 1.9 - 0.45, b * 1.9 + 0.45, 0.9, k)
	head = np.array(f["lamps"]["lower"], float)
	lamp(m, turn, "nose.lamp.lower", head, [-1.0, 0, -0.06], f["lamp"], 1.7, dome=True)
	bar(m, turn, "nose.lamp.bracket", at(37.6, -1.6, 2.0), head + [1.5, -0.4, 0.2], (0.5, 1.7), ends=(0.4, 0.8), across=np.array([0, 0.7, 0.7]))
	m.tube(turn, "nose.lamp.lead", [head + [1.6, 0.3, 0.4], head + [2.8, 0.8, 1.8], head + [3.4, 0.4, 4.4], head + [5.0, -2.4, 5.2], at(43.8, 1.8, 3.2)], 0.33, "hose", columns=8)
	# the piston, its foot, the tow fitting ahead, the links behind
	turned_on(m, slide, "nose.piston", n.on(28), up, [(0, 1.6), (22, 1.6)], "chrome", 26)
	turned_on(m, slide, "nose.foot", n.on(26.3), up, [(0, 2.1), (0.3, 2.45), (4.1, 2.45), (4.5, 2.2)], columns=26)
	for k, b in enumerate((-1, 1)):
		lug(m, slide, "nose.tow", n, [(-1.5, 26.6), (-3.6, 26.4), (-4.2, 28.4), (-5.0, 30.6), (-6.5, 32.4), (-6.2, 33.2), (-5.2, 33.0), (-3.4, 30.4), (-1.5, 30.2)], b * 1.5 - 0.22, b * 1.5 + 0.22, 0.5, k)
	pin(m, slide, "nose.tow.pin", at(32.6, -5.9), BEAM, 3.8, 0.35)
	pin(m, slide, "nose.tow.bolt", at(28.0, -3.2), BEAM, 4.4, 0.45)
	m.box(slide, "nose.tow.block", at(27.6, -3.0), (0.8, 1.2, 1.1), "gear", bevel=0.2)
	scissors(m, "gear_nose", high, low, (8.9, 8.6), turn, slide, up, "oleo.nose", n.drop, n.stroke, -1, (1.35, 0.95))
	# the half fork: out to starboard over the tyre, a corner cut off, and down to the axle; its corner holds an oval hole
	path = np.array(f["fork"], float)                    # aft, outboard, WL, half its depth, half its thickness
	line = path[:, 1:3]
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	path = np.column_stack([airframe.curved(np.column_stack([run, path[:, k]]))(np.linspace(0, run[-1], 26)) for k in range(5)])
	way = np.gradient(path[:, 1:3], axis=0)
	way /= np.linalg.norm(way, axis=1)[:, None]
	rings = []
	for (s, b, w, deep, thick), (db, dw) in zip(path, way):
		across = np.array([0, -dw, db])
		ring = [(1, -0.55), (1, 0.55), (0.78, 1), (-0.78, 1), (-1, 0.55), (-1, -0.55), (-0.78, -1), (0.78, -1)]
		rings.append([at(w, s, b) + np.array([deep * u, 0, 0]) + across * thick * v for u, v in ring])
	rings = np.array(rings)
	m.loft(slide, "nose.fork", rings, "gear", closed=True, smooth=False)
	m.cap(slide, "nose.fork.top", rings[0], "gear", rings[1].mean(0)), m.cap(slide, "nose.fork.end", rings[-1], "gear", rings[-2].mean(0))
	i = int(np.argmin(np.abs(path[:, 1] - path[:, 2] + f["corner"])))
	s, b, w, deep, thick = path[i]
	db, dw = way[i]
	out = np.array([0, -dw, db]) * np.sign(-dw)
	along = np.array([0, db, dw])
	run = (path[:, 1:3] - path[i, 1:3]) @ along[[1, 2]]
	face = (path[:, 1:3] - path[i, 1:3]) @ out[[1, 2]] + path[:, 4] - thick          # how the fork's outside falls away either side of the corner
	order = np.argsort(run)
	bent = lambda grow: np.interp(np.sin(CIRCLE) * (0.85 + grow), run[order], face[order])
	hole = lambda u, grow: at(w, s, b) + (thick + u + bent(grow))[:, None] * out + np.outer(np.cos(CIRCLE) * (1.5 + grow), [1.0, 0, 0]) + np.outer(np.sin(CIRCLE) * (0.85 + grow), along)
	m.loft(slide, "nose.fork.hole.rim", np.array([hole(-0.05, 0.25), hole(0.08, 0.2), hole(0.08, 0.0), hole(0.03, -0.05)]), "black", closed=True, inside=at(w, s, b) - out * 50)
	rings = [hole(0.05, -0.02)] + [at(w, s, b) + (thick + 0.05 + np.interp(np.sin(CIRCLE) * 0.83 * k, run[order], face[order]))[:, None] * out + np.outer(np.cos(CIRCLE) * 1.48 * k, [1.0, 0, 0]) + np.outer(np.sin(CIRCLE) * 0.83 * k, along) for k in (0.66, 0.33)]
	m.loft(slide, "nose.fork.hole", np.array(rings), "gap", closed=True, facing=out)          # over the corner, as its rim is
	m.cap(slide, "nose.fork.hole.middle", rings[-1], "gap", at(w, s, b), middle=at(w, s, b) + out * (thick + 0.05))
	reach = path[-1, 1]
	turned_on(m, slide, "nose.fork.boss", n.hub + [0, reach - 1.95, 0], BEAM, [(0, 2.3), (3.9, 2.3), (4.0, 1.5), (4.5, 1.5), (4.55, 1.1)], columns=22)
	turned_on(m, slide, "nose.axle", n.hub + [0, 1.2, 0], BEAM, [(0, 1.4), (reach - 1.5, 1.4)], columns=16)
	bar(m, slide, "nose.ring.lug", n.hub + [1.2, reach, 0.9], n.hub + [5.2, reach, 1.5], (0.5, 0.75), ends=(0.4, 0.6))
	pin(m, slide, "nose.ring.pin", n.hub + [5.3, reach, 1.5], BEAM, 2.2, 0.45)
	wheel(m, spin, "nose.wheel", n.hub, f["wheel"], -1)
	# the jack behind: its barrel on the leg, its rod drawn into it when the leg is down
	lug_, foot = np.array(f["jack"]["lug"], float), np.array(f["jack"]["foot"], float)
	inner, outer = aimed(m, "gear_nose_jack", foot, lug_, n.pivot, n.turn, leg, "gear.nose")
	way, long = unit(foot - lug_), np.linalg.norm(foot - lug_)
	for k, b in enumerate((-1, 1)):
		lug(m, leg, "nose.jack.lug", n, [(0.6, 44.6), (3.4, 45.8), (5.9, 47.2), (6.3, 48.6), (5.2, 49.5), (0.6, 50.6)], lug_[1] - n.across + b * 1.5 - 0.4, lug_[1] - n.across + b * 1.5 + 0.4, 0.8, k)
	pin(m, leg, "nose.jack.pin", lug_, BEAM, 4.4, 0.6)
	turned_on(m, outer, "nose.jack.barrel", lug_, way, [(-1.0, 0.8), (-0.8, 1.1), (1.0, 1.1), (1.6, 1.9), (2.4, 2.1), (7.4, 2.1), (7.5, 2.2), (8.3, 2.2), (8.4, 1.95), (15.0, 1.95), (15.2, 2.1), (16.4, 2.1), (16.6, 1.9), (long - 4.4, 1.9), (long - 4.2, 1.2)], "gear", 24)
	for i, d in enumerate((7.9, 15.8)):
		turned_on(m, outer, f"nose.jack.band.{i}", lug_ + way * d, way, [(-0.22, 2.18), (-0.2, 2.3), (0.2, 2.3), (0.22, 2.18)], "black", 24)
	turned_on(m, inner, "nose.jack.rod", foot, -way, [(-0.9, 0.9), (0.9, 1.0), (1.2, 1.05), (long - 4.0, 1.05)], "chrome", 16)
	# the rod that draws the rear door open as the leg comes down
	hinge = n.rear()
	keys, swings, turned_by = legs.led(n.pivot, n.turn, f["rod"]["leg"], hinge, f["rod"]["door"], n.opens)
	a, b = (np.array(f["rod"][k], float) for k in ("leg", "door"))
	seen = [turned(turned(turned(b, hinge, -turned_by[-1]), hinge, w), n.pivot, -(n.turn + v)) for v, w in zip(swings, turned_by)]
	rod = m.joint("gear_nose_rear_door_rod", a, leg, "rotate", BEAM, "gear.nose", [[k, round(float(v), 6)] for k, v in zip(keys, np.unwrap([angle(b - a, p - a, BEAM) for p in seen]))], built=1.0)
	flat = np.array([b[0], a[1], b[2]])
	m.tube(rod, "nose.rear.rod", [a, flat], 0.42, "gear", columns=10)
	for i, p in enumerate((a, flat)):
		turned_on(m, rod, f"nose.rear.rod.eye.{i}", p - [0, 0.45, 0], BEAM, [(0, 0.5), (0.1, 0.72), (0.8, 0.72), (0.9, 0.5)], "steel", 14)
	bar(m, leg, "nose.rear.rod.lug", at(46.9, 0.6, a[1] - n.across), a, (0.4, 0.9), ends=(0.35, 0.6))


def lug(m, node, name, g, corners, low, high, radius, copy=0):
	"""A plate lug on a leg, cut to a side outline of (aft, WL), between two distances outboard of the strut."""
	prism(m, node, name, g, rounded(corners, radius), low, high, 0.12, copy=copy)


def hulled(circles, count=48):
	"""The outline round two circles of a plan, as a belt runs: (aft, across, radius) each."""
	t = np.linspace(0, 2 * np.pi, count, endpoint=False)
	way = np.column_stack([np.cos(t), np.sin(t)])
	reach = np.array([way @ np.array(c[:2]) + c[2] for c in circles])
	return np.array([np.array(circles[k][:2]) + circles[k][2] * w for k, w in zip(np.argmax(reach, 0), way)])


CIRCLE = np.linspace(0, 2 * np.pi, 28, endpoint=False)


# --- main ---------------------------------------------------------------------------------------------------------------
def prism(m, node, name, g, outline, low, high, bevel=0.3, finish="gear", smooth=False, copy=0):
	"""A casting cut to a side outline on a leg, (aft, WL) as it stands, from `low` to `high` outboard, its edges bevelled."""
	p = np.asarray(outline, float)
	place = lambda q, b: np.array([g.at(w, s, b) for s, w in q])
	rings = np.array([place(drawn(p, bevel), low), place(p, low + bevel), place(p, high - bevel), place(drawn(p, bevel), high)])
	m.loft(node, name, rings, finish, closed=True, smooth=smooth, copy=copy)
	for k, other, end in ((0, 1, "in"), (-1, -2, "out")):
		m.cap(node, f"{name}.{end}", rings[k], finish, rings[other].mean(0) * 2 - rings[k].mean(0), copy=copy)


def eye(m, node, name, at, way, radius, hole, deep, finish="gear", copy=0):
	"""A raised ring round a blind hole on a casting's face."""
	at, way = np.asarray(at, float), unit(way)
	u = unit(np.cross(way, [0.0, 0, 1])) if abs(way[2]) < 0.9 else BEAM
	v = np.cross(way, u)
	ring = lambda r, d: at + way * d + r * (np.cos(CIRCLE)[:, None] * u + np.sin(CIRCLE)[:, None] * v)
	m.loft(node, name, np.array([ring(radius, -1.6), ring(radius, deep - 0.15), ring(radius - 0.12, deep), ring(hole + 0.1, deep), ring(hole, deep - 0.1), ring(hole * 0.92, 0.05)]), finish, closed=True, inside=at - way * 50, copy=copy)
	m.cap(node, f"{name}.floor", ring(hole * 0.92, 0.05), finish, at - way * 5, copy=copy)


def main(m, side, word):
	g = Main(side)
	f, up, at = g.f, g.up, g.at
	name = f"main.{word}"
	out = np.array([0.0, side, 0])
	leg = m.joint(f"gear_{word}_strut", g.pivot, None, "rotate", BEAM, "gear.main", rig.eased(-g.turn, 25), built=1.0)
	slide = oleo(m, f"gear_{word}_oleo", at(30), up, leg, f"oleo.{word}", g.drop)
	spin = m.joint(f"gear_{word}_wheel", g.hub, slide, "rotate", -BEAM, f"wheel.{word}", SPIN)
	# the cylinder up to its inboard bearing, the copper bands that clamp the pipes, the brown one over them
	turned_on(m, leg, f"{name}.cylinder", at(22.0), up, [(0, 2.9), (0.3, 3.1), (15.2, 3.1), (15.5, 3.35), (27, 3.35), (28, 3.1), (44.5, 3.0)])
	turned_on(m, leg, f"{name}.bearing", g.pivot - out * 4.6, out, [(0, 1.6), (0.2, 2.0), (1.4, 2.0), (1.5, 3.3), (6.7, 3.3), (6.9, 2.6)])
	for i, w in enumerate((30.7, 33.8)):
		for k, up_ in enumerate((-0.42, 0.42)):
			turned_on(m, leg, f"{name}.band.{i}.{k}", at(w + up_), up, [(-0.13, 3.08), (-0.11, 3.24), (0.11, 3.24), (0.13, 3.08)], "copper", 28)
		turned_on(m, leg, f"{name}.band.{i}", at(w), up, [(-0.3, 3.08), (-0.28, 3.17), (0.28, 3.17), (0.3, 3.08)], "gear", 28)
	turned_on(m, leg, f"{name}.sleeve", at(34.9), up, [(-0.5, 3.08), (-0.48, 3.16), (0.85, 3.16), (0.87, 3.08)], "brown", 28)
	# the casting: a forging that swells outboard from the cylinder into a barrel lying fore and aft, an eye bored in its front
	# end and the jack's lugs on its rear one, and an arm that rises from it to the outboard bearing
	rings = []
	for w, front, back, outer in np.array(f["casting"], float):
		s, b = (front + back) / 2, (outer - 3.0) / 2
		half = np.array([(back - front) / 2, (outer + 3.0) / 2])
		r = min(half) * float(np.interp(half[1] / half[0], [1.0, 1.35], [1.0, 0.62]))
		t = np.arange(8) * np.pi / 14
		corner = np.column_stack([np.cos(t), np.sin(t)]) * r + half - r
		ring = np.vstack([corner, corner[::-1] * [-1, 1], -corner, corner[::-1] * [1, -1]])
		rings.append([at(w, s + x, b + y) for x, y in ring])
	m.loft(leg, f"{name}.casting", np.array(rings), "gear", closed=True)
	m.cap(leg, f"{name}.casting.low", np.array(rings[0]), "gear", at(60)), m.cap(leg, f"{name}.casting.high", np.array(rings[-1]), "gear", at(30))
	eye(m, leg, f"{name}.eye", at(41.5, -3.25, 4.1), [-1.0, 0, 0], 1.95, 1.45, 0.5)
	m.tube(leg, f"{name}.rib", [at(w, s, b) for w, s, b in ((37.0, 1.5, 3.4), (38.6, 1.9, 5.5), (40.2, 2.1, 6.85), (42.0, 2.0, 7.25), (43.6, 1.3, 7.0), (45.2, 0.2, 6.3))], [0.3, 0.5, 0.55, 0.55, 0.5, 0.3], "gear", columns=10)
	arm = [((-1.6, 42.6, 4.6), (1.75, 1.5)), ((-2.3, 45.9, 4.7), (1.75, 1.2)), ((-1.2, 50.0, 5.3), (1.6, 1.1)), ((0.3, 54.5, 6.8), (1.5, 1.1)), ((0.3, 60.5, 9.7), (1.6, 1.15)), ((0.0, 66.4, 12.0), (2.1, 1.4))]
	arm = np.array([[*a, *b] for a, b in arm])
	arm = np.column_stack([airframe.curved(np.column_stack([arm[:, 1], arm[:, k]]))(np.linspace(arm[0, 1], arm[-1, 1], 15)) for k in range(5)])
	line = np.array([at(w, s, b) for s, w, b, _, _ in arm])
	way = np.gradient(line, axis=0)
	rings = []
	for p, d, (deep, thick) in zip(line, way, arm[:, 3:]):
		d = unit(d)
		x = unit(np.array([1.0, 0, 0]) - d * d[0])
		y = np.cross(d, x)
		web = [(1, -0.6), (1, 0.6), (0.8, 1), (0.5, 1), (0.36, 0.55), (-0.36, 0.55), (-0.5, 1), (-0.8, 1), (-1, 0.6), (-1, -0.6), (-0.8, -1), (0.8, -1)]     # hollowed on one face
		rings.append([p + x * deep * u + y * thick * v * side for u, v in web])
	m.loft(leg, f"{name}.arm", np.array(rings), "gear", closed=True, smooth=False)
	turned_on(m, leg, f"{name}.bearing.out", g.pivot + out * 10.2, out, [(0, 1.8), (0.2, 2.7), (3.6, 2.7), (3.8, 1.9), (5.0, 1.8)])
	pin(m, leg, f"{name}.trunnion", g.pivot + out * 11.2, BEAM, 6.4, 1.5, "gear")          # the jack runs between the two bearings
	# the jack: its barrel on the leg's aft lobe, its rod drawn into it when the leg is down
	lug, foot = np.array([458.5, f["jack"][1], 43.2]) * g.k, np.array(f["jack"], float) * g.k
	inner, outer = aimed(m, f"gear_{word}_jack", foot, lug, g.pivot, g.turn, leg, "gear.main")
	way, long = unit(foot - lug), np.linalg.norm(foot - lug)
	for k, b in enumerate((-1, 1)):       # the clevis
		plate = rounded([(2.6, 39.8), (5.9, 41.2), (7.5, 42.6), (7.4, 44.6), (5.8, 45.2), (2.6, 45.0)], 1.0)
		prism(m, leg, f"{name}.clevis", g, plate, 3.8 + b * 1.9 - 0.45, 3.8 + b * 1.9 + 0.45, 0.15, copy=k)
	pin(m, leg, f"{name}.lug.pin", lug, BEAM, 5.6, 0.7)
	turned_on(m, outer, f"{name}.jack.barrel", lug, way, [(-1.1, 0.9), (-0.8, 1.35), (0.9, 1.35), (1.3, 2.3), (1.7, 2.65), (5.2, 2.65), (5.4, 2.75), (6.2, 2.75), (6.4, 2.3), (10.2, 2.3), (10.4, 2.5), (11.0, 2.5), (11.2, 2.15), (long - 5.4, 2.15), (long - 5.1, 2.4), (long - 3.9, 2.4), (long - 3.7, 1.5)], "gear", 24)
	turned_on(m, inner, f"{name}.jack.rod", foot, -way, [(-1.0, 1.0), (1.0, 1.2), (1.4, 1.25), (17.6, 1.25)], "chrome", 18)
	# the collar at the cylinder's foot, a boss behind it for the plate's link, a lug each side ahead for the torque links
	turned_on(m, leg, f"{name}.collar", at(21.5), up, [(0, 2.2), (0.05, 3.45), (0.4, 3.65), (4.2, 3.65), (4.8, 3.6), (5.3, 3.15)], columns=30)
	boss = rounded([(1.0, 21.6), (6.2, 21.7), (7.9, 22.7), (8.0, 24.6), (6.6, 25.7), (1.0, 26.0)], 1.3)
	prism(m, leg, f"{name}.boss", g, boss, -0.95, 1.35, 0.35)
	pin(m, leg, f"{name}.boss.pin", g.boss, BEAM, 3.6, 0.55)
	high, low = at(22.3, -5.5), at(16.9, -4.1)
	for k, b in enumerate((-1, 1)):
		prism(m, leg, f"{name}.collar.lug", g, rounded([(-2.0, 21.6), (-5.4, 21.2), (-6.5, 22.2), (-5.6, 23.5), (-2.0, 25.0)], 0.7), b * 1.25 - 0.45, b * 1.25 + 0.45, 0.12, copy=k)
	# the piston, the block at its foot, the axle, the brake
	turned_on(m, slide, f"{name}.piston", at(17.4), up, [(0, 1.75), (24, 1.75)], "chrome", 28)
	block = rounded([(-3.9, 14.9), (4.4, 14.7), (5.0, 16.6), (3.8, 18.6), (1.9, 19.3), (-1.9, 19.3), (-3.7, 18.5), (-4.9, 16.9)], 1.1)
	prism(m, slide, f"{name}.block", g, block, -2.9, 2.6, 0.55)
	eye(m, slide, f"{name}.block.eye", at(16.8, -1.4, -2.9), -out, 1.3, 0.75, 0.25)
	for k, s in enumerate((1.1, 2.9)):
		prism(m, slide, f"{name}.block.rib", g, rounded([(s - 0.35, 15.5), (s + 0.35, 15.5), (s + 0.35, 18.2), (s - 0.35, 18.2)], 0.3), -3.15, -2.6, 0.1, copy=k)
	turned_on(m, slide, f"{name}.axle", at(16.6, 0, 2.2), out, [(0, 2.5), (1.4, 2.5), (1.7, 2.0), (8.5, 1.8)], columns=20)
	turned_on(m, slide, f"{name}.brake", g.hub - out * 5.0, out, [(0, 4.2), (0.3, 6.9), (1.2, 7.2), (1.3, 6.8), (2.4, 6.8), (2.7, 7.2), (4.2, 7.2)], "brake", 32)
	for i in range(7):
		t = 2 * np.pi * (i + 0.5) / 7
		turned_on(m, slide, f"{name}.brake.piston.{i}", g.hub + [5.5 * np.cos(t), 0, 5.5 * np.sin(t)] - out * 6.1, out, [(0, 0.75), (0.2, 1.0), (1.4, 1.0)], "gear", 12)
	pin(m, slide, f"{name}.hinge", g.hinge + up * g.drop, BEAM, 5.0, 0.55)
	prism(m, slide, f"{name}.hinge.lug", g, rounded([(2.0, 17.0), (4.9, 18.4), (5.0, 20.6), (3.6, 21.0), (2.0, 19.2)], 0.6), -2.4, -0.6, 0.2)
	scissors(m, f"gear_{word}", high, low, (7.5, 9.35), leg, slide, up, f"oleo.{word}", g.drop, g.stroke, 1, (1.5, 0.9))
	# pipes and hoses down the front, through the clamp under the casting, looped to the brake
	clamp = 36.8
	m.box(leg, f"{name}.clamp", at(clamp, -3.7, -0.3), (0.45, 2.6, 0.3), "black", bevel=0.1)
	for i, (b, r, finish) in enumerate(((-2.4, 0.30, "black"), (-1.2, 0.26, "gear"), (0.0, 0.34, "hose"), (1.3, 0.24, "gear"))):
		m.tube(leg, f"{name}.pipe.{i}", [at(63, -3.6, b * 0.9), at(56, -3.9, b), at(49, -4.0, b), at(44, -4.6, b), at(clamp, -3.8, b)], r, finish, columns=8)
	for i, (b, r, finish) in enumerate(((-2.3, 0.33, "hose"), (-0.6, 0.33, "black"))):
		m.tube(leg, f"{name}.hose.{i}", [at(clamp, -3.8, b), at(32, -3.8, b), at(27, -4.6, b + 1.0), at(23.5, -7.2, 2.0 + 0.8 * i)], r, finish, columns=8)
		m.tube(slide, f"{name}.hose.low.{i}", [at(23.5, -7.2, 2.0 + 0.8 * i), at(22.0, -9.0, 2.3 + 0.8 * i), at(17.5, -9.8, 3.0 + 0.8 * i), at(14.2, -7.4, 3.4 + 0.7 * i), g.hub + np.array([-4.6, 0, -1.6 + i]) - out * 5.6], r, finish, columns=8)
	m.box(leg, f"{name}.union", at(23.9, -6.9, 0.8), (0.55, 2.4, 0.7), "gear", bevel=0.15)
	# brackets that hold the strip behind the strut (pods.py) to it
	hung = lambda s, y, lift: g.lowered([s, (pods.MIDDLE - y) * side, pods.under(s, y) + lift])
	for i, (w, s, b, station, y) in enumerate(((39.6, 2.4, 1.0, 423.0, 5.4), (29.4, 2.6, -0.6, 415.4, 5.9))):
		bar(m, leg, f"{name}.strip.{i}", at(w, s, b), hung(station, y, 1.6), (1.2, 0.45), ends=(1.7, 0.45), copy=i)
	wheel(m, spin, f"{name}.wheel", g.hub, f["wheel"], side)


def pod_doors(m):
	"""How the doors cut in pods.py move: the strip behind the strut swings with it; the plate over the axle rides the piston
	and tilts on it, held by a link from the collar; the rear door drops about a hinge across it, drawn by two rods from the leg."""
	for side, word in SIDES:
		g = Main(side)
		travel, turns = g.tilts()
		drive = f"oleo.{word}"
		m.joint(f"gear_{word}_shin_door", g.pivot, None, "rotate", BEAM, "gear.main", rig.eased(-g.turn, 25))
		m.joint(f"gear_{word}_foot_door", g.hinge + g.up * g.drop, f"gear_{word}_oleo", "rotate", BEAM, drive, [[round(u * METRE, 6), round(float(a), 6)] for u, a in zip(travel, turns)], built=g.drop * METRE)
		ends = np.array([g.tilted(g.lug, u) for u in travel])
		now = g.tilted(g.lug, g.drop)
		link = m.joint(f"gear_{word}_foot_door_link", g.boss, f"gear_{word}_strut", "rotate", BEAM, drive, [[round(u * METRE, 6), round(float(a), 6)] for u, a in zip(travel, np.unwrap([angle(now - g.boss, p - g.boss, BEAM) for p in ends]))], built=g.drop * METRE)
		for k, b in enumerate((-1, 1)):
			bar(m, link, f"main.{word}.link", g.boss + [0, (b * 1.45 + 0.12) * side, 0], now + [0, (b * 1.45 + 0.12) * side, 0], (0.28, 0.75), ends=(0.28, 0.6), copy=k)
		pin(m, link, f"main.{word}.link.pin", now + [0, 0.12 * side, 0], BEAM, 3.4, 0.45)
		foot = f"gear_{word}_foot_door"
		skin = lambda s, y: g.tilted(g.lowered([s, (pods.MIDDLE - y) * side, pods.under(s, y) + 1.0]), g.drop)
		for name, end, s in (("lug", now, 399.5), ("root", g.hinge + g.up * g.drop, 391.5)):
			for k, b in enumerate((-1, 1)):
				y = pods.MIDDLE - abs(end[1]) + b * side * 0.95
				bar(m, foot, f"main.{word}.plate.{name}", skin(s, y), [end[0], (pods.MIDDLE - y) * side, end[2]], (0.3, 1.1), ends=(0.3, 0.7), copy=k)
		hinge, keys, swings, turned_by, rods = g.door()
		door = m.joint(f"gear_{word}_door", hinge, None, "rotate", BEAM, "gear.main", [[a, round(float(b), 6)] for a, b in zip(keys, turned_by)])
		for i, (a, b) in enumerate(rods):
			shut = turned(b, hinge, -turned_by[-1])
			seen = [turned(turned(shut, hinge, w), g.pivot, -(g.turn + v)) for v, w in zip(swings, turned_by)]        # in the hanging leg's frame
			rod = m.joint(f"gear_{word}_door_rod_{'out' if i == 0 else 'in'}", a, f"gear_{word}_strut", "rotate", BEAM, "gear.main", [[k, round(float(v), 6)] for k, v in zip(keys, np.unwrap([angle(b - a, p - a, BEAM) for p in seen]))], built=1.0)
			m.tube(rod, f"main.{word}.door.rod.{i}", [a, b], 0.42, "gear", columns=10)
			for end, p in enumerate((a, b)):
				turned_on(m, rod, f"main.{word}.door.rod.{i}.eye.{end}", p - [0, 0.5, 0], BEAM, [(0, 0.45), (0.1, 0.62), (0.9, 0.62), (1.0, 0.45)], "steel", 14)
			s = shut[0]
			y = pods.MIDDLE - abs(shut[1])
			base = np.array([s, shut[1], pods.under(s, y) + 0.3])
			for k, off in enumerate((-0.75, 0.75)):
				low = max(pods.under(s + fore, pods.MIDDLE - abs(shut[1] + off + b)) for fore in (-0.8, 0, 0.8) for b in (-0.15, 0.15)) + 0.3          # the pod turns up at its side: each on the skin under it
				bar(m, door, f"main.{word}.door.lug.{i}", [s, shut[1] + off, max(low, base[2])], shut + [0, off, 0], (0.25, 1.5), ends=(0.25, 0.7), copy=k)
			# the plate under them, lying on the door's pressed pan: that turns up with the pod's side
			plate = pods.edge(rounded([(s - 1.1, y - 0.525), (s + 1.1, y - 0.525), (s + 1.1, y + 0.525), (s - 1.1, y + 0.525)], 0.15), 0.35)
			lying = lambda by, up: np.array([[q, (pods.MIDDLE - r) * side, pods.under(q, r) + up] for q, r in legs.drawn(plate, by)])
			rings = np.array([lying(0, 0.8), lying(0, 1.27), lying(0.1, 1.37)])
			m.loft(door, f"main.{word}.door.pad.{i}", rings, "bay", closed=True, facing=(0, 0, 1), smooth=False)
			m.cap(door, f"main.{word}.door.pad.top.{i}", rings[-1], "bay", rings.mean((0, 1)) - [0, 0, 60])
			w, s0 = a[2], a[0] - (g.foot[0] - Main.f["lean"] * (a[2] - g.foot[2]))
			prism(m, g_leg(word), f"main.{word}.rod.lug.{i}", g, rounded([(s0 - 1.1, w), (s0, w - 1.1), (s0 + 1.1, w), (s0 + 2.0, w + 1.6), (s0 - 0.6, w + 1.2)], 0.5), (abs(a[1]) - abs(g.pivot[1])) + (-2.6 if i == 0 else 0.6), (abs(a[1]) - abs(g.pivot[1])) + (-0.6 if i == 0 else 2.6), 0.15)


g_leg = lambda word: f"gear_{word}_strut"


def fit(m):
	nose(m)
	for side, word in SIDES:
		main(m, side, word)
