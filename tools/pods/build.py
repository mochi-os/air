# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the AN/AAQ-28 Litening targeting pod for Air (claude/plans/
# air-ground.md, Model files) from nothing on each run: every number comes
# from facts.json, the cited sizes and the layout measured on the photos.
# Writes the model as glTF binary and its points file: true metres in the
# engine's axes (x forward, y up toward the lugs, z to the right), origin on
# the axis midway between the lugs. Stations are inches aft of the nose's tip.
#
# The pod comes in two hands: its cooling duct, side door and latches are on
# its left (`litening-left`, the Marines' F/A-18s') or its right (`litening-right`);
# its nose and turret are the same on both. `litening-british` is the first in the
# Royal Air Force's near-black coat with its coloured labels (layout.coats), as
# its Typhoons carry it.
#
# Nodes: `body`; `nose`, the section ahead of the ring joint, which rolls about
# the pod's axis on the `roll` drive (degrees, its top toward the right);
# `ball`, the turret in it, which pitches on the `pitch` drive (degrees its
# line of sight has come from its stow, round under the pod toward ahead); and
# the ball's two panes, `pane_laser` and `pane_infrared`, a flat face each.
#
# `litening-pylon` builds the short pylon that holds the pod off the F/A-18C's left
# cheek (`pylon`, one node), in the pod's own frame as it hangs there, so both
# go on the jet by one place; its points file has that place, and the one the
# pod hangs at on the centreline, in the jet's axes (`stations`).
#
# The paint is an atlas (layout.atlas texels a side) baked over every part but
# the panes: each finish's colour and what paint.py lays over them, and their
# ambient occlusion, roughness and metalness in an image of their own. The
# painted build wears `paint` on every part, `glass` on the laser's pane and
# `infrared` on the other; --draft skips the atlas and keeps a material to each
# finish. --cache DIR keeps the atlas's UVs and bakes there between builds
# (../cache.py). --facts FILE builds from another facts file; --whole keeps the
# hidden faces, every part a closed solid; --bakes FILE keeps the bakes for a
# look at the paint without Blender.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- KIND OUT.glb OUT.json [--draft] [--cache DIR] [--facts FILE] [--whole] [--bakes FILE]   (KIND: litening-left, litening-right, litening-british or litening-pylon)
import json, math, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np
from bpy_extras import mesh_utils
from mathutils import Vector
from mathutils.bvhtree import BVHTree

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


KIND = ARGS[0]
HAND = {"litening-left": -1, "litening-right": 1, "litening-british": -1, "litening-pylon": -1}[KIND]   # the duct's side: -1 the pod's left, 1 its right; the pylon's pod's
SPEC = FACTS["litening"]
LAYOUT = painting.worn(painting.plain(FACTS["layout"]), KIND)
FINISHES = painting.finishes(LAYOUT)
SURFACES = LAYOUT["surfaces"]
NODES, HINGES, JOINTS, MATERIALS, PARENTS = {}, {}, {}, {}, {}
LENGTH, SKIN = value(SPEC["length"]), value(SPEC["diameter"]) / 2
LUGS = [LAYOUT["lug"], LAYOUT["lug"] + value(SPEC["lugs"]["spacing"])]
CG = LAYOUT["gravity"]
BALL = LAYOUT["ball"]
SIDES = 96   # the round skins' facets


def side(up):
	# A body's roll from the top toward the right (degrees), from one given up
	# from the middle of the duct's side
	return HAND * (90 - up)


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


def dome(centre, direction, radius, crown, sides=12):
	# A round-headed screw from `centre` (Blender's axes), its foot sunk 0.02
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


def rectangle(centre, wide, tall):
	(x, y), w, h = centre, wide / 2, tall / 2
	return [(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)]


# How a face is laid out in the atlas and how it is shaded (its `wrap` mark):
# projected flat and shaded by its mesh; or a round skin, unrolled and shaded
# as the true surface it stands for, however it is cut up: about the pod's
# axis (the body's skin, the nose section's, the duct's), or about the turret's
FLAT, ROUND, HULL, TURRET, TUBE = 0, 1, 2, 3, 4


def built(vertices, faces, marks=None):
	# A closed piece as a mesh object facing outward, its faces' marks with it
	data = bpy.data.meshes.new("piece")
	data.from_pydata([Vector(v) for v in vertices], [], faces)
	if marks is not None:
		data.attributes.new("mark", "INT", "FACE").data.foreach_set("value", marks)
	bm = bmesh.new()
	bm.from_mesh(data)
	turned(bm, "a piece")
	bm.to_mesh(data)
	bm.free()
	obj = bpy.data.objects.new("piece", data)
	bpy.context.scene.collection.objects.link(obj)
	return obj


def turned(bm, name):
	# Each closed island's faces outward, by its own signed volume
	bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
	for island in hidden.pieces(bm):
		if any(len(e.link_faces) != 2 for f in island for e in f.edges):
			raise ValueError(f"{name}: a piece near {[round(c / INCH, 2) for c in island[0].calc_center_median()]} in is not closed")
		if sum(a.co.dot(b.co.cross(c.co)) for f in island for a, b, c in ((f.verts[0], f.verts[i], f.verts[i + 1]) for i in range(1, len(f.verts) - 1))) < 0:
			bmesh.ops.reverse_faces(bm, faces=island)


def whole(piece):
	# A piece with a finish and a wrap for each of its faces
	vertices, faces, finish, *wrap = piece
	wrap = wrap[0] if wrap else FLAT
	return vertices, faces, finish if isinstance(finish, list) else [finish] * len(faces), wrap if isinstance(wrap, list) else [wrap] * len(faces)


def merged(pieces):
	# Pieces as one, each still closed by itself
	vertices, faces, finishes, wraps = [], [], [], []
	for v, f, finish, wrap in map(whole, pieces):
		faces += [tuple(len(vertices) + i for i in face) for face in f]
		vertices += v
		finishes += finish
		wraps += wrap
	return vertices, faces, finishes, wraps


def joined(piece, other, operation):
	# What is left of a piece less another ("DIFFERENCE"), or the two as one
	# solid ("UNION"): each face of the outcome keeps the finish and wrap of
	# the face it is part of, a cut's walls the cutter's
	table, objects = [], []
	for vertices, faces, finishes, wraps in map(whole, (piece, other)):
		marks = []
		for look in zip(finishes, wraps, strict=True):
			if look not in table:
				table.append(look)
			marks.append(table.index(look))
		objects.append(built(vertices, faces, marks))
	modifier = objects[0].modifiers.new("cut", "BOOLEAN")
	modifier.operation, modifier.solver, modifier.object = operation, "EXACT", objects[1]
	evaluated = objects[0].evaluated_get(bpy.context.evaluated_depsgraph_get())
	made = evaluated.to_mesh()
	bm = bmesh.new()
	bm.from_mesh(made)
	evaluated.to_mesh_clear()
	bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
	bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7)
	mark = bm.faces.layers.int["mark"]
	bm.verts.index_update()
	vertices, faces, looks = [v.co.copy() for v in bm.verts], [tuple(v.index for v in f.verts) for f in bm.faces], [table[f[mark]] for f in bm.faces]
	bm.free()
	for o in objects:
		data = o.data
		bpy.data.objects.remove(o)
		bpy.data.meshes.remove(data)
	return vertices, faces, [look[0] for look in looks], [look[1] for look in looks]


def node(name, pieces, crease=30, origin=None):
	# An object of closed pieces (whole()), shaded smooth but across edges
	# whose faces turn `crease` degrees or more. Its origin is the body's, or
	# `origin` (Blender's axes, metres), the hinge its joint turns it about.
	# Every node rests unrotated. Pieces are never welded to each other: two
	# plates meeting corner to corner stay two
	origin = origin or Vector()
	vertices, faces, finishes, wraps = merged(pieces)
	data = bpy.data.meshes.new(name)
	data.from_pydata([Vector(v) - origin for v in vertices], [], faces)
	names = sorted(set(finishes))
	for n in names:
		data.materials.append(material(n))
	for polygon, n in zip(data.polygons, finishes, strict=True):
		polygon.material_index = names.index(n)
	data.attributes.new("wrap", "INT", "FACE").data.foreach_set("value", wraps)
	bm = bmesh.new()
	bm.from_mesh(data)
	turned(bm, name)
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


def faired(o):
	# Shades a part's round skins as the true surfaces they stand for: a
	# corner a cut leaves in the middle of a facet would shade as the facet
	mesh, origin = o.data, HINGES[o.name]
	normals = [Vector(n.vector) for n in mesh.corner_normals]
	wrap = mesh.attributes["wrap"].data
	for polygon in mesh.polygons:
		mark = wrap[polygon.index].value
		if mark == FLAT:
			continue
		for i in polygon.loop_indices:
			p = mesh.vertices[mesh.loops[i].vertex_index].co + origin
			if mark in (ROUND, TUBE):
				radial = Vector((0, p.y, p.z)).normalized()
				if mark == ROUND:
					station, up = CG - p.x / INCH, math.degrees(math.atan2(p.z, -HAND * p.y))
					ends = station - 0.05, min(station + 0.05, LENGTH)
					radial.x = (skin(ends[1], up) - skin(ends[0], up)) / (ends[1] - ends[0])
			else:
				middle = local(BALL["centre"], 0, 0).x
				radial = Vector((p.x - middle if mark == TURRET or p.x > middle else 0.0, p.y, p.z))
			normals[i] = radial.normalized()
	mesh.normals_split_custom_set(normals)


def place(station, out, up):
	# Blender's axes from a station, inches toward the duct's side and inches up
	return local(station, HAND * out, up)


def tangent(station, along, high, up):
	# Blender's axes from a station, inches along the skin (up it) and inches
	# off the axis, at a roll given up from the duct's side
	a = math.radians(up)
	return place(station, high * math.cos(a) - along * math.sin(a), high * math.sin(a) + along * math.cos(a))


def ring(radius, sides=24):
	return circle((0, 0), radius, sides)


def lathe(path, sides, spot, finish):
	# A closed body of revolution: a path of (along, off) from the axis back to
	# it, `spot` answering a place from (along, across, across); its finish, or
	# one for each stretch
	vertices, made, faces, finishes = [], [], [], []
	for along, off in path:
		first = len(vertices)
		vertices += [spot(along, 0, 0)] if off <= 1e-9 else [spot(along, off * math.cos(2 * math.pi * i / sides), off * math.sin(2 * math.pi * i / sides)) for i in range(sides)]
		made.append(list(range(first, len(vertices))))
	for k, (a, b) in enumerate(zip(made, made[1:])):
		for i in range(sides):
			j = (i + 1) % sides
			if len(a) == len(b) == 1:
				continue
			faces.append((a[0], b[j], b[i]) if len(a) == 1 else (a[i], a[j], b[0]) if len(b) == 1 else (a[i], a[j], b[j], b[i]))
			finishes.append(finish if isinstance(finish, str) else finish[k])
	return vertices, faces, finishes


def ringed(outer, inner, low, high, spot, finish, sides=24):
	# A round collar, open through its middle down to `low`
	return lathe([(low, 0), (low, outer), (high, outer), (high, inner), (low + 0.05, inner), (low + 0.05, 0)], sides, spot, [finish] * 3 + ["black"] * 2)


def patch(station, up, low, high, finish, corner=0.0, bevel=0.0, step=3.0):
	# A curved plate lying round the body, a rectangle of stations and rolls up
	# from the duct's side, its corners rounded
	return (*(lambda v, f, w: (v, f, finish, w))(*sheet([(side(u), a, b) for u, a, b in columns(station, up, high, corner, step)], low, high, bevel)),)


def outlined(rows, low, high, finish):
	# As patch(), its fore and aft edges given at each roll
	v, f, w = sheet([(side(u), a, b) for u, a, b in rows], low, high)
	return v, f, finish, w


def boxed(station, out, up, finish):
	# A plain box between two stations, two distances toward the duct and two up
	return (*prism([(station[0], out[0]), (station[1], out[0]), (station[1], out[1]), (station[0], out[1])],
		lambda s, z: place(s, z, up[0]), lambda s, z, d: place(s, z, up[1] + d)), finish)


# The turret


def drum(radius, right, left, finish, wrap):
	# A sphere about the turret's middle cut flat by two planes across its axis
	first, last = math.degrees(math.asin(-left / radius)), math.degrees(math.asin(right / radius))
	steps = math.ceil((last - first) / 3.75)
	tilts = [first + (last - first) * i / steps for i in range(steps + 1)]
	rows = [(radius * math.sin(math.radians(t)), radius * math.cos(math.radians(t))) for t in tilts]
	rows = [(rows[0][0], 0.0)] + rows + [(rows[-1][0], 0.0)]
	vertices, faces, finishes = lathe(rows, SIDES, lambda across, a, b: local(BALL["centre"] - a, across, b), finish)
	return vertices, faces, finishes, [wrap if SIDES <= i < len(faces) - SIDES else FLAT for i in range(len(faces))]


def looked(ahead, right, up):
	# Blender's axes from inches ahead along the turret's line of sight, to its
	# right and above it, the turret stowed
	a = math.radians(BALL["stow"])
	return local(BALL["centre"] - (ahead * math.cos(a) + up * math.sin(a)), right, up * math.cos(a) - ahead * math.sin(a))


class Window:
	# One of the turret's two windows: its place on the ball, its pane's
	# outline (inches right and up in the pane's own plane) and how far out
	def __init__(self, name):
		self.name, self.spec = name, LAYOUT[name]
		self.radius = self.spec["radius"]
		self.plane = math.sqrt(BALL["radius"] ** 2 - self.radius ** 2)   # where a flat cut leaves a circle of that radius
		a, u = math.radians(self.spec["across"]), math.radians(self.spec["up"])
		self.axis = Vector((math.cos(u) * math.cos(a), math.cos(u) * math.sin(a), math.sin(u)))
		self.right = Vector((-math.sin(a), math.cos(a), 0))
		self.high = Vector((-math.sin(u) * math.cos(a), -math.sin(u) * math.sin(a), math.cos(u)))

	def at(self, depth, across, up):
		return looked(*(self.axis * (self.plane + depth) + self.right * across + self.high * up))

	def outline(self, inset=0.0):
		out = circle((0, 0), self.radius - inset, 72)
		for bearing, off in self.spec.get("flats", []):
			n = (math.cos(math.radians(bearing)), math.sin(math.radians(bearing)))
			out = clipped(out, n, off - inset)
		return out

	def well(self):
		# What is cut from the ball: its skin outside the pane's plane, and the
		# hollow behind it
		return (*prism(self.outline(), lambda x, y: self.at(self.bottom(x, y), x, y), lambda x, y, d: self.at(1.5, x, y)), self.spec["inside"])

	def bottom(self, across, up):
		# How far behind the pane's plane the hollow ends: on a floor as flat as
		# the pane, or on one square to the turret's line of sight
		if "floor" not in self.spec:
			return -self.spec["depth"]
		return (self.spec["floor"] - self.right.x * across - self.high.x * up) / self.axis.x - self.plane

	def pane(self):
		outline = self.outline(0.005)
		return [self.at(-0.03, x, y) for x, y in outline]


def clipped(outline, normal, off):
	# A convex outline less what lies further than `off` along `normal`
	out = []
	for a, b in zip(outline, outline[1:] + outline[:1]):
		p, q = a[0] * normal[0] + a[1] * normal[1] - off, b[0] * normal[0] + b[1] * normal[1] - off
		if p <= 0:
			out.append(a)
		if p * q < 0:
			t = p / (p - q)
			out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
	return [p for p, q in zip(out, out[1:] + out[:1]) if math.dist(p, q) > 1e-4]


WINDOWS = [Window("laser"), Window("infrared")]


def lens(spot, radius, floor, front, sunk=0.12):
	# A round lens in its barrel, `sunk` behind the barrel's front: `spot`
	# answers a place from (out, across, up) of its middle
	path = [(floor - 0.02, 0), (floor - 0.02, radius), (front, radius), (front, radius * 0.9), (front - sunk, radius * 0.86)]
	path += [(front - sunk + radius * 0.16 * math.sin(math.radians(t)), radius * 0.86 * math.cos(math.radians(t))) for t in (22, 45, 67)] + [(front - sunk + radius * 0.16, 0)]
	return lathe(path, 32, spot, ["black"] * 4 + ["lens"] * 4)


def bench():
	# What stands on the laser window's floor, facing along the line of sight
	optics, floor = LAYOUT["optics"], LAYOUT["laser"]["floor"]

	def about(right, up):
		return lambda ahead, x, y: looked(ahead, right + x, up + y)

	def disc(right, up, radius, low, high, sides, finish):
		return lathe([(low - 0.02, 0), (low - 0.02, radius), (high, radius), (high, 0)], sides, about(right, up), finish)

	def block(right, up, wide, tall, front, finish, bevel=0.0):
		return (*prism(rectangle((right, up), wide, tall), lambda x, y: looked(floor - 0.02, x, y), lambda x, y, d: looked(front + d, x, y), bevel), finish)
	pieces = [lens(about(x, y), r, floor, front, 0.2) for x, y, r, front in optics["lenses"]]
	x, y, r, front = optics["plate"]
	pieces += [disc(x, y, r, floor, front, 24, "bench"), disc(x, y, optics["glass"], front, front + 0.02, 16, "lens")]
	pieces += [disc(x + a * optics["screws"], y + b * optics["screws"], 0.07, front, front + 0.04, 8, "metal") for a in (-1, 1) for b in (-1, 1)]
	x, low, high, wide, front = optics["bar"]
	pieces.append(block(x, (low + high) / 2, wide, high - low, front, "metal", 0.03))
	return pieces + [block(x, y, w, h, front, "pale") for x, y, w, h, front in optics["cards"]]


def turret():
	# The ball, its two windows' wells and the optics that show in them
	ball = drum(BALL["radius"], BALL["right"], BALL["left"], "paint", TURRET)
	for window in WINDOWS:
		ball = joined(ball, window.well(), "DIFFERENCE")
	infrared = WINDOWS[1]
	deep = infrared.bottom(0, 0)
	return [ball, *bench(), lens(infrared.at, LAYOUT["optics"]["mirror"], deep, deep + 1.2)]


# The nose section


def cheeks():
	# The section round the turret: a round-nosed cylinder less the slot
	# between its cheeks, the hollow the ball turns in, the ramp below it and
	# the grooves the ring bolts are reached along
	spec, bolts = LAYOUT["cheeks"], LAYOUT["bolts"]
	back, middle, front = LAYOUT["joint"]["nose"], BALL["centre"], spec["front"]
	turns = [3.75 * i for i in range(25)]
	path = [(middle - SKIN * math.cos(math.radians(t)), SKIN * math.sin(math.radians(t))) for t in turns] + [(PIECE, SKIN), (back, SKIN), (back, 0.0)]
	vertices, faces, finishes = lathe(path, SIDES, lambda s, a, b: local(s, a, b), ["paint"] * (len(path) - 2) + ["dark"])
	shell = vertices, faces, finishes, [HULL if f == "paint" else FLAT for f in finishes]
	left, right = -spec["left"], spec["right"]

	def slab(outline, finish):
		return (*prism(outline, lambda s, u: local(s, left, u), lambda s, u, d: local(s, right, u)), finish)
	shell = joined(shell, slab([(-1, -9), (front, -9), (front, 9), (-1, 9)], "paint"), "DIFFERENCE")
	shell = joined(shell, drum(spec["clear"], right, -left, "dark", FLAT), "DIFFERENCE")
	end, slope = spec["ramp"]
	shell = joined(shell, slab([(end, -SKIN), (middle + 0.5, -SKIN + slope * (end - middle - 0.5)), (middle + 0.5, -9), (end, -9)], "paint"), "DIFFERENCE")
	start, wide = bolts["groove"]
	grooves = [lathe([(start, 0), (start, 0.05), (back + 0.2, wide), (back + 0.2, 0)], 20, lambda s, a, b, u=u: local(s, SKIN * math.cos(math.radians(u)) + a, SKIN * math.sin(math.radians(u)) + b), "paint") for u in bolts["rolls"]]
	return [joined(shell, merged(grooves), "DIFFERENCE")]


# The body

ABOVE, BELOW = monotone(LAYOUT["tail"]["above"]), monotone(LAYOUT["tail"]["below"])


def skin(station, up):
	# How far off the axis the body's skin stands, at a roll up from the duct's
	# side: the tail draws in more below than above
	a, b = ABOVE(station), BELOW(station)
	return (a + b) / 2 + (a - b) / 2 * math.sin(math.radians(up))


def barrel():
	# The body's skin, from the spigot the nose section turns on to the flat end
	front, deep = LAYOUT["joint"]["body"], LAYOUT["joint"]["depth"]
	first = LAYOUT["tail"]["above"][0][0]
	rows = [(front - 0.45, SKIN - deep), (front, SKIN - deep), (front, None)]
	rows += [(s, None) for s in sorted({PIECE * i for i in range(2, 6)} | {first + 1.0 * i for i in range(int(LENGTH - first) + 1)} | {LENGTH - 0.5, LENGTH})]
	vertices, faces, finishes, wraps = [], [], [], []
	n = SIDES
	for station, radius in rows:
		vertices += [point(station, radius or skin(station, u), side(u)) for u in (360 * i / n for i in range(n))]
	for k in range(len(rows) - 1):
		faces += [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for i in range(n)]
		finishes += ["paint" if k >= 2 else "dark"] * n
		wraps += [ROUND if k >= 2 else FLAT] * n
	faces += [tuple(range(n)), tuple(range((len(rows) - 1) * n, len(rows) * n))]
	return vertices, faces, finishes + ["dark", "paint"], wraps + [FLAT, FLAT]


def smooth(x):
	x = min(1.0, max(0.0, x))
	return x * x * (3 - 2 * x)


def arc(centre, radius, start, end, steps):
	return [(centre[0] + radius * math.cos(start + (end - start) * i / steps), centre[1] + radius * math.sin(start + (end - start) * i / steps)) for i in range(steps + 1)]


def corner(high, outer, radius):
	# One of the duct's outer corners (inches toward the duct, inches up), from
	# its wall to its outer skin
	reach = outer - radius
	middle = (math.sqrt(reach ** 2 - (high - radius) ** 2), high - radius)
	return arc(middle, radius, math.pi / 2, math.atan2(middle[1], middle[0]), 6)


def foot(high, floor, radius):
	# One of its inner corners, from its floor, standing off the body, to its wall
	middle = (math.sqrt((floor + radius) ** 2 - (high - radius) ** 2), high - radius)
	away = math.atan2(middle[1], middle[0])
	return [(floor * math.cos(away - 0.03), floor * math.sin(away - 0.03))] + arc(middle, radius, away + math.pi, math.pi / 2, 8)


def swept(station, high, way):
	# The fillet that takes the corner's place further aft, from inside the
	# body to the wall: hollow, growing with the station (`way`: 1 the wall
	# above, -1 the one below)
	spec = LAYOUT["duct"]
	start, end = spec["fillet"]
	radius = start + (end - start) * max(0.0, station - spec["gap"]) / (LENGTH - spec["gap"])
	body = SKIN
	for _ in range(20):   # as far out as the body is where the fillet meets it, and a little in
		reach = body + radius - 0.02
		middle = (math.sqrt(reach ** 2 - (high + radius) ** 2), high + radius)
		away = math.atan2(middle[1], middle[0])
		body = skin(station, way * math.degrees(away))
	return [(body * 0.8 * math.cos(away), body * 0.8 * math.sin(away))] + arc(middle, radius, away - math.pi, -math.pi / 2, 8)


def looped(upper, lower):
	# A section of the duct, round from its floor's lower end: its walls'
	# columns above and below, and arcs about the axis between them
	def swung(a, b, steps):
		(p, u), (q, v) = ((math.hypot(*x), math.atan2(x[1], x[0])) for x in (a, b))
		return [((p + (q - p) * t) * math.cos(u + (v - u) * t), (p + (q - p) * t) * math.sin(u + (v - u) * t)) for t in (i / steps for i in range(1, steps))]
	lower = [(z, -y) for z, y in lower]
	return lower[:1] + swung(lower[0], upper[0], 16) + upper + swung(upper[-1], lower[-1], 20) + lower[:0:-1]


def section(station):
	# The duct's outside at a station
	spec = LAYOUT["duct"]
	share = smooth((station - spec["gap"] + 1.6) / 1.8)
	walls = []
	for high, way in ((spec["top"], 1), (-spec["bottom"], -1)):
		stood, blended = foot(high, spec["base"], 0.3), swept(max(station, spec["gap"] - 1.6), high, way)
		walls.append([(a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share) for a, b in zip(stood, blended, strict=True)] + corner(high, spec["outer"], spec["corner"]))
	return looped(*walls)


def duct():
	# The cooling duct on the pod's side: a tube standing off the body, its lip
	# raked, that runs into the body behind; and its passage, as far in as it
	# is seen
	spec = LAYOUT["duct"]
	wall = spec["wall"]
	(near, far), base, outer = spec["lip"], spec["base"], spec["outer"]

	def lip(columns):   # each column's station on the raked lip, by how far off the axis it stands
		return [(near + (far - near) * min(1.0, max(0.0, (math.hypot(z, y) - base) / (outer - base))), z, y) for z, y in columns]
	gap = spec["gap"]
	stations = [71.0, 71.7, gap - 1.6, gap - 1.2, gap - 0.8, gap - 0.4, gap + 0.2] + [75.0 + i for i in range(12)] + [LENGTH - 0.5, LENGTH]
	inside = looped(*(foot(h - wall, spec["inner"], 0.3) + corner(h - wall, outer - wall, spec["corner"] - wall) for h in (spec["top"], -spec["bottom"])))
	rings = [lip(section(near))] + [[(s, z, y) for z, y in section(s)] for s in stations]
	hollow = [[(s, z, y) for z, y in inside] for s in (spec["deep"], 73.0)] + [lip(inside)]
	n = len(inside)
	vertices = [place(*p) for r in rings + hollow for p in r]
	k = len(rings) + len(hollow)
	skins = range(16 + 9 + 7, 16 + 9 + 7 + 19)   # the columns of its outer skin
	faces, finishes, wraps = [], [], []
	for a in range(k):
		if a == len(rings) - 1:   # its flat end, and its passage's
			faces += [tuple((a * n + i) for i in range(n)), tuple(((a + 1) * n + i) for i in range(n))]
			finishes += ["paint", "black"]
			wraps += [FLAT, FLAT]
			continue
		b = (a + 1) % k
		for i in range(n):
			j = (i + 1) % n
			faces.append((a * n + i, a * n + j, b * n + j, b * n + i))
			finishes.append("black" if a == len(rings) else "paint")
			wraps.append(TUBE if a < len(rings) and i in skins else FLAT)
	return vertices, faces, finishes, wraps


def scoops():
	# The hollows round the tail's joint
	spec = LAYOUT["scoops"]
	start, half = spec["station"], spec["half"]
	end = start + spec["length"] - half
	outline = [(start, -half)] + [(end + half * math.sin(math.radians(t)), -half * math.cos(math.radians(t))) for t in range(0, 181, 15)] + [(start, half)]
	return [(*prism(outline, lambda s, t, u=u: tangent(s, t, SKIN - spec["deep"], u), lambda s, t, d, u=u: tangent(s, t, SKIN + 0.35, u)), "dark") for u in spec["rolls"]]


def rolled(up, upper):
	# A roll on the door's lower latches, given as on its upper ones
	return up if upper else -(up + LAYOUT["latches"]["below"])


def latches():
	# The door's latches, each its plate, handle, strap and foot
	spec, out = LAYOUT["latches"], []
	low, high, middle = spec["stand"]
	for s in spec["stations"]:
		for upper in (True, False):
			def across(width, a, b, stand, finish, corner=0.0, bevel=0.0):
				return patch((s - width / 2, s + width / 2), sorted((rolled(a, upper), rolled(b, upper))), SKIN - 0.05, SKIN + stand, finish, corner, bevel)
			wide, a, b = spec["plate"]
			out += [across(wide, a, b, low, "cream", 0.15), across(*spec["handle"], high, "cream", 0.1), across(*spec["strap"], middle, "metal")]
			start, neck, narrow, end, broad = spec["foot"]
			out.append(outlined([(rolled(u, upper), s - w / 2, s + w / 2) for u, w in ((start, narrow), (neck, narrow), (neck + 1.5, broad), (end, broad))], SKIN - 0.05, SKIN + middle, "cream"))
			for x in (-0.36, 0.36):
				for t in (0.12, 0.88):
					u = rolled(a + (b - a) * t, upper)
					out.append((*dome(point(s + x * wide, SKIN + low, side(u)), outward(side(u)), 0.13, 0.04), "metal"))
	return out


def slots():
	# The slots under the latches' handles a finger goes in
	spec = LAYOUT["latches"]
	wide, a, b = spec["slot"]
	return [patch((s - wide / 2, s + wide / 2), sorted((rolled(a, upper), rolled(b, upper))), SKIN - spec["deep"], SKIN + 0.3, "black") for s in spec["stations"] for upper in (True, False)]


def upright(station, up, low, high, radius, finish, sides=24):
	# A round thing standing off the axis at a roll, from `low` to `high`
	return lathe([(low, 0), (low, radius), (high, radius), (high, 0)], sides, lambda h, a, b: tangent(station + a, b, h, up), finish)


def bolts():
	# The ring joint's bolts, and the pockets they stand in
	spec = LAYOUT["bolts"]
	front, back = spec["station"]
	turn = math.degrees(spec["wide"] / 2 / SKIN)
	pockets = [patch((front - 0.1, back), (u - turn, u + turn), SKIN - spec["deep"], SKIN + 0.3, "black") for u in spec["rolls"]]
	heads = [lathe([(back + 0.02, 0), (back + 0.02, spec["radius"]), (front + 0.12, spec["radius"]), (front + 0.05, spec["radius"] - 0.06), (front + 0.05, 0.12), (front + 0.2, 0.12), (front + 0.2, 0)], 20,
		lambda s, a, b, u=u: tangent(s, a, SKIN - spec["deep"] * 0.52 + b, u), ["cream"] * 4 + ["black"] * 2) for u in spec["rolls"]]
	return pockets, heads


def belly():
	# What stands under the pod: two plates, the fore one with a blunt stub
	spec = LAYOUT["belly"]
	stud, plate, high = spec["stud"], spec["plate"], SKIN + spec["stand"]
	out = [patch(stud["station"], stud["roll"], SKIN - 0.05, high, "paint", 0.2), patch(plate["station"], plate["roll"], SKIN - 0.05, high, "paint", 0.2)]
	start, half = stud["peg"]
	outline = [(start, -half * 0.8), (start + 0.25, -half), (start + 1.5, -half), (start + 2.3, 0), (start + 1.5, half), (start + 0.25, half), (start, half * 0.8)]
	up = sum(stud["roll"]) / 2
	return out + [(*prism(outline, lambda s, t: tangent(s, t, SKIN, up), lambda s, t, d: tangent(s, t, stud["tip"] + d, up), 0.08), "paint")]


def topside():
	# Along the top: the lugs, the pads the rack's feet press on, the plate
	# behind them and its connectors
	spec = LAYOUT["top"]
	radius = spec["pad"][1]
	out = [(*lug(s), "lug") for s in LUGS]
	out += [upright(s, 90, SKIN - spec["pad"][2] - 0.05, SKIN - 0.05, radius, "cream", 32) for s in spec["pads"]]
	out.append(patch(spec["plate"]["station"], spec["plate"]["roll"], SKIN - 0.05, SKIN + 0.06, "pale", 0.25))
	outer, inner, high = spec["connector"]
	return out + [ringed(outer, inner, SKIN - 0.05, SKIN + high, lambda h, a, b, s=s, u=u: tangent(s + a, b, h, u), "metal", 28) for s, u in spec["connectors"]]


def outlets():
	# What stands in the two openings in the pod's end: the outlet's slats, and
	# the mesh with the round duct behind it
	spec = LAYOUT["end"]
	slats, mesh = spec["slats"], spec["mesh"]
	(y0, y1), (z0, z1), n = slats["up"], slats["across"], slats["count"]
	pitch = (z1 - z0) / n
	out = [boxed((LENGTH - slats["deep"] * 0.7, LENGTH - 0.02), (z0 + pitch * (i + 0.5) - pitch * 0.22, z0 + pitch * (i + 0.5) + pitch * 0.22), (y0 - 0.03, y1 + 0.03), "paint") for i in range(n)]
	(y0, y1), (z0, z1), pitch, thin = mesh["up"], mesh["across"], mesh["pitch"], 0.035
	for low, high, upright_ in ((z0, z1, True), (y0, y1, False)):
		count = round((high - low) / pitch)
		for i in range(1, count):
			x = low + (high - low) * i / count
			across, up = ((x - thin, x + thin), (y0 - 0.03, y1 + 0.03)) if upright_ else ((z0 - 0.03, z1 + 0.03), (x - thin, x + thin))
			out.append(boxed((LENGTH - 0.12 - 0.05 * upright_, LENGTH - 0.05 - 0.05 * upright_), across, up, "mesh"))
	y, z, radius = spec["duct"]
	floor = LENGTH - mesh["deep"]
	return out + [ringed(radius, radius - 0.12, floor - 0.02, LENGTH - 0.45, lambda h, a, b: place(h, z + a, y + b), "metal", 40)]


def body():
	# The body: its skin and the duct as one, less every opening in them, and
	# what is fitted on it
	end, belly_, top = LAYOUT["end"], LAYOUT["belly"], LAYOUT["top"]
	shell = joined(barrel(), merged(scoops()), "DIFFERENCE")
	shell = joined(shell, duct(), "UNION")
	pockets, heads = bolts()
	cuts = slots() + pockets
	cuts += [upright(s, 90, SKIN - top["pad"][2], SKIN + 0.3, top["pad"][0], "dark", 32) for s in top["pads"]]
	cuts += [upright(s, u, SKIN - 0.25, SKIN + 0.3, r, "black", 20) for s, u, r in belly_["holes"]]
	cuts.append(patch(LAYOUT["window"]["station"], LAYOUT["window"]["roll"], SKIN - 0.2, SKIN + 0.3, "dark"))
	cuts += [boxed((LENGTH - end[k]["deep"], LENGTH + 0.3), end[k]["across"], end[k]["up"], "black") for k in ("slats", "mesh")]
	shell = joined(shell, merged(cuts), "DIFFERENCE")
	(s0, s1), (u0, u1) = LAYOUT["window"]["station"], LAYOUT["window"]["roll"]
	s, y, r = LAYOUT["duct"]["boss"]
	thick, wide, long_, narrow = LAYOUT["scoops"]["tee"]
	tees, start = [], LAYOUT["scoops"]["station"]
	for u in LAYOUT["scoops"]["rolls"]:
		for a, b, half in ((start - 0.03, start + thick, wide / 2), (start - 0.03, start + long_, narrow / 2)):
			tees.append((*prism([(a, -half), (b, -half), (b, half), (a, half)], lambda s, t, u=u: tangent(s, t, SKIN - 0.5, u), lambda s, t, d, u=u: tangent(s, t, SKIN - 0.14 + d, u), 0.04), "cream"))
	return [shell] + latches() + heads + belly() + topside() + outlets() + tees + [
		patch((s0 + 0.12, s1 - 0.25), (u0 + 2.5, u1 - 2.5), SKIN - 0.25, SKIN - 0.06, "metal", 0.1),
		upright(s, math.degrees(math.asin(y / SKIN)), SKIN - 0.05, LAYOUT["duct"]["base"] + 0.02, r, "metal")]


# The pylon


def hangs(station):
	# How the pod hangs on a station of the F/A-18C: a function from the jet's
	# stations, buttlines and waterlines, buttlines out to the station's own
	# side, to the pod's (Blender's axes)
	spec = LAYOUT["stations"][station]
	lean = math.radians(spec["roll"])

	def at(fuselage, buttline, waterline):
		out, up = buttline - spec["buttline"], waterline - spec["waterline"]
		return local(CG + fuselage - spec["station"], -out * math.cos(lean) - up * math.sin(lean), up * math.cos(lean) - out * math.sin(lean))
	return at


def stood(station):
	# Where the pod's mount comes on the F/A-18C, and the way its nose and its
	# lugs point, in the jet's own axes (the engine's, metres from FS 456 and
	# WL 105): stations 1 to 4 lie to port
	spec = LAYOUT["stations"][station]
	lean, side_ = math.radians(spec["roll"]), 1 if int(station) > 5 else -1
	up = (math.cos(lean), -side_ * math.sin(lean))
	top = ((456 - spec["station"]) * INCH, (spec["waterline"] - 105 + SKIN * up[0]) * INCH, (side_ * spec["buttline"] + SKIN * up[1]) * INCH)
	return {"top": [round(v, 5) + 0.0 for v in top], "forward": [1.0, 0.0, 0.0], "up": [0.0, round(up[0], 5), round(up[1], 5) + 0.0]}


def swelled(along, length):
	# How far a rounded end has grown to its full size, 0 to 1, `along` inches
	# from its tip: a quarter of an ellipse
	t = min(max(along / length, 0.0), 1.0)
	return math.sqrt(1 - (1 - t) ** 2)


def nacelle(fuselage):
	# The nacelle's skin at one of the jet's stations: a buttline at a waterline
	table = LAYOUT["pylon"]["skin"]
	rows = np.array(table["buttlines"], float)
	row = [np.interp(fuselage, rows[:, 0], column) for column in rows.T[1:]]
	return lambda w: float(np.interp(w, table["waterlines"], row))


def landed(skin_, a, b, sunk):
	# Where a side of the pylon running in from `a` toward `b` meets the
	# nacelle, and a place `sunk` inches under the skin beyond it; `a` itself
	# where the skin already covers it
	a, b = Vector(a), Vector(b)
	under = lambda t: skin_((a + (b - a) * t).y) - (a + (b - a) * t).x
	steps = 200
	low = next((i / steps for i in range(steps + 1) if under(i / steps) >= 0), 1.0)
	if low > 0:
		high, low = low, low - 1 / steps
		for _ in range(20):
			t = (low + high) / 2
			low, high = (low, t) if under(t) >= 0 else (t, high)
	on = a + (b - a) * low
	return tuple(on), (skin_(on.y) - max(sunk, under(low)), on.y)


def profile(fuselage):
	# The pylon's outline at one of the jet's stations, (buttline, waterline):
	# out of the nacelle at its lower edge, round the pod's side and back in
	# at its upper one, its three corners rounded. Every station has as many
	# points, the first and last just inside the nacelle, their neighbours on its skin
	spec = LAYOUT["pylon"]
	(front, back), (low, high), (rise, risen, over) = spec["ends"], spec["foot"], spec["rise"]
	low += (over - low) * smooth((fuselage - rise) / (risen - rise))
	lower, upper, out = (min(swelled(fuselage - front, n), swelled(back - fuselage, t)) for n, t in zip(spec["nose"], spec["tail"]))
	skin_ = nacelle(fuselage)
	l, h = spec["apex"] + (low - spec["apex"]) * lower, spec["apex"] + (high - spec["apex"]) * upper
	corners = [(skin_(l), l)]
	for b, w in spec["face"]:
		share = min(max((w - low) / (high - low), 0.0), 1.0)   # where on the foot it stands out from
		root, full = l + (h - l) * share, low + (high - low) * share
		corners.append((skin_(root) + (b - skin_(full)) * out, root + (w - full) * out))
	corners.append((skin_(h), h))
	(corners[0], first), (corners[-1], last) = (landed(skin_, corners[i], corners[j], spec["sunk"]) for i, j in ((1, 0), (-2, -1)))
	outline = [first, corners[0]]
	for a, b, c in zip(corners, corners[1:], corners[2:]):
		a, b, c = map(Vector, (a, b, c))
		reach = min(spec["round"], (a - b).length * 0.45, (c - b).length * 0.45)
		p, q = b + (a - b).normalized() * reach, b + (c - b).normalized() * reach
		outline += [tuple(p * (1 - t) ** 2 + b * 2 * t * (1 - t) + q * t ** 2) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
	return outline + [corners[-1], last]


def footed(fuselage):
	# The pylon's whole section: its outline, closed under the nacelle's skin
	outline, skin_, sunk = profile(fuselage), nacelle(fuselage), LAYOUT["pylon"]["sunk"]
	(_, low), (_, high) = outline[0], outline[-1]
	waterlines = [high + (low - high) * i / 8 for i in range(1, 8)]
	return outline + [(skin_(w) - sunk, w) for w in waterlines]


def onto(fuselage, share):
	# A place on the pylon's side: how far round its outline from its lower
	# edge at the nacelle (0) to its upper (1)
	outline = [Vector(p) for p in profile(fuselage)[1:-1]]
	lengths = [(b - a).length for a, b in zip(outline, outline[1:])]
	left = share * sum(lengths)
	for a, b, length in zip(outline, outline[1:], lengths):
		if left <= length:
			break
		left -= length
	return a + (b - a) * min(left / length, 1.0)


def pylon():
	# The pylon, and what it holds the pod by
	spec, at = LAYOUT["rack"], hangs("4")
	front, back = LAYOUT["pylon"]["ends"]
	count = 72
	stations = [front + 0.02 + (back - front - 0.04) * (1 - math.cos(math.pi * i / count)) / 2 for i in range(count + 1)]
	rings = [[at(f, *p) for p in footed(f)] for f in stations]
	n = len(rings[0])
	faces = [tuple(range(n)), tuple(range(count * n, (count + 1) * n))]
	faces += [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(count) for i in range(n)]
	long_, wide, low, high = spec["pocket"]
	shell = joined(([v for r in rings for v in r], faces, "jet"), merged([boxed((s - long_ / 2, s + long_ / 2), (-wide / 2, wide / 2), (SKIN + low, SKIN + high), "black") for s in LUGS]), "DIFFERENCE")
	out = [shell]
	radius, collar = spec["foot"]
	deep, inside = LAYOUT["top"]["pad"][2], SKIN + 2.0
	for s in LAYOUT["top"]["pads"]:
		out.append(lathe([(SKIN - deep, 0), (SKIN - deep, radius), (SKIN + 0.55, radius), (SKIN + 0.55, collar), (SKIN + 0.95, collar), (SKIN + 0.95, radius * 0.7), (inside, radius * 0.7), (inside, 0)], 28, lambda h, a, b, s=s: tangent(s + a, b, h, 90), "metal"))
	reach, lean, pad, bolt = spec["brace"]
	for s in (sum(LUGS) / 2 - reach, sum(LUGS) / 2 + reach):
		for way in (-1, 1):
			out.append(lathe([(SKIN - 0.02, 0), (SKIN - 0.02, pad), (SKIN + 0.2, pad), (SKIN + 0.34, bolt * 1.4), (SKIN + 0.9, bolt), (SKIN + 0.9, bolt * 1.7), (SKIN + 1.2, bolt * 1.7), (SKIN + 1.2, bolt), (inside, bolt), (inside, 0)],
				16, lambda h, a, b, s=s, way=way: tangent(s + a, b, h, 90 + way * lean), ["lug"] * 2 + ["metal"] * 7))
	plug, cable = spec["plug"]
	stand = SKIN + LAYOUT["top"]["connector"][2]
	for s, u in LAYOUT["top"]["connectors"]:
		out.append(lathe([(stand - 0.05, 0), (stand - 0.05, plug), (stand + 0.5, plug), (stand + 0.5, cable), (stand + 2.6, cable), (stand + 2.6, 0)], 24, lambda h, a, b, s=s, u=u: tangent(s + a, b, h, u), ["metal"] * 3 + ["black"] * 2))
	return out


def drawings():
	# The pylon's joints and panels, each a line of places on it, and its
	# screws (Blender's axes, metres), for its paint
	spec, at = LAYOUT["rack"], hangs("4")
	place_ = lambda f, share: at(f, *onto(f, share))
	steps = lambda a, b, n: [a + (b - a) * i / n for i in range(n + 1)]
	lines = [[place_(f, t) for t in steps(0, 1, 60)] for f in spec["seams"]]
	spots = [place_(f + way * 0.55, t) for f in spec["seams"] for way in (-1, 1) for t in steps(0.03, 0.97, 14)]
	for a, b, low, high in spec["panels"]:
		lines += [[place_(f, t) for f in steps(a, b, 16)] for t in (low, high)] + [[place_(f, t) for t in steps(low, high, 16)] for f in (a, b)]
		inset = 0.4
		share = inset / 25   # the outline is about 25 in round
		spots += [place_(f, t) for t in (low + share, high - share) for f in steps(a + inset, b - inset, round((b - a) / 2))]
		spots += [place_(f, t) for f in (a + inset, b - inset) for t in steps(low + share, high - share, 4)[1:-1]]
	return [np.array(line) for line in lines], np.array(spots)


# The longest piece of the round skins one island of the atlas holds, inches,
# and the faces' share of the usual texels by finish: what is deep or dark
# takes fewer
PIECE = 16.0
DENSITY = {"dark": 0.5, "black": 0.3, "bench": 0.6, "lug": 0.8, "mesh": 0.5}
# The space the islands are packed apart by, and the least one may be across,
# texels: a texel of its own finish round every place it is read at
GAP = 5
LEAST = 2.3
# how many texels of a lone triangle's tip may be under a texel across
TIP = 8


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
	# across, a little past it for the next packing's scale; how many it did.
	# A triangle alone on its island is held wider the longer it is: its tip is
	# under a texel across for its length over its width, and where that runs
	# further than the paint is spread, the tip reads its neighbour's
	layer = o.data.uv_layers.active.data
	count = 0
	for island in mesh_utils.mesh_linked_uv_islands(o.data):
		loops = [i for p in island for i in o.data.polygons[p].loop_indices]
		spots = [layer[i].uv.copy() for i in loops]
		thin, across, low = islands.narrowest(spots)
		across = Vector(across)
		along = [across.cross(spot) for spot in spots]
		needed = max(least, (max(along) - min(along)) / TIP) if len(loops) == 3 else least
		if thin >= needed:
			continue
		if thin < 1e-9:
			raise ValueError(f"{o.name}: an island of no width")
		for i, spot in zip(loops, spots):
			layer[i].uv = spot + across * (across.dot(spot) - low) * (needed * 1.1 / thin - 1)
		count += 1
	return count


def unwrap(parts, size):
	# Unique UVs: every face projected flat by its direction, then the round
	# skins laid out again as themselves unrolled (their `wrap` marks), in
	# quarters round and pieces no longer than PIECE; every island brought to
	# one texel, then to its finish's own (DENSITY), and packed for an atlas
	# `size` texels across
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	bpy.context.view_layer.objects.active = parts[0]
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.002, scale_to_bounds=False)
	bpy.ops.object.mode_set(mode="OBJECT")
	turret_ = local(BALL["centre"], 0, 0).x
	for o in parts:
		mesh = bmesh.new()
		mesh.from_mesh(o.data)
		uv, wrap = mesh.loops.layers.uv.active, mesh.faces.layers.int["wrap"]
		origin = HINGES[o.name]

		def flat(p, mark):
			# a place's angle round the axis it is unrolled about, its distance
			# off it and how far along it lies
			if mark == TURRET:
				off = math.hypot(p.x - turret_, p.z)
				return math.degrees(math.atan2(p.z, p.x - turret_)), off, math.atan2(p.y, off) * BALL["radius"] * INCH
			return math.degrees(math.atan2(-p.y, p.z)), math.hypot(p.y, p.z), CG * INCH - p.x
		for face in mesh.faces:
			mark = face[wrap]
			if mark == FLAT:
				continue
			corners = [flat(loop.vert.co + origin, mark) for loop in face.loops]
			turn = flat(face.calc_center_median() + origin, mark)[0]
			quarter = math.floor(turn / 90) * 90 + 45
			start = 0.0 if mark == TURRET else math.floor((min(c[2] for c in corners) / INCH + 1e-4) / PIECE) * PIECE * INCH
			for loop, (angle, off, along) in zip(face.loops, corners):
				near = (angle - quarter + 180) % 360 - 180   # on the face's own side of the seam
				loop[uv].uv = (along - start, math.radians(near) * off)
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
AWAY = 3.0   # how far off the turret is baked, metres


def bakes(parts, size):
	# The atlas's UVs (unwrap()) and Cycles' bakes on them, as their pixels
	# (rows from the atlas's bottom): the ambient occlusion, the normals in
	# the model's axes, each texel's place, the part it lies on (its pass
	# index) and its finish (its place in FINISHES, from 1). The turret, which
	# shows its other sides as it turns, is baked standing AWAY by itself, a
	# copy left in its place to shade the hollow it turns in
	unwrap(parts, size)
	ball = NODES.get("ball")   # the pylon has none
	if ball:
		stand = bpy.data.objects.new("stand", ball.data)
		bpy.context.scene.collection.objects.link(stand)
		stand.location = HINGES["ball"]
		ball.location.x += AWAY
	panes = [o for name, o in NODES.items() if name.startswith("pane")]
	for o in panes:
		o.hide_render = True
	bpy.context.view_layer.update()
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
		number.outputs[0].default_value = FINISHES.index(m.name) + 1 if m.name in FINISHES else 0
		return number.outputs[0]

	finish = baked("finish", size, emit=index)[..., 0]
	where = baked("where", size, emit=lambda m, nodes: nodes.new("ShaderNodeNewGeometry").outputs["Position"])[..., :3]
	part = baked("part", size, emit=lambda m, nodes: nodes.new("ShaderNodeObjectInfo").outputs["Object Index"])[..., 0]
	if ball:
		bpy.data.objects.remove(stand)
		ball.location.x -= AWAY
	for o in panes:
		o.hide_render = False
	bpy.context.view_layer.update()
	where[np.rint(part) == painting.PARTS["ball"], 0] -= AWAY
	source = spread(part > 0.5)

	def taken(texels):
		out = texels.reshape(size * size, -1)[source].reshape(texels.shape)
		out[source < 0] = 0
		return out

	return {name: taken(texels) for name, texels in (("shade", shade), ("normal", normal), ("finish", finish), ("where", where), ("part", part))}


BAND = 256   # the rows of the atlas painted at a time, to keep its memory small


def atlas(folder=None, keep=None):
	# The atlas: every part's UVs unique, the bakes, then paint.py's colour and
	# surface over them. With a cache folder, the UVs and bakes come from there
	# when a build has seen everything they come from (../cache.py); with
	# `keep`, the bakes are saved there too
	size = LAYOUT["sheet" if KIND == "litening-pylon" else "atlas"]
	parts = [NODES[name] for name in sorted(painting.PARTS) if name in NODES]
	for o in parts:
		o.pass_index = painting.PARTS[o.name]
	key = cache.Key(KIND)
	key.meshes(parts)
	key.add([size, SAMPLES, PIECE, CG, GAP, LEAST, TIP, MARGIN, AWAY], DENSITY, FINISHES, {o.name: o.pass_index for o in parts})
	key.code(bakes, baked, spread, unwrap, packed, stretched, islands.outline, islands.narrowest, islands.unfolded, islands.flat_faces, islands.folded, islands.astray)
	made = cache.fetch(folder, KIND, key, parts, lambda: bakes(parts, size))
	part, finish = (np.rint(made[k]).astype(np.int16) for k in ("part", "finish"))
	where, covered = made["where"], part > 0   # texels a face reaches, and their margins
	steps = []
	for a, b in ((where[:, 1:], where[:, :-1]), (where[1:], where[:-1])):
		d = np.linalg.norm(a - b, axis=-1)
		steps.append(d[(d > 0) & (d < 0.01)])
	texel = float(np.median(np.concatenate(steps))) / INCH   # the atlas's usual texel on the model, inches
	print(f"{KIND}: {covered.mean():.0%} of the atlas covered, its texel {texel:.4f} in ({texel * 25.4:.2f} mm)")
	shade = shading.cleaned(made["shade"].astype(np.float64), where.astype(np.float64), part, texel * INCH, SAMPLES)
	if keep:   # the bakes kept for a look at the paint without Blender
		np.savez_compressed(keep, shade=shade.astype(np.float32), where=where, normal=made["normal"], part=part, finish=finish, texel=texel)
	pictures = {"paint": np.empty((size, size, 3), np.uint8), "surface": np.empty((size, size, 3), np.uint8)}
	lines, spots = drawings() if KIND == "litening-pylon" else ((), ())
	for row in range(0, size, BAND):
		here = slice(row, row + BAND)
		given = finish[here], shade[here], where[here].astype(np.float64), made["normal"][here].astype(np.float64) * 2 - 1
		colour, surface = painting.pylon(LAYOUT, *given, texel, lines, spots) if KIND == "litening-pylon" else painting.colour(LAYOUT, HAND, CG, *given, part[here], texel)
		pictures["paint"][here], pictures["surface"][here] = painting.encoded(colour) * 255 + 0.5, surface * 255 + 0.5
	folder = Path(tempfile.mkdtemp())
	images = {}
	for name, pixels in pictures.items():
		# JPEG at quality 92, full colour resolution: the coat's mottle is what
		# lossless PNG compresses worst; the surface without loss, since a JPEG
		# keeps metalness worst
		file = folder / (name + (".png" if name == "surface" else ".jpg"))
		painting.Image.fromarray(pixels[::-1]).save(file, **({} if name == "surface" else {"quality": 92, "subsampling": 0}))
		images[name] = bpy.data.images.load(str(file))
		images[name].pack()
		images[name].name = name
	images["surface"].colorspace_settings.name = "Non-Color"
	dressed(parts, images)


def dressed(parts, images):
	# Every part in one material, `paint`, wearing the atlas, so each draws in
	# one call: its colour; and its shade, roughness and metalness, one image's
	# red, green and blue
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
	for o in parts:
		o.data.materials.clear()
		o.data.materials.append(m)
		o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))
	for name in FINISHES:
		if name in MATERIALS:
			bpy.data.materials.remove(MATERIALS.pop(name))
	m.name = "paint"


# The panes' materials, by the window: the engine draws each as glass
GLASS = {"laser": "glass", "infrared": "infrared"}


def pane(window):
	# A window's flat pane, in its own node: what it lets through is its
	# colour, what its coat returns against plain glass its specular tint
	corners, name = window.pane(), f"pane_{window.name}"
	origin = local(BALL["centre"], 0, 0)
	data = bpy.data.meshes.new(name)
	normal = sum(((a - corners[0]).cross(b - corners[0]) for a, b in zip(corners[1:], corners[2:])), Vector())
	if normal.dot(window.at(1, 0, 0) - window.at(0, 0, 0)) < 0:
		corners.reverse()
	data.from_pydata([p - origin for p in corners], [], [tuple(range(len(corners)))])
	data.uv_layers.new(name="UVMap", do_init=False)   # it wears no picture, but the packer looks for a place on the atlas in every part
	spec = LAYOUT["glass"][window.name]
	m = bpy.data.materials.new(GLASS[window.name])
	m.use_nodes = True
	shader = m.node_tree.nodes["Principled BSDF"]
	shader.inputs["Base Color"].default_value = (*spec["tint"], 1)
	shader.inputs["Specular Tint"].default_value = (*spec["coat"], 1)
	shader.inputs["IOR"].default_value, shader.inputs["Roughness"].default_value, shader.inputs["Metallic"].default_value = LAYOUT["glass"]["index"], 0.02, 0.0
	m.diffuse_color = (*spec["tint"], 1)
	data.materials.append(m)
	obj = bpy.data.objects.new(name, data)
	bpy.context.scene.collection.objects.link(obj)
	NODES[name], HINGES[name], MATERIALS[m.name] = obj, origin, m
	hung(name, "ball")


def hung(name, parent):
	# A node carried by another, both at rest
	NODES[name].parent = NODES[parent]
	NODES[name].location = HINGES[name] - HINGES[parent]


def moving():
	# The two joints: the nose section's roll, its top toward the right, and
	# the turret's pitch, its line of sight from its stow round under the pod
	# toward ahead and past it, each in degrees
	def turns(low, high):
		return [[a, round(math.radians(a), 6)] for a in (low, high)]
	JOINTS["nose"] = {"motion": "rotate", "axis": [1, 0, 0], "drive": "roll", "keys": turns(-180, 180)}
	JOINTS["ball"] = {"motion": "rotate", "axis": [0, 0, 1], "drive": "pitch", "keys": turns(0, BALL["high"])}


def points():
	# The points file: the frame, the joints and the places the engine and the
	# server need
	middle = sum(LUGS) / 2
	return {
		"frame": {"origin": {"station": round(CG, 4), "about": "on the axis at the centre of gravity, midway between the lugs; stations are inches aft of the nose's tip"}},
		"joints": dict(sorted(JOINTS.items())),
		"points": {
			"length": round(LENGTH * INCH, 5), "diameter": round(2 * SKIN * INCH, 5), "hand": {-1: "left", 1: "right"}[HAND],
			"nose": exported(local(0, 0, 0)), "tail": exported(local(LENGTH, 0, 0)), "gravity": exported(local(CG, 0, 0)),
			"mount": exported(local(middle, 0, SKIN)), "lugs": [exported(local(s, 0, SKIN)) for s in LUGS],
			"turret": {"centre": exported(local(BALL["centre"], 0, 0)), "ahead": BALL["stow"]},   # where its line of sight starts, and the pitch that brings it ahead
		},
	}


def places():
	# The pylon's points file: its place on the jet by the pod's own mount, its
	# length and its middle, and where the pod hangs on each station that takes it
	corners = [NODES["pylon"].matrix_world @ v.co for v in NODES["pylon"].data.vertices]
	low, high = (Vector([way(v[axis] for v in corners) for axis in range(3)]) for way in (min, max))
	return {
		"frame": {"origin": {"station": round(CG, 4), "about": "the pod's own, as it hangs on this pylon"}},
		"joints": {},   # none of it moves
		"points": {"length": round(high.x - low.x, 5), "middle": exported((low + high) / 2), "mount": exported(local(sum(LUGS) / 2, 0, SKIN)), "stations": {number: stood(number) for number in sorted(LAYOUT["stations"])}},
	}


def main():
	folder, keep = option("--cache"), option("--bakes")
	out = [a for a in ARGS[1:] if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	if KIND == "litening-pylon":
		node("pylon", pylon())
	else:
		node("body", body(), crease=25)   # the lugs' 27 deg edge where the flare meets the bail stays an edge
		node("nose", cheeks(), origin=local(LAYOUT["joint"]["body"], 0, 0))
		node("ball", turret(), origin=local(BALL["centre"], 0, 0))
		moving()
		hung("ball", "nose")
		for window in WINDOWS:
			pane(window)
	bpy.context.view_layer.update()
	solid = [NODES[name] for name in sorted(painting.PARTS) if name in NODES]
	if "--whole" not in sys.argv:
		hidden.remove(solid, lambda o: o.name if o.name in JOINTS else None)
	for o in solid:
		faired(o)
	if "--draft" not in sys.argv:
		atlas(folder, keep)
	for o in solid:   # the atlas's own mark, no use to the engine
		o.data.attributes.remove(o.data.attributes["wrap"])
	# no tangents: Blender sums them across threads, so two builds of a pod
	# differed in one's last digit; the engine takes them from the atlas's own
	# directions, as it does the jet's
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False)
	Path(out[1]).write_text(json.dumps(places() if KIND == "litening-pylon" else points(), indent="\t") + "\n")


if __name__ == "__main__":
	main()
