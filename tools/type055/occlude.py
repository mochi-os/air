# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ship's ambient occlusion: how much of the sky each texel of her sheets
# sees past the rest of her (build.py runs it).
#
# usage: blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P occlude.py -- IN.npz OUT.npz
# IN: places (T, 3, 3) in the ship's axes, normals the same, uv (T, 3, 2) down
# from the top, sheet (T,) the sheet's number or -1, moving (T,) whether it is on a
# door or a lid, sizes (one a sheet), reach (metres), samples.
# Each sheet is traced a tile of TILE texels at a time: the bake holds some 230
# bytes for every texel of its images, whole sheets several GB.
# OUT: s0, s1, ... (size, size) 8 bit, rows from the top: the doors and lids as
# they lie shut, everything else as it is with them off, so that a bay is not black when it opens.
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
TILE = int(given["tile"]) if "tile" in given else 2048

slots = []
for k in range(2):   # the tile's, and a scrap for every face not on it
	material = bpy.data.materials.new(f"m{k}")
	material.use_nodes = True
	node = material.node_tree.nodes.new("ShaderNodeTexImage")
	node.image = bpy.data.images.new(f"scrap{k}", 8, 8, alpha=False, float_buffer=False)
	material.node_tree.nodes.active = node
	slots.append((material, node))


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
	for material, _ in slots:
		mesh.materials.append(material)
	mesh.polygons.foreach_set("use_smooth", np.ones(count, bool))
	mesh.uv_layers.new(name="atlas")
	mesh.update()
	mesh.normals_split_custom_set(turn(given["normals"][mine]).reshape(-1, 3).tolist())
	thing = bpy.data.objects.new(name, mesh)
	scene.collection.objects.link(thing)
	return thing


turned = given["uv"].astype(np.float64)
turned[..., 1] = 1 - turned[..., 1]
things = [(made("moving", given["moving"]), given["moving"]), (made("fixed", ~given["moving"]), ~given["moving"])]


def bake(thing, mine, sheet, size, tile, x, y, clear):
	# The faces of a thing that reach into one tile of a sheet, its lower left corner at texel (x, y)
	flat = (turned[mine] * size - (x, y)) / tile
	on = (given["sheet"][mine] == sheet) & (flat.max(1) > 0).all(1) & (flat.min(1) < 1).all(1)
	if not on.any():
		return False
	flat[~on] = 0
	thing.data.polygons.foreach_set("material_index", np.where(on, 0, 1).astype(np.int32))
	thing.data.uv_layers["atlas"].data.foreach_set("uv", flat.astype(np.float32).ravel())
	thing.data.update()
	bpy.ops.object.select_all(action="DESELECT")
	thing.select_set(True)
	bpy.context.view_layer.objects.active = thing
	bpy.ops.object.bake(type="AO", use_clear=clear, margin=0)
	return True


out = {}
for k, size in enumerate(sizes):
	tile, sheet = min(size, TILE), np.zeros((size, size), np.uint8)
	for y in range(0, size, tile):
		for x in range(0, size, tile):
			image = bpy.data.images.new("tile", tile, tile, alpha=False, float_buffer=False)
			image.colorspace_settings.name = "Non-Color"
			slots[0][1].image = image
			clear = True
			for thing, mine in things:
				# the doors and lids as they lie, then the rest with them off
				things[0][0].hide_render = thing is not things[0][0]
				clear = not bake(thing, mine, k, size, tile, x, y, clear) and clear
			pixels = np.empty(tile * tile * 4, np.float32)
			image.pixels.foreach_get(pixels)
			sheet[y : y + tile, x : x + tile] = pixels.reshape(tile, tile, 4)[..., 0] * 255 + 0.5
			bpy.data.images.remove(image)
	out[f"s{k}"] = sheet[::-1]
np.savez_compressed(target, **out)
