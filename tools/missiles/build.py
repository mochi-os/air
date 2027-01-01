# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds one of our missiles (claude/plans/air-fa18c.md #9) from nothing on
# each run: every number comes from facts.json, the cited sizes and the
# layout measured on the photos (measure.py). Writes the model as glTF binary
# and its points file: true metres in the engine's axes (x forward along the
# missile, y up, z to its right), origin on the axis at the centre of gravity,
# the launch lugs on top, each moving fin a node on its hinge, at rest with no
# rotation.
#
# Its paint is an atlas (layout.atlas texels a side) baked over every part
# but the seeker's glass: ambient occlusion, the materials' colours and the
# markings and wear paint.py lays over them; --draft leaves it out. --cache DIR
# keeps the atlas's UVs and bakes there between builds, under a key of
# everything they come from (../cache.py), and takes them from there when
# nothing they come from has changed. --facts FILE builds from another facts
# file.
#
# usage: blender -b --factory-startup -P build.py -- MISSILE OUT.glb OUT.json [--draft] [--cache DIR] [--facts FILE]   (MISSILE: aim9m or aim120c)
import json, math, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np
from bpy_extras import mesh_utils
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import paint as painting  # noqa: E402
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


FACTS = json.loads(Path(option("--facts") or HERE / "facts.json").read_text())
INCH = 0.0254
# A joint driven straight in radians, half a turn either way
IDENTITY = [[-math.pi, -math.pi], [math.pi, math.pi]]
# Linear base colours: the seeker's glass, the ordnance bands (yellow over the
# warhead, brown over the rocket motor), the fins' metal; the body's grey and
# a radome's white are the layout's (paint, radome), set below
COLOURS = {"glass": (0.05, 0.06, 0.07, 0.6), "explosive": (0.75, 0.55, 0.02, 1),
	"propellant": (0.18, 0.09, 0.03, 1), "metal": (0.3, 0.3, 0.31, 1)}


def linear(srgb):
	return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in srgb)) + (1,)
# The fins' places round the body, in degrees from straight up toward the
# missile's right: carried in an X, the lugs on top between the upper pair
ROLLS = {"upper_right": 45, "lower_right": 135, "lower_left": 225, "upper_left": 315}


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


MISSILE = ARGS[0]
SPEC = FACTS[MISSILE]
LAYOUT = {k: value(v) for k, v in FACTS["layout"][MISSILE].items() if k not in ("about", "note")}
LENGTH = value(SPEC["length"])
RADIUS = value(SPEC["diameter"]) / 2
SIDES = LAYOUT.get("sides", 24)   # the body's flat sides
# Whether the atlas is laid at one scale throughout (unwrap())
EVEN = LAYOUT.get("even", False)
NODES, HINGES, JOINTS, MATERIALS = {}, {}, {}, {}
# The node of what stands behind the seeker's glass (fittings())
GLAZED = "seeker"
COLOURS["paint"] = linear(LAYOUT["paint"])
# the bare-metal finishes' colours as layout measures them, and their sheen:
# partly metallic and smoother than the paint (the game's loader keeps it for
# these names, model.ts SHEEN)
FINISHES = dict(LAYOUT.get("finishes", {}))
SHEEN = FINISHES.pop("sheen", None)
for name, colour in FINISHES.items():
	COLOURS[name] = linear(colour)
if "liner" in LAYOUT.get("nozzle", {}):
	COLOURS["liner"] = linear(LAYOUT["nozzle"]["liner"])
if "radome" in LAYOUT:
	COLOURS["radome"] = linear(LAYOUT["radome"]["colour"])


def gravity():
	# The centre of gravity's station: cited where a source gives it, else
	# the body's volume centroid (layout.gravity says which)
	if "gravity" in SPEC:
		return value(SPEC["gravity"])
	return LAYOUT["gravity"]


CG = gravity()


def point(station, off=0.0, roll=0.0):
	# Blender's axes (x forward, y port, z up) from a station (inches aft of
	# the nose), a distance off the axis and a roll (degrees from up, toward
	# the missile's right)
	a = math.radians(roll)
	return Vector(((CG - station) * INCH, -off * math.sin(a) * INCH, off * math.cos(a) * INCH))


def exported(v):
	return [round(v.x, 5), round(v.z, 5), round(-v.y, 5)]


def material(name):
	if name not in MATERIALS:
		m = bpy.data.materials.new(name)
		m.use_nodes = True
		principled = m.node_tree.nodes["Principled BSDF"]
		principled.inputs["Base Color"].default_value = COLOURS[name]
		m.diffuse_color = COLOURS[name]
		if SHEEN and name in ("metal", "bare", "bracket", "wheel"):
			principled.inputs["Metallic"].default_value = SHEEN["metallic"]
			principled.inputs["Roughness"].default_value = SHEEN["roughness"]
		MATERIALS[name] = m
	return MATERIALS[name]


def node(name, parent=None, hinge=None, mesh=None, paint="paint"):
	# An object at `hinge`, its mesh given in missile space and stored about
	# the hinge (every ancestor rests unrotated)
	hinge = hinge if hinge is not None else (HINGES[parent].copy() if parent else Vector())
	data = None
	if mesh:
		vertices, faces = mesh[0], mesh[1]
		paints = mesh[2] if len(mesh) > 2 else [paint] * len(faces)
		data = bpy.data.meshes.new(name)
		data.from_pydata([v - hinge for v in vertices], [], faces)
		names = sorted(set(paints))
		for n in names:
			data.materials.append(material(n))
		for polygon, n in zip(data.polygons, paints):
			polygon.material_index = names.index(n)
		data.validate()
		bm = bmesh.new()
		bm.from_mesh(data)
		bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
		bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
		bm.to_mesh(data)
		bm.free()
		data.shade_smooth()
		data.set_sharp_from_angle(angle=math.radians(35))
	obj = bpy.data.objects.new(name, data)
	bpy.context.scene.collection.objects.link(obj)
	if parent:
		obj.parent = NODES[parent]
	obj.location = hinge - (HINGES[parent] if parent else Vector())
	NODES[name], HINGES[name] = obj, hinge.copy()
	return obj


def joint(name, axis, drive, keys=IDENTITY):
	axis = axis.normalized()
	JOINTS[name] = {"motion": "rotate", "axis": exported(axis), "drive": drive, "keys": keys}


def paint_at(station):
	for start, end, paint in LAYOUT.get("bands", []):
		if start <= station <= end:
			return paint
	return "paint"


# How far inside a cut fitting's edges the body's skin is cut, inches: far
# enough that the skin's edge is inside the fitting, not on its side
INSET = 0.05


def covered():
	# The body's skin a fitting laid along it covers (a harness cover: its
	# layout entry `"cut": true`), as the rolls just inside its sides and the
	# stations just inside its ends, where the body is cut so that the skin
	# under it is whole faces, which cull() then removes
	rolls, stations = set(), set()
	for spec in LAYOUT.get("fittings", []):
		if not spec.get("cut"):
			continue
		half = math.degrees(math.asin((spec["width"] / 2 - INSET) / RADIUS))
		rolls |= {(spec.get("roll", 0.0) + side * half) % 360 for side in (-1, 1)}
		feet = [s for s, r in spec["profile"] if abs(r - RADIUS) < 1e-6]
		stations |= {min(feet) + INSET, max(feet) - INSET}
	return rolls, stations


def sunk(rolls):
	# The body's skin let in as a flush intake's ramp is (layout.ramp): `rows`
	# of (station, half its width in degrees, how deep its floor lies), about
	# `roll`, between which its sides and floor run straight. Answers, for a
	# station, the rolls of that ring's corners and how far each is let in: the
	# columns within `reach` of the ramp's middle stand at shares of its width
	# instead of the body's own places, two at each side, so that every ring has
	# as many corners and the ramp's edges run through none of the skin's faces
	ramp = LAYOUT.get("ramp")
	if not ramp:
		return lambda s: [(roll, 0.0) for roll in rolls]
	middle, reach, rows = ramp["roll"], ramp["reach"], ramp["rows"]
	turned_from = lambda roll: (roll - middle + 180) % 360 - 180
	outside = sorted((r for r in map(turned_from, rolls) if abs(r) > reach - 1e-6))
	before, after = [r for r in outside if r < 0], [r for r in outside if r > 0]

	def places(s):
		s = min(max(s, rows[0][0]), rows[-1][0])
		half, deep = rows[-1][1:]
		for (s0, h0, d0), (s1, h1, d1) in zip(rows, rows[1:]):
			if s0 <= s <= s1:
				share = (s - s0) / ((s1 - s0) or 1)
				half, deep = h0 + (h1 - h0) * share, d0 + (d1 - d0) * share
				break
		floor = [(half * k / 4, deep) for k in range(-4, 5)]
		inner = [(-(half + reach) / 2, 0.0), (-half, 0.0)] + floor + [(half, 0.0), ((half + reach) / 2, 0.0)]
		return [((middle + r) % 360, d) for r, d in [(r, 0.0) for r in before] + inner + [(r, 0.0) for r in after]]
	return places


def body():
	# The body of revolution: the profile's (station, radius) knots, a ring at
	# each, closed at the nose by its point and at the tail by a flat end;
	# the glass ahead of layout.dome, a radome's white ahead of its end, the
	# bands where layout.bands puts them, let in where layout.ramp says
	profile = [tuple(k) for k in LAYOUT["profile"]]
	# SIDES meridians round, and one inside each side of a cut fitting
	extra, under = covered()
	rolls = sorted({360 * i / SIDES for i in range(SIDES)} | extra)
	places = sunk(rolls)
	rolls = [roll for roll, _ in places(0.0)]
	n = len(rolls)
	# rings at the bands' edges too, so a band ends on a ring, inside a cut
	# fitting's ends, and with `even` where the atlas cuts the skin
	cuts = sorted({s for band in LAYOUT.get("bands", []) for s in band[:2]} | ({LAYOUT["dome"]} if "dome" in LAYOUT else set())
		| ({LAYOUT["radome"]["end"]} if "radome" in LAYOUT else set()) | under | {row[0] for row in LAYOUT.get("ramp", {}).get("rows", [])}
		| ({s for piece in pieces() for s in piece} if EVEN else set()))
	knots = sorted(set(profile) | {(s, radius_at(profile, s)) for s in cuts if profile[0][0] < s < profile[-1][0]})
	vertices, faces, paints = [], [], []
	rings = []
	for s, r in knots:
		if r <= 1e-6:
			rings.append([len(vertices)])
			vertices.append(point(s))
			continue
		ring = []
		for roll, deep in places(s):
			ring.append(len(vertices))
			vertices.append(point(s, r - deep, roll))
		rings.append(ring)
	for (s0, _), (s1, _), a, b in zip(knots, knots[1:], rings, rings[1:]):
		if "dome" in LAYOUT and s1 <= LAYOUT["dome"] + 1e-6:
			paint = "glass"
		elif "radome" in LAYOUT and s1 <= LAYOUT["radome"]["end"] + 1e-6:
			paint = "radome"
		else:
			paint = paint_at((s0 + s1) / 2)
		for i in range(n):
			j = (i + 1) % n
			if len(a) == 1:
				faces.append((a[0], b[j], b[i]))
			elif len(b) == 1:
				faces.append((a[i], a[j], b[0]))
			else:
				faces.append((a[i], a[j], b[j], b[i]))
			paints.append(paint)
	last = rings[-1]
	if len(last) > 1 and "nozzle" in LAYOUT:
		# the aft face as a ring to the nozzle's exit, the nozzle a cone into
		# the body to its throat (layout's depth and throat, else 3 in deep to
		# 0.6 of the exit, by eye), dark at the bottom; lined where layout
		# gives the liner's colour, else bare metal
		end = knots[-1][0]
		nozzle = LAYOUT["nozzle"]
		inner = []
		for s, r in ((end, nozzle["exit"]), (end - nozzle.get("depth", 3.0), nozzle.get("throat", nozzle["exit"] * 0.6))):
			inner.append([len(vertices) + i for i in range(n)])
			vertices.extend(point(s, r, roll) for roll in rolls)
		for a, b, paint in ((last, inner[0], "paint"), (inner[0], inner[1], "liner" if "liner" in nozzle else "metal")):
			for i in range(n):
				j = (i + 1) % n
				faces.append((a[i], a[j], b[j], b[i]))
				paints.append(paint)
		faces.append(tuple(reversed(inner[1])))
		paints.append(nozzle.get("bottom", "metal"))
	elif len(last) > 1:
		faces.append(tuple(reversed(last)))
		paints.append("metal")
	node("body", mesh=(vertices, faces, paints))


def radius_at(profile, s):
	for (s0, r0), (s1, r1) in zip(profile, profile[1:]):
		if s0 <= s <= s1:
			return r0 + (r1 - r0) * (s - s0) / ((s1 - s0) or 1)
	return profile[-1][1]


def turned(place, roll):
	# A place on a part made at the top of the missile, taken round the axis to `roll`
	c, s = math.cos(math.radians(roll)), math.sin(math.radians(roll))
	return Vector((place.x, place.y * c - place.z * s, place.y * s + place.z * c))


def slab(outline, roll, thickness, offset=0.0, caps=None):
	# A planform (station, distance off the axis) as a slab in the plane
	# through the axis at `roll`, `thickness` inches thick (or a thickness
	# at each corner, its faces then split into the planar `caps`, lists of
	# the outline's corners), its middle `offset` inches along the plane's
	# normal (toward the missile's port side for an upper right fin, layout's
	# face 1)
	a = math.radians(roll)
	normal = Vector((0, -math.cos(a), -math.sin(a)))
	n = len(outline)
	widths = thickness if isinstance(thickness, (list, tuple)) else [thickness] * n
	vertices = [point(s, r, roll) + normal * ((offset + side * t / 2) * INCH) for side in (1, -1) for (s, r), t in zip(outline, widths)]
	caps = caps or [list(range(n))]
	faces = [tuple(cap) for cap in caps] + [tuple(n + i for i in reversed(cap)) for cap in caps] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def wedge(spec):
	# A fin whose section is a wedge (layout's section): `leading` inches
	# thick at its leading edge, thickening to `full` over `run` inches aft
	# of it and full to its trailing edge, its outline's corners leading
	# root, leading tip, trailing tip, trailing root; as an outline with the
	# run's line between, each corner's thickness and the two caps. `tip` gives
	# the tip its own `leading` and `full`, for one that thins along its span
	(lr, lt, tt, tr), sec = spec["outline"], spec["section"]
	run, tip = sec["run"], sec.get("tip", sec)
	outline = [lr, lt, [lt[0] + run, lt[1]], tt, tr, [lr[0] + run, lr[1]]]
	thickness = [sec["leading"], tip["leading"], tip["full"], tip["full"], sec["full"], sec["full"]]
	return outline, thickness, [[0, 1, 2, 5], [5, 2, 3, 4]]


def fin(kind, which, spec, parent=None):
	# A fin's planform (station, distance off the axis) as a thin slab in the
	# plane through the axis at its roll; a movable fin is its own node on its
	# hinge, turning about the radial line there. `bevel` takes its edges down,
	# and `parts` are what it carries at its root (a boss, a plate, its shaft):
	# lofts and posts as fittings() takes them, given for a fin standing up
	roll = ROLLS[which]
	if "section" in spec:
		outline, thickness, caps = wedge(spec)
		vertices, faces = slab(outline, roll, thickness, caps=caps)
	else:
		vertices, faces = slab(spec["outline"], roll, spec["thickness"])
	if spec.get("bevel"):
		vertices, faces = chamfer(vertices, faces, spec["bevel"])
	for part in spec.get("parts", []):
		v, f = loft(part["loft"]) if "loft" in part else post(**part["post"])
		faces = faces + [tuple(len(vertices) + i for i in face) for face in f]
		vertices = vertices + [turned(p, roll) for p in v]
	name = f"{kind}_{which}"
	hinge = point(spec["hinge"], RADIUS, roll) if "hinge" in spec else None
	node(name, parent=parent, hinge=hinge, mesh=(vertices, faces), paint=spec.get("paint", "paint"))
	if "hinge" in spec:
		joint(name, point(spec["hinge"], 1, roll) - point(spec["hinge"], 0, roll), "control")
	return name


def rolleron(which, spec):
	# A rolleron (NACA RM SL55C22): the wing's hinged trailing tip flap,
	# thicker than the wing, enclosing a toothed gyro wheel that spins about
	# the axle across the wing's plane and stands out beyond the tip edge; a
	# D-shaped bearing bracket on one face and a block beyond the tip. Without
	# layout's flap, a plain wheel in the wing's plane
	roll = ROLLS[which]
	parts = [(spec[k], k) for k in ("flap", "bracket", "block") if k in spec]
	if parts:
		vertices, faces, paints = [], [], []
		for part, kind in parts:
			offset = 0.0
			if kind == "bracket":
				# on the flap's face
				offset = part.get("face", 1) * (spec["flap"]["thickness"] / 2 + part["thickness"] / 2)
			v, f = slab(part["outline"], roll, part["thickness"], offset)
			faces += [tuple(len(vertices) + i for i in face) for face in f]
			finish = {"flap": "bare", "bracket": "bracket", "block": "metal"}[kind]
			paints += [finish if finish in COLOURS else "metal"] * len(f)
			vertices += v
		node(f"rolleron_flap_{which}", parent=f"wing_{which}", mesh=(vertices, faces, paints))
	a = math.radians(roll)
	axle = Vector((0, -math.cos(a), -math.sin(a)))
	centre = point(spec["centre"][0], spec["centre"][1], roll)
	u = Vector((1, 0, 0))
	v = axle.cross(u)
	r, w = spec["radius"] * INCH, spec["width"] * INCH / 2
	if "teeth" in spec:
		# ratchet teeth: a steep face from the root circle to the tip, then a
		# slope back down to the next tooth's root
		root, count = spec["root"] * INCH, spec["teeth"]
		pitch = 2 * math.pi / count
		rim = [(k * pitch + d, radius) for k in range(count) for d, radius in ((0.0, root), (0.12 * pitch, r))]
	else:
		rim = [(2 * math.pi * i / 20, r) for i in range(20)]
	n = len(rim)
	vertices = [centre + (u * math.cos(angle) + v * math.sin(angle)) * radius + axle * side for side in (-w, w) for angle, radius in rim]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	name = f"rolleron_{which}"
	node(name, parent=f"wing_{which}", hinge=centre, mesh=(vertices, faces), paint="wheel" if "wheel" in COLOURS else "metal")
	joint(name, axle, "rolleron")


def block(profile, width, roll=0.0):
	# A part standing on the body: its side profile, a closed polygon of
	# (station, distance off the axis) in the plane through the axis at
	# `roll`, extruded `width` inches across that plane. Profile points on the
	# cylinder (exactly its radius) sink to where it meets the block's sides,
	# so a flat base leaves no gap on the curved body
	a = math.radians(roll)
	across = Vector((0, -math.cos(a), -math.sin(a)))
	half = width / 2
	foot = math.sqrt(max(RADIUS ** 2 - half ** 2, 0.0)) - 0.05
	outline = [(s, foot if abs(r - RADIUS) < 1e-6 else r) for s, r in profile]
	n = len(outline)
	vertices = [point(s, r, roll) + across * (side * half * INCH) for side in (1, -1) for s, r in outline]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def patch(outline, height, mirror=False):
	# A plate lying on the body: its outline, (station, roll in degrees), a
	# raised skin `height` inches proud of the body, its top tessellated in
	# (station, roll) so it follows the cylinder. With mirror, its copy on
	# the missile's other side too (roll negated)
	from mathutils.geometry import tessellate_polygon
	vertices, faces = [], []
	for sign in ((1, -1) if mirror else (1,)):
		ring = [(s, sign * r) for s, r in outline]
		if sign < 0:
			ring.reverse()
		n, base = len(ring), len(vertices)
		vertices += [point(s, RADIUS + height, r) for s, r in ring] + [point(s, RADIUS - 0.03, r) for s, r in ring]
		flat = [Vector((s, r, 0)) for s, r in ring]
		triangles = tessellate_polygon([flat])
		faces += [tuple(base + i for i in tri) for tri in triangles]
		faces += [tuple(base + n + i for i in reversed(tri)) for tri in triangles]
		faces += [(base + i, base + n + i, base + n + (i + 1) % n, base + (i + 1) % n) for i in range(n)]
	return vertices, faces


def post(centre, radius, bottom, top, sides=16):
	# A round post standing straight up from the body's top line: its axis at
	# station `centre`, from `bottom` to `top` inches above the top line (a
	# bottom on the line sinks into the body)
	low = RADIUS + bottom - (0.1 if bottom <= 1e-6 else 0.0)
	ring = [(math.cos(2 * math.pi * i / sides), math.sin(2 * math.pi * i / sides)) for i in range(sides)]
	vertices = [Vector(((CG - centre + radius * c) * INCH, -radius * s * INCH, z * INCH)) for z in (RADIUS + top, low) for c, s in ring]
	n = sides
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
	return vertices, faces


def arc(centre, radius, start, end, steps=4):
	# Points on a quarter circle in a plane, from angle `start` to `end` (degrees)
	return [(centre[0] + radius * math.cos(math.radians(start + (end - start) * k / steps)),
		centre[1] + radius * math.sin(math.radians(start + (end - start) * k / steps))) for k in range(steps + 1)]


def extrude(outline, plane, between):
	# A closed polygon in a plane of the missile's own axes, extruded square to
	# it: `plane` maps a polygon point and a depth to Blender's axes
	n = len(outline)
	vertices = [plane(p, d) for d in between for p in outline]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def side(outline, across):
	# A part seen from the side: its outline, (station, inches above the axis),
	# between two distances to the missile's right of its vertical plane
	return extrude(outline, lambda p, a: Vector(((CG - p[0]) * INCH, -a * INCH, p[1] * INCH)), across)


def section(outline, stations):
	# A part along the body: its cross-section, (inches to the missile's right,
	# inches above the axis), between two stations
	return extrude(outline, lambda p, s: Vector(((CG - s) * INCH, -p[0] * INCH, p[1] * INCH)), stations)


def loft(rings):
	# A part whose cross-section changes along the body, such as an intake's
	# fairing: rings of (station, the cross-section's points as section takes
	# them), each with as many points, its ends closed flat and its faces outward
	n = len(rings[0][1])
	vertices = [Vector(((CG - s) * INCH, -a * INCH, h * INCH)) for s, ring in rings for a, h in ring]
	faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(len(rings) - 1) for i in range(n)]
	faces += [tuple(reversed(range(n))), tuple(range(len(vertices) - n, len(vertices)))]
	volume = sum(vertices[f[0]].dot(vertices[f[i]].cross(vertices[f[i + 1]])) for f in faces for i in range(1, len(f) - 1))
	return vertices, faces if volume > 0 else [tuple(reversed(f)) for f in faces]


def box(stations, across, heights, mirror=False, round=(0.0, 0.0)):
	# A box in the missile's own axes: `stations` (inches aft of the nose),
	# `across` (inches to the missile's right of its vertical plane) and
	# `heights` (inches above its axis), its top corners seen from the side
	# rounded to `round` (forward, aft); with mirror, its copy on the left too
	s0, s1 = sorted(stations)
	h0, h1 = sorted(heights)
	front, back = round
	outline = [(s0, h0)]
	outline += arc((s0 + front, h1 - front), front, 180, 90) if front else [(s0, h1)]
	outline += arc((s1 - back, h1 - back), back, 90, 0) if back else [(s1, h1)]
	outline += [(s1, h0)]
	vertices, faces = [], []
	for sign in ((1, -1) if mirror else (1,)):
		v, f = side(outline, sorted(sign * a for a in across))
		faces += [tuple(len(vertices) + i for i in face) for face in f]
		vertices += v
	return vertices, faces


def plate(stations, across, heights, round=0.0, holes=()):
	# A plate lying level: its outline seen from above, a rectangle of
	# `stations` by `across` (inches to the missile's right) with its corners
	# rounded to `round`, pierced by round holes, each (station, across,
	# radius), between two heights above the axis
	from mathutils.geometry import tessellate_polygon
	s0, s1 = sorted(stations)
	a0, a1 = sorted(across)
	h0, h1 = sorted(heights)
	r = round
	outer = (arc((s1 - r, a1 - r), r, 0, 90) + arc((s0 + r, a1 - r), r, 90, 180)
		+ arc((s0 + r, a0 + r), r, 180, 270) + arc((s1 - r, a0 + r), r, 270, 360)) if r else [(s1, a1), (s0, a1), (s0, a0), (s1, a0)]
	loops = [outer] + [[(s + radius * math.cos(2 * math.pi * k / 12), a - radius * math.sin(2 * math.pi * k / 12)) for k in range(12)] for s, a, radius in holes]
	flat = [p for loop in loops for p in loop]
	n = len(flat)
	triangles = tessellate_polygon([[Vector((s, a, 0)) for s, a in loop] for loop in loops])
	vertices = [Vector(((CG - s) * INCH, -a * INCH, h * INCH)) for h in (h1, h0) for s, a in flat]
	faces = [tuple(tri) for tri in triangles] + [tuple(n + i for i in reversed(tri)) for tri in triangles]
	start = 0
	for loop in loops:
		m = len(loop)
		faces += [(start + i, start + (i + 1) % m, n + start + (i + 1) % m, n + start + i) for i in range(m)]
		start += m
	return vertices, faces


def chamfer(vertices, faces, width):
	# A part with its sharp edges (faces meeting at more than 30 degrees)
	# bevelled `width` inches, as a machined fitting's are. An edge too short
	# to take the bevel (a small hole's rim) stays sharp: clamping overlaps
	# instead would narrow every bevel of the part to the tightest one's
	bm = bmesh.new()
	made = [bm.verts.new(v) for v in vertices]
	for face in faces:
		bm.faces.new([made[i] for i in face])
	bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
	edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(30) and e.calc_length() >= 1.2 * width * INCH]
	bmesh.ops.bevel(bm, geom=edges, offset=width * INCH, offset_type="OFFSET", segments=1, profile=0.5, affect="EDGES", clamp_overlap=False)
	index = {v: i for i, v in enumerate(bm.verts)}
	out = [v.co.copy() for v in bm.verts], [tuple(index[v] for v in f.verts) for f in bm.faces]
	bm.free()
	return out


def fittings():
	# The fittings on the body (hooks, hangers, wing and fin fittings), each
	# its measured profile extruded to its width (layout.fittings), one node;
	# `rolls` stands the same part at each of those rolls round the body. Those
	# marked `glazed`, seen through the seeker's glass, are a node of their own
	# (GLAZED), which cull() leaves whole
	groups = {"fittings": ([], [], []), GLAZED: ([], [], [])}
	for spec in LAYOUT.get("fittings", []):
		vertices, faces, paints = groups[GLAZED if spec.get("glazed") else "fittings"]
		if "outline" in spec:
			v, f = patch(spec["outline"], spec["height"], spec.get("mirror", False))
		elif "post" in spec:
			v, f = post(**spec["post"])
		elif "box" in spec:
			v, f = box(*spec["box"], mirror=spec.get("mirror", False), round=spec.get("round", (0.0, 0.0)))
		elif "plate" in spec:
			v, f = plate(**spec["plate"])
		elif "section" in spec:
			v, f = section(spec["section"], spec["stations"])
		elif "loft" in spec:
			v, f = loft(spec["loft"])
		else:
			v, f = block(spec["profile"], spec["width"], spec.get("roll", 0.0))
		if spec.get("bevel"):
			v, f = chamfer(v, f, spec["bevel"])
		if "rolls" in spec:
			n = len(v)
			f = [tuple(k * n + i for i in face) for k in range(len(spec["rolls"])) for face in f]
			v = [turned(p, roll) for roll in spec["rolls"] for p in v]
		faces += [tuple(len(vertices) + i for i in face) for face in f]
		paints += [spec.get("paint", "metal")] * len(f)
		vertices += v
	for name, mesh in groups.items():
		if mesh[1]:
			node(name, mesh=mesh)


def rider(obj):
	# The joint a part moves with (its own or its nearest moving ancestor's),
	# or None for the missile's rigid frame: hidden.py's group
	while obj is not None:
		if obj.name in JOINTS:
			return obj.name
		obj = obj.parent
	return None


def cull():
	# Removes the faces no view can see: inside another part or against one
	# that moves with it (hidden.py), such as the fittings' feet sunk in the
	# body, the wings' roots and the skin under the harness cover. The body and
	# its glass are one closed solid, so what stands behind the glass lies
	# inside it and would go too: it is left out
	hidden.remove([o for o in bpy.data.objects if o.type == "MESH" and o.name != GLAZED], rider)


# The longest piece of the body's skin one island of the atlas holds, inches
PIECE = 36.0
# Clear texels between two islands of the atlas, the least an island is across
# (any shape 2.2 wide holds some texel's middle, so gets paint: a thin edge
# would otherwise wear the paint between the islands), and how far round each
# its bakes are carried on, or half way to the next
GAP = 5
LEAST = 2.3
MARGIN = 16


def pieces():
	# The lengths the body's skin is unrolled in: between its joints, and no
	# longer than PIECE
	cuts = sorted(set(LAYOUT.get("markings", {}).get("seams", [])) | {0.0, LENGTH})
	out = []
	for a, b in zip(cuts, cuts[1:]):
		n = max(1, math.ceil((b - a) / PIECE))
		out += [(a + (b - a) * i / n, a + (b - a) * (i + 1) / n) for i in range(n)]
	return out


def evened(parts):
	# What smart_project laid, which it shrinks into the unit square, back at
	# the parts' own size in metres, as the body's skin is laid: by the faces
	# it saw square on, the twentieth of the surface it foreshortened least
	shares = []
	for o in parts:
		uv, corners = o.data.uv_layers.active.data, o.data.vertices
		for f in o.data.polygons:
			q = [uv[k].uv for k in f.loop_indices]
			flat = abs(sum(a.x * b.y - b.x * a.y for a, b in zip(q, q[1:] + q[:1]))) / 2
			if flat > 1e-12 and f.area > 1e-9:
				shares.append((math.sqrt(f.area / flat), f.area))
	shares.sort()
	left = sum(area for _, area in shares) / 20
	for scale, area in shares:
		left -= area
		if left <= 0:
			break
	for o in parts:
		for loop in o.data.uv_layers.active.data:
			loop.uv = loop.uv * scale


def stretched(o, least):
	# Stretches each of a part's islands that is thinner than `least` straight
	# across, a little past it for the next packing's scale; how many it did. A
	# face alone on its island is kept wide for its length too, or its tip, past
	# the last texel it holds, would run out of the margin's reach
	layer = o.data.uv_layers.active.data
	count = 0
	for island in mesh_utils.mesh_linked_uv_islands(o.data):
		loops = [i for p in island for i in o.data.polygons[p].loop_indices]
		spots = [layer[i].uv.copy() for i in loops]
		thin, across, low = islands.narrowest(spots)
		wide = max(least, 2 / MARGIN * max((a - b).length for a in spots for b in spots)) if len(island) == 1 else least
		if thin >= wide:
			continue
		if thin < 1e-9:
			raise ValueError(f"{o.name}: an island of no width")
		across = Vector(across)
		for i, spot in zip(loops, spots):
			layer[i].uv = spot + across * (across.dot(spot) - low) * (wide * 1.1 / thin - 1)
		count += 1
	return count


def parted(o, least):
	# Lays each face apart on a part's islands that are thinner than `least` all
	# through (a bevel run round a plate, which stands wide as a frame), judged
	# by twice their area over the length of their edge; how many it did. One
	# with a face too long for the margin to reach its tip stays whole
	layer = o.data.uv_layers.active.data
	count = 0
	for island in mesh_utils.mesh_linked_uv_islands(o.data):
		area, edges, long = 0.0, {}, 0.0
		for p in island:
			loops = o.data.polygons[p].loop_indices
			for i, j in zip(loops, [*loops[1:], loops[0]]):
				a, b = layer[i].uv, layer[j].uv
				area += (a.x * b.y - b.x * a.y) / 2
				key = tuple(sorted((o.data.loops[i].vertex_index, o.data.loops[j].vertex_index)))
				edges.setdefault(key, []).append((a - b).length)
				long = max(long, (a - b).length)
		if len(island) < 2 or long > least * MARGIN or 2 * abs(area) >= least * sum(e[0] for e in edges.values() if len(e) == 1):
			continue
		for k, p in enumerate(island):
			for i in o.data.polygons[p].loop_indices:
				layer[i].uv = layer[i].uv + Vector((k + 1, 0)) * least
		count += 1
	return count


def packed(parts, size):
	# The islands packed GAP texels apart, those that lie over themselves laid out first, and those thinner
	# than LEAST stretched across to it; the packing sets the scale, so until none is
	for _ in range(20):
		bpy.ops.object.mode_set(mode="EDIT")
		bpy.ops.mesh.select_all(action="SELECT")
		bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", margin_method="FRACTION", margin=GAP / size, shape_method="AABB")   # by their boxes: by their outlines takes minutes for no more cover
		bpy.ops.object.mode_set(mode="OBJECT")
		if not sum(islands.unfolded(o, 1 / size) + parted(o, LEAST / size) + stretched(o, LEAST / size) for o in parts):
			return
	raise SystemExit(f"{MISSILE}: islands of the atlas still lying over themselves, or under {LEAST} texels across")


def unwrap(parts, size):
	# Unique UVs: every part projected flat by its faces' directions, then the
	# body's skin laid out again as itself unrolled, in pieces between its
	# joints (and no longer than PIECE) and between the fins' rolls, so the
	# long body packs as near-square islands. With `even` the rest is laid at
	# the body's scale, and body() rings the skin at the pieces' ends: a face
	# running on past one would carry its island the body's whole length. A
	# ramp's floor lies apart from the skin its sides stand it off, or a lookup
	# along either's edge would read the other
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	bpy.context.view_layer.objects.active = parts[0]
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.002, scale_to_bounds=False)
	bpy.ops.object.mode_set(mode="OBJECT")
	if EVEN:
		evened(parts)
	body, lengths = NODES["body"], pieces()
	mesh = bmesh.new()
	mesh.from_mesh(body.data)
	uv = mesh.loops.layers.uv.active
	origin = body.location
	for face in mesh.faces:
		centre = face.calc_center_median() + origin
		radial = Vector((0, centre.y, centre.z))
		if radial.length < 1e-6 or face.normal.dot(radial.normalized()) < 0.3:
			continue   # the ends, the nozzle and the nose's very tip keep their projection
		stations = [CG - (v.co.x + origin.x) / INCH for v in face.verts]
		if max(stations) - min(stations) < 1e-4:
			continue
		# the piece its forward edge lies in, so the triangles of a face cut
		# across a piece's end stay in one island
		front = min(stations) + 1e-6
		start = next((a for a, b in lengths if a <= front < b), lengths[-1][0])
		turn = math.degrees(math.atan2(-centre.y, centre.z)) % 360
		quarter = (math.floor((turn + 45) / 90) * 90 - 45) % 360
		sunken = "ramp" in LAYOUT and any(math.hypot(v.co.y + origin.y, v.co.z + origin.z) / INCH < radius_at(LAYOUT["profile"], s) - 0.01 for v, s in zip(face.verts, stations))
		for loop in face.loops:
			p = loop.vert.co + origin
			r = math.hypot(p.y, p.z)
			roll = math.degrees(math.atan2(-p.y, p.z)) % 360 if r > 1e-6 else turn
			across = (roll - quarter) % 360
			across -= 360 * (across > 225)   # a corner of a face lying across the cut, before it and not a turn on
			loop[uv].uv = ((CG - p.x / INCH - start) * INCH, (across + 360 * sunken) / 360 * 2 * math.pi * max(r, 1e-6))
	mesh.to_mesh(body.data)
	mesh.free()
	packed(parts, size)


def baked(kind, size, parts, emit=None, **options):
	# One bake into a float image the size of the atlas, as an array (rows
	# from the atlas's bottom, float32, as Blender keeps them), nothing beyond
	# the faces' own texels (bakes() carries them on). emit: per material,
	# a function making the shader whose emission is baked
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
			source = emit(m, nodes)
			links.new(source, emission.inputs["Color"])
			links.new(emission.outputs["Emission"], nodes["Material Output"].inputs["Surface"])
			temporary.append(emission)
		elif kind == "AO" and m.name == "glass":   # the sky reaches what stands behind it
			clear = nodes.new("ShaderNodeBsdfTransparent")
			links.new(clear.outputs["BSDF"], nodes["Material Output"].inputs["Surface"])
			temporary.append(clear)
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


def paint(folder=None, keep=None):
	# The atlas: every part's UVs unique, Cycles' bakes of the ambient
	# occlusion, the materials' colours, each texel's place and normal and the
	# part it lies on (bakes()), then paint.py's colour over them, saved as the
	# base colour of every material but the glass. With a cache folder, the
	# UVs and bakes come from there when a build has seen everything they come
	# from (../cache.py); with `keep`, the bakes are saved there too
	size = LAYOUT["atlas"]
	parts = [o for o in bpy.data.objects if o.type == "MESH"]
	for o in parts:
		o.pass_index = painting.PARTS["body"] if o.name == "body" else painting.PARTS["fin"] if o.name.startswith(("wing_", "fin_", "canard_")) \
			else painting.PARTS["fittings"] if o.name == "fittings" else painting.PARTS["metal"]
	# the bakes' key: every part's faces, what the unwrap lays the body's skin
	# by (its pieces' ends; the stations it reads off the vertices hang on the
	# centre of gravity no more than the faces do), the colours and part
	# indices baked, and the code that unwraps and bakes
	key = cache.Key(MISSILE)
	key.meshes(parts)
	key.add([size, LENGTH, PIECE, GAP, LEAST, MARGIN, sorted(LAYOUT.get("markings", {}).get("seams", [])), EVEN],
		{name: list(c) for name, c in COLOURS.items()}, {o.name: o.pass_index for o in parts})
	key.code(bakes, baked, unwrap, pieces, evened, packed, parted, stretched, islands.unfolded, islands.flat_faces, islands.folded, islands.astray, islands.narrowest, islands.outline, radius_at, painting.spread, painting.onward)
	made = cache.fetch(folder, MISSILE, key, parts, lambda: bakes(parts, size))
	shade = made["shade"].astype(np.float64)
	normal = made["normal"].astype(np.float64) * 2 - 1
	albedo = made["albedo"].astype(np.float64)
	where = made["where"].astype(np.float64)
	part = made["part"].astype(np.float64)
	covered = part > 0   # texels a face reaches, and their margins, by the part bake's one sample: the normals' many fall short of unit length across a crease
	steps = []
	for a, b in ((where[:, 1:], where[:, :-1]), (where[1:], where[:-1])):
		d = np.linalg.norm(a - b, axis=-1)
		steps.append(d[(d > 0) & (d < 0.01)])
	texel = float(np.median(np.concatenate(steps))) / INCH   # the atlas's usual texel on the missile, inches
	if keep:   # the bakes kept for a look at the paint without Blender: --bakes FILE.npz
		np.savez_compressed(keep, albedo=albedo, shade=shade, where=where, normal=normal, part=part, texel=texel, centre=CG)
	# a round with a surface map (layout.<round>.surface) keeps its occlusion
	# there, and its colour is the paint's alone: in both it would shade twice
	layout, index = dict(LAYOUT, wear=dict(value(FACTS["layout"]["wear"]), **value(LAYOUT.get("wear", {})))), np.rint(part).astype(int)
	mapped = "surface" in LAYOUT
	edged = lambda values, looks: painting.edged(layout, CG, values, looks, where, index, texel)
	out = painting.colour(layout, CG, edged(albedo, {n: c[:3] for n, c in COLOURS.items()}), np.ones_like(shade) if mapped else shade, where, normal, index, np.full(shade.shape, texel))
	# texels no part covers: the paint, so the atlas's smaller mip levels bleed no black into the edges
	out[~covered] = np.asarray(COLOURS["paint"][:3])
	from PIL import Image
	# JPEG at quality 90, full colour resolution: a quarter of the PNG's size for a mean error of a level,
	# the paint's mottle and grain being what lossless PNG compresses worst
	path = Path(tempfile.mkdtemp()) / f"{MISSILE}.jpg"
	Image.fromarray((painting.encoded(out[::-1]) * 255 + 0.5).astype(np.uint8)).save(path, "JPEG", quality=90, subsampling=0)
	image = bpy.data.images.load(str(path))
	image.pack()
	image.name = "paint"
	for name, m in MATERIALS.items():
		if name == "glass":
			continue
		nodes = m.node_tree.nodes
		texture = nodes.new("ShaderNodeTexImage")
		texture.image = image
		m.node_tree.links.new(texture.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
	if mapped:
		surface = painting.surface(layout, CG, edged(finished(albedo, covered), LAYOUT["surface"]["finishes"]), shade, where, index)
		surface[~covered] = (1, *LAYOUT["surface"]["finishes"]["paint"])
		surfaced(surface)


def finished(albedo, covered):
	# Each texel's (roughness, metalness), layout.<round>.surface finishes by
	# the material whose colour was baked there: read off the colour, so the
	# bakes need no pass of their own and those already cached still serve
	given = LAYOUT["surface"]["finishes"]
	names = [n for n in MATERIALS if n != "glass"]
	missing = sorted(set(names) - set(given))
	if missing:
		raise SystemExit(f"layout.{MISSILE}.surface: no finish for {', '.join(missing)}")
	colours = np.array([COLOURS[n][:3] for n in names])
	for i, a in enumerate(names):
		for j, b in enumerate(names[:i]):
			if np.abs(colours[i] - colours[j]).max() < 0.002 and given[a] != given[b]:
				raise SystemExit(f"layout.{MISSILE}: {a} and {b} share a colour, so their surfaces cannot be told apart")
	nearest = np.zeros(covered.shape, int)
	nearest[covered] = np.linalg.norm(albedo[covered][:, None] - colours[None], axis=-1).argmin(1)
	return np.array([given[n] for n in names], float)[nearest]


def surfaced(surface):
	# One image worn by every material but the glass: its green the roughness,
	# its blue the metalness, and its red the occlusion, which the glTF exporter
	# reads from the Occlusion input of a group of this name
	from PIL import Image
	path = Path(tempfile.mkdtemp()) / f"{MISSILE}-surface.jpg"
	Image.fromarray((surface[::-1] * 255 + 0.5).astype(np.uint8)).save(path, "JPEG", quality=92, subsampling=0)
	image = bpy.data.images.load(str(path))
	image.colorspace_settings.name = "Non-Color"
	image.pack()
	image.name = "surface"
	group = bpy.data.node_groups.get("glTF Material Output") or bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
	if "Occlusion" not in group.interface.items_tree:
		group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	for name, m in MATERIALS.items():
		if name == "glass":
			continue
		nodes, links = m.node_tree.nodes, m.node_tree.links
		texture, split, output = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeSeparateColor"), nodes.new("ShaderNodeGroup")
		texture.image, output.node_tree = image, group
		links.new(texture.outputs["Color"], split.inputs["Color"])
		links.new(split.outputs["Green"], nodes["Principled BSDF"].inputs["Roughness"])
		links.new(split.outputs["Blue"], nodes["Principled BSDF"].inputs["Metallic"])
		links.new(split.outputs["Red"], output.inputs["Occlusion"])


def bakes(parts, size):
	# The atlas's UVs (unwrap()) and Cycles' bakes on them, as their pixels
	# (rows from the atlas's bottom): the ambient occlusion, the normals in
	# the missile's axes, each material's colour, each texel's place and the
	# part it lies on (its pass index), each island's carried on round it
	# (painting.spread(), painting.onward())
	unwrap(parts, size)
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = 32
	scene.world = scene.world or bpy.data.worlds.new("world")
	scene.world.light_settings.distance = 4 * INCH   # ambient occlusion within the fins' and fittings' reach, not the far side of the body
	shade = baked("AO", size, parts)[..., 0]
	normal = baked("NORMAL", size, parts, normal_space="OBJECT")[..., :3]
	scene.cycles.samples = 1

	def colour(m, nodes):
		rgb = nodes.new("ShaderNodeRGB")
		rgb.outputs[0].default_value = COLOURS[m.name]
		return rgb.outputs[0]

	albedo = baked("albedo", size, parts, emit=colour)[..., :3]
	where = baked("where", size, parts, emit=lambda m, nodes: nodes.new("ShaderNodeNewGeometry").outputs["Position"])[..., :3]
	part = baked("part", size, parts, emit=lambda m, nodes: nodes.new("ShaderNodeObjectInfo").outputs["Object Index"])[..., 0]
	source = painting.spread(part > 0.5, MARGIN)
	where = painting.onward(where, part > 0.5, source)

	def carried(texels):
		out = texels.reshape(size * size, -1)[source].reshape(texels.shape)
		out[source < 0] = 0
		return out

	return {"where": where, **{name: carried(texels) for name, texels in (("shade", shade), ("normal", normal), ("albedo", albedo), ("part", part))}}


def measured(name):
	# The sizes each distant stage stands in below (stages), which claude/scripts/air/stagemeasure.py measures
	# in the game into the shipped data file once the build is done: carried over, they are what the last
	# model measured, so measure again after changing a model or a distant stage
	path = HERE.parent.parent / "web/src/assets" / name
	stages = json.loads(path.read_text()).get("stages") if path.exists() else None
	if stages: print(f"{name}: the shipped stage sizes kept, {stages}; measure them again with claude/scripts/air/stagemeasure.py")
	return {"stages": stages} if stages else {}


def main():
	folder, keep = option("--cache"), option("--bakes")
	out = [a for a in ARGS[1:] if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	body()
	for kind in ("canards", "wings", "fins"):
		spec = LAYOUT.get(kind)
		if not spec:
			continue
		for which in ROLLS:
			fin(kind[:-1], which, spec)
			if kind == "wings" and "rollerons" in LAYOUT:
				rolleron(which, LAYOUT["rollerons"])
	fittings()
	if "--whole" not in sys.argv:   # --whole keeps them: every part a closed solid, for test_build's probes
		cull()
	if "--draft" not in sys.argv:
		paint(folder, keep)
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False)
	# where the missile sits on its launcher: the top of the body at the
	# station layout.mount gives (its forward lug's, or the launcher's middle)
	mount = LAYOUT["mount"] if "mount" in LAYOUT else min(LAYOUT["lugs"])
	points = {
		"length": round(LENGTH * INCH, 5), "diameter": round(2 * RADIUS * INCH, 5),
		"nose": exported(point(0)), "exit": exported(point(LENGTH)), "gravity": exported(point(CG)),
		"mount": exported(point(mount, RADIUS)),
		"lugs": [exported(point(s, RADIUS)) for s in sorted(LAYOUT["lugs"])],
	}
	document = {"frame": {"origin": {"station": CG, "about": "on the axis at the centre of gravity; stations are inches aft of the nose's tip"}},
		"joints": dict(sorted(JOINTS.items())), "points": points, **measured(f"{MISSILE}.json")}
	Path(out[1]).write_text(json.dumps(document, indent="\t") + "\n")


main()
