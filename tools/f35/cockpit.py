# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35A's canopy (glass, frame, inner bow and cord, swung forward about facts.json `canopy.hinge`) and what the outside views see
# under it: the tub, deck and pilot (facts.json `cockpit`) and the detailed cockpit's own hood, panels and seat (interior.py). In the
# measuring frame. numpy only.
import numpy as np

import airframe
from solids import beam, eared, hose, mirrored, rings, triangles, unit

X, Y, Z = np.eye(3)
C, K = airframe.FACTS["canopy"], airframe.FACTS["cockpit"]
at = lambda pairs, v: np.interp(v, *np.array(pairs, float).T)


def framed(p):
	# How far places on the hull lie inside the canopy's frame: over its lower edge, aft of its nose's zigzag, ahead of its rear seam
	s, y, z = p[..., 0], np.abs(p[..., 1]), p[..., 2]
	return np.minimum(z - at(C["frame"], s), np.minimum(s - at(C["nose"], y), at(C["rear"], y) - s))


def edges():
	# The seams round the canopy's frame and its glass, port side, on the built hull: {name: (n, 3)}, each from the centreline round to it again
	s = np.arange(60.0, 196, 1.0)
	h = airframe.hull(s)[:, airframe.slot(airframe.HULL)["chine"] :, 1:]
	cut = lambda v: (lambda i, t: h[i] * (1 - t) + h[i + 1] * t)(int(v - s[0]), (v - s[0]) % 1)
	over = lambda line, ys: [[v, y, np.interp(y, *cut(v)[::-1].T)] for y in ys for v in [float(at(line, y))]]
	def under(line, a, b):
		out = []
		for v in np.linspace(a, b, int(abs(b - a) / 1.5) + 2):
			q, z = cut(v), float(at(line, v))
			out.append([v, np.interp(z, np.maximum.accumulate(q[:, 1]), q[:, 0]), z])
		return out
	found = {}
	for name, ahead, foot, behind, front, back in (("frame", "nose", "frame", "rear", C["nose"][2], C["rear"][-2]), ("glass", "front", "glass", "back", C["front"][-2], C["back"][-2])):
		fore, side, aft = (np.array(e) for e in (over(C[ahead], np.linspace(0, front[0], 24)), under(C[foot], front[1], back[1]), over(C[behind], np.linspace(back[0], 0, 36))))
		fore[-1], aft[0] = (fore[-1] + side[0]) / 2, (side[-1] + aft[0]) / 2        # a corner is one point: read across the skin and up it, it lands a little apart
		found[name] = np.concatenate([fore, side[1:-1], aft])
	return found


def plates():
	# The pale plate on the inside of the glass each side of its front edge
	a, b, c, d = (np.array(p, float) for p in C["plate"]["corners"])
	u, v = np.meshgrid(np.linspace(0, 1, 7), np.linspace(0, 1, 4), indexing="ij")
	flat = (a * (1 - u[..., None]) + b * u[..., None]) * (1 - v[..., None]) + (d * (1 - u[..., None]) + c * u[..., None]) * v[..., None]
	s = np.arange(74.0, 92, 1.0)
	h = airframe.hull(s)[:, airframe.slot(airframe.HULL)["chine"] :, 1:]
	z = [[np.interp(y, *(h[int(k - 74)] * (1 - k % 1) + h[int(k - 74) + 1] * (k % 1))[::-1].T) for k, y in row] for row in flat]
	t = triangles(np.concatenate([flat, np.array(z)[..., None] - C["plate"]["under"]], -1))
	return np.concatenate([t, t[:, ::-1], mirrored(t), mirrored(t)[:, ::-1]])


def outline(s, low, lean=None, n=40):
	# The port half of the hull's section at a station, from a height up to the crown, evenly spaced: (n, 3). lean: [[out, aft], ...] the stations of a seam across it.
	# It follows the hull's own columns: sampled by height, it would step across the crown, which is level
	grid = np.array([float(s)]) if lean is None else np.arange(np.floor(min(k for _, k in lean)) - 1, max(k for _, k in lean) + 2.0, 1.0)
	h = airframe.hull(grid)
	h = h[:, h[len(grid) // 2, :, 1].argmax() :]
	if lean is None:
		path = h[0].copy()
	else:
		k = np.full(h.shape[1], grid.mean())
		for _ in range(40):
			path = np.stack([[np.interp(v, grid, h[:, j, c]) for c in range(3)] for j, v in enumerate(k)])
			k = (k + at(lean, path[:, 1])) / 2
	path[-1, 1] = 0
	z = np.maximum.accumulate(path[:, 2])
	first = int(np.searchsorted(z, low))
	if 0 < first < len(path):
		t = (low - z[first - 1]) / max(z[first] - z[first - 1], 1e-9)
		path = np.concatenate([[path[first - 1] + (path[first] - path[first - 1]) * t], path[first:]])
	path = path[np.r_[True, np.linalg.norm(np.diff(path, axis=0), axis=1) > 1e-6]]
	along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
	return np.stack([np.interp(np.linspace(0, along[-1], n), along, path[:, k]) for k in range(3)], 1)


def drawn(path, by):
	# A section's path drawn in by a distance across itself
	d = np.gradient(path, axis=0)
	n = np.stack([np.zeros(len(d)), d[:, 2], -d[:, 1]], 1)
	n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
	n = np.where((n[:, 1:2] * path[:, 1:2] + n[:, 2:3] * (path[:, 2:3] - 25) > 0), -n, n)
	n[-1] = [0, 0, -1]
	return path + n * np.asarray(by, float).reshape(-1, 1)


def bow(by=0.0, n=44, low=None):
	# The canopy's bow, foot to foot: rows of its section's corners. by: how far inside the pilot's own bow it lies, for the outside views' one
	b = C["bow"]
	stations = np.arange(b["station"] - 8, b["station"] + 8.1, 1.0)
	outlines = [outline(s, b["foot"] if low is None else low, n=n) for s in stations]

	def edge(off, near, share=0.0):        # a line along the bow, `off` aft of its middle, under the glass by `near` and a share of its depth there
		paths = np.stack([drawn(o, near + share * at(b["deep"], o[:, 2])) for o in outlines])
		q = paths[len(stations) // 2]
		for _ in range(4):
			s = b["station"] + at(b["lean"], q[:, 2]) + off
			q = np.stack([[np.interp(v, stations, paths[:, k, i]) for i in range(3)] for k, v in enumerate(s)])
		return np.concatenate([q, (q[:-1] * [1, -1, 1])[::-1]])

	half = b["wide"] / 2
	port = [(half, 0.3, 0), (half + 0.05, 0.85, 0), (half - 0.05, 1.4, 0), (half - 0.2, -0.45, 1), (half - 0.5, 0, 1)]
	corners = [(-u, v, k) for u, v, k in port] + port[::-1]
	return np.stack([edge(u - np.sign(u) * by, v if v == 0.3 else v - by, k) for u, v, k in corners], 1)


def shell(t, thick, along=None):
	# A skin's inner side and the walls that close its edge: the skin drawn in along its own normals
	key = np.round(t.reshape(-1, 3), 3)
	place, index = np.unique(key, axis=0, return_inverse=True)
	index = index.reshape(-1)
	face = np.repeat(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), 3, 0)
	n = np.stack([np.bincount(index, face[:, k], len(place)) for k in range(3)], 1)
	n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
	inner = (place - n * thick)[index].reshape(-1, 3, 3)
	f = index.reshape(-1, 3)
	edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
	code = edges.min(1) * len(place) + edges.max(1)
	_, first, count = np.unique(code, return_index=True, return_counts=True)
	e = edges[first[count == 1]]
	a, b = place[e[:, 0]], place[e[:, 1]]
	p, q = a - n[e[:, 0]] * thick, b - n[e[:, 1]] * thick
	walls = np.concatenate([np.stack([b, a, p], 1), np.stack([b, p, q], 1)])
	return inner[:, ::-1], walls


def egg(middle, size, forward=X, up=Z, n=18, m=12, shape=None):
	# A rounded form: half sizes along forward, across and up; shape(unit places) -> factor, to swell or flatten it
	f = unit(forward)
	u = unit(np.asarray(up, float) - (np.asarray(up, float) @ f) * f)
	v = np.cross(u, f)
	lat = np.linspace(-np.pi / 2 + 0.06, np.pi / 2 - 0.06, m)
	turn = np.linspace(0, 2 * np.pi, n, endpoint=False)
	rows = []
	for a in lat:
		p = np.stack([np.cos(a) * np.cos(turn), np.cos(a) * np.sin(turn), np.full(n, np.sin(a))], 1)
		p = p * (shape(p)[:, None] if shape else 1.0) * np.asarray(size, float)
		rows.append(np.asarray(middle, float) + p[:, :1] * f + p[:, 1:2] * v + p[:, 2:] * u)
	return rings(rows)


def limb(places, radii, n=14):
	# A limb: rounds of changing size along places, flattened by a tenth
	p = np.asarray(places, float)
	d = np.gradient(p, axis=0)
	rows = []
	a = unit(np.cross(d[0], Z) if abs(unit(d[0])[2]) < 0.9 else np.cross(d[0], X))
	turn = np.linspace(0, 2 * np.pi, n, endpoint=False)
	for c, u, r in zip(p, d, radii):
		u = unit(u)
		a = unit(a - (a @ u) * u)
		rows.append(c + r * (np.cos(turn)[:, None] * a + 0.9 * np.sin(turn)[:, None] * np.cross(u, a)))
	return rings(rows)


def canopy(glass, frame):
	# The canopy's node from its glass and frame cut from the port hull
	both = lambda t: np.concatenate([t, mirrored(t)])
	inside, walls = shell(frame, C["thick"])
	out = [(both(glass), "canopy"), (both(frame), "skin"), (both(np.concatenate([inside, walls])), "interior"), (plates(), "placard")]
	b = C["bow"]
	out.append((rings(bow(0.1)), "interior"))
	crown = [[s, 0.0, float(airframe.hull(np.array([s]))[0][-1, 2]) - 0.35] for s in np.linspace(b["station"] + 1, C["cord"][1], 14)]
	out.append((hose(crown, 0.22, 6, 2), "cord"))
	# the hinge's two gooseneck arms, from the frame's front down to the sill
	h, turn = C["hinge"], -np.radians(C["hinge"]["open"])        # their places are read raised, and turned back to shut
	back = [[h["place"][0] + (s - h["place"][0]) * np.cos(turn) - (z - h["place"][1]) * np.sin(turn), h["place"][1] + (s - h["place"][0]) * np.sin(turn) + (z - h["place"][1]) * np.cos(turn)] for s, z in C["arm"]]
	arms = [beam([a[0], y, a[1]], [b[0], y, b[1]], Y, [(-0.04, 1.5, 3.0), (1.04, 1.5, 3.0)], 0.2) for a, b in zip(back, back[1:]) for y in (-7.0, 7.0)]
	out.append((np.concatenate(arms), "white"))
	return out


def pilot():
	p = {k: np.array(v, float) for k, v in K["pilot"].items() if not isinstance(v, str)}
	suit, vest, dark, visor, skin = [], [], [], [], []
	head = p["head"]
	# the helmet: a shell swollen behind, the visor's wide brow, the mask and its hose
	swell = lambda q: 1.0 + 0.10 * np.clip(q[:, 0], 0, 1) * (q[:, 2] > -0.4) - 0.10 * np.clip(-q[:, 2] - 0.35, 0, 1)
	dark.append(egg(head, (5.7, 4.9, 5.6), X, Z, 22, 14, swell))
	visor.append(egg(head + [-2.2, 0, 0.9], (4.3, 4.75, 3.3), X, Z + X * 0.18, 20, 10))
	dark.append(beam(head + [-1.6, -4.6, 4.2], head + [-1.6, 4.6, 4.2], X, [(0, 4.0, 1.2), (0.3, 5.4, 2.0), (0.7, 5.4, 2.0), (1, 4.0, 1.2)], 0.5))
	dark.append(egg(head + [-3.9, 0, -3.6], (2.7, 2.4, 2.5), X, Z, 14, 8))
	skin.append(limb([head + [0.8, 0, -4.4], p["neck"], p["chest"] + [1.5, 0, 6]], [2.9, 2.7, 3.4]))
	dark.append(hose([head + [-5.4, 0.4, -4.6], head + [-6.6, 1.2, -8.0], p["chest"] + [-4.8, 3.0, 3.0], p["chest"] + [-4.4, 5.0, -2.0]], 0.75, 9))
	suit.append(limb([p["hip"] + [0, 0, -2], p["hip"] + [0.8, 0, 3], (p["hip"] + p["chest"]) / 2, p["chest"], p["chest"] + [0.8, 0, 5]], [6.8, 7.0, 6.6, 7.4, 5.2], 18))
	vest.append(beam(p["chest"] + [-1.6, 0, -8], p["chest"] + [-0.6, 0, 5.2], Y, [(0, 13.0, 11.0), (0.5, 15.0, 12.4), (1, 11.0, 9.0)], 2.4))
	for y in (-3.6, 3.6):        # the harness's straps
		dark.append(beam(p["chest"] + [-7.6, y, -7], p["chest"] + [-4.6, y * 0.9, 5.4], Y, [(0, 1.8, 0.5), (1, 1.8, 0.5)], 0.1))
	for y in (-1, 1):
		s = p["shoulder"] * [1, y, 1]
		e, h = p["elbow"] * [1, y, 1], p["hand"] * [1, y, 1]
		suit.append(limb([s + [0.4, -y * 2.2, 0.4], s, (s + e) / 2, e, (e + h) / 2, h + (e - h) * 0.12], [3.2, 3.1, 2.5, 2.3, 2.0, 1.5]))
		dark.append(egg(h, (2.6, 1.7, 1.5), h - e, Z, 12, 8))
		k, f, hip = p["knee"] * [1, y, 1], p["foot"] * [1, y, 1], p["hip"] * [1, 0, 1] + [0, y * 4.0, 0]
		suit.append(limb([hip, (hip + k) / 2, k, (k + f) / 2, f], [4.4, 3.8, 3.0, 2.6, 2.1]))
		dark.append(beam(f + [2.0, 0, -1.5], f + [-8.0, 0, -0.5], Y, [(0, 3.4, 4.4), (0.45, 3.8, 3.6), (1, 3.2, 2.0)], 0.8))
	return [(np.concatenate(suit), "suit"), (np.concatenate(vest), "vest"), (np.concatenate(dark), "helmet"), (np.concatenate(visor), "visor"), (np.concatenate(skin), "suit")]


def tub():
	# The cockpit's shell: sills under the canopy's frame, side walls, floor, the rear deck and the panel closing the turtledeck behind
	t = K["tub"]
	s = np.unique(np.concatenate([np.arange(69.0, t.get("end", 181), 3.0), [115.0, t.get("last", 170.0)]]))
	h = airframe.hull(s)
	rows = []
	for k, r in zip(s, h):
		top = r[r[:, 1].argmax() :]
		z = float(at(C["frame"], k)) if k <= 178 else float(at(C["frame"], 178))
		y = float(np.interp(z, np.maximum.accumulate(top[:, 2]), top[:, 1]))
		y1, y2 = max(y - 1.0, 0.6), max(y - 3.4, 0.5)
		floor = max(float(at(t["floor"], k)), 0)
		shelf = min(float(at(t["shelf"], k)), z - 1.2)
		inner = min(y2 - 0.1, float(at(t["inner"], k)))
		under = float(np.interp(z - 0.12, np.maximum.accumulate(top[:, 2]), top[:, 1])) - 0.05        # a lip under the skin's edge, or the ground shows past it with the canopy up
		rows.append([[k, under, z - 0.12], [k, y - 0.15, z - 0.05], [k, y1, z + 0.55], [k, y2, z + 0.35], [k, y2, shelf], [k, inner, shelf], [k, inner, floor], [k, 0.0, floor]])
	r = np.array(rows)
	side = triangles(r)
	if np.cross(side[:, 1] - side[:, 0], side[:, 2] - side[:, 0])[:, 2].sum() < 0:        # one way round throughout: the deck behind the seat stands above the shelf, and its step looks out
		side = side[:, ::-1]
	ends = []
	for ring, way in ((r[0], 1.0), (r[-1], -1.0)):
		q = np.concatenate([ring[2:], [[ring[0, 0], 0, ring[2, 2]]]])
		f = q[eared(q[:, 1:])]
		n = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])[:, 0]
		ends.append(np.where((n * way < 0)[:, None, None], f[:, ::-1], f))
	shell_ = np.concatenate([side] + ends)
	return np.concatenate([shell_, mirrored(shell_), bulkhead()])


def bulkhead():
	# The dark panel behind the seat: it rises from the deck in a quarter round to the lip the canopy's rear seam shuts on
	p = K["tub"]["panel"]
	lip = drawn(outline(0, p["sill"], lean=C["rear"], n=22), 0.6)
	along = np.linspace(0, 1, len(lip))
	foot = np.stack([p["foot"][0] + (p["foot"][1] - p["foot"][0]) * along**0.7, lip[0, 1] * (1 - along), np.full(len(lip), p["deck"])], 1)
	u = np.linspace(0, np.pi / 2, 12)[:, None, None]
	run = lip - foot
	g = foot + run * np.concatenate([1 - np.cos(u), (np.sin(u) + 1 - np.cos(u)) / 2, np.sin(u)], -1)
	f = np.concatenate([triangles(np.stack([foot - [0, 0, 4.2], foot])), triangles(g)])        # down through the deck, which falls away under it to the sides
	n = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])
	middle = f.mean(1)
	f = np.where(((n * (np.array([150, 0, 55.0]) - middle)).sum(1) < 0)[:, None, None], f[:, ::-1], f)
	rim = drawn(outline(0, p["sill"], lean=C["rear"], n=22), 0.35)        # inside the skin's facets
	edge = triangles(np.stack([lip, rim]))
	n = np.cross(edge[:, 1] - edge[:, 0], edge[:, 2] - edge[:, 0])
	edge = np.where((n[:, 0] > 0)[:, None, None], edge[:, ::-1], edge)
	f = np.concatenate([f, edge])
	f = np.concatenate([f, f[:, ::-1]])        # seen from either side with the canopy up
	return np.concatenate([f, mirrored(f)])


def fittings():
	# What the outside views see under the glass: the tub, and in it the detailed cockpit (interior.py) at rest, less its own shell and
	# canopy, its pedals and what is too small to see from out there, its soft and moulded forms cut coarser
	import interior
	m, out = interior.assemble(0.38), [(tub(), "interior")]
	for node, items in sorted(m.nodes.items()):
		if node not in ("fixed", "stick_pitch", "stick_roll", "stick_trigger", "stick_paddle", "throttle") and not node.startswith("seat_"):        # nor the grips' buttons
			continue
		for (t, finish), region in zip(items, m.regions[node]):
			if region not in ("shell", "canopy", "pedals", "trim", "boxes", "stowage") and finish not in ("screw", "metal", "lens", "stitch", "tan", "teal"):
				out.append((t, {"screen": "display", "glassy": "glass"}.get(finish, f"pit_{finish}")))
	return out
