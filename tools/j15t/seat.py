# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ejection seat. Its headrest, the block behind it and the cylinder each side under it are measured from outside
# (facts.json cockpit.head, .bottles). Its type is not stated anywhere found; those are the K-36 family's, so the rest is
# guessed from the Su-27's (su27-whole, su27-seat, su27-right) in black: a quilted cushion and back, the pan between two
# plates, the two red firing loops on their yoke, a pad on a stalk each side of the knees, and the harness lying on it.
# Metres: aft of the radome's tip, up, out. numpy only.
import math

import numpy as np

import airframe as shape
from shapes import Maker, across

P = shape.FACTS["cockpit"]
AFT, UP, OUT = np.eye(3)
PAD = np.array([5.215, 0.42]), np.array([5.395, 0.97])      # the back pad's face, its foot and its head
LEAN = (PAD[1] - PAD[0]) / np.linalg.norm(PAD[1] - PAD[0])
BACK, AHEAD, HOME = np.array([*LEAN, 0]), np.array([-LEAN[1], LEAN[0], 0]), np.array([*PAD[0], 0])
YOKE = np.array([4.976, 0.452, 0.0])      # where the firing loops leave their yoke, and the way they are pulled: leaning aft, clear of the stick held right back and to a side wherever the seat stands
PULL = np.array([0.08, 0.997, 0.0]) / math.hypot(0.08, 0.997)
WORN = np.array([4.972, 0.452, 0.0]), np.array([-0.12, 0.99, 0.0]) / math.hypot(0.12, 0.99)      # the same where a pilot sits in it, whose body holds them forward
TRAVEL = 0.05      # how far its motor takes the pan and the back either way, up the back's lean: guessed, as the F-22's and the Su-57's here run, less what the floor under the pan leaves it
LOOP = [(0.000, 0.014), (0.018, 0.020), (0.046, 0.030), (0.066, 0.048), (0.074, 0.070), (0.068, 0.090), (0.050, 0.102), (0.026, 0.100), (0.008, 0.084), (-0.006, 0.060), (-0.012, 0.036)]      # one of them: up the pull, out


def at(high, fore, z=0.0):
	# A place by the seat's own axes: up its back from the pan, ahead of the back's face, out
	return HOME + BACK * high + AHEAD * fore + OUT * z


def ellipse(centre, u, v, count=20, power=2.0):
	t = np.linspace(0, 2 * math.pi, count, endpoint=False)
	c, s = np.cos(t), np.sin(t)
	c, s = np.sign(c) * np.abs(c) ** (2 / power), np.sign(s) * np.abs(s) ** (2 / power)
	return np.asarray(centre, float) + c[:, None] * np.asarray(u, float) + s[:, None] * np.asarray(v, float)


def smooth(points, count):
	# A curve through points, evenly divided
	p = np.asarray(points, float)
	t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	fine = np.linspace(0, t[-1], count)
	slope = np.gradient(p, t, axis=0)
	k = np.clip(np.searchsorted(t, fine, side="right") - 1, 0, len(t) - 2)
	d = (t[k + 1] - t[k])[:, None]
	u = (fine - t[k])[:, None] / d
	return (2 * u**3 - 3 * u**2 + 1) * p[k] + (u**3 - 2 * u**2 + u) * d * slope[k] + (3 * u**2 - 2 * u**3) * p[k + 1] + (u**3 - u**2) * d * slope[k + 1]


def head(part):
	make, q = Maker(part), P["head"]
	half = np.array(q["half"], float)
	line = smooth([[0, *p] for p in half], 15)[:, 1:]
	line[:, 1] = np.maximum(line[:, 1], 0)
	low, crown = half[0][0], half[-1][0]

	def ring(s, wide=1.0, top=None, foot=None, clip=None):
		h = line[:, 0]
		top, foot = crown if top is None else top, low if foot is None else foot
		h = foot + (h - low) * (top - foot) / (crown - low) if clip is None else np.minimum(h, clip)
		one = np.stack([np.full(len(h), s), h, line[:, 1] * wide], 1)
		base = [[s, foot, z] for z in np.linspace(-line[0, 1] * wide, line[0, 1] * wide, 7)[1:-1]]
		return np.vstack([one, (one * [1, 1, -1])[-2::-1], base])

	aft, seam = q["aft"], q["seam"]
	back, _ = q["chamfer"]
	make.rings("seat.head", [ring(aft, 0.98, clip=1.258), ring(aft - 0.008, 1.0, clip=1.266), ring(aft - back + 0.005, 1.0, clip=1.309), ring(aft - back - 0.02, 1.0, clip=1.325), ring(5.62, 1.0, crown), ring(seam, 1.0, crown - 0.01)], "cover", smooth=True)
	front = q["front"]
	profile = [(seam + 0.001, 0.93, crown - 0.006, low + 0.002), (5.46, 0.915, crown - 0.012, low + 0.003), (5.40, 0.86, 1.314, low + 0.006), (5.355, 0.74, 1.297, low + 0.012), (5.325, 0.58, 1.276, low + 0.022), (5.311, 0.42, 1.255, low + 0.034), (front, 0.20, 1.225, low + 0.05)]
	rests = [ring(*r) for r in profile]
	make.rings("seat.rest", rests, "leather", (False, True))
	n = len(line)
	for z in (-0.14, -0.09, -0.032, 0.032, 0.09, 0.14):      # its raised seams, over the crown and down the front
		path = []
		for r in rests:
			h, w = r[:n, 1], r[:n, 2]
			if w.max() > abs(z) + 0.004:
				path.append([r[0][0], np.interp(abs(z), w[::-1], h[::-1]), z])
				foot_ = [r[0][0], h[0], z]
		tip = np.array([path[-1][0] - 0.004, (path[-1][1] + foot_[1]) / 2, z])
		make.tube("seat.piping", smooth([*path, tip, foot_], 24), 0.0026, "cover", 6)
	for z in (-1, 1):
		m = Maker(part, z)
		m.block("seat.latch", [seam - 0.002, 1.20, 0.178], AFT * 0.004, UP * 0.026, OUT * 0.004, "bare", 0.001)
		m.block("seat.plate", [5.63, 1.20, 0.182], AFT * 0.075, UP * 0.070, OUT * 0.004, "black", 0.006)
		bottles(m)


def bottles(make):
	# The cylinder each side under the headrest, splayed aft, banded
	q = P["bottles"]
	a, b, r = np.array(q["fore"]), np.array(q["aft"]), q["radius"]
	long_ = float(np.linalg.norm(b - a))
	profile = [(0, 0.010), (0.004, 0.022), (0.014, 0.030), (0.034, 0.0345), (0.050, 0.0355), (0.054, r), (0.132, r)]
	make.turned("seat.bottle", a, b - a, profile, "black", 28)
	make.turned("seat.bottle", a, b - a, [(0.132, r), (0.132, r + 0.003), (0.146, r + 0.003), (0.146, r)], "strut", 28, (False, False))
	make.turned("seat.bottle", a, b - a, [(0.146, r), (long_ - 0.018, r)], "black", 28, (False, False))
	make.turned("seat.bottle", a, b - a, [(long_ - 0.018, r), (long_ - 0.018, r + 0.003), (long_ - 0.004, r + 0.003), (long_ - 0.003, r - 0.006), (long_, r - 0.008)], "strut", 28, (False, True))
	d = (b - a) / long_
	n = across(d)[0]
	n = n if n[1] > 0 else -n
	make.block("seat.bottle.label", a + d * 0.235 + (OUT * 0.96 + UP * 0.2) / np.linalg.norm([0.96, 0.2]) * (r + 0.0002), d * 0.018, UP * 0.012, OUT * 0.0012, "white", 0.001)
	make.block("seat.bottle.foot", a + d * 0.20 + [0, r * 0.72, -0.012], d * 0.09, UP * 0.020, OUT * 0.03, "black", 0.004)


def frame(part):
	# What the headrest and the seat ride on: the beams up behind, the rail, and the shelf under the headrest
	make = Maker(part)
	for z in (-1, 1):
		m = Maker(part, z)
		m.rings("seat.beam", [[[s + a, h, z_] for a, z_ in ((-0.045, 0.125), (0.045, 0.125), (0.045, 0.175), (-0.045, 0.175))] for s, h in ((5.40, 0.16), (5.50, 0.60), (5.62, 1.112))], "black", smooth=False)
		m.block("seat.rib", [5.60, 1.06, 0.17], AFT * 0.05, UP * 0.05, OUT * 0.03, "black", 0.008)
	make.block("seat.shelf", [5.60, 1.085, 0], AFT * 0.09, UP * 0.02, OUT * 0.17, "black", 0.004)
	make.tube("seat.rail", [[5.40, 0.10, 0.0], [5.52, 0.62, 0.0]], 0.05, "strut", 12)
	side = Maker(part, -1)      # the hoses and leads down its port side
	for a, b, c, finish, r in (((5.60, 1.02, 0.20), (5.57, 0.80, 0.265), (5.50, 0.62, 0.255), "red", 0.007), ((5.62, 1.01, 0.21), (5.62, 0.84, 0.275), (5.56, 0.60, 0.30), "circuit", 0.010), ((5.56, 1.03, 0.19), (5.48, 0.86, 0.25), (5.42, 0.62, 0.25), "bare", 0.004), ((5.66, 0.98, 0.20), (5.70, 0.86, 0.29), (5.62, 0.60, 0.31), "white", 0.013), ((5.52, 1.00, 0.20), (5.46, 0.84, 0.24), (5.47, 0.62, 0.25), "black", 0.008)):
		side.tube("seat.hose", smooth([a, b, c], 12), r, finish, 10)


def quilt(make, name, rows, finish, seams, lift):
	# A cushion through outlines of one count, the first point of each its middle foremost: its body, and a piping laid along it at each share of its face
	make.rings(name, rows, finish)
	grid = np.asarray(rows, float)
	for z in seams:
		line = []
		for ring in grid:
			face = ring[(ring - ring.mean(0)) @ lift > 0]
			face = face[np.argsort(face[:, 2])]
			if abs(z) < face[:, 2].max() - 0.006:
				line.append([np.interp(z, face[:, 2], face[:, k]) for k in (0, 1)] + [z])
		if len(line) > 2:
			make.tube(f"{name}.piping", smooth(np.array(line) + np.asarray(lift) * 0.0003, 3 * len(line)), 0.0021, "black", 6)


def back(part):
	# The quilted back between its side frames, what bears it behind, a pad low on it, and the shoulder pads
	make, seams = Maker(part), (-0.108, -0.054, 0.0, 0.054, 0.108)
	make.block("seat.spine", at(0.28, -0.10), BACK * 0.33, OUT * 0.18, AHEAD * 0.030, "black", 0.01)
	rows = []
	for t, wide, deep in ((-0.012, 0.165, 0.028), (0.0, 0.176, 0.006), (0.03, 0.186, -0.004), (0.14, 0.190, -0.016), (0.26, 0.190, -0.010), (0.38, 0.188, 0.002), (0.48, 0.184, 0.006), (0.55, 0.175, 0.004), (0.585, 0.166, 0.016), (0.60, 0.150, 0.034)):
		rows.append(ellipse(at(t, -deep - 0.035), OUT * wide, AHEAD * 0.035, 44, 5))
	quilt(make, "seat.pad", rows, "cloth", seams, AHEAD)
	make.rings("seat.lumbar", [[at(h, f, z) for h, z in ellipse([0.135, 0, 0], [0.072 * k, 0, 0], [0, 0.128 * k, 0], 36, 5)[:, :2]] for f, k in ((0.008, 1.0), (0.028, 1.0), (0.040, 0.94), (0.046, 0.82))], "leather", (False, True))
	for z in (-1, 1):
		m = Maker(part, z)
		m.rings("seat.frame", [[at(h, f, z_) for h, f in ((-0.02, 0.020), (0.16, 0.040), (0.42, 0.016), (0.56, -0.02), (0.57, -0.07), (-0.02, -0.07))] for z_ in (0.196, 0.204)], "black", smooth=False)
		for h, f in ((0.03, 0.005), (0.16, 0.020), (0.30, 0.012), (0.44, -0.004), (0.10, -0.045), (0.36, -0.045)):
			m.turned("seat.frame.bolt", at(h, f, 0.204), OUT, [(-0.001, 0.0055), (0.0025, 0.0050), (0.0035, 0.003)], "bare", 8, (False, True))


def pan(part):
	# The survival kit's cushion, dished and quilted, in the pan between its plates, and the pads by the knees
	make = Maker(part)
	rows = []
	for s, h, wide, thick in ((5.262, 0.400, 0.176, 0.050), (5.245, 0.418, 0.190, 0.072), (5.20, 0.420, 0.196, 0.080), (5.13, 0.412, 0.198, 0.080), (5.06, 0.416, 0.198, 0.080), (5.01, 0.426, 0.196, 0.078), (4.985, 0.428, 0.192, 0.070), (4.968, 0.420, 0.184, 0.052), (4.962, 0.406, 0.172, 0.028)):
		ring = ellipse([s, h - thick / 2, 0], UP * thick / 2, OUT * wide, 44, 6)
		top = ring[:, 1] > h - thick / 2
		ring[:, 1] -= top * 0.010 * np.clip(1 - ((np.abs(ring[:, 2]) - 0.098) / 0.075) ** 2, 0, 1) * min(max(5.24 - s, 0) / 0.06, 1)      # where the thighs lie
		rows.append(ring)
	quilt(make, "seat.cushion", rows, "cloth", (-0.150, -0.050, 0.050, 0.150), UP)
	make.rings("seat.pan", [[[4.985, 0.385, z], [5.27, 0.375, z], [5.33, 0.20, z], [5.30, 0.16, z], [5.03, 0.16, z], [4.975, 0.24, z]] for z in (-0.196, 0.196)], "black", smooth=False)
	for z in (-1, 1):
		m = Maker(part, z)
		m.rings("seat.side", [[[s, h, z_] for s, h in ((4.955, 0.27), (4.965, 0.425), (4.995, 0.452), (5.18, 0.462), (5.25, 0.52), (5.33, 0.62), (5.45, 0.62), (5.40, 0.20), (5.02, 0.17))] for z_ in (0.204, 0.216)], "black", smooth=False)
		m.rings("seat.side.edge", [[[s, h, z_] for s, h in ((4.995, 0.4525), (5.18, 0.4625), (5.18, 0.468), (4.995, 0.458))] for z_ in (0.200, 0.220)], "black", smooth=False)
		for s, h in ((4.985, 0.40), (5.06, 0.43), (5.15, 0.435), (5.25, 0.47), (5.33, 0.57), (5.05, 0.30), (5.20, 0.30), (5.33, 0.36)):
			m.turned("seat.side.bolt", [s, h, 0.215], OUT, [(0, 0.0055), (0.0025, 0.0050), (0.0035, 0.003)], "bare", 8, (False, True))
		# the pad by the knee, on its stalk
		m.tube("seat.knee.stalk", smooth([[5.03, 0.33, 0.224], [4.985, 0.42, 0.225], [4.955, 0.468, 0.219]], 9), 0.0085, "bare", 12)
		q, run, high = np.array([4.952, 0.478, 0.212]), np.array([-0.93, 0.36, 0.0]), np.array([0.36, 0.93, 0.0])
		m.rings("seat.knee", [ellipse(q + run * t, high * u, OUT * w, 22, 4) for t, u, w in ((-0.046, 0.016, 0.009), (-0.040, 0.026, 0.015), (-0.022, 0.030, 0.0175), (0.022, 0.030, 0.0175), (0.040, 0.026, 0.015), (0.046, 0.016, 0.009))], "cover")
	side = Maker(part, 1)      # the red wheel low on its starboard side
	side.turned("seat.wheel.stem", [5.10, 0.468, 0.219], UP, [(-0.02, 0.005), (0.010, 0.005)], "bare", 10, (False, True))
	side.turned("seat.wheel", [5.10, 0.476, 0.219], UP, [(0, 0.012), (0.002, 0.0165), (0.008, 0.0165), (0.010, 0.013), (0.011, 0.006)], "red", 24)
	port = Maker(part, -1)      # the oxygen hose's coupling and its lead
	port.turned("seat.coupling", [5.13, 0.462, 0.228], [-0.3, 0.95, 0.1], [(-0.05, 0.010), (0, 0.010), (0.002, 0.016), (0.014, 0.016), (0.016, 0.012), (0.024, 0.012)], "bare", 20)
	port.tube("seat.coupling.hose", smooth([[5.145, 0.415, 0.226], [5.20, 0.36, 0.232], [5.30, 0.42, 0.236], [5.42, 0.55, 0.238]], 22), 0.010, "black", 12)


def yoke(part, stand=YOKE, pull=PULL):
	# What the firing loops stand on: a tapered block on the pan's fore edge, its placard, and the bolts through it
	make = Maker(part)
	up, fore = pull, np.array([-pull[1], pull[0], 0.0])
	c = stand - up * 0.030
	rows = [[c + up * u + fore * f + OUT * z for f, z in ((0.013 * d, w), (-0.013 * d, w), (-0.013 * d, -w), (0.013 * d, -w))] for u, w, d in ((-0.060, 0.030, 0.9), (-0.030, 0.034, 1.0), (0.012, 0.046, 1.1), (0.026, 0.052, 1.1), (0.030, 0.050, 0.8))]
	make.rings("seat.yoke", rows, "black", smooth=False)
	make.block("seat.yoke.placard", c - up * 0.012 - fore * 0.0150, up * 0.026, OUT * 0.027, fore * 0.0012, "brown", 0.002)
	for z in (-0.021, 0.021):
		make.turned("seat.yoke.bolt", c - up * 0.046 + OUT * z - fore * 0.013, -fore, [(0, 0.006), (0.004, 0.006), (0.005, 0.004)], "bare", 6, (False, True))


def loops(z, stand=YOKE, pull=PULL):
	# One firing loop's line, metres: up the pull and out from the yoke
	return np.array([stand + pull * u + OUT * w * z for u, w in LOOP])


def handles(part):
	for z in (-1, 1):
		Maker(part, z).tube("seat.handle", smooth(loops(1, *WORN), 33), 0.0075, "red", 10)


def harness(part):
	# The straps as they lie on an empty seat: from under the headrest over the shoulders and down the back, across the cushion to the buckle, and the crotch pair on the yoke
	for z in (-1, 1):
		m = Maker(part, z)

		def strap(name, line, wide, up):
			line = smooth(line, 4 * len(line))
			way = np.gradient(line, axis=0)
			way /= np.linalg.norm(way, axis=1)[:, None]
			across_ = np.cross(way, np.broadcast_to(up, way.shape))
			across_ /= np.linalg.norm(across_, axis=1)[:, None]
			lift = np.cross(across_, way)
			m.rings(name, [[p + a * w + n * t for w, t in ((-wide, 0), (-wide, 0.0028), (wide, 0.0028), (wide, 0))] for p, a, n in zip(line, across_, lift)], "webbing", smooth=False)
			return line, across_, lift
		line, a, n = strap("seat.strap", [at(0.655, -0.030, 0.062), at(0.62, 0.012, 0.066), at(0.55, 0.012, 0.074), at(0.42, 0.010, 0.088), at(0.30, 0.018, 0.100), at(0.235, 0.022, 0.112), at(0.20, 0.048, 0.120), at(0.10, 0.052, 0.124), at(0.045, 0.040, 0.124)], 0.021, AHEAD)
		k = 17
		m.block("seat.buckle", line[k] + n[k] * 0.005, np.cross(n[k], a[k]) * 0.017, a[k] * 0.026, n[k] * 0.0045, "bare", 0.0025)
		m.block("seat.buckle.bar", line[k] + n[k] * 0.010, np.cross(n[k], a[k]) * 0.004, a[k] * 0.020, n[k] * 0.003, "black", 0.0015)
		strap("seat.lap", [[5.235, 0.452, 0.196], [5.20, 0.430, 0.182], [5.14, 0.416, 0.142], [5.085, 0.417, 0.098], [5.045, 0.424, 0.060]], 0.021, UP)
		m.block("seat.lap.tongue", [5.034, 0.4305, 0.050], [-0.016, 0.002, -0.015], np.array([0.7, 0, -0.72]) * 0.0215, UP * 0.003, "strut", 0.0015)
		strap("seat.crotch", [[4.962, 0.440, 0.036], [4.982, 0.4385, 0.052], [5.02, 0.4300, 0.060], [5.075, 0.4185, 0.070]], 0.017, UP)


def build(part, handle=True, empty=True, bucket=None):
	# handle: the firing loops too, as a pilot in the seat holds them. bucket: a part of its own for what the motor moves, guessed: all but the headrest, which the photos place, and what bears it
	head(part)
	frame(part)
	bucket = part if bucket is None else bucket
	back(bucket)
	pan(bucket)
	yoke(bucket, *(WORN if handle else (YOKE, PULL)))
	if handle:
		handles(bucket)
	if empty:
		harness(bucket)
	return part


if __name__ == "__main__":
	from mesh import Part
	print(len(build(Part()).faces), "faces")
