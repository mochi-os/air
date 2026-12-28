# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Prince of Wales's shape as plain meshes, from facts.json alone and without Blender, so it can be drawn over a photo while it is being worked
# on (look.py). build.py imports it. A part is a Mesh: name, node, points [x, y, z] in the ship's frame (x forward, y up from the water, z
# starboard, metres) and faces, each wound anticlockwise seen from outside, with a paint each. The kinds of part any plated ship is made of
# are ../plating.py's; what is here is her own: the hull, the flat deck with its lifts, and the ramp.
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE, HERE.parent) if str(p) not in sys.path]
from plating import KINDS, Knife, Mesh, cross, outward, panel, pierce, posed, solid, triangles  # noqa: E402, F401

WET = 45   # the hull's faces under the paint edge are shaded as one curve where they turn no more than so many degrees: her bilge steps up to 24, the bulb 32
ROUND = 25   # turns up a turned body's profile of no more than so many degrees are shaded as one curve


def load(path=None):
	return json.loads(Path(path or HERE / "facts.json").read_text())["layout"]


def boot(hull, x):
	# the height of the boot topping's top edge at a place along her: it sags a little between bow and stern
	line = hull["boot"]
	if x <= line[0][0]:
		return line[0][1]
	for (a, low), (b, high) in zip(line, line[1:]):
		if x <= b:
			return low + (high - low) * (x - a) / (b - a)
	return line[-1][1]


def tiled(low, high):
	# The triangles of least area joining two rows of places that are not spaced alike, as (row, place) corners: across her flat bottom,
	# quads between them would fold
	area = lambda a, b, c: math.hypot(*cross([q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]))
	best, came = {(0, 0): 0.0}, {}
	for i in range(len(low)):
		for j in range(len(high)):
			ways = []
			if i:
				ways.append((best[i - 1, j] + area(low[i - 1], low[i], high[j]), (i - 1, j)))
			if j:
				ways.append((best[i, j - 1] + area(low[i], high[j], high[j - 1]), (i, j - 1)))
			if ways:
				best[i, j], came[i, j] = min(ways)
	i, j, out = len(low) - 1, len(high) - 1, []
	while (i, j) != (0, 0):
		a, b = came[i, j]
		out.append(((0, a), (0, i), (1, j)) if a < i else ((0, i), (1, j), (1, b)))
		i, j = a, b
	return out[::-1]


def hull(layout):
	# rows from the keel up, each running from the stem aft along the port side, [x, y, half breadth]; the other side mirrors it. the stem closes
	# itself; the after ends are joined across as the transom
	h, mesh = layout["hull"], Mesh("hull", bend=16)
	sides = {}
	for side in (1, -1):
		sides[side] = [mesh.add([(x, y, side * half) for x, y, half in row]) for row in h["rows"]]
		for low, high in zip(sides[side], sides[side][1:]):
			n = h["fore"] if mesh.points[low[0]][1] < 0 else 1
			for corners in tiled([mesh.points[k] for k in low[:n]], [mesh.points[k] for k in high[:n]]):
				face = [(low, high)[row][k] for row, k in corners]
				if len({tuple(mesh.points[k]) for k in face}) == 3:
					mesh.face(face[::-1] if side > 0 else face, "grey")
			mesh.strip(low[n - 1:], high[n - 1:], "grey", flip=side > 0)
	transom = list(zip(zip(sides[1], sides[1][1:]), zip(sides[-1], sides[-1][1:])))
	for (a, b), (c, d) in transom[:-2]:
		mesh.face([a[-1], b[-1], d[-1], c[-1]], "grey")
	keel, other = sides[1][0], sides[-1][0]
	for a, b, c, d in zip(keel, keel[1:], other[1:], other):
		mesh.face([a, b, c, d], "grey")
	top, across = sides[1][-1], sides[-1][-1]
	for a, b, c, d in list(zip(top, top[1:], across[1:], across))[:-1]:
		mesh.face([a, d, c, b], "grey")
	well(mesh, h["well"], *((side[-3][-1], side[-2][-1], side[-1][-1], side[-1][-2]) for side in sides.values()))
	# black from the boot topping's edge down, red from its foot
	knife, faces, paints = Knife(outward(mesh)), [], []
	for face in mesh.faces:
		low, high = knife.halves(face, lambda p: p[1] - boot(h, p[0]))
		deep, middle = knife.halves(low, lambda p: p[1] - h["red"]) if low and len(low) > 2 else (None, None)
		for part, paint in ((deep, "red"), (middle, "black"), (high, "grey")):
			if part and len(part) > 2:
				faces.append(part)
				paints.append(paint)
	mesh.faces, mesh.paints = faces, paints
	return mesh


def well(mesh, w, starboard, port):
	# the last of the after face and of the hull's top, with a well let into both between two ends, open above and aft. Each side gives the after face's edge at three heights, the well's
	# floor the middle one, and the place on the top's edge ahead of them
	(a, b, e, t), (c, d, f, u) = starboard, port
	(x, y, _), (x0, y0, _) = mesh.points[e], mesh.points[b]
	# the corners at each end, port first: the top's at the fore side and the after face, then the floor's at the after face and the fore side
	(p, q, r, s), (k, l, m, n) = (mesh.add([(w["fore"], y, z), (x, y, z), (x0, y0, z), (w["fore"], y0, z)]) for z in w["ends"])
	for face in ([a, b, m, r, d, c], [b, e, l, m], [r, q, f, d], [t, u, p, k], [u, f, q, p], [t, k, l, e], [p, q, r, s], [l, k, n, m], [k, p, s, n], [n, s, r, m]):
		mesh.face(face, "grey")


def bent(mesh, h):
	# The hull with each face's own limit: she turns fast at the bilge, round the bulb and in the hollow behind it, and has no crease down there but
	# the transom's foot. Given once every opening is cut, which adds faces
	(low, y0, _), (high, y1, _) = h["rows"][0][-1], h["rows"][-1][-1]
	transom = [all(abs(x - low - (high - low) * (y - y0) / (y1 - y0)) < 0.03 for x, y, _ in (mesh.points[i] for i in face)) for face in mesh.faces]
	mesh.bend = [WET if paint in ("red", "black") and not after else mesh.bend for after, paint in zip(transom, mesh.paints, strict=True)]


def slab(name, outline, top, low, node="hull", deck="deck", holes=()):
	mesh = Mesh(name, node)
	upper, lower = (mesh.add([(x, y, z) for x, z in outline]) for y in (top, low))
	mesh.strip(upper + upper[:1], lower + lower[:1], "grey")
	mesh.face(upper[::-1], deck)
	mesh.face(lower, "grey")
	return outward(mesh)


def deck(layout):
	d = layout["deck"]
	made = [slab(e["name"], e["outline"], d["height"], d["height"] - e.get("thickness", d["thickness"])) for e in d["pieces"]]
	return made + [slab(e["name"], e["outline"], d["height"], d["height"] - e["thickness"], node=e["name"]) for e in layout["elevators"]]


def ramp(layout):
	# stations along it, each a ring of [x, y, z] from its port foot up over it to its starboard foot
	r, mesh = layout["ramp"], Mesh("ramp", bend=20)
	rows = [mesh.add(ring) for ring in r["rings"]]
	for a, b in zip(rows, rows[1:]):
		nose = min(mesh.points[c][0] for c in a + b) > r["nose"] - 0.01   # her side's paint comes up over the nose
		mesh.strip(a + a[:1], b + b[:1], lambda k: "grey" if nose else r["faces"][k])
	mesh.face(rows[0][::-1], "grey")
	mesh.face(rows[-1], "deck")
	return outward(mesh)


FOLD, CREASE, AWAY, STEP, EASE = 2, 27, 0.22, 3, 5   # degrees; metres; degrees, degrees
LONG = 0.5, 10, 0.005   # degrees, square metres, metres: on a large plate a smaller fold shows, as a line from corner to corner across a whole wall


class Eased(str):
	# the paint of a face in a twisted plate's grid: what is left of the face after a hole is cut keeps it, and with it its limit
	__slots__ = ()


def eased(mesh):
	# A plate whose four measured corners do not lie in one plane, cut into a grid between its own straight edges and shaded as one. Left as two
	# triangles it folds along a line from corner to corner, and the photos show none there. Over CREASE degrees, or AWAY metres at its middle, the
	# corners say more than a twist, and it is left as it is; so is a round part, shaded by its own limit
	if mesh.bend:
		return mesh
	place = {}
	for i, p in enumerate(mesh.points):
		place.setdefault(p, i)
	mesh.faces = [[place[mesh.points[i]] for i in f] for f in mesh.faces]
	folds = {}
	for k, face in enumerate(mesh.faces):
		if len(face) == 4:
			fold, area, off = warp([mesh.points[i] for i in face])
			if shows(fold, area) and off < AWAY and off > (LONG[2] if area > LONG[1] else 0.01):
				folds[k] = fold
	if not folds:
		return mesh
	n, along = math.ceil(max(folds.values()) / STEP) + 1, {}

	def edge(a, b):   # the places on an edge between its ends, one set for both its faces
		if (min(a, b), max(a, b)) not in along:
			p, q = mesh.points[min(a, b)], mesh.points[max(a, b)]
			along[min(a, b), max(a, b)] = mesh.add([[u + (v - u) * i / n for u, v in zip(p, q)] for i in range(1, n)])
		return along[min(a, b), max(a, b)][:: 1 if a < b else -1]

	faces, paints, old = [], [], mesh.faces
	for k in folds:
		a, b, c, d = old[k]
		grid = [[a, *edge(a, b), b]]
		left, right = edge(a, d), edge(b, c)
		for i in range(1, n):
			p, q = mesh.points[left[i - 1]], mesh.points[right[i - 1]]
			grid.append([left[i - 1], *mesh.add([[u + (v - u) * j / n for u, v in zip(p, q)] for j in range(1, n)]), right[i - 1]])
		grid.append([d, *edge(d, c), c])
		for low, high in zip(grid, grid[1:]):
			for i in range(n):
				faces.append([low[i], low[i + 1], high[i + 1], high[i]])
				paints.append(Eased(mesh.paints[k]))
	for k, face in enumerate(old):   # the faces beside it take the places on their shared edges; one not flat is cut as it was without them, or it would fold elsewhere
		if k not in folds:
			corners = [mesh.points[i] for i in face]
			for part in [face] if flat(corners) else [[face[i] for i in t] for t in triangles(corners)]:
				faces.append([c for a, b in zip(part, part[1:] + part[:1]) for c in [a, *(edge(a, b) if (min(a, b), max(a, b)) in along else [])]])
				paints.append(mesh.paints[k])
	mesh.faces, mesh.paints = faces, paints
	return mesh


def flat(corners):
	# whether a face's corners lie within 5 mm of the plane through its middle, square to its area
	n = [sum(a[j] * b[k] - a[k] * b[j] for a, b in zip(corners, corners[1:] + corners[:1])) for j, k in ((1, 2), (2, 0), (0, 1))]
	size = math.sqrt(sum(v * v for v in n)) or 1
	off = [sum(p * v for p, v in zip(c, n)) / size for c in corners]
	return max(off) - min(off) < 0.01


def shows(fold, area):
	# whether a plate this large shows this fold
	return (FOLD if area <= LONG[1] else LONG[0]) < fold < CREASE and area > 1


def warp(corners):
	# of a face with four corners: the larger fold of its two cuts in degrees (180 where one leaves it), its area, and how far a corner stands off its middle plane
	less = lambda a, b: [p - q for p, q in zip(a, b)]
	dot = lambda a, b: sum(p * q for p, q in zip(a, b))
	whole = cross(less(corners[2], corners[0]), less(corners[3], corners[1]))
	size, worst = math.sqrt(dot(whole, whole)), 0
	if size < 1e-9:
		return 180, 0, 0
	for i in (0, 1):
		a, b, c, d = corners[i:] + corners[:i]
		m, n = cross(less(b, a), less(c, a)), cross(less(c, a), less(d, a))
		if min(dot(m, whole), dot(n, whole)) <= 0:
			return 180, size / 2, 0
		worst = max(worst, math.degrees(math.acos(min(1, dot(m, n) / math.sqrt(dot(m, m) * dot(n, n))))))
	return worst, size / 2, abs(dot(less(corners[0], corners[1]), whole) + dot(less(corners[2], corners[3]), whole)) / 4 / size


def laid(entry):
	# a closed body as she has it. `folded` says that the photos show its folds
	mesh = solid(entry)
	return mesh if entry.get("folded") else eased(mesh)


def group(entries, node):
	made = [laid({"node": node, **e}) for e in entries.get("solids", [])]
	made += [panel({"node": node, **e}, e.get("middle")) for e in entries.get("panels", [])]
	return made + [KINDS[e["kind"]]({"node": node, "round": ROUND, **e}) for e in entries.get("fittings", [])]


def weapons(layout):
	import arms
	made = []
	for mount in arms.mounts(layout):
		for part, (points, faces, paints, smooth) in mount["parts"].items():
			node = "hull" if part == "fixed" else f"{mount['name']}_{part}"
			mesh = Mesh(f"{mount['name']}_{part}", node)
			mesh.points, mesh.faces, mesh.bend, mesh.paints = list(points), [list(f) for f in faces], [42 if s else 0 for s in smooth], list(paints)
			made.append(mesh)
	return made


def _reaches(body, outline, normal, depth, lift):
	# whether a body's box and a hole's meet: only those that do are looked at face by face
	hole = [[c + n * by for c, n in zip(p, normal)] for p in outline for by in (lift, -depth)]
	return all(min(p[i] for p in body.points) <= max(p[i] for p in hole) and max(p[i] for p in body.points) >= min(p[i] for p in hole) for i in range(3))


def _squared(recess, entry, outline, normal):
	# a hole with rounded corners through plating `square` metres deep, and a space with square corners behind it, back to the hole's own depth
	dot = lambda a, b: sum(p * q for p, q in zip(a, b))
	along = lambda points, by: [tuple(c + n * (base - by - dot(p, normal)) for c, n in zip(p, normal)) for p in points]
	base, lip, depth = dot([sum(c[i] for c in outline) / len(outline) for i in range(3)], normal), entry["square"], entry["cut"]
	deep = [dot(p, normal) < base - depth + 0.01 for p in recess.points]
	kept = [(f, p) for f, p in zip(recess.faces, recess.paints) if not all(deep[c] for c in f)]
	recess.points = [along([p], lip)[0] if low else p for p, low in zip(recess.points, deep)]
	recess.faces, recess.paints = [f for f, _ in kept], [p for _, p in kept]
	corners = [tuple(c) for c in entry["corners"]]
	turn = [sum(v) for v in zip(*(cross(a, b) for a, b in zip(corners, corners[1:] + corners[:1])))]
	corners = corners if dot(turn, normal) > 0 else corners[::-1]
	near, far = recess.add(along(corners, lip)), recess.add(along(corners, depth))
	recess.face(far, entry["paint"])
	for i in range(len(corners)):
		j = (i + 1) % len(corners)
		out = cross([q - p for p, q in zip(corners[i], corners[j])], normal)
		low = entry.get("floor") and out[1] < -0.8 * math.sqrt(dot(out, out))
		recess.face([near[i], near[j], far[j], far[i]], entry["floor"] if low else entry.get("side", "grey"))
	# the plating's inner face, between each square corner and the round one
	ring = recess.add(along(outline, lip))
	nearest = [min(range(len(corners)), key=lambda k: math.dist(corners[k], c)) for c in outline]
	for i in range(len(outline)):
		j = (i + 1) % len(outline)
		if nearest[i] == nearest[j]:
			recess.face([near[nearest[i]], ring[i], ring[j]], entry.get("side", "grey"))


def parts(layout):
	bodies = [hull(layout), ramp(layout), *deck(layout)] + [laid(e) for e in layout["solids"]]
	made = []
	for name, entries in layout["groups"].items():
		new = group(entries, "island" if name.startswith("island") else "hull")
		holes = {e["name"]: e for e in entries.get("panels", []) if e.get("cut")}
		made += new
		first = len(made)
		for mesh in [m for m in new if m.name in holes]:
			e = holes[mesh.name]
			among = [m for m in new if m.name in e["through"]] if e.get("through") else bodies
			among = [m for m in among if _reaches(m, *mesh.hole, e["cut"], e.get("lift", 0.4))]
			made.append(pierce(among, mesh.name + "_recess", *mesh.hole, e["cut"], lift=e.get("lift", 0.4), paint=e["paint"], side=e.get("side", "grey"), floor=e.get("floor"), node=mesh.node))
			if e.get("square"):
				_squared(made[-1], e, *mesh.hole)
		for mesh in new + made[first:]:
			mesh.group = name   # a name stands for one part within its group
	bent(bodies[0], layout["hull"])
	for mesh in bodies + made:
		if any(isinstance(p, Eased) for p in mesh.paints):
			mesh.bend = [EASE if isinstance(p, Eased) else 0 for p in mesh.paints]
	return bodies + [m for m in made if m.faces] + (weapons(layout) if layout.get("mounts") else [])
