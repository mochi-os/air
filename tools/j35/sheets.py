# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays the faces out on painted sheets, each a material of its own, finds what
# each texel shows, and shades it by Blender's ambient occlusion (build.py).
# paint.py gives the colours. The Rafale's and the KC-30A's before it, with the
# islands kept apart by node and each texel's face kept for its normal.
import math
from pathlib import Path

import bpy
import numpy as np

import mesh

GAP = 3   # texels kept clear round an island
SHARED = 0.05      # the most of an island that may lie under another face of it: a rudder's end folds 3 hundredths of one over on the flat


def skyline(boxes, size):
	# {name: (width, height)} in texels laid on a square `size` across, each
	# where its top comes lowest, either way up: {name: (x, y, turned)}, or None
	# if they do not fit
	line, out = [[0, 0, size]], {}   # stretches of the skyline: from, height, width
	for name in sorted(boxes, key=lambda n: (-max(boxes[n]), -min(boxes[n]), n)):
		best = None
		for turned in (False, True):
			w, h = boxes[name][::-1] if turned else boxes[name]
			for i, (x, _, _) in enumerate(line):
				if x + w > size:
					break
				top, left, k = 0, w, i
				while left > 0:
					top = max(top, line[k][1])
					left -= line[k][2]
					k += 1
				if top + h <= size and (best is None or (top + h, x) < best[:2]):
					best = (top + h, x, top, w, turned)
		if best is None:
			return None
		high, x, top, w, turned = best
		out[name] = (x, top, turned)
		fresh = []
		for a, y, wide in line:   # what the box covers of the line under it goes
			if a < x:
				fresh.append([a, y, min(wide, x - a)])
			if a + wide > x + w:
				fresh.append([max(a, x + w), y, a + wide - max(a, x + w)])
		fresh.append([x, high, w])
		fresh.sort()
		line = [fresh[0]]
		for a, y, wide in fresh[1:]:
			if y == line[-1][1]:
				line[-1][2] += wide
			else:
				line.append([a, y, wide])
	return out


def pack(boxes, size):
	# {name: (width, height)} in metres, already weighted: the islands' places in
	# texels and the texels a metre, the most that fit within half a percent
	area = sum(w * h for w, h in boxes.values())
	low, high, best = 0.0, size / math.sqrt(area) * 1.05, None
	while high - low > high * 0.005:
		middle = (low + high) / 2
		laid = skyline({n: (math.ceil(w * middle) + 2 * GAP, math.ceil(h * middle) + 2 * GAP) for n, (w, h) in boxes.items()}, size)
		if laid:
			low, best = middle, laid
		else:
			high = middle
	return best, low


def layout(parts, sheet, weight, size):
	# The corners of the faces a sheet takes, in texels: {part: {face: (N, 2)}}.
	# sheet(part, island, finish) -> whether it does, weight(the same) ->
	# its share of the sheet's own density
	shared = {at: lies for at, lies in mesh.doubled(parts, lambda *face: sheet(*face) or None).items() if lies > SHARED}
	if shared:
		raise RuntimeError(f"{len(shared)} islands hold two solids, each in the other's paint: {sorted(shared, key=shared.get)[-3:]}")
	low, high, share, faces = {}, {}, {}, {}
	for name, part in parts.items():
		faces[name] = [k for k in range(len(part.faces)) if sheet(name, part.islands[k], part.finishes[k])]
		for k in faces[name]:
			flat, island = part.flat[k], (name, part.islands[k])
			a, b = np.min(flat, 0), np.max(flat, 0)
			low[island], high[island] = np.minimum(low.get(island, a), a), np.maximum(high.get(island, b), b)
			share[island] = max(share.get(island, 0), weight(name, part.islands[k], part.finishes[k]))
	spots, scale = pack({n: tuple(np.maximum(high[n] - low[n], 1e-3) * share[n]) for n in low}, size)
	out = {}
	for name, part in parts.items():
		rows = out[name] = {}
		for k in faces[name]:
			island = (name, part.islands[k])
			x, y, turned = spots[island]
			q = (np.asarray(part.flat[k]) - low[island]) * scale * share[island]
			if turned:
				q = np.stack([q[:, 1], (high[island][0] - low[island][0]) * scale * share[island] - q[:, 0]], -1)
			rows[k] = q + [x + GAP, y + GAP]
	used = sum(np.prod(np.maximum(high[n] - low[n], 1e-3) * share[n]) for n in low) * scale**2 / size**2
	print(f"sheet: {len(low)} islands, {1000 / scale:.2f} mm a texel at {size}, {used:.0%} used")
	return out, scale


class Raster:
	# What each texel of a sheet shows. Rows run up from the sheet's bottom, and a texel is named by its flat index. It holds one
	# number a texel, the triangle there (-1 for none), and works the rest out for the texels asked for: a sheet 8192 a side
	# would take most of a gigabyte for the places alone
	def __init__(self, parts, corners, size):
		self.size, self.owners, self.owner, flat, solid = size, [], [], [], []      # owners: the (part, face) pairs `face` counts
		self.shown = np.full((size, size), -1, np.int32)
		for name, rows in corners.items():
			part = parts[name]
			vertices = np.array(part.vertices)
			for number, uv in rows.items():
				self.owners.append((name, number))
				q, v = uv - 0.5, vertices[part.faces[number]]
				for k in range(1, len(v) - 1):
					a, b, c = q[0], q[k], q[k + 1]
					area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
					if abs(area) < 1e-9:
						continue
					low, high = np.floor(np.min([a, b, c], 0)).astype(int), np.ceil(np.max([a, b, c], 0)).astype(int) + 1
					low, high = np.maximum(low, 0), np.minimum(high, size)
					wb, wc = weights(np.arange(low[0], high[0])[None], np.arange(low[1], high[1])[:, None], a, b, c, area)
					# half a texel past each edge, so an edge's own texels are covered
					reach = 0.75 / abs(area) * max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b))
					window = self.shown[low[1] : high[1], low[0] : high[0]]
					window[(wb > -reach) & (wc > -reach) & (wb + wc < 1 + reach) & (((wb >= 0) & (wc >= 0) & (wb + wc <= 1)) | (window < 0))] = len(flat)
					flat.append((a, b, c))
					solid.append((v[0], v[k], v[k + 1]))
					self.owner.append(len(self.owners) - 1)
		self.flat, self.solid, self.owner = np.array(flat).reshape(-1, 3, 2), np.array(solid).reshape(-1, 3, 3), np.array(self.owner, np.int32)
		self.covered = self.shown >= 0
		self.shown = self.shown.reshape(-1)

	def face(self, texels):
		# The face each shows, an index into the owners, -1 for none
		one = self.shown[texels]
		return np.where(one < 0, -1, self.owner[one])

	def place(self, texels):
		# And where on it, metres, in Blender's axes
		one = self.shown[texels]
		a, b, c = np.moveaxis(self.flat[one], (1, 2), (0, 1))
		area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		wb, wc = weights(texels % self.size, texels // self.size, a, b, c, area)
		wb, wc = np.clip(wb, 0, 1)[:, None], np.clip(wc, 0, 1)[:, None]
		v = self.solid[one]
		return (v[:, 0] * (1 - wb - wc) + v[:, 1] * wb + v[:, 2] * wc).astype(np.float32)


def weights(x, y, a, b, c, area):
	# How much of a triangle's second and third corners each place on the sheet takes
	return ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area, ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area


def spread(covered, steps=GAP + 2, band=1024):
	# For each uncovered texel near an island the covered one it repeats, so the
	# smaller mip levels bleed no other colour in: (rows' flat index, its source's)
	size, out = covered.shape[0], []
	for start in range(0, size, band):      # a band of rows at a time, with the rows about it that reach into it
		first, last = max(start - steps, 0), min(start + band + steps, size)
		here = covered[first:last]
		source = np.where(here, np.arange(first * size, last * size, dtype=np.int32).reshape(here.shape), np.int32(-1))
		for _ in range(steps):
			before = source.copy()
			for to, of in (((slice(1, None), slice(None)), (slice(None, -1), slice(None))), ((slice(None, -1), slice(None)), (slice(1, None), slice(None))), ((slice(None), slice(1, None)), (slice(None), slice(None, -1))), ((slice(None), slice(None, -1)), (slice(None), slice(1, None)))):
				take = (source[to] < 0) & (before[of] >= 0)
				source[to][take] = before[of][take]
		own = slice(start - first, min(start + band, size) - first)
		new = np.flatnonzero((source[own] >= 0) & ~here[own])
		out.append(((new + start * size).astype(np.int32), source[own].reshape(-1)[new]))
	return tuple(np.concatenate(rows) for rows in zip(*out))


def filled(covered, band=1024):
	# The covered texels' flat indices, in order
	size = covered.shape[0]
	return np.concatenate([(np.flatnonzero(covered[k : k + band]) + k * size).astype(np.int32) for k in range(0, size, band)])


def halved(image, size, band=1024):
	# A flat image of three bytes a texel at half its size, each texel the mean of four
	rows = image.reshape(size, size, 3)
	return np.concatenate([rows[k : k + band].reshape(-1, 2, size // 2, 2, 3).mean((1, 3)).astype(np.uint8) for k in range(0, size, band)])


def given(mesh, way):
	# Every corner of a mesh shaded as way (N, 3) has it, and the edges marked whose two sides are shaded otherwise:
	# Cycles parts a mesh's corners at its sharp edges alone, and bakes what meets at any other by the shading of one of them.
	# The attribute as it is: normals_split_custom_set() averages those a degree or two apart
	loops, corner, edge = len(mesh.loops), *(np.empty(len(mesh.loops), np.int32) for _ in range(2))
	mesh.loops.foreach_get("vertex_index", corner)
	mesh.loops.foreach_get("edge_index", edge)
	start, after = np.empty(len(mesh.polygons), np.int32), np.arange(loops) + 1
	mesh.polygons.foreach_get("loop_start", start)
	after[np.append(start[1:], loops) - 1] = start
	way = np.asarray(way, np.float32).reshape(-1, 3)
	ends = np.concatenate([np.arange(loops), after])
	both = np.tile(edge, 2)
	_, first, group = np.unique(both.astype(np.int64) * len(mesh.vertices) + corner[ends], return_index=True, return_inverse=True)
	sharp = np.zeros(len(mesh.edges), bool)
	sharp[both[(way[ends] * way[ends[first[group.ravel()]]]).sum(1) < np.cos(np.radians(1))]] = True
	mesh.shade_smooth()
	(mesh.attributes.get("sharp_edge") or mesh.attributes.new("sharp_edge", "BOOLEAN", "EDGE")).data.foreach_set("value", sharp)
	mesh.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", way.ravel())
	mesh.update()


def shading(objects):
	# What each mesh was given, for the key of its bake: cache.py reads the faces and the sharp edges
	out = []
	for o in sorted(objects, key=lambda o: o.name):
		held = o.data.attributes.get("custom_normal")
		if held is not None:
			way = np.empty(len(o.data.loops) * 3, np.float32)
			held.data.foreach_get("vector", way)
			out.append(way.tobytes())
	return out


def occlusion(objects, images, size, reach, samples=48):
	# Cycles' ambient occlusion over every sheet at once: {material: (size,
	# size)}, and -1 where none was baked. A material without a sheet bakes to a scrap
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = samples
	scene.cycles.seed = 0
	scene.world = scene.world or bpy.data.worlds.new("world")
	scene.world.light_settings.distance = reach
	made, targets, glazed = {}, [], []
	for m in sorted({slot.material for o in objects for slot in o.material_slots}, key=lambda m: m.name):
		alpha = m.node_tree.nodes["Principled BSDF"].inputs["Alpha"]      # glass shades nothing. It stays where it is: moved off, it draws out the frame's faces that share its corners into a curtain
		if alpha.default_value < 1:
			glazed.append((alpha, alpha.default_value))
			alpha.default_value = 0.0
		wide = size if m.name in images else 8
		image = made[m.name] = bpy.data.images.new("occlusion." + m.name, wide, wide, alpha=False, float_buffer=True)
		image.colorspace_settings.name = "Non-Color"
		image.pixels.foreach_set(np.full(wide * wide * 4, -1, np.float32))
		target = m.node_tree.nodes.new("ShaderNodeTexImage")
		target.image = image
		m.node_tree.nodes.active = target
		targets.append((m, target))
	bpy.ops.object.select_all(action="DESELECT")
	for o in objects:
		o.select_set(True)
	bpy.context.view_layer.objects.active = objects[0]
	bpy.ops.object.bake(type="AO", use_clear=False, margin=0)      # each part's margin would be laid over the texels of those baked before it
	for alpha, value in glazed:
		alpha.default_value = value
	out = {}
	for m, target in targets:
		image = made[m.name]
		if m.name in images:
			pixels = np.empty(size * size * 4, np.float32)
			image.pixels.foreach_get(pixels)
			out[m.name] = pixels.reshape(size, size, 4)[..., 0].copy()
		m.node_tree.nodes.remove(target)
		bpy.data.images.remove(image)
	return out


def islands(parts, face, owners, fine, shade):
	# Each face's island, by number, with -1 last for the bare sheet, and the island each texel of a baked sheet was baked from,
	# -1 for none. `face` gives those of flat indices of the finer sheet, `fine` a side
	number, size = {}, len(shade)
	isle = np.array([number.setdefault((n, parts[n].islands[k]), len(number)) for n, k in owners] + [-1], np.int32)
	middles = ((np.arange(size) + 0.5) * fine / size).astype(int)
	coarse = np.where(shade < 0, -1, isle[face((middles[:, None] * fine + middles).ravel())].reshape(size, size))
	missed = np.isin(isle, coarse, invert=True)
	print(f"shade: {len(np.unique(isle[missed]))} of {len(number)} islands, {missed.sum()} faces, too thin for a baked texel", flush=True)
	return isle, coarse


def picture(array, file, quality):
	# An image from rows that run up from the bottom, packed into the scene
	from PIL import Image
	Image.fromarray(array[::-1]).save(file, "JPEG", quality=quality, subsampling=0)
	image = bpy.data.images.load(str(file))
	image.pack()
	image.name = Path(file).stem
	return image


def wear(material, colour, surface):
	# A material's colour, and its occlusion, roughness and metalness from one image as glTF packs them
	nodes, links = material.node_tree.nodes, material.node_tree.links
	shader = nodes["Principled BSDF"]
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = colour
	links.new(texture.outputs["Color"], shader.inputs["Base Color"])
	surface.colorspace_settings.name = "Non-Color"
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = surface
	split = nodes.new("ShaderNodeSeparateColor")
	links.new(texture.outputs["Color"], split.inputs["Color"])
	links.new(split.outputs["Green"], shader.inputs["Roughness"])
	links.new(split.outputs["Blue"], shader.inputs["Metallic"])
	# the exporter takes occlusion from a group of this name
	group = bpy.data.node_groups.get("glTF Material Output")
	if group is None:
		group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
		group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	settings = nodes.new("ShaderNodeGroup")
	settings.node_tree = group
	links.new(split.outputs["Red"], settings.inputs["Occlusion"])
