# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-22's faces, assembled from airframe.py's shapes: {node: [(triangles, finish), ...]} in the working frame
# (station, waterline, buttline), wound to face out in it. numpy only.
import numpy as np

import airframe as air

MIRROR = np.array([1.0, 1.0, -1.0])


def triangles(grid, flip=False, closed=False):
	# Two triangles a cell of a grid of points
	g = np.concatenate([grid, grid[:, :1]], 1) if closed else grid
	a, b, c, d = g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]
	t = np.concatenate([np.stack([a, b, c], -2).reshape(-1, 3, 3), np.stack([a, c, d], -2).reshape(-1, 3, 3)])
	return t[:, ::-1] if flip else t


def solid(rings, middle=None):
	# A closed tube of rings with its ends capped, turned out by the volume it holds
	g = np.asarray(rings, float)
	t = [triangles(g, closed=True)]
	for ring, turn in ((g[0], 1), (g[-1], -1)):
		c = np.broadcast_to(ring.mean(0), ring.shape)
		t.append(np.stack([c, ring, np.roll(ring, -1, 0)], 1)[:, ::turn])
	t = np.concatenate(t)
	o = t - g.mean((0, 1))
	return t if np.einsum("ij,ij", o[:, 0], np.cross(o[:, 1], o[:, 2])) < 0 else t[:, ::-1]      # the frame is left-handed


def both(t):
	return np.concatenate([t, (t * MIRROR)[:, ::-1]])


def stations(first, last, spacing=3.0, also=()):
	n = max(2, int(np.ceil((last - first) / spacing)) + 1)
	return np.unique(np.round(np.concatenate([np.linspace(first, last, n), [v for v in also if first < v < last]]), 4))


def top(shape, fine, last=616, also=()):
	# Above the sharp edge; its canopy the faces over the sill between the glass's ends
	skin = air.Skin("top", shape)
	s = np.unique(np.concatenate([[0, .6, 1.5, 3, 5, 8], stations(12, last, fine, (*shape["breaks"], *also))]))
	g = skin.grid(s)
	return g, skin.slots()


def glazed(g, slot, shape):
	# Which cells of the top skin are the canopy's glass
	c = shape["canopy"]
	s, half = (g[:-1, :-1] + g[1:, 1:]).T[0].T / 2, (g[:-1, :-1] + g[1:, 1:])[..., 2] / 2
	column = np.arange(g.shape[1] - 1)[None]
	return (column >= slot["sill"]) & (s > c["front"] + c["rake"] * half) & (s < c["back"] - c["bow"] * half ** 2)


def cowl(shape, fine, last=616):
	# Below the sharp edge, each column starting on the inlet's lip, or inboard of it on the notch to the centreline
	skin, mouth = air.Skin("cowl", shape), air.Mouth(shape)
	count = skin.half(np.array([300.0])).shape[1]
	start = np.full(count, 225.0)
	inner, tip = mouth.corner["lower_inner"], shape["notch"]
	for _ in range(40):
		p = skin.half(start)[np.arange(count), np.arange(count)]
		lip = mouth.station(p[:, 1], p[:, 0])
		start += (np.where(p[:, 0] < inner[2], np.interp(p[:, 0], [0, inner[2]], [tip, inner[0]]), lip) - start) * .7
	aft = stations(300, last, fine)
	share = np.linspace(0, 1, 26)[:-1, None]
	s = np.concatenate([start + (300 - start) * share, np.broadcast_to(aft[:, None], (len(aft), count))])
	h = skin.half(s.ravel()).reshape(*s.shape, count, 2)[:, np.arange(count), np.arange(count)]
	return np.stack([s, h[..., 1], h[..., 0]], -1), skin.slots()


def duct(shape):
	# The inlet's inside: from the lip's inner edge aft, inboard and up, to the dark
	c, d = air.Mouth(shape).corner, shape["duct"]
	ring = []
	names = ("upper_inner", "upper_outer", "lower_outer", "lower_inner")
	p = np.stack([c[n] for n in names])
	for k in range(4):
		for t in np.linspace(0, 1, 9)[:-1]:
			ring.append(p[k] * (1 - t) + p[(k + 1) % 4] * t)
	ring = np.array(ring)
	middle = p.mean(0)
	rings = [ring]
	for along, shrink, up, out in d["rings"]:
		q = middle + (ring - middle) * [1, shrink, shrink] + [along, up, out]
		q[:, 0] = ring[:, 0] * (1 - min(1, along / 60)) + (middle[0] + 60) * min(1, along / 60) + max(0, along - 60) if along > 6 else ring[:, 0] + along
		rings.append(q)
	return np.stack(rings)


def boom(shape, side_columns=13):
	# One tail boom from the engines' skirts to its swept aft edge: a closed ring at each share of the way
	b = shape["boom"]
	across = np.linspace(b["inner"][0], b["outer"][0], side_columns)
	read = lambda key, k: np.interp(across, [b["inner"][0], b["middle"][0], b["outer"][0]], [b[n][k] for n in ("inner", "middle", "outer")])
	end, tip, top_, low = (read(None, k) for k in range(1, 5))
	rings = []
	for t in np.linspace(0, 1, 15):
		s = b["start"] + (end - b["start"]) * t
		u, v = top_ + (tip - top_) * t ** b["fall"][0], low + (tip - low) * t ** b["fall"][1]
		rings.append(np.concatenate([np.stack([s, np.maximum(u, v + .12), across], -1), np.stack([s, v, across], -1)[::-1]]))
	return np.stack(rings)


def stinger(shape):
	return np.stack([[[s, up, half], [s, low, half * k], [s, low, -half * k], [s, up, -half]] for s, half, up, low, k in shape["stinger"]])


def nozzle(shape):
	# One engine's nozzle: its upper and lower flaps, each ending in a point, and the side walls between them
	n = shape["nozzle"]
	mid, half = n["middle"], n["half"]
	b = np.linspace(-1, 1, 13)
	out = {}
	for name, sign in (("upper", 1), ("lower", -1)):
		f = n[name]
		rings = []
		for t in np.linspace(0, 1, 9):
			end = f["tip"][0] - np.abs(b) * (f["tip"][0] - f["corner"])
			s = n["start"] + (end - n["start"]) * t
			w = (f["start"] - sign * f["crown"] * b ** 2) * (1 - t) + f["tip"][1] * t + sign * f["bulge"] * np.sin(np.pi * t)
			outer = np.stack([s, w, mid + b * half], -1)
			inner = outer - [0, sign * (.25 + 2.0 * (1 - t)), 0]
			rings.append(np.concatenate([outer, inner[::-1]]))
		out[name] = np.stack(rings)
	walls = []
	for side in (-1, 1):
		p = [[s, w, mid + side * half] for s, w in n["wall"]]
		walls.append(np.stack([np.array(p), np.array(p) + [0, 0, side * n["thick"]]]))
	return out, walls


def nodes(shape=None, fine=3.0):
	shape = shape or air.SHAPE
	out = {}
	g, slot = top(shape, fine)
	glass = glazed(g, slot, shape)
	cells = triangles(g, True)
	mask = np.concatenate([glass.ravel()] * 2)
	out["airframe"] = [(both(cells[~mask]), "skin")]
	out["canopy"] = [(both(cells[mask]), "canopy")]
	front = air.Skin("front", shape).grid(np.unique(np.concatenate([[0, .6, 1.5, 3, 5, 8], stations(12, 266, fine)])))
	out["airframe"].append((both(triangles(front, True)), "skin"))
	low, _ = cowl(shape, fine)
	out["airframe"].append((both(triangles(low, True)), "skin"))
	d = duct(shape)
	out["airframe"].append((both(triangles(d[:3], closed=True)), "lip"))
	out["airframe"].append((both(triangles(d[2:], closed=True)), "dark"))
	out["airframe"].append((both(solid(boom(shape))), "skin"))
	out["airframe"].append((solid(stinger(shape)), "skin"))
	flaps, walls = nozzle(shape)
	out["nozzle"] = [(both(solid(r)), "nozzle") for r in flaps.values()] + [(both(solid(w)), "nozzle") for w in walls]
	out["wing"] = [(both(solid(air.Panel("wing", shape).grid(fine * 3))), "skin")]
	out["tailplane"] = [(both(solid(air.Panel("tailplane", shape).grid(fine * 3))), "skin")]
	out["fin"] = [(both(solid(air.Panel("fin", shape).grid(fine * 3))), "skin")]
	return out
