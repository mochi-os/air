# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands on the Arleigh Burke's hull and houses from layout.fittings: covers,
# windows, louvres, rafts, rails, nets, boats, the forecastle's gear and the
# hangars' doors. The ship's axes, heights above her black band (ship.py).
import math

import numpy as np

import ship
from mast import beam
from shape import Face, Mesh, UP, box, inset, lathe, loft, plate, prism, rail, rectangle, rounded, sweep, tube, unit

F = ship.L["fittings"]
at = lambda *p: np.array(p, float)


# --- walls to lay things on -------------------------------------------------

def casing(name):
	z0, lean, taper, x0 = ship.L["stacks"][name]["side"]
	return lambda x, y: z0 - lean * (y - 10) + taper * (x - x0)


def quarter(name):
	# The after house's side, straight between its foot and its head
	low, high = ship.AFTER["heights"]
	lines = [ship.line(ship.AFTER[k][name]) for k in ("foot", "head")]
	return lambda x, y: lines[0](x) + (lines[1](x) - lines[0](x)) * (y - low) / (high - low)


HOUSE = lambda x, y: ship.house_side(y)
FORE, AFT = casing("fore"), casing("aft")
PORT, STARBOARD = quarter("port"), quarter("starboard")


class Wall:
	# A side z(x, y) to port (-1) or starboard (1), and the flat face lying on it at a point
	def __init__(self, z, s):
		self.z, self.s = z, s

	def on(self, x, y):
		return at(x, y, self.s * self.z(x, y))

	def face(self, x, y):
		a, b = self.on(x + 0.05, y) - self.on(x - 0.05, y), self.on(x, y + 0.05) - self.on(x, y - 0.05)
		n = np.cross(a, b)
		return Face(self.on(x, y), n if n[2] * self.s > 0 else -n)

	def quad(self, x0, x1, y0, y1, slope=0.0):
		# A face at its middle and its outline there; `slope`: how far its head leans forward
		d = slope / 2
		face = self.face((x0 + x1) / 2, (y0 + y1) / 2)
		return face, [np.array(face.flat(self.on(x, y))) for x, y in ((x0 - d, y0), (x1 - d, y0), (x1 + d, y1), (x0 + d, y1))]


def bent(points, steps=5):
	# A smooth run through points (a hose, a pipe's bend), its ends kept
	p = [np.asarray(q, float) for q in points]
	p = [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
	out = []
	for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
		for t in np.arange(steps) / steps:
			out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
	return out + [p[-2]]


def louvre(face, outline, radius=0.2, pitch=0.0635, paint="grey"):
	# A framed opening behind upright slats, each a third of its pitch wide and leaning aft from its foot half as far:
	# plating's own grey from ahead, dark from astern (references/research/marking/louvres.py measured both, and the pitch)
	inner = rounded(outline, radius, 4)
	mesh = face.ring(rounded(inset(outline, -0.08), radius + 0.06, 4), inner, 0.05)
	mesh += face.slab(inner, 0.008, 0.02, "dark")
	(a, b, c, d) = [np.asarray(q) for q in outline]
	wide = float(np.linalg.norm(b - a))
	count = max(2, int(round(wide / pitch)))
	ahead = (b - a) @ face.flat(face.origin + (1, 0, 0)) > 0   # the outline runs toward the bow
	near, far = (0.044, 0.012) if ahead else (0.012, 0.044)
	for k in range(count):
		t = (k + 0.3) / count
		e = t + 0.33 / count
		# short at the rounded corners
		cut = lambda q: 0.0 if radius < q * wide < wide - radius else (radius - math.sqrt(max(0.0, radius ** 2 - (radius - min(q, 1 - q) * wide) ** 2))) / float(np.linalg.norm(d - a))
		points = [(a + (b - a) * q + ((d + (c - d) * q) - (a + (b - a) * q)) * v, h) for q, v, h in ((t, cut(t), near), (e, cut(e), far), (e, 1 - cut(e), far), (t, 1 - cut(t), near))]
		slat = Mesh().add([face.at(*q, h) for q, h in points], [(0, 1, 2, 3)], paint)
		mesh += ship.facing(slat, lambda q: face.normal)
	return mesh


def hood(wall, x0, x1, low0, low1, y0, y1, deep):
	# A cowl on a wall: its head against the plating, its mouth open downward
	n = wall.face((x0 + x1) / 2, y0).normal * (1, 0, 1)
	n = unit(n) * deep
	sides = [[wall.on(top, y1), wall.on(low, y0) - n * 0.03, wall.on(low, y0) + n] for top, low in ((x0, low0), (x1, low1))]
	mesh = loft(sides, "grey")
	c = [sides[0][1], sides[0][2], sides[1][2], sides[1][1]]
	middle = sum(c) / 4
	return mesh + ship.facing(Mesh().add([middle + (p - middle) * 0.9 - UP * 0.006 for p in c], [(0, 1, 2, 3)], "dark"), lambda q: -UP)


def torus(centre, axis, radius, thick, paint, around=20, across=8):
	from shape import basis
	u, v, n = basis(axis, UP if abs(unit(axis)[1]) < 0.9 else (1, 0, 0))
	points = []
	for i in range(around):
		out = u * math.cos(2 * math.pi * i / around) + v * math.sin(2 * math.pi * i / around)
		points += [np.asarray(centre, float) + out * (radius + thick * math.cos(2 * math.pi * k / across)) + n * thick * math.sin(2 * math.pi * k / across) for k in range(across)]
	faces = [(i * across + k, ((i + 1) % around) * across + k, ((i + 1) % around) * across + (k + 1) % across, i * across + (k + 1) % across) for i in range(around) for k in range(across)]
	return Mesh().add(points, faces, paint, True).outward()


def ladder(a, b, out, wide=0.42, step=0.32, paint="grey"):
	# Two stiles and their rungs from a to b, standing off along `out`
	a, b, out = np.asarray(a, float) + unit(out) * 0.16, np.asarray(b, float) + unit(out) * 0.16, unit(out)
	across = unit(np.cross(b - a, out)) * wide / 2
	mesh = Mesh()
	for s in (1, -1):
		mesh += tube(a + across * s, b + across * s, 0.024, segments=6, paint=paint)
	count = int(np.linalg.norm(b - a) / step)
	for k in range(count + 1):
		p = a + (b - a) * (k + 0.3) / (count + 0.6)
		mesh += tube(p - across, p + across, 0.014, segments=5, paint=paint)
		if k % 6 == 1:
			for s in (1, -1):
				mesh += tube(p + across * s, p + across * s - out * 0.2, 0.018, segments=5, paint=paint)
	return mesh


def stairs(head, foot, wide=0.75):
	# An inclined ladder: strings, treads and a rail each side
	head, foot = np.asarray(head, float), np.asarray(foot, float)
	along = unit(head - foot)
	level = unit(np.cross(UP, along))
	mesh = Mesh()
	for s in (1, -1):
		a, b = foot + level * s * wide / 2, head + level * s * wide / 2
		mesh += beam(a, b, 0.05, 0.18, up=UP)
		mesh += sweep([a + UP * 0.05, a + UP * 0.95 + along * 0.2, b + UP * 0.95, b + UP * 0.02], 0.02, 6, "rail")
		mesh += tube((a + b) / 2, (a + b) / 2 + UP * 0.95, 0.02, segments=6, paint="rail")
	count = int((head - foot)[1] / 0.24)
	flat = unit(along * (1, 0, 1))
	for k in range(1, count):
		mesh += box(foot + (head - foot) * k / count, (0.22, 0.03, wide), (flat, UP, level), "deck")
	return mesh


# --- the houses' walls ------------------------------------------------------

def covers():
	mesh = Mesh()
	for x, y, z, r, foot, count in F["domes"]:
		for s in ((1, -1) if count == 2 else (1,)):
			c = (x, y, z * s)
			# as the photos show them: two on her stacks and the port one on the hangar in the ship's grey, the starboard one there white
			tone = "panel" if x > 28 else "radome" if x > 12 else "white" if -51 < x < -45 else "grey"
			arc = [(r * math.sin(t), r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 11)]
			arc[-1] = (r, 0)
			if x > 28:      # the ball ahead of the bridge, on its neck
				low = [(r * math.sin(t), r * math.cos(t)) for t in np.linspace(-1.25, -0.13, 7)]
				mesh += lathe(c, UP, [(foot - y, 0.40), (foot - y + 0.12, 0.27)] + low + [(-0.04, r + 0.015), (0.04, r + 0.015)] + arc[1:], 32, ["grey"] * 10 + [tone] * 10)
			else:
				mesh += lathe(c, UP, [(foot - y - (0.15 if x < -45 and foot < 9 else 0), r * 0.86), (foot - y + 0.08, r * 0.86), (foot - y + 0.08, r * 0.82), (-0.05, r * 0.985), (-0.05, r + 0.015), (0.0, r + 0.015)] + arc, 36, ["grey"] * 6 + [tone] * 10)
	return mesh


def windows():
	w, b, mesh = F["windows"], ship.HOUSE["bridge"], Mesh()
	low, high = w["heights"]
	y0, y1 = b["heights"][:2]
	edge = lambda k, y: at(b["sill"][k][0] + (b["eave"][k][0] - b["sill"][k][0]) * (y - y0) / (y1 - y0), y, b["sill"][k][1] + (b["eave"][k][1] - b["sill"][k][1]) * (y - y0) / (y1 - y0))

	def pane(corners, away):
		c = sum(corners) / 4
		n = np.cross(corners[1] - corners[0], corners[3] - corners[0])
		face = Face(c, n if n @ away > 0 else -n)
		outline = rounded([face.flat(p) for p in corners], 0.05, 2)
		return face, face.ring(rounded(inset([face.flat(p) for p in corners], -0.05), 0.08, 2), outline, 0.03) + face.slab(outline, 0.008, 0.02, "glass", "glass")
	z = w["front"]
	for k in range(0, len(z), 2):
		x = lambda y: edge(0, y)[0]
		face, m = pane([at(x(y), y, q) for q, y in ((z[k], low), (z[k + 1], low), (z[k + 1], high), (z[k], high))], at(1, 0, 0))
		mesh += m
		if k // 2 in w["round"]:
			mesh += torus(face.at(0, 0, 0.015), face.normal, 0.23, 0.014, "steel", 24, 5)
	half = Mesh()
	along = lambda t, y: edge(0, y) + (edge(1, y) - edge(0, y)) * t
	half += pane([along(t, y) for t, y in ((0.1, low), (0.9, low), (0.9, high), (0.1, high))], at(1, 0, 1))[1]
	z = lambda y: edge(1, y)[2]
	for a, c in zip(w["side"][::2], w["side"][1::2]):
		half += pane([at(x, y, z(y)) for x, y in ((a, low), (c, low), (c, high), (a, high))], at(0, 0, 1))[1]
	# the pilothouse's side door
	a, c = w["door"]
	face = Face(at((a + c) / 2, 15.9, z(15.9)), (0, 0, 1))
	half += door(face, c - a, 0.8)
	mesh += half
	mesh += half.mirrored()
	# a rain gutter over them, all round
	path = [edge(k, y1 + 0.02) + at(0.03 * (k == 0), 0, 0.03 * (k > 0)) for k in (0, 1, 2)]
	mesh += sweep([p * (1, 1, -1) for p in path[::-1]] + path, 0.03, 6, "grey")
	return mesh


def door(face, wide, tall):
	# A watertight door: a raised plate, its frame and dogs
	w, h = abs(wide) / 2, tall / 2
	outer, inner = rectangle(-w, -h, w, h, min(0.18, w * 0.5)), rectangle(-w + 0.06, -h + 0.06, w - 0.06, h - 0.06, min(0.14, w * 0.4))
	mesh = face.ring(outer, inner, 0.05) + face.slab(inner, 0.025, 0.01)
	for v in (-0.6, 0.0, 0.6):
		mesh += box(face.at(w * 0.86, v * h, 0.06), (0.16, 0.03, 0.03), (face.right, face.up, face.normal), "steel")
	return mesh


def walls():
	mesh = Mesh()
	for s in (1, -1):
		house, fore, aft = Wall(HOUSE, s), Wall(FORE, s), Wall(AFT, s)
		after = Wall(PORT if s < 0 else STARBOARD, s)
		for name, wall, slope in (("house", house, 0.0), ("fore", fore, 0.0), ("aft", aft, 0.0), ("low", aft, 0.28)):
			g = F["louvres"][name]
			for x0, x1 in g["x"]:
				mesh += louvre(*wall.quad(x0, x1, *g["y"], slope))
		if s < 0:
			for x0, x1, y0, y1 in F["grilles"]:
				mesh += louvre(*after.quad(x0, x1, y0, y1), 0.1)
			for h in F["hoods"]:
				mesh += hood(after, *h)
		for x0, x1, y0, y1, deep in F["boxes"]["port" if s < 0 else "starboard"]:
			face, outline = (house if x0 > 0 else after).quad(x0, x1, y0, y1)
			mesh += face.slab(outline, deep, 0.05)
		# doors along the main deck, the launchers' deck and under the bridge wing
		for wall, x, y in ((after, -9.6, 6.45), (aft, -9.4, 9.65)):
			mesh += door(wall.face(x, y), 0.8, 1.85)
		# and one into the close-in gun's seat
		mesh += door(Face(at(-26.45, 9.55, s * ship.L["stacks"]["block"]["z"]), (0, 0, s)), 0.8, 1.78)
		# the ship's badge on the fore stack
		x, y, a, b = F["badge"]
		face = fore.face(x, y)
		ring = lambda k: [np.array((a * k * math.cos(t), a * k * math.sin(t) + (b - a) * k * (1 if t < math.pi else -1))) for t in np.linspace(0, 2 * math.pi, 28, endpoint=False) + math.pi / 28]
		mesh += face.slab(ring(1), 0.05, 0.02, "badge", "grey")
		# a rubbing of pipes and lamps down the after house
		if s < 0:
			for x in (-6.9, -14.6, -22.4, -26.9):
				mesh += lamp(after.face(x, 8.0))
	# the grilles in the slanting walls
	shelf = ship.HOUSE["shelf"]
	x0, z0, run = shelf["slant"]
	for s in (1, -1):
		for x, y in ((3.40, 8.02), (2.17, 7.86)):
			face = Face(at(x, y, s * (z0 + (x - x0) / run)), (-1, 0, s * run))
			mesh += louvre(face, rectangle(-0.16, -0.3, 0.16, 0.3), 0.05)
	return mesh


def lamp(face, size=0.16):
	# A deck light in its cage, thrown down
	mesh = box(face.at(0, 0, 0.12), (size, size, 0.24), (face.right, face.up, face.normal))
	return mesh + box(face.at(0, -size * 0.6, 0.18), (size * 0.8, 0.06, 0.16), (face.right, face.up, face.normal), "lights")


# --- the bridge's front -----------------------------------------------------

def front():
	f, b, mesh = F["front"], ship.HOUSE["balcony"], Mesh()
	# the balcony round the box under the windows
	y = b["height"]
	# (it runs on down the port side alone)
	outline = [(28.5, 0), (b["back"], -b["root"]), (b["front"], -b["side"]), (b["front"], b["starboard"]), (32.7, b["starboard"]), (31.5, 0)]
	mesh += prism(outline, y - 0.22, y, ends=("grey", "deck"))
	mesh += rail([at(b["back"] + 0.05, y, 0.05 - b["root"]), at(b["front"] - 0.06, y, 0.05 - b["side"]), at(b["front"] - 0.06, y, b["starboard"] - 0.05), at(33.0, y, b["starboard"] - 0.05)], 1.12, spacing=1.85)
	for z in (-3.0, -1.33, 1.44):
		mesh += loft([[(32.6, y - 0.2, z + d), (b["front"] - 0.1, y - 0.2, z + d), (32.6, y - 0.85, z + d)] for d in (-0.045, 0.045)])
	# the sloping screen from the box's head up to the house
	(x0, y0, z0), (x1, y1, z1) = f["screen"]
	mesh += loft([[(x0, y0 - 0.05, z0 * s), (x0, y0, z0 * s), (x1, y1, z1 * s), (27.5, y1, z1 * s), (27.5, y0 - 0.05, z1 * s)] for s in (-1, 1)], ["grey", "dark", "grey", "grey", "grey"])
	corners = [at(x0, y0, z0), at(x1, y1, z1), at(x1, y1, -z1), at(x0, y0, -z0)]
	for t in (0.2, 0.4, 0.6, 0.8):
		mesh += tube(corners[0] + (corners[3] - corners[0]) * t, corners[1] + (corners[2] - corners[1]) * t, 0.015, segments=5, paint="panel")
	# on the box's sides: a door and a hatch over the balcony, two hoses under it, rungs by the house
	h = ship.HOUSE["front_box"]
	for s in (1, -1):
		edge = lambda y, x, z: at(x if np.isscalar(x) else np.interp(y, h["heights"], x), y, s * np.interp(y, h["heights"], z))
		def on(x, y):
			a, c = edge(y, 27.6, h["root"]), edge(y, [q[0] for q in h["front"]], [q[1] for q in h["front"]])
			return a + (c - a) * ((x - a[0]) / (c[0] - a[0]))
		def look(x, y):
			n = np.cross(on(x, y + 0.1) - on(x, y), on(x + 0.1, y) - on(x, y))
			return Face(on(x, y), n * np.sign(n[2] * s))
		mesh += door(look(*f["side_door"]), 0.75, 1.55) + door(look(*f["side_hatch"]), 0.6, 0.95)
		for x, q in f["hoses"] if s < 0 else ():
			mesh += hose(look(x, q))
	for y, z in f["hung"]:
		mesh += hose(Face(at(ship.front(y)[0], y, z), (0.99, 0.15, 0)))
	z, low, high = f["steps"]
	for q in np.linspace(low, high, 4):
		mesh += rung(at(ship.front(q)[0], q, -z), (1, 0, 0))
	mesh += sweep(bent([np.array(p) for p in f["pipe"]]), 0.16, 12, "grey")
	# the ball's bracket
	loops = [[(x, low, za), (x, high, za), (x, high, zb), (x, low, zb)] for x, high, low, za, zb in (f["pad"]["wall"], f["pad"]["front"])]
	mesh += loft(loops)
	# rungs up the front, a whip on its bracket beside them
	z, low, high = f["rungs"]
	wall = lambda y: at(ship.front(y)[0], y, 0)
	for q in np.arange(low, high, 0.335):
		p = wall(q) + at(0, 0, z)
		mesh += sweep([p + at(0, 0, -0.2), p + at(0.13, 0, -0.2), p + at(0.13, 0, 0.2), p + at(0, 0, 0.2)], 0.014, 5)
	p = wall(14.0) + at(0.12, 0, 0.04)
	mesh += box(p, (0.36, 0.08, 0.4)) + tube(p, p + UP * 1.0, 0.02, segments=6)
	# the arm over the pilothouse with her masthead light, and four hooded lamps
	y, long, half = f["arm"]
	mesh += loft([[(27.0, y - 0.32, z), (27.0, y, z), (27.0 + long, y, z), (27.0 + long, y - 0.1, z)] for z in (-half, half)])
	mesh += box((27.0 + long - 0.5, y + 0.14, 0), (0.24, 0.28, 0.28), paint="steel") + box((27.0 + long - 0.4, y + 0.15, 0), (0.1, 0.14, 0.16), paint="lights")
	for z, q in f["hoods"]:
		mesh += loft([[(27.0, q + 0.22, z + d * 0.4), (27.0, q - 0.12, z + d), (27.62, q - 0.12, z + d)] for d in (-0.28, 0.28)])
	# lamps along the box's brow
	for z in (-2.3, 2.3, -0.55):
		mesh += lamp(Face((32.62, 11.95, z), (1, 0.3, 0)), 0.2)
	# searchlights abreast the pilothouse
	for x, y, z in F["searchlights"]:
		mesh += searchlight(at(x, y, z), at(1, 0.05, 0.35 * np.sign(z)))
	return mesh


def rung(p, way, wide=0.36, out=0.14):
	way = unit(way)
	across = unit(np.cross(UP, way)) * wide / 2
	return sweep([p - across, p - across + way * out, p + across + way * out, p + across], 0.014, 5)


def shoulders():
	# What hangs on the first level's front, abaft the forward launchers
	f, mesh = F["shoulder"], Mesh()
	level = lambda y, z: at(ship.shoulder(y)[0][0], y, z)
	for t0, t1, b0, b1, top, low in f["cowls"]:   # deep at the foot, open below
		sides = [[level(top, t), level(low, b), level(low, b) + at(0.5, 0.1, 0), level(top, t) + at(0.1, -0.03, 0)] for t, b in ((t0, b0), (t1, b1))]
		mesh += loft(sides)
		c = [sides[0][1], sides[0][2], sides[1][2], sides[1][1]]
		middle = sum(c) / 4
		mesh += ship.facing(Mesh().add([middle + (p - middle) * 0.9 - UP * 0.01 for p in c], [(0, 1, 2, 3)], "dark"), lambda q: -UP)
	for z0, z1, top, low in f["boxes"]:
		mesh += loft([[(level(y, 0)[0] - 0.05, y, z) for z in (z0 + d, z1 - d)] + [(level(y, 0)[0] + 0.3, y, z) for z in (z1 - d, z0 + d)] for y, d in ((low, 0.0), (top, -0.05))])
	# the ship's bell under its own small roof
	z, y, wide = f["bell"]
	x = level(y, 0)[0]
	mesh += box((x + 0.24, y, z), (0.5, 0.05, wide))
	for s in (1, -1):
		mesh += loft([[(x - 0.02, y, z + s * (wide / 2 - 0.1) + d), (x + 0.44, y, z + s * (wide / 2 - 0.1) + d), (x, y - 0.5, z + s * (wide / 2 - 0.1) + d)] for d in (-0.015, 0.015)])
	mesh += lathe((x + 0.26, y - 0.04, z), (0, -1, 0), [(0, 0.03), (0.05, 0.09), (0.14, 0.13), (0.26, 0.15), (0.34, 0.21), (0.36, 0.21), (0.3, 0.1), (0.2, 0)], 20, "bronze")
	y, z = f["ring"]
	mesh += torus(level(y, z) + at(0.08, 0, 0), (1, 0.13, 0), 0.34, 0.075, "ring")
	head, foot, wide = f["ladder"]
	mesh += stairs(head, foot, wide)
	# the slanting walls, alike each side
	half = Mesh()
	def seat(x, y):
		a, b = [q * (1, 1, -1) for q in ship.shoulder(y)]
		c = ship.shoulder(y + 0.1)[0] * (1, 1, -1)
		n = unit(np.cross(b - a, c - a))
		return Face(a + (b - a) * (x - a[0]) / (b[0] - a[0]), n if n[0] > 0 else -n)
	x0, x1, y, out = f["canopy"]
	a, b = seat(x0, y), seat(x1, y)
	half += loft([[q.origin, q.origin + a.normal * out, q.origin + a.normal * out + UP * 0.17, q.origin + UP * 0.17] for q in (a, b)])
	for t in (0.02, 0.5, 0.98):
		q, along = a.origin + (b.origin - a.origin) * t, unit(b.origin - a.origin)
		half += loft([[q + along * d, q + a.normal * (out - 0.06) + along * d, q - UP * 0.42 + along * d] for d in (-0.02, 0.02)])
	xs, y = f["valves"]
	a, b = seat(xs[0] + 0.1, y - 0.12), seat(xs[-1] - 0.1, y - 0.12)
	half += tube(a.at(0, 0, 0.16), b.at(0, 0, 0.16), 0.06, segments=10, paint="red") + tube(b.at(0, 0, 0.16), b.at(0, -0.7, 0.16), 0.06, segments=10)
	for x in xs:
		q = seat(x, y)
		half += lathe(q.at(0, -0.12, 0.16), q.normal, [(0, 0.05), (0.14, 0.05), (0.15, 0.09), (0.24, 0.09), (0.25, 0)], 12, "red") + lathe(q.at(0, 0.0, 0.16), UP, [(-0.1, 0.03), (0.08, 0.03), (0.08, 0.1), (0.11, 0.1), (0.11, 0)], 12, "red")
	xs, y = f["taps"]
	for x in xs:
		q = seat(x, y)
		half += box(q.at(0, 0.02, 0.08), (0.1, 0.12, 0.18), (q.right, q.up, q.normal)) + lathe(q.at(0, -0.03, 0.14), unit(q.normal - UP * 0.6), [(0, 0.045), (0.16, 0.06), (0.17, 0)], 10, "steel")
	x, y, wide, tall = f["door"]
	q = seat(x, y)
	half += door(q, wide, tall) + lathe(q.at(0, 0.42, 0), q.normal, [(0, 0.12), (0.06, 0.12), (0.06, 0.08), (0.03, 0.08), (0.03, 0)], 16, ["steel"] * 3 + ["glass"])
	x, y = f["frame"]   # the bar the door is held open by, and its pipe
	q = seat(x, y)
	half += sweep(bent([q.at(-0.25, 0.92, 0.0), q.at(-0.25, 0.92, 0.07), q.at(-0.08, 0.92, 0.07), q.at(0, 0.8, 0.07), q.at(0, 0, 0.07), q.at(0, -0.8, 0.07), q.at(0.1, -0.92, 0.07)], 3), 0.03, 7)
	x, y = f["locker"]
	q = seat(x, y)
	half += box(q.at(0, 0, 0.12), (0.52, 0.32, 0.3), (q.right, q.up, q.normal))
	x, y = f["lamp"]
	half += lamp(seat(x, y), 0.1)
	# on the wall under the forward arrays: a supply hood, boxes, a pipe's mouth and rungs by its after edge
	g = f["wall"]
	def on(x, y):
		a, b = ship.front(y) * (1, 1, -1), ship.corner(y) * (1, 1, -1)
		n = unit(np.cross(b - a, ship.front(y + 0.1) * (1, 1, -1) - a))
		return Face(a + (b - a) * (x - a[0]) / (b[0] - a[0]), n if n[0] > 0 else -n)
	x, low, high, wide, deep = g["supply"]
	q, tall = on(x, low), high - low
	half += loft([[q.at(-wide / 2, 0, -0.02), q.at(-wide / 2, 0, deep), q.at(-wide / 2, tall, deep * 0.6), q.at(-wide / 2, tall, -0.02)], [q.at(wide / 2, 0, -0.02), q.at(wide / 2, 0, deep), q.at(wide / 2, tall, deep * 0.6), q.at(wide / 2, tall, -0.02)]])
	lid = Face((q.at(0, 0, deep) + q.at(0, tall, deep * 0.6)) / 2, np.cross(q.right, unit(q.at(0, tall, deep * 0.6) - q.at(0, 0, deep))))
	half += lid.slab(rectangle(-0.33, -0.18, 0.33, 0.42, 0.06), 0.02) + lid.slab(rectangle(-wide / 2, -0.5, wide / 2, -0.32), 0.03, paint="white")
	for x, y, wide, tall, deep in g["boxes"]:
		q = on(x, y)
		half += box(q.at(0, 0, deep / 2), (wide, tall, deep), (q.right, q.up, q.normal))
	q = on(*g["pipe"])
	half += box(q.at(0, 0, 0.08), (0.24, 0.3, 0.18), (q.right, q.up, q.normal)) + lathe(q.at(0, 0, 0.12), q.normal, [(0, 0.09), (0.12, 0.09), (0.12, 0.06), (0.06, 0.06), (0.06, 0)], 14, ["grey"] * 3 + ["dark"])
	x, ys = g["rungs"]
	for y in ys:
		q = on(x, y)
		half += rung(q.origin, q.normal)
	x, y, z0, z1 = g["rail"]
	half += rail([at(x, y, -z0), at(x, y, -z1)], 0.95, spacing=0.9)
	for s, name in ((1, "port"), (-1, "starboard")):
		x, y, wide, tall, deep = g["wedge"][name]
		q = on(x, y)
		one = loft([[q.at(u, -tall / 2, -0.02), q.at(u, -tall / 2, d), q.at(u, tall / 2, d), q.at(u, tall / 2, -0.02)] for u, d in ((-wide / 2, 0.06), (0, deep), (wide / 2, deep))])
		mesh += one if s > 0 else one.mirrored()
	# her side's plate faired down to the deck edge
	r, y0 = f["fillet"], ship.LINE(28.9)
	arc = [(28.9 + r * (1 - math.sin(t)), y0 + r * (1 - math.cos(t))) for t in np.linspace(0, math.pi / 2, 8)]
	half += loft([[(x, y, -(ship.house_side(y) - d)) for x, y in [(28.7, y0 - 0.05)] + [(28.9 + r, y0 - 0.05)] + arc + [(28.7, y0 + r)]] for d in (0.0, 0.1)])
	return mesh + half + half.mirrored()


def searchlight(p, way):
	way = unit(way)
	across = unit(np.cross(way, UP))
	mesh = lathe(p - way * 0.2, way, [(0, 0.10), (0.06, 0.18), (0.34, 0.21), (0.38, 0.21), (0.38, 0.18), (0.36, 0)], 18, ["grey"] * 4 + ["glass"])
	for s in (1, -1):
		mesh += sweep([p + across * 0.23 * s, p + across * 0.23 * s - UP * 0.3, p - UP * 0.34], 0.02, 5)
	return mesh + tube(p - UP * 0.75, p - UP * 0.32, 0.045, segments=8)


def hose(face):
	# A fire hose doubled over its rack, its two ends brought together at the nozzle
	mesh = Mesh()
	for half, low, high in ((0.20, -0.30, 0.30), (0.10, -0.24, 0.24)):
		arch = [face.at(half * math.cos(t), high - half + half * math.sin(t), 0.10) for t in np.linspace(math.pi, 0, 9)]
		mesh += sweep([face.at(-half * 0.35, low, 0.09), face.at(-half, low + 0.2, 0.09)] + arch + [face.at(half, low + 0.2, 0.09), face.at(half * 0.35, low, 0.09)], 0.052, 7, "red")
	mesh += tube(face.at(0.05, -0.28, 0.09), face.at(0.10, -0.46, 0.09), 0.045, 0.025, 8, "dark")
	return mesh + face.slab(rectangle(-0.15, 0.10, 0.15, 0.16), 0.17, paint="steel")


# --- rafts, rings, lockers --------------------------------------------------

def raft(p, wall=None):
	long, r = F["rafts"]["length"], F["rafts"]["radius"]
	p, h = np.asarray(p, float), long / 2
	mesh = lathe(p, (1, 0, 0), [(-h, 0), (-h, 0.2), (-h + 0.05, 0.27), (-h + 0.16, r), (-0.03, r), (-0.03, r + 0.02), (0.03, r + 0.02), (0.03, r), (h - 0.16, r), (h - 0.05, 0.27), (h, 0.2), (h, 0)], 20, "raft")
	for x in (-0.44, -0.24, 0.24, 0.44):
		mesh += lathe(p + at(x, 0, 0), (1, 0, 0), [(-0.02, r + 0.006), (-0.02, r + 0.016), (0.02, r + 0.016), (0.02, r + 0.006)], 20, "steel")
	if wall is None:
		for x in (-0.42, 0.42):
			top, foot = p[1] - r + 0.05, ship.ROOF(p[0]) - 0.02
			mesh += box((p[0] + x, (top + foot) / 2, p[2]), (0.07, top - foot, 0.62))
		return mesh
	# its cradle: gussets off the side, narrowing downward
	s = wall.s
	loops = []
	for x in (-0.66, 0.66):
		back = lambda y: wall.on(p[0] + x, y)
		loops.append([back(p[1] - r * 0.3), at(p[0] + x, p[1] - r * 0.3, p[2] - s * r * 0.9), at(p[0] + x, p[1] - r * 0.9, p[2] + s * 0.2), at(p[0] + x, p[1] - r - 0.02, p[2] + s * 0.2), back(p[1] - r - 0.62)])
	mesh += loft(loops)
	return mesh


def vest(face):
	# A life jacket hung up by its collar: two floats side by side, the collar over them, its light at the nape
	mesh = Mesh()
	for u in (-0.12, 0.12):
		mesh += lathe(face.at(u, -0.38, 0), face.up, [(0, 0), (0.03, 0.08), (0.10, 0.12), (0.17, 0.125), (0.19, 0.115), (0.21, 0.125), (0.30, 0.115), (0.37, 0.07), (0.39, 0)], 12, "orange")
	mesh += sweep(bent([face.at(u, v, 0) for u, v in ((-0.13, -0.03), (-0.14, 0.2), (-0.07, 0.35), (0.07, 0.35), (0.14, 0.2), (0.13, -0.03))], 3), 0.065, 8, "orange")
	return mesh + box(face.at(0, 0.3, 0.05), (0.15, 0.12, 0.1), (face.right, face.up, face.normal), "red")


def rescue():
	mesh, g = Mesh(), F["rafts"]
	for name, s, after in (("port", -1, PORT), ("starboard", 1, STARBOARD)):
		for p in g[name]:
			mesh += raft(p, Wall(HOUSE if p[0] > 0 else after, s))
	for p in g["deck"]:
		mesh += raft(p)
	for x, y, z, way in F["rings"]:
		n = np.array((1, 0.15, 0) if way == "front" else (0, 0.1, np.sign(z)))
		mesh += torus(at(x, y, z) + n * 0.06, n, 0.3, 0.06, "ring")
	for x, y, z in F["vests"]:
		mesh += vest(Face(at(x, y, z), (0, 0, np.sign(z))))
	(x0, x1), (y0, y1), (z0, z1) = F["locker"]
	mesh += box(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x0 - x1, y1 - y0, z1 - z0), paint="white")
	for x, y, z in F["white"]:
		mesh += box((x, y + (0.75 if z < 0 else 0.5), z), (0.9 if z < 0 else 0.6, 1.5 if z < 0 else 1.0, 0.7), paint="white", top=0.8)
	return mesh


# --- rails and nets ---------------------------------------------------------

def rails():
	mesh = Mesh()
	bars = dict(height=1.07, bars=(0.32, 0.64, 1.0))
	edge = lambda x, s, d=0.12: at(x, ship.LINE(x), s * (ship.EDGE(x) - d))
	for s in (1, -1):
		# the forecastle, leaning in, five wires to a post; the main deck in the waist
		posts = [75.6, 74.4, 72.6, 70.6, 68.4, 66.3, 63.7, 60.8, 57.8, 54.6, 51.5, 48.75, 46.1, 42.9, 39.4, 36.4, 33.4, 30.9, 29.4]
		mesh += rail([edge(x, s) for x in posts], 1.12, (0.1, 0.27, 0.43, 0.62, 0.94), 9, lean=(0, 0, -0.22 * s))
		mesh += rail([edge(x, s) for x in ([*np.arange(1.5, -31.0, -3.0), -32.95] if s < 0 else np.arange(1.5, -18.8, -3.0))], 1.12, (0.22, 0.45, 0.7, 1.0), 1.6)
		# ahead of and beside the forward house's first level
		y = F["front"]["shelf"]
		z = ship.house_side(y) - 0.1
		(x0, _, z0), (x1, _, z1) = ship.shoulder(y)
		mesh += rail([at(x0 - 0.1, y, s * 3.7), at(x0 - 0.1, y, s * 4.3)], spacing=1.0, **bars) + rail([at(x0 - 0.1, y, s * 5.2), at(x1 - 0.05, y, s * z), at(24.4, y, s * z)], spacing=1.4, **bars)
		y = ship.HOUSE["decks"]["second"]
		z = ship.house_side(y) - 0.1
		mesh += rail([at(18.4, y, s * z), at(8.35, y, s * z), at(8.35, y, s * 3.6)], spacing=1.6, **bars)
		# the jammers' platforms, either side of the pedestal
		p = ship.HOUSE["sponson"]
		ring = [q * (1, 1, s) for q in ship.tray(p, [], p["top"])[1](p["top"], 0.08)]
		for a, b, near in ((ring[0], ring[1], 0.22), (ring[3], ring[2], 0.2)):
			mesh += rail([a + (b - a) * near, a + (b - a) * 0.58], spacing=1.3, **bars)
		# the bridge's roof, the deck abaft it, the mast's house
		mesh += rail([at(27.0, 16.8, s * 2.2), at(27.0, 16.8, s * 3.75), at(26.4, 16.8, s * 4.75), at(21.1, 16.8, s * 4.9), at(20.72, 16.8, s * 5.3), at(20.6, 16.8, s * 6.2)], spacing=1.4, **bars)
		mesh += rail([ship.back(16.8, 4.1) * (1, 1, s) + at(0.1, 0, 0), ship.back(16.8, 4.1) * (1, 0, 0) + at(0.1, 16.8, 0)], spacing=1.4, **bars)
		mesh += rail([at(26.88, 19.1, s * 0.66), at(25.88, 19.1, s * 1.35), at(23.4, 19.1, s * 1.36)], spacing=1.2, **bars)
		# the launchers' deck and the hangars' roof
		head = ship.AFTER["head"]["port" if s < 0 else "starboard"]
		beside, end = ship.line(head), head[-1][0] + 0.1
		path = [at(x, ship.ROOF(x), s * (beside(x) - 0.12)) for x in sorted({x for x, _ in head[(1 if s < 0 else 2):-1]} | {x for x, _ in ship.AFTER["roof"][:-1]} | {end}, reverse=True)]
		mesh += rail(path + [at(end, ship.ROOF(end), s * 0.02)], spacing=1.7, **bars)
		# the steps in the after stack
		for (x1, k, top), (x2, k2, top2) in zip(ship.L["stacks"]["aft"]["back"], ship.L["stacks"]["aft"]["back"][1:]):
			a, b = x1 + k * (top - 10), x2 + k2 * (top - 10)
			mesh += rail([at(b - 0.05, top, s * (AFT(b, top) - 0.08)), at(a + 0.08, top, s * (AFT(a, top) - 0.08)), at(a + 0.08, top, 0)], spacing=1.2, **bars)
		# round the close-in gun's seat
		b = ship.L["stacks"]["block"]
		mesh += rail([at(-25.9, 11.07, s * (b["z"] - 0.08)), at(-24.0, 11.2, s * (b["z"] - 0.08))], spacing=1.2, **bars)
	return mesh


def nets():
	# The flight deck's nets, laid out and down as she goes to sea
	n, frames, mesh = F["nets"], Mesh(), Mesh()
	out, drop = n["out"], n["drop"]

	def bay(a, b, way):
		a, b = np.asarray(a, float), np.asarray(b, float)
		gap = unit(b - a) * 0.05
		c = [a + gap, b - gap, b - gap + way, a + gap + way]
		for p, q in zip(c, c[1:] + c[:1]):
			frames.__iadd__(tube(p, q, 0.028, segments=6, paint="rail"))
		middle = (c[0] + c[1]) / 2
		frames.__iadd__(tube(middle, middle + way, 0.02, segments=5, paint="rail"))
		mesh.__iadd__(Mesh().add(c, [(0, 1, 2, 3), (3, 2, 1, 0)], "net"))
	xs = np.linspace(n["from"], -77.5, int(round((77.5 + n["from"]) / n["frame"])) + 1)
	for s in (1, -1):
		edge = [at(x, ship.FLIGHT(x) - 0.06, s * (ship.EDGE(x) + 0.02)) for x in xs]
		for a, b in zip(edge, edge[1:]):
			bay(a, b, at(0, -drop, s * out))
	zs = np.linspace(-7.7, 7.7, 8)
	for a, b in zip(zs, zs[1:]):
		bay(at(-77.88, ship.FLIGHT(-77.7) - 0.06, a), at(-77.88, ship.FLIGHT(-77.7) - 0.06, b), at(-out, -drop, 0))
	return mesh, frames


# --- between the stacks -----------------------------------------------------

def waist():
	k, half = F["kingpost"], Mesh()
	(xa, xb), (y1, z1), (y0, z0) = k["x"], k["head"], k["foot"]
	x = (xa + xb) / 2
	for q in (xa - 0.13, xb + 0.13):
		half += beam(at(q, y0, z0), at(q, y1, z1), 0.26, 0.30, up=(0, 0, 1))
	half += beam(at(x, y0, z0 + 0.1), at(x, y1, z1 + 0.1), 0.38, 0.08, "dark", up=(0, 0, 1))
	half += box(at(x, y1 + 0.05, z1), (1.2, 0.14, 0.4))
	for q in (x - 0.62, x + 0.62):
		half += loft([[(q - 0.05, y1 - 0.05, z1 + d), (q + 0.05, y1 - 0.05, z1 + d), (q + (0.12 if q > x else -0.02), y1 + 0.32, z1 + d), (q + (0.02 if q > x else -0.12), y1 + 0.32, z1 + d)] for d in (-0.16, 0.16)])
	# its winch and foot
	half += box(at(x, (k["winch"] + y0) / 2 - 0.05, z0), (0.95, y0 - k["winch"] - 0.1, 0.9))
	half += lathe(at(x - 0.75, y0 - 0.6, z0), (1, 0, 0), [(0, 0.42), (0.06, 0.42), (0.06, 0.28), (1.44, 0.28), (1.44, 0.42), (1.5, 0.42)], 18, "steel")
	for name, end in (("fore", at(*k["fore"])), ("aft", at(*k["aft"]))):
		start = at(xa if name == "fore" else xb, y1 - 0.25, z1)
		half += beam(start, end, 0.14, 0.16)
		half += beam(start - UP * (0.5 if name == "fore" else 1.1), end - UP * 0.45, 0.10, 0.12)
	# the platform at its shelf
	p = F["platform"]
	(x0, x1), z, y = p["x"], p["z"], p["height"]
	half += prism([(x0 + 0.5, -4.6), (x0, z), (x1, z), (x1, -4.6)], y - 0.15, y, ends=("grey", "deck"))
	half += rail([at(x0, y, z + 0.06), at(x1 + 0.05, y, z + 0.06), at(x1 + 0.05, y, -4.7)], 1.07, spacing=1.1)
	face = Face(at(-1.1, 7.53, -4.76), (0, 0, -1))
	half += louvre(face, rectangle(-0.4, -0.45, 0.4, 0.45), 0.06)
	half += stairs(*F["stairs"][0])
	mesh = half.both()
	mesh += stairs(*F["stairs"][1])
	mesh += beam(at(x, y1 - 0.12, z1), at(x, y1 - 0.12, -z1), 0.2, 0.24)
	# the stacks' small platforms, their whips and ladders
	for g in F["stack_platforms"]:
		e, w, y, (za, zb) = g["edge"], g["wall"], g["height"], g["half"]
		mesh += loft([[(e, y - 0.1, -za), (w, y - 0.85, -zb), (w, y - 0.85, zb), (e, y - 0.1, za)], [(e, y, -za), (w, y, -zb), (w, y, zb), (e, y, za)]], ends=("grey", "deck"))
		inward = 0.06 * np.sign(w - e)
		mesh += rail([at(w, y, -zb + 0.06), at(e + inward, y, -za + 0.06), at(e + inward, y, za - 0.06), at(w, y, zb - 0.06)], 1.07, spacing=1.0)
		for a, b in g["whips"]:
			a, b = at(*a), at(*b)
			mesh += lathe(a, unit(b - a), [(0, 0.14), (0.2, 0.14), (0.24, 0.09), (0.55, 0.09)], 12, "steel") + tube(a, b, 0.055, 0.02, 8, "white" if e > -1 else "steel")
	mesh += between_houses()
	wall = Wall(PORT, -1)
	for path in F["pipes"]:
		mesh += sweep([wall.on(x, y) - at(0, 0, 0.28) for x, y in path], 0.1, 10)
	# the filling station: a pipe out of the wall and down to a header with four valves under it
	x0, top, low, x1, out = F["filling"]
	off = lambda x, y, d: wall.on(x, y) - at(0, 0, d)
	mesh += sweep(bent([off(x0, top, -0.05), off(x0, top, 0.25), off(x0 + 0.06, top - 0.12, out), off(x0 + 0.05, low + 0.2, out), off(x0 - 0.25, low, out), off(x1, low, out)], 6), 0.1, 12)
	for x in F["knobs"][0]:
		q = off(x, F["knobs"][1], out)
		mesh += tube(q + at(0, 0.2, 0), q, 0.05, segments=8, paint="red") + lathe(q - at(0, 0.03, 0), at(0, 0, -1), [(-0.08, 0), (-0.08, 0.1), (0.1, 0.1), (0.12, 0)], 12, "red")
	for x in (x0 - 0.3, x1 + 0.1):
		mesh += tube(off(x, low, -0.05), off(x, low, out), 0.035, segments=6)
	x, low, high = F["rungs"]
	mesh += ladder(wall.on(x, low), wall.on(x, high), (0, 0, -1))
	# where her side steps out again its plating is faired down to the deck's edge
	x, z = ship.AFTER["foot"]["port"][3]
	y, r = ship.AFTER["heights"][0], 0.62
	arc = [(x + r * (1 - math.cos(a)), y + r * (1 - math.sin(a))) for a in np.linspace(0, math.pi / 2, 9)]
	mesh += loft([[(u, v, k - z + 0.17 * (v - y)) for u, v in [(x - 0.2, y - 0.05), (x - 0.2, y + r)] + arc + [(x + r, y - 0.05)]] for k in (0.0, 0.08)])
	s, t = ship.L["stacks"]["aft"], ship.L["stacks"]["fore"]
	wall = lambda y: at(s["front"][0] + s["front"][1] * (y - 10), y, -1.86)
	mesh += ladder(wall(8.8), wall(17.2), (1, 0.17, 0))
	x1, lean, _ = t["back"][0]
	wall = lambda y: at(x1 + lean * (y - 10), y, 1.2)
	mesh += ladder(wall(8.8), wall(17.2), (-1, 0.18, 0))
	for k, y0, y1, z in F["ladders"]["stack"]:   # up the after stack's steps
		x1, lean, _ = s["back"][k]
		wall = lambda y: at(x1 + lean * (y - 10), y, z)
		mesh += ladder(wall(y0), wall(y1), (-1, lean, 0))
	for a, b, way in F["ladders"]["house"]:   # beside the pilothouse, and up the mast's house
		mesh += ladder(at(*a), at(*b), way)
	return mesh


def between_houses():
	# Between the forward house and the fore stack: the two domes' shelf, the after stand behind its bulwark, the walkway under it
	g, mesh = F["shelf"], Mesh()
	(rx, ry), (wx, wy), h, top = g["root"], g["wrap"], g["half"], g["top"]
	mesh += loft([[(g["end"], top, z), (g["end"], g["lip"], z), (rx, ry, z), (wx, wy, z), (wx, top, z)] for z in (-h, h)], ["grey"] * 4 + ["deck"], ends=("grey", "grey"))
	bars = dict(height=1.07, bars=(0.32, 0.64, 1.0), spacing=1.3)
	mesh += rail([at(wx + 0.3, top, -h + 0.05), at(g["end"] - 0.05, top, -h + 0.05), at(g["end"] - 0.05, top, h - 0.05), at(wx + 0.3, top, h - 0.05)], **bars)
	g = F["stand"]
	(y0, a), (y2, c), y1 = g["bottom"], g["top"], g["crease"]
	t = (y1 - y0) / (y2 - y0)
	ring = lambda y, half: [at(x, y, z) for x, z in half] + [at(x, y, -z) for x, z in half[::-1]]
	b = [(p[0] + (q[0] - p[0]) * t - 0.1, p[1] + (q[1] - p[1]) * t + 0.08) for p, q in zip(a, c)]
	low, middle, high = ring(y0, a), ring(y1, b), ring(y2, c)
	mesh += loft([low, middle], ends=("grey", "deck"))
	# the bulwark: its plating, 0.1 thick, and the lip round its head
	inner = lambda half: [(half[0][0], half[0][1] - 0.1), (half[1][0] + 0.1, half[1][1] - 0.1), (half[2][0] + 0.1, half[2][1] - 0.05)]
	for (p, q, r, o), (p1, q1, r1, o1) in zip(zip(middle, middle[1:], ring(y1, inner(b)), ring(y1, inner(b))[1:]), zip(high, high[1:], ring(y2, inner(c)), ring(y2, inner(c))[1:])):
		mesh += loft([[p, q, o, r], [p1, q1, o1, r1]])
	for s in (1, -1):
		mesh += beam(at(12.6, y0 + 0.05, 2.4 * s), at(13.0, 12.4, 1.6 * s), 0.16, 0.16)
	g = F["walkway"]
	(x0, x1), z, y = g["x"], g["z"], g["height"]
	mesh += box(((x0 + x1) / 2, y - 0.05, 0), (x1 - x0, 0.1, z * 2), paint="deck")
	for s in (1, -1):
		mesh += rail([at(x0 + 0.1, y, s * (z - 0.04)), at(x1 - 0.7, y, s * (z - 0.04))], **bars)
		mesh += tube(at(12.3, 10.72, s * z * 0.9), at(12.3, y, s * z * 0.9), 0.05, segments=8)
	x, foot = g["ladder"]
	return mesh + ladder(at(x, foot, -z), at(x, y, -z), (0, 0, -1), 0.6)


def rib(length, beam_, bow=1):
	# An inflatable with a rigid hull, her keel on y = 0, amidships at the origin
	mesh, h = Mesh(), length / 2
	stations = [(-h, 1.0, 0.18), (-h * 0.3, 1.0, 0.0), (h * 0.35, 0.94, 0.0), (h * 0.75, 0.6, 0.3), (h * 0.97, 0.12, 0.75)]
	w = beam_ / 2 - 0.25
	mesh += loft([[(x, 0.95, w * k), (x, 0.62, w * k), (x, keel, 0), (x, 0.62, -w * k), (x, 0.95, -w * k)] for x, k, keel in stations], "grey")
	path = [at(-h - 0.25, 1.0, w), at(h * 0.35, 1.0, w * 0.97), at(h * 0.7, 1.08, w * 0.68), at(h * 0.92, 1.2, w * 0.28), at(h * 0.99, 1.25, 0)]
	mesh += sweep(path + [p * (1, 1, -1) for p in path[-2::-1]], 0.24, 10, "rubber")
	mesh += box((-0.3, 1.45, 0), (0.9, 1.0, 0.8), paint="grey", top=0.8) + box((-0.05, 2.05, 0), (0.08, 0.4, 0.8), paint="glass")
	mesh += box((-h + 0.7, 1.25, 0), (1.3, 0.7, 1.1), paint="dark", top=0.85)
	mesh += sweep([at(-h + 0.3, 1.0, 0.7), at(-h + 0.4, 2.5, 0.6), at(-h + 0.4, 2.5, -0.6), at(-h + 0.3, 1.0, -0.7)], 0.04, 6, "rail")
	return mesh


def boats():
	b, mesh = F["boats"], Mesh()
	for name in ("lower", "upper"):
		x0, x1, y, z, beam_ = b[name]
		mesh += rib(x0 - x1, beam_).moved(by=((x0 + x1) / 2, y - 0.75, z))
		for x in (x0 - 2.0, x1 + 1.6):
			mesh += loft([[(x + d, y - 0.95, z - 0.95), (x + d, y - 0.05, z - 0.95), (x + d, y - 0.72, z), (x + d, y - 0.05, z + 0.95), (x + d, y - 0.95, z + 0.95)] for d in (-0.07, 0.07)])
	# the upper boat's platform on its legs
	y, (x0, x1, _, z, _) = b["deck"], b["upper"]
	outline = [(x0 + 0.6, 4.9), (x0 + 0.6, z + 1.35), (x1 - 0.5, z + 1.35), (x1 - 0.5, 4.9)]
	mesh += prism(outline, y - 0.22, y, ends=("grey", "deck"))
	mesh += rail([at(x0 + 0.55, y, 5.2), at(x0 + 0.55, y, z + 1.3)], 1.07, spacing=1.2) + rail([at(x1 - 0.45, y, 5.2), at(x1 - 0.45, y, z + 1.3)], 1.07, spacing=1.2)
	for x in (x0 + 0.4, (x0 + x1) / 2, x1 - 0.3):
		mesh += beam(at(x, 5.3, z + 1.2), at(x, y - 0.2, z + 1.2), 0.18, 0.18, up=(1, 0, 0))
	# the lower one's cradle stands on the main deck
	x0, x1, low, z, _ = b["lower"]
	for x in (x0 - 2.0, x1 + 1.6):
		for s in (-0.75, 0.75):
			mesh += beam(at(x, 5.25, z + s), at(x, low - 0.9, z + s), 0.12, 0.12, up=(1, 0, 0))
	# the crane
	foot, head, tip = (at(*p) for p in F["crane"])
	mesh += lathe(foot, head - foot, [(0, 0.55), (0.25, 0.55), (0.3, 0.38), (np.linalg.norm(head - foot) - 0.4, 0.34), (np.linalg.norm(head - foot), 0.46), (np.linalg.norm(head - foot) + 0.35, 0.46)], 18)
	mesh += beam(head, tip, 0.34, 0.42)
	mesh += tube(head - UP * 1.6, head + (tip - head) * 0.38 - UP * 0.1, 0.10, segments=10, paint="steel")
	mesh += tube(tip, tip - UP * 1.3, 0.018, segments=5, paint="dark") + box(tip - UP * 1.45, (0.2, 0.34, 0.2), paint="steel")
	return mesh


def stowed():
	# The brow lashed along the port rail, and the hoses hung at her four fuelling stations
	(x0, x1), (y0, y1), z = F["brow"]
	mesh = box(((x0 + x1) / 2, (y0 + y1) / 2, z), (x0 - x1, y1 - y0, 0.75), paint="radome")
	for x in np.linspace(x0 - 0.6, x1 + 0.6, 4):
		mesh += box((x, y0 - 0.25, z), (0.12, 0.5, 0.6))
	# the davit at its head and the boom folded on her side beneath it, a red bottle behind
	a, b, c, d = (at(*p) for p in F["davit"])
	mesh += beam(a, c, 0.09, 0.09, "radome", up=(1, 0, 0)) + beam(b, c, 0.09, 0.09, "radome", up=(1, 0, 0)) + beam(c + UP * 0.1, d, 0.07, 0.07, up=(1, 0, 0)) + box(d, (0.3, 0.1, 0.1))
	mesh += beam(a, a * (1, 1, 0) - at(0, 0, 9.6), 0.09, 0.09, up=(1, 0, 0)) + beam(b, b * (1, 1, 0) - at(0, 0, 9.6), 0.09, 0.09, up=(1, 0, 0))
	a, b, c = (at(x, y, -ship.side(x, y) - 0.12) for x, y in F["boom"])
	mesh += beam(a, b, 0.09, 0.12) + beam((a + b) / 2, c, 0.08, 0.08) + box(c, (0.24, 0.24, 0.24))
	x0, x1, y, z = F["bottle"]
	mesh += lathe((x1, y, z), (1, 0, 0), [(0, 0), (0.02, 0.1), (0.12, 0.15), (x0 - x1 - 0.12, 0.15), (x0 - x1 - 0.02, 0.1), (x0 - x1, 0)], 12, "red")
	# what drains over her side: the scuppers' spouts under the deck's edge, and the pipes down to the water
	for name, s in (("port", -1), ("starboard", 1)):
		for x in F["scuppers"][name]:
			y = ship.LINE(x) - 0.13
			start = at(x, y, s * (ship.side(x, y) - 0.1))
			way = unit(at(0, -0.55, s))
			mesh += tube(start, start + way * F["scuppers"]["long"], 0.1, segments=10, paint="dark")
		g = F["drains"]
		for x in g[name]:
			top = g["low"] if x < -20 else g["top"]
			down = lambda ys: [at(x, y, s * ship.side(x, y)) for y in ys]
			r = g["radius"]
			mesh += sweep(down(np.linspace(top, 0, 5)), r, 10) + sweep(down((0, -0.5, -1.0)), r * 0.98, 10, "boot")
			mesh += sweep(down((top + 0.02, top - 0.1)), r + 0.03, 10) + sweep(down((top - 0.8, top - 0.9)), r + 0.03, 10)
	half = Mesh()
	path = [at(28.2, 8.75, 5.9), at(27.5, 8.75, 6.5), at(26.9, 8.62, 7.1), at(26.5, 8.35, 7.55), at(26.1, 8.4, 7.9), at(25.85, 8.9, 8.05), at(25.75, 9.45, 8.1)]
	half += sweep(bent(path), 0.085, 10, "dark")
	half += sweep([at(28.6, 8.1, 5.75), at(28.6, 8.6, 5.75), at(28.35, 8.75, 5.8), path[0] + at(-0.15, 0, 0.12)], 0.12, 10)
	half += lathe(path[-1] + at(0, 0.05, 0), (-0.6, 0.15, 0.4), [(-0.25, 0.1), (0, 0.13), (0.3, 0.2), (0.5, 0.2)], 14, "steel")
	mesh += half.mirrored() + half.moved(by=(-0.24, 0, 0.27))
	wall = Wall(PORT, -1)
	p = lambda x, y, d=0.3: wall.on(x, y) - at(0, 0, d)
	mesh += sweep(bent([p(-20.6, 6.35), p(-21.6, 6.3), p(-22.4, 6.05), p(-23.2, 6.1), p(-23.7, 6.6), p(-23.8, 7.2)]), 0.085, 10, "dark")
	mesh += lathe(p(-23.8, 7.3), (-0.7, 0.1, -0.5), [(-0.25, 0.1), (0, 0.13), (0.3, 0.2), (0.5, 0.2)], 14, "steel")
	return mesh


# --- the hangars ------------------------------------------------------------

def hangar():
	h, k, mesh = F["hangar"], F["block"], Mesh()
	(y0, x0), (y1, x1) = ship.AFTER["hangar"]
	x = lambda y: x0 + (x1 - x0) * (y - y0) / (y1 - y0)
	n = unit((-(y1 - y0), x1 - x0, 0))
	face = Face(at(x(7), 7, 0), n)
	on = lambda z, y: np.array(face.flat(at(x(y), y, z)))
	# the landing aid's white bars, down the face and over the roof's edge
	for z in h["bars"]:
		a, b = face.at(*on(z, 4.95), 0.14), face.at(*on(z, 8.62), 0.14)
		mesh += beam(a, b, 0.2, 0.09, "white", up=n) + beam(b, b + at(0.25, 1.0, 0), 0.2, 0.09, "white", up=(-1, 0.25, 0))
	z0, z1, low, high = h["grille"]
	mesh += louvre(face, [on(z, y) for z, y in ((z0, low), (z1, low), (z1, high), (z0, high))], 0.14)
	# the control station's bay between the doors
	b = h["booth"]
	(za, zb), (zc, zd), out = b["wall"], b["front"], b["out"]
	top, foot = b["top"], b["foot"]
	ring = lambda y, d, t: [at(x(y) + 0.1, y, za + (zc - za) * t), at(x(top) - d, y, zc), at(x(top) - d, y, zd), at(x(y) + 0.1, y, zb + (zd - zb) * t)]
	loops = [ring(foot, x(top) - x(foot) + 0.05, 0.75), ring(b["sill"], x(top) - x(b["sill"]) + 0.32, 0.45), ring(b["head"], out, 0.05), ring(top, out, 0.0)]
	mesh += loft(loops)
	low, high = loops[1], loops[2]
	for i in range(3):
		c = [low[i], low[i + 1], high[i + 1], high[i]]
		middle = sum(c) / 4
		normal = np.cross(c[1] - c[0], c[3] - c[0])
		pane = Face(middle, normal if normal @ (-1, 0, (0 if i == 1 else i - 1)) > 0 else -normal)
		outline = rounded(inset([pane.flat(p) for p in c], 0.1), 0.05, 2)
		mesh += pane.ring(rounded(inset([pane.flat(p) for p in c], 0.05), 0.08, 2), outline, 0.03) + pane.slab(outline, 0.008, 0.02, "glass", "glass")
	z0, z1, y = h["bench"]
	mesh += box((x(y) - 0.3, y - 0.1, (z0 + z1) / 2), (0.7, 0.2, z1 - z0))
	mesh += rail([at(x(y) - 0.6, y, z0), at(x(y) - 0.6, y, z1)], 1.07, spacing=1.1)
	for z in h["floods"]:
		p = at(x(8.45) - 0.14, 8.45, z)
		mesh += box(p, (0.28, 0.16, 0.24)) + box(p + at(-0.05, -0.1, 0), (0.2, 0.05, 0.2), paint="lights")
	# the hood over each door
	for s in (1, -1):
		za, zb = ship.L["flight"]["doors"]["z"]
		mesh += face.slab([on(z * s, y) for z, y in ((za - 0.06, 7.68), (zb + 0.1, 7.68), (zb + 0.1, 8.08), (za - 0.06, 8.08))], 0.06, 0.02)
	# the raised block on the roof, its louvres, rails and whip
	(low, high), (za, zb) = k["heights"], k["z"]
	bow, (foot, head) = k["front"], k["back"]
	mesh += loft([[at(bow, low - 0.35, za), at(foot, low - 0.35, za), at(foot, low - 0.35, -za), at(bow, low - 0.35, -za)], [at(bow, high, zb), at(head, high, zb), at(head, high, -zb), at(bow, high, -zb)]], ends=("grey", "deck"))
	x, deep, a, b, c, d = k["locker"]
	mesh += loft([[(x + deep, low - 0.1, a), (x + deep, low - 0.1, b), (x - deep, low - 0.1, b), (x - deep, low - 0.1, a)], [(x + deep * 0.8, high, c), (x + deep * 0.8, high, d), (x - deep * 0.8, high, d), (x - deep * 0.8, high, c)]])
	for s in (1, -1):
		wall = Wall(lambda x, y: za + (zb - za) * (y - low) / (high - low), s)
		for a, b in k["louvres"]:
			mesh += louvre(*wall.quad(a, b, low + 0.02, high - 0.34), 0.1)
		mesh += rail([at(bow - 0.5, high, 0.01 * s), at(bow - 0.5, high, s * (zb - 0.3)), at(head + 0.15, high, s * (zb - 0.3)), at(head + 0.15, high, 0.01 * s)], 1.07, spacing=1.5)
	x, z, neck, tip, top = k["whip"]
	mesh += loft([[(x + d, high, z - 0.64), (x + d, high, z + 0.64), (x + d, neck, z + 0.26), (x + d, neck, z - 0.26)] for d in (0.14, -0.14)], "dark")
	mesh += tube((x, neck - 0.05, z), (tip, top, z), 0.14, 0.07, 10, "dark")
	# the arch to starboard
	mesh += sweep([at(-29.7, 8.6, 8.4), at(-31.0, 10.2, 8.2), at(-33.4, 10.65, 6.2), at(-33.8, 10.6, 6.0)], 0.09, 8) + box((-33.8, 10.35, 6.0), (0.5, 0.5, 0.5))
	return mesh


def doors():
	# The hangars' two doors: each folds up to its head, its node's origin there
	g, out = ship.L["flight"]["doors"], {}
	(y0, x0), (y1, x1) = ship.AFTER["hangar"]
	x = lambda y: x0 + (x1 - x0) * (y - y0) / (y1 - y0)
	n = unit((-(y1 - y0), x1 - x0, 0))
	za, zb = g["z"]
	for name, s in (("port", -1), ("starboard", 1)):
		face = Face(at(x(g["head"]), g["head"], s * (za + zb) / 2), n)
		foot = ship.FLIGHT(x(3.2)) + 0.04
		deep = float(np.linalg.norm(at(x(foot), foot, 0) - at(x(g["head"]), g["head"], 0)))
		wide, mesh, rows = (zb - za) / 2 - 0.02, Mesh(), 9
		for k in range(rows):
			v0, v1 = -deep * k / rows, -deep * (k + 1) / rows
			mesh += face.slab([(-wide, v1 + 0.012), (wide, v1 + 0.012), (wide, v0 - 0.012), (-wide, v0 - 0.012)], -0.03, 0.09, "grey")
			mesh += face.slab([(-wide, v0 - 0.10), (wide, v0 - 0.10), (wide, v0 - 0.02), (-wide, v0 - 0.02)], -0.005, 0.05, "grey")
		out[f"hangar_door_{name}"] = (mesh, face.origin)
	return out


# --- the forecastle ---------------------------------------------------------

def bitts(x, z, deck):
	# as large as hii-da231667a8 has them: 0.46 m high, half a metre apart
	mesh = box((x, deck + 0.03, z), (0.95, 0.06, 0.38))
	for d in (-0.25, 0.25):
		mesh += lathe((x + d, deck + 0.04, z), UP, [(0, 0.115), (0.33, 0.115), (0.35, 0.145), (0.41, 0.145), (0.43, 0.115)], 16)
	return mesh


def chock(p, way):
	# A closed chock at the deck's edge: an eye 0.57 m wide and 0.3 high on a low foot. p: on the deck under it; way: outboard
	n = unit(way)
	along = unit(np.cross(UP, n))
	turn = np.linspace(0, 2 * math.pi, 20, endpoint=False)
	eye = [p + UP * 0.2 + along * 0.23 * np.sign(math.cos(t)) * abs(math.cos(t)) ** 0.7 + UP * 0.10 * math.sin(t) for t in turn]
	return sweep(eye + eye[:2], 0.055, 8) + box(p + UP * 0.03, (0.8, 0.1, 0.26), (along, UP, n))


def bullnose(f):
	# A trumpet cast on the stem's head: its mouth in the stem's own rake, its throat over the deck. In to the throat, then back out
	mouth = [(0, 0), (0.50, 0.0), (0.95, 0.04), (1, 0.14), (1, 0.50), (1, 0.74), (0.87, 0.89), (0.50, 0.98), (0, 1)]
	bore = [(0, 0), (0.42, 0.03), (0.76, 0.15), (0.95, 0.36), (1, 0.60), (0.97, 0.79), (0.80, 0.92), (0.46, 0.99), (0, 1)]
	out = unit(at(ship.STEM(9.4) - ship.STEM(9.0), 0.4, 0))
	out = at(out[1], -out[0], 0) * f["proud"]
	rings = []
	for half, (x0, y0, x1, y1, wide) in [(mouth, q) for q in f["outer"]] + [(bore, q) for q in f["inner"][::-1]]:
		foot, head = at(x0, y0, 0) + out, at(x1, y1, 0) + out
		side = [foot + (head - foot) * v + at(0, 0, u * wide) for u, v in half]
		rings.append(side + [p * (1, 1, -1) for p in side[-2:0:-1]])
	return loft(rings + rings[:1], "grey", smooth=True, caps=(False, False)).outward()


def housing(f):
	# The nose cast into her stem that the anchor houses in, level by level: the slot's back, its lip, the corner, then the side running aft to the
	# weld. Its brow sweeps up and out from there to the weld on her plating, a horn each side of the stem
	read = lambda name, y: np.interp(y, *np.array(f[name]).T)
	middle, r, back = f["slot"]
	levels = [None, 5.95, 6.05, 6.15, 6.24, 6.32, 6.40, 6.46, 6.51, 6.60, 6.68, 6.77, 6.85, 6.92, 6.97, 7.0, 7.02, 7.06, 7.14, 7.23]
	halves = []
	for level in levels:
		y = level or 5.87
		x, wide, turned, weld = (read(name, y) for name in ("front", "half", "round", "weld"))
		slot = r if y < middle else math.sqrt(max(r * r - (y - middle) ** 2, 0))
		cut = slot > 0.01
		slot = min(slot, wide - 0.12)
		if cut:
			side = [(back, 0), (back + 0.05, slot * 0.9), (x - 0.04, slot), (x, min(slot + 0.035, wide * 0.9))]
		else:
			side = [(x, wide * k) for k in (0, 0.25, 0.5, 0.72)]
		side += [(x - turned * 0.12, wide * 0.90), (x - turned * 0.5, wide * 0.985), (x - turned, wide)]
		corner = side[-1][0]
		end = max(ship.side(weld, y) - 0.03, 0.05)
		side += [(corner + (weld - corner) * k, wide + (end - wide) * k ** 1.4) for k in (0.12, 0.28, 0.46, 0.64, 0.82, 1.0)]
		foot = lambda a: np.interp(a, *np.array(f["foot"]).T)
		# the lowest is the foot, rounded under and rising aft
		halves.append([at(a, foot(a), c * 0.88) if level is None else at(a, max(y, foot(a) + 0.05), c) for a, c in side])
	rings = [ring + [p * (1, 1, -1) for p in ring[:0:-1]] for ring in halves]
	n = len(rings[0])
	low, high = levels.index(6.40), levels.index(7.02)
	columns = ["dark" if k in (0, 1, n - 1, n - 2) else "grey" for k in range(n)]
	# rust runs from the slot's foot, so that much of it is plating
	mesh = loft(rings[:low + 1], "grey", smooth=True, caps=(True, False)) + loft(rings[low:high + 1], columns, smooth=True, caps=(False, False)) + loft(rings[high:], "grey", smooth=True, caps=(False, True))
	return mesh.outward() + brow(f, halves[-1]).outward()


def brow(f, ring):
	# From the nose's last level out to the weld, the corner of the one running to the horn of the other, nowhere sunk into her plating
	def spaced(path, corner, counts):
		out = []
		for part, count in ((path[:corner + 1], counts[0]), (path[corner:], counts[1])):
			run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(part, axis=0), axis=1))])
			out += [np.array([np.interp(d, run, part[:, k]) for k in range(part.shape[1])]) for d in np.linspace(0, run[-1], count)][1 if out else 0:]
		return out

	def plating(z, y):
		# how far forward her side reaches at a half-breadth
		low, high = 72.0, ship.STEM(y)
		if ship.side(high, y) >= z:
			return high
		for _ in range(30):
			x = (low + high) / 2
			low, high = (x, high) if ship.side(x, y) > z else (low, x)
		return low
	foot = spaced(np.array(ring), 6, (13, 12))
	head = [at(plating(z, y) + 0.03, y, z) for z, y in spaced(np.array(f["brow"], float), f["horn"], (13, 12))]
	rows = []
	for u in (0, 0.14, 0.28, 0.42, 0.56, 0.7, 0.84, 1):
		row = []
		for a, c in zip(foot, head):
			bend = at(a[0], a[1] * 0.42 + c[1] * 0.58, a[2])
			p = a * (1 - u) ** 2 + bend * 2 * u * (1 - u) + c * u * u
			if 0 < u < 1:
				p[2] = max(p[2], (ship.side(p[0], p[1]) + 0.02) if a[2] > 0.01 else 0)
			row.append(p)
		rows.append(row)
	rows.append([p + at(-0.12, 0.01, 0) for p in head])
	return loft([row + [p * (1, 1, -1) for p in row[:0:-1]] for row in rows], "grey", smooth=True)


def anchor(p):
	# Her stockless anchor hove home: the crown's round head, the two palms on their arms, the flukes back along the housing
	mesh = lathe(p, (1, 0, 0), [(-0.55, 0.20), (-0.48, 0.29), (-0.10, 0.335), (0.0, 0.325), (0.06, 0.26), (0.05, 0.195), (-0.16, 0.185), (-0.17, 0)], 28, ["grey"] * 6 + ["dark"])
	mesh += tube(p + at(-0.03, 0, -0.2), p + at(-0.03, 0, 0.2), 0.03, segments=8)
	palm = [(0.86, 0.50), (0.84, 0.52), (0.67, 0.52), (0.655, 0.50), (0.60, 0.33), (0.54, 0.24), (0.46, 0.195), (0.36, 0.19), (0.25, 0.20)]
	for s in (1, -1):
		mesh += Face(p, (1, 0, 0)).slab([(u * s, v) for u, v in palm + [(u, -v) for u, v in palm[::-1]]], 0.0, 0.13)
		flat = [(-0.10, 0.42), (-0.10, 0.80), (-0.42, 0.95), (-1.02, 0.80), (-0.52, 0.52)]
		mesh += loft([[p + at(x, h * (1 if x > -0.9 else 0.3), z * s) for x, z in flat] for h in (-0.065, 0.065)])
	return mesh


def bow():
	b, mesh = F["bow"], Mesh()
	deck = lambda x: ship.LINE(x) + 0.13
	# the bullnose, and the anchor housed in her stem
	mesh += bullnose(b["bullnose"]) + housing(b["housing"]) + anchor(at(*b["anchor"], 0))
	for s in (1, -1):
		# the closed chocks at the edge, the roller fairleads hung outside it
		for x, wide in b["chocks"]:
			mesh += chock(at(x, ship.LINE(x) + 0.09, s * (ship.EDGE(x) - 0.12)), at(0.1, 0, s))
		for x0, x1 in b["rollers"]:
			lip = lambda x, y, d: at(x, y, s * (ship.side(x, y) + d))
			top = [ship.LINE(x0), ship.LINE(x1)]
			c = [lip(x0, top[0] - 0.02, -0.05), lip(x0 - 0.42, top[0] - 0.32, 0.5), lip(x1 + 0.42, top[1] - 0.32, 0.5), lip(x1, top[1] - 0.02, -0.05)]
			mesh += plate(c, (0, 0.8, 0.5 * s), 0.04, 0.04)
		x, z, tall = b["davit"]
		y = ship.LINE(x)
		mesh += loft([[(x + a * e, y + q, s * z + c * e) for a, c in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for q, e in ((0, 0.32), (0.75, 0.13))])
		mesh += sweep([at(x, y + 0.6, s * z)] + [at(x - 0.75 * (1 - math.cos(t)), y + tall - 0.75 * (1 - math.sin(t)), s * z) for t in np.linspace(0, math.pi / 2, 9)] + [at(x - 1.3, y + tall, s * z)], 0.09, 12)
	for x, z in b["bitts"]:
		mesh += bitts(x, z, ship.LINE(x) + 0.09)
	x, z = b["capstan"]
	mesh += lathe((x, deck(x), z), UP, [(-0.1, 0.38), (0.08, 0.38), (0.12, 0.30), (0.28, 0.22), (0.42, 0.23), (0.50, 0.32), (0.57, 0.32), (0.60, 0.22), (0.60, 0)], 28)
	mesh += box((x + 0.8, deck(x) + 0.05, z), (1.1, 0.16, 0.55))
	# a pedestal with a reel on it, and the horn she leads her tow through
	x, z, tall = b["post"]
	mesh += lathe((x, deck(x), z), UP, [(-0.1, 0.34), (0.04, 0.34), (0.06, 0.27), (tall - 0.4, 0.27), (tall - 0.36, 0.33), (tall - 0.33, 0)], 20)
	mesh += lathe((x, deck(x) + tall - 0.14, z - 0.2), (0, 0, 1), [(0, 0.2), (0.04, 0.2), (0.04, 0.1), (0.36, 0.1), (0.36, 0.2), (0.4, 0.2)], 16, "steel")
	x, z = b["windlass"]
	mesh += box((x, deck(x) + 0.05, z), (1.4, 0.28, 1.2)) + lathe((x, deck(x), z), UP, [(0.18, 0.5), (0.32, 0.5), (0.37, 0.39), (0.44, 0.345), (0.87, 0.345), (0.89, 0.38), (0.94, 0.38), (0.95, 0)], 28, ["steel"] * 7)
	x, z = b["hydrant"]
	mesh += lathe((x, deck(x), z), UP, [(-0.1, 0.05), (0.04, 0.05), (0.06, 0.08), (0.30, 0.08), (0.36, 0.05), (0.42, 0.05), (0.43, 0)], 12, "red")
	# the cable's guide, a bell-mouthed trunk lying along the deck
	x, z, r, high = b["vent"]
	mesh += box((x - 0.5, deck(x) + high / 2 - 0.06, z), (0.9, high, r * 1.1), top=0.8)
	mesh += lathe((x + 0.35, deck(x) + high, z), (-1, 0, 0), [(0.3, 0), (0.12, r - 0.1), (0.0, r - 0.04), (-0.03, r), (0.05, r + 0.02), (0.25, r - 0.05), (0.4, r - 0.08), (1.5, r - 0.08), (1.52, 0)], 24, ["dark"] * 2 + ["grey"] * 6) + box((x - 0.4, deck(x) + 0.1, z), (1.3, 0.34, 0.6))
	# the cable, link by link, to the hawse
	path = [at(x, deck(x) + 0.09, z) for x, z in b["chain"]]
	step, turned = 0.30, 0
	# the loading hatch between the gun and the launchers, its clips round it, and two capped trunks beside it
	x0, x1, z, tall = b["hatch"]
	x, foot = (x0 + x1) / 2, deck((x0 + x1) / 2)
	ring = lambda d, y: [at(x + u, y, v) for u, v in rounded([(x0 - x - d, -z - d), (x1 - x + d, -z - d), (x1 - x + d, z + d), (x0 - x - d, z + d)], 0.2, 3)]
	mesh += loft([ring(0, foot - 0.15), ring(0, foot + tall - 0.08), ring(0.05, foot + tall - 0.08), ring(0.05, foot + tall - 0.02), ring(0.02, foot + tall)])
	for s in (1, -1):
		mesh += tube((x0 + 0.1, foot + tall + 0.05, s * 0.18), (x1 - 0.1, foot + tall + 0.05, s * 0.18), 0.035, segments=6)
		for u in np.linspace(x0 + 0.25, x1 - 0.25, 3):
			mesh += box((u, foot + tall - 0.05, s * (z + 0.08)), (0.07, 0.24, 0.08), paint="steel")
	for v in np.linspace(-z + 0.3, z - 0.3, 3):
		mesh += box((x0 - 0.08, foot + tall - 0.05, v), (0.08, 0.24, 0.07), paint="steel") + box((x1 + 0.08, foot + tall - 0.05, v), (0.08, 0.24, 0.07), paint="steel")
	for x, v in b["trunks"]:
		foot = deck(x)
		square = lambda d, y: [at(x + p, y, v + q) for p, q in ((-d, -d), (d, -d), (d, d), (-d, d))]
		mesh += loft([square(0.5, foot - 0.05), square(0.27, foot + 0.72)])
		mesh += lathe((x, foot + 0.7, v), UP, [(0, 0.24), (0.06, 0.24), (0.06, 0.27), (0.12, 0.27), (0.12, 0)], 16)
		mesh += tube((x - 0.12, foot + 0.86, v), (x + 0.12, foot + 0.86, v), 0.015, segments=5)
	for a, c in zip(path, path[1:]):
		way = unit(c - a)
		for q in np.arange(0, np.linalg.norm(c - a), step):
			turned += 1
			across = unit(np.cross(UP, way))
			mesh += box(a + way * q, (0.36, 0.09, 0.24) if turned % 2 else (0.36, 0.2, 0.08), (way, UP, across), "dark")
	(x0, x1), (u0, u1), (z0, z1), (w0, w1), tall = b["trunk"]
	y = ship.LINE(x0)
	mesh += prism([(u0, w0), (u1, w0), (u1, w1), (u0, w1)], y - 0.08, y + tall, [(x0, z0), (x1, z0), (x1, z1), (x0, z1)])
	for x, z in b["goose"]:
		y = deck(x)
		mesh += sweep([at(x, y - 0.1, z), at(x, y + 0.75, z), at(x + 0.08, y + 0.98, z), at(x + 0.28, y + 1.08, z), at(x + 0.48, y + 0.98, z), at(x + 0.56, y + 0.72, z)], 0.15, 12) + lathe((x, y - 0.05, z), UP, [(0, 0.3), (0.08, 0.3)], 16)
	return mesh


# --- the transom ------------------------------------------------------------

def stern():
	# The mooring eyes and the towed decoys' housing, from dvids10128910, dvids9982203 and hii-62d82fd1b5
	mesh = Mesh()
	knots = ship.H["transom"]
	x = ship.line([(y, x) for y, x in knots])
	n = unit(at(-1, (x(3.0) - x(0.5)) / 2.5, 0))
	eye = lambda y, z, out, r: lathe(at(x(y), y, z), n, [(-0.1, r + 0.1), (out, r + 0.1), (out + 0.1, r), (out + 0.05, r - 0.12), (-0.35 + out, r - 0.22), (-0.4 + out, 0)], 26, ["grey", "steel", "steel", "steel", "dark"])
	mesh += loft([[at(x(3.55) + 0.05, 3.55, -0.62), at(x(3.55) + 0.05, 3.55, -1.5), at(x(3.55) - 0.12, 3.55, -1.45), at(x(3.55) - 0.12, 3.55, -0.68)], [at(x(2.03) + 0.05, 2.03, -0.06), at(x(2.03) + 0.05, 2.03, -2.13), at(x(2.03) - 0.55, 2.03, -1.75), at(x(2.03) - 0.55, 2.03, -0.45)]])
	mesh += eye(2.6, -1.15, 0.42, 0.42)
	mesh += eye(1.45, 4.05, 0.12, 0.42) + eye(1.45, 5.2, 0.12, 0.42)
	for z in (-5.5, 5.35):
		p = lambda y, d, w: at(x(y) - d, y, z + w)
		mesh += beam(p(2.72, 0.25, -0.33), p(2.72, 0.25, 0.33), 0.12, 0.08) + beam(p(2.3, 0.25, -0.52), p(2.3, 0.25, 0.52), 0.12, 0.08)
		mesh += sweep([p(3.13, 0.02, -0.72), p(3.03, 0.12, -0.34), p(3.03, 0.12, 0.34), p(3.13, 0.02, 0.72)], 0.05, 6)
		mesh += beam(p(2.72, 0.2, 0), p(2.3, 0.2, 0), 0.16, 0.12, up=(-1, 0, 0)) + box(p(2.5, 0.1, 0), (0.4, 0.25, 0.3))
	return mesh


def fittings():
	# {node: (mesh, pivot)}
	mesh = covers()
	for part in (windows, walls, front, shoulders, rescue, waist, boats, stowed, hangar, bow, stern):
		mesh += part()
	net, frames = nets()
	line = rails()
	line += frames
	return {"fittings": (mesh, None), "railings": (line, None), "nets": (net, None), **doors()}
