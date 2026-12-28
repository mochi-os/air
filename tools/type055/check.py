# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The checks on the built model and its points file: the ones any ship takes
# (../shipcheck.py), and her own: the sizes in facts.json measured back off the
# exported triangles, her launch cells and the openings in her side. Each check
# gives rows of (what, held, what was measured). test_check.py breaks each in turn.
#
# usage: python3 -I check.py MODEL.glb POINTS.json
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "verify")]   # run with -I, which leaves the script's own folder off the path
import model as verify  # noqa: E402
import ship as geometry  # noqa: E402
import seams  # noqa: E402
import shipcheck  # noqa: E402
from shipcheck import ahead, compass, distance, held, shot, struck, within  # noqa: E402, F401

FACTS = json.loads((HERE / "facts.json").read_text())
L = FACTS["layout"]
WORDS = {"bridge", "machinery", "hangar", "steering", "operations", "communications"}   # what a region may hold beside named things
SHEETS = {"hull", "deck", "house", "fittings", "mounts", "marks"}
PLAIN = {"glass", "lights", "net", "rail"}
DECOYS = [f"decoy_{place}_{side}" for place in ("forward", "aft") for side in ("port", "starboard")]
MOUNTS = ["gun", "cannon", "launcher", *DECOYS]
SEAMS = 80   # sides another plate's corner may lie along: 68 stay so, each corner less than 0.3 mm off, 841 before they were sealed. Drawn as a graphics card
	# does from 60 places each, 4 to 40 m off, they let 14 pixels in 125,000 through, where the 841 let 4,916 in 2.3 million
# Every moving part and the node it rides on
JOINTS = {**{f"{m}_train": "hull" for m in MOUNTS}, **{f"{m}_elevation": f"{m}_train" for m in MOUNTS},
	"cannon_dish_elevation": "cannon_train", "cannon_sight_elevation": "cannon_train", **{f"radar_{r}_turn": "hull" for r in ("mast", "masthead", "hangar")},
	**{f"{door}_{side}": "hull" for door in ("hangar", "boat", "torpedo") for side in ("port", "starboard")},
	**{f"{part}_{side}{turn}": "hull" for part, turn in (("propeller", "_turn"), ("rudder", ""), ("stabiliser_forward", ""), ("stabiliser_aft", "")) for side in ("port", "starboard")}}

# What was guessed, by its text in facts.json: (how many times it says so, what and why)
GUESSES = {
	"about": (1, "says what the notes mean by a guess; none of its own"),
	"layout.hull.note": (2, "how the plate rolled round the stem narrows below y 3.3, and where the narrower one's weld runs below y 2.8: no photo of her sees them"),
	"layout.foredeck.note": (1, "the ventilator on the far side of the gun: seen only from above"),
	"layout.below.note": (5, "her form under water, her shafts, propellers and rudders: no photo shows her out of it aft of the bow; held to the keel, the slipway posts, the fins' roots and a displacement of 12,500-13,000 t; that the after fins are the forward ones' twins; the propellers' blades, hand and rate, after the Arleigh Burke's; the rudders' and fins' travel and pace"),
	"layout.decks.note": (2, "the foredeck's camber, 80 mm: no view runs level along it; and that the deck's paint runs up the walls on the foredeck as it does on the others"),
	"layout.bays.note": (1, "what stands behind the boats' shutters and the torpedoes' doors: no picture found shows one open"),
	"layout.openings.outlets.note": (1, "the pipe ends down her port side but for the bow's low row, taken as the starboard's"),
	"layout.casing.note": (1, "how deep the after funnel's mouths and the uptakes are: seen only from above"),
	"layout.after.note": (1, "the depth of the pit abaft the dome house, seen only from above, and how high a round cover beside the dome stands"),
	"layout.hangar.note": (1, "the hangar's inside: seen only through the open port door"),
	"layout.cells.note": (1, "what a launch cell's lid lies over, and the lid's inside: every photo shows them shut"),
	"layout.gun.note": (1, "the 130 mm gun's travel: no source gives it"),
	"layout.cannon.note": (3, "the 30 mm gun's travel: no source gives it; the back of its drum, which no photo shows; and the housing between its boxes, its dish's yoke and its frame, sized beside the measured parts in photos without a camera"),
	"layout.launcher.note": (2, "the HQ-10 launcher's travel: no source gives it; how far forward its arms' inner part runs, which no photo sees"),
	"layout.decoys.note": (3, "the decoy launchers' travel: no source gives it; the lamp on the base's far corner, one across from the one the photos show; the breadth of the round-headed case, seen edge on only"),
	"layout.rafts.note": (1, "the rafts' cradles: hidden by the bulwark and the lashings"),
	"layout.plating.note": (1, "the butts by the water and on the flight deck's side: no photo is near and square enough to read them"),
	"layout.flight.note": (1, "how long the bent vents' heads are along her: the one photo looks along them"),
	"layout.panels.note": (1, "that the flush door low in her side is the torpedo tubes': nothing names it, and no photo shows it open"),
	"layout.draught.note": (1, "the port side's figures amidships, taken as the starboard's"),
	"layout.anchor.note": (1, "how deep the anchor's pocket goes: black in every photo"),
	"layout.anchor.bower.note": (1, "the anchors' backs, which lie against the hull"),
	"layout.waist.note": (1, "what stands under the hood of the winches in the waist, and what holds it"),
	"layout.roofs.note": (4, "the heights of the case and the vent by the leaning whip, which only the plan shows; the heights of roof fittings no side view reaches, those behind the bulwark by the forward funnel among them; and what stands behind the bridge front's parapet, below its edge"),
	"layout.faces.note": (2, "doors and lamps on the faces neither quayside photo sees"),
	"layout.faces.platform.note": (1, "the feet of the small doors on the gun platform's side: hidden by people in the photos"),
	"layout.hood.note": (1, "how far down the forward funnel's uptakes go below their plate: black in every photo"),
	"layout.regions.note": (3, "her arrangement below decks, the aerials' rates, and where the side and stern lights stand: no source gives any of them"),
	"layout.mast.note": (1, "how the leads under the masthead's disc run"),
	"layout.yards.note": (1, "the grips, the leads' runs and the loop of spare cable on the yards: one photo shows them"),
	"layout.colours.note": (2, "the finishes no photo shows beside a known one"),
}


# --- the checks ---------------------------------------------------------------

def ship(model, points):
	return shipcheck.Ship(model, points, JOINTS, SHEETS, PLAIN, WORDS, 3, ("hull", "house"))


def check_muzzles(s):
	# Closer than any ship's: only the cannon's one muzzle, the middle of its ring of barrels, stands clear of the metal,
	# and nothing lies ahead of a muzzle as near its bore as the 130 mm barrel's own wall
	rows = shipcheck.check_muzzles(s)
	for m in s.points["mounts"]:
		if m["weapon"] != "gun_30":
			off = distance(m["muzzles"], s.model.parts()[m["elevation"]]).max()
			rows.append((f"{m['name']}: muzzles on their barrels' metal", off < 0.06, f"{off * 1000:.0f} mm"))
			way, up = compass(m["heading"], m["laid"]), np.array([0, 1.0, 0])
			side = np.cross(way, up) / np.linalg.norm(np.cross(way, up))
			p = np.concatenate([np.array(m["muzzles"]) + way * 0.03 + r * (side * math.cos(t) + np.cross(side, way) * math.sin(t)) for r in (0.055, 0.065, 0.074) for t in np.linspace(0, 2 * math.pi, 12, endpoint=False)])
			rows.append((f"{m['name']}: nothing of the barrel ahead of its muzzle", not struck(s.model.parts()[m["elevation"]], p, np.repeat(way[None], len(p), 0), 0.0).any(), f"{len(p)} rays"))
	return rows


def check_sizes(s):
	# facts.json's sizes, measured back off the model
	rows, part = [], s.parts

	def size(what, measured, fact, slack):
		rows.append((what, abs(measured - fact) <= slack, f"{measured:.3f} m, {fact:.3f} in the facts, within {slack}"))
	reach = lambda names, axis, side: float(max((side * part[n][..., axis]).max() for n in names) * side)
	size("length overall", reach(["hull"], 0, 1) - reach(["hull"], 0, -1), FACTS["overall"]["length"]["value"], 0.3)
	size("beam at the knuckle", 2 * reach(["hull"], 2, 1), 2 * max(k[2] for k in L["hull"]["knuckle"]), 0.02)
	size("keel", reach(["hull"], 1, -1), min(k[1] for k in L["below"]["keel"]), 0.02)
	size("lightning rod's head", reach(list(part), 1, 1), L["mast"]["rod"][2], 0.03)
	for name, y in (("waist", L["decks"]["waist"]), ("flight", L["decks"]["flight"])):
		x = {"waist": -33.4, "flight": -80.3}[name]
		d = np.concatenate([part["decks"], part["house"]])
		here = d[(d[..., 0].min(1) < x) & (d[..., 0].max(1) > x) & (np.abs(d[..., 2]).max(1) > 6) & (np.abs(d[..., 1] - y).max(1) < 0.5)]
		high = here[..., 1] - (L["decks"]["crown"] * (1 - (here[..., 2] / 9.55) ** 2) if name == "waist" else 0)   # over its camber
		size(f"{name} deck", float(np.median(high)) if len(here) else math.nan, y, 0.05)
	line, edge = (np.array(s.points["deck"][k]) for k in ("height", "outline"))
	level = lambda x: np.interp(x, *line[np.argsort(line[:, 0])].T)
	up = part["decks"][np.cross(part["decks"][:, 1] - part["decks"][:, 0], part["decks"][:, 2] - part["decks"][:, 0])[:, 1] > 0]
	mine = up[np.abs(up[..., 1] - level(up[..., 0])).max(1) < 0.3]
	inside = [(x, t * float(np.interp(x, *edge[:len(edge) // 2][::-1].T))) for x in np.linspace(*sorted(line[:, 0]), 9)[1:-1] for t in (-0.8, -0.3, 0.3, 0.8)]
	off = distance([(x, level(x), z) for x, z in inside], mine) if len(mine) else np.array([9.0])
	rows.append(("the flight deck a helicopter lands on: its height", off.max() < 0.03, f"{len(inside)} places, worst {off.max() * 1000:.0f} mm"))
	off = distance([(x, level(x), z) for x, z in edge], mine) if len(mine) else np.array([9.0])
	p = mine.reshape(-1, 3)
	short = max(abs(float(p[:, 0].min() - edge[:, 0].min())), abs(float(np.abs(p[p[:, 0] < edge[:, 0].max()][:, 2]).max() - np.abs(edge[:, 1]).max()))) if len(p) else 9.0
	rows.append(("the flight deck a helicopter lands on: its outline", off.max() < 0.1 and short < 0.1, f"worst {off.max() * 1000:.0f} mm; {short * 1000:.0f} mm short of the deck's ends"))
	for name, line, slack in (("knuckle", L["hull"]["knuckle"], 0.1), ("gunwale", L["hull"]["gunwale"], 0.06)):
		p = np.array([[x, y, z * side] for x, y, z in line for side in (1, -1)], float)
		off = distance(p, part["hull"])
		rows.append((f"{name} on the hull", off.max() < slack, f"worst {off.max() * 1000:.0f} mm at x {p[off.argmax()][0]:.0f}"))
	# the plate rolled round the stem: its welds, and how blunt she is just abaft its foremost point
	skin, worst = part["hull"], []
	for y in (8.6, 8.0, 7.0, 6.0, 5.4):
		cut = verify.cut(skin, (0, y, 0), (0, 1, 0)).reshape(-1, 3)
		cut = cut[cut[:, 0] > geometry.crease(y) - 0.2]
		stem = float(cut[:, 0].max())
		worst += [abs(stem - geometry.STEM(y)), distance([[geometry.crease(y), y, geometry.PLATE(y)[1] * side] for side in (1, -1)], skin).max()]
	rows.append(("the stem's plate lies where its welds run", max(worst) < 0.03, f"worst {max(worst) * 1000:.0f} mm"))
	nose = verify.cut(skin, (geometry.STEM(8.6) - 0.15, 0, 0), (1, 0, 0)).reshape(-1, 3)
	nose = sorted((y, abs(z)) for x, y, z in nose.tolist() if y < geometry.KNOSE)
	nose = 2 * float(np.interp(8.6, *zip(*nose))) if nose else math.nan
	rows.append(("the stem's head is blunt", 0.5 < nose < 0.75, f"{nose:.2f} m across, 0.15 m abaft its foremost point"))
	# openday-1647 sees her foredeck bare from the gun to the rails' meeting
	d = part["fittings"]
	d = d[(d[..., 0].min(1) > 65) & (d[..., 0].max(1) < 84.5) & (d[..., 1].max(1) > geometry.foredeck(75, 0) + 0.06) & (np.abs(d[..., 2]).max(1) < np.array([geometry.gunwale(min(v, geometry.BOW))[1] for v in d[..., 0].max(1)]) - 0.6)]
	rows.append(("her foredeck is bare ahead of the gun", not len(d), f"{len(d)} faces, the first at {d[0].mean(0).round(1).tolist() if len(d) else None}"))
	m = L["mast"]
	corners = [[x, m[k][0], z * side] for k in ("foot", "top") for x, z in ((m[k][1], m[k][2]), (m[k][3], m[k][4])) for side in (1, -1)]
	off = distance(corners, part["house"])
	rows.append(("mast's corners", off.max() < 0.03, f"worst {off.max() * 1000:.0f} mm"))
	g = L["gun"]
	size("gun's muzzle", reach(["gun_elevation"], 0, 1), g["barrel"][0], 0.02)
	size("gun house, after end", reach(["gun_train"], 0, -1), min(q[0] for q in g["side"]), 0.08)
	size("gun house, top", reach(["gun_train"], 1, 1), max(q[1] for q in g["side"]), 0.08)
	# at its after edge, where it is widest
	wide, y, lean, taper = g["width"]
	(x0, y0), (x1, y1) = g["side"][0], g["side"][-1]
	edge = (x1 - x0) * (y0 - y + 0.6) / (y0 - y1)
	size("gun house, width", 2 * float(np.abs(verify.cut(part["gun_train"], (0, y - 0.6, 0), (0, 1, 0))[..., 2]).max()), 2 * (wide + 0.6 * lean - taper * edge), 0.05)
	size("cannon's muzzles", reach(["cannon_elevation"], 0, 1), L["cannon"]["barrels"][0], 0.03)
	size("launcher's box, fore end", reach(["launcher_elevation"], 0, 1), L["launcher"]["box"][0], 0.1)
	for name, count in (("forward", FACTS["overall"]["cells"]["forward"]), ("after", FACTS["overall"]["cells"]["after"])):
		found = sum(c["group"] == "cells_" + name for c in s.points["cells"])
		rows.append((f"{name} cells", found == count, f"{found} of {count}"))
	h = s.points["hull"]
	half = np.array(h["waterline"]["half"])
	rows.append(("waterline read off the hull", h["waterline"]["stern"] < half[0][0] < half[-1][0] < h["waterline"]["stem"] and distance([[x, 0, z] for x, z in half], part["hull"]).max() < 0.02,
		f"{h['waterline']['stern']} to {h['waterline']['stem']}, half-breadth {half[:, 1].max():.2f}"))
	# the height her hull keeps water out to: each deck's, along her whole length, nowhere over her plating
	t = np.array(h["tight"])
	skin = part["hull"].reshape(-1, 3)
	over = [x for x, y in t if y > skin[np.abs(skin[:, 0] - x) < 2.5][:, 1].max() + 0.02]
	decks = [(-75, L["decks"]["flight"]), (-35, L["decks"]["waist"]), tuple(L["decks"]["bow"])]
	off = max(abs(float(np.interp(x, *t.T)) - y) for x, y in decks)
	rows.append(("tight up to her decks", (np.diff(t[:, 0]) > 0).all() and t[0][0] < h["waterline"]["stern"] and t[-1][0] > h["waterline"]["stem"] and not over and off < 0.05, f"worst {off:.2f} m; over her plating at {over}"))
	return rows


def stopped(fixed, before, c, n, right, bearing, elevation):
	# How many of three rays off a face meet something: one that leaves it forwards can only meet what reaches before it
	way = compass(bearing, elevation)
	starts = np.array([c + n * 0.06 + right * k for k in (-0.08, 0, 0.08)])
	near = ahead(before if way @ n >= 0 else fixed, starts, bearing, elevation)
	return int(struck(near, starts, np.repeat(way[None], 3, 0)).sum()) if len(near) else 0


def check_arrays(s):
	rows, fixed = [], s.whole
	normals = np.cross(fixed[:, 1] - fixed[:, 0], fixed[:, 2] - fixed[:, 0])
	normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-14)[:, None]
	middle = fixed.mean(1)
	for a in s.points["arrays"]:
		c, n = np.array(a["centre"]), np.array(a["normal"])
		off = distance([c], fixed[normals @ n > 0.99])[0]
		right = np.cross([0, 1.0, 0], n)
		right /= np.linalg.norm(right)
		up = np.cross(n, right)
		here = fixed[(np.abs((middle - c) @ n) < 0.02) & (normals @ n > 0.999) & (np.linalg.norm(middle - c, axis=1) < 4) & (np.abs((fixed - c) @ up).max(1) < a["height"] / 2 + 0.1)]
		q = here.reshape(-1, 3) - c
		wide, high = (np.ptp(q @ way) if len(q) else 0.0 for way in (right, up))
		# the flat of a big face lies inside its rounded edge, and its sides lean
		rows.append((f"{a['name']}: on its face", off < 0.02 and abs(np.linalg.norm(n) - 1) < 1e-3, f"{off * 1000:.0f} mm off it"))
		rows.append((f"{a['name']}: as large as its face", abs(high - a["height"]) < 0.45 and -0.45 < wide - a["width"] < 2.6, f"{a['width']} by {a['height']} m, the face {wide:.2f} by {high:.2f}"))
		before = fixed[((fixed - c) @ n).max(1) > 0]
		# three rays a hand's breadth apart, two of them stopped: a whip aerial standing in the way hides nothing from a radar
		wrong = [b for b, e in a["clear"] if stopped(fixed, before, c, n, right, b, e) > 1]
		rows.append((f"{a['name']}: sees along every line given", bool(a["clear"]) and not wrong, f"{len(a['clear'])} bearings; blocked {wrong[:6]}"))
	# a ship's radar turns from 5 times a minute to 60: a rate in degrees a second would lie far over
	rates = {r["name"]: (r.get("rate"), s.points["joints"][r["turn"]].get("rate")) for r in s.points["radars"] if r["turn"]}
	rows.append(("each radar's rate, its joint's too, in turns a minute", bool(rates) and all(a and a == b and 5 <= abs(a) <= 60 for a, b in rates.values()), f"{rates}"))
	return rows


def check_cells(s):
	rows, lids, cells = [], s.parts["lids"], s.points["cells"]
	p = np.array([c["position"] for c in cells])
	off = distance(p, lids)
	rows.append(("cells on their lids", off.max() < 0.02, f"worst {off.max() * 1000:.0f} mm"))
	long_, wide, _ = L["cells"]["lid"]
	apart = np.abs(p[:, None] - p[None]) + np.eye(len(p))[..., None] * 9
	over = ((apart[..., 0] < long_ - 0.03) & (apart[..., 2] < wide - 0.03) & (apart[..., 1] < 1)).any(1)
	rows.append(("no two lids overlap", not over.any(), f"{int(over.sum())}"))
	# the lid drawn on each cell lies on the copied one laid there (which is kept whole), and that swings clear of all but the lids beside it
	i, middle = s.model.index["cell_lid_strike"], np.array(s.points["lids"]["strike"]["middle"])
	lid = np.concatenate([t for t, _ in s.model.meshes[s.model.nodes[i]["mesh"]]])
	fixed = s.without("lids")
	fixed = fixed[(fixed[..., 1].max(1) > 7.8) & (np.abs(fixed[..., 2]).min(1) < 6)]
	laid, foul = 0.0, []
	for c in cells:
		turn = verify.rotation([0, 1, 0], math.radians(c["hinge"]))
		hinge = np.array(c["position"]) - turn @ middle
		if c["number"] in (1, 6, 8):
			drawn = lids[(np.abs(lids.mean(1) - c["position"])[:, (0, 2)] < (long_ / 2, wide / 2)).all(1)]
			laid = max(laid, distance(drawn.reshape(-1, 3)[::7], lid @ turn.T + hinge).max(initial=0.0 if len(drawn) else 9.0))
		for swing in (30, 60, c["open"]):
			q = lid[(np.linalg.norm(lid[..., (0, 1)], axis=2) > 0.2).all(1)].reshape(-1, 3)[::11] @ (turn @ verify.rotation([0, 0, 1], -math.radians(swing))).T + hinge
			box = fixed[(fixed.min(1) < q.max(0) + 0.05).all(1) & (fixed.max(1) > q.min(0) - 0.05).all(1)]
			if len(box) and distance(q, box).min() < 0.01:
				foul.append((c["group"], c["number"], swing))
				break
	# under each lid the first thing met is its well's cover
	up = fixed[np.cross(fixed[:, 1] - fixed[:, 0], fixed[:, 2] - fixed[:, 0])[:, 1] > 1e-6]
	shut = []
	for c in cells:
		x, y, z = c["position"]
		near = up[(up[..., 0].min(1) <= x) & (up[..., 0].max(1) >= x) & (up[..., 2].min(1) <= z) & (up[..., 2].max(1) >= z)]
		a, b, d = near[:, 0], near[:, 1], near[:, 2]
		part = lambda p, q: (q[:, 2] - p[:, 2]) * (x - p[:, 0]) - (q[:, 0] - p[:, 0]) * (z - p[:, 2])
		share = np.stack([part(b, d), part(d, a), part(a, b)], 1)
		in_ = (share >= -1e-5).all(1) | (share <= 1e-5).all(1)   # (on the line between two, by rounding in neither)
		held = np.maximum(share[in_] * np.sign(share[in_].sum(1))[:, None], 0)
		high = (held * near[in_][..., 1]).sum(1) / held.sum(1)
		block = L["cells"][c["group"].removeprefix("cells_")]["top"] - L["cells"]["proud"]
		if not len(high) or abs(high[high < y].max(initial=-9) - (block - L["cells"]["well"])) > 0.005:
			shut.append((c["group"], c["number"]))
	hidden, still = s.points.get("hidden"), set(s.model.index) - set(s.points["joints"])
	rows.append(("what the game hides is the lids drawn shut, a node and no joint", hidden == ["lids"] and "lids" in still, f"{hidden}"))
	rows.append(("the wells under the lids are open", not shut, f"{len(shut)}: {shut[:5]}"))
	rows.append(("the copied lid lies as the lids drawn", laid < 0.01, f"worst {laid * 1000:.1f} mm"))
	rows.append(("lids swing clear", not foul, f"{len(foul)}: {foul[:5]}"))
	return rows


def check_side(s):
	# What is set in her side lies on the plating there, both sides: nothing hangs off it or under it
	o, hull, all_ = L["openings"], s.parts["hull"], s.parts["fittings"]
	lost, off = [], []
	for name, places, reach in (("square", geometry.ports, 0.36), ("oval", lambda way: o["oval"], 0.4), ("outlet", lambda way: o["outlets"]["at"] + o["outlets"]["holes"], 0.07), ("scupper", lambda way: o["scuppers"], 0.06)):
		for side in (1, -1):
			for x, y, *_ in places(side):
				near = all_[(np.abs(all_[..., 0] - x) < reach).any(1) & (np.abs(all_[..., 1] - y) < reach).any(1) & (np.linalg.norm(all_.mean(1)[:, :2] - (x, y), axis=1) < reach) & (all_[..., 2] * side > 0.5).all(1)]
				skin = hull[(np.abs(hull[..., 0] - x) < 6).any(1) & (np.abs(hull[..., 1] - y) < 4).any(1) & (hull[..., 2] * side > 0.3).any(1)]
				if not len(near) or not len(skin):
					lost.append((name, x, y, side))
					continue
				gap = float(np.quantile(distance(near.reshape(-1, 3)[:: max(1, len(near) * 3 // 40)], skin), 0.25))   # (what lies against the plating is hidden, and may be gone)
				if gap > 0.08:
					off.append((name, x, y, side, round(gap, 2)))
	return [("every port, lead and outlet is there", not lost, f"{lost}"), ("each lies on the plating", not off, f"{off}")]


def check_shading(s):
	# A face joined to the wrong corners lies well off the way its corners are shaded: her own, all but flat or finely
	# curved, stay within 32 degrees of it
	wrong, model = [], s.model
	for node in model.nodes:
		for (t, _), n in zip(model.meshes[node["mesh"]], model.normals[node["mesh"]]) if node["mesh"] is not None else ():
			face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]).astype(float)
			size = np.linalg.norm(face, axis=1)
			along = (n * face[:, None]).sum(2).min(1) / np.maximum(size, 1e-12)
			wrong += [(node["name"], *t[k].mean(0).round(1).tolist()) for k in np.flatnonzero((along < 0.85) & (size > 0.008))]
	return [("each face lies the way it is shaded", not wrong, f"{len(wrong)}: {wrong[:4]}")]


def check_turned(s):
	# Two faces that meet along an edge face the same side of their surface: each runs along the edge the other way.
	# A face that runs the same way as its neighbours along two of its edges is turned inside out, and the game draws
	# nothing there. (Along one alone, it is where two solids stand edge to edge: with the hidden faces between them gone,
	# one face of each is left there, as where a shutter's slat stands on the next)
	wrong, single, count = [], 0, 0
	for node, t in s.model.parts().items():
		_, corner = np.unique(np.round(t.reshape(-1, 3) * 2e3).astype(np.int64), axis=0, return_inverse=True)
		a = corner.reshape(-1, 3)
		b, face = np.roll(a, -1, 1).ravel(), np.repeat(np.arange(len(t)), 3)
		a = a.ravel()
		_, edge, shared = np.unique(np.stack([np.minimum(a, b), np.maximum(a, b)], 1), axis=0, return_inverse=True, return_counts=True)
		pair = (shared[edge.reshape(-1)] == 2) & (a != b)
		order = np.argsort(edge.reshape(-1)[pair], kind="stable")
		two, up = face[pair][order].reshape(-1, 2), (a < b)[pair][order].reshape(-1, 2)
		size = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2
		count += len(two)
		alike = two[(up[:, 0] == up[:, 1]) & (size[two].min(1) > 1e-3)]
		edges = np.bincount(alike.ravel(), minlength=len(t))
		single += int((edges == 1).sum() // 2)
		wrong += [(node, *t[k].mean(0).round(1).tolist()) for k in np.flatnonzero(edges > 1)]
	return [("faces that meet are turned alike", count > 1000 and not wrong, f"{len(wrong)} faces of {count} edges, {single} edges between two solids: {wrong[:4]}")]


def check_below(s):
	# What moves under water: her propellers drive her ahead and stand where the points file has them, her rudders and
	# fins turn the way their drives say, and each hangs close under what carries it
	rows, joints, screws = [], s.points["joints"], s.points["hull"]["screws"]
	fixed = np.concatenate([s.parts["hull"], s.parts["appendages"]])

	def turned(name, corners):
		# Where places on a part go at the far end of its drive's positive side
		j, hinge = joints[name], s.place[name]
		return hinge + (corners - hinge) @ geometry.turn(j["axis"], math.degrees(j["keys"][-1][1])).T
	for side, hand in (("port", -1), ("starboard", 1)):
		name = f"propeller_{side}_turn"
		j, hinge, t = joints[name], s.place[name], s.parts[name]
		going = np.array(j["axis"], float) * np.sign(j["keys"][-1][1])
		middle = t.mean(1) - hinge
		face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
		off = middle - np.outer(middle @ j["axis"], j["axis"])
		blades = np.linalg.norm(off, axis=1) > L["below"]["screws"]["hub"] * 1.2
		size = np.maximum(np.linalg.norm(face, axis=1), 1e-12)
		# each face pushes the water it moves into along itself, and draws after it what it leaves
		push = (face * np.cross(going, middle)).sum(1) * -face[:, 0] / size
		share = push[blades].sum() / max(np.abs(push[blades]).sum(), 1e-9)
		rows.append((f"{name}: going ahead, its blades drive the water aft", blades.sum() > 100 and share > 0.8, f"{share:.2f} of it, over {int(blades.sum())} faces"))
		rows.append((f"{name}: its blades go outward over the top", going[0] * hand > 0.99, f"{going.round(3).tolist()}"))
		rows.append((f"{name}: a rate, whose sign says nothing", j.get("rate", 0) > 0, f"{j.get('rate')} turns a minute"))
		corner = t.reshape(-1, 3) - hinge
		wide = 2 * np.linalg.norm(corner - np.outer(corner @ j["axis"], j["axis"]), axis=1).max()
		gap = max(abs(wide - screws["diameter"]), abs(abs(hinge[2]) - screws["lateral"][0]))
		rows.append((f"{name}: as wide and as far out as the points file's screws", gap < 0.02, f"{gap * 1000:.0f} mm off"))
		# the middle of its shaft's forward end lies on the axis the points file turns it about
		along = corner @ j["axis"]
		fore = np.unique(corner[along > along.max() - 0.05].round(4), axis=0)
		off = float(np.linalg.norm((fore.min(0) + fore.max(0)) / 2 - np.array(j["axis"]) * along.max()))
		rows.append((f"{name}: its shaft runs true to its forward end", len(fore) > 8 and off < 0.002, f"{off * 1000:.1f} mm off its axis, {along.max():.1f} m along"))
	for name, axis, way, what in [(f"rudder_{side}", 2, -1, "its tail goes to port") for side in ("port", "starboard")] + [(f"stabiliser_{place}_{side}", 1, -1 if side == "port" else 1, f"its tail goes {'down' if side == 'port' else 'up'}") for place in ("forward", "aft") for side in ("port", "starboard")]:
		p = s.parts[name].reshape(-1, 3)
		tail = p[p[:, 0] < p[:, 0].min() + 0.5]
		went = float((turned(name, tail) - tail)[:, axis].mean() * way)
		rows.append((f"{name}: turned the way its drive says, {what}", went > 0.3, f"{went:.2f} m"))
		# its stock runs up through the plating, so places along its highest faces' edges, not their corners alone, are tried
		high = s.parts[name][np.argsort(-s.parts[name][..., 1].max(1))[:40]]
		edges = (high[:, None] + (np.roll(high, -1, 1) - high)[:, None] * np.linspace(0, 1, 9)[None, :, None, None]).reshape(-1, 3)
		gap = float(distance(np.unique(edges.round(3), axis=0), fixed).min())
		rows.append((f"{name}: hangs close under what carries it", gap < 0.12, f"{gap * 1000:.0f} mm"))
		rows.append((f"{name}: a pace", joints[name].get("pace", 0) > 0, f"{joints[name].get('pace')} degrees a second"))
	return rows


def lies(points, faces):
	# Whether each point (N, 2) falls in one of the triangles (T, 3, 2)
	out = np.zeros(len(points), bool)
	for t in faces:
		k = np.flatnonzero(~out & (points > t.min(0) - 1e-3).all(1) & (points < t.max(0) + 1e-3).all(1))
		if len(k):
			turn = [(b[0] - a[0]) * (points[k, 1] - a[1]) - (b[1] - a[1]) * (points[k, 0] - a[0]) for a, b in zip(t, np.roll(t, -1, 0))]
			out[k] = (np.min(turn, 0) > -1e-4) | (np.max(turn, 0) < 1e-4)
	return out


def check_marks(s):
	# What identifies each ship that wears this model lies wholly on the marks sheet, so that one picture turns her into
	# another: every point of a mark, as the painter draws it, is looked for on that sheet's faces, seen square on
	import paint
	own = s.model.parts(materials=("marks",))
	rows = [("the marks sheet on the hull, the flight deck and the port anchor's cone alone", set(own) == {"hull", "decks", "fittings"}, f"{sorted(own)}")]
	# and the cone, from its foot to its ring
	foot, ring, middle, way = geometry.bolster(np.linspace(0, 2 * np.pi, 60, endpoint=False))
	cone = own.get("fittings", np.zeros((0, 3, 3)))
	rim = np.concatenate([np.array(foot) * (1 - t) + np.array(ring) * t for t in (0.1, 0.5, 0.95)])
	gap = distance(rim, cone).max() if len(cone) else 9.0
	rows.append(("the port anchor's cone lies on that sheet, from the plating to its ring", gap < 0.03, f"{gap:.3f} m off"))
	where = L["marked"]
	for ship_, marks in paint.SHIPS.items():
		(x0, x1), (y0, y1) = where["bow"]
		p = np.stack(np.meshgrid(np.arange(x0 - 1, x1 + 1, 0.05), np.arange(y0 - 1, y1 + 1, 0.05)), -1).reshape(-1, 2)
		for side, hand in ((1, "starboard"), (-1, "port")):
			white, shadow = paint.number(p[:, 0], p[:, 1], np.full(len(p), float(side)), marks["bow"])
			t = own.get("hull", np.zeros((0, 3, 3)))
			rows.append(_whole(f"{ship_}: her number on the {hand} bow", p[np.minimum(white, shadow) < 0], t[t[..., 2].mean(1) * side > 0][..., [0, 1]]))
		(x0, x1), (z0, z1) = where["deck"]
		p = np.stack(np.meshgrid(np.arange(x0 - 1, x1 + 1, 0.05), np.arange(z0 - 1, z1 + 1, 0.05)), -1).reshape(-1, 2)
		rows.append(_whole(f"{ship_}: her number on the flight deck", p[paint.deck_number(p[:, 0], p[:, 1], marks["deck"]) < 0], own.get("decks", np.zeros((0, 3, 3)))[..., [0, 2]]))
	return rows


def _whole(what, ink, faces):
	found = lies(ink, faces)
	return f"{what}, whole on the marks sheet", len(ink) > 500 and found.all(), f"{int(found.sum())} of {len(ink)} points of it"


def check_regions(s):
	# And her regions reach both her ends: the last of a flared bow lies outside a slab read at its middle height, and a burnt
	# ship would keep a clean tip
	rows, shell = shipcheck.check_regions(s), np.concatenate([s.parts[n].reshape(-1, 3) for n in s.shell])
	reach = np.array([x for r in s.points["regions"] for p in r["prisms"] for x, _ in p["outline"]])
	for end, short in (("bow", shell[:, 0].max() - reach.max()), ("stern", reach.min() - shell[:, 0].min())):
		rows.append((f"the regions reach her {end}", short < 0.5, f"{short:.2f} m short"))
	return rows


def check_seams(s):
	# No plate's corner lies part way along another's edge: what is behind shows there as a row of single dark points
	names = list(s.parts)
	places = np.concatenate([s.parts[n] for n in names]).astype(float)
	group = np.repeat([names.index(n) if n in JOINTS or n == "lids" else -1 for n in names], [len(s.parts[n]) for n in names])
	left = seams.gaps(places, group)
	return [("plates meet corner to corner", len(places) > 1000 and len(left) <= SEAMS, f"{len(left)} sides of {len(places)} triangles left open by another's corner, {SEAMS} let through: {[places[t, k].round(2).tolist() for t, k in left][:6]}")]


CHECKS = {"side": check_side, **shipcheck.CHECKS, "shading": check_shading, "turned": check_turned, "sizes": check_sizes, "muzzles": check_muzzles, "arrays": check_arrays, "cells": check_cells, "marks": check_marks, "below": check_below, "regions": check_regions, "seams": check_seams}


if __name__ == "__main__":
	sys.exit(shipcheck.run(ship(verify.Model(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())), CHECKS, sys.argv[3:]))
