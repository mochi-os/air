# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A model's ambient occlusion: how much of the sky each texel of its sheets sees
# past the rest of it (sheets.py runs it). First written for the Type 055.
#
# usage: blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P occlude.py -- IN.npz OUT.npz
# IN: places (T, 3, 3) with x forward, y up and z to starboard, normals the same, uv (T, 3, 2) down
# from the top, sheet (T,) the sheet's number or -1, moving (T,) whether it is on a
# part that moves, sizes (across and down, a sheet), reach (metres), samples.
# OUT: s0, s1, ... (down, across) 8 bit, rows from the top: the moving parts as they
# rest, everything else as it is with them off, so that what one uncovers is not black.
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

images, slots = [], []
for k, (wide, high) in enumerate(sizes + [[8, 8]]):   # the last a scrap for the plain paints
	image = bpy.data.images.new(f"s{k}", wide, high, alpha=False, float_buffer=False)
	image.colorspace_settings.name = "Non-Color"
	material = bpy.data.materials.new(f"s{k}")
	material.use_nodes = True
	node = material.node_tree.nodes.new("ShaderNodeTexImage")
	node.image = image
	material.node_tree.nodes.active = node
	images.append(image)
	slots.append(material)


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
	mesh.update()
	mesh.normals_split_custom_set(turn(given["normals"][mine]).reshape(-1, 3).tolist())
	thing = bpy.data.objects.new(name, mesh)
	scene.collection.objects.link(thing)
	return thing


fixed, moving = made("fixed", ~given["moving"]), made("moving", given["moving"])


def bake(thing, clear):
	bpy.ops.object.select_all(action="DESELECT")
	thing.select_set(True)
	bpy.context.view_layer.objects.active = thing
	bpy.ops.object.bake(type="AO", use_clear=clear, margin=0)


for thing, clear in ((moving, True), (fixed, False)):
	if len(thing.data.polygons):
		bake(thing, clear)
	moving.hide_render = True
out = {}
for k, (wide, high) in enumerate(sizes):
	pixels = np.empty(wide * high * 4, np.float32)
	images[k].pixels.foreach_get(pixels)
	out[f"s{k}"] = (pixels.reshape(high, wide, 4)[::-1, :, 0] * 255 + 0.5).astype(np.uint8)
np.savez_compressed(target, **out)
