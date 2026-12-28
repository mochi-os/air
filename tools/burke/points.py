# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The points file: where the engine and the server find what the Arleigh Burke
# carries (claude/plans/air-defences.md, Points file; air-burke.md, Contract).
# Places come from the shape's own modules; lines of fire, the waterline and the
# regions' outlines are read off the built triangles (../firing.py).
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE, HERE.parent) if str(p) not in sys.path]
import arms  # noqa: E402
import atlas  # noqa: E402
import below  # noqa: E402
import fittings  # noqa: E402
import firing  # noqa: E402
import parts  # noqa: E402
import ship  # noqa: E402

L = ship.L
UP = np.array([0, parts.LIFT, 0])   # from the band's heights, which facts.json has, to the water's
WEAPONS = {"gun": "gun_127", "cannon": "phalanx", "machine_gun": "gun_25", "torpedo": "torpedo"}   # the simulation's names for what each kind fires
SOLID = ("hull", "deck", "deckhouse", "stacks", "hangar_door_port", "hangar_door_starboard")   # what the regions fill, her doors shut
FLOOR = 4.0   # metres up, under which her own sides hide everything from the mounts
CEILING = 60.0   # degrees up, above which nothing counts against a radar face
SLACK = 0.12   # metres a region's outline may stray from her side
FLARE = 0.3   # metres her side may stand out past the outline read at a slab's middle height, or the slab is cut in two
THIN = 0.4   # metres: the least a slab is cut to
SIDES = (("port", -1), ("starboard", 1))


def rounded(value, digits=3):
	if isinstance(value, dict):
		return {k: rounded(v, digits) for k, v in value.items()}
	if isinstance(value, (list, tuple, np.ndarray)):
		return [rounded(v, digits) for v in value]
	return round(float(value), digits) + 0.0 if isinstance(value, (float, np.floating)) else value


# --- what she carries -------------------------------------------------------------

def mounts():
	# Everything that trains, as firing.py reads it: heights over the water, the bearing and the elevation each rests at
	out = []
	for m in arms.mounts():
		entry = {"name": m["name"], "kind": m["kind"], "pivot": m["pivot"] + UP, "heading": m["heading"], "tilt": m.get("laid", 0), "travel": m["travel"], "muzzles": [q + UP for q in m["muzzles"]]}
		if "elevation" in m:
			entry.update(trunnion=m["trunnion"] + UP, axis=m["axis"])
		out.append(entry)
	return out


def faces():
	# The four radar faces: {name: (corners in order, middle of the face, the way it looks, width, height)}
	out = {}
	for end in ("forward", "aft"):
		a = L["arrays"][end]
		n = np.array(a["normal"], float)
		corners = np.array([np.array(c, float) - n * (np.array(c) @ n - a["d"]) for c in a["corners"]]) + UP
		n = n / np.linalg.norm(n)
		for side, s in SIDES:
			way = (1, 1, s)
			c, look = corners * way, n * way
			right = np.cross((0, 1, 0), look)
			right /= np.linalg.norm(right)
			up = np.cross(look, right)
			out[f"radar_{end}_{side}"] = (c, c.mean(0), look, float(np.ptp(c @ right)), float(np.ptp(c @ up)))
	return out


def chord(corners, y):
	# Where a level line crosses a face's outline: two places (x, z), or None
	hits = []
	for p, q in zip(corners, np.roll(corners, -1, 0)):
		if (p[1] > y) != (q[1] > y):
			hits.append((p + (q - p) * (y - p[1]) / (q[1] - p[1]))[[0, 2]])
	return hits if len(hits) == 2 and np.linalg.norm(hits[0] - hits[1]) > 0.3 else None


def launchers():
	out = []
	for m in mounts():
		if m["kind"] == "torpedo":
			out.append({"name": m["name"], "weapon": "torpedo", "door": None, "tubes": [{"position": q, "direction": [1, 0, 0]} for q in m["muzzles"]]})
	d, (y0, y1) = L["decoys"], L["decoys"]["heights"]
	for side, s in SIDES:
		tubes = []
		*chaff, (ahead, beside) = d["places"]
		for x, z in chaff:
			# under each of these covers a launcher's six tubes, in two rows of three, at their cited angles
			for k, angle in enumerate(arms.FACTS["decoys"]["tubes"]["value"]):
				a = math.radians(angle)
				tubes.append({"position": np.array([x + (k % 3 - 1) * 0.2, y0 + 1.3 + 0.3 * (k // 3), s * (z + 0.12 - 0.15 * (k // 3))]) + UP, "direction": [0, math.sin(a), s * math.cos(a)]})
		out.append({"name": f"decoys_{side}", "weapon": "decoy", "door": None, "tubes": tubes})
		a, two = math.radians(d["nulka"]["angle"]), d["nulka"]["tubes"]   # and under the last Nulka's own
		out.append({"name": f"nulka_{side}", "weapon": "nulka", "door": None, "tubes": [{"position": np.array([ahead + (k - (two - 1) / 2) * 0.3, y0 + 1.45, s * beside]) + UP, "direction": [0, math.sin(a), s * math.cos(a)]} for k in range(two)]})
	return out


def cells(group):
	return [{"group": c["group"], "number": c["number"], "pattern": c["pattern"], "position": c["position"] + UP, "hinge": c["hinge"], "open": L["cells"]["open"]} for c in group]


def lights():
	n, out = L["lights"], {}
	xs, colour = n["edge"]
	rim = lambda x: float(ship.side(x, float(ship.FLIGHT(x)))) - 0.25
	out["edge"] = {"positions": [np.array([x, float(ship.FLIGHT(x)) + 0.06, s * rim(x)]) + UP for x in xs for s in (-1, 1)], "colour": colour, "kind": "recovery"}
	for name in ("masthead", "side_port", "side_starboard", "stern"):
		places, colour = n[name]
		out[name] = {"positions": [np.array(p) + UP for p in places], "colour": colour, "kind": "navigation"}
	return out


def face_lines(middle, look, ship):
	"""A radar face's clear lines, as firing.face_clear gives them but heeding nothing above CEILING: a gun is blind under
	whatever crosses high over it, a radar looks on past a yard almost overhead."""
	start = np.array(middle) + np.array(look) * 0.05
	ahead, lines = math.degrees(math.atan2(-look[2], look[0])), {}
	for turned in range(-85, 86):
		bearing = round(ahead) + turned
		out, _ = firing.compass(bearing)
		level, up = float(out @ look), float(look[1])
		# the elevations that leave the face's front, by a few degrees
		leaving = [e for e in np.arange(-30, CEILING + 0.1, firing.STEP) if level * math.cos(math.radians(e)) + up * math.sin(math.radians(e)) > 0.07]
		if leaving:
			lines[bearing] = firing.lowest(ship, start, [(0.0, 0.0, 0.0, 0.0, start[1])], bearing, float(leaving[0]), CEILING)
	return firing.wrapped(firing.eased(lines))


def radars():
	return [{"name": f"radar_{n}", "turn": f"radar_{n}_turn", "rate": L["regions"]["rate"][n], "centre": np.array(L["mast"][n]["pivot"]) + UP} for n in ("horizon", "navigation")]


def joints(carried):
	# How each moving part goes, as the Ford's points file has them: keys from the drive to the joint, radians or a share of full size
	out = {}
	for m in carried:
		for part in ("train", "elevation"):
			if part in m["travel"]:
				low, high = m["travel"][part]
				out[f"{m['name']}_{part}"] = {"motion": "rotate", "axis": [0, 1, 0] if part == "train" else list(m["axis"]), "drive": f"degrees from rest, positive {'to port' if part == 'train' else 'up'}", "keys": [[low, math.radians(low)], [high, math.radians(high)]]}
	for r in radars():
		out[r["turn"]] = {"motion": "rotate", "axis": [0, 1, 0], "drive": "turns made, without end", "keys": [[0, 0], [1, math.copysign(2 * math.pi, r["rate"])]], "rate": r["rate"]}
	for side, _ in SIDES:
		out[f"hangar_door_{side}"] = {"motion": "scale", "axis": [1, 1, 0], "drive": "opened, 0 to 1: folded up to its head", "keys": [[0, 1.0], [1, 0.06]]}
	return out


# --- her solid ----------------------------------------------------------------------

def past(outline, others):
	# How far, in metres, the furthest corner of an outline lies outside the others
	worst = 0.0
	for x, z in outline:
		near = math.inf
		for other in others:
			inside = False
			for (ax, az), (bx, bz) in zip(other, other[1:] + other[:1]):
				ex, ez = bx - ax, bz - az
				along = min(1, max(0, ((x - ax) * ex + (z - az) * ez) / (ex * ex + ez * ez or 1)))
				near = min(near, math.hypot(x - ax - along * ex, z - az - along * ez))
				inside ^= (az > z) != (bz > z) and x < ex * (z - az) / (bz - az) + ax
			if inside:
				near = 0.0
				break
		worst = max(worst, near)
	return worst


def layers(read, low, high):
	# A slab, cut in two for as long as her side flares or leans out past what is read at its middle: outlined there, it would leave that much of
	# her plating in no region, never burnt and never struck. read: her outlines at a height
	if high - low < 2 * THIN:
		return [(low, high)]
	middle = read((low + high) / 2)
	if all(past(outline, middle) <= FLARE for y in (low + 0.05, high - 0.05) for outline in read(y)):
		return [(low, high)]
	return layers(read, low, (low + high) / 2) + layers(read, (low + high) / 2, high)


def regions(places, node, carried):
	# The solid the server collides with, and the parts damage is counted in
	table, looks = L["regions"], faces()
	of = lambda names: places[np.isin(node, names)]
	body, lift = of(SOLID), parts.LIFT
	corners = sorted({round(float(v), 2) for c, *_ in looks.values() for v in c[:, 1]})
	breaks = [v for i, v in enumerate(corners) if not i or v - corners[i - 1] > 0.12]
	out, taken = [], {name: [] for name in looks}
	for entry in table["parts"]:
		prisms = []
		for x0, x1, y0, y1, *names in entry["blocks"]:
			mesh, y0, y1 = of(names) if names else body, y0 + lift, y1 + lift
			heights = [y0] + ([] if names else [b for b in breaks if y0 + 0.12 < b < y1 - 0.12]) + [y1]
			read = lambda y: firing.outlines(firing.level(mesh, y), x0, x1, SLACK)
			for low, high in [cut for slab in zip(heights, heights[1:]) for cut in ([slab] if names else layers(read, *slab))]:
				y = (low + high) / 2
				for outline in read(y):
					for name, (c, *_) in looks.items():
						ends = None if names else chord(c, y)
						if ends:
							outline, box = firing.notched(outline, *ends, table["behind"])
							if box:
								taken[name].append({"outline": box, "bottom": low, "top": high})
					prisms.append({"outline": outline, "bottom": low, "top": high})
		for x0, x1, half, y0, y1 in entry.get("boxes", ()):
			prisms.append({"outline": [[x0, half], [x1, half], [x1, -half], [x0, -half]], "bottom": y0 + lift, "top": y1 + lift})
		for x, z, radius, y0, y1 in entry.get("rounds", ()):
			prisms.append({"outline": firing.ring(x, z, radius), "bottom": y0 + lift, "top": y1 + lift})
		out.append({"name": entry["name"], "prisms": prisms, "holds": list(entry["holds"])})
	out += [{"name": name, "prisms": prisms, "holds": [name]} for name, prisms in taken.items()]
	for m in carried:
		if m["kind"] == "machine_gun":   # from the deck it stands on, as the regions have it
			(x, y, z), mine = m["pivot"], of([m["name"] + "_train", m["name"] + "_elevation"])
			outline = firing.ring(x, z, table["machine_gun"])
			under = [p["top"] for r in out for p in r["prisms"] if y - 1 < p["top"] < y + 0.5 and not past([[x, z]], [p["outline"]])]
			out.append({"name": m["name"], "prisms": [{"outline": outline, "bottom": max(under), "top": float(mine[..., 1].max())}], "holds": [m["name"]]})
		if m["kind"] == "director":
			mine = of([m["name"] + "_train", m["name"] + "_elevation"])
			out.append({"name": m["name"], "prisms": [{"outline": firing.ring(m["pivot"][0], m["pivot"][2], table["director"]), "bottom": min(float(mine[..., 1].min()), m["pivot"][1]), "top": float(mine[..., 1].max())}], "holds": [m["name"]]})
	for r in radars():
		mine, (x, _, z) = of([r["turn"]]).reshape(-1, 3), r["centre"]
		reach = float(np.hypot(mine[:, 0] - x, mine[:, 2] - z).max())
		out.append({"name": r["name"], "prisms": [{"outline": firing.ring(x, z, reach), "bottom": min(float(mine[:, 1].min()), r["centre"][1]), "top": float(mine[:, 1].max())}], "holds": [r["name"]]})
	return out


def waterline(places, node):
	mine = places[node == "hull"]
	cut = firing.level(mine, 1e-4)
	stern, stem = float(cut[:, :, 0].min()), float(cut[:, :, 0].max())
	xs = np.linspace(stern + 0.02, stem - 0.02, 40)
	port, starboard = firing.reach(cut, xs)
	half, under = (starboard - port) / 2, L["below"]
	return {"draught": -float(mine[:, :, 1].min()), "entrance": math.degrees(math.atan2(float(np.interp(stem - 10, xs, half)), 10)), "waterline": {"stern": stern, "stem": stem, "half": [[x, h] for x, h in zip(xs, half)]},
		"tight": [[x, y + parts.LIFT] for x, y in L["hull"]["line"][::-1]],   # how high her side keeps water out: its upper edge
		"screws": {"lateral": [-under["shafts"]["z"], under["shafts"]["z"]], "diameter": 2 * under["screws"]["radius"]}}


def deck():
	# The flight deck: its outline, and how high it is along her, since it rises aft
	(x1, y1), (x0, y0) = L["flight"]["deck"]
	xs = np.linspace(x1, x0, 9)
	edge = [(float(x), float(ship.side(x, float(ship.FLIGHT(x))))) for x in xs]
	return {"height": [[x, float(ship.FLIGHT(x)) + parts.LIFT] for x in (x0, x1)], "outline": [[x, z] for x, z in edge] + [[x, -z] for x, z in edge[::-1]]}


def points(soup, folder=None):
	places, node = soup.places, np.array(soup.node)
	carried, looks = mounts(), faces()
	armed = [m for m in carried if "trunnion" in m]
	drawn = ~np.char.startswith(node.astype(str), "cell_lid_")
	places, node = places[drawn], node[drawn]
	whole = firing.Ship(places, FLOOR)

	def work(job):
		kind, it = job
		if kind == "mount":
			return firing.mount_clear(it, firing.Ship(places[~np.isin(node, [it["name"] + "_train", it["name"] + "_elevation"])], FLOOR))
		_, middle, look, _, _ = looks[it]
		return face_lines(middle, look, whole)
	clear = firing.shared([("mount", m) for m in armed] + [("face", n) for n in looks], work, folder)
	described = lambda m, c: {"name": m["name"], "train": m["name"] + "_train", "elevation": m["name"] + "_elevation", "pivot": m["pivot"], "trunnion": m["trunnion"], "heading": m["heading"], "travel": m["travel"], "laid": m["tilt"], "clear": c}
	pairs = list(zip(armed, clear))
	hatches, vents = arms.cells()
	size = L["cells"]
	out = rounded({
		"frame": {"origin": "centreline, waterline, midway along the length overall", "axes": "x forward, y up, z starboard, metres"},
		"hull": waterline(places, node), "deck": deck(),
		"mounts": [{**described(m, c), "weapon": WEAPONS[m["kind"]], "muzzles": m["muzzles"]} for m, c in pairs if m["kind"] != "director"],
		"directors": [described(m, c) for m, c in pairs if m["kind"] == "director"],
		"launchers": launchers(), "cells": cells(hatches),
		# each pattern's node, and where the middle of its top lies from its hinge as it stands shut on a cell whose hinge is ahead
		"lids": {name: {"node": lid, "middle": [-size[key][0] / 2, 0, 0]} for (name, lid), key in zip(atlas.PATTERNS.items(), ("lid", "vent"))},
		"hidden": ["lids"],   # the closed lids as one node, for the viewer: the engine draws its own
		"vents": cells(vents),
		"arrays": [{"name": n, "centre": middle, "normal": look, "width": wide, "height": high, "clear": c} for (n, (_, middle, look, wide, high)), c in zip(looks.items(), clear[len(armed):])],
		"radars": radars(), "regions": regions(places, node, carried), "lights": lights(),
		"joints": {n: {**j, "keys": [[round(float(v), 5) for v in k] for k in j["keys"]]} for n, j in joints(carried).items()}})
	out["joints"].update(below.joints())   # to six decimals of their own
	return out


def carried(path, folder):
	# Gives a new build's file the size her distant model stands in below, as claude/scripts/air/stagemeasure.py measured it in the game into the
	# file the game reads (burke.json, or burke-new.json until she is released), which stands until it is measured again
	document, found = json.loads(Path(path).read_text()), next((p for p in (Path(folder, "burke.json"), Path(folder, "burke-new.json")) if p.exists()), None)
	kept = json.loads(found.read_text()).get("stages") if found else None
	if kept and "stages" not in document:
		write({**document, "stages": kept}, path)
	return kept


def write(document, path):
	# One entry to a line, for a file that reads and compares well
	lines = []
	for key, value in document.items():
		text = json.dumps(value)
		if isinstance(value, list) and value and isinstance(value[0], dict):
			text = "[\n" + ",\n".join("  " + json.dumps(v) for v in value) + "\n ]"
		elif key in ("joints", "lights"):
			text = "{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in value.items()) + "\n }"
		lines.append(f" {json.dumps(key)}: {text}")
	Path(path).write_text("{\n" + ",\n".join(lines) + "\n}\n")
