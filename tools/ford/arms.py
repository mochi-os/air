# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Ford's weapon mounts, as parts for build.py's shape(): the Mk 29 launcher
# (Sea Sparrow), the Mk 49 (RAM), the Mk 15 Phalanx and the Mk 38 gun. Each is
# drawn facing +x about its own train axis, its foot at y 0, z to its right, in
# three groups: what is bolted down ("fixed"), what trains with it ("train")
# and what elevates too ("elevation"), about "trunnion"; "muzzles" are where
# its rounds leave it, laid level: a barrel's end, or just ahead of a cell's
# cover. build.py's weapons() makes the last two nodes on their hinges. Sizes come from
# layout.weapons.kinds (fitted to photos of the ship); the forms are read from
# dvids6604508 (Mk 29), dvids6604505 (Mk 49), dvids6604497 (Mk 15), all hers in
# April 2021, and dvids8923848 and seven more (Mk 38): each measured in its
# own, through cameras solved on the mount itself (layout.notes.weapons).
import math

import numpy as np

from mast import DARK, GLASS, GREY, rod, solid, turned

X, Y, Z = np.eye(3)


def quad(x, y0, y1, z0, z1):
	# A rectangle across the line of fire
	return [[x, y0, z0], [x, y0, z1], [x, y1, z1], [x, y1, z0]]


def block(x, y, z, paint=GREY, top=1.0):
	# A box between two values on each axis, its top drawn in to `top` of its length and breadth
	middle, half = ((x[0] + x[1]) / 2, (z[0] + z[1]) / 2), ((x[1] - x[0]) / 2, (z[1] - z[0]) / 2)
	ring = lambda level, k: [[middle[0] + a * half[0] * k, level, middle[1] + b * half[1] * k] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	return solid([ring(y[0], 1.0), ring(y[1], top)], paint)


def slab(profile, z0, z1, paint=GREY, bevel=0.0):
	# A plate of one outline [[x, y], ...] between two values of z, its outer edge (at z1) drawn in by `bevel`
	middle = np.mean(profile, axis=0)
	near = [[x, y, z0] for x, y in profile]
	if not bevel:
		return solid([near, [[x, y, z1] for x, y in profile]], paint)
	turn = bevel if z1 > z0 else -bevel
	size = np.abs(np.array(profile) - middle).max(axis=0)
	drawn = [(np.array(q) - middle) * (1 - bevel / size) + middle for q in profile]
	return solid([near, [[x, y, z1 - turn] for x, y in profile], [[x, y, z1] for x, y in drawn]], paint)


def rounded(u0, v0, u1, v1, radius, steps=3):
	# A rectangle's outline with its corners rounded
	out = []
	for u, v, start in ((u1 - radius, v1 - radius, 0), (u0 + radius, v1 - radius, 90), (u0 + radius, v0 + radius, 180), (u1 - radius, v0 + radius, 270)):
		out += [[u + radius * math.cos(math.radians(start + 90 * k / steps)), v + radius * math.sin(math.radians(start + 90 * k / steps))] for k in range(steps + 1)]
	return out


def panel(origin, along, up, outline, proud=0.018, paint=GREY):
	# A cover laid on a face: `outline` in metres along the face's two directions, standing `proud` of it with its edge drawn in
	o, u, v = (np.array(w, float) for w in (origin, along, up))
	n = np.cross(u, v)
	middle = np.mean(outline, axis=0)
	put = lambda k, out: [o + u * (middle[0] + (a - middle[0]) * k) + v * (middle[1] + (b - middle[1]) * k) + n * out for a, b in outline]
	return solid([put(1, -0.02), put(1, proud * 0.6), put(0.97, proud)], paint)


def bent(points, radius, paint=GREY, segments=6):
	return {"kind": "sweep", "path": [[float(c) for c in p] for p in points], "radius": radius, "segments": segments, "paint": paint}


def handle(origin, along, out, width, reach, radius=0.013, paint=GREY):
	# A grab handle: a bar `width` long standing `reach` off a face on two legs
	o, u, n = np.array(origin, float), np.array(along, float) * width / 2, np.array(out, float) * reach
	return bent([o - u - n * 0.1, o - u + n * 0.75, o - u * 0.85 + n, o + u * 0.85 + n, o + u + n * 0.75, o + u - n * 0.1], radius, paint)


def step(origin, along, out, width=0.26, reach=0.15):
	# A climbing step: a tread on two plates
	o, u, n = np.array(origin, float), np.array(along, float), np.array(out, float)
	parts = [solid([[o + u * (a * width / 2) + n * b + Y * c for b, c in ((-0.01, -0.09), (reach, -0.005), (reach, 0.03), (-0.01, 0.03))] for a in ends], GREY) for ends in ((-1, -0.9), (0.9, 1))]
	return parts + [solid([[o + u * (a * width / 2) + n * b + Y * c for b, c in ((reach * 0.45, 0.0), (reach, 0.0), (reach, 0.028), (reach * 0.45, 0.028))] for a in (-0.95, 0.95)], GREY)]


def bolts(centre, axis, radius, count, size=0.022, height=0.02):
	# A ring of bolt heads about an axis
	c, n = np.array(centre, float), np.array(axis, float)
	u = np.cross(n, X if abs(n[0]) < 0.9 else Y)
	u = u / np.linalg.norm(u)
	w = np.cross(n, u)
	return [turned(c + (u * math.cos(2 * math.pi * k / count) + w * math.sin(2 * math.pi * k / count)) * radius, axis, [[-0.01, size], [height, size]], GREY, 6) for k in range(count)]


def sparrow(size):
	# The Mk 29: two boxes of four cells either side of a drum on a column. `length`, `height` and `width` are a box's, `front` and `top` its
	# front end's and top's places, `gap` between the boxes, `drum` the radius of the cover over the drum, whose axis is `axis` below the tops
	L, H, W, G, front, top, R = (size[k] for k in ("length", "height", "width", "gap", "front", "top", "drum"))
	back, low, axis = front - L, top - H, top - size["axis"]
	fixed = [turned([0, 0, 0], Y, [[-0.05, 1.43], [0.09, 1.43], [0.11, 1.38], [0.11, 0.7]], GREY, 40)] + bolts([0, 0.11, 0], Y, 1.32, 28)
	# (the column clears the cranks behind the boxes, laid high)
	train = [turned([0, 0.1, 0], Y, [[0, 0.68], [0.08, 0.68], [0.1, 0.435], [axis - 0.45, 0.43]], GREY, 28),
		block((-0.38, 0.38), (axis - 0.75, axis + 0.05), (-0.27, 0.27)), block((-0.62, -0.4), (0.35, 1.41), (-0.26, 0.2))]
	train.append(panel([-0.62, 0.35, 0.2], -Z, Y, rounded(0.05, 0.08, 0.41, 0.92, 0.05)))
	# the drum: a cover over its upper half, a collar and a flange at either end, a lug at the crest with an arm out to each damper
	arc = [[R * math.cos(math.radians(a)), axis + R * math.sin(math.radians(a))] for a in range(-6, 187, 8)]
	train.append(solid([[[x, y, z] for x, y in arc] for z in (-0.3, 0.3)], GREY))
	train.append(turned([0, axis, -G / 2 + 0.05], Z, [[0, 0.38], [0.01, 0.46], [0.07, 0.46], [0.08, 0.41], [G - 0.18, 0.41], [G - 0.17, 0.46], [G - 0.11, 0.46], [G - 0.1, 0.38]], GREY, 40))
	train.append(panel([-R + 0.003, axis + 0.01, 0.1], -Z, Y, rounded(0, 0, 0.2, 0.035, 0.01, 1), 0.02))
	for s in (-1, 1):
		train += [block((-0.19, -0.11), (axis + R - 0.05, axis + R + 0.02), sorted((s * 0.2, s * 0.31))), rod([-0.15, axis + R - 0.005, s * 0.24], [-0.13, axis + R - 0.005, s * 0.43], 0.014, GREY, 6)]
	# the rail a hand holds behind the drum, and the closed loop it stands on
	rail, foot = axis + 0.235, 0.9
	half = [[-0.36, axis + 0.13, 0.36], [-0.5, axis + 0.17, 0.385], [-0.75, rail, 0.4], [-0.94, rail, 0.375], [-1.05, rail, 0.3], [-1.09, rail, 0.18]]
	train.append(bent([[x, y, -z] for x, y, z in half] + half[::-1], 0.024))
	loop = rounded(-0.3, foot, 0.3, rail, 0.15, 4)[10:]
	train.append(bent([[-1.05, rail, -0.3]] + [[-1.05, y, z] for z, y in loop] + [[-1.05, rail, 0.3]], 0.02))
	train += [rod([-1.05, foot + 0.3, s * 0.3], [-0.6, foot + 0.3, s * 0.18], 0.02, GREY, 6) for s in (-1, 1)]
	train.append(bent([[-0.5, 1.38, -0.05], [-0.5, 1.52, -0.08], [-0.5, 1.8, -0.18]], 0.02))
	e = []
	for s in (-1, 1):
		inner, outer = s * G / 2, s * (G / 2 + W)
		z0, z1 = min(inner, outer), max(inner, outer)
		corner = rounded(z0, low, z1, top, 0.02, 2)
		e.append(solid([[[x, v, u] for u, v in corner] for x in (back, front)], GREY))
		e.append(turned([0, axis, inner - s * 0.045], Z * s, [[0, 0.36], [0.005, 0.43], [0.06, 0.43]], GREY, 40))   # its flange on the drum
		half, tall, middle = W / 2, H / 2, (inner + outer) / 2
		for row in (0, 1):
			for column in (0, 1):
				y, z = low + tall * (row + 0.5), z0 + half * (column + 0.5)
				# the weather cover ahead of each cell, a domed cushion, and the one its blast goes out by, a creased square in a frame
				a, b = half * 0.48, tall * 0.48
				ring = lambda x, k, r: [[x, y + v, z + u] for u, v in rounded(-a * k, -b * k, a * k, b * k, r * k, 4)]
				e.append(solid([ring(front - 0.02, 0.96, 0.07), ring(front + 0.05, 0.94, 0.09), ring(front + 0.15, 0.85, 0.14), ring(front + 0.23, 0.7, 0.18), ring(front + 0.3, 0.42, 0.18), ring(front + 0.325, 0.1, 0.18)],
					GREY, True))
				square = lambda x, k: quad(x, y - b * k, y + b * k, z - a * k, z + a * k)
				e.append(solid([square(back + 0.02, 1.0), square(back - 0.05, 1.0), square(back - 0.05, 0.93), square(back - 0.015, 0.9), square(back - 0.06, 0.02)], GREY))
		# round the covers at the back: the screwed edge of the top, a lip over each cover, the tee over the post between them, the straps at the sides
		e += [turned([back + 0.004, top - 0.03, z0 + W * (k + 0.5) / 10], -X, [[0, 0.009], [0.014, 0.009]], GREY, 6) for k in range(10)]
		e += [rod([back - 0.055, top - 0.05, z0 + 0.012 + c * half], [back - 0.055, top - 0.05, z0 + half - 0.03 + c * (half + 0.018)], 0.013, GREY, 6) for c in (0, 1)]
		e += [block((back - 0.06, back + 0.01), (top - 0.032, top - 0.016), (middle - 0.07, middle + 0.07)), block((back - 0.062, back + 0.01), (low + 0.01, top - 0.03), (middle - 0.018, middle + 0.018)),
			block((back - 0.056, back + 0.01), (low + tall - 0.014, low + tall + 0.014), (z0 + 0.01, z1 - 0.01))]
		e += [block((back + 0.05, back + 0.08), (low + 0.02, top - 0.02), sorted((z, z + n * 0.014))) for z, n in ((z0 - 0.002, -1), (z1 + 0.002, 1))]
		# on top: the strip over the seam between its cells with two small covers on it, the bar across the front on its three pads, four lids,
		# the two lifting eyes, the rail along the inner edge. The two boxes are one part, but for the eyes, on the outer half, and the rail
		e.append(block((back + 0.24, front - 0.12), (top - 0.01, top + 0.04), (middle - 0.063, middle + 0.063)))
		e += [panel([x, top + 0.04, middle + 0.02], X, -Z, rounded(0, 0, long, 0.075, 0.008, 1), 0.01) for x, long in ((-0.13, 0.32), (0.98, 0.08))]
		e.append(block((front - 0.18, front - 0.07), (top - 0.01, top + 0.045), (middle - 0.345, middle + 0.345)))
		e += [block((front - 0.182, front - 0.068), (top + 0.04, top + 0.052), (middle + c - 0.09, middle + c + 0.09)) for c in (-0.25, 0, 0.25)]
		e += [panel([front - 0.24, top, middle + c + 0.09], X, -Z, rounded(0, 0, 0.21, 0.18, 0.012, 1), 0.012) for c in (-0.25, 0.25)]
		for c in (-0.285, 0.285):
			lid = rounded(0, 0, 0.35, 0.095, 0.012, 1)
			e.append(panel([0.655, top, middle + c + 0.0475], X, -Z, lid, 0.012))
			e += [turned([0.655 + u, top + 0.008, middle + c + v], Y, [[0, 0.007], [0.012, 0.007]], GREY, 5) for u in (0.03, 0.13, 0.22, 0.32) for v in (-0.032, 0.032)]
		for x in (-0.35, 0.27):
			e += [turned([x, top - 0.005, middle + s * 0.4], Y, [[0, 0.045], [0.014, 0.045], [0.02, 0.03]], GREY, 12), bent([[x - 0.022, top + 0.005, middle + s * 0.4], [x - 0.018, top + 0.032, middle + s * 0.4], [x, top + 0.042, middle + s * 0.4],
				[x + 0.018, top + 0.032, middle + s * 0.4], [x + 0.022, top + 0.005, middle + s * 0.4]], 0.01, GREY, 5)]
		e += [block((-0.58, 0.59), (top - 0.008, top + 0.014), sorted((inner + s * d, inner + s * (d + 0.013)))) for d in (0.065, 0.105)]
		# the clamps at either end on both its sides, each a knob with three arms, and the eye underneath
		for x in (front - 0.04, back + 0.02):
			for y in (low + tall * 0.45, low + tall * 1.46):
				for z, n in ((outer, s), (inner, -s)):
					e += [block((x - 0.03, x + 0.03), (y - 0.035, y + 0.035), sorted((z - n * 0.01, z + n * 0.03))), turned([x, y, z + n * 0.02], Z * n, [[0, 0.016], [0.045, 0.016], [0.05, 0.024], [0.075, 0.024]], GREY, 8)]
					e += [rod([x, y, z + n * 0.082], [x + 0.055 * math.sin(math.radians(q)), y + 0.055 * math.cos(math.radians(q)), z + n * 0.082], 0.011, GREY, 6) for q in (0, 120, 240)]
		e.append(bent([[back + 1.0, low + 0.01, middle], [back + 0.98, low - 0.1, middle], [back + 1.12, low - 0.16, middle], [back + 1.2, low - 0.08, middle], [back + 1.2, low + 0.01, middle]], 0.018, GREY, 6))
		# the damper lying along its inner side, between a bracket that stands over the top and one at the drum
		z, u = inner - s * 0.077, np.array([-0.752, -0.245, 0]) / 0.791
		e.append(turned([0.177, axis + 0.618, z], u, [[-0.03, 0.02], [0.0, 0.034], [0.46, 0.036], [0.47, 0.026], [0.62, 0.026], [0.63, 0.014], [0.8, 0.014]], GREY, 14))
		e += [slab([[0.0, top - 0.16], [0.33, top - 0.16], [0.26, axis + 0.65], [0.13, axis + 0.65]], inner + s * 0.01, inner - s * 0.03, DARK), rod([0.177, axis + 0.618, inner], [0.177, axis + 0.618, inner - s * 0.12], 0.018, GREY, 8),
			slab([[-0.66, axis + 0.2], [-0.4, axis + 0.2], [-0.5, axis + 0.41], [-0.62, axis + 0.41]], inner + s * 0.01, inner - s * 0.03, DARK), rod([-0.575, axis + 0.373, inner], [-0.575, axis + 0.373, inner - s * 0.1], 0.016, GREY, 8)]
	# the boxes tied together at the front: a bar across and a brace down
	a, b = -G / 2 - 0.03, G / 2 + 0.03
	e += [rod([front - 0.02, top - 0.03, a], [front - 0.02, top - 0.03, b], 0.026, GREY, 8), rod([front - 0.02, low + 0.2, a], [front - 0.02, top - 0.05, b], 0.026, GREY, 8)]
	cells = [[front + 0.35, low + H * (row + 0.5) / 2, s * (G / 2 + W * (column + 0.5) / 2)] for s in (-1, 1) for row in (0, 1) for column in (0, 1)]
	return {"fixed": fixed, "train": train, "elevation": e, "trunnion": [0, axis, 0], "muzzles": cells}


def plate(origin, along, up, outline, holes=(), thickness=0.02, paint=GREY):
	# A flat plate in any plane, pierced: `outline` and each hole [[a, b], ...] in metres along the plane's two directions, centred on the plane
	return {"kind": "pierced", "face": [[float(v) for v in w] for w in (origin, along, up)], "points": [[float(v) for v in p] for p in outline], "holes": [h if isinstance(h[0], (int, float)) else [[float(v) for v in p] for p in h] for h in holes], "thickness": thickness, "paint": paint}


def drawn_in(corners, by, cut=0.12):
	# A triangle drawn in by `by` metres from each of its sides, its corners cut
	p = np.array(corners, float)
	side = np.array([np.linalg.norm(p[(i + 1) % 3] - p[(i + 2) % 3]) for i in range(3)])
	middle = (side[:, None] * p).sum(0) / side.sum()
	(u, v), (w, x) = p[1] - p[0], p[2] - p[0]
	p = middle + (p - middle) * (1 - by * side.sum() / abs(u * x - v * w))
	return [list(p[i] + (p[j] - p[i]) * cut) for i in range(3) for j in ((i - 1) % 3, (i + 1) % 3)]


def braced(origin, along, up, corners, member, thickness=0.02):
	# A plate of four corners cut out to a frame and its two diagonals, each member twice `member` wide
	p = np.array(corners, float)
	a, b = p[2] - p[0], p[3] - p[1]
	d = p[1] - p[0]
	middle = p[0] + a * (d[0] * b[1] - d[1] * b[0]) / (a[0] * b[1] - a[1] * b[0])
	return plate(origin, along, up, p, [drawn_in([p[i], p[(i + 1) % 4], middle], member) for i in range(4)], thickness)


def tread(at, out, side, width=0.19, reach=0.16):
	# A cast climbing step: a loop standing out from the face it is on, its tread beside that face, on two webs
	loop = [[-width / 2, -0.02], [width / 2, -0.02], [width / 2, reach - 0.04], [width / 2 - 0.04, reach], [0.04 - width / 2, reach], [-width / 2, reach - 0.04]]
	w = width / 2 - 0.02
	parts = [plate(at, side, out, loop, [[[-w, 0.075], [w, 0.075], [w, reach - 0.045], [w - 0.025, reach - 0.02], [0.025 - w, reach - 0.02], [-w, reach - 0.045]]], 0.028)]
	o, u, n = np.array(at, float), np.array(side, float), np.array(out, float)
	return parts + [solid([[o + u * (s * (width / 2 - 0.01) + t) + n * b + Y * c for b, c in ((-0.03, -0.11), (0.03, -0.09), (reach - 0.06, -0.01), (-0.03, -0.01))] for t in (-0.009, 0.009)], GREY) for s in (-1, 1)]


def filleted(corners, radii, steps=3):
	# An outline with each corner rounded to its own radius
	p, out = np.array(corners, float), []
	for i, r in enumerate(radii):
		a, b = p[i - 1] - p[i], p[(i + 1) % len(p)] - p[i]
		a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
		half = math.acos(max(-1.0, min(1.0, float(a @ b)))) / 2
		middle = p[i] + (a + b) / np.linalg.norm(a + b) * r / math.sin(half)
		start, end = p[i] + a * r / math.tan(half) - middle, p[i] + b * r / math.tan(half) - middle
		turn = math.pi - 2 * half
		out += [list(middle + (start * math.sin(turn * (1 - k / steps)) + end * math.sin(turn * k / steps)) / math.sin(turn)) for k in range(steps + 1)]
	return out


def studs(origin, along, up, outline, inset=0.024, pitch=0.13, size=0.009):
	# The screws round a cover's edge
	o, u, v = (np.array(w, float) for w in (origin, along, up))
	p, out = np.array(outline, float), []
	middle = p.mean(0)
	reach = np.abs(p - middle).max(0)
	p = middle + (p - middle) * (1 - inset / reach)
	step = np.linalg.norm(np.roll(p, -1, 0) - p, axis=1)
	count = max(4, round(step.sum() / pitch))
	run = np.concatenate([[0], step.cumsum()])
	for k in range(count):
		d = run[-1] * k / count
		i = min(int(np.searchsorted(run, d, "right")) - 1, len(p) - 1)
		q = p[i] + (p[(i + 1) % len(p)] - p[i]) * (d - run[i]) / max(step[i], 1e-9)
		out.append(turned(o + u * q[0] + v * q[1], np.cross(u, v), [[0.004, size], [0.024, size]], GREY, 5))
	return out


def guide(x, W, top, bottom, cut, notch, crown=0.0, side=0.0, depth=0.0, k=1.0):
	# The RAM guide's section at x, [x, y, z] from its crown round by the right: `cut` across and down its upper corners, every corner rounded; drawn in
	# by `crown` at the top and `side` at the sides, and between the two heights of `notch` by `depth` more; `k` scales it about its middle
	(c, d), w, t = cut, W / 2 - side, top - crown
	right = filleted([[W / 2 - c, t], [W / 2, top - d], [w, bottom], [-w, bottom], [-W / 2, top - d], [c - W / 2, t]], [0.06, 0.1, 0.13, 0.13, 0.1, 0.06], 3)
	low, high = notch
	inner = [[w, high], [w - depth, high - 0.004], [w - depth, low + 0.004], [w, low]]
	right = right[:8] + inner + right[8:16] + [[-z, y] for z, y in inner[::-1]] + right[16:]
	middle = (top + bottom) / 2
	return [[x, middle + (y - middle) * k, z * k] for z, y in right]


def ram(size):
	# The Mk 49: a guide of 21 cells between two arms on a square base. Heights are measured from the arms' floor, `middle` - 1.87
	L, H, W, front, middle, cut, half = (size[k] for k in ("length", "height", "width", "front", "middle", "cut", "plate"))
	back, trunnion, floor, w = front - L, middle - 0.06, middle - 1.87, W / 2
	up = lambda points: [[x, y + floor] for x, y in points]
	# the base: a square plate on a drum, what is made fast under its edges, and the ring of bolts round the turntable
	corner = 0.14
	square = lambda r, y: [[a * (r - (corner if i else 0)), y, b * (r - (0 if i else corner))] for a, b, order in ((-1, -1, (0, 1)), (1, -1, (1, 0)), (1, 1, (0, 1)), (-1, 1, (1, 0))) for i in order]
	fixed = [turned([0, 0, 0], Y, [[-0.05, 1.2], [0.05, 1.2], [0.06, 1.12], [floor - 0.05, 1.12]], GREY, 40), solid([square(half, floor - 0.07), square(half, floor - 0.012), square(half - 0.012, floor)], GREY)]
	fixed += bolts([0, floor, 0], Y, 1.14, 36, 0.018, 0.016)
	for a in range(4):
		u, n = (np.array([math.cos(t), 0, math.sin(t)]).round(9) for t in (a * math.pi / 2, a * math.pi / 2 + math.pi / 2))
		for at, wide, deep in ((-0.78, 0.24, 0.17), (0.12, 0.16, 0.12), (0.8, 0.3, 0.14)):
			box = lambda y, k: [u * (at + p * wide * k) + n * (half - 0.09 + q * 0.07 * k) + Y * y for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
			fixed.append(solid([box(floor - 0.06, 1), box(floor - 0.06 - deep, 1), box(floor - 0.08 - deep, 0.9)], GREY))
		fixed.append(bent([u * -0.7 + n * (half + 0.02) + Y * (floor - 0.12), u * -0.3 + n * (half + 0.03) + Y * (floor - 0.14), u * 0.3 + n * (half + 0.03) + Y * (floor - 0.14), u * 0.6 + n * (half + 0.02) + Y * (floor - 0.12)], 0.022, DARK, 6))
		# a bracket at the middle of each side: two webs from the plate out past its edge, and the eye between them
		web = [[-0.16, 0.0], [-0.02, 0.0], [0.13, 0.07], [0.13, 0.1], [-0.04, 0.11]]
		fixed += [solid([[u * (at + t) + n * (half + p) + Y * (floor - 0.004 + q) for p, q in web] for t in (-0.009, 0.009)], GREY) for at in (-0.14, 0.14)]
		fixed.append(turned(u * -0.15 + n * (half + 0.08) + Y * (floor + 0.075), u, [[0, 0.03], [0.3, 0.03]], GREY, 10))
	train = [turned([0, floor - 0.03, 0], Y, [[0, 1.06], [0.06, 1.06], [0.065, 1.05]], GREY, 48)]
	for s in (-1, 1):   # the hoses that follow it round, coming up through the turntable ahead of each arm
		train += [bent([[0.62 + k, floor, s * (0.62 + k)], [0.64 + k, floor + 0.12, s * (0.63 + k)], [0.6 + k, floor + 0.2, s * (0.66 + k)], [0.49, floor + 0.24 + k, s * (0.66 + k)]], 0.02, DARK, 6) for k in (0.0, 0.06)]
	# the arms: upright faces that lean in from knee to top, their insides leaning out above it, their outer feet cut away to turn within the plate
	after = lambda y: -0.54 if y < 1.087 else -0.54 + (y - 1.087) * 0.2544
	ahead = lambda y: 0.512 - max(0.0, y - 0.9) * 0.208
	slope = np.array([0.2544, 1.0, 0]) / math.hypot(0.2544, 1.0)
	for s in (-1, 1):
		rings = []
		for y, inner, reach, bevel in ((0.0, 0.548, 0.22, 0.02), (0.217, 0.548, 0.31, 0.02), (0.395, 0.548, 1, 0.02), (1.087, 0.548, 1, 0.02), (1.36, 0.67, 1, 0.02), (2.05, 0.67, 1, 0.02), (2.065, 0.685, 1, 0.034)):
			a, b = after(y), ahead(y)
			c, d = max(a, -reach), min(b, reach)
			rings.append([[x, y + floor, s * z] for x, z in ((a, inner), (b, inner), (max(d, b - 0.03) if reach == 1 else d, 0.944 - bevel), (d - bevel, 0.944), (c + bevel, 0.944), (c, 0.944 - bevel))])
		train.append(solid(rings, GREY))
		wall, face = lambda x, y: [x, y + floor, s * 0.944], [0, floor, s * 0.944]
		# the plates its feet spread on, inside, and a rib across each
		train.append(plate([0, floor, s * 0.539], X, Y, [[-0.545, 0.52], [-0.84, 0.0], [0.82, 0.0], [0.515, 0.52]], (), 0.022))
		train += [solid([[[x, floor, s * 0.54], [x, floor, s * 0.74], [x, floor + 0.16, s * 0.56], [x, floor + 0.2, s * 0.54]] for x in (a - 0.01, a + 0.01)], GREY) for a in (-0.62, 0.6)]
		# four doors down its outer face: hinged ahead, a grip in each, screwed round
		for corners, radii, grip in (
				([[0.285, 1.905], [-0.245, 1.92], [-0.325, 1.585], [0.235, 1.565]], (0.03, 0.11, 0.07, 0.03), ([-0.143, 1.722], Y)), ([[0.234, 1.525], [-0.2, 1.54], [-0.205, 1.055], [0.234, 1.01]], (0.03, 0.09, 0.07, 0.05), ([0.026, 1.227], X)),
				([[0.214, 0.85], [-0.205, 0.878], [-0.205, 0.512], [0.205, 0.475]], (0.05, 0.08, 0.06, 0.05), ([0.012, 0.66], Y)), ([[0.157, 0.364], [-0.215, 0.387], [-0.19, 0.1], [0.13, 0.1]], (0.04, 0.07, 0.05, 0.05), None)):
			outline = [[x * s, y] for x, y in filleted(corners, radii)][::-s]
			train.append(panel(face, X * s, Y, outline, 0.016))
			train += studs(face, X * s, Y, outline)
			if grip:
				train.append(handle([grip[0][0], grip[0][1] + floor, s * 0.958], grip[1], Z * s, 0.17, 0.045))
		train += [turned([x, y + floor - 0.022, s * 0.95], Y, [[0, 0.028], [0.044, 0.028]], GREY, 10) for x, y in ((0.316, 1.82), (0.33, 1.63))]
		for x, y in ((0.388, 0.794), (-0.386, 0.824)):   # the lugs it is lifted by
			train.append(panel(wall(x, y), X * s, Y, [[-0.035, -0.06], [0.035, -0.06], [0.03, 0.05], [-0.03, 0.05]], 0.016))
			train.append(turned([x, y + floor, s * 0.95], Z * s, [[0, 0.026], [0.05, 0.026], [0.055, 0.036], [0.075, 0.036]], GREY, 10))
		# its steps, fore and aft
		for y in (0.43, 1.77):
			train += tread([after(y), y + floor, s * 0.79], -X, Z, 0.25, 0.15) + tread([ahead(y), y + floor, s * 0.79], X, Z, 0.25, 0.15)
		# down its after edge: the caution plate, an eye above it, a small label and a roller below
		board = lambda y0, y1, proud, paint: panel([after(1.235), 1.235 + floor, s * 0.775], Z, slope, [[-0.14, y0], [0.14, y0], [0.14, y1], [-0.14, y1]], proud, paint)
		train += [board(-0.13, 0.13, 0.01, "white"), board(0.05, 0.118, 0.016, DARK)]
		train += [block((after(1.44) - 0.05, after(1.44) + 0.03), (1.4 + floor, 1.5 + floor), sorted((s * 0.86, s * 0.89))), turned([after(1.44) - 0.06, 1.44 + floor, s * 0.86], Z * s, [[0, 0.045], [0.03, 0.045]], GREY, 12),
			panel([-0.54, 0.95 + floor, s * 0.74], Z, Y, [[-0.035, -0.02], [0.035, -0.02], [0.035, 0.02], [-0.035, 0.02]], 0.006, "white"),
			block((-0.6, -0.53), (0.77 + floor, 0.89 + floor), sorted((s * 0.6, s * 0.64))), turned([-0.61, 0.83 + floor, s * 0.555], Z * s, [[0, 0.05], [0.06, 0.05]], GREY, 14)]
		# inside its top: the spring post by the after edge, and a pierced bracket with its eye
		train += [turned([-0.36, 1.39 + floor, s * 0.615], Y, [[0, 0.036], [0.3, 0.036], [0.31, 0.026], [0.38, 0.026], [0.385, 0.016]], GREY, 12)] + [block((-0.385, -0.335), (y + floor, y + 0.04 + floor), sorted((s * 0.6, s * 0.68))) for y in (1.42, 1.62)]
		train.append(plate([0, floor, s * 0.6], X, Y, [[0.27, 1.97], [0.27, 2.05], [-0.1, 2.165], [-0.16, 2.125], [-0.23, 2.05], [-0.2, 1.97]],
			[[[0.17, 2.0], [0.14, 2.035], [-0.05, 2.09], [-0.09, 2.0]]] + [[0.2 - 0.032 * k, 2.053 + 0.0099 * k, 0.007] for k in range(8)], 0.018))
		train += [block((x - 0.012, x + 0.012), (1.975 + floor, 2.0 + floor), sorted((s * 0.595, s * 0.68))) for x in (0.22, -0.14)] + [turned([-0.2, 2.075 + floor, s * 0.585], Z * s, [[0, 0.035], [0.035, 0.035]], GREY, 12)]
		train.append(turned([0, trunnion, s * 0.69], -Z * s, [[0, 0.17], [0.2, 0.17]], GREY, 24))   # the trunnion
	# the guide: its two ends full, and between them a waist whose sides are cut away to a frame of ribs
	top, bottom = middle + H / 2, middle - H / 2
	fore, aft = front - 0.71, back + 0.504
	notch = (1.35 + floor, 2.115 + floor)
	at = lambda x, *rest, **more: guide(x, W, top, bottom, cut, notch, *rest, **more)
	e = [solid([at(back, k=0.985), at(back + 0.015), at(aft - 0.045), at(aft - 0.002, 0.005, 0.02), at(aft, 0.005, 0.02, 0.08), at(aft + 0.23, 0.03, 0.02, 0.08), at(fore - 0.19, 0.03, 0.02, 0.08), at(fore - 0.022, 0.002, 0.02, 0.08), at(fore - 0.02, 0.002, 0.02),
		at(fore), at(front - 0.015), at(front, k=0.985)], GREY, True)]
	across, heights = [aft, -0.846, -0.495, -0.27, 0.12, 0.451, 0.734, fore - 0.022], [y + floor for y in (1.35, 1.508, 1.64, 1.785, 1.93, 2.115)]
	for s in (-1, 1):
		z, holes = s * (w - 0.056), []
		for x0, x1 in zip(across, across[1:]):
			for y0, y1 in zip(heights, heights[1:]):
				a, b, c, d = x0 + 0.013, x1 - 0.013, y0 + 0.007, y1 - 0.007
				holes.append([[a, c + 0.018], [a + 0.018, c], [b - 0.018, c], [b, c + 0.018], [b, d - 0.018], [b - 0.018, d], [a + 0.018, d], [a, d - 0.018]])
				e += [turned([x, y, s * (w - 0.1)], Z * s, [[-0.005, 0.018], [0.01, 0.018], [0.018, 0.009]], GREY, 6) for x, y in (((a + 0.035, d - 0.035), (b - 0.035, c + 0.035)) if x1 - x0 > 0.25 else ((b - 0.035, d - 0.035),))]
		e.append(plate([0, 0, z], X, Y, [[across[0] + 0.002, heights[0] + 0.005], [across[-1] - 0.002, heights[0] + 0.005], [across[-1] - 0.002, heights[-1] - 0.005], [across[0] + 0.002, heights[-1] - 0.005]], holes, 0.08))
		e.append(turned([0, trunnion, s * (w - 0.11)], Z * s, [[0, 0.19], [0.12, 0.19], [0.125, 0.18]], GREY, 32))   # the boss it turns on
		e += [rod([-0.3, 1.8 + floor, s * w], [-1.03, 1.824 + floor, s * w], 0.012, GREY, 6)] + [block((x - 0.02, x + 0.02), (y + floor - 0.02, y + floor + 0.02), sorted((s * (w - 0.03), s * (w + 0.014)))) for x, y in ((-0.31, 1.8), (-1.03, 1.824))]
	# the end plates, each cell's cover ringed on them
	cells = []
	for x, d in ((front, 1), (back, -1)):
		e.append(solid([at(x - d * 0.01, k=0.97), at(x + d * 0.018, k=0.97), at(x + d * 0.022, k=0.962)], GREY))
		for r in range(6):
			count = 4 if r % 2 else 3
			for c in range(count):
				y, z = middle + 0.52 - r * 0.2164, (c - (count - 1) / 2) * 0.2265
				e.append(turned([x + d * 0.02, y, z], X * d, [[-0.005, 0.094], [0.006, 0.094], [0.009, 0.09]], GREY, 20))
				if d > 0:
					cells.append([x + 0.056, y, z])
		# hinged down one side and latched down the other
		for s in (-1, 1):
			for y in ((2.18, 1.35) if s * d < 0 else (1.98, 1.38)):
				y += floor
				leaf = lambda a, b, out: block(sorted((x + d * a, x + d * b)), (y - 0.05, y + 0.05), sorted((s * (w - 0.02), s * (w + out))))
				if s * d < 0:
					e += [leaf(-0.13, -0.05, 0.02), rod([x - d * 0.09, y, s * (w + 0.03)], [x + d * 0.05, y, s * (w + 0.03)], 0.013, GREY, 6), rod([x + d * 0.045, y - 0.035, s * (w + 0.03)], [x + d * 0.045, y + 0.035, s * (w + 0.03)], 0.017, GREY, 6)]
				else:
					e += [leaf(-0.12, 0.02, 0.012), rod([x + d * 0.012, y - 0.06, s * (w + 0.012)], [x + d * 0.012, y + 0.06, s * (w + 0.012)], 0.016, GREY, 6)]
	# the keel box under it, square behind and running up ahead, and the hasps along its edge
	keel = up([[-1.136, 1.17], [-1.136, 0.905], [0.3, 0.885], [1.369, 0.957], [1.5, 1.09], [1.52, 1.17]])
	e.append(solid([[[x, y, z] for x, y in keel] for z in (-0.3, 0.3)], GREY))
	for x, y in ((-1.0, 0.905), (-0.677, 0.898), (0.0, 0.89), (0.7, 0.912)):
		e += [q for s in (-1, 1) for q in (block((x - 0.025, x + 0.025), (y + floor - 0.035, y + floor + 0.06), sorted((s * 0.295, s * 0.325))), rod([x - 0.035, y + floor + 0.02, s * 0.33], [x + 0.035, y + floor + 0.02, s * 0.33], 0.012, GREY, 6))]
	return {"fixed": fixed, "train": train, "elevation": e, "trunnion": [0, trunnion, 0], "muzzles": cells}


def phalanx(size):
	# The Mk 15, block 1B, measured in dvids6604497 through a camera solved on its radar's drum: `radius` the drum's, `flanges` the heights of its foot and
	# of the radome's joint, `top` the radome's, `barrel` the gun's height, `reach` its muzzles', `well` the opening the magazine swings down into.
	# Its left side is seen, its right is taken for the same but for the camera
	radius, top, gun, reach, well = (size[k] for k in ("radius", "top", "barrel", "reach", "well"))
	foot, dome = size["flanges"]
	pivot = gun + 0.07
	circle = lambda r, n=32: [[r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)] for k in range(n)]
	fixed = [turned([0, 0, 0], Y, [[-0.05, 0.92], [0.12, 0.92], [0.12, 0.84], [0.17, 0.84], [0.17, well], [0.02, well]], GREY, 40)] + bolts([0, 0.12, 0], Y, 0.88, 24, 0.018)
	# the yoke: a floor open over the well, and an arm each side, its ends sloping in to its top
	low, high, front, after, slope, near, far = 0.27, 1.606, 0.298, -0.274, 0.212, 0.642, 0.905
	ahead, behind = (lambda y: front + slope * (high - y)), (lambda y: after - slope * (high - y))
	edge = far - 0.02   # the floor ends inside the arms: level with their faces it drew a dark line along each arm's foot
	train = [dict(turned([0, 0.16, 0], Y, [[0, 0.86], [0.1, 0.86], [0.12, 0.84], [0.12, well], [0, well]], GREY, 40), closed=True),
		plate([0, 0.3, 0], X, Z, [[behind(low) + 0.02, -edge], [ahead(low) - 0.02, -edge], [ahead(low) + 0.25, -0.5], [ahead(low) + 0.25, 0.5], [ahead(low) - 0.02, edge], [behind(low) + 0.02, edge], [behind(low) - 0.25, 0.5], [behind(low) - 0.25, -0.5]], [circle(well + 0.01)], 0.05)]
	for s in (-1, 1):
		face = s * far
		train.append(slab([[behind(low), low], [ahead(low), low], [front, high], [after, high]], s * near, face, GREY, 0.025))
		way = lambda outline: [[x * s, y] for x, y in outline][::s]
		train.append(panel([0, 0, face], X * s, Y, way([[0.345, 1.186], [0.296, 1.496], [0.204, 1.521], [-0.116, 1.505], [-0.209, 1.463], [-0.277, 1.194], [-0.24, 1.151], [0.0, 1.135], [0.268, 1.132]]), 0.02))
		train.append(panel([0, 0, face], X * s, Y, way([[0.3, 0.5], [0.3, 1.02], [0.2, 1.11], [-0.24, 1.11], [-0.3, 1.05], [-0.38, 0.5]]), 0.015))
		train.append(panel([0, 0, face], X * s, Y, way(rounded(0.36, 0.84, 0.46, 0.98, 0.02, 1)), 0.012))
		train.append(handle([-0.13, 1.306, face + s * 0.018], Y, Z * s, 0.21, 0.05))
		train += [block((x - 0.05, x + 0.05), (y - 0.022, y + 0.022), sorted((face - s * 0.01, face + s * 0.045))) for x, y in ((0.33, 1.397), (0.34, 1.209))]
		# four steps up each end of the arm
		for y in (0.5, 0.78, 1.06, 1.34):
			train += tread([ahead(y), y, s * 0.79], X, Z, 0.16) + tread([behind(y), y, s * 0.79], -X, Z, 0.16)   # clear of the drum's box, laid high
		train += [turned([0, pivot, s * 0.49], Z * s, [[0, 0.24], [0.05, 0.24], [0.06, 0.12], [near - 0.48, 0.12]], GREY, 28)]
	# what elevates: the frame the drum stands on, a box of plates open behind, its opening braced
	head, foot_, back, fore, half = foot, 1.13, -0.493, 0.53, 0.497
	e = [block((back, fore), (head - 0.03, head), (-half, half)), block((-0.4, fore), (foot_, head - 0.03), (0.03 - half, half - 0.03)), block((-0.412, -0.4), (foot_ + 0.02, head - 0.05), (0.05 - half, half - 0.05), DARK)]
	e += [block((back, fore), (foot_, head - 0.03), sorted((s * half, s * (half - 0.03)))) for s in (-1, 1)] + [block((back, -0.4), (foot_, foot_ + 0.03), (0.03 - half, half - 0.03))]
	low_, high_ = foot_ + 0.03, head - 0.03
	windows = [[[s * a, b] for a, b in ((0.39, low_ + 0.05), (0.39, high_ - 0.1), (0.35, high_ - 0.05), (0.14, high_ - 0.05), (0.06, high_ - 0.12), (0.17, low_ + 0.05))] for s in (-1, 1)]
	e.append(plate([-0.47, 0, 0], Z, Y, [[0.03 - half, low_], [half - 0.03, low_], [half - 0.03, high_], [0.03 - half, high_]], windows + [[0, low_ + 0.12, 0.05]], 0.02))
	# a sector's bracket on each side of it, over the trunnion, and worn strips down its corners
	for s in (-1, 1):
		e.append(plate([0, 0, s * (half + 0.035)], X, Y, [[0.02, 1.56], [0.24, 1.46], [0.31, 1.5], [0.31, 1.66], [0.03, 1.66]], [drawn_in([[0.03, 1.655], [0.16, 1.655], [0.05, 1.555]], 0.012), drawn_in([[0.15, 1.655], [0.29, 1.65], [0.23, 1.48]], 0.014)], 0.07))
		e += [solid([[[x, y, s * (half + d)] for x, y in ((a, foot_ + 0.02), (b, foot_ + 0.02), (b, head - 0.035), (a, head - 0.035))] for d in (-0.004, 0.004)], "brown") for a, b in ((0.485, 0.525), (-0.485, -0.44))]
	# the truss that steadies the barrels: five plates cut out to frames and their diagonals, drawn in to the plate the gun's collar is bolted to
	nose, wide, up, down = 1.03, 0.165, gun + 0.16, gun - 0.14
	run = np.array([fore - nose, 0, half - wide])
	length = np.linalg.norm(run)
	for s in (-1, 1):
		e.append(braced([nose, 0, s * wide], run * [1, 1, s] / length, Y, [[0, down], [length, foot_], [length, head - 0.01], [0, up]], 0.026))
	rise = np.array([fore - nose, head - 0.01 - up, 0])
	e.append(braced([nose, up, 0], rise / np.linalg.norm(rise), Z, [[0, -wide], [np.linalg.norm(rise), -half], [np.linalg.norm(rise), half], [0, wide]], 0.026))
	fall = np.array([fore - nose, foot_ - down, 0])
	e.append(braced([nose, down, 0], fall / np.linalg.norm(fall), Z, [[0, -wide], [np.linalg.norm(fall), -half], [np.linalg.norm(fall), half], [0, wide]], 0.026))
	e.append(plate([nose, gun, 0], Z, Y, [[-wide - 0.01, down - gun - 0.01], [wide + 0.01, down - gun - 0.01], [wide + 0.01, up - gun + 0.01], [-wide - 0.01, up - gun + 0.01]], [[0, 0, 0.1]], 0.026))
	e += [dict(turned([nose, gun, 0], X, [[0, 0.098], [0, 0.142], [0.026, 0.142], [0.026, 0.12], [0.075, 0.12], [0.075, 0.098]], GREY, 28), closed=True), turned([nose, gun, 0], X, [[-0.06, 0.1], [0.05, 0.1]], DARK, 20)] + bolts([nose + 0.026, gun, 0], X, 0.131, 8, 0.009, 0.01)
	# six barrels in their collar, joined by links half way, and the pierced sleeve at the muzzles
	for k in range(6):
		a = math.radians(60 * k + 30)
		y, z = 0.058 * math.sin(a), 0.058 * math.cos(a)
		e.append(turned([nose, gun + y, z], X, [[0, 0.021], [reach - nose, 0.021]], DARK, 10))
		b = a + math.radians(30)
		u, v = 0.066 * math.sin(b), 0.066 * math.cos(b)
		e.append(turned([1.27, gun + u, v], X, [[0, 0.011], [0.075, 0.011]], DARK, 6))
	e.append(dict(turned([reach - 0.38, gun, 0], X, [[0, 0.088], [0, 0.098], [0.35, 0.098], [0.35, 0.088]], DARK, 28), closed=True))
	e.append(turned([reach - 0.36, gun, 0], X, [[0, 0.03], [0.34, 0.03]], DARK, 10))
	e += [turned([reach - 0.38 + x, gun + 0.0975 * math.sin(t), 0.0975 * math.cos(t)], [0, math.sin(t), math.cos(t)], [[0, 0.011], [0.0015, 0.011]], "room", 8) for x in (0.05, 0.1, 0.15, 0.22, 0.27, 0.32) for t in (math.radians(60 * k + 30) for k in range(6))]
	# the magazine below: its drum, the ring its after cover is bolted to, that cover's face with its gears, and the belts of links it is fed by
	m, r = gun - 0.56, 0.385
	e.append(turned([0, m, 0], X, [[-0.72, 0.31], [-0.69, 0.35], [-0.47, 0.365], [-0.47, 0.405], [-0.42, 0.405], [-0.42, r], [0.5, r], [0.5, 0.405], [0.54, 0.405], [0.54, 0.35], [0.66, 0.28], [0.68, 0.2]], GREY, 36))
	e += [block(x, (m + 0.33, foot_ + 0.01), (-0.17, 0.17)) for x in ((-0.34, -0.24), (0.3, 0.4))]   # the saddles it hangs from the frame by
	face = [[0.3 * math.cos(math.radians(t)), 0.3 * math.sin(math.radians(t))] for t in range(-84, 85, 14)]
	e.append(solid([[[x, m + b, a] for a, b in face] for x in (-0.724, -0.7)], DARK))
	e += [turned([-0.72, m + y, z], -X, [[-0.01, g], [0.025, g], [0.025, 0.02], [0.04, 0.02]], "room", 16) for y, z, g in ((0.05, 0.1, 0.065), (-0.04, 0.22, 0.06), (-0.15, 0.14, 0.06))]
	e += [solid([[[x, m + q * math.sin(t), q * math.cos(t)] for q, t in ((0.35, t0), (0.35, t1), (0.377, t1), (0.377, t0))] for x in (-0.66, -0.5)], GREY) for t0, t1 in ((math.radians(d), math.radians(d + 26)) for d in (20, 65, 110, 155, 200))]
	e += [bent([[-0.7, m - 0.2, 0.1], [-0.72, m - 0.31, 0.05], [-0.65, m - 0.4, -0.08], [-0.55, m - 0.4, -0.22], [-0.38, m - 0.34, -0.3], [-0.1, m - 0.29, -0.32]], 0.032, DARK, 6)]
	feed = [[0.86, m + 0.3, -0.3], [0.9, m + 0.1, -0.3], [0.87, m - 0.04, -0.29], [0.76, m - 0.1, -0.24], [0.68, m - 0.08, -0.16]]
	e += [bent(feed, 0.034, DARK, 8), solid([[[x, m + y, z] for x, y in ((0.74, 0.42), (0.8, 0.5), (0.88, 0.48), (0.96, 0.32), (0.94, 0.24), (0.84, 0.26))] for z in (-0.38, -0.33)], GREY), block((0.76, 0.9), (m + 0.28, m + 0.42), (-0.33, -0.05), DARK)]
	e += [turned([x, m + y, -0.38], -Z, [[0, 0.016], [0.022, 0.016]], DARK, 8) for x, y in ((0.8, 0.44), (0.86, 0.43), (0.84, 0.34), (0.91, 0.32))]
	# the drum in its case, standing on a ring pierced with slots; the radome's joint and its latches
	r = radius
	e.append(turned([0, 0, 0], Y, [[foot - 0.02, r + 0.035], [foot + 0.012, r + 0.035], [foot + 0.012, r + 0.008], [foot + 0.055, r + 0.008], [foot + 0.055, r + 0.018], [foot + 0.07, r + 0.018], [foot + 0.07, r], [dome - 0.04, r], [dome - 0.04, r + 0.006], [dome, r + 0.006],
		[dome, r - 0.01]], GREY, 56))
	e += [solid([[[q * math.cos(a), y, q * math.sin(a)] for a, y in ((t - 0.045, foot + 0.018), (t + 0.045, foot + 0.018), (t + 0.045, foot + 0.05), (t - 0.045, foot + 0.05))] for q in (r - 0.01, r + 0.011)], DARK) for t in (2 * math.pi * k / 50 for k in range(50))]
	rise = top - dome
	e.append(turned([0, 0, 0], Y, [[dome, r]] + [[dome + rise * math.sin(math.radians(t)) ** 0.438, r * math.cos(math.radians(t)) ** 0.734] for t in (1, 4, 10, 18, 27, 36, 45, 54, 62, 70, 77, 83)] + [[top, 0]], "radome", 56))
	about = lambda degrees: (np.array([math.cos(math.radians(degrees)), 0, math.sin(math.radians(degrees))]), np.array([-math.sin(math.radians(degrees)), 0, math.cos(math.radians(degrees))]))
	for degrees, y in ((-62, 2.8), (-151, 2.87), (-185, 2.14), (-148, 1.83), (62, 2.8), (151, 2.87), (20, 2.14), (-20, 2.8), (40, 1.83)):
		n, side = about(degrees)
		# a grab bar between two pierced brackets
		for s in (-1, 1):
			e.append(plate(n * r + side * s * 0.075 + Y * y, n, Y, [[-0.02, -0.05], [0.04, -0.05], [0.085, -0.015], [0.085, 0.015], [-0.02, 0.05]], [drawn_in([[0.0, -0.05], [0.09, 0.0], [0.0, 0.045]], 0.012)], 0.012))
		e.append(rod(n * (r + 0.075) - side * 0.085 + Y * y, n * (r + 0.075) + side * 0.085 + Y * y, 0.011, GREY, 6))
	for degrees in (-100, -178, 100, 0):
		n, side = about(degrees)
		e.append(bent([n * (r - 0.01) + side * a + Y * (dome + b) + n * c for a, b, c in ((-0.09, 0.02, 0), (-0.09, 0.015, 0.05), (-0.08, -0.05, 0.075), (0.08, -0.05, 0.075), (0.09, 0.015, 0.05), (0.09, 0.02, 0))], 0.009, GREY, 6))
	for k in range(6):
		n, side = about(60 * k - 63)
		e.append(solid([[n * (r - 0.01) + side * u + Y * (dome + v) for u, v in ((-0.03, -0.05), (0.03, -0.05), (0.04, 0.0), (0.03, 0.045), (-0.03, 0.045), (-0.04, 0.0))], [n * (r + 0.022) + side * u + Y * (dome + v) for u, v in ((-0.02, -0.035), (0.02, -0.035), (0.03, 0.0), (0.02, 0.03), (-0.02, 0.03), (-0.03, 0.0))]], GREY))
	# a door down its after side, and its three hinges
	arc = [math.radians(t) for t in range(-218, -136, 9)]
	shell = lambda k: [[k * math.cos(a), 1.87, k * math.sin(a)] for a in arc] + [[k * math.cos(a), 2.83, k * math.sin(a)] for a in reversed(arc)]
	e.append(solid([shell(r - 0.01), shell(r + 0.006)], GREY))
	for y in (1.96, 2.34, 2.73):
		n, side = about(-137)
		e += [turned(n * (r + 0.014) + Y * (y - 0.05), Y, [[0, 0.013], [0.1, 0.013]], GREY, 8), solid([[n * k + side * u + Y * (y + v) for u, v in ((-0.055, -0.035), (0.055, -0.035), (0.055, 0.035), (-0.055, 0.035))] for k in (r - 0.01, r + 0.011)], GREY)]
	# the camera at the left: a long box beside the drum with a round end, a turntable on it, and a white body that narrows to its window
	z, y = -0.6, 2.005
	e += [block((-0.19, 0.49), (y - 0.205, y), (z - 0.105, z + 0.14)), turned([0.48, y - 0.1, z], X, [[0, 0.138], [0.018, 0.138]], GREY, 28)]
	z = -0.585
	e += [block((0.06, 0.3), (y - 0.01, y + 0.03), (z - 0.1, z + 0.08), "chock"), turned([0.18, y + 0.025, z], Y, [[0, 0.15], [0.01, 0.165], [0.03, 0.165], [0.045, 0.14], [0.11, 0.14], [0.12, 0.165], [0.145, 0.165], [0.145, 0.172], [0.18, 0.172], [0.18, 0.12], [0.22, 0.12]], "chock", 28)]
	e += [turned([0.03, y + 0.09, z - 0.04], -X, [[0, 0.03], [0.05, 0.03], [0.05, 0.042], [0.075, 0.042]], "chock", 10), rod([0.05, y + 0.02, z - 0.02], [-0.05, y + 0.02, z - 0.02], 0.022, "chock", 10)]
	n, _ = about(-100)
	e.append(turned(n * (r - 0.02) + Y * 2.13, n, [[0, 0.13], [0.035, 0.13], [0.045, 0.11]], GREY, 24))
	middle = y + 0.405
	body = lambda x, w, h, k, lift=0.0: [[x, middle + v + (lift if v < 0 else 0), z + u] for u, v in rounded(-w / 2, -h / 2, w / 2, h / 2, k, 3)]
	e.append(solid([body(-0.3, 0.24, 0.26, 0.02, 0.08), body(-0.21, 0.28, 0.28, 0.02), body(-0.02, 0.29, 0.29, 0.03), body(-0.01, 0.325, 0.325, 0.04), body(0.015, 0.325, 0.325, 0.04), body(0.025, 0.29, 0.29, 0.04), body(0.3, 0.29, 0.29, 0.08), body(0.31, 0.325, 0.325, 0.1), body(0.335, 0.325, 0.325, 0.1),
		body(0.345, 0.285, 0.29, 0.1), body(0.5, 0.25, 0.26, 0.08), body(0.505, 0.27, 0.28, 0.08), body(0.53, 0.27, 0.28, 0.08)], "white"))
	e += [turned([0.525, middle, z], X, [[0, 0.1], [0.025, 0.1], [0.025, 0.08], [0.012, 0.08]], DARK, 20), turned([0.532, middle, z], X, [[0, 0.08], [0.008, 0.08]], GLASS, 20)]
	e += [block((0.27, 0.43), (middle + 0.13, middle + 0.225), (z - 0.05, z + 0.07), "white")] + [solid([[[x, middle + v, z + s * 0.155] for x, v in ((0.13, -0.15), (0.17, -0.15), (0.25, 0.12), (0.22, 0.12))] for s in (a, b)], "white") for a, b in ((-1, -0.9), (0.9, 1))]
	# its washer's bottle on a bracket behind it, a cable, and the struts that hold it off the drum
	n, side = about(-123)
	at_ = lambda out, u, v: n * (r + out) + side * u + Y * v
	e += [solid([[at_(a, u, v) for a, v in ((-0.02, 2.38), (0.15, 2.43), (0.15, 2.45), (-0.02, 2.45))] for u in (-0.09, 0.09)], GREY), solid([[at_(a, u, v) for a, u in ((0.01, -0.08), (0.14, -0.08), (0.14, 0.08), (0.01, 0.08))] for v in (2.45, 2.62)], "blue"), turned(at_(0.075, 0.0, 2.62), Y, [[0, 0.035], [0.035, 0.035]], DARK, 12)]
	e += [bent([[-0.27, middle + 0.05, z + 0.04], [-0.36, middle + 0.05, z + 0.02], [-0.39, middle - 0.06, z], [-0.36, middle - 0.19, z - 0.01], [-0.25, middle - 0.18, z]], 0.02, DARK, 6)]
	for degrees, high_, ends in ((-76, 2.71, ([0.18, 2.52, z + 0.12], [0.04, 2.55, z + 0.12])), (-123, 2.33, ([-0.06, 2.2, z + 0.06], [-0.2, 2.31, z + 0.05]))):
		n, side = about(degrees)
		e.append(solid([[n * k + side * u + Y * (high_ + v) for u, v in ((-0.05, -0.05), (0.05, -0.05), (0.05, 0.05), (-0.05, 0.05))] for k in (r - 0.01, r + 0.07)], GREY))
		e += [rod(n * (r + 0.04) + side * s * 0.03 + Y * high_, end, 0.02, "chock", 8) for s, end in zip((1, -1), ends)]
	return {"fixed": fixed, "train": train, "elevation": e, "trunnion": [0, pivot, 0], "muzzles": [[reach, gun, 0]]}


def gun(size):
	# The Mk 38 Mod 2: a 25 mm gun in a cover between two cheeks on a turning plate, its sight on an arm to the right. `height` is the trunnions' above
	# the deck and `ahead` their place before the axis it turns on, `reach` the muzzle's from that axis, `plate` the turning plate's radius, `sight` the
	# sight's axis and top, `head` its head's radius. Below, places are from the middle of the trunnions, as they were measured
	h, a, reach, R, H = (size[k] for k in ("height", "ahead", "reach", "plate", "head"))
	sx, top, sz = size["sight"]
	o = lambda x, y, z: [x + a, y + h, z]
	floor = h - 0.831
	# the stand: a flange bolted to the deck, a drum, the ring the plate turns on
	fixed = [turned([0, 0, 0], Y, [[-0.05, 0.735], [0.035, 0.735], [0.04, 0.655], [floor - 0.17, 0.655], [floor - 0.165, 0.69], [floor - 0.105, 0.69], [floor - 0.1, 0.64], [floor - 0.05, 0.64]], GREY, 40)]
	fixed += bolts([0, 0.03, 0], Y, 0.7, 16, 0.02, 0.03) + bolts([0, floor - 0.168, 0], -Y, 0.673, 20, 0.012, 0.018)
	for k in range(8):
		c, s = math.cos(math.pi * (k + 0.5) / 4), math.sin(math.pi * (k + 0.5) / 4)
		fixed.append(solid([[[c * r - s * t, y, s * r + c * t] for r, y in ((0.64, 0.02), (0.725, 0.02), (0.64, 0.17))] for t in (-0.008, 0.008)], GREY))
	train = [turned([0, 0, 0], Y, [[floor - 0.075, 0.68], [floor - 0.07, R - 0.01], [floor - 0.006, R], [floor, R - 0.006]], GREY, 56)]
	u, v = np.array([-0.399, -0.854]) / 0.943, np.array([0.854, -0.399]) / 0.943   # down the cheeks' rear edges, and forward of them
	for s in (-1, 1):
		# a cheek: the rail along its rear edge and top, the housing outside it, sloped above and square below, with a framed port; a lifting eye
		train.append(slab([[x + a, y + h] for x, y in ((0.0, 0.022), (-0.437, 0.022), (-0.836, -0.835), (-0.765, -0.835), (-0.395, -0.045), (0.0, -0.045))], s * 0.37, s * 0.432, GREY))
		wall = [(0.14, -0.15), (-0.36, -0.09), (-0.72, -0.835), (0.2, -0.835)]
		train.append(solid([[o(x, y, s * 0.375) for x, y in wall], [o(x, y, s * 0.43) for x, y in wall], [o(x, y, s * 0.635) for x, y in ((0.04, -0.44), (-0.33, -0.4), (-0.53, -0.835), (0.1, -0.835))]], GREY))
		train.append(plate(o(-0.205, -0.71, s * 0.642), X, Y, rounded(-0.18, -0.068, 0.18, 0.068, 0.012, 1), [rounded(-0.155, -0.045, 0.155, 0.045, 0.006, 1)], 0.03))
		train.append(solid([[o(x, y, s * z) for x, y in ((-0.365, -0.76), (-0.045, -0.76), (-0.045, -0.66), (-0.365, -0.66))] for z in (0.62, 0.6365)], DARK))
		train.append(plate(o(-0.56, -0.262, s * 0.445), X, Y, [[0.1, -0.075], [0.1, 0.05], [0.03, 0.05], [-0.02, 0.045], [-0.05, 0.015], [-0.052, -0.02], [-0.03, -0.075]], [rounded(-0.018, -0.018, 0.018, 0.018, 0.017, 3)], 0.028))
		# the trunnion's drum with its cap and screws, the axle in to the cover
		train += [turned(o(0, 0, s * 0.366), Z * s, [[0, 0.1], [0.004, 0.108], [0.012, 0.108], [0.014, 0.104], [0.15, 0.104], [0.152, 0.11], [0.166, 0.11], [0.17, 0.06]], GREY, 28), turned(o(0, 0, s * 0.53), Z * s, [[0, 0.05], [0.1, 0.05], [0.106, 0.044]], GREY, 20)]
		train += bolts(o(0, 0, s * 0.53), Z * s, 0.086, 8, 0.011, 0.014)
	# along the right cheek's inner edge, the clips of the channel its cables run in
	train.append(solid([[o(x, y, z) for x, y in ((-0.43, 0.035), (-0.45, 0.03), (-0.8, -0.72), (-0.78, -0.72))] for z in (0.345, 0.375)], GREY))
	for t in (0.02, 0.17, 0.3, 0.45, 0.62, 0.8):
		p = np.array([-0.437, 0.022]) + u * t
		ring = lambda k, out: [o(*(p + u * i * 0.026 * k + v * j - v * out), z) for i, j, z in ((-1, 0, 0.352 - 0.018 * k), (1, 0, 0.352 - 0.018 * k), (1, 0, 0.352 + 0.026 * k), (-1, 0, 0.352 + 0.026 * k))]
		train += [solid([ring(1, -0.02), ring(1, 0.02)], GREY), turned(o(*(p + v * -0.018), 0.356), [-v[0], -v[1], 0], [[0, 0.012], [0.016, 0.012]], DARK, 6)]
	# on the right cheek the motor's drum; on the left a box on the sloping rear face; on the plate two covers, a ball's socket and the feed's dark box, sloped behind for the grips to clear when the gun is laid high
	train.append(turned(o(-0.139, -0.505, 0.6), Z, [[0, 0.142], [0.055, 0.142], [0.06, 0.13], [0.24, 0.13], [0.246, 0.12]], GREY, 28))
	box = np.array([[-0.466, -0.43, -0.663], [-0.558, -0.39, -0.483], [-0.629, -0.507, -0.478], [-0.537, -0.555, -0.659]])
	train.append(solid([[o(*q) for q in box], [o(*q) for q in box + [0.14, 0.02, 0.075]]], GREY))
	train += [turned(o(-0.774, -0.835, -0.074), Y, [[0, 0.055], [0.014, 0.055]], GREY, 14), turned(o(-0.488, -0.835, -0.241), Y, [[0, 0.07], [0.03, 0.07], [0.034, 0.045], [0.06, 0.04], [0.085, 0.02]], DARK, 16),
		solid([[o(-0.717 + x, y, -0.239 + z) for x, z in rounded(-0.055, -0.13, 0.055, 0.13, 0.05, 3)] for y in (-0.835, -0.82)], GREY),
		solid([[o(x, y, z) for x, y in ((-0.4, -0.835), (-0.4, -0.79), (-0.24, -0.64), (0.16, -0.64), (0.16, -0.835))] for z in (-0.34, 0.34)], DARK)]
	# hung on the plate's left edge, the lock that holds it in train
	train += [block((a - 0.36, a - 0.16), (floor - 0.07, floor + 0.03), (-0.78, -0.7)), block((a - 0.33, a - 0.19), (floor - 0.02, floor + 0.06), (-0.92, -0.76)), block((a - 0.44, a - 0.33), (floor - 0.28, floor + 0.05), (-0.93, -0.84)),
		rod(o(-0.385, -1.08, -0.885), o(-0.385, -0.72, -0.885), 0.03, GREY, 10)] + [turned(o(-0.44, y, -0.885), -X, [[0, 0.03], [0.02, 0.03]], DARK, 6) for y in (-0.96, -1.06)]
	# the sight: the arm it stands on, two webs under a flange, and its seat; the body with its two bolted joints; the head, its window ahead
	arm = [[-0.03, 0.44], [-0.007, 0.487], [-0.02, 0.527], [-0.124, 0.589], [-0.219, 0.665], [-0.253, 0.729], [-0.253, sz + 0.1], [-0.309, sz + 0.1], [-0.326, 0.64], [-0.26, 0.535], [-0.2, 0.44]]
	train += [solid([[o(x, y, z) for y, z in arm] for x in (c, c + 0.025)], GREY) for c in (-0.235, -0.43)]
	train.append(solid([[o(x, y + d, z) for d in (0, 0.02) for x in ((-0.43, -0.21) if d else (-0.21, -0.43))] for y, z in arm[:7]], GREY))
	place = [sx, h, sz]
	train.append(turned(place, Y, [[-0.3, 0.14], [-0.25, 0.14], [-0.248, 0.13], [-0.24, 0.15], [-0.192, 0.162], [-0.19, 0.222], [-0.15, 0.228], [-0.149, 0.242], [-0.113, 0.242], [-0.112, 0.228], [0.041, 0.228], [0.042, 0.242], [0.07, 0.242], [0.071, 0.228], [0.145, 0.228],
		[0.168, 0.219], [0.176, 0.2], [0.177, 0.123], [0.27, 0.123]], GREY, 40))
	for y in (-0.153, 0.038):
		train += [turned([sx + 0.236 * math.cos(t), h + y, sz + 0.236 * math.sin(t)], Y, [[0, 0.013], [0.044, 0.013]], DARK, 6) for t in (2 * math.pi * (k + 0.5) / 12 for k in range(12))]
	for s in (-1, 1):
		train.append(plate([sx, h + 0.19, sz + s * 0.17], X, Y, [[-0.035, -0.03], [0.035, -0.03], [0.03, 0.02], [0.012, 0.036], [-0.012, 0.036], [-0.03, 0.02]], [rounded(-0.012, -0.006, 0.012, 0.018, 0.011, 3)], 0.02))
	dome = top - h - H
	train.append(turned(place, Y, [[0.262, 0.12], [0.263, H], [0.275, H + 0.003], [0.285, H], [dome, H]] + [[dome + H * math.sin(math.radians(t)), H * math.cos(math.radians(t))] for t in (12, 24, 36, 48, 60, 72, 82)] + [[top - h, 0]], GREY, 40))
	train += [turned([sx, h + 0.583, sz], X, [[0.04, 0.2], [0.15, 0.178], [0.225, 0.152], [0.245, 0.146], [0.245, 0.136], [0.215, 0.134]], GREY, 36), turned([sx, h + 0.583, sz], X, [[0.15, 0.13], [0.222, 0.135]], GLASS, 36)]
	train.append(bent([o(*p) for p in ((-0.5, 0.15, 0.8), (-0.57, 0.12, 0.79), (-0.6, 0.04, 0.77), (-0.61, -0.06, 0.74), (-0.6, -0.14, 0.7), (-0.55, -0.19, 0.64), (-0.46, -0.17, 0.58), (-0.4, -0.1, 0.53))], 0.018, DARK, 8))
	# the gun: its cover, drawn in below, the plate that shuts its rear, the bosses it hangs by
	cover = lambda x, half, crown, w, mid, side, low, foot, base: [o(x, y, z) for y, z in ((crown, half), (mid, w), (low, side), (base, foot), (base, -foot), (low, -side), (mid, -w), (crown, -half))]
	front, rear = cover(0.111, 0.202, 0.104, 0.281, 0.056, 0.275, -0.132, 0.17, -0.19), cover(-0.488, 0.219, 0.104, 0.293, 0.012, 0.325, -0.125, 0.21, -0.234)
	back = lambda x, k: [[x + a, h + (q[1] - h + 0.06) * k - 0.06, q[2] * k] for q in rear]
	e = [solid([front, rear], GREY), solid([back(-0.47, 1.012), back(-0.497, 1.012), back(-0.5, 1.0)], GREY), solid([[o(x, y, z) for z, y in rounded(-0.165, -0.21, 0.165, 0.088, 0.03, 2)] for x in (-0.495, -0.522)], GREY)]
	e.append(turned(o(-0.515, 0.0, -0.09), -X, [[0, 0.038], [0.011, 0.038], [0.012, 0.03]], DARK, 16))
	e += [turned(o(-0.515, y, z), -X, [[0, 0.016], [0.02, 0.016]], GREY, 6) for y, z in ((0.05, -0.13), (0.05, 0.13), (-0.08, -0.14), (-0.08, 0.13), (-0.17, -0.14), (-0.17, 0.14))]
	e += [turned(o(-0.495, y, z), -X, [[0, 0.02], [0.016, 0.02]], DARK, 6) for y, z in ((0.03, -0.215), (0.03, 0.215), (-0.12, -0.255), (-0.12, 0.255))]
	for s in (-1, 1):
		e.append(solid([[o(k * 0.085 * math.cos(t), k * 0.1 * math.sin(t), z * s) for t in (math.pi * (i + 0.5) / 4 for i in range(8))] for z, k in ((0.24, 1), (0.335, 1), (0.342, 0.93))], GREY))
		e.append(turned(o(0, 0, s * 0.335), Z * s, [[0, 0.075], [0.025, 0.075], [0.026, 0.06], [0.06, 0.06]], DARK, 16))
		# a spade grip, on its boss
		e += [turned(o(-0.515, -0.135, s * 0.09), -X, [[0, 0.036], [0.04, 0.036], [0.05, 0.028]], GREY, 14), bent([o(-0.55, -0.135, s * 0.09), o(-0.6, -0.14, s * 0.1), o(-0.64, -0.165, s * 0.145), o(-0.665, -0.2, s * 0.185)], 0.02, GREY, 8),
			turned(o(-0.66, -0.194, s * 0.178), np.array([-0.3, -0.62, s * 0.72]) / 0.996, [[0, 0.026], [0.01, 0.028], [0.14, 0.028], [0.15, 0.02]], DARK, 12)]
		# the gusset from the cover to the sleeve over the barrel's root
		e.append(solid([[o(x, y, s * z) for x, z in ((0.08, 0.1), (0.5, 0.1), (0.5, 0.135), (0.09, 0.268))] for y in (-0.062, -0.042)], GREY))
	e.append(solid([[o(x, y, z) for x, y in ((-0.6, -0.09), (-0.72, -0.13), (-0.68, -0.25), (-0.56, -0.21))] for z in (-0.045, 0.06)], GREY))
	e += [turned(o(-0.705, -0.17, z), [-0.95, -0.31, 0], [[0, 0.012], [0.02, 0.012]], "red", 10) for z in (-0.01, 0.03)]
	e += [rod(o(-0.47, -0.035, 0.305), o(0.08, 0.0, 0.29), 0.014, GREY, 8), block((a - 0.4, a + 0.1), (h - 0.27, h - 0.18), (-0.1, 0.1), DARK)]
	# the chutes its two belts come up by
	e += [solid([[o(x, y, z) for x, z in ((c, z0), (c + 0.16, z0), (c + 0.16, z1), (c, z1))] for c, y in ((-0.2, -0.16), (-0.2, -0.3), (-0.16, -0.42), (-0.08, -0.52))], DARK) for z0, z1 in ((0.13, 0.29), (-0.29, -0.13))]
	# the sleeve over the barrel's root, over it the tube its cases leave by, the barrel and its brake
	line = h - 0.05
	e.append(turned([a, line, 0], X, [[0.05, 0.15], [0.45, 0.147], [0.485, 0.138], [0.515, 0.12], [0.56, 0.108], [0.63, 0.1], [0.645, 0.09], [0.645, 0.05]], GREY, 32))
	tube = lambda x, y, z, r: [o(x, y + r * math.sin(t), z + r * math.cos(t)) for t in (2 * math.pi * k / 16 for k in range(16))]
	e.append(solid([tube(0.42, 0.0, -0.01, 0.085), tube(0.5, 0.03, -0.02, 0.075), tube(0.6, 0.055, -0.035, 0.05), tube(0.69, 0.064, -0.042, 0.032), tube(0.72, 0.064, -0.043, 0.027), tube(0.915, 0.062, -0.045, 0.027)], GREY, True))
	e += [turned(o(0.91, 0.062, -0.045), X, [[0, 0.03], [0.003, 0.038], [0.052, 0.038], [0.055, 0.031], [0.03, 0.03]], GREY, 20), turned(o(0.93, 0.062, -0.045), X, [[0, 0.029], [0.016, 0.029]], DARK, 16)]
	n = reach - a
	e.append(turned([a, line, 0], X, [[0.6, 0.032], [0.9, 0.029], [n - 0.18, 0.024], [n - 0.178, 0.033], [n - 0.12, 0.033], [n - 0.118, 0.028], [n - 0.1, 0.028], [n - 0.098, 0.033], [n - 0.07, 0.033], [n - 0.068, 0.028], [n - 0.05, 0.028], [n - 0.048, 0.033], [n, 0.031], [n, 0.014], [n - 0.03, 0.013]], DARK, 16))
	return {"fixed": fixed, "train": train, "elevation": e, "trunnion": [a, h, 0], "muzzles": [[reach, line, 0]]}


KINDS = {"mk29": sparrow, "ram": ram, "phalanx": phalanx, "gun": gun}
