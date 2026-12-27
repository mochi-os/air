# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The island below its mast (layout.island.tower): its plated blocks, the four
# glazed levels leaning out over their walkways, the decks and bulwarks of the
# passages aft of them, the radar faces' frames, and what hangs on those.
# Plain geometry in the ship frame (x forward, y up, z starboard, metres),
# without Blender: parts() gives the parts build.py's shape() draws, the body
# apart from the fittings because the engine takes its crash box from it.
#
# layout.island.tower:
#   "middle": [x, z] inside every level, so that a line's outward side is the one away from it
#   "blocks": [{"name", "rings": [[y, outline], ...] from the top down, "recess": how far its underside is let up between its edges}]
#   "decks": [{"name", "outline", "top", "fascia", "beams": [{"run": "x" or "z", "from", "to", "pitch"}], "pipe": a line hung under its edge}]
#   "walls": [{"name", "line", "bottom", "top": a height or one for each point, "thickness", "upper": the line at the top where it leans}], the line
#     their outer face's
#   "levels": [{"name", "floor", "sill", "head", "roof", "lean": out for each metre up, "glass": the sill's line, "mullions": for each of its runs
#     what stands between the panes, a middle or a [from, to] in metres from the run's start (one that reaches the run's end is wall to there), or null
#     for an upright wall without a pane, "back": the room's back walls, "chairs": [[x, z, heading], ...]}]
#   "railings": [{"path": [[x, z], ...], "deck": the height of the floor, "drop": how far down the fascia its posts are fixed}]
#   "arrays": [{"name", "frame": the corners of its studded flange, from its foot's left seen from outside round to the right, "margin": the pad's width}]
#   "housings", "aerials", "doors", "ribs", "visors", "wedges", "chains", "dishes", "loops", "shelves", "litters", "rigs": see the function of each name
#   "webs": [{"origin": [x, z], "across", "points", "holes"}], upright plates under a platform, as shape()'s pierced
import math

import numpy as np

from mast import DARK, GREY, RAIL, across, area, beam, beams, greyed, inset, level, railing, rod, solid, tray, turned

ROOM, PANEL, LENS = "room", "panel", "lights"
WALL = 0.12     # a glazed wall's thickness
HALF = 0.13     # half the width of a mullion between two panes
EDGE = 0.17     # the wall between a pane and the corner beside it
BORDER = 0.1    # the width of the flange bolted round each pane
PROUD = 0.025   # how far a flange stands off its wall


def outward(points, middle):
	# Each run's normal in plan, all on one hand of the line: the hand most of
	# its length has away from `middle` (a wing's inner side faces back past it)
	runs = [b - a for a, b in zip(points, points[1:])]
	hand = sum(np.array([-r[1], r[0]]) @ ((a + b) / 2 - np.array(middle, float)) for r, a, b in zip(runs, points, points[1:]))
	return [np.array([-r[1], r[0]]) / np.linalg.norm(r) * math.copysign(1, hand) for r in runs]


def outset(line, distance, middle):
	# An open plan line moved out by `distance` (one for all its runs, or one
	# each), its corners mitred and its ends moved square to their own runs;
	# out is away from `middle`
	points = [np.array(p, float) for p in line]
	normals = outward(points, middle)
	far = list(distance) if isinstance(distance, (list, tuple)) else [distance] * len(normals)
	out = []
	for k, p in enumerate(points):
		i, j = max(k - 1, 0), min(k, len(normals) - 1)
		n, m = normals[i], normals[j]
		if abs(n[0] * m[1] - n[1] * m[0]) < 0.02:
			out.append(p + (n * far[i] + m * far[j]) / 2)
		else:
			out.append(p + np.linalg.solve(np.array([n, m]), np.array([far[i], far[j]])))
	return out


def wall(line, middle, bottom, top, thickness=0.08, paint=GREY, upper=None):
	# A plate standing along an open plan line, that line its outer face;
	# `top` one height or a height for each of its points, `upper` its line at
	# the top where it leans
	inner, upper = outset(line, -thickness, middle), upper or line
	tops = top if isinstance(top, (list, tuple)) else [top] * len(line)
	return solid([[[a[0], bottom, a[1]], [b[0], bottom, b[1]], [d[0], t, d[1]], [c[0], t, c[1]]] for a, b, c, d, t in zip(line, inner, upper, outset(upper, -thickness, middle), tops)], paint)


def block(b):
	# A plated block, corner for corner between its plans. With a `recess`
	# its underside is let up between its edges, and beams cross it there
	rings = [level(outline, y) for y, outline in b["rings"]]
	depth = b.get("recess")
	if not depth:
		return [solid(rings, GREY)]
	y, outline = b["rings"][-1]
	inner = inset(outline, 0.08)
	return [solid(rings + [level(inner, y), level(inner, y + depth)], GREY)]


def deck(d):
	out = [{**tray(d["outline"], d["top"], d["fascia"], 0.07, 0.06), "paint": d.get("paint", GREY)}]
	inner = inset(d["outline"], 0.05)
	for spec in d.get("beams", []):
		out += beams(inner, d["top"] - 0.05, spec, depth=min(0.2, d["fascia"] - 0.07))
	if "pipe" in d:
		# a pipe hung under its edge from straps
		y = d["top"] - d["fascia"] - 0.16
		out.append({"kind": "path", "path": [[x, y, z] for x, z in d["pipe"]], "size": 0.05, "paint": GREY})
		for a, b in zip(d["pipe"], d["pipe"][1:]):
			a, b = np.array(a, float), np.array(b, float)
			count = max(1, round(np.linalg.norm(b - a) / 1.7))
			for k in range(count):
				q = a + (b - a) * (k + 0.5) / count
				out.append(rod([q[0], y, q[1]], [q[0], d["top"] - 0.06, q[1]], 0.015, segments=5))
	return out


class Glazing:
	# A glazed wall leaning out as it rises, its runs without panes upright:
	# points on its outer face at a rise above the sill, or `deep` behind it
	def __init__(self, v, middle):
		self.v, self.middle, self.line = v, middle, [np.array(p, float) for p in v["glass"]]
		self.leans = [0.0 if marks is None else v["lean"] for marks in v["mullions"]]
		self.runs = [((b - a) / np.linalg.norm(b - a), n, np.linalg.norm(b - a)) for a, b, n in zip(self.line, self.line[1:], outward(self.line, middle))]

	def corners(self, rise, deep=0.0):
		return outset(self.line, [lean * rise - deep for lean in self.leans], self.middle)

	def point(self, run, along, rise, deep=0.0):
		# `along` metres from the run's start at the sill, or, as ("start", s)
		# and ("end", s), s from the mitred corner at either end of it
		d, n, _ = self.runs[run]
		if isinstance(along, tuple):
			corner = self.corners(rise)[run + (along[0] == "end")]
			p = corner + d * along[1] * (1 if along[0] == "start" else -1) - n * deep
		else:
			p = self.line[run] + d * along + n * (self.leans[run] * rise - deep)
		return np.array([p[0], self.v["sill"] + rise, p[1]])

	def spans(self, run):
		# The run's panes, each as its two edges (point()'s `along`)
		length, spans = self.runs[run][2], []
		if self.v["mullions"][run] is None:
			return []
		left = ("start", EDGE)
		for mark in self.v["mullions"][run]:
			a, b = mark if isinstance(mark, (list, tuple)) else (mark - HALF, mark + HALF)
			if a > 0.05:
				spans.append((left, a))
			left = b
		if isinstance(left, tuple) or left < length - 0.05:
			spans.append((left, ("end", EDGE)))
		return spans


def flange(corners, outward, width, proud, paint):
	# A flat ring round an opening, `width` wide outside its corners and
	# `proud` of the face they lie on
	out = np.array(outward, float) / np.linalg.norm(outward) * proud
	c = [np.array(p, float) for p in corners]
	n, wide = len(c), []
	for k in range(n):
		u, w = c[k] - c[k - 1], c[(k + 1) % n] - c[k]
		u, w = u / np.linalg.norm(u), w / np.linalg.norm(w)
		wide.append(c[k] + (u - w) / math.sqrt(max(1e-6, 1 - float(u @ w) ** 2)) * width)
	return solid([[a, a + out, b + out, b] for a, b in zip(c, wide)], paint, closed=True), wide


def studs(corners, outward, pitch, size=0.05, height=0.03, paint=GREY):
	# Bolt heads along the lines joining the corners round a flange
	n = np.array(outward, float) / np.linalg.norm(outward)
	out = []
	for a, b in zip(corners, corners[1:] + corners[:1]):
		a, b = np.array(a, float), np.array(b, float)
		d = (b - a) / np.linalg.norm(b - a)
		s = np.cross(n, d)
		count = max(1, round(np.linalg.norm(b - a) / pitch))
		for k in range(count):
			c = a + (b - a) * (k + 0.5) / count
			ring = lambda o, r: [c + n * o + d * p * r + s * q * r for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
			out.append(solid([ring(0, size / 2), ring(height, size / 3)], paint))
	return out


def glazed(v, middle):
	# One glazed level, its walls and its fittings: the band of wall under its
	# sill, its panes in bolted frames between mullions, a lamp bar and wipers
	# to each, and its room
	g = Glazing(v, middle)
	sill, tall = v["sill"], v["roof"] - v["sill"]
	foot, head = 0.1, v["head"] - v["sill"]
	walls, out = [wall(v["glass"], middle, v["floor"] - 0.05, sill, WALL)], []
	# the rails under and over the panes, along the whole wall
	for low, high in ((0.0, foot), (head, tall)):
		a, b, c, d = g.corners(low), g.corners(low, WALL), g.corners(high, WALL), g.corners(high)
		walls.append(solid([[[p[0], sill + y, p[1]] for p, y in zip(q, (low, low, high, high))] for q in zip(a, b, c, d)], GREY))
	for run, (_, n, length) in enumerate(g.runs):
		# the wall from corner to corner but for its panes
		spans = g.spans(run)
		bounds = [("start", 0.0)] + [e for span in spans for e in span] + [("end", 0.0)]
		for left, right in zip(bounds[::2], bounds[1::2]):
			rings = []
			for h in (foot, head):
				a, b = g.point(run, left, h), g.point(run, right, h)
				c, d = g.point(run, right, h, WALL), g.point(run, left, h, WALL)
				inner = g.corners(h, WALL)
				if left == ("start", 0.0):
					d = np.array([inner[run][0], sill + h, inner[run][1]])
				if right == ("end", 0.0):
					c = np.array([inner[run + 1][0], sill + h, inner[run + 1][1]])
				rings.append([a, b, c, d])
			walls.append(solid(rings, GREY))
		for left, right in spans:
			hole = [g.point(run, left, foot), g.point(run, right, foot), g.point(run, right, head), g.point(run, left, head)]
			normal = np.cross(hole[1] - hole[0], hole[3] - hole[0])
			normal = normal * math.copysign(1, normal @ np.array([n[0], 0, n[1]])) / np.linalg.norm(normal)
			out.append({"kind": "pane", "corners": [(p - normal * WALL / 2).tolist() for p in hole], "outward": normal.tolist(), "paint": "pane"})
			ring, wide = flange(hole, normal, BORDER, PROUD, GREY)
			out.append(ring)
			out += studs([(a + b) / 2 + normal * PROUD for a, b in zip(hole, wide)], normal, 0.16, 0.045, 0.022, GREY)
			up = hole[3] - hole[0]
			width = np.linalg.norm(hole[2] - hole[3])
			on = lambda s, t, off: hole[0] + (hole[1] - hole[0]) * s * (1 - t) + (hole[2] - hole[3]) * s * t + up * t + normal * off
			if width > 0.7:
				# its lamp bar under the walkway above, a drum at the bar's end
				off, t = 0.13, 1.06
				a, b, c, d = on(0.03, t, off), on(0.7, t, off), on(0.74, t, off), on(0.97, t, off)
				out.append(beam(a + [0, 0.06, 0], b + [0, 0.06, 0], 0.12, 0.11))
				out.append(beam(a + (b - a) * 0.2 + [0, -0.05, 0], a + (b - a) * 0.62 + [0, -0.05, 0], 0.07, 0.015, LENS))
				out.append(rod(c, d, 0.085, segments=12))
			for s in ((0.12, 0.47) if width > 1.4 else (0.3,)):
				out.append(rod(on(s, 1.0, 0.05), on(s - 0.03, 0.2, 0.04), 0.013, segments=5))
	# a conduit along the band, and the room: its floor, its ceiling, its back
	# walls and a console along the glass
	line = outset(v["glass"], 0.03, middle)
	out.append({"kind": "path", "path": [[p[0], sill - 0.42, p[1]] for p in line], "size": 0.035, "paint": GREY})
	inside = [p.tolist() for p in outset(v["glass"], -WALL - 0.02, middle)]
	room = inside + [list(p) for p in v["back"]]
	out.append(solid([level(room, v["floor"] + 0.02), level(room, v["floor"])], DARK))
	out.append(solid([level(room, v["roof"] - 0.01), level(room, v["roof"] - 0.03)], ROOM))
	back = [inside[-1]] + [list(p) for p in v["back"]] + [inside[0]]
	for a, b in zip(back, back[1:]):
		if math.dist(a, b) > 0.2:
			out.append(lining(a, b, room, v["floor"] + 0.02, v["roof"] - 0.03))
	a, b = outset(v["glass"], -0.25, middle), outset(v["glass"], -0.8, middle)
	desk = v["floor"] + 0.02
	out.append(solid([[[p[0], desk, p[1]], [q[0], desk, q[1]], [q[0], sill - 0.22, q[1]], [p[0], sill - 0.05, p[1]]] for p, q in zip(a, b)], DARK))
	for x, z, heading in v.get("chairs", []):
		out += chair(x, v["floor"] + 0.02, z, heading)
	return walls, out


def windows(t):
	# Every pane's corners, from its foot round: where rain runs off its sill
	out = []
	for v in t["levels"] if t else []:
		g = Glazing(v, t["middle"])
		out += [{"corners": [g.point(run, e, h).tolist() for h, ends in ((0.1, span), (v["head"] - v["sill"], span[::-1])) for e in ends]} for run in range(len(g.runs)) for span in g.spans(run)]
	return out


def lips(t):
	# Every edge rain runs off: the decks' and the blocks' tops, closed plan
	# outlines with their heights
	return [(b["rings"][0][1], b["rings"][0][0]) for b in t["blocks"]] + [(d["outline"], d["top"]) for d in t["decks"]] if t else []


def lining(a, b, room, bottom, top):
	# A room's back wall as seen through its glass, a thin sheet inside it
	a, b = np.array(a, float), np.array(b, float)
	d = (b - a) / np.linalg.norm(b - a)
	n = np.array([-d[1], d[0]]) * (1 if area(room) > 0 else -1) * 0.02
	return solid([level([a, b, b + n, a + n], y) for y in (top, bottom)], ROOM)


def chair(x, y, z, heading):
	a = math.radians(heading)
	d, s = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)])
	c = np.array([x, y, z])
	slab = lambda base, u, v, w: solid([[c + base + u * p + v * q + w * r for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for r in (0, 1)], DARK)
	up = np.array([0, 1, 0])
	return [rod(c, c + up * 0.55, 0.05, DARK), slab(up * 0.55, d * 0.24, s * 0.25, up * 0.12), slab(up * 0.67 - d * 0.24, d * 0.05, s * 0.24, up * 0.62 - d * 0.08)]


def frame(a, middle):
	# A radar face's frame: its bolted flange with two rows of studs, the rim
	# inside that, and the quilted pad sloping in to the face itself
	corners = [np.array(p, float) for p in a["frame"]]
	centre = sum(corners) / 4
	normal = np.cross(corners[1] - corners[0], corners[3] - corners[0])
	normal = normal / np.linalg.norm(normal)
	if normal @ (centre - np.array([middle[0], centre[1], middle[1]])) < 0:
		normal = -normal
	def drawn(by):
		out = []
		for k in range(4):
			u, w = corners[(k + 1) % 4] - corners[k], corners[k - 1] - corners[k]
			out.append(corners[k] + (u / np.linalg.norm(u) + w / np.linalg.norm(w)) * by)
		return out
	hoop = lambda section, paint: solid([[drawn(by)[k] + normal * off for by, off in section] for k in range(4)], paint, closed=True)
	wide = a["margin"]
	out = [hoop([(0, -0.02), (0, 0.03), (0.17, 0.03), (0.17, -0.02)], GREY)]
	out.append(hoop([(0.17, -0.02), (0.17, 0.1), (0.24, 0.1), (0.24, -0.02)], PANEL))
	out.append(hoop([(0.24, -0.02), (0.24, 0.09), (0.24 + wide * 0.3, 0.13), (0.24 + wide * 0.7, 0.12), (0.24 + wide, 0.06), (0.24 + wide, -0.02)], PANEL))
	for by in (0.05, 0.12):
		out += studs([p + normal * 0.03 for p in drawn(by)], normal, 0.24, 0.05, 0.025)
	return out


def housing(h):
	# A louvred box on the walkway's edge under a dark cover: a seam round it,
	# and three louvred panels over its lower half on its outer face
	foot, top = h["outline"], h.get("upper", h["outline"])
	y0, y1 = h["bottom"], h["top"]
	out = [solid([level(top, y1), level(foot, y0)], GREY)]
	out.append(solid([level(inset(top, -0.05), y1 + 0.08), level(inset(top, -0.06), y1 - 0.06)], DARK))
	a, b = np.array(foot[0], float), np.array(foot[1], float)   # its outer face's foot
	n = np.array([-(b - a)[1], (b - a)[0]]) / np.linalg.norm(b - a)
	n = n if n @ ((a + b) / 2 - np.mean(foot, axis=0)) > 0 else -n
	lean = (np.array(top[0], float) - a, np.array(top[1], float) - b)   # where that face stands at its head
	on = lambda s, y, off: np.array([*(a + (b - a) * s + (lean[0] * (1 - s) + lean[1] * s) * (y - y0) / (y1 - y0) + n * off), 0])[[0, 2, 1]] + [0, y, 0]
	strip = lambda s0, s1, low, high, off: solid([[on(s0, y, o), on(s1, y, o), on(s1, y, off), on(s0, y, off)] for y, o in ((low, -0.01), (high, -0.01))], GREY)
	rise = y1 - y0
	out.append(strip(0.0, 1.0, y0 + rise * 0.36, y0 + rise * 0.375, 0.02))
	out.append(strip(0.0, 1.0, y0 + rise * 0.55, y0 + rise * 0.565, 0.02))
	for s in (0.12, 0.42, 0.72):
		out.append(strip(s, s + 0.2, y0 + rise * 0.62, y0 + rise * 0.86, 0.025))
		for k in range(5):
			y = y0 + rise * (0.65 + 0.04 * k)
			out.append(strip(s + 0.02, s + 0.18, y, y + 0.03, 0.05))
	return out


def aerial(x, y, z, heading, height=1.75):
	# Two log-periodic aerials crossed on a square post, its junction boxes
	# beside it
	a = math.radians(heading)
	d, s, up = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)]), np.array([0, 1, 0])
	c = np.array([x, y, z])
	slab = lambda low, u, v, tall, paint=GREY: solid([[c + low + up * h + d * p * u + s * q * v for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for h in (0, tall)], paint)
	out = [slab(up * 0, 0.08, 0.08, height), slab(up * height * 0.45 + s * 0.15, 0.09, 0.07, 0.42), slab(up * height * 0.2 - s * 0.14, 0.07, 0.06, 0.3)]
	for rise, tip, lean in ((height - 0.12, 0.05, 1), (height * 0.35, -0.25, -1)):
		root, end = c + up * rise + d * 0.08, c + up * (rise + tip) + d * 1.5
		out.append(rod(root, end, 0.018, segments=5))
		way = up * 0.7071 + s * 0.7071 * lean
		for k in range(8):
			q = root + (end - root) * (0.12 + 0.12 * k)
			out.append(rod(q - way * (0.42 - 0.043 * k), q + way * (0.42 - 0.043 * k), 0.007, segments=4))
	return out


def door(d):
	# A watertight door in an upright wall: a rounded plate proud of it, its
	# coaming round it, its handle and dogs
	x, z = d["at"]
	way = d["facing"]   # +1 to starboard, -1 to port
	out = []
	for size, off, paint in ((0.0, 0.03, GREY), (-0.07, 0.055, GREY)):
		out.append({"kind": "rounded", "centre": [x, d["sill"] + 0.85, z + way * (off - 0.03) / 2], "size": [0.82 + 2 * size, 1.7 + 2 * size, off + 0.03], "along": "z", "radius": 0.2 + size, "paint": paint})
	out.append(rod([x - 0.2, d["sill"] + 0.85, z + way * 0.09], [x + 0.2, d["sill"] + 0.85, z + way * 0.09], 0.018))
	return out


def rib(r):
	# A stiffener standing on a plate from one point to another
	a, b, n = (np.array(r[k], float) for k in ("from", "to", "outward"))
	n = n / np.linalg.norm(n)
	s = np.cross(n, b - a)
	s = s / np.linalg.norm(s) * r.get("width", 0.05) / 2
	return solid([[p - s - n * 0.01, p + s - n * 0.01, p + s + n * r.get("proud", 0.06), p - s + n * r.get("proud", 0.06)] for p in (a, b)], r.get("paint", GREY))


def visor(v):
	# A hood along a roof's edge over the lamps that stand there: its face
	# from `low` to `high` along the plan line `edge`, its top `depth` in from
	# that, closed at both ends, on posts from the roof
	a, b = (np.array(p, float) for p in v["edge"])
	d = (b - a) / np.linalg.norm(b - a)
	n = np.array([-d[1], d[0]])
	n = n if n @ (np.array(v["inside"], float) - a) > 0 else -n   # in, over the roof
	low, high, depth, skin = v["low"], v["high"], v["depth"], 0.05
	strip = lambda p, q, u, w, y0, y1: solid([level([p + n * u, q + n * u, q + n * w, p + n * w], y) for y in (y1, y0)], GREY)
	out = [strip(a, b, 0, skin, low, high), strip(a, b, skin, depth, high - skin, high)]
	for p, q in ((a, a + d * skin), (b - d * skin, b)):
		out.append(strip(p, q, skin, depth, v["roof"], high - skin))
	count = max(1, round(np.linalg.norm(b - a) / v.get("posts", 1.1)))
	for k in range(1, count):
		c = a + (b - a) * k / count
		out.append(strip(c - d * 0.02, c + d * 0.02, skin, depth, high - 0.3, high - skin))
		out.append(rod([*(c + n * (depth - 0.08))[:1], v["roof"], (c + n * (depth - 0.08))[1]], [(c + n * (depth - 0.08))[0], high - skin, (c + n * (depth - 0.08))[1]], 0.035))
	return out


def wedge(w):
	# A lookout's shelf built out from a floor's edge: its top level with the
	# floor, its underside sloping back to the foot of the fascia
	top, foot = w["outline"], w["foot"]
	return [solid([level(top, w["top"]), level(top, w["top"] - 0.09), level(foot, w["low"])], GREY)]


def chains(c):
	# A walkway's edge closed by chains: posts at each of its corners and
	# evenly between them, three chains sagging from one to the next
	y, tall, points = c["deck"], c.get("height", 1.05), [np.array(p, float) for p in c["path"]]
	stands = [points[0]]
	for a, b in zip(points, points[1:]):
		count = max(1, round(np.linalg.norm(b - a) / c.get("posts", 1.6)))
		stands += [a + (b - a) * (k + 1) / count for k in range(count)]
	out = [rod([p[0], y - 0.02, p[1]], [p[0], y + tall, p[1]], 0.028, segments=6) for p in stands]
	for a, b in zip(stands, stands[1:]):
		sag = 0.09 * np.linalg.norm(b - a)
		for rise in (1.0, 0.66, 0.33):
			line = [[*(a + (b - a) * t)[:1], y + tall * rise - 0.03 - sag * 4 * t * (1 - t), (a + (b - a) * t)[1]] for t in np.linspace(0, 1, 7)]
			out.append({"kind": "sweep", "path": line, "radius": 0.011, "segments": 4, "paint": GREY})
	return out


def dish(d):
	# A tracking dish on its pedestal: the pedestal and its turntable, the
	# yoke, the dish under its pointed cover out ahead of that, its
	# counterweight up behind, and the loop of its cables
	a = math.radians(d["heading"])
	way, s, up = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)]), np.array([0, 1, 0])
	foot = np.array(d["foot"], float)
	slab = lambda c, u, v, w, tilt=0.0: solid([[c + (way * math.cos(tilt) + up * math.sin(tilt)) * u * i + (up * math.cos(tilt) - way * math.sin(tilt)) * v * j + s * w * k for j, k in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for i in (-1, 1)], GREY)
	out = [solid([[foot + up * y + way * p * u + s * q * v for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for y, u, v in ((0.68, 0.3, 0.2), (0.0, 0.4, 0.24))], GREY)]
	out.append(turned(foot + up * 0.66, up, [[0, 0.24], [0.05, 0.26], [0.1, 0.26], [0.12, 0.16], [0.2, 0.16]], segments=16))
	c = foot + up * d.get("rise", 1.03)
	out += [slab(c, 0.2, 0.19, 0.15), slab(c + s * 0.24, 0.13, 0.13, 0.09), slab(c - s * 0.24, 0.13, 0.13, 0.09), slab(c + way * 0.42, 0.24, 0.16, 0.14)]
	out += [slab(c + up * 0.42, 0.15, 0.05, 0.13), rod(c + up * 0.15, c + up * 0.4, 0.05), slab(c - way * 0.45 + up * 0.17, 0.3, 0.1, 0.1, -0.5), slab(c - way * 0.72 + up * 0.32, 0.12, 0.14, 0.13, -0.5)]
	rim = d.get("radius", 0.665)
	out.append(turned(c + way * d.get("ahead", 0.85), way, [[-0.2, 0.18], [-0.12, rim * 0.6], [-0.02, rim * 0.96], [0.03, rim], [0.08, rim], [0.1, rim * 0.97], [0.46, 0.03]], segments=32))
	for side in (-1, 1):
		line = [c + way * 0.35 + s * side * (0.16 + 0.1 * math.sin(t * math.pi)) - up * (0.1 + 0.62 * math.sin(t * math.pi) + 0.15 * t) - way * 0.4 * t for t in np.linspace(0, 1, 9)]
		out.append({"kind": "sweep", "path": [q.tolist() for q in line], "radius": 0.022, "segments": 5, "paint": GREY})
	return out


def loop(x, y, z, height=0.95):
	# A direction finder: a small ring over a crossbar on a rod
	c = np.array([x, y, z], float)
	top = c + [0, height, 0]
	hoop = [(top + [0.13 * math.cos(t), 0.13 * math.sin(t), 0]).tolist() for t in np.linspace(0, 2 * math.pi, 13)]
	return [rod(c, top - [0, 0.12, 0], 0.022), turned(c, [0, 1, 0], [[0, 0.07], [0.12, 0.07], [0.14, 0.04]], segments=10),
		rod(top - [0.42, 0.32, 0], top + [0.42, -0.32, 0], 0.012, segments=5), {"kind": "sweep", "path": hoop, "radius": 0.014, "segments": 5, "paint": GREY}]


def shelf(b):
	# A lamp on a shelf bracketed off a wall: `at` the middle of the shelf's
	# edge on the wall, `facing` the wall's outward side in plan
	n = np.array([b["facing"][0], 0, b["facing"][1]], float)
	s, up, c, w = np.array([-n[2], 0, n[0]]), np.array([0, 1, 0]), np.array(b["at"], float), b.get("width", 0.62) / 2
	out = [solid([[c + s * w * q + n * o + up * y for q, o in ((-1, -0.01), (1, -0.01), (1, 0.42), (-1, 0.42))] for y in (0.0, -0.03)], GREY)]
	for q in (-1, 1):
		out.append(solid([[c + s * (w * q - 0.02 * q + e) + p for p in (n * -0.01 - up * 0.02, n * 0.4 - up * 0.02, n * -0.01 - up * 0.32)] for e in (-0.012, 0.012)], GREY))
	m = c + n * 0.22 + up * 0.105
	ring = lambda o, k: [m + s * w * 0.72 * k * q + up * 0.11 * k * e + n * o for q, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	out.append(solid([ring(-0.13, 0.7), ring(-0.08, 1.0), ring(0.11, 1.0), ring(0.13, 0.93)], DARK))
	out.append(solid([ring(0.12, 0.86), ring(0.14, 0.86)], LENS))
	return out


def litter(b):
	# A wire stretcher stowed upright on a wall, on four hooks: `foot` the
	# middle of its lower end there, `facing` as shelf()'s
	n = np.array([b["facing"][0], 0, b["facing"][1]], float)
	s, up, c = np.array([-n[2], 0, n[0]]), np.array([0, 1, 0]), np.array(b["foot"], float)
	tall, half = b.get("height", 2.2), b.get("width", 0.62) / 2
	rim = [(-half * 0.6, 0.0), (half * 0.6, 0.0), (half * 0.85, 0.1), (half, 0.75), (half, tall - 0.2), (half * 0.7, tall), (-half * 0.7, tall), (-half, tall - 0.2), (-half, 0.75), (-half * 0.85, 0.1), (-half * 0.6, 0.0)]
	bar = lambda line, r=0.013: {"kind": "sweep", "path": [np.asarray(q, float).tolist() for q in line], "radius": r, "segments": 5, "paint": RAIL}
	out = [bar([c + s * u + up * v + n * 0.24 for u, v in rim], 0.018)]
	for v in np.linspace(0.25, tall - 0.25, 7):
		wide = half * min(1.0, 0.85 + 0.2 * v)
		out.append(bar([c + up * v + s * wide + n * 0.24, c + up * v + s * wide * 0.7 + n * 0.05, c + up * v - s * wide * 0.7 + n * 0.05, c + up * v - s * wide + n * 0.24]))
	for v in (0.9, tall - 0.45):
		out += [rod(c + s * half * q + up * v - n * 0.03, c + s * half * q + up * v + n * 0.25, 0.014, segments=5) for q in (-1, 1)]
	for u in (-0.6, -0.2, 0.2, 0.6):
		out.append(bar([c + s * half * u + n * 0.24, c + s * half * u + up * 0.15 + n * 0.05, c + s * half * u + up * (tall - 0.15) + n * 0.05, c + s * half * u + up * tall + n * 0.24]))
	return out


def rig(x, y, z, heading):
	# A stand bolted to the fascia at a walkway's corner, clear of its railing:
	# a loudspeaker's dark stacked horns on a pedestal, and over them a camera
	# in its housing on a shelf of its own. `heading` is the way out from the
	# fascia, `y` its lower shelf's height
	a = math.radians(heading)
	d, s, up, c = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)]), np.array([0, 1, 0]), np.array([x, y, z], float)
	slab = lambda m, u, v, w, paint=GREY: solid([[m + d * u * i + s * w * k + up * v * j for i, k in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for j in (-1, 1)], paint)
	out = [slab(c, 0.32, 0.025, 0.31), slab(c + up * 0.8 - d * 0.08, 0.24, 0.02, 0.27)]
	out += [slab(c + up * 0.4 + s * q * 0.25 - d * 0.28, 0.03, 0.4, 0.03) for q in (-1, 1)]
	out += [slab(c + up * 0.27 + s * q * 0.25 - d * 0.55, 0.3, 0.035, 0.03) for q in (-1, 1)]
	out.append(turned(c, up, [[0.02, 0.18], [0.06, 0.18], [0.08, 0.13], [0.34, 0.15], [0.37, 0.2], [0.4, 0.2]], segments=16))
	out.append(turned(c, up, [[0.39, 0.12], [0.41, 0.3], [0.45, 0.31], [0.48, 0.22], [0.52, 0.22], [0.55, 0.33], [0.59, 0.33], [0.63, 0.1]], DARK, 20))
	out += [rod(c + up * 0.8, c + up * 1.06, 0.07, segments=12), slab(c + up * 1.08, 0.1, 0.03, 0.1), rod(c + up * 1.08, c + up * 1.22, 0.045)]
	out += [slab(c + up * 1.29, 0.22, 0.09, 0.1), slab(c + up * 1.385 + d * 0.05, 0.27, 0.012, 0.13, "white")]
	out.append(turned(c + up * 1.29 + d * 0.21, d, [[0, 0.075], [0.04, 0.075], [0.04, 0.055], [0.02, 0.055]], DARK, 14))
	return out


def parts(t):
	# The island's parts: its body, and what stands on it
	middle = t["middle"]
	body, out = [part for b in t["blocks"] for part in block(b)], []
	for b in t["blocks"]:
		y, outline = b["rings"][-1]
		for spec in b.get("beams", []):
			out += beams(inset(outline, 0.07), y + b["recess"] - 0.01, spec, 0.06, b["recess"] - 0.02, GREY)
	for d in t["decks"]:
		out += deck(d)
	for w in t["walls"]:
		out.append(wall(w["line"], middle, w["bottom"], w["top"], w.get("thickness", 0.08), upper=w.get("upper")))
	for v in t["levels"]:
		walls, fitted = glazed(v, middle)
		body += walls
		out += fitted
	for r in t["railings"]:
		out.append({**railing([[x, r["deck"], z] for x, z in r["path"]], r.get("height", 1.05), r.get("posts", 1.5)), "drop": r.get("drop", 0.0)})
	for a in t["arrays"]:
		out += frame(a, middle)
	for h in t["housings"]:
		out += housing(h)
	for a in t["aerials"]:
		out += aerial(*a)
	for d in t["doors"]:
		out += door(d)
	out += [rib(r) for r in t["ribs"]] + [{"kind": "pierced", "thickness": 0.05, "paint": GREY, **w} for w in t.get("webs", [])]
	for name, draw in (("visors", visor), ("wedges", wedge), ("chains", chains), ("dishes", dish), ("shelves", shelf), ("litters", litter)):
		out += [part for one in t.get(name, []) for part in draw(one)]
	for name, draw in (("loops", loop), ("rigs", rig)):
		out += [part for one in t.get(name, []) for part in draw(*one)]
	return body, greyed(out)
