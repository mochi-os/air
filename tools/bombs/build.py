# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds one of Air's bombs (claude/plans/air-ground.md, Model files) from
# nothing on each run: every number comes from facts.json, the cited sizes and
# the layout measured on the photos. Writes the model as glTF binary and its
# points file: true metres in the engine's axes (x forward along the bomb, y up
# toward its lugs, z to its right), origin on the axis at the centre of
# gravity. Stations are inches aft of the case's nose face, the proximity
# sensor ahead of it at negative stations.
#
# The parts: the case, a body of revolution on its measured profile, with its
# suspension lugs (MS3314, built from the specification's drawing), the DSU-33
# proximity sensor in its nose well and the arming safety switch in its
# charging well (`body`); the conical
# fin, its cone and blades (`fin`); and what hangs only while the bomb is on
# its rack, the arming wire and the switch's cable and lanyard (`hung`, a show
# joint: the copy that falls hides it).
#
# Its paint is an atlas (layout.atlas texels a side) baked over every part:
# ambient occlusion, the materials' colours and what paint.py lays over them,
# with a normal map of the coating's bumps; --draft leaves both out. --cache
# DIR keeps the atlas's UVs and bakes there between builds, under a key of
# everything they come from (../cache.py). --facts FILE builds from another
# facts file; --whole keeps the hidden faces, every part a closed solid, for
# the tests' probes; --bakes FILE keeps the bakes for a look at the paint
# without Blender.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- BOMB OUT.glb OUT.json [--draft] [--cache DIR] [--facts FILE] [--whole] [--bakes FILE]   (BOMB: blu111, bsu86, gbu38, blu110, gbu32, blu117 or gbu31)
import json, math, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np
import mathutils
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import paint as painting  # noqa: E402
import cache  # noqa: E402
import hidden  # noqa: E402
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
# Meridians round a body of revolution: the case's facets sag 0.01 in
SIDES = 48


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


def kind(table, name):
	# A kind's entry: its own keys over its base's, each replacing the base's
	# whole (a store built on another's case: the BLU-111 on its retarding
	# tail), and a key it sets to null leaving the base's out (a laser kit's
	# seeker in place of the DSU-33)
	entry = table[name]
	if "base" not in entry:
		return entry
	return {k: v for k, v in {**kind(table, entry["base"]), **entry}.items() if k != "base" and v is not None}


def linear(srgb):
	return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in srgb)) + (1,)


BOMB = ARGS[0]
SPEC = kind(FACTS, BOMB)
LAYOUT = plain(kind(FACTS["layout"], BOMB))
NODES, HINGES, JOINTS, MATERIALS = {}, {}, {}, {}
COLOURS = {name: linear(colour) for name, colour in LAYOUT["finishes"].items() if name != "sheen"}
SHEEN = LAYOUT["finishes"].get("sheen")
# The lugs' stations, forward first: the forward lug's, measured, and the
# spacing the rack's hooks set (MIL-STD-8591 fig 5)
LUGS = [LAYOUT["lug"], LAYOUT["lug"] + value(SPEC["lugs"]["spacing"])]
# The centre of gravity: midway between the lugs, as the rack's standard asks
# of every 14 in store (MIL-STD-8591 fig 5 and 5.7.1.2)
CG = LUGS[0] + value(SPEC["gravity"])
# The charging receptacle's station, the cited distance aft of the forward lug
# (MIL-STD-8591 fig 5)
CHARGING = LUGS[0] + value(SPEC["charging"])


def point(station, off=0.0, roll=0.0):
	# Blender's axes (x forward, y port, z up) from a station, a distance off
	# the axis and a roll (degrees from up, toward the bomb's right), inches
	a = math.radians(roll)
	return Vector(((CG - station) * INCH, -off * math.sin(a) * INCH, off * math.cos(a) * INCH))


def local(station, across, up):
	# Blender's axes from a station, inches to the bomb's right and inches up
	return Vector(((CG - station) * INCH, -across * INCH, up * INCH))


def exported(v):
	return [round(v.x, 5), round(v.z, 5), round(-v.y, 5)]


def material(name):
	if name not in MATERIALS:
		m = bpy.data.materials.new(name)
		m.use_nodes = True
		principled = m.node_tree.nodes["Principled BSDF"]
		principled.inputs["Base Color"].default_value = COLOURS[name]
		m.diffuse_color = COLOURS[name]
		if SHEEN and name == "metal":
			principled.inputs["Metallic"].default_value = SHEEN["metallic"]
			principled.inputs["Roughness"].default_value = SHEEN["roughness"]
		MATERIALS[name] = m
	return MATERIALS[name]


def node(name, pieces, parent=None, crease=35, origin=None):
	# An object of closed pieces, each (vertices, faces, finish), shaded smooth
	# but across edges whose faces turn `crease` degrees or more. Its origin is
	# on the bomb's, or for a part that turns or slides, `origin` (Blender's
	# axes, metres): its hinge, where its joint turns it. Every node rests
	# unrotated
	origin = origin or Vector()
	vertices, faces, finishes = [], [], []
	for v, f, finish in pieces:
		faces += [tuple(len(vertices) + i for i in face) for face in f]
		finishes += [finish] * len(f)
		vertices += [Vector(x) - origin for x in v]
	data = bpy.data.meshes.new(name)
	data.from_pydata(vertices, [], faces)
	names = sorted(set(finishes))
	for n in names:
		data.materials.append(material(n))
	for polygon, n in zip(data.polygons, finishes):
		polygon.material_index = names.index(n)
	data.validate()
	bm = bmesh.new()
	bm.from_mesh(data)
	bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
	bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
	bm.to_mesh(data)
	bm.free()
	data.shade_smooth()
	data.set_sharp_from_angle(angle=math.radians(crease))
	obj = bpy.data.objects.new(name, data)
	bpy.context.scene.collection.objects.link(obj)
	obj.location = origin - (HINGES[parent] if parent else Vector())
	if parent:
		obj.parent = NODES[parent]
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


def stations(knots, cuts=(), step=0.5):
	# The rings of a profile: every knot, every cut (a band's edge, a part's
	# end) and no further apart than `step` inches between them
	ends = sorted({float(k[0]) for k in knots} | {float(c) for c in cuts if knots[0][0] < c < knots[-1][0]})
	out = []
	for a, b in zip(ends, ends[1:]):
		n = max(1, math.ceil((b - a) / step - 1e-9))
		out += [a + (b - a) * i / n for i in range(n)]
	return out + [ends[-1]]


def revolved(rings, rolls=None, front=True, back=True):
	# A closed body of revolution from (station, radius) rings: a ring of zero
	# radius is a point, otherwise the ends are capped flat
	rolls = rolls or [360 * i / SIDES for i in range(SIDES)]
	n = len(rolls)
	vertices, faces, made = [], [], []
	for s, r in rings:
		if r <= 1e-6:
			made.append([len(vertices)])
			vertices.append(point(s))
			continue
		made.append(list(range(len(vertices), len(vertices) + n)))
		vertices += [point(s, r, roll) for roll in rolls]
	for a, b in zip(made, made[1:]):
		for i in range(n):
			j = (i + 1) % n
			if len(a) == 1 and len(b) == 1:
				continue
			if len(a) == 1:
				faces.append((a[0], b[j], b[i]))
			elif len(b) == 1:
				faces.append((a[i], a[j], b[0]))
			else:
				faces.append((a[i], a[j], b[j], b[i]))
	if front and len(made[0]) > 1:
		faces.append(tuple(made[0]))
	if back and len(made[-1]) > 1:
		faces.append(tuple(reversed(made[-1])))
	return vertices, faces


def case():
	# The case: its measured profile from the nose face to the fin's skirt,
	# on a monotone cubic through the knots; the nose face a flat annulus
	# into the nose well, closed under the sensor's collar. A layout's "end"
	# cuts it short where a kit's shroud takes over, closed flat there
	profile = LAYOUT["profile"]
	radius = monotone(profile)
	cuts = [s for band in LAYOUT.get("bands", []) for s in band["station"]] + LUGS + [CHARGING]
	rings = [(s, radius(s)) for s in stations(profile, cuts)]
	end = LAYOUT.get("end")
	if end is not None:
		rings = [(s, r) for s, r in rings if s < end - 1e-6] + [(end, radius(end))]
	well = LAYOUT["sensor"]["well"]
	return revolved([(profile[0][0], well)] + rings)


def turned(station, across, up, roll):
	# Blender's axes from a station and a place across (to the right) and up
	# in a plane turned `roll` degrees about the axis from the top toward the
	# bomb's right, inches
	a = math.radians(roll)
	return Vector(((CG - station) * INCH, -(up * math.sin(a) + across * math.cos(a)) * INCH, (up * math.cos(a) - across * math.sin(a)) * INCH))


def slab(outline, width, roll):
	# A closed prism: an outline of (station, inches off the axis) in the
	# plane through the axis at `roll`, `width` across it
	n = len(outline)
	vertices = [turned(s, side * width / 2, r, roll) for side in (-1, 1) for s, r in outline]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def pad(outline, low, high, roll):
	# A closed prism standing off the axis at `roll`: an outline of (station,
	# inches across) seen from outside, from `low` to `high` inches off the axis
	n = len(outline)
	vertices = [turned(s, a, r, roll) for r in (low, high) for s, a in outline]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def lobed(rings, rim, sides=96):
	# A closed solid about the axis whose rim's radius changes round it: each
	# ring a (station, inset), its radius rim(roll) less the inset, the ends
	# capped flat
	rolls = [360 * i / sides for i in range(sides)]
	vertices, made = [], []
	for s, inset in rings:
		made.append(list(range(len(vertices), len(vertices) + sides)))
		vertices += [point(s, rim(roll) - inset, roll) for roll in rolls]
	faces = [(a[i], a[(i + 1) % sides], b[(i + 1) % sides], b[i]) for a, b in zip(made, made[1:]) for i in range(sides)]
	return vertices, faces + [tuple(made[0]), tuple(reversed(made[-1]))]


def sensor():
	# The DSU-33 proximity sensor in the nose well (layout.sensor): its radome,
	# half an ellipse of a dome springing from a cylindrical skirt; the black
	# collar seated on the nose face, the cited diameter across its lobes,
	# which stand over the tabs, its rim stepping in between them; round the
	# skirt's foot the tabs that stand to the collar's rim and slope down to
	# the skirt, and a screw boss between each pair, open at its front in a
	# pocket (paint.py draws the screw's head on the pocket's back); ahead of
	# them the skirt's moulded ribs, their forward ends sloping into the dome;
	# and in the well behind the face its neck and its body, to the cited
	# length behind the tip
	spec = LAYOUT["sensor"]
	wide = value(SPEC["sensor"]["diameter"]) / 2
	thick, skirt = spec["collar"], spec["skirt"]
	spring, tip = spec["dome"]
	steps = 24
	rings = [(-tip, 0.0)] + [(-spring - (tip - spring) * math.cos(math.pi / 2 * i / steps), skirt * math.sin(math.pi / 2 * i / steps)) for i in range(1, steps + 1)]
	pieces = [revolved(rings + [(-thick, skirt)]) + ("sensor",)]
	bevel = 0.06
	lobes = spec["lobes"]

	def rim(roll):
		# the collar's rim: full over each tab, stepped in round each boss
		pitch = 360 / lobes["count"]
		away = abs((roll + pitch / 2) % pitch - pitch / 2)
		return wide - lobes["step"] * min(1.0, max(0.0, (away - (lobes["span"] - lobes["ramp"]) / 2) / lobes["ramp"]))

	pieces.append(lobed([(-thick, bevel), (-thick + bevel, 0.0), (-bevel, 0.0), (0.0, bevel)], rim) + ("collar",))
	(depth, neck), body = spec["neck"], spec["body"]
	end = value(SPEC["sensor"]["length"]) - tip
	pieces.append(revolved([(0.0, neck), (depth, neck)]) + ("collar",))
	pieces.append(revolved([(depth, body), (end, body)]) + ("sensor",))
	tabs, bosses = spec["tabs"], spec["bosses"]
	foot, top = skirt - 0.1, wide - bevel   # sunk into the skirt; level with the collar's rim
	for k in range(tabs["count"]):
		outline = [(-thick, foot), (-thick, top), (-thick - tabs["length"], top), (-thick - tabs["length"] - tabs["ramp"], skirt), (-thick - tabs["length"] - tabs["ramp"], foot)]
		pieces.append(slab(outline, tabs["width"], 360 * k / tabs["count"]) + ("sensor",))
	for k in range(bosses["count"]):
		roll = 360 * (k + 0.5) / bosses["count"]
		front, crown = -thick - bosses["length"], skirt + bosses["height"]
		half, (gap, deep) = bosses["width"] / 2, bosses["pocket"]
		outline = [(-thick, -half), (front, -half), (front, -gap / 2), (front + deep, -gap / 2), (front + deep, gap / 2), (front, gap / 2), (front, half), (-thick, half)]
		pieces.append(pad(outline, foot, crown, roll) + ("sensor",))
	ribs = spec["ribs"]
	crest, under = skirt + ribs["depth"], skirt - 0.01   # each rib's foot just under the skirt's facets, which sag 0.005 in
	start, end = ribs["span"]
	sunk = skirt * math.sqrt(1 - ((end - spring) / (tip - spring)) ** 2) - 0.01 if end > spring else under   # just under the dome where the rib ends
	for k in range(ribs["count"]):
		outline = [(-start, under), (-start, crest), (-end + ribs["taper"], crest), (-end, sunk)]
		pieces.append(slab(outline, ribs["width"], 360 * k / ribs["count"]) + ("sensor",))
	return pieces


def lug(station):
	# An MS3314 suspension lug (MS3314B fig 1; MIL-STD-8591 fig 3) on the case's
	# top at `station`, its eye's bottom level with the case (NAVEDTRA 14313 ch
	# 13 fig 13-2): what three outlines leave of a solid, as the drawing gives
	# it, cut exactly so each edge lies where two outlines cross. Seen along
	# the bomb, an arch: the head (`width` across, its top corners `corner`
	# round) over the eye (`eye` wide, `crossbar` up), open to the case. Seen
	# from the side, the bail `blade` wide, its crown a full round (R.203's
	# tolerance reaches the bail's half width), drafted `draft` degrees each
	# side below it and flaring at `flare` degrees from level out to the base.
	# From above, the base's circle, `width` across. Where two outlines would
	# only touch (the head's sides on the circle, the crown's top on the
	# head's), one stands a few thousandths inside, so every cut crosses.
	spec = SPEC["lug"]
	base = value(spec["width"]) / 2
	height = value(spec["height"])
	eye = value(spec["eye"]) / 2
	under = value(spec["crossbar"])
	corner = value(spec["corner"])
	bail = value(spec["blade"]) / 2
	draft = math.tan(math.radians(value(spec["draft"])))
	flare = 1 / math.tan(math.radians(value(spec["flare"])))
	top = RADIUS_AT(station)
	sink = LAYOUT["lugsink"]
	below = -sink - 0.1   # the arch's and the bail's feet, under the circle's, which ends the lug
	crown = height - 0.005 - bail   # the crown's centre
	kink = (base - bail - draft * crown) / (flare - draft)   # where the flare meets the drafted bail

	def arc(across, up, radius, start, end, steps):
		return [(across + radius * math.cos(math.radians(start + (end - start) * i / steps)),
			up + radius * math.sin(math.radians(start + (end - start) * i / steps))) for i in range(steps + 1)]

	def prism(outline, ends, place):
		# a closed prism of a plane outline between two ends along its axis
		vertices = [place(e, p, q) for e in ends for p, q in outline]
		n = len(outline)
		faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
		return vertices, faces

	reach = base + 0.3
	front = [(-base, below)] + arc(corner - base, height - corner, corner, 180, 90, 10) + arc(base - corner, height - corner, corner, 90, 0, 10)
	front += [(base, below), (eye, below), (eye, under), (-eye, under), (-eye, below)]
	rise = [below, kink, crown]
	side = [(base - flare * z if z < kink else bail + draft * (crown - z), z) for z in rise] + arc(0.0, crown, bail, 0, 180, 24)[1:-1]
	side += [(-a, z) for a, z in reversed(side[:len(rise)])]
	circle = [(math.cos(2 * math.pi * i / 48) * (base - 0.002), math.sin(2 * math.pi * i / 48) * (base - 0.002)) for i in range(48)]
	solids = [
		prism(front, (station - reach, station + reach), lambda s, a, z: local(s, a, top + z)),
		prism(side, (-reach, reach), lambda a, s, z: local(station + s, a, top + z)),
		prism(circle, (-sink, height + 0.3), lambda z, a, s: local(station + s, a, top + z)),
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
	return [(vertices, faces)]


def cylinder(centre, radius, bottom, top, sides=16):
	# An upright round post on the case's top at station `centre`, from
	# `bottom` to `top` inches above the case's top line there
	ring = [(math.cos(2 * math.pi * i / sides), math.sin(2 * math.pi * i / sides)) for i in range(sides)]
	h = RADIUS_AT(centre)
	vertices = [local(centre + radius * c, radius * s, h + z) for z in (top, bottom) for c, s in ring]
	n = sides
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
	return vertices, faces


def switch():
	# The charging receptacle's red ring and steel retaining ring, and the Mk
	# 122 arming safety switch's switching unit seated in them (NAVEDTRA 14313
	# ch 1 fig 1-10, ch 13 p13-6): each an upright cylinder its layout sizes
	out = []
	for part in LAYOUT["charging"]["parts"]:
		out.append(cylinder(CHARGING, part["radius"], part["bottom"], part["top"], part.get("sides", 24)) + (part.get("finish", "metal"),))
	return out


def blades():
	# The fin's four blades in an X to the lugs (NAVEDTRA 14313 ch 13 p13-7),
	# each its planform (station, inches off the axis) as a slab in the plane
	# through the axis at its roll, its root sunk into the cone
	spec = LAYOUT["fin"]["blades"]
	out = []
	for roll in (45, 135, 225, 315):
		a = math.radians(roll)
		normal = Vector((0, -math.cos(a), -math.sin(a)))
		outline = spec["outline"]
		n = len(outline)
		t = spec["thickness"] / 2
		vertices = [point(s, r, roll) + normal * (side * t * INCH) for side in (1, -1) for s, r in outline]
		faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
		out.append((vertices, faces, "fin"))
	return out


def fin():
	# The conical fin: the cone on its measured profile, from its skirt's edge
	# over the case's end (the case's visible end, a step of the coating's
	# thickness) to its aft end, and its blades. With a bore (the Mk 84's fin)
	# the aft end is open: the profile turns in across the end to the bore's
	# wall, runs forward along it `depth` inches and closes on its floor
	spec = LAYOUT["fin"]
	radius = monotone(spec["cone"])
	rings = [(s, radius(s)) for s in stations(spec["cone"], step=0.5)]
	bore = spec.get("bore")
	if bore:
		end = rings[-1][0]
		rings += [(end, bore["radius"]), (end - bore["depth"], bore["radius"]), (end - bore["depth"], 0.0)]
	return [revolved(rings) + ("fin",)] + blades()


def at(station, across, out, roll):
	# Blender's axes in a part's own frame round the axis: a station, inches
	# square to the part's radial toward increasing roll, and inches out along
	# its radial at `roll` (degrees from up, toward the bomb's right)
	a = math.radians(roll)
	return Vector(((CG - station) * INCH, (-out * math.sin(a) - across * math.cos(a)) * INCH, (out * math.cos(a) - across * math.sin(a)) * INCH))


def turning(roll):
	# The axis a part at `roll` turns about on its hinge (Blender's axes):
	# square to the bomb's axis and to the part's radial, so a positive turn
	# swings what lies forward of the hinge outward
	a = math.radians(roll)
	return Vector((0, -math.cos(a), -math.sin(a)))


def swept(sections):
	# A closed body lofted through sections, each a ring of points in order
	# round it (Vectors, all the same count), its ends capped flat
	n = len(sections[0])
	vertices = [v for s in sections for v in s]
	faces = []
	for k in range(len(sections) - 1):
		for i in range(n):
			j = (i + 1) % n
			faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
	faces.append(tuple(reversed(range(n))))
	faces.append(tuple(range((len(sections) - 1) * n, len(sections) * n)))
	return vertices, faces


def plate(outline, hole, normal, thickness):
	# A flat plate: its outline (Vectors in order, one face) and an optional
	# hole through it, the other face `thickness` inches along `normal`
	loops = [outline] + ([hole] if hole else [])
	flat = [v for loop in loops for v in loop]
	triangles = mathutils.geometry.tessellate_polygon([[tuple(v) for v in loop] for loop in loops])
	n = len(flat)
	shift = normal.normalized() * thickness * INCH
	vertices = flat + [v + shift for v in flat]
	faces = [tuple(f) for f in triangles] + [tuple(n + i for i in reversed(f)) for f in triangles]
	start = 0
	for loop in loops:
		m = len(loop)
		for i in range(m):
			a, b = start + i, start + (i + 1) % m
			faces.append((a, b, n + b, n + a))
		start += m
	return vertices, faces


def rounded(left, right, low, high, corner, steps=4):
	# A rectangle's outline with round corners, in (station, width) pairs,
	# in order round it
	out = []
	for cs, cw, start in ((right - corner, high - corner, 0), (left + corner, high - corner, 90), (left + corner, low + corner, 180), (right - corner, low + corner, 270)):
		for k in range(steps + 1):
			a = math.radians(start + 90 * k / steps)
			out.append((cs + corner * math.cos(a), cw + corner * math.sin(a)))
	return out


# The retarding tail's four blades: each at its roll, top, right, bottom
# and left (the wing pairs in an X between them, the walls in a +)
BLADES = (0, 90, 180, 270)


def wing(spec, roll, side):
	# A blade's wing on its `side` (+1 toward increasing roll: the full wing;
	# -1 the tapered one), from its wall's foot out to the tip the wing pair
	# shares on the diagonal: its plate with its window, and on the tapered
	# wing the wedge. Returns the pieces, and a function placing a point by
	# station and the radius its outer edge reaches there
	walls, wings = spec["walls"], spec["wings"]
	root = Vector((side * walls["outer"], walls["foot"]))
	reach = wings["tip"] / math.sqrt(2)
	along = (Vector((side * reach, reach)) - root).normalized()
	# the plate's thickness toward the blade's middle: its outer face, on the
	# line from foot to tip, faces its pair's other wing
	inward = Vector((-along.y, along.x)) * side

	def width(radius):
		b = root.dot(along)
		return -b + math.sqrt(max(b * b - (root.length_squared - radius * radius), 0.0))

	def place(station, w, lift=0.0):
		q = root + along * w + inward * lift
		return at(station, q.x, q.y, roll)

	edge = wings["full"] if side > 0 else wings["tapered"]
	outline = [(wings["front"], 0.0)] + [(s, width(r)) for s, r in edge] + [(wings["back"], 0.0)]
	s0, s1, r0, r1 = wings["windows"]["full" if side > 0 else "tapered"]
	hole = rounded(s0, s1, width(r0), width(r1), wings["windows"]["corner"])
	normal = place(0, 0, 1) - place(0, 0, 0)
	pieces = [plate([place(s, w) for s, w in outline], [place(s, w) for s, w in hole], normal, wings["thickness"]) + ("fin",)]
	if side < 0:
		# the 25 deg wedge on the tapered wing's exposed face at its aft tip,
		# rising aft (navedtra14313ch1 p1-29: it spins the bomb)
		wedge = spec["wedge"]
		w0, w1 = width(wedge["inner"]), width(wedge["outer"])
		lift = wings["thickness"]
		rise = (wedge["back"] - wedge["front"]) * math.tan(math.radians(wedge["angle"]))
		v = [place(wedge["front"], w0, lift), place(wedge["front"], w1, lift), place(wedge["back"], w1, lift), place(wedge["back"], w0, lift),
			place(wedge["back"], w1, lift + rise), place(wedge["back"], w0, lift + rise)]
		pieces.append((v, [(0, 3, 2, 1), (0, 1, 4, 5), (3, 5, 4, 2), (0, 5, 3), (1, 2, 4)], "fin"))
	return pieces


def wall(spec, roll, side):
	# One of a blade's two hairpin walls: a slab between its inner and outer
	# faces, from its foot to its top (rounded over, as its fold is), along
	# its run from the band to just past the pin
	walls = spec["walls"]
	top = monotone(walls["top"])
	inner, outer = side * walls["inner"], side * walls["outer"]
	middle, bend = (inner + outer) / 2, abs(outer - inner) / 2
	sections = []
	for s in stations(walls["top"] + [[walls["back"], walls["top"][-1][1]]], step=1.0):
		h = top(s) - bend
		ring = [at(s, inner, walls["foot"], roll), at(s, outer, walls["foot"], roll)]
		for k in range(9):
			a = math.pi * k / 8
			ring.append(at(s, middle + (outer - middle) * math.cos(a), h + bend * math.sin(a), roll))
		sections.append(ring)
	return swept(sections)


def box(corners):
	# A closed box from its eight corners: the four of one end in order,
	# then the four of the other in the same order
	return corners, [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]


def linkage(spec, angle):
	# Where the struts put the collar for a blade turned `angle` degrees open:
	# each strut's ends, on the collar's pin (on its ring, forward) and the
	# blade's (inside its channel, `blade` inches forward of its pin), apart
	# by the strut's length. Returns the collar's station and the strut's
	# angle from the axis toward the blade's radial (degrees, 180 pointing aft)
	pin, struts, collar = spec["pin"], spec["struts"], spec["collar"]
	a = math.radians(angle)
	u, v = struts["blade"], struts["pin"] - pin["radius"]
	forward, out = u * math.cos(a) - v * math.sin(a), u * math.sin(a) + v * math.cos(a)
	station, radius = pin["station"] - forward, pin["radius"] + out
	rise = radius - collar["pin"]
	run = math.sqrt(struts["length"] ** 2 - rise ** 2)
	return station - run, math.degrees(math.atan2(rise, -run))


def retarding():
	# The BSU-86A/B: its fixed parts (the band and its dish, the support tube,
	# the hub with its pins, the shock absorber and the band's latch) on the
	# fin node; the collar sliding on the tube; each blade's struts riding
	# the collar; and the four blades, each turning about its pin. Their
	# joints run on the "open" drive, 0 shut to 1 open: the blades turn in
	# proportion, the collar and struts as the linkage solves them
	spec = LAYOUT["fin"]
	ring, hub, pin, collar, struts = spec["ring"], spec["hub"], spec["pin"], spec["collar"], spec["struts"]
	opened = value(SPEC["open"])
	shut, _ = linkage(spec, 0)
	wide, _ = linkage(spec, opened)
	fixed = [revolved([(ring["front"], ring["radius"]), (ring["back"], ring["radius"])] + [tuple(k) for k in spec["dish"]] + [(hub["front"], spec["tube"])]) + ("fin",)]
	nipple = hub["nipple"]
	fixed.append(revolved([(hub["front"], 0.0), (hub["front"], hub["boss"]), (hub["back"], hub["boss"]), (hub["back"], nipple["radius"]),
		(nipple["back"], nipple["radius"]), (nipple["back"], nipple["bore"]), (nipple["back"] - 0.6, nipple["bore"]), (nipple["back"] - 0.6, 0.0)]) + ("metal",))
	absorber = spec["absorber"]
	start = wide + collar["length"] / 2
	rings = [(s, absorber["radius"] + absorber["ripple"] * math.sin(2 * math.pi * (s - start) / absorber["pitch"])) for s in np.linspace(start, hub["front"], max(2, int((hub["front"] - start) / 0.15)) + 1)]
	fixed.append(revolved(rings) + ("brass",))
	w = hub["width"] / 2
	for roll in BLADES:
		fixed.append(box([at(s, c, r, roll) for s in (hub["front"], hub["back"]) for c, r in ((-w, hub["boss"] * 0.8), (w, hub["boss"] * 0.8), (w, hub["reach"]), (-w, hub["reach"]))]) + ("metal",))
		# the pin through the clevis and both walls
		fixed.append(tube([(pin["station"], *rotated(c, pin["radius"], roll)) for c in (-pin["reach"], pin["reach"])], pin["diameter"] / 2, 12) + ("brass",))
	latch = spec["latch"]
	lw, lh = latch["width"] / 2, latch["height"]
	fixed.append(box([at(s, c, r, latch["roll"]) for s in (latch["station"] - latch["length"] / 2, latch["station"] + latch["length"] / 2)
		for c, r in ((-lw, ring["radius"] - 0.05), (lw, ring["radius"] - 0.05), (lw, ring["radius"] + lh), (-lw, ring["radius"] + lh))]) + ("metal",))
	node("fin", fixed)
	# the collar at its shut place on the tube, sliding aft as the blades open
	centre = point(shut)
	pieces = [revolved([(shut - collar["length"] / 2, collar["radius"]), (shut + collar["length"] / 2, collar["radius"])]) + ("metal",)]
	for roll in BLADES:
		pieces.append(box([at(s, c, r, roll) for s in (shut - collar["length"] / 2, shut + collar["length"] / 2)
			for c, r in ((-0.95, collar["radius"] - 0.1), (0.95, collar["radius"] - 0.1), (0.95, collar["pin"] + 0.3), (-0.95, collar["pin"] + 0.3))]) + ("metal",))
	node("collar", pieces, origin=centre)
	keys = np.linspace(0, 1, 21)
	travel = [[round(float(k), 3), round((shut - linkage(spec, opened * k)[0]) * INCH, 5)] for k in keys]   # aft: Blender's x falls
	JOINTS["collar"] = {"motion": "slide", "axis": [1, 0, 0], "drive": "open", "keys": travel}
	for i, roll in enumerate(BLADES, 1):
		# the strut pair from the collar's pin to the blade's, at rest shut
		_, lean = linkage(spec, 0)
		hinge = at(shut, 0, collar["pin"], roll)
		pieces = []
		for c in (-struts["apart"], struts["apart"]):
			ends = [(shut, collar["pin"]), (shut + struts["length"] * -math.cos(math.radians(lean)), collar["pin"] + struts["length"] * math.sin(math.radians(lean)))]
			half, deep = struts["thickness"] / 2, struts["width"] / 2
			pieces.append(box([at(s, c + dc, r + dr, roll) for s, r in ends for dc, dr in ((-half, -deep), (half, -deep), (half, deep), (-half, deep))]) + ("metal",))
		node(f"strut_{i}", pieces, parent="collar", origin=hinge)
		axis = turning(roll)
		JOINTS[f"strut_{i}"] = {"motion": "rotate", "axis": exported(axis), "drive": "open",
			"keys": [[round(float(k), 3), round(math.radians(linkage(spec, opened * k)[1] - lean), 5)] for k in keys]}
		# the blade: its two walls, its wings, and the cross bolt its struts
		# pin to, turning about the hub's pin
		pieces = [wall(spec, roll, side) + ("fin",) for side in (-1, 1)]
		for side in (-1, 1):
			pieces += wing(spec, roll, side)
		bolt = pin["station"] - struts["blade"]
		pieces.append(tube([(bolt, *rotated(c, struts["pin"], roll)) for c in (-spec["walls"]["inner"], spec["walls"]["inner"])], 0.2, 8) + ("metal",))
		node(f"blade_{i}", pieces, origin=at(pin["station"], 0, pin["radius"], roll))
		JOINTS[f"blade_{i}"] = {"motion": "rotate", "axis": exported(axis), "drive": "open", "keys": [[0, 0], [1, round(math.radians(opened), 5)]]}


def rotated(across, out, roll):
	# A point's (inches right, inches up) off the axis in the bomb's frame,
	# from its place in a part's frame at `roll` (as at())
	a = math.radians(roll)
	return (out * math.sin(a) + across * math.cos(a), out * math.cos(a) - across * math.sin(a))


def frontal(opened):
	# The open blades' and struts' frontal area outside the case (m²): their
	# triangles, turned open, cast on the plane square to the axis and filled
	# on a 0.1 in grid, less the case's own disc, whose drag the shut table
	# already holds
	step, reach = 0.1, 40.0
	n = int(2 * reach / step)
	grid = np.zeros((n, n), bool)
	parts = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(("blade_", "strut_"))]
	for o in parts:
		joint = JOINTS[o.name]
		k = 1.0
		angle = np.interp(k, [q[0] for q in joint["keys"]], [q[1] for q in joint["keys"]])
		axis = Vector(joint["axis"])
		turn = mathutils.Matrix.Rotation(angle, 4, Vector((axis.x, -axis.z, axis.y)))
		base = o.matrix_world.copy()
		if o.parent:   # a strut rides the collar's slide
			travel = np.interp(k, [q[0] for q in JOINTS["collar"]["keys"]], [q[1] for q in JOINTS["collar"]["keys"]])
			base = mathutils.Matrix.Translation(Vector((travel, 0, 0))) @ base
		matrix = base @ turn
		mesh = o.data
		for polygon in mesh.polygons:
			corners = [matrix @ mesh.vertices[v].co for v in polygon.vertices]
			yz = np.array([[(-c.y) / INCH, c.z / INCH] for c in corners])
			cells = ((yz + reach) / step)
			lo, hi = np.floor(cells.min(0)).astype(int), np.ceil(cells.max(0)).astype(int)
			if (hi - lo).max() <= 0:
				continue
			xs, ys = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1), indexing="ij")
			points = np.stack([xs.ravel() + 0.5, ys.ravel() + 0.5], -1)
			inside = np.ones(len(points), bool)
			sign = None
			for a, b in zip(cells, np.roll(cells, -1, 0)):
				cross = (b[0] - a[0]) * (points[:, 1] - a[1]) - (b[1] - a[1]) * (points[:, 0] - a[0])
				side = cross >= 0
				if sign is None:
					sign = side
					continue
				inside &= side == sign
			hit = points[inside].astype(int)
			hit = hit[(hit[:, 0] >= 0) & (hit[:, 0] < n) & (hit[:, 1] >= 0) & (hit[:, 1] < n)]
			grid[hit[:, 0], hit[:, 1]] = True
	centres = (np.arange(n) + 0.5) * step - reach
	yy, zz = np.meshgrid(centres, centres, indexing="ij")
	outside = np.hypot(yy, zz) > value(SPEC["diameter"]) / 2
	return float((grid & outside).sum() * (step * INCH) ** 2)


def tube(path, radius, sides=8):
	# A closed tube of `radius` inches along a path of (station, across, up)
	# points in inches, its rings square to the path, turned along it without
	# twist (each ring's frame carried from the last)
	points = [local(*p) for p in path]
	r = radius * INCH
	tangents = []
	for i in range(len(points)):
		a, b = points[max(i - 1, 0)], points[min(i + 1, len(points) - 1)]
		tangents.append((b - a).normalized())
	up = Vector((0, 0, 1)) if abs(tangents[0].z) < 0.9 else Vector((0, 1, 0))
	u = tangents[0].cross(up).normalized()
	vertices, rings = [], []
	for p, t in zip(points, tangents):
		u = (u - t * u.dot(t)).normalized()
		v = t.cross(u)
		rings.append(list(range(len(vertices), len(vertices) + sides)))
		vertices += [p + (u * math.cos(2 * math.pi * k / sides) + v * math.sin(2 * math.pi * k / sides)) * r for k in range(sides)]
	faces = []
	for a, b in zip(rings, rings[1:]):
		for i in range(sides):
			j = (i + 1) % sides
			faces.append((a[i], a[j], b[j], b[i]))
	faces.append(tuple(reversed(rings[0])))
	faces.append(tuple(rings[-1]))
	return vertices, faces


def peg(centre, direction, radius, length, sides=12):
	# A round post from `centre` (Blender's axes) `length` inches along
	# `direction`, `radius` inches round
	axis = direction.normalized()
	side = axis.orthogonal().normalized()
	other = axis.cross(side)
	ring = [side * math.cos(2 * math.pi * i / sides) + other * math.sin(2 * math.pi * i / sides) for i in range(sides)]
	vertices = [centre + axis * z * INCH + v * radius * INCH for z in (0.0, length) for v in ring]
	n = sides
	faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def outward(roll):
	# The radial at `roll` (Blender's axes)
	a = math.radians(roll)
	return Vector((0, -math.sin(a), math.cos(a)))


def inset(outline, widths):
	# A planform's outline moved in by each edge's own width (edge i runs from
	# corner i to corner i + 1), its corners where the moved edges meet
	n = len(outline)
	middle = Vector((sum(p[0] for p in outline) / n, sum(p[1] for p in outline) / n))
	lines = []
	for i in range(n):
		a, b = Vector(outline[i]), Vector(outline[(i + 1) % n])
		normal = Vector((-(b - a).y, (b - a).x)).normalized()
		if normal.dot(middle - a) < 0:
			normal = -normal
		lines.append((a + normal * widths[i], b - a))
	out = []
	for i in range(n):
		(p, d), (q, e) = lines[i - 1], lines[i]
		t = ((q - p).x * e.y - (q - p).y * e.x) / (d.x * e.y - d.y * e.x)
		out.append(p + d * t)
	return out


def bevelled(outline, roll, thickness, bevel, edge):
	# A fin's plate in the plane through the axis at `roll`: its planform
	# (station, inches off the axis; the root edge last, from the trailing
	# edge's foot back to the leading edge's) `thickness` across, its other
	# edges bevelled down to `edge` over `bevel` inches
	n = len(outline)
	inner = inset(outline, [bevel] * (n - 1) + [0.0])
	normal = turning(roll)
	loops = []
	for ring, half in ((outline, edge / 2), (inner, thickness / 2)):
		for side in (1, -1):
			loops.append([point(p[0], p[1], roll) + normal * side * half * INCH for p in ring])
	vertices = [v for loop in loops for v in loop]
	o_up, o_down, i_up, i_down = (range(k * n, (k + 1) * n) for k in range(4))
	o_up, o_down, i_up, i_down = list(o_up), list(o_down), list(i_up), list(i_down)
	faces = [tuple(i_up), tuple(reversed(i_down))]
	for i in range(n):
		j = (i + 1) % n
		faces += [(o_up[i], o_up[j], i_up[j], i_up[i]), (i_down[i], i_down[j], o_down[j], o_down[i]), (o_down[i], o_down[j], o_up[j], o_up[i])]
	return vertices, faces


def guided():
	# The JDAM tail kit: its shroud and cone on the measured profile with the
	# screws round its forward edge and its joint, the tube's dark cap, the
	# four fins with their clamp plates, and on top the umbilical connector's
	# plate (on a block where it reaches over the kit), the connector and its
	# cap's holder, the harness's cover along the case to the kit, and its
	# label; each part but the shroud, cap, joint and fins as the layout has it
	spec = LAYOUT["fin"]["tail"]
	radius = monotone(spec["profile"])
	pieces = [revolved([(s, radius(s)) for s in stations(spec["profile"], [spec["joint"]["station"]])]) + ("fin",)]
	cap = spec["cap"]
	dome = [(cap["tube"] + (cap["back"] - cap["tube"]) * math.sin(math.radians(a)), cap["radius"] * math.cos(math.radians(a))) for a in range(0, 91, 15)]
	pieces.append(revolved([(cap["front"], cap["radius"])] + dome) + ("cap",))
	for ring, aft in ([(spec["edge"], 0.0)] if "edge" in spec else []) + [(spec["joint"], spec["joint"]["aft"])]:
		s = ring["station"] + aft
		for k in range(ring["screws"]):
			roll = ring["roll"] + 360 * k / ring["screws"]
			pieces.append(peg(point(s, radius(s) - 0.05, roll), outward(roll), ring["radius"], ring["height"] + 0.05) + ("metal",))
	fins, clamp = spec["fins"], spec.get("clamps")
	for roll in fins["rolls"]:
		pieces.append(bevelled(fins["outline"], roll, fins["thickness"], fins["bevel"], fins["edge"]) + ("fin",))
		if not clamp:
			continue
		low = radius(clamp["station"]) - 0.05
		for side in (1, -1):
			normal = turning(roll) * side
			corners = [(clamp["station"] - clamp["length"] / 2, low), (clamp["station"] + clamp["length"] / 2, low), (clamp["station"] + clamp["length"] / 2, low + clamp["height"]), (clamp["station"] - clamp["length"] / 2, low + clamp["height"])]
			base = [point(s, r, roll) + normal * fins["thickness"] / 2 * INCH for s, r in corners]
			pieces.append(plate(base, None, normal, clamp["thickness"]) + ("metal",))
			for ds in (-0.25, 0.25):
				for dr in (0.25, 0.6):
					centre = point(clamp["station"] + ds, low + dr, roll) + normal * (fins["thickness"] / 2 + clamp["thickness"]) * INCH
					pieces.append(peg(centre, normal, clamp["bolts"], 0.06, 8) + ("metal",))
	p = spec["plate"]
	outline = [at(s, a, p["bottom"], 0) for s, a in rounded(p["front"], p["back"], -p["width"] / 2, p["width"] / 2, p["corner"])]
	pieces.append(plate(outline, None, outward(0), p["thickness"]) + ("fin",))
	if p["back"] - 0.5 > spec["profile"][0][0] + 0.3:
		top = radius(p["front"] + 1.0)
		block = [at(s, a, top - 0.3, 0) for s, a in rounded(spec["profile"][0][0] + 0.3, p["back"] - 0.5, -p["width"] / 2 + 0.4, p["width"] / 2 - 0.4, 0.3)]
		pieces.append(plate(block, None, outward(0), p["bottom"] - top + 0.3) + ("fin",))
	for part in [spec["connector"]] + ([spec["holder"]] if "holder" in spec else []):
		base = p["bottom"] + p["thickness"] - 0.02
		pieces.append(peg(at(part["station"], 0, base, 0), outward(0), part["radius"], part["top"] - base, 20) + ("brass",))
	cover = spec.get("cover")
	if cover:
		# a raised strip along the case's top, `width` inches across where it
		# starts, `height` deep
		half = math.degrees(cover["width"] / 2 / RADIUS_AT(cover["front"]))
		pieces.append(shell(cover["front"], cover["back"], -0.02, cover["height"] + 0.02, [], 0.5, 2.0, None, (-half, half)) + ("fin",))
	label = spec.get("label")
	if label:
		pieces.append(shell(label["front"], label["back"], -0.01, label["thickness"] + 0.01, [], 0.5, 3.0, radius, label["rolls"]) + ("label",))
	return pieces


def seeker():
	# The Paveway II's guidance group on the nose (layout.seeker): the
	# seeker's glass dome and the head behind it, the ring round the head on
	# its four struts, the neck and the cone down to the group's body, the
	# body with a shallow groove at each joint of its sections and at its aft
	# end, and the forward fairing on from it over the case's nose, seated on
	# the case in a short taper; the four canards across the group's end and
	# the fairing, and the ring of each one's boss on the body
	spec = LAYOUT["seeker"]
	tip, dome, ring, struts = spec["tip"], spec["dome"], spec["ring"], spec["struts"]
	back = tip + dome["length"]
	cap = [(back - dome["length"] * math.cos(math.radians(a)), dome["radius"] * math.sin(math.radians(a))) for a in range(0, 91, 10)]
	# the dome and the head share the ring between them; the neck runs on into the cone
	head = [(back, dome["radius"])] + [tuple(k) for k in spec["head"]] + [(spec["cone"][0][0] + 0.1, spec["head"][-1][1])]
	pieces = [revolved(cap, back=False) + ("dome",), revolved(head, front=False) + ("kit",)]
	loop = [(ring["front"], ring["inner"]), (ring["front"], ring["outer"]), (ring["back"], ring["outer"]), (ring["back"], ring["inner"]), (ring["front"], ring["inner"])]
	pieces.append(revolved(loop, front=False, back=False) + ("kit",))
	half = struts["thickness"] / 2
	for roll in struts["rolls"]:
		pieces.append(box([at(s, c, r, roll) for s in (struts["front"], struts["back"]) for c, r in ((-half, struts["low"]), (half, struts["low"]), (half, struts["high"]), (-half, struts["high"]))]) + ("kit",))
	wide = spec["radius"]
	cone = monotone(spec["cone"])
	rings = [(s, cone(s)) for s in stations(spec["cone"], step=0.4)]
	for s in sorted(spec["seams"] + [spec["end"]]):
		rings += [(s - 0.05, wide), (s, wide - 0.04), (s + 0.05, wide)]
	fairing = spec["fairing"]
	rings += [(fairing["seat"], wide), (fairing["back"], RADIUS_AT(fairing["back"]) + 0.02)]
	pieces.append(revolved(rings) + ("kit",))
	canards = spec["canards"]
	boss = canards["boss"]
	decals = spec["decals"]
	sign = decals["canards"]
	for roll in canards["rolls"]:
		pieces.append(bevelled(canards["outline"], roll, canards["thickness"], canards["bevel"], canards["edge"]) + ("kit",))
		pieces.append(peg(point(boss["station"], wide - 0.05, roll), outward(roll), boss["radius"], boss["height"] + 0.05, 20) + ("metal",))
		# its red decal on the face toward decreasing roll, standing a little proud of it
		face = sign["side"] * (canards["thickness"] / 2 - 0.005)
		outline = [at(s, face, r, roll) for s, r in ((sign["front"], sign["low"]), (sign["back"], sign["low"]), (sign["back"], sign["high"]), (sign["front"], sign["high"]))]
		pieces.append(plate(outline, None, turning(roll) * sign["side"], 0.02) + ("decal",))
	fairing = decals["fairing"]
	pieces.append(shell(fairing["front"], fairing["back"], -0.01, 0.025, [], 0.5, 2.0, lambda s: wide, tuple(fairing["rolls"])) + ("decal",))
	return pieces


def leaf(outline, near, far, roll):
	# A closed prism like slab()'s, between `near` and `far` inches across the
	# plane through the axis at `roll` rather than centred on it
	n = len(outline)
	vertices = [at(s, c, r, roll) for c in (near, far) for s, r in outline]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def wings():
	# The MXU-650 wing group (layout.fin): on the fin node its tube from the
	# collar over the case's end to its open aft end; each arm a core, a head
	# ahead of its slot and the two leaves either side of the slot, its
	# foremost edge swept forward out to its tip; the pivot's boss on each
	# leaf, and the latch release on the tube. Each wing is its own node,
	# folded in its arm's slot, its forward end round about its pivot, turning
	# about the pivot on the "open" drive until the wings' tips stand the
	# cited span apart
	spec = LAYOUT["fin"]
	tube, bore, arms, slot, wing, latch = (spec[k] for k in ("tube", "bore", "arms", "slot", "wing", "latch"))
	radius = monotone(tube)
	rings = [(s, radius(s)) for s in stations(tube, step=0.5)]
	end = rings[-1][0]
	rings += [(end, bore["radius"]), (end - bore["depth"], bore["radius"]), (end - bore["depth"], 0.0)]
	fixed = [revolved(rings) + ("fin",)]
	(s0, r0), (s1, r1) = arms["front"]
	foremost = lambda r: s0 + (r - r0) / (r1 - r0) * (s1 - s0)
	inner, reach, back, thick, gap = slot["inner"], arms["reach"], arms["back"], arms["thickness"] / 2, slot["width"] / 2
	pivot = wing["pivot"]
	for roll in arms["rolls"]:
		fixed.append(slab([(foremost(arms["root"]), arms["root"]), (foremost(inner), inner), (back, inner), (back, arms["root"])], arms["thickness"], roll) + ("fin",))
		fixed.append(slab([(foremost(inner), inner), (foremost(reach), reach), (slot["front"], reach), (slot["front"], inner)], arms["thickness"], roll) + ("fin",))
		for side in (-1, 1):
			fixed.append(leaf([(slot["front"], inner), (slot["front"], reach), (back, reach), (back, inner)], side * gap, side * thick, roll) + ("fin",))
			fixed.append(peg(at(pivot["station"], side * (thick - 0.02), pivot["radius"], roll), turning(roll) * side, pivot["boss"], pivot["height"] + 0.02, 20) + ("metal",))
	w = latch["width"] / 2
	fixed.append(box([at(s, c, r, latch["roll"]) for s in (latch["front"], latch["back"]) for c, r in ((-w, latch["low"]), (w, latch["low"]), (w, latch["high"]), (-w, latch["high"]))]) + ("fin",))
	node("fin", fixed)
	# each wing's outline in its arm's plane: round its pivot forward, square
	# aft but for its outer corner
	middle, around = pivot["radius"], (wing["outer"] - wing["inner"]) / 2
	outline = [(pivot["station"] + around * math.cos(math.pi / 2 + math.pi * k / 12), middle + around * math.sin(math.pi / 2 + math.pi * k / 12)) for k in range(13)]
	outline += [(wing["back"], wing["inner"]), (wing["back"], wing["outer"] - wing["corner"]), (wing["back"] - wing["corner"], wing["outer"])]
	half = value(SPEC["unfolded"]) / 2
	for i, roll in enumerate(arms["rolls"], 1):
		hinge = at(pivot["station"], 0, middle, roll)
		axis = turning(roll)
		corners = [at(s, 0, r, roll) - hinge for s, r in outline]

		def reach_at(angle):
			# the wing's farthest corner off the bomb's axis turned `angle` open
			turn = mathutils.Matrix.Rotation(angle, 3, axis)
			return max(math.hypot(v.y, v.z) for v in (hinge + turn @ c for c in corners)) / INCH
		sign = 1 if reach_at(0.1) > reach_at(-0.1) else -1
		low, high = 0.0, math.pi / 2
		for _ in range(60):
			mid = (low + high) / 2
			low, high = (mid, high) if reach_at(sign * mid) < half else (low, mid)
		node(f"wing_{i}", [slab(outline, wing["thickness"], roll) + ("fin",)], origin=hinge)
		JOINTS[f"wing_{i}"] = {"motion": "rotate", "axis": exported(axis * sign), "drive": "open", "keys": [[0, 0], [1, round((low + high) / 2, 5)]]}


def shell(front, back, lift, thickness, windows, step=0.2, turn=2.0, skin=None, rolls=None):
	# A sheet laid `lift` inches off a skin (the case's, or `skin`, a radius by
	# station) from `front` to `back`, `thickness` thick, with windows cut
	# through it: each (station from, to, roll from, to, corner inches), on
	# the right and mirrored on the left. A grid of cells, those whose middles
	# lie in a window left out, the window's edge vertices drawn onto its
	# round-cornered outline. `rolls` (from, to) makes it a patch, not a ring
	RADIUS_AT = skin or globals()["RADIUS_AT"]
	if rolls:
		turn = (rolls[1] - rolls[0]) / max(1, round((rolls[1] - rolls[0]) / turn))
	columns = int(round((rolls[1] - rolls[0] if rolls else 360) / turn))
	rows = max(1, int(round((back - front) / step)))
	at_station = [front + (back - front) * k / rows for k in range(rows + 1)]
	ring = not rolls
	rolls = [(rolls[0] if rolls else 0.0) + turn * i for i in range(columns + (0 if ring else 1))]
	cut = [w for w in windows] + [(w[0], w[1], -w[3], -w[2], w[4]) for w in windows]
	wrap = (lambda i: i % columns) if ring else (lambda i: i)
	exists = (lambda k, i: 0 <= k < rows and (ring or 0 <= i < columns))

	def distance(s, roll, w):
		# inches outside window w (negative inside), on the sheet unrolled
		r = RADIUS_AT(s) + lift
		cs, ca = (w[0] + w[1]) / 2, math.radians((w[2] + w[3]) / 2) * r
		hs, ha = (w[1] - w[0]) / 2, math.radians(w[3] - w[2]) / 2 * r
		a = math.radians((roll + 180) % 360 - 180) * r
		qx, qy = abs(s - cs) - (hs - w[4]), abs(a - ca) - (ha - w[4])
		return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - w[4]

	def inside(s, roll):
		return any(distance(s, roll, w) < 0 for w in cut)

	kept = {(k, i) for k in range(rows) for i in range(columns) if not inside((at_station[k] + at_station[k + 1]) / 2, rolls[i] + turn / 2)}
	edge = set()
	for k, i in kept:
		for dk, di, corners in ((-1, 0, ((0, 0), (0, 1))), (1, 0, ((1, 0), (1, 1))), (0, -1, ((0, 0), (1, 0))), (0, 1, ((0, 1), (1, 1)))):
			if (k + dk, wrap(i + di)) not in kept and exists(k + dk, i + di):
				edge |= {(k + a, wrap(i + b)) for a, b in corners}
	place = {}
	for k in range(rows + 1):
		for i in range(len(rolls)):
			s, roll = at_station[k], rolls[i]
			if (k, i) in edge:
				# drawn onto the nearest window's outline, along its gradient
				w = min(cut, key=lambda w: abs(distance(s, roll, w)))
				for _ in range(4):
					d = distance(s, roll, w)
					r = RADIUS_AT(s) + lift
					gs = (distance(s + 0.01, roll, w) - distance(s - 0.01, roll, w)) / 0.02
					ga = (distance(s, roll + math.degrees(0.01 / r), w) - distance(s, roll - math.degrees(0.01 / r), w)) / 0.02
					g = gs * gs + ga * ga
					if g < 1e-9:
						break
					s, roll = s - d * gs / g, roll - math.degrees(d * ga / g / r)
				s = min(max(s, front), back)
			place[(k, i)] = (s, roll)
	vertices, index = [], {}
	for key, (s, roll) in place.items():
		index[key] = len(vertices)
		vertices += [point(s, RADIUS_AT(s) + lift, roll), point(s, RADIUS_AT(s) + lift + thickness, roll)]
	faces = []
	for k, i in kept:
		a, b, c, d = index[(k, i)], index[(k, wrap(i + 1))], index[(k + 1, wrap(i + 1))], index[(k + 1, i)]
		faces += [(a + 1, b + 1, c + 1, d + 1), (d, c, b, a)]
		for (dk, di), (p, q) in (((-1, 0), (a, b)), ((1, 0), (c, d)), ((0, -1), (d, a)), ((0, 1), (b, c))):
			if (k + dk, wrap(i + di)) not in kept:
				faces.append((p, q, q + 1, p + 1))
	return vertices, faces


def strakes():
	# A guided kit's strakes on their saddles: the saddles as one windowed
	# sheet (round the nose, or round the case's middle with the lugs through
	# it), the strakes standing out along it, rising from their fronts to full
	# height and, given an "end", falling again to their backs; and any straps
	# round the saddles with their latches
	spec = LAYOUT["strakes"]
	top = lambda s: RADIUS_AT(s) + spec["lift"] + spec["thickness"]
	pieces = [shell(spec["front"], spec["back"], spec["lift"], spec["thickness"], spec["windows"]) + ("fin",)]
	k = spec["strakes"]
	for roll in k["rolls"]:
		end = k.get("end", k["back"])

		def height(s):
			if s <= k["full"]:
				return k["height"] * (s - k["front"]) / (k["full"] - k["front"])
			if s > end:
				return k["height"] * (k["back"] - s) / (k["back"] - end)
			return k["height"]
		along = [k["front"] + (k["full"] - k["front"]) * t / 4 for t in range(5)] + stations([[k["full"], 0], [end, 0]], step=1.0)[1:]
		along += [end + (k["back"] - end) * t / 4 for t in range(1, 5)] if end < k["back"] else []
		outer = [(s, top(s) + height(s)) for s in along]
		inner = [(s, top(s) - 0.03) for s, _ in reversed(outer)]
		pieces.append(slab(outer + inner, k["thickness"], roll) + ("fin",))
	straps, latch = spec.get("straps", {"stations": []}), spec.get("latches", {"rolls": []})
	for s in straps["stations"]:
		a, b = s - straps["width"] / 2, s + straps["width"] / 2
		r = max(top(a), top(b))
		if "laser" in LAYOUT:
			pieces.append(belt(s, r, 0.02, straps) + ("strap",))   # over the laser kit's cable cover too
		else:
			pieces.append(revolved([(a, r - 0.02), (a, r + straps["thickness"]), (b, r + straps["thickness"]), (b, r - 0.02), (a, r - 0.02)], front=False, back=False) + ("strap",))
		for roll in latch["rolls"]:
			pieces += clasp(s, r, roll, latch)
	return pieces


def clasp(s, r, roll, latch):
	# A strap's latch at a station and roll, seated r inches off the axis: its
	# block and the bolt through it
	outline = rounded(s - latch["width"] / 2, s + latch["width"] / 2, -latch["length"] / 2, latch["length"] / 2, 0.08, 2)
	return [pad(outline, r, r + latch["height"], roll) + ("strap",),
		peg(point(s, r + latch["height"] / 2, roll) - turning(roll) * (latch["length"] / 2 + 0.3) * INCH, turning(roll), latch["bolt"], latch["length"] + 0.6, 8) + ("metal",)]


def belt(s, r, sink, straps):
	# A steel strap round the bomb at a station, its inside r inches off the
	# axis and sunk `sink` under it, lifted over the laser kit's cable cover
	# where it crosses it along the belly
	cover = LAYOUT["laser"]["cover"]
	w, h = monotone(cover["width"])(s) / 2, monotone(cover["height"])(s)
	rolls = sorted({360 * k / 96 for k in range(96)} | {180 + side * math.degrees(math.asin((w + e) / r)) for side in (-1, 1) for e in (-0.05, 0.25)})

	def over(roll):
		c = abs(r * math.sin(math.radians(roll - 180))) if 90 < roll < 270 else math.inf
		return r + h * min(1.0, max(0.0, 1 - (c - w) / 0.25))
	half, n = straps["width"] / 2, len(rolls)
	loops = [[point(s + dx, over(roll) + dr, roll) for roll in rolls] for dx, dr in ((-half, -sink), (-half, straps["thickness"]), (half, straps["thickness"]), (half, -sink))]
	return [v for loop in loops for v in loop], [(a * n + i, a * n + (i + 1) % n, (a + 1) % 4 * n + (i + 1) % n, (a + 1) % 4 * n + i) for a in range(4) for i in range(n)]


def laser():
	# The laser JDAM's guidance set (layout.laser) in place of the DSU-33: its
	# steel ring ahead of the strake kit; the seeker's black body, a pocket
	# sunk in its rim at each of its rolls and its numbered pins standing on
	# it, tapering to the neck the dome springs from, the window flat across
	# the dome's tip between two screws; the cable's cover along the belly, from under the
	# seeker over the strake kit to the tail kit, where it widens over the
	# kit's edge; and the straps that hold it round the body, over the cover,
	# each with its latch
	spec = LAYOUT["laser"]
	ring, body, dome, window = spec["ring"], spec["body"], spec["dome"], spec["window"]
	pieces = [revolved([(ring["front"], ring["radius"] - ring["chamfer"]), (ring["front"] + ring["chamfer"], ring["radius"]), (ring["back"], ring["radius"])]) + ("ring",)]
	pieces.append(revolved([(body["back"] - 0.1, ring["spigot"]), (ring["front"] + 0.1, ring["spigot"])]) + ("seeker",))   # what shows in the gap between the two
	holes = ring["holes"]
	for k in range(holes["count"]):
		# the ring's spanner holes: a dark face a hundredth proud of its rim
		roll = holes["roll"] + 360 * k / holes["count"]
		pieces.append(peg(point(holes["station"], ring["radius"] - 0.05, roll), outward(roll), holes["radius"], 0.06, 10) + ("window",))
	pocket = body["pockets"]

	def rim(roll):
		# the body's radius round it: its rim, or a pocket's flat floor
		turn = min(abs((roll - k + 180) % 360 - 180) for k in pocket["rolls"])
		half = math.degrees(math.asin(pocket["width"] / 2 / body["radius"]))
		return body["radius"] if turn > half else (body["radius"] * math.cos(math.radians(half)) - pocket["depth"]) / math.cos(math.radians(turn))
	pieces.append(lobed([(body["front"], 0.0), (body["back"], 0.0)], rim, 144) + ("seeker",))
	flat = math.sqrt(1 - (window["radius"] / dome["radius"]) ** 2)
	long = (dome["centre"] - spec["tip"]) / flat   # the dome's half axis: its section is the window's width where the window lies
	a = math.asin(window["radius"] / dome["radius"])
	nose = [(dome["centre"] - long * math.cos(x), dome["radius"] * math.sin(x)) for x in (a + (math.pi / 2 - a) * k / 14 for k in range(15))]
	pieces.append(revolved(nose + [(body["neck"], dome["radius"]), (body["neck"], body["throat"]), (body["taper"], body["throat"]), (body["front"], body["radius"] - 0.1), (body["front"] + 0.05, body["radius"] - 0.1)]) + ("seeker",))
	pieces.append(revolved([(spec["tip"] - 0.012, window["radius"] - 0.06), (spec["tip"] + 0.03, window["radius"] - 0.06)]) + ("window",))
	ahead = (point(-1.0) - point(0.0)).normalized()
	screws = spec["screws"]
	seat = dome["centre"] - long * math.sqrt(1 - (screws["off"] / dome["radius"]) ** 2)
	for roll in screws["rolls"]:
		pieces.append(peg(point(seat + 0.06, screws["off"], roll), ahead, screws["radius"], 0.1, 8) + ("metal",))
	pins = spec["pins"]
	for roll in pins["rolls"]:
		pieces.append(peg(point(pins["station"], body["radius"] - 0.05, roll), outward(roll), pins["radius"], pins["height"] + 0.05, 8) + ("metal",))
	cover = spec["cover"]
	wide, deep = monotone(cover["width"]), monotone(cover["height"])
	kit = monotone(LAYOUT["fin"]["tail"]["profile"])
	saddle = LAYOUT["strakes"]

	def under(s):
		# what the cover lies on: the seeker's rim, the strake kit's saddle
		# and, an inch past its end, the case, then the tail kit's shroud
		if s >= LAYOUT["end"]:
			step = RADIUS_AT(LAYOUT["end"]) - kit(LAYOUT["end"])   # the coating stands proud of the shroud: eased over an inch
			return kit(s) + max(0.0, step) * max(0.0, 1 - (s - LAYOUT["end"]))
		return max(body["radius"], RADIUS_AT(max(s, 0.0)) + (saddle["lift"] + saddle["thickness"]) * min(1.0, max(0.0, saddle["back"] + 1 - s)))
	places = np.linspace(-1, 1, 9)

	def section(s):
		# the cover's section at a station: along the skin under it, then back
		# along its own face, its edges rounded down to it
		w, h, r = wide(s) / 2, deep(s), under(s)
		skin = [(c * w, math.sqrt(r * r - (c * w) ** 2)) for c in places]
		face = [(c * w * 0.97, y + h * (1 - abs(c) ** 6 * 0.75)) for c, (_, y) in zip(places, skin)]
		return [at(s, c, y - 0.08, 180) for c, y in skin] + [at(s, c, y, 180) for c, y in reversed(face)]
	pieces.append(swept([section(s) for s in stations(cover["width"], [k[0] for k in cover["height"]] + [0.0, LAYOUT["end"]] + [cover["foot"]["station"] - 2.4 + 0.2 * k for k in range(9)], 1.0)]) + ("fin",))
	foot = cover["foot"]
	for across in (-foot["across"], foot["across"]):
		seat = math.sqrt(under(foot["station"]) ** 2 - across ** 2) + deep(foot["station"]) - 0.06
		pieces.append(peg(at(foot["station"], across, seat, 180), at(0.0, 0.0, 1.0, 180) - at(0.0, 0.0, 0.0, 180), foot["radius"], 0.12, 10) + ("metal",))
	straps, latch = spec["straps"], spec["latches"]
	for s in straps["stations"]:
		r = RADIUS_AT(s)
		pieces.append(belt(s, r, 0.06, straps) + ("strap",))
		for roll in latch["rolls"]:
			pieces += clasp(s, r + straps["thickness"], roll, latch)
	return pieces


def hung():
	# What stays with the jet: the arming wire, the switch's cable and its
	# lanyard, each a tube along its path
	pieces = []
	for run in LAYOUT["hung"]:
		pieces.append(tube(run["path"], run["diameter"] / 2, run.get("sides", 8)) + (run["finish"],))
	return pieces


RADIUS_AT = None
# The longest piece of a skin one island of the atlas holds, inches
PIECE = 36.0


def skins():
	# The skins laid out unrolled: each node's body of revolution and its
	# profile's radius, a face on it when it faces out from the axis and lies
	# on the profile
	if "tail" in LAYOUT["fin"]:
		return {"body": RADIUS_AT, "fin": monotone(LAYOUT["fin"]["tail"]["profile"])}
	if "arms" in LAYOUT["fin"]:
		return {"body": RADIUS_AT, "fin": monotone(LAYOUT["fin"]["tube"])}
	if "cone" not in LAYOUT["fin"]:
		return {"body": RADIUS_AT}   # the retarding tail is flat plate, projected as it lies
	cone = monotone(LAYOUT["fin"]["cone"])
	return {"body": RADIUS_AT, "fin": cone}


def unwrap(parts):
	# Unique UVs: every part projected flat by its faces' directions, then the
	# case's and the cone's skins laid out again as themselves unrolled, in
	# pieces no longer than PIECE and in quarters between the fins' rolls, so
	# the long body packs as near-square islands at one density with the rest
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	bpy.context.view_layer.objects.active = parts[0]
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.002, scale_to_bounds=False)
	bpy.ops.object.mode_set(mode="OBJECT")
	for name, radius in skins().items():
		o = NODES[name]
		mesh = bmesh.new()
		mesh.from_mesh(o.data)
		uv = mesh.loops.layers.uv.active
		for face in mesh.faces:
			centre = face.calc_center_median()
			radial = Vector((0, centre.y, centre.z))
			stations = [CG - v.co.x / INCH for v in face.verts]
			if radial.length < 1e-6 or face.normal.dot(radial.normalized()) < 0.3 or max(stations) - min(stations) < 1e-4:
				continue
			middle = CG - centre.x / INCH
			if abs(radial.length / INCH - radius(middle)) > 0.05:
				continue   # what stands on the skin keeps its projection
			# the piece its forward edge lies in, so a face across a piece's end stays in one island
			start = math.floor((min(stations) + 1e-6) / PIECE) * PIECE
			turn = math.degrees(math.atan2(-centre.y, centre.z)) % 360
			quarter = (math.floor(turn / 90) * 90 + 45) % 360
			for loop in face.loops:
				p = loop.vert.co
				r = math.hypot(p.y, p.z)
				roll = math.degrees(math.atan2(-p.y, p.z)) % 360 if r > 1e-6 else turn
				loop[uv].uv = ((CG - p.x / INCH - start) * INCH, ((roll - quarter + 45) % 360) / 360 * 2 * math.pi * max(r, 1e-6))
		mesh.to_mesh(o.data)
		mesh.free()
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", margin=0.006)
	bpy.ops.object.mode_set(mode="OBJECT")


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
	bpy.ops.object.bake(type="EMIT" if emit else kind, use_clear=True, margin=8, **options)
	pixels = np.empty(len(image.pixels), np.float32)
	image.pixels.foreach_get(pixels)
	pixels = pixels.reshape(size, size, 4)
	for m in MATERIALS.values():
		nodes = m.node_tree.nodes
		for n in [n for n in nodes if n in temporary or n.name.startswith(("RGB", "Geometry", "Object Info"))]:
			nodes.remove(n)
		m.node_tree.links.new(nodes["Principled BSDF"].outputs["BSDF"], nodes["Material Output"].inputs["Surface"])
	bpy.data.images.remove(image)
	return pixels


def bakes(parts, size):
	# The atlas's UVs (unwrap()) and Cycles' bakes on them, as their pixels
	# (rows from the atlas's bottom): the ambient occlusion, the normals in
	# the bomb's axes, each material's colour, each texel's place and the part
	# it lies on (its pass index)
	unwrap(parts)
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = 32
	scene.world = scene.world or bpy.data.worlds.new("world")
	scene.world.light_settings.distance = 4 * INCH   # occlusion within the lugs' and blades' reach, not the far side of the case
	shade = baked("AO", size)[..., 0]
	normal = baked("NORMAL", size, normal_space="OBJECT")[..., :3]
	scene.cycles.samples = 1

	def colour(m, nodes):
		rgb = nodes.new("ShaderNodeRGB")
		rgb.outputs[0].default_value = COLOURS[m.name]
		return rgb.outputs[0]

	albedo = baked("albedo", size, emit=colour)[..., :3]
	where = baked("where", size, emit=lambda m, nodes: nodes.new("ShaderNodeNewGeometry").outputs["Position"])[..., :3]
	part = baked("part", size, emit=lambda m, nodes: nodes.new("ShaderNodeObjectInfo").outputs["Object Index"])[..., 0]
	return {"shade": shade, "normal": normal, "albedo": albedo, "where": where, "part": part}


def atlas(folder=None, keep=None):
	# The atlas: every part's UVs unique, the bakes (bakes()), then paint.py's
	# colour over them as every material's base colour, and its normal map of
	# the coating's bumps. With a cache folder, the UVs and bakes come from
	# there when a build has seen everything they come from (../cache.py);
	# with `keep`, the bakes are saved there too
	size = LAYOUT["atlas"]
	parts = sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name)
	for o in parts:
		o.pass_index = painting.PARTS[o.name]
	key = cache.Key(BOMB)
	key.meshes(parts)
	key.add([size, PIECE, CG, LAYOUT["profile"], LAYOUT["fin"].get("cone", LAYOUT["fin"])], {name: list(c) for name, c in COLOURS.items()},
		{o.name: o.pass_index for o in parts})
	key.code(bakes, baked, unwrap, skins, monotone)
	def made_open():
		# a tail that opens baked open: what only an open tail shows (a
		# retarding tail's blades' insides, its struts, tube and absorber; a
		# wing group's wings' faces and their empty slots) is lit as seen, and
		# what a shut one shows faces out either way
		restore = posed(1.0)
		try:
			return bakes(parts, size)
		finally:
			restore()
	opening = any(j["drive"] == "open" for j in JOINTS.values())
	made = cache.fetch(folder, BOMB, key, parts, made_open if opening else lambda: bakes(parts, size))
	shade = made["shade"].astype(np.float64)
	normal = made["normal"].astype(np.float64) * 2 - 1
	albedo = made["albedo"].astype(np.float64)
	where = made["where"].astype(np.float64)
	part = np.rint(made["part"]).astype(int)
	covered = part > 0   # texels a face reaches, by the part bake's one sample: the normals' many fall short of unit length across a crease
	steps = []
	for a, b in ((where[:, 1:], where[:, :-1]), (where[1:], where[:-1])):
		d = np.linalg.norm(a - b, axis=-1)
		steps.append(d[(d > 0) & (d < 0.01)])
	texel = float(np.median(np.concatenate(steps))) / INCH   # the atlas's usual texel on the bomb, inches
	if keep:   # the bakes kept for a look at the paint without Blender: --bakes FILE.npz
		np.savez_compressed(keep, albedo=albedo, shade=shade, where=where, normal=normal, part=part, texel=texel, centre=CG)
	radius = np.vectorize(RADIUS_AT)
	out = painting.colour(LAYOUT, CG, albedo, shade, where, normal, part, np.full(shade.shape, texel), radius)
	out[~covered] = np.asarray(COLOURS["paint"][:3])   # texels no part covers: the paint, so smaller mip levels bleed no black into the edges
	coated = covered & (np.abs(albedo - np.asarray(COLOURS["paint"][:3])).max(-1) < 0.02)
	bumps = painting.normals(painting.height(LAYOUT, where, part, coated), where, covered, texel)
	from PIL import Image
	folder = Path(tempfile.mkdtemp())
	# JPEG at quality 90, full colour resolution: the coating's mottle and
	# bumps are what lossless PNG compresses worst
	Image.fromarray((painting.encoded(out[::-1]) * 255 + 0.5).astype(np.uint8)).save(folder / "paint.jpg", "JPEG", quality=90, subsampling=0)
	Image.fromarray((bumps[::-1] * 255 + 0.5).astype(np.uint8)).save(folder / "bumps.jpg", "JPEG", quality=90, subsampling=0)
	colour = bpy.data.images.load(str(folder / "paint.jpg"))
	colour.pack()
	colour.name = "paint"
	relief = bpy.data.images.load(str(folder / "bumps.jpg"))
	relief.pack()
	relief.name = "bumps"
	relief.colorspace_settings.name = "Non-Color"
	for m in MATERIALS.values():
		nodes, links = m.node_tree.nodes, m.node_tree.links
		texture = nodes.new("ShaderNodeTexImage")
		texture.image = colour
		links.new(texture.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
		# the normal map, read in the faces' tangent space (the export writes
		# the mesh's tangents, so the engine reads it as made)
		bumpy = nodes.new("ShaderNodeTexImage")
		bumpy.image = relief
		mapped = nodes.new("ShaderNodeNormalMap")
		mapped.space = "TANGENT"
		mapped.uv_map = "UVMap"
		links.new(bumpy.outputs["Color"], mapped.inputs["Color"])
		links.new(mapped.outputs["Normal"], nodes["Principled BSDF"].inputs["Normal"])


def posed(k):
	# Sets every "open" joint at drive input k, as the engine does; returns
	# a function putting them back at rest
	kept = {}
	for name, joint in JOINTS.items():
		if joint["drive"] != "open":
			continue
		o = NODES[name]
		kept[name] = (o.location.copy(), o.rotation_euler.copy(), o.rotation_mode)
		amount = float(np.interp(k, [q[0] for q in joint["keys"]], [q[1] for q in joint["keys"]]))
		a = joint["axis"]
		axis = Vector((a[0], -a[2], a[1]))
		if joint["motion"] == "rotate":
			o.rotation_mode = "QUATERNION"
			o.rotation_quaternion = mathutils.Quaternion(axis, amount)
		elif joint["motion"] == "slide":
			o.location = o.location + axis * amount
	bpy.context.view_layer.update()

	def restore():
		for name, (location, rotation, mode) in kept.items():
			o = NODES[name]
			o.rotation_mode = mode
			o.rotation_euler = rotation
			o.location = location
		bpy.context.view_layer.update()
	return restore


def main():
	global RADIUS_AT
	folder, keep = option("--cache"), option("--bakes")
	out = [a for a in ARGS[1:] if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	RADIUS_AT = monotone(LAYOUT["profile"])
	pieces = [case() + ("paint",)] + (seeker() if "seeker" in LAYOUT else laser() if "laser" in LAYOUT else sensor())
	for station in LUGS:
		pieces += [p + ("metal",) for p in lug(station)]
	pieces += switch()
	if "strakes" in LAYOUT:
		pieces += strakes()
	node("body", pieces, crease=25)   # the lugs' 27 deg edge where the flare meets the bail stays an edge
	if "cone" in LAYOUT["fin"]:
		node("fin", fin())
	elif "tail" in LAYOUT["fin"]:
		node("fin", guided())
	elif "arms" in LAYOUT["fin"]:
		wings()
	else:
		retarding()
	node("hung", hung())
	JOINTS["hung"] = {"motion": "show", "drive": "hung", "keys": [[0, 0], [1, 1]]}
	if "--whole" not in sys.argv:   # --whole keeps them: every part a closed solid, for the tests' probes
		hidden.remove([o for o in bpy.data.objects if o.type == "MESH"], lambda o: o.name if o.name in JOINTS else None)
	painted = "--draft" not in sys.argv
	if painted:
		atlas(folder, keep)
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False, export_tangents=painted)
	if "cone" in LAYOUT["fin"]:
		tail = LAYOUT["fin"]["cone"][-1][0]
	elif "tail" in LAYOUT["fin"]:
		tail = LAYOUT["fin"]["tail"]["cap"]["back"]
	elif "arms" in LAYOUT["fin"]:
		tail = LAYOUT["fin"]["wing"]["back"]
	else:
		tail = LAYOUT["fin"]["hub"]["nipple"]["back"]
	nose = LAYOUT.get("seeker") or LAYOUT.get("laser")
	ends = [nose["tip"] if nose else -LAYOUT["sensor"]["dome"][1], tail]
	middle = (LUGS[0] + LUGS[1]) / 2
	points = {
		"length": round((ends[1] - ends[0]) * INCH, 5),
		"diameter": round(2 * max(r for _, r in LAYOUT["profile"]) * INCH, 5),
		"nose": exported(point(ends[0])), "tail": exported(point(ends[1])), "gravity": exported(point(CG)),
		"mount": exported(point(middle, RADIUS_AT(middle))),
		"lugs": [exported(point(s, RADIUS_AT(s))) for s in LUGS],
	}
	if "collar" in JOINTS:
		# the open tail: its blades' and struts' frontal area outside the
		# case (m²), which its drag is reckoned from (world battle bomb.go)
		bpy.context.view_layer.update()
		points["open"] = {"area": round(frontal(value(SPEC["open"])), 5)}
	document = {"frame": {"origin": {"station": CG, "about": "on the axis at the centre of gravity; stations are inches aft of the case's nose face"}},
		"joints": dict(sorted(JOINTS.items())), "points": points}
	Path(out[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
