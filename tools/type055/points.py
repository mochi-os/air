# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The points file: where the engine and the server find what the Type 055 carries
# (claude/plans/air-defences.md, Points file). Places come from the shape's own
# modules; lines of fire, the waterline and the regions' outlines are read off
# the built triangles.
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
import arms  # noqa: E402
import below  # noqa: E402
import fittings  # noqa: E402
import ship as S  # noqa: E402

L = S.L
MARGIN = 1.0   # degrees kept clear each side of a line of fire, for a round's spread
STEP = 0.5   # degrees between the elevations tried
BEHIND = 0.6   # metres of a radar face's region behind the face, and ahead of it to the panel's front
AHEAD = 0.3
SLICE = 0.1   # metres of height under which two radar faces' edges make one level of the regions
STATION = 0.25   # metres between the places an outline is read at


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


def meets(cut, starts, elevations):
	# Which of the rays in the cut's plane run into it, the elevations in order
	e = np.radians(elevations).astype(np.float32)
	c, s = np.cos(e), np.sin(e)
	p = cut.astype(np.float32)
	away, up = p[:, :, :1] - starts[:, 0].astype(np.float32), p[:, :, 1:] - starts[:, 1].astype(np.float32)
	h, r = up * c - away * s, away * c + up * s
	cross = (h[:, 0] < 0) != (h[:, 1] < 0)
	run = np.where(cross, h[:, 1] - h[:, 0], 1)
	hit = (cross & (r[:, 0] - h[:, 0] * (r[:, 1] - r[:, 0]) / run > 0.02)).any(0)
	# and what the ray passes over between one elevation and the next, such as a leaning whip aerial
	passed = (((h[:, :, 1:] < 0) != (h[:, :, :-1] < 0)) & (np.minimum(r[:, :, 1:], r[:, :, :-1]) > 0.02)).any((0, 1))
	hit[1:] |= passed
	hit[:-1] |= passed
	return hit


def lowest(ship, pivot, muzzles, bearing, low, high):
	# The lowest elevation from which every higher one is clear, or None. muzzles:
	# (metres to the right, ahead of the trunnion and above it, laid level); the
	# trunnion lies `back` metres out from the pivot, at its own height
	found, spread = low, round(MARGIN / STEP)
	tried = np.arange(high, low - 1e-6, -STEP)
	c, s = np.cos(np.radians(tried)), np.sin(np.radians(tried))
	for off, cut in ship.cuts(pivot, bearing, sorted({m[0] for m in muzzles})):
		for _, ahead, over, back, height in (m for m in muzzles if m[0] == off):
			hit = meets(cut, np.stack([back + ahead * c - over * s, height + ahead * s + over * c], 1), tried)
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
		spread.append((float((p - pivot) @ right), ahead * c - over * s, ahead * s + over * c, float((trunnion - pivot) @ out), float(trunnion[1])))
	tubes = sorted({tuple(float(v) for v in np.round(q, 4)) for q in spread})
	low, high = m["travel"]["elevation"]
	low, high = low + tilt, high + tilt
	a, b = m["travel"]["train"]
	raw = {}
	for turned in range(math.ceil(a), math.floor(b) + 1):
		bearing = m["heading"] + turned
		raw[bearing] = lowest(ship, pivot, tubes, bearing, low, high)
	return eased(raw, high)


def face_clear(centre, normal, ship):
	# A fixed face's clear lines, over the bearings it looks along
	start = np.array(centre) + np.array(normal) * 0.05
	middle = math.degrees(math.atan2(-normal[2], normal[0]))
	raw = {}
	for turned in range(-85, 86):
		bearing = round(middle) + turned
		out, _ = compass(bearing)
		# the lowest direction that still leaves the face's front, by a few degrees
		level, up = float(out @ normal), float(normal[1])
		reach = [e for e in np.arange(-30, 90.1, STEP) if level * math.cos(math.radians(e)) + up * math.sin(math.radians(e)) > 0.07]
		if reach:
			raw[bearing] = lowest(ship, start, [(0.0, 0.0, 0.0, 0.0, start[1])], bearing, float(reach[0]), 89.0)
	return eased(raw)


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
	# The ship cut level: segments as (x, |z|)
	d = places[:, :, 1] - y
	cross = np.flatnonzero((d.min(1) < 0) & (d.max(1) >= 0))
	cut = crossing(d[cross], places[cross][:, :, (0, 2)])
	cut[..., 1] = np.abs(cut[..., 1])
	return cut


def widest(cut, xs):
	# The half-breadth of a level cut at each station, nan where there is none
	out = np.full(len(xs), np.nan)
	low, high = cut[:, :, 0].min(1), cut[:, :, 0].max(1)
	for i, x in enumerate(xs):
		s = cut[(low <= x + 1e-9) & (high >= x - 1e-9)]
		if len(s):
			run = s[:, 1, 0] - s[:, 0, 0]
			t = np.clip(np.where(np.abs(run) > 1e-9, (x - s[:, 0, 0]) / np.where(np.abs(run) > 1e-9, run, 1), 0), 0, 1)
			out[i] = max((s[:, 0, 1] + (s[:, 1, 1] - s[:, 0, 1]) * t).max(), s[np.abs(run) <= 1e-9][:, :, 1].max(initial=0))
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
	# The ship's outline at one height between two stations, one for each stretch where there is any of her
	xs = np.unique(np.concatenate([np.arange(x0, x1, STATION), [x0 + 1e-3, x1 - 1e-3]]))
	wide = widest(cut, xs)
	out, run = [], []
	for x, z in list(zip(xs, wide)) + [(None, np.nan)]:
		if np.isfinite(z) and z > 0.05:
			run.append((min(max(x, x0 + 0), x1), z))
			continue
		if len(run) > 1 and run[-1][0] - run[0][0] > 0.2:
			line = thinned(run, slack)
			line[0], line[-1] = (x0 if line[0][0] - x0 < 0.01 else line[0][0], line[0][1]), (x1 if x1 - line[-1][0] < 0.01 else line[-1][0], line[-1][1])
			out.append([[x, z] for x, z in line] + [[x, -z] for x, z in line[::-1]])
		run = []
	return out


def notched(outline, a, b, depth):
	# An outline with the shallow box behind a radar face, from a to b along one of its edges, cut out of it
	a, b = np.array(a), np.array(b)
	best = None
	for i, (p, q) in enumerate(zip(outline, outline[1:] + outline[:1])):
		p, q = np.array(p), np.array(q)
		way, long_ = (q - p) / max(np.linalg.norm(q - p), 1e-9), np.linalg.norm(q - p)
		side = np.array([-way[1], way[0]])
		far = max(abs((a - p) @ side), abs((b - p) @ side))
		ta, tb = (a - p) @ way, (b - p) @ way
		if min(ta, tb) > -0.6 and max(ta, tb) < long_ + 0.6 and (best is None or far < best[0]):
			best = (far, i, p, way, side, long_, sorted((float(np.clip(ta, 0.01, long_ - 0.01)), float(np.clip(tb, 0.01, long_ - 0.01)))))
	if best is None or best[0] > 0.5:
		return outline, None
	_, i, p, way, side, _, (t0, t1) = best
	middle = np.mean(outline, axis=0)
	inward = side if (middle - p) @ side > 0 else -side
	c = [p + way * t0, p + way * t0 + inward * depth, p + way * t1 + inward * depth, p + way * t1]
	box = [p + way * t0 - inward * AHEAD, c[1], c[2], p + way * t1 - inward * AHEAD]
	return outline[: i + 1] + [list(map(float, q)) for q in c] + outline[i + 1:], [list(map(float, q)) for q in box]


def ring(x, z, radius, sides=8):
	return [[x + radius * math.cos(2 * math.pi * (i + 0.5) / sides), z + radius * math.sin(2 * math.pi * (i + 0.5) / sides)] for i in range(sides)]


def array_faces():
	# The fixed radar faces: {name: corners}, starboard ones mirrored for port
	a, m, out = L["arrays"], L["mast"], {}
	for name in ("fore", "aft"):
		corners = [np.array(q, float) for q in a[name]]
		out[name + "_starboard"], out[name + "_port"] = corners, [q * S.PORT for q in corners]
	(y0, xf, zf, xa, za), (y1, tf, wf, ta, wa) = m["foot"], m["top"]
	part = lambda y, p, q: p + (q - p) * (y - y0) / (y1 - y0)
	top, z0, z1, low = L["faces"]["mast"]["panels"][-1]
	out["mast_fore"] = [np.array([part(y, xf, tf), y, z]) for y, z in ((top, z0), (top, z1), (low, z1), (low, z0))]
	z0, low, z1, top = a["mast"]["front"][-1]
	out["mast_aft"] = [np.array([part(y, xa, ta), y, z]) for y, z in ((top, z0), (top, z1), (low, z1), (low, z0))]
	x0, low, x1, top = a["mast"]["side"][-1]
	wide = lambda x, y: float(np.interp(x, [part(y, xa, ta), part(y, xf, tf)], [part(y, za, wa), part(y, zf, wf)]))
	out["mast_starboard"] = [np.array([x, y, wide(x, y)]) for x, y in ((x0, top), (x1, top), (x1, low), (x0, low))]
	out["mast_port"] = [q * S.PORT for q in out["mast_starboard"]]
	return out


def looking(corners):
	# A face's middle, its outward normal, and its width and height
	c = np.array(corners)
	middle = c.mean(0)
	normal = np.cross(c[1] - c[3], c[0] - c[2])
	normal /= np.linalg.norm(normal)
	if normal @ (middle - (middle[0] * 0.35 + 12 * 0.65, middle[1], 0)) < 0:
		normal = -normal
	proud = middle + normal * (L["arrays"]["proud"] if middle[1] < 20 else fittings.TILE)
	across = (np.linalg.norm(c[1] - c[0]) + np.linalg.norm(c[2] - c[3])) / 2
	return proud, normal, float(across), float((np.linalg.norm(c[3] - c[0]) + np.linalg.norm(c[2] - c[1])) / 2)


def regions(places, node):
	# The solid the server collides with, and the parts damage is counted in
	table, faces = L["regions"], array_faces()
	of = lambda names: places[np.isin(node, names)]
	body = of(["hull", "house"] + [n for n in set(node.tolist()) if n.startswith(("hangar_", "boat_", "torpedo_"))])   # her doors shut
	breaks = []
	for level_ in sorted(round(float(v), 3) for c in faces.values() for v in (c[0][1], c[3][1])):
		if not breaks or level_ - breaks[-1] > SLICE:
			breaks.append(level_)
	out, taken = [], {name: [] for name in faces}
	for entry in table["parts"]:
		prisms = []
		for x0, x1, y0, y1, *names in entry.get("blocks", ()):
			mesh = of(names[0]) if names else body
			heights = [y0] + ([] if names else [b for b in breaks if y0 + 0.05 < b < y1 - 0.05]) + [y1]
			for low, high in zip(heights, heights[1:]):
				y = (low + high) / 2
				for outline in outlines(level(mesh, y), x0, x1):
					for name, c in faces.items():
						if names or not c[3][1] - SLICE - 0.01 <= low < high <= c[0][1] + SLICE + 0.01:
							continue
						t = (y - c[3][1]) / (c[0][1] - c[3][1])
						a, b = c[3] + (c[0] - c[3]) * t, c[2] + (c[1] - c[2]) * t
						outline, box = notched(outline, a[[0, 2]], b[[0, 2]], BEHIND)
						if box:
							taken[name].append({"outline": box, "bottom": low, "top": high})
					prisms.append({"outline": outline, "bottom": low, "top": high})
		for x0, x1, half, y0, y1 in entry.get("boxes", ()):
			prisms.append({"outline": [[x0, half], [x1, half], [x1, -half], [x0, -half]], "bottom": y0, "top": y1})
		for x0, x1, y0, y1, inner in entry.get("sides", ()):
			for outline in outlines(level(body, (y0 + y1) / 2), x0, x1):
				skin = []   # her side, aft to fore, straight across the seam round a door
				for x, z in (q for q in outline if q[1] > 0):
					while len(skin) > 1 and (z - skin[-2][1]) * (skin[-1][0] - skin[-2][0]) >= (skin[-1][1] - skin[-2][1]) * (x - skin[-2][0]):
						skin.pop()
					skin.append([x, z])
				skin = [[x, math.copysign(z, inner)] for x, z in skin]
				if min(abs(z) for _, z in skin) <= abs(inner):
					raise ValueError(f"{entry['name']}'s inner wall stands outside her")
				prisms.append({"outline": skin + [[x1, inner], [x0, inner]], "bottom": y0, "top": y1})
		for x, z, radius, y0, y1 in entry.get("rounds", ()):
			prisms.append({"outline": ring(x, z, radius), "bottom": y0, "top": y1})
		out.append({"name": entry["name"], "prisms": prisms, "holds": entry["holds"]})
	for name, prisms in taken.items():
		out.append({"name": "array_" + name, "prisms": prisms, "holds": ["array_" + name]})
	return out


# --- the whole ------------------------------------------------------------------

def waterline(places, node):
	cut = level(places[node == "hull"], 1e-4)
	stern, stem = float(cut[:, :, 0].min()), float(cut[:, :, 0].max())
	xs = np.linspace(stern + 0.02, stem - 0.02, 40)
	half = widest(cut, xs)
	keel = float(places[node == "hull"][:, :, 1].min())
	at = lambda x: float(np.interp(x, xs, half))
	b = L["below"]
	return {"draught": -keel, "entrance": math.degrees(math.atan2(at(stem - 10), 10)), "waterline": {"stern": stern, "stem": stem, "half": [[x, z] for x, z in zip(xs, half)]},
		"screws": {"lateral": [b["shafts"]["z"]], "diameter": 2 * b["screws"]["radius"]}}


def tight(places, node, regions):
	# How high her hull keeps water out, [place along her, height]: to the deck at her side, read off the
	# decks built. Under the bridge it runs straight between those ahead and abaft; the hangar, open aft,
	# keeps none out over its floor, level with the flight deck, as far as its fore bulkhead
	deck = places[node == "decks"].astype(float)

	def edge(x):
		out = np.zeros((0, 3))
		for a, b in ((0, 1), (1, 2), (2, 0)):
			p, q = deck[:, a], deck[:, b]
			k = (p[:, 0] < x) != (q[:, 0] < x)
			out = np.concatenate([out, p[k] + (q[k] - p[k]) * ((x - p[k, 0]) / (q[k, 0] - p[k, 0]))[:, None]])
		return float(out[np.abs(out[:, 2]).argmax(), 1])
	wall = max(x for r in regions if r["name"] == "hangar" for p in r["prisms"] for x, _ in p["outline"])
	return [[-89.9, edge(-85)], [wall - 0.05, edge(-70)], [wall + 0.05, edge(-38)], [-6, edge(-6)]] + [[x, edge(x)] for x in (26, 30, 40, 50, 60, 70, 80, 87.4)]


def deck():
	# The flight deck as built: its height along her, which is one, and its outline, from the hangar's foot to the stern
	y, h = L["decks"]["flight"], L["after"]["hangar"]
	xs = [float(x) for x in np.linspace(h[0] + h[2] * (h[1] - y) + 0.01, -90, 9)]
	edge = [(x, S.brim(x, y)) for x in xs]
	return {"height": [[x, y] for x in (xs[0], xs[-1])], "outline": [[x, z] for x, z in edge] + [[x, -z] for x, z in edge[::-1]]}


def joints():
	# How each moving part goes, as the Ford's points file has them: keys from the drive to the joint, radians or a share of full size
	out = {}
	for m in arms.mounts():
		for kind, axis in (("train", (0, 1, 0)), ("elevation", m["axis"])):
			low, high = m["travel"][kind]
			out[f"{m['name']}_{kind}"] = {"motion": "rotate", "axis": list(axis), "drive": f"degrees from rest, positive {'to port' if kind == 'train' else 'muzzle up'}", "keys": [[low, math.radians(low)], [high, math.radians(high)]]}
		for name in m.get("more", {}):
			out[name] = {"motion": "rotate", "axis": list(m["axis"]), "drive": "degrees from rest, positive up", "keys": [[v, math.radians(v)] for v in m["travel"]["elevation"]]}
	for name, rate in L["regions"]["turning"].items():
		out[f"radar_{name}_turn"] = {"motion": "rotate", "axis": [0, 1, 0], "drive": "turns made, without end", "keys": [[0, 0], [1, math.copysign(2 * math.pi, rate)]], "rate": rate}
	shut = {"hangar": [1, 1, 0], "boat": [0, 1, 1]}
	for name, axis in shut.items():
		for side in ("port", "starboard"):
			out[f"{name}_{side}"] = {"motion": "scale", "axis": axis, "drive": "opened, 0 to 1: rolled up toward its lintel", "keys": [[0, 1.0], [1, 0.02]]}
	# the torpedoes' plates swing out and up about their heads
	for side, way in (("port", 1), ("starboard", -1)):
		out[f"torpedo_{side}"] = {"motion": "rotate", "axis": [way, 0, 0], "drive": "opened, 0 to 1: swung out and up", "keys": [[0, 0], [1, math.radians(L["bays"]["torpedo"]["swing"])]]}
	return out


def torpedoes():
	out = []
	for side, s in (("port", -1), ("starboard", 1)):
		tubes = [{"position": [x, y, s * z], "direction": [0, 0, s]} for x, y, z in fittings.tube_places()]
		out.append({"name": "torpedo_" + side, "weapon": "torpedo", "door": "torpedo_" + side, "tubes": tubes})
	return out


def cells():
	c, out = L["cells"], []
	long_, _, _ = c["lid"]
	for group, number, hinge, bearing in fittings.lids():
		way = 1 if bearing == 0 else -1
		out.append({"group": "cells_" + group, "number": number, "pattern": "strike", "position": [float(hinge[0]) - way * (c["gap"] + long_ / 2), float(hinge[1]), float(hinge[2])], "hinge": bearing, "open": c["open"]})
	return out


def lights():
	f, y = L["flight"], L["decks"]["flight"]
	z = lambda x: float(S.side(max(x, -89.05), y)) - 0.42
	n = L["regions"]["lights"]
	out = {"edge": {"positions": [[x, y + 0.34, s * z(x)] for x in f["lamps"] for s in (-1, 1)], "colour": f["colour"], "kind": "recovery"}}
	for name, (positions, colour) in n.items():
		out[name] = {"positions": positions, "colour": colour, "kind": "navigation"}
	return out


def spare(jobs, work, workers=4):
	# work(job) for each, shared among forked workers
	folder = tempfile.mkdtemp(dir=os.environ.get("TYPE055_SCRATCH"))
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
	mounts, faces = arms.mounts(), array_faces()
	whole = Ship(places)
	jobs = [("mount", m) for m in mounts] + [("face", c) for c in faces.values()]

	def work(job):
		kind, it = job
		if kind == "mount":
			mine = [it["name"] + "_train", it["name"] + "_elevation", *it.get("more", {})]
			return wrapped(mount_clear(it, Ship(places[~np.isin(node, mine)])))
		middle, normal, _, _ = looking(it)
		return wrapped(face_clear(middle, normal, whole))
	clear = spare(jobs, work)
	out = {"frame": {"origin": "centreline, waterline, midway along the length overall", "axes": "x forward, y up, z starboard, metres"}, "hull": waterline(places, node), "deck": deck()}
	out["mounts"] = [{"name": m["name"], "weapon": m["weapon"], "train": m["name"] + "_train", "elevation": m["name"] + "_elevation", "pivot": m["pivot"], "trunnion": m["trunnion"], "heading": m["heading"],
		"muzzles": m["muzzles"], "travel": m["travel"], "laid": m.get("tilt", 0), "clear": c} for m, c in zip(mounts, clear)]
	out["directors"] = []
	out["launchers"] = torpedoes()
	out["cells"] = cells()
	# the lid's node, and where the middle of its top lies from its hinge as it stands shut on a cell whose hinge is ahead
	out["lids"] = {"strike": {"node": "cell_lid_strike", "middle": [-L["cells"]["gap"] - L["cells"]["lid"][0] / 2, 0, 0]}}
	out["hidden"] = ["lids"]   # the lids drawn shut as one node, for the viewer: the engine lays its own
	out["vents"] = []
	out["arrays"] = []
	for (name, corners), c in zip(faces.items(), clear[len(mounts):]):
		middle, normal, wide, high = looking(corners)
		out["arrays"].append({"name": "array_" + name, "centre": middle, "normal": normal, "width": wide, "height": high, "clear": c})
	out["radars"] = [{"name": "radar_" + n, "turn": f"radar_{n}_turn", "rate": L["regions"]["turning"][n], "centre": p} for n, p in (("mast", L["radars"]["mast"]["pivot"]), ("hangar", L["radars"]["hangar"]["pivot"]), ("masthead", [L["mast"]["axis"], sum(L["mast"]["disc"][:2]) / 2, 0]))]
	out["regions"] = regions(places, node)
	out["hull"]["tight"] = tight(places, node, out["regions"])
	out["lights"] = lights()
	out = rounded(out)
	out["joints"] = {**rounded(joints(), 6), **below.joints()}   # at three, the 130 mm gun would rest 3 mm low at its muzzle
	return out


def stages(folder):
	# The size her distant model stands in below, as claude/scripts/air/stagemeasure.py measured it in the game into the
	# file the game reads: type055.json, or type055-new.json for a build that has not taken over. None before the first measurement
	found = next((p for p in (Path(folder, "type055.json"), Path(folder, "type055-new.json")) if p.exists()), None)
	return json.loads(found.read_text()).get("stages") if found else None


def carried(path, folder):
	# A new build's file with the size measured on the last one, which stands until it is measured again
	kept, document = stages(folder), json.loads(Path(path).read_text())
	if kept and "stages" not in document:
		written({**document, "stages": kept}, path)
	return kept


def written(document, path):
	# One entry to a line, for a file that reads and compares well
	lines = []
	for key, value in document.items():
		text = json.dumps(value)
		if isinstance(value, list) and value and isinstance(value[0], dict):
			text = "[\n" + ",\n".join("  " + json.dumps(v) for v in value) + "\n ]"
		lines.append(f" {json.dumps(key)}: {text}")
	Path(path).write_text("{\n" + ",\n".join(lines) + "\n}\n")
