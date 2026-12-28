# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Type 055's weapons on their mounts, each as a part that trains and a part
# that elevates, drawn at rest in the ship's axes. mounts() gives every one with
# its pivot, trunnion and muzzles for the points file.
import math

import numpy as np

import fittings as F
import ship as S
from shape import Face, Mesh, UP, basis, between, box, ellipse, inset, lathe, loft, prism, rectangle, rounded, sweep, tube, turn, unit

L = S.L
PORT = S.PORT


def three(a, b, c):
	# The face through three points given counterclockwise as seen from outside
	return Face(np.asarray(a, float), np.cross(np.subtract(b, a), np.subtract(c, a)))


def panel(corners, holes=(), paint="grey"):
	# A flat face through corners given counterclockwise from outside, with holes given as corners too
	face = three(*corners[:3])
	return face.sheet([face.flat(p) for p in corners], [[face.flat(p) for p in h] for h in holes], paint)


# --- the 130 mm gun ---------------------------------------------------------

def gun():
	g, train, laid = L["gun"], Mesh(), Mesh()
	x0 = g["axis"][0]
	half, at, lean, taper = g["width"]
	side = [np.array(p, float) for p in g["side"]]
	back, crown, brow, nose, chin, heel, tail = side
	# its half-breadth: more toward the foot, less toward the front
	wide = lambda y, x=back[0]: half + lean * (at - y) - taper * (x - back[0])
	three_d = lambda p, s: np.array([p[0], p[1], s * wide(p[1], p[0])])
	slot, low, cut = g["slot"]
	ring = [three_d(p, 1) for p in side], [three_d(p, -1) for p in side]
	n = len(side)
	on = lambda p, q, y: np.array([p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]), y])
	foot = on(brow, nose, low)
	# the middle plates' lower corners, fore and aft, drawn in from the sides' own
	(xa, za), (xf, zf) = g["corners"]
	rear, front = [np.array([xa, heel[1], s * za]) for s in (1, -1)], [np.array([xf, heel[1] + 0.02, s * zf]) for s in (1, -1)]
	centre = np.array([59.6, 11.6, 0])
	plate = lambda *q: S.facing(Mesh().add(list(q), [tuple(range(len(q)))], "grey"), lambda m: m - centre)
	level = lambda p, z: np.array([p[0], p[1], z])
	roof = np.array([cut, back[1] + (crown[1] - back[1]) * (cut - back[0]) / (crown[0] - back[0])])
	for k, s in ((0, 1), (1, -1)):
		train += plate(*ring[k])
		# the roof beside the slot, the front's two plates down either side of it
		train += plate(three_d(roof, s), ring[k][1], level(crown, s * slot), level(roof, s * slot))
		for p, q in ((crown, brow), (brow, nose)):
			train += plate(level(p, s * slot), level(q, s * slot), three_d(q, s), three_d(p, s))
		train += plate(ring[k][6], rear[k], ring[k][5]) + plate(ring[k][3], front[k], ring[k][4])
	train += plate(ring[0][0], three_d(roof, 1), level(roof, slot), level(roof, -slot), three_d(roof, -1), ring[1][0]) + plate(ring[0][0], ring[1][0], ring[1][6], ring[0][6]) + plate(ring[0][6], ring[1][6], rear[1], rear[0])
	train += plate(level(foot, slot), level(foot, -slot), level(nose, -slot), level(nose, slot)) + plate(ring[0][3], level(nose, slot), level(nose, -slot), ring[1][3], front[1], front[0])
	train += plate(rear[0], ring[0][5], ring[0][4], front[0], front[1], ring[1][4], ring[1][5], rear[1])
	# the well behind the slot, deeper than the roof's cut
	deep, under = 58.75, roof[1] - 0.06
	walls = [roof, crown, brow, foot, np.array([deep, low]), np.array([deep, under]), np.array([cut, under])]
	middle = np.array([60.4, 12.0, 0])
	# its sides are painted down to the brow, dark below, where the slot shows the inside
	inner = np.array([deep, brow[1]])
	for s in (1, -1):
		for ring_, paint in (([roof, crown, brow, inner, np.array([deep, under]), np.array([cut, under])], "grey"), ([brow, foot, np.array([deep, low]), inner], "dark")):
			train += S.facing(Mesh().add([level(p, s * slot) for p in ring_], [tuple(range(len(ring_)))], paint), lambda m: (0, 0, -m[2]))
	for i in (3, 4, 5, 6):
		p, q = walls[i], walls[(i + 1) % len(walls)]
		train += S.facing(Mesh().add([level(p, slot), level(q, slot), level(q, -slot), level(p, -slot)], [(0, 1, 2, 3)], "dark"), lambda m: middle - m)
	# a plate down from the roof's cut to the shield
	train += between((cut, 12.42, -slot - 0.01), (cut + 0.02, roof[1] - 0.01, slot + 0.01))
	# doors: three a side, flush, a half-round pull and a lock on each
	for s in (1, -1):
		face = three(*([ring[0][i] for i in (0, 3, 5)] if s > 0 else [ring[1][i] for i in (0, 5, 3)]))
		if face.normal[2] * s < 0:
			face = Face(face.origin, -face.normal)
		flat = lambda x, y: face.flat(F.put(face, x=x, y=y))
		for x_a, x_b in g["doors"]:
			(u0, v0), (u1, v1) = flat(x_a, g["door"][0]), flat(x_b, g["door"][1])
			seam = rectangle(u0, v0, u1, v1, 0.14, 4)
			train += face.ring(seam, inset(seam, 0.009), 0.004, 0.0, "pot")
			u, v = (u0 + u1) / 2, v0 + (v1 - v0) * 0.52
			train += face.slab([(u + 0.05 * math.cos(t), v + 0.05 * math.sin(t)) for t in np.linspace(0, math.pi, 9)], 0.012, 0.0, "black")
		for x in g["locks"]:
			u, v = flat(x, g["door"][0] + (g["door"][1] - g["door"][0]) * 0.5)
			train += face.slab(rectangle(u - 0.022, v - 0.055, u + 0.022, v + 0.055), 0.014, 0.0, "black")
	# the panel in its after plate, a pull like the doors', and the two catches at its foot
	(z1, y0, y1), pull, (zc, yc) = g["panel"]
	aft = three(ring[1][6], rear[0], ring[0][6])
	aft = aft if aft.normal[0] < 0 else Face(aft.origin, -aft.normal)
	flat = lambda y, z: np.array(aft.flat((tail[0] + (xa - tail[0]) * (tail[1] - y) / (tail[1] - heel[1]), y, z)))
	(u0, v0), (u1, v1) = flat(y0, -z1), flat(y1, z1)
	seam = rectangle(min(u0, u1), v0, max(u0, u1), v1, 0.13, 4)
	train += aft.ring(seam, inset(seam, 0.009), 0.004, 0.0, "pot")
	u, v = flat(pull, 0)
	train += aft.slab([(u + 0.05 * math.cos(t), v + 0.05 * math.sin(t)) for t in np.linspace(0, math.pi, 9)], 0.012, 0.0, "black")
	for s in (1, -1):
		u, v = flat(yc, s * zc)
		train += aft.slab(rectangle(u - 0.055, v - 0.06, u + 0.055, v + 0.01, 0.01, 2), 0.07) + aft.slab(rounded([(u - 0.03, v), (u + 0.03, v), (u + 0.022, v + 0.15), (u - 0.022, v + 0.15)], 0.012, 2), 0.045)
	# the ribbed flange it stands on, its lashing loops, the neck and the flared foot
	y1, y0, in_ = g["skirt"]
	w = wide(9.7) - in_
	outline = [(xa + 0.06, za - 0.06), (heel[0] + 0.05, w), (chin[0] - 0.05, w), (xf - 0.06, zf - 0.06)]
	outline += [(x, -z) for x, z in outline[::-1]]
	web = [tuple(q) for q in inset(outline, 0.08)]
	train += outward(prism(web, y0, y1)) + outward(prism(outline, y0 - 0.03, y0))
	for i in range(8):
		(xp, zp), (xq, zq) = outline[i], outline[(i + 1) % 8]
		long_ = math.hypot(xq - xp, zq - zp)
		way = np.array([xq - xp, 0, zq - zp]) / long_
		into = np.array([-way[2], 0, way[0]])
		if into @ np.array([x0 - (xp + xq) / 2, 0, -(zp + zq) / 2]) < 0:
			into = -into
		count = max(1, round(long_ / 0.4))
		for k in range(count):
			t = long_ * (k + 0.5) / count
			train += box(np.array([xp, (y0 + y1) / 2, zp]) + way * t + into * 0.045, (0.024, y1 - y0, 0.08), [way, np.array(UP, float), np.cross(way, UP)])
	for x in g["loops"]:
		for s in (1, -1):
			z = s * (w - 0.03)
			train += sweep([(x - 0.16, y0 + 0.03, z), (x - 0.16, y0 - 0.2, z), (x + 0.16, y0 - 0.2, z), (x + 0.16, y0 + 0.03, z)], 0.014, 6, "white")
	# the ribbed drum it turns on
	r = g["neck"][0]
	train += lathe((x0, 0, 0), UP, [(g["neck"][1] - 0.32, r), (y0 - 0.02, r)], 48)
	for k in range(30):
		t = 2 * math.pi * k / 30
		out = np.array([math.cos(t), 0, math.sin(t)])
		train += box(np.array([x0, (g["neck"][1] + y0) / 2 - 0.03, 0]) + out * (r + 0.02), (0.05, y0 - g["neck"][1] + 0.02, 0.02), [out, np.array(UP, float), np.cross(out, UP)])
	# the barrel, its sleeve and the gear over and under it
	tx, ty = g["trunnion"]
	at = lambda x, y=0.0, z=0.0: (x, ty + y, z)
	sleeve = [(x - tx, r) for x, r in g["sleeve"]]
	laid += lathe(at(tx), (1, 0, 0), sleeve[:2] + [(sleeve[1][0], 0.2)], 28)
	# the flat seams down its length, above and below, where its two halves meet the bands
	for t in (52, 128, 232, 308):
		c, s = math.cos(math.radians(t)), math.sin(math.radians(t))
		(s0, r0_), (s1, r1_) = sleeve[:2]
		laid += outward(loft([[at(tx + x, (r + h) * s + w * c, (r + h) * c - w * s) for w, h in ((-0.012, -0.02), (0.012, -0.02), (0.012, 0.016), (-0.012, 0.016))] for x, r in ((s0 + 0.9, r0_ + (r1_ - r0_) * 0.9 / (s1 - s0)), (s1 - 0.02, r1_))]))
	laid += lathe(at(tx), (1, 0, 0), [(sleeve[2][0], 0.17)] + sleeve[2:4] + [(sleeve[3][0], 0.205), (sleeve[3][0] - 0.12, 0.195), (sleeve[3][0] - 0.12, 0.1)], 28, ["grey"] * 3 + ["black"] * 2)
	end, r0, r1 = g["barrel"]
	root = g["sleeve"][-1][0]
	laid += lathe(at(root - 0.4), (1, 0, 0), [(0, r0), (0.9, r0), (end - root + 0.32, r1), (end - root + 0.33, r1 + 0.012), (end - root + 0.4, r1 + 0.012), (end - root + 0.4, 0.05), (end - root - 0.2, 0.045)], 24, ["grey"] * 3 + ["dark"] * 3)
	# the collar round the barrel's root, bolted, inside the sleeve's mouth
	laid += lathe(at(root - 0.32), (1, 0, 0), [(0, 0.145), (0.24, 0.145), (0.27, 0.13), (0.3, 0.13), (0.42, r0)], 24)
	for u, v in around((0, 0), 0.148, 6, 0.5):
		laid += lathe(at(root - 0.16, u, v), (1, 0, 0), [(0, 0.016), (0.03, 0.016), (0.03, 0)], 6, smooth=False)
	# the cradle that fills the slot, with a bevelled face
	laid += loft([[at(60.7, y, z) for y, z in ((0.62, 0.37), (0.62, -0.37), (-0.62, -0.37), (-0.62, 0.37))], [at(61.55, y, z) for y, z in ((0.55, 0.37), (0.55, -0.37), (-0.6, -0.37), (-0.6, 0.37))], [at(61.95, y, z) for y, z in ((0.32, 0.3), (0.32, -0.3), (-0.5, -0.26), (-0.5, 0.26))]])
	laid += lathe(at(61.9), (1, 0, 0), [(0, 0.33), (0.18, 0.33), (0.22, 0.27)], 28)
	for z, y, r, x, r2, x2 in g["tubes"]:
		laid += lathe(at(61.6, y, z), (1, 0, 0), [(0, r), (x - 61.6, r), (x - 61.58, r2), (x2 - 61.6, r2), (x2 - 61.58, r2 * 0.6)], 18)
		laid += lathe(at(61.98, y, z), (1, 0, 0), [(0, r + 0.035), (0.09, r + 0.035)], 18)
	for z in (0.21, -0.21):
		laid += tube(at(61.7, -0.3, z), at(62.35, -0.3, z), 0.055, segments=12)
	laid += sweep([at(62.0, -0.55, -0.14), at(62.62, -0.55, -0.14), at(62.72, -0.45, -0.05), at(62.72, -0.42, 0)], 0.018, 6)
	# the drum of a shield that closes the slot over the cradle, and the sight on it
	r = g["shield"]
	arc = [math.radians(t) for t in range(26, 153, 7)]
	hoop = lambda r, t, z: at(tx + r * math.cos(t), r * math.sin(t), z)
	w = slot - 0.03
	for t0, t1 in zip(arc, arc[1:]):
		laid += Mesh().add([hoop(r, t0, w), hoop(r, t0, -w), hoop(r, t1, -w), hoop(r, t1, w)], [(0, 1, 2, 3)], "grey", True)
		laid += Mesh().add([hoop(r - 0.02, t0, w), hoop(r - 0.02, t0, -w), hoop(r - 0.02, t1, -w), hoop(r - 0.02, t1, w)], [(3, 2, 1, 0)], "dark", True)
	laid += S.facing(Mesh().add([hoop(r, arc[0], w), hoop(r, arc[0], -w), hoop(r - 0.3, arc[0], -w), hoop(r - 0.3, arc[0], w)], [(0, 1, 2, 3)], "grey"), lambda m: (0, -1, 0))
	for s in (1, -1):
		laid += S.facing(Mesh().add([hoop(r, t, s * w) for t in arc] + [hoop(r - 0.3, t, s * w) for t in arc[::-1]], [tuple(range(2 * len(arc)))], "grey"), lambda m, s=s: (0, 0, s))
	sx, sy, sr = g["sight"]
	laid += box(at(sx - 0.24, sy - 0.17, 0), (0.36, 0.42, 0.26)) + lathe(at(sx - 0.42, sy, 0), (1, 0.05, 0), [(0, sr - 0.03), (0.08, sr), (0.4, sr), (0.42, sr - 0.02), (0.4, sr - 0.03)], 26) + lathe(at(sx - 0.02, sy + 0.02, 0), (1, 0.05, 0), [(0, sr - 0.025), (0.012, sr - 0.025), (0.022, sr - 0.035), (0.022, 0)], 26, "glass")
	# its two cheeks, and the cable that loops down from it
	for z in (0.215, -0.215):
		laid += outward(prism([(sx - 0.46, z - 0.012), (sx - 0.12, z - 0.012), (sx - 0.12, z + 0.012), (sx - 0.46, z + 0.012)], ty + sy - 0.4, ty + sy + 0.06))
	laid += sweep([at(sx - 0.1, sy - 0.17, 0.2), at(sx - 0.02, sy - 0.24, 0.27), at(sx + 0.02, sy - 0.4, 0.28), at(sx - 0.02, sy - 0.52, 0.24)], 0.009, 6, "black")
	fixed = lathe((x0, 0, 0), UP, [(g["cone"][1] - 0.03, g["cone"][0]), (g["cone"][1] + 0.02, g["cone"][0]), (g["neck"][1] - 0.02, g["neck"][0] + 0.12), (g["neck"][1], g["neck"][0] + 0.02)], 48, "coaming")
	for k in range(24):
		t = 2 * math.pi * k / 24
		fixed += lathe((x0 + 1.88 * math.cos(t), g["cone"][1], 1.88 * math.sin(t)), UP, [(0.02, 0.03), (0.06, 0.03)], 6, "coaming")
	return {"name": "gun", "weapon": "gun_130", "train": train, "elevation": laid, "fixed": fixed, "pivot": (x0, y0, 0), "trunnion": (tx, ty, 0), "axis": (0, 0, 1), "heading": 0,
		"muzzles": [at(end)], "travel": g["travel"]}


# --- the 30 mm gun ----------------------------------------------------------

def outward(mesh):
	# A closed piece with its faces turned out, whichever way its corners were given
	return mesh if mesh.volume() > 0 else Mesh().add(mesh.points, [f[::-1] for f in mesh.faces], list(mesh.paints), list(mesh.smooth))


def bolts(face, places, radius=0.012, proud=0.012):
	mesh = Mesh()
	for u, v in places:
		mesh += lathe(face.at(u, v), face.normal, [(-0.004, radius), (proud, radius), (proud + 0.003, radius * 0.6), (proud + 0.003, 0)], 6, smooth=False)
	return mesh


def around(centre, radius, count, phase=0.0):
	return [(centre[0] + radius * math.cos(2 * math.pi * (k + phase) / count), centre[1] + radius * math.sin(2 * math.pi * (k + phase) / count)) for k in range(count)]


def side(g):
	# One of the gun's two boxes, the starboard one, with all that is bolted to it
	b, half = g["body"], Mesh()
	(zi, zo), (af, at), (y1, xs, y2), roof, (fx, fy, ff) = b["z"], b["aft"], b["after"], b["roof"], b["fore"]
	ci, co = b["cut"]
	lean = lambda y: ff + (fx - ff) * (y - b["foot"]) / (fy - b["foot"])
	pitch = (roof[1][1] - fy) / (fx - roof[1][0])

	def profile(cut, back=0.0):
		# the outline seen from the side, its fore edge cut back for the bevel up the corner
		x = fx - cut
		return [(af + back, b["foot"]), (ff - cut, b["foot"]), (x, fy + cut * pitch), tuple(roof[1]), tuple(roof[0]), (xs, y2), (xs - 0.002, y2 - 0.001), (at + back, y1)]
	rows = [(zi, 0.085, 0.0), (zi + ci, 0.0, 0.0), (zo - co, 0.0, 0.0), (zo, 0.085, 0.05)]
	half += outward(loft([[(x, y, z) for x, y in profile(c, k)] for z, c, k in rows]))
	# the ridge along the inner edge of its roof, ramped down outboard
	top, end, z1, z2 = b["ridge"]
	line = lambda up: [(fx - 0.09, fy + 0.02), (roof[1][0], roof[1][1] - 0.02 + up), (end, roof[1][1] - 0.02 + up), (roof[0][0] + 0.05, roof[0][1] - 0.02), (roof[1][0], fy - 0.05)]
	half += outward(loft([[(x, y, z) for x, y in line(u)] for z, u in ((zi + 0.004, top - roof[1][1] + 0.02), (z1, top - roof[1][1] + 0.02), (z2, 0.0))]))
	# the cover over its after part, a hand's breadth clear of the foot
	out = Face((0, 0, zo), (0, 0, 1))
	half += out.slab(rounded([(at + 0.05, b["foot"] + 0.09), (xs - 0.008, b["foot"] + 0.09), (xs - 0.008, y2 - 0.03), (at + 0.06, y1 - 0.02)], [0.05, 0.02, 0.01, 0.01], 3), 0.014)
	for x0, x1, v0, v1 in g["panels"]:
		inner = 0.014 if x1 < xs else 0.0
		half += out.slab(rounded([(x0, v0), (x1, v0), (x1, v1), (x0, v1)], [0.05, 0.05, 0.012, 0.012], 4), inner + 0.008)
		half += bolts(Face((0, 0, zo + inner + 0.008), (0, 0, 1)), [(x, y) for x in (x0 + 0.02, x1 - 0.02) for y in (v0 + 0.09, v1 - 0.03)], 0.008, 0.006)
	# the dome over the trunnion, on its bolted flange, two covers on its face
	(tx, ty), d = g["trunnion"], g["dome"]
	r, face = d["radius"], d["face"]
	half += lathe((tx, ty, zo), (0, 0, 1), [(-0.02, d["flange"]), (0.01, d["flange"]), (0.014, d["flange"] - 0.01)], 72)
	half += lathe((tx, ty, 0), (0, 0, 1), [(zo + 0.012, r + 0.004)] + [tuple(p) for p in d["profile"]] + [(face, 0)], 72)
	half += bolts(Face((0, 0, zo + 0.014), (0, 0, 1)), around((tx, ty), *d["bolts"]))
	outer = Face((0, 0, face), (0, 0, 1))
	for c, sunk in zip(g["covers"], (0.1, 0.02)):
		half += outer.slab([np.array(p) for p in c], 0.018, sunk)
		q = inset([np.array(p) for p in c], 0.03) if S_area(c) > 0 else inset([np.array(p) for p in c[::-1]], 0.03)
		half += bolts(Face((0, 0, face + 0.018), (0, 0, 1)), q[::2], 0.011)
	# a small lifting eye on its crest
	ey, ez, er = d["eye"]
	half += F.torus((tx, ey, ez), (1, 0, 0), er, 0.005, "grey", segments=18, sides=6) + between((tx - 0.012, ty + r - 0.02, ez - 0.014), (tx + 0.012, ey - er + 0.003, ez + 0.014))
	# the door in its fore face, its two hinges outboard and its handle
	low, high = np.array([lean(b["foot"]), b["foot"], 0.0]), np.array([lean(fy), fy, 0.0])
	fore = Face(low, np.cross((0, 0, -1.0), high - low), high - low)
	flat = lambda y, z: np.array(fore.flat((lean(y), y, z)))
	zd, zh, v0, v1 = g["doors"]
	door = [flat(v0, zh), flat(v0, zd), flat(v1 - 0.13, zd), flat(v1, zd + 0.09), flat(v1, zh - 0.09), flat(v1 - 0.13, zh)]
	half += fore.slab(rounded(door, 0.03, 3), 0.014)
	for y in (12.01, 12.57):
		a, c = flat(y - 0.055, zh + 0.028), flat(y + 0.055, zh - 0.004)
		half += fore.slab(rectangle(*a, *c), 0.026) + fore.slab(rectangle(*(flat(y - 0.035, zh + 0.02)), *(flat(y + 0.035, zh + 0.006))), 0.029, 0.0, "shade")
	a = flat(12.28, zd + 0.085)
	half += fore.slab(ellipse(0.022, 0.022, 10, a), 0.035) + fore.slab(rounded([a + (-0.016, -0.075), a + (0.016, -0.075), a + (0.012, 0.03), a + (-0.012, 0.03)], 0.008, 2), 0.05, -0.034)
	# the ring at its inner side that the drum turns in, bolted round its rim
	z1, rr = g["rings"]
	half += lathe((tx, ty, 0), (0, 0, 1), [(z1, rr - 0.03), (z1, rr + 0.02), (zi + 0.01, rr + 0.02)], 72)
	for u, v in around((0, 0), rr + 0.018, 24, 0.5):
		half += lathe((tx + u, ty + v, z1 + 0.016), (u, v, 0), [(0, 0.008), (0.01, 0.008), (0.01, 0)], 6, smooth=False)
	# the flange its instrument stands on, carried aft of the box on a corbel
	f = g["flange"]
	(lo, hi), plan = f["y"], f["plan"]
	half += outward(prism(plan, lo, hi))
	foot, inner = f["corbel"]
	a = [plan[2], plan[3], plan[4], plan[5]]
	upper = [(x + 0.012 if x < at else x, z) for x, z in a]
	half += outward(loft([[(x, lo + 0.002, z) for x, z in [(at + 0.05, a[0][1] - 0.02)] + upper[1:3] + [(at + 0.05, a[3][1] + 0.02)]], [(x, foot, z) for x, z in [(at + 0.05, a[0][1] - 0.02)] + upper[1:3] + [(at + 0.05, a[3][1] + 0.02)]],
		[(x, inner, z) for x, z in [(at + 0.05, a[0][1] - 0.02), (at + 0.03, a[1][1]), (at + 0.03, a[2][1]), (at + 0.05, a[3][1] + 0.02)]]]))
	return half


def housing(g):
	# What stands between the two boxes: the ammunition's housing aft, the well, the frame under all
	b, h, mesh = g["body"], g["housing"], Mesh()
	(zi, zo), foot, (tx, ty) = b["z"], b["foot"], g["trunnion"]
	x, top, (low, base), w = h["aft"], h["top"], h["tiers"], zi - 0.03
	fore = 33.5
	mesh += outward(loft([[(a, c, z) for a, c in ((x, low), (fore, low), (fore, top + 0.13), (fore - 0.16, top + 0.13), (x + 0.02, top), (x, top - 0.02))] for z in (-w, w)]))
	mesh += outward(loft([[(a, c, z) for a, c in ((x + 0.12, foot), (fore, foot), (fore, low + 0.01), (x - 0.045, low + 0.01), (x - 0.06, low - 0.02), (x - 0.06, base + 0.06))] for z in (-w + 0.03, w - 0.03)]))
	back = Face((x, 0, 0), (-1, 0, 0))
	mesh += back.slab(rectangle(-w + 0.02, top - 0.125, w - 0.02, top - 0.105), 0.012)
	for u in (-0.3, 0.12):
		mesh += back.slab(rounded([(u - 0.02, low + 0.2), (u + 0.02, low + 0.2), (u + 0.02, low + 0.29), (u - 0.02, low + 0.29)], 0.006, 2), 0.003, 0.0, "dark") + back.slab(rectangle(u - 0.004, low + 0.215, u + 0.006, low + 0.275), 0.012)
		mesh += back.slab(rectangle(u - 0.03, top - 0.15, u + 0.03, top - 0.08), 0.022) + back.slab(rectangle(u - 0.018, top - 0.137, u + 0.018, top - 0.1), 0.026, 0.0, "shade")
	step = Face((x - 0.06, 0, 0), (-1, 0, 0))
	mesh += bolts(step, [(u, low - 0.06) for u in np.linspace(-w + 0.08, w - 0.08, 7)], 0.009, 0.006)
	# its sloping roof: two lids and a folded grip
	low_, high_ = np.array([x + 0.02, top, 0.0]), np.array([fore - 0.16, top + 0.13, 0.0])
	lid = Face(low_, np.cross((0, 0, 1.0), high_ - low_), high_ - low_)
	if lid.normal[1] < 0:
		lid = Face(low_, -lid.normal, high_ - low_)
	long_ = np.linalg.norm(high_ - low_)
	mesh += lid.slab(rounded([(-w + 0.03, 0.03), (w - 0.03, 0.03), (w - 0.03, long_ * 0.45), (-w + 0.03, long_ * 0.45)], 0.02, 2), 0.012) + lid.slab(rounded([(-w + 0.08, long_ * 0.5), (w - 0.08, long_ * 0.5), (w - 0.08, long_ - 0.03), (-w + 0.08, long_ - 0.03)], 0.02, 2), 0.01)
	mesh += sweep([lid.at(u, v, d) for u, v, d in ((-0.09, long_ * 0.72, 0.005), (-0.09, long_ * 0.72, 0.045), (0.07, long_ * 0.72, 0.045), (0.07, long_ * 0.72, 0.005))], 0.009, 8)
	# the frame under the boxes: a plate as broad as they are, its underside drawn in to the ring on pierced gussets
	x1, wide, cone = b["fore"][2], zo + 0.01, g["cone"][1]
	six = [(x1 + 0.01, wide - 0.1), (x1 - 0.12, wide), (b["aft"][0] + 0.1, wide), (b["aft"][0] - 0.01, wide - 0.1)]
	six = six + [(p, -z) for p, z in six[::-1]]
	upper, lower = foot - 0.04, cone[0] + 0.03
	small = [tuple(q) for q in inset(six, 0.13)]
	mesh += outward(prism(six, upper, foot + 0.004)) + outward(prism([tuple(q) for q in inset(six, 0.15)], lower, upper + 0.002, [tuple(q) for q in inset(six, 0.05)], "dark"))
	for i in range(8):
		(p0, r0), (p1, r1), (q0, s0), (q1, s1) = six[i], six[(i + 1) % 8], small[i], small[(i + 1) % 8]
		quad = [np.array(v) for v in ((p0, upper, r0), (p1, upper, r1), (q1, lower, s1), (q0, lower, s0))]
		face = three(*quad[:3])
		if face.normal[1] > 0:
			quad = quad[::-1]
			face = three(*quad[:3])
		q = [np.array(face.flat(v)) for v in quad]
		if np.linalg.norm(q[1] - q[0]) < np.linalg.norm(q[2] - q[1]):
			q = q[1:] + q[:1]
		long_ = np.linalg.norm(q[1] - q[0])
		n = max(1, round(long_ / 0.3))
		for k in range(n):
			near, far = [(q[0] * (1 - t) + q[1] * t, q[3] * (1 - t) + q[2] * t) for t in (k / n, (k + 1) / n)]
			bay = [near[0], far[0], far[1], near[1]]
			holes = lattice(bay, 1, 0.022, 0.011) if long_ > 0.3 else []
			points, triangles = pierce(bay, holes)
			mesh += face.sheet(bay, holes) + Mesh().add([face.at(x, y, -0.001) for x, y in points], [t[::-1] for t in triangles], "shade")
	# its rim, turned in under the core
	core = [tuple(q) for q in inset(six, 0.17)]
	for i in range(8):
		j = (i + 1) % 8
		quad = [np.array((x, lower, z)) for x, z in (small[i], small[j], core[j], core[i])]
		mesh += panel(quad if three(*quad[:3]).normal[1] < 0 else quad[::-1])
	# the ring on top of the cone, its studs
	mesh += lathe((g["axis"][0], 0, 0), UP, [(cone[0] + 0.004, cone[1] - 0.1), (cone[0] + 0.035, cone[1] - 0.1), (cone[0] + 0.035, cone[1] - 0.3)], 16, "grey", smooth=False)
	mesh += bolts(Face((g["axis"][0], cone[0] + 0.035, 0), UP, (1, 0, 0)), around((0, 0), cone[1] - 0.15, 24, 0.5), 0.014, 0.022)
	# between the boxes' feet ahead: the sill, the black mouth of the empties' chute over its tray, a cabinet beside it, two plates with lifting eyes, the dark behind
	c, sill = g["chute"], x1 - 0.02
	z0, z1, y1 = c["mouth"]
	mesh += between((fore - 0.01, foot, -w + 0.01), (tx - 0.02, foot + 0.32, w - 0.01), "shade") + between((sill - 0.12, foot, -w - 0.02), (sill, foot + 0.075, w + 0.02))
	mesh += between((sill - 0.5, foot + 0.07, z0 - 0.025), (sill - 0.03, y1 + 0.026, z1 + 0.025)) + Face((sill - 0.03, 0, 0), (1, 0, 0)).slab(rectangle(-z0, foot + 0.09, -z1, y1), 0.003, 0.0, "black")
	for z in (z0 - 0.02, z1 + 0.02):
		mesh += between((sill - 0.04, foot + 0.07, z - 0.012), (sill - 0.005, y1 + 0.001, z + 0.012))
	mesh += between((sill - 0.04, y1, z0 - 0.03), (sill - 0.005, y1 + 0.03, z1 + 0.03))
	reach, drop, t0, t1 = c["tray"]
	run = [(sill - 0.02, foot + 0.1), (reach, drop)]
	mesh += outward(loft([[(run[0][0], run[0][1], z), (run[1][0], run[1][1], z), (run[1][0], run[1][1] - 0.02, z), (run[0][0], run[0][1] - 0.03, z)] for z in (t0, t1)]))
	for z in (t0, t1):
		mesh += outward(loft([[(run[0][0], run[0][1] - 0.02, v), (run[1][0], run[1][1] - 0.02, v), (run[1][0] - 0.03, run[1][1] + 0.025, v), (run[0][0], run[0][1] + 0.09, v)] for v in (z - 0.008, z + 0.008)]))
	z0, z1, y1 = c["cabinet"]
	mesh += between((sill - 0.3, foot + 0.07, z0), (sill - 0.05, y1 - 0.1, z1)) + between((sill - 0.28, y1 - 0.11, z0 + 0.08), (sill - 0.08, y1, z1 - 0.01)) + Face((sill - 0.05, 0, 0), (1, 0, 0)).slab(rectangle(-z0 - 0.02, foot + 0.1, -z1 + 0.02, y1 - 0.13), 0.008)
	# (the starboard plate has a quarter round cut from its inner corner)
	corner = [(z, y) for z, y in ((w - 0.01, foot + 0.065), (w - 0.01, foot + 0.43), (0.42, foot + 0.43))] + [(0.285 + 0.135 * math.cos(t), foot + 0.37 - 0.135 * math.sin(t)) for t in np.linspace(0, math.pi / 2, 7)] + [(0.285, foot + 0.065)]
	mesh += outward(loft([[(x, y, z) for z, y in corner] for x in (sill - 0.2, sill - 0.17)])) + between((sill - 0.2, foot + 0.065, -0.5), (sill - 0.17, foot + 0.37, -0.32))
	for s in (1, -1):
		mesh += F.torus((sill - 0.05, foot + 0.12, s * 0.5), (1, 0, 0), 0.032, 0.01, "grey", segments=14, sides=6) + between((sill - 0.075, foot + 0.065, s * 0.5 - 0.02), (sill - 0.025, foot + 0.09, s * 0.5 + 0.02))
	return mesh


def dish_mount(g):
	# The tracking dish, its yoke on the port flange, and the part of it that nods
	qx, qy, qz, qr = g["dish"]
	y, base = g["yoke"], g["flange"]["y"][1]
	(low, high), (tip, br), (bx, b0, b1), px = y["arms"], y["boss"], y["box"], y["x"]
	yoke = lathe((px, 0, qz), UP, [(base - 0.004, g["flange"]["ring"]), (base + 0.02, g["flange"]["ring"]), (base + 0.02, 0.34), (base + 0.1, 0.33), (base + 0.1, 0)], 40)
	yoke += bolts(Face((px, base + 0.02, qz), UP, (1, 0, 0)), around((0, 0), 0.355, 16), 0.012)
	yoke += outward(loft([[(px + a, h, qz + c) for a, c in ((0.2, w), (0.2, -w), (-0.2, -w), (-0.2, w))] for h, w in ((base + 0.09, low - 0.05), (base + 0.3, low))]))
	yoke += Face((px - 0.2, base + 0.2, qz), (-1, 0, 0)).slab(rectangle(-0.22, -0.08, 0.22, 0.07, 0.015, 2), 0.02) + bolts(Face((px - 0.22, base + 0.2, qz), (-1, 0, 0)), [(u, v) for u in np.linspace(-0.2, 0.2, 6) for v in (-0.065, 0.055)], 0.008, 0.006)
	for s in (1, -1):
		# an arm: broad at its foot, drawn in to the round of the trunnion
		out = Face((px, qy, qz + s * high), (0, 0, s))
		arm = [(-0.2, base + 0.1 - qy), (0.2, base + 0.1 - qy), (0.17, -0.3), (0.13, -0.02)] + [(0.13 * math.cos(t), 0.02 + 0.13 * math.sin(t)) for t in np.linspace(0.2, math.pi - 0.2, 8)] + [(-0.13, -0.02), (-0.17, -0.3)]
		outline = [(u * s, v) for u, v in arm]
		yoke += out.slab(outline if S_area(outline) > 0 else outline[::-1], 0.0, high - low)
		yoke += out.slab(rounded([(-0.15, base + 0.2 - qy), (0.15, base + 0.2 - qy), (0.13, -0.3), (-0.13, -0.3)], 0.02, 2), 0.045) + bolts(Face((px, qy, qz + s * (high + 0.045)), (0, 0, s)), [(u, v) for u in (-0.11, 0.11) for v in (base + 0.25 - qy, -0.45, -0.34)], 0.009, 0.007)
		yoke += lathe((px, qy, qz), (0, 0, s), [(high - 0.01, br + 0.045), (high + 0.05, br + 0.045), (high + 0.06, br + 0.03), (high + 0.06, br), (tip, br), (tip, 0)], 28)
	dish = lathe((qx, qy, qz), (1, 0, 0), [(-0.25, 0.0), (-0.25, 0.2), (-0.15, qr * 0.72), (-0.03, qr), (0.006, qr), (0.01, qr - 0.012)], 64)
	dish += lathe((qx, qy, qz), (1, 0, 0), [(0.01, qr - 0.012), (g["cone_depth"] - 0.006, 0.016), (g["cone_depth"], 0.0)], 64)
	for u, v in around((0, 0), qr - 0.022, 28):
		dish += lathe((qx - 0.05, qy + v, qz + u), (1, 0, 0), [(0, 0.018), (0.04, 0.018)], 6)
	w = low - 0.03
	dish += between((bx, b0, qz - w), (px + 0.2, b1, qz + w)) + tube((px + 0.18, qy, qz), (qx - 0.2, qy, qz), 0.19, segments=24)
	dish += lathe((px, qy, qz), (0, 0, 1), [(-low - 0.01, br - 0.01), (low + 0.01, br - 0.01)], 20)
	back = Face((bx, (b0 + b1) / 2, qz), (-1, 0, 0))
	dish += back.slab(rectangle(-w + 0.02, -(b1 - b0) / 2 + 0.02, w - 0.02, (b1 - b0) / 2 - 0.02, 0.01, 2), 0.012) + bolts(Face((bx - 0.012, (b0 + b1) / 2, qz), (-1, 0, 0)), [(u, v) for u in (-w + 0.045, w - 0.045) for v in np.linspace(-0.15, 0.15, 5)], 0.009, 0.007)
	for z in (qz - w + 0.06, qz + w - 0.06):
		dish += F.torus((bx + 0.1, b1 + 0.035, z), (1, 0, 0), 0.03, 0.01, "grey", segments=12, sides=6)
	return yoke, dish, (px, qy, qz)


def barrels(g):
	# All that lifts: the eleven barrels, the pierced shroud, the bolted plate it stands on and the cradle behind
	laid, (tx, ty), h = Mesh(), g["trunnion"], g["bore"]
	bore = ty + h
	end, circle, count = g["barrels"]
	(near, far), (dr, ds) = g["clamps"], g["disc"]
	ring = circle - 0.026
	for k in range(count):
		t = 2 * math.pi * k / count + 0.2
		y, z = (ring - 0.02) * math.sin(t), (ring - 0.02) * math.cos(t)
		long_ = end - tx - 0.3
		aft = 0.34 - k % 3 * 0.004
		laid += lathe((tx + 0.3, bore + y, z), (1, 0, 0), [(0, 0.021), (far - aft, 0.021), (far - aft, 0.034), (far - aft + 0.06, 0.034), (far - aft + 0.06, 0.025), (long_, 0.025), (long_, 0.015), (long_ - 0.12, 0.014), (long_ - 0.12, 0)], 12, "black", smooth=False)
	for s, w, r in ((near, 0.07, circle), (far, 0.03, ring)):
		laid += lathe((tx + s, bore, 0), (1, 0, 0), [(-w / 2, ring - 0.02), (-w / 2, r), (w / 2, r), (w / 2, ring - 0.02)], 33, "black", smooth=False)
	laid += lathe((tx + 0.3, bore, 0), (1, 0, 0), [(0, 0.055), (far - 0.3, 0.055), (far - 0.3, 0)], 14, "black")
	# the black disc that closes the shroud's mouth, and its bolts
	(wa, ha, fa), (sf, wf, hf, ff) = g["shroud"]["aft"], g["shroud"]["fore"]
	laid += lathe((tx, bore, 0), (1, 0, 0), [(sf - 0.03, dr - 0.02), (sf - 0.03, dr), (ds, dr), (ds, ring + 0.01), (ds - 0.05, ring + 0.01), (ds - 0.05, 0)], 40, "black", smooth=False)
	laid += bolts(Face((tx + ds, bore, 0), (1, 0, 0)), around((0, 0), dr - 0.03, 6, 0.5), 0.011)
	# six flat sides, each a lattice of two crossed bays, with the plate's own thickness
	s0, wide, v0, v1 = g["plate"]
	six = lambda x, w, k, f: [np.array([tx + x, bore + y, z]) for y, z in ((k, f), (0.0, w), (-k, f), (-k, -f), (0.0, -w), (k, -f))]
	a, b = six(s0, wa, ha, fa), six(sf, wf, hf, ff)
	for i in range(6):
		j = (i + 1) % 6
		corners = [a[i], b[i], b[j], a[j]]
		face = three(*corners[:3])
		if face.normal @ (corners[0] - np.array([tx + s0, bore, 0])) < 0:
			corners = corners[::-1]
			face = three(*corners[:3])
		q = [np.array(face.flat(p)) for p in corners]
		if S_area(q) < 0:
			q = q[::-1]
		holes = lattice(q, 2, 0.028, 0.017)
		points, triangles = pierce(q, holes)
		laid += face.sheet(q, holes, "grey") + Mesh().add([face.at(x, y, -0.014) for x, y in points], [t[::-1] for t in triangles], "shade")
		for o in holes + [q[::-1]]:
			n = len(o)
			laid += Mesh().add([face.at(x, y, d) for d in (0, -0.014) for x, y in o], [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], "grey")
	# the plate, bolted round its edge, on the cradle's box
	laid += between((tx + s0 - 0.03, ty + v0, -wide), (tx + s0, ty + v1, wide)) + between((tx - 0.12, ty + v0 + 0.03, -wide + 0.03), (tx + s0 - 0.02, ty + v1 - 0.05, wide - 0.03))
	front = Face((tx + s0, ty, 0), (1, 0, 0))
	rim = [(u, v) for v in np.linspace(v0 + 0.03, v1 - 0.03, 7) for u in (-wide + 0.025, wide - 0.025)] + [(u, v) for u in np.linspace(-wide + 0.16, wide - 0.16, 5) for v in (v0 + 0.025, v1 - 0.025)]
	laid += bolts(front, rim, 0.012, 0.01)
	# the drum that turns between the boxes: two whole ends, and between them a window cut in its
	# front for the plate, over the two slots the rounds and the links pass
	r, side_, deep, sill = g["cradle"]
	end_ = g["rings"][0] - 0.004
	for z in (1, -1):
		laid += lathe((tx, ty, z * side_), (0, 0, z), [(0, 0), (0, r - 0.008), (0.008, r), (end_ - side_, r), (end_ - side_, 0)], 72)
	low = math.radians(-115)
	at = lambda q, t: (tx + q * math.cos(t), ty + q * math.sin(t))
	arc = lambda q, t0, t1: [at(q, t) for t in np.linspace(t0, t1, max(2, round((t1 - t0) / 0.09)))]
	inner = (tx + deep, ty + sill)
	for lo, hi, cut in ((-side_, -0.277, 0), (-0.277, -0.123, 0.06), (-0.123, 0.154, 0.022), (0.154, 0.307, 0.06), (0.307, side_, 0)):
		for q, t0, t1, paint in ((r - 0.004, math.acos(deep / r), low + 2 * math.pi, "grey"), (r - cut, low, math.asin(sill / (r - cut)), "dark" if cut == 0.06 else "grey")):
			ring_ = ([(tx + deep, ty + math.sqrt(r * r - deep * deep) - 0.004)] if t0 > 0 else []) + arc(q, t0, t1) + [inner]
			laid += outward(loft([[(x, y, z) for x, y in ring_] for z in (lo, hi)], paint))
	# a square socket in each of its ends
	turn_, half_, *places = g["sockets"]
	out = (math.cos(math.radians(turn_)), math.sin(math.radians(turn_)), 0)
	for z in places:
		face = Face((tx + r * out[0], ty + r * out[1], z), out)
		laid += face.slab(rectangle(-half_, -half_, half_, half_), 0.002, 0.004, "black") + face.slab(rectangle(-half_ * 0.3, -half_ * 0.25, half_ * 0.3, half_ * 0.25), 0.004, 0.0)
	return laid


def cannon():
	g = L["cannon"]
	x0, by0, (tx, ty) = g["axis"][0], g["body"]["foot"], g["trunnion"]
	bore = ty + g["bore"]
	half = side(g)
	train = half.both() + housing(g)
	# the sight on its tapering neck, a ball turning between the cheeks of a fixed shell
	sx, sy, sz, sr = g["sight"]
	foot, r0, r1 = g["neck"]
	head, sight = eye((sx, sy, sz), sr, *g["shell"])
	collar = sy + g["shell"][1]
	train += head + lathe((sx, 0, sz), UP, [(foot - 0.004, g["flange"]["ring"]), (foot + 0.018, g["flange"]["ring"]), (foot + 0.018, r0 + 0.004), (foot + 0.03, r0), (collar - 0.055, r1)], 40)
	train += bolts(Face((sx, foot + 0.018, sz), UP, (1, 0, 0)), around((0, 0), g["flange"]["ring"] - 0.02, 14), 0.012)
	yoke, dish, nod = dish_mount(g)
	train += yoke
	(y0, r0), (y1, r1) = g["cone"]
	fixed = lathe((x0, 0, 0), UP, [(y0 - 0.03, r0), (y0 + 0.02, r0), (y1, r1), (y1, 0.0)], 16, "coaming", smooth=False)
	return {"name": "cannon", "weapon": "gun_30", "train": train, "elevation": barrels(g), "fixed": fixed, "pivot": (x0, by0, 0), "trunnion": (tx, ty, 0), "axis": (0, 0, 1), "heading": 0,
		"muzzles": [(g["barrels"][0], bore, 0)], "travel": g["travel"], "more": {"cannon_dish_elevation": (dish, nod), "cannon_sight_elevation": (sight, (sx, sy, sz))}}


def eye(centre, r, across, neck):
	# The gun's sight, its shell and its ball: the shell upright-sided under a domed crown and
	# drawn in to a collar, split fore and aft by the slot the ball turns in. Its lenses face
	# ahead, a plug astern; under the slot astern a box with two windows. `across`: the shell's
	# half breadth; `neck`: its collar's height off the ball's middle
	c, slot, q = np.asarray(centre, float), across * 0.62, r * 1.01
	low, hold = -0.16, 0.224
	top = math.sqrt(q * q - slot * slot) + 0.004

	def broad(y):
		if y > 0:
			return across * math.sqrt(max(0.0, 1 - (1 - (slot / across) ** 2) * (y / top) ** 2))
		return across if y > low else across - (across - hold) * (1 - math.cos(math.pi / 2 * min(1.0, (low - y) / (low - neck))))

	def deep(y):
		# fore and aft: flush with the ball where the slot's edge meets it, down to the collar
		edge = max(0.05, math.sqrt(max(0.0, 1 - (slot / max(broad(y), slot)) ** 2)))
		flush = (math.sqrt(max(0.0, q * q - slot * slot - y * y)) + 0.003) / edge
		if y > low:
			return flush
		k = min(1.0, (low - y) / 0.12)
		return hold + (deep(low + 1e-9) - hold) * (1 - k * k * (3 - 2 * k))
	shell = Mesh()
	rows, n = [*np.linspace(neck, low, 9), -0.08, *np.linspace(0.0, top - 0.002, 13)], 16
	for s in (1, -1):
		points = []
		for y in rows:
			t = math.acos(min(1.0, slot / broad(y)))
			points += [c + (deep(y) * math.sin(a), y, s * broad(y) * math.cos(a)) for a in np.linspace(-t, t, n + 1)]
		quads = [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(len(rows) - 1) for i in range(n)]
		shell.add(points, quads if s > 0 else [f[::-1] for f in quads], "grey", True)
		# the cheek's flat inner side
		edge = [points[j * (n + 1) + n] for j in range(len(rows))] + [points[j * (n + 1)] for j in range(len(rows))][::-1]
		shell.add(edge, [tuple(range(len(edge)))[::-s]], "shade")
		shell.add(points[-(n + 1):], [tuple(range(n + 1))[::s]], "grey")
		shell += bolts(Face(c + (0, 0, s * across), (0, 0, s)), [(u, v) for u in (-0.09, 0.09) for v in (-0.1, 0.04)], 0.006, 0.004)
	# the cup under the slot, its lip a half round hanging between the cheeks
	m, k = 14, 6
	for way, sag in ((1, 0.27), (-1, 0.27)):
		points, inner = [], []
		for z in np.linspace(-slot, slot, m + 1):
			lip = -0.03 - sag * math.sqrt(max(0.0, 1 - (z / slot) ** 2))
			for y in np.linspace(neck, lip, k + 1):
				points.append(c + (way * deep(y) * math.sqrt(max(0.0, 1 - (z / broad(y)) ** 2)), y, z))
			inner.append(points[-1] - (way * 0.05, 0.015, 0))
		quads = [(i * (k + 1) + j, i * (k + 1) + j + 1, (i + 1) * (k + 1) + j + 1, (i + 1) * (k + 1) + j) for i in range(m) for j in range(k)]
		shell.add(points, quads if way > 0 else [f[::-1] for f in quads], "grey", True)
		rim = [points[i * (k + 1) + k] for i in range(m + 1)]
		quads = [(i, m + 1 + i, m + 2 + i, i + 1) for i in range(m)]
		shell.add(rim + inner, quads if way > 0 else [f[::-1] for f in quads], "shade")
	shell += lathe(c, UP, [(neck - 0.055, hold - 0.03), (neck - 0.055, hold + 0.002), (neck - 0.04, hold + 0.002), (neck - 0.035, hold - 0.008), (neck - 0.028, hold + 0.002), (neck, hold + 0.002), (neck + 0.004, hold - 0.02)], 40)
	shell += between(c + (-0.29, neck - 0.045, -0.11), c + (-0.14, neck + 0.07, 0.11))
	back = Face(c + (-0.29, neck + 0.0125, 0), (-1, 0, 0))
	for u in (-0.048, 0.048):
		shell += back.slab(rectangle(u - 0.036, -0.03, u + 0.036, 0.03, 0.008, 2), 0.003, 0.0, "glass")
	# the ball: a sphere cut flat a hair inside the cheeks
	flat = slot + 0.002
	q -= 0.004
	ball = lathe(c, (0, 0, 1), [(-flat, 0)] + [(z, math.sqrt(q * q - z * z)) for z in np.linspace(-flat, flat, 15)] + [(flat, 0)], 56)
	scale = r / 0.32

	def patch(y, z, reach, paint, proud, way=1):
		# a round piece of the ball's own skin
		mesh, sides, rings = Mesh(), 20, 3
		at = lambda y_, z_: c + np.array([way * math.sqrt(q * q - y_ * y_ - z_ * z_), y_, z_]) * (1 + proud / q)
		points = [at(y, z)] + [at(y + reach * j / rings * math.sin(t), z + reach * j / rings * math.cos(t)) for j in range(1, rings + 1) for t in (2 * math.pi * i / sides for i in range(sides))]
		faces = [(0, 1 + i, 1 + (i + 1) % sides) for i in range(sides)] + [(1 + j * sides + i, 1 + (j + 1) * sides + i, 1 + (j + 1) * sides + (i + 1) % sides, 1 + j * sides + (i + 1) % sides) for j in range(rings - 1) for i in range(sides)]
		return mesh.add(points, [f[::-1] for f in faces] if way > 0 else faces, paint, True)
	for y, z, reach, paint in ((0.01, 0.083, 0.065, "glass"), (0.075, -0.108, 0.062, "bronze"), (0.143, 0.034, 0.038, "glass"), (-0.027, -0.09, 0.024, "bronze")):
		ball += patch(y * scale, z * scale, reach * scale + 0.006, "dark", 0.0015) + patch(y * scale, z * scale, reach * scale, paint, 0.003)
	ball += patch(0.17 * scale, 0.0, 0.028, "pot", 0.0015, -1) + patch(0.17 * scale, 0.0, 0.023, "grey", 0.003, -1) + patch(0.17 * scale, 0.0, 0.007, "dark", 0.0045, -1)
	return shell, ball


def S_area(q):
	return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1])) / 2


def pierce(q, holes):
	from shape import pierced
	return pierced(q, holes)


def lattice(q, bays, rim, bar):
	# Triangular holes with rounded corners over a four-cornered panel: a cross in each bay of its
	# length, which its first side runs along; `rim`: the metal left round a bay, `bar`: a cross's
	# half breadth
	a, b, c, d = q
	at = lambda s, t: (a * (1 - s) + b * s) * (1 - t) + (d * (1 - s) + c * s) * t
	holes = []
	for k in range(bays):
		bay = inset([at(k / bays, 0), at((k + 1) / bays, 0), at((k + 1) / bays, 1), at(k / bays, 1)], rim)
		middle = sum(bay) / 4
		for i in range(4):
			hole = inset([bay[i], bay[(i + 1) % 4], middle], bar)
			holes.append(rounded(hole, 0.16 * min(np.linalg.norm(hole[j] - hole[j - 1]) for j in range(3)), 3))
	return holes


# --- the HQ-10 --------------------------------------------------------------

def launcher():
	g, train, laid = L["launcher"], Mesh(), Mesh()
	x0 = g["axis"][0]
	bx1, bx0, y0, y1, half = g["box"]
	a = g["arm"]
	(top, step, apex, knee, lip), (x_top, x_foot) = a["y"], a["after"]
	after = lambda y: x_top + (x_foot - x_top) * (top - y) / (top - lip)
	(z1, z2), zk, (zq, zo), inner = a["top"], a["knee"], a["lip"], a["inner"]
	broad = lambda y: z2 + (zk - z2) * (top - y) / (top - knee) if y > knee else zk + (zo - zk) * (knee - y) / (knee - lip)
	P = lambda x, y, z: np.array([x, y, z], float)
	# an arm: its after face, the facet folded off its lower outer corner, its outer side's two flats, the bevel forward
	T1, T2, A, Q, I = P(after(top), top, z1), P(after(top), top, z2), P(after(apex), apex, broad(apex)), P(after(lip), lip, zq), P(after(lip), lip, z1)
	K, O = P(a["corner"][0], knee, zk), P(a["corner"][1], lip, zo)
	M = [P(x, y, broad(y)) for x, y in zip(a["fore"], (top, knee, lip))]
	N = [P(x, y, broad(y) - 0.22) for x, y in zip(a["end"], (top, knee, lip))]
	E = [P(x, y, z1) for x, y in zip(a["end"], (top, knee, lip))]
	middle = P(-57.7, 13.2, 1.0)
	arm = Mesh()
	for f in ((T1, T2, A, Q, I), (A, Q, O), (A, O, K), (T2, A, K, M[1], M[0]), (K, O, M[2], M[1]), (M[0], M[1], N[1], N[0]), (M[1], M[2], N[2], N[1]), (N[0], N[1], E[1], E[0]), (N[1], N[2], E[2], E[1]), (T1, I, E[2], E[1], E[0]), (T1, T2, M[0], N[0], E[0]), (I, Q, O, M[2], N[2], E[2])):
		arm += S.facing(Mesh().add(list(f), [tuple(range(len(f)))], "grey"), lambda m: m - middle)
	# within, below the step, it is broader still
	rows = [(step, inner[0], a["deep"]), (inner[2], inner[1], a["deep"]), (lip, inner[3], a["deep"])]
	arm += outward(loft([[(after(y) + 0.003, y, z1 + 0.01), (after(y) + 0.003, y, z), (x, y, z), (x, y, z1 + 0.01)] for y, z, x in rows]))
	# its three doors, each with a square lock
	for ya, yb in a["doors"]:
		outer = three(T2, M[1], M[0]) if ya > knee else three(K, O, M[2])
		if outer.normal[2] < 0:
			outer = Face(outer.origin, -outer.normal)
		edge = lambda y: T2[0] + (K[0] - T2[0]) * (top - y) / (top - knee) if y > knee else K[0] + (O[0] - K[0]) * (knee - y) / (knee - lip)
		fore = lambda y: M[0][0] + (M[1][0] - M[0][0]) * (top - y) / (top - knee) if y > knee else M[1][0] + (M[2][0] - M[1][0]) * (knee - y) / (knee - lip)
		q = [np.array(outer.flat(P(x, y, broad(y)))) for x, y in ((edge(ya) + 0.09, ya), (fore(ya) - 0.05, ya), (fore(yb) - 0.05, yb), (edge(yb) + 0.09, yb))]
		if S_area(q) < 0:
			q = q[::-1]
		arm += outer.slab(rounded(q, 0.035, 3), 0.016)
		c = sum(q) / 4
		arm += outer.slab(rectangle(c[0] - 0.024, c[1] - 0.024, c[0] + 0.024, c[1] + 0.024), 0.018, 0.0, "dark")
	arm += tube((g["trunnion"][0], g["trunnion"][1], z1 - 0.12), (g["trunnion"][0], g["trunnion"][1], z1 + 0.05), 0.24, segments=24)
	# on the after face, two hooks on their plates; on top, two lifting lugs
	back = three(T1, Q, T2)
	if back.normal[0] > 0:
		back = Face(back.origin, -back.normal)
	for y, z in a["hooks"]:
		u, v = back.flat(P(after(y), y, z))
		arm += back.slab(rectangle(u - 0.055, v - 0.08, u + 0.055, v + 0.08, 0.01, 2), 0.012)
		s = 1 if back.right[2] < 0 else -1
		arm += back.slab(rectangle(min(u + s * 0.03, u + s * 0.075), v - 0.055, max(u + s * 0.03, u + s * 0.075), v + 0.07), 0.05) + back.slab(rectangle(min(u - s * 0.02, u + s * 0.1), v - 0.085, max(u - s * 0.02, u + s * 0.1), v - 0.06), 0.06)
	for z in (0.86, 1.07):
		arm += F.torus((after(top) + 0.08, top + 0.02, z), (1, 0, 0), 0.045, 0.015, "grey", segments=16)
	train += arm.both()
	# a black buffer on a block at each arm's inner edge, where the box comes down
	bx, by = g["buffer"]
	stop = between((bx - 0.05, by + 0.02, 0.67), (bx + 0.07, by + 0.12, 0.73)) + lathe((bx, by, 0.726), (0, 0, -1), [(0, 0.045), (0.09, 0.045), (0.1, 0.035)], 16, "black")
	train += stop.both()
	# the skirt: a sloping rim up from its lip to the flat between the arms, and under the lip a band drawn in to its foot
	aft = [tuple(q) for q in g["skirt"]["plan"]]
	plan = aft + [(x, -z) for x, z in aft[::-1]]
	low, rim, (d_foot, d_rim) = g["skirt"]["foot"], g["skirt"]["rim"], g["skirt"]["draw"]
	train += outward(prism(plan, lip, rim, [tuple(q) for q in inset(plan, d_rim)]))
	train += outward(prism([tuple(q) for q in inset(plan, d_foot)], low, lip + 0.002, [tuple(q) for q in inset(plan, 0.018)]))
	train += lathe((x0, 0, 0), UP, [(rim - 0.01, 0.64), (rim + 0.035, 0.64), (rim + 0.035, 0)], 40)
	# studs under the lip, along each plate of the band
	for (xa, za), (xb, zb) in zip(plan, plan[1:] + plan[:1]):
		long_ = math.hypot(xb - xa, zb - za)
		if max(xa, xb) > x0 + 0.3 or long_ < 0.3:
			continue
		way = np.array([-(zb - za), 0, xb - xa]) / long_
		if way @ np.array([(xa + xb) / 2 - x0, 0, (za + zb) / 2]) < 0:
			way = -way
		for t in np.linspace(0, 1, max(2, round(long_ / 0.24)) + 1)[1:-1]:
			p = P(xa + (xb - xa) * t, lip - 0.032, za + (zb - za) * t) - way * 0.035
			train += lathe(p, way, [(0, 0.024), (0.035, 0.024), (0.045, 0.012), (0.045, 0)], 8)
	train += lathe((x0, 0, 0), UP, [(11.6, 0.8), (low + 0.02, 0.8)], 32, "dark")
	fixed = lathe((x0, 0, 0), UP, [(y, r) for y, r in g["pedestal"]] + [(g["pedestal"][-1][0] - 0.01, 0.86)], 40, "coaming")
	# the box of tubes: bevelled shoulders, a notch under the middle, the covers in their rows
	sy, sz = g["shoulder"]
	nz, ny = g["notch"]
	base, cap = g["base"], g["cap"]
	outline = [(base, y0), (half, sy), (sz, y1), (-sz, y1), (-half, sy), (-base, y0), (-nz - 0.05, y0), (-nz, ny), (nz, ny), (nz + 0.05, y0)]
	laid += loft([[(x, y, z) for z, y in outline] for x in (bx1 - cap[0], bx0)])
	# its fore end's cover, a little narrower
	laid += loft([[(x, y, z) for z, y in ((base - cap[1], y0), (half - cap[1], sy), (sz - cap[1] / 2, y1 - cap[1] / 2), (-sz + cap[1] / 2, y1 - cap[1] / 2), (-half + cap[1], sy), (-base + cap[1], y0))] for x in (bx1, bx1 - cap[0] - 0.02)])
	aft = Face((bx0, 0, 0), (-1, 0, 0))
	laid += aft.ring([(z, y) for z, y in outline], [(z * 0.985, y1 - (y1 - y) * 0.985 if y < 14 else y - 0.012) for z, y in outline], 0.02, 0.0)
	tx, ty = g["trunnion"]
	px, py = g["pitch"]
	muzzles = []
	for r, count in enumerate(g["rows"]):
		y = g["top"] - py * r
		places = [(k - (count - 1) / 2) * px for k in range(count)] if count > 2 else [-2 * px, 2 * px]
		for z in places:
			# a flat lid in a thin raised ring, a stud in its middle
			laid += aft.ring(ellipse(g["tube"], g["tube"], 28, (z, y)), ellipse(g["tube"] - 0.009, g["tube"] - 0.009, 28, (z, y)), 0.012, 0.0) + aft.slab(ellipse(g["tube"] - 0.012, g["tube"] - 0.012, 28, (z, y)), 0.006, 0.0) + aft.slab(ellipse(0.008, 0.008, 8, (z, y)), 0.012, 0.0, "dark")
			muzzles.append((bx0 - 0.012, y, z))
	for s in (1, -1):
		side = three(P(bx0, y0, s * base), P(bx1, y0, s * base), P(bx0, sy, s * half))
		if side.normal[2] * s < 0:
			side = Face(side.origin, -side.normal)
		on = lambda x, y: side.flat(P(x, y, s * (base + (half - base) * (y - y0) / (sy - y0))))
		for y in (13.69, 14.62):
			# the lids' plate is held by two latches a side
			u, v = on(bx0 + 0.1, y)
			laid += side.slab(rectangle(u - 0.08, v - 0.022, u + 0.08, v + 0.022), 0.035) + side.slab(rectangle(u - 0.018, v - 0.045, u + 0.018, v + 0.045), 0.045)
		# a wedge standing out of the side, and the housing forward of it
		(xa, xb), (ya, yb), out = g["wedge"]
		wall = lambda y: s * (base + (half - base) * (y - y0) / (sy - y0) - 0.01)
		laid += outward(loft([[(x, yb, wall(yb)), (x, ya, wall(ya)), (x, ya, wall(ya) + s * (out + 0.01))] for x in (xa, xb)]))
		laid += side.slab([on(x, y) for x, y in ((g["housing"][0], y0 + 0.03), (g["housing"][1], y0 + 0.03), (g["housing"][1], sy - 0.03), (g["housing"][0], sy - 0.03))], 0.03)
	# the seeker's nose in the notch, its chin sloping down to the body that runs on
	# beneath the box: a lip across it, two small vents
	wide, top, chin = g["nose"]
	laid += loft([[(bx0 + d, y, z) for z, y in ((wide, a), (wide, top), (-wide, top), (-wide, a))] for d, a in chin])
	xa, xb, low, wide, vents = g["body"]
	laid += between((xa, low, -wide), (xb, y0 + 0.03, wide)) + between((xa - 0.025, low - 0.015, -wide - 0.01), (xa + 0.02, low + 0.06, wide + 0.01))
	for x in vents:
		laid += Face((x, low, 0.01), (0, -1, 0), (1, 0, 0)).slab(rectangle(-0.06, -0.045, 0.06, 0.045), 0.003, 0.0, "black")
	return {"name": "launcher", "weapon": "hq10", "train": train, "elevation": laid, "fixed": fixed, "pivot": (x0, 11.78, 0), "trunnion": (tx, ty, 0), "axis": (0, 0, -1), "heading": 180,
		"muzzles": muzzles, "travel": g["travel"]}


# --- the decoy launchers ----------------------------------------------------

def decoy(place, side):
	# One launcher, drawn to starboard and mirrored for port
	g, train, laid = L["decoys"], Mesh(), Mesh()
	k = 0 if place == "forward" else 1
	x0, z0 = g["x"][k], g["z"]
	tilt = math.radians(g["tilt"])
	out, up = np.array([0, math.sin(tilt), math.cos(tilt)]), np.array([0, math.cos(tilt), -math.sin(tilt)])
	foot = np.array([x0, g["foot"][1], g["foot"][0]])
	at = lambda u, v, x: foot + out * u + up * v + np.array([x, 0, 0])
	long_, high, wide = g["length"], g["high"][k], g["width"]
	kv, (kt, kc) = g["knuckle"][k], g["lean"]
	# the box: widest at its knuckle, its sides leaning in above and below
	hexagon = [(wide / 2 - kc, 0), (wide / 2, kv), (wide / 2 - kt, high), (-wide / 2 + kt, high), (-wide / 2, kv), (-wide / 2 + kc, 0)]
	laid += loft([[at(0, v, x) for x, v in hexagon], [at(long_, v, x) for x, v in hexagon]])
	face = Face(at(long_, 0, 0), out, up)
	place_ = lambda x, v: face.flat(at(long_, v, x))
	laid += face.ring([place_(x, v) for x, v in hexagon], [place_(x * 0.982, 0.02 + v * (high - 0.04) / high) for x, v in hexagon], 0.025, 0.0)
	muzzles = []
	px, py = g["pitch"]
	rows, columns, r = g["rows"][k], g["columns"], g["tube"]
	bottom = g["bottom"]
	for i in range(rows):
		v = bottom + py * i
		for j in range(columns):
			x = (j - (columns - 1) / 2) * px
			u_, v_ = place_(x, v)
			c = at(long_, v, x)
			# a black mouth: its lip, the bore, and a six-spoked seal a little way down it
			laid += face.slab(ellipse(r, r, 20, (u_, v_)), 0.004, 0.0, "black")
			laid += face.ring(ellipse(r + 0.004, r + 0.004, 20, (u_, v_)), ellipse(r - 0.01, r - 0.01, 20, (u_, v_)), 0.01, 0.0, "black")
			laid += lathe(c, out, [(0.002, r * 0.26), (0.016, r * 0.22)], 10, "dark")
			for s in range(6):
				t = 2 * math.pi * s / 6 + 0.3
				d = basis(out, up)
				way = d[0] * math.cos(t) + d[1] * math.sin(t)
				laid += tube(c + way * r * 0.2 + out * 0.008, c + way * r * 0.86 + out * 0.008, 0.007, segments=4, paint="dark", smooth=False)
			muzzles.append(c + out * 0.01)
		if i:
			w = v - py / 2
			laid += face.slab([place_(-wide / 2 + 0.06, w - 0.016), place_(wide / 2 - 0.06, w - 0.016), place_(wide / 2 - 0.06, w + 0.016), place_(-wide / 2 + 0.06, w + 0.016)], 0.03, 0.0)
		for j in range(columns - 1):
			# a thin upright between each pair of mouths
			x = (j + 1 - columns / 2) * px
			laid += face.slab([place_(x - 0.006, v - r), place_(x + 0.006, v - r), place_(x + 0.006, v + r), place_(x - 0.006, v + r)], 0.022, 0.0)
	# the tubes' ends behind
	for i in range(rows):
		for j in range(columns):
			c = at(0, bottom + py * i, (j - (columns - 1) / 2) * px)
			# a bare metal sleeve, a black plug a little way in with a hub in its middle, and a tab standing out of
			# its rim, half way up: one launcher turned about for the other side, so ahead to starboard and astern to port
			sleeve, tab, half = g["sleeve"]
			laid += lathe(c, -out, [(0, r * 0.98), (sleeve, r * 0.98), (sleeve, r * 0.86), (sleeve - 0.02, r * 0.84), (sleeve - 0.02, 0)], 16, ["steel", "steel", "black", "black"])
			laid += lathe(c, -out, [(sleeve - 0.025, r * 0.4), (sleeve - 0.008, r * 0.34), (sleeve - 0.008, 0)], 12, "dark")
			way = (up + np.array([1.0 if side == "starboard" else -1.0, 0, 0])) / math.sqrt(2)
			laid += loft([[c + out * u + way * x + np.cross(out, way) * v for v in (-half, half)] for u, x in ((-sleeve + 0.03, r * 0.94), (-sleeve + 0.03, r + 0.006), (-sleeve - tab, r + 0.006), (-sleeve - tab, r * 0.94))], "steel")
	# under it: a flange along each foot with its bolts, the hinge's two brackets,
	# and near the fore end a cross-beam with the rams' lugs
	tz, ty = g["trunnion"]
	low, reach, profile = g["table"]["low"], g["table"]["reach"], g["table"]["profile"]
	hub = np.array([(tz - g["foot"][0]) * out[2] + (ty - g["foot"][1]) * out[1], (tz - g["foot"][0]) * up[2] + (ty - g["foot"][1]) * up[1]])
	eye, stand, run = g["ram"]["eye"], g["ram"]["apart"], g["ram"]["run"]
	e = np.array([(eye[0] - g["foot"][0]) * out[2] + (eye[1] - g["foot"][1]) * out[1], (eye[0] - g["foot"][0]) * up[2] + (eye[1] - g["foot"][1]) * up[1]])
	for x in (-1, 1):
		edge = wide / 2 - kc
		laid += loft([[at(u, v, x * (edge - w)) for w, v in ((0, 0.004), (0.05, 0.004), (0.05, -0.035), (0, -0.035))] for u in (0.03, long_ - 0.02)])
		for u in np.linspace(0.25, long_ - 0.06, 6):
			laid += lathe(at(u, -0.016, x * (edge - 0.004)), (x, 0, 0), [(0, 0.014), (0.016, 0.014)], 6, "white")
		cheek = [(hub[0] + 0.05, 0.01), (0.84, 0.01), (hub[0] + 0.08, hub[1] + 0.01), (hub[0] + 0.045, hub[1] - 0.065), (hub[0] - 0.01, hub[1] - 0.08), (hub[0] - 0.065, hub[1] - 0.045), (hub[0] - 0.08, hub[1]), (hub[0] - 0.05, hub[1] + 0.05)]   # clear of the saddle's lip on either side as the box rises
		laid += loft([[at(u, v, x * w) for u, v in cheek] for w in (reach - 0.09, reach - 0.01)])
		laid += tube(at(*hub, x * (reach - 0.14)), at(*hub, x * (reach + 0.015)), 0.05, segments=16)
		# a lug's two plates about the ram's eye, under a white pad
		for w in (-0.055, 0.035):
			laid += loft([[at(e[0] + u, v, x * stand + w + d) for u, v in ((-0.1, 0.01), (0.04, 0.01), (0.04, e[1] - 0.02), (0.0, e[1] - 0.05), (-0.04, e[1] - 0.02))] for d in (0, 0.02)])
		laid += tube(at(*e, x * stand - 0.07), at(*e, x * stand + 0.07), 0.022, segments=10)
		laid += loft([[at(e[0] + u, v, x * stand + w) for u, w in ((-0.12, -0.08), (0.05, -0.08), (0.05, 0.08), (-0.12, 0.08))] for v in (-0.03, 0.005)], "white")
		# the ram: a barrel out of the saddle, its rod in a canvas bellows up to the
		# lug. It turns with the box, its tail long enough to stay in the saddle
		tip = at(*e, x * stand)
		way = np.array([0, -math.sin(math.radians(g["ram"]["slope"])), -math.cos(math.radians(g["ram"]["slope"]))])
		laid += tube(tip + way * run[1], tip + way * run[2], g["ram"]["barrel"], segments=18)
		d, n, points = run[1] - run[0], 8, []
		for q in range(n):
			points += [(run[0] + d * q / n, g["ram"]["bellows"] - 0.003), (run[0] + d * (q + 0.5) / n, g["ram"]["bellows"])]
		laid += lathe(tip, way, [(run[0] - 0.03, 0.05), (run[0], 0.05)] + points + [(run[1], g["ram"]["bellows"] - 0.003), (run[1] + 0.012, g["ram"]["barrel"])], 20, "canvas")
		laid += tube(tip, tip + way * run[0], 0.035, segments=12)
	laid += loft([[at(u, v, x) for u, v in ((e[0] - 0.36, 0.01), (e[0] - 0.1, 0.01), (e[0] - 0.1, -0.09), (e[0] - 0.3, -0.09))] for x in (-stand + 0.1, stand - 0.1)])
	laid += loft([[at(u, v, x) for x, v in ((-0.5, 0.01), (0.5, 0.01), (0.5, -0.05), (-0.5, -0.05))] for u in (0.9, e[0] - 0.4)], "dark")
	# the saddle: one outline [z, y] run across, its fore end rounded over; at each side
	# a hollow for the hinge, a cover's seam, a bolt; on top the slot each ram dips into
	at_side = lambda x: [(x0 + x, y, z) for z, y in profile]
	train += loft([at_side(-reach), at_side(reach)])
	for x in (-1, 1):
		wall = Face((x0 + x * reach, 0, tz), (x, 0, 0), UP)
		spot = lambda z, y: wall.flat((x0 + x * reach, y, z))
		seam = [spot(*p) for p in g["table"]["seam"]]
		for p, q in zip(seam, seam[1:]):
			p, q = np.array(p), np.array(q)
			n = np.array([-(q - p)[1], (q - p)[0]]) / np.linalg.norm(q - p) * 0.004
			train += wall.slab([tuple(v) for v in (p - n, q - n, q + n, p + n)], 0.003, 0.0, "dark")
		train += wall.slab(ellipse(0.022, 0.022, 14, spot(*g["table"]["bolt"])), 0.012, 0.0, "white")
		train += wall.ring(ellipse(0.034, 0.034, 20, spot(*g["table"]["plug"])), ellipse(0.028, 0.028, 20, spot(*g["table"]["plug"])), 0.003, 0.0)
		za, zb = g["ram"]["slot"]
		crown = lambda z: float(np.interp(z, [p[0] for p in g["table"]["top"]], [p[1] for p in g["table"]["top"]]))
		train += loft([[(x0 + x * stand + w, crown(z) + d, z) for w, d in ((-0.064, -0.02), (0.064, -0.02), (0.064, 0.004), (-0.064, 0.004))] for z in [za] + [p[0] for p in g["table"]["top"] if za < p[0] < zb] + [zb]], "dark")
		train += loft([[(x0 + x * w, y, z) for z, y in ((6.9, crown(6.9) - 0.02), (7.05, crown(7.05) - 0.02), (6.94, 12.57), (6.88, 12.57))] for w in (0.42, 0.46)])
		end = max(p[0] for p in profile)
		front = Face((x0, 0, end), (0, 0, 1), UP)
		train += front.slab(ellipse(0.018, 0.018, 12, front.flat((x0 + x * 0.205, 12.16, end))), 0.014, 0.012, "white")
	# hooks under the outer lip
	for x in (-0.55, -0.12, 0.5):
		train += sweep([(x0 + x, low + 0.02, end - 0.16), (x0 + x, low - 0.05, end - 0.14), (x0 + x + 0.02, low - 0.07, end - 0.08), (x0 + x + 0.05, low - 0.04, end - 0.05)], 0.016, 6, "white")
	fixed = Mesh()
	ring_y, ring_r = g["ring"]
	fixed += lathe((x0, 0, z0), UP, [(g["base"][-1][0] - 0.02, ring_r), (ring_y + 0.02, ring_r)], 40)
	fixed += lathe((x0, 0, z0), UP, [(g["base"][-1][0] - 0.02, ring_r + 0.02), (g["base"][-1][0] + 0.018, ring_r + 0.02)], 40, "dark")
	# the base: eight-sided, its four sides square to the ship longer than its corners
	half = g["side"]
	corners = [math.radians(90 * q + d) for q in range(4) for d in (-half, half)]
	plan = lambda r: [(x0 + r * math.cos(t), z0 + r * math.sin(t)) for t in corners]
	rings = g["base"]
	fixed += loft([[(x, y, z) for x, z in plan(r)] for y, r in ((rings[0][0] - 0.02, rings[0][1]), rings[1])], "coaming")
	fixed += loft([[(x, y, z) for x, z in plan(r)] for y, r in rings[2:]])
	ya, yb = rings[2][0], rings[3][0]
	for q in range(8):
		t = math.radians(45 * q)
		n, c = np.array([math.cos(t), 0, math.sin(t)]), math.cos(math.radians(half if q % 2 == 0 else 45 - half))
		middle = g["middle"]
		flat = Face(np.array([x0, middle, z0]) + n * (rings[2][1] + (rings[3][1] - rings[2][1]) * (middle - ya) / (yb - ya)) * c, n * (yb - ya) + UP * (rings[2][1] - rings[3][1]) * c)
		if q % 2:
			# a dark lens in a round pad on the corner's face to starboard and aft, on either side of the ship, and on the one across from it
			if q not in ((3, 7) if side == "starboard" else (5, 1)):
				continue
			fixed += flat.slab(ellipse(0.095, 0.095, 24, (0, 0)), 0.012, 0.0) + flat.slab(ellipse(0.055, 0.055, 18, (0, 0)), 0.024, 0.0, "dark")
		else:
			# a cover plate on each side's, three clips along its foot
			w = (rings[3][1]) * math.sin(math.radians(half)) - 0.045
			foot = -(middle - ya) * math.hypot(1, (rings[2][1] - rings[3][1]) * c / (yb - ya))
			fixed += flat.slab(rectangle(-w, foot + 0.03, w, 0.095, 0.02, 2), 0.014)
			for u in (-0.55, 0, 0.55):
				fixed += flat.slab(rectangle(u * w - 0.06, foot + 0.005, u * w + 0.06, foot + 0.035), 0.034)
			if q == 6:
				# a round-headed case standing on the inboard face
				u, high = g["case"]
				fixed += flat.slab([(-u, foot + 0.01), (u, foot + 0.01)] + [(u * math.cos(t), high - u + u * math.sin(t)) for t in np.linspace(0, math.pi, 13)], 0.09)
	pivot, trunnion = np.array([x0, low, z0]), np.array([x0, ty, tz])
	s = 1 if side == "starboard" else -1
	if s < 0:
		train, laid, fixed = (m.mirrored() for m in (train, laid, fixed))
		pivot, trunnion, muzzles = pivot * PORT, trunnion * PORT, [m * PORT for m in muzzles]
	low, high = g["travel"]["train"]
	travel = {**g["travel"], "train": [-high, -low] if side == "port" else [low, high]}
	return {"name": f"decoy_{place}_{side}", "weapon": "decoy", "train": train, "elevation": laid, "fixed": fixed, "pivot": tuple(pivot), "trunnion": tuple(trunnion), "axis": (-s, 0, 0), "heading": -90 * s,
		"muzzles": muzzles, "travel": travel, "tilt": g["tilt"]}


def bar(name):
	# A navigation radar: its gear box fixed on the ship, its bar turning on top,
	# at rest athwart
	r = L["radars"][name]
	(x, y, z), (long_, high, wide), (deep, broad, foot) = r["pivot"], r["bar"], r["box"]
	low = y - high / 2
	stem = low - 0.05
	fixed = Mesh()
	loops = []
	for y_, k in ((foot - 0.02, 1.0), (stem - 0.2, 1.0), (stem - 0.08, 0.86), (stem, 0.6)):
		loops.append([(x + a * deep / 2 * k, y_, z + b * broad / 2 * k) for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))])
	fixed += loft(loops) + lathe((x, 0, z), (0, 1, 0), [(stem - 0.02, 0.1), (low - 0.01, 0.1)], 18)
	# the bar: a rounded case, thicker in the middle, its face forward
	turning = Mesh()
	section = lambda k, e: [(x + a * wide / 2 * k, y + b * high / 2 * k, z + e) for a, b in ((1, 0.55), (0.75, 1), (-0.75, 1), (-1, 0.55), (-1, -0.55), (-0.75, -1), (0.75, -1), (1, -0.55))]
	h = long_ / 2
	turning += loft([section(k, e) for k, e in ((0.8, -h), (1.0, -h + 0.04), (1.0, h - 0.04), (0.8, h))], "panel")
	turning += lathe((x, 0, z), (0, 1, 0), [(low - 0.012, 0.13), (low + 0.03, 0.13)], 18)
	return {"node": f"radar_{name}_turn", "fixed": fixed, "turn": turning, "pivot": (x, y, z)}


def bars():
	return [bar("mast"), bar("hangar")]


def mounts():
	return [gun(), cannon(), launcher()] + [decoy(place, side) for place in ("forward", "aft") for side in ("port", "starboard")]


def nodes(all_=None):
	# {node: (mesh, parent, hinge)}
	out = {}
	for m in all_ or mounts():
		name = m["name"]
		out[name + "_train"] = (m["train"], "hull", m["pivot"])
		out[name + "_elevation"] = (m["elevation"], name + "_train", m["trunnion"])
		for more, (mesh, hinge) in m.get("more", {}).items():
			out[more] = (mesh, name + "_train", hinge)
	for b in bars():
		out[b["node"]] = (b["turn"], "hull", b["pivot"])
	return out


def bases(all_=None):
	mesh = Mesh()
	for m in all_ or mounts():
		mesh += m["fixed"]
	for b in bars():
		mesh += b["fixed"]
	return mesh
