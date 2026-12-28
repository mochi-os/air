# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Pictures of a built model, for looking at it: lit by a sun and a pale sky,
# from places given round it, its joints posed by their drives.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P render.py -- MODEL.glb MODEL.json OUTDIR VIEW [VIEW ...] [--pose drive=value,...] [--width W] [--samples N]
#   VIEW: name:azimuth,elevation,distance,x,y,z[,lens]  degrees from ahead round to starboard, and up; metres; the place looked at, engine axes
import json, math, sys

import bpy
from mathutils import Quaternion, Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :]


def option(name, default):
	if name in ARGS:
		i = ARGS.index(name)
		value = ARGS[i + 1]
		del ARGS[i : i + 2]
		return value
	return default


def blender(v):
	return Vector((v[0], -v[2], v[1]))


def read(keys, value):
	if value <= keys[0][0]:
		return keys[0][1]
	for (a, p), (b, q) in zip(keys, keys[1:]):
		if value <= b:
			return p + (q - p) * (value - a) / (b - a)
	return keys[-1][1]


def turned():
	"""Leave out the faces turned away, as the game does: a lining drawn from behind shows through the skin it lies on."""
	for material in bpy.data.materials:
		if not material.use_nodes or not material.use_backface_culling:
			continue
		nodes, links = material.node_tree.nodes, material.node_tree.links
		out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
		if out is None or not out.inputs["Surface"].links:
			continue
		face, path, near, either, mix, clear = (nodes.new(k) for k in ("ShaderNodeNewGeometry", "ShaderNodeLightPath", "ShaderNodeMath", "ShaderNodeMath", "ShaderNodeMixShader", "ShaderNodeBsdfTransparent"))
		near.operation, near.inputs[1].default_value = "LESS_THAN", 0.001   # nor shade from closer than a millimetre, which the game's shadows pass over: a lining lies that close on its skin
		either.operation = "MAXIMUM"
		links.new(path.outputs["Ray Length"], near.inputs[0])
		links.new(face.outputs["Backfacing"], either.inputs[0])
		links.new(near.outputs[0], either.inputs[1])
		links.new(either.outputs[0], mix.inputs[0])
		links.new(out.inputs["Surface"].links[0].from_socket, mix.inputs[1])
		links.new(clear.outputs[0], mix.inputs[2])
		links.new(mix.outputs[0], out.inputs["Surface"])


def main():
	pose = dict(p.split("=") for p in option("--pose", "").split(",") if p)
	width, samples = int(option("--width", 1200)), int(option("--samples", 24))
	model, points, folder, views = ARGS[0], ARGS[1], ARGS[2], ARGS[3:]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	bpy.ops.import_scene.gltf(filepath=model)
	for name, joint in json.load(open(points))["joints"].items():
		value = pose.get(joint.get("drive"))
		thing = bpy.data.objects.get(name)
		if thing is not None and joint["motion"] == "show":
			thing.hide_render = read(joint["keys"], float(value or 0)) <= 0.5
		if thing is not None and thing.type == "MESH" and thing.data.shape_keys:
			for key, morph in joint.get("morphs", {}).items():
				if morph["drive"] in pose and key in thing.data.shape_keys.key_blocks:
					block = thing.data.shape_keys.key_blocks[key]
					block.slider_min, block.slider_max = -10, 10
					block.value = read(morph["keys"], float(pose[morph["drive"]]))
		if value is None or thing is None or "axis" not in joint:
			continue
		out, axis = read(joint["keys"], float(value)), blender(joint["axis"])
		if joint["motion"] == "rotate":
			thing.rotation_mode = "QUATERNION"
			thing.rotation_quaternion = Quaternion(axis, out)
		elif joint["motion"] == "slide":
			thing.location = thing.location + axis * out
		elif joint["motion"] == "scale":
			thing.scale = [rest * (1 + (out - 1) * abs(v)) for rest, v in zip(thing.scale, blender(joint["axis"]))]   # over its own scale at rest, as the game does
	turned()
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "CPU", samples, True
	scene.render.threads_mode, scene.render.threads = "FIXED", 4
	scene.view_settings.view_transform = "Standard"
	world = scene.world = bpy.data.worlds.new("sky")
	world.use_nodes = True
	world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.55, 0.72, 1)
	world.node_tree.nodes["Background"].inputs[1].default_value = 0.75
	sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
	sun.data.energy, sun.data.angle = 3.2, 0.01
	sun.rotation_euler = Vector((-0.45, 0.5, -0.85)).to_track_quat("-Z", "Y").to_euler()
	scene.collection.objects.link(sun)
	camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
	scene.collection.objects.link(camera)
	scene.camera = camera
	for view in views:
		name, numbers = view.split(":")
		azimuth, elevation, distance, x, y, z, *lens = map(float, numbers.split(","))
		a, e = math.radians(azimuth), math.radians(elevation)
		target = blender((x, y, z))
		camera.location = target + distance * blender((math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)))
		camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
		camera.data.lens = lens[0] if lens else 85
		camera.data.clip_end = 1000
		scene.render.resolution_x, scene.render.resolution_y = width, width * 5 // 8
		scene.render.image_settings.file_format = "JPEG"
		scene.render.filepath = f"{folder}/{name}.jpg"
		bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
	main()
