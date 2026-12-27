# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Pictures of a built model, for looking at it: lit by a sun and a pale sky,
# from places given round it, its joints posed by their drives.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P render.py -- MODEL.glb MODEL.json OUTDIR VIEW [VIEW ...] [--pose drive=value,...] [--width W] [--samples N]
#   VIEW: name:azimuth,elevation,distance,x,y,z[,lens]  degrees from ahead round to starboard, and up; metres; the place looked at, engine axes
#         name=PHOTO[:left,top,right,bottom]  through a photo's own solved camera (photos.json), or the part of it in those pixels
import json, math, os, sys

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


def through(photo, box):
	# A photo's camera: (its matrix, lens and shifts for a 36 mm sensor, how tall its picture is to its width)
	here = os.path.dirname(os.path.abspath(__file__))
	solved = json.load(open(os.path.join(here, "photos.json")))
	seen = (solved["cameras"] | solved["close"])[photo]
	wide, tall = next(r["size"] for r in json.load(open(os.path.join(here, "references.json")))["references"] if r["id"] == photo)
	a, b, c, d = box or (0, 0, wide, tall)
	turn = Vector(seen[1:4])
	turn = Matrix.Rotation(turn.length, 3, turn.normalized())
	eye = -(turn.transposed() @ Vector(seen[4:7])) + Vector((12.4, 0, 0))      # its nose's tip to the model's origin
	right, down, ahead = (blender(turn[i]) for i in range(3))
	matrix = Matrix.Translation(blender(eye)) @ Matrix((right, -down, -ahead)).transposed().to_4x4()
	return matrix, seen[0] * 36 / (c - a), ((a + c - wide) / 2 / (c - a), -(b + d - tall) / 2 / (c - a)), (d - b) / (c - a)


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
		for key, morph in joint.get("morphs", {}).items():
			if thing is not None and morph["drive"] in pose:
				thing.data.shape_keys.key_blocks[key].value = read(morph["keys"], float(pose[morph["drive"]]))
		if value is None or thing is None or "axis" not in joint:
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
		name, _, numbers = view.partition(":")
		numbers = [float(n) for n in numbers.split(",") if n]
		camera.data.clip_end, camera.data.sensor_fit = 2000, "HORIZONTAL"
		if "=" in name:
			name, photo = name.split("=")
			camera.matrix_world, camera.data.lens, (camera.data.shift_x, camera.data.shift_y), tall = through(photo, numbers)
		else:
			azimuth, elevation, distance, x, y, z, *lens = numbers
			a, e = math.radians(azimuth), math.radians(elevation)
			target = blender((x, y, z))
			place = target + distance * blender((math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)))
			camera.matrix_world = Matrix.Translation(place) @ (target - place).to_track_quat("-Z", "Y").to_matrix().to_4x4()
			camera.data.lens, camera.data.shift_x, camera.data.shift_y, tall = lens[0] if lens else 85, 0, 0, 5 / 8
		scene.render.resolution_x, scene.render.resolution_y = width, round(width * tall)
		scene.render.image_settings.file_format = "JPEG"
		scene.render.filepath = f"{folder}/{name}.jpg"
		bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
	main()
