# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-16s' distant stages, by the F/A-18C's scripts: this poses a painted build gear up and gear down and cuts it
# into coloured parts (../fa18c/stages.py), which ../fa18c/decimate.py collapses in Blender and ../fa18c/farcheck.py
# holds to the jet. The nozzle's inside lies too deep to be seen from far off, so the burner part is a disc across its
# mouth, in place of the flameholder. WHOLE.glb is a draft, which keeps every face: a painted build lacks those nobody can
# see, and through the walls it lacks the flood that finds the outside runs from the wheel wells into the body.
#
# usage: python3 -I far.py MODEL.glb POINTS.json PARTS.glb POSE.json WHOLE.glb
#        blender -b --factory-startup --python-exit-code 1 -P ../fa18c/decimate.py -- PARTS.glb FAR.glb
#        python3 -I ../fa18c/farcheck.py -v FAR.glb POSE.json
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("stages", HERE.parent / "fa18c" / "stages.py")
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)

GEAR = ("gear.nose", "gear.main", "gear.doors")     # what the F/A-18C drives as one
WITHIN = ("cockpit", "pilot")     # nodes under the canopy, which wear its dark tint
stages.INSIDE = ("hud",)
# Of the F/A-18C's plain colours only the flame's: its lenses' names are not ours, and its tail lamp's, "tail", is our tail's paint
stages.FLAT = {"burner": stages.FLAT["burner"]}
SKINS = ("body", "nose")     # the finishes of the gear doors' outsides, all that the gear shows with them shut: what folds behind wears another
SOLID = ((-2.4, 0.0, 0.0), (1.0, 0.45, 0.0), (0.0, 0.0, 0.75))     # places inside the body, clear of the duct, the tailpipe and the wells
WALLS = []     # the triangles of the build with every face that no gear moves
plain, flood = stages.posed, stages.flood


def disc(nozzle, sides=16):
	# A disc across the nozzle's mouth, a little inside it, facing aft
	middle, radius = np.array(nozzle["exit"], float) + [0.2, 0, 0], float(nozzle["radius"]) * 0.8
	ring = [middle + radius * np.array([0, np.sin(t), np.cos(t)]) for t in np.linspace(0, 2 * np.pi, sides, endpoint=False)]
	return np.array([np.stack([middle, ring[k], ring[(k + 1) % sides]]) for k in range(sides)])


def posed(model, joints, drives, images, owner=None):
	drives = {k: v for k, v in drives.items() if k != "gear"} | ({k: drives["gear"] for k in GEAR} if "gear" in drives else {})
	parts = plain(model, joints, drives, images, owner)
	for material, (image, _) in images.items():
		worn = [colours.reshape(-1, 3) for _, _, colours, name, _ in parts if name == material]
		if image is not None and worn and not np.ptp(np.concatenate(worn), 0).any():
			raise ValueError(f"far: {material} is one plain colour, not its paint")
	out = [(name, tris, np.broadcast_to(stages.TINT, colours.shape).copy() if name.startswith(WITHIN) else colours, material, store)
		for name, tris, colours, material, store in parts if material != "burner"]
	glow = disc(DOCUMENT["points"]["nozzles"]["left"])     # its one engine is named to both sides
	out = [(name, tris, colours, stages.STOWED if material in SKINS else material, store) for name, tris, colours, material, store in out]
	return [*out, ("burner", glow, np.broadcast_to(np.array(stages.FLAT["burner"]), glow.shape).copy(), "burner", None)]


def walls(path):
	# The triangles of the build with every face that stay where they are as the gear moves, its stores left out
	model, joints = stages.mod.Model(path), stages.mod.joints(DOCUMENT)
	owner = stages.owners(model, joints)
	up, down = ([(tris, store) for _, tris, _, _, store in posed(model, joints, drives, {}, owner)] for drives in ({"stores": 1}, {"stores": 1, "gear": 1}))
	return np.concatenate([a for (a, store), (b, _) in zip(up, down) if not store and np.abs(a - b).max() <= 1e-5])


def walled(tris, voxel):
	# The flood round the jet, kept out of its body by the walls the painted build lacks; round a store, as it was
	if np.ptp(tris.reshape(-1, 3)[:, 0]) < 10:
		return flood(tris, voxel)
	lo, outside, cells, who = flood(np.concatenate([tris, WALLS[0]]), voxel)
	for spot in SOLID:
		if outside[tuple(np.floor((np.array(spot) - lo) / voxel).astype(int))]:
			raise ValueError(f"far: the flood reaches the inside of the body at {spot}")
	mine = who < len(tris)
	return lo, outside, cells[mine], who[mine]


stages.posed, stages.flood = posed, walled

if __name__ == "__main__":
	DOCUMENT = json.loads(Path(sys.argv[2]).read_text())
	WALLS.append(walls(sys.argv[5]))
	stages.build(*sys.argv[1:5], stages.STOWED)
