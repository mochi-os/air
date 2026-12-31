# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays a model's islands out on several atlases, each a material of its own, and
# shades them (blend.py): the body, the wings with the fin, and the small parts
# each take a sheet, at texels to suit how close they are seen. paint.py gives
# the colours. From the KC-30A's.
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


def layout(parts, sheet, weight, size, cut=None):
	# The corners of the faces a sheet takes, in texels: {part: {face: (N, 2)}}.
	# sheet(part, island, finish) -> whether it does, weight(island, finish) ->
	# its share of the sheet's own density; cut: the most an island may measure,
	# metres: a longer one, which would set the scale of all, is laid in pieces
	low, high, share, faces = {}, {}, {}, {}
	for name, part in parts.items():
		faces[name] = [k for k in range(len(part.faces)) if sheet(name, part.islands[k], part.finishes[k])]
	piece = lambda part, k: part.islands[k]
	if cut:
		start, end = {}, {}
		for name, part in parts.items():
			for k in faces[name]:
				a, b, island = np.min(part.flat[k], 0), np.max(part.flat[k], 0), part.islands[k]
				start[island], end[island] = np.minimum(start.get(island, a), a), np.maximum(end.get(island, b), b)

		def piece(part, k):
			island = part.islands[k]
			a, wide = start[island], end[island] - start[island]
			way = int(np.argmax(wide))
			count = math.ceil(wide[way] / cut)
			return island if count < 2 else f"{island}|{min(int((np.mean(part.flat[k], 0) - a)[way] / wide[way] * count), count - 1)}"

	for name, part in parts.items():
		for k in faces[name]:
			flat, island = part.flat[k], piece(part, k)
			a, b = np.min(flat, 0), np.max(flat, 0)
			low[island], high[island] = np.minimum(low.get(island, a), a), np.maximum(high.get(island, b), b)
			share[island] = max(share.get(island, 0), weight(island, part.finishes[k]))
	spots, scale = pack({n: tuple(np.maximum(high[n] - low[n], 1e-3) * share[n]) for n in low}, size)
	out = {}
	for name, part in parts.items():
		rows = out[name] = {}
		for k in faces[name]:
			island = piece(part, k)
			x, y, turned = spots[island]
			q = (np.asarray(part.flat[k]) - low[island]) * scale * share[island]
			if turned:
				q = np.stack([q[:, 1], (high[island][0] - low[island][0]) * scale * share[island] - q[:, 0]], -1)
			rows[k] = q + [x + GAP, y + GAP]
	used = sum(np.prod(np.maximum(high[n] - low[n], 1e-3) * share[n]) for n in low) * scale**2 / size**2
	print(f"sheet: {len(low)} islands, {1000 / scale:.2f} mm a texel at {size}, {used:.0%} used")
	return out, scale


def raster(parts, corners, names, size):
	# What each texel shows, from the islands' own faces (copies share them): its
	# place (metres, Blender's axes), its finish and its island, each an index, -1
	# for none. Rows run up from the sheet's bottom
	islands = sorted({parts[n].islands[k] for n, rows in corners.items() for k in rows})
	index, wears = {n: i for i, n in enumerate(islands)}, {n: i for i, n in enumerate(names)}
	where = np.zeros((size, size, 3), np.float32)
	finish, island = np.full((size, size), -1, np.int16), np.full((size, size), -1, np.int16)
	for name, rows in corners.items():
		part = parts[name]
		vertices = np.array(part.vertices)
		for number, uv in rows.items():
			if part.copies[number]:
				continue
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
				keep = (wb > -reach) & (wc > -reach) & (wb + wc < 1 + reach) & (((wb >= 0) & (wc >= 0) & (wb + wc <= 1)) | (finish[window] < 0))
				b_, c_ = np.clip(wb[keep], 0, 1)[:, None], np.clip(wc[keep], 0, 1)[:, None]
				where[window][keep] = v[0] * (1 - b_ - c_) + v[k] * b_ + v[k + 1] * c_
				finish[window][keep] = wears[part.finishes[number]]
				island[window][keep] = index[part.islands[number]]
	return where, finish, island, islands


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


def occlusion(objects, copies, images, size, reach, samples=48):
	# Cycles' ambient occlusion over every sheet at once: {material: (size,
	# size)}. The copies' faces are moved off the sheets while it bakes, and a
	# material without a sheet bakes to a scrap
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = samples
	scene.cycles.seed = 0
	scene.world = scene.world or bpy.data.worlds.new("world")
	scene.world.light_settings.distance = reach
	made, targets, glazed = {}, [], []
	for m in sorted({slot.material for o in objects for slot in o.material_slots}, key=lambda m: m.name):
		wide = size if m.name in images else 8
		image = made[m.name] = bpy.data.images.new("occlusion." + m.name, wide, wide, alpha=False, float_buffer=True)
		image.colorspace_settings.name = "Non-Color"
		target = m.node_tree.nodes.new("ShaderNodeTexImage")
		target.image = image
		m.node_tree.nodes.active = target
		targets.append((m, target))
		alpha = m.node_tree.nodes["Principled BSDF"].inputs["Alpha"]      # glass shades nothing
		if alpha.default_value < 1:
			glazed.append((alpha, alpha.default_value))
			alpha.default_value = 0.0

	def move(by):
		for o in objects:
			uv = o.data.uv_layers.active.data
			loops = np.empty(len(uv) * 2, np.float32)
			uv.foreach_get("uv", loops)
			loops[0::2] += by * copies[o.name]
			uv.foreach_set("uv", loops)

	move(2)
	bpy.ops.object.select_all(action="DESELECT")
	for o in objects:
		o.select_set(True)
	bpy.context.view_layer.objects.active = objects[0]
	bpy.ops.object.bake(type="AO", use_clear=True, margin=6)
	move(-2)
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


def finer(image, rows, columns, size):
	# A coarser square image read between its texels at a finer one's
	n = image.shape[0]
	y, x = (np.clip((q + 0.5) * n / size - 0.5, 0, n - 1.001) for q in (rows, columns))
	i, j = y.astype(np.int32), x.astype(np.int32)
	f, g = (y - i).astype(np.float32), (x - j).astype(np.float32)
	return (image[i, j] * (1 - g) + image[i, j + 1] * g) * (1 - f) + (image[i + 1, j] * (1 - g) + image[i + 1, j + 1] * g) * f


def picture(array, file, quality):
	# An image from rows that run up from the bottom, packed into the scene
	from PIL import Image
	Image.fromarray(array[::-1]).save(file, "JPEG", quality=quality, subsampling=0)
	image = bpy.data.images.load(str(file))
	image.pack()
	image.name = Path(file).stem
	return image


def wear(material, colour, surface):
	# A material's colour, and its roughness and metalness from one image as glTF packs them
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
