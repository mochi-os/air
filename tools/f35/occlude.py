# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's ambient occlusion: how much of the sky each texel of its sheets sees past the rest of it (shade.py runs it).
# As ../occlude.py, but a band of rows at a time, after ../defender/occlude.py: Cycles holds about 190 bytes a texel
# while it bakes, 12.7 GB for the skin's whole sheet.
#
# usage: blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P occlude.py -- IN.npz OUT.npz
# IN: places (T, 3, 3) with x forward, y up and z to starboard, normals the same, uv (T, 3, 2) down from the top, sheet (T,)
# the sheet's number or -1, moving (T,) whether it is on a part that moves, sizes (across and down, a sheet), reach
# (metres), samples, band (texels baked at a time).
# OUT: s0, s1, ... (down, across) 8 bit, rows from the top: the moving parts as they rest, everything else as it is with
# them off, so that what one uncovers is not black.
import os
import sys
import tempfile

import bpy
import numpy as np

source, target = sys.argv[sys.argv.index("--") + 1 :][:2]
given = dict(np.load(source))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.temporary_directory = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(target)))
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = int(given["samples"])
scene.cycles.seed = 0
scene.render.threads_mode = "FIXED"
scene.render.threads = 4
scene.world = bpy.data.worlds.new("world")
scene.world.light_settings.distance = float(given["reach"])
sizes = given["sizes"].tolist()


def picture(name, wide, high):
	image = bpy.data.images.new(name, wide, high, alpha=False, float_buffer=False)
	image.colorspace_settings.name = "Non-Color"
	return image


scrap = picture("scrap", 8, 8)   # what every paint but the sheet being baked goes to
targets, slots = [], []
for k in range(len(sizes) + 1):   # the last for the plain paints
	material = bpy.data.materials.new(f"s{k}")
	material.use_nodes = True
	node = material.node_tree.nodes.new("ShaderNodeTexImage")
	node.image = scrap
	material.node_tree.nodes.active = node
	targets.append(node)
	slots.append(material)


flats, sheets = {}, {}   # by object: its places on the sheets, rows from the bottom, and each face's sheet


def made(name, mine):
	# Blender's axes are x forward, y to port, z up
	turn = lambda p: np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1).astype(np.float32)
	count = int(mine.sum())
	mesh = bpy.data.meshes.new(name)
	mesh.vertices.add(count * 3)
	mesh.loops.add(count * 3)
	mesh.polygons.add(count)
	mesh.vertices.foreach_set("co", turn(given["places"][mine]).ravel())
	mesh.loops.foreach_set("vertex_index", np.arange(count * 3, dtype=np.int32))
	mesh.polygons.foreach_set("loop_start", np.arange(0, count * 3, 3, dtype=np.int32))
	for m in slots:
		mesh.materials.append(m)
	number = given["sheet"][mine]
	mesh.polygons.foreach_set("material_index", np.where(number < 0, len(sizes), number).astype(np.int32))
	mesh.polygons.foreach_set("use_smooth", np.ones(count, bool))
	uv = mesh.uv_layers.new(name="atlas")
	flat = given["uv"][mine].astype(np.float32).copy()
	flat[..., 1] = 1 - flat[..., 1]
	uv.data.foreach_set("uv", flat.ravel())
	flats[name], sheets[name] = flat, number
	mesh.update()
	mesh.normals_split_custom_set(turn(given["normals"][mine]).reshape(-1, 3).tolist())
	thing = bpy.data.objects.new(name, mesh)
	scene.collection.objects.link(thing)
	return thing


fixed, moving = made("fixed", ~given["moving"]), made("moving", given["moving"])


def bake(thing, k, low, rows, tall):
	# The rows from `low` of sheet k's picture, the object's places shifted onto them
	flat, mine = flats[thing.name], sheets[thing.name] == k
	high = flat[mine, :, 1] * tall
	if not mine.any() or high.max() < low or high.min() > low + rows:
		return
	flat = flat.copy()
	flat[mine, :, 1] = (high - low) / rows
	thing.data.uv_layers["atlas"].data.foreach_set("uv", flat.ravel())
	thing.data.update()
	bpy.ops.object.select_all(action="DESELECT")
	thing.select_set(True)
	bpy.context.view_layer.objects.active = thing
	bpy.ops.object.bake(type="AO", use_clear=False, margin=0)


out = {}
for k, (wide, tall) in enumerate(sizes):
	rows = min(int(given["band"]) // wide, tall)
	assert tall % rows == 0, "a sheet is a whole number of bands"
	out[f"s{k}"] = np.zeros((tall, wide), np.uint8)
	for low in range(0, tall, rows):
		image = targets[k].image = picture("band", wide, rows)
		moving.hide_render = False
		bake(moving, k, low, rows, tall)
		moving.hide_render = True
		bake(fixed, k, low, rows, tall)
		pixels = np.empty(wide * rows * 4, np.float32)
		image.pixels.foreach_get(pixels)
		out[f"s{k}"][tall - low - rows : tall - low] = (pixels.reshape(rows, wide, 4)[::-1, :, 0] * 255 + 0.5).astype(np.uint8)
		targets[k].image = scrap
		bpy.data.images.remove(image)
		print(f"sheet {k}, rows {low} to {low + rows} of {tall}", file=sys.stderr, flush=True)
np.savez_compressed(target, **out)
