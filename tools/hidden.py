# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Faces no view can see, for the Blender builds: a triangle every one of
# whose sample points lies inside another closed shell, or against one
# (within `depth`, facing into it); and a wall left inside a part's own solid
# where pieces were merged across it (cells()). A build removes them before it
# unwraps, so they cost neither triangles nor atlas texels; its tests find any
# left.
#
# Only parts that move together hide each other's faces: `group` gives each
# object a key, the same for objects nothing between which moves (no joint,
# no part a loadout shows or hides), and a face is judged against the shells
# of its own group alone. A fin's root against the body stays when the fin
# turns, since turned it stands off the body; a pylon's against the wing when
# the loadout may hide the pylon.
#
# Runs inside Blender (bmesh, mathutils).
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# Two rays for the inside test, neither along an axis nor in a plane the
# builds' faces lie in; a point is inside only when both cross an odd number
# of faces, so a ray grazing a shared edge cannot call it inside
RAYS = (Vector((0.5773, 0.6012, 0.5523)).normalized(), Vector((-0.4317, 0.7421, -0.5125)).normalized())
# How far past a face a ray goes on, metres (0.0004 in, thinner than any part)
STEP = 1e-5
# Two faces meeting an edge within this angle of each other lie on each other,
# radians: single-precision corners on a short edge turn them apart by less
FLAT = 1e-3
# How far apart, on average, two sheets on one rim may stand and still be one
# wall drawn twice, metres (0.02 in)
CAP = 0.0005


class Shell:
	# One connected piece of an object's surface, in world space, its faces
	# wound as they are but those `turned`; or one closed space the piece
	# bounds (cells()), its faces wound out of it
	def __init__(self, faces, turned=(), closed=False):
		index, vertices = {}, []
		polygons = []
		for f in faces:
			ring = []
			for v in f.verts:
				if v not in index:
					index[v] = len(vertices)
					vertices.append(v.co.copy())
				ring.append(index[v])
			polygons.append(ring[::-1] if f in turned else ring)
		self.tree = BVHTree.FromPolygons(vertices, polygons)
		self.low = Vector(tuple(min(v[k] for v in vertices) for k in range(3)))
		self.high = Vector(tuple(max(v[k] for v in vertices) for k in range(3)))
		self.closed = closed or all(len(e.link_faces) == 2 for f in faces for e in f.edges)

	def near(self, p, depth):
		return all(self.low[k] - depth <= p[k] <= self.high[k] + depth for k in range(3))

	def inside(self, p):
		for ray in RAYS:
			count, origin = 0, p.copy()
			while True:
				hit = self.tree.ray_cast(origin, ray)[0]
				if hit is None:
					break
				count += 1
				# on past the face: the tree holds single-precision
				# coordinates, whose step at a jet's length (1e-6 m at 10 m)
				# would find the same face again
				origin = hit + ray * STEP
			if count % 2 == 0:
				return False
		return True

	def covers(self, p, normal, depth):
		# The point lies inside this shell, or on a face of it (within depth)
		# with its own face turned into that one; every face in reach, not the
		# nearest alone, since at an edge the nearest may be a side face
		if not self.near(p, depth):
			return False
		if any(facing.dot(normal) < -0.7 for _, facing, _, _ in self.tree.find_nearest_range(p, depth)):
			return True
		return self.closed and self.inside(p)


def welded(obj):
	# The object's surface in world space, its coincident vertices merged (an
	# imported glTF splits them at every seam), each face carrying the index
	# of the polygon it came from, wound outward (a mirrored object's world
	# matrix turns its winding inside out)
	bm = bmesh.new()
	bm.from_mesh(obj.data)
	bm.transform(obj.matrix_world)
	if obj.matrix_world.determinant() < 0:
		bmesh.ops.reverse_faces(bm, faces=bm.faces)
	layer = bm.faces.layers.int.new("polygon")
	for f in bm.faces:
		f[layer] = f.index
	bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
	bm.normal_update()
	bm.faces.ensure_lookup_table()
	return bm, layer


def pieces(bm):
	# The connected pieces of a surface, each a list of its faces
	seen, out = set(), []
	for start in bm.faces:
		if start in seen:
			continue
		piece, stack = [], [start]
		seen.add(start)
		while stack:
			f = stack.pop()
			piece.append(f)
			for e in f.edges:
				for g in e.link_faces:
					if g not in seen:
						seen.add(g)
						stack.append(g)
		out.append(piece)
	return out


def cells(piece):
	# The closed spaces a connected piece bounds where more than two of its
	# faces meet at some edge (pieces merged across a wall, or touching along
	# an edge), and the walls between them. Each face has two sides. Going
	# round an edge from one face to the next, the side of each that looks into
	# the gap between them bounds one space, and at an edge of one face alone
	# its two sides do; joined so at every edge, the sides fall into the spaces
	# the piece divides the world into, however its faces are wound. The volume
	# a space's faces hold, wound out of it, is a solid's if they enclose it;
	# the outside's is the negative of all the others'. A face with a closed
	# space on both sides is a wall no view can see. Returns ([(faces, those to
	# turn to face out of it)] for each closed space more than a STEP thick,
	# the walls). A piece whose sides do not part into an outside and a solid
	# gives neither
	index = {f: i for i, f in enumerate(piece)}
	middle = piece[0].verts[0].co.copy()

	def root(parent, i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i

	def into(loop, axis):
		# the way the loop's face lies from its edge
		return loop.face.normal.cross(axis) * (1 if loop.vert is loop.edge.verts[0] else -1)

	def cone(f):
		# the volume the face holds against the middle
		corners = [v.co - middle for v in f.verts]
		return sum(corners[0].dot(corners[k].cross(corners[k + 1])) for k in range(1, len(corners) - 1)) / 6
	axes = {e: (e.verts[1].co - e.verts[0].co).normalized() for f in piece for e in f.edges}
	# the sheets the piece's crowded edges cut it into, its open ones and the
	# folds that lay a face on its neighbour, and each sheet's rim of them
	sheet, ends = list(range(len(piece))), []
	for e, axis in axes.items():
		if len(e.link_loops) == 2:
			a, b = (into(loop, axis) for loop in e.link_loops)
			if a.dot(b) < 0 or a.cross(b).length > FLAT:
				a, b = e.link_faces
				sheet[root(sheet, index[a])] = root(sheet, index[b])
				continue
		ends.append(e)
	rims, holds, whole = {}, {}, set()
	for e in ends:
		for loop in e.link_loops:
			s = root(sheet, index[loop.face])
			if e in rims.setdefault(s, {}):
				whole.add(s)   # it meets itself there: a solid touching another along the edge, not a cap
			rims[s][e] = loop.vert is e.verts[0]
	for f, i in index.items():
		volume, area = holds.get(root(sheet, i), (0.0, 0.0))
		holds[root(sheet, i)] = volume + cone(f), area + f.calc_area()
	# two sheets on one rim with next to nothing between them are one wall
	# drawn twice, each merged piece's own cap on the ring they share: cut into
	# triangles each its own way they pass through each other, now one in front
	# and now the other, so the second counts as the first
	first, twins = {}, {}
	for s, rim in rims.items():
		if s in whole:
			continue
		other = first.setdefault(frozenset(rim), s)
		if other != s:
			e = next(iter(rim))
			gap = holds[other][0] - holds[s][0] * (1 if rim[e] == rims[other][e] else -1)
			if abs(gap) < CAP * holds[s][1]:
				twins[s] = other
	parent = list(range(2 * len(piece)))   # each face's front side, then its back

	def space(i):
		return root(parent, i)
	for e, axis in axes.items():
		across = axis.orthogonal().normalized()
		up = axis.cross(across)
		around = []
		for loop in e.link_loops:
			i = index[loop.face]
			if root(sheet, i) in twins:
				continue
			# turning on about the axis leaves the face by the side the turn
			# goes to, its front if it runs along the edge the axis's way
			lies, along = into(loop, axis), loop.vert is e.verts[0]
			around.append((math.atan2(lies.dot(up), lies.dot(across)), 2 * i + (not along), 2 * i + along))
		if not around:
			continue
		around.sort()
		# those at one angle lie on each other, taken from a gap round: the caps
		# of two solids back to back, the one left by its front (an even side)
		# before the one left by its back, at every edge they share; and sides
		# two solids have in common, one solid within the other
		start = next((k for k in range(len(around)) if (around[k][0] - around[k - 1][0]) % math.tau > FLAT), 0)
		turn, last, ranked = 0, around[start][0], []
		for angle, leaving, entering in around[start:] + around[:start]:
			turn += (angle - last) % math.tau > FLAT
			last = angle
			back, s = leaving % 2, root(sheet, leaving // 2)
			ranked.append((turn, back, s if back else -s, leaving, entering))
		ranked.sort()
		for (*_, leaving, _), (*_, entering) in zip(ranked, ranked[1:] + ranked[:1]):
			parent[space(leaving)] = space(entering)
	volume, area, held = {}, {}, {}
	for f, i in index.items():
		sides = space(2 * i), space(2 * i + 1)
		if sides[0] == sides[1] or root(sheet, i) in twins:
			continue
		for side, sign in zip(sides, (-1, 1)):   # out of the space in front of a face is against its normal
			volume[side] = volume.get(side, 0.0) + sign * cone(f)
			area[side] = area.get(side, 0.0) + f.calc_area()
			held.setdefault(side, []).append(f)
	outside = min(volume, key=volume.get, default=None)
	closed = {s for s in volume if s != outside and volume[s] > -STEP * area[s]}
	out = [(held[s], {f for f in held[s] if space(2 * index[f]) == s}) for s in sorted(closed) if volume[s] > STEP * area[s]]
	if not out:
		return [], set()
	inner = {root(sheet, i) for i in index.values() if space(2 * i) in closed and space(2 * i + 1) in closed}
	return out, {f for f, i in index.items() if twins.get(root(sheet, i), root(sheet, i)) in inner}


def samples(corners, steps):
	# Points over a triangle: its middle first (most triangles are seen there,
	# and the search stops at the first point seen), then a grid, corners and
	# edges included
	a, b, c = corners
	yield (a + b + c) / 3
	for i in range(steps + 1):
		for j in range(steps + 1 - i):
			k = steps - i - j
			yield (a * i + b * j + c * k) / steps


def spread(f):
	# Points over a face, a twentieth of the way in from its rim, where a
	# wall meets the skin
	middle = f.calc_center_median()
	corners = [middle + (v.co - middle) * 0.95 for v in f.verts]
	yield middle
	for a, b in zip(corners, corners[1:] + corners[:1]):
		yield from samples((middle, a, b), 3)


def faces(objects, group, depth=0.0005, steps=6):
	# {object name: {polygon index: the vertex indices of each of its
	# triangles no view can see}}. Judged by triangle, as the model is drawn:
	# a polygon partly seen can have whole triangles hidden. Each object's
	# place is its world matrix, which a build that has only just parented
	# and placed its objects has not yet had evaluated
	bpy.context.view_layer.update()
	surfaces = {}
	for obj in objects:
		bm, layer = welded(obj)
		shells, owner, walls = [], {}, set()

		def add(shell, polygons):
			shells.append(shell)
			for f in polygons:
				owner.setdefault(f[layer], []).append(shell)
		for piece in pieces(bm):
			if all(len(e.link_faces) < 3 for f in piece for e in f.edges):
				add(Shell(piece), piece)
				continue
			spaces, between = cells(piece)
			solids = [Shell(polygons, turned, closed=True) for polygons, turned in spaces]
			for solid, (polygons, _) in zip(solids, spaces):
				add(solid, polygons)
			# a wall is one only where the points either side of it, all over it,
			# lie in the piece's solids: two that pass through each other with no
			# edge where they cross can seem to nest, and what stands out of one
			# is seen
			inner = {f for f in between if all(any(s.inside(p + f.normal * (side * 5 * STEP)) for s in solids) for p in spread(f) for side in (-1, 1))}
			walls.update(f[layer] for f in inner)
			# the rest bound no solid: like any piece's own faces they hide
			# none of its, but its solids may hide them (a cap drawn twice)
			loose = [f for f in piece if f[layer] not in owner and f not in inner]
			if loose:
				add(Shell(loose), piece)
		bm.free()
		surfaces[obj.name] = (shells, owner, walls)
	keys = {obj.name: group(obj) for obj in objects}
	out = {}
	for obj in objects:
		_, owner, walls = surfaces[obj.name]
		others = [s for name, (shells, _, _) in surfaces.items() if keys[name] == keys[obj.name] for s in shells]
		# the boxes the shells can cover a point in: read for all of them at
		# once, since a jet's hundreds of thousands of triangles each met its
		# thousands of shells
		low = np.array([s.low for s in others], float).reshape(-1, 3) - depth
		high = np.array([s.high for s in others], float).reshape(-1, 3) + depth
		mesh, matrix = obj.data, obj.matrix_world
		flip = -1 if matrix.determinant() < 0 else 1
		mesh.calc_loop_triangles()
		found = {}
		for t in mesh.loop_triangles:
			if t.polygon_index in walls:
				found.setdefault(t.polygon_index, []).append(tuple(t.vertices))
				continue
			corners = [matrix @ mesh.vertices[i].co for i in t.vertices]
			own = owner.get(t.polygon_index, ())
			middle, placed = np.array(next(samples(corners, steps))), np.array(corners)
			if all(others[i] in own for i in np.flatnonzero(((low <= middle) & (middle <= high)).all(1))):
				continue   # its middle in no other shell's box: seen
			near = ((low <= placed.max(0) + STEP) & (placed.min(0) - STEP <= high)).all(1)
			rest = [s for s in (others[i] for i in np.flatnonzero(near)) if s not in own]
			normal = (corners[1] - corners[0]).cross(corners[2] - corners[0]) * flip
			if not rest or normal.length == 0:
				continue
			normal.normalize()
			if all(any(s.covers(p, normal, depth) for s in rest) for p in samples(corners, steps)):
				found.setdefault(t.polygon_index, []).append(tuple(t.vertices))
		out[obj.name] = found
	return out


def remove(objects, group, **options):
	# Removes the triangles no view can see from each object's mesh, and the
	# vertices nothing then uses: {object name: triangles removed}. Each mesh
	# is first cut into triangles, a quad across its first corner's diagonal
	# as the mesh's own triangles split it, so the triangles judged are the
	# ones exported: the exporter's split of a polygon need not be the
	# mesh's (a quad judged whole was exported with a hidden half). A twisted
	# quad the build split itself is already two triangles
	for obj in objects:
		bm = bmesh.new()
		bm.from_mesh(obj.data)
		bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="FIXED")
		bm.to_mesh(obj.data)
		bm.free()
	found = faces(objects, group, **options)
	counts = {}
	for obj in objects:
		gone = found.get(obj.name)
		if not gone:
			continue
		bm = bmesh.new()
		bm.from_mesh(obj.data)
		bm.faces.ensure_lookup_table()
		bmesh.ops.delete(bm, geom=[bm.faces[i] for i in gone], context="FACES_ONLY")
		bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
		bm.to_mesh(obj.data)
		bm.free()
		obj.data.update()
		counts[obj.name] = len(gone)
	return counts


def report(glb, points):
	# The model's hidden triangles as its tests read them: {object name:
	# [triangles, square inches]}, each object grouped as the builds group
	# it: by the joint it rides in its points file (the joints a build
	# writes), or on its own if it has shape keys (the F/A-18C's flexing wing)
	import json
	import mathutils
	bpy.ops.wm.read_factory_settings(use_empty=True)
	bpy.ops.import_scene.gltf(filepath=glb)
	joints = set(json.loads(open(points).read())["joints"])

	def rider(obj):
		while obj is not None:
			if obj.name in joints or (obj.data is not None and getattr(obj.data, "shape_keys", None)):
				return obj.name
			obj = obj.parent
		return None

	out = {}
	for name, polygons in faces([o for o in bpy.data.objects if o.type == "MESH"], rider).items():
		if polygons:
			obj = bpy.data.objects[name]
			corners = [[obj.matrix_world @ obj.data.vertices[i].co for i in t] for found in polygons.values() for t in found]
			out[name] = [len(corners), round(sum(mathutils.geometry.area_tri(*c) for c in corners) / 0.0254 ** 2, 3)]
	return out


if __name__ == "__main__":
	# blender -b --factory-startup -P hidden.py -- MODEL.glb POINTS.json: prints
	# "hidden" and the JSON of report()
	import json, sys
	glb, points = sys.argv[sys.argv.index("--") + 1 :][:2]
	print("hidden", json.dumps(report(glb, points)))
