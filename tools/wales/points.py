# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ship file (wales.json, claude/plans/air-wales.md, Contract): what the engine, the flight core and the server read of her. The Ford's file's
# sections less what she lacks (catapults, wires, lens), an armed ship's (air-defences.md, Points file), and a ramp's: its curve, the takeoff lane,
# the landing spots and the rolling landing. Places come from facts.json; the waterline, the regions' outlines and the lines of fire are read
# off the built triangles.
import json
import math
from pathlib import Path

import numpy as np

import arms
import atlas
import firing

SLACK = 0.2   # metres a region's outline may stray from her side
BODY = 1.15   # metres from a gun's pivot to the edge of its region, over its turning body but not its barrels, as HMS Defender's


def rounded(value, digits=3):
	if isinstance(value, dict):
		return {k: rounded(v, digits) for k, v in value.items()}
	if isinstance(value, (list, tuple, np.ndarray)):
		return [rounded(v, digits) for v in value]
	return round(float(value), digits) + 0.0 if isinstance(value, (float, np.floating)) else value


def deck(layout):
	# the deck's outline without the lifts' platforms, and each platform
	return [list(p) for p in layout["deck"]["pieces"][0]["outline"]], [{"number": int(e["name"][-1]), "side": e["side"], "outline": [list(p) for p in e["outline"]]} for e in layout["elevators"]]


def waterline(layout, places):
	cut = firing.level(places, 1e-4)
	stern, stem = float(cut[:, :, 0].min()), float(cut[:, :, 0].max())
	xs = np.linspace(stern + 0.02, stem - 0.02, 40)
	port, starboard = firing.reach(cut, xs)
	half = (starboard - port) / 2
	return {"draught": -float(places[:, :, 1].min()), "entrance": math.degrees(math.atan2(float(np.interp(stem - 10, xs, half)), 10)), "waterline": {"stern": stern, "stem": stem, "half": [[x, h] for x, h in zip(xs, half)]}, "screws": layout["hull"]["screws"]}


def tight(layout, places):
	# How high her hull keeps water out, by place along her: to the sill of her lowest opening that leads inside. The anchors' and the galleries'
	# pockets are lower, and closed at the back.
	sills = [min(y for _, y, _ in p["corners"]) for name, group in layout["groups"].items() if not name.startswith("island") for p in group.get("panels", []) if p.get("cut") and "pocket" not in p["name"]]
	return [[float(places[:, :, 0].min()), min(sills)], [float(places[:, :, 0].max()), min(sills)]]


def joints(layout, mounts):
	out = {j["node"]: {"motion": j["motion"], "axis": j["axis"], "drive": j["drive"], "keys": j["keys"], **{k: j[k] for k in ("follows", "rate", "pace") if k in j}} for j in layout["joints"]}
	for m in mounts:
		for name in ("train", "elevation"):
			low, high = m["travel"][name]
			out[f"{m['name']}_{name}"] = {"motion": "rotate", "axis": [0, 1, 0] if name == "train" else list(m["axis"]), "drive": f"degrees from rest, positive {'to port' if name == 'train' else 'muzzle up'}", "keys": [[low, math.radians(low)], [high, math.radians(high)]]}
	return out


def half(outline, side):
	# The part of an outline on one side of her middle: port is -1, starboard 1
	out = []
	for (a, b), (c, d) in zip(outline, outline[1:] + outline[:1]):
		if b * side >= 0:
			out.append([a, b])
		if b * d < 0:
			out.append([a + (c - a) * b / (b - d), 0.0])
	return out if len(out) > 2 and max(abs(z) for _, z in out) > 0.1 else None


def regions(layout, soup, mounts, radars):
	# The damage regions, and the islands as solids to fly into: the same sections
	table, source, node = layout["aids"]["regions"], np.array(soup.source), np.array(soup.node)
	solid = {e["name"] for e in layout["solids"]} | {"hull", "flight_deck", "ramp"}
	# her galleries' floors and walls are hers too; their rails, nets and pipes are not
	solid |= {f"{group}:{e['name']}{end}" for group in ("sides", "walls", "stern", "galleries") for kind in ("solids", "panels") for e in layout["groups"][group][kind] if not any(w in e["name"] for w in ("rail", "net", "pipe")) for end in ("", "_recess")}
	body = soup.places[np.array([s in solid or s.startswith("below:") for s in source.tolist()])]
	stands, floors = [], []
	for m in mounts:   # a gun is a region of its own from the level under its pivot up, so that a hit there puts it out; its stand below that is the ship's
		x, y, z = m["pivot"]
		floor = max(v for v in table["levels"] if v <= y)
		stand = soup.places[np.char.startswith(source, m["name"] + "_")]
		core, ring = [], firing.ring(x, z, 1.0)   # open at some levels: it counts as solid round its pivot
		for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]):
			low, high, over, under = (a, y - 1.3, b), (a, floor, b), (c, floor, d), (c, y - 1.3, d)
			core += [(low, under, over), (low, over, high)]
		stands.append(np.concatenate([stand, np.array(core, stand.dtype)]))
		floors.append((floor, float(stand[..., 1].max())))

	def cut(low, high):
		return firing.level(np.concatenate([body, *(s for s, (floor, _) in zip(stands, floors) if low < floor)]), (low + high) / 2)
	out, solids, masts = [], [], []
	for name, x0, x1, y0, y1, holds in table["hull"]:
		levels = [v for v in table["levels"] if y0 <= v <= y1]
		prisms = [{"outline": o, "bottom": low, "top": high} for low, high in zip(levels, levels[1:]) for o in firing.outlines(cut(low, high), x0, x1, SLACK, 0.5)]
		if name not in table["halved"]:
			out.append({"name": name, "prisms": prisms, "holds": list(holds)})
			continue
		for side, sign in (("port", -1), ("starboard", 1)):
			halves = [{**p, "outline": o} for p in prisms if (o := half(p["outline"], sign))]
			out.append({"name": f"{name}_{side}", "prisms": halves, "holds": list(holds)})
	for island, sections in table["islands"].items():
		names = {e["name"] for e in layout["groups"][island]["solids"] if e["name"] in table["parts"][island]}
		here = soup.places[np.isin(source, [f"{island}:{n}" for n in names])]
		for name, y0, y1, holds in sections:
			breaks = table["steps"][name]
			prisms = [{"outline": o, "bottom": low, "top": high} for low, high in zip(breaks, breaks[1:]) for o in firing.outlines(firing.level(here, (low + high) / 2), -170, 170, SLACK, 0.1)]
			solids += prisms
			out.append({"name": name, "prisms": prisms, "holds": list(holds)})
		highest = here.reshape(-1, 3)
		head = highest[highest[:, 1] > highest[:, 1].max() - 1]
		masts.append({"position": [float(head[:, i].min() + head[:, i].max()) / 2 for i in (0, 2)], "top": float(soup.places[np.char.startswith(source, island + ":")][..., 1].max())})
	x, z, radius, y0, y1 = table["aids"]
	out.append({"name": "aids", "prisms": [{"outline": firing.ring(x, z, radius), "bottom": y0, "top": y1}], "holds": ["aids"]})
	for r in radars:
		turning = soup.places[node == r["turn"]].reshape(-1, 3)
		x, y, z = r["centre"]
		out.append({"name": r["name"], "prisms": [{"outline": firing.ring(x, z, float(np.hypot(turning[:, 0] - x, turning[:, 2] - z).max())), "bottom": float(turning[:, 1].min()), "top": float(turning[:, 1].max())}], "holds": [r["name"]]})
	for m, (floor, top) in zip(mounts, floors):
		out.append({"name": m["name"], "prisms": [{"outline": firing.ring(m["pivot"][0], m["pivot"][2], BODY), "bottom": floor, "top": top}], "holds": [m["name"]]})
	masts.sort(key=lambda m: -m["top"])
	return out, {"prisms": solids, "mast": masts[0], "masts": masts}


def points(layout, soup, folder=None):
	aids, node, mounts = layout["aids"], np.array(soup.node), arms.mounts(layout)

	def work(m):
		return firing.mount_clear(m, firing.Ship(soup.places[~np.isin(node, [f"{m['name']}_train", f"{m['name']}_elevation"])], 9))
	clear = firing.shared(mounts, work, folder)
	outline, lifts = deck(layout)
	(x0, x1), (z0, z1) = atlas.DECK
	skin = soup.places[np.array(soup.source) == "hull"]
	parts, island = regions(layout, soup, mounts, aids["radars"])
	return rounded({
		"frame": {"origin": "centreline, deployed waterline, midway along the flight deck", "axes": "x forward, y up, z starboard, metres"},
		"deck": {"height": layout["deck"]["height"], "outline": outline}, "ramp": layout["ramp_curve"], "takeoff": layout["takeoff"], "spots": layout["spots"], "rolling": layout["rolling"], "coating": aids["coating"],
		"indicators": aids["indicators"], "parking": aids["parking"], "lights": aids["lights"], "vehicles": [], "island": island, "hull": {**waterline(layout, skin), "tight": tight(layout, skin)}, "elevators": lifts,
		"texture": {"x": [x0, x1], "z": [z0, z1], "pixels": list(atlas.SIZES["deck"])},
		"mounts": [{"name": m["name"], "weapon": m["weapon"], "train": m["name"] + "_train", "elevation": m["name"] + "_elevation", "pivot": m["pivot"], "trunnion": m["trunnion"], "heading": m["heading"],
			"muzzles": m["muzzles"], "travel": m["travel"], "laid": 0, "clear": c} for m, c in zip(mounts, clear)],
		"directors": [], "launchers": [], "cells": [], "vents": [], "arrays": [],
		"radars": aids["radars"], "regions": parts, "joints": {n: {**j, "keys": [[round(float(v), 5) for v in k] for k in j["keys"]]} for n, j in joints(layout, mounts).items()}})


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
