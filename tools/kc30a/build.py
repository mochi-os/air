# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the KC-30A (claude/plans/air-kc30a.md, Contract) from nothing on each
# run: the fuselage with its fairing, the wings with their flap track fairings
# and winglets, the tail, the engines, the refuelling pods and the boom. The
# shapes are airframe.py's; this lays them out as meshes, joints and a points
# file.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft [--clean]] [--whole] [--cache DIR]
# --draft: flat colours on every face there is; with --clean, on the fewer that are left (thin.py, unseen.py); --whole: painted, on every face there is
import contextlib, json, math, sys, tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.geometry import delaunay_2d_cdt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # tools/cache.py
sys.path.insert(0, str(HERE))
import airframe as shape  # noqa: E402
import bays  # noqa: E402
import boom  # noqa: E402
import cache  # noqa: E402
import cuts  # noqa: E402
import gear  # noqa: E402
import paint as painted  # noqa: E402
import sheets  # noqa: E402
import slivers  # noqa: E402
import reverser  # noqa: E402
import surfaces  # noqa: E402
import tail  # noqa: E402
import thin  # noqa: E402
import torn  # noqa: E402
import unseen  # noqa: E402
from boom import rod  # noqa: E402
from mesh import Part, cap, loft, measured  # noqa: E402

def zero(f, a, b):
	# The root of f between a and b, by halving
	up = f(b) > 0
	for _ in range(60):
		c = (a + b) / 2
		a, b = (a, c) if (f(c) > 0) == up else (c, b)
	return (a + b) / 2


ARGS = sys.argv[sys.argv.index("--") + 1 :]
FACTS = json.loads((HERE / "facts.json").read_text())
metres = shape.metres
TURN = 2 * math.pi
COLUMNS = 120
# Linear base colours by finish, before the paint's own
COLOURS = {
	"skin": (0.30, 0.32, 0.34), "glass": (0.012, 0.014, 0.016), "radome": (0.27, 0.29, 0.31), "lip": (0.52, 0.52, 0.53), "bare": (0.40, 0.37, 0.34), "duct": (0.22, 0.23, 0.24), "lining": (0.018, 0.018, 0.019), "rub": (0.34, 0.08, 0.025),
	"dark": (0.012, 0.012, 0.013), "nozzle": (0.20, 0.18, 0.16), "blade": (0.10, 0.10, 0.11), "spinner": (0.05, 0.05, 0.055),
	"boom": (0.28, 0.30, 0.32), "strake": (0.28, 0.30, 0.32), "pole": (0.42, 0.42, 0.40), "steel": (0.30, 0.29, 0.27), "seal": (0.20, 0.06, 0.02), "rudder": (0.015, 0.015, 0.017), "aerial": (0.10, 0.11, 0.12), "tunnel": (0.06, 0.055, 0.05), "dome": (0.72, 0.70, 0.65),
	"lamp": (0.55, 0.55, 0.55), "hub": (0.45, 0.45, 0.42), "propeller": (0.42, 0.33, 0.16),
	"lens": (0.02, 0.02, 0.03), "white": (0.60, 0.60, 0.58), "amber": (0.55, 0.16, 0.01), "primer": (0.32, 0.09, 0.02), "clear": (0.75, 0.80, 0.82), "strip": (0.03, 0.033, 0.036),
	"strap": (0.55, 0.54, 0.50), "fold": (0.075, 0.08, 0.05),
	"leg": (0.42, 0.43, 0.44), "chrome": (0.62, 0.62, 0.62), "tyre": (0.022, 0.022, 0.023), "rim": (0.62, 0.62, 0.60), "cap": (0.50, 0.40, 0.20), "brake": (0.55, 0.55, 0.53), "hose": (0.03, 0.07, 0.16), "link": (0.05, 0.05, 0.055), "door": (0.46, 0.47, 0.46), "well": (0.50, 0.51, 0.49), "cove": (0.40, 0.39, 0.34), "seal_black": (0.02, 0.02, 0.021), "torn": (0.05, 0.05, 0.05),
}
# The sheets the model wears, each a material: texels across its colour and its surface map
SHEETS = {"paint": 4096, "wings": 4096, "pods": 4096, "gear": 2048}
# The finishes without one: the flight deck's windows, dark and glossy, and the cameras' clear domes, which the engine draws as glass
PLAIN = {"glass": "window_glass", "clear": "glass"}
AIRFRAME = {"tip", "nose", "body", "fin", "tailplane_left", "tailplane_right", "apron_left", "apron_right", "bead_left", "fillet", "housing", "latch"}
TEXEL = {"paint": 10.2, "wings": 9.0, "pods": 3.3, "gear": 4.7}   # about how wide a texel of each is, mm, so that what goes on another than its kind's keeps its paint as fine
# A finish's share of its sheet's density, where it is under the skin's
COARSE = {"dark": 0.35, "tunnel": 0.5, "duct": 0.4, "lining": 0.6, "rub": 0.6, "nozzle": 0.6, "blade": 0.5, "spinner": 0.8, "rudder": 0.6, "strake": 1.5, "torn": 0.3}


ENGINES = ("lip", "lining", "rub")


def share(island, finish):
	# How dense a face's paint is, of its kind's sheet's own (kin)
	if finish == "lip" and island.startswith(("cowl_", "core_")):
		return 0.6
	if finish in bays.FINISHES or island.startswith(("well_", "door_")):   # the gear's own sheet: its bays and the backs of its doors seen less closely
		if island.startswith("well_recess"):
			return 0.4
		if island.startswith((*surfaces.WELLS, *tail.WELLS, "well_sleeve", "well_reverser")):   # and long: what the wing's surfaces uncover
			return 0.22
		return 0.3 if island.startswith(("well_belly", "door_belly", "well_nose")) else 0.45 if island.startswith(("well_", "door_")) else 1.0
	return COARSE.get(finish, 0.7 if island.startswith("track_") else 1.0)


def rolls(count=COLUMNS):
	return np.arange(count) * TURN / count


def stations():
	# The fuselage's rings: closer where the skin turns
	nose = 800 * np.linspace(0.025, 1, 20) ** 2
	fore = np.append(np.arange(4400, 16200, 400.0), 16100.0)
	front = np.arange(16240, 18600, 130.0)
	middle = np.arange(18900, 32600, 380.0)
	aft = np.arange(32700, 36000, 190.0)
	tail = np.append(np.arange(36300, 57200, 420.0), [56990, 57180, shape.END])
	return nose, np.unique(np.concatenate([fore, front, middle, aft, tail]))


# The flight deck's panes, port side, their glass's corners in order (s, y, z):
# the windscreen's and the aft one's from the photos' solve and the CAD, its
# bend and the whole of side_front cast from dvids8429072, all checked over it
# and dvids8500955. Each pane is flat, the skin faired onto it from REACH off and
# from the radome's JOINT
REACH, JOINT = 640.0, 1310.0
PANES = {
	"windscreen": [(1313, 45, 736), (1819, 871, 789), (2173, 785, 1207), (1774, 45, 1214)],
	"side_front": [(2011, 966, 774), (2368, 1173, 703), (2575, 1276, 693), (2573, 946, 1263), (2400, 864, 1266), (2226, 824, 1194), (1997, 872, 926)],
	"side_aft": [(2673, 1326, 693), (3266, 1562, 694), (3300, 1400, 1042), (3070, 1155, 1272), (2670, 985, 1271)],
}


def on_skin(point):
	# A point near the skin as (station, roll) there
	s, y, z = point
	a = np.linspace(0, math.pi, 2881)
	q = shape.fuselage(np.full(a.shape, float(s)), a)
	return float(s), float(a[np.argmin(np.hypot(q[:, 1] - y, q[:, 2] - z))])


def rounded(corners, inset, radius, steps=4):
	# A convex outline drawn in by inset, its corners rounded
	p = np.array(corners, float)
	n = len(p)
	turn = np.sign(sum(np.cross(p[(i + 1) % n] - p[i], p[(i + 2) % n] - p[(i + 1) % n]) for i in range(n)))
	lines = []
	for i in range(n):
		d = p[(i + 1) % n] - p[i]
		d /= np.linalg.norm(d)
		lines.append((p[i] + turn * inset * np.array([-d[1], d[0]]), d))
	corner = []
	for i in range(n):
		(a, u), (b, v) = lines[i - 1], lines[i]
		t = np.linalg.solve(np.stack([u, -v], -1), b - a)
		corner.append(a + u * t[0])
	out = []
	for i in range(n):
		c, u, v = corner[i], lines[i - 1][1], lines[i][1]
		for k in range(steps + 1):
			t = k / steps
			out.append((1 - t) ** 2 * (c - u * radius) + 2 * t * (1 - t) * c + t * t * (c + v * radius))
	return np.array(out)


def pane(corners):
	# A pane's flat outline (N, 3) inside its seal, its corners rounded, with points every few centimetres
	p = np.array(corners, float)
	middle = p.mean(0)
	_, _, axes = np.linalg.svd(p - middle)
	line = rounded((p - middle) @ axes[:2].T, 3, 32)
	out = []
	for a, b in zip(line, np.roll(line, -1, 0)):
		count = max(1, int(np.linalg.norm(b - a) // 70))
		out += [a + (b - a) * t / count for t in range(count)]
	return middle + np.array(out) @ axes[:2], axes[2]


def nose(part, rings):
	# The skin round the flight deck, its panes cut in: rings of points and the
	# panes' outlines triangulated together on the skin laid flat (station,
	# roll times a metre and a half)
	scale = 1500.0
	a = np.append(rolls(), TURN) - math.pi   # cut along the keel
	points = [(s, r * scale) for s in rings for r in a]
	m = len(a)
	edges = [(i * m + j, i * m + j + 1) for i in (0, len(rings) - 1) for j in range(m - 1)]
	edges += [(i * m + j, (i + 1) * m + j) for i in range(len(rings) - 1) for j in (0, m - 1)]
	points += [(s, r * scale) for s in rings[1:-1] for r in (a[:-1] + a[1:]) / 2 if abs(r) < 2.4]   # finer round the panes
	outlines, laid, moved, flats = [], [], [], []
	for corners in PANES.values():
		line, normal = pane(corners)
		at = np.array([on_skin(q) for q in line])
		for side in (1, -1):
			outlines.append(at * [1, side * scale])
			laid.append(line * [1, side, 1])
			moved.append(laid[-1] - shape.fuselage(at[:, 0], side * at[:, 1]))
			flats.append((line[0] * [1, side, 1], normal * [1, side, 1]))
	p = np.array(points)

	def nearest(q, line, values):
		# Points' distance from an outline, and its values at the nearest place
		best, out = np.full(len(q), np.inf), np.zeros((len(q), 3))
		for k in range(len(line)):
			b, c = line[k], line[(k + 1) % len(line)]
			d = c - b
			t = np.clip(((q - b) @ d) / max(d @ d, 1e-9), 0, 1)
			far = np.linalg.norm(q - b - t[:, None] * d, axis=1)
			nearer = far < best
			best = np.where(nearer, far, best)
			out = np.where(nearer[:, None], values[k] + t[:, None] * (values[(k + 1) % len(line)] - values[k]), out)
		return best, out

	# no grid point close beside a pane's edge
	keep = np.min([nearest(p, line, off)[0] for line, off in zip(outlines, moved)], 0) > 16
	index = np.cumsum(keep) - 1
	edges = [(int(index[i]), int(index[j])) for i, j in edges if keep[i] and keep[j]]
	points = p[keep].tolist()
	for line in outlines:
		base = len(points)
		points += line.tolist()
		edges += [(base + i, base + (i + 1) % len(line)) for i in range(len(line))]
	vertices, _, faces, *_ = delaunay_2d_cdt([Vector(q) for q in points], edges, [], 0, 1e-6)
	v = np.array([tuple(q) for q in vertices])
	skin = shape.fuselage(v[:, 0], v[:, 1] / scale)
	width = np.array([shape.HALF(s) for s in v[:, 0]]) / scale
	# round the panes the skin is the thin plate that bends least from their
	# outlines to the radome's joint, the crown and the measured skin REACH away
	far = np.min([nearest(v, line, off)[0] for line, off in zip(outlines, moved)], 0)
	ahead = v[:, 0] < JOINT - 60
	crown = np.abs(v[:, 1]) < 1
	held = np.flatnonzero(((far > REACH) & (far < REACH + 260)) | (ahead & (far < REACH + 260) & (v[:, 0] > JOINT - 330)) | (crown & (far > 20)))
	tied = np.vstack([*outlines, v[held]]) / 1000
	known = np.vstack([*laid, skin[held]])

	def bent(a, b):
		r = ((a[:, None] - b[None]) ** 2).sum(-1)
		return r * np.log(np.maximum(r, 1e-12))

	flat_ = lambda q: np.concatenate([np.ones((len(q), 1)), q], 1)
	n = len(tied)
	system = np.zeros((n + 3, n + 3))
	system[:n, :n] = bent(tied, tied) + 1e-6 * np.eye(n)
	system[:n, n:], system[n:, :n] = flat_(tied), flat_(tied).T
	solved = np.linalg.solve(system, np.vstack([known, np.zeros((3, 3))]))
	near = (far <= REACH + 100) & (v[:, 0] > JOINT - 200)
	plate = bent(v[near] / 1000, tied) @ solved[:n] + flat_(v[near] / 1000) @ solved[n:]
	share = (1 - shape.ease(far[near], REACH, REACH + 100)) * shape.ease(v[near, 0], JOINT - 200, JOINT - 60)
	skin[near] += (plate - skin[near]) * share[:, None]
	skin[:, 0] = v[:, 0]

	def within(q, line):
		x, y = q
		inside = False
		for (x1, y1), (x2, y2) in zip(line, np.roll(line, -1, 0)):
			if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
				inside = not inside
		return inside

	inside = np.array([[within(q, line) for q in v] for line in outlines])
	for hit, (at, normal) in zip(inside, flats):   # the glass itself is flat
		out = np.stack([np.zeros(len(v)), np.sin(v[:, 1] / scale), np.cos(v[:, 1] / scale)], -1)
		skin = np.where(hit[:, None], skin + out * (((at - skin) @ normal) / (out @ normal))[:, None], skin)
	for line, places in zip(outlines, laid):
		for q, place in zip(line, places):
			skin[np.argmin(((v - q) ** 2).sum(1))] = place
	skin = metres(skin)
	out, finish, flat, island = [], [], [], []
	for face in faces:
		middle = v[list(face)].mean(0)
		face = list(face)
		x = skin[face]
		normal = np.cross(x[1] - x[0], x[2] - x[0])
		centre = metres(np.array([middle[0], 0, 300.0]))
		if np.dot(normal, x.mean(0) - centre) < 0:
			face = face[::-1]
		out.append(face)
		finish.append("glass" if any(within(middle, line) for line in outlines) else "skin")
		quarter = min(int((middle[1] / scale + math.pi) / TURN * 4), 3)
		roll = (quarter + 0.5) * TURN / 4 - math.pi
		flat.append([((v[k, 1] / scale - roll) * width[k] * scale / 1000, v[k, 0] / 1000) for k in face])
		island.append(f"nose.{quarter}")
	part.add(skin, out, finish, flat, island)


def fuselage(part):
	fore, rest = stations()
	a = rolls() - math.pi
	deck = np.arange(800, 4401, 60.0)
	tip = metres(np.array([shape.fuselage(np.full(a.shape, s), a) for s in fore]))
	loft(part, "tip", tip, "skin", closed=True, round_=2)
	cap(part, "tip.end", tip[0], "skin", tip[1].mean(0), smooth=True, middle=metres([0, 0, -308]))
	nose(part, deck)
	body = metres(np.array([shape.fuselage(np.full(a.shape, s), a) for s in rest]))
	loft(part, "body", body, "skin", closed=True, along=4, round_=4)
	exhaust(part, a)


def exhaust(part, a):
	# The tail cone's metal end: a band rolling over into a face leaning
	# forward at its top, the exhaust's hole in it and two lamps beneath
	spec = {k: v["value"] for k, v in FACTS["layout"]["exhaust"].items()}
	face, hole = spec["face"], spec["hole"]
	lean = lambda z: face["at"] - face["lean"] * (z - face["height"])
	base = shape.fuselage(np.full(a.shape, shape.END), a)
	top, low, half = float(shape.CROWN(shape.END)), float(shape.KEEL(shape.END)), float(shape.HALF(shape.END))
	c, d = np.cos(a), np.sin(a)
	z = (face["crown"] + face["keel"]) / 2 + (face["crown"] - face["keel"]) / 2 * np.sign(c) * np.abs(c) ** np.where(c > 0, 1.0, 0.8)
	end = np.stack([lean(z), face["half"] * np.sign(d) * np.abs(d) ** np.where(c > 0, 1.0, 0.8), z], -1)
	middle = np.array([0, 0, hole["height"]])
	out = (end - middle) * [0, 1, 1]
	out /= np.linalg.norm(out, axis=1)[:, None]
	roll = face["round"][1] + (face["round"][0] - face["round"][1]) * shape.ease(c, 0.2, 0.9)
	rings = [base]
	for e in (90, 66, 45, 28, 15, 6, 0):
		q = base + (end - base) * np.clip((end[:, 0] - e - shape.END) / (end[:, 0] - shape.END), 0.05, 1)[:, None]
		q = q - out * (roll * (1 - math.sqrt(1 - (1 - e / 90) ** 2)))[:, None]
		q[:, 0] = np.maximum(lean(q[:, 2]) - e, shape.END + 8 + (90 - e) * 0.05)
		rings.append(q)
	loft(part, "exhaust.band", metres(np.array(rings)), "lip", closed=True, round_=2)
	turn = np.arctan2(out[:, 1], out[:, 2])
	rim = np.stack([np.zeros(a.shape), hole["radius"] * np.sin(turn), hole["height"] + hole["radius"] * np.cos(turn)], -1)
	rim[:, 0] = lean(rim[:, 2])
	loft(part, "exhaust.face", metres(np.array([rings[-1], (rings[-1] + rim) / 2, rim])), "lip", closed=True, facing=[-1, 0, 0])
	tube = [rim + [-t, 0, 0] for t in (0, 40, 160, 700)]
	loft(part, "exhaust.bore", metres(np.array(tube)), lambda i, j: "nozzle" if i == 0 else "dark", closed=True, inward=True)
	cap(part, "exhaust.back", metres(tube[-1]), "dark", metres(tube[-1]).mean(0) + [1, 0, 0])
	lamp = spec["lamp"]
	for side in (1, -1):   # the slot's two lamps, then the slot itself round them
		b = rolls(16)
		ring = np.stack([np.zeros(16), side * (lamp["half"] - lamp["tall"]) + lamp["tall"] * 0.72 * np.sin(b), lamp["height"] + lamp["tall"] * 0.72 * np.cos(b)], -1)
		ring[:, 0] = lean(ring[:, 2]) + 7
		cap(part, "exhaust.lamp", metres(ring), "lamp", metres(ring).mean(0) + [1, 0, 0], copy=int(side < 0))
	b = np.linspace(0, math.pi, 9)
	slot = np.concatenate([np.stack([side * ((lamp["half"] - lamp["tall"]) + lamp["tall"] * np.sin(b)), side * lamp["tall"] * np.cos(b)], -1) for side in (1, -1)])
	ring = np.stack([lean(lamp["height"] + slot[:, 1]) + 4, slot[:, 0], lamp["height"] + slot[:, 1]], -1)
	cap(part, "exhaust.slot", metres(ring), "dark", metres(ring).mean(0) + [1, 0, 0])
	# the air outlet on the crown behind the fin: a pointed ridge, straight in
	# front and hollow behind its peak, with louvres in its sides
	vent = spec["outlet"]
	(fore, aft), peak = vent["at"], vent["peak"]
	climb = shape.curved([(0, 0), (0.8, 0.86), (1, 1)])
	fall = shape.curved([(0, 1), (0.2, 0.85), (0.42, 0.4), (0.7, 0.1), (1, 0)])
	def outlet(s, e):
		up = float(climb((s - fore) / (peak - fore))) if s < peak else float(fall((s - peak) / (aft - peak)))
		w = vent["half"] * (0.12 + 0.88 * float(shape.ease(s, fore - 60, peak - 120))) * (1 - 0.3 * float(shape.ease(s, peak, aft)))
		return np.array([s, w * e, crest(s, w * e, 1) - 6 + (vent["proud"] + 6) * up * (1 - abs(e) ** 1.35)])
	turns = np.linspace(-1, 1, 21)
	rows = [[outlet(s, e) for e in turns] for s in np.concatenate([np.linspace(fore, peak - 40, 10), np.linspace(peak - 20, aft, 14)])]
	loft(part, "outlet", metres(np.array(rows)), "skin", inside=metres([(fore + aft) / 2, 0, 1500]))
	louvre = vent["louvres"]
	for side in (1, -1):
		k = 0
		for low in louvre["rows"]:
			for s in louvre["along"]:
				# where the ridge's side stands this share of its height there
				e = side * (1 - low) ** (1 / 1.35)
				a, b = outlet(s, e), outlet(s, e * 0.94)
				way = (b - a) / np.linalg.norm(b - a)
				out = np.array([0, way[2], -way[1]])
				out = out * np.sign(out[1] * side)
				q = [a + out * 2 + way * h * louvre["tall"] / 2 + np.array([l * louvre["long"] / 2, 0, 0]) for l, h in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
				cap(part, f"outlet.louvre.{side}", metres(np.array(q)), "dark", metres(np.mean(q, 0) - out * 50), copy=k)
				k += 1


def chordwise(count):
	# Shares of the chord round a section from the trailing edge over the top
	# to the leading edge and back beneath: (share, side)
	x = (1 - np.cos(np.linspace(0, math.pi, count))) / 2
	return np.concatenate([x[::-1], x[1:-1]]), np.concatenate([np.ones(count), -np.ones(count - 2)])


def surface(part, name, rings, finish, port, along, tip=True):
	# A flying surface's rings from root to tip; the starboard one is the
	# port one's points mirrored
	p = np.array(rings, float)
	if not port:
		p[..., 1] *= -1
	loft(part, name, metres(p), finish, closed=True, along=along, round_=2)
	if tip:
		cap(part, f"{name}.tip", metres(p[-1]), finish, metres(p[-2]).mean(0))


def wing(parts, port):
	x, side = chordwise(27)
	side_name = "left" if port else "right"
	rings = [shape.wing(np.full(x.shape, y), x, side) for y in shape.SPANS]
	for t in (0.0, 0.12, 0.3, 0.55, 0.8, 0.94):
		rings.append(shape.winglet(np.full(x.shape, t), x, side))
	last = shape.winglet(np.full(x.shape, 1.0), x, side)
	middle = last.mean(0)
	rings.append(middle + (last - middle) * [0.985, 0.6, 0.985])
	surface(parts[f"wing_{side_name}"], f"wing_{side_name}", rings, "skin", port, 3)
	for number in shape.TRACKS:
		track(parts, number, port)
	actuators(parts, port)


def actuators(parts, port):
	# The boat-shaped fairings over the ailerons' actuators, each in two halves
	# with the hinge's gap between them: the fore one the wing's, the aft one
	# the aileron's
	spec, side = value("fittings", "aileron"), "left" if port else "right"
	hinge = shape.table(shape.LINES["aileron"][np.argsort(shape.LINES["aileron"][:, 1])][:, ::-1])
	a = np.linspace(-math.pi / 2, math.pi / 2, 11)
	for number, (y, deep) in enumerate(zip(spec["at"], spec["depth"])):
		for half, way, long in (("fore", -1, spec["ahead"]), ("aft", 1, spec["behind"])):
			rings = []
			for t in (1 - np.linspace(0, 1, 10)) ** 1.6:   # from the hinge to the point
				s = float(hinge(y)) + way * (spec["gap"] / 2 + (long - spec["gap"] / 2) * (1 - t))
				full = max(1 - (1 - t) ** 1.8, 0.012)
				out = y + spec["half"] * full * np.sin(a)
				rings.append(np.stack([np.full(a.shape, s), out, shape.under(out, s) + 8 - (deep + 8) * full * np.cos(a)], -1))
			p = np.array(rings) * [1, 1 if port else -1, 1]
			name = f"actuator_{number + 1}_{side}.{half}"
			part = parts[f"wing_{side}" if way < 0 else f"{surfaces.carrier(y)}_{side}"]
			loft(part, name, metres(p), "skin", inside=metres(p.mean((0, 1)) + [0, 0, 400]))
			cap(part, name + ".face", metres(p[0]), "dark", metres(p[-1]).mean(0))


def track(parts, number, port):
	# A flap track's fairing: a round-bottomed body from its own keel line up
	# into the wing, its sides spreading to meet the wing's trailing edge and
	# drawing in behind it to a narrow upright end. Its fore part is the wing's;
	# the aft one tilts down with the flaps, its front slid up inside the other
	side_name = "left" if port else "right"
	line, spec = shape.track(number), LAYOUT["tracks"]["value"]
	own, y = spec[str(number)], shape.TRACKS[number]
	keel = shape.table(line)
	first, last = line[0, 0], line[-1, 0]
	edge = float(shape.WING_AFT(y))
	lip = own["middle"] + own["half"]
	s = first + (last - first) * (0.5 - 0.5 * np.cos(np.linspace(0, math.pi, 30))) + 0.5
	s = np.unique(np.concatenate([s[s < last - 150], np.linspace(edge - 900, last - 150, 16), last - np.array([100.0, 50, 12, 0])]))
	joint, lap = surfaces.SPEC["tracks"][str(number)]["hinge"][0], 160.0
	s = np.sort(np.concatenate([s[np.abs(s - joint - lap / 2) > lap / 2 + 20], joint + lap * np.linspace(0, 1, 4), [edge - 60]]))

	def top(at, out):
		# the height its side reaches there: inside the wing, then falling to its end
		after = float(shape.WING_AFT(y + out))
		if at <= after:
			low, high = (float(shape.wing(y + out, min((at - float(shape.WING_FORE(y + out))) / (after - float(shape.WING_FORE(y + out))), 1), k)[2]) for k in (-1, 1))
			return min(low + 60, (low + high) / 2)
		return lip + (float(shape.AFT_HEIGHT(y + out)) - lip) * (1 - (at - after) / (last - after))

	a = np.linspace(-math.pi / 2, math.pi / 2, 13)

	def ring(station, inset=0.0, hollow=None):
		# its outline at a station, drawn in by `inset`; hollow: how far it is open above between its sides, 1 at the most
		w = float(shape.girth(station, first, last))
		c = w + (own["top"] - w) * float(shape.ease(station, edge - 900, edge)) if station < edge else own["top"] + (spec["end"] - own["top"]) * (station - edge) / (last - edge)
		w, c = max(w - inset, 4), max(c - inset, 4)
		sides = [top(station, g * c) for g in (-1, 1)]
		bottom = min(float(keel(station)) + inset, min(sides) - 40)
		round_ = min(w, (min(sides) - bottom) / 2)
		close = 12 if station > last - 1 else 0   # its end's edges, rounded over
		w, c = w - close, c - close
		q = [(station, y + w * math.sin(b), bottom + close + (round_ - close) * (1 - math.cos(b))) for b in a]
		wall = lambda g, thin, rise: [(station, y + g * (w + (c - w) * t * t - thin), bottom + round_ + (sides[(g + 1) // 2] - close - bottom - round_) * t) for t in rise]
		rise = np.array([0.25, 0.5, 0.75, 1.0])
		out = [*wall(-1, 0, rise[::-1]), *q, *wall(1, 0, rise)]
		if hollow is not None:
			down = 1 - np.array([0, 0.2, 0.4]) * hollow
			out += [*wall(1, min(10, c / 3), down), *wall(-1, min(10, c / 3), down[::-1])]
		p = np.array(out, float)
		return p if port else p * [1, -1, 1]

	name = f"track_{number}_{side_name}"
	part = parts[f"wing_{side_name}"]   # the fore part, open behind for the aft one's front
	rings = metres(np.array([ring(v) for v in s if v <= joint]))
	loft(part, name, rings, "skin", closed=True)
	cap(part, name + ".fore", rings[0], "skin", rings[1].mean(0))
	inside = metres(np.array([ring(joint), *(ring(v, 8.0) for v in (joint, joint - 220))]))
	loft(part, name + ".mouth", inside, "dark", closed=True, inward=True)
	cap(part, name + ".mouth.back", inside[-1], "dark", inside[-1].mean(0) + [1, 0, 0])
	part, aft = parts[f"flap_track_{number}_{side_name}"], [v for v in s if v >= joint]
	rings = metres(np.array([ring(v, 9 * (1 - float(shape.ease(v, joint, joint + lap))), 1 - float(shape.ease(v, edge - 400, edge - 60))) for v in aft]))
	sides = rings.shape[1] - 7
	loft(part, name, rings, lambda i, j: "dark" if j >= sides and aft[i + 1] <= edge - 59 else "skin", closed=True)
	cap(part, name + ".aft", rings[-1], "skin", rings[-2].mean(0))
	cap(part, name + ".front", rings[0], "dark", rings[1].mean(0))
	pipe = value("fittings", "pipe")
	if number == pipe["track"]:   # the pipe trailing from its end, a pale stub in a black sleeve, open behind
		at = lambda station: np.array([station, y if port else -y, pipe["height"]], float)
		(stub, thin), (sleeve, wide) = pipe["stub"], pipe["sleeve"]
		tube = lambda label, runs, finish, inward=False: loft(part, f"{name}.{label}", metres(np.array([[at(r[0]) + [0, r[1] * math.sin(b), r[1] * math.cos(b)] for b in rolls(16)] for r in runs])), finish, closed=True, inward=inward)
		tube("stub", [(last - 60, thin), (stub + 30, thin)], "white")
		front = [(stub, thin + 1), (stub, wide - 5), (stub + 5, wide)]
		tube("sleeve", [*front, (sleeve - 4, wide), (sleeve, wide - 3), (sleeve, wide - 8)], "dark")
		tube("bore", [(sleeve, wide - 8), (sleeve - 90, wide - 8)], "dark", True)
		cap(part, f"{name}.bore.back", metres(np.array([at(sleeve - 90) + [0, (wide - 8) * math.sin(b), (wide - 8) * math.cos(b)] for b in rolls(16)])), "dark", metres(at(sleeve - 200)))


def fin(part):
	heights = np.concatenate([[2350], np.linspace(2600, 4900, 14), np.linspace(5300, 11220, 13), shape.FIN_TIP - np.array([201.0, 121, 61, 21, 2])])
	x, side = chordwise(25)
	rings = [shape.fin(np.full(x.shape, z), x, side) for z in heights]
	p = metres(np.array(rings))
	loft(part, "fin", p, "skin", closed=True, round_=2, along=2)
	cap(part, "fin.tip", p[-1], "skin", p[-2].mean(0))
	fillet(part)


def fillet(part):
	# The fairing over the fin's root, from its line on the fin, hollow at first,
	# out to its foot on the crown; then the strip along the root behind it
	spec = LAYOUT["fillet"]["value"]
	top, foot, share_ = shape.curved(spec["top"]), shape.curved(spec["foot"]), shape.curved(spec["section"])
	fore, end, aft = spec["top"][0][0], spec["foot"][-1][0], spec["top"][-1][0]
	line = np.unique(np.concatenate([fore + (51600 - fore) * (1 - np.cos(np.linspace(0, math.pi / 2, 31))), np.arange(51680, end, 65), np.linspace(end, aft, 25)]))
	t = np.concatenate([[0, 0.012], np.linspace(0, 1, 17)[1:-1], [0.988, 1]])
	for side in (1, -1):
		rows = []
		for s in line:
			high = float(top(s))
			y1 = float(shape.fin_half(s, high))
			behind = float(shape.ease(s, end - 260, end + 260))
			strip = lambda y: y1 + spec["strip"] * max(high - crest(s, y, 1), 0)
			low = max(float(foot(min(s, end))) * (1 - behind) + strip(y1) * behind, y1 + 1)
			proud = 8 * float(shape.ease(s, fore, fore + 150))   # its edges stand off what they meet, or the two surfaces, all but level there, cross in a ragged line
			drop = high - crest(s, low, 1) - proud
			row = np.stack([y1 + (low - y1) * (share_(t) * (1 - behind) + t * behind), high - drop * t], -1)
			row[:, 0] = np.maximum(row[:, 0], [float(shape.fin_half(s, z)) + proud for z in row[:, 1]])
			row = np.vstack([[y1 - 30, high], row, row[-1] - [0, 30 + proud]])   # and are sunk in it behind
			rows.append(np.concatenate([np.full((len(row), 1), s), row * [side, 1]], 1))
		rows = metres(np.array(rows))
		loft(part, f"fillet.{side}", rows, "skin", inside=metres([49500, 0, 2500]))
		cap(part, f"fillet.{side}.aft", np.vstack([metres([aft, 0, high]), rows[-1][1:], metres([aft, 0, row[-1, 1]])]), "skin", rows[-2].mean(0))   # each side as far as the middle: the fin above it is the rudder's


def engine(part, port, node):
	# The cowl, its inlet and nozzle, the core and its plug
	a = rolls(96)
	name = "left" if port else "right"
	mirror = 1 if port else -1

	def place(q):
		q = np.array(q, float)
		q[..., 1] *= mirror
		return metres(q)

	u = np.concatenate([[0, 0.0015, 0.005, 0.011, 0.02, 0.032, 0.048, 0.0667], np.linspace(0.1, 1, 21)])   # the bare lip ends at the eighth, as the drawing has it
	outside = np.array([shape.nacelle(np.full(a.shape, v), a) for v in u])
	y, z = shape.ENGINE["y"], shape.ENGINE["z"]

	def ring(s, r, cy=y, cz=z, tall=None):
		return np.stack([np.broadcast_to(s, a.shape), cy + r * np.sin(a), cz + (tall or r) * np.cos(a)], -1)

	lip, narrow = outside[0], value("engine", "throat")
	inner = []
	spec = value("engine", "inlet")
	bare = 2 / math.pi * math.acos(1 - (spec["front"] - lip[:, 0].min()) / (narrow[0] - lip[:, 0].min()))   # how far round the bare metal runs in
	for t in (0.08, 0.17, 0.28, 0.42, 0.57, 0.71, bare, 1.0):   # a quarter of an ellipse from the lip in to the throat
		out, far = math.sin(t * math.pi / 2), 1 - math.cos(t * math.pi / 2)
		throat = ring(narrow[0], narrow[1], y, z + narrow[2])
		inner.append(np.stack([lip[:, 0] + (throat[:, 0] - lip[:, 0]) * far, *(lip[:, k] + (throat[:, k] - lip[:, k]) * out for k in (1, 2))], -1))
	# the lining behind the bare metal, widening to the fan's case, and the band round the blades' tips
	(joint, wide), (rim, case), axis = spec["flange"], spec["rim"], value("engine", "fan")["axis"] - z
	widening = shape.curved([(narrow[0] - 200, narrow[1]), (narrow[0], narrow[1]), (joint, wide), (rim, case), (rim + 200, case)])
	for s in (*np.linspace(narrow[0], joint, 7)[1:], rim, spec["back"] - 120, spec["back"]):
		inner.append(ring(s, float(widening(s)), y, z + narrow[2] + (axis - narrow[2]) * float(shape.ease(s, narrow[0], rim))))
	lining, metal = inner[6:], inner[:7]
	loft(part, f"inlet_{name}", place(lining), lambda i, j: "dark" if i == len(lining) - 2 else "rub" if i == len(lining) - 3 else "lining", closed=True, inward=True, round_=2)
	skin = np.array(metal[::-1] + list(outside))
	edge = len(metal)
	loft(part, f"cowl_{name}", place(skin), lambda i, j: "lip" if i < edge + 7 else "skin", closed=True, round_=2, along=3)
	# behind the fan: dark
	cap(part, f"inlet_{name}.back", place(inner[-1]), "dark", place(inner[-1]).mean(0) - [1, 0, 0])
	# the core: its grey fore band, its bare cowl and its dark nozzle, a step between each two
	end, lip = value("engine", "core")
	(s0, s1), (r0, r1, r2) = (value("engine", "casing")[k] for k in ("seams", "radii"))
	core = [(21450, r0 - 25, "duct"), (22450, r0, "duct"), (s0 - 7, r1 + 6, "dark"), (s0 + 7, r1 - 6, "lip"), (s1 - 7, r2 + 4, "dark"), (s1 + 7, r2 - 18, "nozzle"), (end, lip, "nozzle"), (end - 12, lip - 28, "nozzle"), (23800, 580, "dark"), (23800, 470, None)]   # its passage walled off at the plug's front, or the eye runs on into the empty cowl
	loft(part, f"core_{name}", place([ring(s, r, y, -2605) for s, r, _ in core]), lambda i, j: core[i][2], closed=True, along=4)
	# the strut across the fan's duct below it
	rows = [[(s, y + m * 60, h) for m, h in ((-1, -2605 - 860), (-1, z - 1130), (1, z - 1130), (1, -2605 - 860))] for s in (21520, 22300)]
	loft(part, f"strut_{name}", place(rows), "duct", closed=True)
	cap(part, f"strut_{name}.aft", place(rows[-1]), "duct", place(rows[0]).mean(0))
	plug = [ring(s, r, y, -2605) for s, r in value("engine", "plug")]
	loft(part, f"plug_{name}", place(plug), lambda i, j: "nozzle" if i < len(plug) - 2 else "dark", closed=True)
	cap(part, f"plug_{name}.end", place(plug[-1]), "dark", place(plug[-2]).mean(0))
	pylon(part, port, place, name)




def pylon(part, port, place, name):
	# The pylon: forward of the wing the bare fairing it runs out in over the
	# cowl, rounded on top and drawn to a point, on its flange; then its crest
	# the CAD's, its underside the photos', flat-bottomed with its sides leaning
	# in below a corner; and the fairing over the engine's aft mount, proud of
	# each side
	spec, nose = value("engine", "pylon"), value("engine", "nose")
	line = lambda rows: (lambda s, r=np.array(rows, float).T: float(np.interp(s, *r)))
	smooth = lambda rows: (lambda s, at=shape.curved(rows): float(at(s)))
	floor, chine = smooth(spec["floor"]), smooth(spec["chine"])
	middle, breadth = shape.PYLON, lambda s: float(shape.pylon(s)[2])
	lift = np.linspace(-math.pi / 2, math.pi / 2, 25)

	def section(s):
		into = float(shape.ease(s, 21500, 21640))   # inside the cowl until behind its fan duct's wall, then down into the core
		hidden = float(shape.cowl_crown(min(s, 22380))) - 120
		low = hidden + (floor(s) - hidden) * into
		high, foot, half = map(float, shape.pylon(s))
		under = 40
		if s > 29300:   # under the bay the flap runs out of its top lies in the wing's lower skin, clear of the bay's floor
			foot = float(surfaces.skin(middle, s, -1))
			high, under = foot + 4, 4
		corner = min(hidden + 40 + (chine(s) - hidden - 40) * into, high - under, foot - 1)
		power = 2 / nose["power"]
		over = [(s, middle + half * math.copysign(abs(math.sin(t)) ** power, math.sin(t)), foot + (high - foot) * math.cos(t) ** power) for t in lift]
		lean = half * (0.88 - 0.28 * float(shape.ease(s, 26400, 26900)))
		return [(s, middle - half, corner), *over, (s, middle + half, corner), (s, middle + lean, low), (s, middle - lean, low)]

	fore = np.unique(np.concatenate([[r[0] for r in nose["half"] + nose["crest"]], 19640 + 90 * np.linspace(0, 1, 7) ** 2, np.arange(19760, 21500, 90.0), np.linspace(21500, 21640, 5), np.linspace(21700, 23800, 22)]))
	aft = np.unique(np.concatenate([np.linspace(23800, 24280, 9), [r[0] for r in spec["floor"]], [r[0] for r in spec["chine"]], np.linspace(26200, 26700, 6), [29340.0, 29520.0], np.arange(24340, 29700, 80.0)]))
	aft = aft[aft <= 29520]   # where its underside runs out through the wing's lower skin
	loft(part, f"hump_{name}", place([section(s) for s in fore]), "skin", closed=True, round_=2, along=2)
	rings = [section(s) for s in aft]
	loft(part, f"pylon_{name}", place(rings), "skin", closed=True, round_=2)
	cap(part, f"pylon_{name}.aft", place(rings[-1]), "skin", place(rings[-2]).mean(0))
	# the flat flange it stands on, lying on the cowl
	wide = line(nose["flange"])
	rows = []
	for s in np.unique([r[0] for r in nose["flange"]] + list(np.linspace(19560, 22400, 24))):
		off = middle - shape.ENGINE["y"] + wide(s) * np.linspace(-1, 1, 15)
		face = [(s, shape.ENGINE["y"] + o, float(shape.cowl_top(s, o)) + 7) for o in off]
		rows.append([(s, face[0][1] - 2, face[0][2] - 14), *face, (s, face[-1][1] + 2, face[-1][2] - 14)])
	rows.insert(0, [(s - 3, y, z - (12 if 0 < k < 16 else 0)) for k, (s, y, z) in enumerate(rows[0])])
	loft(part, f"hump_{name}.flange", place(rows), "bare", inside=place([21000, middle, -2600]))
	# the ledge either side of it, level with the cowl's crown and rounded down outside, run out over the cowl's end
	ledge = nose["ledge"]
	foot, rise, flat = line(ledge["foot"]), line(ledge["rise"]), ledge["flat"]
	for m in (1, -1):
		rows = []
		for s in np.linspace(ledge["foot"][0][0], ledge["foot"][-1][0], 16):
			edge, up = foot(s), rise(s)
			skin = lambda o: float(shape.cowl_top(s, middle - shape.ENGINE["y"] + m * o))
			level = skin(flat) + up
			face = [(o, min(level, skin(o) + up)) for o in np.linspace(292, flat, 3)]
			face += [(flat + (edge - flat) * math.sin(t), skin(edge) - 4 + (level - skin(edge) + 4) * math.cos(t)) for t in np.linspace(0, math.pi / 2, 8)[1:]]
			rows.append([(s, middle + m * o, z) for o, z in face] + [(s, middle + m * o, skin(o) - 25) for o in (edge - 6, flat, 292)])
		loft(part, f"cowl_{name}.ledge.{m}", place(rows), "skin", closed=True)
		cap(part, f"cowl_{name}.ledge.{m}.aft", place(rows[-1]), "skin", place(rows[-2]).mean(0))
	upper, lower, proud = (smooth(spec["fairing"][k]) for k in ("top", "bottom", "proud"))
	for m in (1, -1):
		rows = []
		for s in np.unique([r[0] for k in ("top", "bottom", "proud") for r in spec["fairing"][k]] + list(np.linspace(22730, 24250, 26))):
			h1, h0, out = upper(s), lower(s), proud(s)
			rows.append([(s, middle + m * (breadth(s) + o), h0 + (h1 - h0) * k) for k, o in ((1, -4), (0.88, out * 0.45), (0.68, out * 0.85), (0.4, out), (0.08, out), (0, out * 0.8), (0, -4))])
		rows = np.array(rows)
		loft(part, f"pylon_{name}.fairing.{m}", place(rows), "skin", inside=place([23500, middle, -1700]))


def fan(part, port):
	# The fan's blades, the shroud along their middles and the spinner, on the core's axis
	a = rolls(48)
	spec = value("engine", "fan")
	y, z = shape.ENGINE["y"], spec["axis"]
	name = "left" if port else "right"
	mirror = 1 if port else -1

	def place(q):
		q = np.array(q, float)
		q[..., 1] *= mirror
		return metres(q)

	line = shape.curved(spec["spinner"])
	(tip, _), (base, wide), (cap_, joint) = spec["spinner"][0], spec["spinner"][-1], spec["rings"]
	round_ = lambda s, r: np.stack([np.full(a.shape, s), y + r * np.sin(a), z + r * np.cos(a)], -1)
	stations = np.unique(np.concatenate([tip + (cap_ - tip) * np.linspace(0, 1, 6) ** 2, [cap_ + 5], np.linspace(cap_ + 5, joint - 4, 7), [joint - 4, joint + 4], np.linspace(joint + 4, base, 4), [base + 150]]))
	# its cap grey, a pale line round the cap's rim and round the joint behind it
	loft(part, f"spinner_{name}", place([round_(s, max(float(line(min(s, base))), 3.0)) for s in stations]), lambda i, j: "duct" if stations[i + 1] <= cap_ else "white" if stations[i + 1] in (cap_ + 5, joint + 4) else "spinner", closed=True)
	cap(part, f"spinner_{name}.tip", place(round_(tip, 3.0)), "duct", place([base, y, z]))
	(tipped, top), (rooted, hub), count = spec["tip"], spec["root"], spec["count"]
	s, r = spec["shroud"]
	loft(part, f"blade_{name}.shroud", place([round_(s + e, r + h) for e, h in ((-32, 0), (-10, 6), (32, 3), (32, -3), (-10, -6), (-32, 0))]), "blade", closed=True)
	for k in range(count):
		turn = k * TURN / count
		rows = []
		for t in (-0.03, *np.linspace(0, 1, 6)):   # from inside the spinner, narrower at their leading edges
			r = hub + (top - hub) * t
			chord, twist = 230 + 90 * t, math.radians(28 + 34 * t)
			middle = rooted + 115 * math.cos(math.radians(28)) + (tipped + 160 * math.cos(math.radians(62)) - rooted - 115 * math.cos(math.radians(28))) * t   # its leading edge where the photo along the axis has it
			row = []
			for e, h in ((-0.5, 0), (-0.38, 0.55), (-0.1, 1), (0.25, 0.8), (0.5, 0), (0.25, -0.8), (-0.1, -1), (-0.38, -0.55)):
				out = 14 * (0.25 - e * e) * 4 + h * (16 - 11 * t)   # its bow and half its thickness, square to its chord
				along, across = chord * e * math.cos(twist) - out * math.sin(twist), chord * e * math.sin(twist) + out * math.cos(twist)
				b = turn + mirror * across / r   # both fans turn the same way, clockwise from behind, their leading edges first
				row.append((middle + along, y + r * math.sin(b), z + r * math.cos(b)))
			rows.append(row)
		loft(part, f"blade_{name}", place(rows), "blade", closed=True, copy=k, split=lambda j: j >= 4)   # its two sides cut the same way, or they cross where it is thin
		cap(part, f"blade_{name}.tip", place(rows[-1]), "blade", place(rows[0]).mean(0), copy=k)


LAYOUT = FACTS["layout"]


def value(group, name):
	return LAYOUT[group][name]["value"]


class Pod:
	# The refuelling pod's own frame: along from the turbine's nose, out from
	# the axis away from the fuselage, up; place() takes it to the model
	def __init__(self, port):
		self.port = port
		nose, tail = np.array(value("pod", "nose"), float), np.array(value("pod", "tail"), float)
		self.origin, self.length = nose, np.linalg.norm(tail - nose)
		self.along = (tail - nose) / self.length
		self.out = np.cross(np.cross(self.along, [0, 1, 0]), self.along)
		self.out /= np.linalg.norm(self.out)
		up = np.cross(self.along, self.out)
		self.up = up * np.sign(up[2])
		nose_, tail_ = np.array(value("pod", "nose_outline"), float), np.array(value("pod", "tail_outline"), float)
		self.top = shape.curved(np.vstack([nose_, tail_[:, :2]]))
		self.low = shape.curved(np.vstack([nose_ * [1, -1], tail_[:, [0, 2]]]))
		self.stern = tail_[-1, 0]   # the skin's end, where the dome is fixed
		self.names = "left" if port else "right"

	def working(self, a, o, u):
		a, o, u = np.broadcast_arrays(*(np.asarray(v, float) for v in (a, o, u)))
		q = self.origin + a[..., None] * self.along + o[..., None] * self.out + u[..., None] * self.up
		return q * [1, 1 if self.port else -1, 1]

	def place(self, a, o, u):
		return metres(self.working(a, o, u))

	def circle(self, a):
		# The section's middle, above the axis, and radius
		return (self.top(a) + self.low(a)) / 2, (self.top(a) - self.low(a)) / 2

	def skin(self, a, turn):
		z, r = self.circle(a)
		return a, r * np.sin(turn), z + r * np.cos(turn)


def opening(body):
	# Where the hose tunnel's wall meets the skin: at each of a row of stations
	# the turn round the skin, from straight down, its edge stands at
	spec = value("pod", "tunnel")
	a = np.linspace(spec["mouth"] - 300, body.length - 100, 1600)
	z, r = body.circle(a)
	c = spec["height"] + (a - spec["mouth"]) * spec["slope"]
	# two circles, the tunnel's and the skin's, each upright in the station's plane
	d = z - c
	cos = np.where(d > 1e-6, (r**2 + d**2 - spec["radius"] ** 2) / (2 * r * np.maximum(d, 1e-6)), 2)
	open_ = np.abs(cos) < 1
	first, last = np.argmax(open_), len(a) - 1 - np.argmax(open_[::-1])
	# it closes where the circles touch, between two samples: the skin and the wall both end there, or a wedge stays open between them
	ends = [a[i] + (a[k] - a[i]) * (cos[i] - 1) / (cos[i] - cos[k]) for i, k in ((first - 1, first), (last + 1, last))]
	return np.concatenate([[ends[0]], a[first : last + 1], [ends[1]]]), np.concatenate([[0], np.arccos(cos[first : last + 1]), [0]])


def pod(part, port):
	# The pod's body, its hose tunnel, signal recesses, strake, blisters, pylon
	# and the fairing over it
	body = Pod(port)
	name = f"pod_{body.names}"
	spec, signals = value("pod", "tunnel"), value("pod", "signals")
	edge, half = opening(body)
	first, last = edge[0], edge[-1]
	fore, aft = signals["at"]
	level = lambda s, k: float(np.interp(s, signals["at"], (signals["fore"][k], signals["aft"][k])))   # its lower and upper edges draw together aft
	# rings: close over the nose and tail, at the recess's ends, and packed toward the tunnel's
	lips = np.round(first + (last - first) * (1 - np.cos(np.linspace(0, math.pi, 41))) / 2, 3)   # as the stations are, so that its two ends are found among them
	lips = np.round(np.insert(lips, 1, lips[0] + (lips[1] - lips[0]) * np.array([0.12, 0.45])), 3)   # its lower lip comes to its width at once
	shoulder = value("pod", "nose_outline")[5][0]   # the skin begins behind the turbine's hub
	stations_ = np.unique(np.round(np.concatenate([1400 * np.linspace((shoulder / 1400) ** (1 / 1.3), 1, 26) ** 1.3, np.arange(1700, first - 60, 330), lips, [fore, aft], np.linspace(last + 70, body.stern, 6)]), 3))
	stations_ = stations_[np.concatenate([[True], (np.diff(stations_) > 6) | np.isin(stations_[1:], [fore, aft, *lips])])]   # all of the tunnel's, or the skin cuts across its rounded ends
	columns, a_, b_ = 40, 14, 20   # a half's columns from up to the tunnel's edge; the recess's two
	turns = []
	for s in stations_:
		z, r = body.circle(s)
		end = math.pi - (float(np.interp(s, edge, half)) if first < s < last else 0)
		even = np.linspace(0, end, columns + 1)
		weight = float(shape.ease(s, fore - 420, fore - 40) * (1 - shape.ease(s, aft + 40, aft + 420)))
		if weight > 0:
			t, u = (math.acos(np.clip((h - z) / r, -1, 1)) for h in (level(s, 1), level(s, 0)))
			pinned = np.interp(np.arange(columns + 1), [0, a_, b_, columns], [0, t, u, end])
			even = even + (pinned - even) * weight
		turns.append(even)
	turns = np.array(turns)
	at_fore, at_aft = np.argmin(np.abs(stations_ - fore)), np.argmin(np.abs(stations_ - aft))
	axis = body.place(body.length / 2, 0, 0)
	for side in (1, -1):
		rings = np.array([body.place(*body.skin(s, side * t)) for s, t in zip(stations_, turns)])
		finish = lambda i, j: None if at_fore <= i < at_aft and a_ <= j < b_ else "skin"
		loft(part, f"{name}.skin.{side}", rings, finish, along=2, inside=axis)
		# the signal recess: a floor running in from the skin at its back to its full depth at the front, where the lamps look aft
		z, r = zip(*(body.circle(stations_[i]) for i in range(at_fore, at_aft + 1)))
		rim = [[body.skin(stations_[i], side * turns[i][j]) for j in range(a_, b_ + 1)] for i in range(at_fore, at_aft + 1)]
		floor = []
		for i, row in enumerate(rim):
			sink = signals["depth"] * (1 - (stations_[at_fore + i] - fore) / (aft - fore)) + 4
			floor.append([(a, o - side * sink * abs(o) / math.hypot(o, u - z[i]), u - sink * (u - z[i]) / math.hypot(o, u - z[i])) for a, o, u in row])
		rim, floor = (body.place(*np.moveaxis(np.array(q, float), -1, 0)) for q in (rim, floor))
		loft(part, f"{name}.recess.{side}", floor, "dark", inside=axis)
		inside = floor.mean((0, 1)) * 0.5 + rim.mean((0, 1)) * 0.5
		for k, (p, q) in enumerate(((rim[0], floor[0]), (rim[-1], floor[-1]), (rim[:, 0], floor[:, 0]), (rim[:, -1], floor[:, -1]))):
			wall = np.stack([p, q])
			loft(part, f"{name}.recess.{side}.{k}", wall, "dark", inside=inside, inward=True, smooth=False)
		for k in range(3):   # the lamps
			t = (k + 0.5) / 3
			j = t * (len(rim[0]) - 1)
			c = [np.array([np.interp(j, range(len(q)), q[:, x]) for x in range(3)]) for q in (rim[0], floor[0])]
			middle = (c[0] + c[1]) / 2 - [0.012, 0, 0]
			ring = middle + np.stack([np.zeros(14), 0.019 * np.sin(rolls(14)), 0.019 * np.cos(rolls(14))], -1)
			cap(part, f"{name}.lamp", ring, "lamp", middle + [1, 0, 0], copy=k + 3 * (side < 0))
	# the turbine's nose and the tail's dome
	nose_ = np.array(value("pod", "nose_outline"), float)
	a = rolls(32)
	rings = np.array([body.place(s, r * np.sin(a), r * np.cos(a)) for s, r in [*nose_[:5], nose_[4] + [25, 0]]])   # its back runs on through the shoulder
	hub = Part()
	loft(hub, f"{name}.hub", rings, "hub", closed=True)
	cap(hub, f"{name}.hub.end", rings[0], "hub", rings[1].mean(0), smooth=True)
	cap(part, f"{name}.shoulder", body.place(stations_[0], *(body.circle(stations_[0])[1] * f(a) for f in (np.sin, np.cos))), "skin", body.place(1000, 0, 0))
	z, r = body.circle(body.stern)
	a = rolls(2 * columns)   # the skin's own columns, so that the two meet
	dome = [(body.stern + value("pod", "dome") * math.sin(t), r * (1 - 0.30 * (1 - math.cos(t)))) for t in np.linspace(0, math.pi / 2, 6)]
	rings = np.array([body.place(s, q * np.sin(a), z + q * np.cos(a)) for s, q in dome])
	loft(part, f"{name}.dome", rings, "dome", closed=True)
	cap(part, f"{name}.dome.end", rings[-1], "dome", rings[0].mean(0), smooth=True)
	for k in range(3):   # the holes its screws stand in
		t, turn = math.pi / 2 * 0.62, math.pi / 3 * (2 * k + 1)
		s, q = body.stern + value("pod", "dome") * math.sin(t) + 2, r * (1 - 0.30 * (1 - math.cos(t)))
		cap(part, f"{name}.dome.hole", body.place(s, q * math.sin(turn) + 8 * np.sin(rolls(12)), z + q * math.cos(turn) + 8 * np.cos(rolls(12))), "dark", body.place(body.stern, 0, z), copy=k)
	# the tunnel's wall, from the skin's edge forward to its back
	mouth, back = stations_[(stations_ >= lips[0]) & (stations_ <= lips[-1])], first - 900   # the skin's own rings, its rounded ends among them
	middle = lambda s: spec["height"] + (s - spec["mouth"]) * spec["slope"]
	line = []
	for s in mouth:
		t = float(np.interp(s, edge, half))
		z, r = body.circle(s)
		line.append((s, r * math.sin(t), z - r * math.cos(t)))
	outline = line + [(s, -o, u) for s, o, u in line[::-1][1:-1]]
	rows = []
	for share in np.linspace(0, 1, 9):
		row = []
		for s, o, u in outline:
			w = s + (back - s) * share
			row.append((w, o, u - middle(s) + middle(w)))
		rows.append(row)
	rows = body.place(*np.moveaxis(np.array(rows, float), -1, 0))
	loft(part, f"{name}.tunnel", rows, lambda i, j: "bare" if i < 2 else "tunnel", closed=True, inward=True)
	cap(part, f"{name}.tunnel.back", rows[-1], "dark", rows[-1].mean(0) + [1, 0, 0])
	# the turbine's two blades
	blade = value("pod", "turbine")
	for k in range(2):
		rows = []
		for t in np.linspace(0, 1, 5):
			r = blade["root"] - 6 + (blade["tip"] - blade["root"] + 6) * t
			chord = np.interp(t, [0, 0.25, 1], [blade["chord"][0], blade["chord"][1], blade["chord"][1]])
			twist = math.radians(62 - 34 * t)
			row = []
			for x, y in ((-0.5, 0), (-0.25, 0.055), (0.1, 0.06), (0.5, 0), (0.1, -0.035), (-0.25, -0.04)):
				along = x * chord * math.sin(twist) + y * chord * math.cos(twist)
				across = x * chord * math.cos(twist) - y * chord * math.sin(twist)
				turn = k * math.pi + math.radians(12)
				row.append((sum(blade["at"]) / 2 + along, r * math.sin(turn) + across * math.cos(turn), r * math.cos(turn) - across * math.sin(turn)))
			rows.append(row)
		rows = body.place(*np.moveaxis(np.array(rows, float), -1, 0))
		loft(hub, f"{name}.blade", rows, "propeller", closed=True, copy=k)
		cap(hub, f"{name}.blade.tip", rows[-1], "propeller", rows[-2].mean(0), copy=k)
	# strake, blisters
	strake = value("pod", "strake")
	rows = []
	for t in (0, 0.5, 1):
		s0, s1 = (strake["root"][k] + (strake["tip"][k] - strake["root"][k]) * t for k in (0, 1))
		o = 424 + (strake["span"] + 4) * t
		h = strake["thick"] / 2
		rows.append([(s0, o, strake["height"]), (s0 + 30, o, strake["height"] + h), (s1 - 60, o, strake["height"] + h), (s1, o, strake["height"]), (s1 - 60, o, strake["height"] - h), (s0 + 30, o, strake["height"] - h)])
	rows = body.place(*np.moveaxis(np.array(rows, float), -1, 0))
	loft(part, f"{name}.strake", rows, "skin", closed=True, round_=2)
	cap(part, f"{name}.strake.tip", rows[-1], "skin", rows[0].mean(0))
	for k, spot in enumerate(value("pod", "blisters")):
		blister(part, f"{name}.blister.{k}", lambda a, t: body.place(*body.skin(a, t)), spot["along"], math.radians(spot["turn"]), spot["half"] / 428, spot["proud"] / 1000)
	hang(part, body, name)
	return hub


def stowed(part, port):
	# The drogue folded up in the tunnel's mouth as it is seen with the hose
	# wound in: its canopy's straps drawn together round the coupling
	body, spec, fold = Pod(port), value("pod", "tunnel"), value("pod", "stowed")
	aft = np.array([1.0, 0.0, spec["slope"]]) / math.hypot(1, spec["slope"])
	up = np.array([-aft[2], 0.0, aft[0]])
	at = fold["at"]
	middle = np.array([at, 0.0, spec["height"] + (at - spec["mouth"]) * spec["slope"]]) + up * (fold["radius"] - spec["radius"] + 6)
	count = 32 * 6
	t = rolls(count)
	pleat = np.where(np.arange(count) % 6 < 3, 1.0, 0.0)
	rings = []
	for r, back, deep in ((1.0, -190, 0.0), (1.01, -60, 0.5), (0.99, -22, 1.0), (0.93, -4, 1.0), (0.78, 4, 1.0), (0.58, 0, 1.0), (0.40, -14, 0.9), (0.28, -40, 0.6), (0.22, -110, 0.0)):
		w = fold["radius"] * r - 7 * (1 - pleat) * deep * (r > 0.9)
		h = back + 9 * pleat * deep * (r < 0.97)
		rings.append(middle + aft * np.broadcast_to(h, t.shape)[:, None] + (w * np.sin(t))[:, None] * np.array([0, 1.0, 0]) + (w * np.cos(t))[:, None] * up)
	rings = body.place(*np.moveaxis(np.array(rings), -1, 0))
	name = f"pod_{body.names}.stowed"
	loft(part, name, rings, lambda i, j: "strap" if j % 6 in (0, 1, 2) and i < 7 else "fold", closed=True)
	cap(part, name + ".back", rings[-1], "dark", rings[0].mean(0))
	cap(part, name + ".front", rings[0], "dark", rings[-1].mean(0))


def blister(part, name, skin, along, turn, half, proud, finish="skin"):
	# A streamlined bump on a skin: rings along it, each a bow from skin to skin, its feet and both its ends 4 mm under it; proud in metres
	rings = []
	for t in np.linspace(0, 1, 15):
		s = along[0] + (along[1] - along[0]) * t
		w = max(math.sqrt(max(1 - (1 - min(t / 0.38, 1)) ** 2, 0)) * (1 - float(shape.ease(t, 0.38, 1)) * 0.96), 0.03)
		row = []
		for e in np.linspace(-1, 1, 11):
			p = skin(s, turn + e * half * w)
			d = skin(s, turn + 0.01) - skin(s, turn - 0.01)
			q = skin(s + 4, turn) - skin(s - 4, turn)
			n = np.cross(d, q)
			n /= np.linalg.norm(n)
			centre = skin(s, turn) - skin(s, turn + math.pi)
			n *= np.sign(n @ centre)
			row.append(p + n * (-0.004 if abs(e) > 0.999 or t in (0, 1) else proud * w * math.sqrt(1 - e * e)))
		rings.append(row)
	rings = np.array(rings)
	loft(part, name, rings, finish, inside=skin((along[0] + along[1]) / 2, turn + math.pi))


def hang(part, body, name):
	# The pylon, level by level from inside the pod to inside the wing, and the
	# fairing over it that runs on behind
	spec = value("pod", "pylon")
	x = np.concatenate([(1 - np.cos(np.linspace(0, math.pi, 21))) / 2, (1 - np.cos(np.linspace(math.pi, 0, 21)))[1:-1] / 2])
	side = np.concatenate([np.ones(21), -np.ones(19)])
	levels = np.array(spec["levels"], float)
	leading, trailing = shape.curved(levels[:, [0, 1]]), shape.curved(levels[:, [0, 2]])
	rows = []
	for u in np.linspace(levels[0, 0], levels[-1, 0], 14):
		fore, aft = float(leading(u)), float(trailing(u))
		half = spec["half"] * np.where(x < 0.22, np.sqrt(np.clip(1 - (1 - x / 0.22) ** 2, 0, 1)), 1 - 0.84 * shape.ease(x, 0.45, 1.0))
		rows.append(body.place(fore + (aft - fore) * x, side * half, np.full(x.shape, float(u))))
	rows.append(body.place(fore + (aft - fore) * x, side * half, u + 5 + 60 * (1 - shape.ease(x, 0.05, 0.4))))   # on into the wing in front, whose underside climbs away to its nose
	loft(part, f"{name}.pylon", rows, "skin", closed=True, round_=2)
	fairing = value("pod", "fairing")
	bottom, half = shape.curved(fairing["bottom"]), shape.curved(fairing["half"])
	front, end = fairing["at"]
	where = lambda s: body.working(s, 0, 800.0)
	edge = zero(lambda s: float(where(s)[0] - shape.WING_AFT(abs(where(s)[1]))), front, end)
	roof = lambda s: float(shape.under(abs(where(s)[1]), min(where(s)[0], shape.WING_AFT(abs(where(s)[1])) - 30)) - body.working(s, 0, 0)[2])
	# its top: inside the wing as far as the trailing edge, then straight down to its end
	brink = float(shape.AFT_HEIGHT(abs(where(edge)[1])) - body.working(edge, 0, 0)[2])
	line = shape.curved(np.array([(s, roof(s) + 40) for s in np.linspace(front, edge - 250, 9)] + [(edge, brink), (end, float(bottom(end)) + fairing["end"])]))
	rings = []
	corner = np.linspace(0, math.pi / 2, 5)
	for s in np.unique(np.concatenate([np.linspace(front, 2700, 9), np.linspace(2900, edge, 13), np.linspace(edge, end - 60, 7), [end - 25, end - 6, end]])):
		blunt = math.sqrt(max(1 - max((s - (end - 60)) / 60, 0) ** 2, 0)) * 0.35 + 0.65   # its end's edges rounded over
		w, low, tall = float(half(s)) * blunt, float(bottom(s)), max(float(line(s)) - float(bottom(s)), 60)
		low, tall = low + tall * (1 - blunt) * 0.3, tall * (1 - 0.6 * (1 - blunt))
		c = min(w * 0.75, tall / 2.2)
		row = [(-w + c - c * math.cos(t), low + c - c * math.sin(t)) for t in corner] + [(w - c + c * math.sin(t), low + c - c * math.cos(t)) for t in corner]
		row += [(w - c + c * math.cos(t), low + tall - c + c * math.sin(t)) for t in corner] + [(-w + c - c * math.sin(t), low + tall - c + c * math.cos(t)) for t in corner]
		rings.append([(s, *q) for q in row])
	rings = body.place(*np.moveaxis(np.array(rings, float), -1, 0))
	loft(part, f"{name}.fairing", rings, "skin", closed=True, round_=2)
	cap(part, f"{name}.fairing.end", rings[-1], "skin", rings[-2].mean(0))
	cap(part, f"{name}.fairing.front", rings[0], "skin", rings[1].mean(0))


def fittings(part):
	# What the tanker carries on its fuselage: the boom's housing, the camera
	# fairings, aerials, beacons, the receptacle
	boom.housing(part, skin_side)
	latch(part, value("fittings", "uplock"))
	for k, spot in enumerate(value("fittings", "teardrops")):
		s = sum(spot["at"]) / 2
		turn = at_height(s, spot["height"])
		for side in (1, -1):
			blister(part, f"teardrop.{k}.{side}", lambda s, r: metres(shape.fuselage(s, r)), spot["at"], side * turn, spot["half"] / shape.HALF(s), spot["proud"] / 1000)
	camera = value("fittings", "side_cameras")
	for side in (1, -1):
		foot = shape.fuselage(camera["at"], side * at_height(camera["at"], camera["height"]))
		end = foot + [0, side * camera["proud"], 0]
		rod(part, f"camera.stalk.{side}", foot - [0, side * 60, 0], end, 45, "skin")
		rod(part, f"camera.{side}", end - [150, 0, 0], end + [150, 0, 0], camera["radius"], "skin", 16, camera["radius"] * 0.8)
	nose_ = value("fittings", "nose_cameras")
	for side in (1, -1):
		camera_nose(part, nose_, side)
	for up, group in ((1, "crown"), (-1, "belly")):
		for k, item in enumerate(value("fittings", group)):
			fitting(part, f"{group}.{k}", item, up)
	for side in (1, -1):
		strip(part, f"director.{side}", value("fittings", "director_lights"), side)
	domes(part, value("fittings", "cameras"))
	vision(part, value("fittings", "vision"))
	rail = value("fittings", "rail")
	posts = np.linspace(*rail["at"], 5)
	for k, s in enumerate(posts):   # its stanchions rake aft
		rod(part, f"rail.post.{k}", (s - 90, 0, float(shape.CROWN(s)) - 20), (s, 0, rail["height"]), 16, "aerial", 8)
	rod(part, "rail", (posts[0] - 60, 0, rail["height"]), (posts[-1] + 60, 0, rail["height"]), 14, "aerial", 8)


def domes(part, spec):
	# The two cameras under clear domes: a grey skirt from the skin, the ball
	# of glass below it and the camera's dark body inside
	a = rolls(32)
	for side in (1, -1):
		name = f"camera.dome.{side}"
		s, y, z, r = spec["at"], side * spec["off"], spec["centre"], spec["radius"]
		skirt = spec["skirt"]
		ring = lambda w, h: np.stack([s + w * np.cos(a), y + w * np.sin(a), np.broadcast_to(h, a.shape)], -1)
		foot = ring(skirt["radius"] + 6, 0.0)
		foot[:, 2] = [max(crest(p[0], p[1], -1) + 20, skirt["bottom"] + 24) for p in foot]   # above the rows below it, where the skin hangs lower than they do
		rows = [foot, ring(skirt["radius"], skirt["bottom"] + 18), ring(skirt["radius"] - 6, skirt["bottom"] + 5), ring(skirt["radius"] - 20, skirt["bottom"]), ring(r + 4, skirt["bottom"])]
		loft(part, name, metres(np.array(rows)), "skin", closed=True)
		turns = np.linspace(math.acos((skirt["bottom"] + 6 - z) / r), math.pi - 0.02, 12)
		loft(part, f"{name}.glass", metres(np.array([ring(r * math.sin(t), z + r * math.cos(t)) for t in turns])), "clear", closed=True)
		body = [ring(r - 8, skirt["bottom"] + 4), ring(r - 12, z + 18), ring(r * 0.62, z - 4), ring(r * 0.5, z - r * 0.52)]
		loft(part, f"{name}.body", metres(np.array(body)), "dark", closed=True)
		cap(part, f"{name}.eye", metres(body[-1]), "lens", metres(body[0]).mean(0))


def vision(part, spec):
	# The housing of the boom's cameras: blunt in front, its underside turned up
	# at the back, dark windows in its sides and its turned up end
	line, half = np.array(spec["bottom"], float), spec["half"]
	low = shape.table(line)
	a = np.linspace(-1, 1, 21)
	stations_ = np.concatenate([np.linspace(line[0, 0], line[3, 0], 10), line[4:6, 0], [line[5, 0] + 12]])
	rows = []
	for s in stations_:
		blunt = math.sqrt(max(1 - (1 - min((s - line[0, 0]) / 90, 1)) ** 2, 0))
		w, round_ = half * (0.86 + 0.14 * blunt), 45.0
		bottom = float(low(min(s, line[5, 0])))
		row = []
		for e in a:
			turn = e * math.pi / 2
			y = w * np.sign(math.sin(turn)) * abs(math.sin(turn)) ** (2 / 9.0)
			skin = crest(s, y, -1)
			row.append((s, y, min(skin + 30 + (bottom - skin - 30) * abs(math.cos(turn)) ** (2 / 9.0), skin + 30) if s > line[0, 0] else skin + 10))   # its front starts inside the skin
		rows.append(row)
	end = np.array(rows[-1])   # its back face leans aft up to the skin
	top = np.stack([np.full(len(a), line[6, 0]), end[:, 1], np.array([crest(line[6, 0], y, -1) + 25 for y in end[:, 1]])], -1)
	end_ = np.array([end + (top - end) * t for t in (0.0, 0.33, 0.67, 1.0)])
	axis = metres([36700, 0, -2500])
	loft(part, "vision", metres(np.array(rows)), "skin", inside=axis)
	loft(part, "vision.back", metres(end_), "skin", inside=axis)
	fore, aft = spec["side"]["at"]
	low_, high = spec["side"]["height"]
	for side in (1, -1):
		box = np.array([[(fore, side * (half + 3), low_), (fore, side * (half + 3), high)], [(aft, side * (half + 3), low_), (aft, side * (half + 3), high)]], float)
		loft(part, f"vision.side.{side}", metres(box), "dark", facing=[0, side, 0])
		for k in range(2):
			b = rolls(14)
			ring = np.stack([fore + 65 + 80 * k + 26 * np.cos(b), np.full(14, side * (half + 6)), (low_ + high) / 2 + 26 * np.sin(b)], -1)
			cap(part, "vision.lamp", metres(ring), "lamp", metres(ring).mean(0) - [0, side, 0], copy=2 * k + (side < 0))
	face = lambda s: float(low(s)) - 3

	def plate(name, s0, s1, y0, y1, finish):
		q = np.array([[(s, y, face(s)) for y in (y0, y1)] for s in (s0, s1)], float)
		loft(part, name, metres(q), finish, facing=[0, 0, -1])

	for side in (1, -1):
		for k, (y0, y1) in enumerate(spec["panes"]["across"]):
			plate(f"vision.pane.{side}.{k}", *spec["panes"]["at"], side * y0, side * y1, "lens")
	recess = spec["recess"]
	plate("vision.recess", *recess["at"], -recess["half"], recess["half"], "dark")


def camera_nose(part, spec, side):
	# A forward-looking camera's fairing on the nose's side: a teardrop, blunt
	# in front, its lens looking ahead from its outer face
	fore, aft = spec["at"]
	rows = []
	a = np.linspace(-math.pi / 2, math.pi / 2, 17)
	for t in np.concatenate([[0.0, 0.004, 0.018, 0.045, 0.09, 0.15, 0.22, 0.3], np.linspace(0.4, 1, 8)]):
		s = fore + (aft - fore) * t
		grown = math.sqrt(max(1 - (1 - min(t / 0.22, 1)) ** 2, 0)) * (1 - 0.97 * float(shape.ease(t, 0.25, 1.05)))
		grown = max(grown, 0.02)
		z = spec["height"] + (spec["tail"] - spec["height"]) * float(shape.ease(t, 0.15, 1))
		reach = lambda z: float(shape.fuselage(s, at_height(s, z))[1])
		skin = reach(z)
		row = [[s, skin - 45 + (spec["proud"] + 45) * grown * math.cos(e) ** 0.8, z + spec["half"] * grown * math.sin(e)] for e in a]
		for q in (row[0], row[-1]):   # its edges end inside the skin, which leans in above
			q[1] = min(q[1], reach(q[2]) - 20)
		rows.append(row)
	p = np.array(rows) * [1, side, 1]
	name = f"camera.nose.{side}"
	loft(part, name, metres(p), "skin", inside=metres([sum(spec["at"]) / 2, 0, spec["height"]]))
	for r, finish, ahead in ((spec["lens"], "dark", 0), (spec["lens"] * 0.55, "lens", 6)):
		s, y, z = spec["eye"]
		turn = rolls(20)
		rings = [np.stack([np.full(20, s + d), side * (y + r * np.cos(turn)), z + r * np.sin(turn)], -1) for d in (-ahead, 90 if ahead == 0 else 40)]
		loft(part, f"{name}.{finish}", metres(np.array(rings)), finish, closed=True)
		cap(part, f"{name}.{finish}.face", metres(rings[0]), finish, metres(rings[1]).mean(0))
		if ahead == 0:   # its back stands clear of the fairing, which narrows behind it
			cap(part, f"{name}.{finish}.back", metres(rings[1]), finish, metres(rings[0]).mean(0))


def fitting(part, name, item, up):
	s, off, kind = item["at"], item.get("off", 0), item["kind"]
	ground = crest(s, off, up)
	if kind == "blade":
		aerial(part, name, s, up, item["height"], item["chord"], item["finish"], off, item.get("rake"))
	elif kind == "probe":
		rod(part, name, (s, off, ground - up * 10), (s + 60, off, ground + up * item["height"]), 9, item["finish"], 8)
	elif kind == "dome":   # a low round-edged cover: along, across, height
		long, wide, tall = item["size"]
		rows = []
		for t in np.linspace(0, math.pi / 2 if tall < long / 4 else 1.46, 6):   # a round one stops short of its pole, which its cap closes
			e = rolls(32)
			q = np.stack([s + long / 2 * (1 - 0.16 * math.sin(t) if tall < long / 4 else math.cos(t)) * np.cos(e), wide / 2 * (1 - 0.3 * math.sin(t) if tall < long / 4 else math.cos(t)) * np.sin(e)], -1)
			base = np.array([crest(x, y, up) for x, y in q])
			rows.append(np.concatenate([q, (base + up * (tall * math.sin(t) - 6))[:, None]], 1))
		loft(part, name, metres(np.array(rows)), item["finish"], closed=True)
		cap(part, name + ".top", metres(rows[-1]), item["finish"], metres(rows[0]).mean(0), smooth=True)
	elif kind == "box":
		long, wide, tall = item["size"]
		rows = []
		for h, inset in ((-30, 0), (tall * 0.75, 0), (tall, 0.18)):
			rows.append([(x, y, crest(x, y, up) + up * h) for x, y in ((s - long / 2 * (1 - inset * wide / long), -wide / 2 * (1 - inset)), (s + long / 2 * (1 - inset * wide / long), -wide / 2 * (1 - inset)), (s + long / 2 * (1 - inset * wide / long), wide / 2 * (1 - inset)), (s - long / 2 * (1 - inset * wide / long), wide / 2 * (1 - inset)))])
		loft(part, name, metres(np.array(rows)), item["finish"], closed=True, smooth=False)
		cap(part, name + ".top", metres(rows[-1]), item["finish"], metres(rows[0]).mean(0))
		for k in range(item.get("lenses", 0)):   # pairs of round windows looking down
			x = s - long / 2 + long * (k + 0.5) / item["lenses"]
			for f in (1, -1):
				y, e = f * wide * 0.22, rolls(16)
				ring = np.stack([x + 55 * np.cos(e), y + 55 * np.sin(e), np.full(16, crest(x, y, up) + up * (tall + 3))], -1)
				cap(part, f"{name}.lens", metres(ring), "lens", metres(ring).mean(0) - [0, 0, up], copy=2 * k + (f < 0))


def latch(part, spec):
	# The shallow fairing the boom's uplock closes into: blunt behind, its edges
	# running out onto the belly
	fore, aft = spec["at"]
	rows = []
	for t in np.concatenate([np.linspace(0, 0.3, 10) ** 1.5 * 0.3**-0.5, np.linspace(0.36, 1, 10)]):
		s = fore + (aft - fore) * t
		wide = spec["half"] * max(math.sqrt(max(1 - (1 - min(t / 0.34, 1)) ** 2, 0)), 0.03)
		deep = spec["proud"] * float(shape.ease(t, -0.02, 0.3)) * (1 - (1 - spec["end"]) * float(shape.ease(t, 0.4, 1)))
		e = np.linspace(-1, 1, 21)
		rows.append([(s, wide * v, crest(s, wide * v, -1) + 3 - (deep + 3) * (1 - abs(v) ** 2.6)) for v in e])
	rows = metres(np.array(rows))
	loft(part, "latch", rows, "skin", inside=metres([(fore + aft) / 2, 0, 1500]))
	wall = np.vstack([rows[-1], metres([(aft, y, crest(aft, y, -1) + 20) for y in np.linspace(spec["half"], -spec["half"], 11)])])
	cap(part, "latch.end", wall, "skin", metres([(fore + aft) / 2, 0, crest((fore + aft) / 2, 0, -1) - 20]))


def crest(s, y, up):
	# The crown's or the keel's height off the middle line
	r = np.linspace(0, 1.2, 200) if up > 0 else np.linspace(math.pi, math.pi - 1.2, 200)
	q = shape.fuselage(np.full(200, float(s)), r)
	return float(np.interp(abs(y), q[:, 1], q[:, 2]))


def strip(part, name, spec, side):
	# One of the two long lamp housings the receiver's pilot flies by, a plank
	# with rounded ends on the belly
	fore, aft = spec["at"]
	rows = []
	for t in np.concatenate([np.linspace(0, 0.03, 6), np.linspace(0.08, 0.92, 24), np.linspace(0.97, 1, 6)]):
		s = fore + (aft - fore) * t
		edge = min(t, 1 - t) * (aft - fore) / (spec["wide"] / 2)
		w = spec["wide"] / 2 * math.sqrt(max(1 - (1 - min(edge, 1)) ** 2, 0.0004))
		row = []
		for e, h in ((-1, -25), (-1, 0.7), (-0.86, 1), (-0.4, 1), (0, 1), (0.4, 1), (0.86, 1), (1, 0.7), (1, -25)):
			y = spec["off"] + e * w
			row.append((s, side * y, crest(s, y, -1) - (h * spec["proud"] if h > 0 else h)))
		rows.append(row)
	rows = metres(np.array(rows))
	loft(part, name, rows, "strip", inside=metres([sum(spec["at"]) / 2, side * spec["off"], 0]), smooth=False)
	for end, k in ((".fore", 0), (".aft", -1)):
		cap(part, name + end, rows[k], "strip", rows.mean((0, 1)))


def skin_side(s):
	# The belly's lower outline at a station: (y, z), y growing
	q = shape.fuselage(np.full(80, float(s)), np.linspace(math.pi, math.pi * 0.62, 80))
	return q[:, 1], q[:, 2]


def at_height(s, z):
	# The roll at which the skin stands at a height, on the port side
	r = np.linspace(0.3, math.pi - 0.2, 1500)
	return float(np.interp(-z, -shape.fuselage(np.full(r.shape, float(s)), r)[:, 2], r))


def aerial(part, name, s, up, height=265, chord=300, finish="aerial", off=0, rake=None):
	# A swept blade on the crown or the belly, its tip `rake` aft of its foot
	z = crest(s, off, up)
	rake = 0.66 * height if rake is None else rake
	x, side = chordwise(9)
	rows = [np.stack([s - chord / 2 + back * rake + wide * chord * x, off + side * 0.09 * wide * chord * shape.symmetric(x), np.full(x.shape, z + up * h)], -1) for h, back, wide in ((-25, 0, 1.06), (height * 0.5, 0.5, 0.97), (height * 0.97, 0.95, 0.88), (height, 1.0, 0.84))]
	loft(part, name, metres(np.array(rows)), finish, closed=True, round_=2)
	cap(part, name + ".tip", metres(rows[-1]), finish, metres(rows[0]).mean(0))


def side_of_track(number, ahead):
	# How far out a flap track fairing's side stands under its top, a little ahead of its end
	own, spec = LAYOUT["tracks"]["value"][str(number)], LAYOUT["tracks"]["value"]
	return spec["end"] + (own["top"] - spec["end"]) * ahead / (own["at"] - float(shape.WING_AFT(shape.TRACKS[number])))


def wicks(parts):
	# The static wicks: thin rods trailing off the wings', the winglets', the
	# tailplane's and the fin's edges, and aslant off the fin's top
	spec = value("fittings", "wicks")
	rows = [("rudder", "fin", (float(shape.FIN_AFT(min(z, shape.FIN_TIP))), 0, z), (1, 0, 0)) for z in spec["fin"]]
	rows += [(tail.carrier("fin", (s, shape.FIN_TIP)), "crown", (s, 0, shape.FIN_TIP - 4), (0.86, 0, 0.5)) for s in spec["crown"]]
	for side, m in (("left", 1), ("right", -1)):
		edge = lambda f, k: (f(k, 1.0, 1) + f(k, 1.0, -1)) / 2 * [1, m, 1]
		rows += [(f"elevator_{side}" if tail.carrier("tailplane", y) == "elevator" else "tailplane", f"tailplane_{side}", edge(shape.tailplane, y), (1, 0, 0)) for y in spec["tailplane"]]
		rows += [(f"wing_{side}", f"winglet_{side}", edge(shape.winglet, u), (1, 0, 0)) for u in spec["winglet"]]
		rows += [(f"{surfaces.carrier(y)}_{side}", f"wing_{side}", edge(shape.wing, y), (1, 0, 0)) for y in spec["wing"]]
		for number, y in shape.TRACKS.items():
			own, at = LAYOUT["tracks"]["value"][str(number)], spec["track"]
			rows += [(f"flap_track_{number}_{side}", f"track_{number}_{side}", np.array([own["at"] - at["ahead"], y + side_of_track(number, at["ahead"]), own["middle"] + own["half"] - at["below"]]) * [1, m, 1], (1, 0, -at["fall"]))]
		body, fairing, at = Pod(m > 0), value("pod", "fairing"), spec["pod"]
		end = fairing["at"][1]
		rows += [(f"pod_{side}", f"pod_fairing_{side}", body.working(end - at["ahead"], 0, shape.curved(fairing["bottom"])(end) + fairing["end"] + 0.4 * at["ahead"] - 4), (1, 0, -at["fall"]))]
	a = rolls(5)
	for k, (node, name, foot, way) in enumerate(rows):
		way = np.array(way, float) / np.linalg.norm(way)
		across = np.cross(way, [0, 1, 0])
		ring = lambda along, r: np.array(foot, float) + way * along + r / 2 * (np.cos(a)[:, None] * across + np.sin(a)[:, None] * np.array([0, 1, 0]))
		rings = metres(np.array([ring(-25, spec["foot"]), ring(spec["long"], spec["end"])]))
		loft(parts[node], f"wick_{name}", rings, "aerial", closed=True, copy=k)
		cap(parts[node], f"wick_{name}.end", rings[-1], "aerial", rings[0].mean(0), copy=k)


def assemble():
	# Every node's faces: {node: Part}
	parts = {"body": Part()}
	fuselage(parts["body"])
	fin(parts["body"])
	parts.update({name: Part() for name in tail.NODES})
	edges = tail.skins(parts["tailplane"], surface, chordwise)
	fittings(parts["body"])
	parts.update({name: Part() for name in boom.NODES})
	boom.build(parts, chordwise)
	for port in (True, False):
		side = "left" if port else "right"
		parts[f"wing_{side}"], parts[f"engine_{side}"], parts[f"fan_{side}"] = Part(), Part(), Part()
		parts.update({f"{name}_{side}": Part() for name in surfaces.MOVES})
		wing(parts, port)
		engine(parts[f"engine_{side}"], port, side)
		parts[f"reverser_{side}"] = Part()
		reverser.build(parts[f"engine_{side}"], parts[f"reverser_{side}"], port, cuts.carve, cuts.lay)
		fan(parts[f"fan_{side}"], port)
		parts[f"pod_{side}"] = Part()
		parts[f"pod_{side}_turbine"] = pod(parts[f"pod_{side}"], port)
		parts[f"pod_{side}_stowed"] = Part()
		stowed(parts[f"pod_{side}_stowed"], port)
	wicks(parts)
	bays.openings(parts)
	surfaces.openings(parts, bays.mirrored, bays.append)
	tail.openings(parts, edges, bays.mirrored, bays.append)
	bays.assemble(parts)
	torn.assemble(parts)
	return parts


def exported(p, digits=5):
	# A working-frame point or metres(point) in the engine's axes
	x, y, z = (float(v) for v in p)
	return [round(v, digits) + 0.0 for v in ((shape.ORIGIN - x) / 1000, z / 1000, -y / 1000)]


def heading(v):
	# A working-frame direction in the engine's axes, unit length
	d = np.array([-v[0], v[2], -v[1]], float)
	return [round(float(x), 5) + 0.0 for x in d / np.linalg.norm(d)]


def riding(points, origin):
	# How what the wing carries moves from parked to 1 g without bending: the
	# turn and slide that best follow the wing's own points where it hangs, as
	# (axis, angle, direction, distance) about origin, engine axes and metres
	def frame(p):
		p = np.asarray(p, float)
		return np.stack([(shape.ORIGIN - p[..., 0]) / 1000, p[..., 2] / 1000, -p[..., 1] / 1000], -1)

	a, b, o = frame(points), frame(shape.flex(points)), frame(origin)
	u, _, v = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
	turn = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
	angle = math.acos(np.clip((np.trace(turn) - 1) / 2, -1, 1))
	axis = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / (2 * math.sin(angle))
	move = b.mean(0) + turn @ (o - a.mean(0)) - o
	off = np.linalg.norm(a @ turn.T + (b.mean(0) - turn @ a.mean(0)) - b, axis=1).max()
	print(f"riding: {math.degrees(angle):.2f} degrees, {np.linalg.norm(move):.3f} m, within {off * 1000:.0f} mm of the wing")
	return axis, angle, move / np.linalg.norm(move), float(np.linalg.norm(move))


LOADS = (-1.0, 2.5)   # the load factors the wing's bend is drawn over, straight in the load


def bent(points, name, rig):
	# Where the bend to 1 g carries points of a node, less what the joint above
	# it does: both in the working frame, off the node's own origin
	entry, origin, parent = rig[name]
	origin = np.array(origin, float)
	p = shape.flex(np.asarray(points, float) + origin) - origin
	if not parent:
		return p
	entry = rig[parent][0]   # its joint, from its own origin, which is the node's too
	_, angle, slide = (float(np.interp(1.0, *np.array(entry["keys"])[:, [0, k]].T)) for k in (0, 1, 2))
	turned = lambda v: np.array([-v[0], -v[2], v[1]])   # the engine's axes to the working frame's, which is left-handed
	return surfaces.turned(p - turned(entry["direction"]) * slide * 1000, turned(entry["axis"]), angle)


def joints():
	# {joint: (its rig entry, its node's origin in the working frame, its parent)}
	number = lambda v: [round(float(x), 5) + 0.0 for x in v]
	out, spec = {}, value("pod", "tunnel")
	for port in (True, False):
		side, mirror = ("left", 1) if port else ("right", -1)
		out[f"wing_{side}"] = ({"motion": "morph", "morphs": {"flex": {"drive": "load", "keys": [[v, v] for v in LOADS]}}}, (shape.ORIGIN, 0, 0), None)
		y = shape.ENGINE["y"] + 20
		hung = {
			"engine": (np.array([(s, y + e, float(shape.under(y, s))) for s in np.linspace(shape.WING_FORE(y) + 300, 27500, 9) for e in (-200, 200)]), (24500.0, y, float(shape.under(y, 24500)))),
			"pod": None,
			"gear": (np.array([(s, y_, float(shape.under(y_, s))) for s in np.linspace(27100, 28900, 7) for y_ in (4900.0, 5350.0, 5700.0)]), tuple(gear.MAIN["swing"]["at"])),
		}
		body = Pod(True)
		levels = value("pod", "pylon")["levels"]
		top = np.array(levels[-1], float)
		hung["pod"] = (np.array([body.working(a, o, top[0]) for a in np.linspace(top[1], top[2], 9) for o in (-60.0, 60.0)]), tuple(body.working((top[1] + top[2]) / 2, 0.0, top[0])))
		for name, (points, origin) in hung.items():
			points, origin = points * [1, mirror, 1], np.array(origin) * [1, mirror, 1]
			axis, angle, direction, distance = riding(points, origin)
			out[f"flex_{name}_{side}"] = ({"motion": "bend", "axis": number(axis), "direction": number(direction), "drive": "load", "keys": [[v, round(v * angle, 6), round(v * distance, 6)] for v in LOADS]}, origin, None)
		out[f"engine_{side}"] = (None, (shape.ORIGIN, 0, 0), f"flex_engine_{side}")
		out[f"pod_{side}"] = (None, (shape.ORIGIN, 0, 0), f"flex_pod_{side}")
		full = [[-math.pi, -math.pi], [math.pi, math.pi]]
		out[f"fan_{side}"] = ({"motion": "rotate", "axis": [1.0, 0.0, 0.0], "drive": "fan", "keys": full}, (value("engine", "fan")["root"][0], mirror * shape.ENGINE["y"], value("engine", "fan")["axis"]), f"flex_engine_{side}")
		pod_ = Pod(port)
		out[f"pod_{side}_turbine"] = ({"motion": "rotate", "axis": heading(-pod_.along * [1, mirror, 1]), "drive": "turbine", "keys": full}, pod_.working(0.0, 0.0, 0.0), f"flex_pod_{side}")
		out[f"pod_{side}_stowed"] = ({"motion": "show", "drive": f"stowed.{side}", "keys": [[0.0, 0.0], [1.0, 1.0]]}, pod_.working(spec["mouth"], 0.0, spec["height"]), f"flex_pod_{side}")
		foot, end = boom.spindle(port)
		turned = value("boom", "limits")["rudder"]
		out[f"boom_rudder_{side}"] = ({"motion": "rotate", "axis": number(-np.array(heading(end - foot)) * mirror), "drive": f"boom.rudder.{side}", "keys": [[v, v] for v in turned]}, foot, "boom_pitch")
	out.update(bays.joints())
	out.update(surfaces.joints(heading, riding, LOADS))
	out.update(tail.joints(heading))
	out.update(reverser.joints())
	limits, down = value("boom", "limits"), [0.0, 0.0, 1.0]
	reach, ball = value("boom", "tube")["extension"] / 1000, [[v, v] for v in (-limits["nozzle"], limits["nozzle"])]
	out["boom_roll"] = ({"motion": "rotate", "axis": [-1.0, 0.0, 0.0], "drive": "boom.roll", "keys": [[v, v] for v in limits["roll"]]}, boom.PIVOT, None)
	out["boom_pitch"] = ({"motion": "rotate", "axis": down, "drive": "boom.pitch", "keys": [[v, v] for v in map(float, limits["pitch"])]}, boom.PIVOT, "boom_roll")
	out["boom_tube"] = ({"motion": "slide", "axis": heading(boom.place(1, 0, 0) - boom.place(0, 0, 0)), "drive": "boom.extend", "keys": [[0.0, 0.0], [reach, reach]]}, boom.PIVOT, "boom_pitch")
	out["boom_nozzle_yaw"] = ({"motion": "rotate", "axis": heading(boom.place(0, 0, 1) - boom.place(0, 0, 0)), "drive": "boom.nozzle.yaw", "keys": ball}, boom.joint(), "boom_tube")
	out["boom_nozzle"] = ({"motion": "rotate", "axis": down, "drive": "boom.nozzle.pitch", "keys": ball}, boom.joint(), "boom_nozzle_yaw")
	return torn.joints(out)


def points(rig):
	# The places the engine needs, engine axes and metres
	spec = value("pod", "tunnel")
	hoses = {}
	for port in (True, False):
		body = Pod(port)
		aft = body.working(spec["mouth"] + 100, 0.0, spec["height"] + 100 * spec["slope"]) - body.working(spec["mouth"], 0.0, spec["height"])
		hoses[body.names] = {"exit": exported(body.working(spec["mouth"], 0.0, spec["height"])), "direction": heading(aft), "node": f"pod_{body.names}"}
	tip = lambda k, m: exported(np.array(shape.WINGLET["tip"][k]) * [1, m, 1])
	return {
		"hoses": hoses,
		"boom": flown(),
		"receptacle": exported((4060, 0, float(shape.CROWN(4060)))),
		"engines": {side: {"exit": exported((value("engine", "core")[0], m * shape.ENGINE["y"], -2605)), "radius": value("engine", "core")[1] / 1000} for side, m in (("left", 1), ("right", -1))},
		"wingtips": {"left": tip(1, 1), "right": tip(1, -1)},
		"lights": lights(),
		"gear": legs(),
		"sheds": torn.SHEDS,
	}


def legs():
	# Each leg's axle hanging, a bogie's its pivot, its tyres' radius, how far it
	# is closed parked and at the most, and how high the axle then stands on them
	out, spec = {}, {"main": gear.MAIN, "nose": gear.NOSE}
	aft, height = spec["nose"]["hub"]["hanging"]
	for name, which, at in (("nose", "nose", (aft, 0, height)), ("left", "main", spec["main"]["pivot"]["hanging"]), ("right", "main", np.array(spec["main"]["pivot"]["hanging"]) * [1, -1, 1])):
		tyre, closure = spec[which]["wheels"], spec[which]["closure"]
		out[name] = {"axle": exported(at), "radius": tyre["radius"] / 1000, "loaded": tyre["loaded"] / 1000, "static": closure["static"] / 1000, "full": closure["full"] / 1000}
	return out


def motion():
	# How long each drive takes through its travel, and the gear's sequence
	# (web/src/game/gear.ts): the big doors open, the legs run together, the doors
	# shut behind them, the same both ways
	spec = gear.SPEC["motion"]["stroke"]
	return {"seconds": {"gear": spec["seconds"], **LAYOUT["surfaces"]["motion"]["value"]}, "gear": {way: {"doors": [0.0, 1.0], "nose": spec["legs"], "main": spec["legs"]} for way in ("up", "down")}}


def flown():
	# What the engine flies the boom by, all stowed: the gimbal's middle, the
	# nozzle's ball joint and its tip, the way the tube slides, the nozzle's
	# radius, how far each part goes, and the hoist's cable, from the belly to
	# its fitting on the mast
	limits, cable, spec = value("boom", "limits"), value("boom", "cable"), value("boom", "nozzle")
	return {
		"pivot": exported(boom.PIVOT), "ball": exported(boom.joint()), "nozzle": exported(boom.tip()), "direction": heading(boom.place(1, 0, 0) - boom.place(0, 0, 0)), "node": "boom_nozzle",
		"radius": round(spec["profile"][-1][1] * spec["length"] / 1000, 4),
		"limits": {"pitch": limits["pitch"], "roll": limits["roll"], "extend": [0, value("boom", "tube")["extension"] / 1000], "nozzle": [-limits["nozzle"], limits["nozzle"]], "rudder": limits["rudder"]},
		"cable": {"anchor": exported((cable["anchor"], 0, float(shape.KEEL(cable["anchor"])))), "fitting": exported(boom.fitting()), "node": "boom_mast", "length": cable["length"] / 1000, "radius": cable["radius"] / 1000},
	}


def lights():
	# Every lamp's place, the way it looks, its colour, its kind and the node it rides on
	out, mark = {}, painted.marked("lights")

	def lamp(name, at, look, colour, kind, node="body"):
		out[name] = {"position": exported(at), "direction": heading(look), "colour": colour, "kind": kind, "node": node}

	signals, slot = value("pod", "signals"), {k: v["value"] for k, v in FACTS["layout"]["exhaust"].items()}["lamp"]
	for port in (True, False):
		side, m = ("left", 1) if port else ("right", -1)
		nose = lambda y: np.array([float(shape.WING_FORE(y)), m * y, float(shape.FORE_HEIGHT(y))])
		lamp(f"position_{side}", nose(float(mark["lamp"])), (-1, m, 0), "red" if port else "green", "position", f"wing_outer_{side}")
		lamp(f"strobe_{side}", nose(float(mark["strobe"])), (-1, m, 0), "white", "strobe", f"wing_outer_{side}")
		body = Pod(port)
		z, r = body.circle(signals["at"][0])
		for flank in (1, -1):
			for k in range(3):   # the three lamps of a signal recess, top to bottom, looking aft at the receiver
				high = signals["fore"][1] + (signals["fore"][0] - signals["fore"][1]) * (k + 0.5) / 3
				out_ = math.sqrt(max(r * r - (high - z) ** 2, 0)) - signals["depth"] / 2
				lamp(f"pod_{side}_{'outer' if flank > 0 else 'inner'}_{k + 1}", body.working(signals["at"][0] + 12, flank * out_, high), body.along * [1, m, 1], ("red", "amber", "green")[k], "pod", f"pod_{side}")
	face = {k: v["value"] for k, v in FACTS["layout"]["exhaust"].items()}["face"]
	stern = face["at"] + (face["height"] - slot["height"]) * face["lean"] + 5
	lamp("position_tail", (stern, slot["half"] - slot["tall"], slot["height"]), (1, 0, 0), "white", "position")
	lamp("strobe_tail", (stern, slot["tall"] - slot["half"], slot["height"]), (1, 0, 0), "white", "strobe")
	for item in value("fittings", "crown"):
		if item["finish"] == "amber":
			lamp("beacon_upper", (item["at"], 0, crest(item["at"], 0, 1) + 105), (0, 0, 1), "red", "beacon")
	red = painted.marked("slots")["red"][0]   # the forward of the two red lamps on the belly's stripe
	lamp("beacon_lower", (sum(red[:2]) / 2, 0, crest(sum(red[:2]) / 2, 0, -1) - 10), (0, 0, -1), "red", "beacon")
	strips = value("fittings", "director_lights")
	for side, m in (("left", 1), ("right", -1)):
		s = sum(strips["at"]) / 2
		lamp(f"director_{side}", (s, m * strips["off"], crest(s, strips["off"], -1) - strips["proud"]), (0.5, 0, -1), "green", "director")
	return out


def landmarks(rig):
	# The corners marking.md names, as the build shapes them at rest, for the
	# photo match (../verify/photos.py): each with the node it rides on and, on a
	# wing, how far the bend carries it at 1 g
	out = {}

	def mark(name, at, node="body"):
		at = np.array(at, float)
		out[name] = {"at": exported(at), "node": node}
		if node.startswith(("wing_", *surfaces.KINDS)):
			own = at - np.array(rig[node][1], float)
			out[name]["morphs"] = {"flex": [round(float(b - a), 5) for a, b in zip(exported(own), exported(bent(own, node, rig)))]}

	mark("fin_tip_leading", (float(shape.fin_straight(shape.FIN_TIP)), 0, shape.FIN_TIP), "fin")   # where its edge would meet its top, without the corner's rounding
	mark("fin_tip_trailing", (float(shape.FIN_AFT(shape.FIN_TIP)), 0, shape.FIN_TIP), "rudder")
	face = {k: v["value"] for k, v in FACTS["layout"]["exhaust"].items()}["face"]
	mark("tailcone_end_top", (face["at"], 0, face["crown"]))
	strips = value("fittings", "director_lights")
	for side, m in (("left", 1), ("right", -1)):   # the middle of each end of the pilot director lights' housings: the fore one's lowest edge, the aft one's foot
		for end, s, proud in zip(("fore", "aft"), strips["at"], (strips["proud"], 0)):
			mark(f"director_{end}_{side}", (s, m * strips["off"], crest(s, strips["off"], -1) - proud))
	rail = value("fittings", "rail")
	for name, s in zip(("rail_fore", "rail_aft"), rail["at"]):
		mark(name, (s, 0, rail["height"]))
	for item in value("fittings", "crown"):   # each aerial on the crown, by its station: a blade's foot, the long dome's nose
		s = item["at"] - (item["size"][0] / 2 if item["kind"] == "dome" and item["size"][0] > 1000 else 0)
		mark(f"aerial_{item['at']}", (s, 0, float(shape.CROWN(s))))
	mark("boom_end", boom.place(43, 0, float(boom.BOTTOM(43))), "boom_mast")
	out["boom_nozzle_end"] = {"at": [round(v, 5) for v in points(rig)["boom"]["nozzle"]], "node": "boom_nozzle_yaw"}
	rudder = value("boom", "rudder")
	stowed, tyres = gear.assembled().stowed(), {k: leg["wheels"]["cap"] for k, leg in (("main", gear.MAIN), ("nose", gear.NOSE))}
	folded = lambda node, at: (stowed[node] @ np.append(np.array(at, float) * gear.FLIP, 1))[:3] * gear.FLIP   # a port or middle place on the hanging gear, where the model rests with it up
	for port in (True, False):
		side, m = ("left", 1) if port else ("right", -1)
		turned = lambda p: np.array(p, float) * [1, m, 1]
		(s0, y0, _), (s1, y1, _), (s2, y2, _) = (shape.tailplane(y, 0.0, 0) for y in (6000.0, 7000.0, 9600.0))
		tip = shape.tailplane(shape.TAILPLANE_TIP, 1.0, 0)
		out_, back = (s1 - s0) / (y1 - y0), (tip[1] - y2) / (tip[0] - s2)
		s = (s0 + out_ * (tip[1] - back * tip[0] - y0)) / (1 - out_ * back)   # where the leading edge's line meets the tip's, without the corner's rounding
		y = tip[1] - back * (tip[0] - s)
		mark(f"tailplane_tip_leading_{side}", turned((s, y, shape.tailplane(y, 0.0, 0)[2])), f"tailplane_{side}")
		mark(f"tailplane_tip_trailing_{side}", turned(tip), f"tailplane_{side}")
		aft, y, height = gear.MAIN["pivot"]["hanging"]
		for end, k in (("fore", 1), ("aft", -1)):   # the outer wheel's hub cap, the middle of its face
			lean = math.radians(gear.MAIN["pivot"]["pitch"])
			at = [aft - k * math.cos(lean) * gear.MAIN["wheels"]["apart"] / 2, y + gear.MAIN["wheels"]["twin"] / 2 + tyres["main"], height + k * math.sin(lean) * gear.MAIN["wheels"]["apart"] / 2]
			mark(f"gear_main_{end}_hub_{side}", turned(folded(f"gear_left_wheels_{end}", at)), f"gear_{side}_wheels_{end}")
		aft, height = gear.NOSE["hub"]["hanging"]
		mark(f"gear_nose_hub_{side}", folded("gear_nose_wheels", [aft, m * (gear.NOSE["wheels"]["twin"] / 2 + tyres["nose"]), height]), "gear_nose_wheels")
		for end, key in (("foot", "root"), ("tip", "tip")):
			for k, edge in enumerate(("leading", "trailing")):
				mark(f"winglet_{end}_{edge}_{side}", turned(shape.WINGLET[key][k]), f"wing_outer_{side}")
		for number, y in shape.TRACKS.items():
			end = LAYOUT["tracks"]["value"][str(number)]
			mark(f"track_{number}_end_{side}", turned((end["at"], y, end["middle"])), f"flap_track_{number}_{side}")   # the middle of its blunt end
		body = Pod(port)
		mark(f"pod_nose_{side}", body.working(0, 0, 0), f"pod_{side}")
		z, _ = body.circle(body.stern)
		mark(f"pod_tail_{side}", body.working(body.stern + value("pod", "dome"), 0, z), f"pod_{side}")   # the middle of its dome
		z, r = body.circle(141.4)
		mark(f"pod_shoulder_{side}", body.working(141.4, 0, z - r), f"pod_{side}")   # its fixed skin's front, behind the turbine, lowest
		edge, _ = opening(body)
		for end, s in (("fore", edge[0]), ("aft", edge[-1])):   # the hose tunnel's ends, seen from below and behind
			z, r = body.circle(s)
			mark(f"pod_tunnel_{end}_{side}", body.working(s, 0, z - r), f"pod_{side}")
		signals = value("pod", "signals")
		z, r = body.circle(sum(signals["at"]) / 2)
		for level, h in zip(("bottom", "top"), np.mean([signals["fore"], signals["aft"]], 0)):   # the signal recess in either flank, the middles of its lower and upper edges
			for flank, k in (("outer", 1), ("inner", -1)):
				mark(f"pod_recess_{flank}_{level}_{side}", body.working(sum(signals["at"]) / 2, k * math.sqrt(r**2 - (h - z) ** 2), h), f"pod_{side}")
		levels = np.array(value("pod", "pylon")["levels"], float)
		ahead, behind = shape.curved(levels[:, [0, 1]]), shape.curved(levels[:, [0, 2]])
		mark(f"pod_pylon_fore_low_{side}", body.working(float(ahead(430)), 0, 430), f"pod_{side}")   # where the pylon's leading edge meets the pod
		mark(f"pod_pylon_aft_low_{side}", body.working(float(behind(430)), 0, 430), f"pod_{side}")
		mark(f"pod_pylon_fore_top_{side}", body.working(float(ahead(960)), 0, 960), f"pod_{side}")   # and the wing, then the fairing's underside
		mark(f"pod_pylon_aft_top_{side}", body.working(float(behind(780)), 0, 780), f"pod_{side}")
		(end, lip), plug = value("engine", "core"), value("engine", "plug")
		mark(f"plug_tip_{side}", turned((plug[-1][0], shape.ENGINE["y"], -2605)), f"engine_{side}")
		mark(f"core_exit_bottom_{side}", turned((end, shape.ENGINE["y"], -2605 - lip)), f"engine_{side}")
		casing = value("engine", "casing")
		mark(f"core_seam_bottom_{side}", turned((casing["seams"][1], shape.ENGINE["y"], -2605 - casing["radii"][2])), f"engine_{side}")   # where the bare cowl ends on the dark nozzle: from behind and below it stands outside the exit
		for name, u, roll in (("inlet_inner", 0.0, -math.pi / 2), ("inlet_outer", 0.0, math.pi / 2), ("inlet_top", 0.0, 0.0), ("inlet_bottom", 0.0, math.pi), ("fan_exit_top", 1.0, 0.0), ("fan_exit_bottom", 1.0, math.pi)):
			mark(f"{name}_{side}", turned(shape.nacelle(u, roll)), f"{'reverser' if u else 'engine'}_{side}")
		for k, edge in enumerate(("fore", "aft")):
			mark(f"boom_rudder_tip_{edge}_{side}", turned(rudder["tip"][k]), f"boom_rudder_{side}")
	return out


def sheet(name, island, finish):
	# The sheet a face takes, None for one of the plain finishes. Each sheet a node wears is another draw, so but for the fuselage's, the inlets' and
	# the boom's own all of a node goes on one: a gear door's skin beside its back, what a flap uncovers and what a break lays open beside the wing's
	if finish in PLAIN:
		return None
	if name.startswith("gear_"):
		return "gear"
	if name.startswith(("wing_", "engine_", "reverser_", *surfaces.KINDS)) or island.startswith("wing_"):
		return "pods" if finish in ENGINES else "wings"   # what lines an inlet, close and finely marked, on the finest
	if name in ("fin", "tailplane_left", "tailplane_right", *tail.NODES):
		return "paint"
	if island.startswith(("well_", "door_")):
		return "gear"
	return "paint" if name == "body" and (finish == "torn" or island.split(".")[0] in AIRFRAME) else "pods"


def kin(name, island, finish):
	# The sheet whose fineness suits a face, whichever it is on: a break's and a small fitting's the pods', what is only seen uncovered the gear's
	if finish == "torn":
		return "pods"
	if uncovered(name, island, finish):
		return "gear"
	if name.startswith(("wing_", "engine_", "reverser_", *surfaces.KINDS)) or island.startswith("wing_"):
		return "pods" if finish in ENGINES else "wings"
	return "paint" if name.startswith("gear_") or name in ("body", "fin", "tailplane_left", "tailplane_right", *tail.NODES) and island.split(".")[0] in AIRFRAME else "pods"


def uncovered(name, island, finish):
	# Whether a face is only seen with the gear, the wing's surfaces and the reversers out: it is shaded as it stands then
	return finish != "torn" and (island.startswith(("well_", "door_")) or (name.startswith("gear_") and finish != "skin"))


def export(parts, rig, path, draft, folder, normals={}):
	# The nodes laid out under their joints, in flat colours by finish (a
	# draft) or wearing their painted sheets. normals: {node: each corner's}
	# for those already cut into triangles and shaded (thin.py)
	made, objects, corners, texel, dense = {}, {}, {}, {}, {}
	if not draft:
		for name, part in parts.items():
			for island, finish in set(zip(part.islands, part.finishes)):
				on = sheet(name, island, finish)
				if on:
					dense[on, island, finish] = max(dense.get((on, island, finish), 0), share(island, finish) * TEXEL[on] / TEXEL[kin(name, island, finish)])
		for name, size in SHEETS.items():
			corners[name], scale = sheets.layout(parts, lambda n, i, f, name=name: sheet(n, i, f) == name, lambda i, f, name=name: dense[name, i, f], size)
			texel[name] = 1000 / scale

	def material(name, colour, rough):
		if name not in made:
			m = made[name] = bpy.data.materials.new(name)
			m.use_nodes = True
			shader = m.node_tree.nodes["Principled BSDF"]
			shader.inputs["Base Color"].default_value = (*colour, 1)
			shader.inputs["Roughness"].default_value = rough
			if name == "glass":
				shader.inputs["Transmission Weight"].default_value = 1.0
				shader.inputs["IOR"].default_value = 1.49
			m.use_backface_culling = True
		return made[name]

	for name, part in parts.items():
		origin = np.array(rig[name][1], float) if name in rig else np.array([shape.ORIGIN, 0, 0])
		mesh = bpy.data.meshes.new(name)
		mesh.from_pydata((np.array(part.vertices) - metres(origin)).tolist(), [], part.faces)
		wears = []
		for island, finish in zip(part.islands, part.finishes):
			if finish in PLAIN:
				wears.append(material(PLAIN[finish], COLOURS[finish], painted.SURFACE["lens"][0]))
			elif draft:
				wears.append(material(finish, COLOURS[finish], painted.SURFACE[finish][0]))
			else:
				wears.append(material(sheet(name, island, finish), (0.5, 0.5, 0.5), 0.6))
		slots = sorted({m.name for m in wears})
		for n in slots:
			mesh.materials.append(made[n])
		uv = mesh.uv_layers.new(name="atlas")
		for k, (polygon, wear, smooth) in enumerate(zip(mesh.polygons, wears, part.smooth)):
			polygon.material_index = slots.index(wear.name)
			polygon.use_smooth = smooth
			if wear.name in corners:
				for loop, at in zip(polygon.loop_indices, corners[wear.name][name][k] / SHEETS[wear.name]):
					uv.data[loop].uv = at
		copies = mesh.attributes.new("copy", "INT", "FACE")
		copies.data.foreach_set("value", [int(c > 0) for c in part.copies])
		# lofts that meet share their ring, so the light runs on across it
		if name not in normals:
			bm = bmesh.new()
			bm.from_mesh(mesh)
			bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-5)
			bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
			lost = 1 - sum(f.calc_area() for f in bm.faces) / sum(p.area for p in mesh.polygons)
			if abs(lost) > 1e-5:   # two sheets back to back on the same corners would lose one
				raise RuntimeError(f"{name}: joining its lofts lost {lost:.4%} of its area")
			bm.to_mesh(mesh)
			bm.free()
		if mesh.validate(verbose=True):
			raise RuntimeError(f"{name}: the mesh had faces Blender finds invalid")
		if name in normals:
			thin.shade(mesh, name, normals[name])
		else:
			mesh.set_sharp_from_angle(angle=math.radians(32))
		panes = {k for k, n in enumerate(slots) if n == "window_glass"} if name not in normals else ()
		if panes:   # a pane is flat to its edge
			sides = {}
			for polygon in mesh.polygons:
				for edge in polygon.edge_keys:
					sides.setdefault(edge, set()).add(polygon.material_index in panes)
			for edge in mesh.edges:
				if len(sides.get(edge.key, ())) == 2:
					edge.use_edge_sharp = True
		thing = objects[name] = bpy.data.objects.new(name, mesh)
		bpy.context.scene.collection.objects.link(thing)
		print(f"{name}: {sum(len(p.vertices) - 2 for p in mesh.polygons)} triangles")
		if name.startswith(("wing_", *surfaces.KINDS)):   # the bend to 1 g
			thing.shape_key_add(name="Basis")
			key = thing.shape_key_add(name="flex")
			co = np.empty(len(mesh.vertices) * 3)
			mesh.vertices.foreach_get("co", co)
			co = co.reshape(-1, 3) * [-1000, 1000, 1000]
			key.data.foreach_set("co", (bent(co, name, rig) * [-0.001, 0.001, 0.001]).ravel())
			key.value = 0.0
		for bend, moved in tail.shapes(name).items():
			if bend == next(iter(tail.shapes(name))):
				thing.shape_key_add(name="Basis")
			key = thing.shape_key_add(name=bend)
			co = np.empty(len(mesh.vertices) * 3)
			mesh.vertices.foreach_get("co", co)
			at = np.array(rig[name][1], float)
			key.data.foreach_set("co", ((moved(co.reshape(-1, 3) * [-1000, 1000, 1000] + at) - at) * [-0.001, 0.001, 0.001]).ravel())
			key.value = 0.0
	for name in rig:   # the joints without faces of their own
		if name not in objects:
			objects[name] = bpy.data.objects.new(name, None)
			bpy.context.scene.collection.objects.link(objects[name])
	for name, thing in objects.items():
		_, origin, parent = rig.get(name, (None, (shape.ORIGIN, 0, 0), None))
		at = metres(np.array(origin, float))
		if parent:
			thing.parent = objects[parent]
			at = at - metres(np.array(rig[parent][1], float))
		thing.location = at
	bpy.context.view_layer.update()
	if not draft:
		dress(parts, objects, rig, corners, texel, dense, made, folder)
	for thing in objects.values():
		if thing.data:
			thing.data.attributes.remove(thing.data.attributes["copy"])
	bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, use_selection=False, export_apply=False, export_animations=False, export_extras=False, export_morph=True, export_morph_normal=False)


OPEN = 2.5     # metres the occlusion's rays go
SHADED = 2048  # texels across the baked occlusion


@contextlib.contextmanager
def posed(objects, rig, drives, apart=()):
	# The joints these drives turn, slide or bend, held there for a while, and
	# those nodes well away from what they cover
	before = {}
	for name in apart:
		before[name] = objects[name].matrix_basis.copy()
		objects[name].matrix_basis = Matrix.Translation((0, 0, -100)) @ objects[name].matrix_basis
	for name, (entry, _, _) in rig.items():
		if entry and entry["motion"] in ("rotate", "slide", "bend") and entry["drive"] in drives:
			thing, keys = objects[name], np.array(entry["keys"], float).T
			value, *slide = (float(np.interp(drives[entry["drive"]], keys[0], k)) for k in keys[1:])
			axis, direction = (Vector((v[0], -v[2], v[1])) for v in (entry["axis"], entry.get("direction", entry["axis"])))
			before[name] = thing.matrix_basis.copy()
			thing.matrix_basis = thing.matrix_basis @ {"rotate": Matrix.Rotation(value, 4, axis), "slide": Matrix.Translation(axis * value), "bend": Matrix.Translation(direction * (slide or [0])[0]) @ Matrix.Rotation(value, 4, axis)}[entry["motion"]]
	bpy.context.view_layer.update()
	yield
	for name, matrix in before.items():
		objects[name].matrix_basis = matrix
	bpy.context.view_layer.update()


def dress(parts, every, rig, corners, texel, dense, made, folder):
	# The sheets' colour and surface maps, onto their materials. dense: how dense each sheet's islands are laid on it, by finish
	objects = {name: every[name] for name in parts}
	things = list(objects.values())
	copies = {}
	for name, thing in objects.items():
		mesh = thing.data
		flags, starts = np.empty(len(mesh.polygons), np.int32), np.empty(len(mesh.polygons), np.int32)
		mesh.attributes["copy"].data.foreach_get("value", flags)
		mesh.polygons.foreach_get("loop_start", starts)
		totals = np.diff(np.append(starts, len(mesh.loops)))
		copies[name] = np.repeat(flags, totals).astype(np.float32)
	shades, skies = {}, {}
	# each face as it is seen: the skin with the gear, flaps and slats up and the doors shut, the gear, its bays and what the wing's surfaces uncover with all of it out
	out = {"gear.main": 1.0, "gear.nose": 1.0, "gear.doors": 0.5, **surfaces.OUT, **tail.OUT, "reverser.left": 1.0, "reverser.right": 1.0}
	kinds = {}     # {(its sheet, island, finish): whether it is one of those only seen uncovered}
	for name, part in parts.items():
		for island, finish in set(zip(part.islands, part.finishes)):
			late = uncovered(name, island, finish)
			if finish not in PLAIN and kinds.setdefault((sheet(name, island, finish), island, finish), late) != late:
				raise ValueError(f"{island}'s {finish} is seen both covered and only uncovered")
	for group, drives, shut in (("occlusion", {}, False), ("occlusion_down", out, True)):
		names = sorted({on for (on, _, _), late in kinds.items() if late == shut})
		with posed(every, rig, drives, ("apron_left", "apron_right") if drives else ()):
			key = cache.Key(group)
			key.meshes(things)
			key.add([OPEN, SHADED], *(np.vstack([q for rows in corners[n].values() for q in rows.values()]).astype(np.float32).tobytes() for n in names))
			key.code(sheets.occlusion)
			shades.update({(name, shut): shade for name, shade in cache.fetch(folder, group, key, things, lambda: sheets.occlusion(things, copies, names, SHADED, OPEN)).items()})
			skies[shut] = slivers.Sky(things, OPEN)
			for thing in things:      # Blender 5.0.1 goes on reading the given normals from memory it has freed once a cached bake's UVs are laid back
				thing.data.update()
	pods = {"left": Pod(True), "right": Pod(False)}
	panes = [pane(c)[0] * [1, side, 1] for c in PANES.values() for side in (1, -1)]
	paint = painted.Paint(COLOURS, panes, {side: opening(Pod(side == "left")) for side in ("left", "right")}, share, bays.seams())
	names = sorted(set(COLOURS) - set(PLAIN))
	place = Path(tempfile.mkdtemp())
	for name, size in SHEETS.items():
		where, finish, island, islands, face, owners = sheets.raster(parts, corners[name], names, size)
		number = {n: i for i, n in enumerate(islands)}
		isle = np.array([number[parts[n].islands[k]] for n, k in owners])
		covered = finish >= 0
		rows, columns = np.nonzero(covered)
		p = where[covered].astype(float)
		p = np.stack([shape.ORIGIN - p[:, 0] * 1000, p[:, 1] * 1000, p[:, 2] * 1000], -1)
		paint.share = lambda i, f, name=name: dense.get((name, i, f), share(i, f))
		colour, surface = paint.colours_of(p, finish[covered], names, island[covered], islands, texel[name], pods)
		at = rows * size + columns
		to, of = sheets.spread(covered)
		mean = (painted.encoded(colour.mean(0)) * 255 + 0.5).astype(np.uint8)
		image = np.empty((size * size, 3), np.uint8)
		image[:] = mean
		for a in range(0, len(at), 1 << 21):
			image[at[a : a + (1 << 21)]] = painted.encoded(colour[a : a + (1 << 21)]) * 255 + 0.5
		image[to] = image[of]
		sheen = np.empty((size * size, 3), np.uint8)
		sheen[:] = (255, 140, 0)
		late = np.array([[kinds.get((name, i, n), False) for n in names] for i in islands])[island[covered], finish[covered]]
		for shut in (False, True):   # the sky each sees, which the engine shades the light round it by
			if (late == shut).any():
				mine, baked = late == shut, sheets.baked(shades[name, shut], island)
				shade = slivers.Shade(shades[name, shut], baked, isle, owners, parts, corners[name], size, skies[shut])
				sheen[at[mine], 0] = np.clip(shade.at(rows[mine], columns[mine], island[covered][mine], face[covered][mine], where[covered][mine]), 0, 1) * 255 + 0.5
		sheen[at[finish[covered] == names.index("torn")], 0] = 140   # what a break lays open, which nothing sees while it is whole
		sheen[at, 1:] = surface * 255 + 0.5
		sheen[to] = sheen[of]
		half = sheen.reshape(size // 2, 2, size // 2, 2, 3).mean((1, 3)).astype(np.uint8)
		sheets.wear(made[name], sheets.picture(image.reshape(size, size, 3), place / f"kc30a_{name}.jpg", 91), sheets.picture(half, place / f"kc30a_{name}_surface.jpg", 88))
		print(f"{name}: painted, {covered.mean():.0%} of its texels", flush=True)
	if paint.unlaid():
		raise ValueError(f"charts no part wears, or only a corner of one: {paint.unlaid()}")


def cleaned(parts, rig, folder):
	# As few faces as look the same, and none that nobody can see: (the parts, each corner's normal)
	bends = [n for n in parts if n.startswith(("wing_", *surfaces.KINDS))]
	made = thin.thinned(parts, bends, [n for n in parts if tail.shapes(n)], folder)
	normals = {n: way for n, (_, way) in made.items()}
	parts = {n: part for n, (part, _) in made.items()}
	for name, keep in unseen.kept(parts, rig, metres, list(torn.SHEDS.values()), folder).items():
		if not tail.shapes(name):   # one that changes its shape is looked at in only one of them
			parts[name], normals[name] = unseen.left(parts[name], keep, normals[name])
	print(f"{sum(len(p.faces) for p in parts.values())} triangles left")
	return parts, normals


def main():
	flags = {f: f in ARGS for f in ("--draft", "--clean", "--whole")}   # flat colours; those colours on the cleaned shape; paint on every face there was, to hold the cleaned one to
	for f in flags:
		while f in ARGS:
			ARGS.remove(f)
	draft, folder = flags["--draft"], None
	if "--cache" in ARGS:
		i = ARGS.index("--cache")
		folder = Path(ARGS[i + 1])
		del ARGS[i : i + 2]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	parts, rig, normals = assemble(), joints(), {}
	if flags["--clean"] or not (draft or flags["--whole"]):
		parts, normals = cleaned(parts, rig, folder)
	export(parts, rig, ARGS[0], draft, folder, normals)
	if len(ARGS) > 1:
		document = {
			"frame": {"origin": {"station": shape.ORIGIN, "lateral": 0, "height": 0}},
			"joints": {name: entry for name, (entry, _, _) in sorted(rig.items()) if entry},
			"points": points(rig),
			"motion": motion(),
			"preview": {"azimuth": 30, "elevation": -8},      # degrees: where the flight setup pages picture it from, both pods and the boom in sight
			**measured("kc30a.json"),
		}
		Path(ARGS[1]).write_text(json.dumps(document, indent="\t") + "\n")
	if len(ARGS) > 2:
		Path(ARGS[2]).write_text(json.dumps({"landmarks": landmarks(rig)}, indent="\t") + "\n")


if __name__ == "__main__":
	main()
