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
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- BOMB OUT.glb OUT.json [--draft] [--cache DIR] [--facts FILE] [--whole] [--bakes FILE]   (BOMB: blu111, blu110 or blu117)
import json, math, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np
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


def linear(srgb):
	return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in srgb)) + (1,)


BOMB = ARGS[0]
SPEC = FACTS[BOMB]
LAYOUT = plain(FACTS["layout"][BOMB])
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


def node(name, pieces, parent=None, crease=35):
	# An object of closed pieces, each (vertices, faces, finish), its origin
	# on the bomb's (every node rests unrotated at the origin: nothing turns),
	# shaded smooth but across edges whose faces turn `crease` degrees or more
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
	if parent:
		obj.parent = NODES[parent]
	NODES[name], HINGES[name] = obj, Vector()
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
	# into the nose well, closed under the sensor's collar
	profile = LAYOUT["profile"]
	radius = monotone(profile)
	cuts = [s for band in LAYOUT.get("bands", []) for s in band["station"]] + LUGS + [CHARGING]
	rings = [(s, radius(s)) for s in stations(profile, cuts)]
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
	key.add([size, PIECE, CG, LAYOUT["profile"], LAYOUT["fin"]["cone"]], {name: list(c) for name, c in COLOURS.items()},
		{o.name: o.pass_index for o in parts})
	key.code(bakes, baked, unwrap, skins, monotone)
	made = cache.fetch(folder, BOMB, key, parts, lambda: bakes(parts, size))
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


def main():
	global RADIUS_AT
	folder, keep = option("--cache"), option("--bakes")
	out = [a for a in ARGS[1:] if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	RADIUS_AT = monotone(LAYOUT["profile"])
	pieces = [case() + ("paint",)] + sensor()
	for station in LUGS:
		pieces += [p + ("metal",) for p in lug(station)]
	pieces += switch()
	node("body", pieces, crease=25)   # the lugs' 27 deg edge where the flare meets the bail stays an edge
	node("fin", fin())
	node("hung", hung())
	JOINTS["hung"] = {"motion": "show", "drive": "hung", "keys": [[0, 0], [1, 1]]}
	if "--whole" not in sys.argv:   # --whole keeps them: every part a closed solid, for the tests' probes
		hidden.remove([o for o in bpy.data.objects if o.type == "MESH"], lambda o: o.name if o.name in JOINTS else None)
	painted = "--draft" not in sys.argv
	if painted:
		atlas(folder, keep)
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False, export_tangents=painted)
	ends = [-LAYOUT["sensor"]["dome"][1], LAYOUT["fin"]["cone"][-1][0]]
	middle = (LUGS[0] + LUGS[1]) / 2
	points = {
		"length": round((ends[1] - ends[0]) * INCH, 5),
		"diameter": round(2 * max(r for _, r in LAYOUT["profile"]) * INCH, 5),
		"nose": exported(point(ends[0])), "tail": exported(point(ends[1])), "gravity": exported(point(CG)),
		"mount": exported(point(middle, RADIUS_AT(middle))),
		"lugs": [exported(point(s, RADIUS_AT(s))) for s in LUGS],
	}
	document = {"frame": {"origin": {"station": CG, "about": "on the axis at the centre of gravity; stations are inches aft of the case's nose face"}},
		"joints": dict(sorted(JOINTS.items())), "points": points}
	Path(out[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
