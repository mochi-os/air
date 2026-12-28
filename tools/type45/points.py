# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The points file: where the engine and the server find what HMS Defender
# carries (claude/plans/air-defences.md, Points file). Places come from the
# shape's own modules; lines of fire, the waterline and the regions' outlines
# are read off the built triangles.
import json
import math
import os
import pickle
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aft  # noqa: E402
import arms  # noqa: E402
import below  # noqa: E402
import foredeck  # noqa: E402
import houses  # noqa: E402
import ship as S  # noqa: E402

L = S.L
MARGIN = 1.0   # degrees kept clear each side of a line of fire, for a round's spread
STEP = 0.5   # degrees between the elevations tried
BARREL = (0.9, 0.08)   # a barrel's own length is held clear too, from this far ahead of the trunnion, by its underside: metres
STATION = 0.25   # metres between the places an outline is read at
# How far each lid the engine copies swings open, by its node
OPEN = {"cell_lid_sylver": L["silo"]["open"]["lid"], "vent_leaf_sylver": L["silo"]["open"]["vent"]}


def rounded(value, digits=3):
	if isinstance(value, dict):
		return {k: rounded(v, digits) for k, v in value.items()}
	if isinstance(value, (list, tuple, np.ndarray)):
		return [rounded(v, digits) for v in value]
	return round(float(value), digits) + 0.0 if isinstance(value, (float, np.floating)) else value


# --- lines of fire ------------------------------------------------------------

def compass(bearing):
	# The level way along a bearing, positive to port, and the way to its right
	t = math.radians(bearing)
	return np.array([math.cos(t), 0, -math.sin(t)]), np.array([math.sin(t), 0, math.cos(t)])


class Ship:
	# The ship's triangles laid out for cutting upright, many times over
	def __init__(self, places):
		self.places = places[places[:, :, 1].max(1) > 3]   # what lies lower, her sides hide from every mount
		self.x, self.z = (self.places[:, :, k].T.astype(np.float32).copy() for k in (0, 2))

	def cuts(self, point, bearing, offs):
		# Her cut by upright planes along a bearing, each `off` metres to the right
		# of a point: segments as (distance out from the point, height)
		out, right = compass(bearing)
		across = self.x * np.float32(right[0]) + self.z * np.float32(right[2]) - np.float32(point @ right)
		low, high = np.minimum(np.minimum(across[0], across[1]), across[2]), np.maximum(np.maximum(across[0], across[1]), across[2])
		for off in offs:
			q = self.places[np.flatnonzero((low < off + 1e-4) & (high >= off - 1e-4))]
			d = (q - point) @ right - off
			q, d = (v[(d.min(1) < 0) & (d.max(1) >= 0)] for v in (q, d))
			yield off, crossing(d, np.stack([(q - point) @ out, q[:, :, 1]], 2))


def crossing(d, flat):
	# Where a plane crosses triangles, from their corners' distances off it: on two of the sides of each
	hits, ends = [], []
	for i, j in ((0, 1), (1, 2), (2, 0)):
		a, b = d[:, i], d[:, j]
		hit = (a < 0) != (b < 0)
		hits.append(hit[:, None])
		ends.append(flat[:, i] + (flat[:, j] - flat[:, i]) * np.where(hit, a / np.where(hit, a - b, 1), 0)[:, None])
	return np.stack([np.where(hits[0], ends[0], ends[1]), np.where(hits[2], ends[2], ends[1])], 1)


def meets(cut, starts, elevations, length):
	# Which of the rays in the cut's plane run into it within their length
	e = np.radians(elevations).astype(np.float32)
	c, s = np.cos(e), np.sin(e)
	p = cut.astype(np.float32)
	away, up = p[:, :, :1] - starts[:, 0].astype(np.float32), p[:, :, 1:] - starts[:, 1].astype(np.float32)
	h, r = up * c - away * s, away * c + up * s
	cross = (h[:, 0] < 0) != (h[:, 1] < 0)
	run = np.where(cross, h[:, 1] - h[:, 0], 1)
	far = r[:, 0] - h[:, 0] * (r[:, 1] - r[:, 0]) / run
	return (cross & (far > 0.02) & (far < length)).any(0)


def lowest(ship, pivot, muzzles, bearing, low, high):
	# The lowest elevation from which every higher one is clear, or None. muzzles:
	# (metres to the right, ahead of the trunnion and above it, laid level), and how
	# far the line runs from there; the trunnion lies `back` metres out from the
	# pivot, at its own height
	found, spread = low, round(MARGIN / STEP)
	tried = np.arange(high, low - 1e-6, -STEP)
	c, s = np.cos(np.radians(tried)), np.sin(np.radians(tried))
	for off, cut in ship.cuts(pivot, bearing, sorted({m[0] for m in muzzles})):
		for _, ahead, over, length, back, height in (m for m in muzzles if m[0] == off):
			hit = meets(cut, np.stack([back + ahead * c - over * s, height + ahead * s + over * c], 1), tried, length)
			if hit.any():
				first = max(0, int(np.argmax(hit)) - spread)
				if not first:
					return None
				found = max(found, float(tried[first - 1]))
	return found


def eased(raw, high=90.0, step=5):
	# The lines of fire at each degree brought down to a few bearings, read
	# straight between: every fifth, and more where the line joining them would
	# stray. Never under what was found within a degree, nor much over it, and
	# never over the mount's highest
	bearings = sorted(raw)
	safe = {}
	for b in bearings:
		near = [raw[n] for n in (b - 1, b, b + 1) if n in raw]
		safe[b] = None if any(v is None for v in near) else max(near)
	out = []
	run = []
	for b in bearings + [None]:
		if b is not None and safe[b] is not None:
			run.append(b)
			continue
		if run:
			keep = {b for b in run if b % step == 0} | {run[0], run[-1]}
			while True:
				kept = sorted(keep)
				line = np.interp(run, kept, [safe[b] for b in kept])
				stray = {b: abs(safe[b] - v) for b, v in zip(run, line) if b not in keep}
				worst = max(stray, key=stray.get, default=None)
				if worst is not None and stray[worst] > 1:
					keep.add(worst)
					continue
				lift = {b: 0.0 for b in kept}
				for b, v in zip(run, line):
					i = np.searchsorted(kept, b)
					for k in {kept[max(i - 1, 0)], kept[min(i, len(kept) - 1)]}:
						lift[k] = max(lift[k], safe[b] - v)
				# a bearing lifted past the highest keeps its neighbours' own values instead
				over = {n for b in kept if lift[b] > 0 and safe[b] + lift[b] > high for n in (b - 1, b + 1) if n in safe and n in run} - keep
				if not over:
					break
				keep |= over
			out += [[b, min(high, float(math.ceil((safe[b] + lift[b]) * 2 - 1e-9) / 2))] for b in kept]
		run = []
	return out


def mount_clear(m, ship):
	# One mount's clear lines: [[bearing, lowest elevation]]
	pivot, trunnion = np.array(m["pivot"], float), np.array(m["trunnion"], float)
	out, right = compass(m["heading"])
	muzzles = np.array(m["muzzles"], float)
	tilt = m.get("tilt", 0)
	spread = []
	for p in muzzles:
		d = p - trunnion
		c, s = math.cos(math.radians(-tilt)), math.sin(math.radians(-tilt))
		ahead, over = d @ out, d[1]
		right_, ahead, over = float((p - pivot) @ right), ahead * c - over * s, ahead * s + over * c
		for start in [(ahead, over, math.inf)] + [(BARREL[0], over - BARREL[1], ahead - BARREL[0])] * int(ahead > BARREL[0]):
			spread.append((right_, *start, float((trunnion - pivot) @ out), float(trunnion[1])))
	tubes = sorted({tuple(float(v) for v in np.round(q, 4)) for q in spread})
	low, high = m["travel"]["elevation"]
	low, high = low + tilt, high + tilt
	a, b = m["travel"]["train"]
	raw = {}
	for turned in range(math.ceil(a), math.floor(b) + 1):
		bearing = m["heading"] + turned
		raw[bearing] = lowest(ship, pivot, tubes, bearing, low, high)
	return eased(raw, high)


def wrapped(clear):
	# By the ship's own bearings, -180 to 180, both ends given where a mount fires dead astern
	out = {}
	for b, e in clear:
		b = (b + 180) % 360 - 180
		out[b] = max(e, out.get(b, -90))
	if -180 in out:
		out[180] = out[-180]
	return [[b, out[b]] for b in sorted(out)]


# --- the ship's solid -----------------------------------------------------------

def level(places, y):
	# The ship cut level: segments as (x, z)
	d = places[:, :, 1] - y
	cross = np.flatnonzero((d.min(1) < 0) & (d.max(1) >= 0))
	return crossing(d[cross], places[cross][:, :, (0, 2)])


def widest(cut, xs, side=1):
	# How far a level cut reaches to starboard (or to port, side -1) at each station, nan where there is none
	cut = cut * (1, side)
	out = np.full(len(xs), np.nan)
	low, high = cut[:, :, 0].min(1), cut[:, :, 0].max(1)
	for i, x in enumerate(xs):
		s = cut[(low <= x + 1e-9) & (high >= x - 1e-9)]
		if len(s):
			run = s[:, 1, 0] - s[:, 0, 0]
			t = np.clip(np.where(np.abs(run) > 1e-9, (x - s[:, 0, 0]) / np.where(np.abs(run) > 1e-9, run, 1), 0), 0, 1)
			out[i] = max((s[:, 0, 1] + (s[:, 1, 1] - s[:, 0, 1]) * t).max(), s[np.abs(run) <= 1e-9][:, :, 1].max(initial=-np.inf))
	return out


def thinned(points, slack):
	# A line with the points that lie within `slack` of it left out
	if len(points) < 3:
		return list(points)
	a, b = np.array(points[0]), np.array(points[-1])
	way = (b - a) / max(np.linalg.norm(b - a), 1e-9)
	off = [abs((np.array(p) - a) @ (-way[1], way[0])) for p in points]
	k = int(np.argmax(off))
	if off[k] <= slack:
		return [points[0], points[-1]]
	return thinned(points[: k + 1], slack)[:-1] + thinned(points[k:], slack)


def outlines(cut, x0, x1, slack=0.12):
	# The ship's outline at one height between two stations, one for each stretch where there is any of her; each
	# side read by itself, since her upperworks differ
	xs = np.unique(np.concatenate([np.arange(x0, x1, STATION), [x0 + 1e-3, x1 - 1e-3]]))
	out, run = [], []
	for x, right, left in list(zip(xs, widest(cut, xs), widest(cut, xs, -1))) + [(None, np.nan, np.nan)]:
		if right + left < 0.1:   # one side alone, the other open there (an anchor's recess): as wide as the one seen
			right = left = max(right, left)
		if np.isfinite(right) and right + left > 0.1:
			run.append((x, right, -left))
			continue
		if len(run) > 1 and run[-1][0] - run[0][0] > 0.2:
			lines = []
			for k in (1, 2):
				line = thinned([(r[0], r[k]) for r in run], slack)
				line[0], line[-1] = (x0 if line[0][0] - x0 < 0.01 else line[0][0], line[0][1]), (x1 if x1 - line[-1][0] < 0.01 else line[-1][0], line[-1][1])
				lines.append([[x, z] for x, z in line])
			out.append(lines[0] + lines[1][::-1])
		run = []
	return out


def ring(x, z, radius, sides=8):
	return [[x + radius * math.cos(2 * math.pi * (i + 0.5) / sides), z + radius * math.sin(2 * math.pi * (i + 0.5) / sides)] for i in range(sides)]


def regions(places, node):
	# The solid the server collides with, and the parts damage is counted in
	out = []
	for entry in L["regions"]["parts"]:
		prisms = []
		for x0, x1, y0, y1, *names in entry.get("blocks", ()):
			mesh = places[np.isin(node, names[0] if names else ["hull", "house", "hangar_leaf_1", "hangar_leaf_2", "hangar_leaf_3", "hangar_leaf_4"])]   # her door shut
			prisms += [{"outline": o, "bottom": y0, "top": y1} for o in outlines(level(mesh, (y0 + y1) / 2), x0, x1)]
		for x0, x1, half, y0, y1 in entry.get("boxes", ()):
			prisms.append({"outline": [[x0, half], [x1, half], [x1, -half], [x0, -half]], "bottom": y0, "top": y1})
		for x0, x1, z0, z1, y0, y1 in entry.get("beds", ()):
			prisms.append({"outline": [[x0, z1], [x1, z1], [x1, z0], [x0, z0]], "bottom": y0, "top": y1})
		for x, z, radius, y0, y1 in entry.get("rounds", ()):
			prisms.append({"outline": ring(x, z, radius), "bottom": y0, "top": y1})
		out.append({"name": entry["name"], "prisms": prisms, "holds": entry["holds"]})
	return out


# --- the whole ------------------------------------------------------------------

def tight(skin):
	# How high her hull keeps water out: the top edge of her plating, as (x, height) from her stern on, within 2 cm
	xs = np.arange(skin[:, :, 0].min() + 0.1, skin[:, :, 0].max() - 0.1, 0.5)
	top = []
	for x in xs:
		d = skin[:, :, 0] - x
		cross = np.flatnonzero((d.min(1) < 0) & (d.max(1) >= 0))
		top.append(crossing(d[cross], skin[cross][:, :, (0, 1)])[..., 1].max())
	return thinned(list(zip(xs, top)), 0.02)


def waterline(places, node):
	cut = level(places[node == "hull"], 1e-4)
	stern, stem = float(cut[:, :, 0].min()), float(cut[:, :, 0].max())
	xs = np.linspace(stern + 0.02, stem - 0.02, 40)
	half = np.fmax(widest(cut, xs), widest(cut, xs, -1))
	skin = places[node == "hull"]
	keel = float(skin[skin[:, :, 0].max(1) < L["below"]["dome"]["foot"][0][0]][:, :, 1].min())   # her own, not her dome's
	at = lambda x: float(np.interp(x, xs, half))
	b = L["below"]
	return {"draught": -keel, "entrance": math.degrees(math.atan2(at(stem - 10), 10)), "waterline": {"stern": stern, "stem": stem, "half": [[x, z] for x, z in zip(xs, half)]},
		"screws": {"lateral": [-b["shafts"]["z"], b["shafts"]["z"]], "diameter": 2 * b["screws"]["radius"]}, "tight": [[x, y] for x, y in tight(skin)]}


def joints():
	# How each moving part goes, as the Ford's points file has them: keys from the drive to the joint, in radians
	out = {}
	for m in arms.mounts():
		for kind, axis in (("train", (0, 1, 0)), ("elevation", m["axis"])):
			low, high = m["travel"][kind]
			out[f"{m['name']}_{kind}"] = {"motion": "rotate", "axis": list(axis), "drive": f"degrees from rest, positive {'to port' if kind == 'train' else 'muzzle up'}", "keys": [[low, math.radians(low)], [high, math.radians(high)]]}
	for name, rate in L["regions"]["turning"].items():
		# clockwise from above
		out[f"radar_{name}_turn"] = {"motion": "rotate", "axis": [0, 1, 0], "drive": "turns made, without end", "keys": [[0, 0], [1, -2 * math.pi]], "rate": rate}
	out["hangar_door"] = {"motion": "slide", "axis": aft.FACE.up, "drive": "hangar, 0 shut to 1 open: the door's rail, up behind the lintel", "keys": [[0, 0], [1, L["hangar"]["rise"]]]}
	for name, keys in aft.folding().items():
		out[name] = {"motion": "rotate", "axis": [0, 0, 1], "drive": "hangar, 0 shut to 1 open: folded inward in pairs behind the lintel", "keys": keys}
	out.update(below.joints())
	return out


def launchers():
	out = []
	for side, s in (("port", -1), ("starboard", 1)):
		for kind, mouths in (("decoy", houses.decoy_mouths()), ("float", foredeck.float_mouths())):
			out.append({"name": f"{kind}_{side}", "weapon": kind, "door": None, "tubes": [{"position": p * (1, 1, s), "direction": d * (1, 1, s)} for p, d in mouths]})
	return out


def cells():
	# Every launch cell and exhaust hatch, numbered from forward to port
	out, vents = [], []
	long_, wide, thick = L["silo"]["module"]["lid"]
	for number, (hinge, way) in enumerate(foredeck.lids(), 1):
		out.append({"group": "cells_aft", "number": number, "pattern": "sylver", "position": np.array(hinge) + (0, thick - 0.062, -way * (0.1 + wide / 2)), "hinge": -90 * way, "open": OPEN["cell_lid_sylver"]})
	for number, (place, way) in enumerate(foredeck.tubes(), 1):
		out.append({"group": "cells_forward", "number": number, "pattern": "ceptor", "position": place + way * (0.045 + 0.028), "direction": way, "hinge": None, "open": None})
	_, broad, high = L["silo"]["module"]["vent"]
	for number, (x, z, way) in enumerate(foredeck.vents(), 1):
		vents.append({"group": "cells_aft", "number": number, "pattern": "sylver_vent", "position": foredeck.vent_hinge(x, z, way) + (0, (high - 0.02) / 2, -way * broad / 2), "hinge": -90 * way, "open": OPEN["vent_leaf_sylver"]})
	return out, vents


def lids():
	# Each pattern's node, and where the middle of its top lies from its hinge as it stands shut on a cell whose hinge is ahead
	_, wide, thick = L["silo"]["module"]["lid"]
	_, broad, high = L["silo"]["module"]["vent"]
	return {"sylver": {"node": "cell_lid_sylver", "middle": [-0.1 - wide / 2, thick - 0.062, 0]}, "sylver_vent": {"node": "vent_leaf_sylver", "middle": [-broad / 2, (high - 0.02) / 2, 0]},
		"ceptor": {"node": "cell_lid_ceptor", "middle": [0, 0.028, 0]}}


def deck():
	# The flight deck: its height along her, and its outline
	xs = [S.hangar_x(6.7), *np.arange(-48.0, -76.0, -4.0), S.STERN]
	edge = [S.edge(x) for x in xs]
	return {"height": [[x, y] for x, (y, _) in zip(xs, edge)], "outline": [[x, z] for x, (_, z) in zip(xs, edge)] + [[x, -z] for x, (_, z) in zip(xs[::-1], edge[::-1])]}


def lights():
	out = {"edge": {"positions": [[x, S.edge(x)[0] + 0.1, s * (S.edge(x)[1] - 0.25)] for x in L["regions"]["edge"] for s in (-1, 1)], "colour": "white", "kind": "recovery"}}
	for name, (positions, colour) in L["regions"]["lights"].items():
		out[name] = {"positions": positions, "colour": colour, "kind": "navigation"}
	return out


def spare(jobs, work, workers=4):
	# work(job) for each, shared among forked workers
	folder = tempfile.mkdtemp(dir=os.environ.get("TYPE45_SCRATCH"))
	kids = []
	for k in range(workers):
		sys.stdout.flush()
		kid = os.fork()
		if kid == 0:
			status = 1
			try:
				Path(folder, str(k)).write_bytes(pickle.dumps({i: work(j) for i, j in enumerate(jobs) if i % workers == k}))
				status = 0
			except BaseException:
				import traceback
				traceback.print_exc()
				sys.stderr.flush()
			os._exit(status)
		kids.append(kid)
	if any([os.waitpid(kid, 0)[1] for kid in kids]):
		raise RuntimeError("a worker failed")
	found = {}
	for k in range(workers):
		found.update(pickle.loads(Path(folder, str(k)).read_bytes()))
		Path(folder, str(k)).unlink()
	os.rmdir(folder)
	return [found[i] for i in range(len(jobs))]


def points(soup):
	places, node = soup.places, np.array(soup.node)
	mounts = arms.mounts()
	# (the lids the engine copies lie out of sight, and she fires with her caps off)
	whole = ~np.array([n == "caps" or n.startswith(("cell_lid_", "vent_leaf_")) for n in soup.node])
	clear = spare(mounts, lambda m: wrapped(mount_clear(m, Ship(places[whole & ~np.isin(node, [m["name"] + "_train", m["name"] + "_elevation"])]))))
	out = {"frame": {"origin": "centreline, waterline, midway along the length overall", "axes": "x forward, y up, z starboard, metres"}, "hull": waterline(places, node), "deck": deck()}
	entry = lambda m: {"name": m["name"], "train": m["name"] + "_train", "elevation": m["name"] + "_elevation", "pivot": m["pivot"], "trunnion": m["trunnion"], "heading": m["heading"], "travel": m["travel"]}
	out["mounts"] = [{**entry(m), "weapon": m["weapon"], "muzzles": m["muzzles"], "clear": c} for m, c in zip(mounts, clear) if m["weapon"] != "director"]
	out["directors"] = [{**entry(m), "clear": c} for m, c in zip(mounts, clear) if m["weapon"] == "director"]
	out["launchers"] = launchers()
	out["cells"], out["vents"] = cells()
	out["lids"] = lids()
	# What the game never shows: the closed lids, which it draws from `cells` and `vents`, and the weather covers over cells_forward, taken off
	# before she fires
	out["hidden"] = ["lids", "caps"]
	r, dome = L["radars"], L["mast"]["dome"]
	out["radars"] = [{"name": "radar_sampson", "turn": "radar_sampson_turn", "rate": L["regions"]["turning"]["sampson"], "centre": [dome["at"], dome["wide"][0], 0]}, {"name": "radar_search", "turn": "radar_search_turn", "rate": r["search"]["rate"], "centre": [r["search"]["at"][0], 25.0, r["search"]["at"][1]]}]
	out["radars"] += [{"name": f"radar_navigation_{n}", "turn": f"radar_navigation_{n}_turn", "rate": L["regions"]["turning"][f"navigation_{n}"], "centre": r[n]["pivot"]} for n in ("upper", "lower", "aft")]
	out["regions"] = regions(places, node)
	out["lights"] = lights()
	# (finer: a shaft is 23 m long, and an axis a thousandth out would swing its end about)
	return {**rounded(out), "joints": rounded(joints(), 6)}


def written(document, path):
	# One entry to a line, for a file that reads and compares well
	lines = []
	for key, value in document.items():
		text = json.dumps(value)
		if isinstance(value, list) and value and isinstance(value[0], dict):
			text = "[\n" + ",\n".join("  " + json.dumps(v) for v in value) + "\n ]"
		lines.append(f" {json.dumps(key)}: {text}")
	Path(path).write_text("{\n" + ",\n".join(lines) + "\n}\n")
