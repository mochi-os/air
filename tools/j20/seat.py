# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ejection seat: the parachute's box behind its headrest, the shoulder and back cushions, the pan with its sides and
# the leg guards, the two tubes it rides up, the shoulder blades, the firing handle, and the straps left on an empty one.
# Its form is read off CCTV-7's film of the maker's works (pit-seat-*), its place off 63106's own (facts.json cockpit).
# Metres: aft of the nose, up, out. numpy only.
import math

import numpy as np

import airframe as shape
from mesh import Part
from shapes import Maker

P = shape.FACTS["cockpit"]
S = P["seat"]
AFT, UP, OUT = np.eye(3)
LEAN = np.array([math.sin(math.radians(S["lean"])), math.cos(math.radians(S["lean"])), 0.0])      # up the back
AHEAD = np.array([-LEAN[1], LEAN[0], 0.0])      # and square to it, forward
HOME = np.array([*S["at"], 0.0])      # where the back's cushion meets the pan's


def at(high, fore, z=0.0):
	# A place by the seat's own axes: up its back from the pan, ahead of the back's face, out
	return HOME + LEAN * high + AHEAD * fore + OUT * z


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
	k = np.clip(np.searchsorted(t, fine, "right") - 1, 0, len(t) - 2)
	d = (t[k + 1] - t[k])[:, None]
	u = (fine - t[k])[:, None] / d
	return (2 * u**3 - 3 * u**2 + 1) * p[k] + (u**3 - 2 * u**2 + u) * d * slope[k] + (3 * u**2 - 2 * u**3) * p[k + 1] + (u**3 - u**2) * d * slope[k + 1]


def head(part):
	make, box = Maker(part), np.array(S["box"], float)
	middle, w = box.mean(0), S["half"]
	near = lambda k: middle + (box - middle) * k
	make.rings("seat.box", [[[a, h, z] for a, h in near(k)] for z, k in ((-w, 0.93), (-w + 0.008, 1.0), (w - 0.008, 1.0), (w, 0.93))], "pit", smooth=False)
	rows = [ellipse([a, (t + f) / 2, 0], UP * (t - f) / 2, OUT * wide, 36, power) for a, t, f, wide, power in S["rest"]]
	make.rings("seat.rest", rows, "leather")
	for z in (-1, 1):      # the seams either side of its middle
		line = []
		for way, order in ((1, rows[1:]), (-1, rows[:0:-1])):
			for ring in order:
				half = ring[(ring[:, 1] - ring[:, 1].mean()) * way > 0]
				half = half[np.argsort(half[:, 2])]
				line.append([ring[0, 0], float(np.interp(0.066 * z, half[:, 2], half[:, 1])) + 0.0005 * way, 0.066 * z])
		make.tube("seat.seam", line, 0.0022, "black", 6)
	bar = np.array([*S["bar"], 0.0])      # the bar on its top, two round lenses in it
	for z in (-0.034, 0.034):
		make.block("seat.bar.foot", bar + [0.004, -0.020, z], AFT * 0.012, UP * 0.016, OUT * 0.007, "black", 0.002)
	make.block("seat.bar", bar, AFT * 0.024, UP * 0.014, OUT * 0.048, "black", 0.005)
	for z in (-0.022, 0.022):
		make.turned("seat.lens", bar + [-0.0235, 0.001, z], -AFT, [(0, 0.0105), (0.0012, 0.0105)], "bare", 16)
	for z in (-1, 1):
		m = Maker(part, z)
		fin = np.array(S["fin"], float)      # the tab that stands up each side of the box
		m.slab("seat.fin", [[[a, h, w + t] for a, h in fin] for t in (-0.001, 0.0035)], "black")
		for a, h in fin.mean(0) + (fin - fin.mean(0)) * 0.72:
			m.turned("seat.fin.rivet", [a, h, w + 0.003], OUT, [(0, 0.0022), (0.0016, 0.0016)], "pit", 6, (False, True))
		for name, finish, out in (("flask", "white", 0.024), ("strut", "black", 0.018)):      # the white flask, and the dark strut ahead of it
			a, b, r = np.array([*S[name]["top"], w + out]), np.array([*S[name]["foot"], w + out]), S[name]["radius"]
			long_ = float(np.linalg.norm(b - a))
			m.turned(f"seat.{name}", a, b - a, [(-0.010, r * 0.62), (-0.010, r * 1.12), (0.014, r * 1.12), (0.016, r), (long_ * 0.62, r), (long_ * 0.625, r * 1.06), (long_ - 0.012, r * 1.06), (long_ - 0.006, r * 0.6), (long_ + 0.012, r * 0.45)], finish, 20)
			for t in (0.42, 0.78) if name == "flask" else (0.12,):
				m.band(f"seat.{name}.band", a + (b - a) * t, b - a, [(-0.005, r * 1.05), (-0.005, r * 1.2), (0.005, r * 1.2), (0.005, r * 1.05)], "black", 20)
			m.block(f"seat.{name}.shoe", (a + b) / 2 - OUT * (out - 0.004), (b - a) * 0.3, np.cross(OUT, (b - a) / long_) * 0.012, OUT * 0.008, "black", 0.003)
		web = np.array(S["web"], float)      # the pocketed bracket that carries the box on the tubes
		m.slab("seat.web", [[[a, h, w + t] for a, h in web] for t in (0.0, 0.012)], "pit")
		middle_ = web.mean(0)
		for i in range(len(web)):
			a, b = web[i], web[(i + 1) % len(web)]
			for p, q, k in ((a, b, 0.0035), (a, middle_, 0.0028)):
				d = np.append(q - p, 0.0) / 2
				m.block("seat.web.rib", [*(p + q) / 2, w + 0.017], d, np.cross(OUT, d / np.linalg.norm(d)) * k, OUT * 0.006, "pit", 0.001)
			m.turned("seat.web.bolt", [*(a + (middle_ - a) * 0.12), w + 0.022], OUT, [(0, 0.0055), (0.003, 0.0055), (0.004, 0.003)], "bare", 8, (False, True))


def back(part):
	make = Maker(part)
	# the shoulder cushion on its plate, and the back's below it with its bolsters and the cushion strapped on it
	rows = []
	for fore, k in ((-0.012, 0.97), (0.012, 1.0), (0.030, 0.985), (0.042, 0.94), (0.047, 0.86)):
		rows.append([at(h, fore, z * (0.200 - 0.022 * (h - 0.42) / 0.16)) for h, z in ellipse([0.50, 0, 0], [0.080 * k, 0, 0], [0, k, 0], 40, 7)[:, :2]])
	make.rings("seat.shoulder", rows, "cloth")
	make.block("seat.plate", at(0.42, -0.022), LEAN * 0.16, OUT * 0.165, AHEAD * 0.006, "pit", 0.004)
	rows = []
	for high, wide, deep, power in ((-0.02, 0.205, 0.075, 5), (0.02, 0.224, 0.085, 6), (0.14, 0.230, 0.090, 7), (0.24, 0.230, 0.086, 7), (0.31, 0.226, 0.076, 7), (0.345, 0.215, 0.060, 6), (0.358, 0.20, 0.035, 5)):
		ring = ellipse(at(high, -0.035), OUT * wide, AHEAD * deep / 2, 44, power)
		z = ring[:, 2]
		front = (ring - at(high, -0.035)) @ AHEAD > 0
		hug = np.clip((np.abs(z) - 0.12) / 0.09, 0, 1)      # its sides come forward round the ribs
		ring += AHEAD * (front * (hug * hug * (3 - 2 * hug) * 0.055 * np.sin(np.clip((high + 0.02) / 0.378, 0, 1) * math.pi)))[:, None]
		rows.append(ring)
	make.rings("seat.back", rows, "cloth")
	rows = []
	for fore, k in ((0.005, 1.0), (0.030, 1.0), (0.046, 0.95), (0.054, 0.84)):      # hollowed along its top and foot
		ring = ellipse([0.165, 0, 0], [0.088 * k, 0, 0], [0, 0.118 * k, 0], 44, 5)
		rows.append([at(h - np.sign(h - 0.165) * 0.016 * max(0.0, 1 - (z / 0.085) ** 2) * min(abs(h - 0.165) / 0.07, 1), fore, z) for h, z in ring[:, :2]])
	make.rings("seat.lumbar", rows, "cloth", (False, True))
	for z in (-0.066, 0.066):
		make.block("seat.lumbar.strap", at(0.262, 0.014, z), LEAN * 0.028, OUT * 0.020, AHEAD * 0.005, "black", 0.002)
	for z in (-1, 1):      # the tubes it rides up, and the blades at the shoulders
		m = Maker(part, z)
		top, foot = np.array([*S["tube"]["top"], S["tube"]["out"]]), np.array([*S["tube"]["foot"], S["tube"]["out"]])
		long_ = float(np.linalg.norm(foot - top))
		m.turned("seat.tube", top, foot - top, [(-0.018, 0.012), (-0.018, 0.018), (0.0, 0.020), (0.0, 0.040), (0.15, 0.040), (0.155, 0.033), (long_ * 0.55, 0.033), (long_ * 0.552, 0.035), (long_, 0.035)], "pit", 24)
		m.block("seat.tube.lug", top + [0.028, 0.012, 0.0], AFT * 0.016, UP * 0.010, OUT * 0.008, "bare", 0.003)
		blade = [at(h, f)[:2] for h, f in ((0.10, -0.20), (0.115, -0.165), (0.16, -0.150), (0.46, -0.118), (0.505, -0.128), (0.525, -0.148), (0.505, -0.168), (0.40, -0.200), (0.16, -0.225), (0.115, -0.220))]
		m.slab("seat.blade", [[[a, h, o] for a, h in blade] for o in (0.244, 0.258)], "pit")
		m.turned("seat.blade.pivot", at(0.135, -0.187, 0.232), OUT, [(0, 0.034), (0.036, 0.034), (0.040, 0.028), (0.040, 0.014), (0.036, 0.012)], "pit", 24, recess="black")


def pan(part, handle=True):
	make = Maker(part)
	# the pan's own cushion, dished, and its fore edge rolled down
	rows = []
	for fore, up, wide, thick in ((-0.03, 0.000, 0.195, 0.040), (0.0, 0.002, 0.205, 0.055), (0.10, 0.000, 0.208, 0.060), (0.25, 0.010, 0.208, 0.062), (0.36, 0.022, 0.206, 0.060), (0.415, 0.016, 0.203, 0.050), (0.435, 0.000, 0.195, 0.028)):
		centre = HOME + [-fore, up - thick / 2 + 0.006, 0]
		ring = ellipse(centre, UP * thick / 2, OUT * wide, 40, 6)
		top = ring[:, 1] > centre[1]
		ring[:, 1] -= top * 0.012 * np.clip(1 - ((np.abs(ring[:, 2]) - 0.095) / 0.075) ** 2, 0, 1) * min(max(fore + 0.02, 0) / 0.08, 1)      # where the thighs lie
		rows.append(ring)
	make.rings("seat.cushion", rows, "cloth")
	low, a, h = S["foot"], *HOME[:2]
	make.rings("seat.pan", [[[a - 0.43, h - 0.045, z], [a + 0.06, h - 0.055, z], [a + 0.13, low + 0.06, z], [a + 0.02, low, z], [a - 0.36, low, z], [a - 0.42, low + 0.10, z]] for z in (-0.200, 0.200)], "pit", smooth=False)
	for z in (-1, 1):
		m = Maker(part, z)
		side = [(0.16, 0.36), (0.205, 0.30), (0.215, 0.05), (0.13, low - h + 0.05), (-0.36, low - h + 0.03), (-0.44, -0.20), (-0.475, -0.05), (-0.50, 0.085), (-0.485, 0.125), (-0.455, 0.135), (-0.425, 0.115), (-0.36, 0.020), (-0.30, -0.012), (-0.05, 0.005), (0.02, 0.045), (0.07, 0.16), (0.10, 0.30), (0.125, 0.355)]
		m.slab("seat.side", [[[a + s, h + t, o] for s, t in side] for o in (0.212, 0.222)], "pit")
		for s, t in ((0.12, 0.30), (0.13, 0.20), (0.14, 0.10), (0.10, 0.02), (0.04, -0.10), (-0.10, -0.16), (-0.14, -0.16), (-0.33, -0.06), (0.16, -0.05), (-0.40, -0.14), (0.0, -0.20)):
			m.turned("seat.side.bolt", [a + s, h + t, 0.221], OUT, [(0, 0.0055), (0.0025, 0.0050), (0.0035, 0.003)], "bare", 8, (False, True))
		m.rings("seat.side.rib", [[[a + s, h - 0.115 + u, 0.221 + o] for u, o in ((-0.004, 0), (-0.004, 0.004), (0.004, 0.004), (0.004, 0))] for s in (-0.30, 0.10)], "pit", smooth=False)
		# the leg guard ahead of it: a padded box with its strap and its white label
		q = np.array([a - 0.44, h - 0.075, 0.170])
		run, rise_ = np.array([-math.cos(0.45), math.sin(0.45), 0.10]), np.array([math.sin(0.45), math.cos(0.45), 0])
		run /= np.linalg.norm(run)
		m.rings("seat.guard", [ellipse(q + run * t, rise_ * u, OUT * w, 20, 6) for t, u, w in ((-0.02, 0.060, 0.026), (0.03, 0.068, 0.031), (0.12, 0.066, 0.031), (0.16, 0.058, 0.027), (0.17, 0.040, 0.018))], "leather")
		m.block("seat.guard.label", q + run * 0.07 + OUT * 0.0325, run * 0.026, rise_ * 0.018, OUT * 0.0006, "label", 0.002)
		m.tube("seat.guard.strap", smooth([q + run * 0.168 + rise_ * 0.03, q + run * 0.17 - rise_ * 0.06, q + run * 0.12 - rise_ * 0.13, q + run * 0.0 - rise_ * 0.13, [a - 0.36, low + 0.07, 0.19]], 18), 0.0045, "webbing", 6)
	side_ = Maker(part, 1)      # the yellow and black pull on its starboard side
	for i in range(6):
		side_.turned("seat.pull", [a - 0.20, h - 0.075 + 0.012 * i, 0.238], UP, [(0, 0.008), (0.012, 0.008)], "yellow" if i % 2 else "black", 12, (i == 0, i == 5))
	side_.turned("seat.pull.head", [a - 0.20, h - 0.003, 0.238], UP, [(0, 0.013), (0.006, 0.014), (0.010, 0.010)], "red", 14)
	side_.block("seat.pull.foot", [a - 0.20, h - 0.085, 0.231], AFT * 0.018, UP * 0.012, OUT * 0.010, "pit", 0.003)
	if handle:
		firing(make)


def firing(make):
	# The firing handle between the thighs: a loop of yellow and black cord on a red block
	a, h = HOME[0] + S["handle"], HOME[1]
	make.block("seat.handle.block", [a, h + 0.024, 0], AFT * 0.014, UP * 0.020, OUT * 0.026, "red", 0.004)
	tilt = np.array([0.36, 0.93, 0]) / math.hypot(0.36, 0.93)
	half = [(0.035, 0.014), (0.065, 0.017), (0.105, 0.026), (0.145, 0.034), (0.180, 0.030), (0.200, 0.014)]
	line = smooth([np.array([a, h, 0]) + tilt * t + OUT * z for t, z in [*half, *[(t, -z) for t, z in half[::-1]]]], 41)
	for i in range(0, 40, 2):
		make.tube("seat.handle", line[i : i + 3], 0.0085, "yellow" if i // 2 % 2 else "black", 10)
	for z in (-0.012, 0.012):
		make.turned("seat.handle.ferrule", [a, h + 0.040, z], tilt, [(0, 0.0075), (0.016, 0.0075)], "bare", 10)


def behind(part):
	# What shows on its back: the round canisters, the thruster up its middle, and the leads down its sides
	make = Maker(part)
	for z in (-0.105, 0.105):
		make.turned("seat.canister", at(0.44, -0.145, z), -AHEAD, [(-0.09, 0.056), (0.030, 0.056), (0.034, 0.060), (0.040, 0.060), (0.046, 0.050)], "pit", 24)
		make.band("seat.canister.band", at(0.44, -0.145, z) - AHEAD * 0.018, -AHEAD, [(-0.006, 0.0565), (-0.006, 0.0585), (0.006, 0.0585), (0.006, 0.0565)], "bare", 24)
	make.tube("seat.thruster", [at(0.12, -0.20), at(0.52, -0.20)], 0.016, "bare", 14)
	make.block("seat.thruster.yoke", at(0.42, -0.20), OUT * 0.046, LEAN * 0.010, AHEAD * 0.012, "bare", 0.003)
	make.block("seat.spine", at(0.16, -0.115), LEAN * 0.42, OUT * 0.150, AHEAD * 0.045, "pit", 0.01)
	for z, finish in ((1, "black"), (-1, "black")):
		m = Maker(part, z)
		m.tube("seat.lead", smooth([at(0.60, -0.10, 0.135), at(0.52, -0.07, 0.205), at(0.40, -0.09, 0.228), at(0.33, -0.13, 0.222)], 16), 0.008, finish, 10)
		m.turned("seat.lead.plug", at(0.33, -0.13, 0.222), at(0.20, -0.17, 0.22) - at(0.33, -0.13, 0.222), [(-0.005, 0.010), (0.022, 0.011), (0.024, 0.009), (0.040, 0.009)], "red" if z > 0 else "bare", 12)


def straps(part):
	# The harness as it lies on an empty seat: over the headrest's foot and down each side to its buckles
	for z in (-1, 1):
		m = Maker(part, z)
		line = smooth([at(0.60, -0.02, 0.078), at(0.575, 0.045, 0.085), at(0.50, 0.062, 0.095), at(0.38, 0.045, 0.105), at(0.26, 0.052, 0.120)], 14)
		m.rings("seat.strap", [[p + OUT * o + AHEAD * t for o, t in ((-0.021, 0), (-0.021, 0.003), (0.021, 0.003), (0.021, 0))] for p in line], "webbing", smooth=False)
		m.block("seat.buckle", at(0.545, 0.070, 0.090), LEAN * 0.026, OUT * 0.026, AHEAD * 0.007, "pit", 0.004)
		m.turned("seat.buckle.roller", at(0.505, 0.076, 0.068), OUT, [(0, 0.008), (0.044, 0.008)], "bare", 12)


def build(part, handle=True, empty=True):
	head(part)
	back(part)
	pan(part, handle)
	behind(part)
	if empty:
		straps(part)
	return part


if __name__ == "__main__":
	print(len(build(Part()).faces), "faces")
