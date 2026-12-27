# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Pictures of the built cockpit from the pilot's eye, lit by the sky (the lettering is the game's own, so not here).
#
#   blender -b --factory-startup --python-exit-code 1 -P interior_render.py -- MODEL.glb POINTS.json OUTDIR NAME:right,down,across[,aft,out,up]... [--width W] [--samples N] [--around EXTERIOR.glb]
#
# --around puts the airframe round it, less its own plain cockpit and its glass, as the game draws it: what the detailed
# cockpit leaves out because nobody in the seat can see it still has to be dark behind
import json, math, sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

arguments, options, around = sys.argv[sys.argv.index("--") + 1 :], {"--width": 1400, "--samples": 48}, None
if "--around" in arguments:
	around = arguments.pop(arguments.index("--around") + 1)
	arguments.remove("--around")
for name in options:
	if name in arguments:
		options[name] = int(arguments.pop(arguments.index(name) + 1))
		arguments.remove(name)
model, points, folder, *views = arguments
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=model)
if around:
	own = set(bpy.data.objects)
	bpy.ops.import_scene.gltf(filepath=around)
	for thing in [o for o in bpy.data.objects if o not in own and o.type == "MESH"]:
		if thing.name.split(".")[0] in ("cockpit", "cockpit_combiner", "pilot"):
			bpy.data.objects.remove(thing)
			continue
		glass = {i for i, slot in enumerate(thing.material_slots) if slot.material and slot.material.name.split(".")[0] == "glass"}
		if glass:
			cut = bmesh.new()
			cut.from_mesh(thing.data)
			bmesh.ops.delete(cut, geom=[f for f in cut.faces if f.material_index in glass], context="FACES")
			cut.to_mesh(thing.data)
			cut.free()
eye = json.loads(Path(points).read_text())["cockpit"]["eye"]
scene = bpy.context.scene
scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", options["--samples"]
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = options["--width"], options["--width"] * 5 // 8
scene.view_settings.view_transform = "Standard"
scene.view_settings.exposure = 1.2      # an eye used to the cockpit's shade
scene.render.image_settings.file_format, scene.render.image_settings.quality = "JPEG", 91
world = scene.world = bpy.data.worlds.new("sky")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.56, 0.80, 1)
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.angle = 2.6, 0.01
sun.rotation_euler = (math.radians(38), math.radians(-28), 0)
camera = bpy.data.objects.new("eye", bpy.data.cameras.new("eye"))
camera.data.clip_start = 0.02
for thing in (sun, camera):
	scene.collection.objects.link(thing)
scene.camera = camera
for view in views:
	name, numbers = view.split(":")
	right, down, across, *at = (float(v) for v in numbers.split(","))
	place = Vector(((12400 - at[0]) / 1000, -at[1] / 1000, at[2] / 1000)) if at else Vector((eye[0], -eye[2], eye[1]))
	a, b = math.radians(right), math.radians(down)
	way = Vector((math.cos(a) * math.cos(b), -math.sin(a) * math.cos(b), -math.sin(b)))
	side = Vector((-math.sin(a), -math.cos(a), 0))
	up = side.cross(way)
	camera.matrix_world = Matrix.Translation(place) @ Matrix((side, up, -way)).transposed().to_4x4()
	camera.data.angle = math.radians(across)
	scene.render.filepath = str(Path(folder) / f"{name}.jpg")
	bpy.ops.render.render(write_still=True)
	print(f"{name}: drawn", flush=True)
