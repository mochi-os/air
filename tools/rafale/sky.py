#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The built jet's outline against the sky of the solved photos (photos.json), by the shared check
# (verify/skyline.py): writes the catalogue it reads and the cameras in the model's frame, then runs it.
#
#	python3 sky.py MODEL.glb POINTS.json OUT_DIR [--only ID,ID] [--jobs N]
import json, subprocess, sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parent / "verify"
sys.path.insert(0, str(VERIFY))
import camera  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
# What each photo shows. gear: down or not; clear: blue sky and nothing else beyond the jet; seats: 2 a two-seater, whose
# canopy and spine are not ours; bare: no stores but at the wingtips; below: the share of the picture's height the ground,
# its trees and its buildings begin at; hide: other things beyond the jet, polygons in shares of the picture's width and
# height. Left out: ex-IN8468424 (trees behind it), ex-FR24a (its shelter), ex-FR640 (a green sky), ex-FR617 (dark cloud)
PHOTOS = {
	"ex-FR118IS": {"gear": 1, "below": 0.44},
	"ex-FR30GE": {"gear": 1, "below": 0.42, "hide": [[(0.05, 0.1), (0.36, 0.1), (0.36, 1), (0.05, 1)], [(0.76, 0.25), (1, 0.25), (1, 1), (0.76, 1)]]},
	"ex-FR4GX": {"gear": 0, "bare": True, "hide": [[(0, 0), (1, 0), (1, 0.455), (0, 0.455)]]},
	"ex-IN025": {"gear": 1, "clear": True, "below": 0.53},
	"ex-FR118GD": {"gear": 1, "bare": True},
	"ex-FR118GLc": {"gear": 1, "below": 0.45},
	"ex-IN028b": {"gear": 1, "below": 0.8},
	"ex-INamb1": {"gear": 1, "seats": 2, "below": 0.5},
	"ex-FR24b": {"gear": 1, "seats": 2, "below": 0.2, "hide": [[(0, 0), (0.4, 0), (0.4, 1), (0, 1)]]},
	"ex-IN8468333": {"gear": 1, "below": 0.36, "hide": [[(0, 0.3), (0.24, 0.3), (0.24, 1), (0, 1)]]},
	"ex-FR130": {"gear": 1, "canopy": 1, "below": 0.64, "hide": [[(0.62, 0.38), (0.82, 0.38), (0.82, 0.66), (0.62, 0.66)]]},
	"ex-FR627": {"gear": 0, "hide": [[(0, 0), (0.52, 0), (0.52, 1), (0, 1)]]},
	"ex-FR4IU": {"gear": 0, "bare": True},
	"ex-IN028a": {"gear": 1, "below": 0.64},
	"ex-IN204c": {"gear": 1, "clear": True, "seats": 2, "below": 0.5},
	"ex-FR4IRa": {"gear": 0, "bare": True},
	"ex-FR4GH": {"gear": 1, "bare": True},
	"ex-FR155": {"gear": 0, "clear": True, "seats": 2, "bare": True, "hide": [[(0.56, 0.14), (1, 0.38), (1, 0.52), (0.56, 0.2)], [(0.53, 0.72), (1, 0.93), (1, 1), (0.9, 1), (0.53, 0.78)]]},
	"ex-FR113IW": {"gear": 0, "bare": True},
	"ex-FR30SJ": {"gear": 0, "clear": True, "seats": 2, "bare": True},
	"ex-FR113IY": {"gear": 1, "clear": True, "bare": True},
}
ORIGIN = np.array([9.05, -0.08, 0.0])     # the radome's tip in the model's frame, metres (build.py ORIGIN)
ROUND = [{"centre": [-300, -260, 0], "size": [4200, 620, 900]}]     # a missile or bomb on its pylon, millimetres from the mount: along, up, outboard
KINDS = {"round": ROUND, "tip": [{"centre": [-200, 0, 60], "size": [3700, 420, 420]}], "tank": [{"centre": [-300, -550, 0], "size": [6400, 1100, 950]}]}
STATIONS = {"1": "tip", "3": "round", "4": "tank", "5": "round", "8": "tank", "10": "round", "11": "tank", "12": "round", "14": "tip"}
SKYLINE = {
	"stretch": 500, "axis": 300, "label": "s", "tolerance": 25, "sides": ["port", "starboard"], "sectored": ["body"], "horizon": 1.5,
	"solid": ["paint", "wing", "fitting", "tank", "stores"],
	"families": [["rudder", ["rudder"]], ["canard", ["canard_"]], ["elevon", ["elevon_"]], ["slat", ["slat_"]], ["wing", ["wing_", "rail_"]], ["nozzle", ["nozzle_"]], ["gear", ["gear_", "hook"]],
		["cockpit", ["cockpit", "pilot"]], ["canopy", ["canopy"]], ["store", ["pylon_", "tank_", "launcher_", "ejector_"]]],
	"moving": ["rudder", "canard", "elevon", "slat", "nozzle", "gear", "cockpit", "canopy"],
	"stances": {"gear": "down", "canopy": "open"},
	"variants": {"two-seat": {"about": "the two-seater's longer canopy and the spine behind it", "families": ["canopy", "cockpit"], "stretch": [2300, 8600], "above": 650}},
}


def catalogue(solved):
	photos = {}
	for name, seen in PHOTOS.items():
		pose = {"gear": seen["gear"]} | ({"canopy": seen["canopy"]} if "canopy" in seen else {})
		entry = {"file": solved[name]["file"], "pose": pose, "ground": False, "use": "measure"}
		if seen.get("clear"):
			entry["clear"] = True
		if seen.get("seats") == 2:
			entry["variant"] = "two-seat"
		if seen.get("bare"):
			entry["stores"] = {station: None for station, kind in STATIONS.items() if kind != "tip"}
		with Image.open(HERE / "references" / entry["file"]) as image:
			wide, high = image.size
		hide = list(seen.get("hide", [])) + ([[(0, seen["below"]), (1, seen["below"]), (1, 1), (0, 1)]] if "below" in seen else [])
		if hide:
			entry["masks"] = [[[round(x * wide), round(y * high)] for x, y in shape] for shape in hide]
		photos[name] = (entry, (wide, high))
	frame = {"names": ["station", "height", "out"], "unit": 0.001, "symbol": "mm", "plural": "millimetres", "origin": [9050, 80, 0], "axes": [[-1, 0, 0], [0, 1, 0], [0, 0, 1]], "mirror": "out"}
	return {"frame": frame, "mirror": ["_left", "_right"], "subject": "aircraft", "gate": {"edge": 50, "sigmas": 3, "floor": 25, "field": 0, "rms": 15.0}, "skyline": SKYLINE,
		"stores": {"kinds": KINDS, "load": STATIONS}, "photos": {name: entry for name, (entry, _) in photos.items()}}, {name: size for name, (_, size) in photos.items()}


def cameras(solved, book, sizes):
	# each camera moved from the solve's frame, the radome's tip its origin, to the model's
	# (no field is too narrow to judge by: the photos were solved together, so their shared points fix each depth)
	out = []
	for name, entry in book["photos"].items():
		view = np.array(solved[name]["camera"], float)
		view[4:7] -= camera.rotation(view[1:4]) @ ORIGIN
		out.append({"photo": name, "file": entry["file"], "size": list(sizes[name]), "camera": view.tolist(), "pose": entry["pose"],
			"field": round(float(np.degrees(2 * np.arctan(max(sizes[name]) / 2 / view[0]))), 2), "rms": 1.0})
	return out


def main():
	model, points, folder, *rest = sys.argv[1:]
	folder = Path(folder).resolve()
	folder.mkdir(parents=True, exist_ok=True)
	solved = json.loads((HERE / "photos.json").read_text())["photos"]
	book, sizes = catalogue(solved)
	(folder / "catalogue.json").write_text(json.dumps(book, indent="\t") + "\n")
	(folder / "cameras.json").write_text(json.dumps(cameras(solved, book, sizes), indent="\t") + "\n")
	link = folder / "references"
	if not link.is_symlink():
		link.symlink_to(HERE / "references")
	return subprocess.call([sys.executable, "-I", str(VERIFY / "skyline.py"), str(folder / "catalogue.json"), model, points, str(folder / "cameras.json"), str(folder / "sheets"), *rest])


if __name__ == "__main__":
	sys.exit(main())
