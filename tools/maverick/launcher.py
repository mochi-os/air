# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Maverick's single-rail launcher, the LAU-117 (claude/plans/air-a10.md), from nothing on each run: every
# number comes from launcher.json, the cited sizes and the layout the solved photos measure. Writes the model as glTF
# binary and its points file: true metres in the engine's axes (x forward, y up, z to the right), origin at the centre of
# gravity. One node, `body`: nothing on it moves.
#
# Inside, inches in the frame of the missile it carries, as the photos were solved: station aft of the missile's nose,
# right of the middle, and up from the missile's axis.
#
# The paint is an atlas baked over every face, as ../racks builds its own, whose helpers these are: --draft skips it and
# keeps a material to each finish. --cache DIR keeps the atlas's UVs and bakes there between builds (../cache.py).
# --facts FILE builds from another facts file; --whole keeps the hidden faces, every part a closed solid; --bakes FILE
# keeps the bakes for a look at the paint without Blender.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P launcher.py -- lau117 OUT.glb OUT.json [--draft] [--cache DIR] [--facts FILE] [--whole] [--bakes FILE]
import json, math, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import mathutils
import numpy as np
from bpy_extras import mesh_utils
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import launcher_paint as painting  # noqa: E402
import cache  # noqa: E402
import hidden  # noqa: E402
import islands  # noqa: E402
ARGS = sys.argv[sys.argv.index("--") + 1 :]


def option(name):
	# An option's value (--name VALUE), taken out of ARGS; None if not given
	if name not in ARGS:
		return None
	i = ARGS.index(name)
	value = ARGS[i + 1]
	del ARGS[i : i + 2]
	return value


def plain(entry):
	# An entry with its sources stripped, at every depth: each {"value": ...} its value
	if isinstance(entry, dict):
		return plain(entry["value"]) if "value" in entry else {k: plain(v) for k, v in entry.items() if k not in ("about", "measured", "where", "source", "unit")}
	return entry


FACTS = json.loads(Path(option("--facts") or HERE / "launcher.json").read_text())
KIND = ARGS[0]
SPEC = plain(FACTS[KIND])
LAYOUT = plain(FACTS["layout"][KIND])
INCH = 0.0254
FINISHES = painting.finishes(LAYOUT)
CG = (LAYOUT["gravity"][0], 0.0, LAYOUT["gravity"][1])
MATERIALS = {}


def place(station, right, up):
	# Blender's axes (metres, from the centre of gravity) of a place in the facts' frame
	return Vector(((CG[0] - station) * INCH, -right * INCH, (up - CG[2]) * INCH))


def exported(v):
	return [round(v.x, 5) + 0.0, round(v.z, 5) + 0.0, round(-v.y, 5) + 0.0]


def material(name):
	# A finish's material, in its own colour; bare metals with their sheen
	if name not in MATERIALS:
		m = bpy.data.materials.new(name)
		m.use_nodes = True
		colour = tuple(painting.linear(LAYOUT["finishes"][name])) + (1,)
		principled = m.node_tree.nodes["Principled BSDF"]
		principled.inputs["Base Color"].default_value = colour
		m.diffuse_color = colour
		principled.inputs["Roughness"].default_value, principled.inputs["Metallic"].default_value = LAYOUT["finishes"]["shine"][name]
		MATERIALS[name] = m
	return MATERIALS[name]


def node(name, pieces, crease=30):
	# An object of closed pieces, each (vertices, faces, finish), shaded smooth but across edges whose faces turn
	# `crease` degrees or more. Pieces are never welded to each other
	vertices, faces, finishes = [], [], []
	for v, f, finish in pieces:
		faces += [tuple(len(vertices) + i for i in face) for face in f]
		finishes += [finish] * len(f)
		vertices += v
	data = bpy.data.meshes.new(name)
	data.from_pydata(vertices, [], faces)
	names = sorted(set(finishes))
	for n in names:
		data.materials.append(material(n))
	for polygon, n in zip(data.polygons, finishes):
		polygon.material_index = names.index(n)
	bm = bmesh.new()
	bm.from_mesh(data)
	bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
	for island in hidden.pieces(bm):
		# each closed piece's faces outward, by its own signed volume
		if any(len(e.link_faces) != 2 for f in island for e in f.edges):
			raise ValueError(f"{name}: a piece near {[round(c / INCH, 2) for c in island[0].calc_center_median()]} in is not closed")
		volume = sum(a.co.dot(b.co.cross(c.co)) for f in island for a, b, c in ((f.verts[0], f.verts[i], f.verts[i + 1]) for i in range(1, len(f.verts) - 1)))
		if volume < 0:
			bmesh.ops.reverse_faces(bm, faces=island)
	bm.to_mesh(data)
	bm.free()
	if data.validate(verbose=True):
		raise ValueError(f"{name}: its mesh holds faces Blender would delete")
	data.shade_smooth()
	data.set_sharp_from_angle(angle=math.radians(crease))
	obj = bpy.data.objects.new(name, data)
	bpy.context.scene.collection.objects.link(obj)
	return obj


def monotone(knots):
	# A line through (station, value) knots on a monotone cubic (Fritsch-Carlson): no overshoot between knots, held level
	# past its ends
	xs, ys = [float(k[0]) for k in knots], [float(k[1]) for k in knots]
	n = len(xs)
	slopes = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
	tangents = [slopes[0]] + [0.0 if slopes[i - 1] * slopes[i] <= 0 else (slopes[i - 1] + slopes[i]) / 2 for i in range(1, n - 1)] + [slopes[-1]]
	for i, d in enumerate(slopes):
		if d == 0:
			tangents[i] = tangents[i + 1] = 0.0
			continue
		a, b = tangents[i] / d, tangents[i + 1] / d
		h = math.hypot(a, b)
		if h > 3:
			tangents[i], tangents[i + 1] = 3 * a / h * d, 3 * b / h * d

	def at(x):
		if x <= xs[0]:
			return ys[0]
		if x >= xs[-1]:
			return ys[-1]
		i = max(j for j in range(n - 1) if xs[j] <= x)
		h = xs[i + 1] - xs[i]
		t = (x - xs[i]) / h
		return ((2 * t ** 3 - 3 * t ** 2 + 1) * ys[i] + (t ** 3 - 2 * t ** 2 + t) * h * tangents[i]
			+ (-2 * t ** 3 + 3 * t ** 2) * ys[i + 1] + (t ** 3 - t ** 2) * h * tangents[i + 1])
	return at


def lofted(rings):
	# A closed skin through rings of (station, its loop of (right, up) points, as many in each)
	n, m = len(rings[0][1]), len(rings)
	if any(len(r) != n for _, r in rings):
		raise ValueError(f"rings of {sorted({len(r) for _, r in rings})} points")
	vertices = [place(s, *q) for s, ring in rings for q in ring]
	return vertices, [tuple(range(n)), tuple(range((m - 1) * n, m * n))] + [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)]


def whole(half):
	# A whole section from its right half, top to bottom, neither end on the middle
	return [tuple(p) for p in half] + [(-x, z) for x, z in reversed(half)]


def drawn(outline, amount):
	# A convex outline drawn in by `amount`, its corners where the moved edges meet
	n = len(outline)
	middle = Vector((sum(p[0] for p in outline) / n, sum(p[1] for p in outline) / n))
	lines = []
	for i in range(n):
		a, b = Vector(outline[i]), Vector(outline[(i + 1) % n])
		normal = Vector((-(b - a).y, (b - a).x)).normalized()
		if normal.dot(middle - a) < 0:
			normal = -normal
		lines.append((a + normal * amount, b - a))
	out = []
	for i in range(n):
		(p, d), (q, e) = lines[i - 1], lines[i]
		t = ((q - p).x * e.y - (q - p).y * e.x) / (d.x * e.y - d.y * e.x)
		out.append(tuple(p + d * t))
	return out


def prism(outline, spot, low, high, bevel=0.0):
	# A closed prism: `spot` gives the place of an outline's point at a height, from `low` to `high`, the high end's edge
	# taken off by `bevel`
	n = len(outline)
	rings = [[spot(*p, low) for p in outline]]
	if bevel:
		rings += [[spot(*p, high - math.copysign(bevel, high - low)) for p in outline], [spot(*p, high) for p in drawn(outline, bevel)]]
	else:
		rings.append([spot(*p, high) for p in outline])
	m = len(rings)
	return [v for ring in rings for v in ring], [tuple(range(n)), tuple(range((m - 1) * n, m * n))] + [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(m - 1) for i in range(n)]


def sideways(side):
	# an outline of (station, up) standing out from the middle, to the right (1) or left (-1)
	return lambda s, z, out: place(s, side * out, z)


def level(s, y, z):
	# an outline of (station, right) standing up
	return place(s, y, z)


def turned(centre, axis, path, sides=20):
	# A body of revolution about `axis` from `centre` (Blender's axes), along a path of (inches along, radius)
	axis = axis.normalized()
	side = axis.orthogonal().normalized()
	other = axis.cross(side)
	vertices = [centre + (axis * h + (side * math.cos(2 * math.pi * i / sides) + other * math.sin(2 * math.pi * i / sides)) * r) * INCH for h, r in path for i in range(sides)]
	n, k = sides, len(path)
	return vertices, [tuple(range(n)), tuple(range((k - 1) * n, k * n))] + [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(k - 1) for i in range(n)]


def circle(centre, radius, sides):
	return [(centre[0] + radius * math.cos(2 * math.pi * i / sides), centre[1] + radius * math.sin(2 * math.pi * i / sides)) for i in range(sides)]


def arc(centre, radius, start, end, steps=5):
	return [(centre[0] + radius * math.cos(math.radians(start + (end - start) * i / steps)), centre[1] + radius * math.sin(math.radians(start + (end - start) * i / steps))) for i in range(steps + 1)]


def rounded(corners, radius, steps=4):
	# An outline with its corners rounded, a radius to each or one for all
	out, n = [], len(corners)
	for i, p in enumerate(corners):
		r = radius[i] if isinstance(radius, list) else radius
		a, b, c = Vector(corners[i - 1]), Vector(p), Vector(corners[(i + 1) % n])
		if not r:
			out.append(tuple(b))
			continue
		u, w = (a - b).normalized(), (c - b).normalized()
		half = u.angle(w) / 2
		reach = r / math.tan(half)
		centre = b + (u + w).normalized() * (r / math.sin(half))
		p0, p1 = b + u * reach - centre, b + w * reach - centre
		sweep = p0.angle_signed(p1)
		for k in range(steps + 1):
			t = -sweep * k / steps
			out.append((centre.x + p0.x * math.cos(t) - p0.y * math.sin(t), centre.y + p0.x * math.sin(t) + p0.y * math.cos(t)))
	return out


def spaced(start, end, step, *more):
	# Evenly spaced stations and those named
	count = max(1, math.ceil((end - start) / step))
	out = sorted({round(start + (end - start) * i / count, 4) for i in range(count + 1)} | {round(s, 4) for s in more if start <= s <= end})
	return [s for i, s in enumerate(out) if i == 0 or s - out[i - 1] > 1e-3]


def nose():
	# The cap ahead of the rail: a rounded prow, its top falling to it
	n = LAYOUT["nose"]
	wide, top, foot = (monotone(n[k]) for k in ("wide", "top", "foot"))
	tip = n["wide"][0][0]
	rings = []
	for s in [tip + d for d in (0, 0.03, 0.08, 0.16, 0.28, 0.45, 0.7, 1.0, 1.4)] + spaced(tip + 1.9, LAYOUT["seams"][0], 0.6):
		w, z, b = wide(s), top(s), foot(s)
		r = min(n["edge"], 0.45 * w, 0.3 * (z - b))
		rings.append((s, whole([(w - r, z), (w - 0.3 * r, z - 0.3 * r), (w, z - r), (w, b + r), (w - 0.3 * r, b + 0.3 * r), (w - r, b)])))
	return [lofted(rings) + ("paint",)]


def web():
	# The box beam behind it, up to the after box, let in under both shoulders where their bolts stand
	w = LAYOUT["web"]
	start, end = LAYOUT["seams"][0], LAYOUT["box"]["front"] + 0.3
	step = w["step"]
	rings = []
	cuts = [start, step, step + 0.05, end]
	for a, b in w["recesses"]:
		cuts += [a, a + 0.04, a + 0.2, a + 0.5, a + w["corner"], b - w["corner"], b - 0.5, b - 0.2, b - 0.04, b]
	for s in spaced(start, end, 6.0, *cuts):
		top = w["top"][0] if s <= step else w["top"][1]
		half, low, high, deep = w["half"], w["recess"][0], w["recess"][1], 0.0
		for a, b in w["recesses"]:
			if a < s < b:
				deep, c = w["deep"], w["corner"]
				near = min(s - a, b - s)
				if near < c:
					low = low + c - math.sqrt(c ** 2 - (c - near) ** 2)
		r = w["edge"]
		rings.append((s, whole([(half - r, top), (half, top - r), (half, min(high, top - r) - 0.001), (half - deep, min(high, top - r) - 0.03), (half - deep, low), (half, low - 0.05), (half, w["foot"]), (w["neck"], w["foot"] - 0.06), (w["neck"], w["foot"] - 0.4)])))
	return [lofted(rings) + ("paint",)]


def shoulder(spec):
	# One lug fitting: an arched shelf across the beam, which the pylon's sway braces bear on, thin at its edges; its ends
	# as the facts draw them in
	shape = LAYOUT["arch"]
	wide, crown, edge = (monotone(spec[k]) for k in ("wide", "crown", "edge"))
	start, end = spec["wide"][0][0], spec["wide"][-1][0]
	rings = []
	for s in spaced(start, end, 1.0, *[k[0] for k in spec["wide"]], *[k[0] for k in spec["crown"]]):
		w, c, e = wide(s), crown(s), edge(s)
		thick = shape["lip"] * min(1.0, w / 3)
		half = [(t * w, e + (c - e) * (1 - fall)) for t, fall in shape["fall"]]
		inner = min(shape["web"], 0.6 * w)
		half += [(w, e - thick * 0.6), (w - 0.08, e - thick), (w - 0.3 * (w - inner), e - thick), (inner, e - thick + shape["rise"] * min(1.0, max(0.0, (w - inner) / 3))), (inner, shape["foot"]), (inner * 0.3, shape["foot"])]
		rings.append((s, whole(half)))
	return [lofted(rings) + ("paint",)]


def box():
	# The after box, its lower corners turned in to the rail's web
	b = LAYOUT["box"]
	r = b["edge"]
	half = [(b["half"][0] - r + r * math.sin(math.radians(a)), b["top"] - r + r * math.cos(math.radians(a))) for a in (0, 22.5, 45, 67.5, 90)]
	half += [(b["half"][1], b["turn"]), (b["half"][1] - 0.12, b["turn"] - 0.12), (b["neck"], b["turn"] - 0.2), (b["neck"], b["foot"])]
	return [lofted([(s, whole(half)) for s in (b["front"], b["front"] + 0.02, (b["front"] + LAYOUT["seams"][1]) / 2, LAYOUT["seams"][1])]) + ("paint",)]


def tail():
	# The cap behind it: the box's section eased into one whose top rolls over to its sides in a quarter ellipse, drawn in
	# to a rounded after face
	t, b = LAYOUT["tail"], LAYOUT["box"]
	wide, middle, edge = (monotone(t[k]) for k in ("wide", "middle", "edge"))
	start, end = LAYOUT["seams"][1], t["wide"][-1][0]
	r, turns = b["edge"], (0, 22.5, 45, 67.5, 90)
	rings = []
	for s in spaced(start, end - 1.2, 0.35, t["skirt"], t["skirt"] + 0.05) + [end - d for d in (1.0, 0.8, 0.6, 0.42, 0.28, 0.17, 0.09, 0.03, 0.0)]:
		w, c, e = wide(s), middle(s), edge(s)
		square = [(x * (w - r), c) for x in (0.25, 0.5, 0.75)] + [(w - r + r * math.sin(math.radians(a)), c - r + r * math.cos(math.radians(a))) for a in turns]
		rolled = [(w * math.sin(a), e + (c - e) * math.cos(a)) for a in (math.radians(k) for k in (11, 23, 35, 47, 58, 69, 80, 90))]
		k = min(1.0, (s - start) / t["ease"])
		k = k * k * (3 - 2 * k)
		full = min(1.0, max(0.0, (s - t["skirt"]) / 0.05))      # behind the skirt's edge its sides run straight down
		low = b["turn"] + full * (t["foot"] - b["turn"])
		neck = b["neck"] + full * (w - 0.1 - b["neck"])
		half = [(x + (u - x) * k, z + (v - z) * k) for (x, z), (u, v) in zip(square, rolled)] + [(w, low), (w - min(0.12, 0.3 * w), low - 0.12), (min(neck, w - 0.13 * min(1, w)), low - 0.2), (min(neck, w - 0.13 * min(1, w)), t["foot"] - 0.22)]
		rings.append((s, whole(half)))
	return [lofted(rings) + ("paint",)]


def rail():
	# The rail the missile's shoes hook over: a bar to each side with the slot its saddles run in between, narrower behind
	# the stop
	out = []
	for side in (1, -1):
		for part in LAYOUT["rail"]["bars"]:
			(a, b), (x0, x1), (z0, z1) = part["stations"], part["right"], part["up"]
			slant = part.get("slant", 0.0)
			ring = [(side * x0, z0), (side * (x1 - 0.05), z0), (side * x1, z0 + 0.05), (side * x1, z1 - 0.05), (side * (x1 - 0.05), z1), (side * x0, z1)]
			out.append(lofted([(a, [(x0 * side + (x - x0 * side) * (1 - slant), z) for x, z in ring]), (a + 0.6, ring), (b, ring)]) + (part["finish"],))
		(a, b), (x0, x1), (z0, z1) = (LAYOUT["rail"]["stop"][k] for k in ("stations", "right", "up"))
		out.append(prism([(a, z0), (b, z0), (b, z0 + 0.6 * (z1 - z0)), (a + 0.2, z1), (a, z1)], sideways(side), x0, x1, 0.06) + ("metal",))
	return out


def bolts():
	# The shoulders' bolts, a washer under each, and every screw head on the sides
	b, out = LAYOUT["bolts"], []
	for side in (1, -1):
		way = Vector((0, -side, 0))
		seat = LAYOUT["web"]["half"] - LAYOUT["web"]["deep"]
		for s in b["stations"]:
			foot = place(s, side * (seat - 0.05), b["up"])
			out.append(turned(foot, way, [(0, b["washer"]), (0.14, b["washer"]), (0.2, b["washer"] - 0.06)], 16) + ("paint",))
			out.append(turned(foot, way, [(0.1, b["head"]), (b["long"] - 0.06, b["head"]), (b["long"], b["head"] - 0.06)], 12) + ("metal",))
		for row in LAYOUT["screws"]:
			for s, z in row["places"]:
				out.append(turned(place(s, side * (row["right"] - 0.05), z), way, [(0, row["radius"]), (0.08, row["radius"]), (0.13, row["radius"] * 0.7)], 14) + (row.get("finish", "metal"),))
	return out


def bracket():
	# The ground equipment's bracket on each side between the shoulders
	k, out = LAYOUT["bracket"], []
	for side in (1, -1):
		at = sideways(side)
		out.append(prism([tuple(p) for p in k["plate"]], at, k["right"][0], k["right"][1], 0.05) + ("paint",))
		(a, b), (z0, z1) = k["block"]
		out.append(prism([(a, z0), (b, z0), (b, z1), (a, z1)], at, LAYOUT["web"]["half"] - 0.1, k["right"][0] + 0.05) + ("paint",))
		for s, z in k["holes"]:
			out.append(prism(circle((s, z), k["hole"], 14), at, k["right"][1] - 0.05, k["right"][1] + 0.012) + ("dark",))
	return out


def crown():
	# What stands on the top: the restraint's plate between the shoulders, the pylon's connectors behind them
	out = []
	for p in LAYOUT["plates"]:
		(a, b), w, (z0, z1) = p["stations"], p["half"], p["up"]
		out.append(prism(rounded([(a, -w), (b, -w), (b, w), (a, w)], p["corner"]), level, z0, z1, 0.05) + (p["finish"],))
		for s, y in p.get("screws", []):
			out.append(turned(place(s, y, z1 - 0.03), Vector((0, 0, 1)), [(0, 0.2), (0.07, 0.2), (0.12, 0.13)], 12) + ("metal",))
	for c in LAYOUT["sockets"]:
		s, r, z0, z1 = c["station"], c["radius"], c["up"][0], c["up"][1]
		h = z1 - z0
		out.append(turned(place(s, 0, z0), Vector((0, 0, 1)), [(0, r), (h - 0.05, r), (h, r - 0.05), (h, r - 0.16), (min(h * 0.4, c["floor"] - z0 - 0.05), r - 0.17)], 24) + ("metal",))
		out.append(turned(place(s, 0, z0), Vector((0, 0, 1)), [(h * 0.2, r - 0.14), (c["floor"] - z0, r - 0.14)], 24) + ("dark",))
	return out


def umbilical():
	# The umbilical's housing under the tail, the collar and plug it pushes into the missile and its knob
	u, out = LAYOUT["umbilical"], []
	w, (z0, z1), (a, b) = u["half"], u["up"], u["stations"]
	half = arc((w - u["corner"], z0 + u["corner"]), u["corner"], 0, -90, 6)
	section = whole([(w - 0.1, z1), (w, z1 - 0.1)] + half)
	inner = whole([(0.94 * (w - 0.1), z1), (0.94 * w, z1 - 0.1)] + [(0.94 * x, z + 0.1) for x, z in half])
	out.append(lofted([(a, inner), (a + 0.12, section), (b - u["cap"], section)]) + ("housing",))
	out.append(lofted([(b - u["cap"], section), (b - 0.12, section), (b, inner)]) + ("paint",))
	for path, finish in ((u["collar"], "metal"), (u["plug"], "dark"), (u["shell"], "black")):
		out.append(turned(place(path[0][0], 0, u["axis"]), Vector((-1, 0, 0)), [(s - path[0][0], r) for s, r in path], 28) + (finish,))
	k = u["knob"]
	out.append(turned(place(b - 0.05, k["right"], k["up"]), Vector((-1, 0, 0)), [(0, 0.24), (0.45, 0.24), (0.46, 0.4), (0.62, 0.42), (0.72, 0.34)], 16) + ("white",))
	for side in (1, -1):
		out.append(turned(place(u["socket"][0], side * (w - 0.05), u["socket"][1]), Vector((0, -side, 0)), [(0, 0.27), (0.1, 0.27), (0.13, 0.23)], 16) + ("metal",))
		out.append(prism(rounded([(u["socket"][0] - 0.11, u["socket"][1] - 0.11), (u["socket"][0] + 0.11, u["socket"][1] - 0.11), (u["socket"][0] + 0.11, u["socket"][1] + 0.11), (u["socket"][0] - 0.11, u["socket"][1] + 0.11)], 0.01, 1), sideways(side), w, w + 0.095) + ("dark",))
	return out


def lug(station):
	# A suspension lug of the 2,000 lb class, as ../racks and ../bombs build it from the drawing: what three outlines leave
	# of a solid; its base is level with the crown
	spec, foot = SPEC["lug"], LAYOUT["mount"][1]
	base, height, eye, under, corner, bail = spec["width"] / 2, spec["height"], spec["eye"] / 2, spec["crossbar"], spec["corner"], spec["blade"] / 2
	draft = math.tan(math.radians(spec["draft"]))
	flare = 1 / math.tan(math.radians(spec["flare"]))
	below = -0.35
	top = height - 0.005 - bail   # the crown's centre
	kink = height - spec["shoulder"]   # where the drafted bail turns out to the flare
	wide = bail + draft * (top - kink) + flare * kink   # the flare, level with the crown

	def solid(outline, ends, spot):
		vertices = [spot(e, p, q) for e in ends for p, q in outline]
		n = len(outline)
		return vertices, [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]

	reach = base + 0.3
	front = [(-base, below)] + arc((corner - base, height - corner), corner, 180, 90, 10) + arc((base - corner, height - corner), corner, 90, 0, 10)
	front += [(base, below), (eye, below), (eye, under), (-eye, under), (-eye, below)]
	rise = [below, kink, top]
	side = [(wide - flare * z if z < kink else bail + draft * (top - z), z) for z in rise] + arc((0.0, top), bail, 0, 180, 24)[1:-1]
	side += [(-a, z) for a, z in reversed(side[: len(rise)])]
	solids = [
		solid(front, (station - reach, station + reach), lambda s, a, z: place(s, a, foot + z)),
		solid(side, (-reach, reach), lambda a, s, z: place(station + s, a, foot + z)),
		solid(circle((0, 0), base - 0.002, 48), (-0.25, height + 0.3), lambda z, a, s: place(station + s, a, foot + z)),
	]
	objects = []
	for i, (vertices, faces) in enumerate(solids):
		data = bpy.data.meshes.new(f"outline{i}")
		data.from_pydata(vertices, [], faces)
		bm = bmesh.new()
		bm.from_mesh(data)
		bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
		bm.to_mesh(data)
		bm.free()
		objects.append(bpy.data.objects.new(f"outline{i}", data))
		bpy.context.scene.collection.objects.link(objects[-1])
	for other in objects[1:]:
		cut = objects[0].modifiers.new("cut", "BOOLEAN")
		cut.operation, cut.solver, cut.object = "INTERSECT", "EXACT", other
	made = objects[0].evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
	vertices, faces = [v.co.copy() for v in made.vertices], [tuple(f.vertices) for f in made.polygons]
	for o in objects:
		data = o.data
		bpy.data.objects.remove(o)
		bpy.data.meshes.remove(data)
	return vertices, faces, "lug"


# The least gap between the atlas's islands and the least width of one, texels
GAP, LEAST = 4, 3
# How much finer than the rest a finish's islands are laid
DENSITY = {"metal": 0.8, "lug": 0.8, "dark": 0.5, "black": 0.5}


def packed(parts, size):
	# The islands packed GAP texels apart, those that lie over themselves laid out first, and those thinner than LEAST
	# stretched across to it; the packing sets the scale, so until none is
	for _ in range(20):
		bpy.ops.object.mode_set(mode="EDIT")
		bpy.ops.mesh.select_all(action="SELECT")
		bpy.ops.uv.select_all(action="SELECT")
		bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", margin_method="FRACTION", margin=GAP / size, shape_method="AABB")
		bpy.ops.object.mode_set(mode="OBJECT")
		if not sum(islands.unfolded(o, 1 / size) + stretched(o, LEAST / size) for o in parts):
			return
	raise ValueError(f"islands of the atlas still lying over themselves, or under {LEAST} texels across")


def stretched(o, least):
	# Stretches each of a part's islands that is thinner than `least` straight across, a little past it for the next
	# packing's scale; how many it did
	layer = o.data.uv_layers.active.data
	count = 0
	for island in mesh_utils.mesh_linked_uv_islands(o.data):
		loops = [i for p in island for i in o.data.polygons[p].loop_indices]
		spots = [layer[i].uv.copy() for i in loops]
		hull = [spots[i] for i in mathutils.geometry.convex_hull_2d(spots)]
		thin, across = math.inf, None
		for a, b in zip(hull, hull[1:] + hull[:1]):
			if (b - a).length < 1e-9:
				continue
			way = (b - a).orthogonal().normalized()
			reach = [way.dot(c) for c in hull]
			if max(reach) - min(reach) < thin:
				thin, across, low = max(reach) - min(reach), way, min(reach)
		if thin >= least or across is None:
			continue
		if thin < 1e-9:
			raise ValueError(f"{o.name}: an island of no width")
		for i, spot in zip(loops, spots):
			layer[i].uv = spot + across * (across.dot(spot) - low) * (least * 1.1 / thin - 1)
		count += 1
	return count


# The sharpest point an island ends in, degrees
POINT = 12


def pointed(o):
	# Widens each of a part's islands that ends in a sharper point, across its longest side: along a sharper one no texel's
	# middle lies on the island for further than the gap to the next, whose margin would run under its tip
	layer = o.data.uv_layers.active.data
	for island in mesh_utils.mesh_linked_uv_islands(o.data):
		loops = [i for p in island for i in o.data.polygons[p].loop_indices]
		spots = [layer[i].uv.copy() for i in loops]
		hull = [spots[i] for i in mathutils.geometry.convex_hull_2d(spots)]
		sides = [b - a for a, b in zip(hull, hull[1:] + hull[:1])]
		point = min((math.pi - abs(a.angle_signed(b)) for a, b in zip(sides, sides[1:] + sides[:1]) if a.length > 1e-9 and b.length > 1e-9), default=math.pi)
		if not 1e-6 < point < math.radians(POINT):
			continue
		across = max(sides, key=lambda side: side.length).orthogonal().normalized()
		for i, spot in zip(loops, spots):
			layer[i].uv = spot + across * across.dot(spot) * (math.tan(math.radians(POINT)) / math.tan(point) - 1)


def unwrap(parts, size):
	# Unique UVs: every face projected flat by its direction, every island brought to one texel, then to its finish's own
	# (DENSITY), and packed for an atlas `size` texels across
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	bpy.context.view_layer.objects.active = parts[0]
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.002, scale_to_bounds=False)
	bpy.ops.uv.select_all(action="SELECT")
	bpy.ops.uv.average_islands_scale()
	bpy.ops.object.mode_set(mode="OBJECT")
	for o in parts:
		layer = o.data.uv_layers.active.data
		for polygon in o.data.polygons:
			scale = DENSITY.get(o.data.materials[polygon.material_index].name, 1.0)
			if scale != 1.0:
				for i in polygon.loop_indices:
					layer[i].uv = layer[i].uv * scale
		pointed(o)
	packed(parts, size)


# How far each island's edge is spread past it, texels
MARGIN = 16


def baked(kind, size, emit=None, **options):
	# One bake into a float image the size of the atlas, as an array (rows from the atlas's bottom, float32). emit: per
	# material, a function making the shader whose emission is baked
	image = bpy.data.images.new(kind, size, size, alpha=False, float_buffer=True)
	image.colorspace_settings.name = "Non-Color"
	temporary = []
	for m in MATERIALS.values():
		nodes, links = m.node_tree.nodes, m.node_tree.links
		target = nodes.new("ShaderNodeTexImage")
		target.image = image
		nodes.active = target
		temporary.append(target)
		if emit:
			emission = nodes.new("ShaderNodeEmission")
			links.new(emit(m, nodes), emission.inputs["Color"])
			links.new(emission.outputs["Emission"], nodes["Material Output"].inputs["Surface"])
			temporary.append(emission)
	bpy.ops.object.bake(type="EMIT" if emit else kind, use_clear=True, margin=0, **options)
	pixels = np.empty(len(image.pixels), np.float32)
	image.pixels.foreach_get(pixels)
	pixels = pixels.reshape(size, size, 4)
	for m in MATERIALS.values():
		nodes = m.node_tree.nodes
		for n in [n for n in nodes if n in temporary or n.name.startswith(("Value", "Geometry", "Object Info"))]:
			nodes.remove(n)
		m.node_tree.links.new(nodes["Principled BSDF"].outputs["BSDF"], nodes["Material Output"].inputs["Surface"])
	bpy.data.images.remove(image)
	return pixels


def spread(covered):
	# Which texel each of the atlas takes its bakes from: its own where a face reaches, for MARGIN texels round an island
	# the nearest of the island's, and further out none (-1)
	size = len(covered)
	source = np.where(covered, np.arange(size * size).reshape(size, size), -1)
	for _ in range(MARGIN):
		wide = np.pad(source, 1, constant_values=-1)
		for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
			source = np.where(source < 0, wide[1 + dy : 1 + dy + size, 1 + dx : 1 + dx + size], source)
	return source


def bakes(parts, size):
	# The atlas's UVs (unwrap()) and Cycles' bakes on them (rows from the atlas's bottom): the ambient occlusion, the
	# normals in the model's axes, each texel's place, and its finish (its place in FINISHES, from 1)
	unwrap(parts, size)
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = 256   # fewer leave the occlusion rippling, which shows on a flat side in the shade
	scene.world = scene.world or bpy.data.worlds.new("world")
	scene.world.light_settings.distance = 4 * INCH
	shade = baked("AO", size)[..., 0]
	normal = baked("NORMAL", size, normal_space="OBJECT")[..., :3]
	scene.cycles.samples = 1

	def index(m, nodes):
		number = nodes.new("ShaderNodeValue")
		number.outputs[0].default_value = FINISHES.index(m.name) + 1
		return number.outputs[0]

	finish = baked("finish", size, emit=index)[..., 0]
	where = baked("where", size, emit=lambda m, nodes: nodes.new("ShaderNodeNewGeometry").outputs["Position"])[..., :3]
	source = spread(finish > 0.5)

	def taken(texels):
		out = texels.reshape(size * size, -1)[source].reshape(texels.shape)
		out[source < 0] = 0
		return out

	return {name: taken(texels) for name, texels in (("shade", shade), ("normal", normal), ("finish", finish), ("where", where))}


def atlas(folder=None, keep=None):
	# The atlas: unique UVs, the bakes, then launcher_paint.py's colour and surface over them. With a cache folder, the UVs and bakes
	# come from there when a build has seen everything they come from (../cache.py); with `keep`, the bakes are saved there
	size = LAYOUT["atlas"]
	parts = sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name)
	key = cache.Key(KIND)
	key.meshes(parts)
	key.add([size, GAP, LEAST, MARGIN, POINT], DENSITY, FINISHES)
	key.code(bakes, baked, spread, unwrap, packed, stretched, pointed, islands.unfolded, islands.flat_faces, islands.folded, islands.astray)
	made = cache.fetch(folder, KIND, key, parts, lambda: bakes(parts, size))
	where, normal = made["where"].astype(np.float64), made["normal"].astype(np.float64) * 2 - 1
	finish = np.rint(made["finish"]).astype(int)
	steps = []
	for a, b in ((where[:, 1:], where[:, :-1]), (where[1:], where[:-1])):
		d = np.linalg.norm(a - b, axis=-1)
		steps.append(d[(d > 0) & (d < 0.01)])
	texel = float(np.median(np.concatenate(steps))) / INCH   # the atlas's usual texel on the model, inches
	print(f"{KIND}: {(finish > 0).mean():.0%} of the atlas covered, its texel {texel:.4f} in ({texel * 25.4:.2f} mm)")
	if keep:   # the bakes kept for a look at the paint without Blender
		np.savez_compressed(keep, shade=made["shade"], where=where, normal=normal, finish=finish, texel=texel, centre=CG)
	out, surface = painting.colour(LAYOUT, CG, finish, made["shade"].astype(np.float64), where, normal, texel)
	folder = Path(tempfile.mkdtemp())
	images = {}
	for name, texels in (("paint", painting.encoded(out)), ("surface", surface)):
		painting.Image.fromarray((texels[::-1] * 255 + 0.5).astype(np.uint8)).save(folder / f"{name}.jpg", "JPEG", quality=92, subsampling=0)
		image = images[name] = bpy.data.images.load(str(folder / f"{name}.jpg"))
		image.pack()
		image.name = name
	dressed(parts, images["paint"], images["surface"])


def dressed(parts, colour, surface):
	# Every finish in one material, `paint`, wearing the atlas: its colour, and from the surface's red, green and blue its
	# occlusion, roughness and metalness, each finish its own
	for m in list(MATERIALS.values()):
		m.name += "_plain"
	dress = bpy.data.materials.new("paint")
	dress.use_nodes = True
	nodes, links = dress.node_tree.nodes, dress.node_tree.links
	principled = nodes["Principled BSDF"]
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = colour
	links.new(texture.outputs["Color"], principled.inputs["Base Color"])
	surface.colorspace_settings.name = "Non-Color"
	texture, split = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeSeparateColor")
	texture.image = surface
	links.new(texture.outputs["Color"], split.inputs["Color"])
	links.new(split.outputs["Green"], principled.inputs["Roughness"])
	links.new(split.outputs["Blue"], principled.inputs["Metallic"])
	# the exporter takes the occlusion from a group of this name
	group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
	group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	settings = nodes.new("ShaderNodeGroup")
	settings.node_tree = group
	links.new(split.outputs["Red"], settings.inputs["Occlusion"])
	for o in parts:
		o.data.materials.clear()
		o.data.materials.append(dress)
		o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))
	for m in list(MATERIALS.values()):
		bpy.data.materials.remove(m)


def points():
	# The points file: the frame and the places the engine and the server need. The seat is the hung missile's: where its
	# own `mount` goes, the way it faces and the way its top points
	station, top = LAYOUT["mount"]
	lugs = [station - SPEC["spacing"] / 2, station + SPEC["spacing"] / 2]
	nose, tail = LAYOUT["nose"]["wide"][0][0], LAYOUT["tail"]["wide"][-1][0]
	seat = LAYOUT["seat"]
	out = {
		"length": round((tail - nose) * INCH, 5), "width": round(2 * max(w for _, w in LAYOUT["shoulders"]["forward"]["wide"]) * INCH, 5),
		"nose": exported(place(nose, 0, LAYOUT["nose"]["top"][0][1])), "tail": exported(place(tail, 0, LAYOUT["tail"]["middle"][-1][1])), "gravity": exported(place(*CG)),
		"mount": exported(place(station, 0, top)), "shelves": {k: [exported(place(s, 0, top))[0] for s in (v["wide"][0][0], v["wide"][-1][0])] for k, v in LAYOUT["shoulders"].items()}, "arch": [[round(t * 5.5 * INCH, 5), round(-fall * 1.75 * INCH, 5)] for t, fall in LAYOUT["arch"]["fall"]],
		"lugs": [exported(place(s, 0, top)) for s in lugs],
		"seats": {"centre": {"top": exported(place(seat[0], 0, seat[1])), "forward": [1.0, 0.0, 0.0], "up": [0.0, 1.0, 0.0]}},
	}
	return {"frame": {"origin": {"station": round(CG[0], 4), "height": round(CG[2], 4), "about": "at the centre of gravity; stations are inches aft of the hung missile's nose, heights inches above its axis"}}, "joints": {}, "points": out}


def main():
	folder, keep = option("--cache"), option("--bakes")
	out = [a for a in ARGS[1:] if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	station, half = LAYOUT["mount"][0], SPEC["spacing"] / 2
	pieces = nose() + web() + shoulder(LAYOUT["shoulders"]["forward"]) + shoulder(LAYOUT["shoulders"]["after"]) + box() + tail() + rail() + bolts() + bracket() + crown() + umbilical()
	node("body", pieces + [lug(station - half), lug(station + half)], crease=32)
	if "--whole" not in sys.argv:
		hidden.remove([o for o in bpy.data.objects if o.type == "MESH"], lambda o: None)
	if "--draft" not in sys.argv:
		atlas(folder, keep)
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False)
	Path(out[1]).write_text(json.dumps(points(), indent="\t") + "\n")


if __name__ == "__main__":
	main()
