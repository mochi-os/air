# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays the faces out on painted sheets, each a material of its own, finds what
# each texel shows, and shades it by Blender's ambient occlusion (build.py).
# paint.py gives the colours. The J-35's, with the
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


def occlusion(objects, images, size, reach, samples=48):
	# Cycles' ambient occlusion over every sheet at once: {material: (size,
	# size)}. A material without a sheet bakes to a scrap
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = samples
	scene.cycles.seed = 0
	scene.world = scene.world or bpy.data.worlds.new("world")
	scene.world.light_settings.distance = reach
	made, targets = {}, []
	for m in sorted({slot.material for o in objects for slot in o.material_slots}, key=lambda m: m.name):
		wide = size if m.name in images else 8
		image = made[m.name] = bpy.data.images.new("occlusion." + m.name, wide, wide, alpha=False, float_buffer=True)
		image.colorspace_settings.name = "Non-Color"
		target = m.node_tree.nodes.new("ShaderNodeTexImage")
		target.image = image
		m.node_tree.nodes.active = target
		targets.append((m, target))
	bpy.ops.object.select_all(action="DESELECT")
	for o in objects:
		o.select_set(True)
	bpy.context.view_layer.objects.active = objects[0]
	bpy.ops.object.bake(type="AO", use_clear=True, margin=6)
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


def quieted(shade, island, samples=48, reach=3):
	# A baked sheet without its grain: each texel the mean of those near it on its own island (-1 for none) that so few rays
	# cannot tell from it, so that a shadow keeps its edge. What is compared is each one's mean with its eight neighbours
	def beside(down, across):
		one = tuple(slice(max(d, 0), n + min(d, 0)) for d, n in zip((down, across), shade.shape))
		two = tuple(slice(max(-d, 0), n + min(-d, 0)) for d, n in zip((down, across), shade.shape))
		return one, two, (island[one] == island[two]) & (island[one] >= 0)
	near, total, count = range(-1, 2), np.zeros(shade.shape, np.float32), np.zeros(shade.shape, np.float32)
	for down in near:
		for across in near:
			one, two, same = beside(down, across)
			total[one] += shade[two] * same
			count[one] += same
	middle = np.divide(total, count, out=shade.astype(np.float32), where=count > 0)
	loose = np.maximum(middle * (1 - middle), 0.01) / samples / 9      # how far a mean of nine strays, squared
	total[:], count[:] = 0, 0
	for down in range(-reach, reach + 1):
		for across in range(-reach, reach + 1):
			one, two, same = beside(down, across)
			apart = np.maximum((middle[one] - middle[two]) ** 2 / loose[one] - 6, 0)
			weight = same * np.exp(-apart / 2 - (down * down + across * across) / 6, dtype=np.float32)
			total[one] += shade[two] * weight
			count[one] += weight
	return np.divide(total, count, out=shade.astype(np.float32), where=count > 0)


def islands(parts, face, owners, size):
	# Each face's island, by number, with -1 last for the bare sheet, and the island at the middle of each of a coarser sheet's texels
	number, face = {}, face.reshape(round(face.size**0.5), -1)
	isle = np.array([number.setdefault((n, parts[n].islands[k]), len(number)) for n, k in owners] + [-1], np.int32)
	middles = ((np.arange(size) + 0.5) * len(face) / size).astype(int)
	return isle, isle[face[np.ix_(middles, middles)]]


def finer(image, island, rows, columns, own, size):
	# A coarser square image read between its texels at a finer one's, from those on the texel's own island alone: the next lies
	# nearer on the sheet than one coarse texel is wide
	n = image.shape[0]
	y, x = (np.clip((q + 0.5) * n / size - 0.5, 0, n - 1.001) for q in (rows, columns))
	i, j = y.astype(np.int32), x.astype(np.int32)
	total, count = np.zeros(len(i), np.float32), np.zeros(len(i), np.float32)
	for reach in (0, 1, 2):      # and where none of the four beside it is its own, further out
		left = np.flatnonzero(count < 1e-3) if reach else slice(None)
		a, b, c = i[left], j[left], own[left]
		for down in range(-reach, reach + 2):
			for across in range(-reach, reach + 2):
				p, q = np.clip(a + down, 0, n - 1), np.clip(b + across, 0, n - 1)
				weight = np.maximum(1 + reach - np.abs(y[left] - p), 0) * np.maximum(1 + reach - np.abs(x[left] - q), 0) * (island[p, q] == c)
				total[left] += (image[p, q] * weight).astype(np.float32)
				count[left] += weight.astype(np.float32)
	return np.where(count >= 1e-3, total / np.maximum(count, 1e-3), image[np.round(y).astype(np.int32), np.round(x).astype(np.int32)])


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
