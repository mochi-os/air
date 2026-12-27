# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Fujian's shape as plain meshes, from facts.json alone and without Blender, so it can be drawn over a photo while it is being
# worked on (look.py). build.py imports it. The kinds of part any plated ship is made of are ../plating.py's; what is here is her own: the hull,
# the deck, her mounts, and which openings go through what.
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE, HERE.parent) if str(p) not in sys.path]
import arms  # noqa: E402
from plating import dipped, KINDS, Knife, Mesh, outward, panel, pierce, posed, solid, triangles  # noqa: E402, F401


def load(path=None):
	return json.loads(Path(path or HERE / "facts.json").read_text())["layout"]


def hull(layout):
	# The main hull: the stations lofted from the transom to the last plain section, and ahead of it her bow and its bulb as one skin, in rows
	# aft from the bulb's tip and, above the bulb's top line, from the stem and the flat front over it. Red below the boot's top, grey above
	h, mesh = layout["hull"], Mesh("hull", bend=14)
	fore, every = h["fore"]["rows"], h["fore"]["every"]
	rows, starts = {}, {}
	for side in (1, -1):
		rows[side] = [mesh.add([(s["x"], y, side * half) for y, half in s["points"]]) for s in h["stations"]]
		for a, b in zip(rows[side][:-1], rows[side][1:-1]):
			mesh.strip(a, b, "grey", flip=side > 0)
		grid = [mesh.add([(x, y, side * half) for x, y, half in row]) for row in fore]
		for i in range(0, len(grid), every):
			grid[i][-1] = rows[side][-1][i // every]
		for low, high in zip(grid, grid[1:]):
			mesh.strip(low[max(0, len(low) - len(high)):], high, "grey", flip=side > 0)
		a, ring = rows[side][-2], [row[-1] for row in grid]
		for i in range(len(a) - 1):
			face = [a[i], a[i + 1], *ring[every * i:every * (i + 1) + 1][::-1]]
			mesh.face(face[::-1] if side > 0 else face, "grey")
		starts[side] = [row[0] for row in grid]
	# the bottom between the two keel rows, and the flat front
	for a, b, c, d in zip(rows[1], rows[1][1:], rows[-1], rows[-1][1:]):
		mesh.face([a[0], c[0], d[0], b[0]], "grey")
	for a, b, c, d in zip(starts[1], starts[1][1:], starts[-1], starts[-1][1:]):
		if mesh.points[b][2] > 0:
			mesh.face([c, d, b, a], "grey")
	# the transom, bowed out aft across the ship: no deeper than its bow at the water, fading below it
	across, bow, first = 12, h.get("bow", 0), h["stations"][0]
	levels = []
	for i, (y, half) in enumerate(first["points"]):
		deep = bow * min(1, max(0, (y - h["keel"] * 0.35) / (2.5 - h["keel"] * 0.35)))
		inner = mesh.add([(first["x"] - deep * (1 - (1 - 2 * k / across) ** 2), y, half * (1 - 2 * k / across)) for k in range(1, across)])
		levels.append([rows[1][0][i], *inner, rows[-1][0][i]])
	for i, (low, high) in enumerate(zip(levels, levels[1:])):
		for k in range(across):
			mesh.face([low[k], high[k], high[k + 1], low[k + 1]], "grey")
	mesh.face(levels[0], "grey")
	return dipped(mesh, h["boot"])


def bent(mesh, layout):
	# The hull with each face's own limit: under the paint edge she has no crease but the transom's foot, and turns fast at the bilge, round the
	# bulb and in the fillet over it. Given once every opening is cut, which adds faces
	top, aft = layout["hull"]["boot"] + 0.01, layout["hull"]["stations"][0]["x"] + 0.01
	wet = [max(mesh.points[i][1] for i in face) < top and max(mesh.points[i][0] for i in face) > aft for face in mesh.faces]
	mesh.bend = [WET if w else mesh.bend for w in wet]


def deck(layout):
	d = layout["deck"]
	top, low = d["height"], d["height"] - d["thickness"]
	mesh = Mesh("flight_deck")
	upper, lower = (mesh.add([(x, y, z) for x, z in d["outline"]]) for y in (top, low))
	mesh.strip(upper + upper[:1], lower + lower[:1], "grey")
	mesh.face(upper[::-1], "deck")
	mesh.face(lower, "grey")
	return outward(mesh)


def kerb(entry):
	# the plank along the deck's edge: lengths laid end to end along a line, each on two rows of feet, with gaps under it. feet: how far apart the
	# pairs stand along it, and the two of a pair
	mesh = Mesh(entry["name"], entry.get("node", "hull"))
	path, half, (low, under, top), (pitch, split) = entry["path"], entry["wide"] / 2, entry["heights"], entry["feet"]
	runs = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:])]
	longs = [math.hypot(*r) for r in runs]
	across = [(-z / n, x / n) for (x, z), n in zip(runs, longs)]

	def body(corners, y0, y1, paint, cap):
		rows = [mesh.add([(x, y, z) for x, z in corners]) for y in (y0, y1)]
		mesh.strip(rows[0] + rows[0][:1], rows[1] + rows[1][:1], paint)
		mesh.face(rows[0][::-1], paint)
		mesh.face(rows[1], cap)

	def edge(i, at, by):
		# a point of the line's run i, `at` along it, moved across by `by`; at the ends of a run it lies on the mitre
		(x, z), (u, v), n = path[i], runs[i], across[i]
		for end, other in ((0, i - 1), (longs[i], i + 1)):
			if at == end and 0 <= other < len(runs):
				m = across[other]
				share = 1 + n[0] * m[0] + n[1] * m[1]
				n = ((n[0] + m[0]) / share, (n[1] + m[1]) / share)
		return x + u * at / longs[i] + n[0] * by, z + v * at / longs[i] + n[1] * by

	for i, long in enumerate(longs):
		count = max(1, math.ceil(long / entry["length"]))
		for k in range(count):
			a = 0 if k == 0 else long * k / count + 0.01
			b = long if k == count - 1 else long * (k + 1) / count - 0.01
			body([edge(i, a, -half), edge(i, b, -half), edge(i, b, half), edge(i, a, half)], under, top, entry["cap"], entry["cap"])
		pairs = max(1, round(long / pitch))
		for k in range(pairs):
			for along in (-split / 2, split / 2):
				at = long * (k + 0.5) / pairs + along
				for side in (-1, 1):
					rows = [edge(i, u, side * w) for u, w in ((at - 0.065, half - 0.12), (at + 0.065, half - 0.12), (at + 0.065, half - 0.02), (at - 0.065, half - 0.02))]
					body(rows if side > 0 else rows[::-1], low, under + 0.005, "black", "black")
	return outward(mesh)


KINDS = {**KINDS, "kerb": kerb}
ROUND = 25   # degrees: the steps up her domes, rafts and screws' hubs, shaded as one curve
WET = 45     # and those of the hull under the paint edge, 32 at the most between two faces, more between two that only meet at a corner


def rooted(entry, middle):
	# a panel whose edges run well into the wall it stands on, since many of the walls lean or curve away from it and their frames showed
	# their backs; a frame seen from inside too (`backed`) has a back of its own
	mesh = panel({"deep": 0.06 if entry["paint"] == "glass" else 0.1, **entry}, middle)
	if entry.get("backed"):
		around = len(mesh.points) // 6   # the panel's front and back edges, then the frame's four, the last its inner foot
		outer, inner = (list(range(k * around, (k + 1) * around)) for k in (2, 5))
		mesh.strip(inner + inner[:1], outer + outer[:1], entry.get("rim", "grey"))
	return mesh


def group(entries):
	made = [solid(entry) for entry in entries["solids"]] + [rooted(entry, None) for entry in entries["panels"]]
	return made + [KINDS[entry["kind"]](dict({"node": "hull", "round": ROUND}, **entry)) for entry in entries["fittings"]]


def weapons(layout):
	# the shared mounts, stood on this ship in her own finishes
	made, own = [], {"grey": "white", "coaming": "deck"}
	for mount in arms.mounts(layout):
		for part, (points, faces, paints, smooth) in mount["parts"].items():
			node = "hull" if part == "fixed" else f"{mount['name']}_{part.split('_', 1)[-1]}"
			mesh = Mesh(f"{mount['name']}_{part}", node)
			drawn = [i for i, f in enumerate(faces) if len(f) > 2]   # the ends of an open strip two points wide are lines, with nothing to draw
			mesh.points, mesh.faces, mesh.bend = list(points), [list(faces[i]) for i in drawn], [42 if smooth[i] else 0 for i in drawn]
			mesh.paints = [own.get(paints[i], paints[i]) for i in drawn]
			made.append(mesh)
	return made


def island(layout):
	entries = layout["island"]
	corners = [c for e in entries["solids"] if e["name"].startswith("island_") for r in e["rings"] for c in r]
	middle = [(min(c[i] for c in corners) + max(c[i] for c in corners)) / 2 for i in range(3)]
	mast = [c for e in entries["solids"] if e["name"] == "mast_drum" for r in e["rings"] for c in r]
	axis = [sum(c[i] for c in mast) / len(mast) for i in range(3)]
	made = [solid({"node": "island", **entry}) for entry in entries["solids"]]
	made += [rooted(entry, axis if entry["name"].startswith("mast_") else middle) for entry in entries["panels"]]
	return made + [KINDS[entry["kind"]]({"round": ROUND, **entry}) for entry in entries["fittings"]]


def parts(layout):
	bodies = [hull(layout), deck(layout)] + [solid(entry) for entry in layout["solids"]]
	made = island(layout)
	walls = {entry["name"] for entry in layout["island"]["solids"] if entry["name"].startswith("island_")}

	def opened(entries, holed, node):
		# the openings a set of panels frames, cut through what they stand on
		holes = {entry["name"]: entry for entry in entries["panels"] if entry.get("cut")}
		for mesh in [m for m in made if m.name in holes]:
			entry = holes[mesh.name]
			made.append(pierce(holed, mesh.name + "_recess", *mesh.hole, entry["cut"], paint=entry["paint"], side=entry.get("side", "grey"), node=node))

	opened(layout["island"], [m for m in made if m.name in walls], "island")
	for entries in layout.get("groups", {}).values():
		made += group(entries)
		opened(entries, bodies, "hull")
	for entry in layout.get("cuts", []):
		# through: the parts it goes into by name, where they are not the hull or the deck
		holed = [m for m in made if m.name in entry["through"]] if "through" in entry else bodies
		made.append(pierce(holed, entry["name"], [tuple(c) for c in entry["outline"]], tuple(entry["out"]), entry["depth"], entry.get("lift", 0.4), entry["paint"], entry["side"], entry.get("lined"), entry.get("floor"), entry.get("node", "hull")))
	bent(bodies[0], layout)
	return bodies + made + (weapons(layout) if "mounts" in layout else [])


