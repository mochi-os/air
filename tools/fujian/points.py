# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ship file (fujian.json, claude/plans/air-fujian.md, Contract): what the engine, the flight core and the server read of her. The Ford's
# file's sections, and an armed ship's (air-defences.md, Points file). Places come from facts.json; the waterline, the regions' outlines and
# the lines of fire are read off the built triangles.
import json
import math
from pathlib import Path

import numpy as np

import arms
import atlas
import firing

SPEED = 100   # the end speed a shot is capped at, m/s: the Ford's, nothing being published of hers
BEHIND = 0.6   # metres of a radar face's region behind the face
MIDDLE = np.array([-27.0, 36.0, 27.35])   # inside the tower: the radar faces look away from it
SLACK = 0.2   # metres a region's outline may stray from her side
CEILING = 60.0   # degrees up, above which nothing counts against a radar face (claude/plans/air-defences.md, Points file)
STAND = {"cannon": 1.7, "launcher": 1.6, "decoy": 1.1}   # metres round its pivot that a weapon's own damage region takes in: its turning body but for the ends of its barrels


FINER = {"axis": 6, "keys": 5}   # decimals, where 3 would show: an axis carries a shuttle 98 m and turns a shaft 32 m long


def rounded(value, digits=3):
	if isinstance(value, dict):
		return {k: rounded(v, FINER.get(k, digits)) for k, v in value.items()}
	if isinstance(value, (list, tuple, np.ndarray)):
		return [rounded(v, digits) for v in value]
	return round(float(value), digits) + 0.0 if isinstance(value, (float, np.floating)) else value


def heading(x, z):
	return math.degrees(math.atan2(-z, x))


def catapults(layout):
	out = []
	for c in layout["catapults"]:
		(x, z), way = c["battery"], c["shuttle"]["direction"]
		(hx, z0), (_, z1) = c["deflector"]["hinge"]
		out.append({"number": c["number"], "x": x, "z": z, "heading": heading(way[0], way[2]), "stroke": c["stroke"], "speed": SPEED,
			"deflector": {"x": hx, "z": (z0 + z1) / 2, "width": abs(z1 - z0), "depth": c["deflector"]["depth"], "heading": 0.0}, "shuttle": c["shuttle"]["bar"], "holdback": c["holdback"]})
	return out


def landing(layout):
	g, deck = layout["landing"], layout["deck"]["height"]
	(ax, az), (bx, bz) = g["line"]
	wires = []
	for w in g["wires"]:
		ends = [[x, deck + 0.1, z] for x, z in w["ends"]]
		# along the landing line from the ramp to where the wire crosses it
		(px, _, pz), (qx, _, qz) = ends
		cross = (bx - ax) * (qz - pz) - (bz - az) * (qx - px)
		t = ((px - ax) * (qz - pz) - (pz - az) * (qx - px)) / cross
		wires.append({"number": w["number"], "x": t * math.dist((ax, az), (bx, bz)), "ends": ends})
	return {"line": g["line"], "angle": heading(bx - ax, bz - az), "ramp": g["ramp"], "wires": wires, "target": g["target"], "sheaves": [{"name": s["name"], "centre": s["centre"]} for s in g["sheaves"]], "supports": g["supports"], "barricade": g["barricade"]}


def deck(layout):
	# the deck's outline without the lifts' platforms, and each platform sharing its inboard corners with the notch it closes, as ship.ts reads them
	outline, lifts = [list(p) for p in layout["deck"]["outline"]], []
	for e in layout["elevators"]:
		plan = [list(p) for p in e["outline"]]
		for i in sorted(range(4), key=lambda i: abs(plan[i][1]))[:2]:
			plan[i] = list(min(outline, key=lambda p: math.dist(p, plan[i])))
			if math.dist(plan[i], e["outline"][i]) > 0.2:
				raise ValueError(f"lift {e['number']} stands away from its notch")
		lifts.append({"number": e["number"], "side": e["side"], "outline": plan})
	return outline, lifts


def waterline(layout, places):
	cut = firing.level(places, 1e-4)
	stern, stem = float(cut[:, :, 0].min()), float(cut[:, :, 0].max())
	xs = np.linspace(stern + 0.02, stem - 0.02, 40)
	port, starboard = firing.reach(cut, xs)
	half = (starboard - port) / 2
	return {"draught": -float(places[:, :, 1].min()), "entrance": math.degrees(math.atan2(float(np.interp(stem - 10, xs, half)), 10)), "waterline": {"stern": stern, "stem": stem, "half": [[x, h] for x, h in zip(xs, half)]}, "screws": layout["hull"]["screws"]}


def tight(layout, soup):
	# How high above the waterline her hull keeps water out, by place along her: the sill of the lowest hole that leads inside, each as built, and
	# the gallery deck, whose doors stand open, where there is none
	over, source, dark, holes = layout["aids"]["tight"]["over"], np.array(soup.source), np.isin(np.array(soup.paint), ("black", "dark")), []
	for name in layout["aids"]["tight"]["openings"]:
		mine = source == name
		place = soup.places[mine & dark if (mine & dark).any() else mine].reshape(-1, 3)   # the hole and not its frame
		assert len(place), f"{name} is not on her"
		holes.append((float(place[:, 0].min()), float(place[:, 0].max()), float(place[:, 1].min())))
	side = soup.places[source == "hull"].reshape(-1, 3)
	ends = sorted({float(side[:, 0].min()), float(side[:, 0].max())} | {x for hole in holes for x in hole[:2]})
	runs = []
	for a, b in zip(ends, ends[1:]):
		low = min([over] + [y for x0, x1, y in holes if x0 < (a + b) / 2 < x1])
		if runs and abs(runs[-1][2] - low) < 1e-6:
			runs[-1][1] = b
		elif b - a > 0.02:
			runs.append([a, b, low])
	return [[x, low] for a, b, low in runs for x in (a + 0.005, b - 0.005)]


def joints(layout, mounts):
	out = {j["node"]: {"motion": j["motion"], "axis": j["axis"], "drive": j["drive"], "keys": j["keys"], **{k: j[k] for k in ("follows", "rate", "pace") if k in j}} for j in layout["joints"]}
	for m in mounts:
		for part in m["hinges"]:
			name = part.split("_", 1)[-1]
			low, high = m["travel"].get(name) or m["ranges"].get(name, (-20, 85))
			out[f"{m['name']}_{name}"] = {"motion": "rotate", "axis": [0, 1, 0] if name == "train" else list(m["axis"]), "drive": f"degrees from rest, positive {'to port' if name == 'train' else 'muzzle up'}", "keys": [[low, math.radians(low)], [high, math.radians(high)]]}
	return out


def faces(layout):
	# the fixed radar faces: {name: corners}, foot then head, on the front of the plate the shape stands off the wall
	out = {}
	for p in layout["island"]["panels"]:
		kind, _, place = p["name"].partition("_")
		if kind in ("radar", "array") and place.split("_")[0] in ("forward", "aft"):
			corners = [np.array(q, float) for q in p["corners"]]
			out[f"array_{'large' if kind == 'radar' else 'small'}_{place}"] = [q + looking(corners, MIDDLE)[1] * p.get("thick", 0) for q in corners]
	return out


def looking(corners, middle):
	# a face's middle, the way it looks (away from the tower's middle), its width and height
	a, b, c, d = corners
	normal = np.cross(b - a, d - a)
	normal /= np.linalg.norm(normal)
	centre = (a + b + c + d) / 4
	if normal @ (centre - middle) < 0:
		normal = -normal
	return centre, normal, (np.linalg.norm(b - a) + np.linalg.norm(c - d)) / 2, (np.linalg.norm(d - a) + np.linalg.norm(c - b)) / 2


def drawn_in(cut, mount):
	# A level cut of her with what lies beside a weapon and outboard of it drawn in to just inboard of the weapon's own region
	x, _, z = mount["pivot"]
	radius, side, out = STAND[mount["name"].split("_")[0]], math.copysign(1, z), []
	ends, limit = (x - radius - 0.8, x + radius + 0.8), abs(z) - radius - SLACK - 0.05
	for a, b in cut:
		if max(a[0], b[0]) <= ends[0] or min(a[0], b[0]) >= ends[1] or max(side * a[1], side * b[1]) <= limit:
			out.append((a, b))
			continue
		at = sorted({0.0, 1.0} | {float(t) for e in ends if a[0] != b[0] and 0 < (t := (e - a[0]) / (b[0] - a[0])) < 1} | ({float(t)} if a[1] != b[1] and 0 < (t := (side * limit - a[1]) / (b[1] - a[1])) < 1 else set()))
		for s, t in zip(at, at[1:]):
			p, q = a + (b - a) * s, a + (b - a) * t
			if ends[0] <= (p[0] + q[0]) / 2 <= ends[1]:
				p, q = ((v[0], side * min(side * v[1], limit)) for v in (p, q))
			out.append((p, q))
	return np.array(out, float).reshape(-1, 2, 2)


def regions(layout, soup, mounts, arrays, radars):
	# The damage regions, and the island as solids to fly into: the same sections with the radars' faces left in
	table, source, node = layout["aids"]["regions"], np.array(soup.source), np.array(soup.node)
	solid = {e["name"] for e in layout["solids"]} | {e["name"] for g in layout["groups"].values() for e in g["solids"]} | {"hull", "flight_deck"}
	stand = tuple(m["name"] + "_" for m in mounts)
	body = soup.places[np.array([s in solid or s.startswith(stand) for s in source.tolist()])]
	# a weapon is a region of its own from the level under its pivot to its top, so that a hit there puts it out; its stand below that is hers
	floors = [max(v for v in table["levels"] if v <= m["pivot"][1]) for m in mounts]
	tops = [float(soup.places[np.isin(node, [m["name"] + "_train", m["name"] + "_elevation"])][..., 1].max()) for m in mounts]
	plating = soup.places[source == "hull"]   # under water her own plating alone: an outline round the rudders and shafts too would hold the open water between them
	tower = {e["name"] for e in layout["island"]["solids"] if not e["name"].startswith("radar_")}   # the turning radars have regions of their own

	def cut(low, high):
		made = firing.level(plating if high <= 0 else body, (low + high) / 2)
		for m, floor, top in zip(mounts, floors, tops):
			if low < top and high > floor:
				made = drawn_in(made, m)
		return made
	out, taken, solids = [], {name: [] for name in arrays}, []
	for name, x0, x1, y0, y1, holds in table["hull"]:
		levels = [v for v in table["levels"] if y0 <= v <= y1]
		prisms = [{"outline": o, "bottom": low, "top": high} for low, high in zip(levels, levels[1:]) for o in firing.outlines(cut(low, high), x0, x1, SLACK, 0.5)]
		out.append({"name": name, "prisms": prisms, "holds": list(holds)})
	for name, y0, y1, holds in table["island"]:
		pick = {s for s in tower if s.startswith("mast_") == (name == "mast")}
		mesh, prisms = soup.places[np.isin(source, sorted(pick))], []
		breaks = sorted({round(float(v), 2) for c in arrays.values() for v in (c[0][1], c[3][1]) if y0 < v < y1} | set(table["steps"][name]))
		breaks = [v for i, v in enumerate(breaks) if not i or v - breaks[i - 1] > 0.12] + ([breaks[-1]] if breaks[-1] - breaks[-2] <= 0.12 else [])
		for low, high in zip(breaks, breaks[1:]):
			y = (low + high) / 2
			for outline in firing.outlines(firing.level(mesh, y), -170, 170, SLACK, 0.1):
				solids.append({"outline": outline, "bottom": low, "top": high})
				for face, c in arrays.items():
					foot, head = (c[0][1] + c[1][1]) / 2, (c[2][1] + c[3][1]) / 2
					if foot - 0.1 < y < head + 0.1:
						t = min(1, max(0, (y - foot) / (head - foot)))
						a, b = c[0] + (c[3] - c[0]) * t, c[1] + (c[2] - c[1]) * t
						outline, box = firing.notched(outline, a[[0, 2]], b[[0, 2]], BEHIND)
						if box:
							taken[face].append({"outline": box, "bottom": low, "top": high})
				prisms.append({"outline": outline, "bottom": low, "top": high})
		out.append({"name": name, "prisms": prisms, "holds": list(holds)})
	x, z, radius, y0, y1 = table["aids"]
	out.append({"name": "aids", "prisms": [{"outline": firing.ring(x, z, radius), "bottom": y0, "top": y1}], "holds": ["aids"]})
	out += [{"name": name, "prisms": prisms, "holds": [name]} for name, prisms in taken.items()]
	for r in radars:
		turning = soup.places[node == r["turn"]].reshape(-1, 3)
		x, y, z = r["centre"]
		out.append({"name": r["name"], "prisms": [{"outline": firing.ring(x, z, float(np.hypot(turning[:, 0] - x, turning[:, 2] - z).max())), "bottom": float(turning[:, 1].min()), "top": float(turning[:, 1].max())}], "holds": [r["name"]]})
	for m, floor, top in zip(mounts, floors, tops):
		out.append({"name": m["name"], "prisms": [{"outline": firing.ring(m["pivot"][0], m["pivot"][2], STAND[m["name"].split("_")[0]]), "bottom": floor, "top": top}], "holds": [m["name"]]})
	mast = soup.places[np.isin(source, sorted(s for s in tower if s.startswith("mast_")))].reshape(-1, 3)
	return out, {"prisms": solids, "mast": {"position": [float(mast[:, i].min() + mast[:, i].max()) / 2 for i in (0, 2)], "top": float(soup.places[node == "island"][..., 1].max())}}


def points(layout, soup, folder=None):
	aids, node = layout["aids"], np.array(soup.node)
	mounts, arrays = arms.mounts(layout), faces(layout)
	seen = {name: looking(c, MIDDLE) for name, c in arrays.items()}
	whole = firing.Ship(soup.places[~np.char.startswith(np.array(soup.source), "halyard_")], 9)   # a rope hides nothing from a radar face metres across, though it stops a round

	def work(job):
		kind, it = job
		if kind == "mount":
			mine = [f"{it['name']}_{part.split('_', 1)[-1]}" for part in it["hinges"]]
			tilts = np.isin(node, [it["name"] + "_elevation", it["covers"] or ""])
			own = np.isin(node, mine) | tilts
			return own & ~tilts, tilts, firing.mount_clear(it, firing.Ship(soup.places[~own], 9))
		return firing.face_clear(*seen[it][:2], whole, 0.33, CEILING)
	found = firing.shared([("mount", m) for m in mounts] + [("face", n) for n in arrays], work, folder)
	bodies = firing.cleared([({k: m[k] for k in ("name", "pivot", "trunnion", "axis", "heading", "travel", "tilt")}, *f) for m, f in zip(mounts, found)], soup.places, folder)
	clear = [lines for lines, _ in bodies] + found[len(mounts):]
	for m, (_, train) in zip(mounts, bodies):   # a mount trains no farther than its own body clears the ship
		m["travel"] = {**m["travel"], "train": train}
	outline, lifts = deck(layout)
	(x0, x1), (z0, z1) = atlas.DECK
	parts, island = regions(layout, soup, mounts, arrays, aids["radars"])
	return rounded({
		"frame": {"origin": "centreline, deployed waterline, 0.5 m aft of midway along the flight deck", "axes": "x forward, y up, z starboard, metres"},
		"deck": {"height": layout["deck"]["height"], "outline": outline}, "catapults": catapults(layout), "landing": landing(layout), "lens": aids["lens"], "parking": aids["parking"], "lights": aids["lights"],
		"vehicles": [], "island": island, "hull": {**waterline(layout, soup.places[np.array(soup.source) == "hull"]), "tight": tight(layout, soup)}, "elevators": lifts, "texture": {"x": [x0, x1], "z": [z0, z1], "pixels": list(atlas.SIZES["deck"])},
		"mounts": [{"name": m["name"], "weapon": m["weapon"], "train": m["name"] + "_train", "elevation": m["name"] + "_elevation", "pivot": m["pivot"], "trunnion": m["trunnion"], "heading": m["heading"],
			"muzzles": m["muzzles"], "travel": m["travel"], "laid": m["tilt"], **({"covers": m["covers"]} if m["covers"] else {}), "clear": c} for m, c in zip(mounts, clear)],
		"directors": [], "launchers": [], "cells": [], "vents": [],
		"arrays": [{"name": n, "centre": c, "normal": v, "width": w, "height": h, "clear": k} for (n, (c, v, w, h)), k in zip(seen.items(), clear[len(mounts):])],
		"radars": aids["radars"], "regions": parts, "joints": joints(layout, mounts)})


def write(document, path):
	# one entry to a line, for a file that reads and compares well
	lines = []
	for key, value in document.items():
		text = json.dumps(value)
		if isinstance(value, list) and value and isinstance(value[0], dict):
			text = "[\n" + ",\n".join("  " + json.dumps(v) for v in value) + "\n ]"
		elif key in ("joints", "lights"):
			text = "{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in value.items()) + "\n }"
		lines.append(f" {json.dumps(key)}: {text}")
	Path(path).write_text("{\n" + ",\n".join(lines) + "\n}\n")
