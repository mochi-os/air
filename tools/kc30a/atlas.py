# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays a built part's islands out on one atlas and writes the model
# (drogue.py). An island is laid flat in metres by the builder; copies of one
# shape share it, so 32 ribs cost one rib's texels.
import math
from pathlib import Path

import bpy
import numpy as np


# A turn about no axis of the model, for the noise's grid
TURN = np.array([[0.36, 0.48, -0.8], [-0.8, 0.6, 0.0], [0.48, 0.64, 0.6]])


def pack(boxes, gap):
	# {name: (width, height)} in metres laid on shelves in the unit square:
	# {name: (scale, turned, u, v)}, the largest scale that fits
	order = sorted(boxes, key=lambda n: (-min(boxes[n]), -max(boxes[n]), n))

	def laid(scale):
		out, u, v, shelf = {}, gap, gap, 0.0
		for name in order:
			w, h = max(boxes[name]) * scale, min(boxes[name]) * scale
			if w + 2 * gap > 1:
				return None
			if u + w + gap > 1:
				u, v, shelf = gap, v + shelf + gap, 0.0
			if v + h + gap > 1:
				return None
			out[name] = (scale, boxes[name][1] > boxes[name][0], u, v)
			u, shelf = u + w + gap, max(shelf, h)
		return out

	low, high = 0.0, 100.0
	for _ in range(40):
		middle = (low + high) / 2
		low, high = (middle, high) if laid(middle) else (low, middle)
	return laid(low)


def layout(parts, size):
	# Each part's faces' corners on the atlas: {part: [[(u, v), ...] a face]}
	low, high = {}, {}
	for part in parts.values():
		for flat, island in zip(part.flat, part.islands):
			a, b = np.min(flat, 0), np.max(flat, 0)
			low[island] = np.minimum(low.get(island, a), a)
			high[island] = np.maximum(high.get(island, b), b)
	spots = pack({n: tuple(np.maximum(high[n] - low[n], 1e-4)) for n in low}, 4 / size)
	out = {}
	for name, part in parts.items():
		rows = []
		for flat, island in zip(part.flat, part.islands):
			scale, turned, u, v = spots[island]
			q = (np.array(flat) - low[island]) * scale
			if turned:
				q = np.stack([q[:, 1], np.ptp([low[island][0], high[island][0]]) * scale - q[:, 0]], -1)
			rows.append(q + [u, v])
		out[name] = rows
	return out, next(iter(spots.values()))[0]


def raster(parts, corners, size):
	# What each texel shows, from the islands' own faces (copies share them):
	# its place on the model (metres, Blender's axes), its finish's index, and
	# whether a face covers it. Rows run up from the atlas's bottom
	names = sorted({f for p in parts.values() for f in p.finishes})
	where = np.zeros((size, size, 3))
	finish = np.full((size, size), -1, int)
	for key, part in parts.items():
		vertices = np.array(part.vertices)
		for face, name, uv, copy in zip(part.faces, part.finishes, corners[key], part.copies):
			if copy:
				continue
			q, v = np.asarray(uv) * size - 0.5, vertices[face]
			for k in range(1, len(face) - 1):
				a, b, c = q[0], q[k], q[k + 1]
				area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
				if abs(area) < 1e-9:
					continue
				low, high = np.floor(np.min([a, b, c], 0)).astype(int), np.ceil(np.max([a, b, c], 0)).astype(int) + 1
				low, high = np.maximum(low, 0), np.minimum(high, size)
				x, y = np.meshgrid(np.arange(low[0], high[0]), np.arange(low[1], high[1]))
				wb = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
				wc = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
				# half a texel past each edge, so an edge's own texels are covered
				reach = 0.75 / abs(area) * max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b))
				inside = (wb > -reach) & (wc > -reach) & (wb + wc < 1 + reach)
				exact = (wb >= 0) & (wc >= 0) & (wb + wc <= 1)
				rows, columns = y[inside], x[inside]
				keep = exact[inside] | (finish[rows, columns] < 0)
				rows, columns = rows[keep], columns[keep]
				b_, c_ = wb[inside][keep][:, None], wc[inside][keep][:, None]
				where[rows, columns] = v[0] * (1 - b_ - c_) + v[k] * b_ + v[k + 1] * c_
				finish[rows, columns] = names.index(name)
	return where, finish, names


def spread(image, covered, steps=8):
	# Each uncovered texel beside an island takes its neighbours' mean, `steps`
	# texels out, so the smaller mip levels bleed no other colour in
	image, covered = image.copy(), covered.copy()
	for _ in range(steps):
		total, count = np.zeros_like(image), np.zeros(covered.shape)
		for axis, move in ((0, 1), (0, -1), (1, 1), (1, -1)):
			seen = np.roll(covered, move, axis)
			total += np.roll(image, move, axis) * seen[..., None]
			count += seen
		new = ~covered & (count > 0)
		image[new] = total[new] / count[new][:, None]
		covered |= new
	image[~covered] = image[covered].mean(0)
	return image


def noise(points, scale, seed):
	# Smooth noise in space, 0..1 with its middle at a half, `scale` metres a
	# cell: three octaves of value noise, each on axes turned from the last, so
	# no patch shows the grid's own directions
	p = np.asarray(points) @ TURN + seed * 17.31 * scale
	out = np.zeros(p.shape[:-1])
	for octave in range(3):
		q = p / scale * 2**octave + octave * 5.7
		i = np.floor(q).astype(np.int64)
		f = q - i
		f = f * f * (3 - 2 * f)
		for corner in range(8):
			o = np.array([corner & 1, corner >> 1 & 1, corner >> 2 & 1])
			h = (i + o) @ np.array([73856093, 19349663, 83492791]) + (seed * 7 + octave) * 2654435761
			h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
			h = (h ^ (h >> 16)) & 0xFFFFFFFF
			out += h / 0xFFFFFFFF * np.prod(np.where(o, f, 1 - f), -1) * 0.5**octave / 1.75
		p = p @ TURN
	return out


def encoded(c):
	c = np.clip(c, 0, 1)
	return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def occlusion(objects, copies, size, reach):
	# Cycles' ambient occlusion over the atlas, the copies' faces moved off it
	# while it bakes
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = 48
	scene.world = scene.world or bpy.data.worlds.new("world")
	scene.world.light_settings.distance = reach
	image = bpy.data.images.new("occlusion", size, size, alpha=False, float_buffer=True)
	image.colorspace_settings.name = "Non-Color"
	targets = []
	for m in {slot.material for o in objects for slot in o.material_slots}:
		target = m.node_tree.nodes.new("ShaderNodeTexImage")
		target.image = image
		m.node_tree.nodes.active = target
		targets.append((m, target))

	def move(by):
		for o in objects:
			uv = o.data.uv_layers.active.data
			for polygon, copy in zip(o.data.polygons, copies[o.name]):
				if copy:
					for loop in polygon.loop_indices:
						uv[loop].uv = (uv[loop].uv[0] + by, uv[loop].uv[1])

	move(2)
	bpy.ops.object.select_all(action="DESELECT")
	for o in objects:
		o.select_set(True)
	bpy.context.view_layer.objects.active = objects[0]
	bpy.ops.object.bake(type="AO", use_clear=True, margin=8)
	move(-2)
	pixels = np.empty(size * size * 4, np.float32)
	image.pixels.foreach_get(pixels)
	for m, target in targets:
		m.node_tree.nodes.remove(target)
	bpy.data.images.remove(image)
	return pixels.reshape(size, size, 4)[..., 0].astype(float)


def export(parts, hinges, colours, material, path, draft, paint, size=2048, reach=0.25, normals={}):
	# Writes the parts as one GLB: a draft in flat colours a finish, else under
	# their materials' names, wearing the atlas `paint` lays (paint(where,
	# finish, names) gives linear colour, and roughness and metalness), and the
	# sky each texel sees beside its shine. normals: {part: each corner's} for
	# those already cut into triangles and shaded (thin.py)
	import sheets
	import tempfile
	corners, scale = layout(parts, size)
	print(f"atlas: {1000 / scale / size:.2f} mm a texel at {size}")
	made, objects = {}, []
	for name, part in parts.items():
		hinge = np.asarray(hinges.get(name, np.zeros(3)), float)
		mesh = bpy.data.meshes.new(name)
		mesh.from_pydata((np.array(part.vertices) - hinge).tolist(), [], part.faces)
		wears = part.finishes if draft else [material[f] for f in part.finishes]
		names = sorted(set(wears))
		for n in names:
			if n not in made:
				m = made[n] = bpy.data.materials.new(n)
				m.use_nodes = True
				shader = m.node_tree.nodes["Principled BSDF"]
				shader.inputs["Base Color"].default_value = (*colours[n], 1) if draft else (0.5, 0.5, 0.5, 1)
				shader.inputs["Roughness"].default_value = 0.75
				m.use_backface_culling = (material[n] if draft else n) != "canopy"
			mesh.materials.append(made[n])
		uv = mesh.uv_layers.new(name="atlas")
		for polygon, row, wear, smooth in zip(mesh.polygons, corners[name], wears, part.smooth):
			polygon.material_index = names.index(wear)
			polygon.use_smooth = smooth
			for loop, at in zip(polygon.loop_indices, row):
				uv.data[loop].uv = at
		if mesh.validate(verbose=True):
			raise RuntimeError(f"{name}: the mesh had faces Blender finds invalid")
		if name in normals:
			import thin
			thin.shade(mesh, name, normals[name])
		else:
			mesh.set_sharp_from_angle(angle=math.radians(32))
		thing = bpy.data.objects.new(name, mesh)
		thing.location = hinge
		bpy.context.scene.collection.objects.link(thing)
		objects.append(thing)
		print(f"{name}: {sum(len(f) - 2 for f in part.faces)} triangles")
	if not draft:
		where, finish, names = raster(parts, corners, size)
		shade = occlusion(objects, {n: p.copies for n, p in parts.items()}, size, reach)
		covered, place = finish >= 0, Path(tempfile.mkdtemp())
		colour, surface = paint(where, finish, names)
		packed = np.concatenate([np.clip(shade, 0, 1)[..., None], surface], -1)
		images = [sheets.picture((v * 255 + 0.5).astype(np.uint8), place / f"{Path(path).stem}{end}.jpg", quality)
			for v, end, quality in ((encoded(spread(colour, covered)), "", 92), (spread(packed, covered), "_surface", 90))]
		for m in made.values():
			sheets.wear(m, *images)
	bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, use_selection=False, export_apply=False, export_animations=False, export_extras=False)
