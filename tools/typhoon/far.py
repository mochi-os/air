# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Typhoon's distant stages, by the F/A-18C's scripts: this poses the painted build gear up and gear down and cuts it
# into coloured parts (../fa18c/stages.py), which ../fa18c/decimate.py collapses in Blender and ../fa18c/farcheck.py
# holds to the jet. The reheat's casing lies too deep to be seen from far off, so the burner part is a disc across each
# nozzle's mouth.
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
plain = stages.posed

# what lies under the glass reads as its dark tint at range; the lamps' lenses as they look unlit
stages.INSIDE = (*stages.INSIDE, "sensor")
stages.FLAT |= {"port": (0.45, 0.02, 0.015), "strobe": (0.45, 0.02, 0.015), "starboard": (0.01, 0.25, 0.08), "tail": (0.70, 0.70, 0.66), "lens": (0.70, 0.70, 0.66), "lights": (0.31, 0.32, 0.15)}


def discs(points, sides=16):
	# A disc across each nozzle's mouth, a little inside it, facing aft
	out = []
	for name in ("left", "right"):
		nozzle = points["points"]["nozzles"][name]
		middle, radius = np.array(nozzle["exit"], float), float(nozzle["radius"])
		middle = middle + [0.25, 0, 0]
		ring = [middle + radius * 0.8 * np.array([0, np.sin(t), np.cos(t)]) for t in np.linspace(0, 2 * np.pi, sides, endpoint=False)]
		out += [np.stack([middle, ring[k], ring[(k + 1) % sides]]) for k in range(sides)]
	return np.array(out)


def posed(model, joints, drives, images, owner=None):
	glow = discs(DOCUMENT)
	return [p for p in plain(model, joints, drives, images, owner) if p[3] != "burner"] + [("burner", glow, np.broadcast_to(np.array(stages.FLAT["burner"]), glow.shape).copy(), "burner", None)]


stages.posed = posed

if __name__ == "__main__":
	DOCUMENT = json.loads(Path(sys.argv[2]).read_text())
	stages.build(*sys.argv[1:5])
