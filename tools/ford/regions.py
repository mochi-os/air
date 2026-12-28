# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the simulation reads of her for damage (claude/plans/air-defences.md, Points file): the regions that fill her, each with what it holds;
# her fixed radar faces; and how high above the waterline her hull keeps water out. The hull's regions are cut level by level from her built
# triangles, the island's from its own blocks (layout.island), so that both follow the model; where one region ends and the next begins is
# layout.regions, whose note says what is guessed.
import math

import numpy as np

import firing

SLACK = 0.2    # metres a region's outline may stray from her side
BEHIND = 0.6   # metres of a radar face's region behind the face
AHEAD = 1.5    # and how far before it the block's own wall may stand
SURE = 6.5     # square metres the radius of a mount's own region times its height come to at most: one round through its middle wrecks 45% of it, where 40% puts the mount out (world/games/air/damage/damage.go, Lane and Wrecked)
FOOT = 1.0     # metres under a mount's pivot its own region begins where no part of hers lies nearer under it


def faces(layout):
	# Her fixed radar faces: {name: corners}, the foot's two then the head's, on the front of the plate that stands off the wall
	out = {}
	for p in layout.get("island", {}).get("panels", []):
		if p["name"] in layout["regions"]["arrays"]:
			corners = [np.array(q, float) for q in p["corners"]]
			out[layout["regions"]["arrays"][p["name"]]] = [q + looking(corners, layout["regions"]["middle"])[1] * p["thickness"] for q in corners]
	return out


def looking(corners, middle):
	# A face's middle, the way it looks (away from the island's middle), its width and height
	a, b, c, d = corners
	normal = np.cross(b - a, d - a)
	normal /= np.linalg.norm(normal)
	centre = (a + b + c + d) / 4
	if normal @ (centre - np.array(middle, float)) < 0:
		normal = -normal
	return centre, normal, (np.linalg.norm(b - a) + np.linalg.norm(c - d)) / 2, (np.linalg.norm(d - a) + np.linalg.norm(c - b)) / 2


def area(outline):
	# Positive where it runs from x toward z
	return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1])) / 2


def crossed(outline, box):
	# An outline and a convex box, both turned to run the same way, and where they cross: (the place along the outline, along the box, the point,
	# whether the outline goes into the box there), in order along the outline
	turned = lambda o: o if area(o) > 0 else o[::-1]
	outline, box, found = turned([list(map(float, q)) for q in outline]), turned([list(map(float, q)) for q in box]), []
	for i, (p, q) in enumerate(zip(outline, outline[1:] + outline[:1])):
		for j, (r, s) in enumerate(zip(box, box[1:] + box[:1])):
			d = (q[0] - p[0]) * (s[1] - r[1]) - (q[1] - p[1]) * (s[0] - r[0])
			if abs(d) < 1e-12:
				continue
			t = ((r[0] - p[0]) * (s[1] - r[1]) - (r[1] - p[1]) * (s[0] - r[0])) / d
			u = ((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / d
			if 0 <= t < 1 and 0 <= u < 1:
				found.append((i + t, j + u, [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t], d < 0))
	return outline, box, sorted(found)


def run(outline, start, end):
	# The corners passed going round from one place on an outline to another
	n = len(outline)
	end += n if end <= start else 0
	return [outline[k % n] for k in range(math.floor(start) + 1, math.ceil(end))]


def without(outline, box):
	# What a convex box leaves of an outline it crosses, however often, each piece an outline of its own: from where the outline leaves the box
	# on to where it next goes in, back along the box to where it last came out, and so on round
	given, (outline, box, found) = outline, crossed(outline, box)
	if not found:
		return [given]
	out, waiting = [], [k for k, q in enumerate(found) if not q[3]]
	while waiting:
		k, piece = waiting[0], []
		while k in waiting:
			waiting.remove(k)
			leaves, enters = found[k], found[(k + 1) % len(found)]
			back = [(enters[1] - q[1]) % len(box) or len(box) for q in found]
			k = min((i for i, q in enumerate(found) if not q[3]), key=back.__getitem__)
			piece += [leaves[2]] + run(outline, leaves[0], enters[0]) + [enters[2]] + run(box, found[k][1], enters[1])[::-1]
		out.append(piece)
	return [o for o in out if abs(area(o)) > 0.02]


def parted(outline, box):
	# An outline with a convex box that straddles its edge cut out of it, and what the box takes: (the rest, the piece), or (outline, None)
	# where the box does not cross the edge just twice
	outline, box, found = crossed(outline, box)
	if len(found) != 2:
		return outline, None
	a, b = found if found[0][3] else found[::-1]   # from a on to b the outline runs inside the box
	piece = [a[2]] + run(outline, a[0], b[0]) + [b[2]] + run(box, b[1], a[1])
	rest = [b[2]] + run(outline, b[0], a[0]) + [a[2]] + run(box, b[1], a[1])[::-1]
	return rest, piece


def half(outline, side):
	# The part of an outline to one side of the centreline (1 starboard, -1 port), or None
	out = []
	for (a, b), (c, d) in zip(outline, outline[1:] + outline[:1]):
		if b * side >= 0:
			out.append([a, b])
		if b * d < 0:
			out.append([a + (c - a) * b / (b - d), 0.0])
	return out if len(out) > 2 and max(abs(z) for _, z in out) > 0.1 else None


def sections(layout):
	# The island's blocks (its prisms, and the mast's trunk), each as a plan at a height
	blocks = [(p["bottom"], p["top"], p["outline"], p.get("upper") or p["outline"]) for p in layout["island"]["prisms"]]
	trunk = layout["island"].get("mast", {}).get("trunk")
	if trunk:
		plan = lambda e: [[e["x"][0], e["z"][0]], [e["x"][1], e["z"][0]], [e["x"][1], e["z"][1]], [e["x"][0], e["z"][1]]]
		blocks.append((trunk["foot"]["y"], trunk["head"]["y"], plan(trunk["foot"]), plan(trunk["head"])))
	return blocks


def regions(layout, places, owner, mounts):
	# The damage regions, from the built triangles (places, and the node each belongs to)
	table = layout["regions"]
	body = places[np.isin(owner, table["nodes"])]
	out, arrays = [], faces(layout)
	for name, x0, x1, y0, y1, holds in table["hull"]:
		levels, prisms = [v for v in table["levels"] if y0 <= v <= y1], []
		cut = lambda low, high: [{"outline": o, "bottom": low, "top": high} for o in firing.outlines(firing.level(body, (low + high) / 2), x0, x1, SLACK, 0.5)]
		for low, high in zip(levels, levels[1:]):
			slab = cut(low, high)   # and at the deck of a mount that stands within it, whose own region begins there
			decks = sorted({y for x, y, z in (m["pivot"] for m in mounts) if low + 0.1 < y < high - 0.1 and any(firing.inside(p["outline"], x, z) for p in slab)})
			prisms += [p for a, b in zip([low, *decks], [*decks, high]) for p in cut(a, b)] if decks else slab
		if name not in table["halved"]:
			out.append({"name": name, "prisms": prisms, "holds": list(holds)})
			continue
		for side, sign in (("port", -1), ("starboard", 1)):
			halves = [{**p, "outline": o} for p in prisms if (o := half(p["outline"], sign))]
			out.append({"name": f"{name}_{side}", "prisms": halves, "holds": list(holds)})
	blocks, taken = sections(layout), {name: [] for name in arrays}
	for name, y0, y1, holds in table["island"]:
		edges = {y0, y1} | {v for b in blocks for v in b[:2] if y0 < v < y1} | {round(float(v), 2) for c in arrays.values() for v in ((c[0][1] + c[1][1]) / 2, (c[2][1] + c[3][1]) / 2) if y0 < v < y1}
		breaks = []
		for v in sorted(edges):
			if not breaks or v - breaks[-1] > 0.12:
				breaks.append(v)
		breaks[-1] = y1
		prisms = []
		for low, high in zip(breaks, breaks[1:]):
			y = (low + high) / 2
			for bottom, top, foot, head in blocks:
				if not bottom < y < top:
					continue
				t = (y - bottom) / (top - bottom)
				outline = [[a + (c - a) * t, b + (d - b) * t] for (a, b), (c, d) in zip(foot, head)]
				for face, c in arrays.items():
					y2, y3 = (c[0][1] + c[1][1]) / 2, (c[2][1] + c[3][1]) / 2
					if y2 < y < y3:
						s = (y - y2) / (y3 - y2)
						a, b = (c[0] + (c[3] - c[0]) * s)[[0, 2]], (c[1] + (c[2] - c[1]) * s)[[0, 2]]
						way = looking(c, table["middle"])[1][[0, 2]]
						way = way / np.linalg.norm(way)
						outline, piece = parted(outline, [a + way * AHEAD, a - way * BEHIND, b - way * BEHIND, b + way * AHEAD])
						if piece:
							taken[face].append({"outline": piece, "bottom": low, "top": high})
				prisms.append({"outline": outline, "bottom": low, "top": high})
		out.append({"name": name, "prisms": prisms, "holds": list(holds)})
	out += [{"name": name, "prisms": prisms, "holds": [name]} for name, prisms in taken.items()]
	out += [stand(out, m["name"], m["pivot"], m["heading"], places[np.isin(owner, [f"{m['name']}_train", f"{m['name']}_elevation"])]) for m in mounts]
	return out + aids(layout)   # last: a recording holds what is hit by its number


def aids(layout):
	# What jets find her and land by, at her masthead: the grating with the antenna on it, from the foot of its brackets to the antenna's disc,
	# and the pole that carries both, as wide as the boxes up its sides
	head = layout["island"].get("mast", {}).get("masthead")
	if not head:
		return []
	(x, z), foot, half = head["pole"], head["top"] - 0.75, head["half"] + 0.15
	square = [[x - half, z - half], [x + half, z - half], [x + half, z + half], [x - half, z + half]]
	return [{"name": "aids", "prisms": [{"outline": square, "bottom": head["foot"], "top": foot}, {"outline": head["outline"], "bottom": foot, "top": head["top"] + head["drum"]["disc"] + 0.17}], "holds": ["aids"]}]


def stand(regions, name, pivot, heading, body):
	# A mount's own region, so that what goes through it puts it out and leaves the rest of the ship working: eight-sided round its pivot, as wide
	# as its turning body across its bearing at rest (its barrels along it left out) or, where that is too much for one round to put out, SURE,
	# from the deck it stands on (or FOOT under its pivot, on a platform hung outside her plating) to its top. Where her side stands within that,
	# her region there gives it up
	x, y, z = pivot
	corners = body.reshape(-1, 3)
	under = [p["top"] for r in regions for p in r["prisms"] if y - FOOT < p["top"] < y + 0.1 and firing.inside(p["outline"], x, z)]
	low, high = max(under, default=y - FOOT), float(corners[:, 1].max())
	across = firing.compass(heading)[1]
	outline = firing.ring(x, z, min(float(np.abs((corners - pivot) @ across).max()), SURE / (high - low)))
	for r in regions:
		beside = lambda p: p["bottom"] < high and p["top"] > low
		r["prisms"] = [q for p in r["prisms"] for q in ([{**p, "outline": o} for o in without(p["outline"], outline)] if beside(p) else [p])]
		for p in r["prisms"]:
			if beside(p) and firing.inside(p["outline"], x, z):
				raise ValueError(f"{name} stands inside {r['name']}, {p['bottom']} to {p['top']}")
	return {"name": name, "prisms": [{"outline": outline, "bottom": low, "top": high}], "holds": [name]}


def tight(layout, places, owner):
	# How high above the waterline her hull keeps water out, by place along her: the sill of the lowest hole that leads inside (the elevators'
	# openings, the bays, the stern's, and layout.regions.sills), and the gallery deck, whose doors stand open, where there is none. Pairs of (x, height), x rising
	holes = [(*e["well"]["opening"]["x"], e["well"]["opening"]["y"][0]) for e in layout["elevators"]]
	for o in layout["hull"]["openings"]:
		if o["kind"] == "recess" and o.get("wall") and o["name"] not in layout["regions"]["closed"]:
			xs, ys = zip(*(q[:2] for q in o["outline"]))   # a corner may carry its radius too
			holes.append((min(xs), max(xs), min(ys)))
	holes += [sill[1:] for sill in layout["regions"]["sills"]]
	side = places[owner == "hull"].reshape(-1, 3)
	t = layout["transom"]
	holes.append((float(side[:, 0].min()), t["opening"]["back"] if isinstance(t["opening"]["back"], (int, float)) else layout["hull"]["transom"]["x"], min(y for _, y in t["opening"]["outline"])))
	ends = sorted({float(side[:, 0].min()), float(side[:, 0].max())} | {x for hole in holes for x in hole[:2]})
	runs = []
	for a, b in zip(ends, ends[1:]):
		low = min([layout["regions"]["over"]] + [y for x0, x1, y in holes if x0 < (a + b) / 2 < x1])
		if runs and abs(runs[-1][2] - low) < 1e-6:
			runs[-1][1] = b
		elif b - a > 0.02:
			runs.append([a, b, low])
	return [[x, low] for a, b, low in runs for x in (a + 0.005, b - 0.005)]


def arrays(layout, clear):
	# The radar faces as the points file has them; clear(centre, normal): the lowest elevation each sees at, by bearing
	out = []
	for name, corners in faces(layout).items():
		centre, normal, width, height = looking(corners, layout["regions"]["middle"])
		out.append({"name": name, "centre": centre.tolist(), "normal": normal.tolist(), "width": width, "height": height, "clear": clear(centre, normal)})
	return out
