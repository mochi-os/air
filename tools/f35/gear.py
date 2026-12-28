# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35A's landing gear: its members as solids where they stand on the ground, and the rig that folds them. Places are
# facts.json `gear`. The port main leg is built and mirrored. {node: [(triangles, finish), ...]} in the measured pose, with a
# solids.Rig whose drives are 0 with the gear stowed and the legs at full length. numpy only.
import sys

import numpy as np

import airframe
from solids import Rig, across, angle, bar, beam, box, closed, hose, mirrored, plate, quads, real, rings, round_, tube, turning, unit

F = airframe.FACTS["gear"]
M, N = F["main"], F["nose"]
OUT, UP, AFT = np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), np.array([1.0, 0, 0])
INCH = 0.0254
OPEN, SHUT = 0.14, 0.88        # the main leg swings between these shares of its drive: its doors clear first, and the front one shuts after

DOWN = unit([-M["lean"], 0, -1])        # along the main leg, toward the wheel
BACK = np.array([-DOWN[2], 0, DOWN[0]]) * 1.0        # square to it, aft


def at(z, out=0.0, back=0.0):
	# A place on the main leg's line at a height, or off it
	return np.array([M["foot"][0] + M["lean"] * (z - M["foot"][2]), M["foot"][1], z]) + OUT * out + BACK * back


def eased(v):
	v = np.clip(v, 0, 1)
	return v * v * (3 - 2 * v)


def smooth(values, steps):
	return lambda v: float(np.interp(v, steps, values))


# ---- wheels ----

def tyre(middle, axle, radius, width, rim, grooves, n=64):
	# A tyre's skin about its axle, its tread grooved
	x, r = width / 2, radius
	half = [(rim + 0.1, x * 0.80), (rim + 0.7, x * 0.93), ((r + rim) / 2 - 0.4, x), (r - (r - rim) * 0.27, x * 0.965), (r - (r - rim) * 0.11, x * 0.86), (r - 0.10, x * 0.70)]
	line = [(a, -w) for a, w in half]
	for g in grooves:
		line += [(r, g - 0.21), (r - 0.36, g - 0.15), (r - 0.36, g + 0.15), (r, g + 0.21)]
	line += [(a, w) for a, w in half[::-1]]
	line += [(rim + 0.1, 0.0)]
	return turned(middle, axle, [(w, a) for a, w in line], n)


def turned(middle, axle, line, n=64):
	# A closed outline [(along the axle, out from it), ...] swept round the axle: a ring's solid
	a, b = across(axle)
	d, o = unit(axle), np.asarray(middle, float)
	turn = np.linspace(0, 2 * np.pi, n, endpoint=False)
	edge = np.cos(turn)[:, None] * a + np.sin(turn)[:, None] * b
	rows = np.array([[o + d * w + e * r for w, r in line] for e in edge])
	m, k = np.roll(rows, -1, 0), np.roll(np.arange(len(line)), -1)
	return closed(real(quads(rows, m, m[:, k], rows[:, k])))


def holed(middle, axle, inner, outer, along, count, hole, size, deep, n=20):
	# A wheel's web face with a ring of round holes, their walls and a dark floor: (face and walls, floors); `along` where the face lies at (inner, outer)
	a, b = across(axle)
	d, o = unit(axle), np.asarray(middle, float)
	spot = lambda r, t, w: o + d * w + (np.cos(t) * a + np.sin(t) * b) * r
	level = lambda r: np.interp(r, [inner, outer], along)
	faces, floors, half = [], [], np.pi / count
	turn = np.linspace(-np.pi, np.pi, n, endpoint=False)
	for k in range(count):
		mid = 2 * np.pi * k / count
		ring, rim = [], []
		for t in turn:
			x, y = np.cos(t), np.sin(t)        # out from the axle, round it
			ring.append((hole + size * x, mid + size * y / hole))
			reach = min((outer - hole) / x if x > 1e-9 else np.inf, (inner - hole) / x if x < -1e-9 else np.inf, half * hole / abs(y) if abs(y) > 1e-9 else np.inf)
			rim.append((hole + reach * x, mid + np.clip(reach * y / hole, -half, half)))
		# the sector's own corners lie between two rays: draw the nearest one out to each
		for r in (inner, outer):
			for s in (-1, 1):
				j = min(range(n), key=lambda i: (rim[i][0] - r) ** 2 + ((rim[i][1] - mid - s * half) * hole) ** 2)
				rim[j] = (r, mid + s * half)
		near = np.array([spot(r, t, level(r)) for r, t in ring])
		far = np.array([spot(r, t, level(r)) for r, t in rim])
		back = near - d * deep
		m = np.roll(np.arange(n), -1)
		faces += [quads(near, far, far[m], near[m]), quads(back, near, near[m], back[m])]
		floors.append(np.stack([np.broadcast_to(back.mean(0), back.shape), back, back[m]], 1))
	f, g = real(np.concatenate(faces)), real(np.concatenate(floors))
	turn_ = lambda t: t if (np.cross(t[0, 1] - t[0, 0], t[0, 2] - t[0, 0]) @ d) > 0 else t[:, ::-1]
	return turn_(f), turn_(g)


def main_wheel():
	c, r = np.array(M["hub"], float), M["tyre"]["rim"]
	skin = tyre(c, OUT, M["tyre"]["radius"], M["tyre"]["width"], r, (-3.1, -1.05, 1.05, 3.1))
	barrel = turned(c, OUT, [(4.75, r + 0.05), (4.95, r - 0.15), (4.8, r - 0.55), (4.1, r - 0.85), (3.45, 8.7), (2.6, 8.55), (-4.1, 8.75), (-4.8, r - 0.55), (-4.95, r - 0.15), (-4.75, r + 0.05), (-3.9, r + 0.25), (3.9, r + 0.25)])
	web, floors = holed(c, OUT, 3.75, 8.7, (4.0, 3.45), 9, 6.75, 1.15, 1.5)
	disc = turned(c, OUT, [(2.0, 8.6), (2.0, 1.0), (1.2, 1.0), (1.2, 8.6)], 48)
	cap = round_(c + OUT * 3.6, OUT, [(0, 3.85), (0.55, 3.85), (0.8, 3.65), (0.92, 2.4), (1.1, 2.1), (1.2, 0.0)], 36)
	spokes = [bar(c + OUT * 4.62, c + OUT * 4.62 + (np.cos(t) * AFT + np.sin(t) * UP) * 3.15, np.cross(OUT, np.cos(t) * AFT + np.sin(t) * UP), 0.5, 0.34, 0.75) for t in np.radians([80, 200, 320])]
	bolts = [tube(c + OUT * 3.3 + p, c + OUT * 3.95 + p, 0.22, n=8) for t in np.radians(np.arange(20, 380, 40)) for p in [(np.cos(t) * AFT + np.sin(t) * UP) * 8.05]]
	return [(skin, "rubber"), (np.concatenate([barrel, web, disc, cap, *spokes]), "white"), (np.concatenate(bolts), "steel"), (floors, "dark")]


def nose_wheel():
	c, r = np.array(N["hub"], float), N["tyre"]["rim"]
	side = -OUT        # its open face looks to starboard: the fork stands to port
	skin = tyre(c, OUT, N["tyre"]["radius"], N["tyre"]["width"], r, (-1.95, -0.65, 0.65, 1.95), 56)
	face = lambda d: round_(c, d, [(0, 1.0), (1.2, 1.3), (1.5, 3.2), (2.0, 4.6), (2.75, 5.45), (3.05, 5.7), (3.1, 6.05), (2.9, r + 0.12), (2.0, r + 0.12), (0, r + 0.12)], 48)
	hub = round_(c + side * 1.2, side, [(0, 1.55), (1.0, 1.5), (1.15, 1.35), (1.2, 0.0)], 24)
	nut = [round_(c + side * 2.3, side, [(0, 1.0), (0.75, 1.0), (0.85, 0.9), (0.85, 0.55), (0.35, 0.5), (0.35, 0.0)], 6)]
	vents = [round_(c + side * 1.62 + p, side, [(0, 0.34), (0.32, 0.34), (0.32, 0)], 10) for t in np.radians([35, 215]) for p in [(np.cos(t) * AFT + np.sin(t) * UP) * 3.9]]
	return [(skin, "rubber"), (np.concatenate([face(OUT), face(side), hub]), "white"), (np.concatenate(nut), "steel"), (np.concatenate(vents), "dark")]


# ---- linkages ----

def folded(top, knee, ends, axis):
	# Two members pinned at a fixed top and a knee, the lower one's far end led along places: the turns of the upper about the
	# axis, the lower's about it at the knee, and the lower's lean across it, each from the pose the first of `ends` gives
	h, a, k = unit(axis), np.asarray(top, float), np.asarray(knee, float)
	flat = lambda v: v - (v @ h) * h
	first, long = flat(k - a), np.linalg.norm(ends[0] - k)
	side = np.sign(np.cross(flat(ends[0] - a), first) @ h) or 1.0
	turns, seconds, leans = [], [], []
	for q in ends:
		rise = (q - k) @ h
		if abs(rise) > long:
			raise ValueError("a brace's lower member cannot lean so far")
		p1, p2, d = np.linalg.norm(first), np.sqrt(long**2 - rise**2), flat(q - a)
		far = np.linalg.norm(d)
		c = (p1**2 + far**2 - p2**2) / (2 * p1 * far)
		if abs(c) > 1:
			raise ValueError(f"a brace cannot reach: {p1:.1f} and {p2:.1f} across {far:.1f}")
		u = turning(h, side * np.arccos(c)) @ (d / far)
		turns.append(angle(first, u, h))
		at_ = a + turning(h, turns[-1]) @ (k - a)
		seconds.append(angle(flat(ends[0] - k), flat(q - at_), h) - turns[-1])
		leans.append(np.arctan2((q - at_) @ h, np.linalg.norm(flat(q - at_))) - np.arctan2((ends[0] - k) @ h, np.linalg.norm(flat(ends[0] - k))))
	return np.unwrap(turns), np.unwrap(seconds), np.array(leans)


def aimed(foot, ends, axis):
	# A rod from a fixed foot led at places: its turn about the axis, its lean across it, its growth, from the first
	h, a = unit(axis), np.asarray(foot, float)
	flat = lambda v: v - (v @ h) * h
	lift = lambda v: np.arctan2(v @ h, np.linalg.norm(flat(v)))
	v = [np.asarray(q, float) - a for q in ends]
	return np.unwrap([angle(flat(v[0]), flat(w), h) for w in v]), np.array([lift(w) - lift(v[0]) for w in v]), np.array([np.linalg.norm(w) - np.linalg.norm(v[0]) for w in v])


# ---- the main leg ----

TRUNNION = at(M["layout"]["trunnion"]) if np.isscalar(M["layout"]["trunnion"]) else np.array(M["layout"]["trunnion"], float)        # on the leg's line, or off it


def swing():
	# The one turn about the trunnion that lays the main leg forward beside the duct, the wheel nearly flat: (axis, angle) from the ground pose
	w = M["layout"]
	hub, end = np.array(M["hub"], float), at(M["hub"][2])
	long = np.linalg.norm(end + DOWN * w["extension"] - TRUNNION)
	y, z = w["stowed"]["end"]
	to = np.array([TRUNNION[0] - np.sqrt(long**2 - (y - TRUNNION[1]) ** 2 - (z - TRUNNION[2]) ** 2), y, z])
	d1 = unit(to - TRUNNION)
	turn = np.radians(w["stowed"]["turn"])
	a1 = np.array([0, np.cos(turn), -np.sin(turn)])
	a1 = unit(a1 - (a1 @ d1) * d1)
	d0 = DOWN if np.isscalar(w["trunnion"]) else unit(end + DOWN * w["extension"] - TRUNNION)
	a0 = unit(OUT - (OUT @ d0) * d0)
	frame = lambda d, a: np.stack([d, a, np.cross(d, a)], 1)
	r = frame(d1, a1) @ frame(d0, a0).T
	theta = np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1))
	axis = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]]) / (2 * np.sin(theta))
	return unit(axis), theta


def brace_hinge():
	# The way the brace's hinges lie: out, or `hinge`, square to its upper member
	u, h = unit(np.array(M["knee"], float) - M["pin"]), unit(np.array(M["hinge"], float)) if "hinge" in M else OUT
	return h - (h @ u) * u


def main_rig(rig):
	axis, theta = swing()
	share = lambda v: 1 - eased((v - OPEN) / (SHUT - OPEN))        # of the way to stowed
	p, ext = "gear_left_", M["layout"]["extension"]
	steps = np.unique(np.concatenate([[0, 1], np.linspace(OPEN, SHUT, 41)]))
	rig.add(p + "strut", TRUNNION, axis, "gear.main", lambda v: theta * share(v), steps=steps)
	rig.add(p + "oleo", at(M["foot"][2]), -DOWN, "oleo.left", lambda v: v / INCH - ext, p + "strut", "slide", steps=(0, 1))
	rig.add(p + "wheel", M["hub"], OUT, "wheel.left", lambda v: v, p + "oleo", steps=(-np.pi, np.pi))
	# the torque links: the upper on the leg, the lower led by the sliding foot
	upper, lower, apex = LINKS
	travel = np.linspace(0, (ext + 4) * INCH, 27)
	order = np.concatenate([[ext * INCH], travel])
	one, two, _ = folded(upper, apex, [lower - DOWN * (v / INCH - ext) for v in order], OUT)
	rig.add(p + "link_upper", upper, OUT, "oleo.left", smooth(one[1:], travel), p + "strut", steps=travel)
	rig.add(p + "link", apex, OUT, "oleo.left", smooth(two[1:], travel), p + "link_upper", steps=travel)
	# the brace, which folds as the leg swings, and the rod that swings it
	led = lambda place: [(rig.matrix(p + "strut", {"gear.main": v}) @ np.r_[place, 1])[:3] for v in np.concatenate([[1.0], steps])]
	hinge = brace_hinge()
	one, two, lean = folded(M["pin"], M["knee"], led(M["clevis"]), hinge)
	rig.add(p + "brace_upper", M["pin"], hinge, "gear.main", smooth(one[1:], steps), steps=steps)
	rig.add(p + "brace_joint", M["knee"], hinge, "gear.main", smooth(two[1:], steps), p + "brace_upper", steps=steps)
	reach = np.array(M["clevis"], float) - M["knee"]
	rig.add(p + "brace", M["knee"], np.cross(reach - (reach @ unit(hinge)) * unit(hinge), unit(hinge)), "gear.main", smooth(lean[1:], steps), p + "brace_joint", steps=steps)
	ram(rig, p, M["layout"]["anchor"], M["boss"], OUT, "gear.main", led(M["boss"]), steps, None)


def ram(rig, p, foot, eye, axis, drive, ends, steps, parent):
	turn, lean, grown = aimed(foot, ends, axis)
	v = np.asarray(eye, float) - foot
	h = unit(axis)
	rig.add(p + "ram_joint", foot, h, drive, smooth(turn[1:], steps), parent, steps=steps)
	rig.add(p + "ram", foot, np.cross(v - (v @ h) * h, h), drive, smooth(lean[1:], steps), p + "ram_joint", steps=steps)
	rig.add(p + "ram_rod", eye, v, drive, smooth(grown[1:], steps), p + "ram", "slide", steps=steps)


LINKS = [np.array(p, float) for p in M["links"]] if "links" in M else [at(-55.2, back=4.0), at(-64.4, back=3.6), at(-62.2, back=13.4)]
NAVAL = "bar" in N        # the C's: naval.py


def main_leg():
	out = {}
	S, A = (lambda z: np.linalg.norm(at(z) - at(-2))), at(-2)
	axis, _ = swing()
	horn = [(396.5, -26.5), (391.5, -27.2), (387.6, -29.0), (386.9, -31.4), (388.4, -33.6), (388.8, -36.2), (388.6, -39.6), (390.0, -41.3), (394.0, -42.4), (396.6, -40.0), (398.2, -33.0)]
	flat = lambda y: plate([0, y, 0], AFT, UP, horn, 1.0, bevel=0.15)
	cylinder = round_(A, DOWN, [(S(-2) - 1.5, 2.2), (S(-5), 2.9), (S(-8), 2.75), (S(-26), 2.7), (S(-28), 3.05), (S(-34.6), 3.05), (S(-35), 3.45), (S(-41.5), 3.45), (S(-42), 3.25), (S(-43.9), 3.25), (S(-44.0), 3.42), (S(-44.9), 3.42), (S(-45.0), 3.18), (S(-46.6), 3.18), (S(-46.7), 3.4), (S(-47.5), 3.4), (S(-47.6), 3.15), (S(-54.9), 3.15), (S(-55.0), 3.32), (S(-56.0), 3.32), (S(-56.1), 3.1), (S(-56.1), 2.45)], 32)
	bands = [round_(at(z), DOWN, [(-0.18, 3.3), (-0.16, 3.52), (0.16, 3.52), (0.18, 3.3)], 32) for z in (-44.45, -47.1)]
	white = [cylinder, tube(TRUNNION - axis * 7.5, TRUNNION + axis * 7.5, 1.9, bevel=0.2), tube(TRUNNION - axis * 5.2, TRUNNION + axis * 5.2, 2.5, bevel=0.3), beam(TRUNNION - axis * 5.0, at(-16), OUT, [(0, 2.4, 2.4), (1, 1.6, 2.0)]), beam(TRUNNION + axis * 5.0, at(-16), OUT, [(0, 2.4, 2.4), (1, 1.6, 2.0)]),
		flat(M["foot"][1] - 1.9), flat(M["foot"][1] + 2.6), tube(at(-39) - OUT * 3.1, at(-39) + OUT * 3.3, 2.0, bevel=0.2)]
	upper = LINKS[0]
	white += [beam(at(-55.2, y, 2.2), upper + OUT * y, OUT, [(0, 0.75, 2.6), (1.12, 0.75, 1.5)]) for y in (-1.35, 1.35)]
	steel = bands + [tube(np.array(M["clevis"]) - OUT * 3.4, np.array(M["clevis"]) + OUT * 3.0, 0.6, bevel=0.1), tube(upper - OUT * 2.1, upper + OUT * 2.1, 0.5, bevel=0.1)]
	b = np.array(M["boss"], float)
	steel += [round_(b - AFT * 1.9, AFT, [(0, 1.0), (0.1, 1.15), (1.0, 1.15), (1.0, 0.7), (3.4, 0.7)], 20)]
	white += [turned(b, AFT, [(-1.4, 1.1), (-1.4, 1.65), (-1.2, 1.85), (1.4, 1.85), (1.4, 1.1)], 28)]
	# pipes down the inboard side, clamped at the bands, the brake's from the lower band out to the wheel
	black = [hose([at(-22, -4.2), at(-28, -4.9), at(-33.5, -4.9), at(-35.6, -6.0), at(-40.6, -6.3), at(-43.2, -5.1), at(-46, -4.6), at(-48.8, -3.2)], 0.3), hose([at(-43, 3.4, -1.0), at(-47, 3.75, -1.0), at(-52, 3.7, -0.8), at(-55.6, 3.9, 0.2)], 0.2), hose([at(-24, -3.6, 1.5), at(-30, -4.0, 1.6), at(-37, -4.0, 1.7), at(-46, -3.8, 1.5)], 0.22)]
	fittings = [tube(at(-46.4, -5.3), at(-43.6, -5.3), 0.55), box(at(-44.6, -4.2), OUT, DOWN, (1.8, 0.7, 0.8), 0.1), tube(at(-54.6, 2.9, -1.0), at(-52.9, 4.6, -1.2), 0.75, bevel=0.12), box(at(-30.5, -3.0, 0.6), OUT, DOWN, (1.6, 3.6, 1.2), 0.15)]
	out["strut"] = [(np.concatenate(white), "white"), (np.concatenate(steel + fittings), "steel"), (np.concatenate(black), "hose"), (tube(at(-20.5), at(-27.5), 2.78, n=32), "dark")]
	low = LINKS[1]
	foot = round_(at(-59.3), DOWN, [(0, 2.2), (0, 2.6), (0.3, 2.75), (6.7, 2.75), (7.2, 2.55), (7.45, 2.2), (7.45, 0)], 32)
	hub = np.array(M["hub"], float)
	arm = beam(at(-63.3, 1.0), hub - OUT * 6.4, UP, [(0, 6.4, 4.8), (0.35, 5.4, 4.6), (0.75, 4.3, 4.3), (1, 4.2, 4.2)], 1.1)
	axle = tube(hub - OUT * 6.6, hub + OUT * 3.4, 1.5)
	ears = [beam(at(-64.4, y, 1.8), low + OUT * y, OUT, [(0, 0.75, 2.4), (1.15, 0.75, 1.5)]) for y in (-1.35, 1.35)]
	eye = turned(at(-65.0, -4.1), UP, [(-0.22, 0.75), (-0.22, 1.2), (0.22, 1.2), (0.22, 0.75)], 20)
	ring = turned(at(-67.9), AFT, [(-0.2, 0.55), (-0.2, 0.95), (0.2, 0.95), (0.2, 0.55)], 20)
	bolts = [tube(at(-66.5) + q, at(-67.2) + q, 0.28, n=8) for t in np.radians(np.arange(0, 360, 60)) for q in [2.05 * (np.cos(t) * OUT + np.sin(t) * BACK)]]
	stack = [turned(hub, OUT, [(-4.4, 2.2), (-4.4, 8.0), (-3.6, 8.0), (-3.6, 2.2)], 40), *[turned(hub, OUT, [(w, 4.4), (w, 7.6), (w + 0.45, 7.6), (w + 0.45, 4.4)], 40) for w in (-3.3, -2.6, -1.9, -1.2, -0.5, 0.2)]]
	pots = [round_(hub - OUT * 4.3 + q, -OUT, [(0, 1.15), (1.15, 1.15), (1.35, 0.95), (1.35, 0)], 14) for t in np.radians(np.arange(15, 375, 60)) for q in [6.1 * (np.cos(t) * AFT + np.sin(t) * UP)]]
	out["oleo"] = [(tube(at(-32), at(-59.8), 2.35, n=32), "chrome"), (np.concatenate([foot, arm, axle, *ears, *pots]), "white"), (np.concatenate(stack), "steel"), (np.concatenate([eye, ring, *bolts, tube(low - OUT * 2.1, low + OUT * 2.1, 0.5, bevel=0.1)]), "steel"), (hose([at(-57.5, 4.1, 0.4), at(-60.5, 3.7, 0.6), at(-62.5, 4.8, 1.8), hub - OUT * 5.2 + UP * 4.6], 0.2), "hose")]
	out["wheel"] = main_wheel()
	apex = LINKS[2]
	link = lambda a, b, w0, w1, gap: [beam(a + OUT * gap * s * w0, b + OUT * s * w1, OUT, [(-0.07, 0.6, 1.3), (0, 0.65, 1.7), (0.5, 0.6, 1.35), (1, 0.65, 1.25), (1.06, 0.6, 0.9)]) for s in (-1, 1)] + [beam(a + (b - a) * 0.18, a + (b - a) * 0.5, OUT, [(0, 1.9, 0.5), (1, 1.6, 0.45)])]
	out["link_upper"] = [(np.concatenate(link(upper, apex, 0.55, 0.62, 1.0)), "white"), (tube(apex - OUT * 1.2, apex + OUT * 1.2, 0.42, bevel=0.08), "steel"), (hose([upper + OUT * 1.4 - DOWN, upper + (apex - upper) * 0.5 + OUT * 1.4 + BACK * 1.2, apex + OUT * 1.2 + BACK * 1.6, apex + OUT * 1.0 + BACK * 1.2 + DOWN * 2.4], 0.24), "hose")]
	out["link"] = [(np.concatenate(link(apex, low, 0.62, 0.55, 1.0)), "white")]
	k, c, q = (np.array(M[n], float) for n in ("knee", "clevis", "pin"))
	side = unit(OUT)
	u = unit(k - c)
	fork = c + (k - c) * 0.62
	out["brace"] = [(np.concatenate([beam(c, fork, side, [(-0.09, 2.2, 1.6), (0, 2.6, 2.4), (0.25, 2.5, 2.2), (0.7, 3.0, 2.4), (1.0, 4.4, 2.5), (1.12, 4.8, 2.2)]), *[beam(fork + side * s * 1.75, k + side * s * 2.55, side, [(-0.1, 1.4, 2.4), (0.5, 1.5, 2.8), (1.0, 1.6, 3.0), (1.16, 1.5, 2.2)]) for s in (-1, 1)]]), "white"), (tube(k - side * 3.9, k + side * 3.9, 0.75, bevel=0.12), "steel")]
	top = q + (k - q)
	out["brace_upper"] = [(np.concatenate([*[beam(q + side * s * 1.9, k + side * s * 1.15, side, [(-0.1, 1.0, 1.8), (0, 1.1, 2.4), (0.6, 1.1, 2.2), (1, 1.1, 2.4), (1.1, 1.0, 1.8)]) for s in (-1, 1)], beam(q + (k - q) * 0.3, q + (k - q) * 0.52, side, [(0, 3.4, 1.0), (1, 3.0, 1.0)]), tube(q - side * 3.6, q + side * 3.6, 0.95, bevel=0.15)]), "white"), (np.concatenate([tube(q - side * 4.4, q + side * 4.4, 0.5), tube(top - side * 0.55, top + side * 0.55, 1.2, bevel=0.15)]), "steel")]
	out.update(rams(M["layout"]["anchor"], M["boss"], *M["layout"]["ram"]))
	return out


def rams(foot, eye, thick, thin, reach, shortest):
	# A hydraulic ram from its foot to an eye: the cylinder, `reach` long past its foot, and the rod drawn out of it, long enough to be held at full
	# stretch and short enough to clear the foot at its shortest
	a, b = np.asarray(foot, float), np.asarray(eye, float)
	u, long = unit(b - a), np.linalg.norm(b - a)
	end = reach
	body = round_(a, u, [(-0.6, 0.6), (-0.4, thick * 0.75), (1.5, thick * 0.75), (1.8, thick), (end - 1.0, thick), (end - 0.9, thick * 1.12), (end, thick * 1.12), (end + 0.05, thin)], 20)
	return {"ram": [(body, "white"), (tube(a - OUT * 1.6, a + OUT * 1.6, 0.6), "steel")], "ram_rod": [(tube(a + u * (long - shortest + 0.4), b - u * 1.2, thin, n=20), "chrome"), (round_(b - u * 2.2, u, [(0, thin), (0.3, thin * 1.35), (1.4, thin * 1.35), (2.2, thin * 1.1)], 16), "steel")]}


# ---- the nose leg ----

def nose_rig(rig):
	w, line = N["layout"], N["line"]
	top = np.array([line, 0, w["trunnion"]], float)
	theta = np.radians(w["swing"])
	steps = np.linspace(0, 1, 41)
	# forward and up: the foot, under the trunnion, goes toward smaller stations
	sign = 1.0 if (turning(OUT, 0.1) @ np.array([0, 0, -1.0]))[0] < 0 else -1.0
	p, ext = "gear_nose_", N["extension"]
	rig.add(p + "strut", top, OUT, "gear.nose", lambda v: sign * theta * (1 - eased(v)), steps=steps)
	rig.add(p + "steering", [line, 0, -46], UP, "steering", lambda v: v, p + "strut", steps=(-np.pi, np.pi))
	rig.add(p + "oleo", [line, 0, -55], UP, "oleo.nose", lambda v: v / INCH - ext, p + "steering", "slide", steps=(0, 1))
	rig.add(p + "wheel", N["hub"], OUT, "wheel.nose", lambda v: v, p + "oleo", steps=(-np.pi, np.pi))
	upper, lower, apex = nose_links()
	travel = np.linspace(0, (ext + 4) * INCH, 33)
	one, two, _ = folded(upper, apex, [lower + UP * (v / INCH - ext) for v in np.concatenate([[ext * INCH], travel])], OUT)
	rig.add(p + "link_upper", upper, OUT, "oleo.nose", smooth(one[1:], travel), p + "steering", steps=travel)
	rig.add(p + "link", apex, OUT, "oleo.nose", smooth(two[1:], travel), p + "link_upper", steps=travel)
	ends = [(rig.matrix(p + "strut", {"gear.nose": v}) @ np.r_[N["lug"], 1])[:3] for v in np.concatenate([[1.0], steps])]
	ram(rig, p, w["anchor"], N["lug"], OUT, "gear.nose", ends, steps, None)


def nose_links():
	line = N["line"]
	return np.array([line + 4.1, 0, -46.6]), np.array([line + 4.0, 0, -54.9]), np.array([N["apex"][0], 0, N["apex"][2]])


def nose_leg():
	s, out = N["line"], {}
	on = lambda z, y=0.0, back=0.0: np.array([s + back, y, z], float)
	low = -UP
	body = round_(on(-20), low, [(-2.4, 1.9), (0, 2.9), (3, 3.1), (17.5, 3.1), (18.2, 3.35), (22.0, 3.35), (22.1, 2.9), (22.3, 2.9)], 32)
	block = beam(on(-24, 1.9), on(-41.4, 1.7), OUT, [(0, 5.2, 4.4), (0.35, 6.6, 5.2), (0.8, 7.2, 5.6), (1, 6.4, 5.0)], 0.7)
	flange = round_(on(-42.3), low, [(0, 3.3), (0.1, 3.9), (1.75, 3.9), (1.85, 3.5)], 36)
	shelf = box(on(-43.2, 3.2), OUT, AFT, (6.4, 5.0, 1.6), 0.25)
	trunnion = [tube(on(-20, -9.6), on(-20, 9.6), 1.5, bevel=0.2), tube(on(-20, -4.6), on(-20, 4.6), 2.6, bevel=0.3), *[beam(on(-20, 8.0 * k), on(-31, 2.0 * k), AFT, [(0, 2.2, 2.0), (1, 1.8, 1.8)]) for k in (-1, 1)]]
	lug = np.array(N["lug"], float)
	arm = [beam(on(-36.5, -1.5, -1.5), lug + [0, 0.9 * k, 0], OUT, [(0, 1.4, 3.4), (0.7, 0.8, 2.6), (1.12, 0.7, 1.8)]) for k in (-1, 1)]
	lamp = np.array(N["lamp"], float)
	face, right = unit([-1.0, 0, -0.06]), OUT
	up = np.cross(right, face)
	up = up if up[2] > 0 else -up
	mount = plate(lamp - face * 0.2, right, up, [(-2.75, -2.75), (2.75, -2.75), (2.75, 2.75), (-2.75, 2.75)], 0.3, bevel=0.08)
	bezel = turned(lamp, face, [(-0.1, 2.15), (0.45, 2.15), (0.6, 2.3), (0.45, 2.5), (-0.1, 2.5)], 36)
	dish = round_(lamp - face * 1.6, face, [(-0.1, 0.0), (-0.1, 1.2), (0.6, 2.0), (1.55, 2.2), (1.7, 2.2), (0.75, 1.9), (0.1, 0.9), (0.05, 0.0)], 30)
	stay = [beam(lamp - face * 1.4 + up * k * 1.6, on(lamp[2] + 1.6 * k, lamp[1] * 0.8, -2.4), OUT, [(0, 1.8, 0.7), (1, 2.6, 0.9)]) for k in (-1, 1)]
	holes = [tube(on(z, 5.35, b), on(z, 5.62, b), r, n=14) for z, b, r in ((-34.2, 0.2, 0.75), (-37.6, -0.4, 0.95), (-29.6, 0.3, 0.7))]
	studs = [tube(on(-43.2) + q, on(-44.4) + q, 0.24, n=8) for t in np.radians(np.arange(0, 360, 30)) for q in [3.62 * np.array([np.cos(t), np.sin(t), 0])]]
	boxes = [box(on(-41.0, -4.0, 0.8), OUT, AFT, (1.5, 3.2, 2.6), 0.2), box(on(-38.6, 5.7, 1.4), OUT, AFT, (1.0, 2.6, 2.2), 0.2), tube(on(-41.2, -4.6, 1.5), on(-39.0, -4.6, 1.5), 0.55)]
	hoses = [hose([on(-22, 1.6, 4.0), on(-28, 1.5, 4.6), on(-33, 0.6, 5.2), on(-37, 1.0, 4.6), on(-41.5, 1.4, 4.1)], 0.42), hose([on(-24, -2.4, 3.6), on(-31, -3.6, 3.4), on(-37.5, -4.5, 2.2), on(-40, -4.6, 1.5)], 0.22), hose([lamp - face * 1.6 + up * 0.4, on(-30.5, 1.2, -3.8), on(-27, 0.8, -3.4), on(-23, 0.6, -3.2)], 0.2)]
	out["strut"] = [(np.concatenate([body, block, flange, shelf, *trunnion, *arm, mount, *stay]), "white"), (np.concatenate([bezel, *studs, *boxes, tube(lug - OUT * 1.6, lug + OUT * 1.6, 0.5, bevel=0.1)]), "steel"), (np.concatenate(holes), "dark"), (np.concatenate(hoses), "hose"), (dish, "chrome"), (round_(lamp + face * 0.02, face, [(0, 2.16), (0.12, 2.16), (0.3, 1.4), (0.36, 0)], 30), "glass")]
	upper, lower, apex = nose_links()
	collar = round_(on(-44.5), low, [(0, 2.9), (0.1, 3.05), (1.6, 3.05), (1.7, 3.3), (2.7, 3.3), (2.8, 2.95), (3.3, 2.95), (3.35, 3.15), (3.7, 3.15), (3.75, 1.85)], 36)
	ears = [beam(on(-46.6, y, 2.4), upper + OUT * y, OUT, [(0, 0.8, 2.2), (1.25, 0.8, 1.4)]) for y in (-1.3, 1.3)]
	out["steering"] = [(np.concatenate([collar, *ears]), "white"), (np.concatenate([tube(upper - OUT * 2.0, upper + OUT * 2.0, 0.45, bevel=0.08), box(on(-46.3, -3.5, 0.4), OUT, AFT, (1.0, 1.6, 1.2), 0.15)]), "steel")]
	hub = np.array(N["hub"], float)
	crown = round_(on(-53.4), low, [(0, 1.8), (0.1, 2.35), (2.4, 2.35), (2.6, 2.1), (2.6, 0)], 32)
	# the fork: one arm, out to port from the crown and round down past the wheel
	bend = [(0.0, -54.7), (2.4, -54.7), (3.9, -55.1), (4.9, -56.0), (5.25, -57.4), (5.3, -60.0), (5.3, -66.0), (5.2, -69.4)]
	wide = [2.2, 2.2, 2.3, 2.3, 2.2, 2.1, 2.1, 2.3]
	deep = [3.8, 3.8, 3.6, 3.4, 3.3, 3.1, 2.9, 3.4]
	rows, q = [], np.array(bend)
	for i, (y, z) in enumerate(bend):
		along = unit(np.r_[0, q[min(i + 1, len(q) - 1)] - q[max(i - 1, 0)]])
		across_ = np.cross(along, AFT)
		x, d, c = wide[i] / 2, deep[i] / 2, 0.45
		back = 1.5 * eased((-55 - z) / 10)
		rows.append([on(z, y, back) + across_ * a + AFT * b for a, b in [(x - c, d), (c - x, d), (-x, d - c), (-x, c - d), (c - x, -d), (x - c, -d), (x, c - d), (x, d - c)]])
	fork = rings(rows)
	pin = [tube(hub - OUT * 2.5, hub + OUT * 6.2, 1.1), round_(hub + OUT * 4.1, OUT, [(0, 1.75), (2.2, 1.75), (2.5, 1.45), (2.5, 0)], 24)]
	tie = plate([hub[0], 0, 0], OUT, UP, [(6.1, -60.6), (6.1, -64.9), (8.7, -65.4), (10.0, -65.3), (10.1, -64.4), (9.1, -63.5)], 0.7, bevel=0.1)
	ball = round_([hub[0], 9.3, -65.4], low, [(0, 0.65), (1.1, 0.65), (1.5, 0.45), (1.65, 0)], 16)
	ears = [beam(on(-54.8, y, 1.6), lower + OUT * y, OUT, [(0, 0.8, 2.2), (1.2, 0.8, 1.4)]) for y in (-1.3, 1.3)]
	tow = [box(on(-54.8, 0, -2.3), OUT, UP, (1.3, 1.3, 1.2), 0.1), tube(on(-54.7, -4.0, 0), on(-54.7, -2.0, 0), 1.0, bevel=0.12)]
	out["oleo"] = [(tube(on(-30), on(-54), 1.73, n=32), "chrome"), (np.concatenate([crown, fork, tie, *pin, *ears]), "white"), (np.concatenate([*tow, tube(lower - OUT * 2.0, lower + OUT * 2.0, 0.45, bevel=0.08)]), "steel"), (ball, "rubber")]
	out["wheel"] = nose_wheel()
	link = lambda a, b, w0, w1: [beam(a + OUT * s_ * w0, b + OUT * s_ * w1, OUT, [(-0.08, 0.5, 1.1), (0, 0.55, 1.5), (0.5, 0.5, 1.15), (1, 0.55, 1.05), (1.08, 0.5, 0.8)]) for s_ in (-1, 1)] + [beam(a + (b - a) * 0.15, a + (b - a) * 0.55, OUT, [(0, 1.7, 0.4), (1, 1.2, 0.4)])]
	out["link_upper"] = [(np.concatenate(link(upper, apex, 0.55, 0.36)), "white"), (tube(apex - OUT * 0.95, apex + OUT * 0.95, 0.34, bevel=0.06), "steel")]
	out["link"] = [(np.concatenate(link(apex, lower, 0.36, 0.55)), "white")]
	out.update(rams(N["layout"]["anchor"], N["lug"], *N["layout"]["ram"]))
	return out


def rig():
	r = Rig()
	if NAVAL:
		import naval
		naval.rig(r)
	else:
		nose_rig(r)
	main_rig(r)
	# the starboard leg, in the mirror: its places cross over, and its axes are turned about, so that each turn's amount stays
	flip = np.array([1, -1, 1])
	for name, j in list(r.joints.items()):
		if name.startswith("gear_left_"):
			axis = j["axis"] * flip if j["motion"] == "slide" else -j["axis"] * flip
			drive, amount, steps = j["drive"].replace(".left", ".right"), j["amount"], j["steps"]
			if j["drive"] == "wheel.left":        # both wheels roll the same way
				axis = j["axis"]
			r.add(name.replace("_left_", "_right_"), j["place"] * flip, axis, drive, amount, j["parent"] and j["parent"].replace("_left_", "_right_"), j["motion"], steps)
	return r


def nodes():
	# {node: [(triangles facing out, finish), ...]} as the gear stands on the ground, and the rig
	if NAVAL:
		import naval
	out = naval.nodes() if NAVAL else {"gear_nose_" + n: v for n, v in nose_leg().items()}
	for n, v in (naval if NAVAL else sys.modules[__name__]).main_leg().items():
		out["gear_left_" + n] = v
		out["gear_right_" + n] = [(mirrored(t), f) for t, f in v]
	return out, rig()
