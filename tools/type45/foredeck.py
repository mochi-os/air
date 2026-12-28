# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Everything ahead of the bridge but the gun: the breakwater, the after silo's lids
# and what hangs on its box, the forward silo, and the deck's gear. Positions are
# facts.json's; each function gives one Mesh in the ship's axes.
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

import ship as S
from kit import _slab, _studs, across, along, framed, ladder, lamp, lifering, locker, louvre, put, torus, tube, whip
from shape import Face, Mesh, UP, area, between, box, ellipse, inset, lathe, loft, opened, prism, rectangle, rounded, sweep, turn, unit

L = S.L
PORT = S.PORT
WALL, SKIRT = 0.012, 0.16   # how thick a cell's wall is, and how far in from its block's edge what holds the block up


def deck(x):
	return S.KNUCKLE(x)[0]


# --- the breakwater ---------------------------------------------------------

def breakwater():
	b, half = L["breakwater"], Mesh()
	top = [np.array(p, float) for p in b["top"]]
	foot = [np.array([x, deck(x) - 0.02, z]) for x, z in b["foot"]]
	aft = lambda a, c: unit(np.cross(UP, unit(np.subtract(c, a)) * (1, 0, 1)))
	n = len(top)
	# each length is one flat plate: its foot's far end lies where the other three corners put it, 0.02 m from its
	# mark at most, or the plate would show a fold from corner to corner
	for i in range(n - 1):
		normal = unit(np.cross(top[i] - foot[i], top[i + 1] - foot[i]))
		level = normal * (1, 0, 1)
		foot[i + 1] = foot[i + 1] - level * float(normal @ (foot[i + 1] - foot[i]) / (level @ level))
	ways = [aft(top[i], top[i + 1]) for i in range(n - 1)]
	ways = [w if w[0] < 0 else -w for w in ways]
	at = [ways[0]] + [unit(ways[i - 1] + ways[i]) for i in range(1, n - 1)] + [ways[-1]]
	# the plate, and the lip along its head, both skins of each cut the same way across: they twist, and cut two
	# ways one would come through the other
	strip = lambda a, c, way: facing_(Mesh().add([*a, *c], [f for i in range(n - 1) for f in ((i, i + 1, n + i + 1), (i, n + i + 1, n + i))]), way)
	inner = [(f + w * 0.02, t + w * 0.02 - UP * 0.015) for f, t, w in zip(foot, top, at)]
	lip = [t + w * 0.13 for t, w in zip(top, at)]
	low, neck, under = [f for f, _ in inner], [t for _, t in inner], [p - UP * 0.015 for p in lip]
	half += strip(foot, top, (1, 0.2, 0)) + strip(low, neck, (-1, -0.2, 0))
	half += strip(top, lip, UP) + strip(neck, under, -UP) + strip(lip, under, (-1, 0, 0))
	# the two sheets' edges at the plate's end
	half += facing_(Mesh().add([foot[-1], top[-1], neck[-1], low[-1], lip[-1], under[-1]], [(0, 1, 2, 3), (1, 4, 5, 2)]), top[-1] - top[-2])
	mesh = half.both()
	# the webs behind it, but where the port corner's box stands
	q = b["corner"]
	for side in (1, -1):
		webs = Mesh()
		for i in range(n - 1):
			long_ = float(np.linalg.norm(top[i + 1] - top[i]))
			count = max(1, int(round(long_ / b["webs"])))
			for k in range(0 if i == 0 else 1, count):
				t = k / count
				f, h = foot[i] + (foot[i + 1] - foot[i]) * t, top[i] + (top[i + 1] - top[i]) * t
				f = np.array([f[0], deck(f[0]) - 0.01, f[2]])
				high = h[1] - f[1]
				if high < 0.25 or side < 0 and (i == 1 or i == 2 and h[0] > q["arm"] - 0.1) or side < 0 and i == k == 0:
					continue
				way = unit(top[i + 1] - top[i]) * 0.012
				w = ways[i]
				tri = [f + w * 0.012, h + w * 0.012 - UP * 0.02, h + w * 0.12 - UP * 0.02, f + w * (0.12 + 0.55 * high)]   # its edge between the plate's two sheets
				webs += loft([[p - way for p in tri], [p + way for p in tri]])
		mesh += webs if side > 0 else webs.mirrored()
	# to port a closed box in the corner, a round cover on its inboard side; from each corner a plate runs aft, a lip along its head
	arm = lambda x, row: np.array([x, np.interp(x, [row[3][0], row[2][0]], [row[3][1], row[2][1]]), np.interp(x, [row[3][0], row[2][0]], [row[3][2], row[2][2]])])
	inner = [np.array(v, float) for v in q["inner"]]
	head = [top[1] - (0.03, 0.02, 0), top[2] - (0.03, 0.02, 0.02), arm(q["arm"], top) - (0.02, 0.02, 0.02), *inner]
	low = [foot[1] - (0.03, 0, 0), foot[2] - (0.03, 0, 0.02), arm(q["arm"], foot) - (0.04, 0, 0.04), *inner]
	corner = loft([[np.array([p[0], deck(p[0]) - 0.03, p[2]]) for p in low], head]).outward()
	side = Face((head[3] + head[4]) / 2 - UP * 0.42, np.cross(UP, head[3] - head[4]) * (1, 0, 1))
	side = side if side.normal[2] < 0 else Face(side.origin, -side.normal)
	corner += side.slab(ellipse(0.25, 0.27, 24), 0.03, 0.03) + _studs(side, ellipse(0.23, 0.23, 12), 0.2, 0.012, 0.03)
	mesh += corner.mirrored()
	for s, ends in ((1, q["plate"]["starboard"]), (-1, q["plate"]["port"])):
		p, r = (np.array(v, float) for v in ends)
		over = unit(np.cross(UP, r - p))
		over = over if over[2] > 0 else -over
		down = lambda v: np.array([v[0], deck(v[0]) - 0.03, v[2]])
		plate_ = loft([[down(v), v, v + over * 0.03, down(v) + over * 0.03] for v in (p, r)]).outward() + loft([[v - over * 0.02, v - over * 0.02 + UP * 0.02, v + over * 0.12 + UP * 0.02, v + over * 0.12] for v in (p, r)]).outward()
		mesh += plate_ if s > 0 else plate_.mirrored()
	# the white frames along the front, each on two arms from the plate
	x, y, wide = q["frames"]["at"]
	for z in q["frames"]["middles"]:
		ends = [np.array([x, y, z + s * wide / 2]) for s in (-1, 1)]
		mesh += tube(ends[0] - (0, 0, 0.026), ends[1] + (0, 0, 0.026), 0.026, segments=8, paint="white")
		for p in ends:
			back = p[1] - 0.2
			mesh += sweep([p, p - (0, 0.14, 0), np.array([np.interp(back, [foot[0][1], top[0][1]], [foot[0][0], top[0][0]]) - 0.01, back, p[2]])], 0.022, 7, "white")
	# the bars by the port box, and the gear stowed in the starboard arm
	for x, z, h in q["bars"]:
		mesh += tube((x, deck(x) - 0.02, z), (x, deck(x) + h, z), 0.024, segments=8, paint="dark")
	x, z, wide, h = q["gear"]
	mesh += box((x, deck(x) + h / 2 - 0.02, z), (wide, h, wide * 0.9), paint="dark", top=0.94) + box((x, deck(x) + h, z), (wide, 0.07, wide * 0.9), paint="white")
	return mesh


def facing_(mesh, way):
	return S.facing(mesh, lambda c: way)


# --- the after silo's cells -------------------------------------------------

def mouths():
	# What opens in each after block's plates, [side of the ship, module's middle, (fore x, z, after x, z)]: its cells' mouths,
	# each under the middle of its lid, and the uptake under its vent
	b, m = L["silo"]["block"], L["silo"]["module"]
	half, (long_, wide), out = m["mouth"] / 2, m["uptake"], []
	under = m["hinge"] - 0.1 - m["lid"][1] / 2
	for s in (1, -1):
		z = s * b["middle"]
		for middle in m["middles"]:
			out.append((s, middle, (middle + long_ / 2, z - wide / 2, middle - long_ / 2, z + wide / 2)))
			for row in (-1, 1):
				for k in (1.5, 0.5, -0.5, -1.5):
					x, c = middle + k * m["pitch"], z + row * under
					out.append((s, middle, (x + half, c - half, x - half, c + half)))
	return out


def wells():
	# The after cells and their uptakes from the inside, each a black box open at the plate
	top, deep, mesh = L["silo"]["block"]["top"] + 0.022, L["silo"]["module"]["deep"], Mesh()
	for _, _, (xa, z0, xb, z1) in mouths():
		ring = lambda k, up: [(xa + k, up, z1 + k), (xa + k, up, z0 - k), (xb - k, up, z0 - k), (xb - k, up, z1 + k)]
		mesh += loft([ring(WALL, top - deep - WALL), ring(WALL, top), ring(0, top), ring(0, top - deep)], "bore")
	return mesh


def shafts():
	# Where the cells pass through the deck: [(fore x, z, after x, z)], each within what stands on it there
	b, q = L["silo"]["block"], L["ceptor"]
	out = [(b["fore"] - SKIRT - 0.04, s * b["middle"] - b["half"] + SKIRT + 0.04, b["aft"] + SKIRT + 0.04, s * b["middle"] + b["half"] - SKIRT - 0.04) for s in (1, -1)]
	for z0, z1 in (q["z"][:2], q["z"][2:]):
		for a, c in ((z0, z1), (-z1, -z0)):
			out.append((max(q["x"]) + 0.36, a - 0.36, min(q["x"]) - 0.36, c + 0.36))
	return out


def through(mesh):
	# A level deck with the shafts cut out of it
	level = np.array([[0, 0, 1.0], [1, 0, 0], [0, 1, 0]])   # the ship's (z, x, y): its plan, seen from above
	mesh = mesh.moved(level)
	for xa, z0, xb, z1 in shafts():
		mesh = opened(mesh, [(z0, xb), (z1, xb), (z1, xa), (z0, xa)])
	return mesh.moved(level.T)


def blocks():
	# The two plates the lids lie on, with their bolted rims, props and hinge blocks
	b, m, mesh, floor = L["silo"]["block"], L["silo"]["module"], Mesh(), L["silo"]["floor"]
	x0, x1, h, y = b["aft"], b["fore"], b["half"], b["top"]
	for s in (1, -1):
		z = s * b["middle"]
		ring = lambda k, up: [(x1 - k, up, z + h - k), (x1 - k, up, z - h + k), (x0 + k, up, z - h + k), (x0 + k, up, z + h - k)]
		mesh += loft([ring(0.0, y - b["thick"]), ring(0.0, y - 0.05), ring(0.03, y)], caps=(False, False))
		inner = SKIRT + 0.04   # its underside, as far in as what holds it up
		under = Face(((x0 + x1) / 2, y - b["thick"], z), (0, -1, 0), (1, 0, 0))
		plan = lambda k: [under.flat(p) for p in ring(k, y - b["thick"])]
		mesh += under.sheet(plan(0.0), [plan(inner)], "dark")
		# (its top is left open under the modules' plates, which lie too close over it to tell apart from afar)
		top = lambda x, x_, z0, z1: Mesh().add([(x_, y, z1), (x_, y, z0), (x, y, z0), (x, y, z1)], [(0, 1, 2, 3)])
		mesh += top(x0 + 0.03, x1 - 0.03, z + 0.9, z + h - 0.03) + top(x0 + 0.03, x1 - 0.03, z - h + 0.03, z - 0.9)
		edges = [x0 + 0.03, *(e for k in sorted(m["middles"]) for e in (k - 1.23, k + 1.23)), x1 - 0.03]
		for a, c in zip(edges[::2], edges[1::2]):
			mesh += top(a, c, z - 0.9, z + 0.9)
		mesh += S.facing(loft([ring(SKIRT, floor - 0.02), ring(SKIRT, y - b["thick"] + 0.01)], "dark", caps=(False, False)), lambda c: c - ((x0 + x1) / 2, c[1], z))
		for x in np.linspace(x0 + 0.4, x1 - 0.4, 6):
			for e in (1, -1):
				mesh += between((x - 0.015, floor - 0.01, z + e * (h - 0.17)), (x + 0.015, y - b["thick"], z + e * (h - 0.02)), "dark")
		face = Face(((x0 + x1) / 2, y, z), UP, (1, 0, 0))
		mesh += _studs(face, inset(rectangle(-h, -(x1 - x0) / 2, h, (x1 - x0) / 2), 0.075), 0.115, 0.018, 0.0)
		for middle in m["middles"]:
			plate = rectangle(-0.93, -2.52 / 2, 0.93, 2.52 / 2)
			module = Face((middle, y + 0.022, z), UP, (1, 0, 0))
			holes = [[module.flat((x, y, z_)) for x, z_ in ((xa + WALL, z0 - WALL), (xa + WALL, z1 + WALL), (xb - WALL, z1 + WALL), (xb - WALL, z0 - WALL))]
				for side_, at, (xa, z0, xb, z1) in mouths() if (side_, at) == (s, middle)]
			mesh += module.sheet(plate, holes)
			mesh += S.facing(loft([[module.at(u, v, h) for u, v in plate] for h in (-0.032, 0.0)], caps=(False, False)), lambda c: c - (middle, c[1], z))
	for hinge, out in lids():
		# the hinge's two lugs on their foot, and the round drive beside them
		c = np.array(hinge)
		mesh += box(c + (0.12, -0.035, out * 0.1), (0.2, 0.09, 0.17)) + box(c + (-0.1, -0.05, out * 0.07), (0.16, 0.06, 0.2))
		mesh += tube(c + (-0.2, 0.0, out * 0.035), c + (-0.02, 0.0, out * 0.035), 0.05, segments=12)
	for x, z, s in vents()[::2]:
		# the peaked ends the vent's leaves lie on
		for e in (1, -1):
			long_, wide, high = m["vent"]
			face = [(x + e * long_ / 2, y + 0.02, z + wide), (x + e * long_ / 2, y + 0.02, z - wide), (x + e * long_ / 2, y + high - 0.012, z)]
			mesh += loft([[np.array(p) for p in face], [np.array(p) - (e * 0.03, 0, 0) for p in face]])
	return mesh + wells()


def lids():
	# Every after lid as (its hinge's middle, the way outboard from its cell), block by
	# block to port then starboard, fore to aft, each module's port row first
	q, m = L["silo"]["block"], L["silo"]["module"]
	out = []
	for s in (-1, 1):
		for middle in m["middles"]:
			for row in (-1, 1):
				for k in (1.5, 0.5, -0.5, -1.5):
					out.append(((middle + k * m["pitch"], q["top"] + 0.085, s * q["middle"] + row * m["hinge"]), row))
	return out


def lid():
	# One lid shut about its hinge at the origin, the cell toward -z, opening by a turn about x
	long_, wide, thick = L["silo"]["module"]["lid"]
	near, far = -0.1, -0.1 - wide
	ring = lambda k, up: [(long_ / 2 - k, up, near - k), (long_ / 2 - k, up, far + k), (-long_ / 2 + k, up, far + k), (-long_ / 2 + k, up, near - k)]
	mesh = loft([ring(0.055, -0.062), ring(0.02, -0.062), ring(0.0, -0.045), ring(0.0, 0.0), ring(0.03, thick - 0.062)], "grey", ends=("dark", "lid"))
	for x in (0.17, -0.1):
		mesh += loft([[(x - 0.025, -0.045, 0.03), (x + 0.025, -0.045, 0.03), (x + 0.025, 0.035, 0.03), (x - 0.025, 0.035, 0.03)], [(x - 0.025, -0.02, -0.18), (x + 0.025, -0.02, -0.18), (x + 0.025, 0.035, -0.18), (x - 0.025, 0.035, -0.18)]])
	mesh += tube((0.21, 0, 0), (-0.14, 0, 0), 0.022, segments=8)
	return mesh


def vents():
	# Each vent leaf as (its module's middle x, the ridge's z, the side it opens to)
	q, m = L["silo"]["block"], L["silo"]["module"]
	return [(x, s * q["middle"], row) for s in (-1, 1) for x in m["middles"] for row in (-1, 1)]


def vent():
	# One leaf of a vent about its lower outer edge at the origin, its ridge toward -z
	long_, wide, high = L["silo"]["module"]["vent"]
	h = long_ / 2 - 0.005
	top = [(h, 0.0, 0.0), (-h, 0.0, 0.0), (-h, high - 0.02, -wide + 0.002), (h, high - 0.02, -wide + 0.002)]
	n = unit((0, wide, high))
	# (upright along the ridge, where the other leaf meets it)
	off = lambda h: [np.array(p) + (n * h if p[2] == 0 else UP * h / n[1]) for p in top]
	mesh = loft([off(-0.016), off(0.006)], ends=("lid", "grey"))
	face = Face((0, (high - 0.02) / 2, -wide / 2), n)
	for x in np.linspace(-h + 0.2, h - 0.2, 6):
		mesh += face.slab(rectangle(x - 0.05, 0.03, x + 0.05, 0.05), 0.014, 0.0)
	return mesh


def laid(one, hinge, way):
	# A pattern laid at its hinge, turned round where it opens to port
	return one.moved(None if way > 0 else turn(UP, 180), hinge)


def vent_hinge(x, z, way):
	return np.array([x, L["silo"]["block"]["top"] + 0.022, z + way * L["silo"]["module"]["vent"][1]])


def shut():
	# Every lid and vent leaf in place, for a model seen without the engine
	mesh, a, b = Mesh(), lid(), vent()
	for hinge, way in lids():
		mesh += laid(a, hinge, way)
	for x, z, way in vents():
		mesh += laid(b, vent_hinge(x, z, way), way)
	return mesh + lidded()


# --- what hangs on the box --------------------------------------------------

def side_face():
	(xf, yf, zf, xa, ya, za), (xt, yt, zt, xb, yb, zb) = L["silo"]["foot"], L["silo"]["top"]
	n = np.cross(np.subtract((xt, yt, zt), (xf, yf, zf)), np.subtract((xa, ya, za), (xf, yf, zf)))
	return Face((xf, yf, zf), n if n[2] > 0 else -n)


def fore_face():
	(xf, yf, _, _, _, _), (xt, yt, _, _, _, _) = L["silo"]["foot"], L["silo"]["top"]
	return Face((xf, yf, 0), (1, (xf - xt) / (yt - yf), 0))


def watertight(face, outline):
	# A door with round corners, six clips and its red corner
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	frame = rectangle(u0, v0, u1, v1, 0.13, 4)
	mesh = face.ring(inset(frame, -0.03), inset(frame, 0.03), 0.03, 0.01) + face.slab(inset(frame, 0.035), 0.055, 0.01)
	for v in (v0 + 0.13, (v0 + v1) / 2, v1 - 0.13):
		mesh += tube(face.at(u0 + 0.13, v, 0.05), face.at(u0 + 0.13, v, 0.1), 0.018, segments=8, paint="dark") + tube(face.at(u0 + 0.13, v, 0.09), face.at(u0 + 0.2, v + 0.1, 0.09), 0.012, segments=6, paint="dark")
	for v in (v0 + 0.16, v1 - 0.16):
		mesh += face.slab(rectangle(u1 - 0.09, v - 0.035, u1 + 0.06, v + 0.035), 0.085, 0.0)
	mesh += face.slab([(u0 + 0.05, v1 - 0.05), (u0 + 0.05, v1 - 0.2), (u0 + 0.2, v1 - 0.05)], 0.057, -0.05, "red")
	return mesh


def manhole(face, u, v, a, b):
	# An oval bolted cover with two grips
	mesh = face.slab(ellipse(a, b, 24, (u, v)), 0.018, 0.005) + _studs(face, ellipse(a - 0.025, b - 0.025, 18, (u, v)), 0.09, 0.009, 0.018)
	for s in (0.45, -0.45):
		x = u + s * a
		mesh += sweep([face.at(x, v - 0.09, 0.0), face.at(x, v - 0.09, 0.06), face.at(x, v + 0.09, 0.06), face.at(x, v + 0.09, 0.0)], 0.009, 6)
	return mesh


def speaker(face, u, v, size=1.0):
	# A loud hailer's horn on its bracket, looking along the wall's outward way and down
	way = unit(face.normal + np.array([0, -0.5, 0]))
	c = face.at(u, v, 0.14)
	return tube(face.at(u, v, -0.01), c, 0.02, segments=8) + lathe(c - way * 0.1, way, [(h * size, r * size) for h, r in ((0, 0.05), (0.1, 0.055), (0.16, 0.075), (0.3, 0.12), (0.31, 0.125), (0.31, 0.11), (0.16, 0.05))], 18, ["grey"] * 4 + ["dark"] * 2)


def pipe(face, u, v):
	# A pipe's end bent down
	return sweep([face.at(u - 0.08, v - 0.12, -0.02), face.at(u - 0.08, v - 0.12, 0.1)] + [face.at(u - 0.08 * math.cos(t), v + 0.08 * math.sin(t), 0.1) for t in np.linspace(0, math.pi, 7)] + [face.at(u + 0.08, v - 0.1, 0.1)], 0.036, 10)


def box_fittings():
	q, mesh = L["silo"], Mesh()
	a, face = q["after"], S.after_silo()
	at = lambda y, z: face.flat(put(face, y=y, z=z))
	for z0, y0, z1, y1, bars in a["louvres"]:
		(u0, v0), (u1, v1) = at(y0, z0), at(y1, z1)
		mesh += louvre_panel(face, u0, v0, u1, v1, bars)
	for z0, y0, z1, y1 in a["vents"]:
		mesh += louvre_panel(face, *at(y0, z0), *at(y1, z1), 0, 0.07)
	z0, y0, z1, y1 = a["slots"]
	(u0, v0), (u1, v1) = at(y0, z0), at(y1, z1)
	u0, u1 = sorted((u0, u1))
	mesh += face.slab(rectangle(u0, v0, u1, v1, 0.12, 4), 0.012, 0.005)
	for k in (0, 1):
		c = at(y0, a["slot"][k])[0]
		mesh += louvre_panel(face, c - 0.27, v0 + 0.13, c + 0.27, v0 + 0.36, 0, 0.055)
	for z0, y0, z1, y1 in a["doors"]:
		mesh += watertight(face, [at(y0, z0), at(y1, z1)])
	z, y, r, h = a["manhole"]
	mesh += manhole(face, *at(y, z), r, h)
	z0, z1 = a["ladder"]
	(u0, v0), (u1, _) = at(7.7, z0), at(7.7, z1)
	mesh += ladder(face, min(u0, u1), max(u0, u1), v0, at(9.4, 0)[1], 0.12)
	for z, y in a["lamps"]:
		mesh += lamp(face, *at(y, z), 0.3, 0.24)
	for z0, y0, z1, y1 in a["lockers"]:
		(u0, v0), (u1, v1) = at(y0, z0), at(y1, z1)
		mesh += locker(face, rectangle(u0, v0, u1, v1), 0.3)
	for z, y, w, h in a["boxes"]:
		mesh += _slab(face, *at(y, z), w, h, 0.24)
	mesh += pipe(face, *at(a["pipe"][1], a["pipe"][0])) + speaker(face, *at(a["horn"][1], a["horn"][0]))
	u, v = at(a["alarm"][1], a["alarm"][0])
	mesh += _slab(face, u, v, 0.2, 0.3, 0.04) + lathe(face.at(u, v, 0.03), face.normal, [(0, 0.09), (0.06, 0.09), (0.1, 0.05)], 14, "white")
	# the sides
	b, half, face = q["side"], Mesh(), side_face()
	low, high = q["foot"][1], q["top"][1]
	for x0, x1 in b["panels"]:
		(u0, v0), (u1, v1) = (face.flat(put(face, x=x, y=y)) for x, y in ((x0, low + 0.03), (x1, high - 0.27)))
		seam = rectangle(u0, v0, u1, v1, 0.42, 6)
		half += face.slab(seam, 0.006, 0.0) + _studs(face, inset(seam, 0.06), 0.16, 0.011, 0.006)
	on = lambda x, y: face.flat(put(face, x=x, y=y))
	for x, y in b["lamps"]:
		half += lamp(face, *on(x, y), 0.3, 0.24)
	half += lifering(face, *on(*b["ring"])) + manhole(face, *on(*b["manhole"]), 0.2, 0.32)
	(u0, v0), (u1, v1) = on(*b["sign"][:2]), on(*b["sign"][2:])
	half += face.slab(rectangle(u0, v0, u1, v1), 0.015, 0.0)
	for x, y in b["clamps"]:
		half += _slab(face, *on(x, y), 0.1, 0.17, 0.09, "pot")
	u, v = on(*b["box"])
	half += locker(face, rectangle(u - 0.2, v - 0.2, u + 0.2, v + 0.2), 0.18)
	ends = [on(x, y) for x, y in b["clamps"]]
	half += sweep([face.at(ends[0][0], ends[0][1], 0.05), face.at(u - 0.3, v - 0.42, 0.03), face.at(u, v - 0.2, 0.05)], 0.014, 5, "black")
	half += sweep([face.at(u, v - 0.2, 0.05), face.at(u + 0.2, v - 0.4, 0.03), face.at(*ends[1], 0.05), face.at(ends[1][0] + 0.45, ends[1][1] - 0.12, 0.03), face.at(*ends[2], 0.05)], 0.014, 5, "black")
	mesh += half.both()
	# the front
	c, face = q["fore"], fore_face()
	on = lambda y, z: face.flat(put(face, y=y, z=z))
	for s in (1, -1):
		mesh += lamp(face, *on(c["lamps"][1], s * c["lamps"][0]), 0.3, 0.24) + speaker(face, *on(c["horns"][1], s * c["horns"][0]))
		mesh += manhole(face, *on(c["manholes"][1], s * c["manholes"][0]), 0.2, 0.32)
	white = locker(face, rectangle(*np.subtract(on(c["box"][1], c["box"][0]), (0.14, 0.2)), *np.add(on(c["box"][1], c["box"][0]), (0.14, 0.2))), 0.2)
	white.paints = ["cream"] * len(white.paints)
	mesh += white
	# the davit's post stowed across the after face, and the vent's covers on the deck
	p, h = (np.array(v, float) for v in q["post"])
	way = unit(h - p)
	mesh += lathe((p[0], deck(p[0]), p[2]), UP, [(-0.02, 0.3), (0.05, 0.3), (0.06, 0.17), (0.3, 0.17)], 20) + tube(p + way * 0.05, h, 0.165, segments=20) + tube(h, h + way * 0.32, 0.15, segments=16, paint="dark")
	mesh += tube(p + way * 1.9, p + way * 1.96, 0.185, segments=20) + tube(p + way * 2.9, p + way * 2.96, 0.185, segments=20)
	side_ = unit(np.cross(way, (1, 0, 0)))
	side_ = side_ if side_[1] > 0 else -side_
	mesh += loft([[p + way * s - side_ * d + np.array([e, 0, 0]) for d, e in ((0.12, 0.012), (0.36, 0.012), (0.36, -0.012), (0.12, -0.012))] for s in (0.45, 1.95)])
	mesh += loft([[p + way * s + side_ * d + np.array([e, 0, 0]) for d, e in ((0.12, 0.012), (0.42, 0.012), (0.42, -0.012), (0.12, -0.012))] for s in (2.05, 2.7)])
	mesh += between((h[0] - 0.05, h[1] - 0.75, h[2] - 0.75), (S.L["silo"]["foot"][3] + 0.05, h[1] - 0.2, h[2] - 0.62))
	x0, x1, z0, z1 = q["stand"]
	y, m = deck(x0) - 0.02, (z0 + z1) / 2
	mesh += prism([(x1, z0), (x0, z0), (x0, m), (x1, m)], y, y + 0.55) + prism([(x1, z0), (x0, z0), (x0, m), (x1, m)], y + 0.55, y + 1.05, [(x1 - 0.06, z0 + 0.06), (x0 + 0.06, z0 + 0.06), (x0 + 0.06, m - 0.06), (x1 - 0.06, m - 0.06)])
	mesh += prism([(x1, m), (x0, m), (x0, z1), (x1, z1)], y, y + 0.5, [(x1 - 0.08, m), (x0 + 0.08, m), (x0 + 0.08, z1 - 0.1), (x1 - 0.08, z1 - 0.1)])
	return mesh


def louvre_panel(face, u0, v0, u1, v1, bars=0, rim=0.09):
	# A bolted frame round upright slats
	u0, u1 = sorted((u0, u1))
	outer = rectangle(u0, v0, u1, v1)
	inner = inset(outer, rim)
	from kit import ribs
	mesh = face.ring(outer, inner, 0.02, 0.005) + ribs(face, inner, 0.035, False, 0.4, 0.002, 0.016)
	mesh += _studs(face, inset(outer, rim / 2), 0.16, 0.012, 0.02)
	for k in range(bars):
		v = v0 + (v1 - v0) * (k + 1) / (bars + 1)
		mesh += face.slab(rectangle(u0 + rim, v - 0.015, u1 - rim, v + 0.015), 0.022, 0.0)
	return mesh


# --- the forward silo -------------------------------------------------------

def ceptor():
	q, mesh = L["ceptor"], Mesh()
	p, thick = q["plate"], q["plate"]["thick"]
	(a0, b0, z0), (a1, b1, z1), high = p["foot"], p["top"], p["high"]
	ya, yb = deck(a0) - 0.03, deck(b0) - 0.03
	half = Mesh()
	outer = [np.array(v) for v in ((a0, ya, z0), (b0, yb, z0), (b1, yb + high, z1), (a1, ya + high, z1))]
	inner = [v - (0, 0, thick) for v in outer]
	face = Face(inner[0], np.cross(np.subtract(inner[1], inner[0]), np.subtract(inner[3], inner[0])))
	face = face if face.normal[2] < 0 else Face(inner[0], -face.normal)
	inner = [face.at(*face.flat(v)) for v in inner]   # one flat sheet, whose edges the plate's others meet
	n = lambda c: c - np.mean(outer + inner, axis=0)
	half += S.facing(Mesh().add(outer + inner, [(0, 1, 2, 3), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]), n)
	holes = []
	span = (b1 - a1) / 3
	for k in range(3):
		x = a1 + span * (k + 0.5)
		(u0, v0), (u1, v1) = (face.flat(put(face, x=x + s * span * 0.39, y=deck(x) + h)) for s, h in ((-1, 0.16), (1, 0.78)))
		holes.append(rectangle(u0, v0, u1, v1, 0.2, 5))
	outline = [face.flat(v) for v in inner]
	half += face.sheet(outline if area(outline) > 0 else outline[::-1], holes)
	for h in holes:
		half += face.recess(h, thick - 0.03, "grey", "grey")
	(u, v) = Face((0, 0, 0), (0, 0, 1)).flat((b1 - 0.55, 0, 0))
	side_ = Face(outer[0], np.cross(np.subtract(outer[1], outer[0]), np.subtract(outer[3], outer[0])))
	side_ = side_ if side_.normal[2] > 0 else Face(outer[0], -side_.normal)
	half += _slab(side_, *side_.flat(put(side_, x=b1 - 0.55, y=yb + high - 0.13)), 0.2, 0.17, 0.02)
	# the coamings, a flange round each tube, which is open to its foot
	bore, deep = q["tube"]
	wall = bore + 0.03
	x0, x1 = min(q["x"]) - 0.44, max(q["x"]) + 0.44
	for a, b in (q["z"][:2], q["z"][2:]):
		foot = [(x1, a - 0.46), (x0, a - 0.46), (x0, b + 0.46), (x1, b + 0.46)]
		y = deck(x1) + q["coaming"]
		top = Face(((x0 + x1) / 2, y, (a + b) / 2), UP, (1, 0, 0))
		flat, holes = [top.flat((x, y, z)) for x, z in foot], []
		for place, way in tubes():
			c = place + way * (y - place[1]) / way[1]
			if a - 0.1 < c[2] < b + 0.1:   # cut in the thickness of the tube's own wall
				holes.append([top.flat((c[0] + math.cos(t) * (bore + wall) / 2, y, c[2] + math.sin(t) * (bore + wall) / 2 / way[1])) for t in np.linspace(0, 2 * math.pi, 24, endpoint=False)])
		half += top.sheet(flat if area(flat) > 0 else flat[::-1], holes, "deck")
		half += S.facing(loft([[(x, h, z) for x, z in foot] for h in (deck(x0) - 0.05, y)], "deck", caps=(False, False)), lambda c: c - ((x0 + x1) / 2, c[1], (a + b) / 2))
	mesh += half.both()
	for place, way in tubes():
		mesh += lathe(place - way * 0.03, way, [(-deep - 0.03, 0), (-deep - 0.03, wall), (0, wall), (0, 0.37), (0.055, 0.37), (0.06, 0.34), (0.075, 0.34), (0.075, bore), (-deep, bore), (-deep, 0)], 24,
			["bore", "bore", "grey", "grey", "grey", "grey", "grey", "bore", "bore"])
		for k in range(8):
			t = 2 * math.pi * k / 8
			u, v = unit(np.cross(way, (0, 0, 1))), None
			v = np.cross(way, u)
			c = place + (u * math.cos(t) + v * math.sin(t)) * 0.353
			mesh += tube(c, c + way * 0.045, 0.012, segments=6)
	return mesh


def tubes():
	# Each forward cell as (the middle of its tube's mouth, the way it points),
	# port to starboard, each three from fore to aft
	q = L["ceptor"]
	y = deck(max(q["x"]) + 0.44) + q["coaming"]
	out = []
	for z in [-v for v in q["z"][::-1]] + list(q["z"]):
		way = unit((0, math.cos(math.radians(q["lean"])), math.copysign(math.sin(math.radians(q["lean"])), z)))
		for x in q["x"][::-1]:
			out.append((np.array([x, y + 0.03, z]), way))
	return out


def cap():
	# A domed weather cover on its clamped rim, its foot at the origin
	r, h = L["ceptor"]["cap"]
	dome = [(0.05 + (h - 0.05) * math.sin(t), r * math.cos(t) ** 0.85) for t in np.linspace(0, math.pi / 2, 10)]
	dome[-1] = (h, 0)
	mesh = lathe((0, 0, 0), UP, [(0.0, r + 0.02), (0.035, r + 0.02), (0.04, r + 0.005)] + dome, 28, "cap")
	mesh += box((r + 0.035, 0.02, 0), (0.05, 0.05, 0.09), paint="dark")
	return mesh


def flat_lid():
	# The flat end of a tube, its middle at the origin
	r = L["ceptor"]["lid"]
	return lathe((0, 0, 0), UP, [(0.0, r), (0.02, r), (0.028, r - 0.02)], 24, "cap")


def stood(one, place, way):
	# A pattern stood on a tube's mouth
	a = math.degrees(math.atan2(way[2], way[1]))
	return one.moved(turn((1, 0, 0), a), place)


def capped():
	mesh, one = Mesh(), cap()
	for place, way in tubes():
		mesh += stood(one, place + way * 0.045, way)
	return mesh


def lidded():
	mesh, one = Mesh(), flat_lid()
	for place, way in tubes():
		mesh += stood(one, place + way * 0.045, way)
	return mesh


# --- the deck's gear --------------------------------------------------------

def bollard(x, z, r, high):
	# Bare metal, polished by the ropes, a thin lip round its head
	return lathe((x, deck(x), z), UP, [(-0.02, r + 0.04), (0.05, r), (high - 0.06, r), (high - 0.05, r + 0.035), (high, r + 0.035)], 20, "steel")


def gear():
	q, mesh, half = L["foredeck"], Mesh(), Mesh()
	# the hatch over the chain, its cover's ribs and the fittings round it
	fore, aft, wide = q["hatch"]
	y = deck(fore)
	mesh += prism([(fore, wide), (fore, -wide), (aft + 1.05, -wide), (aft + 1.05, wide)], y - 0.2, y + 0.05) + prism([(aft + 1.0, wide - 0.03), (aft + 1.0, -wide + 0.03), (aft, -wide + 0.03), (aft, wide - 0.03)], deck(aft) - 0.05, deck(aft) + 0.12)
	for t in np.linspace(aft + 0.1, aft + 0.9, 6):
		mesh += between((t - 0.02, deck(aft) + 0.1, -wide + 0.06), (t + 0.02, deck(aft) + 0.15, wide - 0.06))
	mesh += lathe((75.72, deck(75), 0.0), UP, [(-0.05, 0.1), (0.16, 0.1), (0.17, 0.06), (0.24, 0.06)], 14)
	for s in (1, -1):
		x, z = q["lamps"]
		mesh += box((x, deck(x) + 0.05, s * z), (0.22, 0.14, 0.14), paint="white")
		(x0, z0), (x1, z1) = q["wire"]
		way = [(x, deck(x) + 0.035, s * np.interp(x, [x1, x0], [z1, z0])) for x in np.linspace(x0, x1, 9)]
		mesh += sweep(way, 0.009, 5, "rail")
		mesh += box((x0, deck(x0) + 0.02, s * z0), (0.22, 0.07, 0.1))
	for x, z, a, b, h in q["boxes"]:
		mesh += box((x, deck(x) + 0.03, z), (a + 0.1, 0.1, b + 0.1)) + box((x, deck(x) + (h - 0.06) / 2, z), (a, h - 0.06, b))
		mesh += box((x, deck(x) + h - 0.03, z), (a + 0.05, 0.06, b + 0.05), paint="white", top=0.96) + box((x + a * 0.15, deck(x) + h + 0.03, z), (a * 0.4, 0.08, b * 0.35), paint="white", top=0.9)
	x, z, h = q["post"]
	mesh += lathe((x, deck(x), z), UP, [(-0.02, 0.1), (0.03, 0.1), (0.04, 0.05), (h, 0.05), (h + 0.02, 0.065), (h + 0.12, 0.065)], 12)
	for x, z, r, high in q["bollards"]:
		half += bollard(x, z, r, high)
	for pair in (q["bollards"][:2], q["bollards"][2:]):
		(a, z, *_), (b, *_) = pair
		# their plinth, its top along the deck's own rise
		half += loft([[(x, deck(x) + up, z + out) for up, out in ((-0.05, 0.36), (0.035, 0.36), (0.035, -0.36), (-0.05, -0.36))] for x in (min(a, b) - 0.42, max(a, b) + 0.42)])
	(x, z, r), port = q["ring"], q["ring_port"]
	mesh += ring(x, z, r) + ring(port, z, r).mirrored()
	for side, (a, b) in q["ledge"].items():
		# the plate they stand on, a little out over her side
		out = lambda x, by: (x, S.KNUCKLE(x)[1] + by)
		one = prism([out(b, 0.06), out(b, -0.45), out(a, -0.45), out(a, 0.06)], deck(a) - 0.03, deck(b) + 0.04)
		mesh += one if side == "starboard" else one.mirrored()
	half += floats() + screen()
	mesh += half.both()
	return mesh


def ring(x, z, r):
	# A fairlead at the deck's edge: a round eye between two raked cheeks
	y, outer = deck(x), r + 0.1
	c = np.array([x, y + 0.37, z])
	mesh = shell(c, (0, 0, 1), [(-0.13, outer - 0.03), (-0.1, outer), (0.1, outer), (0.13, outer - 0.03), (0.13, r + 0.05), (0.06, r), (-0.06, r), (-0.13, r + 0.05)], paint="steel")
	for s in (1, -1):
		cheek = [(0.42, -0.04), (outer, 0.37), (r + 0.05, 0.37), (0.1, 0.12), (0.1, -0.04)]
		mesh += loft([[(x + s * a, y + b, z + d) for a, b in cheek] for d in (-0.11, 0.11)], "steel").outward()
	return mesh + between((x - 0.1, y - 0.04, z - 0.11), (x + 0.1, y + 0.13, z + 0.11), "steel")


def float_mouths():
	# The starboard floating decoys' two tubes: (the middle of each lid, which goes with the decoy, the way it points)
	q = L["foredeck"]["tubes"]
	return [(np.array([x, y, z]) + unit((0, y - q["inner_high"], z - q["inner"])) * 0.09, unit((0, y - q["inner_high"], z - q["inner"]))) for x, y, z in q["ends"]]


def floats():
	# The floating decoys' two tubes over the deck's edge, in saddles on a beam that stands on feet
	q, mesh = L["foredeck"]["tubes"], Mesh()
	r, z0, y0, foot = q["radius"], q["inner"], q["inner_high"], q["beam"]
	for x, y, z in q["ends"]:
		a, b = np.array([x, y0, z0]), np.array([x, y, z])
		way, long = unit(b - a), float(np.linalg.norm(b - a))
		mesh += lathe(a, way, [(0, r * 0.7), (0.06, r), (long - 0.06, r), (long - 0.06, r + 0.015), (long, r + 0.015), (long + 0.01, r + 0.005), (long + 0.075, 0.05), (long + 0.09, 0.05)], 28)
		for s in q["saddles"]:
			t = (s - z0) / (z - z0)
			high = y0 + (y - y0) * t
			mesh += loft([[(x - 0.4, foot - 0.01, s + d), (x + 0.4, foot - 0.01, s + d), (x + r + 0.03, high, s + d), (x - r - 0.03, high, s + d)] for d in (-0.02, 0.02)]).outward()
			mesh += loft([[(x + d, foot - 0.01, s + 0.01), (x + d, foot - 0.01, s - 0.16), (x + d, high - r + 0.02, s + 0.01)] for d in (-0.02, 0.02)]).outward()
	# the frame that stands beside each, at its inner end
	z, wide, high = q["frame"]
	for x, _, _ in q["ends"]:
		x += r + 0.05
		for a in (x, x + wide):
			mesh += between((a - 0.03, deck(a) - 0.03, z - 0.03), (a + 0.03, high - 0.05, z + 0.03))
		mesh += between((x - 0.05, high - 0.06, z - 0.05), (x + wide + 0.05, high, z + 0.05))
	x0, x1 = q["ends"][0][0] - 0.48, q["ends"][1][0] + 0.48
	for s in q["saddles"]:
		mesh += between((x0, foot - 0.08, s - 0.2), (x1, foot, s + 0.06))
		for x in (x0, (x0 + x1) / 2, x1):
			w = 0.12 if x in (x0, x1) else 0.2
			mesh += between((max(x - w, x0), deck(x) - 0.03, s - 0.18), (min(x + w, x1), foot - 0.07, s + 0.04))
	x0, x1, z0, z1, high = q["locker"]
	return mesh + prism([(x1, z1), (x1, z0), (x0, z0), (x0, z1)], deck(x0) - 0.03, high) + prism([(x1 + 0.02, z1 + 0.02), (x1 + 0.02, z0 - 0.02), (x0 - 0.02, z0 - 0.02), (x0 - 0.02, z1 + 0.02)], high - 0.05, high + 0.01)


def screen():
	# The plate that keeps the sea off the tubes, a flange down its outer end, brackets behind; the fairlead's bitts stand before it
	q, mesh = L["foredeck"]["screen"], Mesh()
	(x0, y0, z0), (x1, y1, z1), inner = q["foot"], q["top"], q["inner"]
	mesh += loft([[(x0, y0 - 0.03, z), (x1, y1, w), (x1 - 0.02, y1, w), (x0 - 0.02, y0 - 0.03, z)] for z, w in ((inner, inner), (z0, z1))]).outward()
	mesh += loft([[(x + a, y, z + b) for a, b in ((-0.03, -0.005), (0.1, -0.005), (0.1, 0.03), (-0.03, 0.03))] for x, y, z in ((x0, y0 - 0.03, z0), (x1, y1, z1))]).outward()
	for t in np.linspace(0.04, 0.92, 7):
		z, w = inner + (z0 - inner) * t, inner + (z1 - inner) * t
		mesh += loft([[(x0 - 0.01, y0 - 0.03, z + e), (x1 - 0.01, y1 - 0.02, w + e), (x1 - 0.08, y1 - 0.02, w + e), (x0 - 0.3, y0 - 0.03, z + e)] for e in (0.01, -0.01)]).outward()
	# the bar across the bitts' feet and the bracket forward of them
	a, b, high, z = q["bar"]
	mesh += tube((a, high, z), (b, high, z), 0.06, segments=12, paint="steel")
	for x in (a, b):
		mesh += between((x - 0.03, deck(x) - 0.03, z - 0.09), (x + 0.03, high + 0.09, z + 0.09))
	x, w, high = q["bracket"]
	mesh += loft([[(x, deck(x) - 0.03, z + e), (x + w, deck(x + w) - 0.03, z + e), (x + 0.12, high, z + e), (x, high, z + e)] for e in (-0.015, 0.015)]).outward()
	return mesh


def shell(centre, axis, profile, segments=32, paint="grey"):
	# A closed profile [(along, radius)] turned about an axis: a ring
	c, n = np.asarray(centre, float), unit(axis)
	from shape import basis
	u, v, _ = basis(n)
	m = len(profile)
	points = [c + n * a + (u * math.cos(t) + v * math.sin(t)) * r for t in (2 * math.pi * k / segments for k in range(segments)) for a, r in profile]
	faces = [(k * m + i, k * m + (i + 1) % m, ((k + 1) % segments) * m + (i + 1) % m, ((k + 1) % segments) * m + i) for k in range(segments) for i in range(m)]
	return Mesh().add(points, faces, paint, True).outward()


def fixed():
	return breakwater() + blocks() + box_fittings() + ceptor() + gear()
