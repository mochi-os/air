# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays the jet's islands out on several atlases, each a material of its own,
# and paints them (build.py). Its skin is too large for one image: its
# fuselage, its wings and its small parts each take a sheet, at texels to suit
# how close they are seen. paint.py gives the colours.
import math
from pathlib import Path

import bpy
import numpy as np

GAP = 3   # texels kept clear round an island
LEAST = 4   # and how wide the narrowest is: occlusion is baked at half a sheet's size, and each needs a texel of its own there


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


def pack(boxes, size, least):
	# {name: (width, height)} in metres, already weighted: the islands' places in
	# texels and the texels a metre, the most that fit within half a percent; none is narrower than `least` texels
	area = sum(w * h for w, h in boxes.values())
	low, high, best = 0.0, size / math.sqrt(area) * 1.05, None
	while high - low > high * 0.005:
		middle = (low + high) / 2
		laid = skyline({n: (max(math.ceil(w * middle), least) + 2 * GAP, max(math.ceil(h * middle), least) + 2 * GAP) for n, (w, h) in boxes.items()}, size)
		if laid:
			low, best = middle, laid
		else:
			high = middle
	return best, low


def layout(parts, sheet, weight, size, least=LEAST):
	# The corners of the faces a sheet takes, in texels: {part: {face: (N, 2)}}.
	# sheet(part, island, finish) -> whether it does, weight(island, finish) ->
	# its share of the sheet's own density; an island narrower than `least` texels is widened to that
	low, high, share, faces = {}, {}, {}, {}
	for name, part in parts.items():
		faces[name] = [k for k in range(len(part.faces)) if sheet(name, part.islands[k], part.finishes[k])]
		for k in faces[name]:
			flat, island = part.flat[k], part.islands[k]
			a, b = np.min(flat, 0), np.max(flat, 0)
			low[island], high[island] = np.minimum(low.get(island, a), a), np.maximum(high.get(island, b), b)
			share[island] = max(share.get(island, 0), weight(island, part.finishes[k]))
	wide = {n: np.maximum(high[n] - low[n], 1e-3) for n in low}
	spots, scale = pack({n: tuple(wide[n] * share[n]) for n in low}, size, least)
	each = {n: np.maximum(scale * share[n], least / wide[n]) for n in low}      # texels a metre, along and across
	out = {}
	for name, part in parts.items():
		rows = out[name] = {}
		for k in faces[name]:
			island = part.islands[k]
			x, y, turned = spots[island]
			q = (np.asarray(part.flat[k]) - low[island]) * each[island]
			if turned:
				q = np.stack([q[:, 1], (high[island][0] - low[island][0]) * each[island][0] - q[:, 0]], -1)
			rows[k] = q + [x + GAP, y + GAP]
	used = sum(np.prod(wide[n] * each[n]) for n in low) / size**2
	print(f"sheet: {len(low)} islands, {1000 / scale:.2f} mm a texel at {size}, {used:.0%} used")
	return out, scale


def within(wb, wc, a, b, c):
	# A triangle's weights for b and c, those outside it drawn to the nearest
	# point of its edges: clamped each by itself, a sliver's would leap along it
	out = (wb < 0) | (wc < 0) | (wb + wc > 1)
	if out.any():
		p = a + wb[out, None] * (b - a) + wc[out, None] * (c - a)
		best = np.full(len(p), np.inf)
		new = np.zeros((len(p), 2))
		for one, two, first, second in ((a, b, (0, 0), (1, 0)), (b, c, (1, 0), (0, 1)), (c, a, (0, 1), (0, 0))):
			d = two - one
			t = np.clip((p - one) @ d / max(d @ d, 1e-12), 0, 1)
			gone = np.linalg.norm(p - one - t[:, None] * d, axis=1)
			take = gone < best
			best[take] = gone[take]
			new[take] = (np.array(first) + t[:, None] * (np.array(second) - first))[take]
		wb, wc = wb.copy(), wc.copy()
		wb[out], wc[out] = new.T
	return wb, wc


def raster(parts, corners, names, size):
	# What each texel shows, from the islands' own faces (copies share them): its
	# place (metres, Blender's axes), its finish and its island, each an index, -1
	# for none, and the way its face looks (in 127ths). Rows run up from the sheet's bottom
	islands = sorted({parts[n].islands[k] for n, rows in corners.items() for k in rows})
	index, wears = {n: i for i, n in enumerate(islands)}, {n: i for i, n in enumerate(names)}
	where, facing = np.zeros((size, size, 3), np.float32), np.zeros((size, size, 3), np.int8)
	finish, island = np.full((size, size), -1, np.int16), np.full((size, size), -1, np.int16)
	taken, twice, count = np.full((size, size), -1, np.int32), {}, 0
	for name, rows in corners.items():
		part = parts[name]
		vertices = np.array(part.vertices)
		for number, uv in rows.items():
			if part.copies[number]:
				continue
			q, v, count = uv - 0.5, vertices[part.faces[number]], count + 1
			look = np.cross(v - v.mean(0), np.roll(v, -1, 0) - v.mean(0)).sum(0)
			look = np.round(look / max(np.linalg.norm(look), 1e-12) * 127)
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
				b_, c_ = (w[:, None] for w in within(wb[keep], wc[keep], a, b, c))
				spot = v[0] * (1 - b_ - c_) + v[k] * b_ + v[k + 1] * c_
				own = ((wb > 1e-3) & (wc > 1e-3) & (wb + wc < 1 - 1e-3))[keep]      # well within it, where no neighbour reaches
				had = taken[window][keep]
				shared = int((own & (had >= 0) & (had != count) & (np.linalg.norm(spot - where[window][keep], axis=1) > 0.002)).sum())
				if shared:
					twice[part.islands[number]] = twice.get(part.islands[number], 0) + shared
				taken[window][keep] = np.where(own, count, had)
				where[window][keep] = spot
				finish[window][keep] = wears[part.finishes[number]]
				island[window][keep] = index[part.islands[number]]
				facing[window][keep] = look
	if twice:      # two places under one name, each painted over the other
		raise ValueError(f"islands laid on themselves, in texels: {dict(sorted(twice.items(), key=lambda kind: -kind[1])[:20])}")
	return where, finish, island, islands, facing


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
	# size)}, below zero where no face lies: the bake's own margin would run over the islands beside it. The copies' faces are
	# moved off the sheets while it bakes, and a material without a sheet bakes to a scrap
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
		image.pixels.foreach_set(np.full(wide * wide * 4, -1, np.float32))
		target = m.node_tree.nodes.new("ShaderNodeTexImage")
		target.image = image
		m.node_tree.nodes.active = target
		targets.append((m, target))

	def move(by):
		for o in objects:
			uv = o.data.uv_layers.active.data
			loops = np.empty(len(uv) * 2, np.float32)
			uv.foreach_get("uv", loops)
			loops[0::2] += by * copies[o.name]
			uv.foreach_set("uv", loops)

	clear = {m: m.node_tree.nodes["Principled BSDF"].inputs["Alpha"] for m, _ in targets}      # light passes what is glazed
	was = {m: a.default_value for m, a in clear.items() if a.default_value < 1}
	for m in was:
		clear[m].default_value = 0.0
	move(2)
	bpy.ops.object.select_all(action="DESELECT")
	for o in objects:
		o.select_set(True)
	bpy.context.view_layer.objects.active = objects[0]
	bpy.ops.object.bake(type="AO", use_clear=False, margin=0)
	move(-2)
	for m, value in was.items():
		clear[m].default_value = value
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


def owners(parts, corners, names, size, coarse):
	# The island each texel of a coarser bake of a sheet lies on, by raster()'s numbers
	return raster(parts, {name: {k: q * (coarse / size) for k, q in rows.items()} for name, rows in corners.items()}, names, coarse)[2]


def seen(sky, parts, rows):
	# What gives the share of the sky (slivers.Sky) the faces of an island see, by rays: rows as layout() gives a sheet's
	def measured(island):
		shares, areas = [], []
		for name, faces in rows.items():
			part = parts[name]
			for k in faces:
				if part.islands[k] == island and not part.copies[k]:
					assert len(sky.first[name]) == len(part.faces) + 1, name      # its mesh has the part's own faces
					q = np.array([part.vertices[i] for i in part.faces[k]], float)
					shares.append(sky.at(name, k).mean())
					areas.append(np.linalg.norm(np.cross(q - q[0], np.roll(q, -1, 0) - q[0]).sum(0)) + 1e-12)
		return np.average(shares, weights=areas)
	return measured


def finer(image, owner, rows, columns, laid, size, islands, measured):
	# A coarser square bake read at a finer image's texels, each between those of its own island (laid) alone, or from the
	# nearest of them. An island left no more than slivers, none across the middle of a coarse texel, has none: it
	# takes what measured(island) gives
	n = image.shape[0]
	y, x = (np.clip((q + 0.5) * n / size - 0.5, 0, n - 1.001) for q in (rows, columns))
	i, j = y.astype(np.int32), x.astype(np.int32)
	f, g = (y - i).astype(np.float32), (x - j).astype(np.float32)
	owner = np.where(image >= 0, owner, -1)
	total, weight = np.zeros(len(y), np.float32), np.zeros(len(y), np.float32)
	for a, b, share in ((0, 0, (1 - f) * (1 - g)), (0, 1, (1 - f) * g), (1, 0, f * (1 - g)), (1, 1, f * g)):
		own = np.where(owner[i + a, j + b] == laid, share, 0)
		total += own * image[i + a, j + b]
		weight += own
	out, bare = total / np.maximum(weight, 1e-6), np.flatnonzero(weight < 1e-3)
	i, j = np.round(y).astype(np.int32), np.round(x).astype(np.int32)
	for a, b in sorted(((a, b) for a in range(-4, 5) for b in range(-4, 5)), key=lambda s: (s[0] ** 2 + s[1] ** 2, s)):
		r, c = i[bare] + a, j[bare] + b
		own = (r >= 0) & (r < n) & (c >= 0) & (c < n)
		own[own] = owner[r[own], c[own]] == laid[bare[own]]
		out[bare[own]] = image[r[own], c[own]]
		bare = bare[~own]
	none = []
	for some in np.unique(laid[bare]):      # a few on an island whose own texels lie further off
		r, c = np.nonzero(owner == some)
		if not len(r):
			none.append(some)
			continue
		for k in bare[laid[bare] == some]:
			nearest = ((y[k] - r) ** 2 + (x[k] - c) ** 2).argmin()
			out[k] = image[r[nearest], c[nearest]]
	if none:
		print(f"{len(none)} islands of slivers measured by rays: {[islands[i] for i in none[:12]]}")
		if len(none) > max(len(np.unique(laid)) / 50, 3):
			raise ValueError("too many islands the bake never shaded")
		for some in none:
			own = bare[laid[bare] == some]
			out[own] = measured(islands[some])
	return out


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
