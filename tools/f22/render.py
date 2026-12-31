# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Pictures of the built model in sunlight, posed from its points file as the engine poses it: from places round the jet, or
# through a solved photo's camera so the two can be laid side by side. A face seen from behind, which the game leaves out,
# shows magenta. Cycles, on the processor.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P render.py -- MODEL.glb MODEL.json VIEWS.json OUTDIR [NAME ...]
# VIEWS: {name: {"from": [azimuth, elevation, distance], "at": [station, waterline, buttline], "lens": mm, "box": [x0, y0, x1, y1],
#   "photo": NAME, "size": [w, h], "pose": {drive: value}, "sun": [azimuth, elevation], "width": pixels}}; inches, azimuth 0 ahead and
#   90 to port, the box in the photo's pixels
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE.parent / "verify")]
import model as mod  # noqa: E402

INCH = 0.0254
ORIGIN = (445.7, 4.0, 0.0)                                # station, waterline, buttline (build.py)
BLENDER = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))      # an engine vector in Blender's axes


def lookup(keys, x):
	if len(keys[0]) > 2:
		return tuple(lookup([[k[0], k[i]] for k in keys], x) for i in range(1, len(keys[0])))
	return float(np.interp(x, [k[0] for k in keys], [k[1] for k in keys]))


def stand(joints, rest, drives):
	for name, (place, turn) in rest.items():
		thing = bpy.data.objects[name]
		thing.location, thing.rotation_mode, thing.rotation_quaternion = place, "QUATERNION", turn
	for name, j in joints.items():
		thing = bpy.data.objects.get(name)
		if thing is None:                       # a control of the cockpit's, a bone
			bone = next((o.pose.bones[name] for o in bpy.data.objects if o.type == "ARMATURE" and name in o.pose.bones), None)
			if bone is None:
				raise SystemExit(f"{name}: a joint with no node")
			if j["motion"] in ("rotate", "slide"):
				value, axis = lookup(j["keys"], drives.get(j["drive"], j.get("rest", 0.0))), bone.bone.matrix_local.to_3x3().inverted() @ (BLENDER @ Vector(j["axis"]))
				bone.rotation_mode = "QUATERNION"
				bone.rotation_quaternion = Quaternion(axis, value if j["motion"] == "rotate" else 0.0)
				bone.location = axis * (value if j["motion"] == "slide" else 0.0)
			continue
		keys = thing.data.shape_keys.key_blocks if getattr(thing.data, "shape_keys", None) else {}
		for key, morph in j.get("morphs", {}).items():
			keys[key].slider_min, keys[key].slider_max = -10.0, 10.0
			keys[key].value = lookup(morph["keys"], drives.get(morph["drive"], 0.0))
		if j["motion"] == "morph":
			continue
		if j["motion"] == "show":
			shown = lookup(j["keys"], drives.get(j["drive"], 0.0)) > 0.5
			for part in (thing, *thing.children_recursive):
				part.hide_render = not shown
			continue
		value, axis = lookup(j["keys"], drives.get(j["drive"], 0.0)), BLENDER @ Vector(j["axis"])
		if j["motion"] == "rotate":
			thing.rotation_quaternion = thing.rotation_quaternion @ Quaternion(axis, value)
		elif j["motion"] == "bend":
			thing.rotation_quaternion = thing.rotation_quaternion @ Quaternion(axis, value[0])
			thing.location += BLENDER @ Vector(j["direction"]) * value[1]
		else:
			thing.location += axis * value


def backs():
	# Every material the engine draws from the front alone shows magenta to the camera from behind
	for m in bpy.data.materials:
		if not m.use_nodes or not m.use_backface_culling:
			continue
		nodes, links = m.node_tree.nodes, m.node_tree.links
		out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
		if not out.inputs["Surface"].links:
			continue
		front = out.inputs["Surface"].links[0].from_socket
		mix, glow, side, ray, both = (nodes.new(f"ShaderNode{k}") for k in ("MixShader", "Emission", "NewGeometry", "LightPath", "Math"))
		glow.inputs["Color"].default_value = (1, 0, 0.8, 1)
		both.operation = "MULTIPLY"
		links.new(side.outputs["Backfacing"], both.inputs[0])
		links.new(ray.outputs["Is Camera Ray"], both.inputs[1])
		links.new(both.outputs[0], mix.inputs[0])
		links.new(front, mix.inputs[1])
		links.new(glow.outputs[0], mix.inputs[2])
		links.new(mix.outputs[0], out.inputs["Surface"])


def panes():
	# Glass as the engine draws it (game/model.ts pane, returned): a tint on what lies behind and what its two faces return, the coating's
	# colour face on fading to all the light at the rim, never a body of its own
	for m in bpy.data.materials:
		if not m.use_nodes or not m.name.startswith("glass"):
			continue
		nodes, links = m.node_tree.nodes, m.node_tree.links
		shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
		tint, back = (tuple(shader.inputs[k].default_value)[:3] for k in ("Base Color", "Specular Tint"))
		out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
		clear, shine, both, facing = (nodes.new(f"ShaderNode{k}") for k in ("BsdfTransparent", "BsdfGlossy", "AddShader", "Fresnel"))
		clear.inputs["Color"].default_value = (*tint, 1)
		shine.inputs["Roughness"].default_value, facing.inputs["IOR"].default_value = 0.04, 1.49
		bare = (0.49 / 2.49) ** 2
		rise, face, more, twice, share = (nodes.new(f"ShaderNode{k}") for k in ("MapRange", "MixRGB", "VectorMath", "VectorMath", "VectorMath"))
		rise.inputs["From Min"].default_value = bare                      # how far one face's share has risen from what it is face on
		face.inputs[1].default_value, face.inputs[2].default_value = (*(bare * v for v in back), 1), (1, 1, 1, 1)
		more.operation, twice.operation, share.operation = "ADD", "SCALE", "DIVIDE"
		more.inputs[1].default_value, twice.inputs["Scale"].default_value = (1, 1, 1), 2
		links.new(facing.outputs[0], rise.inputs["Value"])
		links.new(rise.outputs[0], face.inputs[0])
		for one in (more, twice):
			links.new(face.outputs[0], one.inputs[0])
		links.new(twice.outputs[0], share.inputs[0])
		links.new(more.outputs[0], share.inputs[1])
		links.new(share.outputs[0], shine.inputs["Color"])
		links.new(clear.outputs[0], both.inputs[0])
		links.new(shine.outputs[0], both.inputs[1])
		links.new(both.outputs[0], out.inputs["Surface"])


def main():
	model, points, views, folder, *only = sys.argv[sys.argv.index("--") + 1 :]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	bpy.ops.import_scene.gltf(filepath=model)
	joints = mod.joints(json.loads(Path(points).read_text()))
	rest = {n: (bpy.data.objects[n].location.copy(), bpy.data.objects[n].rotation_quaternion.copy()) for n in joints if n in bpy.data.objects}
	backs()
	panes()
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.device = 40, True, "CPU"
	scene.cycles.max_bounces, scene.cycles.transparent_max_bounces = 5, 12
	scene.render.threads_mode, scene.render.threads = "FIXED", 4
	scene.view_settings.view_transform = "Standard"
	scene.render.image_settings.file_format, scene.render.image_settings.quality = "JPEG", 90
	scene.world = bpy.data.worlds.new("world")
	scene.world.use_nodes = True
	sky = scene.world.node_tree.nodes["Background"]
	sky.inputs[0].default_value, sky.inputs[1].default_value = (0.42, 0.55, 0.75, 1), 0.9
	sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
	sun.data.energy, sun.data.angle, sun.data.color = 5.0, 0.009, (1.0, 0.95, 0.88)
	camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
	for thing in (sun, camera):
		scene.collection.objects.link(thing)
	scene.camera = camera
	solved = {name: photo["camera"] for name, photo in json.loads((HERE / "photos.json").read_text())["photos"].items()}
	for name, view in json.loads(Path(views).read_text()).items():
		if only and name not in only:
			continue
		stand(joints, rest, view.get("pose", {}))
		a, e = (math.radians(v) for v in view.get("sun", (60, 50)))
		way = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
		sun.rotation_mode, sun.rotation_quaternion = "QUATERNION", way.to_track_quat("Z", "Y")
		data, width = camera.data, view.get("width", 1400)
		data.shift_x = data.shift_y = 0
		data.clip_start, data.clip_end = 0.05, 2000
		data.sensor_fit, data.sensor_width = "HORIZONTAL", 36.0
		if "photo" in view:
			f, *r = solved[view["photo"]][:7]
			w, h = view["size"]
			box = view.get("box", [0, 0, w, h])
			turn = Quaternion(Vector(r[:3]).normalized(), Vector(r[:3]).length).to_matrix()
			shift = Vector(r[3:6]) + turn @ Vector((-ORIGIN[0] * INCH, ORIGIN[1] * INCH, 0))     # the solve counts from the nose's tip
			world = turn.transposed() @ Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1)))
			camera.matrix_world = Matrix.Translation(BLENDER @ (-(turn.transposed() @ shift))) @ (BLENDER @ world).to_4x4()
			across, down = box[2] - box[0], box[3] - box[1]
			data.lens = f * 36.0 / across
			data.shift_x, data.shift_y = ((box[0] + box[2]) / 2 - w / 2) / across, -((box[1] + box[3]) / 2 - h / 2) / across
			tall = down / across
			data.clip_start, data.clip_end = max(0.05, shift.length / 1000), max(2000, shift.length * 2)     # some solves stand a long lens kilometres off
		else:
			a, e, away = view["from"]
			a, e = math.radians(a), math.radians(e)
			s, up, out = view["at"]
			target = Vector((ORIGIN[0] - s, -out, up - ORIGIN[1])) * INCH
			eye = target + Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e))) * away * INCH
			camera.matrix_world = Matrix.Translation(eye) @ (eye - target).to_track_quat("Z", "Y").to_matrix().to_4x4()
			data.lens, tall = view.get("lens", 50), view.get("tall", 0.625)
		scene.render.resolution_x, scene.render.resolution_y = width, round(width * tall)
		scene.render.filepath = str(Path(folder) / f"{name}.jpg")
		bpy.context.view_layer.update()
		bpy.ops.render.render(write_still=True)
		print(f"drawn: {name}", flush=True)


main()
