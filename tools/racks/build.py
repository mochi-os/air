# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds Air's twin store racks (claude/plans/air-ground.md, Model files) from
# nothing on each run: every number comes from facts.json, the cited sizes
# and the layout measured on the photos and the exploded drawing. Writes the
# model as glTF binary and its points file: true metres in the engine's axes
# (x forward, y up toward the rack's lugs, z to the right), origin at the
# centre of gravity.
#
# Each rack (bru33; bru55, the same with the smart rack's connectors, cables
# and second wiring conduit fixed to its body): `body`, its strongback, the two canted ejector units, the
# nose and tail fairings and everything fixed to them; `brace_left` and
# `brace_right`, each unit's four sway brace pads with their screws, which
# slide down onto the store on the `braces.left` and `braces.right` drives,
# the store's width in metres (0: none hung), as the jet's own pylons' do;
# and `piston_left` and `piston_right`, each unit's two ejector pistons,
# which stand down with none hung and up at a store's top on the same drives.
# Its points file gives where each store hangs (`seats`), in the form of the
# jet's own (hardpoints.<n>.store), in the rack's frame.
#
# Inside, inches: x forward and y to port from midway between the rack's own
# lugs, z up from the crown they stand on. An ejector unit's own places are v,
# along its outer plate to the right as it is faced, from the unit's middle;
# d, down from the plate's top edge; and p, out from the plate. Both units are
# the same part, turned round, so one's v runs forward and the other's aft.
#
# The paint is an atlas (layout.atlas texels a side) baked over every part, as
# ../rockets builds the pod's, whose painter paint.py borrows from: --draft
# skips it and keeps a material to each finish. --cache DIR keeps the atlas's
# UVs and bakes there between builds (../cache.py). --facts FILE builds from
# another facts file; --whole keeps the hidden faces, every part a closed
# solid; --bakes FILE keeps the bakes for a look at the paint without Blender.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- KIND OUT.glb OUT.json [--draft] [--cache DIR] [--facts FILE] [--whole] [--bakes FILE]   (KIND: bru33, bru55)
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


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def plain(entry):
	# An entry with its sources stripped, at every depth: each {"value": ...}
	# its value, each other table its keys' plain values (texts dropped)
	if isinstance(entry, dict):
		if "value" in entry:
			return entry["value"]
		return {k: plain(v) for k, v in entry.items() if not isinstance(v, str)}
	return entry


KIND = ARGS[0]
SPEC = painting.kind(FACTS, KIND)
LAYOUT = plain(painting.kind(FACTS["layout"], KIND))
UNIT = LAYOUT["unit"]
FINISHES = painting.finishes(LAYOUT)
SURFACES = LAYOUT["surfaces"]
NODES, HINGES, JOINTS, MATERIALS = {}, {}, {}, {}
CANT = math.radians(value(SPEC["cant"]))
LUGS = [value(SPEC["lugs"]["spacing"]) / 2, -value(SPEC["lugs"]["spacing"]) / 2]
HOOKS = [UNIT["hook"] - value(SPEC["hooks"]["spacing"]) / 2, UNIT["hook"] + value(SPEC["hooks"]["spacing"]) / 2]
FEET = [UNIT["hook"] - UNIT["feet"], UNIT["hook"] + UNIT["feet"]]
MIDDLE = -UNIT["middle"]   # the line of the hooks and ejector feet, across the unit
# The centre of gravity: its station cited, on the middle plane, half way
# down between the crown and the units' feet
CG = (LUGS[0] - value(SPEC["gravity"]), 0.0, (UNIT["corner"][1] - max(d for _, d in UNIT["plate"])) / 2)
LEFT, RIGHT = 1, -1
# How far out the strongback runs, on into the units
SPAN = LAYOUT["crown"][-1][0] + 0.4


def place(x, y, z):
	# Blender's axes (metres, from the centre of gravity) of a place in inches
	return Vector(((x - CG[0]) * INCH, (y - CG[1]) * INCH, (z - CG[2]) * INCH))


def on(side, v, d, p=0.0):
	# A unit's own place (v, d, p) in Blender's axes: canted, its foot swung
	# outboard
	out, up = UNIT["corner"]
	y = out + p * math.cos(CANT) + d * math.sin(CANT)
	return place(-side * v, side * y, up + p * math.sin(CANT) - d * math.cos(CANT))


# How near its tip a fairing's last section is taken, inches
CLOSED = 0.003


def way(side, v=0.0, d=0.0, p=0.0):
	# A direction in a unit's own terms, in Blender's axes
	return (on(side, v, d, p) - on(side, 0, 0, 0)).normalized()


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


# Every face is laid out flat in the atlas
FLAT = 0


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


def plated(side, outline, low, high, bevel=0.0):
	# A prism standing on a unit's outer plate: an outline of (v, d), from
	# `low` to `high` inches out from the plate
	return prism(outline, lambda v, d: on(side, v, d, low), lambda v, d, e: on(side, v, d, high + e), bevel)


def holed(outline, holes, low, high):
	# A plate with holes through it: an outline and the round loops in it, low
	# and high answering their points at the plate's two faces
	flat = outline + [q for h in holes for q in h]
	n = len(flat)
	vertices = [f(*q) for f in (low, high) for q in flat]
	triangles = pierced(outline, holes)
	faces = triangles + [tuple(n + i for i in t) for t in triangles]
	start = 0
	for count in (len(loop) for loop in [outline] + holes):
		faces += [(start + i, start + (i + 1) % count, n + start + (i + 1) % count, n + start + i) for i in range(count)]
		start += count
	return vertices, faces


def turned(centre, axis, path, sides=20):
	# A body of revolution about `axis` from `centre` (Blender's axes), along
	# a path of (inches along, radius); its ends closed flat
	axis = axis.normalized()
	side = axis.orthogonal().normalized()
	other = axis.cross(side)
	vertices = [centre + (axis * h + (side * math.cos(2 * math.pi * i / sides) + other * math.sin(2 * math.pi * i / sides)) * r) * INCH for h, r in path for i in range(sides)]
	n, k = sides, len(path)
	return vertices, [tuple(range(n)), tuple(range((k - 1) * n, k * n))] + [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(k - 1) for i in range(n)]


def gear(centre, radius, teeth):
	# A splined knob's outline: square teeth, as wide as the gaps between
	out = []
	for i in range(teeth):
		for share, r in ((0.02, 0.86), (0.23, 0.86), (0.29, 1.0), (0.71, 1.0), (0.77, 0.86)):
			a = 2 * math.pi * (i + share) / teeth
			out.append((centre[0] + radius * r * math.cos(a), centre[1] + radius * r * math.sin(a)))
	return out


def stadium(centre, long, tall, steps=8):
	# A slot's outline: `long` by `tall`, its ends round
	(v, d), r = centre, tall / 2
	reach = long / 2 - r
	return [(v + reach + r * math.cos(math.pi * (i / steps - 0.5)), d + r * math.sin(math.pi * (i / steps - 0.5))) for i in range(steps + 1)] \
		+ [(v - reach - r * math.cos(math.pi * (i / steps - 0.5)), d - r * math.sin(math.pi * (i / steps - 0.5))) for i in range(steps + 1)]


def hose(path, radius, sides=16):
	# A cable along a path (Blender's axes, metres), closed at its ends, its
	# rings carried along without twisting
	path = [Vector(p) for p in path]
	vertices, side = [], None
	for i, p in enumerate(path):
		along = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
		side = along.orthogonal().normalized() if side is None else (side - along * side.dot(along)).normalized()
		other = along.cross(side)
		vertices += [p + (side * math.cos(2 * math.pi * k / sides) + other * math.sin(2 * math.pi * k / sides)) * radius * INCH for k in range(sides)]
	n, m = sides, len(path)
	return vertices, [tuple(range(n)), tuple(range((m - 1) * n, m * n))] + [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)]


def tapering(path, radii, sides=16):
	# A cable as hose() makes one, `radii` inches round at each of its places,
	# which may not turn so tightly that its rings cross on the inside
	path = [Vector(p) for p in path]
	vertices, faces = hose(path, 1.0, sides)
	vertices = [path[i // sides] + (v - path[i // sides]) * radii[i // sides] for i, v in enumerate(vertices)]
	for i, (near, far) in enumerate(zip(vertices, vertices[sides:])):
		if (far - near).dot(path[i // sides + 1] - path[i // sides]) <= 0:
			raise ValueError(f"a cable folds on itself at its place {i // sides} of {len(path)}")
	return vertices, faces


def curved(knots, steps=8):
	# A smooth line through its knots (Catmull-Rom)
	k = [Vector(p) for p in knots]
	k = [k[0] * 2 - k[1]] + k + [k[-1] * 2 - k[-2]]
	out = []
	for i in range(1, len(k) - 2):
		for j in range(steps):
			t = j / steps
			out.append((k[i] * 2 + (k[i + 1] - k[i - 1]) * t + (k[i - 1] * 2 - k[i] * 5 + k[i + 1] * 4 - k[i + 2]) * t ** 2 + (k[i] * 3 - k[i - 1] - k[i + 1] * 3 + k[i + 2]) * t ** 3) / 2)
	return out + [k[-2]]


def lofted(sections):
	# A closed skin through sections, each a loop of as many places (inches)
	n, m = len(sections[0]), len(sections)
	vertices = [place(*q) for s in sections for q in s]
	return vertices, [tuple(range(n)), tuple(range((m - 1) * n, m * n))] + [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)]


def eased(t):
	t = min(1.0, max(0.0, t))
	return t * t * (3 - 2 * t)


def arc(centre, radius, start, end, steps=5):
	return [(centre[0] + radius * math.cos(math.radians(start + (end - start) * i / steps)), centre[1] + radius * math.sin(math.radians(start + (end - start) * i / steps))) for i in range(steps + 1)]


def mirrored(half):
	# A whole section from its port half, top middle to bottom middle: out to
	# its widest and back in, never folded back over itself
	across = [y for y, _ in half]
	widest = across.index(max(across))
	if any(b < a - 1e-6 for a, b in zip(across[:widest], across[1:])) or any(b > a + 1e-6 for a, b in zip(across[widest:], across[widest + 1:])):
		raise SystemExit(f"a section folds back over itself: {[round(y, 3) for y in across]}")
	return half + [(-y, z) for y, z in reversed(half[1:-1])]


def rounding(x, tip, reach):
	# How much of its depth a fairing keeps `x` along it, drawn in round over
	# the last `reach` inches to its tip
	left = min(1.0, max(abs(tip - x), CLOSED) / reach)
	return math.sqrt(1 - (1 - left) ** 2)


def ending(line, tip, reach):
	# A fairing's half width along it, its last `reach` inches closed round to
	# its tip
	inner = tip - math.copysign(reach, tip)
	return lambda x: line(x) if abs(tip - x) >= reach else line(inner) * math.sqrt(max(abs(tip - x), CLOSED) / reach)


def stations(knots, start, end, step=0.5):
	# Evenly spaced stations with every knot's own, then ever closer round the
	# tip
	inward = -math.copysign(1.0, end)
	count = math.ceil(abs(end - start) / step)
	out = {round(start + (end - start) * i / count, 4) for i in range(count + 1)} | {round(k[0], 4) for k in knots}
	last = end + inward * 1.3
	kept = []
	for s in sorted((s for s in out if min(start, last) <= s <= max(start, last)), reverse=end < start):
		if not kept or abs(s - kept[-1]) > 0.08:
			kept.append(s)
	return [s for s in kept if abs(s - last) > 0.08] + [end + inward * r for r in (1.3, 1.0, 0.74, 0.52, 0.34, 0.2, 0.1, 0.04, 0.015, 0.0)]


def cornered(most, wide, share):
	# A corner's radius on a section `wide` either side: `most`, easing down to
	# `share` of the width where the section draws in
	return most * math.tanh(share * wide / most)


def crowned(share, fall):
	# The strongback's top line across, drawn in to `share` of its width
	return [(y * share, z * min(1.0, share + 0.15) + fall) for y, z in LAYOUT["crown"]]


def nosing(x):
	# Half the nose fairing's section at a station, from its top's middle round
	# to its foot's: the units' whole section where it meets them, its raised
	# shoulders gone by their second station, drawn in to a broad blunt end
	spec, tip = LAYOUT["nose"], LAYOUT["ends"][0]
	half, drop, foot, rim = (monotone(spec[k]) for k in ("half", "drop", "foot", "rim"))
	up, wall = UNIT["corner"][1], on(LEFT, 0, 0, -UNIT["wide"]).y / INCH + CG[1]
	first, last = spec["shoulder"]
	crown = LAYOUT["crown"]
	wide, keep = ending(half, tip, 0.8)(x), rounding(x, tip, 0.8)
	fade = 1 - eased((x - first) / (last - first))
	share = min(1.0, wide / SPAN)
	top, edge, base = drop(x), rim(x), foot(x)
	middle = (top + base) / 2
	crest = edge + (up + 0.03 - edge) * fade
	r, b = cornered(0.45, wide, 0.3), cornered(0.95 + 0.6 * (1 - fade), wide, 0.4)
	drawn = eased((5 - wide) / 4)   # the tip, where the corners take in the top
	inner = min(wall, wide * 0.93, wide - r)   # the shoulder's inner wall, or the top's edge
	lean = math.tan(CANT) * fade     # the units' cant, gone with the shoulder
	sag = crown[2][1] / (edge - top)   # how much of the edge's fall the shoulder line takes: the strongback's own, while the rim falls away
	sag += (0.5 - sag) * eased((x - first) / (last - first))
	outline = [(0.0, top), (crown[1][0] * share, top), (crown[2][0] * share - 0.15 * wide * drawn, top + (edge - top) * sag), (inner - 0.35 * share, edge), (min(inner + (0.25 + 1.5 * (1 - fade)) * share * min(1.0, 4 * fade), wide - r), edge + (crest - edge) * 0.98)]
	outline += arc((wide - r, crest - r), r, 80, 0)
	side = wide + lean * (crest - r - base - b)
	outline += arc((side - b, base + b), b, 0, -90, 7)
	outline += [(wide * (0.58 - 0.04 * fade), base - 0.01), (wide * (0.4 + 0.1 * fade), base * (1 - fade) + LAYOUT["belly"] * fade - 0.02), (0.0, base * (1 - fade) + LAYOUT["belly"] * fade - 0.03)]
	return [(y, middle + (z - middle) * keep) for y, z in outline]


def nosed():
	# The nose fairing
	spec = LAYOUT["nose"]
	return lofted([[(x, y, z) for y, z in mirrored(nosing(x))] for x in stations(spec["half"], spec["half"][0][0], LAYOUT["ends"][0])])


def nosetop(x, y):
	# How high the nose fairing's top stands at a place on it
	line = nosing(x)
	return max(float(z0 + (z1 - z0) * (abs(y) - y0) / (y1 - y0)) for (y0, z0), (y1, z1) in zip(line, line[1:]) if min(y0, y1) <= abs(y) <= max(y0, y1) and y0 != y1)


def tailtop(x, y):
	# How high the tail fairing's top stands at a place on it
	spec = LAYOUT["tail"]
	half, drop = (monotone(sorted(spec[k])) for k in ("half", "drop"))
	line = crowned(min(1.0, half(x) / SPAN), drop(x))
	return float(np.interp(abs(y), [q[0] for q in line], [q[1] for q in line]))


def tailed():
	# The tail fairing's middle: from between the units, drawn in to a rounded
	# end
	spec, tip = LAYOUT["tail"], LAYOUT["ends"][1]
	half, drop, foot = (monotone(sorted(spec[k])) for k in ("half", "drop", "foot"))
	sections = []
	for x in stations(spec["half"], spec["half"][0][0], tip):
		wide, keep = ending(half, tip, 2.0)(x), rounding(x, tip, 1.6)
		share = min(1.0, wide / SPAN)
		top = crowned(share, drop(x))
		base = foot(x)
		middle = (drop(x) + base) / 2
		r, b = cornered(0.8, wide, 0.5), cornered(1.1, wide, 0.5)
		drawn = eased((6 - wide) / 5)   # the end, where the corners take in the top
		edge = top[3][1]
		outline = [(0.0, top[0][1])] + [top[1], (top[2][0] - 0.2 * wide * drawn, top[2][1])] + arc((wide - r, edge - r), r, 90, 0) + arc((wide - b, base + b), b, 0, -90) + [(wide * 0.45, base - 0.01), (0.0, base - 0.02)]
		sections.append([(x, y, middle + (z - middle) * keep) for y, z in mirrored(outline)])
	return lofted(sections)


def lug(station):
	# The rack's own suspension lug, as ../bombs/build.py builds it from the
	# drawing: what three outlines leave of a solid; its base is level with the
	# crown
	spec = SPEC["lug"]
	base = value(spec["width"]) / 2
	height = value(spec["height"])
	eye = value(spec["eye"]) / 2
	under = value(spec["crossbar"])
	corner = value(spec["corner"])
	bail = value(spec["blade"]) / 2
	draft = math.tan(math.radians(value(spec["draft"])))
	flare = 1 / math.tan(math.radians(value(spec["flare"])))
	below = -0.35
	crown = height - 0.005 - bail   # the crown's centre
	kink = height - value(spec["shoulder"])   # where the drafted bail turns out to the flare
	foot = bail + draft * (crown - kink) + flare * kink   # the flare, level with the crown

	def solid(outline, ends, spot):
		vertices = [spot(e, p, q) for e in ends for p, q in outline]
		n = len(outline)
		return vertices, [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]

	reach = base + 0.3
	front = [(-base, below)] + arc((corner - base, height - corner), corner, 180, 90, 10) + arc((base - corner, height - corner), corner, 90, 0, 10)
	front += [(base, below), (eye, below), (eye, under), (-eye, under), (-eye, below)]
	rise = [below, kink, crown]
	side = [(foot - flare * z if z < kink else bail + draft * (crown - z), z) for z in rise] + arc((0.0, crown), bail, 0, 180, 24)[1:-1]
	side += [(-a, z) for a, z in reversed(side[: len(rise)])]
	solids = [
		solid(front, (station - reach, station + reach), lambda s, a, z: place(s, a, z)),
		solid(side, (-reach, reach), lambda a, s, z: place(station + s, a, z)),
		solid(circle((0, 0), base - 0.002, 48), (-0.25, height + 0.3), lambda z, a, s: place(station + s, a, z)),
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
	return vertices, faces


def strongback():
	# The strongback between the units, its side walls, the belly's conduits and
	# its beam with the hook astride it, the two lugs with their collars, and
	# the ground crew's hoisting ears
	out = []
	fore, aft = LAYOUT["strongback"]
	belly = LAYOUT["belly"]
	half = LAYOUT["crown"] + [(SPAN, LAYOUT["crown"][-1][1]), (SPAN, belly), (0.0, belly)]
	# its crown level with the fairings' where each begins, and out of their way
	# beneath them, and in from their sides
	under = [(min(y, SPAN - 0.1), z if z == belly else z - 0.6) for y, z in half]
	front, back = LAYOUT["nose"]["half"][0][0], LAYOUT["tail"]["half"][0][0]
	out.append(lofted([[(x, y, z) for y, z in mirrored(line)] for x, line in ((fore, under), (front + 0.3, under), (front, half), (back, half), (back - 0.3, under), (aft, under))]) + ("paint",))
	for x in LUGS:
		out.append(turned(place(x, 0, -0.3), Vector((0, 0, 1)), [(0, 1.8), (0.38, 1.8), (0.55, 1.45), (0.6, 1.3)], 40) + ("lug",))
		out.append(lug(x) + ("lug",))
	spec = LAYOUT["handling"]
	x, y = spec["at"]
	thick, wide, tall = spec["thick"] / 2, spec["wide"] / 2, spec["tall"]
	crown = lambda across: np.interp(abs(across), [q[0] for q in LAYOUT["crown"]], [q[1] for q in LAYOUT["crown"]])
	for side in (LEFT, RIGHT):
		# across the rack, its foot level under the crown's fall
		foot = crown(y)
		ear = [(-wide, crown(y - wide) - foot - 0.45), (wide, crown(y - wide) - foot - 0.45), (wide, crown(y + wide) - foot)] + arc((0.0, tall - spec["crown"]), spec["crown"], 28, 152, 10) + [(-wide, crown(y - wide) - foot)]
		out.append(holed(ear, [circle((0, tall - spec["crown"]), spec["hole"], 20)], lambda a, h: place(x - thick, side * (y + a), foot + h), lambda a, h: place(x + thick, side * (y + a), foot + h)) + ("paint",))
		out.append(prism([(x - thick - 0.3, y - wide - 0.1), (x + thick + 0.3, y - wide - 0.1), (x + thick + 0.3, y + wide + 0.1), (x - thick - 0.3, y + wide + 0.1)], lambda a, b: place(a, side * b, crown(b) - 0.2), lambda a, b, e: place(a, side * b, crown(b) + 0.1 + e), 0.05) + ("paint",))
		for bx, by in LAYOUT["bolts"]:
			head = circle((bx, side * by), 0.3, 6)
			at, low = nosetop(bx, by), min(nosetop(a, b) for a, b in head)
			out.append(prism(head, lambda a, b: place(a, b, low - 0.1), lambda a, b, e: place(a, b, at + 0.22 + e), 0.05) + ("metal",))
	for spec in (LAYOUT["nose"], LAYOUT["tail"]):
		foot = monotone(sorted(spec["foot"]))
		for x, y in spec["screws"]:
			for across in sorted({y, -y}):
				out.append(dome(place(x, across, foot(x) + 0.03), Vector((0, 0, -1)), 0.4, 0.09, 16) + ("steel",))
	spec = LAYOUT["conduit"]
	w, tall, slope = spec["wide"] / 2, spec["tall"], 0.2
	section = [(-w, 0.1), (-w, 0.0), (-w + slope, -tall), (w - slope, -tall), (w, 0.0), (w, 0.1)]
	for y in spec["at"]:
		out.append(lofted([[(x, y + a, belly + h) for a, h in section] for x in spec["run"]]) + ("paint",))
		for i in range(6):
			x = spec["run"][0] - 0.8 + (spec["run"][1] - spec["run"][0] + 1.6) * i / 5
			out.append(prism(rectangle((x, y), 0.7, spec["wide"] + 0.9), lambda a, b: place(a, b, belly + 0.05), lambda a, b, e: place(a, b, belly - 0.07 - e)) + ("paint",))
			for a in (-1, 1):
				out.append(dome(place(x, y + a * (w + 0.27), belly - 0.07), Vector((0, 0, -1)), 0.13, 0.12, 8) + ("metal",))
	# the beam: two cheeks and the web between them, set back at its front, and
	# a little at its end and its buried top, where the three would lie in one plane
	spec = LAYOUT["beam"]
	w, foot, (high, low), aft = spec["half"], spec["foot"], spec["front"], spec["aft"]
	for near, far, back, up in ((-w, 0.12 - w, 0.0, 0.0), (w - 0.12, w, 0.0, 0.0), (0.06 - w, w - 0.06, 0.6, 0.05)):
		out.append(prism([(high - back, belly + 0.1 - up), (low - back, foot + up), (aft + up, foot + up), (aft + up, belly + 0.1 - up)], lambda x, z: place(x, near, z), lambda x, z, e: place(x, far, z)) + ("paint",))
	height, pitch, radius = spec["bolts"]
	fore, aft = spec["run"]
	for i in range(int((fore - aft) / pitch) + 1):
		for side in (LEFT, RIGHT):
			out.append(dome(place(fore - i * pitch, side * w, height), Vector((0, side, 0)), radius, radius * 0.7, 10) + ("paint",))
	spec = LAYOUT["hanger"]
	w, foot, slot = spec["half"], spec["foot"], LAYOUT["beam"]["half"] + 0.02
	r = w - 0.1
	hook = [(-w, belly + 0.1), (-slot, belly + 0.1), (-slot, LAYOUT["beam"]["foot"] - 0.02), (slot, LAYOUT["beam"]["foot"] - 0.02), (slot, belly + 0.1), (w, belly + 0.1), (w, foot + r + 0.15)] + arc((0.0, foot + r), r, -5, -175, 12) + [(-w, foot + r + 0.15)]
	x, thick = spec["at"], spec["thick"] / 2
	out.append(holed(hook, [circle((0, spec["hole"][0]), spec["hole"][1], 18)], lambda y, z: place(x - thick, y, z), lambda y, z: place(x + thick, y, z)) + ("steel",))
	for side in (LEFT, RIGHT):
		out += walled(side)
	return out


def tubed(side, v, out):
	# Where a cross tube's middle line stands `out` inches from the rack's
	# middle: how far that is from the unit's plate, and its height
	d = UNIT["tubes"]["d"]
	p = (out - UNIT["corner"][0] - d * math.sin(CANT)) / math.cos(CANT)
	return p, on(side, v, d, p).z / INCH + CG[2]


def walled(side):
	# One of the strongback's side walls: a plate hung under its edge, its foot
	# swelling round the mouth of each cross tube, and the thicker band along
	# its top with the screws through it
	spec, tubes, belly = LAYOUT["wall"], UNIT["tubes"], LAYOUT["belly"]
	(fore, aft), foot, face = spec["run"], spec["foot"], spec["at"] - spec["thick"] / 2
	fore -= 0.03   # just behind the strongback's end, which it would else lie in one plane with
	outline, holes = [(fore, belly + 0.1), (fore, foot)], []
	for v in sorted(tubes["at"], key=lambda v: side * v):   # from the nose aft
		x, z = -side * v, tubed(side, v, spec["at"])[1]
		r = tubes["lobe"]
		outline += [(x + 1.75, foot), (x + 1.35, foot - 0.06), (x + 1.08, foot - 0.2)] + [(x + a, z + h) for a, h in arc((0.0, 0.0), r, -18, -162, 14)] + [(x - 1.08, foot - 0.2), (x - 1.35, foot - 0.06), (x - 1.75, foot)]
		holes.append(circle((x, z), tubes["inner"], 24))
	outline += [(aft, foot), (aft, belly + 0.1)]
	pieces = [holed(outline, holes, lambda x, z: place(x, side * face, z), lambda x, z: place(x, side * (face + spec["thick"]), z)) + ("paint",)]
	# its band stands a little proud of it, clear of the tubes' mouths, its ends
	# and its buried top in from the wall's
	pieces.append(prism([(fore - 0.03, belly + 0.05), (fore - 0.03, spec["step"]), (aft + 0.03, spec["step"]), (aft + 0.03, belly + 0.05)], lambda x, z: place(x, side * (face + 0.05), z), lambda x, z, e: place(x, side * (face - 0.07 - e), z), 0.03) + ("paint",))
	for x in spec["screws"]:
		pieces.append(dome(place(x, side * (face - 0.07), spec["height"]), Vector((0, -side, 0)), 0.22, 0.06, 14) + ("paint",))
	return pieces


def unit(side):
	# One ejector unit: its housing and plates, the fairings' lips and end
	# caps, everything on the outer plate, the brace arms and ejector feet, the
	# hooks, the cross tubes and the arming units
	out = []
	half, wide, deep = UNIT["half"], UNIT["wide"], UNIT["deep"]

	def flat(outline, low, high, finish, bevel=0.0):
		out.append(plated(side, outline, low, high, bevel) + (finish,))

	flat([(-half, 0), (half, 0), (half, deep), (-half, deep)], -wide, -0.3, "paint")
	low = [(-half, 0.0)] + [tuple(q) for q in UNIT["plate"]] + [(half, 0.0)]
	flat(low, -0.3, 0.0, "paint")
	# the inner plate, down to the same feet between the arms
	flat([tuple(q) for q in UNIT["inner"]], -wide - 0.02, -wide + 0.3, "paint")
	flat([(-4.2, deep - 0.1), (-4.2, deep + 0.35), (6.0, deep + 0.35), (6.0, deep - 0.1)], -wide + 0.4, -0.5, "dark")
	# the tail fairing's end cap (the tail lies at +v on the port unit, at -v on
	# the starboard one) and each fairing's lip over the plate
	(end, foot), (r, b) = UNIT["cap"]["reach"], UNIT["cap"]["corners"]
	cap = [(-half - 0.3, -0.02)] + arc((end + r, r - 0.02), r, 270, 180, 9) + arc((end + b, foot - b), b, 180, 90, 9) + [(-half - 0.3, foot)]
	out.append(prism([(-side * v, d) for v, d in cap], lambda v, d: on(side, v, d, -wide), lambda v, d, e: on(side, v, d, 0.08 + e), 0.35) + ("paint",))
	for end, lip in ((-side, "flange"), (side, "lip")):
		if lip in UNIT:
			flat([(end * v, d) for v, d in UNIT[lip]], -0.1, 0.09, "paint")
	rise = UNIT.get("rise", 0)   # a rack's plates over the caps, its screws through them
	if "doubler" in UNIT:
		out += doubled(side)
	for v, d in UNIT["screws"]:
		if rise:   # bare steel, a washer under each hexagonal head
			out.append(turned(on(side, v, d, 0.05 + rise), way(side, p=1), [(0, 0.2), (0.08, 0.2), (0.1, 0.18)], 16) + ("metal",))
			out.append(turned(on(side, v, d, 0.1 + rise), way(side, p=1), [(0, 0.15), (0.14, 0.15), (0.17, 0.12)], 6) + ("metal",))
			continue
		out.append(turned(on(side, v, d, 0.05 + rise), way(side, p=1), [(0, 0.2), (0.06, 0.2), (0.08, 0.16)], 12) + ("metal",))
	spec = UNIT["bosses"]
	for v in spec["at"]:
		long, tall = spec["plate"]
		flat(stadium((v, spec["d"]), 2 * long, 2 * tall), -0.05, spec["thick"], "paint", 0.05)
		flat(circle((v, spec["d"]), spec["plug"], 22), spec["thick"] - 0.05, spec["cap"], "paint", 0.05)
		for a in (-1, 1):
			at, low, high = (v + a * spec["apart"], spec["d"]), spec["thick"], spec["proud"]
			out.append(turned(on(side, *at, low - 0.05), way(side, p=1), [(0, spec["collar"]), (0.15, spec["collar"]), (0.2, spec["collar"] - 0.05)], 24) + ("metal",))
			flat(gear(at, spec["knob"], spec["teeth"]), low + 0.1, high - 0.06, "metal")
			out.append(turned(on(side, *at, high - 0.08), way(side, p=1), [(0, spec["knob"] * 0.84), (0.08, spec["knob"] * 0.75), (0.08, spec["knob"] * 0.52), (-0.17, spec["knob"] * 0.12)], 20) + ("metal",))
	spec = UNIT["splines"]
	for at in spec["at"]:
		out.append(turned(on(side, *at, -0.05), way(side, p=1), [(0, spec["collar"]), (0.2, spec["collar"]), (0.25, spec["collar"] - 0.05)], 24) + ("metal",))
		flat(gear(at, spec["radius"], spec["teeth"]), 0.1, spec["proud"] - 0.06, "metal")
		out.append(turned(on(side, *at, spec["proud"] - 0.08), way(side, p=1), [(0, spec["radius"] * 0.84), (0.08, spec["radius"] * 0.75), (0.08, spec["radius"] * 0.52), (-0.17, spec["radius"] * 0.12)], 18) + ("metal",))
	spec = UNIT["cartridges"]
	(a, b), d, r = spec["at"], spec["d"], spec["plate"]
	# their surround: level across its top, drawn in between the two below
	surround = arc((a, d), r, 42, 270, 26) + arc((b, d), r, 270, 498, 26) + [((a + b) / 2 + w, d + spec["neck"] + w * w * 0.7) for w in (0.3, 0.0, -0.3)]
	flat(surround, -0.05, 0.05, "metal")
	for at, finish in ((a, "dark"), (b, "metal")):
		flat(circle((at, d), spec["cap"], 28), 0.0, 0.12, finish, 0.03)
		flat(circle((at, d), spec["nut"], 6), 0.1, 0.3, "metal", 0.03)
		out.append(turned(on(side, at, d, 0.2), way(side, p=1), [(0, spec["nut"] * 0.56), (0.17, spec["nut"] * 0.56), (0.2, spec["nut"] * 0.4)], 12) + ("steel",))
	v, d, r = spec["latch"]
	out.append(turned(on(side, v, d, 0.0), way(side, p=1), [(0, r), (0.2, r), (0.24, r - 0.04)], 24) + ("dark",))
	out.append(turned(on(side, v, d, 0.2), way(side, p=1), [(0, r * 0.6), (0.08, r * 0.6), (0.11, r * 0.45)], 16) + ("metal",))
	for a in (-1, 1):   # the latch's fingers, out over the caps' edges
		flat([(v + a * q, d + w) for q, w in ((0.0, 0.0), (0.5, 0.2), (0.78, 0.26), (0.78, 0.4), (0.45, 0.42), (0.0, 0.34))][::a], 0.1, 0.2, "steel", 0.03)
	for v in spec["pins"]:
		out.append(turned(on(side, v, spec["d"], -0.05), way(side, p=1), [(0, 0.26), (0.09, 0.26), (0.1, 0.14), (0.4, 0.14), (0.45, 0.09)], 12) + ("metal",))
	spec = UNIT["tabs"]
	for v in spec["at"]:
		long, tall = spec["size"]
		flat(stadium((v, spec["d"]), long, tall), -0.05, 0.1, "paint", 0.03)
		flat(rectangle((v, spec["d"]), long * 0.38, tall - 0.03), 0.05, 0.2, "paint", 0.05)
		for a in (-0.6, 0.6):
			out.append(dome(on(side, v + a, spec["d"], 0.1), way(side, p=1), 0.12, 0.08) + ("metal",))
	spec = UNIT["clips"]
	for v in spec["at"]:
		long, tall = spec["size"]
		flat(rectangle((v, spec["d"]), long, tall), -0.05, 0.1, "paint", 0.03)
		r, length = spec["roller"]
		out.append(peg(on(side, v - length / 2, spec["d"] + spec["drop"], 0.08), way(side, v=1), r, length, 14) + ("metal",))
		flat(rectangle((v + 0.15, spec["d"] + spec["drop"] * 0.6), 0.5, spec["drop"]), -0.05, 0.16, "metal")
		for a in (-0.42, 0.42):
			out.append(dome(on(side, v + a, spec["d"], 0.1), way(side, p=1), 0.14, 0.12) + ("metal",))
	spec = UNIT["leaves"]   # each on its pin, at the end nearer the hook's cut-out
	for v, d in spec["at"]:
		long, tall = spec["size"]
		flat(stadium((v, d), long, tall), -0.05, 0.11, "metal", 0.03)
		out.append(dome(on(side, v + (long - tall) / 2 * (1 if v > 0 else -1), d, 0.1), way(side, p=1), 0.09, 0.07) + ("steel",))
	for v, d in UNIT["bolts"]:
		flat(circle((v, d), 0.2, 6), -0.05, 0.12, "paint", 0.03)
	for v, p in UNIT["heads"]:
		out.append(dome(on(side, v, 0.0, p), way(side, d=-1), 0.17, 0.1, 8) + ("metal",))
	for v, d in UNIT["rivets"]:
		out.append(dome(on(side, v, d), way(side, p=1), 0.13, 0.08) + ("paint",))
	for v, d in UNIT["holes"]:
		flat(circle((v, d), 0.08, 10), -0.05, 0.012, "black")
	for placard in LAYOUT["placards"]:
		outline = placard["outline"] if "outline" in placard else circle(placard["centre"], placard["radius"], 32)
		flat([tuple(q) for q in outline], -0.05, 0.012, "placard")
	flat(circle(UNIT["button"], 0.22, 16), -0.05, 0.05, "metal", 0.02)
	flat(circle(UNIT["release"], 0.38, 24), -0.05, 0.02, "black")
	flat(circle(UNIT["release"], 0.25, 6), 0.0, 0.06, "metal", 0.02)
	flat(circle(UNIT["release"], 0.14, 6), 0.0, 0.07, "black")
	# the safety handle: a round boss standing off the plate, the lever on it,
	# tapering out to its end, and the nut that holds them
	spec = UNIT["handle"]
	(v0, d0), (v1, d1), (w0, w1), (r, high) = spec["pivot"], spec["end"], spec["wide"], spec["hub"]
	flat(circle((v0, d0), r, 24), -0.05, high, "black", 0.05)
	along = math.atan2(d1 - d0, v1 - v0)
	lever = [(v0 + q * math.cos(along) - w * math.sin(along), d0 + q * math.sin(along) + w * math.cos(along)) for q, w in ((0.0, -w0), (0.35, -w0 * 0.8), (math.hypot(v1 - v0, d1 - d0) - w1, -w1))]
	lever += arc((v1 - w1 * math.cos(along), d1 - w1 * math.sin(along)), w1, math.degrees(along) - 60, math.degrees(along) + 60, 4)
	lever += [(v0 + q * math.cos(along) - w * math.sin(along), d0 + q * math.sin(along) + w * math.cos(along)) for q, w in ((math.hypot(v1 - v0, d1 - d0) - w1, w1), (0.35, w0 * 0.8), (0.0, w0))]
	flat(lever, high - 0.27, high - 0.02, "black", 0.05)
	flat(circle((v0, d0), 0.27, 6), high - 0.05, spec["nut"] - 0.08, "metal", 0.04)
	out.append(turned(on(side, v0, d0, high), way(side, p=1), [(0, 0.14), (spec["nut"] - high - 0.03, 0.14), (spec["nut"] - high, 0.1)], 12) + ("metal",))
	# the brace arms across the unit, each turning in the ring over its hub,
	# the ejector piston through it (pistons)
	arm = UNIT["arm"]
	radius, foot = arm["ring"]
	low = arm["foot"][0][1]   # the hub's underside
	for v in FEET:
		out.append(armed(side, v) + ("steel",))
		out.append(turned(on(side, v, deep - 0.1, MIDDLE), way(side, d=1), [(0, radius), (foot - deep + 0.02, radius), (foot - deep + 0.1, radius - 0.08)], 32) + ("steel",))
		out.append(turned(on(side, v, low - 0.1, MIDDLE), way(side, d=1), [(0, 0.86), (0.13, 0.86)], 28) + ("dark",))
		# the bolt in each side of its hub and the clamp's in each end, the
		# arm's two sides one the other turned round
		along, d, r, high = arm["boss"]
		near, end = max(w for _, w in arm["side"]), arm["side"][-1][0]
		for a in (-1, 1):
			out.append(dome(on(side, v + a * near, d, MIDDLE + a * along), way(side, v=a), r, high) + ("steel",))
			out.append(turned(on(side, v, arm["hole"], MIDDLE + a * (end - 0.1)), way(side, p=a), [(0, 0.17), (0.115, 0.17)], 14) + ("black",))
	# each hook, its finger through the store's lug under its crossbar
	for v in HOOKS:
		toe, skin = 1 if v < UNIT["hook"] else -1, UNIT["top"]
		hook = [(1.3, deep - 0.1), (2.2, deep - 0.1), (2.1, skin - 0.75), (1.75, skin - 0.5), (0.12 - UNIT["finger"], skin - 0.55), (-UNIT["finger"], skin - 0.88), (1.15, skin - 0.94)]
		out.append(prism([(v + toe * a, d) for a, d in hook], lambda a, d: on(side, a, d, MIDDLE - 0.28), lambda a, d, e: on(side, a, d, MIDDLE + 0.28 + e)) + ("steel",))
	# the cross tubes, from the strongback's wall into the inner plate
	spec = UNIT["tubes"]
	for v in spec["at"]:
		r, bore = spec["outer"], spec["inner"] + 0.01
		reach = -wide + 0.15 - tubed(side, v, LAYOUT["wall"]["at"])[0]
		out.append(turned(on(side, v, spec["d"], -wide + 0.15), way(side, p=-1), [(0, r), (reach, r), (reach, bore), (0.3, bore)], 28) + ("paint",))
		out.append(turned(on(side, v, spec["d"], -wide - 0.1), way(side, p=-1), [(0, bore + 0.02), (0.1, bore + 0.02)], 24) + ("dark",))
	spec = UNIT["arming"]
	for v in (-spec["at"], spec["at"]):
		(p0, p1), (d0, d1), long = spec["across"], spec["d"], spec["long"] / 2
		out.append(prism([(v - long, d0), (v + long, d0), (v + long, d1), (v - long, d1)], lambda a, d: on(side, a, d, p0), lambda a, d, e: on(side, a, d, p1 + e), 0.08) + ("dark",))
	for v, p, long, across in UNIT["data"]:
		out.append(prism(rectangle((v, -p), long, across), lambda a, b: on(side, a, 0.02, b), lambda a, b, e: on(side, a, -0.03 - e, b)) + ("data",))
	return out


def doubled(side):
	# What the smart rack adds to a unit's two end caps: the riveted plates over
	# them, the capped connector on the tail one's face and the round's cable
	# plugged into its end. Its places run aft at -v, as on the starboard unit
	spec, cap, high = UNIT["doubler"], UNIT["cap"]["reach"][1], 0.09 + UNIT["rise"]
	tail, nose = (lambda v, d, p: on(side, -side * v, d, p)), (lambda v, d, p: on(side, side * v, d, p))
	outward = way(side, p=1)
	out = []

	def slab(where, outline, low, top, finish="paint"):
		out.append(prism(outline, lambda v, d: where(v, d, low), lambda v, d, e: where(v, d, top + e)) + (finish,))

	# one plate wraps the tail cap, round its corners, and runs on over the
	# unit's plate in two lobes, the gap between cap and plate closed where it
	# shows between them
	edge = 0.35 + UNIT["rise"]
	section = [(-0.08, -UNIT["wide"] / 2)] + arc((edge - 0.08, high - edge), edge, 180, 90, 6) + arc((cap + 0.06 - edge, high - edge), edge, 90, 0, 6) + [(cap + 0.06, -UNIT["wide"] / 2)]
	aft, fore = spec["sleeve"]
	out.append(prism(section, lambda d, p: tail(aft, d, p), lambda d, p, e: tail(fore, d, p)) + ("paint",))
	for lobe in spec["lobes"]:
		slab(tail, lobe, -0.1, high)
	(upper, lower), gap = spec["lobes"], -UNIT["half"]
	slab(tail, [(fore - 0.1, upper[-1][1] - 0.6), (gap + 0.2, upper[-1][1] - 0.6), (gap + 0.2, lower[0][1] + 0.6), (fore - 0.1, lower[0][1] + 0.6)], -0.25, -0.01)
	for patch in spec["patches"]:
		slab(nose, patch, -0.15, high)
	rivets = spec["rivets"]
	button = lambda at, along: turned(at - along * 0.02 * INCH, along, [(0, rivets["radius"]), (0.1, rivets["radius"]), (0.13, rivets["radius"] - 0.04)], 12) + ("paint",)   # noqa: E731, flat on top
	for where, name in ((tail, "tail"), (nose, "nose")):
		for v, d in rivets[name]:
			out.append(button(where(v, d, high), outward))
	for v, p in rivets["top"]:
		out.append(button(tail(v, -0.08, p), way(side, d=-1)))
	# the connector on the cap's face: its flange, a screw at each corner, the
	# round cap over it and the stud in the cap's middle
	spec = UNIT["socket"]
	(v, d), half, stand = spec["at"], spec["flange"] / 2, high + spec["stand"]
	slab(tail, rectangle((v, d), 2 * half, 2 * half), 0.0, stand, "metal")
	for a in (-1, 1):
		for b in (-1, 1):
			out.append(dome(tail(v + a * spec["screws"], d + b * spec["screws"], stand), outward, 0.13, 0.09, 10) + ("steel",))
	r, tall = spec["cover"], spec["top"] - stand + 0.05
	out.append(turned(tail(v, d, stand - 0.05), outward, [(0, r + 0.03), (0.16, r + 0.03), (0.2, r), (tall - 0.06, r), (tall, r - 0.07)], 32) + ("olive",))
	out.append(turned(tail(v, d, spec["top"] - 0.03), outward, [(0, spec["stud"]), (0.1, spec["stud"]), (0.13, spec["stud"] - 0.04)], 14) + ("metal",))
	# the one on its end: a flange, the barrel with its ring, the cable's nut
	# and shell, along the way the cable leaves
	spec = UNIT["outlet"]
	(v, d), p, half, thick = spec["at"], spec["p"], spec["flange"] / 2, spec["thick"]
	out.append(prism(rectangle((d, p), 2 * half, 2 * half), lambda a, b: tail(v + 0.3, a, b), lambda a, b, e: tail(v - thick, a, b)) + ("metal",))
	x, y, z = spec["aim"]
	aim, start = Vector((x, side * y, z)), tail(v, d, p)
	for (r, low, top), finish in (((spec["barrel"][0], 0.0, spec["barrel"][1]), "olive"), (spec["ring"], "blue")):
		out.append(turned(start + aim.normalized() * low * INCH, aim, [(0, r), (top - low, r)], 28) + (finish,))
	r, low, top = spec["nut"]
	out.append(turned(start + aim.normalized() * low * INCH, aim, [(0, r - 0.06), (0.06, r), (top - low - 0.06, r), (top - low, r - 0.06)], 12) + ("olive",))
	r, far = spec["shell"]
	out.append(turned(start + aim.normalized() * (top - 0.05) * INCH, aim, [(0, r), (0.3, r), (0.34, r - 0.05), (far - top + 0.02, r - 0.05), (far - top + 0.05, r - 0.08)], 28) + ("olive",))
	# the cord that keeps the connector's cap, from its stud round to the end
	(a, b), crown = UNIT["socket"]["at"], UNIT["socket"]["top"]
	out.append(hose(curved([tail(*q) for q in ((a, b, crown + 0.12), (a - 0.7, b + 0.02, crown + 0.2), (a - 2.0, b - 0.15, crown - 0.1), (v - 0.25, b - 0.35, crown - 1.0), (v - 0.32, b - 0.3, -0.7))], 5), 0.045, 6) + ("white",))
	out.append(turned(tail(a - 0.18, b, crown + 0.13), way(side, v=side), [(0, 0.09), (0.35, 0.09)], 10) + ("metal",))
	return out


def armed(side, v):
	# A sway brace arm across a unit: a squared hub drawn in to a narrow end
	# either way, arched over it, its edges eased; a section at each corner of
	# the lines it runs between
	spec = UNIT["arm"]
	wide, top, foot = (np.array(spec[k]).T for k in ("side", "top", "foot"))
	across = sorted({round(a * q, 4) for line in (wide, top, foot) for q in line[0] for a in (-1, 1)})
	sections = []
	for a in across:
		high, low = (float(np.interp(abs(a), *line)) for line in (top, foot))
		ahead, behind = (float(np.interp(q, *wide)) for q in (a, -a))   # its far side is its near one turned round
		ease = 0.09
		loop = [(-behind, high + ease), (-behind + ease, high), (ahead - ease, high), (ahead, high + ease), (ahead, low - ease), (ahead - ease, low), (-behind + ease, low), (-behind, low - ease)]
		sections.append([on(side, v + b, d, MIDDLE + a) for b, d in loop])
	n, m = len(sections[0]), len(sections)
	return [q for s in sections for q in s], [tuple(range(n)), tuple(range((m - 1) * n, m * n))] + [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)]


def bracing(side, name):
	# A unit's four sway brace pads, as they stand with no store hung: a screw
	# through each end of the brace arms with a swivelling cup, sliding down
	# onto the store
	spec, arm = UNIT["pads"], UNIT["arm"]
	out = []
	seat, tilt = spec["rest"], math.radians(spec["tilt"])
	foot, cup = arm["foot"][-1][1], spec["cup"]   # the arm's underside there
	for v in FEET:
		for a in (-1, 1):
			p = MIDDLE + a * arm["reach"]
			facing = way(side, d=math.cos(tilt), p=-a * math.sin(tilt))
			# the screw runs down to the ball its cup swivels on
			ball = seat - 0.52 * math.cos(tilt)
			out.append(turned(on(side, v, spec["head"], p), way(side, d=1), [(0, spec["screw"] - 0.05), (0.05, spec["screw"]), (ball - spec["head"], spec["screw"])], 16) + ("steel",))
			out.append(turned(on(side, v, foot - 0.02, p), way(side, d=1), [(0, 0.4), (0.14, 0.4), (0.2, 0.34)], 18) + ("steel",))
			out.append(turned(on(side, v, seat, p) - facing * spec["tall"] * INCH, facing, [(0, 0.3), (0.06, 0.39), (0.3, 0.42), (0.42, 0.5), (0.55, cup - 0.09), (spec["tall"] - 0.08, cup), (spec["tall"], cup)], 24) + ("steel",))
	node(name, out)


def braced(across):
	# How far below a hung store's upper surface its skin lies under the pads,
	# for one `across` inches wide; and, at 0, where the pads rest with none
	reach = UNIT["arm"]["reach"]
	if not across:
		return UNIT["pads"]["rest"] - UNIT["top"]
	return across / 2 - math.sqrt((across / 2) ** 2 - reach ** 2)


def pistons(side, name):
	# A unit's two ejector pistons, down through the brace arms' hubs as they
	# stand with no store hung
	spec, low = UNIT["piston"], UNIT["arm"]["foot"][0][1]   # low, the hub's underside
	(stout, thin), step, end = spec["radius"], spec["step"], spec["end"]
	out = []
	for v in FEET:
		out.append(turned(on(side, v, low - 0.05, MIDDLE), way(side, d=1), [(0, stout), (step - low, stout), (step - low + 0.05, stout - 0.05)], 28) + ("metal",))
		out.append(turned(on(side, v, step - 0.05, MIDDLE), way(side, d=1), [(0, thin), (end - step, thin), (end - step + 0.05, thin - 0.05), (end - step + 0.05, thin - 0.16), (end - step - 0.1, thin - 0.2)], 24) + ("metal",))
	node(name, out)


def tailpiece():
	# What stands on the tail fairing: the umbilical's receptacle and, each
	# side, the arm that holds the rocket harness, its link, cable and plug
	out = []
	spec = LAYOUT["tail"]["umbilical"]
	x, tall = spec["at"], spec["tall"]
	out.append(turned(place(x, 0, -0.5), Vector((0, 0, 1)), [(0, spec["collar"]), (0.6, spec["collar"]), (0.68, spec["collar"] - 0.08)], 28) + ("metal",))
	out.append(turned(place(x, 0, -0.4), Vector((0, 0, 1)), [(0, spec["core"]), (0.4 + tall, spec["core"]), (0.4 + tall, spec["core"] - 0.12), (0.25 + tall, spec["core"] - 0.12)], 24) + ("black",))
	spec, lead = LAYOUT["tail"]["arm"], LAYOUT["tail"].get("harness")
	(x0, y0), (x1, y1), top = spec["root"], spec["end"], spec["top"]
	(t0, t1), (a0, a1), (x2, y2, z2) = spec["tall"], spec["thick"], spec["bracket"]
	(height, reach, radius), (eye, long), clamp = spec["pin"], spec["eye"], spec["clamp"]
	box = lambda x, y, low, high, aft, out: [(x, y, low), (x, y, high), (x - aft, y + out, high), (x - aft, y + out, low)]
	for side in (LEFT, RIGHT):
		sided = lambda corners: [(x, side * y, z) for x, y, z in corners]
		out.append(lofted([sided(box(x0, y0 - 0.2, top - t0, top, a0, 0.0)), sided(box(x1, y1, top - t1, top, a1, 0.0))]) + ("paint",))
		# the bracket's wall, in and aft down to the fairing
		out.append(lofted([sided(box(x0, y0, tailtop(x0, y0) - 0.6, top, a0, 0.1)), sided(box(x2, y2, tailtop(x2, y2) - 0.4, z2, 0.35, 0.8))]) + ("paint",))
		pin = lambda along: place(x1 - a1 / 2, side * (y1 + along), height)
		across = Vector((0, side, 0))
		out.append(peg(pin(-0.2), across, radius, reach + 0.2, 14) + ("black",))
		for along, wide, thin in ((0.02, 0.3, 0.12), (reach - 0.12, 0.27, 0.07)):
			out.append(turned(pin(along), across, [(0, wide), (thin, wide)], 16) + ("dark",))
		# the harness's link on the pin, its clamp round the cable
		out.append(turned(pin(0.22), across, [(0, eye - 0.06), (0.06, eye), (long - 0.06, eye), (long, eye - 0.06)], 22) + ("paint",))
		rib = 0.22 + long / 2
		if "holder" in LAYOUT["tail"]:
			out += umbilical(side, x1 - a1 / 2, y1 + rib, y1 + reach, height)
			continue
		out.append(lofted([[(x1 - a1 / 2 + a, side * (y1 + rib + b), height + h) for a, b in ((-0.2, -w), (0.2, -w), (0.2, w), (-0.2, w))] for h, w in ((-0.2, 0.2), (clamp - height, 0.16))]) + ("paint",))
		for along, wide, thin in ((rib - 0.75, 0.42, 0.32), (rib + 0.3, 0.3, 0.3)):
			out.append(turned(pin(along) + Vector((0, 0, (clamp - height) * INCH)), across, [(0, wide - 0.08), (0.08, wide), (thin, wide)], 18) + ("dark",))
		out.append(peg(pin(rib - 0.8) + Vector((0, 0, (clamp - height) * INCH)), across, 0.14, 1.45, 10) + ("metal",))
		px, py, pz = x1 - a1 / 2, y1 + 1.55, clamp - 0.85
		plug = place(px, side * py, pz)
		out.append(turned(plug, Vector((0, 0, -1)), [(0, 0.4), (0.3, 0.5), (0.5, lead["plug"]), (1.9, lead["plug"]), (1.95, lead["plug"] - 0.1), (2.3, lead["plug"] - 0.1)], 20) + ("black",))
		out.append(turned(plug + Vector((0, 0, -1.0 * INCH)), Vector((0, 0, -1)), [(0, lead["plug"] + 0.07), (0.3, lead["plug"] + 0.07)], 20) + ("metal",))
		middle = UNIT["corner"][0] - UNIT["wide"] * 0.6
		knots = [(-17.4, middle, -2.6), (-19.0, middle - 0.05, -2.5), (-21.2, middle - 0.15, -2.0),   # out of the unit's end
			 (px + 0.5, py - 1.6, clamp - 0.9), (px, py - 0.95, clamp), (px, py - 0.25, clamp - 0.1), (px, py, pz + 0.05), (px, py, pz - 0.45)]
		out.append(hose(curved([place(x, side * y, z) for x, y, z in knots]), lead["hose"]) + ("black",))
		for x, y in LAYOUT["tail"]["bolts"]:
			at = tailtop(x, y)
			out.append(prism(circle((x, side * y), 0.3, 6), lambda a, b: place(a, b, at - 0.15), lambda a, b, e: place(a, b, at + 0.22 + e), 0.05) + ("metal",))
	return out


def umbilical(side, x, y, end, height):
	# The smart rack's cable to its round, and what holds its plug when the
	# round has gone: a link on the arm's pin (its middle at x, y and `height`,
	# its head `end` inches out), the fork on the link's bolt, the plug between
	# the fork's feet, over the connector of a store the unit holds, and the
	# cable from the tail cap's end, which turns back on itself to it
	spec, cable = LAYOUT["tail"]["holder"], LAYOUT["tail"]["cable"]
	out = []
	forward = Vector((1, 0, 0))
	bolt, plug = height - spec["drop"], cable["plug"]
	aft = value(SPEC["hooks"]["spacing"]) / 2 + value(SPEC["connector"])   # of the hooks' middle: v runs aft on the port unit
	mouth, up = on(side, UNIT["hook"] + side * aft, plug["mouth"], MIDDLE), way(side, d=-1)

	def hung(a, z, b=0.0):
		# a place on the fork: `a` ahead of its middle, which runs from the
		# link's bolt down the plug's, `b` out from it
		foot = mouth + up * ((z - (mouth.z / INCH + CG[2])) / up.z) * INCH
		share = min(1.0, (z - bolt) / (spec["pivot"][1] - bolt))
		return place(x + (foot.x / INCH + CG[0] - x) * share + a, side * (y + (side * foot.y / INCH - y) * share + b), z)

	out.append(lofted([[(x + a * r, side * (y + b * w), z) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for z, r, w in ((height - 0.2, 0.2, 0.18), (bolt + 0.55, 0.17, 0.2), (bolt + 0.1, 0.25, 0.3))]) + ("paint",))
	out.append(turned(hung(-0.27, bolt), forward, [(0, spec["lug"]), (0.54, spec["lug"])], 20) + ("paint",))
	near, far, r = spec["ears"]
	thick = spec["thick"] / 2
	for a in (-1, 1):
		ear = arc((0.0, 0.0), r, 0, 180, 10) + [(-thick, -0.7), (thick, -0.7)]
		out.append(prism(ear, lambda b, z: hung(a * near, bolt + z, b), lambda b, z, e: hung(a * far, bolt + z, b)) + ("paint",))
	r, half, head = spec["bolt"]
	out.append(peg(hung(-half, bolt), forward, r, 2 * half, 12) + ("metal",))
	for a in (-1, 1):
		out.append(turned(hung(a * far, bolt), forward * a, [(0, head), (0.16, head), (0.18, head - 0.05)], 6) + ("metal",))
	line = [tuple(q) for q in spec["half"]]
	fork = line + [(-a, z) for a, z in reversed(line) if a]
	out.append(prism(fork, lambda a, z: hung(a, z, -thick), lambda a, z, e: hung(a, z, thick)) + ("paint",))
	# the plug: its nut, open below round the store's connector, its ribbed body
	# on the fork's two pins, and its neck
	(nut, top), (body, crown), (neck, tip), (bore, deep) = plug["nut"], plug["body"], plug["neck"], plug["bore"]
	out.append(turned(mouth, up, [(deep, bore), (0, bore + 0.02), (0, nut - 0.04), (0.05, nut), (0.14, nut), (0.17, nut - 0.05), (top - 0.17, nut - 0.05), (top - 0.14, nut), (top - 0.03, nut), (top, nut - 0.04)], 28) + ("olive",))
	out.append(turned(mouth + up * (deep - 0.12) * INCH, up, [(0, bore - 0.02), (0.2, bore - 0.02)], 24) + ("black",))
	ribs = [(top - 0.05, body - 0.05)] + [(top + (crown - top) * (i + share) / 5, body - sunk) for i in range(5) for share, sunk in ((0.1, 0.0), (0.6, 0.0), (0.75, 0.05), (0.95, 0.05))]
	out.append(turned(mouth, up, ribs + [(crown, neck), (tip, neck - 0.1)], 28) + ("black",))
	pivot, z = spec["pivot"]
	for a in (-1, 1):
		out.append(peg(hung(a * (body - 0.2), z), forward * a, pivot, 1.62 - body + 0.2, 12) + ("steel",))
	run = cable["run"]
	steps = 6
	path = curved([place(a, side * b, z) for a, b, z, _ in run], steps)
	radii = [run[i][3] + (run[i + 1][3] - run[i][3]) * k / steps for i in range(len(run) - 1) for k in range(steps)] + [run[-1][3]]
	out.append(tapering(path, radii) + ("black",))
	for knot in cable["tape"]:
		here = slice(knot * steps - 1, knot * steps + 1)
		out.append(tapering(path[here], [r + 0.02 for r in radii[here]]) + ("white",))
	# the cord from the arm pin's head, slack, to the arm
	out_, r = spec["lanyard"]
	(x0, y0), (x1, y1) = LAYOUT["tail"]["arm"]["root"], LAYOUT["tail"]["arm"]["end"]
	share = (out_ - y0) / (y1 - y0)
	back = x0 + (x1 - x0) * share - 0.3
	low = LAYOUT["tail"]["arm"]["top"] - np.interp(share, (0, 1), LAYOUT["tail"]["arm"]["tall"])
	cord = [place(a, side * b, z) for a, b, z in ((x, end - 0.05, height), (x + 0.45, end - 0.05, height - 0.35), (x + 0.95, end - 0.7, height - 1.5), (x + 1.1, end - 1.8, height - 1.9), (x + 1.0, out_ + 0.25, low - 0.7), (back, out_, low + 0.1))]
	line = curved(cord, 5)
	out.append(hose(line, r, 6) + ("metal",))
	for at in (6, -5):
		out.append(tapering(line[at : at + 3], [2.2 * r] * 3, 8) + ("metal",))
	return out


# The least gap between the atlas's islands and the least width of one, texels
GAP, LEAST = 4, 3
# How much finer than the rest a finish's islands are laid
DENSITY = {"data": 1.6, "placard": 3.5, "metal": 0.8, "steel": 0.8, "dark": 0.5, "black": 0.7}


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


# The sharpest point an island ends in, degrees
POINT = 12


def pointed(o):
	# Widens each of a part's islands that ends in a sharper point, across its
	# longest side: along a sharper one no texel's middle lies on the island for
	# further than the gap to the next, whose margin would run under its tip
	layer = o.data.uv_layers.active.data
	for island in mesh_utils.mesh_linked_uv_islands(o.data):
		loops = [i for p in island for i in o.data.polygons[p].loop_indices]
		spots = [layer[i].uv.copy() for i in loops]
		hull = [Vector(p) for p in islands.outline(spots)]
		sides = [b - a for a, b in zip(hull, hull[1:] + hull[:1])]
		point = min((math.pi - abs(a.angle_signed(b)) for a, b in zip(sides, sides[1:] + sides[:1]) if a.length > 1e-9 and b.length > 1e-9), default=math.pi)
		if not 1e-6 < point < math.radians(POINT):
			continue
		across = max(sides, key=lambda side: side.length).orthogonal().normalized()
		for i, spot in zip(loops, spots):
			layer[i].uv = spot + across * across.dot(spot) * (math.tan(math.radians(POINT)) / math.tan(point) - 1)


def unwrap(parts, size):
	# Unique UVs: every face projected flat by its direction, every island
	# brought to one texel, then to its finish's own (DENSITY), and packed for
	# an atlas `size` texels across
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


def atlas(folder=None, keep=None):
	# The atlas: every part's UVs unique, the bakes, then paint.py's colour and
	# surface over them. With a cache folder, the UVs and bakes come from there when a
	# build has seen everything they come from (../cache.py); with `keep`, the
	# bakes are saved there too
	size = LAYOUT["atlas"]
	parts = sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name)
	for o in parts:
		o.pass_index = painting.PARTS[o.name]
	key = cache.Key(KIND)
	key.meshes(parts)
	key.add([size, SAMPLES, GAP, LEAST, MARGIN, POINT], DENSITY, FINISHES, {o.name: o.pass_index for o in parts})
	key.code(bakes, baked, spread, unwrap, packed, stretched, pointed, islands.outline, islands.narrowest, islands.unfolded, islands.flat_faces, islands.folded, islands.astray)
	made = cache.fetch(folder, KIND, key, parts, lambda: bakes(parts, size))
	where = made["where"].astype(np.float64)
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
	out, surface = painting.colour(LAYOUT, CG, CANT, finish, shade, where, normal, texel)
	folder = Path(tempfile.mkdtemp())
	images = {}
	for name, pixels in (("paint", painting.encoded(out)), ("surface", surface)):
		# the surface without loss: a JPEG keeps metalness worst
		file = folder / (name + (".png" if name == "surface" else ".jpg"))
		painting.Image.fromarray((pixels[::-1] * 255 + 0.5).astype(np.uint8)).save(file, **({} if name == "surface" else {"quality": 92, "subsampling": 0}))
		images[name] = bpy.data.images.load(str(file))
		images[name].pack()
		images[name].name = name
	images["surface"].colorspace_settings.name = "Non-Color"
	dressed(parts, images)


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


def points():
	# The points file: the frame, the joints and the places the engine and the
	# server need. A seat is a hung store's: the middle of its lugs' line on
	# its upper surface, the way it faces and the way its lugs point
	out = {
		"length": round(value(SPEC["length"]) * INCH, 5), "width": round(value(SPEC["width"]) * INCH, 5),
		"nose": exported(place(LAYOUT["ends"][0], 0, -2.2)), "tail": exported(place(LAYOUT["ends"][1], 0, -2.0)), "gravity": exported(place(*CG)),
		"mount": exported(place(0, 0, 0)), "lugs": [exported(place(x, 0, 0)) for x in LUGS],
		"seats": {name: {"top": exported(on(side, UNIT["hook"], UNIT["top"], MIDDLE)), "forward": [1.0, 0.0, 0.0], "up": exported(way(side, d=-1))} for name, side in (("left", LEFT), ("right", RIGHT))},
	}
	about = "at the centre of gravity: on the middle plane, 15.5 in aft of the forward lug; the places inside the build are inches from midway between the lugs, on the crown"
	return {"frame": {"origin": {"station": round(CG[0], 4), "height": round(CG[2], 4), "about": about}}, "joints": dict(sorted(JOINTS.items())), "points": out}


def main():
	folder, keep = option("--cache"), option("--bakes")
	out = [a for a in ARGS[1:] if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	node("body", strongback() + [nosed() + ("paint",), tailed() + ("paint",)] + unit(LEFT) + unit(RIGHT) + tailpiece(), crease=32)
	widths = [0.0] + [w for w in np.arange(value(SPEC["stores"]["smallest"]) - 1, value(SPEC["stores"]["largest"]) + 2.5, 1.0)]
	for name, side in (("brace_left", LEFT), ("brace_right", RIGHT)):
		bracing(side, name)
		JOINTS[name] = {"motion": "slide", "axis": exported(way(side, d=1)), "drive": f"braces.{name[6:]}", "keys": [[round(w * INCH, 5), round((braced(w) - braced(0)) * INCH, 5) if w else 0] for w in widths]}
	for name, side in (("piston_left", LEFT), ("piston_right", RIGHT)):   # up to the store's top under one of any width
		pistons(side, name)
		JOINTS[name] = {"motion": "slide", "axis": exported(way(side, d=1)), "drive": f"braces.{name[7:]}", "keys": [[0, 0], [round(widths[1] * INCH, 5), round((UNIT["top"] - UNIT["piston"]["end"]) * INCH, 5)]]}
	if "--whole" not in sys.argv:
		hidden.remove([o for o in bpy.data.objects if o.type == "MESH"], lambda o: o.name if o.name in JOINTS else None)
	if "--draft" not in sys.argv:
		atlas(folder, keep)
	for o in bpy.data.objects:   # the atlas's own mark, no use to the engine
		if o.type == "MESH" and "wrap" in o.data.attributes:
			o.data.attributes.remove(o.data.attributes["wrap"])
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False)
	Path(out[1]).write_text(json.dumps(points(), indent="\t") + "\n")


if __name__ == "__main__":
	main()
