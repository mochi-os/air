# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds our own F/A-18C (claude/plans/air-fa18c.md) from nothing on each run:
# every number comes from facts.json, whose entries cite their sources, and
# from the outlines views.py traces out of the NASA figures. It never opens the
# old model or anything under apps/air/downloads.
#
# Writes the model as glTF binary and its points file (the plan's Contract):
# true metres in the engine's axes (x forward, y up, z starboard), origin at FS
# 456, WL 105, BL 0, each moving part a node on its hinge, at rest with no
# rotation.
#
# With a third path it also writes the features file: named points and curves
# on the model, each with the node it rides on, that the photo match
# (verify/photos.py) and the facts check compare.
#
# --draft leaves out the paint (the atlas and its ambient-occlusion bake), for
# quick looks at the shape. --cache DIR keeps the atlases' UVs and bakes there
# between builds, each under a key of everything it comes from (../cache.py),
# and takes them from there when nothing they come from has changed: the jet's
# and the stores' each on its own. --facts FILE builds from another facts file.
# --keys FILE writes the keys the atlases would bake under, and stops.
#
# usage: blender -b --factory-startup --python-use-system-env -P build.py -- OUT.glb OUT.json [FEATURES.json] [--draft] [--cache DIR] [--facts FILE] [--keys FILE]
import heapq, json, math, re, sys
from contextlib import contextmanager
from pathlib import Path

import bmesh
import numpy as np
import bpy
from mathutils import Matrix, Quaternion, Vector
from mathutils.geometry import tessellate_polygon
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import cache  # noqa: E402
import burner  # noqa: E402
import finish  # noqa: E402
import hidden  # noqa: E402
import cockpit as detailed  # noqa: E402  (the detailed cockpit's pieces, for the simple one)
ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []


def option(name):
	# An option's value (--name VALUE), taken out of ARGS; None if not given
	if name not in ARGS:
		return None
	i = ARGS.index(name)
	value = ARGS[i + 1]
	del ARGS[i : i + 2]
	return value


FACTS = json.loads(Path(option("--facts") or HERE / "facts.json").read_text())
LAYOUT = FACTS["layout"]
# Traced by views.py from the NASA figures (run fetch.py and views.py first)
TRACED = json.loads((HERE / "references" / "sections.json").read_text())["sections"]
PROFILES = json.loads((HERE / "references" / "profiles.json").read_text())
INCH = 0.0254
# The plan's origin (Contract, Frame): the research jets' centre of gravity, rounded
ORIGIN = {"station": 456, "waterline": 105}

# Blender works z up; the glTF exporter turns its (x, y, z) into (x, z, -y).
# So here x is forward, y port and z up, and the exported frame is the
# engine's: x forward, y up, z starboard.
FORWARD, PORT, UP = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
AFT, DOWN = -FORWARD, -UP
# A joint driven straight in radians: half a turn either way covers every throw (the nosewheel's 75 deg among
# them), and the engine wraps a wheel's roll into one turn, since a schedule holds at its ends.
IDENTITY = [[-math.pi, -math.pi], [math.pi, math.pi]]
# The gap a moving part keeps from what it passes, in (check.py SEAM)
SEAM = 0.1


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def at(station, waterline, buttline):
	# A point given in the jet's stations, inches, buttline positive to starboard
	return Vector(((ORIGIN["station"] - station) * INCH, -buttline * INCH, (waterline - ORIGIN["waterline"]) * INCH))


def exported(vector):
	# A point or direction in the engine's frame
	return [round(vector.x, 5), round(vector.z, 5), round(-vector.y, 5)]


def side_name(side):
	return "left" if side < 0 else "right"


# NACA 65A sections (facts.json "airfoils", TR-84's tables). Another thickness
# takes the ordinate-to-thickness ratios interpolated between the tabulated
# forms, as TR-84's cross plots do; above 5% the 5% ratios hold.
def airfoil(thickness):
	table = FACTS["airfoils"]
	forms = {float(key): ys for key, ys in table["thickness"].items()}
	keys = sorted(forms)
	t = min(max(thickness, keys[0]), keys[-1])
	low = max(key for key in keys if key <= t)
	high = min(key for key in keys if key >= t)
	weight = 0 if high == low else (t - low) / (high - low)
	return [(x / 100, ((a / low) * (1 - weight) + (b / high) * weight) * thickness / 100)
		for x, a, b in zip(table["x"], forms[low], forms[high])]


STATIONS = [x / 100 for x in FACTS["airfoils"]["x"]]


def half(section, x):
	# Half-thickness at chord fraction x, linear between the table's stations
	for (x0, y0), (x1, y1) in zip(section, section[1:]):
		if x0 <= x <= x1:
			return y0 + (y1 - y0) * (x - x0) / ((x1 - x0) or 1)
	return 0.0


class Surface:
	# A lifting surface of streamwise sections on a straight leading edge.
	# Moving u inches along the span moves the leading edge by `span` x u
	# (span's lateral part is the planform's unit, so u is the planform
	# distance) and aft by u x tan(sweep). Thicknesses are (root, tip), or
	# [(u, percent)] knots held past their ends; aft is the chord's direction
	# (turned from straight aft by a surface's toe).
	def __init__(self, root, span, sweep, chords, thicknesses, length, aft=None):
		self.root, self.span, self.sweep = root, span, math.tan(math.radians(sweep))
		self.chords, self.length = chords, length
		self.thicknesses = thicknesses if isinstance(thicknesses, list) else [(0.0, thicknesses[0]), (length, thicknesses[1])]
		self.aft = (aft or AFT).normalized()
		self.up = self.aft.cross(span).normalized()
		if self.up.dot(UP) < 0:
			self.up = -self.up
		# how far the upper skin stands above the airfoil, inches, at (span
		# station, chord fraction), or None (the wing's root, root_lift()),
		# the span stations every piece puts a ring at as well, and lines
		# across the span (each a function of the span station giving its
		# chord fraction, or None where it has none) every piece draws
		self.lift, self.rings, self.lines = None, (), ()

	def station(self, u):
		f = u / self.length
		chord = self.chords[0] + (self.chords[1] - self.chords[0]) * f
		thickness = between(self.thicknesses, u)
		leading = self.root + self.span * (u * INCH) + AFT * (u * self.sweep * INCH)
		return leading, chord, thickness

	def point(self, u, x, side=0.0, scale=1.0):
		# x chord fraction; side -1 lower, 0 chord plane, 1 upper surface. A
		# scale under 1 shortens the chord from its trailing end, the section
		# still a whole airfoil (a rounded corner, Surface.piece)
		leading, chord, thickness = self.station(u)
		chord *= scale
		y = half(airfoil(thickness), x) * side
		lift = self.lift(u, x) * side if side > 0 and self.lift else 0.0
		return leading + self.aft * (x * chord * INCH) + self.up * ((y * chord + lift) * INCH)

	def piece(self, spans, chord, steps=6, end=None, extra=(), back=None):
		# The part between span stations spans[0]..spans[1] and chord fractions
		# chord[0]..chord[1], closed at every cut. end, a function of the span
		# station, is the share of the chord a rounded corner leaves (1 where
		# none), and extra adds span stations for its rings; back, a function
		# of the span station, the chord fraction its aft edge stands at there
		# in place of chord[1] (the table's stations before it kept, so a
		# neighbouring piece shares their corners)
		start, stop = chord
		xs = sorted({start, stop} | {x for x in STATIONS if start < x < stop})
		# the surface's own lines (Surface.lines): the table's station nearest
		# each in the piece's middle follows it ring by ring, where it stays
		# within half a step of that station, so the skin runs through the
		# line rather than across it (the root's spar joint, between the
		# stations at 55 and 60%, stood up to 0.15 in over the facets)
		follow = {}
		middle = (spans[0] + spans[1]) / 2
		for line in self.lines:
			x = line(middle)
			if x is None or len(xs) < 3:
				continue
			k = min(range(1, len(xs) - 1), key=lambda k: abs(xs[k] - x))
			if k not in follow or abs(xs[k] - x) < abs(xs[k] - follow[k](middle)):
				follow[k] = line
		us = {spans[0] + (spans[1] - spans[0]) * i / steps for i in range(steps + 1)} | {u for u in extra if spans[0] < u < spans[1]}
		# the surface's own rings (Surface.rings), each an inch or more from
		# the piece's, so no strip between two rings is a sliver
		us = sorted(us | {u for u in self.rings if spans[0] < u < spans[1] and min(abs(u - v) for v in us) >= 1.0})
		rings = []
		for u in us:
			scale = end(u) if end else 1.0
			at_ = list(xs) if back is None else xs[:-1] + [back(u)]
			for k, line in follow.items():
				x = line(u)
				if x is not None and abs(x - xs[k]) <= min(xs[k] - xs[k - 1], xs[k + 1] - xs[k]) / 2 and at_[k - 1] < x < at_[k + 1]:
					at_[k] = x
			if at_[-1] <= at_[-2]:
				raise SystemExit(f"Surface.piece: its aft edge at {u:.1f} in out lies ahead of the table's station {at_[-2]}")
			rings.append([self.point(u, x, 1, scale) for x in at_] + [self.point(u, x, -1, scale) for x in reversed(at_)])
		return loft(rings)

	def rounded(self, radius):
		# The trailing corner at the tip (span station self.length) rounded
		# to radius inches, tangent to the tip and the trailing edge: the
		# share of the chord each station keeps, and the round's span stations
		length = self.length
		tip = length * self.sweep + self.chords[1]
		slope = (tip - self.chords[0]) / length          # the trailing edge's aft run per inch out
		cos = 1 / math.sqrt(1 + slope * slope)
		middle = length - radius                          # the round's centre, inches out
		behind = self.chords[0] + middle * slope - radius / cos   # and inches aft of the root's leading edge
		begins = middle - radius * slope * cos            # where it leaves the trailing edge

		def end(u):
			if u <= begins:
				return 1.0
			chord = self.station(u)[1]
			return (behind + math.sqrt(max(0.0, radius * radius - (u - middle) ** 2)) - u * self.sweep) / chord

		# rings evenly round the arc, so they crowd where it turns to meet the tip
		start = math.atan(slope)
		return end, [middle + radius * math.sin(-start + (math.pi / 2 + start) * k / 12) for k in range(13)]

	def panel(self, spans, cuts):
		# The fixed part between span stations spans[0]..spans[1], less the
		# hinged surfaces: cuts is a list of (span range, chord fraction, edge)
		# with edge "front" (a leading-edge flap) or "back". A range ending
		# within a seam of the part's own end runs to it: the span's figure and
		# the flaps' (layout.surfaces) differ by 0.002 in at the tip, which
		# left a slice that thin, the full chord long, over the flap's and the
		# aileron's ends
		breaks = sorted({spans[0], spans[1]} | {b for reach, _, _ in cuts for b in reach if spans[0] + SEAM < b < spans[1] - SEAM})
		pieces = []
		for a, b in zip(breaks, breaks[1:]):
			middle = (a + b) / 2
			front = max([x for reach, x, edge in cuts if edge == "front" and reach[0] <= middle <= reach[1]], default=0.0)
			back = min([1 - x for reach, x, edge in cuts if edge == "back" and reach[0] <= middle <= reach[1]], default=1.0)
			pieces.append(self.piece((a, b), (front, back), steps=max(1, round((b - a) / 20))))
		return merge(pieces)


def loft(rings):
	# Quads between consecutive closed rings of equal length, and an n-gon
	# over each end
	vertices = [v for ring in rings for v in ring]
	n = len(rings[0])
	faces = []
	for r in range(len(rings) - 1):
		a, b = r * n, (r + 1) * n
		faces += [(a + i, a + (i + 1) % n, b + (i + 1) % n, b + i) for i in range(n)]
	last = (len(rings) - 1) * n
	faces += [tuple(range(n - 1, -1, -1)), tuple(range(last, last + n))]
	return vertices, faces


def band(rings):
	# Quads between consecutive closed rings of equal length, open at both
	# ends (loft() closes them)
	vertices, faces = loft(rings)
	return vertices, faces[:-2]


def outward(mesh):
	# A closed mesh's faces turned out: reversed if its signed volume is negative
	vertices, faces = mesh
	volume = sum(Vector(vertices[f[0]]).dot(Vector(vertices[f[i]]).cross(Vector(vertices[f[i + 1]]))) for f in faces for i in range(1, len(f) - 1))
	return mesh if volume > 0 else (vertices, [tuple(reversed(f)) for f in faces])


def merge(pieces):
	# Meshes as one; a piece may carry a finish per face (a material's name,
	# None for the node's own), and then so does the whole
	vertices, faces, finishes = [], [], []
	for piece in pieces:
		vs, fs = piece[0], piece[1]
		offset = len(vertices)
		vertices += vs
		faces += [tuple(i + offset for i in f) for f in fs]
		finishes += piece[2] if len(piece) > 2 else [None] * len(fs)
	if any(finishes):
		return vertices, faces, finishes
	return vertices, faces


def finished(mesh, name):
	# A mesh with every face in one finish
	return mesh[0], mesh[1], [name] * len(mesh[1])


class Bend:
	# The wing bent up by 1 g of lift (layout.flex): a cantilever from the
	# LEX-wing junction, its lift along the span as the chord and its
	# stiffness as the chord times the section's depth squared (a box as wide
	# as the chord and as deep as the airfoil), streamwise sections rigid, so
	# the bend sets no twist. at(u) gives the rise, inches up the wing's
	# normal, and the slope, radians, u the surface's planform distance out;
	# the tip at the planform's end rises layout.flex.rise
	def __init__(self, surface, root, rise, steps=800):
		self.surface, self.root, self.end = surface, root, surface.length
		h = (self.end - root) / steps
		self.us = [root + h * i for i in range(steps + 1)]
		chords = [surface.station(u)[1] for u in self.us]
		depths = [surface.station(u)[2] / 100 * c for u, c in zip(self.us, chords)]
		# shear and moment from the tip in, then the slope and the rise out
		shear, moment = [0.0] * (steps + 1), [0.0] * (steps + 1)
		for i in range(steps - 1, -1, -1):
			shear[i] = shear[i + 1] + (chords[i] + chords[i + 1]) / 2 * h
			moment[i] = moment[i + 1] + (shear[i] + shear[i + 1]) / 2 * h
		curvature = [m / (c * d * d) for m, c, d in zip(moment, chords, depths)]
		slopes, heights = [0.0], [0.0]
		for i in range(steps):
			slopes.append(slopes[-1] + (curvature[i] + curvature[i + 1]) / 2 * h)
			heights.append(heights[-1] + (slopes[i] + slopes[i + 1]) / 2 * h)
		scale = rise / heights[-1]
		self.slopes, self.heights = [s * scale for s in slopes], [z * scale for z in heights]
		self.lateral = Vector((0, surface.span.y, 0)).normalized()
		self.side, self.up = surface.span.normalized(), surface.up.copy()
		self.axis = self.side.cross(self.up).normalized()   # a positive turn about it lifts the outboard side

	def out(self, p):
		# A point's planform distance out, inches
		return (p - self.surface.root).dot(self.lateral) / INCH

	def at(self, u):
		if u <= self.root:
			return 0.0, 0.0
		if u >= self.end:
			return self.heights[-1] + self.slopes[-1] * (u - self.end), self.slopes[-1]
		f = (u - self.root) / (self.end - self.root) * (len(self.us) - 1)
		i = min(int(f), len(self.us) - 2)
		k = f - i
		return self.heights[i] + (self.heights[i + 1] - self.heights[i]) * k, self.slopes[i] + (self.slopes[i + 1] - self.slopes[i]) * k

	def moved(self, p):
		# Where 1 g of lift takes a point of the wing: its section raised and
		# turned about the section's line in the chord plane
		rise, slope = self.at(self.out(p))
		h = (p - self.surface.root).dot(self.up)
		return p + self.up * (rise * INCH) + (self.up * (math.cos(slope) - 1) - self.side * math.sin(slope)) * h


MATERIALS = {}
OWN = {}   # materials carrying a texture of their own (the simple cockpit's swatches), by name: the paint's atlas leaves them alone
# Linear base colours. The paint bake replaces paint's and team's with the atlas
# (layout.paint); lights is the unlit formation strips' cream (layout.formation
# colour; the engine lights them at night); burner the afterburner
# duct's soot, sRGB about 28 (the engine sets its glow); stores the pylons',
# tanks' and launchers' grey, the airframe's lower grey (layout.paint lower:
# the real ones carry the airframe's paint), plain: they stay out of the atlas;
# port, starboard, strobe and tail the lamps' lenses, each its glass's colour
# unlit (layout.lights lenses colours; the engine lights each with its own
# light), plain too.
# The landing gear's finishes (layout.paint gear: white, rubber, chrome, hub)
# share the paint's atlas: their colour, shaded, in place of the greys
def linear(srgb):
	c = np.asarray(srgb, float) / 255
	return tuple(float(v) for v in np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)) + (1,)


# The glass (layout.glass): the canopy's clear acrylic and the windscreen's
# gold. Each pane's base colour is its face-on transmission per channel in
# linear light: its measured colour at the share its two faces pass face on
# (2n/(n^2+1) for the plastic's refractive index n, the index written as the
# material's IOR, KHR_materials_ior); the engine lets through less as the line
# of sight grows shallower, by Fresnel's equations for that index (game/model.ts
# pane). The alpha, the share a pane stops face on, is for viewers that draw
# glass as one opacity. The windscreen's reflection is coloured (layout.glass
# reflection), written as the material's specular colour
# (KHR_materials_specular), which glaze lays over all the pane returns; the
# canopy's is white, which the exporter leaves out.
INDEX = LAYOUT["glass"]["index"]
FACE = 2 * INDEX / (INDEX * INDEX + 1)
GLASS = {name: tuple(c * FACE for c in LAYOUT["glass"][name]) for name in ("glass", "windscreen")}
REFLECTION = {"glass": (1.0, 1.0, 1.0), "windscreen": tuple(LAYOUT["glass"]["reflection"])}
COLOURS = {"paint": (0.42, 0.45, 0.48, 1), "team": (0.42, 0.45, 0.48, 1),
	**{name: t + (round(1 - sum(t) / 3, 3),) for name, t in GLASS.items()},
	"lights": linear(LAYOUT["formation"]["colour"]), "burner": (0.012, 0.011, 0.010, 1), "display": (0.05, 0.08, 0.05, 1),
	"stores": linear(LAYOUT["paint"]["lower"]), "red": linear(LAYOUT["scoop"]["red"]),
	**{name: linear(c) for name, c in LAYOUT["lights"]["lenses"]["colours"].items()}}
# the finishes the atlas paints in a colour of their own, shaded: the
# landing gear's (layout.paint gear) and the red of the cabin scoop's parts
# (layout.scoop red): every material but the glass, lights, burner and
# displays takes the atlas, so none reads as plastic (#83)
FINISHES = dict(LAYOUT["paint"]["gear"], red=LAYOUT["scoop"]["red"])
COLOURS.update({name: linear(c) for name, c in FINISHES.items()})
ATLASED = ("paint", "team") + tuple(FINISHES)   # the materials the atlas paints
# The skin's inside: its back faces, seen from the seat round the canopy's
# rim, its bow and the sills, and through any opening, in the cockpit's
# lusterless black (layout.panel finishes black; MIL-C-8779E lays the canopy
# and windshield framing FS 37038), not the outside's paint lit from behind.
# Written, linear, into the material's extras as `lining`, which the engine
# draws on every back face (game/model.ts lined)
LINING = {"paint": LAYOUT["panel"]["finishes"]["colours"]["black"]}


def material(name):
	if name in OWN:
		return OWN[name]
	if name not in MATERIALS:
		m = bpy.data.materials.new(name)
		m.use_nodes = True
		m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = COLOURS[name]
		m.diffuse_color = COLOURS[name]
		if name in LINING:
			m["lining"] = [round(c, 5) for c in linear(LINING[name])[:3]]
		if name in GLASS:
			# the exporter writes alpha from the shader's Alpha input, never
			# from the colour's fourth value: set there, it marks the
			# material see-through (alphaMode BLEND)
			m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = COLOURS[name][3]
			m.node_tree.nodes["Principled BSDF"].inputs["Specular Tint"].default_value = REFLECTION[name] + (1,)
			# clear glass by glTF's own terms (KHR_materials_transmission), which
			# also carries the IOR: the exporter writes an index only beside
			# transmission, volume or a specular colour, and the canopy's is white
			m.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 1.0
			m.node_tree.nodes["Principled BSDF"].inputs["IOR"].default_value = INDEX
			m.surface_render_method = "BLENDED"
		MATERIALS[name] = m
	return MATERIALS[name]


NODES, HINGES, JOINTS = {}, {}, {}
# The contract's landmarks (points file), in the model frame
LANDMARKS = {}
# The features file's points and curves the photo match measures the model
# by (verify/photos.py), each with the node it rides on: name to (point, node)
# and name to ([points], node)
MARKS, CURVES = {}, {}
RESTED = {}   # {node: matrix taking a point as the part stands extended to where it rests}
PROBE = []   # the stowed probe's tip
SURFACES = {}
BENDING = {}   # each wing's bend under load, for the stores hung under it
TOPLINE, KEELLINE = [], []


def node(name, parent=None, hinge=None, mesh=None, paint="paint", inside=False, out=None, uvs=None):
	# An object at `hinge` (world space). Its mesh's vertices are given in
	# world space and stored relative to the hinge. Every ancestor rests
	# unrotated, so a child's location is its hinge less its parent's.
	# `inside`: an open shell seen from within (a well), its faces turned in
	# once tidy() has turned them out; `out`: (a point, a direction) an open
	# shell's face nearest the point faces, the shell turned whole to it
	# (tidy() picks a side by the face furthest from the middle, which for a
	# skin ending in a long duct can be the duct's); `uvs`: one (u, v) a face,
	# all its corners there, laid before anything tidies the faces
	if hinge is None:
		hinge = HINGES[parent].copy() if parent else Vector()
	data = None
	if mesh:
		# a mesh is (vertices, faces), or (vertices, faces, a material per face,
		# None for `paint`)
		vertices, faces = mesh[0], mesh[1]
		paints = [n or paint for n in mesh[2]] if len(mesh) > 2 else [paint] * len(faces)
		data = bpy.data.meshes.new(name)
		data.from_pydata([v - hinge for v in vertices], [], faces)
		names = sorted(set(paints))
		for n in names:
			data.materials.append(material(n))
		for polygon, n in zip(data.polygons, paints):
			polygon.material_index = names.index(n)
		if uvs is not None:
			layer = data.uv_layers.new(name="UVMap")
			for polygon, uv in zip(data.polygons, uvs):
				for loop in polygon.loop_indices:
					layer.data[loop].uv = uv
		data.validate()
		tidy(data)
		if name == "fuselage":
			rounded_off(data, hinge)
		if inside:
			data.flip_normals()
		if out is not None:
			point, direction = out[0] - hinge, out[1]
			nearest = min(data.polygons, key=lambda f: (f.center - point).length)
			if nearest.normal.dot(direction) < 0:
				data.flip_normals()
	obj = bpy.data.objects.new(name, data)
	bpy.context.scene.collection.objects.link(obj)
	if parent:
		obj.parent = NODES[parent]
	obj.location = hinge - (HINGES[parent] if parent else Vector())
	NODES[name], HINGES[name] = obj, hinge.copy()
	return obj


def tidy(data):
	# Welds coincident vertices, turns every face outward, and shades smooth
	# but for edges sharper than 35 degrees (leading and trailing edges, cuts).
	# Blender's turn guesses the outside, and the guess can go either way on a
	# closed shape: it turned the right LEX wholly inward while its mirror image
	# came out right, and the bake then shaded it from inside. A closed island
	# is turned by the volume it encloses instead (sealed())
	bm = bmesh.new()
	bm.from_mesh(data)
	bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
	bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
	inward = [faces for faces in sealed(bm) if enclosure(faces) < 0]
	for faces in inward:
		bmesh.ops.reverse_faces(bm, faces=faces)
	if inward:
		print(f"tidy: {data.name}: {len(inward)} closed {'island' if len(inward) == 1 else 'islands'} turned outward")
	bm.to_mesh(data)
	bm.free()
	data.shade_smooth()
	data.set_sharp_from_angle(angle=math.radians(35))


def rounded_off(data, hinge):
	# The nacelles' shoulders (ROUNDED) shaded as the round they are: the
	# loft's columns take each in turns of 36-41 deg, past tidy()'s 35, and it
	# stood as a hard line along the nacelle
	bm = bmesh.new()
	bm.from_mesh(data)
	for edge in bm.edges:
		middle = (edge.verts[0].co + edge.verts[1].co) / 2 + hinge
		station, waterline, out = ORIGIN["station"] - middle.x / INCH, ORIGIN["waterline"] + middle.z / INCH, abs(middle.y) / INCH
		if len(edge.link_faces) == 2 and ROUNDED["from"] < station < ROUNDED["to"] and out > ROUNDED["out"] and waterline > ROUNDED["above"] \
				and edge.calc_face_angle() < math.radians(ROUNDED["angle"]):
			edge.smooth = True
	bm.to_mesh(data)
	bm.free()


def sealed(bm):
	# A bmesh's closed islands, each a list of faces: faces joined across
	# their edges, every edge of the island shared by exactly two of them
	seen, out = set(), []
	for start in bm.faces:
		if start in seen:
			continue
		island, stack, closed = [], [start], True
		seen.add(start)
		while stack:
			f = stack.pop()
			island.append(f)
			for e in f.edges:
				if len(e.link_faces) != 2:
					closed = False
				for g in e.link_faces:
					if g not in seen:
						seen.add(g)
						stack.append(g)
		if closed:
			out.append(island)
	return out


def enclosure(faces):
	# The signed volume a closed island's faces enclose: positive where they
	# face outward. Taken about the island's own middle, so a part far from
	# its hinge loses no precision to the sum
	middle = sum((v.co for f in faces for v in f.verts), Vector()) / sum(len(f.verts) for f in faces)
	volume = 0.0
	for f in faces:
		corners = [v.co - middle for v in f.verts]
		for i in range(1, len(corners) - 1):
			volume += corners[0].dot(corners[i].cross(corners[i + 1])) / 6
	return volume


def joint(name, axis, arm, want, drive, keys, motion="rotate"):
	# Records a joint. The axis is turned so that a positive angle moves `arm`
	# (from the hinge toward the moving part) toward `want`, or a positive
	# slide moves along `want`.
	axis = axis.normalized()
	if (axis.cross(arm).dot(want) if motion == "rotate" else axis.dot(want)) < 0:
		axis = -axis
	if motion == "rotate" and len(keys) > 2:
		# a solved schedule's turns, each read within a half turn: unwrapped, so
		# no neighbouring keys stand a whole turn apart (the side braces' did, at
		# gear 0.75-0.80, and spun a full turn backwards between them)
		turns = np.unwrap([k[1] for k in keys])
		keys = [[k[0], round(float(t), 4)] for k, t in zip(keys, turns)]
	JOINTS[name] = {"motion": motion, "axis": exported(axis), "drive": drive, "keys": keys}


# The bend's reach: node to (rotation, translation, slope) of the bend joints
# above it at 1 g, for each node the wing's bend moves (wing() and bent())
FLEX = {}
LOAD = [[-3.0, -3.0], [7.5, 7.5]]   # the lift's load factor, NATOPS's limits, to the bend's share of 1 g
STILL = (Matrix.Identity(3), Vector(), 0.0)


def carried(name):
	# The bend joints' move at 1 g above a node, the nearest that has one
	obj = NODES.get(name) if name else None
	while obj is not None:
		if obj.name in FLEX:
			return FLEX[obj.name]
		obj = obj.parent
	return STILL


def flex_joint(name, bend, point, parent=None):
	# A bend joint at `point` in the wing's chord plane: it turns about the
	# streamwise axis and slides up the wing's normal so that, with any bend
	# joint above it, it carries its children as 1 g of lift carries that
	# point; the keys scale it with the load
	R0, t0, slope0 = carried(parent)
	rise, slope = bend.at(bend.out(point))
	turn = slope - slope0
	R = Matrix.Rotation(turn, 3, bend.axis)
	slide = (point + bend.up * (rise * INCH) - t0 - R0 @ point).dot(R0 @ bend.up)
	node(name, parent=parent, hinge=point)
	JOINTS[name] = {"motion": "bend", "axis": exported(bend.axis), "direction": exported(bend.up), "drive": "load",
		"keys": [[load, round(turn * load, 7), round(slide * load, 7)] for load, _ in LOAD]}
	FLEX[name] = (R0 @ R, R0 @ (point - R @ point + bend.up * slide) + t0, slope)


def bent(name, bend):
	# Gives a node's mesh the bend as the shape key "flex": what 1 g of lift
	# does to it beyond what the bend joints above it carry, in the node's own
	# frame; the "load" drive sets its weight
	obj = NODES[name]
	R, t, _ = carried(name)
	hinge = HINGES[name]
	obj.shape_key_add(name="Basis", from_mix=False)
	key = obj.shape_key_add(name="flex", from_mix=False)
	key.value = 0.0   # at rest: Blender 5 weights a new key 1, which bent every view and bake to 1 g
	for i, v in enumerate(obj.data.vertices):
		p = v.co + hinge
		key.data[i].co = v.co + R.transposed() @ (bend.moved(p) - (R @ p + t))
	morphs = {"flex": {"drive": "load", "keys": LOAD}}
	if name in JOINTS:
		JOINTS[name]["morphs"] = morphs
	else:
		JOINTS[name] = {"motion": "morph", "morphs": morphs}
	BENDS[name] = bend


BENDS = {}   # node to the bend its shape key follows (the features file's morphs)


def flexed(name, p):
	# A point's shape-key move on its node, as bent() gives the mesh
	if name not in BENDS:
		return None
	R, t, _ = carried(name)
	return R.transposed() @ (BENDS[name].moved(p) - (R @ p + t))


def leading_sweep(quarter, aspect, taper):
	# Leading-edge sweep of a straight-tapered planform from its quarter-chord sweep
	return math.degrees(math.atan(math.tan(math.radians(quarter)) + (4 / aspect) * 0.25 * (1 - taper) / (1 + taper)))


# Span stations the wing's pieces ring at besides their own where its root's
# upper skin stands above the airfoil (layout.wing root): every 2 in to BL 60,
# 4 in to 100 and 6 in to 136, so the lift's run along the span is drawn in
# short straight stretches, not chords 20 in long
ROOT_RINGS = tuple(float(u) for u in list(range(42, 60, 2)) + list(range(60, 100, 4)) + list(range(100, 137, 6)))


def root_lift(lines, u, x):
	# How far the inner wing's upper skin stands above its airfoil near the
	# root (layout.wing root), inches, at span station u and chord fraction x:
	# each line's chord fraction and lift along the span, monotone cubics
	# through its points (smooth()), then across the chord a monotone cubic
	# through none at the leading edge, each line's lift at its chord fraction
	# and none at the trailing edge; none outside lines["from"] to lines["to"]
	if not lines["from"] <= u < lines["to"]:
		return 0.0
	knots = [(0.0, 0.0)] + [(between(xs, u), smooth(lifts, u)) for xs, lifts in lines["lines"]] + [(1.0, 0.0)]
	return smooth(knots, x)


def rooted(surface):
	# The root's lines for root_lift() from layout.wing root: each point's
	# chord fraction and its height over the airfoil (surface, its lift not
	# yet set). Past the FS 433 joint's outer end the front line takes the
	# LEX's aft edge's lift (layout.lex aft) and then the spar's, and past
	# the flap gap's outer end that line keeps its share of the spar's;
	# inboard the front and spar lines ease to layout's lifts at the root's
	# end, the flap gap's holds its innermost
	r = LAYOUT["wing"]["root"]

	def read(points):
		# each point's span station, chord fraction and lift: the station
		# whose upper skin, lifted to the point's height along the surface's
		# up, stands at the point's buttline. The up tilts outboard with the
		# anhedral, and the root's skin stands 8-9 in over the chord plane,
		# so that station lies about 0.25 in inboard of the buttline
		out = []
		for fs, wl, bl in sorted(points, key=lambda p: p[2]):
			u = bl
			for _ in range(12):
				leading, chord, _ = surface.station(u)
				x = (fs - (ORIGIN["station"] - leading.x / INCH)) / chord
				skin = surface.point(u, x, 1)
				lift = (wl - (ORIGIN["waterline"] + skin.z / INCH)) / surface.up.z
				miss = abs(skin.y / INCH + surface.up.y * lift) - bl
				if abs(miss) < 1e-4:
					break
				u -= miss
			else:
				raise SystemExit(f"layout.wing root: no span station puts the skin at FS {fs}, BL {bl}")
			out.append((u, x, lift))
		return out

	front, spar, hinge = read(r["front"]), read(r["spar"]), read(r["hinge"])
	aft = read(LAYOUT["lex"]["aft"]["points"])
	end = r["end"]
	start = r["inboard"]["buttline"]
	carried = [(u, d) for u, _, d in aft if u > front[-1][0]]
	lifts_front = [(start, r["inboard"]["front"])] + [(u, d) for u, _, d in front] + carried + [(u, d) for u, _, d in spar if u > carried[-1][0]] + [(end, 0.0)]
	lifts_spar = [(start, r["inboard"]["spar"])] + [(u, d) for u, _, d in spar]
	share = hinge[-1][2] / smooth(lifts_spar, hinge[-1][0])
	lifts_hinge = [(start, hinge[0][2])] + [(u, d) for u, _, d in hinge] + [(u, share * d) for u, _, d in spar if u > hinge[-1][0]] + [(end, 0.0)]
	return {"from": start, "to": end, "lines": [
		([(u, x) for u, x, _ in front], lifts_front),
		([(u, x) for u, x, _ in spar], lifts_spar + [(end, 0.0)]),
		([(u, x) for u, x, _ in hinge], lifts_hinge)]}


ROOT = {}   # each side's root lines (rooted()), for the record


def wing(side):
	name = side_name(side)
	w = FACTS["wing"]
	semispan = value(FACTS["reference"]["span"]) * 12 / 2
	# the photos' anhedral, the jet parked (layout.wing), where cr201687 has -3 deg
	dihedral = math.tan(math.radians(LAYOUT["wing"]["dihedral"]))
	root_chord, tip_chord = value(w["root"]), value(w["tip"])
	taper = tip_chord / root_chord
	sweep = leading_sweep(value(w["sweep"]), value(w["aspect"]), taper)
	# The theoretical root on the centreline: its leading edge back from the
	# mean aerodynamic chord's (tp209033 table 1), its chord plane through the
	# layout's waterline at the LEX junction, falling outboard with the anhedral
	mean = (semispan / 3) * (1 + 2 * taper) / (1 + taper)
	leading = value(FACTS["reference"]["leading"]) - mean * math.tan(math.radians(sweep))
	plane = LAYOUT["wing"]
	root = at(leading, plane["value"] - plane["buttline"] * dihedral, 0)
	span = Vector((0, -side, dihedral))
	# Thickness: cr3608's 5% at wing station 56.876 and 3.5% from 145.390 out
	# to the tip, linear between and held inboard
	airfoils = w["airfoil"]
	thickness = [(56.876, value(airfoils["root"])), (145.39, value(airfoils["middle"])), (semispan, value(airfoils["tip"]))]
	surface = Surface(root, span, sweep, (root_chord, tip_chord), thickness, semispan)
	# the root's upper skin where the photos put it (layout.wing root), above
	# the airfoil, and the rings that draw it
	ROOT[name] = rooted(surface)
	surface.lift = lambda u, x, lines=ROOT[name]: root_lift(lines, u, x)
	surface.rings = ROOT_RINGS
	# its lines drawn through, as root_lift() lays each line's lift at its
	# chord fraction within the root's reach
	reach = ROOT[name]
	surface.lines = tuple((lambda u, xs=xs: between(xs, u) if reach["from"] <= u < reach["to"] else None) for xs, _ in reach["lines"])
	# the bend under load (layout.flex), from the LEX-wing junction
	flex = LAYOUT["flex"]
	bend = Bend(surface, flex["root"], flex["rise"])
	spans = LAYOUT["surfaces"]
	fold = value(w["fold"])
	# the leading-edge flaps' backs on the hinge line the photos from above
	# show (layout.hinge leading), where cr201687's area would put them 3.5-5
	# in behind it
	inner_lef = outer_lef = LAYOUT["hinge"]["leading"]["value"]
	# the flaps' and ailerons' fronts on the hinge line the photos show
	# (layout.hinge), where cr201687's areas would put the flaps' about 5 in
	# behind it and the ailerons' about 1 in ahead
	tef = 1 - LAYOUT["hinge"]["value"]
	aileron = tef
	inside = 40.0   # the root buried in the fuselage
	# the aileron starts inboard of the fold line: the inner panel stops at its
	# hinge there, and that part of it folds with the outer panel. There the
	# inner panel's aft edge runs streamwise, parallel to the fold's axis, a
	# seam ahead of the aileron's hinge at its inner end: the aileron's hinge
	# line sweeps aft going out, and turned about the fold its nose would
	# swing into an edge that followed it
	stub = spans["aileron"][0]
	lead = lambda u: ORIGIN["station"] - surface.station(u)[0].x / INCH
	edge = lead(stub) + (1 - aileron) * surface.station(stub)[1] - SEAM
	# its back cut on the hinge line from the flap's inner end to the
	# aileron's, so the slot between the flap and the aileron stays open
	# behind it, as the photos show sky through it (layout.surfaces)
	node(f"wing_inner_{name}", mesh=merge([surface.panel((inside, stub), [(spans["lef"]["inner"], inner_lef, "front"), ((spans["tef"][0], stub), tef, "back")]),
		surface.piece((stub, fold), (inner_lef, 1 - aileron), steps=1, back=lambda u: (edge - lead(u)) / surface.station(u)[1])]))
	bent(f"wing_inner_{name}", bend)

	def hinged(joint_name, reach, x, part, arm, want, drive, parent=None, paint="paint"):
		# a hinged surface, under a bend joint at its hinge line's middle
		# that carries it with the bend (flex_<surface>), the rest of the bend
		# in its shape key
		a, b = surface.point(reach[0], x), surface.point(reach[1], x)
		flex_joint(f"flex_{joint_name}", bend, surface.point((reach[0] + reach[1]) / 2, x), parent)
		node(joint_name, parent=f"flex_{joint_name}", hinge=a, mesh=surface.piece(reach, part, steps=max(1, round((reach[1] - reach[0]) / 20))), paint=paint)
		joint(joint_name, b - a, arm, want, drive, IDENTITY)
		bent(joint_name, bend)

	hinged(f"flap_leading_inner_{name}", spans["lef"]["inner"], inner_lef, (0, inner_lef), FORWARD, DOWN, "slat")
	hinged(f"flap_trailing_{name}", spans["tef"], 1 - tef, (1 - tef, 1), AFT, DOWN, f"trailing.{name}")
	# The outer panel folds about the fold line, carrying its flap and aileron,
	# as far as the photos fold it (layout.fold): NATOPS's folded span holds at
	# any angle past 90 deg, where the panel's foot stands outermost. Its
	# hinge runs along the upper skin's peak over the fold line, so the outer
	# panel's root face swings up clear of the inner panel's
	_, chord_, thickness_ = surface.station(fold)
	peak = max(y for _, y in airfoil(thickness_)) * chord_
	a, b = (surface.point(fold, x) + surface.up * (peak * INCH) for x in (0, 1))
	outer = surface.panel((fold, semispan), [(spans["lef"]["outer"], outer_lef, "front"), (spans["aileron"], aileron, "back")])
	high = math.radians(LAYOUT["fold"]["angle"])
	# under a bend joint at the fold line's leading end in the chord plane, on
	# the bend's streamwise axis: the bend carries the hinge above it as it
	# carries the skin there, and the fold line rides the bend unbroken
	flex_joint(f"flex_wing_{name}", bend, surface.point(fold, 0))
	node(f"wing_{name}", parent=f"flex_wing_{name}", hinge=a)
	joint(f"wing_{name}", b - a, Vector((0, -side, 0)), UP, "fold", [[0, 0], [1, round(high, 4)]])
	node(f"wing_outer_{name}", parent=f"wing_{name}", hinge=a, paint="team", mesh=outer)
	bent(f"wing_outer_{name}", bend)
	hinged(f"flap_leading_outer_{name}", spans["lef"]["outer"], outer_lef, (0, outer_lef), FORWARD, DOWN, "slat", parent=f"wing_{name}")
	hinged(f"aileron_{name}", spans["aileron"], 1 - aileron, (1 - aileron, 1), AFT, DOWN, f"aileron.{name}", parent=f"wing_{name}")
	SURFACES[f"wing_{name}"] = surface
	BENDING[name] = bend
	LANDMARKS[f"wingtip_leading_{name}"] = surface.point(semispan, 0)
	LANDMARKS[f"wingtip_trailing_{name}"] = surface.point(semispan, 1)
	MARKS[f"wingtip_leading_{name}"] = (surface.point(semispan, 0), f"flap_leading_outer_{name}")
	# the tip's trailing corner is the aileron's, which runs to the tip; at the
	# fold the photos see the flap's outboard trailing corner
	MARKS[f"wingtip_trailing_{name}"] = (surface.point(semispan, 1), f"aileron_{name}")
	MARKS[f"fold_trailing_{name}"] = (surface.point(spans["tef"][1], 1), f"flap_trailing_{name}")
	MARKS[f"lex_wing_{name}"] = (surface.point(spans["lef"]["inner"][0], 0), f"flap_leading_inner_{name}")
	for key, reach_, part in (("inner", spans["lef"]["inner"], "flap_leading_inner"), ("outer", spans["lef"]["outer"], "flap_leading_outer")):
		CURVES[f"wing_leading_{key}_{name}"] = ([surface.point(reach_[0] + (reach_[1] - reach_[0]) * i / 12, 0) for i in range(13)], f"{part}_{name}")
	CURVES[f"wingtip_{name}"] = ([surface.point(semispan, x) for x in (0, 0.25, 0.5, 0.75, 1)], f"wing_outer_{name}")
	# the flap's and aileron's fronts on the lower surface, where the photos
	# from below see the hinge line (layout.hinge)
	for part, reach_, share in (("flap_trailing", spans["tef"], tef), ("aileron", spans["aileron"], aileron)):
		CURVES[f"hinge_{part}_{name}"] = ([surface.point(reach_[0] + (reach_[1] - reach_[0]) * i / 8, 1 - share, -1) for i in range(9)], f"{part}_{name}")
	underwing(side, surface, spans["aileron"], aileron, bend)
	return {"lef": [inner_lef, outer_lef], "tef": tef, "aileron": aileron}


def underwing(side, surface, reach, aileron, bend):
	# The fairing under each outer panel (layout.wing_fairing): pointed at
	# both ends in plan, widest at its middle; a blunt nose reaching its depth
	# within `nose` inches, that depth to the aileron's hinge, where it ends
	# square; behind it a shallower tail piece on the aileron, tapering to its
	# aft tip. Rounded sections hung from the wing's lower surface (half an
	# inch into it); both fold and flex with the panel, the tail moves with
	# the aileron
	name = side_name(side)
	place = LAYOUT["wing_fairing"]
	(f0, w0, b0), (f1, w1, b1) = place["front"], place["aft"]
	lower = built([f"wing_outer_{name}", f"aileron_{name}"])
	# the aileron's hinge on the lower surface where the fairing crosses it
	a, b = surface.point(reach[0], 1 - aileron, -1), surface.point(reach[1], 1 - aileron, -1)
	across = (b1 - (-a.y / INCH * side)) / ((-b.y + a.y) / INCH * side)
	hinge = (ORIGIN["station"] - a.lerp(b, across).x / INCH)

	def section(station, depth):
		u = (station - f0) / (f1 - f0)
		half = max(0.05, place["width"] / 2 * math.sin(math.pi * min(max(u, 0.0), 1.0)) ** 0.5)
		middle = b0 + (b1 - b0) * u
		hit = lower.ray_cast(at(station, 60.0, side * middle), UP)[0]
		if hit is None:
			raise SystemExit(f"no wing above fairing_wing_{name} at FS {station:.1f}")
		top = ORIGIN["waterline"] + hit.z / INCH + 0.5
		return [at(station, top - (depth + 0.5) * math.sin(math.pi * k / 8), side * (middle - half * math.cos(math.pi * k / 8))) for k in range(9)]

	steps = int(math.ceil((hinge - 0.3 - f0) / 1.5))
	body = [section(f0 + (hinge - 0.3 - f0) * i / steps, place["depth"] * ease(min(1.0, (hinge - 0.3 - f0) * i / steps / place["nose"]))) for i in range(steps + 1)]
	steps = int(math.ceil((f1 - hinge - 0.3) / 1.5))
	tail = [section(hinge + 0.3 + (f1 - hinge - 0.3) * i / steps, max(0.05, place["tail"] * (1 - i / steps) ** 0.8)) for i in range(steps + 1)]
	for part, rings, parent in (("wing", body, f"wing_{name}"), ("aileron", tail, f"aileron_{name}")):
		node(f"fairing_{part}_{name}", parent=parent, hinge=rings[0][4], mesh=outward(loft(rings)))
		bent(f"fairing_{part}_{name}", bend)


def stabilator(side):
	name = side_name(side)
	s = FACTS["stabilator"]
	place = LAYOUT["stabilator"]
	root_chord, tip_chord = value(s["root"]), value(s["tip"])
	exposed = value(s["exposed"]) * 12 / 2
	taper = tip_chord / root_chord
	aspect = (value(s["exposed"]) * 12) ** 2 / (value(s["area"]) * 144)
	sweep = leading_sweep(value(s["sweep"]), aspect, taper)
	span = Vector((0, -side, math.tan(math.radians(value(s["dihedral"])))))
	root = at(place["value"], place["waterline"], side * place["buttline"])
	airfoils = value(s["airfoil"])
	surface = Surface(root, span, sweep, (root_chord, tip_chord), (airfoils["root"], airfoils["tip"]), exposed)
	# The spindle is not published: provisionally through the exposed panel's
	# mean-chord quarter point, square to the centreline in the panel's plane
	mean = (exposed / 3) * (1 + 2 * taper) / (1 + taper)
	chord = root_chord * (2 / 3) * (1 + taper + taper * taper) / (1 + taper)
	quarter = surface.station(mean)[0] + AFT * (0.25 * chord * INCH)
	pivot = Vector((quarter.x, root.y, root.z))
	# cr201687's planform is the theoretical one; the tip's trailing corner is
	# rounded (layout.stabilator_corner). The corner landmarks stay where the
	# edges' lines meet, as the photos are marked
	end, round_ = surface.rounded(value(LAYOUT["stabilator_corner"]))
	node(f"stabilator_{name}", hinge=pivot, mesh=surface.piece((0, exposed), (0, 1), steps=8, end=end, extra=round_))
	LANDMARKS[f"stabilator_tip_leading_{name}"] = surface.point(exposed, 0)
	LANDMARKS[f"stabilator_tip_trailing_{name}"] = surface.point(exposed, 1)
	MARKS[f"stabilator_tip_leading_{name}"] = (surface.point(exposed, 0), f"stabilator_{name}")
	MARKS[f"stabilator_tip_trailing_{name}"] = (surface.point(exposed, 1), f"stabilator_{name}")
	CURVES[f"stabilator_leading_{name}"] = ([surface.point(exposed * i / 8, 0) for i in range(9)], f"stabilator_{name}")
	trailing = sorted({exposed * i / 8 for i in range(9)} | set(round_))
	CURVES[f"stabilator_trailing_{name}"] = ([surface.point(u, 1, 0, end(u)) for u in trailing], f"stabilator_{name}")
	joint(f"stabilator_{name}", span, AFT, DOWN, f"stabilator.{name}", IDENTITY)


SEAT = (0.5, 12.0, 2.0)   # inches a part mounted on the skin reaches into it, above its foot it is cast down from, and between the points of its foot (fin())


def fairing(name, side, surface, skin, span, corner):
	# The riveted fairing along a fin's root on its outboard side (layout.fin
	# fairing): its upper edge runs up the leading edge from the root's corner
	# to the photos' top line and aft along it on the fin's face, standing
	# `step` off the face (eased in from the leading edge to the line's
	# second point); its foot stands on the nacelle at the photos' buttlines;
	# each section straight from edge to foot, closed inside the fin and the
	# skin along the fin's face carried down to the skin (closed straight from
	# edge to foot, a slab stood off the canted fin over an open crevice, its
	# floor black in the bake). Behind the band's last top point the plate
	# (aft) carries on to the rudder's lower leading corner (`corner`): a
	# `seam` step in where the band ends, then its upper edge eased in to
	# within `step` of the fin's face and its foot on the fin root's line the
	# photos cast, so it ends on the fin with no face standing aft (ended
	# square at the band's end, a wedge stood 5.3 in off the fin there).
	# Returns its front foot, where the leading edge meets the skin
	place = LAYOUT["fin"]["fairing"]
	plate = place["aft"]
	top = [tuple(p) for p in place["top"]]
	line = top + [tuple(p) for p in plate["top"]]
	# the foot on the band's buttlines, then on the fin root's line the photos
	# cast from where it turns in behind the band (stepped in at the band's
	# end instead, the band's last section stood 2 in proud of the plate's)
	foot = [tuple(p) for p in place["foot"] if p[0] < plate["foot"][0][0]] + [tuple(p) for p in plate["foot"]]
	face = built([f"fin_{name}"])
	under = built([f"fin_{name}", f"fin_root_{name}"])   # what the plate lies on, down to the skin
	low, high = surface.point(0, 0), surface.point(value(FACTS["fin"]["height"]), 0)

	def source(v):
		return ORIGIN["station"] - v.x / INCH, ORIGIN["waterline"] + v.z / INCH, -v.y / INCH

	(f0, w0, _), (f1, w1, _) = source(low), source(high)
	outward = Vector((0, -side, 0))   # Blender's y is to port
	start, band, end = f0, top[-1][0], source(corner)[0] - plate["clear"]
	steps = int(math.ceil((band - start) / 2.0))
	stations = [(start + (band - start) * i / steps, False) for i in range(steps + 1)]
	# rings every half inch, which the foot's turn in behind the band needs
	count = int(math.ceil((end - band) / 0.5))
	stations += [(band + (end - band) * i / count, True) for i in range(count + 1)]

	def ring(station, aft):
		edge = low.lerp(high, (station - f0) / (f1 - f0))   # the leading edge at this station
		height = float(np.interp(station, [p[0] for p in line], [p[1] for p in line]))
		if source(edge)[1] <= height:
			upper = edge
		else:
			origin = at(station, height, side * 90.0)
			upper = face.ray_cast(origin, -outward)[0]
			if upper is None:
				raise SystemExit(f"fin_{name}'s face not found at FS {station:.1f}")
		stand = place["step"] * ease((station - top[0][0]) / (top[1][0] - top[0][0]))
		bl = float(np.interp(station, [p[0] for p in foot], [p[1] for p in foot]))
		if aft:
			# the upper edge eased in from the band's end, less the seam, to
			# its stand-off at the plate's aft end
			k = ease((station - band) / (end - band))
			stand = place["step"] - plate["seam"] + (plate["step"] - place["step"] + plate["seam"]) * k
		hits = crossings(skin, at(station, 160.0, side * bl), DOWN)
		if not hits:
			raise SystemExit(f"no skin beneath fin_{name}'s fairing at FS {station:.1f}")
		lower = at(station, 160.0 - hits[0], side * bl)
		if upper.z < lower.z:
			# the skin stands above the fin's root here (the deck's
			# shoulders at the leading edge): the section closes on the skin
			upper = lower.copy()
		outer = upper + outward * (stand * INCH)
		# inside: just within the fin's face (on the leading edge itself
		# where the fin has no thickness), down that face to half an inch
		# under the skin
		inset = 0.3 * ease((station - start) / 6.0)
		inner = upper - outward * (inset * INCH)
		depth = (inner.z - lower.z) / INCH + 0.5
		root = inner - span * (depth / span.z * INCH)
		section = [outer.lerp(lower, k / 8) for k in range(9)]
		if aft:
			# the plate lies on the fin and its root all the way down: where
			# the straight line to the photos' foot runs inside them, it
			# stands its own thickness off their face instead, its foot down
			# that face as far as the skin
			def off(p):
				hit = under.ray_cast(p + outward * (40.0 * INCH), -outward)[0]
				return hit + outward * (plate["step"] * INCH) if hit is not None and (p - hit).dot(outward) < plate["step"] * INCH else p

			section = [off(p) for p in section]
			for _ in range(3):   # the face leans, so each step down it moves the foot in, and the skin under it
				hits = crossings(skin, Vector((lower.x, section[-1].y, at(station, 160.0, 0).z)), DOWN)
				if hits:
					section[-1] = off(Vector((lower.x, section[-1].y, at(station, 160.0 - hits[0], 0).z)))
			lower = section[-1]
		return [inner] + section + [lower + DOWN * (0.5 * INCH), root]

	rings = [ring(station, aft) for station, aft in stations]
	vertices, faces = loft(rings)
	# faces out: the outer face's quad at mid-length outboard
	n = len(rings[0])
	middle = (len(rings) // 2) * n
	a, b, c = (Vector(vertices[middle + k]) for k in (2, 3, n + 3))
	if (b - a).cross(c - a).dot(outward) < 0:
		faces = [tuple(reversed(f)) for f in faces]
	node(f"fin_fairing_{name}", mesh=(vertices, faces))
	return rings[0][9]   # the front section's foot


def fin(side):
	name = side_name(side)
	f = FACTS["fin"]
	place = LAYOUT["fin"]
	cant = math.radians(value(f["cant"]))
	span = Vector((0, -side * math.sin(cant), math.cos(cant)))
	root = at(place["root"]["station"], place["root"]["waterline"], side * place["root"]["buttline"])
	root_chord, tip_chord, height = value(f["root"]), value(f["tip"]), value(f["height"])
	sweep = math.degrees(math.atan(math.tan(math.radians(value(f["sweep"]))) + 0.25 * (root_chord - tip_chord) / height))
	airfoils = value(f["airfoil"])
	# toed out: the chord turned so the leading edge stands outboard of the trailing edge
	toe = math.radians(value(f["toe"]))
	aft = AFT * math.cos(toe) + PORT * (side * math.sin(toe))
	# the trailing edge where the photos put it, ahead of the cited chords' end
	trim = place["trim"]["value"]
	surface = Surface(root, span, sweep, (root_chord - trim, tip_chord - trim), (airfoils["root"], airfoils["tip"]), height, aft=aft)
	# the rudder's outline as the photos read it (layout.rudder): its lower
	# and upper edges along the span and its hinge line at one share of the
	# chord, its trailing edge the fin's
	measured = LAYOUT["rudder"]
	spans = (measured["span"][0] * height, measured["span"][1] * height)
	rudder = 1 - measured["hinge"]
	node(f"fin_{name}", hinge=root, mesh=surface.panel((0, height), [(spans, rudder, "back")]))
	# The root's section carried straight down the fin's plane to SEAT[0]
	# inches inside the built skin, as a fixed part of its own (the fin keeps
	# its cited root, height and area): the photos show the fin and the
	# rudder's lower end standing on the fuselage all along the root
	# (dvids9820808, dvids8842845), while the root is a straight chord at WL
	# 122.5-125 over a deck that falls away aft, so the background showed
	# through beneath it, 5.2 in by the rudder (the user's report). Each point
	# is cast down from SEAT[1] inches above the root, outside the skin
	# The root's section at every airfoil station and every SEAT[2] inches of
	# chord between, on the straight edges the fin's own root ring has there,
	# so the foot follows the deck (with the airfoil's stations alone, 11 in
	# apart, the foot's straight runs stood up to 0.9 in out of it)
	xs = sorted({0.0, 1.0} | {x for x in STATIONS if 0 < x < 1})
	dense = sorted(set(xs) | set(np.linspace(0.0, 1.0, int(math.ceil((root_chord - trim) / SEAT[2])) + 1).tolist()))

	def edge(x, face):
		j = min(max(int(np.searchsorted(xs, x, side="right")) - 1, 0), len(xs) - 2)
		f = (x - xs[j]) / (xs[j + 1] - xs[j])
		return surface.point(0, xs[j], face).lerp(surface.point(0, xs[j + 1], face), f)

	ring = [edge(x, 1) for x in dense] + [edge(x, -1) for x in reversed(dense)]
	skin = built(["fuselage"])
	foot = []
	for point in ring:
		hits = crossings(skin, point + span * (SEAT[1] * INCH), -span)
		if not hits:
			raise SystemExit(f"no skin beneath fin_{name}'s root")
		foot.append(point - span * ((max(hits[0] - SEAT[1], 0.0) + SEAT[0]) * INCH))
	# closed across its foot face by face from one side of the section to the
	# other, so the closing faces follow the skin (one face over the whole
	# foot bridged the deck's curve and stood out of it)
	vertices, faces = loft([foot, ring])
	k = len(dense)
	faces = faces[:-2] + [faces[-1]] + [(i, i + 1, 2 * k - 2 - i, 2 * k - 1 - i) for i in range(k - 1)]
	node(f"fin_root_{name}", hinge=root, mesh=(vertices, faces))
	corner = fairing(name, side, surface, skin, span, surface.point(spans[0], 1 - rudder))
	# the antenna pods on the trailing edge below the tip (layout.pods), each
	# straddling the fin on its plane at its waterline; the upper one's blunt
	# end is a landmark
	def on_fin(station, waterline, face, out=0.0):
		# the point of the fin's face (1 or -1) at a station and waterline,
		# `out` inches off it
		level = height - (place["tip"]["waterline"] - waterline) / math.cos(cant)
		lead, trail = surface.point(level, 0), surface.point(level, 1)
		x = (at(station, 0, 0).x - lead.x) / (trail.x - lead.x)
		# past the trailing edge, the fin's plane
		q = surface.point(level, x, face) if x < 1 else lead.lerp(trail, x)
		return q + surface.up * (face * out * INCH)

	pieces = []
	for k, p in enumerate(sided(p, name) for p in LAYOUT["pods"]["list"]):
		waterline = p["waterline"]
		pieces.append(faced_pod(p, on_fin, outboard_face(on_fin, side)) if "faces" in p else aerial_pod(p, on_fin))
		if k == 0:
			MARKS[f"pod_aft_{name}"] = (on_fin(p["aft"], waterline, 1), f"pod_{name}")
	pieces += fin_covers(LAYOUT["pods"], on_fin, side)
	node(f"pod_{name}", mesh=merge(pieces))
	a, b = surface.point(spans[0], 1 - rudder), surface.point(spans[1], 1 - rudder)
	node(f"rudder_{name}", hinge=a, mesh=surface.piece(spans, (1 - rudder, 1), steps=3), paint="team")
	joint(f"rudder_{name}", b - a, AFT, PORT, "rudder", IDENTITY)
	LANDMARKS[f"fin_tip_leading_{name}"] = surface.point(height, 0)
	LANDMARKS[f"fin_tip_trailing_{name}"] = surface.point(height, 1)
	MARKS[f"fin_tip_leading_{name}"] = (surface.point(height, 0), f"fin_{name}")
	MARKS[f"fin_tip_trailing_{name}"] = (surface.point(height, 1), f"fin_{name}")
	# the root's leading corner as the photos mark it: where the leading
	# edge, its fairing's front, meets the skin
	MARKS[f"fin_root_leading_{name}"] = (corner, f"fin_fairing_{name}")
	CURVES[f"fin_leading_{name}"] = ([surface.point(height * i / 8, 0) for i in range(9)], f"fin_{name}")
	CURVES[f"fin_trailing_{name}"] = ([surface.point(spans[1] + (height - spans[1]) * i / 6, 1) for i in range(7)], f"fin_{name}")
	CURVES[f"rudder_trailing_{name}"] = ([surface.point(spans[0] + (spans[1] - spans[0]) * i / 4, 1) for i in range(5)], f"rudder_{name}")
	return rudder


def between(knots, x):
	# Linear between (x, value) knots, held flat past the ends
	knots = sorted(knots)
	if x <= knots[0][0]:
		return knots[0][1]
	for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
		if x <= x1:
			return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
	return knots[-1][1]


def smoothed(values, stations):
	# A profile traced from the scanned figure steps a whole pixel at a time
	# (0.4 to 0.9 in): every inch or so where the line is steep, and only every
	# 10 to 30 in where it is nearly level, where read pixel by pixel it would
	# make ledges in the skin. The drawn line crosses from one pixel row to the
	# next where the trace steps, so it runs through the middle of each step
	# (halfway between the rows, halfway between the stations), and a step that
	# comes straight back (a row the line only grazes) cancels out; a Gaussian
	# over 4 in irons the corners at those middles. It eases in over FS 72 to
	# 88, so the nose, steep out of the apex, keeps its traced line; the cited
	# sections at FS 70, 85 and 107 fix its heights either way
	values = np.array(values, float)
	stations = np.array(stations, float)
	good = np.isfinite(values)
	first, last = np.nonzero(good)[0][[0, -1]]
	knots = [(stations[first], values[first])]
	for i in range(first + 1, last + 1):
		if good[i] and good[i - 1] and values[i] != values[i - 1]:
			knots.append(((stations[i - 1] + stations[i]) / 2, (values[i - 1] + values[i]) / 2))
	knots.append((stations[last], values[last]))
	line = np.interp(stations, [k[0] for k in knots], [k[1] for k in knots])
	reach = 12
	kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / 4.0) ** 2)
	kernel /= kernel.sum()
	ironed = np.convolve(np.pad(line, reach, mode="edge"), kernel, mode="valid")
	weight = np.clip((stations - 72) / 16, 0, 1)
	weight = weight * weight * (3 - 2 * weight)
	return list(np.where(good, values * (1 - weight) + ironed * weight, np.nan))


SMOOTHED = {}


def profile(kind, station):
	# The HATP side's top or keel line, or the top view's half-width, at a station
	view = "side" if kind in ("top", "keel") else "top"
	table = PROFILES[view]
	if (view, kind) not in SMOOTHED:
		SMOOTHED[(view, kind)] = smoothed(table[kind], table["stations"])
	values = SMOOTHED[(view, kind)]
	stations = table["stations"]
	i = min(max(int(station) - stations[0], 0), len(stations) - 2)
	a, b = values[i], values[i + 1]
	return a + (b - a) * (station - stations[i])


def resample(chain, n):
	# n points evenly spaced along a polyline
	lengths = [0.0]
	for (x0, y0), (x1, y1) in zip(chain, chain[1:]):
		lengths.append(lengths[-1] + math.hypot(x1 - x0, y1 - y0))
	out, j = [], 0
	for i in range(n):
		target = lengths[-1] * i / (n - 1)
		while j < len(lengths) - 2 and lengths[j + 1] < target:
			j += 1
		f = (target - lengths[j]) / ((lengths[j + 1] - lengths[j]) or 1)
		out.append((chain[j][0] + (chain[j + 1][0] - chain[j][0]) * f, chain[j][1] + (chain[j + 1][1] - chain[j][1]) * f))
	return out


HALF = 33   # points on each half-section, top centreline to keel


def destaired(chain, sigma=1.0):
	# A traced half-outline (top centreline to keel) with its pixel steps
	# smoothed out: points every 0.25 in along it, each moved to the Gaussian
	# mean of its neighbours (sigma in inches along the outline), with the
	# outline's mirror image beyond each centreline end so they stay on it.
	# Resampled raw, a point landing on a step's riser rather than its tread
	# moves by up to the step, 0.1-0.4 in, and the skin between the sections
	# carries the jitter as bumps
	length = sum(math.hypot(x1 - x0, y1 - y0) for (x0, y0), (x1, y1) in zip(chain, chain[1:]))
	dense = np.array(resample(chain, max(8, int(length / 0.25) + 1)))
	reach = int(3 * sigma / 0.25)
	head = dense[1:reach + 1][::-1] * [-1, 1]
	tail = dense[-reach - 1:-1][::-1] * [-1, 1]
	padded = np.concatenate([head, dense, tail])
	kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) * 0.25 / sigma) ** 2)
	kernel /= kernel.sum()
	smoothed = np.stack([np.convolve(padded[:, axis], kernel, mode="valid") for axis in (0, 1)], 1)
	return [tuple(p) for p in smoothed]


def shape(station):
	# A traced section's starboard half (both drawn halves averaged), the LEX
	# cut off where it leaves the body, normalised to unit height above the
	# keel and unit half-width. Returns (points, body half-width in inches).
	outline = TRACED[str(station)]["outline"]
	top = max(range(len(outline)), key=lambda i: outline[i][1])
	bottom = min(range(len(outline)), key=lambda i: outline[i][1])
	ring = outline[top:] + outline[:top]
	cut = (bottom - top) % len(outline)
	chains = [ring[: cut + 1], list(reversed(ring[cut:] + ring[:1]))]
	tip = max(outline, key=lambda p: abs(p[0]))
	halves = []
	if station < 253:
		# no LEX: the whole outline
		body = abs(tip[0])
		for chain in chains:
			halves.append(resample(destaired([(abs(x), y) for x, y in chain]), HALF))
	else:
		# The LEX leaves the body near its tip's height: the body's own
		# half-width is the widest point well away from it, and the outline
		# runs straight down the wall across the LEX's root (lex() builds the
		# blade), so no stub of it is left on the body
		band = [p for p in outline if abs(p[1] - tip[1]) >= 12]
		body = max(abs(p[0]) for p in band)
		for chain in chains:
			chain = [(abs(x), y) for x, y in chain]
			kept = [p for p in chain if p[0] <= body + 0.3 and not (p[0] > body - 2.5 and tip[1] - 5 <= p[1] <= tip[1] + 14)]
			halves.append(resample(destaired(kept), HALF))
	points = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(*halves)]
	height = max(y for _, y in points)
	width = max(x for x, _ in points)
	return [(x / width, y / height) for x, y in points], width


def circle():
	return [(math.sin(math.pi * i / (HALF - 1)), (1 + math.cos(math.pi * i / (HALF - 1))) / 2) for i in range(HALF)]


def smooth(knots, x):
	# A monotone cubic through (x, value) knots (Fritsch-Carlson), held flat
	# past the ends: no overshoot, no kinks
	knots = sorted(knots)
	xs, ys = [k[0] for k in knots], [k[1] for k in knots]
	if x <= xs[0]:
		return ys[0]
	if x >= xs[-1]:
		return ys[-1]
	n = len(xs)
	d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
	m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
	for i in range(n - 1):
		if d[i] == 0:
			m[i] = m[i + 1] = 0.0
		else:
			a, b = m[i] / d[i], m[i + 1] / d[i]
			if a * a + b * b > 9:
				t = 3 / math.sqrt(a * a + b * b)
				m[i], m[i + 1] = t * a * d[i], t * b * d[i]
	i = max(k for k in range(n - 1) if xs[k] <= x)
	h = xs[i + 1] - xs[i]
	t = (x - xs[i]) / h
	return (ys[i] * (2 * t ** 3 - 3 * t ** 2 + 1) + m[i] * h * (t ** 3 - 2 * t ** 2 + t)
		+ ys[i + 1] * (-2 * t ** 3 + 3 * t ** 2) + m[i + 1] * h * (t ** 3 - t ** 2))


def settled(knots, x):
	# smooth(), at rest at both ends: what a mechanism does as it starts and stops
	knots = sorted(map(tuple, knots))
	first, last = knots[0], knots[-1]
	reach = last[0] - first[0]
	return smooth([(first[0] - reach, first[1]), *knots, (last[0] + reach, last[1])], x)


def faired(knots, slack):
	# The knots (x, value) moved within their slack (one per knot, in the
	# value's units; 0 holds a knot) to bend least: the smallest sum, over
	# each inner knot, of the square of the slope's change there per unit of
	# x between its neighbours' midpoints. A line forced through every knot
	# of a photo trace copies the trace's noise as bends of alternating sign
	# (the nacelles' bottom aft of the main gear doors bent 3-10 deg every
	# 8-20 in); within the photos' uncertainty the fairest line is
	# taken instead. A convex quadratic over a box, solved by projected
	# gradient descent from the knots as given
	knots = sorted(knots)
	x = np.array([k[0] for k in knots], float)
	y0 = np.array([k[1] for k in knots], float)
	slack = np.asarray(slack, float)
	n = len(x)
	if n < 3 or not slack.any():
		return [(float(a), float(b)) for a, b in zip(x, y0)]
	h = np.diff(x)
	# the slope's change at each inner knot as a linear map of the values
	D = np.zeros((n - 2, n))
	for i in range(1, n - 1):
		w = 1.0 / math.sqrt((x[i + 1] - x[i - 1]) / 2)
		D[i - 1, i - 1] += w / h[i - 1]
		D[i - 1, i] -= w / h[i - 1] + w / h[i]
		D[i - 1, i + 1] += w / h[i]
	# over the free knots alone, the held ones constants (spaced 4 in, they
	# would slow the descent for the free ones 12-20 in apart)
	H = D.T @ D
	free = slack > 0
	Hf = H[np.ix_(free, free)]
	g = H[np.ix_(free, ~free)] @ y0[~free]
	step = 1.0 / max(np.linalg.eigvalsh(Hf).max(), 1e-12)
	low, high = (y0 - slack)[free], (y0 + slack)[free]
	z = y0[free].copy()
	for _ in range(50000):
		z = np.clip(z - step * (Hf @ z + g), low, high)
	y = y0.copy()
	y[free] = z
	return [(float(a), float(b)) for a, b in zip(x, y)]


FORE = {}


def forebody():
	# What every forebody ring is made from: the cited sections' sizes
	# (TM-101724 to FS 184, the traced TP-3111 sections beyond) and shapes,
	# the HATP profiles that carry the run between them, the nosecone's
	# drooped axis, and the canopy's located points (layout.canopy), which
	# the top line is bent to pass through
	sections = {r["station"]: r for r in FACTS["sections"]}
	shapes = {70: (circle(), sections[70]["width"] / 2)}
	for station in (107, 142, 184, 253, 296, 357):
		shapes[station] = shape(station)
	heights = {s: r["height"] for s, r in sections.items()}
	widths = {s: r["width"] / 2 for s, r in sections.items()}
	for station in (253, 296, 357):
		heights[station] = TRACED[str(station)]["height"]
		widths[station] = shapes[station][1]
	hatp = lambda s: profile("top", s) - profile("keel", s)
	FORE.update(shapes=shapes, widths=widths, hatp=hatp, known=sorted(shapes),
		height_ratio=[(s, h / hatp(s)) for s, h in heights.items()],
		width_ratio=[(s, w / profile("half", s)) for s, w in widths.items() if s <= 184], top=[])
	layout = LAYOUT["canopy"]
	located = [(layout["windscreen"]["station"], layout["windscreen"]["waterline"]), (layout["bow"]["station"], layout["bow"]["waterline"]),
		(layout["crown"]["station"], layout["crown"]["waterline"]), (layout["aft"]["station"], layout["aft"]["waterline"])]
	located += [tuple(p) for p in layout["top"]]   # the top line behind the crown, from the profiles
	located.sort()
	bends = [(s, wl - sum(raw(s)[:2])) for s, wl in located]
	# from TM-101724's last section, arriving level (a knot either side, or
	# the bend starts on a slope), toward the rear fuselage's top line at FS
	# 357 and 404, which the HATP top line agrees with: TP-3111's section at
	# FS 357, scaled off the HATP height, stands 1.3 in lower, and a top line
	# falling to it within 20 in of the canopy creased the spine. Behind the
	# joint the loft (lofted()) takes the top onto the spine's crown; these
	# knots shape the top line's run to the joint
	onto = [(s, core_top(s) - sum(raw(s)[:2])) for s in (357.0, 404.0)]
	FORE["top"] = [(176.0, 0.0), (184.0, 0.0)] + bends + onto + [(414.0, onto[-1][1])]


NOSE = 128.5   # facts.json nose.junction: the nosecone ends here


def cited(station):
	# A forebody station's height and half-width off the cited sections, each
	# run between them on a monotone cubic through them: straight runs would
	# turn the skin at every section
	F = FORE
	if station <= 184:
		width = profile("half", station) * smooth(F["width_ratio"], station)
	else:
		width = onward([(s, w) for s, w in F["widths"].items() if s >= 184], station)
	return F["hatp"](station) * onward(F["height_ratio"], station), width


CONE_FADE = 14.0   # inches behind the nosecone's last knot over which its round section turns into the cited one


def raw(station):
	# A forebody station's keel, height and half-width before the canopy's bend
	height, width = cited(station)
	keel = profile("keel", min(station, 404))
	# Ahead of the first cited section (FS 70, a circle) the nosecone is round:
	# the side trace's half-height and the top trace's half-width, within a
	# pixel step of each other there, part toward the apex (at FS 61.5 a
	# section 1.7 in tall stood 0.36 in wide, a blade that shaded in streaks),
	# so each section takes their mean as its radius
	cone = [tuple(k) for k in LAYOUT["nosecone"]["radii"]]
	if station < cone[-1][0]:
		# over its last inches the reference jet's own, blunter than the
		# sketch, and faired from there through the cited section and the two
		# traces' steps (layout.nosecone) into the run behind
		beyond = [(s, (cited(s)[0] / 2 + cited(s)[1]) / 2) for s in (cone[-1][0] + 3, cone[-1][0] + 6)]
		radius = smooth(cone + beyond, max(station, cone[0][0]))
		height, width = 2 * radius, radius
	elif station < cone[-1][0] + CONE_FADE:
		# what the cited section's height and width there each miss the round
		# one by, 0.1 in, fades out behind it: left whole it was a step round
		# the radome at the last knot
		last, radius = cone[-1]
		tall, wide = cited(last)
		left = 1 - ease((station - last) / CONE_FADE)
		height, width = height + (2 * radius - tall) * left, width + (radius - wide) * left
	# The nosecone's sections centre on its axis, drooped 5.6 deg through the
	# apex on WL 100 (tm101724, cr3608), handing over to the HATP keel by FS 160
	apex = value(FACTS["nose"]["apex"])
	if station < 160:
		axis = value(FACTS["datum"]["apex"]) + (station - apex) * math.tan(math.radians(value(FACTS["nose"]["droop"])))
		w = min(1.0, max(0.0, (station - NOSE) / (160 - NOSE)))
		w = w * w * (3 - 2 * w)
		keel = (1 - w) * (axis - height / 2) + w * keel
	return keel, height, width


def onward(knots, x):
	# smooth(), arriving level at its last knot: behind the last cited section
	# (FS 357) the forebody holds while the rear fuselage takes over, and a run
	# that stopped there on a slope would turn the skin at the section
	last = max(knots)
	return smooth(list(knots) + [(last[0] + 20.0, last[1])], x)


def section_shape(station):
	# The forebody's unit half-section at a station: each of its points on a
	# monotone cubic through the cited sections' shapes (FORE["known"])
	F = FORE
	key = round(station, 4)
	if key not in F.setdefault("between", {}):
		known = F["known"]
		count = len(F["shapes"][known[0]][0])
		F["between"][key] = [tuple(onward([(k, F["shapes"][k][0][i][axis]) for k in known], station) for axis in (0, 1)) for i in range(count)]
	return F["between"][key]


def fore_outline(station):
	# The forebody's starboard outline at a station before narrowed(), top
	# centreline down, with its keel and height
	F = FORE
	keel, height, width = raw(station)
	height += smooth(F["top"], station) if F["top"] and F["top"][0][0] < station < F["top"][-1][0] else 0.0
	return keel, height, [(x * width, keel + y * height) for x, y in section_shape(station)]


def rounded(outline, pieces=4):
	# A half-outline on a centripetal Catmull-Rom curve through its points,
	# each run cut in `pieces`, mirrored across the centreline at both ends so
	# the top and keel stay level. Sampled straight, the HALF points' runs left
	# the half-ring's columns turning 1 and 13 deg in turn (two columns on one
	# run), which the spine's slope behind the canopy read as a crease
	ghost = [(-outline[1][0], outline[1][1])] + list(outline) + [(-outline[-2][0], outline[-2][1])]
	out = [outline[0]]
	for i in range(1, len(ghost) - 2):
		p = ghost[i - 1:i + 3]
		gaps = [max(math.hypot(b[0] - a[0], b[1] - a[1]), 1e-9) ** 0.5 for a, b in zip(p, p[1:])]
		t = [0.0, gaps[0], gaps[0] + gaps[1], gaps[0] + gaps[1] + gaps[2]]

		def mix(a, b, ta, tb, u):
			f = (u - ta) / (tb - ta)
			return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)

		for k in range(1, pieces + 1):
			u = t[1] + (t[2] - t[1]) * k / pieces
			a1, a2, a3 = mix(p[0], p[1], t[0], t[1], u), mix(p[1], p[2], t[1], t[2], u), mix(p[2], p[3], t[2], t[3], u)
			b1, b2 = mix(a1, a2, t[0], t[2], u), mix(a2, a3, t[1], t[3], u)
			out.append(mix(b1, b2, t[1], t[2], u))
	return out


LOFT = (334.0, 412.0)   # the spine behind the canopy, lofted from the joint to the rear fuselage (lofted())
LOFT_GRID = np.linspace(0.0, 1.0, 241)   # shares of a section's height the loft runs along, top centreline (0) to keel (1)
LOFT_ENDS = {}
LOWER = (357.0, 136.0, 142.0)   # the cited section the loft's lower body passes through, and the waterlines (in it) between which its shoulder lets go of it


def gridded(outline):
	# A half-outline (top centreline down to the keel) as (top, keel, its
	# half-widths at LOFT_GRID's shares of its height); rays grazing the
	# outline step its height back up by hundredths, which are held out
	points = np.array(outline, float)
	heights = np.minimum.accumulate(points[:, 1])
	top, keel = heights[0], heights[-1]
	share, first = np.unique((top - heights) / (top - keel), return_index=True)
	return top, keel, np.interp(LOFT_GRID, share, points[first, 0])


def shares_along(points, outline):
	# Each point's share of the way along an outline (an array of points, top
	# centreline down), where it lies nearest
	length = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(outline, axis=0).T))])
	start, edge = outline[:-1], np.diff(outline, axis=0)
	size = np.maximum((edge * edge).sum(1), 1e-12)
	out = []
	for q in np.asarray(points, float):
		f = np.clip(((q - start) * edge).sum(1) / size, 0, 1)
		i = int(np.argmin(np.hypot(*(start + f[:, None] * edge - q).T)))
		out.append((length[i] + f[i] * np.sqrt(size[i])) / length[-1])
	return np.array(out)


def hermite(t, length, a, b, da, db):
	# The cubic from a (slope da) to b (slope db) over length, at t in 0..1
	return (2 * t ** 3 - 3 * t ** 2 + 1) * a + (t ** 3 - 2 * t ** 2 + t) * length * da + (-2 * t ** 3 + 3 * t ** 2) * b + (t ** 3 - t ** 2) * length * db


def leaving(chord, arriving):
	# The slope a cubic leaves its start with, given its chord's slope and the
	# slope it arrives with: straight (no turn at the start), held between
	# level and three times the chord's slope, so a run that falls or rises
	# from end to end does so throughout
	natural = (3 * chord - arriving) / 2
	return np.where(chord > 0, np.clip(natural, 0, 3 * chord), np.where(chord < 0, np.clip(natural, 3 * chord, 0), 0.0))


def loft_outline(station):
	# The loft's outline at a station, as an array of (half-width, height)
	# from the top centreline down: each share of the height on its cubic,
	# the top on the spine's crown
	L = LOFT_ENDS
	length = LOFT[1] - LOFT[0]
	t = (station - LOFT[0]) / length
	x = hermite(t, length, L["xa"], L["xb"], L["leave"], L["arrive"])
	# below the shoulder, through the cited section too
	h0, h1 = LOWER[0] - LOFT[0], LOFT[1] - LOWER[0]
	if station <= LOWER[0]:
		lower = hermite((station - LOFT[0]) / h0, h0, L["xa"], L["xm"], L["lleave"], L["middle"])
	else:
		lower = hermite((station - LOWER[0]) / h1, h1, L["xm"], L["xb"], L["middle"], L["arrive"])
	x = x + L["lower"] * (lower - x)
	keel = float(hermite(t, length, L["ka"], L["kb"], L["kleave"], L["karrive"]))
	crown = [tuple(p) for p in SPINE["crown"]]
	top = smooth(crown, station) + (L["ta"] - smooth(crown, LOFT[0])) * (1 - ease(4 * t)) + (L["tb"] - smooth(crown, LOFT[1])) * ease(4 * t - 3)
	return np.array(tailed(station, list(zip(x.tolist(), (top - LOFT_GRID * (top - keel)).tolist()))))


def lofted(station):
	# The fuselage behind the canopy (LOFT), as (centre, starboard half-ring).
	# Each share of the section's height, top centreline to keel, runs on one
	# cubic from its half-width in the joint's section (the forebody, through
	# the triangulated joint) to the rear fuselage's, arriving with the rear
	# fuselage's own slope and leaving the joint level, so it falls or rises
	# from end to end without turning, slowly at first, as the side seam does
	# (0.05 in an inch over FS 340-370, 0.1 over 384-403); the top runs on the
	# spine's crown. Below the shoulder (LOWER) it passes through the cited FS
	# 357 section as well, on a monotone cubic through the three, which the
	# panel lines traced at FS 359 agree with (the loft between the two ends
	# alone stood 1-1.3 in outside them); the shoulder lets go of it, the
	# section there standing 2-3 in wider than the side seam. The side seam (layout.spine side) is not drawn through:
	# the loft passes within 0.55 in of it (0.7 at FS 384), and drawn through
	# its points, one by one or by a least-squares pull, it narrowed the side
	# behind the joint and let it out again, a 0.2-0.7 in dip then hump. The
	# half-ring's points slide along
	# the outline from their places in the joint's ring to the rear
	# fuselage's (cast as rays from the centre instead, they jumped between
	# the belly's two crossings, a 0.4 in step at FS 387). Blending the
	# forebody's sections into the rear fuselage's union over FS 357-404 and
	# fitting the result to the seam with changes that faded in and out along
	# the way left the side narrowing behind the joint, swelling again at FS
	# 382 and dropping, a dip then a hump the user saw three times
	L = LOFT_ENDS
	length = LOFT[1] - LOFT[0]
	if not L:
		start = flared(LOFT[0], rounded(narrowed(LOFT[0], fore_outline(LOFT[0])[2])))
		(ta, ka, xa), (tb, kb, xb), (_, kc, xc) = gridded(start), gridded(union_ring(LOFT[1], DENSE)[1]), gridded(union_ring(LOFT[1] + 4.0, DENSE)[1])
		arrive, karrive = (xc - xb) / 4.0, (kc - kb) / 4.0
		L.update(xa=xa, xb=xb, ka=ka, kb=kb, ta=ta, tb=tb, arrive=arrive, leave=np.zeros_like(xa),
			karrive=karrive, kleave=float(leaving(np.array((kb - ka) / length), np.array(karrive))))
		tm, km, xm = gridded(rounded(fore_outline(LOWER[0])[2]))
		h0, h1 = LOWER[0] - LOFT[0], LOFT[1] - LOWER[0]
		m0, m1 = (xm - xa) / h0, (xb - xm) / h1
		safe = lambda m: np.where(m == 0, 1.0, m)
		middle = np.where(m0 * m1 > 0, 3 * (h0 + h1) / ((2 * h1 + h0) / safe(m0) + (h1 + 2 * h0) / safe(m1)), 0.0)
		share = (tm - LOFT_GRID * (tm - km) - LOWER[2]) / (LOWER[1] - LOWER[2])
		L.update(xm=xm, middle=middle, lleave=leaving(m0, middle), lower=np.array([ease(f) for f in share]))
		# the joint's ring as the loft's columns have it, and the union's
		L["fa"] = shares_along(half_ring(LOFT[0])[1], loft_outline(LOFT[0]))
		L["fb"] = shares_along(union_ring(LOFT[1])[1], loft_outline(LOFT[1]))
	t = (station - LOFT[0]) / length
	outline = loft_outline(station)
	length_along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(outline, axis=0).T))])
	want = ((1 - ease(t)) * L["fa"] + ease(t) * L["fb"]) * length_along[-1]
	ring = [(float(np.interp(d, length_along, outline[:, 0])), float(np.interp(d, length_along, outline[:, 1]))) for d in want]
	return (0.0, (outline[0, 1] + outline[-1, 1]) / 2), keeled(station, ring)


def half_ring(station):
	# The fuselage's starboard half at a station, top centreline to keel, as
	# (buttline, waterline) at the half-ring's ANGLES round its centre: the
	# forebody to the joint behind the canopy, the loft to the rear
	# fuselage's union, and the union
	if LOFT[0] < station < LOFT[1]:
		return lofted(station)
	if station >= LOFT[1]:
		return union_ring(station)
	keel, height, outline = fore_outline(station)
	fore = rounded(narrowed(station, outline))
	centre = (0.0, keel + height / 2)
	angles = angles_at(station, centre, fore)
	if station > FLARE[0]:
		fore = flared(station, fore)
	fore = keeled(station, tailed(station, fore))
	return centre, polar(fore, centre, angles)


def keeled(station, outline):
	# layout.belly: the photos put the forebody's keel 0.5-2 in above the
	# HATP line over its aft half while its lower sides fit, so the belly is
	# flatter: the skin within a few inches of the keel (at least 4, and 2.5
	# times the lift) is squashed up onto the photos' keel, nothing above that
	keel = LAYOUT["belly"]["keel"]
	if not keel[0][0] < station < keel[-1][0]:
		return outline
	low = min(y for _, y in outline)
	lift = smooth([tuple(k) for k in keel], station) - low
	if lift <= 0:
		return outline
	band = max(4.0, 2.5 * lift)
	return [(x, low + lift + (y - low) * (band - lift) / band if y < low + band else y) for x, y in outline]


def tailed(station, outline):
	# The canopy's aft end on the photos (layout.canopy tail): from the
	# canopy's last top reading its top falls on through the hood's readings,
	# over its aft end, to the spine's crown at the hood's `end`, and lies on
	# the crown behind that. The outline is lowered to that top by most at
	# the top itself, less and less down it to nothing SETTLE inches below
	# (by three times the drop where that is deeper, so no point passes the
	# one under it). Cut off flat at the crown's height from the aft end on,
	# the top broke there from the glass's fall to level, a crease of 24 deg
	# across the canopy's edge, and ran on as a flat strip with an edge along
	# either side
	C = LAYOUT["canopy"]
	if station <= max(p[0] for p in C["top"]):
		return outline
	top, want = outline[0][1], hooded(station)
	if station >= C["tail"]["end"] and top <= want + 1e-6:
		return outline
	drop = top - want
	depth = max(SETTLE, 3 * drop)
	low = top - depth
	return [(x, y - drop * ((y - low) / depth) ** 2 if y > low else y) for x, y in outline]


SETTLE = 2.5   # inches below the top over which tailed()'s lowering fades out


def hooded(station):
	# The top centreline's waterline aft of the canopy's top readings
	# (layout.canopy top): the hood's (tail top) from the glass's end over the
	# canopy's aft end to the spine's crown at the hood's end, the crown behind
	C = LAYOUT["canopy"]
	crown = [tuple(c) for c in LAYOUT["spine"]["crown"]]
	end = C["tail"]["end"]
	if station >= end:
		return smooth(crown, station)
	return smooth([tuple(p) for p in C["top"] + C["tail"]["top"]] + [(end, smooth(crown, end))], station)


FLARE = (290.0, 0.15, 3.5)   # the station the canopy's aft fairing starts from (its shoulders widest there, WL 146-148), the inches its edge on the glass is rounded over, and how far inside the joint's section it starts round the glass's top
FLARE_BASE = []


def flared(station, outline):
	# The canopy's aft fairing: at each height where the joint's section (the
	# forebody's there, filled out to the triangulated joint, filled()) is
	# wider than the canopy's own section at FLARE[0], the skin widens
	# steadily from the one to the other by the joint, the outline drawn out
	# wherever it stands inside that, the edge rounded over FLARE[1] inches.
	# Above, where the joint is the narrower, the glass's pointed top runs on
	# toward its tip as the photos' outlines put it (layout.canopy glass), and
	# the joint's section rises round it from FLARE[2] inches inside, so the
	# skin closes over the tip onto the spine's top (with the glass alone,
	# the tip's sides dipped an inch below it). The
	# glass's single superellipse, fitted to those outlines near its top,
	# narrowed the shoulders by 0.7 in over FS 290-310 before the fairing
	# swelled them out to the joint, a notch then hump the user saw on each
	# shoulder; dvids7487368, from above, shows broad metal shoulders beside
	# the glass's tip, its lower edge rising off the sill from about FS 310.
	# Carrying the glass's pointed section to its aft end and swelling it out
	# to the joint within 8 in stood a collar round the spine
	if not FLARE_BASE:
		joint = rounded(filled(LOFT[0], narrowed(LOFT[0], fore_outline(LOFT[0])[2])))
		glass = rounded(narrowed(FLARE[0], fore_outline(FLARE[0])[2]))
		FLARE_BASE[:] = [np.array([p[1] for p in reversed(s)]) for s in (joint, glass)] + [np.array([p[0] for p in reversed(s)]) for s in (joint, glass)]
	heights, glass_heights, widths, glass_widths = FLARE_BASE
	share = ease((station - FLARE[0]) / (LOFT[0] - FLARE[0]))
	half = FLARE[1] / 2
	out = []
	for x, y in outline:
		if heights[0] <= y <= heights[-1]:
			joint, start = float(np.interp(y, heights, widths)), float(np.interp(y, glass_heights, glass_widths, right=0.0))
			target = joint - FLARE[2] * (1 - share)
			if joint > start:
				target = max(target, start + (joint - start) * share)
			# drawn out by as much as it stands inside, exactly where that is
			# more than half the rounding, on a parabola where it is less
			d = target - x
			x += d if d >= half else (d + half) ** 2 / (2 * FLARE[1]) if d > -half else 0.0
		out.append((x, y))
	return out


SHOULDER = 8.0   # inches below the canopy's sill over which narrowed() fades out
SCREEN_FADE = 8.0   # inches ahead of the windscreen's front base over which narrowed() fades in
SPINE_FADE = 333.0   # the station by which narrowed() has faded out behind the canopy: the joint there (layout.canopy seam)


def narrowed(station, outline):
	# The canopy's sill (layout.canopy, photo-measured) lies on the skin. The
	# cited sections between FS 184 and 253 leave the skin at its height 2-2.5 in
	# too wide, and the canopy's outline as far outside the rear and head-on
	# photos', so the section above the sill is drawn in across to pass through
	# it, the change fading out over SHOULDER inches below. Ahead of the bow the
	# windscreen's frame sill takes the sill's place, the same way. Behind the
	# canopy's aft end its fairing carries the canopy's section on: each
	# outline point's share of its width that the canopy's aft end keeps,
	# fading out by the joint at SPINE_FADE, where two photos either side put
	# the spine as full as the cited section. Stopping at the aft end stood the
	# spine 0.7-2.1 in proud of the canopy within an inch; fading to FS 357
	# left it 2-2.6 in low at the joint.
	layout = LAYOUT["canopy"]
	front, foot, back = layout["windscreen"]["station"], layout["sill"][0][0], layout["aft"]["station"]
	if station <= front - SCREEN_FADE or station >= SPINE_FADE:
		return outline
	if station > back:
		weight = ease(1 - (station - back) / (SPINE_FADE - back))
		own = fore_outline(back)[2]
		kept = [e[0] / o[0] if o[0] > 1e-9 else 1.0 for o, e in zip(own, narrowed(back, own))]
		return [(x * (1 - weight * (1 - k)), y) for (x, y), k in zip(outline, kept)]
	if station < foot:
		# ahead of the bow's foot the windscreen's frame sill (layout.canopy
		# screen, traced), running on into the canopy's, faded in by the
		# windscreen's front base: faded in across it, the skin beside the
		# frame's front stood 1.0 in proud of the sky outline in 20 photos
		weight = ease((station - (front - SCREEN_FADE)) / SCREEN_FADE)
		sill = layout["screen"] + layout["sill"]
		b, w = between([(p[0], p[2]) for p in sill], station), between([(p[0], p[1]) for p in sill], station)
	else:
		weight = 1.0
		b, w = sill_point(station)
	width = 0.0
	for (x0, y0), (x1, y1) in zip(outline, outline[1:]):
		# the outline runs from the top centreline down: its first crossing of the sill's waterline
		if (y0 - w) * (y1 - w) <= 0 and y0 != y1:
			width = x0 + (x1 - x0) * (w - y0) / (y1 - y0)
			break
	if width <= 0:
		return outline
	k = 1 + weight * (b / width - 1)
	drawn = [(x * (1 + (k - 1) * ease(1 - (w - y) / SHOULDER)), y) for x, y in outline]
	# Above the sill the glass is a superellipse from the sill to the top
	# centreline, its exponent fitted to the outlines in the photos: the
	# windscreen's (layout.canopy screen_glass) held to its station, then the
	# canopy's at the bow's foot and at the aft corner, linear between
	screen = layout["screen_glass"]
	glass = between([(screen[0], screen[1]), (foot, layout["glass"][0]), (layout["sill"][-1][0], layout["glass"][1])], station)
	top = outline[0][1]
	if top <= w:
		return drawn
	out = []
	for x, y in drawn:
		if y > w:
			v = min(1.0, (y - w) / (top - w))
			x = (1 - weight) * x + weight * b * (1 - v ** glass) ** (1 / glass)
		out.append((x, y))
	return out


JOINT_FILL = []   # (depth below the section's top, half-width to add) knots, from layout.canopy joint


def filled(station, outline):
	# The canopy's aft fairing stands fuller at its shoulders than the cited
	# sections either side (layout.canopy joint, triangulated from two
	# photos either side: up to 1.2 in of half-width at WL 146-150, none at
	# the sill or the top). The fill grows from the canopy's aft end to the
	# joint, where the section passes through it and the loft (lofted())
	# carries it on
	layout = LAYOUT["canopy"]
	back, joint = layout["aft"]["station"], layout["joint"]
	peak = sum(p[0] for p in joint) / len(joint)
	if station <= back:
		return outline
	if not JOINT_FILL:
		knots = [(0.0, 0.0)]
		for fs, wl, bl in joint:
			raw = narrowed(fs, fore_outline(fs)[2])
			width = next(x0 + (x1 - x0) * (wl - y0) / (y1 - y0) for (x0, y0), (x1, y1) in zip(raw, raw[1:]) if (y0 - wl) * (y1 - wl) <= 0 and y0 != y1)
			knots.append((raw[0][1] - wl, bl - width))
		knots.append((max(k[0] for k in knots) + 1.5, 0.0))
		JOINT_FILL[:] = sorted(knots)
	weight = ease((station - back) / (peak - back))
	top = outline[0][1]
	return [(x + weight * smooth(JOINT_FILL, top - y) if top - y < JOINT_FILL[-1][0] else x, y) for x, y in outline]


def ease(f):
	# smoothstep of f clamped to 0..1
	f = min(1.0, max(0.0, f))
	return f * f * (3 - 2 * f)


BOW_FRAME = LAYOUT["canopy"]["band"]["canopy"]   # inches of station: the canopy's bow frame, painted, aft of the bow
BOW_STRAP = LAYOUT["canopy"]["band"]["windscreen"]   # and the windscreen's strap, painted, ahead of it
LEAN_REACH = 10.0   # inches either side of a leaning edge over which the rings round it follow its lean


def leaned(station):
	# The fuselage ring at a station as (station, buttline, waterline) per
	# half-ring column. The canopy's bow and aft edge lean (layout.canopy: the
	# bow's foot, the sill's first point, is aft of its top; the canopy's aft
	# lower corner, the sill's last, ahead of its aft end), so each column of
	# the rings at those edges moves along by its share of the lean, from none
	# at the top centreline to all of it at the sill, fading out over SHOULDER
	# inches below. The rings within LEAN_REACH follow, less and less, so the
	# loft stays in order; each moved column is the skin at its own station.
	layout = LAYOUT["canopy"]
	bow, back = layout["bow"]["station"], layout["aft"]["station"]
	edges = [((bow - BOW_STRAP, bow + BOW_FRAME), layout["sill"][0][0] - bow), ((back, back), layout["sill"][-1][0] - back)]
	centre, starboard = half_ring(station)
	shifts = [0.0] * len(starboard)
	for (start, end), lean in edges:
		distance = max(start - station, station - end, 0.0)
		weight = ease(1 - distance / LEAN_REACH)
		if weight == 0:
			continue
		top, sill = starboard[0][1], starboard[SILL][1]
		for j, (_, wl) in enumerate(starboard):
			share = (top - wl) / (top - sill) if j <= SILL else ease(1 - (sill - wl) / SHOULDER)
			shifts[j] += lean * weight * min(1.0, max(0.0, share))
	rings = {}
	out = []
	for j, shift in enumerate(shifts):
		if abs(shift) < 1e-6:
			out.append((station, *starboard[j]))
			continue
		moved = station + shift
		if moved not in rings:
			rings[moved] = half_ring(moved)[1]
		out.append((moved, *rings[moved][j]))
	return out


def skin(station, theta, out=0.0):
	# The fuselage's surface at a station, theta from the top centreline
	# round its centre (+ to starboard), moved out along the ray by `out`
	# inches: (buttline, waterline)
	centre, starboard = half_ring(station)
	bl, wl = polar(starboard, centre, [abs(theta)])[0]
	r = math.hypot(bl - centre[0], wl - centre[1])
	k = (r + out) / r
	return math.copysign(centre[0] + (bl - centre[0]) * k, theta), centre[1] + (wl - centre[1]) * k


def clocked(knots):
	# How far round from the top centreline an edge on the skin lies at a
	# station, from its knots, [FS, BL], straight between them and level past
	# its ends: a function of the station, in radians
	stations, buttlines = zip(*knots)

	def angle(station):
		buttline = float(np.interp(station, stations, buttlines))
		low, high = 0.0, math.radians(80)
		for _ in range(40):
			middle = (low + high) / 2
			low, high = (middle, high) if skin(station, middle)[0] < buttline else (low, middle)
		return (low + high) / 2
	return angle


FUSELAGE_STATIONS = []   # the stations fuselage() lofts its rings at
SLIDING = (657, 676)   # FS between which the columns ease onto the tail's own spacing (spaced(), rounding())
ROUNDED = {"from": 620.0, "to": 689.0, "out": 25.0, "above": 112.0, "angle": 55.0}   # the nacelles' shoulders, shaded smooth (rounded_off())


def body_at(station, waterline):
	# The fuselage's side at a station and waterline: the first wall the
	# half-ring crosses coming down from the top centreline (the body's side,
	# not a nacelle further out)
	_, starboard = half_ring(station)
	for (b0, w0), (b1, w1) in zip(starboard, starboard[1:]):
		if (w0 - waterline) * (w1 - waterline) <= 0 and w0 != w1:
			return b0 + (b1 - b0) * (waterline - w0) / (w1 - w0)
	return 0.0


def lined(mesh):
	# The material slots of a mesh in the burner's finish: the fuselage's
	# afterburner liners (liners())
	return {i for i, m in enumerate(mesh.materials) if m is not None and m.name == "burner"}


PIPE = 36   # the tailpipes' sides


def tailpipe(station):
	# The rings of each engine's tailpipe from the fuselage's closed end (at
	# `station`) forward: (station, radius), the liner's, the casing's ahead of
	# it and the wall that closes it behind the turbine (layout.burner)
	b, pipe = LAYOUT["burner"], LAYOUT["petals"]["tailpipe"]
	front, casing = b["liner"]
	return [(station, pipe), (front, pipe), (front, casing), (b["back"], casing)]


def liners(vertices, cap, station):
	# The fuselage's aft cap (a loft's end face, its corners' indices into
	# `vertices`, all at one station) with a hole round each engine's axis
	# the tailpipe's size, and through each the tailpipe itself (tailpipe()),
	# closed at its forward end: (face, finish) pairs, the cap's in the paint,
	# the pipes' in the burner's. The holes' corners are the nozzles' burner
	# rings' (nozzles()), PIPE round from the top. The shell stays closed, so
	# it still hides what lies inside it (hidden.py)
	rings, sides = tailpipe(station), PIPE
	out, holes = [], []
	for side in (-1, 1):
		first = len(vertices)
		for s, r in rings:
			vertices.extend(at(s, NOZZLE["waterline"] + r * math.cos(2 * math.pi * i / sides), side * (engine_buttline(s) + r * math.sin(2 * math.pi * i / sides))) for i in range(sides))
		holes.append(list(range(first, first + sides)))
		for k in range(len(rings) - 1):
			back, ahead = first + k * sides, first + (k + 1) * sides
			out += [((back + i, back + (i + 1) % sides, ahead + (i + 1) % sides, ahead + i), "burner") for i in range(sides)]
		out.append((tuple(range(ahead, ahead + sides)), "burner"))
	# the cap filled round the holes, in its own plane (one station: x fixed)
	loops = [list(cap)] + holes
	index = [k for loop in loops for k in loop]
	triangles = tessellate_polygon([[(vertices[k].y, vertices[k].z, 0.0) for k in loop] for loop in loops])

	def area(points):
		return abs(sum(a.y * b.z - b.y * a.z for a, b in zip(points, points[1:] + points[:1]))) / 2
	filled = sum((vertices[index[b]] - vertices[index[a]]).cross(vertices[index[c]] - vertices[index[a]]).length / 2 for a, b, c in triangles)
	want = area([vertices[k] for k in cap]) - sum(area([vertices[k] for k in hole]) for hole in holes)
	if abs(filled - want) > 0.001 * want:
		raise SystemExit(f"the aft cap filled round the burners' holes covers {filled:.4f} m2, not {want:.4f}")
	out += [((index[a], index[b], index[c]), "paint") for a, b, c in triangles]
	return out


def fuselage():
	# The fuselage, apex to the nozzles: forebody rings (forebody(), the
	# HATP profiles scaled to the cited sections) handing over to the rear
	# fuselage's union of body and nacelles between FS 357 and 404
	forebody()
	stations = [LAYOUT["nosecone"]["tip"], 60.6, 61.3, 62.2, 63.5, 65, 67.5, 70, 72, 74, 76.5, 79, 82, 85, 88.5, 92, 100, 107, 115, 122, 124, 128.5, 133, 142, 152, 163, 174,
		180.2, 186, 190, 192.2, 196, 200, 205, 210, 215, 220, 225, 230, 236, 241, 246, 250.8, 256, 264, 275, 285, 296, 306, 316, 326, 336, 346, 357, 368, 380, 392, 404]
	stations += [s for s in AFT_STATIONS if s > stations[-1]]
	# denser where the LEX and its fairing lie on the shoulder (lex()), and a
	# ring at each of the canopy's located stations but its aft lower corner's,
	# which the leaning ring at its aft end passes through (leaned()): a ring at
	# the corner's own station stood 0.4 in from its neighbours, its faces
	# slivers
	c = LAYOUT["canopy"]
	located = {c["windscreen"]["station"], c["bow"]["station"] - BOW_STRAP, c["bow"]["station"], *(c["bow"]["station"] + BOW_FRAME + c["band"]["corner"] * share for share in (0, 0.2, 0.55, 1)), c["crown"]["station"], c["aft"]["station"], c["tail"]["glass"]} | {p[0] for p in c["sill"][:-1] + c["top"] + c["tail"]["top"]}
	# and every 2 in along the loft behind the canopy (LOFT), where 4 in between
	# rings creased the spine's shoulder by 3-3.6 deg, and over the tunnel
	# between the nacelles at FS 488-512 (3.6 deg seen from below); every inch
	# where the canopy's fairing sheds its section (narrowed(), to SPINE_FADE);
	# and every 3 in over the nose, where the section widens fastest and the
	# probes, fairings, strips and door sit on the skin: 7-8 in apart, the
	# rings creased it 3 deg each, and the loft's flat facets stood up to 0.3
	# in off the section the fittings follow; every inch where the windscreen's
	# frame sill fades in ahead of its front base (narrowed(), SCREEN_FADE),
	# where 3 in between rings stood the loft's facets 0.12 in off the curve the
	# probe door follows; every 4 in from the canopy's aft end to
	# the nozzles, where 10-20 in between rings left the spine and nacelles
	# faceted; every inch over SLIDING, where the columns slide round the
	# nacelles' shoulders, 2-3 in from ring to ring at 4 in apart, which
	# folded the skin there by up to 82 deg
	front = c["windscreen"]["station"]
	fade = {float(x) for x in range(math.ceil(front - SCREEN_FADE), math.floor(front) + 1)}   # on the whole inches the 3 in grid shares
	stations = sorted(set(stations) | {float(x) for x in range(328, 692, 4)} | {float(x) for x in range(*SLIDING)} | {float(x) for x in range(int(LOFT[0]), int(LOFT[1]), 2)} | {float(x) for x in range(488, 514, 2)} | {float(x) for x in range(326, 336)} | {float(x) for x in range(92, 217, 3)} | fade | located
		| {float(r["station"]) for r in FACTS["sections"]} | {253.0, 296.0, 357.0})   # a ring at every cited and traced section
	FUSELAGE_STATIONS[:] = stations
	rings = []
	for station in stations:
		columns = leaned(station)
		ring = [at(s, wl, bl) for s, bl, wl in columns] + [at(s, wl, -bl) for s, bl, wl in reversed(columns[1:-1])]
		rings.append(ring)
	canopy(stations, rings)
	TOPLINE[:] = [ring[0] for ring in rings]
	KEELLINE[:] = sorted((ring[len(ANGLES) - 1] for ring in rings), key=lambda v: -v.x)
	LANDMARKS["apex"] = rings[0][0]
	MARKS["apex"] = (rings[0][0], "fuselage")
	return sorted(FORE["widths"].items())


GLASS_RAIL = 1.0   # inches of the canopy's sill rail, metal, below the glass ahead of the edge's readings
GLASS_FIT = []


def cornered(station):
	# How far the glass's lower edge stands above its line at a station by its
	# lower forward corner's rounding (layout.canopy band corner), a quarter
	# circle from the bow frame's aft edge at the sill, straight up it, on to
	# the line
	radius = LAYOUT["canopy"]["band"]["corner"]
	short = min(max(radius - (station - LAYOUT["canopy"]["sill"][0][0] - BOW_FRAME), 0.0), radius)
	return radius - math.sqrt(radius * radius - short * short)


def glass_line(station):
	# The glass's lower edge's waterline at a station (layout.canopy
	# glass_edge): a quadratic fitted to the readings from both photos (rms
	# 0.35 in), never closer to the sill than its rail ahead of them, and
	# its lower forward corner rounded (cornered()), and
	# carried up from the last reading to the top centreline where the glass
	# ends in its tip under the hood (layout.canopy tail glass), all metal
	# behind that to the canopy's aft end
	layout = LAYOUT["canopy"]
	edge = layout["glass_edge"]
	if not GLASS_FIT:
		GLASS_FIT[:] = list(np.polyfit([p[0] - 290.0 for p in edge], [p[1] for p in edge], 2))
	fit = lambda s: float(np.polyval(GLASS_FIT, s - 290.0))
	rail = sill_point(station)[1] + GLASS_RAIL
	soft = 0.5
	line = (fit(station) + rail + math.sqrt((fit(station) - rail) ** 2 + soft * soft)) / 2 + cornered(station)
	last, end = max(p[0] for p in edge), layout["tail"]["glass"]
	if station > last:
		line += (hooded(end) - fit(end)) * ease((station - last) / (end - last))
	return line


def glass_edge(vertices, entries):
	# The glass's lower and aft edge: the canopy's faces cut along the
	# glass's lower edge (glass_line()), glass above it, metal below: the
	# canopy's sill rail, the broad panel below the glass toward its aft end
	# that the photos show, and its tip at the canopy's aft end. Ended along
	# the loft's own rings and columns, the glass ran down to the sill at the
	# aft end in steps (the user's report). New points on edges two cut faces
	# share are shared. Adds to vertices; returns the entries
	# a point within a thousandth of an inch of the line is on it, in both
	# pieces of a cut face
	def side(i):
		s = (vertices[i].z / INCH + ORIGIN["waterline"]) - glass_line(ORIGIN["station"] - vertices[i].x / INCH)
		return 0.0 if abs(s) < 1e-3 else s
	made = {}

	def crossing(a, b):
		key = (min(a, b), max(a, b))
		if key not in made:
			sa, sb = side(a), side(b)
			vertices.append(vertices[a] + (vertices[b] - vertices[a]) * (sa / (sa - sb)))
			made[key] = len(vertices) - 1
		return made[key]

	out = []
	for face, kind in entries:
		signs = [side(i) for i in face]
		if kind != "glass" or min(signs) >= 0:
			out.append((face, kind))
			continue
		if max(signs) <= 0:
			out.append((face, "paint"))
			continue
		ahead, behind = [], []
		for k, i in enumerate(face):
			j = face[(k + 1) % len(face)]
			si, sj = signs[k], signs[(k + 1) % len(face)]
			if si >= 0:
				ahead.append(i)
			if si <= 0:
				behind.append(i)
			if (si > 0 and sj < 0) or (si < 0 and sj > 0):
				c = crossing(i, j)
				ahead.append(c)
				behind.append(c)
		out += [(tuple(ahead), "glass"), (tuple(behind), "paint")]
	return out


FINER = 8   # the canopy's and windscreen's loft faces split this many ways across each column (finer())


def centripetal(p0, p1, p2, p3, t):
	# The point t of the way from p1 to p2 on the centripetal Catmull-Rom
	# curve through the four points (Barry and Goldman's pyramid)
	knots = [0.0]
	for a, b in ((p0, p1), (p1, p2), (p2, p3)):
		knots.append(knots[-1] + max((b - a).length, 1e-9) ** 0.5)
	t0, t1, t2, t3 = knots
	u = t1 + (t2 - t1) * t
	mix = lambda a, b, ta, tb: a * ((tb - u) / (tb - ta)) + b * ((u - ta) / (tb - ta))
	a1, a2, a3 = mix(p0, p1, t0, t1), mix(p1, p2, t1, t2), mix(p2, p3, t2, t3)
	return mix(mix(a1, a2, t0, t2), mix(a2, a3, t1, t3), t1, t2)


def finer(vertices, n, glazed):
	# The canopy's and windscreen's loft quads (each `glazed` as its ring and
	# column) split FINER ways across their columns, the new points on the
	# centripetal curve through each ring's own points: at the half-ring's 48
	# columns the bow's arch and its frame's edge drew as a polygon from the
	# seat, a foot away. A ring's edge is split only where glazed faces lie on
	# both its sides, so the body's faces beside them keep their edges whole and
	# no crack opens between the meshes; where one side is the body, the face
	# fans from the edge kept whole. Adds to vertices; returns a function from
	# a loft quad to its pieces, wound as it is
	made = {}

	def run(r, i):
		# the ring's points from column i to the next: its own two and those between
		if (r, i) not in made:
			p = [vertices[r * n + (i + j) % n] for j in (-1, 0, 1, 2)]
			made[(r, i)] = list(range(len(vertices), len(vertices) + FINER - 1))
			vertices.extend(centripetal(*p, k / FINER) for k in range(1, FINER))
		return [r * n + i] + made[(r, i)] + [r * n + (i + 1) % n]

	def pieces(face):
		r, i = divmod(face[0], n)
		low = run(r, i) if (r - 1, i) in glazed else [face[0], face[1]]
		high = run(r + 1, i) if (r + 1, i) in glazed else [face[3], face[2]]
		if len(low) == len(high) == 2:
			return [face]
		if len(low) == len(high):
			return [(low[k], low[k + 1], high[k + 1], high[k]) for k in range(FINER)]
		half = FINER // 2
		if len(high) == 2:
			return [(low[k], low[k + 1], high[0] if k < half else high[1]) for k in range(FINER)] + [(low[half], high[1], high[0])]
		return [(low[0] if k < half else low[1], high[k + 1], high[k]) for k in range(FINER)] + [(low[0], low[1], high[half])]

	return pieces


def canopy(stations, rings):
	# Splits the fuselage loft into the body, the fixed windscreen and the
	# canopy (facts.json layout.canopy, located on the reference photo). Each
	# station's glass spans the half-ring from the top centreline down to the
	# sill; ahead of the bow the windscreen's lower edge rises to the
	# centreline at its front base. The windscreen carries its strap (its last
	# BOW_STRAP inches), the canopy its bow (its first BOW_FRAME) and its sill rail (the lowest column of the glass) in
	# paint. The rings at the bow and the aft end lean as the photos show
	# (leaned()), so both edges run from their top to the sill's ends. The
	# glazing's faces are split finer across the columns than the body's
	# (finer()).
	layout = LAYOUT["canopy"]
	front, bow, back = layout["windscreen"]["station"], layout["bow"]["station"], layout["aft"]["station"]
	half = len(ANGLES)
	n = len(rings[0])

	def angle_of(j):
		return j if j < half else 2 * half - 2 - j

	def sill_index(r):
		# How many half-ring columns from the top are glass at this ring
		station = stations[r]
		if station < front - 0.01 or station > back + 0.01:
			return 0
		return SILL

	limits = [sill_index(r) for r in range(len(rings))]
	vertices, faces = loft(rings)
	# the aft end's cap (the loft's last face) opened for the afterburners
	tunnels = liners(vertices, faces.pop(), stations[-1])
	# the band where the ring jumps out to the nacelles just ahead of JOIN
	# (union_ring()), across the ducts: its faces inside the inlets' skins
	# at JOIN, which close the nacelles round them, are left out (the ring's
	# points there stand up to 0.07 in off the inlets' last, sampled apart)
	jump = stations.index(max(s for s in stations if s < JOIN - 1e-6))
	nacelle = np.array([(bl, wl) for wl, bl in joint_ring()])

	def inside(v):
		return enclosing(nacelle, (abs(v.y) / INCH, ORIGIN["waterline"] + v.z / INCH), 0.25)

	groups = {"body": [], "windscreen": [], "canopy": []}
	for k, face in enumerate(faces):
		r, i = divmod(k, n)
		if r == jump and all(inside(vertices[v]) for v in face):
			continue
		if r >= len(rings) - 1:
			groups["body"].append((face, "paint"))
			continue
		limit = min(limits[r], limits[r + 1])
		columns = (angle_of(i), angle_of((i + 1) % n))
		if max(columns) > limit or limit == 0:
			groups["body"].append((face, "paint"))
			continue
		station = (stations[r] + stations[r + 1]) / 2
		if station < bow:
			groups["windscreen"].append((face, "paint" if station > bow - BOW_STRAP else "windscreen"))
		else:
			frame = station < bow + BOW_FRAME or max(columns) == limit
			groups["canopy"].append((face, "paint" if frame else "glass"))
	# the loft's own quads under the canopy, before the glazing is split, for
	# the skin under its rim below
	quads = [face for face, _ in groups["canopy"]]
	# the glazing's faces split across their columns (finer()), each piece
	# keeping its face's finish: a loft quad's first corner is its ring and
	# column
	glazed = {divmod(face[0], n) for name in ("windscreen", "canopy") for face, _ in groups[name]}
	pieces = finer(vertices, n, glazed)
	for name in ("windscreen", "canopy"):
		groups[name] = [(piece, kind) for face, kind in groups[name] for piece in pieces(face)]
	groups["body"] += tunnels
	groups["canopy"] = glass_edge(vertices, groups["canopy"])
	# the skin under the canopy's rim round its aft end, so no slit opens where
	# the canopy's shell stands a seal's step proud of the loft (layout.motion
	# canopy): the loft's quads within RIM inches of the canopy's edge kept on
	# the fuselage, their edge where the loft lays it and falling in from it by
	# twice the step, so the shell slides clear over them. They are the loft's
	# own, about as long as they are wide: the glazing's, an eighth of a column
	# across (finer()), lay there as slivers 4.5 in long and 0.1-0.2 across,
	# each shaded flat at its own angle, a streaky patch through the last glass
	count = {}
	for face in quads:
		for a, b in zip(face, face[1:] + face[:1]):
			count[frozenset((a, b))] = count.get(frozenset((a, b)), 0) + 1
	rim = {i for e, k in count.items() if k == 1 for i in e}
	edge = [vertices[i] for i in rim]
	normals = shell_normals(vertices, quads)
	sunk = {}

	def under(i):
		# a vertex of the skin under the rim: its own on the edge, else a copy fallen in
		if i in rim:
			return i
		if i not in sunk:
			vertices.append(vertices[i] - normals[i] * (2 * LAYOUT["motion"]["canopy"]["value"]["seal"] * INCH))
			sunk[i] = len(vertices) - 1
		return sunk[i]
	# Ahead of that the frames the canopy carries close the slit from inside:
	# the bow frame's seal and wall, against the windscreen's arch and down to
	# the sill (layout.panel canopy frame, cockpit.py bow()), and the side
	# frames' outer walls (sides, sides()). They stand where that skin would,
	# and at the bow it stayed on the fuselage as an arch over the cockpit when
	# the canopy opened: none from the bow to as far aft as the side frames'
	# aft end slides with the canopy (layout.motion canopy slide), a face
	# starting inside that reach left out whole
	carried = LAYOUT["panel"]["canopy"]
	frames = []   # [from, to] in stations: where a frame closes the slit
	if "frame" in carried:
		frames.append((bow, carried["frame"]["edge"][0][0]))
	if "sides" in carried:
		frames.append((carried["sides"]["from"], carried["sides"]["to"] + LAYOUT["motion"]["canopy"]["value"]["slide"]))

	def framed(face):
		# to a tenth of an inch: the bow frame's foot and the side frames' ends butt
		first = min(ORIGIN["station"] - vertices[i].x / INCH for i in face)
		return any(start - 0.1 <= first < end + 0.1 for start, end in frames)
	for face in quads:
		if not framed(face) and any(min((vertices[i] - e).length for e in edge) < RIM * INCH for i in face):
			groups["body"].append((tuple(under(i) for i in face), "paint"))

	def mesh(entries):
		used = sorted({i for face, _ in entries for i in face})
		index = {old: new for new, old in enumerate(used)}
		return [vertices[i] for i in used], [tuple(index[i] for i in face) for face, _ in entries], [m for _, m in entries]

	# split into triangles here, each quad across its shorter diagonal, so the
	# panels cut from the skin (cut()) and the skin as exported share them: a
	# twisted quad split the other way stands up to half an inch off
	vertices_, faces_, materials_ = mesh(groups["body"])
	split, kinds = [], []
	for face, kind in zip(faces_, materials_):
		if len(face) == 4:
			a, b, c, d = face
			pieces = [(a, b, c), (a, c, d)] if (vertices_[a] - vertices_[c]).length <= (vertices_[b] - vertices_[d]).length else [(a, b, d), (b, c, d)]
		else:
			pieces = [face]
		split += pieces
		kinds += [kind] * len(pieces)
	node("fuselage", mesh=(vertices_, split, kinds))
	node("windscreen", mesh=mesh(groups["windscreen"]))
	# The canopy slides aft along its sill to unlatch (NATOPS 2.15.1), rising
	# as it goes, then swings up about its hinge at its aft top (layout.motion
	# canopy). Its shell stands a seal's step proud of the loft it was cut
	# from, so neither the slide nor the turn drags its rim through the skin
	# it rests on
	motion = LAYOUT["motion"]["canopy"]["value"]
	shell, moved = proud(mesh(groups["canopy"]), motion["seal"])
	hinge = at(*motion["hinge"], 0)
	slide = AFT * (motion["slide"] * INCH) + UP * (motion["rise"] * INCH)
	node("canopy_slide", hinge=hinge)
	joint("canopy_slide", slide, slide, slide, "canopy", [[0, 0], [motion["unlatch"], round(slide.length, 5)], [1, round(slide.length, 5)]], motion="slide")
	node("canopy", parent="canopy_slide", hinge=hinge, mesh=shell)
	joint("canopy", PORT, FORWARD, UP, "canopy", [[0, 0], [motion["unlatch"], 0], [1, math.radians(motion["open"])]])
	# Features: the frame's corners and the sill on each side (the column
	# SILL steps down from the top; the port half runs back up the ring)
	index = {round(st, 1): r for r, st in enumerate(stations)}
	column = lambda r, side: rings[r][SILL] if side > 0 else rings[r][n - SILL]
	# a point of the canopy's where its proud shell has it
	shelled = lambda v: moved.get(tuple(round(c, 7) for c in v), v)
	MARKS["windscreen_base"] = (rings[index[round(front, 1)]][0], "windscreen")
	MARKS["bow_top"] = (shelled(rings[index[round(bow, 1)]][0]), "canopy")
	# the fixed windscreen's aft arch, where the bow meets it: the same point while the
	# canopy is shut, and what a photo with the canopy raised shows there
	MARKS["windscreen_top"] = (rings[index[round(bow, 1)]][0], "windscreen")
	MARKS["canopy_aft"] = (shelled(rings[index[round(back, 1)]][0]), "canopy")
	MARKS["canopy_crown"] = (shelled(max((rings[r][0] for r in range(len(rings)) if bow <= stations[r] <= back), key=lambda v: v.z)), "canopy")
	glass = [r for r, st in enumerate(stations) if bow <= st <= back]
	screen = [r for r, st in enumerate(stations) if front <= st <= bow]
	for side in (-1, 1):
		name = side_name(side)
		MARKS[f"bow_foot_{name}"] = (shelled(column(index[round(bow, 1)], side)), "canopy")
		MARKS[f"sill_aft_{name}"] = (shelled(column(glass[-1], side)), "canopy")
		CURVES[f"canopy_sill_{name}"] = ([shelled(column(r, side)) for r in glass], "canopy")
		CURVES[f"windscreen_sill_{name}"] = ([column(r, side) for r in screen], "windscreen")
	CURVES["canopy_top"] = ([shelled(rings[r][0]) for r in glass], "canopy")


RIM = 2.5   # in: how far in from the canopy's edge the skin under it runs (canopy())


def shell_normals(vertices, faces):
	# Each corner's normal over the faces given (a shell's), each face's
	# turned away from the centreline below it: {index: unit normal}
	normals = {}
	for f in faces:
		corners = [vertices[i] for i in f]
		n = Vector()
		for a, b in zip(corners, corners[1:] + corners[:1]):
			n += a.cross(b)   # Newell's
		centre = sum(corners, Vector()) / len(corners)
		if n.dot(centre - Vector((centre.x, 0.0, 0.0))) < 0:
			n = -n
		for i in f:
			normals[i] = normals.get(i, Vector()) + n.normalized()
	return {i: n.normalized() for i, n in normals.items()}


def proud(mesh, step):
	# A shell (vertices, faces, finishes) stood `step` inches out: each corner
	# moved along its faces' mean normal (shell_normals()); and where each
	# corner went, by its place before
	vertices, faces, finishes = mesh
	normals = shell_normals(vertices, faces)
	out = [v + normals[i] * (step * INCH) for i, v in enumerate(vertices)]
	return (out, faces, finishes), {tuple(round(c, 7) for c in v): w for v, w in zip(vertices, out)}


ANGLES = [math.pi * i / 47 for i in range(48)]   # each half-ring, top centreline (0) to keel (pi)
SILL = 16   # the half-ring's column on the canopy's sill: SILL steps above it, the rest below


def sill_point(station):
	# The canopy's sill (facts.json layout.canopy: [FS, WL, BL] from the bow's
	# foot to the canopy's aft lower corner) along the stations, held past its
	# ends, as (buttline, waterline)
	layout = LAYOUT["canopy"]
	sill = layout["sill"]
	waterlines = [(layout["bow"]["station"], layout["bow"]["foot"])] + [(p[0], p[1]) for p in sill]
	return between([(p[0], p[2]) for p in sill], station), between(waterlines, station)


def windscreen_edge(station, outline, centre):
	# The windscreen's lower edge ahead of the bow, as an angle round centre:
	# where the outline (top centreline down) first crosses its base line,
	# which runs from the front base on the centreline down to the bow's
	# foot. The photos show the glass reaching its frame along the sides at
	# that height all the way from the front, a wide U in plan, not a point
	layout = LAYOUT["canopy"]
	front, bow = layout["windscreen"]["station"], layout["bow"]["station"]
	w = layout["windscreen"]["waterline"] + (layout["bow"]["foot"] - layout["windscreen"]["waterline"]) * (station - front) / (bow - front)
	for (x0, y0), (x1, y1) in zip(outline, outline[1:]):
		if (y0 - w) * (y1 - w) <= 0 and y0 != y1:
			return math.atan2(x0 + (x1 - x0) * (w - y0) / (y1 - y0), w - centre[1])
	return None


WINDSCREEN_NOSE = 4.0   # inches behind the windscreen's front base over which its edge widens to the base line


def angles_at(station, centre, outline=None):
	# The half-ring's angles: SILL even steps from the top down to the sill's
	# angle, and even steps on to the keel, so one column runs on the sill
	b, w = sill_point(station)
	sill = math.atan2(b, w - centre[1])
	# Ahead of the bow the column follows the windscreen's lower edge (on the
	# outline, where given), rounding into the centreline at its front base
	# over WINDSCREEN_NOSE inches; ahead of that it eases back
	layout = LAYOUT["canopy"]
	front, bow = layout["windscreen"]["station"], layout["bow"]["station"]
	least = 0.03
	edge = windscreen_edge(station, outline, centre) if outline is not None and front <= station < bow else None
	if edge is not None:
		sill = max(least, least + (edge - least) * ease((station - front) / WINDSCREEN_NOSE))
	elif front <= station < bow:
		sill = max(least, sill * (station - front) / (bow - front))
	elif front - 12 < station < front:
		f = (front - station) / 12
		sill = least + (sill - least) * f * f * (3 - 2 * f)
	upper = [sill * i / SILL for i in range(SILL)]
	lower = [sill + (math.pi - sill) * i / (len(ANGLES) - 1 - SILL) for i in range(len(ANGLES) - SILL)]
	# Behind the forebody the steps below the sill run evenly along the rear
	# fuselage's outline instead: even angles would leave a nacelle's top,
	# nearly level with the centre, between two steps, and the ring's chord
	# across it inches under it. Ahead of JOIN they follow the outline at
	# JOIN, eased in from the loft's end, so the columns stay put where the
	# nacelles join
	weight = ease((station - LOFT[1]) / (JOIN - LOFT[1]))
	if weight > 0:
		even = spread(max(station, JOIN), sill, len(lower))
		lower = [(1 - weight) * a + weight * b for a, b in zip(lower, even)]
	return upper + lower


DENSE = [math.pi * i / 900 for i in range(901)]   # angles for the outline spread() measures along
OUTLINES = {}


def outline(station, start, sided=True):
	# The rear fuselage's outline at a station, densely, from the angle
	# `start` round its centre to the keel: (angles, points, the length along
	# it to each); unsided, without layout.nacelle side
	key = (round(station, 4), sided)
	if key not in OUTLINES:
		OUTLINES[key] = np.array(union_ring(station, DENSE, sided)[1])
	points, theta = OUTLINES[key], np.array(DENSE)
	keep = theta > start
	first = [np.interp(start, theta, points[:, 0]), np.interp(start, theta, points[:, 1])]
	angles = np.concatenate([[start], theta[keep]])
	path = np.vstack([first, points[keep]])
	length = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
	return angles, path, length


def spread(station, start, count):
	# `count` angles from `start` to the keel round the rear fuselage's centre
	# at a station, evenly along its outline without layout.nacelle side, as
	# along() spaces them
	angles, _, length = outline(station, start, False)
	return [float(a) for a in np.interp(np.linspace(0.0, length[-1], count), length, angles)]


def along(station, start, count):
	# `count` points from `start` to the keel, evenly along the outline
	# without layout.nacelle side, then at the same angles on the outline
	# with it: spaced along the sided outline, the points under the nacelles
	# moved with the side's length and the blister's edges creased the skin
	# 3.7 deg where the chords between them cut its curve differently from
	# station to station
	angles, _, length = outline(station, start, False)
	turns = np.interp(np.linspace(0.0, length[-1], count), length, angles)
	theta, path, _ = outline(station, start)
	return [(float(np.interp(a, theta, path[:, 0])), float(np.interp(a, theta, path[:, 1]))) for a in turns]



def legs(station):
	# The unsided outline from the top centreline to the keel split where the
	# nacelle takes it over from the body (crease()), at the nacelle's top,
	# its outboard side and its bottom (where it crosses the nacelle's centre
	# buttline and waterline): (angles, lengths, the five legs' ends along it)
	angles, path, length = outline(station, 0.0, False)
	b, w = nacelle_at(station)[:2]
	x, y = path[:, 0], path[:, 1]
	top = int(np.argmax((x[:-1] - b) * (x[1:] - b) <= 0))
	side = top + int(np.argmax(x[top:]))
	bottom = side + int(np.argmax((y[side:-1] - w) * (y[side + 1:] - w) <= 0))
	bottom = bottom + int(np.argmax((x[bottom:-1] - b) * (x[bottom + 1:] - b) <= 0))
	seam = min(float(np.interp(crease(station), angles, length)), float(length[top]) - 1.0)
	return angles, length, [seam, float(length[top]), float(length[side]), float(length[bottom]), float(length[-1])]


def crease(station):
	# The angle round the body's centre at which a nacelle takes the
	# outline over from the body and the deck, walking out from the top: the
	# V's floor behind the speedbrake, a sharp turn that columns spaced
	# along the outline cut off by more or less from ring to ring
	top, bottom = core_top(station), smooth(CORE["bottom"], station)
	upper, half = core_widths(station)
	centre = (0.0, (top + bottom) / 2)
	b, w, a, up, down = nacelle_at(station)
	others = [((0.0, centre[1]), ((upper, half), (top - bottom) / 2), core_power(station))]
	deck = deck_top(station)
	if deck is not None and deck > w + 0.25:
		others.append(((0.0, w), (deck_half(station), deck - w, DECK_BELOW), DECK_EXPONENT))
	directions = [(math.sin(t), math.cos(t)) for t in DENSE]
	nacelle = np.array(exit_distances((b, w), (a, up, down), 2.3 + (2.0 - 2.3) * rounding(station), centre, directions))
	rest = np.max([exit_distances(c, h, n, centre, directions) for c, h, n in others], axis=0)
	return DENSE[int(np.argmax(nacelle > rest))]


SHARES = {}


def spaced(station, count):
	# `count` points from the top centreline to the keel behind the speedbrake,
	# evenly along each leg of the outline between the nacelle's top, its
	# outboard side and its bottom, each leg holding the steps it holds where
	# the tail's spacing has eased in: spaced along the whole outline, the V
	# forming between the nacelles lengthened its top leg and moved every step
	# below it from station to station
	if count not in SHARES:
		_, _, ends = legs(TAIL["narrows"][0] + TAIL_EASE)
		steps = [round((count - 1) * e / ends[-1]) for e in ends]
		SHARES[count] = [b - a for a, b in zip([0] + steps[:-1], steps)]
	angles, length, ends = legs(station)
	marks = []
	for (a, b), n in zip(zip([0.0] + ends[:-1], ends), SHARES[count]):
		marks += list(np.linspace(a, b, n + 1)[:-1])
	turns = np.interp(marks + [ends[-1]], length, angles)
	theta, path, _ = outline(station, 0.0)
	return [(float(np.interp(a, theta, path[:, 0])), float(np.interp(a, theta, path[:, 1]))) for a in turns]


TAIL_EASE = 16.0   # inches behind the speedbrake over which the tail's spacing eases in (union_ring())

# the last two: the nozzles' flaps' start, and the nacelles' lips over them (layout.nacelle end)
AFT_STATIONS = [412, 420, 435, 450, 470, 490, 510, 530, 550, 570, 590, 610, 630, 650, 670, LAYOUT["nozzle"]["start"], LAYOUT["nozzle"]["start"] + LAYOUT["nacelle"]["end"]["lip"]]


def polar(points, centre, angles):
	# A half-outline (top to keel) resampled at the angles round centre: along
	# each ray, its farthest crossing (every segment at once, the same sums on
	# each as one at a time)
	out = []
	ends = np.asarray(points, float)
	ex, ey = ends[1:, 0] - ends[:-1, 0], ends[1:, 1] - ends[:-1, 1]
	ox, oy = ends[:-1, 0] - centre[0], ends[:-1, 1] - centre[1]
	for theta in angles:
		d = (math.sin(theta), math.cos(theta))
		den = d[0] * ey - d[1] * ex
		crossed = np.abs(den) >= 1e-12
		with np.errstate(divide="ignore", invalid="ignore"):
			t = (ox * ey - oy * ex) / den
			u = (ox * d[1] - oy * d[0]) / den
		hit = crossed & (u >= -1e-9) & (u <= 1 + 1e-9) & (t > 0.0)
		best = float(t[hit].max()) if hit.any() else 0.0
		if theta in (0.0, math.pi) or best == 0.0:
			# the centreline: the outline's own end, which the ray may graze
			end = points[0] if theta < 1 else points[-1]
			best = max(best, abs(end[1] - centre[1]))
		out.append((centre[0] + d[0] * best, centre[1] + d[1] * best))
	return out


def beneath(starboard, bl, level=False):
	# The highest point of a half-ring (fuselage) above a buttline, or None;
	# `level`: on its stretches closer to level than upright only, so a wall
	# leaning in over a part beside it is not taken for a floor under it
	best = None
	for (b0, w0), (b1, w1) in zip(starboard, starboard[1:]):
		if (b0 - bl) * (b1 - bl) <= 0 and b0 != b1 and not (level and abs(w1 - w0) > abs(b1 - b0)):
			w = w0 + (w1 - w0) * (bl - b0) / (b1 - b0)
			best = w if best is None else max(best, w)
	return best


LEX_STATIONS = 48   # rings from the apex to the junction
# Heights above the keel of the LEX's upper root at the traced sections
# (views.py), where its top leaves the body's wall
LEX_ROOT = {253: 42.6, 296: 43.0, 357: 42.7}


def section_fall(station):
	# The LEX's upper surface across its span at a traced section (FS 253, 296
	# or 357): how far it has fallen from its root toward its edge, as a share
	# of the whole fall, at each twentieth of the way out, read off the
	# section's own top from where it leaves the body's wall (the first
	# buttline from which it drops under an inch in the next: FS 357's top
	# there stands 0.6 in over LEX_ROOT's height, and a test against that
	# height started its fall 5 in out) to its edge (lex.underside). The
	# three fall faster over their outer half than any one curve through them
	# all: one curve stood FS 357's top 1.0-1.5 in over its section within 7
	# in of the edge
	sec = next(s for s in FACTS["lex"]["underside"]["value"] if s["station"] == station)
	outline = TRACED[str(station)]["outline"]

	def top(bl):
		found = [w0 + (w1 - w0) * (bl - b0) / (b1 - b0) for (b0, w0), (b1, w1) in zip(outline, outline[1:]) if (b0 - bl) * (b1 - bl) <= 0 and b0 != b1]
		return max(found)

	edge = sec["edge"] - 0.05
	root = sec["heights"][0][0]
	while top(root) - top(root + 1.0) > 1.0:
		root += 0.25
	high, low = top(root), top(edge)
	shares = [min(1.0, max(0.0, (high - top(root + (edge - root) * k / 20)) / (high - low))) for k in range(21)]
	for k in range(1, 21):
		shares[k] = max(shares[k], shares[k - 1])
	return [(k / 20, s) for k, s in enumerate(shares)]


LEX_FALLS = []   # [(station, its fall)] for the traced sections, built on first use


def lex_fall(station, t):
	# The fall's share at a share t of the span: each traced section's own,
	# run between them along the stations and held past the first and last
	if not LEX_FALLS:
		LEX_FALLS[:] = [(sec["station"], section_fall(sec["station"])) for sec in FACTS["lex"]["underside"]["value"]]
	return smooth([(s, smooth(fall, t)) for s, fall in LEX_FALLS], station)
LEX_PROUD = 0.01    # inches the LEX's edge stands over the wing it rides: 0.14 in over it a strip of its side showed, and 0.05 in under it the wing showed through the half inch inside the edge
LANDED = 0.04       # inches the LEX's top stands off what it has landed on, at its aft edge
EASE = 20.0         # inches behind the junction its top's interior takes to turn from the edge line onto the wing's nose
RIDE = 0.05   # inches the LEX's underside rides over the skin rising under it behind FS 357


def lex(side, widths):
	# The leading-edge extension: a wedge off the body's side from its apex to
	# the LEX-wing junction, then a fairing behind the junction that eases its
	# upper surface down onto the nacelle's shoulder and the wing root, so the
	# LEX runs into the wing with no step. Its span is TM-101724's at FS 253,
	# 296 and 357, run between them and forward by cr186938's graph; its root
	# stands where the traced TP-3111 sections put it above the keel, its edge
	# where three side photos see it (layout.lex edge), and so does its nearly
	# flat underside (lex.underside) where the traced sections put it; at the
	# junction (tp3111, FS 404.05) its edge meets the wing's leading edge.
	# Spans and heights run on smooth curves through those knots. Behind FS
	# 357 its underside comes down through the splitter's top (layout.inlet)
	# to the wing's lower surface by the wing root's leading edge (layout.lex
	# underside), so the root lies inside it, and on aft just under that
	# surface, riding just over the cowl and the nacelle where they rise
	# above it. Behind the junction its top comes down onto the wing root's
	# upper skin (layout.wing root) along its aft edge, which the photos put
	# on a diagonal (layout.lex aft), its outer side held at the flap's inner
	# end until that edge, and inboard of the walkway's corner down onto the
	# fuselage's shoulder along the same edge's run in to its square end. Its upper
	# surface never dips under what lies beneath it (the fuselage, the wing),
	# so the two never cross in a ragged line where they run nearly level.
	name = side_name(side)
	wing = SURFACES[f"wing_{name}"]
	# The apex where the photos put it (layout.lex), cr186938's graph from FS
	# 220 aft (its first point, read near zero, would start the LEX 7 in early)
	start = LAYOUT["lex"]["apex"]
	apex = start["station"]
	graph = [(apex, 0.0)] + [tuple(k) for k in FACTS["lex"]["graph"]["value"] if k[0] >= 220]
	measured = {r["station"]: r["span"] for r in FACTS["lex"]["sections"]}
	ratio = [(s, span / smooth(graph, s)) for s, span in measured.items()]
	junction = value(FACTS["wing"]["junction"])
	reach = LAYOUT["surfaces"]["lef"]["inner"][0]   # the junction's buttline
	hold = reach - 0.25   # the edge's there and behind it, clear of the flap's inner end
	meet = ORIGIN["waterline"] + wing.point(hold, 0).z / INCH
	# Heights above the keel of the LEX's upper root and of its edge, read off
	# the traced sections at FS 253, 296 and 357 (views.py), and at the apex.
	# The edge's waterline is where the side photos see it, from the apex on
	# to the wing's leading edge at the junction (the sections read it up to
	# 1.24 in higher); the upper surface falls to it from the root, so it
	# comes down toward the sections' own upper surface near the edge
	root_height = [(apex, start["waterline"] - profile("keel", apex))] + sorted(LEX_ROOT.items())
	edge_line = [(apex, start["waterline"])] + [tuple(k) for k in LAYOUT["lex"]["edge"]] + [(junction, meet)]

	def root_line(station):
		return profile("keel", min(station, junction)) + smooth(root_height, station)

	# The underside: the traced sections' heights above the keel at each share
	# of the span (each section's own root to edge), run between them along
	# the stations and held behind FS 357
	sections_ = FACTS["lex"]["underside"]["value"]

	def traced(station, t):
		return smooth([(sec["station"], smooth([((bl - sec["heights"][0][0]) / (sec["edge"] - sec["heights"][0][0]), h) for bl, h in sec["heights"]], t)) for sec in sections_], station)

	def wing_low(station, bl):
		# the inner wing's lower surface over a buttline (its root's, BL 40,
		# inboard of that), or None off its chord
		bl = max(bl, 40.0)
		leading, chord, _ = wing.station(bl)
		x = (station - (456 - leading.x / INCH)) / chord
		return ORIGIN["waterline"] + wing.point(bl, x, -1).z / INCH if 0 <= x <= 1 else None

	cover = LAYOUT["lex"]["underside"]["clearance"]
	floor_ = wing_low(junction, 40.0) - cover   # the wing root's lower surface under the junction

	def roof(station, bl):
		# where the underside comes down to: just under the wing root's lower
		# surface under the junction, and just under the wing's own lower
		# surface wherever that is lower
		w = wing_low(station, bl)
		return floor_ if w is None else min(floor_, w - cover)

	last = sections_[-1]["station"]
	down = 456 - wing.station(40.0)[0].x / INCH   # the wing root's leading edge

	# the inner wing's upper skin across the span at a station as its pieces
	# draw it, a straight run between their rings (Surface.piece), and between
	# those its smooth section. (Read at its span station in place of the
	# buttline its point stands at, 0.25 in further out, the LEX landed 0.4 in
	# above it)
	ringed = sorted({40.0, 50.0, reach} | {u for u in ROOT_RINGS if u < reach + 6})

	def wing_point(station, u):
		leading, chord, _ = wing.station(u)
		x = (station - (456 - leading.x / INCH)) / chord
		if not 0 <= x <= 1:
			return None
		p = wing.point(u, x, 1)
		return -side * p.y / INCH, ORIGIN["waterline"] + p.z / INCH

	def wing_line(station):
		return [p for p in (wing_point(station, u) for u in ringed) if p is not None]

	def wing_top(station, bl):
		# its height over a buttline, or None off its chord; held at its root
		# for 4 in inboard, so what settles onto it covers the root's end
		# above the nacelle
		if bl < 36:
			return None
		line_ = wing_line(station)
		if not line_:
			return None
		if bl <= line_[-1][0]:
			return between(line_, bl)
		p = wing_point(station, bl)
		p = wing_point(station, 2 * bl - p[0]) if p else None
		return p[1] if p else None

	# The edge's buttline: the root's plus the span forward of FS 357, then on
	# to the junction's buttline, held as it runs on behind (along()): where
	# it stepped 0.25 in inboard at the junction, the span's fall shifted at
	# every column, a 0.11 in notch across the top 7 in inside the edge
	knots = [(st, body_at(st, root_line(st)) + smooth(graph, st) * smooth(ratio, st)) for st in (apex, 205, 220, 240, 253, 270, 296, 320, 340, 357)]
	knots.append((junction, hold))
	# The descent behind FS 357, as a share of the way down to the roof: none
	# at FS 357, through the splitter's top (its leading edge meets the
	# underside there, layout.inlet), all of it by the wing root's leading
	# edge (BL 40), arriving level
	f0, w0, b0 = LAYOUT["inlet"]["splitter"]["edge"][0]
	inner = body_at(f0, root_line(f0)) - 1.0
	t0 = (b0 - inner) / (smooth(knots, f0) - inner)
	held = profile("keel", f0) + traced(last, t0)
	descent = [(last, 0.0), (f0, (held - w0) / (held - roof(f0, b0))), (down, 1.0)]
	stations = [apex + (junction - apex) * i / LEX_STATIONS for i in range(LEX_STATIONS + 1)]
	# The LEX's top lands on the wing's upper skin (layout.wing root), or on
	# the fuselage's shoulder inboard of the walkway's corner, along its aft
	# edge (layout.lex aft), each column at the edge's station at its buttline
	# (held past the edge's ends); its outer side stays at the leading-edge
	# flap's inner end until the edge, then follows it in to its square end,
	# where the LEX ends. (Run on to FS 468 over the nacelle instead, it stood
	# a patch 0.15-0.5 in proud of the shoulder, its side at the corner's
	# buttline crossed by the wing root's facets)
	aft = sorted((bl, fs) for fs, _, bl in LAYOUT["lex"]["aft"]["points"])
	onto = aft[0][0]   # inboard of the walkway's corner a column lands on the fuselage
	line = sorted([(bl, fs) for fs, bl in LAYOUT["lex"]["aft"]["inboard"]] + aft)
	end = line[0][1]
	# where the fuselage's shoulder runs straight on behind the LEX: the slope
	# its columns come down onto
	settled_at = end + 4.0

	def landing(bl):
		# the station a column has landed by: the aft edge's at its buttline
		return between(line, bl)

	def along(station):
		# the aft edge's buttline at a station, outboard of it the edge held
		lo, hi = line[0][0], hold
		if station <= landing(hi):
			return hi
		if station >= landing(lo):
			return lo
		for _ in range(40):
			mid = (lo + hi) / 2
			lo, hi = (mid, hi) if landing(mid) > station else (lo, mid)
		return (lo + hi) / 2

	def weight(station, bl):
		# how far the top has come down onto what lies beneath at a column
		f = max(0.0, min(1.0, (station - junction) / (landing(bl) - junction)))
		return f * f * (3 - 2 * f)

	def bridged(station, bl):
		# the wing's upper skin as the top settles over it: inboard of its
		# crest, where the root's skin falls to its end under the LEX, held at
		# the crest's height while the aft edge stands 2-6 in or more outboard
		# of the crest. (Settled onto that fall, a column dipped into it and
		# lifted() raised it back out with its outboard neighbour, which then
		# stood 0.5-0.67 in over the wing beside the crest, FS 426-446, BL 43)
		w = wing_top(station, bl)
		line_ = wing_line(station)
		if w is None or not line_:
			return w
		crest_bl, crest = max(line_, key=lambda p: p[1])
		hold_ = max(0.0, min(1.0, (along(station) - crest_bl - 2.0) / 4.0))
		return w + max(0.0, crest - w) * hold_ if bl < crest_bl else w

	def rides(station):
		# the edge behind the junction: on the wing's upper skin, from its nose
		# (inboard of the walkway's corner, where its column takes the skin it
		# lands on, the wing's at the corner)
		bl = along(station)
		return drawn_on((wing_top(station, max(bl, onto)) or meet) - 0.1 * weight(station, bl), station, bl)

	panel = built([f"wing_inner_{name}"])

	def drawn_on(waterline, station, bl):
		# a height of the edge brought within 4 in of the junction onto the wing
		# as it is drawn: flat between its points along the chord, 4-12 in apart,
		# it lies up to 0.15 in under its smooth section, and the edge set on that
		# showed a strip of its side, dark, beside the flap's own seam
		hit = panel.ray_cast(at(station, waterline + 6.0, side * bl), Vector((0, 0, -1)), 12 * INCH)[0]
		if hit is None:
			return waterline
		return waterline + (ORIGIN["waterline"] + hit.z / INCH + LEX_PROUD - waterline) * max(0.0, min(1.0, (station - junction) / 4.0))

	def eased(station):
		# the edge the top's interior falls to behind the junction: the edge
		# line's run turned onto the wing over EASE in, matching both ends'
		# heights and slopes. The edge itself climbs the wing's nose at once,
		# and carried inboard by the fall that kink creased the top across
		# its span at the junction (8.6 deg 7 in inside the edge)
		far = junction + EASE
		if station >= far:
			return rides(station)
		u = (station - junction) / EASE
		p0, m0 = smooth(edge_line, junction), smooth(edge_line, junction) - smooth(edge_line, junction - 1.0)
		p1, m1 = rides(far), rides(far + 0.5) - rides(far - 0.5)
		return (2 * u ** 3 - 3 * u ** 2 + 1) * p0 + (u ** 3 - 2 * u ** 2 + u) * EASE * m0 + (3 * u ** 2 - 2 * u ** 3) * p1 + (u ** 3 - u ** 2) * EASE * m1

	def meshed(station):
		# the fuselage's half-ring as its loft draws it at a station: between
		# two of its rings each column runs straight (the edge's rings stand
		# between them, where the nacelle grows in fast)
		if station in FUSELAGE_STATIONS:
			return half_ring(station)
		s0 = max(s for s in FUSELAGE_STATIONS if s < station)
		s1 = min(s for s in FUSELAGE_STATIONS if s > station)
		(c0, h0), (_, h1) = half_ring(s0), half_ring(s1)
		f = (station - s0) / (s1 - s0)
		return c0, [(b0 + (b1 - b0) * f, w0 + (w1 - w0) * f) for (b0, w0), (b1, w1) in zip(h0, h1)]

	# a ring where the fuselage beneath has one (between its rings the fuselage
	# runs straight, and a ring between them, set over the section the rings
	# straddle, would lie off the skin the loft draws: meshed()), every inch
	# along the edge's run, so the side follows it, and at the edge's own knots
	behind = [s for s in FUSELAGE_STATIONS if junction < s < end]
	# (and every quarter inch from the walkway's corner in, where it crosses the
	# valley beside the wing's root end: an inch apart the rings' chords bridged
	# it 1 in up)
	corner = landing(onto)
	behind = sorted(set(behind) | {float(s) for s in range(math.ceil(landing(hold)), math.floor(end) + 1)}
		| {round(corner + 0.25 * k, 2) for k in range(int((end - corner) / 0.25) + 1)})
	across = 16
	# how far the top stands over the traced sections' fall behind the last of
	# them (layout.lex crown): the photos' points on it
	crown = LAYOUT["lex"]["crown"]

	def crowned(station, bl):
		inner, outer = (smooth([(row[0], row[k]) for row in crown["rise"]], station) for k in (1, 2))
		share = max(0.0, min(1.0, (bl - crown["inboard"]) / (crown["outboard"] - crown["inboard"])))
		return (inner + (outer - inner) * share) * ease((bl - crown["from"]) / (crown["inboard"] - crown["from"]))

	# the slope the fuselage runs at behind the LEX's end
	_, landed = half_ring(settled_at)
	_, beyond = half_ring(settled_at + 2)
	rings, edges, tops, sections = [], [], [], []
	for station in stations + behind:
		keel = profile("keel", min(station, junction))
		f = max(0.0, min(1.0, (station - junction) / (end - junction)))
		e = f * f * (3 - 2 * f)
		if station <= junction:
			root = root_line(station)
			edge_bl = smooth(knots, station)
			edge = smooth(edge_line, station)
			span = max(edge_bl - body_at(station, root), 0.0)
		else:
			# the outer side rides the inner wing at the flap's inner end, then
			# along the aft edge
			edge_bl = along(station)
			edge, inside = rides(station), eased(station)
		# behind the junction the root stays on the body's wall at the
		# junction's root height, wherever the root itself has settled: the
		# spine's wall, inboard of the deck that rises past that height under
		# the fairing (the union's outline there jumps out to the deck's shoulder)
		body = (body_at(station, root) if station <= junction else core_at(station, root_line(junction))) - 1.0
		edge_bl = max(edge_bl, body + 1.0)
		_, starboard = half_ring(station) if station <= junction else meshed(station)
		inlet = inlet_slice(station)

		def settle(bl):
			# what it settles toward over a buttline: the line through the
			# skin where its column lands at the slope the fuselage runs at
			# behind the LEX, so it comes down straight onto the skin.
			# (Settling toward the skin station by station, it dived to
			# the nacelle's top at JOIN, 2.5 in below where it lands, and rose
			# again with the nacelle's shoulder: a trough across the LEX)
			here = beneath(starboard, bl)
			at_ = landing(bl)
			if station >= at_:
				return here
			w, ahead = beneath(landed, bl), beneath(beyond, bl)
			# only for the columns that land on the fuselage, inboard of the
			# walkway's corner: one outboard of it lands on the wing at
			# the aft edge (landing()) and settles onto what lies under it
			# at its own station, and the landing rings' edge, its slope
			# carried 30 in forward, stood such a column 2 in proud (FS 424,
			# BL 48). (Judged by what lay under each column instead, a column
			# switched target as the inlet's edge passed under it: a 0.4 in
			# step at FS 411, BL 38.5)
			foot = beneath(meshed(at_)[1], bl)
			if w is None or ahead is None or foot is None or bl >= onto:
				return here
			return foot + (station - at_) * (ahead - w) / 2

		def under(bl, level=False):
			# the highest skin over a buttline: the fuselage's, or ahead of JOIN the inlet's
			found = [w for w in (beneath(starboard, bl, level), beneath(inlet, bl, level) if inlet else None) if w is not None]
			return max(found, default=None)

		# Ahead of FS 253 the blade's lip over its root and its least
		# thickness shrink with its span as its thickness does, to nothing at
		# the apex, so it starts from the wall as an edge, not a slab
		share = min(1.0, span / measured[253]) if station < 253 else 1.0

		def clear(by, share_, wing=False):
			# how far its top stands off what lies beneath, at a share of its
			# way down onto it: never so close that the skin's facets beneath
			# stand through it, then on the fuselage flush over the last 2 in
			# to where it has landed (the wing's facets, turning to its nose,
			# stand up to 0.1 in over its columns)
			gap_ = 0.25 * (1 - share_) + 0.15 * share_
			return gap_ if wing else LANDED + (gap_ - LANDED) * ease((by - station) / 2.0)

		clearance = 0.25
		if station > junction:
			# its root settles onto the fuselage beside the body's wall, and it
			# hugs what lies beneath ever closer (clear()), flush at its end
			floor = settle(body + 1.5)
			settled = (floor if floor is not None else edge) + clear(end, 1.0)
			root = root_line(junction) + (settled - root_line(junction)) * e
			clearance = clear(end, e)
		top = []
		for k in range(across + 1):
			t = k / across
			# behind the walkway's corner each column stands at its buttline
			# there, until the edge passes it and cuts it off: drawn in with the
			# edge instead, the columns crossed the valley beside the wing's
			# root end aslant and the skin bridged it 0.9 in up
			bl = body + (edge_bl - body) * t if station <= corner else min(body + (max(edge_bl, onto) - body) * t, edge_bl)
			# the blade's own upper surface: the traced sections' fall from root to edge
			wl = root + 0.5 * share - (root + 0.5 * share - edge) * lex_fall(station, t) + (crowned(station, bl) if k < across else 0.0)
			gap = clearance
			if station > junction:
				# behind the junction it settles, once, onto what lies beneath, from
				# the blade with its root as it stands at the junction (the root
				# settling as well would settle it twice) and its edge riding the
				# wing, each column landed at the aft edge's station at its
				# buttline; its first column, inside the body's wall, onto its
				# settled root. Its interior falls to the eased edge, held
				# above the wing's nose where that rises past it (below)
				ek = e if k == 0 else weight(station, bl)
				gap = clear(end if k == 0 else landing(bl), ek, bl >= onto)
				wl = root_line(junction) + 0.5 - (root_line(junction) + 0.5 - (edge if k == across else inside)) * lex_fall(junction, t) + (crowned(station, bl) if k < across else 0.0)
				floor = settled if k == 0 else max([w for w in (settle(bl), bridged(station, bl)) if w is not None], default=wl)
				under_, wl = wl, wl * (1 - ek) + (floor + gap) * ek
				if k == across and bl >= onto:
					# the edge on the wing it rides (rides()) until it turns
					# in along the aft edge, then up onto the gap the top keeps
					# over the wing within 2 in: on that gap from the junction on,
					# its side stood 0.14-0.25 in over the wing beside the flap
					wl = under_ + (wl - under_) * ease((station - landing(hold)) / 2.0)
			if 0 < k < across:
				floor = max([w for w in (under(bl, level=True), bridged(station, bl)) if w is not None], default=None)
				if floor is not None and bl > body + 0.5:
					wl = max(wl, floor + gap)
			top.append((bl, wl))
		if station > junction:
			top = lifted(top, [starboard, wing_line(station)] + ([inlet] if inlet else []), clearance)
			top = [point if point[0] < edge_bl - 1e-6 else top[-1] for point in top]   # the columns cut off, on the edge

		def underside(t, bl, wl):
			# the underside under the upper surface's wl at a share of the
			# span: ahead of FS 253 its thickness there shrinking with the
			# span; the traced sections to FS 357; then down to the roof
			if station > junction:
				b = roof(station, bl)
			elif station < 253:
				# the depth at FS 253 under the top there, so the two meet
				thick = smooth(root_height, 253) + 0.5 - (smooth(root_height, 253) + 0.5 - (smooth(edge_line, 253) - profile("keel", 253))) * lex_fall(253, t) - traced(253, t)
				b = wl - thick * span / measured[253]
			else:
				b = keel + traced(min(station, last), t)
				if station > last:
					b += (roof(station, bl) - b) * onward(descent, station)
			# on what rises under it (the cowl, the nacelle, the deck beside the
			# spine), just clear of it, never round it: what it enclosed would
			# go as hidden faces
			skin = under(max(bl, body + 1.5)) if station > last else None
			if skin is not None:
				b = max(b, skin + ride)
			return min(b, wl - (0.3 * share if station <= junction else 0.1))

		# between the fuselage's rings (the aft edge's own rings) its loft's
		# quads, split across their diagonals where the nacelle grows in fast,
		# stand up to 0.35 in above their columns' straight runs: ride over that
		ride = RIDE if station <= junction or station in FUSELAGE_STATIONS else RIDE + 0.45
		bottom = [(bl, underside(k / across, bl, wl)) for k, (bl, wl) in enumerate(top)]
		if station > last:
			bottom = lifted(bottom, [starboard] + ([inlet] if inlet else []), ride)
		if station > junction:
			# where its top has come down onto the skin, inside the skin under
			# it: ridden clear of the skin's quads it stood 0.5 in over the top.
			# A quarter inch under it: 0.06 in under, the last section's top and
			# bottom faces folded through each other at the square end, and the
			# mesh came out with two open loops there (FS 451.3-452, BL 19-28)
			bottom = [(bl, min(wl, top[k][1] - 0.25)) for k, (bl, wl) in enumerate(bottom)]
		# its root inside the body's wall at its own height too
		wall = body_at(station, bottom[0][1]) if station <= junction else core_at(station, bottom[0][1])
		bottom[0] = (min(body, wall - 1.0), bottom[0][1])
		sections.append((station, top, bottom))
	for station, top, bottom in sections:
		points = top + list(reversed(bottom[1:-1])) + [bottom[0]]
		rings.append([at(station, h, side * b) for b, h in points])
		tops.append((station, top))
		if station <= junction:
			edges.append(at(station, top[-1][1], side * top[-1][0]))
	# the slot along the LEX's root (layout.lex slot), the boundary layer bleed
	# slot: open through the LEX from its top into the cavity beneath it, as
	# cr165859's bleed slots pass the air under the LEX up through it and
	# tp3478's FS 441 section draws it, faired over there with the cavity
	# between the inlet and the LEX's underside. Its outline a stadium the
	# slot's width wide between its triangulated ends, its walls straight down
	slot = LAYOUT["lex"]["slot"]
	(f0, w0, b0), (f1, w1, b1) = slot["front"], slot["aft"]
	half = slot["width"] / 2
	along = Vector((f1 - f0, b1 - b0)).normalized()
	beside = Vector((-along.y, along.x))
	outline = []
	for (f, b), turn in (((f1, b1), 0.0), ((f0, b0), math.pi)):
		for k in range(9):
			d = along * math.cos(turn - math.pi / 2 + math.pi * k / 8) + beside * math.sin(turn - math.pi / 2 + math.pi * k / 8)
			outline.append((f + half * d.x, b + half * d.y))
	cutter = loft([[at(f, w, side * b) for f, b in outline] for w in (max(w0, w1) + 6.0, min(w0, w1) - 30.0)])
	node(f"lex_{name}", mesh=recessed(loft(rings), outward(cutter)))
	MARKS[f"lex_apex_{name}"] = (rings[0][across], f"lex_{name}")
	CURVES[f"lex_edge_{name}"] = (edges, f"lex_{name}")
	fence(side, tops)


def lifted(top, skins, clearance):
	# The fairing's upper points (BL, WL), raised so the straight run between
	# each two of them, past its first, clears every corner of the skins
	# beneath (polylines of (BL, WL)) by the clearance, not just the skin under
	# the points themselves: a sharp corner between two points stands through
	# the run across it. Corners an inch or more above a run are a wall it
	# meets, not a skin it lies on
	out = list(top)
	for _ in range(3):
		for k in range(1, len(out) - 2):
			(b0, w0), (b1, w1) = out[k], out[k + 1]
			short = max([w + clearance - (w0 + (w1 - w0) * (b - b0) / (b1 - b0)) for skin in skins for b, w in skin if b0 < b < b1], default=0.0)
			if 0 < short < 1.0:
				out[k], out[k + 1] = (b0, w0 + short), (b1, w1 + short)
	return out


def fence(side, tops):
	# The LEX fence: a plate standing on tp3111's base line (lex.fence: FS
	# 378.17 to 410.33 at BL 42) up to the top corners the photos measure
	# (layout.lex), leaning outboard as the fleet fence does
	name = side_name(side)
	base = FACTS["lex"]["fence"]["value"]

	def surface(station, bl):
		# the LEX's upper surface over a station and buttline
		for (s0, t0), (s1, t1) in zip(tops, tops[1:]):
			if s0 <= station <= s1:
				f = (station - s0) / (s1 - s0)
				return between(t0, bl) * (1 - f) + between(t1, bl) * f
		raise ValueError(f"FS {station} is off the LEX")

	low = [(st, surface(st, base["buttline"]) - 0.3, base["buttline"]) for st in (base["leading"], base["trailing"])]
	top = [tuple(LAYOUT["lex"]["fence"][k]) for k in ("front", "aft")]
	corners = [at(s_, w, side * b) for s_, w, b in (low[0], low[1], top[1], top[0])]
	# 0.25 in thick, centred on the plate (a cross product's side flips in the mirror)
	normal = (corners[1] - corners[0]).cross(corners[3] - corners[0]).normalized() * (0.125 * INCH)
	vertices = [c - normal for c in corners] + [c + normal for c in corners]
	faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
	node(f"lex_fence_{name}", mesh=(vertices, faces))
	MARKS[f"lex_fence_top_front_{name}"] = (corners[3], f"lex_fence_{name}")
	MARKS[f"lex_fence_top_aft_{name}"] = (corners[2], f"lex_fence_{name}")
	# the flange it stands on, lying on the skin, its lip swelling outboard
	# round a dark bolt at its front and one in its middle
	foot, line = LAYOUT["lex"]["fence"]["foot"], base["buttline"]
	count = round((foot["to"] - foot["from"]) / 0.75)
	rings, bolts = [], []
	for i in range(count + 1):
		st = foot["from"] + (foot["to"] - foot["from"]) * i / count
		reach = foot["out"] + sum(b["reach"] * max(0.0, 1 - ((st - b["station"]) / b["half"]) ** 2) ** 2 for b in foot["bosses"])
		across = [-foot["in"], -foot["in"] + 0.1, 0.0, reach * 0.35, reach * 0.7, reach - 0.1, reach]
		top = [at(st, surface(st, line + d) + (foot["thick"] if 0 < k < len(across) - 1 else -0.05), side * (line + d)) for k, d in enumerate(across)]
		rings.append(top + [at(st, surface(st, line + d) - 0.25, side * (line + d)) for d in (reach, reach / 2, -foot["in"])])
	for b in foot["bosses"]:
		st, (bl, size) = b["station"], b["bolt"]
		here = lambda s_, b_: at(s_, surface(s_, b_), side * b_)
		square = (here(st + 0.5, bl) - here(st - 0.5, bl)).cross(here(st, bl + 0.5) - here(st, bl - 0.5)).normalized()
		square = square if square.dot(UP) > 0 else -square
		bolts.append(finished(turned(here(st, bl) - square * (0.1 * INCH), square, [(0.0, size / 2), (0.1 + foot["thick"] + 0.1, size / 2), (0.1 + foot["thick"] + 0.16, size / 2 - 0.08)], sides=12), "rubber"))
	node(f"lex_foot_{name}", mesh=merge([loft(rings)] + bolts))


def exit_distance(centre, half, exponent, origin, direction, reach=120.0):
	# How far along a ray from origin a superellipse (|dx/a|^n + |dy/b|^n <= 1)
	# extends: the farthest boundary crossing, 0 if the ray misses it. half is (a,
	# b), or (a, b above the centre, b below it); a may be a pair, (above the
	# centre, below it), or {"in", "out", "sign"}, the half-widths inboard and
	# outboard (outboard where dx has the sign), with the exponent then
	# {"in", "out"} too, each of those a number or a pair (above the centre,
	# below it)
	return exit_distances(centre, half, exponent, origin, [direction], reach)[0]


def exit_distances(centre, half, exponent, origin, directions, reach=120.0):
	# exit_distance() along each of the rays from origin in `directions` at
	# once (the same sums on each sample, so the same distances)
	t = np.linspace(0.0, reach, 961)
	d = np.asarray(directions, float).reshape(-1, 2)
	x = origin[0] + d[:, :1] * t - centre[0]
	y = origin[1] + d[:, 1:] * t - centre[1]
	b = np.where(y > 0, half[1], half[-1])
	if isinstance(exponent, tuple):
		exponent = np.where(y > 0, exponent[0], exponent[1])   # above and below the centre
	if isinstance(half[0], dict):
		out = x * half[0]["sign"] > 0
		a = np.where(out, half[0]["out"], half[0]["in"])
		split = lambda e: np.where(y > 0, e[0], e[1]) if isinstance(e, tuple) else e   # above and below the centre
		exponent = np.where(out, split(exponent["out"]), split(exponent["in"]))
	else:
		a = np.where(y > 0, half[0][0], half[0][1]) if isinstance(half[0], tuple) else half[0]
	total = np.abs(x / a) ** exponent + np.abs(y / b) ** exponent
	inside = total <= 1.0
	last = len(t) - 1 - np.argmax(inside[:, ::-1], axis=1)
	# the boundary between the last sample inside and the next, where the sum
	# reaches 1 between them: the last sample alone stepped every reach by a
	# sample (1/8 in), and a step moved from station to station as a part's
	# size or exponent changed by a hair (0.1 in at FS 609-613, creasing the
	# side 4.4 deg)
	rows = np.arange(len(d))
	beyond = np.minimum(last + 1, len(t) - 1)
	low, high = total[rows, last], total[rows, beyond]
	share = np.clip((1.0 - low) / np.where(high > low, high - low, 1.0), 0.0, 1.0) * (beyond > last)
	far = t[last] + share * (t[1] - t[0])
	return [float(r) if hit else 0.0 for r, hit in zip(far.tolist(), inside.any(axis=1).tolist())]


def engine_buttline(station):
	# The engine axes: 2.33 ft either side at the aerodynamic reference centre,
	# converging aft at 2 deg (facts.json engine)
	e = FACTS["engine"]
	return value(e["buttline"]) * 12 - (station - value(FACTS["reference"]["station"])) * math.tan(math.radians(value(e["angle"])))


# The rear fuselage's parts along the stations, inches (provisional: fitted
# to the HATP views and the reference photo dvids9820808, verify/photos.py): the
# central body's top, bottom and half-width, and each nacelle's centre
# buttline and waterline, half-width and half-height above its centre. A
# nacelle starts at the inlet's mouth (MOUTH, layout.inlet), rises behind it
# to meet the wing root by FS 445 (the HATP fit's section there, which
# nothing measures yet), runs aft and inboard onto the engine axis by the
# engine face, and ends at the nozzles: these are its knots from FS 445.
# Below its centre it reaches down to layout.nacelle's line (nacelle_bottom()),
# and over the main gear doors to their blister (door_line()).
# The body's top is the spine's crown the profile measures (layout.spine), to
# FS 500, then on to the tail as fitted: the HATP side view's top line runs
# 1.8-2.9 in above it over FS 455-500. Above its centre the body is narrower
# than below ("upper"), fitted through the spine's flank points. Behind the
# speedbrake the top falls into the V between the nacelles' tops and the body
# narrows to the strip between the nozzles (layout.spine tail, narrowing()):
# carried on along the crest, it stood a flat cap between the nozzles 14 in
# above the photos' V
SPINE = LAYOUT["spine"]
TAIL = SPINE["tail"]
CORE = {
	"top": sorted([(s, w) for s, w in SPINE["crown"] if s >= 357] + [(540, 138.2), (600, 129.6)] + [tuple(SPINE["crest"][0])] + [tuple(p) for p in TAIL["top"]]),   # FS 540 and 600 as fitted (600 0.4 in under the crown the fit had, which the deck now swells back up); the photos' crest at the speedbrake's aft edge, then the tail's V
	"bottom": [(357, 84.2), (420, 83.5), (500, 84), (560, 85), (620, 88), (692, 93)],
	"half": [(357, 23.2), (404, 24), (450, 22), (550, 20), (650, 17), (692, 12)],
}


# The ridge ahead of the speedbrake stood 1.05 in outside the sky outline
# over FS 552-576 (9 photos) and 0.71 over FS 576-600 (7) on the curve through
# FS 540 and 600: the top dips under that curve between them, eased in and out
# level, so the curve and the body's widths fitted through it elsewhere stay
# as they were (knots at FS 560 and 580 turned the curve's slope at FS 540 and
# creased the spine 3.1 deg at FS 448 through the widths)
RIDGE = (540.0, 600.0, 1.1)   # from, to, and the dip's depth at its middle, inches


def core_top(station):
	# The body's top line: CORE's top, less the ridge's dip
	start, end, depth = RIDGE
	dip = depth * math.sin(math.pi * (station - start) / (end - start)) ** 2 if start < station < end else 0.0
	return smooth(CORE["top"], station) - dip


def upper_widths():
	# The body's half-width above its centre: as below it up to the LEX-wing
	# junction, where the forebody has handed over, then through each flank
	# point of layout.spine, which lies on the body's superellipse; narrowing
	# on as it does over the last two points to the speedbrake's front (FS
	# 545), the narrow ridge the photos put ahead of it (layout.spine rear, FS
	# 577), and back to as below it by FS 620. The broad top between the fins
	# is the deck's (deck_top()), not the body's: fitting the body through the
	# speedbrake's side edges stood its shoulders up in a hump at FS 592,
	# behind a dip at the ridge
	def through(s, wl, bl):
		top, bottom = core_top(s), smooth(CORE["bottom"], s)
		share = abs((wl - (top + bottom) / 2) / ((top - bottom) / 2))
		return (s, bl / (1 - share ** 2.6) ** (1 / 2.6))

	out = [(404.0, smooth(CORE["half"], 404))] + [through(*p) for p in SPINE["flank"]]
	(s0, a0), (s1, a1) = out[-2], out[-1]
	return out + [(545.0, a1 + (a1 - a0) / (s1 - s0) * (545.0 - s1) / 2), (620.0, smooth(CORE["half"], 620))]


CORE["upper"] = upper_widths()
# The deck behind the LEX: a flat top either side of the spine near the LEX
# root's height (layout.spine deck), from the nacelles' tops at JOIN, risen
# by FS 450.5, just ahead of the LEX's end; its shoulder falls outboard to WL 123 at BL
# 40.5 (a line the panel tracing triangulated over FS 451-501). Between the fins
# it carries the speedbrake: level to its front, then falling with its side
# edges (layout.spine rear, FS 600-640), each knot DECK_SWELL under them, and
# eased down behind its aft edge before it sinks inside the nacelles and ends
# (ended level with the nacelles' tops, a groove beside the spine opened in one
# ring; sunk onto the nacelles' tops by FS 580, a guess, it left the
# speedbrake's edges 1.4-2.9 in low; sunk straight from its aft edge, it
# creased the skin 6 deg there)
DECK_HALF, DECK_EXPONENT, DECK_END = 44.0, 5.0, 692.0
DECK_SWELL = 0.5   # inches the union swells the deck's top where it meets the spine and nacelles   # its half-width at the nacelles' centre height, its superellipse's exponent
# How far the deck reaches under the nacelles' centre height. The union swells the
# nacelles' sides where the deck's edge runs just inside them (2.4 in at FS 474);
# ending 0.5 in under their centre, it left that swelling as a ledge along each
# nacelle's widest line from FS 452 to 580, a 38 deg fold
DECK_BELOW = 6.0
# the deck's half-width at the nacelles' centre height where layout.nacelle
# side reshapes them: the union lets any part within a tenth of another swell
# it, and the deck's edge left where it was, 3 in inside the narrowed side,
# swelled the face 1.7 in at FS 548 (narrowing the nacelle to make up for it
# pulled its lower side in 2-3 in, where the deck doesn't reach). Solved at
# each station so the outline passes through the side's line, it came out
# 28.2-31.3 in over FS 500-596, jagged by the outline's sampling, and the
# jagged edge creased the side 3.1 deg
DECK_SIDE = 30.0
# Over the same stretch the deck is lifted DECK_LIFT in, its widest line
# DECK_BREADTH wide there, with a squarer top (DECK_SQUARE) and an elliptical
# underside, so its shoulders reach out to the fins' roots while at the
# nacelles' centre height it stays near DECK_SIDE; eased back to the narrowed
# deck over DECK_SHOULDERS. The photos put the fins' leading edges meeting the
# skin at WL 125.2 (all 12 marks of fin_root_leading, 9 photos), the fairing's
# foot triangulated there at 125.0 (layout.fin fairing), where the narrowed
# deck left the nacelle's crown falling off to 122.5; and the deck's outline
# beside the speedbrake (FS 563-606, BL 13-31) 1.5-2.9 in above it in the
# side views (sky check, 5-7 photos). The breadth narrows to 35.7 in by FS
# 585, so the fairing's triangulated foot at BL 42 behind FS 557 keeps near
# the nacelle (narrowed by FS 557, it creased the side 3.2 deg there; by FS
# 575, it stood the skin 2.9 in over the foot at FS 557). Its two turns, as
# it starts to narrow and as it eases off, are each spread over two knots
# (FS 518-530, 557-575): turning at one, under the deck raised beside the
# spine, they creased the side 3.0-3.1 deg at WL 122
DECK_LIFT, DECK_SQUARE = 8.0, 7.0
DECK_BREADTH = [(480.0, 44.0), (518.0, 43.75), (530.0, 42.9), (545.0, 40.5), (557.0, 38.1), (565.0, 37.1), (575.0, 36.35), (585.0, 35.7), (605.0, 35.5), (640.0, 33.0)]
DECK_SHOULDERS = (610.0, 640.0)
# The deck's top raised between the spine and the fins (layout.spine raise:
# its height, eased in over fade and out over out, held by the speedbrake's
# triangulated side edges, layout.spine rear)
DECK_RAISE = SPINE["raise"]


def deck_top(station):
	# The deck's top at a station, or None where it does not stand above the nacelles
	if not JOIN - 1e-6 <= station <= DECK_END:
		return None
	start = (lambda b, w, a, up, down: w + up)(*nacelle_at(JOIN))
	settled = (lambda b, w, a, up, down: w + up)(*nacelle_at(580.0))
	floor = nacelle_at(DECK_END)[1] + 0.5
	knots = [(JOIN - 4, start), (JOIN, start), (450.5, 128.05)] + [tuple(p) for p in SPINE["deck"] if p[0] > 455] + [(540.0, 126.8)] + [(s, wl - DECK_SWELL) for s, wl, bl in SPINE["rear"] if s >= 590] + [(LAYOUT["speedbrake"]["back"], SPINE["rear"][-1][1] - DECK_SWELL - 1.0), (LAYOUT["speedbrake"]["back"] + 16, SPINE["rear"][-1][1] - DECK_SWELL - 3.0), (DECK_END, floor), (DECK_END + 4, floor)]
	(a, b), (c, d) = DECK_RAISE["fade"], DECK_RAISE["out"]
	return smooth(knots, station) + DECK_RAISE["height"] * ease((station - a) / (b - a)) * (1 - ease((station - c) / (d - c)))


def deck_half(station):
	# The deck's half-width at the nacelles' centre height: DECK_HALF over the
	# shoulder the panel tracing measures (FS 451-501), then drawing in on to
	# DECK_END as it sinks into the nacelles, so its edge, just inside their
	# outboard sides, leaves them before it ends (ending at full width, it
	# creased their sides 3-7 deg; drawn in over FS 580-640 only, 4)
	# and narrowing with the body to the strip between the nozzles, where
	# between the nacelles' rings it would stand a web the photos do not show.
	# Drawn in by 12 in at FS 640: by 18 the deck's top beside the speedbrake
	# (BL 16-31) stood 1.3-1.9 in inside the sky outline over FS 576-624
	return narrowing(lambda s: smooth([(490.0, DECK_HALF), (510.0, DECK_HALF), (640.0, DECK_HALF - 12.0), (DECK_END + 20, DECK_HALF - 12.0)], s), station)


def narrowing(width, station):
	# A half-width (a function of the station) behind the speedbrake, narrowed
	# to the strip between the nozzles (layout.spine tail): its own run eased,
	# level at both ends, to half the strip's width
	start, end = TAIL["narrows"]
	return width(station) + (TAIL["strip"] / 2 - width(end)) * ease((station - start) / (end - start))


def core_widths(station):
	# The body's half-widths above and below its centre
	return narrowing(lambda s: onward(CORE["upper"], s), station), narrowing(lambda s: smooth(CORE["half"], s), station)


FLOOR = 12.0   # the body's exponent above its centre where it has narrowed to the strip (core_power())


def core_power(station):
	# The body's superellipse exponents above and below its centre. Above,
	# behind the speedbrake, eased up to FLOOR as the body narrows to the
	# strip, so that its top is the V's floor (layout.spine tail): at 2.6 it
	# stood a dome 2.8 in high over the strip's edges at FS 680, which had
	# turned to a trough between the nacelles' walls by FS 688, folding the
	# facets between 40-60 deg
	start, end = TAIL["narrows"]
	return 2.6 + (FLOOR - 2.6) * ease((station - start) / (end - start)), 2.6


def core_at(station, waterline):
	# The body's half-width at a waterline (its superellipse alone, without the
	# nacelles or the deck), 0 above or below it
	top, bottom = core_top(station), smooth(CORE["bottom"], station)
	y = waterline - (top + bottom) / 2
	share = abs(y / ((top - bottom) / 2))
	if share >= 1:
		return 0.0
	power = core_power(station)[0 if y > 0 else 1]
	return core_widths(station)[0 if y > 0 else 1] * (1 - share ** power) ** (1 / power)


NOZZLE = LAYOUT["nozzle"]   # the outer flaps' start and exit, their radii, and the axis's waterline
# its centre falls from FS 580 onto the nozzles' axis at their start
NACELLE = [(445, 30.3, 103.3, 15.3, 16.5), (470, None, 104.5, 17.5, 17.5), (520, None, 105.5, 19.5, 18.5), (580, None, 106.0, 21.0, 19.0),
	(640, None, 106.0 + (NOZZLE["waterline"] - 106.0) * (640 - 580) / (692 - 580), 20.0, 18.5), (692, None, NOZZLE["waterline"], 18.5, 17.5)]
# Each nacelle ends on its outer flaps' start circle (layout.nacelle end),
# its section eased into that circle from `round`, and runs `lip` on over the
# flaps to the fuselage's last ring: ended on its own section at FS 692, it
# stood an annulus 0.6-0.9 in round the flaps
END = LAYOUT["nacelle"]["end"]
TAIL_END = NOZZLE["start"] + END["lip"]
# inches the end's sections stand outside that circle: the skin's facets
# between its columns cut up to 0.2 in inside their corners, and on the
# circle itself the alternate flaps showed through the lip in teeth
LIP = 0.15


def rounding(station):
	# how far a nacelle's section has eased into its end circle
	return ease((station - END["round"]) / (NOZZLE["start"] - END["round"]))


# Each nacelle's upper outboard quarter aft is fuller than its section's
# superellipse (layout.nacelle shoulder): the sky check reads it 1.1 in
# inside 10-22 deg round from the top and 1.8 in at 27-41 deg over FS
# 648-684, the crown's height and the side's width as built. The quarter
# takes its own exponent, faded in over the shoulder's fade and out into
# the end circle as the section is (rounding()); the crown, the side and the
# lower half keep theirs
QUARTER = LAYOUT["nacelle"]["shoulder"]
HANDOVER = 1.2   # exponent's span over which the upper quarter turns from the flat side's exponent to the shoulder's (union_ring())


def quarter(station, power):
	# the upper outboard quarter's exponent at a station, the section's own
	# `power` where the shoulder has faded out: faded in over `fade`, and out
	# over `out` where given (the side aft of FS 672 stood outside the photos'
	# outline as the shoulder filled) or into the end circle, whichever first
	start, end = QUARTER["fade"]
	out = rounding(station)
	if "out" in QUARTER:
		first, last = QUARTER["out"]
		out = max(out, ease((station - first) / (last - first)))
	return power + (QUARTER["exponent"] - 2.3) * ease((station - start) / (end - start)) * (1 - out)


# The fuselage station where each inlet's outer skin hands over to the rear
# fuselage's nacelle, round the duct
JOIN = 440.0


def bay_power(station, power):
	# The nacelle's lower outboard quarter's exponent beside the main gear
	# legs' stowed shock struts (layout.nacelle bay): its section's own
	# `power` eased up to the bay's over the fade's first stations and back
	# over its last, so each strut's foot keeps its room under the inner door:
	# the section rounded whole at 2.3 laid the door on it (#298). Held over
	# the whole bay at 2.6, it moved the cheek box's slot 0.35 in
	bay = LAYOUT["nacelle"]["bay"]
	f0, f1, f2, f3 = bay["fade"]
	return power + (bay["exponent"] - 2.3) * ease((station - f0) / (f1 - f0)) * ease((f3 - station) / (f3 - f2))


def union_ring(station, angles=None, sided=True):
	# The rear fuselage at a station: the smooth union of the central body and
	# the two nacelles, sampled at ANGLES round the central body's mid-height.
	# The nacelles join it whole at JOIN: ahead of that the inlets' own outer
	# skins (inlets()) stand in for them, and the fuselage's ring jumps out to
	# the nacelles between its last station ahead of JOIN and JOIN itself,
	# inside them, where the ducts pass (canopy() leaves those faces out)
	top, bottom = core_top(station), smooth(CORE["bottom"], station)
	upper, half = core_widths(station)
	centre = (0.0, (top + bottom) / 2)
	core = ((0.0, centre[1]), ((upper, half), (top - bottom) / 2), core_power(station))
	default = angles is None
	turns = angles or angles_at(station, centre)
	flat = nacelle_side(station) if sided and station >= JOIN - 1e-6 else None

	def assembled(outboard):
		# the parts, the nacelles' outboard halves `outboard` wide (with the
		# side's exponent) where layout.nacelle side flattens them, and the
		# deck's edge then drawn in to DECK_SIDE
		parts = [core]
		if station >= JOIN - 1e-6:
			b, w, a, up, down = nacelle_at(station)
			power = 2.3 + (2.0 - 2.3) * rounding(station)   # a circle at the end
			upper = quarter(station, power)   # the upper outboard quarter's
			# the lower outboard quarter's, on the sided outline alone: the
			# columns are spaced along the unsided one (along()), and
			# squarer there it moved every column round the section
			below = bay_power(station, power) if sided else power
			for side in (1, -1):
				if outboard is None:
					parts.append(((side * b, w), ({"in": a, "out": a, "sign": side}, up, down), {"in": power, "out": (upper, below)}))
				else:
					# the upper quarter's exponent the greater of the shoulder's
					# and the side's, rounded within HANDOVER of where the
					# shoulder fading in overtakes the side (plainly the
					# greater, it creased the side 4.6-8.4 deg at FS 613)
					gap = abs(upper - flat[1])
					fuller = max(upper, flat[1]) + max(HANDOVER - gap, 0.0) ** 2 / (4 * HANDOVER)
					parts.append(((side * b, w), ({"in": a, "out": outboard, "sign": side}, up, down), {"in": power, "out": (fuller, max(flat[4], below))}))
			deck = deck_top(station)
			if deck is not None and deck > w + 0.25:
				wide = deck_half(station)
				if outboard is not None:
					# a smooth minimum, so the edge leaves DECK_SIDE for the
					# deck's own taper with no kink
					wide = -math.log(math.exp(-wide) + math.exp(-DECK_SIDE))
					# lifted to its shoulders (DECK_LIFT), back to the
					# narrowed deck by the shoulders' end
					k = 1 - ease((station - DECK_SHOULDERS[0]) / (DECK_SHOULDERS[1] - DECK_SHOULDERS[0]))
					lift = DECK_LIFT * k
					breadth = wide + (min(smooth(DECK_BREADTH, station), deck_half(station)) - wide) * k
					parts.append(((0.0, w + lift), (breadth, deck - w - lift, DECK_BELOW + lift), (DECK_EXPONENT + (DECK_SQUARE - DECK_EXPONENT) * k, DECK_EXPONENT + (2.0 - DECK_EXPONENT) * k)))
				else:
					parts.append(((0.0, w), (wide, deck - w, DECK_BELOW), DECK_EXPONENT))
		directions = [(math.sin(theta), math.cos(theta)) for theta in turns]
		reaches = list(zip(*(exit_distances(c, h, n, centre, directions) for c, h, n in parts)))
		ring = []
		for direction, each in zip(directions, reaches):
			r = sum(x ** 10 for x in each) ** 0.1
			ring.append((centre[0] + direction[0] * r, centre[1] + direction[1] * r))
		return ring

	ring = assembled(None)
	if flat is not None:
		# the side as the photos have it, the deck's edge drawn in (DECK_SIDE);
		# then the two outlines blended point by point by the side's weight
		# (blending the width and exponent moved the corner unevenly and
		# creased the skin 3.4-5 deg in the fades)
		width = flat[0]
		weight = flat[3]
		side = assembled(width)
		ring = [(x0 + (x1 - x0) * weight, y0 + (y1 - y0) * weight) for (x0, y0), (x1, y1) in zip(ring, side)]
	if angles is DENSE and station > TAIL["narrows"][0]:
		# the V above, and the notch below between the strip and the
		# nacelles' lower sides (walked from the keel, upside down)
		ring = walled(ring, centre, nacelle_at(station)[0], ease((station - TAIL["narrows"][0]) / TAIL_EASE), rounding(station))
		ring = [(x, -y) for x, y in reversed(valley([(x, -y) for x, y in reversed(ring)], (centre[0], -centre[1])))]
	if station >= JOIN - 1e-6:
		ring = grooved(station, ring)
	if default and station >= JOIN - 1e-6:
		# from JOIN aft the steps below the sill are points evenly along the
		# outline itself, its leaps included: where the centre cannot see into
		# a hollow (the tunnel between the nacelles, beside the body's wall
		# under a nacelle's crown) the outline leaps between two rays, and a
		# point cast at an angle near one lands on one side or the other from
		# station to station, twisting the loft's facets
		sill = angles_at(station, centre)[SILL]
		ring = ring[:SILL] + along(station, sill, len(ring) - SILL)
		if station > TAIL["narrows"][0]:
			# behind the speedbrake the steps run evenly along the outline's
			# legs (spaced()), eased in from the sill's split: as the
			# top falls into the V between the nacelles the steps above the
			# sill (a tenth of the outline, on the strip) and the sparser ones
			# below met its walls differently from station to station, and
			# twisted the facets between. Each step's angle is eased, and the
			# point taken on the outline there (eased point by point, the steps
			# cut inside the outline by up to an inch)
			weight = ease((station - TAIL["narrows"][0]) / TAIL_EASE)
			theta, path, _ = outline(station, 0.0)
			turn = lambda p: math.atan2(p[0] - centre[0], p[1] - centre[1])
			turns = [turn(a) + (turn(b) - turn(a)) * weight for a, b in zip(ring, spaced(station, len(ring)))]
			ring = [(float(np.interp(a, theta, path[:, 0])), float(np.interp(a, theta, path[:, 1]))) for a in turns]
	return centre, ring


def walled(ring, centre, side, weight, level, drop=0.25):
	# Behind the speedbrake the V between the nacelles' tops: its walls run
	# straight from the strip's edge, where the top leaves its level by
	# `drop` inches, to where they touch a nacelle's rounded top (the outline
	# there highest seen from the edge, inboard of the nacelle's centre
	# buttline `side`), each sample moved out along its ray onto the wall,
	# by `weight` (the V eased in behind the speedbrake). By `level` the
	# walls give way to the nacelles' own round sides down to the strip, the
	# strip carried across to them: at the nozzles the V reaches the gap
	# between their rings (layout.spine tail), where straight walls stood
	# 0.6 in inside the rings above the strip. The union of the body and the
	# nacelles left a groove 1.3-3 in deep along each of the strip's edges
	# from FS 676 to the end, the facets between folded 60-100 deg; and
	# where no ray from the centre meets a nacelle's inboard wall, a notch
	# the loft's columns crossed in shards
	top = ring[0][1]
	c = next((k for k, (x, y) in enumerate(ring) if abs(y - top) > drop), None)
	if c is None or c == 0 or weight <= 0:
		return ring
	c -= 1
	(x0, y0) = ring[c]
	reach = [k for k in range(c + 1, len(ring)) if x0 < ring[k][0] <= side]
	if not reach:
		return ring
	touch = max(reach, key=lambda k: math.atan2(ring[k][1] - y0, ring[k][0] - x0))
	across = next((k for k in reach if ring[k][1] >= y0), touch)

	def onto(k, far):
		# sample k moved out along its ray onto the chord from the edge to
		# sample `far` (as it is, beyond it or where the chord runs inside it)
		x, y = ring[k]
		if k >= far:
			return x, y
		(x1, y1), dx, dy = ring[far], x - centre[0], y - centre[1]
		ex, ey = x1 - x0, y1 - y0
		det = dx * ey - dy * ex
		if abs(det) < 1e-12:
			return x, y
		t = ((x0 - centre[0]) * ey - (y0 - centre[1]) * ex) / det
		return (centre[0] + dx * t, centre[1] + dy * t) if t > 1.0 else (x, y)

	out = list(ring)
	for k in range(c + 1, max(touch, across)):
		(ax, ay), (bx, by) = onto(k, touch), onto(k, across)
		x, y = ring[k]
		wall = (ax + (bx - ax) * level, ay + (by - ay) * level)
		out[k] = (x + (wall[0] - x) * weight, y + (wall[1] - y) * weight)
	return out


def valley(ring, centre, leap=1.0, stride=4):
	# Behind the speedbrake the top falls into a V between the nacelles'
	# tops, whose walls below where a ray from the centre grazes a nacelle no
	# ray meets: there the outline dives down the strip's side and leaps back
	# up onto the nacelle, a notch the loft's columns crossed in shards. Each
	# leap outward of more than `leap` inches between neighbouring samples is
	# closed by the chord across the notch's mouth, from where the dive begins
	# (going back from the leap, the first `stride` samples running nearer
	# level than steep: the samples step in hundredths of an inch) to the
	# leap's far side. Bridged instead by the flattest chord over the outline
	# before it, the notch took the visible trough beside the strip with it
	# as soon as it opened, and the skin folded there
	r = [math.hypot(x - centre[0], y - centre[1]) for x, y in ring]
	out = list(ring)
	for i in range(len(ring) - 1):
		if r[i + 1] - r[i] <= leap:
			continue
		c = i
		while c >= stride and abs(ring[c][1] - ring[c - stride][1]) > abs(ring[c][0] - ring[c - stride][0]):
			c -= 1
		(x0, y0), (x1, y1) = ring[c], ring[i + 1]
		for k in range(c + 1, i + 1):
			f = (k - c) / (i + 1 - c)
			out[k] = (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
	return out


def nacelle_side(station):
	# layout.nacelle side: between the flap and the stabilator the photos put
	# each nacelle's outer face flatter than its section's superellipse: the
	# formation strips on it (line) inboard of its widest line, its lower
	# corner seen from below (corner) outboard of it. There the outboard half
	# of the section takes the half-width and exponent that pass through both
	# (each's mean point), easing back to
	# the section's own over the fades either side; the inboard half keeps
	# its shape. Behind the main gear bay the outboard quarter below the
	# centre is rounder than that (lower): the photos' outlines seen from
	# under the jet stand inside a corner as square as the side's. Returns
	# the side's (half-width, exponent) outboard, the line's waterline, the
	# weight the outline takes it by and the lower quarter's exponent, or None
	side = LAYOUT["nacelle"]["side"]
	start, end = side["fade"]
	if not start < station < end:
		return None
	line, corner = side["line"], side["corner"]
	first, last = line[0][0], max(line[-1][0], corner[-1][0])
	weight = ease((station - start) / (first - start)) if station < first else ease((end - station) / (end - last)) if station > last else 1.0
	b, w, a, up, down = nacelle_at(station)
	# one point of each for the whole side (the strips' ends 0.3 in apart):
	# held past their ends, points interpolated along the stations creased
	# the skin where they stopped
	lw, lb = (float(np.mean([p[k] for p in line])) for k in (1, 2))
	cw, cb = (float(np.mean([p[k] for p in corner])) for k in (1, 2))

	def reach(n):
		# the half-width through the line's point at exponent n, and how far
		# outside the superellipse the corner's point then lies
		height = up if lw > w else down
		width = (lb - b) / (1 - abs((lw - w) / height) ** n) ** (1 / n)
		return width, abs((cb - b) / width) ** n + abs((cw - w) / (up if cw > w else down)) ** n - 1

	low, high = 2.3, 8.0
	if reach(low)[1] <= 0:
		n = low
	else:
		for _ in range(50):
			middle = (low + high) / 2
			low, high = (middle, high) if reach(middle)[1] > 0 else (low, middle)
		n = (low + high) / 2
	width = reach(n)[0]
	first, last = side["lower"]["fade"]
	lower = n + (side["lower"]["exponent"] - n) * ease((station - first) / (last - first))
	return width, n, lw, weight, lower


def belly(station):
	# layout.groove: the belly's height on the centreline between the
	# nacelles, the photos' line (centre, faired within its slack: each
	# knot's own from FS 555, and one for all behind the seam at FS 599,
	# where they carry on from the nacelles' lowest line, whose photo knots
	# zig-zag within their uncertainty), eased in from the body's own bottom
	# and back out to it over the fade's first and last stations
	groove = LAYOUT["groove"]
	if not BELLY:
		start, give = groove["slack"]["aft"]
		own = {s: g for s, g in groove["slack"]["centre"]}
		knots = [tuple(k[:2]) for k in groove["centre"]]
		if not set(own) <= {k[0] for k in knots}:
			raise SystemExit(f"layout.groove slack names a station with no knot: {sorted(set(own) - {k[0] for k in knots})}")
		BELLY.extend(faired(knots, [own.get(k[0], give if k[0] > start else 0.0) for k in knots[:-1]] + [0.0]))
	f0, f1, f2, f3 = groove["fade"]
	weight = ease((station - f0) / (f1 - f0)) * ease((f3 - station) / (f3 - f2))
	body = smooth(CORE["bottom"], station)
	return body + (smooth(BELLY, station) - body) * weight


BELLY = []   # the centreline's faired knots, worked out once (belly())


def grooved(station, ring, step=0.05):
	# layout.groove: between the nacelles the outline below their centres
	# runs from the belly's centreline (belly()) to each nacelle's lowest
	# point on a smoothstep, level at both ends, so each nacelle rounds
	# whole into a single soft groove (user, 2026-12-02, #298: round
	# nacelles as the old model's, departing from the photos' flat bays). The
	# union of the body and the nacelles met in a V 8-10 in deep at the
	# body's corners, and rounded off at a fixed radius it left the body's
	# bottom bulging between two ridges; the photos' points on the inner
	# doors' inboard edges lie within 0.4 in of the smoothstep. The ring's
	# points there each moved onto it at their own buttline
	b, w = nacelle_at(station)[:2]
	xs = np.arange(0.0, b + 4.0, step)
	low = np.full(len(xs), np.inf)
	for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
		if max(y0, y1) > w or x0 == x1:
			continue
		i0, i1 = np.searchsorted(xs, min(x0, x1)), np.searchsorted(xs, max(x0, x1), side="right")
		if i1 > i0:
			low[i0:i1] = np.minimum(low[i0:i1], y0 + (y1 - y0) * (xs[i0:i1] - x0) / (x1 - x0))
	k = int(np.argmin(np.where(xs > 0.5 * b, low, np.inf)))
	if not np.isfinite(low[k]):
		return ring
	touch, floor, centre = float(xs[k]), float(low[k]), belly(station)
	# eased in over the fade's first stations, as the centreline is: at JOIN
	# the ring is the inlets' outer skins' end (inlets()), and grooved there
	# it stood 10.8 in out of them
	f0, f1 = LAYOUT["groove"]["fade"][:2]
	weight = ease((station - f0) / (f1 - f0))
	out = []
	for x, y in ring:
		if abs(x) < touch and y < w:
			u = abs(x) / touch
			y += (centre + (floor - centre) * u * u * (3 - 2 * u) - y) * weight
		out.append((x, y))
	return out


FLUSH = 0.06   # how far a plate laid on the skin (a lens, a probe's plate) stands off it, in: enough to keep it out of the skin's facets


def flush(tree, ends, side, width, inward, proud=FLUSH, under=0.05, steps=6, across_steps=6, outline=None, close=None, crown=0.0):
	# A flush plate on a built face between two points ([FS, WL, BL] on the
	# right; mirrored for the left), `width` inches across: each of its points,
	# along it and across it, cast along `inward` onto the face and stood
	# `proud` off it, its back `under` beneath, so a plate follows the face it
	# is measured on, curved as it is both ways. `outline`, a share of the
	# width at each share of the length from the first end, shapes it (a lens
	# pointed at one end, rounded at both); without it the plate is a strip;
	# `close`: rows of its own there, as shares of the length, closer together
	# where the outline turns; `crown`: the share of its height it falls by
	# toward its edges
	(f0, w0, b0), (f1, w1, b1) = ends
	a, b = at(f0, w0, side * b0), at(f1, w1, side * b1)
	across = (b - a).cross(inward).normalized()
	rings = []
	for t in close or [i / steps for i in range(steps + 1)]:
		middle = a.lerp(b, t)
		share = outline(t) if outline else 1.0
		outer, inner = [], []
		for k in (-1 + 2 * j / across_steps for j in range(across_steps + 1)):
			start = middle + across * (k * share * width / 2 * INCH) - inward * (12 * INCH)
			hit, normal = tree.ray_cast(start, inward)[:2]
			if hit is None:
				raise SystemExit(f"nothing under the plate at {middle}")
			normal = -normal if normal.dot(inward) > 0 else normal
			outer.append(hit + normal * (proud * (1 - crown * max(abs(k), 1 - share) ** 4) * INCH))
			inner.append(hit - normal * (under * INCH))
		rings.append(outer + inner[::-1])
	return loft(rings)


def panes(length, count, gap):
	# The panels a formation strip is laid in, end to end with a gap between
	# them: each one's start and end along the strip, inches from its first end
	wide = (length - gap * (count - 1)) / count
	return [((wide + gap) * i, (wide + gap) * i + wide) for i in range(count)]


def paned(tree, ends, side, spec, inward):
	# A formation strip flush on a built face between two points, in its panels
	# (layout.strips panes and gap)
	a, b = np.array(ends[0], float), np.array(ends[1], float)
	length = float(np.linalg.norm(b - a))
	at_ = lambda d: (a + (b - a) * d / length).tolist()
	return merge([flush(tree, [at_(first), at_(last)], side, spec["width"], inward) for first, last in panes(length, spec["panes"], spec["gaps"])])


def lamps():
	# The formation strips and lenses the photos place (layout.strips and
	# lights): the strips on the fins' and the nacelles' outboard faces, the
	# strobes' lenses on the fins' faces, the position lights' on the LEX's
	# edges and the tail light closing the right fin's upper pod, each flush
	# on what it stands on. The tip launchers' strips are built with the
	# launchers (stores()). Each lens is coloured as its glass shows unlit
	# and takes a finish of its own, which the engine lights with its light
	# (layout.lights lenses): the red position lights' port, the green ones'
	# starboard, the strobes' strobe and the tail light's tail; the strips
	# keep lights, which the FORMATION knob lights
	strips, points, lenses = LAYOUT["strips"], LAYOUT["lights"]["points"], LAYOUT["lights"]["lenses"]
	glass = lambda side: "port" if side < 0 else "starboard"
	for side in (-1, 1):
		name = side_name(side)
		inward = Vector((0, side, 0))   # along the buttline toward the centreline
		fin = built([f"fin_{name}"])
		node(f"formation_fin_{name}", mesh=paned(fin, strips["fin"], side, strips, inward), paint="lights")
		node(f"formation_body_{name}", mesh=paned(built(["fuselage"]), strips["body"], side, strips, inward), paint="lights")
		# the strobes on the fins' faces, pills rounded at both ends standing
		# proud in their rims (fin_covers()); the
		# position lights on the LEX's edges, square across at their forward
		# end and narrowing to a rounded aft end; each cast in along the
		# buttline
		lex = lenses["lex"]
		for key, part, size, outline, finish in ((f"strobe_{name}", f"fin_{name}", lenses["strobe"], pill, "strobe"),
				(f"position_lex_{name}", f"lex_{name}", lex, lambda share: taper(share, lex["aft"]), glass(side))):
			f, w, b = points[key]["at"]
			fall = size.get("fall", 0.0) / 2
			ends = [[f - size["length"] / 2, w + fall, abs(b)], [f + size["length"] / 2, w - fall, abs(b)]]
			# the LEX's narrow aft end is a half circle: rows by its angle there
			lexed, turns = part.startswith("lex"), [PILL * (1 - math.cos(math.radians(q))) for q in range(0, 91, 15)]
			rows = [0, 0.02, 0.04] + [k / 20 for k in range(2, 17)] + [0.85 + 0.15 * math.sin(math.radians(q)) for q in (0, 18, 36, 54, 72, 84, 90)] if lexed else turns + [0.5] + [1 - x for x in reversed(turns)]
			node(f"lamp_{key}", mesh=flush(built([part]), ends, side, size["width"], inward, proud=size.get("proud", FLUSH + 0.02), steps=24, outline=outline, close=rows, crown=0.0 if lexed else 0.35), paint=finish)
	# the position lights under the outer panels, on their fairings' noses
	# (layout.wing_fairing), cast aft and up onto the nose; smaller, the nose
	# under 2 in across there; they fold and flex with the panel
	small = lenses["fold"]["width"]
	for side in (-1, 1):
		name = side_name(side)
		f, w, b = points[f"position_fold_{name}"]["at"]
		ends = [[f - small / 2, w, abs(b)], [f + small / 2, w, abs(b)]]
		lamp = f"lamp_position_fold_{name}"
		node(lamp, parent=f"wing_{name}", mesh=flush(built([f"fairing_wing_{name}"]), ends, side, small, (AFT + UP).normalized()), paint=glass(side))
		bent(lamp, BENDS[f"fairing_wing_{name}"])
	# the tail light: a round lens on the right fin's upper pod's aft end
	# (2.6 in across), centred on the pod's axis, where the photos put it
	# (layout.lights position_tail, within an inch)
	end = MARKS["pod_aft_right"][0]
	f, w, b = ORIGIN["station"] - end.x / INCH, ORIGIN["waterline"] + end.z / INCH, -end.y / INCH
	across = lenses["tail"]["diameter"]
	ends = [[f - 0.5, w - across / 2, b], [f - 0.5, w + across / 2, b]]
	node("lamp_position_tail", mesh=flush(built(["pod_right"]), ends, 1, across, FORWARD, steps=24, outline=disc), paint="tail")


def taper(share, aft):
	# The LEX lenses' outline (layout.lights lenses lex): its forward end cut
	# square across at the full width, its corners eased, narrowing straight to
	# `aft` of it 85% of the way aft, and rounded off there
	if share < 0.04:
		return 0.86 + 3.1 * share
	if share <= 0.85:
		return 1 - (1 - aft) * share / 0.85
	return max(0.1, aft * math.sqrt(max(0.0, 1 - ((share - 0.85) / 0.15) ** 2)))


PILL = 0.13   # a pill's rounded ends, each a share of its length


def pill(share):
	# a pill's outline (the strobes'): full width but for its rounded ends,
	# each PILL of its length
	return max(0.1, (1 - max(0.0, 1 - min(share, 1 - share) / PILL) ** 2.5) ** 0.4)


def disc(share):
	# a circle's outline across its diameter (the tail light's)
	return max(0.1, math.sqrt(max(0.0, 1 - (2 * share - 1) ** 2)))


CHEEK = {}   # each side's LAU-116 block corners (cheeks()), which its round and hooks hang by (stores())


def cheek_front():
	# The LAU-116's front edge's station: its front_top and front_bottom marks' mean
	lau = LAYOUT["stores"]["lau116"]
	return (lau["front_top"][0] + lau["front_bottom"][0]) / 2


def cheek_face(station, waterline):
	# The station's outboard face's buttline (layout.nacelle cheek face): a
	# plane leaning in going up, measured at the slot, and ahead of it through
	# the block's front_top mark (layout.stores.lau116) at the same lean,
	# straight between
	face, (_, w0, b0) = LAYOUT["nacelle"]["cheek"]["face"], LAYOUT["stores"]["lau116"]["front_top"]
	ahead = b0 + face["lean"] * (w0 - face["waterline"])
	base = smooth([[cheek_front(), ahead], [face["station"], face["buttline"]]], station)
	return base + face["lean"] * (face["waterline"] - waterline)


def cheek_lines(station):
	# The station's bottom, the box's top (None ahead of the box) and the
	# station's top, where it meets the nacelle's skin, at a station: the
	# ramp's line up to the front edge's crest, the fairing's on until it falls
	# onto the box's top, arriving level (dvids9393266's outline curves into
	# the box's top), then the box's top (layout.stores.lau116 fairing,
	# layout.nacelle cheek)
	lau, box = LAYOUT["stores"]["lau116"], LAYOUT["nacelle"]["cheek"]
	front, fairing = cheek_front(), lau["fairing"]
	bottom = smooth([[front - 20.0, lau["front_bottom"][1]], [front, lau["front_bottom"][1]]] + box["bottom"], station)
	top = smooth(box["top"], station) if station >= box["front"] else None
	line = onward([tuple(k) for k in fairing["ramp"]["top"] + [[front, lau["crest"][1]]] + fairing["top"]], station)
	if top is not None:
		line = top if station >= fairing["top"][-1][0] else max(line, top)
	return bottom, top, line


def bezier(points, n):
	# n points along a Bezier curve through its control points (2D tuples),
	# its ends included
	out = []
	for k in range(n):
		t = k / (n - 1)
		ps = [np.array(p, float) for p in points]
		while len(ps) > 1:
			ps = [a * (1 - t) + b * t for a, b in zip(ps, ps[1:])]
		out.append(ps[0])
	return out


def cheek_ring(station, wall, inner, shape=None, offset=0.0, room=0.0):
	# One section of the cheek station at a station, as (WL, BL) on the right,
	# from the skin under its bottom out round its outboard face and over its
	# top into the skin, and back down the skin (or, behind the box's sweep,
	# its aft face, `inner`): the bottom's corner rounded by the edges'
	# radius (layout.stores.lau116 round); the face on its plane (cheek_face())
	# up to the box's top, its top corner rounded and the fairing over the box
	# set in from it (layout.stores.lau116 fairing inset), or over the block up
	# to the box's top's height, where the block's face rises on to the
	# station's top; from there to the skin one cubic, leaving along the face
	# (the fairing over the box upright) and meeting the skin turned into it
	# (layout.nacelle cheek section into), eased flat onto the box's top as
	# the fairing above it falls to nothing (ease); the same number of points
	# in every section (43), each feature on its own points. `shape`
	# overrides (bottom, box top, station's top, knee) for the block's and the
	# ramp's sections; `offset` draws the face in, as the box's aft edge
	# rounds into its aft face; `room` takes the way back down inside the skin
	# by that much
	lau, box = LAYOUT["stores"]["lau116"], LAYOUT["nacelle"]["cheek"]
	bottom, top, line = cheek_lines(station)
	knee = smooth(box["top"], box["front"])
	if shape is not None:
		bottom, top, line, knee = shape
	face = lambda w: cheek_face(station, w) - offset
	up = np.array([1.0, -LAYOUT["nacelle"]["cheek"]["face"]["lean"]])
	up /= np.linalg.norm(up)
	inboard = np.array([0.0, -1.0])
	# the bottom: out along the skin's foot to the corner, rounded
	c0 = np.array([bottom, face(bottom)])
	start = np.array([bottom, inner(bottom)])
	# a corner's rounding starts this far along each face: a round of that
	# radius turning the face's 107 deg
	turn = math.acos(float(np.dot(np.array([0.0, 1.0]), up)))
	t = min(lau["round"] * math.tan(turn / 2), 0.4 * (c0[1] - start[1]))
	points = [start + (c0 - np.array([0.0, t]) - start) * k / 3 for k in range(3)]
	points += bezier([c0 - np.array([0.0, t]), c0, c0 + up * t], 5)
	if top is not None:
		# the face up to the box's top corner, rounded; the ledge to the
		# fairing's foot, set in from the corner
		c1 = np.array([top, face(top)])
		reach = c1[1] - inner(top)
		t1 = min(box["section"]["corner"], 0.3 * reach)
		ends = c0 + up * t, c1 - up * t1
		points += [ends[0] + (ends[1] - ends[0]) * k / 5 for k in range(1, 6)]
		points += bezier([c1 - up * t1, c1, c1 + inboard * t1], 4)[1:]
		foot = c1 + inboard * min(lau["fairing"]["inset"], 0.5 * reach)
		leave = np.array([1.0, 0.0])
		height = line - top
	else:
		# the block's face up to the knee, then on along the plane to the
		# fairing's foot, where the cubic takes over
		c1 = np.array([knee, face(knee)])
		ends = c0 + up * t, c1
		points += [ends[0] + (ends[1] - ends[0]) * k / 5 for k in range(1, 6)]
		points += [c1 + up * (0.1 * k) for k in range(1, 4)]
		foot = c1 + up * lau["fairing"]["inset"]
		leave = up
		height = line - knee
	points.append(foot)
	# from the foot over into the skin at the station's top
	end = np.array([line, inner(line)])
	along = np.array([1.0, wall(line + 0.5) - wall(line - 0.5)])
	along /= np.linalg.norm(along)
	into = np.array([along[1], -along[0]])
	arrive = along * math.cos(math.radians(box["section"]["into"])) + into * math.sin(math.radians(box["section"]["into"]))
	g = min(1.0, max(0.0, height / box["section"]["ease"]))
	g = g * g * (3 - 2 * g)
	d0, d1 = leave * g + inboard * (1 - g), arrive * g + inboard * (1 - g)
	d0, d1 = d0 / np.linalg.norm(d0), d1 / np.linalg.norm(d1)
	m = box["section"]["span"] * np.linalg.norm(end - foot)
	for k in range(1, 15):
		u = k / 14
		points.append((2 * u ** 3 - 3 * u ** 2 + 1) * foot + (u ** 3 - 2 * u ** 2 + u) * m * d0 + (-2 * u ** 3 + 3 * u ** 2) * end + (u ** 3 - u ** 2) * m * d1)
	# and back down the skin (or the aft face) to the bottom, close enough to
	# lie on the skin, which then hides it (the cull)
	points += [np.array([line - (line - bottom) * k / 13, inner(line - (line - bottom) * k / 13) - room]) for k in range(1, 13)]
	return points


def cheeks():
	# The cheek station on each nacelle's side, airframe, shown with or
	# without the stores (layout.nacelle cheek, layout.stores.lau116): one
	# loft from the ramp's front to the box's aft edge, each section from the
	# nacelle's skin out round the outboard face and over the top into the
	# skin (cheek_ring()). Ahead of the front edge, the ramp: the front edge's
	# section, its heights scaled to the ramp's line and drawn in to the skin
	# as it runs forward, a crease along the front edge. Behind the box's top
	# drop, its aft face sweeps from the skin back out to the aft edge
	# (layout.nacelle cheek sweep), concave, leaving the skin along it and
	# meeting the face as it rounds in over its last inches: in plan, a
	# quarter ellipse each, square to the jet where they meet. The slot sunk
	# inboard into the face behind the box's front. The rest of the launcher
	# lies inside the nacelle: not built
	lau, box = LAYOUT["stores"]["lau116"], LAYOUT["nacelle"]["cheek"]
	front, edge, sweep, round_ = cheek_front(), box["edge"], box["sweep"]["run"], box["sweep"]["round"]
	quarter = lambda u: 1 - math.sqrt(1 - min(1.0, max(0.0, u)) ** 2)
	skin = built(["fuselage"])
	nose = lau["fairing"]["ramp"]["top"][0][0]
	for side in (-1, 1):
		name = side_name(side)
		reach = 6.0 + max(cheek_face(front, 70.0), cheek_face(box["face"]["station"], 70.0))

		def wall(station, w):
			# the nacelle's skin at a station and waterline, BL, cast inboard
			start = fwb([station, w, reach], side)
			hit = skin.ray_cast(start, (fwb([station, w, 0.0], side) - start).normalized())[0]
			if hit is None:
				raise SystemExit(f"no nacelle skin under the cheek station at FS {station:.1f}, WL {w:.1f}")
			return reach - (hit - start).length / INCH

		def offset(station):
			# the face drawn in as the aft edge rounds
			return round_ * quarter((station - edge + round_) / round_)

		slot = box["slot"]

		def room(station):
			# round the slot the station's inner side runs on inside the nacelle's
			# side (slot room), so the slot's floor, inboard of the side where the
			# face leans in over it, stays inside the station
			(a, b) = slot["stations"]
			return slot["room"] * min(1.0, max(0.0, station - a + 2.0), max(0.0, b + 2.0 - station))

		def inner(station):
			# the skin under the station, or behind the sweep's start its aft face:
			# from the skin back out to the aft edge's tip, the face rounded in
			# there, leaving the skin along it; never thinner than the edge
			def at(w):
				s0 = edge - sweep
				if station <= s0:
					return wall(station, w)
				tip = cheek_face(station, w) - round_
				aft = wall(station, w) + (tip - wall(station, w)) * quarter((station - s0) / sweep)
				return min(aft, cheek_face(station, w) - offset(station) - box["sweep"]["edge"])
			return at

		rings = []
		# the ramp: the front edge's section, its heights scaled from its bottom
		# to the ramp's line and drawn in to the skin, all but gone at its front
		bottom, _, line = cheek_lines(front)
		knee = smooth(box["top"], box["front"])
		first = cheek_ring(front, lambda w: wall(front, w), lambda w: wall(front, w))
		for st in [nose] + [float(s) for s in range(math.ceil(nose + 0.5), math.ceil(front - 0.5))]:
			b_, _, l_ = cheek_lines(st)
			k = (l_ - b_) / (line - bottom)
			drawn = max(0.03, (st - nose) / (front - nose))
			ring = []
			for w, b in first:
				w_ = b_ + (w - bottom) * k
				ring.append((w_, wall(st, w_) + drawn * (b - wall(front, w))))
			rings.append((st, ring))
		stations = [front] + [float(s) for s in range(math.ceil(front + 0.5), math.floor(box["front"]))] + [box["front"]]
		stations += [box["front"] + 0.05] + [float(s) for s in range(math.ceil(box["front"]), 544)]
		stations += [544.0 + 0.5 * k for k in range(25)] + [557.0, 558.0, edge - sweep]
		# the sweep's rings, closer as its curves steepen into the tip
		stations += sorted({round(edge - sweep + sweep * k / 12, 3) for k in range(1, 12)} | {round(edge - round_ * (1 - math.sin(math.pi / 2 * k / 6)), 3) for k in range(7)})
		for st in stations:
			shape = (cheek_lines(st)[0], None, cheek_lines(st)[2], knee) if st <= box["front"] else None
			rings.append((st, cheek_ring(st, lambda w, st=st: wall(st, w), inner(st), shape, offset(st), room(st))))
		mesh = outward(loft([[fwb([st, w, b], side) for w, b in ring] for st, ring in rings]))
		# the slot in the face behind its front, a rounded oblong sunk inboard
		# into the face, its walls level
		(s0, s1), (w0, w1), rr = slot["stations"], slot["waterlines"], slot["round"]
		corners_ = ((s1 - rr, w1 - rr, 0), (s0 + rr, w1 - rr, 90), (s0 + rr, w0 + rr, 180), (s1 - rr, w0 + rr, 270))
		oblong = [(st + rr * math.cos(math.radians(a0 + 15 * i)), w + rr * math.sin(math.radians(a0 + 15 * i))) for st, w, a0 in corners_ for i in range(7)]
		cutter = loft([[fwb([st, w, cheek_face(st, w) + depth], side) for st, w in oblong] for depth in (-slot["depth"], 1.0)])
		node(f"fairing_cheek_{name}", mesh=louvred(recessed(mesh, outward(cutter)), side))
		# the marks (marking.md): the block's front edge's ends and crest, the
		# box's aft edge's middle and its top front corner
		top = lau["front_top"][1]
		corners = {"front_top": fwb([front, top, cheek_face(front, top)], side), "front_bottom": fwb([front, bottom, cheek_face(front, bottom)], side),
			"crest": fwb([front, line, wall(front, line)], side), "back": fwb([box["front"], top, cheek_face(box["front"], top)], side)}
		CHEEK[side] = corners
		for key in ("front_top", "front_bottom", "crest"):
			MARKS[f"ejector_{key}_{name}"] = (corners[key], f"fairing_cheek_{name}")
		middle = (smooth(box["bottom"], edge) + smooth(box["top"], edge)) / 2
		MARKS[f"fairing_cheek_aft_{name}"] = (fwb([edge, middle, cheek_face(edge, middle)], side), f"fairing_cheek_{name}")
		MARKS[f"fairing_cheek_front_{name}"] = (fwb([box["front"], knee, cheek_face(box["front"], knee)], side), f"fairing_cheek_{name}")


def louvred(mesh, side):
	# The cheek station with its louvre (layout.nacelle cheek louvre): an
	# opening sunk into its outboard face between the face's lower and upper
	# edges, and the vanes across it, each running aft on its way out
	box = LAYOUT["nacelle"]["cheek"]
	vent = box["louvre"]
	(s0, s1), (foot, head) = vent["stations"], vent["border"]
	low, high = (lambda st: smooth(box["bottom"], st) + foot), (lambda st: smooth(box["top"], st) - head)
	out = lambda st, w, depth: fwb([st, w, cheek_face(st, w) + depth], side)
	mesh = recessed(mesh, outward(loft([[out(s0, low(s0), depth), out(s1, low(s1), depth), out(s1, high(s1), depth), out(s0, high(s0), depth)] for depth in (-vent["depth"], 1.0)])))
	vane, vanes = vent["vane"], []
	for k in range(vent["count"]):
		a = s0 + 0.02 + (s1 - s0) * k / vent["count"]
		across = ((a + vane["run"], -0.05), (a + vane["run"] - vane["thickness"], -0.05), (a, -vane["reach"]), (a + vane["thickness"], -vane["reach"]))
		vanes.append(outward(loft([[out(st, line(st) + over, depth) for st, depth in across] for line, over in ((low, -0.03), (high, 0.03))])))
	return merge([mesh] + vanes)


def recessed(mesh, cutter):
	# A closed mesh with a closed cutter's solid taken out of it (an exact
	# boolean difference): (vertices, faces)
	made = []
	for name, (vertices, faces) in (("recessed", mesh), ("cutter", cutter)):
		data = bpy.data.meshes.new(name)
		data.from_pydata(vertices, [], faces)
		obj = bpy.data.objects.new(name, data)
		bpy.context.scene.collection.objects.link(obj)
		made.append(obj)
	cut = made[0].modifiers.new("cut", "BOOLEAN")
	cut.operation, cut.solver, cut.object = "DIFFERENCE", "EXACT", made[1]
	evaluated = made[0].evaluated_get(bpy.context.evaluated_depsgraph_get())
	data = evaluated.to_mesh()
	out = [v.co.copy() for v in data.vertices], [tuple(p.vertices) for p in data.polygons]
	evaluated.to_mesh_clear()
	for obj in made:
		mesh_ = obj.data
		bpy.data.objects.remove(obj)
		bpy.data.meshes.remove(mesh_)
	return out


def mouth_box():
	# The box round the mouth's outer surface: centre buttline and waterline,
	# half-width and half-height
	if "front" not in MOUTH:
		ring = np.array([(b, w) for _, w, b in mouth_ring(0, 0)])
		low, high = ring.min(axis=0), ring.max(axis=0)
		MOUTH["front"] = ((low[0] + high[0]) / 2, (low[1] + high[1]) / 2, (high[0] - low[0]) / 2, (high[1] - low[1]) / 2)
	return MOUTH["front"]


def nacelle_bottom(station):
	# layout.nacelle: the nacelle's own lowest line, from the lip's bottom down
	# onto the HATP side view's keel line and along it, through the photos'
	# knots (line), then on to the nozzles, on a monotone cubic through the
	# knots; the main gear doors' blister below it is the section's own over
	# the doors' span (nacelle_at())
	if "bottom" not in NACELLE_LINE:
		n = LAYOUT["nacelle"]
		b, w, a, h = mouth_box()
		low, high = n["keel"]
		knots = [(LAYOUT["inlet"]["lip"]["bottom"][0], w - h)]
		knots += [(float(s), profile("keel", s)) for s in range(int(low), int(high) + 1, 4)]
		held = len(knots)
		knots += [tuple(k) for k in n["line"]] + [tuple(k) for k in n["aft"]]
		# the photos' knots faired within their slack (layout.nacelle slack),
		# the lip, the HATP line and the last knot, at the nozzles, held
		slack = [0.0] * held + [n["slack"]["line"]] * len(n["line"]) + [n["slack"]["aft"]] * (len(n["aft"]) - 1) + [0.0]
		NACELLE_LINE["bottom"] = faired(knots, slack)
	return smooth(NACELLE_LINE["bottom"], station)


def door_line():
	# layout.nacelle door: the doors' blister's knots, from where it leaves
	# the own line at that line's low point ahead of the first knot (held
	# there), each knot ahead of its deepest and each behind it faired within
	# its slack (layout.nacelle slack door), the deepest held; behind the last
	# it runs on along the own line, held, so the fairing lays it onto that
	# line without a corner. (Started at a knot of its own above the own line,
	# the line rose into the blister's falling front, a 0.2 in ridge at FS
	# 470; ended at a knot of its own above the own line it crossed it at a
	# 4.7 deg corner)
	if "door" not in NACELLE_LINE:
		n = LAYOUT["nacelle"]
		knots = [tuple(k) for k in n["door"]]
		low = min(np.arange(float(n["keel"][0]), knots[0][0], 0.5), key=nacelle_bottom)
		knots = [(float(low), nacelle_bottom(low))] + knots
		deepest = min(range(len(knots)), key=lambda k: knots[k][1])
		ahead, behind = n["slack"]["door"]
		slack = [0.0] + [0.0 if k == deepest else ahead if k < deepest else behind for k in range(1, len(knots))]
		last = knots[-1][0]
		knots += [(last + d, nacelle_bottom(last + d)) for d in (12.0, 20.0, 28.0)]
		slack += [0.0] * 3
		NACELLE_LINE["door"] = faired(knots, slack)
	return NACELLE_LINE["door"]


NACELLE_LINE = {}   # the nacelles' bottom line's and the doors' blister's faired knots, worked out once (nacelle_bottom(), door_line())


def nacelle_at(station):
	# From the mouth, whose outer surface's box starts it, then NACELLE's
	# knots on monotone cubics, and below the centre down to its own line.
	# Returns (centre buttline, centre waterline, half-width, half-height above
	# the centre, below it)
	b0, w0, a0, h0 = mouth_box()
	knots = [(MOUTH["station"], b0, w0, a0, h0)]
	knots += [(s, b if b is not None else engine_buttline(s), w, a, h) for s, b, w, a, h in NACELLE]
	b, w, a, up = (smooth([(k[0], k[i]) for k in knots], station) for i in (1, 2, 3, 4))
	# over the main gear doors their blister is the section's own bottom
	# (layout.nacelle door), so the nacelle rounds whole under them
	door = door_line()
	down = w - (min(nacelle_bottom(station), smooth(door, station)) if door[0][0] < station < door[-1][0] else nacelle_bottom(station))
	# eased into the circle it ends on, round the engine's axis (layout.nacelle
	# end), LIP outside it all round (with the bottom kept inside it, the
	# skin crossed the flaps' forward ends round the lower outboard quarter,
	# and the alternate flaps showed through it in teeth)
	k = rounding(station)
	r = END["radius"] + LIP
	return b, w + (NOZZLE["waterline"] - w) * k, a + (r - a) * k, up + (r - up) * k, down + (r - down) * k


PLATE = 1.2   # the splitter plate's end and the duct's first ring, inches aft of the lip's plane
MOUTH_LIP = 64   # the steps round the inlet's lip, from its top end round the outside to its lower end
MOUTH_END = [7.0, 5.7, 4.4, 3.2, 2.2, 1.4, 0.8, 0.35, 0.0]   # the last of them, inches short of its lower end, close together where it turns into the plate
MOUTH_SIDES = 88   # points round the inlet's mouth, the lip's then the ramp's: at 40 the rings'
# chords cut 0.2 in inside the fuselage's outline where the two meet
DUCT_NEAR = 9   # rings down each inlet's duct from the lip's inside to its first fitted section, round every point
DUCT_STEP = 3.5   # inches between the duct's rings behind that section, round every other point (dark there)


def mouth():
	# The inlet's mouth (layout.inlet, the photo match): a D whose inboard side
	# is the splitter plate's own face, a ramp turning outboard as it runs aft,
	# which the duct carries on. Its lip runs from where its top meets the ramp
	# round the outside (the traced outline, through which a cubic is fitted by
	# the length along it) to where its bottom sweeps up into the plate's lower
	# edge; the ramp (splitter aft) closes the D from there back up. The lip
	# lies in the plane that fits its five measured points (it is raked): FS =
	# plane[0] + plane[1] WL + plane[2] BL. The duct's directions (`turns`,
	# from the lip's top end round the outside) stand evenly along the lip, but
	# for its lower end (MOUTH_END), and along the ramp, one on each corner
	# between them; `share` says how much of the wall's thickness each carries,
	# less where the lip runs out into the plate and none on the ramp, `back`
	# how far aft of the plane the lip stands there, sweeping round into the
	# plate's lower edge (layout.inlet corner back), and `nose` how much of its
	# rounded front stands ahead of the plate's end, half where it meets the
	# plate
	inlet = LAYOUT["inlet"]
	lip = inlet["lip"]
	points = np.array([lip[k] for k in ("top", "bottom", "outer", "corner_top", "corner_bottom")], float)
	plane = np.linalg.lstsq(np.c_[np.ones(len(points)), points[:, 1], points[:, 2]], points[:, 0], rcond=None)[0]

	def along(path, count, end=(0.0,)):
		# `count` + 1 points (BL, WL) evenly along a smooth curve through [WL,
		# BL] points, the last of them `end` inches short of its end
		path = np.array(path, float)[:, ::-1]
		run = np.r_[0.0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]
		fine = np.array([[smooth(list(zip(run, path[:, k])), s) for k in (0, 1)] for s in np.linspace(0, run[-1], 40 * len(path))])
		run = np.r_[0.0, np.cumsum(np.hypot(*np.diff(fine, axis=0).T))]
		steps = np.r_[np.linspace(0, run[-1] - end[0], count + 2 - len(end)), run[-1] - np.array(end[1:])]
		return np.stack([np.interp(steps, run, fine[:, k]) for k in (0, 1)], 1)

	centre = np.array(inlet["centre"], float)[::-1]
	rim = along(inlet["outline"], MOUTH_LIP, MOUTH_END)
	face = [p[1:] for p in reversed(inlet["splitter"]["aft"]) if inlet["outline"][-1][0] < p[1] < inlet["outline"][0][0]]
	face = along([inlet["outline"][-1]] + face + [inlet["outline"][0]], MOUTH_SIDES - MOUTH_LIP)
	edge = np.vstack([rim, face[1:-1]])
	away = edge - centre
	left = np.r_[0.0, np.cumsum(np.hypot(*np.diff(rim[::-1], axis=0).T))][::-1]
	share = np.r_[[1 - 0.5 * (1 - ease(u / inlet["runout"])) for u in left], np.zeros(MOUTH_SIDES - MOUTH_LIP - 1)]
	back = np.r_[[smooth(inlet["corner"]["back"], u) for u in left], np.zeros(MOUTH_SIDES - MOUTH_LIP - 1)]
	nose = np.r_[[0.5 + 0.5 * ease(u / 2.0) for u in left], np.zeros(MOUTH_SIDES - MOUTH_LIP - 1)]
	return {"plane": plane, "centre": centre, "edge": edge, "nose": nose, "turns": np.unwrap(np.arctan2(away[:, 0], away[:, 1])), "reach": np.hypot(*away.T),
		"share": share, "back": back, "wall": inlet["wall"], "thickness": inlet["splitter"]["thickness"], "station": float(points[:, 0].min())}


MOUTH = mouth()


def mouth_ring(depth, inset):
	# The mouth's outline, `depth` inches aft of the lip's plane and `inset`
	# inches inside its outer surface (which stands half the wall outside the
	# front edge): (FS, WL, BL outboard) round from the lip's top end, outboard
	# first. Along the ramp its inside is the ramp itself and its outside the
	# plate's thickness behind it
	m = MOUTH
	out = []
	for t, r, share, back in zip(m["turns"], m["reach"], m["share"], m["back"]):
		direction = np.array([math.sin(t), math.cos(t)])
		bl, wl = m["centre"] + direction * (r + (m["wall"] / 2 - inset) * share + (1 - share) * m["thickness"] * (1 - inset / m["wall"]))
		out.append((float(m["plane"][0] + m["plane"][1] * wl + m["plane"][2] * bl + depth + back), float(wl), float(bl)))
	return out


def softened(ring, k, lead, centre):
	# A closed ring of (BL, WL) points with its corner at point `k` rounded,
	# from `lead` inches along it one way to as far the other (a parabola
	# meeting both sides on their own lines): how far each point stands from
	# `centre` along its own direction
	ring, centre = np.asarray(ring, float), np.asarray(centre, float)
	reach = np.hypot(*(ring - centre).T)
	if lead <= 0:
		return reach

	def walk(step):
		# the places along the ring from its corner, until `lead` is passed
		here, left, i = ring[k], lead, k
		while True:
			ahead = ring[(i + step) % len(ring)]
			length = math.hypot(*(ahead - here))
			if length >= left:
				return here + (ahead - here) * (left / length), i
			here, left, i = ahead, left - length, i + step

	(a, i), (b, j) = walk(-1), walk(1)
	u = np.linspace(0, 1, 25)[:, None]
	curve = a * (1 - u) ** 2 + ring[k] * (2 * u * (1 - u)) + b * u ** 2
	closed = np.vstack([curve, ring[[(n % len(ring)) for n in range(j + 1, i + len(ring))]]])
	for n in range(i, j + 1):
		away = ring[n % len(ring)] - centre
		reach[n % len(ring)] = first_exit(centre, away / math.hypot(*away), closed)
	return reach


# The inlet's outer surface behind the lip: rings at these depths aft of the
# lip's plane, then one at JOIN. It rides the nacelle as it grows behind the
# mouth (target()), carrying the mouth's D as it stands off the nacelle at the
# lip, that difference fading out by JOIN (outer_blend()), where the skin
# meets the fuselage ring on ring and on its slope
INLET_OUTER = [1.2, 4, 7, 10, 13, 16, 19, 22, 24.5]
# Inches past the nacelle's own section the joint ring may reach: far enough
# for the fuselage's outline where it bridges from the nacelle to the body
# (up to 1.4 in out at the inboard bottom corner; at 1 in the fuselage stands
# out beside the inlet's end, shape.joint), short of the belly beyond, so
# toward the body it stops inside it (uncapped, the inlet's skin crosses the
# fuselage's underside, shape.seam). Stopping on the nacelle's own section
# wherever the ray leaves through the body cuts inside that corner instead
CAP = 4.0


def first_exit(origin, direction, polygon):
	# How far along a ray from inside a closed polygon it first crosses it, or None
	a = np.asarray(polygon, float)
	e = np.roll(a, -1, axis=0) - a
	o, d = np.asarray(origin, float), np.asarray(direction, float)
	cross = d[0] * e[:, 1] - d[1] * e[:, 0]
	q = a - o
	with np.errstate(divide="ignore", invalid="ignore"):
		r = (q[:, 0] * e[:, 1] - q[:, 1] * e[:, 0]) / cross
		t = (q[:, 0] * d[1] - q[:, 1] * d[0]) / cross
	hits = r[(np.abs(cross) > 1e-12) & (r > 1e-9) & (t >= -1e-9) & (t <= 1 + 1e-9)]
	return float(hits.min()) if len(hits) else None


def joint_ring():
	# The rear fuselage's outline at JOIN round the nacelle's centre, along the
	# mouth's directions, as (WL, BL outboard): where the nacelle is the
	# outside, the outline itself (its leaps across hollows included), so the
	# inlet's skin meets the fuselage ring on ring; toward the body, CAP past
	# the nacelle's own section, where the body lies over it
	if "join" not in MOUTH:
		b, w, a, up, down = nacelle_at(JOIN)
		# the outline itself, densely, which the fuselage's ring points stand on
		half = union_ring(JOIN, DENSE)[1]
		out = []
		for t in MOUTH["turns"]:
			d = (math.sin(t), math.cos(t))
			own = exit_distance((b, w), (a, up, down), 2.3, (b, w), d)
			r = first_exit((b, w), d, half)
			r = own + CAP if r is None else min(r, own + CAP)
			out.append((w + d[1] * r, b + d[0] * r))
		MOUTH["join"] = out
	return MOUTH["join"]


def outer_blend(depth):
	# The share of the way the mouth's D has handed over to the target at a
	# depth: none at the lip, all of it at JOIN, level at both ends
	return ease((depth - INLET_OUTER[0]) / (JOIN - MOUTH["station"] - INLET_OUTER[0]))


def target(station):
	# What the inlet's skin eases toward at a station, as (WL, BL outboard)
	# round the mouth: the joint ring, moved by as much as the nacelle's own
	# section there lies from where it lies at JOIN along each direction, so
	# the skin arrives at JOIN on the nacelle's slope. (The fuselage's whole
	# outline taken station by station instead would jump where a direction
	# passes from the tunnel's leap to inside the body)
	key = round(station * 4) / 4
	cache = MOUTH.setdefault("targets", {})
	if key not in cache:

		def section(s):
			b, w, a, up, down = nacelle_at(s)
			out = []
			for t in MOUTH["turns"]:
				d = (math.sin(t), math.cos(t))
				r = exit_distance((b, w), (a, up, down), 2.3, (b, w), d)
				out.append((w + d[1] * r, b + d[0] * r))
			return out

		if "joined" not in MOUTH:
			MOUTH["joined"] = section(JOIN)
		cache[key] = [(jw + w - w0, jb + b - b0) for (jw, jb), (w, b), (w0, b0) in zip(joint_ring(), section(key), MOUTH["joined"])]
	return cache[key]


def inlet_ring(depth, inset, blend=0.0):
	# One ring of the inlet, (FS, WL, BL outboard): the target at its station,
	# carrying the mouth's outline (at a depth and inset) as it stands off the
	# target at the lip, that standing-off fading by `blend`, so where the D
	# and the target agree (the bottom) the skin follows the target from the
	# lip on; the rake fades by the same share, square at JOIN. Each point
	# takes the target at its own station and at its own place on the lip:
	# taken square across the mouth, the bottom, 12 in aft of the mouth's
	# front, followed the nacelle as it lies 12 in further forward and ran
	# level for 3 in behind the rim, where dvids6696790's outline falls at once
	d = mouth_ring(depth, inset)
	if blend <= 0:
		return d
	station = MOUTH["station"] + depth
	out = []
	for i, ((s_, w, b), (s0, _, _)) in enumerate(zip(d, mouth_ring(0, 0))):
		own = s_ * (1 - blend) + station * blend
		(tw, tb), (lw, lb) = target(own)[i], target(s0)[i]
		out.append((own, tw + (w - lw) * (1 - blend), tb + (b - lb) * (1 - blend)))
	return out


def duct_run():
	# The duct's fitted sections (layout.inlet duct sections), each (FS, BL
	# and WL of its centre, half-width, half-height, exponent), then the
	# engine face's circle (engine.face) round the engine's axis at X/D 6.5
	# behind the lip's top (layout.inlet duct face)
	if "run" not in MOUTH:
		duct, nozzle = LAYOUT["inlet"]["duct"], LAYOUT["nozzle"]
		face = LAYOUT["inlet"]["lip"]["top"][0] + duct["face"] * value(FACTS["engine"]["inlet"])
		r = value(FACTS["engine"]["face"]) / 2
		MOUTH["run"] = [tuple(float(v) for v in s) for s in duct["sections"]] + [(face, engine_buttline(face), float(nozzle["waterline"]), r, r, 2.0)]
	return MOUTH["run"]


def duct_start():
	# the station of the duct's first ring, half the wall inside the lip and
	# 1.2 in down, its points' mean
	lip = mouth_ring(PLATE, MOUTH["wall"])
	return sum(p[0] for p in lip) / len(lip)


def duct_ring(station, every=1):
	# The duct's inside at a station, as (FS, WL, BL outboard) round every
	# `every`th of the mouth's directions: the mouth's D half the wall inside
	# the lip, raked as the lip, giving way to the fitted sections and on to
	# the engine face's circle (duct_run()), each a superellipse round its
	# centre; the corner between the lip's lower end and the ramp rounded, wider
	# going aft (softened(), layout.inlet corner fillet). The D and the rake
	# ease out by the first section; the centre
	# leaves the mouth's level, and the sections' centres, sizes and
	# exponents run on monotone cubics through them
	run = duct_run()
	lip = mouth_ring(PLATE, MOUTH["wall"])
	start, first = duct_start(), run[0][0]
	w = ease((station - start) / (first - start))
	c = MOUTH["centre"]
	bl, wl = (smooth([(start - 20.0, c[k]), (start, c[k])] + [(s[0], s[1 + k]) for s in run], station) for k in (0, 1))
	a, h, n = (smooth([(s[0], s[k]) for s in run], station) for k in (3, 4, 5))
	lead = smooth(LAYOUT["inlet"]["corner"]["fillet"], station - start)
	reach = softened([(b0, w0) for _, w0, b0 in lip], MOUTH_LIP, lead, c)
	out = []
	for i in range(0, MOUTH_SIDES, every):
		s0 = lip[i][0]
		x, y = math.sin(MOUTH["turns"][i]), math.cos(MOUTH["turns"][i])
		r = reach[i] * (1 - w) + w / ((abs(x) / a) ** n + (abs(y) / h) ** n) ** (1 / n)
		out.append((station + (s0 - start) * (1 - w), wl + y * r, bl + x * r))
	return out


def duct_stations():
	# The stations of the duct's rings behind the lip's: one close behind it,
	# where its lower corner's rounding begins, DUCT_NEAR to its
	# first fitted section, then every DUCT_STEP or less to the engine face
	run = duct_run()
	start, first, face = duct_start(), run[0][0], run[-1][0]
	near = [start + (first - start) * k / DUCT_NEAR for k in (0.5, *range(1, DUCT_NEAR + 1))]
	count = math.ceil((face - first) / DUCT_STEP)
	return near, [first + (face - first) * k / count for k in range(1, count + 1)]


def engine_face():
	# The engine face closing each duct: its station, centre (BL outboard,
	# WL), radius, and the hub's radius and length ahead of it, round the
	# engine's axis (engine.face, layout.inlet duct hub), and how far behind it
	# the fan's casing runs (layout.inlet fan)
	face, bl, wl, r, _, _ = duct_run()[-1]
	radius, length = LAYOUT["inlet"]["duct"]["hub"]
	return face, (bl, wl), r, radius, length, LAYOUT["inlet"]["fan"]["depth"]


HUB = [0.45, 0.75, 0.93]   # the hub's rings, as shares of its length ahead of the face


def faced(station, waterline, buttline):
	# Whether each point (arrays of FS, WL, BL) lies on an engine's face: in
	# its fan's casing, whose vanes, blades and walls are the engine's own
	# (fans()), or on the hub ahead of it (engine_face())
	face, (bl, wl), r, radius, length, depth = engine_face()
	shape = np.shape(station)
	station, waterline, buttline = np.ravel(station), np.ravel(waterline), np.abs(np.ravel(buttline))
	off = np.hypot(buttline - bl, waterline - wl)
	ahead = np.clip((face - station) / length, 0, 1)
	fan = (station > face + 0.05) & (station < face + depth + 0.25) & (off < r + 0.25)
	hub = (station > face - length - 0.25) & (station <= face + 0.05) & (off < radius * np.sqrt(1 - ahead ** 2) + 0.25)
	return (fan | hub).reshape(shape)


def inlet_slice(station):
	# The inlet's outer skin cut across a station, as a closed list of (BL
	# outboard, WL) round the mouth; [] off it. Each point of the mouth runs aft
	# along its own line, raked at the lip and square at JOIN, so each finds its
	# own depth at the station
	end = JOIN - MOUTH["station"]
	if station < MOUTH["station"] or station > JOIN:
		return []
	out = []
	for i, (s0, w, b) in enumerate(mouth_ring(0, 0)):
		depth = station - s0
		for _ in range(8):
			depth = station - s0 + outer_blend(depth) * (s0 - MOUTH["station"])
		depth = min(max(depth, INLET_OUTER[0]), end)
		f = outer_blend(depth)
		# the target at the point's own station and its own place on the lip,
		# as inlet_ring() takes it
		own = (s0 + depth) * (1 - f) + (MOUTH["station"] + depth) * f
		(tw, tb), (lw, lb) = target(own)[i], target(s0)[i]
		out.append((tb + (b - lb) * (1 - f), tw + (w - lw) * (1 - f)))
	return out + out[:1]


def inlets():
	# Each inlet: an open duct from the lip and the splitter plate's end aft
	# through the nacelle to the engine face, its lip rounded (duct_ring(), layout.inlet duct): round
	# every point of the mouth to its first fitted section, every other point
	# behind it, where it is dark, then on past the engine's face as the fan's
	# casing (fans() stand in it), closed behind the blades (engine_face());
	# behind the lip its outer surface eases from the mouth's
	# D into the rear fuselage at JOIN, where the fuselage's nacelle takes
	# over, open there
	wall = MOUTH["wall"]
	near, deep = duct_stations()
	face, (bl, wl), bore, _, _, depth = engine_face()
	turns = MOUTH["turns"][::2]
	for side in (-1, 1):
		name = side_name(side)

		def ring(depth, inset, blend=0.0):
			return [at(s_, w, side * b) for s_, w, b in inlet_ring(depth, inset, blend)]

		def rolled(k):
			# the lip's front rounded, half an ellipse from the duct's side
			# (0) to the skin's (6), flattening toward the plate (mouth() nose);
			# along the ramp square, on the plate's end
			inset = wall / 2 * (1 + math.cos(math.pi * k / 6))
			front, end = ring(PLATE - (PLATE + 0.4) * math.sin(math.pi * k / 6), inset), ring(PLATE, inset)
			return [e.lerp(f, float(n)) for f, e, n in zip(front, end, MOUTH["nose"])]

		def duct(station, every=1):
			return [at(s_, w, side * b) for s_, w, b in duct_ring(station, every)]

		def circle(station, r):
			return [at(station, wl + math.cos(t) * r, side * (bl + math.sin(t) * r)) for t in turns]

		rings = [duct(st) for st in reversed(near)]
		rings += [rolled(k) for k in range(7)]
		rings += [ring(depth, 0, outer_blend(depth)) for depth in INLET_OUTER[1:] + [JOIN - MOUTH["station"]]]
		vertices, faces = loft(rings)
		faces = faces[:-2]
		# from the casing's closed end forward: the casing's ring there, the
		# duct's rings round every other point, then into the first fitted
		# section's
		back = [circle(face + depth, bore)]
		back += [duct(st, 2) for st in reversed(deep)]
		half = MOUTH_SIDES // 2
		base = len(vertices)
		vertices += [at(face + depth, wl, side * bl)] + [v for r in back for v in r]
		faces += [(base, base + 1 + (i + 1) % half, base + 1 + i) for i in range(half)]
		for k in range(len(back) - 1):
			a, b = base + 1 + k * half, base + 1 + (k + 1) * half
			faces += [(a + i, a + (i + 1) % half, b + (i + 1) % half, b + i) for i in range(half)]
		a = base + 1 + (len(back) - 1) * half
		for j in range(half):
			i, k = 2 * j, (j + 1) % half
			faces += [(a + j, a + k, i + 1), (a + j, i + 1, i), (a + k, (i + 2) % MOUTH_SIDES, i + 1)]
		# its outer skin faces out: the top of its last ring ahead of JOIN up
		top = max(ring(INLET_OUTER[-1], 0, outer_blend(INLET_OUTER[-1])), key=lambda v: v.z)
		node(f"inlet_{name}", mesh=(vertices, faces), out=(top, Vector((0.0, 0.0, 1.0))))
		outer = mouth_ring(0, 0)[:MOUTH_LIP + 1]
		lip = LAYOUT["inlet"]["lip"]

		def nearest(key):
			# the lip's outer side, in the lip's plane, nearest a measured point in its WL and BL
			target = lip[key]
			s_, w, b = min(outer, key=lambda p: (p[1] - target[1]) ** 2 + (p[2] - target[2]) ** 2)
			return at(s_, w, side * b)

		for key in ("top", "bottom", "outer"):
			MARKS[f"inlet_lip_{key}_{name}"] = (nearest(key), f"inlet_{name}")
		for key in ("top", "bottom"):
			MARKS[f"inlet_corner_{key}_{name}"] = (nearest(f"corner_{key}"), f"inlet_{name}")
		CURVES[f"inlet_lip_{name}"] = (rolled(3)[:MOUTH_LIP + 1], f"inlet_{name}")
		splitter(side)


def splitter(side):
	# The splitter plate: a thin plate standing off the fuselage, its leading
	# edge the measured curve (layout.inlet splitter edge, bowing outboard at
	# mid-height), its face a ramp running straight aft and outboard from that
	# edge to its end at the inlet's lip (splitter aft), point for point on the
	# duct's first ring, which carries it on, and up past the lip under the LEX
	name = side_name(side)
	s = LAYOUT["inlet"]["splitter"]
	edge, end = np.array(s["edge"], float)[::-1], np.array(s["aft"], float)[::-1]
	thickness, plane = s["thickness"], MOUTH["plane"]
	# the lip's lower end, up the ramp to its top end, and on up under the LEX
	aft = [MOUTH["edge"][k % MOUTH_SIDES] for k in range(MOUTH_LIP, MOUTH_SIDES + 1)]
	aft += [(np.interp(w, end[:, 1], end[:, 2]), w) for w in np.linspace(aft[-1][1], end[-1, 1], 5)[1:]]
	aft = [(float(plane[0] + plane[1] * w + plane[2] * b + PLATE), float(w), float(b)) for b, w in aft]
	# the leading edge's height each line along the plate starts from: its own
	# height above the plate's lower edge's rise, which runs down going aft
	low, foot, level = edge[0, 1], aft[0][1], s["level"]
	rows = []
	for f, w, b in aft:
		w0 = w if w > level else low + (w - foot) * (level - low) / (level - foot)
		f0, b0 = (float(np.interp(w0, edge[:, 1], edge[:, k])) for k in (0, 2))
		face = [(f0 + (f - f0) * u, w0 + (w - w0) * u, b0 + (b - b0) * u) for u in (0.0, 0.25, 0.5, 0.75, 1.0)]
		rows.append(face + [(f, w, b - thickness), (f0 + thickness, w0, b0 - thickness)])
	rows.reverse()
	across = len(rows[0])
	vertices = [at(s_, w, side * b) for row in rows for s_, w, b in row]
	faces = []
	for k in range(len(rows) - 1):
		a, c = across * k, across * (k + 1)
		faces += [(a + i, a + (i + 1) % across, c + (i + 1) % across, c + i) for i in range(across)]
	last = across * (len(rows) - 1)
	faces += [tuple(reversed(range(across))), tuple(range(last, last + across))]
	node(f"splitter_{name}", mesh=(vertices, faces))
	MARKS[f"splitter_top_{name}"] = (vertices[0], f"splitter_{name}")
	MARKS[f"splitter_bottom_{name}"] = (vertices[last], f"splitter_{name}")
	CURVES[f"splitter_{name}"] = ([vertices[across * k] for k in range(len(rows))], f"splitter_{name}")


def cylinder(p0, p1, r0, r1=None, sides=12):
	# A closed tube from p0 to p1, radius r0 tapering to r1
	r1 = r0 if r1 is None else r1
	axis = (p1 - p0).normalized()
	u = axis.orthogonal().normalized()
	v = axis.cross(u)
	rings = [[p + (u * math.cos(2 * math.pi * i / sides) + v * math.sin(2 * math.pi * i / sides)) * (r * INCH) for i in range(sides)]
		for p, r in ((p0, r0), (p1, r1))]
	return loft(rings)


def serrated(p0, p1, inner, outer, teeth=24):
	# A ribbed ring from p0 to p1: its rim's radius alternating between inner
	# and outer, `teeth` ribs round it (a gland nut's grip)
	axis = (p1 - p0).normalized()
	u = axis.orthogonal().normalized()
	v = axis.cross(u)
	sides = teeth * 2
	return loft([[p + (u * math.cos(2 * math.pi * i / sides) + v * math.sin(2 * math.pi * i / sides)) * ((outer if i % 2 else inner) * INCH)
		for i in range(sides)] for p in (p0, p1)])


# How far a pin's end or a bolt's head stands off the face it sits on,
# inches: enough to draw its edge. The photos see these face on, which gives
# their diameters and not their heights
STANDOFF = 0.15
LUG = 1.2   # the side brace's bolt boss on the post's lower casting, half its length along the bolt, in


def hollow(end, axis, size, bare=False):
	# A hollow pin's end at `end` on a face, standing off it along `axis`:
	# size [its diameter, its bore's], inches; the bore a dark disc just under
	# its face, darker still in a pin of bare metal
	outer, bore = size
	axis = axis.normalized()
	ring_ = cylinder(end, end + axis * (STANDOFF * INCH), outer / 2, sides=16)
	return merge([finished(ring_, "hub") if bare else ring_,
		finished(cylinder(end + axis * ((STANDOFF - 0.05) * INCH), end + axis * ((STANDOFF + 0.01) * INCH), bore / 2, sides=12), "rubber" if bare else "hub")])


def stud(end, axis, diameter):
	# A round bolt head at `end` on a face, standing off it along `axis`,
	# `diameter` inches across
	return cylinder(end, end + axis.normalized() * (STANDOFF * INCH), diameter / 2, sides=12)


def hose(points, diameter, sides=6, steps=6):
	# A line of round stock `diameter` inches across through points,
	# smoothed between them (Catmull-Rom; steps=1 keeps it straight from one
	# to the next), its section carried along it without twist
	ends = [points[0]] + list(points) + [points[-1]]
	path = []
	for i in range(1, len(ends) - 2):
		p0, p1, p2, p3 = ends[i - 1], ends[i], ends[i + 1], ends[i + 2]
		for k in range(steps):
			t = k / steps
			path.append((p1 * 2 + (p2 - p0) * t + (p0 * 2 - p1 * 5 + p2 * 4 - p3) * t * t + (p1 * 3 - p0 - p2 * 3 + p3) * t ** 3) * 0.5)
	path.append(points[-1])
	u = (path[1] - path[0]).normalized().orthogonal().normalized()
	rings = []
	for i, p in enumerate(path):
		t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
		u = (u - t * u.dot(t)).normalized()
		v = t.cross(u)
		rings.append([p + (u * math.cos(2 * math.pi * k / sides) + v * math.sin(2 * math.pi * k / sides)) * (diameter / 2 * INCH) for k in range(sides)])
	return loft(rings)


def filleted(mesh, radius, segments=2):
	# A cast part with its sharp edges (faces meeting at more than 30
	# degrees) rounded `radius` inches over `segments` faces, as a casting's
	# are; an edge too short to take the round stays sharp
	bm = bmesh.new()
	made = [bm.verts.new(v) for v in mesh[0]]
	for face in mesh[1]:
		bm.faces.new([made[i] for i in face])
	bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
	edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(30) and e.calc_length() >= 2.4 * radius * INCH]
	bmesh.ops.bevel(bm, geom=edges, offset=radius * INCH, offset_type="OFFSET", segments=segments, profile=0.5, affect="EDGES", clamp_overlap=True)
	index = {v: i for i, v in enumerate(bm.verts)}
	out = [v.co.copy() for v in bm.verts], [tuple(index[v] for v in f.verts) for f in bm.faces]
	bm.free()
	return out


def ring(centre, normal, radius, stock, sides=14, around=6):
	# A closed ring of round stock: `radius` inches to the stock's middle round
	# `centre`, in the plane square to `normal`, the stock `stock` across
	n = normal.normalized()
	u = n.orthogonal().normalized()
	v = n.cross(u)
	vertices, faces = [], []
	for i in range(sides):
		a = 2 * math.pi * i / sides
		out = u * math.cos(a) + v * math.sin(a)
		for k in range(around):
			b = 2 * math.pi * k / around
			vertices.append(centre + out * (radius * INCH) + (out * math.cos(b) + n * math.sin(b)) * (stock / 2 * INCH))
	for i in range(sides):
		for k in range(around):
			a, b = i * around + k, ((i + 1) % sides) * around + k
			faces.append((a, b, ((i + 1) % sides) * around + (k + 1) % around, i * around + (k + 1) % around))
	return vertices, faces


def oval(centre, a, b, power=2.5, sides=28):
	# A ring round `centre`: a superellipse whose half axes are the vectors a
	# and b, `power` the squareness of its corners
	ring_ = []
	for k in range(sides):
		t = 2 * math.pi * k / sides
		c, s = math.cos(t), math.sin(t)
		ring_.append(centre + a * math.copysign(abs(c) ** (2 / power), c) + b * math.copysign(abs(s) ** (2 / power), s))
	return ring_


def rows_between(knots, count):
	# Rows of numbers at each knot and at `count` even steps of the first
	# column between them, but for a step close by a knot, each column eased
	# between the knots (smooth()): even steps alone passed over a neck
	# between two of them
	first, last = knots[0][0], knots[-1][0]
	step = (last - first) / (count - 1)
	told = [k[0] for k in knots]
	places = sorted(told + [x for x in (first + step * i for i in range(count)) if min(abs(x - t) for t in told) > step / 3])
	return [[x] + [smooth([(k[0], k[i]) for k in knots], x) for i in range(1, len(knots[0]))] for x in places]


def fork_frame(down, out):
	# A main post's fork's own directions square to the post: ahead and outboard
	fore = out.cross(down).normalized()
	return fore if fore.dot(FORWARD) > 0 else -fore, (out - down * out.dot(down)).normalized()


def fork_pin(pivot, down, out, fork):
	# The middles of a main fork's two lugs, the outboard and the inboard, which
	# the trailing arm's pin runs between: the first row of each arm (fork_arms())
	fore, side = fork_frame(down, out)
	return [pivot + (side * b - down * h + fore * f) * INCH for h, b, _, _, f in (fork["arms"][name][0] for name in ("outer", "inner"))]


def fork_arms(pivot, down, out, fork):
	# The fork at the foot of a main post (layout.gear legs main castings
	# fork): an arm either side of the trailing arm's barrel, forged out of the
	# lower casting and closing down to a round lug on the pivot, its bush
	# standing proud of the lug's outer face. arms: rows of [inches above the
	# pivot along the post, its middle outboard of the pivot's point, its half
	# thickness, its half depth fore and aft, its middle forward of the pivot]
	fore, side = fork_frame(down, out)
	radius = fork["lug"]
	pieces = []
	for name, foot in zip(("outer", "inner"), fork_pin(pivot, down, out, fork)):
		rows = rows_between(fork["arms"][name], 9)
		rings = [oval(pivot + (side * b - down * h + fore * f) * INCH, fore * (d * INCH), side * (t * INCH), 2.6) for h, b, t, d, f in rows[::-1]]
		_, b, t, _, _ = rows[0]
		for h in (0.35, 0.62, 0.82, 0.94, 0.995):
			rings.append(oval(foot + down * (radius * h * INCH), fore * (radius * math.sqrt(1 - h * h) * INCH), side * (t * (1 - 0.3 * h ** 4) * INCH), 2.6))
		pieces.append(outward(loft(rings)))
		s = 1 if name == "outer" else -1
		bush = fork["bush"]
		face = foot + side * (s * t * INCH)
		pieces += [tube(face - side * (s * 0.4 * INCH), face + side * (s * bush["proud"] * INCH), bush["diameter"] / 2, bush["bore"] / 2, sides=24),
			finished(cylinder(face - side * (s * 0.2 * INCH), face + side * (s * 0.12 * INCH), bush["bore"] / 2 + 0.05, sides=24), "rubber")]
	# the eye on a web off its aft inboard edge (dvids9393266, c33266359),
	# its hollow pin's end facing inboard
	eye = fork["eye"]
	h, b, f = eye["at"]
	middle = pivot + (side * b - down * h + fore * f) * INCH
	inner = middle + side * (eye["thickness"] / 2 * INCH)
	pieces += [cylinder(middle, middle + side * (eye["thickness"] * INCH), eye["diameter"] / 2, sides=24), hollow(middle, -side, eye["pin"]),
		filleted(slab([inner - down * (eye["diameter"] * 0.46 * INCH), inner + down * (eye["diameter"] * 0.46 * INCH), inner + (fore * 3.4 + down * 2.4) * INCH, inner + (fore * 3.4 - down * 2.0) * INCH], eye["thickness"] * 0.6), 0.2)]
	return pieces


def serrated_run(p0, p1, diameter, pitch):
	# A coiled guard from p0 to p1: a tube ribbed at every `pitch` inches
	run = (p1 - p0).normalized()
	u = run.orthogonal().normalized()
	v = run.cross(u)
	count = int((p1 - p0).length / INCH / pitch)
	rows = [(k * pitch + x, r) for k in range(count) for x, r in ((0.0, diameter / 2 - 0.12), (pitch * 0.3, diameter / 2), (pitch * 0.7, diameter / 2))]
	return outward(loft([oval(p0 + run * (x * INCH), u * (r * INCH), v * (r * INCH), 2.0, sides=10) for x, r in rows]))


def trailing_arm(root, tip, out, arm):
	# A main leg's trailing arm (layout.gear legs main castings arm), one deep
	# tube from inside the pivot's barrel aft and outboard to the axle's
	# housing: sections, rows of [inches from its root, its top and its bottom
	# above the line from its root to its tip, its middle outboard of that
	# line, its half width]
	along = (tip - root).normalized()
	side = (out - along * out.dot(along)).normalized()
	upward = along.cross(side)
	upward = upward if upward.dot(UP) > 0 else -upward
	def ring_(x, high, low, b, half, grow=0.0):
		return oval(root + (along * x + upward * ((high + low) / 2) + side * b) * INCH, upward * (((high - low) / 2 + grow) * INCH), side * ((half + grow) * INCH), 2.1, sides=32)
	rows = rows_between(arm["sections"], 13)
	pieces = [outward(loft([ring_(*r) for r in rows]))]
	# the tube's blunt front end, outboard of the neck that runs on to the
	# barrel (dvids8025511, dvids9820782): rounded over its edge
	front, blunt = arm["front"]
	first = min(rows, key=lambda r: abs(r[0] - arm["clamp"]["at"]))
	w_ = (first[1] - first[2]) / 2
	pieces.append(outward(loft([ring_(front + blunt * (1 - math.cos(a)), *first[1:], grow=-w_ * share * (1 - math.sin(a))) for a, share in ((0.0, 0.5), (0.35, 0.5), (0.7, 0.5), (1.05, 0.5), (math.pi / 2, 0.5))] + [ring_(first[0], *first[1:], grow=-0.02)])))
	# its clamp: a band round it part-way, in two halves drawn together by a
	# bolt on its face
	x = arm["clamp"]["at"]
	row = min(rows, key=lambda r: abs(r[0] - x))
	w = arm["clamp"]["width"]
	pieces.append(outward(loft([ring_(q, *row[1:], grow=g) for q, g in ((x - w / 2, 0.02), (x - w / 2, 0.16), (x + w / 2, 0.16), (x + w / 2, 0.02))])))
	lug = root + (along * x + upward * ((row[1] + row[2]) / 2 + 0.6) + side * (row[3] + row[4] + 0.2)) * INCH
	pieces.append(cylinder(lug - upward * (0.45 * INCH), lug + upward * (0.45 * INCH), 0.32, sides=10))
	# the knob under its end (dvids9393266, dvids8842278), its foot rounded
	knob = arm["knob"]
	middle, w = root + along * (knob["at"] * INCH), knob["diameter"] / 2
	pieces.append(outward(loft([oval(middle - upward * (d * INCH), along * (w * k * INCH), side * (w * k * INCH), 2.0, sides=16) for d, k in ((1.5, 1.0), (knob["down"] - 0.5, 1.0), (knob["down"] - 0.15, 0.8), (knob["down"], 0.4))])))
	return pieces


def axle_housing(tip, along, face, out, housing):
	# The axle's housing past a trailing arm's end (layout.gear legs main
	# castings arm housing), turning with the wheel: a collar on the arm's
	# line, on to an elbow, and the axle's stub from there into the wheel's hub
	elbow = tip + along * (housing["length"] * INCH)
	end = face + out * (2.0 * INCH)
	w = housing["diameter"] / 2
	pieces = [cylinder(tip - along * (0.6 * INCH), tip + along * (0.7 * INCH), w + 0.25, sides=28), cylinder(tip, elbow, w, sides=28), cylinder(elbow, end, housing["stub"] / 2, sides=24)]
	# the elbow rounded: rings closing over the corner on the collar's line
	u = along.orthogonal().normalized()
	v = along.cross(u)
	pieces.append(outward(loft([oval(elbow + along * (w * math.sin(a) * 0.8 * INCH), u * (w * math.cos(a) * INCH), v * (w * math.cos(a) * INCH), 2.0, sides=28) for a in (0.0, 0.35, 0.7, 1.05, 1.35)])))
	return pieces


def shock_foot(end, eye, across, down, neck, foot):
	# The foot of a main shock's can (dvids8678626): two webs from its lower
	# rim to the eye the arm's lug carries, either side of it, and the eye,
	# whose ends stand 0.05 in out of the webs' faces
	pieces = []
	fore = down.cross(across).normalized()
	for s in (-1, 1):
		o = across * (s * 1.15 * INCH)
		high, low = end - down * (0.9 * INCH) + o, eye + o
		pieces.append(filleted(slab([high - fore * (neck[0] / 2 * INCH), high + fore * (neck[0] / 2 * INCH), low + fore * (1.2 * INCH), low - fore * (1.2 * INCH)], 0.7), 0.15))
	return pieces + [cylinder(eye - across * (1.55 * INCH), eye + across * (1.55 * INCH), foot / 2, sides=20)]


def clamped(start, back, up, rod):
	# Where the planing linkage's upper rod ends (layout.gear legs main castings
	# rod): the eye on the lug of the lower rod's clamp, off the rod toward the
	# arm's `up`
	run = (back - start).normalized()
	return start + run * (rod["clamp"] * INCH) + (up - run * up.dot(run)).normalized() * (rod["lug"] * INCH)


def planing_rod(start, back, up, rod):
	# The lower of the planing linkage's two rods above a main leg's arm
	# (layout.gear legs main castings rod), from its eye beside the pivot
	# through a bellows aft to the axle's fitting, with the clamp that ties the
	# upper to it (planing())
	run = (back - start).normalized()
	length = (back - start).length / INCH
	place = lambda x: start + run * (x * INCH)
	b0, b1 = rod["bellows"]["from"], rod["bellows"]["to"]
	thin, wide = rod["diameters"]
	rings = []
	folds = rod["bellows"]["folds"]
	u = run.orthogonal().normalized()
	v = run.cross(u)
	profile = [(0.6, thin / 2), (b0 - 0.5, thin / 2 + 0.1), (b0, wide / 2)]
	for k in range(folds):
		p = (b1 - b0) / folds
		profile += [(b0 + p * (k + 0.15), rod["bellows"]["diameter"] / 2), (b0 + p * (k + 0.55), rod["bellows"]["diameter"] / 2), (b0 + p * (k + 0.75), rod["bellows"]["diameter"] / 2 - 0.25), (b0 + p * (k + 1.0), rod["bellows"]["diameter"] / 2 - 0.25)]
	profile += [(b1 + 0.1, wide / 2 + 0.05), (rod["clamp"], wide / 2 - 0.1), (length - 0.6, wide / 2 - 0.15)]
	pieces = [outward(loft([[place(x) + (u * math.cos(2 * math.pi * k / 14) + v * math.sin(2 * math.pi * k / 14)) * (r * INCH) for k in range(14)] for x, r in profile]))]
	tie, eye = place(rod["clamp"]), clamped(start, back, up, rod)
	pieces.append(cylinder(tie - run * (0.4 * INCH), tie + run * (0.4 * INCH), wide / 2 + 0.25, sides=14))
	lift = (eye - tie).normalized()
	side = run.cross(lift)
	pieces.append(outward(loft([oval(tie + lift * (h * INCH), run * (a * INCH), side * (b * INCH), 3.0, sides=14) for h, a, b in ((0.5, 0.8, 0.45), (rod["lug"] - 0.3, 0.6, 0.4), (rod["lug"] + 0.3, 0.5, 0.4), (rod["lug"] + 0.55, 0.25, 0.35))])))
	return pieces


def casting(start, end, out, radius, flare, sides=40, rings=11):
	# A main post's lower casting (layout.gear legs main castings flare), a
	# loft down the post from `start` to the fork at `end`: the post's round
	# section, `radius` in, turning into a squared one (a superellipse) the
	# flare's diameter fore and aft and `across` it, as dvids8678626 and
	# dvids8678629 show it; an I-section, its web sunk between a front and an
	# aft flange by the pocket's depth over the pocket's span of its length
	# down each side face, the pocket opening below the post and closing
	# above the fork
	down = (end - start).normalized()
	side = (out - down * out.dot(down)).normalized()
	fore = side.cross(down)
	depth, span = flare["pocket"]
	sections = []
	for r in range(rings):
		t = r / (rings - 1)
		blend = t * t * (3 - 2 * t)
		a = radius + (flare["diameter"] / 2 - radius) * blend
		b = radius + (flare["across"] / 2 - radius) * blend
		sink = depth * math.sin(math.pi * t) ** 0.6
		centre = start + (end - start) * t
		ring_ = []
		for k in range(sides):
			th = 2 * math.pi * k / sides
			c_, s_ = math.cos(th), math.sin(th)
			power = 2 + blend   # round at the post, squared toward the fork
			x = a * math.copysign(abs(c_) ** (2 / power), c_)
			y = b * math.copysign(abs(s_) ** (2 / power), s_)
			u = abs(x) / (a * span)
			if u < 1:
				y = math.copysign(abs(y) - sink * math.cos(math.pi / 2 * u) ** 2, y)
			ring_.append(centre + (fore * x + side * y) * INCH)
		sections.append(ring_)
	# its foot rounded off
	for drop, share in ((0.35, 0.95), (0.6, 0.82), (0.7, 0.6)):
		sections.append([end + down * (drop * INCH) + (q - end) * share for q in sections[rings - 1]])
	return outward(loft(sections))


def hull(points):
	# The convex hull of points in a plane ([(x, y), ...]), counterclockwise
	pts = sorted(set(points))
	def half(seq):
		out = []
		for q in seq:
			while len(out) >= 2 and (out[-1][0] - out[-2][0]) * (q[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (q[0] - out[-2][0]) <= 0:
				out.pop()
			out.append(q)
		return out
	lower, upper = half(pts), half(pts[::-1])
	return lower[:-1] + upper[:-1]


def sided(shape, name):
	# A pod (layout.pods) as it stands on the fin of one side, its aft end
	# that side's own where the two fins' differ
	return {**shape, "aft": shape["aft"][name]} if isinstance(shape["aft"], dict) else shape


def aerial_pod(shape, on_fin, sides=20):
	# A fin's antenna pod (layout.pods), standing off both its faces from its
	# front to its aft end past the trailing edge: `shape` its stations, its
	# middle's waterline, its height, and its outline, [share of the way aft,
	# height share, how far it stands proud of each face, in]; its aft end's
	# top stands `rake` inches aft of its bottom. A pod with a `nose` starts
	# with its flats instead, a ring wherever a corner of the pod's round
	# comes out of one, so that its edges run corner to corner; one with a
	# `dome` is its bare radome aft of that station
	front, back, half = shape["front"], shape["aft"], shape["height"] / 2
	turns = [2 * math.pi * (i + 0.5) / sides for i in range(sides)]
	rows, nose = [], shape.get("nose")
	if nose:
		slope = (nose["proud"] - nose["from"]) / (nose["crown"] - front)
		edge = lambda h: front + abs(h) / half * (nose["shoulder"] - front)
		corners = {round(edge(half * math.sin(t)) + max(0.0, abs(math.cos(t)) * nose["proud"] - nose["from"]) / slope, 4) for t in turns}
		for station in sorted(corners | {front + 0.1, (front + nose["shoulder"]) / 2, nose["shoulder"]}):
			high = half * min(1.0, (station - front) / (nose["shoulder"] - front))
			# the flats start at the plate's top (layout.pods base), not under it
			rows.append([(station, h, min(abs(math.cos(t)) * nose["proud"], nose["from"] + max(0.0, slope * (station - edge(h))))) for t in turns for h in [high * math.sin(t)]])
	flat = len(rows)
	for share, high, proud in shape["outline"]:
		station = front + (back - front) * share
		rows.append([(station + (shape.get("rake", 0.0) * h / shape["height"] if share == 1 else 0.0), h, abs(math.cos(t)) * proud) for t in turns for h in [high * half * math.sin(t)]])
	vertices, faces = loft([[on_fin(station, shape["waterline"] + h, 1 if math.cos(t) > 0 else -1, out - 0.03) for t, (station, h, out) in zip(turns, row)] for row in rows])
	if flat:
		# the flats' faces cut along whichever diagonal stands further out
		out = [q for row in rows for _, _, q in row]
		cut = lambda f: [f] if len(f) != 4 or max(f) >= flat * sides else [(f[0], f[1], f[2]), (f[0], f[2], f[3])] if out[f[0]] + out[f[2]] > out[f[1]] + out[f[3]] else [(f[1], f[2], f[3]), (f[1], f[3], f[0])]
		faces = [part for f in faces for part in cut(f)]
	vertices, faces = outward((vertices, faces))
	if "dome" not in shape:
		return vertices, faces
	aft = lambda f: ORIGIN["station"] - sum(vertices[i].x for i in f) / len(f) / INCH > shape["dome"]
	return vertices, faces, ["dome" if aft(f) else None for f in faces]


def outboard_face(on_fin, side):
	# which of a fin's faces (on_fin()'s 1 or -1) looks outboard
	return 1 if (on_fin(630, 190, 1).y - on_fin(630, 190, -1).y) * -side > 0 else -1


def faced_pod(shape, on_fin, outboard):
	# A pod whose two faces differ (layout.pods faces): a ring through the fin
	# at every station either face gives, up its outboard section and down its
	# inboard one, a face ahead of its own first row sunk in the fin. Its aft
	# end's top stands `rake` inches aft of its bottom, and its inboard edge
	# `skew` inches aft of its outboard one for each inch across. Aft of its
	# `dome`, a station of its rows, it is its bare radome
	stations = sorted({row[0] for face in shape["faces"].values() for row in face["rows"]})
	rings = []
	for station in stations:
		ring = []
		for name, face in (("outboard", outboard), ("inboard", -outboard)):
			rows, section = shape["faces"][name]["rows"], shape["faces"][name]["section"]
			low, high, proud = (float(np.interp(station, [r[0] for r in rows], [r[k] for r in rows])) for k in (1, 2, 3))
			if station < rows[0][0]:
				proud = 0.0
			points = []
			for share, out in section:
				off, shift = proud * out - 0.03, 0.0
				if station == stations[-1]:
					shift = shape.get("rake", 0.0) * share / 2 - shape.get("skew", 0.0) * off * (1 if name == "outboard" else -1)
				points.append(on_fin(station + shift, (low + high) / 2 + share * (high - low) / 2, face, off))
			ring += points if name == "outboard" else points[::-1]
		rings.append(ring)
	vertices, faces = outward(loft(rings))
	if "dome" not in shape:
		return vertices, faces
	first = stations.index(shape["dome"]) * len(rings[0])
	return vertices, faces, ["dome" if min(f) >= first else None for f in faces]


def fin_covers(pods, on_fin, side):
	# What lies on a fin's faces by its pods (layout.pods): the cable cover
	# ahead of the upper one and the plate the large one stands on, each
	# face's its own; on the inboard one the conduit into the upper pod and
	# the stubs standing up from the two, on the fins that have them; on
	# the outboard one the strobe's rim, and the vent under it, a raised body
	# with its mouth forward between two lips
	pieces = []
	outboard = outboard_face(on_fin, side)

	def cover(face, stations, waterlines, height, taper, point=0.12):
		# a plate `height` proud of the face, its front end drawn to `point`
		# of its height
		(front, back), (low, high) = stations, waterlines
		middle = (low + high) / 2
		rings = []
		for station, share, out in ((front, point, 0.05), (front + taper, 1.0, height), ((front + back) / 2, 1.0, height), (back, 1.0, height)):
			a, b = middle - (high - low) / 2 * share, middle + (high - low) / 2 * share
			c, d = a + 0.15 * (b - a), b - 0.15 * (b - a)
			rings.append([on_fin(station, a, face, -0.05), on_fin(station, c, face, out), on_fin(station, d, face, out), on_fin(station, b, face, -0.05)])
		return outward(loft(rings))

	pieces += [cover(face, **pods["cover"][name]) for name, face in (("outboard", outboard), ("inboard", -outboard))]
	rings = []
	for station, low, high, out in pods["conduit"]["rows"]:
		turns = [math.pi * i / 8 for i in range(9)]
		rings.append([on_fin(station, (low + high) / 2 - math.cos(t) * (high - low) / 2, -outboard, out * math.sin(t) - 0.05 * (i in (0, 8))) for i, t in enumerate(turns)])
	pieces.append(outward(loft(rings)))
	for stub in pods["stubs"]:
		if side_name(side) in stub["sides"]:
			(a, b, foot), (c, d, top) = stub["foot"], stub["top"]
			pieces.append(outward(loft([[on_fin(station, waterline, -outboard, out) for station, waterline in ((a, foot), (b, foot), (d, top), (c, top))] for out in stub["out"]])))
	p = pods["base"]
	for face, rows in ((outboard, p["rows"]), (-outboard, p["inboard"])):
		rings = []
		for station, low, high in rows:
			b = min(p["bevel"], 0.3 * (high - low))
			sunk = -0.05 if station < rows[-1][0] else 0.0   # not at the aft end: sunk in the thin trailing edge there, the two plates' ends lay on each other
			rings.append([on_fin(station, low, face, sunk), on_fin(station, low + b, face, p["height"]), on_fin(station, high - b, face, p["height"]), on_fin(station, high, face, sunk)])
		pieces.append(outward(loft(rings)))
	r, (f, w, _) = pods["rim"], LAYOUT["lights"]["points"][f"strobe_{side_name(side)}"]["at"]
	rings = []
	for (long, tall), radius, out in ((r["outer"], r["round"], -0.05), (r["inner"], r["inner"][1] / 2 - 0.01, r["height"])):
		x, y = long / 2 - radius, tall / 2 - radius
		rings.append([on_fin(f + sx * x + radius * math.cos(math.radians(q)), w + sy * y + radius * math.sin(math.radians(q)), outboard, out) for sx, sy, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)) for q in range(start, start + 91, 15)])
	pieces.append(outward(loft(rings)))
	v = pods["vent"]
	(front, mouth, back), (low, high) = v["stations"], v["waterlines"]
	body = [[on_fin(f, low, outboard, -0.05), on_fin(f, low + 0.2, outboard, out), on_fin(f, high - 0.2, outboard, out), on_fin(f, high, outboard, -0.05)]
		for f, out in ((mouth, v["height"]), ((mouth + back) / 2, v["height"] * 0.8), (back, 0.02))]
	vertices, faces = outward(loft(body))
	# its mouth, the face the loft closed forward, dark
	mouth_face = next(i for i, f in enumerate(faces) if len(f) == 4 and all(k < 4 for k in f))
	pieces.append((vertices, faces, ["rubber" if i == mouth_face else None for i in range(len(faces))]))
	for edge in (low, high):
		w = v["lip"]
		rings = [[on_fin(f, edge - w / 2, outboard, -0.05), on_fin(f, edge - w / 4, outboard, out), on_fin(f, edge + w / 4, outboard, out), on_fin(f, edge + w / 2, outboard, -0.05)]
			for f, out in ((front, 0.03), ((front + mouth) / 2, v["height"] * 0.55), (mouth, v["height"]), (mouth + 0.3 * (back - mouth), v["height"] * 0.85), (back, 0.03))]
		pieces.append(outward(loft(rings)))
	return pieces


def tyre(centre, axis, radius, width, hub, finish, sides=28, grooves=0, face=None, outer=1, brake=None, bulge=0.45, stance=(FORWARD, UP)):
	# A tyre and wheel: the tyre in rubber, its section round: each sidewall
	# swells from the rim's bead (`hub` of the tyre's radius, at 0.7 of its
	# width) to its full width `bulge` of the way out to the tread, then
	# rounds over its shoulder into the tread's flat, cut by `grooves`
	# V-grooves evenly across it (layout.gear tyres). The wheel's face on
	# the `outer` side along the axis (layout.gear tyres face): the rim's
	# flange standing proud of the bead, the rim's inner wall by its rings
	# down to the face's web, the slip mark's own over its arc; the web, which
	# carries the bolt circle and, through it, the lightening holes, open to
	# the wheel's dark inside; the hub's three-lobed cap plate and its cap,
	# stepped in one surface. On the other side a plain disc, or the brake's
	# housing with its ring of pistons. `stance`: which ways on the wheel as
	# it is built are ahead and up once the jet stands on it.
	axis = axis.normalized()
	u = axis.orthogonal().normalized()
	v = axis.cross(u)
	r, w = radius * INCH, width * INCH / 2
	bead = r * hub
	widest = bead + bulge * (r - bead)
	steps = 5

	def side(sign):
		# the bead out to the widest, then the shoulder over to the tread's
		# edge: two quarter ellipses meeting square to the axis at the widest,
		# each sampled at even turns of its edge (even steps round an
		# ellipse turn sharpest at its flat end: 31 deg on the nose tyres)
		low, high = (widest - bead, w * 0.3), (r - widest, w * 0.5)
		out = [(bead, sign * w * 0.7)]
		for k in range(1, steps + 1):
			turn = math.pi / 2 * (1 - k / steps)
			s_ = math.atan2(low[1] * math.cos(turn), low[0] * math.sin(turn))
			out.append((widest - low[0] * math.cos(s_), sign * (w * 0.7 + low[1] * math.sin(s_))))
		for k in range(1, steps):
			turn = math.pi / 2 * k / steps
			t_ = math.atan2(high[0] * math.sin(turn), high[1] * math.cos(turn))
			out.append((widest + high[0] * math.sin(t_), sign * (w * 0.5 + high[1] * math.cos(t_))))
		return out
	tread = [(r, -w * 0.5)]
	for i in range(grooves):
		z, g = -w * 0.5 + w * (i + 1) / (grooves + 1), GROOVE["width"] * INCH / 2
		tread += [(r, z - g), (r - GROOVE["depth"] * INCH, z), (r, z + g)]
	tread += [(r, w * 0.5)]
	profile = side(-1) + tread + side(1)[::-1]

	def radial(a):
		return u * math.cos(a) + v * math.sin(a)
	rings = [[centre + radial(2 * math.pi * i / sides) * d + axis * z for d, z in profile] for i in range(sides)]
	# the tread and sidewalls lofted round the circle, then each hub's face
	vertices = [p for ring in rings for p in ring]
	n = len(profile)
	faces = []
	for i in range(sides):
		a, b = i * n, ((i + 1) % sides) * n
		faces += [(a + j, a + j + 1, b + j + 1, b + j) for j in range(n - 1)]
	finishes = ["rubber"] * len(faces)
	pieces = []

	def quad(f, sign):
		return f if sign > 0 else tuple(reversed(f))
	for j, sign in ((0, -1), (n - 1, 1)):
		plane = centre + axis * (sign * w * 0.7)
		normal = axis * sign
		if face and sign == outer:
			fl, deep = face["flange"] * INCH, face["recess"] * INCH
			bolts, holes = face["bolts"], face["holes"]
			caps = face["cap"]
			web = plane - normal * deep
			band = face["wall"] * INCH   # the rim's inner wall comes down to the web outside the bolt circle
			rises = [(0.0, 0.0), (caps[0][0] / 2, 0.0)] + face.get("dish", [])
			lift = lambda d: float(np.interp(d / INCH, *zip(*rises))) * INCH   # a dished web's rise from its foot at the boss
			on_web = lambda way, d: web + way * d + normal * lift(d)
			boss = caps[0][0] / 2 * INCH
			# the flange out of the bead and across, the rim's inner wall down
			# to the web: rings round the axis
			steps_ = [(bead, 0.3 * INCH), (bead - fl, 0.3 * INCH)] + [(d * INCH, z * INCH) for d, z in face.get("rim", [])] + [(band, lift(band) - deep)]
			slip = face.get("slip")
			base = len(vertices)
			for i in range(sides):
				vertices += [plane + radial(2 * math.pi * i / sides) * d + normal * z for d, z in steps_]
			k = len(steps_)
			for i in range(sides):
				a, b = i * k, ((i + 1) % sides) * k
				ring0, ring1 = i * n + j, ((i + 1) % sides) * n + j
				quads = [(ring0, ring1, base + b, base + a)] + [(base + a + q, base + b + q, base + b + q + 1, base + a + q + 1) for q in range(k - 1)]
				faces += [quad(f, sign) for f in quads]
				# the slip mark: the bands between its radii, over its arc
				# from straight ahead up towards the top
				middle = radial(2 * math.pi * (i + 0.5) / sides)
				turn = math.degrees(math.atan2(middle.dot(stance[1]), middle.dot(stance[0])))
				marked = slip and slip["arc"][0] <= turn <= slip["arc"][1]
				finishes += [finish] + ["slip" if marked and slip["radii"][0] * INCH - 1e-9 <= d1 and d0 <= slip["radii"][1] * INCH + 1e-9 else finish for (d0, _), (d1, _) in zip(steps_, steps_[1:])]
			outer_ring = [base + i * k + k - 1 for i in range(sides)]   # the web's outer edge, at the rim's wall's foot
			count = holes["count"]
			if count:
				# the web between the boss and the rim's wall cut into one
				# sector per hole: each sector's outline (its outer arc on
				# the wall's foot, a radial line in, its inner arc on the
				# boss, a radial line out) joined to its hole's oval point by
				# point, each pair on one ray from the hole's centre, so the
				# web meets its neighbours along shared lines; then the
				# hole's wall down through the web and on in the dark of the
				# wheel's inside to its floor
				per = sides // count
				across = 3
				depth = holes["depth"] * INCH
				thick = face["web"] * INCH
				for h in range(count):
					a0, a1 = 2 * math.pi * h / count, 2 * math.pi * (h + 1) / count
					mid = (a0 + a1) / 2
					c = web + radial(mid) * (holes["radius"] * INCH)
					loop = []   # the sector's outline, (point, index or None)
					for q in range(per + 1):
						i = (h * per + q) % sides
						loop.append((vertices[outer_ring[i]], outer_ring[i]))
					for q in range(1, across + 1):
						d = band + (boss - band) * q / (across + 1)
						loop.append((on_web(radial(a1), d), None))
					for q in range(per, -1, -1):
						loop.append((web + radial(a0 + (a1 - a0) * q / per) * boss, None))
					for q in range(across, 0, -1):
						d = band + (boss - band) * q / (across + 1)
						loop.append((on_web(radial(a0), d), None))
					rad, tan = radial(mid), radial(mid + math.pi / 2)
					hw, hr = holes["size"][0] / 2 * INCH, holes["size"][1] / 2 * INCH
					top, mouth, floor_, starts = [], [], [], []
					rim_ = lambda t: c + (tan * math.cos(t) + rad * math.sin(t)) * (hw * hr / math.sqrt((hr * math.cos(t)) ** 2 + (hw * math.sin(t)) ** 2))
					turns_ = []
					for point, _ in loop:
						d = point - c
						turns_.append(math.atan2(d.dot(rad), d.dot(tan)))
					for q, (point, index) in enumerate(loop):
						if index is None:
							index = len(vertices)
							vertices.append(point)
						top.append(index)
						# the hole's edge on this point's ray, and between it
						# and the next one's in steps of 20 degrees at most:
						# the rays alone left the nose wheel's holes a flat
						# half their width long at their outer ends
						step = (turns_[(q + 1) % len(loop)] - turns_[q] + math.pi) % (2 * math.pi) - math.pi
						starts.append(len(mouth))
						parts_ = max(1, math.ceil(abs(step) / math.radians(20) - 1e-9))
						for part in range(parts_):
							edge = rim_(turns_[q] + step * part / parts_)
							edge += normal * lift((edge - web).length)
							mouth.append(len(vertices)); vertices.append(edge)
							floor_.append(len(vertices)); vertices.append(edge - normal * thick)
					m = len(mouth)
					low = []
					for q in range(m):
						low.append(len(vertices)); vertices.append(vertices[mouth[q]] - normal * depth)
					for q in range(len(loop)):
						q1 = (q + 1) % len(loop)
						arc = mouth[starts[q]:starts[q1] or None] + [mouth[starts[q1]]]
						if len(arc) == 2:
							web_ = [(top[q], top[q1], arc[1], arc[0])]
						else:
							half_ = len(arc) // 2
							web_ = [(top[q], arc[i + 1], arc[i]) for i in range(half_)] + [(top[q], top[q1], arc[half_])] + [(top[q1], arc[i + 1], arc[i]) for i in range(half_, len(arc) - 1)]
						faces += [quad(f, sign) for f in web_]; finishes += [finish] * len(web_)
					for q in range(m):
						q1 = (q + 1) % m
						faces.append(quad((mouth[q], mouth[q1], floor_[q1], floor_[q]), sign)); finishes.append(finish)
						faces.append(quad((floor_[q], floor_[q1], low[q1], low[q]), sign)); finishes.append("rubber")
					bottom = len(vertices)
					vertices.append(c + normal * (lift(holes["radius"] * INCH) - depth))
					for q in range(m):
						faces.append((bottom, low[q], low[(q + 1) % m]) if sign > 0 else (bottom, low[(q + 1) % m], low[q]))
						finishes.append("rubber")
			else:
				# a plain web across to the boss
				middle = len(vertices)
				vertices.append(web)
				for i in range(sides):
					faces.append((middle, outer_ring[i], outer_ring[(i + 1) % sides]) if sign > 0 else (middle, outer_ring[(i + 1) % sides], outer_ring[i]))
					finishes.append(finish)
			for b_ in range(bolts["count"]):
				# a nut and its stud's end, both dark, one surface
				spoke = radial(2 * math.pi * (b_ + 0.5) / bolts["count"])
				pieces.append(drum(web + spoke * (bolts["radius"] * INCH), normal, spoke, [(bolts["diameter"], 0.35, "rubber"), (*bolts["stud"], "rubber")], 10))
			valves = face.get("valves", {"count": 0})
			for v_ in range(valves["count"]):
				spoke = radial(2 * math.pi * v_ / valves["count"])
				# on a dished web its foot stands where the web is lowest under it
				at_, foot_ = (lift((valves["radius"] - d) * INCH) for d in (0.0, valves["diameter"] / 2))
				pieces.append(drum(web + spoke * (valves["radius"] * INCH) + normal * foot_, normal, spoke, [(valves["diameter"], valves["height"] + (at_ - foot_) / INCH, "hub")], 8))
			plate_ = face.get("plate")
			if plate_:
				# the cap's three-lobed plate on the web: a round, and three
				# lobes with straight sides out from it to their round tips, a
				# screw in each
				reach, tip = plate_["radius"] - plate_["lobe"], plate_["tip"]
				lean = math.acos((reach - tip) / (plate_["radius"] - tip))   # each straight side's normal off its lobe's middle
				foot_ = math.atan2(tip * math.sin(lean), plate_["radius"] - tip + tip * math.cos(lean))   # where it leaves the tip
				turns = [0.0, foot_, (foot_ + lean) / 2, lean, math.pi / 3]
				half = [(t, plate_["radius"] if not t else reach / math.cos(max(lean - t, 0.0))) for t in turns]
				outline = []
				for q in range(3):
					outline += [web + radial(2 * math.pi * q / 3 + t) * (d * INCH) for t, d in [(-t, d) for t, d in reversed(half[1:-1])] + half]
				pieces.append(finished(extruded(outline, normal * (plate_["thickness"] * INCH)), finish))
				for q in range(3):
					spoke = radial(2 * math.pi * q / 3)
					pieces.append(drum(web + normal * (plate_["thickness"] * INCH) + spoke * ((plate_["radius"] - tip) * INCH), normal, spoke, [(tip, 0.12, finish)], 6))
			# the hub's cap, each step out of or into the one before, and the
			# screws in its end
			pieces.append(drum(web, normal, u, [(wide, high, finish_ or finish) for wide, high, finish_ in caps], face["round"]))
			screws = face.get("screws", {"count": 0})
			for q in range(screws["count"]):
				spoke = radial(2 * math.pi * (q + 0.5) / screws["count"])
				pieces.append(drum(web + normal * (caps[-1][1] * INCH) + spoke * (screws["radius"] * INCH), normal, spoke, [(screws["diameter"], 0.04, "rubber")], 6))
			continue
		dish = face.get("inner") if face else None
		steps_ = [(bead, 0.3 * INCH), (bead - face["flange"] * INCH, 0.3 * INCH), (dish["wall"] * INCH, -dish["recess"] * INCH), (dish["hub"] * INCH, -dish["recess"] * INCH)] if dish else []
		k = len(steps_)
		base, middle = len(vertices), len(vertices) + sides * k
		vertices += [plane + radial(2 * math.pi * i / sides) * d + normal * z for i in range(sides) for d, z in steps_]
		vertices.append(plane - normal * ((dish["recess"] + 0.6) * INCH if dish else 0.0))
		for i in range(sides):
			a, b = i * n + j, ((i + 1) % sides) * n + j
			around = [(a, b)] + [(base + i * k + q, base + ((i + 1) % sides) * k + q) for q in range(k)]
			strip = [(a0, b0, b1, a1) for (a0, b0), (a1, b1) in zip(around, around[1:])]
			faces += [quad(f, sign) for f in strip] + [quad((middle, *around[-1]), sign)]
			finishes += [finish] * len(strip) + ["rubber" if dish else finish]
		if brake:
			# the brake's housing out of the inner face, its pistons round it
			out_ = plane + normal * (brake["depth"] * INCH)
			pieces.append(finished(cylinder(plane - normal * (0.2 * INCH), out_, brake["diameter"] / 2, sides=sides), finish))
			ps = brake["pistons"]
			for q in range(ps["count"]):
				at_ = out_ + radial(2 * math.pi * (q + 0.5) / ps["count"]) * (ps["radius"] * INCH)
				pieces.append(finished(cylinder(at_ - normal * (0.2 * INCH), at_ + normal * (0.8 * INCH), ps["diameter"] / 2, sides=8), finish))
	return merge([(vertices, faces, finishes)] + pieces)


def drum(foot, axis, start, steps, sides):
	# A round standing on a surface at `foot`, in steps out along `axis`, each
	# (its diameter, how far off the foot its end stands, inches, finish): one
	# surface, open at its foot, each step's side and the ring of its end out
	# to the next one's in its finish; a step standing less far off than the
	# last is a recess in its end. A corner stands towards `start`
	along = axis.normalized()
	u = (start - along * start.dot(along)).normalized()
	v = along.cross(u)
	profile, bands, last = [], [], 0.0
	for diameter, high, name in steps:
		profile += [(diameter / 2, last), (diameter / 2, high)]
		bands += [name, name]
		last = high
	vertices = [foot + (u * math.cos(2 * math.pi * i / sides) + v * math.sin(2 * math.pi * i / sides)) * (r * INCH) + along * (z * INCH) for r, z in profile for i in range(sides)]
	faces, finishes = [], []
	for k, name in enumerate(bands[:-1]):
		for i in range(sides):
			j = (i + 1) % sides
			faces.append((k * sides + i, k * sides + j, (k + 1) * sides + j, (k + 1) * sides + i))
			finishes.append(name)
	faces.append(tuple(range((len(profile) - 1) * sides, len(profile) * sides)))
	return vertices, faces, finishes + [bands[-1]]


def extruded(outline, offset):
	# A prism: a closed flat outline (anticlockwise seen from where `offset`
	# points) and its copy moved by `offset`, capped at both ends
	m = len(outline)
	vertices = list(outline) + [q + offset for q in outline]
	faces = [tuple(range(m - 1, -1, -1)), tuple(range(m, 2 * m))]
	faces += [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)]
	return vertices, faces


def plate(corner, along, across, thickness):
	# A thin box on a corner and two edges, its thickness centred on them (a
	# cross product's side flips in the mirror, so a one-sided plate would not)
	normal = along.cross(across).normalized() * (thickness * INCH / 2)
	p = [corner, corner + along, corner + along + across, corner + across]
	vertices = [q - normal for q in p] + [q + normal for q in p]
	faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
	return vertices, faces


def dangle(b, slope):
	# How far the launch bar's lowest point lies under its cross-head's axis,
	# inches, the bar pointing forward `slope` radians up: the cross-head's
	# round, or a corner of the tongue ahead of it
	return max([b["head"][0] / 2] + [-a * math.sin(slope) + d / 2 * math.cos(slope) for a, _, d in b["tongue"]])


def launch_bar(b, pivot, along, length):
	# The launch bar (layout.gear legs nose bar) from its pivot (FS, WL) the
	# way `along` points in the side view: a tapering I-section, its sides
	# recessed between its flanges, black in a band short of its tip; the
	# cross-head the shuttle takes, bored through, a tongue ahead of it; a pin
	# either side for the lever's link; and the lug at its pivot. Places along
	# it are inches back from the cross-head's axis
	across = Vector((-along.y, along.x))   # its upper side, raised or lowered
	if across.y < 0:
		across = -across

	def place(back, high, out):
		p = pivot + along * (length - back) + across * high
		return at(p.x, p.y, out)
	r = b["recess"]
	ramp = 0.35   # the recess's ends slope this far, inches

	def ring(back):
		half, wide = interp(b["depth"], back) / 2, interp(b["width"], back) / 2
		deep = r["deep"] * max(0.0, min(1.0, (back - r["from"]) / ramp, (r["to"] - back) / ramp))
		inner, web = half - b["flange"], wide - deep
		side = [(half, wide), (inner, wide), (inner - 0.12, web), (0.12 - inner, web), (-inner, wide), (-half, wide)]
		return [place(back, high, out) for high, out in side + [(high, -out) for high, out in reversed(side)]]
	black, under = b["band"], b["under"]
	stations = sorted({0.6, r["from"], r["from"] + ramp, black[0], under, black[1], r["to"] - ramp, r["to"], length})
	vertices, faces = loft([ring(s) for s in stations])
	finishes = []
	for index in range(len(faces)):
		# twelve faces to a stretch between two stations, the ring's own order: its sixth the underside, its last the top
		stretch, side = divmod(index, 12)
		start = stations[stretch] if stretch < len(stations) - 1 else math.inf
		finishes.append("rubber" if (under if side == 5 else black[0]) <= start < black[1] else None)
	turned = outward((vertices, faces))
	beam = (turned[0], turned[1], finishes)   # outward() keeps the faces' order
	tongue = outward(loft([[place(-a, high * d / 2, out * w / 2) for high, out in ((1, 1), (-1, 1), (-1, -1), (1, -1))] for a, w, d in b["tongue"]]))
	head, root, boss = b["head"], b["root"], b["boss"]
	wide = interp(b["width"], boss["at"]) / 2
	return merge([beam, tongue, tube(place(0, 0, -head[1] / 2), place(0, 0, head[1] / 2), head[0] / 2, b["bore"] / 2, sides=24),
		cylinder(place(length, 0, -root[1] / 2), place(length, 0, root[1] / 2), root[0] / 2, sides=24)] +
		[finished(cylinder(place(length, 0, side * root[1] / 2), place(length, 0, side * (root[1] / 2 + 0.14)), root[0] / 2 + 0.15, sides=24), "hub") for side in (-1, 1)] +
		[cylinder(place(boss["at"], 0, side * (wide - r["deep"] - 0.05)), place(boss["at"], 0, side * (wide + boss["out"])), boss["diameter"] / 2, sides=16) for side in (-1, 1)])


def profiled(outline, width, buttline=0.0):
	# A plate whose side profile is a closed outline in stations and
	# waterlines ([[FS, WL], ...], either way round), `width` inches across,
	# centred on a buttline: a casting's web, a bracket, a flat bar
	ring = [at(f, w, 0) for f, w in outline]
	half = width / 2
	return outward(loft([[p + Vector((0, -(buttline + s * half) * INCH, 0)) for p in ring] for s in (-1, 1)]))


def housing(stations, waterlines, width, buttline=0.0, sides=24, power=3.0):
	# An upright casting round a post: a rounded box (a superellipse, `power`
	# the squareness of its corners) spanning the stations fore and aft and
	# `width` across, from one waterline to the other, its rims chamfered by
	# a tenth of an inch
	(f0, f1), (w0, w1) = stations, waterlines
	middle, a, b = (f0 + f1) / 2, (f1 - f0) / 2, width / 2

	def ring(w, inset):
		out = []
		for k in range(sides):
			t = 2 * math.pi * k / sides
			c, s = math.cos(t), math.sin(t)
			x = (a - inset) * math.copysign(abs(c) ** (2 / power), c)
			y = (b - inset) * math.copysign(abs(s) ** (2 / power), s)
			out.append(at(middle + x, w, buttline + y))
		return out
	return outward(loft([ring(w0, 0.1), ring(w0 + 0.1, 0.0), ring(w1 - 0.1, 0.0), ring(w1, 0.1)]))


def chain(joints):
	# Rest frames for a chain of joints given in the extended pose, root
	# first: (hinge, axis, angle) each. The rest pose is every joint at zero,
	# so a part under the k-th joint rests at chain[k][2] @ its extended
	# position, and the k-th joint's own hinge and axis at rest are
	# chain[k][0] and chain[k][1].
	undo = Matrix.Identity(4)
	out = []
	for hinge, axis, angle in joints:
		hinge = undo @ hinge
		axis = (undo.to_3x3() @ axis).normalized()
		turn = Matrix.Translation(hinge) @ Matrix.Rotation(angle, 4, axis) @ Matrix.Translation(-hinge)
		undo = turn.inverted() @ undo
		out.append((hinge, axis, undo.copy()))
	return out


def rested(mesh, undo):
	return ([undo @ v for v in mesh[0]], *mesh[1:])


def meshed(names):
	# Built nodes' meshes at rest in the model frame: their vertices and
	# their faces' corners
	vertices, polygons = [], []
	for name in names:
		base = len(vertices)
		vertices += [v.co + HINGES[name] for v in NODES[name].data.vertices]
		polygons += [[base + i for i in p.vertices] for p in NODES[name].data.polygons]
	return vertices, polygons


def balance(vertices, polygons):
	# The middle of a mesh's surface, each face counted by its area: where a
	# shell of even thickness balances
	moment, whole = Vector(), 0.0
	for p in polygons:
		for b, c in zip(p[1:], p[2:]):
			corners = [vertices[k] for k in (p[0], b, c)]
			area = (corners[1] - corners[0]).cross(corners[2] - corners[0]).length / 2
			moment += area * sum(corners, Vector()) / 3
			whole += area
	return moment / whole


def built(names):
	# A ray-cast tree over built nodes' meshes, at rest in the model frame
	return BVHTree.FromPolygons(*meshed(names))


def crossings(tree, start, direction):
	# How far along a ray from `start` (model frame) it crosses the tree's
	# surfaces, in inches
	out, travelled, point = [], 0.0, start.copy()
	while True:
		hit = tree.ray_cast(point, direction)[0]
		if hit is None:
			return out
		travelled += (hit - point).length
		out.append(travelled / INCH)
		point = hit + direction * 1e-5
		travelled += 1e-5


STROKE = [round(k / 24, 4) for k in range(25)]   # the gear drive's samples for the braces' solved keys
BRACES = []   # the gear's braces, built once the whole airframe is (braces())
DROOPS = {}   # each main leg's arm hanging in flight below its standing angle: (radians, the arm's reach to the wheel's face, m)
FULLS = {}   # each leg's oleo drive with the leg fully in, m from hanging
GROOVE = LAYOUT["gear"]["tyres"]["groove"]   # the tyres' tread grooves: width and depth, in
# Each well's opening in the skin, cut once the airframe is built (wells()):
# {well: {"below": bool, "pieces": [a door's plan outline, [[FS, BL], ...]]}}
# for the doors and the speedbrake, as cut() copied them; the probe's is its
# door's stations and angles and the station its well reaches back to,
# {"probe": {"shell": (from, to, upper, lower), "back": station}}
OPENINGS = {}
# The skin as it stood before the openings were cut (opened()): a ray-cast
# tree a door's outer faces lie on, closed
UNCUT = {}


def turning(hinge, axis, angle):
	# A turn by `angle` about `axis` through `hinge`
	return Matrix.Translation(hinge) @ Matrix.Rotation(angle, 4, axis) @ Matrix.Translation(-hinge)


def placed(name, drives):
	# A node's move from rest under the drives ({drive: value}): its own and
	# its ancestors' joints, each about or along its axis through its hinge as
	# it rests (every node rests unrotated)
	move, obj = Matrix.Identity(4), NODES[name]
	while obj is not None:
		j = JOINTS.get(obj.name)
		if j and j["motion"] in ("rotate", "slide"):
			axis = Vector((j["axis"][0], -j["axis"][2], j["axis"][1]))
			value = interp(j["keys"], drives.get(j["drive"], 0.0))
			move = (turning(HINGES[obj.name], axis, value) if j["motion"] == "rotate" else Matrix.Translation(axis.normalized() * value)) @ move
		obj = obj.parent
	return move


def enclosed(tree, p):
	# Whether a point is enclosed by a tree's surfaces: a ray along each axis,
	# both ways, meets one (check.py's enclosed())
	return all(tree.ray_cast(p, d)[0] is not None for d in (FORWARD, AFT, PORT, -PORT, UP, DOWN))


def room(skin, parts, a, b, radius, skip=0.0):
	# The least room round a tube of the given radius from a to b, in: to the
	# skin, as far outside it as it stands where it leaves it, and to the other
	# parts (trees); `skip` the share of its length at a left out, where it is
	# pinned to what it rides
	least = math.inf
	for k in range(9):
		p = a.lerp(b, skip + (1 - skip) * k / 8)
		gap = skin.find_nearest(p)[3] / INCH
		least = min(least, gap - radius if enclosed(skin, p) else -gap - radius)
		for tree in parts:
			least = min(least, tree.find_nearest(p)[3] / INCH - radius)
	return least


def scoop():
	# The FCS ram air scoop (layout.scoop): a can under the right LEX whose end
	# is the round cap the photos see flush in its sub-panel, and which AV COOL
	# EMERG swings out about a hinge at the cap's aft edge until its mouth
	# faces forward (layout.motion scoop, NATOPS 2.16.7). Its body red, its
	# end the airframe's paint
	s, m = LAYOUT["scoop"], LAYOUT["motion"]["scoop"]["value"]
	skin = built(["fuselage"])
	cap, normal = skin.find_nearest(at(*s["cap"]))[:2]
	normal = normal.normalized()
	if normal.y > 0:
		normal = -normal   # outward, to starboard
	forward = (FORWARD - normal * FORWARD.dot(normal)).normalized()
	radius = s["diameter"] / 2
	centre = cap + normal * (0.05 * INCH)   # standing just proud of the skin, as the flush doors do
	hinge = centre - forward * (radius * INCH)
	vertices, faces = cylinder(centre, centre - normal * (s["length"] * INCH), radius, sides=16)
	node("scoop", hinge=hinge, mesh=(vertices, faces, ["red"] * 16 + ["paint", "red"]))
	joint("scoop", forward.cross(normal), -normal, forward, "scoop", [[0, 0], [1, round(math.radians(m["travel"]), 4)]])
	MARKS["scoop_cap"] = (centre, "scoop")


def cabin():
	# The cabin ram air scoop (layout.cabin): a door in the belly left of the
	# nose drag brace where the photos place it, laid flush on the skin, the airframe's paint outside
	# and red inside, hinged across its aft edge, its front swinging down
	# (layout.motion cabin) to open a bucket facing forward. Its sides are the
	# red triangles its edges sweep, riding the door: shut they stand inside
	# the skin, open they close the bucket to the skin
	travel = math.radians(LAYOUT["motion"]["cabin"]["value"]["travel"])
	door = LAYOUT["cabin"]["door"]
	front, aft = door["front"], door["aft"]
	inner, outer = -door["inner"], -door["outer"]   # on the left
	skin = built(["fuselage"])
	along, across = 4, 2
	grid = []
	for i in range(along + 1):
		row = []
		for k in range(across + 1):
			f, b = front + (aft - front) * i / along, inner + (outer - inner) * k / across
			start = at(f, 70.0, b)
			hit, normal = skin.ray_cast(start, UP)[:2]
			if hit is None:
				raise SystemExit(f"no belly over the cabin scoop at FS {f:.1f}, BL {b:.1f}")
			normal = -normal if normal.dot(UP) > 0 else normal   # outward, down
			row.append((hit + normal * (FLUSH * INCH), hit - normal * (0.05 * INCH)))
		grid.append(row)
	vertices, faces, finishes = [], [], []

	def index(i, k, side):
		return (i * (across + 1) + k) * 2 + side

	for row in grid:
		for o, n in row:
			vertices += [o, n]
	for i in range(along):
		for k in range(across):
			faces.append((index(i, k, 0), index(i + 1, k, 0), index(i + 1, k + 1, 0), index(i, k + 1, 0)))
			finishes.append("paint")
			faces.append((index(i, k, 1), index(i, k + 1, 1), index(i + 1, k + 1, 1), index(i + 1, k, 1)))
			finishes.append("red")
	# the rim, outer face to inner, round the four edges
	rim = [(i, 0) for i in range(along)] + [(along, k) for k in range(across)] + [(i, across) for i in range(along, 0, -1)] + [(0, k) for k in range(across, 0, -1)]
	for (i, k), (j, l) in zip(rim, rim[1:] + rim[:1]):
		faces.append((index(i, k, 0), index(j, l, 0), index(j, l, 1), index(i, k, 1)))
		finishes.append("paint")
	hinge = (grid[along][0][0] + grid[along][across][0]) / 2
	axis = (grid[along][across][0] - grid[along][0][0]).normalized()
	lip = (grid[0][0][0] + grid[0][across][0]) / 2
	down = (grid[along // 2][across // 2][0] - grid[along // 2][across // 2][1]).normalized()   # outward, from the inner face to the outer
	for k in (0, across):
		corner, tip = grid[along][k][1], grid[0][k][1]
		turned = [corner + Matrix.Rotation(sign * travel, 3, axis) @ (tip - corner) for sign in (-1, 1)]
		up = max(turned, key=lambda p: p.z)   # the door's edge swung up into the skin: where the skin stands once the door is open
		if k == 0:
			up.y = max(up.y, tip.y)   # square up from its edge, not leaning in with the belly into the nose bay's wall
		base = len(vertices)
		vertices += [corner, tip, up]
		faces.append((base, base + 1, base + 2))
		finishes.append("red")
	node("scoop_cabin", hinge=hinge, mesh=(vertices, faces, finishes))
	joint("scoop_cabin", axis, lip - hinge, down, "cabin", [[0, 0], [1, round(travel, 4)]])
	MARKS["scoop_cabin_lip"] = (lip, "scoop_cabin")


def vent():
	# The belly's vent to starboard of the nose drag brace's door (layout.vent):
	# a slot cut in the skin (opened()), its walls straight up from just outside
	# the cut and its roof, black inside
	v = LAYOUT["vent"]
	skin = built(["fuselage"])
	outline = [tuple(p) for p in v["outline"]]
	middle = np.mean(outline, 0)
	foot = []
	for p in stepped(outline, 1.0, bow=0):
		away = np.array(p) - middle
		f, b = np.array(p) + away / np.linalg.norm(away) * 0.04
		hit = skin.ray_cast(at(f, 70.0, b), UP)[0]
		if hit is None:
			raise SystemExit(f"no belly over the vent at FS {f:.1f}, BL {b:.1f}")
		foot.append(hit + UP * (0.01 * INCH))
	n = len(foot)
	roof = [q + UP * (v["depth"] * INCH) for q in foot]
	faces = [tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	node("vent_belly", mesh=(foot + roof, faces, ["rubber"] * len(faces)), out=(sum(roof, Vector()) / n, DOWN))
	OPENINGS["vent"] = {"below": True, "pieces": [[list(p) for p in outline]]}


def boxes():
	# The raised box under each nacelle with the triangular scoop let into its
	# face (layout.nacelle scoop), both in one part: its face level across and
	# a steady slope along, standing off the skin as far as the photos have it
	# at its front and its aft end, its walls down into the skin; the ramp
	# sunk from its point aft to the skin at the throat, the throat's wall and
	# the ramp ahead of it black
	s = LAYOUT["nacelle"]["scoop"]
	front, aft, apex, throat, dark = s["front"], s["aft"], s["apex"], s["throat"], s["dark"]
	skin = built(["fuselage"])
	middle = (s["inner"] + s["outer"]) / 2
	pieces = []
	for side in (-1, 1):
		def under(f, b):
			# the skin's waterline over a station and buttline
			hit = skin.ray_cast(at(f, 70.0, side * b), UP)[0]
			if hit is None:
				raise SystemExit(f"no nacelle over its scoop box at FS {f:.1f}, BL {side * b:.1f}")
			return ORIGIN["waterline"] + hit.z / INCH

		def proud(f):
			return s["proud"][0] + (s["proud"][1] - s["proud"][0]) * (f - front) / (aft - front)

		def face(f):
			# the box's face: level across, off the lowest skin under it
			return min(under(f, b) for b in (middle - 3, middle, middle + 3, s["outer"])) - proud(f)

		def floor(f):
			# the ramp's: from the face at its point to just off the skin at its throat
			return face(f) + (proud(f) - 0.04) * (f - apex) / (throat - apex)

		vertices, faces, finishes = [], [], []

		def add(points, finish="paint"):
			base = len(vertices)
			vertices.extend(at(f, w, side * b) for f, b, w in points)
			faces.append(tuple(range(base, base + len(points))))
			finishes.append(finish)

		def wide(f):
			return s["half"] * (f - apex) / (throat - apex)

		# the face: ahead of the ramp's point, either side of the ramp, behind its throat
		lo, hi = s["inner"], s["outer"]
		add([(front, lo, face(front)), (front, middle, face(front)), (front, hi, face(front)), (apex, hi, face(apex)), (apex, middle, face(apex)), (apex, lo, face(apex))])
		half = s["half"]
		add([(throat, lo, face(throat)), (throat, middle - half, face(throat)), (throat, middle + half, face(throat)), (throat, hi, face(throat)), (aft, hi, face(aft)), (aft, middle, face(aft)), (aft, lo, face(aft))])
		for f0, f1 in ((apex, dark), (dark, throat)):
			for outer, sign in ((lo, -1), (hi, 1)):
				add([(f0, outer, face(f0)), (f0, middle + sign * wide(f0), face(f0)), (f1, middle + sign * wide(f1), face(f1)), (f1, outer, face(f1))])
				# the ramp's side wall
				if f0 > apex:
					add([(f0, middle + sign * wide(f0), face(f0)), (f0, middle + sign * wide(f0), floor(f0)), (f1, middle + sign * wide(f1), floor(f1)), (f1, middle + sign * wide(f1), face(f1))], "rubber")
				else:
					add([(f0, middle, face(f0)), (f1, middle + sign * wide(f1), floor(f1)), (f1, middle + sign * wide(f1), face(f1))])
			if f0 > apex:
				add([(f0, middle - wide(f0), floor(f0)), (f0, middle + wide(f0), floor(f0)), (f1, middle + wide(f1), floor(f1)), (f1, middle - wide(f1), floor(f1))], "rubber")
			else:
				add([(f0, middle, face(f0)), (f1, middle + wide(f1), floor(f1)), (f1, middle - wide(f1), floor(f1))])
		# the throat's wall
		add([(throat, middle - wide(throat), floor(throat)), (throat, middle + wide(throat), floor(throat)), (throat, middle + wide(throat), face(throat)), (throat, middle - wide(throat), face(throat))], "rubber")
		# the box's sides and ends, from its face to just inside the skin
		stations = [front, apex, dark, throat, aft]
		across = [lo, middle, hi]
		for b in (lo, hi):
			for f0, f1 in zip(stations, stations[1:]):
				add([(f0, b, face(f0)), (f1, b, face(f1)), (f1, b, under(f1, b) + 0.05), (f0, b, under(f0, b) + 0.05)])
		for f in (front, aft):
			for b0, b1 in zip(across, across[1:]):
				add([(f, b0, face(f)), (f, b1, face(f)), (f, b1, under(f, b1) + 0.05), (f, b0, under(f, b0) + 0.05)])
		pieces.append(welded((vertices, faces, finishes)))
	node("scoops_nacelle", mesh=merge(pieces))


def welded(mesh):
	# A mesh of separate faces joined at their shared corners, every face
	# turned to agree with its neighbours and outward (an open shell's larger
	# side: away from the middle of its vertices)
	vertices, faces, finishes = mesh
	bm = bmesh.new()
	made = [bm.verts.new(v) for v in vertices]
	for face, finish in zip(faces, finishes):
		bm.faces.new([made[i] for i in face])
	bm.faces.ensure_lookup_table()
	order = {f: finishes[i] for i, f in enumerate(bm.faces)}
	bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
	bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
	bm.verts.index_update()
	out = [tuple(v.co) for v in bm.verts]
	faces_ = [tuple(v.index for v in f.verts) for f in bm.faces]
	finishes_ = [order[f] for f in bm.faces]
	# outward: the face that looks down the most stands below, so it must look down
	down = max(bm.faces, key=lambda f: f.calc_area())
	if down.normal.z > 0:
		faces_ = [tuple(reversed(f)) for f in faces_]
	bm.free()
	return [Vector(v) for v in out], faces_, finishes_


def stroked(f, ramp):
	# How far an actuator has stroked (0 to 1) at f of its time: its speed
	# rises over the ramp's share of the time as a smoothstep, holds, and falls
	# again as one; a smoothstep's area is half its span, so the steady speed
	# is 1 / (1 - ramp)
	speed = 1 / (1 - ramp)

	def gathered(x):
		# the ramp's travel at x of it, in ramp times speed: the smoothstep's integral
		return x ** 3 - x ** 4 / 2
	if f <= ramp:
		return speed * ramp * gathered(f / ramp)
	if f >= 1 - ramp:
		return 1 - speed * ramp * gathered((1 - f) / ramp)
	return speed * (ramp / 2 + f - ramp)


def timeline():
	# The gear's mechanisms' times (layout.motion), each way, as shares of the
	# gear's stroke time from the handle's move: {"up": {mechanism: [from,
	# to]}, "down": {...}}. Retracting, the nose leg leads, the mains follow
	# and the doors close last (layout.motion sequence: the legs' shares of
	# the time before the doors, which take the last of it, layout.motion
	# doors); extending, the doors snap open and both legs fall together
	# (layout.motion extension)
	share = LAYOUT["motion"]["doors"]["value"]["open"]
	order = LAYOUT["motion"]["sequence"]["value"]
	legs = 1 - share
	up = {leg: [round(legs * (1 - order[leg][1]), 4), round(legs * (1 - order[leg][0]), 4)] for leg in ("nose", "main")}
	up["doors"] = [round(legs, 4), 1.0]
	return {"up": up, "down": {k: list(v) for k, v in LAYOUT["motion"]["extension"]["value"].items()}}


def mechanism(name):
	# Which of the gear's mechanisms a gear joint belongs to: the doors, the
	# nose leg (with the launch bar it carries) or the main legs
	if "door" in name:
		return "doors"
	return "nose" if name.startswith(("gear_nose", "launch_bar")) else "main"


def thinned(curve, tolerance):
	# The fewest of a curve's points [(x, y)] read piecewise linearly through
	# which every point lies within the tolerance of the line through the
	# kept ones either side, the ends kept (Douglas-Peucker)
	keep, spans = {0, len(curve) - 1}, [(0, len(curve) - 1)]
	while spans:
		a, b = spans.pop()
		(x0, y0), (x1, y1) = curve[a], curve[b]
		worst, at_ = 0.0, None
		for k in range(a + 1, b):
			x, y = curve[k]
			miss = abs(y - (y0 + (y1 - y0) * (x - x0) / ((x1 - x0) or 1)))
			if miss > worst:
				worst, at_ = miss, k
		if at_ is not None and worst > tolerance:
			keep.add(at_)
			spans += [(a, at_), (at_, b)]
	return [curve[k] for k in sorted(keep)]


# how far a gear joint's keys may read off its motion between them: a turn,
# radians (half a thousandth: a hundredth of an inch at a brace's 20 in), a
# slide, metres (a tenth of a millimetre)
KEYED = {"rotate": 0.0005, "slide": 0.0001}


def sequenced(grid=480):
	# The gear's sequence: each of its mechanisms (the doors, the nose leg,
	# the main legs) has its own drive, gear.doors, gear.nose and gear.main, 0
	# stowed to 1 down, which the engine runs each at its own pace after its
	# own start, by direction (timeline(), the points file's motion gear).
	# Each moves as an actuator strokes (layout.motion stroke): gathering
	# speed over the ramp's share of its time, steady, then shedding it again,
	# each ramp's speed easing (no jump in speed or in acceleration at either
	# end). An ease over the whole phase spends a third of it in the last fifth
	# of the travel, where a main wheel rises straight up into its bay. Every
	# gear joint's keys were made against its own progress, 0 stowed to 1 down
	# (a door's over 0 to the doors' share of the gear, layout.motion doors);
	# they are resampled against its mechanism's stroke here, as densely as
	# each joint's own motion needs to read within KEYED between its keys: a
	# linkage's members keyed alike at even shares drift apart between keys
	# where one turns fast (a side brace breaking from straight)
	share = LAYOUT["motion"]["doors"]["value"]["open"]
	ramp = LAYOUT["motion"]["stroke"]["value"]["ramp"]

	def gently(f):
		return stroked(f, ramp)
	for name, j in JOINTS.items():
		if j.get("drive") != "gear" or j["motion"] not in ("rotate", "slide"):
			continue
		keys, part = j["keys"], mechanism(name)
		j["drive"] = f"gear.{part}"
		inputs = [k / grid for k in range(grid + 1)]
		if part == "doors":
			opened = interp(keys, share)
			curve = [(x, opened * gently(x)) for x in inputs]
		else:
			curve = [(x, interp(keys, gently(x))) for x in inputs]
		j["keys"] = [[round(x, 4), round(y, 4)] for x, y in thinned(curve, KEYED[j["motion"]])]


def panelled(rows, thickness, under, cut_out=()):
	# A plate from rows of points on its underside, but for the cells `cut_out`
	# (its row, its place in it), `thickness` inches up to its other face, its
	# edges closed: the underside in the node's own paint, the rest in `under`
	vertices, m = [q for row in rows for q in row], len(rows[0])
	n = len(vertices)
	faces = [(i * m + k, i * m + k + 1, (i + 1) * m + k + 1, (i + 1) * m + k) for i in range(len(rows) - 1) for k in range(m - 1) if (i, k) not in cut_out]
	faces = [f if (vertices[f[1]] - vertices[f[0]]).cross(vertices[f[2]] - vertices[f[0]]).dot(UP) < 0 else tuple(reversed(f)) for f in faces]
	turned_ = [sum(((vertices[f[1]] - vertices[f[0]]).cross(vertices[f[2]] - vertices[f[0]]) for f in faces if i in f), Vector()).normalized() for i in range(n)]
	vertices = vertices + [q - t * (thickness * INCH) for q, t in zip(vertices, turned_)]
	edges = {(a, b) for f in faces for a, b in zip(f, f[1:] + f[:1])}
	rim_ = [(b, a, n + a, n + b) for a, b in sorted(edges) if (b, a) not in edges]
	return vertices, faces + [tuple(n + i for i in reversed(f)) for f in faces] + rim_, [None] * len(faces) + [under] * (len(faces) + len(rim_))


def rising(d, station):
	# how far the brace's door's turned-up front stands over the skin's line at
	# a station ahead of its bend (layout.gear legs nose actuator door front),
	# rounded into it over an inch, in
	(front, high), bend = d["front"], d["bend"]
	slope, back = high / (bend - front - 0.5), bend - station
	return slope * (back * back / 2 if back < 1 else back - 0.5)


def ramp(d, bed):
	# The brace door's front end, turned up into the bay behind the long door:
	# a plate from the bend to its front edge, notched for the rod that slides
	# out over it, and its side walls running out to nothing there
	front, bend, half = d["front"][0], d["bend"], d["half"] - 0.05
	(mouth, step), (notch, deep) = d["notch"]   # the clevis's cheeks pass its mouth, the rod the rest
	inset, tall = d["wall"]
	across = [-half, -mouth, -notch, notch, mouth, half]
	stations = [bend - 0.02, bend - 0.5, bend - 1.0, deep, step, front]
	level = {b: bed(bend, b, 0.0) for b in across + [-half + inset, half - inset]}

	def on(st, b, over=0.0):
		q = level[b].copy()
		return q + Vector(((bend - st) * INCH, 0, (rising(d, st) + 0.02 + over) * INCH))
	parts = [panelled([[on(st, b) for b in across] for st in stations], UNDER, "white", cut_out=[(len(stations) - 2, k) for k in (1, 2, 3)] + [(len(stations) - 3, 2)])]
	for side in (-1, 1):
		b = side * (half - inset)
		base = [on(st, b, UNDER - 0.02) for st in stations]
		top = [on(st, b, UNDER + 0.1 + (tall - 0.1) * (st - front) / (bend - front)) for st in stations]
		parts.append(finished(outward(extruded(base + list(reversed(top)), PORT * (side * 0.08 * INCH))), "white"))
	return merge(parts)


def yoke(pin, along, across, up, heights, wide):
	# A rod's end fitting, back from its pin (against `along`): round where the
	# polished rod runs into it, squaring out to `wide` inches either side where
	# its two cheeks part; `heights` [(inches from the pin, half its height)]
	(start, _), (end, _) = heights[0], heights[-1]
	at_, half = zip(*sorted(tuple(h) for h in heights))
	rings = []
	for k in range(9):
		t = k / 8
		x = start + (end - start) * t
		b_ = smooth(list(zip(at_, half)), x)
		a_ = b_ + (wide - b_) * ease(t)
		power = 2.0 + 8.0 * ease(t) ** 2
		rings.append([pin - along * (x * INCH) + (across * (a_ * math.copysign(abs(math.cos(th)) ** (2 / power), math.cos(th))) +
			up * (b_ * math.copysign(abs(math.sin(th)) ** (2 / power), math.sin(th)))) * INCH for th in (2 * math.pi * k_ / 24 for k_ in range(24))])
	return outward(loft(rings))


def actuator(n, pin, undo, skin):
	# The nose drag brace (layout.gear legs nose actuator): a telescopic
	# actuator from its pin in the fuselage to the web's pin on the post, the
	# cylinder above and the polished rod below with its eye on the web's
	# pin. The cylinder turns about its pin to aim at the web's pin through
	# the stroke and the rod slides out of it as the leg swings forward; the
	# rod is as long as reaching the overlap (layout.motion braces) into the
	# cylinder at full stretch needs. A door under the cylinder, which every
	# photo shows hanging along the brace, closes the brace's slot in the
	# skin behind the long door when the gear is up: it is the slot's skin, cut
	# as the doors are, and rides the brace
	a = n["actuator"]
	P = at(*a["pin"], 0)
	lug = undo @ pin   # the web's pin at rest, the leg stowed
	feet = [placed("gear_nose_strut", {"gear": d}) @ lug for d in STROKE]
	u0 = (feet[0] - P).normalized()
	length, rod_r, cyl_r = a["cylinder"] * INCH, a["diameters"][1] / 2, a["diameters"][0] / 2
	reaches = [(f - P).length for f in feet]
	rod = max(reaches) - length + LAYOUT["motion"]["braces"]["value"]["overlap"] * INCH
	inner = min(reaches) - rod
	if inner < 3.0 * INCH:
		raise SystemExit(f"nose drag brace: the rod's inner end comes within {inner / INCH:.1f} in of the cylinder's pin")
	print(f"nose drag brace: the rod {rod / INCH:.1f} in, the brace {min(reaches) / INCH:.1f} to {max(reaches) / INCH:.1f} in pin to pin,",
		f"the rod showing {(reaches[-1] - length) / INCH:.1f} in gear down, its inner end {inner / INCH:.1f} in from the pin at the least")
	lateral = PORT
	# its frame at rest: forward along it, down off it, and to starboard
	down = (DOWN - u0 * DOWN.dot(u0)).normalized()

	def about(along, below, right):
		return P + (u0 * along + down * below - lateral * right) * INCH
	shape = a["barrel"]
	start, end_ = shape["start"], a["cylinder"]
	(c0, c1, collar), nose = shape["collar"], shape["nose"]
	# a barrel in one surface from its head to its open end: the neck behind
	# it, the bands round it and the collar the gland screws into
	profile = [(0.0, shape["neck"] / 2), (start, shape["neck"] / 2), (start, cyl_r - 0.2), (start + 0.2, cyl_r)]
	for at_, across in shape["bands"]:
		profile += [(at_ - 0.2, cyl_r), (at_ - 0.15, across / 2), (at_ + 0.15, across / 2), (at_ + 0.2, cyl_r)]
	profile += [(c0, cyl_r), (c0 + 0.1, collar / 2), (c1 - 0.1, collar / 2), (c1, nose / 2 + 0.15), (end_, nose / 2)]
	barrel = turned(P, u0, profile, 20)
	pipe = a["line"]
	brackets = [hose([about(*q) for q in pipe["points"]], pipe["diameter"], sides=8, steps=4)]
	for along in pipe["clamps"]:
		# each clamp round the line and onto the barrel
		k = min(range(len(pipe["points"]) - 1), key=lambda i: abs(sum(q[0] for q in pipe["points"][i:i + 2]) / 2 - along))
		(x0, y0, z0), (x1, y1, z1) = pipe["points"][k], pipe["points"][k + 1]
		t = max(0.0, min(1.0, (along - x0) / (x1 - x0)))
		y, z = y0 + (y1 - y0) * t, z0 + (z1 - z0) * t
		away = math.hypot(y, z)
		foot, out_ = about(along, y / away * (cyl_r - 0.1), z / away * (cyl_r - 0.1)), about(along, y, z)
		brackets += [cylinder(about(along - 0.3, y, z), about(along + 0.3, y, z), pipe["diameter"] / 2 + 0.12, sides=8), cylinder(foot, out_, 0.22, sides=6)]
	# the door: the slot's skin, cut as the doors are, from where it turns up
	# (its `bend`) to its aft end behind the pin, spreading at its `flare`
	d = a["door"]
	half, wide, bend, (f0, f1), aft = d["half"], d["wide"], d["bend"], d["flare"], d["aft"]
	pieces = [[[bend, -half], [f0, -half], [f0, half], [bend, half]], [[f0, -half], [f1, -wide], [aft, -wide], [aft, wide], [f1, wide], [f0, half]]]
	joint_ = [[[f0, -half], [f0, half]]]
	# under the cylinder's pin: the slot's plan runs the length of the
	# cockpit's aft end, whose spine creases down under the canopy's aft edge
	ceiling = a["pin"][1]
	o = OPENINGS.setdefault("nose", {"below": True, "pieces": []})
	for piece in pieces:
		o.setdefault("ceilings", {})[len(o["pieces"])] = ceiling
		o["pieces"].append(piece)
	# the opening the long door and the bend leave between them, with nothing
	# to close it: the gear up, the door's turned-up front stands in it as a
	# ramp, and the skin either side turns up as well (wells())
	(_, h1), (_, e1) = LAYOUT["gear"]["doors"]["long"]["hinge"], LAYOUT["gear"]["doors"]["long"]["free"]
	o["pieces"].append([list(e1), [bend, e1[1]], [bend, h1[1]], list(h1)])
	skin_ = merge([cut(None, None, below=True, outline=piece, inside="edge", seams=joint_, ceiling=ceiling) for piece in pieces])
	seamed("gear_nose_door_brace")
	# inside it a tray: a wall standing in from its rim, which stays red, and
	# the floor between the walls bare metal
	inset, tall = d["wall"]
	thick = 0.08
	bed = lambda st, bl, off: draped(skin, st, bl, below=True, out=-off)
	ends = d["wall_end"]
	rows = [bend + (f0 - bend) * k / 4 for k in range(5)] + [f1, ends]   # close enough that its walls and floor follow the belly's curve
	reach_ = [half - inset] * 5 + [wide - inset] * 2
	line_ = lambda side: [(st, side * r) for st, r in zip(rows, reach_)]
	tray = []
	for side in (-1, 1):
		for (s0, b0), (s1, b1) in zip(line_(side), line_(side)[1:]):
			q0, q1 = bed(s0, b0, UNDER - 0.02), bed(s1, b1, UNDER - 0.02)
			run = Vector((q1.x - q0.x, q1.y - q0.y, 0)).normalized()
			across = Vector((-run.y, run.x, 0))
			across = across if across.dot(-lateral * side) < 0 else -across   # in from the wall's outer face
			rise_ = UP * (tall * INCH)
			tray.append(finished(outward(extruded([q0, q1, q1 + rise_, q0 + rise_], across * (thick * INCH))), "white"))
	# (the floor a plate, not one open sheet, which tidy() turned to face down;
	# its underside inside the skin's own thickness, where cull() takes it)
	tray.append(finished(outward(loft([[bed(st, r * k / 2, 2 * UNDER) for k in range(-2, 3)] + [bed(st, r * k / 2, 0.5 * UNDER) for k in range(2, -3, -1)] for st, r in zip(rows, reach_)])), "hub"))
	# its two hangers from each band and the collar down to the floor
	for along in [at_ for at_, _ in shape["bands"]] + [c0 + 0.6]:
		station = 456.0 - about(along, 0, 0).x / INCH
		for side in (-1, 1):
			brackets.append(cylinder(bed(station, side * 1.3, 0.15), about(along, cyl_r * 0.6, side * 1.3), 0.3, sides=8))
	# the valve on top of its collar, its cap black
	at_, across, top_ = shape["valve"]
	brackets.append(drum(about(at_, -collar / 2 + 0.1, 0), -down, u0, [(across + 0.25, top_ - collar / 2 - 0.25, "white"), (across, 0.35, "rubber")], 12))
	body = merge([barrel, cylinder(P + lateral * (2.0 * INCH), P - lateral * (2.0 * INCH), 1.6)] + brackets)
	node("gear_nose_brace", hinge=P, mesh=body, paint="white")
	joint("gear_nose_brace", lateral, u0, lateral.cross(u0), "gear",
		[[k, round(math.atan2(lateral.dot(u0.cross((f - P).normalized())), u0.dot((f - P).normalized())), 4)] for k, f in zip(STROKE, feet)])
	node("gear_nose_door_brace", parent="gear_nose_brace", hinge=P, mesh=merge([skin_] + tray))
	node("gear_nose_door_ramp", parent="gear_nose_brace", hinge=P, mesh=ramp(d, bed))
	# the rod's end: a clevis straddling the web's boss (the web is a single
	# plate), white as dvids9820808 shows its end fitting, its cheeks out to
	# a yoke and the polished body beyond (layout.gear legs nose actuator
	# fitting)
	web = n["castings"]["web"]
	fit = a["fitting"]
	cheek = web["boss"][1] / 2 + 0.1 + 0.25   # each cheek's middle off the centreline, a tenth clear of the boss's end
	side_ = u0.cross(lateral).normalized()

	body = feet[0] - u0 * (fit * INCH)
	# each cheek one plate, round about the pin: a bar and an eye lying in one
	# plane would shade each other black in the bake; its other end inside the
	# yoke's
	(x_, waist), (x1_, high), eye_r = a["eye"]["waist"], a["eye"]["cheeks"], a["eye"]["radius"]
	upper = [(x1_ + 0.15, high - 0.04), ((x_ + x1_) / 2, (waist + high) / 2 - 0.03), (x_, waist)]
	tangent = math.asin(waist / eye_r)
	flat = upper + [(eye_r * math.cos(t), eye_r * math.sin(t)) for t in (tangent + (2 * math.pi - 2 * tangent) * k / 18 for k in range(19))] + [(x, -y) for x, y in reversed(upper)]
	clevis = [filleted(outward(extruded([feet[0] + (side_ * y - u0 * x + lateral * (side * cheek - 0.25)) * INCH for x, y in flat], lateral * (0.5 * INCH))), 0.1) for side in (-1, 1)]
	clevis += [yoke(feet[0], u0, lateral, side_, [(fit, rod_r + 0.02)] + a["eye"]["body"] + [(x1_, high)], cheek + 0.25), cylinder(feet[0] + lateral * ((cheek + 0.15) * INCH), feet[0] - lateral * ((cheek + 0.15) * INCH), 0.6)]
	# its pin hollow, standing proud of the cheeks, the pin itself ending
	# inside them (layout.gear legs nose castings fittings pin, dvids9820808)
	pin_, socket = n["castings"]["fittings"]["pin"]
	clevis += [drum(feet[0] + lateral * (k * (cheek + 0.25) * INCH), lateral * k, u0, [(pin_, 0.35, "hub"), (socket, 0.12, "rubber"), (socket * 0.62, 0.28, "hub"), (socket * 0.3, 0.16, "rubber")], 20) for k in (-1, 1)]
	clevis += [finished(stud(feet[0] - u0 * (a["eye"]["bolt"][0] * INCH) + lateral * (k * (cheek + 0.25) * INCH), lateral * k, a["eye"]["bolt"][1]), "hub") for k in (-1, 1)]
	eye = merge([finished(cylinder(body, feet[0] - u0 * rod, rod_r, sides=12), "chrome")] + clevis)
	node("gear_nose_brace_rod", parent="gear_nose_brace", hinge=feet[0], mesh=eye, paint="white")
	joint("gear_nose_brace_rod", u0, u0, u0, "gear", [[k, round(r - reaches[0], 4)] for k, r in zip(STROKE, reaches)], motion="slide")


def tucked(points, pivot, blocks, turn, limit, margin=0.5):
	# The furthest a part's side-view points (FS, WL), turned about its pivot,
	# go toward `limit` (radians, up from where they lie when turn is +1, down
	# when -1) in quarter-degree steps before any comes within `margin` inches
	# of a block: an (FS, WL) box (f0, f1, w0, w1), a circle (f, w, r), or a
	# convex polygon [(f, w), ...], each grown by the margin
	def near(x, y):
		for k in blocks:
			if len(k) == 4 and not isinstance(k[0], (list, tuple)):
				if k[0] - margin < x < k[1] + margin and k[2] - margin < y < k[3] + margin:
					return True
			elif len(k) == 3 and not isinstance(k[0], (list, tuple)):
				if math.hypot(x - k[0], y - k[1]) < k[2] + margin:
					return True
			else:
				inside = True
				for (f0, w0), (f1, w1) in zip(k, k[1:] + k[:1]):
					# distance in from each edge, the polygon's points counterclockwise or not
					ex, ey = f1 - f0, w1 - w0
					side = (ex * (y - w0) - ey * (x - f0)) / math.hypot(ex, ey)
					inside &= side * polygon_sense(k) > -margin
				if inside:
					return True
		return False

	def clear(angle):
		c, s_ = math.cos(angle), math.sin(angle)
		for x, y in points:
			# forward is -FS: up is a turn from aft (+FS) toward +WL
			dx, dy = x - pivot[0], y - pivot[1]
			if near(pivot[0] + dx * c - dy * s_ * turn, pivot[1] + dx * s_ * turn + dy * c):
				return False
		return True
	angle, step = 0.0, math.radians(0.25)
	while angle + step <= limit and clear(angle + step):
		angle += step
	return angle


def crossed(outline, station):
	# The lowest and highest waterlines a closed (FS, WL) outline has at a station
	found = [w0 + (w1 - w0) * (station - f0) / (f1 - f0) if f1 != f0 else w for (f0, w0), (f1, w1) in zip(outline, outline[1:] + outline[:1])
		if min(f0, f1) <= station <= max(f0, f1) for w in ((w0, w1) if f1 == f0 else (w0,))]
	return min(found), max(found)


def post_web(web, column, post, pin, aft):
	# The nose post's web out to the drag brace's pin (layout.gear legs nose
	# castings web), one casting with the post: its sides leave the post's
	# round at a tangent and close in to the pin, each sunk a little between a
	# flange along its top edge and the line of `pocket`'s lower edge, its long
	# edges rounded, the top's widest beside the post, where the web runs up
	# into it. A loft along the stations, its sections upright, to `aft`,
	# inside the pin's boss
	outline, pocket = web["outline"], web["pocket"]
	near, far = post / 2, web["thickness"] / 2
	lean = math.asin((near - far) / (pin - column))   # the common tangent to the post and the round about the pin
	start = column + near * math.sin(lean)
	stations = sorted({round(start + (aft - start) * k / 14, 4) for k in range(15)} | {round(f, 4) for f, _ in outline if start < f < aft} | {round(pocket["lower"][-1][0] + d, 4) for d in (-0.3, 0.0)})
	low = pocket["lower"]
	ease = lambda t: (lambda q: q * q * (3 - 2 * q))(max(0.0, min(1.0, t)))
	r = 0.5
	rings = []
	for f in stations:
		w0, w1 = crossed(outline, f)
		half = (near - (f - column) * math.sin(lean)) / math.cos(lean)
		closed = ease((f - start) / 5.0)
		crown, rise = half * (0.75 - 0.35 * closed), 2.2 - 1.6 * closed   # the top's round, across and down
		shelf = np.interp(f, [q[0] for q in low], [q[1] for q in low])
		top = w1 - pocket["flange"]
		sink = pocket["depth"] * ease((f - start - 0.3) / 3.0) * ease((low[-1][0] - f) / 1.2) * ease((top - shelf - 0.5) / 1.5)
		shelf, top = max(w0 + r + 0.5, min(shelf, w1 - rise - 1.2)), max(w0 + r + 1.6, min(top, w1 - rise - 0.4))
		step = min(0.4, (top - shelf) / 4)
		side = [(half - r + r * math.sin(q), w0 + r - r * math.cos(q)) for q in (0.0, math.pi / 6, math.pi / 3, math.pi / 2)]
		side += [(half, shelf - step), (half - sink / 2, shelf), (half - sink, shelf + step), (half - sink, top - step), (half - sink / 2, top), (half, min(top + step, w1 - rise - 0.02))]
		side += [(half - crown + crown * math.cos(q), w1 - rise + rise * math.sin(q)) for q in (0.0, math.pi / 8, math.pi / 4, 3 * math.pi / 8, math.pi / 2)]
		rings.append([at(f, w, b) for b, w in side] + [at(f, w, -b) for b, w in reversed(side)])
	return outward(loft(rings))


def nose_castings(n):
	# The nose post and its castings, gear down (layout.gear legs nose
	# castings), and what stands to one side of it: (the post's pieces, which
	# are their own mirror, and the one-sided ones)
	c = n["castings"]
	column = n["oleo"][0]
	web, d, fit = c["web"], c["disk"], c["fittings"]
	f, w = n["brace"][0], n["brace"][1]
	tf, tw = n["trunnion"]
	head = at(column, tw + 2.0, 0)

	def box(stations, waterlines, buttlines, edge=0.12):
		(f0, f1), (w0, w1), (b0, b1) = stations, waterlines, buttlines
		return filleted(profiled([[f0, w0], [f1, w0], [f1, w1], [f0, w1]], abs(b1 - b0), (b0 + b1) / 2), min(edge, abs(b1 - b0) / 5, (w1 - w0) / 5, (f1 - f0) / 5))

	def girdle(ring_):
		return housing(ring_["stations"], ring_["waterlines"], ring_["width"], power=2.0, sides=32)
	# the head on a yoke aft to the trunnion: a plate either side and a pin out
	# of each, open between them for the drag brace's rod, which lies under
	# the trunnion when the leg is stowed, their tops 0.1 in under the head's
	pieces = [cylinder(head, at(column, n["oleo"][1], 0), n["post"] / 2, sides=24),
		*[filleted(profiled([[column, tw - 3.0], [tf + 1.5, tw - 2.0], [tf + 1.5, tw + 1.9], [column, tw + 1.9]], 1.0, s_ * 2.3), min(fit["round"], 0.4)) for s_ in (-1, 1)],
		cylinder(at(tf, tw, -1.9), at(tf, tw, -4.0), 1.8, sides=20), cylinder(at(tf, tw, 1.9), at(tf, tw, 4.0), 1.8, sides=20)]   # each from inside its plate
	# the web, whose top edge the drag brace's rod end just clears stowed,
	# the pin's boss, the dark seal under the casting's foot and the two
	# collars round the post below it, the steering's ring gear between them
	gear_, low, high = fit["teeth"], c["collar"], c["valve"]
	middle = sum(low["stations"]) / 2
	pieces += [post_web(web, column, n["post"], f, f + 0.2), cylinder(at(f, w, -web["boss"][1] / 2), at(f, w, web["boss"][1] / 2), web["boss"][0] / 2, sides=24),
		finished(cylinder(at(column, c["seal"]["waterlines"][0], 0), at(column, c["seal"]["waterlines"][1], 0), c["seal"]["diameter"] / 2, sides=24), "rubber"),
		girdle(high), girdle(low),
		finished(serrated(at(middle, low["waterlines"][1], 0), at(middle, low["waterlines"][1] + gear_["height"], 0), gear_["diameter"] / 2 - 2.25 * gear_["diameter"] / gear_["count"], gear_["diameter"] / 2, gear_["count"]), "hub")]
	# the arm under the collars, one casting from the launch bar's pivot aft to
	# the torque link: solid behind the bar's root, an eye either side of it,
	# its outer face 0.01 in out of the arm's side, which it carries on
	arm = c["arm"]
	pf, pw = n["bar"]["pivot"]
	pieces.append(filleted(profiled(arm["outline"], arm["width"] - 0.02), 0.4))
	inner, outer = arm["cheeks"]
	eye = [(pf + arm["eye"] / 2 * math.cos(q), pw + arm["eye"] / 2 * math.sin(q)) for q in (2 * math.pi * k / 28 for k in range(28))]
	front = arm["outline"][0][0] + 0.6
	cheek = hull(eye + [(front, crossed(arm["outline"], front)[0] + 0.1), (front, arm["outline"][-1][1] - 0.1)])
	for side in (-1, 1):
		pieces.append(filleted(profiled([list(q) for q in cheek], outer - inner, side * (inner + outer) / 2), min(fit["round"], 0.25)))
	# an eye ring on either side of the post under the bay, flat on the post's
	# side, its stock's inner face just inside the post's round, on a lug
	ey = c["eyes"]
	outer, inner = ey["diameters"][0] / 2, ey["diameters"][1] / 2
	turns = [2 * math.pi * k / 24 for k in range(24)]
	(l0, l1), lug, proud = ey["lug"]
	for side in (-1, 1):
		face = side * (math.sqrt(max((n["post"] / 2) ** 2 - outer ** 2, 0.0)) - 0.05)
		for half in (0, 1):
			arc = [t for t in turns if half * math.pi - 1e-9 <= t <= (half + 1) * math.pi + 1e-9] + [(half + 1) * math.pi]
			arc = sorted(set(round(t, 9) for t in arc))
			ring_ = [at(ey["at"][0] + outer * math.cos(t), ey["at"][1] + outer * math.sin(t), face) for t in arc] + \
				[at(ey["at"][0] + inner * math.cos(t), ey["at"][1] + inner * math.sin(t), face) for t in reversed(arc)]
			pieces.append(outward(extruded(ring_, at(0.0, 0.0, side * ey["stock"]) - at(0.0, 0.0, 0.0))))
		pieces.append(box((l0, l1), lug, (side * 2.2, side * (n["post"] / 2 + proud))))
		pieces.append(stud(at((l0 + l1) / 2, sum(lug) / 2, side * (n["post"] / 2 + proud)), PORT * -side, fit["bolt"]))
	# either side: the torque link's disk with its lever and the crank over it,
	# on a bracket off the collar; its rod forward to the launch bar's pivot
	# plate; the plate, a bolt through it at the rod's end; and the pin across
	# the plates' heads
	link, plates, shaft = c["link"], c["plates"], c["shaft"]
	for side in (-1, 1):
		out = PORT * -side
		face = d["buttline"] + d["thickness"]
		along = side * link["buttline"]
		rod = at(*link["from"], along) - at(*link["to"], along)
		eye_, collar_ = at(*link["from"], along), at(*link["to"], along) + rod * 0.8
		pieces += [cylinder(at(*d["at"], side * d["buttline"]), at(*d["at"], side * face), d["radius"], sides=28),
			filleted(profiled(d["crank"], 0.5, side * (d["buttline"] + 0.4)), 0.12), profiled(d["lever"], 0.16, side * (face + 0.08)),
			stud(at(*d["at"], side * (face + 0.16)), out, fit["bolt"]),
			cylinder(at(c["collar"]["stations"][1] - 1.0, d["at"][1] + 1.2, side * (d["buttline"] + 0.4)), at(*d["at"], side * (d["buttline"] + 0.4)), 0.4),
			cylinder(eye_, at(*link["to"], along), link["diameter"] / 2, sides=16), cylinder(collar_, collar_ + rod.normalized() * (1.1 * INCH), link["diameter"] / 2 + 0.2, sides=16),
			cylinder(eye_ - out * (0.35 * INCH), eye_ + out * (0.35 * INCH), 0.6, sides=16),
			cylinder(at(*link["to"], along - side * 0.9), at(*link["to"], along + side * 0.4), 0.45, sides=16),
			filleted(profiled(plates["outline"], plates["thickness"], side * plates["buttline"]), 0.2)]
		face = plates["buttline"] + plates["thickness"] / 2
		pieces.append(stud(at(*n["bar"]["pivot"], side * face), out, fit["bolt"]))   # out: buttlines run to starboard, -y
		knob, end = shaft["reach"]
		pieces += [cylinder(at(*shaft["at"], 0), at(*shaft["at"], side * knob), shaft["diameters"][0] / 2, sides=16),
			cylinder(at(*shaft["at"], side * knob), at(*shaft["at"], side * end), shaft["diameters"][1] / 2, shaft["diameters"][1] / 2 - 0.1, sides=16)]
	# to one side: the steering's upright body ahead of the post to port, its
	# two diameters shouldered into one another, its lugs across to the post
	# and its plate; the valve block and the small cylinder on top of it; the
	# boxes, bolts, connectors and lines round them (dvids8678629, dvids8678628)
	st = c["steering"]
	sf, sb = st["at"]
	w0, w1, w2 = st["waterlines"]
	upper, lower = (v / 2 for v in st["diameters"])

	def level(r, w_):
		return [at(sf + r * math.cos(2 * math.pi * k / 32), w_, sb + r * math.sin(2 * math.pi * k / 32)) for k in range(32)]
	one = [outward(loft([level(r, w_) for r, w_ in ((lower - 0.15, w0), (lower, w0 + 0.15), (lower, w1 - 0.6), (upper - 0.12, w1 - 0.1), (upper, w1 + 0.15), (upper, w2 - 0.15), (upper - 0.15, w2))]))]
	f0, f1, reach = st["reach"]
	one += [box((f0, f1), lug_, (sb + 1.5, reach), 0.15) for lug_ in st["lugs"]]
	across, tall, high_, turn = st["plate"]
	turn = math.radians(turn)
	out = FORWARD * math.cos(turn) + PORT * math.sin(turn)
	flat = out.cross(UP).normalized()
	arc = across / upper   # the plate rolled to the body
	strip = [[at(sf, high_, sb) + (out * math.cos(q) + flat * math.sin(q)) * ((upper + lift) * INCH) + UP * (h * tall * INCH) for q in (arc * (k / 4 - 0.5) for k in range(5))] for lift, h in ((0.0, -0.5), (0.04, -0.5), (0.04, 0.5), (0.0, 0.5))]
	one.append(finished(outward(loft(strip)), "hub"))
	bk = c["block"]
	bf, bb = bk["pipe"]["at"]
	(b0, b1), cap = bk["waterlines"], bk["cap"]
	one += [finished(box(bk["stations"], (b0, b1 - cap), bk["buttlines"], fit["round"]), "hub"), finished(box(bk["stations"], (b1 - cap, b1), bk["buttlines"]), "rubber"),
		cylinder(at(bf, b0, bb), at(bf, bk["pipe"]["top"], bb), bk["pipe"]["diameter"] / 2, sides=16)]
	one += [finished(box(*b_[:3]), b_[3]) for b_ in c["boxes"]]
	one += [finished(cylinder(at(*p), at(*q), across_ / 2, sides=16), name) for p, q, across_, name in c["rounds"]]
	one += [finished(hose([at(*q) for q in line["path"]], line["diameter"], sides=8, steps=4), line["finish"]) for line in c["hoses"]]
	return pieces, one


def padded(belly, pad, outline, side):
	# What stands on the main forward inner door's inner face (layout.gear
	# doors inner forward pad), where the door is closed: the plate that
	# makes its forward part thicker, sunk inside its border, with the lower
	# one round its front corner, the rib aft of them and the latch. Each
	# place is a station and a buttline, its depth in from the skin
	def on(station, buttline, depth):
		return draped(belly, station, side * buttline, below=True, out=-depth)

	def plate(rows, base, walls=(None, None, None, None)):
		# a closed plate over rows of [FS, BL, depth], the same number in each,
		# standing on `base`; its walls' finishes, those of its first row, its
		# last, and its rows' first and last ends
		m, n = len(rows), len(rows[0])
		vertices = [on(*q) for row in rows for q in row] + [on(f, b, base) for row in rows for f, b, _ in row]
		faces, finishes = [], []
		for i in range(m - 1):
			for k in range(n - 1):
				quad = (i * n + k, i * n + k + 1, (i + 1) * n + k + 1, (i + 1) * n + k)
				faces += [quad, tuple(m * n + q for q in reversed(quad))]
				finishes += [None, None]
		ends = ([(k, k + 1) for k in range(n - 1)], [((m - 1) * n + k + 1, (m - 1) * n + k) for k in range(n - 1)],
			[((i + 1) * n, i * n) for i in range(m - 1)], [(i * n + n - 1, (i + 1) * n + n - 1) for i in range(m - 1)])
		for pairs, finish in zip(ends, walls):
			faces += [(b, a, m * n + a, m * n + b) for a, b in pairs]
			finishes += [finish] * len(pairs)
		return vertices, faces, finishes

	(f0, b0), (f1, b1), (f2, b2) = outline[:3]

	def front(bl):
		return f0 + (f1 - f0) * (bl - b0) / (b1 - b0)

	def outboard(station):
		return b1 + (b2 - b1) * (station - f1) / (f2 - f1)

	deep, base, sunk, slope = pad["depth"], pad["base"], pad["sunk"], pad["slope"]
	lines = [[(row[0], row[k]) for row in pad["border"]] for k in (1, 2, 3)]
	bottom, last = pad["border"][-1][0], pad["border"][-1][0] - pad["outboard"]
	rows = []
	for bl in [row[0] for row in pad["border"][:-1]] + [last, last + slope, bottom]:
		inner, aft, share = (smooth(line, bl) for line in lines)
		full = base + (deep - base) * share
		low = full - sunk * share * (1.0 if pad["border"][1][0] < bl <= last else 0.0)
		middle = [inner + slope + (aft - pad["aft"] - inner - 2 * slope) * k / 4 for k in range(5)]
		rows.append([(front(bl), bl, full), (inner, bl, full)] + [(f, bl, low) for f in middle] + [(aft - pad["aft"], bl, full), (aft - slope, bl, full), (aft, bl, base)])
	pieces = [plate(rows, base, (None, None, "rubber", None))]
	c = pad["corner"]
	rows = []
	for k in range(5):
		station = f1 + (c["aft"] - f1) * k / 4
		depth = c["depth"] if k < 3 else c["depth"] + (base - c["depth"]) * (k - 2) / 2
		edge = outboard(station)
		rows.append([(front(b) if k == 0 else station, b, depth) for b in (bottom, (bottom + edge) / 2, edge)])
	pieces.append(plate(rows, base, ("rubber", None, None, "rubber")))
	r = pad["rib"]
	rows = []
	for (fs, bl), (gs, cl) in zip(r["front"], r["aft"]):
		rows.append([(fs, bl, base), (fs + slope, bl, r["depth"]), (gs - slope, cl, r["depth"]), (gs, cl, base)])
	pieces.append(plate(rows, base))
	latch = pad["latch"]
	(s0, s1), (q0, q1), (d0, d1) = latch["stations"], latch["across"], latch["depth"]
	middle = (q0 + q1) / 2
	# its body, the bolt's housing on it, and the plate it is held by
	for (g0, g1), (c0, c1), (e0, e1) in (((s0, s1), (q0, q1), (d0, d0 + (d1 - d0) * 0.6)), ((s0 + 1.0, s1 - 1.4), (middle - 0.9, middle + 0.9), (d0, d1))):
		pieces.append(finished(plate([[(g0, b, e1), (g1, b, e1)] for b in (c0, c1)], e0)[:2], "rubber"))
	pieces.append(plate([[(s0 - 0.6, b, d0 + 0.08), (s1 + 0.6, b, d0 + 0.08)] for b in (q0 - 0.4, q1 + 0.4)], d0))
	return merge(pieces)


def door_fittings(belly, fittings, seam, side):
	# What a forward nose door carries (layout.gear doors forward fittings),
	# where the door is closed: its latch, and what only the right one has,
	# the aerial's blister on its plate, the lamp behind it and the hook at
	# its aft corner. Each piece's place is its station and its distance from
	# the seam round the skin, its depth in from the skin (negative standing
	# off it)
	def on(station, across, depth):
		return draped(belly, station, seam + side * across, below=True, out=-depth)

	def slab(stations, acrosses, depths, steps=(1, 3)):
		# a plate lying along the skin: a grid of its outer face, its inner
		# face, and its edges
		(f0, f1), (a0, a1), (d0, d1) = stations, acrosses, depths
		u, v = steps
		grid = [[(f0 + (f1 - f0) * i / u, a0 + (a1 - a0) * k / v) for k in range(v + 1)] for i in range(u + 1)]
		rim = [grid[0][k] for k in range(v)] + [grid[i][v] for i in range(u)] + [grid[u][k] for k in range(v, 0, -1)] + [grid[i][0] for i in range(u, 0, -1)]
		vertices = [on(*q, d) for d in (d0, d1) for row in grid for q in row]
		m = (u + 1) * (v + 1)
		at_ = {q: i for i, q in enumerate(q for row in grid for q in row)}
		faces = [tuple(o + i * (v + 1) + k for i, k in ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1))) for o in (0, m) for i in range(u) for k in range(v)]
		faces += [(at_[p], at_[q], m + at_[q], m + at_[p]) for p, q in zip(rim, rim[1:] + rim[:1])]
		return vertices, faces

	latch = fittings["latch"]
	held = [slab(latch["stations"], latch["across"], latch["depth"])]
	middle, half = sum(latch["across"]) / 2, (latch["across"][1] - latch["across"][0]) / 2
	for k in (-1, 1):
		foot = on(latch["stations"][0], middle + k * half * 0.45, sum(latch["depth"]) / 2 + 0.3)
		held.append(finished(cylinder(foot, foot + FORWARD * (0.12 * INCH), latch["bolt"] / 2, sides=8), "hub"))
	hook = fittings["hook"]
	pieces = [finished(slab(hook["stations"], hook["across"], hook["depth"], steps=(1, 1)), "rubber")]
	# the aerial's blister, on a plate held by screws round its edge
	b = fittings["blister"]
	(p0, p1), (q0, q1) = b["plate"]["stations"], b["plate"]["across"]
	thick = b["plate"]["thickness"]
	pieces.append(slab((p0, p1), (q0, q1), (-thick, 0.05), steps=(6, 4)))
	rings = []
	(s0, s1), middle = b["stations"], b["across"]
	for i in range(b["steps"] + 1):
		# its half width and height along it, from its nose to its blunt tail:
		# an ellipse to its widest, then a parabola to the tail's share, the
		# tail rounded over its last tenth
		u = 0.004 + 0.992 * (1 - math.cos(math.pi * i / b["steps"])) / 2
		w = b["widest"]
		shape = math.sqrt(1 - ((w - u) / w) ** 2) if u < w else (1 - (1 - b["tail"]) * ((u - w) / (1 - w)) ** 2)
		if u > 0.9:
			shape *= math.sqrt(max(0.0, 1 - ((u - 0.9) / 0.1) ** 2))
		rings.append([on(s0 + (s1 - s0) * u, middle + math.cos(t) * shape * b["width"] / 2, -thick + 0.04 - math.sin(t) * shape * b["proud"]) for t in (math.pi * k / b["around"] for k in range(b["around"] + 1))])
	pieces.append(finished(outward(loft(rings)), "white"))
	inset, count = 0.45, b["plate"]["screws"]
	edge = [(p0 + inset + (p1 - p0 - 2 * inset) * k / (count[0] - 1), q) for k in range(count[0]) for q in (q0 + inset, q1 - inset)]
	edge += [(p, q0 + inset + (q1 - q0 - 2 * inset) * k / (count[1] + 1)) for k in range(1, count[1] + 1) for p in (p0 + inset, p1 - inset)]
	for f, a in edge:
		foot, top = on(f, a, -thick + 0.02), on(f, a, -thick - 0.03)
		pieces.append(finished(cylinder(foot, top, 0.14, sides=6), "hub"))
	# the round lamp behind it, on a plate of its own
	l = fittings["lamp"]
	pieces.append(finished(slab(*l["plate"], (-0.05, 0.05), steps=(1, 1)), "hub"))
	f, a = l["at"]
	base, top = on(f, a, 0.0), on(f, a, -1.0)
	pieces.append(finished(turned(base, top - base, [(0.0, l["diameter"] / 2), (l["proud"] * 0.6, l["diameter"] / 2), (l["proud"] * 0.88, l["diameter"] * 0.38), (l["proud"], l["diameter"] * 0.16)], sides=16), "white"))
	return merge(held), merge(pieces)


def enclosing(polygon, point, margin=0.0):
	# whether a closed polygon ((N, 2) array) holds a point, or passes within
	# `margin` of it
	a, b = polygon, np.roll(polygon, -1, axis=0)
	x, y = point
	crossing = ((a[:, 1] > y) != (b[:, 1] > y)) & (x < a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / np.where(b[:, 1] != a[:, 1], b[:, 1] - a[:, 1], 1))
	if crossing.sum() % 2:
		return True
	e = b - a
	t = np.clip(((x - a[:, 0]) * e[:, 0] + (y - a[:, 1]) * e[:, 1]) / np.maximum((e * e).sum(1), 1e-12), 0, 1)
	return bool((np.hypot(a[:, 0] + e[:, 0] * t - x, a[:, 1] + e[:, 1] * t - y) <= margin).any())


def polygon_sense(outline):
	# +1 for a counterclockwise (FS, WL) outline, -1 for a clockwise one
	return 1.0 if sum(f0 * w1 - f1 * w0 for (f0, w0), (f1, w1) in zip(outline, outline[1:] + outline[:1])) > 0 else -1.0


def crank_mount(centre, pivot, fork, trunnion, out, front, c):
	# What carries the planing mechanism's crank on a main post (layout.gear
	# legs main castings mount, dvids8678626), the jet standing: the bracket
	# out of the lower casting to the crank's middle; and the idler on it, the
	# bar down to the upper rod's foot with a pin through each end, the lever
	# from there to the lower rod's eye (`front`), and the short link standing
	# aft and up from its head, all in the plane between the arm and the rods,
	# which pass it as the leg is pushed in. Returns the pieces and the foot
	down = (fork - trunnion).normalized()
	aft = -(FORWARD - down * FORWARD.dot(down)).normalized()
	spec = c["mount"]
	root = trunnion + down * (centre - trunnion).dot(down) + (out - down * out.dot(down)).normalized() * (spec["root"] * INCH)
	face = out * (((centre - pivot).dot(out) + spec["proud"] * INCH))
	flat = lambda p: p - out * (p - pivot).dot(out) + face   # a point carried out onto the idler's plane
	head, foot = (flat(centre + (aft * a + down * h) * INCH) for a, h in zip(spec["aft"], (-spec["idler"][0], spec["idler"][1])))
	tail = head + (aft * spec["link"][0] - down * spec["link"][1]) * INCH
	hub = head.lerp(foot, spec["idler"][0] / sum(spec["idler"]))

	def bone(a, b, width, thick):
		run = (b - a).normalized()
		wide = out.cross(run).normalized()
		length = (b - a).length / INCH
		rows = [(-width * 0.62, 0.35), (-width * 0.35, 0.85), (0.0, 1.0), (width * 0.8, 0.72), (length - width * 0.8, 0.72), (length, 1.0), (length + width * 0.35, 0.85), (length + width * 0.62, 0.35)]
		return outward(loft([oval(a + run * (x * INCH), out * (thick / 2 * INCH), wide * (width / 2 * w * INCH), 3.0, sides=16) for x, w in rows]))
	pieces = [outward(loft([oval(root.lerp(centre, f), down * (a * INCH), aft * (b * INCH), 2.6, sides=16) for f, a, b in ((0.0, 2.2, 1.7), (0.5, 1.4, 1.2), (1.0, 1.0, 1.0))])),
		cylinder(flat(centre) - face + out * (centre - pivot).dot(out), hub, 0.55, sides=14), cylinder(flat(front), front, 0.35, sides=12)]
	thick = spec["thickness"]
	pieces += [bone(head, foot, spec["width"], thick), bone(foot, flat(front), spec["width"] - 0.3, thick - 0.1), bone(head, tail, spec["width"] - 0.3, thick)]
	return pieces + [stud(q + out * (thick / 2 * INCH), out, 0.75) for q in (head, tail)], foot


def planing(leg, name, pivot, foot, arm_, strut_undo, rod):
	# The planing linkage's upper rod on a main leg (layout.gear legs main
	# castings rod), from the idler's foot on the post to the clamp on the
	# lower rod, which rides the arm: it turns and leans about the foot to
	# follow the clamp, its inner half drawing out of its outer as the arm
	# hangs in flight. `arm_`: the arm's turn from hanging, as it is built, to
	# standing, that turn's axis, its reach, the lower rod's ends and up, and
	# the arm's turn at a share of the swing up with the gear's steps it is told at
	shrink, lever, reach, front, back, up, risen, knots = arm_
	tie = clamped(front, back, up, rod)   # the clamp's eye, the arm hanging
	clamp = lambda turn: pivot + Matrix.Rotation(turn, 3, lever) @ (tie - pivot) - foot   # from the foot
	flat = lambda v: v - lever * v.dot(lever)
	still = strut_undo.to_3x3()
	drawn = lambda g: clamp(risen(1 - g))   # by the gear's drive
	arm = drawn(0.0)   # stowed, as its two halves are built
	run, length, reaches = arm.normalized(), arm.length / INCH, (clamp(0.0).length - arm.length) / INCH
	tilt = flat(arm).cross(lever).normalized()   # the lean's axis, square to the turn's and to the rod

	def turn(a, b):
		a, b = flat(a), flat(b)
		return math.atan2(lever.dot(a.cross(b)), a.dot(b))
	lean = lambda v: math.asin(v.normalized().dot(lever))
	u = lever.cross(run).normalized()
	v = run.cross(u)

	def bar(rows):
		return outward(loft([oval(foot + run * (x * INCH), u * (d / 2 * INCH), v * (d / 2 * INCH), 2.0, sides=14) for x, d in rows]))
	outer, inner = rod["upper"]
	# the outer half only as long as the inner's slide out of it needs, so it
	# ends clear of the lower rod, which it nears as the leg is pushed in: the
	# inner's end in it by 0.8 in hanging and past the foot's eye fully in
	top = FULLS[leg] / reach   # the arm's turn from hanging to fully in
	mouth = reaches + 0.8 + inner / 2 + length - clamp(top).length / INCH
	hinge = strut_undo @ foot
	# the gear's drive takes it from stowed, along the arm's schedule, to hanging, the
	# oleo's back to standing and on: each a turn about the arm's axis and a
	# lean across it, and the same of the inner half's slide
	steps, gears = [k / 20 for k in range(21)], sorted({k / 20 for k in range(21)} | set(knots))
	node(f"{leg}_tie_aim", parent=f"{leg}_strut", hinge=hinge)
	joint(f"{leg}_tie_aim", still @ lever, still @ arm, still @ -lever.cross(arm), "gear", [[g, round(-turn(arm, drawn(g)), 4)] for g in gears])
	node(f"{leg}_tie_turn", parent=f"{leg}_tie_aim", hinge=hinge)
	joint(f"{leg}_tie_turn", still @ lever, still @ arm, still @ lever.cross(arm), f"oleo.{name}", [[round(top * reach * k, 4), round(turn(clamp(0.0), clamp(top * k)), 4)] for k in steps])
	node(f"{leg}_tie_lean", parent=f"{leg}_tie_turn", hinge=hinge)
	joint(f"{leg}_tie_lean", still @ tilt, still @ arm, still @ lever, "gear", [[g, round(lean(drawn(g)) - lean(arm), 4)] for g in gears])
	node(f"{leg}_tie", parent=f"{leg}_tie_lean", hinge=hinge, paint="white",
		mesh=rested(merge([bar([(0.5, inner), (1.4, inner), (2.6, outer), (mouth - 0.1, outer), (mouth, outer - 0.12)]), cylinder(foot - lever * (0.62 * INCH), foot + lever * (0.62 * INCH), inner / 2 + 0.45, sides=16)]), strut_undo))
	joint(f"{leg}_tie", still @ tilt, still @ arm, still @ lever, f"oleo.{name}", [[round(top * reach * k, 4), round(lean(clamp(top * k)) - lean(clamp(0.0)), 4)] for k in steps])
	node(f"{leg}_tie_sleeve", parent=f"{leg}_tie", hinge=hinge)
	joint(f"{leg}_tie_sleeve", still @ run, still @ run, still @ run, "gear", [[g, round(drawn(g).length - arm.length, 4)] for g in gears], motion="slide")
	node(f"{leg}_tie_rod", parent=f"{leg}_tie_sleeve", hinge=hinge, mesh=rested(bar([(mouth - reaches - 0.8, inner), (length + 0.2, inner)]), strut_undo), paint="white")
	joint(f"{leg}_tie_rod", still @ run, still @ run, still @ run, f"oleo.{name}", [[round(top * reach * k, 4), round(clamp(top * k).length - clamp(0.0).length, 4)] for k in steps], motion="slide")


def main_members(skin, leg, name, side, out, pivot, trunnion, turning, fork, axis, swing, strut_undo, arm_):
	# A main leg's side brace and connecting link (layout.gear legs main,
	# layout.motion braces), each between a pin in the structure and a point
	# riding the leg, at each of the gear's steps. The leg turns about the
	# trunnion's axis, through `turning`, by the swing times one less the gear
	# (`trunnion` is the post's own top); the brace's halves,
	# the link and the bell crank hinge about axes along it, so that turn
	# keeps each in its plane square to the axis and their ends meet exactly
	m, b = LAYOUT["gear"]["legs"]["main"], LAYOUT["motion"]["braces"]["value"]
	fit = m["castings"]["fittings"]
	# solved at steps closing in on gear down, where the brace breaks from
	# straight and its halves' turns grow as the root of the foot's travel
	steps = sorted({round(k / 40, 6) for k in range(41)} | {round(1 - (k / 40) ** 2, 6) for k in range(41)})
	n = axis.normalized()

	def carry(p, t):
		return turning + Matrix.Rotation(swing * (1 - t), 3, n) @ (p - turning)

	def flat(v):
		return v - n * v.dot(n)

	def angle(u, v):
		u, v = flat(u), flat(v)
		return math.atan2(n.dot(u.cross(v)), u.dot(v))

	def on(start, direction, waterline):
		# where a line reaches a waterline (the model's z is up)
		return start + direction * ((waterline - 105.0) * INCH - start.z) / direction.z

	def meet(origin, target, first, second, sense):
		# where two members from origin and target meet, square to the axis:
		# first's length from origin, second's from target, in the plane, the
		# joint to one side
		q = flat(target - origin)
		d = min(q.length, first + second - 1e-9)
		x = (d * d + first * first - second * second) / (2 * d)
		h = math.sqrt(max(first * first - x * x, 0.0))
		u = q.normalized()
		return origin + u * x + n.cross(u) * (sense * h)

	# The side brace folds at its knee: its lower half from the bolt on the
	# post's lower casting up to the knee, which gear down stands where the
	# photos last see the brace (dvids4642471 shows its boss there, at the
	# bay's edge, the upper half going on up into the bay), and its upper
	# half from there to its pin in the structure (layout.motion braces side
	# pin, placed for room)
	bolt = at(m["brace"][1][0], m["brace"][1][1], side * m["brace"][1][2])
	knee = at(m["brace"][0][0], m["brace"][0][1], side * m["brace"][0][2])
	pin = at(b["side"]["pin"][0], b["side"]["pin"][1], side * b["side"]["pin"][2])
	rise = n * (knee - pin).dot(n)   # the knee's offset along the axis, which no turn changes
	upper, lower = flat(knee - pin).length, flat(bolt - knee).length
	bolts = [carry(bolt, t) for t in steps]
	radius = b["link"] / 2

	def folded(sense):
		return [meet(pin, q, upper, lower, sense) + rise for q in bolts]
	# the fold that stands the knee gear down where the photos see it
	knees = min((folded(sense) for sense in (1, -1)), key=lambda k: (k[-1] - knee).length)
	if (knees[-1] - knee).length > 0.01 * INCH:
		raise SystemExit(f"{leg} side brace: no fold stands its knee gear down where the photos see it ({(knees[-1] - knee).length / INCH:.2f} in off)")
	k0, q0 = knees[0], bolts[0]
	off = max((k + (q - k) - q).length for k, q in zip(knees, bolts))
	print(f"{leg} side brace: halves {(knee - pin).length / INCH:.1f} and {(bolt - knee).length / INCH:.1f} in, its knee turning {math.degrees(abs(angle(k0 - pin, knees[-1] - pin))):.0f} deg")
	# the knee's boss across the pin, on the lower half (layout.motion braces
	# side boss, dvids4642471 at the tube's 1.8 in), and the downlock spring
	# from it along the upper half on up into the bay, beside the tube on the
	# boss's face (side spring: its coil, its pitch and its length into the
	# bay, which no photo sees past the bay's edge)
	boss, sp = b["side"]["boss"], b["side"]["spring"]
	ends = [k0 - n * (boss[1] / 2 * INCH), k0 + n * (boss[1] / 2 * INCH)]
	upward = (pin - k0).normalized()
	beside = n * ((boss[1] / 2 - sp["diameter"] / 2) * INCH)
	coil = []
	count = int(sp["length"] / sp["pitch"])
	for k in range(count):
		a_ = k0 + beside + upward * ((boss[0] / 2 + k * sp["pitch"]) * INCH)
		coil.append(cylinder(a_, a_ + upward * (sp["pitch"] * INCH), sp["diameter"] / 2 if k % 2 == 0 else sp["diameter"] / 2 - 0.15, sides=8))
	node(f"{leg}_brace_upper", hinge=pin, mesh=merge([cylinder(pin, k0, radius)] + coil), paint="white")
	joint(f"{leg}_brace_upper", n, flat(k0 - pin), n.cross(flat(k0 - pin)), "gear", [[t, round(angle(k0 - pin, k - pin), 4)] for t, k in zip(steps, knees)])
	node(f"{leg}_brace", parent=f"{leg}_brace_upper", hinge=k0, mesh=merge([cylinder(k0, q0, radius), cylinder(ends[0], ends[1], boss[0] / 2, sides=16)]), paint="white")
	joint(f"{leg}_brace", n, flat(q0 - k0), n.cross(flat(q0 - k0)), "gear",
		[[t, round(angle(q0 - k0, q - k) - angle(k0 - pin, k - pin), 4)] for t, k, q in zip(steps, knees, bolts)])
	MARKS[f"brace_bolt_{name}"] = (q0, f"{leg}_brace")
	MARKS[f"brace_knee_{name}"] = (k0, f"{leg}_brace")
	# the side brace's end fittings (layout.motion braces side fitting, its
	# fork in dvids8678626 and dvids8678629), riding the lower half on their own
	# node so the brace's tube still ends on its bolt: the fork's two cheeks
	# straddling the post's lug either side of its boss, each an eye round
	# the bolt tapering into the tube, square to the bolt, a yoke joining
	# them to the tube, the bolt's pin hollow and standing proud of the
	# cheeks. The knee takes no boss wider than its tubes: stowed, the post
	# lies against its pin's axis
	f_ = b["side"]["fitting"]
	# the foot is a universal joint (layout.motion braces side foot,
	# dvids8678626): the fork's pin square to the brace and to the foot's bolt,
	# which runs down through a spool turning in the post's clevis; through
	# the stroke the fork rolls on the brace and the spool on its bolt to keep
	# the pin so, the brace's fold staying about the trunnion's axis. Each
	# step's pin in the post's own frame (the post gear down), then at rest
	ft = b["side"]["foot"]
	down_ = Vector((-ft["bolt"][0], -side * ft["bolt"][2], ft["bolt"][1])).normalized()
	pins = []
	for t, k_, q_ in zip(steps, knees, bolts):
		p_ = down_.cross(Matrix.Rotation(swing * (1 - t), 3, n).inverted() @ (k_ - q_)).normalized()
		pins.append(-p_ if pins and p_.dot(pins[-1]) < 0 else p_)
	rest_ = Matrix.Rotation(swing, 3, n)
	pin = (rest_ @ pins[0]).normalized()
	d = (k0 - q0) - pin * (k0 - q0).dot(pin)
	d = d.normalized()
	e = pin.cross(d).normalized()
	outline = hull([(f_["eye"] / 2 * math.cos(a), f_["eye"] / 2 * math.sin(a)) for a in (2 * math.pi * k / 20 for k in range(20))] +
		[(f_["length"], -radius), (f_["length"], radius)])
	flat_ = [q0 + (d * x + e * y) * INCH for x, y in outline]
	face_ = LUG + 0.05   # each cheek's inner face, just clear of the lug's boss
	# the post's axis level with the bolt: the cheek on its side is the inner
	axis_ = (fork - trunnion).normalized()
	root = trunnion + axis_ * (bolt - trunnion).dot(axis_)
	inner = math.copysign(1.0, (carry(root, 0) - q0).dot(pin))
	pieces = []
	for k in (-1, 1):
		ring_ = [q + pin * (k * face_ * INCH) for q in flat_]
		pieces.append(filleted(extruded(ring_ if k > 0 else ring_[::-1], pin * (k * f_["cheek"] * INCH)), 0.12))
		# the pin hollow at its outer end and with a round head at its inner (dvids8678626)
		end_ = q0 + pin * (k * (face_ + f_["cheek"]) * INCH)
		pieces.append(stud(end_, pin * k, fit["pin"][0]) if k == inner else hollow(end_, pin * k, fit["pin"]))
	wide_ = face_ + f_["cheek"]
	pieces.append(outward(loft([oval(q0 + d * (x * INCH), e * (a * INCH), pin * (b * INCH), p, sides=20) for x, a, b, p in (
		(f_["length"] - 1.0, radius * 0.8, wide_ * 0.8, 3.0), (f_["length"] - 0.7, radius * 1.1, wide_, 3.0), (f_["length"] - 0.1, radius * 1.15, wide_ * 0.97, 2.6), (f_["length"] + 0.5, radius * 1.12, wide_ * 0.75, 2.2), (f_["length"] + 1.0, radius * 1.05, radius * 1.05, 2.0))])))
	node(f"{leg}_brace_fittings", parent=f"{leg}_brace", hinge=k0, mesh=merge(pieces), paint="white")
	# the fork's roll on the brace's axis at each step: from where the brace's
	# fold alone carries its pin to where the joint wants it
	along_ = (q0 - k0).normalized()
	rolls = []
	for t, k_, q_, p_ in zip(steps, knees, bolts, pins):
		carried_ = Matrix.Rotation(angle(q0 - k0, q_ - k_), 3, n) @ pin
		wanted = Matrix.Rotation(swing * (1 - t), 3, n) @ p_
		axis_t = (q_ - k_).normalized()
		rolls.append(math.atan2(axis_t.dot(carried_.cross(wanted)), carried_.dot(wanted)))
	joint(f"{leg}_brace_fittings", along_, pin, along_.cross(pin), "gear", [[t, round(r_, 4)] for t, r_ in zip(steps, rolls)])
	# the spool: its block between the fork's cheeks, bored for the pin, its
	# neck between them down to the clevis's upper lug, and its body on down
	# to the lower, turning on the foot's bolt with the pin
	(l0_, _), (m0_, _) = ft["lugs"]
	bolt_rest = rest_ @ down_
	node(f"{leg}_spool", parent=f"{leg}_strut", hinge=q0, mesh=merge([cylinder(q0 - pin * (LUG * INCH), q0 + pin * (LUG * INCH), 1.2),
		cylinder(q0, q0 + bolt_rest * (l0_ * INCH), LUG - 0.1), cylinder(q0 + bolt_rest * (l0_ * INCH), q0 + bolt_rest * (m0_ * INCH), ft["spool"] / 2)]), paint="white")
	joint(f"{leg}_spool", bolt_rest, pin, bolt_rest.cross(pin), "gear",
		[[t, round(math.atan2(down_.dot(pins[0].cross(p_)), pins[0].dot(p_)), 4)] for t, p_ in zip(steps, pins)])
	# The connecting link, rigid, from its pin in the structure down its axis
	# to the bell crank's pin; the crank, on a bracket off the arm's pivot
	# boss with its arm square to the link, turns to hold the link's length
	# as the leg swings (the turn the planing link carries to the axle)
	link = m["link"]
	direction = Vector((-link["direction"][0], -side * link["direction"][2], link["direction"][1])).normalized()
	through = at(link["through"][0], link["through"][1], side * link["through"][2])
	top, crank_pin = on(through, direction, b["connecting"]["pin"]), on(through, direction, b["connecting"]["crank"])
	across = n.cross(flat(direction)).normalized()
	if (crank_pin + across - pivot).length > (crank_pin - across - pivot).length:
		across = -across   # toward the arm's pivot
	centre = crank_pin + across * (b["connecting"]["arm"] * INCH)
	length, height = flat(top - crank_pin).length, (top - crank_pin).dot(n)

	def held(t, guess):
		# the crank's turn that holds the link's length at gear t: of the two,
		# the one nearer a guess
		reach = flat(carry(centre, t) - top)
		crank = Matrix.Rotation(swing * (1 - t), 3, n) @ flat(crank_pin - centre)
		share = (length ** 2 - reach.length_squared - crank.length_squared) / (2 * reach.length * crank.length)
		if abs(share) > 1:
			raise SystemExit(f"{leg} connecting link: the crank cannot hold its length at gear {t}")
		turns = [angle(crank, reach) + sign * math.acos(share) for sign in (1, -1)]
		return min((guess + math.remainder(phi - guess, 2 * math.pi) for phi in turns), key=lambda phi: abs(phi - guess))
	phis = [0.0]
	for t in reversed(steps[:-1]):
		phis.append(held(t, phis[-1]))
	phis = list(reversed(phis))   # by step, gear 0 to 1
	pins = [carry(centre + Matrix.Rotation(phi, 3, n) @ (crank_pin - centre), t) for t, phi in zip(steps, phis)]
	print(f"{leg} connecting link: {(top - crank_pin).length / INCH:.1f} in, its crank's arm {(crank_pin - centre).length / INCH:.1f} in turning {math.degrees(max(phis) - min(phis)):.1f} deg")
	# the link as dvids8678626 shows it: a white sleeve from its pin down to
	# the polished rod, which runs between the collars the photos mark
	# (layout.gear legs main link collars), a lock collar at each of its
	# ends, and a white rod end on down to the crank's pin, where the crank's
	# bolt head covers it (layout.braces connecting)
	k_ = b["connecting"]
	run = (pins[0] - top).normalized()
	upper, lower = (top + run * (on(through, direction, link["collars"][i][1]) - top).length for i in (0, 1))
	lock, thick = k_["collar"]
	node(f"{leg}_link", hinge=top, mesh=merge([cylinder(top, upper, k_["sleeve"] / 2, sides=12),
		finished(cylinder(upper, lower, k_["rod"] / 2, sides=10), "chrome"),
		cylinder(lower, pins[0], k_["end"] / 2, sides=10)] +
		[cylinder(q - run * (thick / 2 * INCH), q + run * (thick / 2 * INCH), lock / 2, sides=12) for q in (upper, lower)]), paint="white")
	joint(f"{leg}_link", n, flat(pins[0] - top), n.cross(flat(pins[0] - top)), "gear", [[t, round(angle(pins[0] - top, p - top), 4)] for t, p in zip(steps, pins)])
	collar = (on(through, direction, link["collars"][0][1]) - top).length
	MARKS[f"link_collar_{name}"] = (top + (pins[0] - top).normalized() * collar, f"{leg}_link")
	# the crank: a bar from its boss to the link's pin, riding the leg, at
	# rest turned as with the gear stowed
	rest_pin = centre + Matrix.Rotation(phis[0], 3, n) @ (crank_pin - centre)
	node(f"{leg}_crank", parent=f"{leg}_strut", hinge=strut_undo @ centre,
		mesh=rested(merge([outward(loft([oval(centre.lerp(rest_pin, f_), n * (t_ * INCH), n.cross(rest_pin - centre).normalized() * (w_ * INCH), 2.4, sides=16) for f_, t_, w_ in ((-0.12, 0.45, 0.7), (0.0, 0.55, 0.95), (0.3, 0.5, 0.7), (0.75, 0.42, 0.5), (1.0, 0.45, 0.65), (1.14, 0.35, 0.5))])),
			cylinder(centre - n * (0.8 * INCH), centre + n * (0.8 * INCH), 1.1, sides=20)] +
			[stud(q + n * (k * e * INCH), n * k, fit["bolt"]) for q, e in ((centre, 0.8), (rest_pin, 0.5)) for k in (-1, 1)]), strut_undo), paint="white")
	arm = strut_undo.to_3x3() @ flat(rest_pin - centre)
	joint(f"{leg}_crank", n, arm, n.cross(arm), "gear", [[t, round(phi - phis[0], 4)] for t, phi in zip(steps, phis)])
	# the post's lower casting's fittings, riding the post: under the fork the
	# clevis the brace's foot turns in (layout.motion braces side foot,
	# dvids8678626), two lugs off the post either side of the spool, the
	# bolt's thread, castellated nut and end under the lower lug; and the
	# crank's bracket from the pivot boss (within its length, gear()) out to
	# the crank's pin
	def along(x):
		return bolt + down_ * (x * INCH)
	ends_ = []
	for top_, bottom_ in ft["lugs"]:
		# each lug a plate square to the bolt from the post's axis out round the
		# bolt, as wide as the spool and a little more
		q = along(top_)
		home = trunnion + axis_ * (q - trunnion).dot(axis_)
		e1 = ((home - q) - down_ * (home - q).dot(down_))
		reach_, e1 = e1.length / INCH, e1.normalized()
		e2 = down_.cross(e1)
		r = ft["spool"] / 2 + 0.3
		ring_ = [q + (e1 * math.cos(t) + e2 * math.sin(t)) * (r * INCH) for t in (math.pi / 2 + math.pi * k / 12 for k in range(13))]
		ring_ += [q + (e1 * reach_ - e2 * r) * INCH, q + (e1 * reach_ + e2 * r) * INCH]
		ends_.append(filleted(outward(extruded(ring_, down_ * ((bottom_ - top_) * INCH))), 0.2))
	_, (_, b1) = ft["lugs"]
	across, n0, n1 = ft["nut"]
	side_ = down_.orthogonal().normalized()
	over_ = down_.cross(side_)
	dome = [(n1 - 0.1, 1.0), (n1 + (ft["end"][1] - n1) * 0.55, 1.0), (n1 + (ft["end"][1] - n1) * 0.8, 0.82), (n1 + (ft["end"][1] - n1) * 0.95, 0.45), (ft["end"][1], 0.1)]
	ends_ += [cylinder(along(b1), along(n0), ft["spool"] / 2 - 0.4, sides=20), serrated(along(n0), along(n1), across / 2 - 0.15, across / 2 + 0.05, teeth=14),
		outward(loft([oval(along(x), side_ * (r * ft["end"][0] / 2 * INCH), over_ * (r * ft["end"][0] / 2 * INCH), 2.0, sides=16) for x, r in dome]))]
	shrink, lever, _, front, _, _, _, _ = arm_
	mount, foot = crank_mount(centre, pivot, fork, trunnion, out, pivot + Matrix.Rotation(shrink, 3, lever) @ (front - pivot), m["castings"])
	node(f"{leg}_casting", parent=f"{leg}_strut", hinge=strut_undo @ centre, mesh=rested(merge(ends_ + mount), strut_undo), paint="white")
	planing(leg, name, pivot, foot, arm_, strut_undo, m["castings"]["rod"])


def gear():
	# The landing gear, built extended on the measured axles (facts.json
	# layout.gear: the photos put them level, so the jet sits a little nose
	# down on its smaller nose tyres) and stored stowed, as the contract rests
	# it. The legs and the doors stand where the photos put them (layout.gear
	# legs and doors); NATOPS 2.10.1 has the main gear retract aft into the
	# fuselage and the nose gear forward; the stowed poses are chosen to lie
	# inside the skin (check.py, shape.stowed).
	g = LAYOUT["gear"]
	legs, doors = g["legs"], g["doors"]
	main_r, nose_r = g["tyres"]["main"]["diameter"] / 2, g["tyres"]["nose"]["diameter"] / 2
	offset = g["spacing"] / 2   # each nose wheel's centre off the centreline
	down = [[0, 0], [1, 1]]
	belly = built(["fuselage"])
	m = legs["main"]
	for side in (-1, 1):
		name = side_name(side)
		leg = f"gear_{name}"
		out = Vector((0, -side, 0))   # outboard
		axle = at(g["main"], g["axles"]["main"], side * g["track"] / 2)
		top = at(m["top"][0], m["top"][1], side * m["top"][2])
		pivot = at(m["pivot"][0], m["pivot"][1], side * m["pivot"][2])
		# the post runs from where the photos see it leave the airframe down to
		# the middle of the fork, and 8 in further up its axis, inside the nacelle
		fork = at(m["foot"][0], m["foot"][1], side * m["foot"][2])
		extended = (fork - top).normalized()
		trunnion = top - extended * (8.0 * INCH)
		# Stowed as Grandmont 2009 has the mechanism (layout.motion stowed):
		# the whole leg turns about one trunnion axis, never about its post,
		# through a point the facts give; the shrink link draws the shock
		# absorber in, turning the trailing arm up about its pivot; the axle
		# and wheel turn about the arm's own tube at its end, both on the
		# schedules the take-off photos show. The facts give the left leg in stations,
		# waterlines and buttlines, the right its mirror; the model's frame
		# reflects them, so an axis (a, b, c) there is (a, c, -b) here
		stow = LAYOUT["motion"]["stowed"]["value"]["main"]

		def turned(v):
			x, w, b = v if side < 0 else (-v[0], -v[1], v[2])
			return Vector((x, b, -w)).normalized()
		turning = at(stow["trunnion"][0], stow["trunnion"][1], side * stow["trunnion"][2])   # the point the leg turns about
		face = axle - out * (g["tyres"]["main"]["width"] / 2 * INCH)
		shock = m["shock"]
		# the shock turns about its top pin, the boss on the post's top casting
		# where it meets the skin (layout.gear legs main shock ends)
		shock_top, eye = (at(f, w, side * b) for f, w, b in shock["ends"])
		# the arm's ends: its root inside the pivot's barrel and its tip, where
		# the axle's housing begins, the shock's eye on a lug on its top
		tip, root = (at(m["arm"][k][0], m["arm"][k][1], side * m["arm"][k][2]) for k in ("tip", "root"))
		reach = (face - pivot).length
		lever = out if out.cross(face - pivot).dot(UP) > 0 else -out
		# The leg hangs in flight with the shock absorber out by its whole
		# stroke (layout.motion stowed main shrink): the photos' stance on the
		# ground is the shock pushed in by the stroke, and the arm drooping
		# below it in flight is checked against the approach photos'
		# (layout.gear legs main droop). The leg is built drooped, as it rests
		# relative to the post; the oleo drive pushes the arm back up onto the
		# ground (the stance the photos show is the droop's worth of it), and
		# the shrink link draws the shock in as the leg retracts, as far as its
		# schedule has it
		length, lo, hi = (eye - shock_top).length, 0.0, 1.6
		for _ in range(60):
			mid = (lo + hi) / 2
			lo, hi = (mid, hi) if (pivot + Matrix.Rotation(-mid, 3, lever) @ (eye - pivot) - shock_top).length < length + stow["shrink"] * INCH else (lo, mid)
		shrink = (lo + hi) / 2
		DROOPS[leg] = (shrink, reach)
		hang = Matrix.Rotation(-shrink, 3, lever)
		standing = eye
		eye, tip, root, face, axle = (pivot + hang @ (v - pivot) for v in (eye, tip, root, face, axle))
		hanging = (eye - shock_top).length   # the shock absorber's length in flight
		swing = math.radians(stow["swing"])
		# the arm's turn up from hanging and the wheel's about the arm, at a
		# share of the swing up
		risen, turned_ = ((lambda up, rows=stow["schedule"][k]: math.radians(settled(rows, up))) for k in ("arm", "wheel"))
		knots = sorted({k / 40 for k in range(41)} | {round(1 - row[0], 4) for k in ("arm", "wheel") for row in stow["schedule"][k]})   # on the gear's drive, stowed to down
		drawn = Matrix.Rotation(risen(1.0), 3, lever)
		# the axle's turn axis, which the facts give with the arm at its
		# standing angle, as it lies with the arm hanging
		turn_axis = hang @ turned(stow["turn"])
		frames = chain([(turning, turned(stow["axis"]), -swing), (pivot, lever, -risen(1.0)), (tip, turn_axis, -turned_(1.0))])
		strut_undo, shrink_undo, axle_undo = (f[2] for f in frames)
		lugs = fork_pin(pivot, extended, out, m["castings"]["fork"])   # the arm's pin's two ends, outboard and inboard
		boss = cylinder(*lugs, 1.9, sides=20)
		# The post's castings (layout.gear legs main castings, read off the
		# close-ups dvids8678626 and dvids8678629): the head where it leaves
		# the airframe, wider than the post and chamfered to it; two clamp
		# bands; the lower casting flaring from the post down to the fork,
		# whose cheeks hold the pivot boss's ends; and the clevis aft and
		# outboard of the head holding the shock absorber's top, its cheeks
		# square to the axis the shock turns about (the plane through its lug
		# and its eye hanging and standing)
		c = m["castings"]
		post_r = m["post"] / 2
		head = top + extended * (c["head"]["length"] * INCH)
		flare = top + extended * (c["flare"]["from"] * INCH)
		pieces = [cylinder(trunnion, flare + extended * (0.2 * INCH), post_r, sides=24), boss,   # the post down into the lower casting's top, which carries it on to the fork
			cylinder(top - extended * (1.0 * INCH), head, c["head"]["diameter"] / 2, sides=24),
			cylinder(head, head + extended * (1.0 * INCH), c["head"]["diameter"] / 2, post_r, sides=24),
			casting(flare, fork - extended * (c["fork"]["crown"] * INCH), out, post_r, c["flare"])] + fork_arms(pivot, extended, out, c["fork"])
		fit = c["fittings"]
		for band in c["bands"]:
			at_ = top + extended * (band * INCH)
			pieces.append(cylinder(at_ - extended * (0.35 * INCH), at_ + extended * (0.35 * INCH), post_r + 0.12, sides=24))
		# the hose looping out of the fork's crown and under the barrel
		pieces.append(finished(hose([pivot + (out * b_ + extended * d_ + FORWARD * x_) * INCH for x_, d_, b_ in c["fork"]["hose"]["points"]], c["fork"]["hose"]["diameter"]), "rubber"))
		lug_axis = (eye - shock_top).cross(standing - shock_top).normalized()
		near_ = top + extended * (shock_top - top).dot(extended)
		reach_ = (near_ - shock_top) - lug_axis * (near_ - shock_top).dot(lug_axis)
		toward_ = reach_.normalized()
		across_ = toward_.cross(lug_axis)
		into = reach_.length - (post_r - 1.0) * INCH
		for k in (-1, 1):
			# the inboard cheek runs to the post; the outboard is a lug round
			# the pin, the connecting link passing outboard of the casting
			# between them (dvids8678626)
			o = lug_axis * (k * 1.65 * INCH)
			length = into if o.dot(out) < 0 else 1.0 * INCH
			pieces.append(filleted(slab([shock_top + o - across_ * (1.6 * INCH), shock_top + o + across_ * (1.6 * INCH), shock_top + o + toward_ * length + across_ * (1.6 + 0.6 * length / into) * INCH, shock_top + o + toward_ * length - across_ * (1.6 + 0.6 * length / into) * INCH], 0.8), min(fit["round"], 0.32)))
		pieces.append(cylinder(shock_top - lug_axis * (2.0 * INCH), shock_top + lug_axis * (2.0 * INCH), 0.9, sides=10))
		# hollow, like the pivot's, standing proud of the cheeks' faces
		# (fittings pin, dvids8678626)
		pieces += [hollow(shock_top + lug_axis * (k * 2.05 * INCH), lug_axis * k, fit["pin"]) for k in (-1, 1)]
		# the tie-down: a lug out of the post's front under its head, turned a
		# little outboard, and its ring hanging from the lug's eye in the
		# lug's plane
		td = c["tiedown"]
		ahead = FORWARD - extended * FORWARD.dot(extended)
		outward_ = out - extended * out.dot(extended)
		ahead = (ahead.normalized() * math.cos(math.radians(td["turn"])) + outward_.normalized() * math.sin(math.radians(td["turn"]))).normalized()
		depth_, reach_lug, thick = td["lug"]
		base = top + extended * (td["at"] * INCH) + ahead * ((post_r - 0.3) * INCH)
		pieces.append(slab([base - extended * (depth_ / 2 * INCH), base + extended * (depth_ / 2 * INCH),
			base + ahead * (reach_lug * INCH) + extended * (depth_ / 2 * INCH), base + ahead * (reach_lug * INCH) - extended * (depth_ / 2 * INCH)], thick))
		across_ring, stock = td["ring"]
		eye_ = base + ahead * ((reach_lug - 0.5) * INCH)
		pieces.append(ring(eye_ + extended * ((across_ring / 2 - stock / 2) * INCH), ahead.cross(extended), across_ring / 2 - stock / 2, stock))
		node(f"{leg}_strut", hinge=turning, mesh=rested(merge(pieces), strut_undo), paint="white")
		stowed_post = strut_undo.to_3x3() @ extended
		joint(f"{leg}_strut", frames[0][1], stowed_post, extended, "gear", [[0, 0], [1, round(swing, 4)]])
		# the shrink link's turn of the arm, and the leg's own compression on
		# the ground (the oleo drive's metres over the arm's length) below it
		node(f"{leg}_shrink", parent=f"{leg}_strut", hinge=frames[1][0])
		rest_turn = shrink_undo.to_3x3()
		joint(f"{leg}_shrink", frames[1][1], rest_turn @ (tip - pivot), strut_undo.to_3x3() @ (tip - pivot), "gear", [[g_, round(risen(1.0) - risen(1 - g_), 4)] for g_ in knots])
		# the trailing arm: its sleeve round the pivot boss between the fork's
		# cheeks, the tapered arm aft to the eye with a flange part-way, and
		# the brake line along its top, in its coiled guard over its aft part
		a_ = c["arm"]
		# its own directions, square to it: outboard, and up as it stands on the
		# ground (the leg hangs about a lateral pin and the arm runs outboard, so
		# hanging, the way nearest up is rolled round it from that)
		along = (tip - root).normalized()
		across = (out - along * out.dot(along)).normalized()
		upward = along.cross(across)
		upward = upward if upward.dot(UP) > 0 else -upward
		run_ = (lugs[1] - lugs[0]).normalized()   # its barrel, on the pin between the fork's lugs
		clear = [(c["fork"]["arms"][k][0][2] + a_["barrel"]["gap"]) * INCH for k in ("outer", "inner")]
		arm_pieces = [cylinder(lugs[0] + run_ * clear[0], lugs[1] - run_ * clear[1], a_["barrel"]["diameter"] / 2, sides=24)] + trailing_arm(root, tip, out, a_)
		# the brake line in its coiled guard along the arm's outboard shoulder
		line_ = c["line"]
		guard = [root + along * (x * INCH) + (upward * line_["up"] + across * line_["outboard"]) * INCH for x in line_["from"]]
		arm_pieces.append(finished(serrated_run(guard[0], guard[1], line_["diameter"], line_["pitch"]), "rubber"))
		# the lug on the arm's top that carries the shock's eye: a plate from
		# the arm up to the eye, square to the axis the shock turns about, and
		# the eye's boss on it
		below = root + along * (eye - root).dot(along)
		arm_pieces.append(filleted(slab([below - along * (1.8 * INCH), below + along * (1.8 * INCH), eye + along * (1.1 * INCH), eye - along * (1.1 * INCH)], 1.0), min(fit["round"], 0.4)))
		arm_pieces.append(cylinder(eye - lug_axis * (1.2 * INCH), eye + lug_axis * (1.2 * INCH), 1.1, sides=12))
		node(f"{leg}_oleo", parent=f"{leg}_shrink", hinge=frames[1][0], mesh=rested(merge(arm_pieces), shrink_undo), paint="white")
		joint(f"{leg}_oleo", rest_turn @ lever, rest_turn @ (face - pivot), rest_turn @ UP, f"oleo.{name}", [[0, 0], [2, round(2 / reach, 4)]])   # a key past any stroke's end: the drive holds at the last
		# the planing rod above the arm (dvids8678626), riding it from a pin
		# on the pivot boss's axis outboard of the fork's cheek to the axle's
		# fitting over the arm's tip, outboard of the shock's eye (user,
		# 2026-11-14: so the arm's droop never parts it from either end); an
		# eye round each pin
		r_ = c["rod"]
		front = pivot + out * (r_["front"] * INCH) + (along * r_["eye"][0] + upward * r_["eye"][1]) * INCH
		back = tip + upward * (r_["back"][0] * INCH) + across * (r_["back"][1] * INCH)
		node(f"{leg}_rod", parent=f"{leg}_oleo", hinge=frames[1][0], mesh=rested(merge(planing_rod(front, back, upward, r_) +
			[cylinder(front - out * (0.45 * INCH), front + out * (0.45 * INCH), r_["diameters"][0] / 2 + 0.3, sides=14), stud(front + out * (0.45 * INCH), out, 0.6),
			cylinder(back - out * (0.4 * INCH), back + out * (0.4 * INCH), r_["diameters"][0] / 2 + 0.3, sides=14),
			# the bracket up from the arm's end that holds its far end (dvids9820782)
			outward(loft([oval((tip - along * (1.2 * INCH)).lerp(back, k), along * (a * INCH), across * (b * INCH), 3.0, sides=16) for k, a, b in ((0.0, 1.5, 1.0), (0.3, 1.2, 0.7), (0.8, 0.75, 0.45), (1.0, 0.8, 0.45), (1.1, 0.4, 0.3))]))]), shrink_undo), paint="white")
		# the axle's housing, from the arm's end round an elbow into the wheel,
		# dark beside the arm (dvids8842278, dvids9393266), turning with the
		# wheel on it
		node(f"{leg}_axle", parent=f"{leg}_oleo", hinge=frames[2][0], mesh=rested(finished(merge(axle_housing(tip, along, face, out, a_["housing"])), "rubber"), axle_undo), paint="white")
		joint(f"{leg}_axle", frames[2][1], axle_undo.to_3x3() @ (axle - tip), shrink_undo.to_3x3() @ (axle - tip), "gear", [[g_, round(turned_(1.0) - turned_(1 - g_), 4)] for g_ in knots])
		wheel_turn = axle_undo.to_3x3()
		node(f"{leg}_wheel", parent=f"{leg}_axle", hinge=axle_undo @ axle,
			mesh=rested(tyre(axle, out, main_r, g["tyres"]["main"]["width"], g["tyres"]["main"]["hub"], "hub", grooves=g["tyres"]["main"]["grooves"],
				face=g["tyres"]["main"]["face"], outer=1, brake=g["tyres"]["main"]["brake"], sides=48, bulge=g["tyres"]["bulge"], stance=(hang @ FORWARD, hang @ UP)), axle_undo))
		# the hub's outer face, where a photo shows the wheel's centre
		MARKS[f"axle_main_{name}"] = (axle_undo @ (axle + out * (g["tyres"]["main"]["width"] * 0.35 * INCH)), f"{leg}_wheel")
		# its centre, where a head-on photo shows the middle of the tyre
		MARKS[f"wheel_main_{name}"] = (axle_undo @ axle, f"{leg}_wheel")
		joint(f"{leg}_wheel", wheel_turn @ out, Vector((0, 0, -1)), FORWARD, f"wheel.{name}", IDENTITY)
		# the shock absorber, from a lug on the post's top casting down to an
		# eye on the arm: as the shrink link draws the arm up its body turns
		# about the lug to follow the eye and a sleeve slides its can up over
		# the body (the gear drive); on the ground the leg's compression does
		# the same (the oleo drive; the two never move at once)
		arm = eye - shock_top
		drawn_eye = pivot + drawn @ (eye - pivot)

		def toward(e, ref, axis):
			# the turn about `axis` that aims the body from ref at e, in the
			# plane square to the axis
			a, c = ref - axis * ref.dot(axis), (e - shock_top) - axis * (e - shock_top).dot(axis)
			return math.atan2(axis.dot(a.cross(c)), a.dot(c))
		bend_in = arm.cross(drawn_eye - shock_top).normalized()
		aim_in = Matrix.Translation(shock_top) @ Matrix.Rotation(toward(drawn_eye, arm, bend_in), 4, bend_in) @ Matrix.Translation(-shock_top)
		body_undo = strut_undo @ aim_in
		body_turn = body_undo.to_3x3()
		steps = sorted({k / 40 for k in range(41)} | set(knots))
		eyes_in = [pivot + Matrix.Rotation(risen(1 - g_), 3, lever) @ (eye - pivot) for g_ in steps]
		node(f"{leg}_shock_aim", parent=f"{leg}_strut", hinge=strut_undo @ shock_top)
		aims = [toward(e, drawn_eye - shock_top, bend_in) for e in eyes_in]
		aim_keys = [[g_, round(math.copysign(1.0, aims[-1]) * a_k, 4)] for g_, a_k in zip(steps, aims)]
		joint(f"{leg}_shock_aim", strut_undo.to_3x3() @ bend_in, body_turn @ arm, strut_undo.to_3x3() @ arm, "gear", aim_keys)
		# the eye swings round the arm's pivot, out of the plane square to that
		# turn's axis (the pin stands to one side of the arm), so after each
		# turn the body leans across onto the eye about the axis square to it
		# and to the turn's
		lean_axis = arm.cross(bend_in).normalized()

		def lean(e):
			return math.asin(max(-1.0, min(1.0, (e - shock_top).normalized().dot(bend_in))))
		node(f"{leg}_shock_lean", parent=f"{leg}_shock_aim", hinge=strut_undo @ shock_top)
		joint(f"{leg}_shock_lean", body_turn @ lean_axis, body_turn @ arm, body_turn @ bend_in, "gear", [[g_, round(lean(e), 4)] for g_, e in zip(steps, eyes_in)])
		# the can as long as the photos show it standing, from the collar to the
		# eye, closed by the eye's 1.5 in at its end, carries the polished
		# piston up through the collar into the white upper cylinder, which
		# runs on up its line past the pin into the bay (layout.gear legs main
		# shock hidden): out by the 12 in stroke in flight the piston keeps an
		# inch inside the cylinder. The leg is fully in with the shock pushed
		# its reserve past standing (the oleo drive's full, metres at the arm's
		# reach, which the points file gives the engine as the most it may push
		# the leg in); from where the piston's top comes within half an inch of
		# the cylinder's it stays there, the can coming on up over its foot
		sc = c["shock"]
		hidden = shock["hidden"] * INCH
		standing_length = (standing - shock_top).length
		can_length = standing_length * (1 - shock["collar"])
		cap_reach = hidden + sc["cap"][1] * INCH   # the upper cylinder's end, down from its top
		piston_top = cap_reach - (hanging - standing_length) - 1.0 * INCH   # standing, down from the cylinder's top
		stopped = standing_length - (piston_top - 0.5 * INCH)   # the pin to the eye as the piston's top stops

		def pushed(length):
			# the oleo drive that brings the pin and the eye this near, past standing
			lo, hi = shrink, shrink + 1.0
			for _ in range(60):
				mid = (lo + hi) / 2
				lo, hi = (mid, hi) if (pivot + Matrix.Rotation(mid, 3, lever) @ (eye - pivot) - shock_top).length > length else (lo, mid)
			return (lo + hi) / 2 * reach
		FULLS[leg] = pushed(standing_length - shock["reserve"] * INCH)
		# the oleo drive, m: up from hanging past the standing stance to the
		# stroke's end; the body turns about one axis square to the plane
		# through the lug and the eye hanging and standing, the shrink link's
		# plane too, so both drives aim it along it
		travel = [round(0.05 * k, 2) for k in range(int(FULLS[leg] / 0.05) + 1) if 0.05 * k < FULLS[leg] - 0.01] + [round(FULLS[leg], 4)]
		eyes = [pivot + Matrix.Rotation(d / reach, 3, lever) @ (eye - pivot) for d in travel]
		bend = bend_in if bend_in.cross(arm).dot(drawn_eye - eye) > 0 else -bend_in
		collar = eye - arm.normalized() * can_length
		body, can = (w / 2 for w in shock["diameters"])
		# the shock's top: its eye on the clevis's pin, the white upper cylinder
		# from inside the bay down past the pin to its visible cap's end, the
		# red band on the cap
		down_ = arm.normalized()
		crown = shock_top - down_ * hidden
		cap_end = crown + down_ * cap_reach
		# the cap: the upper cylinder widening to it by the pin, its rim rounded
		# into the neck below
		u_ = down_.orthogonal().normalized()
		v_ = down_.cross(u_)
		wide_, slim_ = sc["cap"][0] / 2, sc["cap"][0] / 2 - 0.5
		# (its hidden top's rim rounded, clear of the skin with the leg stowed)
		shock_cap = [(crown, slim_ - 0.7), (crown + down_ * (0.2 * INCH), slim_ - 0.25), (crown + down_ * (0.6 * INCH), slim_), (cap_end - down_ * ((sc["cap"][2] + 0.6) * INCH), slim_), (cap_end - down_ * (sc["cap"][2] * INCH), wide_),
			(cap_end - down_ * (0.45 * INCH), wide_), (cap_end - down_ * (0.12 * INCH), wide_ - 0.18), (cap_end, wide_ - 0.5)]
		top_pieces = [cylinder(shock_top - lug_axis * (1.25 * INCH), shock_top + lug_axis * (1.25 * INCH), 1.6, sides=12),
			outward(loft([oval(q_, u_ * (r_ * INCH), v_ * (r_ * INCH), 2.0, sides=32) for q_, r_ in shock_cap]))]
		# the red label on the cap, a patch bent round it on its outboard face
		label = sc["label"]
		facing = (out - down_ * out.dot(down_)).normalized()
		aside = down_.cross(facing)
		aside = aside if aside.dot(FORWARD) < 0 else -aside
		r_ = (sc["cap"][0] / 2 + 0.03) * INCH
		turns = [math.radians(label["turn"] + label["span"] * (k / 6 - 0.5)) for k in range(7)]
		outer_ = [facing * (r_ * math.cos(t)) + aside * (r_ * math.sin(t)) for t in turns]
		(l0, l1) = label["down"]
		rows_ = [[shock_top + down_ * (d * INCH) + v * g for v in outer_] for d, g in ((l0, 1.0), (l1, 1.0), (l1, 0.97), (l0, 0.97))]
		top_pieces.append(finished(outward(loft([[row[k] for row in rows_] for k in range(7)])), "red"))
		node(f"{leg}_shock_turn", parent=f"{leg}_shock_lean", hinge=strut_undo @ shock_top)
		joint(f"{leg}_shock_turn", body_turn @ bend, body_turn @ arm, body_turn @ (eyes[-1] - eye), f"oleo.{name}",
			[[d, round(toward(e, arm, bend), 4)] for d, e in zip(travel, eyes)])
		node(f"{leg}_shock", parent=f"{leg}_shock_turn", hinge=strut_undo @ shock_top, mesh=rested(merge(top_pieces), body_undo), paint="white")
		joint(f"{leg}_shock", body_turn @ lean_axis, body_turn @ arm, body_turn @ bend_in, f"oleo.{name}", [[d, round(lean(e), 4)] for d, e in zip(travel, eyes)])
		# the can drawn up the body by the shrink at rest, the sleeve letting it
		# back down as the arm lowers
		drawn_length = (drawn_eye - shock_top).length
		up_body = -arm.normalized()
		sleeve = Matrix.Translation(up_body * (hanging - drawn_length))
		node(f"{leg}_shock_sleeve", parent=f"{leg}_shock", hinge=body_undo @ (sleeve @ eye))
		joint(f"{leg}_shock_sleeve", body_turn @ arm, body_turn @ arm, body_turn @ arm, "gear",
			[[g_, round((e - shock_top).length - drawn_length, 4)] for g_, e in zip(steps, eyes_in)], motion="slide")
		end = eye - arm.normalized() * (1.5 * INCH)
		# its lower end narrowing to the neck on the eye (castings fittings
		# neck, dvids8678626)
		neck = c["fittings"]["neck"]
		shoulder = end - arm.normalized() * (neck[1] * INCH)
		node(f"{leg}_shock_can", parent=f"{leg}_shock_sleeve", hinge=body_undo @ (sleeve @ eye),
			mesh=rested(merge([outward(loft([oval(q_, u_ * (r_ * INCH), v_ * (r_ * INCH), 2.0, sides=32) for q_, r_ in (
				(collar, can - 0.15), (collar + down_ * (1.7 * INCH), can - 0.15), (collar + down_ * (1.95 * INCH), can), (shoulder - down_ * (1.6 * INCH), can), (shoulder - down_ * (1.4 * INCH), can + 0.1), (shoulder - down_ * (0.15 * INCH), can + 0.1), (shoulder, can - 0.05), (shoulder + down_ * (0.05 * INCH), can - 0.4), (end, neck[0] / 2))])),
				*shock_foot(end, eye, lug_axis, down_, neck, c["fittings"]["foot"]),
				serrated(collar - down_ * (0.2 * INCH), collar + down_ * ((sc["collar"] - 0.2) * INCH), can - 0.1, can + 0.12, teeth=20)]), body_undo @ sleeve), paint="white")
		joint(f"{leg}_shock_can", body_turn @ arm, body_turn @ arm, body_turn @ -arm, f"oleo.{name}",
			[[d, round(arm.length - (e - shock_top).length, 4)] for d, e in zip(travel, eyes)], motion="slide")
		# the body black behind its data plate, its foot bare metal
		dark_ = collar - down_ * (sc["bare"] * INCH)
		node(f"{leg}_shock_piston", parent=f"{leg}_shock_can", hinge=body_undo @ (sleeve @ eye),
			mesh=rested(merge([finished(cylinder(crown + down_ * (cap_reach - 1.0 * INCH), dark_, body, sides=32), "rubber"), cylinder(dark_, collar, body, sides=32)]), body_undo @ sleeve), paint="chrome")
		joint(f"{leg}_shock_piston", body_turn @ arm, body_turn @ arm, body_turn @ arm, f"oleo.{name}",
			[[d, round(max(0.0, stopped - (pivot + Matrix.Rotation(d / reach, 3, lever) @ (eye - pivot) - shock_top).length), 4)] for d in sorted({*travel, round(pushed(stopped), 4)})], motion="slide")
		# the side brace and the planing mechanism's connecting link, solved
		# once the whole airframe is built (main_members())
		BRACES.append(lambda skin, leg=leg, name=name, side=side, out=out, pivot=pivot, trunnion=trunnion, turning=turning, fork=fork, axis=turned(stow["axis"]), swing=swing, strut_undo=strut_undo, arm=(shrink, lever, reach, front, back, upward, risen, knots):
			main_members(skin, leg, name, side, out, pivot, trunnion, turning, fork, axis, swing, strut_undo, arm))
	# The nose leg (layout.gear legs nose): a vertical post on a trunnion aft
	# of it, the polished piston below with the axle's fork trailing aft to the
	# twin wheels, the drag brace a telescopic actuator from a pin in the
	# fuselage to the web's pin, the launch bar raised in front. It retracts
	# forward. The leg rests as it stands in flight: the oleo out by its
	# extension, which the oleo drive takes back in on the ground (the
	# photographed stance is oleo.nose at the extension)
	n = legs["nose"]
	axle = at(g["nose"], g["axles"]["nose"], 0)
	column = n["oleo"][0]
	trunnion = at(*n["trunnion"], 0)
	top = at(column, n["oleo"][1], 0)   # where the piston leaves the post
	stretch = DOWN * (n["extension"] * INCH)
	extended = DOWN
	# stowed forward and a little up (layout.motion stowed nose), the twin
	# wheels under the forward doors
	rise = math.radians(LAYOUT["motion"]["stowed"]["value"]["nose"])
	stowed = (FORWARD * math.cos(rise) + UP * math.sin(rise)).normalized()
	swing = math.acos(max(-1.0, min(1.0, stowed.dot(extended))))
	axis = stowed.cross(extended).normalized()
	frames = chain([(trunnion, axis, swing)])
	undo = frames[0][2]
	RESTED["gear_nose_strut"] = undo
	pin = at(n["brace"][0], n["brace"][1], 0)
	bar_pivot, bar_tip = at(*n["bar"]["pivot"], 0), at(*n["bar"]["tip"], 0)
	# the post and its castings, and what stands to one side of it: its own
	# node, the rest being its own mirror (layout.gear legs nose castings)
	c = n["castings"]
	head = at(column, n["trunnion"][1] + 2.0, 0)
	pieces, block = nose_castings(n)
	node("gear_nose_strut", hinge=trunnion, mesh=rested(merge(pieces), undo), paint="white")
	node("gear_nose_block", parent="gear_nose_strut", hinge=undo @ trunnion, mesh=rested(merge(block), undo), paint="white")
	joint("gear_nose_strut", frames[0][1], stowed, extended, "gear", [[0, 0], [1, swing]])

	def flying(mesh):
		# a part on the oleo, as it hangs in flight: down the post by the extension
		return ([v + stretch for v in mesh[0]], *mesh[1:])
	# the piston, down to the axle's fork, which trails aft to the axle: out by
	# the extension in flight it still reaches well up into the post, and
	# pushed in by the whole extension its top stays `reserve` inches under the
	# post's head; the holdback bar aft of the fork, its spring above it on two
	# posts. The leg is fully in when the piston's top meets the head (the oleo
	# drive's full, which the points file gives the engine), its fork's top at
	# the post's end
	foot = at(column, g["axles"]["nose"] + 1.5, 0)
	ext, reserve = n["extension"], n["reserve"]
	FULLS["gear_nose"] = (ext + reserve) * INCH
	node("gear_nose_oleo", parent="gear_nose_strut", hinge=undo @ (top + stretch), mesh=rested(flying(merge([finished(cylinder(head + DOWN * (reserve * INCH), foot, n["piston"] / 2), "chrome"),
		cylinder(at(column, min(w for _, w in c["fork"]["outline"]) + 0.8, 0), at(column, c["fork"]["collar"][1], 0), c["fork"]["collar"][0] / 2, sides=24),
		filleted(profiled(c["fork"]["outline"], c["fork"]["width"]), c["fork"]["round"])])), undo), paint="white")
	# the oleo slides up the post, toward the trunnion, as the ground loads it:
	# the post's up as it lies at rest (the sign rule reads `want` in the rest
	# frame, where the stowed post points forward)
	joint("gear_nose_oleo", undo.to_3x3() @ UP, UP, undo.to_3x3() @ UP, "oleo.nose", down, motion="slide")
	node("gear_nose_steering", parent="gear_nose_oleo", hinge=undo @ (top + stretch))
	joint("gear_nose_steering", undo.to_3x3() @ extended, PORT, -PORT, "steering", IDENTITY)
	wheels = merge([tyre(axle + Vector((0, s * offset * INCH, 0)), PORT, nose_r, g["tyres"]["nose"]["width"], g["tyres"]["nose"]["hub"], "white",
		grooves=g["tyres"]["nose"]["grooves"], face=g["tyres"]["nose"]["face"], outer=s, sides=40, bulge=g["tyres"]["bulge"]) for s in (-1, 1)] +
		[cylinder(axle + Vector((0, -5.9 * INCH, 0)), axle + Vector((0, 5.9 * INCH, 0)), c["fork"]["tube"][0] / 2, sides=20)] +   # ending inside its wider ends
		[cylinder(axle + Vector((0, s * 4.2 * INCH, 0)), axle + Vector((0, s * 6 * INCH, 0)), c["fork"]["tube"][0] / 2, c["fork"]["tube"][1] / 2, sides=20) for s in (-1, 1)])
	node("gear_nose_wheel", parent="gear_nose_steering", hinge=undo @ (axle + stretch), mesh=rested(flying(wheels), undo), paint="white")
	for side in (-1, 1):
		MARKS[f"axle_nose_{side_name(side)}"] = (undo @ (axle + stretch + Vector((0, -side * (offset + g["tyres"]["nose"]["width"] * 0.35) * INCH, 0))), "gear_nose_wheel")
		MARKS[f"wheel_nose_{side_name(side)}"] = (undo @ (axle + stretch + Vector((0, -side * offset * INCH, 0))), "gear_nose_wheel")
	joint("gear_nose_wheel", undo.to_3x3() @ PORT, Vector((0, 0, -1)), FORWARD, "wheel.nose", IDENTITY)
	actuator(n, pin, undo, belly)
	# The holdback bar aft of the fork, its spring above it on two posts: it
	# trails aft on the ground, as the photos show it there, and lies folded
	# up along the piston's aft face with the oleo out, as the photos in flight
	# show it gear down and the transit photos as the leg retracts (layout.gear
	# legs nose castings holdback): folding as far as the piston, the fork and
	# the post above them let it, pivoting on its root at the fork, with the
	# oleo's stroke from out to standing. Built folded, as it rests
	h = c["holdback"]
	(s0f, s0w), (s1f, s1w) = h["spring"]
	low = max(p[1] for p in h["outline"])
	root = (min(f for f, _ in h["outline"]), sum(w for f, w in h["outline"] if f == min(f for f, _ in h["outline"])) / sum(1 for f, _ in h["outline"] if f == min(f for f, _ in h["outline"])))
	shape = [tuple(q) for q in h["outline"]] + [(x + dx, y_) for x, y in h["spring"] for dx in (-0.5, 0.5) for y_ in (low - 0.3, y + 0.4)]
	shape += [(s0f + (s1f - s0f) * k / 8 + nx * h["coil"] / 2 * side, s0w + (s1w - s0w) * k / 8 + ny * h["coil"] / 2 * side)
		for k in range(9) for side in (-1, 1) for nx, ny in [((s0w - s1w) / math.hypot(s1f - s0f, s1w - s0w), (s1f - s0f) / math.hypot(s1f - s0f, s1w - s0w))]]
	shape = [q for q in shape if math.hypot(q[0] - root[0], q[1] - root[1]) > 1.5]   # its own lug on the fork
	post_r = n["post"] / 2
	# what rides the oleo, and the strut above as it stands in flight (in the
	# oleo's frame, the strut's parts raised by the extension)
	blocks = [(column - n["piston"] / 2, column + n["piston"] / 2, g["axles"]["nose"], n["oleo"][1] + ext), [tuple(q) for q in c["fork"]["outline"]],
		(column - post_r, column + post_r, n["oleo"][1] + ext, n["trunnion"][1] + ext),
		(c["collar"]["stations"][0], c["collar"]["stations"][1], c["collar"]["waterlines"][0] + ext, c["collar"]["waterlines"][1] + ext),
		[(f, w + ext) for f, w in c["web"]["outline"]]]
	tuck = tucked(shape, root, blocks, 1, math.pi / 2)
	print(f"nose holdback: folds {math.degrees(tuck):.1f} deg up from trailing aft")
	pivot_h = at(root[0], root[1], 0)
	fold_h = Matrix.Translation(pivot_h) @ Matrix.Rotation(tuck, 4, PORT) @ Matrix.Translation(-pivot_h)   # aft turns up about port
	coil = [cylinder(at(s0f + (s1f - s0f) * k / 16, s0w + (s1w - s0w) * k / 16, 0), at(s0f + (s1f - s0f) * (k + 1) / 16, s0w + (s1w - s0w) * (k + 1) / 16, 0),
		h["coil"] / 2 if k % 2 == 0 else h["coil"] / 2 - 0.25, sides=8) for k in range(16)]
	posts = [profiled([[x - 0.5, low - 0.3], [x + 0.5, low - 0.3], [x + 0.5, y + 0.4], [x - 0.5, y + 0.4]], h["width"]) for x, y in h["spring"]]
	node("gear_nose_holdback", parent="gear_nose_oleo", hinge=undo @ (pivot_h + stretch), mesh=rested(flying(rested(merge([filleted(profiled(h["outline"], h["width"]), min(c["fittings"]["round"], 0.4 * h["width"]))] + posts + coil), fold_h)), undo), paint="white")
	trailing = at(max(f for f, _ in h["outline"]), root[1], 0) - pivot_h
	joint("gear_nose_holdback", undo.to_3x3() @ PORT, undo.to_3x3() @ trailing, undo.to_3x3() @ DOWN, "oleo.nose", [[0, 0], [round(ext * INCH, 4), round(tuck, 4)]])
	# The launch bar: raised as the photos show it gear down, lowered forward
	# until its tip rests on the deck (layout.motion bar); as the leg
	# retracts it folds down past forward to lie along the post's front, as
	# far toward straight down as the piston, the fork and the axle's tube let
	# it with the oleo out in flight: raised, or folded up as far as the
	# castings let it, it would stow through the cockpit's floor
	length = (bar_tip - bar_pivot).length / INCH
	ground = g["axles"]["nose"] - nose_r
	raised = math.atan2((bar_tip - bar_pivot).z, (bar_tip - bar_pivot).x)
	b = n["bar"]
	tip = b["head"][0] / 2   # the cross-head's radius
	# its lowest point on the deck: the cross-head's round, or the tongue
	# ahead of it, whichever hangs lower at the bar's slope
	drop = n["bar"]["pivot"][1] - ground - LAYOUT["motion"]["bar"]["value"]["deck"]
	lowered = -math.asin(min(1.0, drop / length))
	for _ in range(20):
		lowered = -math.asin(min(1.0, (drop - dangle(b, lowered)) / length))
	(pf, pw) = b["pivot"]
	up_ = Vector((math.cos(math.pi - raised), math.sin(math.pi - raised)))
	side_ = Vector((-up_.y, up_.x))
	shape = [tuple(Vector((pf, pw)) + up_ * (length * k / 40) + side_ * (interp(b["depth"], length * (1 - k / 40)) / 2 * sign)) for k in range(41) for sign in (-1, 1)]
	shape += [tuple(Vector((pf, pw)) + up_ * (length + a) + side_ * (d / 2 * sign)) for a, _, d in b["tongue"] for sign in (-1, 1)]
	shape += [tuple(Vector((pf, pw)) + up_ * length + Vector((math.cos(q), math.sin(q))) * tip) for q in [2 * math.pi * k / 12 for k in range(12)]]
	blocks = [(column - n["piston"] / 2, column + n["piston"] / 2, g["axles"]["nose"] + 1.5 - ext, n["oleo"][1]), [(f, w - ext) for f, w in c["fork"]["outline"]],
		(g["nose"], g["axles"]["nose"] - ext, 1.2)]
	if offset - g["tyres"]["nose"]["width"] / 2 < b["head"][1] / 2 + 0.5:
		blocks.append((g["nose"], g["axles"]["nose"] - ext, nose_r))   # the tyres close enough to take the head
	folded = raised - tucked(shape, (pf, pw), blocks, 1, raised + math.pi / 2)
	print(f"launch bar: folds {math.degrees(raised - folded):.1f} deg down from raised, to {-math.degrees(folded):.1f} deg below forward")
	# built folded, as it rests
	along = Vector((math.cos(math.pi - folded), math.sin(math.pi - folded)))   # forward is -FS
	beam = launch_bar(b, Vector((pf, pw)), along, length)
	far = Vector((pf, pw)) + along * length
	node("launch_bar_fold", parent="gear_nose_strut", hinge=undo @ bar_pivot)
	# both joints turn about the pivot's axis, each sign set by the raised
	# bar's turn: up toward raised for the fold, down toward the deck for the bar
	raised_now = bar_tip - bar_pivot
	joint("launch_bar_fold", undo.to_3x3() @ PORT, undo.to_3x3() @ raised_now, undo.to_3x3() @ UP, "gear", [[0, 0], [1, round(raised - folded, 4)]])
	node("launch_bar", parent="launch_bar_fold", hinge=undo @ bar_pivot, mesh=rested(beam, undo), paint="white")
	joint("launch_bar", undo.to_3x3() @ PORT, undo.to_3x3() @ raised_now, undo.to_3x3() @ DOWN, "bar", [[0, 0], [1, round(raised - lowered, 4)]])
	MARKS["launch_bar_tip"] = (undo @ at(far.x, far.y, 0), "launch_bar")
	# The strut's lamps (layout.lights gear, natops 2.6.1.5-6): the landing
	# and taxi light, a round sealed beam facing forward on the post's front,
	# and below it the three approach lights' box, its face turned forward
	# and to the left, green above amber above red; each lens's centre where
	# the photos put the light (the approach's the amber one)
	lamp = LAYOUT["lights"]["gear"]
	points = LAYOUT["lights"]["points"]
	f, w, b = points["landing"]["at"]
	radius = lamp["landing"]["diameter"] / 2
	post = column - n["post"] / 2   # the post's front, FS
	# each casing reaching half an inch into the post's wall, short of the
	# piston, which runs up inside the post as the oleo strokes
	casing = [cylinder(at(f + 0.3, w, b), at(post + 0.5, w, b), radius, sides=28)]
	lenses = [cylinder(at(f, w, b), at(f + 0.4, w, b), radius - 0.3, sides=28)]
	a_ = lamp["approach"]
	f, w, b = points["approach"]["at"]
	turn = math.radians(a_["facing"])
	facing = FORWARD * math.cos(turn) + PORT * math.sin(turn)   # Blender's y is to port
	sideways = facing.cross(UP).normalized()
	middle = at(f, w, b)
	width, height = a_["box"]
	depth = (middle - at(post + 0.5, w, 0)).dot(facing) / INCH   # from its face back into the post's wall
	face = middle - facing * (0.1 * INCH)

	def rectangle(centre):
		return [centre + (sideways * (x * width / 2) + UP * (y * height / 2)) * INCH for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

	casing.append(loft([rectangle(face), rectangle(face - facing * (depth * INCH))]))
	# held on an arm from the box's back into the post's wall
	back = face - facing * (depth * INCH)
	casing.append(cylinder(back + facing * (0.5 * INCH), at(post + 0.5, w, 0), 0.8, sides=8))
	# its face's screws round the edge, and the connector under it
	for x, y in [(sx * 0.42, y / 8) for sx in (-1, 1) for y in (-3.4, -1.7, 0.0, 1.7, 3.4)] + [(sx * 0.14, sy * 0.45) for sx in (-1, 1) for sy in (-1, 1)]:
		screw = face + sideways * (x * width * INCH) + UP * (y * height * INCH)
		casing.append(finished(cylinder(screw, screw + facing * (0.05 * INCH), 0.13, sides=6), "hub"))
	under = face - facing * (min(depth, 2.6) / 2 * INCH) - UP * (height / 2 * INCH)
	casing += [finished(cylinder(under, under - UP * (a_["connector"][1] * (1 - k) * INCH), a_["connector"][0] / 2 * (1 - 0.3 * (1 - k)), sides=10), "hub") for k in (0.0, 0.5)]
	node("gear_nose_lamps", parent="gear_nose_strut", hinge=undo @ trunnion, mesh=rested(merge(casing), undo), paint="white")
	node("lamp_gear_nose", parent="gear_nose_strut", hinge=undo @ trunnion, mesh=rested(merge(lenses), undo), paint="lights")
	# each approach light's lens its own node, which the engine lights by itself
	# with the angle of attack (NATOPS 2.6.1.6)
	for k, hue in ((1, "green"), (0, "amber"), (-1, "red")):
		centre = middle + UP * (k * a_["spacing"] * INCH)
		node(f"lamp_approach_{hue}", parent="gear_nose_strut", hinge=undo @ trunnion, mesh=rested(cylinder(centre, centre - facing * (0.4 * INCH), a_["lens"] / 2, sides=16), undo), paint="lights")

	def door(node_name, well, outline, hinge, targets, below=True, curve=None, corners=None, pairs=None, least=None, depth=UNDER, edge=None, beyond=0.0, plain=(), tuck=0.0):
		# A door cut from the skin inside its plan outline ([FS, BL]), hinged
		# on the skin along `hinge` (two [FS, BL] ends), opened with the gear
		# by the angle that brings its far edge's ends nearest the photos'
		# (targets, [FS, WL, BL] each: an open edge's ends, or its one marked
		# corner). `curve` names its free edge in the features file, an inch
		# apart along the hinge, for the photos' traces of it; `corners` its
		# closed outline's corners ({mark: [FS, BL]}), on the door, for the
		# gear-up photos' seams; `beyond` degrees further open than the
		# photos' fit
		# A hinge end given as [FS, WL, BL] is where the photos fix the axis
		# (off the skin, inside it); `pairs` fits the turn to named closed
		# corners ([FS, BL]) and where the photos put each open ([FS, WL, BL])
		# `edge` finishes its edges but for those along `plain`; `tuck` inches
		# its axis stands inside the skin and in from its edge, which then
		# turns up behind the skin beside it as the door opens
		# where two of its convex pieces share an edge, neither closes it:
		# the shorter of the two edges, lying along the longer
		def shared(piece):
			edges = list(zip(piece, piece[1:] + piece[:1]))
			out = []
			for other in outline:
				if other is piece:
					continue
				for a, b in zip(other, other[1:] + other[:1]):
					for c, d in edges:
						if on_line(c, a, b) and on_line(d, a, b):
							out.append((c, d))
						elif on_line(a, c, d) and on_line(b, c, d):
							out.append((a, b))
			return out

		def on_line(q, a, b):
			# q within a hundredth of an inch of the segment a-b, in plan
			dx, dy = b[0] - a[0], b[1] - a[1]
			k = max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / (dx * dx + dy * dy)))
			return math.hypot(q[0] - a[0] - dx * k, q[1] - a[1] - dy * k) < 0.01
		least = least or [0.3] * len(outline)
		mesh = merge([cut(None, None, below=below, outline=piece, inside="white", seams=shared(piece), least=k, under=depth, edge=edge, plain=plain) for piece, k in zip(outline, least)])
		seamed(node_name)
		o = OPENINGS.setdefault(well, {"below": below, "pieces": []})
		o["least"] = o.get("least", [0.3] * len(o["pieces"])) + least
		o["pieces"] += outline
		for mark, (f, b) in (corners or {}).items():
			MARKS[mark] = (draped(belly, f, b, below=below, out=0.15), node_name)
		h0, h1 = (at(*h) if len(h) == 3 else draped(belly, h[0], h[1], below=below, out=-tuck if tuck else 0.15) for h in hinge)
		if tuck:
			across = sum((Vector(v) for v in mesh[0]), Vector()) / len(mesh[0]) - (h0 + h1) / 2
			across -= UP * across.dot(UP) + (h1 - h0).normalized() * across.dot((h1 - h0).normalized())
			h0, h1 = (h + across.normalized() * (tuck * INCH) for h in (h0, h1))
		axis = (h1 - h0).normalized()

		def off(v):
			d = v - h0
			return (d - axis * d.dot(axis)).length

		reach = max(off(v) for v in mesh[0])
		edge = [v for v in mesh[0] if off(v) > reach - 0.5 * INCH]
		if pairs:
			ends = [draped(belly, f, b, below=below, out=0.15) for (f, b), _ in pairs]
			goals = [at(*t) for _, t in pairs]
		else:
			goals = [at(*t) for t in targets]
			# for each target the far edge's point nearest it along the hinge
			ends = [min(edge, key=lambda v: abs((v - g).dot(axis))) for g in goals]

		def miss(turn):
			R = Matrix.Rotation(turn, 3, axis)
			return sum((h0 + R @ (v - h0) - g).length for v, g in zip(ends, goals))

		turn = min((math.radians(q / 4) for q in range(-600, 601)), key=miss)
		turn += math.copysign(math.radians(beyond), turn)
		closed = ends[0] - h0
		opened = Matrix.Rotation(turn, 3, axis) @ closed
		node(node_name, hinge=h0, mesh=mesh)
		share = LAYOUT["motion"]["doors"]["value"]["open"]
		joint(node_name, axis, closed, opened, "gear", [[0, 0], [share, round(abs(turn), 4)], [1, round(abs(turn), 4)]])
		if curve:
			bins = {}
			for v in edge:
				bins.setdefault(round((v - h0).dot(axis) / INCH), []).append(v)
			CURVES[curve] = ([sum(vs, Vector()) / len(vs) for _, vs in sorted(bins.items())], node_name)

	# The nose bay's doors, open while the leg is down (NATOPS 2.10.1): a
	# forward door each side hinged along the bay's sides, closing toward the
	# centreline; behind them a long door hinged right of the centreline and
	# closing across it, to its closed free edge (the views from below)
	# (the marks' buttlines are the open doors' outer faces, standing off the
	# skin: each hinge end is on the skin at its mark's height, the free
	# edge's end moved in by as much)
	d = doors["forward"]

	def edge_at(station, height, side):
		# the skin's buttline at a height, cast in along the buttline
		hit = belly.ray_cast(at(station, height, side * 60.0), Vector((0, side, 0)))[0]
		if hit is None:
			raise SystemExit(f"no skin at FS {station}, WL {height}")
		return -hit.y / INCH * side

	for side in (-1, 1):
		ends = [(f, edge_at(f, h, side), b) for (f, b), h in zip(d["hinge"], d["height"])]
		(f0, b0, _), (f1, b1, _) = ends
		name = side_name(side)
		edges = [[f, w, side * (b - (mark - on))] for (f, w, b), (_, on, mark) in zip(d["edge"][name], ends)]
		# closed, the two doors meet along the seam, left of the centreline: the
		# leg's fork passes there, so no strip of skin lies between them
		seam = d["seam"]
		n = f"gear_nose_door_{name}"
		front, back = [[f0, side * b0], [f0, seam]], [[f1, side * b1], [f1, seam]]
		door(n, "nose", [[[f0, side * b0], [f1, side * b1], [f1, seam], [f0, seam]]],
			[[f0, side * b0], [f1, side * b1]], edges, curve=f"door_nose_forward_edge_{name}",
			corners={f"{n}_front_outboard": [f0, side * b0], f"{n}_aft_outboard": [f1, side * b1], f"{n}_aft_inboard": [f1, seam], f"{n}_front_inboard": [f0, seam]},
			depth=d["depth"], edge="edge", plain=[front, back, [[f0, side * b0], [f1, side * b1]]])
		latch, aerial = door_fittings(belly, d["fittings"], seam, side)
		node(f"gear_nose_latch_{name}", parent=n, mesh=latch, paint="white")
		if side > 0:
			node("gear_nose_aerial", parent=n, mesh=aerial)
	d = doors["long"]
	(f0, b0), (f1, b1) = d["hinge"]
	(e0, r0), (e1, r1) = d["free"]
	n = "gear_nose_door_long"
	door(n, "nose", [[[f0, b0], [f1, b1], [e1, r1], [e0, r0]]], [[f0, b0], [f1, b1]], d["edge"],
		corners={f"{n}_front_right": [f0, b0], f"{n}_aft_right": [f1, b1], f"{n}_aft_left": [e1, r1], f"{n}_front_left": [e0, r0]}, depth=d["depth"], edge="edge", tuck=d["tuck"])
	# Each main leg's doors in the blister under its nacelle (layout.nacelle
	# door), each hanging straight down when open: the inner hinged along the
	# blister's inner edge, the outer along its outer edge outboard of the leg
	for side in (-1, 1):
		name = side_name(side)
		# the outer door from its hinge in to the middle seam, closed as the
		# views from below put them
		d = doors["outer"]
		f0, f1, b = d["hinge"]
		inner = d["seam"]
		# the inner door's two panels and the outer door, closed as the views
		# from below put them, each turned open about the axis the gear-down
		# photos fit (layout.gear doors): the forward panel about an axis
		# inside the skin, skewed to the centreline; the strip aft of it about
		# its own inboard edge; the outer door about an axis outboard of its edge
		def plan(points):
			return [[fs, side * bl] for fs, bl in points]

		def axis_(points):
			return [[q[0], q[1], side * q[2]] if len(q) == 3 else [q[0], side * q[1]] for q in points]

		def fitted(free):
			return [([fs, side * bl], [tf, tw, side * tb]) for (fs, bl), (tf, tw, tb) in free]

		# the forward panel, its outboard edge coming to a point where the
		# leg's top meets the skin, its edges dark, as deep as the photos see
		# them (layout.gear doors inner forward edge)
		e = doors["inner"]["forward"]
		door(f"gear_door_inner_{name}", f"main_{name}", [plan(e["outline"])], axis_(e["hinge"]), None, pairs=fitted(e["free"]), depth=e["edge"], edge="rubber", beyond=e["beyond"],
			corners={f"gear_door_inner_{k}_{name}": [fs, side * bl] for k, (fs, bl) in zip(("front_inboard", "front_outboard", "bend", "aft_outboard", "aft_inboard"), e["outline"])})
		node(f"gear_door_pad_{name}", parent=f"gear_door_inner_{name}", mesh=padded(belly, e["pad"], e["outline"], side), paint="white")
		e = doors["inner"]["strip"]
		door(f"gear_door_strip_{name}", f"main_{name}", [plan(e["outline"])], axis_(e["hinge"]), None, pairs=fitted(e["free"]),
			corners={f"gear_door_strip_{k}_{name}": [fs, side * bl] for k, (fs, bl) in zip(("front_inboard", "front_outboard", "aft_outboard", "aft_inboard"), e["outline"])})
		# red along its lower edge alone, the one the seam closes on
		door(f"gear_door_outer_{name}", f"main_{name}", [[[f0, side * b], [f1, side * b], [f1, side * inner], [f0, side * inner]]], axis_(d["axis"]), None, pairs=fitted(d["free"]), depth=d["edge"], edge="edge",
			plain=[[[f0, side * b], [f0, side * inner]], [[f1, side * b], [f1, side * inner]], [[f0, side * b], [f1, side * b]]],
			corners={f"gear_door_outer_front_outboard_{name}": [f0, side * b], f"gear_door_outer_aft_outboard_{name}": [f1, side * b],
				f"gear_door_outer_aft_inboard_{name}": [f1, side * inner], f"gear_door_outer_front_inboard_{name}": [f0, side * inner]})
		# the red lip along that edge, tucked under the seam's far side while
		# the door is closed
		out, (top, bottom) = d["lip"]["out"], d["lip"]["depth"]
		rows = [f0 + 0.3 + (f1 - f0 - 0.6) * i / 12 for i in range(13)]
		lip = [[draped(belly, st, side * bl, below=True, out=-deep) for bl, deep in ((inner + 0.2, top), (inner - out, top), (inner - out, bottom), (inner + 0.2, bottom))] for st in rows]
		node(f"gear_door_lip_{name}", parent=f"gear_door_outer_{name}", mesh=outward(loft(lip)), paint="edge")


def hexagon(end, axis, across, height, chamfer=0.1):
	# A hex bolt head or nut at `end` on a face, standing `height` inches off
	# it along `axis`, `across` inches across its corners, its crown's edge
	# chamfered as a forged head's is
	axis = axis.normalized()
	u = axis.orthogonal().normalized()
	v = axis.cross(u)

	def flats(p, radius):
		return [p + (u * math.cos(math.pi / 3 * k) + v * math.sin(math.pi / 3 * k)) * (radius * INCH) for k in range(6)]

	top = end + axis * (height * INCH)
	return outward(loft([flats(end, across / 2), flats(top - axis * (chamfer * INCH), across / 2), flats(top, across / 2 - 1.5 * chamfer)]))


def tube(p0, p1, outer, inner, sides=24):
	# A closed tube from p0 to p1: its outer and inner walls and the rings at
	# its ends, radii in inches
	axis = (p1 - p0).normalized()
	u = axis.orthogonal().normalized()
	v = axis.cross(u)
	rims = [[p + (u * math.cos(2 * math.pi * k / sides) + v * math.sin(2 * math.pi * k / sides)) * (r * INCH) for k in range(sides)]
		for p, r in ((p0, outer), (p1, outer), (p1, inner), (p0, inner))]
	faces = [(a * sides + k, a * sides + (k + 1) % sides, b * sides + (k + 1) % sides, b * sides + k) for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)) for k in range(sides)]
	return [q for rim in rims for q in rim], faces


def rounded_section(centre, across, through, half, depth, radius, arc=6, flat=7, dish=(0.0, 0.0)):
	# A rounded rectangle round `centre`: `half` inches either way along
	# `across`, `depth` either way along `through`, its corners rounded
	# `radius` inches, `arc` points to each corner and `flat` along each side
	# between them, starting on `across`; dish [depth, rim]: its face along
	# +through dished that deep inside a rim that wide
	out = []
	r = min(radius, 0.95 * half, 0.95 * depth)
	sunk, rim = dish
	inside = max(half - rim, 1e-6)
	for corner, (sa, st) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
		ca, ct = sa * (half - r), st * (depth - r)
		for k in range(arc):
			a = math.pi / 2 * (corner + k / (arc - 1))
			out.append((ca + r * math.cos(a), ct + r * math.sin(a)))
		# along the side to the next corner (the +through and -through sides
		# cross `across`, the others `through`)
		nxt = ((-1, 1), (-1, -1), (1, -1), (1, 1))[corner]
		for k in range(1, flat + 1):
			f = k / (flat + 1)
			if corner in (0, 2):
				out.append((sa * (half - r) + (nxt[0] - sa) * (half - r) * f, st * depth))
			else:
				out.append((sa * half, st * (depth - r) + (nxt[1] - st) * (depth - r) * f))
	return [centre + across * (a * INCH) + through * ((t - (sunk * (1 - (a / inside) ** 2) if t > 0 and abs(a) < inside else 0.0)) * INCH) for a, t in out]


def tailhook(pivot, fitting):
	# The arresting hook (layout.hook): swings sideways with its pivot fitting
	# (the keel's aft end, which turns on the keel about the upright through the
	# pin) on NATOPS 2.10.5's lateral liquid spring, then lowers about the pin.
	# Stowed, its shank climbs from the pivot into the channel between the
	# nacelles, the point tucked between the nozzles. The shank, its pivot's
	# forging and the point are grey, and cast as castings are, every edge
	# rounded: the forging's arms round the pin on the
	# fitting's lug either side, closing aft into a socket round the shank's
	# end, the hold-down damper's clevis on its top; the round shank tapering
	# aft with its split collar and the small lug on its top; the point one
	# casting, the shank flaring into its body round the aft-facing bore, the
	# shoe under it, and the through bolt's hex head and nut on the body's
	# sides; the hold-down damper from the keel to the clevis telescopes as
	# the hook lowers
	hook = LAYOUT["hook"]
	head, fittings = hook["head"], hook["fittings"]
	node("hook_swing", hinge=pivot, mesh=fitting)
	joint("hook_swing", UP, AFT, -PORT, "swing", IDENTITY)
	tip = at(*hook["point"], 0)
	along = (tip - pivot).normalized()
	side = Vector(at(0, 0, 1) - at(0, 0, 0)).normalized()
	up = side.cross(along).normalized()
	if up.dot(UP) < 0:
		up = -up
	length = (tip - pivot).length / INCH
	climb = math.asin(along.dot(UP))

	def p(s, u=0.0, v=0.0):
		# along the shank s, up from its line u and across it v, inches
		return pivot + along * (s * INCH) + up * (u * INCH) + side * (v * INCH)

	def diameter(s):
		knots = hook["shank"]
		return float(np.interp(s / length, [k[0] for k in knots], [k[1] for k in knots]))

	def round_ring(s, radius, sides=16, lift=0.0):
		return [p(s, lift + radius * math.cos(2 * math.pi * k / sides), radius * math.sin(2 * math.pi * k / sides)) for k in range(sides)]

	def chord(points, near, far):
		# a profile in the shank's plane ([s, u] corners), carried across from v = near to v = far
		return outward(loft([[p(s, u, v) for s, u in points] for v in (near, far)]))

	body, shoe, bolts = head["body"], head["shoe"], head["bolts"]
	half = body["width"] / 2
	around = 32

	def section(s, end):
		# the casting's section at s: the round shank, flaring over `flare` into
		# the body's ahead of the point's aft face, a superellipse rounder above
		# (its dome: 2, a half round) and squarer below, where the shoe leaves it;
		# matched point for point, so no edge stands between them
		t = ease((s - (end - body["length"] - head["flare"])) / head["flare"])
		r = diameter(s) / 2
		ring = []
		for k in range(around):
			th = 2 * math.pi * k / around
			c, sn = math.cos(th), math.sin(th)
			power = body["dome"] if sn >= 0 else 6.0
			x = half * math.copysign(abs(c) ** (2 / power), c)
			y = (body["top"] if sn >= 0 else body["bottom"]) * math.copysign(abs(sn) ** (2 / power), sn)
			ring.append(p(s, r * sn + (y - r * sn) * t, r * c + (x - r * c) * t))
		return ring

	def point(end):
		# the point's casting with its aft face at `end` along the shank
		pieces = []
		start = end - body["length"] - head["flare"]
		stations = [6.0 + (start - 1.0 - 6.0) * i / 8 for i in range(9)] + [start - 1.0 + 0.25 * i for i in range(int(round((end - start + 1.0) / 0.25)) + 1)]
		# its aft face an annulus round the bore, which runs in along the line
		# to a dark floor (as hollow() draws a pin's), deep enough to stand in
		# shade
		bore, deep = head["bore"]
		vertices, faces = loft([section(s, end) for s in stations])
		last = len(vertices) - around
		faces = faces[:-1]
		vertices = vertices + [p(s, bore / 2 * math.sin(2 * math.pi * k / around), bore / 2 * math.cos(2 * math.pi * k / around)) for s in (end, end - deep) for k in range(around)]
		mouth, floor = last + around, last + 2 * around
		faces += [(last + k, last + (k + 1) % around, mouth + (k + 1) % around, mouth + k) for k in range(around)]
		faces += [(mouth + k, mouth + (k + 1) % around, floor + (k + 1) % around, floor + k) for k in range(around)]
		faces += [tuple(range(floor, floor + around))]
		pieces.append((vertices, faces, [None] * (len(faces) - 1) + ["rubber"]))
		# the shank tube's end, a ring proud of the face round the bore
		outside, proud = head["ring"]
		pieces.append(tube(p(end - 0.05), p(end + proud), outside / 2, bore / 2))
		# the shoe: a plate under the body's aft end, its sole leaving the body
		# at its shoulders just ahead of the aft face, which overhangs it, and
		# leaning toward the pivot as it hangs; its width carried out of the
		# body's sides on a fillet to the shoulders, straight, then rounded to
		# its lowest point; its sole dished inside a rim, every edge rounded
		lean = math.radians(shoe["lean"])
		down = -up * math.cos(lean) - along * math.sin(lean)
		sole = along * math.cos(lean) - up * math.sin(lean)
		thick = shoe["thickness"]
		reach = (shoe["reach"] - shoe["root"]) / math.cos(lean)
		root = p(end - shoe["recess"], -shoe["root"]) - sole * (thick / 2 * INCH)
		f = shoe["fillet"]
		wide = shoe["width"] / 2
		if f > (wide - half) / 2:
			raise SystemExit(f"layout.hook shoe: a {f} in fillet folds the shoe's outline back; at most {(wide - half) / 2:.2f} in, half its width past the body's")
		straight = reach - shoe["round"] - f
		profile = [(-0.75, half - 0.3), (-f - 0.2, half - 0.05)]
		profile += [(-f + f * math.sin(math.pi / 2 * k / 4), half + f - f * math.cos(math.pi / 2 * k / 4)) for k in range(5)]
		profile += [(0.0, wide - f + 0.001)] + [(f - f * math.cos(math.pi / 2 * k / 4), wide - f + f * math.sin(math.pi / 2 * k / 4)) for k in range(1, 5)]
		profile += [(f + straight * k / 3, wide) for k in range(1, 4)]
		profile += [(f + straight + shoe["round"] * math.sin(math.pi / 2 * k / 8), wide * math.cos(math.pi / 2 * k / 8)) for k in range(1, 8)]
		profile += [(reach - 0.02, 0.45)]
		rings = [rounded_section(root + down * (w * INCH), side, sole, max(hw, 0.3), thick / 2 - (0.3 if w > reach - 0.1 else 0.0), shoe["edge"], dish=(shoe["dish"][0] * ease(w / 0.8) * ease((reach - w) / 0.8), shoe["dish"][1])) for w, hw in profile]
		pieces.append(outward(loft(rings)))
		# the through bolt: its hex head on the body's port side, its nut and
		# the thread's end on the starboard side
		back, lift = bolts["place"]
		stand = bolts["span"] / 2 - half
		for sign in (-1, 1):
			base = p(end - back, lift, sign * (half - 0.05))
			out_ = side * sign
			pieces.append(finished(hexagon(base, out_, bolts["size"], stand + 0.05), "chrome"))
			if sign > 0:
				pieces.append(finished(cylinder(base + out_ * ((stand + 0.05) * INCH), base + out_ * ((stand + 0.3) * INCH), bolts["size"] * 0.25, sides=12), "chrome"))
		return pieces

	# the point's aft face set back from the length so the casting's aftmost
	# point lands on the tip's station (the shank climbs, so its aft face's
	# lowest corner, where the shoe leaves it, stands aftmost)
	end = length
	for _ in range(2):
		aftmost = min(v.x for piece in point(end) for v in piece[0])
		end += (aftmost - tip.x) / INCH / math.cos(climb)
	pieces = point(end)
	# the forging at the pivot (layout.hook fitting, fittings): an arm either
	# side of the fitting's lug, round the pin, its outer face under the pin's
	# cap, tapering aft into the web that joins them; the web closing into the
	# socket round the shank's forward end
	reach_ = hook["fitting"]["radius"]
	outer = hook["fitting"]["width"] / 2 - STANDOFF
	inner = outer - fittings["yoke"]
	front, deep = fittings["web"]
	close, socket = fittings["socket"]
	arm = [(reach_ * math.cos(2 * math.pi * k / 24), reach_ * math.sin(2 * math.pi * k / 24)) for k in range(24)] + [(front + 1.4, deep / 2), (front + 1.4, -deep / 2)]
	arm = hull(arm)
	for sign in (1, -1):
		v0, v1 = sorted((sign * inner, sign * outer))
		pieces.append(filleted(chord(arm, v0, v1), 0.3))
		pieces.append(hollow(p(0, 0, sign * outer), side * sign, fittings["pin"], bare=True))

	def web_ring(s, inset=0.0):
		# the web's section: across the arms' outer faces, as deep as the web,
		# easing into the socket's round; `inset` in all round where its front
		# rounds in
		t = ease((s - (front + 1.4)) / (close - front - 1.4))
		ring = []
		for k in range(around):
			th = 2 * math.pi * k / around
			c, sn = math.cos(th), math.sin(th)
			x = (outer - 0.15 - inset) * math.copysign(abs(c) ** (2 / 3), c)
			y = (deep / 2 - inset) * math.copysign(abs(sn) ** (2 / 3), sn)
			ring.append(p(s, y + (socket / 2 * sn - y) * t, x + (socket / 2 * c - x) * t))
		return ring

	# its front rounded in over half an inch, a quarter round
	web = [(front + 0.5 - 0.5 * math.cos(math.pi / 2 * k / 4), 0.5 - 0.5 * math.sin(math.pi / 2 * k / 4)) for k in range(4)]
	web += [(front + 0.5 + 0.25 * i, 0.0) for i in range(int(round((close + 1.0 - front - 0.5) / 0.25)) + 1)]
	pieces.append(outward(loft([web_ring(s, inset) for s, inset in web])))
	# the split collar near the shank's top, its clamp's bolt on it
	place, stand, band = fittings["collar"]
	r = diameter(place) / 2 + stand
	pieces.append(filleted(outward(loft([round_ring(place + band / 2 * k, r - (0.12 if k in (-1, 1) else 0.0), 24) for k in (-1, -0.7, 0.7, 1)])), 0.05))
	pieces.append(finished(hexagon(p(place, r - 0.05), up, 0.75, 0.4), "chrome"))
	# the small lug on its top a third of the way along
	share, l, w, h = fittings["tab"]
	s = share * length
	pieces.append(filleted(chord([(s - l / 2, diameter(s) / 2 - 0.2), (s + l / 2, diameter(s) / 2 - 0.2), (s + l / 2 - 0.3, diameter(s) / 2 + h), (s - l / 2 + 0.3, diameter(s) / 2 + h)], -w / 2, w / 2), 0.1))
	# the hold-down damper's clevis on the web's top: two lugs round its pin,
	# the bolt through them
	rod = fittings["rod"]
	eye_length, eye = rod["end"]
	g = p(rod["lug"], diameter(rod["lug"]) / 2 + 0.6)
	gs, gu = rod["lug"], diameter(rod["lug"]) / 2 + 0.6
	lug = hull([(gs + 0.75 * math.cos(2 * math.pi * k / 16), gu + 0.75 * math.sin(2 * math.pi * k / 16)) for k in range(16)] + [(gs - 1.2, gu - 1.4), (gs + 1.2, gu - 1.4)])
	for sign in (1, -1):
		v0, v1 = sorted((sign * (eye / 2 + 0.05), sign * (eye / 2 + 0.4)))
		pieces.append(filleted(chord(lug, v0, v1), 0.08))
		pieces.append(finished(hexagon(p(gs, gu, sign * (eye / 2 + 0.38)), side * sign, 0.75, 0.3), "chrome"))
	hooked = merge(pieces)
	node("hook", parent="hook_swing", hinge=pivot, mesh=hooked, paint="hub")   # grey on the reference jet (layout.hook where)
	MARKS["hook_point"] = (tip, "hook")
	MARKS["hook_pivot"] = (pivot, "hook")
	# lowered until the point's lowest corner lies in the direction the
	# photos' does from the pivot (layout.hook lowered): turned aft towards
	# down. Its distance from the pivot, past the stowed tip's, is unsettled
	lowered = at(*hook["lowered"], 0) - pivot
	aim = math.atan2(lowered.z, lowered.x)

	def lowest(turn):
		c, s_ = math.cos(turn), math.sin(turn)
		return min((Vector(((v - pivot).x * c - (v - pivot).z * s_, 0.0, (v - pivot).x * s_ + (v - pivot).z * c)) for v in hooked[0]), key=lambda q: q.z)

	travel = min((math.radians(tenth / 10) for tenth in range(400, 1000)), key=lambda turn: abs(math.atan2(lowest(turn).z, lowest(turn).x) - aim))
	joint("hook", PORT, AFT, DOWN, "hook", [[0, 0], [1, round(travel, 4)]])
	# the hold-down damper: a cylinder turning on its trunnion pin in the keel,
	# its gland nut at its lower end, and a polished piston with its rod end on
	# the clevis's bolt, each kept on the line between the two pins as the hook
	# lowers
	q = at(*rod["top"], 0)
	cylinder_d, piston_d = rod["diameters"]
	above, below = rod["cylinder"]
	towards = (g - q).normalized()
	node("hook_rod", parent="hook_swing", hinge=q, mesh=merge([
		filleted(cylinder(q - towards * (above * INCH), q + towards * ((below - 0.45) * INCH), cylinder_d / 2, sides=16), 0.1),
		cylinder(q + side * (0.9 * INCH), q - side * (0.9 * INCH), 0.5, sides=12),
		hexagon(q + towards * ((below - 0.5) * INCH), towards, cylinder_d + 0.2, 0.5)]), paint="white")
	node("hook_piston", parent="hook", hinge=g, mesh=merge([
		finished(cylinder(g - towards * ((eye_length - 0.1) * INCH), g - towards * ((eye_length + rod["piston"]) * INCH), piston_d / 2, sides=16), "chrome"),
		hexagon(g - towards * ((eye_length - 0.35) * INCH), -towards, piston_d + 0.25, 0.35),
		cylinder(g - towards * (0.3 * INCH), g - towards * ((eye_length - 0.3) * INCH), 0.38, sides=12),
		tube(g - side * (eye / 2 * INCH), g + side * (eye / 2 * INCH), eye / 2, 0.3, sides=16),
		finished(cylinder(g - side * ((eye / 2 + 0.36) * INCH), g + side * ((eye / 2 + 0.36) * INCH), 0.3, sides=12), "chrome")]), paint="white")

	def angle(v):
		# a direction's turn aft towards down, in the plane of the hook's travel
		return math.atan2(-v.z, -v.x)

	def lug_at(turn):
		c, s_ = math.cos(turn), math.sin(turn)
		d = g - pivot
		# turned aft towards down about the pivot (Blender's x forward, z up)
		return pivot + Vector((d.x * c - d.z * s_, d.y, d.x * s_ + d.z * c))

	rest = angle(g - q)
	keys = [i / 16 for i in range(17)]
	turns = [angle(lug_at(travel * k) - q) - rest for k in keys]
	joint("hook_rod", PORT, AFT, DOWN, "hook", [[k, round(t, 4)] for k, t in zip(keys, turns)])
	joint("hook_piston", PORT, AFT, DOWN, "hook", [[k, round(t - travel * k, 4)] for k, t in zip(keys, turns)])


def mechanisms():
	# The arresting hook, the refuelling probe and its door and the
	# speedbrake. Placements are provisional: the hook's pivot is
	# located on the reference photo dvids9820808 (FS 641, WL 80); the rest
	# wait on photos that show them open.
	# The keel under the centreline (layout.keel): a narrow wedge from where
	# it leaves the body to the hook's pivot fitting at its aft end, its
	# bottom on the photos' line, level aft of its last point and carried on
	# ahead of its first to the front face, over which it rises into the body
	keel = LAYOUT["keel"]
	front, back = keel["stations"]
	line = keel["bottom"]
	top = 92.0   # inside the body between the nacelles, so the keel joins the skin
	face = front + keel["face"]

	def along(station):
		if station <= line[0][0]:
			(s0, w0), (s1, w1) = line[0], line[1]
		else:
			(s0, w0), (s1, w1) = next((a, b) for a, b in zip(line, line[1:]) if station <= b[0]) if station < line[-1][0] else (line[-1], line[-1])
		return w0 if s1 == s0 else w0 + (w1 - w0) * (station - s0) / (s1 - s0)

	def keel_bottom(station):
		if station >= face:
			return along(station)
		return top - (top - along(face)) * ease((station - front) / (face - front))

	hook = LAYOUT["hook"]
	pivot = at(*hook["pivot"], 0)
	axis_ = hook["pivot"][0]
	# its aft end, the hook's pivot fitting, turns with the hook's sideways
	# swing about the upright through the pin (tailhook()): the keel stops on an
	# arc round that upright, the fitting starting a seam inside it; the arc
	# clears every point of the yoke's arms ahead of the pin (round it to the
	# fitting's radius, across from the arm's inner face to its outer) that
	# the swing to its stop turns in over the keel's width
	outer = hook["fitting"]["width"] / 2 - STANDOFF
	inner = outer - hook["fittings"]["yoke"]
	swing = math.radians(value(LAYOUT["motion"]["swing"])["travel"])
	reach = hook["fitting"]["radius"]
	arc = max(math.hypot(s, v) for s in np.linspace(-reach, 0.0, 26) for v in np.linspace(inner, outer, 13)
		if v * math.cos(swing) + s * math.sin(swing) < keel["width"] / 2 + SEAM) + 2 * SEAM + 0.05

	def ring(station, onto=None):
		half = max(0.25, keel["width"] / 2 * (station - front) / (back - front))
		b = keel_bottom(station)
		# round from the top toward starboard, as the other lofts go; a ring
		# `onto` an arc has each point moved along to it, the top and bottom
		# edges in steps short enough that the faces between them keep to it
		points = [(top, half * k / 3) for k in range(-3, 4)] + [(b + 1.0, half)] + [(b, 0.6 * half * k / 3) for k in range(3, -4, -1)] + [(b + 1.0, -half)]
		return [at(axis_ - math.sqrt(onto * onto - bl * bl) if onto else station, wl, bl) for wl, bl in points]

	def arced(rings, last):
		# a loft whose end ring (the last, or the first) stands on an arc, closed
		# there by upright strips from each point of its top edge to the point of
		# its bottom edge under it, which keep to the arc, rather than by one
		# face across it
		vertices, faces = loft(rings)
		n = len(rings[0])
		base = (len(rings) - 1) * n if last else 0
		other = 0 if last else (len(rings) - 1) * n
		faces = [f for f in faces if len(f) == 4]
		faces.append(tuple(range(other + n - 1, other - 1, -1)) if last else tuple(range(other, other + n)))
		faces += [(base + k, base + k + 1, base + 13 - k, base + 14 - k) for k in range(6)]
		faces += [(base + 6, base + 7, base + 8), (base, base + 14, base + 15)]
		return vertices, faces

	stop = axis_ - arc
	# six rings over the front face, as it rises into the body, eighteen aft
	rings = [ring(front + (face - front) * i / 6) for i in range(6)] + [ring(face + (stop - face) * i / 18) for i in range(18)] + [ring(stop, onto=arc)]
	fitting = [ring(stop, onto=arc - SEAM / 2)] + [ring(axis_ - arc + 1.0 + (back - (axis_ - arc + 1.0)) * i / 3) for i in range(4)]
	node("keel", mesh=arced(rings, True))
	# the fitting, and between the hook's yoke arms its lug round the pin
	tailhook(pivot, merge([outward(arced(fitting, False)), cylinder(at(hook["pivot"][0], hook["pivot"][1], -inner), at(hook["pivot"][0], hook["pivot"][1], inner), hook["fittings"]["lug"] / 2, sides=20)]))
	probe()
	speedbrake()


def probe():
	# The refuelling probe: its door on the upper starboard nose where the photos put the
	# reference airframe's (layout.probe; the research jet's, TM-101724's, ran
	# FS 128.5 to 188), a thin shell on the skin, `proud` off it (layout.probe). The probe lies
	# stowed beneath it (layout.probe arm) and swings out about its root by the
	# turn that takes its door and its nozzle to where the photos put them out
	# (layout.motion probe), held there by a brace that folds (probe_brace()).
	# The door rides the probe on the stand-offs the photos show, with no joint
	# of its own. The skin is opened ahead of it for the nozzle (layout.probe
	# opening), closed by a door of its own (forward_door())
	door = LAYOUT["probe"]
	end, front = door["to"], door["opening"]
	edges = {name: [clocked(door[name][k]) for k in ("upper", "lower")] for name in ("forward", "door")}
	shell = lambda st, th, out: at(st, *reversed(skin(st, th, out)))
	# the forward door's front lies where the skin is still coming down from
	# the gun's muzzle fairing, and rises with it (gun_rise())
	raised = lambda st, th, out: shell(st, th, out) + UP * (gun_rise(st, skin(st, th, out)[0]) * INCH)
	# the shell's outer face off the skin: a loft over the skin's rings, not
	# its facets, over a hole kept up to 0.09 in inside its edges (wells()),
	# so it cannot lie flush; and its aft edge, swinging out with the probe,
	# clears the skin behind it only standing 0.15 in off (at 0.05 it cut
	# through at probe 0.2-0.3). The paint draws its seam dark (rims()), so
	# its edge no longer reads as a light line
	proud = 0.15

	# the seam between the forward door and what lies behind it, the probe door
	# from the second knot out and the skin inboard of it: a ring's points from
	# buttline a to b, `short` inches ahead of it. It leans forward on its way
	# out from the forward door's hinge (its upper edge), so the forward door
	# turns out of it and never into the probe door
	across, along = zip(*door["seam"])

	def seam(a, b, short=0.0):
		out = []
		for j in range(7):
			buttline = a + (b - a) * j / 6
			st = float(np.interp(buttline, across, along)) - short
			out.append((st, clocked([(st, buttline)])(st)))
		return out

	def panel(name, a, b, count, head=None, tail=None, face=shell, more=()):
		# a shell on the skin between an edges' two from station a to b, its
		# first or last ring given (head, tail: its points, each a station and
		# an angle); its rings on the fuselage's own between them, at least
		# `count` apart, so its faces follow the skin's facets (on 3 in steps of
		# its own over the inch-apart rings where the windscreen's sill fades
		# in, it stood 0.12 in off them), and at any `more` stations; `face`:
		# where a station, an angle and an offset lie. Its mesh and its rings
		inner = [s for s in FUSELAGE_STATIONS if a + 0.5 < s < b - 0.5]
		stations = [a] + inner + [b] if len(inner) >= count - 1 else [a + (b - a) * i / count for i in range(count + 1)]
		stations = sorted([s for s in stations if s in (a, b) or all(abs(s - m) > 0.4 for m in more)] + list(more))
		upper, lower = edges[name]
		rings = [[(s, upper(s) + (lower(s) - upper(s)) * j / 6) for j in range(7)] for s in stations]
		if head:
			rings[0] = head
		if tail:
			rings[-1] = tail
		return loft([[face(*p, proud) for p in ring] + [face(*p, -0.1) for p in reversed(ring)] for ring in rings]), rings
	joint_ = seam(across[1], across[-1])
	shut, rings_ = panel("door", max(p[0] for p in joint_), end, 14, head=joint_)
	settled = LAYOUT["gun"]["cover"]
	behind = seam(across[0], across[-1], 0.05)
	forward, facing_ = panel("forward", front, min(p[0] for p in behind), 4, tail=behind, face=raised,
		more=[front + (settled - front) * i / 5 for i in range(1, 6)] if settled > front else ())
	hinge = [raised(*facing_[0][0], proud), raised(*facing_[-1][0], proud)]
	start = along[1]
	motion, spec = LAYOUT["motion"]["probe"]["value"], door["arm"]
	# the turn about the root's pin (layout.motion probe) that takes the arm,
	# its nozzle and its door out to where the photos put them
	root, nozzle, point = (at(*motion[k]) for k in ("root", "nozzle", "tip"))
	axis, turn = (at(*(a + b for a, b in zip(motion["root"], motion["axis"]))) - root).normalized(), math.radians(motion["turn"])
	turned = lambda t: turning(root, axis, turn * t)
	stow = turned(1.0).inverted()
	# the nozzle, turned round its own axis, which points straight ahead with
	# the probe out and so stands canted on the arm: a dark round nose, the
	# white collar and the red flange the arm's tube runs into, each (inches
	# back from the ball's centre, radius)
	parts, forward_ = spec["nozzle"], (point - nozzle).normalized()

	def lathed(profile, finish, sides=24):
		u = forward_.orthogonal().normalized()
		v = forward_.cross(u)
		return finished(loft([[stow @ (nozzle - forward_ * (t * INCH) + (u * math.cos(2 * math.pi * i / sides) + v * math.sin(2 * math.pi * i / sides)) * (r * INCH)) for i in range(sides)] for t, r in profile]), finish)
	pieces = [lathed(parts["nose"], "steel"), lathed(parts["collar"], "white"), lathed(parts["flange"], "red")]
	PROBE[:] = [stow @ point]
	# the arm: a tube from inside the flange, bent at the brace's lug, to the
	# root's pin
	joints = [stow @ (nozzle - forward_ * (parts["flange"][-1][0] * INCH)), at(*spec["bend"]), root]
	tube = spec["radius"]
	shaft = lambda k: (joints[k + 1] - joints[k]).normalized()
	halfway = (shaft(0) + shaft(1)).normalized()

	def section(p, square, r, sides=20):
		# the tube's outline at a point, cut square to a direction, its
		# corners in line from one end to the other
		over = UP - square * UP.dot(square)
		over.normalize()
		by = square.cross(over)
		return [p + (over * math.cos(2 * math.pi * i / sides) + by * math.sin(2 * math.pi * i / sides)) * (r * INCH) for i in range(sides)]
	pieces += [finished(outward(loft([section(joints[0], shaft(0), tube)] + [section(joints[1] + (shaft(1) if s > 0 else shaft(0)) * (s * INCH), (halfway + (shaft(1) if s > 0 else shaft(0)) * abs(s)).normalized(), tube) for s in (-1.5, -0.6, 0.0, 0.6, 1.5)] +
		[section(root, shaft(1), tube)])), "red"), finished(cylinder(root - axis * (1.6 * INCH), root + axis * (1.6 * INCH), tube + 0.2, sides=20), "red")]

	def tubed(st):
		# the tube's middle at a station, and its direction there
		k = 0 if st < spec["bend"][0] else 1
		return joints[k] + shaft(k) * ((at(st, 0, 0) - joints[k]).dot(FORWARD) / shaft(k).dot(FORWARD)), shaft(k)
	# the door's stand-offs: at each a band round the tube, a web from it up to
	# the door's inner face, narrowing, and the bolt that holds the door to it
	bands = spec["bands"]
	for st in bands["at"]:
		p, way = tubed(st)
		pieces.append(finished(cylinder(p - way * (bands["width"] / 2 * INCH), p + way * (bands["width"] / 2 * INCH), tube + bands["proud"], sides=20), "red"))
		upper, lower = (edge(st) for edge in edges["door"])
		rise = shell(st, upper + (lower - upper) * bands["across"], -0.1) - p
		rise -= way * rise.dot(way)
		wide = way.cross(rise).normalized()
		web = lambda q, half: [q + (wide * (x * half) + way * (y * bands["web"] / 2)) * INCH for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
		top = p + rise - rise.normalized() * (0.06 * INCH)
		pieces.append(finished(outward(loft([web(p, tube), web(top, bands["top"] / 2)])), "red"))
		bolt = top - rise.normalized() * (0.4 * INCH) - way * (bands["web"] / 2 * INCH)
		pieces.append(finished(cylinder(bolt, bolt - way * (0.3 * INCH), 0.32, sides=8), "chrome"))
	# the lug under it by its aft end, with its pin
	lugged = at(*spec["lug"])
	p, way = tubed(spec["lug"][0])
	wide = way.cross(lugged - p).normalized()
	web = lambda q, half: [q + (wide * (x * 0.5) + way * (y * half)) * INCH for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	pieces += [finished(outward(loft([web(p, 1.6), web(lugged, 0.6)])), "red"), finished(cylinder(lugged - wide * (0.8 * INCH), lugged + wide * (0.8 * INCH), 0.35, sides=10), "chrome")]
	# the lug under the arm the brace's upper end is pinned to
	brace = door["brace"]
	pin, side = stow @ at(*brace["pin"]), stow.to_3x3() @ probe_hinge()
	over, way = tubed(ORIGIN["station"] - pin.x / INCH)
	lug = lambda q, half: [q + (side * (x * brace["lug"] / 2) + way * (y * half)) * INCH for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	pieces += [finished(outward(loft([lug(over, 1.5), lug(pin, 0.7)])), "red"), finished(cylinder(pin - side * (brace["lug"] / 2 * INCH), pin + side * (brace["lug"] / 2 * INCH), 0.7, sides=16), "red")]
	arm = merge(pieces)
	# the opening, a band under each door meeting at the seam, and the station
	# its well reaches back to: an inch past the probe's root end
	OPENINGS["probe"] = {"bands": [(front, along[0], *edges["forward"]), (along[1], end, *edges["door"])], "seam": door["seam"][:2], "back": max(ORIGIN["station"] - q.x / INCH for q in arm[0]) + 1.0}
	node("probe", hinge=root, mesh=arm)
	# it waits while the forward door opens (layout.motion probe forward)
	share = motion["forward"]
	joint("probe", axis, stow @ nozzle - root, axis.cross(stow @ nozzle - root), "probe", [[0, 0], [share, 0], [1, round(turn, 4)]])
	# the door's inside red, as the arm (a loft's faces lie ring by ring, seven
	# points along its outside and seven back along its inside)
	each = (len(shut[1]) - 2) // (len(rings_) - 1)
	node("probe_door", parent="probe", mesh=(shut[0], shut[1], ["red" if i < len(shut[1]) - 2 and 7 <= i % each < 13 else None for i in range(len(shut[1]))]))
	probe_brace(turned, stow, share)
	middle_ = (front + start) / 2
	upper, lower = (edge(middle_) for edge in edges["forward"])
	forward_door(forward, hinge, shell(middle_, lower, proud) - shell(middle_, upper, proud),
		shell(middle_, upper, proud + 1.0) - shell(middle_, upper, proud), [(arm, 0.3), (shut, 0.0)], root, axis, turn, share)
	# its lower corners, the crispest in a photo
	MARKS["probe_door_front"] = (shell(*rings_[0][-1], proud), "probe_door")
	MARKS["probe_door_aft"] = (shell(*rings_[-1][-1], proud), "probe_door")
	round_ = [ring[0] for ring in rings_] + rings_[-1][1:] + [ring[-1] for ring in reversed(rings_[1:-1])] + rings_[0][:0:-1]
	CURVES["probe_door"] = ([shell(*p, proud) for p in round_], "probe_door")
	print(f"probe: {(nozzle - root).length / INCH:.1f} in from its root to the nozzle, turning {math.degrees(turn):.1f} deg; stowed, its tip at FS {ORIGIN['station'] - PROBE[0].x / INCH:.1f}")


def probe_hinge():
	# The axis the probe's folding brace bends about, the probe out: square to
	# its line and to the jet's length, so its knee folds forward along the well
	brace = LAYOUT["probe"]["brace"]
	return FORWARD.cross(at(*brace["pin"]) - at(*brace["base"])).normalized()


def probe_brace(turned, stow, share):
	# The brace that holds the extended probe (layout.probe brace): an upper
	# link pinned to the arm's lug and a lower one to the well's floor, in one
	# line with the probe out, their joint at the skin, where the photos show a
	# head wider than the link and the probe's light in a white ring on it.
	# Stowed, the two fold forward about the joint under the arm. Each is
	# modelled as it stands out and laid as it rests; the joint's place at
	# each share of the arm's turn (`turned`; `stow` takes the arm from out
	# to stowed) is the triangle's corner with the links for its other sides,
	# the pin taken square into the fold's plane, which it leaves by under half
	# an inch as the arm turns about its own axis
	brace = LAYOUT["probe"]["brace"]
	pin, knee, base = (at(*brace[k]) for k in ("pin", "knee", "base"))
	side, run = probe_hinge(), (pin - base).normalized()
	upper, lower = (pin - knee).length, (knee - base).length
	# the joint breaks forward out of line and stays on that side of the line
	# between the pins, which leaves it the lowest of all with the probe in
	sense = 1 if side.cross(run).dot(FORWARD) > 0 else -1

	def bent(t):
		# the pin, and the links' joint, with the arm at t of its turn
		p = turned(t) @ stow @ pin
		away = p - base
		away -= side * away.dot(side)
		span = min(away.length, upper + lower)
		along = (lower ** 2 - upper ** 2 + span ** 2) / (2 * span)
		ahead = side.cross(away).normalized() * sense
		return p, base + away.normalized() * along + ahead * math.sqrt(max(0.0, lower ** 2 - along ** 2))

	def angle(a, b, axis):
		# from a round to b about an axis, both taken square to it
		a, b = (v - axis * v.dot(axis) for v in (a, b))
		return math.atan2(a.cross(b).dot(axis), a.dot(b))
	# in the arm's own frame, where the upper link's joint lies
	own = stow.to_3x3() @ side
	shares = [1 - (1 - k / 160) ** 2 for k in range(161)]
	low, high = [], []
	for t in shares:
		p, k = bent(t)
		low.append(angle(knee - base, k - base, side))
		high.append(angle(stow.to_3x3() @ (knee - pin), (turned(t).inverted().to_3x3() @ (k - p)), own))
	low, high = (np.unwrap(a) for a in (low, high))

	def link(a, b, sizes, finish="red"):
		# a bar from a to b, chamfered, its sections (share along, width along
		# the hinge, depth along the jet, in, and how far toward the jet's
		# front the section stands off the line, none if not given)
		line = (b - a).normalized()
		deep = side.cross(line).normalized()
		rings = []
		for s, w, d, *off in sizes:
			x, y = w / 2, d / 2
			middle = a + (b - a) * s + ahead * (sum(off) * INCH)
			corner = min(0.25, 0.4 * x, 0.4 * y)
			rings.append([middle + (side * i + deep * j) * INCH for i, j in ((-x, corner - y), (corner - x, -y), (x - corner, -y), (x, corner - y), (x, y - corner), (x - corner, y), (corner - x, y), (-x, y - corner))])
		return finished(outward(loft(rings)), finish)
	across = lambda p, width, r, finish, sides=16: finished(cylinder(p - side * (width / 2 * INCH), p + side * (width / 2 * INCH), r, sides=sides), finish)
	ahead = side.cross(run).normalized()
	if ahead.dot(FORWARD) < 0:
		ahead = -ahead
	width, depth = brace["link"]
	head, stout = brace["head"]
	wall = brace["wall"]
	# the upper link: a channel open ahead, its two sides a fork round the
	# arm's lug, and its lower end between the head's cheeks; its back comes in
	# toward the joint's pin on its way down (at `heel` in from it there), so
	# that folded back to back with the lower link the two lie apart
	heel = 0.25
	reach = lambda s: depth / 2 + (heel - depth / 2) * min(max(s, 0.0), 1.0)
	cut = lambda s: (depth / 2 + reach(s), (depth / 2 - reach(s)) / 2)
	above = [link(pin + side * (sign * (width - wall) / 2 * INCH), knee + side * (sign * (width - wall) / 2 * INCH), [(-0.8 * INCH / upper, wall, depth * 0.7), (0.0, wall, depth), (0.9, wall, *cut(0.9)), (1.0 + 0.5 * INCH / upper, wall, cut(1.0)[0] * 0.8, cut(1.0)[1])]) for sign in (-1, 1)]
	above += [link(pin, knee, [(s, width - wall, wall, wall / 2 - reach(s)) for s in (1.3 * INCH / upper, 1.0)]), across(pin, width + 0.5, 0.4, "chrome", 10)]
	# the lower one: a boss on its pin in the floor, widening to the head,
	# whose two cheeks hold the joint's pin, with a bar across above it
	span = lower / INCH
	inner = width + 0.1
	cheek = (head - inner) / 2
	# its bar set toward the front, away from the arm's lug, which it folds under
	slim = 0.6 * stout
	below = [across(base, brace["foot"], 0.5, "red"), link(base + ahead * ((stout - slim) / 2 * INCH), knee + ahead * ((stout - slim) / 2 * INCH), [(-0.3 / span, brace["foot"], slim * 0.8), (2.4 / span, head, slim), (1 - 0.9 / span, head, slim)])]
	below += [link(knee - run * (1.0 * INCH) + side * (sign * (inner + cheek) / 2 * INCH), knee + run * (0.7 * INCH) + side * (sign * (inner + cheek) / 2 * INCH), [(0.0, cheek, stout), (0.7, cheek, stout), (1.0, cheek, stout * 0.6)]) for sign in (-1, 1)]
	below += [across(knee, head + 0.1, 0.35, "chrome", 10)]
	# the light on the head's front: a white dish with a raised rim, longer
	# along the brace than across it, and the lamp in it
	lamp = brace["lamp"]
	long, short = (v / 2 - lamp["rim"] / 2 for v in lamp["size"])
	face = knee - run * (lamp["below"] * INCH) + ahead * (stout / 2 * INCH)
	oval_ = [face + (run * ((long - short) * (1 if math.sin(a) >= 0 else -1) + short * math.sin(a)) + side * (short * math.cos(a))) * INCH for a in [2 * math.pi * i / 24 for i in range(24)]]
	stock = lambda q: (q - face).normalized()
	rim_, r = [], lamp["rim"] / 2
	for k in range(8):
		a = 2 * math.pi * k / 8
		rim_.append([q + (stock(q) * math.cos(a) + ahead * math.sin(a)) * (r * INCH) + ahead * (r * INCH) for q in oval_])
	n = len(oval_)
	bead = ([v for ring_ in rim_ for v in ring_], [(k * n + i, k * n + (i + 1) % n, ((k + 1) % 8) * n + (i + 1) % n, ((k + 1) % 8) * n + i) for k in range(8) for i in range(n)])
	below += [finished(outward(bead), "white"), finished(outward(loft([[q - ahead * (0.05 * INCH) for q in oval_], [q + ahead * (0.1 * INCH) for q in oval_]])), "white")]
	glass = loft([[face + ahead * (o * INCH) + (run * math.cos(2 * math.pi * i / 16) + side * math.sin(2 * math.pi * i / 16)) * (lamp["bulb"] / 2 * s * INCH) for i in range(16)] for o, s in ((0.05, 1.0), (0.3, 0.95), (0.42, 0.7), (0.5, 0.25))])
	resting = turning(base, side, float(low[0]))
	RESTED["probe_brace_lower"] = resting
	node("probe_brace_lower", hinge=base, mesh=rested(merge(below), resting), paint="red")
	node("lamp_probe", parent="probe_brace_lower", mesh=rested(glass, resting), paint="tail")
	hung = turning(stow @ pin, own, float(high[0])) @ stow
	node("probe_brace_upper", parent="probe", hinge=stow @ pin, mesh=rested(merge(above), hung), paint="red")
	for name, axis_, arm, turns in (("probe_brace_lower", side, resting.to_3x3() @ (knee - base), low), ("probe_brace_upper", own, hung.to_3x3() @ (knee - pin), high)):
		arm = arm - axis_ * arm.dot(axis_)
		curve = [(0.0, 0.0)] + [(share + (1 - share) * t, float(a - turns[0])) for t, a in zip(shares, turns)]
		joint(name, axis_, arm, axis_.cross(arm), "probe", [[round(x, 5), round(y, 4)] for x, y in thinned(curve, KEYED["rotate"])])


def forward_door(mesh, hinge, across, out, riders, root, axis, turn, share):
	# The probe's forward door (layout.probe opening): the panel over the
	# opening ahead of the probe door, a door of its own hinged along its
	# upper edge, since the nozzle leaves past the lower one (from 26 deg
	# round the section to 52). It opens while the probe waits, its first
	# `share` of the stroke, holds open while the probe's parts pass, and
	# closes behind them over as long again, so it stands closed at rest and
	# with the probe out, as dvids6690145 shows it. Its opening is the least
	# that keeps each part the probe carries (riders: its mesh at rest and how
	# many inches off it to stay; the probe door beside it, which it closes
	# against, only out of it) clear at every share of the probe's turn, and
	# it starts to close once no angle it closes through comes so near again
	a, b = hinge
	line = (b - a).normalized()
	if (Matrix.Rotation(0.1, 3, line) @ across - across).dot(out) < 0:
		line = -line   # a positive turn lifts the lower edge out
	turns = [k / 60 for k in range(61)]

	def turned(vertices, centre, direction, angle):
		R = Matrix.Rotation(angle, 3, direction)
		return [centre + R @ (v - centre) for v in vertices]
	carried = {}
	for f in turns:
		posed = [(turned(r[0], root, axis.normalized(), turn * f), r[1], gap) for r, gap in riders]
		carried[f] = [(BVHTree.FromPolygons(vs, fs), vs, gap) for vs, fs, gap in posed]
	poses = {}

	def touches(angle, f):
		if angle not in poses:
			vs = turned(mesh[0], a, line, angle)
			poses[angle] = (BVHTree.FromPolygons(vs, mesh[1]), vs)
		door, vs = poses[angle]
		for k, (tree, theirs, gap) in enumerate(carried[f]):
			# stowed, the probe lies as close under the door as the wells hold it
			gap = gap if f > 0 else 0.0
			if door.overlap(tree) or (gap and (any(tree.find_nearest(v, gap * INCH)[0] is not None for v in vs) or any(door.find_nearest(v, gap * INCH)[0] is not None for v in theirs))):
				return k + 1
		return 0
	angles = [math.radians(d) for d in range(0, 152, 2)]
	opening = next((x for x in angles[1:] if not any(touches(x, f) for f in turns)), None)
	if opening is None:
		raise SystemExit("probe's forward door: no opening up to 150 deg clears the probe through its turn")
	through = [x for x in angles if x <= opening]
	met = [(round(math.degrees(x)), touches(x, 0.0)) for x in through[1:] if touches(x, 0.0)]
	if met:
		raise SystemExit(f"probe's forward door: it meets the stowed probe's parts as it opens (deg, part): {met[:6]}, opening {math.degrees(opening):.0f}")
	# the least share of the turn from which on no angle it closes through
	# comes near the probe's parts
	bad = [f for f in turns if any(touches(x, f) for x in through)]
	clear = next((f for f in turns if not bad or f > max(bad)), None)
	if clear is None:
		raise SystemExit("probe's forward door: the probe out stands in its way")
	shut = share + clear * (1 - share)   # the stroke's share where it starts to close
	done = min(1.0, shut + share)
	if done - shut < 0.02:
		raise SystemExit(f"probe's forward door: no time to close, the probe clear only at {clear:.2f} of its turn")
	ramp = LAYOUT["motion"]["stroke"]["value"]["ramp"]
	inputs = [k / 480 for k in range(481)]

	def angle_at(x):
		if x <= share:
			return opening * stroked(x / share, ramp)
		if x <= shut:
			return opening
		if x <= done:
			return opening * (1 - stroked((x - shut) / (done - shut), ramp))
		return 0.0
	node("probe_door_forward", hinge=a, mesh=mesh)
	joint("probe_door_forward", line, across, out, "probe", [[x, round(y, 4)] for x, y in thinned([(x, angle_at(x)) for x in inputs], KEYED["rotate"])])
	print(f"probe's forward door: opens {math.degrees(opening):.0f} deg over the stroke's first {share:.2f}, starts to close at {shut:.2f}",
		f"(the probe clear at {clear:.2f} of its turn), shut by {done:.2f}")


def pivot(a, b, angle):
	# The point (x, z) about which a turn of `angle` aft toward up (x forward,
	# z up: a vector pointing aft turns toward up) takes the point a to b
	middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
	chord = (b[0] - a[0], b[1] - a[1])
	length = math.hypot(*chord)
	reach = length / 2 / math.tan(angle / 2)
	c, s = math.cos(angle), math.sin(angle)

	def miss(p):
		v = (a[0] - p[0], a[1] - p[1])
		return math.hypot(v[0] * c + v[1] * s + p[0] - b[0], -v[0] * s + v[1] * c + p[1] - b[1])
	return min(((middle[0] - k * chord[1] / length * reach, middle[1] + k * chord[0] / length * reach) for k in (1, -1)), key=miss)


def speedbrake():
	# The dorsal panel between the fins (layout.speedbrake), cut from the
	# spine's skin. Open (tp209033's 60 deg) it stands where the photos put it:
	# its turn takes its closed aft corner onto the photos' about the point
	# that solves, as the hook's travel is solved from its photo point. The
	# photos show nothing at that point and no hinge at the panel's forward
	# edge, which stands 8-10 in off the spine: under the panel only a narrow
	# member painted like it, almost upright on the centreline, and beside it
	# a dark hose rising to it (layout.speedbrake mechanism). The member is
	# built as the actuator: a cylinder turning about its foot's pin in the
	# well and two stages sliding out of it to a lug under the panel, each
	# keyed as finely as its own motion needs, so the stages' end stays on the
	# lug; the hose rides the cylinder from the well to its side
	sb = LAYOUT["speedbrake"]
	front, back, half = sb["front"], sb["back"], sb["half"]
	mech = sb["mechanism"]
	skin_tree = built(["fuselage"])
	turn = math.radians(FACTS["surfaces"]["limits"]["speedbrake"]["up"])
	# a turn of `angle` aft toward up about PORT, in the plane of the
	# stations and waterlines: (x, z) of a point relative to the turn's centre
	rotated = lambda v, angle: Vector((v.x * math.cos(angle) + v.z * math.sin(angle), v.y, -v.x * math.sin(angle) + v.z * math.cos(angle)))
	closed, opened_ = draped(skin_tree, back, half, out=0.15), at(*sb["open"]["aft"])
	x, z = pivot(closed.xz, opened_.xz, turn)
	pole = Vector((x, 0.0, z))
	mesh = cut((front, back), (-half, half))
	seamed("speedbrake")
	OPENINGS["speedbrake"] = {"below": False, "pieces": [[[front, -half], [back, -half], [back, half], [front, half]]]}
	# the lug under the panel near its aft end, carrying the actuator's eye
	act = mech["actuator"]
	foot = at(act["foot"][0], act["foot"][1], 0)
	lug_station, below = act["lug"]
	# the panel's inner face lies a tenth under the skin (cut()): the pin
	# `below` under it, the lug a plate on the centreline from inside the
	# panel down round the pin
	eye = draped(skin_tree, lug_station, 0, out=-0.1) - UP * (below * INCH)
	tops = [draped(skin_tree, lug_station + k, 0, out=-0.05) for k in (-1.2, 1.2)]
	plate = [tops[0], tops[1], eye + AFT * (1.0 * INCH), eye + FORWARD * (1.0 * INCH)]
	lug = merge([loft([[q + PORT * (k * 0.2 * INCH) for q in plate] for k in (1, -1)]), cylinder(eye + PORT * (0.25 * INCH), eye - PORT * (0.25 * INCH), 1.0, sides=12)])   # the eye's boss 0.05 in out of the plate's faces
	node("speedbrake", hinge=pole, mesh=mesh)
	joint("speedbrake", PORT, AFT, UP, "speedbrake", [[0, 0], [1, round(turn, 4)]])
	node("speedbrake_lug", parent="speedbrake", mesh=lug)
	# the actuator's aim and reach through the stroke, sampled finely
	inputs = [k / 240 for k in range(241)]
	eyes = [rotated(eye - pole, turn * x) + pole for x in inputs]
	u0 = (eyes[0] - foot).normalized()
	aims = [math.atan2(u0.z * (e - foot).normalized().x - u0.x * (e - foot).normalized().z, u0.dot((e - foot).normalized())) for e in eyes]
	reaches = [(e - foot).length for e in eyes]
	tube, stages = act["diameters"], act["stages"]
	least, most = reaches[0] / INCH, max(reaches) / INCH
	stroke = (most - least) / stages
	end = 2.5   # in: the last stage's rod end, from its tube to its eye
	length = least - 1.0 - 0.5 * stages - end   # each tube, nested between the foot's boss and the rod end
	if length - stroke < act["overlap"]:
		raise SystemExit(f"speedbrake actuator: {stages} stages of {length:.1f} in overlap by {length - stroke:.1f} in at full stretch")
	print(f"speedbrake: turning {math.degrees(turn):.1f} deg about FS {ORIGIN['station'] - pole.x / INCH:.1f}, WL {pole.z / INCH + ORIGIN['waterline']:.1f};",
		f"the actuator {least:.1f} to {most:.1f} in pin to pin, {stages} stages of {length:.1f} in, each sliding {stroke:.1f}")
	ring = lambda d: cylinder(foot + PORT * (d / 2 * INCH), foot - PORT * (d / 2 * INCH), 1.1, sides=12)
	cylinder_ = merge([cylinder(foot + u0 * (1.0 * INCH), foot + u0 * ((1.0 + length) * INCH), tube[0] / 2, sides=16), ring(tube[0])])
	node("speedbrake_actuator", hinge=foot, mesh=cylinder_)
	joint("speedbrake_actuator", PORT, AFT, UP, "speedbrake", [[x, round(y, 4)] for x, y in thinned(list(zip(inputs, aims)), KEYED["rotate"])])
	names = ("middle", "inner")
	if stages != len(names):
		raise SystemExit(f"speedbrake actuator: built with {len(names)} stages, not {stages}")
	parent, start = "speedbrake_actuator", 1.0
	for k, stage in enumerate(names):
		name = f"speedbrake_actuator_{stage}"
		start += 0.5
		last = k == stages - 1
		if last:
			start = least - end - length
		pieces = [cylinder(foot + u0 * (start * INCH), foot + u0 * ((start + length) * INCH), tube[k + 1] / 2, sides=16)]
		if last:
			# its rod end: a fork straddling the lug's plate, round its pin
			pieces.append(cylinder(foot + u0 * ((least - end) * INCH), eyes[0], 0.6, sides=10))
			pieces += [cylinder(eyes[0] + PORT * (sign * 0.25 * INCH), eyes[0] + PORT * (sign * 0.75 * INCH), 1.1, sides=12) for sign in (1, -1)]
		node(name, parent=parent, hinge=foot, mesh=merge(pieces))
		share = [(x, (r - reaches[0]) / stages) for x, r in zip(inputs, reaches)]
		joint(name, u0, u0, u0, "speedbrake", [[x, round(y, 5)] for x, y in thinned(share, KEYED["slide"])], motion="slide")
		parent = name
	# the hose: from the well up the cylinder's side, at its place in the
	# photos with the panel open, riding the cylinder
	hose = mech["hose"]
	aim = aims[-1]
	back_ = lambda p: rotated(p - foot, -aim) + foot
	base, top = back_(at(*hose["base"])), back_(at(*hose["top"]))
	split = base.lerp(top, hose["fitting"] / ((top - base).length / INCH))
	node("speedbrake_hose", parent="speedbrake_actuator", hinge=foot, mesh=merge([cylinder(base, split, hose["diameters"][0] / 2, sides=12),
		cylinder(split, top, hose["diameters"][1] / 2, sides=10)]), paint="hub")


def bay_roof(station):
	# The main gear's bay's roof at a station: under the inlet duct's lowest
	# point over the bay's plan by layout.wells roof, the duct's floor being
	# the bay's ceiling (duct_ring(), round every other point as built there)
	lo, hi = LAYOUT["wells"]["main"][0][2:4]
	return min(w for _, w, b in duct_ring(station, 2) if lo <= b <= hi) - LAYOUT["wells"]["roof"][0]


def wells():
	# The wells behind the openings (layout.wells): each main gear's bay, the
	# nose gear's, the speedbrake's and the probe's, a box of walls and a roof
	# standing on the closed skin (the main bays' under the inlet ducts,
	# bay_roof(), sloping with them and stationed at their rings); then each
	# opening cut from the skin, the faces cut() copied for each door, so a
	# closed door fills its own hole. Every material is two-sided, so the
	# skin's inside shows where a well reaches past its opening. check.py
	# holds every face inside the airframe
	w = LAYOUT["wells"]
	tree = built(["fuselage"])
	rows, across = 8, 8
	# the skin as built, for its sections at the end walls' stations
	skin_ = NODES["fuselage"].data
	corners_ = [v.co + HINGES["fuselage"] for v in skin_.vertices]
	faces_ = [(list(f.vertices), f.normal.copy()) for f in skin_.polygons]

	def height(station, buttline, below):
		# the skin's waterline at a station and buttline, its lower surface
		# seen from below or its upper from above
		hit = tree.ray_cast(at(station, -100.0 if below else 300.0, buttline), UP if below else DOWN)[0]
		if hit is None:
			raise SystemExit(f"wells: no skin at FS {station:.1f}, BL {buttline:.1f}")
		return hit.z / INCH + ORIGIN["waterline"]

	def foot(station, buttline, below):
		# where a wall meets the skin: its foot UNDER/2 inside it along the
		# skin's normal, as a door's edge band is split (cut()), and the point
		# UNDER inside it, as a cut panel's inner face lies: the band between
		# in the airframe's paint, the well's own finish only inside it. A
		# white foot's straight run between stations passed in and out of the
		# skin's facets and showed through in dashes; a foot on the skin
		# itself, its run standing up to 0.012 in out of the tunnel's hollow
		# between the nacelles and level with it elsewhere, drew there in dots
		ray = UP if below else DOWN
		hit, normal = tree.ray_cast(at(station, -100.0 if below else 300.0, buttline), ray)[:2]
		if hit is None:
			raise SystemExit(f"wells: no skin at FS {station:.1f}, BL {buttline:.1f}")
		inward = -normal if normal.dot(ray) < 0 else normal
		return hit + inward * (UNDER / 2 * INCH), hit + inward * (UNDER * INCH)

	def column(station, buttline, below, top):
		# a wall from its foot under the skin, by its band, to the roof
		hit, start = foot(station, buttline, below)
		end = at(station, top, buttline)
		return [hit] + [start.lerp(end, k / rows) for k in range(rows + 1)]

	def section(station, segment, below, depth):
		# a ring round the well's section: up the low wall, across the roof,
		# down the high wall; its two ends on the skin, the next two UNDER
		# inside it
		_, _, lo, hi, roof = segment
		if depth:
			top = lambda bl: height(station, bl, below) - depth
		elif roof is None:
			# under the duct, and never less than layout.wells roof's least
			# over the skin, which rises at the bay's outboard edge
			roof, least = bay_roof(station), LAYOUT["wells"]["roof"][1]
			top = lambda bl: max(roof, height(station, bl, below) + least)
		else:
			top = lambda bl: roof
		low = column(station, lo, below, top(lo))
		high = column(station, hi, below, top(hi))
		roof_ = [at(station, top(lo + (hi - lo) * j / across), lo + (hi - lo) * j / across) for j in range(1, across)]
		return low + roof_ + list(reversed(high))

	def bottom(station, start, end, centre):
		# the skin across a section from one wall's foot to another's, ends
		# left out: each point on it, and UNDER inside it. Walked along the
		# built skin's own section at the station, corner by corner, the
		# shorter way round: points sampled across it, by rays up (or down)
		# each buttline or from inside the well, joined by chords that stood
		# out of the skin wherever it tucks in or turns into a corner
		x = start.x
		segments = []
		for vertices, normal in faces_:
			# its corners on the plane, and where its edges cross it, each
			# edge read from its lower vertex, so the two faces sharing it
			# cut it at the very same point
			cut = [corners_[i].copy() for i in vertices if corners_[i].x == x]
			for i, j in zip(vertices, vertices[1:] + vertices[:1]):
				i, j = min(i, j), max(i, j)
				p, q = corners_[i], corners_[j]
				if (p.x - x) * (q.x - x) < 0:
					cut.append(p.lerp(q, (x - p.x) / (q.x - p.x)))
			if len(cut) == 2 and (cut[0] - cut[1]).length > 1e-9:
				segments.append((cut[0], cut[1], normal))
		key = lambda v: (round(v.y, 6), round(v.z, 6))
		graph, place, normals = {}, {}, {}
		for p, q, normal in segments:
			for a, b in ((p, q), (q, p)):
				graph.setdefault(key(a), []).append((key(b), (a - b).length))
				place[key(a)] = a
				normals.setdefault(key(a), []).append(normal)
		if not graph:
			raise SystemExit(f"wells: no skin across FS {station:.1f}")
		# where two lofts meet without sharing vertices the section breaks;
		# each loose end joins the nearest other within a twentieth of an inch
		loose = [k for k, links in graph.items() if len(links) == 1]
		for k in loose:
			others = [o for o in loose if o != k and o not in {l for l, _ in graph[k]}]
			if others:
				o = min(others, key=lambda o: (place[o] - place[k]).length)
				gap = (place[o] - place[k]).length
				if gap < 0.05 * INCH:
					graph[k].append((o, gap))
					graph[o].append((k, gap))
		near = lambda v: min(place, key=lambda k: (place[k] - v).length)
		source, target = near(start), near(end)
		# the shortest way along the section between them
		distance, back, frontier = {source: 0.0}, {}, [(0.0, source)]
		while frontier:
			d, k = heapq.heappop(frontier)
			if k == target:
				break
			if d > distance.get(k, math.inf):
				continue
			for other, length in graph[k]:
				if d + length < distance.get(other, math.inf):
					distance[other], back[other] = d + length, k
					heapq.heappush(frontier, (d + length, other))
		if target not in distance:
			raise SystemExit(f"wells: the skin's section at FS {station:.1f} does not join the walls' feet")
		path = [target]
		while path[-1] != source:
			path.append(back[path[-1]])
		path.reverse()
		# the corner nearest a foot can lie past it, across the opening
		for end_, k, along in ((start, 0, 1), (end, -1, -2)):
			if len(path) > 1 and (place[path[along]] - place[path[k]]).dot(end_ - place[path[k]]) > 0:
				path.pop(k)
		points = []
		for k in path:
			on = place[k]
			if min((on - start).length, (on - end).length) < 0.05 * INCH:
				continue
			# inward along the faces' normals, kept in the end wall's plane
			n = sum(normals[k], Vector())
			n.x = 0.0
			inward = -n.normalized() if n.dot(centre - on) < 0 else n.normalized()
			points.append((on + inward * (UNDER / 2 * INCH), on + inward * (UNDER * INCH)))
		return points

	def cap(station, ring, inner, below):
		# a section's end wall, less the smaller section it opens into, and
		# its band along the skin in the paint: (points, [(face, finish)])
		centre = sum(ring, Vector()) / len(ring)
		if inner is None:
			edge = [(ring[-1], ring[-2])] + bottom(station, ring[-1], ring[0], centre) + [(ring[0], ring[1])]
			outline = ring[1:-1] + [q for _, q in edge[1:-1]]
			bands = [edge]
		else:
			right = [(ring[-1], ring[-2])] + bottom(station, ring[-1], inner[-1], centre) + [(inner[-1], inner[-2])]
			left = [(inner[0], inner[1])] + bottom(station, inner[0], ring[0], centre) + [(ring[0], ring[1])]
			outline = ring[1:-1] + [q for _, q in right[1:-1]] + list(reversed(inner[1:-1])) + [q for _, q in left[1:-1]]
			bands = [right, left]
		points = list(outline)
		# one face, split later (mended()) so no triangle lies along its straight
		# runs, as a fill fanning from one end of a run lays them
		faces = [(tuple(range(len(outline))), None)]
		for band in bands:
			base = len(points)
			for on, under in band:
				points += [on, under]
			faces += [((base + 2 * k, base + 2 * k + 2, base + 2 * k + 3, base + 2 * k + 1), "paint") for k in range(len(band) - 1)]
		return points, faces

	def box(segments, below, depth=0.0):
		# the well's walls, roof and end walls over its segments ([FS from, FS
		# to, BL low, BL high, roof WL]), each opening into the next, the
		# larger's end wall round the smaller
		vertices, faces, finishes = [], [], []

		def add(points, polys):
			base = len(vertices)
			vertices.extend(points)
			for f, finish in polys:
				faces.append(tuple(base + i for i in f))
				finishes.append(finish)

		rings = []
		for segment in segments:
			f0, f1 = segment[0], segment[1]
			n = max(2, math.ceil((f1 - f0) / 2.0))
			stations = [f0 + (f1 - f0) * i / n for i in range(n + 1)]
			if segment[4] is None:
				# under the duct: a section at each of its rings, the roof
				# between them running as its floor does
				stations = [f0] + [st for st in duct_stations()[1] if f0 + 0.5 < st < f1 - 0.5] + [f1]
			strip = [section(st, segment, below, depth) for st in stations]
			m = len(strip[0])
			for a, b in zip(strip, strip[1:]):
				add(a + b, [((j, j + 1, m + j + 1, m + j), "paint" if j in (0, m - 2) else None) for j in range(m - 1)])
			rings.append(strip)
		add(*cap(segments[0][0], rings[0][0], None, below))
		add(*cap(segments[-1][1], rings[-1][-1], None, below))
		within = lambda inner, outer: outer[2] <= inner[2] and inner[3] <= outer[3] and (inner[4] <= outer[4] if below else inner[4] >= outer[4])
		for (a, b), (ra, rb) in zip(zip(segments, segments[1:]), zip(rings, rings[1:])):
			if within(b, a):
				add(*cap(a[1], ra[-1], rb[0], below))
			elif within(a, b):
				add(*cap(a[1], rb[0], ra[-1], below))
			else:
				raise SystemExit(f"wells: the sections either side of FS {a[1]} do not nest")
		return vertices, faces, finishes

	def holds(segments, outline, name):
		# every corner of the opening lies within the well's plan
		for f, b in outline:
			if not any(sg[0] - 0.05 <= f <= sg[1] + 0.05 and sg[2] - 0.05 <= b <= sg[3] + 0.05 for sg in segments):
				raise SystemExit(f"wells: {name}'s opening corner FS {f:.2f}, BL {b:.2f} lies outside its well")

	built_ = {}
	for side in (-1, 1):
		name = f"main_{side_name(side)}"
		segments = [[f0, f1, lo, hi, None] if side > 0 else [f0, f1, -hi, -lo, None] for f0, f1, lo, hi in w["main"]]
		built_[name] = (segments, True, 0.0)
	built_["nose"] = (w["nose"], True, 0.0)
	built_["speedbrake"] = (w["speedbrake"]["segments"], False, w["speedbrake"]["depth"])
	for name, (segments, below, depth) in built_.items():
		for piece in OPENINGS[name]["pieces"]:
			holds(segments, piece, name)
		inner = box(segments, below, depth)
		if name == "nose":
			# the skin either side of the drag brace's door, turned up ahead of
			# its bend as the door's front is (actuator()): seen from below
			# through the opening behind the long door, against the end wall
			d = LAYOUT["gear"]["legs"]["nose"]["actuator"]["door"]
			long_ = LAYOUT["gear"]["doors"]["long"]
			for b0, b1 in ((long_["free"][1][1], -d["half"]), (d["half"], long_["hinge"][1][1])):
				stations = [d["bend"], d["bend"] - 0.5, d["bend"] - 1.0, d["front"][0]]
				under = {b: foot(d["bend"], b, below)[0] for b in (b0, b1)}
				points = [under[b] + Vector(((d["bend"] - st) * INCH, 0, (rising(d, st) + UNDER / 2 + 0.01) * INCH)) for st in stations for b in (b0, b1)]
				sheet_ = [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(3)]
				inner = merge([inner, (points, sheet_, ["paint"] * 3)])
		node(f"well_{name}", mesh=inner, paint="paint" if name == "speedbrake" else "white", inside=True)
		if name == "nose":
			# (a flat sheet has no outside for tidy() to find: turned down)
			for f in NODES["well_nose"].data.polygons:
				if f.normal.z > 0.5:
					f.flip()
	# the probe's: a trough under its doors, the skin's own section moved in,
	# starting a tenth of an inch under the skin and as far past the forward
	# door's edges, so its top lies hidden under the rim of the hole, an inch
	# past the narrower probe door's, for the probe between them, and on back
	# under the skin past the probe's root; its inboard wall steps in under the
	# skin's lip to `inboard`, for the canted nozzle and the brace folded there
	bands = OPENINGS["probe"]["bands"]
	depth = w["probe"]["depth"]
	shell = lambda st, th, out: at(st, *reversed(skin(st, th, out)))
	over = 0.1
	wide, narrow = bands[0][1] + over, bands[0][1] + over + 0.4   # the forward band's last ring and the other's first
	start, end = bands[0][0] - over, max(bands[1][1] + over, OPENINGS["probe"]["back"])

	def sides_(st):
		# a ring's two sides, as angles round the section
		(_, _, upper, lower), past = (bands[0], over) if st <= wide else (bands[1], 1.0)
		turn = past / math.hypot(*(a - b for a, b in zip(skin(st, (upper(st) + lower(st)) / 2), half_ring(st)[0])))
		return upper(st) - turn, lower(st) + turn
	lip, inboard = w["probe"]["lip"], w["probe"]["inboard"]
	stations = [start + (wide - start) * i / 5 for i in range(6)] + [narrow + (end - narrow) * i / 11 for i in range(12)]
	rings = []
	for st in stations:
		top, bottom = sides_(st)
		inner = clocked([(st, inboard)])(st)
		angles = [inner + (bottom - inner) * j / 6 for j in range(7)]
		rings.append([shell(st, top, -over), shell(st, top, -lip)] + [shell(st, inner, -lip - (depth - lip) * k / 3) for k in range(4)] + [shell(st, th, -depth) for th in angles[1:-1]] +
			[shell(st, bottom, -over - (depth - over) * k / 4) for k in range(4, -1, -1)])
	vertices, faces = [v for r in rings for v in r], []
	m = len(rings[0])
	for i in range(len(rings) - 1):
		faces += [(i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j) for j in range(m - 1)]
	for ring, st in ((rings[0], start), (rings[-1], end)):
		top, bottom = sides_(st)
		outline = ring + [shell(st, top + (bottom - top) * j / 6, -over) for j in range(5, 0, -1)]
		base = len(vertices)
		vertices += outline
		faces.append(tuple(range(base, base + len(outline))))
	node("well_probe", mesh=(vertices, faces), inside=True)
	node("probe_lock", mesh=merge(probe_lock(LAYOUT["probe"]["lock"], BVHTree.FromPolygons(vertices, faces))))
	opened()


def straight(loop, tolerance=math.radians(0.1)):
	# whether a face's corner turns less than the tolerance from a straight
	# line between its neighbours: a point a cut or a band left on an edge of
	# a face it did not cut. Judged by the turn, not by the distance off the
	# line, as the vertex normal weights each corner by its angle
	a, b, c = loop.link_loop_prev.vert.co, loop.vert.co, loop.link_loop_next.vert.co
	return (b - a).length > 0 and (c - b).length > 0 and (b - a).angle(c - b) < tolerance


def opened():
	# Cuts each opening from the fuselage's skin: for a door cut from the skin
	# (cut()), the faces inside its plan outline on its side, split along the
	# outline's planes as cut() split them; for the probe's, the faces inside
	# the band under each of its doors, split along the planes through its
	# edges' ends and the section's centre
	UNCUT["fuselage"] = built(["fuselage"])
	UNCUT["skin"] = meshed(["fuselage"])
	obj = NODES["fuselage"]
	bm = bmesh.new()
	bm.from_mesh(obj.data)
	bmesh.ops.translate(bm, verts=bm.verts, vec=HINGES["fuselage"])

	liner = lined(obj.data)

	def split(planes, facing, near, least=0.3):
		# a corner within a hundred-thousandth of a metre of a plane is taken
		# as on it, where a new point beside it would leave an edge of no
		# length, whose triangles have no normal. The afterburners' liners
		# (liners()) lie inside, under no opening, and are left whole
		near_ = near
		near = lambda f: f.material_index not in liner and near_(f)
		for point, normal in planes:
			bm.normal_update()
			faces = [f for f in bm.faces if f.normal.dot(facing) > 0 and near(f)]
			geom = faces + list({e for f in faces for e in f.edges}) + list({v for f in faces for v in f.verts})
			bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=point, plane_no=normal)
		bm.normal_update()
		gone = [f for f in bm.faces if f.normal.dot(facing) >= least and near(f) and all((f.calc_center_median() - p).dot(n) < 0 for p, n in planes)]
		bmesh.ops.delete(bm, geom=gone, context="FACES")
		return len(gone)

	removed = {}
	for name, o in OPENINGS.items():
		if "pieces" in o:
			facing = DOWN if o["below"] else UP
			least_ = o.get("least", [])
			least_ = least_ + [0.3] * (len(o["pieces"]) - len(least_))   # pieces added past the doors take the default
			ceilings = o.get("ceilings", {})
			for index, (piece, least) in enumerate(zip(o["pieces"], least_)):
				corners = [at(f, 0, b) for f, b in piece]
				x0, x1 = min(c.x for c in corners) - 0.02, max(c.x for c in corners) + 0.02
				y0, y1 = min(c.y for c in corners) - 0.02, max(c.y for c in corners) + 0.02
				# a piece with a ceiling (cut()'s) leaves the skin above it whole
				top = at(0, ceilings[index], 0).z if index in ceilings else math.inf
				near = lambda f: max(v.co.x for v in f.verts) >= x0 and min(v.co.x for v in f.verts) <= x1 and max(v.co.y for v in f.verts) >= y0 and min(v.co.y for v in f.verts) <= y1 and f.calc_center_median().z <= top
				removed[name] = removed.get(name, 0) + split(sides(piece), facing, near, least)
		else:
			# a band under each door, in eight pieces along the stations, each
			# edge a plane through its ends and the section's centre, moved in
			# by as far as the door's curved edge strays from it there, so the
			# hole never reaches past the closed door. The bands meet at the
			# upright plane through the seam's inboard length
			shell = lambda st, edge: at(st, *reversed(skin(st, edge(st), 0.0)))
			(b0, f0), (b1, f1) = o["seam"]
			meet = at(f0, 0, b0)
			across = UP.cross(at(f1, 0, b1) - meet).normalized()
			across = across if across.dot(AFT) > 0 else -across
			worst, removed[name] = 0.0, 0
			for band, (start, end, upper, lower) in enumerate(o["bands"]):
				cuts = [start + (end - start) * i / 8 for i in range(9)]
				for k, (s0, s1) in enumerate(zip(cuts, cuts[1:])):
					middle = (s0 + s1) / 2
					centre = half_ring(middle)[0]
					axis = at(middle, centre[1], centre[0])
					planes = [(meet, -across) if band == 1 and k == 0 else (at(s0, 0, 0), FORWARD), (meet, across) if band == 0 and k == 7 else (at(s1, 0, 0), AFT)]
					for edge, other in ((upper, lower), (lower, upper)):
						a, b = shell(s0, edge), shell(s1, edge)
						normal = (b - a).cross(axis - a).normalized()
						if normal.dot(shell(middle, other) - a) > 0:
							normal = -normal
						stray = max(abs((shell(s0 + (s1 - s0) * i / 8, edge) - a).dot(normal)) for i in range(9))
						planes.append((a - normal * stray, normal))
						worst = max(worst, stray / INCH)
					outward = (shell(middle, lambda st: (upper(st) + lower(st)) / 2) - axis).normalized()
					# but at the seam, where a plane run on past it cut the skin beyond
					# into a sliver beside a ring, which shaded as a dark notch
					lo, hi = at(s1 + (0.01 if band == 0 and k == 7 else 2), 0, 0).x, at(s0 - 2, 0, 0).x
					# a face reaching into the piece's stations, however far its middle
					# lies (the loft's rings stand 3 in apart): one straddling a piece's
					# end is split there and its part inside cut away, never left as a
					# strip of skin across the hole
					near = lambda f, lo=lo, hi=hi: max(v.co.x for v in f.verts) >= lo and min(v.co.x for v in f.verts) <= hi and f.calc_center_median().y < 0
					removed[name] += split(planes, outward, near)
			print(f"wells: the probe doors' edges stray from their planes by {worst:.3f} in at most, the hole kept inside them")
	# the cuts' slivers of no area, whose normals no facing test can read:
	# where two pieces' cuts meet at a shared corner, an edge of no length
	# first, collapsed to a point (it leaves a facet with two corners in one
	# place, whose triangle no atlas can unfold); then faces of no area
	shared = [at(f, 0, b) for o in OPENINGS.values() for piece in o.get("pieces", []) for f, b in piece]

	def at_corner(e):
		m = (e.verts[0].co + e.verts[1].co) / 2
		return any(math.hypot(m.x - c.x, m.y - c.y) < 0.05 * INCH for c in shared)
	bmesh.ops.collapse(bm, edges=[e for e in bm.edges if e.calc_length() < 1e-6 and at_corner(e)], uvs=False)
	bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-10], context="FACES_ONLY")
	bmesh.ops.translate(bm, verts=bm.verts, vec=-HINGES["fuselage"])
	bm.to_mesh(obj.data)
	bm.free()
	obj.data.update()
	print("wells: skin faces cut away:", json.dumps(removed))


def surface_angle(station, waterline, side):
	# The angle round the section from the top centreline, signed + to
	# starboard, where the skin on that side stands at a waterline
	low, high = 0.0, math.pi
	for _ in range(40):
		middle = (low + high) / 2
		if skin(station, middle)[1] > waterline:
			low = middle
		else:
			high = middle
	return math.copysign((low + high) / 2, side)


def on_skin(station, theta, out=0.0):
	# A point on the fuselage's skin, moved out from it by `out` inches
	bl, wl = skin(station, theta, out)
	return at(station, wl, bl)


def draped(tree, station, buttline, below=False, out=0.0):
	# The point on the built skin straight above (or below) a station and
	# buttline, moved off it by `out` inches along its face's normal
	direction = UP if below else DOWN
	hit, normal = tree.ray_cast(at(station, 0 if below else 250, buttline), direction)[:2]
	if hit is None:
		raise SystemExit(f"no skin at FS {station:.1f} BL {buttline:.1f}")
	return hit - normal * (math.copysign(1, normal.dot(direction)) * out * INCH)


def sides(outline):
	# A convex plan outline's ([FS, BL] corners) edges, each as its vertical
	# plane (a point, its normal pointing away from the middle)
	corners = [at(f, 0, bl) for f, bl in outline]
	middle = sum(corners, Vector()) / len(corners)
	planes = []
	for c0, c1 in zip(corners, corners[1:] + corners[:1]):
		normal = (c1 - c0).cross(UP).normalized()
		if normal.dot(c0 - middle) < 0:
			normal = -normal
		planes.append((c0, normal))
	return planes


UNDER = 0.1   # how far a cut panel's inner face, or a well's wall's foot, lies inside the skin, in


def seat(bm, plan, surface, facing, reach):
	# Each vertex on a cut panel's open edge put back on its plan outline
	# (`plan`, the convex outline's [x, y] corners in order, in the jet's
	# axes) where the cut's cleanup moved it off by less than `reach`: onto a
	# corner of the outline no other vertex holds, where one lies that near,
	# else the nearest point of its edges; then dropped along -`facing` (the
	# panel's side) onto the skin, the BVH `surface`. Collapsing a sliver's
	# short edge moved its corner along that edge, and dropping a narrow
	# triangle left its far corner as the outline, while the hole is cut on
	# the outline exactly (wells()): the speedbrake's forward outboard corner
	# stood 0.025 in inside its side, a crack tapering over 3 in. Returns how
	# many vertices it moved
	corners = [Vector(c) for c in plan]
	edges = list(zip(corners, corners[1:] + corners[:1]))
	rim = [v for v in bm.verts if any(e.is_boundary for e in v.link_edges)]
	taken = {k for k, c in enumerate(corners) if any((v.co.xy - c).length < 1e-7 for v in rim)}
	moved = 0
	for v in rim:
		p = v.co.xy
		free = [k for k, c in enumerate(corners) if k not in taken and (c - p).length < reach]
		if free:
			k = min(free, key=lambda k: (corners[k] - p).length)
			taken.add(k)
			target = corners[k]
		else:
			target = min((a + (b - a) * max(0.0, min(1.0, (p - a).dot(b - a) / (b - a).length_squared)) for a, b in edges), key=lambda q: (q - p).length)
			if (target - p).length >= reach:
				continue
		if (target - p).length < 1e-7:
			continue
		above = Vector((target.x, target.y, v.co.z)) + facing * (20 * reach)
		hit = surface.ray_cast(above, -facing, 40 * reach)[0]
		v.co = hit if hit is not None else Vector((target.x, target.y, v.co.z))
		moved += 1
	return moved


DEEP = 0.5   # a panel cut deeper than this (in) has its inner face drawn in from its outline, clear of its opening as it turns
DRAWN = 0.2   # by this much (in)
ROOM = 1.0   # and what lies this near its outline with it (in)


def ways_in(bm, depth):
	# The way each corner of a skin's faces goes in to an inner face `depth`
	# under it: along the corner's normal, but where two corners stand closer
	# than their normals draw together over that depth the inner face would
	# turn over between them, so the corners of each such face go in together,
	# along their mean, until none turns over
	ways = {v: v.normal.copy() for v in bm.verts}
	for _ in range(40):
		over = [f for f in bm.faces if len(f.verts) == 3 and (lambda a, b, c: (b - a).cross(c - a))(*(v.co - ways[v] * depth for v in f.verts)).dot(f.normal) <= 0]
		if not over:
			return ways
		for f in over:
			mean = sum((ways[v] for v in f.verts), Vector()).normalized()
			for v in f.verts:
				ways[v] = mean
	raise SystemExit(f"a panel {depth / INCH:.1f} in deep whose inner face will not lie flat")


def seam_along(seams, a, b):
	# whether an outline's side runs along one of the seams, [FS, BL] pairs
	return any(all(min(math.dist(p, q) for q in pair) < 0.01 for p in (a, b)) for pair in seams)


def drawn_in(bm, ways, sides, depth):
	# Draws the inner face of a deep panel in from its outline's sides, DRAWN
	# at each, along the skin, so that it lies no deeper where that slopes:
	# square to the skin, its edge swept through its opening's end as
	# its door began to turn, about a hinge a little off that end's square.
	# What lies nearer a side than ROOM goes in with it, less the further off
	# it stands, so that the points beside a side or a corner keep their order
	# and no face between them turns over
	middle = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
	for a, b in sides:
		run = Vector((b.x - a.x, b.y - a.y, 0)).normalized()
		across = Vector((-run.y, run.x, 0))
		if (middle - a).dot(across) < 0:
			across = -across
		for v in bm.verts:
			off = (v.co - a).dot(across) / (ROOM * INCH)
			if off < 1:
				along = (across - v.normal * across.dot(v.normal)).normalized()
				ways[v] = ways[v] - along * (DRAWN * INCH * (1 - max(off, 0)) / depth)


def cut(stations, buttlines, below=False, proud=0.0, under=UNDER, outline=None, inside=None, seams=(), least=0.3, edge=None, ceiling=None, plain=()):
	# A thin panel cut from the built fuselage's own skin between two
	# stations and two buttlines, or inside a convex plan `outline` of
	# [FS, BL] corners, on its top or its bottom: its outer face `proud` off
	# every facet (on them: wells() cuts the skin under it away along the
	# same planes, so it closes the hole flush, as the real doors do; stood
	# 0.15 in off, its edge was a step whose side the viewer's lamp lit as a
	# light line round every closed door), its inner `under` beneath, its edges closed, but for those
	# along `seams` ([FS, BL] pairs), where another panel of the same part
	# goes on; with `inside`, its inner face and its edges below the skin in
	# that finish, the band of its edges standing proud of the skin in the
	# outer face's; with `edge`, its edges below a tenth of an inch of the
	# skin's paint in that finish instead (a door's red or dark edges), those along
	# `plain` ([FS, BL] pairs) staying in the inside's. It takes the
	# skin's facets turned to its side by at least `least` (the cosine of
	# their slope), and with `ceiling` (a waterline) only those whose middle
	# stands under it: a plan the length of a section takes in the facets of
	# every crease turned its way, top and bottom alike
	bm = bmesh.new()
	bm.from_mesh(NODES["fuselage"].data)
	bmesh.ops.translate(bm, verts=bm.verts, vec=HINGES["fuselage"])
	# the afterburners' liners (liners()) lie inside, under no panel: their
	# floors face up within the speedbrake's plan, and the panel took them
	bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in lined(NODES["fuselage"].data)], context="FACES")
	surface = BVHTree.FromBMesh(bm)
	if outline is None:
		(front, back), ys = stations, sorted(-b * INCH for b in buttlines)
		planes = ((at(front, 0, 0), FORWARD), (at(back, 0, 0), AFT), (Vector((0, ys[1], 0)), PORT), (Vector((0, ys[0], 0)), -PORT))
		plan = [(at(front, 0, 0).x, ys[0]), (at(front, 0, 0).x, ys[1]), (at(back, 0, 0).x, ys[1]), (at(back, 0, 0).x, ys[0])]
	else:
		planes = sides(outline)
		plan = [(at(f, 0, b).x, at(f, 0, b).y) for f, b in outline]
	for point, normal in planes:
		bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=point, plane_no=normal, clear_outer=True)
	# a plane through the skin's own vertices (the centreline seam) leaves
	# slivers of no area, whose normals no facing test can read
	bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-10], context="FACES_ONLY")
	bm.normal_update()
	facing = DOWN if below else UP
	bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.dot(facing) < least], context="FACES")
	if ceiling is not None:
		top = at(0, ceiling, 0).z
		bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z > top], context="FACES")
	# a sliver a cut left (an edge shorter than a twentieth of an inch, or a
	# triangle narrower than a fiftieth across its longest edge), which
	# moving the corners out along their normals can turn inside out; in
	# triangles, as the model is exported
	bmesh.ops.triangulate(bm, faces=bm.faces[:])
	bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=0.05 * INCH)
	bmesh.ops.triangulate(bm, faces=bm.faces[:])
	bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-10 or 2 * f.calc_area() / max(e.calc_length() for e in f.edges) < 0.02 * INCH], context="FACES_ONLY")
	bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
	seat(bm, plan, surface, facing, 0.05 * INCH)
	bm.normal_update()
	index = {v: i for i, v in enumerate(bm.verts)}
	n = len(index)
	inward = ways_in(bm, under * INCH)
	if under > DEEP:
		drawn_in(bm, inward, [(at(f, 0, b), at(g, 0, c)) for (f, b), (g, c) in zip(outline, outline[1:] + outline[:1]) if not seam_along(seams, (f, b), (g, c))], under * INCH)
	vertices = [v.co + v.normal * (proud * INCH) for v in bm.verts] + [v.co - inward[v] * (under * INCH) for v in bm.verts]
	faces = [tuple(index[v] for v in f.verts) for f in bm.faces]
	faces += [tuple(n + index[v] for v in reversed(f.verts)) for f in bm.faces]
	outer = len(bm.faces)

	def seam(e, lines=seams):
		# an edge lying along one of the lines, in plan
		m = (e.verts[0].co + e.verts[1].co) / 2
		f, b = ORIGIN["station"] - m.x / INCH, -m.y / INCH
		for (f0, b0), (f1, b1) in lines:
			dx, dy = f1 - f0, b1 - b0
			k = max(0.0, min(1.0, ((f - f0) * dx + (b - b0) * dy) / (dx * dx + dy * dy)))
			if math.hypot(f - f0 - dx * k, b - b0 - dy * k) < 0.01:
				return True
		return False
	# with an inside finish, each edge split on a ring of corners half its
	# depth under the skin (a tenth of an inch with an edge finish): in the
	# outer finish down past the hole's rim, so the inside's never shows on
	# the rim itself
	finishes = [None] * outer + [inside] * outer
	level = {}
	band = 0.1 if edge else under / 2
	for e in bm.edges:
		if len(e.link_faces) == 1 and not seam(e):
			a, b = (index[v] for v in e.verts)
			SEAMS.append((np.array(vertices[a]), np.array(vertices[b])))
			if not inside:
				faces.append((a, b, n + b, n + a))
				continue
			for v in e.verts:
				if v not in level:
					level[v] = len(vertices)
					vertices.append(v.co - v.normal * (band * INCH))
			c, d = (level[v] for v in e.verts)
			faces += [(a, b, d, c), (c, d, n + b, n + a)]
			finishes += [None, inside if not edge or seam(e, plain) else edge]
	bm.free()
	if inside:
		return vertices, faces, finishes
	return vertices, faces


def blister(station, waterline, side, length, width, proud, along=12, around=10, power=None, aft=None):
	# A fairing on the skin centred at a station and waterline on that side:
	# half an ellipsoid, `length` along the stations, `width` round the
	# section and standing `proud` off the skin, in inches; with a power, one
	# drawn out to a point at both ends instead (layout.blisters), its aft end
	# by a power of its own if given one
	theta = surface_angle(station, waterline, side)
	middle = on_skin(station, theta)

	def spread(way):
		# how far round the section half the width reaches, each way: the
		# section's radius changes across it
		low, high = 0.0, math.radians(60)
		for _ in range(30):
			turn = (low + high) / 2
			low, high = (turn, high) if (on_skin(station, theta + way * turn) - middle).length < width / 2 * INCH else (low, turn)
		return low
	reach = {way: spread(way) for way in (-1, 1)}
	rings = []
	for i in range(along + 1):
		u = -0.97 + 1.94 * i / along
		s = math.sqrt(1 - u * u)
		if power:
			u = math.sin(math.pi / 2 * u) * 0.99   # closer rings toward the points
			s = 1 - abs(u) ** (aft if aft and u > 0 else power)
		rings.append([on_skin(station + u * length / 2, theta + math.cos(math.pi * k / around) * reach[1 if k * 2 < around else -1] * s,
			math.sin(math.pi * k / around) * proud * s) for k in range(around + 1)])
	return loft(rings)


def teardrop(tree, spec, side):
	# A fairing on the skin, its front round and its aft end drawn out to a point
	# (layout.antennas shoulder), and the sealant round its foot: along its
	# length its middle's buttline on the skin, the share of its height its
	# crest stands to and the share of its half-width its foot spreads to; its
	# section two sides rising to a crest rounded over `round` of its half-width
	stations = [st for (a, *_), (b, *_) in zip(spec["along"], spec["along"][1:]) for st in (a, a + (b - a) / 2)] + [spec["along"][-1][0]]
	lines = [[(row[0], row[k]) for row in spec["along"]] for k in (1, 2, 3)]
	soft = spec["round"]
	full = math.sqrt(1 + soft * soft) - soft

	def on(st, middle, across, out):
		# a point `across` inches round the skin from the middle's, off it
		hit, normal = tree.ray_cast(at(st, 250, side * middle), DOWN)[:2]
		lean = max(0.3, normal.dot(UP))
		foot = draped(tree, st, side * (middle + across * lean))
		return foot + normal * (out * INCH)
	rings, inner, outer = [], [], []
	for st in stations:
		middle, crest, spread = (smooth(line, st) for line in lines)
		half = spec["width"] / 2 * max(spread, 0.02)
		section = [(k / 6, (math.sqrt(1 + soft * soft) - math.sqrt((k / 6) ** 2 + soft * soft)) / full) for k in range(-6, 7)]
		rings.append([on(st, middle, u * half, h * spec["proud"] * max(crest, 0.0) - 0.05) for u, h in section])
	# (open underneath: its underside lay in the skin, baked black; and at its
	# ends, where it comes down to a line under the skin)
	vertices, faces = outward(loft(rings))
	body = vertices, [f for f in faces if {i % len(rings[0]) for i in f} != {0, len(rings[0]) - 1} and len({i // len(rings[0]) for i in f}) > 1]
	plan = [(st, smooth(lines[0], st), spec["width"] / 2 * smooth(lines[2], st)) for st in stations]
	edge = [(st, m, h) for st, m, h in plan] + [(st, m, -h) for st, m, h in reversed(plan)]
	middle = sum(np.array([st, m + h]) for st, m, h in edge) / len(edge)
	for (s0, m0, h0), (s1, m1, h1), (s2, m2, h2) in zip(edge[-1:] + edge[:-1], edge, edge[1:] + edge[:1]):
		run = np.array([s2 - s0, h2 - h0])
		away = np.array([run[1], -run[0]]) / max(np.linalg.norm(run), 1e-9)
		if away @ (s1 - middle[0], m1 + h1 - middle[1]) < 0:
			away = -away
		inner.append(on(s1, m1, h1, 0.03))
		outer.append(on(s1 + away[0] * spec["seal"], m1, h1 + away[1] * spec["seal"], 0.03))
	n = len(inner)
	low = [p - UP * (0.08 * INCH) for p in outer]
	faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	faces = [q if up_facing(inner + outer, q) else q[::-1] for q in faces]
	centre = sum(inner, Vector()) / n
	skirt = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	if (outer[1] - outer[0]).cross(low[0] - outer[0]).dot(outer[0] - centre) < 0:
		skirt = [q[::-1] for q in skirt]
	return body, merge([(inner + outer, faces), (outer + low, skirt)])


def inside(point, outline):
	# whether a point lies inside a closed outline, both in a plane
	x, y = point
	return sum((y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0) for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1])) % 2 == 1


def eased(outline, radius, pieces=4):
	# A closed outline with its corners rounded, each over `radius` along its
	# sides, or half the shorter one
	out = []
	for before, corner, after in zip(outline[-1:] + outline[:-1], outline, outline[1:] + outline[:1]):
		p, c, q = (np.array(v, float) for v in (before, corner, after))
		reach = min(radius, np.linalg.norm(p - c) / 2.001, np.linalg.norm(q - c) / 2.001)
		a, b = c + (p - c) / np.linalg.norm(p - c) * reach, c + (q - c) / np.linalg.norm(q - c) * reach
		out += [tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * c + t * t * b) for t in (i / pieces for i in range(pieces + 1))]
	return out


def stepped(outline, step, split=None, bow=0.01):
	# A closed convex outline with a corner at least every `step` along it, and
	# where it meets the line at `split` along its first axis. Its straight
	# sides bow out by `bow` at their middles: a triangle between three corners
	# of one straight side has no area, and rounding puts it in or out at will
	out = []
	centre = np.mean(outline, 0)
	for a, b in zip(outline, outline[1:] + outline[:1]):
		a, b = np.array(a, float), np.array(b, float)
		count = max(1, math.ceil(math.dist(a, b) / step))
		cuts = {i / count for i in range(count)}
		if split is not None and (a[0] - split) * (b[0] - split) < 0:
			at_ = float((split - a[0]) / (b[0] - a[0]))
			cuts = {t for t in cuts if t == 0 or abs(t - at_) > 0.25 / count} | {at_}
		away = np.array([b[1] - a[1], a[0] - b[0]]) / max(math.dist(a, b), 1e-9)
		away = away if away @ ((a + b) / 2 - centre) > 0 else -away
		for t in sorted(cuts):
			p = a + (b - a) * t + away * (4 * t * (1 - t) * bow * min(1.0, math.dist(a, b) / step))
			out.append((float(split) if split is not None and abs(p[0] - split) < 2 * bow else float(p[0]), float(p[1])))
	return out


def tiled(outline, holes, step, split=None):
	# The plane inside a closed outline, less its holes, in triangles about
	# `step` across, none of them across the line at `split` along its first
	# axis: their corners and their faces
	from mathutils.geometry import delaunay_2d_cdt
	rings = [outline] + holes
	points, edges = [], []
	for ring in rings:
		start = len(points)
		points += ring
		edges += [(start + i, start + (i + 1) % len(ring)) for i in range(len(ring))]
	if split is not None:
		met = [i for i, p in enumerate(outline) if p[0] == split]
		if len(met) != 2:
			raise SystemExit(f"an outline meets the line at {split} at {len(met)} of its corners, not two")
		edges.append(tuple(met))
	low, high = np.min(outline, 0), np.max(outline, 0)
	sides = np.array([(points[i], points[j]) for i, j in edges], float)
	run = sides[:, 1] - sides[:, 0]
	for x in np.arange(low[0] + step / 2, high[0], step):
		for y in np.arange(low[1] + step / 2, high[1], step):
			t = np.clip((((x, y) - sides[:, 0]) * run).sum(1) / (run * run).sum(1), 0, 1)
			if np.linalg.norm(sides[:, 0] + run * t[:, None] - (x, y), axis=1).min() > step * 0.45 and inside((x, y), outline) and not any(inside((x, y), h) for h in holes):
				points.append((float(x), float(y)))
	corners, _, faces = delaunay_2d_cdt([Vector(p) for p in points], edges, [], 0, 1e-5)[:3]
	corners = [(c.x, c.y) for c in corners]
	middle = lambda f: tuple(sum(corners[i][k] for i in f) / len(f) for k in (0, 1))
	faces = [tuple(f) for f in faces if inside(middle(f), outline) and not any(inside(middle(f), h) for h in holes)]
	return corners, faces


def gun_rise(station, buttline):
	# How far off the skin the gun's muzzle fairing stands (layout.gun rise),
	# in, and the skin's cover behind it: most at the plate's aft edge's
	# middle, falling to none at its front and its sides, and behind it down
	# to the skin again by the station layout.gun cover
	g = LAYOUT["gun"]
	half = g["outline"]
	front, (back, wide) = half[0][0], half[-1]
	reach = float(np.interp(station, [p[0] for p in half], [p[1] for p in half])) if station <= back else wide
	along = (station - front) / (back - front) if station <= back else 1 - ease((station - back) / (g["cover"] - back))
	return g["rise"] * max(0.0, along) * max(0.0, 1 - (buttline / max(reach, 1e-6)) ** 2)


def gun_cover_outline(gap=0.06):
	# The skin's cover behind the gun's muzzle fairing (layout.gun), [FS, BL]:
	# as wide as the fairing's aft edge, from it to the station the skin has
	# come down by, but for where the probe's forward door lies (layout.probe
	# forward), which rises with it: it stops `gap` short of the door's front,
	# where that stands behind the fairing, and of its upper edge
	g, door = LAYOUT["gun"], LAYOUT["probe"]
	(back, wide), end, front = g["outline"][-1], g["cover"], door["opening"] - gap
	if front >= end:
		return [(back, -wide), (back, wide), (end, wide), (end, -wide)]
	beside = lambda f: float(np.interp(f, *zip(*door["forward"]["upper"]))) - gap
	ahead = [(back, wide), (front, wide)] if front > back + 0.01 else []
	return [(back, -wide)] + ahead + [(f, beside(f)) for f in np.linspace(max(front, back), end, 7)] + [(end, -wide)]


def muzzle():
	# The gun's muzzle fairing on top of the nose behind the radome's skin
	# (layout.gun): a plate of bare metal on the skin, rising from its front and
	# its sides to its aft edge's middle, the gun's port through it on the
	# centreline and a vent either side, each open to a pocket under the skin:
	# the port's a trough deepening aft, black; a vent's deep at its front and
	# ramping up to the skin at its aft end, black but for the ramp. The skin
	# under the plate is cut away (opened()), and behind it a cover of the
	# skin's own paint takes its aft edge's rise down to the skin again, the
	# probe's forward door rising beside it (gun_cover_outline())
	g = LAYOUT["gun"]
	tree = built(["fuselage"])
	half = [tuple(p) for p in g["outline"]]   # [FS, BL] from the front on the centreline round to the aft corner
	outline = half + [(f, -b) for f, b in reversed(half) if b > 0]
	front, back, wide = half[0][0], half[-1][0], half[-1][1]

	def on(f, b, depth=0.0, lean=0.0):
		# a point on the plate, or a depth under it along a line leaning in
		# toward the jet's axis
		hit = tree.ray_cast(at(f, 250, b), DOWN)[0]
		if hit is None:
			raise SystemExit(f"layout.gun: no skin at FS {f:.1f} BL {b:.1f}")
		return hit + UP * ((gun_rise(f, b) + 0.03) * INCH) + (DOWN * math.cos(lean) + PORT * (math.copysign(1, b) * math.sin(lean))) * (depth * INCH)

	holes, pieces = [], []
	port, vent = g["port"], g["vent"]
	mirrored = [(f, -b) for f, b in reversed(vent["outline"])]
	for ring, spec, lean in ((port["outline"], port, 0.0), (vent["outline"], vent, math.radians(vent["lean"])), (mirrored, vent, math.radians(vent["lean"]))):
		ring = stepped(eased([tuple(p) for p in ring], spec["corner"]), 0.4, None if spec is port else spec["dark"])
		holes.append(ring)
		first, last = min(p[0] for p in ring), max(p[0] for p in ring)
		if spec is port:
			# deepening aft from its lip, black all over
			deep = lambda f, b: spec["depth"][0] + (spec["depth"][1] - spec["depth"][0]) * ((f - first) / (last - first)) ** 0.7
			dark = lambda f: True
		else:
			deep = lambda f, b: spec["depth"] * (1 - ease((f - spec["ramp"]) / (last - spec["ramp"])))
			dark = lambda f: f < spec["dark"]
		corners, faces = tiled(ring, [], 0.6, None if spec is port else spec["dark"])
		floor = [on(f, b, max(0.05, deep(f, b)), lean) for f, b in corners]
		pieces.append((floor, [f if up_facing(floor, f) else f[::-1] for f in faces], ["rubber" if dark(sum(corners[i][0] for i in f) / len(f)) else None for f in faces]))
		centre = sum((on(f, b) for f, b in ring), Vector()) / len(ring)
		rim, foot = [on(f, b) for f, b in ring], [on(f, b, max(0.05, deep(f, b)), lean) for f, b in ring]
		n = len(ring)
		walls = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
		normal = (rim[1] - rim[0]).cross(foot[0] - rim[0])
		if normal.dot(centre - rim[0]) < 0:
			walls = [w[::-1] for w in walls]
		pieces.append((rim + foot, walls, ["rubber" if dark((ring[i][0] + ring[(i + 1) % n][0]) / 2) else None for i in range(n)]))

	def sheet(outline, holes, sunk=0.0):
		# a plate on the skin inside an outline, and its edge down into the
		# skin; its edge where it lies on the skin let in under it by `sunk`
		edge = stepped(outline, 0.8)
		corners, faces = tiled(edge, holes, 1.0)
		low = [p for p in edge if gun_rise(*p) < 0.01]
		top = lambda f, b: on(f, b) - UP * (sunk * INCH if any(math.dist((f, b), p) < 1e-3 for p in low) else 0.0)   # the triangulation's corners come back rounded
		plate = [top(f, b) for f, b in corners]
		n = len(edge)
		# the outline's way round, seen from above
		area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(edge, edge[1:] + edge[:1]))
		rim, foot = [top(f, b) for f, b in edge], [on(f, b, gun_rise(f, b) + 0.2) for f, b in edge]
		skirt = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
		return [(plate, [f if up_facing(plate, f) else f[::-1] for f in faces]), (rim + foot, [w[::-1] for w in skirt] if area > 0 else skirt)]
	pieces += sheet(outline, holes)
	node("gun_fairing", mesh=merge(pieces), out=(on((front + holes[0][0][0]) / 2, 0.0), UP))
	OPENINGS["gun"] = {"below": False, "pieces": [[[f + (0.08 if f < (front + back) / 2 else -0.08), b * (1 - 0.08 / wide)] for f, b in outline]]}
	node("gun_cover", mesh=merge(sheet(gun_cover_outline(), [], 0.08)))
	MARKS["gun_fairing_front"] = (on(front, 0.0), "gun_fairing")
	MARKS["gun_fairing_aft_left"], MARKS["gun_fairing_aft_right"] = (on(back, -wide), "gun_fairing"), (on(back, wide), "gun_fairing")


def up_facing(vertices, face):
	# whether a face's corners run anticlockwise seen from above
	a, b, c = (vertices[i] for i in face[:3])
	return (b - a).cross(c - a).z > 0


def patch(station, theta, outline, out):
	# Points laid on the fuselage's skin round a point on it: `outline`
	# [(along the stations, round the section)] in inches from that point,
	# each moved `out` inches off the skin
	centre, _ = half_ring(station)
	bl, wl = skin(station, theta)
	reach = math.hypot(bl, wl - centre[1])
	return [on_skin(station + a, theta + r / reach, out) for a, r in outline]


def turned(start, axis, profile, sides=16):
	# A closed body of revolution from `start` along `axis`: its profile
	# [(inches along the axis, radius in inches)]
	axis = axis.normalized()
	u = axis.orthogonal().normalized()
	v = axis.cross(u)
	return loft([[start + axis * (d * INCH) + (u * math.cos(2 * math.pi * i / sides) + v * math.sin(2 * math.pi * i / sides)) * (r * INCH)
		for i in range(sides)] for d, r in profile])


def blade(root, foot, thickness):
	# A strut of symmetric sections (the NACA 65A form) from its root's chord
	# to its foot's, each a (leading, trailing) pair of points, `thickness`
	# [root, foot] inches through at their thickest
	span = (foot[0] + foot[1] - root[0] - root[1]) / 2
	rings = []
	for (lead, trail), t in zip((root, foot), thickness):
		chord = trail - lead
		across = chord.cross(span).normalized() * chord.length
		form = airfoil(100 * t * INCH / chord.length)
		upper = [lead + chord * x + across * y for x, y in form]
		lower = [lead + chord * x - across * y for x, y in reversed(form[1:])]
		rings.append(upper + (lower[1:] if form[-1][1] == 0 else lower))
	return loft(rings)


def slab(corners, thickness):
	# A thin plate on four corners, `thickness` inches through
	a, b, c, d = corners
	normal = (b - a).cross(d - a).normalized() * (thickness * INCH / 2)
	vertices = [p - normal for p in corners] + [p + normal for p in corners]
	faces = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
	return vertices, faces


def probe_lock(spec, trough):
	# What stands on the floor of the probe's trough (its tree) under its
	# stowed arm (layout.probe lock): a red bracket, its foot 0.05 in over the
	# sloping floor all along it, the red drum across it and the white block ahead of that,
	# each a closed piece in its finish
	def boxed(p):
		(f0, f1), (b0, b1) = p["stations"], p["buttlines"]
		top = [at(f, p["waterlines"][-1], b) for f, b in ((f0, b0), (f1, b0), (f1, b1), (f0, b1))]
		if len(p["waterlines"]) > 1:
			return loft([[at(f, p["waterlines"][0], b) for f, b in ((f0, b0), (f1, b0), (f1, b1), (f0, b1))], top])
		return loft([[p - Vector((0, 0, (crossings(trough, p, DOWN)[0] - 0.05) * INCH)) for p in top], top])
	d = spec["drum"]
	station, waterline, buttline = d["at"]
	drum_ = cylinder(at(station, waterline, buttline - d["length"] / 2), at(station, waterline, buttline + d["length"] / 2), d["diameter"] / 2, sides=16)
	return [finished(boxed(spec["bracket"]), "red"), finished(drum_, "red"), finished(boxed(spec["block"]), "white")]


def nose_blade(b, keel):
	# The blade antenna under the nose (layout.blade) and the plate it stands
	# on, as two closed pieces, on a keel whose waterline at a station `keel`
	# gives: the blade from an inch inside the skin down to its bottom edge,
	# its corners there rounded, thinned in from its front and aft edges
	start, end, low = b["bottom"]
	(run, thin), radius, half = b["edge"], b["corner"], b["thickness"] / 2
	top = keel((b["from"] + b["to"]) / 2)
	rings = []
	for waterline in [top + 1.0, low + radius] + [low + radius * (1 - math.sin(math.radians(a))) for a in (22.5, 45, 67.5, 90)]:
		share = (waterline - low) / (top - low)
		inset = radius - math.sqrt(max(0.0, radius ** 2 - max(0.0, low + radius - waterline) ** 2))
		front, back = start + (b["from"] - start) * share + inset, end + (b["to"] - end) * share - inset
		rings.append([at(s, waterline, w) for s, w in ((front, -thin / 2), (front + run, -half), (back - run, -half), (back, -thin / 2), (back, thin / 2), (back - run, half), (front + run, half), (front, thin / 2))])
	f = b["foot"]
	(leaves, full, eases, meets), wide, bevel = f["stations"], f["half"], f["bevel"]
	plate = []
	for station, deep in ((leaves, 0.02), (full, f["deep"]), (eases, f["deep"]), (meets, 0.02)):
		skin = keel(station)
		plate.append([at(station, skin + up, w) for up, w in ((0.4, -wide), (-deep / 2, -wide), (-deep, bevel - wide), (-deep, wide - bevel), (-deep / 2, wide), (0.4, wide))])
	return [outward(loft(rings)), outward(loft(plate))]


def fittings():
	# What stands on the nose's skin, from the photos and tm101724 (facts.json
	# layout.aoa, pitot, blisters, formation and blade): the
	# angle-of-attack probes, the pitot-static tubes, the antenna fairings
	# and ECM covers, the formation light strips and the blade under the nose
	aoa, pitot = LAYOUT["aoa"], LAYOUT["pitot"]
	for side in (-1, 1):
		name = side_name(side)
		# angle-of-attack probe: a dark ring standing off the skin and the probe
		# straight out of it, bare metal (layout.paint parts), tapering the
		# whole way out (the photos' profile) to a rounded blunt tip
		theta = surface_angle(aoa["station"], aoa["waterline"], side)
		base = on_skin(aoa["station"], theta)
		out = (on_skin(aoa["station"], theta, 1.0) - base).normalized()
		# the ring's foot sunk past the skin's curve across it, its edge eased;
		# the probe from inside it, so that neither lays a disc on the other
		width, thick = aoa["foot"]
		# the ring laid on the skin, which falls away forward under it, where
		# the probe stands straight out to the side
		ahead, behind = (on_skin(aoa["station"] + s, surface_angle(aoa["station"] + s, aoa["waterline"], side)) for s in (-width / 2, width / 2))
		over, below = (on_skin(aoa["station"], surface_angle(aoa["station"], aoa["waterline"] + s, side)) for s in (width / 2, -width / 2))
		square = (behind - ahead).cross(over - below).normalized()
		square = square if square.dot(out) > 0 else -square
		foot = finished(turned(base, square, [(-0.15, width / 2), (thick * 0.6, width / 2), (thick, width / 2 - 0.06)], sides=24), "rubber")
		profile = [(-0.1, aoa["profile"][0][1] / 2)] + [(thick + d, w / 2) for d, w in aoa["profile"]]
		last, radius = profile[-1]
		profile += [(last + radius * math.sin(math.radians(a)), radius * math.cos(math.radians(a))) for a in (40, 70, 88)]
		node(f"aoa_{name}", mesh=merge([turned(base, out, profile, sides=20), foot]))
		MARKS[f"aoa_{name}"] = (base, f"aoa_{name}")
		# pitot-static tube: a strut of aerofoil section swept forward and down
		# from a dark plate on the skin, canted outboard to the tube; the tube
		# runs forward from the strut's trailing foot, round at its aft end,
		# tapering to its open tip
		fore, aft = pitot["root"]
		middle = (fore + aft) / 2
		bl = math.copysign(pitot["buttline"], skin(middle, surface_angle(middle, pitot["waterline"], side))[0])
		(point, end), (lead, trail) = pitot["tip"], pitot["foot"]

		def axis(station):
			# the tube's centre at a station
			return at(station, end + pitot["rise"] * (station - point) / (trail - point), bl)

		roots = [on_skin(st, surface_angle(st, pitot["waterline"], side), -0.4) for st in (fore, aft)]
		strut = blade((roots[0], roots[1]), (axis(lead), axis(trail)), pitot["thickness"])
		radius = pitot["tube"] / 2
		length = (axis(trail) - axis(point)).length / INCH
		end_cap = [(length - radius + radius * math.sin(math.radians(a)), radius * math.cos(math.radians(a))) for a in (0, 40, 70, 88)]
		tube = turned(axis(point), axis(trail) - axis(point), [(d, w / 2) for d, w in pitot["profile"]] + end_cap)

		def laid(outline, out):
			return [on_skin(s, surface_angle(s, w, side), out) for s, w in outline]

		outline = pitot["plate"]
		centre = (sum(s for s, _ in outline) / len(outline), sum(w for _, w in outline) / len(outline))
		inner = [(centre[0] + (s - centre[0]) / 2, centre[1] + (w - centre[1]) / 2) for s, w in outline]
		plate = finished(loft([laid(outline, -0.05), laid(outline, STANDOFF), laid(inner, STANDOFF)]), "rubber")
		node(f"pitot_{name}", mesh=merge([strut, tube, plate]), paint="chrome")
		MARKS[f"pitot_tip_{name}"] = (axis(point), f"pitot_{name}")
		# fairings: the ECM covers and the photos' antenna fairings, the upper
		# one a part of its own for its cream paint (layout.paint parts)
		pieces = {key: blister((spec["from"] + spec["to"]) / 2, spec["waterline"], side, spec["to"] - spec["from"], spec["width"], spec["proud"], power=spec["power"], aft=spec.get("aft"))
			for key, spec in LAYOUT["blisters"].items() if isinstance(spec, dict)}
		node(f"fairing_upper_{name}", mesh=pieces.pop("upper"))
		node(f"fairings_{name}", mesh=merge(list(pieces.values())))
		# formation light strip, flush with the skin, in its panels
		f = LAYOUT["formation"]
		pieces = []
		for first, last in panes(f["to"] - f["from"], f["panes"], f["gap"]):
			rings = []
			for i in range(5):
				st = f["from"] + first + (last - first) * i / 4
				top = surface_angle(st, f["waterline"] + f["height"] / 2, side)
				bottom = surface_angle(st, f["waterline"] - f["height"] / 2, side)
				angles = [top + (bottom - top) * j / 3 for j in range(4)]
				rings.append([on_skin(st, a, 0.06) for a in angles] + [on_skin(st, a, -0.05) for a in reversed(angles)])
			pieces.append(loft(rings))
		node(f"formation_{name}", mesh=merge(pieces), paint="lights")
	# the blade antenna under the nose, on the centreline
	b = LAYOUT["blade"]
	start, end, low = b["bottom"]
	node("blade_nose", mesh=merge(nose_blade(b, keel_at)))
	MARKS["blade_nose_bottom_front"] = (at(start, low, 0), "blade_nose")
	MARKS["blade_nose_bottom_aft"] = (at(end, low, 0), "blade_nose")
	# the total temperature probe on the left side alone (layout.temperature):
	# a strut of aerofoil section from its foot, sunk 0.4 in into the skin as
	# the pitot's is, down and outboard to the head's axis, and the head a
	# round body along the flow, its front face flat with a rounded lip, its
	# aft end rounded over its radius; dark, as every photo shows it
	t = LAYOUT["temperature"]
	(fs, wl, bl), (hs, hw, hb) = t["foot"], t["head"]
	side, half, radius = math.copysign(1, bl), t["chord"] / 2, t["diameter"] / 2
	roots = [on_skin(s, surface_angle(s, wl, side), -0.4) for s in (fs - half, fs + half)]
	strut = blade((roots[0], roots[1]), (at(hs - half, hw, hb), at(hs + half, hw, hb)), [t["thickness"]] * 2)
	lip = 0.08
	profile = [(0.0, radius - lip), (lip * (1 - math.cos(math.radians(45))), radius - lip * (1 - math.sin(math.radians(45)))), (lip, radius)]
	profile += [(t["length"] - radius + radius * math.sin(math.radians(a)), radius * math.cos(math.radians(a))) for a in (0, 40, 70, 88)]
	head = turned(at(hs - t["length"] / 2, hw, hb), AFT, profile, sides=16)
	node("temperature", mesh=merge([strut, head]), paint="rubber")
	MARKS["temperature_foot"] = (on_skin(fs, surface_angle(fs, wl, side)), "temperature")
	MARKS["temperature_head"] = (at(hs, hw, hb), "temperature")
	# the antennas on the spine (layout.antennas): the swept dorsal blade and the
	# small one ahead of it on the centreline, their bases sunk an inch into the
	# skin; the dome on the spine's crown
	a = LAYOUT["antennas"]
	for key, half in (("dorsal", 0.3), ("spine", 0.2)):
		(f0, w0), (f1, w1), (f2, w2), (f3, w3) = a[key]
		node(f"antenna_{key}", mesh=prism([(f0, w0 - 1.0), (f1, w1 - 1.0), (f2, w2), (f3, w3)], half))
		MARKS[f"antenna_{key}_tip_front"] = (at(f3, w3, 0), f"antenna_{key}")
	# the blade under the forward fuselage, right of the nose gear's bay,
	# raked aft and canted outboard, its base sunk an inch into the skin
	(f0, w0, b0), (f1, w1, b1), (f2, w2, b2), (f3, w3, b3) = a["ventral"]
	node("antenna_ventral", mesh=slab([at(f0, w0 + 1.0, b0), at(f1, w1 + 1.0, b1), at(f2, w2, b2), at(f3, w3, b3)], 0.4))
	MARKS["antenna_ventral_tip_front"] = (at(f3, w3, b3), "antenna_ventral")
	MARKS["antenna_ventral_tip_aft"] = (at(f2, w2, b2), "antenna_ventral")
	station, waterline, buttline, diameter, proud = a["dome"]
	node("antenna_dome", mesh=blister(station, waterline, math.copysign(1, buttline), diameter, diameter, proud))
	skin_ = built(["fuselage"])
	for side in (-1, 1):
		body, seal = teardrop(skin_, a["shoulder"], side)
		node(f"antenna_shoulder_{side_name(side)}", mesh=body, out=(max(body[0], key=lambda v: v.z), UP))
		node(f"antenna_seal_{side_name(side)}", mesh=seal, out=(seal[0][0], UP))
	# behind the radome's joint: the chin fairing, its lower line the photos'
	# and its section half an ellipse under the keel, and the comb of posts
	# behind it, sunk half an inch into the skin
	low, wide = a["chin"]["foot"], a["chin"]["width"] / 2
	posts = []
	for post in a["comb"]:
		middle, half = (post["from"] + post["to"]) / 2, (post["to"] - post["from"]) / 2
		root = keel_at(middle) + 0.5
		posts.append(block((post["from"], post["to"]), (low, root), (-half, half)) if post.get("square")
			else turned(at(middle, root, 0), DOWN, [(0.0, half), (root - low - 0.1, half * 0.9), (root - low, half * 0.7)], sides=14))
	line = a["chin"]["line"]
	first, last = line[0][0], line[-1][0]
	steps = [first + (last - first) * (1 - math.cos(math.pi * i / 16)) / 2 for i in range(17)]
	deep = {st: keel_at(st) - smooth([tuple(k) for k in line], st) for st in steps}
	most = max(deep.values())
	rings = []
	for st in steps:
		drop = max(deep[st], 0.03)
		half = wide * math.sqrt(min(1.0, drop / most))
		rings.append([at(st, keel_at(st) - drop * math.sin(math.pi * k / 12), -half * math.cos(math.pi * k / 12)) for k in range(13)]
			+ [at(st, keel_at(st) + 0.3, half * math.cos(math.pi * k / 4)) for k in range(5)])
	node("antenna_chin", mesh=merge(posts + [loft(rings)]))
	# the polished ball closing the radome's blunt tip (layout.nosecone knob)
	knob = LAYOUT["nosecone"]["knob"]
	r, centre = knob["radius"], TOPLINE[0].lerp(KEELLINE[0], 0.5)
	node("nose_tip", mesh=turned(centre + AFT * (0.5 * INCH), FORWARD, [(0.0, r * 0.82)] + [(0.5 + r * math.sin(math.radians(t)), r * math.cos(math.radians(t))) for t in (0, 18, 36, 54, 70, 82, 88)], sides=20))


def block(stations, waterlines, buttlines):
	# A box between two stations, waterlines and buttlines, in inches
	vertices = [at(s, w, b) for s in stations for w in waterlines for b in buttlines]
	faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
	return vertices, faces


def prism(profile, half):
	# A side profile ([FS, WL] corners in order) carried across the
	# centreline to `half` inches each side
	n = len(profile)
	vertices = [at(s, w, -half) for s, w in profile] + [at(s, w, half) for s, w in profile]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def ellipsoid(centre, radii, rings=10, sides=14):
	# An ellipsoid at [FS, WL, BL] with radii along each, in inches
	(s, w, b), (rs, rw, rb) = centre, radii
	loops = []
	for i in range(1, rings):
		a = math.pi * i / rings
		loops.append([at(s - rs * math.cos(a), w + rw * math.sin(a) * math.cos(2 * math.pi * k / sides), b + rb * math.sin(a) * math.sin(2 * math.pi * k / sides))
			for k in range(sides)])
	return loft(loops)


def painted(pieces):
	# Merges (vertices, faces) pieces each with its material: a mesh with a material per face
	vertices, faces, paints = [], [], []
	for (vs, fs), paint in pieces:
		offset = len(vertices)
		vertices += vs
		faces += [tuple(i + offset for i in f) for f in fs]
		paints += [paint] * len(fs)
	return vertices, faces, paints


ACTUATOR = ("canopy_actuator", "canopy_actuator_tube")   # the canopy's actuator in the simple cockpit: its rod and its tube (detailed.ACTUATOR's joints)
SIMPLE = ("cockpit_panels", "cockpit_canopy", "cockpit_combiner", "pilot", *ACTUATOR)   # the simple cockpit's meshes and the pilot (cockpit(), pilot())
COCKPIT = []   # the detailed cockpit the simple one and the pilot are made from


def cockpit():
	# The simple cockpit every jet carries, hidden in first person where the
	# detailed one takes over (the Contract's `cockpit` group and `pilot`;
	# the plan's step 6): the detailed cockpit's own pieces (cockpit.py,
	# from layout.panel), each frozen where its controls rest, those smaller
	# than layout.cockpit's smallest dropped, merged into one mesh per
	# material: the panels, consoles, seat, stick and throttles with their
	# finishes (the material `cockpit`, the detailed cockpit's swatches, out
	# of the paint's atlas), and the HUD's combiner (`glass`). Its displays
	# take the dark `screen` finish, its warning lenses are left out. The
	# mirrors and chart light the canopy carries ride the canopy
	# (`cockpit_canopy`), which first person hides with the rest; its
	# actuator behind the seat keeps its two joints (ACTUATOR), on the
	# canopy's own drive, and follows it up
	detailed.FACTS = FACTS
	c = detailed.assembled(None)
	COCKPIT[:] = [c]
	groups = detailed.simple(c, LAYOUT["cockpit"]["smallest"])
	OWN["cockpit"] = c.material("cockpit")
	node("cockpit")
	# the cockpit's walls held inside the skin (layout.cockpit clear): the
	# photos see the consoles' outboard edges only along their sight lines
	# across the cockpit, the exterior's skin from all round (#317)
	hull = built(["fuselage", "canopy", "windscreen"])
	clear = LAYOUT["cockpit"]["clear"]

	def limit(v, clear, outermost):
		# the wall's buttline at the vertex's station and waterline, less
		# `clear`: the first skin out from the centreline, or the last
		hits = crossings(hull, Vector((v.x, 0.0, v.z)), Vector((0.0, 1.0 if v.y > 0 else -1.0, 0.0)))
		return max(hits[-1 if outermost else 0] - clear, 0.0) * INCH if hits else None

	def held(vertices, faces, clear, outermost=False):
		# a large piece (a console, a panel: more than layout.cockpit's
		# trimmed across) trimmed at the wall vertex by vertex; a small one
		# (a knob, a box) moved inboard whole by its furthest vertex's
		# overshoot, which a trim would squash and could turn inside out
		parent = list(range(len(vertices)))

		def find(i):
			while parent[i] != i:
				parent[i] = parent[parent[i]]
				i = parent[i]
			return i
		for f in faces:
			for k in f[1:]:
				parent[find(k)] = find(f[0])
		islands = {}
		for i in range(len(vertices)):
			islands.setdefault(find(i), []).append(i)
		out = [Vector(v) for v in vertices]
		for members in islands.values():
			points = [out[i] for i in members]
			span = max((max(p[k] for p in points) - min(p[k] for p in points)) for k in range(3))
			limits = [limit(p, clear, outermost) for p in points]
			if span > LAYOUT["cockpit"]["trimmed"] * INCH:
				for i, p, m in zip(members, points, limits):
					if m is not None and abs(p.y) > m:
						out[i] = Vector((p.x, math.copysign(m, p.y), p.z))
				continue
			over = max((abs(p.y) - m for p, m in zip(points, limits) if m is not None), default=0.0)
			if over > 0:
				side = math.copysign(1.0, sum(p.y for p in points))
				for i in members:
					out[i] = out[i] - Vector((0.0, side * over, 0.0))
		return out

	def gathered(group):
		vertices, faces, finishes = [], [], []
		for material, (vs, fs, fi) in sorted(groups.get(group, {}).items()):
			if material not in ("cockpit", "display"):
				continue
			base = len(vertices)
			vertices += vs
			faces += [tuple(base + i for i in f) for f in fs]
			finishes += fi if material == "cockpit" else ["screen"] * len(fs)
		return vertices, faces, finishes

	for group, name, parent in (("fixed", "cockpit_panels", "cockpit"), ("canopy", "cockpit_canopy", "canopy")):
		vertices, faces, finishes = gathered(group)
		if group == "fixed":
			vertices = held(vertices, faces, clear)
		else:
			# what the canopy carries, shut, held inside the canopy's own
			# skin, which the canopy's bow frame follows a fixed step in from
			# the bow line where the skin's step narrows at its feet; the
			# skin under the canopy's edge lies inside it, so the outermost.
			# Held just inside it (layout.cockpit within): on it, the frame's
			# faces stood out through the skin's between their corners, black
			# slivers at the canopy's front corners
			vertices = held(vertices, faces, LAYOUT["cockpit"]["within"], outermost=True)
		if faces:
			node(name, parent=parent, mesh=(vertices, faces), paint="cockpit", uvs=[detailed.swatch(f) for f in finishes])
	for bone, name, parent in zip(detailed.ACTUATOR, ACTUATOR, ("cockpit", ACTUATOR[0])):
		vertices, faces, finishes = gathered(bone)
		if faces:
			node(name, parent=parent, hinge=c.hinges[bone], mesh=(vertices, faces), paint="cockpit", uvs=[detailed.swatch(f) for f in finishes])
			JOINTS[name] = {**{k: c.joints[bone][k] for k in ("motion", "axis", "keys")}, "drive": "canopy"}
	glass = groups.get("fixed", {}).get("glass")
	if glass:
		node("cockpit_combiner", parent="cockpit", mesh=glass[:2], paint="glass", uvs=[(0.0, 0.0)] * len(glass[1]))   # none of the atlas's: the engine draws a pane by its own terms (game/model.ts glass)


STITCHES = []   # the pilot's seams, zips and rows of webbing (pilot.py stitching()): [(kind, points)], the model frame
HIPS = []   # the point between the pilot's hips as figure() seats him, the model frame (the points file's seat)


def pilot():
	# The pilot (layout.pilot; the plan's decision 9), built by the detailed
	# cockpit's figure() in its seat and on its stick, throttles and pedals,
	# in a material of his own (`pilot`): the simple cockpit's swatches
	# until the paint lays his own atlas over them (paint_pilot()); first
	# person hides him
	pieces, info = detailed.figure(COCKPIT[0], LAYOUT["pilot"])
	vertices, faces, finishes = [], [], []
	for vs, fs, finish in pieces:
		base = len(vertices)
		vertices += vs
		faces += [tuple(base + i for i in f) for f in fs]
		finishes += [finish] * len(fs)
	own = OWN["cockpit"].copy()
	own.name = "pilot"
	OWN["pilot"] = own
	node("pilot", mesh=(vertices, faces), paint="pilot", uvs=[detailed.swatch(f) for f in finishes])
	STITCHES[:] = info["seams"]
	HIPS[:] = [info["hips"]]


class Sheets:
	# Faces laid one by one round an engine's axis, each turned to the side it
	# is seen from: open sheets, whose outside tidy() can only guess. A corner
	# is (station, radius, turn), the turn in degrees clockwise from the top
	# seen from behind, on both engines alike, as the same engine stands on
	# either side
	def __init__(self, side):
		self.side = side
		self.vertices, self.faces, self.places, self.normals = [], [], [], []

	def point(self, station, radius, turn):
		a = math.radians(turn)
		return at(station, NOZZLE["waterline"] + radius * math.cos(a), self.side * engine_buttline(station) + radius * math.sin(a))

	def face(self, corners, seen, places=None):
		# one face, seen from the point `seen` (a corner's terms), its corners'
		# places on the burner's sheet with it (burner.place())
		points, eye = [self.point(*c) for c in corners], self.point(*seen)
		normal = sum(((b - points[0]).cross(c - points[0]) for b, c in zip(points[1:], points[2:])), Vector())
		if normal.dot(eye - sum(points, Vector()) / len(points)) < 0:
			points, places, normal = points[::-1], places and places[::-1], -normal
		base = len(self.vertices)
		self.vertices += points
		self.faces.append(tuple(range(base, base + len(points))))
		self.places.append(places)
		self.normals.append(normal.normalized())

	def band(self, a, b, seen, sides, place=None):
		# a band of faces round the axis between two rings, each (station,
		# radius); `seen` gives where a face at a turn is seen from; `place` the
		# sheet's place of a point of either ring (0 or 1) at a turn
		step = 360 / sides
		for i in range(sides):
			t, u = i * step, (i + 1) * step
			corners = [(*a, t), (*a, u), (*b, u), (*b, t)] if a[1] > 1e-6 else [(*a, t), (*b, u), (*b, t)]
			ends = [0, 0, 1, 1] if len(corners) == 4 else [0, 1, 1]
			turns = [t, u, u, t] if len(corners) == 4 else [(t + u) / 2, u, t]
			self.face(corners, seen((t + u) / 2), place and [place(e, v) for e, v in zip(ends, turns)])

	def node(self, name, paint, crease):
		# The node of these faces, each turned as it was laid and on its place on
		# the sheet, shaded smooth but over creases sharper than `crease` deg
		o = node(name, paint=paint, mesh=(self.vertices, self.faces))
		mesh, hinge = o.data, HINGES[name]
		if len(mesh.polygons) != len(self.faces):
			raise SystemExit(f"{name}: {len(self.faces)} faces laid, {len(mesh.polygons)} built")
		for polygon, normal in zip(mesh.polygons, self.normals):
			if polygon.normal.dot(normal) < 0:
				polygon.flip()
		mesh.update()
		mesh.set_sharp_from_angle(angle=math.radians(crease))
		if self.places[0] is not None:
			layer = mesh.uv_layers.new(name="UVMap")
			for polygon, face, places in zip(mesh.polygons, self.faces, self.places):
				for loop in polygon.loop_indices:
					corner = mesh.vertices[mesh.loops[loop].vertex_index].co + hinge
					layer.data[loop].uv = places[min(range(len(face)), key=lambda k: (self.vertices[face[k]] - corner).length)]
		return o


def fans():
	# Each engine's fan as the duct shows it (layout.inlet fan), in the casing
	# behind the engine's face (inlets()): the bullet, the guide vanes, wedges
	# from their leading edges' width to nothing behind, and the first stage's
	# blades, one sheet each, twisted, on their hub
	face, _, bore, radius, length, depth = engine_face()
	fan = LAYOUT["inlet"]["fan"]
	vanes, blades = fan["vanes"], fan["blades"]
	for side in (-1, 1):
		s = Sheets(side)
		ahead = lambda turn: (face - 60, 20.0, turn)
		rings = [(face - length, 0.0)] + [(face - length * u, radius * math.sqrt(1 - u * u)) for u in reversed(HUB)] + [(face, radius)]
		for a, b in zip(rings, rings[1:]):
			s.band(a, b, ahead, 24)
		s.band((face, radius), (face + depth, fan["root"]), ahead, 24)
		(lead, trail), half = (face + v for v in vanes["stations"]), vanes["thickness"] / 2
		for k in range(vanes["count"]):
			turn = vanes["from"] + 360 / vanes["count"] * k
			inner, outer = radius - 0.1, bore + 0.05
			wide = {r: math.degrees(half / r) for r in (inner, outer)}
			s.face([(lead, r, turn + e * wide[r]) for r, e in ((inner, -1), (outer, -1), (outer, 1), (inner, 1))], (lead - 10, bore / 2, turn))
			for e in (-1, 1):
				s.face([(lead, inner, turn + e * wide[inner]), (lead, outer, turn + e * wide[outer]), (trail, outer, turn), (trail, inner, turn)], ((lead + trail) / 2, bore / 2, turn + e * 30))
		lead, trail = (face + v for v in blades["stations"])
		for k in range(blades["count"]):
			turn = 360 / blades["count"] * k
			spans = [(fan["root"] - 0.4 + (bore - fan["root"] + 0.4) * f, blades["lean"][0] + (blades["lean"][1] - blades["lean"][0]) * f) for f in (0.0, 0.5, 1.0)]
			for (r0, l0), (r1, l1) in zip(spans, spans[1:]):
				s.face([(lead, r0, turn), (lead, r1, turn), (trail, r1, turn + l1), (trail, r0, turn + l0)], (lead - 40, (r0 + r1) / 2, turn + (l0 + l1) / 4))
		s.node(f"fan_{side_name(side)}", "paint", 35)


def turbines():
	# What each tailpipe shows from behind (layout.burner), in the burner's
	# finish: the flameholder, two rings joined by a gutter and six braces;
	# ahead of it the mixer's plates and the spray bars; the turbine's exhaust
	# cone, its frame's struts and the last stage's blades, their platform the
	# cone's foot carried forward. The wall behind them is the pipe's own
	# (liners())
	b = LAYOUT["burner"]
	h, t, casing = b["holder"], b["turbine"], b["liner"][1]
	hold, place = b["flameholder"], burner.place
	around = lambda turn: turn / 60   # the sheet is a sixth of a turn across
	for side in (-1, 1):
		s = Sheets(side)
		behind = lambda turn: (hold + 200, 1.0, turn)
		(o0, o1), (i0, i1) = h["outer"], h["inner"]
		wall = lambda e, turn: place("gutter", around(turn), 0.1 + 0.3 * e)
		s.band((hold, o1), (hold, o0), behind, 48, lambda e, turn: place("ring", around(turn - PANEL), e))
		s.band((hold, o1), (hold - h["depth"], o1), lambda turn: (hold - 1, 40.0, turn), 48, wall)
		s.band((hold, o0), (hold - h["depth"] / 2, o0), lambda turn: (hold - 1, 0.0, turn), 48, wall)
		# the inner ring: half a round from its outer edge to its inner one
		middle, half = (i0 + i1) / 2, (i1 - i0) / 2
		gutter = [(h["aft"] - 2 * half + 2 * half * math.sin(math.pi * k / 4), middle + half * math.cos(math.pi * k / 4)) for k in range(5)]
		for k, (p, q) in enumerate(zip(gutter, gutter[1:])):
			out = math.cos(math.pi * (k + 0.5) / 4)
			s.band(p, q, lambda turn: (h["aft"] + 20, middle + 20 * out, turn), 36, lambda e, turn: place("gutter", around(turn), (k + e) / 4))
		# the gutter that joins them, flared at its ends
		link = h["link"]
		steps = [(hold + 0.02, o0 + 0.1, 0.85), (hold + 0.3, o0 - 0.5, 0.5), (h["aft"] - 0.6, i1 + 0.4, 0.5), (h["aft"] - 0.7, i1 - 0.2, 0.75)]
		steps = [(st, r, math.degrees(link["width"] * w / r)) for st, r, w in steps]
		for k, ((s0, r0, w0), (s1, r1, w1)) in enumerate(zip(steps, steps[1:])):
			spot = [place("gutter", x, y) for x, y in ((0.0, 0.3), (0.1, 0.3), (0.1, 0.7), (0.0, 0.7))]
			s.face([(s0, r0, link["at"] - w0), (s0, r0, link["at"] + w0), (s1, r1, link["at"] + w1), (s1, r1, link["at"] - w1)], (hold + 100, r0, link["at"]), spot)
			for e in (-1, 1):
				s.face([(s0, r0, link["at"] + e * w0), (s1, r1, link["at"] + e * w1), (s1 - 1.8, r1, link["at"] + e * w1), (s0 - 1.8, r0, link["at"] + e * w0)], (hold, r0, link["at"] + e * 60), spot)
		# the braces, each a V from the outer ring's inner edge
		dull = [place("strut", x, y) for x, y in ((0.0, 0.2), (0.2, 0.2), (0.2, 0.8), (0.0, 0.8))]
		for k in range(h["braces"]["count"]):
			turn = h["braces"]["from"] + 360 / h["braces"]["count"] * k
			for e in (-1, 1):
				foot = turn + e * h["braces"]["spread"]
				s.face([(hold - 0.6, o0 + 0.1, turn + e * 0.1), (hold - 0.6, o0 + 0.1, turn + e * 1.7), (hold - 0.6, i1 - 0.2, foot + 1.1), (hold - 0.6, i1 - 0.2, foot - 1.1)], (hold + 100, o0, turn), dull)
		# the mixer's plates, between the outer ring and the casing
		lobes = h["lobes"]
		for k in range(lobes["count"]):
			step = 360 / lobes["count"]
			t0, t1 = step * k + 0.6, step * (k + 1) - 0.6
			corners = [(lobes["station"], o1 - 0.1, t0), (lobes["station"], o1 - 0.1, t1), (lobes["station"], lobes["radius"], t1), (lobes["station"], lobes["radius"], t0)]
			s.face(corners, behind(t0), [place("lobe", around(step * k + u * step), v) for u, v in ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))])
		# the spray bars, each a V open forward
		bars = h["bars"]
		for k in range(bars["count"]):
			turn = 360 / bars["count"] * (k + 0.5)
			for e in (-1, 1):
				wide = [math.degrees(bars["width"] / 2 / r) for r in (bars["reach"], casing)]
				s.face([(bars["station"], bars["reach"], turn), (bars["station"], casing, turn), (bars["station"] - 0.4, casing, turn + e * wide[1]), (bars["station"] - 0.4, bars["reach"], turn + e * wide[0])],
					(bars["station"] + 50, 10.0, turn + e * 40), dull)
		# the cone, a rounded nose, and the platform ahead of its foot
		foot, base, tip = t["cone"]
		blades = t["blades"]
		(lead, trail), platform = blades["stations"], blades["radius"]
		rings = [(tip, 0.0)] + [(base + (tip - base) * u, foot * math.sqrt(1 - u * u)) for u in (0.95, 0.8, 0.5)] + [(base, foot), (lead, platform + (platform - foot) * (trail - lead) / (base - trail))]
		reach = [0.0]
		for p, q in zip(rings, rings[1:]):
			reach.append(reach[-1] + math.dist(p, q))
		for k, (p, q) in enumerate(zip(rings, rings[1:])):
			s.band(p, q, lambda turn: (tip + 60, 60.0, turn), 24, lambda e, turn: place("cone", around(turn), reach[k + e] / reach[-1]))
		frame = t["frame"]
		(s0, s1), step = frame["stations"], 360 / frame["struts"]
		within = lambda station: foot + (platform - foot) * (base - station) / (base - trail) - 0.15 if station < base else foot * math.sqrt(1 - ((station - base) / (tip - base)) ** 2) - 0.15
		for k in range(frame["struts"]):
			turn, (r0, r1) = step * (k + 0.5), (within(s0), within(s1))
			w = {r: math.degrees(frame["width"] / 2 / r) for r in (r0, r1, casing)}
			s.face([(s1, r1, turn - w[r1]), (s1, r1, turn + w[r1]), (s1, casing, turn + w[casing]), (s1, casing, turn - w[casing])], (s1 + 100, 10.0, turn), dull)
			for e in (-1, 1):
				s.face([(s1, r1, turn + e * w[r1]), (s1, casing, turn + e * w[casing]), (s0, casing, turn), (s0, r0, turn)], ((s0 + s1) / 2, 10.0, turn + e * 40), dull)
		lean = blades["lean"]
		for k in range(blades["count"]):
			turn, tile = 360 / blades["count"] * k, k * 5 % burner.TILES
			spot = [place("blade", (tile + x) / burner.TILES, y) for x, y in ((0.02, 1.0), (0.02, 0.0), (0.98, 0.0), (0.98, 1.0))]
			s.face([(lead, platform - 0.1, turn + lean[0]), (lead, casing, turn + lean[1]), (trail, casing, turn), (trail, platform - 0.1, turn)], (trail + 60, 11.0, turn), spot)
		s.node(f"turbine_{side_name(side)}", "burner", 50)


PANEL = 11.0   # deg: the outer ring's first seam, clockwise from the top seen from behind (cc160409fa50)


def nozzles():
	# Each nozzle's twelve flaps (layout.petals), round the engine axis from
	# their hinges at the start to the exit, each its own joint,
	# `nozzle_<side>_petal_<k>` from the top round outboard. A flap carries,
	# rigidly:
	# - its outer flap, a curved shell from the hinge to the exit, its aft part
	#   stepped round by a share of its width (the stepped tabs), so the seams
	#   between flaps make a staircase; alternate flaps stand a little proud,
	#   so closed flaps overlap as shingles;
	# - inside, 1.5 in in from the outer flap at the exit, its divergent flap,
	#   the gas path's wall from the exit forward to the throat, and its
	#   convergent flap from the throat forward to the tailpipe (tp3531's);
	# - the lip that closes the gap between the two at the exit.
	# They rest open, as parked; the `nozzle` drive closes them (0 open, 1
	# closed at military power, the gas path's exit at tm100159's radius),
	# which takes the throat in with them to about tm101741's closed throat
	petals = LAYOUT["petals"]
	count, half = petals["count"], math.pi / petals["count"]
	length = NOZZLE["exit"] - NOZZLE["start"]
	deep = 1.5
	skin, seam, proud = 0.25, 0.15, 0.3   # in: the shells' thickness, the gap between flaps, the alternate flaps' stand
	(r0, r1), (s0, s1) = NOZZLE["radius"], (NOZZLE["start"], NOZZLE["exit"])
	# closing turns each flap about its hinge (the outer face's middle at the
	# start) until its inner face's middle at the exit stands at the closed
	# exit's radius (layout.petals.closed)
	inward = (r1 - deep) - r0
	travel = math.atan2(inward, length) - math.asin((petals["closed"] - r0) / math.hypot(length, inward))
	# the gas path at rest (open): the divergent flaps from the exit's inner
	# radius in to the open throat, the convergent flaps from it forward to the
	# tailpipe at their open angle (tp3531 figure 7, its throats tm101741's)
	throat = petals["throat"][1]
	pipe, convergent = petals["tailpipe"], petals["convergent"]
	diverge = math.asin((r1 - deep - throat) / petals["divergent"])
	waist = s1 - petals["divergent"] * math.cos(diverge)            # the throat's station
	opening = math.asin((pipe - throat) / convergent)
	tail = waist - convergent * math.cos(opening)                   # where the convergent flaps start
	step_at = s1 - petals["step"][0] * length                        # the stepped tabs' station
	NOZZLE_WAIST.append(waist)
	jog = petals["step"][1] * 2 * half
	for side in (-1, 1):
		name = side_name(side)
		centre = lambda station: (NOZZLE["waterline"], side * engine_buttline(station))

		def round_at(station, radius, angle):
			# a point at a radius and angle (from the top, + outboard) round the axis
			w, b = centre(station)
			return at(station, w + radius * math.cos(angle), b + side * radius * math.sin(angle))

		def shell(stations, radii, angles, thick, steps=4, across=6):
			# A curved shell between two stations and two angles, its face at
			# radii (linear along it), `thick` further out (or in, negative),
			# closed at every edge
			rings = []
			for i in range(steps + 1):
				f = i / steps
				s = stations[0] + (stations[1] - stations[0]) * f
				r = radii[0] + (radii[1] - radii[0]) * f
				arc = [angles[0] + (angles[1] - angles[0]) * j / across for j in range(across + 1)]
				rings.append([round_at(s, r, a) for a in arc] + [round_at(s, r + thick, a) for a in reversed(arc)])
			return loft(rings)

		def lip(station, radii, angles, across=6):
			# the end wall between two radii at a station, a quarter inch deep
			arc = [angles[0] + (angles[1] - angles[0]) * j / across for j in range(across + 1)]
			return loft([[round_at(station - 0.25, radii[0], a), round_at(station - 0.25, radii[1], a), round_at(station, radii[1], a), round_at(station, radii[0], a)] for a in arc])

		radius_at = lambda station: r0 + (r1 - r0) * (station - s0) / length
		turn = -jog * side   # anticlockwise seen from behind, on both engines alike
		for k in range(count):
			angle = 2 * half * k
			lift = proud if k % 2 else 0.0
			gap = seam / 2 / r1
			forward = (angle - half + gap, angle + half - gap)
			aft = (forward[0] + turn, forward[1] + turn)
			pieces = [
				shell((s0, step_at), (r0 + lift, radius_at(step_at) + lift), forward, -skin),
				shell((step_at, s1), (radius_at(step_at) + lift, r1 + lift), aft, -skin, steps=3),
				lip(s1, (r1 - deep + skin - 0.15 * (k % 2), r1 + lift - skin), aft),
				shell((waist, s1), (throat - 0.15 * (k % 2), r1 - deep - 0.15 * (k % 2)), forward, skin),
				shell((tail, waist), (pipe - 0.15 * (k % 2), throat - 0.15 * (k % 2)), forward, skin, steps=2),
			]
			petal = f"nozzle_{name}_petal_{k + 1}"
			hinge = round_at(s0, r0, angle)
			node(petal, hinge=hinge, mesh=merge(pieces))
			radial = (hinge - at(s0, *centre(s0))).normalized()
			tangent = (round_at(s0, r0, angle + 0.01) - round_at(s0, r0, angle - 0.01)).normalized()
			joint(petal, tangent, round_at(s1, r1, angle) - hinge, radial, "nozzle", [[0, 0], [1, -travel]])
			NOZZLE_PARTS.append(petal)
		# the photo match's rings and lowest points, on the bottom flap
		bottom = f"nozzle_{name}_petal_{count // 2 + 1}"
		for key, station, radius in (("root", s0, r0), ("exit", s1, r1)):
			ring = [round_at(station, radius, 2 * half * k) for k in range(count)]
			CURVES[f"nozzle_{key}_{name}"] = (ring + ring[:1], bottom)
			MARKS[f"nozzle_{key}_bottom_{name}"] = (round_at(station, radius, math.pi), bottom)
		# the burner (the Contract's burner_left/right): the faces that glow in
		# the nozzle, the tailpipe carried through it to the throat: at its
		# forward end, on the fuselage's closed end, as wide as the tailpipe,
		# whose hole its ring is (liners(), layout.burner), narrowing with the
		# convergent flaps to the throat at full reheat (layout.petals), its end
		# CLOSE out against them, so no daylight shows between; open at both
		# ends. Dark until the engine sets their glow and draws the flames
		near, far = waist - 0.5, TAIL_END
		ring = lambda station, r: [round_at(station, r, 2 * math.pi * i / PIPE) for i in range(PIPE)]
		vertices = ring(far, pipe) + ring(near, throat + CLOSE)
		faces = [(i, (i + 1) % PIPE, PIPE + (i + 1) % PIPE, PIPE + i) for i in range(PIPE)]
		node(f"burner_{name}", paint="burner", mesh=(vertices, faces))


CLOSE = 0.08   # in: how far outside the open throat the burner's ring ends


def lossless(pixels, name):
	# An image of pixels (rows from the image's top, 0-255 RGB) as PNG, packed
	# into the model: a small one is under the size at which the game's file
	# has its images compressed (texswap.py) as JPEG
	h, w, _ = pixels.shape
	image = bpy.data.images.new(name, w, h, alpha=False)
	image.pixels.foreach_set((np.dstack([pixels[::-1], np.full((h, w), 255, np.uint8)]) / 255).astype(np.float32).ravel())
	image.file_format = "PNG"
	image.pack()
	return image


def sheeted():
	# The burner's finish given its sheet (burner.py) once the paint is done:
	# its colour, and its glow at no strength, which the engine turns up in
	# reheat; the tailpipes' walls and the burners' rings laid on it by their
	# place along the axis and round it, over what the atlas's unwrap gave them
	# (the turbines' faces took theirs as they were laid)
	b, run = LAYOUT["burner"], (math.ceil(NOZZLE_WAIST[0]), LAYOUT["burner"]["back"])
	m = material("burner")
	nodes, links = m.node_tree.nodes, m.node_tree.links
	shader = nodes["Principled BSDF"].inputs
	colour, glow = burner.pictures(b, run)
	for image, target in ((lossless(colour, "burner"), "Base Color"), (lossless(glow, "burner_glow"), "Emission Color")):
		texture = nodes.new("ShaderNodeTexImage")
		texture.image = image
		links.new(texture.outputs["Color"], shader[target])
	shader["Emission Strength"].default_value = 0.0
	shader["Roughness"].default_value = 0.85
	for name in ("fuselage", "burner_left", "burner_right"):
		o = NODES[name]
		mesh, slots = o.data, lined(o.data)
		layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
		for polygon in mesh.polygons:
			if polygon.material_index not in slots:
				continue
			places, first = [], None
			for v in polygon.vertices:
				p = mesh.vertices[v].co + HINGES[name]
				station, up, out = ORIGIN["station"] - p.x / INCH, p.z / INCH + ORIGIN["waterline"] - NOZZLE["waterline"], -p.y / INCH
				turn = math.degrees(math.atan2(out - math.copysign(engine_buttline(station), out), up))
				first = turn if first is None else first
				places.append(burner.place("liner", (first + (turn - first + 180) % 360 - 180) / 60, (run[0] - station) / (run[0] - run[1])))
			if abs(polygon.normal.x) > 0.9:   # a wall across the pipe: the liner's forward end, the back
				places = [burner.place("dark", 0.5, 0.5)] * len(places)
			for loop, place in zip(polygon.loop_indices, places):
				layer.data[loop].uv = place


NOZZLE_PARTS = []   # the flaps the paint gives the nozzles' colours (layout.paint.nozzle)
NOZZLE_WAIST = []   # the throat's station at rest

ATLAS = 8192   # the sheet's colour, across: 0.11 in (2.8 mm) a texel on the skin
BAKED = 4096   # what Cycles bakes on it, and its surface map: the occlusion changes slowly
GUTTER = 6 / ATLAS   # between two islands: at 16 texels it left three quarters of the sheet bare
STRIP = 0.03   # the atlas's share, along its right side, left free for faces unfolded after packing


def glowing():
	# The meshes in the burner's finish alone: the turbines and the burners' rings
	return [o for o in bpy.data.objects if o.type == "MESH" and o.material_slots and all(s.material and s.material.name == "burner" for s in o.material_slots)]


def painted_parts():
	# The meshes the paint covers, as the bakes see them: the stores, which
	# take an atlas of their own, and the rest; the simple cockpit (SIMPLE)
	# takes neither, its finishes its own swatches, nor do the turbines and the
	# burners' rings, which draw the burner's sheet (sheeted()). In the rest,
	# faces of more than four corners in triangles (as the export writes them): a long,
	# bent cap (a loft's end, fin_root's over the fin's root chord) laid flat
	# in one piece overlapped itself, wherever it was put. No vertex is
	# added, so a mesh's shape keys (the wing's flex) stand as they were
	stored = [o for o in bpy.data.objects if o.type == "MESH" and o.material_slots and all(s.material and s.material.name == "stores" for s in o.material_slots)]
	alight = glowing()
	parts = [o for o in bpy.data.objects if o.type == "MESH" and o not in stored and o not in alight and o.name not in SIMPLE]
	for o in parts:
		if any(len(f.vertices) > 4 for f in o.data.polygons):
			mesh = bmesh.new()
			mesh.from_mesh(o.data)
			bmesh.ops.triangulate(mesh, faces=[f for f in mesh.faces if len(f.verts) > 4])
			mesh.to_mesh(o.data)
			mesh.free()
	return stored, parts


def jet_key(parts, frames):
	# The jet's bakes' key: every part's faces (each lies within the
	# occlusion's reach of the rest), the stencils' frames on the built skin,
	# the atlas's layout, the nozzles' parts, the finishes, the open pose's
	# joints and drives, the glass and the code that unwraps and bakes; and
	# the simple cockpit's and the pilot's faces (SIMPLE), which the bake's
	# rays meet under the canopy, so the walls round the cockpit's opening
	# shade by what stands in it, and the burners' (glowing()), which they
	# meet behind the nozzles' flaps
	key = cache.Key("paint")
	key.meshes(parts)
	key.meshes([o for o in bpy.data.objects if o.name in SIMPLE] + glowing())
	key.add([[spec, list(c), list(a), list(u), list(n)] for spec, c, a, u, n in frames], [ATLAS, BAKED, GUTTER, STRIP, STENCIL_DENSITY, STENCIL_TEXEL, STENCIL_MARGIN, PIPE_DENSITY], sorted(NOZZLE_PARTS))
	key.add(list(ATLASED), sorted(OPENED.items()), OPEN_REACH, sorted([n, j] for n, j in JOINTS.items() if j.get("drive") in OPENED), sorted(o.name for o in parts if exposed(o.name)))
	# the glass the occlusion's rays pass through (its see-through share, its
	# colour and its index), which lights what lies under the canopy
	key.add(sorted([name, list(COLOURS[name]), INDEX] for name in GLASS))
	key.add(MARGIN)
	key.code(bakes, faced_mesh, detailed.banded, baking, kinds, detailed.texels, stencil_islands, stencil_texel, flattened, unfolded, coarsened, posed, interp, exposed, closes, built)
	return key


def store_key(stored, parts):
	# The stores' bakes' key: their own faces, the airframe's within the
	# occlusion's reach of them (the wing over a pylon, not the nose) and the
	# reach, the atlas's size and the code that unwraps and bakes
	key = cache.Key("stores")
	key.meshes(stored)
	key.surroundings(stored, parts, STORE_REACH * INCH, INCH)
	key.add(LAYOUT["stores"]["paint"]["atlas"])
	key.code(store_bakes, store_kind, baking, texels)
	return key


def shadowed(baked, o):
	# The atlas's texels the bake sampled under a part's own glass: the part's
	# nearest face to a texel's baked place is a pane. (H, W) booleans, or
	# None for a part with no glass
	mesh = o.data
	panes = {i for i, s in enumerate(o.material_slots) if s.material and s.material.name in GLASS}
	corners = [o.matrix_world @ v.co for v in mesh.vertices]
	glass = np.array([corners[v] for p in mesh.polygons if p.material_index in panes for v in p.vertices])
	if not len(glass):
		return None
	where = baked["where"]
	near = np.all((where > glass.min(0) - 0.1 * INCH) & (where < glass.max(0) + 0.1 * INCH), axis=-1) & (baked["normal"].max(-1) > 0)
	tree = BVHTree.FromPolygons(corners, [tuple(p.vertices) for p in mesh.polygons])
	under = np.zeros(near.shape, bool)
	rows, columns = np.nonzero(near)
	under[rows, columns] = [mesh.polygons[tree.find_nearest(Vector(p))[2]].material_index in panes for p in where[rows, columns].tolist()]
	return under


def lend(baked, parts):
	# The atlas's UV islands too narrow to hold a texel centre of their own
	# (a strip under a texel wide: the splitter's top edge seen through the
	# LEX's slot, the nozzle flaps' edges): the bake writes them no texel, and
	# they drew whatever an unbaked texel paints, unshaded and unlined, 43% off
	# their neighbours' brightness at the median. Each part's faces are joined
	# into islands across the corners they share at one UV; each bare island's
	# texels are lent its own place, normal, finish and nozzle mark, and the
	# ambient occlusion cast there (occlusion()), as the bake shades its face
	# (kinds()): at rest, or what stands open in the open pose within the open
	# bake's reach (finish.lent()). A closed door's edge, square to the skin
	# and within half an inch of it, is cast against the skin as it stood
	# before the openings were cut (UNCUT): it stands in a gap of no width
	# against the hole's rim, which the skin's thickness closes on the jet;
	# the skin built as a sheet left the rim open, and an edge at the
	# nacelle's lower corner saw the sky below the jet past it and read
	# lighter than the door. A face of a wider island that narrows to a point
	# over many texels (a tube's side parted from its other half, 1.9 texels
	# across and 160 long) is lent the texels past the bake's reach alone
	# (finish.tapering()), and one beside the glass those the bake sampled
	# under it (shadowed()). Changes baked in place; returns
	# which texels it lent, (H, W) booleans (finish.lent())
	REST, OPEN, SEALED = 0, 1, 2
	islands, faced, moved = [], [], []
	tips, tipped, shifted, edges = [], [], [], []   # the same of the tapering faces, each alone, and what of the atlas lies under its part's glass
	rest, sealed = surfaces(parts), surfaces(parts, UNCUT["skin"])
	at_rest = {o.name: o.matrix_world.copy() for o in parts}
	with posed(OPENED):
		opened = surfaces(parts)
		into = {o.name: o.matrix_world @ at_rest[o.name].inverted() for o in parts}
	for o in parts:
		mesh = o.data
		if not mesh.uv_layers or not mesh.polygons:
			continue
		uv = mesh.uv_layers.active.data
		W, R = o.matrix_world, o.matrix_world.to_3x3()
		# each material slot's finish as the bake writes it (bakes())
		slots = [ATLASED.index(s.material.name) + 1 if s.material and s.material.name in ATLASED else 0 for s in o.material_slots] or [0]
		mark = 1 if o.name in NOZZLE_PARTS else 0
		kind = kinds(o)
		pose = [OPEN if k == 2.0 else REST for k in kind]
		if closes(o.name):
			for p in mesh.polygons:
				near, facing, _, distance = UNCUT["fuselage"].find_nearest(W @ p.center)
				if pose[p.index] == REST and near is not None and distance < 0.5 * INCH and abs(facing.dot((R @ p.normal).normalized())) < 0.5:
					pose[p.index] = SEALED
		index, parent, corners = {}, [], []

		def find(i):
			while parent[i] != i:
				parent[i] = parent[parent[i]]
				i = parent[i]
			return i
		for p in mesh.polygons:
			ks = []
			for loop, v in zip(p.loop_indices, p.vertices):
				u = uv[loop].uv
				k = (v, round(u.x * BAKED * 64), round(u.y * BAKED * 64))
				if k not in index:
					index[k] = len(parent)
					parent.append(len(parent))
				ks.append(index[k])
			corners.append(ks)
			root = find(ks[0])
			for k in ks[1:]:
				parent[find(k)] = root
		members = {}
		for p, ks in zip(mesh.polygons, corners):
			members.setdefault(find(ks[0]), []).append(p)
		under = shadowed(baked, o)
		panes = {i for i, s in enumerate(o.material_slots) if s.material and s.material.name in GLASS}
		for faces in members.values():
			uvs, places, normals, finishes, poses, glazed = [], [], [], [], [], []
			for p in faces:
				loops, verts = list(p.loop_indices), list(p.vertices)
				n = (R @ p.normal).normalized()
				for k in range(1, len(loops) - 1):
					fan = (0, k, k + 1)
					uvs.append([(uv[loops[j]].uv.x * BAKED, uv[loops[j]].uv.y * BAKED) for j in fan])
					places.append([tuple(W @ mesh.vertices[verts[j]].co) for j in fan])
					normals.append(tuple(n))
					finishes.append(slots[min(p.material_index, len(slots) - 1)])
					poses.append(pose[p.index])
					glazed.append(p.material_index in panes)
			uvs, places, normals, finishes, poses, glazed = (np.array(v) for v in (uvs, places, normals, finishes, poses, glazed))
			if finish.bare(uvs):
				islands.append((uvs, places, normals, {"finish": finishes, "nozzle": np.full(len(finishes), mark)}))
				faced.append(poses)
				moved.append(into[o.name])
				continue
			for which, beneath in ((np.flatnonzero(~glazed), under), (np.flatnonzero(glazed), None)):
				if not len(which):
					continue
				for k in which[finish.tapering(uvs[which], places[which], baked, beneath)]:
					edges.append(beneath)
					tips.append((uvs[k:k + 1], places[k:k + 1], normals[k:k + 1], {"finish": finishes[k:k + 1], "nozzle": np.array([mark])}))
					tipped.append(poses[k:k + 1])
					shifted.append(into[o.name])

	def caster(faced, moved):
		def shaded(places, normals, island, triangle):
			# a point on a face shaded open, cast where its part stands open; 32
			# rays each, a texel taking the mean of five (finish.lent())
			how = np.array([faced[i][t] for i, t in zip(island, triangle)], int)
			out = np.empty(len(places))
			for tree, which in ((rest, how == REST), (sealed, how == SEALED)):
				out[which] = occlusion(tree, places[which], normals[which], 1e4, 32)
			opens = how == OPEN
			turned = [(moved[i] @ Vector(p), moved[i].to_3x3() @ Vector(n)) for i, p, n in zip(island[opens], places[opens], normals[opens])]
			if turned:
				out[opens] = occlusion(opened, np.array([p for p, _ in turned]), np.array([n for _, n in turned]), OPEN_REACH * INCH, 32)
			return out
		return shaded
	# the cast against the bake, at texels it reached on the airframe's paint
	normal = baked["normal"].astype(np.float64) * 2 - 1
	reached = np.flatnonzero((np.abs(np.linalg.norm(normal, axis=-1) - 1) < 0.01).reshape(-1) & (baked["finish"].reshape(-1) == ATLASED.index("paint") + 1) & ~baked["nozzle"].reshape(-1))
	some = np.random.default_rng(0).choice(reached, min(1000, len(reached)), replace=False)
	off = occlusion(rest, baked["where"].reshape(-1, 3)[some].astype(np.float64), normal.reshape(-1, 3)[some], 1e4) - baked["shade"].reshape(-1)[some]
	print(f"occlusion cast against the bake's at {len(some)} texels of the paint: median {np.median(off):+.3f}, its spread {np.median(np.abs(off - np.median(off))):.3f}")
	narrow = finish.lent(islands, baked, caster(faced, moved))
	points = finish.lent(tips, baked, caster(tipped, shifted), undrawn=edges)
	print(f"lent: {int(narrow.sum())} texels to UV islands too narrow to hold one, {int(points.sum())} to {len(tips)} faces narrowing past the bake's reach or sampled under the glass beside them")
	return narrow | points


def paint(directory, folder=None):
	# Unique UVs for every part in one atlas, then the paint: ambient
	# occlusion baked in Cycles as the shading every skin is laid over (#8),
	# times the paint's grey. Writes the atlas beside the model. With a cache
	# folder, the UVs and bakes come from there when a build has seen
	# everything they come from (bakes(), ../cache.py); both keys are taken
	# first, on the meshes as built, since baking leaves them changed.
	# the stores stay out: plain grey, no atlas, and hidden from the bake, so
	# a pylon or a tank the loadout leaves off casts no shadow on the wing
	stored, parts = painted_parts()
	for o in stored:
		o.hide_render = True
	frames = stencil_frames()
	keys = jet_key(parts, frames), store_key(stored, parts), pilot_key(), Simple.key()
	image = bpy.data.images.new("paint", BAKED, BAKED, alpha=False)
	for m in MATERIALS.values():
		nodes = m.node_tree.nodes
		texture = nodes.new("ShaderNodeTexImage")
		texture.image = image
		nodes.active = texture
	baked = cache.fetch(folder, "paint", keys[0], parts, lambda: bakes(parts, frames))
	lent = lend(baked, parts)
	lifted, most = unshade(baked, parts)
	print(f"unshaded: {lifted} texels round the thin fittings, the most {most:.3f} lighter")
	for m in MATERIALS.values():
		next(n for n in m.node_tree.nodes if n.type == "TEX_IMAGE").image = image
	colour, surface = atlas(baked, lent)
	bpy.data.images.remove(image)
	sheets = filed(colour, directory, "paint"), filed(surface, directory, "paint_surface")
	del colour, surface
	for name, m in MATERIALS.items():
		blank = next(n for n in m.node_tree.nodes if n.type == "TEX_IMAGE")
		if name in ATLASED:
			blank.image = sheets[0]
			mapped(m, blank, sheets[1])
		else:
			m.node_tree.nodes.remove(blank)
	paint_stores(stored, keys[1], folder)
	paint_pilot(keys[2], folder)
	Simple.paint(keys[3], folder)


def filed(pixels, directory, name):
	# A sheet (H, W, 3, 8 bits, rows from its bottom) as an image of the model:
	# JPEG at QUALITY with full colour resolution (a fraction of PNG's size, as
	# texture is what lossless PNG compresses worst)
	from PIL import Image
	path = Path(directory) / f"{name}.jpg"
	Image.fromarray(pixels[::-1]).save(path, "JPEG", quality=QUALITY, subsampling=0)
	image = bpy.data.images.load(str(path))
	image.pack()
	image.name = name
	return image


def mapped(m, texture, surface):
	# A material given its paint and its surface map: data, its red the
	# occlusion, its green the roughness and its blue the metalness, which the
	# exporter writes as the material's occlusion and metallicRoughness, one
	# image (its occlusion read from the glTF output group's Occlusion input,
	# the one place the exporter looks for it)
	nodes, links = m.node_tree.nodes, m.node_tree.links
	shader = nodes["Principled BSDF"].inputs
	links.new(texture.outputs["Color"], shader["Base Color"])
	surface.colorspace_settings.name = "Non-Color"
	sheen, split = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeSeparateColor")
	sheen.image = surface
	links.new(sheen.outputs["Color"], split.inputs["Color"])
	links.new(split.outputs["Green"], shader["Roughness"])
	links.new(split.outputs["Blue"], shader["Metallic"])
	group = bpy.data.node_groups.get("glTF Material Output") or bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
	if "Occlusion" not in group.interface.items_tree:
		group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	output = nodes.new("ShaderNodeGroup")
	output.node_tree = group
	links.new(split.outputs["Red"], output.inputs["Occlusion"])


BAND = 512      # rows of the sheet painted at a time


def atlas(baked, lent):
	# The jet's paint over its bakes (paint()): the sheet's colour (ATLAS
	# across, 8 bits, rows from its bottom) and its surface map (BAKED across:
	# occlusion, roughness, metalness). `baked` loses the arrays it takes as it
	# goes. What changes slowly over the skin (the greys, the weathering, the
	# occlusion) is worked out on the bake's own texels; what is sharp (lines,
	# fasteners, stencils, markings, the edges of each finish) on the sheet's,
	# each placed on the faces that cover it (finish.laid()), a band of rows at
	# a time
	mesh = {k: baked.pop(k) for k in ("corners", "normals", "uvs", "finishes", "parts", "kinds")}
	names = [str(n) for n in baked.pop("names")]
	encoded = baked.pop("normal")   # Blender's encoding, 0.5 + half each component
	covered = np.empty(encoded.shape[:2], bool)   # texels the bake reached: a unit normal
	for start, stop, _, _ in finish.bands(len(covered), 0):
		covered[start:stop] = np.abs(np.linalg.norm(encoded[start:stop].astype(np.float64) * 2 - 1, axis=-1) - 1) < 0.1
	normal = (encoded[covered].astype(np.float32) * 2 - 1)
	del encoded
	placed = baked.pop("where")
	size = finish.texel_size(placed, covered)
	shade = finish.shaded(baked.pop("shade"), placed, covered, size, lent, ducted(mesh, names))[covered].astype(np.float32)
	coarse = size[covered]
	del size
	where = placed[covered].astype(np.float64)
	del placed
	# the fan at each duct's end, where the bake finds next to no sky, held
	# light enough for its vanes and blades to read (layout.inlet fan light)
	spots = ORIGIN["station"] - where[:, 0] / INCH, ORIGIN["waterline"] + where[:, 2] / INCH, -where[:, 1] / INCH
	fan = faced(*spots)
	shade[fan] = np.maximum(shade[fan], LAYOUT["inlet"]["fan"]["light"])
	lines = panel_lines()
	surface = baked["finish"][covered]
	nozzle = baked["nozzle"][covered]
	# what the paint is laid over, a colour factor a texel: weathering, then
	# the wear the photos show (worn()), and the corners' dirt
	soft = np.repeat(weathering(where, normal, lines)[:, None], 3, 1).astype(np.float32)
	rubbed = worn(where, normal)
	soft *= rubbed
	slot = slotted(where, coarse, normal)
	soft[slot] = np.minimum(soft[slot], LAYOUT["lex"]["slot"]["shade"])
	depth = finish.depth(shade).astype(np.float32)
	soft *= depth[:, None]
	grey = greys(where, normal)
	# the surface map: each finish's roughness and metalness (layout.paint
	# surface), the paint's rougher where it is grimed or faded and smoother
	# where it is rubbed clean, by how far its brightness stands from the rest
	table = LAYOUT["paint"]["surface"]["finishes"]
	sheen = np.array([table[name] for name in ("paint",) + ATLASED], np.float32)[surface]
	sheen[nozzle] = table["nozzle"]
	sheen[fan | ringed(*spots)] = table["nozzle"]
	uneven = np.clip(rubbed.mean(1) - 1, -0.25, 0.25) * LAYOUT["paint"]["surface"]["uneven"]
	map_ = np.zeros(covered.shape + (3,), np.float32)
	map_[covered] = np.stack([shade, np.clip(sheen[:, 0] + np.where(surface <= 1, uneven, 0), 0.05, 1), sheen[:, 1]], -1)
	# the parts of a colour of their own (layout.paint parts), by their faces
	own_ = owned(names)
	mine = np.flatnonzero((own_[mesh["parts"]] >= 0) & (mesh["finishes"] == 1))
	if len(mine):
		row, column, face, _ = finish.laid(mesh["uvs"][mine], BAKED, 0, BAKED)
		map_[row, column, 1:] = np.array([spec["surface"] for spec in tints()], np.float32)[own_[mesh["parts"][mine[face]]]]
	map_, held = finish.bleed(map_, covered)
	map_[~held] = (1, table["paint"][0], 0)
	map_ = (np.clip(map_, 0, 1) * 255 + 0.5).astype(np.uint8)
	del sheen, rubbed, uneven, held, shade, normal, where, slot, surface, nozzle, spots
	under, deep = np.zeros(covered.shape + (3,), np.float32), np.zeros(covered.shape, np.float32)
	under[covered], deep[covered] = soft * grey, depth
	under, deep = finish.bleed(under, covered)[0].astype(np.float32), finish.bleed(deep[..., None], covered)[0][..., 0].astype(np.float32)
	del soft, grey, depth
	inks, frames = marking_inks(), stencil_frames()
	heads = fastener_centres(built([n for n, o in NODES.items() if o.type == "MESH" and n not in STORE_PARTS + PADS]))
	# each face's texel's width on the jet
	(ax, ay), (bx, by) = (mesh["uvs"][:, 1] - mesh["uvs"][:, 0]).T, (mesh["uvs"][:, 2] - mesh["uvs"][:, 0]).T
	flat = np.abs(ax * by - ay * bx) * ATLAS ** 2
	round_ = np.linalg.norm(np.cross(mesh["corners"][:, 1] - mesh["corners"][:, 0], mesh["corners"][:, 2] - mesh["corners"][:, 0]), axis=1)
	with np.errstate(divide="ignore", invalid="ignore"):
		wide = np.sqrt(round_ / flat)
	usual = float(np.median(wide[np.isfinite(wide) & (flat > 1)]))
	wide = np.clip(np.nan_to_num(wide, nan=usual, posinf=usual), usual / 4, usual * 4)
	print(f"paint: a texel of the sheet is {usual / INCH:.3f} in on the jet")
	flaps = np.array([name in NOZZLE_PARTS for name in names])
	colour, painted = np.zeros((ATLAS, ATLAS, 3), np.uint8), np.zeros((ATLAS, ATLAS), bool)
	done = set()
	for start in range(0, ATLAS, BAND):
		stop = min(start + BAND, ATLAS)
		row, column, face, share = finish.laid(mesh["uvs"], ATLAS, start, stop)
		if not len(row):
			continue
		points = np.einsum("nk,nkj->nj", share.astype(np.float64), mesh["corners"][face].astype(np.float64))
		facing = np.einsum("nk,nkj->nj", share, mesh["normals"][face])
		facing /= np.maximum(np.linalg.norm(facing, axis=1, keepdims=True), 1e-9)
		texel, finished = wide[face], mesh["finishes"][face]
		laid = finish.between(under, row, column, ATLAS / BAKED).astype(np.float32)
		dark = finish.between(deep, row, column, ATLAS / BAKED)
		entries = np.where((finished == 0) | (finished == 1), own_[mesh["parts"][face]], -1)
		capped(laid, points, entries, texel)
		tinted(laid, points, facing, entries)
		# the photos' own lines, fasteners and scuffs where one saw the skin, and
		# the traced ones elsewhere; the closed doors' seams everywhere
		detail, seen = grained(points, facing)
		heads_ = 1 - (1 - fasteners(points, texel, heads=heads)) * (1 - seen)
		laid *= (panels(points, texel, lines, seen) * heads_ * detail)[:, None] * stencils(points, texel, frames)
		banded_fins(laid, points, facing)
		markings(laid, points, texel, facing, inks, done)
		tint, on = metals(points, facing, flaps[mesh["parts"][face]])
		laid[on] = tint * dark[on][:, None]
		# the finishes of their own (FINISHES: the landing gear's and the
		# scoop's red), with no panel lines or stencils
		for k, name in enumerate(ATLASED):
			if name in FINISHES:
				own = finished == k + 1
				laid[own] = np.array(FINISHES[name], np.float32) / 255 * dark[own][:, None]
		colour[row, column] = (np.clip(laid, 0, 1) * 255 + 0.5).astype(np.uint8)
		painted[row, column] = True
	if len(done) < len(inks):
		raise SystemExit("layout.markings: nothing painted under " + ", ".join(f"{inks[k][0]['kind']} at {inks[k][1]['at']}" for k in range(len(inks)) if k not in done))
	print(f"paint: {painted.mean():.3f} of the sheet covered, {len(inks)} markings laid")
	# each island's paint carried into the gutters round it (finish.bleed()),
	# so the compression's blocks and the mipmaps meet no edge there
	usual = np.array(LAYOUT["paint"]["lower"], np.uint8)
	out = np.empty_like(colour)
	for start, stop, low, high in finish.bands(ATLAS, 8, 1024):
		part, held = finish.bled(colour[low:high].astype(np.float32), painted[low:high], 8)
		part[~held] = usual
		out[start:stop] = (part[start - low:stop - low] + 0.5).astype(np.uint8)
	return out, map_


def greys(where, normal):
	# The two greys (layout.paint): each texel's surface normal, in the jet's
	# axes, picks the upper grey or, facing down, the lower
	p = LAYOUT["paint"]
	upper, lower = np.array(p["upper"], np.float32) / 255, np.array(p["lower"], np.float32) / 255
	start, end = p["turn"]
	f = np.clip((normal[:, 2] - start) / (end - start), 0, 1)
	f = (f * f * (3 - 2 * f))[:, None]
	return upper[None, :] * (1 - f) + lower[None, :] * f


def tints():
	# The colours parts wear of their own (layout.paint parts), its note left out
	return [spec for spec in LAYOUT["paint"].get("parts", {}).values() if isinstance(spec, dict)]


def ducted(mesh, names):
	# The bake's texels on the inlets' ducts' inside, from the lip's aftmost
	# corner in, and on the fans at their ends (BAKED, BAKED), by the faces that
	# turn to the duct's axis (duct_run())
	run = np.array(duct_run())
	lip = max(p[0] for p in LAYOUT["inlet"]["lip"].values() if isinstance(p, list))
	middle, normal = mesh["corners"].mean(1) / INCH, mesh["normals"].mean(1)
	station = ORIGIN["station"] - middle[:, 0]
	axis = np.stack([np.interp(station, run[:, 0], run[:, 1]) * np.sign(middle[:, 1]), np.interp(station, run[:, 0], run[:, 2]) - ORIGIN["waterline"]], -1)
	inward = ((axis - middle[:, 1:]) * normal[:, 1:]).sum(1) > 0
	inlet, fan = (np.array([n.startswith(kind) for n in names])[mesh["parts"]] for kind in ("inlet_", "fan_"))
	deep = np.zeros((BAKED, BAKED), bool)
	row, column, _, _ = finish.laid(mesh["uvs"][fan | inlet & inward & (station > lip)], BAKED, 0, BAKED)
	deep[row, column] = True
	return deep


def owned(names):
	# Which of the parts carry a colour of their own (layout.paint parts), as
	# the index of its entry, -1 for the airframe's paint
	specs = tints()
	return np.array([next((k for k, spec in enumerate(specs) if name in spec["names"]), -1) for name in names])


def tinted(colour, points, facing, entries):
	# The parts of a colour of their own (layout.paint parts; entries, each
	# point's from owned()): the greys under their weathering and shade traded
	# for it
	for k, spec in enumerate(tints()):
		mine = entries == k
		if not mine.any():
			continue
		own = np.repeat(np.array(spec["colour"], np.float32)[None] / 255, int(mine.sum()), 0)
		if "worn" in spec:
			# patches of the coat under it, their edges ragged
			worn_ = finish.patches(points[mine] / INCH, spec["worn"]["size"], spec["worn"]["share"], spec["worn"]["seed"])[:, None]
			own = own * (1 - worn_) + np.array(spec["worn"]["colour"], np.float32) / 255 * worn_
		if "stain" in spec:
			# its front end stained, fading out aft
			stain = spec["stain"]
			fade = np.clip((stain["to"] - (ORIGIN["station"] - points[mine][:, 0] / INCH)) / (stain["to"] - stain["from"]), 0, 1)[:, None].astype(np.float32)
			own = own * (1 - fade) + np.array(stain["colour"], np.float32) / 255 * fade
		if "soot" in spec:
			# the gun's gas has blackened its vents' ramps, less and less aft
			vent = LAYOUT["gun"]["vent"]
			station, buttline = ORIGIN["station"] - points[mine][:, 0] / INCH, np.abs(points[mine][:, 1]) / INCH
			ring = np.array(vent["outline"], float)
			runs = np.roll(ring, -1, 0) - ring
			turns = [(r[0] * (buttline - p[1]) - r[1] * (station - p[0])) for p, r in zip(ring, runs)]
			within = np.all([t > 0 for t in turns], 0) | np.all([t < 0 for t in turns], 0)
			fade = (within * np.clip((spec["soot"]["to"] - station) / (spec["soot"]["to"] - vent["dark"]), 0, 1))[:, None].astype(np.float32)
			own = own * (1 - fade) + np.array(LAYOUT["paint"]["gear"]["rubber"], np.float32) / 255 * fade
		colour[mine] *= own / greys(points[mine], facing[mine])


def capped(colour, points, entries, texel):
	# The radome's tip cap (layout.paint cap) ahead of its joint, square to the
	# nosecone's drooped axis, and the dark sealant along it, on the airframe's
	# paint alone (entries, each point's from owned()): the knob on its tip
	# keeps the greys its own colour is traded for. A texel an edge crosses
	# (texel, its width) takes each side's colour by its share
	cap = LAYOUT["paint"]["cap"]
	ahead = finish.ahead(cap, ORIGIN["station"] - points[:, 0] / INCH, ORIGIN["waterline"] + points[:, 2] / INCH)
	own, wide = entries < 0, np.maximum(texel / INCH, 1e-6)
	for inside, paint in ((ahead, cap["colour"]), (cap["seam"]["width"] / 2 - np.abs(ahead), cap["seam"]["colour"])):
		share = (np.clip(inside / wide + 0.5, 0, 1) * own)[:, None].astype(np.float32)
		colour[:] = colour * (1 - share) + np.array(paint, np.float32) / 255 * share


def worn(where, normal):
	# The wear the reference jet's photos show (layout.paint.wear, wear.png by
	# wear.py), a colour factor a texel: its place and normal in Blender's axes
	spec = LAYOUT["paint"].get("wear")
	if not spec:
		return np.ones((len(where), 3), np.float32)
	return np.repeat(finish.worn(*sourced(where, normal), sheet("wear"), spec)[:, None], 3, 1)


def grained(where, normal):
	# The photos' fine detail (layout.paint.grain, grain.png by grain.py), a
	# brightness factor a texel and how far a photo read it, 0 to 1
	spec = LAYOUT["paint"].get("grain")
	if not spec:
		return np.ones(len(where), np.float32), np.zeros(len(where), np.float32)
	return finish.grained(*sourced(where, normal), sheet("grain"), spec, sheet("wear"), LAYOUT["paint"]["wear"], sheet("inner") if "inner" in spec else None)


def sourced(where, normal):
	# Texels' places and normals in Blender's axes as FS, WL and BL, inches,
	# and along the same three
	return (np.stack([ORIGIN["station"] - where[:, 0] / INCH, ORIGIN["waterline"] + where[:, 2] / INCH, -where[:, 1] / INCH], -1),
		np.stack([-normal[:, 0], normal[:, 2], -normal[:, 1]], -1))


SHEETS = {}


def sheet(name):
	# A sheet read off the photos beside this file (wear.png, grain.png, inner.png)
	from PIL import Image
	if name not in SHEETS:
		SHEETS[name] = np.asarray(Image.open(Path(__file__).with_name(name + ".png")))
	return SHEETS[name]


def engine_polar(station, waterline, buttline):
	# Points (arrays of FS, WL, BL) round their own engine's axis: degrees
	# from the top, + outboard, the side (1 right, -1 left) and the distance
	# from it, inches
	side = np.where(buttline >= 0, 1.0, -1.0)
	off = buttline * side - np.interp(station, *axis_run())
	up = waterline - NOZZLE["waterline"]
	return np.degrees(np.arctan2(off, up)), side, np.hypot(off, up)


def axis_run():
	# the engines' axis's buttline at stations an inch apart over the tail
	if not AXES:
		stations = np.arange(math.floor(TAIL_END) - 60.0, NOZZLE["exit"] + 2)
		AXES[:] = [stations, np.array([engine_buttline(float(s)) for s in stations])]
	return AXES


AXES = []


def ringed(station, waterline, buttline):
	# Whether each point (arrays of FS, WL, BL) lies on the ring of bare
	# panels ahead of a nozzle's flaps (layout.paint.nozzle ring)
	_, _, off = engine_polar(station, waterline, buttline)
	return (station > LAYOUT["paint"]["nozzle"]["ring"]["from"]) & (station <= NOZZLE["start"] + 0.5) & (off < NOZZLE["radius"][0] + 3)


def metals(points, normals, flap):
	# The nozzles' flaps (flap: whose texels are theirs), the ring ahead of
	# them (ringed()) and the engine faces at the ducts' ends (faced()), the
	# engines' bare metal: the colour of each texel of theirs, and which those
	# are (layout.paint.nozzle, layout.inlet fan; finish.flaps(), finish.fairing())
	n, petals = LAYOUT["paint"]["nozzle"], LAYOUT["petals"]
	station, waterline, buttline = ORIGIN["station"] - points[:, 0] / INCH, ORIGIN["waterline"] + points[:, 2] / INCH, -points[:, 1] / INCH
	face = faced(station, waterline, buttline) & ~flap
	ring = ringed(station, waterline, buttline) & ~flap
	on = flap | face | ring
	out = np.repeat((np.array(n["outer"], np.float32) / 255)[None], int(on.sum()), 0)
	# the fan its own metal, its blades and what lies behind them in the guide
	# vanes' shade
	fan = LAYOUT["inlet"]["fan"]
	out[face[on]] = np.array(fan["colour"], np.float32) / 255
	out[(face & (station > engine_face()[0] + fan["vanes"]["stations"][1] + 0.1))[on]] *= fan["blades"]["shade"]
	for which in (flap, ring):
		if not which.any():
			continue
		s, w, b = station[which], waterline[which], buttline[which]
		turn, side, off = engine_polar(s, w, b)
		if which is ring:
			out[which[on]] = finish.fairing(n, NOZZLE["start"], s, turn, side, NOZZLE["radius"][0])
			continue
		radial = np.stack([-np.sin(np.radians(turn)) * side, np.cos(np.radians(turn))], -1)   # in Blender's y and z
		facing = (normals[which][:, 1:] * radial).sum(-1)
		length = NOZZLE["exit"] - NOZZLE["start"]
		runs = (NOZZLE["start"], NOZZLE["exit"], NOZZLE_WAIST[0], NOZZLE["exit"] - petals["step"][0] * length, -petals["step"][1])
		out[which[on]] = finish.flaps(n, petals["count"], runs, (s, turn, side, off), facing, -normals[which][:, 0])
	return out, on


def texels(image):
	# An image's pixels as Blender keeps them (rows from its bottom, RGBA)
	out = np.empty(len(image.pixels), np.float32)
	image.pixels.foreach_get(out)
	return out.reshape(image.size[1], image.size[0], 4)


@contextmanager
def baking(parts):
	# The parts as one mesh for Cycles to bake, as they stand now (at rest or
	# posed), selected and active, the parts themselves hidden from the
	# render until it is removed. Cycles bakes selected objects one at a
	# time, each in a render session of its own that loads the whole scene
	# and builds its rays' tree again: the jet's 175 parts took about 0.9 s
	# each a pass, and 200 spheres of 192k triangles baked in 188 s apart
	# against 6.5 s as one. Each part's margin, baked on its own, also
	# overwrote a neighbouring island's edge texels within its reach; as one
	# mesh it fills only texels no face covers. The copy keeps every face's
	# UVs, material, shading and attributes, in the jet's axes
	bpy.context.view_layer.update()
	depsgraph = bpy.context.evaluated_depsgraph_get()
	copies = []
	for o in parts:
		mesh = bpy.data.meshes.new_from_object(o.evaluated_get(depsgraph), depsgraph=depsgraph)
		mesh.transform(o.matrix_world)
		copy = bpy.data.objects.new("baking", mesh)
		bpy.context.scene.collection.objects.link(copy)
		copies.append(copy)
	hidden = [o.hide_render for o in parts]
	for o in parts:
		o.hide_render = True
	bpy.ops.object.select_all(action="DESELECT")
	for copy in copies:
		copy.select_set(True)
	bpy.context.view_layer.objects.active = copies[0]
	meshes = [copy.data for copy in copies[1:]]
	bpy.ops.object.join()
	whole = bpy.context.view_layer.objects.active
	# the copies joined into the first leave their meshes behind, unused
	for mesh in meshes:
		bpy.data.meshes.remove(mesh)
	try:
		yield whole
	finally:
		mesh = whole.data
		bpy.data.objects.remove(whole)
		bpy.data.meshes.remove(mesh)
		for o, was in zip(parts, hidden):
			o.hide_render = was
		for o in parts:
			o.select_set(True)
		bpy.context.view_layer.objects.active = parts[0]


# What the bake shades as it stands open, gear down, speedbrake up and probe
# out: the gear, its doors and bays, the speedbrake and the probe, their doors
# and wells (exposed()). Baked where they rest, stowed behind closed doors, they sit in
# the dark; the rest of the airframe is shaded at rest, so nothing hanging
# open shadows the belly it is stowed against
OPENED = {"gear.doors": 1.0, "gear.nose": 1.0, "gear.main": 1.0, "speedbrake": 1.0, "probe": 1.0}
OPEN_REACH = 24.0   # inches: the ambient occlusion's reach on what stands open
MARGIN = 6   # texels the bakes extend each island by, past its faces
# The thin fittings standing off the skin, whose own share of the ambient
# occlusion is taken back off the skin round them (unshade()): wholly within
# THIN_NEAR of one, easing to none at THIN_REACH, inches
THIN = ("lex_fence_", "antenna_dorsal", "antenna_spine", "antenna_ventral", "antenna_chin", "blade_nose", "pitot_", "aoa_", "temperature")
THIN_NEAR, THIN_REACH = 6.0, 18.0


def unshade(baked, parts):
	# The skin round each thin fitting standing off it (the LEX fences, the
	# blade antennas, the probes) without that fitting's own share of the
	# ambient occlusion: the bake darkened the LEX top to 0.84 of the skin
	# beyond at a fence's foot, fading over 8 in, where the photos show the
	# paint even right up to the fence (dvids7487368: only each fence's sharp
	# sun shadow). Each atlased texel within THIN_REACH of a fitting and not
	# on one gains the share of rays the fittings stop there (occlusion()
	# with and without them, the same rays), wholly within THIN_NEAR and
	# easing to none at THIN_REACH: a fitting's share falls off only as the
	# distance, so lifted wholly to a fixed reach the LEX stepped 6% lighter
	# inside it (0.357 against 0.337 just beyond 12 in). The rest of the
	# jet's occlusion stays as baked; a fitting's own faces keep theirs.
	# Changes baked in place; returns how many texels it lifted and their
	# largest gain
	thin = [o for o in parts if o.name.startswith(THIN)]
	if not thin:
		return 0, 0.0
	fittings = surfaces(thin)
	where = baked["where"].reshape(-1, 3).astype(np.float64)
	normal = baked["normal"].reshape(-1, 3).astype(np.float64) * 2 - 1
	reached = (np.abs(np.linalg.norm(normal, axis=-1) - 1) < 0.01) & (baked["finish"].reshape(-1) > 0) & ~baked["nozzle"].reshape(-1).astype(bool)
	# the texels within reach of a fitting's box, then of its faces
	reach = THIN_REACH * INCH
	near = np.zeros(len(where), bool)
	for o in thin:
		points = cache.placed(o)
		low, high = points.min(0) - reach, points.max(0) + reach
		near |= reached & np.all((where >= low) & (where <= high), axis=1)
	candidates = np.flatnonzero(near)
	keep, distance = [], []
	for i in candidates:
		hit = fittings.find_nearest(Vector(where[i].tolist()))
		if hit[0] is not None and 0.05 * INCH < hit[3] < reach:
			keep.append(i)
			distance.append(hit[3] / INCH)
	keep = np.array(keep, int)
	if not len(keep):
		return 0, 0.0
	whole = surfaces(parts)
	rest = surfaces([o for o in parts if o not in thin])
	t = np.clip((np.array(distance) - THIN_NEAR) / (THIN_REACH - THIN_NEAR), 0, 1)
	share = 1 - t * t * (3 - 2 * t)
	gain = share * (occlusion(rest, where[keep], normal[keep], 1e4) - occlusion(whole, where[keep], normal[keep], 1e4))
	# written back whole: the bake's shade may be a strided view of its image
	shade = np.array(baked["shade"], dtype=np.float64).reshape(-1)
	shade[keep] = np.clip(shade[keep] + np.maximum(gain, 0), 0, 1)
	baked["shade"] = shade.reshape(baked["shade"].shape).astype(baked["shade"].dtype)
	return len(keep), float(gain.max())


def exposed(name):
	return name.startswith(("gear_", "well_", "speedbrake", "probe_brace")) or name in ("launch_bar", "probe", "probe_door", "probe_door_forward")


def closes(name):
	# a door or panel cut from the skin, which closes flush with it
	return "door" in name or name == "speedbrake"


def kinds(o):
	# Each face's kind as the bake shades it: 1 a nozzle's flap, 2 seen open
	# only (exposed()), shaded in the open pose, 0 the rest, at rest. A door
	# or the speedbrake, cut from the skin, is seen closed from outside: its
	# outer faces and its edges keep the shading at rest, and only its
	# inside, turned against the skin, takes the open pose's: the faces on
	# the skin as it stood before the openings were cut, since a panel's
	# middle lies inches from the hole's rim. An edge, closed, stands in a gap
	# of no width against the hole's rim, and shows only through the crack
	# the two rims leave at a glancing view: shaded open, unshaded, it lit
	# there as a dashed light line round the door
	whole = 1.0 if o.name in NOZZLE_PARTS else 2.0 if exposed(o.name) else 0.0
	values = [whole] * len(o.data.polygons)
	if whole == 2.0 and closes(o.name):
		skin = UNCUT["fuselage"]
		for p in o.data.polygons:
			near, facing, _, distance = skin.find_nearest(o.matrix_world @ p.center)
			if near is not None and distance < 0.5 * INCH and facing.dot(o.matrix_world.to_3x3() @ p.normal) > -0.5:
				values[p.index] = 0.0
	return values


def surfaces(parts, more=None):
	# The parts' faces as they stand now (at rest or posed), in the jet's
	# axes, for casting rays against, and `more` (vertices, faces' corners)
	points, faces = [], []
	for o in parts:
		base = sum(len(p) for p in points)
		points.append(cache.placed(o))
		faces.extend([base + i for i in p.vertices] for p in o.data.polygons)
	if more:
		base = sum(len(p) for p in points)
		points.append(np.array([tuple(v) for v in more[0]], float).reshape(-1, 3))
		faces.extend([base + i for i in f] for f in more[1])
	return BVHTree.FromPolygons(np.concatenate(points).tolist(), faces)


def occlusion(tree, points, normals, reach, rays=64):
	# The ambient occlusion at points on the jet (N, 3: metres, Blender's
	# axes) facing their normals (N, 3), as Cycles bakes it: the share of the
	# rays over the hemisphere about the normal, cosine weighted, that no face
	# of `tree` stops within `reach` (metres). The rays spread evenly over
	# the disc the hemisphere projects onto (a sunflower's), so the share
	# carries none of the bake's noise; each starts a tenth of a millimetre
	# off the face
	k = np.arange(rays) + 0.5
	radius, turn = np.sqrt(k / rays), k * math.pi * (3 - math.sqrt(5))
	disc = np.c_[radius * np.cos(turn), radius * np.sin(turn), np.sqrt(1 - radius * radius)]
	out = np.empty(len(points))
	for i, (p, n) in enumerate(zip(points, normals)):
		n = Vector(n).normalized()
		t = n.orthogonal().normalized()
		origin = Vector(p) + n * 1e-4
		out[i] = sum(tree.ray_cast(origin, d, reach)[0] is None for d in (disc @ np.array([t, n.cross(t), n])).tolist()) / rays
	return out


@contextmanager
def posed(drives):
	# Every joint that turns or slides moved to its drive's value through its
	# keys, as the engine moves it (render.py), and back to rest after
	moved = []
	for name, j in JOINTS.items():
		if j["motion"] not in ("rotate", "slide") or j["drive"] not in drives:
			continue
		value = interp(j["keys"], drives[j["drive"]])
		obj = NODES[name]
		moved.append((obj, obj.rotation_mode, obj.matrix_basis.copy()))
		axis = Vector((j["axis"][0], -j["axis"][2], j["axis"][1]))   # glTF to Blender
		if j["motion"] == "rotate":
			obj.rotation_mode = "QUATERNION"
			obj.rotation_quaternion = obj.rotation_quaternion @ Quaternion(axis, value)
		else:
			obj.location += axis * value
	bpy.context.view_layer.update()
	try:
		yield
	finally:
		for obj, mode, basis in reversed(moved):
			obj.rotation_mode = mode
			obj.matrix_basis = basis
		bpy.context.view_layer.update()


def bakes(parts, frames):
	# The atlas's UVs and what Cycles bakes on them, each material's texture
	# node the target: every part unwrapped, the skin under the stencils (at
	# their frames) on islands of its own, faces folding over others on
	# theirs, all packed; then the ambient occlusion, the normals in the
	# objects' axes, each texel's place on the jet, which texels are the
	# nozzles' flaps, and each texel's finish (layout.paint gear), as the
	# bakes' pixels (rows from the atlas's bottom); the occlusion of what is
	# seen open (exposed()) baked open
	bpy.ops.object.select_all(action="DESELECT")
	for o in parts:
		o.select_set(True)
	bpy.context.view_layer.objects.active = parts[0]
	# the stencils' islands packed to STENCIL_TEXEL: each part added takes its
	# share of the atlas and coarsens every texel, the stencils' too (at a
	# fixed density they passed layout.stencils' limit three times), so their
	# density is raised and the atlas packed again until their coarsest texel
	# is within it
	density = STENCIL_DENSITY
	for _ in range(5):
		bpy.ops.object.mode_set(mode="EDIT")
		bpy.ops.mesh.select_all(action="SELECT")
		bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=GUTTER, scale_to_bounds=False)
		bpy.ops.object.mode_set(mode="OBJECT")
		joined = stencil_islands(parts, frames, density)
		unfolded(parts)
		coarsened(parts)
		sharpened(parts)
		bpy.ops.object.mode_set(mode="EDIT")
		bpy.ops.mesh.select_all(action="SELECT")
		bpy.ops.uv.pack_islands(rotate=True, margin_method="FRACTION", margin=GUTTER, shape_method="CONCAVE")
		bpy.ops.object.mode_set(mode="OBJECT")
		coarsest = stencil_texel(joined) / (1 - STRIP)
		if coarsest <= STENCIL_TEXEL:
			break
		density *= coarsest / STENCIL_TEXEL * 1.02
	else:
		raise SystemExit(f"stencils: their coarsest texel {coarsest:.3f} in at {density:.2f} times the rest's density, past {STENCIL_TEXEL}")
	print(f"stencils: {density:.2f} times the rest's density, their coarsest texel {coarsest:.3f} in")
	# faces the packed atlas lays over others at a texel's centre (a sliver at
	# FS 436-440, two vertices 0.4 in apart within 0.1 texel, which no edge
	# test sees): laid into a strip the packed islands leave free (packed
	# again instead, each pass found new ones: 9, 8, 6, 6 faces)
	for o in parts:
		for loop in o.data.uv_layers.active.data:
			loop.uv = loop.uv * (1 - STRIP)
	strip = {"left": 1 - STRIP, "right": 1.0, "x": 0.0, "y": 0.0, "row": 0.0}
	for _ in range(8):
		if not unfolded(parts, BAKED, strip) + unfolded(parts, ATLAS, strip):
			break
	else:
		raise SystemExit("faces still lie over others on the packed atlas")
	targets = [next(n for n in m.node_tree.nodes if n.type == "TEX_IMAGE") for m in MATERIALS.values()]
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.samples = 48
	scene.cycles.device = "CPU"
	# each pass a band of the atlas's rows at a time (banded()), its margin
	# EXTEND: what lies across a seam is on another island, in another band
	scene.render.bake.margin, scene.render.bake.margin_type = MARGIN, "EXTEND"

	def band(whole, run, data=True):
		return detailed.banded([whole], targets, BAKED, MARGIN, run, data=data)

	# which texels are the nozzles' flaps and which are seen open only: each
	# face's kind (kinds()), emitted below
	for o in parts:
		(o.data.attributes.get("kind") or o.data.attributes.new("kind", "FLOAT", "FACE")).data.foreach_set("value", kinds(o))
		(o.data.attributes.get("part") or o.data.attributes.new("part", "INT", "FACE")).data.foreach_set("value", np.full(len(o.data.polygons), parts.index(o), np.int32))
	with baking(parts) as whole:
		laid = faced_mesh(whole.data)
		# the occlusion in 8 bits, sRGB, as a colour bake keeps it
		shade = band(whole, lambda: bpy.ops.object.bake(type="AO", use_clear=True), data=False)[..., 0].copy()
		normal = band(whole, lambda: bpy.ops.object.bake(type="NORMAL", normal_space="OBJECT", use_clear=True))[..., :3].copy()
		# Each texel's place on the jet: a temporary shader emits its position
		scene.cycles.samples = 1
		temporary = []
		for m in MATERIALS.values():
			nodes, links = m.node_tree.nodes, m.node_tree.links
			geometry, emission = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeEmission")
			links.new(geometry.outputs["Position"], emission.inputs["Color"])
			links.new(emission.outputs["Emission"], nodes["Material Output"].inputs["Surface"])
			temporary.append((m, geometry, emission))
		emit = lambda: bpy.ops.object.bake(type="EMIT", use_clear=True)
		where = band(whole, emit)[..., :3].copy()
		indices = []
		for m, geometry, emission in temporary:
			index = m.node_tree.nodes.new("ShaderNodeAttribute")
			index.attribute_type, index.attribute_name = "GEOMETRY", "kind"
			m.node_tree.links.new(index.outputs["Fac"], emission.inputs["Color"])
			indices.append((m, index))
		kind = np.rint(band(whole, emit)[..., 0])
		for m, index in indices:
			m.node_tree.nodes.remove(index)
		# and each texel's finish: 1 and up for ATLASED's, 0 for the rest
		for m, index in indices:
			value = m.node_tree.nodes.new("ShaderNodeValue")
			value.outputs[0].default_value = float(ATLASED.index(m.name) + 1) if m.name in ATLASED else 0.0
			m.node_tree.links.new(value.outputs[0], next(e for n, g, e in temporary if n == m).inputs["Color"])
		finish = np.rint(band(whole, emit)[..., 0]).astype(np.int8)
		for m, _ in indices:
			m.node_tree.nodes.remove(next(n for n in m.node_tree.nodes if n.type == "VALUE"))
		for m, geometry, emission in temporary:
			nodes = m.node_tree.nodes
			nodes.remove(geometry)
			nodes.remove(emission)
			m.node_tree.links.new(nodes["Principled BSDF"].outputs["BSDF"], nodes["Material Output"].inputs["Surface"])
	for o in parts:
		for name in ("kind", "part"):
			if name in o.data.attributes:
				o.data.attributes.remove(o.data.attributes[name])
	# what stands open shaded by what is near it alone (OPEN_REACH): the
	# airframe over the gear would darken it all, the bake having no ground
	# under the jet to light it from below, where the photos show the legs
	# white
	# (the scene has no world here: one for this bake alone)
	scene.cycles.samples = 48
	world = scene.world
	scene.world = bpy.data.worlds.new("open")
	scene.world.light_settings.distance = OPEN_REACH * INCH
	with posed(OPENED), baking(parts) as whole:
		open_ = band(whole, lambda: bpy.ops.object.bake(type="AO", use_clear=True), data=False)[..., 0].copy()
	bpy.data.worlds.remove(scene.world)
	scene.world = world
	nozzle = kind == 1
	shade = np.where(kind == 2, open_, shade)
	return dict({"shade": shade, "normal": normal, "where": where, "nozzle": nozzle, "finish": finish}, **laid, names=np.array([o.name for o in parts]))


def faced_mesh(mesh):
	# A mesh to be painted, as triangles: each one's corners (metres), its
	# corners' normals as they shade and its corners on the sheet, its finish
	# (1 and up for ATLASED's, 0 for the rest), its kind (kinds()) and its part
	mesh.calc_loop_triangles()
	count = len(mesh.loop_triangles)
	loops, faces = np.empty(count * 3, np.int32), np.empty(count, np.int32)
	mesh.loop_triangles.foreach_get("loops", loops)
	mesh.loop_triangles.foreach_get("polygon_index", faces)
	def each(data, name, width, kind=np.float32):
		out = np.empty(len(data) * width, kind)
		data.foreach_get(name, out)
		return out.reshape(-1, width) if width > 1 else out
	vertex = each(mesh.loops, "vertex_index", 1, np.int32)
	slot = each(mesh.polygons, "material_index", 1, np.int32)
	finish = np.array([ATLASED.index(m.name) + 1 if m and m.name in ATLASED else 0 for m in mesh.materials], np.int8)
	return {
		"corners": each(mesh.vertices, "co", 3)[vertex[loops]].reshape(-1, 3, 3),
		"normals": each(mesh.corner_normals, "vector", 3)[loops].reshape(-1, 3, 3),
		"uvs": each(mesh.uv_layers.active.data, "uv", 2)[loops].reshape(-1, 3, 2),
		"finishes": finish[slot][faces],
		"kinds": each(mesh.attributes["kind"].data, "value", 1)[faces].astype(np.int8),
		"parts": each(mesh.attributes["part"].data, "value", 1, np.int32)[faces].astype(np.int16),
	}


# The ambient occlusion's reach on the stores, inches: a rack shaded by its
# pylon and the wing over it, not by a tank on the next station
STORE_REACH = 12.0


def store_kind(o):
	# A store part's kind, from its name (an object or its name): the
	# wingtip rails are tips
	name = o if isinstance(o, str) else o.name
	return "tip" if re.fullmatch(r"rail_[19]", name) else name.split("_")[0]


def bordered(parts, size, covered, kinds=None):
	# The texels of an atlas's UV islands too narrow for its bake, and whence
	# on it each takes its paint (finish.matched()), over all its parts;
	# kinds: each part's faces' finishes, by its name, where they differ
	found = []
	for o in parts:
		mesh, uv = o.data, o.data.uv_layers.active.data
		mesh.calc_loop_triangles()
		triangles = np.array([[(uv[i].uv.x * size, uv[i].uv.y * size) for i in t.loops] for t in mesh.loop_triangles])
		corners = np.array([tuple(t.vertices) for t in mesh.loop_triangles])
		if not len(corners):
			continue
		worn = np.array([kinds[o.name][t.polygon_index] for t in mesh.loop_triangles]) if kinds else np.zeros(len(corners))
		found.append(finish.matched(triangles, cache.placed(o)[corners], corners, worn, covered))
	return [np.concatenate(v) for v in zip(*found)]


def paint_stores(stored, key, folder=None):
	# The stores' own atlas (layout.stores.paint): every part's UVs unique,
	# the ambient occlusion baked in layers (store_bakes()), then finish.py's
	# paint, as JPEG; the UVs and bakes from the cache folder when it holds an
	# entry under the key (store_key())
	spec = LAYOUT["stores"]["paint"]
	size = spec["atlas"]
	scene = bpy.context.scene
	scene.world = scene.world or bpy.data.worlds.new("world")
	for o in stored:
		o.hide_render = False
	material = MATERIALS["stores"]
	nodes, links = material.node_tree.nodes, material.node_tree.links
	target = nodes.new("ShaderNodeTexImage")
	nodes.active = target
	baked = cache.fetch(folder, "stores", key, stored, lambda: store_bakes(stored, size, target))
	for o in stored:
		o.hide_render = False
	part = baked["part"].astype(int)
	where = baked["where"].astype(np.float64)
	covered = part > 0
	size = finish.texel_size(where, covered)
	inches = size / INCH
	# the occlusion bake's noise smoothed as the airframe's is (soften()),
	# twice as wide: 48 samples a texel left steps of up to 17% between
	# neighbouring texels on the wingtip rails (the 95th percentile) on a rail
	# meant to read as one even tone
	occlusion = finish.soften(baked["occlusion"].astype(np.float64), where, covered, size, sigma=2.0, reach=4)
	frames = [FRAMES.get(o.name, {"name": o.name, "kind": store_kind(o), "nose": [0, 0, 0], "axis": [-1, 0, 0], "up": [0, 0, 1]}) for o in stored]
	# the centreline's pylon is of a kind of its own, with its own sheet
	frames = [dict(f, kind="centreline") if o.name == "pylon_5" else f for o, f in zip(stored, frames)]
	from PIL import Image
	imaged = lambda sheet: dict(sheet, image=np.asarray(Image.open(Path(__file__).with_name(sheet["file"])).convert("RGB"), np.float32))
	spec = {k: dict(v, sheet=imaged(v["sheet"])) if isinstance(v, dict) and "sheet" in v else v for k, v in spec.items()}
	spec["tip"] = dict(spec["tip"], face=imaged(spec["tip"]["face"]))
	spec["tank"] = dict(spec["tank"], nose={node: dict(nose, sheet=imaged(nose["sheet"])) for node, nose in spec["tank"].get("nose", {}).items()})
	grey = np.array(LAYOUT["paint"]["lower"]) / 255
	# the wingtip LAU-7's light ends: its cap to the cap's joint and its cone
	# from the cone's base (layout.stores.rails.tip)
	tip = STORES["rails"]["tip"]
	spec = dict(spec, tip=dict(spec["tip"], light=[tip["cap"], float(np.linalg.norm(np.subtract(tip["aft"], tip["front"]))) - tip["cone"]]))
	out = np.concatenate([finish.colour(spec, grey, occlusion[a:b], where[a:b], part[a:b], frames, inches[a:b]) for a, b, _, _ in finish.bands(len(part), 0, 512)])
	# the fasteners the photos found on the stores' own parts (the wingtip
	# rails' rows, layout.fasteners)
	factor = np.ones(covered.shape)
	factor[covered] = fasteners(where[covered], size[covered], on=[o.name for o in stored])
	out *= factor[..., None]
	# the markings a store wears (layout.stores.paint markings): each on its
	# part, at its place along the part's axis and round it from its top
	flat, done, inks = out[covered], set(), []
	for mark in spec.get("markings", []):
		index = [o.name for o in stored].index(mark["node"])
		nose, axis, up = (Vector(frames[index][k]) for k in ("nose", "axis", "up"))
		up = (up - axis * up.dot(axis)).normalized()
		turn = math.radians(mark["turn"])
		out_ = up * math.cos(turn) - axis.cross(up) * math.sin(turn) * mark["side"]   # side: 1 where it is the right that is outboard
		start = nose + axis * mark["station"] * INCH
		centre, normal, _, _ = built([mark["node"]]).ray_cast(start + out_ * 40 * INCH, -out_)
		if centre is None:
			raise SystemExit(f"layout.stores.paint markings: no skin of {mark['node']} at {mark['station']}")
		above = (UP - normal * UP.dot(normal)).normalized()
		inks.append((mark, {}, centre, above.cross(normal), above, normal) + marking_image(mark))
	markings(flat, where[covered], size[covered], None, inks, done)
	if len(done) < len(inks):
		raise SystemExit("layout.stores.paint markings: one painted nothing")
	out[covered] = flat
	sheen = np.zeros(covered.shape + (3,))
	sheen[covered] = np.stack([occlusion[covered], np.full(int(covered.sum()), spec["surface"][0]), np.full(int(covered.sum()), spec["surface"][1])], -1)
	rows, columns, *source = bordered(stored, spec["atlas"], covered)
	print(f"stores: {len(rows)} texels of UV islands too narrow for the bake take the face's paint they border")
	covered = covered.copy()
	for sheet in (out, sheen, covered):
		sheet[rows, columns] = sheet[tuple(source)]
	sheen, painted = finish.bleed(sheen, covered)
	sheen[~painted] = (1, *spec["surface"])
	# each island's paint carried into the gutters round it, the JPEG's blocks
	# seeing no edge there (finish.bleed()); grey past them
	out, painted = finish.bleed(out, covered)
	out[~painted] = grey
	target.image = packed((out[::-1] * 255 + 0.5).astype(np.uint8), "stores")
	mapped(material, target, packed((np.clip(sheen[::-1], 0, 1) * 255 + 0.5).astype(np.uint8), "stores_surface"))


def store_bakes(stored, size, target):
	# The stores' UVs and what Cycles bakes on them into `target` (the stores
	# material's texture node): the part each texel lies on (its index in
	# `stored`, from 1), its place, and the ambient occlusion in layers, each
	# part with only the parts it is always shown with (a rack under its
	# pylon, a rail beside its rack: never a tank's shadow on a pylon the
	# loadout may show bare, nor a LAU-127's on the LAU-7 that takes its
	# place). The airframe stands in every layer, so the wing shades its pylons
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	bpy.ops.object.select_all(action="DESELECT")
	for o in stored:
		o.select_set(True)
	bpy.context.view_layer.objects.active = stored[0]
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.002, scale_to_bounds=False)
	bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", margin=0.006)
	bpy.ops.object.mode_set(mode="OBJECT")
	nodes, links = MATERIALS["stores"].node_tree.nodes, MATERIALS["stores"].node_tree.links

	def bake(kind, shown, baked, emit=None, size=size, **options):
		image = bpy.data.images.new(kind, size, size, alpha=False, float_buffer=True)
		image.colorspace_settings.name = "Non-Color"
		target.image = image
		for o in stored:
			o.hide_render = o not in shown and o not in baked
		made = []
		if emit:
			# emit: makes the node whose output socket is baked by emission
			emission = nodes.new("ShaderNodeEmission")
			source = emit(nodes)
			links.new(source, emission.inputs["Color"])
			links.new(emission.outputs["Emission"], nodes["Material Output"].inputs["Surface"])
			made = [emission, source.node]
		with baking(baked):
			bpy.ops.object.bake(type="EMIT" if emit else kind, use_clear=True, margin=0, **options)
		out = texels(image)
		for n in made:
			nodes.remove(n)
		links.new(nodes["Principled BSDF"].outputs["BSDF"], nodes["Material Output"].inputs["Surface"])
		bpy.data.images.remove(image)
		return out

	# each face's part, its index in `stored` from 1, as an attribute the
	# joined copy keeps (baking())
	for i, o in enumerate(stored):
		(o.data.attributes.get("part") or o.data.attributes.new("part", "FLOAT", "FACE")).data.foreach_set("value", [float(i + 1)] * len(o.data.polygons))

	def index(n):
		node = n.new("ShaderNodeAttribute")
		node.attribute_type, node.attribute_name = "GEOMETRY", "part"
		return node.outputs["Fac"]
	scene.cycles.samples = 1
	part = np.rint(bake("part", stored, stored, emit=index)[..., 0]).astype(np.int32)
	# the occlusion, which changes slowly, is baked at half the atlas's size
	coarse = np.rint(bake("part", stored, stored, emit=index, size=size // 2)[..., 0]).astype(np.int32)
	for o in stored:
		o.data.attributes.remove(o.data.attributes["part"])
	where = bake("where", stored, stored, emit=lambda n: n.new("ShaderNodeNewGeometry").outputs["Position"])[..., :3]
	# the layers, each baked with the parts it is always shown with
	first = [o for o in stored if store_kind(o) in ("pylon", "ejector", "brace", "tip")]
	racks = [o for o in stored if store_kind(o) == "rack"]
	layers = [(first, first), (racks, first), ([o for o in stored if store_kind(o) == "tank"], first),
		([o for o in stored if store_kind(o) == "rail"], first + racks), ([o for o in stored if store_kind(o) == "launcher"], first + racks)]
	reach = scene.world.light_settings.distance
	scene.world.light_settings.distance = STORE_REACH * INCH
	# 48 samples a texel, softened, still left blotches of 2% an inch or two
	# across along the wingtip rails, unlike from one rail to the other (the
	# noise, not the shape); the stores' atlas is small enough to take more
	scene.cycles.samples = 256
	occlusion = np.ones((size, size), np.float32)
	for baked, shown in layers:
		if not baked:
			continue
		shade = bake("AO", shown, baked, size=size // 2)
		# carried a texel or two past each island's edge, where a fine texel
		# can lie in a coarse one no face covers
		those = [stored.index(o) + 1 for o in baked]
		shade = finish.bleed(shade, np.isin(coarse, those), 2)[0][..., 0].repeat(2, 0).repeat(2, 1)
		mine = np.isin(part, those)
		occlusion[mine] = shade[mine]
	scene.world.light_settings.distance = reach
	return {"part": part, "where": where, "occlusion": occlusion}


def pilot_seated():
	# What shades the pilot: the simple cockpit he sits in (the seat at his
	# back, the consoles under his arms); the canopy's glass over his helmet
	# would shade it as a roof would, and is left out
	return [NODES[n] for n in ("cockpit_panels",) if n in NODES]


def swatched(parts):
	# The finishes the parts' faces wear, each read off the swatch its UVs
	# stand on (detailed.swatch()): their names in order, with black, which
	# the paint lays where no face lies; and for each part each face's place
	# among them, from 1. Simple.paint() and paint_pilot() lay it on the faces
	# as the attribute `finish` the bakes read, so their keys take it too: a
	# part given another finish bakes again. The finishes these parts do not
	# wear count in neither: one added for a fitting of the detailed cockpit's
	# that the simple one leaves out moves its swatches, not their bakes
	grid, every = detailed.GRID, sorted(detailed.FINISHES)
	worn = {}
	for o in parts:
		layer = o.data.uv_layers.active
		corners = (layer.data[f.loop_indices[0]].uv for f in o.data.polygons)
		worn[o.name] = [every[int(v * grid) * grid + int(u * grid)] for u, v in corners]
	names = sorted({"black"}.union(*worn.values()))
	return names, {name: [float(names.index(finish) + 1) for finish in faces] for name, faces in worn.items()}


def pilot_key():
	# The pilot's bakes' key: his faces, the simple cockpit's within the
	# occlusion's reach of him, the reach, the cavity's, the atlas's size, the
	# samples and the code that unwraps and bakes
	spec = LAYOUT["pilot"]["paint"]
	key = cache.Key("pilot")
	key.meshes([NODES["pilot"]])
	key.surroundings([NODES["pilot"]], pilot_seated(), spec["reach"] * INCH, INCH)
	key.add(spec["atlas"], spec["reach"], spec["cavity"]["reach"], spec["samples"])
	key.add(*swatched([NODES["pilot"]]))
	return key


def unwrapped(o, angles, margin):
	# The pilot's UVs: Blender's smart projection, its islands cut at the first
	# of the angles, brought to one scale and packed `margin` (a share of the
	# atlas) apart. An island is every face in touch within that angle of one
	# direction, seen along it, so one part can stand in front of another (the
	# sight's lip before the wall behind it) and the two share texels, one's
	# paint showing on the other: each island that lies on itself is projected
	# again at the next angle
	bpy.ops.object.select_all(action="DESELECT")
	o.select_set(True)
	bpy.context.view_layer.objects.active = o
	settings = bpy.context.scene.tool_settings
	synced, settings.use_uv_select_sync = settings.use_uv_select_sync, True
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_mode(type="FACE")
	bpy.ops.mesh.select_all(action="SELECT")
	for angle in angles:
		bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=0.003, scale_to_bounds=False)
		bpy.ops.mesh.select_all(action="SELECT")
		bpy.ops.uv.average_islands_scale()
		bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", margin_method="FRACTION", margin=margin, shape_method="AABB")
		bpy.ops.uv.select_overlap()
		o.update_from_editmode()
		folded = sum(f.select for f in o.data.polygons)
		print(f"pilot: {folded} faces lie on others in his atlas with its islands cut at {angle} degrees")
		if not folded:
			break
		bpy.ops.mesh.select_linked(delimit={"UV"})
	bpy.ops.object.mode_set(mode="OBJECT")
	settings.use_uv_select_sync = synced


def pilot_bakes(o, seated, size, target):
	# The pilot's UVs (each face a place of its own in his atlas) and what
	# Cycles bakes on them into `target` (his material's texture node): the
	# finish each texel lies on (its place among those he wears, from 1, the
	# face attribute `finish`: swatched()), its place, his ambient occlusion
	# with the simple cockpit round him and nothing else of the jet, and his
	# cavity, the same over a short reach (the folds, and where gear lies on
	# him)
	spec = LAYOUT["pilot"]["paint"]
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	unwrapped(o, spec["unwrap"], spec["margin"] / size)
	nodes, links = OWN["pilot"].node_tree.nodes, OWN["pilot"].node_tree.links

	def bake(kind, emit=None):
		image = bpy.data.images.new(kind, size, size, alpha=False, float_buffer=True)
		image.colorspace_settings.name = "Non-Color"
		target.image = image
		made = []
		if emit:
			emission = nodes.new("ShaderNodeEmission")
			source = emit(nodes)
			links.new(source, emission.inputs["Color"])
			links.new(emission.outputs["Emission"], nodes["Material Output"].inputs["Surface"])
			made = [emission, source.node]
		with baking([o]):
			bpy.ops.object.bake(type="EMIT" if emit else kind, use_clear=True, margin=0)
		out = texels(image)
		for n in made:
			nodes.remove(n)
		links.new(nodes["Principled BSDF"].outputs["BSDF"], nodes["Material Output"].inputs["Surface"])
		bpy.data.images.remove(image)
		return out

	def finished(n):
		node = n.new("ShaderNodeAttribute")
		node.attribute_type, node.attribute_name = "GEOMETRY", "finish"
		return node.outputs["Fac"]
	shown = {o, *seated}
	hidden = {x: x.hide_render for x in scene.objects}
	for x in scene.objects:
		x.hide_render = x not in shown
	reach = scene.world.light_settings.distance
	try:
		scene.cycles.samples = 1
		surface = np.rint(bake("finish", emit=finished)[..., 0]).astype(np.int32)
		where = bake("where", emit=lambda n: n.new("ShaderNodeNewGeometry").outputs["Position"])[..., :3]
		scene.world.light_settings.distance = spec["reach"] * INCH
		scene.cycles.samples = spec["samples"]
		occlusion = bake("AO")[..., 0]
		scene.world.light_settings.distance = spec["cavity"]["reach"] * INCH
		cavity = bake("AO")[..., 0]
	finally:
		scene.world.light_settings.distance = reach
		for x, was in hidden.items():
			x.hide_render = was
	return {"finish": surface, "where": where, "occlusion": occlusion, "cavity": cavity}


def packed(pixels, name):
	# An image of pixels (rows from the image's top, 0-255 RGB) as JPEG at
	# QUALITY, loaded and packed into the model, its file gone
	from PIL import Image
	import tempfile
	with tempfile.TemporaryDirectory() as folder:
		path = Path(folder) / f"{name}.jpg"
		Image.fromarray(pixels).save(path, "JPEG", quality=QUALITY, subsampling=0)
		image = bpy.data.images.load(str(path))
		image.pack()
	image.name = name
	return image


class Simple:
	# The simple cockpit's own atlas (layout.cockpit paint): the meshes it
	# covers, the numbers its bakes read, their key, the bakes and the paint

	@staticmethod
	def parts():
		# The simple cockpit's meshes its own atlas covers
		return [NODES[n] for n in ("cockpit_panels", "cockpit_canopy", *ACTUATOR) if n in NODES]

	@staticmethod
	def spec():
		# The simple cockpit's paint: the detailed cockpit's (layout.panel paint)
		# at its own atlas's size (layout.cockpit paint)
		return {**LAYOUT["panel"]["paint"], **LAYOUT["cockpit"]["paint"]}

	@staticmethod
	def key():
		# The simple cockpit's bakes' key: its faces, the pilot's within the
		# occlusion's reach of them, the numbers its bakes read and the code that
		# unwraps and bakes
		spec = Simple.spec()
		parts = Simple.parts()
		key = cache.Key("simple")
		key.meshes(parts)
		key.surroundings(parts, [NODES["pilot"]] if "pilot" in NODES else [], spec["reach"] * INCH, INCH)
		key.add({k: spec[k] for k in ("atlas", "margin", "reach", "cavity", "bevel", "samples")})
		key.add(*swatched(parts))
		key.code(Simple.bakes, detailed.maps, detailed.banded, baking, detailed.texels, swatched)
		return key

	@staticmethod
	def bakes(parts, spec, target):
		# The simple cockpit's UVs, one atlas over its meshes (Blender's smart
		# projection, its islands cut at 60 degrees, packed), and its maps
		# (cockpit.py maps()), its occlusion cast by itself and the pilot alone
		scene = bpy.context.scene
		bpy.ops.object.select_all(action="DESELECT")
		for o in parts:
			o.select_set(True)
		bpy.context.view_layer.objects.active = parts[0]
		bpy.ops.object.mode_set(mode="EDIT")
		bpy.ops.mesh.select_all(action="SELECT")
		bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, scale_to_bounds=False)
		bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", scale=True, margin_method="FRACTION", margin=spec["margin"] / spec["atlas"], shape_method="AABB")
		bpy.ops.object.mode_set(mode="OBJECT")
		shown = {*parts, *([NODES["pilot"]] if "pilot" in NODES else [])}
		hidden = {x: x.hide_render for x in scene.objects}
		for x in scene.objects:
			x.hide_render = x not in shown

		def run(kind):
			with baking(parts):
				bpy.ops.object.bake(type=kind, normal_space="TANGENT", use_clear=True, margin=spec["margin"], margin_type="EXTEND")
		try:
			return detailed.maps(OWN["cockpit"], spec, target, run, parts)
		finally:
			for x, was in hidden.items():
				x.hide_render = was

	@staticmethod
	def paint(key, folder=None):
		# The simple cockpit's own atlas in place of the detailed cockpit's
		# swatches it wore: each face's finish read off the swatch its UVs stand
		# on (detailed.swatch()), the bakes from the cache folder when it holds
		# an entry under the key (Simple.key()), painted as the detailed
		# cockpit's panels are (cockpit.py painted()), as JPEG
		spec = Simple.spec()
		parts = Simple.parts()
		if not parts:
			return
		names, finishes = swatched(parts)
		for o in parts:
			for old in list(o.data.uv_layers):
				o.data.uv_layers.remove(old)
			o.data.uv_layers.new(name="UVMap")
			attribute = o.data.attributes.new("finish", "FLOAT", "FACE")
			attribute.data.foreach_set("value", finishes[o.name])
		material = OWN["cockpit"]
		nodes, links = material.node_tree.nodes, material.node_tree.links
		swatches = next(n for n in nodes if n.type == "TEX_IMAGE")
		target = nodes.new("ShaderNodeTexImage")
		nodes.active = target
		scene = bpy.context.scene
		scene.world = scene.world or bpy.data.worlds.new("world")
		baked = cache.fetch(folder, "simple", key, parts, lambda: Simple.bakes(parts, spec, target))
		for o in parts:
			o.data.attributes.remove(o.data.attributes["finish"])
		colour = detailed.painted(baked, names, spec)
		rows, columns, *source = bordered(parts, spec["atlas"], baked["finish"] > 0, finishes)
		print(f"simple cockpit: {len(rows)} texels of UV islands too narrow for the bake take the face's paint they border")
		colour[rows, columns] = colour[tuple(source)]
		target.image = packed((colour[::-1] * 255 + 0.5).astype(np.uint8), "cockpit")
		links.new(target.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
		nodes.remove(swatches)


def stitched(where, covered, size):
	# The pilot's seams, zips and rows of webbing (STITCHES, laid on his
	# clothes by figure(); layout.pilot gear seams lines) over his atlas, as a
	# factor on the paint: each of the texels `covered` (his clothes') within
	# a line's half width darkened to its share, its edge sharp across the
	# texel
	spec = LAYOUT["pilot"]["gear"]["seams"]["lines"]
	points, texel = where[covered], size[covered]
	cells = finish.Cells(points, INCH)
	shade = np.ones(len(points))
	for kind, line in STITCHES:
		half, share = spec[kind]
		laid = np.array([tuple(p) for p in line])
		for a, b in zip(laid, laid[1:]):
			pick = cells.near(a, b, half * INCH + texel.max())
			if not len(pick):
				continue
			run = b - a
			t = np.clip(((points[pick] - a) @ run) / max(run @ run, 1e-18), 0, 1)
			gap = np.linalg.norm(points[pick] - (a + t[:, None] * run), axis=1)
			cover = np.clip((half * INCH - gap) / texel[pick] + 0.5, 0, 1)
			shade[pick] = np.minimum(shade[pick], 1 - (1 - share) * cover)
	factor = np.ones(where.shape[:2])
	factor[covered] = shade
	return factor


def paint_pilot(key, folder=None):
	# The pilot's own atlas (layout.pilot paint): the finish each face wears
	# (layout.panel finishes), shaded by his ambient occlusion and his cavity,
	# his cloth (`cloth` finishes) uneven and softly folded (detailed.cloth()),
	# with his clothes' seams, zips and rows of webbing over it (stitched()); and
	# his surface map, each finish's roughness and metalness (layout.panel
	# paint surface) as glTF reads them (green and blue), so the engine lights
	# the visor, the helmet and the cloth each as its own. Both JPEG, in place
	# of the swatches he wore until now; the UVs and bakes from the cache
	# folder when it holds an entry under the key (pilot_key())
	spec = LAYOUT["pilot"]["paint"]
	size = spec["atlas"]
	o = NODES["pilot"]
	names, finishes = swatched([o])
	attribute = o.data.attributes.get("finish") or o.data.attributes.new("finish", "FLOAT", "FACE")
	attribute.data.foreach_set("value", finishes[o.name])
	for old in list(o.data.uv_layers):
		o.data.uv_layers.remove(old)
	o.data.uv_layers.new(name="UVMap")
	material = OWN["pilot"]
	nodes, links = material.node_tree.nodes, material.node_tree.links
	swatches = next(n for n in nodes if n.type == "TEX_IMAGE")
	target = nodes.new("ShaderNodeTexImage")
	nodes.active = target
	scene = bpy.context.scene
	scene.world = scene.world or bpy.data.worlds.new("world")
	baked = cache.fetch(folder, "pilot", key, [o], lambda: pilot_bakes(o, pilot_seated(), size, target))
	o.data.attributes.remove(o.data.attributes["finish"])
	surface = baked["finish"].astype(np.int64)
	where = baked["where"].astype(np.float64)
	covered = (surface > 0) & (surface <= len(names))
	texel = finish.texel_size(where, covered)
	occlusion = finish.soften(baked["occlusion"].astype(np.float64), where, covered, texel, sigma=1.5, reach=3)
	cavity = finish.soften(baked["cavity"].astype(np.float64), where, covered, texel, sigma=1.0, reach=2)
	palette = np.array([[0, 0, 0]] + [detailed.FINISHES[n] for n in names], float) / 255
	ids = np.where(covered, surface, 0)
	colour = palette[ids] * (0.4 + 0.6 * occlusion[..., None]) * (1 - spec["cavity"]["depth"] * (1 - cavity[..., None]))
	worn = np.isin(ids, [k for k, n in enumerate(names, 1) if n in spec["cloth"]["finishes"]])
	colour[worn] *= detailed.cloth(where[worn], spec["cloth"])[:, None]
	colour *= stitched(where, worn, texel)[..., None]
	rows, columns, *source = bordered([o], size, covered, finishes)
	print(f"pilot: {len(rows)} texels of UV islands too narrow for the bake take the face's paint they border")
	for sheet in (colour, ids, covered):
		sheet[rows, columns] = sheet[tuple(source)]
	colour, painted = finish.bleed(np.clip(colour, 0, 1), covered)
	colour[~painted] = palette[names.index("suit") + 1]
	target.image = packed((colour[::-1] * 255 + 0.5).astype(np.uint8), "pilot")
	shader = nodes["Principled BSDF"].inputs
	links.new(target.outputs["Color"], shader["Base Color"])
	nodes.remove(swatches)
	given = LAYOUT["panel"]["paint"]["surface"]
	sheen = np.array([[1, given["roughness"][n], given["metalness"].get(n, 0)] for n in ["suit"] + names], float)[ids]
	sheen, painted = finish.bleed(sheen, covered)
	sheen[~painted] = (1, given["roughness"]["suit"], 0)
	sheen = sheen[:: size // spec["surface"], :: size // spec["surface"]]
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = packed((sheen[::-1] * 255 + 0.5).astype(np.uint8), "pilot_surface")
	texture.image.colorspace_settings.name = "Non-Color"
	split = nodes.new("ShaderNodeSeparateColor")
	links.new(texture.outputs["Color"], split.inputs["Color"])
	links.new(split.outputs["Green"], shader["Roughness"])
	links.new(split.outputs["Blue"], shader["Metallic"])


# each cut panel's outline (cut(): its outer face's open edges, but where
# another panel of the same door goes on), as segments in the model frame:
# the seams the paint draws round the closed doors; and the node each was
# laid in (node()), whose name keys its panels' tones (finish.named())
SEAMS = []
SEAM_NAMES = []


def seamed(name):
	# The seams the cuts laid since the last call: the door `name`'s
	# (called where each door's panels are cut, before any other node is laid:
	# the nose brace's strip is cut before the brace it hangs from)
	SEAM_NAMES.extend([name] * (len(SEAMS) - len(SEAM_NAMES)))


def rims():
	# The seam round each closed door, which the paint draws as a panel line,
	# as segments in the model frame: the cut panels' outlines, the probe's
	# door's (its curve), and the forward door's rim with the skin, the
	# fuselage's open edges within a quarter inch of it (wells()); and the
	# door each seam closes
	if len(SEAM_NAMES) != len(SEAMS):
		raise SystemExit(f"panels: {len(SEAMS) - len(SEAM_NAMES)} of the doors' seams cut with no door named (seamed())")
	out, names = list(SEAMS), list(SEAM_NAMES)
	curve, _ = CURVES["probe_door"]
	out += [(np.array(a), np.array(b)) for a, b in zip(curve, curve[1:] + curve[:1])]
	names += ["probe_door"] * len(curve)
	tree = built(["probe_door_forward"])
	mesh, hinge = NODES["fuselage"].data, HINGES["fuselage"]
	count = {}
	for polygon in mesh.polygons:
		for k in polygon.edge_keys:
			count[k] = count.get(k, 0) + 1
	for (a, b), n in count.items():
		if n != 1:
			continue
		p, q = mesh.vertices[a].co + hinge, mesh.vertices[b].co + hinge
		hit = tree.find_nearest((p + q) / 2)
		if hit[0] is not None and hit[3] < 0.25 * INCH:
			out.append((np.array(p), np.array(q)))
			names.append("probe_door_forward")
	return out, names


# Each side's hinged surfaces after the fixed panel they are cut from (wing(),
# fin()), the wing's outer panel among them for its fold: a seam two surfaces
# share is drawn by the one first here (hinges())
HINGED = [("wing_inner", ("flap_leading_inner", "flap_leading_outer", "flap_trailing", "aileron", "wing_outer")), ("fin", ("rudder",))]


def hinges():
	# The seam round each hinged surface (HINGED), which the paint draws as a
	# panel line, as segments in the model frame, and the surface each
	# closes: the surface's edges between a face lying on the panel it was
	# cut from or on a surface after it (the cut's wall or an end, its middle
	# within a hundredth of an inch of it) and a face in the open
	# (finish.bordering()). A surface lies flush against its panel, with no
	# gap for the bake to darken, so the paint alone draws its edge, as a
	# closed door's (rims())
	out, names = [], []
	for fixed, surfaces in HINGED:
		for side in ("left", "right"):
			family = [f"{fixed}_{side}"] + [f"{s}_{side}" for s in surfaces]
			trees = {n: built([n]) for n in family}
			for k, name in enumerate(family[1:], 1):
				data, hinge = NODES[name].data, HINGES[name]
				drawn = {family[0], *family[k + 1:]}
				lying = []
				for polygon in data.polygons:
					centre = polygon.center + hinge
					on = set()
					for n in family:
						if n != name:
							hit = trees[n].find_nearest(centre)
							if hit[0] is not None and hit[3] < 0.01 * INCH:
								on.add(n)
					lying.append(1 if on & drawn else -1 if on else 0)
				edges = finish.bordering([list(p.vertices) for p in data.polygons], lying)
				if not edges:
					raise SystemExit(f"panels: {name} lies against none of {', '.join(sorted(drawn))}: no seam drawn round it (hinges())")
				# laid out on its corners in stations as check.py lays it out
				# from the exported triangles (finish.settled()), so the panels'
				# tones run and join it alike in both
				source = lambda v: [ORIGIN["station"] - v.x / INCH, ORIGIN["waterline"] + v.z / INCH, -v.y / INCH]
				corners = [source(v.co + hinge) for v in data.vertices]
				laid, _ = finish.settled([[corners[a], corners[b]] for a, b in edges])
				out += [(np.array(at(*a)), np.array(at(*b))) for a, b in laid]
				names += [name] * len(laid)
	return out, names


def covering(gap, seam, texel, half):
	# The share of each texel a panel line covers (panels()), by its centre's
	# distance from the nearest traced line or ring (gap) and from the nearest
	# door's seam (seam), its width on the jet (texel) and half the line's
	# width, all in metres: the share of its width within half the line's
	# width of the line. A seam runs along an island's edge, the door's on one
	# side and the skin's on the other, where the edge texel's centre lies
	# anywhere up to a texel inside it: by area, a line narrower than a texel
	# shaded the shallow ones and left the deep ones bare, and the seam broke
	# into dots (27-44% of each door's outline no darker than beside it). So
	# each texel near a seam takes at least the share a line gives the texel it
	# crosses, its width over the texel's, whole to half a texel in and fading
	# out by a texel and a half: cut off at one texel, a seam at a slant to the
	# atlas's rows drew as a stair, its darkness across it swinging by a
	# quarter along its length; faded, by a twentieth, as dark on the whole
	near = np.minimum(gap, seam)
	share = np.clip((np.minimum(near + texel / 2, half) - np.maximum(near - texel / 2, -half)) / texel, 0, 1)
	return np.maximum(share, np.clip(1.5 - seam / texel, 0, 1) * np.minimum(1.0, 2 * half / texel))


def panel_lines():
	# Every panel line laid on the skin as built, and the seam round each
	# closed door and hinged surface, as segments (a, b) in Blender's axes
	# (metres): the lines cast by hand (layout.panels lines, mirrored), those
	# marked in the photos (layout.panels cast: verify/lines.py), the doors'
	# outlines (a door lies flush in its opening: cut()) and the hinged
	# surfaces' (hinges())
	skin = built([n for n, o in NODES.items() if o.type == "MESH"])
	segments, keys = [], []
	given = given_lines()
	for k, line in enumerate(given):
		corners = on_parts(skin, [at(*c) for c in line], k)
		segments += [(np.array(a), np.array(b)) for a, b in zip(corners, corners[1:])]
		keys += [k] * (len(corners) - 1)
	seams, doors = rims()
	if not seams:
		raise SystemExit("panels: no door's outline found on the skin")
	hinged, surfaces = hinges()
	seams, doors = seams + hinged, doors + surfaces
	print("panels: seams round " + ", ".join(f"{n} ({doors.count(n)})" for n in sorted(set(doors))))
	# each segment's key, the line it was given as (given_lines()), and each
	# door's or surface's seam its name's (finish.named()): the panels' tones
	# draw each line's step by its key (weathering()), which check.py works
	# out again from the facts, the doors and the surfaces
	return segments, seams, keys + [finish.named(n) for n in doors]


def given_lines():
	# The panel lines layout.panels gives, in the order their keys count:
	# those cast by hand, the mirrored ones on the left (as given) and on the
	# right, then those marked in the photos (cast, verify/lines.py), the
	# mirror images of those the jet carries on both sides, and the joints
	p = LAYOUT["panels"]
	mirrored = p.get("mirrored", [])
	cast = p.get("cast", [])
	return (p.get("lines", []) + mirrored + [[(s, w, -b) for s, w, b in line] for line in mirrored]
		+ [c["points"] for c in cast] + [[(s, w, -b) for s, w, b in c["points"]] for c in cast if c.get("mirror")] + p.get("joints", []))


def strengths():
	# How dark each of given_lines()'s lines is drawn, of the lines' own
	# shade: 1, or a line's own `strength` where the photos show it fainter
	# (the raised edge of a plate laid on the skin, not a gap)
	p = LAYOUT["panels"]
	cast = [(c.get("strength", 1.0), c.get("mirror")) for c in p.get("cast", [])]
	return ([1.0] * (len(p.get("lines", [])) + 2 * len(p.get("mirrored", [])))
		+ [s for s, _ in cast] + [s for s, mirror in cast if mirror] + [1.0] * len(p.get("joints", [])))


def panels(points, texel, lines=None, seen=0.0):
	# The panel lines' shading at the atlas's covered texels (layout.panels):
	# 1 where none runs, darker by the share of each texel (texel, its width
	# on the jet) a line covers, the given ones and the rings fading out as far
	# as the photos' own detail is laid there (seen, grained()). Each texel's place on the jet (points,
	# Blender's axes, metres) is measured against the lines: rings round the
	# fuselage at a station, and polylines given on the skin. A texel wholly
	# on or off a line by its centre broke lines narrower than two texels into
	# dots
	p = LAYOUT["panels"]
	half = p["width"] * INCH / 2
	reach = half + texel.max() / 2
	order = np.argsort(points[:, 0])
	xs = points[order, 0]
	gap = np.full(len(points), np.inf)

	def between_x(lo, hi):
		return order[np.searchsorted(xs, lo): np.searchsorted(xs, hi)]

	for station in p.get("rings", []):
		x = at(station, ORIGIN["waterline"], 0).x
		pick = between_x(x - reach, x + reach)
		gap[pick] = np.minimum(gap[pick], np.abs(points[pick, 0] - x))
	segments, seams, keys = lines or panel_lines()
	seam = np.full(len(points), np.inf)
	cells = finish.Cells(points, INCH)
	# the given lines apart by how dark they are drawn (strengths()), the
	# rings with the whole ones
	own, gaps = strengths(), {1.0: gap}
	given = [(segment, gaps.setdefault(own[key], np.full(len(points), np.inf)), reach) for segment, key in zip(segments, keys)]
	for (a, b), into, near in given + [(segment, seam, 1.5 * texel.max()) for segment in seams]:
		pick = cells.near(a, b, near)
		if not len(pick):
			continue
		q = points[pick]
		d = b - a
		t = np.clip(((q - a) @ d) / max(d @ d, 1e-12), 0, 1)
		into[pick] = np.minimum(into[pick], np.linalg.norm(q - (a + t[:, None] * d), axis=1))
	none = np.full(len(points), np.inf)
	drawn = covering(none, seam, texel, half)
	traced = np.max([strength * covering(apart, none, texel, half) for strength, apart in gaps.items()], axis=0)
	return 1 - (1 - p["shade"]) * np.maximum(drawn, traced * (1 - seen))


def slotted(points, texel, normals):
	# the slot along each LEX's root (layout.lex slot), cut through the LEX
	# (lex()), painted dark down to what shows through it from above: inside
	# its outline in plan (and a little past it), below its rim, every texel
	# not facing down (normals): its cut walls, the splitter's sides, and the
	# texels facing up an inch or more under the rim, the inlet's top and the
	# splitter's in the cavity under the LEX. All reach down only to that
	# floor, the highest texel facing up in each half-inch cell along and
	# across the slot, and no deeper under the rim than the slot's floor
	# reaches, nor its walls than theirs: never into the inlet's duct under it,
	# which lies inside the outline too, nor onto the inlet's lip ahead of its
	# top, too steep to be a floor and in full view from the front. Whether
	# each texel is one of the slot's own
	order = np.argsort(points[:, 0])
	xs = points[order, 0]

	def between_x(lo, hi):
		return order[np.searchsorted(xs, lo): np.searchsorted(xs, hi)]

	slot = LAYOUT["lex"]["slot"]
	half, near = slot["width"] / 2 * INCH, 0.3 * INCH
	facing = normals[:, 2] > 0.3
	steep = normals[:, 2] > -0.3   # upright or facing up, not down
	reach = half + near + texel.max() / 2
	wall = np.zeros(len(points), bool)
	for sign in (1, -1):
		a, b = (np.array(at(f, w, bl * sign)) for f, w, bl in (slot["front"], slot["aft"]))
		pick = between_x(min(a[0], b[0]) - reach, max(a[0], b[0]) + reach)
		q = points[pick]
		d = (b - a)[:2]
		t = np.clip(((q[:, :2] - a[:2]) @ d) / max(d @ d, 1e-12), 0, 1)
		rim = a[2] + t * (b[2] - a[2]) + 0.2 * INCH
		plan = np.linalg.norm(q[:, :2] - (a[:2] + t[:, None] * d), axis=1)
		# the floor in cells half an inch along the slot and half an inch
		# across it, as the skin under it slopes across as well as along
		length = float(np.linalg.norm(d))
		steps = int(length / (0.5 * INCH))
		step = np.minimum((t * length / (0.5 * INCH)).astype(int), steps)
		across = (q[:, :2] - (a[:2] + t[:, None] * d)) @ (np.array([-d[1], d[0]]) / length)
		cells = int(math.ceil(2 * (half + near) / (0.5 * INCH)))
		column = np.clip(((across + half + near) / (0.5 * INCH)).astype(int), 0, cells - 1)
		under = (rim - q[:, 2]) / INCH
		seen = (plan < half) & (q[:, 2] < rim - INCH) & facing[pick] & (under < slot["floor"])
		floor = np.full((steps + 1, cells), -np.inf)
		np.maximum.at(floor, (step[seen], column[seen]), q[seen, 2])
		if not np.isfinite(floor).any():
			raise SystemExit("layout.lex slot: nothing under the slot to see through it")
		# a cell nothing faces up in takes its row's nearest, a row with none
		# its nearest rows'
		for row in floor:
			known = np.isfinite(row)
			if known.any():
				row[:] = np.interp(np.arange(cells), np.flatnonzero(known), row[known])
		rows = np.isfinite(floor[:, 0])
		for c in range(cells):
			floor[:, c] = np.interp(np.arange(steps + 1), np.flatnonzero(rows), floor[rows, c])
		deep = (q[:, 2] < rim) & (q[:, 2] > floor[step, column] - INCH)
		wall[pick] |= deep & (plan < half + near) & ((facing[pick] & (q[:, 2] < rim - INCH)) | (~facing[pick] & steep[pick] & (under < slot["walls"])))
	return wall


def on_parts(tree, corners, k, step=0.5, far=1.0):
	# A panel line, cast onto the skin as some photos saw it, laid on the skin
	# as built now: every half inch along it moved to the nearest surface. A
	# point further than `far` inches off means the skin has moved since the
	# line was cast: cast it again
	out = []
	for a, b in zip(corners, corners[1:]):
		# a whole number of steps less a hair: a segment exactly so many
		# steps long took one more, every head a step short
		n = max(1, math.ceil((b - a).length / (step * INCH) - 1e-6))
		out += [a.lerp(b, i / n) for i in range(n)]
	out.append(corners[-1])
	laid = []
	for q in out:
		hit, _, _, gap = tree.find_nearest(q)
		if gap > far * INCH:
			raise SystemExit(f"panel line {k}: a point {gap / INCH:.1f} in off the skin; cast the line again (layout.panels)")
		laid.append(hit)
	return laid


STENCIL = 40   # pixels per inch the stencils are drawn at before they are laid on the atlas
# the atlases' JPEG quality: a fastener's head, 0.28 in on a 0.35 in texel,
# darkens its texel 6-17%, and at 90 the JPEG kept 2-5% of an 8-12% dot,
# so none of the traced heads showed (the user, 2026-11-24: 98, the paint's
# atlas 3.4 to about 5.7 MB)
QUALITY = 98
# the stencils' density on the first packing, raised (bakes()) until their
# coarsest texel is within STENCIL_TEXEL
STENCIL_DENSITY = 1.5   # the stencils' skin's texels per inch, against the rest's, packing first
STENCIL_TEXEL = 0.1   # inches: the stencils' coarsest texel the atlas is packed to, inside layout.stencils' 0.15
PIPE_DENSITY = 0.05   # the tailpipes' texels per inch against the rest's: they draw the burner's sheet and no texel of the atlas
STENCIL_MARGIN = 1.5    # inches round each stencil its own island reaches


def stencil_frames():
	# Each stencil (layout.stencils) on each side as (spec, centre, across, up,
	# normal): flat in the plane touching the built skin at its middle, its
	# lettering reading forward on the right and aft on the left. The ray from
	# the section's centre leans 33 deg off the side wall's normal there: a
	# plane square to it left the warning box's top and bottom 2-2.5 in off
	# the skin, and they went undrawn
	p = LAYOUT["stencils"]
	tree = built(["fuselage"])
	out = []
	for key, spec in p.items():
		if not isinstance(spec, dict):
			continue
		for side in (-1, 1):
			station, waterline = spec["at"]
			theta = surface_angle(station, waterline, side)
			centre, normal, _, _ = tree.find_nearest(on_skin(station, theta))
			normal = normal.normalized()
			if normal.dot(on_skin(station, theta, 1.0) - centre) < 0:
				normal = -normal
			up = (UP - normal * UP.dot(normal)).normalized()
			out.append((spec, centre, up.cross(normal), up, normal))
	return out


def stencil_islands(parts, frames, density=STENCIL_DENSITY):
	# The skin under each stencil (frames: stencil_frames()) on its own UV
	# island, `density` times as dense as smart_project left the rest
	# and laid flat in the stencil's plane, before the islands are packed: at
	# the atlas's own texel (about 6 mm) lettering half an inch high read as
	# speckle. A face joins a stencil's island with a corner within
	# STENCIL_MARGIN of it, facing its
	# way and within 2 in of its plane: the LEX's root, lying under the warning
	# box's margin, took the same place on the island and the bake wrote it
	# over the box's corner
	area, mapped = 0.0, 0.0
	for o in parts:
		uv = o.data.uv_layers.active.data
		for f in o.data.polygons:
			q = [uv[i].uv for i in f.loop_indices]
			mapped += abs(sum(a.x * b.y - b.x * a.y for a, b in zip(q, q[1:] + q[:1]))) / 2
			area += f.area
	scale = math.sqrt(mapped / area) * density   # UV units per metre on the islands
	faces = []
	for k, (spec, centre, across, up, normal) in enumerate(frames):
		reach = [(s / 2 + STENCIL_MARGIN) * INCH for s in spec["size"]]
		joined = 0
		for o in parts:
			mesh, world = o.data, o.matrix_world
			turn = world.to_3x3()
			corners = [world @ v.co - centre for v in mesh.vertices]
			inside = [abs(c.dot(normal)) < 3 * INCH and abs(c.dot(across)) < reach[0] and abs(c.dot(up)) < reach[1] for c in corners]
			uv = mesh.uv_layers.active.data
			for f in mesh.polygons:
				if not any(inside[i] for i in f.vertices) or (turn @ f.normal).normalized().dot(normal) < 0.5 or abs((world @ f.center - centre).dot(normal)) > 2 * INCH:
					continue
				joined += 1
				faces.append((o, f.index))
				for i in f.loop_indices:
					c = corners[mesh.loops[i].vertex_index]
					uv[i].uv = (2.0 + k + c.dot(across) * scale, 2.0 + c.dot(up) * scale)
		if not joined:
			raise SystemExit(f"stencil {k}: no skin facing it within its margin (layout.stencils)")
	return faces


def stencil_texel(faces):
	# The coarsest texel, in inches, over the given (object, face) pairs:
	# each face's size on the jet over its size on the atlas
	coarsest = 0.0
	for o, index in faces:
		f = o.data.polygons[index]
		q = [o.data.uv_layers.active.data[i].uv for i in f.loop_indices]
		mapped = abs(sum(a.x * b.y - b.x * a.y for a, b in zip(q, q[1:] + q[:1]))) / 2
		if mapped > 0:
			coarsest = max(coarsest, math.sqrt(f.area / mapped) / ATLAS / INCH)
	return coarsest


def coarsened(parts):
	# The tailpipes' walls (liners()), which draw a sheet of their own
	# (sheeted()), on islands PIPE_DENSITY as dense as the rest, each island
	# wholly there scaled about its middle before the atlas is packed
	for o in parts:
		if o.name != "fuselage":
			continue
		pipes = lined(o.data)
		bm = bmesh.new()
		bm.from_mesh(o.data)
		bm.faces.ensure_lookup_table()
		layer = bm.loops.layers.uv.active
		parent = list(range(len(bm.faces)))

		def find(i):
			while parent[i] != i:
				parent[i] = parent[parent[i]]
				i = parent[i]
			return i

		# an island: faces joined across edges whose ends carry the same UVs on both
		for e in bm.edges:
			if len(e.link_faces) != 2:
				continue
			f, g = e.link_faces
			ends = [[l[layer].uv.copy() for l in face.loops if l.vert in e.verts] for face in (f, g)]
			if all(any((a - b).length < 1e-7 for b in ends[1]) for a in ends[0]):
				parent[find(f.index)] = find(g.index)
		islands = {}
		for f in bm.faces:
			islands.setdefault(find(f.index), []).append(f)
		for faces in islands.values():
			if not all(f.material_index in pipes for f in faces):
				continue
			loops = [l for f in faces for l in f.loops]
			middle = sum((l[layer].uv for l in loops), Vector((0.0, 0.0))) / len(loops)
			for l in loops:
				l[layer].uv = middle + (l[layer].uv - middle) * PIPE_DENSITY
		bm.to_mesh(o.data)
		bm.free()


def sharpened(parts):
	# Each closing part's islands (closes(): a door, the speedbrake) scaled
	# about their middles until a texel on them is no longer across than
	# along, before the atlas is packed: smart_project lays an island on one
	# plane square to its faces' mean, so a part curving away from that plane
	# came out foreshortened (a forward nose door, wrapping round its bay's
	# side, 1.0 in a texel across its centreline edge against 0.7 along it),
	# and its seam, drawn on the edge texel, read no darker than the door an
	# inch away, which lay in the same texel. Each island takes the stretch
	# most of its area shows (the 90th part by area, up to twice)
	for o in parts:
		if not closes(o.name):
			continue
		bm = bmesh.new()
		bm.from_mesh(o.data)
		bm.faces.ensure_lookup_table()
		layer = bm.loops.layers.uv.active
		parent = list(range(len(bm.faces)))

		def find(i):
			while parent[i] != i:
				parent[i] = parent[parent[i]]
				i = parent[i]
			return i

		for e in bm.edges:
			if len(e.link_faces) != 2:
				continue
			f, g = e.link_faces
			ends = [[l[layer].uv.copy() for l in face.loops if l.vert in e.verts] for face in (f, g)]
			if all(any((a - b).length < 1e-7 for b in ends[1]) for a in ends[0]):
				parent[find(f.index)] = find(g.index)
		islands = {}
		for f in bm.faces:
			islands.setdefault(find(f.index), []).append(f)
		for faces in islands.values():
			stretch, weight = [], []
			for f in faces:
				loops = f.loops
				for k in range(1, len(loops) - 1):
					a, b, c = loops[0], loops[k], loops[k + 1]
					edges = np.array([b.vert.co - a.vert.co, c.vert.co - a.vert.co]).T
					steps = np.array([b[layer].uv - a[layer].uv, c[layer].uv - a[layer].uv]).T
					if abs(np.linalg.det(steps)) < 1e-14:
						continue
					sides = np.linalg.svd(edges @ np.linalg.inv(steps), compute_uv=False)
					if sides[1] <= 0:
						continue
					stretch.append(sides[0] / sides[1])
					weight.append(np.linalg.norm(np.cross(edges[:, 0], edges[:, 1])))
			if not stretch:
				continue
			order = np.argsort(stretch)
			share = np.cumsum(np.array(weight)[order]) / sum(weight)
			scale = min(2.0, max(1.0, float(np.array(stretch)[order][np.searchsorted(share, 0.9)])))
			if scale > 1.0:
				loops = [l for f in faces for l in f.loops]
				middle = sum((l[layer].uv for l in loops), Vector((0.0, 0.0))) / len(loops)
				for l in loops:
					l[layer].uv = middle + (l[layer].uv - middle) * scale
		bm.to_mesh(o.data)
		bm.free()


def flattened(mesh, triangles):
	# A face's corners laid flat, triangle by triangle (its loop triangles,
	# the split the export writes), each opened about the edge it shares with
	# one already laid: {loop: (x, y)} in metres. Projected onto one plane, a
	# twisted quad folded into a bow tie whose two halves lay over each other
	point = lambda loop: mesh.vertices[mesh.loops[loop].vertex_index].co
	a, b, c = triangles[0]
	along = (point(b) - point(a)).normalized()
	normal = (point(b) - point(a)).cross(point(c) - point(a)).normalized()
	across = normal.cross(along)
	flat = {a: (0.0, 0.0), b: ((point(b) - point(a)).length, 0.0), c: ((point(c) - point(a)).dot(along), (point(c) - point(a)).dot(across))}
	laid = [triangles[0]]
	waiting = list(triangles[1:])
	while waiting:
		for triangle in waiting:
			known = [l for l in triangle if l in flat]
			if len(known) < 2:
				continue
			p, q = known[:2]
			r = next(l for l in triangle if l not in (p, q))
			if r in flat:
				waiting.remove(triangle)
				break
			# the side the laid triangle on this edge lies on (else the laid corners' middle)
			other = next((l for t in laid if p in t and q in t for l in t if l not in (p, q)), None)
			P, Q = (Vector((*flat[l], 0.0)) for l in (p, q))
			O = Vector((*flat[other], 0.0)) if other is not None else sum((Vector((*v, 0.0)) for v in flat.values()), Vector()) / len(flat)
			edge = Q - P
			length = edge.length
			d1, d2 = (point(r) - point(p)).length, (point(r) - point(q)).length
			x = (d1 * d1 - d2 * d2 + length * length) / (2 * length)
			y = math.sqrt(max(d1 * d1 - x * x, 0.0))
			unit = edge / length
			side = Vector((-unit.y, unit.x, 0.0))
			if side.dot(O - P) > 0:
				side = -side
			R = P + unit * x + side * y
			flat[r] = (R.x, R.y)
			laid.append(triangle)
			waiting.remove(triangle)
			break
		else:
			break
	return flat


def unfolded(parts, size=BAKED * 2, strip=None):
	# Faces lying over others on the islands (a curved surface turning back
	# past the plane smart_project laid it on, a sliver, or a twisted quad's
	# two halves) each get an island of their own, laid flat at the islands'
	# density: the bake wrote one over the other, 225 texels in all, most in
	# the cockpit tub and the LEXes (check.py paint.overlap). Faces are seen
	# as the export splits them (loop triangles), and only on the islands in
	# the unit square: the stencils' lie outside it until packed. Run again
	# on the packed atlas at its own size, it catches what packing's scaling
	# brought onto a texel's centre, and lays those faces into `strip`, a
	# shelf of the atlas the packed islands leave free, packing nothing again
	area, mapped = 0.0, 0.0
	for o in parts:
		uv = o.data.uv_layers.active.data
		for f in o.data.polygons:
			q = [uv[i].uv for i in f.loop_indices]
			mapped += abs(sum(a.x * b.y - b.x * a.y for a, b in zip(q, q[1:] + q[:1]))) / 2
			area += f.area
	scale = math.sqrt(mapped / area)
	placed = 0
	for o in parts:
		mesh = o.data
		uv = mesh.uv_layers.active.data
		mesh.calc_loop_triangles()
		split = {}
		owners, corners = [], []
		for lt in mesh.loop_triangles:
			split.setdefault(lt.polygon_index, []).append(tuple(lt.loops))
			owners.append(lt.polygon_index)
			corners.append([tuple(uv[l].uv) for l in lt.loops])
		if not corners:
			continue
		points = np.array(corners) * size
		owners = np.array(owners)
		lo = np.floor(points.min(1) - 0.5).astype(int)
		span = np.ceil(points.max(1) - 0.5).astype(int) - lo + 1
		cross = lambda a, b: a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
		whole = cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
		hits = []
		for s in np.unique(span.max(1)):
			pick = np.where((span.max(1) == s) & (np.abs(whole) > 1e-12))[0]
			grid = np.stack(np.meshgrid(np.arange(s), np.arange(s), indexing="ij"), -1).reshape(-1, 2)
			for chunk in np.array_split(pick, max(1, len(pick) * s * s // 2000000 + 1)):
				q = lo[chunk, None, :] + grid[None] + 0.5
				a, b, c = (points[chunk, k, None, :] for k in range(3))
				w0, w1 = cross(b - q, c - q) / whole[chunk, None], cross(c - q, a - q) / whole[chunk, None]
				inside = (w0 > 1e-6) & (w1 > 1e-6) & (1 - w0 - w1 > 1e-6) & (q[..., 0] >= 0) & (q[..., 0] < size) & (q[..., 1] >= 0) & (q[..., 1] < size)
				which = np.broadcast_to(owners[chunk, None], inside.shape)[inside]
				x, y = q[..., 0][inside].astype(int), q[..., 1][inside].astype(int)
				hits.append(np.stack([which, y, x], 1))
		hits = np.concatenate(hits) if hits else np.zeros((0, 3), int)
		key = hits[:, 1].astype(np.int64) * size + hits[:, 2]
		_, inverse, counts = np.unique(key, return_inverse=True, return_counts=True)
		folded = set(np.unique(hits[counts[inverse] >= 2, 0]).tolist())
		# and folds too thin to cover a sample: two triangles sharing an edge
		# on an island with their third corners on the same side of it (a
		# sliver at FS 436-440 lay over its neighbour between the samples, and
		# the packed atlas put a texel's centre on it)
		sides = {}
		for k, tri in enumerate(corners):
			for i in range(3):
				e0, e1, w = tri[i], tri[(i + 1) % 3], tri[(i + 2) % 3]
				edge = tuple(sorted((tuple(round(c, 7) for c in e0), tuple(round(c, 7) for c in e1))))
				(x0, y0), (x1, y1) = edge
				side = (x1 - x0) * (w[1] - y0) - (y1 - y0) * (w[0] - x0)
				sides.setdefault(edge, []).append((owners[k], side))
		for pair in sides.values():
			if len(pair) == 2 and pair[0][1] * pair[1][1] > 0:
				folded |= {int(pair[0][0]), int(pair[1][0])}
		# a sliver smaller than a tenth of a texel square holds no texel's
		# sample wherever it lies, and its corners a hair apart can read as a
		# fold wherever it is laid: it needs no island
		tiny = (0.1 / (size * scale)) ** 2
		folded = {i for i in folded if mesh.polygons[i].area >= tiny}
		if strip is not None and folded:
			print(f"  {o.name}: {sorted(folded)[:12]}")
		for index in folded:
			flat = flattened(mesh, split[index])
			if len(flat) < len(mesh.polygons[index].loop_indices):
				raise SystemExit(f"{o.name}: face {index}'s triangles do not join edge to edge")
			if strip is None:
				for loop, (x, y) in flat.items():
					uv[loop].uv = (-2.0 - placed * 0.01 + x * scale, 2.0 + y * scale)
			else:
				points = {loop: (x * scale, y * scale) for loop, (x, y) in flat.items()}
				xs, ys = [q[0] for q in points.values()], [q[1] for q in points.values()]
				width, height = max(xs) - min(xs), max(ys) - min(ys)
				gap, room = 3 / ATLAS, strip["right"] - strip["left"]
				if width > room - 2 * gap:
					points = {loop: (y, -x) for loop, (x, y) in points.items()}
					xs, ys = [q[0] for q in points.values()], [q[1] for q in points.values()]
					width, height = max(xs) - min(xs), max(ys) - min(ys)
				if width > room - 2 * gap:
					# a face longer than the strip is wide (fin_root's cap, hidden in
					# the fin): laid at a lower density, scaled to fit
					fit = (room - 2 * gap) / width
					points = {loop: (x * fit, y * fit) for loop, (x, y) in points.items()}
					xs, ys = [q[0] for q in points.values()], [q[1] for q in points.values()]
					width, height = max(xs) - min(xs), max(ys) - min(ys)
				if strip["x"] + width > room - gap:
					strip["x"], strip["y"], strip["row"] = 0.0, strip["y"] + strip["row"] + gap, 0.0
				if strip["y"] + height + 2 * gap > 1.0:
					raise SystemExit("the atlas's free strip is full")
				left, bottom = strip["left"] + gap + strip["x"] - min(xs), gap + strip["y"] - min(ys)
				for loop, (x, y) in points.items():
					uv[loop].uv = (left + x, bottom + y)
				strip["x"] += width + gap
				strip["row"] = max(strip["row"], height)
			placed += 1
	print(f"unfolded {placed} faces onto islands of their own")
	return placed


def stencils(points, texel, frames):
	# The stencils' tint at the atlas's covered texels, (N, 3) (layout.stencils;
	# points, their places on the jet): the ink's ratio to the paint by the share
	# of each texel's own width on the jet (texel) it covers. Sampled at its
	# centre, lettering finer than a texel read as speckle
	from PIL import Image, ImageFilter
	tint, inked = np.ones((len(points), 3), np.float32), np.asarray(LAYOUT["stencils"]["ink"], np.float32)
	images = {}
	for spec, centre, across, up, normal in frames:
		if not len(points):
			break
		reach = 0.5 * math.hypot(*spec["size"]) * INCH + 1.5 * INCH
		if (points.max(0) < np.array(centre) - reach).any() or (points.min(0) > np.array(centre) + reach).any():
			continue
		d = points - np.array(centre)
		off = d @ np.array(normal)
		u = d @ np.array(across) / (spec["size"][0] * INCH) + 0.5
		v = 0.5 - d @ np.array(up) / (spec["size"][1] * INCH)
		pick = (np.abs(off) < 1.5 * INCH) & (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
		if not pick.any():
			continue
		# blurred to half the texels' width there, then read between pixels
		sigma = 0.5 * float(np.median(texel[pick])) / INCH * STENCIL
		key = (id(spec), round(sigma, 2))
		if key not in images:
			drawn = finish.traced(spec["outlines"], spec["words"], lambda p: p, STENCIL, margin=0.0)
			images[key] = np.asarray(Image.fromarray((drawn * 255).round().astype(np.uint8)).filter(ImageFilter.GaussianBlur(sigma)), float) / 255
		image = images[key]
		h, w = image.shape
		x, y = np.clip(u[pick] * w - 0.5, 0, w - 1), np.clip(v[pick] * h - 0.5, 0, h - 1)
		x0, y0 = np.minimum(x.astype(int), w - 2), np.minimum(y.astype(int), h - 2)
		fx, fy = x - x0, y - y0
		value = (image[y0, x0] * (1 - fx) * (1 - fy) + image[y0, x0 + 1] * fx * (1 - fy)
			+ image[y0 + 1, x0] * (1 - fx) * fy + image[y0 + 1, x0 + 1] * fx * fy)
		tint[pick] = 1 + (inked - 1) * value[:, None]
	return tint


def weathering(points, normals, lines):
	# The light weathering every skin is laid over at the atlas's covered
	# texels (layout.weathering, finish.weathering(); points, their places on
	# the jet, normals their skin's): the panels' tones stepping across every
	# panel line and door seam (lines, panel_lines(); finish.tones()), a fine
	# mottle, grime under the aft fuselage and the exhaust's staining near
	# the nozzles, a factor a texel
	wear = LAYOUT["weathering"]
	segments, seams, keys = lines
	inches = (points / INCH).astype(np.float32)
	walls = np.array([(a / INCH, b / INCH) for a, b in segments + seams])
	joins = finish.joined(walls, keys)
	tone = finish.tones(inches, normals, walls, joins, wear["tone"], wear["reach"])
	tone *= finish.grimed(inches, walls, wear["seams"])   # and the dirt lodged along each
	print(f"weathering: the panels' tones step across {len(set(joins.tolist()))} lines and seams")
	up = normals[:, 2]
	stained = stains(points, wear)
	values = np.empty(len(inches))
	# a million texels at a time: the noise's octaves over every texel at
	# once took 1.2 GB on top of the composite, and the painted build ran out
	# of memory
	for start in range(0, len(inches), 1000000):
		part = slice(start, start + 1000000)
		chunk = inches[part].astype(np.float64)
		values[part] = finish.weathering(chunk, ORIGIN["station"] - chunk[:, 0], up[part], tone[part], wear, stained[part])
	return values


def stains(points, wear):
	# Where the grime and the exhaust's staining may lie (finish.weathering()
	# stained): 1 but on the flying surfaces (layout.weathering clean), which
	# the photos show clean; each texel aft of where either starts judged by
	# the part its place (points, Blender's axes, metres) lies on, within a
	# fiftieth of an inch
	out = np.ones(len(points))
	clean = [n for n, o in NODES.items() if o.type == "MESH" and n.startswith(tuple(wear["clean"]))]
	if not clean:
		raise SystemExit(f"weathering: no part named as layout.weathering clean gives ({', '.join(wear['clean'])})")
	start = min(wear["grime"]["from"], wear["exhaust"]["from"])
	aft = np.flatnonzero(ORIGIN["station"] - points[:, 0] / INCH > start)
	tree = built(clean)
	for i in aft:
		hit = tree.find_nearest(Vector(points[i]))
		if hit[0] is not None and hit[3] < 0.02 * INCH:
			out[i] = 0.0
	print(f"weathering: {int((out == 0).sum())} texels on the flying surfaces kept clean of the grime and staining")
	return out


MARKING = 20   # pixels per inch the markings are drawn at before they are laid on the atlas


def marking_image(spec, aft=False):
	# A marking's ink (H, W) 0..1 and its size (length, height) in inches,
	# drawn from MIL-STD-2161C's figures (finish.py); `aft`: the marking's
	# left as read is aft (the right side's), which way its letters lean
	kind = spec["kind"]
	if kind == "insignia":
		ink = finish.insignia(spec["size"], MARKING)
	elif kind == "letters":
		ink = finish.block_text(spec["text"], spec["size"], MARKING)
	elif kind == "hook":
		ink = finish.hook_tee(MARKING, spec["bar"], spec["stem"], spec.get("arrow", False))
	elif kind == "placard":
		ink = finish.placard(spec["lines"], spec["box"], MARKING)
	elif kind == "walkway":
		ink = finish.walkway(spec["box"], spec["line"], spec["spacing"], MARKING, spec.get("falling", True))
	elif kind == "word":
		ink = finish.word(spec["text"], spec["size"], MARKING, spec.get("lean", 0.0) * (1 if aft else -1))
	elif kind == "number":
		ink = finish.number(spec["text"], spec["size"], MARKING)
	elif kind == "star":
		ink = finish.star(spec["size"], MARKING, spec.get("line"))
	else:
		raise SystemExit(f"layout.markings: no marking of kind {kind}")
	return ink, (ink.shape[1] / MARKING, ink.shape[0] / MARKING)


def marking_frames():
	# Each marking (layout.markings) at each of its places as (spec, place,
	# centre, across, up, normal): flat in the plane touching the built skin
	# at its middle, cast onto the skin from the face it is painted on
	# (right, left, top or bottom) at its two coordinates in that face's plane
	# ([FS, WL] on a side, [FS, BL] on the top and bottom). Its up is the
	# jet's up on a side and forward on the top and bottom, turned by its
	# "turn" (degrees, anticlockwise seen from outside), and across is up
	# crossed with the normal: seen from outside, its lettering reads left to
	# right on every face
	p = LAYOUT.get("markings", {})
	if not p:
		return []
	tree = built([n for n, o in NODES.items() if o.type == "MESH" and n not in STORE_PARTS + PADS])
	out = []
	for key, spec in p.items():
		if not isinstance(spec, dict) or "places" not in spec:
			continue
		for place in spec["places"]:
			face, (a, b) = place["face"], place["at"]
			if face in ("right", "left"):
				side = 1 if face == "right" else -1
				# `from`, the buttline it is cast from: between the fins, onto one's inner face
				start, reference = at(a, b, place.get("from", side * 400)), UP
			elif face in ("top", "bottom"):
				start, reference = at(a, 400 if face == "top" else -200, b), FORWARD
			else:
				raise SystemExit(f"layout.markings {key}: no face {face}")
			aim = PORT * side if face in ("right", "left") else at(a, ORIGIN["waterline"], b) - start
			centre, normal, _, _ = tree.ray_cast(start, aim.normalized())
			if centre is None:
				raise SystemExit(f"layout.markings {key}: no skin at {place}")
			normal = normal.normalized()
			if normal.dot(aim) > 0:
				normal = -normal
			up = (reference - normal * reference.dot(normal)).normalized()
			turn = math.radians(place.get("turn", 0.0))
			across = up.cross(normal)
			up, across = up * math.cos(turn) - across * math.sin(turn), across * math.cos(turn) + up * math.sin(turn)
			out.append((spec, place, centre, across, up, normal))
	return out


def traced(place, centre, across, up):
	# The ink of a marking traced on the skin itself, its corners as [FS, WL]
	# ([FS, BL] on the top and bottom), and its box's size, on the plane at its
	# middle: each corner is the point of that plane at its station and
	# waterline, or buttline
	flat = place["face"] in ("top", "bottom")
	A = np.array([[across.dot(-FORWARD), up.dot(-FORWARD)], [across.dot(-PORT if flat else UP), up.dot(-PORT if flat else UP)]])
	middle = np.array([ORIGIN["station"] - centre.x / INCH, -centre.y / INCH if flat else ORIGIN["waterline"] + centre.z / INCH])
	ink = finish.traced(place["outlines"], place.get("words", []), lambda p: np.linalg.solve(A, (p - middle).T).T, MARKING)
	return ink, (ink.shape[1] / MARKING, ink.shape[0] / MARKING)


def marking_inks():
	# Every marking drawn, once for all the sheet's bands: (spec, place, centre,
	# across, up, normal, ink, size) of each
	images, out = {}, []
	for spec, place, centre, across, up, normal in marking_frames():
		aft = across.dot(FORWARD) > 0   # reading left to right runs forward: the left is aft
		if spec["kind"] == "traced":
			ink, size = traced(place, centre, across, up)
		else:
			key = (id(spec), aft)
			if key not in images:
				images[key] = marking_image(spec, aft)
			ink, size = images[key]
		out.append((spec, place, centre, across, up, normal, ink, size))
	return out


def markings(colour, points, texel, normals, inks, done):
	# The markings laid on the paint at a band of the sheet's texels
	# (layout.markings; points, their places on the jet; normals, their skin's):
	# each texel by the share of it the ink covers, the drawing averaged over
	# the texel's own width (texel), its colour turned to the paint's times the
	# marking's ink ratio (its colour against the paint round it, measured in
	# the photos) or, for one painted a colour of its own, to that colour. Of a
	# marking's places those that found skin are added to `done`
	from PIL import Image, ImageFilter
	if not len(points):
		return
	cells = finish.Cells(points, 6 * INCH)
	for k, (spec, place, centre, across, up, normal, ink, (length, height)) in enumerate(inks):
		# the texels in reach of the marking's box alone
		reach = 0.5 * math.hypot(length, height) * INCH
		box = [0.5 * (abs(across[i]) * length + abs(up[i]) * height) * INCH for i in range(3)]
		near = cells.near(np.array(centre) - box, np.array(centre) + box, spec.get("depth", 1.5) * INCH)
		if not len(near):
			continue
		d = points[near] - np.array(centre)
		off = d @ np.array(normal)
		u = d @ np.array(across) / (length * INCH) + 0.5
		v = 0.5 - d @ np.array(up) / (height * INCH)
		if place.get("mirror"):
			u = 1 - u
		# on the skin it is painted on, never on what stands edge on or faces
		# the other way within its depth
		inside = (np.abs(off) < spec.get("depth", 1.5) * INCH) & (u >= 0) & (u < 1) & (v >= 0) & (v < 1) & (True if normals is None else normals[near] @ np.array(normal) > 0.2)
		pick = near[inside]
		u, v = u[inside], v[inside]
		if not len(pick):
			continue
		done.add(k)
		sigma = 0.5 * float(np.median(texel[pick])) / INCH * MARKING
		blurred = np.asarray(Image.fromarray((ink * 255).round().astype(np.uint8)).filter(ImageFilter.GaussianBlur(sigma)), np.float32) / 255
		h, w = blurred.shape
		alpha = finish.between(blurred, v * h - 0.5, u * w - 0.5, 1)[:, None]
		under = colour[pick]
		over = np.asarray(spec["colour"], np.float32) / 255 if "colour" in spec else under * np.asarray(spec["ink"], np.float32)
		colour[pick] = under * (1 - alpha) + over * alpha


def banded_fins(colour, points, normals):
	# The squadron's band across each fin's outer face (layout.markings band),
	# between two waterlines over the fin's whole chord and the fairing on it
	p = LAYOUT["markings"].get("band")
	if not p:
		return
	station, waterline, buttline = ORIGIN["station"] - points[:, 0] / INCH, ORIGIN["waterline"] + points[:, 2] / INCH, -points[:, 1] / INCH
	low, high = p["waterlines"]
	on = (waterline > low) & (waterline < high) & (station > p["stations"][0]) & (station < p["stations"][1]) & (np.abs(buttline) > p["outboard"]) & (-normals[:, 1] * np.sign(buttline) > 0.2)
	colour[on] = np.asarray(p["colour"], np.float32) / 255


def fastener_centres(skin):
	# Every fastener's head on the skin (layout.fasteners), model frame
	# (N, 3): each row's heads at its pitch along it, each laid on the skin
	# as built (on_parts()), and the single heads
	p = LAYOUT.get("fasteners", {})
	out = []
	for k, row in enumerate(p.get("rows", [])):
		corners = [at(*c) for c in row["points"]]
		length = sum((b - a).length for a, b in zip(corners, corners[1:]))
		count = max(1, int(round(length / (row["pitch"] * INCH))))
		laid = on_parts(skin, corners, f"fasteners {k}", step=length / INCH / count)
		out += laid
	for k, point in enumerate(p.get("points", [])):
		out += on_parts(skin, [at(*point)], f"fastener {k}")
	moved = 0
	painted = built([n for n, o in NODES.items() if o.type == "MESH" and n not in STORE_PARTS + PADS and any(m.name in ("paint", "team") for m in o.data.materials)])
	for i, v in enumerate(out):
		seen = outermost(painted, v)
		moved += (seen - v).length > 0.05 * INCH
		out[i] = seen
	print(f"fasteners: {len(out)} heads, {moved} moved out onto the skin seen from outside")
	return np.array([tuple(v) for v in out]) if out else np.zeros((0, 3))


def outermost(tree, point, reach=1.0):
	# The skin seen from outside over a point laid on its nearest surface:
	# cast in from 2 in out along that surface's normal, the first surface met
	# if within `reach` in of it. Along the canopy's sill the nearest was the
	# fuselage under the canopy's frame, 0.6 in in, and the heads drawn there
	# never showed
	hit, normal, _, _ = tree.find_nearest(point)
	if hit is None:
		return point
	start = hit + normal * (2.0 * INCH)
	seen = tree.ray_cast(start, -normal, 2.5 * INCH)[0]
	if seen is None or (seen - hit).length > reach * INCH:
		return hit
	return seen


def fasteners(points, texel, on=None, heads=None):
	# The fasteners' shading at an atlas's covered texels (layout.fasteners;
	# points, their places on the jet): 1 where none is, darker by the share
	# of each texel (texel, its width on the jet) a head's disc covers, read
	# by its centre's distance from the head; with `on` (node names), the
	# heads lying on those parts alone (the stores' atlas: the wingtip rails,
	# always fitted, carry rows the photos found)
	p = LAYOUT.get("fasteners", {})
	if not p:
		return np.ones(len(points))
	if heads is None:
		heads = fastener_centres(built([n for n, o in NODES.items() if o.type == "MESH" and n not in STORE_PARTS + PADS]))
	if on is not None:
		own = built(on)
		heads = np.array([h for h in heads if own.find_nearest(Vector(h))[3] < 0.05 * INCH]).reshape(-1, 3)
	radius = p["diameter"] / 2 * INCH
	reach = radius + texel.max()
	cells = finish.Cells(points, INCH)
	gap = np.full(len(points), np.inf)
	for head in heads:
		pick = cells.near(head, head, reach)
		if len(pick):
			gap[pick] = np.minimum(gap[pick], np.linalg.norm(points[pick] - head, axis=1))
	# the share of a texel a disc of the head's radius covers, by its
	# centre's distance from the head: whole inside, linear across a texel
	share = np.clip((radius - gap) / texel + 0.5, 0, 1) * np.minimum(1.0, (2 * radius / texel) ** 2)
	return 1 - (1 - p["shade"]) * share


# The F/A-18C's own stores (claude/plans/air-fa18c.md #9 and the contract's
# Stores): the wing pylons, racks, rails and launchers, the cheek launchers,
# the centreline pylon and the tanks, each its own node hidden until the
# loadout shows it (a "show" joint on the "stores" drive, which the engine
# answers part by part), but the wingtip rails, always fitted. Every place
# is the photos' (layout.stores), every size the sources' (stores). A part
# under the wing hangs rigid from a bend joint at its pylon's root, as the
# real store does, and the tip rail from one under the outer panel, folding
# with it. Where each part carries its missile goes in the points file's
# hardpoints (ROUNDS).
STORE_PARTS = []   # every hidden store part's node
PADS = []   # the BRU-32s' sway brace pads, hidden with their racks
FRAMES = {}   # each store part's axis frame for its paint (finish.py)
ROUNDS = {}   # station number to {part: the round it carries: mount, forward, up}
RACKS = {}   # a pylon's number to where its BRU-32 hangs a store: its top at the rack's middle, forward, up
MISSILES = json.loads((HERE.parent / "missiles" / "facts.json").read_text())
SHOW = [[0, 0], [1, 1]]


def fwb(p, side):
	# a [FS, WL, BL] the layout gives on the right, on `side`
	return at(p[0], p[1], abs(p[2]) * side)


def interp(knots, x):
	# piecewise linear through [(x, y)], held at the ends
	if x <= knots[0][0]:
		return knots[0][1]
	for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
		if x <= x1:
			return y0 + (y1 - y0) * (x - x0) / ((x1 - x0) or 1)
	return knots[-1][1]


def square(forward, up):
	# forward, and up made square to it
	f = forward.normalized()
	return f, (up - f * up.dot(f)).normalized()


def rounded_ring(centre, f, u, width, height, rounding=1.0, n=4, groove=None):
	# A rounded rectangle across f: `height` inches along u, `width` across
	# both, its corners rounded by `rounding` of the smaller half. groove:
	# (height, depth) inches, a channel sunk into its -u face (the face a
	# launcher's round hangs on), kept inside that face's flat
	s = f.cross(u)
	hw, hh = max(width, 0.05) * INCH / 2, max(height, 0.05) * INCH / 2
	r = min(hw, hh) * rounding
	ring = []
	for cx, cy, start in ((hw - r, hh - r, 0), (-(hw - r), hh - r, 90), (-(hw - r), -(hh - r), 180), (hw - r, -(hh - r), 270)):
		for k in range(n + 1):
			a = math.radians(start + 90 * k / n)
			ring.append(centre + s * (cx + r * math.cos(a)) + u * (cy + r * math.sin(a)))
		if groove and start == 180:
			half = min(groove[0] * INCH / 2, hw - r - 0.05 * INCH)
			depth = min(groove[1] * INCH, hh)
			for x, y in ((-half, 0.0), (-half, depth), (half, depth), (half, 0.0)):
				ring.append(centre + s * x + u * (y - hh))
	return ring


def round_ring(centre, f, u, radius, sides=24):
	s = f.cross(u)
	r = max(radius, 0.03) * INCH
	return [centre + (u * math.cos(2 * math.pi * i / sides) + s * math.sin(2 * math.pi * i / sides)) * r for i in range(sides)]


def store(name, mesh, parent=None, hinge=None, shown=False, frame=None):
	# a store part: its node, hidden by its show joint unless always fitted;
	# frame (nose, tail and up, the part's own axis) places its paint, of its
	# kind (store_kind(): its name's first word, read alone, made the wingtip
	# LAU-7s plain rails, painted the mottled grey where the photos show them
	# dark and even)
	node(name, parent=parent, hinge=hinge, mesh=mesh, paint="stores")
	if frame:
		nose, tail, up = frame
		FRAMES[name] = {"name": name, "kind": store_kind(name), "nose": list(nose), "axis": list((tail - nose).normalized()), "up": list(up.normalized())}
	if not shown:
		JOINTS[name] = {"motion": "show", "drive": "stores", "keys": SHOW}
		STORE_PARTS.append(name)


def tank_mesh(nose, tail):
	# The 330-gallon tank: a body of revolution on the photos' profile
	# (layout.stores.tank), stretched to the length nose to tail
	profile = STORES["tank"]["profile"]
	axis = tail - nose
	scale = axis.length / INCH / profile[-1][0]
	f, u = square(-axis, UP)
	knots = sorted({s for s, _ in profile} | {float(s) for s in range(0, int(profile[-1][0]) + 1, 5)})
	return loft([round_ring(nose + axis.normalized() * (s * scale * INCH), f, u, interp(profile, s)) for s in knots])


def tank_top(station):
	# The wing tank's top at a station (the photos' tank, layout.stores.tank:
	# its axis from nose to tail, its profile stretched to that length)
	tank = STORES["tank"]
	nose, tail = Vector(tank["nose"]), Vector(tank["tail"])
	k = (station - nose.x) / (tail.x - nose.x)
	profile = tank["profile"]
	return nose.y + k * (tail.y - nose.y) + interp(profile, k * profile[-1][0])


def seated_bottom(bottom):
	# The inboard pylon's bottom (the outboard's moved to its own nose, never
	# traced) brought down onto its tank, which the photos trace within half
	# an inch and which hangs against it: on the tank's top from behind the
	# pylon's nose (which the photos place) to the tank's crest, then easing
	# back to the pylon's own line at its tail as the tank's tail cone falls
	# away from it
	stations = [s for s, _ in bottom[1:]]
	crest = max(stations, key=tank_top)
	drop = interp(bottom, crest) - tank_top(crest)
	last = bottom[-1][0]
	out = [bottom[0]]
	for s, w in bottom[1:]:
		out.append((s, tank_top(s) - 0.05 if s <= crest else w - drop * (last - s) / (last - crest)))
	return out


def wing_low(side, station, buttline):
	# the wing's lower surface's waterline at a station and buttline, None
	# off its chord
	surface = SURFACES[f"wing_{side_name(side)}"]
	leading, chord, _ = surface.station(abs(buttline))
	x = (station - (ORIGIN["station"] - leading.x / INCH)) / chord
	if not 0.0 <= x <= 1.0:
		return None
	return surface.point(abs(buttline), x, -1).z / INCH + ORIGIN["waterline"]


def pylon_half(plan, front, back, width, station, waterline):
	# Half a wing pylon's width at a station and waterline (layout.stores.pylon
	# plan): its nose a blunt edge opening in straight lines to the flat sides
	# at an upright seam; above the shelf a round leading edge; behind an
	# upright crease narrowing in straight lines to a blunt trailing edge
	full = width / 2
	lead = interp([(w, s) for s, w in front], waterline)
	knee, seam, shelf = plan["knee"], plan["seam"], plan["shelf"]
	edge = plan["edge"] / 2
	edge += (full - edge) * ease((lead - knee) / (seam - knee))
	wedge = full if station >= seam or lead >= seam else edge + (full - edge) * min(1.0, max(0.0, (station - lead) / (seam - lead)))
	bow = full * math.sqrt(1 - (1 - min(1.0, max(0.0, (station - lead) / plan["round"]))) ** 2)
	above = ease((waterline - interp(front, seam)) / (interp(front, shelf) - interp(front, seam)))
	out = wedge + (bow - wedge) * above
	trail = interp(sorted((w, s) for s, w in back), waterline)
	if station > plan["crease"]:
		out = min(out, full - (full - plan["trail"] / 2) * min(1.0, (station - plan["crease"]) / (trail - plan["crease"])))
	return out


def pylon_mesh(side, nose, tail, front, back, bottom, width, plan, top=None):
	# A pylon from its nose to its tail ([FS, WL, BL], the BL line between
	# them): its leading edge (front, [FS, WL]) up from the nose, its trailing
	# edge (back, the same) down to the tail, its bottom along `bottom`, its
	# top 1.5 in inside the wing (or `top(FS)`), its width from pylon_half()
	start, end = nose[0], tail[0]
	stations = [start + d for d in (0.1, 0.5)] + [s for s, _ in front[1:]] + [plan["seam"], plan["crease"]]
	stations += list(range(int(front[-1][0]) + 8, int(plan["crease"]) - 4, 8)) + [s for s, _ in back if s < end - 0.3] + [end]
	drops = (0.0, 0.1, 0.25, 0.5, 0.9, 1.4, 2.0, 2.8, 4.0, 6.0, 9.0)
	corner = 0.3
	rings = []
	for s in sorted(set(stations)):
		bl = nose[2] + (tail[2] - nose[2]) * (s - start) / (end - start)
		low = interp(bottom, s)
		roof = top(s) if top else wing_low(side, s, bl)
		high = roof + 1.5 if roof is not None else 200.0
		if s <= front[-1][0]:
			high = min(high, interp(front, s))
		if s >= back[0][0]:
			high = min(high, interp(back, s))
		tall = max(high - low, 0.1)
		r = min(corner, 0.25 * tall)
		k = min(1.0, (tall - r) / (drops[-1] + 1.0))
		heights = [high - d * k for d in drops] + [low + r]
		profile = [(w, pylon_half(plan, front, back, width, s, w)) for w in heights]
		foot = profile[-1][1]
		profile += [(low + r * (1 - math.sin(a)), foot - r * (1 - math.cos(a))) for a in (math.pi / 6, math.pi / 3, math.pi / 2)]
		rings.append([at(s, w, (bl + h) * side) for w, h in profile] + [at(s, w, (bl - h) * side) for w, h in reversed(profile)])
	return outward(loft(rings))


def box_pylon(front, back, bottom, width, corner, top, taper, round_=0.0):
	# A boxed pylon on the centreline (the SUU-62): its leading edge along
	# `front` ([FS, WL] pairs, its lower end to its root), narrow and rounded,
	# its sides closing to it in straight lines over `taper` inches from the
	# edge's middle station; behind that flat sides at their full width to an
	# upright aft face at `back`, its sections' corners rounded by `corner`;
	# its bottom flat at `bottom` WL, rising into the aft face round a corner
	# of radius `round_`; its top 1.5 in inside `top(FS)`
	line = sorted(front)
	start = line[0][0]
	lead = (line[0][0] + line[-1][0]) / 2
	stations = [start + 0.15, start + 0.6] + [lead + taper * k / 4 for k in range(5)] + [line[-1][0] + d for d in (0.0, 0.5)]
	stations += list(range(int(line[-1][0]) + 6, int(back - round_) - 1, 6))
	stations += [back - round_ * math.sin(math.pi / 2 * k / 6) for k in range(7)] if round_ else [back]
	stations = sorted(set(stations))
	rings = []
	for s in stations:
		low = max(bottom, interp(line, s)) if s <= line[-1][0] else bottom
		if round_ and s > back - round_:
			# the bottom's rise round the aft corner
			low += round_ - math.sqrt(max(0.0, round_ * round_ - (s - (back - round_)) ** 2))
		high = top(s) + 1.5
		edge = min(1.0, max(0.15, (s - lead) / taper))
		rings.append(rounded_ring(at(s, (low + high) / 2, 0.0), FORWARD, UP, width * edge, max(high - low, 0.1), rounding=corner + (1 - corner) * (1 - edge)))
	return loft(rings)


def box_mesh(front, f, u, length, width, height, fairing, tail=4.0, tip=0.3, anchor=0.0, close=0.7, ogive=False, groove=None, rounding=0.45, faces=None, power=None):
	# A launcher or rack: a box `length` aft from its front, its corners
	# rounded by `rounding` of its smaller half, its forward fairing growing
	# from `tip` of its section (or [width, height] tips) over `fairing`
	# inches, its aft end closing to
	# `close` over `tail`, straight, or with ogive a rounded cone, the
	# sections rounding toward round as they shrink, and with `power` p
	# closing as (1 - v)^p over it (the photos' fine cone to a point, the
	# last ring a hundredth of the section); its sections shrink
	# toward its middle, or with anchor 1 toward its +u face, that face's line
	# straight (a LAU-115 under its pylon), with -1 toward its -u face (a
	# launcher's face its round slides along); groove, a channel along its
	# -u face (rounded_ring), fading out where the ends shrink. faces: its
	# +u and -u faces closing to the tip each over its own run ([plus, minus]
	# inches) and the tip standing `at` of its height up from the -u face
	# ({"runs": [plus, minus], "at": share}); the width still over `fairing`
	stations = {0.0, 0.5, 1.5} | {fairing * k / 6 for k in range(7)} | {float(t) for t in range(int(fairing) + 6, int(length - tail), 12)} | {length - tail, length}
	if faces:
		stations |= {run * k / 6 for run in faces["runs"] for k in range(7)}
	if ogive:
		stations |= {length - tail * k / 6 for k in range(7)}
	if power:
		stations |= {length - tail * k / 16 for k in range(17)}
	rings = []
	tips = tip if isinstance(tip, (list, tuple)) else (tip, tip)
	for t in sorted(stations):
		grow = [a + (1 - a) * math.sin(min(t / fairing, 1.0) * math.pi / 2) if fairing else 1.0 for a in tips]
		v = max(0.0, (t - (length - tail)) / tail) if tail else 0.0
		if power:
			shrink = max(0.01, close + (1 - close) * (1 - min(v, 1.0)) ** power)
		else:
			shrink = close + (1 - close) * math.cos(v * math.pi / 2) if ogive else 1.0 - (1 - close) * v
		kw, kh = grow[0] * shrink, grow[1] * shrink
		lift = u * (anchor * (height - height * kh) / 2 * INCH)
		if faces:
			# the -u face's line and the +u face's, as shares of the height up
			# from the -u face, each easing from the tip's over its own run
			ease = [math.sin(min(t / run, 1.0) * math.pi / 2) if run else 1.0 for run in faces["runs"]]
			low = (faces["at"] - tips[1] / 2) * (1 - ease[1])
			high = faces["at"] + tips[1] / 2 + (1 - faces["at"] - tips[1] / 2) * ease[0]
			kh = (high - low) * shrink
			lift = u * (((high + low) / 2 - 0.5) * height * INCH)
		k = min(kw, kh)
		channel = (groove[0] * kw, groove[1] * min(1.0, max(0.0, (k - 0.85) / 0.15))) if groove else None
		rings.append(rounded_ring(front - f * (t * INCH) + lift, f, u, width * kw, height * kh, rounding=rounding + ((0.95 - rounding) * (1 - k) if ogive else 0.0), groove=channel))
	return loft(rings)


def rail_fittings(fittings, front, f, u, half, deep):
	# What stands in a wingtip rail's channel and at its ends
	# (layout.stores.rails tip fittings), each a block: [inches aft of the
	# rail's front], [inches above its axis, as standing] and [inches in from
	# its outboard face], negative standing off it. The rail's face is `half`
	# inches out from its axis, away from u, and its channel `deep`
	over = f.cross(u)
	over = over if over.z > 0 else -over
	pieces = []
	for (s0, s1), (h0, h1), (d0, d1) in fittings:
		bevel = min(0.25, (s1 - s0) / 4, (h1 - h0) / 4, abs(d1 - d0) / 2)
		def ring(d, inset):
			return [front - f * (s * INCH) + over * (h * INCH) - u * ((half - d) * INCH) for s, h in ((s0 + inset, h0 + inset), (s1 - inset, h0 + inset), (s1 - inset, h1 - inset), (s0 + inset, h1 - inset))]
		pieces.append(outward(loft([ring(d1, 0.0), ring(d0 + bevel, 0.0), ring(d0, bevel)])))
	return pieces


def casing(side, stations, waterlines, buttlines, keep="low", ends=0.3, chamfer=2.0):
	# A box at a wingtip along the jet's axis: stations [FS] front and back,
	# waterlines low and high, buttlines inboard and outboard (on the right;
	# mirrored on `side`), its fore and aft ends chamfered down to `ends` of
	# its height over up to `chamfer` inches, keeping the edge on the `keep`
	# side (low or high) whole
	(s0, s1), (w0, w1), (b0, b1) = stations, waterlines, buttlines
	inward = Vector((0, side, 0))
	t = min(chamfer, (s1 - s0) / 4)
	rings = []
	for station, k in ((s0, ends), (s0 + t, 1.0), (s1 - t, 1.0), (s1, ends)):
		low, high = (w0, w0 + (w1 - w0) * k) if keep == "low" else (w1 - (w1 - w0) * k, w1)
		rings.append(rounded_ring(at(station, (low + high) / 2, side * (b0 + b1) / 2), FORWARD, inward, high - low, b1 - b0, rounding=0.25))
	return loft(rings)


def missile_mount(kind):
	# where a missile's own points file puts its mount: inches aft of its
	# nose, on top of its body
	layout, facts = MISSILES["layout"][kind], MISSILES[kind]
	return value(layout["mount"]), value(facts["diameter"]) / 2


def round_at(nose, f, up, kind):
	# a round on its part: the missile's mount, where its forward and its
	# lug side (up) point, in the engine's frame
	station, radius = missile_mount(kind)
	f, up = square(f, up)
	mount = nose - f * (station * INCH) + up * (radius * INCH)
	return {"kind": kind, "mount": exported(mount), "forward": exported(f), "up": exported(up)}


def hooks(nose, f, u):
	# The LAU-116's hooks, the store a cheek round hangs from: one on each
	# hanger of the round (layout.stores.lau116 hooks), the hanger's
	# footprint, up the round's up (u) from the hanger's top into the
	# nacelle's skin, 0.1 in past it, clear of the stowed main wheel under it;
	# the forward one where the photos put it, ahead of the round's forward
	# hanger, standing on the round's body there (hooks forward)
	lau = STORES["lau116"]
	r, skin = lau["round"], built(["fuselage"])
	pieces = []
	fittings = {p["name"]: p for p in value(MISSILES["layout"]["aim120c"]["fittings"])}
	for name in lau["hooks"]["hangers"]:
		p = fittings[name]
		if "section" in p:
			(a, b), half, low = p["stations"], max(abs(x) for x, _ in p["section"]), max(y for _, y in p["section"])
		else:
			(a, b), half, low = p["box"][0], p["box"][1][1], p["box"][2][1]
		if name == lau["hooks"]["hangers"][0] and "forward" in lau["hooks"]:
			# the photos' station along the round from its nose, on its body
			along = (lau["hooks"]["forward"]["station"] - (ORIGIN["station"] - nose.x / INCH)) / f.x
			a, b, low = along - (b - a) / 2, along + (b - a) / 2, missile_mount("aim120c")[1]
		middle = (a + b) / 2
		start = nose - f * (middle * INCH) + u * (low * INCH)
		hit = skin.ray_cast(start, u)[0]
		if hit is None:
			raise SystemExit(f"no nacelle skin over the LAU-116's {name} hook")
		high = low + (hit - start).length / INCH + 0.1
		centre = lambda s: nose - f * (s * INCH) + u * ((low + high) / 2 * INCH)
		pieces.append(loft([rounded_ring(centre(s), f, u, 2 * half, high - low, rounding=min(1.0, r / half)) for s in (a, b)]))
	return merge([outward(piece) for piece in pieces])


def pressed(bottom, radius, top):
	# How far a sway brace pad slides down its screw onto a round store hung
	# under the rack: the pad's bottom edge from corner to corner [(across,
	# down)], inches across from the store's axis and down from the rack's
	# top; the store's radius and its top's depth there. The least distance,
	# along the bottom edge, from the pad straight down to the store's
	# surface, so the pad touches it without entering it; 0 where no part of
	# the pad stands over the store
	slides = []
	for (x0, d0), (x1, d1) in zip(bottom, bottom[1:]):
		for k in range(41):
			x, d = x0 + (x1 - x0) * k / 40, d0 + (d1 - d0) * k / 40
			if abs(x) < radius:
				slides.append(top + radius - math.sqrt(radius * radius - x * x) - d)
	return max(0.0, min(slides)) if slides else 0.0


def ejector(station, side, middle, top, f, u, bottom, drop=0.0):
	# A pylon's BRU-32 (layout.stores.ejector) below the pylon: its
	# body's lower part, its hooks, its two pairs of sway brace arms, an
	# ejector foot under each, and the four pads, each its own node sliding
	# down its screw onto the store the drive braces.<station> names by its
	# diameter (metres). middle: the rack's middle's station; top: its top
	# there (a point on the pylon's line); f, u: the rack's forward and up;
	# bottom(station): how deep the pylon's bottom lies under the rack's top
	# there, inches; drop: how far its arms and their pads stand lowered from
	# the drawing's, inches. A body the pylon hides whole is left out with its
	# hooks (the SUU-62's). Returns the fixed parts' mesh and the pads, each
	# (name, mesh, hinge, frame, keys)
	spec, bru = STORES["ejector"], FACTS["stores"]["bru32"]
	s = f.cross(u)
	point = lambda along, across, down: top + f * (along * INCH) + s * (across * INCH) - u * (down * INCH)
	pieces = []
	# the body's lower part, from 0.3 in inside the pylon's bottom to its
	# own, its lower edges rounding up into its ends
	half, ends, body = value(bru["length"]) / 2, spec["body"]["ends"], spec["body"]
	rings, inside = [], body["bottom"] < bottom(middle)
	for along in [-half + ends * (1 - math.cos(math.pi / 2 * k / 4)) for k in range(5)] + [-half + ends + (2 * half - 2 * ends) * k / 12 for k in range(1, 12)] + [half - ends * (1 - math.cos(math.pi / 2 * k / 4)) for k in range(4, -1, -1)]:
		high = bottom(middle - along) - 0.3
		rise = ends * (1 - math.sqrt(max(0.0, 1 - ((abs(along) - (half - ends)) / ends) ** 2))) if abs(along) > half - ends else 0.0
		low = max(high + 0.05, body["bottom"] - rise)
		rings.append(rounded_ring(point(along, 0.0, (high + low) / 2), f, u, body["width"], low - high, rounding=0.3))
	if not inside:
		pieces.append(outward(loft(rings)))
	# the hooks' jaws under it, the 14 in pair inside the 30 in
	hooks = spec["hooks"]
	for spacing, length in [] if inside else zip(value(bru["hooks"]), (hooks["short"], hooks["long"])):
		for end in (-1, 1):
			along = end * spacing / 2
			high = body["bottom"] - 0.2
			pieces.append(outward(loft([rounded_ring(point(along + a, 0.0, (high + hooks["bottom"]) / 2), f, u, hooks["width"], hooks["bottom"] - high, rounding=0.3) for a in (-length / 2, length / 2)])))
	arms, pads, feet = spec["arms"], spec["pads"], spec["feet"]
	arms = dict(arms, top=arms["top"] + drop, bottom=arms["bottom"] + drop)
	pads = dict(pads, top=pads["top"] + drop, **{edge: [pads[edge][0], pads[edge][1] + drop] for edge in ("inner", "outer")})
	parts = []
	for end, letters in ((1, "ab"), (-1, "cd")):
		along = end * value(bru["braces"]) / 2
		# the arms across the rack, their top up to the pylon's bottom over
		# their length where that stands higher than the drawing's
		high = min([arms["top"]] + [bottom(middle - along - a) - 0.02 for a in (-arms["length"] / 2, 0.0, arms["length"] / 2)])
		reach_ = value(bru["width"]) / 2
		pieces.append(outward(loft([rounded_ring(point(along + a, 0.0, (high + arms["bottom"]) / 2), f, u, 2 * reach_, arms["bottom"] - high, rounding=0.15) for a in (-arms["length"] / 2, arms["length"] / 2)])))
		# the ejector foot under them
		pieces.append(outward(cylinder(point(along, 0.0, arms["bottom"] - 0.1), point(along, 0.0, feet["bottom"]), feet["diameter"] / 2, sides=16)))
		# a pad under each arm's end, outboard (a, c) and inboard (b, d): a
		# round cup, its face sloping down outboard from its inner corner to
		# its outer, a vertex on each, a neck up from its back to its screw,
		# and the screw up through the arm
		for letter, outboard in zip(letters, (True, False)):
			sign = side if outboard else -side
			inner, outer = point(along, sign * pads["inner"][0], pads["inner"][1]), point(along, sign * pads["outer"][0], pads["outer"][1])
			across, face = (outer - inner).normalized(), (inner + outer) / 2
			back = across.cross(f).normalized()
			back = back if back.dot(u) > 0 else -back
			radius = (outer - inner).length / INCH / 2
			ring = lambda centre, r: [centre + (across * math.cos(math.pi * i / 12) + f * math.sin(math.pi * i / 12)) * (r * INCH) for i in range(24)]
			lip = face + back * (pads["lip"] * INCH)
			middle_ = (pads["inner"][0] + pads["outer"][0]) / 2
			stem = point(along, sign * middle_, pads["top"])
			cup = outward(loft([ring(face, radius), ring(lip, radius)]))
			neck = outward(cylinder(lip, stem, pads["neck"][0] / 2, pads["neck"][1] / 2, sides=16))
			screw = outward(cylinder(stem, point(along, sign * middle_, pads["top"] - pads["screw"][1]), pads["screw"][0] / 2, sides=12))
			keys = [[0, 0]] + [[round(d * INCH, 4), round(pressed([tuple(pads["inner"]), tuple(pads["outer"])], d / 2, feet["bottom"]) * INCH, 5)]
				for d in range(spec["diameters"][0], spec["diameters"][1] + 1)]
			parts.append((f"brace_{station}{letter}", merge([cup, neck, screw]), stem, (point(along + radius, 0.0, pads["top"]), point(along - radius, 0.0, pads["top"]), u), keys))
	RACKS[station] = {"top": point(0.0, 0.0, feet["bottom"]), "forward": f, "up": u}
	return merge(pieces), parts


def hung(name, mesh, braces, parent, top, f, u):
	# a BRU-32's node on its pylon's parent, its top's middle there, and its
	# pads on it, sliding down with their drive (ejector())
	store(name, mesh, parent=parent, hinge=top, frame=(top + f * (18 * INCH), top - f * (18 * INCH), u))
	for brace, piece, hinge, frame, keys in braces:
		store(brace, piece, parent=name, hinge=hinge, shown=True, frame=frame)
		joint(brace, -u, -u, -u, f"braces.{name[-1]}", keys, motion="slide")
		PADS.append(brace)


def stores():
	global STORES
	STORES = LAYOUT["stores"]
	lau7, lau127 = FACTS["stores"]["lau7"], FACTS["stores"]["lau127"]
	lau115 = FACTS["stores"]["lau115"]
	py, rails, rounds = STORES["pylon"], STORES["rails"], STORES["rounds"]
	for side in (-1, 1):
		name = side_name(side)
		bend = BENDING[name]
		surface = SURFACES[f"wing_{name}"]
		tip, outboard, inboard, cheek = (1, 2, 3, 4) if side < 0 else (9, 8, 7, 6)
		# The wingtip LAU-7, turned on its side with its round outboard of it,
		# riding the outer panel's bend and fold: a blunt cap forward (nose)
		# and a long fine cone aft to a point (taper), the photos' profiles,
		# the channel the round slides in along its outboard face
		# (layout.stores.rails.tip)
		front, aft = fwb(rails["tip"]["front"], side), fwb(rails["tip"]["aft"], side)
		f, u = square(front - aft, Vector((0, side, 0)))   # u away from the round: inboard
		flex_joint(f"flex_rail_{name}", bend, surface.point(surface.length, 0.5), parent=f"wing_{name}")
		nose, taper = rails["tip"]["nose"], rails["tip"]["taper"]
		rail = box_mesh(front, f, u, (front - aft).length / INCH, value(lau7["width"]), value(lau7["height"]), nose["run"],
			tail=rails["tip"]["cone"], tip=nose["tip"], close=taper["close"], ogive=True, power=taper["power"], groove=rails["tip"]["channel"])
		# the fairing joining it to the wingtip (layout.stores.rails.tip.adapter),
		# one smooth loft along the tip's chord: its section an S-curve from the
		# wingtip's surface at its edge up to the rail's top, and down to its
		# bottom, level where it meets the rail; the formation lights' housings
		# ridges of it, each between the step and the step less its thickness,
		# standing to its strip's outer edge and rim along the frame's outer
		# edge and falling to the curve beyond its ends over the run its 45 deg
		# ends fall; each end of the fairing drawn in to a knife edge along the
		# rail's inboard face (taper)
		adapter = rails["tip"]["adapter"]
		strips, housing = LAYOUT["strips"], adapter["housings"]
		wing = built([f"wing_outer_{name}", f"flap_leading_outer_{name}", f"aileron_{name}"])   # the tip's whole chord
		def along(station):
			# the rail's axis at a station: its buttline and waterline
			k = (station - rails["tip"]["front"][0]) / (rails["tip"]["aft"][0] - rails["tip"]["front"][0])
			return [rails["tip"]["front"][i] + k * (rails["tip"]["aft"][i] - rails["tip"]["front"][i]) for i in (1, 2)]
		surfaces = {}
		def edge(station, below):
			# the wingtip's surface just inboard of its edge, WL
			if (station, below) not in surfaces:
				start = fwb([station, 60.0 if below else 160.0, adapter["edge"] - 0.3], side)
				hit = wing.ray_cast(start, UP if below else -UP)[0]
				if hit is None:
					raise SystemExit(f"no wingtip surface at FS {station:.1f}")
				surfaces[station, below] = hit.z / INCH + ORIGIN["waterline"]
			return surfaces[station, below]
		def rounded(corners, k, radius):
			# corner k of a section's [WL, BL] corners rounded over `radius` in
			# (at most 0.4 of either side) on a quadratic curve through five points
			(a, b), (c, d), (e, f) = corners[k - 1], corners[k], corners[k + 1]
			r1 = min(radius, 0.4 * math.hypot(a - c, b - d)) / max(math.hypot(a - c, b - d), 1e-9)
			r2 = min(radius, 0.4 * math.hypot(e - c, f - d)) / max(math.hypot(e - c, f - d), 1e-9)
			p, q = (c + (a - c) * r1, d + (b - d) * r1), (c + (e - c) * r2, d + (f - d) * r2)
			arc = [((1 - t) ** 2 * p[0] + 2 * t * (1 - t) * c + t * t * q[0], (1 - t) ** 2 * p[1] + 2 * t * (1 - t) * d + t * t * q[1]) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
			return corners[:k] + arc + corners[k + 1:]

		def ridge(key, above):
			# a housing's ridge: at a station, its outer edge's waterline and the
			# share of its height it stands to (1 along the frame's outer edge,
			# falling to 0 at 45 deg beyond its ends, the knees rounded over
			# `round`), and its four stations: where it starts to rise, its full
			# height's ends, where it has fallen
			sign = 1 if above else -1
			(f0, w0, _), (f1, w1, _) = sorted(strips[key])
			start, end = f0 - housing["end"], f1 + housing["end"]
			edge_ = [w + sign * (strips["width"] / 2 + housing["rim"]) for w in (w0, w1)]
			line = lambda s: edge_[0] + (s - start) * (edge_[1] - edge_[0]) / (end - start)
			level = lambda s: along(s)[0] + sign * (value(lau7["width"]) / 2 - 0.15)
			fall = [abs(line(s) - level(s)) for s in (start, end)]
			def knees(x, k):
				# x clamped to 0..1 with each knee rounded over k (a quadratic)
				if x <= -k or x >= 1 + k:
					return min(1.0, max(0.0, x))
				if x < k:
					return (x + k) ** 2 / (4 * k)
				if x > 1 - k:
					return x - (x - 1 + k) ** 2 / (4 * k)
				return x
			def at(s):
				if s < start:
					share = knees((s - start + fall[0]) / fall[0], adapter["round"] / fall[0])
				elif s > end:
					share = knees((end + fall[1] - s) / fall[1], adapter["round"] / fall[1])
				else:
					near = fall[0] if s - start < end - s else fall[1]
					share = knees(1.0 + min(s - start, end - s) / near, adapter["round"] / near)
				return line(s), share
			return at, (start - fall[0], start, end, end + fall[1])
		ridges = {True: ridge("tip", True), False: ridge("undertip", False)}
		# the stations: the curve's evenly along the chord, just inside the
		# tip's edges, every quarter inch over each ridge with its own four, so
		# its rise and fall and their knees are smooth, and every half inch
		# over each end's taper
		first, last = adapter["chord"][0] + 0.3, adapter["chord"][1] - 0.3
		marks = {first, last} | {s for _, four in ridges.values() for s in four}
		others = [first + (last - first) * k / (2 * adapter["steps"]) for k in range(2 * adapter["steps"] + 1)]
		for _, four in ridges.values():
			others += np.arange(math.floor(four[0]) - 1.0, four[3] + 1.0, 0.25).tolist()
		others += np.arange(first, first + adapter["taper"] + 1.0, 0.5).tolist() + np.arange(last, last - adapter["taper"] - 1.0, -0.5).tolist()
		kept = sorted(marks)
		for s in sorted(others):
			if first < s < last and min(abs(s - k) for k in kept) > 0.15:
				kept.append(s)
				kept.sort()
		inner, outer = adapter["edge"] - 0.3, adapter["step"]   # the curve's inboard end, a ridge's outboard face
		rings = []
		for station in kept:
			wl, bl = along(station)
			face = bl - value(lau7["height"]) / 2 + 0.3   # 0.3 in inside the rail
			middle = (edge(station, False) + edge(station, True)) / 2
			# drawn in at the ends, never quite shut, so the end rings' faces
			# keep their area
			drawn = max(ease(min(station - first, last - station) / adapter["taper"]), 0.03)
			half = []
			for above in (True, False):
				sign = 1 if above else -1
				wing_, level = edge(station, not above), wl + sign * (value(lau7["width"]) / 2 - 0.15)
				# from the tip's surface down to the rail's level at the step, level
				# from there out to the rail
				curve = lambda b: wing_ + (level - wing_) * ease((b - inner) / (outer - inner))
				top, share = ridges[above][0](station)
				# along the curve to the ridge's inboard face, across its top (its
				# edges and middle), then from its outboard face's foot along the
				# curve to the rail
				buttlines = [inner + (outer - housing["thick"] - 0.02 - inner) * j / 6 for j in range(7)] + [outer - housing["thick"] * (1 - j / 2) for j in range(3)] + [outer + 0.02 + (face - outer - 0.02) * j / 4 for j in range(5)]
				corners = [(curve(b) + (share * (top - curve(b)) if i in (7, 8, 9) else 0.0), b) for i, b in enumerate(buttlines)]
				# drawn in at the ends toward a line from the tip's middle to the
				# rail's axis
				corners = [(c + drawn * (w - c), b) for (w, b), c in ((p, middle + (p[1] - inner) / (face - inner) * (wl - middle)) for p in corners)]
				half.append(corners)
			corners = half[0] + half[1][::-1]
			# each ridge's top edges and its outboard face's foot rounded, the
			# lower's first so the upper's indices hold
			n = len(corners)
			for k in (n - 8, n - 10, n - 11, 10, 9, 7):
				corners = rounded(corners, k, adapter["round"])
			rings.append([fwb([station, w, b], side) for w, b in corners])
		fairing = outward(loft(rings))
		rail = merge([rail] + rail_fittings(rails["tip"]["fittings"], front, f, u, value(lau7["height"]) / 2, rails["tip"]["channel"][1]))
		store(f"rail_{tip}", merge([rail, fairing]), parent=f"flex_rail_{name}", hinge=front, shown=True, frame=(front, aft, u))
		inward = Vector((0, side, 0))
		for key in ("tip", "undertip"):
			# each strip flush on its ridge's outboard face
			node(f"formation_{key}_{name}", parent=f"flex_rail_{name}", mesh=flush(BVHTree.FromPolygons(*fairing), strips[key], side, strips["width"], inward), paint="lights")
		MARKS[f"rail_tip_front_{name}"] = (front, f"rail_{tip}")
		MARKS[f"rail_tip_aft_{name}"] = (aft, f"rail_{tip}")
		# its AIM-9M on the photos' round axis, the nose 8.9 in ahead of the
		# rail's front (missiles layout.aim9m.mount)
		n9x, t9x = fwb(rounds["tip"]["nose"], side), fwb(rounds["tip"]["tail"], side)
		back = (t9x - n9x).normalized()
		nose = n9x + back * ((front - n9x).dot(back) - 8.9 * INCH)
		ROUNDS.setdefault(tip, {})[f"rail_{tip}"] = round_at(nose, -back, u, "aim9m")
		# The wing pylons: the outboard as the photos measure it, the inboard
		# the same pylon moved to its own nose
		shift = Vector(py["inboard"]) - Vector(py["nose"])
		for station, delta in ((outboard, Vector()), (inboard, shift)):
			moved = lambda p: [p[0] + delta.x, p[1] + delta.y, abs(p[2]) + delta.z]
			nose_, tail_ = moved(py["nose"]), moved(py["tail"])
			front_ = [(s + delta.x, w + delta.y) for s, w in py["front"]]
			back_ = [(s + delta.x, w + delta.y) for s, w in py["back"]]
			bottom_ = [(s + delta.x, w + delta.y) for s, w in py["bottom"]]
			plan_ = {**py["plan"], **{key: py["plan"][key] + delta.x for key in ("knee", "seam", "shelf", "crease")}}
			if station == inboard:
				bottom_ = seated_bottom(bottom_)
			root = surface.point(abs(nose_[2]), 0.5)
			flex = f"flex_pylon_{station}"
			flex_joint(flex, bend, root)
			store(f"pylon_{station}", pylon_mesh(side, nose_, tail_, front_, back_, bottom_, py["width"], plan_), parent=flex, frame=(fwb(nose_, side), fwb(tail_, side), UP))
			position = "outboard" if station == outboard else "inboard"
			MARKS[f"pylon_{position}_nose_{name}"] = (fwb(nose_, side), f"pylon_{station}")
			if station == outboard:
				MARKS[f"pylon_{position}_tail_{name}"] = (fwb(tail_, side), f"pylon_{station}")
			# the pylon's line, along its bottom
			axis_f, _ = square(fwb(nose_, side) - fwb(tail_, side), UP)
			# the twin rounds' noses and the LAU-127s' fronts, outer (a) and inner (b)
			twin = {"a": moved(rounds["twin"]["outer"]), "b": moved(rounds["twin"]["inner"])}
			fronts = {"a": moved(rails["launcher"]["outer"]), "b": moved(rails["launcher"]["inner"])}
			middle = fronts["a"][0] + value(lau127["length"]) / 2
			# the LAU-115 under the pylon, its middle under the LAU-127s'
			bl = lambda s: nose_[2] + (tail_[2] - nose_[2]) * (s - nose_[0]) / (tail_[0] - nose_[0])
			length = value(lau115["length"])
			start = middle - length / 2
			top = interp(bottom_, start)
			rack_front = at(start, top - value(lau115["height"]) / 2, bl(start) * side)
			rack = STORES["rack"]
			store(f"rack_{station}", box_mesh(rack_front, axis_f, UP, length, value(lau115["width"]), value(lau115["height"]), rack["fairing"], tip=rack["tip"],
				anchor=1.0, rounding=rack["corner"]),
				parent=flex, hinge=rack_front, frame=(rack_front, rack_front - axis_f * (length * INCH), UP))
			if station == outboard:
				# the LAU-115's front and aft lower corners and its front's top,
				# where its fairing meets the pylon (marking.md); its sections
				# hang from its top line, the pylon's bottom
				height = value(lau115["height"])
				top_ = rack_front + UP * (height / 2 * INCH)
				MARKS[f"rack_outboard_front_{name}"] = (top_ - UP * (height * 0.45 * INCH), f"rack_{station}")
				MARKS[f"rack_outboard_root_front_{name}"] = (top_, f"rack_{station}")
				MARKS[f"rack_outboard_aft_{name}"] = (top_ - axis_f * (length * INCH) - UP * (height * 0.7 * INCH), f"rack_{station}")
			# a single AIM-120 on the LAU-115's own rail, centred under it: under
			# its bottom at its middle (its top runs straight from its front,
			# where the pylon's bottom curves over a tank)
			rack_top = (rack_front.z - axis_f.z * (middle - start) * INCH) / INCH + ORIGIN["waterline"] + value(lau115["height"]) / 2
			below = rack_top - value(lau115["height"]) - 0.6 - value(MISSILES["aim120c"]["diameter"]) / 2
			under = at(middle, below, bl(middle) * side)
			nose = under + axis_f * ((middle - twin["a"][0]) * INCH)
			ROUNDS.setdefault(station, {})[f"rack_{station}"] = round_at(nose, axis_f, UP, "aim120c")
			for point in ("a", "b"):
				tip_ = fwb(fronts[point], side)
				n120 = fwb(twin[point], side)
				# toward the round's axis from the launcher's front: the launcher's down
				on_axis = n120 - axis_f * (tip_ - n120).dot(-axis_f)
				down = on_axis - tip_
				_, toward = square(axis_f, down)
				# the fitting joining a rail to the LAU-115's side: the photos put the
				# rails' fronts 15.8 in apart, wider than the LAU-115's 7 in body
				# and the rails' halves, the real rails hanging from its shoulder
				# adapters. A block from just inside the LAU-115's side to the
				# rail's middle, its top half, along the length the two share; part
				# of the rail, shown with it
				def fitting(length):
					s0 = max(start, fronts[point][0]) + 3.0
					s1 = min(start + value(lau115["length"]), fronts[point][0] + length) - 3.0
					mid = (s0 + s1) / 2
					rail_at = tip_ - axis_f * ((mid - fronts[point][0]) * INCH)
					centre = at(mid, 0.0, bl(mid) * side).y
					edge = centre + math.copysign((value(lau115["width"]) / 2 - 0.3) * INCH, rail_at.y - centre)
					front = Vector((at(s0, 0.0, 0.0).x, (edge + rail_at.y) / 2, rail_at.z + 1.5 * INCH))
					return box_mesh(front, FORWARD, UP, s1 - s0, abs(rail_at.y - edge) / INCH, 3.0, 0.0, tail=0.0)
				body = rails["launcher"]
				store(f"launcher_{station}{point}", merge([box_mesh(tip_, axis_f, -toward, value(lau127["length"]), value(lau127["width"]), value(lau127["height"]), body["fairing"],
					tip=body["tip"], rounding=body["corner"], faces=body["faces"]),
					fitting(value(lau127["length"]))]), parent=flex, hinge=tip_, frame=(tip_, tip_ - axis_f * (value(lau127["length"]) * INCH), -toward))
				store(f"rail_{station}{point}", merge([box_mesh(tip_, axis_f, -toward, value(lau7["length"]), value(lau7["width"]), value(lau7["height"]), 14.0, groove=rails["tip"]["channel"]),
					fitting(value(lau7["length"]))]), parent=flex, hinge=tip_, frame=(tip_, tip_ - axis_f * (value(lau7["length"]) * INCH), -toward))
				ROUNDS[station][f"launcher_{station}{point}"] = round_at(n120, axis_f, -toward, "aim120c")
				# an AIM-9M on the LAU-7 there: its axis 5.0 in from the rail's,
				# toward the round, as on the wingtip; its nose 8.9 in ahead
				n9 = tip_ + toward * (5.0 * INCH) + axis_f * (8.9 * INCH)
				ROUNDS[station][f"rail_{station}{point}"] = round_at(n9, axis_f, -toward, "aim9m")
				if station == outboard:
					MARKS[f"rail_outboard_{'outer' if point == 'a' else 'inner'}_front_{name}"] = (tip_, f"launcher_{station}{point}")
					# the aft ends: a LAU-7's (rail) and a LAU-127's (launcher), from the same front
					side_ = 'outer' if point == 'a' else 'inner'
					MARKS[f"rail_outboard_{side_}_aft_{name}"] = (tip_ - axis_f * (value(lau7["length"]) * INCH), f"rail_{station}{point}")
					MARKS[f"launcher_outboard_{side_}_aft_{name}"] = (tip_ - axis_f * (value(lau127["length"]) * INCH), f"launcher_{station}{point}")
			if station == inboard:
				# the 330-gallon tank, from the photos' nose and tail
				n, t = fwb(STORES["tank"]["nose"], side), fwb(STORES["tank"]["tail"], side)
				store(f"tank_{station}", tank_mesh(n, t), parent=flex, frame=(n, t, UP))
				MARKS[f"tank_inboard_nose_{name}"] = (n, f"tank_{station}")
				MARKS[f"tank_inboard_tail_{name}"] = (t, f"tank_{station}")
			# the BRU-32 in the pylon (layout.stores.ejector), shown below it
			# under a bomb: its middle under the wing tank's middle, moved with
			# the pylon, its arms' tops on the pylon's bottom there
			tank = STORES["tank"]
			middle_ = (tank["nose"][0] + tank["tail"][0]) / 2 - shift.x + delta.x
			f_, u_ = square(axis_f, UP)
			top = at(middle_, interp(bottom_, middle_), bl(middle_) * side) + u_ * (STORES["ejector"]["arms"]["top"] * INCH)
			def depth(s, top=top, f_=f_, u_=u_, bottom_=bottom_, middle_=middle_):
				# how deep the pylon's bottom lies under the rack's top at a station, inches
				line = top + f_ * ((middle_ - s) * INCH)
				return (line.z / INCH + ORIGIN["waterline"] - interp(bottom_, s)) / u_.z
			mesh, braces = ejector(station, side, middle_, top, f_, u_, depth)
			hung(f"ejector_{station}", mesh, braces, flex, top, f_, u_)
		# The cheek station's LAU-116 and its AIM-120, canted 45 deg toward the
		# fuselage on it (dvids9380790), the round on the line from its tail to
		# its nose as the photos measure them
		nose = fwb(rounds["cheek"]["nose"], side)
		up = (UP + Vector((0, side, 0))).normalized()   # up and inboard
		f, u = square((nose - fwb(rounds["cheek"]["tail"], side)).normalized(), up)
		ROUNDS[cheek] = {f"ejector_{cheek}": round_at(nose, f, u, "aim120c")}
		# the LAU-116's hooks; its block, and behind it over the round's aft
		# end the box, are the airframe's (cheeks())
		corners = CHEEK[side]
		store(f"ejector_{cheek}", hooks(nose, f, u), hinge=corners["front_top"], frame=(corners["front_top"], corners["back"], UP))
	# The centreline: the SUU-62 on the belly and its tank, level
	centre = STORES["centre"]
	n = at(*centre["nose"])
	length = (Vector(STORES["tank"]["tail"]) - Vector(STORES["tank"]["nose"])).length
	t = n + AFT * (length * INCH)
	profile = STORES["tank"]["profile"]
	line = STORES["centreline"]
	tank_top = lambda s: centre["nose"][1] + interp(profile, s - centre["nose"][0])
	# a flat-sided box behind its narrow rounded leading edge, that edge as
	# the photos measure it from its lower end above the tank up to the belly,
	# its bottom flat at that lower end, the tank hanging from sway braces
	# under it (layout.stores.centreline)
	low, high = (line["front"], line["bottom"]), (line["top"], keel_at(line["top"]))
	# each brace a pad 2 in long on either side, from 0.5 in inside the
	# pylon's bottom to 0.1 in inside the tank's skin there, the tank's own:
	# under anything else the pylon shows its rack's
	pads = []
	for station in line["braces"]:
		radius = tank_top(station) - centre["nose"][1]
		for across in (-3.0, 3.0):
			seat = centre["nose"][1] + math.sqrt(radius * radius - across * across) - 0.1
			top = line["bottom"] + 0.5
			pads.append(box_mesh(at(station - 1.0, (seat + top) / 2, across), FORWARD, UP, 2.0, 1.5, top - seat, 0.0, tail=0.0))
	store("tank_5", merge([tank_mesh(n, t)] + pads), frame=(n, t, UP))
	MARKS["tank_centre_nose"] = (n, "tank_5")
	store("pylon_5", box_pylon([low, high], line["back"], line["bottom"], line["width"], line["corner"], keel_at, line["taper"], line["round"]),
		frame=(at(low[0], low[1], 0.0), at(line["back"], line["bottom"], 0.0), UP))
	# its BRU-32 (layout.stores.centreline rack), shown below it under a bomb
	# or a pod: its feet's ends at the store's top the photo gives
	rack, deep = line["rack"], STORES["ejector"]["feet"]["bottom"]
	top = at(rack["middle"], rack["store"] + deep, 0.0)
	mesh, braces = ejector(5, 1, rack["middle"], top, FORWARD, UP, lambda s: rack["store"] + deep - line["bottom"], rack["drop"])
	hung("ejector_5", mesh, braces, None, top, FORWARD, UP)
	# the SUU-62's ends low down and where its edges meet the belly (marking.md)
	MARKS["pylon_centre_nose"] = (at(low[0], low[1], 0.0), "pylon_5")
	MARKS["pylon_centre_tail"] = (at(line["back"], line["bottom"], 0.0), "pylon_5")
	MARKS["pylon_centre_root_front"] = (at(high[0], high[1], 0.0), "pylon_5")
	MARKS["pylon_centre_root_aft"] = (at(line["back"], keel_at(line["back"]), 0.0), "pylon_5")


def points():
	# The points file's points (the plan's Contract, fa18c.json), at rest in
	# the model frame. Provisional placements say so in their facts.
	g = LAYOUT["gear"]
	e = lambda v: exported(v)
	out = {}
	eye = LAYOUT["eye"]
	out["eye"] = e(at(eye["station"], eye["waterline"], 0))
	gun = FACTS["fittings"]["gun"]["station"]
	out["gun"] = {"muzzle": e(top_at(gun)), "direction": e(FORWARD)}
	out["nozzles"] = {side_name(s): {"exit": e(at(NOZZLE["exit"], NOZZLE["waterline"], s * engine_buttline(NOZZLE["exit"]))),
		"radius": round(NOZZLE["radius"][1] * INCH, 4)} for s in (-1, 1)}
	gear = {}
	for name, station, buttline, tyre in (("nose", g["nose"], 0, "nose"), ("left", g["main"], -g["track"] / 2, "main"), ("right", g["main"], g["track"] / 2, "main")):
		radius = g["tyres"][tyre]["diameter"] / 2
		# static: the oleo's drive as the jet stands loaded, metres in from the
		# length the model rests it at, as it hangs in flight: the nose's
		# extension, each main arm's droop over its reach
		static = g["legs"]["nose"]["extension"] * INCH if name == "nose" else DROOPS[f"gear_{name}"][0] * DROOPS[f"gear_{name}"][1]
		# full: the drive with the leg fully in, the most the engine may push it
		gear[name] = {"axle": e(at(station, g["axles"][tyre], buttline)), "radius": round(radius * INCH, 4), "static": round(static, 4), "full": round(FULLS[f"gear_{name}"], 4)}
	out["gear"] = gear
	# the main tyres' contact (the nose tyres', smaller, stand a little higher)
	out["ground"] = round((g["axles"]["main"] - g["tyres"]["main"]["diameter"] / 2 - ORIGIN["waterline"]) * INCH, 4)
	out["hook"] = {"pivot": e(at(*LAYOUT["hook"]["pivot"], 0)), "point": e(at(*LAYOUT["hook"]["point"], 0))}
	out["probe"] = e(PROBE[0])
	# belly: what the airframe rests on with its gear up, in the order the
	# server's flight model takes its belly skids: on the centreline, at the
	# lowest skin within a foot of each station (the nose barrel, the forebody,
	# the nacelles' bottoms either side, the aft keel), then each wingtip
	# rail's lowest point, port and starboard
	skin = meshed(["fuselage", "inlet_left", "inlet_right", "keel", "fairing_cheek_left", "fairing_cheek_right"])[0]
	low = lambda s: min(v.z for v in skin if abs(ORIGIN["station"] - v.x / INCH - s) <= 12)
	rail = lambda name: min(meshed([name])[0], key=lambda v: v.z)
	out["belly"] = [e(Vector((at(s, 0, 0).x, 0, low(s)))) for s in (200, 350, 520, 640)] + [e(rail("rail_1")), e(rail("rail_9"))]
	# seat: between the pilot's hips as the cockpit seats him (cockpit.py
	# figure()), the server's cockpit
	out["seat"] = e(HIPS[0])
	# vapour: where the engine's vortices leave the starboard side (it
	# mirrors each to port): the LEX vortex's start over the strake, 2 in
	# above its top 2 in inboard of its edge at FS 259; the wing root's
	# trailing edge, where it leaves the airframe; the flap's outboard
	# trailing corner and the wingtip's trailing corner
	lex = [v for v in meshed(["lex_right"])[0] if abs(ORIGIN["station"] - v.x / INCH - 259) <= 2.5]
	edge = max(-v.y for v in lex)
	top = max(v.z for v in lex if edge - 6 * INCH <= -v.y <= edge - INCH)
	root = meshed(["wing_inner_right"])[0]
	inner = max(v.y for v in root)
	flap = meshed(["flap_trailing_right"])[0]
	outer = min(v.y for v in flap)
	out["vapour"] = {"lex": e(Vector((at(259, 0, 0).x, -(edge - 2 * INCH), top + 2 * INCH))),
		"root": e(min((v for v in root if v.y >= inner - INCH), key=lambda v: v.x)),
		"flap": e(min((v for v in flap if v.y <= outer + INCH), key=lambda v: v.x)),
		"tip": e(LANDMARKS["wingtip_trailing_right"])}
	# and what the vapour lies on and keeps out of: the canopy at ten stations
	# from its tail to the windscreen's foot, each [x, the glass's top, its
	# half width, its lowest edge]; the fuselage's middle height at the wing
	# root's trailing edge, the axis the transonic cloud wraps; and the
	# starboard wing's upper surface at six spans from the leading-edge flap's
	# root to a rib inside the tip, each [z, the leading edge's x, the
	# trailing edge's, the highest point's height]
	glass = meshed(["canopy", "windscreen"])[0]
	front, back = max(v.x for v in glass), min(v.x for v in glass)
	step = (front - back) / 9
	def station(x):
		near = [v for v in glass if abs(v.x - x) <= step / 2]
		return [round(x, 5), round(max(v.z for v in near), 5), round(max(abs(v.y) for v in near), 5), round(min(v.z for v in near), 5)]
	out["vapour"]["canopy"] = [station(back + step * k) for k in range(10)]
	body = [v for v in meshed(["fuselage"])[0] if abs(v.x - out["vapour"]["root"][0]) <= 12 * INCH]
	out["vapour"]["axis"] = round((max(v.z for v in body) + min(v.z for v in body)) / 2, 5)
	surface, reach = SURFACES["wing_right"], LAYOUT["surfaces"]
	inner, outer = reach["lef"]["inner"][0], reach["aileron"][1] - 2
	def span(u):
		lead, trail = e(surface.point(u, 0)), e(surface.point(u, 1))
		top = max(e(surface.point(u, k / 40, 1))[1] for k in range(41))
		return [round(lead[2], 5), lead[0], trail[0], round(top, 5)]
	out["vapour"]["wing"] = [span(inner + (outer - inner) * k / 5) for k in range(6)]
	out["wingtips"] = {n: e(LANDMARKS[f"wingtip_leading_{n}"].lerp(LANDMARKS[f"wingtip_trailing_{n}"], 0.5)) for n in ("left", "right")}
	sb = LAYOUT["speedbrake"]
	out["speedbrake"] = {"hinge": e(HINGES["speedbrake"]), "area": round((sb["back"] - sb["front"]) * 2 * sb["half"] * INCH * INCH, 3)}
	hard = {}
	# the airframe from below: the skin, and the cheek fairings standing on it
	# over the cheek stations
	belly = built(["fuselage", "inlet_left", "inlet_right", "fairing_cheek_left", "fairing_cheek_right"])
	for station in LAYOUT["hardpoints"]["stations"]:
		number, buttline = station["number"], station["buttline"]
		side = "left" if buttline < 0 else "right"
		if station["kind"] == "wing":
			surface = SURFACES[f"wing_{side}"]
			u = abs(buttline)
			mount = surface.point(u, station["chord"], -1)
		elif station["kind"] == "tip":
			surface = SURFACES[f"wing_{side}"]
			mount = surface.point(value(FACTS["reference"]["span"]) * 6, 0.45)
		else:
			# on the nacelle or the keel: the airframe straight below the station and buttline
			mount = draped(belly, station["station"], buttline, below=True)
		# the parts the station can show and where each carries its round
		# (stores(), the contract's Stores)
		hard[str(number)] = {"mount": e(mount), "forward": e(FORWARD), "parts": sorted(n for n in STORE_PARTS + ["rail_1", "rail_9"] if n.rsplit("_", 1)[1].rstrip("ab") == str(number)),
			"rounds": ROUNDS.get(number, {})}
		# and the middle of each part's surface, where the server's flight
		# model weighs its pylons, launchers and tanks
		hard[str(number)]["centres"] = {n: e(balance(*meshed([n]))) for n in hard[str(number)]["parts"] if n in STORE_PARTS}
		if number in RACKS:
			# where its BRU-32 hangs a store: the store's top at the rack's
			# middle, on its feet's ends, and the rack's forward and up
			rack = RACKS[number]
			hard[str(number)]["store"] = {"top": e(rack["top"]), "forward": e(rack["forward"]), "up": e(rack["up"])}
	out["hardpoints"] = hard
	out["stores"] = sorted(STORE_PARTS)
	out["sheds"] = {side: f"wing_{side}" for side in ("left", "right")}      # what comes away with a torn wing: the outer panels, from the fold
	lights = {}
	for name, spec in LAYOUT["lights"]["points"].items():
		# a light on a moving part names it, the engine carrying the light with the part: on a gear part given as
		# the gear stands down and moved to where it rests; on the wing's outer panels, at rest already
		position = RESTED.get(spec["node"], Matrix.Identity(4)) @ at(*spec["at"]) if "node" in spec else at(*spec["at"])
		lights[name] = {"position": e(position), "colour": spec["colour"], "kind": spec["kind"], **({"node": spec["node"]} if "node" in spec else {})}
	out["lights"] = lights
	return out


def top_at(station):
	# The fuselage's top centreline at a station, between its rings
	line = sorted(TOPLINE, key=lambda v: -v.x)
	for a, b in zip(line, line[1:]):
		sa, sb = 456 - a.x / INCH, 456 - b.x / INCH
		if sa <= station <= sb:
			return a.lerp(b, (station - sa) / ((sb - sa) or 1))
	raise ValueError(f"FS {station} is off the top line")


def keel_at(station):
	return between([(456 - v.x / INCH, ORIGIN["waterline"] + v.z / INCH) for v in KEELLINE], station)


def rider(obj):
	# What a part moves with, for hidden.py's groups: the joint it rides (its
	# own or its nearest moving ancestor's: a surface, a door, a store the
	# loadout shows); a part with shape keys (the wing's flex) is its own,
	# since a bend can bare what it hides at rest; None for the rigid frame
	while obj is not None:
		if obj.name in JOINTS:
			return obj.name
		if obj.data is not None and getattr(obj.data, "shape_keys", None):
			return obj.name
		obj = obj.parent
	return None


WHOLE = ("gear_nose_door_left", "gear_nose_door_right")   # the doors with fittings on their outer faces (cull())


def cull():
	# Removes the faces no view can see: inside another part or against one
	# that moves with it (hidden.py), such as the skin under the windscreen's
	# and canopy sill's fittings, the fin roots' caps inside the fins and the
	# pilot inside the seat; and the walls left inside a part's own solid
	# where its pieces were merged across them. Every face is first cut into
	# the triangles it is drawn as (a quad across its first corner's diagonal,
	# as hidden.remove() cuts it), and where two pieces merged across a ring
	# each close it (the inner wing's root, a fin's rudder's ends) with its own
	# polygon, some of those triangles come out on the same corners back to
	# back; so do the folds a cut or a boolean leaves. The exporter drops one of each such
	# pair whichever way it faces: doubled() settles them before the cull
	# judges, whose test of what lies inside a solid needs its skin closed (the
	# fuselage's skin buried in the wings' roots, about 1,000 triangles, stayed
	# when they went after it); the rest of such a wall, each cap cut into
	# triangles its own way, is the cull's to find
	pairs = 0
	for o in bpy.data.objects:
		if o.type != "MESH":
			continue
		bm = bmesh.new()
		bm.from_mesh(o.data)
		bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="FIXED")
		pairs += doubled(bm)
		bm.to_mesh(o.data)
		bm.free()
	print("faces on the same corners as another removed:", pairs)
	# a door keeps the skin under what stands on it: the checks read the
	# closed airframe by its doors' outer faces, and a hole under the right
	# nose door's aerial let them see into the bay
	kept = {o: o.data.copy() for o in bpy.data.objects if o.type == "MESH" and o.name in WHOLE}
	counts = hidden.remove([o for o in bpy.data.objects if o.type == "MESH"], rider)
	for o, mesh in kept.items():
		spent, o.data = o.data, mesh
		bpy.data.meshes.remove(spent)
		counts.pop(o.name, None)
	print("hidden faces removed:", sum(counts.values()))


def validated():
	# The glTF exporter validates each mesh in place as it writes it, drops
	# what it finds invalid and only warns (a face on the same corners as
	# another goes, whichever way it faces): the build fails first instead
	for o in bpy.data.objects:
		if o.type != "MESH":
			continue
		copy = o.data.copy()
		changed = copy.validate()
		bpy.data.meshes.remove(copy)
		if changed:
			raise SystemExit(f"{o.name}: the glTF exporter's validate() would change it as it writes it")


def doubled(bm):
	# One mesh's faces lying on the same corners (cull()): where two closed
	# pieces are merged across the ring they share (the inner wing's root, the
	# outer wing's tip, a fin's), each keeps its end cap, and a boolean or a
	# cut can leave a fold of no thickness, the two faces back to back. The
	# glTF exporter keeps the first of such a pair and drops the other,
	# whichever way it faces. Here both go, and one comes back only where an
	# edge is left with a single face beside it: the copy running along that
	# edge against its neighbour, so the skin stays closed and turned one way.
	# A wall between merged pieces goes whole, as does a fold; a doubled cap
	# keeps its outer face; a copy the same way round goes. Returns how many
	# faces went
	bm.faces.ensure_lookup_table()
	groups = {}
	for f in bm.faces:
		groups.setdefault(frozenset(v.index for v in f.verts), []).append(f.index)

	def loop(i):
		return [v.index for v in bm.faces[i].verts]

	def turned(i):
		# the face's corners from its least, so two copies the same way round match
		vs = loop(i)
		k = vs.index(min(vs))
		return tuple(vs[k:] + vs[:k])

	gone, pairs = set(), []
	for faces in groups.values():
		if len(faces) < 2:
			continue
		ways = {}
		for i in faces:
			ways.setdefault(turned(i), []).append(i)
		for copies in ways.values():
			gone.update(copies[1:])
		firsts = [copies[0] for copies in ways.values()]
		if len(firsts) == 2 and turned(firsts[1]) == turned(firsts[0])[:1] + tuple(reversed(turned(firsts[0])[1:])):
			pairs.append(tuple(firsts))
		else:
			gone.update(firsts[1:])
	if not gone and not pairs:
		return 0
	out = {i for p in pairs for i in p}
	used = {}
	for f in bm.faces:
		if f.index not in gone and f.index not in out:
			vs = loop(f.index)
			for a, b in zip(vs, vs[1:] + vs[:1]):
				used.setdefault(frozenset((a, b)), []).append((a, b))
	waiting, back = list(pairs), set()
	moved = True
	while moved:
		moved = False
		for p in list(waiting):
			vs = loop(p[0])
			for a, b in zip(vs, vs[1:] + vs[:1]):
				beside = used.get(frozenset((a, b)), [])
				if len(beside) == 1:
					keep = p[1] if beside[0] == (a, b) else p[0]
					kept = loop(keep)
					for c, d in zip(kept, kept[1:] + kept[:1]):
						used.setdefault(frozenset((c, d)), []).append((c, d))
					back.add(keep)
					waiting.remove(p)
					moved = True
					break
	drop = sorted(gone | (out - back))
	bmesh.ops.delete(bm, geom=[bm.faces[i] for i in drop], context="FACES")
	return len(drop)


def mend(bm):
	# One mesh mended (mended()): its edges shorter than a hundredth of an
	# inch and its faces of no area dissolved; each face with a straight
	# corner split into triangles, each diagonal chosen for the widest angles
	# inside the face's outline (a well's cap is concave, and a diagonal from
	# the straight corner to the corner furthest from its line passed outside
	# it, folding the bay's faces out through the skin); and dissolved again,
	# for a triangle of no area the split lays where a face's corners run on
	# one line (the keel's front edge, points 0.0167 in apart), until no face
	# is left with a straight corner: dissolving such a triangle joins it to
	# its neighbour, a face with a straight corner again, which the cull's
	# split laid flat once more. Returns the faces removed and the faces split
	def dissolved():
		before = len(bm.faces)
		bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=0.01 * INCH)
		return before - len(bm.faces)

	removed, split = dissolved(), 0
	for _ in range(12):
		bm.normal_update()   # the fill projects each face along its normal
		faces = [f for f in bm.faces if len(f.verts) > 3 and any(straight(loop) for loop in f.loops)]
		if not faces:
			break
		bmesh.ops.triangulate(bm, faces=faces, quad_method="BEAUTY", ngon_method="BEAUTY")
		split += len(faces)
		removed += dissolved()
	else:
		# still a face with a straight corner after every round (each round's
		# split laid a triangle of no area along it, which the dissolve joined
		# back): fan it from that corner instead, which lays none there, where
		# every triangle of the fan keeps the face's facing (a fan from a
		# concave cap's corner passes outside it)
		bm.normal_update()
		for f in [f for f in bm.faces if len(f.verts) > 3 and any(straight(loop) for loop in f.loops)]:
			corner = next(loop for loop in f.loops if straight(loop))
			ring = [corner.vert]
			loop = corner.link_loop_next
			while loop.vert is not corner.vert:
				ring.append(loop.vert)
				loop = loop.link_loop_next
			fan = [(ring[0].co, ring[k].co, ring[k + 1].co) for k in range(1, len(ring) - 1)]
			if all((b - a).cross(c - a).dot(f.normal) > 0 for a, b, c in fan):
				for k in range(2, len(ring) - 1):
					bmesh.ops.connect_verts(bm, verts=[ring[0], ring[k]])
				split += 1
		left = sum(1 for f in bm.faces if len(f.verts) > 3 and any(straight(loop) for loop in f.loops))
		if left:
			print(f"mend: {left} faces with a straight corner left after 12 rounds and a fan from it")
	return removed, split


def huddled(bm, reach=0.03):
	# The edges among points that crowd together within `reach` inches: a
	# cut's points fallen just beside a corner of the skin, one or several
	# (four at the drag brace's bay, 0.013 apart), which fold a sliver over
	# whose corner then shades as if it faced inward (a dark notch in the
	# belly). Points strung out on edges that short but reaching further
	# between them (the radome's tip's ring) stay
	near = {}
	for e in bm.edges:
		if e.calc_length() < reach * INCH:
			for v in e.verts:
				near.setdefault(v, []).append(e)
	found, seen = [], set()
	for start in near:
		if start in seen:
			continue
		group, edges = [start], {}
		seen.add(start)
		for v in group:   # grows as it goes
			for e in near[v]:
				edges[e] = None
				other = e.other_vert(v)
				if other not in seen:
					seen.add(other)
					group.append(other)
		if all((a.co - b.co).length < reach * INCH for a in group for b in group):
			found += edges
	return found


def mended():
	# Mends every part (mend()) once the openings are cut and before the
	# hidden faces go, so the cull judges the triangles exported, none made
	# after it: a cut plane passing a hair from a vertex leaves faces of no
	# area, whose normal is undefined, and smoothing folded it into their
	# neighbours' corners, which shaded as if on a crease (light triangles on
	# the nose); and a face with a corner lying straight (a cut's or a band's
	# point on its edge, which the neighbour shares) splits there into
	# triangles of no area as the exporter fans it. A part with a shape key
	# (the wings' flex) is left as built
	totals = [0, 0]
	for o in bpy.data.objects:
		if o.type != "MESH" or o.data.shape_keys is not None:
			continue
		bm = bmesh.new()
		bm.from_mesh(o.data)
		if o.name in ("fuselage", "canopy"):
			strays = huddled(bm)
			if strays:
				print(f"mended: {o.name}: {len(strays)} edges among points crowding a corner of the skin drawn into it")
			bmesh.ops.collapse(bm, edges=strays, uvs=False)
		totals = [a + b for a, b in zip(totals, mend(bm))]
		bm.to_mesh(o.data)
		bm.free()
	print("faces of no area removed: {}; faces with a straight corner split: {}".format(*totals))

def measured(name):
	# The sizes each distant stage stands in below (stages), which claude/scripts/air/stagemeasure.py measures
	# in the game into the shipped data file once the build is done: carried over, they are what the last
	# model measured, so measure again after changing a model or a distant stage
	path = HERE.parent.parent / "web/src/assets" / name
	stages = json.loads(path.read_text()).get("stages") if path.exists() else None
	if stages: print(f"{name}: the shipped stage sizes kept, {stages}; measure them again with claude/scripts/air/stagemeasure.py")
	return {"stages": stages} if stages else {}


def main():
	folder, keys = option("--cache"), option("--keys")
	args = ARGS
	out = [a for a in args if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	widths = fuselage()
	gun = FACTS["fittings"]["gun"]["station"]
	MARKS["gun_port"] = (top_at(gun), "fuselage")
	MARKS["radome_top"] = (top_at(NOSE), "fuselage")
	inlets()
	fans()
	nozzles()
	turbines()
	gear()
	mechanisms()
	fittings()
	muzzle()
	cockpit()
	pilot()
	for side in (-1, 1):
		fractions = wing(side)
		stabilator(side)
		fractions["rudder"] = fin(side)
	for side in (-1, 1):
		lex(side, widths)
	# the gear's braces, solved for room inside the whole airframe (check.py's
	# hull: the stowed parts lie inside it)
	skin = built(["fuselage", "lex_left", "lex_right", "inlet_left", "inlet_right", "wing_inner_left", "wing_inner_right", "canopy", "windscreen", "fin_left", "fin_right"])
	for brace in BRACES:
		brace(skin)
	sequenced()
	scoop()
	cabin()
	vent()
	boxes()
	lamps()
	cheeks()
	stores()
	print("chord fractions:", json.dumps(fractions, default=lambda x: round(x, 3)))
	located = points()
	wells()
	mended()
	cull()
	validated()
	if keys:
		# the keys the atlases would bake under, and nothing more (test_build.py)
		stored, parts = painted_parts()
		Path(keys).write_text(json.dumps({"paint": jet_key(parts, stencil_frames()).hex(), "stores": store_key(stored, parts).hex(), "pilot": pilot_key().hex(), "simple": Simple.key().hex()}))
		return
	# the paint's lines and fasteners once before any bake, in a draft too: one
	# off the skin stopped a painted build only after its bakes
	panel_lines()
	fastener_centres(built([n for n, o in NODES.items() if o.type == "MESH" and n not in STORE_PARTS + PADS]))
	if "--draft" not in args:
		cache.temporary(Path(out[0]).resolve().parent)
		paint(Path(out[0]).parent, folder)
	sheeted()
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=True)   # extras: the paint's lining (LINING)
	# the mechanisms' stroke times (the hook's swing from centre to either
	# stop), the rudders' toe-in and the hook's sideways travel each way, for
	# the engine (layout.motion)
	m = {k: v["value"] for k, v in LAYOUT["motion"].items() if isinstance(v, dict)}
	motion = {"seconds": {k: m[k]["seconds"] for k in ("canopy", "probe", "bar", "fold", "hook", "scoop", "cabin", "swing")}, "toe": m["toe"], "swing": m["swing"]["travel"],
		"canopy": {k: m["canopy"][k] for k in ("unlatch", "fall", "lock")},   # the closing's own phases: the opening's are its stroke and the slide's share
		"gear": timeline()}   # each gear mechanism's share of the stroke's time, each way
	# the angle the game's setup pages picture the jet from, deg: off its nose
	# and up from level, one that shows every loaded station
	document = {"preview": {"azimuth": 20, "elevation": -12}, "frame": {"origin": {"station": ORIGIN["station"], "waterline": ORIGIN["waterline"], "buttline": 0}},
		"motion": motion,
		"joints": dict(sorted(JOINTS.items())),
		"points": {**located, "landmarks": {name: exported(point) for name, point in sorted(LANDMARKS.items())}}, **measured("fa18c.json")}
	Path(out[1]).write_text(json.dumps(document, indent="\t") + "\n")
	if len(out) > 2:
		features = {"about": "The model's named points and curves, each on the node it rides on, at rest in the model frame (build.py). A point on a node with shape keys gives its move under each at full weight, in the node's frame (morphs).",
			"landmarks": {name: {"at": exported(p), "node": n, **({"morphs": {"flex": exported(flexed(n, p))}} if n in BENDS else {})} for name, (p, n) in sorted(MARKS.items())},
			"curves": {name: {"points": [exported(p) for p in points], "node": n, **({"morphs": {"flex": [exported(flexed(n, p)) for p in points]}} if n in BENDS else {})} for name, (points, n) in sorted(CURVES.items())}}
		Path(out[2]).write_text(json.dumps(features, indent="\t") + "\n")


main()
