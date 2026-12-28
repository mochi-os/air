# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The 25 mm gun pod under the B's and C's middle line (facts.json `pod`): one hull with the gun in it, hung by a fairing cut to each
# jet's own belly. A part of its own the engine shows when the pod is carried. The A has its gun inside and no pod. numpy only.
import numpy as np

import airframe
import doors
from solids import alike, closed, mirrored, quads, real, rings, triangles, tube

F = airframe.FACTS["pod"] if "fairing" in airframe.FACTS["pod"] else None
X, Y, Z = np.eye(3)


def section(s, columns=26):
	# The hull's outline at a station, port, from its top over the widest place to the keel: an ellipse above the joint along its sides
	# and one below it, the upper squarer toward the tail
	wide, middle, top, keel = (float(airframe.curved(np.array(F["hull"])[:, [0, k]].tolist())(s)) for k in (1, 2, 3, 4))
	n = float(np.interp(s, *np.array(F["square"], float).T))
	t = np.linspace(np.pi / 2, 0, columns)
	up = np.stack([wide * np.cos(t) ** (2 / n), middle + (top - middle) * np.sin(t) ** (2 / n)], 1)
	low = np.stack([wide * np.cos(t) ** (2 / F["round"]), middle + (keel - middle) * np.sin(t) ** (2 / F["round"])], 1)[::-1]
	return np.concatenate([up, low[1:]])


def sliced(s):
	# The height of the tail's slanted face at a station
	first, high, fall = F["tail"]["cut"][:3]
	return high - (s - first) * fall


def under(t):
	# Faces cut off along the slanted face's plane, what lies below it kept
	out, d = [], sliced(t[..., 0]) - t[..., 2]
	for f, h in zip(t, d):
		if (h >= 0).all():
			out.append(f)
		elif (h > 0).any():
			q = []
			for k in range(3):
				n = (k + 1) % 3
				if h[k] >= 0:
					q.append(f[k])
				if h[k] * h[n] < 0:
					q.append(f[k] + (f[n] - f[k]) * h[k] / (h[k] - h[n]))
			out += [np.array([q[0], q[k], q[k + 1]]) for k in range(1, len(q) - 1)]
	return real(np.array(out))


def face():
	# The slanted face, port: how far out its edge stands, station by station
	first, last = F["tail"]["cut"][0], F["hull"][-1][0]
	rows = np.unique(np.concatenate([np.linspace(first + 0.02, first + 1, 8), np.linspace(first + 1, last, 24), F["tail"]["vent"]]))
	wide = []
	for s in rows:
		h = section(s, 90)[:90]
		wide.append(np.interp(-sliced(s), -h[:, 1], h[:, 0]) if sliced(s) < h[0, 1] else 0.0)
	return rows, np.array(wide)


def stations():
	first, last = F["hull"][0][0], F["hull"][-1][0]
	return np.unique(np.round(np.concatenate([np.arange(first, 332, 1.0), np.arange(332, 404, 4.0), np.arange(404, 432, 1.5), np.arange(432, last, 0.75), [r[0] for r in F["hull"]]]), 3))


def ringed(s, columns=26):
	# A section as it is drawn: the nose stops at the muzzle's wall and does not stand in its bore
	h, (middle, wide, high) = section(s, columns), F["horn"]["wall"]
	if s < 330:
		far = np.hypot(h[:, 0] / wide, (h[:, 1] - middle) / high)
		t = np.linspace(np.pi / 2, -np.pi / 2, len(h))
		h = np.where((far < 1)[:, None], np.stack([wide * np.cos(t), middle + high * np.sin(t)], 1), h)
	return h


def hull(columns=26):
	# The hull's faces, and those of the opening in its tail: (skin, dark)
	rows, last = stations(), F["hull"][-1][0]
	band = lambda g: real(quads(g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]))
	out = lambda t: alike(t, facing(t, lambda c: np.column_stack([np.zeros(len(c)), c[:, 1], c[:, 2] + 49.9])))
	port = np.array([np.column_stack([np.full(2 * columns - 1, s), ringed(s, columns)]) for s in rows])
	upper, lower = port[:, :columns], port[:, columns - 1 :]
	sides, down = under(out(band(upper))), out(band(lower))
	end = under(out(np.stack([np.broadcast_to([last, 0, -50.3], port[-1][1:].shape), port[-1][1:], port[-1][:-1]], 1)))
	level = lambda t: facing(t, lambda c: np.broadcast_to(Z, c.shape))
	at, wide = face()
	low, up = F["tail"]["vent"]
	line = lambda y, some: np.column_stack([at[some], y[some], sliced(at[some])])
	strip = lambda y, x, some: level(real(quads(line(y, some)[:-1], line(y, some)[1:], line(x, some)[1:], line(x, some)[:-1])))
	rim, vent = np.maximum(wide - F["tail"]["cut"][3], wide * 0.3), (at >= low) & (at <= up)
	if "edge" not in F["tail"]:        # a vent let into the slanted face
		skin = np.concatenate([sides, down, end, strip(wide, rim, at > 0), strip(rim, rim * 0, at <= low), strip(rim, rim * 0, at >= up)])
		dark = strip(rim, rim * 0, vent)
		return np.concatenate([skin, mirrored(skin)]), np.concatenate([dark, mirrored(dark)])
	# The face stands open, and the opening runs on round the starboard side, over a ledge along the joint: the skin ends along its edge there
	turned, ends, wall = F["tail"]["from"], np.array(F["tail"]["edge"], float), F["tail"]["wall"]        # the edge: [height, station] down the side
	short = upper.copy()
	for k in range(columns):
		stop = turned
		for _ in range(30):        # where this column meets the edge
			stop = 0.5 * stop + 0.5 * float(np.interp(-section(stop, columns)[k, 1], -ends[:, 0], ends[:, 1]))
		for i, s in enumerate(rows):
			if s > turned:
				w = turned + (s - turned) * (stop - turned) / (last - turned)
				short[i, k] = [w, *section(w, columns)[k]]
	lined = lambda g: band(np.where(np.arange(3) == 0, g, (g + [0, 0, 49.9]) * (1 - wall / 6) - [0, 0, 49.9]))
	after = lambda g: g[rows >= F["tail"]["deep"]]
	inward = lambda t: out(t)[:, ::-1]
	shell = np.concatenate([under(inward(lined(after(upper)))), mirrored(inward(lined(after(short))))])
	joint = np.array([[s, *section(s, columns)[columns - 1]] for s in rows if s >= F["tail"]["deep"]])
	inner = np.column_stack([joint[:, 0], np.maximum(joint[:, 1] - F["tail"]["lip"], 0), joint[:, 2]])
	ledge, floor = level(real(quads(joint[:-1], joint[1:], inner[1:], inner[:-1]))), level(real(quads(inner[:-1], inner[1:], inner[1:] * [1, 0, 1], inner[:-1] * [1, 0, 1])))
	g = (after(upper)[0] + [0, 0, 49.9]) * [1, 1 - wall / 6, 1 - wall / 6] - [0, 0, 49.9]
	head = facing(real(quads(g[:-1], g[1:], g[1:] * [1, 0, 1], g[:-1] * [1, 0, 1])), lambda c: np.broadcast_to(X, c.shape))
	skin = np.concatenate([sides, strip(wide, rim, at > 0), mirrored(out(band(short))), down, mirrored(down), end, mirrored(end), ledge, mirrored(ledge)])
	return skin, np.concatenate([shell, floor, mirrored(floor), head, mirrored(head)])


def facing(t, way):
	# Faces turned to look along a direction given at their middles
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	return np.where(((n * way(t.mean(1))).sum(1) < 0)[:, None, None], t[:, ::-1], t)


def leaning(s, z):
	# How far out the fairing's side stands at a station and height, aft of its corner
	f = F["fairing"]
	head = np.interp(s, *np.array(f["side"], float).T)
	return np.maximum(head - f["lean"] * (f["level"] - z), 0.35)


def outline(z):
	# The fairing's outline level at a height, port, from its prow to its rear edge: [(aft, out)]
	f = F["fairing"]
	drop = f["level"] - z
	prow, corner = f["prow"][0] + drop * f["prow"][1], f["corner"][0] + drop * f["corner"][1]
	bend, rear = f["bend"], f["rear"][0] + drop * f["rear"][1]
	flank = np.unique(np.concatenate([np.linspace(corner, 345, 4), np.arange(355, bend - 5, 15.0), [bend]]))
	side = [(s, float(leaning(s, z))) for s in flank]
	back = [(side[-1][0] + (rear - side[-1][0]) * u, side[-1][1] + (0.35 - side[-1][1]) * u) for u in (0.25, 0.5, 0.75)]
	return [(prow, 0.0), (prow + 0.25, 0.55), (prow + 0.8, 1.0), *side, *back, (rear, 0.35), (rear + 0.05, 0.0)]


def belly():
	# The underside's height over the places the fairing covers
	body, kept = airframe.Body("cowl"), {}

	def under(s, y):
		k = round(float(s), 1)
		if k not in kept:
			h = np.asarray(body.half(np.array([k]))[0])
			kept[k] = h[: np.argmax(h[:, 0]) + 1]
		h = kept[k]
		return float(np.interp(abs(y), h[:, 0], h[:, 1]))
	return under


def fairing():
	f, under = F["fairing"], belly()
	low = np.array([np.interp(s, *np.array(f["foot"], float).T) for s, _ in outline(f["level"])])
	steps = np.linspace(0, 1, 7)
	rows = []
	for u in steps:        # each ring a share of the way from the belly to the foot, inside the hull
		z = np.full(len(outline(f["level"])), f["level"], float)
		for _ in range(10 if u < 1 else 1):
			at = np.array([outline(h)[k] for k, h in enumerate(z)])
			head = np.array([under(s, y) + f["sunk"] for s, y in at])
			z = head + u * (low - head)
		at = np.array([outline(h)[k] for k, h in enumerate(z)])
		half = np.column_stack([at, z])
		rows.append(np.concatenate([half, half[-2:0:-1] * [1, -1, 1]]))
	r = np.array(rows)
	n = np.roll(r, -1, 1)
	flat = lambda q: np.concatenate([triangles(np.stack([q[: len(q) // 2 + 1], np.concatenate([q[:1], q[: len(q) // 2 - 1 : -1]])]))])
	return closed(real(np.concatenate([quads(r[:-1], r[1:], n[1:], n[:-1]), flat(r[0])[:, ::-1], flat(r[-1])])))


def oval(row, count=28):
	# A ring of the muzzle's horn: [aft, half width, height, half height, how far aft it leans an inch down]
	aft, wide, height, high, lean = row
	t = np.linspace(0, 2 * np.pi, count, endpoint=False)
	z = high * np.sin(t)
	return np.stack([aft - lean * z, wide * np.cos(t), height + z], 1)


def horn():
	h = F["horn"]
	skin = np.array([oval(r) for r in h["rows"]])
	rim = np.array([oval([r[0], r[1] - h["thick"], r[2], r[3] - h["thick"], r[4]]) for r in h["rows"][:1]] + [oval(r) for r in h["bore"]])
	lip = quads(rim[0], skin[0], np.roll(skin[0], -1, 0), np.roll(rim[0], -1, 0))
	out = real(np.concatenate([quads(skin[:-1], skin[1:], np.roll(skin[1:], -1, 1), np.roll(skin[:-1], -1, 1)), lip]))
	middle = np.array([out[..., 0].mean(), 0, h["rows"][0][2]])
	c = out.mean(1) - middle
	turn = (np.cross(out[:, 1] - out[:, 0], out[:, 2] - out[:, 0]) * c * [0, 1, 1]).sum() > 0
	bore = facing(real(quads(rim[:-1], rim[1:], np.roll(rim[1:], -1, 1), np.roll(rim[:-1], -1, 1))), lambda c: (h["rows"][0][2] * Z - c) * [0, 1, 1])        # seen from within
	end = facing(real(np.stack([np.broadcast_to(rim[-1].mean(0), rim[-1].shape), rim[-1], np.roll(rim[-1], -1, 0)], 1)), lambda c: np.broadcast_to(-X, c.shape))
	return out if turn else out[:, ::-1], np.concatenate([bore, end])


def muzzles():
	b = F["barrels"]
	c, out = np.array(b["middle"], float), []
	for k in range(b["count"]):
		a = np.radians(45 + 360 * k / b["count"])
		at = c + (np.cos(a) * Y + np.sin(a) * Z) * b["circle"]
		out.append(tube(at, at + X * b["long"], b["radius"], n=14, bevel=0.08))
	return np.concatenate(out)


def side(s, z):
	# How far out the hull's side stands at places, port
	out = []
	for a, h in zip(np.ravel(s), np.ravel(z)):
		q = section(a)
		out.append(np.interp(-h, -q[:, 1], q[:, 0]))
	return np.array(out)


def lugs():
	# The handling fitting on each side: a frame on the skin and a dark block on it, port
	t = []
	for outline_, near, far in ((F["lug"]["frame"], -0.3, F["lug"]["proud"][0]), (F["lug"]["block"], 0.0, F["lug"]["proud"][1])):
		p = np.array(outline_, float)
		y = side(p[:, 0], p[:, 1])
		inner, outer = (np.column_stack([p[:, 0], y + k, p[:, 1]]) for k in (near, far))
		n = np.roll(np.arange(len(p)), -1)
		cap = lambda q: np.stack([np.broadcast_to(q.mean(0), q.shape), q, q[n]], 1)
		t.append(closed(real(np.concatenate([quads(inner, outer, outer[n], inner[n]), cap(inner), cap(outer)[:, ::-1]]))))
	return t


def nodes():
	frame, block = lugs()
	skin, bore = horn()
	body, vent = hull()
	return {"pod": [(np.concatenate([body, fairing(), skin, frame, mirrored(frame)]), "pod"), (np.concatenate([vent, bore, block, mirrored(block)]), "dark"), (muzzles(), "steel")]}


def join(r):
	r.add("pod", [F["fairing"]["corner"][0], 0, F["fairing"]["level"]], [0, 0, 1], "stores", lambda v: v, motion="show")


def muzzle():
	return [F["horn"]["rows"][0][0], 0, F["horn"]["rows"][0][2]]


def shade(p):
	# How much of its paint's light a place on the pod keeps: the grilles, the bands, the joints and the fasteners
	m, s, y, z = F["marks"], p[:, 0], np.abs(p[:, 1]), p[:, 2]
	hung = (np.abs(y - leaning(s, z)) < 0.35) & (z > -47.5)        # on the fairing's side; its front faces run in to the prow ahead of its corner
	front = (s < F["fairing"]["corner"][0] + (F["fairing"]["level"] - z) * F["fairing"]["corner"][1] + 0.4) & (z > -47.0) & (y > 0.6)
	where = {"fairing": hung | front, "hull": ~(hung | front)}
	dark = np.zeros(len(p))

	def cover(at, share, some):
		dark[some] = np.maximum(dark[some], share * np.clip(at, 0, 1))
	for on, share, corners in m["patches"]:
		some = np.nonzero(where[on])[0]
		q, c = p[some][:, [0, 2]], np.array(corners, float)
		e = np.roll(c, -1, 0) - c
		turn = np.sign((c[:, 0] * np.roll(c[:, 1], -1) - np.roll(c[:, 0], -1) * c[:, 1]).sum())
		inside = np.min([turn * (d[0] * (q[:, 1] - a[1]) - d[1] * (q[:, 0] - a[0])) / np.hypot(*d) for a, d in zip(c, e)], axis=0)        # convex patches only
		cover(0.5 + inside / 0.12, share, some)
	for on, path in m["lines"]:
		some = np.nonzero(where[on])[0]
		q, far = p[some][:, [0, 2]], np.full(len(some), 9.0)
		for a, b in zip(np.array(path, float), np.array(path[1:], float)):
			d = b - a
			f = np.clip((q - a) @ d / (d @ d), 0, 1)
			far = np.minimum(far, np.linalg.norm(q - a - f[:, None] * d, axis=1))
		cover((0.1 - far) / 0.1, 0.55, some)
	for on, (a, b), pitch in m["screws"]:
		some = np.nonzero(where[on])[0]
		a, b = np.array(a, float), np.array(b, float)
		q, d = p[some][:, [0, 2]] - a, b - a
		count = max(round(np.hypot(*d) / pitch), 1)
		f = np.round(np.clip(q @ d / (d @ d), 0, 1) * count) / count
		cover((0.24 - np.linalg.norm(q - f[:, None] * d, axis=1)) / 0.1, 0.5, some)
	return 1 - dark
