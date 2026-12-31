# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-22A's distant stages, by the F/A-18C's scripts: this poses the painted build gear up and gear down and cuts it into
# coloured parts (../fa18c/stages.py), which ../fa18c/decimate.py collapses in Blender and ../fa18c/farcheck.py holds to the jet.
#
# usage: python3 -I far.py MODEL.glb POINTS.json PARTS.glb POSE.json
#        blender -b --factory-startup --python-exit-code 1 -P ../fa18c/decimate.py -- PARTS.glb FAR.glb
#        python3 -I ../fa18c/farcheck.py -v FAR.glb POSE.json
import importlib.util
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("stages", HERE.parent / "fa18c" / "stages.py")
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)

GEAR = ("gear.nose", "gear.main", "gear.doors")     # what the F/A-18C drives as one
WITHIN = ("cockpit", "pilot")     # nodes under the canopy, which wear its dark tint: their finishes are shared with parts outside
LENSES = ("lamp", "lights", "red", "green")
SHUT = ("bay_", "gun_door", "receptacle_", "intake_bypass_")     # nodes that only a jet near enough to be drawn whole opens
DUCT = (4.7, 0.5)      # metres: white this far forward and this far out is an intake's, which shows from ahead
plain = stages.posed


def posed(model, joints, drives, images, owner=None):
	drives = {k: v for k, v in drives.items() if k != "gear"} | ({k: drives["gear"] for k in GEAR} if "gear" in drives else {})
	whole = plain(model, joints, drives, images, owner)
	# a stage's triangles are so few that one corner landing on a lens, or on the white within a shut bay or an empty well, would whiten
	# a square metre of wing: those wear the paint round them
	paint = np.median(np.concatenate([c.reshape(-1, 3) for _, _, c, wears, _ in whole if wears == "paint"]), axis=0)

	def worn(name, tris, colours, wears):
		if name.startswith(WITHIN):
			return np.broadcast_to(stages.TINT, colours.shape).copy()
		colours = np.array(colours, float)
		if wears in LENSES or wears == "fitting" and name.startswith(SHUT):
			colours[:] = paint
		elif wears == "fitting" and name == "airframe":
			middle = tris.mean(1)
			colours[(middle[:, 0] < DUCT[0]) | (np.abs(middle[:, 2]) < DUCT[1])] = paint
		return colours

	return [(name, tris, worn(name, tris, colours, wears), wears, store) for name, tris, colours, wears, store in whole]


stages.posed = posed

if __name__ == "__main__":
	stages.build(*sys.argv[1:5], stages.STOWED)      # with the gear up its shut doors' skins alone show, which wear the paint
