# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds our own USS Gerald R. Ford, CVN-78 (claude/plans/air-ford.md), from
# nothing on each run: every dimension comes from facts.json, whose entries
# cite their sources, and every placement from its layout, which says what each
# was measured on. It never opens the old carrier model or anything under
# apps/air/downloads.
#
# Writes the model as glTF binary and the ship file (the plan's Contract,
# ford.json): true metres in the engine's axes (x forward, y up, z starboard),
# origin on the centreline at the deployed waterline, midway between the flight
# deck's aft and forward extremes. Each moving part is a node on its hinge or
# slide line, at rest with no rotation.
#
# With a third path it also writes the features file: named points and curves
# on the model, each with the node it rides on, for the photo match
# (verify/photos.py) and the facts check.
#
# --facts PATH reads another facts file (the tests' small decks).
# --draft leaves out the deck texture (paint.py's), for quick looks at the shape; with --lines it still measures the lines of fire, and with
# --clean leaves out what nobody can see (clean_up()), as a full build does;
# --whole keeps it there (the tests of the shapes).
#
# usage: blender -b --factory-startup --python-use-system-env -P build.py -- OUT.glb OUT.json [FEATURES.json] [--facts PATH] [--cache DIR] [--draft [--lines] [--clean] [--whole]]
import itertools, json, math, subprocess, sys, tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from plates import framed as plate_frame, lamps as plate_lamps  # noqa: E402
from depth import needed  # noqa: E402
from arms import KINDS as ARMS  # noqa: E402
from edge import antenna_house, rounded as eased  # noqa: E402
from gallery import bracket as gallery_bracket, chained as gallery_chains, chassis as elevator_chassis, rail as gallery_rail, elevator as elevator_edge, nets as gallery_nets, parts as gallery_parts, perches as gallery_perches  # noqa: E402
import tower
from mast import disc as mast_disc, flood as floodlight, parts as mast_parts, tray as platform_tray
from stern import parts as stern_parts
from under import fittings as underwater_fittings, joints as underwater_joints
FACTS, LAYOUT = {}, {}

# Blender works z up; the glTF exporter turns its (x, y, z) into (x, z, -y).
# So here x is forward, y port and z up, and the exported frame is the ship's:
# x forward, y up, z starboard.
FORWARD, PORT, UP = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
AFT, STARBOARD, DOWN = -FORWARD, -PORT, -UP


def at(x, y, z):
	# A point given in the ship frame (x forward, y up, z starboard)
	return Vector((x, -z, y))


def exported(vector):
	# A point or direction in the ship frame
	return [round(vector.x, 4), round(vector.z, 4), round(-vector.y, 4)]


def plan(point):
	# A plan point [x, z] at the flight deck's height
	return at(point[0], LAYOUT["deck"]["height"], point[1])


MATERIALS = {}
# Linear base colours, provisional until the photo match measures them; the
# deck's and the lettering's come from their textures
COLOURS = {"deck": (0.16, 0.16, 0.16, 1), "grey": (0.30, 0.32, 0.33, 1), "rust": (0.429, 0.141, 0.031, 1), "mast": (0.336, 0.317, 0.307, 1), "boot": (0.02, 0.02, 0.02, 1),
	"lettering": (0.8, 0.8, 0.8, 1), "glass": (0.03, 0.04, 0.05, 1), "dark": (0.03, 0.03, 0.03, 1),
	# the radar faces' covers lighter than the haze grey round them, by eye
	# in dvids9135541
	"lights": (0.5, 0.5, 0.45, 1), "panel": (0.42, 0.44, 0.45, 1),
	# the raft canisters the ship's grey a little lighter: in linear light they
	# read 0.95 to 1.2 times the lit bulwark and post beside them in
	# dvids9688120, 0.9 times the catwalk's sill in the shade of dvids7489972
	# (they had been white, by eye in the overhead, which sees their lit
	# tops); the small ones blue, by eye in the overhead;
	# the nets' cord a dirty rust-brown, by eye at the hue of their brown
	# pixels in dvids7694418 (chromaticity 0.41, 0.30, 0.28 under the shade's
	# blue light, so warmer still in white light)
	"raft": (0.33, 0.345, 0.34, 1), "blue": (0.13, 0.35, 0.52, 1), "net": (0.16, 0.09, 0.05, 1),
	# the drop-light bar the deck's yellow (what lies in shade, the recesses,
	# pits, grooves and the band under the transom's catwalk, is the plating's
	# grey, the surface map's occlusion its shade)
	"yellow": (0.67, 0.39, 0.03, 1),
	# glass seen through: tinted, its alpha the share of light it stops; the
	# rooms behind it painted, in their own shade. Together they read as the
	# photos' windows do against their grey frames: about a quarter of the
	# frame's brightness in sun, a tenth in shade (dvids7489972, 9405715)
	"pane": (0.06, 0.07, 0.08, 0.45), "room": (0.06, 0.06, 0.065, 1),
	# the radomes, a grey a little lighter than the ship's: in linear light
	# the large one's cone reads 0.97 to 1.04 times the painted wall beside it
	# in the 2026 photos (dvids9688120, dvids7949614, dvids9604043), and the
	# deck edge's 1.9 times its pedestal in 2022's (dvids7107229)
	"radome": (0.42, 0.44, 0.45, 1),
	# the island's fittings: the windows' wiper motors white, the fire
	# stations' valves and extinguishers red, the signal lamps' lenses, an
	# electrical box brown (references/research/island4)
	"white": (0.62, 0.62, 0.6, 1), "red": (0.4, 0.03, 0.02, 1), "amber": (0.6, 0.3, 0.02, 1), "violet": (0.2, 0.06, 0.35, 1),
	# the bow's mooring chocks a pale grey: in dvids9688116 their sunlit
	# flanks read 1.6-1.8 times the plating beside them in linear light (their
	# tops near white with the sky's sheen), so 1.6 times the haze grey
	"chock": (0.48, 0.51, 0.53, 1),
	"brown": (0.15, 0.08, 0.04, 1),
	# the generators' exhaust pipes, bare weathered metal (layout.notes.exhausts)
	"exhaust": (0.115, 0.1, 0.085, 1),
	# the screws' nickel-aluminium bronze, dulled by the sea (guessed: her
	# photos show the blades in their covers)
	"bronze": (0.40, 0.25, 0.11, 1),
	# the deck edge's coaming a weathered tan: in dvids9478807 its sunlit face
	# reads (0.84, 0.68, 0.47) of the deck's white lines in the same light,
	# here of the white above
	"coaming": (0.52, 0.42, 0.28, 1),
	# the lens's unlit cells, their faces' brighter half in dvids9478807 against
	# the sunlit white plate beside them (facing aft as they do), of the white
	# above: a dark violet-blue
	"cell": (0.01, 0.028, 0.097, 1),
	# the railings and the nets' frames, grey as the ship's, their own so the
	# photo checks can leave them out: bars thinner than any photo resolves,
	# which the photos show the sky through
	"rail": (0.30, 0.32, 0.33, 1)}


def linear(value):
	# an sRGB channel (0-255) as the linear value a material's base colour takes
	c = value / 255
	return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def material(name):
	if name not in MATERIALS:
		m = bpy.data.materials.new(name)
		m.use_nodes = True
		m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = COLOURS[name]
		m.diffuse_color = COLOURS[name]
		if COLOURS[name][3] < 1:
			# see-through: the exporter makes an alpha under 1 glTF's BLEND
			m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = COLOURS[name][3]
			m.use_backface_culling = False
		MATERIALS[name] = m
	return MATERIALS[name]


NODES, HINGES, JOINTS = {}, {}, {}
STEP = 1.5   # metres between the hull's sections
# A part stowed flush in the deck (a barricade stanchion, a console, a sunk
# sheave) sits this far under the deck's top, which hides it: level with it,
# the two surfaces fought for the same pixels and tore
STOWED = 0.02
# The round-down's fascia, a plate this thick where it hangs below the deck's underside
FASCIA = 0.03
# The most a plate on a face stands off it for the depth buffer's sake (plate())
STANDOFF = 0.08
# How much deeper a deflector's ribs across its rows are than those along them
RIBBED = 0.003
# How far under a well's sill its curb and comb stop, where the lowered platform rests
RESTING = 0.02
# A railing's posts, a little thinner than its top rail (0.05)
POST = 0.045
# Its mid rail, through the posts: 5 mm inside their faces each side, the
# posts turned square to their run (at 0.04, 2.5 mm, and the posts square to
# the ship, a run slanting across it laid a face in a post's)
MIDDLE = 0.035
# The paints drawn on both sides of their faces: sheets seen from either side,
# the glazing's panes and the nets. Every other face is seen from its front
# only, the side it is wound to face (the sides check, sides())
BOTH = {"pane", "net"}
# The features file's points and curves, each with the node it rides on: name
# to (point, node) and name to ([points], node)
MARKS, CURVES = {}, {}


def node(name, parent=None, hinge=None, mesh=None, paint="grey", smooth=False):
	# An object at `hinge` (world space). Its mesh's vertices are given in
	# world space and stored relative to the hinge. Every ancestor rests
	# unrotated, so a child's location is its hinge less its parent's.
	# `smooth` shades the whole mesh smooth, or with a list the faces it marks
	if hinge is None:
		hinge = HINGES[parent].copy() if parent else Vector()
	data = None
	if mesh:
		# a mesh is (vertices, faces), or (vertices, faces, a material per face)
		vertices, faces = mesh[0], mesh[1]
		paints = mesh[2] if len(mesh) > 2 else [paint] * len(faces)
		data = bpy.data.meshes.new(name)
		data.from_pydata([v - hinge for v in vertices], [], faces)
		names = sorted(set(paints))
		for n in names:
			data.materials.append(material(n))
		for polygon, n in zip(data.polygons, paints):
			polygon.material_index = names.index(n)
		if isinstance(smooth, list):
			for polygon, s in zip(data.polygons, smooth):
				polygon.use_smooth = s
		data.validate()
		tidy(data, smooth)
		# a radome is smooth wherever it stands, its node's plating flat, and
		# sharp where its profile steps (a seam's flange): only the radome's
		# faces made smooth, and every edge past 30 degrees sharp
		if not smooth and SMOOTHED & set(paints):
			bm = bmesh.new()
			bm.from_mesh(data)
			smoothed = {names.index(n) for n in SMOOTHED if n in names}
			for f in bm.faces:
				f.smooth = f.material_index in smoothed
			for e in bm.edges:
				if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(30):
					e.smooth = False
			bm.to_mesh(data)
			bm.free()
	obj = bpy.data.objects.new(name, data)
	bpy.context.scene.collection.objects.link(obj)
	if parent:
		obj.parent = NODES[parent]
	obj.location = hinge - (HINGES[parent] if parent else Vector())
	NODES[name], HINGES[name] = obj, hinge.copy()
	return obj


SMOOTHED = {"radome"}   # paints drawn smooth in a flat node: turned and spherical shells


def tidy(data, smooth):
	# Welds coincident vertices and turns every face outward. A ship is mostly
	# flat plate: smooth shading only where asked, and then sharp above 30
	# degrees. Asked per face (a list), the faces keep their marks (a flat
	# face's normal is its own, whatever its neighbours)
	bm = bmesh.new()
	bm.from_mesh(data)
	# where two pieces touch face to face on the same corners (a sponson's
	# body on its foot), the two faces between them go and the solids are
	# one: welded, one of them stayed inside, lying a little behind the outer
	# face that faces its way (the body's bottom 0.75 m over the foot's), for
	# the depth buffer to draw through it from far off. Of two pieces' faces
	# in one place facing one way, one stays. Settled before the weld, which
	# merges faces on the same corners into one; a piece's own two faces on
	# the same corners (a sheet drawn both ways) stay
	bm.normal_update()
	places = {}
	for f in bm.faces:
		places.setdefault(tuple(sorted(tuple(round(c, 4) for c in v.co) for v in f.verts)), []).append(f)
	pairs = [faces for faces in places.values() if len(faces) == 2 and not set(faces[0].verts) & set(faces[1].verts)]
	gone = []
	if pairs:
		# each piece (its faces joined by their vertices, before the weld) and
		# its middle: two pieces either side of their shared face meet there
		# (a membrane, whichever way each was wound); on one side, they share
		# a face of their outside
		bm.verts.index_update()
		parent = list(range(len(bm.verts)))

		def root(i):
			while parent[i] != i:
				parent[i] = parent[parent[i]]
				i = parent[i]
			return i
		for f in bm.faces:
			first = root(f.verts[0].index)
			for v in f.verts[1:]:
				parent[root(v.index)] = first
		total, count = {}, {}
		for v in bm.verts:
			r = root(v.index)
			total[r] = total.get(r, Vector()) + v.co
			count[r] = count.get(r, 0) + 1
		for faces in pairs:
			n, q = faces[0].normal, faces[0].verts[0].co
			sides = [(total[r] / count[r] - q).dot(n) for r in (root(f.verts[0].index) for f in faces)]
			gone += faces if sides[0] * sides[1] < 0 else faces[1:]
	if gone:
		bmesh.ops.delete(bm, geom=gone, context="FACES_ONLY")
	bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
	bm.faces.index_update()
	# only a closed piece has an outside to turn to: each connected piece of
	# the mesh that is closed is turned outward on its own, and an open one
	# (the deck's top, its edge plate) keeps the winding it was built with.
	# Turning only a mesh closed as a whole left every part of a node with one
	# open part (a railing's bar, a plate) as built: shape()'s boxes inward,
	# and the bakes read their faces as facing into the solid
	seen = set()
	for start in bm.faces:
		if start.index in seen:
			continue
		piece, todo = [], [start]
		seen.add(start.index)
		while todo:
			f = todo.pop()
			piece.append(f)
			for e in f.edges:
				for g in e.link_faces:
					if g.index not in seen:
						seen.add(g.index)
						todo.append(g)
		if all(len(e.link_faces) == 2 for f in piece for e in f.edges):
			bmesh.ops.recalc_face_normals(bm, faces=piece)
	unfold(bm, smooth)
	if isinstance(smooth, list):
		for e in bm.edges:
			e.smooth = e.calc_face_angle(0.0) <= math.radians(31)   # a 12-sided bar round
	bm.to_mesh(data)
	bm.free()
	if isinstance(smooth, list):
		return
	if smooth:
		data.shade_smooth()
		data.set_sharp_from_angle(angle=math.radians(30))
	else:
		data.shade_flat()


def unfold(bm, smooth=False, limit=30):
	# Cuts into triangles each flat face folded past `limit` degrees (a loft's
	# face where one ring steps to the next, its corners far off one plane): it
	# has one normal for all of it, and a triangle standing across that was lit
	# as if it faced another way (2 m2 of the port quarter, 97 degrees). One
	# bent less keeps it, so that no crease shows along a diagonal nobody drew
	bm.normal_update()
	least = math.cos(math.radians(limit))
	folded = set()
	for a, b, c in bm.calc_loop_triangles():
		f = a.face
		if len(f.verts) > 3 and f not in folded and smooth is not True and not f.smooth:
			n = (b.vert.co - a.vert.co).cross(c.vert.co - a.vert.co)
			if n.length > 2e-4 and n.normalized().dot(f.normal) < least:
				folded.add(f)
	if folded:
		bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if f in folded])


def unique(bm, paints, prefer=()):
	# Faces on the same vertices, as Blender's exact boolean leaves where a cut
	# meets a face in its own plane or where two of the cut's blocks meet,
	# settled here by rule. Left in, the glTF exporter's mesh.validate() would
	# delete all but one of each, whichever came first, from the very mesh it
	# exports.
	# Faces wound both ways: each stays only where more of the faces round it
	# (not on its vertices) wind with it than against it, so an outside surface
	# counted twice keeps its outward face, and a membrane between two solids,
	# agreeing with each solid as often as it disagrees, goes. Of the faces
	# left, one stays: of a paint in `prefer` where one has it (`paints`, the
	# mesh's material names)
	bm.verts.index_update()
	bm.faces.index_update()
	groups = {}
	for f in bm.faces:
		groups.setdefault(frozenset(v.index for v in f.verts), []).append(f)
	gone = []
	for faces in groups.values():
		if len(faces) < 2:
			continue
		links = {len(e.link_faces) for f in faces for e in f.edges}
		if links <= {len(faces)}:
			continue   # a sheet of faces on the same corners, joined to nothing else: no membrane
		if len(faces) == 2 and links == {4}:
			# between two solids, each edge on a face of each beside the pair:
			# a membrane, whichever way the solids were wound
			gone += faces
			continue
		def agreement(f):
			votes = 0
			for loop in f.loops:
				for other in loop.edge.link_loops:
					if other.face not in faces:
						votes += 1 if other.vert != loop.vert else -1
			return votes
		kept = faces
		if any(f.normal.dot(faces[0].normal) < 0 for f in faces[1:]):
			kept = [f for f in faces if agreement(f) > 0]
		if kept:
			best = min(kept, key=lambda f: (f.material_index >= len(paints) or paints[f.material_index] not in prefer, f.index))
			kept = [best]
		gone += [f for f in faces if f not in kept]
	if gone:
		bmesh.ops.delete(bm, geom=gone, context="FACES_ONLY")


def joint(name, axis, arm, want, drive, keys, motion="rotate", follows=None):
	# Records a joint. The axis is turned so that a positive angle moves `arm`
	# (from the hinge toward the moving part) toward `want`, or a positive
	# slide moves along `want`. A joint that `follows` another takes that
	# joint's value as its keys' input
	axis = axis.normalized()
	if (axis.cross(arm).dot(want) if motion == "rotate" else axis.dot(want)) < 0:
		axis = -axis
	JOINTS[name] = {"motion": motion, "axis": exported(axis), "drive": drive, "keys": keys}
	if follows:
		JOINTS[name]["follows"] = follows


def area(outline):
	# Signed area of a plan polygon [[x, z], ...]: positive when it runs
	# clockwise seen from above (x forward, z starboard), as stern to bow up
	# the port side does
	return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1])) / 2


def inside(point, outline):
	# Whether a plan point [x, z] lies inside a plan polygon (even-odd)
	x, z = point
	result = False
	for (ax, az), (bx, bz) in zip(outline, outline[1:] + outline[:1]):
		if (az > z) != (bz > z) and x < ax + (z - az) * (bx - ax) / (bz - az):
			result = not result
	return result


def inset(outline, distance):
	# A convex plan polygon [[x, z], ...] with each side moved `distance` in,
	# square to itself, its corners where the moved sides meet
	cx, cz = sum(p[0] for p in outline) / len(outline), sum(p[1] for p in outline) / len(outline)
	lines = []
	for a, b in zip(outline, outline[1:] + outline[:1]):
		length = math.hypot(b[0] - a[0], b[1] - a[1])
		dx, dz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
		nx, nz = -dz, dx
		if (cx - a[0]) * nx + (cz - a[1]) * nz < 0:
			nx, nz = -nx, -nz   # inward
		lines.append((a[0] + nx * distance, a[1] + nz * distance, dx, dz))
	corners = []
	for (ax, az, adx, adz), (bx, bz, bdx, bdz) in zip(lines[-1:] + lines[:-1], lines):
		t = ((bx - ax) * bdz - (bz - az) * bdx) / (adx * bdz - adz * bdx)
		corners.append([ax + adx * t, az + adz * t])
	return corners


def slab(outline, top, bottom, paints=("grey", "grey", "grey")):
	# A plan polygon [[x, z], ...] between two heights: (vertices, faces,
	# materials), the top, bottom and sides painted as given
	ring = outline if area(outline) < 0 else outline[::-1]   # anticlockwise from above, so the top faces up
	n = len(ring)
	vertices = [at(x, top, z) for x, z in ring] + [at(x, bottom, z) for x, z in ring]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
	faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
	return vertices, faces, [paints[0], paints[1]] + [paints[2]] * n


def prism(outline, bottom, top, upper=None, paint="grey"):
	# A plan polygon from `bottom` to `top`, its plan at the top `upper` (as
	# many corners, in step) where its faces slope. A bottom or top given as a
	# list is a height per corner, for one that slopes.
	upper = upper or outline
	n = len(outline)
	bottom = list(bottom) if isinstance(bottom, list) else [bottom] * n
	top = list(top) if isinstance(top, list) else [top] * n
	if area(outline) > 0:
		outline, upper, bottom, top = outline[::-1], upper[::-1], bottom[::-1], top[::-1]
	vertices = [at(x, y, z) for (x, z), y in zip(upper, top)] + [at(x, y, z) for (x, z), y in zip(outline, bottom)]
	faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
	faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
	return vertices, faces, [paint] * len(faces)


def primitive(make):
	# (vertices, faces) of a closed bmesh primitive that make(bm) adds. The
	# faces are put in a fixed order, each keeping its winding: Blender's UV
	# sphere gives the same vertices every run but its faces in a different
	# order each time, which reordered the exported triangles, the normals the
	# exporter writes and the atlases' packing from one build to the next
	bm = bmesh.new()
	make(bm)
	bm.verts.index_update()
	vertices = [v.co.copy() for v in bm.verts]
	faces = sorted((tuple(v.index for v in f.verts) for f in bm.faces), key=lambda f: (sorted(f), f))
	bm.free()
	return vertices, faces


def dome(centre, radius, plinth):
	# A radome: a sphere on a cylinder reaching `plinth` below its centre, the
	# sphere in the radomes' light, smooth paint (the plinth the face's grey)
	c = at(*centre)
	sphere = primitive(lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=radius, matrix=Matrix.Translation(c)))
	pieces = [(sphere[0], sphere[1], ["radome"] * len(sphere[1]))]
	if plinth > 0:
		middle = c + DOWN * (plinth / 2)
		pieces.append(primitive(lambda bm: bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=radius, radius2=radius,
			depth=plinth, matrix=Matrix.Translation(middle))))
	return merge(pieces)


def lathe(centre, profile, radome=None, segments=48, paint="grey"):
	# A solid turned about an upright axis at centre [x, z]: profile [[y,
	# radius], ...] from its foot up, a radius of 0 closing it to a point, an
	# end left open closed by a flat cap; the bands above `radome` in the
	# radomes' paint, below it `paint`
	x, z = centre
	vertices, rings = [], []
	for y, r in profile:
		if r <= 1e-6:
			rings.append([len(vertices)])
			vertices.append(at(x, y, z))
			continue
		rings.append(list(range(len(vertices), len(vertices) + segments)))
		vertices += [at(x + r * math.cos(2 * math.pi * k / segments), y, z + r * math.sin(2 * math.pi * k / segments)) for k in range(segments)]
	# wound outward as built: a profile running up winds each band out from
	# the axis (down on a ledge stepping out, up on one stepping in), the foot's
	# cap down and the top's up
	faces, paints = [], []
	for i, (low, high) in enumerate(zip(rings, rings[1:])):
		band = "radome" if radome is not None and (profile[i][0] + profile[i + 1][0]) / 2 > radome else paint
		for k in range(segments):
			a, b = k, (k + 1) % segments
			if len(low) == 1 and len(high) == 1:
				continue
			faces.append((low[0], high[a], high[b]) if len(low) == 1 else (low[a], high[0], low[b]) if len(high) == 1 else (low[a], high[a], high[b], low[b]))
			paints.append(band)
	if len(rings[0]) > 1:
		faces.append(tuple(rings[0]))
		paints.append(paint)
	if len(rings[-1]) > 1:
		faces.append(tuple(reversed(rings[-1])))
		paints.append("radome" if radome is not None and profile[-1][0] > radome else paint)
	return vertices, faces, paints


def lamps(plate, cell, centre):
	# The lamps round a lettering cell's shapes (plates.py), each a short
	# cylinder standing out from the plate's face, its foot in the wall behind
	spec, sunk = cell["lamps"], 0.035
	return [shape({"kind": "cylinder", "base": [f - o * sunk for f, o in zip(foot, out)], "axis": list(out), "length": spec["depth"] + sunk, "radius": spec["diameter"] / 2,
		"segments": 6, "paint": "lights"}) for foot, out in plate_lamps(plate, cell, centre)]


def pole(base, bottom, top, radius):
	middle = at(base[0], (bottom + top) / 2, base[1])
	return merge([primitive(lambda bm: bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=radius, radius2=radius,
		depth=top - bottom, matrix=Matrix.Translation(middle)))])


def box(centre, along, across, length, width, height, paint="grey", top=1.0):
	# A box standing on `centre`'s height: length along `along`, width across
	# it. top < 1 narrows its top to that share of the width, its sides and
	# ends sloping in alike
	along, across = along.normalized(), across.normalized()
	corners = []
	for z, w, l in ((0, width, length), (height, width * top, length - width * (1 - top))):
		for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
			corners.append(centre + along * (a * l / 2) + across * (b * w / 2) + UP * z)
	faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
	if along.cross(across).dot(UP) < 0:
		# its axes left-handed (across to port): turned outward all the same,
		# as a box welded to its neighbours is not turned by tidy()
		faces = [f[::-1] for f in faces]
	return corners, faces, [paint] * 6


def merge(pieces):
	vertices, faces, paints = [], [], []
	for piece in pieces:
		offset = len(vertices)
		vertices += piece[0]
		faces += [tuple(i + offset for i in f) for f in piece[1]]
		paints += list(piece[2]) if len(piece) > 2 else ["grey"] * len(piece[1])
	return vertices, faces, paints


def round_down(d):
	# The round-down (deck.round): the flat plates the deck folds down through
	# to its aft edge, each a list of the named `points` ([x, y, z]) round it,
	# and the edge plate and the underside folding down with the lowest of them
	# (`fascia`: level under a deck `from` high, `foot` where it is `to` high).
	# Returns the top's height and the edge plate's foot at a plan point, how
	# far that foot has come down there (0 to 1), the folds to cut a flat deck
	# along (those where it leaves the level first, then those between plates)
	# and the points
	r = d.get("round")
	if not r:
		return None
	top, bottom = d["height"], d["height"] - d["thickness"]
	points = r["points"]
	plates = []
	for names in r["plates"]:
		ring = [Vector(points[n]) for n in names]
		normal = Vector()
		for a, b in zip(ring, ring[1:] + ring[:1]):
			normal += a.cross(b)
		normal.normalize()
		off = max(abs((q - ring[0]).dot(normal)) for q in ring)
		if off > 0.005:
			raise ValueError(f"deck.round: the plate {names} is {off * 1000:.0f} mm from flat")
		plates.append((ring, normal))

	def over(ring, x, z):
		# whether a plan point lies in a plate, or within a millimetre of it
		within = False
		for a, b in zip(ring, ring[1:] + ring[:1]):
			dx, dz = b.x - a.x, b.z - a.z
			t = max(0.0, min(1.0, ((x - a.x) * dx + (z - a.z) * dz) / (dx * dx + dz * dz)))
			if math.hypot(x - a.x - dx * t, z - a.z - dz * t) < 1e-3:
				return True
			if (a.z > z) != (b.z > z) and x < a.x + (z - a.z) * dx / dz:
				within = not within
		return within

	def height(x, z):
		for ring, normal in plates:
			if over(ring, x, z):
				a = ring[0]
				return min(top, a.y - ((x - a.x) * normal.x + (z - a.z) * normal.z) / normal.y)
		return top

	f = r["fascia"]

	def share(x, z):
		return max(0.0, min(1.0, (f["from"] - height(x, z)) / (f["from"] - f["to"])))

	def foot(x, z):
		return bottom - (bottom - f["foot"]) * share(x, z)

	lowest = [(ring, normal) for ring, normal in plates if min(q.y for q in ring) < f["to"] + 1e-6]

	def under(x, z):
		# the underside's height by the lowest plates carried on past their
		# ends: what stands beneath the overhang runs across the notch between them
		a, normal = lowest[0][0][0], lowest[0][1]
		y = a.y - ((x - a.x) * normal.x + (z - a.z) * normal.z) / normal.y
		return bottom - (bottom - f["foot"]) * max(0.0, (f["from"] - y) / (f["from"] - f["to"]))

	owners = {}
	for names in r["plates"]:
		for a, b in zip(names, names[1:] + names[:1]):
			owners[frozenset((a, b))] = owners.get(frozenset((a, b)), 0) + 1
	outline = [Vector((x, z)) for x, z in d["outline"]]

	def rim(a, b):
		# whether a plate's edge is the deck's own
		m = Vector(((points[a][0] + points[b][0]) / 2, (points[a][2] + points[b][2]) / 2))
		for p, q in zip(outline, outline[1:] + outline[:1]):
			t = max(0.0, min(1.0, (m - p).dot(q - p) / (q - p).length_squared))
			if (p + (q - p) * t - m).length < 5e-3:
				return True
		return False
	folds = sorted((count, sorted(pair)) for pair, count in owners.items())
	folds = [(points[a], points[b], count > 1) for count, (a, b) in folds if not rim(a, b)]
	return {"height": height, "foot": foot, "share": share, "under": under, "folds": folds, "points": points, "top": top}


def rounded_ring(ring, shape):
	# The deck's ring with a point wherever one of the round-down's lies on an
	# edge between two corners, so the edge plate folds where the deck does
	if not shape:
		return ring
	out = []
	for a, b in zip(ring, ring[1:] + ring[:1]):
		out.append(a)
		dx, dz = b[0] - a[0], b[1] - a[1]
		on = []
		for x, _, z in shape["points"].values():
			t = ((x - a[0]) * dx + (z - a[1]) * dz) / (dx * dx + dz * dz)
			if 1e-4 < t < 1 - 1e-4 and math.hypot(x - a[0] - dx * t, z - a[1] - dz * t) < 5e-3:
				on.append((t, [x, z]))
		out += [q for _, q in sorted(on)]
	return out


def folded(bm, hinge, shape, level):
	# A flat sheet of the deck cut along the round-down's folds and each of its
	# points laid at level(x, z). The folds between two plates are cut in the
	# plates alone: carried on, one ran the length of the flat deck
	import bmesh
	for a, b, between in shape["folds"]:
		way = Vector((b[0] - a[0], -(b[2] - a[2]), 0)).normalized()
		faces = list(bm.faces)
		if between:
			middle = lambda f: f.calc_center_median() + hinge
			faces = [f for f in faces if shape["height"](middle(f).x, -middle(f).y) < shape["top"] - 1e-4]
		edges = {e for f in faces for e in f.edges}
		vertices = {v for f in faces for v in f.verts}
		key = lambda e: tuple(round(c, 5) for v in sorted((tuple(v.co) for v in e.verts)) for c in v)
		geometry = sorted(vertices, key=lambda v: tuple(v.co)) + sorted(edges, key=key) + faces
		bmesh.ops.bisect_plane(bm, geom=geometry, plane_co=Vector((a[0], -a[2], 0)) - hinge, plane_no=way.cross(UP))
		bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-4)   # a cut through a point the ring already has there
		bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
	for v in bm.verts:
		p = v.co + hinge
		v.co.z = level(p.x, -p.y) - hinge.z


def flight_deck():
	# The flight deck: its top (`deck`, the painted texture), its edge plate
	# (`deck_skirt`) and the underside of its overhang (`deck_underside`). The
	# elevators' platforms are their own nodes, so the outline leaves them out.
	# Where the deck folds down to its aft edge (deck.round) the top and the
	# underside are cut along the folds and laid down with them, and the edge
	# plate follows
	d = LAYOUT["deck"]
	top, bottom = d["height"], d["height"] - d["thickness"]
	outline = d["outline"]
	shape = round_down(d)
	ring = rounded_ring(outline if area(outline) < 0 else outline[::-1], shape)
	n = len(ring)
	node("deck", mesh=([at(x, top, z) for x, z in ring], [tuple(range(n))], ["deck"]))
	data = NODES["deck"].data
	bm = bmesh.new()
	bm.from_mesh(data)
	bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY", ngon_method="BEAUTY")
	# the blast deflectors' openings: the top cut along each one's four sides
	# and the faces inside left out, so a raised panel shows its pit; before
	# the round-down, which lowers the cuts' new points to its curve with the rest
	cut = HINGES["deck"]
	for c in LAYOUT.get("catapults", []):
		if not c.get("deflector"):
			continue
		corner, edge, aft, width, depth = opening(c, top)
		quad = [corner, corner + edge * width, corner + edge * width + aft * depth, corner + aft * depth]
		for a, b in zip(quad, quad[1:] + quad[:1]):
			bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), plane_co=a - cut, plane_no=(b - a).cross(UP).normalized())
		bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-4)
		middle = lambda f: f.calc_center_median() + cut - corner
		inside = [f for f in bm.faces if 0 < middle(f).dot(edge) < width and 0 < middle(f).dot(aft) < depth]
		bmesh.ops.delete(bm, geom=inside, context="FACES")
	if shape:
		folded(bm, HINGES["deck"], shape, shape["height"])
	bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
	bm.to_mesh(data)
	bm.free()
	painted("deck")
	sides = [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
	height = shape["height"] if shape else (lambda x, z: top)
	foot = shape["foot"] if shape else (lambda x, z: bottom)
	vertices = [at(x, height(x, z), z) for x, z in ring] + [at(x, foot(x, z), z) for x, z in ring]
	node("deck_skirt", mesh=(vertices, sides, ["grey"] * len(sides)))
	node("deck_underside", mesh=([at(x, bottom, z) for x, z in ring[::-1]], [tuple(range(n))], ["grey"]))
	if shape:
		data = NODES["deck_underside"].data
		bm = bmesh.new()
		bm.from_mesh(data)
		bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY", ngon_method="BEAUTY")
		folded(bm, HINGES["deck_underside"], shape, shape["foot"])
		bm.to_mesh(data)
		bm.free()
	for name, (x, z) in d.get("marks", {}).items():
		MARKS[f"deck_{name}"] = (at(x, height(x, z), z), "deck")
	CURVES["deck_edge"] = ([at(x, height(x, z), z) for x, z in rounded_ring(outline, shape)], "deck")


def painted(name):
	# UVs on a node's faces that wear the deck's paint, from their places at
	# rest: u runs stern to bow across the texture's x extent, v from
	# starboard (0) to port (1), so the image reads as the deck seen from
	# above with the bow to the right
	(x0, x1), (z0, z1) = LAYOUT["deck"]["texture"]["x"], LAYOUT["deck"]["texture"]["z"]
	obj = NODES[name]
	data = obj.data
	index = [i for i, m in enumerate(data.materials) if m.name == "deck"]
	uv = data.uv_layers.new(name="deck")
	for polygon in data.polygons:
		for loop in polygon.loop_indices:
			co = HINGES[name] + data.vertices[data.loops[loop].vertex_index].co
			x, z = co.x, -co.y
			uv.data[loop].uv = ((x - x0) / (x1 - x0), (z1 - z) / (z1 - z0)) if polygon.material_index in index else (0, 0)


def side_name(e):
	# an entry's side, "starboard" or "port", given by name or by sign
	return "starboard" if e["side"] in ("starboard", 1) else "port"


def well(e):
	# An elevator's well (layout.elevators' well: the rails the platform runs
	# on, their x at the hull side), in plan as [x, |z|] corners from aft:
	# its aft end at the deck's edge, the hull side between the rails along
	# the platform's inboard edge (the mean |z| of its inboard corners, or the
	# wall's own, well.wall, where it stands clear of the platform), its
	# forward end at the deck's edge; each end parallel to the platform's own,
	# moved as far as its rail is from the platform's inboard corner, and on
	# by half its rail's width (well.rail), the rail standing on the wall
	# against the end. None without one
	w = e.get("well")
	if not w:
		return None
	corners = sorted(e["outline"], key=lambda p: abs(p[1]))
	inboard, outboard = sorted(corners[:2]), sorted(corners[2:])
	z = w.get("wall", sum(abs(p[1]) for p in inboard) / 2)
	half = w.get("rail", {}).get("width", 0.0) / 2
	aft, forward = w["rails"][0] - half, w["rails"][1] + half
	plan = [(outboard[0][0] + aft - inboard[0][0], abs(outboard[0][1])), (aft, z), (forward, z),
		(outboard[1][0] + forward - inboard[1][0], abs(outboard[1][1]))]
	# an end measured (well.ends: its x at the platform's inboard edge and at
	# the deck's edge) stands where it was measured, square across the ship or
	# slanted as it is, clear of the rail beside it
	ends = w.get("ends", {})
	if "aft" in ends:
		plan[1], plan[0] = (ends["aft"][0], z), (ends["aft"][1], plan[0][1])
	if "forward" in ends:
		plan[2], plan[3] = (ends["forward"][0], z), (ends["forward"][1], plan[3][1])
	return plan


def elevators():
	# Each deck-edge elevator's platform, a node sliding down its trunk to the
	# hangar deck (well.hangar, the deck the platform's top comes down to).
	# Decision 14 keeps them at deck level, so nothing drives them yet. Each
	# rail's foot at the hangar deck is a landmark on the hull
	d = LAYOUT["deck"]
	for e in LAYOUT.get("elevators", []):
		name = f"elevator_{e['number']}"
		top = d["height"]
		x = sum(p[0] for p in e["outline"]) / len(e["outline"])
		z = sum(p[1] for p in e["outline"]) / len(e["outline"])
		# its top the deck's, its underside and edges the plating's grey,
		# weathered with the hull (layout.weathering)
		node(name, hinge=at(x, top, z), mesh=slab(e["outline"], top, top - e["thickness"], ("deck", "grey", "grey")))
		painted(name)
		hangar = e["well"]["hangar"]
		joint(name, UP, Vector(), DOWN, "none yet (decision 14)", [[0, 0], [1, round(top - hangar, 4)]], motion="slide")
		for i, (px, pz) in enumerate(e["outline"]):
			MARKS[f"{name}_corner_{i + 1}"] = (at(px, top, pz), name)
		sign = 1 if side_name(e) == "starboard" else -1
		z = well(e)[1][1]
		for end, px in zip(("aft", "forward"), e["well"]["rails"]):
			MARKS[f"well_{e['number']}_{end}"] = (at(px, hangar, sign * z), "hull")


def catapults():
	# Each catapult's shuttle (sliding forward along its track from battery)
	# and its blast deflector (hinged at its forward edge, rising behind the
	# jet). Their shapes are the photos' (layout.fittings); their places the
	# deck plan's.
	fittings = LAYOUT["fittings"]
	top = LAYOUT["deck"]["height"]
	pits = []
	for c in LAYOUT.get("catapults", []):
		number = c["number"]
		(ax, az), (fx, fz) = c["track"]
		along = (at(fx, top, fz) - at(ax, top, az)).normalized()
		across = UP.cross(along).normalized()
		battery = at(c["battery"][0], top, c["battery"][1])
		s = fittings["shuttle"]
		name = f"catapult_{number}_shuttle"
		node(name, hinge=battery, mesh=box(battery, along, across, s["length"], s["width"], s["height"], top=s.get("top", 1.0)))
		joint(name, along, Vector(), along, "the flight core's launch", [[0, 0], [1, c["stroke"]]], motion="slide")
		MARKS[f"{name}_top"] = (battery + UP * s["height"], name)
		if c.get("deflector"):
			pits += deflector(c, number, top)
	if pits:
		node("pits", mesh=merge(pits))


def opening(c, top):
	# The opening a catapult's blast deflector lies flush in (layout.catapults
	# .deflector: its forward edge's two ends, square to the ship rather than
	# to the track, and its depth aft of it), inside the deck's yellow band:
	# its forward corner at the first end, unit vectors along the edge and
	# aft, its width and its depth
	f = c["deflector"]
	ends = [at(p[0], top, p[1]) for p in f["hinge"]]
	edge = (ends[1] - ends[0]).normalized()
	aft = UP.cross(edge).normalized()
	if aft.dot(FORWARD) > 0:
		aft = -aft
	return ends[0], edge, aft, (ends[1] - ends[0]).length, f["depth"]


def knee(b, a, crank, rod, side):
	# Where a crank from b and a rod to a meet, (u, v) in a deflector's
	# section, on the side of the line b-a that `side` (1 or -1) names
	d = math.dist(b, a)
	assert abs(crank - rod) <= d <= crank + rod, "the deflector's linkage reaches its panel"
	e = ((a[0] - b[0]) / d, (a[1] - b[1]) / d)
	x = (crank * crank - rod * rod + d * d) / (2 * d)
	h = math.sqrt(max(crank * crank - x * x, 0.0))
	return (b[0] + x * e[0] - side * h * e[1], b[1] + x * e[1] + side * h * e[0])


def deflector(c, number, top):
	# A catapult's blast deflector (layout.fittings.deflector): a panel hinged
	# at the forward edge of its opening, inside the deck's yellow band, lying
	# flush in it and rising behind a jet on the catapult. Its face (the top
	# lowered, the jet's side raised) is `modules` modules across and `rows`
	# rows of tiles in the deck's paint, `groove` apart over a darker plate
	# `face` thick; its back a grid of ribs, `cells` cells across each module,
	# to its `thickness`; its free edge striped red and white, a lug at each
	# module's middle. Two struts a module, each a crank from a bearing in the
	# pit and a rod to the panel's back (the catapult's deflector.linkage: the
	# crank's pivot in the panel's section, the two lengths), follow its angle
	# through their keys: all the cranks one node, all the rods another, hung
	# from it. Returns the pit's pieces: its walls, its floor and the bearings
	k = LAYOUT["fittings"]["deflector"]
	corner, edge, aft, width, depth = opening(c, top)
	gap = k["clearance"]
	across, high, out = k["lug"]
	thick, face, groove = k["thickness"], k["face"], k["groove"]
	W, D = width - 2 * gap, depth - 2 * gap - out
	origin = corner + edge * gap + aft * gap
	axes = (aft, edge, UP)

	def p(u, v, w):
		# a point in the panel's section, at rest: u aft of the hinge, v up
		# from the deck, w along the hinge from its first end
		return origin + aft * u + UP * v + edge * w

	name = f"catapult_{number}_deflector"
	modules, rows, cells = k["modules"], k["rows"], k["cells"]
	pieces = []
	# the face's tiles in the deck's paint, sunk `sink` into the plate
	sink = 0.05
	for m in range(modules):
		for r in range(rows):
			u0, u1 = r * D / rows + groove / 2, (r + 1) * D / rows - groove / 2
			w0, w1 = m * W / modules + groove / 2, (m + 1) * W / modules - groove / 2
			vertices, faces, paints = cuboid(p((u0 + u1) / 2, -sink / 2, (w0 + w1) / 2), axes, (u1 - u0, w1 - w0, sink))
			paints[1] = "deck"
			pieces.append((vertices, faces, paints))
	# the plate, in the grooves, and the back's ribs: the grooves' floors and
	# the back's cells between its ribs the plating's grey, which the
	# weathering's occlusion shades
	vertices, faces, paints = cuboid(p(D / 2, -(face + sink) / 2, W / 2), axes, (D, W, face - sink))
	pieces.append((vertices, faces, paints))
	rib = k["rib"]
	# each rib ending half a rib short of the panel's edge, inside the rib
	# that runs along the edge (ending at the edge, its end lay in that rib's
	# outer face's plane), and the ribs across the rows RIBBED deeper than
	# those along them (as deep, their backs met in one plane at every
	# crossing): so nothing of one lies in another's face, for the depth
	# buffer to draw through each other
	for j in range(modules * cells + 1):
		w = min(max(j * W / (modules * cells), rib / 2), W - rib / 2)
		pieces.append(cuboid(p(D / 2, -(face + thick) / 2, w), axes, (D - rib, rib, thick - face)))
	for i in range(rows + 1):
		u = min(max(i * D / rows, rib / 2), D - rib / 2)
		pieces.append(cuboid(p(u, -(face + thick + RIBBED) / 2, W / 2), axes, (rib, W - rib, thick - face + RIBBED)))
	# the free edge's stripes, leaning 45 degrees across the plate's edge, a
	# little under the face so that lowered they stay in the gap's shadow
	pitch, band = k["stripe"], face - sink
	for i in range(int(W / pitch) + 2):
		w0 = i * pitch - band
		quad = [(-face, w0), (-face, w0 + pitch), (-sink, w0 + pitch + band), (-sink, w0 + band)]
		quad = [p(D, v, min(max(w, 0.0), W)) for v, w in quad]
		if (quad[1] - quad[0]).length < 1e-3 and (quad[2] - quad[3]).length < 1e-3:
			continue
		slab = quad + [q + aft * 0.006 for q in quad]
		pieces.append((slab, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], ["red" if i % 2 else "white"] * 6))
	# a lug at each module's middle, standing out of the free edge
	for m in range(modules):
		pieces.append(cuboid(p(D + out / 2, -high / 2 - 0.01, (m + 0.5) * W / modules), axes, (out, across, high), "brown"))
	# the struts: a pair a module, each side of its middle, and the fitting
	# on the back each rod pins to
	lk, own = k["linkage"], c["deflector"]["linkage"]
	a, (bu, bv) = lk["attach"] * D, own["pivot"]
	crank, rod, side = own["crank"], own["rod"], lk["bend"]
	struts = [(m + 0.5) * W / modules + sign * lk["spread"] * W for m in range(modules) for sign in (-1, 1)]
	for w in struts:
		pieces.append(cuboid(p(a, -thick - 0.04, w), axes, (0.22, 0.18, 0.08)))
	node(name, hinge=p(0, 0, W / 2), mesh=merge(pieces))
	painted(name)
	# its angle through its raise, as measured (fittings.deflector.motion: the
	# raise's time, and each share of that time's share of the angle): keys in
	# seconds into it, which a lowering runs back along, as the same orifice
	# meters the cylinders both ways
	angle = math.radians(k["angle"])
	motion = k["motion"]
	keys = [[round(s * motion["time"], 3), round(angle * a, 4)] for s, a in motion["keys"]]
	joint(name, edge, aft, UP, "raised behind a jet on the catapult: seconds into its raise, lowered back along them", keys)

	# the linkage through the panel's travel: where its back's fitting is,
	# and where the crank and the rod meet
	def attach(th):
		return (a * math.cos(th) + thick * math.sin(th), a * math.sin(th) - thick * math.cos(th))

	steps = [angle * i / lk["keys"] for i in range(lk["keys"] + 1)]
	knees = [knee((bu, bv), attach(th), crank, rod, side) for th in steps]
	turn = lambda q, o: math.atan2(q[1] - o[1], q[0] - o[0])
	first = (turn(knees[0], (bu, bv)), turn(attach(0), knees[0]))
	keys = {"crank": [], "rod": []}
	lowest = bv
	for th, kn in zip(steps, knees):
		phi = turn(kn, (bu, bv)) - first[0]
		psi = turn(attach(th), kn) - first[1]
		keys["crank"].append([round(th, 4), round(phi, 4)])
		keys["rod"].append([round(th, 4), round(psi - phi, 4)])
		lowest = min(lowest, kn[1])
	size_crank, size_rod = lk["sizes"]
	pit = k["pit"]
	assert -lowest + size_crank < pit < LAYOUT["deck"]["thickness"], "the linkage clears the pit's floor, the pit inside the deck"
	k0, a0 = knees[0], attach(0)
	assert max(k0[1], bv) + size_crank * 0.7 < -thick, "lowered, the linkage (its bearing's boss too) lies under the panel"
	cranks, rods = [], []
	for w in struts:
		cranks.append(bar(exported(p(bu, bv, w)), exported(p(k0[0], k0[1], w)), size_crank, "white"))
		cranks.append(cuboid(p(bu, bv, w), axes, (size_crank * 1.4, size_crank * 1.4, size_crank * 1.4), "white"))
		rods.append(bar(exported(p(k0[0], k0[1], w)), exported(p(a0[0], a0[1], w)), size_rod, "white"))
		rods.append(cuboid(p(k0[0], k0[1], w), axes, (size_crank * 1.5, size_crank * 1.5, size_crank * 1.5), "white"))
	for part, mesh, pivot, parent in (("crank", cranks, p(bu, bv, W / 2), None), ("rod", rods, p(k0[0], k0[1], W / 2), f"{name}_crank")):
		node(f"{name}_{part}", parent=parent, hinge=pivot, mesh=merge(mesh))
		joint(f"{name}_{part}", edge, aft, UP, f"follows {name}", keys[part], follows=name)

	# the pit: its walls from the deck down, its floor, and a bearing under
	# each crank's pivot
	def q(u, v, w):
		return corner + aft * u + UP * v + edge * w

	# walls and floor wound to face into the pit, the side the weathering's
	# occlusion is baked from: the walls the plating's grey, the floor dark
	walls = [[q(0, 0, 0), q(0, 0, width), q(0, -pit, width), q(0, -pit, 0)],
		[q(0, 0, width), q(depth, 0, width), q(depth, -pit, width), q(0, -pit, width)],
		[q(depth, 0, width), q(depth, 0, 0), q(depth, -pit, 0), q(depth, -pit, width)],
		[q(depth, 0, 0), q(0, 0, 0), q(0, -pit, 0), q(depth, -pit, 0)]]
	found = [(quad[::-1], [(0, 1, 2, 3)], ["grey"]) for quad in walls]
	found.append(([q(depth, -pit, 0), q(depth, -pit, width), q(0, -pit, width), q(0, -pit, 0)], [(0, 1, 2, 3)], ["dark"]))
	for w in struts:
		found.append(cuboid(p(bu, (bv - pit) / 2, w), axes, (size_crank * 1.2, size_crank * 1.6, bv + pit)))
	return found


def consoles():
	# The catapults' integrated control stations (ICCS): each a cab sunk in the
	# surface it sits in (`top`, the deck's unless given) and rising `rise` out
	# of it while its catapults are manned. Its lid is the layout's `outline`,
	# a plate `lid` thick whose top wears the deck's paint (stowed, that top
	# lies under the surface, STOWED or as far as the lid's size needs); under
	# it a darker tier `tier` deep, set in
	# by as much; then the body, its faces leaning in from its foot (`inset[0]`
	# inside the outline) to its top (`inset[1]`), `panes` windows in each face
	# (a count a side, from the outline's first corner) in frames `frame`
	# wide; and under its foot a skirt `skirt` deep, which stays below the
	# surface when it is raised
	k = LAYOUT["fittings"]["console"]
	for c in LAYOUT.get("consoles", []):
		surface = c.get("top", LAYOUT["deck"]["height"])
		lid, tier = c.get("lid", k["lid"]), c.get("tier", k["tier"])
		# stowed as far under the surface as its lid's size needs for the
		# game's depth buffer to keep the two apart from afar (depth.py)
		xs, zs = [p[0] for p in c["outline"]], [p[1] for p in c["outline"]]
		stowed = max(STOWED, 1.1 * needed(min(max(xs) - min(xs), max(zs) - min(zs))))
		travel = c["rise"] + stowed
		# its heights at rest: raised, less the travel
		top = surface - stowed
		foot = surface - travel
		head = top - lid - tier
		vertices, faces, paints = prism(c["outline"], top - lid, top)
		paints[0] = "deck"   # prism()'s first face is its top
		pieces = [(vertices, faces, paints)]
		if tier > 0:
			pieces.append(prism(inset(c["outline"], tier), head, top - lid, paint="dark"))
		low, high = inset(c["outline"], c["inset"][0]), inset(c["outline"], c["inset"][1])
		pieces += [prism(low, foot, head, upper=high), prism(low, foot - k["skirt"], foot)]
		cx, cz = sum(p[0] for p in low) / len(low), sum(p[1] for p in low) / len(low)
		n = len(low)
		for i, count in enumerate(c.get("panes", [1] * n)):
			if not count:
				continue
			# the face's corners: A and B at its foot, C above B and D above A
			A, B = Vector((low[i][0], foot, low[i][1])), Vector((low[(i + 1) % n][0], foot, low[(i + 1) % n][1]))
			C, D = Vector((high[(i + 1) % n][0], head, high[(i + 1) % n][1])), Vector((high[i][0], head, high[i][1]))
			normal = (B - A).cross(D - A).normalized()
			if normal.dot(Vector(((A.x + B.x) / 2 - cx, 0, (A.z + B.z) / 2 - cz))) < 0:
				normal = -normal   # outward
			span, rake = (B - A).length, (D - A).length
			sa, ta = k["frame"] / span, k["frame"] / rake
			width = (1 - 2 * sa - (count - 1) * sa) / count
			point = lambda s, t: (A + (B - A) * s) * (1 - t) + (D + (C - D) * s) * t + normal * 0.005
			for j in range(count):
				s0 = sa + j * (width + sa)
				corners = [point(s0, ta), point(s0 + width, ta), point(s0 + width, 1 - ta), point(s0, 1 - ta)]
				pieces.append(plate([list(q) for q in corners], list(normal), 0.02, "glass"))
		name = f"catapult_console_{c['name']}"
		node(name, hinge=at(cx, foot, cz), mesh=merge(pieces))
		painted(name)
		joint(name, UP, Vector(), UP, "raised while its catapults are manned", [[0, 0], [1, round(travel, 4)]], motion="slide")


def arresting():
	# The arresting gear's deck fittings: each pendant's round sheaves, raised
	# while it is rigged and sinking under the deck when it is not; the leaf-spring
	# supports under it, which a wheel or the hook presses flat; and the
	# barricade's stanchions, lying in their trays under the deck and rising about
	# their heads. The pendants themselves are the engine's, drawn between
	# their ends (decision 25).
	landing = LAYOUT.get("landing", {})
	fittings = LAYOUT["fittings"]
	top = LAYOUT["deck"]["height"]
	(ax, az), (fx, fz) = landing.get("line", [[0, 0], [1, 0]])
	along = (at(fx, top, fz) - at(ax, top, az)).normalized()
	across = UP.cross(along).normalized()
	# the sheaves in their own white where the facts give it, their arms in theirs
	paint = "grey"
	if "colour" in fittings.get("sheave", {}):
		COLOURS["sheave"] = tuple(linear(c) for c in fittings["sheave"]["colour"]) + (1,)
		paint = "sheave"
	arm = fittings.get("sheave", {}).get("arm")
	if arm and "colour" in arm:
		COLOURS["arm"] = tuple(linear(c) for c in arm["colour"]) + (1,)
	for sheave in landing.get("sheaves", []):
		k = fittings["sheave"]
		base = plan(sheave["centre"])
		name = sheave["name"].replace("_port", "_sheave_port").replace("_starboard", "_sheave_starboard")
		vertices, faces = primitive(lambda bm: bmesh.ops.create_cone(bm, cap_ends=True,
			segments=16, radius1=k["diameter"] / 2, radius2=k["diameter"] / 2, depth=k["height"],
			matrix=Matrix.Translation(base + UP * (k["height"] / 2))))
		pieces = [(vertices, faces, [paint] * len(faces))]
		mark = k.get("triangle")
		if mark:
			# a triangle painted on the drum's side facing its wire, inboard
			# (fittings.sheave.triangle): its base `width` wide along the top
			# edge, its apex at the foot, standing just off the side
			side = -1 if name.endswith("_port") else 1
			# (its own names: `along` is the landing line's, which the supports below use)
			inward, fore = at(0, 0, -side) - at(0, 0, 0), at(1, 0, 0) - at(0, 0, 0)
			r = k["diameter"] / 2 + 0.002
			top, foot = base + UP * (k["height"] - 0.005), base + UP * 0.01
			corners = [top + inward * r + fore * mark["width"] / 2, top + inward * r - fore * mark["width"] / 2, foot + inward * r]
			pieces.append((corners, [(0, 1, 2) if side < 0 else (0, 2, 1)], [mark.get("paint", "red")]))
		# its arm rides on it, so sinks with it: the barricade's, flush and
		# unrigged, have none
		if arm and "arm" in sheave:
			pieces += sheave_arm(sheave, arm)
		node(name, hinge=base + UP * k["height"], mesh=merge(pieces))
		joint(name, DOWN, Vector(), DOWN, "its wire's: sunk under the deck while the wire is not rigged", [[0, 0], [1, round(k["height"] + STOWED, 4)]], motion="slide")
	for support in landing.get("supports", []):
		k = fittings["support"]
		base = plan(support["centre"])
		name = f"wire_{support['wire']}_support_{support['number']}"
		node(name, hinge=base + UP * k["height"], mesh=box(base, along, across, k["length"], k["width"], k["height"]))
		joint(name, DOWN, Vector(), DOWN, "pressed flat by a wheel or the hook; nothing drives it yet", [[0, 0], [1, round(k["height"] + STOWED, 4)]], motion="slide")
	for stanchion in landing.get("barricade", {}).get("stanchions", []):
		k = fittings["stanchion"]
		hinge, tip = plan(stanchion["hinge"]), plan(stanchion["tip"])
		run = tip - hinge
		name = f"barricade_{stanchion['side']}"
		# stowed: its top just under the deck's
		node(name, hinge=hinge, mesh=box(hinge + run / 2 + DOWN * (k["thickness"] + STOWED), run, UP.cross(run), run.length, k["width"], k["thickness"]))
		joint(name, UP.cross(run), run, UP, "none yet: rigged for a barricade arrestment", [[0, 0], [1, round(math.pi / 2, 4)]])


def hull2d(points):
	# The convex hull of plan points [(u, v), ...], anticlockwise (Andrew's
	# monotone chain)
	points = sorted(set(points))

	def turn(o, a, b):
		return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

	lower, upper = [], []
	for q in points:
		while len(lower) >= 2 and turn(lower[-2], lower[-1], q) <= 0:
			lower.pop()
		lower.append(q)
	for q in reversed(points):
		while len(upper) >= 2 and turn(upper[-2], upper[-1], q) <= 0:
			upper.pop()
		upper.append(q)
	return lower[:-1] + upper[:-1]


def hatches():
	# The small hatch covers' hardware (fittings.hatch): on each cover
	# (`covers`: its centre [x, z], `length` along its heading `angle`,
	# degrees from forward toward starboard, `width` across), barrel hinges
	# lying along its outboard edge at the shares `hinge.at` of its length,
	# and a handle along its inboard edge at `handle.at`, standing
	# `handle.height` over the deck on two feet; in `paint` (the node
	# `hatches`)
	import numpy as np
	k = LAYOUT.get("fittings", {}).get("hatch")
	if not k:
		return
	deck = LAYOUT["deck"]["height"]
	hinge, handle, paint = k["hinge"], k["handle"], k.get("paint", "panel")
	pieces = []
	for c in k["covers"]:
		(cx, cz), a = c["centre"], math.radians(c["angle"])
		along, across = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
		out = across if across[1] * cz > 0 else -across   # toward the ship's side
		centre = np.array([cx, cz])
		for share in hinge["at"]:
			middle = centre + along * c["length"] * (share - 0.5) + out * (c["width"] / 2 - hinge["diameter"] / 2)
			ends = [middle - along * hinge["length"] / 2, middle + along * hinge["length"] / 2]
			pieces.append(bar(*[[e[0], deck + hinge["diameter"] / 2, e[1]] for e in ends], hinge["diameter"], paint))
		middle = centre + along * c["length"] * (handle["at"] - 0.5) - out * (c["width"] / 2 - handle["inset"])
		ends = [middle - along * handle["length"] / 2, middle + along * handle["length"] / 2]
		pieces.append(bar(*[[e[0], deck + handle["height"], e[1]] for e in ends], handle["size"], paint))
		for e, way in zip(ends, (1, -1)):
			q = e + along * way * handle["size"] / 2
			pieces.append(bar([q[0], deck - 0.005, q[1]], [q[0], deck + handle["height"], q[1]], handle["size"] * 0.9, paint))   # inside the bar's own faces
	node("hatches", mesh=merge(pieces))


def sheave_arm(sheave, k):
	# The fitting forward of a rigged sheave (fittings.sheave.arm, each
	# sheave's arm): a steel bar, a wedge whose top falls from under its head
	# to a thin end on the deck, and its head beside the housing's outboard
	# side, a plate lying on the bar's root over a block, a pin through both.
	# Its line runs from the housing's centre, turned arm.angle outboard of
	# forward; the bar's middle lies arm.offset outboard of that line, from
	# k.root along it to its rounded end at arm.length, its top at the heights
	# arm.profile gives along it, its width k.width's; the plate's top at
	# arm.top. Positions in the fitting are [along, outboard] from the
	# housing's centre, heights above the deck. Returns pieces for merge()
	arm = sheave["arm"]
	(cx, cz), turn = sheave["centre"], math.radians(arm["angle"])
	offset, length = arm["offset"], arm["length"]
	side = -1 if sheave["name"].endswith("_port") else 1   # outboard: port is -z
	a = (math.cos(turn), side * math.sin(turn))
	o = (-math.sin(turn), side * math.cos(turn))
	deck = LAYOUT["deck"]["height"]
	paint = "arm" if "colour" in k else "dark"
	bottom = deck - STOWED / 2   # sunk a little: on the deck's top it fought it for the pixels

	def place(u, v):
		return [cx + u * a[0] + v * o[0], cz + u * a[1] + v * o[1]]

	def along(u, keys):
		# keys [[along, value], ...] read piecewise linearly, held at the ends
		if u <= keys[0][0]:
			return keys[0][1]
		for (u0, v0), (u1, v1) in zip(keys, keys[1:]):
			if u <= u1:
				return v0 + (v1 - v0) * (u - u0) / (u1 - u0)
		return keys[-1][1]

	# the head: a plate, its inboard edge an arc clear of the rim, then its
	# corners (moved by the arm's own head.shift, [along, outboard], where its
	# photo puts its head elsewhere), lying on the bar's root; under it a dark
	# block to the deck, set in from the plate's edges, all the photos show
	# there being shadow
	h = k["head"]
	du, dv = arm.get("head", {}).get("shift", [0.0, 0.0])
	steps = 6
	arc = [math.radians(h["to"] + (h["from"] - h["to"]) * i / steps) for i in range(steps + 1)]
	plan = [(h["inner"] * math.cos(b), h["inner"] * math.sin(b)) for b in arc] + [(u + du, v + dv) for u, v in h["outline"]]
	underside = deck + arm["top"] - h["thickness"]
	pieces = [slab([place(u, v) for u, v in plan], deck + arm["top"], underside, (paint,) * 3),
		slab([place(u, v) for u, v in inset(hull2d(plan), h["inset"])], underside, bottom, ("dark",) * 3)]
	# the pin, and its nut on top
	p = place(k["pin"]["at"][0] + du, k["pin"]["at"][1] + dv)
	rise = deck + arm["top"] + k["pin"]["height"]
	nut, tall = k["pin"]["nut"]
	pieces.append(tube([p[0], deck + arm["top"], p[1]], [p[0], rise, p[1]], k["pin"]["diameter"] / 2, paint, segments=12))
	pieces.append(tube([p[0], rise, p[1]], [p[0], rise + tall, p[1]], nut / 2, paint, segments=6))
	# the bar: a section at its root, at each of its profile's and its width's
	# knots and where its end's half disc begins, each its two top and two
	# bottom corners; then the half disc to a point
	nose = along(length, k["width"]) / 2
	knots = [u for u, _ in arm["profile"]] + [u for u, _ in k["width"]]
	stations = sorted({k["root"], *(u for u in knots if k["root"] < u < length - nose), length - nose})
	sections = [(u, along(u, k["width"]) / 2) for u in stations]
	sections += [(length - nose + nose * math.sin(math.radians(f)), nose * math.cos(math.radians(f))) for f in (30, 60)]
	vertices = []
	for u, half in sections:
		top = deck + along(u, arm["profile"])
		for v, y in ((offset - half, top), (offset + half, top), (offset - half, bottom), (offset + half, bottom)):
			x, z = place(u, v)
			vertices.append(at(x, y, z))
	x, z = place(length, offset)
	vertices += [at(x, deck + along(length, arm["profile"]), z), at(x, bottom, z)]
	n = len(sections)
	faces = [(0, 2, 3, 1)]   # the root's end
	for i in range(n - 1):
		t, s = 4 * i, 4 * (i + 1)
		faces += [(t, t + 1, s + 1, s), (t + 2, s + 2, s + 3, t + 3), (t, s, s + 2, t + 2), (t + 1, t + 3, s + 3, s + 1)]
	t, tip = 4 * (n - 1), 4 * n
	faces += [(t, t + 1, tip), (t + 2, tip + 1, t + 3), (t, tip, tip + 1, t + 2), (t + 1, t + 3, tip + 1, tip)]
	pieces.append((vertices, faces, [paint] * len(faces)))
	return pieces


def shape(p, frame=None, posts=None):
	# One part of the layout's (layout.island.details, a weapon kind's parts, a
	# mast's fittings) as (vertices, faces, paints), its points in the ship's
	# frame, or carried by `frame` (a matrix on Blender's points) from a
	# kind's own: box {centre, size [x, y, z]}; rounded {centre, size, along
	# (x, y or z), radius}: a box its edges along that axis rounded; cylinder {base, axis and
	# length, or end; radius; segments}; prism {outline, bottom, top, upper:
	# its plan at the top, corner for corner, where its faces slope}; railing
	# {path, height, posts, drop: how far below the path its posts' feet are}:
	# a top and a mid rail and posts; pane {corners, outward}: one sheet of
	# glass, seen from both sides; dish {centre,
	# diameter, facing}: a disc; dome {centre, radius, segments round it}: a sphere; lathe
	# {centre [x, z], profile, radome}: turned about an upright axis (lathe());
	# path {path, size, round, closed}: bars along a line, round ones as
	# cylinders; ladder {bottom, top, along [x, z], width, rungs}: two stiles
	# and rungs; stair {bottom, top, width, railing}: a girder, treads and a
	# railing either side; plate {corners, outward, thickness}: a slab on a
	# face; ring {centre, facing, outer, inner, thickness, sweep}: a flat ring
	# standing out along `facing` (a life ring, a chock's rim; a radius
	# [across, along] for an oval), or with
	# `sweep` [from, to] only that arc of it (a deck circle the deck's edge
	# cuts); turned {centre, axis, profile, closed}: turned about any line
	# (spun()); tyre: a wheel (tyre()); sweep {path, radius}: a round bar
	# along a line (sweep()); rope {path, diameter}: a rope round its sheaves
	# (reeved()); extrusion {plane, profile, along}: a polygon in one of the
	# frame's planes drawn along the third axis; solid {rings, smooth, closed}:
	# lofted ring to ring (lofted()); tray {outline, top, fascia}: a platform's
	# floor within its fascia, open beneath (mast.tray()); flood {at, aim, hooded, size, wide}: a
	# floodlight on its yoke (mast.flood()); pierced {origin, across, points,
	# holes, thickness}: an upright plate with holes through it (section()). The vehicles' kinds and the
	# island's fittings keep the smooth marks round ones give their faces
	paint = p.get("paint", "rail" if p["kind"] in ("railing", "ladder") else "grey")
	kind = p["kind"]
	if kind == "box":
		# cuboid() winds it outward: drawn round the ship's plan here, as
		# Blender's turns it, it came out inside out, which tidy() undid only
		# for a box standing alone (a balcony welded to its struts stayed so)
		(cx, cy, cz), (sx, sy, sz) = p["centre"], p["size"]
		origin = at(0, 0, 0)
		piece = cuboid(at(cx, cy, cz), (at(1, 0, 0) - origin, at(0, 1, 0) - origin, at(0, 0, 1) - origin), (sx, sy, sz), paint)
	elif kind == "rounded":
		# a box whose four edges along `along` (x, y or z) are rounded off at
		# `radius`: its section across that axis rounded, drawn the box's
		# length along it
		c, s = Vector(p["centre"]), Vector(p["size"])
		k = "xyz".index(p["along"])
		i, j = [n for n in range(3) if n != k]
		u, w, a = Vector([0, 0, 0]), Vector([0, 0, 0]), Vector([0, 0, 0])
		u[i], w[j], a[k] = s[i] / 2, s[j] / 2, s[k] / 2
		foot = c - a
		round_section = rounded([list(foot - u - w), list(foot + u - w), list(foot + u + w), list(foot - u + w)], p["radius"], p.get("steps", 3))
		piece = sheet(round_section, list(a), s[k], paint)
	elif kind in ("cylinder", "dish"):
		if kind == "dish":
			radius, length = p["diameter"] / 2, 0.12
			facing = Vector(p.get("facing", [-1, 0, 0])).normalized()
			a = Vector(p["centre"]) - facing * (length / 2)
			b = a + facing * length
		else:
			radius = p["radius"]
			a = Vector(p["base"])
			b = Vector(p["end"]) if "end" in p else a + Vector(p["axis"]).normalized() * p["length"]
		a, b = at(*a), at(*b)
		turn = Vector((0, 0, 1)).rotation_difference((b - a).normalized()).to_matrix().to_4x4()
		place = Matrix.Translation((a + b) / 2) @ turn
		vertices, faces = primitive(lambda bm: bmesh.ops.create_cone(bm, cap_ends=True, segments=p.get("segments", 12), radius1=radius,
			radius2=radius, depth=(b - a).length, matrix=place))
		piece = (vertices, faces, [paint] * len(faces), [len(f) == 4 for f in faces])
	elif kind == "lathe":
		piece = lathe(p["centre"], p["profile"], p.get("radome"), p.get("segments", 48), paint)
	elif kind == "pane":
		vertices = [at(*c) for c in p["corners"]]
		if (vertices[1] - vertices[0]).cross(vertices[2] - vertices[1]).dot(at(*p["outward"]) - at(0, 0, 0)) < 0:
			vertices = vertices[::-1]
		piece = (vertices, [tuple(range(len(vertices)))], [paint])
	elif kind == "plate":
		piece = plate(p["corners"], p["outward"], p.get("thickness", 0.03), paint)
	elif kind == "path":
		points = p["path"] + (p["path"][:1] if p.get("closed") else [])
		size = p["size"]
		if p.get("round"):
			piece = merge([shape({"kind": "cylinder", "base": a, "end": b, "radius": size / 2, "segments": 6, "paint": paint})
				for a, b in zip(points, points[1:])])
		else:
			# one piece round its corners (swept()), closed where it ends where it began
			looped = p.get("closed") or math.dist(p["path"][0], p["path"][-1]) < 1e-6
			piece = swept(p["path"], size, paint, closed=looped and len(p["path"]) > 2)
	elif kind == "ladder":
		# two stiles `width` apart along the face, a rung every `rungs`
		(x, y, z), top = p["bottom"], p["top"]
		ax, az = p["along"]
		h = p["width"] / 2
		pieces = [bar([x + ax * k * h, y, z + az * k * h], [x + ax * k * h, top, z + az * k * h], 0.06, paint) for k in (-1, 1)]
		count = int((top - y) / p.get("rungs", 0.3))
		for i in range(1, count + 1):
			r = y + i * (top - y) / (count + 1)
			pieces.append(bar([x - ax * h, r, z - az * h], [x + ax * h, r, z + az * h], 0.035, paint))
		piece = merge(pieces)
	elif kind == "stair":
		# a plated stringer along either edge, flat treads every 0.23 m of rise
		# let into them, and a railing on each stringer
		a, b = Vector(p["bottom"]), Vector(p["top"])
		run = Vector((b.x - a.x, 0, b.z - a.z)).normalized()
		out, half, under = Vector((-run.z, 0, run.x)), p["width"] / 2, Vector((0, 1, 0))
		solid = lambda ends, near, far, low, high: shape({"kind": "solid", "paint": p.get("paint", "grey"),
			"rings": [[list(c + out * u + under * v) for u, v in ((near, low), (far, low), (far, high), (near, high))] for c in ends]})
		pieces = [solid((a, b), *sorted((k * half, k * (half - 0.04))), -0.25, 0.05) for k in (-1, 1)]
		count = max(1, round((b.y - a.y) / 0.23))
		for i in range(1, count + 1):
			q = a + (b - a) * (i / count) - run * 0.02
			pieces.append(solid((q - run * 0.11, q + run * 0.11), -half + 0.03, half - 0.03, -0.044, -0.004))   # the last a hair under the floor it meets
		for k in (-1, 1):
			# (one up to a deck stops where its top would stand over `ceiling`)
			high = p.get("railing", 1.0)
			end = a + (b - a) * min(1.0, (p.get("ceiling", b.y + high) - high - a.y) / (b.y - a.y))
			line = [list(c + out * k * (half - 0.02)) for c in (a, end)]
			pieces.append(shape({"kind": "railing", "path": line, "height": p.get("railing", 1.0), "rails": p.get("rails", 2)}, posts=posts))
		piece = merge(pieces)
	elif kind == "prism":
		piece = prism(p["outline"], p["bottom"], p["top"], upper=p.get("upper"), paint=paint)
	elif kind == "ring":
		piece = ring(p["centre"], p["facing"], p["outer"], p["inner"], p.get("thickness", 0.1), p.get("segments", 16), paint, p.get("sweep"))
	elif kind == "dome":
		c, r = at(*p["centre"]), p["radius"]
		n = p.get("segments", 32)
		vertices, faces = primitive(lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=n, v_segments=n // 2, radius=r, matrix=Matrix.Translation(c)))
		piece = (vertices, faces, [paint] * len(faces), [True] * len(faces))
	elif kind == "railing":
		# rails along the path, posts evenly along each straight run from
		# corner to corner, or, where the path is `bent` (one rail bent round a
		# rounded corner's many short runs), evenly along the whole of it
		height, rails, path, drop = p["height"], [], p["path"], p.get("drop", 0.0)
		# each rail one bar along the whole path, mitred (swept()); the
		# posts from a centimetre under the path to the top rail's underside,
		# one at each corner (stand())
		count = p.get("rails", 2)
		for rise, size in [(height, 0.05)] + [(height * k / count, MIDDLE) for k in range(count - 1, 0, -1)]:
			rails.append(swept([[v[0], v[1] + rise, v[2]] for v in path], size, paint))
		mine = []
		for run in ([path] if p.get("bent") else [[a, b] for a, b in zip(path, path[1:])]):
			for q, d in along_line([[v[0], v[2]] for v in run], p.get("posts", 1.5)):
				stand(mine, [q[0], level(run, q) - 0.01 - drop, q[1]], d, posts)
		rails += [bar(foot, [foot[0], foot[1] + 0.01 + drop + height - 0.025, foot[2]], POST, paint, facing=[d[0], 0, d[1]]) for foot, d in mine]
		piece = merge(rails)
	elif kind == "turned":
		piece = spun(p["centre"], p["axis"], p["profile"], p.get("segments", 24), paint, p.get("closed", False))
	elif kind == "solid":
		piece = outward(lofted(p["rings"], paint, p.get("smooth", False), p.get("closed", False)))
	elif kind == "tray":
		piece = shape({**platform_tray(p["outline"], p["top"], p["fascia"]), "paint": paint})
	elif kind == "pierced" and "face" in p:
		# in any plane: `face` its origin and the two directions its points are measured along
		o, u, v = (Vector(w) for w in p["face"])
		n = u.cross(v)
		flat, faces, paints = section([0, 0], [1, 0], [0, 1], [tuple(q) for q in p["points"]], p["thickness"], paint, p["holes"])
		piece = ([at(*(o + u * x + v * y + n * z)) for x, y, z in map(exported, flat)], faces, paints)
	elif kind == "pierced":
		a = p["across"]
		piece = section(p["origin"], a, [-a[1], a[0]], [tuple(q) for q in p["points"]], p["thickness"], paint, p["holes"])
	elif kind == "flood":
		piece = merge_smooth([shape(q) for q in floodlight(p["at"], p["aim"], p.get("hooded", False), p.get("size", 0.35), p.get("wide"), p.get("to"))])
	elif kind == "tyre":
		piece = tyre(p, p.get("paint", "dark"))
	elif kind == "sweep":
		piece = sweep(p["path"], p["radius"], p.get("segments", 8), paint)
	elif kind == "rope":
		piece = sweep(reeved(p["path"]), p["diameter"] / 2, p.get("segments", 6), p.get("paint", "dark"))
	elif kind == "extrusion":
		# a polygon in one of the frame's planes ("xy": profile [[x, y], ...]),
		# drawn from along[0] to along[1] on the third axis
		i, j = "xyz".index(p["plane"][0]), "xyz".index(p["plane"][1])
		k = 3 - i - j
		polygon = []
		for q in p["profile"]:
			v = [0.0, 0.0, 0.0]
			v[i], v[j], v[k] = q[0], q[1], p["along"][0]
			polygon.append(v)
		way = [0.0, 0.0, 0.0]
		way[k] = 1.0
		piece = sheet(polygon, way, p["along"][1] - p["along"][0], paint)
	else:
		raise ValueError(f"part {p.get('name')}: unknown kind {kind}")
	if frame is not None:
		piece = ([frame @ v for v in piece[0]],) + tuple(piece[1:])
	return piece


def ring(centre, facing, outer, inner, thickness, segments, paint, sweep=None):
	# A flat ring round `centre` (ship frame) in the plane square to `facing`,
	# from `inner` to `outer` radius, standing `thickness` out along `facing`;
	# either radius may be [across, along] for an oval: across the level line
	# in its plane, and along the line square to that (up a wall's face). With
	# `sweep` [from, to] (degrees in plan, from forward toward starboard, for a
	# ring facing up) only that arc, its ends closed
	n = Vector(facing).normalized()
	c = Vector(centre)
	spread = lambda radius: (radius, radius) if isinstance(radius, (int, float)) else tuple(radius)
	if sweep is None:
		u = n.cross(Vector((0, 1, 0)) if abs(n.y) < 0.9 else Vector((1, 0, 0))).normalized()
		w = n.cross(u)
		angles = [2 * math.pi * k / segments for k in range(segments)]
		loop = lambda radius: [u * math.cos(a) * spread(radius)[0] + w * math.sin(a) * spread(radius)[1] for a in angles]
	else:
		assert all(isinstance(r, (int, float)) for r in (outer, inner)), "a swept ring is round"
		def direction(degrees):
			d = Vector((math.cos(math.radians(degrees)), 0, math.sin(math.radians(degrees))))
			return (d - n * d.dot(n)).normalized()
		directions = [direction(sweep[0] + (sweep[1] - sweep[0]) * k / segments) for k in range(segments + 1)]
		loop = lambda radius: [d * radius for d in directions]
	count = len(loop(outer))
	points = [at(*(c + n * depth + d)) for depth in (0.0, thickness) for radius in (outer, inner) for d in loop(radius)]
	ring_of = lambda layer, which: layer * 2 * count + which * count   # the first vertex of a loop
	faces = []
	for k in range(segments):
		j = (k + 1) % count
		for a, b in ((ring_of(0, 0), ring_of(0, 1)), (ring_of(1, 0), ring_of(1, 1)), (ring_of(0, 0), ring_of(1, 0)), (ring_of(0, 1), ring_of(1, 1))):
			faces.append((a + k, a + j, b + j, b + k))
	if sweep is not None:
		for k in (0, segments):
			faces.append((ring_of(0, 0) + k, ring_of(0, 1) + k, ring_of(1, 1) + k, ring_of(1, 0) + k))
	return points, faces, [paint] * len(faces)


def rounded(corners, radius, steps=3):
	# A rectangle's corners (ship frame, in order round it) with each rounded
	# off at `radius` (at most half a side), as a polygon
	out = []
	n = len(corners)
	for k in range(n):
		p, a, b = Vector(corners[k]), Vector(corners[k - 1]), Vector(corners[(k + 1) % n])
		r = min(radius, (a - p).length / 2, (b - p).length / 2)
		u, w = (a - p).normalized(), (b - p).normalized()
		middle = p + (u + w) * r
		for i in range(steps + 1):
			t = i / steps * math.pi / 2
			out.append(list(middle - w * r * math.cos(t) - u * r * math.sin(t)))
	return out


def clipped(polygon, low, high):
	# A convex polygon [[x, y], ...] cut to low <= x <= high
	for keep, bound in ((lambda x: x >= low, low), (lambda x: x <= high, high)):
		out = []
		for k, p in enumerate(polygon):
			q = polygon[k - 1]
			if keep(p[0]) != keep(q[0]):
				t = (bound - q[0]) / (p[0] - q[0])
				out.append([bound, q[1] + t * (p[1] - q[1])])
			if keep(p[0]):
				out.append(list(p))
		polygon = out
	return polygon


def rails(xs, wall, side, r, top):
	# A well's two rails (well.rail), each a pair of strips standing in the
	# slot hull() cuts into the well's wall (|z| `wall`) round its x, `width`
	# wide and `slot` deep: each `strip` wide, the two `apart`, standing out
	# of the slot's back to the |z| `face` [at their foot, at their top], from
	# `foot` up to `top`, the deck's underside. Their lowest `rust` metres, where
	# given, wear the red of the rust there, the rest the plating's grey
	foot, back = r["foot"], wall - r["slot"] - 0.02
	out = lambda y: r["face"][0] + (r["face"][1] - r["face"][0]) * (y - foot) / (top - foot)
	pieces = []
	for x in xs:
		for s in (-1, 1):
			a, b = x + s * r["apart"] / 2, x + s * (r["apart"] / 2 + r["strip"])
			levels, paints = [foot - 0.02, foot + r["rust"], top] if "rust" in r else [foot - 0.02, top], ["rust", "grey"] if "rust" in r else ["grey"]
			n = len(levels) - 1
			vertices = [at(u, y, side * z) for y in levels for u, z in ((a, back), (a, out(y)), (b, out(y)), (b, back))]
			faces = [(3, 2, 1, 0), tuple(4 * n + i for i in range(4))] + [(4 * k + i, 4 * k + (i + 1) % 4, 4 * k + 4 + (i + 1) % 4, 4 * k + 4 + i) for k in range(n) for i in range(4)]
			pieces.append(outward((vertices, faces, [paints[0], paints[-1]] + [paint for paint in paints for i in range(4)])))
	return pieces


def sill(s, x0, x1, top, z, side):
	# What stands on a hangar doorway's wall under its sill (well.opening.sill):
	# the `panel` the wall carries there and the `lip` over it, each from x[0]
	# to x[1] and y[0] to y[1] standing `out`; a `comb`, its teeth `tooth`
	# wide at `pitch` from x[0] to x[1], standing `out` [under the sill, at
	# their foot] from the panel, their foot `depth` down from the sill
	# (`top`); and a `fender`, a beam from x[0] to x[1] whose face leans out
	# from out[0] at its foot to out[1] at its head, its forward end slanted
	# back by `slant`, on small `knees` at each x
	outward = (at(0, 0, side) - at(0, 0, 0)).normalized()
	along = at(1, 0, 0) - at(0, 0, 0)
	pieces = []
	for q in (s.get("panel"), s.get("lip")):
		if q:
			(a, b), (low, high) = q["x"], q["y"]
			pieces.append(box(at((a + b) / 2, low, z + side * (q["out"] - 0.05) / 2), along, outward, b - a, q["out"] + 0.05, high - low))
	f = s.get("fender")
	if f:
		(a, b), (low, high), (foot, head) = f["x"], f["y"], f["out"]
		ring = lambda x, slant: [[x - slant, low, z - side * 0.05], [x - slant, low, z + side * foot], [x, high, z + side * head], [x, high, z - side * 0.05]]
		pieces.append(shape({"kind": "solid", "paint": "grey", "rings": [ring(a, 0.0), ring(b, f["slant"])]}))
		for x in f["knees"]:
			pieces.append(shape({"kind": "solid", "paint": "grey", "rings": [[[x + d, low + 0.02, z - side * 0.05], [x + d, low + 0.02, z + side * (foot + 0.06)], [x + d, low - 0.08, z + side * (foot + 0.06)],
				[x + d, low - 0.42, z + side * 0.02], [x + d, low - 0.42, z - side * 0.05]] for d in (-0.08, 0.08)]}))
	comb = s.get("comb")
	if comb:
		(a, b), pitch, tooth = comb["x"], comb["pitch"], comb["tooth"]
		n = int((b - a - tooth) / pitch + 1e-9) + 1
		start = (a + b) / 2 - (n - 1) * pitch / 2
		for k in range(n):
			front = s["panel"]["out"] if "panel" in s else 0.0
			(high, low), foot = comb["out"], top - comb["depth"]
			# (their tops RESTING under the sill's, where the platform, lowered,
			# comes to rest over them: level with it they fought it for the pixels)
			pieces.append(shape({"kind": "solid", "paint": "grey", "rings": [[[x, foot, z + side * (front - 0.01)], [x, foot, z + side * (front + low)],
				[x, top - RESTING, z + side * (front + high)], [x, top - RESTING - 0.012, z + side * (front - 0.01)]] for x in (start + k * pitch - tooth / 2, start + k * pitch + tooth / 2)]}))
	return pieces


def band(outer, inner, facing, thickness, paint):
	# A flat ring between two loops on a face (ship frame, as many points
	# each, in step round it), standing `thickness` out along `facing`
	n = len(outer)
	assert len(inner) == n, "a ring's loops in step"
	out = (at(*facing) - at(0, 0, 0)).normalized() * thickness
	foot = [at(*q) for q in outer] + [at(*q) for q in inner]
	vertices = foot + [v + out for v in foot]
	faces = []
	for k in range(n):
		m = (k + 1) % n
		faces += [(k, m, n + m, n + k), (2 * n + k, 3 * n + k, 3 * n + m, 2 * n + m), (k, 2 * n + k, 2 * n + m, m), (n + k, n + m, 3 * n + m, 3 * n + k)]
	return outward((vertices, faces, [paint] * len(faces)))


def sheet(polygon, outward, thickness, paint):
	# A polygon (ship frame) made a sheet `thickness` thick along `outward`
	n = len(polygon)
	out = Vector(outward).normalized() * thickness
	# round anticlockwise seen from outside, so every face winds outward
	normal = sum(((Vector(a) - Vector(polygon[0])).cross(Vector(b) - Vector(polygon[0])) for a, b in zip(polygon[1:], polygon[2:])), Vector())
	if normal.dot(out) < 0:
		polygon = polygon[::-1]
	vertices = [at(*q) for q in polygon] + [at(*(Vector(q) + out)) for q in polygon]
	faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces, [paint] * len(faces)


def mounted(m):
	# A weapon's mount: its kind's parts carried to its foot, trained (its
	# line of fire from the ship's +x toward +z) and elevated; on a pedestal
	# from below its foot where it has one. In three groups, what is bolted
	# down, what trains and what elevates too, with its trunnion and its
	# muzzles (ship frame; None where its kind has none)
	frame = Matrix.Translation(at(*m["foot"])) @ Matrix.Rotation(-math.radians(m.get("train", 0)), 4, "Z")
	kind = LAYOUT["weapons"]["kinds"][m["kind"]]
	train, elevation, trunnion, muzzles = [], [], None, []
	if "parts" in kind:
		fixed = [shape(p, frame) for p in kind["parts"]]
	else:
		# drawn by arms.py from its kind's sizes, what elevates laid about its trunnion
		drawn = ARMS[m["kind"]](kind)
		place, lay = Matrix.Translation(at(*drawn["trunnion"])), Matrix.Rotation(-math.radians(m.get("elevation", 0)), 4, "Y")
		laid = frame @ place @ lay @ place.inverted()
		square = Matrix.Translation(at(*m["foot"])) @ Matrix.Rotation(-math.radians(90 * round(m.get("train", 0) / 90)), 4, "Z")   # its base stands square to the ship, whichever way it rests
		fixed, train = [shape(p, square) for p in drawn["fixed"]], [shape(p, frame) for p in drawn["train"]]
		elevation = [shape(p, laid) for p in drawn["elevation"]]
		trunnion, muzzles = frame @ at(*drawn["trunnion"]), [laid @ at(*q) for q in drawn["muzzles"]]
	if m.get("pedestal"):
		x, y, z = m["foot"]
		fixed.append(shape({"kind": "cylinder", "base": [x, y - m["pedestal"], z], "axis": [0, 1, 0], "length": m["pedestal"], "radius": 1.0}))
	return fixed, train, elevation, trunnion, muzzles


MOUNTS = []   # the ship file's mounts (weapons())


def weapons():
	# The weapons: what is bolted to the ship one node, `weapons`, and each
	# mount's turning part and the part it lays a node each, on its train axis
	# and its trunnion (claude/plans/air-defences.md, Points file)
	spec = LAYOUT.get("weapons", {})
	still = []
	for m in spec.get("mounts", []):
		fixed, train, elevation, trunnion, muzzles = mounted(m)
		still += fixed
		if not train:
			continue
		name, heading, laid = m["name"], -m.get("train", 0), m.get("elevation", 0)
		travel = {**spec["travel"][m["kind"]], **m.get("travel", {})}   # its own stops, where the ship about it is nearer than the kind's reach
		fire = Vector((math.cos(math.radians(heading)), math.sin(math.radians(heading)), 0.0))
		for part, parent, hinge, pieces, axis, want, (low, high) in (
				("train", None, at(*m["foot"]), train, UP, UP.cross(fire), travel["train"]),
				("elevation", f"{name}_train", trunnion, elevation, UP.cross(fire), UP, [v - laid for v in travel["elevation"]])):
			vertices, faces, paints, smooth = marked(pieces)
			node(f"{name}_{part}", parent=parent, hinge=hinge, mesh=(vertices, faces, paints), smooth=smooth)
			joint(f"{name}_{part}", axis, fire, want, f"degrees from rest, positive {'to port' if part == 'train' else 'muzzle up'}",
				[[v, round(math.radians(v), 6)] for v in (low, high)])
		MOUNTS.append({"name": name, "weapon": m["weapon"], "train": f"{name}_train", "elevation": f"{name}_elevation", "pivot": m["foot"], "trunnion": exported(trunnion),
			"heading": heading, "laid": laid, "muzzles": [exported(q) for q in muzzles],
			"travel": {"train": travel["train"], "elevation": [v - laid for v in travel["elevation"]]}})
	if still:
		vertices, faces, paints, smooth = marked(still)
		node("weapons", mesh=(vertices, faces, paints), smooth=smooth)


def triangles(faces=False):
	# The ship as built: every triangle (ship frame), and the node each is of;
	# with `faces`, also the face of its node's mesh each is cut from
	import numpy as np
	places, owner, of = [], [], []
	bpy.context.view_layer.update()
	for obj in bpy.data.objects:
		if obj.type != "MESH":
			continue
		data = obj.data
		data.calc_loop_triangles()
		of.append(np.empty(len(data.loop_triangles), np.int64))
		data.loop_triangles.foreach_get("polygon_index", of[-1])
		co = np.empty(len(data.vertices) * 3)
		data.vertices.foreach_get("co", co)
		m = np.array(obj.matrix_world)
		co = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
		index = np.empty(len(data.loop_triangles) * 3, np.int64)
		data.loop_triangles.foreach_get("vertices", index)
		places.append(np.stack([co[:, 0], co[:, 2], -co[:, 1]], 1)[index].reshape(-1, 3, 3))
		owner += [obj.name] * (len(index) // 3)
	return (np.concatenate(places), np.array(owner)) + ((np.concatenate(of),) if faces else ())


def firing_lines(places, owner):
	# Each mount's clear lines of fire, measured on the ship as built
	# (tools/firing.py): the lowest elevation it can fire at on each bearing
	import numpy as np
	import firing
	floor, cutouts = LAYOUT["weapons"]["floor"], {m["name"]: m.get("cutouts", []) for m in LAYOUT["weapons"]["mounts"]}
	for m in MOUNTS:
		others = ~np.isin(owner, [m["train"], m["elevation"]])
		m["clear"], struck = raised(m, firing.mount_clear({**m, "tilt": m["laid"]}, firing.Ship(places[others], floor)), places, owner)
		m["clear"] = firing.held(m["clear"], cutouts[m["name"]])
		print(f"{m['name']}: clear on {len(m['clear'])} bearings" + (f"; STRIKES the ship at {struck}" if struck else ""))


def raised(m, lines, places, owner, most=3.0):
	# A mount's clear lines, each raised by up to `most` degrees until its barrel and body pass over what stands by it as well, not only its rounds
	# (a rail inside its muzzle's circle); and the bearings where that is not enough, whose cure is a stop of its own (layout.weapons, `travel`)
	import numpy as np
	from mathutils.bvhtree import BVHTree
	solid = lambda t: BVHTree.FromPolygons(t.reshape(-1, 3).tolist(), [(i, i + 1, i + 2) for i in range(0, 3 * len(t), 3)])
	pivot, trunnion = np.array(m["pivot"], float), np.array(m["trunnion"], float)
	own = places[owner == m["elevation"]] - trunnion
	reach = np.linalg.norm(own.reshape(-1, 3), axis=1).max() + np.linalg.norm((trunnion - pivot)[[0, 2]])
	near = places[~np.isin(owner, [m["train"], m["elevation"], "weapons"])]
	near = near[(np.maximum(near.min(1) - trunnion, trunnion - near.max(1)).max(1) < reach)] - pivot
	if not len(near):
		return lines, []
	own, t = solid(own), math.radians(m["heading"])
	bore, right = np.array([math.cos(t), 0, -math.sin(t)]), np.array([math.sin(t), 0, math.cos(t)])
	out, struck = [], []
	for bearing, least in lines:
		# the ship turned the other way about the mount, which stands as it rests
		b = math.radians(bearing)
		ahead, aside = near @ [math.cos(b), 0, -math.sin(b)], near @ [math.sin(b), 0, math.cos(b)]
		arm = trunnion - pivot
		ahead, aside, over = ahead - arm @ bore, aside - arm @ right, near[..., 1] - arm[1]
		top = m["travel"]["elevation"][1] + m["laid"]
		for lift in np.arange(0, most + 0.1, 0.5):
			e = math.radians(min(least + lift, top) - m["laid"])
			c, s = math.cos(e), math.sin(e)
			if not own.overlap(solid((ahead * c + over * s)[..., None] * bore + (over * c - ahead * s)[..., None] * [0, 1, 0] + aside[..., None] * right)):
				break
		else:
			struck.append(bearing)
			lift = 0
		out.append([bearing, min(least + float(lift), top)])
	return out, struck


def damage(places, owner, lines):
	# What the simulation reads of her for damage (regions.py): the regions
	# that fill her, her radar faces, with the lines each sees along where
	# `lines` are measured, and how high her hull keeps water out
	import firing
	import regions
	ship = firing.Ship(places, LAYOUT["weapons"]["floor"]) if lines else None
	neat = lambda v: [neat(q) for q in v] if isinstance(v, (list, tuple)) else {k: neat(q) for k, q in v.items()} if isinstance(v, dict) else round(float(v), 3) + 0.0 if isinstance(v, float) else v
	arrays = regions.arrays(LAYOUT, lambda centre, normal: firing.face_clear(centre, normal, ship, 0.33) if ship else [])
	return neat({"arrays": arrays, "regions": regions.regions(LAYOUT, places, owner, MOUNTS), "tight": regions.tight(LAYOUT, places, owner)})


def antennas():
	# The deck-edge antennas: the whips that lower for flight operations, upright
	# at rest, and the bow's mast, which stands through launches and is built
	# fixed. A whip's hinge stands in its `mount` at the deck's edge, or in the
	# parts of its `housing`
	fittings = LAYOUT["fittings"]
	top = LAYOUT["deck"]["height"]
	mounts = []
	for a in LAYOUT.get("antennas", []):
		name = f"antenna_{a['name']}"
		base = plan(a["base"])
		if "details" in a:
			# a fixed mast, its parts given one by one (a square one `width` across under them)
			(x, z), w = a["base"], a.get("width", 0)
			pieces = [prism([[x - w / 2, z - w / 2], [x + w / 2, z - w / 2], [x + w / 2, z + w / 2], [x - w / 2, z + w / 2]], top, top + a["length"])] if w else []
			posts = []
			vertices, faces, paints, smooth = marked(pieces + [shape(p, posts=posts) for p in a["details"]])
			node(name, hinge=base, mesh=(vertices, faces, paints), smooth=smooth)
		else:
			radius = fittings["antenna"]["radius"] * (1 if a.get("lowered") else 2.5)
			if "taper" in a:
				# hinged at its own `height`, `taper` its radius along its length ([along, radius] ...)
				(x, z), y = a["base"], a["height"]
				base = at(x, y, z)
				vertices, faces, paints, smooth = marked([shape({"kind": "turned", "centre": [x, y, z], "axis": [0.0, 1.0, 0.0], "profile": a["taper"], "segments": 12})])
				node(name, hinge=base, mesh=(vertices, faces, paints), smooth=smooth)
			else:
				node(name, hinge=base, mesh=pole(a["base"], top, top + a["length"], radius))
		mounts += [shape(p) for p in a.get("housing", [])]
		if a.get("mount"):
			# its hinge's housing at the deck's edge, which stays as the whip
			# lowers: `sy` deep under the deck's height, and standing over it as
			# far as a stowed part sits under the deck (STOWED) or its size needs
			# for the depth buffer to keep its top apart from whatever it stands
			# on at that height (depth.py)
			(x, z), (sx, sy, sz) = a["base"], a["mount"]
			proud = max(STOWED, 1.1 * needed(min(sx, sz)))
			mounts.append(shape({"kind": "box", "centre": [x, top + (proud - sy) / 2, z], "size": [sx, sy + proud, sz]}))
		if a.get("lowered"):
			lowered = at(a["lowered"][0], 0, a["lowered"][1]).normalized()
			joint(name, UP.cross(lowered), UP, lowered, "lowered for flight operations", [[0, 0], [1, round(math.pi / 2, 4)]])
	if mounts:
		node("antenna_mounts", mesh=merge(mounts))


def island():
	# The island: prisms level by level (sloped where a prism's plan at its
	# top differs from its bottom's), radomes on plinths and the mast's poles,
	# one fixed node standing on the deck
	i = LAYOUT.get("island")
	if not i:
		return
	# a prism or pole marked `drawn` false stands for a part mast.py draws: its
	# size for the ship file's crash box and its marks
	drawn = [p for p in i.get("prisms", []) if p.get("drawn", True)]
	blocks = [prism(p["outline"], p["bottom"], p["top"], p.get("upper")) for p in drawn]
	extras = [lathe(d["centre"], d["profile"], d.get("radome")) if "profile" in d else dome(d["centre"], d["radius"], d.get("plinth", 0))
		for d in i.get("domes", [])]
	extras += [pole(p["base"], p["bottom"], p["top"], p["radius"]) for p in i.get("poles", []) if p.get("drawn", True)]
	# its blocks and glazed levels, and what stands on them (tower.py)
	body, fittings = tower.parts(i["tower"]) if "tower" in i else ([], [])
	blocks += [shape(p)[:3] for p in body]
	node("island", mesh=merge(blocks + extras))
	# the radar's faces (panel) and the lettering, on its faces
	middle = [sum(c[0] for p in i.get("prisms", []) for c in p["outline"]) / max(1, sum(len(p["outline"]) for p in i.get("prisms", []))),
		sum(c[1] for p in i.get("prisms", []) for c in p["outline"]) / max(1, sum(len(p["outline"]) for p in i.get("prisms", [])))]
	cells = LAYOUT.get("lettering", {}).get("cells", {})
	lit = [piece for p in LAYOUT.get("lettering", {}).get("plates", []) if p.get("on") == "island" and "lamps" in cells.get(p["cell"], {})
		for piece in lamps(p, cells[p["cell"]], middle)]
	if i.get("details") or fittings or lit:
		# the mast's and the body's fittings, walkways, glass and railings, and
		# the lamps round the numbers
		posts = []
		fitted = i.get("details", []) + fittings + (mast_parts(i["mast"]) if "mast" in i else [])
		vertices, faces, paints, smooth = merge_smooth([shape(p, posts=posts) for p in fitted] + lit)
		node("island_details", mesh=(vertices, faces, paints), smooth=[s or q in SMOOTHED for s, q in zip(smooth, paints)])
	details = [face(f, middle, "panel") for f in i.get("panels", [])]
	open_behind("island", [d[0] for d in details])
	plates = [p for p in LAYOUT.get("lettering", {}).get("plates", []) if p.get("on") == "island"]
	details += [face(p, middle, "lettering") for p in plates]
	if details:
		node("island_faces", mesh=merge(details))
		if plates:
			lettered("island_faces", [plate_frame(p, middle) for p in plates])
	for p in i.get("prisms", []):
		for k, (x, z) in enumerate(p.get("upper") or p["outline"]):
			MARKS[f"island_{p['name']}_top_{k + 1}"] = (at(x, p["top"], z), "island")
		# a prism whose `tips` name its ends' marks (the yardarms'): each end's
		# middle, half way up
		xs = [x for x, _ in p["outline"]]
		for side, mark in p.get("tips", {}).items():
			z = (min if side == "port" else max)(z for _, z in p["outline"])
			MARKS[mark] = (at((min(xs) + max(xs)) / 2, (p["bottom"] + p["top"]) / 2, z), "island")
	# a radome the photos mark (its `mark`) at the centre of its top's
	# outline, its top less its widest radius; a detail at its centre
	for d in i.get("domes", []):
		if "mark" in d:
			top = max(y for y, _ in d["profile"])
			MARKS[d["mark"]] = (at(d["centre"][0], top - max(r for _, r in d["profile"]), d["centre"][1]), "island")
	for d in i.get("details", []):
		if "mark" in d:
			MARKS[d["mark"]] = (at(*d["centre"]), "island_details")
	if "mast" in i:
		MARKS["pole_disc"] = (at(*mast_disc(i["mast"])), "island_details")


def tiled(lines, name=None):
	# Triangles that fill an outline and leave its holes open: `lines` the outline and then each hole, flat; each triangle three places in all their
	# corners end to end. Blender's own filler can lay some across a hole and leave others out, so its triangles are held to the area of a Delaunay
	# fill that keeps every edge, and that fill's own taken where they differ
	from mathutils.geometry import delaunay_2d_cdt, tessellate_polygon
	corners = [q for line in lines for q in line]
	covered = lambda triangles: sum(abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) for a, b, c in ([corners[k] for k in t] for t in triangles))
	edges, start = [], 0
	for line in lines:
		edges += [(start + k, start + (k + 1) % len(line)) for k in range(len(line))]
		start += len(line)
	places, _, faces, origins, _, _ = delaunay_2d_cdt([Vector(q[:2]) for q in corners], edges, [], 0, 1e-7)

	def inside(x, y):
		hit = False
		for i, j in edges:
			(ax, ay), (bx, by) = corners[i][:2], corners[j][:2]
			if (ay > y) != (by > y) and x < ax + (bx - ax) * (y - ay) / (by - ay):
				hit = not hit
		return hit
	assert all(origins), f"hole {name}: its outline crosses itself, another's or the edge of the faces round it (a crease: raise its `within`)"
	fair = [tuple(origins[k][0] for k in t) for t in faces if inside(*(sum(places[k][i] for k in t) / 3 for i in (0, 1)))]
	found = [tuple(t) for t in tessellate_polygon([[(q[0], q[1], 0.0) for q in line] for line in lines])]
	if abs(covered(found) - covered(fair)) <= 1e-4 * covered(fair):
		return found
	print(f"hole {name}: filled again, Blender's own triangles covering {covered(found) / 2:.3f} m2 of {covered(fair) / 2:.3f}")
	return fair


def pierce(obj, holes):
	# Openings cut into a node's flat faces and the recesses behind them, made
	# by hand so nothing else of the mesh changes (Blender's exact boolean
	# rebuilds faces far from the cut, and not the same way from run to run).
	# Each hole: `outline`, a polygon (ship frame) on one of the node's planes,
	# `normal` out of that plane; its faces round it lying in the plane are
	# taken out and filled again round the hole, and from its edge walls run
	# `depth` in to a back. The walls take `paint`, a wall along the outline's
	# lowest height `floor`, the back `back`. With `room` {outline, depth} a
	# larger recess opens behind the first's back: its front wall round the
	# first's inner end, its walls as the first's, its floor the first's or
	# the room's own `floor`, its back `back` (or its `pieces`, below). Its region the plane's faces
	# within `margin` (0.5 m) of it. The walls run in square to the
	# plane, or straight in against `out` where it is given (a recess cut
	# level into a sloping face: out [0, 0, 1] on the starboard side, so its
	# floor is flat), `depth` or as far as |z| `level` (an upright back in a
	# sloping face); a `back` of None leaves it open. Several openings in one
	# plane are one hole with `rings`, each ring a hole's own outline, depth,
	# paints, out and room: cut one at a time, a later one's region would
	# take in the faces filled round an earlier one and pinch at its edge;
	# each ring's region found in its own plane (`normal`), its walls square
	# to that plane
	import bmesh
	SHADED.setdefault(obj.name, shading(obj))
	names = [m.name for m in obj.data.materials]
	def slot(paint):
		if paint not in names:
			obj.data.materials.append(material(paint))
			names.append(paint)
		return names.index(paint)
	bm = bmesh.new()
	bm.from_mesh(obj.data)
	for hole in holes:
		bm.normal_update()   # the faces an earlier hole filled
		n = (at(*hole["normal"]) - at(0, 0, 0)).normalized()
		rings = hole.get("rings") or [hole]
		outlines = [[at(*q) for q in r["outline"]] for r in rings]
		every = [p for ring in outlines for p in ring]
		origin = sum(every, Vector()) / len(every)
		u = n.cross(Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))).normalized()
		w = n.cross(u)
		flat = lambda p: ((p - origin).dot(u), (p - origin).dot(w))
		# each wound counter-clockwise seen from outside
		for k, ring in enumerate(outlines):
			pts = [flat(p) for p in ring]
			if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
				outlines[k] = ring[::-1]
		pts = [flat(p) for ring in outlines for p in ring]
		# the faces in the plane round each ring (in a ring's own plane where
		# it gives one: several rings may lie on strips of plating a few
		# degrees apart)
		region, seen = [], set()
		for r, ring in zip(rings, outlines):
			rn = (at(*r["normal"]) - at(0, 0, 0)).normalized() if r is not hole and "normal" in r else n
			ro = sum(ring, Vector()) / len(ring)
			ru = rn.cross(Vector((0, 0, 1)) if abs(rn.z) < 0.9 else Vector((1, 0, 0))).normalized()
			rw = rn.cross(ru)
			rflat = lambda p: ((p - ro).dot(ru), (p - ro).dot(rw))
			rpts = [rflat(p) for p in ring]
			margin = r.get("margin", 0.5)
			low = (min(p[0] for p in rpts) - margin, min(p[1] for p in rpts) - margin)
			high = (max(p[0] for p in rpts) + margin, max(p[1] for p in rpts) + margin)
			for f in bm.faces:
				# within 15 cm of it, facing as it does within 18 degrees (a
				# face drawn on a curve, as a bow face on its stem's, strays
				# from its plane by a few centimetres), or as far as a ring's
				# `within` allows (a long face the bow's flare twists)
				if f not in seen and all(abs((v.co - ro).dot(rn)) < r.get("within", 0.15) for v in f.verts) and f.normal.dot(rn) > 0.95:
					c = [rflat(v.co) for v in f.verts]
					if min(q[0] for q in c) < high[0] and max(q[0] for q in c) > low[0] and min(q[1] for q in c) < high[1] and max(q[1] for q in c) > low[1]:
						region.append(f)
						seen.add(f)
		assert region, f"no flat face round hole {hole.get('name')}"
		# only the faces of the paint the hole lies in: a band of another beside
		# it (the boot-topping under a drain) keeps its own edge
		under = {f.material_index for f in region for p in every if bmesh.geometry.intersect_face_point(f, p)}
		if len(under) == 1:
			region = [f for f in region if f.material_index in under]
		paint, curved = region[0].material_index, any(f.smooth for f in region)
		chosen = set(region)
		# its edge, as the faces wind it, chained into loops. Where faces meet
		# at a corner alone the edge passes it twice: each round trip from
		# there is a loop of its own
		after = {}
		for f in region:
			for loop in f.loops:
				other = [g for g in loop.edge.link_faces if g is not f]
				if not other or other[0] not in chosen:
					after.setdefault(loop.vert, []).append(loop.link_loop_next.vert)
		loops = []
		while after:
			chain = [min(after, key=lambda v: tuple(v.co))]
			while chain:
				ways = after[chain[-1]]
				v = ways.pop(0)
				if not ways:
					del after[chain[-1]]
				if v in chain:
					start = chain.index(v)
					loops.append(chain[start:])
					chain = chain[:start + 1] if start else []
				else:
					chain.append(v)
		# the hole inside the region, clear of its edge
		edge = [flat(v.co) for chain in loops for v in chain]
		reach = [(min(q[k] for q in edge), max(q[k] for q in edge)) for k in (0, 1)]
		assert all(lo + 0.01 < q[k] < hi - 0.01 for q in pts for k, (lo, hi) in enumerate(reach)), \
			f"hole {hole.get('name')} reaches its region's edge: hole {[(round(min(q[k] for q in pts), 2), round(max(q[k] for q in pts), 2)) for k in (0, 1)]}, region {[(round(a, 2), round(b, 2)) for a, b in reach]}, {len(region)} faces, {len(loops)} loops"
		for f in region:
			bm.faces.remove(f)
		openings = [[bm.verts.new(p) for p in ring] for ring in outlines]
		def fill(outer_chains, inner, facing, index, inline=False):
			# the plane between the outer loops and the inner polygons, facing
			# `facing`. With `inline`, a vertex in line with its neighbours
			# (where a room's side is cornered for a door's leaf) is left out
			# of the tessellation, which would lay a triangle of no area along
			# the line and could turn it either way, and put back by fanning
			# the triangle on whose side it lies from that triangle's middle.
			# Each outline is filled on its own with the loops inside it: the
			# region's faces may make several outlines (a sliver of plating a
			# few degrees off the plane, left out of it, between two), and
			# given them all at once the tessellation laid triangles across the
			# gap between them and over the hole. A loop inside an outline
			# (the rim of an opening cut before) is a hole in it, one inside
			# that an outline again
			chains = [list(chain) for chain in outer_chains]
			plans = [[flat(v.co) for v in chain] for chain in chains]

			def contains(plan, q):
				hit = False
				for (ax, ay), (bx, by) in zip(plan, plan[1:] + plan[:1]):
					if (ay > q[1]) != (by > q[1]) and q[0] < ax + (bx - ax) * (q[1] - ay) / (by - ay):
						hit = not hit
				return hit

			def probe(loop):
				# a point on the loop's first edge, clear of its corners
				a, b = flat(loop[0].co), flat(loop[1].co)
				return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
			around = [[j for j in range(len(chains)) if j != i and contains(plans[j], probe(chains[i]))] for i in range(len(chains))]
			groups = {i: [chains[i]] for i in range(len(chains)) if len(around[i]) % 2 == 0}
			for i in range(len(chains)):
				if len(around[i]) % 2:
					parent = max(around[i], key=lambda j: len(around[j]))
					groups[parent].append(chains[i])
			for ring in inner:
				holders = [j for j in range(len(chains)) if contains(plans[j], probe(ring))]
				assert len(holders) % 2 == 1, f"hole {hole.get('name')}: it crosses the edge of the plane's faces round it (a crease, or a face out of its plane): move it onto one face"
				groups[max(holders, key=lambda j: len(around[j]))].append(list(ring))
			for loops in groups.values():
				fill_loops(loops, facing, index, inline)

		def fill_loops(loops, facing, index, inline):
			# one outline and the holes in it (fill())
			def straight(loop, k):
				a, b, c = flat(loop[k - 1].co), flat(loop[k].co), flat(loop[(k + 1) % len(loop)].co)
				return inline and abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < 1e-9
			corners, between = [], {}
			for loop in loops:
				kept = [k for k in range(len(loop)) if not straight(loop, k)]
				corners.append([loop[k] for k in kept])
				for m, k in enumerate(kept):
					end = kept[(m + 1) % len(kept)]
					run = [loop[i % len(loop)] for i in range(k + 1, end + (len(loop) if end <= k else 0))]
					if run:
						between[(loop[k], loop[end])] = run
			everything = [v for loop in corners for v in loop]
			def laid(vs):
				face = bm.faces.new(vs)
				face.material_index, face.smooth = index, curved and facing is n   # the plating as smooth as it was (settle())
			lines = [[(*flat(v.co), 0.0) for v in loop] for loop in corners]
			for tri in tiled(lines, hole.get("name")):
				vs = [everything[k] for k in tri]
				if (vs[1].co - vs[0].co).cross(vs[2].co - vs[1].co).dot(facing) < 0:
					vs = vs[::-1]
				ring = []
				for a, b in zip(vs, vs[1:] + vs[:1]):
					ring.append(a)
					ring += between.get((a, b), [])[:] or between.get((b, a), [])[::-1]
				if len(ring) == 3:
					laid(vs)
					continue
				middle = bm.verts.new(sum((v.co for v in vs), Vector()) / 3)
				for a, b in zip(ring, ring[1:] + ring[:1]):
					laid((a, b, middle))
		fill(loops, openings, n, paint)
		def walls(front, back_ring, floor_index, wall_index):
			# from one loop to another behind it, facing into the recess; the
			# floor along its lowest height (up, not the plane's w, which points
			# down on an upright face)
			bottom = min(v.co.z for v in front)
			# into the recess: to an edge's left as the outline runs anticlockwise
			# (its middle lies outside some edges of one that steps in, whose
			# walls turned toward that faced out of the recess)
			turn = sum((a.co - front[0].co).cross(b.co - front[0].co).dot(n) for a, b in zip(front, front[1:] + front[:1]))
			for k in range(len(front)):
				a, b = front[k], front[(k + 1) % len(front)]
				quad = [a, b, back_ring[(k + 1) % len(front)], back_ring[k]]
				inward = n.cross(b.co - a.co) * math.copysign(1, turn)
				if (quad[1].co - quad[0].co).cross(quad[2].co - quad[1].co).dot(inward) < 0:
					quad = quad[::-1]
				level = abs(a.co.z - bottom) < 1e-6 and abs(b.co.z - bottom) < 1e-6
				bm.faces.new(quad).material_index = floor_index if level else wall_index
		for r, opening in zip(rings, openings):
			d = (at(*r["out"]) - at(0, 0, 0)).normalized() if "out" in r else ((at(*r["normal"]) - at(0, 0, 0)).normalized() if r is not hole and "normal" in r else n)
			if "level" in r:
				# in along d until the ship frame's |z| is `level`
				inner = [bm.verts.new(v.co - d * (abs(v.co.y) - r["level"]) / abs(d.y)) for v in opening]
			else:
				inner = [bm.verts.new(v.co - d * r["depth"]) for v in opening]
			walls(opening, inner, slot(r.get("floor", r.get("paint", "grey"))), slot(r.get("paint", "grey")))
			room = r.get("room")
			if room:
				# wound as the hole is, counter-clockwise seen from outside
				front = [at(*q) - d * r["depth"] for q in room["outline"]]
				corners = [flat(p) for p in front]
				if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(corners, corners[1:] + corners[:1])) < 0:
					front = front[::-1]
				front = [bm.verts.new(p) for p in front]
				wall_paint = r.get("paint", "grey")
				fill([front], [inner], -n, slot(wall_paint), inline=True)
				behind = [bm.verts.new(v.co - d * room["depth"]) for v in front]
				walls(front, behind, slot(room.get("floor", r.get("floor", wall_paint))), slot(wall_paint))
				last = behind
				if room.get("pieces"):
					# the room's back in pieces, each outline on the hole's
					# plane with its corners the room outline's own: a panel
					# in its `paint` (a shut door's leaf), or a pocket on
					# behind it `pocket` deep, its walls and back in its
					# `paint` (the dark through the door's seam or past its
					# ends). Nothing stands behind a panel, for the depth buffer
					# to draw through it, and the room stays closed
					for piece in room["pieces"]:
						mouth = []
						for q in piece["outline"]:
							p = at(*q) - d * (r["depth"] + room["depth"])
							v = min(behind, key=lambda v: (v.co - p).length)
							assert (v.co - p).length < 1e-4, f"hole {hole.get('name')}: a piece's corner {q} is not a corner of its room"
							mouth.append(v)
						index = slot(piece.get("paint", "dark"))
						if "pocket" in piece:
							deep = [bm.verts.new(v.co - d * piece["pocket"]) for v in mouth]
							walls(mouth, deep, index, index)
							mouth = deep
						face = bm.faces.new(mouth)
						face.normal_update()
						if face.normal.dot(d) < 0:
							face.normal_flip()
						face.material_index = index
					continue
			else:
				last = inner
			if r.get("back", "dark") is None:
				continue   # open: something else of the model stands behind it
			face = bm.faces.new(last)
			face.normal_update()   # a new face has none until asked
			if face.normal.dot(d) < 0:
				face.normal_flip()
			face.material_index = slot(r.get("back", "dark"))
	bm.normal_update()
	bm.to_mesh(obj.data)
	bm.free()


SHADED = {}   # each node cut into: its faces as they were before its first cut, the smooth ones and the flat (shading())


def shading(obj):
	# The mesh's smooth faces, and its flat ones, as triangles with the normal
	# at each corner, to be looked up by place (settle()); None for none. Left
	# out: a face under a hundredth of a millimetre across, on which rounding
	# lays any point of its plane
	import numpy as np
	from mathutils.bvhtree import BVHTree
	data, out = obj.data, []
	data.calc_loop_triangles()
	for smooth in (True, False):
		wide = lambda t: 2 * t.area > 1e-5 * max((data.vertices[a].co - data.vertices[b].co).length for a, b in zip(t.vertices, (*t.vertices[1:], t.vertices[0])))
		kept = [t for t in data.loop_triangles if data.polygons[t.polygon_index].use_smooth == smooth and wide(t)]
		places = np.array([[data.vertices[v].co[:] for v in t.vertices] for t in kept])
		ways = np.array([[data.corner_normals[k].vector[:] for k in t.loops] for t in kept])
		out.append((BVHTree.FromPolygons([Vector(p) for p in places.reshape(-1, 3)], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(kept))]), places, ways) if kept else None)
	return out


LYING = 0.15   # metres off the closed skin within which a face cut from it lies (pierce() takes faces this far off an opening's plane)


def settle():
	# The light on every curved face cut into as it was on the closed skin: a
	# corner a cut puts in the middle of a face has no neighbour to be smooth
	# with, takes the flat normal and shows as a facet, a rectangle round each
	# opening in the bow. Each corner of a smooth face takes the closed skin's
	# normal there, read a little in from the corner toward its own face, so
	# that by a sharp edge it reads its own side. A flat face left lying on the
	# closed skin takes the normal of the flat face it was cut from: a plate a
	# few centimetres out of true, cut round its openings, leaves slivers
	# metres long and centimetres wide, which tip to 45 degrees and shone out
	# as bright lines
	import numpy as np
	for name, (curved, flat) in sorted(SHADED.items()):
		data = NODES[name].data
		if flat:
			settle_flat(data, *flat)
		if curved is None:
			continue
		tree, places, ways = curved
		data.calc_loop_triangles()
		found = np.empty(len(data.loops) * 3, np.float32)
		data.corner_normals.foreach_get("vector", found)
		found, size = found.reshape(-1, 3), {}
		for t in data.loop_triangles:
			if not data.polygons[t.polygon_index].use_smooth or t.area < 1e-8:
				continue
			corners = [data.vertices[v].co for v in t.vertices]
			middle = sum(corners, Vector()) / 3
			for k, q in zip(t.loops, corners):
				if size.get(k, 0) >= t.area:
					continue   # read from the largest of the face's triangles there
				inside = q + (middle - q) * min(0.3, 0.01 / max((middle - q).length, 1e-9))
				near = [(far, i) for _, way, i, far in tree.find_nearest_range(inside, 0.1) if way.dot(t.normal) > 0.9] \
					or [(far, i) for _, way, i, far in tree.find_nearest_range(inside, 0.1) if way.dot(t.normal) > 0.26]
				if not near:
					continue
				size[k] = t.area
				a, b, c = places[min(near)[1]]
				g = np.linalg.lstsq(np.stack([b - a, c - a], 1), np.array(q[:]) - a, rcond=None)[0]
				share = np.clip([1 - g.sum(), *g], 0, 1)
				way = share @ ways[min(near)[1]]
				found[k] = way / np.linalg.norm(way)
		wear(data, found)


def settle_flat(data, tree, places, ways):
	import numpy as np
	data.calc_loop_triangles()
	found, largest = np.empty(len(data.loops) * 3, np.float32), {}
	data.corner_normals.foreach_get("vector", found)
	found = found.reshape(-1, 3)
	for t in data.loop_triangles:
		if not data.polygons[t.polygon_index].use_smooth and t.area > largest.get(t.polygon_index, (1e-8,))[0]:
			largest[t.polygon_index] = (t.area, t)
	for index, (_, t) in largest.items():
		corners = [data.vertices[v].co for v in t.vertices]
		if any(tree.find_nearest(q, LYING)[0] is None for q in corners):
			continue
		near = [(way.dot(t.normal), far, i) for _, way, i, far in tree.find_nearest_range(sum(corners, Vector()) / 3, LYING)]
		square = [(facing, -far, i) for facing, far, i in near if facing > 0.95]
		tipped = [(far, i) for facing, far, i in near if facing > 0.26]
		if square or tipped:
			# the plate it faces with, or for a sliver, whose own facing says
			# little, the nearest one not across an edge
			found[list(data.polygons[index].loop_indices)] = ways[max(square)[2] if square else min(tipped)[1]][0]
	wear(data, found)


def wear(data, ways):
	# The mesh shaded by these corner normals just as they are:
	# normals_split_custom_set() would average those a degree or two apart
	import numpy as np
	old = data.attributes.get("custom_normal")
	if old:
		data.attributes.remove(old)
	data.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", np.asarray(ways, np.float32).ravel())
	data.update()


def notch(obj, cuts):
	# Bays cut up through a side's plating to the deck edge's overhang
	# (hull.notches, openings()): over x [aft, forward] on `side` (1
	# starboard, -1 port) the plating from height `from` up to the foot of
	# the deck edge's upright face (the flare, a crease's bend and the
	# overhang running out from it to the foot) is taken out, and a bay built
	# behind: its floor level at `from`, its ends square across the ship,
	# its back upright at |z| `level`, its ceiling level with the foot out to
	# the deck edge's face. The floor, ends and ceiling take `paint`, the
	# back `back`. Cut by hand, as pierce(), so nothing else of the mesh
	# changes; the hull's node stands at the origin
	import bmesh
	SHADED.setdefault(obj.name, shading(obj))
	names = [m.name for m in obj.data.materials]
	def slot(paint):
		if paint not in names:
			obj.data.materials.append(material(paint))
			names.append(paint)
		return names.index(paint)
	bm = bmesh.new()
	bm.from_mesh(obj.data)
	for c in cuts:
		side, (x0, x1), low, level = c["side"], c["x"], c["from"], c["level"]
		# Blender's axes: x forward, y port (the ship's -z), z up
		outboard = lambda co: -side * co.y
		def plating(f, reach):
			# a face on the side reaching outboard of the back and above the
			# floor, and within reach of the cut along the ship: by its
			# corners, not its middle (the flare's faces run from the knuckle
			# to the bend, the overhang's far along the ship)
			xs = [v.co.x for v in f.verts]
			return max(outboard(v.co) for v in f.verts) > level + 1e-3 and max(v.co.z for v in f.verts) > low + 1e-4 \
				and min(xs) < x1 + reach and max(xs) > x0 - reach
		def between(f):
			return plating(f, 0) and x0 < f.calc_center_median().x < x1
		# the plating split at its ends, then between them at its floor
		def split(faces, co, no):
			geom = list({e for f in faces for e in f.edges}) + list({v for f in faces for v in f.verts}) + faces
			bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=co, plane_no=no)
		for x in (x0, x1):
			split([f for f in bm.faces if plating(f, 1.0)], (x, 0, 0), (1, 0, 0))
		split([f for f in bm.faces if between(f)], (0, 0, low), (0, 0, 1))
		# the deck edge's upright face over it, its foot the bay's ceiling
		# (not quite level); everything of the plating under it goes
		bm.normal_update()
		upright = {f for f in bm.faces if between(f) and -side * f.normal.y > 0.98 and min(v.co.z for v in f.verts) > low + 0.5}
		# (the plating's own short upright under the overhang, inboard of it, goes)
		edge = max((outboard(v.co) for f in upright for v in f.verts), default=0.0)
		upright = {f for f in upright if min(outboard(v.co) for v in f.verts) > edge - 0.5}
		assert upright, f"notch {c['name']}: no deck edge over it"
		feet = []
		for f in upright:
			heights = [v.co.z for v in f.verts]
			feet += [z for z in heights if z < (min(heights) + max(heights)) / 2]
		foot, top = min(feet), max(feet)
		gone = [f for f in bm.faces if between(f) and f not in upright and low < f.calc_center_median().z < top]
		assert gone, f"notch {c['name']}: no plating in it"
		edges = {e for f in gone for e in f.edges}
		for f in gone:
			bm.faces.remove(f)
		# the edges left with no face, and their corners with no edge
		for e in [e for e in edges if e.is_valid and not e.link_faces]:
			bm.edges.remove(e)
		for v in [v for v in bm.verts if not v.link_edges]:
			bm.verts.remove(v)
		# the cut's edge chained into one loop
		inside = lambda v: x0 - 1e-4 <= v.co.x <= x1 + 1e-4 and low - 1e-4 <= v.co.z <= top + 1e-4 and outboard(v.co) > level - 0.01
		rim = [e for e in bm.edges if len(e.link_faces) == 1 and all(inside(v) for v in e.verts)]
		ends = {}
		for e in rim:
			for v in e.verts:
				ends.setdefault(v, []).append(e)
		assert rim and all(len(es) == 2 for es in ends.values()), \
			f"notch {c['name']}: its edge is not one loop: {sorted((round(v.co.x, 3), round(v.co.z, 3), round(outboard(v.co), 3), len(es)) for v, es in ends.items() if len(es) != 2)}"
		first = min(ends, key=lambda v: (v.co.x, v.co.z))
		loop, previous, v = [first], None, first
		while True:
			e = next(e for e in ends[v] if e is not previous)
			v, previous = e.other_vert(v), e
			if v is first:
				break
			loop.append(v)
		assert len(loop) == len(ends), f"notch {c['name']}: its edge is more than one loop"
		# the bay: from each point of the edge straight in to the back, each
		# face turned to face into it
		back = [bm.verts.new((v.co.x, -side * level, v.co.z)) for v in loop]
		middle = Vector(((x0 + x1) / 2, -side * (level + 0.5), (low + foot) / 2))
		walls, floor = slot(c.get("paint", "grey")), slot(c.get("floor", c.get("paint", "grey")))
		for k in range(len(loop)):
			a, b = loop[k], loop[(k + 1) % len(loop)]
			quad = [a, b, back[(k + 1) % len(loop)], back[k]]
			normal = (quad[1].co - quad[0].co).cross(quad[2].co - quad[1].co)
			if normal.dot(middle - (a.co + b.co) / 2) < 0:
				quad = quad[::-1]
			level_floor = abs(a.co.z - low) < 1e-4 and abs(b.co.z - low) < 1e-4
			bm.faces.new(quad).material_index = floor if level_floor else walls
		face = bm.faces.new(back)
		face.normal_update()
		if -side * face.normal.y < 0:
			face.normal_flip()
		face.material_index = slot(c.get("back", "dark"))
	bm.normal_update()
	bm.to_mesh(obj.data)
	bm.free()


def lip(centre, facing, outer, inner, height, paint, segments=32, steps=10, barrel=0.25):
	# A cast rim round an opening in a face (a fairlead's or a chock's): its
	# section a half ellipse from `inner` out to `outer` radius (either may be
	# [across, along], as ring()'s), standing `height` out of the face at its
	# middle, rolling over into a barrel `barrel` deep inside the opening at
	# 0.98 of the inner radius, and its outer edge running 5 cm into the
	# face. An open surface, wound outward
	n = Vector(facing).normalized()
	c = Vector(centre)
	u = n.cross(Vector((0, 1, 0)) if abs(n.y) < 0.9 else Vector((1, 0, 0))).normalized()
	w = n.cross(u)
	spread = lambda radius: (radius, radius) if isinstance(radius, (int, float)) else tuple(radius)
	(ia, ib), (oa, ob) = spread(inner), spread(outer)
	# the section, inside out: (share of the way from inner to outer radius,
	# height); the barrel's top a centimetre into the opening, so the rim
	# turns down into it at once: a flat ring there lay in the face, which
	# the face's plating overlaps wherever the opening it was cut with runs
	# inside the circle, for the depth buffer to draw through each other
	section = [(-0.02, -barrel), (-0.02, -0.01)]
	section += [((1 - math.cos(math.pi * k / steps)) / 2, height * math.sin(math.pi * k / steps)) for k in range(steps + 1)]
	section += [(1.0, -0.05)]
	vertices = []
	for k in range(segments):
		a = 2 * math.pi * k / segments
		for share, rise in section:
			vertices.append(at(*(c + n * rise + u * math.cos(a) * (ia + (oa - ia) * share) + w * math.sin(a) * (ib + (ob - ib) * share))))
	m = len(section)
	faces = []
	for k in range(segments):
		j = (k + 1) % segments
		for i in range(m - 1):
			faces.append((k * m + i, k * m + i + 1, j * m + i + 1, j * m + i))
	# wound so the crest faces out along `facing`
	crest = steps // 2 + 2
	f = faces[crest]
	normal = (vertices[f[1]] - vertices[f[0]]).cross(vertices[f[2]] - vertices[f[1]])
	if normal.dot(at(*n) - at(0, 0, 0)) < 0:
		faces = [tuple(reversed(f)) for f in faces]
	return vertices, faces, [paint] * len(faces)


def lettered(name, frames):
	# UVs on a node's lettering faces, each from the plate frame nearest it:
	# its cell of the lettering texture (letters.py) reads from outside, u to
	# the viewer's right and v up; the plate's edges take its cell's border
	spec = LAYOUT["lettering"]
	width, height = spec["pixels"]
	obj = NODES[name]
	data = obj.data
	index = [i for i, m in enumerate(data.materials) if m.name == "lettering"]
	uv = data.uv_layers.new(name="lettering")
	for polygon in data.polygons:
		if polygon.material_index not in index:
			for loop in polygon.loop_indices:
				uv.data[loop].uv = (0, 0)
			continue
		middle = HINGES[name] + polygon.center
		ship = Vector((middle.x, middle.z, -middle.y))
		f = min(frames, key=lambda f: (ship - Vector(f["middle"])).length)
		left, top, right, bottom = spec["cells"][f["cell"]]["box"]
		for loop in polygon.loop_indices:
			co = HINGES[name] + data.vertices[data.loops[loop].vertex_index].co
			offset = Vector((co.x, co.z, -co.y)) - Vector(f["middle"])
			s = min(max(offset.dot(Vector(f["right"])) / f["size"][0] + 0.5, 0), 1)
			t = min(max(offset.dot(Vector(f["up"])) / f["size"][1] + 0.5, 0), 1)
			uv.data[loop].uv = ((left + s * (right - left)) / width, 1 - (bottom - t * (bottom - top)) / height)


def plate(corners, outward, thickness=0.03, paint="dark"):
	# A thin slab on a face: corners (ship frame, in order round it) and the
	# slab standing `thickness` out from them along `outward`
	base = [at(*c) for c in corners]
	# standing on a face, its front stands off it at least as far as its size
	# needs for the game's depth buffer to keep the two apart from afar
	# (depth.py): a few millimetres more on a panel a metre or two across, up
	# to STANDOFF; a larger plate needs the face behind it cut away instead. A
	# cutout (the lettering) fights its face only along its marks, which need
	# far less than its plate
	n = len(base)
	middle = sum(base, Vector((0, 0, 0))) / n
	size = min(max((base[0] - base[1]).length, (base[2] - base[3]).length), max((base[1] - base[2]).length, (base[3] - base[0]).length)) if n == 4 else 2 * min((v - middle).length for v in base)
	if not (paint == "lettering" and LAYOUT.get("lettering", {}).get("cutout")):
		thickness = max(thickness, min(1.1 * needed(size), STANDOFF))
	out = at(*outward)
	out = out.normalized() * thickness
	# the corners round anticlockwise seen from outside, so every face winds
	# outward (a plate welded to its neighbours is not turned by tidy())
	if sum((a.cross(b) for a, b in zip(base, base[1:] + base[:1])), Vector((0, 0, 0))).dot(out) < 0:
		base = base[::-1]
	vertices = base + [v + out for v in base]
	faces = [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces, [paint] * len(faces)


def open_behind(name, slabs):
	# The node's wall opened behind each of `slabs` (plate()'s vertices: its
	# foot's corners, then its front's) that stands off it by less than its size
	# needs (depth.py): nothing of the wall shows there, and from afar it drew
	# through the slab. The hole lies on the wall as built, 5 cm inside the
	# slab's edges, and is open at the back
	from mathutils.bvhtree import BVHTree
	holes = []
	for slab in slabs:
		foot, front = slab[:4], slab[4:]
		thick, sides = (front[0] - foot[0]).length, [(foot[k] - foot[k - 1]).length for k in range(4)]
		if min(max(sides[0], sides[2]), max(sides[1], sides[3])) < 0.5 or thick >= 1.1 * needed(min(max(sides[0], sides[2]), max(sides[1], sides[3]))):
			continue
		bm = bmesh.new()
		bm.from_mesh(NODES[name].data)
		tree = BVHTree.FromBMesh(bm)
		out, middle = (front[0] - foot[0]).normalized(), sum(foot, Vector()) / 4
		hits = [tree.ray_cast(middle + (q - middle) * (1 - 0.07 / (q - middle).length) + out * 0.3, -out, 0.6) for q in foot]
		bm.free()
		if all(hit[0] is None for hit in hits):
			continue   # it stands clear of the wall
		assert all(hit[0] is not None for hit in hits), f"{name}: no wall behind a plate's corner"
		corners, normal = [[round(c, 6) for c in exported(hit[0])] for hit in hits], hits[-1][1]
		holes.append({"name": f"{name}_{len(holes)}", "outline": corners, "normal": list(exported(normal)), "depth": 0.3, "back": None})
	if holes:
		pierce(NODES[name], holes)


def face(entry, centre, paint):
	# A plate on a face the layout gives as a plane ("z=20.5" with x and y ranges,
	# "x=-80.85" with z and y), as corners, or as a plan line with distances along
	# it; facing away from `centre` [x, z]; its own paint and thickness where
	# it gives them
	paint = entry.get("paint", paint)
	thick = entry.get("thickness", 0.03)
	(y0, y1) = entry["y"] if "y" in entry else (0, 0)
	if "corners" in entry:
		corners = entry["corners"]
		mid = [sum(c[i] for c in corners) / 4 for i in range(3)]
		u = [corners[1][i] - corners[0][i] for i in range(3)]
		v = [corners[3][i] - corners[0][i] for i in range(3)]
		n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
		if n[0] * (mid[0] - centre[0]) + n[2] * (mid[2] - centre[1]) < 0:
			n = [-c for c in n]
		return plate(corners, n, thickness=thick, paint=paint)
	if "line" in entry:
		(ax, az), (bx, bz) = entry["line"]
		length = math.hypot(bx - ax, bz - az)
		dx, dz = (bx - ax) / length, (bz - az) / length
		a0, a1 = entry["along"]
		p0, p1 = (ax + dx * a0, az + dz * a0), (ax + dx * a1, az + dz * a1)
		n = [-dz, 0, dx]
		if n[0] * (p0[0] - centre[0]) + n[2] * (p0[1] - centre[1]) < 0:
			n = [dz, 0, -dx]
		return plate([[p0[0], y0, p0[1]], [p1[0], y0, p1[1]], [p1[0], y1, p1[1]], [p0[0], y1, p0[1]]], n, thickness=thick, paint=paint)
	axis, value = entry["plane"].split("=")
	value = float(value)
	def square(grow):
		# the plate's corners on its plane, grown by `grow` all round
		if axis == "z":
			(x0, x1) = entry["x"]
			return [[x0 - grow, y0 - grow, value], [x1 + grow, y0 - grow, value], [x1 + grow, y1 + grow, value], [x0 - grow, y1 + grow, value]]
		(z0, z1) = entry["z"]
		return [[value, y0 - grow, z0 - grow], [value, y0 - grow, z1 + grow], [value, y1 + grow, z1 + grow], [value, y1 + grow, z0 - grow]]
	outward = [0, 0, 1 if value > centre[1] else -1] if axis == "z" else [1 if value > centre[0] else -1, 0, 0]
	if "radius" not in entry:
		return plate(square(0), outward, thickness=thick, paint=paint)
	# rounded corners; a frame round it, flatter, so the glass stands proud of
	# it: a ring round the glass, which stands on the face inside it off it
	# as far as its size needs (as plate() stands a plate off). A frame drawn
	# whole behind the glass lay a little behind its front over all of it, and
	# over the face, for the depth buffer to draw through it
	corners = square(0)
	span = min(math.dist(corners[0], corners[1]), math.dist(corners[1], corners[2]))
	pieces = [sheet(rounded(corners, entry["radius"]), outward, max(thick, min(1.1 * needed(span), STANDOFF)), paint)]
	if entry.get("frame"):
		pieces.append(band(rounded(square(entry["frame"]), entry["radius"] + entry["frame"]), rounded(corners, entry["radius"]), outward, thick / 2, entry.get("rim", "panel")))
	return merge(pieces)


def bar(a, b, size, paint="grey", facing=None):
	# A square bar `size` across from a to b (ship frame), its sides square to
	# `facing` (a ship-frame direction across it) where given, else to the
	# ship's axes
	a, b = at(*a), at(*b)
	along = b - a
	helper = at(*facing) if facing else UP if abs(along.normalized().dot(UP)) < 0.9 else FORWARD
	u = along.cross(helper).normalized() * (size / 2)
	w = along.cross(u).normalized() * (size / 2)
	corners = [a + u * i + w * j for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	corners += [c + along for c in corners]
	faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
	return corners, faces, [paint] * 6


def tube(a, b, radius, paint="grey", segments=16, ends=True):
	# A round bar from a to b (ship frame), `radius` across, or tapering from
	# radius[0] at a to radius[1] at b: its sides, and a flat end at each end
	# (ends=True), or at neither; (vertices, faces, paints, smooth), the sides
	# smooth and the ends flat
	a, b = at(*a), at(*b)
	along = b - a
	first, last = radius if isinstance(radius, (list, tuple)) else (radius, radius)
	turn = Vector((0, 0, 1)).rotation_difference(along.normalized()).to_matrix().to_4x4()
	shape = Matrix.Translation((a + b) / 2) @ turn
	vertices, faces = primitive(lambda bm: bmesh.ops.create_cone(bm, cap_ends=ends, segments=segments, radius1=first, radius2=last,
		depth=along.length, matrix=shape))
	smooth = [len(f) == 4 for f in faces]
	return vertices, faces, [paint] * len(faces), smooth


def cylinder(centre, radius, length, paint, across=False):
	# A cylinder lying fore and aft, or across the ship (ship frame centre)
	shape = Matrix.Translation(at(*centre)) @ Matrix.Rotation(math.pi / 2, 4, "X" if across else "Y")
	vertices, faces = primitive(lambda bm: bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=radius, radius2=radius,
		depth=length, matrix=shape))
	return vertices, faces, [paint] * len(faces)


def section(origin, across, along, points, thickness, paint="grey", holes=()):
	# A plate standing in the vertical plane through `origin` [x, z] across
	# `across` (a plan direction [x, z]): its outline [[out, y], ...], `out`
	# metres along `across`, made `thickness` thick along `along`; `holes`
	# round holes through it ([out, y, radius]) or of any outline ([[out, y],
	# ...]), walled
	o = Vector((across[0], across[1]))
	a = Vector((along[0], along[1])).normalized() * (thickness / 2)
	area = lambda pts: sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1])) / 2
	turning = area(points) > 0
	loops = [list(points)]
	for hole in holes:
		if isinstance(hole[0], (int, float)):
			d, y, r = hole
			hole = [(d + r * math.cos(2 * math.pi * k / 24), y + r * math.sin(2 * math.pi * k / 24)) for k in range(24)]
		ring = [tuple(q) for q in hole]
		loops.append(ring[::-1] if (area(ring) > 0) == turning else ring)   # wound against the outline
	flat = [p for loop in loops for p in loop]
	m = len(flat)
	vertices = [at(origin[0] + o.x * d + a.x * s, y, origin[1] + o.y * d + a.y * s) for s in (-1, 1) for d, y in flat]
	if holes:
		front = []
		for tri in tiled(loops, "in a plate"):
			tri = list(tri)
			if (area([flat[i] for i in tri]) > 0) != turning:
				tri.reverse()
			front.append(tuple(tri))
		faces = front + [tuple(m + i for i in reversed(f)) for f in front]
	else:
		faces = [tuple(range(m)), tuple(range(2 * m - 1, m - 1, -1))]
	start = 0
	for loop in loops:
		k = len(loop)
		# the walls wound as the faces are (they were wound against them, which
		# tidy() put right only for a plate standing alone)
		faces += [(start + i, m + start + i, m + start + (i + 1) % k, start + (i + 1) % k) for i in range(k)]
		start += k
	# and the whole turned outward whichever way its outline and its axes run
	# (a knee welded to its floor is not turned by tidy())
	return outward((vertices, faces, [paint] * len(faces)))


def edge_line(side, x0, x1):
	# The deck's edge on one side between x0 and x1 as a plan line [[x, z],
	# ...] forward, through every corner of the deck's and the elevators'
	# outlines between
	outlines = [LAYOUT["deck"]["outline"]] + [e["outline"] for e in LAYOUT.get("elevators", [])]
	xs = sorted({x0, x1} | {p[0] for o in outlines for p in o if x0 < p[0] < x1})
	return [[x, edge(outlines, x, side)] for x in xs]


def offset(line, side, distance, square=False):
	# A plan line [[x, z], ...] running forward, moved `distance` outboard
	# (side +1 starboard, -1 port), mitred at its corners; and each point's
	# outward direction. Its ends moved square to the ship's length with
	# `square` (z only, as far as the line's end runs, outboard along its
	# own normal), so two lines meeting end to end at an x cut alike there,
	# where each cut along its own end's normal laid a wedge of one over the
	# other or opened one between them. A run shorter than its corner's mitre shifts its end
	# along (a catwalk starting 8 mm before the deck edge's corner) would run
	# backward, folding whatever is built along the line over itself: the
	# corner it ends at is dropped, and the line runs straight past it
	line = list(line)
	while True:
		normals = []
		for a, b in zip(line, line[1:]):
			d = Vector((b[0] - a[0], b[1] - a[1])).normalized()
			normals.append(Vector((-d.y, d.x)) * side)
		out, directions = [], []
		for k, p in enumerate(line):
			around = [normals[i] for i in (k - 1, k) if 0 <= i < len(normals)]
			n = sum(around, Vector((0, 0))).normalized()
			if square and len(around) == 1:
				n = Vector((0, side))
			scale = 1 / max(n.dot(around[0]), 0.3)
			out.append([p[0] + n.x * distance * scale, p[1] + n.y * distance * scale])
			directions.append([n.x, n.y])
		back = [k for k in range(len(line) - 1) if (out[k + 1][0] - out[k][0]) * (line[k + 1][0] - line[k][0])
			+ (out[k + 1][1] - out[k][1]) * (line[k + 1][1] - line[k][1]) <= 0]
		if not back or len(line) <= 2:
			return out, directions
		k = back[0]
		del line[k + 1 if k + 1 < len(line) - 1 else k]


def along_line(line, spacing):
	# Points every `spacing` along a plan line, evenly from end to end, each
	# with the line's direction there: [([x, z], [dx, dz]), ...]
	lengths = [math.dist(a, b) for a, b in zip(line, line[1:])]
	total = sum(lengths)
	count = max(1, round(total / spacing))
	out = []
	for k in range(count + 1):
		s = total * k / count
		for (a, b), length in zip(zip(line, line[1:]), lengths):
			if s <= length + 1e-9 or (a, b) == (line[-2], line[-1]):
				t = min(s / length, 1.0) if length else 0.0
				out.append(([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], [(b[0] - a[0]) / length, (b[1] - a[1]) / length]))
				break
			s -= length
	return out


def level(path, q):
	# A path's height at plan point q on it, from the run nearest q
	best = None
	for a, b in zip(path, path[1:]):
		dx, dz = b[0] - a[0], b[2] - a[2]
		t = min(max(((q[0] - a[0]) * dx + (q[1] - a[2]) * dz) / max(dx * dx + dz * dz, 1e-18), 0.0), 1.0)
		gap = math.dist(q, [a[0] + dx * t, a[2] + dz * t])
		if best is None or gap < best[0]:
			best = (gap, a[1] + (b[1] - a[1]) * t)
	return best[1]


def railing(line, floor, spec, paint="rail", posts=None):
	# A toe board, a mid rail and a top rail along a plan line, and posts.
	# Each rail is one bar along the whole line, mitred at its corners
	# (swept()); each post runs from a centimetre into the floor up to the
	# top rail's underside, square to its run (stand())
	pieces = []
	height = spec["railing"]
	for y, size in ((floor + spec["toe"] / 2, spec["toe"]), (floor + height / 2, MIDDLE), (floor + height, 0.05)):
		pieces.append(swept([[q[0], y, q[1]] for q in line], size, paint))
	mine = []
	for q, d in along_line(line, spec["posts"]):
		stand(mine, [q[0], floor - 0.01, q[1]], d, posts)
	pieces += [bar(foot, [foot[0], floor + height - 0.025, foot[2]], POST, paint, facing=[d[0], 0, d[1]]) for foot, d in mine]
	return pieces


def stand(mine, foot, direction, posts=None):
	# A railing's post at `foot` (ship frame), square to its run's plan
	# `direction`, added to `mine` (this railing's, [[foot, direction], ...]),
	# and to `posts` (every railing's of one node so far, where the caller
	# shares one) unless one stands there already: where two runs meet (a
	# corner, or a closed path's ends) one post, square to the turn's
	# bisector, and where two railings meet end to end none for the later.
	# Two in one place, each square to its own run, lay in each other's faces
	for p in mine:
		if math.dist(p[0], foot) < 0.01:
			turned = [p[1][0] + direction[0], p[1][1] + direction[1]]
			length = math.hypot(*turned)
			if length > 1e-6:
				p[1] = [turned[0] / length, turned[1] / length]
			return
	if posts is not None:
		if any(math.dist(q, foot) < 0.01 for q in posts):
			return
		posts.append(foot)
	mine.append([foot, list(direction)])


def swept(points, size, paint, closed=False):
	# A square bar `size` across along a path [[x, y, z], ...] (ship frame),
	# round its corners as one piece, cut at each on the plane halfway
	# between its runs, or all the way round a `closed` one. A bar a run
	# overlapped the next at each corner with their faces in one plane, for
	# the depth buffer to draw through each other (a railing's rails, a
	# frame's members, a seal round a window): hence one piece. Its first
	# run's section as bar()'s, each next one's that section reflected in
	# the corner's cut, so the faces meet edge to edge there and a path in
	# one plane keeps its faces square to it all the way
	points = [at(*q) for q in points]
	points = [q for k, q in enumerate(points) if k == 0 or (q - points[k - 1]).length > 1e-6]
	if closed and len(points) > 2 and (points[-1] - points[0]).length < 1e-6:
		points = points[:-1]
	half = size / 2
	n = len(points)
	runs = [(points[(k + 1) % n] - points[k]).normalized() for k in range(n if closed else n - 1)]
	d = runs[0]
	helper = UP if abs(d.dot(UP)) < 0.9 else FORWARD
	u = d.cross(helper).normalized()
	w = d.cross(u).normalized()
	corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))

	def cut(k):
		# the plane through point k between its runs (None at an open end)
		if not closed and k in (0, n - 1):
			return None
		a, b = runs[k - 1], runs[k % len(runs)]
		m = a + b
		return m.normalized() if m.length > 1e-6 else a
	def joint(k, u, w):
		# the ring where run k - 1 meets the cut at point k, from that run's
		# section (u, w), and the next run's section: it reflected in the cut
		q, m, a = points[k], cut(k), runs[k - 1]
		ring = []
		for i, j in corners:
			c = u * (i * half) + w * (j * half)
			ring.append(q + c - a * (c.dot(m) / max(a.dot(m), 0.3)))
		return ring, u - m * (2 * u.dot(m)), w - m * (2 * w.dot(m))
	rings = [None] * n
	if not closed:
		rings[0] = [points[0] + u * (i * half) + w * (j * half) for i, j in corners]
	for k in range(1, n if closed else n - 1):
		rings[k], u, w = joint(k, u, w)
	if closed:
		# the closing corner from the section the last run arrives with (a
		# loop in one plane comes back to the first run's own)
		rings[0], _, _ = joint(0, u, w)
	else:
		rings[n - 1] = [points[n - 1] + u * (i * half) + w * (j * half) for i, j in corners]
	vertices = [v for ring in rings for v in ring]
	faces = []
	for k in range(n if closed else n - 1):
		a, b = 4 * k, 4 * ((k + 1) % n)
		faces += [(a + i, a + (i + 1) % 4, b + (i + 1) % 4, b + i) for i in range(4)]
	if not closed:
		last = 4 * (n - 1)
		faces += [(0, 3, 2, 1), (last, last + 1, last + 2, last + 3)]
	return outward((vertices, faces, [paint] * len(faces)))


def domes_edge():
	# The deck-edge domes, each on its platform, with knees under the
	# platform's ends down to the deck's edge. One on a platform of its own
	# under the catwalk gives its `brackets` out from the hull's side
	# (gallery.bracket) and its `rail`, and one on a pedestal how far its
	# `skirt` runs down below the middle of its sphere, and the radius of its
	# `stem` where that is a post with arms, or its `pedestal`'s at its foot and
	# neck
	pieces = []
	walks = LAYOUT.get("gallery", {})
	runs = [(1 if r["side"] == "starboard" else -1, r["outer"]) for r in walks.get("runs", []) if abs(r.get("floor", walks["floor"]) - walks["floor"]) < 0.5]
	for d in LAYOUT.get("domes_edge", []):
		r = d["diameter"] / 2
		floor = d["floor"]
		top = d.get("top", floor + 2.3 * r)
		side = 1 if d["centre"][1] > 0 else -1
		# the platform's inboard edge on the catwalk's outer edge, edge to edge
		# (inboard of it, the two floors lay in one plane), or carried into
		# the band where none runs, so it meets what it stands off
		inmost = min(abs(p[1]) for p in d["platform"])
		platform = []
		for x, z in d["platform"]:
			if abs(abs(z) - inmost) < 1e-6 and "brackets" not in d:
				edge_z = abs(edge_line(side, x - 0.01, x + 0.01)[0][1])
				catwalk = [outer for s, outer in runs if s == side and outer[0][0] <= x <= outer[-1][0]]
				if catwalk:
					line = catwalk[0]
					k = max(i for i in range(len(line) - 1) if line[i][0] <= x + 1e-9) if x >= line[0][0] else 0
					(ax, az), (bx, bz) = line[k], line[min(k + 1, len(line) - 1)]
					z = az + (bz - az) * (x - ax) / (bx - ax) if abs(bx - ax) > 1e-9 else az
				else:
					z = side * min(abs(z), edge_z - 0.2)
			platform.append([x, z])
		pieces.append(prism(platform, floor - 0.3, floor))
		x, z = d["centre"]
		skirt = d.get("skirt", top - r - floor)
		pieces.append(dome([x, top - r, z], r, skirt))
		if "stem" in d:   # a post of this radius under a ring, on four arms
			foot = top - r - skirt
			pieces.append(shape({"kind": "cylinder", "base": [x, floor - 0.02, z], "axis": [0, 1, 0], "length": foot - floor - 0.25, "radius": d["stem"] * 0.7, "segments": 16}))
			pieces.append(shape({"kind": "cylinder", "base": [x, foot - 0.28, z], "axis": [0, 1, 0], "length": 0.3, "radius": d["stem"], "segments": 20}))
			pieces += [shape({"kind": "box", "centre": [x, foot - 0.32 - k * 0.002, z], "size": [r * 1.7, 0.1, 0.1] if k else [0.1, 0.1, r * 1.7]}) for k in (0, 1)]
			pieces += [shape({"kind": "path", "path": [[x + a * d["stem"] * 0.6, floor + 0.12, z + b * d["stem"] * 0.6], [x + a * r * 0.78, foot - 0.32, z + b * r * 0.78]], "size": 0.06}) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))]
		elif "pedestal" in d:   # a flared foot, this radius at the floor and that at its neck
			wide, neck, tall = *d["pedestal"], top - r - skirt - floor
			pieces.append(shape({"kind": "turned", "centre": [x, floor - 0.02, z], "axis": [0, 1, 0], "segments": 16,
				"profile": [[0.0, 0.0], [0.0, wide], [0.06, wide], [0.06, wide * 0.9], [tall * 0.7, neck], [tall + 0.06, neck], [tall + 0.06, 0.0]]}))
		elif top - r - skirt > floor + 1e-6:
			pieces.append(shape({"kind": "rounded", "centre": [x, (floor + top - r - skirt) / 2, z], "size": [r * 1.35, top - r - skirt - floor, r * 1.35], "along": "y", "radius": 0.08}))
		if "rail" in d:
			pieces.append(shape(gallery_rail(d["rail"], floor, 1.05, 1.1)))
		if "brackets" in d:
			pieces += [shape(p) for b in d["brackets"] for p in gallery_bracket(b)]
			continue
		x0, x1 = min(p[0] for p in d["platform"]), max(p[0] for p in d["platform"])
		reach = max(abs(p[1]) for p in d["platform"])
		for x in (x0 + 0.2, x1 - 0.2):
			inner = edge_line(side, x - 0.01, x + 0.01)
			edge_z = abs(inner[0][1])
			foot = d.get("foot", floor - 0.3 - max(0.8, 0.2 * (reach - edge_z)))
			pieces.append(section([x, side * edge_z], [0, side], [1, 0], [(-1.5, floor - 0.3), (reach - edge_z, floor - 0.3), (0.0, foot),
				(-1.5, foot)], 0.06))
	return pieces


def antennas_edge():
	# The antenna house on the starboard deck edge (layout.antenna_house, edge.py)
	h = LAYOUT.get("antenna_house")
	return [shape(p) for p in antenna_house(h, LAYOUT["deck"]["height"])] if h else []


def coamings():
	# The low coamings on the deck at its edge (layout.coaming): each a wall
	# `height` tall and `width` deep along the edge from x to x, and at its
	# foot its scuppers, `height` tall and `width` wide, dark, one every
	# `pitch` from the one centred at `at`, none where a pillar stands (the
	# pitch nearest each of `pillars`). The foot is built as pillars and
	# scuppers side by side, flush, so neither fights the other
	pieces = []
	deck = LAYOUT["deck"]["height"]
	for c in LAYOUT.get("coaming", []):
		side = 1 if c["side"] == "starboard" else -1
		(x0, x1), paint, s = c["x"], c.get("paint", "coaming"), c.get("scuppers")
		def wall(a, b, bottom, top, paint):
			outer = edge_line(side, a, b)
			inner, _ = offset(outer, side, -c["width"])
			return prism(outer + inner[::-1], deck + bottom, deck + top, paint=paint)
		foot = s["height"] if s else 0.0
		pieces.append(wall(x0, x1, foot, c["height"], paint))
		# its station placards (`placards`: each its `x` run and `height` [from,
		# to] above the deck, in its `paint`, the colours `colours` names in
		# sRGB): plates 5 mm proud of its inboard face
		for name, colour in c.get("colours", {}).items():
			COLOURS[name] = tuple(linear(v) for v in colour) + (1,)
		for p in c.get("placards", []):
			(a, b), (low, high) = p["x"], p["height"]
			face, _ = offset(edge_line(side, a, b), side, -c["width"])
			front, _ = offset(edge_line(side, a, b), side, -(c["width"] + 0.005))
			pieces.append(prism(face + front[::-1], deck + low, deck + high, paint=p["paint"]))
		if not s:
			continue
		cuts = []
		for k in range(math.ceil((x0 - s["at"]) / s["pitch"]), math.floor((x1 - s["at"]) / s["pitch"]) + 1):
			centre = s["at"] + k * s["pitch"]
			if centre - s["width"] / 2 < x0 or centre + s["width"] / 2 > x1:
				continue
			if any(abs(centre - p) < s["pitch"] / 2 for p in s.get("pillars", [])):
				continue
			cuts.append((centre - s["width"] / 2, centre + s["width"] / 2))
		x = x0
		for a, b in cuts:
			pieces += [wall(x, a, 0.0, foot, paint), wall(a, b, 0.0, foot, "dark")]
			x = b
		pieces.append(wall(x, x1, 0.0, foot, paint))
	return pieces


def lens_housing():
	# The landing lens's housing (layout.lens.housing), its parts in the lens's
	# own frame: t along its face, positive inboard; h above its datum; d
	# behind its face, forward. box {t, h, d: [from, to], face}: a block square
	# to the face, its side toward the face's front painted `face` where it is
	# given (the boards: black in front, grey at their sides and backs); drum
	# {t: [from, to], h, d, radius}: a cylinder along the face; bar {from, to:
	# [t, h, d], size}: a strut; chain {posts: [[t, d], ...], h, height,
	# courses, sag}: posts on a floor at h, a chain from each post's top to the
	# next's and one more for each course (that far below the tops), sagging
	# `sag` times its span at mid-span. Each of the lens's lights gets a
	# lamp (lamps.<name> {radius, depth, paint, lens}): a housing behind it
	# with its glass in front, and the cell column its cells (cells {radius,
	# depth, paint}) at the lens's pitch. The engine draws the lights
	# themselves, and no housing of its own for a lens the ship file says is
	# housed
	lens = LAYOUT.get("lens")
	spec = (lens or {}).get("housing")
	if not spec:
		return []
	origin, facing = Vector(lens["position"]), Vector(lens["facing"]).normalized()
	across = Vector((-facing.z, 0.0, facing.x))
	if across.z * origin.z > 0:
		across = -across          # inboard: toward the centreline
	def point(t, h, d):
		return list(origin + across * t + Vector((0.0, h, 0.0)) - facing * d)
	pieces = []
	for p in spec.get("parts", []):
		kind, paint = p["kind"], p.get("paint", "grey")
		if kind == "box":
			(t0, t1), (h0, h1), (d0, d1) = p["t"], p["h"], p["d"]
			outline = [[q[0], q[2]] for q in (point(t0, 0, d0), point(t1, 0, d0), point(t1, 0, d1), point(t0, 0, d1))]
			vertices, faces, paints = prism(outline, origin.y + h0, origin.y + h1, paint=paint)
			if p.get("face"):
				front = at(*point((t0 + t1) / 2, (h0 + h1) / 2, d0))
				k = min(range(len(faces)), key=lambda i: (sum((vertices[j] for j in faces[i]), Vector()) / len(faces[i]) - front).length)
				paints[k] = p["face"]
			pieces.append((vertices, faces, paints))
		elif kind == "panel":
			# an upright sheet between two places [t, d], its face the lights'
			# side
			(ta, da), (tb, db), (h0, h1) = p["from"], p["to"], p["h"]
			run, thick = math.dist(p["from"], p["to"]), p["thickness"]
			nt, nd = -(db - da) / run * thick, (tb - ta) / run * thick
			outline = [[q[0], q[2]] for q in (point(ta, 0, da), point(tb, 0, db), point(tb + nt, 0, db + nd), point(ta + nt, 0, da + nd))]
			vertices, faces, paints = prism(outline, origin.y + h0, origin.y + h1, paint=paint)
			front = at(*point((ta + tb) / 2, (h0 + h1) / 2, (da + db) / 2))
			k = min(range(len(faces)), key=lambda i: (sum((vertices[j] for j in faces[i]), Vector()) / len(faces[i]) - front).length)
			paints[k] = p.get("face", paint)
			pieces.append((vertices, faces, paints))
		elif kind == "web":
			# an upright plate over the line between two places [t, d], its
			# outline [t, h]
			(ta, da), (tb, db) = p["from"], p["to"]
			depth = lambda t: da + (db - da) * (t - ta) / (tb - ta)
			pieces.append(shape({"kind": "solid", "rings": [[point(t, h, depth(t) + k) for t, h in p["outline"]] for k in (0.0, p["thickness"])], "paint": paint}))
		elif kind == "slab":
			# a level plate, its outline [t, d], between two heights
			pieces.append(prism([[q[0], q[2]] for q in (point(t, 0, d) for t, d in p["outline"])], origin.y + p["h"][0], origin.y + p["h"][1], paint=paint))
		elif kind == "drum":
			(t0, t1), h, d = p["t"], p["h"], p["d"]
			pieces.append(shape({"kind": "cylinder", "base": point(t0, h, d), "end": point(t1, h, d), "radius": p["radius"], "segments": 16, "paint": paint}))
		elif kind == "bar":
			pieces.append(shape({"kind": "path", "path": [point(*p["from"]), point(*p["to"])], "size": p["size"], "paint": paint}))
		elif kind == "chain":
			posts, floor, top, steps = p["posts"], p["h"], p["h"] + p["height"], 8
			for t, d in posts:
				pieces.append(bar(point(t, floor, d), point(t, top, d), p.get("post", 0.05), paint))
			for height in [top] + [top - c for c in p.get("courses", [])]:
				for (ta, da), (tb, db) in zip(posts, posts[1:]):
					sag = p["sag"] * math.hypot(tb - ta, db - da)
					line = [point(ta + (tb - ta) * k / steps, height - sag * 4 * k / steps * (1 - k / steps), da + (db - da) * k / steps) for k in range(steps + 1)]
					pieces.append(shape({"kind": "path", "path": line, "size": p.get("size", 0.03), "round": True, "paint": paint}))
		else:
			raise ValueError(f"lens housing part {p.get('name')}: unknown kind {kind}")
	glass = 0.02
	for name, lamp in spec.get("lamps", {}).items():
		for q in lens["lights"].get(name, []):
			front = Vector(q)
			pieces.append(shape({"kind": "cylinder", "base": list(front), "end": list(front - facing * glass), "radius": lamp["radius"], "segments": 16, "paint": lamp["lens"]}))
			pieces.append(shape({"kind": "cylinder", "base": list(front - facing * glass), "end": list(front - facing * lamp["depth"]), "radius": lamp["radius"], "segments": 16, "paint": lamp["paint"]}))
	cells = spec.get("cells")
	if cells:
		for k in range(lens["cells"]):
			h = (k - (lens["cells"] - 1) / 2) * lens["pitch"]
			pieces.append(shape({"kind": "cylinder", "base": point(0, h, 0), "end": point(0, h, cells["depth"]), "radius": cells["radius"], "segments": 16, "paint": cells["paint"]}))
	return pieces


def tubs():
	# The gun tubs on the sponsons' outboard faces (layout.tubs): a floor, a
	# railing round its outboard sides (the outline's open path, from the
	# inboard aft corner round to the inboard forward corner; `chains` of
	# them hung from its posts instead of rails), and a knee at its aft end
	# (and at each of `knee.also`) from the floor's outer edge down to its
	# foot on the face; the gun on the floor is a weapon's mount
	pieces = []
	for t in LAYOUT.get("tubs", []):
		floor = t["floor"]
		pieces.append(prism(t["outline"], floor - 0.2, floor))
		if t.get("chains"):
			pieces += [shape(p) for p in gallery_chains(t["outline"], floor, t["railing"], 2.0, t["chains"])]
		else:
			pieces += railing(t["outline"], floor, {"railing": t["railing"], "posts": 1.5, "toe": 0.1})
		face, edge = t["outline"][0][1], t["outline"][1][1]
		side = 1 if edge > face else -1
		k = t["knee"]
		# its lightening holes (knee.holes: each [out from the face, down
		# from the floor's underside, radius], or an outline of such corners,
		# each rounded at its radius); its outer end upright for
		# knee.toe under the floor before its edge slopes to the foot, which
		# runs level for knee.heel out from the face
		down = lambda q: (q[0], floor - 0.2 - q[1], q[2])
		holes = [down(h) if isinstance(h[0], (int, float)) else eased([down(q) for q in h], 0.1, 3) for h in k.get("holes", [])]
		width = abs(edge - face)
		outer = [(width, floor - 0.2)] + ([(width, floor - 0.2 - k["toe"])] if k.get("toe") else [])
		# its tail into the sponson rising from its foot: level with it, the
		# tail's underside lay in the sponson's bottom where the foot is there
		pieces += [section([x, face], [0, side], [1, 0], [(-0.5, floor - 0.2)] + outer + [(k.get("heel", 0.0), k["foot"])] + ([(0.0, k["foot"])] if k.get("heel") else []) + [(-0.5, k["foot"] + 0.1)], 0.06, holes=holes)
			for x in [k["x"]] + k.get("also", [])]
	return pieces


def net_material():
	# The nets' material: a small net of the nets' cord, the holes cut out
	# (glTF alphaMode MASK: the image's alpha, rounded, as the surface's
	# alpha), on both faces
	if "net" in MATERIALS:
		return MATERIALS["net"]
	m = material("net")
	size, cell, cord = 64, 16, 3
	image = bpy.data.images.new("net", size, size, alpha=True)
	pixels = []
	for v in range(size):
		for u in range(size):
			on = u % cell < cord or v % cell < cord
			pixels += [*COLOURS["net"][:3], 1.0 if on else 0.0]
	image.pixels = pixels
	image.pack()
	tree = m.node_tree
	texture = tree.nodes.new("ShaderNodeTexImage")
	texture.image = image
	bsdf = tree.nodes["Principled BSDF"]
	tree.links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
	cut = tree.nodes.new("ShaderNodeMath")
	cut.operation = "ROUND"
	tree.links.new(texture.outputs["Alpha"], cut.inputs[0])
	tree.links.new(cut.outputs[0], bsdf.inputs["Alpha"])
	m.use_backface_culling = False
	return m


NET_TILE = 0.5   # metres of net in one repeat of its image: 12.5 cm meshes


def netting(name, sheets, parent=None):
	# A node of see-through nets: each {corners: its four corners, sag} a sheet
	# hanging between its corners, lowest in its middle, mapped on its own
	# plane so its meshes come out square
	net_material()
	vertices, faces, places = [], [], []
	steps = 2
	for sheet_ in sheets:
		a, b, c, d = [Vector(q) for q in sheet_["corners"]]
		wide, deep = (d - a).length, (b - a).length
		start = len(vertices)
		for i in range(steps + 1):
			for j in range(steps + 1):
				u, v = i / steps, j / steps
				q = (a * (1 - v) + b * v) * (1 - u) + (d * (1 - v) + c * v) * u
				q = q - Vector((0, sheet_["sag"] * 16 * u * (1 - u) * v * (1 - v), 0))
				vertices.append(at(*q))
				places.append((u * wide / NET_TILE, v * deep / NET_TILE))
		faces += [(start + i * (steps + 1) + j, start + i * (steps + 1) + j + 1, start + (i + 1) * (steps + 1) + j + 1, start + (i + 1) * (steps + 1) + j)
			for i in range(steps) for j in range(steps)]
	obj = node(name, parent=parent, mesh=(vertices, faces, ["net"] * len(faces)))
	# the mesh's vertices are welded and reordered: each found again by its place
	hinge = HINGES[name]
	found = {}
	for v, uv in zip(vertices, places):
		found.setdefault(tuple(round(c, 3) for c in v), []).append(uv)
	layer = obj.data.uv_layers.new(name="net")
	for polygon in obj.data.polygons:
		corners = [found[tuple(round(c, 3) for c in obj.data.vertices[i].co + hinge)] for i in polygon.vertices]
		# where two sheets share a corner, the one whose square is a tile's
		for loop, options in zip(polygon.loop_indices, corners):
			layer.data[loop].uv = options[0]
	return obj


def gallery():
	# The gallery round the deck's edge (layout.gallery, gallery.py): a node of
	# its own, its fixed nets, and on each elevator, riding it, its edge's
	# plates, frames and nets
	g = LAYOUT.get("gallery")
	if not g:
		return
	deck = LAYOUT["deck"]["height"]
	line = lambda side, x0, x1: edge_line(1 if side == "starboard" else -1, x0, x1)
	rods, sheets = gallery_nets(g, deck, line)
	balconies = [q for e in LAYOUT.get("elevators", []) if "perches" in g and well(e) for q in gallery_perches(well(e), e["side"], g["perches"])]
	posts = []
	vertices, faces, paints, smooth = marked([shape(p, posts=posts) for p in gallery_parts(g, deck, line) + rods + balconies])
	node("gallery", mesh=(vertices, faces, paints), smooth=smooth)
	if sheets:
		netting("nets", sheets)
	for e in g.get("elevators", []):
		name = f"elevator_{e['number']}"
		parts, sheets = elevator_edge(e, g, deck, line)
		platform = next(p for p in LAYOUT["elevators"] if p["number"] == e["number"])
		if "chassis" in platform:
			parts += elevator_chassis(platform, deck)
		vertices, faces, paints, smooth = marked([shape(p) for p in parts])
		node(f"{name}_edge", parent=name, mesh=(vertices, faces, paints), smooth=smooth)
		if sheets:
			netting(f"{name}_net", sheets, parent=name)
		# the station markers on its outer edge, riding it
		plates = [p for p in LAYOUT.get("lettering", {}).get("plates", []) if p.get("on") == name]
		if plates:
			middle = [sum(q[k] for q in platform["outline"]) / 4 for k in (0, 1)]
			node(f"{name}_lettering", parent=name, mesh=merge([face(p, middle, "lettering") for p in plates]))
			lettered(f"{name}_lettering", [plate_frame(p, middle) for p in plates])


def facing(points, outward, paint):
	# One face through `points` (ship frame), wound so it faces `outward`
	# (a ship-frame direction): for a mesh with an open edge, whose winding
	# tidy() leaves as built
	corners = [at(*q) for q in points]
	normal = Vector()
	for a, b in zip(corners, corners[1:] + corners[:1]):
		normal += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
	if normal.dot(at(*outward)) < 0:
		corners = corners[::-1]
	return corners, [tuple(range(len(corners)))], [paint]


def between(polygon, z0, z1):
	# The part of a polygon ([[z, y], ...]) between two values of z
	for value, keep in ((z0, 1), (z1, -1)):
		out = []
		for (za, ya), (zb, yb) in zip(polygon, polygon[1:] + polygon[:1]):
			ina, inb = keep * (za - value) >= -1e-9, keep * (zb - value) >= -1e-9
			if ina:
				out.append([za, ya])
			if ina != inb and min(abs(za - value), abs(zb - value)) > 1e-9:
				out.append([value, ya + (yb - ya) * (value - za) / (zb - za)])
		polygon = out
	return polygon


def upper_transom(x0, section):
	# The transom above the walkway (layout.transom). The hull's last section
	# above the walkway's floor ([z, y]: the port foot on the floor, up the
	# port side, across under the deck, down the starboard side and out and in
	# with it to its foot) carried aft from x0 to the face, which is flat at `face` and folds
	# forward along `fold` ([[x, z], ...] from port to starboard) to either
	# side, in line with the gun decks' aft edges; the
	# opening in it, a lip in its plating, and the bay behind (`transom`). The
	# windows, the pole and all that stands on and about the stern (stern.py)
	# in `transom_fittings`
	t, d = LAYOUT["transom"], LAYOUT["deck"]
	x1, floor = t["face"], t["floor"]
	hole, room, back = t["opening"]["outline"], t["opening"]["room"], t["opening"]["back"]
	lip = x1 + t["opening"].get("lip", 0.12)
	deck = round_down(d)
	folds = [[z, x] for x, z in t.get("fold", [])]

	def face_at(z):
		return min(interpolate(z, [q[0] for q in folds], [q[1] for q in folds]) if folds else x1, x0 - 0.02)

	def top(z):
		# the deck's underside over the face, a centimetre into it
		return (deck["under"](face_at(z), z) if deck else d["height"] - d["thickness"]) + 0.01
	shell = []
	profile = [list(q) for q in section]
	level = max(q[1] for q in section)
	# the sides and the soffits, from the hull to the face; nothing across the
	# top, which the deck closes
	middle = [sum(q[0] for q in profile) / len(profile), sum(q[1] for q in profile) / len(profile)]
	stops = sorted({z for z, _ in folds})
	for (za, ya), (zb, yb) in zip(profile, profile[1:]):
		if ya > level - 1e-6 and yb > level - 1e-6:
			continue
		out = [0, zb - za, -(yb - ya)]   # across the edge, in (y, z)
		if out[1] * ((ya + yb) / 2 - middle[1]) + out[2] * ((za + zb) / 2 - middle[0]) < 0:
			out = [0, -out[1], -out[2]]
		shares = [0.0] + sorted((z - za) / (zb - za) for z in stops if abs(zb - za) > 1e-6 and 1e-6 < (z - za) / (zb - za) < 1 - 1e-6) + [1.0]
		points = [[za + (zb - za) * k, ya + (yb - ya) * k] for k in shares]
		for (zc, yc), (ze, ye) in zip(points, points[1:]):
			yc, ye = min(yc, top(zc)), min(ye, top(ze))
			shell.append(facing([[x0, yc, zc], [face_at(zc), yc, zc], [face_at(ze), ye, ze], [x0, ye, ze]], [0, out[1], out[2]], "grey"))
	# the face in upright bands, one between each two of its folds, its top cut
	# to the deck's underside each metre
	whole = [profile[0]] + hole + profile[:0:-1]
	lines = sorted(z for z, _ in profile)
	marks = [lines[0]] + [z for z in stops if lines[0] < z < lines[-1]] + [lines[-1]]
	for za, zb in zip(marks, marks[1:]):
		band = between(whole, za, zb)
		cut = []
		for p, q in zip(band, band[1:] + band[:1]):
			cut.append(p)
			if p[1] > level - 1e-6 and q[1] > level - 1e-6:
				n = max(1, round(abs(q[0] - p[0])))
				cut += [[p[0] + (q[0] - p[0]) * k / n, level] for k in range(1, n)]
		shell.append(facing([[face_at(z), min(y, top(z)), z] for z, y in cut], [-1, 0, 0], "grey"))

	def walls(outline, a, b):
		# the faces round an outline (anticlockwise or not) from x a to b,
		# looking in. In: to the left of each edge as it runs anticlockwise
		# (its middle lies above the ledge where it steps in, so a wall turned
		# toward that faced out of the recess)
		turn = sum(za * yb - zb * ya for (za, ya), (zb, yb) in zip(outline, outline[1:] + outline[:1]))
		for (za, ya), (zb, yb) in zip(outline, outline[1:] + outline[:1]):
			inward = [0, (zb - za) * (1 if turn > 0 else -1), -(yb - ya) * (1 if turn > 0 else -1)]
			shell.append(facing([[a, ya, za], [b, ya, za], [b, yb, zb], [a, yb, zb]], inward, "grey"))
	walls(hole, x1, lip)
	walls(room, lip, back)
	shell.append(facing([[back, y, z] for z, y in room], [-1, 0, 0], "grey"))
	# the plating's back, the bay's own fore side of it
	ring = [room[0]] + hole + room[:0:-1]
	shell.append(facing([[lip, y, z] for z, y in ring], [1, 0, 0], "grey"))
	node("transom", mesh=merge(shell))
	# the outlets (transom.outlets), each a square hole at its y and z on the
	# face, its back dark, and low in it the mouth of its pipe
	outlets, mouths = [], []
	for o in t.get("outlets", []):
		(w, height), y, z = o["size"], o["y"], o["z"]
		corners = [[face_at(z + a * w / 2), y + b * height / 2, z + a * w / 2] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
		(xa, _, za), (xb, _, zb) = corners[0], corners[1]
		normal = Vector((-(zb - za), 0, xb - xa)).normalized()
		outlets.append({"name": "outlet", "outline": corners, "normal": list(normal), "depth": o["depth"], "paint": "grey", "back": "dark"})
		p, foot = o["pipe"], Vector((face_at(z), y - height / 2 + o["pipe"]["radius"] + 0.06, z))
		mouths.append(shape({"kind": "ring", "centre": list(foot - normal * (o["depth"] - 0.01)), "facing": list(normal), "outer": p["radius"], "inner": p["radius"] - 0.04,
			"thickness": o["depth"] - 0.01 - p["inset"], "segments": 20, "paint": "panel"}))
	if outlets:
		pierce(NODES["transom"], outlets)
	# closed pieces, which tidy() turns outward
	fittings = [face(w, [0, 0], "glass") for w in t["windows"]] + mouths
	posts = []
	# the drop-light pole, in two sections where it has a `gap`
	p = t["drop"]
	turn = math.radians(p.get("turn", 0.0))   # from dead aft toward starboard
	plan = [[p["x"] + a * p["depth"] / 2 * math.cos(turn) + b * p["width"] / 2 * math.sin(turn),
		p["z"] - a * p["depth"] / 2 * math.sin(turn) + b * p["width"] / 2 * math.cos(turn)] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	ends = [p["bottom"], *p.get("gap", []), p["top"]]
	for y0, y1 in zip(ends[::2], ends[1::2]):
		fittings.append(prism(plan, y0, y1, paint="yellow"))
	# the stern itself (stern.py): the raked lower transom, the platform, the
	# frames, the landing, the gun deck, the bay's fittings and the chutes
	points = LAYOUT["hull"]["transom"]["points"]
	def half(y, side):
		if y <= points[-1][0]:
			return interpolate(y, [q[0] for q in points], [q[1] for q in points])
		foot = abs(section[-1 if side > 0 else 0][0])
		return foot - (foot - points[-1][1]) * max(0.0, floor - y) / max(1e-6, floor - points[-1][0])
	ring = rounded_ring(d["outline"], deck)
	edge = lambda z: min(a[0] + (b[0] - a[0]) * (z - a[1]) / (b[1] - a[1]) for a, b in zip(ring, ring[1:] + ring[:1]) if min(a[1], b[1]) <= z <= max(a[1], b[1]) and abs(b[1] - a[1]) > 1e-6)
	if "rake" in t:
		fittings += [shape(q, posts=posts) for q in stern_parts(t, half, x0, edge, deck["under"])]
	# the rest as photographed: the recess's mezzanine and cabinet, the
	# scuppers, pipe and chocks; a part that gives a `mark` is a landmark for
	# the photo match at its centre; a `net` a panel of see-through net
	# (net_panels())
	fittings += [shape(q, posts=posts) for q in t.get("details", []) if q["kind"] != "net"]
	for q in t.get("details", []):
		if "mark" in q:
			MARKS[q["mark"]] = (at(*q["centre"]), "transom_fittings")
	vertices, faces, paints, smooth = marked(fittings)
	node("transom_fittings", mesh=(vertices, faces, paints), smooth=smooth)
	net_panels([q for q in t.get("details", []) if q["kind"] == "net"])


def net_panels(panels):
	# Flat panels of net (the port aft sponson's cage), each four `corners` in
	# the ship frame: one node, `net_panels`, in the nets' see-through cord
	# (net_material()), mapped square on each panel's own plane at the nets'
	# NET_TILE, so a vertical panel's meshes come out as the catwalks' do
	if not panels:
		return
	vertices, faces, planes = [], [], []
	for p in panels:
		corners = [at(*q) for q in p["corners"]]
		faces.append(tuple(range(len(vertices), len(vertices) + 4)))
		vertices += corners
		u, v = (corners[1] - corners[0]).normalized(), (corners[3] - corners[0]).normalized()
		planes.append((corners[0], u, v, u.cross(v).normalized()))
	net_material()
	obj = node("net_panels", mesh=(vertices, faces, ["net"] * len(faces)))
	uv = obj.data.uv_layers.new(name="net")
	hinge = HINGES["net_panels"]
	for polygon in obj.data.polygons:
		# its panel: the one whose plane passes through its middle
		middle = polygon.center + hinge
		origin, u, v, _ = min(planes, key=lambda q: abs((middle - q[0]).dot(q[3])))
		for k in polygon.loop_indices:
			co = obj.data.vertices[obj.data.loops[k].vertex_index].co + hinge
			uv.data[k].uv = ((co - origin).dot(u) / NET_TILE, (co - origin).dot(v) / NET_TILE)


def cuboid(centre, axes, sizes, paint="grey"):
	# A box about `centre` (a Blender vector), sizes[i] along axes[i] (three
	# perpendicular unit vectors)
	h = [a * (s / 2) for a, s in zip(axes, sizes)]
	corners = [centre + h[0] * i + h[1] * j + h[2] * k for k in (-1, 1) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
	if axes[0].cross(axes[1]).dot(axes[2]) < 0:
		faces = [f[::-1] for f in faces]   # outward with left-handed axes too (box())
	return corners, faces, [paint] * 6


def loop(centre, axes, sizes, girth, deep, cut, outside="grey", inside="grey"):
	# A rectangular loop of bar in one piece, sizes[0] by sizes[1] overall
	# along axes[0] and axes[1], about `centre` (Blender vectors; axes
	# right-handed): the bar `girth` across in the loop's plane and `deep`
	# along axes[2], its four edges cut back `cut` at 45 degrees, swept round
	# the loop with mitred corners. The faces that look into the loop's
	# middle (the inner face and its two chamfers) are painted `inside`
	assert 0 < cut < min(girth, deep) / 2, "a chamfer leaving each face some flat"
	g, d = girth / 2, deep / 2
	# the bar's section: (out from the bar's middle line in the loop's plane,
	# along axes[2]), round it outward face first
	section = [(g, d - cut), (g, -(d - cut)), (g - cut, -d), (-(g - cut), -d), (-g, -(d - cut)), (-g, d - cut), (-(g - cut), d), (g - cut, d)]
	middle = [sizes[0] / 2 - g, sizes[1] / 2 - g]
	corners = ((1, 1), (-1, 1), (-1, -1), (1, -1))   # round the loop, anticlockwise about axes[2]
	vertices = [centre + axes[0] * (i * (middle[0] + r)) + axes[1] * (j * (middle[1] + r)) + axes[2] * t
		for i, j in corners for r, t in section]
	n = len(section)
	faces, paints = [], []
	for c in range(4):
		for k in range(n):
			a, b = c * n + k, c * n + (k + 1) % n
			faces.append((a, b, ((c + 1) % 4) * n + (k + 1) % n, ((c + 1) % 4) * n + k))
			# the section's edge from point k to k + 1: inward when both its ends
			# lie on the loop's inner side
			paints.append(inside if section[k][0] < 0 and section[(k + 1) % n][0] < 0 else outside)
	return vertices, faces, paints


def chamfered(centre, axes, sizes, cut, paint="grey"):
	# A box as cuboid() makes it, each edge cut back `cut` on both its faces
	# at 45 degrees and each corner a triangle: 24 corners, 26 faces. paint is
	# a name, or a function naming each face's paint from its outward normal in
	# the box's own axes (a tuple)
	assert 0 < cut < min(sizes) / 2, "a chamfer leaving each face some flat"
	half = [s / 2 for s in sizes]
	keys = [(signs, k) for signs in itertools.product((-1, 1), repeat=3) for k in range(3)]
	# each corner of the box is three points, one on each of its faces (the
	# face square to axis k), drawn in `cut` along the other two axes
	local = {(signs, k): Vector([signs[i] * (half[i] if i == k else half[i] - cut) for i in range(3)]) for signs, k in keys}
	sets = [[(s, k) for s, k in keys if k == i and s[i] == sign] for i in range(3) for sign in (-1, 1)]
	sets += [[(s, k) for s, k in keys if k in (i, j) and s[i] == si and s[j] == sj]
		for i, j in ((0, 1), (0, 2), (1, 2)) for si in (-1, 1) for sj in (-1, 1)]
	sets += [[(s, k) for k in range(3)] for s in itertools.product((-1, 1), repeat=3)]
	index = {key: n for n, key in enumerate(keys)}
	faces, paints = [], []
	for face in sets:
		# wound round its outward side (the box is convex about its centre)
		middle = sum((local[key] for key in face), Vector()) / len(face)
		u = (local[face[0]] - middle).normalized()
		w = middle.normalized().cross(u)
		face.sort(key=lambda key: math.atan2((local[key] - middle).dot(w), (local[key] - middle).dot(u)))
		faces.append(tuple(index[key] for key in face))
		normal = (local[face[1]] - local[face[0]]).cross(local[face[2]] - local[face[0]]).normalized()
		paints.append(paint(tuple(normal)) if callable(paint) else paint)
	corners = [centre + sum((axis * c for axis, c in zip(axes, local[key])), Vector()) for key in keys]
	return corners, faces, paints


def hood(spec, place):
	# A hawse pipe's end standing out of the plating (layout.anchors.hood): a
	# barrel round the anchor's shank, its `columns` running round it, each
	# [along, ahead, out] on its rim and [along, ahead] where it stands `base`
	# inside, on a smooth closed curve, `steps` columns to each given one. The
	# rim's height runs smoothly between the `corners` (columns by their place
	# in the list), where it turns sharp. The rim is rolled round into the bore,
	# `lip` inside the outside, which runs to a dark bottom at `bottom`; the
	# barrel's inner end is closed inside the ship at `end`. `place` puts
	# (along, ahead, out) in the scene
	given, corners, steps = spec["columns"], spec["corners"], spec["steps"]
	n, count = len(given), len(given) * spec["steps"]

	def smooth(values):
		# round the loop, a Catmull-Rom curve through the given columns'
		out = []
		for i in range(n):
			p, q, r, t = (values[(i + k) % n] for k in (-1, 0, 1, 2))
			for k in range(steps):
				u = k / steps
				out.append(q + 0.5 * u * (r - p + u * (2 * p - 5 * q + 4 * r - t + u * (3 * (q - r) + t - p))))
		return out

	heights = [0.0] * count
	for start, stop in zip(corners, corners[1:] + [corners[0] + n]):
		span = [i for i in range(start, stop + 1)]
		for k in range((stop - start) * steps + 1):
			heights[(start * steps + k) % count] = monotone(start + k / steps, span, [given[i % n][2] for i in span])
	rim = list(zip(smooth([c[0] for c in given]), smooth([c[1] for c in given])))
	base = list(zip(smooth([c[3] for c in given]), smooth([c[4] for c in given])))

	def inset(ring, distance):
		# a ring drawn in square to itself (it runs clockwise seen from outside)
		out = []
		for k, (x, y) in enumerate(ring):
			(ax, ay), (bx, by) = ring[k - 1], ring[(k + 1) % count]
			length = math.hypot(bx - ax, by - ay)
			out.append((x + (by - ay) / length * distance, y - (bx - ax) / length * distance))
		return out

	lip, foot = spec["lip"], spec["base"]
	middle = [sum(p[i] for p in base) / count for i in range(2)]
	flat = lambda ring, height: [(x, y, height) for x, y in ring]
	rings = [flat([[(p[i] + middle[i]) / 2 for i in range(2)] for p in base], spec["end"]), flat(base, foot)]
	# up the outside, straight from the base to under the lip
	edge = [(*p, h - lip / 2) for p, h in zip(rim, heights)]
	rings += [[tuple(u + (v - u) * k / 3 for u, v in zip(p, q)) for p, q in zip(rings[1], edge)] for k in (1, 2, 3)]
	for turn in (45, 90, 135, 180):
		t = math.radians(turn)
		rings.append([(*p, h - lip / 2 * (1 - math.sin(t))) for p, h in zip(inset(rim, lip / 2 * (1 - math.cos(t))), heights)])
	rings.append(flat(inset(base, lip), spec["bottom"]))
	vertices = [place(*p) for ring in rings for p in ring]
	vertices += [place(*middle, spec["end"]), place(*middle, spec["bottom"])]
	faces, paints, smoothed = [], [], []
	for k in range(count):
		j = (k + 1) % count
		faces.append((len(rings) * count, j, k))
		paints.append("grey")
		for i in range(len(rings) - 1):
			faces.append((i * count + k, i * count + j, (i + 1) * count + j, (i + 1) * count + k))
			paints.append("grey")
		faces.append((len(rings) * count + 1, (len(rings) - 1) * count + k, (len(rings) - 1) * count + j))
		paints.append("dark")
	smoothed = [paint == "grey" for paint in paints]
	return vertices, faces, paints, smoothed


def anchors():
	# The bow's two anchors, housed (layout.anchors, the starboard one; the
	# port one its mirror image). Each hawse pipe's end stands out of the
	# plating as a grey hood(), the anchor's shank running up it and its flukes
	# lying either side of that. What stays outside is the crown: a block on
	# the stock (its edges chamfered, a pin standing out of its forward face)
	# with a slotted plate as wide beyond it (a loop of chamfered bar), and the stock itself, a round bar through the block with round
	# ends. All are placed in the anchor's own axes about its crown: along the
	# stock toward its upper end, `ahead` square to it (forward), and out of
	# the pipe. The crown's pin and the stock's ends are landmarks for the
	# photo match
	a = LAYOUT.get("anchors")
	if not a:
		return
	for paint in ("anchor", "rust", "umber"):
		COLOURS[paint] = tuple(linear(c) for c in a["colour"][paint]) + (1,)
	vertices, faces, paints, smooth = [], [], [], []

	def add(piece, flat=False):
		# every piece a closed solid, turned to face outward by its volume
		piece = outward((*piece, [False] * len(piece[1])) if flat else piece)
		offset = len(vertices)
		vertices.extend(piece[0])
		faces.extend(tuple(i + offset for i in f) for f in piece[1])
		paints.extend(piece[2])
		smooth.extend(piece[3])

	stock, block, plate, pin = a["stock"], a["block"], a["plate"], a["pin"]
	low, high = (at(*p) for p in stock["ends"])
	crown = at(*a["crown"])
	along = (high - low).normalized()
	out = at(*a["out"])
	out = (out - along * out.dot(along)).normalized()
	ahead = out.cross(along)
	if ahead.dot(FORWARD) < 0:
		ahead = -ahead
	place = lambda u, v, w: crown + along * u + ahead * v + out * w
	centre = lambda box: place(*[(p + q) / 2 for p, q in box])
	size = lambda box: [q - p for p, q in box]
	# right-handed axes for the boxes, whichever way the three above run
	axes = (along, ahead, out) if along.cross(ahead).dot(out) > 0 else (along, -ahead, out)
	add(hood(a["hood"], place))
	add(tube(stock["ends"][0], stock["ends"][1], stock["diameter"] / 2, "anchor"))
	for end in (low, high):
		cap = primitive(lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=stock["diameter"] / 2,
			matrix=Matrix.Translation(end) @ along.to_track_quat("Z", "Y").to_matrix().to_4x4()))
		add((cap[0], cap[1], ["anchor"] * len(cap[1]), [True] * len(cap[1])))
	cut = a["chamfer"]
	add(chamfered(centre(block), axes, size(block), cut, "anchor"), flat=True)
	face = place((block[0][0] + block[0][1]) / 2, block[1][1], (block[2][0] + block[2][1]) / 2)
	add(tube(exported(face), exported(face + ahead * pin["length"]), pin["diameter"] / 2, "anchor", segments=12))
	# the plate beyond the block: rust outside and umber on the faces that
	# look into its slot (the photos' shadowed insides), its far end slanting
	# from `out` at its front to `flare` further at its back
	start, (back, front) = block[2][1], plate["ahead"]
	beyond = [block[0], plate["ahead"], [start, plate["out"]]]
	reach = size(beyond)
	ring = loop(centre(beyond), (axes[0], axes[2], axes[0].cross(axes[2])), (reach[0], reach[2]), plate["bar"], reach[1], cut, "rust", "umber")
	add(([p + out * (plate["flare"] * (front - (p - crown).dot(ahead)) / (front - back) * ((p - crown).dot(out) - start) / reach[2]) for p in ring[0]], *ring[1:]), flat=True)
	# the shank, a square bar from the block to the bottom of the bore, and a
	# fluke each side of it, a plate on its outline
	bottom = a["hood"]["bottom"]
	half = a["shank"] / 2
	shank = [[-half, half], [-half, half], [bottom, block[2][0]]]
	add(chamfered(centre(shank), axes, size(shank), cut, "anchor"), flat=True)
	flukes = a["flukes"]
	for side in (1, -1):
		outline = [(side * u, w) for u, w in flukes["outline"]]
		n = len(outline)
		corners = [place(u, v, w) for v in flukes["ahead"] for u, w in outline]
		skin = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(k, n + k, n + (k + 1) % n, (k + 1) % n) for k in range(n)]
		add((corners, skin, ["anchor"] * len(skin)), flat=True)
	for name, side in (("starboard", 1), ("port", -1)):
		for mark, p in (("crown", face), ("stock_top", high), ("stock_bottom", low)):
			MARKS[f"anchor_{mark}_{name}"] = (Vector((p.x, side * p.y, p.z)), "anchors")
	n = len(vertices)
	vertices += [Vector((p.x, -p.y, p.z)) for p in vertices]
	faces += [tuple(i + n for i in reversed(f)) for f in faces]
	node("anchors", mesh=(vertices, faces, paints * 2), smooth=smooth * 2)


def sides():
	# What the hull carries outside its loft: the weapon sponsons and the small
	# deck-edge sponsons with their domes, what hangs on the sides
	# (hull.details; one fixed node); the gallery round the deck's edge; the
	# weapons on the sponsons; and the openings in the hull sides and
	# transom, drawn dark a few centimetres proud of them
	top = LAYOUT["deck"]["height"]
	pieces = [prism(s["outline"], s["bottom"], s["top"]) for s in LAYOUT.get("sponsons", [])]
	# what stands on a sponson (shape()s: a deckhouse, its railings)
	posts = []
	pieces += [shape(d, posts=posts) for s in LAYOUT.get("sponsons", []) for d in s.get("details", [])]
	# what hangs on the hull's sides clear of the sponsons (shape()s: the
	# frame in the starboard bay aft of the island)
	pieces += [shape(d, posts=posts) for d in LAYOUT.get("hull", {}).get("details", [])]
	for s in LAYOUT.get("sponsons", []):
		n = len(s["outline"])
		for k, (x, z) in enumerate(s["outline"]):
			for end in ("bottom", "top"):
				y = s[end][k] if isinstance(s[end], list) else s[end]
				MARKS[f"sponson_{s['name']}_{end}_{k + 1}"] = (at(x, y, z), "sponsons")
	pieces += domes_edge() + antennas_edge() + tubs() + lens_housing() + coamings()
	if pieces:
		vertices, faces, paints, smooth = marked(pieces)
		node("sponsons", mesh=(vertices, faces, paints), smooth=smooth)
		scored(NODES["sponsons"], [b for s in LAYOUT.get("sponsons", []) for b in [s] + s.get("details", []) if b.get("kind", "prism") == "prism"])
	gallery()
	weapons()
	openings = [face(o, [0, 0], "dark") for o in LAYOUT.get("openings", [])]
	if openings:
		node("openings", mesh=merge(openings))


def scored(obj, blocks):
	# Upright blocks ({outline, bottom, top, upper} as prism() takes them)
	# standing one on another: where one's foot and another's top lie at one
	# level, each of the two faces is cut along the other's outline and loses
	# the part the other covers, so the blocks are one. Kept for the strip
	# that shows, a floor hidden under the next flickers through it from far
	# off, and two parts on the same corners the exporter would settle
	level = lambda v: v if isinstance(v, (int, float)) else None
	cuts = []
	for low in blocks:
		for high in blocks:
			y, foot = level(low["top"]), level(high["bottom"])
			if low is high or y is None or foot is None or abs(y - foot) > 1e-6:
				continue
			a, b = low.get("upper") or low["outline"], high["outline"]
			if all(max(min(p[k] for p in a), min(p[k] for p in b)) < min(max(p[k] for p in a), max(p[k] for p in b)) for k in (0, 1)):
				cuts += [(y, 1, a, b), (y, -1, b, a)]
	bm = bmesh.new()
	bm.from_mesh(obj.data)
	bm.normal_update()
	for y, up, own, other in cuts:
		(x0, x1), (z0, z1) = [(min(p[k] for p in own) - 1e-4, max(p[k] for p in own) + 1e-4) for k in (0, 1)]
		faces = [f for f in bm.faces if f.normal.z * up > 0.999 and all(abs(v.co.z - y) < 1e-4 and x0 < v.co.x < x1 and z0 < -v.co.y < z1 for v in f.verts)]
		for p, q in zip(other, other[1:] + other[:1]):
			along = at(q[0] - p[0], 0, q[1] - p[1])
			if along.length > 1e-6:
				geometry = faces + list({e for f in faces for e in f.edges}) + list({v for f in faces for v in f.verts})
				cut = bmesh.ops.bisect_plane(bm, geom=geometry, dist=1e-5, plane_co=at(p[0], y, p[1]), plane_no=along.cross(Vector((0, 0, 1))).normalized())
				faces = [f for f in cut["geom"] if isinstance(f, bmesh.types.BMFace)]
		# (a piece lies to one side of every line it was cut along, so its middle does too)
		middles = [(f, f.calc_center_median()) for f in faces]
		bmesh.ops.delete(bm, geom=[f for f, c in middles if inside((c.x, -c.y), other)], context="FACES_ONLY")
	seam = lambda: [v for v in bm.verts if any(abs(v.co.z - y) < 1e-4 for y, *_ in cuts)]
	bmesh.ops.remove_doubles(bm, verts=seam(), dist=1e-4)
	# a corner one block's cuts left along the other's edge splits that edge
	# too, or the two sides of it part by a hair
	for v in seam():
		for e in list(bm.edges):
			a, b = (w.co for w in e.verts)
			if v in e.verts or abs(a.z - v.co.z) > 1e-4 or abs(b.z - v.co.z) > 1e-4:
				continue
			t = (v.co - a).dot(b - a) / (b - a).length_squared
			if 0 < t < 1 and (a.lerp(b, t) - v.co).length < 1e-4:
				bmesh.utils.edge_split(e, e.verts[0], t)
	bmesh.ops.remove_doubles(bm, verts=seam(), dist=1e-4)
	bm.to_mesh(obj.data)
	bm.free()


def basis(axis):
	# A unit vector along `axis` (ship frame) and two square to it and to each
	# other
	n = Vector(axis).normalized()
	u = n.cross(Vector((0, 1, 0)) if abs(n.y) < 0.9 else Vector((1, 0, 0))).normalized()
	return n, u, n.cross(u)


def spun(centre, axis, profile, segments=24, paint="grey", closed=False, paints=None):
	# A solid turned about the line through `centre` (ship frame) along `axis`:
	# profile [[along, radius], ...], `along` metres along the axis from the
	# centre. A radius of 0 closes it to a point and an open end is capped
	# flat; `closed` joins the profile's last point to its first instead (a
	# ring: a tyre's carcass) and caps nothing. `paints` gives each step of the
	# profile its own paint. (vertices, faces, paints, smooth): the turned
	# bands smooth, the caps flat
	c = Vector(centre)
	n, u, w = basis(axis)
	vertices, rings = [], []
	for a, r in profile:
		if r <= 1e-6:
			rings.append([len(vertices)])
			vertices.append(at(*(c + n * a)))
			continue
		rings.append(list(range(len(vertices), len(vertices) + segments)))
		vertices += [at(*(c + n * a + (u * math.cos(2 * math.pi * k / segments) + w * math.sin(2 * math.pi * k / segments)) * r)) for k in range(segments)]
	faces, out, smooth = [], [], []
	steps = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
	for i, (low, high) in enumerate(steps):
		band = paints[i] if paints else paint
		for k in range(segments):
			a, b = k, (k + 1) % segments
			if len(low) == 1 and len(high) == 1:
				continue
			faces.append((low[0], high[a], high[b]) if len(low) == 1 else (low[a], high[0], low[b]) if len(high) == 1 else (low[a], high[a], high[b], low[b]))
			out.append(band)
			smooth.append(True)
	if not closed:
		for ring, band in ((rings[0], paints[0] if paints else paint), (rings[-1], paints[-1] if paints else paint)):
			if len(ring) > 1:
				faces.append(tuple(ring))
				out.append(band)
				smooth.append(False)
	return vertices, faces, out, smooth


def lofted(rings, paint="grey", smooth=False, closed=False):
	# A solid through rings of as many points each (ship frame), corner for
	# corner: its sides, smooth where asked, and a flat cap on either end, or
	# with `closed` the last ring joined to the first. (vertices, faces,
	# paints, smooth)
	n, count = len(rings[0]), len(rings)
	vertices = [at(*q) for ring in rings for q in ring]
	faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) % count * n + (k + 1) % n, (i + 1) % count * n + k) for i in range(count if closed else count - 1) for k in range(n)]
	marks = [smooth] * len(faces)
	if not closed:
		faces += [tuple(range(n - 1, -1, -1)), tuple(range((count - 1) * n, count * n))]
		marks += [False, False]
	return vertices, faces, [paint] * len(faces), marks


def sweep(path, radius, segments=8, paint="grey"):
	# A round bar along a line of points (ship frame), `radius` across or one
	# radius per point: a ring at every point, square to the line's mean
	# direction there and widened so a bend keeps its thickness, carried round
	# the line without twisting, and a flat cap at each end. A rope, a hose, a
	# cable. (vertices, faces, paints, smooth)
	points = [Vector(q) for q in path]
	radii = radius if isinstance(radius, (list, tuple)) else [radius] * len(points)
	runs = [(b - a).normalized() for a, b in zip(points, points[1:])]
	tangents = [runs[0]] + [(a + b).normalized() if (a + b).length > 1e-6 else b for a, b in zip(runs, runs[1:])] + [runs[-1]]
	_, u, _ = basis(tangents[0])
	vertices, rings = [], []
	for i, (q, t) in enumerate(zip(points, tangents)):
		if i:
			u = tangents[i - 1].rotation_difference(t) @ u
			u = (u - t * u.dot(t)).normalized()
		w = t.cross(u)
		# a mitred ring: as much wider as the bend's half angle asks, so the
		# bar does not pinch at a corner
		widen = 1 / max(0.5, runs[min(i, len(runs) - 1)].dot(t))
		rings.append(len(vertices))
		vertices += [at(*(q + (u * math.cos(2 * math.pi * k / segments) + w * math.sin(2 * math.pi * k / segments)) * radii[i] * widen))
			for k in range(segments)]
	faces = [(r + k, r + (k + 1) % segments, s + (k + 1) % segments, s + k) for r, s in zip(rings, rings[1:]) for k in range(segments)]
	smooth = [True] * len(faces)
	faces += [tuple(range(rings[0] + segments - 1, rings[0] - 1, -1)), tuple(range(rings[-1], rings[-1] + segments))]
	smooth += [False, False]
	return vertices, faces, [paint] * len(faces), smooth


def reeved(path, step=math.radians(15)):
	# A rope's line (ship frame points) through `path`: its ends {"at": point}
	# and the sheaves it runs round between them, {"sheave": centre, "axis",
	# "radius": the groove's pitch radius, "turn": 1 to run round it
	# anticlockwise about its axis, -1 clockwise}. Each straight run leaves one
	# sheave and meets the next on their tangents, found by turns (each
	# sheave's tangent points from its neighbours' until they settle), and the
	# rope wraps each sheave's groove between them
	nodes = []
	for q in path:
		if "sheave" in q:
			n, u, w = basis(q["axis"])
			nodes.append({"centre": Vector(q["sheave"]), "n": n, "u": u, "w": w, "r": q["radius"], "turn": q.get("turn", 1), "in": None, "out": None})
		else:
			nodes.append({"at": Vector(q["at"])})
	if "at" not in nodes[0] or "at" not in nodes[-1]:
		raise ValueError("a rope ends at points, not on sheaves")

	def on(s, angle):
		return s["centre"] + (s["u"] * math.cos(angle) + s["w"] * math.sin(angle)) * s["r"]

	def seen(i, j):
		# where node j's part of the rope is, as node i reaches toward it
		other = nodes[j]
		if "at" in other:
			return other["at"]
		key = "out" if j < i else "in"
		return on(other, other[key]) if other[key] is not None else other["centre"]

	for _ in range(30):
		for i, s in enumerate(nodes):
			if "at" in s:
				continue
			for j, key in ((i - 1, "in"), (i + 1, "out")):
				d = seen(i, j) - s["centre"]
				d = d - s["n"] * d.dot(s["n"])
				angle = math.atan2(d.dot(s["w"]), d.dot(s["u"]))
				spread = math.acos(min(1.0, s["r"] / max(d.length, 1e-9)))
				s[key] = angle + s["turn"] * spread if key == "in" else angle - s["turn"] * spread
	line = []
	for s in nodes:
		if "at" in s:
			line.append(s["at"])
			continue
		wrap = ((s["out"] - s["in"]) * s["turn"]) % (2 * math.pi)
		if wrap > 2 * math.pi - 1e-3:
			wrap = 0.0
		count = max(1, math.ceil(wrap / step))
		line += [on(s, s["in"] + s["turn"] * wrap * k / count) for k in range(count + 1)]
	return [list(q) for q in line]


def tyre(p, paint="dark"):
	# A wheel standing about its axle: `centre` the middle of the tyre's width,
	# `axis` out from the vehicle; the tyre's carcass turned with rounded
	# shoulders and a bulging sidewall, its lugs (lugs {count each side, depth,
	# width, lean: how far round the tread a lug runs from the shoulder in, the
	# same way from either shoulder, so that they make chevrons, and
	# reach: how far past the middle, of the half width}) standing on its tread
	# alternately from either shoulder, and a dished rim (`rim` its lip's
	# diameter, `dish` how far its disc sits in from the lip, `hub` the boss's
	# diameter) with `bolts` round the boss. (vertices, faces, paints, smooth)
	c = Vector(p["centre"])
	n, u, w = basis(p["axis"])
	segments = p.get("segments", 32)
	R, half = p["diameter"] / 2, p["width"] / 2
	lugs = p.get("lugs")
	depth = lugs["depth"] if lugs else 0.0
	crown, rim = R - depth, p["rim"] / 2
	wall = crown - rim
	# the carcass's section, from the rim's lip on the inner face round the
	# outside to the outer face's lip, closed along the bead seat
	section = [(-0.86, 0.0), (-1.03, 0.4), (-0.96, 0.82), (-0.75, 1.0), (0.75, 1.0), (0.96, 0.82), (1.03, 0.4), (0.86, 0.0)]
	pieces = [spun(c, n, [(a * half, rim + 0.01 + h * (wall - 0.01)) for a, h in section], segments, paint, closed=True)]
	if lugs:
		count, width, lean, reach = lugs["count"], lugs["width"], lugs.get("lean", 0.3), lugs.get("reach", 0.1)
		for side in (-1, 1):
			for k in range(count):
				centre = 2 * math.pi * (k + (0.5 if side > 0 else 0)) / count
				# from over the shoulder in to past the middle: the lug's foot
				# sunk a little into the carcass, its top falling away over
				# the shoulder
				stations = [(side * half * 0.97, crown - 0.22 * wall, R - 0.12 * wall), (-side * half * reach, crown - 0.01, R)]
				vertices, rings = [], []
				for along, low, high in stations:
					t = (half * 0.99 - side * along) / (half * (0.99 + reach))
					angle = centre + lean * t / R
					ring = []
					for radius in (low, high):
						for e in (-0.5, 0.5):
							a = angle + e * width / R
							ring.append(len(vertices))
							vertices.append(at(*(c + n * along + (u * math.cos(a) + w * math.sin(a)) * radius)))
					rings.append(ring)
				faces = [tuple(rings[0][i] for i in (0, 1, 3, 2)), tuple(rings[-1][i] for i in (0, 2, 3, 1))]
				for a, b in zip(rings, rings[1:]):
					for i, j in ((0, 1), (1, 3), (3, 2), (2, 0)):
						faces.append((a[i], a[j], b[j], b[i]))
				pieces.append((vertices, faces, [paint] * len(faces), [False] * len(faces)))
	# the rim: its disc `dish` in from the lip, the boss proud of the disc
	face, dish, boss = half * 0.86, p.get("dish", 0.1), p.get("hub", 0.3) / 2
	rim_paint = p.get("paint_rim", "white")
	pieces.append(spun(c, n, [(face - dish + 0.06, 0), (face - dish + 0.06, boss * 0.6), (face - dish, boss), (face - dish, boss * 1.9),
		(face, rim - 0.015), (face - 0.025, rim + 0.02), (-face, rim + 0.02), (-face, 0)], segments, rim_paint))
	bolts = p.get("bolts")
	if bolts:
		nut = boss * 0.14
		for k in range(bolts):
			a = 2 * math.pi * (k + 0.5) / bolts
			foot = c + n * (face - dish) + (u * math.cos(a) + w * math.sin(a)) * boss * 1.4
			pieces.append(spun(foot, n, [(0, nut), (nut * 1.5, nut), (nut * 1.5, 0)], 6, rim_paint))
	return merge_smooth(pieces)


def outward(piece):
	# Each closed solid in a piece wound outward: its faces grouped by the
	# vertices they share, and a group enclosing a negative volume turned
	# over. A vehicle's parts touch one another, and welded together where
	# they meet they make solids that are not closed, which tidy() leaves as
	# built (a box from shape() inward, a reflected part inside out)
	vertices, faces = piece[0], piece[1]
	parent = list(range(len(vertices)))

	def root(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i

	for f in faces:
		for i in f[1:]:
			parent[root(i)] = root(f[0])
	# each group's volume measured from one of its own vertices, in double
	# precision: from the ship's origin, in Blender's single-precision
	# vectors, the rounding of terms 80 m out swamped a small plate's
	# volume and turned good parts over at random
	volume, origin = {}, {}
	for f in faces:
		g = root(f[0])
		o = origin.setdefault(g, tuple(vertices[f[0]]))
		p = [tuple(c - d for c, d in zip(vertices[i], o)) for i in f]
		a = p[0]
		for b, c in zip(p[1:], p[2:]):
			volume[g] = volume.get(g, 0.0) + a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])
	faces = [tuple(reversed(f)) if volume[root(f[0])] < 0 else tuple(f) for f in faces]
	return (vertices, faces) + tuple(piece[2:])


def merge_smooth(pieces):
	# merge() keeping each face's smooth mark (False for a piece without any)
	vertices, faces, paints = merge(pieces)
	smooth = [s for piece in pieces for s in (piece[3] if len(piece) > 3 else [False] * len(piece[1]))]
	return vertices, faces, paints, smooth


def marked(pieces):
	# merge_smooth(), a radome smooth whether its piece says so or not
	vertices, faces, paints, smooth = merge_smooth(pieces)
	return vertices, faces, paints, [s or p in SMOOTHED for s, p in zip(smooth, paints)]


def standing(p):
	# Where a parked vehicle stands (layout.vehicles.parked): its kind's own
	# frame (x forward from the middle of its footprint, y up from the deck, z
	# to starboard) carried to its place on the deck and turned to its heading,
	# positive to port
	x, z = p["at"]
	return Matrix.Translation(at(x, p.get("deck", LAYOUT["deck"]["height"]), z)) @ Matrix.Rotation(math.radians(p["heading"]), 4, "Z")


def footprint(p):
	# A parked vehicle as the server collides with it: its kind's footprint,
	# `size` [length, height, width] about its middle, turned to its heading
	# (positive to port) and carried to its place, and its top
	length, height, width = LAYOUT["vehicles"]["kinds"][p["kind"]]["size"]
	x, z = p["at"]
	a = math.radians(p["heading"])
	corners = [(u * length / 2, w * width / 2) for u, w in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	outline = [[round(x + u * math.cos(a) + w * math.sin(a), 3), round(z - u * math.sin(a) + w * math.cos(a), 3)] for u, w in corners]
	return {"kind": p["kind"], "outline": outline, "top": round(p.get("deck", LAYOUT["deck"]["height"]) + height, 3)}


def vehicles():
	# The deck's vehicles (layout.vehicles; decision 16 as amended): each
	# parked one its kind's parts, carried to where it stands, all in one
	# node, which the engine leaves out of what it measures from the model
	v = LAYOUT.get("vehicles")
	if not v or not v.get("parked"):
		return
	# a part marked `mirror` stands on both sides: as given, and reflected
	# across the vehicle's middle (its z)
	reflect = Matrix.Scale(-1, 4, (0, 1, 0))
	pieces = []
	for p in v["parked"]:
		frame = standing(p)
		for part in v["kinds"][p["kind"]]["parts"]:
			pieces.append(outward(shape(part, frame)))
			if part.get("mirror"):
				pieces.append(outward(shape(part, frame @ reflect)))
	vertices, faces, paints, smooth = merge_smooth(pieces)
	node("vehicles", mesh=(vertices, faces, paints), smooth=smooth)


def single_layers():
	# One UV layer a mesh: where a mesh carries the weathering's atlas and
	# another layer (the deck's paint on an elevator's top or a deflector's
	# face, the lettering on the island's faces), the other is dropped, so
	# every material reads the first UV set. The engine puts each material's
	# images back by name on that set (engine.ts carrier_images), so a
	# material reading a second set showed the wrong part of its image. The
	# atlas layer began as a copy of the other (weathered() makes it from
	# the active layer) and the bake moves only its groups' faces, so the
	# other faces already hold their own mapping in it
	for o in bpy.data.objects:
		if o.type != "MESH" or "atlas" not in o.data.uv_layers or len(o.data.uv_layers) < 2:
			continue
		others = [layer.name for layer in o.data.uv_layers if layer.name != "atlas"]
		if len(others) != 1:
			raise RuntimeError(f"{o.name}: the atlas and {others}: which layer each face reads is not known")
		o.data.uv_layers.remove(o.data.uv_layers[others[0]])
		atlas = o.data.uv_layers["atlas"]
		o.data.uv_layers.active = atlas
		atlas.active_render = True


def posed(names):
	# Each named joint, and every joint that follows it, turned to the end of
	# its keys (a deflector raised, its crank and rod at the panel's angle);
	# returns what puts them back. A joint's axis is the exported frame's,
	# its node's parent's frame at rest; a follower's keys take its leader's
	# value as their input
	return stood({name: JOINTS[name]["keys"][-1][1] for name in names})


def stood(values):
	# Each named joint turned or slid to its value, the joints that follow
	# one along with it; returns what puts them back
	kept = []
	for name, j in JOINTS.items():
		leader = name if name in values else j.get("follows")
		if leader not in values:
			continue
		value = values[leader]
		if name != leader:
			xs, ys = zip(*j["keys"])
			value = interpolate(value, xs, ys)
		gx, gy, gz = j["axis"]   # the exported frame's (x, z, -y) back to Blender's
		o = NODES[name]
		kept.append((o, o.rotation_mode, tuple(o.rotation_axis_angle), tuple(o.location)))
		if j["motion"] == "rotate":
			o.rotation_mode = "AXIS_ANGLE"
			o.rotation_axis_angle = (value, gx, -gz, gy)
		else:
			o.location = o.location + Vector((gx, -gz, gy)) * value
	bpy.context.view_layer.update()

	def undo():
		for o, mode, angle, place in kept:
			o.rotation_axis_angle = angle
			o.rotation_mode = mode
			o.location = place
		bpy.context.view_layer.update()
	return undo


# How she can stand, for clean_up(): the degrees her mounts are trained from
# rest, and how far through its keys every other joint is
STANDS = ((0, 0.0), (70, 1.0), (-70, 0.5), (140, 0.25), (-140, 0.75))
# Left whole by clean_up(): what the checks and the damage's prisms read as
# closed bodies, and what the engine reads by name
WHOLE = {"hull", "hull_underwater", "hull_blisters", "wells", "deck", "deck_underside", "deck_skirt"}


def clean_up(work, cache=None):
	# Leaves out every face that shows to no line of sight from the open,
	# however she stands (unseen.py looks), so that it costs neither
	# triangles nor room on its sheet. The faces left keep the normals they
	# had at their corners, which a smooth neighbour gone would turn
	import numpy as np
	stands = []
	for turned, part in STANDS:
		values = {}
		for name, j in JOINTS.items():
			first, last = j["keys"][0][1], j["keys"][-1][1]
			if not j.get("follows"):
				values[name] = math.radians(turned) if name.endswith("_train") else first + part * (last - first) if part or turned else 0.0
		undo = stood(values)
		places, owner, face = triangles(faces=True)
		undo()
		stands.append(places.astype(np.float32))
	objs = [o for o in bpy.data.objects if o.type == "MESH"]
	through = {m.name for m in bpy.data.materials if m.name in BOTH or m.diffuse_color[3] < 1 or m.name == "lettering" and LAYOUT.get("lettering", {}).get("cutout")}
	clear = np.concatenate([np.array([o.data.materials[p.material_index].name in through if o.data.materials else False for p in o.data.polygons], bool)[face[owner == o.name]] for o in objs])
	asked = ~clear & ~np.isin(owner, list(WHOLE))
	with tempfile.TemporaryDirectory(dir=work) as folder:
		np.savez(Path(folder) / "in.npz", stands=np.stack(stands), asked=asked, solid=~clear)
		subprocess.run(["python3", "-I", str(HERE / "unseen.py"), str(Path(folder) / "in.npz"), str(Path(folder) / "out.npy")] + ([str(cache)] if cache else []), check=True)
		show = np.load(Path(folder) / "out.npy") | ~asked
	before, left = len(show), 0
	for o in objs:
		mine = owner == o.name
		keep = np.zeros(len(o.data.polygons), bool)
		keep[face[mine][show[mine]]] = True   # a face shows if any triangle of it does
		if not keep.any():
			print(f"clean up: nothing of {o.name} shows; left whole")
			keep[:] = True
		if not keep.all():
			without(o, keep)
		o.data.calc_loop_triangles()
		left += len(o.data.loop_triangles)
	print(f"clean up: {left} triangles, from {before}", flush=True)


# Never moved by part(): the hull and the deck, which the checks measure and
# others stand against
STILL = {"hull", "hull_underwater", "deck", "deck_underside", "deck_skirt", "texture"}


def part():
	# Pieces that share a face's plane set apart (apart.py), those that move
	# together at once: what never moves, and what rides each joint
	import numpy as np
	sys.path[:0] = [str(HERE)]
	import apart
	bpy.context.view_layer.update()
	rides = {}
	for o in sorted((o for o in bpy.data.objects if o.type == "MESH" and len(o.data.polygons)), key=lambda o: o.name):
		joint = o
		while joint and joint.name not in JOINTS:
			joint = joint.parent
		rides.setdefault(joint.name if joint else "", []).append(o)
	moved = 0
	for joint, objs in sorted(rides.items()):
		places, faces, paint, edges, still, start = [], [], [], [], [], 0
		for o in objs:
			data = o.data
			data.calc_loop_triangles()
			index, slot = np.empty(len(data.loop_triangles) * 3, np.int64), np.empty(len(data.loop_triangles), np.int64)
			data.loop_triangles.foreach_get("vertices", index)
			data.loop_triangles.foreach_get("material_index", slot)
			joined = np.empty(len(data.edges) * 2, np.int64)
			data.edges.foreach_get("vertices", joined)
			names = np.array([m.name if m else "" for m in data.materials] or [""])
			places.append(placed(o))
			faces.append(index.reshape(-1, 3) + start)
			paint.append(names[np.minimum(slot, len(names) - 1)])
			edges.append(joined.reshape(-1, 2) + start)
			held = np.zeros(len(data.vertices), bool)
			held[index.reshape(-1, 3)[paint[-1] == "deck"]] = True   # what is walked and landed on stays
			still.append(held | (o.name in STILL))
			start += len(data.vertices)
		places, edges = np.concatenate(places), np.concatenate(edges)
		piece, moves = apart.pieces(start, edges), 0
		for again in range(2):   # a face let in can come level with a third
			more, short = apart.apart(places + moves, np.concatenate(faces), piece, np.concatenate(paint), np.concatenate(still))
			moves = moves + more
			if not more.any():
				break
		moved += int(moves.any(1).sum())
		for p, why in short:
			print(f"part: {why}: two faces in one plane near {exported(Vector(places[p].tolist()))}")
		at = 0
		for o in objs:
			some = moves[at:at + len(o.data.vertices)]
			at += len(some)
			if some.any():
				co = np.empty(len(some) * 3, np.float32)
				o.data.vertices.foreach_get("co", co)
				o.data.vertices.foreach_set("co", (co.reshape(-1, 3) + some @ np.linalg.inv(np.array(o.matrix_world)[:3, :3]).T).astype(np.float32).ravel())
				o.data.update()
	print(f"part: {moved} corners of pieces lying in one plane set apart", flush=True)


def without(obj, keep):
	# The object's mesh with only the faces `keep` marks, each corner's
	# normal as it was
	import numpy as np
	data = obj.data
	corner = np.repeat(keep, [p.loop_total for p in data.polygons])
	ways = np.empty(len(data.loops) * 3, np.float32)
	data.corner_normals.foreach_get("vector", ways)

	def corners():
		at, index = np.empty(len(data.vertices) * 3, np.float32), np.empty(len(data.loops), np.int64)
		data.vertices.foreach_get("co", at)
		data.loops.foreach_get("vertex_index", index)
		return at.reshape(-1, 3)[index]
	was = corners()[corner]
	bm = bmesh.new()
	bm.from_mesh(data)
	bm.faces.ensure_lookup_table()
	bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.flatnonzero(~keep)], context="FACES_ONLY")
	bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context="EDGES")
	bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
	bm.to_mesh(data)
	bm.free()
	if not np.array_equal(corners(), was):
		raise RuntimeError(f"{obj.name}: its faces left are not in the order they were")
	if any(p.use_smooth for p in data.polygons):
		wear(data, ways.reshape(-1, 3)[corner])


def interpolate(x, xs, ys):
	# Piecewise linear, held at the ends
	if x <= xs[0]:
		return ys[0]
	for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
		if x <= x1:
			return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
	return ys[-1]


def monotone(x, xs, ys):
	# A monotone cubic through the knots (Fritsch-Carlson), held at the ends:
	# it never overshoots between them, and turns level at a knot where the
	# run changes direction
	if x <= xs[0]:
		return ys[0]
	if x >= xs[-1]:
		return ys[-1]
	h = [b - a for a, b in zip(xs, xs[1:])]
	d = [(b - a) / w for a, b, w in zip(ys, ys[1:], h)]
	m = [d[0]] + [0.0 if d[k - 1] * d[k] <= 0 else 3 * (h[k - 1] + h[k]) / ((2 * h[k] + h[k - 1]) / d[k - 1] + (h[k] + 2 * h[k - 1]) / d[k])
		for k in range(1, len(d))] + [d[-1]]
	k = max(i for i in range(len(h)) if xs[i] <= x)
	t = (x - xs[k]) / h[k]
	return (ys[k] * (2 * t ** 3 - 3 * t ** 2 + 1) + h[k] * m[k] * (t ** 3 - 2 * t ** 2 + t)
		+ ys[k + 1] * (-2 * t ** 3 + 3 * t ** 2) + h[k] * m[k + 1] * (t ** 3 - t ** 2))


def earcut(points):
	# Triangles (as positions in the list) filling a simple polygon given as
	# 2D points in order, each wound as the polygon runs. Consecutive points
	# that coincide (two rings' knuckles a centimetre apart, seen along the
	# ship) are one corner, the second joined in by a sliver triangle so every
	# edge of the polygon is an edge of a triangle
	same = lambda p, q: abs(p[0] - q[0]) < 1e-6 and abs(p[1] - q[1]) < 1e-6
	slots = []
	for k, p in enumerate(points):
		if slots and same(points[slots[-1][-1]], p):
			slots[-1].append(k)
		else:
			slots.append([k])
	if len(slots) > 1 and same(points[slots[-1][-1]], points[slots[0][0]]):
		slots[0] = slots.pop() + slots[0]
	triangles = []
	for k, slot in enumerate(slots):
		after = slots[(k + 1) % len(slots)][0]
		triangles += [(slot[t], slot[t + 1], after) for t in range(len(slot) - 1)]
	corners = [slot[0] for slot in slots]
	if len(corners) < 3:
		# no area: a fan, which still carries every edge
		return triangles + [(corners[0], corners[t], corners[t + 1]) for t in range(1, len(corners) - 1)]
	cross = lambda a, b, c: (points[b][0] - points[a][0]) * (points[c][1] - points[a][1]) - (points[b][1] - points[a][1]) * (points[c][0] - points[a][0])
	turn = 1 if sum(points[a][0] * points[b][1] - points[b][0] * points[a][1] for a, b in zip(corners, corners[1:] + corners[:1])) >= 0 else -1

	def inside(q, a, b, c):
		return all(turn * cross(u, v, q) >= -1e-12 for u, v in ((a, b), (b, c), (c, a)))

	while len(corners) > 3:
		best = None
		for k in range(len(corners)):
			a, b, c = corners[k - 1], corners[k], corners[(k + 1) % len(corners)]
			bend = turn * cross(a, b, c)
			if bend > 1e-12 and not any(inside(q, a, b, c) for q in corners if q not in (a, b, c) and not any(same(points[q], points[r]) for r in (a, b, c))):
				best = k
				break
			if best is None or bend > turn * cross(corners[best - 1], corners[best], corners[(best + 1) % len(corners)]):
				best = k   # none clean yet: the most convex corner, should none be found
		triangles.append((corners[best - 1], corners[best], corners[(best + 1) % len(corners)]))
		corners.pop(best)
	return triangles + [tuple(corners)]


def ribboned(on, back, width=0.03):
	# Triangles (as pairs: which line, 0 or 1, and the place in it) filling the
	# region between two lines of 2D points that run the same way (a section of
	# the hull and the next, a centimetre along her), wound out along `on` and
	# home along `back`. Where the two run together from either end, within
	# `width`, a strip from corner to corner; what is left between them cut by
	# earcut(). Cut whole, a strip of next to no width with its corners in line
	# had no clean corner to cut first, and folded back over itself in two
	# faces lying back to back (15 m2 under the port quarter)
	lines, found, ends = (on, back), [], []

	def off(p, a, b):
		# how far a point lies from a stretch
		way = (b[0] - a[0], b[1] - a[1])
		square = way[0] ** 2 + way[1] ** 2
		t = max(0.0, min(1.0, ((p[0] - a[0]) * way[0] + (p[1] - a[1]) * way[1]) / square)) if square else 0.0
		return math.dist(p, (a[0] + way[0] * t, a[1] + way[1] * t))

	for step in (1, -1):
		here = [ends[0][k] if ends else 0 for k in (0, 1)] if step > 0 else [len(line) - 1 for line in lines]
		stop = [len(line) - 1 for line in lines] if step > 0 else ends[0]
		if math.dist(on[here[0]], back[here[1]]) < width:
			while True:
				follow = []
				for k in (0, 1):
					if here[k] == stop[k]:
						continue
					there = here[1 - k] + (step if here[1 - k] != stop[1 - k] else 0)
					p = lines[k][here[k] + step]
					if off(p, lines[1 - k][here[1 - k]], lines[1 - k][there]) < width:
						follow.append((math.dist(p, lines[k][here[k]]), k))
				if not follow:
					# the one that lags runs on past the other: up to its next
					# corner, so what is left starts square across
					follow = [(0, k) for k in (0, 1) if here[k] != stop[k] and math.dist(lines[k][here[k]], lines[1 - k][here[1 - k]]) >= width
						and off(lines[1 - k][here[1 - k]], lines[k][here[k]], lines[k][here[k] + step]) < width]
				if not follow:
					break
				k = min(follow)[1]
				corners = [(k, here[k]), (k, here[k] + step), (1 - k, here[1 - k])]
				found.append(tuple(corners if (k == 0) == (step > 0) else corners[::-1]))
				here[k] += step
		ends.append(here)
	(a0, b0), (a1, b1) = ends
	loop = [(0, q) for q in range(a0, a1 + 1)] + [(1, q) for q in range(b1, b0 - 1, -1)]
	if len(loop) > 2:
		found += [tuple(loop[q] for q in t) for t in earcut([lines[k][q] for k, q in loop])]
	return found


def edge(outlines, x, side):
	# The deck's edge at x on one side (+1 starboard, -1 port): the outermost
	# crossing of the plan outlines with the line at x, held at the deck's ends
	low = min(p[0] for o in outlines for p in o)
	high = max(p[0] for o in outlines for p in o)
	x = min(max(x, low + 1e-6), high - 1e-6)
	best = None
	for o in outlines:
		for a, b in zip(o, o[1:] + o[:1]):
			if (a[0] - x) * (b[0] - x) <= 0 and a[0] != b[0]:
				z = a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
				if best is None or z * side > best * side:
					best = z
	return best


def bulb_form(b):
	# The bulbous bow's shape (hull.bulb), as two functions of x: its section's
	# foot, widest height and top, and its half-breadth at a height. Its full
	# section is b["outline"] ([y, half-breadth] from its foot up), its top
	# drawn up to b["nose"]["top"]. Ahead of b["nose"]["from"] its top, its
	# foot and its breadth each close on the nose (x, y) as sqrt(1 - share **
	# power), the share how far ahead, the power its own (b["nose"]["powers"]):
	# 2 an ellipse, more a blunter nose, less a longer one; each section the
	# full one drawn into that height, above and below its widest apart
	outline, nose = b["outline"], b["nose"]
	oy, oh = [p[0] for p in outline], [p[1] for p in outline]
	widest = oy[max(range(len(oh)), key=lambda k: oh[k])]
	start, tip, powers = nose["from"], nose["x"], nose["powers"]

	def close(x, power):
		return math.sqrt(max(0.0, 1 - max(0.0, (x - start) / (tip - start)) ** power))

	def ends(x):
		# the section's foot, its widest height and its top
		middle = nose["y"] + (widest - nose["y"]) * close(x, 2.0)
		return middle - (middle - oy[0]) * close(x, powers["foot"]), middle, middle + (nose["top"] - middle) * close(x, powers["top"])

	def breadth(x, y):
		foot, middle, top = ends(x)
		if y <= middle:
			at_full = widest - (widest - oy[0]) * (middle - y) / max(middle - foot, 1e-9)
		else:
			at_full = widest + (oy[-1] - widest) * (y - middle) / max(top - middle, 1e-9)
		return monotone(at_full, oy, oh) * close(x, powers["width"])

	return ends, breadth


def bulb(b, join, shares, web, brow, half):
	# The bulbous bow ahead of the stem's foot at x `join`, behind which the
	# hull's own skin swells out to it (hull(), half()): its sections forward
	# to its nose, each as the hull's rings are (port from its crown down to
	# the keel, then starboard up to its crown) with a point at each of
	# `shares` of its height, a metre apart up to where the nose starts, then
	# closer and closer as it turns; and the tip, a point. Along the stem's toe
	# (hull.bulb.toe) the stem runs down onto the crown, its top there brow(x)
	# and the hull's half() the breadth of both together, a point at each of
	# `web` of the way up it from the crown; past it these all lie on the crown
	ends, breadth = bulb_form(b)
	nose, turns, toe = b["nose"], 32, b.get("toe", {}).get("length", 0.0)
	start, tip = nose["from"], nose["x"]
	assert join <= start, "the bulb's nose starts ahead of the stem's foot"
	straight = int(start - join)
	along = [join + (start - join) * k / straight for k in range(1, straight + 1)] + [start + (tip - start) * math.sin(math.pi / 2 * k / turns) for k in range(1, turns)]
	if toe:
		bend = [join + toe * k / 12 for k in range(1, 13)]
		along = bend + [x for x in along if x > bend[-1] + 0.05]
	sections = []
	for x in along:
		foot, _, top = ends(x)
		width, head = (half, brow(x)) if x < join + toe - 1e-6 else (breadth, top)
		heights = [foot + (top - foot) * s for s in shares] + [top + (head - top) * s for s in web]
		side = [(y, width(x, y)) for y in heights[:-1]] + [(heights[-1], 0.0)]
		sections.append([at(x, y, -z) for y, z in side[::-1]] + [at(x, foot, 0)] + [at(x, y, z) for y, z in side])
	return sections, at(tip, nose["y"], 0.0)


def hull():
	# The hull, a loft of sections every STEP from the transom to the bow.
	# Each section runs from the keel up each side's hull to its knuckle, out
	# along the flare to the foot of the gallery wall, and up that wall to the
	# deck's underside at the deck's edge; along a wall (hull.walls: the
	# quarters' and the port midbody's), to the foot of that wall and up it.
	# Along a quarter (hull.quarters) the section runs from the knuckle out
	# through the quarter's points to its wall's foot, or under a sponson to
	# the sponson's bottom at its inboard edge, and the quarter ends square at
	# both ends. Under a deck-edge elevator (its well, well()) the section
	# runs out along the flare only as far as the well's wall, which stands on
	# the flare there and rises to the deck's underside: along the rails the
	# hull side, at the well's ends walls parallel to the platform's ends.
	# Below the knuckle the hull is symmetric: its half-breadth at a height is
	# read off the stations either side (the transom the first of them; under
	# water each at the same share of its own depth, half()), and ahead of the
	# last it narrows to the stem; the keel runs a monotone cubic through the
	# stations' keels. The flare is flat between its creases: a section at
	# every corner of the deck's edge and every knot of the knuckle and the
	# gallery.
	# Painted red below the anti-fouling's top, boot to the boot top, grey
	# above.
	h = LAYOUT.get("hull")
	if not h:
		return
	d = LAYOUT["deck"]
	under = d["height"] - d["thickness"]
	rounding_down = round_down(d)
	boot = h["boot"]
	# the anti-fouling's top: the boot-topping's lower edge (none, all boot below the boot top, without it)
	foul = h["antifouling"]["top"] if "antifouling" in h else -1e9
	if "antifouling" in h:
		COLOURS["antifouling"] = tuple(linear(c) for c in h["antifouling"]["colour"]) + (1,)
	stations = sorted(h["stations"] + [{"x": h["transom"]["x"], "points": h["transom"]["points"]}], key=lambda s: s["x"])
	sx = [s["x"] for s in stations]
	keels = [s["points"][0][0] for s in stations]
	# the stem's leading edge from the deck down, held from creeping forward
	# again below it (the bulb runs on ahead of it)
	stem, reach = [], float("inf")
	for x, y in sorted(h["stem"], key=lambda p: -p[1]):
		reach = min(reach, x)
		stem.append((reach, y))
	stem.sort(key=lambda p: p[1])
	# the bow's flare (hull.flare): its plating above the waterline forward of
	# `from`, as the photos measure it. The stem runs on a smooth curve through
	# its points from the waterline up to the fold
	flare = h.get("flare")
	if flare:
		crest = flare["fold"]["height"]
		run = [p for p in stem if -1e-9 <= p[1] <= crest + 1e-9]
		assert run[0][1] == 0 and run[-1][1] == crest, "the stem given on the waterline and at the fold"
		curve = [(monotone(crest * k / 100, [y for x, y in run], [x for x, y in run]), crest * k / 100) for k in range(101)]
		stem = [p for p in stem if p[1] < 0] + curve + [p for p in stem if p[1] > crest]
	outlines = [d["outline"]] + [e["outline"] for e in LAYOUT.get("elevators", [])]
	transom = sx[0]
	bow = max(p[0] for p in d["outline"])
	# the deck's front edge, its corner on each side (x, z): the last section
	# stands on the line between them, which runs a little askew of the ship's
	nose = {(1 if z > 0 else -1): (x, z) for x, z in sorted(d["outline"], key=lambda p: -p[0])[:2]}
	nose = nose if len(nose) == 2 and abs(nose[1][0] - nose[-1][0]) < 1 else None

	def upright(y):
		# the stem's x at a height, but for its toe
		return interpolate(y, [p[1] for p in stem], [p[0] for p in stem])

	def ahead(y):
		# the stem's x at a height, running forward along its toe onto the bulb
		return interpolate(y, [p[0] for p in hollow], [p[1] for p in hollow]) if toe and y < split else upright(y)

	# the bulb (hull.bulb), which the hull's skin swells out to over its taper
	# (from x to x) and runs on round, ahead of the stem's foot (join). The
	# stem runs out onto the bulb's crown along a hollow curve (hull.bulb.toe,
	# its rise over the crown and its length): `split` is the height it leaves
	# the upright at, and brow(x) its height from there forward
	form, toe = h.get("bulb"), 0.0
	if form:
		bulb_ends, bulb_breadth = bulb_form(form)
		(tail, full_bulb), join, toe = form["taper"], upright(form["nose"]["top"]), form.get("toe", {}).get("length", 0.0)
		brow = lambda x: bulb_ends(x)[2] + (form["toe"]["rise"] * max(0.0, 1 - (x - join) / toe) ** 5 if toe else 0.0)
		split = brow(join)
		assert split < 0, "the stem's toe under water"
		hollow = sorted((brow(x), x) for x in (join + toe * k / 32 for k in range(33)))

	def keel(x):
		# the stations' keel line, a monotone cubic through their keels, so
		# where it rises aft it bends smoothly rather than kinking at each
		return monotone(x, sx, keels)

	def low(x):
		# the hull's lowest point at x: the stations' keel, or the stem once
		# it has risen above it, which over the bow's face runs level to
		# the front plate's foot
		rising = sorted(stem)
		y = interpolate(x, [p[0] for p in rising], [p[1] for p in rising]) if x > rising[0][0] else -1e9
		lowest = max(keel(x), min(y, h["face"]["top"][0]) if h.get("face") else y)
		return min(lowest, bulb_ends(x)[0]) if form and tail < x <= join else lowest

	def crease(y):
		# the bow's forward edge's half-breadth at a height: the face's crease
		# from its bottom edge up (hull.face, a flat raked plate between two
		# straight creases); below it the stem's front (hull.front, its
		# half-width by height, rising into the face's bottom edge), nothing
		# below the front's lowest knot or where there is neither
		face = h.get("face")
		if face and y >= face["bottom"][0]:
			(y0, w0), (y1, w1) = face["bottom"], face["top"]
			return w0 + (min(y, y1) - y0) / (y1 - y0) * (w1 - w0)
		front = h.get("front", []) + ([face["bottom"]] if face and h.get("front") else [])
		return interpolate(y, [p[0] for p in front], [p[1] for p in front]) if front else 0.0

	fillet = h.get("fillet", 0.0)

	def rounding(y):
		# the radius the stem's front turns into the sides at a height (in
		# plan, hull.fillet, or its whole half-width where that is less); the
		# face above keeps its creases
		face = h.get("face")
		return 0.0 if face and y >= face["bottom"][0] else min(fillet, crease(y))

	def folded(y, heights, values, share):
		# a value at a height on a smooth curve through values at heights, and
		# as far as `share` one that folds at the fold's: a curve up to it and
		# another on from it
		whole = monotone(y, heights, values) if share < 1 else 0.0
		if share <= 0:
			return whole
		k = heights.index(crest)
		parted = monotone(y, heights[: k + 1], values[: k + 1]) if y <= crest else monotone(y, heights[k:], values[k:])
		return whole * (1 - share) + parted * share

	def rolled(y):
		# the flare's rolled corner at a height, between the bow's front and
		# its side: how far behind the front it ends, the half-breadth of the
		# flat before it (none at the stem's foot, the face's above the fold)
		# and the half-breadth where it ends
		columns = list(zip(*flare["corner"]))
		return [folded(y, list(columns[0]), list(c), 1.0) for c in columns[1:]]

	def flared(x, y):
		# the flare's half-breadth (hull.flare): at each height a smooth curve
		# along the ship from the section at `from`, the stations' own, through
		# the flare's stations to the end of the rolled corner, and round that
		# on a quarter of an ellipse, drawn in along the side it leaves, to the
		# flat of the front. The stations fold at the fold's height, fully
		# forward of its second x, not at all aft of its first
		aft, fore = flare["fold"]["x"]
		first = next(s for s in stations if s["x"] == flare["from"])
		back, flat, breadth = rolled(y)
		front = ahead(y)
		end = front - back
		xs, values = [first["x"]], [interpolate(y, [p[0] for p in first["points"]], [p[1] for p in first["points"]])]
		for s in flare["stations"]:
			t = max(0.0, min(1.0, (s["x"] - aft) / (fore - aft)))
			xs.append(s["x"])
			values.append(folded(y, flare["heights"], s["breadths"], t * t * (3 - 2 * t)))
		xs.append(end)
		values.append(breadth)
		if x <= end:
			return monotone(x, xs, values)
		slope = (values[-1] - values[-2]) / (xs[-1] - xs[-2])
		control = max(flat, breadth + slope * back)
		q, w = max(0.0, min(1.0, (front - x) / back)), math.sqrt(0.5)
		# t along the quarter, where it stands q of the way back
		a, b = 1 - q * (2 - 2 * w), q * (2 - 2 * w)
		t = (-b + math.sqrt(b * b + 4 * a * q)) / (2 * a)
		return (flat * (1 - t) ** 2 + control * 2 * w * t * (1 - t) + breadth * t * t) / (1 + (2 * w - 2) * t + (2 - 2 * w) * t * t)

	def half(x, y):
		# the hull's half-breadth at a height: the stations' (own()), and under
		# water, over the bulb's length, whichever stands further out, that or
		# the bulb's, the hollow where they cross filled over hull.bulb.blend
		# metres of difference; the one eased into the other over the taper. The
		# hollow narrows to half its toe's rise at the stem's foot, and to
		# nothing at the toe's end, where the bulb runs on ahead by itself
		value = own(x, y)
		if flare and y >= 0 and x > flare["from"]:
			# the flare, eased from the waterline's own half-breadth over its
			# lowest `fade` metres
			t = max(0.0, 1 - y / flare["fade"])
			return flared(x, y) + ((own(x, 0) - flared(x, 0)) * t * t * (3 - 2 * t) if t > 0 else 0.0)
		if not form or y >= 0 or not tail < x <= join + toe:
			return value
		foot, _, top = bulb_ends(x)
		other = bulb_breadth(x, max(foot, min(top, y))) - 2 * max(0.0, foot - y, y - top)
		mine = value if y > keel(x) else 2 * (y - keel(x))
		t = max(0.0, min(1.0, (join - x) / 6))
		least = form["toe"]["rise"] / 2 * min(1.0, 1 - (x - join) / toe) if toe else 0.0
		blend = least + (form["blend"] - least) * t * t * (3 - 2 * t)
		filled = max(0.0, blend - abs(mine - other)) ** 2 / (4 * blend) if blend > 1e-6 else 0.0
		t = min(1.0, (x - tail) / (full_bulb - tail))
		return value + (max(0.0, max(mine, other) + filled) - value) * t * t * (3 - 2 * t)

	def own(x, y):
		# below the waterline each station is read as far into its own depth
		# as the height is into the hull's here: a height a share of the way
		# from the keel line up to the waterline reads every station that
		# share of the way up from its own keel. Where the keel rises aft (2-3
		# m a station) the flat bottom and the turn of the bilge then run on
		# between stations, where read at one height one station's keel strip
		# met the next one's bilge; with the keels level it is the height
		# itself. Above the waterline, the height
		bottom = keel(x)
		share = max(0.0, (y - bottom) / -bottom) if y < 0 and bottom < 0 else None
		reads = [y if share is None else k * (1 - share) for k in keels]
		# under water on a curve through the station's points, so that the
		# bilge is round; above it straight between them
		run = monotone if y < 0 else interpolate
		values = [run(r, [p[0] for p in s["points"]], [p[1] for p in s["points"]]) for r, s in zip(reads, stations)]
		value = interpolate(x, sx, values)
		if x > sx[-1]:
			# ahead of the last station each height runs straight to the bow's
			# forward edge there: the stem, or the face's crease above it, whose
			# sections take the face as their flat bottom. Below the face the
			# stem's front turns into the sides round a quarter circle
			front, end, radius = ahead(y), crease(y), rounding(y)
			start = front - radius
			share = max(0.0, min(1.0, (x - sx[-1]) / (start - sx[-1]))) if start > sx[-1] else 1.0
			value += (end - value) * share
			if radius > 0 and x > start:
				u = min(1.0, (x - start) / radius)
				value = end - radius + radius * math.sqrt(1 - u * u)
		return value

	def knuckle(x, side):
		line = sorted(h["knuckle"]["starboard" if side > 0 else "port"])
		y = max(interpolate(x, [p[0] for p in line], [p[1] for p in line]), low(x))
		return y, half(x, y)

	def gallery(x, side):
		line = sorted(h["gallery"]["starboard" if side > 0 else "port"])
		return interpolate(x, [p[0] for p in line], [p[1] for p in line])

	walls = h.get("walls", {})
	quarters = {name: sorted(q, key=lambda s: s["x"]) for name, q in h.get("quarters", {}).items()}
	# the measured profiles (hull.profiles: on each side, stretches of
	# sections as a quarter's, the side stepping out of the flare along them,
	# each ending square), as quarters along their own stretches
	profiles = {name: [sorted(q, key=lambda s: s["x"]) for q in stretches] for name, stretches in h.get("profiles", {}).items()}
	# the elevators' wells (well()), each side's plans
	wells = {"port": [], "starboard": []}
	# and what is cut into their walls: each rail's slot (well.rail), as its
	# ends and its depth, and between the two the gap under the wall's foot
	# (well.gap: its heights and its depth), as its ends, heights and depth
	slots, gaps = {"port": [], "starboard": []}, {"port": [], "starboard": []}
	for e in LAYOUT.get("elevators", []):
		plan = well(e)
		if plan:
			name = side_name(e)
			wells[name].append(plan)
			r, gap = e["well"].get("rail"), e["well"].get("gap")
			if r:
				slots[name] += [(x - r["width"] / 2, x + r["width"] / 2, r["slot"]) for x in e["well"]["rails"]]
			if gap:
				gaps[name].append((slots[name][-2][1], slots[name][-1][0], gap["y"], gap["depth"]))

	def inner(x, side):
		# the |z| of a well's wall over x on a side: along the rails, or on
		# either end between them and the deck's edge; None outside every well
		for (x0, z0), (x1, z1), (x2, z2), (x3, z3) in wells["starboard" if side > 0 else "port"]:
			if x1 <= x <= x2:
				return z1
			if x0 <= x < x1:
				return z0 + (z1 - z0) * (x - x0) / (x1 - x0)
			if x2 < x <= x3:
				return z2 + (z3 - z2) * (x - x2) / (x3 - x2)
		return None

	def cut_in(x, side):
		# how far a rail's slot is cut into a well's wall at x, and the gap
		# under the wall there (its heights and depth), or None
		name = "starboard" if side > 0 else "port"
		return (next((depth for a, b, depth in slots[name] if a < x < b), 0.0),
			next(((y, depth) for a, b, y, depth in gaps[name] if a < x < b), None))
	# every ring carries as many points between its knuckle and its foot as
	# the longest quarter's or profile's section has (a shorter one's last
	# point repeated); outside them they sit on the knuckle, where tidy()
	# welds them away
	stretches = {name: ([quarters[name]] if quarters.get(name) else []) + profiles.get(name, []) for name in ("port", "starboard")}
	K = max([len(s["points"]) for q in stretches.values() for stretch in q for s in stretch], default=0)
	# and at least one where a crease runs (its point; creased())
	K = max(K, 1 if any(h.get("crease", {}).values()) else 0)
	for name, q in stretches.items():
		for stretch in q:
			assert abs(stretch[0]["x"] - transom) < 1e-6 or stretch[0]["x"] - 0.01 > transom, "a quarter ends at the transom or forward of it"
		spans = sorted((stretch[0]["x"], stretch[-1]["x"]) for stretch in q)
		assert all(a[1] + 0.02 < b[0] for a, b in zip(spans, spans[1:])), "the profiles apart"
	# where one stretch follows on another within 10 cm nothing of the plain
	# flare stands between them (it stood out of both as a fin)
	seams = {name: [(a, b) for (_, a), (b, _) in zip(spans, spans[1:]) if b - a < 0.1] for name, spans in ((name, sorted((s[0]["x"], s[-1]["x"]) for s in q)) for name, q in stretches.items())}
	# up the flare every ring carries J points between its knuckle and the
	# gallery's foot, after the quarter's; aft of it they sit on the point
	# before, where tidy() welds them away
	J = 14 if flare else 0
	# (and at least the three more a gap under a well's wall takes)
	K = max(K, 3 - J if any(gaps.values()) else 0)
	if flare:
		for name in ("port", "starboard"):
			assert all(w["wall"][-1][0] < flare["from"] for w in walls.get(name, [])), "the flare clear of the walls"
			assert all(stretch[-1]["x"] < flare["from"] for stretch in stretches[name]), "the flare clear of the quarters and profiles"
			assert all(plan[-1][0] < flare["from"] for plan in wells[name]), "the flare clear of the wells"

	def spaced(x, start, stop, count):
		# heights up the flare's section at x from `start` (left out) to
		# `stop`: evenly along it, each radian it turns counted as two metres,
		# so they stand closest round the rolled corner
		if stop - start < 1e-6:
			return [stop] * count
		heights = [start + (stop - start) * (k / 80) ** 2 for k in range(81)]
		points = [(y, half(x, y)) for y in heights]
		runs = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:])]
		leans = [math.atan2(dz, dy) for dy, dz in runs]
		total = [0.0]
		for k, (dy, dz) in enumerate(runs):
			total.append(total[-1] + math.hypot(dy, dz) + (2 * abs(leans[k] - leans[k - 1]) if k else 0.0))
		return [interpolate(total[-1] * (j + 1) / count, total, heights) for j in range(count - 1)] + [stop]

	def wall(x, side):
		# where a wall stands under the deck's edge: its |z| and its foot's
		# height, or None outside every wall on that side
		for w in walls.get("starboard" if side > 0 else "port", []):
			line = w["wall"]
			if line[0][0] <= x <= line[-1][0]:
				return abs(interpolate(x, [p[0] for p in line], [p[1] for p in line])), w["foot"]
		return None

	def quarter(x, side):
		# a quarter's or a profile's section at x (hull.quarters: its points
		# out from the knuckle to where it meets its wall's foot or its
		# sponson's bottom; hull.profiles: out from the knuckle to where its
		# plating runs on to the gallery's foot; as [y, |z|], a short section's
		# last point repeated to K), straight between its measured sections,
		# and whether it is a profile's; (None, False) outside them. A point
		# given as null is on the knuckle, and one whose height is "foot" at
		# the gallery's foot, at every x between two sections that both say so
		name = "starboard" if side > 0 else "port"
		x = next((a if x - a < b - x else b for a, b in seams[name] if a < x < b), x)
		for q in stretches[name]:
			if q[0]["x"] <= x <= q[-1]["x"]:
				i = max(j for j, s in enumerate(q) if s["x"] <= x)
				a, b = q[i], q[min(i + 1, len(q) - 1)]
				t = (x - a["x"]) / (b["x"] - a["x"]) if b is not a else 0.0
				given = lambda s, k: s["points"][min(k, len(s["points"]) - 1)]
				# the gallery's foot, no lower than the knuckle
				foot = lambda x: max(under - gallery(x, side), knuckle(x, side)[0])
				read = lambda p, x: knuckle(x, side) if p is None else (foot(x) if p[0] == "foot" else p[0], abs(p[1]))
				section = []
				for k in range(K):
					p, r = given(a, k), given(b, k)
					(y0, z0), (y1, z1) = read(p, a["x"]), read(r, b["x"])
					y, z = y0 + (y1 - y0) * t, z0 + (z1 - z0) * t
					if p is None and r is None:
						y, z = knuckle(x, side)
					elif p and r and p[0] == r[0] == "foot":
						y = foot(x)
					section.append((y, z))
				return section, any(q is stretch for stretch in profiles.get(name, []))
		return None, False

	def raked(x, side):
		# how far along the ship each point of a profile's section stands from
		# x, for an end that leans: a station's `along`, its points' own
		# distances (none where it gives none), run straight to its neighbours'
		for q in profiles.get("starboard" if side > 0 else "port", []):
			if q[0]["x"] <= x <= q[-1]["x"] and any("along" in s for s in q):
				i = min(max(j for j, s in enumerate(q) if s["x"] <= x), len(q) - 2)
				a, b = q[i], q[i + 1]
				t = (x - a["x"]) / (b["x"] - a["x"])
				given = lambda s, k: s["along"][min(k, len(s["along"]) - 1)] if "along" in s else 0.0
				return [given(a, k) * (1 - t) + given(b, k) * t for k in range(K)]
		return [0.0] * K

	def cut(line, level=None, out=None):
		# a line of plating (points [height, |z|] from the knuckle up) as far as
		# a height or a |z|, every point past where it crosses drawn back to
		# the crossing
		k, value = (0, level) if out is None else (1, out)
		points = []
		for p, q in zip(line, line[1:]):
			points.append(p)
			if p[k] <= value <= q[k] and q[k] - p[k] > 1e-9:
				t = (value - p[k]) / (q[k] - p[k])
				crossing = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
				return points + [crossing] * (len(line) - len(points))
		return points + [line[-1]] if line[-1][k] < value else [line[0]] * len(line)

	def inboard(x, side):
		# the inboard edge of a sponson standing over x on a side, as the |z|
		# and the height of its bottom there, or None where none does
		best = None
		for s in LAYOUT.get("sponsons", []):
			o = s["outline"]
			bottoms = s["bottom"] if isinstance(s["bottom"], list) else [s["bottom"]] * len(o)
			for k, (a, b) in enumerate(zip(o, o[1:] + o[:1])):
				if (a[0] - x) * (b[0] - x) <= 0 and a[0] != b[0] and a[1] * side > 0:
					t = (x - a[0]) / (b[0] - a[0])
					z = abs(a[1] + (b[1] - a[1]) * t)
					if best is None or z < best[0]:
						best = (z, bottoms[k] + (bottoms[(k + 1) % len(o)] - bottoms[k]) * t)
		return best

	# the sections: every STEP, and at every x where a line the flare runs
	# between turns (the deck's and elevators' corners, the knuckle's and the
	# gallery's knots, the walls' ends), so the flare is flat between them and
	# creases only there
	turns = {p[0] for o in outlines for p in o}
	# and where the deck's edge steps out square (a side of its outline across
	# the ship), a section either side of the step, so the hull steps square
	# under the edge rather than sloping across to the section before
	deck = LAYOUT["deck"]["outline"]
	turns |= {a[0] + d for a, b in zip(deck, deck[1:] + deck[:1]) if a[0] == b[0] for d in (-0.01, 0.01)}
	for name in ("port", "starboard"):
		turns |= {p[0] for p in h["knuckle"][name]} | {p[0] for p in h["gallery"][name]}
		turns |= {w["wall"][e][0] for w in walls.get(name, []) for e in (0, -1)}
		# and a centimetre past each wall's ends, so it ends square: from under
		# the port aft sponson the hull steps out to the quarter's wall at the
		# sponson's end, which a strip to the next section twisted across
		turns |= {w["wall"][0][0] - 0.01 for w in walls.get(name, [])} | {w["wall"][-1][0] + 0.01 for w in walls.get(name, [])}
		if h.get("crease", {}).get(name):
			turns |= {x for x, _ in h["crease"][name]["out"]}
		# and at each of a quarter's sections, with a section a centimetre past
		# either end, so it ends square: a face across the ship from its section
		# to the hull's either side of it
		for q in stretches[name]:
			turns |= {s["x"] for s in q} | {x for x in (q[0]["x"] - 0.01, q[-1]["x"] + 0.01) if not any(a < x < b for a, b in seams[name])}
		# and at each corner of a well's plan, with a section a centimetre past
		# an end that stands square across the ship, so it ends square there
		for (x0, _), (x1, _), (x2, _), (x3, _) in wells[name]:
			turns |= {x0, x1, x2, x3}
			if x1 - x0 < 0.01:
				turns.add(x1 - 0.01)
			if x3 - x2 < 0.01:
				turns.add(x2 + 0.01)
		# and either side of a rail's slot's ends, square into the wall (the
		# gap under the wall runs from the one slot to the other)
		turns |= {x + d for a, b, _ in slots[name] for x in (a, b) for d in (-0.005, 0.005)}
		# and where an end's wall, running askew, crosses each corner of the
		# profile or quarter it stands on, a section either side of it where
		# that stands upright there: its foot follows the section
		for (x0, z0), (x1, z1), (x2, z2), (x3, z3) in wells[name]:
			for (xa, za), (xb, zb) in (((x0, z0), (x1, z1)), ((x2, z2), (x3, z3))):
				section, _ = quarter((xa + xb) / 2, 1 if name == "starboard" else -1)
				for y, z in section if section and abs(xb - xa) > 0.01 else []:
					if min(za, zb) + 0.05 < z < max(za, zb) - 0.05:
						turns |= {xa + (xb - xa) * (z + d - za) / (zb - za) for d in (-0.02, 0.02)}
	if h.get("front"):
		# and at each knot of the stem the front runs up, so its edges follow
		# the stem's profile
		top = h["face"]["bottom"][0] if h.get("face") else h["front"][-1][0]
		turns |= {upright(p[0]) for p in h["front"]} | {x for x, y in stem if h["front"][0][0] <= y <= top and not flare}
		# and where it rises through the boot top, so the band's edge runs
		# round the stem along a section rather than through faces
		if h["front"][0][0] <= boot <= top:
			turns.add(ahead(boot))
		if fillet:
			# and behind its foot, where the stem stands upright, at the
			# fillet's sevenths of a quarter turn, so its front rounds there too
			foot = upright(h["front"][0][0])
			turns |= {foot - fillet * (1 - math.cos(math.pi / 14 * k)) for k in range(1, 8)}
	if form:
		# and every 0.75 m along the bulb, up to the stem's foot
		turns |= {join - 0.75 * k for k in range(int((join - tail) / 0.75) + 1)}
	if flare:
		# and up the flare's stem, 10 cm apart or 40 cm up it, whichever is
		# more, to the fold, and every metre from there up the face
		last = 0
		for k, (x, y) in enumerate(curve):
			if k == 100 or (x - curve[last][0] >= 0.1 and y - curve[last][1] >= 0.4 and curve[-1][0] - x >= 0.1):
				last = k
				turns.add(x)
		top = ahead(h["face"]["top"][0])
		turns |= {curve[-1][0] + (top - curve[-1][0]) * k / math.ceil(top - curve[-1][0]) for k in range(1, math.ceil(top - curve[-1][0]))}
	for v in h.get("face", {}).get("vents", []):
		# and a section 10 cm above and below each vent on the face, so one
		# flat strip of it holds the vent (a section crosses the raked face at
		# one height, and the strips beside run off its plane to the hull's
		# lower sections)
		(fy0, _), (fy1, _) = h["face"]["bottom"], h["face"]["top"]
		slope = (ahead(fy1) - ahead(fy0)) / (fy1 - fy0)
		rise = v["height"] / 2 / math.sqrt(1 + slope * slope) + 0.1
		turns |= {ahead(v["y"] - rise), ahead(v["y"] + rise)}
	turns = [x for x in turns if transom + 0.4 < x < bow - 0.4]
	if h.get("face") and nose and ahead(h["face"]["top"][0]) < min(x for x, _ in nose.values()):
		# and at the face's top, where the front plate stands on it: without a
		# section there the plate's foot was drawn from the section behind it,
		# lower and further aft, and the plate leant and narrowed toward it
		turns.append(ahead(h["face"]["top"][0]))
		if flare:
			# and at sevenths of the rolled corner's quarter turn behind it:
			# with none in its last metre the corner ran together in a fan of
			# faces to one point, whose light broke off along its edges
			head = h["face"]["top"][0]
			turns += [ahead(head) - rolled(head)[0] * (1 - math.cos(math.pi / 14 * k)) for k in range(1, 7)]
	count = max(2, int((bow - transom) / STEP) + 1)
	grid = [transom + (bow - transom) * k / (count - 1) for k in range(count)]
	xs = sorted(set([x for x in grid if all(abs(x - t) > 0.4 for t in turns)] + turns + [transom, bow]))
	if form:
		# one section at the stem's foot, where the hull runs on round the bulb
		xs = sorted([x for x in xs if abs(x - join) > 1e-6] + [join])

	def creased(x, side, ky, kz, foot):
		# the crease's point (height, |z|) over the flare at x on a side
		# (hull.crease), or None where none runs
		c = h.get("crease", {}).get("starboard" if side > 0 else "port")
		if not c or not c["out"][0][0] <= x <= c["out"][-1][0] or not ky < c["height"] < foot:
			return None
		return (c["height"], interpolate(x, [p[0] for p in c["out"]], [p[1] for p in c["out"]]))

	# the rings below the boot top: under the waterline at these shares of
	# the depth from the keel up to it, closest where the bilge turns (an
	# eighth of the way up at every station, half()), a ring on the waterline,
	# and two more to the boot top; above it UPPER more to the knuckle
	SHARES, UPPER = (0.0, 0.002, 0.007, 0.015, 0.025, 0.035, 0.047, 0.06, 0.085, 0.11, 0.135, 0.16, 0.2, 0.25, 0.31, 0.38, 0.45, 0.52, 0.59, 0.66, 0.72, 0.78, 0.83, 0.87, 0.94, 1.0), 8
	if form:
		# the bulb's crown one of them where it meets the stem, and the height
		# the stem leaves the upright at, seven between them along its toe and
		# five closer under the crown, which it turns over
		low_bulb, _, high_bulb = bulb_ends(join)
		share, parting = 1 - high_bulb / low_bulb, 1 - split / low_bulb
		SHARES = tuple(sorted([s for s in SHARES if s in (0.0, 1.0) or s < share - 0.03 or s > parting + 0.03]
			+ [share] + [share + (parting - share) * k / 8 for k in (-3, -2, -1, -0.45, -0.13, 1, 2, 3, 4, 5, 6, 7, 8) if toe]))
		ridge = SHARES.index(share)
		crown = ridge + (8 if toe else 0)   # where the ring at the stem's foot parts

	def front(x, z):
		# where the last section stands at a |z|: on the deck's front edge
		if x < bow or not nose:
			return x
		(xa, za), (xb, zb) = nose[-1], nose[1]
		t = max(0.0, min(1.0, (z - za) / (zb - za)))
		return xa + (xb - xa) * t

	rings = []
	for x in xs:
		# the deck's edge there; ahead of its front corner on one side, that corner
		beam = lambda side: abs(nose[side][1]) if nose and x >= nose[side][0] else abs(edge(outlines, x, side))
		# nothing of the hull reaches the deck-edge band: a stem or flare drawn
		# up to the deck stops at the band's foot
		feet = {side: under - gallery(x, side) for side in (-1, 1)}
		y0 = min(low(x), min(feet.values()))
		knuckles = {}
		for side in (-1, 1):
			ky = min(knuckle(x, side)[0], feet[side])
			knuckles[side] = (ky, half(x, ky))
		# both sides sampled at the same heights up to the lower knuckle, so
		# the hull is symmetric there, then each to its own
		lower = min(k[0] for k in knuckles.values())
		b = min(max(boot, y0), lower)
		w = min(0.0, b)
		if form and x > join:
			# ahead of the bulb's crown, the stem alone: what is below it at
			# the join runs on round the bulb
			heights = [y0] * (crown + 1) + [y0 + (b - y0) * (j + 1) / (len(SHARES) + 1 - crown) for j in range(len(SHARES) + 1 - crown)]
		elif y0 < w:
			heights = [y0 + (w - y0) * s for s in SHARES] + [w + (b - w) * (j + 1) / 2 for j in range(2)]
		else:
			heights = [y0 + (b - y0) * j / (len(SHARES) + 1) for j in range(len(SHARES) + 2)]
		heights += spaced(x, b, lower, UPPER) if flare and x >= flare["from"] else [b + (lower - b) * (j + 1) / UPPER for j in range(UPPER)]
		sides = {}
		for side in (-1, 1):
			ky, kz = knuckles[side]
			points = [(y, half(x, y)) for y in heights] + [(ky, kz)]
			if form and x == join:
				points[crown] = (points[crown][0], 0.0)
			standing = wall(x, side)
			section, profiled = quarter(x, side)
			lean, base = {}, len(points)   # a raked end's points along the ship, by their place in the ring
			# a quarter's or a profile's section starts at or above the knuckle:
			# one starting under it folds the plating back down over the side
			assert section is None or section[0][0] >= ky - 1e-6, f"the section at x {x:.2f} starts at {section[0][0]:.2f}, under the knuckle at {ky:.2f}"
			recess = inner(x, side)
			if standing:
				# a wall: out from the knuckle (along a quarter's section) to its
				# foot and up it to the deck's underside, the deck overhanging any
				# inboard of its edge
				z, foot = standing
				if profiled:
					# out of a profile's plating: the plating up to the foot's
					# height, level from there out to the wall
					section = cut([(ky, kz)] + section, level=foot)[1:]
				points += section or [(ky, kz)] * K
				points += [points[-1]] * J + [(max(foot, ky), z), (under, z)]
			elif recess is not None:
				# a well: the plating from the knuckle (along a quarter or a
				# profile, or over a crease) as far as the well's wall, which
				# stands on it there and rises to the deck's underside, the
				# platform over it; a wall inboard of the knuckle rising from it.
				# In a rail's slot the wall stands as deep as the slot. Where a gap
				# runs under the wall the side rises to it, runs in behind it (the
				# wall's own `depth`, and behind the side) and out to the wall's foot
				z = abs(edge(outlines, x, side))
				foot = max(feet[side], ky)
				bend = creased(x, side, ky, kz, foot)
				into, gap = cut_in(x, side)
				if gap:
					(low_edge, high_edge), depth = gap
					behind = min(recess - depth, kz - 0.2)
					inside = [(low_edge, kz), (low_edge, behind), (high_edge, behind), (high_edge, recess)]
					points += inside + [inside[-1]] * (K + J - 3) + [(under, recess)]
				else:
					recess -= into
					line = section or [bend or (ky, kz)] * K
					line = cut([(ky, kz)] + line + ([(ky, kz)] + line)[-1:] * J + [(foot, z)], out=recess)
					points += line[1:-1] + [(line[-1][0], recess), (under, recess)]
			elif section and profiled:
				# a profile: along its section, then on to the gallery's foot at
				# the deck's edge as the flare reaches it, and up to the deck
				z = abs(edge(outlines, x, side))
				foot = max(feet[side], ky)
				points += section + [section[-1]] * J + [(foot, z), (under, z)]
				offsets = raked(x, side)
				lean = {base + k: offsets[min(k, K - 1)] for k in range(K + J)}
			elif section:
				# a quarter under a sponson: along its section, then in or out to
				# the sponson's bottom at its inboard edge (the deck's edge at the
				# section's last point's height where none stands over it), and up
				# to the deck's edge
				z = abs(edge(outlines, x, side))
				reach = inboard(x, side)
				points += section + [section[-1]] * J + [(section[-1][0], z) if reach is None else (reach[1], reach[0]), (under, z)]
			else:
				# the flare: straight from the knuckle to the gallery's foot, or up
				# the bow's own (hull.flare) to the foot's height and out under
				# the gallery to it, or over a crease (hull.crease: on a
				# side from x to x, the plating rising from the knuckle at
				# `slope`, |z| per metre up, to `height`, the deck edge's
				# overhang running out from there to the gallery's foot)
				z = beam(side)
				foot = max(feet[side], ky)
				bend = creased(x, side, ky, kz, foot)
				if bend:
					points += [bend] * (K + J)
				else:
					points += [(ky, kz)] * K + ([(y, half(x, y)) for y in spaced(x, ky, foot, J)] if flare and x >= flare["from"] else [(ky, kz)] * J)
				points += [(foot, z), (under, z)]
			# where the side comes up to the deck's edge under the round-down,
			# whose fascia hangs below the underside there, its top drawn in by
			# as much of the fascia's thickness as the round-down's share: up to
			# the edge, it lay in the fascia's face for the depth buffer to draw
			# through it
			top, z = points[-1]
			if rounding_down and top == under and abs(z - abs(edge(outlines, x, side))) < 1e-6 and rounding_down["foot"](x, side * z) < under - 1e-6:
				points[-1] = (under, z - FASCIA * rounding_down["share"](x, side * z))
			sides[side] = [at(front(x, side * z) + lean.get(k, 0.0), y, side * z) for k, (y, z) in enumerate(points)]
		rings.append(sides[-1][::-1] + [at(front(x, 0), y0, 0)] + sides[1])
	n = len(rings[0])
	vertices = [v for ring in rings for v in ring]
	faces, paints, smooth = [], [], []

	def paint(face):
		# red anti-fouling below its top, the black boot-topping up to the boot
		# top, grey above
		top = max(vertices[q].z for q in face)
		return "antifouling" if top <= foul + 1e-6 else "boot" if top <= boot + 1e-6 else "grey"

	S = (n - 1) // 2   # the keel's place in a ring: port first, reversed, then the keel, then starboard
	# where two rings stand a centimetre or so apart (a quarter's or a
	# profile's square end, a well's, a step in the deck's edge), the strip
	# between them is a face across the ship from one section to the other.
	# Where the two cross (a stretch out of the flare below and inside it
	# above: the waist box's face), its quads, fanned from the knuckle, fold
	# over one another and leave a fin standing out of the hull. There the
	# region between the sections is split at each crossing into lobes, each
	# filled by itself and wound as the strip's quads are (one lobe's face
	# out of the stretch, the next's into it), and each crossing is a corner
	# of both rings, the strips either side taking it in
	sections = {-1: (0, K + J + 2), 1: (2 * S - K - J - 2, 2 * S)}   # each side's run of a ring from its knuckle to the deck
	flat = lambda q: (vertices[q].y, vertices[q].z)
	along = {}       # ring -> [(place along the ring as a column, vertex)] for each crossing on it
	lobes = []       # (ring pair, first column, last column, crossings as ((place, vertex) on the first ring, on the second))
	for i in range(len(rings) - 1):
		if xs[i + 1] - xs[i] > 0.05:
			continue
		for side, (lo, hi) in sections.items():
			# two sections that never part by 2 cm make no face worth the name
			apart = [math.dist(flat(i * n + j), flat((i + 1) * n + j)) for j in range(lo, hi + 1)]
			if max(apart) < 0.02:
				continue
			# where they cross: a millimetre or more clear of every segment's
			# ends (a touch at a corner both share is no crossing)
			found = []
			for t in range(lo, hi):
				p, q = flat(i * n + t), flat(i * n + t + 1)
				lp = math.dist(p, q)
				if lp < 1e-9:
					continue
				for u in range(lo, hi):
					r, w = flat((i + 1) * n + u), flat((i + 1) * n + u + 1)
					lr = math.dist(r, w)
					d = (q[0] - p[0]) * (w[1] - r[1]) - (q[1] - p[1]) * (w[0] - r[0])
					if lr < 1e-9 or abs(d) < 1e-12:
						continue
					s = ((r[0] - p[0]) * (w[1] - r[1]) - (r[1] - p[1]) * (w[0] - r[0])) / d
					v = ((r[0] - p[0]) * (q[1] - p[1]) - (r[1] - p[1]) * (q[0] - p[0])) / d
					if 1e-3 < s * lp < lp - 1e-3 and 1e-3 < v * lr < lr - 1e-3:
						found.append((t + s, u + v))
			found.sort()
			assert [b for a, b in found] == sorted(b for a, b in found), f"the sections at x {xs[i]:.2f} cross out of order"
			# the lobes run between the columns either side where the two
			# sections meet (the knuckle, the gallery's foot), or to the run's
			# end (the deck's underside, which the deck closes). Crossing or
			# not, the region is filled as one: where one section doubles back
			# (a quarter's out under its sponson's bottom and back in along it)
			# a quad between the two is not convex, and its triangles overlap
			# facing opposite ways
			met = [j for j in range(lo, hi + 1) if apart[j - lo] < 0.02]
			parted = [j for j in range(lo, hi + 1) if apart[j - lo] >= 0.02]
			first = max([j for j in met if j <= min([min(a, b) for a, b in found] + parted)], default=lo)
			last = min([j for j in met if j >= max([max(a, b) for a, b in found] + parted)], default=hi)
			crossings = []
			for a, b in found:
				pair = []
				for ring_index, place in ((i, a), (i + 1, b)):
					t = int(place)
					p, q = vertices[ring_index * n + t], vertices[ring_index * n + t + 1]
					vertices.append(p + (q - p) * (place - t))
					along.setdefault(ring_index, []).append((place, len(vertices) - 1))
					pair.append((place, len(vertices) - 1))
				crossings.append(tuple(pair))
			lobes.append((i, first, last, crossings))

	def run(r, start, end):
		# the vertices along ring r from place `start` to `end` (columns, and
		# the crossings on it between), in that direction, ends excluded
		points = [(float(j), r * n + j) for j in range(int(math.floor(min(start, end))), int(math.ceil(max(start, end))) + 1)]
		points += along.get(r, [])
		points = sorted((p for p in points if min(start, end) + 1e-9 < p[0] < max(start, end) - 1e-9), reverse=end < start)
		return [q for _, q in points]

	replaced = set()
	for i, first, last, crossings in lobes:
		replaced |= {(i, j) for j in range(first, last)}
		ends = [((first, i * n + first), (first, (i + 1) * n + first))] + crossings + [((last, i * n + last), (last, (i + 1) * n + last))]
		for (a0, b0), (a1, b1) in zip(ends, ends[1:]):
			# the lobe as the strip's quads run, ring i back and ring i + 1 on
			lines = [b0[1]] + run(i + 1, b0[0], b1[0]) + [b1[1]], [a0[1]] + run(i, a0[0], a1[0]) + [a1[1]]
			for t in ribboned(*([flat(q) for q in line] for line in lines)):
				faces.append(tuple(lines[k][q] for k, q in t))
				paints.append(paint(faces[-1]))
				smooth.append(False)

	if form:
		# round the bulb: from its crown on one side of the ring at the
		# stem's foot under the keel to its crown on the other, on through its
		# own sections to its tip; and the stem's front over the crown
		joined = xs.index(join)
		centre = joined * n + S
		before = list(range(centre - 1 - crown, centre + 2 + crown))
		loops, tip = bulb(form, join, [s / share for s in SHARES[:ridge + 1]], [(s - share) / (parting - share) for s in SHARES[ridge + 1:crown + 1]], brow, half)
		for section in loops:
			after = list(range(len(vertices), len(vertices) + len(section)))
			vertices += section
			faces += [(before[j], after[j], after[j + 1], before[j + 1]) for j in range(len(before) - 1)]
			before = after
		vertices.append(tip)
		faces += [(before[j], len(vertices) - 1, before[j + 1]) for j in range(len(before) - 1)]
		faces.append((centre - 1 - crown, centre + n - 1, centre + n, centre + n + 1))
		paints += [paint(f) for f in faces[len(paints):]]
		smooth += [True] * (len(faces) - len(smooth))
		replaced |= {(joined, j) for j in range(S - 1 - crown, S + 1 + crown)}

	def bent(a, b, c, d):
		# how far a panel's halves turn from one another, cut from a to c
		across = vertices[c] - vertices[a]
		return (vertices[b] - vertices[a]).cross(across).angle(across.cross(vertices[d] - vertices[a]), 0.0)

	for i in range(len(rings) - 1):
		for j in range(n - 1):
			if (i, j) in replaced:
				continue
			a, b = i * n + j, i * n + j + 1
			# nor a face lying wholly on the centreline: a fin of no thickness,
			# from where the stem stands upright with a knife edge to the next
			# section's foot ahead of it, built once from each side
			if all(abs(vertices[q].y) < 1e-4 for q in (a, a + n, b + n, b)):
				continue
			# with any crossing on its edges (a lobe's beside it) a corner
			faces.append(tuple([a, a + n] + run(i + 1, j, j + 1) + [b + n, b] + run(i, j + 1, j)))
			paints.append(paint(faces[-1]))
			# smooth from the keel up to the knuckles, and up the bow's flare
			# to under the gallery
			lower = K + J + 2 <= j <= 2 * S - K - J - 3
			flaring = bool(flare) and xs[i] >= flare["from"] - 1e-9 and (2 <= j <= K + J + 1 or 2 * S - K - J - 2 <= j <= 2 * S - 3)
			smooth.append(lower or flaring)
			# a smooth panel is drawn cut from its first corner to its third:
			# begun at the corner whose cut bends it less (where the flare's
			# sections close on the stem the other folded it by 78 degrees)
			if smooth[-1] and len(faces[-1]) == 4 and bent(*faces[-1]) > bent(*faces[-1][1:], faces[-1][0]) + 1e-3:
				faces[-1] = (*faces[-1][1:], faces[-1][0])
	# the transom, facing aft: a strip from the keel up, port point to
	# starboard point at each height, so it wears the same bands as the sides.
	# Under an upper transom (layout.transom) the strip stops at the last
	# height the two sides share (the lower knuckle) and one face runs up from
	# there to its floor, along each side's own section; upper_transom()
	# closes the rest, carrying the section above the floor aft to its face.
	# On its `square` side the quarter ends square here instead: its ledge is
	# closed facing aft, and the section carried on runs from the lower
	# transom's own breadth at the floor straight up to where the ledge comes
	# back in
	m = S
	above = LAYOUT.get("transom")
	shared = m - K - J - 3 if above else m
	faces.append((m - 1, m, m + 1, m + 2, m - 2))   # the lowest with the keel's own point on its foot
	paints.append(paint(faces[-1]))
	for k in range(1, shared - 1):
		faces.append((m - 1 - k, m + 1 + k, m + 2 + k, m - 2 - k))
		paints.append(paint(faces[-1]))
	if above:
		level = above["floor"]

		def crossing(column, over):
			# a side's corners up to where it first passes a line, with a corner
			# there, and those from there on
			for k, (a, b) in enumerate(zip(column, column[1:])):
				p, q = over(vertices[a]), over(vertices[b])
				if p <= 1e-9 < q:
					vertices.append(vertices[a].lerp(vertices[b], -p / (q - p)))
					return column[:k + 1] + [len(vertices) - 1], [len(vertices) - 1] + column[k + 1:]
			raise ValueError("the transom's floor lies outside the hull's side")

		def once(loop):
			# a loop's corners, none on the one before
			return [q for k, q in enumerate(loop) if (vertices[q] - vertices[loop[k - 1]]).length > 1e-6]

		def close(loop):
			loop = once(loop)
			for t in earcut([flat(q) for q in loop]):
				faces.append(tuple(loop[k] for k in t))
				paints.append(paint(faces[-1]))
		sides, outer = {-1: list(range(m - shared, -1, -1)), 1: list(range(m + shared, n))}, {}
		for side, column in sides.items():
			sides[side], outer[side] = crossing(column, lambda v: v.z - level)
		close(sides[-1][::-1] + sides[1])
		square = {"port": -1, "starboard": 1}.get(above.get("square"))
		if square:
			# the ledge, from the floor out to where the section comes back in
			# (its foot, the point before the deck's), and the lower transom's own
			# breadth at the floor
			vertices.append(at(transom, level, square * half(transom, level)))
			breadth = len(vertices) - 1
			loop = outer[square][:-1] + [breadth]
			close(loop[::-1] if square < 0 else loop)
			outer[square] = [breadth] + outer[square][-2:]
		section = [vertices[q] for q in once(outer[-1])] + [vertices[q] for q in once(outer[1])[::-1]]
		upper_transom(transom, [[-v.y, v.z] for v in section])
	last = (len(rings) - 1) * n
	faces.append(tuple(range(last + n - 1, last - 1, -1)))   # the bow's end, facing forward
	paints.append("grey")
	# the faces from the keel up to the knuckles are smooth, the plating's
	# flats, walls, facets and ends flat
	smooth += [False] * (len(faces) - len(smooth))
	node("hull", mesh=(vertices, faces, paints), smooth=smooth)
	if flare:
		# the flare's fold drawn sharp, though it turns by less than tidy()
		# leaves smooth, from where the fold starts: begun part way along, it
		# ends there in a step of shade
		bm = bmesh.new()
		bm.from_mesh(NODES["hull"].data)
		sharp = at(flare["fold"]["sharp"], crest, 0) - HINGES["hull"]
		for e in bm.edges:
			if all(abs(v.co.z - sharp.z) < 1e-4 and v.co.x > sharp.x - 1e-4 for v in e.verts):
				e.smooth = False
		bm.to_mesh(NODES["hull"].data)
		bm.free()
	if foul > -1e8:
		# the anti-fouling's edge cut along its top, level, and everything
		# under it red: the rings stand at shares of the hull's depth, so its
		# top is no ring's height
		obj = NODES["hull"]
		bm = bmesh.new()
		bm.from_mesh(obj.data)
		level = at(0, foul, 0).z - HINGES["hull"].z
		bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6, plane_co=(0, 0, level), plane_no=(0, 0, 1))
		names = [m.name for m in obj.data.materials]
		if "antifouling" not in names:
			obj.data.materials.append(material("antifouling"))
			names.append("antifouling")
		red = names.index("antifouling")
		for f in bm.faces:
			if f.material_index != red and names[f.material_index] == "boot" and max(v.co.z for v in f.verts) <= level + 1e-6:
				f.material_index = red
		bm.to_mesh(obj.data)
		bm.free()
	holes = []   # openings pierced in the hull's flat faces once its parts are made (pierce())
	blisters = []
	for b in h.get("blisters", []):
		# a blister on the hull side (hull.blisters), under an elevator: a flat
		# face at |z| `face` [at its `corner`, at `top`] from its corner up to
		# `top` (a ledge under the elevator's sill; elsewhere it runs up into
		# the overhang; `raised` [x0, x1, top], a stretch that stands higher), a
		# slope from the corner back into the side at `foot`. At an end with a
		# `taper` (its length, aft and forward) the face draws in to `end` [aft,
		# forward] of how far it stands out of the side and the slope closes up
		# to the corner, each along a parabola; one without is square. In its
		# `slots` [x0, x1] the elevator's rails stand, its top there at `sill`;
		# in a `notch` (its `x` [x0, x1], its `top`) the slope is cut away under
		# that height, level in to the side, for the side's mooring chock; and
		# `ribs` run down the face and the slope at each x, `width` wide and
		# standing `out`, from the top, or those forward of `short`'s x from its
		# height
		side = 1 if b["side"] == "starboard" else -1
		(x0, x1), corner, foot, top = b["x"], b["corner"], b["foot"], b["top"]

		def line(x):
			# the section at x: the face's |z| at a height, and the slope's foot
			# (its height and |z|), on past the side by 15 cm along the slope
			rest, end = 0.0, 1.0
			for length, along, share in zip(b["taper"], (x - x0, x1 - x), b["end"]):
				if along < length:
					rest, end = 1 - max(0.0, along) / length, share
			share = 1 - rest * rest
			drawn = (b["face"][0] - half(x, corner)) * (1 - end) * (1 - share)
			face = lambda y: b["face"][0] + (b["face"][1] - b["face"][0]) * (y - corner) / (top - corner) - drawn
			low = corner - (corner - foot) * share
			heel = half(x, low)
			reach = math.hypot(face(corner) - heel, corner - low)
			return face, low - (corner - low) * 0.15 / reach, heel - (face(corner) - heel) * 0.15 / reach

		def ring(x, height, notch=None):
			# the section at x, up to a height, cut away under a notch's top
			face, low, heel = line(x)
			back = heel - 0.3
			if notch is not None:
				low, heel = notch, heel + (face(corner) - heel) * (notch - low) / (corner - low)
			return [at(x, y, side * z) for y, z in ((height, back), (height, face(height)), (corner, face(corner)), (low, heel), (low, back))]
		steps = {x0, x1} | {x0 + (x1 - x0) * k / math.ceil((x1 - x0) / 3.0) for k in range(1, math.ceil((x1 - x0) / 3.0))}
		for length, end, way in ((b["taper"][0], x0, 1), (b["taper"][1], x1, -1)):
			if length:
				steps = {x for x in steps if (x - end) * way >= length or x == end} | {end + way * length * k / 12 for k in range(1, 13)}
		notch, raised = b.get("notch"), b.get("raised")
		edges = sorted({x0, x1} | {x for slot in b.get("slots", []) for x in slot} | set(notch["x"] if notch else []) | ({x for x in raised[:2] if x0 < x < x1} if raised else set()))
		for start, stop in zip(edges, edges[1:]):
			middle = (start + stop) / 2
			height = b["sill"] if any(p < middle < q for p, q in b.get("slots", [])) else raised[2] if raised and raised[0] < middle < raised[1] else top
			under_notch = notch["top"] if notch and notch["x"][0] < middle < notch["x"][1] else None
			rings = [ring(x, height, under_notch) for x in [start] + sorted(x for x in steps if start + 1e-6 < x < stop - 1e-6) + [stop]]
			walls = [tuple(range(5)), tuple(range(5 * len(rings) - 1, 5 * len(rings) - 6, -1))] + [(5 * r + i, 5 * r + 5 + i, 5 * r + 5 + (i + 1) % 5, 5 * r + (i + 1) % 5) for r in range(len(rings) - 1) for i in range(5)]
			blisters.append((sum(rings, []), walls if side < 0 else [w[::-1] for w in walls], ["grey"] * len(walls)))   # wound outward on either side
		def rib(x):
			# a rib: from just under the top down the face, round the corner and
			# down the slope, running out at its foot
			face, low, heel = line(x)
			out, wide = b["ribs"]["out"], b["ribs"]["width"] / 2
			fall, lean = corner - low, face(corner) - heel
			slope = math.hypot(fall, lean)
			down = lambda t, off: [side * (face(corner) - lean * t + off * fall / slope), corner - fall * t - off * lean / slope]   # a place down the slope, `off` out of it
			ahead, short = b["ribs"].get("short", (math.inf, top))
			head = short if x > ahead else top
			profile = [[side * (face(head) - 0.05), head - 0.06], [side * (face(head) + 0.01), head - 0.06], [side * (face(head - 0.3) + out), head - 0.3], [side * (face(corner) + out), corner],
				down(0.08, out), down(0.75, out), down(0.98, 0.0), down(0.9, -0.05), down(0.0, -0.05)]
			return shape({"kind": "extrusion", "plane": "zy", "along": [x - wide, x + wide], "profile": profile, "paint": "grey"})
		blisters += [rib(x) for x in b.get("ribs", {}).get("x", [])]
	if blisters:
		node("hull_blisters", mesh=merge(blisters))
	if h.get("underwater"):
		# the brackets and bilge keels, a node of their own (the hull's lowest
		# and aftmost points are measured on the hull), and each screw with its
		# shaft and each rudder on its own axis (under.py)
		def bottom(x, z):
			# the height of the hull's underside at a plan point: where its
			# half-breadth reaches out to z
			lowest, highest = low(x), 0.0
			for _ in range(40):
				middle = (lowest + highest) / 2
				if half(x, middle) < abs(z):
					lowest = middle
				else:
					highest = middle
			return highest
		for name, (hinge, (points, faces, paints, smooth)) in underwater_fittings(h["underwater"], bottom, half).items():
			node(name, parent="hull", hinge=at(*hinge) if hinge else None, mesh=([at(*p) for p in points], faces, paints), smooth=smooth)
		JOINTS.update(underwater_joints(h["underwater"]))
	if h.get("face"):
		# the face's corners, where its creases meet its bottom edge and the
		# deck-edge band, for the photo match
		for end, (y, w) in (("bottom", h["face"]["bottom"]), ("top", h["face"]["top"])):
			for name, side in (("port", -1), ("starboard", 1)):
				MARKS[f"hull_face_{end}_{name}"] = (at(ahead(y) - (rolled(y)[0] if flare and end == "bottom" else 0.0), y, side * w), "hull")
		# its mooring openings (hull.face.chocks: each {y, z} on the face): a
		# cast rim (lip()) from `inner` to `outer` radius standing `thickness`
		# out of it at its crown, in its `paint`, and its throat cut `depth`
		# into the bow (carved below), its walls the plating's grey for the
		# weathering's occlusion to shade, its back dark (the ship's inside
		# beyond it): the bullnose on the centreline and a
		# chock either side, a landmark at each one's centre where it gives a
		# `mark` (the bullnose fixes the bow's photos sideways, as nothing else
		# near the bow does from ahead)
		(y0, _), (y1, _) = h["face"]["bottom"], h["face"]["top"]
		normal = Vector((y1 - y0, -(ahead(y1) - ahead(y0)), 0)).normalized()   # out of the face, forward and down
		across = normal.cross(Vector((0, 1, 0))).normalized()
		up = normal.cross(across)
		chocks = []
		for c in h["face"].get("chocks", []):
			centre = Vector((ahead(c["y"]), c["y"], c["z"]))
			chocks.append(lip(list(centre), list(normal), c["outer"], c["inner"], c["thickness"], c.get("paint", "white")))
			ia, ib = (c["inner"], c["inner"]) if isinstance(c["inner"], (int, float)) else c["inner"]
			throat = [centre + across * math.cos(2 * math.pi * k / 32) * ia + up * math.sin(2 * math.pi * k / 32) * ib for k in range(32)]
			holes.append({"name": "chock", "outline": [list(q) for q in throat], "normal": list(normal), "depth": c["depth"], "paint": "grey", "back": "dark"})
			if "mark" in c:
				MARKS[c["mark"]] = (at(*centre), "chocks")
		if chocks:
			# cast, so shaded smooth (sharp only where the rim runs into the face)
			node("chocks", mesh=merge(chocks), smooth=True)
		# its vents (hull.face.vents: each {y, z} on the face, `width` across and
		# `height` up the face, its corners rounded at `radius`): a hole cut
		# `depth` into the bow, its walls the plating's grey and its back dark,
		# and across its mouth a grille `inset` behind the face, a bar down its
		# middle and `bars` across, `size` thick, each bowed `bow` out of the
		# face at its middle, in the chocks' paint (the node `vents`)
		grilles = []
		for v in h["face"].get("vents", []):
			centre = Vector((ahead(v["y"]), v["y"], v["z"]))
			w, t2 = v["width"] / 2, v["height"] / 2
			corners = [centre + across * a + up * b for a, b in ((-w, -t2), (w, -t2), (w, t2), (-w, t2))]
			outline = rounded([list(q) for q in corners], v["radius"], steps=4)
			# cut before the chocks' throats, from the face's own plating (a
			# region round it that took in a throat's refilled faces would
			# pinch at a vertex)
			holes.insert(0, {"name": "vent", "outline": outline, "normal": list(normal), "depth": v["depth"], "paint": "grey", "back": "dark"})
			g = v["grille"]
			mid = centre - normal * g["inset"]
			grilles.append(bar(list(mid - up * t2), list(mid + up * t2), g["size"], g.get("paint", "chock")))
			for k in range(1, g["bars"] + 1):
				level = mid + up * (-t2 + 2 * t2 * k / (g["bars"] + 1))
				# a parabola from the hole's sides out to `bow` at its middle
				path = [level + across * (w * t) + normal * (g.get("bow", 0.0) * (1 - t * t)) for t in (-1, -0.5, 0, 0.5, 1)]
				grilles += [bar(list(a), list(b), g["size"], g.get("paint", "chock")) for a, b in zip(path, path[1:])]
		if grilles:
			node("vents", mesh=merge(grilles))
	# the open decks in the sides (hull.decks: each an `outline` [[x, y], ...]
	# on the face whose plan line is `face` [[x, |z|], [x, |z|]], cut `depth`
	# in square to it), and each deck-edge elevator's hangar doorway on its
	# well's wall (well.opening: its outline on the wall with its corners'
	# radius, `depth` through the wall, and the hangar behind it as a room
	# `room.depth` deep, `room.beyond` (or [aft, forward]) past the doorway's ends and
	# `room.above` over its head): rooms cut from the hull, their walls,
	# floors and a deck's back the plating's grey (or a deck's own `back`),
	# for the weathering's occlusion to shade, and a doorway's back the
	# hangar's dark: the doorway a hole through the side's plating, `depth`
	# its thickness, and behind it a rectangular room, so the space runs on
	# behind the hole's rounded corners, its floor its own `floor` (the
	# hangar deck's dark), `beams` under its ceiling (`count` of them `width`
	# wide and `depth` deep). A doorway with a `door` has it shut as the
	# room's back: the room's outline cut square `gap` [aft, forward] short of
	# its ends, in two equal leaves with a `seam` between them, through which
	# and past whose ends the hangar's dark shows, a pocket a metre deep (the
	# hull's, pierce()'s room pieces: nothing behind a leaf); a fitting on the
	# seam (`fitting`: its `height` over the sill and `size` along, up and
	# out, in its `paint`; the node `doors`). Marked for
	# the photo match: the fitting's face and the doorway's forward end at
	# mid-height. Each well's rails (rails()) and its sill's curb, posts and
	# comb (sill()) are the node `wells`
	doors, fittings = [], []
	for d in h.get("decks", []):
		side = 1 if d["side"] == "starboard" else -1
		(ax, az), (bx, bz) = d["face"]
		dx, dz = bx - ax, bz - az
		n = Vector((dz, 0, -dx)).normalized()
		n = n if n.z * side > 0 else -n
		on = lambda x, y: [x, y, side * (az + dz * (x - ax) / dx)]
		holes.append({"name": d["name"], "outline": [on(x, y) for x, y in d["outline"]], "normal": list(n), "depth": d["depth"], "paint": "grey",
			"floor": "grey", "back": d.get("back", "grey")})
	for e in LAYOUT.get("elevators", []):
		w = e.get("well")
		if not w:
			continue
		side = 1 if side_name(e) == "starboard" else -1
		z = well(e)[1][1] * side
		outward = (at(0, 0, side) - at(0, 0, 0)).normalized()
		along = at(1, 0, 0) - at(0, 0, 0)
		if w.get("rail"):
			fittings += rails(w["rails"], abs(z), side, w["rail"], under - 0.005)
		o = w.get("opening")
		if not o:
			continue
		(x0, x1), (y0, y1) = o["x"], o["y"]
		r = o["room"]
		doorway = rounded([[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]], o.get("radius", 0.0), steps=8)
		# the room's floor 5 cm under the doorway's sill, so the doorway is a
		# hole in its wall, clear of its edge
		beyond = r["beyond"] if isinstance(r["beyond"], list) else [r["beyond"]] * 2
		rx0, rx1, ry0, ry1 = x0 - beyond[0], x1 + beyond[1], y0 - 0.05, y1 + r["above"]
		rail = w.get("rail")
		if rail and rail["slot"] > o["depth"]:
			# the slots the rails stand in are deeper than the plating: a room
			# reaching round to one was open into it
			assert rx0 > w["rails"][0] + rail["width"] / 2 and rx1 < w["rails"][1] - rail["width"] / 2, f"elevator {e['number']}'s hangar runs into its rails' slots"
		room = [[rx0, ry0, z], [rx1, ry0, z], [rx1, ry1, z], [rx0, ry1, z]]
		shut = o.get("door")
		hole = {"name": f"hangar_{e['number']}", "outline": doorway, "normal": [0, 0, side], "depth": o["depth"], "paint": "grey", "floor": "grey",
			"back": "dark", "room": {"outline": room, "depth": r["depth"], "floor": r.get("floor", "grey")}}
		if shut:
			# the door the room's back: its leaves grey panels, and through
			# the seam between them and past their ends the hangar's dark, a
			# pocket a metre deep; the room's outline cornered where they meet
			aft, forward = shut["gap"]
			middle = (rx0 + aft + rx1 - forward) / 2
			leaves = ((rx0 + aft, middle - shut["seam"] / 2), (middle + shut["seam"] / 2, rx1 - forward))
			spans = [(a, b, "pocket") for a, b in ((rx0, leaves[0][0]), (leaves[0][1], leaves[1][0]), (leaves[1][1], rx1))] + [(a, b, "leaf") for a, b in leaves]
			spans = sorted((a, b, kind) for a, b, kind in spans if b - a > 1e-6)
			cuts = sorted({x for a, b, _ in spans for x in (a, b)} - {rx0, rx1})
			hole["room"]["outline"] = [[rx0, ry0, z]] + [[x, ry0, z] for x in cuts] + [[rx1, ry0, z], [rx1, ry1, z]] + [[x, ry1, z] for x in cuts[::-1]] + [[rx0, ry1, z]]
			hole["room"]["pieces"] = [dict({"outline": [[a, ry0, z], [b, ry0, z], [b, ry1, z], [a, ry1, z]]}, **({"paint": "grey"} if kind == "leaf" else {"pocket": 1.0, "paint": "dark"}))
				for a, b, kind in spans]
		holes.append(hole)
		beams = r.get("beams")
		if beams:
			# under the room's ceiling, its length, evenly through its depth
			span = (rx0, rx1)
			for k in range(1, beams["count"] + 1):
				at_depth = o["depth"] + r["depth"] * k / (beams["count"] + 1)
				fittings.append(box(at((span[0] + span[1]) / 2, ry1 - beams["depth"], z - side * at_depth), along, outward, span[1] - span[0], beams["width"], beams["depth"]))
		MARKS[f"doorway_{e['number']}_forward"] = (at(x1, (y0 + y1) / 2, z), "hull")
		fittings += sill(o.get("sill", {}), x0, x1, y0, z, side)
		if shut:
			plane = z - side * (o["depth"] + r["depth"])
			f = shut["fitting"]
			length, height, out = f["size"]
			doors.append(box(at(middle, y0 + f["height"] - height / 2, plane + side * out / 2), along, outward, length, out, height, f.get("paint", "white")))
			MARKS[f"door_{e['number']}_fitting"] = (at(middle, y0 + f["height"], plane + side * out), "doors")
	if holes:
		pierce(NODES["hull"], holes)
	if doors:
		node("doors", mesh=merge(doors))
	if fittings:
		node("wells", mesh=merge(fittings))
	draught = LAYOUT.get("lettering", {}).get("draught")
	if draught:
		# the stem's draught marks: each numeral a plate on the hull's side just
		# aft of the stem at its height, tangent to the side there
		plates, frames = [], []
		for numeral in draught["numerals"]:
			y0 = numeral["bottom"]
			y1 = y0 + draught["height"]
			middle = (y0 + y1) / 2
			x = ahead(middle) - draught["aft"]
			slope = (half(x + 0.05, middle) - half(x - 0.05, middle)) / 0.1
			w = draught["width"] * len(numeral["text"])
			for side in (-1, 1):
				along = Vector((1, 0, side * slope)).normalized()
				out = Vector((-slope, 0, side)).normalized()
				right = along * side
				centre = Vector((x, 0, side * half(x, middle)))
				corners = [centre - right * (w / 2), centre + right * (w / 2)]
				corners = [[c.x, y0, c.z] for c in corners] + [[c.x, y1, c.z] for c in corners[::-1]]
				plates.append(plate(corners, [out.x, out.y, out.z], paint="lettering"))
				frames.append({"middle": (x, middle, side * half(x, middle)), "right": tuple(right), "up": (0, 1, 0), "size": (w, draught["height"]),
					"cell": numeral["cell"]})
		node("hull_lettering", mesh=merge(plates))
		lettered("hull_lettering", frames)
	waterline = [x for x in [transom + (bow - transom) * k / 120 for k in range(121)] if x <= ahead(0) and low(x) <= 0]
	CURVES["hull_waterline_starboard"] = ([at(x, 0, half(x, 0)) for x in waterline], "hull")
	for side, name in ((-1, "port"), (1, "starboard")):
		CURVES[f"hull_knuckle_{name}"] = ([at(x, knuckle(x, side)[0], side * knuckle(x, side)[1]) for x in [transom + (bow - transom) * k / 60 for k in range(61)]], "hull")
		if quarters.get(name):
			# a quarter's aft end, as the photos of the transom see it: its
			# knuckle and its knee (its section's last point), or its `marks`
			# where a part of the transom's stands on past it
			x, given = quarters[name][0]["x"], quarters[name][0].get("marks", {})
			ky, kz = knuckle(x, side)
			y, z = quarter(x, side)[0][-1]
			for point, place in (("knuckle", (x, ky, side * kz)), ("knee", (x, y, side * z))):
				MARKS[f"hull_quarter_{name}_{point}"] = (at(*given.get(point, place)), "transom_fittings" if point in given else "hull")
	front = ahead(0)
	entrance = math.degrees(math.atan2(half(front - 10, 0), 10))
	return {"draught": round(-min(keels), 3), "entrance": round(entrance, 2), "waterline": {"stern": round(waterline[0], 3), "stem": round(front, 3),
		"half": [[round(x, 2), round(half(x, 0), 3)] for x in waterline[:: max(1, len(waterline) // 30)]]}}


def collar(inner, outer, outward, proud, paint):
	# A frame between two rings of as many points (ship frame, in one plane,
	# the outer round the inner) standing `proud` out of it along `outward`:
	# its face, its outer edge and its inner edge, wound outward
	n = len(inner)
	assert len(outer) == n, "a collar's rings of as many points"
	out = Vector(outward).normalized()
	rise = out * proud
	ring = lambda r, up: [at(*(Vector(q) + (rise if up else Vector()))) for q in r]
	vertices = ring(inner, False) + ring(inner, True) + ring(outer, False) + ring(outer, True)
	I0, I1, O0, O1 = 0, n, 2 * n, 3 * n
	faces = []
	for k in range(n):
		j = (k + 1) % n
		faces += [(I1 + k, O1 + k, O1 + j, I1 + j), (O0 + k, O0 + j, O1 + j, O1 + k), (I0 + j, I0 + k, I1 + k, I1 + j)]
	# wound so the face looks out along `outward`
	f = faces[0]
	if (vertices[f[1]] - vertices[f[0]]).cross(vertices[f[2]] - vertices[f[1]]).dot(at(*out) - at(0, 0, 0)) < 0:
		faces = [tuple(reversed(f)) for f in faces]
	return vertices, faces, [paint] * len(faces)


def pod(p, middle, facing):
	# One of the fittings along the waterline that tugs make fast to
	# (hull.pod): a pod standing out of the plating at `middle`, pointed
	# forward. Its outlines are [forward, up] from its middle: its `foot`, sunk
	# into the plating along its lean, and its upright `face`, `proud` of it,
	# joined by sloping sides; and in the face its `slots`, `depth` deep to
	# dark backs
	out = Vector((facing.x, 0, facing.z)).normalized()
	along = Vector((out.z, 0, -out.x)) * (1 if out.z > 0 else -1)
	lean = lambda d, y: -(facing.dot(along) * d + facing.y * y) / facing.dot(out)
	point = lambda d, y, off: at(*(middle + along * d + Vector((0, y, 0)) + out * off))
	n = len(p["foot"])
	assert len(p["face"]) == n, "a pod's outlines of as many points"
	loops = [p["face"]] + p["slots"]
	flat = [c for loop in loops for c in loop]
	vertices = [point(d, y, lean(d, y) - 0.05) for d, y in p["foot"]] + [point(d, y, p["proud"]) for d, y in flat]
	faces = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)] + [tuple(range(n))[::-1]]
	turn = lambda t: sum(flat[a][0] * flat[b][1] - flat[b][0] * flat[a][1] for a, b in zip(t, t[1:] + t[:1]))
	way = 1 if turn(tuple(range(n))) > 0 else -1
	for t in tiled(loops, "in a pod"):
		faces.append(tuple(n + k for k in (t if turn(t) * way > 0 else t[::-1])))
	paints = ["grey"] * len(faces)
	start = n
	for slot in p["slots"]:
		m = len(slot)
		ring = [n + start + k for k in range(m)]
		if turn(tuple(k - n for k in ring)) * way < 0:
			ring.reverse()
		back = [len(vertices) + k for k in range(m)]
		vertices += [point(*flat[k - n], p["proud"] - p["depth"]) for k in ring]
		faces += [(ring[k], ring[(k + 1) % m], back[(k + 1) % m], back[k]) for k in range(m)] + [tuple(back)]
		paints += ["grey"] * m + ["dark"]
		start += m
	return outward((vertices, faces, paints))


def strap(bvh, s, holes):
	# A doubler up the sides' flare (hull.straps), laid on the plating itself:
	# `width` along the ship about `x` on its `side`, `proud` of the plate,
	# from `heights`[0] up to `heights`[1] or to where the flare ends if that
	# is lower, open over each of the `holes` [x0, x1, y0, y1] it meets. A
	# list of shapes.
	side, x, half = 1 if s["side"] == "starboard" else -1, s["x"], s["width"] / 2
	low, high = s["heights"]
	ship = lambda v: Vector((v.x, v.z, -v.y))
	def reach(x, y):
		hit = bvh.ray_cast(at(x, y, side * 80.0), at(0, 0, -side) - at(0, 0, 0))[0]
		return None if hit is None else abs(ship(hit).z)
	rows = []
	for k in range(int(round((high - low) / 0.1)) + 1):
		y = low + 0.1 * k
		row = (y, reach(x - half, y), reach(x + half, y))
		if None in row or rows and not all(0.02 < b - a < 0.25 for a, b in zip(rows[-1][1:], row[1:])):
			break
		rows.append(row)
	assert len(rows) > 5, f"strap at x {x} {s['side']}: no flare there"
	spans, start = [], rows[0][0]
	for x0, x1, y0, y1 in sorted(holes, key=lambda h: h[2]):
		if x0 < x + half and x1 > x - half and y1 > start and y0 < rows[-1][0]:
			spans.append((start, y0))
			start = y1
	spans.append((start, rows[-1][0]))
	out = []
	for y0, y1 in spans:
		part = [r for r in rows if y0 <= r[0] <= y1]
		if len(part) < 3:
			continue
		def bends(a, b):
			# the rows a straight run from a to b leaves by more than 4 mm
			worst, most = None, 0.004
			for k in range(a + 1, b):
				t = (part[k][0] - part[a][0]) / (part[b][0] - part[a][0])
				off = max(abs(part[k][i] - part[a][i] - t * (part[b][i] - part[a][i])) for i in (1, 2))
				if off > most:
					worst, most = k, off
			return bends(a, worst) + [worst] + bends(worst, b) if worst else []
		keep = [0, *bends(0, len(part) - 1), len(part) - 1]
		rings = []
		for k in keep:
			y, *z = part[k]
			a, b = part[max(k - 1, 0)], part[min(k + 1, len(part) - 1)]
			slope = (b[1] - a[1]) / (b[0] - a[0])
			n = Vector((0, -slope, side)).normalized()
			q, r = Vector((x - half, y, side * z[0])), Vector((x + half, y, side * z[1]))
			rings.append([list(q + n * s["proud"]), list(r + n * s["proud"]), list(r - n * 0.03), list(q - n * 0.03)])
		out.append(shape({"kind": "solid", "rings": rings, "paint": "grey"}))
	return out


def openings():
	# The small openings in the sides' plating the photos show (hull.openings,
	# layout.notes.openings), each at its measured place `at` [x, height] on
	# its `side` (starboard by default) of the node it is cut into (`node`,
	# the hull by default): the outermost plating there gives its plane, on
	# which its outline
	# is drawn `size` [along the ship, up the face] with its corners rounded at
	# `radius` (`round`, an ellipse of that size), the recess behind it cut
	# `depth` in (pierce()), its walls the plating's grey for the weathering's
	# occlusion to shade. By `kind`:
	#   vent: open, its back dark;
	#   window: glazed, its back the glass `depth` in, and round it a frame
	#     standing `frame` [width, proud] out of the plating, and under it a
	#     ledge, `sill` [out, thickness];
	#   chock: a closed chock as the bow face's (lip() round the throat, the
	#     throat its size, cut `depth` in to a dark back), its rim `lip`
	#     [outer across, outer up, thickness] in the chocks' paint;
	#   recess: an opening whose outline is `outline` [[x, y], ...], each
	#     corner on the face at that position along the ship and height, cut
	#     level into the face `depth` deep, or to an upright back at |z|
	#     `wall` (its floor flat), its back `back`
	#     (the plating's grey in its own shade unless given), with `rim`
	#     [width, proud] a frame round it as a window's, `railing` its
	#     height: a railing across its floor `inset` in from the face, and
	#     `ledge` [out, thickness]: a shelf out from its floor's front edge on
	#     `knees` brackets `drop` deep;
	#   pod: no opening but a fitting on the plating, where tugs make fast,
	#     every one hull.pod's (pod());
	#   placard: a plate 5 mm proud of the plating, `size` and `paint`.
	# Any opening's back may name its own paint (`back`).
	# The frames, lips and plates are the node `frames`; openings on one face
	# are cut together.
	#
	# Before them the boxes on the sides (hull.boxes, the node `boxes`): each
	# an upright face at |z| `face` on its `side` from x[0] (its aft end at
	# its foot; at its top `rake` where that end leans) to x[1], from `ledge`
	# [foot, top, proud] (a shelf under it standing `proud` out of the face),
	# or from `bottom` where it has none, up to `top`, built back into the
	# hull; where the flare runs outboard of
	# the face (above the height where they cross), the flare is cut away
	# level in to the face (a recess with its back open, the box's face
	# standing in it), clear of any well's wall beside it (and aft of `cut`
	# where the wall's slivers beside it would pinch the cut). Openings may then
	# be cut into a box's face (`node` boxes).
	#
	# With the boxes, the bays cut up to the deck edge (hull.notches,
	# notch()): each over `x` on its `side` from `from`, its back `depth` in
	# from the plating there. One over a box (`box`) starts a little under
	# where the flare passes in behind the box's face, and the box is built
	# back to the bay's back, so the box's top is the bay's floor and the
	# flare over it goes with the bay, not with a cut of its own
	import bmesh
	from mathutils.bvhtree import BVHTree
	h = LAYOUT.get("hull", {})
	trees, cuts, pieces = {}, {}, []
	ship = lambda v: Vector((v.x, v.z, -v.y))   # Blender's axes back to the ship's
	def tree(name):
		if name not in trees:
			bm = bmesh.new()
			bm.from_mesh(NODES[name].data)
			bm.transform(NODES[name].matrix_world)
			bm.faces.ensure_lookup_table()
			# each face's corners (ship frame) and normal, for the regions below
			trees[name] = (BVHTree.FromBMesh(bm), [([ship(v.co) for v in f.verts], ship(f.normal).normalized()) for f in bm.faces])
			bm.free()
		return trees[name]
	solids, recesses, lettering, frames_ = [], [], [], []
	notches = [dict(c, side=1 if c.get("side", "starboard") == "starboard" else -1) for c in h.get("notches", [])]
	over = {c["box"]: c for c in notches if c.get("box")}
	for b in h.get("boxes", []):
		side = 1 if b.get("side", "starboard") == "starboard" else -1
		(x0, x1), face = b["x"], b["face"]
		foot, shelf, proud = b["ledge"] if "ledge" in b else (b["bottom"], b["bottom"], 0.0)
		top = b["top"]
		lean = b.get("rake", x0)
		aft = lambda y: x0 + (lean - x0) * (y - foot) / (top - foot)
		# the flare's plane at the box's middle
		bvh, _ = tree("hull")
		middle = (x0 + x1) / 2
		hit, normal, index, distance = bvh.ray_cast(at(middle, (shelf + top) / 2, side * 80.0), at(0, 0, -side) - at(0, 0, 0))
		assert hit is not None, f"box {b['name']}: no hull there"
		q, n = ship(hit), ship(normal).normalized()
		if n.z * side < 0:
			n = -n
		flare = lambda x, y: abs(q.z - (n.x * (x - q.x) + n.y * (y - q.y)) / n.z)
		inside = flare(middle, foot) - 0.8
		# where the flare stands outboard of the face: from the height they
		# cross at; nowhere, for a face that stands proud of it to its top
		cross = q.y - (side * face - q.z) * n.z / n.y if flare(middle, top) > face else math.inf
		bay = over.get(b["name"])
		if bay:
			assert bay["side"] == side, f"box {b['name']}: its bay on the other side"
			bay["from"] = max(cross - 0.25, shelf + 0.05)
			bay["level"] = flare(middle, bay["from"]) - bay["depth"]
			inside = min(inside, bay["level"])
		def solid(y0, y1, z):
			# the box between two heights, out to |z|, its aft end leaning
			outline = [[aft(y0), side * inside], [aft(y0), side * z], [x1, side * z], [x1, side * inside]]
			upper = [[aft(y1), side * inside], [aft(y1), side * z], [x1, side * z], [x1, side * inside]]
			return prism(outline, y0, y1, upper=upper)
		solids += ([solid(foot, shelf, face + proud)] if shelf > foot else []) + [solid(shelf, top, face)]
		# the flare cut away from a little above the crossing, so the cut has
		# walls, to the box's top; a box under a bay has the bay instead
		y0 = max(cross + 0.1, shelf)
		if y0 < top - 0.05 and not bay:
			def onflare(x, y):
				# a corner moved in along x until the plating there is the flare's
				# plane (not a well's wall)
				step = 0.05 if x < middle else -0.05
				for _ in range(80):
					got = bvh.ray_cast(at(x, y, side * 80.0), at(0, 0, -side) - at(0, 0, 0))
					if got[0] is not None and abs(abs(ship(got[0]).z) - flare(x, y)) < 0.03:
						return x
					x += step
				raise AssertionError(f"box {b['name']}: no flare at its corner")
			start = lambda y: max(aft(y), b.get("cut", aft(y)))
			corners = [(onflare(start(y0), y0), y0), (onflare(x1, y0), y0), (onflare(x1, top), top), (onflare(start(top), top), top)]
			outline = [[x, y, side * flare(x, y)] for x, y in corners]
			# the faces round it only those it lies on (a well's wall beside it
			# is built of slivers whose edges meet at corners)
			recesses.append({"name": b["name"], "outline": outline, "normal": list(n), "out": [0, 0, side],
				"level": face, "paint": "grey", "floor": "grey", "back": None, "margin": 0.05})
	assert all("from" in c for c in over.values()), "a bay over a box that is not built"
	for c in notches:
		if "level" not in c:
			# its back `depth` in from the plating at its middle and floor
			bvh, _ = tree("hull")
			hit = bvh.ray_cast(at(sum(c["x"]) / 2, c["from"], c["side"] * 80.0), at(0, 0, -c["side"]) - at(0, 0, 0))[0]
			assert hit is not None, f"notch {c['name']}: no plating there"
			c["level"] = abs(ship(hit).z) - c["depth"]
	if notches:
		notch(NODES["hull"], notches)
		trees.pop("hull", None)
	if recesses:
		pierce(NODES["hull"], recesses)
		trees.pop("hull", None)
	if solids:
		node("boxes", mesh=merge(solids))
	# the straps up the flare (hull.straps), clear of the openings let into it
	for s in h.get("straps", []):
		holes = []
		for o in h.get("openings", []):
			if o.get("node", "hull") == "hull" and o.get("side", "starboard") == s["side"] and o["kind"] not in ("placard", "pod"):
				if "outline" in o:
					xs, ys = [c[0] for c in o["outline"]], [c[1] for c in o["outline"]]
				else:
					xs, ys = ([o["at"][i] + d * o["size"][i] / 2 for d in (-1, 1)] for i in (0, 1))
				holes.append([min(xs) - 0.05, max(xs) + 0.05, min(ys) - 0.12, max(ys) + 0.12])
		pieces += strap(tree("hull")[0], s, holes)
	for o in h.get("openings", []):
		name = o.get("node", "hull")
		bvh, faces = tree(name)
		# the outermost plating at its x and height on its side
		side = 1 if o.get("side", "starboard") == "starboard" else -1
		x, y = o["at"]
		hit, normal, index, distance = bvh.ray_cast(at(x, y, side * 80.0), at(0, 0, -side) - at(0, 0, 0))
		assert hit is not None, f"opening {o['name']}: no plating of {name} at x {x}, y {y}"
		q, n = ship(hit), ship(normal).normalized()
		if n.z * side < 0:
			n = -n
		along = Vector((0, 1, 0)).cross(n).normalized()
		up = n.cross(along).normalized()
		kind = o["kind"]
		if kind == "pod":
			pieces.append(pod(h["pod"], q, n))
			continue
		if kind == "recess":
			# the outline's corners on the face's plane, at their x and y
			onto = lambda x, y: Vector((x, y, q.z - (n.x * (x - q.x) + n.y * (y - q.y)) / n.z))
			if len(o["outline"]) > 4:
				# a mouth of more corners, each [x, y, its own radius], rounded
				# in the upright plane along the ship before it is laid on
				outline = [onto(x, y) for x, y in eased(o["outline"], o.get("radius", 0.0))]
			else:
				outline = [onto(x, y) for x, y in o["outline"]]
			if o.get("radius") and len(o["outline"]) == 4:
				outline = [Vector(c) for c in rounded([list(c) for c in outline], o["radius"], steps=4)]
		else:
			a, b = o["size"][0] / 2, o["size"][1] / 2
			if o.get("round"):
				outline = [q + along * a * math.cos(2 * math.pi * k / 24) + up * b * math.sin(2 * math.pi * k / 24) for k in range(24)]
			else:
				corners = [q + along * i * a + up * j * b for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
				outline = [Vector(c) for c in rounded([list(c) for c in corners], o.get("radius", 0.0), steps=4)]
		if kind == "placard":
			# square-cornered, a centimetre thick and 5 mm proud of the
			# plating, or as far as its size needs (depth.py) where that is
			# more: a cell's marks can fill its whole plate (the P's square),
			# so its front stands off the face for all of it; one with a
			# `cell` drawn from the lettering's (the node `side_lettering`)
			a, b = o["size"][0] / 2, o["size"][1] / 2
			proud = max(0.005, 1.1 * needed(min(o["size"])) - 0.01)
			corners = [q + along * i * a + up * j * b + n * proud for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
			if o.get("cell"):
				lettering.append(plate([list(c) for c in corners], list(n), 0.01, "lettering"))
				right = along * (1 if (along.cross(up)).dot(n) > 0 else -1)
				frames_.append({"middle": tuple(q + n * (proud + 0.01)), "right": tuple(right), "up": tuple(up), "size": tuple(o["size"]), "cell": o["cell"]})
			else:
				pieces.append(plate([list(c) for c in corners], list(n), 0.01, o["paint"]))
			if o.get("mark"):
				# its middle on its front, where the photos mark it
				MARKS[o["mark"]] = (at(*(q + n * (proud + 0.01))), "side_lettering" if o.get("cell") else "frames")
			continue
		hole = {"name": o["name"], "outline": [list(c) for c in outline], "normal": list(n), "depth": o["depth"], "paint": "grey", "floor": "grey",
			"back": o.get("back", {"window": "glass", "recess": "grey"}.get(kind, "dark"))}
		if kind == "recess" or o.get("level"):
			# its walls straight in across the ship, its floor level: in a
			# sloping face, walls square to it would climb out through what
			# stands over the face (the quarter's vents, under its ledge)
			hole["out"] = [0, 0, 1 if n.z > 0 else -1]
		if "wall" in o:
			# its back upright, at the |z| given
			hole["level"] = o["wall"]
		if "within" in o:
			hole["within"] = o["within"]
		# its region only the faces it lies on and their neighbours within 15 cm
		# (an elevator well's wall beside it is built of slivers meeting at
		# corners)
		hole["margin"] = 0.15
		# the faces pierce() will take in round it, as it finds them
		u = n.cross(Vector((0, 1, 0)) if abs(n.y) < 0.9 else Vector((1, 0, 0))).normalized()
		w = n.cross(u)
		flat = lambda p: ((p - q).dot(u), (p - q).dot(w))
		ring = [flat(c) for c in outline]
		region = set()
		low = (min(p[0] for p in ring) - 0.15, min(p[1] for p in ring) - 0.15)
		high = (max(p[0] for p in ring) + 0.15, max(p[1] for p in ring) + 0.15)
		for k, (corners, fn) in enumerate(faces):
			if fn.dot(n) > 0.95 and all(abs((c - q).dot(n)) < o.get("within", 0.15) for c in corners):
				c = [flat(v) for v in corners]
				if min(p[0] for p in c) < high[0] and max(p[0] for p in c) > low[0] and min(p[1] for p in c) < high[1] and max(p[1] for p in c) > low[1]:
					region.add(k)
		cuts.setdefault(name, []).append((region, n, hole))
		if kind == "window" or o.get("rim"):
			width, proud = o.get("frame") or o["rim"]
			if o.get("round"):
				outer = [q + along * (a + width) * math.cos(2 * math.pi * k / 24) + up * (b + width) * math.sin(2 * math.pi * k / 24) for k in range(24)]
			elif kind == "recess":
				# grown out along each corner's bisector by the width
				m = len(outline)
				outer = []
				for k in range(m):
					p0, p1, p2 = outline[k - 1], outline[k], outline[(k + 1) % m]
					e1, e2 = (p1 - p0).normalized(), (p2 - p1).normalized()
					o1, o2 = e1.cross(n), e2.cross(n)
					bisector = (o1 + o2).normalized()
					outer.append(p1 + bisector * width / max(0.5, bisector.dot(o1)))
				centre = sum(outline, Vector()) / m
				if (outer[0] - centre).length < (outline[0] - centre).length:
					outer = [2 * p - o_ for p, o_ in zip(outline, outer)]
			else:
				corners = [q + along * i * (a + width) + up * j * (b + width) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
				outer = [Vector(c) for c in rounded([list(c) for c in corners], o.get("radius", 0.0) + width, steps=4)]
			pieces.append(collar([list(c) for c in outline], [list(c) for c in outer], list(n), proud, "grey"))
		if o.get("sill"):
			# a ledge under it, `sill` [out, thickness], as long as its frame
			out_, thick = o["sill"]
			foot = q - up * (b + thick / 2 + 0.01)
			corner = lambda s, t: list(foot + along * (s * (a + 0.08)) + up * (t * thick / 2))
			pieces.append(plate([corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1)], list(n), out_, "grey"))
		for k in range(o.get("bars", 0)):
			# upright bars across it, evenly apart, halfway in
			middle = q + along * (2 * a * (k + 1) / (o["bars"] + 1) - a) - n * (o["depth"] / 2)
			pieces.append(bar(list(middle - up * b), list(middle + up * b), 0.05, "grey"))
		if kind == "chock":
			across, high, thickness = o["lip"]
			pieces.append(lip(list(q), list(n), [across / 2, high / 2], [a, b], thickness, o.get("paint", "chock")))
		if kind == "recess" and o.get("ledge"):
			# a shelf out from its floor's front edge, `ledge` [depth out,
			# thickness]
			out_, thick = o["ledge"]
			side = 1 if n.z > 0 else -1
			low = min(c.y for c in outline)
			floor = [c for c in outline if abs(c.y - low) < 1e-6]
			x0, x1 = min(c.x for c in floor), max(c.x for c in floor)
			face_z = lambda x, y: q.z - (n.x * (x - q.x) + n.y * (y - q.y)) / n.z
			z0 = face_z((x0 + x1) / 2, low)
			pieces.append(prism([[x0, z0 - side * 0.05], [x1, z0 - side * 0.05], [x1, z0 + side * out_], [x0, z0 + side * out_]], low - thick, low - 0.004))   # a hair under the floor it runs out from
		if kind == "recess" and o.get("apron"):
			# plates under its sill, steeper than the face behind them and closed
			# below, `drop` deep, their feet `inset` in from the sill's edge,
			# parted at the `gaps` (x)
			apron = o["apron"]
			side = 1 if n.z > 0 else -1
			low = min(c.y for c in outline)
			face_z = lambda x, y: q.z - (n.x * (x - q.x) + n.y * (y - q.y)) / n.z
			top = low - (o["ledge"][1] if "ledge" in o else o["rim"][0])
			ends = [min(c.x for c in outline)] + [x + s * 0.08 for x in apron["gaps"] for s in (-1, 1)] + [max(c.x for c in outline)]
			for x0, x1 in zip(ends[::2], ends[1::2]):
				sill, foot = (face_z((x0 + x1) / 2, y) for y in (low, low - apron["drop"]))
				pieces.append(shape({"kind": "extrusion", "plane": "zy", "profile": [[face_z((x0 + x1) / 2, top) - side * 0.1, top], [sill, top],
					[sill - side * apron["inset"], low - apron["drop"]], [foot - side * 0.08, low - apron["drop"]]], "along": [x0, x1]}))
		if kind == "recess" and o.get("railing"):
			# across its floor `inset` in from the face, from wall to wall
			low = min(c.y for c in outline)
			floor = [c for c in outline if abs(c.y - low) < 1e-6]
			x0, x1 = min(c.x for c in floor) + 0.05, max(c.x for c in floor) - 0.05
			z = (floor[0] - Vector((0, 0, 1 if n.z > 0 else -1)) * o.get("inset", 0.3)).z
			pieces.append(shape({"kind": "railing", "path": [[x0, low, z], [x1, low, z]], "height": o["railing"], "posts": o.get("posts", 1.5)}))
		if o.get("mark"):
			MARKS[o["mark"]] = (at(*q), name)
	# openings whose regions share a face cut together (pierce()'s rings, each
	# in its own plane), so no cut takes in faces filled round another's
	for name, found in cuts.items():
		groups = []
		for region, n, hole in found:
			joined = [g for g in groups if g[0] & region]
			merged = (set(region), [n], [hole])
			for g in joined:
				merged[0].update(g[0]); merged[1].extend(g[1]); merged[2].extend(g[2])
				groups.remove(g)
			groups.append(merged)
		pierce(NODES[name], [{"name": "+".join(r["name"] for r in rings), "normal": list(sum(normals, Vector()).normalized()), "rings": rings}
			for region, normals, rings in groups])
	if pieces:
		node("frames", mesh=merge(pieces))
	if lettering:
		node("side_lettering", mesh=merge(lettering))
		lettered("side_lettering", frames_)


def lettering_texture(facts):
	# The lettering (letters.py, in the system's Python as paint.py is) as the
	# lettering material's base colour
	folder = Path(tempfile.mkdtemp())
	png = folder / "lettering.png"
	subprocess.run(["python3", "-I", str(HERE / "letters.py"), str(png), "--facts", str(facts)], check=True)
	image = bpy.data.images.load(str(png))
	image.pack()
	png.unlink()
	folder.rmdir()
	tree = material("lettering").node_tree
	texture = tree.nodes.new("ShaderNodeTexImage")
	texture.image = image
	tree.links.new(texture.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])
	if LAYOUT["lettering"].get("cutout"):
		# alphaMode MASK: clear but for the text, so the plate shows the
		# weathered face behind it (the alpha rounded, as the nets')
		cut = tree.nodes.new("ShaderNodeMath")
		cut.operation = "ROUND"
		tree.links.new(texture.outputs["Alpha"], cut.inputs[0])
		tree.links.new(cut.outputs[0], tree.nodes["Principled BSDF"].inputs["Alpha"])


def deck_texture(facts):
	# The deck's paint (paint.py, run by the system's Python: Blender's has no
	# Pillow) as the deck material's base colour, and with layout.finish its
	# surface map (paint.surface())
	import numpy as np
	folder = Path(tempfile.mkdtemp())
	png, surface, shade = folder / "deck.png", folder / "deck_surface.png", folder / "shade.npy"
	command = ["python3", "-I", str(HERE / "paint.py"), str(png), "--facts", str(facts)]
	finish = LAYOUT.get("finish")
	if finish:
		np.save(shade, deck_shade(finish["occlusion"]))
		command += ["--surface", str(surface), "--occlusion", str(shade)]
	subprocess.run(command, check=True)
	image = bpy.data.images.load(str(png))
	image.pack()
	tree = material("deck").node_tree
	texture = tree.nodes.new("ShaderNodeTexImage")
	texture.image = image
	tree.links.new(texture.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])
	if finish:
		image = bpy.data.images.load(str(surface))
		image.colorspace_settings.name = "Non-Color"
		image.pack()
		surfaced(tree, image)
	for path in folder.iterdir():
		path.unlink()
	folder.rmdir()


def deck_shade(size):
	# How open to the sky the deck lies (its ambient occlusion, as the
	# weathered groups' is baked), `size` [columns, rows] over its texture's
	# extent, port at the top: baked on a sheet laid 2 cm over the deck, which
	# the rails, slots and sheaves let into it do not reach
	d = LAYOUT["deck"]
	(x0, x1), (z0, z1), y = d["texture"]["x"], d["texture"]["z"], d["height"] + 0.02
	data = bpy.data.meshes.new("shade")
	data.from_pydata([at(x0, y, z1), at(x1, y, z1), at(x1, y, z0), at(x0, y, z0)], [], [(0, 1, 2, 3)])
	uv = data.uv_layers.new(name="shade")
	for loop, corner in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
		loop.uv = corner
	data.materials.append(material("deck"))
	assert data.polygons[0].normal.z > 0.99, "the sheet faces the sky"
	sheet = bpy.data.objects.new("shade", data)
	bpy.context.scene.collection.objects.link(sheet)
	bakeable()
	open_ = baked([sheet], "AO", tuple(size), plain, float_buffer=False, samples=LAYOUT.get("weathering", {}).get("samples", 32))[..., 0]
	bpy.data.objects.remove(sheet)
	bpy.data.meshes.remove(data)
	return open_.copy()


# The ship frame's box, which the position bake encodes into [0, 1]
FRAME_LOW, FRAME_SPAN = Vector((-220.0, -20.0, -80.0)), Vector((440.0, 120.0, 160.0))


def lid():
	# The hull's sections end at the deck's underside, an open edge there that
	# the deck closes; but where that edge strays outside the deck's outline
	# (both fitted to the photos: by up to half a metre at the port quarter's
	# walls, about 10 cm along the starboard gallery's foot and at the stem)
	# nothing closed the strip between the two, and the hull's inside showed
	# through it. Each stretch of the edge outside the outline is closed with
	# a lid at that height facing up, the hull's own: the stretch, where its
	# ends meet the outline, and the outline's corners between
	import bmesh
	from mathutils.geometry import tessellate_polygon
	d = LAYOUT["deck"]
	bottom = d["height"] - d["thickness"]
	ring = d["outline"] if area(d["outline"]) < 0 else d["outline"][::-1]
	ring = [Vector(q) for q in rounded_ring(ring, round_down(d))]
	obj, hinge = NODES["hull"], HINGES["hull"]
	plan = lambda v: Vector(((v.co + hinge).x, -(v.co + hinge).y))

	def nearest(p):
		# the closest point on the outline: its distance, and where along it
		best = None
		for k, (a, b) in enumerate(zip(ring, ring[1:] + ring[:1])):
			ab = b - a
			t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
			q = a + ab * t
			if best is None or (p - q).length < best[0]:
				best = ((p - q).length, k + t, q)
		return best

	def inside(p):
		c = False
		for a, b in zip(ring, ring[1:] + ring[:1]):
			if (a.y > p.y) != (b.y > p.y) and p.x < a.x + (p.y - a.y) * (b.x - a.x) / (b.y - a.y):
				c = not c
		return c

	bm = bmesh.new()
	bm.from_mesh(obj.data)
	paint = max(obj.data.materials.find("grey"), 0)
	n = len(ring)
	made, touched, on = 0, [], {}

	def onto(v):
		# a point of the edge, and where it meets the outline (itself, on it)
		far, at_, q = nearest(plan(v))
		if far <= 0.01:
			return v, at_
		key = (round(q.x, 4), round(q.y, 4))
		if key not in on:
			on[key] = bm.verts.new(Vector((q.x, -q.y, bottom)) - hinge)
		return on[key], at_
	def top(e):
		return e.is_boundary and all(abs((v.co + hinge).z - bottom) < 2e-3 for v in e.verts)

	def crossing(e):
		# how far along the edge it first crosses the outline (None: it
		# doesn't, but at its ends)
		pa, pb = plan(e.verts[0]), plan(e.verts[1])
		d, best = pb - pa, None
		for p, q in zip(ring, ring[1:] + ring[:1]):
			f = q - p
			den = d.x * f.y - d.y * f.x
			if abs(den) < 1e-12:
				continue
			w = p - pa
			t, u = (w.x * f.y - w.y * f.x) / den, (w.x * d.y - w.y * d.x) / den
			if 0 < t < 1 and min(t, 1 - t) * d.length > 1e-3 and -1e-9 <= u <= 1 + 1e-9 and (best is None or t < best):
				best = t
		return best
	# an edge crossing the outline split where it does, so each piece lies
	# wholly inside or outside it: the stretch outside then closes cleanly,
	# where the lid round an edge from outside to inside (the port wall's end
	# at elevator 3's aft edge) crossed itself and lay over itself
	split = True
	while split:
		split = False
		for e in [e for e in bm.edges if top(e)]:
			t = crossing(e)
			if t is not None:
				bmesh.utils.edge_split(e, e.verts[0], t)
				split = True
				break
	edges = [e for e in bm.edges if top(e)]
	for e in edges:
		a, b = e.verts
		middle = (plan(a) + plan(b)) / 2
		# along the outline, or inside it, it needs nothing (an edge from one
		# of the outline's corners to another can cut across outside it)
		if inside(middle) or nearest(middle)[0] <= 0.01:
			continue
		(qa, ta), (qb, tb) = onto(a), onto(b)
		# the outline's corners between the two, the shorter way round
		forward = (ta - tb) % n
		step = 1 if forward <= n / 2 else -1
		corners, i = [], math.floor(tb) + (1 if step > 0 else 0)
		while (step > 0 and (i - tb) % n < forward) or (step < 0 and (tb - i) % n < n - forward):
			key = (round(ring[i % n].x, 4), round(ring[i % n].y, 4))
			if key not in on:
				on[key] = bm.verts.new(Vector((ring[i % n].x, -ring[i % n].y, bottom)) - hinge)
			corners.append(on[key])
			i += step
		polygon = []
		for v in [a, b, qb] + corners + [qa]:
			if not polygon or polygon[-1] is not v:
				polygon.append(v)
		if polygon[-1] is polygon[0]:
			polygon.pop()
		touched += polygon
		if len(polygon) < 3:
			continue
		for tri in tessellate_polygon([[(*plan(v), 0.0) for v in polygon]]):
			face = [polygon[k] for k in tri]
			if len(set(face)) < 3:
				continue
			if (face[1].co - face[0].co).cross(face[2].co - face[1].co).z < 0:
				face = face[::-1]
			try:
				bm.faces.new(face).material_index = paint
				made += 1
			except ValueError:
				pass   # a face the hull has already
	bmesh.ops.remove_doubles(bm, verts=[v for v in set(touched) if v.is_valid], dist=1e-4)
	bm.normal_update()
	bm.to_mesh(obj.data)
	bm.free()
	return made


def regroup():
	# Each weathered group's meshes (layout.weathering.groups) wear the group's
	# own material in place of the grey, which its atlas then textures; in a
	# draft build too, so a draft's materials are a full build's
	for group in LAYOUT.get("weathering", {}).get("groups", []):
		source = group.get("from", "grey")   # the paint the group takes over, the grey unless it names another
		COLOURS[group["material"]] = COLOURS[source]
		target = material(group["material"])
		for name in group["meshes"]:
			obj = NODES.get(name)
			if obj is None or obj.type != "MESH":
				continue
			for i, m in enumerate(obj.data.materials):
				if m.name == source:
					obj.data.materials[i] = target


def bakeable():
	# Cycles on the processor, its occlusion looking as far as
	# layout.weathering.occlusion says, metres
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	if scene.world is None:
		scene.world = bpy.data.worlds.new("world")
	scene.world.light_settings.distance = LAYOUT.get("weathering", {}).get("occlusion", 3.0)


def plain(image):
	# A plain material with the bake's target image node active
	m = bpy.data.materials.new("bake")
	m.use_nodes = True
	target = m.node_tree.nodes.new("ShaderNodeTexImage")
	target.image = image
	m.node_tree.nodes.active = target
	return m


def baked(objs, kind, size, tree_of, space="TANGENT", float_buffer=True, samples=1):
	# Bakes `kind` for the objects into a new image `size` square, or (columns,
	# rows), each material slot of theirs swapped for the material tree_of(image)
	# builds while it bakes, at `samples` a texel; returns the image's pixels,
	# top row first (H, W, 4)
	import numpy as np
	bpy.context.scene.cycles.samples = samples
	columns, rows = size if isinstance(size, tuple) else (size, size)
	image = bpy.data.images.new(f"bake_{kind}", columns, rows, alpha=True, float_buffer=float_buffer)
	image.colorspace_settings.name = "Non-Color"
	temporary = tree_of(image)
	kept = {}
	for o in objs:
		kept[o.name] = list(o.data.materials)
		for i in range(len(o.data.materials)):
			o.data.materials[i] = temporary
	bpy.ops.object.select_all(action="DESELECT")
	for o in objs:
		o.select_set(True)
	bpy.context.view_layer.objects.active = objs[0]
	bpy.ops.object.bake(type=kind, normal_space=space, margin=8, use_clear=True)
	for o in objs:
		for i, m in enumerate(kept[o.name]):
			o.data.materials[i] = m
	pixels = np.empty(columns * rows * 4, np.float32)
	image.pixels.foreach_get(pixels)
	bpy.data.materials.remove(temporary)
	bpy.data.images.remove(image)
	return pixels.reshape(rows, columns, 4)[::-1]


def emitting(source):
	# A material whose emission is `source` (a function adding the colour's
	# node to a tree), with the bake's target image node active
	def make(image):
		m = bpy.data.materials.new("bake")
		m.use_nodes = True
		tree = m.node_tree
		for n in list(tree.nodes):
			tree.nodes.remove(n)
		out = tree.nodes.new("ShaderNodeOutputMaterial")
		emit = tree.nodes.new("ShaderNodeEmission")
		tree.links.new(source(tree), emit.inputs["Color"])
		tree.links.new(emit.outputs["Emission"], out.inputs["Surface"])
		target = tree.nodes.new("ShaderNodeTexImage")
		target.image = image
		tree.nodes.active = target
		return m
	return make


# The cache's version: bump it to drop every cached atlas
CACHE = "1"


def placed(o):
	# An object's vertices in the world (N, 3)
	import numpy as np
	co = np.empty(len(o.data.vertices) * 3, np.float32)
	o.data.vertices.foreach_get("co", co)
	matrix = np.array(o.matrix_world, np.float64)
	return (co.reshape(-1, 3).astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]).astype(np.float32)


def cycles(o, target=None, turned=False):
	# Each face of an object (in `target` only, when given) by its vertices
	# in its own winding, turned to start at its least: the same face whatever
	# order the faces were made in. Returns the faces' indices and their cycles
	# (and with `turned`, how far each was turned)
	import numpy as np
	mesh = o.data
	n = len(mesh.polygons)
	starts, totals, slots = (np.empty(n, np.int32) for _ in range(3))
	mesh.polygons.foreach_get("loop_start", starts)
	mesh.polygons.foreach_get("loop_total", totals)
	mesh.polygons.foreach_get("material_index", slots)
	corners = np.empty(len(mesh.loops), np.int32)
	mesh.loops.foreach_get("vertex_index", corners)
	chosen = np.arange(n)
	if target is not None:
		mine = np.array([m == target for m in mesh.materials] + [False])
		chosen = chosen[mine[np.minimum(slots, len(mesh.materials))]]
	out, turns = [], []
	for p in chosen:
		cycle = corners[starts[p] : starts[p] + totals[p]].tolist()
		k = cycle.index(min(cycle))
		out.append(tuple(cycle[k:] + cycle[:k]))
		turns.append(k)
	return (chosen, out, turns) if turned else (chosen, out)


def scene_faces():
	# Every mesh's faces in the world: each one's bounding box (low, high) and
	# a digest of it (its object, its vertices and their places, its
	# material's alpha, which a see-through face's shadow could carry), the
	# same whatever order the faces were made or cut into triangles in
	import hashlib
	import numpy as np
	lows, highs, digests = [], [], []
	for o in sorted(bpy.context.scene.objects, key=lambda o: o.name):
		if o.type != "MESH" or not len(o.data.polygons):
			continue
		mesh = o.data
		world = placed(o)
		slots = np.empty(len(mesh.polygons), np.int32)
		mesh.polygons.foreach_get("material_index", slots)
		alpha = np.array([m.diffuse_color[3] if m else 1.0 for m in mesh.materials] + [1.0], np.float32)[np.minimum(slots, len(mesh.materials))]
		_, faces = cycles(o)
		name = o.name.encode()
		for face, a in zip(faces, alpha):
			at = world[list(face)]
			lows.append(at.min(0))
			highs.append(at.max(0))
			digests.append(hashlib.blake2b(name + np.array(face, np.int32).tobytes() + at.tobytes() + a.tobytes(), digest_size=16).digest())
	return np.array(lows), np.array(highs), digests


def surface(tris, spacing):
	# Points over triangles (N, 3, 3), none of whose edges they divide into
	# pieces longer than `spacing`
	import numpy as np
	longest = np.linalg.norm(tris - np.roll(tris, 1, axis=1), axis=2).max(1)
	steps = np.maximum(1, np.ceil(longest / spacing)).astype(int)
	out = []
	for n in np.unique(steps):
		i, j = np.mgrid[0 : n + 1, 0 : n + 1]
		keep = i + j <= n
		weights = np.stack([i[keep], j[keep], n - i[keep] - j[keep]], 1) / n
		out.append(np.einsum("pk,tkd->tpd", weights, tris[steps == n]).reshape(-1, 3))
	return np.concatenate(out)


def near(points, low, high, reach, cell=1.0):
	# Which boxes (low, high: (N, 3)) come within `reach` of any of the points:
	# space cut into cells `cell` across, a box kept when it meets a cell
	# within reach of a point's cell (their nearest corners). It may keep a box
	# up to a cell's diagonal further off, never drop a nearer one
	import numpy as np

	def code(c):
		c = c.astype(np.int64) + (1 << 20)
		return (c[..., 0] << 42) | (c[..., 1] << 21) | c[..., 2]

	cells = np.unique(np.floor(points / cell).astype(np.int64), axis=0)
	steps = int(math.ceil(reach / cell)) + 1
	around = np.array(list(itertools.product(range(-steps, steps + 1), repeat=3)))
	# a neighbour whose nearest point to the cell lies within reach
	gap = np.maximum(np.abs(around) - 1, 0) * cell
	around = around[(gap ** 2).sum(1) <= reach ** 2]
	occupied = np.unique(code((cells[:, None, :] + around[None]).reshape(-1, 3)))

	def member(codes):
		at = np.minimum(np.searchsorted(occupied, codes), len(occupied) - 1)
		return occupied[at] == codes

	low, high = np.floor(low / cell).astype(np.int64), np.floor(high / cell).astype(np.int64)
	# boxes up to 8 cells along each axis a cell at a time, all at once; the
	# few larger ones each on its own
	small = ((high - low) < 8).all(1)
	hit = np.zeros(len(low), bool)
	for step in itertools.product(range(8), repeat=3):
		hit[small] |= member(code(np.minimum(low[small] + step, high[small])))
	for t in np.nonzero(~small)[0]:
		grid = np.stack(np.meshgrid(*[np.arange(low[t, d], high[t, d] + 1) for d in range(3)], indexing="ij"), -1)
		hit[t] = member(code(grid.reshape(-1, 3))).any()
	return hit


def fingerprint(group, objs, target, spec, inputs, scene):
	# A weathered group's cache key: everything its atlas comes from. Its own
	# faces (their cycles, which carry their winding, their vertices' places,
	# their shading and sharp edges, from which their normals follow), every
	# face in the world within reach of its occlusion's rays, the group's and
	# the shared weathering spec, the facts weather.py reads, and the code that
	# bakes and draws it. None of it hangs on the order faces were made in
	import hashlib, inspect
	import numpy as np
	h = hashlib.sha256()

	def add(data):
		data = data if isinstance(data, bytes) else json.dumps(data, sort_keys=True).encode()
		h.update(len(data).to_bytes(8, "little"))
		h.update(data)

	# the weathering block the rules read is the shared spec and the group's
	# own, never another group's (test_weather checks)
	read = {k: v for k, v in inputs.items() if k != "layout/weathering"}
	# (the joints `raised` reach it through the faces they move, so only the
	# atlases those faces or their neighbours make re-bake when it changes)
	shared = {k: v for k, v in spec.items() if k not in ("groups", "raised")}
	add([CACHE, bpy.app.version_string, group, shared, read, list(FRAME_LOW), list(FRAME_SPAN)])
	for f in (weathered, bakeable, baked, plain, emitting, fingerprint, placed, cycles, scene_faces, surface, near, face_uvs, restored, stored, surfaced):
		add(inspect.getsource(f).encode())
	for name in ("weather.py", "plates.py") + (("tower.py", "mast.py") if group["material"] == "island" else ()):
		add((HERE / name).read_bytes())
	own = []
	for o in objs:
		mesh = o.data
		world = placed(o)
		chosen, faces = cycles(o, target)
		smooth = np.empty(len(mesh.polygons), bool)
		mesh.polygons.foreach_get("use_smooth", smooth)
		add(o.name.encode())
		add(repr(sorted(zip(faces, smooth[chosen].tolist()))).encode())
		used = np.unique(np.concatenate([np.array(f, np.int64) for f in faces])) if faces else np.zeros(0, np.int64)
		add(used.tobytes())
		add(world[used].tobytes())
		sharp = mesh.attributes.get("sharp_edge")
		if sharp is not None and len(mesh.edges):
			flags = np.empty(len(mesh.edges), bool)
			sharp.data.foreach_get("value", flags)
			ends = np.empty(len(mesh.edges) * 2, np.int32)
			mesh.edges.foreach_get("vertices", ends)
			pairs = np.sort(ends.reshape(-1, 2)[flags], 1)
			pairs = pairs[np.isin(pairs, used).all(1)]
			add(pairs[np.lexsort(pairs.T[::-1])].tobytes())
		# its faces as triangles, any cut of them, for where its surface lies
		for face in faces:
			for k in range(1, len(face) - 1):
				own.append(world[[face[0], face[k], face[k + 1]]])
	low, high, digests = scene
	# a texel's occlusion looks spec.occlusion metres; the points over the
	# group's faces lie no more than 1 m apart along their edges
	keep = near(surface(np.array(own), 1.0), low, high, spec.get("occlusion", 3.0) + 1.0)
	add(b"".join(sorted(digests[i] for i in np.nonzero(keep)[0])))
	return h.hexdigest()


def face_uvs(o, target, uv=None):
	# The object's faces in `target`, each by its cycle, with its corners' UVs
	# from the layer's (N, 2) `uv` taken in the cycle's order: [(cycle, uvs)]
	import numpy as np
	starts = np.empty(len(o.data.polygons), np.int32)
	o.data.polygons.foreach_get("loop_start", starts)
	chosen, faces, turns = cycles(o, target, turned=True)
	out = []
	for p, face, k in zip(chosen, faces, turns):
		loops = starts[p] + (np.arange(len(face)) + k) % len(face)
		out.append((face, loops, None if uv is None else uv[loops]))
	return out


def stored(entry, objs, target, pictures, normals):
	# A group's atlas into the cache: its faces' UVs, each face by its cycle,
	# its colour and surface maps' files and its normal map (8-bit, as baked); the three
	# newest of its entries kept
	import shutil
	import numpy as np
	partial = entry.with_name(entry.name + ".part")
	shutil.rmtree(partial, ignore_errors=True)
	partial.mkdir(parents=True)
	uvs = {}
	for o in objs:
		layer = o.data.uv_layers["atlas"]
		uv = np.empty(len(layer.data) * 2, np.float32)
		layer.data.foreach_get("uv", uv)
		faces = face_uvs(o, target, uv.reshape(-1, 2))
		uvs[o.name + "/sizes"] = np.array([len(f) for f, _, _ in faces], np.int32)
		uvs[o.name + "/cycles"] = np.array([v for f, _, _ in faces for v in f], np.int32)
		uvs[o.name + "/uv"] = np.concatenate([u for _, _, u in faces]) if faces else np.zeros((0, 2), np.float32)
	np.savez(partial / "uv.npz", **uvs)
	for picture in pictures:
		shutil.copyfile(picture, partial / picture.name)
	if normals is not None:
		np.save(partial / "normal.npy", np.round(normals * 255).astype(np.uint8))
	shutil.rmtree(entry, ignore_errors=True)
	partial.rename(entry)
	material = entry.name.rsplit("-", 1)[0]
	kept = sorted((p for p in entry.parent.glob(material + "-*") if not p.name.endswith(".part")), key=lambda p: p.stat().st_mtime)
	for p in kept[:-3]:
		shutil.rmtree(p, ignore_errors=True)


def restored(entry, objs, target):
	# A cached atlas's UVs onto the group's faces, each face found by its
	# cycle; a cycle twice over (a face doubled) takes the cached UVs of its
	# twins in turn, which lie on the same place. False, changing nothing,
	# when the faces and the cache's differ
	import numpy as np
	uvs = np.load(entry / "uv.npz")
	found = []
	for o in objs:
		sizes, flat, values = uvs[o.name + "/sizes"], uvs[o.name + "/cycles"], uvs[o.name + "/uv"]
		cached, at = {}, 0
		for n in sizes:
			cached.setdefault(tuple(flat[at : at + n].tolist()), []).append(values[at : at + n])
			at += n
		layer = o.data.uv_layers["atlas"]
		uv = np.empty(len(layer.data) * 2, np.float32)
		layer.data.foreach_get("uv", uv)
		uv = uv.reshape(-1, 2)
		for face, loops, _ in face_uvs(o, target):
			if not cached.get(face):
				return False
			uv[loops] = cached[face].pop(0)
		if any(cached.values()):
			return False
		found.append((o, uv))
	for o, uv in found:
		o.data.uv_layers["atlas"].data.foreach_set("uv", uv.ravel())
	return True


def surfaced(tree, image, mapped=None):
	# A material's surface map as glTF packs it: the occlusion from its red
	# (through the exporter's own output group, which Blender's shading has no
	# socket for), the roughness from its green, the metalness from its blue;
	# read through the UVs `mapped` names, or the mesh's own
	source = tree.nodes.new("ShaderNodeTexImage")
	source.image = image
	if mapped:
		tree.links.new(mapped.outputs["UV"], source.inputs["Vector"])
	split = tree.nodes.new("ShaderNodeSeparateColor")
	tree.links.new(source.outputs["Color"], split.inputs["Color"])
	bsdf = tree.nodes["Principled BSDF"]
	tree.links.new(split.outputs["Green"], bsdf.inputs["Roughness"])
	tree.links.new(split.outputs["Blue"], bsdf.inputs["Metallic"])
	group = bpy.data.node_groups.get("glTF Material Output")
	if group is None:
		group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
		group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	settings = tree.nodes.new("ShaderNodeGroup")
	settings.node_tree = group
	tree.links.new(split.outputs["Red"], settings.inputs["Occlusion"])


def weathered(facts, out, cache=None):
	# Each weathered group's atlas (weather.py): its meshes' faces in the
	# group's material unwrapped and packed into one, each texel's position,
	# normal and ambient occlusion baked, weather.py's colour, height and
	# surface maps drawn from them, and the height baked into a tangent-space
	# normal map; the group's material wears the colour, the surface map (its
	# occlusion, roughness and metalness) and the normal map
	import numpy as np
	spec = LAYOUT.get("weathering")
	if not spec:
		return
	bakeable()
	folder = Path(tempfile.mkdtemp(dir=Path(out).parent))
	if cache:
		# a group whose inputs a build has seen takes its atlas from the cache,
		# keyed (fingerprint()) on the facts weather.py reads and the faces round it
		inputs = json.loads(subprocess.run(["python3", "-I", str(HERE / "weather.py"), "--inputs", "--facts", str(facts)],
			check=True, capture_output=True, text=True).stdout)
		bpy.context.view_layer.update()
		scene = scene_faces()
		# every group's key first, on the meshes as built: making one group's
		# atlas leaves its meshes changed for the next group on them
		keys = {}
		for group in spec["groups"]:
			objs = [NODES[n] for n in group["meshes"] if n in NODES and NODES[n].type == "MESH"]
			if objs:
				keys[group["material"]] = fingerprint(group, objs, MATERIALS[group["material"]], spec, inputs, scene)
	for group in spec["groups"]:
		target = MATERIALS[group["material"]]
		objs = [NODES[n] for n in group["meshes"] if n in NODES and NODES[n].type == "MESH"]
		if not objs:
			continue
		size = group["size"]
		area = 0.0
		for o in objs:
			# one atlas layer a mesh, which each group's faces share, each
			# group packing its own into the whole square
			if "atlas" not in o.data.uv_layers:
				# a copy of the mesh's active layer (the deck's paint, the
				# lettering), which its other faces keep (single_layers())
				o.data.uv_layers.new(name="atlas", do_init=True)
			o.data.uv_layers.active = o.data.uv_layers["atlas"]
			for poly in o.data.polygons:
				poly.select = o.data.materials[poly.material_index] == target
				if poly.select:
					area += poly.area
		entry = Path(cache) / f"{group['material']}-{keys[group['material']][:24]}" if cache else None
		if entry is not None and (entry / "uv.npz").exists() and restored(entry, objs, target):
			print(f"weathered {group['material']}: from the cache, {entry.name}", flush=True)
			colour_png = entry / f"{group['material']}.png"   # the file's name the exported image's
			surface_png = entry / f"{group['material']}_surface.png"
			normals = None if group.get("flat") else np.load(entry / "normal.npy").astype(np.float32) / np.float32(255)
		else:
			print(f"weathered {group['material']}: baked", flush=True)
			bpy.ops.object.select_all(action="DESELECT")
			for o in objs:
				o.select_set(True)
			bpy.context.view_layer.objects.active = objs[0]
			# the group's faces selected in edit mode, by face: in vertex mode the
			# vertices an earlier pass left selected decide what the UV operators
			# move, which packed faces outside the group into its atlas and
			# repacked a group already baked on the same mesh
			bpy.context.tool_settings.mesh_select_mode = (False, False, True)
			bpy.ops.object.mode_set(mode="EDIT")
			for o in objs:
				mesh = bmesh.from_edit_mesh(o.data)
				mine = {i for i, m in enumerate(o.data.materials) if m == target}
				for f in mesh.faces:
					f.select_set(False)
				for f in mesh.faces:
					f.select_set(f.material_index in mine)
				bmesh.update_edit_mesh(o.data)
			bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.0, area_weight=0.0, scale_to_bounds=False)
			bpy.ops.uv.average_islands_scale()
			bpy.ops.uv.pack_islands(rotate=True, margin=4.0 / size)
			bpy.ops.object.mode_set(mode="OBJECT")
			# every other face's UVs gathered to one point while this group bakes (a
			# new layer gives each face the whole square; another group's packing
			# overlaps this one's), so only its own faces reach its images
			others = {}
			for o in objs:
				layer = o.data.uv_layers["atlas"]
				uv = np.empty(len(layer.data) * 2, np.float32)
				layer.data.foreach_get("uv", uv)
				mine = np.zeros(len(layer.data), bool)
				for poly in o.data.polygons:
					if o.data.materials[poly.material_index] == target:
						mine[poly.loop_start : poly.loop_start + poly.loop_total] = True
				others[o.name] = (~mine, uv.reshape(-1, 2)[~mine].copy())
				uv.reshape(-1, 2)[~mine] = 0.0
				layer.data.foreach_set("uv", uv)

			def position(tree):
				# the texel's place in the ship frame, scaled into the frame's box
				geometry = tree.nodes.new("ShaderNodeNewGeometry")
				low = tree.nodes.new("ShaderNodeVectorMath")
				low.operation = "SUBTRACT"
				low.inputs[1].default_value = FRAME_LOW
				span = tree.nodes.new("ShaderNodeVectorMath")
				span.operation = "DIVIDE"
				span.inputs[1].default_value = FRAME_SPAN
				tree.links.new(geometry.outputs["Position"], low.inputs[0])
				tree.links.new(low.outputs["Vector"], span.inputs[0])
				return span.outputs["Vector"]

			def facing(tree):
				geometry = tree.nodes.new("ShaderNodeNewGeometry")
				half = tree.nodes.new("ShaderNodeVectorMath")
				half.operation = "MULTIPLY_ADD"
				half.inputs[1].default_value = (0.5, 0.5, 0.5)
				half.inputs[2].default_value = (0.5, 0.5, 0.5)
				tree.links.new(geometry.outputs["Normal"], half.inputs[0])
				return half.outputs["Vector"]

			# each map into the ship frame as it comes (Blender's (x, y, z) is the
			# ship's (x, -z, y)), dropping what it no longer needs before the next
			where = baked(objs, "EMIT", size, emitting(position))
			# the texels a face covers: the bake clears the rest to nothing, their
			# alpha to 1 as a covered one's, and no place on the ship is all 0
			# (the frame's own corner)
			valid = where[..., :3].any(-1)
			low, span = np.array(FRAME_LOW[:], np.float32), np.array(FRAME_SPAN[:], np.float32)
			ship = np.empty(where.shape[:2] + (3,), np.float32)
			ship[..., 0] = low[0] + where[..., 0] * span[0]
			ship[..., 1] = low[2] + where[..., 2] * span[2]
			ship[..., 2] = -(low[1] + where[..., 1] * span[1])
			del where
			normal = baked(objs, "EMIT", size, emitting(facing), float_buffer=False)
			facing_ship = np.empty(normal.shape[:2] + (3,), np.float16)
			facing_ship[..., 0] = normal[..., 0] * 2 - 1
			facing_ship[..., 1] = normal[..., 2] * 2 - 1
			facing_ship[..., 2] = -(normal[..., 1] * 2 - 1)
			del normal
			ao = baked(objs, "AO", size, plain, float_buffer=False, samples=spec.get("samples", 32))[..., 0].astype(np.float16)
			maps = folder / f"{group['material']}.npz"
			np.savez(maps, position=ship, normal=facing_ship, ao=ao, valid=valid,
				texel=np.float32(math.sqrt(area / max(int(valid.sum()), 1))))
			del ship, facing_ship, ao, valid
			colour_png, height_png, surface_png = (folder / f"{group['material']}{kind}.png" for kind in ("", "_height", "_surface"))
			subprocess.run(["python3", "-I", str(HERE / "weather.py"), str(maps), group["material"], str(colour_png), str(height_png),
				str(surface_png), "--facts", str(facts)], check=True)
			maps.unlink()
			height = bpy.data.images.load(str(height_png))
			height.colorspace_settings.name = "Non-Color"

			def bumped(image):
				# the height, as a bump on a plain surface, for the normal bake
				m = bpy.data.materials.new("bake")
				m.use_nodes = True
				tree = m.node_tree
				bsdf = tree.nodes["Principled BSDF"]
				source = tree.nodes.new("ShaderNodeTexImage")
				source.image = height
				bump = tree.nodes.new("ShaderNodeBump")
				bump.inputs["Distance"].default_value = spec.get("relief", 0.01)   # metres of relief across the height map's range
				tree.links.new(source.outputs["Color"], bump.inputs["Height"])
				tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
				target_node = tree.nodes.new("ShaderNodeTexImage")
				target_node.image = image
				tree.nodes.active = target_node
				return m

			# a flat group (layout.weathering.groups[].flat) wears its colour alone,
			# no normal map
			normals = None if group.get("flat") else baked(objs, "NORMAL", size, bumped, float_buffer=False, samples=4)
			for o in objs:
				layer = o.data.uv_layers["atlas"]
				uv = np.empty(len(layer.data) * 2, np.float32)
				layer.data.foreach_get("uv", uv)
				rest, kept = others[o.name]
				uv.reshape(-1, 2)[rest] = kept
				layer.data.foreach_set("uv", uv)
			bpy.data.images.remove(height)
			height_png.unlink()
			if entry is not None:
				stored(entry, objs, target, (colour_png, surface_png), normals)
		colour = bpy.data.images.load(str(colour_png))
		colour.name = group["material"]
		colour.pack()
		surface = bpy.data.images.load(str(surface_png))
		surface.name = f"{group['material']}_surface"
		surface.colorspace_settings.name = "Non-Color"
		surface.pack()
		if colour_png.parent == folder:
			colour_png.unlink()
			surface_png.unlink()
		tree = target.node_tree
		bsdf = tree.nodes["Principled BSDF"]
		base = tree.nodes.new("ShaderNodeTexImage")
		base.image = colour
		mapped = tree.nodes.new("ShaderNodeUVMap")
		mapped.uv_map = "atlas"
		tree.links.new(mapped.outputs["UV"], base.inputs["Vector"])
		tree.links.new(base.outputs["Color"], bsdf.inputs["Base Color"])
		surfaced(tree, surface, mapped)
		if normals is None:
			continue
		normal_image = bpy.data.images.new(f"{group['material']}_normal", size, size, alpha=False)
		normal_image.colorspace_settings.name = "Non-Color"
		normal_image.pixels.foreach_set(np.ascontiguousarray(normals[::-1]).ravel())
		normal_image.pack()
		bumpy = tree.nodes.new("ShaderNodeTexImage")
		bumpy.image = normal_image
		tree.links.new(mapped.outputs["UV"], bumpy.inputs["Vector"])
		relief = tree.nodes.new("ShaderNodeNormalMap")
		relief.uv_map = "atlas"
		tree.links.new(bumpy.outputs["Color"], relief.inputs["Color"])
		tree.links.new(relief.outputs["Normal"], bsdf.inputs["Normal"])
	folder.rmdir()


def ship_file(hulled, wounds):
	# The ship file (the plan's Contract, ford.json): the deck layout the
	# engine and the flight core read, and the points file; `wounds` what
	# damage() read off the built ship
	d = LAYOUT["deck"]
	out = {"frame": {"origin": "centreline, deployed waterline, midway along the flight deck",
		"axes": "x forward, y up, z starboard, metres"}}
	out["deck"] = {"height": d["height"], "outline": d["outline"]}
	out["catapults"] = []
	for c in LAYOUT.get("catapults", []):
		(ax, az), (fx, fz) = c["track"]
		heading = math.degrees(math.atan2(-(fz - az), fx - ax))   # positive to port, as the engine reads it
		entry = {"number": c["number"], "x": c["battery"][0], "z": c["battery"][1], "heading": round(heading, 3),
			"stroke": c["stroke"]}
		if "speed" in FACTS.get("catapults", {}):
			entry["speed"] = FACTS["catapults"]["speed"]["value"]   # the end speed a shot is capped at
		if c.get("deflector"):
			f = c["deflector"]
			(px, pz), (sx, sz) = sorted(f["hinge"], key=lambda p: p[1])
			# the panel's heading: square to its hinge (port end to starboard
			# end), positive to port
			heading = math.degrees(math.atan2(sx - px, sz - pz))
			entry["deflector"] = {"x": round((px + sx) / 2, 3), "z": round((pz + sz) / 2, 3), "width": round(math.dist((px, pz), (sx, sz)), 3),
				"depth": f["depth"], "heading": round(heading, 3)}
		out["catapults"].append(entry)
	for key in ("landing", "lens", "parking", "lights", "consoles", "antennas"):
		if key in LAYOUT:
			out[key] = LAYOUT[key]
	if LAYOUT.get("takeoff"):
		# the run a jet takes off along without a catapult: each start stands its run short of the deck's end
		t = LAYOUT["takeoff"]
		out["takeoff"] = {"line": t["line"], "width": t["width"], "starts": [
			{"name": s["name"], "x": round(t["line"][1][0] - s["run"], 3), "lip": s["run"]} for s in t["starts"]]}
	if LAYOUT.get("lens", {}).get("housing"):
		# the model carries the lens's housing: the engine draws only its lights
		out["lens"] = {**{k: v for k, v in LAYOUT["lens"].items() if k != "housing"}, "housed": True}
	if LAYOUT.get("island"):
		# the island as the server collides with it (decision 20): its prisms'
		# plans and heights, and the mast's top
		i = LAYOUT["island"]
		out["island"] = {"prisms": [{"outline": p["outline"], "bottom": p["bottom"], "top": p["top"]} for p in i.get("prisms", [])]}
		poles = i.get("poles", [])
		if poles:
			mast = max(poles, key=lambda p: p["top"])
			out["island"]["mast"] = {"position": mast["base"], "top": mast["top"]}
	if LAYOUT.get("vehicles", {}).get("parked"):
		# the deck's vehicles as the server collides with them
		out["vehicles"] = [footprint(p) for p in LAYOUT["vehicles"]["parked"]]
	if hulled:
		out["hull"] = hulled
		if LAYOUT["hull"].get("screws"):
			out["hull"]["screws"] = LAYOUT["hull"]["screws"]   # each pair's offset from the centreline, and their diameter: the wake's races
		if wounds:
			out["hull"]["tight"] = wounds["tight"]   # how high above the waterline her hull keeps water out, along her
	out["elevators"] = [{"number": e["number"], "side": e["side"], "outline": e["outline"]} for e in LAYOUT.get("elevators", [])]
	out["texture"] = d["texture"]
	out["joints"] = dict(sorted(JOINTS.items()))
	if MOUNTS:
		out["mounts"] = MOUNTS
	for key in ("arrays", "regions"):
		if wounds:
			out[key] = wounds[key]
	return out


def measured(name):
	# The sizes each distant stage stands in below (stages), which claude/scripts/air/stagemeasure.py measures
	# in the game into the shipped data file once the build is done: carried over, they are what the last
	# model measured, so measure again after changing a model or a distant stage
	path = HERE.parent.parent / "web/src/assets" / name
	stages = json.loads(path.read_text()).get("stages") if path.exists() else None
	if stages: print(f"{name}: the shipped stage sizes kept, {stages}; measure them again with claude/scripts/air/stagemeasure.py")
	return {"stages": stages} if stages else {}


def main():
	global FACTS, LAYOUT
	args = sys.argv[sys.argv.index("--") + 1 :]
	facts = HERE / "facts.json"
	if "--facts" in args:
		i = args.index("--facts")
		facts = Path(args[i + 1])
		del args[i : i + 2]
	# --cache DIR: weathered atlases kept between builds (weathered())
	cache = None
	if "--cache" in args:
		i = args.index("--cache")
		cache = Path(args[i + 1])
		del args[i : i + 2]
	FACTS = json.loads(facts.read_text())
	LAYOUT = FACTS["layout"]
	out = [a for a in args if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	flight_deck()
	elevators()
	catapults()
	consoles()
	arresting()
	hatches()
	antennas()
	island()
	sides()
	hulled = hull()
	openings()
	print(f"hull lid: {lid()} faces where the deck leaves the hull's top open")
	settle()
	anchors()
	vehicles()
	regroup()
	part()
	built = triangles()   # the whole of her, for her lines of fire and her damage
	if ("--draft" not in args or "--clean" in args) and "--whole" not in args:
		clean_up(Path(out[0]).resolve().parent, cache)
	if "--draft" not in args:
		deck_texture(facts)
		if "lettering" in MATERIALS:
			lettering_texture(facts)
		# the joints seen posed (a deflector raised behind a jet) baked so,
		# their occlusion as they are seen, and put back to rest for export
		undo = posed(LAYOUT.get("weathering", {}).get("raised", []))
		weathered(facts, out[0], cache)
		undo()
		single_layers()
	# every paint drawn on its faces' fronts only (glTF doubleSided false),
	# but the sheets seen from both sides (BOTH): a face's back drawn too
	# lies a plate's thickness behind the face in front of it, where the
	# depth buffer draws the two through each other (stacks.py). Set after
	# the bakes, which see both sides
	for m in bpy.data.materials:
		m.use_backface_culling = m.name not in BOTH
	# the glTF exporter calls mesh.validate() on each mesh it exports, deletes
	# what that finds and goes on with a warning: a mesh it would change fails
	# the build here instead, so the model exported is the one built
	for o in bpy.data.objects:
		if o.type == "MESH":
			copy = o.data.copy()
			changed = copy.validate()
			bpy.data.meshes.remove(copy)
			if changed:
				raise RuntimeError(f"mesh {o.name} is not valid: the glTF exporter would change it")
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False)
	sys.path[:0] = [str(HERE), str(HERE.parent)]
	lines, wounds = "--draft" not in args or "--lines" in args, None
	if MOUNTS or LAYOUT.get("regions"):
		if MOUNTS and lines:
			firing_lines(*built)
		if LAYOUT.get("regions"):
			wounds = damage(*built, lines)
	Path(out[1]).write_text(json.dumps({**ship_file(hulled, wounds), **measured("ford.json")}, indent="\t") + "\n")
	if "--draft" not in args and "--whole" not in args:   # every plate's edge given the corners along it, or what is behind shows through as dark points
		subprocess.run(["python3", "-I", str(HERE / "sew.py"), out[0], out[1], out[0]], check=True)
	if len(out) > 2:
		features = {"about": "The model's named points and curves, each on the node it rides on, at rest in the ship frame (build.py).",
			"landmarks": {name: {"at": exported(p), "node": n} for name, (p, n) in sorted(MARKS.items())},
			"curves": {name: {"points": [exported(p) for p in points], "node": n} for name, (points, n) in sorted(CURVES.items())}}
		Path(out[2]).write_text(json.dumps(features, indent="\t") + "\n")


if __name__ == "__main__":
	main()
