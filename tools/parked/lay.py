# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays islands cut from several sheets out again on one, each at the size its faces have on the model (build.py runs it).
#
# usage: blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P lay.py -- IN.npz OUT.npy
# IN: corner (T, 3) the number of the place each triangle's corner stands at, a face lying back to back with another having places of its
# own; places (N, 3) metres; uv (T, 3, 2) where it lies now, each sheet's squarely and apart from the next; gap, the share of the
# sheet left between two islands.
# OUT: uv (T, 3, 2), 0 to 1 both ways.
import sys

import bpy
import numpy as np

source, target = sys.argv[sys.argv.index("--") + 1 :][:2]
given = np.load(source)
corner, places, uv = given["corner"], given["places"], given["uv"]
bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("all")
mesh.vertices.add(len(places))
mesh.loops.add(corner.size)
mesh.polygons.add(len(corner))
mesh.vertices.foreach_set("co", places.astype(np.float32).ravel())
mesh.loops.foreach_set("vertex_index", corner.astype(np.int32).ravel())
mesh.polygons.foreach_set("loop_start", np.arange(0, corner.size, 3, dtype=np.int32))
layer = mesh.uv_layers.new(name="sheet")
layer.data.foreach_set("uv", uv.astype(np.float32).ravel())
mesh.update(calc_edges=True)
thing = bpy.data.objects.new("all", mesh)
bpy.context.scene.collection.objects.link(thing)
bpy.context.view_layer.objects.active = thing
thing.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_mode(type="FACE")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.average_islands_scale()
bpy.ops.uv.pack_islands(rotate=True, rotate_method="ANY", scale=True, margin_method="FRACTION", margin=float(given["gap"]), shape_method="CONCAVE")
bpy.ops.object.mode_set(mode="OBJECT")
out = np.zeros(corner.size * 2, np.float32)
mesh.uv_layers["sheet"].data.foreach_get("uv", out)
if len(mesh.polygons) != len(corner):
	raise SystemExit("Blender dropped some faces")
np.save(target, out.reshape(-1, 3, 2))
