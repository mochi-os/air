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
# With turn (T,) each face's knob or -1 and hinges (K, 8) the knobs' places, axes and the angles they turn between, in radians: a
# knob's faces take the mean of what they see over its whole travel, or the dark side baked at rest turns up to the light with it.
# With bared (T,) the faces that show only where the moving parts stand open, 1, 2, ... by the pose they are shaded in or 0, and for each
# pose there1, standing1 and facing1 (T,), (T, 3, 3), (T, 3, 3) which are there then, where and turned how, by what stands within `near` metres.
# OUT: s0, s1, ... (down, across) 8 bit, rows from the top: the other moving parts as they rest, everything else as it is with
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


def picture(name, wide, high, floating=False):
	image = bpy.data.images.new(name, wide, high, alpha=False, float_buffer=floating)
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


def turn(p):
	# Blender's axes are x forward, y to port, z up
	return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1).astype(np.float32)


def made(name, mine, places="places", normals="normals"):
	count = int(mine.sum())
	mesh = bpy.data.meshes.new(name)
	mesh.vertices.add(count * 3)
	mesh.loops.add(count * 3)
	mesh.polygons.add(count)
	mesh.vertices.foreach_set("co", turn(given[places][mine]).ravel())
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
	mesh.normals_split_custom_set(turn(given[normals][mine]).reshape(-1, 3).tolist())
	thing = bpy.data.objects.new(name, mesh)
	scene.collection.objects.link(thing)
	return thing


turned = given["turn"] >= 0 if "turn" in given else np.zeros(len(given["sheet"]), bool)
fixed, moving = made("fixed", ~given["moving"]), made("moving", given["moving"] & ~turned)
knobs = made("knobs", turned) if turned.any() else None
opened = []        # by pose: what is shaded in it, and what else moves
for g in range(1, int(given["bared"].max()) + 1 if "bared" in given else 1):
	mine = given["bared"] == g
	opened.append([made(f"{name}{g}", those, f"standing{g}", f"facing{g}") for name, those in (("bared", mine), ("beside", given["moving"] & ~mine & given[f"there{g}"]))])
	for thing in opened[-1]:
		thing.hide_render = True
POSES = 9        # each knob's turns between the ends of its travel, evenly


def pose(share=None):
	# Every knob turned to this share of its travel, or back as it was built
	knob = given["hinges"][given["turn"][turned]]
	place, axis, angle = knob[:, None, :3], knob[:, None, 3:6], (0 * knob[:, 6] if share is None else knob[:, 6] + share * (knob[:, 7] - knob[:, 6]))[:, None, None]
	spun = lambda p: p * np.cos(angle) + np.cross(np.broadcast_to(axis, p.shape), p) * np.sin(angle) + axis * (p * axis).sum(-1, keepdims=True) * (1 - np.cos(angle))
	knobs.data.vertices.foreach_set("co", turn(spun(given["places"][turned] - place) + place).ravel())
	knobs.data.update()
	knobs.data.normals_split_custom_set(turn(spun(given["normals"][turned])).reshape(-1, 3).tolist())


def bake(thing, k, low, rows, tall):
	# The rows from `low` of sheet k's picture, the object's places shifted onto them
	flat, mine = flats[thing.name], sheets[thing.name] == k
	high = flat[mine, :, 1] * tall
	if not mine.any() or high.max() < low or high.min() > low + rows:
		return False
	flat = flat.copy()
	flat[mine, :, 1] = (high - low) / rows
	thing.data.uv_layers["atlas"].data.foreach_set("uv", flat.ravel())
	thing.data.update()
	bpy.ops.object.select_all(action="DESELECT")
	thing.select_set(True)
	bpy.context.view_layer.objects.active = thing
	bpy.ops.object.bake(type="AO", use_clear=False, margin=0)
	return True


def read(image):
	pixels = np.empty(image.size[0] * image.size[1] * 4, np.float32)
	image.pixels.foreach_get(pixels)
	return pixels.reshape(image.size[1], image.size[0], 4)[:, :, 0]


out = {}
for k, (wide, tall) in enumerate(sizes):
	rows = min(int(given["band"]) // wide, tall)
	assert tall % rows == 0, "a sheet is a whole number of bands"
	out[f"s{k}"] = np.zeros((tall, wide), np.uint8)
	for low in range(0, tall, rows):
		image = targets[k].image = picture("band", wide, rows)
		moving.hide_render = False
		bake(moving, k, low, rows, tall)
		total = 0.0
		for n in range(POSES if knobs else 0):
			pose((n + 0.5) / POSES)
			targets[k].image = picture("knobs", wide, rows, floating=True)
			targets[k].image.pixels.foreach_set(np.full(wide * rows * 4, -1, np.float32))        # what no knob covers stays below nothing
			some = bake(knobs, k, low, rows, tall)
			total = total + read(targets[k].image)
			bpy.data.images.remove(targets[k].image)
			targets[k].image = image
			if not some:
				break
		if knobs:
			pose()
			knobs.hide_render = True
		moving.hide_render = True
		for bared, beside in opened:        # over what they saw shut
			bared.hide_render = beside.hide_render = False
			scene.world.light_settings.distance = float(given["near"])
			bake(bared, k, low, rows, tall)
			scene.world.light_settings.distance = float(given["reach"])
			bared.hide_render = beside.hide_render = True
		bake(fixed, k, low, rows, tall)
		pixels = read(image)
		if knobs:
			knobs.hide_render = False
			pixels = np.where(total > -0.5, total / POSES, pixels)
		out[f"s{k}"][tall - low - rows : tall - low] = (pixels[::-1] * 255 + 0.5).astype(np.uint8)
		targets[k].image = scrap
		bpy.data.images.remove(image)
		print(f"sheet {k}, rows {low} to {low + rows} of {tall}", file=sys.stderr, flush=True)
np.savez_compressed(target, **out)
