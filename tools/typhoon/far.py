# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Typhoon's distant stages, by the F/A-18C's scripts: the painted build posed gear up and gear down and cut into
# coloured parts (../fa18c/stages.py), collapsed in Blender (../fa18c/decimate.py), and held to the build
# (../fa18c/farcheck.py, and seen() here). MODEL is a build with every face (build.py --whole): through the walls a
# simplified one lacks, the flood that shapes the stages runs into the body. The stages' skin is shut over the wells, gear
# down too: at the sizes they are drawn at an open well is a fraction of a pixel, and its walls took triangles and crossed the
# thin wing. Each corner carries the share of the sky it sees after its colour, as the F/A-18C's do. The reheat's casing lies
# too deep to be seen from far off, so the burner part is a dark disc across each nozzle's mouth: a jet in reheat glows by its
# flames, which are drawn apart from it.
#
# usage: python3 -B far.py MODEL.glb POINTS.json FAR.glb      (and FAR.png: the stages beside the jet)
#        python3 -B far.py --check MODEL.glb POINTS.json FAR.glb      an unpacked one already made
# Pack it for the game: ../gltfpack-native -i FAR.glb -o PACKED.glb -cc -kn
# The Meteor's and the ASRAAM's are made by ../far.py, each from its own build.
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent.parent
GEAR = ("gear.nose", "gear.main", "gear.doors")        # what the F/A-18C drives as one
SKINS = ("nose", "aft", "wings")        # the sheets the outer skin wears, the doors' own skins with it
SKIN = "skin"        # what they are called here: of the gear stowed, all that shows is its doors' skins
LENSES = ("lens", "lamp", "lights", "strobe", "port", "starboard", "tail")        # far smaller than a stage's triangles, one of whose corners landing on one would colour a square metre: they wear the skin's own colour
# Linear: as bright as the full model's canopy and windscreen, with what shows through them, from above in the game
CANOPY, WINDSCREEN = np.array([0.050, 0.056, 0.060]), np.array([0.088, 0.106, 0.128])
GLINT = 0.35        # how much of a metal's own colour comes back, by the nozzles in the same views: at the F/A-18C's 0.15 they were 0.6 as bright
MOUTH = (0.03, 0.028, 0.025)        # linear, guessed: the pipe's own metal in its shade
CELL = 0.1        # metres: how finely the stages are looked at beside the jet, a twenty-fourth of a pixel where the medium one takes over, the jet 6.6 pixels long
ASTRAY = {"airframe": 0.01, "far": 0.02}        # how much of an outline may stand more than a cell off the jet's, or be missing by more
BUDGET = {"pylon_7": 80, "pylon_8": 80}        # triangles: at 70, and the 60 of the small ones, a corner stood 0.23 m off the port one
SHADE = np.array([0.015, 0.015, 0.015, 0.05])        # how far a stage's mean colour, linear, and the share of the sky it sees may stray from the jet's in any view


def tool(place, name=None):
	spec = importlib.util.spec_from_file_location(name or Path(place).stem, HERE / place)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


stages, farcheck, store = tool("fa18c/stages.py"), tool("fa18c/farcheck.py"), tool("far.py", "store")
stages.GLINT = GLINT
farcheck.BUDGET.update({name: triangles + 10 for name, triangles in BUDGET.items()})
stages.FLAT = {"burner": MOUTH}        # the F/A-18C's lens names must not stand: some are this jet's too, for other things
plain = stages.posed


def discs(points, sides=16):
	# A disc across each nozzle's mouth, a little inside it, facing aft
	out = []
	for nozzle in points["points"]["nozzles"].values():
		middle, radius = np.array(nozzle["exit"], float) + [0.25, 0, 0], float(nozzle["radius"]) * 0.8
		ring = [middle + radius * np.array([0, np.sin(t), np.cos(t)]) for t in np.linspace(0, 2 * np.pi, sides, endpoint=False)]
		out += [np.stack([middle, ring[k], ring[(k + 1) % sides]]) for k in range(sides)]
	return np.array(out)


def doors(whole):
	# The outer skins of the wells' doors as they stand shut, to close the airframe with in either pose: kept from the gear-up one
	if whole is not None:
		doors.shut = [("airframe", tris, colours, wears, None) for name, tris, colours, wears, _ in whole if name.startswith("gear_") and "door" in name and wears == SKIN]
		if not doors.shut:
			raise SystemExit("far: no gear door wears the skin's paint, so nothing shuts the wells")
	return doors.shut


def posed(model, joints, drives, images, owner=None, **look):
	lost = [name for name, (image, _) in images.items() if image is not None and name in stages.FLAT]
	if lost:
		raise SystemExit(f"far: painted parts would come out in one plain colour: {', '.join(lost)}")
	drives = {k: v for k, v in drives.items() if k != "gear"} | ({k: drives["gear"] for k in GEAR} if "gear" in drives else {})
	whole = [part for part in plain(model, joints, drives, images, owner, **look) if part[3] != "burner"]
	skin = np.median(np.concatenate([colours.reshape(-1, colours.shape[2]) for _, _, colours, wears, _ in whole if wears in SKINS]), axis=0)
	out = []
	for name, tris, colours, wears, hung in whole:
		if wears in LENSES:
			colours = np.broadcast_to(skin, colours.shape).copy()
		if wears == "glass" and name == "airframe":        # the canopy's is a part of its own
			colours = np.concatenate([np.broadcast_to(WINDSCREEN, tris.shape), colours[:, :, 3:]], 2)
		out.append((name, tris, colours, SKIN if wears in SKINS else wears, hung))
	mouths = discs(posed.document)
	return out + doors(None if "gear.main" in drives else out) + [("burner", mouths, np.broadcast_to([*MOUTH, 1.0], (len(mouths), 3, 4)).copy(), "burner", None)]


def cut(model, points, parts, pose):
	# The coloured parts, written for Blender and kept; and the pose farcheck.py reads. Its mean colours count every face alike, and the
	# airframe's skin and the lowered gear's hold large walls nobody sees (the ducts, the wells): seen() judges those two instead
	posed.document = json.loads(Path(points).read_text())
	made, write = {}, stages.write
	stages.posed, stages.write = posed, lambda path, found: (made.update(found), write(path, found))
	stages.build(model, points, parts, pose, SKIN, surface=stages.surfaces(model), glass=CANOPY)
	told = json.loads(Path(pose).read_text())
	told["colours"] = {name: colour for name, colour in told["colours"].items() if name not in ("airframe", "down", "far")}
	Path(pose).write_text(json.dumps(told))
	return made


def seen(made, far):
	# What is wrong with the stages as an eye far off sees them beside the jet, from all round: their outlines, their colours, and the
	# share of the sky they see. The gear is judged on the airframe it hangs from
	shown = {"airframe": ("airframe", "up", "burner"), "airframe, gear down": ("airframe", "down", "burner"), "far": ("far",)}
	out = []
	for label, names in shown.items():
		kind = names[0]
		jet, stage = (stages.joined([parts[n] for n in given]) for parts, given in ((made, ("airframe", "up", "burner") if kind == "far" else names), (far, names)))
		corners = jet[0].reshape(-1, 3)
		frame = (corners.max(0) + corners.min(0)) / 2, CELL, int(np.linalg.norm(np.ptp(corners, 0)) / CELL) + 8
		ours, theirs = ([store.sampled(tris, values, 0.7 * CELL) for values in (colours[:, :, :3], np.repeat(colours[:, :, 3:], 3, 2))] for tris, colours in (stage, jet))
		astray, strays = [], []
		for view in store.VIEWS:
			looks = []
			for paint, sky in (ours, theirs):
				(there, picture), (_, share) = store.seen(paint, view, *frame), store.seen(sky, view, *frame)
				looks.append((there, np.concatenate([picture, share[:, :, :1]], 2)))
			(here, mine), (there, its) = looks
			strays.append(mine[here].mean(0) - its[there].mean(0))
			astray.append(((here & ~store.spread(there)).sum() + (there & ~store.spread(here)).sum()) / there.sum())
		worst, dull = int(np.argmax(astray)), int(np.argmax((np.abs(strays) / SHADE).max(1)))
		print(f"far: {label}: at most {astray[worst]:.1%} of an outline astray, from {store.VIEWS[worst]}, and {np.round(strays[dull], 3).tolist()} of colour and sky, from {store.VIEWS[dull]}")
		if not astray[worst] <= ASTRAY[kind]:
			out.append(f"{label}: {astray[worst]:.1%} of its outline from {store.VIEWS[worst]} is off the jet's")
		if not (np.abs(strays[dull]) <= SHADE).all():
			out.append(f"{label}: its colour or sky from {store.VIEWS[dull]} is {np.round(strays[dull], 3).tolist()} off the jet's")
	return out


def main(model, points, target, make=True):
	with tempfile.TemporaryDirectory() as folder:
		parts, pose = Path(folder) / "parts.glb", Path(folder) / "pose.json"
		made = cut(model, points, parts, pose)
		if make:
			Path(target).unlink(missing_ok=True)
			subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", HERE / "fa18c/decimate.py", "--", parts, target, *(f"{name}={triangles}" for name, triangles in BUDGET.items())], check=True)
		wrong = farcheck.check(target, pose)
		far = farcheck.load(target, sky=True)
		farcheck.views(far, farcheck.posed(json.loads(pose.read_text()), "up"), Path(target).with_suffix(".png"))
	return wrong + seen(made, far)


if __name__ == "__main__":
	given = [a for a in sys.argv[1:] if a != "--check"]
	if len(given) != 3:
		sys.exit(__doc__ or "usage: far.py [--check] MODEL.glb POINTS.json FAR.glb")
	failures = main(*given, make="--check" not in sys.argv)
	print(*[f"FAIL {f}" for f in failures] or ["the distant stages hold to the build"], sep="\n")
	sys.exit(bool(failures))
