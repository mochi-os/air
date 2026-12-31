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

GAP = 3   # texels kept clear round an island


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


def raster(parts, corners, size):
	# What each texel shows: its place (metres, Blender's axes) and its face, an
	# index into the (part, face) pairs given back, -1 for none. Rows run up from
	# the sheet's bottom
	where, face, owners = np.zeros((size, size, 3), np.float32), np.full((size, size), -1, np.int32), []
	for name, rows in corners.items():
		part = parts[name]
		vertices = np.array(part.vertices)
		for number, uv in rows.items():
			owner = len(owners)
			owners.append((name, number))
			q, v = uv - 0.5, vertices[part.faces[number]]
			for k in range(1, len(v) - 1):
				a, b, c = q[0], q[k], q[k + 1]
				area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
				if abs(area) < 1e-9:
					continue
				low, high = np.floor(np.min([a, b, c], 0)).astype(int), np.ceil(np.max([a, b, c], 0)).astype(int) + 1
				low, high = np.maximum(low, 0), np.minimum(high, size)
				x, y = np.arange(low[0], high[0])[None], np.arange(low[1], high[1])[:, None]
				wb = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
				wc = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
				# half a texel past each edge, so an edge's own texels are covered
				reach = 0.75 / abs(area) * max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b))
				window = (slice(low[1], high[1]), slice(low[0], high[0]))
				keep = (wb > -reach) & (wc > -reach) & (wb + wc < 1 + reach) & (((wb >= 0) & (wc >= 0) & (wb + wc <= 1)) | (face[window] < 0))
				b_, c_ = np.clip(wb[keep], 0, 1)[:, None], np.clip(wc[keep], 0, 1)[:, None]
				where[window][keep] = v[0] * (1 - b_ - c_) + v[k] * b_ + v[k + 1] * c_
				face[window][keep] = owner
	return where, face, owners


def spread(covered, steps=GAP + 2):
	# For each uncovered texel near an island the covered one it repeats, so the
	# smaller mip levels bleed no other colour in: (rows' flat index, its source's)
	size = covered.shape[0]
	source = np.where(covered, np.arange(size * size, dtype=np.int32).reshape(size, size), -1)
	for _ in range(steps):
		before = source.copy()
		for to, of in (((slice(1, None), slice(None)), (slice(None, -1), slice(None))), ((slice(None, -1), slice(None)), (slice(1, None), slice(None))), ((slice(None), slice(1, None)), (slice(None), slice(None, -1))), ((slice(None), slice(None, -1)), (slice(None), slice(1, None)))):
			take = (source[to] < 0) & (before[of] >= 0)
			source[to][take] = before[of][take]
	new = np.flatnonzero((source >= 0) & ~covered)
	return new, source.reshape(-1)[new]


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


def grooved(lines, covered, slope):
	# The lines' relief as a normal map at half their size, green up the picture. lines: how deep each texel lies, 0 to 255, rows up from the
	# bottom; slope: how steep a full depth falls over a texel. Islands stand a gap apart, so a texel's covered neighbours are its own island's
	high, wide = lines.shape
	out = np.empty((high // 2, wide // 2, 3), np.uint8)
	for start in range(0, high, 512):      # in bands, a row over each side
		rows = np.arange(start - 1, min(start + 512, high) + 1) % high
		h, on = lines[rows] * np.float32(-slope / 255), covered[rows]
		n = np.ones((len(rows), wide, 3), np.float32)
		for axis in (0, 1):
			both = np.roll(on, 1, axis) & np.roll(on, -1, axis) & on
			n[..., 1 - axis] = np.where(both, (np.roll(h, 1, axis) - np.roll(h, -1, axis)) / 2, 0)
		n = n[1:-1] / np.linalg.norm(n[1:-1], axis=2)[..., None]
		out[start // 2 : (start + len(n)) // 2] = (n * 127.5 + 127.5).reshape(len(n) // 2, 2, wide // 2, 2, 3).mean((1, 3)) + 0.5
	return out


def wear(material, colour, surface, relief=None):
	# A material's colour, its occlusion, roughness and metalness from one image as glTF packs them, and its relief as a normal map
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
	if relief is not None:
		relief.colorspace_settings.name = "Non-Color"
		texture, turned = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeNormalMap")
		texture.image = relief
		links.new(texture.outputs["Color"], turned.inputs["Color"])
		links.new(turned.outputs["Normal"], shader.inputs["Normal"])
