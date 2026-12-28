# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which of a jet's triangles are ever seen (unseen.py runs it): over each group of poses, those whose front the sky reaches past the rest,
# and those the pilot's eye meets with the cockpit gone.
#
# usage: blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P skies.py -- IN.npz OUT.npz
# IN: places/<group>/<pose> (T, 3, 3) and there/<group>/<pose> (T,) for each pose; clear (T,) what is seen through; cabin (T,) what the seat does not
# draw; heads (H, 3) where the eye may be; samples. OUT: by group (T,) whether each is seen.
import math
import os
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

BLOCK = 4        # texels a side of the square each triangle fills half of
source, target = sys.argv[sys.argv.index("--") + 1 :][:2]
given = dict(np.load(source))
poses = [k[7:] for k in given if k.startswith("places/")]
total = len(given["clear"])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.temporary_directory = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(target)))
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = int(given["samples"])
scene.cycles.seed = 0
scene.world = bpy.data.worlds.new("world")
scene.world.light_settings.distance = 1e4
wide = math.ceil(math.sqrt(total))
size = wide * BLOCK
image = bpy.data.images.new("sky", size, size, alpha=False, float_buffer=True)
image.colorspace_settings.name = "Non-Color"
material = bpy.data.materials.new("sky")
material.use_nodes = True
texture = material.node_tree.nodes.new("ShaderNodeTexImage")
texture.image = image
material.node_tree.nodes.active = texture
x, y = (np.arange(total) % wide) * BLOCK, (np.arange(total) // wide) * BLOCK
square = np.stack([np.stack([x, y], -1), np.stack([x + BLOCK, y], -1), np.stack([x, y + BLOCK], -1)], 1).astype(np.float32) / size


def sky(places, there):
	# The most of the sky any texel of each triangle sees
	mine = np.flatnonzero(there)
	n = len(mine)
	mesh = bpy.data.meshes.new("jet")
	mesh.vertices.add(3 * n)
	mesh.loops.add(3 * n)
	mesh.polygons.add(n)
	mesh.vertices.foreach_set("co", places[mine].reshape(-1))
	mesh.loops.foreach_set("vertex_index", np.arange(3 * n, dtype=np.int32))
	mesh.polygons.foreach_set("loop_start", np.arange(0, 3 * n, 3, dtype=np.int32))
	mesh.uv_layers.new(name="square").data.foreach_set("uv", square[mine].reshape(-1))
	mesh.materials.append(material)
	mesh.update(calc_edges=True)
	thing = bpy.data.objects.new("jet", mesh)
	scene.collection.objects.link(thing)
	bpy.context.view_layer.objects.active = thing
	thing.select_set(True)
	bpy.ops.object.bake(type="AO", margin=0, use_clear=True)
	texels = np.empty(size * size * 4, np.float32)
	image.pixels.foreach_get(texels)
	bpy.data.objects.remove(thing)
	bpy.data.meshes.remove(mesh)
	most = texels.reshape(size, size, 4)[..., 0].reshape(wide, BLOCK, wide, BLOCK).max((1, 3)).reshape(-1)[:total]
	return there & (most > 0)


def met(places, there, found):
	# What a line from the eye meets first, of what is not found yet
	mine = np.flatnonzero(there & ~given["cabin"])
	t = places[mine].astype(float)
	tree = BVHTree.FromPolygons([tuple(v) for v in t.reshape(-1, 3).tolist()], [(i, i + 1, i + 2) for i in range(0, 3 * len(t), 3)])
	normal, middle = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), t.mean(1)
	for head in given["heads"]:
		start = Vector(head.tolist())
		for i in np.flatnonzero((((head - middle) * normal).sum(1) > 0) & ~found[mine]).tolist():
			way = Vector(middle[i].tolist()) - start
			far = way.length
			place, _, face, off = tree.ray_cast(start, way / far, far * 1.001)
			if place is None or face == i or off > far - 0.002:
				found[mine[i]] = True


found = {}
for pose in poses:
	places, there = given[f"places/{pose}"], given[f"there/{pose}"] & ~given["clear"]
	group = found.setdefault(pose.split("/")[0], np.zeros(total, bool))
	group |= sky(places, there)
	met(places, there, group)
np.savez(target, **found)
