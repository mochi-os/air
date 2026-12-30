# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Typhoon's undercarriage, drawn down as the photos show it (the wheels
# hanging, the oleos at full length) and stowed by its joints: the nose leg
# folds aft between the ducts, the main legs inboard into the belly.
# Wheels, axles, door corners and bays are triangulated from
# commons8e3f3157ea and flickr52055024731; what neither shows (the stays'
# ends, how the main legs shorten to fit, timing) is guessed.
import numpy as np

import airframe as A
import fittings
import mesh
import rig

SIDES = ((1, "right"), (-1, "left"))
NOSE = {"wheel": (5267.0, 0.0, -2358.0), "pivot": (5478.0, 0.0, -1030.0), "radius": 251.0, "width": 205.0}
MAIN = {"wheel": (9458.0, 2023.0, -2331.0), "pivot": (9430.0, 1868.0, -752.0), "radius": 384.0, "width": 262.0, "stowed": (9275.0, 604.0, -945.0), "strut": 1812.0}
ROOF = ([220, 540, 600, 640, 680, 700, 760, 900, 985, 1080, 1150, 1200, 1270, 1980], [-652, -649, -632, -617, -596, -585, -582, -590, -602, -640, -672, -672, -640, -640])     # the main bay's roof, close under the wing's upper skin and the duct, up beside the duct where the leg's links fold: out -> up
# The leg's door as it hangs open: its hinge's two ends, how far it turns, and the rod that ties it to the leg, on the leg and on the door
# (the hinge and the turn fitted to its open outline in dvids9117878, dvids5411819 and flickr52055024731, 13 mm at the median; the rod cast from
# commons8e3f3157ea, flickr19330034343 and dvids5411819; references/research/maindoors-2026-12-24)
HANG = {"hinge": ((9208.0, 1992.0, -880.0), (9652.0, 1990.0, -890.0)), "turn": 1.80, "leg": (9293.0, 1899.0, -1509.0), "door": (9227.0, 2086.0, -1524.0)}
STAY = {"foot": (9575.0, 1928.0, -1438.0), "knee": (9526.0, 1559.0, -1076.0), "root": (9476.0, 1189.0, -725.0)}     # the side stay's pins, from its two links' lines in commons8e3f3157ea; its root where the links fold inside the wing
JACK = {"foot": (9436.0, 1290.0, -785.0), "pin": (9562.0, 1774.0, -754.0)}     # the leg's jack, on its barrel's line in the same photo from both sides, set to clear the leg and the stay as they stow
LAMP = (9160.0, 1981.0, -1400.0)     # the landing lamp's face, on the leg's door (five photos)
STROKE = {"nose": 300.0, "main": 340.0}     # the oleos' travel, guessed from how far the parked photos stand below the flying ones
NOSE_DOOR = [(5372, 90), (5366, 0), (5372, -90), (5422, -192), (6944, -198), (6944, 178), (5432, 205)]
# Both doors' front and rear edges from the middle plane out, read shut from below in commons37c4f91293 (both sides), dvids5605044 (both sides) and
# round the open bay in commons8e3f3157ea, and open in four photos. They meet on one seam that runs along the body's side under the wing, at 1,065
# down, so that the leg's door ends in a lip that turns down there: the open photos' outlines, turned shut, lie on the built skin within 15 mm
SEAM = [(8980, 1036.4), (9050, 1032.6), (9100, 1031.8), (9200, 1031.9), (9300, 1033.6), (9400, 1037.1), (9500, 1039.4), (9590, 1042.1)]     # where the wing's underside, turned down, meets the body's side
BODY_FRONT = [(8843, 225), (8848, 760), (8856, 845), (8875, 900), (8900, 958), (8940, 1003), (8984, 1025), SEAM[0]]
BAY_REAR = [(9636, 242), (9680, 380), (9704, 700), (9696, 800), (9676, 880), (9646, 975), (9612, 1022)]     # the main bay's rear wall
BODY_REAR = [(9636, 242), (9640, 292), (9663, 330), (9678, 380), (9676, 800), (9666, 850), (9650, 910), (9626, 975), (9604, 1022), SEAM[-1]]
BODY_DOOR = BODY_REAR + [(s, y + 8) for s, y in SEAM[-2:0:-1]] + BODY_FRONT[::-1]     # its top edge laps up behind the leg door's, which swings clear of it the faster
BODY_HINGE = ((8843, 214, -1192), (9636, 218, -1194), -1.37)     # its ends and its turn, fitted to both doors' open outlines in the same four photos, 12 mm at the median
LEG_FRONT = [SEAM[0], (8966, 1060), (8962, 1095), (8980, 1150), (9020, 1200), (9042, 1285), (9063, 1405), (9082, 1530), (9107, 1650), (9133, 1778), (9153, 1910), (9162, 1988)]
LEG_REAR = [SEAM[-1], (9582, 1080), (9572, 1118), (9562, 1180), (9556, 1230), (9555, 1300), (9562, 1400), (9572, 1490), (9584, 1600), (9602, 1715), (9614, 1820), (9620, 1907), (9624, 1984)]
LEG_DOOR = LEG_REAR + LEG_FRONT[::-1] + SEAM[1:-1]
SKIN = ("paint",)


def plan(v):
	return np.asarray(v)[:, :2]


def convex(outline):
	# An outline that crosses any line of one distance out only twice, as few pieces that bulge everywhere as it takes: what cut() can work with
	q = np.asarray(outline, float)
	side = np.sign(q[:, 1].mean())
	n, first, last = len(q), int(np.argmin(q[:, 1] * side)), int(np.argmax(q[:, 1] * side))
	walk = lambda a, b, step: [q[(a + step * i) % n] for i in range((step * (b - a)) % n + 1)]
	one, two = walk(first, last, 1), walk(first, last, -1)
	for line in (one, two):     # each side starts and ends at its own corner of a level end
		while line[1][1] == line[0][1]:
			del line[0]
		while line[-2][1] == line[-1][1]:
			del line[-1]
	edge = lambda line, y: float(np.interp(y * side, [b * side for _, b in line], [a for a, _ in line]))
	knots = sorted({float(y) for y in q[:, 1]}, key=lambda y: y * side)
	def piece(a, b):
		inner = [y for y in knots if (y - a) * side > 1e-9 and (b - y) * side > 1e-9]
		r = np.array([(edge(line, y), y) for line, ys in ((one, [a, *inner, b]), (two, [b, *inner[::-1], a])) for y in ys])
		r = r[np.linalg.norm(r - np.roll(r, 1, 0), axis=1) > 1e-6]
		u = np.roll(r, -1, 0) - r
		w = np.roll(u, -1, 0)
		turn = u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]
		return r, (turn >= -1e-3).all() or (turn <= 1e-3).all()
	out, a = [], 0
	while a < len(knots) - 1:
		b = max(b for b in range(a + 1, len(knots)) if b == a + 1 or piece(knots[a], knots[b])[1])
		out.append(piece(knots[a], knots[b])[0])
		a = b
	return out


def below(finish, normal, middle):
	return finish in SKIN and normal[2] < 0.05




def opened(m, node, outline, name, body=True):
	# Takes an outline out of the belly's skin and the wing's as a door of its own; body: whether it holds any of the belly's
	q = np.asarray(outline, float)
	piece, wing = mesh.Part(), fittings.Wing(np.sign(q[:, 1].mean()) or 1)
	for home in (*(["airframe"] if body else []), *(["wing_right" if q[:, 1].mean() > 0 else "wing_left"] if abs(q[:, 1]).max() > 1100 else [])):
		for part in convex(q):
			mesh.merge(piece, mesh.cut(m.part(home), part, plan, lambda f, n, c: f in SKIN and n[2] < 0.3 and c[2] < (wing.under(c[0], c[1]) + 20 if home == "airframe" and abs(c[1]) > 960 else -800), spare=True))
	if not piece.faces:
		raise ValueError(f"{name}: no skin inside its outline")
	mesh.sew(piece, 0.7)     # where two of the skin's sheets meet in it, before its thickness walls them apart
	edges = mesh.rim(piece, 0.05)
	mesh.plate(mesh.whole(piece, name), name, 9.0, "bay", "bay")
	mesh.merge(m.part(node), piece)
	return edges


def ceiling(s, y):
	# The main bay's roof, held under the wing's upper skin where that falls toward the trailing edge
	s, out = np.broadcast_arrays(np.asarray(s, float), np.clip(np.abs(np.asarray(y, float)), 220, 1980))
	rows = [A.wing(np.full(401, max(v, 1020.0)), np.linspace(0, 1, 401), 1) for v in out.ravel()]
	skin = np.array([np.interp(v, p[:, 0], p[:, 2]) for v, p in zip(s.ravel(), rows)]).reshape(s.shape)
	return np.minimum(np.interp(out, *ROOF), np.where(out > 955, skin - 2, 1e9))     # which begins at the body's side


def skirted(m, name, edges, line, low, finish):
	# What closes the slit between the skin's cut edge and a bay's walls: a strip that rises from the edge itself past the walls'
	# foot, dark rubber at the skin, or, where the bay reaches further aft than its door, back to them. edges: the loops the
	# cut left, line and low: the walls' foot, in plan and in place
	a, b = line, np.roll(line, -1, 0)
	along = b - a
	def off(p):     # how far a place stands from the walls in plan
		t = np.clip(((p[:, None] - a) * along).sum(2) / (along * along).sum(1), 0, 1)
		return np.linalg.norm(a + along * t[..., None] - p[:, None], axis=2).min(1)
	square = np.stack([-along[:, 1], along[:, 0]], -1) / np.maximum(np.linalg.norm(along, axis=1, keepdims=True), 1e-9)
	square *= np.where(((line.mean(0) - a) * square).sum(1, keepdims=True) < 0, -1, 1)
	def inward(p):     # the way into the bay from the wall nearest each place
		t = np.clip(((p[:, None, :2] - a) * along).sum(2) / (along * along).sum(1), 0, 1)
		return square[np.linalg.norm(a + along * t[..., None] - p[:, None, :2], axis=2).argmin(1)]
	doors = fittings.Skin(m, [n for n in m.parts if n.startswith("gear") and "_door" in n and m.parts[n].faces], finishes=SKIN)
	runs = []
	for loop in edges:
		p = np.asarray(loop, float)
		following = np.roll(p, -1, 0)
		between = (p[:, :2] + following[:, :2]) / 2
		across = (following - p)[:, :2] / np.maximum(np.linalg.norm((following - p)[:, :2], axis=1, keepdims=True), 1e-9)
		on = (off(between) < 16) | ((off(between) < 80) & (inward(between)[:, 0] < -0.9) & (np.abs(across[:, 1]) > 0.8))
		if on.all():
			runs.append(np.vstack([p, p[:1]]))
			continue
		first = int(np.argmin(on))     # start from an edge that is not one of the bay's
		run = []
		for i in np.roll(np.arange(len(p)), -first):
			if on[i]:
				run = run or [p[i]]
				run.append(following[i])
			elif run:
				runs.append(np.array(run))
				run = []
		if run:
			runs.append(np.array(run))
	def raised(run):     # the lip's foot, its bend and its top
		reach = np.linalg.norm(run[:, None, :2] - low[None, :, :2], axis=2)
		over = np.maximum(np.where(reach < 60, low[None, :, 2], -1e9).max(1), run[:, 2]) + 14
		clear = np.column_stack([run[:, :2] + inward(run) * 1.5, run[:, 2]])     # just inside the walls it stands against
		t = np.clip(((run[:, None, :2] - a) * along).sum(2) / (along * along).sum(1), 0, 1)     # its top goes back through a wall that stands behind it, or in to one before it
		at = a + along * t[..., None]
		near = at[np.arange(len(run)), np.linalg.norm(at - run[:, None, :2], axis=2).argmin(1)]
		behind = ((run[:, :2] - near) * inward(run)).sum(1)
		back = np.where(behind > 16, behind + 5, np.where(behind > -1, behind + 3.5, behind))[:, None] * inward(run)
		shut = np.nan_to_num(doors.meet(np.column_stack([clear[:, :2], np.full(len(run), -3000.0)]), (0, 0, 1.0))[0][:, 2], nan=-1e9, posinf=-1e9, neginf=-1e9)
		clear[:, 2] = np.where(np.abs(shut - run[:, 2]) < 40, np.maximum(shut + 3, run[:, 2] + 8), run[:, 2] + 8)     # over the shut door, where its skin climbs steeply from its edge
		return [run, clear, np.column_stack([clear[:, :2] - back, np.maximum(over, clear[:, 2] + 1)])]
	for k, run in enumerate(runs):
		foot, _, top = raised(run)     # where its height jumps, short steps: a twisted face and its other side fold along different diagonals
		change = np.diff(top, axis=0) - np.diff(foot, axis=0)
		parts = np.where(np.linalg.norm(change, axis=1) > 6, np.ceil(np.linalg.norm(np.diff(run, axis=0), axis=1) / 3), 1).astype(int)
		run = np.vstack([*[a + (b - a) * np.linspace(0, 1, n + 1)[:-1, None] for a, b, n in zip(run, run[1:], np.maximum(parts, 1))], run[-1:]])
		rows = raised(run)
		m.loft("airframe", f"{name}.lip.{k}", np.array(rows), lambda i, j: ("seal", finish)[i], inside=(line[:, 0].mean(), line[:, 1].mean(), run[:, 2].mean()), inward=True, smooth=False)
		outer = np.array(rows)     # its other side, seen past the open corners, one with it along its foot and its top
		outer[1, :, :2] -= inward(run)
		m.loft("airframe", f"{name}.lip.back.{k}", outer, lambda i, j: ("seal", finish)[i], inside=(line[:, 0].mean(), line[:, 1].mean(), run[:, 2].mean()), smooth=False)
		if len(run) > 1 and np.linalg.norm(run[0] - run[-1]) > 1:
			for e, beside in ((0, 1), (-1, -2)):     # and its cut ends
				m.loft("airframe", f"{name}.lip.end.{k}.{e % 2}", np.stack([np.array(rows)[:, e], outer[:, e]], 1), lambda i, j: ("seal", finish)[i], facing=run[e] - run[beside], smooth=False)


def well(m, name, outline, foot, top, finish="bay", inner=0.0, shaded=9e9, aft=0.0, edges=(), knots=()):
	# A bay's walls and roof above its outline: foot(points) -> where the walls start, under the skin;
	# inner: how far its wall beside the middle plane leans inboard above the door; shaded: the station its walls are dark behind;
	# aft: how far its rear wall leans back above the skin, round the tyre; edges: the loops the cut in the skin left;
	# knots: where across the bay its roof turns
	q = np.asarray(outline, float)
	n = len(q)
	middle = q.mean(0)
	turn = np.sign(sum(np.cross(np.append(q[i] - middle, 0), np.append(q[(i + 1) % n] - middle, 0))[2] for i in range(n)))
	line = []
	for i in range(n):   # points close enough along each side to follow the skin
		a, b = q[i], q[(i + 1) % n]
		for t in np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / (30 if edges else 90)) + 1))[:-1]:
			line.append(a + (b - a) * t)
	line = np.array(line)
	out = line - middle
	beside, _ = fittings.Skin(m, ["airframe", "wing_right", "wing_left"], finishes=SKIN).meet(np.column_stack([line + out / np.linalg.norm(out, axis=1, keepdims=True) * 7, np.full(len(line), -3000.0)]), (0, 0, 1.0))
	guess = foot(line)
	z = np.where(np.abs(beside[:, 2] - guess) < (130 if edges else 60), beside[:, 2], guess)     # from just inside the skin beside it
	if edges:     # or from the cut edge itself
		rim = np.vstack(edges)
		reach = np.linalg.norm(line[:, None] - rim[None, :, :2], axis=2)
		z = np.where(reach.min(1) < 60, np.where(reach < np.maximum(reach.min(1, keepdims=True) + 6, 24), rim[None, :, 2], -1e9).max(1), z)
	low = np.column_stack([line, z + 9])
	if edges:
		skirted(m, name, edges, line, low, finish)
	high = np.column_stack([line, top(line) if callable(top) else np.full(len(line), float(top))])
	middle_ = low + (high - low) * 0.5
	for ring in (middle_, high):
		ring[:, 1] -= np.sign(middle[1]) * inner * (np.abs(line[:, 1]) < np.abs(q[:, 1]).min() + 24)
		ring[:, 0] += aft * np.clip((line[:, 0] - q[:, 0].max() + 90) / 80, 0, 1)
	m.loft("airframe", f"{name}.walls", np.array([low, middle_, high]), lambda i, j: "dark" if line[j][0] > shaded else finish, closed=True, inside=(middle[0], middle[1], low[:, 2].mean()), inward=True, smooth=False)
	if not callable(top) or aft:
		crown = np.array([middle[0], middle[1], float(np.asarray(top(middle[None])).ravel()[0])]) if callable(top) else None     # its middle as high as the bay is there, or it sags onto the tyre
		return m.cap("airframe", f"{name}.roof", high, finish, (middle[0], middle[1], high[:, 2].max() + 500), middle=crown)
	rows = []     # a roof whose height changes across the bay, in rows from its front wall to its rear one
	first, last = high[:, 1].min() + 0.5, high[:, 1].max() - 0.5
	corners = np.concatenate([high[:, 1] - 0.5, high[:, 1] + 0.5, np.asarray(knots, float) * np.sign(middle[1])])
	for y in np.unique(np.round(np.concatenate([np.linspace(first, last, 40), corners[(corners > first) & (corners < last)]]), 1)):
		a, b = high, np.roll(high, -1, 0)
		k = (a[:, 1] - y) * (b[:, 1] - y) < 0
		s = a[k, 0] + (b[k, 0] - a[k, 0]) * (y - a[k, 1]) / (b[k, 1] - a[k, 1])
		p = np.column_stack([np.linspace(s.min(), s.max(), 5), np.full(5, y)])
		rows.append(np.column_stack([p, top(p)]))
	m.loft("airframe", f"{name}.roof", np.array(rows), finish, facing=(0, 0, -1), smooth=False)


def tyre(m, node, middle, radius, width, rim, name, out, dish_="wheel"):
	# A wheel about a level axle: the tyre's round shoulders and tread, its rim's dish on either side
	w, r = width / 2, radius
	profile = [(-0.62, rim), (-0.80, rim + 10), (-0.97, rim + (r - rim) * 0.36), (-1.0, rim + (r - rim) * 0.58), (-0.93, rim + (r - rim) * 0.80), (-0.76, r - 8), (-0.55, r - 1), *[(k + d, r - deep) for k in (-0.42, -0.14, 0.14, 0.42) for d, deep in ((-0.028, 0), (-0.02, 6), (0.02, 6), (0.028, 0))], (0.55, r - 1), (0.76, r - 8), (0.93, rim + (r - rim) * 0.80), (1.0, rim + (r - rim) * 0.58), (0.97, rim + (r - rim) * 0.36), (0.80, rim + 10), (0.62, rim)]
	a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
	ring = lambda y, q: np.stack([middle[0] + q * np.sin(a), np.full(48, middle[1] + y), middle[2] + q * np.cos(a)], -1)
	m.loft(node, f"{name}.tyre", [ring(k * w, q) for k, q in profile], "tyre", closed=True)
	for side in (-1, 1):
		deep = 0.30 if side == out else 0.12
		dish = [(0.62, rim), (0.66, rim - 6), (0.62, rim - 14), (deep + 0.12, rim * 0.72), (deep, rim * 0.52), (deep + 0.06, rim * 0.42), (deep + 0.16, rim * 0.38), (deep + 0.18, 1.0)]
		m.loft(node, f"{name}.rim.{side}", [ring(side * k * w, q) for k, q in dish], lambda i, j: "wheel" if i < 2 or (side == out and i == 3) else dish_, closed=True, facing=(0, side, 0))
		for i in range(9):
			t = 2 * np.pi * i / 9
			at = np.array([middle[0] + rim * 0.62 * np.sin(t), middle[1] + side * (deep + 0.07) * w, middle[2] + rim * 0.62 * np.cos(t)])
			m.tube(node, f"{name}.bolt.{side}", [at, at + [0, side * 9, 0]], 8, "steel", columns=6, copy=i)


def folding(joints, leg, ends, bend, axis, first, second, drive):
	# Keys for a stay's two links: `ends` its pins on the airframe and on the leg with the leg down; the links stay in the plane square to `axis`
	a, b = (np.asarray(v, float) for v in ends)
	joint = joints[leg]
	keys = joint["keys"]
	pin = np.asarray(joint["at"], float)
	rows, lower = [], []
	down = keys[-1][1]
	knee = rig.elbow(a, b, first, second, axis, bend)
	u, v = knee - a, b - knee
	turn = lambda p, q: float(np.arctan2(np.cross(p, q) @ (axis / np.linalg.norm(axis)), p @ q - (p @ axis) * (q @ axis) / (axis @ axis)))
	for t, out in keys:
		r = rig.turning(joint["axis"], out - down)
		there = pin + r @ (b - pin)
		k = rig.elbow(a, there, first, second, axis, bend)
		rows.append([t, turn(u, k - a)])
		lower.append([t, turn(v, there - k)])
	for q in (rows, lower):
		angles = np.unwrap([x[1] for x in q])
		for x, value in zip(q, angles):
			x[1] = round(float(value), 5)
	return knee, rows, [[t, round(l - u_, 5)] for (t, l), (_, u_) in zip(lower, rows)]


def nose(m):
	pivot, wheel = np.array(NOSE["pivot"]), np.array(NOSE["wheel"])
	edges = opened(m, "gear_nose_door", NOSE_DOOR, "nose.door")
	hinge = np.array([5422, -196, -1136.0]), np.array([6944, -202, -1169.0])
	m.joint("gear_nose_door", hinge[0], None, "rotate", hinge[0] - hinge[1], "gear.nose", rig.early(1.83), built=0.0)
	hole = [(6944, 178), (6944, -192), (7008, -184), (7078, -120), (7072, 124)]
	edges += mesh.rim(mesh.cut(m.part("airframe"), np.array(hole, float), plan, lambda f, n, c: below(f, n, c) and c[2] < -900), 0.05)
	outline = [(5372, 90), (5366, 0), (5372, -90), (5422, -192), (7008, -190), (7078, -120), (7072, 124), (6980, 178), (5432, 205)]
	keel = lambda q: np.interp(q[:, 0], [5366, 5435, 6944, 7077], [-1124, -1130, -1163, -1165])
	well(m, "nose.bay", outline, keel, lambda q: np.interp(q[:, 0], [5366, 5700, 6300, 7078], [-800, -680, -555, -555]), shaded=6900, aft=70.0, edges=edges)     # an open slot in the skin behind the door shows the tyre in the dark
	for s in (5700, 6090, 6330, 6560, 6740):   # frames across the bay's sides
		for side in (-1, 1):
			m.box("airframe", f"nose.frame.{s}.{side}", (s, side * 182, -890), (9, 14, 240), "bay")
	for z, r in ((-820, 13), (-860, 9), (-760, 16)):
		m.tube("airframe", f"nose.pipe.{z}", [(5480, 172, z), (6200, 174, z + 50), (6950, 168, z + 130)], r, "pipe", columns=8)
	# the leg: swings aft and up about its pivot, its case raked behind it
	strut = "gear_nose_strut"
	down = wheel - pivot
	reach = np.hypot(down[0], down[2])
	home = np.array([pivot[0] + np.sqrt(reach ** 2 - 195.0 ** 2), 0, pivot[2] + 195.0])
	swing = np.arccos(np.clip(down @ (home - pivot) / reach ** 2, -1, 1))
	m.joint(strut, pivot, None, "rotate", (0, 1, 0), "gear.nose", rig.late(float(swing)), built=1.0)
	# Its axis, its pins and its widths from six side photos, 10 mm apart, and two close ones (references/research/noseleg-2026-12-24)
	low = np.array([5290.0, 0, -2000.0])     # the piston's foot
	along = np.array([-0.165, 0, -1.0])
	along /= np.linalg.norm(along)
	fore = np.array([along[2], 0, -along[0]])     # square to the leg, forward
	at = lambda z, f=0.0, y=0.0: low + along * ((z - low[2]) / along[2]) + fore * f + [0, y, 0]
	square = [fore, (0, 1, 0), along]
	m.tube(strut, "nose.trunnion", [pivot - [0, 196, 0], pivot + [0, 196, 0]], 40, "gear", columns=18)     # its ends in the bay's walls
	for side in (-1, 1):
		m.tube(strut, "nose.trunnion.end", [pivot + [0, side * 128, 0], pivot + [0, side * 160, 0]], 54, "gear", columns=18, copy=0 if side < 0 else 1)
	# its case: flat-sided, spread at the top into the trunnion's arms, down to the block that steers it
	def section(z, half, ahead, behind, power, columns=36):
		k = np.linspace(0, 2 * np.pi, columns, endpoint=False)
		c, s = np.cos(k), np.sin(k)
		return np.array([at(z, (ahead + behind) / 2 * np.sign(u) * abs(u) ** (2 / power) + (ahead - behind) / 2, half * np.sign(v) * abs(v) ** (2 / power)) for u, v in zip(c, s)])
	case = [section(*q) for q in ((-1012, 128, 30, 60, 3.0), (-1024, 146, 44, 74, 3.6), (-1075, 146, 48, 74, 4.0), (-1130, 112, 56, 66, 4.2), (-1185, 72, 60, 58, 4.4), (-1225, 60, 61, 57, 4.6), (-1290, 59, 60, 56, 4.6), (-1400, 59, 50, 48, 4.4), (-1470, 60, 49, 48, 4.2), (-1520, 62, 50, 50, 4.0))]
	m.loft(strut, "nose.case", np.array(case), "gear", closed=True)
	m.cap(strut, "nose.case.top", case[0], "gear", at(-1100))
	# the ear the case spreads into ahead, close under the skin
	ear = [at(z, f) for z, f in ((-1296, 52), (-1262, 60), (-1238, 70), (-1216, 80), (-1204, 84), (-1190, 82), (-1165, 69), (-1145, 55), (-1110, 46))]
	web(m, strut, "nose.ear", ear, (0, 1, 0), 44, "gear")
	block = [section(*q) for q in ((-1506, 74, 54, 54, 5), (-1512, 86, 62, 62, 5), (-1584, 86, 62, 62, 5), (-1590, 76, 56, 56, 5))]
	m.loft(strut, "nose.block", np.array(block), "gear", closed=True)
	for ring, inside in ((block[0], -1540), (block[-1], -1540)):
		m.cap(strut, f"nose.block.end.{int(ring[0, 2])}", ring, "gear", at(inside))
	m.tube(strut, "nose.flange", [at(z) for z in (-1586, -1590, -1604, -1608)], [84, 96, 96, 88], "gear", columns=30)
	# the steering: a jack across the front of the block, its plate and bolts; the arched frame above it, with what shows through
	m.box(strut, "nose.steer.block", at(-1549, 74), (18, 58, 38), "gear", axes=square, bevel=8)
	for side in (-1, 1):
		m.tube(strut, "nose.steer", [at(-1549, 72, side * q) for q in (52, 84, 86, 98, 100, 172, 173, 184)], [31, 31, 34, 34, 26, 26, 29, 29], "gear", columns=20, copy=0 if side < 0 else 1)
		m.tube(strut, "nose.steer.bolt", [at(-1547, 88, side * 19), at(-1547, 97, side * 19)], 12, "steel", columns=8, copy=0 if side < 0 else 1)
		for z in (-1519, -1579):
			m.tube(strut, f"nose.steer.stud.{-z}", [at(z, 60, side * 70), at(z, 70, side * 70)], 7, "steel", columns=8, copy=0 if side < 0 else 1)
	loop = lambda half, foot, top: [(half, foot), *[(half * np.cos(v), top - half + half * np.sin(v)) for v in np.linspace(0, np.pi, 13)], (-half, foot)]
	outer, inner = loop(47.0, -1512.0, -1376.0), loop(33.0, -1446.0, -1390.0)
	turn_ = lambda line, f: np.array([at(z, f, y) for y, z in line])
	m.loft(strut, "nose.arch", np.array([turn_(outer, 44), turn_(outer, 78), turn_(inner, 78), turn_(inner, 44)]), "gear", closed=True, smooth=False)
	m.box(strut, "nose.arch.stem", at(-1416, 54), (9, 7, 26), "gear", axes=square)
	m.box(strut, "nose.arch.bar", at(-1424, 55), (9, 24, 7), "gear", axes=square)
	for side in (-1, 1):
		m.box(strut, "nose.arch.lug", at(-1482, 84, side * 40), (22, 10, 20), "gear", axes=square, bevel=8)
	m.tube(strut, "nose.arch.pin", [at(-1482, 90, y) for y in (-56, -30, -29, 29, 30, 56)], [9, 9, 13, 13, 9, 9], "steel", columns=12)
	turn = m.joint("gear_nose_steering", at(-1640), strut, "rotate", -along, "steering", [[-np.pi, -np.pi], [np.pi, np.pi]])
	m.tube(turn, "nose.collar", [at(z) for z in (-1608, -1612, -1640, -1648, -1664, -1668)], [76, 84, 84, 62, 62, 52], "gear", columns=30)
	beam(m, turn, "nose.collar.arm", at(-1636, -20, 44), np.array([5448.0, 64, -1662]), 24, 24, np.array([0, 1.0, 0]))
	m.tube(turn, "nose.collar.arm.pin", [np.array([5448.0, 64, -1662]) + along * q for q in (-20, 20)], 10, "steel", columns=10)
	m.box(turn, "nose.collar.lug", at(-1632, -88), (24, 26, 14), "gear", axes=square, bevel=6)
	for side in (-1, 1):
		m.box(turn, "nose.link.lug", at(-1628, 66, side * 52), (28, 9, 22), "gear", axes=square, bevel=7)
	slide = m.joint("gear_nose_oleo", at(-1640), turn, "slide", -along, "oleo.nose", [[0, 0], [1, 1000]])
	m.tube(slide, "nose.piston", [at(-1360), at(-2012)], 36, "oleo", columns=26)
	m.tube(slide, "nose.foot", [at(z) for z in (-1997, -2004, -2064, -2074)], [46, 55, 55, 44], "gear", columns=22)
	# where a tow bar takes hold: two plates behind the foot and the pin through them
	for z in (-2030, -2070):
		m.box(slide, f"nose.tow.{-z}", at(z, -70), (34, 24, 6), "gear", axes=square)
	m.box(slide, "nose.tow.web", at(-2050, -58), (8, 24, 20), "gear", axes=square)
	m.tube(slide, "nose.tow.pin", [at(-2020, -88), at(-2080, -88)], 9, "gear", columns=12)
	# the fork: one arm, on the starboard side, out from the foot and down to the axle
	path = fittings.smooth([(5284, 6, -2034), (5283, 58, -2044), (5281, 104, -2076), (5276, 134, -2140), (5271, 141, -2215), (5268, 139, -2296), (5267, 136, -2358)], 22, closed=False)
	rows = []
	for i, p in enumerate(path):
		t = i / (len(path) - 1)
		way = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
		way /= np.linalg.norm(way)
		out = np.cross(way, [1.0, 0, 0])
		out /= np.linalg.norm(out)
		ahead = np.cross(out, way)
		a_, b_ = np.interp(t, [0, 0.3, 0.6, 0.9, 1], [40, 42, 35, 31, 34]), np.interp(t, [0, 0.3, 0.7, 1], [34, 27, 21, 17])
		rows.append([p + ahead * a_ * np.sign(np.cos(v)) * abs(np.cos(v)) ** 0.6 + out * b_ * np.sign(np.sin(v)) * abs(np.sin(v)) ** 0.6 for v in np.linspace(0, 2 * np.pi, 20, endpoint=False)])
	m.loft(slide, "nose.fork", np.array(rows), "gear", closed=True)
	m.cap(slide, "nose.fork.end", rows[-1], "gear", rows[-2][0])
	m.tube(slide, "nose.axle", [wheel + [0, y, 0] for y in (168, 162, 112, 110, -76, -82)], [32, 42, 42, 28, 28, 18], "gear", columns=20)
	spin = m.joint("gear_nose_wheel", wheel, slide, "rotate", (0, -1, 0), "wheel.nose", [[-np.pi, -np.pi], [np.pi, np.pi]])
	tyre(m, spin, wheel, NOSE["radius"], NOSE["width"], 108.0, "nose", 1, "hub")
	# torque links ahead of the piston, folding as it slides
	links(m, "nose", turn, slide, np.array([5276.0, 0, -1626.0]), np.array([5217.0, 0, -2038.0]), 224, 217, (0, 1, 0), 1, along, STROKE["nose"], "oleo.nose", ((116, 52), (0.42, 22)), ((44, 116), (0.66, 20)))
	for side in (-1, 1):
		m.box(slide, "nose.link.foot", at(-2036, 62, side * 52), (26, 9, 20), "gear", axes=square, bevel=6)
	# the drag stay behind the leg, a jack that draws it up and aft, in the jet's own middle; the two plates that take its eye
	pin = np.array([5600.0, 0, -1354.0])
	plate = [(5458, 0, -1290), (5520, 0, -1300), (5604, 0, -1326), (5626, 0, -1340), (5628, 0, -1362), (5612, 0, -1380), (5560, 0, -1412), (5450, 0, -1468)]
	for side in (-1, 1):
		web(m, strut, f"nose.stay.plate.{'left' if side < 0 else 'right'}", np.array(plate, float) + [0, side * 38, 0], (0, 1, 0), 12, "gear")
		m.tube(strut, "nose.stay.boss", [np.array([5509.0, side * q, -1358]) for q in (30, 49)], 20, "cable", columns=16, copy=0 if side < 0 else 1)
		m.tube(strut, "nose.stay.bolt", [np.array([5528.0, side * q, -1404]) for q in (30, 50)], 9, "steel", columns=8, copy=0 if side < 0 else 1)
	m.tube(strut, "nose.stay.pin", [pin - [0, 50, 0], pin + [0, 50, 0]], 13, "steel", columns=14)
	jack(m, "nose", strut, np.array([6500.0, 0, -677.0]), pin, np.array([0, 1.0, 0]), "gear.nose", 640, 30, 22)
	way = (np.array([6500.0, 0, -677.0]) - pin) / np.linalg.norm(np.array([6500.0, 0, -677.0]) - pin)
	m.tube("gear_nose_jack_rod", "nose.jack.fork", [pin + way * q for q in (10, 24, 66, 72)], [20, 27, 27, 23], "gear", columns=18)
	# a thin rod from the case's starboard shoulder up into the bay
	shoulder = np.array([5440.0, 64, -1224])
	m.tube(strut, "nose.shoulder", [shoulder - [0, 8, 0], shoulder + [0, 6, 0]], 24, "gear", columns=18)
	m.tube(strut, "nose.shoulder.bolt", [shoulder + [0, 6, 0], shoulder + [0, 14, 0]], 12, "steel", columns=8)
	m.tube(strut, "nose.shoulder.rod", [shoulder + [18, 0, 7.3], shoulder + [262, 0, 106]], 9, "oleo", columns=10)
	# the strap round the case, the hoses down behind it and round its front, two capped couplings at its head
	strap = section(-1291, 62, 63, 59, 4.6)
	m.tube(strut, "nose.strap", np.concatenate([strap, strap[:2]]), 6, "cable", columns=6)
	for y, r, bend in ((46, 8, 14), (64, 6, 4)):
		m.tube(strut, f"nose.hose.{y}", fittings.smooth([at(-1150, -72, y - 20), at(-1240, -84 - bend, y - 6), at(-1330, -72, y + 14), at(-1440, -66, y + 16), at(-1540, -76, y + 10), at(-1602, -92, y)], 14, closed=False), r, "pipe", columns=8)
		m.tube(strut, f"nose.hose.end.{y}", [at(-1560, -80, y + 7), at(-1604, -92, y)], r + 5, "steel", columns=10)
	m.tube(strut, "nose.wire", fittings.smooth([at(-1330, -30, 62), at(-1318, 24, 66), at(-1326, 62, 44), at(-1352, 66, 36), at(-1400, 58, 56), at(-1440, 40, 70)], 16, closed=False), 5, "cable", columns=6)
	m.box(strut, "nose.wire.box", at(-1452, 22, 70), (16, 12, 18), "cable", axes=square, bevel=4)
	for y in (2, 26):
		m.tube(strut, f"nose.coupling.{y}", [at(z, f, y) for z, f in ((-1130, 46), (-1160, 66), (-1176, 73), (-1205, 74), (-1207, 74), (-1222, 74), (-1224, 74), (-1238, 74))], [5, 5, 5, 5, 8, 8, 6, 6], "steel", columns=10)
	m.box(strut, "nose.coupling.plate", at(-1168, 70, 14), (18, 22, 5), "gear", axes=square)
	clutter(m, "nose", lambda s, y: float(np.interp(s, [5366, 5700, 6300, 7078], [-800, -680, -555, -555])), (5620, 6960), (-150, 150), 26, 5, swept(m, [n for n in m.parts if n.startswith("gear_nose") and m.parts[n].faces], ((5300, -210), (7200, 210))))


def jack(m, name, strut, foot, pin, axis, drive, body, thick, thin, neck=40.0, built=1.0):
	# A jack from a foot on the airframe to a pin on a part drawn at one end of its drive: its body turns about the foot, its rod slides
	axis = np.asarray(axis, float)
	joint = m.joints[strut]
	hinge, down = np.asarray(joint["at"], float), joint["keys"][-1 if built else 0][1]
	first = pin - foot
	course = [(t, hinge + rig.turning(joint["axis"], out - down) @ (pin - hinge) - foot) for t, out in joint["keys"]]
	turned = np.cross(first, max((v for _, v in course), key=lambda v: np.linalg.norm(v - first)))     # it may lie across the leg's own axis: turned in the plane of its two ends
	turned = turned / np.linalg.norm(turned) * (1 if turned @ axis > 0 else -1)
	keys = [[t, float(np.arctan2(np.cross(first, v) @ turned, first @ v))] for t, v in course]
	slid = [[t, float(np.linalg.norm(v) - np.linalg.norm(first))] for t, v in course]
	stray = max(abs(float(v @ turned)) for _, v in course)
	way, length = first / np.linalg.norm(first), float(np.linalg.norm(first))
	short = length + min(q for _, q in slid)
	tail = max(40.0, length - short + 12)     # where the rod starts, so that it stays inside its body at its shortest
	if stray > 8 or body > short - thin or tail + max(q for _, q in slid) > body - 40:
		raise ValueError(f"the {name} jack cannot work: strays {stray:.0f}, {short:.0f} to {length:.0f} long, body {body}, rod from {tail:.0f}")
	one = m.joint(f"gear_{name}_jack", foot, None, "rotate", turned, drive, [[t, round(k, 5)] for t, k in keys], built=built)
	two = m.joint(f"gear_{name}_jack_rod", foot, one, "slide", way, drive, [[t, round(k, 3)] for t, k in slid], built=built)
	seam = neck + (body - neck) * 0.52     # its barrel in two lengths, a joint between them
	m.tube(one, f"{name}.jack", [foot + way * d for d in (neck - 20, neck, seam - 5, seam - 4, seam + 4, seam + 5, body - 6, body)], [thick * 0.7, thick, thick, thick * 0.86, thick * 0.86, thick, thick, thick * 0.8], "gear", columns=22)
	m.tube(one, f"{name}.jack.neck", [foot - way * 16, foot + way * neck], 14, "gear", columns=14)
	m.tube(one, f"{name}.jack.head", [foot - axis * 13, foot + axis * 13], 20, "gear", columns=16)
	m.tube(two, f"{name}.jack.rod", [foot + way * tail, foot + way * length], thin, "oleo", columns=16)
	m.tube(two, f"{name}.jack.eye", [pin - axis * 14, pin + axis * 14], thin * 1.05, "gear", columns=18)


def links(m, name, above, slide, a, b, first, second, axis, bend, along, stroke, drive, upper_=((74, 58), None), lower_=((58, 58), None)):
	# A pair of torque links between the fixed leg and what slides in it: metres of lift on the drive; each link's widths and its hole
	axis = np.asarray(axis, float)
	knee = rig.elbow(a, b, first, second, axis, bend)
	turn = lambda p, q: float(np.arctan2(np.cross(p, q) @ axis, p @ q))
	upper, lower = [], []
	for lift in np.linspace(0, stroke, 9):
		there = b - along * lift
		k = rig.elbow(a, there, first, second, axis, bend)
		upper.append([round(lift / 1000, 5), round(turn(knee - a, k - a), 5)])
		lower.append([round(lift / 1000, 5), round(turn(b - knee, there - k), 5)])
	one = m.joint(f"gear_{name}_link_upper", a, above, "rotate", axis, drive, upper)
	two = m.joint(f"gear_{name}_link_lower", b, slide, "rotate", axis, drive, lower)
	wishbone(m, one, f"{name}.link.upper", a, knee, upper_[0], 26, "gear", axis, upper_[1])
	wishbone(m, two, f"{name}.link.lower", knee, b, lower_[0], 24, "gear", axis, lower_[1])
	m.tube(one, f"{name}.link.pin", [knee - axis * 44, knee + axis * 44], 13, "steel", columns=10)


def yoke(m, node, name, a, b, roots, tips, high, thick, axis, plate, hole=None):
	# A torque link of two arms joined by a thin plate: where the arms' outer faces stand along the pins' axis at each pin, how
	# high they are there and how thick; plate: how far along the link it reaches, hole: in it, at (share of the length, radius)
	a, b, axis = (np.asarray(v, float) for v in (a, b, axis))
	b = b - axis * ((b - a) @ axis)
	long = np.linalg.norm(b - a)
	along = (b - a) / long
	up = np.cross(axis, along)
	t = np.linspace(-np.pi / 2, np.pi / 2, 9)
	line = np.vstack([np.column_stack([long + high[1] / 2 * np.cos(t), high[1] / 2 * np.sin(t)]), np.column_stack([-high[0] / 2 * np.cos(t), -high[0] / 2 * np.sin(t)])])
	out = lambda k, x: roots[k] + (tips[k] - roots[k]) * np.clip(x / long, 0, 1)
	at = lambda x, h, o: a + np.outer(x, along) + np.outer(h, up) + np.outer(o, axis)
	for k, way in ((0, 1), (1, -1)):
		x, h = line.T
		faces = [at(x, h, out(k, x)), at(x, h, out(k, x) + way * thick)]
		m.loft(node, f"{name}.arm.{k}", np.array(faces), "gear", closed=True, smooth=False)
		for word, face in zip("ab", faces):
			m.cap(node, f"{name}.arm.{k}.{word}", face, "gear", (faces[0].mean(0) + faces[1].mean(0)) / 2)
	x = np.linspace(plate[0] * long, plate[1] * long, 7)
	edge = np.vstack([np.column_stack([x, out(0, x) + thick * 0.6]), np.column_stack([x[::-1], out(1, x[::-1]) - thick * 0.6])])
	if hole is None:
		web(m, node, f"{name}.plate", at(edge[:, 0], edge[:, 0] * 0, edge[:, 1]), up, 12, "gear")
		return
	middle = np.array([hole[0] * long, (out(0, hole[0] * long) + out(1, hole[0] * long)) / 2])
	way = edge - middle
	inner = middle + way / np.linalg.norm(way, axis=1, keepdims=True) * hole[1]
	ring = lambda q, h: at(q[:, 0], q[:, 0] * 0 + h, q[:, 1])
	m.loft(node, f"{name}.plate", np.array([ring(edge, 6), ring(inner, 6), ring(inner, -6), ring(edge, -6), ring(edge, 6)]), "gear", closed=True, smooth=False)


# The main leg's torque links, hoses and what they hang from, triangulated in dvids5411819 and 5411829 between their two legs and
# checked in dvids9117878, all with the oleo some 310 mm in, to starboard, in the working frame
SCISSORS = {"lift": 310.0, "upper": (9437.0, 1826.0, -1828.0), "lower": (9470.0, 1826.0, -2060.0), "long": (372.0, 390.0)}
HOSES = (((9297, 1826, -1682), (9267, 1818, -1729), (9216, 1828, -1790), (9165, 1845, -1848), (9126, 1847, -1897), (9084, 1847, -1950)), ((9311, 1790, -1682), (9271, 1782, -1731), (9216, 1808, -1791), (9165, 1827, -1848), (9126, 1829, -1897), (9084, 1829, -1950)))
UNDER = ((9104, 1838, -1925), (9084, 1838, -1950), (9076, 1842, -1996), (9078, 1845, -2045), (9086, 1852, -2095), (9100, 1861, -2118), (9130, 1871, -2140), (9229, 1876, -2157), (9281, 1862, -2150), (9320, 1819, -2136), (9400, 1790, -2121), (9466, 1766, -2108))     # up to 25 mm off where the photos have its loop, clear of the tyre


def scissors(m, word, side, legs, slide, along, shorten):
	# The links themselves, and the brakes' hoses, which hang ahead of them from a bracket on the case down round the links' knee
	at3 = lambda v: np.asarray(v, float) * [1.0, side, 1]
	mirrored = lambda pair: tuple(sorted(side * v for v in pair))
	drive, lift, axis = f"oleo.{word}", SCISSORS["lift"], np.array([0, 1.0, 0])
	a, b = at3(SCISSORS["upper"]), at3(SCISSORS["lower"]) + along * lift
	first, second = SCISSORS["long"]
	turn = lambda p, q: float(np.arctan2(np.cross(p, q) @ axis, p @ q))
	bent = lambda up: rig.elbow(a, b - along * up * [1, 0, 1], first, second, axis, 1)
	knee, top = bent(0), at3(HOSES[0][0]) * [1, 0, 1] + [0, side * 1808.0, 0]
	lifts = np.linspace(0, STROKE["main"], 9)
	keys = lambda angle: [[round(v / 1000, 5), round(angle(v), 5)] for v in lifts]
	upper = lambda v: turn(knee - a, bent(v) - a)
	lower = lambda v: turn(b - knee, b - along * v * [1, 0, 1] - bent(v))
	# The hoses are stiff here. The upper pair turn about the bracket toward the links' knee, and a second length of them rides
	# the knee and slides along the first as the two draw apart; the lower pair turn about their last clip, which stays as far from the knee
	pipes = [fittings.smooth([at3(p) for p in line] + [at3(p) + [0, side * (9 - 18 * k), 0] for p in UNDER[2:3]], 48, closed=False) for k, line in enumerate(HOSES)]
	under = fittings.smooth([at3(p) for p in UNDER], 40, closed=False) + along * lift
	grip = a + (np.mean([line[-1] for line in HOSES], 0) * [1, side, 1] - a) @ rig.turning(axis, -upper(lift)).T     # where they cross the pin's end, riding the upper link
	held = lambda v: a + (grip - a) @ rig.turning(axis, upper(v)).T
	hung = lambda v: turn((grip - top) * [1, 0, 1], (held(v) - top) * [1, 0, 1])
	ends = [float(np.linalg.norm((held(v) - top)[[0, 2]])) for v in lifts]
	reach = np.linalg.norm((np.mean(pipes, 0) - top)[:, [0, 2]], axis=1)
	last, first_ = int(np.searchsorted(reach, min(ends) - 4)), int(np.searchsorted(reach, min(ends) - (max(ends) - min(ends)) - 14))
	# each turns with the oleo and, on a joint of its own beneath, with the leg's drawing in as it folds, never both at once
	drawn = [[t, shorten - v] for t, v in m.joints[f"gear_{word}_shrink"]["keys"]]
	fine = [(t, float(np.interp(t, *zip(*drawn)))) for t in sorted({t for t, _ in drawn} | {float(v) for v in np.linspace(0.3, 0.8, 11).round(3)})]
	def turned(name, at, parent, angle):
		fold = m.joint(f"gear_{word}_{name}_fold", at, parent, "rotate", axis, "gear.main", [[t, round(angle(v), 5)] for t, v in fine], built=1.0)
		return m.joint(f"gear_{word}_{name}", at, fold, "rotate", axis, drive, keys(angle))
	one, two, hose = turned("link_upper", a, legs, upper), turned("link_lower", b, slide, lower), turned("hose", top, legs, hung)
	end = at3(UNDER[-1]) + along * lift
	hang_ = lambda v: turn((grip - end) * [1, 0, 1], (held(v) + along * v - end) * [1, 0, 1])
	low, ride = turned("hose_low", end, slide, hang_), turned("hose_end", grip, one, lambda v: hung(v) - upper(v))
	back = lambda p, hinge, angle: hinge + (np.atleast_2d(p) - hinge) @ rig.turning(axis, -angle).T     # a place measured with the oleo in, as it stands with it out
	yoke(m, one, f"{word}.link.upper", a, knee, mirrored((-93, 60)), mirrored((-88, -20)), (62, 40), 18, axis, (0.25, 0.9), (0.52, 21))
	yoke(m, two, f"{word}.link.lower", b, knee, mirrored((-109, 34)), mirrored((-115, 4)), (62, 40), 19, axis, (0.36, 0.84))
	pin = lambda *y: [knee + [0, side * (v - 1826.0), 0] for v in y]
	m.tube(one, f"{word}.link.pin", pin(1693, 1695, 1697, 1698, 1701, 1703, 1732, 1735), [18, 23, 23, 20, 20, 23, 23, 18], "gear", columns=18)
	m.tube(one, f"{word}.link.pin.thin", pin(1730, 1812, 1813, 1820), [13, 13, 15, 15], "steel", columns=14)
	m.tube(one, f"{word}.link.pin.clip", pin(1818, 1859), 17, "rubber", columns=12)
	m.tube(legs, f"main.link.head.{word}", [a - axis * side * 99, a + axis * side * 66], 17, "steel", columns=14)
	m.tube(slide, f"main.link.foot.{word}", [b - axis * side * 115, b + axis * side * 40], 17, "steel", columns=14)
	for node, place, sleeve, near, far in ((legs, a, "head", 72, 40), (slide, b, "foot", 91, 13)):     # the bosses the pins run through, cast with the case and the foot
		m.tube(node, f"main.link.boss.{sleeve}.{word}", [place + axis * side * v for v in (-near, 4 - near, far - 4, far)], [27, 31, 31, 27], "gear", columns=20)
	out = lambda p: at3(p) + along * lift
	web(m, slide, f"main.hose.plate.{word}", [out(p) for p in ((9402, 1752, -2147), (9476, 1752, -2147), (9476, 1846, -2147), (9402, 1846, -2147))], (0, 0, 1), 6, "steel")
	m.tube(slide, f"main.hose.stem.{word}", [out((9440, 1812, -2090)), out((9440, 1812, -2146))], 16, "steel", columns=12)
	# the bracket, its two unions and two couplings, and their pipes up into the band round the case
	web(m, legs, f"main.bracket.{word}", [at3((s, y, -1679)) for s, y in ((9356, 1712), (9330, 1760), (9296, 1772), (9282, 1808), (9284, 1840), (9306, 1852), (9310, 1912), (9336, 1912), (9400, 1862), (9400, 1786), (9378, 1712))], (0.05, side * 0.07, 1), 6, "steel")
	for k, (union, pipe) in enumerate((((9299, 1825, -1657), ((9299, 1825, -1650), (9327, 1831, -1624), (9360, 1838, -1596), (9386, 1826, -1566))), ((9314, 1791, -1657), ((9314, 1791, -1650), (9342, 1787, -1629), (9372, 1782, -1600), (9392, 1790, -1562))))):
		m.tube(legs, f"main.union.{word}.{k}", [at3(union) - [0, 0, 26], at3(union) - [0, 0, 8], at3(union) - [0, 0, 7], at3(union) + [0, 0, 8]], [12, 12, 14, 14], "amber", columns=12)
		m.tube(legs, f"main.union.pipe.{word}.{k}", fittings.smooth([at3(p) for p in pipe], 9, closed=False), 4, "cable", columns=6)
	for k, (foot, head, over) in enumerate((((9322, 1888, -1717), (9322, 1896, -1598), ((9352, 1880, -1588), (9400, 1858, -1584))), ((9350, 1722, -1712), (9352, 1728, -1597), ((9372, 1748, -1586), (9408, 1772, -1580))))):
		foot, head = at3(foot), at3(head)
		m.tube(legs, f"main.coupling.foot.{word}.{k}", [foot, foot + (head - foot) * 0.24], 8, "steel", columns=10)
		m.tube(legs, f"main.coupling.{word}.{k}", [foot + (head - foot) * t for t in (0.24, 0.36, 0.37, 0.5, 0.51, 0.58, 0.59, 0.72, 0.73, 0.78, 0.79, 0.95)], [13, 13, 10, 10, 13, 13, 10, 10, 12, 12, 7, 7], "cable", columns=12)
		m.tube(legs, f"main.coupling.pipe.{word}.{k}", fittings.smooth([foot + (head - foot) * 0.93, head + [0, 0, 2], *(at3(p) for p in over)], 10, closed=False), 6, "cable", columns=8)
	riding = grip + (np.array(pipes) - held(lift)) @ rig.turning(axis, -hung(lift)).T
	for k, line in enumerate(pipes):
		m.tube(hose, f"main.hose.sleeve.{word}.{k}", back(line[:8], top, hung(lift)), 11, "cable", columns=10)
		m.tube(hose, f"main.hose.blue.{word}.{k}", back(line[7:last], top, hung(lift)), 8, "hose", columns=10)
		m.tube(ride, f"main.hose.end.{word}.{k}", riding[k][first_:last + 3], 7.8, "hose", columns=10)
		m.tube(low, f"main.hose.under.{word}.{k}", back(under + [0, side * (9 - 18 * k), 0], end, hang_(lift)), 8, "hose", columns=10)
	for k, p in enumerate(((9281, 1862, -2150), (9320, 1819, -2136), (9458, 1768, -2109))):     # and those that hold them under the foot
		way = np.asarray(((9229, 1876, -2157), (9281, 1862, -2150), (9400, 1790, -2121))[k], float) - p
		p, way = at3(p), way / np.linalg.norm(way) * [1, side, 1]
		m.tube(low, f"main.hose.clip.{word}.{k}", back(np.array([p - way * 6, p + way * 6]) + along * lift, end, hang_(lift)), 19, "amber", columns=14)
	loop = lambda p, way, r: (lambda u: np.array([p + r[0] * np.cos(t) * u + r[1] * np.sin(t) * np.cross(way, u) for t in np.linspace(0, 2 * np.pi, 13)]))(axis)
	for k, i in enumerate((13, 36)):     # the straps that tie the two together
		p = np.mean(pipes, 0)
		way = (p[i + 1] - p[i - 1]) / np.linalg.norm(p[i + 1] - p[i - 1])
		half = abs(np.asarray(HOSES[0][2][1]) - HOSES[1][2][1]) / 2 + 11
		m.tube(hose, f"main.hose.strap.{word}.{k}", back(loop(p[i], way, (half, 12)), top, hung(lift)), 4.5, "amber", columns=6)


def beam(m, node, name, a, b, high, wide, axis, finish="gear"):
	# A strut with a groove down each face, from a to b: `high` across the stay's plane, `wide` along the pins' axis
	along = (b - a) / np.linalg.norm(b - a)
	up = np.cross(axis, along)
	h, w, g, d = high / 2, wide / 2, 0.36, 0.26     # half sizes, and the groove's half width and depth as shares of them
	line = np.array([(-1, -1), (-1, -g), (d - 1, -g), (d - 1, g), (-1, g), (-1, 1), (-g, 1), (-g, 1 - d), (g, 1 - d), (g, 1), (1, 1), (1, g), (1 - d, g), (1 - d, -g), (1, -g), (1, -1), (g, -1), (g, d - 1), (-g, d - 1), (-g, -1)]) * [h, w]
	ring = lambda p: p + line[:, :1] * up + line[:, 1:] * axis
	m.loft(node, name, np.array([ring(a), ring(b)]), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", ring(a), finish, b)
	m.cap(node, f"{name}.b", ring(b), finish, a)


def shackle(m, node, name, a, b, wide, thick, axis, finish="gear"):
	# A flat plate round two pins, half-round at each end, `wide` across and `thick` along the pins' axis
	along = (b - a) / np.linalg.norm(b - a)
	up = np.cross(axis, along)
	t = np.linspace(-np.pi / 2, np.pi / 2, 9)
	line = np.vstack([b + wide / 2 * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up), a - wide / 2 * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up)])
	web(m, node, name, line, axis, thick, finish)


def coil(m, node, name, a, b, radius, turns, finish="cable"):
	# A coil spring, its wire round the line from a to b
	along = (b - a) / np.linalg.norm(b - a)
	u = np.cross(along, np.eye(3)[np.argmin(np.abs(along))])
	u /= np.linalg.norm(u)
	v = np.cross(along, u)
	t = np.linspace(0, 1, turns * 8 + 1)
	m.tube(node, name, a + (b - a) * t[:, None] + radius * (np.cos(2 * np.pi * turns * t)[:, None] * u + np.sin(2 * np.pi * turns * t)[:, None] * v), 2.6, finish, columns=5)


def stay(m, name, strut, a, b, first, second, axis, bend, drive):
	# The folding side stay behind the leg (dvids5411819, flickr19330034343, mod45166134): a the pin on the airframe, b the one on
	# the leg. One grooved strut each, the upper forked over the lower at the knee, springs along it holding the knee straight
	knee, upper, lower = folding(m.joints, strut, (a, b), bend, axis, first, second, drive)
	one = m.joint(f"gear_{name}_stay_upper", a, None, "rotate", axis, drive, upper, built=1.0)
	two = m.joint(f"gear_{name}_stay_lower", knee, one, "rotate", axis, drive, lower, built=1.0)
	u, v = (knee - a) / np.linalg.norm(knee - a), (b - knee) / np.linalg.norm(b - knee)
	splice = b - v * 88
	beam(m, two, f"{name}.stay.lower", knee + v * 20, splice, 44, 40, axis)
	shackle(m, two, f"{name}.stay.tongue", knee, knee + v * 60, 56, 34, axis)
	shackle(m, two, f"{name}.stay.end", splice, b, 62, 46, axis)
	for k, p in enumerate((splice, b)):
		m.tube(two, f"{name}.stay.bolt", [p - axis * 34, p - axis * 30, p + axis * 30, p + axis * 34], [12, 16, 16, 12], "steel", columns=12, copy=k)
	beam(m, one, f"{name}.stay.upper", a + u * 30, knee - u * 86, 56, 34, axis)
	shackle(m, one, f"{name}.stay.head", a, a + u * 60, 54, 38, axis)
	for k, q in enumerate((-1, 1)):
		web(m, one, f"{name}.stay.fork.{k}", fork(knee - u * 118, knee, 62, axis) + axis * q * 25, axis, 12, "gear")
	m.tube(one, f"{name}.stay.pin", [knee - axis * 40, knee - axis * 36, knee + axis * 36, knee + axis * 40], [18, 25, 25, 18], "steel", columns=16)
	side = np.cross(axis, u)
	side = side * -np.sign(side[2])     # the springs hang under the upper strut
	eye = knee - u * 46 + side * 52
	web(m, one, f"{name}.stay.ear", [knee - u * 84 + side * 26, knee - u * 8 + side * 26, eye + u * 20 + side * 10, eye - u * 20 + side * 10], axis, 16, "gear")
	m.tube(one, f"{name}.stay.ear.pin", [eye - axis * np.sign(axis[0]) * 8, eye + axis * np.sign(axis[0]) * 42], 9, "steel", columns=10)
	long = float(np.linalg.norm(knee - a))
	for k, q in enumerate((-1, 1)):
		by = axis * np.sign(axis[0]) * (6 + 13 * (q + 1))     # both toward its aft side, the jack passing close ahead
		start, end = eye + by, a + u * long * 0.36 + side * 46 + by
		m.tube(one, f"{name}.stay.spring.rod", [start, end], 5, "steel", columns=8, copy=k)
		coil(m, one, f"{name}.stay.spring.{k}", start - u * 14, end + u * 8, 11, 12)
	m.box(one, f"{name}.stay.spring.foot", a + u * long * 0.36 + side * 40 + axis * np.sign(axis[0]) * 16, (14, 26, 16), "gear", axes=[u, axis, side], bevel=4)
	m.tube("airframe", f"{name}.stay.foot", [a - axis * 46, a + axis * 46], 17, "gear", columns=16)
	for k in (-1, 1):
		m.box("airframe", f"{name}.stay.hanger.{k}", a + axis * k * 38 + [0, 0, (float(ceiling(a[0], a[1])) - a[2] - 13) / 2], (7, 26, (float(ceiling(a[0], a[1])) - a[2] + 19) / 2), "bay", bevel=3)
	return knee


def fork(a, b, wide, axis):
	# The outline of a plate square at a and round about the pin b
	along = (b - a) / np.linalg.norm(b - a)
	up = np.cross(axis, along)
	t = np.linspace(-np.pi / 2, np.pi / 2, 11)
	return np.vstack([b + wide / 2 * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up), a + up * wide * 0.42, a - up * wide * 0.42])


def wishbone(m, node, name, a, b, wide, deep, finish, axis, hole=None):
	# A flat link between two pins, `wide` along the pins' axis at each end, with a round hole through it at (share of its length, radius)
	a, b, axis = (np.asarray(v, float) for v in (a, b, axis))
	axis = axis / np.linalg.norm(axis)
	long = np.linalg.norm(b - a)
	along = (b - a) / long
	up = np.cross(axis, along)
	corners = [(-20, -wide[0] * 0.42), (0, -wide[0] / 2), (long, -wide[1] / 2), (long + 20, -wide[1] * 0.42), (long + 20, wide[1] * 0.42), (long, wide[1] / 2), (0, wide[0] / 2), (-20, wide[0] * 0.42)]
	line = np.array([np.array(corners[i]) + (np.array(corners[(i + 1) % 8]) - corners[i]) * t for i in range(8) for t in ((0, 0.25, 0.5, 0.75) if i in (1, 5) else (0,))])
	place = lambda q, h: a + q[:, :1] * along + q[:, 1:] * axis + up * h
	edge = line * [1, 1]
	if hole:
		middle = np.array([hole[0] * long, 0.0])
		way = line - middle
		inner = middle + way / np.linalg.norm(way, axis=1, keepdims=True) * hole[1]
		m.loft(node, name, np.array([place(edge, deep / 2), place(inner, deep / 2), place(inner, -deep / 2), place(edge, -deep / 2), place(edge, deep / 2)]), finish, closed=True, smooth=False)
	else:
		m.loft(node, name, np.array([place(edge, deep / 2), place(edge, -deep / 2)]), finish, closed=True, smooth=False)
		m.cap(node, f"{name}.a", place(edge, deep / 2), finish, (a + b) / 2)
		m.cap(node, f"{name}.b", place(edge, -deep / 2), finish, (a + b) / 2)
	for end, pin, w in (("a", a, wide[0]), ("b", b, wide[1])):
		m.tube(node, f"{name}.eye.{end}", [pin - axis * w * 0.5, pin + axis * w * 0.5], deep * 0.95, finish, columns=14)


def web(m, node, name, line, normal, thick, finish):
	# A flat plate of any outline
	line, normal = np.asarray(line, float), np.asarray(normal, float) / np.linalg.norm(normal)
	m.loft(node, name, np.array([line - normal * thick / 2, line + normal * thick / 2]), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", line - normal * thick / 2, finish, line.mean(0))
	m.cap(node, f"{name}.b", line + normal * thick / 2, finish, line.mean(0))


def pan(m, node, name, outline, inset, height, finish):
	# The raised panel that stiffens a door's inside, set in from its edges
	q = np.asarray(outline, float)
	middle = q.mean(0)
	n = len(q)
	line = np.array([q[i] + (q[(i + 1) % n] - q[i]) * t for i in range(n) for t in (0.04, 0.35, 0.65, 0.96)])
	face = fittings.Skin(m, [node], finishes=SKIN)
	def ring(by, lift, share=1.0):
		way = line - middle
		p = middle + way * (1 - by / np.linalg.norm(way, axis=1, keepdims=True)) * share
		at, _ = face.meet(np.column_stack([p, np.full(len(p), -3000.0)]), (0, 0, 1.0))
		at[~np.isfinite(at[:, 2]), 2] = np.nanmean(at[:, 2])
		at[:, :2] = p
		return at + [0, 0, 8 + lift]
	rows = [ring(inset, 0), ring(inset + 5, height * 0.7), ring(inset + 16, height), *(ring(inset + 16, height, share) for share in (0.75, 0.5, 0.25))]
	m.loft(node, name, np.array(rows), finish, closed=True, inside=(middle[0], middle[1], -3000.0))
	crown = face.meet(np.array([[*middle, -3000.0]]), (0, 0, 1.0))[0][0] + [0, 0, 8 + height]
	m.cap(node, f"{name}.top", rows[-1], finish, (middle[0], middle[1], -3000.0), smooth=True, middle=crown)


# The body door as open photos show it, millimetres over its outer skin by the distance out: the box along its front edge and the rim along its rear one;
# the dish between them clears the stowed tyre
# The box along its front edge, its lug and its latches: heights over the outer skin, read on both open doors of dvids5411819 (cameras-2026-12-21/dc2.py)
RIM = ([246, 456, 565, 665, 770, 849, 856, 1008], [63, 62, 58, 53, 37, 30, 12, 9])
REAR_RIM = ([246, 800, 880, 1008], [38, 36, 26, 14])
DISH = ([246, 700, 800, 860, 900, 1008], [20, 20, 16, 11, 7, 5])
LUG = (8879, 264, -1101)     # where its jack takes hold


BOX = 849        # how far out the box runs: its last bay ends at 783 in a cast corner that carries the front latch


def tray(m, node, name, side):
	# The body door's inside: a box along the front edge, open to the front with ribs across it, the dished inner skin, a lug for its jack and two latches at its foot
	face = fittings.Skin(m, [node], finishes=SKIN)
	edge = lambda line, y: float(np.interp(y, [b for _, b in line], [a for a, _ in line]))
	def over(points):     # (station, distance out, height over the outer skin) -> places
		p = np.asarray(points, float)
		flat = np.column_stack([p[:, 0], side * p[:, 1], np.full(len(p), -3000.0)])
		at, _ = face.meet(flat, (0, 0, 1.0))
		at[:, :2] = flat[:, :2]
		z = at[:, 2]
		z[np.isnan(z)] = np.nanmean(z)
		at[:, 2] = z + p[:, 2]
		return at
	rows, box = [], []
	for y in (246, 249, *np.linspace(270, 830, 20), BOX - 3, BOX, 857, 875, 900, 925, 950, 980, 1005, 1008):
		f, r = edge(BODY_FRONT, y) + 7, edge(BODY_REAR, y) - 7
		k = 0.0 if y in (246, 1008) else 1.0
		high, rim, dish = (np.interp(y, *q) * k + 4 for q in (RIM, REAR_RIM, DISH))
		high, rim = max(high, dish), max(rim, dish)
		if y <= BOX:
			high = high if y < BOX else dish
			box.append(over([(f, y, 4), (f, y, min(13, high)), (f + 13, y, min(13, high)), (f + 13, y, max(high - 9, 4)), (f, y, max(high - 9, 4)), (f, y, high)]))
		slope = np.linspace(0, 1, 7)
		ease = slope * slope * (3 - 2 * slope)
		rows.append(over([(f, y, high), (f + 26, y, high), *[(f + 26 + 142 * u, y, high + (dish - high) * e) for u, e in zip(slope[1:], ease[1:])], *[(f + 168 + (r - 76 - f - 168) * u, y, dish) for u in (0.25, 0.5, 0.75, 1)], *[(r - 76 + 50 * u, y, dish + (rim - dish) * e) for u, e in zip(slope[2::2], ease[2::2])], (r, y, rim), (r, y, 4)]))
	m.loft(node, f"{name}.box", np.array(box), "gear", facing=(-1, 0, 0.01), smooth=False)
	m.loft(node, f"{name}.dish", np.array(rows), lambda i, j: "gear" if j < 1 else "bay", facing=(0, 0, 1))
	label = [over([(s, y, float(np.interp(y, *DISH)) + 6) for y in (368, 393, 418, 443)]) for s in (9068, 9092)]
	m.loft(node, f"{name}.label", np.array(label), "red", facing=(0, 0, 1))     # the red label on it (commons8e3f3157ea, port's hidden there and taken to match)
	for k, y in enumerate((248, 345, 500, 688, 783)):     # the ribs across the box's open side
		f, high = edge(BODY_FRONT, y) + 7, float(np.interp(y, *RIM))
		at = over([(f + 7, y, high / 2)])[0]
		m.box(node, f"{name}.rib.{k}", at, (6, 3.5, high / 2 - 8), "gear")
	f, high = edge(BODY_FRONT, 290) + 7, float(np.interp(290, *RIM))
	web(m, node, f"{name}.lug", over([(f + 28, y, high + h) for y, h in ((238, -23), (237, 22), (245, 51), (257, 73), (271, 73), (283, 61), (337, 2), (337, -23))]), (1.0, 0, 0), 13, "gear")
	pin = np.array(LUG) * [1, side, 1]
	m.tube(node, f"{name}.lug.pin", [pin - [15, 0, 0], pin + [15, 0, 0]], 13, "steel", columns=16)
	a, corner, b = over([(edge(BODY_FRONT, 848) + 9, y, 16) for y in (788, 818, 848)])
	along = (b - a) / np.linalg.norm(b - a)     # laid along the skin, which climbs outward there
	m.box(node, f"{name}.corner", corner, (4, 33, 11), "gear", axes=np.array([[1.0, 0, 0], along, np.cross([1.0, 0, 0], along)]), bevel=2)
	m.tube(node, f"{name}.corner.hole", [corner - [4.6, 0, 0], corner - [3, 0, 0]], 9, "dark", columns=16)
	for k, (s, long) in enumerate(((9185, 46), (9475, 58))):     # the pads on its lip (dvids5411819)
		fittings.mound(m, node, f"{name}.pad.{k}", over([(s + u, y, 13) for u, y in ((-long, 978), (0, 978), (long, 978), (long, 1002), (0, 1002), (-long, 1002))]), (0, 0, 1.0), 24, "gear", 20, sharp=0.6, sunk=2.0)
	for word, s, y, hold, plates in (     # what the shut door is held by: a plate across its end, an arm and a roller
			("front", edge(BODY_FRONT, 866) + 14, 820, 60, ([(784, 5), (784, 56), (791, 65), (800, 58), (848, 36), (866, 28), (866, 5), (838, 5), (811, 5)], [(800, 26), (808, 70), (820, 76), (832, 70), (840, 32)])),
			("rear", edge(BODY_REAR, 853) - 36, 853, 42, ([(813, 5), (813, 9), (832, 22), (874, 22), (888, 9), (888, 5), (850, 5)], [(834, 14), (840, 52), (853, 58), (866, 52), (872, 14)]))):
		for part, line in zip(("plate", "arm"), plates):
			web(m, node, f"{name}.latch.{word}.{part}", over([(s, b, h) for b, h in line]), (1.0, 0, 0), 12 if part == "plate" else 11, "gear")
		pin = over([(s, y, hold)])[0]
		m.tube(node, f"{name}.latch.{word}.roller", [pin - [15, 0, 0], pin + [15, 0, 0]], 10, "bronze", columns=14)


def hem(m, node, name, side):
	# The closing webs along the leg door's front and rear edges, deep down to the latch and shallow below it (dvids9117878, dvids5411819), with the flange inside each
	face = fittings.Skin(m, [node], finishes=SKIN)
	for word, line, way in (("front", LEG_FRONT, 1), ("rear", LEG_REAR, -1)):
		at_ = lambda y: float(np.interp(y, [b for _, b in line], [a for a, _ in line]))
		rows = []
		for y in (1062, 1066, 1100, 1150, 1205, 1270, 1318, 1342, 1410, 1530, 1650, 1778, 1900, 1956, 1960):
			high = 0.0 if y in (1062, 1960) else float(np.interp(y, [1318, 1342], [22, 44])) if word == "front" else 26.0
			s = at_(y) + way * 6
			flat = np.array([[s + way * u, side * y, -3000.0] for u in (0, 1, 24, 25)])
			at, _ = face.meet(flat, (0, 0, 1.0))
			z = np.where(np.isfinite(at[:, 2]), at[:, 2], np.nanmean(at[:, 2]))
			rows.append(np.column_stack([flat[:, :2], z + np.array([5, 7 + high, 7 + high, 5])]))
		m.loft(node, f"{name}.{word}", np.array(rows), "gear", facing=(0, 0, 1), smooth=False)


def main(m):
	edges = {}
	for side, word in SIDES:
		mirror = np.array([1, side])
		body, leg = np.array(BODY_DOOR) * mirror, np.array(LEG_DOOR) * mirror
		edges[word] = opened(m, f"gear_{word}_door_body", body, f"main.body.{word}") + opened(m, f"gear_{word}_door_leg", leg, f"main.leg.{word}", body=False)
		tray(m, f"gear_{word}_door_body", f"main.body.{word}", side)
		pan(m, f"gear_{word}_door_leg", f"main.leg.pan.{word}", np.array([(9050, 1190), (9534, 1190), (9534, 1330), (9550, 1490), (9578, 1715), (9594, 1900), (9180, 1900), (9135, 1650), (9072, 1290)]) * mirror, 12, 20, "gear")
		hem(m, f"gear_{word}_door_leg", f"main.leg.hem.{word}", side)
		inner = fittings.Skin(m, [f"gear_{word}_door_leg"], finishes=SKIN)
		for k, (s, long) in enumerate(((9084, 54), (9312, 104), (9495, 46))):   # the rounded pads along its lower end, their places from flickr52055024731
			at, _ = inner.meet(np.array([[s + a, side * (1079 + b), -3000.0] for a, b in ((-long, -21), (0, -21), (long, -21), (long, 21), (0, 21), (-long, 21))]), (0, 0, 1.0))
			fittings.mound(m, f"gear_{word}_door_leg", f"main.leg.boss.{word}.{k}", at + [0, 0, 12], (0, 0, 1.0), 38, "gear", 24, sharp=0.6, sunk=2.0)
	for side, word in SIDES:   # the body's side where the wing covers it stops at the bay
		for outline in (*convex(np.array(BODY_DOOR) * [1, side]), *convex(np.array(LEG_DOOR) * [1, side])):
			mesh.cut(m.part("airframe"), outline, plan, lambda f, n, c: f == "paint" and -1100 < c[2] < -600 and c[2] < float(ceiling(c[0], c[1])) - 18, spare=True)     # and no higher, or it opens a slot over the wing
		corner = np.array([(9560, 880), (9690, 880), (9650, 975), (9606, 1040), (9560, 1040)])     # and behind the door, where the bay reaches further aft than it
		for outline in (*convex(np.array(BODY_DOOR) * [1, side]), corner * [1, side]):
			mesh.cut(m.part(f"wing_{word}"), outline, plan, lambda f, n, c: f == "paint" and c[2] < -760, spare=True)
	for side, word in SIDES:
		mirror = np.array([1.0, side, 1])
		at3 = lambda v: np.asarray(v, float) * mirror
		a, b = at3(BODY_HINGE[0]), at3(BODY_HINGE[1])
		m.joint(f"gear_{word}_door_body", a, None, "rotate", side * (b - a), "gear.doors", rig.passing(BODY_HINGE[2]))
		jack(m, f"{word}_door_body", f"gear_{word}_door_body", at3((8879, 330, -700)), at3(LUG), (1.0, 0, 0), "gear.doors", 320, 16, 9, built=0.0)
		m.box("airframe", f"main.body.jack.foot.{word}", at3((8879, 330, -672)), (12, 20, 20), "bay", bevel=4)
		outline = [*BAY_REAR, *LEG_REAR, *LEG_FRONT[::-1], *[(s - 1, y) for s, y in BODY_FRONT[-2::-1]]]
		belly = lambda q: np.interp(np.abs(q[:, 1]), [220, 435, 700, 1003, 1090, 1290, 1980], [-1203, -1190, -1130, -1016, -955, -918, -890])
		roof = lambda q: ceiling(q[:, 0], q[:, 1])
		well(m, f"main.bay.{word}", np.array(outline) * mirror[:2], belly, roof, inner=44.0, edges=edges[word], knots=ROOF[0])
		pivot, wheel = at3(MAIN["pivot"]), at3(MAIN["wheel"])
		strut, stowed = MAIN["strut"], at3(MAIN["stowed"])
		foot = np.array([wheel[0], side * strut, wheel[2]])
		along = (foot - pivot) / np.linalg.norm(foot - pivot)
		length = float(np.linalg.norm(foot - pivot))
		down = wheel - pivot
		inward = stowed - pivot
		axis = np.cross(down, inward)
		axis /= np.linalg.norm(axis)
		swing = float(np.arccos(down @ inward / np.linalg.norm(down) / np.linalg.norm(inward)))
		legs = m.joint(f"gear_{word}_strut", pivot, None, "rotate", -axis, "gear.main", rig.eased(swing), built=1.0)
		shrink = float(np.linalg.norm(down) - np.linalg.norm(inward))
		at = lambda d: pivot + along * d
		short = m.joint(f"gear_{word}_shrink", at(1087), legs, "slide", along, "gear.main", [[0, 0], [0.3, 0], [0.55, round(shrink * 0.5, 2)], [0.8, round(shrink, 2)], [1, round(shrink, 2)]], built=1.0)
		slide = m.joint(f"gear_{word}_oleo", at(1087), short, "slide", -along, f"oleo.{word}", [[0, 0], [1, 1000]])
		# the leg: its trunnion fore and aft, webs from it down to the case, the case and its lower sleeve
		m.tube(legs, f"main.trunnion.{word}", [pivot - [196, 0, 0], pivot + [170, 0, 0]], 46, "gear", columns=18)
		m.tube(legs, f"main.case.{word}", [at(-46), at(50), at(200), at(400), at(536), at(700), at(792), at(800), at(808), at(836), at(846), at(960), at(1000), at(1090), at(1098), at(1131)], [48, 60, 62, 62, 62, 62, 62, 62, 71, 71, 64, 64, 72, 74, 66, 66], "gear", columns=26)
		across = np.cross(along, [1.0, 0, 0])
		across /= np.linalg.norm(across)
		m_ = lambda d, s: at(d) + [s, 0, 0]
		for word2, sign, reach_, low_ in (("fore", -1, 190, 520), ("aft", 1, 172, 440)):
			web(m, legs, f"main.web.{word2}.{word}", [m_(-34, sign * 20), m_(-34, sign * reach_), m_(26, sign * reach_), m_(low_ - 60, sign * 66), m_(low_, sign * 40), m_(low_ - 60, sign * 20)], across, 30, "gear")
			web(m, legs, f"main.flange.{word2}.{word}", [m_(-30, sign * reach_) + across * 32, m_(-30, sign * reach_) - across * 32, m_(low_ - 40, sign * 64) - across * 22, m_(low_ - 40, sign * 64) + across * 22], np.cross(m_(low_ - 40, sign * 64) - m_(-30, sign * reach_), across), 16, "gear")
		m.tube(slide, f"main.piston.{word}", [at(740), at(length - 110)], 52, "oleo", columns=26)
		m.tube(slide, f"main.foot.{word}", [at(length - 82), at(length - 70), at(length - 24), at(length + 30), at(length + 62), at(length + 72)], [58, 74, 84, 84, 66, 40], "gear", columns=22)
		m.tube(slide, f"main.axle.{word}", [foot - [0, side * 66, 0], wheel + [0, side * 40, 0]], 50, "gear", columns=18)
		spin = m.joint(f"gear_{word}_wheel", wheel, slide, "rotate", (0, -1, 0), f"wheel.{word}", [[-np.pi, -np.pi], [np.pi, np.pi]])
		tyre(m, spin, wheel, MAIN["radius"], MAIN["width"], 222.0, f"main.{word}", side, "hub")
		m.tube(slide, f"main.brake.{word}", [wheel - [0, side * 128, 0], wheel - [0, side * 122, 0], wheel - [0, side * 30, 0]], [150, 172, 172], "metal", columns=30)
		for i in range(7):   # the brake's pistons round the axle
			t = 2 * np.pi * (i + 0.5) / 7
			p = wheel + np.array([118 * np.sin(t), 0, 118 * np.cos(t)])
			m.tube(slide, f"main.piston.brake.{word}", [p - [0, side * 122, 0], p - [0, side * 136, 0], p - [0, side * 140, 0]], [26, 26, 18], "gear", columns=12, copy=i)
		scissors(m, word, side, legs, slide, along, shrink)
		pin, knee, root = (at3(STAY[k]) for k in ("foot", "knee", "root"))
		knee, root = (p - axis * ((p - pin) @ axis) for p in (knee, root))
		stay(m, word, legs, root, pin, float(np.linalg.norm(knee - root)), float(np.linalg.norm(pin - knee)), axis, -1, "gear.main")
		d = float((pin - pivot) @ along)     # its lug, round the back of the case
		m.tube(legs, f"main.stay.lug.{word}", [at(d) + [20, 0, 0], at(d) + (pin - at(d)) * 0.6 , pin], [44, 38, 30], "gear", columns=14)
		hang(m, side, word, legs, axis)
		# the jack that draws the leg in, on a crank at its head
		fore = axis * np.sign(axis[0])
		foot_, crank = at3(JACK["foot"]), at3(JACK["pin"])
		head = pivot + fore * float((crank - pivot) @ fore)
		for k in (-1, 1):
			web(m, legs, f"main.crank.{word}.{k}", fork(head, crank, 40, fore) + fore * k * 23, fore, 12, "gear")
		m.tube("airframe", f"main.jack.lug.{word}", [foot_ - fore * 15, foot_ + fore * 25], 11, "steel", columns=14)     # its foot held from the aft side alone, the leg folding close by
		m.tube(legs, f"main.crank.pin.{word}", [crank - fore * 33, crank + fore * 33], 11, "steel", columns=12)
		m.box("airframe", f"main.jack.foot.{word}", (foot_ + [22, 0, 0]) * [1, 1, 0] + [0, 0, (foot_[2] - 13 + float(ceiling(foot_[0], foot_[1]))) / 2], (5, 20, (float(ceiling(foot_[0], foot_[1])) - foot_[2] + 19) / 2), "bay", bevel=2)
		jack(m, word, legs, foot_, crank, fore, "gear.main", 462, 30, 19, neck=78)
		for k in (-1, 1):
			m.tube(legs, f"main.hose.{word}.{k}", [at(90) + [k * 26 - 30, -side * 66, 0], at(470) + [k * 26 - 30, -side * 80, 0], at(806) + [k * 14 - 46, -side * (52 - k * 14), 0]], 9, "cable", columns=6)
		for d, r, finish in ((548, 66, "steel"), (812, 74, "bronze")):     # clips round the case
			m.tube(legs, f"main.clip.{word}.{d}", [at(d - 6), at(d + 6)], r, finish, columns=26)
			m.box(legs, f"main.clip.lug.{word}.{d}", at(d) + [-r - 6, side * 14, 0], (9, 9, 7), "steel", bevel=2)
		for k, d in enumerate((250, 300)):     # yellow tags, one round each hose
			m.tube(legs, f"main.tag.{word}.{k}", [at(q) + [k * 52 - 56, -side * float(np.interp(q, [90, 470], [66, 80])), 0] for q in (d, d + 26)], 13, "yellow", columns=8)
		furnish(m, side, word)


def hang(m, side, word, legs, axis):
	# The leg's door on its hinge, the rod by which the leg draws it shut, and the landing lamp on its inner side
	at3 = lambda v: np.asarray(v, float) * [1.0, side, 1]
	a, b = (at3(v) for v in HANG["hinge"])
	hinge = side * (b - a) / np.linalg.norm(b - a)
	low, high = at3(HANG["leg"]), at3(HANG["door"])
	leg = m.joints[legs]
	pivot, down = np.asarray(leg["at"], float), leg["keys"][-1][1]
	long = float(np.linalg.norm(high - low))
	swung = lambda angle, p: a + rig.turning(hinge, angle) @ (p - a)
	closed = lambda p: swung(-HANG["turn"], np.asarray(p, float))
	home = closed(high)
	keys, ways = [], []
	angle = HANG["turn"]
	for t, out in reversed(leg["keys"]):     # the door's angle that keeps the rod its length, followed from open to shut
		r = rig.turning(leg["axis"], out - down)
		end = pivot + r @ (low - pivot)
		miss = lambda q: float(np.linalg.norm(swung(q, home) - end)) - long
		grid = np.linspace(angle + 0.02, angle - 0.4, 85)
		value = np.array([miss(q) for q in grid])
		cross = np.flatnonzero(value[:-1] * value[1:] <= 0)
		if len(cross):
			k = cross[0]
			angle = float(grid[k] + (grid[k + 1] - grid[k]) * value[k] / (value[k] - value[k + 1]))
		else:
			angle = float(grid[np.argmin(np.abs(value))])
		keys.append([t, round(angle, 5)])
		ways.append(r.T @ (swung(angle, home) - end))
	keys, ways = keys[::-1], ways[::-1]
	start = keys[0][1]
	door = m.joint(f"gear_{word}_door_leg", a, None, "rotate", hinge, "gear.main", [[t, round(q - start, 5)] for t, q in keys])
	first = ways[-1]
	turn = np.cross(first, ways[0])
	turn /= np.linalg.norm(turn)
	# (not named for the door: the game draws a leg that carries a door by name even with the wheels up, joints.ts BAYS)
	rows = [[t, round(float(np.arctan2(np.cross(first, w) @ turn, first @ w)), 5)] for (t, _), w in zip(keys, ways)]
	rod = m.joint(f"gear_{word}_rod", low, legs, "rotate", turn, "gear.main", rows, built=1.0)
	m.tube(rod, f"main.rod.{word}", [low, low + first * 0.12, low + first * 0.88, high], [9, 11, 11, 9], "gear", columns=10)
	for k, p in enumerate((low, high)):
		m.box(rod, f"main.rod.eye.{word}.{k}", p, (13, 16, 16), "steel", bevel=6)
	m.tube(legs, f"main.rod.lug.{word}", [low + [130, side * -30, 0], low + [40, 0, 0], low], [26, 20, 15], "gear", columns=10)
	inner = fittings.Skin(m, [door], finishes=("bay", "gear"))
	def seat(p, lift=0.0):     # the door's inner side over a place, the door shut
		q, _ = inner.meet([[p[0], p[1], 0.0]], (0, 0, -1.0))
		return q[0] + [0, 0, lift]
	foot = seat(home, -6)
	m.box(door, f"main.rod.horn.{word}", (foot + home) / 2, (16, 11, abs(home[2] - foot[2]) / 2 + 12), "gear", bevel=4)
	# the lamp: four reflectors behind one glass, on a bracket from the door, its cable from the hinge
	shut = rig.turning(hinge, -HANG["turn"])
	axes = np.array([shut @ v for v in ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0))])
	face = closed(at3(LAMP))
	put = lambda s, y, z: face + np.array([s, y, z], float) @ axes
	m.box(door, f"main.lamp.{word}", put(48, 0, 0), (44, 74, 78), "dark", axes=axes, bevel=16)
	m.box(door, f"main.lamp.rim.{word}", put(5, 0, 0), (7, 77, 81), "steel", axes=axes, bevel=17)
	for y in (-1, 1):
		for z in (-1, 1):
			m.box(door, f"main.lens.{word}.{y}.{z}", put(-4, y * 34, z * 36), (3, 31, 33), "lamp", axes=axes, bevel=12)
	for k, (s, z) in enumerate(((30, 46), (30, -46), (74, 0))):
		p = put(s, side * 60, z)
		m.box(door, f"main.lamp.arm.{word}.{k}", (p + seat(p, -6)) / 2, (9, 9, abs(p[2] - seat(p, -6)[2]) / 2 + 3), "dark", bevel=2)
	back = put(80, 0, 60)
	m.tube(door, f"main.lamp.cable.{word}", [back, back + [6, side * 60, -30], seat([back[0] + 4, side * 1690, 0], 14), seat([back[0] + 8, side * 1880, 0], 12)], 6, "cable", columns=6)
	latch = closed(at3((9050.0, 2137.0, -1552.0)))     # the roller that holds it shut (three photos)
	stand = seat([9100.0, latch[1], 0], 6)     # it reaches ahead of the door's front edge on an arm
	m.box(door, f"main.latch.{word}", [9100.0, latch[1], (latch[2] + stand[2]) / 2], (14, 14, abs(latch[2] - stand[2]) / 2 + 9), "gear", bevel=4)
	m.box(door, f"main.latch.arm.{word}", [(9100.0 + latch[0]) / 2, latch[1], latch[2]], (32, 9, 9), "gear", bevel=3)
	m.tube(door, f"main.latch.roller.{word}", [latch - [5, 0, 0], latch + [16, 0, 0]], 15, "steel", columns=12)


def swept(m, nodes, box, cell=20.0):
	# How high each place of a bay is swept by the parts that move there: (stations, outs) -> the highest they come, all through their travel
	low, count = np.array(box[0], float), (np.ceil((np.array(box[1], float) - box[0]) / cell)).astype(int) + 1
	top = np.full(count, -9e9)
	rested, joints = rig.rest(m.parts, m.joints)
	clouds = {}
	for n in nodes:
		out = []
		for face in m.parts[n].faces:
			q = rested[n][list(face)]
			a, others = q[0], [(q[i], q[i + 1]) for i in range(1, len(q) - 1)]
			for b, c in others:
				k = int(min(40, max(1, np.ceil(max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b)) / cell))))
				u, v = np.meshgrid(np.arange(k + 1), np.arange(k + 1))
				inside = u + v <= k
				out.append(a + (b - a) * (u[inside][:, None] / k) + (c - a) * (v[inside][:, None] / k))
		clouds[n] = np.unique(np.round(np.concatenate(out) / (cell / 2)), axis=0) * (cell / 2)
	for t in np.linspace(0, 1, 21):
		for doors in ((0.0, 0.5) if t in (0, 1) else (0.5,)):     # shut, and open for the leg to pass
			drives, found = {"gear.main": t, "gear.nose": t, "gear.doors": doors}, {}
			for n, cloud in clouds.items():
				turn, shift = rig.chained(joints, n, lambda joint: drives.get(joint.get("drive"), 0.0), found)
				p = cloud @ turn.T + shift
				at = np.round((p[:, :2] - low) / cell).astype(int)
				ok = ((at >= 0) & (at < count)).all(1)
				np.maximum.at(top, (at[ok, 0], at[ok, 1]), p[ok, 2])

	def highest(stations, outs):
		a, b = (np.clip(np.floor((np.array([min(v), max(v)]) - low[k]) / cell).astype(int) + [0, 1], 0, count[k] - 1) for k, v in enumerate((stations, outs)))
		return float(top[a[0]:a[1] + 1, b[0]:b[1] + 1].max())
	return highest


def runs(highest, roof, a, b, wide, deep, least=140.0):
	# The stretches of a straight run under a roof, from a to b, where something `wide` and `deep` stays clear of what moves
	a, b = np.array(a, float), np.array(b, float)
	n = max(2, int(np.linalg.norm(b - a) / 25))
	p = a + (b - a) * np.linspace(0, 1, n + 1)[:, None]
	free = [highest((q[0] - wide, q[0] + wide), (q[1] - wide, q[1] + wide)) < roof(*q) - deep - 6 for q in p]
	out, start = [], None
	for i, ok in enumerate([*free, False]):
		if ok and start is None:
			start = i
		if not ok and start is not None:
			if np.linalg.norm(p[i - 1] - p[start]) >= least:
				out.append((p[start], p[i - 1]))
			start = None
	return out


def furnish(m, side, word):
	# What the main bay's roof carries: frames, pipes and boxes, guessed from the photos below, clear of the leg as it folds in under them
	roof = lambda s, y: float(ceiling(s, y))
	highest = swept(m, [n for n in m.parts if n.startswith(f"gear_{word}") and m.parts[n].faces], ((8800, min(side * 200, side * 2020)), (9800, max(side * 200, side * 2020))))
	for y in (330, 520, 710, 900, 1100, 1300, 1500, 1700, 1900):
		for k, (a, b) in enumerate(runs(highest, roof, (9010, side * y), (9630, side * y), 10, 20)):
			rib = np.array([[(s, side * y + out, roof(s, y) + up) for out, up in ((8, -20), (8, 1), (-8, 1), (-8, -20))] for s in np.linspace(a[0], b[0], max(2, int((b[0] - a[0]) / 70) + 1))])     # along the roof, which falls to the rear
			middle = rib.mean((0, 1))
			m.loft("airframe", f"main.rib.{word}.{y}.{k}", rib, "bay", closed=True, smooth=False)
			for end in (0, -1):
				m.cap("airframe", f"main.rib.{word}.{y}.{k}.{'ab'[end]}", rib[end], "bay", middle)
	for s, r in ((8960, 13), (9000, 9), (9040, 15), (9090, 8), (9130, 10), (9560, 15), (9600, 9), (9630, 11)):
		for k, (a, b) in enumerate(runs(highest, roof, (s, side * 250), (s + 40, side * 1900), r + 4, 2 * r + 14)):
			ends = []
			for one, other in ((a, b), (b, a)):     # turned up into the roof in a round bend
				one, way, high, bend = np.array(one, float), np.subtract(other, one) / np.linalg.norm(np.subtract(other, one)), roof(*one) - r - 14, r + 8
				ends.append([[*one, roof(*one) + 6], *([*(one + way * bend * (1 - np.cos(turn))), high + bend * (1 - np.sin(turn))] for turn in np.linspace(0, np.pi / 2, 5))])
			m.tube("airframe", f"main.pipe.{word}.{s}.{k}", [*ends[0], *ends[1][::-1]], r, "pipe", columns=8)
	for k, (s, y, a, b, c) in enumerate(((8960, 330, 60, 60, 70), (9040, 1180, 60, 70, 60), (9130, 1600, 70, 90, 80), (9560, 1180, 50, 60, 50), (9150, 1850, 60, 60, 70), (9600, 1450, 40, 80, 60))):
		room = roof(s, y) - highest((s - a, s + a), (side * y - b, side * y + b)) - 8
		if room > 24:
			m.box("airframe", f"main.box.{word}.{k}", (s, side * y, roof(s, y) - min(c, room) / 2), (a, b, min(c, room) / 2), "dark" if k % 2 else "bay", bevel=8)
	clutter(m, f"main.{word}", roof, (8960, 9640), sorted((side * 280, side * 980)), 34, 11 + side, highest)
	clutter(m, f"main.outer.{word}", roof, (9060, 9620), sorted((side * 1080, side * 1900)), 26, 21 + side, highest)
	for y in (300, 400, 500, 600, 700, 800, 900):     # stiffeners up the rear wall
		m.box("airframe", f"main.rear.{word}.{y}", (np.interp(y, *np.array(BAY_REAR, float).T[::-1]) - 4, side * y, -905), (6, 6, 130), "bay")


def clutter(m, name, roof, along, across, count, seed, highest):
	# What fills a bay's roof beyond what a photo tells apart: pipes, valves and looms lying along or across it, guessed, clear of what moves
	pick = np.random.default_rng(seed)
	for i in range(count):
		for _ in range(30):
			s, y = pick.uniform(*along), pick.uniform(*across)
			kind, size, flip = pick.integers(0, 4), pick.uniform(0.7, 1.3), pick.random() < 0.55
			z = roof(s, y) - 8
			long, bend = pick.uniform(110, 300), pick.uniform(-60, 60)
			if kind == 0:     # a loom or pipe with a bend in it
				line = [(s, y, z - 6), (s + long * 0.4, y, z - 10), (s + long * 0.6, y + bend, z - 12), (s + long, y + bend, z - 8)] if flip else [(s, y, z - 9), (s + bend, y + long * 0.3, z - 14), (s + bend, y + long * 0.8, z - 9)]
				line = np.array([(np.clip(a, along[0], along[1] + 60), np.clip(b, across[0] - 20, across[1] + 20), c) for a, b, c in line])
				for k in (0, -1):     # held to the roof at its ends
					line[k, 2] = roof(*line[k, :2]) - 7 * size + 1.5
				over, deep = (line.min(0)[:2], line.max(0)[:2]), 34
			elif kind == 1:   # a round body: an accumulator or filter
				over, deep = ((s, y - 24 * size), (s + 108 * size, y + 24 * size)), 34 + 22 * size
			else:
				over, deep = ((s - 34 * size, y - 22 * size), (s + 34 * size, y + 22 * size)), 36
			if highest((over[0][0], over[1][0]), (over[0][1], over[1][1])) < z - deep:
				break
		else:
			continue
		tone = pick.integers(0, 4)
		if kind == 0:
			m.tube("airframe", f"{name}.loom.{i}", line, 7 * size, ("cable", "pipe", "gear", "cable")[tone], columns=7)
		elif kind == 1:
			m.tube("airframe", f"{name}.valve.{i}", [(a, y, min(roof(s + 14, y), roof(s + 96 * size, y)) - 21 * size + 1.5) for a in (s, s + 14, s + 96 * size, s + 108 * size)], [12, 22 * size, 22 * size, 12], ("pipe", "gear", "bay", "pipe")[tone], columns=12)
		else:
			m.box("airframe", f"{name}.unit.{i}", (s, y, z - 5.5), (34 * size, 22 * size, 15), ("bay", "dark", "pipe", "gear")[tone], bevel=5)


def fit(m):
	nose(m)
	main(m)
