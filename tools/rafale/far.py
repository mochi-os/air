# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Rafale's distant stages, by the F/A-18C's scripts: this poses the painted build gear up and gear down and cuts it into
# coloured parts (../fa18c/stages.py), which ../fa18c/decimate.py collapses in Blender and ../fa18c/farcheck.py holds to the
# jet. No finish of its own marks the burners, too deep to be seen from far off, so the burner part is a disc across each
# nozzle's mouth. After the J-15T's.
#
# usage: python3 -I far.py MODEL.glb POINTS.json PARTS.glb POSE.json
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
MOUTH = (0.058, 0.056, 0.057)     # linear: as dark as the full model's nozzles from behind in the game; a jet in reheat glows by its flames
plain = stages.posed


def discs(nozzles, sides=16):
	# A disc across each nozzle's mouth, a little inside it, facing aft
	out = []
	for nozzle in nozzles.values():
		middle, radius = np.array(nozzle["exit"], float) + [0.2, 0, 0], float(nozzle["radius"]) * 0.8
		ring = [middle + radius * np.array([0, np.sin(t), np.cos(t)]) for t in np.linspace(0, 2 * np.pi, sides, endpoint=False)]
		out += [np.stack([middle, ring[k], ring[(k + 1) % sides]]) for k in range(sides)]
	return np.array(out)


def evened(model, name, material, image):
	# A part's colour averaged over its faces: a small flat door's few triangles have every corner on its dark seam
	cuts = 8
	inside = np.array([[(a + k) / cuts, (b + k) / cuts] for a in range(cuts) for b in range(cuts - a) for k in (1 / 3, 2 / 3) if a + b + 2 * k < cuts])
	weights = np.column_stack([1 - inside.sum(1), inside])
	node = next(n for n in model.nodes if n["name"] == name)
	pieces = [(tris, stages.sample(image[0], np.einsum("sk,tkc->tsc", weights, uv.reshape(-1, 3, 2)).reshape(-1, 2)).reshape(len(tris), -1, 3) * image[1])
		for (tris, wears), uv in zip(model.meshes[node["mesh"]], model.uvs[node["mesh"]]) if wears == material]
	return stages.mean(*stages.joined(pieces))


def posed(model, joints, drives, images, owner=None):
	drives = {k: v for k, v in drives.items() if k != "gear"} | ({k: drives["gear"] for k in GEAR} if "gear" in drives else {})
	out = [(name, tris, np.broadcast_to(stages.TINT, colours.shape).copy() if name.startswith(WITHIN) else colours, material, store)
		for name, tris, colours, material, store in plain(model, joints, drives, images, owner)]
	out = [(name, tris, np.broadcast_to(evened(model, name, material, images[material]), colours.shape).copy() if name.startswith("gear_") and material == stages.STOWED else colours, material, store)
		for name, tris, colours, material, store in out]
	glow = discs(DOCUMENT["points"]["nozzles"])
	return [*out, ("burner", glow, np.broadcast_to(MOUTH, glow.shape).copy(), "burner", None)]


stages.posed = posed

if __name__ == "__main__":
	DOCUMENT = json.loads(Path(sys.argv[2]).read_text())
	stages.build(*sys.argv[1:5], stages.STOWED)     # the doors' skins wear the same finish as the F/A-18C's
