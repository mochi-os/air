# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The named points of the ship the photo match compares (photos.json, by
# tools/verify/photos.py): where the build puts each corner, opening and mark
# the photos were marked at, worked out from the facts as the build does. One the
# built plating does not reach within SLACK fails.
#
# usage: python3 -I landmarks.py MODEL.glb FEATURES.json
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import model as verify  # noqa: E402
import arms  # noqa: E402
import houses  # noqa: E402
import ship as S  # noqa: E402
import walls  # noqa: E402
from check import distance  # noqa: E402

L = S.L
SLACK = 0.1   # metres from where the facts put a point to the built surface
PAINTED = ("flight_circle", "stem_band", "transom_band")
INSIDE = ("sampson", "satcom", "dome_uptake", "phalanx", "uptake_ring", "hangar_door_foot")   # a middle, not a place on the plating


def corners():
	# Each point to starboard or on the centreline, by name: [x, y, z]
	out = {}
	x, y, z = L["hull"]["knuckle"][0]
	out["bow_tip"] = (x, y, 0)
	# the box round the silo, and the breakwater
	x0, y0, z0, x1, y1, z1 = L["silo"]["foot"]
	out["box_foot_fore"], out["box_foot_aft"] = (x0, y0, z0), (x1, y1, z1)
	x0, y0, z0, x1, y1, z1 = L["silo"]["top"]
	out["box_top_fore"], out["box_top_aft"] = (x0, y0, z0), (x1, y1, z1)
	out["breakwater_front"], out["breakwater_end"] = L["breakwater"]["top"][1], L["breakwater"]["top"][3]
	# the house's foremost and aftermost feet on the deck's edge
	out["house_fore"] = L["side"]["fore"]["foot"]
	x, y, _ = L["side"]["hangar"]
	out["house_aft"] = (x, y, S.wall(x, y))
	# the domes, by the middles marked: of the whole height for the two satellite ones
	ball, d = L["mast"]["dome"], L["domes"]
	out["sampson"] = (ball["at"], ball["top"] - ball["wide"][1], 0)   # where a circle laid on its upper half has its middle
	x, z = d["side"]["at"]
	out["satcom"] = (x, d["side"]["wide"][0], z)
	x, z = d["aft"]["at"]
	out["dome_uptake"] = (x, (d["aft"]["top"] + d["aft"]["stand"][0]) / 2, z)
	# each Phalanx's radome, where its cap begins
	m = next(m for m in arms.mounts() if m["name"] == "cannon_starboard")
	out["phalanx"] = (m["pivot"][0], m["pivot"][1] + arms.PHALANX["flanges"][1] + 0.32, m["pivot"][2] + 0.3)
	f = walls.wall("funnel side")
	out["badge"] = f.at(*houses.spot("funnel side", f, -1.62, 16.63), L["badge"]["proud"])
	x, z, r = L["exhausts"]["large"]
	out["uptake_ring"] = (x, float(np.interp(x, *np.transpose(sorted((x, y) for x, y, _ in L["funnel"]["top"])))), z)
	x, y = L["middle"]["pole"]["tip"]
	out["mast_tip"] = (x, y + 0.1, 0)   # the tube stands a little over the pole's own top
	y = L["after"]["stub"]["top"]
	out["horn"] = (S.hangar_x(y), y, S.wall(S.hangar_x(y), y) - 0.05)
	# her fairleads' middles, on her side
	for name, (x, y, _) in zip(("fore", "middle"), L["bow"]["fairleads"]):
		out["fairlead_" + name] = (x, y, S.side(x, y))
	x, y, _ = L["quarter"]["fairlead"]
	out["fairlead_aft"] = (x, y, S.side(x, y))
	(z0, y, _), (z1, _, _) = L["stern"]["bells"]
	out["transom_fairlead"] = (S.transom_x(y), y, (z1 - z0) / 2)
	x, y = L["hull"]["transom"]["deck"]
	out["stern_deck"] = (x, y, S.edge(x)[1])
	return out


def door():
	# The hangar's opening, which stands to starboard of the middle
	port, starboard, low, high = L["hangar"]["door"]
	x = S.hangar_x
	return {"hangar_door_top_port": (x(high), high, port), "hangar_door_top_starboard": (x(high), high, starboard), "hangar_door_foot_port": (x(low), low, port), "hangar_door_foot_starboard": (x(low), low, starboard)}


def marks():
	# The painted ones
	out, deck = {}, L["hull"]["transom"]["deck"][1]
	x, z, _ = L["marks"]["deck"]["circle"]
	out["flight_circle"] = (x, S.edge(x)[0], z)
	y = S.BAND(70.4)
	out["stem_band"] = (S.stem_x(y) if hasattr(S, "stem_x") else 70.47, y, 0)
	y = S.BAND(-75)
	out["transom_band"] = (S.transom_x(y), y, S.side(S.transom_x(y), y))
	return out


def landmarks():
	out = {}
	for name, p in {**corners(), **marks()}.items():
		for side, way in ((("", 1),) if abs(p[2]) < 0.2 else (("_starboard", 1), ("_port", -1))):
			out[name + side] = np.array(p, float) * (1, 1, way)
	return {**out, **{n: np.array(p, float) for n, p in door().items()}}


def lost(parts, found):
	# Those the built model has nothing near: [name, how far off]
	places = np.concatenate([parts[n] for n in ("hull", "house", "decks", "fittings")])
	names = [n for n in found if not n.startswith(PAINTED + INSIDE)]
	away = distance([found[n] for n in names], places)
	return [(n, float(d)) for n, d in zip(names, away) if d > SLACK]


def main():
	found = landmarks()
	off = lost(verify.Model(sys.argv[1]).parts(), found)
	for name, away in off:
		print(f"{name}: the model has nothing within {SLACK} m of {found[name].round(2).tolist()}, only {away:.2f} m off")
	Path(sys.argv[2]).write_text(json.dumps({"landmarks": {n: {"at": [round(float(v), 4) for v in p], "node": "hull"} for n, p in found.items()}, "curves": {}}, indent="\t") + "\n")
	return bool(off)


if __name__ == "__main__":
	sys.exit(main())
