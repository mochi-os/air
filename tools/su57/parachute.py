# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Su-57's two braking parachutes (claude/plans/air-su57.md). They are crosses of the J-20's make,
# whose builder (tools/j20/parachute.py) lays them out here; what differs is facts.json's "parachute": one strip of each is pale
# and the other's two arms orange, and they are smaller and hang further back. numpy and Pillow.
#
# usage: python3 -B parachute.py OUT.glb OUT.json
import importlib.util
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import numpy as np

HERE = Path(__file__).resolve().parent
C = json.loads((HERE / "facts.json").read_text())["parachute"]
spec = importlib.util.spec_from_file_location("crosses", HERE.parent / "j20" / "parachute.py")
crosses = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crosses)


def parted():
	# The cross with the arms to either side cut from its middle, on the second half of the sheet
	points, faces, places = crosses.FLAT, crosses.FACES, crosses.PLACES
	aside = np.abs(points[faces][:, :, 1].mean(1)) > crosses.HALF
	used = np.unique(faces[aside])
	copy = np.full(len(points), -1)
	copy[used] = len(points) + np.arange(len(used))
	faces = np.where(aside[:, None], copy[faces], faces)
	points = np.concatenate([points, points[used]])
	places = np.concatenate([places * [0.5, 1], places[used] * [0.5, 1] + [0.5, 0]])
	kept, faces = np.unique(faces, return_inverse=True)
	return points[kept], faces.reshape(-1, 3), places[kept]


def painted(inside):
	halves = []
	for tone in ("pale", "orange"):
		crosses.CLOTH = C["colours"][tone]
		halves.append(crosses.painted(inside))
	return np.concatenate(halves, 1)


crosses.C = {**crosses.C, **{k: C[k] for k in ("reach", "rope", "strap", "canopies", "bag")}}
crosses.PANEL, crosses.ROPE, crosses.STRAP = C["panel"], C["rope"], C["strap"]
crosses.FLAT, crosses.FACES, crosses.PLACES = parted()
crosses.SEAM, crosses.PALE, crosses.LINE, crosses.BAG = (C["colours"][k] for k in ("tape", "stitching", "line", "orange"))
crosses.SHEETS |= {"parachute_inside": lambda: painted(True), "parachute_outside": lambda: painted(False), "parachute_line": lambda: crosses.plain(crosses.LINE, 1), "parachute_strap": lambda: crosses.plain(crosses.LINE, 3, 6),
	"parachute_tape": lambda: crosses.plain(crosses.SEAM, 2), "parachute_bag": lambda: crosses.plain(crosses.BAG, 4)}

assembled = crosses.assembled


def rooted(shape):
	# with the end of their rope, from inside the well they leave to its lip
	parts = assembled(shape)
	start, end = (np.array(p, float) for p in C["root"])
	points, faces, places = crosses.webbing([(start, end)], *crosses.C["webbing"])
	strap = parts["parachute_strap"]
	points = crosses.fallen(points) if shape == crosses.GROUND else points
	parts["parachute_strap"] = (np.concatenate([strap[0], points]), np.concatenate([strap[1], faces + len(strap[0])]), np.concatenate([strap[2], places]))
	return parts


crosses.assembled = rooted

if __name__ == "__main__":
	count = crosses.written(sys.argv[1])
	layout = crosses.layout()
	Path(sys.argv[2]).write_text(json.dumps(layout, indent="\t") + "\n")
	print(f"{count} triangles; {layout}")
