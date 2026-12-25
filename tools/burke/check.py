# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The checks on the Arleigh Burke's built model and points file: the ones any ship
# takes (../shipcheck.py), and her own: facts.json's sizes measured back off the
# exported triangles, the corners the photos place, and her cells, tubes, doors
# and lamps where the points file has them. test_check.py breaks each in turn.
#
# usage: python3 -B check.py MODEL.glb POINTS.json [CHECK ...]
import copy
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "verify"), str(HERE.parent), str(HERE)]
import model as verify  # noqa: E402
import shipcheck  # noqa: E402
from shipcheck import compass, distance, struck  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
L = FACTS["layout"]
BAND = L["waterline"]["band"]
SHEETS = ("hull", "house", "deck", "gear", "fittings", "marks")
PLAIN = ("glass", "lights", "net", "rail")
WORDS = ("bridge", "communications", "hangar", "machinery", "operations", "steering")
SHELL = ("hull", "deck", "deckhouse", "stacks", "hangar_door_port", "hangar_door_starboard")   # what the regions fill
LAID = [m["name"] for m in L["mounts"]["list"] if m["kind"] != "torpedo"]
def reach(triangles, axis, at, toward):
	# How far triangles reach in a direction where a plane square to one axis cuts them
	d = triangles[..., axis] - at
	cut = (d.min(1) < 0) & (d.max(1) >= 0)
	d, p = d[cut], triangles[cut]
	far = [-math.inf]
	for a, b in ((0, 1), (1, 2), (2, 0)):
		over = (d[:, a] < 0) != (d[:, b] < 0)
		t = (d[over, a] / (d[over, a] - d[over, b]))[:, None]
		far += list((p[over, a] + (p[over, b] - p[over, a]) * t) @ np.array(toward, float))
	return max(far)


BLED = {"hull": 0.0002, "house": 0.0005, "deck": 0.0002, "gear": 0.002, "fittings": 0.002, "marks": 0.0005}   # the most of each sheet that may take on another paint's colour at an eighth of its size


def check_dome(s):
	# Her stem below the band, the sonar dome and the tail it runs out in, where the launch and dock photos put them
	marks, slack = L["dome"]["marks"], L["dome"]["slack"]
	bow = s.parts["hull"][s.parts["hull"][..., 0].max(1) > 40]
	dome = bow[bow[..., 1].min(1) < BAND - 6.8]
	misses = {
		"her stem below the band": [reach(bow, 1, y + BAND, (1, 0, 0)) - x for x, y in marks["stem"]],
		"her keel, the dome's tail and its foot": [-reach(bow, 0, x, (0, -1, 0)) - BAND - y for x, y in marks["foot"]],
		"the sonar dome's breadth": [reach(dome, 0, x, (0, 0, side)) - z for x, z in marks["plan"] for side in (1, -1)],
		"the skin round the dome": distance([(x, y + BAND, z * side) for x, y, z in marks["skin"] for side in (1, -1)], bow)}
	return [(f"{what}, where the photos put it", len(m) > 12 and np.abs(m).max() < slack, f"{len(m)}, half within {np.median(np.abs(m)):.2f} m, the worst {np.abs(m).max():.2f}") for what, m in misses.items()]


# Every moving part and the node it rides on, None for the ship herself
JOINTS = {**{f"{m}_train": None for m in LAID}, **{f"{m}_elevation": f"{m}_train" for m in LAID}, **{f"radar_{r}_turn": None for r in ("horizon", "navigation")}, **{f"hangar_door_{side}": None for side in ("port", "starboard")}}

# What was guessed, by its text in facts.json: (how many times it says so, what and why)
GUESSES = {
	"about": (1, "says what the notes mean by a guess; none of its own"),
	"markings.tees.method": (1, "the source's own word for how it was read; measured on her from above instead"),
	"markings.circle.method": (1, "the same"),
	"layout.below.source": (1, "her form under water, shafts and rudders, to a metre: drawings give the draught and the screws, a few photos of sisters in dock the rest"),
	"layout.below.note": (1, "the sections' form, shafts, struts and rudders, set beside photos of sisters in dock"),
	"layout.dome.note": (1, "the curve of the sonar dome's underside, and how her breadth closes over its tail: no photo looks up at it"),
	"layout.hull.note": (1, "that the stem's narrow face is an arc lying on both plates: one photo's shading"),
	"layout.mast.note": (1, "how deep the shoes under the mast's legs are: the photos fix only their width"),
	"layout.after.note": (1, "the starboard wall behind the boats: hidden by them in every solved photo"),
	"layout.fittings.note": (1, "small gear between places seen, and what lies inside vents and hoods: too few pixels, or dark"),
	"layout.mounts.note": (1, "the illuminators' travel: no source gives it"),
	"layout.cells.note": (1, "how far a launch cell's lid opens: no source gives it"),
	"layout.travel.source": (1, "the machine guns' train and the illuminators' travel"),
	"layout.travel.note": (1, "the same"),
	"layout.regions.source": (1, "her arrangement below decks and the navigation radar's rate: nothing published"),
	"layout.regions.note": (2, "the same"),
	"layout.lights.source": (1, "the lights but the port one: no photo shows them"),
	"layout.paint.ships.note": (1, "that the back of Lucas's gun house is plain: no photo shows it, and its sides are"),
	"layout.paint.note": (2, "the finishes no photo shows beside a known one, and all wear: she is new"),
}


def ship(model, points, pictures=None):
	out = shipcheck.Ship(model, points, JOINTS, SHEETS, PLAIN, WORDS, 4.0, SHELL)
	out.pictures = pictures
	return out


def aimed(s):
	# The ship with her illuminators among her mounts, each looking out from its feed, which the points file leaves out
	import points
	feeds = {m["name"]: m["muzzles"] for m in points.mounts() if m["kind"] == "director"}
	out = copy.copy(s)
	out.points = {**s.points, "mounts": s.points["mounts"] + [{**d, "muzzles": [list(map(float, q)) for q in feeds[d["name"]]]} for d in s.points["directors"]]}
	return out


def bare(s):
	# The ship without what hangs under her hull aft: her shafts, struts, screws and rudders, which no region fills
	hull, keel = s.parts["hull"], np.array(L["below"]["keel"])[::-1]
	low = (hull[..., 0].max(1) < -30) & (hull[..., 1].mean(1) - BAND < np.interp(hull[..., 0].mean(1), keel[:, 0], keel[:, 1]) - 0.05)
	out = copy.copy(aimed(s))
	out.parts = {**s.parts, "hull": hull[~low]}
	return out


def covers(s):
	# The ship without what lies level with a radar's cover and is no part of it: the house's wall runs on beside the forward two. A line of
	# sight leaves the cover's front, so nothing level with it could stand in its way
	whole, spare = s.whole, np.zeros(len(s.whole), bool)
	normals = np.cross(whole[:, 1] - whole[:, 0], whole[:, 2] - whole[:, 0])
	normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-14)[:, None]
	middle = whole.mean(1)
	for a in s.points["arrays"]:
		c, n = np.array(a["centre"]), np.array(a["normal"])
		level = np.flatnonzero((np.abs((middle - c) @ n) < 0.02) & (normals @ n > 0.999) & (np.linalg.norm(middle - c, axis=1) < 4))
		if len(level):
			corners = np.unique(whole[level].round(3).reshape(-1, 3), axis=0, return_inverse=True)[1].reshape(-1, 3)
			mine = np.zeros(len(level), bool)
			mine[np.argmin([distance([c], t[None])[0] for t in whole[level]])] = True
			while (more := np.isin(corners, corners[mine]).any(1)).sum() > mine.sum():
				mine = more
			spare[level[~mine]] = True
	out = copy.copy(s)
	out.whole = whole[~spare]
	return out


def top(triangles, x, z):
	# The highest surface over a place in her plan, nan where there is none
	near = triangles[(triangles[..., 0].min(1) <= x) & (triangles[..., 0].max(1) >= x) & (triangles[..., 2].min(1) <= z) & (triangles[..., 2].max(1) >= z)]
	a, b, c = (near[:, i][:, (0, 2)] for i in range(3))
	turn = lambda q, r: (r[:, 0] - q[:, 0]) * (z - q[:, 1]) - (r[:, 1] - q[:, 1]) * (x - q[:, 0])
	u, v, w = turn(b, c), turn(c, a), turn(a, b)
	size = u + v + w
	on = (np.abs(size) > 1e-9) & (((u >= 0) & (v >= 0) & (w >= 0)) | ((u <= 0) & (v <= 0) & (w <= 0)))
	return float((((u * near[:, 0, 1] + v * near[:, 1, 1] + w * near[:, 2, 1]) / np.where(on, size, 1))[on]).max()) if on.any() else math.nan


def across(triangles, x0, x1):
	# Which triangles reach into a stretch of her length
	return (triangles[..., 0].max(1) > x0) & (triangles[..., 0].min(1) < x1)


def topped(triangles, x):
	# How high triangles reach where a plane across the ship cuts them
	d = triangles[..., 0] - x
	cut = (d.min(1) < 0) & (d.max(1) >= 0)
	d, y = d[cut], triangles[cut][..., 1]
	tops = [-math.inf]
	for a, b in ((0, 1), (1, 2), (2, 0)):
		over = (d[:, a] < 0) != (d[:, b] < 0)
		p, q = d[over, a], d[over, b]
		tops += list(y[over, a] + p / (p - q) * (y[over, b] - y[over, a]))
	return max(tops)


def check_bow(s):
	# The shared check of a bow: from the dome's tail to its nose. She is photographed with less than her full load aboard
	full = FACTS["overall"]["displacement"]["value"] * 1.01605
	return shipcheck.check_bow(s, 48.5, -0.6, 67.05, (0.91 * full, 1.02 * full))


def check_sizes(s):
	rows, hull, metres = [], s.parts["hull"], {"ft": 0.3048, "in": 0.0254, "m": 1.0}

	def cited(*path):
		entry = FACTS
		for k in path:
			entry = entry[k]
		entry = entry["values"][0] if "values" in entry else entry
		value = np.array(entry["value"], float) * metres[entry["unit"]]
		return float(value) if value.ndim == 0 else value

	def size(what, measured, fact, slack):
		rows.append((what, abs(measured - fact) <= slack, f"{measured:.2f} m, {fact:.2f} in the facts, within {slack}"))
	size("length", float(np.ptp(np.concatenate([hull, s.parts["deck"]])[..., 0])), cited("overall", "length"), 0.3)
	above = hull[hull[..., 1].min(1) > BAND]
	size("beam", float(np.ptp(above[..., 2])), cited("overall", "beam", "greatest"), 0.3)
	water = s.points["hull"]["waterline"]
	half = np.array(water["half"])
	size("beam at the waterline", 2 * float(half[:, 1].max()), cited("overall", "beam", "waterline"), 0.7)
	rows.append(("waterline read off the hull", distance([[x, 0, z] for x, z in half], hull).max() < 0.06, f"{water['stern']} to {water['stem']}"))
	tight = np.array(s.points["hull"]["tight"])
	tops = np.array([topped(hull, x) for x in tight[:, 0]])
	rows.append(("kept tight up to the hull's upper edge", (np.diff(tight[:, 0]) > 0).all() and np.ptp(tight[:, 0]) > 150 and abs(tops - tight[:, 1]).max() < 0.15, f"furthest off {abs(tops - tight[:, 1]).max():.3f} m"))
	size("draught", -float(hull[..., 1].min()), cited("overall", "draught"), 0.3)
	size("draught in the points file", s.points["hull"]["draught"], -float(hull[..., 1].min()), 0.01)
	for d in s.points["directors"]:
		own = s.parts[d["elevation"]]
		way = np.array([math.sin(math.radians(d["heading"])), 0, math.cos(math.radians(d["heading"]))])
		size(f"{d['name']}: its dish", float(np.ptp(own @ way)), cited("illuminator", "dish"), 0.12)
	cannon = next(m for m in s.points["mounts"] if m["name"] == "cannon_aft")
	size("the close-in gun's height", float(max(s.parts[cannon[k]][..., 1].max() for k in ("train", "elevation"))) - cannon["pivot"][1], L["mounts"]["cannon"], L["mounts"]["slack"])
	size("her screws", s.points["hull"]["screws"]["diameter"], cited("propeller", "diameter"), 0.02)
	aft = np.array([c["position"] for c in s.points["cells"] if c["group"] == "cells_aft"])
	long_, wide, _ = cited("launcher", "strike")
	size("eight launcher modules' length", float(np.ptp(aft[:, 0])) + L["cells"]["lid"][0], long_, 0.6)
	size("eight launcher modules' breadth", float(np.ptp(aft[:, 2])) + L["cells"]["lid"][1], wide, 0.6)
	high, wide, _ = cited("radar", "array")
	for a in s.points["arrays"]:
		size(f"{a['name']}: its height", a["height"], high, 0.2)
		size(f"{a['name']}: its breadth", a["width"], wide, 0.2)
	return rows


def check_landmarks(s):
	# Every corner the photos place lies on the built ship
	marks = L["landmarks"]
	names = list(marks["points"])
	off = distance([np.array(marks["points"][n]) + (0, BAND, 0) for n in names], s.whole)
	worst = [f"{names[i]} {off[i]:.2f}" for i in np.argsort(-off)[:4]]
	bow = np.array(list(marks["bow"]["points"].values())) + (0, BAND, 0)
	miss = distance(np.concatenate([bow, bow * (1, 1, -1)]), s.parts["hull"])
	return [("the bow's plating where the photos place it", len(bow) == 17 and miss.max() < marks["bow"]["slack"], f"{len(bow)} points a side, half within {np.median(miss):.2f} m, the worst {miss.max():.2f}"),
		("the photos' corners on the ship", len(names) > 60 and off.max() < marks["slack"], f"{len(names)}, half within {np.median(off):.2f} m; worst {', '.join(worst)}"),
		("the photos' corners on the ship, most of them", np.quantile(off, 0.8) < 0.15, f"four in five within {np.quantile(off, 0.8):.2f} m")]


def check_gear(s):
	# What the engine and the server take from the points file, where the model has it
	rows, points, model = [], s.points, s.model
	hatches, vents = points["cells"], points["vents"]
	groups = {g: sum(c["group"] == g for c in hatches) for g in ("cells_forward", "cells_aft")}
	rows.append(("her cells", groups == {"cells_forward": 32, "cells_aft": 64} and len(hatches) == FACTS["fit"]["cells"]["value"] and len(vents) == FACTS["fit"]["modules"]["value"], f"{groups}, {len(vents)} vents"))
	size = {"cell": L["cells"]["lid"], "vent": L["cells"]["vent"]}
	every = hatches + vents
	at = np.array([c["position"] for c in every])
	off = distance(at, s.parts["lids"])
	rows.append(("each cell on its lid", off.max() < 0.02, f"{len(at)}, worst {off.max() * 1000:.0f} mm"))
	numbers = [(c["group"], c["pattern"], c["number"]) for c in every]
	rows.append(("cells numbered once", len(set(numbers)) == len(numbers), f"{len(numbers) - len(set(numbers))} twice"))
	reach = np.array([size[c["pattern"]][:2] for c in every]) / 2
	lap = [(numbers[i], numbers[j]) for i in range(len(at)) for j in range(i) if (np.abs(at[i] - at[j])[[0, 2]] < reach[i] + reach[j] - 0.001).all()]
	rows.append(("no two lids overlap", not lap, f"{lap[:3]}"))
	# under each lid its cell stands open
	rest = s.without("lids")
	shut = [numbers[i] for i, p in enumerate(at) if not p[1] - top(rest, p[0] + 0.05, p[2] + 0.05) > 1.0]
	rows.append(("each cell open under its lid", not shut, f"{len(shut)} shut: {shut[:4]}"))
	drawn = model.parts()
	rows.append(("the closed lids hidden in the game, a node and no joint", points["hidden"] == ["lids"] and "lids" in drawn and "lids" not in points["joints"], f"{points['hidden']}"))
	for name, lid in points["lids"].items():
		own = drawn[lid["node"]].reshape(-1, 3)
		off = distance([lid["middle"]], own.reshape(-1, 3, 3))[0]
		rows.append((f"the {name}'s lid: its middle on its top", off < 0.02 and abs(own[:, 0].max()) < 0.03, f"{off * 1000:.0f} mm; its hinge {own[:, 0].max() * 1000:.0f} mm from its edge"))
		a = math.radians(next(c["open"] for c in every if c["pattern"] == name))
		x, y = own[:, 0] * math.cos(a) + own[:, 1] * math.sin(a), -own[:, 0] * math.sin(a) + own[:, 1] * math.cos(a)
		over = y[x > 0.03].min() if (x > 0.03).any() else 1.0
		rows.append((f"the {name}'s lid: open, clear of the lids beyond its hinge", over > -0.005 and y.max() > size[name][0] * 0.8, f"lowest {over * 1000:.0f} mm over them, {y.max():.2f} m up"))
	for t in points["launchers"]:
		p = np.array([q["position"] for q in t["tubes"]])
		off = distance(p, s.parts["fittings"])
		rows.append((f"{t['name']}: tubes where they are drawn", off.max() < (0.21 if t["weapon"] == "torpedo" else 0.45) and all(abs(np.linalg.norm(q["direction"]) - 1) < 1e-3 for q in t["tubes"]), f"{len(p)}, worst {off.max() * 1000:.0f} mm"))
	doors = L["flight"]["doors"]
	for side, way in (("port", -1), ("starboard", 1)):
		name = f"hangar_door_{side}"
		own = s.parts[name]
		rows.append((f"{name}: folds to its head", abs(s.place[name][1] - own[..., 1].max()) < 0.05 and points["joints"][name]["keys"][-1][1] < 0.1, f"{(s.place[name][1] - own[..., 1].max()) * 1000:.0f} mm from its top edge"))
		eyes = [[-75, y + BAND, way * z] for y in np.linspace(doors["sill"] + 0.45, doors["head"] - 0.2, 7) for z in np.linspace(doors["z"][0] + 0.15, doors["z"][1] - 0.15, 7)]
		closed = struck(own, eyes, np.repeat([[1.0, 0, 0]], len(eyes), 0))
		rows.append((f"{name}: shuts its hangar", closed.all(), f"{int((~closed).sum())} of {len(eyes)} lines pass it"))
		others = s.without(name)
		behind = struck(others[across(others, -56.5, -53.0)], eyes, np.repeat([[1.0, 0, 0]], len(eyes), 0))
		rows.append((f"{name}: an opening behind it", not behind.any(), f"{int(behind.sum())} of {len(eyes)} lines meet a wall"))
	line = np.array(points["deck"]["height"])
	xs = np.linspace(line[0, 0] + 1, line[-1, 0] - 1, 9)
	off = max(abs(top(s.parts["deck"], x, z) - np.interp(x, line[:, 0], line[:, 1])) for x in xs for z in (-4.1, 0.3, 4.1))
	rows.append(("the flight deck's height", off < 0.06, f"worst {off * 1000:.0f} mm"))
	edge = np.array(points["deck"]["outline"])
	off = distance([[x, np.interp(x, line[:, 0], line[:, 1]), z] for x, z in edge], np.concatenate([s.parts["deck"], s.parts["hull"]]))
	rows.append(("the flight deck's outline", off.max() < 0.15, f"worst {off.max() * 1000:.0f} mm"))
	for name, lamp in points["lights"].items():
		off = distance(lamp["positions"], s.whole)
		rows.append((f"{name} lights on the ship", off.max() < 0.35, f"{len(off)}, worst {off.max() * 1000:.0f} mm"))
	rows.append(("side lights the right way round", points["lights"]["side_port"]["colour"] == "red" and points["lights"]["side_port"]["positions"][0][2] < 0 < points["lights"]["side_starboard"]["positions"][0][2], f"{points['lights']['side_port']['colour']} at z {points['lights']['side_port']['positions'][0][2]}"))
	return rows


def check_marks(s):
	# What identifies each ship that wears this model lies wholly on the marks sheet, so that one picture turns her into another. Every point
	# of a mark, as the painter draws it, is looked for on that sheet's faces, seen square on
	import paint
	own, rows = s.model.parts(materials=("marks",)), []
	rows.append(("marks sheet on the hull, the stack's badge and the gun house", set(own) == {"hull", "fittings", "gun_train"}, f"{sorted(own)}"))

	def grid(u, v, step):
		a, b = np.meshgrid(np.arange(*u, step), np.arange(*v, step))
		return a.ravel(), b.ravel()

	def lies(u, v, faces):
		# Whether each point falls in one of the triangles (T, 3, 2)
		out = np.zeros(len(u), bool)
		for t in faces:
			k = np.flatnonzero(~out & (u > t[:, 0].min() - 1e-3) & (u < t[:, 0].max() + 1e-3) & (v > t[:, 1].min() - 1e-3) & (v < t[:, 1].max() + 1e-3))
			if len(k):
				turn = [(b[0] - a[0]) * (v[k] - a[1]) - (b[1] - a[1]) * (u[k] - a[0]) for a, b in zip(t, np.roll(t, -1, 0))]
				out[k] = (np.min(turn, 0) > -1e-4) | (np.max(turn, 0) < 1e-4)
		return out

	def whole(what, u, v, ink, node, axes, side=None):
		t = own.get(node, np.zeros((0, 3, 3)))
		if side is not None:
			t = t[(t[..., 2].mean(1) > 0) == side]
		found = lies(u[ink], v[ink] + paint.BAND, t[..., axes])
		rows.append((f"{what}: whole on the marks sheet", len(found) > 100 and found.all(), f"{int(found.sum())} of {len(found)} points of it"))
	for ship, marks in paint.SHIPS.items():
		if ship == "note":
			continue
		for side, hand in ((False, "port"), (True, "starboard")):
			if "number" in marks:
				u, v = grid((58, 72), (3, 10), 0.04)
				ink = paint.number(u, v, side, marks["number"])[1] < 0
				whole(f"{ship}: her bow number to {hand}", u, v, ink, "hull", [0, 1], side)
				rows.append((f"{ship}: her bow number to {hand} inside its place", paint.within("number", u, v)[ink].all(), f"{u[ink].min():.2f} to {u[ink].max():.2f} along, {v[ink].min():.2f} to {v[ink].max():.2f} up"))
				u, v = grid((-79, -72), (1, 5), 0.02)
				ink = paint.quarter(u, v, side, marks["number"]) < 0
				whole(f"{ship}: her quarter's number to {hand}", u, v, ink, "hull", [0, 1], side)
				rows.append((f"{ship}: her quarter's number to {hand} inside its place", paint.within("quarter", u, v)[ink].all(), f"{u[ink].min():.2f} to {u[ink].max():.2f} along, {v[ink].min():.2f} to {v[ink].max():.2f} up"))
			if "badge" in marks:
				x, y, a, b = L["fittings"]["badge"]
				u, v = grid((x - 1.2, x + 1.2), (y - 1.4, y + 1.4), 0.03)
				# to within 0.03 m of its edge: the plate is an oval of straight sides on a leaning wall, and ends up to 0.027 m inside the painted one
				whole(f"{ship}: her badge to {hand}", u, v, np.hypot(u - x, np.maximum(np.abs(v - y) - (b - a), 0)) < a - 0.03, "fittings", [0, 1], side)
		if "name" in marks:
			u, v = grid((-6, 6), (0.5, 3), 0.02)
			n = {**paint.P["name"], **marks["name"]}
			ink = paint.union(*(paint.lettered(u, v, paint.LETTERS[c], left, n["foot"], n["wide"], n["high"], n["stroke"]) for c, left in zip(n["text"].replace(" ", ""), n["left"]))) < 0
			whole(f"{ship}: her name", u, v, ink, "hull", [2, 1])
			(z0, z1), (y0, y1) = paint.P["marked"]["name"][2], paint.P["marked"]["name"][1]
			rows.append((f"{ship}: her name inside its place", ((u[ink] > z0) & (u[ink] < z1) & (v[ink] > y0) & (v[ink] < y1)).all(), f"{u[ink].min():.2f} to {u[ink].max():.2f} across"))
	return rows


def check_bleed(s):
	return shipcheck.check_bleed(s, s.pictures, BLED)


CHECKS = {**shipcheck.CHECKS, "muzzles": lambda s: shipcheck.check_muzzles(aimed(s)), "clear": lambda s: shipcheck.check_clear(aimed(s)), "nodes": lambda s: shipcheck.check_nodes(aimed(s)), "regions": lambda s: shipcheck.check_regions(bare(s)), "arrays": lambda s: shipcheck.check_arrays(covers(s)),
	"sizes": check_sizes, "landmarks": check_landmarks, "dome": check_dome, "bow": check_bow, "gear": check_gear, "marks": check_marks, "bleed": check_bleed}

if __name__ == "__main__":
	sys.exit(shipcheck.run(ship(verify.Model(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), shipcheck.pictures(sys.argv[1])), CHECKS, sys.argv[3:]))
