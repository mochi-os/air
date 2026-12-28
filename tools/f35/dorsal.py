# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The openings on the F-35A's upper side: the refuelling receptacle in the spine with its slipway and two leaves (facts.json `receptacle`),
# and the gun's muzzle door with the barrels behind it (`gun`). In the measuring frame. numpy only.
import numpy as np

import airframe
import doors
from solids import alike, beam, box, hose, mirrored, quads, real, rings, triangles, tube, turning, unit

X, Y, Z = np.eye(3)
R, G = airframe.FACTS.get("receptacle"), airframe.FACTS.get("gun")        # only the A has them
OUTLINE = np.array(R["outline"], float) if R else None        # the port leaf's, [aft, out]


def upper(low, high):
	# The port side of the closed upper skin between two stations, its fairing on it
	edge = airframe.slot(airframe.COWL)["edge"] + 1
	return triangles(airframe.swollen(airframe.Body("cowl").grid(np.arange(low, high + 0.1, 1.0))[:, edge:], 1))


def height(t, places):
	# The highest a skin stands over places [aft, out]
	p, out = np.atleast_2d(np.asarray(places, float)), []
	for q in p:
		near = t[((t[..., :2].min(1) <= q + 1e-6) & (t[..., :2].max(1) >= q - 1e-6)).all(1)]
		out.append(solved(near, q, (0, 1), 2))
	return np.array(out)


def solved(t, q, flat, along):
	# Where a line square to two of the axes last meets some triangles
	a, b, c = (t[:, k][:, flat] for k in range(3))
	u, v, w = b - a, c - a, q - a
	whole = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
	good = np.abs(whole) > 1e-9
	whole = np.where(good, whole, 1)
	m, n = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / whole, (u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]) / whole
	hit = good & (m > -1e-6) & (n > -1e-6) & (m + n < 1 + 1e-6)
	if not hit.any():
		raise SystemExit(f"nothing of the skin at {q}")
	return float((t[:, 0, along] + m * (t[:, 1, along] - t[:, 0, along]) + n * (t[:, 2, along] - t[:, 0, along]))[hit].max())


def bored(top):
	# The bore: its mouth's middle, the way the nozzle goes in, and the way up the wall it stands in. top(s): the skin's height beside the opening
	s, deep = R["slipway"][-1]
	slant = np.radians(R["bore"]["slant"])
	up = np.array([np.sin(slant), 0, np.cos(slant)])
	return np.array([s, 0, top(s) - deep]) + up * R["bore"]["up"], np.array([np.cos(slant), 0, -np.sin(slant)]), up


def refuelling():
	# Where the boom's nozzle seats, the way it goes in, and the forward end of the slipway's floor
	skin, (s, deep) = upper(288, 314), R["slipway"][0]
	top = lambda s: float(height(skin, [[s, 9.2]])[0])
	mouth, inward, _ = bored(top)
	return mouth + inward * R["bore"]["seat"], inward, np.array([s, 0, top(s) - deep])


def slipway(skin):
	# The port half of the opening's inside: straight sides, a shelf falling inboard, the sloping floor and the wall the bore stands in
	f, bore = np.array(R["slipway"], float), R["bore"]
	side, wide = OUTLINE[:, 1].max() - 0.15, R["floor"]
	top = lambda s: float(height(skin, [[s, 9.2]])[0])
	mouth, inward, up = bored(top)
	rows = [[[s, side, top(s) - min(0.4, deep / 2)], [s, side, top(s) - deep * 0.45], [s, R["shelf"][0], top(s) - deep * R["shelf"][1]], [s, wide, top(s) - deep], [s, 0, top(s) - deep]] for s, deep in f]
	# the wall across, square to the bore, its foot on the floor's end
	last = rows[-1]
	foot = np.array(last[-1])
	reach = lambda z: foot[0] + (z - foot[2]) * up[0] / up[2]
	head = top(OUTLINE[3, 0]) - 0.4
	wall = [[[reach(z), y, z] for y in (side, 0)] for z in np.linspace(foot[2], head, 6)]
	white = [quads(*(np.array(a)[None] for a in (p[:-1], q[:-1], q[1:], p[1:]))) for p, q in zip((r[:4] for r in rows), (r[:4] for r in rows[1:]))]
	floor = [quads(*(np.array(a)[None] for a in (p[3:4], q[3:4], q[4:5], p[4:5]))) for p, q in zip(rows, rows[1:])]
	white += [quads(*(np.array(a)[None] for a in (p[:1], q[:1], q[1:], p[1:]))) for p, q in zip(wall, wall[1:])]
	corner = [np.array(p) for p in last[:4]]        # the side runs on past the floor's end to the wall
	edge = [np.array([reach(z), side, z]) for z in np.linspace(foot[2], head, 6)]
	white.append(np.array([[corner[0], a, b] for a, b in zip(edge, edge[1:])] + [[corner[0], corner[1], edge[0]], [corner[1], corner[2], edge[0]], [corner[2], corner[3], edge[0]]]))
	ledge = np.array(rows[0], float)[::-1]
	edges = np.array([r[0] for r in rows] + [[reach(head), side, head]], float)

	def lift(v):        # where the skin's edge comes in to: the slipway's own forward edge, its sides, and the shelf behind the bore
		s, y = v[:, 0].clip(f[0, 0], reach(head)), v[:, 1].clip(0, side)
		fore, aft = v[:, 0] <= f[0, 0], v[:, 0] >= reach(head)
		z = np.where(fore, np.interp(y, ledge[:, 1], ledge[:, 2]), np.where(aft, head, np.interp(s, edges[:, 0], edges[:, 2])))
		return np.stack([s, np.where(fore | aft, y, side), z], 1)
	inside = np.array([304.0, 0.0, foot[2] + 6.0])

	def facing(t):
		out = []        # each strip by itself, wound alike along it
		for q in t:
			q = real(np.asarray(q, float).reshape(-1, 3, 3))
			n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
			out.append(alike(q, np.where(((inside - q.mean(1)) * n).sum(1)[:, None, None] < 0, q[:, ::-1], q)))
		return np.concatenate(out)

	at = doors.rim(skin, OUTLINE)        # from the skin's edge in to the slipway's own
	p, q = skin[at[:, 0], at[:, 1]], skin[at[:, 0], (at[:, 1] + 1) % 3]
	keep = (p[:, 1] > 0.01) | (q[:, 1] > 0.01)
	p, q = p[keep], q[keep]
	drop = lambda v: v - [0, 0, 0.25]
	rim = facing([doors.strip(q, p, drop(p), drop(q))])
	white.append(doors.strip(drop(q), drop(p), lift(p), lift(q)))
	ring = [(tube(mouth - inward * 0.6, mouth + inward * 0.5, bore["ring"], bore["ring"], n=28, bevel=0.2), "steel"), (hollow(mouth - inward * 0.75, inward, up, bore["radius"], bore["deep"]), "dark")]
	for y in (-1, 1):        # the latches' toggles either side of the bore
		ring.append((box(mouth - inward * 0.9 + Y * y * (bore["ring"] - 0.1), inward, Y, (1.4, 0.7, 1.6), 0.15), "steel"))
	return [(rim, "skin"), (facing(white), "white"), (facing(floor), "steel")], ring


def hollow(place, inward, up, radius, deep, n=28):
	# A bore's inside: a face at its mouth's plane, a wall and an end, seen from the mouth
	turn = np.linspace(0, 2 * np.pi, n, endpoint=False)
	round_ = place + radius * (np.cos(turn)[:, None] * Y + np.sin(turn)[:, None] * up)
	# drawn as a dark disc just proud of the ring's face: the bore is never seen into beyond it
	middle = np.broadcast_to(place, round_.shape)
	t = np.stack([middle, round_, np.roll(round_, -1, 0)], 1)
	n_ = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	return np.where(((n_ * inward).sum(1) > 0)[:, None, None], t[:, ::-1], t)


def leaf(piece, skin):
	# The port leaf: what was cut out made a door, with the guide wall that hangs along its hinge and stands up beside the nozzle when open
	out = unit(np.cross(piece[:, 1] - piece[:, 0], piece[:, 2] - piece[:, 0]).sum(0))
	made, w = doors.door(piece, OUTLINE, R["thick"], way=out), R["wall"]
	ends = np.array([[s, w["out"], height(piece, [[s, w["out"]]])[0] - 0.55 - w["deep"] / 2] for s in (w["from"], w["to"])])
	wall = beam(ends[0], ends[1], Z, [(0, w["deep"] + 0.6, w["thick"]), (1, w["deep"] + 0.6, w["thick"])], 0.06)
	return [(made["skin"], "skin"), (made["white"], "lining"), (wall, "white")]        # open, it lies grey side up


def mouth(grid, lifted, risen):
	# The small inlet's mouth: its fairing's upstanding front taken out of the skin and a recess built behind it, as if to port.
	# From the skin's rows of places before the fairings and after them and the latter's faces: (the skin, [(triangles, finish)])
	f, shape = airframe.FACTS["mouth"], airframe.FACTS["fairings"]["inlet"]["stations"]
	front, back = shape[0][0], shape[1][0]
	flat = quads(grid[:-1, :-1], grid[1:, :-1], grid[1:, 1:], grid[:-1, 1:])
	step = ((flat[..., 0] > front - 0.01) & (flat[..., 0] < back + 0.01)).all(1) & (np.abs(flat[..., 2].sum(1) - risen[..., 2].sum(1)) > 1e-6)
	row = int(np.argmin(np.abs(grid[:, 0, 0] - back)))
	over = np.flatnonzero(lifted[row, :, 2] - grid[row, :, 2] > 1e-6)
	over = slice(over[0] - 1, over[-1] + 2)
	rows = [k for k in range(row, len(grid)) if grid[k, 0, 0] <= back + f["deep"]]
	floor = grid[rows][:, over]
	roof = np.stack([floor[..., 0], floor[..., 1], np.maximum(np.minimum(lifted[row, over, 2] - grid[row, over, 2] - f["lip"], lifted[rows][:, over, 2] - floor[..., 2] - f["lip"]), 0) + floor[..., 2]], -1)
	lip = triangles(np.stack([lifted[row, over], roof[0]]))
	heart = floor[len(rows) // 2].mean(0) + [0, 0, 1.0]
	facing = lambda q, at: np.where(((at - q.mean(1)) * np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])).sum(1)[:, None, None] < 0, q[:, ::-1], q)
	up = lambda q: np.where(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])[:, 2][:, None, None] < 0, q[:, ::-1], q)
	base, end = up(real(flat[step])), triangles(np.stack([floor[-1], roof[-1]]))
	return real(risen[~step]), [(real(facing(lip, heart - [40.0, 0, 0])), "skin"), (base, "skin"), (up(real(triangles(floor))), "dark"), (up(real(triangles(roof)))[:, ::-1], "dark"), (real(facing(end, heart)), "dark")]


def opened(left, right):
	# The cowl's two sides (the starboard one as if to port) with the openings cut: (sides, fixed parts [(triangles, finish)], doors {node: items})
	fixed, lids = [], {}
	if not R:
		return (left, right), fixed, lids
	cut = lambda t: doors.cut(t, OUTLINE, above=True)
	(port, piece), (other, _) = cut(left), cut(right)
	half, ring = slipway(port)
	fixed += [(np.concatenate([t, mirrored(t)]), f) for t, f in half] + ring
	lids["receptacle_door_left"] = leaf(piece, port)
	lids["receptacle_door_right"] = [(mirrored(t), f) for t, f in lids["receptacle_door_left"]]
	plate = np.array(G["outline"], float)
	high = port[..., 2].min(1) > 5
	some, piece = doors.cut(port[high], plate, above=True)
	port = np.concatenate([port[~high], some])
	made = doors.door(piece, plate, G["thick"], lip=0.12, draw=0.2)
	lids["gun_door"] = [(made["skin"], "skin"), (made["white"], "white")]
	fixed += gun(some, piece, plate)
	return (port, other), fixed, lids


def gun(skin, piece, plate):
	# Behind the muzzle door: a dark trough under its opening and the four muzzles at its end
	b, at = G["barrels"], doors.rim(skin, plate)
	p, q = skin[at[:, 0], at[:, 1]], skin[at[:, 0], (at[:, 1] + 1) % 3]
	n = np.cross(piece[:, 1] - piece[:, 0], piece[:, 2] - piece[:, 0]).sum(0)
	middle, inward = piece.reshape(-1, 3).mean(0), -unit(n)
	inner = lambda v: middle + (v - middle) * 0.85 + inward * G["deep"]
	heart = np.broadcast_to(inner(middle[None]), p.shape)
	t = real(np.concatenate([doors.strip(q, p, inner(p), inner(q)), np.stack([inner(q), inner(p), heart], 1)]))
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	t = np.where((((middle + inward * G["deep"] / 2 - t.mean(1)) * n).sum(1) < 0)[:, None, None], t[:, ::-1], t)
	axis, barrels = np.array(b["muzzle"], float), []
	for k in range(b["count"]):
		a = np.pi / 4 + k * 2 * np.pi / b["count"]
		c = axis + b["circle"] * np.array([0, np.cos(a), np.sin(a)])
		barrels += [(tube(c, c + X * b["long"], b["radius"], n=14, bevel=0.1), "steel"), (hollow(c - X * 0.02, X, Z, b["bore"], 0, 12), "dark")]
	return [(t, "dark")] + barrels


def join(rig):
	if not R:
		return
	skin, h = upper(290, 319), R["hinge"]
	a, b = (np.array([s, h["out"], height(skin, [[s, 9.0]])[0] + h["over"]]) for s in (291.0, 318.0))
	swing = np.radians(R["swing"])
	axis = unit(b - a)
	axis = axis if (turning(axis, 0.1) @ -Y)[2] > 0 else -axis        # the leaf's inner edge goes up
	for side, m in (("left", np.array([1, 1, 1])), ("right", np.array([1, -1, 1]))):
		rig.add(f"receptacle_door_{side}", a * m, axis if side == "left" else -axis * m, "receptacle", lambda v: swing * float(v), steps=(0, 1))
	skin = upper(199, 218)
	p = [np.array([s, y, height(skin, [[s, y]])[0]]) for s, y in G["hinge"]]
	axis = unit(p[1] - p[0])
	axis = axis if (turning(axis, 0.1) @ Y)[2] > 0 else -axis        # its outer edge goes up
	rig.add("gun_door", p[0], axis, "gun", lambda v: np.radians(G["swing"]) * float(v), steps=(0, 1))


def reflectors():
	# The four radar reflectors of peacetime (facts.json `reflectors`), a node the engine leaves out unless asked: one part four times, its
	# foot sunk into the skin and its ridge square to it
	f, out = airframe.FACTS["reflectors"], {"skin": [], "steel": []}

	def skin(s, y, top):
		h = airframe.Body("cowl").half(np.array([float(s)]))[0]
		k = int(np.argmax(h[:, 0]))
		return float(np.interp(y, h[: k + 1, 0], h[: k + 1, 1]) if not top else np.interp(y, h[k:, 0][::-1], h[k:, 1][::-1]))
	turn = np.linspace(0, 2 * np.pi, 48, endpoint=False)
	c, d = np.cos(turn), np.sin(turn)
	shape = lambda half, wide, n: np.stack([half * np.sign(c) * np.abs(c) ** (2 / n), wide * np.sign(d) * np.abs(d) ** (2 / n)], 1)
	(long, wide), (ridge, crest) = f["foot"], f["ridge"]
	shift = f["rake"] + ridge / 2 - long / 2        # the ridge's middle behind the foot's
	for name, top in (("above", True), ("below", False)):
		s, y = f[name]
		on = lambda ds, dy: np.array([s + ds, y + dy, skin(s + ds, y + dy, top)])
		along, side = unit(on(6, 0) - on(-6, 0)), unit(on(0, wide) - on(0, -wide))
		up = unit(np.cross(along, side))
		up = up if (up[2] > 0) == top else -up
		side = np.cross(up, along)
		rows = []
		for u, inset in ((-0.2, 0), (0, 0), (0.45, 0), (0.86, 0), (0.94, 0.12), (0.98, 0.32), (1.0, 0.65)):
			t = max(u, 0)
			q = shape(long / 2 + (ridge - long) / 2 * t - inset, wide + (crest - wide) * t - inset, 2.6 + 1.6 * t)
			rows.append(on(0, 0) + up * f["height"] * u + along * (q[:, :1] + shift * t) + side * q[:, 1:])
		out["skin"].append(rings(rows))
		eye = on(0, 0) + up * (f["height"] + 0.4) + along * (shift - 0.4)
		a = np.linspace(0, 2 * np.pi, 13)
		out["steel"] += [tube(eye - up * 0.8, eye - up * 0.42, 0.16, n=10), hose([eye + side * 0.42 * np.cos(v) + up * 0.42 * np.sin(v) for v in a], 0.11, 8, 1)]
	return [(np.concatenate(out["skin"] + [mirrored(t) for t in out["skin"]]), "reflector"), (np.concatenate(out["steel"] + [mirrored(t) for t in out["steel"]]), "steel")]
