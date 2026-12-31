# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A baked shade read at a finer sheet's texels. An island is read from its own baked texels alone: the next lies nearer on the
# sheet than one baked texel is wide, and may be the inside of something, all but black. An island too thin for any baked texel to
# fall on is measured instead, by rays from its faces' corners as they stood for the bake. What lies beside it on the sheet drew
# bright lines along the strips inside open bays, and what it meets on the model is as often lit otherwise: a door's edge meets
# the skin in the open and the bay behind it. The bake must lay no margin, and mark what nothing was baked to below 0.
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

REACH = 2          # baked texels: how far out an island's own are looked for
RAYS = 64          # from each corner
CLEAR = 2e-5       # metres off its face a ray starts, or it meets the face itself
INSET = 0.2        # how far in from a corner, as a share of the way to the face's middle: a corner itself lies on whatever its face meets


class Sky:
	# What the objects see of the sky as they stand now, `reach` metres out: Cycles' own ambient occlusion, a corner at a time. Glass
	# shades nothing. An object's polygons are its part's faces, by number
	def __init__(self, objects, reach):
		self.reach, self.first, self.corner, self.place, solid = reach, {}, {}, {}, []
		for thing in objects:
			mesh = thing.data
			if not mesh or not len(mesh.polygons):
				continue
			at, loops, first = (np.empty(n, t) for n, t in ((len(mesh.vertices) * 3, np.float32), (len(mesh.loops), np.int32), (len(mesh.polygons), np.int32)))
			mesh.vertices.foreach_get("co", at)
			mesh.loops.foreach_get("vertex_index", loops)
			mesh.polygons.foreach_get("loop_start", first)
			world = np.array(thing.matrix_world)
			self.place[thing.name] = at.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
			self.corner[thing.name], self.first[thing.name] = loops, np.append(first, len(loops))
			wears = np.empty(len(mesh.polygons), np.int32)
			mesh.polygons.foreach_get("material_index", wears)
			clear = [k for k, slot in enumerate(thing.material_slots) if slot.material.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value < 1]
			mesh.calc_loop_triangles()
			three, face = np.empty(len(mesh.loop_triangles) * 3, np.int32), np.empty(len(mesh.loop_triangles), np.int32)
			mesh.loop_triangles.foreach_get("vertices", three)
			mesh.loop_triangles.foreach_get("polygon_index", face)
			solid.append(self.place[thing.name][three.reshape(-1, 3)[~np.isin(wears[face], clear)]])
		solid = np.concatenate(solid)
		self.tree = BVHTree.FromPolygons(solid.reshape(-1, 3).tolist(), np.arange(len(solid) * 3).reshape(-1, 3).tolist())
		turn, out = 2 * np.pi * 0.6180339887 * np.arange(RAYS), (np.arange(RAYS) + 0.5) / RAYS      # as many to each part of the sky as it lights the face by
		self.rays = np.stack([np.sqrt(out) * np.cos(turn), np.sqrt(out) * np.sin(turn), np.sqrt(1 - out)], 1)

	def at(self, name, face):
		# The share of it each of a face's corners sees
		q = self.place[name][self.corner[name][self.first[name][face] : self.first[name][face + 1]]]
		way = np.cross(q[1:-1] - q[0], q[2:] - q[0]).sum(0)
		long = np.linalg.norm(way)
		if long < 1e-14:
			return np.ones(len(q))
		way /= long
		side = np.cross(way, np.eye(3)[np.abs(way).argmin()])
		side /= np.linalg.norm(side)
		rays = [Vector(v) for v in (self.rays @ np.stack([side, np.cross(way, side), way])).tolist()]
		starts = q + (q.mean(0) - q) * INSET + way * CLEAR
		return np.array([sum(self.tree.ray_cast(at, ray, self.reach)[0] is None for ray in rays) / RAYS for at in map(Vector, starts.tolist())])


class Shade:
	# `image` is the baked sheet, square, its rows running up; `baked` the island each of its texels was baked from, -1 for none.
	# `owners` are the (part, face) pairs drawn on the finer sheet, `size` a side, `isle` each one's island, and `corners` where its
	# corners lie there: {part: {face: (corners, 2)}}, in texels. A part has `vertices`, metres, and `faces`. `sky` is the Sky it was baked under
	def __init__(self, image, baked, isle, owners, parts, corners, size, sky):
		self.image, self.baked, self.size = image, baked, size
		vertices = {n: np.array(parts[n].vertices, float) for n in {n for n, _ in owners}}
		spots = [np.asarray(corners[n][k], float) for n, k in owners]
		self.many = np.array([len(q) for q in spots])
		self.first = np.cumsum(self.many) - self.many
		self.place = np.concatenate([vertices[n][list(parts[n].faces[k])] for n, k in owners])
		spots, face = np.concatenate(spots) - 0.5, np.repeat(np.arange(len(owners)), self.many)
		self.light, near = self.own(spots[:, 1], spots[:, 0], np.asarray(isle)[face])
		for k in np.unique(face[~near]).tolist():
			mine = slice(self.first[k], self.first[k] + self.many[k])
			self.light[mine] = np.where(near[mine], self.light[mine], sky.at(*owners[k]))
		print(f"shade: {len(np.unique(face[~near]))} of {len(owners)} faces measured by rays", flush=True)

	def own(self, rows, columns, isle):
		# The shade between the baked texels of its own island about each place, and whether any was near
		n = len(self.image)
		y, x = (np.clip((q + 0.5) * n / self.size - 0.5, 0, n - 1.001) for q in (rows, columns))
		i, j = y.astype(np.int32), x.astype(np.int32)
		total, count = np.zeros(len(i), np.float32), np.zeros(len(i), np.float32)
		for reach in range(REACH + 1):
			left = np.flatnonzero(count < 1e-3)
			a, b, c, v, u = i[left], j[left], isle[left], y[left], x[left]
			light, heavy = np.zeros(len(left), np.float32), np.zeros(len(left), np.float32)
			for down in range(-reach, reach + 2):
				for across in range(-reach, reach + 2):
					p, q = np.clip(a + down, 0, n - 1), np.clip(b + across, 0, n - 1)
					weight = (np.maximum(1 + reach - np.abs(v - p), 0) * np.maximum(1 + reach - np.abs(u - q), 0) * (self.baked[p, q] == c)).astype(np.float32)
					light += self.image[p, q] * weight
					heavy += weight
			total[left], count[left] = light, heavy
		return total / np.maximum(count, 1e-3), count >= 1e-3

	def at(self, rows, columns, isle, face, place):
		# The shade of the finer sheet's texels: their rows and columns, islands, faces (an index into the owners) and places on the model
		out, near = self.own(rows, columns, isle)
		bare = np.flatnonzero(~near)
		if len(bare):      # between the corners of the one of its face's triangles it lies in
			f = np.asarray(face)[bare]
			number = np.maximum(self.many[f] - 2, 1)
			which, last = np.repeat(np.arange(len(f)), number), np.cumsum(number)
			first = self.first[f][which]
			step = np.arange(last[-1]) - (last - number)[which] + 1
			corner = np.stack([first, first + step, first + np.minimum(step + 1, self.many[f][which] - 1)], 1)
			a, b, c = np.moveaxis(self.place[corner], 1, 0)
			p, b, c = np.asarray(place, float)[bare][which] - a, b - a, c - a
			bb, bc, cc, pb, pc = ((u * v).sum(1) for u, v in ((b, b), (b, c), (c, c), (p, b), (p, c)))
			area = np.maximum(bb * cc - bc * bc, 1e-24)
			wb, wc = (cc * pb - bc * pc) / area, (bb * pc - bc * pb) / area
			share = np.stack([1 - wb - wc, wb, wc], 1)
			order = np.lexsort((-share.min(1), which))
			best = order[np.unique(which[order], return_index=True)[1]]
			share = np.maximum(share[best], 0)
			out[bare] = (share * self.light[corner[best]]).sum(1) / np.maximum(share.sum(1), 1e-9)
		return out
