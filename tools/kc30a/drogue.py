# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the refuelling drogue (claude/plans/air-kc30a.md, Contract) from
# nothing on each run: the reception coupling, the basket's ribs, net and
# canopy, the stem it swivels on and the hose's spring guard. Every size comes
# from facts.json (layout.drogue, coupling), and nothing here knows of the pod
# or the A330, so any hose store can carry it.
#
# True metres in the engine's axes, x forward along the hose toward the pod, y
# up, z to the right; the origin where the hose leaves the stem. Nodes:
# `drogue` (the coupling and basket, turning about the swivel), `stem` and
# `boot` (the spring guard with the hose inside it, straight; the engine bends
# it along the hose's curve).
#
# Stations are millimetres aft of the white body's aft edge along the drogue's
# axis, rolls degrees from up toward the right.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P drogue.py -- OUT.glb OUT.json [--draft [--clean]] [--whole] [--facts FILE]
# --draft: flat colours on every face there is; with --clean, on the fewer that are left (thin.py, unseen.py); --whole: painted, on every face there is
import json, math, sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from mesh import Part, measured  # noqa: E402
import sheets  # noqa: E402, F401  this folder's, before the clean-up's tools bring the shared one of its name

ARGS = sys.argv[sys.argv.index("--") + 1 :]


def option(name):
	# An option's value (--name VALUE), taken out of ARGS; None if not given
	if name not in ARGS:
		return None
	i = ARGS.index(name)
	value = ARGS[i + 1]
	del ARGS[i : i + 2]
	return value


FACTS = json.loads(Path(option("--facts") or HERE / "facts.json").read_text())
SPEC = {k: v["value"] for k, v in FACTS["layout"]["drogue"].items() if isinstance(v, dict)}
RINGS = SPEC["rings"]
RIBS = SPEC["ribs"]
PITCH = 360 / RIBS
START = SPEC["guard"]["start"]
SWIVEL = SPEC["stem"]["swivel"]
INCH = 25.4
SIDES = 64
# Linear base colours by finish, before the paint's wear
COLOURS = {
	"white": (0.72, 0.72, 0.70), "cream": (0.60, 0.58, 0.44), "ring": (0.17, 0.19, 0.20), "collar": (0.16, 0.17, 0.19),
	"dark": (0.012, 0.012, 0.014), "bore": (0.05, 0.045, 0.04), "rib": (0.022, 0.018, 0.015), "stem": (0.10, 0.11, 0.12),
	"red": (0.42, 0.02, 0.03), "bright": (0.45, 0.45, 0.46), "wire": (0.30, 0.27, 0.22), "hose": (0.011, 0.011, 0.013),
	"stripe": (0.30, 0.03, 0.03), "tab": (0.70, 0.70, 0.67), "webbing": (0.085, 0.085, 0.05), "strap": (0.012, 0.012, 0.012), "net": (0.03, 0.028, 0.025),
	"edge": (0.14, 0.11, 0.07),
}
# Each finish's roughness and metalness, judged from the close photos: none fully metallic, as on the tanker
SURFACE = {
	"white": (0.50, 0), "cream": (0.62, 0), "ring": (0.42, 0.4), "collar": (0.48, 0.3), "dark": (0.80, 0), "bore": (0.60, 0.3), "rib": (0.52, 0), "stem": (0.40, 0.45),
	"red": (0.42, 0), "bright": (0.34, 0.55), "wire": (0.40, 0.5), "hose": (0.78, 0), "stripe": (0.70, 0), "tab": (0.92, 0), "webbing": (0.95, 0), "strap": (0.90, 0), "net": (0.50, 0.4),
	"edge": (0.50, 0.3),
}
# The material each finish is drawn with
MATERIAL = {k: "canopy" if k in ("tab", "webbing", "strap") else "net" if k == "net" else "drogue" for k in COLOURS}


def place(station, radius, roll):
	# Blender's axes (x forward, y to the left, z up), metres
	a = np.radians(roll)
	return np.stack(np.broadcast_arrays((START - np.asarray(station, float)) / 1000, -np.asarray(radius) * np.sin(a) / 1000, np.asarray(radius) * np.cos(a) / 1000), -1)


def exported(station, radius=0.0, roll=0.0):
	x, y, z = place(station, radius, roll)
	return [round(float(x), 5), round(float(z), 5), round(float(-y), 5)]


def curve(points, count):
	# A smooth line through (station, radius) points, `count` samples evenly
	# along it: a centripetal Catmull-Rom, which neither loops nor overshoots
	# where the spacing changes (the flare's kink)
	p = np.array(points, float)
	p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	out = []
	for i in range(1, len(p) - 2):
		q = p[i - 1 : i + 3]
		t = np.concatenate([[0], np.cumsum(np.sqrt(np.linalg.norm(np.diff(q, axis=0), axis=1)))])
		u = np.linspace(t[1], t[2], 24, endpoint=i == len(p) - 3)[:, None]
		a = [((t[j + 1] - u) * q[j] + (u - t[j]) * q[j + 1]) / (t[j + 1] - t[j]) for j in range(3)]
		b = [((t[j + 2] - u) * a[j] + (u - t[j]) * a[j + 1]) / (t[j + 2] - t[j]) for j in range(2)]
		out.append(((t[2] - u) * b[0] + (u - t[1]) * b[1]) / (t[2] - t[1]))
	line = np.vstack(out)
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	at = np.linspace(0, along[-1], count)
	return np.stack([np.interp(at, along, line[:, k]) for k in (0, 1)], -1)


def revolve(part, name, profile, finishes, sides=SIDES, end=(False, False), quarters=4):
	# A surface of revolution through (station, radius) points, its outside on
	# the left of the way they run (forward to aft, seen with the radius up);
	# finishes: one a stretch between points; end: which ends are closed
	profile = np.array(profile, float)
	rolls = np.arange(sides) * 360 / sides
	vertices = np.concatenate([place(s, r, rolls) for s, r in profile])
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(profile, axis=0), axis=1))]) / 1000
	faces, flat, island, paint = [], [], [], []
	for i in range(len(profile) - 1):
		wide = max(profile[max(0, i - 0) : i + 2, 1]) / 1000
		for j in range(sides):
			k = (j + 1) % sides
			faces.append([i * sides + j, (i + 1) * sides + j, (i + 1) * sides + k, i * sides + k])
			a, b = math.radians(rolls[j]), math.radians(rolls[j] + 360 / sides)
			quarter = j * quarters // sides
			middle = math.radians((quarter + 0.5) * 360 / quarters)
			# each ring at its own width round the island's middle, so a cone keeps its scale
			ra, rb = profile[i, 1] / 1000, profile[i + 1, 1] / 1000
			flat.append([((a - middle) * ra, along[i]), ((a - middle) * rb, along[i + 1]), ((b - middle) * rb, along[i + 1]), ((b - middle) * ra, along[i])])
			island.append(f"{name}.{quarter}")
			paint.append(finishes if isinstance(finishes, str) else finishes[i])
	part.add(vertices, faces, paint, flat, island)
	for which, at in ((0, 0), (1, len(profile) - 1)):
		if end[which]:
			ring = place(profile[at, 0], profile[at, 1], rolls)
			order = list(range(sides)) if which == 0 else list(range(sides))[::-1]
			part.add(ring, [order], finishes if isinstance(finishes, str) else finishes[at - which], [[(profile[at, 1] / 1000 * math.sin(math.radians(rolls[j])), profile[at, 1] / 1000 * math.cos(math.radians(rolls[j]))) for j in order]], f"{name}.end{which}", smooth=False)


def tube(part, name, points, radius, finish, sides=4, closed=False, copy=0, up=None):
	# A round wire along points (Blender's axes, metres), `radius` in mm
	p = np.array(points, float)
	n = len(p)
	forward = np.roll(p, -1, 0) - np.roll(p, 1, 0) if closed else np.gradient(p, axis=0)
	forward /= np.linalg.norm(forward, axis=1)[:, None]
	out = up if up is not None else p * [0, 1, 1]
	across = np.cross(forward, out)
	across /= np.linalg.norm(across, axis=1)[:, None]
	out = np.cross(across, forward)
	a = np.arange(sides) / sides * 2 * math.pi
	r = radius / 1000
	vertices = (p[:, None] + r * (np.cos(a)[None, :, None] * out[:, None] + np.sin(a)[None, :, None] * across[:, None])).reshape(-1, 3)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.vstack([p, p[:1]]) if closed else p, axis=0), axis=1))])
	faces, flat = [], []
	for i in range(n if closed else n - 1):
		for j in range(sides):
			k, m = (j + 1) % sides, (i + 1) % n
			faces.append([i * sides + j, i * sides + k, m * sides + k, m * sides + j])
			w = 2 * math.pi * r / sides
			flat.append([(step[i], j * w), (step[i], (j + 1) * w), (step[i + 1], (j + 1) * w), (step[i + 1], j * w)])
	part.add(vertices, faces, finish, flat, name, copy)


def coupling(part):
	# The body from the cup the ball sits in, over the cream ring, the
	# joint and the white skin to the slotted collar, then in through its mouth
	# down the guide cone to the bore
	body, collar = RINGS["body_aft"], RINGS["collar_aft"]
	fore = RINGS["body_fore"]
	mouth = SPEC["mouth"]
	wide, throat = (FACTS["coupling"][k]["value"] * INCH / 2 for k in ("mouth", "throat"))
	cone = mouth - (wide - throat) / math.tan(math.radians(FACTS["coupling"]["cone"]["value"] / 2))
	cup = RINGS["cream_fore"]
	profile = [(cup[0] + 14, 0.5), (cup[0] + 12, cup[1] - 8), (cup[0] - 7, cup[1] - 4)]
	finishes = ["dark", "dark"]
	for s, r, finish in ((-291, 91, "ring"), (-277, 98, "cream"), (-256, 105, "cream"), (-233, 109.5, "cream"), (fore[0] - 4, fore[1] - 0.5, "cream"),
			(fore[0] - 3, fore[1] - 3, "dark"), (fore[0] + 2, fore[1] - 3, "dark"), (fore[0] + 3, fore[1] + 0.5, "dark"), (body[0] - 3, body[1] - 0.4, "white"),
			(body[0], body[1] - 2, "white"), (body[0] + 0.5, collar[1] + 1, "collar"), (collar[0] - 3, collar[1] + 0.5, "collar"), (collar[0], collar[1] - 2, "collar"),
			(collar[0], 126, "collar"), (collar[0] - 4, 122, "bore"), (mouth + 25, wide + 7, "bore"), (mouth, wide, "bore"), (cone, throat, "bore"), (SPEC["seat"] + 60, throat, "dark"), (SPEC["seat"] + 60, 0.5, "dark")):
		profile.append((s, r))
		finishes.append(finish)
	revolve(part, "body", profile, finishes)


def blade():
	# A rib's outline, both edges sampled alike: its outer edge from the collar
	# out to its tip and on under the canopy, its inner edge to its wide end
	# and round to the same place
	band = np.array(SPEC["canopy"]["outer"], float)
	under = lambda s: (s, float(np.interp(s, band[:, 0], band[:, 1])) - 11)
	tip = SPEC["rib_outer"][-1]
	outer = curve([tuple(p) for p in SPEC["rib_outer"][:-1]] + [(tip[0] - 2, tip[1] - 9), under(325), under(350), under(388)], 34)
	last = SPEC["rib_inner"][-1]
	inner = curve([tuple(p) for p in SPEC["rib_inner"]] + [(last[0] + 1, last[1] + 18), (last[0] - 4, last[1] + 45), (390, under(390)[1] - 3)], 34)
	return outer, inner


def ribs(part):
	outer, inner = blade()
	half = SPEC["rib_thickness"] / 2
	n = len(outer)
	for k in range(RIBS):
		roll = k * PITCH
		a = math.radians(roll)
		side = np.array([0, -math.cos(a), -math.sin(a)]) * half / 1000   # toward the greater roll
		o, i = place(outer[:, 0], outer[:, 1], roll), place(inner[:, 0], inner[:, 1], roll)
		vertices = np.concatenate([o + side, i + side, o - side, i - side])
		faces, flat, island = [], [], []
		for j in range(n - 1):
			q = [outer[j] / 1000, outer[j + 1] / 1000, inner[j + 1] / 1000, inner[j] / 1000]
			faces.append([j, j + 1, n + j + 1, n + j])
			flat.append([tuple(p) for p in q])
			island.append("rib.right")
			faces.append([2 * n + j, 3 * n + j, 3 * n + j + 1, 2 * n + j + 1])
			flat.append([tuple(q[0]), tuple(q[3]), tuple(q[2]), tuple(q[1])])
			island.append("rib.left")
		part.add(vertices, faces, "rib", flat, island, k, smooth=False)
		# the edges, on corners of their own so they shade sharp
		for name, line, turn in (("outer", outer, -1), ("inner", inner, 1)):
			p = place(line[:, 0], line[:, 1], roll)
			step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]) / 1000
			w = 2 * half / 1000
			faces = [[j, j + 1, n + j + 1, n + j][::turn] for j in range(n - 1)]
			flat = [[(step[j], 0), (step[j + 1], 0), (step[j + 1], w), (step[j], w)][::turn] for j in range(n - 1)]
			part.add(np.concatenate([p + side, p - side]), faces, "edge", flat, f"rib.{name}", k)


def middle():
	# The line the net lies along: midway across the ribs, from its front wire
	# to the canopy
	outer, inner = blade()
	at = np.linspace(SPEC["net"]["front"], 372, 60)
	o = np.array(SPEC["rib_outer"], float)
	i = np.array(SPEC["rib_inner"], float)
	band = np.array(SPEC["canopy"]["outer"], float)
	top = np.where(at <= o[-1, 0], np.interp(at, o[:, 0], o[:, 1]), np.interp(at, band[:, 0], band[:, 1]) - 12)
	line = np.stack([at, (top + np.interp(at, i[:, 0], i[:, 1])) / 2], -1)
	return curve(line[::12].tolist() + [line[-1].tolist()], 1 + 4 * SPEC["net"]["cells"])


def net(part):
	line = middle()
	ring = place(line[0, 0], line[0, 1], np.arange(RIBS * 2) * PITCH / 2)
	tube(part, "net.ring", ring, 1.2, "net", 4, closed=True)
	cells = SPEC["net"]["cells"]
	for k in range(RIBS):
		for c in range(cells):
			for lean in (0, 1):
				q = line[4 * c : 4 * c + 5]
				share = np.linspace(0, 1, 5)
				roll = (k + (share if lean else 1 - share)) * PITCH
				tube(part, "net.wire", place(q[::2, 0], q[::2, 1] + (0.8 if lean else -0.8), roll[::2]), 0.9, "net", 3, copy=1 + k * cells * 2 + c * 2 + lean if k + c + lean else 0)


def canopy(part):
	# Between each pair of ribs a white tab puffed outward, three holes down
	# it; at each rib a strip of webbing set back, a black strap across it
	spec = SPEC["canopy"]
	band = curve(spec["outer"], 60)
	radius = lambda s: np.interp(s, band[:, 0], band[:, 1])
	first, last = band[0, 0], band[-1, 0]
	half = spec["tab"] / 2
	hole = spec["hole"] / 2
	holes = spec["holes"]
	cuts = [holes[0] - 15.5] + [(a + b) / 2 for a, b in zip(holes, holes[1:])] + [last + 3]
	rows = list(np.linspace(first, cuts[0], 5))
	columns = np.linspace(-1, 1, 5)
	reach = lambda s: float(radius(np.minimum(s, last))) - max(0, s - last) * 0.6
	arc = np.interp(np.linspace(first - 5, last + 6, 200), np.linspace(first - 5, last + 6, 200), np.concatenate([[0], np.cumsum(np.hypot(np.diff(np.linspace(first - 5, last + 6, 200)), np.diff([reach(s) for s in np.linspace(first - 5, last + 6, 200)])))]))
	along = lambda s: float(np.interp(s, np.linspace(first - 5, last + 6, 200), arc)) / 1000
	def spot(u, s, k):
		# a tab's surface: u across it (-1..1), its middle proud of its edges
		return place(s, reach(s) - 5 * u * u, (k + 0.5) * PITCH + u * half)
	flatten = lambda u, s: (math.radians(u * half) * reach(s) / 1000, along(s))
	for k in range(RIBS):
		vertices, faces, flat = [], [], []
		def corner(u, s, seen={}):
			vertices.append(spot(u, s, k))
			return len(vertices) - 1, flatten(u, s)
		grid = [[corner(u, s) for u in columns] for s in rows]
		for i in range(len(rows) - 1):
			for j in range(len(columns) - 1):
				q = [grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]]
				faces.append([a for a, _ in q])
				flat.append([b for _, b in q])
		for h, (a, b) in enumerate(zip(cuts, cuts[1:])):
			edge = [(u, a) for u in columns] + [(1, a + (b - a) * t) for t in (0.33, 0.67)] + [(u, b) for u in columns[::-1]] + [(-1, b + (a - b) * t) for t in (0.33, 0.67)]
			if h == 0:
				first_row = grid[-1]
			outside = [corner(u, s) for u, s in edge]
			wide = math.radians(half) * reach(holes[h])
			inside = []
			for u, s in edge:
				d = np.array([u * wide, s - holes[h]])
				d *= hole / np.linalg.norm(d)
				inside.append(corner(d[0] / wide, holes[h] + d[1]))
			m = len(edge)
			for j in range(m):
				q = [outside[j], inside[j], inside[(j + 1) % m], outside[(j + 1) % m]]
				faces.append([a_ for a_, _ in q])
				flat.append([b_ for _, b_ in q])
		part.add(vertices, faces, "tab", flat, "tab", k)
		# the webbing at the rib, and the tabs' edges turned down to it
		low = lambda s: reach(s) - (6 if s < first + 5.5 else 11)
		stations = [first, first + 5, first + 6, first + 30, spec["strap"][0], spec["strap"][1], 372, 404, last - 4]
		bands = ["tab", "tab", "strap", "webbing", "strap", "webbing", "webbing", "webbing"]   # the hem over the rib's tip, the clip, the strap
		side = PITCH / 2 - half
		vertices, faces, flat, paint = [], [], [], []
		for s in stations:
			for u in (-1, 0, 1):
				vertices.append(place(s, low(s), k * PITCH + u * side))
		for i in range(len(stations) - 1):
			for j in range(2):
				faces.append([i * 3 + j, (i + 1) * 3 + j, (i + 1) * 3 + j + 1, i * 3 + j + 1])
				flat.append([(math.radians((c - 1) * side) * low(stations[r]) / 1000, along(stations[r])) for r, c in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))])
				paint.append(bands[i])
		part.add(vertices, faces, paint, flat, "webbing", k)
		for name, u, turn in (("wall.right", -1, 1), ("wall.left", 1, -1)):
			levels = rows + cuts[1:]
			roll = (k + 0.5) * PITCH + u * half
			top = place(np.array(levels), np.array([reach(s) - 5 for s in levels]), roll)
			foot = place(np.array(levels), np.array([low(s) for s in levels]), roll + u * 0.15)
			n = len(levels)
			faces = [[i, n + i, n + i + 1, i + 1][::turn] for i in range(n - 1)]
			flat = [[(0, along(levels[i])), (0.006, along(levels[i])), (0.006, along(levels[i + 1])), (0, along(levels[i + 1]))][::turn] for i in range(n - 1)]
			part.add(np.concatenate([top, foot]), faces, "tab", flat, name, k)


def stem(part):
	# The ball the drogue swivels on, the stem, its red ring and the clamp on the hose's end:
	# millimetres ahead of the swivel along the hose
	ball, red = SPEC["stem"]["ball"], SPEC["stem"]["red"]
	cap = [(SWIVEL - ball * math.cos(a), max(0.5, ball * math.sin(a))) for a in np.radians(np.linspace(0, 57, 12))]
	revolve(part, "ball", cap, "dark")
	points = [(88, 40), (96, 47)] + [tuple(p) for p in SPEC["stem"]["profile"]] + [(278, 44)]
	profile = [(SWIVEL - d, r) for d, r in points][::-1]
	finishes = []
	for a, b in zip(points, points[1:]):
		middle = (a[0] + b[0]) / 2
		finishes.append("red" if red[0] <= middle <= red[1] else "bright" if middle > red[1] or 97 <= middle < 106 else "dark" if middle < 112 else "stem")
	revolve(part, "stem", profile, finishes[::-1], end=(True, True))


def guard(part):
	spec, hose = SPEC["guard"], SPEC["hose"]
	length, turns, close, wire = spec["length"], spec["turns"], spec["close"], spec["wire"]
	r = spec["radius"] - wire
	steps = 16
	tight = close * wire * 2.3
	for t in range(turns):
		u = np.arange(steps + 1) / steps + t
		x = np.where(u < close, u / close * tight, tight + (u - close) / (turns - close) * (length - tight))
		# right-handed: seen from the right the near side runs down going forward
		tube(part, "coil", place(START - x, r, u * 360), wire, "wire", 6, copy=t)
	far = length + spec["collar_length"]
	big = spec["collar_radius"]
	collar = [(far, hose["radius"] + 0.5), (far - 6, hose["radius"] + 5), (far - 34, big - 9), (far - 48, big), (length + 24, big), (length + 8, big - 7), (length - 2, big - 17), (length - 3, hose["radius"] + 0.5)]
	revolve(part, "collar", [(START - x, r_) for x, r_ in collar], ["dark", "dark", "bright", "bright", "bright", "bright", "bright"], sides=40)
	for k, (a, b) in enumerate(((far, far / 2), (far / 2, -2))):   # two lengths, or the longest island sets the whole atlas's scale
		revolve(part, f"hose.{k}", [(START - x, hose["radius"]) for x in np.linspace(a, b, 6)], "hose", sides=40, quarters=2)


# The coupling's name in strokes, each letter in a box one wide and one tall:
# (its strokes, where it starts and ends round the ring in degrees)
LETTERS = [
	([[(0, 0), (0, 1), (0.5, 0.3), (1, 1), (1, 0)]], 0, 21),
	([[(0, 0), (0.5, 1), (1, 0)], [(0.2, 0.33), (0.8, 0.33)]], 25.5, 42.5),
	([[(0, 0.45), (1, 0.45)]], 50, 55),
	([[(0.72, 0), (0.72, 1), (0, 0.33), (1, 0.33)]], 62, 74),
]


def lettering(station, roll, radius):
	# How much of each texel the coupling's name covers: tops forward, reading
	# toward the greater roll, three times round
	foot, height, stroke = -211.0, 49.0, 5.5
	out = np.full(station.shape, 1e9)
	round_ = roll % 120
	for strokes, first, last in LETTERS:
		wide = math.radians(last - first) * radius
		x, y = np.radians(round_ - first) * radius, foot - station
		for line in strokes:
			for (ax, ay), (bx, by) in zip(line, line[1:]):
				a = np.stack([ax * wide, np.full_like(wide, ay * height)], -1)
				d = np.stack([(bx - ax) * wide, np.full_like(wide, (by - ay) * height)], -1)
				p = np.stack([x, y], -1) - a
				t = np.clip((p * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-9), 0, 1)
				out = np.minimum(out, np.linalg.norm(p - t[..., None] * d, axis=-1))
	return np.clip((stroke / 2 - out) / 0.8 + 0.5, 0, 1)


def paint(where, finish, names):
	# The atlas's colour, linear, and its roughness and metalness: each finish,
	# its marks and light wear. What the sky leaves dark is the surface map's
	import atlas
	covered = finish >= 0
	colour, surface = np.zeros(where.shape), np.zeros((*finish.shape, 2))
	p = where[covered]
	which = finish[covered]
	c, s = (np.array([table[n] for n in names], float)[which] for table in (COLOURS, SURFACE))
	station = START - p[:, 0] * 1000
	roll = np.degrees(np.arctan2(-p[:, 1], p[:, 2])) % 360
	radius = np.hypot(p[:, 1], p[:, 2]) * 1000
	of = lambda *n: np.isin(which, [names.index(k) for k in n if k in names])
	blot, fine, grit = atlas.noise(p, 0.045, 1), atlas.noise(p, 0.012, 2), atlas.noise(p, 0.0035, 3)
	streak = atlas.noise(p * [0.12, 1, 1], 0.010, 4)   # drawn out along the airflow
	step = lambda x, a, b: np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))
	mix = lambda c, m, to, share: np.where((m & (share > 0))[:, None], c + (np.asarray(to) - c) * share[:, None], c)
	c = c * (1 + 0.05 * (blot - 0.5) + 0.05 * (grit - 0.5))[:, None]
	# the white body: faint streaks along the airflow, small specks, a grey edge at the joint
	white = of("white")
	fore = RINGS["body_fore"][0]
	c = mix(c, white, (0.30, 0.29, 0.26), 0.10 * step(streak, 0.5, 0.8) + 0.35 * step(streak * 0.5 + grit * 0.5, 0.63, 0.72) + 0.2 * step(-station, -fore - 14, -fore))
	# the forward ring: white by the joint, then cream worn through to its yellow-green primer
	cream = of("cream")
	c = mix(c, cream, (0.66, 0.66, 0.61), step(station, -243, -233))
	c = mix(c, cream, (0.40, 0.42, 0.13), 0.75 * step(blot * 0.6 + fine * 0.4, 0.48, 0.62) * (1 - step(station, -243, -233)))
	c = mix(c, cream, (0.12, 0.12, 0.10), 0.5 * step(fine, 0.66, 0.78))
	c = mix(c, cream, (0.03, 0.03, 0.03), 0.9 * lettering(station, roll, radius) * (1 - 0.6 * step(grit * fine, 0.42, 0.6)))
	# the collar: a slot for each rib
	off = np.abs((roll + PITCH / 2) % PITCH - PITCH / 2) * math.pi / 180 * radius
	c = mix(c, of("collar"), (0.008, 0.008, 0.008), np.clip((3.2 - off) / 0.8 + 0.5, 0, 1) * (station > 8))
	c = mix(c, of("collar"), (0.33, 0.33, 0.33), 0.35 * step(fine, 0.6, 0.85))
	# the canopy: the tabs' hem stitched, their aft ends greyed
	tab = of("tab")
	c = mix(c, tab, (0.40, 0.39, 0.34), 0.22 * step(station, 380, 442) + 0.18 * step(blot, 0.55, 0.8))
	c = mix(c, tab, (0.30, 0.30, 0.27), 0.45 * (np.abs(station - 312) < 0.9))
	# the stem and the clamp: their joints
	d = SWIVEL - station
	for at in (145, 238):
		c = mix(c, of("stem", "bright"), (0.02, 0.02, 0.02), 0.7 * np.clip((1.0 - np.abs(d - at)) / 0.8 + 0.5, 0, 1))
	c = mix(c, of("wire"), (0.10, 0.08, 0.05), 0.45 * step(fine, 0.45, 0.7))
	c = mix(c, of("bright"), (0.22, 0.22, 0.21), 0.25 * step(grit, 0.5, 0.75))
	# the hose's red stripe
	stripe = SPEC["hose"]["stripe"]
	c = mix(c, of("hose"), COLOURS["stripe"], np.clip((stripe["width"] / 2 - np.abs((roll - stripe["roll"] + 180) % 360 - 180) * math.pi / 180 * radius) / 0.8 + 0.5, 0, 1))
	# the shine: patches and grain; the collar's slots, the wire's grime and the bright metal's stains dull and no longer bare
	dull = np.select([of("collar"), of("wire"), of("bright")], [np.clip((3.2 - off) / 0.8 + 0.5, 0, 1) * (station > 8), 0.6 * step(fine, 0.45, 0.7), 0.4 * step(grit, 0.5, 0.75)], 0.0)
	s = s + ([0.85, 0] - s) * dull[:, None]
	s[:, 0] += 0.10 * (blot - 0.5) + 0.06 * (grit - 0.5)
	colour[covered], surface[covered] = c, np.clip(s, 0, 1)
	return colour, surface


def cleaned(parts):
	# As few faces as look the same, and none that nobody can see with the basket swung any way on its stem: (the parts, each corner's normal). The
	# net and the canopy are drawn from both sides and hide nothing: they stay
	import thin
	import unseen
	made = thin.thinned(parts, still=["boot", "drogue"], within=0.0002)   # metres. The boot bends with the hose, and needs its rings; the basket comes up beside the pilot's own window, and in 0.2 mm fewer faces its straps let the ribs through, to save one in a hundred
	normals = {n: way for n, (_, way) in made.items()}
	parts = {n: part for n, (part, _) in made.items()}
	swings, at = [[-1.0, -1.0], [1.0, 1.0]], (SWIVEL, 0, 0)
	rig = {"tilt": ({"motion": "rotate", "axis": [0.0, 0.0, 1.0], "drive": "tilt", "keys": swings}, at, None), "drogue": ({"motion": "rotate", "axis": [0.0, 1.0, 0.0], "drive": "turn", "keys": swings}, at, "tilt")}
	poses = [(way, True) for way in ({}, {"tilt": 0.35, "turn": 0.35}, {"tilt": -0.35, "turn": -0.35}, {"tilt": 0.35, "turn": -0.35}, {"tilt": -0.35, "turn": 0.35})]
	for name, keep in unseen.kept(parts, rig, lambda p: place(*p), ["boot"], poses=poses, clear=[k for k, v in MATERIAL.items() if v != "drogue"]).items():
		parts[name], normals[name] = unseen.left(parts[name], keep, normals[name])
	return parts, normals


def main():
	flags = {f: f in ARGS for f in ("--draft", "--clean", "--whole")}
	for f in flags:
		while f in ARGS:
			ARGS.remove(f)
	draft = flags["--draft"]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	parts = {"drogue": Part(), "stem": Part(), "boot": Part()}
	coupling(parts["drogue"])
	ribs(parts["drogue"])
	net(parts["drogue"])
	canopy(parts["drogue"])
	stem(parts["stem"])
	guard(parts["boot"])
	import atlas
	normals = {}
	if flags["--clean"] or not (draft or flags["--whole"]):
		parts, normals = cleaned(parts)
	atlas.export(parts, {"drogue": place(SWIVEL, 0, 0)}, COLOURS, MATERIAL, ARGS[0], draft, paint, normals=normals)
	hose = SPEC["hose"]
	guard_ = SPEC["guard"]
	document = {
		"joints": {},
		"points": {
			"coupling": {"mouth": exported(SPEC["mouth"]), "seat": exported(SPEC["seat"]), "radius": round(FACTS["coupling"]["mouth"]["value"] * INCH / 2000, 5)},
			"basket": {"rim": exported(RINGS["rim_aft"][0]), "radius": round(RINGS["rim_aft"][1] / 1000, 5), "widest": round(max(r for _, r in SPEC["rib_outer"] + SPEC["canopy"]["outer"]) / 1000, 5)},
			"swivel": exported(SWIVEL),
		},
		"boot": {"length": round((guard_["length"] + guard_["collar_length"]) / 1000, 5), "radius": round(guard_["radius"] / 1000, 5)},
		"hose": {"radius": round(hose["radius"] / 1000, 5), "bands": {"first": round(hose["first"] / 1000, 5), "length": round(hose["band"] / 1000, 5), "pitch": round(hose["pitch"] / 1000, 5)},
			"stripe": {"width": round(hose["stripe"]["width"] / 1000, 5), "roll": hose["stripe"]["roll"]}},
		**measured("drogue.json"),
	}
	Path(ARGS[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
