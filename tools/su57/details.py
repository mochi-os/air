# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Su-57's small fittings: sensor windows and boxes, air probes, the gun's
# fairing and gas vents, air intakes and outlets, dischargers and lights, the
# parachutes' door and the refuelling probe. Each is laid on the skin as it is
# built, and openings are cut from it last.
import math

import numpy as np

import airframe as shape
from mesh import VIEWS, cut, fan, flat, grid, mirror, moved, turned, unit
from solids import box, edges, lathe, rim, rod, smooth, tube

SPEC = shape.FACTS["details"]


class Laid:
	# A patch seen from outside in one view: where points of the view lie on it, and its normal there.
	# sense: 1 for the face furthest along the view's own line of sight's axis (starboard, or up), -1 for the least
	def __init__(self, faces, view, sense=1):
		one, two, three = [], [], []
		for f in faces:
			for i in range(1, len(f) - 1):
				one.append(f[0, :6]); two.append(f[i, :6]); three.append(f[i + 1, :6])
		self.a, self.b, self.c = np.array(one), np.array(two), np.array(three)
		self.axes, self.sense = VIEWS[view], sense
		self.depth = ({0, 1, 2} - set(self.axes)).pop()

	def at(self, points):
		q = np.asarray(points, float).reshape(-1, 2)
		p = np.stack([self.a, self.b, self.c])[:, :, self.axes]
		near = (p.max(0) >= q.min(0) - 1e-6).all(1) & (p.min(0) <= q.max(0) + 1e-6).all(1)
		a, b, c = self.a[near], self.b[near], self.c[near]
		pa, e, f = a[:, self.axes], (b - a)[:, self.axes], (c - a)[:, self.axes]
		det = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
		keep = np.abs(det) > 1e-12
		a, b, c, pa, e, f, det = a[keep], b[keep], c[keep], pa[keep], e[keep], f[keep], det[keep]
		out = np.empty((len(q), 6))
		for k, at in enumerate(q):
			d = at - pa
			u, v = (d[:, 0] * f[:, 1] - d[:, 1] * f[:, 0]) / det, (e[:, 0] * d[:, 1] - e[:, 1] * d[:, 0]) / det
			on = np.flatnonzero((u > -1e-6) & (v > -1e-6) & (u + v < 1 + 1e-6))
			if not len(on):
				raise ValueError(f"no skin at {at} in the view {self.axes}")
			g = a[on] + (b[on] - a[on]) * u[on, None] + (c[on] - a[on]) * v[on, None]
			g = g[(g[:, self.depth] * self.sense).argmax()]
			out[k] = np.concatenate([g[:3], unit(g[3:])])
		return out[:, :3], out[:, 3:]

	def one(self, *point):
		p, n = self.at([point])
		return p[0], n[0]


def patch(part, name):
	return next(faces for label, faces, _ in part.patches if label == name)


def take(part, name, outline, view, port=False, where=None):
	# An outline's piece of a patch, taken out of it; drawn on the starboard side for either
	label = name + (".port" if port else "")
	for i, (n, faces, finish) in enumerate(part.patches):
		if n == label:
			piece, rest = cut(mirror(faces) if port else faces, outline, view, where)
			part.patches[i] = (n, mirror(rest) if port else rest, finish)
			if not piece:
				raise ValueError(f"nothing of {label} in the outline")
			return piece
	raise ValueError("no patch " + label)


def recess(part, name, skin, outline, view, depth, floor="mesh", sides="both", wall="dark", where=None, extra=()):
	# An opening let into the skin: its walls and what closes it. extra: patches it carries, drawn on the starboard side
	for port in {"both": (False, True), "starboard": (False,), "port": (True,)}[sides]:
		piece = take(part, skin, outline, view, port, where)
		turn = mirror if port else (lambda f: f)
		end = ".port" if port else ""
		part.add(name + ".wall" + end, turn(edges(piece, depth, turned=True)), wall)
		part.add(name + end, turn(moved(piece, -depth)), floor)
		for label, faces, finish in extra:
			part.add(name + "." + label + end, turn(faces), finish)


def both(part, name, faces, finish="skin", sides="both"):
	if sides != "port":
		part.add(name, faces, finish)
	if sides != "starboard":
		part.add(name + ".port", mirror(faces), finish)


def mound(laid, middle, half, height, rings=7, columns=36, flat_=0.0, power=2.0):
	# A low rise on the skin over an oval of the view: full height as far out as flat_, down into the skin at its edge
	turn = np.linspace(0, 2 * math.pi, columns + 1)[:-1]
	c, s = np.cos(turn), np.sin(turn)
	reach = (np.abs(c) ** power + np.abs(s) ** power) ** (-1 / power)
	rows = []
	for r in np.linspace(1, 0.02, rings):
		q = np.asarray(middle) + np.stack([c, s], -1) * (reach * r)[:, None] * half
		p, n = laid.at(q)
		rows.append(p + n * (height * float(shape.ease(1 - r, 0, 1 - flat_)) - 0.003 * (r == 1)))
	rows = np.array(rows)
	inside = rows[-1].mean(0) - laid.at([middle])[1][0] * 0.5
	return grid(rows, inside=inside, closed=True) + fan(rows[-1], rows[-1].mean(0) - inside)


# --- the nose's sides ---------------------------------------------------------------
def windows(part, side):
	# The missile warning sensors' windows either side of the cockpit, on their fairings, and the air probe behind each
	spec = SPEC["window"]
	both(part, "window.fairing", mound(side, spec["middle"], spec["half"], spec["height"], flat_=0.45))
	raised = Laid(patch(part, "window.fairing"), "side")
	low, high = np.array(spec["plate"][0]), np.array(spec["plate"][1])
	turn = np.linspace(0, 2 * math.pi, 41)[:-1]
	ring = lambda k: (low + high) / 2 + np.stack([np.sign(np.cos(turn)) * np.abs(np.cos(turn)) ** 0.45, np.sign(np.sin(turn)) * np.abs(np.sin(turn)) ** 0.45], -1) * (high - low) / 2 * k
	rows = []
	for k, up in ((1.0, 0.0), (0.985, 0.005), (0.8, 0.006), (0.4, 0.006), (0.02, 0.006)):
		p, n = raised.at(ring(k))
		rows.append(p + n * up)
	rows = np.array(rows)
	faces = grid(rows, inside=rows[-1].mean(0) - np.array([0, 0.5, 0]), closed=True)
	both(part, "window.plate", faces)
	recess(part, "window.glass", "window.plate", spec["pane"], "side", 0.007, "lens", wall="chrome")
	for port in (False, True):   # the fairing under it, which the glass lies below
		take(part, "window.fairing", spec["pane"], "side", port)
	spec = SPEC["air_probe"]
	foot, n = side.one(*spec["foot"])
	tip = np.array(spec["tip"])
	both(part, "air_probe.foot", lathe(foot - n * 0.004, n, [(0, 0), (0, 0.022), (0.008, 0.02), (0.012, 0.012), (0.012, 0)], 14), "metal")
	both(part, "air_probe.arm", rod(foot, tip, 0.0085, 0.006, 8), "metal")
	both(part, "air_probe.tube", lathe(tip + [0.018, 0, 0], [-1, 0, 0], [(0, 0), (0, 0.005), (0.02, 0.008), (0.075, 0.0075), (0.075, 0.005), (0.05, 0.005), (0.05, 0)], 10), "metal")


def vanes(part, low):
	# Four more air probes, two a side, under the body's edge
	for k, at in enumerate(SPEC["air_probe_low"]["feet"]):
		foot, n = low.one(*at)
		along = unit(np.cross(np.cross(n, [-1.0, 0, 0]), n))
		lean = unit(n + along * 0.55)
		both(part, f"air_probe.low.{k + 1}", lathe(foot - n * 0.003, n, [(0, 0), (0, 0.024), (0.006, 0.022), (0.006, 0)], 12) + rod(foot, foot + lean * 0.052, 0.0095, 0.008, 8) + rod(foot + lean * 0.046 - along * 0.012, foot + lean * 0.046 + along * 0.05, 0.0085, 0.006, 8), "metal")


def gun(part, side):
	# The cap over the gun's muzzle, starboard, its gas vents behind and the hole its cases leave by
	spec = SPEC["gun"]
	top, foot, rise = shape.curved(spec["top"]), shape.curved(spec["foot"]), shape.curved(spec["rise"])
	s = np.linspace(spec["top"][0][0], spec["top"][-1][0], 30)
	t = np.linspace(-1, 1, 15)
	rows = []
	for v in s:
		h = float(rise((v - s[0]) / (s[-1] - s[0]))) * spec["height"]
		p, n = side.at(np.stack([np.full(len(t), v), (top(v) + foot(v)) / 2 + (top(v) - foot(v)) / 2 * t], -1))
		rows.append(p + n[len(t) // 2] * (h * np.sqrt(np.maximum(1 - t * t, 0)) - 0.003)[:, None])
	part.add("gun", grid(np.array(rows), out=[0, 1, 0.3]))
	recess(part, "gun.vent.high", "upper", spec["vent_high"], "side", 0.014, sides="starboard")
	recess(part, "gun.vent.low", "upper", spec["vent_low"], "side", 0.014, sides="starboard")
	at, half, lean = spec["cases"]["middle"], spec["cases"]["half"], math.radians(spec["cases"]["lean"])
	turn = np.linspace(0, 2 * math.pi, 17)[:-1]
	oval = [(at[0] + half[0] * math.cos(a) * math.cos(lean) - half[1] * math.sin(a) * math.sin(lean), at[1] + half[0] * math.cos(a) * math.sin(lean) + half[1] * math.sin(a) * math.cos(lean)) for a in turn]
	recess(part, "gun.cases", "hull", oval, "plan", 0.06, "dark", sides="starboard")


def steps(part, side):
	# The two footholds' latches, port
	for k, at in enumerate(SPEC["footholds"]["at"]):
		p, n = side.one(*at)
		u = unit(np.cross(n, [0, 0, 1.0]))
		v = np.cross(n, u)
		part.add(f"foothold.{k + 1}", mirror([f for up in (-0.017, 0.017) for f in box(p + v * up, (0.034, 0.022, 0.014), u, v, 0.004)]), "chrome")


# --- on top and below ---------------------------------------------------------------
def sensors(part, above, under):
	# The warning sensors on the spine and under the nose: a low box, a window and its lens in each of its long faces
	spec = SPEC["sensor"]
	for name, at, laid, sign in (("sensor.top", spec["top"], above, 1), ("sensor.low", spec["low"], under, -1)):
		p, n = laid.one(at, 0.0)
		n = unit(n * [1, 0, 1])
		fore = unit(np.cross([0, 1.0, 0], n) * -sign)
		fore = fore if fore[0] < 0 else -fore
		out = np.array([0, 1.0, 0])
		lay = lambda a, b, h: p + fore * a + out * b + n * h
		wide, deep, roof, high = spec["half_width"], spec["half_depth"], spec["roof"], spec["height"]
		low = [lay(0, wide, -0.012), lay(deep, roof[1], -0.012), lay(deep, -roof[1], -0.012), lay(0, -wide, -0.012), lay(-deep, -roof[1], -0.012), lay(-deep, roof[1], -0.012)]
		up = [lay(0, roof[1] + 0.012, high), lay(roof[0], roof[1] * 0.98, high), lay(roof[0], -roof[1] * 0.98, high), lay(0, -roof[1] - 0.012, high), lay(-roof[0], -roof[1] * 0.98, high), lay(-roof[0], roof[1] * 0.98, high)]
		part.add(name, flat(up, n))
		middle = p
		for i in range(6):
			j = (i + 1) % 6
			quad = np.array([low[i], low[j], up[j], up[i]])
			face = flat(quad, quad.mean(0) - middle)
			if i in (1, 4):   # a long face: its window let in, a lens behind it
				a, b, c, d = quad
				u, v = unit(b - a), unit((c + d) / 2 - (a + b) / 2)
				m = quad.mean(0)
				w = unit(np.cross(u, v))
				w = w if w @ (m - middle) > 0 else -w
				hole = [m + u * x + v * y for x, y in ((-0.072, -0.02), (0.072, -0.02), (0.072, 0.022), (-0.072, 0.022))]
				for x, y in ((0, 1), (1, 2), (2, 3), (3, 0)):
					corner = [quad[x], quad[y], hole[y], hole[x]]
					part.add(f"{name}.face.{i}", flat(corner, w))
					part.add(f"{name}.wall.{i}", flat([hole[x], hole[y], hole[y] - w * 0.02, hole[x] - w * 0.02], m - (hole[x] + hole[y]) / 2), "chrome")
				part.add(f"{name}.glass.{i}", flat([h - w * 0.02 for h in hole], w), "lens")
				part.add(f"{name}.lens.{i}", lathe(m + u * 0.03 - w * 0.021, w, [(0, 0), (0, 0.019), (0.007, 0.017), (0.012, 0.010), (0.014, 0)], 16), "ball")
			else:
				part.add(f"{name}.side.{i}", face)


def vents(nodes, part, above):
	# Air outlets and intakes along the top
	spec = SPEC["vents"]
	canopy = nodes["canopy"].part
	recess(canopy, "vent.cabin", "canopy", spec["cabin"], "plan", 0.012, where=lambda p, n: n[2] > 0.1)
	recess(part, "vent.equipment", "upper", spec["equipment"], "plan", 0.012)
	p, n = above.at(spec["spine"])
	blades = []
	for k in np.linspace(0.12, 0.88, 6):   # its louvres, laid across
		a, b = p[0] + (p[1] - p[0]) * k, p[3] + (p[2] - p[3]) * k
		m = (n[0] + n[2]) / 2
		q = np.array([a - n[0] * 0.003, b - n[2] * 0.003, b - n[2] * 0.026 - [0.022, 0, 0], a - n[0] * 0.026 - [0.022, 0, 0]])
		thick = unit(np.cross(q[1] - q[0], q[3] - q[0])) * 0.003
		thick = thick if thick[0] > 0 else -thick
		blades += flat(q, thick) + flat(q - thick, -thick)
		for i in range(4):      # and its edges, so that no view finds its inside
			one, two = q[i], q[(i + 1) % 4]
			blades += flat([one, two, two - thick, one - thick], (one + two) / 2 - q.mean(0))
	recess(part, "vent.spine", "upper", spec["spine"], "plan", 0.035, "dark", sides="port", extra=[("blades", blades, "metal")])
	recess(part, "vent.fin", "upper", spec["fin"], "plan", 0.02)
	at, r = spec["engine"]["middle"], spec["engine"]["radius"]
	recess(part, "vent.engine", "upper", [(at[0] + r * math.cos(a), at[1] + r * math.sin(a)) for a in np.arange(6) * math.pi / 3], "plan", 0.006, "metal", "starboard", wall="burner")
	p, n = above.one(*spec["light"])
	part.add("light.spine", lathe(p - n * 0.004, n, [(0, 0), (0, 0.024), (0.01, 0.024), (0.012, 0.018), (0.026, 0.013), (0.031, 0)], 16), "flash")
	for k, at in enumerate(spec["scoops"]):   # small raised outlets, open aft
		long, half, high = 0.15, 0.045, 0.032
		q, m = above.at([(at[0], at[1]), (at[0] + long, at[1] - half), (at[0] + long, at[1] + half), (at[0] + long, at[1])])
		tip, a, b, top = q[0] - m[0] * 0.004, q[1] - m[1] * 0.004, q[2] - m[2] * 0.004, q[3] + m[3] * high
		one, two = a + (top - a) * 0.92 + (b - a) * 0.12, b + (top - b) * 0.92 + (a - b) * 0.12
		faces = flat([tip, one, two], m[3]) + flat([tip, a, one], a - b) + flat([tip, b, two], b - a)
		both(part, f"scoop.small.{k + 1}", faces)
		both(part, f"scoop.small.{k + 1}.mouth", flat([a, b, two, one], [1, 0, 0]), "dark")


def nacelles(part):
	# The grilles under and beside the intakes' ducts
	spec = SPEC["grilles"]
	recess(part, "grille.under", "cowl", spec["under"], "plan", 0.01, "grid", where=lambda p, n: n[2] < -0.5)
	for skin in ("intake", "cowl"):
		try:
			recess(part, "grille.side." + skin, skin, spec["side"], "side", 0.01, "grid", where=lambda p, n: n[1] > 0.4 and 1.7 < p[1] < 2.2)
		except ValueError:
			pass   # the outline may lie on one of the two alone
	for k, outline in enumerate(spec["inner"]):
		recess(part, f"grille.inner.{k + 1}", "cowl", outline, "side", 0.01, "grid", where=lambda p, n: n[1] < -0.8 and p[1] < 0.8)


# --- the fins' fairings, their mouths ---------------------------------------------------
def mouth(side):
	# One fairing's front rings, the first the edge of its open air mouth, drawn to starboard: (rings, the dark throat,
	# its splitter, the edge's own thickness)
	spec, edge = SPEC["mouth"], shape.AFT["fairing"]["mouth"][side]
	rings = list(shape.fairing(np.linspace(edge["from"], edge["to"], 14), side))
	lip = rings[0]
	middle = lip.mean(0)
	inner = [lip + (middle - lip) * k + [aft, 0, 0] for k, aft in ((0.05, 0.004), (0.09, 0.09), (0.2, 0.28))]
	axis = middle + [0.15, 0, 0]
	throat = [f if f[:, 3:6].mean(0) @ ((axis - f[:, :3].mean(0)) * [0, 1, 1]) > 0 else turned([f])[0] for f in grid(np.array(inner), inside=axis, closed=True)]
	throat += fan(inner[-1], [-1, 0, 0])
	a, b = np.array(spec[side], float)
	a, b = a + (b - a) * 0.06 + [0.012, 0, 0], b + (a - b) * 0.06 + [0.012, 0, 0]   # its ends inside the edge's thickness
	aft, thick = np.array([spec["deep"], 0, 0]), np.array([0, 0, 0.004])
	corner = [a, b, b + aft, a + aft]
	vane = flat([p + thick for p in corner], [0, 0, 1]) + flat([p - thick for p in corner], [0, 0, -1])
	for p, q in zip(corner, corner[1:] + corner[:1]):
		vane += flat([p + thick, q + thick, q - thick, p - thick], (p + q) / 2 - sum(corner) / 4)
	return np.array(rings), throat, vane, np.array([lip, inner[0]])


# --- edges: dischargers and lights -------------------------------------------------------
def wick(at, along, long=0.085):
	# A static discharger: a thin rod on a small foot
	a = unit(np.asarray(along, float))
	return rod(np.asarray(at) - a * 0.02, np.asarray(at) + a * 0.03, 0.006, 0.004, 6) + rod(np.asarray(at) + a * 0.03, np.asarray(at) + a * long, 0.0022, 0.0016, 5)


def trailing(faces, view, low, high, count):
	# Places along a surface's trailing edge between two offsets (plan) or heights (side): its aftmost skin there
	other = VIEWS[view][1]
	p = np.concatenate([f[:, :3] for f in faces])
	out = []
	for v in np.linspace(low, high, count):
		near = p[np.abs(p[:, other] - v) < 0.12]
		if not len(near):
			raise ValueError("no edge there")
		# the edge's line through the aftmost points of thin strips either side
		strips = [near[(near[:, other] >= a) & (near[:, other] < a + 0.06)] for a in np.arange(v - 0.12, v + 0.12, 0.06)]
		ends = np.array([q[q[:, 0].argmax()] for q in strips if len(q)])
		out.append([np.interp(v, *ends[np.argsort(ends[:, other])][:, [other, k]].T) if k != other else v for k in range(3)])
	return np.array(out)


def dischargers(nodes):
	spec = SPEC["dischargers"]
	for name, node, view, low, high, count in spec["edges"]:
		for side in ("right", "left"):
			part = nodes[f"{node}_{side}"].part
			faces = [f for label, patch_, _ in part.patches if label == name for f in patch_]
			if not faces:
				raise ValueError(f"no patch {name} on {node}_{side}")
			if side == "left":
				faces = mirror(faces)
			made = [f for at in trailing(faces, view, low, high, count) for f in wick(at, [1, 0, 0])]
			part.add("discharger", mirror(made) if side == "left" else made, "metal")
	# the white light on the port fin's trailing edge
	part = nodes["fin_left"].part
	faces = mirror([f for label, patch_, _ in part.patches if label == "fin" for f in patch_])
	at = trailing(faces, "side", spec["light"], spec["light"], 1)[0]
	part.add("light.foot", mirror(lathe(at - [0.05, 0, 0], [1, 0, 0], [(0, 0), (0, 0.004), (0.045, 0.024), (0.075, 0.026), (0.075, 0)], 16)))
	part.add("light.tail", mirror(lathe(at + [0.02, 0, 0], [1, 0, 0], [(0, 0), (0, 0.022), (0.02, 0.021), (0.034, 0.013), (0.038, 0)], 16)), "tail")


def tips(nodes):
	# The coloured lights let into the wing tips' leading edges: red to port, green to starboard
	part = nodes["body"].part
	for port in (False, True):
		end = ".port" if port else ""
		for i, (label, faces, finish) in enumerate(list(part.patches)):
			if label == "wing" + end:
				piece, rest = cut(mirror(faces) if port else faces, SPEC["tip_light"]["outline"], "plan")
				if not piece:
					raise ValueError("no wing tip under its light")
				part.patches[i] = (label, mirror(rest) if port else rest, finish)
				part.add("light.tip" + end, mirror(piece) if port else piece, "port" if port else "starboard")


# --- the parachutes' door --------------------------------------------------------------------
def parachute(nodes, Node, share, steps_, panel):
	spec = SPEC["parachute"]
	part = nodes["body"].part
	half = [(s, y) for s, y in spec["outline"]]
	pieces = [take(part, "boom", half, "plan", port, lambda p, n: n[2] > 0.2) for port in (False, True)]
	whole = pieces[0] + mirror(pieces[1])
	p = np.concatenate([f[:, :3] for f in whole])
	hinge = p[p[:, 0].argmin()]
	node = Node([hinge[0], 0, p[p[:, 0] < hinge[0] + 0.01][:, 2].min()], [0, 1, 0], None, "rotate", "parachute", np.stack([steps_, share * math.radians(spec["open"])], 1).tolist())
	if node.moved(np.array([[hinge[0] + 0.5, 0, hinge[2]]]), 0.3)[0, 2] < hinge[2]:
		node.axis = -node.axis
	panel(node, "door", whole)
	nodes["parachute_door"] = node
	depth = spec["depth"]
	walls = []
	for a, b in rim(whole):
		walls += flat([a[:3], b[:3], b[:3] - [0, 0, depth], a[:3] - [0, 0, depth]], np.array([18.0, 0, 0]) - [a[0], a[1], 0])
	part.add("parachute.well", walls, "primer")
	part.add("parachute.floor", [np.concatenate([f[:, :3] - [0, 0, depth], f[:, 3:]], 1) for f in whole], "primer")
	at = p[:, 2].mean() - depth * 0.55
	packs = Node([18.0, 0, at], None, None, "show", "parachute", [[0.0, 1.0], [1.0, 0.0]])      # gone once the door has let them out
	for sign in (-1, 1):
		packs.part.add("pack", box([18.0, sign * 0.1, at], (0.7, 0.17, depth * 0.6), bevel=0.03), "canvas")
	nodes["parachute_packs"] = packs


# --- the refuelling probe, port -----------------------------------------------------------------
def probe(nodes, Node, share, steps_, panel):
	spec = SPEC["probe"]
	part = nodes["body"].part
	side = Laid(mirror(patch(part, "upper.port")), "side")
	hole = [spec["door"]["outline"][k] for k in (0, 1, 2)] + [spec["plate"]["outline"][k] for k in (2, 3, 4, 5, 0)] + [spec["door"]["outline"][4]]
	whole = take(part, "upper", hole, "side", True)
	lid, door = cut(whole, spec["plate"]["outline"], "side")
	# the well both leave: its walls and floor
	depth = spec["well"]
	part.add("probe.well", mirror(edges(whole, depth, turned=True)), "primer")
	part.add("probe.floor", mirror(moved(whole, -depth)), "dark")
	# the long door, on its lower edge: open while the probe passes, shut again under it
	a, b = (side.one(*spec["door"]["outline"][k])[0] for k in spec["door"]["hinge"])
	node = Node(a, b - a, None, "rotate", "probe", np.stack([steps_, (shape.ease(steps_, *spec["door"]["opens"]) - shape.ease(steps_, *spec["door"]["shuts"])) * math.radians(spec["door"]["open"])], 1).tolist())
	high = side.one(*spec["door"]["outline"][1])[0]
	if (node.moved(high[None], 0.5) - high)[0, 1] < 0:
		node.axis = -node.axis
	panel(node, "door", door)
	mirrored(nodes, "probe_door", node, Node)
	# the leg, the elbow, the probe and the plate over them slide out as one
	tip, elbow = (side.one(*q) for q in (spec["tip"], spec["elbow"]))
	tip, elbow = (p - n * spec["depth"] for p, n in (tip, elbow))
	way = unit(np.array(spec["way"], float))
	node = Node(elbow, way, None, "slide", "probe", np.stack([steps_, shape.ease(steps_, *spec["share"]) * spec["stroke"]], 1).tolist())
	add = node.part.add
	along = unit(elbow - tip)
	long = float(np.linalg.norm(elbow - tip))
	for name, profile, finish in (
		("nozzle", [(0, 0), (0.004, 0.012), (0.02, 0.025), (0.043, 0.035), (0.048, 0.0375), (0.088, 0.0385), (0.088, 0)], "chrome"),
		("collar", [(0.084, 0), (0.084, 0.040), (0.105, 0.046), (0.14, 0.050), (0.16, 0.050), (0.168, 0.046), (0.168, 0)], "strut_dark"),
		("barrel", [(0.165, 0), (0.165, 0.049), (0.175, 0.053), (0.322, 0.053), (0.324, 0.0565), (0.342, 0.0565), (0.344, 0.0535), (0.432, 0.0545), (0.434, 0.059), (0.47, 0.059), (0.472, 0.046), (0.48, 0.042), (0.48, 0)], "probe"),
	):
		add(name, lathe(tip, along, profile, 28), finish)
	bend = smooth([tip + along * 0.47, tip + along * 0.60, tip + along * (long - 0.10), elbow + along * -0.02 - way * 0.004, elbow - way * 0.045], 18)
	add("elbow", tube(bend, np.interp(np.linspace(0, 1, 18), [0, 0.3, 0.6, 0.85, 1], [0.042, 0.035, 0.036, 0.046, 0.05]), 18), "probe")
	foot = elbow - way * 0.045
	add("flange", lathe(foot + way * 0.008, -way, [(0, 0), (0, 0.054), (0.012, 0.056), (0.02, 0.056), (0.02, 0)], 24), "probe")
	fore = unit(along - way * (along @ way))
	over = np.cross(way, fore)
	for k in range(8):   # its bolts
		t = k * math.pi / 4 + 0.2
		q = foot + way * 0.007 + (fore * math.cos(t) + over * math.sin(t)) * 0.048
		add(f"bolt.{k + 1}", lathe(q, way, [(0, 0), (0, 0.006), (0.008, 0.006), (0.008, 0)], 6), "chrome")
	# the leg: rounded ahead, drawn to an edge behind
	ring = [(-0.052, 0), (-0.046, 0.02), (-0.03, 0.033), (-0.008, 0.038), (0.018, 0.034), (0.04, 0.022), (0.06, 0.004), (0.06, -0.004), (0.04, -0.022), (0.018, -0.034), (-0.008, -0.038), (-0.03, -0.033), (-0.046, -0.02)]
	rows = np.array([[foot - way * h + fore * (x + spec["back"]) + over * y for x, y in ring] for h in (0.01, spec["leg"] / 2, spec["leg"])])
	add("leg", grid(rows, inside=rows.mean((0, 1)), closed=True) + fan(rows[-1], -way), "strut")
	peg = foot - fore * 0.085
	add("latch", box(peg + way * 0.01, (0.05, 0.03, 0.03), fore, over, 0.006) + rod(peg, peg - way * 0.06, 0.012, bevel=0.003), "strut_dark")
	panel(node, "plate", lid)
	for x, y in ((-0.05, -0.04), (0.05, 0.045), (0.06, -0.03)):   # what carries the plate on the elbow
		at = elbow + along * x * 0.6 + over * y * 0.2
		add("carrier", rod(at, at + way * (spec["depth"] * 0.9), 0.012, columns=8), "probe")
	mirrored(nodes, "probe_leg", node, Node)


def mirrored(nodes, name, node, Node):
	# A node drawn on the starboard side, put to port
	flip = np.array([1, -1, 1]) if node.motion == "slide" else np.array([-1, 1, -1])
	out = Node(node.pivot * [1, -1, 1], node.axis * flip, node.parent, node.motion, node.drive, node.keys)
	for label, faces, finish in node.part.patches:
		out.part.add(label, mirror(faces), finish)
	nodes[name] = out


def build(nodes, Node, share, steps_, panel):
	part = nodes["body"].part
	side, above = Laid(patch(part, "upper"), "side"), Laid(patch(part, "upper"), "plan")
	low, under = Laid(patch(part, "hull"), "side"), Laid(patch(part, "hull"), "plan", -1)
	windows(part, side)
	vanes(part, low)
	steps(part, side)
	sensors(part, above, under)
	gun(part, side)
	vents(nodes, part, above)
	nacelles(part)
	probe(nodes, Node, share, steps_, panel)
	parachute(nodes, Node, share, steps_, panel)
	tips(nodes)
	dischargers(nodes)
