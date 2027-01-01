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
# Its paint is an atlas (layout.atlas texels a side) baked over every part: the
# materials' colours and what paint.py lays over them, a surface map of its
# ambient occlusion, roughness and metalness as glTF packs them, and a normal
# map of the coating's bumps; --draft leaves all three out. --cache
# DIR keeps the atlas's UVs and bakes there between builds, under a key of
# everything they come from (../cache.py). --facts FILE builds from another
# facts file; --whole keeps the hidden faces, every part a closed solid, for
# the tests' probes; --bakes FILE keeps the bakes for a look at the paint
# without Blender.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- BOMB OUT.glb OUT.json [--draft] [--cache DIR] [--facts FILE] [--whole] [--bakes FILE]   (BOMB: blu111, bsu86, gbu38, blu110, gbu32, blu117, gbu31 or another kind in facts.json)
import json, math, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np
import mathutils
import mathutils.geometry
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


def kind(table, name, bodies=None):
	# A kind's entry: its own keys over its base's, each replacing the base's
	# whole (a store built on another's case: the BLU-111 on its retarding
	# tail), and a key it sets to null leaving the base's out (a laser kit's
	# seeker in place of the DSU-33). Its "body" puts the kit it takes from its
	# base on another case: the Air Force's plain Mk 82 for the Navy's coated
	# BLU-111
	entry = table[name]
	if "base" not in entry:
		return entry
	bodies = {**entry.get("body", {}), **(bodies or {})}
	under = kind(table, bodies[entry["base"]]) if entry["base"] in bodies else kind(table, entry["base"], bodies)
	return {k: v for k, v in {**under, **entry}.items() if k not in ("base", "body") and v is not None}


def linear(srgb):
	return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in srgb)) + (1,)


BOMB = ARGS[0]
SPEC = kind(FACTS, BOMB)
LAYOUT = plain(kind(FACTS["layout"], BOMB))
NODES, HINGES, JOINTS, MATERIALS = {}, {}, {}, {}
COLOURS = {name: linear(colour) for name, colour in LAYOUT["finishes"].items()}
# How each finish shines, (roughness, metalness): every kind's, its own over them
LAYOUT["surfaces"] = {**value(FACTS["surfaces"]), **LAYOUT.get("surfaces", {})}
# The lugs' stations, forward first: the forward lug's, measured, and the
# spacing the rack's hooks set (MIL-STD-8591 fig 5)
LUGS = [LAYOUT["lug"], LAYOUT["lug"] + value(SPEC["lugs"]["spacing"])]
# The centre of gravity: midway between the lugs, as the rack's standard asks
# of every 14 in store (MIL-STD-8591 fig 5 and 5.7.1.2)
CG = LUGS[0] + value(SPEC["gravity"])
# The charging receptacle's station, the cited distance aft of the forward lug
# (MIL-STD-8591 fig 5)
CHARGING = LUGS[0] + value(SPEC["charging"]) if "charging" in SPEC else None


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
		principled.inputs["Roughness"].default_value, principled.inputs["Metallic"].default_value = LAYOUT["surfaces"][name]
		MATERIALS[name] = m
	return MATERIALS[name]


class Ground(list):
	# The faces of a plate ground flat: every edge between two of them shows,
	# however little it turns
	pass


def node(name, pieces, parent=None, crease=35, origin=None):
	# An object of closed pieces, each (vertices, faces, finish), shaded smooth
	# but across edges whose faces turn `crease` degrees or more, and a ground
	# plate's (Ground). Its origin is
	# on the bomb's, or for a part that turns or slides, `origin` (Blender's
	# axes, metres): its hinge, where its joint turns it. Every node rests
	# unrotated
	origin = origin or Vector()
	vertices, faces, finishes, crisp = [], [], [], set()
	for v, f, finish in pieces:
		if isinstance(f, Ground):
			crisp |= {frozenset((len(vertices) + a, len(vertices) + b)) for face in f for a, b in zip(face, face[1:] + face[:1])}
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
	data.attributes.new("crisp", "BOOLEAN", "EDGE").data.foreach_set("value", [frozenset(e.vertices) in crisp for e in data.edges])
	data.validate()
	bm = bmesh.new()
	bm.from_mesh(data)
	bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
	bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
	bm.to_mesh(data)
	bm.free()
	data.shade_smooth()
	data.set_sharp_from_angle(angle=math.radians(crease))
	for edge, kept in zip(data.edges, [value.value for value in data.attributes["crisp"].data], strict=True):
		edge.use_edge_sharp = edge.use_edge_sharp or kept
	data.attributes.remove(data.attributes["crisp"])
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
	cuts = [s for band in LAYOUT.get("bands", []) for s in band["station"]] + LUGS + ([CHARGING] if CHARGING else [])
	rings = [(s, radius(s)) for s in stations(profile, cuts)]
	end = LAYOUT.get("end")
	if end is not None:
		rings = [(s, r) for s, r in rings if s < end - 1e-6] + [(end, radius(end))]
	if "arms" in LAYOUT["fin"]:   # a wing group's collar clamps over the case's own end, run on under it
		(s0, r0), (s1, r1) = rings[-2:]
		under = LAYOUT["fin"]["tube"][0][0] + 0.4
		rings.append((under, r1 + (r1 - r0) / (s1 - s0) * (under - s1)))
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
	bevel = 0.06
	seat = bevel - thick   # what stands on the collar's front runs in past its bevel: ending on the front, it would leave a slit there
	steps = 24
	rings = [(-tip, 0.0)] + [(-spring - (tip - spring) * math.cos(math.pi / 2 * i / steps), skirt * math.sin(math.pi / 2 * i / steps)) for i in range(1, steps + 1)]
	pieces = [revolved(rings + [(seat, skirt)]) + ("sensor",)]
	lobes = spec["lobes"]

	def rim(roll):
		# the collar's rim: full over each tab, stepped in round each boss
		pitch = 360 / lobes["count"]
		away = abs((roll + pitch / 2) % pitch - pitch / 2)
		return wide - lobes["step"] * min(1.0, max(0.0, (away - (lobes["span"] - lobes["ramp"]) / 2) / lobes["ramp"]))

	pieces.append(lobed([(-thick, bevel), (-thick + bevel, 0.0), (-bevel, 0.0), (0.01, bevel)], rim) + ("collar",))
	(depth, neck), body = spec["neck"], spec["body"]
	end = value(SPEC["sensor"]["length"]) - tip
	pieces.append(revolved([(0.0, neck), (depth, neck)]) + ("collar",))
	pieces.append(revolved([(depth, body), (end, body)]) + ("sensor",))
	tabs, bosses = spec["tabs"], spec["bosses"]
	foot, top = skirt - 0.1, wide - bevel   # sunk into the skirt; level with the collar's rim
	for k in range(tabs["count"]):
		outline = [(seat, foot), (seat, top), (-thick - tabs["length"], top), (-thick - tabs["length"] - tabs["ramp"], skirt), (-thick - tabs["length"] - tabs["ramp"], foot)]
		pieces.append(slab(outline, tabs["width"], 360 * k / tabs["count"]) + ("sensor",))
	for k in range(bosses["count"]):
		roll = 360 * (k + 0.5) / bosses["count"]
		front, crown = -thick - bosses["length"], skirt + bosses["height"]
		half, (gap, deep) = bosses["width"] / 2, bosses["pocket"]
		outline = [(seat, -half), (front, -half), (front, -gap / 2), (front + deep, -gap / 2), (front + deep, gap / 2), (front, gap / 2), (front, half), (seat, half)]
		pieces.append(pad(outline, foot, crown, roll) + ("sensor",))
	ribs = spec["ribs"]
	crest, under = skirt + ribs["depth"], skirt - 0.01   # each rib's foot just under the skirt's facets, which sag 0.005 in
	start, end = ribs["span"]
	sunk = skirt * math.sqrt(1 - ((end - spring) / (tip - spring)) ** 2) - 0.01 if end > spring else under   # just under the dome where the rib ends
	for k in range(ribs["count"]):
		outline = [(-start, under), (-start, crest), (-end + ribs["taper"], crest), (-end, sunk)]
		pieces.append(slab(outline, ribs["width"], 360 * k / ribs["count"]) + ("sensor",))
	return pieces


def plug():
	# The solid nose plug an Air Force bomb wears in place of the sensor
	# (layout.plug): its collar over the case's nose, holes round it, and the
	# plug's blunt cone, a flat for the wrench milled into either side of it:
	# a wall along the axis, standing on a floor square to it
	spec = LAYOUT["plug"]
	collar, flats = spec["ring"], spec["flats"]
	pieces = [revolved([tuple(p) for p in collar["profile"]]) + (collar["finish"],)]
	holes = collar.get("holes", {"count": 0})
	for k in range(holes["count"]):
		# each a dark face a hundredth proud of the collar
		roll, off = holes["roll"] + 360 * k / holes["count"], float(np.interp(holes["station"], *zip(*collar["profile"])))
		pieces.append(peg(point(holes["station"], off - 0.06, roll), outward(roll), holes["radius"], 0.08, 12) + ("collar",))
	stations, radii = zip(*spec["profile"])   # from its base to its tip
	radius = lambda s: float(np.interp(-s, [-x for x in stations], radii))
	station = lambda r: -float(np.interp(-r, [-x for x in radii], [-x for x in stations]))
	wall, floor = flats["off"], station(flats["floor"])
	half = lambda r: math.degrees(math.acos(min(1.0, wall / r)))   # how far round from a flat's middle its wall runs
	arc, chord = 24, 8

	def row(s, milled):
		# the cone's section at a station: an arc between the flats on each
		# side, then across the flat, straight where it is milled
		r = radius(s)
		h, out = half(r if milled else flats["floor"]), []
		for side in (flats["roll"], flats["roll"] + 180):
			out += [point(s, r, side + h + (180 - 2 * h) * i / arc) for i in range(arc + 1)]
			a, b = point(s, r, side + 180 - h), point(s, r, side + 180 + h)
			out += [a.lerp(b, i / chord) if milled else point(s, r, side + 180 - h + 2 * h * i / chord) for i in range(1, chord)]
		return out
	ahead = {s for s in stations[:-1] if s < floor} | {floor + (station(wall) - floor) * i / 6 for i in range(1, 7)}
	rows = [row(s, False) for s in (*(s for s in stations if s > floor), floor)] + [row(s, True) for s in (floor, *sorted(ahead, reverse=True))]
	n, last = len(rows[0]), (len(rows) - 1) * len(rows[0])
	vertices = [v for made in rows for v in made] + [point(stations[-1])]
	faces = [tuple(range(n))] + [(k + i, k + (i + 1) % n, k + n + (i + 1) % n, k + n + i) for k in range(0, last, n) for i in range(n)]
	faces += [(last + i, last + (i + 1) % n, last + n) for i in range(n)]
	return pieces + [(vertices, faces, "plug")]


def bearing(station):
	# What the lugs stand on at a station, inches off the axis: the case, or
	# the hardback over it
	return monotone(LAYOUT["hardback"]["crown"])(station) if "hardback" in LAYOUT else RADIUS_AT(station)


def lug(station):
	# An MS3314 suspension lug (MS3314B fig 1; MIL-STD-8591 fig 3) on the case's
	# top at `station`, its eye's bottom level with the case (NAVEDTRA 14313 ch
	# 13 fig 13-2): what three outlines leave of a solid, as the drawing gives
	# it, cut exactly so each edge lies where two outlines cross. Seen along
	# the bomb, an arch: the head (`width` across, its top corners `corner`
	# round) over the eye (`eye` wide, `crossbar` up), open to the case. Seen
	# from the side, the bail `blade` wide, its crown a full round (R.203's
	# tolerance reaches the bail's half width), drafted `draft` degrees each
	# side below it and flaring at `flare` degrees from level out to the base,
	# from the base's circle up or, where given, from `shoulder` under the top.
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
	top = bearing(station)
	sink = LAYOUT["lugsink"]
	below = -sink - 0.1   # the arch's and the bail's feet, under the circle's, which ends the lug
	crown = height - 0.005 - bail   # the crown's centre
	if "shoulder" in spec:   # where the drafted bail turns out to the flare, given, and so how wide the flare is level with the case
		kink = height - value(spec["shoulder"])
		foot = bail + draft * (crown - kink) + flare * kink
	else:   # the flare runs out to the base's circle, level with the case
		foot = base
		kink = (foot - bail - draft * crown) / (flare - draft)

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
	side = [(foot - flare * z if z < kink else bail + draft * (crown - z), z) for z in rise] + arc(0.0, crown, bail, 0, 180, 24)[1:-1]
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
	# ch 1 fig 1-10, ch 13 p13-6), or the closure an Air Force bomb wears in
	# the well instead: each an upright cylinder its layout sizes
	out = []
	for part in LAYOUT["charging"]["parts"]:
		out.append(cylinder(CHARGING, part["radius"], part["bottom"], part["top"], part.get("sides", 24)) + (part.get("finish", "metal"),))
	return out


def blades():
	# The fin's four blades in an X to the lugs (NAVEDTRA 14313 ch 13 p13-7),
	# each its planform (station, inches off the axis) as a slab in the plane
	# through the axis at its roll, its root sunk into the cone. What a layout
	# gives it besides: a `plate` riveted flat on its side of the lesser roll,
	# which spins the bomb, the rivets' broad heads on that plate and their
	# ends on the blade's other side; `welds`, low spots on both sides; and
	# `holes`, black discs on both or on the side opposite the plate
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
		spin = spec.get("plate")
		if spin:
			out.append(leaf(spin["outline"], 0.02 - t, -t - spin["thickness"], roll) + ("fin",))
		faced = lambda s, r, side: (point(s, r, roll) + turning(roll) * side * (t + (spin["thickness"] if spin and side < 0 else 0)) * INCH, turning(roll) * side)
		rivets = spec.get("rivets")
		if rivets:
			for s, r in rivets["places"]:
				for side in (-1, 1):
					out.append(stud(*faced(s, r, side), *rivets["head" if side < 0 else "end"], 12) + ("fin",))
		welds = spec.get("welds", {"places": []})
		for s, r in welds["places"]:
			for side in (-1, 1):
				out.append(stud(*faced(s, r, side), welds["radius"], welds["height"], 8) + ("fin",))
		for s, r, radius in spec.get("holes", []):
			for side in (1,) if spin else (-1, 1):
				out.append(stud(*faced(s, r, side), radius, 0.012, 12) + ("collar",))
	return out


def fin():
	# The conical fin: the cone on its measured profile, from its skirt's edge
	# over the case's end (the case's visible end, a step of the coating's
	# thickness) to its aft end, and its blades. With a bore (the Mk 84's fin)
	# the aft end is open: the profile turns in across the end to the bore's
	# wall, runs forward along it `depth` inches and closes on its floor, a
	# black disc over it, since the real tube runs on into the dark
	spec = LAYOUT["fin"]
	radius = monotone(spec["cone"])
	rings = [(s, radius(s)) for s in stations(spec["cone"], step=0.5)]
	bore = spec.get("bore")
	if bore:
		end = rings[-1][0]
		rings += [(end, bore["radius"]), (end - bore["depth"], bore["radius"]), (end - bore["depth"], 0.0)]
	pieces = [revolved(rings) + ("fin",)]
	if bore:
		floor = rings[-1][0]
		pieces.append(revolved([(floor - 0.05, bore["radius"] * 0.99), (floor + 0.05, bore["radius"] * 0.99)]) + ("collar",))
	if "flare" in spec:
		pieces += flares(spec["flare"], radius, spec["blades"]["thickness"] / 2, bore["radius"] + 0.03 if bore else 0.0)
	if "clips" in spec:   # small wire clips along its top
		clips = spec["clips"]
		for s in clips["stations"]:
			long, wide = clips["length"] / 2, clips["width"] / 2
			pieces.append(pad([(s - long, -wide), (s + long, -wide), (s + long, wide), (s - long, wide)], radius(s + long) - 0.1, radius(s) + clips["height"], clips["roll"]) + ("fin",))
	return pieces + (drum() if "drum" in spec else []) + blades()


def drum():
	# What stands on the inflatable retarder's drum (the BSU-49/B): the screws
	# that hold it to the case, one each side of each blade, in their bosses;
	# the hole with its raised rim and the flush hatch, ahead of its weld; the
	# two straps hooked over its lid's rim, their rivets, and the open pipe
	# between them the arming wire runs into; and the pad on one blade's corner
	spec = LAYOUT["fin"]["drum"]
	radius = monotone(LAYOUT["fin"]["cone"])
	out = []
	def raised(station, roll, *layers):   # round layers one on another: (radius, top off the skin, finish)
		low = -0.06
		for wide, top, finish in layers:
			out.append(peg(point(station, radius(station) + low, roll), outward(roll), wide, top - low, 16) + (finish,))
			low = top - 0.02
	screws = spec["screws"]
	for roll in (45, 135, 225, 315):
		for aside in (-screws["aside"], screws["aside"]):
			boss, head = screws["boss"], screws["head"]
			raised(screws["station"], roll + aside, (boss[0], boss[1], "fin"), (head[0], head[1], "brass"), (screws["socket"], head[1] + 0.01, "collar"))
	hole, hatch = spec["hole"], spec["hatch"]
	raised(hole["station"], hole["roll"], (*hole["rim"], "fin"), (hole["bore"], hole["rim"][1] + 0.01, "collar"))
	out.append(patch(*hatch["station"], -0.03, hatch["thickness"] + 0.03, hatch["rolls"], radius) + ("fin",))
	for strap in spec["straps"]:
		out.append(swept([[point(s, r, roll) for s, r in spec["strap"]["profile"]] for roll in np.linspace(*strap["rolls"], 5)]) + ("fin",))
		for s, roll in strap["rivets"]:
			out.append(stud(point(s, spec["strap"]["profile"][1][1], roll), outward(roll), *spec["strap"]["rivet"], 12) + ("fin",))
	pipe = spec["pipe"]
	(front, back), off = pipe["station"], radius(pipe["station"][0]) + pipe["radius"] - 0.02
	aft = Vector((-1, 0, 0))
	out.append(peg(point(front, off, pipe["roll"]), aft, pipe["radius"], back - front, 16) + ("fin",))
	out.append(peg(point(front - 0.01, off, pipe["roll"]), aft, pipe["radius"] * 0.8, back - front + 0.02, 16) + ("collar",))   # its bore, dark at both ends
	clip = pipe["clip"]
	out.append(tube([(clip, *rotated(c, off + h, pipe["roll"])) for c, h in ((-0.5, -0.28), (-0.36, 0.1), (-0.2, 0.3), (0.0, 0.36), (0.2, 0.3), (0.36, 0.1), (0.5, -0.28))], 0.035, 6) + ("metal",))
	pad_, half = spec["pad"], LAYOUT["fin"]["blades"]["thickness"] / 2
	(front, back), (low, high) = pad_["station"], pad_["reach"]
	out.append(leaf([(front, low), (back, low), (back, high), (front, high)], *sorted((pad_["side"] * (half - 0.02), pad_["side"] * (half + pad_["thickness"]))), pad_["roll"]) + ("pad",))
	for s, r in pad_["screws"]:
		away = turning(pad_["roll"]) * pad_["side"]
		out.append(stud(point(s, r, pad_["roll"]) + away * (half + pad_["thickness"]) * INCH, away, 0.14, 0.05, 12) + ("metal",))
	return out


def ballute():
	# The drum's lid, and the nylon ballute packed under it, on nodes of their
	# own. The ballute is lofted full from the drum's mouth: rings square with
	# round corners, drawn in down eight seams, a scoop bulging at each corner
	# ahead of its wide band, a tube round its back, and inside that four
	# pillows round the lid. Their joints run on the "open" drive, 0 packed to
	# 1 full: the ballute grows from the mouth, and the lid rides its back
	spec, lid = LAYOUT["fin"]["ballute"], LAYOUT["fin"]["drum"]["lid"]
	mouth, count = spec["mouth"], spec["columns"]
	turns = np.arange(count) * 2 * np.pi / count
	turns = turns + spec["gather"] * np.sin(4 * turns) / 4   # closer together round the corners than along the sides
	degrees = np.degrees(turns)
	side, square = monotone(spec["side"]), monotone(spec["square"])
	def rim(power):
		return (np.abs(np.cos(turns)) ** power + np.abs(np.sin(turns)) ** power) ** (-1 / power)
	drawn = spec["dip"] * np.exp(-(((degrees + 22.5) % 45 - 22.5) / 3) ** 2)
	scoop = spec["scoop"]
	first, last = scoop["station"]
	bulge = scoop["rise"] * np.exp(-(np.abs(degrees % 90 - 45) / scoop["wide"]) ** 4)
	end = spec["side"][-1][0]
	along = sorted({float(round(s, 4)) for s in [k[0] for k in spec["side"]] + np.linspace(0, first, 5).tolist() + np.linspace(first, last, 12).tolist() + np.linspace(last, end, 16).tolist()})
	rings = []
	for s in along:
		reach = side(s) * rim(square(s)) - drawn * min(s / 8, 1)
		share = (s - first) / (last - first)
		if 0 < share < 1:
			reach = reach + bulge * (1 - (2 * share - 1) ** 2) ** 0.375
		rings.append((np.full(count, s), reach))
	# round the tube at its back, through the places measured on it
	knots = np.array([spec["side"][-2], spec["side"][-1]] + spec["back"], float)
	path = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(knots, axis=0), axis=1))])
	slopes = np.gradient(knots, path, axis=0)
	for i in range(1, len(knots) - 1):
		h = path[i + 1] - path[i]
		for t in np.linspace(0, 1, 5)[1:]:
			s, wide = (1 + 2 * t) * (1 - t) ** 2 * knots[i] + t * (1 - t) ** 2 * h * slopes[i] + t * t * (3 - 2 * t) * knots[i + 1] + t * t * (t - 1) * h * slopes[i + 1]
			rings.append((np.full(count, s), wide * rim(square(end)) - drawn))
	pillow, inner = spec["pillow"], rings[-1][1]
	for q in np.linspace(0, 1, 15)[:-1][::-1]:
		depth = pillow["floor"] + (pillow["seat"] - pillow["floor"]) * (1 - q) + pillow["rise"] * math.sin(math.pi * min(q * 1.05, 1)) * np.abs(np.sin(2 * turns)) ** 0.6
		rings.append((depth, pillow["lid"] + (inner - pillow["lid"]) * q))
	node("ballute", [swept([[point(mouth + s, r, roll) for s, r, roll in zip(*ring, degrees)] for ring in rings]) + ("cloth",)], origin=point(mouth))
	JOINTS["ballute"] = {"motion": "scale", "axis": [1, 1, 1], "drive": "open", "keys": [[0, 1], [1, round(1 / spec["rest"], 3)]]}
	(front, back, seal), rim_ = lid["seal"], lid["rim"]
	node("lid", [revolved([(front, seal), (back + 0.02, seal)]) + ("collar",), revolved([(rim_[0], rim_[2]), (rim_[1], rim_[2])] + [tuple(k) for k in lid["dome"]]) + ("fin",)], origin=point(front))
	JOINTS["lid"] = {"motion": "slide", "axis": [1, 0, 0], "drive": "open", "keys": [[0, 0], [1, round((front - mouth - pillow["seat"] + 0.05) * INCH, 5)]]}


def flares(keys, radius, half, wall=0.0, steps=5):
	# The conical fin's skin where it turns out into the blades, whose sheets
	# it is: down each blade's root, on both its sides, an arc touching the
	# blade's face and the cone, on a radius read along `keys` ([station,
	# inches]); its back is inside the two, and clear of an open tube's inside
	# (`wall` off the axis at the least)
	along = sorted({s for s, _ in keys} | set(np.arange(math.ceil(keys[0][0]), keys[-1][0], 0.75).tolist()))
	out = []
	for roll in (45, 135, 225, 315):
		for side in (1, -1):
			sections = []
			for s in along:
				turn, r = float(np.interp(s, *zip(*keys))), radius(s)
				across = turn + half
				up = math.sqrt((r + turn) ** 2 - across ** 2)
				first, last = math.pi, math.pi + math.atan2(up, across)   # from the centre: square to the blade, and toward the axis
				ring = [(across + turn * math.cos(a), up + turn * math.sin(a)) for a in np.linspace(first, last, steps + 1)]
				ring[0] = (half - 0.01, up)   # sunk a hair, to meet the blade's face on a line
				back = [max(share, wall / r) for share in (0.94, 0.88)]
				ring += [(ring[-1][0] * back[0], ring[-1][1] * back[0]), (0.0, r * back[1]), (0.0, up)]
				sections.append([at(s, side * x, y, roll) for x, y in (ring if side > 0 else reversed(ring))])
			out.append(swept(sections) + ("fin",))
	return out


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
# and left (the wing pairs in an X between them, the hollow walls in a +)
BLADES = (0, 90, 180, 270)


def softened(corners, radii, steps=4):
	# An outline's corners (pairs in order round it) each turned on an arc of
	# its radius, as far as half its shorter side allows; none leaves it sharp
	out = []
	for i, (corner, radius) in enumerate(zip(corners, radii, strict=True)):
		corner = Vector(corner)
		one, two = Vector(corners[i - 1]) - corner, Vector(corners[(i + 1) % len(corners)]) - corner
		if not radius:
			out.append(tuple(corner))
			continue
		half = one.angle(two) / 2
		leg = min(radius / math.tan(half), 0.49 * one.length, 0.49 * two.length)
		one, two = one.normalized(), two.normalized()
		centre = corner + (one + two).normalized() * (leg / math.cos(half))
		start, end = corner + one * leg - centre, corner + two * leg - centre
		for k in range(steps + 1):
			t = k / steps
			spoke = (start * math.sin((1 - t) * (math.pi / 2 - half) * 2) + end * math.sin(t * (math.pi / 2 - half) * 2)) / math.sin(math.pi - 2 * half)
			out.append(tuple(centre + spoke))
	return out


def thickened(points, normals, faces, thickness):
	# A closed sheet: a skin (inches as at() takes them: station, across, out)
	# and its back `thickness` behind it along each point's normal (across,
	# out), joined round every free edge
	n = len(points)
	places = points + [(s, c - a * thickness, r - b * thickness) for (s, c, r), (a, b) in zip(points, normals, strict=True)]
	edges = {}
	for face in faces:
		for i, a in enumerate(face):
			edges[(a, face[(i + 1) % len(face)])] = True
	rim = [(b, a, n + a, n + b) for a, b in edges if (b, a) not in edges]
	return places, [tuple(f) for f in faces] + [tuple(n + i for i in reversed(f)) for f in faces] + rim


def pressed(spec):
	# A blade's sheet, before its roll: the skin's points (station, across,
	# out), their normals (across, out) and its faces. Across its middle it is
	# a section of five straight runs turned into one another on the bends:
	# the floor, up a wall's inner side, over its top, down its outer side and
	# out along the wing; forward, where the walls die away, the same runs lie
	# on the band's round. The floor stops short of the walls, whose ends
	# are raked; the wings carry on flat to their outline, with their window
	# and, on the side toward increasing roll, the hole by the wedge
	blade, wings = spec["blade"], spec["wings"]
	lines = [[monotone([[k[0], k[i]] for k in blade[name]]) for i in (1, 2)] for name in ("foot", "inner", "outer")]
	root = monotone(blade["root"])
	offset, ends, rows = blade["offset"] * math.sqrt(2), blade["ends"], blade["rows"]
	steps = (3, 4, 4, 5)

	def section(s):
		corners = [Vector((across(s), out(s))) for across, out in lines] + [Vector((root(s), root(s) + offset))]
		path = [Vector((0.0, corners[0].y))] + corners + [corners[-1] + Vector((2.0, 2.0))]
		found = [(0.0, path[0].y, 0.0, 1.0)]
		for i, (radius, count) in enumerate(zip(blade["bend"], steps, strict=True), 1):
			one, two = path[i] - path[i - 1], path[i + 1] - path[i]
			turn = math.atan2(one.x * two.y - one.y * two.x, one.dot(two))
			reach = 0.49 * min(one.length, two.length)
			leg = min(radius * math.tan(abs(turn) / 2), reach)
			bend = leg / max(math.tan(abs(turn) / 2), 1e-6)
			side = 1 if turn > 0 else -1
			one = one.normalized()
			normal = Vector((-one.y, one.x))
			centre = path[i] - one * leg + normal * (side * bend)
			for k in range(count + 1):
				a = turn * k / count
				u = Vector((normal.x * math.cos(a) - normal.y * math.sin(a), normal.x * math.sin(a) + normal.y * math.cos(a)))
				found.append((*(centre - u * (side * bend)), *u))
		return found
	# where each column of the section starts and ends: the front edge drawn
	# back at the wing's root, the walls' ends raked and their corners cut
	count = len(section(rows[0]))
	first = 1 + sum(k + 1 for k in steps[:3])   # the wing's bend
	floor = 2                                    # the floor's columns, the last on its bend into the wall
	fronts = [blade["front"][0]] * first + [blade["front"][0] + (blade["front"][1] - blade["front"][0]) * min(1.0, k / 2) for k in range(count - first)]
	aft = [ends["foot"]] * floor + [ends["foot"] + (ends["side"] - ends["foot"]) * k / 2 for k in (1, 2)] + [ends["side"]] + [ends["crest"]] * (first - floor - 4) + [ends["side"]]
	aft += [ends["side"] + (ends["root"] - ends["side"]) * (0.45 + 0.55 * k / (count - first - 1)) for k in range(count - first)]
	stop = rows.index(ends["floor"])

	def place(i, j):
		s = rows[i]
		if i < 4:
			s += (fronts[j] - rows[0]) * (rows[4] - s) / (rows[4] - rows[0])
		if i > stop:
			s += (aft[j] - rows[-1]) * (s - rows[stop]) / (rows[-1] - rows[stop])
		return s
	points, normals, faces, index = [], [], [], {}
	for i in range(len(rows)):
		for j in range(count):
			if i > stop and j < floor - 1:
				continue
			s = place(i, j)
			c, r, a, b = section(s)[j]
			for side in (1, -1) if j else (1,):
				index[(i, side * j)] = len(points)
				points.append((s, side * c, r))
				normals.append((side * a, b))
	for i in range(len(rows) - 1):
		for j in range(1 - count, count - 1):
			corners = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
			if all(k in index for k in corners):
				faces.append(tuple(index[k] for k in corners))
	# the wings, flat from the bend's end, in (station, inches along the diagonal)
	down = blade["offset"]
	for side in (1, -1):
		joint = [index[(i, side * (count - 1))] for i in range(len(rows))]
		edge = [(points[k][0], (abs(points[k][1]) + points[k][2]) / math.sqrt(2)) for k in joint]
		tip = softened([edge[0], *map(tuple, wings["outline"]), edge[-1]], [0, *wings["round"], 0])[1:-1]
		loops = [edge + tip[::-1], softened([tuple(k) for k in wings["window"]], [wings["corner"]] * 4)]
		if side > 0:
			s, p, radius = wings["hole"]
			loops.append([(s + radius * math.cos(math.pi * k / 10), p + radius * math.sin(math.pi * k / 10)) for k in range(20)])
		flat = [q for loop in loops for q in loop]
		names = joint + list(range(len(points), len(points) + len(flat) - len(joint)))
		for s, p in flat[len(joint):]:
			points.append((s, side * (p - down) / math.sqrt(2), (p + down) / math.sqrt(2)))
			normals.append((-side / math.sqrt(2), 1 / math.sqrt(2)))
		for face in mathutils.geometry.tessellate_polygon([[(s, p, 0.0) for s, p in loop] for loop in loops]):
			(s0, p0), (s1, p1), (s2, p2) = (flat[k] for k in face)
			turn = ((s1 - s0) * (p2 - p0) - (s2 - s0) * (p1 - p0)) * side
			faces.append(tuple(names[k] for k in (face if turn < 0 else reversed(face))))
	return points, normals, faces


def wedge(spec, roll):
	# The 25 deg wedge on the exposed face of a blade's wing toward increasing
	# roll, rising aft (navedtra14313ch1 p1-29: it spins the bomb)
	wedge, down = spec["wedge"], spec["blade"]["offset"]
	rise = (wedge["back"] - wedge["front"]) * math.tan(math.radians(wedge["angle"]))

	def place(s, p, lift):
		return at(s, (p - down - lift) / math.sqrt(2), (p + down + lift) / math.sqrt(2), roll)
	front, back = wedge["front"], wedge["back"]
	low = -0.02   # its foot a hair inside the sheet
	return [place(front, wedge["inner"][0], low), place(front, wedge["outer"][0], low), place(back, wedge["outer"][1], low), place(back, wedge["inner"][1], low),
		place(back, wedge["top"][1], rise), place(back, wedge["top"][0], rise)], [(0, 3, 2, 1), (0, 1, 4, 5), (3, 5, 4, 2), (0, 5, 3), (1, 2, 4)]


def box(corners):
	# A closed box from its eight corners: the four of one end in order,
	# then the four of the other in the same order
	return corners, [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]


def block(stations, across, out, roll):
	# A box in a part's own frame: its ends' stations, sides and heights
	return box([at(s, c, r, roll) for s in stations for c, r in ((across[0], out[0]), (across[1], out[0]), (across[1], out[1]), (across[0], out[1]))])


def rod(station, out, ends, radius, roll, sides=12):
	# A round bar square to a part's radial, across from ends[0] to ends[1]
	return tube([(station, *rotated(c, out, roll)) for c in ends], radius, sides)


def domed(station, out, foot, side, radius, height, roll, sides=12):
	# A round head on a wall: its foot `foot` inches across, rounding over
	# `height` further on
	rings = [[at(station + radius * k * math.cos(2 * math.pi * i / sides), foot + side * height * h, out + radius * k * math.sin(2 * math.pi * i / sides), roll) for i in range(sides)]
		for h, k in ((-0.2, 1.0), (0.25, 1.0), (0.7, 0.8), (1.0, 0.4))]
	return swept(rings)


def linkage(spec, angle):
	# Where the struts put the collar for a blade turned `angle` degrees open:
	# each strut's ends, on the collar's pin (on its ring, forward) and the
	# blade's (its cross bolt, `blade` inches forward of its pin), apart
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


def clasps(spec):
	# What the band's strap carries: on its underside the clamp that draws it
	# tight, a plate along the bomb with the strap's two ends turned up through
	# it and its bolt between them; on top the release latch, a plate with two
	# ears and the pin the arming wire draws
	strap, latch, release = spec["strap"], spec["latch"], spec["release"]
	out, pieces = strap["radius"], []
	s, half, wide = latch["station"], latch["length"] / 2, latch["width"] / 2
	pieces.append(block((s - half, s + half), (-wide, wide), (out - 0.05, out + 0.1), latch["roll"]))
	middle = (strap["front"] + strap["back"]) / 2
	for side in (1, -1):
		ear = [(side * (wide + 0.02), out - 0.03), (side * (wide + 0.12), out + 0.12), (side * (wide + 0.08), out + 0.3), (side * (wide - 0.08), out + latch["height"]), (side * (wide - 0.13), out + latch["height"] - 0.06),
			(side * (wide - 0.02), out + 0.24), (side * (wide + 0.02), out + 0.1)]
		pieces.append(swept([[at(e, c, r, latch["roll"]) for c, r in ear] for e in (middle - 0.32, middle + 0.32)]))
	pieces.append(swept([[at(middle + 0.2 * math.cos(math.pi * k / 3), 0.2 * math.sin(math.pi * k / 3), out + r, latch["roll"]) for k in range(6)] for r in (0.05, 0.3)]))
	s, half, wide = release["station"], release["length"] / 2, release["width"] / 2
	pieces.append(block((s - half, s + half), (-wide, wide), (out - 0.05, out + 0.12), release["roll"]))
	for c in (-wide + 0.2, wide - 0.32):
		pieces.append(block((s - half + 0.1, s + half - 0.1), (c, c + 0.12), (out + 0.1, out + release["height"]), release["roll"]))
	pieces.append(rod(s, out + 0.4, (-wide - 0.05, wide + 0.05), 0.09, release["roll"], 8))
	return pieces


def housing_box(spec):
	# The arming wire's box down the top blade's channel: a sheet folded down
	# either side, its fore end dying into the skin, open aft, where the two
	# posts its cable runs round stand between its sides
	box_, half = spec["box"], spec["box"]["across"]
	thick, foot = box_["thickness"], box_["foot"]
	floor = monotone([[k[0], k[2]] for k in spec["blade"]["foot"]])
	sections = []
	for s, top in box_["top"]:
		low = max(min(floor(s), top) - foot, 2.6)
		outer = [(-half, low), (-half, top - 0.12), (-half + 0.12, top), (half - 0.12, top), (half, top - 0.12), (half, low)]
		inner = [(half - thick, low), (half - thick, top - 0.14), (half - 0.14, top - thick), (-half + 0.14, top - thick), (-half + thick, top - 0.14), (-half + thick, low)]
		sections.append([at(s, c, r, box_["roll"]) for c, r in outer + inner])
	end, high = box_["top"][-1]
	posts = [rod(end - 0.45, high - drop, (-half + 0.03, half - 0.03), r, box_["roll"], 10) for drop, r in ((0.45, 0.12), (1.3, 0.24))]
	n = len(sections[0])
	vertices, faces = swept(sections)
	faces = faces[:-2]   # its ends are hollow: each closed as the strip between its two outlines
	last = (len(sections) - 1) * n
	for k in range(n // 2 - 1):
		faces.append((k + 1, k, n - 1 - k, n - 2 - k))
		faces.append((last + k, last + k + 1, last + n - 2 - k, last + n - 1 - k))
	return [(vertices, faces)], posts


def retarding():
	# The BSU-86A/B: its fixed parts (the band and its dish, the strap with
	# its clamp and latch, the support tube, the hub with its fingers and
	# bolts, the shock absorber) on the fin node; the collar sliding on the
	# tube; each blade's struts riding the collar; and the four blades, each
	# turning about its bolt. Their joints run on the "open" drive, 0 shut to
	# 1 open: the blades turn in proportion, the collar and struts as the
	# linkage solves them
	spec = LAYOUT["fin"]
	ring, strap, hub, pin, collar, struts = spec["ring"], spec["strap"], spec["hub"], spec["pin"], spec["collar"], spec["struts"]
	opened = value(SPEC["open"])
	shut, _ = linkage(spec, 0)
	wide, _ = linkage(spec, opened)
	fixed = [revolved([(ring["front"], ring["radius"]), (ring["step"], ring["radius"]), (ring["step"], ring["seat"]), (ring["back"], ring["seat"])] + [tuple(k) for k in spec["dish"]] + [(hub["front"], spec["tube"])]) + ("metal",)]
	low = strap["radius"] - strap["thickness"]
	fixed.append(swept_ring([(strap["front"], low), (strap["back"], low), (strap["back"], strap["radius"]), (strap["front"], strap["radius"])]) + ("metal",))
	screws = ring["screws"]
	for quarter in BLADES:
		for aside in (-screws["aside"], screws["aside"]):
			roll = quarter + aside
			fixed.append(swept([[at(screws["station"] + screws["radius"] * math.cos(math.pi * k / 5), screws["radius"] * math.sin(math.pi * k / 5), r, roll) for k in range(10)] for r in (ring["radius"] - 0.1, ring["radius"] + screws["height"])]) + ("metal",))
	fixed += [piece + ("metal",) for piece in clasps(spec)]
	nipple, thread, fingers = hub["nipple"], hub["thread"], hub["fingers"]
	fixed.append(revolved([(hub["front"], 0.0), (hub["front"], hub["boss"]), (hub["back"], hub["boss"]), (hub["back"], thread["radius"]), (thread["back"], thread["radius"]), (thread["back"], nipple["radius"]),
		(nipple["back"], nipple["radius"]), (nipple["back"], nipple["bore"]), (nipple["back"] - 1.0, nipple["bore"]), (nipple["back"] - 1.0, 0.0)]) + ("metal",))
	absorber = spec["absorber"]
	start = wide + collar["length"] / 2
	rings = [(s, absorber["radius"] + absorber["ripple"] * math.sin(2 * math.pi * (s - start) / absorber["pitch"])) for s in np.linspace(start, absorber["back"], max(2, int((absorber["back"] - start) / 0.15)) + 1)]
	fixed.append(revolved(rings) + ("brass",))
	for roll in BLADES:
		# the hub's two fingers, one up inside each hollow wall, and the bolt
		# through both, its domed head on one side and its nut on the other
		# those at the sides stand on the upright ones' flanks: crossed there,
		# their ends would lie on each other
		foot = min(hub["boss"] * 0.7, fingers["across"][0]) if roll % 180 == 0 else fingers["across"][1]
		for side in (-1, 1):
			fixed.append(block((hub["front"] + 0.03, hub["back"] - 0.03), sorted(side * c for c in fingers["across"]), (foot, fingers["reach"]), roll) + ("metal",))
		fixed.append(rod(pin["station"], pin["radius"], (-pin["reach"], pin["reach"] + 0.36), pin["diameter"] / 2, roll) + ("brass",))
		face = pin["reach"] - 0.08
		fixed.append(domed(pin["station"], pin["radius"], -face, -1, pin["head"], 0.25, roll) + ("brass",))
		fixed.append(swept([[at(pin["station"] + pin["head"] * math.cos(math.pi * k / 3), c, pin["radius"] + pin["head"] * math.sin(math.pi * k / 3), roll) for k in range(6)] for c in (face - 0.05, face + 0.29)]) + ("brass",))
	node("fin", fixed)
	# the collar at its shut place on the tube, sliding aft as the blades open
	centre = point(shut)
	pieces = [revolved([(shut - collar["length"] / 2, collar["radius"]), (shut + collar["length"] / 2, collar["radius"])]) + ("metal",)]
	for roll in BLADES:
		for side in (-1, 1):   # a pair of ears for each strut's pin
			pieces.append(block((shut - collar["length"] / 2 + 0.03, shut + collar["length"] / 2 - 0.03), sorted(side * c for c in (struts["apart"] - 0.3, struts["apart"] - 0.12)), (collar["radius"] * 0.6, collar["pin"] + 0.35), roll) + ("metal",))
	node("collar", pieces, origin=centre)
	keys = np.linspace(0, 1, 21)
	travel = [[round(float(k), 3), round((shut - linkage(spec, opened * k)[0]) * INCH, 5)] for k in keys]   # aft: Blender's x falls
	JOINTS["collar"] = {"motion": "slide", "axis": [1, 0, 0], "drive": "open", "keys": travel}
	points, normals, faces = pressed(spec)
	bolt, rivets, spring = spec["bolt"], spec["rivets"], spec["spring"]
	floor = monotone([[k[0], k[2]] for k in spec["blade"]["foot"]])
	for i, roll in enumerate(BLADES, 1):
		# the strut pair from the collar's pin to the blade's cross bolt, at
		# rest shut, inside its hollow walls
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
		# the blade: its pressed sheet, its wedge, the cross bolt its struts
		# turn on with the sleeve between its walls, and under its floor the
		# leaf spring that throws it open, on two rivets
		places, solid = thickened(points, normals, faces, spec["blade"]["thickness"])
		pieces = [([at(*p, roll) for p in places], solid, "fin"), wedge(spec, roll) + ("fin",)]
		pieces.append(rod(bolt["station"], bolt["radius"], (-bolt["reach"] + 0.05, bolt["reach"] - 0.05), bolt["shank"], roll) + ("brass",))
		pieces += [rod(bolt["station"], bolt["radius"], sorted((side * (bolt["reach"] - 0.34), side * bolt["reach"])), bolt["head"], roll) + ("brass",) for side in (-1, 1)]
		pieces.append(rod(bolt["station"], bolt["radius"], (-0.8, 0.8), bolt["sleeve"], roll) + ("metal",))
		boxed = roll == spec["box"]["roll"]
		if not boxed:   # the box hides the floor and its rivets
			for s in rivets["stations"]:
				rings = [[at(s + rivets["radius"] * k * math.cos(math.pi * j / 6), rivets["radius"] * k * math.sin(math.pi * j / 6), floor(s) + rivets["height"] * h, roll) for j in range(12)] for h, k in ((-0.5, 1.0), (0.3, 1.0), (0.8, 0.7), (1.0, 0.3))]
				pieces.append(swept(rings) + ("metal",))
		# the round port at its fore edge's middle, half under the strap
		port = spec["port"]
		pieces.append(swept([[at(port["station"] + port["radius"] * math.cos(math.pi * k / 8), port["radius"] * math.sin(math.pi * k / 8), floor(port["station"]) + d, roll) for k in range(16)] for d in (-0.05, 0.02)]) + ("collar",))
		half = spring["width"] / 2
		under = [(s, floor(s) - drop) for s, drop in spring["path"]]
		pieces.append(swept([[at(s, c, r + d, roll) for c, d in ((-half, 0.0), (half, 0.0), (half, spring["thickness"]), (-half, spring["thickness"]))] for s, r in under]) + ("metal",))
		if boxed:
			sheets, posts = housing_box(spec)
			pieces += [piece + ("fin",) for piece in sheets] + [piece + ("metal",) for piece in posts]
		node(f"blade_{i}", pieces, origin=at(pin["station"], 0, pin["radius"], roll))
		JOINTS[f"blade_{i}"] = {"motion": "rotate", "axis": exported(axis), "drive": "open", "keys": [[0, 0], [1, round(math.radians(opened), 5)]]}


def rotated(across, out, roll):
	# A point's (inches right, inches up) off the axis in the bomb's frame,
	# from its place in a part's frame at `roll` (as at())
	a = math.radians(roll)
	return (out * math.sin(a) + across * math.cos(a), out * math.cos(a) - across * math.sin(a))


def frontal(opened):
	# The open blades' and struts', or ballute's, frontal area outside the case (m²): their
	# triangles, turned open, cast on the plane square to the axis and filled
	# on a 0.1 in grid, less the case's own disc, whose drag the shut table
	# already holds
	step, reach = 0.1, 40.0
	n = int(2 * reach / step)
	grid = np.zeros((n, n), bool)
	parts = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(("blade_", "strut_", "ballute"))]
	for o in parts:
		joint = JOINTS[o.name]
		k = 1.0
		angle = np.interp(k, [q[0] for q in joint["keys"]], [q[1] for q in joint["keys"]])
		axis = Vector(joint["axis"])
		turn = mathutils.Matrix.Scale(angle, 4) if joint["motion"] == "scale" else mathutils.Matrix.Rotation(angle, 4, Vector((axis.x, -axis.z, axis.y)))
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
			if cells.min() < 0 or cells.max() > n:
				raise ValueError(f"{o.name} opens to {np.abs(yz).max():.4g} in from the axis, past the {reach:g} in its area is measured over")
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
	# (a list for `bevel`: the planform's flat middle itself, corner by corner)
	n = len(outline)
	inner = [Vector(p) for p in bevel] if isinstance(bevel, list) else inset(outline, [bevel] * (n - 1) + [0.0])
	normal = turning(roll)
	loops = []
	for ring, half in ((outline, edge / 2), (inner, thickness / 2)):
		for side in (1, -1):
			loops.append([point(p[0], p[1], roll) + normal * side * half * INCH for p in ring])
	vertices = [v for loop in loops for v in loop]
	o_up, o_down, i_up, i_down = (range(k * n, (k + 1) * n) for k in range(4))
	o_up, o_down, i_up, i_down = list(o_up), list(o_down), list(i_up), list(i_down)
	faces = Ground([tuple(i_up), tuple(reversed(i_down))])
	turn = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	side = math.copysign(1, sum(turn(outline[0], a, b) for a, b in zip(outline[1:], outline[2:])))
	for i in range(n):
		j = (i + 1) % n
		# a facet is twisted, and is split from its first corner (hidden.py):
		# from the one that folds neither half back over the flat middle
		a, b, c, d = outline[i], outline[j], inner[j], inner[i]
		first = min(turn(a, b, c) * side, turn(a, c, d) * side) >= min(turn(b, c, d) * side, turn(b, d, a) * side)
		up, down = (o_up[i], o_up[j], i_up[j], i_up[i]), (i_down[i], i_down[j], o_down[j], o_down[i])
		faces += [up, down[1:] + down[:1]] if first else [up[1:] + up[:1], down]
		faces.append((o_down[i], o_down[j], o_up[j], o_up[i]))
	return vertices, faces


def guided():
	# The JDAM tail kit: its shroud and cone on the measured profile with the
	# screws round its forward edge and its joint and the rows of rivets, the
	# tube's dark dished cap and the bright ring ahead of it, the four fins
	# with their hubs; on top the umbilical connector's housing with the
	# connector and its cap's holder, and the harness's cover along the tail;
	# its access door's hinge and screw, and its label; each part but the
	# shroud, cap, joint, fins and housing as the layout has it
	spec = LAYOUT["fin"]["tail"]
	radius = monotone(spec["profile"])
	pieces = [revolved([(s, radius(s)) for s in stations(spec["profile"], [spec["joint"]["station"]])]) + ("fin",)]
	cap = spec["cap"]
	wide, deep = cap["radius"], cap["back"] - cap["tube"]
	face = [(cap["tube"] + 0.7 * deep * math.sin(math.radians(a)), wide - 0.12 * wide * (1 - math.cos(math.radians(a)))) for a in (0, 25, 50, 75, 90)]
	face += [(cap["tube"] + share * deep, reach * wide) for share, reach in cap["dish"]]
	pieces.append(revolved([(cap["front"], wide)] + face) + ("cap",))
	for roll in cap["screws"]["rolls"]:   # each screw in its dark counterbore
		reach = cap["screws"]["reach"] * wide
		seat = point(np.interp(-reach, [-r for s, r in face], [s for s, r in face]), reach, roll)
		for size, height, finish in ((cap["screws"]["bore"], 0.03, "collar"), (cap["screws"]["radius"], 0.05, "metal")):
			pieces.append(stud(seat, Vector((-1, 0, 0)), size, height, 10, foot=0.14) + (finish,))   # the cap's rim turns down fast beneath its edge
	band = spec.get("band")
	if band:   # the bright ring ahead of the cap
		pieces.append(revolved([(band["front"], band["radius"] - 0.06), (band["front"] + 0.06, band["radius"]), (band["back"] - 0.06, band["radius"]), (band["back"], band["radius"] - 0.06)]) + (band["finish"],))
	for row in spec.get("rivets", []):
		for k in range(row["count"]):
			roll = row["roll"] + 360 * k / row["count"]
			s = row["station"]
			pieces.append(stud(point(s, radius(s), roll), outward(roll), row["radius"], row["height"], row.get("sides", 6)) + (row.get("finish", "fin"),))
	for ring, aft in ([(spec["edge"], 0.0)] if "edge" in spec else []) + [(spec["joint"], spec["joint"]["aft"])]:
		s = ring["station"] + aft
		for k in range(ring["screws"]):
			roll = ring["roll"] + 360 * k / ring["screws"]
			pieces.append(stud(point(s, radius(s), roll), outward(roll), ring["radius"], ring["height"]) + ("metal",))
	fins, hub = spec["fins"], spec["hub"]
	for roll in fins["rolls"]:
		pieces.append(bevelled(fins["outline"], roll, fins["thickness"], fins["bevel"], fins["edge"]) + ("fin",))
		# the fin's hub: open on the side of the lesser roll, a plate and
		# four tall bolts in a dark recess; a flush plate and low bolts, or
		# nothing, on the other; and the shaft's round end at the skin between them
		low = radius(hub["station"]) - 0.15
		for side, plates, radii, height in ((-1, ((0.0, 0.02, "collar"), (hub["border"], 0.05, "fin")), hub["bolts"]["open"], 0.2), (1, ((0.0, 0.04, "fin"),), hub["bolts"]["flush"], 0.09)):
			if not radii:
				continue
			normal = turning(roll) * side
			for draw, rise, finish in plates:
				outline = tongue(hub["station"] - hub["length"] / 2 + draw, hub["station"] + hub["length"] / 2 - draw, low, hub["reach"] - draw, hub["corner"] - draw)
				pieces.append(plate([point(s, r, roll) + normal * fins["thickness"] / 2 * INCH for s, r in outline], None, normal, rise) + (finish,))
			for s in (hub["station"] - hub["bolts"]["apart"] / 2, hub["station"] + hub["bolts"]["apart"] / 2):
				for r in radii:
					pieces.append(stud(point(s, r, roll) + normal * (fins["thickness"] / 2 + plates[-1][1]) * INCH, normal, hub["bolts"]["radius"], height, 6) + ("metal",))
		pieces.append(peg(point(hub["station"], low, roll), outward(roll), hub["shaft"], 0.3, 14) + ("brass",))
	# what a cover on the top stands on: the case, then the shroud
	under = lambda s: RADIUS_AT(s) if s < LAYOUT["end"] else radius(s)
	housing = spec["housing"]
	pieces.append(ridge(housing["profile"], under, 0.0, housing["corner"]) + ("fin",))
	flange = housing["flange"]
	half = [(flange["back"], flange["roll"]), (flange["front"], flange["roll"])]
	if "tab" in flange:   # a tab either side of it at its front, screwed down
		tab = flange["tab"]
		half[1:] = [(tab["back"], flange["roll"]), (tab["back"], tab["roll"], 0.35), (flange["front"], tab["roll"], 0.35)]
		for s in tab["screws"]:
			for roll in ((flange["roll"] + tab["roll"]) / 2, -(flange["roll"] + tab["roll"]) / 2):
				pieces.append(stud(point(s, under(s) + flange["thickness"], roll), outward(roll), 0.19, 0.08, 10) + ("brass",))
	pieces.append(sheet(half + around(half), [], -0.01, flange["thickness"] + 0.01, under) + ("fin",))
	if "port" in housing:   # the capped port ahead of the connector
		port = housing["port"]
		base = under(port["station"]) + monotone([[s, high] for s, _, high in housing["profile"]])(port["station"]) - 0.1
		pieces.append(peg(at(port["station"], 0, base, 0), outward(0), port["radius"], 0.14, 16) + ("cap",))
	spine = spec.get("spine")
	if spine:   # the harness's second cover, along the tail to its end
		pieces.append(ridge(spine["profile"], under, 0.0, spine["corner"]) + ("fin",))
	for door in spec.get("doors", []):   # each access door, any hinge along its forward edge and its screws
		front, back, low, high = door["edge"]
		pieces.append(sheet([(front, low), (back, low), (back, high), (front, high)], [], -0.02, 0.05, radius, door["corner"]) + ("fin",))
		for s, roll in door["screws"]:
			pieces.append(stud(point(s, radius(s), roll), outward(roll), 0.24, 0.07, 10) + ("brass",))
		if "hinge" not in door:
			continue
		a, c = sorted(door["hinge"]["rolls"])
		pieces.append(patch(door["hinge"]["front"], door["hinge"]["back"], -0.01, door["hinge"]["height"] + 0.01, (a, c), radius) + ("fin",))
		for roll in (a - 3, c + 3):   # the rivet at each end of the hinge
			s = (door["hinge"]["front"] + door["hinge"]["back"]) / 2
			pieces.append(stud(point(s, radius(s), roll), outward(roll), 0.16, 0.08, 6) + ("fin",))
	for s, roll, *across in spec.get("holes", []):   # a small hole, black
		pieces.append(stud(point(s, radius(s), roll), outward(roll), *(across or [0.22]), 0.035, 10) + ("collar",))
	for part in [spec["connector"]]:
		base = under(part["station"]) + housing["seat"] - 0.05
		pieces.append(peg(at(part["station"], 0, base, 0), outward(0), part["radius"], part["top"] - base, 20) + ("brass",))
	for label in spec.get("labels", []):   # cut square, its edges level: its rolls are its front's
		side = 90 if sum(label["rolls"]) < 360 else 270
		narrow = radius(label["front"]) / radius(label["back"])
		after = [(label["back"], side + (roll - side) * narrow) for roll in reversed(label["rolls"])]
		pieces.append(sheet([(label["front"], roll) for roll in label["rolls"]] + after, [], -0.01, label["thickness"] + 0.01, radius) + ("label",))
	return pieces


def group_skin():
	# The guidance group's skin from its neck to its adapter's edge, inches off
	# the axis by station: its measured profile, or the one radius behind its
	# cone
	spec = LAYOUT["seeker"]
	return monotone(spec["profile"]) if "profile" in spec else lambda s: spec["radius"]


def seeker():
	# The Paveway II's guidance group on the nose (layout.seeker): the
	# seeker's window in its metal nose cone, its base chromated, or its glass
	# dome, and the housing behind it, the ring on its four gusset struts, the neck and the long cone down to the
	# group's body; the body with its coloured band, its cover discs and its
	# rows of screws; the forward adapter on from it over the case's nose,
	# seated on the case in a short taper; the four canards across the group's
	# end and the adapter, each on its round socket; and the red marks
	spec = LAYOUT["seeker"]
	tip, ring, struts, housing, group = (spec[k] for k in ("tip", "ring", "struts", "housing", "group"))
	if "dome" in spec:
		dome = spec["dome"]
		base, r, long = tip + dome["length"], dome["radius"], dome["length"] - dome["skirt"]
		pieces = [revolved([(tip + long * (1 - math.cos(math.radians(a))), r * math.sin(math.radians(a))) for a in range(0, 91, 10)] + [(base, r)]) + ("dome",)]
		if "rim" in dome:   # the dark band where it meets its housing
			pieces.append(swept_ring([(base - dome["rim"], r - 0.05), (base - dome["rim"], r + 0.012), (base + 0.02, r + 0.012), (base + 0.02, r - 0.05)]) + ("collar",))
	else:
		window, nose, chromate = spec["window"], spec["nose"], spec["chromate"]
		base = tip + chromate[-1][0]
		pieces = [revolved([(tip, window), (tip + 0.3, window)]) + ("dome",)]
		pieces.append(revolved([(tip + 0.04, window + 0.06)] + [(tip + s, r) for s, r in nose]) + ("nose",))
		pieces.append(revolved([(tip + s, r) for s, r in chromate] + [(base + 0.04, housing["radius"] - 0.05)]) + ("chromate",))   # its end run in under the housing's edge
	pieces.append(revolved([(base, housing["radius"] - 0.05), (base + 0.05, housing["radius"]), (housing["back"], housing["radius"])]) + (group,))
	loop = [(ring["front"], ring["inner"]), (ring["front"], ring["outer"]), (ring["back"], ring["outer"]), (ring["back"], ring["inner"])]
	pieces.append(swept_ring(loop) + (group,))
	for roll in struts["rolls"]:
		pieces.append(slab([tuple(p) for p in struts["outline"]], struts["thickness"], roll) + (group,))
	wide, band, cone = spec["radius"], spec["band"], spec["cone"]
	level = group_skin()
	(s0, r0), (s1, r1) = cone
	slope = (r1 - r0) / (s1 - s0)
	rings = [(housing["back"] - 0.1, r0), (s0, r0)]
	if "profile" in spec:   # from the neck on, its own measured line
		rings += [(s, level(s)) for s in stations(spec["profile"], [], 0.6)[1:] if all(abs(s - k) > 0.2 for k in spec["seams"])]
	else:
		rings += [(s0 + (s1 - s0) * k / 6, r0 + (r1 - r0) * k / 6) for k in range(1, 6)]
		rings += [(s1 - 0.5, r1 - 0.5 * slope), (s1 - 0.1, r1 - 0.05), (s1 + 0.4, wide)]
	for s in spec["seams"]:
		rings += [(s - 0.05, level(s - 0.05)), (s, level(s) - 0.04), (s + 0.05, level(s + 0.05))]
	rings = sorted(rings)
	fairing = spec["fairing"]
	pieces.append(revolved([k for k in rings if k[0] < band["front"]] + [(band["front"], level(band["front"]))]) + (group,))
	pieces.append(revolved([(band["front"], level(band["front"]))] + [k for k in rings if band["front"] < k[0] < band["back"]] + [(band["back"], level(band["back"]))]) + ("band",))
	skirt = fairing.get("skirt", fairing["back"])
	aft = [(skirt - 0.08, level(skirt)), (skirt, level(skirt) - 0.08)]   # its aft edge square, standing off the case, the edge broken
	pieces.append(revolved([(band["back"], level(band["back"]))] + [k for k in rings if band["back"] < k[0] < skirt - 0.1] + aft) + ("kit",))
	if skirt < fairing["back"]:   # the bare mating ring between the adapter's skirt and the case
		pieces.append(revolved([(skirt - 0.1, wide - 0.2), (fairing["back"] - 0.08, wide - 0.2), (fairing["back"], wide - 0.28)]) + ("metal",))
	for disc in spec.get("discs", []):   # a round cover standing on the body, flat, its four screws
		s, roll, r = disc["station"], disc["roll"], disc["radius"]
		foot = math.sqrt(wide * wide - r * r) - 0.1
		pieces.append(stud(at(s, 0, foot, roll), outward(roll), r, disc["top"] - foot, 32) + (group,))
		for k in range(4):
			a = math.radians(45 + 90 * k)
			pieces.append(stud(at(s + 0.72 * r * math.cos(a), 0.72 * r * math.sin(a), disc["top"], roll), outward(roll), 0.14, 0.04, 6) + ("metal",))
	ports = spec.get("ports")
	for s in ports["stations"] if ports else []:   # its dark ports: each a face a hundredth proud of the body
		pieces.append(peg(point(s, level(s) - 0.1, ports["roll"]), outward(ports["roll"]), ports["radius"], 0.125 if "profile" in spec else 0.11, 16) + ("collar",))
	rows = spec["screws"]
	for s in rows["stations"]:
		for k in range(rows["count"]):
			roll = rows["roll"] + 360 * k / rows["count"]
			pieces.append(stud(point(s, level(s), roll), outward(roll), rows["radius"], rows["height"], 6) + ("metal",))
	canards = spec["canards"]
	boss = canards["boss"]
	decals = spec["decals"]
	sign = decals.get("canards")
	for roll in canards["rolls"]:
		pieces.append(bevelled(canards["outline"], roll, canards["thickness"], canards["bevel"], canards["edge"]) + ("kit",))
		pieces.append(peg(point(boss["station"], level(boss["station"]) - 0.4, roll), outward(roll), boss["radius"], boss["height"] + 0.4, 24) + (boss.get("finish", "band"),))
		if "hub" in boss:   # the canard's own round root, standing in the socket
			pieces.append(stud(point(boss["station"], level(boss["station"]) + boss["height"], roll), outward(roll), boss["hub"]["radius"], boss["hub"]["height"], 20) + ("kit",))
		if not sign:
			continue
		# its mark on the face toward decreasing roll, standing a little proud of it
		face = sign["side"] * (canards["thickness"] / 2 - 0.005)
		outline = [at(s, face, r, roll) for s, r in ((sign["front"], sign["low"]), (sign["back"], sign["low"]), (sign["back"], sign["high"]), (sign["front"], sign["high"]))]
		pieces.append(plate(outline, None, turning(roll) * sign["side"], 0.02) + ("decal",))
	fairing = decals.get("fairing")
	if fairing:
		pieces.append(patch(fairing["front"], fairing["back"], -0.01, 0.025, fairing["rolls"], level) + ("decal",))
	return pieces


def enhanced():
	# What the Paveway IV's guidance group carries over the Paveway II's
	# (layout.enhanced): the satellite antennas' round covers above and below,
	# each a lid over its own seat; the electronics' access panel on the right
	# with its quarter-turn fasteners; the harness's cover along that side to
	# the collar; the six-sided cover and the release switch on top, its post,
	# its bar and its lanyard's block on one plate; and its screws
	spec = LAYOUT["enhanced"]
	level = group_skin()
	pieces = []
	cover = spec["antennas"]
	for roll in cover["rolls"]:
		out, s = outward(roll), cover["station"]
		ring = lambda r, high: [at(s + r * math.cos(2 * math.pi * k / 40), r * math.sin(2 * math.pi * k / 40), high, roll) for k in range(40)]
		for part in (cover["seat"], cover["lid"]):
			r, (low, high), bend = part["radius"], part["reach"], part["bend"]
			section = [(r, low), (r, high - bend)] + [(r - bend * (1 - math.cos(math.radians(a))), high - bend + bend * math.sin(math.radians(a))) for a in (30, 60, 90)]
			pieces.append(swept([ring(*k) for k in section]) + ("kit",))
		screws = cover["screws"]
		for along in (-screws["apart"] / 2, screws["apart"] / 2):
			for across in (-screws["apart"] / 2, screws["apart"] / 2):
				foot = at(s + along, across, cover["lid"]["reach"][1], roll)
				pieces.append(stud(foot, out, screws["radius"] * 1.7, 0.012, 14) + ("collar",))   # each sunk in its dark counterbore
				pieces.append(stud(foot, out, screws["radius"], 0.024, 10) + ("metal",))
	panel = spec["panel"]
	front, back, low, high = panel["edge"]
	pieces.append(sheet([(front, low), (back, low), (back, high), (front, high)], [], -0.02, 0.02 + panel["height"], level, panel["corner"], 2.0) + ("kit",))
	for s, roll in panel["fasteners"]:   # a brass head, its slot filled red and run out onto the skin
		r, reach = panel["head"], math.degrees(panel["slot"][0] / 2 / level(s))
		pieces.append(stud(point(s, level(s) + panel["height"], roll), outward(roll), r, 0.06, 14) + ("brass",))
		pieces.append(patch(s - panel["slot"][1] / 2, s + panel["slot"][1] / 2, panel["height"] + 0.05, 0.035, (roll - reach, roll + reach), level) + ("decal",))
	run = spec["conduit"]
	wide, high = monotone(run["width"]), monotone(run["height"])
	sections = []
	for s in stations(run["width"], [k[0] for k in run["height"]] + [run["width"][0][0] + 0.15 * k for k in range(1, 12)], 1.5):
		w, h, r = wide(s) / 2, high(s), level(s)
		skin = [math.sqrt(r * r - (c * w) ** 2) for c in run["across"]]
		face = [at(s, c * w, y + h * (1 - abs(c) ** run["round"]) ** (1 / run["round"]), run["roll"]) for c, y in zip(run["across"], skin)]
		sections.append([at(s, c * w, y - 0.06, run["roll"]) for c, y in zip(run["across"], skin)] + face[::-1])
	pieces.append(swept(sections) + ("kit",))
	lid = spec["lid"]
	pieces.append(sheet([tuple(p) for p in lid["outline"]], [], -0.01, lid["height"] + 0.01, level, 0.08) + (lid["finish"],))
	release = spec["release"]
	front, back, half = release["plate"]["front"], release["plate"]["back"], release["plate"]["width"] / 2
	top = level((front + back) / 2) + release["plate"]["height"]
	pieces.append(pad([(front, -half), (back, -half), (back, half), (front, half)], top - 0.5, top, 0.0) + ("metal",))
	post, bar, hold = release["post"], release["bar"], release["block"]
	pieces.append(peg(at(post["station"], 0, top - 0.05, 0), outward(0), post["radius"], post["top"] - top + 0.05, 16) + ("strap",))
	pieces.append(pad([(hold["front"], -hold["width"] / 2), (hold["back"], -hold["width"] / 2), (hold["back"], hold["width"] / 2), (hold["front"], hold["width"] / 2)], top - 0.05, hold["top"], 0.0) + ("collar",))
	pieces.append(peg(at(post["station"], 0, bar["reach"], 0), point(1.0) - point(0.0), bar["radius"], hold["back"] + bar["proud"] - post["station"], 10) + ("strap",))
	for s, roll, r, finish in spec["screws"]:
		pieces.append(stud(point(s, level(s), roll), outward(roll), r, 0.04, 10) + (finish,))
	return pieces


def hardback():
	# The cover over the case's top that takes the rack's load and carries the
	# harness from the nose to the connector and the tail (layout.hardback):
	# one loft from its narrow tongue, let into the collar, out over the case
	# and in again between the wing group's arms, highest along its middle and
	# turned down in a lip at its edges; the dark slots beside the tongue; the
	# dark plates the lugs stand through; the four flat seats its rack's sway
	# braces bear on; and the connector in its dark well
	spec = LAYOUT["hardback"]
	edge, crown, lip = monotone(spec["edge"]), monotone(spec["crown"]), monotone(spec["lip"])
	collar, tail = LAYOUT["seeker"]["fairing"]["back"], LAYOUT["fin"]["tube"]
	skin, tube_ = group_skin(), monotone(tail)

	def under(s):
		# what it lies on: the collar, the case, then the wing group's tube
		return skin(s) if s < collar else RADIUS_AT(s) if s < tail[0][0] else tube_(s)

	def over(s, share):
		# its outer face across it, from one edge (-1) to the other (1)
		low = under(s) + lip(s)
		return max(crown(s) - (crown(s) - low) * share * share, low)
	places = np.sin(np.linspace(-math.pi / 2, math.pi / 2, 29))   # closer together at the lips
	sections = []
	for s in stations(spec["edge"], [k[0] for k in spec["crown"]] + [k[0] for k in spec["lip"]] + [collar, collar + 0.02, tail[0][0], tail[0][0] + 0.02], 0.8):
		half, base, high = edge(s), under(s), lip(s)
		turn = math.degrees(min(high, 0.6) / base)   # the lip's round, as wide as it is high
		face = []
		for c in places:
			away = (1 - abs(c)) * half / turn   # 0 at the edge, 1 where the round ends
			r = over(s, c)
			if away < 1:
				r = base + (r - base) * math.sqrt(max(1 - (1 - away) ** 2, 0.0))
			face.append(point(s, r, c * half))
		sections.append([point(s, base - 0.08, c * half) for c in places] + face[::-1])
	pieces = [swept(sections) + ("kit",)]
	slots = spec["slots"]
	for side in (1, -1):
		along = np.linspace(slots["front"], slots["back"], 7)
		outline = [(s, side * (edge(s) - 0.1)) for s in along] + [(s, side * (edge(s) + slots["width"])) for s in along[::-1]]
		pieces.append(sheet(outline, [], -0.02, 0.05, skin) + ("collar",))
	plates = spec["plates"]
	for s in LUGS:
		ring = [(s + plates["length"] / 2 * math.cos(2 * math.pi * k / 32), plates["width"] / 2 * math.sin(2 * math.pi * k / 32)) for k in range(32)]
		pieces.append(pad(ring, bearing(s) - 0.4, bearing(s) + plates["height"], 0.0) + ("collar",))
	seats = spec["seats"]
	for s in seats["stations"]:
		for side in (1, -1):   # round at its outer edge, where it stands clear of the cover
			outline = [(s - seats["length"] / 2 * c, side * seats["width"] * (1 - abs(c) ** seats["round"]) ** (1 / seats["round"])) for c in np.cos(np.linspace(0, math.pi, 21)).round(9)]
			pieces.append(pad(outline, bearing(s) - 1.0, bearing(s) + seats["height"], side * seats["roll"]) + ("kit",))
	plug, well = spec["connector"], spec["connector"]["well"]
	s, top = plug["station"], crown(plug["station"])
	pieces.append(pad([(x + well["station"], y) for x, y in rounded(-well["length"] / 2, well["length"] / 2, -well["width"] / 2, well["width"] / 2, well["corner"])], top - 1.0, top + 0.03, 0.0) + ("collar",))
	pieces.append(peg(at(s, 0, top - 0.05, 0), outward(0), plug["radius"] + 0.14, 0.05 + plug["ring"], 24) + ("strap",))
	pieces.append(peg(at(s, 0, top - 0.05, 0), outward(0), plug["radius"], plug["top"] - top + 0.05, 20) + ("brass",))
	return pieces


def raceway():
	# The wire run of the Paveways the Navy and Marines carry now
	# (layout.raceway): its channel down the bomb's right side from the
	# guidance group over the adapter and the case to the tail, the steel
	# straps under it that hold it on, each with its buckle below it, and the
	# saddle round the case's tail, whose box on top holds the umbilical's
	# connector
	spec = LAYOUT["raceway"]
	wide, adapter = LAYOUT["seeker"]["radius"], LAYOUT["seeker"]["fairing"]["back"]
	level = lambda s: wide if s < adapter - 0.5 else max(RADIUS_AT(max(s, 0.0)), wide)
	pieces = []
	joints = spec["joints"]
	for a, c in zip(joints, joints[1:]):   # each length of the channel, its ends a hair apart
		knots = [(s, spec["width"], spec["height"]) for s in stations([(a + 0.03, 0), (c - 0.03, 0)], [adapter - 0.5, adapter], 3.0)]
		pieces.append(ridge(knots, level, spec["roll"], spec["corner"], 0.7) + ("kit",))
	straps, buckle = spec["straps"], spec["buckle"]
	for s in straps["stations"]:
		a, c = s - straps["width"] / 2, s + straps["width"] / 2
		on = (lambda x: wide) if s < adapter else RADIUS_AT
		r = max(on(a), on(c))
		pieces.append(swept_ring([(a, r - 0.06), (a, r + straps["thickness"]), (c, r + straps["thickness"]), (c, r - 0.06)]) + ("strap",))
		pieces += clasp(s, r + straps["thickness"], buckle["roll"], buckle)
	saddle = spec["saddle"]
	low, high = saddle["rolls"]
	neck, (left, right) = saddle["neck"], saddle["crown"]   # narrow aft, between the wing group's arms
	pieces.append(sheet([(saddle["front"], low, 0.6), (saddle["back"], left, 0.2), (saddle["back"], right, 0.2), (neck, right + 10, 0.6), (neck, high, 0.6), (saddle["front"], high, 0.6)], [], 0.03, saddle["thickness"]) + ("kit",))
	box = saddle["box"]
	end = LAYOUT["profile"][-1][0]
	pieces.append(ridge(box["profile"], lambda s: RADIUS_AT(min(s, end)), 0.0, box["corner"]) + ("kit",))
	plug = saddle["connector"]
	base = RADIUS_AT(min(plug["station"], end)) + box["profile"][-1][2] - 0.05
	pieces.append(peg(at(plug["station"], 0, base, 0), outward(0), plug["radius"], plug["top"] - base, 20) + ("brass",))
	for s in saddle["screws"]:
		for side in (-1, 1):
			pieces.append(stud(at(s, side * box["profile"][-1][1] / 2, base - 0.55, 0), turning(0) * side, 0.17, 0.06, 6) + ("metal",))
	return pieces


def chamfered(outline, cut):
	# A plane outline's corners cut back `cut` inches along both their edges
	out, n = [], len(outline)
	for i, p in enumerate(outline):
		for q in (outline[i - 1], outline[(i + 1) % n]):
			out.append(p + (q - p).normalized() * min(cut, 0.4 * (q - p).length))
	return out


def leaf(outline, near, far, roll):
	# A closed prism like slab()'s, between `near` and `far` inches across the
	# plane through the axis at `roll` rather than centred on it
	n = len(outline)
	vertices = [at(s, c, r, roll) for c in (near, far) for s, r in outline]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def release(latch, radius):
	# The wing group's latch: on the 500 and 1,000 lb a plate screwed to the
	# tube and the bullet of its body on it; on the 2,000 lb a slot in a frame
	# flush with the skin
	roll, front, back = latch["roll"], latch["front"], latch["back"]
	run, half = back - front, latch["width"] / 2
	pieces = []
	if "frame" in latch:
		edge = latch["frame"]
		turn = math.degrees(half / radius(front))
		inside = math.degrees((half - edge) / radius(front))
		pieces.append(sheet([(front, roll - turn, 0.1), (back, roll - turn, 0.1), (back, roll + turn, 0.1), (front, roll + turn, 0.1)], [[(front + edge, roll - inside, 0.08), (back - edge, roll - inside, 0.08), (back - edge, roll + inside, 0.08), (front + edge, roll + inside, 0.08)]], -0.02, latch["height"] + 0.02, radius) + ("fin",))
		pieces.append(patch(front + edge, back - edge, -0.02, 0.04, (roll - inside, roll + inside), radius) + ("collar",))
		heads = [(front + run * share, side * (half + 0.3)) for share in (0.3, 0.74) for side in (-1, 1)]
		top = radius(front)
	else:
		base = latch["plate"]
		top = radius(front) + base["height"]
		pieces.append(pad(rounded(front + base["inset"], back + 0.05, -base["width"] / 2, base["width"] / 2, 0.2, 2), radius(back) - 0.4, top, roll) + ("fin",))
		sections = []
		for share, size in ((0.0, 0.12), (0.06, 0.45), (0.16, 0.8), (0.3, 1.0), (0.94, 1.0), (1.0, 0.85)):
			w, h = half * size, latch["height"] * (0.35 + 0.65 * size)
			sections.append([at(front + run * share, across * w, top - 0.3 if up < 0 else top + h * up, roll) for across, up in ((-1, -1), (1, -1), (1, 0.55), (0.6, 1.0), (-0.6, 1.0), (-1, 0.55))])
		pieces.append(swept(sections) + ("fin",))
		heads = [(front + run * share, side * (half + base["width"] / 2) / 2) for share in (0.32, 0.86) for side in (-1, 1)]
	for s, across in heads:
		pieces.append(stud(at(s, across, top, roll), outward(roll), 0.16, 0.06, 8) + ("metal",))
	return pieces


def arm(spec, roll, wide, lead):
	# One arm of the wing group (layout.fin.arms): lofted out from its root in
	# plan sections, from its sharp leading edge (`lead`, a station by reach)
	# through its nose to its housing and the skins that draw in behind the
	# joint (`wide`, half its thickness by station and reach); its lips
	# rounded over into the slot the wing folds in, which opens in a
	# round-ended notch and steps wider behind it. Behind its skins, where
	# the group has one, the cap of its aft casting: a wedge drawn in to a
	# ridge, its corners round
	arms, slot, joint = spec["arms"], spec["slot"], spec["joint"]["station"]
	reach, inner, cap = arms["reach"], slot["inner"], arms.get("cap")
	end = slot["back"] if cap else arms["back"]
	close = end - slot["wall"]
	knots = [s for s, _ in arms["half"] if joint < s < end]
	run = [arms["full"], joint - 0.04, joint] + knots + [end]
	shares = (0.0, 0.02, 0.08, 0.19, 0.34, 0.5, 0.66, (slot["step"] + 0.04 - lead(reach)) / (arms["full"] - lead(reach)))   # abreast of the notch's points and its step, or the lips' faces fold over

	def ring(sides):
		# one plan section from its points along one side, the first on the middle
		return [(s, c) for s, c in sides] + [(s, -c) for s, c in reversed(sides[1:])]

	def outer(r, draw=0.0):
		tip = lead(r)
		places = [tip + (arms["full"] - tip) * k for k in shares] + run
		return ring([(places[0], 0.0)] + [(s, max(wide(s, r) - draw, 0.4 * wide(s, r))) for s in places[1:]])
	notch, step = slot["notch"], slot["step"]
	gap = monotone(slot["half"])
	round_ = [(slot["front"] + notch * (1 - math.cos(math.radians(a))), notch * math.sin(math.radians(a))) for a in (0, 20, 40, 60, 90)]
	ahead = round_ + [(step - 0.3, notch), (step, notch), (step + 0.04, gap(step))]
	hole = [(p[0], p[1]) for p in ahead] + [(min(s, close), gap(s)) for s in run]
	wall = ring(hole)
	lip = ring([(s - (0.04 if k == 0 else 0.0), c + (0.05 if k else 0.0)) for k, (s, c) in enumerate(hole)])
	levels = sorted({arms["root"], reach - 0.1, *(r for _, r in arms["front"] if arms["root"] < r < reach - 0.15), *np.linspace(arms["root"], reach - 0.1, 7)[1:-1].tolist()})
	loops = [[at(s, c, r, roll) for s, c in outer(r)] for r in levels]
	loops.append([at(s, c, reach, roll) for s, c in outer(reach, 0.07)])
	loops += [[at(s, c, r, roll) for s, c in section] for section, r in ((lip, reach), (wall, reach - 0.1), (wall, inner))]
	pieces = [swept(loops) + ("fin",)]
	if cap:
		back, low, sections = arms["back"], spec["bore"]["radius"] + 0.03, []

		def turned_in(s, corner):   # how far a round corner at the ridge has drawn in by `s`
			k = min(max((s - (back - corner)) / corner, 0.0), 1.0)
			return corner * (1 - math.sqrt(1 - k * k))
		for u in (0.0, 0.12, 0.28, 0.45, 0.62, 0.78, 0.9, 0.97, 1.0):
			s = end + (back - end) * u
			top, foot = reach - 0.02 - turned_in(s, cap["corner"]), low + turned_in(s, cap["foot"])
			half = [(r, max((wide(end, r) - cap["step"]) * (1 - u * u), cap["ridge"])) for r in [foot + (top - 0.08 - foot) * k / 5 for k in range(6)]]
			half.append((top, half[-1][1] * 0.8))
			sections.append([at(s, c, r, roll) for r, c in half] + [at(s, -c, r, roll) for r, c in reversed(half)])
		pieces.append(swept(sections) + ("fin",))
	return pieces


def blade(outline, thickness, edge, bevel, roll):
	# A folded wing: a flat plate `thickness` through, its edges ground down
	# to `edge` over the last `bevel` inches
	middle = Vector((sum(p[0] for p in outline) / len(outline), sum(p[1] for p in outline) / len(outline)))
	inside = [Vector(p) + (middle - Vector(p)).normalized() * bevel for p in outline]
	loops = [(inside, -thickness / 2), (outline, -edge / 2), (outline, edge / 2), (inside, thickness / 2)]
	vertices, faces = swept([[at(p[0], c, p[1], roll) for p in loop] for loop, c in loops])
	return vertices, Ground(faces)


def closed(spec, radius, wide):
	# The flat plate that shuts the 2,000 lb wing group's aft end (layout.fin.
	# plate): a ring round the bore and an arm behind each of the group's, cut
	# from one sheet a little inside their skins, its corners round as their
	# blends are; in two halves that meet at a joint, two rivets beside it at
	# each end
	arms, plate_, bend, end = spec["arms"], spec["plate"], spec["blend"], spec["arms"]["back"]
	ring, tip = radius(end) - plate_["inset"], plate_["tip"]
	half = lambda r: wide(end, r) - plate_["inset"]
	out = ring + bend * 0.5
	for _ in range(6):   # where the round meets the arm's leaning side
		out = math.sqrt((ring + bend) ** 2 - (half(out) + bend) ** 2)
	middle = Vector((out, half(out) + bend))   # the round's centre: (off the axis along the arm, across it)
	first, last = math.radians(-90), math.atan2(-middle.y, -middle.x) % (2 * math.pi) - 2 * math.pi
	side = [(tip, 0.0), (tip, half(tip) * 0.5), (tip, half(tip))] + [(r, half(r)) for r in np.linspace(tip, out, 5)[1:-1]]
	side += [tuple(middle + bend * Vector((math.cos(a), math.sin(a)))) for a in np.linspace(first, last, 7)]
	edge = [(math.degrees(math.atan2(c, r)), math.hypot(r, c)) for r, c in side]   # (roll off the arm, reach)
	edge += [(a, ring) for a in np.linspace(edge[-1][0], 45.0, 4)[1:]]
	border = sorted((roll % 360, reach) for arm_ in arms["rolls"] for a, reach in edge for roll in ({arm_ + a, arm_ - a} if a < 45 else {arm_ + a}))
	rolls, reaches = [b[0] for b in border], [b[1] for b in border]
	pieces, gap = [], math.degrees(plate_["gap"] / 2 / ring)
	for start in (plate_["joint"], plate_["joint"] + 180):
		low, high = start + gap, start + 180 - gap
		inside = [((roll - low) % 360 + low, reach) for roll, reach in border if 0.05 < (roll - low) % 360 < high - low - 0.05]
		ends = [(a, float(np.interp(a % 360, rolls, reaches, period=360))) for a in (low, high)]
		run = [ends[0], *sorted(inside), ends[1]]
		back, front = end + plate_["proud"], end - 0.2
		pieces.append(swept([[point(s, r, roll) for s, r in ((front, spec["bore"]["radius"]), (front, reach), (back, reach), (back, spec["bore"]["radius"]))] for roll, reach in run]) + ("fin",))
	for roll in plate_["rivets"]["rolls"]:
		for r in plate_["rivets"]["reach"]:
			pieces.append(stud(point(end + plate_["proud"], r, roll), Vector((-1, 0, 0)), plate_["rivets"]["radius"], 0.03, 8) + ("strap",))
	return pieces


def wings():
	# The Paveway's wing group (layout.fin): on the fin node its tube from the
	# collar over the case's end to its open aft end; its four arms (arm()),
	# each with an embossed rib and a pivot's cover on both faces; the screws
	# along the joint round it and the painted rivets at its aft end, the
	# latch, its bracket and the door on the left, and on top the two screws
	# ahead of a lap. Each wing is its own node, folded in its arm's slot,
	# turning about its pivot on the "open" drive until the wings' tips stand
	# the cited span apart
	spec = LAYOUT["fin"]
	tube, bore, arms, slot, wing, latch = (spec[k] for k in ("tube", "bore", "arms", "slot", "wing", "latch"))
	radius = monotone(tube)
	joint = spec["joint"]
	rings = [(s, radius(s)) for s in stations(tube, [joint["station"]], step=2.0)]
	end, hollow = tube[-1][0], bore["radius"]
	if "plate" in spec:   # its end and its inside lie under the plate that shuts the group's end
		end, hollow = end - 0.04, hollow + 0.06
	else:   # it stands out of the arms' ends round it, a face of its own
		end += 0.04
	rings[-1] = (end, radius(end))
	# its bore's wall parted where the lining begins: only the lip shows, too
	# little of a wall in one piece for it to be kept
	rings += [(end, hollow), (end - bore["lip"] - 0.05, hollow), (end - bore["depth"], hollow), (end - bore["depth"], 0.0)]
	fixed = [revolved(rings) + ("fin",)]
	# no light reaches past its lip: a dark lining, as every photo of one shows it
	lip, floor, wall = end - bore["lip"], end - bore["depth"], bore["radius"]
	fixed.append(revolved([(floor - 0.03, 0.0), (floor - 0.03, wall + 0.05), (lip, wall + 0.05), (lip, wall - 0.03), (floor + 0.03, wall - 0.03), (floor + 0.03, 0.0)]) + ("collar",))
	nose, tips, lean = [tuple(p) for p in arms["front"]], monotone(arms["half"]), monotone(arms["lean"])   # the arm's front from its root out to its tip

	def lead(r):
		return float(np.interp(r, [p[1] for p in nose], [p[0] for p in nose]))

	def wide(s, r):
		# half an arm's thickness: its tip's, leaning out toward its root, and
		# ahead of its full thickness an ogive from its leading edge
		share = min(max((s - lead(r)) / arms["nose"], 0.0), 1.0)
		return (tips(s) + lean(s) * (arms["reach"] - r)) * max(share, 1e-4) ** 0.6
	pivot, cover, rib = wing["pivot"], spec["cover"], spec["rib"]
	for roll in arms["rolls"]:
		fixed += arm(spec, roll, wide, lead)
		for side in (-1, 1):
			normal = turning(roll) * side
			fixed.append(stud(at(cover["station"], side * (wide(cover["station"], cover["radius"]) - 0.02), cover["radius"], roll), normal, cover["size"], cover["height"] + 0.02, 20) + ("strap",))
			# the skin's blend from the tube into the arm's face
			bend, blend = spec["blend"], []
			for s in stations([[k, 0] for k in (tube[0][0] + 0.05, tube[-1][0] - 0.06)], [*(tube[0][0] + (arms["full"] - tube[0][0]) * k for k in (0.25, 0.5, 0.75, 1.0)), joint["station"], *(k for k, _ in arms["half"] if tube[0][0] + 0.05 < k < tube[-1][0] - 0.06)], step=30.0):
				r = radius(s) - 0.02
				u0 = r + bend * 0.5
				for _ in range(3):   # the arm leans: its thickness is taken where the round meets it
					thick = wide(s, u0)
					u0 = math.sqrt((r + bend) ** 2 - (thick + bend) ** 2)
				c0 = side * (thick + bend)   # the round's centre, touching both
				a0, a1 = math.atan2(-u0, -c0), (math.pi if side > 0 else 0.0)
				a0 = a0 + 2 * math.pi if side > 0 and a0 < 0 else a0
				blend.append([at(s, c0 + bend * math.cos(a0 + (a1 - a0) * k / 4), u0 + bend * math.sin(a0 + (a1 - a0) * k / 4), roll) for k in range(5)] + [at(s, side * (thick - 0.03), u0 + 0.12, roll), at(s, side * (thick - 0.15), u0, roll), at(s, side * (thick - 0.15), r * 0.9, roll)])
			fixed.append(swept(blend) + ("fin",))
			# the rib pressed out of the arm's skin: its foot on the face, its
			# sides leaning in (the inner, the outer and its ends' each their
			# own way), and its flat crest, level while the face draws in,
			# rounded where they meet
			ends, under, over = rib["ends"], *rib["slopes"]
			loops = []
			for share, draw in ((0.0, 0.0), (0.12, 0.2), (0.85, 0.8), (1.0, 1.1)):
				low, high = rib["low"] + draw * under, rib["high"] - draw * over
				corner = min(max(rib["corner"] - draw * under, 0.08), 0.46 * (high - low))   # never past the crest's middle
				outline = []   # its long sides follow the face as it draws in: a point every two inches or so
				around_ = rounded(rib["front"] + draw * ends, rib["back"] - draw * ends, low, high, corner, 3)
				for (s, r), (s1, r1) in zip(around_, around_[1:] + around_[:1]):
					n = 9 if abs(s1 - s) > 4 else 1   # as many on every loop
					outline += [(s + (s1 - s) * k / n, r + (r1 - r) * k / n) for k in range(n)]
				loops.append([at(s, side * (wide(s, r) - 0.03 + (rib["crest"] - wide(s, r) + 0.03) * share), r, roll) for s, r in outline])
			fixed.append(swept(loops) + ("fin",))
			for s, r, finish in [(joint["rows"][0], r, "strap") for r in joint["arms"]] + [(s, r, "fin") for s, r in joint["aft"]]:
				fixed.append(stud(at(s, side * wide(s, r), r, roll), normal, joint["radius"], joint["height"], 6) + (finish,))
	if "plate" in spec:
		fixed += closed(spec, radius, wide)
	for s, finish in zip(joint["rows"], ("strap", "fin"), strict=True):   # bare screws at the joint, rivets painted over aft
		for quarter in (0, 90, 180, 270):
			for turn in joint["tube"]:
				roll = quarter + turn
				fixed.append(stud(point(s, radius(s), roll), outward(roll), joint["radius"], joint["height"], 6) + (finish,))
	for screw in spec.get("screws", []):   # larger ones, each on its raised washer
		for roll in screw["rolls"]:
			foot = point(screw["station"], radius(screw["station"]), roll)
			fixed.append(stud(foot, outward(roll), screw["washer"], screw["height"], 14) + ("fin",))
			fixed.append(stud(foot + outward(roll) * screw["height"] * INCH, outward(roll), screw["radius"], 0.07, 10) + ("strap",))
	bolts = spec["bolts"]
	for quarter in (0, 90, 180, 270):   # the bolts that clamp its front end to the case, each in its washer
		for turn in bolts["turns"]:
			roll = quarter + turn
			fixed.append(stud(point(bolts["station"], radius(bolts["station"]), roll), outward(roll), bolts["radius"], 0.05, 12) + ("collar",))
			fixed.append(stud(point(bolts["station"], radius(bolts["station"]) + 0.05, roll), outward(roll), bolts["radius"] * 0.6, 0.04, 8) + ("strap",))
	fixed += release(latch, radius)
	for clamp in spec["clamps"]:   # small blocks standing on its skin, a step down aft
		foot, half, front = radius(clamp["station"]), clamp["width"] / 2, clamp["station"] - clamp["length"] / 2
		for lift, long, draw in ((0.12, 1.0, 0.0), (clamp["height"], clamp["share"], 0.03)):   # the block's faces a hair inside its foot's
			fixed.append(box([at(s, c_, r, clamp["roll"]) for s in (front + draw, front + clamp["length"] * long - draw) for c_, r in ((draw - half, foot - 0.3 + draw), (half - draw, foot - 0.3 + draw), (half - draw, foot + lift), (draw - half, foot + lift))]) + ("fin",))
	door, skin = spec["door"], radius
	if "panel" in spec:   # the raised cover the door is in, on the large groups
		panel = spec["panel"]
		low, high = panel["rolls"]
		fixed.append(sheet([(panel["front"], low, 0.3), (panel["back"], low, 0.6), (panel["back"], high, 0.6), (panel["front"], high, 0.3)], [], -0.1, panel["height"] + 0.1, radius) + ("fin",))
		skin = lambda s: radius(s) + panel["height"]
	fixed.append(sheet([(door["front"], door["rolls"][0]), (door["back"], door["rolls"][0]), (door["back"], door["rolls"][1]), (door["front"], door["rolls"][1])], [], -0.02, door["height"] + 0.02, skin, 0.12) + ("fin",))
	mark = spec.get("mark")
	if mark:   # the coloured patch that tells its bomb, on one arm's rib or on the face under it
		face = (lambda s, r: wide(s, r) - 0.005) if mark["high"] <= rib["low"] else (lambda s, r: rib["crest"] - 0.01)
		outline = [at(s, mark["side"] * face(s, r), r, mark["roll"]) for s, r in ((mark["front"], mark["low"]), (mark["back"], mark["low"]), (mark["back"], mark["high"]), (mark["front"], mark["high"]))]
		fixed.append(plate(outline, None, turning(mark["roll"]) * mark["side"], 0.02) + ("decal",))
	node("fin", fixed)
	# each wing's outline in its arm's plane, flush with the slot's lips at
	# its front and standing out of them aft, its corners cut
	middle = pivot["radius"]
	outline = [Vector(p) for p in ((pivot["station"] - wing["nose"], wing["inner"]), (wing["back"], wing["inner"]), (wing["back"], wing["outer"] - 0.6), (wing["back"] - 0.8, wing["outer"]), (pivot["station"] + wing["sweep"], wing["front"]), (pivot["station"] - wing["nose"], middle + 0.4))]
	outline = [tuple(p) for p in chamfered(outline, wing["corner"])]
	span = value(SPEC["unfolded"]) / 2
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
			low, high = (mid, high) if reach_at(sign * mid) < span else (low, mid)
		node(f"wing_{i}", [blade(outline, wing["thickness"], wing["edge"], wing["bevel"], roll) + ("fin",)], origin=hinge)
		JOINTS[f"wing_{i}"] = {"motion": "rotate", "axis": exported(axis * sign), "drive": "open", "keys": [[0, 0], [1, round((low + high) / 2, 5)]]}


def bordered(loop, corner, radius):
	# A closed loop of (station, roll[, corner]) as points on a skin unrolled
	# at `radius` inches (station, inches round it), each corner rounded by
	# its own radius or `corner`, no more than its two edges have room for
	flat = [Vector((p[0], math.radians(p[1]) * radius)) for p in loop]
	out, n = [], len(flat)
	for i, p in enumerate(flat):
		r = loop[i][2] if len(loop[i]) > 2 else corner
		back, on = flat[i - 1] - p, flat[(i + 1) % n] - p
		turn = back.angle(on)
		if r <= 0 or turn > math.pi - 0.05:
			out.append(p)
			continue
		cut = min(r / math.tan(turn / 2), 0.499 * back.length, 0.499 * on.length)
		r = cut * math.tan(turn / 2)
		centre = p + (back.normalized() + on.normalized()).normalized() * (r / math.sin(turn / 2))
		a, b = p + back.normalized() * cut - centre, p + on.normalized() * cut - centre
		sweep = a.angle_signed(b)
		steps = max(1, round(abs(sweep) / min(math.radians(30), 0.4 / r)))   # a wide one's finer
		for k in range(steps + 1):
			t = -sweep * k / steps
			out.append(centre + Vector((a.x * math.cos(t) - a.y * math.sin(t), a.x * math.sin(t) + a.y * math.cos(t))))
	return out


def within(p, loop):
	# whether a point lies inside a closed loop (both plane)
	odd = False
	for a, b in zip(loop, loop[1:] + loop[:1]):
		if (a.y > p.y) != (b.y > p.y) and p.x < a.x + (p.y - a.y) / (b.y - a.y) * (b.x - a.x):
			odd = not odd
	return odd


def sheet(outline, holes, lift, thickness, skin=None, corner=0.0, step=6.0):
	# A curved plate laid `lift` inches off a skin (the case's, or `skin`, a
	# radius by station) and `thickness` thick: its outline and the holes
	# through it closed loops of (station, roll[, corner inches]). Cut into
	# triangles along the case's own meridians and every `step` inches, so it
	# bends as the case does; a hole that runs past the outline notches it
	skin = skin or RADIUS_AT
	stations_, rolls = [p[0] for p in outline], [p[1] for p in outline]
	radius = skin((min(stations_) + max(stations_)) / 2) + lift
	loops = [bordered(loop, corner, radius) for loop in [outline] + holes]
	vertices, edges = [], []
	for loop in loops:
		base = len(vertices)
		vertices += loop
		edges += [(base + i, base + (i + 1) % len(loop)) for i in range(len(loop))]
	low, high = min(p.x for p in loops[0]), max(p.x for p in loops[0])
	left, right = min(p.y for p in loops[0]), max(p.y for p in loops[0])
	facet = 360 / SIDES
	for k in range(math.floor(min(rolls) / facet) + 1, math.ceil(max(rolls) / facet)):
		y = math.radians(k * facet) * radius
		if min(y - left, right - y) > 0.05:
			edges.append((len(vertices), len(vertices) + 1))
			vertices += [Vector((low - 0.5, y)), Vector((high + 0.5, y))]
	rows = max(1, math.ceil((high - low) / step))
	for k in range(1, rows):
		x = low + (high - low) * k / rows
		edges.append((len(vertices), len(vertices) + 1))
		vertices += [Vector((x, left - 0.5)), Vector((x, right + 0.5))]
	made, _, triangles = mathutils.geometry.delaunay_2d_cdt(vertices, edges, [], 0, 1e-3)[:3]
	kept = []
	for t in triangles:
		middle = sum((made[i] for i in t), Vector((0, 0))) / len(t)
		if within(middle, loops[0]) and not any(within(middle, h) for h in loops[1:]):
			kept.append(tuple(t))
	used = {v: i for i, v in enumerate(sorted({v for t in kept for v in t}))}
	n = len(used)
	place = lambda p, r: point(p.x, skin(p.x) + r, math.degrees(p.y / radius))
	points = [place(made[v], r) for r in (lift, lift + thickness) for v in used]
	faces, sides = [], {}
	for t in kept:
		t = tuple(used[v] for v in t)
		faces += [t, tuple(n + v for v in reversed(t))]
		for a, b in zip(t, t[1:] + t[:1]):
			sides[(a, b)] = True
	faces += [(b, a, n + a, n + b) for a, b in sides if (b, a) not in sides]
	return points, faces


def patch(front, back, lift, thickness, rolls, skin=None):
	# A plain rectangle of sheet() from station to station and roll to roll
	return sheet([(front, rolls[0]), (back, rolls[0]), (back, rolls[1]), (front, rolls[1])], [], lift, thickness, skin)


def stud(centre, direction, radius, height, sides=8, foot=0.04):
	# A rivet's or a screw's round head `height` inches proud of `centre`,
	# drawn in at its top, its foot sunk `foot` under the skin: further than
	# the skin falls away beneath its edge
	axis = direction.normalized()
	side = axis.orthogonal().normalized()
	other = axis.cross(side)
	ring = [side * math.cos(2 * math.pi * i / sides) + other * math.sin(2 * math.pi * i / sides) for i in range(sides)]
	return swept([[centre + (axis * z + v * r) * INCH for v in ring] for z, r in ((-foot, radius), (height * 0.35, radius), (height, radius * 0.55))])


def tongue(front, back, low, high, corner, steps=4):
	# A plate's outline from a fin's root, square there and round at its two
	# outer corners, in (station, inches off the axis)
	out = [(front, low), (back, low)]
	for middle, start in ((back - corner, 0), (front + corner, 90)):
		for k in range(steps + 1):
			a = math.radians(start + 90 * k / steps)
			out.append((middle + corner * math.cos(a), high - corner + corner * math.sin(a)))
	return out


def ridge(profile, under, roll=0.0, corner=0.25, sink=0.08):
	# A closed cover standing on a skin along the bomb at `roll`: (station,
	# inches across, inches high) sections, its top edges cut back `corner`,
	# its foot `sink` inches under the skin
	sections = []
	for s, width, high in profile:
		w, r = width / 2, under(s)
		c = min(corner, w * 0.6, high * 0.6)
		skirt = lambda x: math.sqrt(max(r * r - x * x, 0.0))
		sections.append([at(s, x, y, roll) for x, y in ((-w, skirt(w) - sink), (w, skirt(w) - sink), (w, skirt(w) + max(high - c, 0.02)), (w - c, r + high), (c - w, r + high), (-w, skirt(w) + max(high - c, 0.02)))])
	return swept(sections)


def around(loop, middle=0):
	# A loop given on the bomb's right carried over to its left: about the
	# top (`middle` 0) or the bottom (180)
	return [(p[0], 2 * middle - p[1], *p[2:]) for p in reversed(loop)]


def strakes():
	# A guided kit's strakes: on the 1,000 and 2,000 lb bombs panels() round
	# the case's middle; on the 500 lb two saddles round the nose, given for
	# the bomb's right and mirrored: the upper one's lower edges bent out into
	# the strakes, the lower one's tongues hooked up through it beside them;
	# and a steel strap round both at each end, held by tabs of the lower one
	# and drawn tight by the T-bolt across its ends on top
	spec = LAYOUT["strakes"]
	if "panel" in spec:
		return panels(spec)
	thick = spec["thickness"]
	top = lambda s: RADIUS_AT(s) + spec["lift"] + thick
	pieces = []
	for saddle in spec["saddles"]:
		middle = saddle["middle"]
		edge = [tuple(p) for p in saddle["edge"]]
		holes = [[tuple(p) for p in w] + around([tuple(p) for p in w], middle) for w in saddle["windows"]]
		for hole in saddle["holes"]:
			hole = [tuple(p) for p in hole]
			holes += [hole, around(hole, middle)]
		pieces.append(sheet(edge + around(edge, middle), holes, spec["lift"], thick, step=3.0) + ("fin",))
	k, tongue, straps, tab = spec["strakes"], spec["tongue"], spec["straps"], spec["tabs"]
	for side in (1, -1):
		outer = [(s, top(s) - 0.01 + h) for s, h in k["outline"]]
		inner = [(s, top(s) - thick / 2) for s in np.linspace(k["outline"][-1][0], k["outline"][0][0], 7)]
		pieces.append(slab(outer + inner, k["thickness"], side * k["roll"]) + ("fin",))
		# the tongue's curl, round the bomb from its root to its lip
		sections = []
		for s in np.linspace(tongue["front"], tongue["back"], 4):
			foot = RADIUS_AT(s) + spec["lift"] - 0.015   # its root under its saddle's sheet
			sections.append([point(s, foot + h, side * roll) for roll, h in tongue["curl"]] + [point(s, foot + h + thick, side * roll) for roll, h in reversed(tongue["curl"])])
		pieces.append(swept(sections) + ("fin",))
		for s in straps["stations"]:
			front, back = s + tab["reach"][0], s + tab["reach"][1]
			pieces.append(patch(front, back, spec["lift"] + thick + straps["thickness"], thick, sorted(side * r for r in tab["rolls"])) + ("fin",))
	for s in straps["stations"]:
		a, c = s - straps["width"] / 2, s + straps["width"] / 2
		r = max(top(a), top(c))
		if "laser" in LAYOUT:
			pieces.append(belt(s, r, 0.02, straps) + ("strap",))   # over the laser kit's cable cover too
		else:
			pieces.append(swept_ring([(a, r - 0.02), (a, r + straps["thickness"]), (c, r + straps["thickness"]), (c, r - 0.02)]) + ("strap",))
		pieces += tightener(s, r + straps["thickness"], spec["bolt"])
	return pieces


def swept_ring(section):
	# A closed ring round the axis: its section's (station, radius) corners
	# carried round it
	n = len(section)
	rolls = [360 * k / SIDES for k in range(SIDES)]
	vertices = [point(s, r, roll) for roll in rolls for s, r in section]
	return vertices, [(k * n + i, k * n + (i + 1) % n, (k + 1) % SIDES * n + (i + 1) % n, (k + 1) % SIDES * n + i) for k in range(SIDES) for i in range(n)]


def tightener(s, r, bolt):
	# The T-bolt across a strap's ends on the bomb's top: a trunnion in each
	# end's loop, the loop's ears down to the strap, and the bolt through both,
	# its thread run on past the one on the right
	across, up = bolt["across"], math.sqrt(r * r - bolt["across"] ** 2) + bolt["up"]
	half = bolt["length"] / 2
	along = local(1, 0, 0) - local(0, 0, 0)
	pieces = []
	for side in (1, -1):
		pieces.append(peg(local(s - half, side * across, up), along, bolt["trunnion"], bolt["length"], 12) + ("strap",))
		foot = math.sqrt(r * r - (across + 0.9) ** 2)
		for end in (-0.24, 0.24):
			ear = [(side * across, up + bolt["trunnion"] * 0.9), (side * (across - bolt["trunnion"] * 0.9), up), (side * (across + 0.75), foot - 0.02), (side * (across + 1.0), foot - 0.02)]
			pieces.append(swept([[local(s + end + d, x, y) for x, y in ear] for d in (-0.05, 0.05)]) + ("strap",))
	start, end = -across - bolt["trunnion"] - 0.12, across + bolt["trunnion"] + bolt["thread"]
	pieces.append(peg(local(s, start, up), local(0, 1, 0) - local(0, 0, 0), bolt["radius"], end - start, 10) + ("strap",))
	return pieces


def panels(spec):
	# The strake kit of the 1,000 and 2,000 lb bombs: a panel either side of
	# the case with its windows and slots, its upper and lower edges bent out
	# square into the strakes; the sheet over the top between them, cut for
	# the lugs, the switch and the rack's sway braces; and under the belly the
	# straps that join the panels' lower edges, each with its latch up the
	# panel's side. Everything is given for the bomb's right and mirrored
	panel, cover = spec["panel"], spec["cover"]
	top = lambda s: RADIUS_AT(s) + panel["lift"] + panel["thickness"]
	pieces = []
	for side in (1, -1):
		carry = (lambda loop: [tuple(p) for p in loop]) if side > 0 else (lambda loop: around(loop))
		pieces.append(sheet(carry(panel["outline"]), [carry(h) for h in panel["holes"]], panel["lift"], panel["thickness"]) + ("fin",))
		for strake in spec["strakes"]:
			# its edge follows the case: long runs of it take a point every few inches
			line, run = [tuple(p) for p in strake["outline"]], []
			for (s, h), (t, g) in zip(line, line[1:]):
				n = max(1, math.ceil(abs(t - s) / 4))
				run += [(s + (t - s) * k / n, h + (g - h) * k / n) for k in range(n)]
			outer = [(s, top(s) - 0.02 + h) for s, h in run + line[-1:]]
			first, last = strake["outline"][0][0], strake["outline"][-1][0]
			inner = [(s, top(s) - panel["thickness"] * 2 / 3) for s in np.linspace(last, first, 25)]   # inside the sheets it is bent from, under the catches' feet
			pieces.append(slab(outer + inner, panel["thickness"], side * strake["roll"]) + ("fin",))
		for lip in spec.get("lips", []):
			# the rolled edge over a slot
			run = [local(s, 0, 0) + outward(side * lip["roll"]) * (top(s) + 0.05) * INCH for s in lip["stations"]]
			pieces.append(peg(run[0], run[1] - run[0], lip["radius"], (run[1] - run[0]).length / INCH, 8) + ("fin",))
		latch = spec["latches"]
		for s in latch["stations"]:
			w = latch["width"] / 2
			a, b = latch["rolls"]
			lift = panel["lift"] + panel["thickness"] - 0.01
			pieces.append(patch(s - w, s + w, lift, latch["thickness"] + 0.01, sorted((side * a, side * b))) + ("strap",))
			for share in latch["bolts"]:
				roll = side * (a + (b - a) * share)
				pieces.append(stud(point(s, top(s) + latch["thickness"], roll), outward(roll), 0.13, 0.08, 6) + ("metal",))
			catch = latch["catch"]
			outline = rounded(s - catch["length"] / 2, s + catch["length"] / 2, -catch["width"] / 2, catch["width"] / 2, 0.08, 1)
			pieces.append(pad(outline, top(s) - 0.02, top(s) + catch["height"], side * catch["roll"]) + ("cap",))
	holes = [[tuple(p) for p in h] for h in cover["holes"]]
	holes += [around(h) for h in holes]
	for window in cover.get("windows", []):   # one across the top, given to its right
		window = [tuple(p) for p in window]
		holes.append(window + around(window))
	for s, r in cover["wells"]:
		turn = math.degrees(r / RADIUS_AT(s))
		holes.append([(s - r, -turn, r), (s + r, -turn, r), (s + r, turn, r), (s - r, turn, r)])   # a circle
	half = [tuple(p) for p in cover["outline"]]
	pieces.append(sheet(half + around(half), holes, cover["lift"], cover["thickness"]) + ("fin",))
	belly = spec["belly"]
	for s in spec["latches"]["stations"]:
		pieces.append(patch(s - belly["width"] / 2, s + belly["width"] / 2, belly["lift"], belly["thickness"], (belly["roll"], 360 - belly["roll"])) + ("strap",))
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


def stamped(rows, skin):
	# A sheet cover run round the body over a skin (a radius by station), its
	# edges rounded down to it: rows of (roll, front, back, height), a smooth
	# line through each
	rolls = [r[0] for r in rows]
	way = 1 if rolls[-1] > rolls[0] else -1
	front, back, high = (monotone(sorted((r[0], r[k]) for r in rows)) for k in (1, 2, 3))
	between = sorted({*rolls, *np.arange(min(rolls), max(rolls), 3.0).tolist()})[::way]
	places = np.sin(np.linspace(-math.pi / 2, math.pi / 2, 13))   # closer where it turns down

	def section(roll):
		middle, half = (front(roll) + back(roll)) / 2, (back(roll) - front(roll)) / 2
		foot = [point(s, skin(s) - 0.04, roll) for s in (middle + c * half for c in places)]
		face = [point(s, skin(s) + high(roll) * (1 - abs(c) ** 6 * 0.75), roll) for c, s in ((c, middle + c * half * 0.97) for c in places)]
		return foot + face[::-1]
	return swept([section(roll) for roll in between])


def laser():
	# The laser JDAM's guidance set (layout.laser) in place of the DSU-33: its
	# steel ring ahead of the strake kit; the seeker's black body, a pocket
	# sunk in its rim at each of its rolls and its numbered pins standing on
	# it, tapering to the neck the dome springs from, the window flat across
	# the dome's tip between two screws; the cable's cover along the belly, from under the
	# seeker over the strake kit to the tail kit, where it widens over the
	# kit's edge, and on up the left side to a box over the kit's door; and
	# the straps that hold it round the body, over the cover, each with its
	# latch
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
		return [at(s, c, y - 0.04, 180) for c, y in skin] + [at(s, c, y, 180) for c, y in reversed(face)]
	pieces.append(swept([section(s) for s in stations(cover["width"], [k[0] for k in cover["height"]] + [0.0, LAYOUT["end"]] + [cover["foot"]["station"] - 2.4 + 0.2 * k for k in range(9)], 1.0)]) + ("fin",))
	foot = cover["foot"]
	for roll in (180 - foot["roll"], 180 + foot["roll"]):
		pieces.append(stud(point(foot["station"], kit(foot["station"]) + cover["sheet"]["thickness"], roll), outward(roll), foot["radius"], 0.08, 10) + ("metal",))
	# from its foot up the left side, and the box it ends in over the kit's door
	flat, box = cover["sheet"], cover["box"]
	pieces.append(sheet([tuple(p) for p in flat["outline"]], [], -0.01, flat["thickness"] + 0.01, kit, flat["corner"]) + ("fin",))
	pieces.append(stamped(cover["branch"], kit) + ("fin",))
	pieces.append(sheet([tuple(p) for p in box["plate"]], [], -0.01, box["lift"] + 0.01, kit) + ("fin",))
	pieces.append(stamped(box["rise"], kit) + ("fin",))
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


# How finely a finish is laid out, against the case's own texel, whose
# stencils and wear are read close: the kits' and fins' plain paint coarser, a
# bore's dark lining coarser still
DENSITY = {"fin": 0.55, "kit": 0.55, "collar": 0.3, **LAYOUT.get("density", {})}
# How finely the faces under a kit's lettering are, whatever their finish, and
# the inches between two runs of it cut out as one
LETTERED = 1.9
SPACING = 0.7
# Clear texels between two islands of the atlas, the least an island is across
# (any shape 2.2 texels wide holds some texel's middle, so gets paint: a
# sheet's edges would otherwise wear the paint between the islands), and how
# far each island's own edge is spread past it
GAP = 5
LEAST = 2.3
MARGIN = 8


def lettering():
	# Where the kits are lettered, over the plain paint DENSITY lays coarse: for
	# each run of it the node it is on, a place's station and reach across the
	# run, whether a face looks out under it, and its box (inches), boxes
	# within SPACING of each other taken as one
	def joined(boxes):
		boxes = [list(b) for b in boxes]
		k = 0
		while k < len(boxes):
			near = next((b for b in boxes[k + 1 :] if all(b[i] < boxes[k][i + 1] + SPACING and boxes[k][i] < b[i + 1] + SPACING for i in (0, 2))), None)
			if near is None:
				k += 1
				continue
			boxes.remove(near)
			boxes[k] = [min(boxes[k][0], near[0]), max(boxes[k][1], near[1]), min(boxes[k][2], near[2]), max(boxes[k][3], near[3])]
			k = 0
		return boxes
	station = lambda v: CG - v.x / INCH
	out = []
	fin = LAYOUT["fin"]
	cone = fin.get("cone") or fin.get("tail", {}).get("profile") or fin.get("tube")
	for name, spec, profile in [("fin", LAYOUT.get("tail"), cone)] + [("body", g, g["profile"]) for g in LAYOUT.get("groups", [])]:
		if not spec:
			continue
		stations, radii = zip(*profile)
		def faces(normal, corners, stations=stations, radii=radii):
			radial = Vector((0, sum(v.y for v in corners), sum(v.z for v in corners)))
			return radial.length > 0 and normal.dot(radial.normalized()) > 0.5 and all(abs(math.hypot(v.y, v.z) / INCH - np.interp(station(v), stations, radii)) < 0.1 for v in corners)
		for side, middle, way in (("left", 270, 1), ("right", 90, -1)):
			def place(v, middle=middle, way=way):
				roll = math.degrees(math.atan2(-v.y, v.z))
				return station(v), math.radians((roll - middle + 180) % 360 - 180) * way * math.hypot(v.y, v.z) / INCH
			marks = spec.get("stencils", []) + ([spec["label"]] if "label" in spec else [])
			out += [(name, place, faces, box) for box in joined([(*m["station"], *m["arc"]) for m in marks if side in m.get("sides", ("left", "right"))])]
	for roll in sorted({r for m in LAYOUT.get("plates", []) for r in m["rolls"]}):
		for side in (1, -1):
			def place(v, along=outward(roll)):
				return station(v), v.dot(along) / INCH
			def faces(normal, corners, across=turning(roll) * side):
				return normal.dot(across) > 0.8 and all(0 < v.dot(across) / INCH < 1.5 for v in corners)
			boxes = joined([(*m["station"], *m["reach"]) for m in LAYOUT["plates"] if roll in m["rolls"] and side in m.get("sides", (1, -1))])
			out += [(name, place, faces, box) for box in boxes for name in sorted(NODES) if name != "hung"]
	return out


def eased(v):
	# Splits each face a cut's new corner lies straight along an edge of, from
	# that corner to the one furthest off the edge: a triangle with a corner on
	# its side is a quad, which cut the other way leaves a triangle of no area
	for face in list(v.link_faces):
		corner = next(l for l in face.loops if l.vert is v)
		before, after = corner.link_loop_prev.vert, corner.link_loop_next.vert
		along = (after.co - before.co).normalized()
		off = lambda u: (u.co - v.co - along * (u.co - v.co).dot(along)).length
		if off(before) > 1e-6:
			continue
		others = [u for u in face.verts if u not in (v, before, after)]
		reach = max(off(u) for u in others)
		bmesh.utils.face_split(face, v, min((u for u in others if off(u) > 0.9 * reach), key=lambda u: (u.co - v.co).length))


def marked(o):
	# Which of a part's faces lie under lettering
	return [m.value for m in o.data.attributes["lettered"].data] if "lettered" in o.data.attributes else [0] * len(o.data.polygons)


def lettered():
	# Cuts the faces under each run of lettering across at its two ends, and
	# marks those between, for unwrap() to lay finer (LETTERED). Cut by station
	# alone: a cut along a round part would leave a corner in the middle of a
	# face, shaded flat where the skin turns
	for name, place, faces, (front, back, low, high) in lettering():
		o, origin = NODES[name], HINGES[name]
		if "lettered" not in o.data.attributes:
			o.data.attributes.new("lettered", "INT", "FACE")
		mesh = bmesh.new()
		mesh.from_mesh(o.data)
		def under():
			out = []
			for face in mesh.faces:
				corners = [v.co + origin for v in face.verts]
				if faces(face.normal, corners):
					stations, reaches = zip(*(place(v) for v in corners))
					if max(stations) > front + 0.01 and min(stations) < back - 0.01 and max(reaches) > low and min(reaches) < high:
						out.append(face)
			return out
		edges = {place(v.co + origin)[0] for face in under() for v in face.verts}
		# an edge standing just past an end serves for the cut
		front = max((s for s in edges if front - 0.4 < s <= front + 0.01), default=front)
		back = min((s for s in edges if back - 0.01 <= s < back + 0.4), default=back)
		cut = []
		for end in (front, back):
			some = under()
			made = bmesh.ops.bisect_plane(mesh, geom=some + list({e for f in some for e in f.edges}) + list({v for f in some for v in f.verts}), dist=1e-6, plane_co=point(end) - origin, plane_no=Vector((1, 0, 0)))
			cut += [v for v in made["geom_cut"] if isinstance(v, bmesh.types.BMVert)]
			mesh.normal_update()
		for v in cut:
			eased(v)
		mesh.normal_update()
		mark = mesh.faces.layers.int["lettered"]
		for face in under():
			face[mark] = 1
		mesh.to_mesh(o.data)
		mesh.free()


def flattened(parts):
	# A face the projection laid nearer edge-on than flat gets a patch of its
	# own, square to it and at the same scale: Blender puts some on a view
	# they lie along, which smears their paint or leaves them none
	share = lambda o, p: abs(sum(a.x * b.y - b.x * a.y for a, b in ((o[i - 1], o[i]) for i in range(len(o))))) / 2 / p.area
	laid = [(o, p, [o.data.uv_layers.active.data[i].uv.copy() for i in p.loop_indices]) for o in parts for p in o.data.polygons if p.area > 0]
	scale = math.sqrt(max(share(spots, p) for _, p, spots in laid if p.area > 0.02 * INCH ** 2))
	for o, p, spots in laid:
		if share(spots, p) > 0.4 * scale ** 2:
			continue
		places = [o.data.vertices[i].co for i in p.vertices]
		along = max((b - a for a, b in zip(places, places[1:] + places[:1])), key=lambda e: e.length).normalized()
		across = p.normal.cross(along)
		apart = Vector((p.index % 97, p.index % 89)) * 0.01   # no corner shared with a neighbour's patch
		for i, place in zip(p.loop_indices, places):
			o.data.uv_layers.active.data[i].uv = apart + Vector(((place - places[0]).dot(along), (place - places[0]).dot(across))) * scale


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
	flattened(parts)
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
			if abs(radius(max(stations)) - radius(min(stations))) > 1.7 * (max(stations) - min(stations)):
				continue   # and so does a rounded tip, nearer across the axis than along it
			# the piece its forward edge lies in, so a face across a piece's end stays in one island
			start = math.floor((min(stations) + 1e-6) / PIECE) * PIECE
			turn = math.degrees(math.atan2(-centre.y, centre.z)) % 360
			quarter = (math.floor(turn / 90) * 90 + 45) % 360
			for loop in face.loops:
				p = loop.vert.co
				r = math.hypot(p.y, p.z)
				roll = math.degrees(math.atan2(-p.y, p.z)) % 360 if r > 1e-6 else turn
				loop[uv].uv = ((CG - p.x / INCH - start) * INCH, math.radians((roll - quarter + 180) % 360 - 180) * max(r, 1e-6))   # on the face's own side of the seam
		mesh.to_mesh(o.data)
		mesh.free()
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.select_all(action="SELECT")
	bpy.ops.uv.average_islands_scale()
	bpy.ops.object.mode_set(mode="OBJECT")
	for o in parts:
		layer, marks = o.data.uv_layers.active.data, marked(o)
		for polygon in o.data.polygons:
			scale = LETTERED if marks[polygon.index] else DENSITY.get(o.data.materials[polygon.material_index].name, 1.0)
			if scale != 1.0:
				for i in polygon.loop_indices:
					layer[i].uv = layer[i].uv * scale
	packed(parts, size)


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
		for n in [n for n in nodes if n in temporary or n.name.startswith(("RGB", "Geometry", "Object Info"))]:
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


def bakes(parts, size, shut=lambda: None):
	# The atlas's UVs (unwrap()) and Cycles' bakes on them, as their pixels
	# (rows from the atlas's bottom): the ambient occlusion, the normals in
	# the parts' own axes, the bomb's at rest, each material's colour, and,
	# `shut()` called, each texel's place at rest and the part it lies on (its
	# pass index)
	unwrap(parts, size)
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = SAMPLES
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
	shut()   # the paint lays its marks and its wear by the places of the tail at rest
	where = baked("where", size, emit=lambda m, nodes: nodes.new("ShaderNodeNewGeometry").outputs["Position"])[..., :3]
	part = baked("part", size, emit=lambda m, nodes: nodes.new("ShaderNodeObjectInfo").outputs["Object Index"])[..., 0]
	source = spread(part > 0.5)

	def taken(texels):
		out = texels.reshape(size * size, -1)[source].reshape(texels.shape)
		out[source < 0] = 0
		return out

	return {name: taken(texels) for name, texels in (("shade", shade), ("normal", normal), ("albedo", albedo), ("where", where), ("part", part))}


def atlas(folder=None, keep=None):
	# The atlas: every part's UVs unique, the bakes (bakes()), then paint.py's
	# colour over them as every material's base colour, their occlusion,
	# roughness and metalness in one image, and its normal map of the coating's
	# bumps. With a cache folder, the UVs and bakes come from there when a build
	# has seen everything they come from (../cache.py); with `keep`, the bakes
	# are saved there too
	size = LAYOUT["atlas"]
	parts = sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name)
	for o in parts:
		o.pass_index = painting.PARTS[o.name]
	key = cache.Key(BOMB)
	key.meshes(parts)
	key.add(DENSITY, LETTERED, {o.name: marked(o) for o in parts}, [size, SAMPLES, PIECE, GAP, LEAST, MARGIN, CG, LAYOUT["profile"], LAYOUT["fin"].get("cone", LAYOUT["fin"])], {name: list(c) for name, c in COLOURS.items()},
		{o.name: o.pass_index for o in parts})
	key.add({name: joint for name, joint in JOINTS.items() if joint["drive"] == "open"})
	key.code(bakes, baked, posed, spread, unwrap, flattened, packed, stretched, islands.outline, islands.narrowest, islands.unfolded, islands.flat_faces, islands.folded, islands.astray, skins, monotone)
	if "ballute" in JOINTS:
		key.code(apart)
	def made_open():
		# a tail that opens baked open: what only an open tail shows (a
		# retarding tail's blades' insides, its struts, tube and absorber; a
		# wing group's wings' faces and their empty slots) is lit as seen, and
		# what a shut one shows faces out either way
		restore = apart() if "ballute" in JOINTS else posed(1.0)
		try:
			return bakes(parts, size, restore)
		finally:
			restore()
	opening = any(j["drive"] == "open" for j in JOINTS.values())
	made = cache.fetch(folder, BOMB, key, parts, made_open if opening else lambda: bakes(parts, size))
	shade = made["shade"].astype(np.float64)
	normal = made["normal"].astype(np.float64) * 2 - 1
	albedo = made["albedo"].astype(np.float64)
	where = made["where"].astype(np.float64)
	part = np.rint(made["part"]).astype(int)
	covered = part > 0   # texels a face reaches, and their margins, by the part bake's one sample: the normals' many fall short of unit length across a crease
	steps, wide = [], np.zeros(part.shape)
	for a, b, at in ((where[:, 1:], where[:, :-1], np.s_[:, 1:]), (where[1:], where[:-1], np.s_[1:])):
		d = np.linalg.norm(a - b, axis=-1)
		steps.append(d[(d > 0) & (d < 0.01)])
		wide[at] = np.maximum(wide[at], np.where(d < 0.01, d, 0))
	texel = float(np.median(np.concatenate(steps))) / INCH   # the atlas's usual texel on the bomb, inches
	print(f"{BOMB}: {covered.mean():.0%} of the atlas covered, its texel {texel:.4f} in ({texel * 25.4:.2f} mm)")
	wide = np.clip(wide / INCH, texel / 2, texel * 3)   # each texel's own width: a finish of another density's (DENSITY)
	shade = shading.cleaned(shade, where, part, texel * INCH, SAMPLES)
	if keep:   # the bakes kept for a look at the paint without Blender: --bakes FILE.npz
		np.savez_compressed(keep, albedo=albedo, shade=shade, where=where, normal=normal, part=part, texel=texel, centre=CG)
	radius = np.vectorize(RADIUS_AT)
	out, sheen = painting.colour(LAYOUT, CG, albedo, where, normal, part, wide, radius)
	# texels no part covers: the paint, open to the sky, so smaller mip levels bleed no black into the edges
	out[~covered], sheen[~covered], shade[~covered] = np.asarray(COLOURS["paint"][:3]), LAYOUT["surfaces"]["paint"], 1
	surface = np.concatenate([shade[..., None], sheen], -1)
	coated = covered & painting.told(LAYOUT, albedo, "paint")
	bumps = painting.normals(painting.height(LAYOUT, where, part, coated, CG, radius), where, covered, texel) if "bumps" in LAYOUT else None   # smooth paint has none
	from PIL import Image
	folder = Path(tempfile.mkdtemp())
	# JPEG at quality 90, full colour resolution: the coating's mottle and
	# bumps are what lossless PNG compresses worst
	Image.fromarray((painting.encoded(out[::-1]) * 255 + 0.5).astype(np.uint8)).save(folder / "paint.jpg", "JPEG", quality=90, subsampling=0)
	# the surface without loss: a JPEG keeps metalness worst, and the shade without its grain packs smaller so
	Image.fromarray((np.clip(surface[::-1], 0, 1) * 255 + 0.5).astype(np.uint8)).save(folder / "surface.png")
	if bumps is not None:
		Image.fromarray((bumps[::-1] * 255 + 0.5).astype(np.uint8)).save(folder / "bumps.jpg", "JPEG", quality=90, subsampling=0)
	colour = bpy.data.images.load(str(folder / "paint.jpg"))
	colour.pack()
	colour.name = "paint"
	worn = bpy.data.images.load(str(folder / "surface.png"))
	worn.pack()
	worn.name = "surface"
	worn.colorspace_settings.name = "Non-Color"
	# the exporter takes occlusion from a group of this name
	settings = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
	settings.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	if bumps is not None:
		relief = bpy.data.images.load(str(folder / "bumps.jpg"))
		relief.pack()
		relief.name = "bumps"
		relief.colorspace_settings.name = "Non-Color"
	for m in MATERIALS.values():
		nodes, links = m.node_tree.nodes, m.node_tree.links
		texture = nodes.new("ShaderNodeTexImage")
		texture.image = colour
		links.new(texture.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
		texture = nodes.new("ShaderNodeTexImage")
		texture.image = worn
		split = nodes.new("ShaderNodeSeparateColor")
		links.new(texture.outputs["Color"], split.inputs["Color"])
		links.new(split.outputs["Green"], nodes["Principled BSDF"].inputs["Roughness"])
		links.new(split.outputs["Blue"], nodes["Principled BSDF"].inputs["Metallic"])
		output = nodes.new("ShaderNodeGroup")
		output.node_tree = settings
		links.new(split.outputs["Red"], output.inputs["Occlusion"])
		if bumps is None:
			continue
		# the normal map, read in the faces' tangent space (the engine works it out:
		# tangents in the file differ from one build to the next)
		bumpy = nodes.new("ShaderNodeTexImage")
		bumpy.image = relief
		mapped = nodes.new("ShaderNodeNormalMap")
		mapped.space = "TANGENT"
		mapped.uv_map = "UVMap"
		links.new(bumpy.outputs["Color"], mapped.inputs["Color"])
		links.new(mapped.outputs["Normal"], nodes["Principled BSDF"].inputs["Normal"])


def apart():
	# Moves the ballute clear of the bomb, still full: a packed tail is lit
	# without it, and it without the bomb. Returns a function putting it back
	o = NODES["ballute"]
	place = o.location.copy()
	o.location.x -= 400 * INCH
	bpy.context.view_layer.update()

	def restore():   # called twice: once the shade is baked, and again when the bakes are done
		o.location = place
		bpy.context.view_layer.update()
	return restore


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
	pieces = [case() + ("paint",)] + (seeker() + (raceway() if "raceway" in LAYOUT else []) + (enhanced() if "enhanced" in LAYOUT else []) + (hardback() if "hardback" in LAYOUT else []) if "seeker" in LAYOUT else laser() if "laser" in LAYOUT else plug() if "plug" in LAYOUT else sensor())
	for station in LUGS:
		pieces += [p + ("metal",) for p in lug(station)]
	if "charging" in LAYOUT:   # its well is covered by a hardback
		pieces += switch()
	if "strakes" in LAYOUT:
		pieces += strakes()
	node("body", pieces, crease=25)   # the lugs' 27 deg edge where the flare meets the bail stays an edge
	if "cone" in LAYOUT["fin"]:
		node("fin", fin())
		if "ballute" in LAYOUT["fin"]:
			ballute()
	elif "tail" in LAYOUT["fin"]:
		node("fin", guided())
	elif "arms" in LAYOUT["fin"]:
		wings()
	else:
		retarding()
	node("hung", hung())
	JOINTS["hung"] = {"motion": "show", "drive": "hung", "keys": [[0, 0], [1, 1]]}
	lettered()
	if "--whole" not in sys.argv:   # --whole keeps them: every part a closed solid, for the tests' probes
		hidden.remove([o for o in bpy.data.objects if o.type == "MESH"], lambda o: o.name if o.name in JOINTS else None)
	painted = "--draft" not in sys.argv
	if painted:
		atlas(folder, keep)
	for o in NODES.values():
		if "lettered" in o.data.attributes:
			o.data.attributes.remove(o.data.attributes["lettered"])
	if "ballute" in JOINTS:   # built and painted full, it rests packed: a bomb nothing poses shows it shut
		NODES["ballute"].scale = (LAYOUT["fin"]["ballute"]["rest"],) * 3
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False, export_tangents=False)
	if "cone" in LAYOUT["fin"]:
		tail = LAYOUT["fin"]["cone"][-1][0]
		if "drum" in LAYOUT["fin"]:   # its straps' hooks stand furthest aft
			tail = max(s for s, _ in LAYOUT["fin"]["drum"]["strap"]["profile"])
	elif "tail" in LAYOUT["fin"]:
		tail = LAYOUT["fin"]["tail"]["cap"]["back"]
	elif "arms" in LAYOUT["fin"]:
		tail = LAYOUT["fin"]["arms"]["back"] + LAYOUT["fin"].get("plate", {"proud": 0})["proud"]
	else:
		tail = LAYOUT["fin"]["hub"]["nipple"]["back"]
	nose = LAYOUT.get("seeker") or LAYOUT.get("laser")
	ends = [nose["tip"] if nose else LAYOUT["plug"]["profile"][-1][0] if "plug" in LAYOUT else -LAYOUT["sensor"]["dome"][1], tail]
	middle = (LUGS[0] + LUGS[1]) / 2
	points = {
		"length": round((ends[1] - ends[0]) * INCH, 5),
		"diameter": round(2 * max(r for _, r in LAYOUT["profile"]) * INCH, 5),
		"nose": exported(point(ends[0])), "tail": exported(point(ends[1])), "gravity": exported(point(CG)),
		"mount": exported(point(middle, bearing(middle))),
		"lugs": [exported(point(s, bearing(s))) for s in LUGS],
	}
	if "collar" in JOINTS or "ballute" in JOINTS:
		# the open tail: its blades' and struts', or ballute's, frontal area outside the
		# case (m²), which its drag is reckoned from (world battle bomb.go)
		bpy.context.view_layer.update()
		points["open"] = {"area": round(frontal(value(SPEC.get("open"))), 5)}
	document = {"frame": {"origin": {"station": CG, "about": "on the axis at the centre of gravity; stations are inches aft of the case's nose face"}},
		"joints": dict(sorted(JOINTS.items())), "points": points}
	Path(out[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
