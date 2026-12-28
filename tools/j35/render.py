# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Pictures of a built model, for looking at it: lit by a sun and a pale sky,
# from places given round it, its joints posed by their drives.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P render.py -- MODEL.glb MODEL.json OUTDIR VIEW [VIEW ...] [--pose drive=value,...] [--clean 1] [--load station=kind,... --rounds FOLDER] [--width W] [--samples N]
#   --clean 1: without what only a load hangs outside
#   --load: the round each station carries, as its kind's model in FOLDER (kind.glb and kind.json), on the parts that hold it and with no others
#   VIEW: name:azimuth,elevation,distance,x,y,z[,lens]  degrees from ahead round to starboard, and up; metres; the place looked at, engine axes
import json, math, sys

import bpy
from mathutils import Matrix, Quaternion, Vector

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


def hang(told, load, folder):
	# Each round laid by its own mount on its seat, riding with the node beside it, as web/src/game/hang.ts does
	for name in told["points"]["stores"]:
		bpy.data.objects[name].hide_render = True
	for station, kind in load.items():
		point = told["points"]["hardpoints"][station]
		node, seat = next((n, s) for n, s in point["rounds"].items() if s["kind"] == kind)
		for name in point["parts"]:
			bpy.data.objects[name].hide_render = not name.startswith("pylon_") and name != node.removesuffix("_" + kind)
		before = set(bpy.data.objects)
		bpy.ops.import_scene.gltf(filepath=f"{folder}/{kind}.glb")
		forward, up = blender(seat["forward"]).normalized(), blender(seat["up"]).normalized()
		turn = Matrix((forward, up.cross(forward), up)).transposed()
		mount = blender(json.load(open(f"{folder}/{kind}.json"))["points"]["mount"])
		place = Matrix.Translation(blender(seat["mount"]) - turn @ mount) @ turn.to_4x4()
		bpy.context.view_layer.update()
		beside = bpy.data.objects[node]
		for thing in set(bpy.data.objects) - before:
			if thing.parent is None:
				thing.matrix_world = place @ thing.matrix_world
				thing.parent, thing.matrix_parent_inverse = beside, beside.matrix_world.inverted()


def main():
	pose = dict(p.split("=") for p in option("--pose", "").split(",") if p)
	width, samples = int(option("--width", 1200)), int(option("--samples", 24))
	clean, load, rounds = int(option("--clean", 0)), dict(p.split("=") for p in option("--load", "").split(",") if p), option("--rounds", "")
	model, points, folder, views = ARGS[0], ARGS[1], ARGS[2], ARGS[3:]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	bpy.ops.import_scene.gltf(filepath=model)
	told = json.load(open(points))
	for name in told["points"]["stores"] if clean else ():
		bpy.data.objects[name].hide_render = True
	if load:
		hang(told, load, rounds)
	for name, joint in told["joints"].items():
		value = pose.get(joint.get("drive"))
		thing = bpy.data.objects.get(name)
		if thing is not None and joint["motion"] == "show" and not (load and joint["drive"] == "stores"):
			thing.hide_render = read(joint["keys"], float(value or 0)) <= 0.5
		for key, morph in joint.get("morphs", {}).items():
			if thing is not None and morph["drive"] in pose:
				thing.data.shape_keys.key_blocks[key].value = read(morph["keys"], float(pose[morph["drive"]]))
		if value is None or thing is None or "axis" not in joint:
			continue
		if joint["motion"] == "bend":
			turn, far = (read([[k[0], k[i]] for k in joint["keys"]], float(value)) for i in (1, 2))
			thing.rotation_mode = "QUATERNION"
			thing.rotation_quaternion = Quaternion(blender(joint["axis"]), turn)
			thing.location = thing.location + blender(joint["direction"]) * far
			continue
		out, axis = read(joint["keys"], float(value)), blender(joint["axis"])
		if joint["motion"] == "rotate":
			thing.rotation_mode = "QUATERNION"
			thing.rotation_quaternion = Quaternion(axis, out)
		elif joint["motion"] == "slide":
			thing.location = thing.location + axis * out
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
