# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.

# The gallery round the flight deck's edge (layout.gallery), as parts for
# build.shape() in the ship's frame (x forward, y up, z starboard, metres):
# the catwalks with their channel sills, rails or plated bulwarks and pierced
# knees; the raft canisters in their racks; the landings, ladders and
# jettison ramps from the deck; the drums, lockers, hose stations and lamp
# posts along them; the hoods, pipes and girders under them; and on each elevator's edge its
# row of hinged plates and its net frames. Plain Python, so it is tested
# without Blender.
#
# A run's line goes forward (x growing, or, along the quarter's square side,
# outboard first), so its outboard side is told by its side alone.

import math

from edge import box, pierced, rounded
from mast import DARK, GREY, RAIL, post, rod, solid, turned

WHITE, RAFT, DRUM, RED, ORANGE = "white", "raft", "blue", "red", "amber"
SUNK = 0.2      # how far a floor's inboard edge runs into the deck's edge band
PLATE = 0.08    # a floor's thickness


# --- plans ---------------------------------------------------------------

def sign(side):
	return 1 if side == "starboard" else -1


def direction(a, b):
	length = math.dist(a, b)
	return [(b[0] - a[0]) / length, (b[1] - a[1]) / length]


def outboard(d, side):
	# The plan direction square to a line's own, away from the ship
	return [-d[1] * sign(side), d[0] * sign(side)]


def moved(line, side, distance):
	# A plan line moved outboard, mitred at its corners
	out = []
	ways = [outboard(direction(a, b), side) for a, b in zip(line, line[1:])]
	for k, p in enumerate(line):
		a, b = ways[max(0, k - 1)], ways[min(k, len(ways) - 1)]
		scale = distance / max(0.3, 1 + a[0] * b[0] + a[1] * b[1])
		out.append([p[0] + (a[0] + b[0]) * scale, p[1] + (a[1] + b[1]) * scale])
	return out


def spaced(line, spacing, margin=0.0):
	# Points along a line, evenly, `margin` in from its ends, each with the
	# line's direction there
	runs = [math.dist(a, b) for a, b in zip(line, line[1:])]
	total = sum(runs) - 2 * margin
	count = max(1, round(total / spacing))
	return [placed(line, margin + total * k / count) for k in range(count + 1)]


def nearest(line, points):
	# The point of a line nearest each of `points`, with the line's direction
	# there
	found = []
	for p in points:
		best = None
		for a, b in zip(line, line[1:]):
			d, run = direction(a, b), math.dist(a, b)
			t = min(max((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1], 0.0), run)
			q = [a[0] + d[0] * t, a[1] + d[1] * t]
			if best is None or math.dist(p, q) < best[0]:
				best = (math.dist(p, q), q, d)
		found.append(best[1:])
	return found


def passing(line, x):
	# The point where a line passes a station, with the line's direction there
	for a, b in zip(line, line[1:]):
		if a[0] != b[0] and min(a[0], b[0]) <= x <= max(a[0], b[0]):
			return [x, a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])], direction(a, b)
	raise ValueError(f"no part of the line passes x {x}")


def placed(line, s):
	# The point `s` metres along a line, and the direction there
	for k, (a, b) in enumerate(zip(line, line[1:])):
		run = math.dist(a, b)
		if s <= run + 1e-9 or k == len(line) - 2:
			d = direction(a, b)
			return [a[0] + d[0] * s, a[1] + d[1] * s], d
		s -= run


def reach(p, way, line):
	# How far from p along `way` a line is crossed (None where it is not)
	best = None
	for a, b in zip(line, line[1:]):
		u = [b[0] - a[0], b[1] - a[1]]
		cross = way[0] * u[1] - way[1] * u[0]
		if abs(cross) < 1e-9:
			continue
		w = [a[0] - p[0], a[1] - p[1]]
		t, k = (w[0] * u[1] - w[1] * u[0]) / cross, (w[0] * way[1] - w[1] * way[0]) / cross
		if t > 0 and -1e-6 <= k <= 1 + 1e-6 and (best is None or t < best):
			best = t
	return best


# --- solids ----------------------------------------------------------------

def prism(outline, bottom, top, paint=GREY):
	return {"kind": "prism", "outline": outline, "bottom": bottom, "top": top, "paint": paint}


def strip(line, side, a, b, bottom, top, paint=GREY):
	# A band standing along a line, from `a` to `b` outboard of it
	return prism(moved(line, side, a) + moved(line, side, b)[::-1], bottom, top, paint)


def crate(at, size, d=(1.0, 0.0), paint=GREY, lid=0.0):
	# A box lying along `d`, its middle at `at`; `lid` its top drawn in
	(x, y, z), (a, h, b) = at, [s / 2 for s in size]
	corners = lambda grow: [[x + d[0] * u - d[1] * w, z + d[1] * u + d[0] * w] for u, w in ((-a - grow, -b - grow), (a + grow, -b - grow), (a + grow, b + grow), (-a - grow, b + grow))]
	rings = [(corners(0), y - h), (corners(0), y + h)] if not lid else [(corners(0), y - h), (corners(0), y + h - lid), (corners(-lid), y + h)]
	return solid([[[q[0], v, q[1]] for q in plan] for plan, v in rings], paint)


def chutes(c):
	# A row of `count` boxes leaning back over a catwalk's edge, each `width`
	# long and of one `section` ([out from the row's line, height]: its lowest
	# corner outboard first), a dark sheet under each, and in each gap a post up
	# to it from `foot`
	a, b = c["from"], c["to"]
	d, way = direction(a, b), outboard(direction(a, b), c["side"])
	at = lambda s, out, y: [a[0] + d[0] * s + way[0] * out, y, a[1] + d[1] * s + way[1] * out]
	step = (math.dist(a, b) - c["width"]) / (c["count"] - 1)
	outer, bottom = c["section"][0], c["section"][1]
	low, slope = lambda t: [p + (q - p) * t for p, q in zip(outer, bottom)], math.dist(outer, bottom)
	down = [(bottom[1] - outer[1]) / slope, -(bottom[0] - outer[0]) / slope]
	if down[1] > 0:
		down = [-down[0], -down[1]]
	parts = []
	for k in range(c["count"]):
		s0, s1 = step * k, step * k + c["width"]
		parts.append(solid([[at(s, *q) for q in c["section"]] for s in (s0, s1)], "white"))
		sheet = [[p + n * v for p, n in zip(low(t), down)] for t, v in ((0.08, -0.01), (0.92, -0.01), (0.92, 0.012), (0.08, 0.012))]
		parts.append(solid([[at(s, *q) for q in sheet] for s in (s0 + 0.05, s1 - 0.05)], DARK))
		out, top = low(0.86)
		x, y, z = at(s0 + 0.12, out, (c["foot"] + top) / 2 - 0.02)
		parts.append(crate([x, y, z], [0.1, top - c["foot"] + 0.08, 0.14], d))
	return parts


def wheel(centre, axis, radius, paint=RED):
	# A valve's handwheel: its rim, and two bars across it over the stem
	ring = {"kind": "ring", "centre": list(centre), "facing": list(axis), "outer": radius, "inner": radius * 0.72, "thickness": 0.025, "segments": 10, "paint": paint}
	(x, y, z), r = centre, radius * 0.8
	along = [[(1, 0, 0), (0, 0, 1)], [(1, 0, 0), (0, 1, 0)], [(0, 1, 0), (0, 0, 1)]][[1, 2, 0].index(max(range(3), key=lambda k: abs(axis[k])))]
	c = [q + a * 0.012 for q, a in zip((x, y, z), axis)]
	return [ring] + [rod([q - r * u for q, u in zip(c, w)], [q + r * u for q, u in zip(c, w)], 0.009, paint, 5) for w in along]


def rail(line, floor, height, posts, rails=3):
	return {"kind": "railing", "path": [[x, floor, z] for x, z in line], "height": height, "posts": posts, "rails": rails, "paint": RAIL}


# --- the catwalks ------------------------------------------------------------

def chained(line, floor, height, posts, chains=3, sag=0.16):
	# A chain rail along a plan line: posts at its corners and about `posts`
	# apart between, and from each to the next `chains` chains hanging `sag`
	# in the middle
	parts, feet = [], []
	for a, b in zip(line, line[1:]):
		count = max(1, round(math.dist(a, b) / posts))
		feet += [[a[0] + (b[0] - a[0]) * k / count, a[1] + (b[1] - a[1]) * k / count] for k in range(count)]
	feet.append(line[-1])
	parts += [rod([x, floor - 0.01, z], [x, floor + height, z], 0.03, RAIL, 6) for x, z in feet]
	for (x0, z0), (x1, z1) in zip(feet, feet[1:]):
		for k in range(chains):
			top = floor + height * (k + 1) / chains - 0.04
			parts.append({"kind": "sweep", "path": [[x0 + (x1 - x0) * t, top - 4 * sag * t * (1 - t), z0 + (z1 - z0) * t] for t in (0.0, 0.17, 0.33, 0.5, 0.67, 0.83, 1.0)],
				"radius": 0.018, "segments": 4, "paint": RAIL})
	return parts


def bulwark(line, side, floor, w):
	# A plated bulwark on a floor's edge: its plate, down to the floor or to
	# `foot` over it, the posts outside it and the flange along its top; the
	# posts evenly along it, or where `at` gives them, or at the stations in
	# `ribs`, with lighter ones between them at those in `light`
	parts = [strip(line, side, -w["plate"], 0.0, w.get("foot", floor - 0.02), w["top"], GREY),
		strip(line, side, -w["plate"] - w["flange"], 0.03, w["top"] - 0.01, w["top"] + 0.04, GREY)]
	low, high = min(q[0] for q in line), max(q[0] for q in line)
	stations = lambda xs: [passing(line, x) for x in xs if low <= x <= high]
	if "at" in w:
		ribs = nearest(line, w["at"])
	else:
		ribs = stations(w["ribs"]) if isinstance(w["ribs"], list) else spaced(line, w["ribs"], w["rib"])
	for wide, places in ((w["rib"], ribs), (w["rib"] / 2, stations(w.get("light", [])))):
		for p, d in places:
			o = outboard(d, side)
			middle = w["depth"] / 2 - 0.01
			parts.append(crate([p[0] + o[0] * middle, (floor - w["sill"] + w["top"]) / 2 - 0.02, p[1] + o[1] * middle],
				[wide, w["top"] - floor + w["sill"] - 0.05, w["depth"] + 0.02], d))
	return parts


def knee(p, way, out, floor, sill, depth, solid=0.42, corner=0.07, toe=0.0):
	# A plate knee under a floor, from its sill down to its foot on the ship's
	# side, `toe` long there, a rounded triangular hole through it where there is
	# room for one, `solid` of it left outboard
	top, tail = floor - PLATE + 0.01, -0.9
	outline = [[tail, top], [out - 0.05, top], [out - 0.05, min(floor - sill + 0.02, top - 0.06)], [toe, floor - depth], [tail, floor - depth]]
	holes = []
	low = lambda u: floor - depth + (depth - sill) * max(u - toe, 0.0) / max(out - 0.05 - toe, 0.1)
	if out > 0.9:
		a, b = 0.16, out - min(solid, max(0.42, 0.36 * out))
		c = low(a) + 0.24
		hole = [[a, top - 0.13], [b, top - 0.13], [a, c]]
		if top - 0.13 - c > 0.3:
			# (its corners as round as it has room for)
			room = (b - a) * (top - 0.13 - c) / sum(math.dist(p, q) for p, q in zip(hole, hole[1:] + hole[:1]))
			holes = [rounded(hole, min(corner, max(0.07, 0.45 * room)), 3)]
	return pierced(p, way, outline, holes, 0.03)


def lamp(p, d, way, floor, s, holes=4):
	# A deck-edge lamp's post, on the sill's outside: an H section, `holes` one
	# over another through its web, its foot wrapped under the sill on a gusset,
	# a plate across its head and on that the lamp's box, a junction box beside it
	w, out, foot, top = s["width"] / 2, s["out"], floor - s["foot"], floor + s["top"]
	at = lambda u, y, v: [p[0] + d[0] * u + way[0] * v, y, p[1] + d[1] * u + way[1] * v]
	flat = lambda u, v: [at(u, 0, v)[0], at(u, 0, v)[2]]
	u, v = s["hole"][0] / 2, s["hole"][1] / 2
	middles = s.get("at") or [(foot + top) / 2 + 0.06 + (k - (holes - 1) / 2) * s["pitch"] for k in range(holes)]
	inner = w - 0.01   # the web let into the flanges, short of their outer faces
	parts = [pierced(flat(0, out - 0.07), d, [[-inner, foot + 0.005], [inner, foot + 0.005], [inner, top], [-inner, top]], [rounded([[-u, y - v], [u, y - v], [u, y + v], [-u, y + v]], 0.05, 2) for y in middles], 0.03)]
	for k in (-1, 1):
		parts.append(crate(at(k * (w - 0.015), (foot + top) / 2, (out - 0.02) / 2), [0.03, top - foot, out + 0.02], d))   # let into the sill
	parts.append(solid([[at(k, foot + 0.01, -0.3), at(k, foot + 0.01, out - 0.01), at(k, foot - 0.03, out - 0.01), at(k, foot - 0.03, 0.0)] for k in (-w + 0.005, w - 0.005)], GREY))
	long, wide = s["head"]
	parts.append(crate(at(-0.12, top + 0.015, 0.02), [long, 0.03, wide], d))
	parts.append(crate(at(-0.14, top + 0.13, 0.0), [0.58, 0.2, 0.28], d, lid=0.03))
	parts.append(crate(at(0.25, top + 0.09, 0.0), [0.14, 0.12, 0.14], d))
	return parts + [rod(at(-0.14, top + 0.14, -0.12), at(-0.14, top + 0.14, -0.17), 0.06, "lights", 8)]


def warning(q, floor):
	# The post at a catwalk's end beside an elevator: an H section from under the
	# sill to the rail's height, an arm haunched aft from its head (`aft` long)
	# carrying a lamp's box, on that, where it has one, the hailer that warns of
	# the elevator moving, and a small lamp on a bracket at its foot
	(x, z), way, long = q["at"], sign(q["side"]), q["aft"]
	y0, y1 = floor - 0.4, floor + 1.0
	middle = (y0 + y1) / 2
	parts = [crate([x + k * 0.13, middle, z], [0.03, y1 - y0, 0.34]) for k in (-1, 1)] + [crate([x, middle, z], [0.24, y1 - y0, 0.03])]
	arm = [[x - 0.12, y1], [x - long * 0.75, y1], [x - long * 0.75, y1 - 0.1], [x - 0.4, y1 - 0.4], [x - 0.12, y1 - 0.75]]
	parts.append(solid([[[u, v, z + k * 0.09] for u, v in arm] for k in (-1, 1)], GREY))
	parts.append(crate([x - long / 2 + 0.14, y1 + 0.015, z], [long, 0.03, 0.36]))
	parts.append(crate([x - long / 2, y1 + 0.14, z], [long * 0.72, 0.22, 0.28], lid=0.03))
	parts.append(crate([x - long * 0.35, y0 + 0.42, z + way * 0.12], [0.36, 0.16, 0.14], paint="white"))
	parts.append(rod([x - long * 0.35, y0 + 0.36, z + way * 0.12], [x - 0.1, y0 + 0.2, z + way * 0.05], 0.025, GREY, 6))
	parts.append(rod([x + 0.05, y0 + 0.2, z + way * 0.19], [x + 0.05, y1 - 0.02, z + way * 0.19], 0.02, GREY, 6))
	parts += [crate([x + 0.05, y, z + way * 0.1], [0.05, 0.03, 0.2]) for y in (y0 + 0.4, y1 - 0.2)]   # the pipe's clips
	parts.append(crate([x + 0.3, y0 + 0.28, z + way * 0.12], [0.09, 0.05, 0.05], paint="yellow"))
	parts.append(crate([x + 0.2, y0 + 0.28, z + way * 0.12], [0.13, 0.02, 0.02]))
	parts.append(crate([x + 0.32, floor - 0.15, z - way * 0.18], [0.42, 0.2, 0.08]))   # and what holds the post to the catwalk's sill
	if q.get("hailer"):
		parts.append(turned([x + 0.05, y1 + 0.2, z], [0.8, 0.0, way * 0.6], [[-0.22, 0.0], [-0.22, 0.09], [-0.02, 0.1], [0.2, 0.17], [0.2, 0.155], [0.02, 0.06], [0.02, 0.0]], GREY, 12))
	return parts


def run(r, g, edge):
	# One catwalk: its floor from the deck's edge (or the line given) out, the
	# channel sill along its outboard edge, its rail or bulwark, its knees and
	# its lamp posts
	side, floor, outer = r["side"], r.get("floor", g["floor"]), r["outer"]
	inner = r.get("inner") or edge(side, outer[0][0], outer[-1][0])
	sill = r.get("sill", g["sill"])
	parts = [prism(moved(inner, side, -SUNK) + moved(outer, side, -0.06)[::-1], floor - PLATE, floor),
		strip(outer, side, -0.06, 0.0, floor - sill, floor + 0.01)]
	for rim in r.get("rims") or [{"line": outer, "kind": r.get("rim", "rail")}]:
		if rim["kind"] == "bulwark":
			parts += bulwark(rim["line"], side, floor, {**g["bulwark"], "sill": sill, **r.get("bulwark", {}), **{k: rim[k] for k in ("top", "foot", "at") if k in rim}})
		elif rim["kind"] == "rail":
			parts.append(rail(moved(rim["line"], side, -0.03), floor, g["railing"]["height"], g["railing"]["posts"]))
	# (`knees`: their spacing, or the x of each where a photo shows them)
	depth, stand = r.get("depth", g["knees"]["depth"]), r.get("knees", g["knees"]["spacing"])
	for p, d in nearest(inner, [[x, edge(side, x - 0.1, x + 0.1)[0][1]] for x in stand]) if isinstance(stand, list) else spaced(inner, stand, 0.25):
		way = outboard(d, side)
		out = reach([p[0] - way[0] * 0.01, p[1] - way[1] * 0.01], way, outer)
		if out and out > 0.4:
			parts.append(knee(p, way, out, floor, sill, depth, r.get("solid", 0.42), r.get("corner", 0.07), r.get("toe", 0.0)))
	for q in r.get("lamps", []):
		for p, d in nearest(outer, [q[:2]]):
			parts += lamp(p, d, outboard(d, side), floor, {**g["lamps"], **(q[3] if len(q) > 3 else {})}, *q[2:3])
	return parts


def platform(p, g):
	# A small railed platform off a catwalk (or standing alone), on two knees
	# (one level with the catwalk a hair under its floor, where they overlap)
	floor, outline = p.get("floor", g["floor"] - 0.004), p["outline"]
	parts = [prism(outline, floor - p.get("thickness", 0.2), floor, p.get("paint", GREY))]
	if p.get("rail"):
		parts.append(rail(p["rail"], floor, p.get("height", g["railing"]["height"]), 1.2))
	return parts


def upright(a, b, points, holes=(), thickness=0.03):
	# An upright plate over a plan line from a out to b, its outline given as
	# [z, y]: how far out from the ship's middle, and how high; its holes round
	# ([z, y, radius]) or outlines whose corners are rounded ([z, y], or [z, y,
	# radius] for a corner of its own)
	d = direction(a, b)
	along = on_plate(a, d)
	return pierced(a, d, [along(q) for q in points], [cut(h, along) for h in holes], thickness)


def on_plate(a, d):
	# A point [z, y, ...] of an upright plate from a along d, as how far along
	# it and how high
	return lambda q: [(abs(q[0]) - abs(a[1])) / abs(d[1]), q[1], *q[2:]]


def cut(hole, along):
	# A hole of an upright plate: a round one, or an outline's points
	return along(hole) if isinstance(hole[0], (int, float)) else rounded([along(q) for q in hole], 0.1, 5 if any(len(q) > 2 for q in hole) else 3)


def lipped(a, b, holes, lip, depth=0.11):
	# The collars welded into a plate's holes: flat bar bent to each hole's
	# edge, `lip` thick, standing `depth` through the plate
	d = direction(a, b)
	parts = []
	for hole in holes:
		ring = cut(hole, on_plate(a, d))
		if isinstance(ring[0], (int, float)):
			u, y, r = ring
			ring = [[u + r * math.cos(2 * math.pi * k / 24), y + r * math.sin(2 * math.pi * k / 24)] for k in range(24)]
		turn = 1 if sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(ring, ring[1:] + ring[:1])) > 0 else -1
		inner = []
		for p, q, r in zip(ring[-1:] + ring, ring, ring[1:] + ring[:1]):
			u, v = r[0] - p[0], r[1] - p[1]
			k = lip * turn / math.hypot(u, v)
			inner.append([q[0] - v * k, q[1] + u * k])
		parts.append(pierced(a, d, ring, [inner], depth))
	return parts


def flange(a, b, line, width, thickness=0.03):
	# The flange along a bracket's lower edge: a strip `width` across, centred
	# under the bracket over a -> b, along `line` ([z, y] ...)
	d = direction(a, b)
	at = lambda z, w: [a[0] + d[0] * (abs(z) - abs(a[1])) / abs(d[1]) - d[1] * w, a[1] + d[1] * (abs(z) - abs(a[1])) / abs(d[1]) + d[0] * w]
	ring = lambda z, y: [[p[0], h, p[1]] for w, h in ((-1, y - thickness), (1, y - thickness), (1, y + 0.01), (-1, y + 0.01)) for p in [at(z, w * width / 2)]]
	return solid([ring(z, y) for z, y in line], GREY)


def bracket(b):
	# A pierced bracket carrying a gun platform: its plate, its lower edge's
	# flange and, where it gives a `lip`, its holes' collars
	parts = [upright(b["from"], b["to"], b["outline"], b.get("holes", []), 0.04), flange(b["from"], b["to"], b["flange"], b.get("width", 0.26))]
	return parts + (lipped(b["from"], b["to"], b["holes"], b["lip"]) if "lip" in b else [])


def bastion(b, g):
	# A gun platform standing off the bow under the catwalk: its floor, the
	# deep plate round its outboard edge, the plate that closes its slanted
	# corner, the beams under it, its two brackets and its chain rail
	floor, plan, side = b["floor"], b["plan"], b["side"]
	parts = [prism(plan, floor - PLATE, floor)]
	for f in b["faces"]:
		(p, low), (q, end) = f
		d = direction(p, q)
		way = outboard(d, side)
		sheet = [[p, low], [q, end], [q, floor + 0.03], [p, floor + 0.03]]
		parts.append(solid([[[c[0] + way[0] * k, y, c[1] + way[1] * k] for c, y in sheet] for k in (-0.05, 0.0)], GREY))
	for (x, z0, z1) in b["beams"]:
		parts.append(crate([x, floor - PLATE - 0.09, (z0 + z1) / 2], [0.14, 0.2, abs(z1 - z0)]))
	for k in b["brackets"]:
		parts += bracket(k)
	# (`chains`: how far apart its posts stand where chains hang between them)
	if "chains" in b:
		parts += chained(b["rail"], floor, g["railing"]["height"], b["chains"], sag=0.2)
	else:
		parts.append(rail(b["rail"], floor, g["railing"]["height"], 1.1))
	if b.get("ladder"):
		l = b["ladder"]
		parts.append({"kind": "ladder", "bottom": [l["at"][0], floor, l["at"][1]], "top": l["top"], "along": [1.0, 0.0], "width": 0.42, "paint": RAIL})
	return parts


def cheek(c):
	# The upright plate that closes a corner platform's forward side, from its
	# outer corner in to the bow's front corner, bent at `bend` where it is,
	# its foot rising outboard, a notch or more in its top for the gun and its
	# crew (`share`s of its length), a flange along it, and a seam's lap
	# across it at `seam`
	line, top, drop = [c["from"], *([c["bend"]] if "bend" in c else []), c["to"]], c["top"], c["notch"]["depth"]
	total = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
	shares = c["notch"]["share"]
	cuts = [[u * total, v * total] for u, v in (shares if isinstance(shares[0], list) else [shares])]
	foot = lambda s: c["foot"][0] + (c["foot"][1] - c["foot"][0]) * s / total
	parts, start = [], 0.0
	for a, b in zip(line, line[1:]):
		d, length = direction(a, b), math.dist(a, b)
		here = [[max(0.0, u - start), min(length, v - start)] for u, v in cuts if u < start + length and v > start]
		points = [[0.0, foot(start)], [length, foot(start + length)], [length, top]]
		for u, v in reversed(here):
			points += [[v, top], [v, top - drop], [u, top - drop], [u, top]]
		points.append([0.0, top])
		points = [p for p, q in zip(points, points[-1:] + points) if math.dist(p, q) > 1e-6]
		parts.append(pierced(a, d, points, [], 0.05))
		edges = [0.0, *(e for cut in here for e in cut), length]
		for k, (u, v) in enumerate(zip(edges, edges[1:])):
			if v - u > 1e-6:
				middle, y = (u + v) / 2, top - (drop if k % 2 else 0.0)
				parts.append(crate([a[0] + d[0] * middle, y + 0.01, a[1] + d[1] * middle], [v - u + 0.04, 0.05, 0.14], d))
		if "seam" in c:
			parts.append(crate([a[0] + d[0] * length / 2, c["seam"], a[1] + d[1] * length / 2], [length, 0.05, 0.09], d))
		start += length
	return parts


def nose(n, deck, edge):
	# The rounded bar along a forward edge of the deck: half round, `height`
	# from top to foot and `out` proud of the plating
	side = n["side"]
	line = n.get("line") or edge(side, *n["x"])
	half, steps = n["height"] / 2, 8
	section = [[n["out"] * math.sin(math.pi * k / steps), deck - 0.004 - half + half * math.cos(math.pi * k / steps)] for k in range(steps + 1)]
	section += [[-0.02, section[-1][1]], [-0.02, section[0][1]]]
	lines = [moved(line, side, out) for out, _ in section]
	return [solid([[[run[k][0], y, run[k][1]] for run, (_, y) in zip(lines, section)] for k in range(len(line))], GREY)]


def pintle(p):
	# A crew's machine gun on its pedestal, a shield before it: one plate, a
	# deep notch down its middle that the barrel stands in
	(x, y, z), way = p["at"], direction([0.0, 0.0], p["toward"])
	at = lambda u, h, v=0.0: [x + way[0] * u - way[1] * v, y + h, z + way[1] * u + way[0] * v]
	parts = [turned([x, y, z], [0, 1, 0], [[0.0, 0.0], [0.0, 0.26], [0.04, 0.26], [0.05, 0.09], [1.06, 0.07], [1.06, 0.0]], GREY, 12)]
	parts.append(crate(at(0.1, 1.12), [0.7, 0.16, 0.14], way, DARK))
	parts.append(rod(at(0.4, 1.14), at(1.35, 1.14), 0.028, DARK, 8))
	parts.append(rod(at(0.4, 1.12, -0.3), at(0.4, 1.12, 0.3), 0.025, DARK, 6))   # what the shield hangs on
	plate = at(0.42, 0.0)
	outline = [[-0.35, 1.0], [0.35, 1.0], [0.35, 1.57], [0.1, 1.57], [0.1, 1.2], [0.06, 1.09], [-0.06, 1.09], [-0.1, 1.2], [-0.1, 1.57], [-0.35, 1.57]]
	parts.append(pierced([plate[0], plate[2]], [-way[1], way[0]], [[v, y + h] for v, h in outline], [], 0.02, DARK))
	return parts


# --- what the catwalks carry -----------------------------------------------

def canister(centre, axis, size):
	# A raft's canister: two shells under `ribs` broad bands with a groove
	# between each two, their ends domed, the flange of their joint level all
	# the way round, and two lashings over them
	half, r, ribs = size["length"] / 2, size["radius"], size["ribs"]
	dome = [[0.0, 0.0], [0.015, 0.34], [0.05, 0.6], [0.105, 0.8], [0.175, 0.93], [0.25, 0.985]]
	inner = half - dome[-1][0] - 0.03
	profile = [[-half + u, r * v] for u, v in dome]
	for k in range(ribs + 1):
		s = -inner + 2 * inner * k / ribs
		profile += [[s - 0.022, r], [s, r * 0.95], [s + 0.022, r]]
	profile += [[half - u, r * v] for u, v in dome[::-1]]
	across = [axis[2], 0.0, -axis[0]]
	at = lambda s, w, y: [centre[0] + axis[0] * s + across[0] * w, centre[1] + y, centre[2] + axis[2] * s + across[2] * w]
	rim = [[-half - 0.02, 0.0]] + [[-half + u - 0.012, r * v + 0.022] for u, v in dome[1:]] + [[half - u + 0.012, r * v + 0.022] for u, v in dome[:0:-1]] + [[half + 0.02, 0.0]]
	rim += [[s, -w] for s, w in rim[-2:0:-1]]
	parts = [turned(centre, axis, profile, RAFT, 14), solid([[at(s, w, y) for s, w in rim] for y in (-0.016, 0.016)], RAFT)]
	for s in (-inner / ribs, inner / ribs):
		parts.append(turned(at(s, 0.0, 0.0), axis, [[-0.011, r - 0.01], [-0.011, r + 0.013], [0.011, r + 0.013], [0.011, r - 0.01]], DARK, 14))
	return parts


def rafts(group, spec, sills=(), sill=(0.0, 0.0)):
	# A group's canisters from its first's middle to its last's, one over
	# another in each place, each on a shelf between the two posts of its rack,
	# and each post on two arms from the walkway behind it: from the nearest of the
	# lines `sills` inboard, between the heights `sill` of its edge
	(a, b), count, side = (group["from"], group.get("to")), group["count"], group["side"]
	d = direction(a, b) if b else group.get("along", [1.0, 0.0])
	way, r, parts = outboard(d, side), spec["radius"], []
	for k in range(count):
		t = k / max(1, count - 1)
		p = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t] if b else a
		for y in spec["tiers"]:
			parts += canister([p[0], y, p[1]], [d[0], 0, d[1]], spec)
		for e in (-1, 1):
			s = e * spec["length"] * 0.31
			x, z = p[0] + d[0] * s, p[1] + d[1] * s
			back = -(r + 0.07)
			low, high = min(spec["tiers"]) - r - 0.12, max(spec["tiers"]) + 0.1
			foot = [x + way[0] * back, z + way[1] * back]
			parts.append(crate([foot[0], (low + high) / 2, foot[1]], [0.14, high - low, 0.12], d))
			inboard = [-way[0], -way[1]]
			gaps = [g for g in (reach([foot[0] - inboard[0] * 0.05, foot[1] - inboard[1] * 0.05], inboard, line) for line in sills) if g and g < spec.get("arm", 3.5)]
			if gaps:
				length = min(gaps) - 0.05 + 0.03
				for y in (sill[0] + 0.06, sill[1] - 0.09):
					parts.append(crate([foot[0] + inboard[0] * length / 2, y, foot[1] + inboard[1] * length / 2], [0.07, 0.07, length], d))
		# under each a shelf falling outboard, the canister lying on it, its
		# outer edge turned down
		lean, tall = 0.25, math.hypot(1.0, 0.25)
		for y in spec["tiers"]:
			low = lambda u: y - r * tall - 0.004 - lean * u
			section = [[-r - 0.09, low(-r - 0.09)], [r * 0.7, low(r * 0.7)], [r * 0.7, low(r * 0.7) - 0.09], [r * 0.7 - 0.03, low(r * 0.7) - 0.09], [r * 0.7 - 0.03, low(r * 0.7 - 0.03) - 0.03], [-r - 0.09, low(-r - 0.09) - 0.03]]
			parts.append(solid([[[p[0] + d[0] * s + way[0] * u, v, p[1] + d[1] * s + way[1] * u] for u, v in section] for s in (-spec["length"] * 0.36, spec["length"] * 0.36)], GREY))
	return parts


def drums(row, floor, spec):
	# Upright drums in a line, two bars across their front between a pair of
	# posts
	a, b, count = row["from"], row["to"], row["count"]
	r, h, parts = spec["radius"], spec["height"], []
	for k in range(count):
		t = k / max(1, count - 1)
		x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
		parts.append(turned([x, floor, z], [0, 1, 0], [[0.0, 0.0], [0.0, r], [h - 0.09, r], [h - 0.02, r * 0.72], [h, r * 0.3], [h, 0.0]], DRUM, 12))
	if row.get("side"):
		d = direction(a, b)
		way = outboard(d, row["side"])
		ends = [[p[0] + d[0] * r * k + way[0] * (r + 0.03), p[1] + d[1] * r * k + way[1] * (r + 0.03)] for p, k in ((a, -1), (b, 1))]
		for v in (0.3, 0.62):
			parts.append(rod(*[[p[0], floor + v, p[1]] for p in ends], 0.025, GREY, 6))
		parts += [rod([p[0], floor - 0.03, p[1]], [p[0], floor + 0.68, p[1]], 0.03, GREY, 6) for p in ends]
	return parts


def ramp(j, deck, edge):
	# A jettison ramp: two channels and rollers from the deck's edge out over
	# the rail, its inboard end painted
	side, x, w = j["side"], j["x"], j.get("width", 0.72)
	line = edge(side, x - 0.5, x + 0.5)
	(p, d) = placed(line, math.dist(line[0], line[-1]) / 2)
	way, length, drop = outboard(d, side), j.get("length", 2.3), j.get("drop", 0.12)
	at = lambda u, v, y: [p[0] + way[0] * u + d[0] * v, y, p[1] + way[1] * u + d[1] * v]
	level = lambda u: deck + 0.05 - drop * max(u, 0.0) / length
	parts = []
	for s in (-1, 1):
		v0, v1 = sorted((s * w / 2, s * (w / 2 - 0.09)))
		for a, b, paint in ((-0.15, 0.55, ORANGE), (0.55, length, WHITE)):
			parts.append(solid([[at(u, v0, level(u) - 0.11), at(u, v1, level(u) - 0.11), at(u, v1, level(u)), at(u, v0, level(u))] for u in (a, b)], paint))
	parts.append(solid([[at(u, -w / 2 + 0.05, level(u) - 0.1), at(u, w / 2 - 0.05, level(u) - 0.1), at(u, w / 2 - 0.05, level(u) - 0.07), at(u, -w / 2 + 0.05, level(u) - 0.07)] for u in (-0.14, 0.62)], ORANGE))
	rollers = max(2, round((length - 0.8) / 0.32))
	for k in range(rollers):
		u = 0.8 + (length - 0.95) * k / (rollers - 1)
		parts.append(rod(at(u, -w / 2 + 0.04, level(u) - 0.05), at(u, w / 2 - 0.04, level(u) - 0.05), 0.045, WHITE, 8))
	return parts


def landing(l, g, deck, edge):
	# A landing at the deck's level outboard of its edge, a white curb round
	# it, and the stairs from it down to the catwalk, whose rails stop short of
	# the deck: nothing of them stands over it
	side, (x0, x1), out = l["side"], l["x"], l.get("out", 1.1)
	line = edge(side, x0, x1)
	far = moved(line, side, out)
	near = moved(line, side, -0.1)
	parts = [prism(near + far[::-1], deck - 0.09, deck - 0.02)]
	curb = [moved(line, side, 0.02)[0], far[0], far[-1], moved(line, side, 0.02)[-1]]
	parts.append({"kind": "path", "path": [[x, deck + 0.02, z] for x, z in curb], "size": 0.08, "paint": WHITE})
	# the ladder, down from its end that has the more room
	away = l.get("down", 1)
	end = line[-1] if away > 0 else line[0]
	d = direction(line[0], line[-1])
	way = outboard(d, side)
	if "cover" in l:
		# the painted plate over part of it, shares of its length
		a, b = (moved(edge(side, x0 + (x1 - x0) * l["cover"][0], x0 + (x1 - x0) * l["cover"][1]), side, u) for u in (0.3, out - 0.06))
		parts.append(dict(prism(a + b[::-1], deck - 0.03, deck + 0.0), paint=ORANGE))
	foot = [end[0] + d[0] * away * 1.15 + way[0] * out / 2, end[1] + d[1] * away * 1.15 + way[1] * out / 2]
	head = [end[0] + way[0] * out / 2 - d[0] * away * 0.02, end[1] + way[1] * out / 2 - d[1] * away * 0.02]
	parts.append({"kind": "stair", "bottom": [foot[0], l.get("floor", g["floor"]) + 0.02, foot[1]], "top": [head[0], deck - 0.05, head[1]], "width": 0.6, "railing": 0.9, "ceiling": deck, "paint": GREY})
	return parts


def scaling(l, floor, deck, edge):
	# A ladder from the catwalk up to the deck's edge, at the edge's own place
	# or where `at` and `along` put it, clipped to the wall behind it
	if "at" in l:
		p, d = l["at"], l["along"]
	else:
		(p, d) = placed(edge(l["side"], l["x"] - 0.5, l["x"] + 0.5), 0.5)
		p = moved([p, [p[0] + d[0], p[1] + d[1]]], l["side"], 0.06)[0]
	way = outboard(d, l["side"]) if "side" in l else None
	clips = [crate([p[0] + d[0] * u - way[0] * 0.03, y, p[1] + d[1] * u - way[1] * 0.03], [0.04, 0.05, 0.08], d) for u in (-0.22, 0.22) for y in (floor + 0.3, deck - 0.3)] if way else []
	return [{"kind": "ladder", "bottom": [p[0], floor - 0.02, p[1]], "top": deck - 0.03, "along": list(d), "width": 0.44, "rungs": 0.28, "paint": GREY}] + clips


def station(s, floor):
	# A hose or fuel station against the deck's edge: two headers, their
	# risers, valves with handwheels and a box; `reel` a hose wound on a drum
	(x, z), side = s["at"], s["side"]
	o = sign(side)
	d = s.get("along", [1.0, 0.0])
	at = lambda u, y, v: [x + d[0] * u - d[1] * v * o, floor + y, z + d[1] * u + d[0] * v * o]
	if s.get("reel"):
		return [turned(at(0, 0.5, -0.17), [-d[1] * o, 0, d[0] * o], [[0.0, 0.0], [0.0, 0.42], [0.03, 0.42], [0.03, 0.36], [0.31, 0.36], [0.31, 0.42], [0.34, 0.42], [0.34, 0.0]], s.get("paint", DARK), 16)] + [
			crate(at(u, 0.27, 0.0), [0.05, 0.54, 0.4], d) for u in (-0.46, 0.46)]
	parts = [rod(at(-0.8, y, 0.0), at(0.8, y, 0.0), 0.05, GREY, 8) for y in (0.4, 0.78)]
	for k, u in enumerate((-0.62, -0.2, 0.22, 0.64)):
		tall = 0.95 if k % 2 else 0.78
		parts.append({"kind": "sweep", "path": [at(u, 0.0, 0.0), at(u, tall - 0.12, 0.0), at(u, tall, 0.12), at(u, tall, 0.3)], "radius": 0.045, "segments": 6, "paint": GREY})
		if k % 2:
			parts += wheel(at(u, tall + 0.09, 0.14), [0, 1, 0], 0.1) + [rod(at(u, tall, 0.14), at(u, tall + 0.1, 0.14), 0.014, GREY, 6)]
		else:
			parts.append(crate(at(u, 0.58, 0.06), [0.2, 0.22, 0.2], d))
	return parts


def cabinet(c):
	# A white box hung outside a bulwark, `at` the middle of its foot against
	# the wall, its forward outer corner cut off: a dark lid over it, standing
	# out all round, a small lamp on that, and two brackets back to the wall,
	# which leans away from it
	(x, y, z), (long, high, deep), d = c["at"], c["size"], direction([0.0, 0.0], c["along"])
	way, cut = outboard(d, c["side"]), deep * 0.35
	at = lambda u, v: [x + d[0] * u + way[0] * v, z + d[1] * u + way[1] * v]
	plan = lambda g: [at(-long / 2 - g, 0.0), at(long / 2 + g, 0.0), at(long / 2 + g, deep - cut + g), at(long / 2 - cut + g, deep + g), at(-long / 2 - g, deep + g)]
	lamp = at(long * 0.1, deep * 0.55)
	return [prism(plan(0.0), y, y + high, WHITE), prism(plan(0.05), y + high - 0.03, y + high + 0.05, DARK),
		crate([lamp[0], y + high + 0.14, lamp[1]], [0.2, 0.2, 0.14], d, WHITE)] + [
		crate([at(u, -0.0275)[0], y + high / 2, at(u, -0.0275)[1]], [0.05, high * 0.7, 0.095], d) for u in (-long * 0.3, long * 0.3)]


def panel(q):
	# A white box leaning out over a bulwark: `section` its cross-section, how
	# far out from the plan line `line` and how high, drawn along it
	a, b = q["line"]
	way = outboard(direction(a, b), q["side"])
	return solid([[[p[0] + way[0] * v, y, p[1] + way[1] * v] for v, y in q["section"]] for p in (a, b)], WHITE)


def beam(b):
	# A floodlight in a box on a bulwark's top, reaching out over it: the
	# lamp's body on a bracket, the ballast's smaller box on that
	(x, y, z), d = b["at"], direction([0.0, 0.0], b["along"])
	way = outboard(d, b["side"])
	at = lambda u, v, w: [x + d[0] * u + way[0] * w, y + v, z + d[1] * u + way[1] * w]
	return [crate(at(0.0, 0.13, 0.14), [0.55, 0.16, 0.46], d, lid=0.03), crate(at(-0.06, 0.29, 0.06), [0.4, 0.18, 0.26], d, lid=0.02),
		crate(at(0.0, 0.035, -0.02), [0.3, 0.09, 0.12], d), crate(at(0.0, 0.12, 0.372), [0.45, 0.1, 0.02], d, "lights")]


def loudhailer(h):
	# An acoustic hailer on a post: a shallow drum, its face dark inside its
	# rim, held at both sides by a yoke; the post stands on `foot`, rungs up it
	(x, y, z), d, r = h["at"], direction([0.0, 0.0], h["toward"]), h["radius"]
	at = lambda u, v, w: [x + d[0] * u - d[1] * w, y + v, z + d[1] * u + d[0] * w]
	parts = [turned(at(0, 0, 0), [d[0], 0, d[1]], [[-0.3, 0.0], [-0.3, r * 0.5], [-0.27, r * 0.56], [-0.16, r * 0.92], [-0.12, r], [0.02, r], [0.02, r - 0.03], [-0.03, r - 0.045], [-0.03, 0.0]], GREY, 32),
		turned(at(0, 0, 0), [d[0], 0, d[1]], [[-0.1, 0.0], [-0.1, r - 0.07], [-0.005, r - 0.07], [0.005, r * 0.5], [0.005, 0.0]], DARK, 32)]
	arm = r + 0.075
	for k in (-1, 1):
		parts.append(crate(at(-0.09, -arm / 2, k * arm), [0.12, arm + 0.12, 0.03], d))
		parts.append(rod(at(-0.09, 0.0, k * (r - 0.03)), at(-0.09, 0.0, k * (arm + 0.05)), 0.035, GREY, 10))
	parts.append(crate(at(-0.09, -arm, 0.0), [0.12, 0.03, 2 * arm + 0.03], d))
	base = at(-0.09, 0.0, 0.0)
	parts.append(rod([base[0], h["foot"], base[2]], [base[0], y - arm, base[2]], 0.055, GREY, 12))
	parts.append(rod([base[0], y - arm - 0.12, base[2]], [base[0], y - arm + 0.005, base[2]], 0.1, GREY, 12))
	for k in range(4):
		q = h["foot"] + 0.75 + 0.3 * k
		parts.append(rod([base[0] - 0.17, q, base[2]], [base[0] + 0.17, q, base[2]], 0.014, GREY, 6))
	return parts


def hose(h, floor):
	# A hose laid in long loops on the floor
	(x, z), (a, b), turns = h["at"], h["size"], h.get("turns", 2)
	d = h.get("along", [1.0, 0.0])
	path, count = [], 14 * turns
	for k in range(count + 1):
		t = 2 * math.pi * k / 14
		grow = 1 - 0.28 * k / count
		u, v = a / 2 * grow * math.cos(t), b / 2 * grow * math.sin(t)
		path.append([x + d[0] * u - d[1] * v, floor + 0.035 + 0.02 * k / count, z + d[1] * u + d[0] * v])
	return [{"kind": "sweep", "path": path, "radius": 0.03, "segments": 5, "paint": DARK}]


def hood(h, floor, edge):
	# A hood under a catwalk against the ship's side: a face `out` from the
	# side, a sheet square across its forward end (at `end`), notched along its
	# foot, a floor, and a folded sheet slanting up aft from the floor to the
	# catwalk, whose folds show as teeth along the face's after edge. `length`
	# its length under the catwalk and at its foot. One a flight of stairs runs
	# up into is open forward, its face's forward edge down `front` ([aft of
	# `end` (negative), height] ...), with `slots` ([from, to] aft) in its foot
	side, end, out, foot = h["side"], h["end"], h["out"], h["foot"]
	long, short = h["length"]
	(p, d), = [placed(edge(side, end - 0.5, end + 0.5), 0.5)]
	way, top, thick = outboard(d, side), floor - PLATE + 0.01, 0.03
	at = lambda u: [p[0] + way[0] * u, p[1] + way[1] * u]
	teeth, slope = 6, []
	for k in range(teeth):
		a, b = [(-short - (long - short) * f, foot + (top - foot) * f) for f in (k / teeth, (k + 1) / teeth)]
		slope += [list(a), [b[0] - 0.02, b[1] - 0.07]]   # up a fold's long side, back across its short one
	slope.append([-long, top])
	front, dents = h.get("front") or [[0.0, foot]], []
	for a, b in h.get("slots", []):
		dents += [[a, foot], [a - 0.03, foot + 0.12], [b + 0.03, foot + 0.12], [b, foot]]
	parts = [pierced(at(out - thick / 2), d, [[0.0, top]] + front + dents + slope, [], thick)]
	sheet = [[q[0] + 0.02, q[1]] for q in slope]
	parts.append(pierced(at((out - 0.05 - thick) / 2), d, sheet + [[u + 0.04, y] for u, y in sheet[::-1]], [], out + 0.05 - thick - 0.002))
	if not h.get("front"):
		notch = [[0.06, 0.0], [0.1, 0.13], [0.36, 0.13], [0.42, 0.0], [0.6, 0.0], [0.66, 0.13], [0.92, 0.13]]
		inner = [[out - thick - u, foot + 0.02 + v] for u, v in notch if u < out - 0.1]
		parts.append(pierced([p[0] - d[0] * thick / 2, p[1] - d[1] * thick / 2], way, [[-0.05, top], [out - thick, top], [out - thick, foot + 0.02]] + inner + [[-0.05, inner[-1][1]]], [], thick))
	lift, near = 0.13 if dents else 0.01, front[-1][0] - 0.05
	parts.append(pierced(at((out - 0.05 - thick) / 2), d, [[near, foot + lift], [near, foot + lift + 0.025], [-short + 0.03 - lift * (long - short) / (top - foot), foot + lift + 0.025], [-short + 0.03 - lift * (long - short) / (top - foot), foot + lift]], [], out + 0.05 - thick - 0.004))
	return parts


def reel(r, floor):
	# A reel lying along the catwalk (or `along`): its drum of hose or cable
	# between two hoops on three spokes each, its axle in two uprights
	(x, z), half, radius = r["at"], r["length"] / 2, r["radius"]
	d = r.get("along", [1.0, 0.0])
	y = floor + radius + 0.09
	at = lambda s, h=0.0, v=0.0: [x + d[0] * s - d[1] * v, y + h, z + d[1] * s + d[0] * v]
	axis = [d[0], 0.0, d[1]]
	core = r.get("core", radius * 0.72)
	parts = [turned(at(0.0), axis, [[-half + 0.05, 0.0], [-half + 0.05, core], [half - 0.05, core], [half - 0.05, 0.0]], r.get("paint", DARK), 18), rod(at(-half - 0.09), at(half + 0.09), 0.03, GREY, 8)]
	for e in (-1, 1):
		parts.append({"kind": "ring", "centre": at(e * half), "facing": axis, "outer": radius, "inner": radius - 0.05, "thickness": 0.05, "segments": 24, "paint": GREY})
		for k in range(3):
			a = math.pi * k / 3
			h, v = (radius - 0.03) * math.sin(a), (radius - 0.03) * math.cos(a)
			parts.append(rod(at(e * half, h, v), at(e * half, -h, -v), 0.018, GREY, 5))
		parts.append(crate(at(e * (half + 0.06), (floor - y) / 2 + 0.03), [0.05, y - floor + 0.08, 0.16], d))
	return parts


def pipe(p):
	# A pipe through its points, bent round each corner at `bend`
	path, points = [], p["path"]
	for k, q in enumerate(points):
		if k in (0, len(points) - 1):
			path.append(q)
			continue
		ways = [[(b - a) / math.dist(q, o) for a, b in zip(q, o)] for o in (points[k - 1], points[k + 1])]
		a, b = [[c + w * p["bend"] for c, w in zip(q, way)] for way in ways]
		path += [[(1 - t) ** 2 * u + 2 * t * (1 - t) * c + t * t * v for u, c, v in zip(a, q, b)] for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
	return {"kind": "sweep", "path": path, "radius": p["radius"], "segments": 8, "paint": GREY}


def girders(r, edge):
	# The girders along the underside of the deck's overhang, inboard of the
	# catwalks' side: each a web and a flange turned inboard along its foot,
	# with gussets out to the next, and a plate across each pair at the end
	# over a well (`closed`, that end's x)
	(x0, x1), sign_, parts = r["x"], sign(r["side"]), []
	top, foot, lines = r["top"], r["foot"], r["z"]
	for z in lines:
		parts.append(box([x0, x1], [foot, top], sorted([sign_ * z, sign_ * (z - 0.03)])))
		parts.append(box([x0, x1], [foot, foot + 0.03], sorted([sign_ * (z - 0.029), sign_ * (z - 0.16)])))
	count = round((x1 - x0) / r["gussets"])
	for k in range(count):
		x = x0 + (x1 - x0) * (k + 0.5) / count
		for z in lines:
			parts.append(pierced([x, sign_ * (z - 0.001)], [0, sign_], [[0.0, foot + 0.02], [0.0, top], [0.32, top], [0.09, foot + 0.02]], [], 0.025))
	if "closed" in r:
		for a, b in zip(lines[::2], lines[1::2]):
			parts.append(pierced([r["closed"], sign_ * a], [0, -sign_], [[-0.08, top], [0.0, foot - 0.01], [a - b, foot - 0.01], [a - b + 0.12, top]], [], 0.04))
	return parts


def perches(plan, side, wells):
	# On the two end walls of an elevator's well (`plan`, build.well()'s: from
	# its after end at the deck's edge, [x, |z|]): the ledge the walls stand
	# on, the beam over it, the small platforms between them, each a floor hung
	# on two posts with a door behind it, and the flat braces beside them, at
	# distances along the wall in from the deck's edge; no door on one of
	# `bare` ([side, end, which]), where the wall is cut away behind it
	parts, flat = [], [[x, sign(side) * z] for x, z in plan]
	for a, b, way in ((flat[0], flat[1], 1), (flat[3], flat[2], -1)):
		d = direction(a, b)
		end = "aft" if way == 1 else "forward"
		into = [-d[1], d[0]] if -d[1] * way > 0 else [d[1], -d[0]]
		at = lambda s, u: [a[0] + d[0] * s + into[0] * u, a[1] + d[1] * s + into[1] * u]
		plate = lambda s, u, y, paint=GREY: prism([at(s[0], u[0]), at(s[1], u[0]), at(s[1], u[1]), at(s[0], u[1])], y[0], y[1], paint)
		far = wells["length"]
		parts.append(plate((0.02, far), (-0.05, 0.05), (wells["ledge"] - 0.04, wells["ledge"])))
		parts.append(plate((0.02, far), (-0.05, 0.22), wells["beam"]))
		for k, s in enumerate(wells["at"]):
			w, r, y = wells["width"], wells["reach"], wells["floor"]
			parts.append(plate((s, s + w), (-0.05, r), (y, y + 0.03)))
			for u0, u1, s0, s1 in ((r - 0.03, r, s, s + w), (-0.05, r - 0.031, s, s + 0.03), (-0.05, r - 0.031, s + w - 0.03, s + w)):
				parts.append(plate((s0, s1), (u0, u1), (y - 0.02, y + 0.1)))
			for s0 in (s + 0.03, s + w - 0.15):
				parts.append(plate((s0, s0 + 0.12), (r - 0.09, r - 0.031), (y + 0.02, wells["beam"][0] + 0.05)))
				parts.append(plate((s0, s0 + 0.12), (0.15, r - 0.031), (wells["beam"][0] + 0.02, wells["beam"][0] + 0.12)))
			if [side, end, k] not in wells.get("bare", []):
				parts.append(plate((s + 0.25, s + 0.62), (-0.05, 0.04), (y + 0.06, wells["beam"][0] - 0.02)))
			parts.append(rod([at(s + 0.6, r - 0.06)[0], y + 0.27, at(s + 0.6, r - 0.06)[1]], [at(s + w - 0.1, r - 0.06)[0], y + 0.27, at(s + w - 0.1, r - 0.06)[1]], 0.02, RAIL, 6))
		for foot, head in wells["braces"]:
			ring = lambda s, y, u: [[*at(s + k * 0.065, v), y] for v in u for k in ((-1, 1) if v == u[0] else (1, -1))]
			parts.append(solid([[[q[0], q[2], q[1]] for q in ring(foot, wells["ledge"], (-0.03, 0.05))], [[q[0], q[2], q[1]] for q in ring(head, wells["beam"][0] + 0.02, (0.12, 0.2))]], GREY))
	return parts


def buoy(p):
	# A ring buoy on its board, leaning on the rail
	(x, y, z), side = p["at"], p["side"]
	d = p.get("along", [1.0, 0.0])
	way = outboard(d, side)
	return [crate([x, y, z], [0.72, 0.72, 0.05], d), {"kind": "ring", "centre": [x + way[0] * 0.02, y, z + way[1] * 0.02], "facing": [way[0], 0, way[1]],
		"outer": 0.33, "inner": 0.2, "thickness": 0.09, "segments": 16, "paint": WHITE}]


# --- the elevators' edges ---------------------------------------------------

def flap(p, d, way, top, size, out=0.0):
	# One hinged plate, its lower corners rounded, hung on the elevator's edge
	# by a hinge along its top, `out` further from it than its neighbours, a
	# bolt's head low in its middle
	(w, h, t), outline = size, []
	for u, v in rounded([[-w / 2, 0.0, 0.0], [-w / 2, -h, 0.12], [w / 2, -h, 0.12], [w / 2, 0.0, 0.0]], 0.12, 2):
		outline.append((u, v))
	at = lambda u, v, k: [p[0] + d[0] * u + way[0] * k, top + v, p[1] + d[1] * u + way[1] * k]
	ring = lambda k: [at(u, v, k) for u, v in outline]
	middle = at(0.0, -0.04, 0.025 + out / 2)
	face = 0.05 + out + t
	return [solid([ring(0.05 + out), ring(face)], GREY), crate(middle, [w * 0.8, 0.05, 0.07 + out], d),
		rod(at(0.0, -h * 0.7, face - 0.01), at(0.0, -h * 0.7, face + 0.025), 0.03, GREY, 6)]


def frames(line, side, n, y, rise):
	# Net frames along a line: for each its corners' rods, and the four
	# corners its net hangs in; y(p) its hinge's height at a point of the line,
	# `rise` how far its outer rod stands over it
	rods, nets = [], []
	stations = spaced(line, n["pitch"])
	for (p, d), (q, _) in zip(stations, stations[1:]):
		way = outboard(direction(p, q), side)
		e = direction(p, q)
		a, b = [[c[0] + e[0] * s * 0.07, c[1] + e[1] * s * 0.07] for c, s in ((p, 1), (q, -1))]
		at = lambda c, u: [c[0] + way[0] * u, y(c) + rise * u / n["width"], c[1] + way[1] * u]
		corners = [at(a, 0.06), at(a, n["width"]), at(b, n["width"]), at(b, 0.06)]
		rods.append({"kind": "path", "path": corners, "size": 0.075, "closed": True, "paint": RAIL})
		rods += [crate([c[0] + way[0] * 0.03, y(c), c[1] + way[1] * 0.03], [0.1, 0.16, 0.1], e) for c in (a, b)]
		nets.append({"corners": corners, "sag": n["sag"]})
	return rods, nets


def hinged(line, heights):
	# A net's hinge height along a line whose points stand at `heights`
	def y(p):
		best = None
		for (a, ya), (b, yb) in zip(zip(line, heights), zip(line[1:], heights[1:])):
			d = [b[0] - a[0], b[1] - a[1]]
			t = max(0.0, min(1.0, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / (d[0] ** 2 + d[1] ** 2)))
			off = math.hypot(p[0] - a[0] - d[0] * t, p[1] - a[1] - d[1] * t)
			if best is None or off < best[0]:
				best = (off, ya + (yb - ya) * t)
		return best[1]
	return y


def strung(line, side, n, y, rise):
	# One net the length of a line: a rod along its outer edge and one along
	# its hinge, and single arms from the one to the other
	inner, outer = [], []
	for p, d in spaced(line, n["pitch"]):
		way = outboard(d, side)
		at = lambda u: [p[0] + way[0] * u, p[1] + way[1] * u, y(p) + rise * u / n["width"]]
		inner.append(at(0.06))
		outer.append(at(n["width"]))
	return corner({"inner": inner, "outer": outer, "arms": range(len(inner)), "foot": True}, n)


def corner(c, n):
	# A net round a corner of the deck: one bent rod from post to post (one
	# along its `foot` too), the net from it in to the deck's edge, arms where
	# `arms` names its points. A point stands at the hinge's height, or at its
	# own ([x, z, y])
	inner, outer, y = c["inner"], c["outer"], c.get("hinge")
	at = lambda p: [p[0], p[2] if len(p) > 2 else y, p[1]]
	parts = [{"kind": "path", "path": [at(p) for p in outer], "size": 0.075, "round": True, "paint": RAIL}]
	if c.get("foot"):
		parts.append({"kind": "path", "path": [at(p) for p in inner], "size": 0.06, "round": True, "paint": RAIL})
	parts += [rod(at(inner[k]), at(outer[k]), 0.035, RAIL, 8) for k in c["arms"]]
	sheets = [{"corners": [at(inner[k]), at(outer[k]), at(outer[k + 1]), at(inner[k + 1])], "sag": min(n["sag"], 0.08 * math.dist(at(outer[k]), at(outer[k + 1])))} for k in range(len(outer) - 1)]
	return parts, sheets


def chassis(p, deck):
	# What holds an elevator's platform up, under its deck (`chassis`, each a
	# depth under the deck or a size in metres): the plate along its outer edge,
	# `edge` deep, a flange turned in along its foot, and the plates along its
	# ends; `girders` along it, each `in` from the outer edge, `width` across
	# and `foot` deep; the bars across them (`beams`, the first `first` from the
	# after end), `depth` tall, falling from the edge plate's foot to the first
	# girder's and level between the rest; and
	# on the girders with an `arm`, at either end, an arm haunched down from
	# `knuckle` to a `foot` running `past` the platform's own end; its top slopes
	# from the `shoulder` under the platform to a `step`, and its box stops `bare`
	# short of the foot's end, where the `ropes` that carry it all come down,
	# their `nuts` under the foot (`arm` on the girder itself: its own numbers)
	c, a = p["chassis"], p["chassis"]["arm"]
	aft, forward, fore, back = p["outline"]
	top, long = deck - p["thickness"], math.dist(aft, back)
	mix = lambda a, b, t: [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
	ends = lambda run: (mix(back, aft, run / long), mix(fore, forward, run / long))
	wide = lambda run: math.dist(*ends(run))
	at = lambda run, s: mix(*ends(run), s / wide(run))
	def along(run, width, line):
		# a solid along the platform, its outline [along, depth] given from its
		# after end to its middle and mirrored, from `run` inboard by `width`
		rings = []
		for r in (run, run + width):
			w = wide(r)
			outline = line + [[w - s, y] for s, y in line[::-1]]
			rings.append([[q[0], deck - y, q[1]] for s, y in outline for q in [at(r, s)]])
		return solid(rings, GREY)
	roof = p["thickness"]
	parts = [along(0.0, 0.1, [[0.0, roof], [0.0, c["edge"]]]), along(0.1, c["flange"] - 0.1, [[0.02, c["edge"] - 0.04], [0.02, c["edge"]]])]
	for end in (0, 1):
		line = [at(r, 0.02 if end == 0 else wide(r) - 0.02) for r in (0.09, long - 0.6)]
		inner = [at(r, 0.1 if end == 0 else wide(r) - 0.1) for r in (0.09, long - 0.6)]
		parts.append(prism(line + inner[::-1], deck - c["edge"], top))
	for g in c["girders"]:
		if "arm" in g:
			e = {**a, **g["arm"]}
			past, foot = e["past"], e["foot"]
			step, stop = e["step"], past - e["bare"]   # its top's step, and where its box stops short of the foot's end
			parts.append(along(g["in"], g["width"], [e["shoulder"], step, [-stop, step[1]], [-stop, foot - 0.07], [-past, foot - 0.07], [-past, foot], [e["heel"], foot], [e["knuckle"], g["foot"]]]))
			for end in (0, 1):
				# stiffeners down the arm's outer face, up to the slope of its top
				place = lambda s, r: at(g["in"] + r, s if end == 0 else wide(g["in"] + r) - s)
				for s in (e["heel"], e["heel"] + 1.0, e["heel"] + 2.05):
					low = foot - (s - e["heel"]) * (foot - g["foot"]) / (e["knuckle"] - e["heel"])
					high = roof if s > e["shoulder"][0] else step[1] - (s - step[0]) * (step[1] - e["shoulder"][1]) / (e["shoulder"][0] - step[0])
					q, r = place(s - 0.015, 0.0), place(s + 0.015, 0.0)
					o, n = place(s - 0.015, -0.08), place(s + 0.015, -0.08)
					parts.append(prism([q, r, n, o], deck - low + 0.005, deck - high - 0.001))
				# and one across it at its knuckle, up to the platform
				x0, z0 = place(e["knuckle"] - 0.05, -0.02)
				x1, z1 = place(e["knuckle"] - 0.05, -0.27)
				d = direction([x0, z0], [x1, z1])
				parts.append(crate([(x0 + x1) / 2, deck - (roof + g["foot"]) / 2, (z0 + z1) / 2], [0.27, g["foot"] - roof, 0.03], d))
				# its far side runs on past the box to the foot's end, a corner off it
				far = [[-stop + 0.05, step[1] + 0.02], [-stop, step[1] + 0.02], [-past + 0.06, step[1] + 0.5], [-past + 0.06, foot - 0.05], [-stop + 0.05, foot - 0.05]]
				parts.append(solid([[(lambda q: [q[0], deck - y, q[1]])(place(s, r)) for s, y in far] for r in (g["width"] - 0.045, g["width"] - 0.015)], GREY))
				# the ropes that carry it, two rows of them, down onto its foot, their nuts under it
				for r in (g["width"] * 0.24, g["width"] * 0.72):
					for k in range(e["nuts"]):
						x, z = place(-past + 0.27 + 0.88 * (1 - k / (e["nuts"] - 1)), r)
						parts.append(turned([x, deck - foot, z], [0, 1, 0], [[0.01, 0.0], [0.01, 0.14], [-0.06, 0.14], [-0.06, 0.1], [-0.19, 0.1], [-0.19, 0.055], [-0.29, 0.055], [-0.29, 0.0]], GREY, 8))
						parts.append(rod([x, deck - foot + 0.05, z], [x, deck - e["ropes"], z], 0.025, DARK, 6))
			continue
		parts.append(along(g["in"], g["width"], [[0.1, roof], [0.0, g["foot"] - 0.9], [1.25, g["foot"]]]))
		if "stiffeners" in g:
			count = round(wide(g["in"]) / g["stiffeners"])
			for k in range(1, count):
				s = wide(g["in"]) * k / count
				parts.append(prism([at(g["in"] + 0.01, s - 0.02), at(g["in"] + 0.01, s + 0.02), at(g["in"] - 0.12, s + 0.02), at(g["in"] - 0.12, s - 0.02)], deck - g["foot"], top))
	runs = [0.09] + [g["in"] + 0.01 for g in c["girders"]]
	b, foot = c["beams"], c["girders"][0]["foot"]
	first = back[0] + b["first"]
	for j, (r0, r1) in enumerate(zip(runs, runs[1:])):
		start = r0 if j == 0 else r0 + c["girders"][j - 1]["width"] - 0.02
		low = (c["edge"] - 0.03, foot - 0.03) if j == 0 else (foot - 0.03, foot - 0.03)
		k = 0
		while True:
			# square across the ship: a web and a flange along its foot
			x = first + b["pitch"] * k
			k += 1
			if x > min(ends(start)[1][0], ends(r1)[1][0]) - 0.3:
				break
			if x < max(ends(start)[0][0], ends(r1)[0][0]) + 0.3:
				continue
			side = lambda r: at(r, (x - ends(r)[0][0]) / ((ends(r)[1][0] - ends(r)[0][0]) / wide(r)))[1]
			z0, z1 = side(start), side(r1)
			bar = lambda half, high, sunk: solid([[[x + u * half, deck - y + v, z] for u, v in ((-1, sunk), (1, sunk), (1, high), (-1, high))] for z, y in ((z0, low[0]), (z1, low[1]))], GREY)
			parts += [bar(0.015, b["depth"], 0.01), bar(b["width"] / 2, 0.03, 0.0)]
	return parts


def elevator(e, g, deck, edge):
	# An elevator's edge: its hinged plates, its net frames (hinged and rising
	# as its own `hinge` and `rise` say) and its ramp
	side, (x0, x1) = e["side"], e["x"]
	line = edge(side, x0, x1)
	size, n = g["flaps"], g["net"]
	parts, nets = [], []
	for k, (p, d) in enumerate(spaced(line, size["pitch"], size["pitch"] / 2)):
		parts += flap(p, d, outboard(d, side), deck - 0.06, (size["width"], size["height"], 0.035), size.get("step", 0.0) * (k % 2))
	for a, b in e["nets"]:
		rods, sheets = frames(edge(side, a, b), side, n, lambda p: deck - e.get("hinge", n["hinge"]), e.get("rise", n["rise"]))
		parts += rods
		nets += sheets
	if e.get("ramp") is not None:
		parts += ramp({"side": side, "x": e["ramp"], "length": 1.35, "drop": 0.05}, deck, edge)
	return parts, nets


# --- together ----------------------------------------------------------------

def parts(g, deck, edge):
	# The fixed gallery's parts. `edge(side, x0, x1)` gives the deck's edge
	# between two stations as a plan line running forward
	out = []
	for r in g["runs"]:
		out += run(r, g, edge)
	for p in g.get("platforms", []):
		out += platform(p, g)
	for b in g.get("bastions", []):
		out += bastion(b, g)
	for c in g.get("cheeks", []):
		out += cheek(c)
	for p in g.get("pintles", []):
		out += pintle(p)
	for r in g.get("rods", []):
		out.append(rod(r["from"], r["to"], r["radius"], r.get("paint", RAIL), r.get("segments", 8)))
	for group in g["rafts"]["groups"]:
		side, floor = group["side"], group.get("floor", g["floor"])
		sills = [r["outer"] for r in g["runs"] if r["side"] == side and abs(r.get("floor", g["floor"]) - floor) < 0.1]
		sills += [closed for p in g.get("platforms", []) if abs(p.get("floor", g["floor"]) - floor) < 0.1 for closed in [p["outline"] + p["outline"][:1]]]
		out += rafts(group, g["rafts"], sills, (floor - g["sill"], floor))
	for row in g["drums"]["rows"]:
		out += drums(row, row.get("floor", g["floor"]), g["drums"])
	for j in g.get("ramps", []):
		out += ramp(j, deck, edge)
	for l in g.get("landings", []):
		out += landing(l, g, deck, edge)
	for l in g.get("ladders", []):
		out += scaling(l, l.get("floor", g["floor"]), deck, edge)
	for s in g.get("stations", []):
		out += station(s, s.get("floor", g["floor"]))
	for h in g.get("hoses", []):
		out += hose(h, h.get("floor", g["floor"]))
	for r in g.get("reels", []):
		out += reel(r, r.get("floor", g["floor"]))
	for h in g.get("hoods", []):
		out += hood(h, h.get("floor", g["floor"]), edge)
	for p in g.get("pipes", []):
		out.append(pipe(p))
	for r in g.get("girders", []):
		out += girders(r, edge)
	for n in g.get("noses", []):
		out += nose(n, deck, edge)
	for b in g.get("buoys", []):
		out += buoy(b)
	for q in g.get("posts", []):
		out += warning(q, q.get("floor", g["floor"]))
	for c in g.get("chutes", []):
		out += chutes(c)
	for c in g.get("cabinets", []):
		out += cabinet(c)
	for q in g.get("panels", []):
		out.append(panel(q))
	for b in g.get("beams", []):
		out += beam(b)
	for h in g.get("loudhailers", []):
		out += loudhailer(h)
	for c in g.get("crates", []):
		out.append(crate(c["at"], c["size"], c.get("along", [1.0, 0.0]), c.get("paint", GREY), c.get("lid", 0.03)))
		if "hung" in c:   # from a floor over it, by a strap at each end
			(x, y, z), (long, high, deep), d = c["at"], c["size"], c.get("along", [1.0, 0.0])
			low = y + high / 2 - 0.05
			out += [crate([x + d[0] * u, (low + c["hung"]) / 2, z + d[1] * u], [0.05, c["hung"] - low, deep * 0.6], d) for u in (-long * 0.36, long * 0.36)]
	for s in g.get("stairs", []):
		out.append({"kind": "stair", "bottom": s["bottom"], "top": s["top"], "width": s.get("width", 0.7), "railing": 0.95, "paint": GREY})
	return out + g.get("shapes", [])


def nets(g, deck, edge):
	# The fixed net frames off the deck's edge: (parts, nets)
	rods, sheets = [], []
	n = g["net"]
	for s in g.get("nets", []):
		line = s.get("line") or edge(s["side"], *s["x"])
		y = s.get("hinge", deck - n["hinge"])
		y = hinged(line, y if isinstance(y, list) else [y] * len(line))
		make = strung if s.get("strung") else frames
		a, b = make(line, s["side"], {**n, **{k: s[k] for k in ("pitch", "width") if k in s}}, y, s.get("rise", n["rise"]))
		rods += a
		sheets += b
	for c in g.get("corners", []):
		a, b = corner(c, n)
		rods += a
		sheets += b
	return rods, sheets
