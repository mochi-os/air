# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The checks on HMS Prince of Wales's built model and ship file: the ones any ship takes (../shipcheck.py), and her own: facts.json's sizes
# measured back off the exported triangles, and the ramp, lane, spots, lifts and lamps where the ship file has them. test_check.py breaks each.
#
# usage: python3 -B check.py MODEL.glb POINTS.json [CHECK ...]
import json
import math
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify"), str(HERE.parent)]
import atlas  # noqa: E402
import model as verify  # noqa: E402
import seams  # noqa: E402
import shape  # noqa: E402
import sheets  # noqa: E402
import shipcheck  # noqa: E402
import tuck  # noqa: E402
from shipcheck import distance, struck, within  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
L = FACTS["layout"]
D = L["deck"]["height"]
SHEETS = ("deck", "hull", "sides", "island", "fittings", "gear")
PLAIN = ("glass", "net", "rail")
# how many ways to look for holes, and how much of a wall's back may show at one place over all of them, square metres: an opening 7 cm square seen from
# half of them shows more. Seen all but edge on, the sheets laid 2 cm off the islands' screens show 0.24
LOOKS, HOLE = 232, 0.5
CELL, SAMPLE, ROOM, WITHIN = 0.25, 40000, 10, 60   # metres a cell of the water let in, the most cells looked from, metres a side of the blocks they are counted in, and cubic metres of one that may be out of sight
WORKERS = 4   # processes sharing those looks
BLED = {"hull": 0.0002, "sides": 0.0005, "island": 0.002, "fittings": 0.003, "gear": 0.002}   # the most of each sheet that may take on another paint's colour at an eighth of its size
ENDS = 55.0   # metres of plates' sides that may end on another's face: those with a corner on the skin too, which cannot be drawn in without opening it. 209 before
SEAMS = 5   # sides another plate's corner may lie along with nothing closing the two: where one plate lies a hair over the next, no cut or filling can
WORDS = ("bridge", "flying", "machinery", "hangar", "steering", "magazine", "fuel", "aids")
# Every moving part and the node it rides on, None for the ship herself
JOINTS = {**{j["node"]: j.get("parent") for j in L["joints"]}, **{f"{m['name']}_train": None for m in L["mounts"]}, **{f"{m['name']}_elevation": f"{m['name']}_train" for m in L["mounts"]}}

# What was guessed, by its text in facts.json: (how many times it says so, what and why)
GUESSES = {
	"layout.notes.deck": (1, "the deck plating's thickness: no view shows its edge alone"),
	"layout.notes.hull": (1, "her form between the water and the keel aft of 80 m but for one section by the stern, as full as her displacement takes: no photo found shows it"),
	"layout.notes.below": (1, "where the shafts leave her, the propellers' pitch and way round, the fins' places, chord and slots, the bilge keels: no photo or drawing found shows them"),
	"layout.notes.sides": (1, "small gear inside openings and between the places the photos show, the quarter launcher's kind, the crane's joints: in shadow or too few pixels"),
	"layout.notes.stern": (1, "what lies behind the transom's openings and along the after edge: dark or too few pixels"),
	"layout.notes.islands": (1, "the platforms' undersides to port, the navigation radars' housings, the wires over two trays: no close photo"),
	"layout.notes.guns": (3, "which kind of gun stands at four of the six places, that all six are fitted, how they rest, the hidden half of each, the shelves' depth, and the walks' floors to starboard: no photo shows them"),
	"layout.notes.mounts": (1, "that the after gun's base is as the others'"),
	"layout.notes.paint": (1, "the draught marks amidships and the wear's detail: the photos are too far off"),
	"layout.notes.joints": (1, "the navigation radars' and the propellers' rates, the rudders' and fins' travel and pace: no film or source gives them"),
	"layout.notes.landing": (1, "the starts between the published first and last, the spots' approach sides and the stopping line: nothing published says"),
	"layout.notes.lights": (1, "colours, beams and the lamps no photo resolves"),
	"layout.notes.regions": (1, "the bulkheads between damage regions and the parking place"),
	"layout.paint.colours.note": (3, "every finish but the deck's and the grey, read from the photos beside the white domes; how the water dulls the propellers"),
	"layout.paint.seams.note": (1, "the plates' size, a shipyard's usual"),
}


def ship(model, points, pictures=None):
	# pictures: each sheet's colours, shipcheck.pictures(), which only check_bleed reads
	s = shipcheck.Ship(model, points, JOINTS, SHEETS, PLAIN, WORDS, 9, ("hull", "island"))
	s.pictures = pictures
	return s


def top(triangles, x, z, above=1e9):
	# The highest surface over a place in her plan, none higher than `above`
	a, b, c = (triangles[:, i][:, (0, 2)] for i in range(3))
	p = np.array([x, z], float)
	turn = lambda q, r: (r[:, 0] - q[:, 0]) * (p[1] - q[:, 1]) - (r[:, 1] - q[:, 1]) * (p[0] - q[:, 0])
	u, v, w = turn(b, c), turn(c, a), turn(a, b)
	size = u + v + w
	on = (np.abs(size) > 1e-9) & (((u >= 0) & (v >= 0) & (w >= 0)) | ((u <= 0) & (v <= 0) & (w <= 0)))
	size = np.where(on, size, 1)
	high = (u * triangles[:, 0, 1] + v * triangles[:, 1, 1] + w * triangles[:, 2, 1]) / size
	high = high[on & (high <= above)]
	return float(high.max()) if len(high) else math.nan


def curve(points, x):
	# The ramp's height over the flat deck at a station, read from the ship file as the flight core reads it
	p = points["ramp"]["profile"]
	return float(np.interp(x, [q[0] for q in p], [q[1] for q in p]))


def check_sizes(s):
	rows, hull = [], s.parts["hull"]

	def size(what, measured, fact, slack):
		rows.append((what, abs(measured - fact) <= slack, f"{measured:.3f} m, {fact:.3f} in the facts, within {slack}"))
	outline = np.array(L["deck"]["pieces"][0]["outline"])
	level = hull[np.abs(hull[..., 1] - D).max(1) < 0.02]
	level = level[np.abs(np.cross(level[:, 1] - level[:, 0], level[:, 2] - level[:, 0])[:, 1]) > 30]   # the deck's own, not the lids and rails that stand at its height
	spread = lambda axis: float(np.ptp(level[..., axis])) if len(level) else math.nan
	size("deck, front to after edge", spread(0), float(np.ptp(outline[:, 0])), 0.6)
	size("deck, port edge to starboard", spread(2), float(np.ptp(outline[:, 1])), 0.3)
	off = distance([[x, D, z] for x, z in outline], np.concatenate([hull, s.parts["elevator_1"], s.parts["elevator_2"]]))
	rows.append(("the deck's corners", off.max() < 0.1, f"worst {off.max() * 1000:.0f} mm at {outline[off.argmax()].tolist()}"))
	spots = [(x, z) for x, z in ((-130, 0), (-100, -20), (-60, 0), (-20, -20), (0, 10), (30, -20), (60, 0), (66, -20), (100, 5), (125, 5))]
	heights = [top(hull, x, z, D + 1) for x, z in spots]
	rows.append(("the deck lies level", max(abs(h - D) for h in heights) < 0.03, f"{min(heights):.3f} to {max(heights):.3f}, {D} in the facts"))
	size("keel", float(hull[..., 1].min()), -10.0, 0.05)
	size("ramp's height", float(top(hull, L["ramp_curve"]["crest"] + 5.2, -9.45)) - D, 6.17, 0.06)
	half = np.array(s.points["hull"]["waterline"]["half"])
	rows.append(("waterline read off the hull", distance([[x, 0, z] for x, z in half], hull).max() < 0.06, f"{s.points['hull']['waterline']['stern']} to {s.points['hull']['waterline']['stem']}, half-breadth {half[:, 1].max():.2f}"))
	tight = s.points["hull"]["tight"]
	ends = [p[0] for r in s.points["regions"] for b in r["prisms"] if b["bottom"] < min(h for _, h in tight) for p in b["outline"]]   # what is all above it keeps no water out
	size("her hull keeps water out to", min(h for _, h in tight), 8.40, 0.03)
	rows.append(("and does so all along her", all(a[0] < b[0] for a, b in zip(tight, tight[1:])) and tight[0][0] <= min(ends) + 0.5 and tight[-1][0] >= max(ends) - 0.5, f"{tight[0][0]} to {tight[-1][0]}, her regions below it {min(ends)} to {max(ends)}"))
	towers = [p for g in ("island_forward", "island_after") for e in L["groups"][g]["solids"] if e["name"] in L["aids"]["regions"]["parts"][g] for r in (e["rings"][0], e["rings"][-1]) for p in r]
	off = distance(towers, s.parts["island"])
	rows.append(("the islands' corners", np.quantile(off, 0.8) < 0.05, f"4 in 5 within {np.quantile(off, 0.8) * 1000:.0f} mm, worst {off.max() * 1000:.0f} of {len(off)}"))
	return rows


def check_corners(s):
	# The transom's two lower corners, where a quarter's walls close behind its face: from dead astern the nearest thing drawn stands in the face, with no groove or slit let into it
	hull = s.parts["hull"].astype(float)
	hull = hull[(np.cross(hull[:, 1] - hull[:, 0], hull[:, 2] - hull[:, 0])[:, 0] < 0) & (hull[..., 0].min(1) < -130)][..., (2, 0, 1)] * (1, -1, 1)   # what faces aft, stood on her stem
	face, rows = np.array([row[-1] for row in L["hull"]["rows"] if 7.1 < row[-1][1] < 18.5]), []
	face = np.concatenate([[face[0] - (face[2] - face[0]) / (face[2] - face[0])[1]], face])   # carried on a metre under its lower edge, where the walls' own shows
	for side, name in ((-1, "port_band_after"), (1, "starboard_band_quarter")):
		(_, a, za), (_, b, zb) = next(e for e in L["solids"] if e["name"] == name)["rings"][-3][4:6]   # the walls' own lower edge, under the face's
		near = hull[(hull[..., 0].min(1) < max(17.6 * side, 20.1 * side)) & (hull[..., 0].max(1) > min(17.6 * side, 20.1 * side)) & (hull[..., 2].min(1) < 9)]
		spots = [(z * side, y) for z in np.concatenate([np.arange(17.7, 19.9, 0.05), np.arange(19.9, 19.985, 0.01)]) for y in np.arange(np.interp(z, sorted((abs(za), abs(zb))), (b, a)) + 0.015, 8.5, 0.02)]
		deep = np.array([-np.interp(y, face[:, 1], face[:, 0]) - top(near, z, y) for z, y in spots])
		worst = int(np.argmax(np.where(np.isnan(deep), np.inf, deep)))
		rows.append((f"the transom's lower corner to {'port' if side < 0 else 'starboard'} is whole", bool(deep[worst] < 0.05), f"{len(spots)} places, the deepest {deep[worst] * 1000:.0f} mm behind its face at {spots[worst][0]:.2f}, {spots[worst][1]:.2f}; {int((~(deep < 0.05)).sum())} over 50"))
	return rows


def check_edges(s):
	# The same two corners looked at from many ways, close to: up each corner, and along the after face's lower edge, one plate's face meets the next with nothing between them.
	# From astern alone the end of a wall standing 2 cm behind the face, or the face's own edge standing out past the wall, passed for whole, and showed as a dark line up the corner
	hull = s.parts["hull"].astype(float)
	hull = hull[(hull[..., 0].min(1) < -130) & (np.abs(hull[..., 2]).max(1) > 16)]
	normal = np.cross(hull[:, 1] - hull[:, 0], hull[:, 2] - hull[:, 0])
	normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
	face, rows = np.array([row[-1] for row in L["hull"]["rows"] if row[-1][1] > 7.1 and row[-1][2] > 19]), []
	for side, name in ((-1, "port_band_after"), (1, "starboard_band_quarter")):
		*_, before, last, _, _ = next(e for e in L["solids"] if e["name"] == name)["rings"]
		mirror = np.array([1, 1, side])
		after, wall = (np.cross(b - a, c - a) for a, b, c in ((face[0] * mirror, face[-1] * mirror, face[0] * (1, 1, 0)), (np.array(last[1]), np.array(last[3]), np.array(before[3]))))
		after, wall = (n / np.linalg.norm(n) * -np.sign(n[0]) for n in (after, wall))   # both look aft
		for what, places, along in (("corner", [face[0] * mirror + (face[-1] - face[0]) * mirror * k for k in np.linspace(0.01, 0.98, 45)], (face[-1] - face[0]) * mirror), ("lower edge", [np.array(last[4]) + (np.array(last[5]) - last[4]) * k for k in np.linspace(0.03, 0.85, 20)], np.array(last[5]) - last[4])):
			odd, stood = [], set()   # where a gallery, a hut or a rib stands on the edge, as on half the port corner, the plates are not judged
			by = [np.flatnonzero(((hull.min(1) < p + 0.35) & (hull.max(1) > p - 0.35)).all(1)) for p in places]
			for across in np.radians((-55, -25, 0, 25, 50, 75)):
				for up in np.radians((-25, 0, 30)):
					way = np.array([-np.cos(up) * np.cos(across), np.sin(up), side * np.cos(up) * np.sin(across)])
					over = np.cross(way, along)
					over /= np.linalg.norm(over)
					spread = np.arange(-0.06, 0.06, 0.0025)
					for i, (p, close) in enumerate(zip(places, by, strict=True)):
						start = over * spread[:, None] + way * 0.3
						start = start[(start @ after > 0) | ((start @ wall > 0) & (what == "corner"))]   # an eye stands outside the plates: in a grazing look some lines would begin behind one
						hit, far = nearest(hull[close], p + start, -way, 0.6)
						met = hit >= 0
						at, hit = start[met] - way * far[met][:, None], close[hit[met]]
						proud, off, faces = at @ after, at @ wall, normal[hit]
						other = ~np.any([faces @ after > 0.9994, (faces @ wall > 0.9994) & (proud < 0.005), faces[:, 1] < (-0.5 if what == "lower edge" else -2)], 0)
						if (other & ((proud > 0.06) | ((off > 0.06) & (what == "corner")))).any():
							stood.add(i)
							continue
						if what == "corner":   # a bracket on the wall, seen past the corner from the other side, stands outside the plates and not between them
							past = other & (proud < -0.06) & (off > 0)
							met[np.flatnonzero(met)[past]] = False
							other = other[~past]
						gap = other.sum() + (np.ptp(np.flatnonzero(met)) + 1 - met.sum() if met.any() else 0)   # or nothing there at all
						if gap > 1:   # a line up the edge itself may pass between the two
							odd.append((round(float(gap) * 2.5), i, *np.round(p, 2).tolist()))
			odd, judged = [o for o in odd if o[1] not in stood], len(places) - len(stood)
			rows.append((f"the after face's {what} to {'port' if side < 0 else 'starboard'} meets the next plate", not odd and judged > len(places) * 0.4, f"{judged} of {len(places)} places, {len({o[1] for o in odd})} with something between them, the widest {max(odd)[0] if odd else 0} mm{' at ' + str(max(odd)[2:]) if odd else ''}"))
	return rows


def check_seams(s):
	# No plate's corner lies part way along another's edge: what is behind showed there as a row of single dark points
	names = [n for n in s.parts if n not in ("hull", "island")]
	places = np.concatenate([s.parts["hull"], s.parts["island"], *(s.parts[n] for n in names)]).astype(float)
	group = np.repeat(np.arange(len(names) + 1), [len(s.parts["hull"]) + len(s.parts["island"]), *(len(s.parts[n]) for n in names)])
	left = seams.gaps(places, group)
	most = [places[t, k].round(2).tolist() for t, k in left]
	return [("plates meet corner to corner", len(places) > 1000 and len(left) <= SEAMS, f"{len(left)} sides of {len(places)} triangles left open by another's corner, {SEAMS} let through: {most[:6]}")]


def check_ends(s):
	# No plate ends exactly on another's face: along its edge the two are as near as each other, and it shows through the face as a dotted line
	names = list(s.parts)
	places = np.concatenate([s.parts[n] for n in names]).astype(float)
	of = np.repeat(np.arange(len(names)), [len(s.parts[n]) for n in names])
	found = sorted({(t, k): (float(np.linalg.norm(places[t, k] - places[t, (k + 1) % 3])), names[of[t]], names[of[f]], places[t, k].round(2).tolist()) for f, t, k in tuck.ends(places).tolist()}.values(), reverse=True)
	left = sum(f[0] for f in found)
	return [("plates end behind the faces they meet", len(places) > 1000 and left <= ENDS, f"{len(found)} sides, {left:.1f} m, end on another plate's face, {ENDS} m let through: {found[:6]}")]


def nearest(triangles, starts, way, reach):
	# The triangle each ray, all along one way, meets first within `reach`, or -1, and how far off
	a, u, v = triangles[:, 0], triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
	h = np.cross(way, v)
	det = np.einsum("ij,ij->i", u, h)
	f = np.where(np.abs(det) < 1e-12, np.nan, 1 / np.where(np.abs(det) < 1e-12, 1, det))
	off = starts[:, None] - a
	x = np.einsum("rij,ij->ri", off, h) * f
	q = np.cross(off, u)
	y, t = q @ way * f, np.einsum("rij,ij->ri", q, v) * f
	with np.errstate(invalid="ignore"):
		t = np.where((x >= -1e-9) & (y >= -1e-9) & (x + y <= 1 + 1e-9) & (t > 0) & (t < reach), t, np.inf)
	return np.where(np.isinf(t.min(1)), -1, t.argmin(1)), t.min(1)


def check_gear(s):
	# What the engine and the flight core take from the ship file, where the model has it
	rows, points, still = [], s.points, s.parts["hull"]
	ramp, (a, b) = points["ramp"], points["ramp"]["lane"]
	miss = [(abs(top(still, x, z) - D - curve(points, x)), x, z) for x in np.arange(ramp["foot"] + 0.5, ramp["lip"] - 0.3, 2.3) for z in (a + 0.3, (a + b) / 2, b - 0.3)]
	rows.append(("the ramp stands where its curve says", max(miss)[0] < 0.03, f"{len(miss)} places, worst {max(miss)[0] * 1000:.0f} mm at {max(miss)[1]:.1f}"))
	p = np.array(ramp["profile"])
	bend = np.abs(np.gradient(p[:, 1], p[:, 0]) - p[:, 2])[1:-1]
	rows.append(("the ramp's slopes are its heights'", bend.max() < 0.02, f"worst {math.degrees(bend.max()):.2f} degrees"))
	steep = max(p, key=lambda q: q[2])
	rows.append(("the ramp is steepest at its crest", abs(steep[0] - ramp["crest"]) < 1.6 and abs(math.degrees(math.atan(steep[2])) - ramp["angle"]) < 0.4, f"{math.degrees(math.atan(steep[2])):.2f} degrees at {steep[0]:.1f}, {ramp['angle']} at {ramp['crest']} in the file"))
	lane = points["takeoff"]
	(x0, z0), (x1, z1) = lane["line"]
	clear = [t for t in s.whole[(s.whole[..., 0].max(1) > x0) & (np.abs(s.whole[..., 2] - z0).min(1) < lane["width"] / 2 - 0.05)] if t[:, 1].max() > D + 0.35 + max(0, curve(points, t[:, 0].mean()) if t[:, 0].mean() > ramp["foot"] else 0) and x0 < t[:, 0].mean() < x1 - 1]
	rows.append(("the takeoff lane is clear", abs(z0 - (a + b) / 2) < 0.05 and not clear, f"{len(clear)} faces over it"))
	wrong = [q["name"] for q in lane["starts"] if abs(q["x"] + q["foot"] - ramp["foot"]) > 0.01 or abs(q["x"] + q["lip"] - ramp["lip"]) > 0.01]
	rows.append(("each start's run to the ramp", not wrong, f"{wrong}"))
	outline = points["deck"]["outline"]
	for q in points["spots"]:
		x, z = q["centre"]
		round_ = [(x + 5.5 * math.cos(t), z + 5.5 * math.sin(t)) for t in np.arange(0, 6.28, 0.4)]
		over = s.whole[(np.hypot(s.whole[..., 0] - x, s.whole[..., 2] - z).min(1) < 5.5) & (s.whole[..., 1].max(1) > D + 0.3)]
		rows.append((f"{q['name']}: on the deck and clear", within(outline, round_).all() and not len(over), f"{len(over)} faces in the way"))
	lifts = {e["number"]: e["outline"] for e in points["elevators"]}
	for n, plan in lifts.items():
		own, plan = s.parts[f"elevator_{n}"], np.array(plan)
		high = max(abs(top(own, *(plan.mean(0) + (q - plan.mean(0)) * 0.96), D + 0.2) - D) for q in plan)
		shared = sum(min(math.dist(p, q) for q in outline) < 0.02 for p in plan)
		rows.append((f"elevator_{n}: closes its notch at the deck's height", shared == len(plan) and high < 0.03, f"{shared} of {len(plan)} corners shared, {high * 1000:.0f} mm off the deck"))
	x, z = points["parking"]["x"], points["parking"]["z"]
	over = s.whole[(np.abs(s.whole[..., 0] - x).min(1) < 9) & (np.abs(s.whole[..., 2] - z).min(1) < 7.2) & (s.whole[..., 1].max(1) > D + 0.3)]
	rows.append(("the parking place is on the deck and clear", within(outline, [(x + a, z + b) for a in (-8, 8) for b in (-6.9, 6.9)]).all() and not len(over), f"{len(over)} faces in the way"))
	wide = [(p, float(distance([[x, (p["bottom"] + p["top"]) / 2, z] for x, z in p["outline"]], s.parts["island"]).max())) for p in points["island"]["prisms"]]
	p, off = max(wide, key=lambda w: w[1])
	rows.append(("the islands' solids on the islands", off < 0.1 and abs(points["island"]["mast"]["top"] - s.parts["island"][..., 1].max()) < 0.05, f"{len(wide)}, worst {off:.2f} m at {p['bottom']} to {p['top']} m up"))
	small = s.whole[np.linalg.norm(s.whole - np.roll(s.whole, 1, 1), axis=2).max(1) < 0.8]      # a fitting's own faces, not the wall it hangs on
	for name, slack in (("runway", 0.05), ("edge", 0.35), ("nose", 0.35), ("outline", 0.3), ("flood", 0.35), ("side", 0.35), ("obstruction", 0.3), ("masthead", 0.7), ("status", 0.3)):
		off = distance(points["lights"][name]["positions"], s.whole if name in ("runway", "edge") else small)      # those two are painted on the deck
		rows.append((f"{name} lights on their fittings", len(off) > 0 and off.max() < slack, f"{len(off)}, worst {off.max(initial=0) * 1000:.0f} mm"))
	off = distance([q["position"] for q in points["rolling"]["lights"]], s.whole)
	rows.append(("the rolling landing's row lies in the deck", off.max() < 0.05, f"{len(off)}, worst {off.max() * 1000:.0f} mm"))
	off = distance([q["position"] for q in points["indicators"]], s.whole)
	rows.append(("glide path indicators on their fittings", off.max() < 0.3, f"worst {off.max() * 1000:.0f} mm"))
	return rows


def swung(triangles, at, axis, degrees):
	# Turned about an axis through a place, as a joint turns what it carries
	k, p, a = np.array(axis, float), triangles - np.array(at, float), math.radians(degrees)
	k /= np.linalg.norm(k)
	return p * math.cos(a) + np.cross(k, p) * math.sin(a) + (p @ k)[..., None] * k * (1 - math.cos(a)) + at


def check_moves(s):
	# What moves goes through nothing of hers: each lift on its way down its well, each gun trained all round and laid from the lowest it may to its highest.
	# ../sweep.py tries every joint in finer steps, and the mount against itself; this keeps what it found cured
	rows, points, joints = [], s.points, s.points["joints"]
	for e in points["elevators"]:
		name = f"elevator_{e['number']}"
		own, down = s.parts[name], -joints[name]["keys"][-1][1]
		low, high = own.min((0, 1)), own.max((0, 1))
		still = np.concatenate([t for n, t in s.parts.items() if n != name])
		about = still[((still.min(1) <= high + 0.2) & (still.max(1) >= low - (0.2, down + 0.2, 0.2))).all(1)]
		middle = (low + high) / 2
		own = (own - middle) * (1 - 0.02 / (high - low)[0], 1, 1 - 0.02 / (high - low)[2]) + middle   # a centimetre smaller all round: it closes its notch exactly
		meets = [round(float(down * share), 1) for share in np.linspace(0.02, 1, 25) if shipcheck.touching(own - (0, down * share, 0), about)]
		rows.append((f"{name}: goes down its well through nothing", len(about) > 100 and not meets, f"{len(about)} faces about it; met at {meets} m down"))
	for m in points["mounts"]:
		pivot, turns, tilts = np.array(m["pivot"]), s.parts[m["train"]], s.parts[m["elevation"]]
		still = np.concatenate([t for n, t in s.parts.items() if n not in (m["train"], m["elevation"])])
		still = still[((still.min(1) <= pivot + 4) & (still.max(1) >= pivot - (4, 1.5, 4))).all(1)]
		(a, b), high = m["travel"]["train"], m["travel"]["elevation"][1]
		outer = turns[(np.hypot(turns[..., 0] - pivot[0], turns[..., 2] - pivot[2]) > 0.9).any(1)]   # but for the ring it turns on
		meets = [t for t in range(a, b + 1, 5) if shipcheck.touching(swung(outer, pivot, (0, 1, 0), t), still)]
		rows.append((f"{m['name']}: what turns goes through nothing", len(outer) > 50 and not meets, f"{len(outer)} faces turned, {len(still)} about them; met trained {meets}"))
		meets = []
		for t in range(a, b + 1, 10):
			bearing = m["heading"] + t
			low = max([m["travel"]["elevation"][0]] + [line[1] - max(0, abs((bearing - line[0] + 180) % 360 - 180) - 5) for line in m["clear"]])
			for laid in sorted({low, *(x for x in (30, 60, high) if x > low)}):
				if shipcheck.touching(swung(swung(tilts, m["trunnion"], joints[m["elevation"]]["axis"], laid - m.get("laid", 0)), pivot, (0, 1, 0), t), still):
					meets.append((t, round(laid)))
		rows.append((f"{m['name']}: what tilts goes through nothing", not meets, f"{len(tilts)} faces; met trained and laid {meets}"))
	return rows


def check_below(s):
	# What moves under water: her propellers drive her ahead and stand where the points file has them, her rudders and fins turn the way their drives
	# say, each hangs close under what carries it, and none goes through anything fixed on its way
	rows, joints, screws = [], s.points["joints"], s.points["hull"]["screws"]
	fixed = s.parts["hull"]

	def about(t, margin=0.3):
		return fixed[((fixed.min(1) <= t.max((0, 1)) + margin) & (fixed.max(1) >= t.min((0, 1)) - margin)).all(1)]

	def off(t, hinge, axis):   # how far each corner stands off the axis
		away = t - hinge
		return np.linalg.norm(away - (away @ axis)[..., None] * axis, axis=-1)
	for side, hand in (("port", -1), ("starboard", 1)):
		name = f"propeller_{side}_turn"
		j, hinge, t = joints[name], s.place[name], s.parts[name]
		axis = np.array(j["axis"], float)
		going, middle = axis * np.sign(j["keys"][-1][1]), t.mean(1) - hinge
		face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
		blades = off(t, hinge, axis).min(1) > 1.0
		# each face pushes the water it moves into along itself, and draws after it what it leaves
		push = (face * np.cross(going, middle)).sum(1) * -face[:, 0] / np.maximum(np.linalg.norm(face, axis=1), 1e-12)
		share = push[blades].sum() / max(np.abs(push[blades]).sum(), 1e-9)
		rows.append((f"{name}: going ahead, its blades drive the water aft", blades.sum() > 1000 and share > 0.8, f"{share:.2f} of it, over {int(blades.sum())} faces"))
		rows.append((f"{name}: its blades go outward over the top", going[0] * hand > 0.99, f"{going.round(3).tolist()}"))
		rows.append((f"{name}: a rate, whose sign says nothing", j.get("rate", 0) > 0, f"{j.get('rate')} turns a minute"))
		wide = 2 * off(t, hinge, axis).max()
		gap = max(abs(wide - screws["diameter"]), abs(abs(hinge[2]) - screws["lateral"][0]))
		rows.append((f"{name}: as wide and as far out as the points file's screws", gap < 0.02, f"{gap * 1000:.0f} mm off"))
		own = t[blades]
		meets = [a for a in range(0, 72, 6) if shipcheck.touching(swung(own, hinge, axis, a), about(own, 1))]
		rows.append((f"{name}: its blades go round through nothing", not meets, f"{len(about(own, 1))} faces about it; met turned {meets}"))
	down = [(f"stabiliser_{place}_{side}", 1, -1 if side == "port" else 1, f"its tail goes {'down' if side == 'port' else 'up'}", 0.32) for place in ("forward", "aft") for side in ("port", "starboard")]
	for name, along, way, what, stock in [(f"rudder_{side}", 2, -1, "its tail goes to port", 0.56) for side in ("port", "starboard")] + down:
		j, hinge, t = joints[name], s.place[name], s.parts[name]
		axis, (low, high) = np.array(j["axis"], float), (math.degrees(k[1]) for k in (j["keys"][0], j["keys"][-1]))
		tail = t.reshape(-1, 3)[t.reshape(-1, 3)[:, 0] < t[..., 0].min() + 0.5]
		went = float((swung(tail, hinge, axis, high) - tail)[:, along].mean() * way)
		rows.append((f"{name}: turned the way its drive says, {what}", went > 0.3, f"{went:.2f} m"))
		most = t.reshape(-1, 3)[np.argsort(t.reshape(-1, 3) @ (axis if along == 1 else np.array([0, 1.0, 0])))[-12:]]
		gap = float(distance(most, fixed).min())
		rows.append((f"{name}: hangs close under what carries it", gap < 0.12, f"{gap * 1000:.0f} mm"))
		own = t[off(t, hinge, axis).max(1) > stock]   # but for the stock, which turns in its bearing
		meets = [round(a) for a in np.linspace(low, high, 11) if shipcheck.touching(swung(own, hinge, axis, a), about(own, 3))]
		rows.append((f"{name}: goes through nothing on its way", len(own) > 50 and not meets, f"{len(own)} faces turned, {len(about(own, 3))} about them; met at {meets} degrees"))
		rows.append((f"{name}: a pace", j.get("pace", 0) > 0, f"{j.get('pace')} degrees a second"))
	return rows


def check_nets(s):
	# every net's cord drawn square on it, its meshes the size they are, never stretched
	drawn, wrong = 0, 0
	for mesh, uvs in zip(s.model.meshes, s.model.uvs):
		for (t, material), uv in zip(mesh, uvs):
			if material != "net":
				continue
			drawn += len(t)
			if uv is None:
				wrong += len(t)
				continue
			side, across = (np.linalg.norm(q[:, [1, 2]] - q[:, :1], axis=2) for q in (t, uv))
			tile = np.where(np.abs(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 1]) < np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2, atlas.NET[1], atlas.NET[0])
			wrong += int((np.abs(across * tile[:, None] - side) > 0.01 * side + 0.002).any(1).sum())
	return [("nets drawn as nets", drawn > 50 and not wrong, f"{wrong} of {drawn} triangles without their cord, or with it stretched")]


def check_photos(s):
	# Every point the photos fix on her, against the nearest of her surfaces: within 0.3 m, or three times what the photos leave open. the middle of
	# a dome or a funnel's mouth keeps its own distance from them
	photos = json.loads((HERE / "photos.json").read_text())
	rows, marked, outlines = [], photos["points"], photos["outlines"]
	names = list(marked)
	off = np.abs(distance([marked[n]["at"] for n in names], s.whole) - [marked[n].get("stand", 0) for n in names])
	over = off > [max(0.3, 3 * marked[n]["spread"]) for n in names]
	known = np.array(["known" in marked[n] for n in names])
	worst = sorted(((round(float(d), 2), n) for n, d, o, k in zip(names, off, over, known) if o and not k), reverse=True)
	rows.append(("the points the photos fix lie on her", not worst, f"{len(names)}, {len(worst)} off: {worst[:8]}"))
	rows.append(("half of them closely", np.median(off) < 0.065 and np.quantile(off, 0.9) < 0.28, f"median {np.median(off) * 1000:.0f} mm, nine in ten within {np.quantile(off, 0.9) * 1000:.0f}"))
	mended = [n for n, o, k in zip(names, over, known) if k and not o]
	rows.append(("the known misses still miss", not mended, f"{int(known.sum())}, {mended} now fit: take their reasons out"))
	# her edge as photos show it, her underside's in dry dock and her bow's and sides' above the water: each line of sight, moved out and in, leaves her near its place.
	# Where a photo sees the edge against her own sponsons, a line moved out meets those: there her surface lies near the place
	whole, steps = s.parts["hull"], np.arange(-1.5, 1.51, 0.05)
	for what, above, most, half in (("her underside's outline from the dock photos", False, 0.5, 0.2), ("her bow's outline above the water", True, 0.35, 0.12)):
		hull = whole[(whole[:, :, 0].max(1) > 0) & (whole[:, :, 1].max(1) > -2)] if above else whole[(whole[:, :, 0].max(1) > 40) & (whole[:, :, 1].min(1) < 0)]
		misses = []
		for photo in (p for p in outlines if p.get("above", False) == above):
			if "behind" in photo:
				at = [t for t, _ in photo["touches"]]
				misses += [(round(float(d), 2), photo["photo"], np.round(t, 1).tolist()) for d, t in zip(distance(at, hull), at)]
				continue
			eye = np.array(photo["eye"])
			for touch, out in np.array(photo["touches"]):
				ways = touch + steps[:, None] * out - eye
				met = np.flatnonzero(struck(hull, np.repeat(eye[None], len(ways), 0), ways))
				misses.append((round(float(steps[met.max()] if len(met) else steps[0]), 2), photo["photo"], touch.round(1).tolist()))
		size = np.abs([m[0] for m in misses])
		rows.append((what, len(size) > 50 and size.max() < most and np.median(size) < half, f"{len(size)} places, median {np.median(size):.2f} m, worst {sorted(misses, key=lambda m: -abs(m[0]))[:3]}"))
	turn, count = turned(s.parts["hull"], 123, -2.1)
	rows.append(("her bulb round", count > 400 and turn < 14, f"{count} edges, the sharpest turns {turn:.0f} degrees"))
	return rows


def turned(triangles, x, y):
	# The sharpest turn from one face to the next ahead of x and below y, in degrees, and between how many: past some 20 a round tip shades as a corner
	t = triangles[(triangles[:, :, 0].min(1) > x) & (triangles[:, :, 1].max(1) < y)].astype(float)
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	size = np.linalg.norm(n, axis=1)
	t, n = t[size > 1e-4], n[size > 1e-4] / size[size > 1e-4, None]
	_, corner = np.unique(t.reshape(-1, 3).round(3), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	edges = np.sort(np.concatenate([corner[:, [0, 1]], corner[:, [1, 2]], corner[:, [2, 0]]]), 1)
	face = np.tile(np.arange(len(t)), 3)
	order = np.lexsort(edges.T)
	edges, face = edges[order], face[order]
	pair = np.flatnonzero((edges[1:] == edges[:-1]).all(1))
	return (float(np.degrees(np.arccos(np.clip((n[face[pair]] * n[face[pair + 1]]).sum(1), -1, 1))).max()) if len(pair) else 180.0), len(pair)


def looks():
	# None of the ways hidden faces are found by: what no such way sees is gone, so from those ways a hole shows the wall behind it, never a back
	return atlas.spread(LOOKS, 2.3)


def check_backs(s):
	# The engine draws one side of a face, so where a wall's back is the nearest thing to the eye there is a hole in her: each place 2 m across, by how much shows
	t = np.concatenate([q for mesh in s.model.meshes for q, material in mesh if material not in PLAIN]).astype(float)
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	size = np.linalg.norm(n, axis=1)
	n, large = n / np.maximum(size, 1e-14)[:, None], size > 2 * sheets.SMALL
	low, high = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
	box = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])

	def look(out):
		right = np.cross((0, 1, 0), out)
		right /= np.linalg.norm(right)
		up = np.cross(out, right)
		faces = n @ out
		same = np.stack([box, box + right * 1e-6, box + up * 1e-6], 1)   # both pictures span her whole box
		(front, at), (back, _) = (sheets.depths(np.concatenate([t[k], same]), right, up, out) for k in (faces > 0, large & (faces < -0.02)))
		y, x = np.nonzero(back > front + 0.05)
		return (right * (x + at[0] + 0.5)[:, None] + up * (y + at[1] + 0.5)[:, None]) * sheets.PIXEL + out * back[y, x][:, None]

	ways, seen, area = looks(), {}, sheets.PIXEL**2
	with tempfile.TemporaryDirectory() as folder:
		kids = []
		for k in range(WORKERS):
			kid = os.fork()
			if kid == 0:
				try:
					np.save(f"{folder}/{k}.npy", np.concatenate([np.zeros((0, 3)), *(look(out) for out in ways[k::WORKERS])]))
					os._exit(0)
				finally:
					os._exit(1)
			kids.append(kid)
		if any([os.waitpid(kid, 0)[1] for kid in kids]):
			return [("no wall seen from its back", False, "a look failed")]
		for p in np.concatenate([np.load(f"{folder}/{k}.npy") for k in range(WORKERS)]):
			seen.setdefault(tuple((p / 2).round().astype(int).tolist()), [0, p])[0] += 1
	bad = sorted(((k * area, p) for k, p in seen.values() if k * area > HOLE), key=lambda b: -b[0])
	return [("no wall seen from its back", len(t) > 1000 and not bad, f"{len(bad)} places: " + ", ".join(f"{a:.2f} m2 at {p.round(1).tolist()}" for a, p in bad[:12]))]


def flooded(t, cell):
	# Water let in from outside among these triangles, in cells so wide: which cells it fills, which a wall passes through, the lowest one's corner
	low = t.reshape(-1, 3).min(0) - 3 * cell
	size = np.ceil((t.reshape(-1, 3).max(0) + 3 * cell - low) / cell).astype(int)
	wall, wet = np.zeros(size, bool), np.zeros(size, bool)
	steps = np.ceil(np.linalg.norm(t - np.roll(t, 1, 1), axis=2).max(1) / (0.45 * cell)).astype(int).clip(1)
	for n in np.unique(steps):   # places on each no farther apart than half a cell
		i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
		weights = np.stack([i, j, n - i - j], -1)[i + j <= n] / n
		mine = t[steps == n]
		for part in np.array_split(mine, max(1, len(mine) * len(weights) // 2000000)):
			wall[tuple(((np.einsum("wi,tik->twk", weights, part).reshape(-1, 3) - low) / cell).astype(int).T)] = True
	wet[[0, -1]] = wet[:, [0, -1]] = wet[:, :, [0, -1]] = True
	before = 0
	while wet.sum() != before:
		before = wet.sum()
		for axis in range(3):
			w, free = np.moveaxis(wet, axis, 0), ~np.moveaxis(wall, axis, 0)
			for i in range(1, len(w)):
				w[i] |= w[i - 1] & free[i]
			for i in range(len(w) - 2, -1, -1):
				w[i] |= w[i + 1] & free[i]
	return wet, wall, low


def solid():
	# Her whole shape's triangles but its nets, rails and glass, from the facts, before any hidden face is taken: water runs in where one was. Bars and
	# pipes thinner than a cell shut nothing, and two poles in a slot filled it, each a whole cell
	thin = {(name, e["name"]) for name, group in L["groups"].items() for e in group.get("fittings", []) if e["kind"] in ("bar", "pipe") and np.max(e["size"]) < CELL}
	t = []
	for part in shape.parts(L):
		if (getattr(part, "group", None), part.name) in thin:
			continue
		points = np.array(part.points, float)
		t += [points[[f[0], f[i], f[i + 1]]] for f, paint in zip(part.faces, part.paints) if paint not in PLAIN for i in range(1, len(f) - 1)]
	return np.array(t)


def check_open(s):
	# A way in, such as a wall never built between two others: the water let in from outside then stands within her, where no way out is in sight. A
	# look for walls seen from behind can pass one, since what shows through it is the front of a wall inside
	wet, wall, low = flooded(solid(), CELL)
	for axis in range(3):   # a wall both ways along every axis, before looking all round
		w, shut = np.moveaxis(wall, axis, 0), np.moveaxis(wet, axis, 0)
		shut &= np.logical_or.accumulate(w, 0)
		shut &= np.logical_or.accumulate(w[::-1], 0)[::-1]
	c = np.argwhere(wet)
	each, last = max(1, len(c) / SAMPLE) * CELL**3, np.array(wall.shape) - 1   # cubic metres one cell stands for: a way in can flood the whole hull
	c = c[np.random.default_rng(1).permutation(len(c))[:SAMPLE]]
	for out in atlas.spread(400, 0.6):
		inside, k = np.zeros(len(c), bool), 0
		alive = np.arange(len(c))
		while len(alive):   # each goes on until it meets a wall or is out past her
			k += 1
			at = (c[alive] + 0.5 + out * 0.7 * k).astype(int)
			past = ((at < 1) | (at >= last)).any(1)
			alive, at = alive[~past], at[~past]
			met = wall[tuple(at.T)]
			inside[alive[met]] = True
			alive = alive[~met]
		c = c[inside]
	room = {}
	for p in (c + 0.5) * CELL + low:
		room.setdefault(tuple(np.floor(p / ROOM).astype(int).tolist()), []).append(p)
	found = sorted(((len(p) * each, np.mean(p, 0)) for p in room.values()), key=lambda r: -r[0])
	bad = [f for f in found if f[0] > WITHIN]
	return [("nothing leads into her", bool(wet.any()) and wall.sum() > 1000 and not bad, f"{len(c) * each:.0f} m3 out of sight of the way in; " + ", ".join(f"{v:.0f} m3 at {p.round(1).tolist()}" for v, p in (bad or found)[:8]))]


def check_shaded(s):
	# Under the water the hull's skin has no crease but the transom's foot and the stem's own edge: a bilge whose steps turn further than the shading
	# carries over shows dark notches from below. What is not skin (shafts, brackets, bilge keels) has edges of its own
	skin = shape.hull(L)
	skin = np.array([[skin.points[f[k]] for k in t] for f in skin.faces for t in shape.triangles([tuple(skin.points[i]) for i in f])], float)
	at, long, turn, seen = shipcheck.broken(s.model, "hull", 0)
	mine = np.flatnonzero(turn < shape.WET)
	mine = mine[distance(at[mine], skin) < 0.02] if len(mine) else mine
	total = long[mine].sum()
	worst = mine[long[mine].argmax()] if len(mine) else None
	return [("her hull shaded as one curve under the water", seen > 5000 and total < 10, f"{total:.1f} m of {seen} edges break the shading" + (f", the longest at {at[worst].round(1).tolist()}, where the faces turn {turn[worst]:.0f} degrees" if len(mine) else ""))]


def check_bleed(s):
	return shipcheck.check_bleed(s, s.pictures, BLED)


def check_halves(s):
	# The hull's regions that are split down her middle: each half on its own side, and the two alike in size below the water, so that she floats upright whole
	halved, size, wrong = L["aids"]["regions"]["halved"], {}, []
	for r in s.points["regions"]:
		name, _, side = r["name"].rpartition("_")
		if name not in halved or side not in ("port", "starboard"):
			continue
		for p in r["prisms"]:
			x, z = np.array(p["outline"]).T
			if ((z > 0) if side == "port" else (z < 0)).any():
				wrong.append(r["name"])
			deep = max(0, min(0, p["top"]) - p["bottom"])
			size[name, side] = size.get((name, side), 0) + abs(np.dot(x, np.roll(z, -1)) - np.dot(z, np.roll(x, -1))) / 2 * deep
	uneven = {n: round(size.get((n, "port"), 0) / max(size.get((n, "starboard"), 0), 1e-9), 3) for n in halved}
	return [("each half on its own side", not wrong, f"{sorted(set(wrong))}"), ("the halves alike below the water", all(abs(v - 1) < 0.05 for v in uneven.values()), f"port to starboard {uneven}")]


def check_guns(s):
	# Each gun is a region of its own that takes in its turning body: held in the bow or the stern, a hit on it would leave it firing
	shared, bare = [], {}
	for m in s.points["mounts"]:
		home = [r for r in s.points["regions"] if m["name"] in r["holds"]]
		if len(home) != 1 or (home[0]["name"], home[0]["holds"]) != (m["name"], [m["name"]]):   # by name too: the bow, holding nothing else, would pass for its own
			shared.append(m["name"])
			continue
		x, y, z = m["pivot"]
		body = np.concatenate([s.parts[m["train"]], s.parts[m["elevation"]]]).reshape(-1, 3)
		body = body[np.hypot(body[:, 0] - x, body[:, 2] - z) < 0.9]
		held = np.any(list(shipcheck.held(home, body, 0.02).values()), 0)
		size = sum(plan(p["outline"]) * (p["top"] - p["bottom"]) for p in home[0]["prisms"])
		if not len(body) or not held.all() or size > 25:
			bare[m["name"]] = (round(float((~held).mean()), 3), round(size, 1))
	return [("each gun alone in its region", not shared and len(s.points["mounts"]) == 3, f"{shared}"), ("its region takes in its body and little else", not bare, f"{bare}")]


def check_manned(s):
	# Her machine guns, worked by hand: each stands on its sill, ends where its published length says, and points clear of her; the plate before it is cut down
	hull, rows, facts = s.parts["hull"].astype(float), [], L["machine_guns"]
	up = lambda p, above=0.5: top(hull, p[0], p[2], p[1] + above)
	for g in facts["stands"]:
		foot, along, muzzle = (np.array(g[k], float) for k in ("foot", "along", "muzzle"))
		along /= np.linalg.norm(along)
		off = (hull - muzzle).reshape(-1, 3)
		far, near = off @ along, np.linalg.norm(np.cross(off, along), axis=1)
		barrel = far[(near < 0.025) & (np.abs(far) < 0.6)]
		middle = off - np.outer(far, along)
		body = far[(np.abs(far + g["length"]) < 0.3) & (np.abs(middle[:, 1]) < 0.11) & (np.hypot(middle[:, 0], middle[:, 2]) < 0.075)]
		ends = (barrel.max(), -body.min()) if len(barrel) and len(body) else (math.nan, math.nan)
		rows.append((f"{g['name']}: as long as published", abs(ends[0]) < 0.01 and abs(ends[1] - g["length"]) < 0.01, f"its muzzle {ends[0] * 1000:.0f} mm from its place, its rear {ends[1]:.3f} m behind that, {g['length']} published"))
		round_ = [up((foot[0] + 0.11 * math.cos(a), foot[1], foot[2] + 0.11 * math.sin(a)), 0.05) - foot[1] for a in np.arange(8) * math.pi / 4]
		under, post = sum(abs(h) < 0.006 for h in round_), up(foot, 0.1) - foot[1]
		rows.append((f"{g['name']}: stands on its sill", under >= 5 and post > 0.01, f"the sill under {under} of 8 places round its foot, its collar {post * 1000:.0f} mm over it"))
		side = np.cross(along, (0, 1, 0)) / np.linalg.norm(np.cross(along, (0, 1, 0)))
		over = np.cross(side, along)   # clear of its own sight, bipod and gas tube, all within that
		starts = np.array([muzzle - along * 0.45 + 0.1 * (side * math.cos(a) + over * math.sin(a)) for a in np.arange(8) * math.pi / 4])
		met = [round(float(d), 2) for d in nearest(np.concatenate(list(s.parts.values())).astype(float), starts, along, 60)[1] if d < 60]
		rows.append((f"{g['name']}: nothing about its barrel or before it", not met, f"met after {met} m"))
	for n in facts["notches"]:
		sill, edge = (max(abs(up(p, 0.25) - p[1]) for p in n[k]) for k in ("sill", "top"))   # below the gun's box, which hangs over the sill
		rows.append((f"{n['name']}: the plate is cut down before it", sill < 0.012 and edge < 0.012, f"its sill {sill * 1000:.0f} mm and its top {edge * 1000:.0f} mm from their heights"))
	floors = [abs(up(p) - p[1]) for p in facts["floors"]]
	rows.append(("the walks' floors", len(floors) > 7 and max(floors) < 0.02, f"{len(floors)} places, worst {max(floors) * 1000:.0f} mm"))
	edge = [(abs(top(hull, x, z, D - 0.3) - y), x, z) for x, y, z in facts["edge"]]   # looked down on from under the lamps on the deck's edge
	bare = [e for e in edge if not e[0] < 0.03]
	rows.append(("the floor round the stern runs in to the wall under the deck's edge", len(edge) > 80 and not bare, f"{len(edge)} places, {len(bare)} off, the worst {max(edge)[0]:.2f} m at {max(edge)[1]:.1f}, {max(edge)[2]:.1f}"))
	return rows


def plan(outline):
	x, z = np.array(outline).T
	return abs(np.dot(x, np.roll(z, -1)) - np.dot(z, np.roll(x, -1))) / 2


CHECKS = {**{n: c for n, c in shipcheck.CHECKS.items() if n != "arrays"}, "sizes": check_sizes, "corners": check_corners, "edges": check_edges, "seams": check_seams, "ends": check_ends, "gear": check_gear, "moves": check_moves, "below": check_below, "nets": check_nets, "backs": check_backs, "open": check_open, "photos": check_photos, "halves": check_halves, "guns": check_guns, "manned": check_manned, "shaded": check_shaded, "bleed": check_bleed}   # she has no fixed radar faces

if __name__ == "__main__":
	sys.exit(shipcheck.run(ship(verify.Model(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), shipcheck.pictures(sys.argv[1])), CHECKS, sys.argv[3:]))
