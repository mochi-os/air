# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds one of Air's folding-fin rockets or their launcher pods (claude/plans/
# air-ground.md, Model files) from nothing on each run: every number comes
# from facts.json, the cited sizes and the layout measured on the photos.
# Writes the model as glTF binary and its points file: true metres in the
# engine's axes (x forward, y up toward the pod's lugs, z to the right),
# origin on the axis at the centre of gravity (the pod's with its rockets).
# Stations are inches aft of the rocket's fuze tip, or of the front face of
# the pod's front ring.
#
# A rocket (hydra70, zuni): the fuze, warhead, motor and nozzle, one body of
# revolution (`body`); its fins wrapped round the nozzle, each turning about
# its hinge on the `open` drive (`fin_1` on); and what the firing takes away,
# the Hydra 70's tape round the fins and foil over the nozzle or the Zuni's
# plug in it (`seal`, shown while its `hung` drive is 1: the copy that flies
# hides it). The APKWS (apkws) is the Hydra 70 with a guidance section between
# its warhead and its motor, whose four wings lie folded inside it, each turning
# about its forward end on the `open` drive (`wing_1` on).
#
# A pod (lau61, lau131 and lau68 for the Hydra 70, the second long enough for the
# APKWS too; lau10 for the Zuni): one node, `body`. Its
# skin, bare end rings, bulkheads and tubes are one closed surface, so an empty
# pod is seen through; on it stand the lugs (MS3314, as ../bombs builds them)
# and receptacles in their plates, the safety breaker, the access panel, the
# plates, and on the bulkheads what its layout lists: the LAU-61's and LAU-131's contact arms
# and switches aft, the LAU-10's intervalometer and detent-lift arms forward.
# Its points file lists the tubes in firing order, each with where a loaded
# rocket's origin stands in it, and the same for each other rocket it takes
# (`loads`).
#
# The paint is an atlas (layout.atlas texels a side) baked over every part:
# each finish's colour and what paint.py lays over them, their ambient
# occlusion, roughness and metalness in an image of their own, and a normal
# map of the pod's coating. The painted build wears one material, `paint`;
# --draft skips the atlas and keeps a material to each finish. --cache
# DIR keeps the atlas's UVs and bakes there between builds (../cache.py).
# --facts FILE builds from another facts file; --whole keeps the hidden
# faces, every part a closed solid; --bakes FILE keeps the bakes for a look
# at the paint without Blender.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- KIND OUT.glb OUT.json [--draft] [--cache DIR] [--facts FILE] [--whole] [--bakes FILE]   (KIND: hydra70, apkws, lau61, lau131, lau68, zuni or lau10)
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
import paint as painting  # noqa: E402
import cache  # noqa: E402
import shading  # noqa: E402
import hidden  # noqa: E402
import islands  # noqa: E402
import layout as plan  # noqa: E402
from layout import value  # noqa: E402
ARGS = sys.argv[sys.argv.index("--") + 1 :]


def option(name):
	# An option's value (--name VALUE), taken out of ARGS; None if not given
	if name not in ARGS:
		return None
	i = ARGS.index(name)
	value = ARGS[i + 1]
	del ARGS[i : i + 2]
	return value


FACTS = json.loads(Path(option("--facts") or HERE / "facts.json").read_text())
INCH = 0.0254


KIND = ARGS[0]
SPEC = {"lug": FACTS["lau61"]["lug"], **FACTS[KIND]}   # every pod hangs by the one lug
LAYOUT = plan.of(FACTS, KIND)
POD = "tubes" in LAYOUT
FINISHES = painting.finishes(LAYOUT)
SURFACES = LAYOUT["surfaces"]
NODES, HINGES, JOINTS, MATERIALS = {}, {}, {}, {}


def rocket(name):
	# A rocket's joints' stations, its end, its centre of gravity and its weight
	spec = FACTS[name]
	fuze = value(spec["fuze"]["length"])
	shoulder = fuze + value(spec["warhead"])
	neck = shoulder + value(spec.get("section", 0.0))   # where the motor starts
	tail = neck + value(spec["motor"])
	ahead = value(spec["gravity"] if "gravity" in spec else FACTS["layout"][name]["gravity"])   # cited, or guessed where no source gives it
	return {"fuze": fuze, "shoulder": shoulder, "neck": neck, "tail": tail, "gravity": tail - ahead, "weight": value(spec["weight"])}


ROCKET = rocket(LAYOUT.get("rocket", KIND))   # itself, or the one the pod takes


def tubes():
	# The pod's tubes, by row and from its right to its left: each one's
	# number and its axis's place (inches to the right, inches up). Rows stand
	# `rise` apart, or a tube apart, each tube resting between two of the next
	# row's
	spec = LAYOUT["tubes"]
	pitch, rows = spec["pitch"], spec["rows"]
	out = []
	for i, (count, numbers) in enumerate(zip(rows, spec["numbers"])):
		up = ((len(rows) - 1) / 2 - i) * spec["rise"] if "rise" in spec else ((len(rows) - 1) / 2 - i) * pitch * math.sqrt(3) / 2
		out += [(number, ((count - 1) / 2 - k) * pitch, up) for k, number in enumerate(numbers)]
	return out


def balance():
	# The centre of gravity's station: the rocket's, or the pod's with a
	# rocket in every tube
	if not POD:
		return ROCKET["gravity"]
	empty, count = value(SPEC["weight"]), len(tubes())
	seated = LAYOUT["seated"] + ROCKET["gravity"]
	return (empty * LAYOUT["gravity"]["empty"] + count * ROCKET["weight"] * seated) / (empty + count * ROCKET["weight"])


CG = balance()
SKIN = value(SPEC["diameter"]) / 2
LUGS = [LAYOUT["lug"], LAYOUT["lug"] + value(SPEC["lugs"]["spacing"])] if POD else []


def point(station, off=0.0, roll=0.0):
	# Blender's axes (x forward, y port, z up) from a station, a distance off
	# the axis and a roll (degrees from up, toward the right), inches
	a = math.radians(roll)
	return Vector(((CG - station) * INCH, -off * math.sin(a) * INCH, off * math.cos(a) * INCH))


def local(station, across, up):
	# Blender's axes from a station, inches to the right and inches up
	return Vector(((CG - station) * INCH, -across * INCH, up * INCH))


def outward(roll):
	# The radial at `roll` (Blender's axes)
	a = math.radians(roll)
	return Vector((0, -math.sin(a), math.cos(a)))


def exported(v):
	return [round(v.x, 5) + 0.0, round(v.z, 5) + 0.0, round(-v.y, 5) + 0.0]


def material(name):
	# A finish's material, in its own colour and shine
	if name not in MATERIALS:
		m = bpy.data.materials.new(name)
		m.use_nodes = True
		colour = tuple(painting.linear(LAYOUT["finishes"][name])) + (1,)
		principled = m.node_tree.nodes["Principled BSDF"]
		principled.inputs["Base Color"].default_value = colour
		m.diffuse_color = colour
		principled.inputs["Roughness"].default_value, principled.inputs["Metallic"].default_value = SURFACES[name]
		MATERIALS[name] = m
	return MATERIALS[name]


# How a face is laid out in the atlas (its `wrap` mark): projected flat, or
# unrolled about the body's axis, or about a tube's (TUBE + its place in
# tubes())
FLAT, ROUND, TUBE = 0, 1, 10


def node(name, pieces, crease=30, origin=None):
	# An object of closed pieces, each (vertices, faces, finish, wrap), a
	# finish or wrap for all its faces or a list with each one's, shaded
	# smooth but across edges whose faces turn `crease` degrees or more. Its
	# origin is the body's, or `origin` (Blender's axes, metres), the hinge
	# its joint turns it about. Every node rests unrotated. Pieces are never
	# welded to each other: two plates meeting corner to corner stay two
	origin = origin or Vector()
	vertices, faces, finishes, wraps = [], [], [], []
	for v, f, finish, *wrap in pieces:
		wrap = wrap[0] if wrap else FLAT
		faces += [tuple(len(vertices) + i for i in face) for face in f]
		finishes += finish if isinstance(finish, list) else [finish] * len(f)
		wraps += wrap if isinstance(wrap, list) else [wrap] * len(f)
		vertices += [Vector(x) - origin for x in v]
	if not len(faces) == len(finishes) == len(wraps):
		raise ValueError(f"{name}: {len(faces)} faces, {len(finishes)} finishes, {len(wraps)} wraps")
	data = bpy.data.meshes.new(name)
	data.from_pydata(vertices, [], faces)
	names = sorted(set(finishes))
	for n in names:
		data.materials.append(material(n))
	for polygon, n in zip(data.polygons, finishes):
		polygon.material_index = names.index(n)
	data.attributes.new("wrap", "INT", "FACE").data.foreach_set("value", wraps)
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
	obj.location = origin
	NODES[name], HINGES[name] = obj, origin
	return obj


def monotone(knots):
	# A line through (station, value) knots on a monotone cubic
	# (Fritsch-Carlson): no overshoot between knots, level at each extreme,
	# held level past its ends
	xs = [float(k[0]) for k in knots]
	ys = [float(k[1]) for k in knots]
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


def revolved(path, sides, closed=False):
	# A closed body of revolution along a path of (station, radius, finish),
	# each finish its stretch's to the next point: from the axis to the axis,
	# or, `closed`, a ring whose path comes back to its start. A stretch that
	# runs more along the axis than across it is unrolled in the atlas
	vertices, made = [], []
	for s, r, _ in path:
		if r <= 1e-6:
			made.append([len(vertices)])
			vertices.append(point(s))
		else:
			made.append(list(range(len(vertices), len(vertices) + sides)))
			vertices += [point(s, r, 360 * i / sides) for i in range(sides)]
	faces, finishes, wraps = [], [], []
	n = len(path)
	for k in range(n if closed else n - 1):
		a, b = made[k], made[(k + 1) % n]
		(s, r, finish), (t, q, _) = path[k], path[(k + 1) % n]
		for i in range(sides):
			j = (i + 1) % sides
			if len(a) == 1 and len(b) == 1:
				continue
			faces.append((a[0], b[j], b[i]) if len(a) == 1 else (a[i], a[j], b[0]) if len(b) == 1 else (a[i], a[j], b[j], b[i]))
			finishes.append(finish)
			wraps.append(ROUND if abs(t - s) > abs(q - r) else FLAT)
	return vertices, faces, finishes, wraps


def prism(outline, low, high, bevel=0.0):
	# A closed prism of a plane outline (inches to the right or aft, as the
	# points' own function takes them): low and high answer the outline's
	# points as Vectors at its two ends; with `bevel`, the high end is drawn
	# in by that much, its edge taken off
	n = len(outline)
	rings = [[low(*p) for p in outline]]
	if bevel:
		rings.append([high(*p, -bevel) for p in outline])
		rings.append([high(*p, 0.0) for p in drawn(outline, bevel)])
	else:
		rings.append([high(*p, 0.0) for p in outline])
	vertices = [v for ring in rings for v in ring]
	faces = [tuple(range(n)), tuple(range((len(rings) - 1) * n, len(rings) * n))]
	faces += [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(len(rings) - 1) for i in range(n)]
	return vertices, faces


def drawn(outline, amount):
	# A convex outline drawn in by `amount`, its corners where the moved
	# edges meet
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


def standing(outline, low, high, bevel=0.0):
	# A prism standing on the pod's top line: an outline of (station, inches
	# to the right), from `low` to `high` inches off the axis
	return prism(outline, lambda s, a: local(s, a, low), lambda s, a, d: local(s, a, high + d), bevel)


def mounted(outline, station, way, depth, bevel=0.0, sunk=0.02):
	# A prism standing on a bulkhead at `station`: an outline of (inches to
	# the right, inches up), `depth` inches out of it (`way`: -1 forward, +1
	# aft), its foot `sunk` into it
	return prism(outline, lambda a, u: local(station - way * sunk, a, u), lambda a, u, d: local(station + way * (depth + d), a, u), bevel)


def circle(centre, radius, sides):
	return [(centre[0] + radius * math.cos(2 * math.pi * i / sides), centre[1] + radius * math.sin(2 * math.pi * i / sides)) for i in range(sides)]


def rectangle(centre, wide, tall):
	(x, y), w, h = centre, wide / 2, tall / 2
	return [(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)]


def dome(centre, direction, radius, crown, sides=12):
	# A round-headed rivet from `centre` (Blender's axes), its foot sunk 0.02
	# in under the surface it stands on
	axis = direction.normalized()
	side = axis.orthogonal().normalized()
	other = axis.cross(side)
	rings = [(radius, -0.02), (radius, 0.0), (radius * 0.86, crown * 0.55), (radius * 0.5, crown * 0.9)]
	vertices = [centre + (axis * z + (side * math.cos(2 * math.pi * i / sides) + other * math.sin(2 * math.pi * i / sides)) * r) * INCH for r, z in rings for i in range(sides)]
	n = sides
	vertices.append(centre + axis * crown * INCH)
	top = len(vertices) - 1
	faces = [tuple(range(n))] + [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(3) for i in range(n)]
	return vertices, faces + [(3 * n + i, 3 * n + (i + 1) % n, top) for i in range(n)]


def peg(centre, direction, radius, length, sides=12):
	# A round post from `centre` (Blender's axes) `length` inches along
	# `direction`, `radius` inches round
	axis = direction.normalized()
	side = axis.orthogonal().normalized()
	other = axis.cross(side)
	ring = [side * math.cos(2 * math.pi * i / sides) + other * math.sin(2 * math.pi * i / sides) for i in range(sides)]
	vertices = [centre + axis * z * INCH + v * radius * INCH for z in (0.0, length) for v in ring]
	n = sides
	return vertices, [tuple(reversed(range(n))), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]


def sheet(columns, low, high, bevel=0.0):
	# A closed curved plate lying round the axis: columns of (roll, its fore
	# edge's station, its aft edge's), from `low` to `high` inches off the
	# axis, its outer face's fore edge `bevel` inches behind its inner's. Its
	# outer face is unrolled in the atlas
	vertices = []
	for r, back in ((low, 0.0), (high, bevel)):
		for roll, fore, aft in columns:
			vertices += [point(fore + back, r, roll), point(aft, r, roll)]
	n = len(columns)
	faces, wraps = [], []

	def add(face, wrap):
		faces.append(face)
		wraps.append(wrap)

	for k in range(n - 1):
		a, b = 2 * k, 2 * (k + 1)
		add((a, a + 1, b + 1, b), FLAT)
		add((2 * n + a, 2 * n + a + 1, 2 * n + b + 1, 2 * n + b), ROUND)
		add((a, b, 2 * n + b, 2 * n + a), FLAT)
		add((a + 1, b + 1, 2 * n + b + 1, 2 * n + a + 1), FLAT)
	for k in (0, n - 1):
		add((2 * k, 2 * k + 1, 2 * n + 2 * k + 1, 2 * n + 2 * k), FLAT)
	return vertices, faces, wraps


def columns(station, roll, radius, corner=0.0, step=3.0):
	# A sheet's columns for a rectangle on a body `radius` inches round, its
	# corners rounded
	(s0, s1), (r0, r1) = station, roll
	turn = math.degrees(corner / radius)
	rolls = {r0 + (r1 - r0) * i / math.ceil((r1 - r0) / step) for i in range(math.ceil((r1 - r0) / step) + 1)}
	if corner:
		rolls |= {end + way * turn * (1 - math.cos(math.radians(15 * i))) for end, way in ((r0, 1), (r1, -1)) for i in range(7)}
	out = []
	for r in sorted(rolls):
		if out and r - out[-1][0] < 0.05:
			continue
		away = max(0.0, 1 - min(r - r0, r1 - r) / turn) if corner else 0.0
		inset = corner * (1 - math.sqrt(max(0.0, 1 - away ** 2)))
		out.append((r, s0 + inset, s1 - inset))
	return out


def lug(station):
	# An MS3314 suspension lug, as ../bombs/build.py builds it from the
	# drawing (MS3314B fig 1): what three outlines leave of a solid. Its base
	# shoulder is level with the skin, inside its plate's well
	spec = SPEC["lug"]
	base = value(spec["width"]) / 2
	height = value(spec["height"])
	eye = value(spec["eye"]) / 2
	under = value(spec["crossbar"])
	corner = value(spec["corner"])
	bail = value(spec["blade"]) / 2
	draft = math.tan(math.radians(value(spec["draft"])))
	flare = 1 / math.tan(math.radians(value(spec["flare"])))
	sink = LAYOUT["lugsink"]
	below = -sink - 0.1   # the arch's and the bail's feet, under the circle's, which ends the lug
	crown = height - 0.005 - bail   # the crown's centre
	kink = (base - bail - draft * crown) / (flare - draft)   # where the flare meets the drafted bail

	def arc(across, up, radius, start, end, steps):
		return [(across + radius * math.cos(math.radians(start + (end - start) * i / steps)),
			up + radius * math.sin(math.radians(start + (end - start) * i / steps))) for i in range(steps + 1)]

	def solid(outline, ends, place):
		vertices = [place(e, p, q) for e in ends for p, q in outline]
		n = len(outline)
		return vertices, [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]

	reach = base + 0.3
	front = [(-base, below)] + arc(corner - base, height - corner, corner, 180, 90, 10) + arc(base - corner, height - corner, corner, 90, 0, 10)
	front += [(base, below), (eye, below), (eye, under), (-eye, under), (-eye, below)]
	rise = [below, kink, crown]
	side = [(base - flare * z if z < kink else bail + draft * (crown - z), z) for z in rise] + arc(0.0, crown, bail, 0, 180, 24)[1:-1]
	side += [(-a, z) for a, z in reversed(side[: len(rise)])]
	solids = [
		solid(front, (station - reach, station + reach), lambda s, a, z: local(s, a, SKIN + z)),
		solid(side, (-reach, reach), lambda a, s, z: local(station + s, a, SKIN + z)),
		solid(circle((0, 0), base - 0.002, 48), (-sink, height + 0.3), lambda z, a, s: local(station + s, a, SKIN + z)),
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
	evaluated = objects[0].evaluated_get(bpy.context.evaluated_depsgraph_get())
	made = evaluated.to_mesh()
	vertices, faces = [v.co.copy() for v in made.vertices], [tuple(f.vertices) for f in made.polygons]
	evaluated.to_mesh_clear()
	for o in objects:
		data = o.data
		bpy.data.objects.remove(o)
		bpy.data.meshes.remove(data)
	return vertices, faces


def pierced(outer, holes):
	# A flat face's triangles between its outline and the holes through it,
	# each a loop of (x, y): the loops' points numbered on from the outline's
	loops = [outer] + holes
	points = [Vector(p) for loop in loops for p in loop]
	edges, start = [], 0
	for loop in loops:
		edges += [(start + i, start + (i + 1) % len(loop)) for i in range(len(loop))]
		start += len(loop)
	out, _, triangles, origins, _, _ = mathutils.geometry.delaunay_2d_cdt(points, edges, [], 1, 1e-6)
	if len(out) != len(points):
		raise ValueError("a flat face's outline crosses itself or a hole")
	number = [o[0] for o in origins]
	centres = [(sum(p[0] for p in h) / len(h), sum(p[1] for p in h) / len(h), min(math.dist(p, h[0]) for p in h[len(h) // 2 : len(h) // 2 + 1]) / 2) for h in holes]
	kept = []
	for t in triangles:
		x, y = sum(out[i][0] for i in t) / 3, sum(out[i][1] for i in t) / 3
		if all(math.hypot(x - a, y - b) > r * 0.999 or not inside((x, y), h) for (a, b, r), h in zip(centres, holes)):
			kept.append(tuple(number[i] for i in t))
	return kept


def inside(p, loop):
	# Whether a point lies in a convex loop
	signs = [(b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) for a, b in zip(loop, loop[1:] + loop[:1])]
	return all(s > 0 for s in signs) or all(s < 0 for s in signs)


# What stands at a bearing round a pod's ring: the whole ring, a bayonet slot
# open to its edge, or one running on behind a strip of the edge left standing,
# which the fairing's pin turns in behind
WHOLE, OPEN, COVERED = 0, 1, 2


def slot(face):
	# The bayonet slots of the front or the aft ring: both rings' alike but for
	# what the layout gives that ring alone
	return {**LAYOUT["slots"], **LAYOUT["slots"].get(face, {})}


def slotted():
	# The bearings both rings' corners stand at, all the way round from the front
	# ring's first slot, one at each end of every slot and of its mouth and none
	# more than 4 deg from the next; and for each ring what stands between each
	# and the next
	spans = {}
	for face in ("front", "aft"):
		spec, spans[face] = slot(face), []
		for k in range(spec["count"]):
			start = spec["roll"] - spec["span"] / 2 + k * 360 / spec["count"]
			low, high = spec.get("open", (0.0, spec["span"]))   # its mouth's ends from its own start
			spans[face] += [(a, b, state) for a, b, state in ((start, start + low, COVERED), (start + low, start + high, OPEN), (start + high, start + spec["span"], COVERED)) if b - a > 1e-6]
	first = spans["front"][0][0]
	ends = []
	for turn in sorted((roll - first) % 360 for face in spans for a, b, _ in spans[face] for roll in (a, b)):
		if (not ends or turn - ends[-1] > 1e-6) and turn < 360 - 1e-6:
			ends.append(turn)
	rolls = []
	for a, b in zip(ends, ends[1:] + [360.0]):
		steps = math.ceil((b - a) / 4 - 1e-6)
		rolls += [first + a + (b - a) * i / steps for i in range(steps)]

	def state(face, roll):
		return next((kind for a, b, kind in spans[face] if (roll - a) % 360 < b - a), WHOLE)

	middles = [(a + b) / 2 for a, b in zip(rolls, rolls[1:] + [first + 360])]
	return rolls, {face: [state(face, roll) for roll in middles] for face in spans}


# Points round a tube's mouth
MOUTH = LAYOUT["tubes"].get("sides", 32) if POD else 0


def shell():
	# The pod's skin, end rings, bulkheads and tubes, one closed surface: the
	# coated skin steps down at each end to a bare ring, whose lip turns in to
	# a bulkhead set back inside it, pierced by the tubes, which run through
	# from bulkhead to bulkhead. Each ring's outer face is cut from its edge
	# by the bayonet slots that take a fairing
	ring, spec = LAYOUT["ring"], LAYOUT["tubes"]
	length = value(SPEC["length"])
	rolls, cuts = slotted()
	n = len(rolls)
	vertices, faces, finishes, wraps = [], [], [], []

	def loop(station, radius):
		vertices.extend(point(station, radius, r) for r in rolls)
		return list(range(len(vertices) - n, len(vertices)))

	def add(face, finish, wrap=FLAT):
		faces.append(tuple(face))
		finishes.append(finish)
		wraps.append(wrap)

	def between(a, b, finish, wrap):
		for i in range(n):
			j = (i + 1) % n
			add((a[i], a[j], b[j], b[i]), finish, wrap)

	centres = [(across, up) for _, across, up in tubes()]
	edge = LAYOUT["edge"]
	skins, mouths = [], []
	for way, end, face, finish, name in ((1, 0.0, LAYOUT["faces"]["front"], "dark", "front"), (-1, length, LAYOUT["faces"]["aft"], "pale", "aft")):
		# way: +1 where stations run into the pod from this end, -1 at the aft
		inner, outer = ring["radius"] - ring["wall"], ring["radius"]
		slots, cut = slot(name), cuts[name]
		bulkhead = loop(face, inner)
		lip, rim = loop(end, inner), loop(end, outer)
		stop, foot = loop(end + way * slots["length"], outer), loop(end + way * ring["width"], outer)
		low, floor = loop(end, outer - slots["depth"]), loop(end + way * slots["length"], outer - slots["depth"])
		strip, sill = (loop(end + way * slots["strip"], r) for r in (outer, outer - slots["depth"])) if "strip" in slots else ([], [])
		shoulder, skin = loop(end + way * ring["width"], SKIN - edge), loop(end + way * (ring["width"] + edge), SKIN)
		between(bulkhead, lip, "metal", FLAT)
		between(stop, foot, "metal", ROUND)
		between(foot, shoulder, "paint", FLAT)
		between(shoulder, skin, "paint", ROUND)
		for i in range(n):
			j = (i + 1) % n
			before, here, after = cut[i - 1], cut[i], cut[j]

			def past(state, line):
				# a line's corners where the sector either side is of `state`
				return ([line[j]] if after == state else []), ([line[i]] if before == state else [])

			if here == OPEN:
				ahead, behind = past(COVERED, sill)
				add((lip[i], lip[j], low[j], low[i]), "metal")
				add([low[i], low[j]] + ahead + [floor[j], floor[i]] + behind, "metal", ROUND)
				add((floor[i], floor[j], stop[j], stop[i]), "metal")
			else:
				ahead, behind = past(OPEN, low)
				add([lip[i], lip[j]] + ahead + [rim[j], rim[i]] + behind, "metal")
				if here == COVERED:
					add((rim[i], rim[j], strip[j], strip[i]), "metal", ROUND)
					add((strip[i], strip[j], sill[j], sill[i]), "metal")
					add((sill[i], sill[j], floor[j], floor[i]), "metal", ROUND)
					add((floor[i], floor[j], stop[j], stop[i]), "metal")
				else:
					ahead, behind = past(COVERED, strip)
					add([rim[i], rim[j]] + ahead + [stop[j], stop[i]] + behind, "metal", ROUND)
			if here != before:
				# the wall across the slot's end, or where its strip starts
				add({
					frozenset((WHOLE, OPEN)): lambda: (rim[i], stop[i], floor[i], low[i]),
					frozenset((WHOLE, COVERED)): lambda: (strip[i], stop[i], floor[i], sill[i]),
					frozenset((OPEN, COVERED)): lambda: (rim[i], strip[i], sill[i], low[i]),
				}[frozenset((here, before))](), "metal")
		skins.append(skin)
		# the bulkhead round its tubes' mouths, each flaring from the bore
		outline = [(inner * math.sin(math.radians(r)), inner * math.cos(math.radians(r))) for r in rolls]
		holes = [circle(c, spec["mouth"], MOUTH) for c in centres]
		first = len(vertices)
		vertices.extend(local(face, a, u) for hole in holes for a, u in hole)
		names = bulkhead + list(range(first, len(vertices)))
		for t in pierced(outline, holes):
			add([names[i] for i in t], finish)
		mouths.append([names[n + MOUTH * k : n + MOUTH * (k + 1)] for k in range(len(centres))])
		throat = len(vertices)
		vertices.extend(local(face + way * spec["flare"], a, u) for c in centres for a, u in circle(c, spec["bore"], MOUTH))
		mouths.append([list(range(throat + MOUTH * k, throat + MOUTH * (k + 1))) for k in range(len(centres))])
	between(skins[0], skins[1], "paint", ROUND)
	for k in range(len(centres)):
		for a, b in ((mouths[0][k], mouths[1][k]), (mouths[1][k], mouths[3][k]), (mouths[3][k], mouths[2][k])):
			for i in range(MOUTH):
				j = (i + 1) % MOUTH
				add((a[i], a[j], b[j], b[i]), "bore", TUBE + k)
	used = sorted({i for f in faces for i in f})   # the ring's corners that the slots cut away hold no face
	renumbered = {old: new for new, old in enumerate(used)}
	return [vertices[i] for i in used], [tuple(renumbered[i] for i in f) for f in faces], finishes, wraps


def hexagon(station, across):
	# A six-sided plate's outline on the top line, `across` its corners, one
	# forward and one aft
	return [(station + across / 2 * math.cos(math.radians(60 * i)), across / 2 * math.sin(math.radians(60 * i))) for i in range(6)]


def welled(station, hole, across=None):
	# A six-sided plate on the pod's top line with a round well through it, as
	# wide as the lugs' unless it has a width `across` of its own
	spec = LAYOUT["lugplate"]
	outline, well = hexagon(station, across or spec["across"]), circle((station, 0), hole, 32)
	flat = outline + well
	low, high = SKIN - 0.15, SKIN + spec["thick"]
	n = len(flat)
	vertices = [local(s, a, z) for z in (low, high) for s, a in flat]
	triangles = pierced(outline, [well])
	faces = triangles + [tuple(n + i for i in t) for t in triangles]
	for start, count in ((0, 6), (6, 32)):
		faces += [(start + i, start + (i + 1) % count, n + start + (i + 1) % count, n + start + i) for i in range(count)]
	return vertices, faces


def topside():
	# What stands on the pod's top line: the lugs, the wells for lugs it does
	# without and the receptacles, each in its plate, and the safety breaker's
	# box
	out = []
	well = LAYOUT["lugplate"]["well"]
	for station in LUGS:
		out.append(welled(station, well) + ("paint",))
		out.append(lug(station) + ("lug",))
	for station in LAYOUT.get("inserts", []):
		out.append(welled(station, well) + ("paint",))
		out.append(standing(circle((station, 0), well - 0.03, 24), SKIN - 0.1, SKIN + 0.03) + ("black",))
	for r in LAYOUT["receptacles"]:
		s, connector = r["station"], r["connector"]
		out.append(welled(s, r["opening"], r.get("across")) + ("paint",))
		out.append(standing(circle((s, 0), connector, 24), SKIN - 0.1, SKIN + 0.14, 0.03) + ("metal",))
		out.append(standing(circle((s, 0), connector - 0.08, 24), SKIN, SKIN + 0.15) + ("black",))
		for i in range(5):
			c = circle((s, 0), connector * 0.5, 5)[i]
			out.append(standing(circle(c, 0.035, 8), SKIN + 0.1, SKIN + 0.2) + ("metal",))
	spec = LAYOUT["breaker"]
	s, (along, wide, thick), (deep, broad, tall) = spec["station"], spec["base"], spec["body"]
	foot = SKIN + thick
	out.append(standing(rectangle((s, 0), along, wide), SKIN - 0.2, foot, 0.03) + ("box",))
	out.append(standing(rectangle((s, 0), deep, broad), foot - 0.05, foot + tall, 0.08) + ("box",))
	out.append(peg(local(s, -broad / 2 - 0.18, foot + tall * 0.55), Vector((0, -1, 0)), spec["pin"], broad + 0.36, 16) + ("metal",))
	for i in (-1, 1):
		for j in (-1, 1):
			at = (s + i * (along / 2 - 0.22), j * (wide / 2 - 0.22))
			out.append(standing(circle(at, spec["screws"], 16), foot - 0.02, foot + 0.05, 0.02) + ("metal",))
	return out


def panel(spec):
	# The riveted access panel, a sheet lying on the skin
	out = []
	(s0, s1), (r0, r1), corner, top = spec["station"], spec["roll"], spec["corner"], SKIN + spec["rise"]
	v, f, w = sheet(columns(spec["station"], spec["roll"], SKIN, corner), SKIN - 0.05, top)
	out.append((v, f, "paint", w))
	if "columns" in spec:
		places = [(s, r) for s in spec["columns"] for r in spec["rows"]]
	else:   # a row round its edge
		turn = math.degrees(spec["inset"] / SKIN)
		places = [(s0 + corner + (s1 - s0 - 2 * corner) * i / (spec["along"] - 1), r) for i in range(spec["along"]) for r in (r0 + turn, r1 - turn)]
		places += [(s, r0 + (r1 - r0) * (i + 1) / (spec["ends"] + 1)) for i in range(spec["ends"]) for s in (s0 + spec["inset"], s1 - spec["inset"])]
	for s, r in places:
		out.append(dome(point(s, top - 0.004, r), outward(r), spec["rivets"], 0.045) + ("paint",))
	return out


def fitted():
	# On a pod that has them, the seam round it, the riveted access panel low on
	# one side and the plates
	out = []
	if "seam" in LAYOUT:
		s, half, proud = LAYOUT["seam"]["station"], LAYOUT["seam"]["width"] / 2, SKIN + LAYOUT["seam"]["rise"]
		out.append(revolved([(s - half, SKIN - 0.05, "paint"), (s - half, SKIN + 0.004, "paint"), (s - half * 0.4, proud, "paint"), (s + half * 0.4, proud, "paint"), (s + half, SKIN + 0.004, "paint"), (s + half, SKIN - 0.05, "paint")], 96, closed=True))
	if "panel" in LAYOUT:
		out += panel(LAYOUT["panel"])
	for plate in LAYOUT.get("plates", []):
		v, f, w = sheet(columns(plate["station"], plate["roll"], SKIN, plate.get("corner", 0.08)), SKIN - 0.03, SKIN + 0.025)
		out.append((v, f, "decal", w))
	return out


def bulkheads():
	# The fittings on the two bulkheads: rivets and cross-head screws, the
	# ripple switch on the aft one, and whatever else the pod's layout has there
	out = []
	sizes, faces = LAYOUT["fittings"], LAYOUT["faces"]
	for name, way, finish in (("front", -1, "dark"), ("aft", 1, "pale")):
		s = faces[name]
		for a, u in LAYOUT[name]["rivets"]:
			out.append(dome(local(s, a, u), Vector((-way, 0, 0)), sizes["rivet"], sizes["crown"]) + (finish,))
		for a, u in LAYOUT[name]["screws"]:
			out.append(mounted(circle((a, u), sizes["screw"], 16), s, way, sizes["proud"], 0.012) + ("metal",))
	s = faces["aft"]
	switch = LAYOUT["switch"]
	if "collar" in switch:
		out.append(mounted(circle(switch["place"], switch["collar"], 32), s, 1, switch["thick"], 0.03) + ("pale",))
	out.append(mounted(circle(switch["place"], switch["opening"], 24), s, 1, switch.get("thick", 0.0) + 0.03) + ("black",))
	lean = math.radians(switch["lean"])
	radius, length = switch["lever"]
	out.append(peg(local(s, *switch["place"]), Vector((-math.cos(lean), -math.sin(lean), 0)), radius, length, 10) + ("metal",))
	for outline in LAYOUT.get("fields", {}).get("outlines", []):
		out.append(mounted(outline, s, 1, LAYOUT["fields"]["thick"]) + ("red",))
	return out + (contacts() if "arms" in LAYOUT else detents())


def detents():
	# The LAU-10's front bulkhead: the intervalometer's plate, the arm beside
	# each tube that lifts the detent off its rocket, and the round LOAD and
	# FIRE decals
	s, sizes = LAYOUT["faces"]["front"], LAYOUT["fittings"]
	cover, latches, placards = LAYOUT["cover"], LAYOUT["latches"], LAYOUT["placards"]
	out = [mounted(cover["outline"], s, -1, cover["thick"]) + ("arm",)]
	for place in cover["screws"]:
		out.append(mounted(circle(place, sizes["screw"], 12), s, -1, cover["thick"] + sizes["proud"], 0.012) + ("metal",))
	reach, wide, thick = latches["arm"]
	for a, u, bearing in latches["pins"]:
		b = math.radians(bearing)
		along, square = (math.cos(b), math.sin(b)), (-math.sin(b), math.cos(b))
		out.append(mounted(circle((a, u), latches["radius"], 20), s, -1, latches["proud"] * 0.4, 0.03) + ("metal",))
		out.append(mounted(circle((a, u), latches["radius"] * 0.5, 6), s, -1, latches["proud"], 0.03) + ("metal",))
		out.append(mounted([(a + along[0] * x + square[0] * y, u + along[1] * x + square[1] * y) for x, y in ((0, -wide / 2), (reach, -wide / 2), (reach, wide / 2), (0, wide / 2))], s, -1, thick) + ("arm",))
	for place in placards["places"]:
		out.append(mounted(circle(place, placards["radius"], 40), s, -1, placards["thick"]) + ("label",))
	return out


def contacts():
	# The LAU-61's and the LAU-131's aft bulkhead: the firing-order dial, the
	# maker's tag, each tube's contact arm and the sprung strip in its mouth
	out, s = [], LAYOUT["faces"]["aft"]
	dial = LAYOUT["dial"]
	out.append(mounted(dial["plate"], s, 1, dial["thick"]) + ("arm",))
	out.append(mounted(circle(dial["place"], dial["knob"], 20), s, 1, dial["thick"] + 0.2, 0.04) + ("metal",))
	for place in dial["screws"]:
		out.append(mounted(circle(place, 0.09, 12), s, 1, dial["thick"] + 0.02, 0.01) + ("metal",))
	out.append(mounted(LAYOUT["tag"]["corners"], s, 1, LAYOUT["tag"]["thick"]) + ("metal",))
	arms, detents = LAYOUT["arms"], LAYOUT["detents"]
	bearings = [bearing for row in arms["pivots"] for bearing in reversed(row)]   # rows read from behind run from the left, tubes() from the right
	for (number, a, u), bearing in zip(tubes(), bearings):
		b = math.radians(bearing)
		along, square = Vector((math.cos(b), math.sin(b))), Vector((-math.sin(b), math.cos(b)))

		def place(out_, over):
			return tuple(Vector((a, u)) + along * out_ + square * over)

		half = arms["width"] / 2
		j, (wide, deep) = arms["junction"], arms["bracket"]
		out.append(mounted([place(j + x * deep / 2, y * wide / 2) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], s, 1, arms["stand"] + arms["deep"] * 0.5, 0.03) + ("arm",))
		# the arm: a plate with round ends from its hinge to the tube's
		# middle, standing off the bulkhead, and the contact at its free end
		ends = [place(arms["hinge"] + half * math.cos(t), half * math.sin(t)) for t in (math.radians(-90 + 22.5 * i) for i in range(9))]
		ends += [place(half * math.cos(t), half * math.sin(t)) for t in (math.radians(90 + 22.5 * i) for i in range(9))]
		stand = arms["stand"]
		out.append(prism(ends, lambda p, q: local(s + stand, p, q), lambda p, q, d: local(s + stand + arms["deep"] + d, p, q), 0.05) + ("arm",))
		finish = "decal" if number in arms["yellow"] else "metal"
		out.append(peg(local(s + stand + 0.02, *place(arms["tip"], 0)), Vector((1, 0, 0)), 0.08, 0.3, 12) + (finish,))
		# the strip opposite the arm, in pieces round the tube's wall
		pieces, span = detents["parts"], detents["span"]
		for k in range(pieces):
			start = bearing + 180 - span / 2 + span * k / pieces + 1.5
			angles = [math.radians(start + (span / pieces - 3) * i / 4) for i in range(5)]
			outline = [(a + r * math.cos(t), u + r * math.sin(t)) for r, turn in ((detents["radius"], angles), (LAYOUT["tubes"]["bore"] + 0.03, angles[::-1])) for t in turn]
			ahead, behind = detents["station"]
			out.append(prism(outline, lambda p, q: local(ahead, p, q), lambda p, q, d: local(behind + d, p, q)) + ("brass" if "brass" in LAYOUT["finishes"] else "black",))
	return out


def scallop(steps=8):
	# The nozzle's mouth, (turn, radius) all the way round from one land's
	# point: each lobe an arc through the lands' points either side of it and
	# its own crest
	mouth = LAYOUT["mouth"]
	half = math.pi / mouth["lobes"]
	x, y = mouth["land"] * math.cos(half), mouth["land"] * math.sin(half)
	middle = (mouth["crest"] ** 2 - mouth["land"] ** 2) / (2 * (mouth["crest"] - x))
	radius, reach = mouth["crest"] - middle, math.atan2(y, x - middle)
	out = []
	for k in range(mouth["lobes"]):
		for i in range(steps):
			t = reach * (2 * i / steps - 1)
			a, b = middle + radius * math.cos(t), radius * math.sin(t)
			out.append((mouth["roll"] + math.degrees(half * (2 * k + 1) + math.atan2(b, a)), math.hypot(a, b)))
	return out


def between(outer, inner):
	# The triangles of the flat band between two rings of (turn, vertex) about
	# one centre, whatever each one's count: round both together, each
	# triangle taking the next vertex of whichever ring lags
	k = min(range(len(outer)), key=lambda i: abs((outer[i][0] - inner[0][0] + 180) % 360 - 180))
	outer = outer[k:] + [(turn + 360, v) for turn, v in outer[:k]]
	shift = 360 * round((inner[0][0] - outer[0][0]) / 360)
	outer = [(turn + shift, v) for turn, v in outer]
	outer, inner = outer + [(outer[0][0] + 360, outer[0][1])], inner + [(inner[0][0] + 360, inner[0][1])]
	out, i, j = [], 0, 0
	while i < len(outer) - 1 or j < len(inner) - 1:
		if j == len(inner) - 1 or (i < len(outer) - 1 and outer[i + 1][0] <= inner[j + 1][0]):
			out.append((outer[i][1], outer[i + 1][1], inner[j][1]))
			i += 1
		else:
			out.append((outer[i][1], inner[j + 1][1], inner[j][1]))
			j += 1
	return out


def guidance(start):
	# The APKWS's guidance section, from its warhead's shoulder to its motor's
	# head: a ring of bright metal, the wings' stretch, the seeker's and
	# servos', and two joints' rings, each between grooves
	spec, path = LAYOUT["guidance"], []
	for (s0, s1), radius, finish in spec["parts"]:
		groove = spec["groove"]
		path += [(start + s0, radius - groove, finish), (start + s0 + groove, radius, finish), (start + s1 - groove, radius, finish), (start + s1, radius - groove, finish)]
	return path


def wings():
	# The APKWS's four wings, folded along inside the guidance section: each a
	# plate standing edge on to the axis, with the seeker's pod half way along
	# its outer edge, turning about a pin across its forward end until its tip
	# stands half the cited span off the axis
	if "wings" not in LAYOUT:
		return
	spec, count = LAYOUT["wings"], value(SPEC["wings"]["count"])
	start, end = (ROCKET["shoulder"] + s for s in spec["station"])
	(low, high), thick, eye = spec["radii"], spec["thick"] / 2, spec["eye"]
	half, pivot = (low + high) / 2, start + spec["hinge"]
	reach = math.hypot(end - pivot, high - half)
	swing = math.asin((value(SPEC["wings"]["span"]) / 2 - half) / reach) - math.atan2(high - half, end - pivot)
	section = [(low, thick * 0.3), (half, thick), (high, thick * 0.3), (high, -thick * 0.3), (half, -thick), (low, -thick * 0.3)]   # across it: thickest at its middle
	n = len(section)
	for k in range(count):
		roll = spec["roll"] + 360 * k / count
		beside = -outward(roll + 90)

		def at(station, off, aside=0.0):
			return point(station, off, roll) + beside * aside * INCH

		ends = [at(start, r, a) for r, a in section] + [at(end - spec["rake"] * (high - r) / (high - low), r, a) for r, a in section]   # its tip raked, longest at its outer edge
		plate = [tuple(range(n)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
		pod = at(start + eye["along"], high - eye["radius"])
		name = f"wing_{k + 1}"
		node(name, [
			(ends, plate, "metal"),
			peg(pod, Vector((-1, 0, 0)), eye["radius"], eye["length"], 12) + ("metal",),
			dome(pod, Vector((1, 0, 0)), eye["radius"] * 0.9, eye["radius"] * 0.6, 12) + ("glass",),
		], origin=point(pivot, half, roll))
		a = math.radians(roll)
		JOINTS[name] = {"motion": "rotate", "drive": "open", "axis": [0.0, round(math.sin(a), 6) + 0.0, round(-math.cos(a), 6) + 0.0], "keys": [[0, 0], [1, round(swing, 5)]]}


def hydra():
	# The Hydra 70's outline from its fuze's tip to its nozzle's lip, each
	# stretch with its finish
	fuze, ogive, neck, tube, nozzle = (LAYOUT[k] for k in ("fuze", "ogive", "neck", "tube", "nozzle"))
	start, shoulder, tail = ROCKET["fuze"], ROCKET["shoulder"], ROCKET["tail"]
	path = [(0.0, 0.0, "tip")]
	for s, r in fuze:
		path.append((min(s, start), r, "tip" if s < 0.74 else "fuze" if s < LAYOUT["green"] else "groove"))
	line = monotone(ogive)
	end = ogive[-1][0]
	steps = 12
	path += [(start + end * i / steps, line(end * i / steps), "paint") for i in range(steps + 1)]
	path += [(shoulder - 0.03, SKIN, "paint"), (shoulder, SKIN - 0.03, "paint")]
	if "guidance" in LAYOUT:
		path += guidance(shoulder)
	head = ROCKET["neck"] + neck["length"]
	path += [(ROCKET["neck"], neck["radius"], "white"), (head, neck["radius"], "white"), (head + 0.03, SKIN, "white")]
	g0, g1 = tube["groove"]
	path += [(tube["gold"], SKIN, "gold"), (g0, SKIN, "gold"), (g0, SKIN - tube["depth"], "gold"), (g1, SKIN - tube["depth"], "gold"), (g1, SKIN, "gold"), (tube["end"], SKIN, "metal"), (tube["end"], nozzle["radius"], "metal")]
	c0, c1 = nozzle["groove"]
	path += [(nozzle["foot"], nozzle["radius"], "metal"), (nozzle["foot"], nozzle["rim"], "metal"), (c0, nozzle["rim"], "metal"), (c0, nozzle["band"], "metal"), (c1, nozzle["band"], "gold"), (c1, nozzle["rim"], "gold")]
	return path + [(tail - nozzle["lip"], nozzle["rim"], "gold"), (tail, nozzle["rim"] - nozzle["lip"], "gold")]


def zuni():
	# The Zuni's: its warhead a little narrower than its motor, whose bare front
	# end is grooved for the launcher's detent and firing contact, and whose
	# fins lie between a ring and a flange as wide as the tube
	head, tail = LAYOUT["head"], LAYOUT["tail"]
	start, shoulder, end = ROCKET["fuze"], ROCKET["shoulder"], ROCKET["tail"]
	path = [(0.0, 0.0, "tip")] + [(s, r, "tip" if s < LAYOUT["tipped"] else "fuze") for s, r in LAYOUT["fuze"]]
	line, reach = monotone(LAYOUT["ogive"]), LAYOUT["ogive"][-1][0]
	path += [(start + reach * i / 24, line(reach * i / 24), "paint") for i in range(25)]
	wide = path[-1][1]
	path += [(shoulder - 0.03, wide, "paint"), (shoulder, wide - 0.03, "metal"), (shoulder + 0.03, SKIN, "metal")]
	for (s0, s1), finish in ((head["groove"], "metal"), (head["contact"], "gold")):
		path += [(shoulder + s0, SKIN, finish), (shoulder + s0, SKIN - head["depth"], finish), (shoulder + s1, SKIN - head["depth"], finish), (shoulder + s1, SKIN, "metal")]
	path += [(shoulder + head["bare"], SKIN, "white"), (end - tail["joint"] - 0.03, SKIN, "white"), (end - tail["joint"], SKIN - 0.03, "metal"), (end - tail["joint"] + 0.03, SKIN, "metal")]
	fore, flange = end - tail["joint"] + tail["flange"], end - tail["rim"]
	path += [(fore, SKIN, "metal"), (fore, tail["radius"], "metal"), (flange, tail["radius"], "metal"), (flange, SKIN, "metal")]
	return path + [(end - tail["lip"], SKIN, "metal"), (end, SKIN - tail["lip"], "metal")]


def round_():
	# The rocket's body, one revolution from the fuze's tip to its nozzle's
	# throat
	bell, tail = LAYOUT["exit"], ROCKET["tail"]
	sides = 40
	vertices, faces, finishes, wraps = revolved(zuni() if "head" in LAYOUT else hydra(), sides)
	# from the lip's edge, across the nozzle's end to its lobed mouth, and in
	# by flutes canted to spin the rocket as it leaves, to its throat
	outline = scallop()
	columns = len(outline)
	lip = [(360 * i / sides, len(vertices) - sides + i) for i in range(sides)]

	def ring(station, radii, lean=0.0):
		vertices.extend(point(station, r, turn + lean) for r, (turn, _) in zip(radii, outline))
		return list(range(len(vertices) - columns, len(vertices)))

	def add(made, finish, wrap):
		faces.extend(made)
		finishes.extend([finish] * len(made))
		wraps.extend([wrap] * len(made))

	def quads(a, b):
		return [(a[i], a[(i + 1) % columns], b[(i + 1) % columns], b[i]) for i in range(columns)]

	last = ring(tail, [LAYOUT["mouth"]["crest"] + 0.05] * columns)
	add(between(lip, [(turn, i) for i, (turn, _) in zip(last, outline)]), "metal", FLAT)
	steps = 5
	for k in range(steps + 1):
		run = k / steps
		inward = bell["run"] * run
		land = LAYOUT["mouth"]["land"] - (LAYOUT["mouth"]["land"] - bell["throat"]) * inward / bell["depth"]
		inner = ring(tail - inward, [land + (r - LAYOUT["mouth"]["land"]) * (1 - run**2) for _, r in outline], math.degrees(math.tan(math.radians(bell["cant"])) * inward / land))
		add(quads(last, inner), "metal" if k == 0 else "graphite", FLAT if k == 0 else ROUND)
		last = inner
	for station in (tail - bell["depth"], tail - bell["depth"] - 0.4):
		inner = ring(station, [bell["throat"]] * columns, math.degrees(math.tan(math.radians(bell["cant"])) * bell["run"] / land))
		add(quads(last, inner), "graphite", ROUND)
		last = inner
	vertices.append(point(tail - bell["depth"] - 0.4))
	add([(last[i], last[(i + 1) % columns], len(vertices) - 1) for i in range(columns)], "graphite", FLAT)
	return [(vertices, faces, finishes, wraps)]


def pin(k):
	# A fin's hinge: its roll, and how far off the axis it stands
	spec = LAYOUT["fins"]
	return spec["roll"] + 360 * k / value(SPEC["fins"]), spec.get("hinge", (spec["inner"] + spec["outer"]) / 2)


def fins():
	# The wrap-around fins: curved plates lying round the nozzle, each on a
	# hinge at its edge, about which it turns to stand its chord out. They lie
	# to the right of their hinges, or, `turn` -1, to the left
	spec = LAYOUT["fins"]
	turn, (s0, s1) = spec.get("turn", 1), spec["station"]
	for k in range(value(SPEC["fins"])):
		start, radius = pin(k)
		steps = 12
		v, f, w = sheet([(start + turn * spec["span"] * i / steps, s0, s1) for i in range(steps + 1)], spec["inner"], spec["outer"], spec.get("bevel", 0.0))
		# the hinge's knuckle along its edge, or one at each end of its pin
		hinge, thick = point((s0 + s1) / 2, radius, start), spec.get("barrel", (spec["outer"] - spec["inner"]) / 2 + 0.012)
		fore, aft = spec.get("knuckles", (0.0, s1 - s0))
		barrels = [peg(point(s1, radius, start), Vector((1, 0, 0)), thick, aft, 10) + ("metal",)]
		if fore:
			barrels.append(peg(point(s0 + fore, radius, start), Vector((1, 0, 0)), thick, fore, 10) + ("metal",))
		name = f"fin_{k + 1}"
		node(name, [(v, f, "metal", w)] + barrels, origin=hinge)
		JOINTS[name] = {"motion": "rotate", "drive": "open", "axis": [1, 0, 0], "keys": [[0, 0], [1, round(-turn * math.radians(LAYOUT["open"]), 5)]]}


def springs():
	# The coil spring round each of the Zuni's pins, between its fin's knuckles
	spec = LAYOUT["fins"]
	if "spring" not in spec:
		return []
	(s0, s1), (fore, aft) = spec["station"], spec["knuckles"]
	places = [pin(k) for k in range(value(SPEC["fins"]))]
	return [peg(point(s1 - aft, radius, roll), Vector((1, 0, 0)), spec["spring"], s1 - aft - s0 - fore, 10) + ("spring",) for roll, radius in places]


def plug():
	# The foam that fills the Zuni's mouth, set in from its end, cut to its
	# canted flutes a hair clear of them
	spec, bell, tail = LAYOUT["plug"], LAYOUT["exit"], ROCKET["tail"]
	mouth, outline = LAYOUT["mouth"]["land"], scallop()
	rings = []
	for inward in (spec["depth"], spec["depth"] + spec["thick"]):
		land = mouth - (mouth - bell["throat"]) * inward / bell["depth"]   # the bore there, as round_() has it
		lean = math.degrees(math.tan(math.radians(bell["cant"])) * inward / land)
		rings.append([point(tail - inward, land + (r - mouth) * (1 - (inward / bell["run"]) ** 2) - spec["clear"], turn + lean) for turn, r in outline])
	n = len(outline)
	return rings[0] + rings[1], [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], "plug"


def seal():
	# What the motor blows away, on the Zuni the plug in its nozzle's mouth and
	# on the Hydra 70 the tape round its folded fins and the foil over the
	# mouth, pressed into its lobes
	JOINTS["seal"] = {"motion": "show", "drive": "hung", "keys": [[0, 0], [1, 1]]}
	if "plug" in LAYOUT:
		return node("seal", [plug()])
	tape, foil, tail = LAYOUT["tape"], LAYOUT["seal"], ROCKET["tail"]
	(s0, s1), inner = tape["station"], LAYOUT["fins"]["outer"] + 0.013
	outer = inner + tape["thickness"]
	out = [revolved([(s0, inner, "tape"), (s0, outer, "tape"), (s1, outer, "tape"), (s1, inner, "tape")], 40, closed=True)]
	outline = scallop()
	# shares of the way out to the mouth's edge, and how far in the foil is
	# pressed at each: falling away sharply inside the edge, then level
	shares = (0.4, 0.75, 0.84, 0.92, 1.0)
	sides, rings = len(outline), len(shares) + 1
	vertices = []
	for lift in (0.0, foil["thickness"]):
		vertices.append(point(tail + lift - LAYOUT["exit"]["dent"]))
		for share in shares:
			dent = LAYOUT["exit"]["dent"] * math.sin(math.pi / 2 * min(1.0, (1 - share) / 0.25))
			vertices += [point(tail + lift - dent, r * share, turn) for turn, r in outline]
		vertices += [point(tail + lift, foil["radius"], turn) for turn, _ in outline]
	n = 1 + rings * sides
	faces = []
	for base in (0, n):
		faces += [(base, base + 1 + k, base + 1 + (k + 1) % sides) for k in range(sides)]
		faces += [(base + 1 + i * sides + k, base + 1 + i * sides + (k + 1) % sides, base + 1 + (i + 1) * sides + (k + 1) % sides, base + 1 + (i + 1) * sides + k) for i in range(rings - 1) for k in range(sides)]
	last = 1 + (rings - 1) * sides
	faces += [(last + k, last + (k + 1) % sides, n + last + (k + 1) % sides, n + last + k) for k in range(sides)]
	out.append((vertices, faces, "foil"))
	return node("seal", out)


# The longest piece of a skin one island of the atlas holds, inches, and the
# roll its quarters part at: along a line of the skin's own corners, or a
# face's triangles fall either side
PIECE = 30.0
SEAM = (slot("front")["roll"] - slot("front")["span"] / 2) % 90 if POD else 0.0
# How finely a finish is laid out, against the skin's own texel: the tubes'
# insides are dark and seldom seen, the plates' lettering is read close
DENSITY = {"bore": 0.12, "graphite": 0.5, "decal": 3.0, "pale": 1.4, "tape": 0.7}


# Clear texels between two islands of the atlas, and the least an island is
# across: any shape 2.2 texels wide holds some texel's middle, so gets paint
GAP = 5
LEAST = 2.3


def packed(parts, size):
	# The islands packed GAP texels apart, those that lie over themselves laid out
	# first, and those thinner than LEAST stretched across to it; the packing sets
	# the scale, so until none is
	for _ in range(20):
		bpy.ops.object.mode_set(mode="EDIT")
		bpy.ops.mesh.select_all(action="SELECT")
		bpy.ops.uv.select_all(action="SELECT")
		bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", margin_method="FRACTION", margin=GAP / size, shape_method="AABB")   # by their boxes: by their outlines takes minutes for no more cover
		bpy.ops.object.mode_set(mode="OBJECT")
		if not sum(islands.unfolded(o, 1 / size) + stretched(o, LEAST / size) for o in parts):
			return
	raise ValueError(f"islands of the atlas still lying over themselves, or under {LEAST} texels across")


def stretched(o, least):
	# Stretches each of a part's islands that is thinner than `least` straight
	# across, a little past it for the next packing's scale; how many it did
	layer = o.data.uv_layers.active.data
	count = 0
	for island in mesh_utils.mesh_linked_uv_islands(o.data):
		loops = [i for p in island for i in o.data.polygons[p].loop_indices]
		spots = [layer[i].uv.copy() for i in loops]
		thin, across, low = islands.narrowest(spots)
		if thin >= least:
			continue
		if thin < 1e-9:
			raise ValueError(f"{o.name}: an island of no width")
		across = Vector(across)
		for i, spot in zip(loops, spots):
			layer[i].uv = spot + across * (across.dot(spot) - low) * (least * 1.1 / thin - 1)
		count += 1
	return count


def unwrap(parts, size):
	# Unique UVs: every face projected flat by its direction, then the skins
	# and tubes laid out again as themselves unrolled (their `wrap` marks), the
	# body in pieces no longer than PIECE and in quarters round it; every
	# island brought to one texel, then to its finish's own (DENSITY), and
	# packed for an atlas `size` texels across
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	bpy.context.view_layer.objects.active = parts[0]
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.002, scale_to_bounds=False)
	bpy.ops.object.mode_set(mode="OBJECT")
	centres = [local(0, a, u) for _, a, u in tubes()] if POD else []
	for o in parts:
		mesh = bmesh.new()
		mesh.from_mesh(o.data)
		uv, wrap = mesh.loops.layers.uv.active, mesh.faces.layers.int["wrap"]
		origin = HINGES[o.name]
		for face in mesh.faces:
			mark = face[wrap]
			if mark == FLAT:
				continue
			axis = centres[mark - TUBE] if mark >= TUBE else Vector()
			corners = [loop.vert.co + origin for loop in face.loops]
			middle = face.calc_center_median() + origin
			turn = math.degrees(math.atan2(-(middle.y - axis.y), middle.z - axis.z))
			quarter = turn if mark >= TUBE else math.floor((turn - SEAM) / 90) * 90 + SEAM + 45
			stations = [CG - p.x / INCH for p in corners]
			start = 0.0 if mark >= TUBE else math.floor((min(stations) + 1e-6) / PIECE) * PIECE
			for loop, p, s in zip(face.loops, corners, stations):
				r = math.hypot(p.y - axis.y, p.z - axis.z)
				roll = math.degrees(math.atan2(-(p.y - axis.y), p.z - axis.z))
				near = (roll - quarter + 180) % 360 - 180   # on the face's own side of the seam
				if mark >= TUBE:
					near += turn % 360
				loop[uv].uv = ((s - start) * INCH, math.radians(near) * r)
		mesh.to_mesh(o.data)
		mesh.free()
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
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
	packed(parts, size)


# How far each island's edge is spread past it, texels
MARGIN = 16


def baked(kind, size, emit=None, **options):
	# One bake into a float image the size of the atlas, as an array (rows
	# from the atlas's bottom, float32, as Blender keeps them). emit: per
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
	# Which texel each of the atlas takes its bakes from: its own where a face
	# reaches, for MARGIN texels round an island the nearest of the island's,
	# and further out none (-1). Blender's own margin is laid part by part,
	# over the islands of the parts baked before
	size = len(covered)
	source = np.where(covered, np.arange(size * size).reshape(size, size), -1)
	for _ in range(MARGIN):
		wide = np.pad(source, 1, constant_values=-1)
		for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
			source = np.where(source < 0, wide[1 + dy : 1 + dy + size, 1 + dx : 1 + dx + size], source)
	return source


SAMPLES = 32   # the occlusion bake's rays a texel


def bakes(parts, size):
	# The atlas's UVs (unwrap()) and Cycles' bakes on them, as their pixels
	# (rows from the atlas's bottom): the ambient occlusion, the normals in
	# the model's axes, each texel's place, the part it lies on (its pass
	# index) and its finish (its place in FINISHES, from 1)
	unwrap(parts, size)
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = SAMPLES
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
	part = baked("part", size, emit=lambda m, nodes: nodes.new("ShaderNodeObjectInfo").outputs["Object Index"])[..., 0]
	source = spread(part > 0.5)

	def taken(texels):
		out = texels.reshape(size * size, -1)[source].reshape(texels.shape)
		out[source < 0] = 0
		return out

	return {name: taken(texels) for name, texels in (("shade", shade), ("normal", normal), ("finish", finish), ("where", where), ("part", part))}


def posed(k):
	# Turns every "open" joint to drive input k, as the engine does; answers
	# a function putting them back at rest
	kept = {}
	for name, joint in JOINTS.items():
		if joint["drive"] != "open":
			continue
		o = NODES[name]
		kept[name] = (o.rotation_euler.copy(), o.rotation_mode)
		amount = float(np.interp(k, [q[0] for q in joint["keys"]], [q[1] for q in joint["keys"]]))
		a = joint["axis"]
		o.rotation_mode = "QUATERNION"
		o.rotation_quaternion = mathutils.Quaternion(Vector((a[0], -a[2], a[1])), amount)
	bpy.context.view_layer.update()

	def restore():
		for name, (rotation, mode) in kept.items():
			o = NODES[name]
			o.rotation_mode = mode
			o.rotation_euler = rotation
		bpy.context.view_layer.update()
	return restore


def atlas(folder=None, keep=None):
	# The atlas: every part's UVs unique, the bakes, then paint.py's colour and
	# surface over them, and for a coated pod its normal map. With a cache folder, the
	# UVs and bakes come from there when a build has seen everything they come
	# from (../cache.py); with `keep`, the bakes are saved there too
	size = LAYOUT["atlas"]
	parts = sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name)
	for o in parts:
		o.pass_index = painting.PARTS[o.name]
	key = cache.Key(KIND)
	key.meshes(parts)
	key.add([size, SAMPLES, PIECE, SEAM, CG, GAP, LEAST, MARGIN], DENSITY, FINISHES, tubes() if POD else [], {o.name: o.pass_index for o in parts})
	key.code(bakes, baked, spread, unwrap, packed, stretched, islands.outline, islands.narrowest, islands.unfolded, islands.flat_faces, islands.folded, islands.astray, tubes)

	def made_open():
		# the fins baked open: their insides and the nozzle under them are
		# seen only so
		restore = posed(1.0)
		try:
			return bakes(parts, size)
		finally:
			restore()
	made = cache.fetch(folder, KIND, key, parts, (lambda: bakes(parts, size)) if POD else made_open)
	where = made["where"].astype(np.float64)
	if not POD:
		where = settled(where, made["part"])
	normal = made["normal"].astype(np.float64) * 2 - 1
	part, finish = (np.rint(made[k]).astype(int) for k in ("part", "finish"))
	covered = part > 0   # texels a face reaches, and their margins
	steps = []
	for a, b in ((where[:, 1:], where[:, :-1]), (where[1:], where[:-1])):
		d = np.linalg.norm(a - b, axis=-1)
		steps.append(d[(d > 0) & (d < 0.01)])
	texel = float(np.median(np.concatenate(steps))) / INCH   # the atlas's usual texel on the model, inches
	print(f"{KIND}: {covered.mean():.0%} of the atlas covered, its texel {texel:.4f} in ({texel * 25.4:.2f} mm)")
	shade = shading.cleaned(made["shade"].astype(np.float64), where, part, texel * INCH, SAMPLES)
	if keep:   # the bakes kept for a look at the paint without Blender
		np.savez_compressed(keep, shade=shade, where=where, normal=normal, part=part, finish=finish, texel=texel, centre=CG)
	out, surface = painting.colour(LAYOUT, CG, finish, shade, where, normal, part, texel)
	folder = Path(tempfile.mkdtemp())
	pictures = {"paint": painting.encoded(out), "surface": surface}
	if "bumps" in LAYOUT:
		pictures["bumps"] = painting.normals(painting.height(LAYOUT, where, finish == FINISHES.index("paint") + 1), where, covered, texel)
	images = {}
	for name, pixels in pictures.items():
		# JPEG at quality 90, full colour resolution: the coating's mottle and
		# bumps are what lossless PNG compresses worst; the surface without loss,
		# since a JPEG keeps metalness worst
		file = folder / (name + (".png" if name == "surface" else ".jpg"))
		painting.Image.fromarray((pixels[::-1] * 255 + 0.5).astype(np.uint8)).save(file, **({} if name == "surface" else {"quality": 90, "subsampling": 0}))
		images[name] = bpy.data.images.load(str(file))
		images[name].pack()
		images[name].name = name
		if name != "paint":
			images[name].colorspace_settings.name = "Non-Color"
	dressed(parts, images)


def settled(where, part):
	# The open fins' and wings' texels carried back to where they lie folded, so the
	# painter works in the rocket's own frame at rest
	out = where.copy()
	for name, joint in JOINTS.items():
		if joint["drive"] != "open":
			continue
		here = np.rint(part) == painting.PARTS[name]
		hinge, back, (x, y, z) = np.array(HINGES[name]), -joint["keys"][-1][1], joint["axis"]
		axis, off = np.array([x, -z, y]), out[here] - hinge   # Blender's axes
		out[here] = hinge + off * math.cos(back) + np.cross(axis, off) * math.sin(back) + axis * (off @ axis)[:, None] * (1 - math.cos(back))
	return out


def dressed(parts, images):
	# Every part in one material, `paint`, wearing the atlas, so a store draws
	# in one call: its colour; its shade, roughness and metalness, one image's
	# red, green and blue; and its bumps, if it has them
	m = bpy.data.materials.new("paint_atlas")
	m.use_nodes = True
	nodes, links = m.node_tree.nodes, m.node_tree.links
	principled = nodes["Principled BSDF"]

	def read(name):
		texture = nodes.new("ShaderNodeTexImage")
		texture.image = images[name]
		return texture.outputs["Color"]
	links.new(read("paint"), principled.inputs["Base Color"])
	split = nodes.new("ShaderNodeSeparateColor")
	links.new(read("surface"), split.inputs["Color"])
	links.new(split.outputs["Green"], principled.inputs["Roughness"])
	links.new(split.outputs["Blue"], principled.inputs["Metallic"])
	# the exporter takes the shade from a group of this name
	settings = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
	settings.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	output = nodes.new("ShaderNodeGroup")
	output.node_tree = settings
	links.new(split.outputs["Red"], output.inputs["Occlusion"])
	if "bumps" in images:
		mapped = nodes.new("ShaderNodeNormalMap")
		mapped.space = "TANGENT"
		mapped.uv_map = "UVMap"
		links.new(read("bumps"), mapped.inputs["Color"])
		links.new(mapped.outputs["Normal"], principled.inputs["Normal"])
	for o in parts:
		o.data.materials.clear()
		o.data.materials.append(m)
		o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))
	for old in list(MATERIALS.values()):
		bpy.data.materials.remove(old)
	m.name = "paint"


def loaded(spec, seated):
	# Where a rocket's origin stands in each tube, in firing order, its tip
	# `seated` inches inside the front face
	return [{"number": number, "place": exported(local(seated + spec["gravity"], a, u))} for number, a, u in sorted(tubes())]


def points():
	# The points file: the frame, the joints and the places the engine and the
	# server need
	if POD:
		length, middle = value(SPEC["length"]), sum(LUGS) / 2
		out = {
			"length": round(length * INCH, 5), "diameter": round(2 * SKIN * INCH, 5),
			"nose": exported(local(0, 0, 0)), "tail": exported(local(length, 0, 0)), "gravity": exported(local(CG, 0, 0)), "empty": exported(local(LAYOUT["gravity"]["empty"], 0, 0)),
			"mount": exported(local(middle, 0, SKIN)), "lugs": [exported(local(s, 0, SKIN)) for s in LUGS],
			"tubes": loaded(ROCKET, LAYOUT["seated"]),
		}
		if LAYOUT.get("loads"):
			out["loads"] = {name: {"tubes": loaded(rocket(name), seated)} for name, seated in LAYOUT["loads"].items()}
		about = "on the axis at the centre of gravity with a rocket in every tube; stations are inches aft of the front ring's face"
	else:
		out = {
			"length": round(ROCKET["tail"] * INCH, 5), "diameter": round(2 * SKIN * INCH, 5),
			"nose": exported(point(0)), "tail": exported(point(ROCKET["tail"])), "gravity": exported(point(CG)), "mount": exported(point(CG)),
		}
		about = "on the axis at the centre of gravity before firing; stations are inches aft of the fuze's tip"
	return {"frame": {"origin": {"station": round(CG, 4), "about": about}}, "joints": dict(sorted(JOINTS.items())), "points": out}


def main():
	folder, keep = option("--cache"), option("--bakes")
	out = [a for a in ARGS[1:] if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	if POD:
		node("body", [shell()] + topside() + fitted() + bulkheads(), crease=25)   # the lugs' 27 deg edge where the flare meets the bail stays an edge
	else:
		node("body", round_() + springs())
		fins()
		wings()
		seal()
	if "--whole" not in sys.argv:
		hidden.remove([o for o in bpy.data.objects if o.type == "MESH"], lambda o: o.name if o.name in JOINTS else None)
	if "--draft" not in sys.argv:
		atlas(folder, keep)
	for o in bpy.data.objects:   # the atlas's own mark, no use to the engine
		if o.type == "MESH" and "wrap" in o.data.attributes:
			o.data.attributes.remove(o.data.attributes["wrap"])
	# no tangents: Blender sums them across threads, so two builds of a pod
	# differed in one's last digit; the engine takes them from the atlas's own
	# directions, as it does the jet's
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False)
	Path(out[1]).write_text(json.dumps(points(), indent="\t") + "\n")


if __name__ == "__main__":
	main()
