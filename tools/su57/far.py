# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The distant stages of the Su-57 and of its missiles, by the F/A-18C's scripts, the jet's as the J-20's are (../j20/far.py):
# the painted build posed gear up and gear down and cut into coloured parts (../fa18c/stages.py), collapsed in Blender
# (../fa18c/decimate.py) and held to the build (../fa18c/farcheck.py). The adapters are left out: they hang in shut bays.
# Each colour carries the share of the sky it sees in a fourth value, and metal is dimmed to its glint, as the F/A-18C's are.
#
# usage: python3 -B far.py aircraft MODEL.glb POINTS.json FAR.glb      (and FAR.png: the stages beside the jet)
#        python3 -B far.py missiles FOLDER NAME=MODEL.glb [...]        (writes FOLDER/NAME-far.glb, one part each)
# Pack each for the game: ../gltfpack-native -i FAR.glb -o PACKED.glb -cc -kn
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent.parent
CANOPY = np.array([0.037, 0.042, 0.038])   # as bright as the full model's canopy and what shows through it in the game, the mean of seven views from above
GLINT = 0.6   # how much of a metal's own colour comes back, by the nozzles in the same views: at the F/A-18C's 0.15 they were half as bright as the full model's


def tool(place):
	spec = importlib.util.spec_from_file_location(Path(place).stem, HERE / place)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def collapsed(parts, target):
	subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", HERE / "fa18c/decimate.py", "--", parts, target], check=True)


def yellow(colours):
	# Which of some colours, in linear light, are the primer's, far yellower than any paint or bare metal of the jet
	return colours[..., 0] > 2.5 * colours[..., 2]


def seen(colours):
	# A part's colours with the share of the sky they see after them, the whole of it where they carry none
	return colours if colours.shape[2] == 4 else np.concatenate([colours, np.ones_like(colours[:, :, :1])], 2)


def shown(tris, colours):
	# A part's mean colour as it shows: each face counts by its area and by the share of the sky it sees, which is how much of
	# all round sees it. The jet's shut bays and wells hold 150 square metres of pale walls beside the skin that nobody sees
	weight = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)[:, None] * colours[:, :, 3]
	return np.einsum("tc,tck->k", weight, colours) / max(weight.sum(), 1e-9)


def primed(stages):
	# The stages' skin must show none of the wells' primer
	out = []
	for name in ("airframe", "far"):
		tris, colours = stages[name]
		area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2
		share = area[yellow(colours.mean(1))].sum() / area.sum()
		print(f"{name}: {share:.2%} of its skin in the wells' primer")
		if share > 0.001:
			out.append(f"{name}: {share:.2%} of its skin wears the wells' primer")
	return out


def aircraft(model, points, target):
	far, check = tool("j20/far.py"), tool("fa18c/farcheck.py")
	plain, surface = far.plain, far.stages.surfaces(model)
	far.stages.mean = check.area_mean = shown      # both sides of the check's comparison alike
	far.stages.GLINT = GLINT

	def named(*args):
		# This jet's finishes by the J-20's names: a lens is a lamp there, and what glows deep in the ducts is dark till lit. The
		# wells' primer takes the skin's colour underneath but on an open door: the stages' shape is shut over the wells, and lies in the doors' own place
		whole = plain(*args, surface=surface, glass=CANOPY)
		skin = np.median(np.concatenate([c.reshape(-1, 4) for _, _, c, wears, _ in whole if wears == "under"]), axis=0)
		for name, tris, colours, wears, store in whole:
			if store:
				continue
			if wears == "fittings" and not (name.startswith("gear_") and args[2].get("gear.main")):
				colours = np.where(yellow(colours)[..., None], skin, colours)
			if wears == "fittings" and name.startswith("gear_") and "door" in name:
				wears = "fitting"      # a door's inside, which the J-20's script leaves out while the door is shut
			if wears == "burner":
				colours, wears = seen(np.broadcast_to(far.stages.TINT, tris.shape)), "fittings"
			yield name, tris, colours, f"lamp_{wears}" if wears.startswith(("lens", "lamp", "port", "starboard", "tail", "flash")) else wears, store
	far.plain, far.DOCUMENT = lambda *args: list(named(*args)), json.loads(Path(points).read_text())
	stand, solid, shut = far.stages.posed, far.stages.hull, []

	def posed(model, joints, drives, *rest):
		out = [(name, tris, seen(colours), wears, store) for name, tris, colours, wears, store in stand(model, joints, drives, *rest)]
		if "gear" not in drives:
			shut[:] = [tris for _, tris, _, wears, _ in out if wears != "burner"]
		return out
	# both stages are shaped with the wells shut: open, a main well's roof lies so close under the jet's back that the shape breaks through to it
	far.stages.posed, far.stages.hull = posed, lambda tris, voxel: solid(np.concatenate(shut), voxel)
	with tempfile.TemporaryDirectory() as work:
		parts, pose = Path(work) / "parts.glb", Path(work) / "pose.json"
		far.stages.build(model, points, parts, pose)
		collapsed(parts, target)
		wrong = [f for f in check.check(target, pose) if f != "pose.json names no store parts"] + primed(check.load(target))
		check.views(check.load(target), check.posed(json.loads(pose.read_text()), "up"), Path(target).with_suffix(".png"))
	return wrong


def missile(folder, name, model):
	with tempfile.TemporaryDirectory() as work:
		# the part is named after its file: KIND_open for a missile whose wings fold, since they are spread in it, and it is drawn once they are
		folds = any(joint["drive"] == "fold" for joint in json.loads(Path(model).with_suffix(".json").read_text())["joints"].values())
		own, parts, target = Path(work) / f"{name}{'_open' * folds}.glb", Path(work) / "parts.glb", Path(folder) / f"{name}-far.glb"
		own.write_bytes(Path(model).read_bytes())
		tool("fa18c/stages.py").rounds(parts, [own])
		collapsed(parts, target)
		return tool("fa18c/farcheck.py").rounds(target, [own])


if __name__ == "__main__":
	what, *rest = sys.argv[1:]
	wrong = aircraft(*rest) if what == "aircraft" else [f for one in rest[1:] for f in missile(rest[0], *one.split("="))]
	print(*[f"FAIL {f}" for f in wrong] or ["the distant stages hold to the build"], sep="\n")
	sys.exit(bool(wrong))
