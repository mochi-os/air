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
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import model as verify  # noqa: E402
import ship as S  # noqa: E402
from check import distance  # noqa: E402

L, F = S.L, S.F
SLACK = 0.1   # metres from where the facts put a point to the built surface
PAINTED = ("bow_figure", "stern_figure", "line_", "landing_circle")
INSIDE = ("dome_after", "masthead", "transom_hole")   # a middle, not a place on the plating


def skin(x, y):
	# Her side at a height, above the knuckle or under it
	return S.side(x, y) if y > S.KNUCKLE(x)[0] else S.flare(x, y)


def corners():
	# Each point to starboard or on the centreline, by name: [x, y, z]
	out, house, roof = {}, F["house"], F["roof"]
	# the bridge
	y, x0, z0, x1, z1 = house["sill"]
	out["bridge_corner_top"], out["bridge_sill_aft"] = (x0, y, z0), (x1, y, z1)
	y, x0, z0, x1, z1 = house["eave"]
	out["bridge_eave_fore"], out["bridge_eave_aft"] = (x0, y, z0), (x1, y, z1)
	# the cover's upper outer corners over a fore radar
	(a, b, *_), (_, y, back) = L["roofs"]["fore"], L["faces"]["roof"]["fore"]
	out["roof_box_top_fore"], out["roof_box_top_aft"] = ((x - back / math.sqrt(2), y, z - back / math.sqrt(2)) for x, z in (a, b))
	y, x0, z0, x1, z1 = house["foot"]
	out["roof_box_foot_fore"], out["roof_box_foot_aft"] = (x0, y, z0), (x1, y, z1)
	y, x0, z0, x1, z1 = F["platform"]["top"]
	out["platform_fore"], out["bridge_corner_foot"] = (x0, y, z0), (x1, y, z1)
	# its wings
	y, x0, x1, z = F["wing"]["knuckle"]
	out["wing_1"], out["wing_2"] = (x0, y, z), (x1, y, z)
	y, x0, x1, z = F["wing"]["top"]
	out["wing_top_1"], out["wing_top_2"] = (x0, y, z), (x1, y, z)
	out["wing_foot_1"] = S.hull_corner(roof, F["fore"], 1, 0.0)
	x = S.meet(12.0, lambda x: S.side(x, roof), lambda z: S.aft_x(roof, z))
	out["wing_foot_2"] = (x, roof, S.side(x, roof))
	out["waist_fore"] = S.hull_corner(roof, F["waist"], -1, 0.0)
	# the radar faces' corners
	a = L["arrays"]
	for name, p in zip(("top_aft", "top_fore", "foot_fore", "foot_aft"), a["fore"]):
		out["array_fore_" + name] = p
	for name, p in zip(("top_inner", "top_outer", "foot_outer", "foot_inner"), a["aft"]):
		out["array_aft_" + name] = p
	for name, (x, y) in zip(("top_fore", "top_aft", "foot_aft", "foot_fore"), a["side"]):
		out["panel_" + name] = (x, y, S.side(x, y))
	# the mast
	for name, (y, x0, z0, x1, z1) in (("foot", L["mast"]["foot"]), ("top", L["mast"]["top"])):
		out["mast_fore_" + name], out["mast_aft_" + name] = (x0, y, z0), (x1, y, z1)
	out["mast_collar"], out["masthead"] = (L["mast"]["axis"], L["mast"]["cone"][-1][0], 0), (L["mast"]["axis"], L["mast"]["disc"][1], 0)
	# what stands out furthest at a yard's tip, the lamp's shelf below it
	x, y, z = L["yards"]["shelf"]
	out["yard"] = (x, y + 0.06, z + 0.1)
	# the funnels, the casing and the after house
	(x, y, z) = L["hood"]["top"][1]
	out["funnel_forward_aft"] = (x, y, z)
	fore, aft, y = L["casing"]["after"]
	out["funnel_after_fore"], out["funnel_after_aft"] = (fore, y, S.casing_side(y)), (aft, y, S.casing_side(y))
	y, x = L["casing"]["low"]
	out["casing_aft"] = (x, y, S.casing_side(y))
	x, y = L["casing"]["foot"]
	out["casing_aft_foot"] = (x, y, S.casing_side(y))
	low, high = L["after"]["house"]["foot"], L["after"]["house"]["top"]
	y, fore, aft, z = high
	out["deckhouse_fore"], out["deckhouse_aft"] = (fore, y, z), (aft, y, z)
	y = S.after_deck(low[3]) + L["decks"]["skirt"]   # where the deck's paint ends on its side, which is what shows
	out["deckhouse_fore_foot"], out["deckhouse_aft_foot"] = ((low[k] + (high[k] - low[k]) * (y - low[0]) / (high[0] - low[0]), y, low[3] + (high[3] - low[3]) * (y - low[0]) / (high[0] - low[0])) for k in (1, 2))
	y, _, x, z = L["after"]["intake"]["top"]
	out["pit_aft"] = (x, y, z)
	y, z, _, x = L["after"]["dome"]["levels"][1]
	out["dome_house_aft"] = (x, y, z)
	x, _, y, _, _ = L["domes"]["big"][0]
	out["dome_after"] = (x, y, 0)
	# the hull's edges
	x, y = S.top_line()[[b for _, b in S.top_line()].index(L["after"]["roof"])]
	out["waist_aft"] = (x, y, S.side(x, y))
	x, y, _ = L["after"]["hangar"]
	out["hangar_roof_aft"] = (x, y, S.side(x, y))
	out["stem_tip"] = (L["hull"]["stem"][0][1], L["hull"]["stem"][0][0], 0)
	# the plate round the stem: where its welds meet the knuckle, and the welds across it meet them
	for name, y in zip(("tip", "upper", "lower"), (S.KNOSE, *L["hull"]["plate"]["seams"])):
		out["stem_weld_" + name] = (S.crease(y), y, S.PLATE(y)[1])
	t = L["hull"]["transom"]
	x, y = t["deck"]
	out["transom_deck"] = (x, y, S.side(-89.05, y))
	x, y = t["knuckle"]
	out["transom_knuckle"] = (x, y, S.side(x, y))
	y = float(np.interp(-90, *np.transpose(L["draught"]["red"]["edge"])))
	out["transom_boot"] = (S.transom_x(y), y, S.flare(-88.1, y))
	z, y = L["openings"]["transom"]["oval"][1]
	out["transom_hole"] = (S.transom_x(y), y, z)
	# the mooring ports, the chocks under them and the lids
	o = L["openings"]
	for group, name in ((S.ports(1), "square"), (o["oval"], "hole")):
		for k, (x, y, *_) in enumerate(sorted(p for p in group if p[0] > 0)):
			out[f"{name}_fore_{k + 1}"] = (x, y, skin(x, y))
		for k, (x, y, *_) in enumerate(sorted(p for p in group if p[0] < 0)):
			out[f"{name}_aft_{k + 1}"] = (x, y, skin(x, y))
	fore, aft, z, y = L["cells"]["forward"]["coaming"]
	out["coaming_forward_aft"] = (aft + 0.05, y - 0.1, z - 0.05)   # the plinth's upper corner, as fittings.py bevels it
	return out


def single():
	# Those on one side only: the foremost mooring port to port, and the second anchor and its seat; and the anchor under the stem
	x, y, _ = S.ports(-1)[0]
	out = {"port_square_foremost": (x, y, -float(S.flare(x, y)))}
	b, (at, ways) = L["anchor"]["bower"], S.anchor("port")
	h, g, foot, top = b["crown"]
	(c, f) = b["fluke"][2]
	for name, place in (("tip_fore", (-c, f, 0)), ("tip_aft", (c, f, 0)), ("crown", (h + b["nub"][0], foot + 0.03, 0))):
		out["port_anchor_" + name] = at + ways @ place
	at, ways = S.anchor("stem")
	for side, way in (("starboard", 1), ("port", -1)):
		out["stem_anchor_tip_" + side] = at + ways @ (way * c, f, 0)
		out["stem_anchor_head_" + side], out["stem_anchor_foot_" + side] = (at + ways @ (way * h, foot, s * g) for s in (-1, 1))
	y, x = L["anchor"]["chin"]["front"][4]
	out["stem_anchor_chin"] = np.array((x, y, 0.0))
	feet, ring, middle, _ = S.bolster(np.radians([0, 90, 180, 270]))
	for name, a, b in zip(("fore", "head", "aft", "foot"), feet, ring):
		out["port_bolster_foot_" + name], out["port_bolster_ring_" + name] = a, b
	return out


def marks():
	# The painted ones
	m, d, out = L["marks"], L["draught"], {}
	deck = L["decks"]["flight"]
	for (x, _, z, _), name in zip(m["bars"], "ab"):
		out["line_" + name] = (x, deck, z)
	(x, z0, z1, _) = m["ticks"][1]
	out["line_c_starboard_inner"], out["line_c_starboard_outer"] = (x, deck, z0), (x, deck, z1)
	out["line_c_port_inner"], out["line_c_port_outer"] = (x, deck, -z0), (x, deck, -z1)
	out["landing_circle"] = (m["circle"][0], deck, 0)
	height = lambda n: (n + 0.5 - 78) / 10
	for n in range(60, 95, 2):
		x = d["bow"][0]
		out[f"bow_figure_{n}"] = (x, height(n), S.flare(x, height(n)) if height(n) > S.BOOTED else S.under(x, height(n)))
	for n in (79, 91):
		out[f"stern_figure_{n}"] = (S.transom_x(height(n)), height(n), d["stern"][0])
	return out


def landmarks():
	out = {}
	for name, p in {**corners(), **marks()}.items():
		plain = abs(p[2]) < 1e-9 or name.startswith(("line_c", "stern_"))
		for side, way in ((("", 1),) if plain else (("_starboard", 1), ("_port", -1))):
			out[name + side] = np.array(p, float) * (1, 1, way)
	del out["square_fore_5_port"]   # it stands elsewhere on that side: single()
	return out | single()


def lost(parts, found):
	# Those the built model has nothing near: [name, how far off]
	places = np.concatenate([parts[n] for n in ("hull", "house", "fittings", "radar_masthead_turn")])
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
