# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Whether the clean-up (thin.py) took anything that shows: the shape as it was before it and the built model, seen from
# all round in several poses by lines a few centimetres apart. Where a line met the one and does not meet the other
# within a hair of the same place, something was lost. A line passes a face's back, as the game draws every paint of
# hers on its front only: what such a back seemed to cover still shows. And where a line passes a back of the built
# model's and meets nothing until well beyond it, she is seen through there. Blender casts the lines.
#
# usage: python3 lost.py MODEL.glb [--directions N]
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
import fewer  # noqa: E402

PIXEL = 0.04          # metres between the lines
NEAR = 0.012          # metres apart two hits may lie and be the same place
DIRECTIONS = 30       # over every bearing, from 60 degrees below the level to overhead
FEW = 3               # a place that lost no more lines than this, all told, is an edge that moved
DEEP = 0.05           # metres from a back to what shows past it: any less is a lap at a joint


def directions(count):
	low, out = -math.sin(math.radians(60)), []
	for i in range(count):
		y, a = low + (1 - low) * (i + 0.5) / count, i * math.pi * (3 - math.sqrt(5))
		r = math.sqrt(1 - y * y)
		out.append((r * math.cos(a), y, r * math.sin(a)))
	return np.array(out)


def compared(before, after, count=DIRECTIONS, folder=None):
	# The places on `before` (T, 3, 3) that a line reaches and `after` no longer has: (N, 3)
	return looked(before, after, count, folder)[0]


def looked(before, after, count=DIRECTIONS, folder=None):
	# Those places; and the backs of `after` that a line passes, with how far on it meets something, 0 for nothing: (N, 4)
	with tempfile.TemporaryDirectory(dir=folder or os.environ.get("TYPE45_SCRATCH")) as place:
		source, target = Path(place) / "in.npz", Path(place) / "out.npz"
		before, after = fewer.apart(before), fewer.apart(after)   # (a line meets a sheet's nearer side, not either)
		np.savez(source, before=before.astype(np.float32), after=after.astype(np.float32), ways=directions(count))
		subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(HERE / "lost.py"), "--", str(source), str(target)], check=True, stdout=subprocess.DEVNULL)
		found = np.load(target)
		return found["lost"], found["through"]


def look():
	# In Blender: each shape's depth along each direction as the game draws it, and the second's with its backs solid
	import bpy
	source, target = sys.argv[sys.argv.index("--") + 1 :][:2]
	given = np.load(source)
	bpy.ops.wm.read_factory_settings(use_empty=True)
	scene = bpy.context.scene
	scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", 1
	scene.cycles.use_adaptive_sampling = scene.cycles.use_denoising = False
	scene.cycles.pixel_filter_type, scene.cycles.max_bounces = "BOX", 0
	scene.cycles.filter_width = 0.01   # every line through its pixel's middle
	scene.render.threads_mode, scene.render.threads = "FIXED", 4
	scene.render.image_settings.file_format, scene.render.image_settings.color_depth = "OPEN_EXR", "32"
	scene.render.use_persistent_data = True
	scene.cycles.transparent_max_bounces = 256
	kinds = {}
	for kind in ("drawn", "solid"):
		kinds[kind] = bpy.data.materials.new(kind)
		tree = kinds[kind].node_tree
		tree.nodes.clear()
		lens, side, turned, both, light, clear, mix, end = (tree.nodes.new(n) for n in ("ShaderNodeCameraData", "ShaderNodeNewGeometry", "ShaderNodeVectorMath", "ShaderNodeCombineXYZ", "ShaderNodeEmission", "ShaderNodeBsdfTransparent", "ShaderNodeMixShader", "ShaderNodeOutputMaterial"))
		tree.links.new(lens.outputs["View Z Depth"], both.inputs[0])
		tree.links.new(side.outputs["Backfacing"], both.inputs[1])
		turned.operation = "DOT_PRODUCT"
		tree.links.new(side.outputs["True Normal"], turned.inputs[0])
		tree.links.new(side.outputs["Incoming"], turned.inputs[1])
		tree.links.new(turned.outputs["Value"], both.inputs[2])
		tree.links.new(both.outputs[0], light.inputs["Color"])
		mix.inputs[0].default_value = 0
		if kind == "drawn":
			tree.links.new(side.outputs["Backfacing"], mix.inputs[0])
		tree.links.new(light.outputs[0], mix.inputs[1])
		tree.links.new(clear.outputs[0], mix.inputs[2])
		tree.links.new(mix.outputs[0], end.inputs["Surface"])
	things = []
	for name, kind in (("before", "drawn"), ("after", "drawn"), ("after", "solid")):
		p = given[name].reshape(-1, 3)
		mesh = bpy.data.meshes.new(name)
		mesh.from_pydata(np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1).tolist(), [], np.arange(len(p)).reshape(-1, 3).tolist())
		mesh.materials.append(kinds[kind])
		thing = bpy.data.objects.new(name, mesh)
		scene.collection.objects.link(thing)
		things.append(thing)
	camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
	scene.collection.objects.link(camera)
	scene.camera, camera.data.type = camera, "ORTHO"
	camera.data.clip_end = 2000
	from mathutils import Matrix
	corners, lost, through = given["before"].reshape(-1, 3).astype(float), [], []
	for way in given["ways"]:
		right = np.cross((0, 1, 0), way)
		right /= np.linalg.norm(right)
		up = np.cross(way, right)
		u, v, d = corners @ right, corners @ up, corners @ way
		wide, high = (math.ceil(np.ptp(k) / PIXEL) + 4 for k in (u, v))
		eye = right * (u.min() + u.max()) / 2 + up * (v.min() + v.max()) / 2 + way * (d.max() + 1)
		turn = lambda k: (k[0], -k[2], k[1])
		sides = [turn(k) for k in (right, up, way)]
		camera.matrix_world = Matrix([[*(s[k] for s in sides), turn(eye)[k]] for k in range(3)] + [[0, 0, 0, 1]])
		camera.data.ortho_scale = max(wide, high) * PIXEL
		scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = wide, high, 100
		seen = []
		for k in range(3):
			for j in range(3):
				things[j].hide_render = j != k
			scene.render.filepath = str(Path(target).with_name(f"{k}.exr"))
			bpy.ops.render.render(write_still=True)
			image = bpy.data.images.load(scene.render.filepath)
			image.colorspace_settings.name = "Non-Color"
			pixels = np.empty(wide * high * image.channels, np.float32)
			image.pixels.foreach_get(pixels)
			bpy.data.images.remove(image)
			seen.append(pixels.reshape(high, wide, -1)[..., :3].astype(float))
		a, b, solid = (s[..., 0] for s in seen)
		# (a face met at a slant lies further off along the line for the same hair's breadth, and falls away from one line to the next)
		(near_a, fall_a), (near_b, fall_b) = ((NEAR / c, PIXEL * np.sqrt(1 / c**2 - 1)) for c in (np.clip(np.abs(s[..., 2]), 0.05, 1) for s in seen[:2]))
		# each line that met `before`, against the lines round it in `after`; and each that `after` has gone deeper on, against `before`
		kept, known = np.zeros(a.shape, bool), np.zeros(a.shape, bool)
		for j in (-1, 0, 1):
			for i in (-1, 0, 1):
				kept |= np.abs(np.roll(b, (j, i), (0, 1)) - a) < near_a + (fall_a * math.hypot(i, j))
				known |= np.abs(np.roll(a, (j, i), (0, 1)) - b) < near_b + (fall_b * math.hypot(i, j))

		def places(where, depth):
			y, x = np.nonzero(where)
			return eye + right * ((x + 0.5 - wide / 2) * PIXEL)[:, None] + up * ((y + 0.5 - high / 2) * PIXEL)[:, None] - way * depth[y, x][:, None]
		lost.append(places((a > 0) & (~kept | ~known), a))
		past = (seen[2][..., 1] > 0.5) & ((b == 0) | (b - solid > DEEP))
		through.append(np.column_stack([places(past, solid), np.where(b[past] > 0, b[past] - solid[past], 0)]))
	np.savez(target, lost=np.concatenate(lost), through=np.concatenate(through))


def gathered(places):
	# The lost places in lumps a quarter of a metre across: [(how many lines, the middle)], the largest first
	if not len(places):
		return []
	_, lump, count = np.unique(np.round(places / 0.25).astype(int), axis=0, return_inverse=True, return_counts=True)
	middle = np.stack([np.bincount(lump.reshape(-1), places[:, k]) / count for k in range(3)], 1)
	return [(int(count[k]), middle[k].round(2).tolist()) for k in np.argsort(-count) if count[k] > FEW]


def main():
	sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
	from types import SimpleNamespace

	import atlas
	import model as verify
	import points
	import thin
	count = int(sys.argv[sys.argv.index("--directions") + 1]) if "--directions" in sys.argv else DIRECTIONS
	shape, joints, failed = atlas.gather(), points.joints(), 0
	model = verify.Model(sys.argv[1]).parts()
	built = SimpleNamespace(places=np.concatenate(list(model.values())), node=[n for n, t in model.items() for _ in t], nodes=shape.nodes)
	for pose in thin.POSES[:3]:
		both = []
		for soup in (shape, built):
			node = np.array(soup.node)
			on = ~np.array([n.startswith(atlas.PATTERNS) for n in soup.node]) & ~np.isin(node, pose[3])
			both.append(thin.posed(soup, pose, joints)[on])
		gone, through = looked(*both, count)
		lumps, holes = gathered(gone), gathered(through[:, :3])
		failed += len(lumps) + len(holes)
		print(f"{'FAIL' if lumps else 'ok  '} trained {pose[0]} degrees, the hangar {pose[2]:.0%} open: {len(lumps)} places lost, {lumps[:12]}", flush=True)
		print(f"{'FAIL' if holes else 'ok  '} seen through a back: {len(holes)} places, {int((through[:, 3] == 0).sum())} of {len(through)} lines to nothing, {holes[:40]}", flush=True)
	# and how far any face left stands from where the shape was, part by part: the lines above step over a wire
	own = [~np.array([n.startswith(atlas.PATTERNS) for n in s.node]) for s in (shape, built)]
	names, piece = np.unique(np.concatenate([np.array(s.node)[o] for s, o in zip((shape, built), own)]), return_inverse=True)
	far = fewer.strayed(shape.places[own[0]], built.places[own[1]], piece[: own[0].sum()], piece[own[0].sum() :], both=False)
	wide = [f"{names[k]} {far[k] * 1000:.1f} mm" for k in np.argsort(-far) if far[k] > thin.OFF * thin.WORST]
	failed += len(wide)
	print(f"{'FAIL' if wide else 'ok  '} moved by the clean-up: {'; '.join(wide) or f'{far.max() * 1000:.1f} mm at most'}", flush=True)
	return 1 if failed else 0


if __name__ == "__main__":
	if "bpy" in sys.modules or "--factory-startup" in sys.argv:
		look()
	else:
		sys.exit(main())
