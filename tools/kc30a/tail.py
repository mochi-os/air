# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The KC-30A's moving tail: the tailplane, which tilts whole, its elevators, the
# rudder, and what lies round the tailplane's root: a shallow recess in the
# body's side and the plate that slides in it, a sheet that bends to lie on the
# body wherever the tailplane stands. The elevators and the rudder are cut out
# of the built skins (cuts.py) and given round noses, and the fixed parts the
# hollows those turn in. Shapes and motions are numpy only, so they can be
# measured without Blender.
import json
import math
from pathlib import Path

import numpy as np

import airframe as shape
import surfaces
from mesh import Part, cap, loft

metres, working = shape.metres, surfaces.working
SPEC = {k: v["value"] for k, v in shape.LAYOUT["tail"].items()}
PIVOT = np.array([SPEC["trim"]["pivot"][0], 0.0, SPEC["trim"]["pivot"][1]], float)
LOW, HIGH = SPEC["trim"]["travel"]
SHAPES = {"down": LOW, "half": LOW / 2, "up": HIGH}   # the tilts the plate's bend is drawn at, straight between them and rest
NODES = ("tailplane", "elevator_left", "elevator_right", "apron_left", "apron_right", "rudder")
WELLS = ("well_recess_", "well_elevator", "well_tailplane", "well_rudder", "well_fin")   # what they uncover
OUT = {"elevator": -0.2, "rudder": 0.3}   # the pose that is seen in


# --- the body's side --------------------------------------------------------
_stations, _heights = np.arange(49500.0, 56400.0, 50), np.arange(200.0, 2800.0, 10)


def _halves():
	# The body's half width by station and height
	roll, out = np.linspace(math.pi, 0, 721), []
	for s in _stations:
		p = shape.fuselage(np.full(roll.shape, s), roll)
		out.append(np.interp(_heights, p[:, 2], p[:, 1], left=0, right=0))
	return np.array(out)


_half = _halves()


def body(s, z):
	# How far out the body's skin stands at a station and height
	i = np.clip((np.asarray(s, float) - _stations[0]) / 50, 0, len(_stations) - 1.001)
	j = np.clip((np.asarray(z, float) - _heights[0]) / 10, 0, len(_heights) - 1.001)
	a, b = i.astype(int), j.astype(int)
	u, v = i - a, j - b
	return (_half[a, b] * (1 - u) + _half[a + 1, b] * u) * (1 - v) + (_half[a, b + 1] * (1 - u) + _half[a + 1, b + 1] * u) * v


def normal(s, z):
	# The way the body's side faces there
	n = np.stack([(body(s - 40, z) - body(s + 40, z)) / 80, np.ones(np.shape(s)), (body(s, z - 15) - body(s, z + 15)) / 30], -1)
	return n / np.linalg.norm(n, axis=-1)[..., None]


def tilted(points, angle):
	# Points turned with the tailplane, its leading edge up positive
	p = np.asarray(points, float) - PIVOT
	c, s = math.cos(angle), math.sin(angle)
	return np.stack([p[..., 0] * c + p[..., 2] * s, p[..., 1], p[..., 2] * c - p[..., 0] * s], -1) + PIVOT


def _aft(s):
	# From 0 in the recess to 1 where it has died out into the skin
	return shape.ease(s, *SPEC["recess"]["fade"])


def sunk(s):
	# How far under the skin the plate lies
	fore, aft = SPEC["recess"]["plate"]
	return fore + (aft - fore) * _aft(s)


def floor(s):
	# And the recess
	return SPEC["recess"]["depth"] * (1 - _aft(s))


def laid(s, z, deep):
	# Places on the body's side, port, so deep under its skin
	s, z = np.broadcast_arrays(np.asarray(s, float), np.asarray(z, float))
	return np.stack([s, body(s, z), z], -1) - normal(s, z) * np.asarray(deep, float)[..., None]


def follow(points, angle):
	# The plate's points, as they lie with the tailplane at the CAD's trim,
	# once it is tilted and they still lie on the body: in the tailplane's own frame
	p = np.asarray(points, float)
	m = np.where(p[:, 1:2] < 0, -1.0, 1.0) * [[0, 1, 0]] + [[1, 0, 1]]
	p = p * m
	n = normal(p[:, 0], p[:, 2])
	deep = (body(p[:, 0], p[:, 2]) - p[:, 1]) * n[:, 1]
	foot = p + n * deep[:, None]
	at = tilted(foot, angle)
	deep = deep + sunk(at[:, 0]) - sunk(foot[:, 0])
	return tilted(laid(at[:, 0], at[:, 2], deep), -angle) * m


def root(s, z):
	# How far out the tailplane's own skin starts: under the plate, however it is tilted, and behind the plate clear of the body
	at = [tilted(np.stack(np.broadcast_arrays(np.asarray(s, float), 0.0, np.asarray(z, float)), -1), t) for t in np.linspace(LOW, HIGH, 9)]
	halves = np.array([body(p[..., 0], p[..., 2]) for p in at])
	wide, line = halves.max(0), hinge(1000.0)
	past = np.maximum(np.asarray(s, float) - line, 0)
	for angle in np.linspace(*SPEC["elevator"]["turn"], 7):   # the elevator's, however it stands
		for t in (LOW, HIGH):
			p = np.stack(np.broadcast_arrays(line + past * math.cos(angle), 0.0, np.asarray(z, float) - past * math.sin(angle)), -1)
			p = tilted(np.where((past > 0)[..., None], p, np.stack(np.broadcast_arrays(np.asarray(s, float), 0.0, np.asarray(z, float)), -1)), t)
			wide = np.maximum(wide, body(p[..., 0], p[..., 2]))
	share = shape.ease(s, 53300, 53640)
	return (halves.min(0) - 45) * (1 - share) + (wide + SPEC["elevator"]["inner"]) * share


# --- lines ------------------------------------------------------------------
_front, _side = (np.asarray(shape.LINES[n], float) for n in ("elevator", "elevator_end"))
_fin = np.asarray(json.loads((Path(__file__).resolve().parent / "markings.json").read_text())["fin"]["value"]["hinge"], float)
_drawn = (shape.TAILPLANE_TIP - 300) / (shape._TIP_DRAWN - 300)
_foot = shape.curved(shape.LAYOUT["fillet"]["value"]["top"])


def hinge(y):
	# The elevators' hinge line: its station, so far out
	(s0, y0), (s1, y1) = _front[0], _front[-1]
	return s0 + (s1 - s0) * (shape.tail_drawn(y) - y0) / (y1 - y0)


def end(s):
	# The line across the elevators' outer end: how far out, at a station
	(s0, y0), (s1, y1) = _side[0], _side[-1]
	return 300 + (y0 + (y1 - y0) * (np.asarray(s, float) - s0) / (s1 - s0) - 300) * _drawn


def post(z):
	# The rudder's hinge line: its station, so high
	(s0, z0), (s1, z1) = _fin
	return s0 + (s1 - s0) * (np.asarray(z, float) - z0) / (z1 - z0)


def foot(s):
	# The top of the fairing along the fin's root, which the rudder stands over
	last = shape.LAYOUT["fillet"]["value"]["top"][-1]
	return np.where(np.asarray(s, float) < last[0], _foot(np.minimum(s, last[0])), last[1] - 0.075 * (np.asarray(s, float) - last[0]))


def _corner(front, off, y):
	# Where a line along a surface's front meets one across its end
	for _ in range(60):
		y = 0.5 * y + 0.5 * float(off(front(y)))
	return float(front(y)), y


def _outline(front, back, off, on, first, far, last=None, more=()):
	# A surface's outline and the gap's round it, in plan (station, out): front
	# and back, the two sides of the gap along its hinge, off and on, of the one
	# across its end, the surface's own first; first: where its front starts;
	# far: past its trailing edge; last: more of its outline there; more:
	# stations its end turns at
	y = float(off(front(first)))
	a, b = _corner(front, off, y), _corner(back, on, y)
	run = lambda at, f: [(float(s), float(f(s))) for s in sorted({*np.linspace(at[0], far, 40), *more})]
	mine = {"front": [(float(front(first)), first), a], "end": run(a, off)}
	fixed = {"front": [(float(back(first)), first), b], "end": run(b, on)}
	return mine, fixed, {"surface": [*mine["front"], *mine["end"][1:], *(last or [(far, first)])], "gap": [*fixed["front"], *fixed["end"][1:], *mine["end"][::-1], mine["front"][0]]}


# --- sections across a hinge ------------------------------------------------
def nose(at, top, low, stretch, half):
	# A round nose from a surface's upper edge to its lower one: (station, height)
	middle, r = (float(top(at)) + float(low(at))) / 2, max((float(top(at)) - float(low(at))) / 2 - 5, 3)
	arc = [(at + r * stretch * math.cos(v), middle + r * math.sin(v)) for v in np.linspace(math.pi / 2, 1.5 * math.pi, 13)]
	return np.array([(at + half, float(top(at + half))), *arc, (at + half, float(low(at + half)))])


def hollow(at, top, low, stretch, half):
	# What it turns in, from the fixed skin's upper edge to its lower one
	middle, r = (float(top(at)) + float(low(at))) / 2, (float(top(at)) - float(low(at))) / 2 + 9
	edge, out = at - half, []
	start = math.acos(-min((half + 1) / (r * stretch), 0.95))
	for v in np.linspace(start, 2 * math.pi - start, 13):
		s = at + r * stretch * math.cos(v)
		out.append((s, float(np.clip(middle + r * math.sin(v), min(float(low(s)) + 3, middle), max(float(top(s)) - 3, middle)))))
	return np.array([(edge, float(top(edge))), *out, (edge, float(low(edge)))])


def _hinges(onto, fixed, name, base, rims, line, upper, lower, stretch, spans=None):
	# The round nose along a surface's front, onto `onto`, and its hollow, onto
	# `fixed`: rims, {"nose", "hollow"}: the skins' upper and lower edges there;
	# upper, lower(station, out) -> the skins' heights. Returns both runs of rings
	half, out = SPEC["elevator" if base == "elevator" else "rudder"]["gap"] / 2, {}
	for kind, section in (("nose", nose), ("hollow", hollow)):
		top, low = rims[kind]
		first, last = max(top[0, 1], low[0, 1]), min(top[-1, 1], low[-1, 1])
		at = surfaces._spans(first, last, top, low)
		rings = [surfaces._pinned(surfaces._ring(lambda y, section=section: section(float(line(y)), lambda s: upper(s, y), lambda s: lower(s, y), stretch, half), y), top, low) for y in at]
		out[kind] = rings
	return out


# --- meshes -----------------------------------------------------------------
class _Turned:
	# A cut piece of the fin with its height and its thickness changed about, so that it lies as a wing's does
	def __init__(self, sheet):
		self.vertices, self.rim = np.array(sheet.vertices)[:, [0, 2, 1]], sheet.rim


def _turned(part):
	# And back again
	out = Part()
	out.add(np.array(part.vertices)[:, [0, 2, 1]], [f[::-1] for f in part.faces], part.finishes, [f[::-1] for f in part.flat], part.islands)
	out.smooth = list(part.smooth)
	return out


def _band(part, name, left, right, finish, up):
	# The flat between two runs of points that go aft side by side, facing up (1) or down (-1)
	a, b = (np.asarray(r, float)[np.argsort(np.asarray(r, float)[:, 0], kind="stable")] for r in (left, right))
	p, faces, i, j = np.vstack([a, b]), [], 0, 0
	while i < len(a) - 1 or j < len(b) - 1:
		if j == len(b) - 1 or (i < len(a) - 1 and a[i + 1, 0] <= b[j + 1, 0]):
			face, i = (i, i + 1, len(a) + j), i + 1
		else:
			face, j = (i, len(a) + j + 1, len(a) + j), j + 1
		if np.linalg.norm(np.cross(p[face[1]] - p[face[0]], p[face[2]] - p[face[0]])) > 1:
			faces.append(face)
	flat, p = p[:, [0, 1]] / 1000, metres(p)
	way = sum(np.cross(p[f[1]] - p[f[0]], p[f[2]] - p[f[0]])[2] for f in faces)
	faces = [f if way * up > 0 else f[::-1] for f in faces]
	part.add(p, faces, finish, [[tuple(map(float, flat[k])) for k in f] for f in faces], name, 0, False)


def _root(sheet, taken):
	# A cut piece's own edge at the tailplane's root, from its fore end aft
	p = working(np.array(sheet.vertices)[sorted({k for e in sheet.rim() for k in e})])
	p = p[p[:, 1] < 1650]
	keep = [q for q in p if min(np.linalg.norm(q - t) for t in taken[1:]) > 0.5]
	return np.array(sorted(keep, key=lambda q: q[0]))


def skins(part, surface, chordwise):
	# The tailplane, whole, both sides
	x, side = chordwise(19)
	y = np.full(x.shape, 1200.0)
	for _ in range(30):
		p = shape.tailplane(y, x, side)
		y = root(p[:, 0], p[:, 2])
	p = shape.tailplane(y, x, side)
	rings = [p, *(shape.tailplane(np.full(x.shape, v), x, side) for v in np.concatenate([[1650], np.linspace(2200, 8200, 9), np.linspace(8500, 9600, 9), [9650, 9680, 9694]]))]
	for port in (True, False):
		surface(part, f"tailplane_{'left' if port else 'right'}", rings, "skin", port, 1)
	return {k: p[side == k][np.argsort(p[side == k][:, 0], kind="stable")] for k in (1, -1)}


def _height(side):
	# The tailplane's skin at a station and so far out
	def at(s, y):
		drawn = shape.tail_drawn(y)
		fore, aft = shape.TAILPLANE_FORE(drawn), shape.TAILPLANE_AFT(drawn)
		return shape.tailplane(y, np.clip((np.asarray(s, float) - fore) / (aft - fore), 0, 1), side)[..., 2]
	return at


def elevators(parts, edges, mirrored, append):
	import cuts

	half, (near, far_) = SPEC["elevator"]["gap"] / 2, SPEC["elevator"]["end"]
	(s0, _), (s1, _) = _side[0], _side[-1]
	wide = lambda s: np.interp(s, [s0, s1], [near - 4, far_ - 4])
	mine, fixed, outlines = _outline(lambda y: hinge(y) + half, lambda y: hinge(y) - half, lambda s: end(s) - wide(s), lambda s: end(s) + 4, 500.0, 57960.0)
	skin, got = parts["tailplane"], {}
	for side, m in (("left", 1), ("right", -1)):
		for face, last in ((1, ".0"), (-1, ".1")):
			chosen = [k for k, n in enumerate(skin.islands) if n.startswith(f"tailplane_{side}.") and ".tip" not in n and n.endswith(last)]
			sheets = cuts.carve(skin, chosen, lambda v, m=m: working(v)[:, :2] * [1, m], outlines)
			cuts.lay(parts[f"elevator_{side}"], sheets["surface"])
			if m > 0:
				own, gap = sheets["surface"], sheets["gap"]
				got[face] = {"nose": surfaces._rim(own, mine["front"]), "end": surfaces._rim(own, mine["end"]), "hollow": surfaces._rim(gap, fixed["front"]), "far": surfaces._rim(gap, fixed["end"])}
				got[face]["root"] = np.vstack([got[face]["nose"][:1], _root(own, np.vstack([got[face]["nose"], got[face]["end"]]))])
				first = got[face]["hollow"][0]
				got[face]["inner"] = np.vstack([edges[face][edges[face][:, 0] < first[0] - 1], first])
	on, onto = Part(), Part()
	stretch = math.hypot(1, (hinge(5000.0) - hinge(4000.0)) / 1000)
	rings = _hinges(on, onto, "elevator", "elevator", {k: (got[1][k], got[-1][k]) for k in ("nose", "hollow")}, hinge, _height(1), _height(-1), stretch)
	surfaces._laid(on, "well_elevator", [r[::-1] for r in rings["nose"]], "door")
	surfaces._laid(onto, "well_tailplane", rings["hollow"], "cove")
	surfaces._closed(on, "well_elevator.root", [rings["nose"][0], got[-1]["root"], got[1]["root"][::-1]], "door", -1)
	surfaces._closed(on, "well_elevator.end", [rings["nose"][-1], got[-1]["end"], got[1]["end"][::-1]], "door", 1)
	surfaces._closed(onto, "well_tailplane.root", [got[1]["inner"], rings["hollow"][0], got[-1]["inner"][::-1]], "door", -1)
	surfaces._closed(onto, "well_tailplane.end", [rings["hollow"][-1], got[-1]["far"], got[1]["far"][::-1]], "cove", -1)
	for part, left, right in ((on, "elevator_left", "elevator_right"), (onto, "tailplane", "tailplane")):
		append(parts[left], part)
		mirrored(part, parts[right])


def rudder(parts, append):
	import cuts

	half, (over, under) = SPEC["rudder"]["gap"] / 2, SPEC["rudder"]["foot"]
	# its front runs down to its foot, which runs aft along the fairing's top
	front, back = (lambda z, k=k: post(z) + k * half for k in (1, -1))
	tall, far, stop = shape.FIN_TIP + 60, 55900.0, shape.LAYOUT["fillet"]["value"]["top"][-1][0]
	mine, fixed, outlines = _outline(front, back, lambda s: foot(s) + over, lambda s: foot(s) + under - 90 * (s > stop - 3), tall, far, [(59100.0, tall)], (stop - 4, stop - 2))   # the fixed fin ends in the fairing's own end
	skin, got = parts["body"], {}
	plan = lambda v: working(v)[:, [0, 2]]
	middles = np.array([np.mean([skin.vertices[i][1] for i in f]) for f in skin.faces])
	for face in (1, -1):
		chosen = [k for k, n in enumerate(skin.islands) if n.startswith("fin.") and ".tip" not in n and middles[k] * face > 0]
		sheets = cuts.carve(skin, chosen, plan, outlines)
		middles = np.array([np.mean([skin.vertices[i][1] for i in f]) for f in skin.faces])
		cuts.lay(parts["rudder"], sheets["surface"])
		own, gap = _Turned(sheets["surface"]), _Turned(sheets["gap"])
		got[face] = {"nose": surfaces._rim(own, mine["front"][::-1]), "foot": surfaces._rim(own, mine["end"]), "hollow": surfaces._rim(gap, fixed["front"][::-1]), "root": surfaces._rim(gap, fixed["end"])}
	top = shape.FIN_TIP - 2
	box = lambda a, b: [(a, -400.0), (b, -400.0), (b, 400.0), (a, 400.0)]
	chosen = [k for k, n in enumerate(skin.islands) if n.startswith("fin.tip")]
	lid = cuts.carve(skin, chosen, lambda v: working(v)[:, :2], {"surface": box(float(front(top)), 59100.0), "gap": box(float(back(top)), float(front(top)))})
	cuts.lay(parts["rudder"], lid["surface"])
	on, onto = Part(), Part()
	stretch = math.hypot(1, (post(5000.0) - post(4000.0)) / 1000)
	rings = _hinges(on, onto, "rudder", "rudder", {k: (got[1][k], got[-1][k]) for k in ("nose", "hollow")}, post, lambda s, z: shape.fin_half(s, z), lambda s, z: -shape.fin_half(s, z), stretch)
	last = rings["nose"][-1]   # its top, under the fin's own
	last[2:-2, 1] -= 12
	surfaces._laid(on, "well_rudder", [r[::-1] for r in rings["nose"]], "door")
	surfaces._laid(onto, "well_fin", rings["hollow"], "cove")
	surfaces._closed(on, "well_rudder.top", [last], "door", 1)
	surfaces._closed(on, "well_rudder.foot", [rings["nose"][0]], "door", -1)
	surfaces._closed(onto, "well_fin.root", [rings["hollow"][0]], "cove", 1)
	append(parts["rudder"], _turned(on))
	append(skin, _turned(onto))
	upright = lambda run: np.asarray(run)[:, [0, 2, 1]]
	_band(parts["rudder"], "well_rudder.under", upright(got[1]["foot"]), upright(got[-1]["foot"]), "door", -1)
	_band(skin, "well_fin.over", upright(got[1]["root"]), upright(got[-1]["root"]), "cove", 1)


def rounded(points, share=5):
	# A closed line through points, bent smoothly round them
	p = np.asarray(points, float)
	t = np.arange(share)[:, None] / share
	a, b, c, d = (np.roll(p, k, 0) for k in (1, 0, -1, -2))
	return np.concatenate([0.5 * (2 * b[k] + (c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t**2 + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t**3) for k in range(len(p))])


def across(line, s):
	# How low and high a closed line runs at a station
	a, b = line, np.roll(line, -1, 0)
	k = np.nonzero((a[:, 0] - s) * (b[:, 0] - s) <= 0)[0]
	z = [a[i, 1] + (b[i, 1] - a[i, 1]) * (s - a[i, 0]) / (b[i, 0] - a[i, 0]) if a[i, 0] != b[i, 0] else a[i, 1] for i in k]
	return min(z), max(z)


def _off(point, line):
	# How far a flat point lies from a closed line
	a, b = line, np.roll(line, -1, 0)
	t = np.clip(np.sum((point - a) * (b - a), 1) / np.sum((b - a) ** 2, 1), 0, 1)[:, None]
	return float(np.linalg.norm(a + (b - a) * t - point, axis=1).min())


def recesses(part):
	# The shallow recess in the body's side round the tailplane's root, out of its own skin
	import cuts

	line = rounded(SPEC["opening"], 3)
	v = working(np.array(part.vertices))
	middles = np.array([v[f].mean(0) for f in part.faces])
	for side, m in (("left", 1), ("right", -1)):
		chosen = [k for k, n in enumerate(part.islands) if n.startswith("body.") and k < len(middles) and middles[k, 1] * m > 300 and 49500 < middles[k, 0] < 54500]
		sheet = cuts.carve(part, chosen, lambda v: working(v)[:, [0, 2]], {"recess": line})["recess"]
		v = working(np.array(part.vertices))
		middles = np.array([v[f].mean(0) for f in part.faces])
		p = np.array(sheet.vertices)
		at = working(p)
		deep = floor(at[:, 0]) / 1000
		inner = p - normal(at[:, 0], at[:, 2]) * [-1, m, 1] * deep[:, None]
		part.add(inner, sheet.faces, "bare", [[(float(p[k, 0]), float(p[k, 2])) for k in f] for f in sheet.faces], f"well_recess_{side}")
		points, faces, spots, run = [], [], [], 0.0
		for a, b in sheet.rim():   # its wall, down from the skin's edge
			middle = working((p[a] + p[b]) / 2)[[0, 2]]
			if max(deep[a], deep[b]) < 0.0003 or _off(middle, line) > 5:   # or a join in the skin itself
				continue
			long, base = float(np.linalg.norm(p[b] - p[a])), len(points)
			points += [p[a], p[b], inner[b], inner[a]]
			faces.append([base, base + 1, base + 2, base + 3])
			spots.append([(run, 0.0), (run + long, 0.0), (run + long, float(deep[b])), (run, float(deep[a]))])
			run += long
		part.add(points, faces, "skin", spots, [f"well_recess_{side}.rim.{int(s[0][0] // 2)}" for s in spots], 0, False)


def aprons(parts, mirrored, append):
	# The plate over the recess, port, and its beaded edge; then the starboard one
	line, (wide, tall) = rounded(SPEC["plate"], 4), SPEC["recess"]["bead"]
	way = np.roll(line, -1, 0) - np.roll(line, 1, 0)
	way /= np.linalg.norm(way, axis=1)[:, None]
	inward = np.stack([-way[:, 1], way[:, 0]], -1)
	if np.sum(inward * (line.mean(0) - line)) < 0:
		inward = -inward
	part = Part()
	edge = line + inward * wide / 2
	low, high = edge[:, 0].min(), edge[:, 0].max()
	rows = []
	for t in np.linspace(0, math.pi, 41):
		s = low + 1 + (high - low - 2) * (1 - math.cos(t)) / 2
		z = np.linspace(*across(edge, s), 17)
		rows.append(laid(s, z, sunk(np.full(17, s))))
	inside = metres([52000, 0, 1600])
	loft(part, "apron_left", metres(np.array(rows)), "skin", inside=inside)
	profile = [(wide + 1, lambda s: sunk(s) + 1), (wide * 0.85, lambda s: sunk(s) - 0.75 * tall), (wide / 2, lambda s: sunk(s) - tall), (wide * 0.15, lambda s: sunk(s) - 0.7 * tall), (0.0, lambda s: sunk(s) + 1), (0.0, lambda s: np.maximum(floor(s) + 3, sunk(s) + 4))]
	columns = []
	for off, deep in profile:
		q = line + inward * off
		columns.append(laid(q[:, 0], q[:, 1], deep(q[:, 0])))
	rings = np.stack(columns, 1)
	loft(part, "bead_left", metres(np.concatenate([rings, rings[:1]])), "strap", along=4, inside=inside)
	append(parts["apron_left"], part)
	mirrored(part, parts["apron_right"])


def openings(parts, edges, mirrored, append):
	elevators(parts, edges, mirrored, append)
	rudder(parts, append)
	recesses(parts["body"])
	aprons(parts, mirrored, append)


# --- joints -----------------------------------------------------------------
def pivots():
	# The elevators' hinge, port, and the rudder's: two points of each
	middle = lambda y: np.array([hinge(y), y, float(_height(1)(hinge(y), y) + _height(-1)(hinge(y), y)) / 2])
	return (middle(1500.0), middle(8200.0)), (np.array([post(3500.0), 0, 3500.0]), np.array([post(11000.0), 0, 11000.0]))


def moves():
	# Each surface's turn, the elevators' port one's: its trailing edge down positive; the rudder's to port
	(a, b), (c, d) = pivots()
	turn = SPEC["rudder"]["turn"]
	elevator = surfaces._hinge((a, b), SPEC["elevator"]["turn"], True)
	way = (d - c) / np.linalg.norm(d - c)
	if surfaces.turned([1000.0, 0, 0], way, 0.1)[1] < 0:
		way = -way
	return {"elevator": elevator, "rudder": surfaces.Move((c + d) / 2, way, way, [[-turn, -turn, 0], [0, 0, 0], [turn, turn, 0]])}


def carrier(name, at):
	# The surface a static wick stands on: the tailplane's by how far out, the fin's by its station and height
	if name == "tailplane":
		return "elevator" if at < float(end(shape.TAILPLANE_AFT(shape.tail_drawn(at)))) - 20 else "tailplane"
	s, z = at
	return "rudder" if s > post(z) else "body"


def joints(heading):
	# {joint: (its rig entry, its node's origin in the working frame, its parent)}
	number = lambda v: [round(float(x), 5) + 0.0 for x in v]
	keys = lambda *v: [[round(float(x), 5) + 0.0, round(float(x), 5) + 0.0] for x in v]
	move = moves()
	out = {"tailplane": ({"motion": "rotate", "axis": [0.0, 0.0, 1.0], "drive": "trim", "keys": keys(LOW, HIGH)}, tuple(PIVOT), None)}
	for side, m in (("left", 1), ("right", -1)):
		mirror = np.array([1, m, 1])
		out[f"elevator_{side}"] = ({"motion": "rotate", "axis": number(-m * np.array(heading(move["elevator"].way * mirror))), "drive": "elevator", "keys": keys(*SPEC["elevator"]["turn"])}, tuple(move["elevator"].origin * mirror), "tailplane")
		down, half, up = SHAPES["down"], SHAPES["half"], SHAPES["up"]
		shares = {"down": [[down, 1.0], [half, 0.0]], "half": [[down, 0.0], [half, 1.0], [0.0, 0.0]], "up": [[0.0, 0.0], [up, 1.0]]}
		out[f"apron_{side}"] = ({"motion": "morph", "morphs": {k: {"drive": "trim", "keys": v} for k, v in shares.items()}}, tuple(PIVOT), "tailplane")
	out["rudder"] = ({"motion": "rotate", "axis": number(-np.array(heading(move["rudder"].way))), "drive": "rudder", "keys": keys(-SPEC["rudder"]["turn"], SPEC["rudder"]["turn"])}, tuple(move["rudder"].origin), None)
	return out


def shapes(name):
	# A node's bends: {shape key: points at rest (the working frame) -> points bent}
	return {k: lambda p, t=t: follow(p, t) for k, t in SHAPES.items()} if name.startswith("apron_") else {}
