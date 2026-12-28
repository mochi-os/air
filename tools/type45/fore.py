# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Defender's bow and the front of her bridge: the fairleads and the slots over
# them, her two anchors, the foredeck's rails, and what hangs on the wall under the
# bridge's windows.
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

import aft
import houses
import ship as S
import walls
from foredeck import deck
from kit import Side, across, torus, _studs
from shape import Face, Mesh, UP, area, basis, box, ellipse, inset, lathe, loft, prism, rectangle, rounded, sweep, tube, unit

L = S.L


def ring_(path, radius, sides=8, paint="grey"):
	# A round bar along a closed path
	p = [np.asarray(q, float) for q in path]
	n, points = len(p), []
	for i in range(n):
		way = unit(p[(i + 1) % n] - p[i - 1])
		u, v, _ = basis(way, (1, 0, 0) if abs(way[0]) < 0.9 else UP)
		points += [p[i] + (u * math.cos(t) + v * math.sin(t)) * radius for t in (2 * math.pi * k / sides for k in range(sides))]
	# each ring turned to the one before, so no bar twists
	for i in range(1, n):
		now, before = np.array(points[i * sides:(i + 1) * sides]), np.array(points[(i - 1) * sides:i * sides])
		k = min(range(sides), key=lambda k: np.sum((np.roll(now, -k, axis=0) - p[i] - before + p[i - 1]) ** 2))
		points[i * sides:(i + 1) * sides] = list(np.roll(now, -k, axis=0))
	first, last = np.array(points[:sides]), np.array(points[-sides:])
	turn_ = min(range(sides), key=lambda k: np.sum((np.roll(first, -k, axis=0) - p[0] - last + p[-1]) ** 2))
	faces = []
	for i in range(n):
		for k in range(sides):
			a, b = i * sides + k, i * sides + (k + 1) % sides
			c, d = ((i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k) if i < n - 1 else ((k + 1 + turn_) % sides, (k + turn_) % sides)
			faces.append((a, b, c, d))
	return Mesh().add(points, faces, paint, True).outward()


# --- the rails ----------------------------------------------------------------

def rails():
	q, mesh = L["foredeck_rails"], Mesh()
	at = lambda x, h=0.0: np.array([x, deck(x) + h, S.KNUCKLE(x)[1] - q["inset"]])
	far = max(q["aft"]["starboard"] + q["aft"]["port"])
	wall = walls.wall("bridge fore")
	for side in ("starboard", "port"):
		half, aft_ = Mesh(), q["aft"][side]
		every = aft_ + [x for x in q["posts"] if x > far]
		low, high = aft_[q["solid"][side]], q["solid"]["to"]
		for x in every:
			half += tube(at(x, -0.02), at(x, q["high"]), 0.026, segments=8, paint="rail")
			half += box(at(x, 0.02), (0.13, 0.06, 0.13))
		for a, b in [[aft_[0], low], [low, high]] + q["runs"]:
			posts = [x for x in every if a <= x <= b]
			for x0, x1 in zip(posts, posts[1:]):
				solid = low <= x0 and x1 <= high
				for h in q["courses"]:
					if solid:
						half += tube(at(x0, h), at(x1, h), 0.022, segments=8, paint="rail")
					else:
						# a wire, a little slack between its posts
						half += sweep([at(x, h - 0.02 * (1 - ((x - x0) / (x1 - x0) * 2 - 1) ** 2)) for x in np.linspace(x0, x1, 4)], 0.008, 5, "rail")
		# slack chains from the aftmost post to eyes on the bridge's front
		for h, (z, y) in zip(q["courses"], q["eyes"]):
			u, v = houses.spot("bridge fore", wall, z, y)
			half += box(wall.at(u, v, 0.02), (0.07, 0.07, 0.07))
			a, b = wall.at(u, v, 0.05), at(aft_[0], h)
			half += sweep([a + (b - a) * t - UP * 0.6 * t * (1 - t) for t in np.linspace(0, 1, 9)], 0.012, 5, "rail")
		mesh += half if side == "starboard" else half.mirrored()
	# on the silo's after sill
	x, top = q["silo_at"]
	for a, b, foot in q["silo"]:
		for z in (a, b):
			mesh += tube((x, foot - 0.05, z), (x, top, z), 0.024, segments=8, paint="rail")
		for h in (top, (top * 0.55 + foot * 0.45), top * 0.18 + foot * 0.82):
			mesh += tube((x, h, a), (x, h, b), 0.02 if h == top else 0.014, segments=8, paint="rail")
	return mesh


# --- the hull's openings --------------------------------------------------------

def openings():
	q, half = L["bow"], Mesh()
	# the fairleads: the foremost open, the other with its plug in
	(x, y, r), (x1, y1, r1) = q["fairleads"]
	face = Side(x, y)
	half += aft.mouth(face, 0, 0, r)
	half += aft.mouth(Side(x1, y1), 0, 0, r1, True)
	# the slot over it, its doubling plate, and its lid swung forward off the side
	hole = [np.array(p) for p in q["slot"]]
	x, y = np.mean(hole, axis=0)
	face = Side(x, y)
	hole = [p - (x, y) for p in hole]
	hole = hole if area(hole) > 0 else hole[::-1]
	half += face.ring(rounded(inset(hole, -0.2), 0.12), rounded(inset(hole, -0.03), 0.07), 0.008, 0.01)
	half += face.ring(rounded(inset(hole, -0.05), 0.09), rounded(inset(hole, 0.004), 0.05), 0.03, 0.05)
	on, off = q["lid"]
	lid = [p + (on, -0.06) for p in inset(hole, -0.03)]
	flat = Face(face.at(0, 0, off), face.normal, face.up if hasattr(face, "up") else UP)
	corners = [flat.flat(face.at(*p, off)) for p in lid]
	half += flat.slab(rounded(corners if area(corners) > 0 else corners[::-1], 0.07), 0.015, 0.015)
	for v in (-0.2, 0.2):
		u = max(p[0] for p in hole)
		half += sweep([face.at(u + 0.02, v, -0.02), face.at(u + 0.04, v, off * 0.8), face.at(u + 0.22, v - 0.02, off)], 0.022, 6)
	# the hatch abreast of the breakwater, shut
	hole = [np.array(p) for p in q["hatch"]]
	x, y = np.mean(hole, axis=0)
	face = Side(x, y)
	hole = [p - (x, y) for p in hole]
	hole = rounded(hole if area(hole) > 0 else hole[::-1], 0.09)
	half += face.ring(inset(hole, -0.018), hole, 0.012, 0.02, "dark") + face.slab(hole, 0.02, 0.02)   # (the plating under it bows by up to 4 mm)
	half += lathe(face.at(-0.32, 0.03, 0.01), face.normal, [(0, 0.05), (0.02, 0.05), (0.021, 0.02), (0.043, 0.02), (0.044, 0)], 14)
	return half.both()


def bullnose():
	# The lead through the stem: its lip, on both sides of the bow, round a dark
	# throat cut in the hull
	return ring_([(x + 0.02, y, z) for x, y, z in S.lip()], L["bow"]["bullnose"]["thick"], 12)


# --- the anchors ----------------------------------------------------------------

def anchor(centre, along, out, half=1.15, shank=1.5):
	# A stockless anchor, its flukes in one with its broad crown. `centre`: the
	# middle of the crown's foot; `along`: from the crown to the shank's ring; `out`:
	# square to the flukes' flat
	v = unit(along)
	n = unit(np.asarray(out, float) - v * (np.asarray(out, float) @ v))
	u = np.cross(v, n)
	c = np.asarray(centre, float)
	at = lambda a, b, d: c + u * a + v * b + n * d
	mesh = Mesh()
	# the crown: a hollow bar, broad at its ends, its foot open between ribs
	foot = Face(c, -v, n)
	line = lambda w, h, b: [at(a, b, d) for a, d in ((-w, -h * 0.8), (-w * 0.72, -h), (w * 0.72, -h), (w, -h * 0.8), (w, h * 0.8), (w * 0.72, h), (-w * 0.72, h), (-w, h * 0.8))]
	rim, mid, head = line(half, 0.38, 0.0), line(half * 0.99, 0.34, 0.33), line(half * 0.7, 0.19, 0.57)
	outline = [foot.flat(p) for p in rim]
	outline = outline if area(outline) > 0 else outline[::-1]
	wide = half / 1.12
	holes = [rectangle(s * 0.52 * wide, -0.27, s * 0.95 * wide, 0.27, 0.05, 3) for s in (1, -1)] + [[(a * wide, b) for a, b in ((-0.4, -0.12), (-0.26, -0.27), (0.26, -0.27), (0.4, -0.12), (0.4, 0.12), (0.26, 0.27), (-0.26, 0.27), (-0.4, 0.12))]]
	mesh += foot.sheet(outline, holes)
	for h in holes:
		mesh += foot.recess(h, 0.26, "grey", "pot")
	mesh += foot.slab(rectangle(-0.08, -0.2, 0.08, 0.2, 0.04, 2), -0.04, 0.27)
	bar = loft([rim, mid, head]).outward()
	bar.faces.pop(-2), bar.paints.pop(-2), bar.smooth.pop(-2)   # its foot is the pierced plate
	mesh += bar
	# the flukes: broad blades, shouldered inside, drawn to a point near their outer edge
	k = half / 1.15
	for s in (1, -1):
		mesh += loft([[at(s * k * inner, b, -d), at(s * k * outer, b, -d * 0.55), at(s * k * outer, b, d * 0.55), at(s * k * inner, b, d)] for b, inner, outer, d in ((0.45, 0.25, 0.81, 0.18), (1.28, 0.29, 0.75, 0.13), (1.63, 0.31, 0.72, 0.1), (2.09, 0.6, 0.67, 0.03))]).outward()
	# the shank and the pin it swings on
	mesh += loft([[at(a, b, d) for a, d in ((-w, -h), (w, -h), (w, h), (-w, h))] for b, w, h in ((0.3, 0.13, 0.17), (0.7, 0.12, 0.15), (shank, 0.09, 0.11))]).outward()
	mesh += tube(at(-0.28, 0.44, 0), at(0.28, 0.44, 0), 0.11, segments=14)
	return mesh


def stem_anchor():
	# Housed in the pocket through the bow, its crown standing ahead of the stem
	q = L["bow"]["stem"]
	x, y = q["crown"]
	mesh = anchor((x, y, 0), (-1, 0, 0), UP, q["half"], q["shank"])
	# the hawse's casting down the middle of the pocket
	line, wide = q["casting"], 0.27
	sides = lambda x, y: max(0.03, min(wide, S.side(x, y) - 0.04))
	mesh += loft([[(x, y, s * sides(x, y)) for x, y in line] for s in (1, -1)]).outward()
	(x0, y0), (x1, y1) = line[0], line[1]
	face = Face(((x0 + x1) / 2, (y0 + y1) / 2, 0), (y0 - y1, x1 - x0, 0) if (y0 - y1) > 0 else (y1 - y0, x0 - x1, 0))
	return mesh + face.slab(rectangle(-0.19, -0.33, 0.19, 0.4, 0.1), 0.01, 0.0, "black")


def side_anchor():
	# On the starboard bow only: a bolster flush with the plating at its head and
	# proud at its foot, so the anchor hangs clear of the flare, and the hawse's
	# mouth in it, a lip rolled round its head and down its sides
	q = L["bow"]["side"]
	face, corners, mouth = S.bolster()
	deep = [np.array([*p[:2], S.side(*p[:2])]) - face.normal * 0.12 for p in (face.at(*c) for c in corners)]
	block = loft([deep, [face.at(*c) for c in corners]]).outward()
	for _ in range(2):   # its face is pierced, and its back, inside the hull, would lie across the mouth
		block.faces.pop(-1), block.paints.pop(-1), block.smooth.pop(-1)
	mesh = block + face.sheet(corners, [mouth]) + face.recess(mouth, 0.4, "grey", "pot")
	mesh += face.slab(ellipse(0.17, 0.3, 20, (0.02, 1.3)), -0.38, 0.4, "black")
	w, top, foot = q["lip"]
	bend = 0.38
	way = [(-w, foot), (-w, top - bend)] + [(-w + bend - bend * math.cos(t), top - bend + bend * math.sin(t)) for t in np.linspace(0.3, math.pi / 2, 5)]
	way += [(-a, b) for a, b in way[::-1]]
	mesh += sweep([face.at(a, b, 0.05 + 0.09 * max(0.0, min(1.0, (b - foot) / (top - foot)))) for a, b in way], 0.09, 12)
	a, b, proud, lean = q["crown"]
	return mesh + anchor(face.at(a, b, proud), face.up + face.normal * lean, face.normal, q["half"], q["shank"])


# --- under the bridge's windows ---------------------------------------------------

def front():
	q, mesh = L["bridgefront"], Mesh()
	for kind, name, side, *where in q["list"]:
		made = aft.KINDS[kind](name, walls.wall(name), *where)
		mesh += made if side == "starboard" else made.both()
	# the crest on the wings' slab, under a naval crown
	s = L["bridge"]["slab"]
	x, y, z, r = q["badge"]
	(a, low, _), (b, high, _) = (line[0] for line in S.slab())
	face = Face((a + (b - a) * (y - low) / (high - low), y, z), (1, -(b - a) / (high - low), 0))
	mesh += face.slab(ellipse(r, r, 32, (0, -0.06)), 0.05, 0.01, "badge") + torus(face.at(0, -0.06, 0.05), face.normal, r, 0.022, "bronze", segments=32, sides=6)
	crown = [(-0.1, 0.12), (0.1, 0.12), (0.13, 0.19), (0.19, 0.24), (0.18, 0.31), (0.1, 0.345), (-0.1, 0.345), (-0.18, 0.31), (-0.19, 0.24), (-0.13, 0.19)]   # (baltops-fore)
	mesh += face.slab(crown, 0.045, 0.01, "bronze")
	# the small step under it, a hole through its plate
	x0, x1, z0, z1, y = q["platform"]
	flat = Face(((x0 + x1) / 2, y, (z0 + z1) / 2), UP, (1, 0, 0))
	edge = [flat.flat(p) for p in ((x0, y, z0), (x1 - 0.15, y, z0), (x1, y, z0 + 0.15), (x1, y, z1 - 0.15), (x1 - 0.15, y, z1), (x0, y, z1))]
	edge = edge if area(edge) > 0 else edge[::-1]
	c = flat.flat((x1 - 0.4, y, (z0 + z1) / 2))
	hole = ellipse(0.24, 0.24, 24, c)
	through = flat.recess(hole, 0.05)
	through.faces.pop(-1), through.paints.pop(-1), through.smooth.pop(-1)
	mesh += flat.sheet(edge, [hole]) + through
	under = Face(flat.origin - UP * 0.05, -UP, (1, 0, 0))
	turned = lambda line: [under.flat(flat.at(*p)) for p in line][::-1]
	mesh += under.sheet(turned(edge), [turned(hole)])
	mesh += S.facing(Mesh().add([flat.at(*p, h) for h in (-0.05, 0) for p in edge], [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i) for i in range(6)]), lambda q: q - flat.origin)
	# the floods under the overhang, looking down on the foredeck
	x, y, z = q["floods"]
	half = Mesh()
	way = unit((0.55, -0.85, 0))
	u, v, _ = basis(way)
	loop = lambda w, h, d: [np.array([x, y - 0.16, z]) + u * a * w + v * b * h + way * d for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	half += loft([loop(0.14, 0.08, -0.12), loop(0.2, 0.13, 0.03), loop(0.2, 0.13, 0.08)], "white").outward()
	half.add(loop(0.17, 0.1, 0.084), [(0, 1, 2, 3)], "lights")
	half += tube((x, s["low"] + 0.02, z), (x, y - 0.12, z), 0.03, segments=8)
	# the stays under the slab
	for z in q["stays"]:
		half += tube((24.9, s["low"] - 0.02, z), (24.0, 11.35, z), 0.02, segments=6)
	return mesh + half.both()


def rack():
	# Hung across each wing's after face, a lifebuoy standing on edge between two
	# frames, on a ramp it rolls outboard down, and the light that drops with it
	q, half = L["bridgefront"]["rack"], Mesh()
	foot, top = S.slab()
	corner, along = foot[3], unit((foot[3] - foot[4]) * (1, 0, 1))
	out = np.cross(along, UP)
	out = out if out[0] < 0 else -out
	at = lambda z, y, off: np.array([corner[0], y, corner[2]]) + along * (z - corner[2]) / along[2] + out * off
	(zf, yf), (zt, yt), (zr, yr) = q["foot"], q["top"], q["ramp"]
	slope = lambda z: yf + (yr - yf) * (zf - z) / (zf - zr)
	near, far = q["frames"]
	for off in (near, far):
		half += sweep([at(zf, yf, off), at(zt, yt, off), at(zr, yt + 0.02, off)], 0.022, 6)
		half += tube(at(zt, yt, off), at(zt, slope(zt) - 0.01, off), 0.02, segments=6)
		half += tube(at(zf, yf, off), at(zr, yr, off), 0.02, segments=6)
	for z in (zr, zt - 0.12):   # held off the wing's face, high and low
		for y in (yt + 0.02, slope(z)):
			half += tube(at(z, y, -0.02), at(z, y, far), 0.018, segments=6)
	for z, y in ((zf, yf), (zt, yt)):
		half += tube(at(z, y, near), at(z, y, far), 0.02, segments=6)
	for a, b in q["braces"]:
		half += tube(at(*a, far), at(*b, far), 0.016, segments=6)
	# the ramp's plate between the frames
	way = unit(at(zr, yr, 0) - at(zf, yf, 0))
	face = np.cross(way, out)
	face = face if face[1] > 0 else -face
	middle, length = (at(zf, yf, (near + far) / 2) + at(zr, yr, (near + far) / 2)) / 2, np.linalg.norm(at(zr, yr, 0) - at(zf, yf, 0))
	half += box(middle, (length - 0.03, 0.012, far - near), [way, face, np.cross(way, face)])
	half += torus(at(*q["buoy"], (near + far) / 2), out, 0.31, 0.062, "orange", 4)
	z, y, off = q["light"]
	c = at(z, y, off)
	half += lathe(c, UP, [(-0.17, 0.0), (-0.17, 0.035), (-0.09, 0.045), (-0.08, 0.085), (0.06, 0.085), (0.07, 0.05), (0.17, 0.04), (0.17, 0)], 14, "yellow")
	for up in (0.0, -0.14):
		half += tube(c + (0, up, 0), at(zt, y + up, far), 0.016, segments=6)
	return half.both()


def fixed():
	return rails() + openings() + bullnose() + stem_anchor() + side_anchor() + front() + rack()
