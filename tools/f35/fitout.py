# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands in the F-35A's port bays and wells: frames, pipes, hoses, boxes, the bomb rack, and what holds the gear up.
# The weapon bay's layout is read from dvids-9394018, seen from straight below, its heights guessed; the wheel wells' is guessed
# (facts.json `fitout`). Fixed parts, in the measuring frame. numpy only.
import numpy as np

import airframe
import gear
from solids import bar, beam, box, hose, rings, round_, tube, unit

X, Y, Z = np.eye(3)
P = airframe.FACTS["fitout"]


def rib(roof, s, y0, y1, deep, wide=0.7, sink=0.4):
	# A frame across a roof: its top a little above it, its foot `deep` below, flanged
	y = np.linspace(y0, y1, max(4, int(abs(y1 - y0) / 4)))
	z = np.asarray(roof(np.full(len(y), float(s)), y), float)
	z = np.minimum(z, np.minimum(np.roll(z, 1), np.roll(z, -1)) + 1.0)
	out = []
	for i in range(len(y) - 1):
		a, b = np.array([s, y[i], z[i] + sink - (deep + sink) / 2]), np.array([s, y[i + 1], z[i + 1] + sink - (deep + sink) / 2])
		out.append(beam(a, b, X, [(-0.02, wide, deep + sink), (1.02, wide, deep + sink)], 0.05))
		down = [0, 0, (deep + sink) / 2]
		out.append(beam(a - down, b - down, X, [(-0.02, wide * 3, 0.3), (1.02, wide * 3, 0.3)], 0.05))
	return np.concatenate(out)


def under(roof, points, gap):
	# Places [aft, out] hung `gap` below a roof, or [aft, out, up] as they stand
	return [np.array(p, float) if len(p) == 3 else np.array([p[0], p[1], float(roof(p[0], p[1])) - gap]) for p in points]


def clamps(points, r, every=2):
	# Bands round a pipe at its joints
	p = [np.asarray(q, float) for q in points]
	return np.concatenate([round_((a + b) / 2 - unit(b - a) * 0.7, unit(b - a), [(0, r), (0.05, r + 0.25), (1.35, r + 0.25), (1.4, r)], 14) for a, b in list(zip(p, p[1:]))[::every]])


def rack(middle, long):
	# The ejector rack a bomb hangs from: a deep beam, two sway braces and the hooks 30 in apart
	c = np.asarray(middle, float)
	white = [beam(c - X * long / 2, c + X * long / 2, Y, [(0, 3.0, 2.6), (0.08, 4.6, 4.4), (0.92, 4.6, 4.4), (1, 3.0, 2.6)], 0.4)]
	dark = []
	for at in (-0.36, 0.36):
		e = c + X * long * at
		white.append(box(e - Z * 2.2, X, Y, (3.0, 9.0, 1.4), 0.3))
		dark += [tube(e + Y * k - Z * 2.2, e + Y * k - Z * 4.6, 0.5, bevel=0.1) for k in (-3.8, 3.8)] + [round_(e + Y * k - Z * 4.4, -Z, [(0, 1.1), (0.5, 1.1)], 14) for k in (-3.8, 3.8)]
	for k in (-15, 15):
		dark.append(box(c + X * k - Z * 2.2, X, Y, (3.4, 1.4, 1.2), 0.2))
	return np.concatenate(white), np.concatenate(dark)


def launcher(floor):
	# The missile launcher the inner bay door carries, as it lies with the door shut: floor(s, y) is the door's inside
	f = P["bay"]["launcher"]
	c, (wide, high) = np.array(f["middle"], float), f["size"]
	white = [beam(c - X * f["long"] / 2, c + X * f["long"] / 2, Y, [(0, high * 0.6, wide * 0.6), (0.05, high, wide), (0.95, high, wide), (1, high * 0.6, wide * 0.6)], 0.4)]
	dark, steel = [], []
	for s in f["feet"]:
		e = np.array([s, c[1], c[2]])
		white.append(box(e + Y * (wide / 2 - 0.2), X, Z, (4.4, 6.4, 1.6), 0.3))
		dark += [box(e + Y * (wide / 2 + 0.6) + Z * k, X, Z, (2.6, 1.6, 1.6), 0.3) for k in (-2.6, 2.6)]
		dark.append(box(e + Y * (wide / 2 + 0.7) + X * 6, X, Z, (3.0, 1.3, 1.0), 0.2))
	for s in f["arms"]:
		for y, out in ((c[1] + 6.0, 1.0), (c[1] - 2.6, 0.0)):
			white.append(bar([s, c[1] + out * 0.6, c[2]], [s, y, float(floor(s, y)) - 0.1], X, 1.3, 3.0, bevel=0.15))
		steel += [round_(np.array([s + k * 0.6, c[1], c[2]]), X * k, [(0, 1.1), (0.45, 1.1)], 14) for k in (-1, 1)]
	return [(np.concatenate(white), "white"), (np.concatenate(dark), "dark"), (np.concatenate(steel), "steel")]


def rail(roof):
	# The missile rail under the roof's rack: from the rack's hooks down to the missile, a foot at either end of its middle
	f, b = P["bay"]["launcher"], P["bay"]["rack"]
	(s, long, wide), y, low = f["rail"], f["outer"][1], f["outer"][2]
	top = float(roof(b[0], b[1])) - 2.6 - 2.8
	m = np.array([s, y, (top + low) / 2 + 0.05])
	white = [beam(m - X * long / 2, m + X * long / 2, Y, [(0, wide * 0.6, 1.0), (0.04, wide, top - low), (0.96, wide, top - low), (1, wide * 0.6, 1.0)], 0.3)]
	dark = [box([s + k, y, low + 0.2], X, Y, (3.0, wide + 0.8, 0.7), 0.15) for k in (-22, -6, 14, 24)]
	return [(np.concatenate(white), "white"), (np.concatenate(dark), "dark")]


def join(r):
	# What a missile hangs from is there when it is carried: the inner one rides on its door
	f = P["bay"]["launcher"]
	for name, side in (("left", 1), ("right", -1)):
		for which, c, parent in (("inner", f["middle"], f"bay_{name}_door_inner"), ("outer", f["outer"], None)):
			r.add(f"launcher_{which}_{name}", [c[0], side * c[1], c[2]], [0, 0, 1], "stores", lambda v: v, parent, "show")


def seats():
	# Where the port bay's two missiles hang with the doors shut: {the part each rides by: (its hanger's place, the way its nose points, the way from it to what holds it)}
	f = P["bay"]["launcher"]
	return {"launcher_inner_left": (np.array(f["inner"], float), -X, -Y), "launcher_outer_left": (np.array(f["outer"], float), -X, Z)}


def bay(roof):
	b = P["bay"]
	white, dark, black, steel = [], [], [], []
	for s, y0, y1 in b["frames"]:
		white.append(rib(roof, s, y0, y1, 1.7))
	for path, r, gap in b["pipes"]:
		p = under(roof, path, gap)
		white.append(hose(p, r, 14))
		steel.append(clamps(p, r))
	for path, r, gap in b["hoses"]:
		black.append(hose(under(roof, path, gap), r, 7))
	for s, y, long, wide, deep, finish in b["boxes"]:
		m = np.array([s, y, float(np.min(roof(np.array([s - long / 2, s + long / 2]), np.array([y, y])))) - deep / 2 + 0.2])
		(dark if finish == "dark" else white).append(box(m, X, Y, (long, wide, deep), 0.25))
		steel += [round_(m + X * i * (long / 2 - 0.7) + Y * j * (wide / 2 - 0.7) - Z * (deep / 2 - 0.05), -Z, [(0, 0.28), (0.25, 0.28)], 6) for i in (-1, 1) for j in (-1, 1)]
	s, y, long, r = b["tank"]
	z = float(roof(s, y)) - r - 0.6
	white.append(round_(np.array([s - long / 2, y, z]), X, [(0, r * 0.45), (r * 0.25, r * 0.82), (r * 0.6, r), (long - r * 0.6, r), (long - r * 0.25, r * 0.82), (long, r * 0.45)], 24))
	steel += [round_(np.array([s + k, y, z]), X, [(0, r), (0.02, r + 0.12), (0.9, r + 0.12), (0.92, r)], 24) for k in (-long * 0.28, long * 0.2)]
	a, c = rack([b["rack"][0], b["rack"][1], float(roof(b["rack"][0], b["rack"][1])) - 2.6], b["rack"][2])
	return [(np.concatenate(white + [a]), "white"), (np.concatenate(dark + [c]), "dark"), (np.concatenate(black), "hose"), (np.concatenate(steel), "steel")]


def wheel(roof, floor=None):
	w = P["wheel"]
	white, steel, black, dark = [], [], [], []
	for s, y0, y1 in w["frames"]:
		white.append(rib(roof, s, y0, y1, 1.3))
	for path, r, gap in w["hoses"]:
		black.append(hose(under(roof, path, gap), r, 7))
	for path, r, gap in w["pipes"]:
		p = under(roof, path, gap)
		steel.append(hose(p, r, 10))
		white.append(clamps(p, r, 1))
	for m, size, finish in w["boxes"]:
		(dark if finish == "dark" else white).append(box(m, X, Y, size, 0.25))
	# the ram's foot, between two cheeks off the rear wall
	f = np.array(gear.M["layout"]["anchor"], float)
	for k in (-1, 1):
		white.append(bar(f + Y * k * 3.1, [w["wall"], f[1] + k * 3.6, f[2] + 1.6], Z, 2.4, 0.8, (4.5), 0.1))
	steel.append(tube(f - Y * 3.8, f + Y * 3.8, 0.7, bevel=0.12))
	# the trunnion's two bearings
	axis = gear.swing()[0]
	for k in w["bearings"]:
		c = gear.TRUNNION + axis * k
		white.append(round_(c - axis * 1.1, axis, [(0, 2.0), (0.2, 2.3), (2.0, 2.3), (2.2, 2.0)], 18))
		top = np.array([c[0] + 1.5, c[1], float(roof(c[0], c[1])) + 0.3])
		white.append(beam(c + Z * 1.6, top, X, [(0, 3.4, 1.6), (0.3, 2.8, 1.4), (1, 5.0, 2.0)], 0.2))
	# the brace's upper pin
	p = np.array(gear.M["pin"], float)
	for k in (-1, 1):
		white.append(bar(p + X * k * 2.9, [p[0] + k * 3.4, p[1] + 1.0, float(roof(p[0], p[1] + 1.0)) + 0.4], Y, 2.6, 0.7, (4.0), 0.1))
	held = np.concatenate(white)        # a bracket's flat top stops under the skin, which slopes
	held[..., 2] = np.minimum(held[..., 2], roof(held[..., 0], held[..., 1]) + 0.05)
	if floor:
		held[..., 2] = np.maximum(held[..., 2], floor(held[..., 0], held[..., 1]) + 0.3)
	return [(held, "white"), (np.concatenate(steel), "steel"), (np.concatenate(black), "hose"), (np.concatenate(dark), "dark")]


def nose(roof):
	n = P["nose"]
	black, dark, white = [], [], []
	for path, r, gap in n["hoses"]:
		black.append(hose(under(roof, path, gap), r, 7))
	for m, size, finish in n["boxes"]:
		(dark if finish == "dark" else white).append(box(m, X, Y, size, 0.2))
	# What parts.py lays on both sides, and what it does not: the frames, which run right across, and the ram's foot on its one side
	frames = [rib(roof, s, y0, y1, 0.9) for s, y0, y1 in n["frames"]]
	f = np.array(gear.N["layout"]["anchor"], float)
	return [(np.concatenate(some), finish) for some, finish in ((white, "white"), (black, "hose"), (dark, "dark")) if some], [(np.concatenate(frames + [bar(f + Z * k * 2.0, [f[0] - 1.0, f[1] - 1.7, f[2] + 1.9 + k * 1.9], X, 1.8, 0.7, (2.4), 0.1) for k in (-1, 1)]), "white"), (tube(f - Z * 2.6, f + Z * 2.6, 0.6, bevel=0.1), "steel")]


def probe():
	# The port air-data probe: a swept blade that turns forward into a tube, its root sunk in the skin
	f = airframe.FACTS["probe"]
	p = np.array(f["path"], float)
	h = airframe.hull(np.array([p[0, 0]]))[0]
	e = h[:, 1].argmax()
	p[:, 1] += np.interp(p[0, 2], h[: e + 1, 2], h[: e + 1, 1])
	fine, t = np.linspace(0, len(p) - 1, 25), np.arange(len(p), dtype=float)
	path = np.stack([airframe.curved(np.stack([t, p[:, k]], 1))(fine) for k in range(3)], 1)
	along = np.gradient(path, axis=0)
	flat = unit(np.cross(p[2] - p[0], p[-1] - p[2]))        # square to the plane the blade turns in
	turn = np.linspace(0, 2 * np.pi, 14, endpoint=False)
	rows = [c + np.cos(turn)[:, None] * np.cross(flat, unit(d)) * w / 2 + np.sin(turn)[:, None] * flat * k / 2 for c, d, w, k in zip(path, along, np.interp(fine, t, f["wide"]), np.interp(fine, t, f["thick"]))]
	rows.append(path[-1] + (rows[-1] - path[-1]) * 0.45 + unit(along[-1]) * 0.18)
	return [(rings(np.array(rows)), "steel")]
