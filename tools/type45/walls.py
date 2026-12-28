# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The flat walls of HMS Defender's houses by name, as faces to lay fittings on and
# as planes to read photos against. A name is the wall to starboard, or the one
# across her; a trailing "-" is its twin to port.
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

import masts
import ship as S
from kit import Side, band
from shape import Face

L = S.L


def _box(top, foot):
	# (fore, side, aft) corners of a box given as [y, fore x, aft x, fore z, aft z]
	(yt, f1, a1, *z1), (yb, f0, a0, *z0) = top, foot
	z1, z0 = z1 * 2 if len(z1) == 1 else z1, z0 * 2 if len(z0) == 1 else z0
	return {"fore": [(f0, yb, -z0[0]), (f0, yb, z0[0]), (f1, yt, z1[0]), (f1, yt, -z1[0])],
		"side": [(f0, yb, z0[0]), (a0, yb, z0[1]), (a1, yt, z1[1]), (f1, yt, z1[0])],
		"aft": [(a0, yb, -z0[1]), (a0, yb, z0[1]), (a1, yt, z1[1]), (a1, yt, -z1[1])]}


def _corners():
	out = {}
	f, m, a = L["funnel"], L["middle"], L["after"]
	(x0, y0, z0), (x1, y1, z1) = f["foot"]
	(x2, y2, z2), (x3, y3, z3) = f["top"]
	out["funnel side"] = [(x0, y0, z0), (x1, y1, z1), (x3, y3, z3), (x2, y2, z2)]
	out["funnel fore"] = [(x0, y0, -z0), (x0, y0, z0), (x2, y2, z2), (x2, y2, -z2)]
	out["funnel aft"] = [(x1, y1, -z1), (x1, y1, z1), (x3, y3, z3), (x3, y3, -z3)]
	boxes = {"base": (f["base"]["top"], f["base"]["foot"]), "house": (L["mast"]["house"]["top"], L["mast"]["house"]["foot"]), "pole": (m["pole"]["black"], m["pole"]["foot"]), "black": (m["pole"]["top"], m["pole"]["black"]), "tower": (a["tower"]["top"], a["tower"]["foot"]), "uptake": (a["uptake"]["top"], a["uptake"]["foot"])}
	h = m["house"]
	ends = lambda y: [S.middle_end(key, y) for key in ("fore", "aft")]
	row = lambda y: [y, *ends(y), *(S.middle_side(x, y) for x in ends(y))]
	boxes["middle"] = (row(h["high"]), row(h["side"][0]))
	for name, pair in boxes.items():
		out.update({f"{name} {k}": v for k, v in _box(*pair).items()})
	(y0, x0), (y1, x1) = a["block"]["front"]
	out["block fore"] = [(x0, y0, -8), (x0, y0, 8), (x1, y1, 6), (x1, y1, -6)]
	s = L["side"]["fore"]
	out["bridge fore"] = [(S.fore_x(y), y, z) for y, z in ((7.07, -9), (7.07, 9), (11.7, 4), (11.7, -4))]
	out["bridge facet"] = [s["apex"], s["head"], s["facet"]]
	return out


CORNERS = _corners()
MIDDLE = {"funnel": -1.6, "base": 0.0, "house": 12, "pole": -15.5, "black": -15.5, "tower": -28.3, "uptake": -33.7, "middle": -17.2, "block": -40, "bridge": 18}


def wall(name, x=0.0, y=9.0):
	# The wall as a face. "side" is her own leaning side or hull, read at (x, y)
	port = name.endswith("-")
	name = name.rstrip("-")
	if name == "side":
		assert not port, "make it to starboard and mirror it"
		return Side(x, y)
	if name == "hangar":
		return S.hangar_face()
	if name == "stern":
		x_, top = L["hull"]["transom"]["deck"]
		return Face((x_, top, 0), (-1, -L["hull"]["transom"]["lean"], 0))
	if name.startswith("mast "):
		face = masts.facet(name[5:], y)
		corners = [face.at(-1, -1), face.at(1, -1), face.at(1, 1), face.at(-1, 1)]
		inside = np.array([15.7, y, 0])
	else:
		corners = [np.array(p, float) for p in CORNERS[name]]
		inside = np.array([MIDDLE[name.split()[0]], 13.0, 0])
	if port:
		corners = [p * S.PORT for p in corners]
		inside = inside * S.PORT
	o = np.mean(corners, axis=0)
	n = np.cross(corners[1] - corners[0], corners[2] - corners[0])
	return Face(o, n if n @ (o - inside) > 0 else -n)


def plane(name, x=0.0, y=9.0):
	f = wall(name, x, y)
	o = f.at(0, 0)
	return [*map(float, f.normal), float(f.normal @ o)]


def lengthwise(name):
	# Whether places along it are told by x (a side) or by z (a front or a back)
	return not any(k in name for k in ("fore", "aft", "front", "back", "hangar", "facet", "stern")) or name.rstrip("-") in ("mast fore", "mast aft")
