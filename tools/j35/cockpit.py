# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit as every view from outside sees it through the glass: the tub, the coaming over the panel, the head-up
# display, the seat and the pilot. Three nodes, so the pilot's own view can put them away: `cockpit`, `cockpit_combiner`
# (the display's glass) and `pilot`. The seat, the display and the coaming stand within 20 mm of the J-15T's, moved
# (raised.py), so they are drawn as tools/j15t's are, in its places, and `shift` in the facts moves them. numpy only.
import math

import numpy as np

import airframe as shape
import mesh
import probe
import shapes
from mesh import Part, loft
from shapes import across

P = shape.FACTS["cockpit"]
AFT, UP, OUT = np.eye(3)
_shift = np.zeros(3)


def moved(name):
	# Everything drawn from here on stands moved by one of the facts' shifts, or none
	global _shift
	_shift = np.array(P["shift"][name], float) if name else np.zeros(3)


def Maker(part, side=1):
	return shapes.Maker(part, side, (np.eye(3), _shift))


def ease(x, a, b):
	t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


def fill(part, name, ring, finish, inside):
	mesh.lid(part, name, ring, finish, inside)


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


def sheet(make, name, grid, thickness, finish, back, inside):
	# A plate from a grid of points (rows, columns), its back a thickness behind it, away from the side seen
	g, name = np.asarray(grid, float), make.name(name)
	one = Part()
	loft(one, name, make.place(g), finish, inside=make.place(inside), smooth=False)
	for k in range(len(one.faces)):                                  # in triangles, so its back lies behind its face where a quad is bent
		f, t = one.faces[k], one.flat[k]
		one.faces[k], one.flat[k] = f[:3], t[:3]
		one.faces.append([f[0], *f[2:]]), one.flat.append([t[0], *t[2:]])
		for each in ("finishes", "islands", "copies", "smooth"):
			getattr(one, each).append(getattr(one, each)[k])
	made = mesh.thick(one, name, thickness, back, finish)
	make.part.__dict__.update(mesh.joining(make.part, made).__dict__)


# --- the tub ------------------------------------------------------------------------------------------------------
def rim():
	# The opening's edge in the skin, from the aft corner of its starboard side round the front to port, and from port back
	# over the rear deck: (the sides and front, the arch), each (n, 3)
	from parts import back, nosed
	skin = mesh.stitched(mesh.cleaned(nosed()[0]))
	v = back(np.array(skin.vertices))
	chains = [v[c] for c, closed in mesh.rims(skin) if closed]
	ring = min(chains, key=lambda c: np.linalg.norm(c.mean(0) - [3.6, 0.7, 0]))
	corner = np.array(shape.FACTS["canopy"]["frame"][3], float)      # aft, out, up
	a = int(np.linalg.norm(ring - [corner[0], corner[2], corner[1]], axis=1).argmin())
	b = int(np.linalg.norm(ring - [corner[0], corner[2], -corner[1]], axis=1).argmin())
	ring = np.roll(ring, -a, 0)
	k = (b - a) % len(ring)
	one, two = ring[: k + 1], np.vstack([ring[k:], ring[:1]])
	return (one, two) if one[:, 0].min() < two[:, 0].min() else (two[::-1], one[::-1])


def even(line, count):
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	t = np.linspace(0, run[-1], count)
	return np.stack([np.interp(t, run, line[:, k]) for k in range(3)], -1)


def tub(part):
	make, floor = Maker(part), P["floor"]
	side, arch = rim()
	if side[0][2] < 0:
		side = side[::-1]
	if arch[0][2] > 0:
		arch = arch[::-1]
	# along the sides and round the front: a flat sill for the canopy's seal, a step down, the wall and the floor
	d = np.gradient(side, axis=0)
	d /= np.linalg.norm(d, axis=1)[:, None]
	inward = np.stack([-d[:, 2], 0 * d[:, 0], d[:, 0]], -1)
	inward *= np.sign(((np.array([3.6, 0, 0]) - side) * inward).sum(1))[:, None]
	middle = np.array([3.5, 0.6, 0.0])
	wide = P["sill"]["wide"]
	wall = side + inward * (wide + 0.012)
	wall[:, 0] = np.clip(wall[:, 0], P["front"], None)
	b = P["bulkhead"]
	low = np.stack([wall[:, 0], np.full(len(side), floor + 0.10), wall[:, 2] * 0.94], -1)
	foot = np.stack([wall[:, 0], np.full(len(side), floor), wall[:, 2] * 0.88], -1)
	bend = wall - UP * 0.16                                          # the starboard wall leans in past the probe's trough
	for i in np.flatnonzero(wall[:, 2] > 0):
		h, z = probe.corner(float(np.clip(wall[i, 0], 2.35, 4.15)))
		bend[i, 1] = h + 0.035
		for row in (bend, low, foot):
			row[i, 2] = min(row[i, 2], z - 0.016)
	for i in np.flatnonzero(wall[:, 2] <= 0):
		bend[i, 2] = wall[i, 2] * 0.985
	rows = [side - UP * 0.0004, side + inward * 0.006 - UP * 0.014, side + inward * wide - UP * 0.016, side + inward * (wide + 0.004) - UP * 0.055, wall - UP * 0.075, bend, low, foot]
	finish = lambda i, j: ("seal", "ledge", "black", "black", "panel", "panel", "panel")[i]
	loft(part, make.name("tub.side"), make.place(rows), finish, inside=make.place(middle), inward=True, smooth=False)
	# behind: the dark wall that slopes from the arch's lip to the deck behind the seat, bowed forward, and down to the floor
	arch = np.vstack([side[-1:], arch[1:-1], side[:1]])
	share = np.linspace(-1, 1, len(arch))
	line = wall[wall[:, 2] > 0]
	line = line[np.argsort(line[:, 0])]
	reach = lambda s: float(np.interp(s, line[:, 0], line[:, 2])) + 0.012      # just into the side walls
	foot_ = np.stack([np.full(len(arch), b["foot"][0]), np.full(len(arch), b["foot"][1]), share * reach(b["foot"][0])], -1)
	lip = arch + np.stack([np.full(len(arch), -0.010), -0.012 * (1 - share**4), -np.sign(share) * 0.010 * np.abs(share) ** 4], -1)
	rows = [arch, lip]
	for t in np.linspace(0, 1, 9)[1:]:
		rows.append(lip + (foot_ - lip) * t + np.outer(1 - share**2, np.array([*b["bow"], 0]) * 4 * t * (1 - t)))
	deck = np.stack([np.full(len(arch), b["deck"]), np.full(len(arch), b["low"]), share * reach(b["deck"])], -1)
	rows += [deck, np.stack([deck[:, 0], np.full(len(arch), floor - 0.005), deck[:, 2]], -1)]
	loft(part, make.name("tub.aft"), make.place(rows), lambda i, j: "seal" if i == 0 else "duct" if i < 9 else "black", inside=make.place(middle), inward=True, smooth=False)
	wide_ = reach(3.5)
	make.block("tub.floor", [(P["front"] + b["deck"]) / 2, floor - 0.004, 0], AFT * ((b["deck"] - P["front"]) / 2 + 0.02), UP * 0.006, OUT * wide_, "black", 0)
	step = P["step"]["line"]                                          # over what is stowed in the nose wheel's bay
	for (a, h), (c, _) in (step[:2], step[2:]):
		make.block("tub.step", [(a + c) / 2, (floor + h) / 2, 0], AFT * ((c - a) / 2), UP * ((h - floor) / 2), OUT * (wide_ - 0.04), "black", 0)
	for z in (-1, 1):                                               # what stands on the deck behind the seat
		m = Maker(part, z)
		m.block("tub.unit", [b["foot"][0] - 0.10, b["foot"][1] + 0.035, 0.20], AFT * 0.075, UP * 0.045, OUT * 0.085, "black", 0.012)
		m.tube("tub.hose", smooth([[b["foot"][0] - 0.05, b["foot"][1] + 0.02, 0.33], [b["foot"][0] - 0.11, b["foot"][1] + 0.085, 0.31], [b["foot"][0] - 0.20, b["foot"][1] + 0.07, 0.26], [b["deck"] - 0.04, b["foot"][1] - 0.05, 0.24]], 14), 0.013, "black", 10)
	for z in (-1, 1):                                               # the canopy's locks along the sill
		m = Maker(part, z)
		for s in P["locks"]:
			p = side[np.abs(side[:, 0] - s + (side[:, 2] * z < 0) * 9).argmin()] * [1, 1, z]
			m.block("tub.lock", p + [0, -0.024, -wide * 0.55], AFT * 0.030, UP * 0.010, OUT * 0.012, "bare", 0.003)


def fore(part, keys=True):
	# What stands ahead of the coaming and on its aft end, and the brace each side of it
	make, q = Maker(part), P["ahead"]
	make.block("coaming.box", q["box"]["at"], *[v * k for v, k in zip((AFT, UP, OUT), q["box"]["half"])], "bay", 0.006)
	if keys:                                                         # the pilot's own view has them in full (panels.py)
		make.block("coaming.keys", q["keys"]["at"], *[v * k for v, k in zip((AFT, UP, OUT), q["keys"]["half"])], "black", 0.008)
	for z in (-1, 1):
		m = Maker(part, z)
		top, foot = np.array(q["brace"]["top"]), np.array(q["brace"]["foot"])
		m.tube("coaming.brace", [foot, top], 0.012, "panel", 10)
		m.turned("coaming.brace.joint", top - OUT * 0.012, OUT, [(0, 0.017), (0.024, 0.017)], "strut", 14)


def panel(part):
	# The instrument panel: three displays and the keys under the head-up one, as the user chose, the side consoles and sticks
	make, q = Maker(part), P["panel"]
	top, foot = np.array(q["top"]), np.array(q["foot"])
	at = lambda h, z, by=0.0: np.array([np.interp(h, [foot[1], top[1]], [foot[0], top[0]]) + by, h, z])
	outline = q["outline"]
	ring = [at(h, z) for h, z in outline] + [at(h, -z) for h, z in outline[-2::-1]]
	make.rings("panel", [[p - AFT * 0.05 for p in ring], ring], "black", smooth=False)
	for h, z, wide, tall in q["displays"]:
		for by, k, finish in ((0.012, 1.0, "black"), (0.013, 0.84, "screen")):
			make.rings("panel.display", [[at(h + tall / 2 * k * i, z + wide / 2 * k * j, b) for i, j in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for b in (0.0, by)], finish, (False, True), smooth=False)
	for z in (-1, 1):
		m = Maker(part, z)
		for a, b, h in q["consoles"]:
			m.rings("console", [[[s, y, w] for y, w in ((floor_, 0.27), (h - 0.012, 0.262), (h, 0.27), (h + 0.02, 0.44), (floor_, 0.44))] for s, floor_ in ((a, h - 0.30), (b, h - 0.30))], "black", smooth=False)
			for i in range(3):
				for j in range(2):
					m.turned("console.knob", [a + (b - a) * (0.2 + 0.3 * i), h + 0.004, 0.305 + 0.07 * j], UP, [(0, 0.011), (0.012, 0.010), (0.016, 0.006)], "strut" if (i + j) % 2 else "bay", 12, (False, True))
	s, h = q["stick"]
	floor = P["floor"]
	make.tube("stick", smooth([[s - 0.08, floor, 0], [s - 0.07, floor + 0.22, 0], [s - 0.01, h - 0.13, 0], [s, h - 0.07, 0]], 9), 0.013, "black", 10)
	make.rings("stick.grip", [ellipse([s + a, h + b, 0], AFT * c, OUT * e, 14, 2.4) for a, b, c, e in ((0, -0.08, 0.020, 0.017), (0.003, -0.04, 0.024, 0.019), (0, 0, 0.022, 0.018), (-0.01, 0.03, 0.028, 0.024), (-0.015, 0.055, 0.024, 0.021))], "black")
	s, h = q["throttle"]
	make.block("throttle", [s, h, -0.31], AFT * 0.045, UP * 0.022, OUT * 0.03, "black", 0.012)
	make.block("throttle.arm", [s, h - 0.03, -0.31], AFT * 0.012, UP * 0.03, OUT * 0.012, "strut", 0.003)


# --- the coaming --------------------------------------------------------------------------------------------------
def lines():
	# The coaming's lines over it, inboard edge to foot: each its fore, joint and aft point
	q, inner = P["coaming"], []
	runs = [np.array(q[k], float) for k in ("inner", "outer", "step", "shoulder")]
	runs.insert(0, runs[0] - [0, 0.10, 0])
	aft = np.array(q["aft"], float)
	share = np.linspace(0, 1, len(aft) + 1)[1:]
	for k, a in zip(share, aft):
		ends = []
		for name, top in (("fore", runs[-1][0]), ("joint", runs[-1][1])):
			chain = np.vstack([runs[-1][0 if name == "fore" else 1], q[name]])
			run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(chain, axis=0), axis=1))])
			ends.append([np.interp(k * run[-1], run, chain[:, i]) for i in range(3)])
		inner.append(np.array([*ends, a]))
	return np.array(runs + inner)      # (lines, fore/joint/aft, 3)


def coaming(part):
	made = lines()
	for side in (-1, 1):
		make = Maker(part, side)
		inside = [4.4, 0.72, 0.1]
		joint, aft, fore = made[:, 1], made[:, 2], made[:, 0]
		across_ = lambda a, b, t: a + (b - a) * t
		sheet(make, "coaming.fore", [across_(fore, joint, t) - (0, 0.004, 0) for t in (0, 0.5, 0.995)], 0.005, "panel", "black", inside)
		sheet(make, "coaming.aft", [across_(joint, aft, t) for t in (0.0, 0.33, 0.66, 1.0)], 0.005, "panel", "black", inside)
		low = np.array(P["coaming"]["front"])                   # its front, sloping down to the box ahead of it
		front = [p + [0.004, -0.002, 0] for p in fore[1:5]]
		front = [[*front[0][:2], 0.0], *front]
		sheet(make, "coaming.front", [[p for p in front], low, low + [0.004, -0.14, 0]], 0.005, "panel", "black", inside)
		run = [joint[1], joint[2], joint[3], joint[4], joint[9]]      # the joint's pale lip
		rows = []
		for i, p in enumerate(run):
			d = run[min(i + 1, 4)] - run[max(i - 1, 0)]
			d /= np.linalg.norm(d)
			n = np.cross(d, AFT)
			n *= np.sign(n @ (p - np.array([p[0], 0.6, 0.1]))) or 1
			n /= np.linalg.norm(n)
			rows.append([p - AFT * 0.008 - n * 0.003, p - AFT * 0.008 + n * 0.0025, p + AFT * 0.002 + n * 0.0025, p + AFT * 0.002 - n * 0.003])
		make.rings("coaming.joint", rows, "trim", smooth=False)
		for t, k in ((0.14, 0.3), (0.55, 0.25), (0.14, 0.75), (0.55, 0.8), (-0.3, 0.3), (-0.3, 0.7), (-0.75, 0.3)):      # its fasteners
			a = across_(joint, aft, t) if t > 0 else across_(joint, fore, -t) - (0, 0.004, 0)
			p, n = a[2] + (a[3] - a[2]) * k, np.cross(aft[2] - joint[2], a[3] - a[2])
			make.turned("coaming.screw", p, n * np.sign(n[1]), [(-0.001, 0.0042), (0.0022, 0.0036)], "strut", 8, (False, True))


# --- the head-up display ------------------------------------------------------------------------------------------
def leaning(h, z, off=0.0):
	# A place on the combiner's plane, off it along its own square
	(s1, h1), (s0, h0) = P["combiner"]["top"], P["combiner"]["foot"]
	n = np.array([h1 - h0, -(s1 - s0), 0]) / math.hypot(h1 - h0, s1 - s0)
	return np.array([s0 + (s1 - s0) * (h - h0) / (h1 - h0), h, z]) + n * off


def loop(line, off=0.0, out=0.0, count=96):
	# The whole outline from its starboard half, evenly divided, corners at the foot kept
	half = smooth([[0, *q] for q in line], count // 2 - 6)[:, 1:]
	foot = [[half[-1][0], z] for z in np.linspace(half[-1][1], -half[-1][1], 14)[1:-1]]
	whole = np.vstack([half, foot, (half * [1, -1])[:0:-1]])
	run = np.roll(whole, -1, 0) - np.roll(whole, 1, 0)      # and by how much out from it
	whole = whole + np.stack([run[:, 1], -run[:, 0]], 1) / np.linalg.norm(run, axis=1)[:, None] * out
	return np.array([leaning(h, z, off) for h, z in whole])


def display(part, glass):
	make, q = Maker(part), P["combiner"]
	outer, inner = (lambda off: loop(q["glass"], off, q["rim"])), (lambda off: loop(q["glass"], off))
	rings = np.stack([outer(-0.005), outer(0.005), inner(0.005), inner(-0.005), outer(-0.005)])
	loft(part, make.name("combiner.frame"), make.place(rings).transpose(1, 0, 2)[:, :4], "black", closed=True, smooth=False)
	first = make.place(rings).transpose(1, 0, 2)[[-1, 0], :4]      # and round to where it began
	loft(part, make.name("combiner.frame"), first, "black", closed=True, smooth=False)
	clear = Maker(glass)
	for off, way in ((0.0015, 1), (-0.0015, -1)):
		ring = loop(q["glass"], off)
		fill(glass, clear.name("combiner"), clear.place(ring), "combiner", clear.place(ring.mean(0) - way * AFT))
	for side in (-1, 1):      # the arms that hold it, broad fore and aft, and the rails they stand on
		make = Maker(part, side)
		sheet(make, "combiner.arm", [[[a + (b - a) * t, h, z + 0.007] for t in (0, 0.5, 1)] for h, a, b, z in q["arm"]], 0.007, "black", "black", [4.62, 1.05, 0])
		low = [leaning(h, z) for h, z in ((1.036, 0.133), (1.012, 0.106), (0.990, 0.076))]      # the clamps on the frame's lower corners
		for a, b in zip(low, low[1:]):
			d = b - a
			side_ = np.cross(d, AFT)
			make.block("combiner.clamp", (a + b) / 2, d * 0.53, side_ / np.linalg.norm(side_) * 0.0095, AFT * 0.012, "black", 0.002)
		a, b = np.array(P["box"]["lug"]) + [0.02, -0.004, 0.006], np.array([4.60, 0.988, 0.116])
		up = np.cross(OUT, b - a)
		up /= np.linalg.norm(up) * (1 if up[1] > 0 else -1)
		make.block("combiner.rail", (a + b) / 2 - up * 0.014, (b - a) / 2, up * 0.017, OUT * 0.009, "black", 0.004)
		lug = np.array(P["box"]["lug"])
		make.block("combiner.lug", lug + [0.012, -0.016, 0.002], AFT * 0.016, UP * 0.024, OUT * 0.015, "black", 0.005)
		make.turned("combiner.bolt", lug + [-0.004, -0.004, 0.002], [-1, 0.25, 0], [(0, 0.0085), (0.004, 0.0085), (0.0045, 0.006)], "strut", 16, (False, True))
		make.turned("combiner.bolt", lug + [-0.008, -0.003, 0.002], [-1, 0.25, 0], [(0, 0.004), (0.002, 0.004)], "black", 10, (False, True))
	make, box = Maker(part), P["box"]
	top = np.array(box["top"], float)
	under = [[4.128, 0.862], [4.140, 0.62], [4.70, 0.62]]
	for z, w in ((0, box["half"]),):
		ring = np.array([*top, *under])
		make.rings("display.box", [[[s, h, z + w * k] for s, h in ring] for k in (-1, 1)], "panel", smooth=False)
	square = lambda a, b: np.array([a[1] - b[1], b[0] - a[0], 0]) / math.hypot(*(b - a)) * (1 if b[0] > a[0] else -1)
	def lid(a, b, wide, by, finish, z=0.0, name="display.lid"):
		n = np.array([-(b - a)[1], (b - a)[0], 0]) / math.hypot(*(b - a))
		n = n if n[1] > 0 else -n
		make.rings(name, [[[*p, z + w] + n * t for p, w in ((a, wide), (a, -wide), (b, -wide), (b, wide))] for t in (-0.002, by)], finish, (False, True), smooth=False)
	go = lambda i, t: top[i] + (top[i + 1] - top[i]) * t
	lid(go(1, 0.02), go(1, 0.985), box["half"] - 0.002, 0.0025, "panel")
	lid(go(2, 0.03), go(2, 0.98), box["half"] - 0.002, 0.0015, "panel")
	lid(go(0, 0.12), go(0, 0.88), box["half"] - 0.022, 0.003, "lens")
	for i, ts in ((1, (0.06, 0.35, 0.65, 0.94)), (2, (0.1, 0.5, 0.9))):
		for t in ts:
			for z in (-0.089, 0.089):
				p = go(i, t)
				make.turned("display.screw", [*p, z], [-0.23, 1, 0], [(0, 0.0032), (0.0036, 0.0028)], "strut", 8, (False, True))
	mouth = np.array(box["tube"]) + [-0.016, -0.002, 0]
	make.turned("display.tube", mouth, [1, -0.05, 0], [(0, 0.0145), (0.0005, 0.0185), (0.006, 0.0205), (0.036, 0.0205)], "black", 24, (False, True))
	make.turned("display.tube.mouth", mouth + [0.004, 0, 0], [-1, 0.05, 0], [(0, 0.0145), (0.0005, 0.0145)], "dark", 24, (False, True))
	make.turned("display.plunger", np.array(box["plunger"]) + [0.006, -0.002, 0], [-1, 0.6, 0], [(0, 0.0085), (0.012, 0.0085), (0.014, 0.006)], "black", 16, (False, True))


# --- the seat -----------------------------------------------------------------------------------------------------
FLOOR = P["floor"] - P["shift"]["seat"][1]
PAD = np.array([5.215, 0.42]), np.array([5.395, 0.97])      # the back pad's face, its foot and its head
LEAN = (PAD[1] - PAD[0]) / np.linalg.norm(PAD[1] - PAD[0])


def seat(part, pulls=True):
	make, q = Maker(part), P["head"]
	box, w = np.array(q["box"], float), q["half"]
	mid = box.mean(0)
	near = lambda k: mid + (box - mid) * k
	make.rings("seat.head", [[[a, h, z] for a, h in near(k)] for z, k in ((-w, 0.90), (-w + 0.012, 1.0), (w - 0.012, 1.0), (w, 0.90))], "black", smooth=False)
	make.rings("seat.rest", [ellipse([a, (t + f) / 2, 0], UP * (t - f) / 2, OUT * wide, 28, 4.5) for a, t, f, wide in q["rest"]], "leather", (False, True))
	make.block("seat.lug", q["lug"], AFT * 0.036, UP * 0.013, OUT * 0.05, "black", 0.005)
	bracket = q["bracket"]
	make.block("seat.bracket", bracket["at"], AFT * bracket["half"][0], UP * bracket["half"][1], OUT * bracket["half"][2], "black", 0.008)
	for z in (-1, 1):
		m = Maker(part, z)
		a, b = np.array(q["tube"]["top"]), np.array(q["tube"]["foot"])      # the pale tube up the head's aft edge each side
		long_, r = float(np.linalg.norm(b - a)), q["tube"]["radius"]
		m.turned("seat.tube", a, b - a, [(-0.012, r * 0.5), (-0.010, r * 0.8), (0, r), (long_ * 0.70, r)], "bare", 18)
		m.turned("seat.tube", a, b - a, [(long_ * 0.70, r), (long_ * 0.705, r * 1.12), (long_, r * 1.12), (long_ + 0.004, r * 0.9)], "bare", 18, (False, True))
		# the beams the headrest and the seat ride on
		m.rings("seat.beam", [[[s + a_, h, z_] for a_, z_ in ((-0.035, 0.115), (0.035, 0.115), (0.035, 0.165), (-0.035, 0.165))] for s, h in q["beam"]], "black", smooth=False)
		m.rings("seat.side", [[[s, h, z_] for s, h in ((4.98, 0.27), (5.00, 0.43), (5.20, 0.47), (5.34, 0.62), (5.46, 0.62), (5.40, 0.27))] for z_ in (0.205, 0.235)], "black", smooth=False)
	up = np.array([*LEAN, 0])
	ahead = np.array([-LEAN[1], LEAN[0], 0])
	foot = np.array([*PAD[0], 0])
	rows = []
	for t, wide, deep in ((0.0, 0.17, 0.02), (0.02, 0.185, 0.0), (0.25, 0.19, -0.004), (0.45, 0.185, 0.004), (0.55, 0.175, 0.0), (0.59, 0.165, 0.025)):
		c = foot + up * t - ahead * (deep + 0.035)
		rows.append(ellipse(c, OUT * wide, ahead * 0.035, 24, 5))
	make.rings("seat.pad", rows, "cloth")
	make.block("seat.back", foot + up * 0.28 - ahead * 0.10, up * 0.33, OUT * 0.18, ahead * 0.030, "black", 0.01)
	make.rings("seat.cushion", [ellipse([s, h, 0], UP * 0.035, OUT * w, 24, 5) for s, h, w in ((4.965, 0.395, 0.18), (4.985, 0.405, 0.198), (5.10, 0.39, 0.20), (5.24, 0.375, 0.198))], "cloth")
	make.block("seat.pan", [5.12, 0.31, 0], AFT * 0.16, UP * 0.06, OUT * 0.205, "black", 0.01)
	make.tube("seat.rail", [[5.36, FLOOR, 0.0], [5.52, 0.62, 0.0]], 0.05, "strut", 12)
	for z in (-0.045, 0.045) if pulls else ():      # the ejection handles
		make.tube("seat.handle", smooth([[4.968, 0.42, z - 0.028], [4.95, 0.47, z - 0.026], [4.94, 0.50, z], [4.95, 0.47, z + 0.026], [4.968, 0.42, z + 0.028]], 17), 0.006, "red", 8)
	side = Maker(part, -1)      # the hoses and leads down its port side
	for a, b, c, finish, r in (((5.56, 1.02, 0.18), (5.55, 0.80, 0.255), (5.50, 0.62, 0.255), "red", 0.007), ((5.57, 1.01, 0.18), (5.60, 0.84, 0.265), (5.56, 0.60, 0.30), "circuit", 0.010), ((5.56, 1.03, 0.19), (5.48, 0.86, 0.25), (5.42, 0.62, 0.25), "bare", 0.004), ((5.59, 1.00, 0.18), (5.64, 0.86, 0.27), (5.62, 0.60, 0.31), "white", 0.013), ((5.52, 1.00, 0.20), (5.46, 0.84, 0.24), (5.47, 0.62, 0.25), "black", 0.008)):
		side.tube("seat.hose", smooth([a, b, c], 12), r, finish, 10)


# --- the pilot ----------------------------------------------------------------------------------------------------
# ANSUR II's median male, metres, as the F/A-18C's pilot (tools/fa18c, layout.pilot)
BODY = {"shoulder": 0.60, "neck": 0.68, "chest": 0.44, "waist": 0.22, "arm": 0.363, "fore": 0.3485, "thigh": 0.52, "shin": 0.42}


def limb(make, name, points, radii, finish, count=9):
	p = smooth(points, count)
	r = np.interp(np.linspace(0, 1, count), np.linspace(0, 1, len(radii)), radii)
	make.tube(name, p, r, finish, 16)


def pilot(part):
	make = Maker(part)
	up, ahead = np.array([*LEAN, 0]), np.array([-LEAN[1], LEAN[0], 0])
	seated = np.array([5.208, 0.415, 0])      # where the back meets the cushion
	at = lambda high, fore, z=0.0: seated + up * high + ahead * fore + OUT * z
	rows = []
	for high, wide, deep, power in ((-0.01, 0.15, 0.20, 2.6), (0.03, 0.188, 0.245, 2.6), (0.12, 0.185, 0.245, 2.5), (BODY["waist"], 0.172, 0.250, 2.4), (0.34, 0.172, 0.275, 2.4), (BODY["chest"], 0.180, 0.295, 2.4), (0.52, 0.190, 0.270, 2.5), (0.565, 0.186, 0.225, 2.5), (0.60, 0.160, 0.185, 2.3), (0.63, 0.115, 0.155, 2.1), (0.655, 0.080, 0.135, 2.0)):
		rows.append(ellipse(at(high, 0.004 + deep / 2), OUT * wide, ahead * deep / 2, 28, power))
	make.rings("pilot.trunk", rows, "suit")
	vest = []
	for high, wide, deep, power in ((0.16, 0.176, 0.250, 2.6), (0.17, 0.187, 0.272, 2.6), (0.30, 0.186, 0.292, 2.6), (0.42, 0.190, 0.312, 2.6), (0.52, 0.176, 0.290, 2.6), (0.575, 0.150, 0.235, 2.6), (0.585, 0.135, 0.215, 2.4)):
		vest.append(ellipse(at(high, 0.002 + deep / 2), OUT * wide, ahead * deep / 2, 28, power))
	make.rings("pilot.vest", vest, "vest")
	for z in (-1, 1):
		m = Maker(part, z)
		m.block("pilot.pouch", at(0.27, 0.300, 0.085), up * 0.050, OUT * 0.045, ahead * 0.018, "vest", 0.010)
		m.block("pilot.pouch", at(0.41, 0.312, 0.090), up * 0.040, OUT * 0.038, ahead * 0.014, "vest", 0.008)
		m.rings("pilot.strap", [[p + OUT * w + n_ for w, n_ in ((-0.021, ahead * 0), (-0.021, ahead * 0.004), (0.021, ahead * 0.004), (0.021, ahead * 0))] for p in smooth([at(0.18, 0.272, 0.05), at(0.32, 0.306, 0.062), at(0.45, 0.318, 0.078), at(0.545, 0.275, 0.088)], 10)], "webbing", smooth=False)
	helmet(part)
	neck = at(0.63, 0.10)
	c = np.array([*P["helmet"], 0.0])
	make.tube("pilot.neck", [neck - up * 0.02, neck + (c - neck) * 0.45, c - UP * 0.05], [0.082, 0.070, 0.068], "suit", 20)
	right, left = np.array([4.805, 0.575, 0.012]), np.array([4.905, 0.665, -0.305])
	for z, hand in ((1, right), (-1, left)):
		shoulder = at(0.548, 0.088, 0.205 * z)
		reach_ = hand - shoulder
		far = min(float(np.linalg.norm(reach_)), BODY["arm"] + BODY["fore"] - 0.02)
		d = reach_ / np.linalg.norm(reach_)
		along = (BODY["arm"] ** 2 - BODY["fore"] ** 2 + far**2) / (2 * far)
		bow = math.sqrt(max(BODY["arm"] ** 2 - along**2, 0))
		way = np.array([0.35, -0.80, 0.48 * z])
		way -= d * (way @ d)
		elbow = shoulder + d * along + way / np.linalg.norm(way) * bow
		lift = np.array([0.01, 0.015, -0.03 * z])
		limb(make, "pilot.arm", [shoulder + lift, (shoulder + elbow) / 2 + [0, 0.004, 0.006 * z], elbow], [0.072, 0.070, 0.062, 0.055, 0.052], "suit", 11)
		limb(make, "pilot.arm", [elbow + (elbow - hand) / np.linalg.norm(elbow - hand) * 0.02, elbow + (hand - elbow) * 0.45, hand - (hand - elbow) * 0.16], [0.052, 0.054, 0.046, 0.038], "suit", 9)
		w = (hand - elbow) / np.linalg.norm(hand - elbow)
		make.tube("pilot.glove", [hand - w * 0.085, hand - w * 0.05, hand - w * 0.01, hand + w * 0.03, hand + w * 0.05], [0.036, 0.034, 0.045, 0.042, 0.020], "glove", 14)
		hip, knee = at(0.085, 0.10, 0.095 * z), np.array([4.605, 0.585, 0.135 * z])
		ankle = np.array([4.32, 0.235, 0.13 * z])
		limb(make, "pilot.leg", [hip, (hip + knee) / 2 + [0, 0.012, 0], knee], [0.098, 0.094, 0.084, 0.070, 0.064], "suit", 11)
		limb(make, "pilot.leg", [knee + [0.01, 0.02, 0], (knee + ankle) / 2 + [0.02, 0.01, 0], ankle], [0.064, 0.062, 0.056, 0.044], "suit", 9)
		make.rings("pilot.boot", [ellipse(ankle + [s, h, 0], a, OUT * b, 16, 2.6) for s, h, a, b in ((0.055, 0.02, UP * 0.045, 0.040), (0.02, -0.015, UP * 0.060, 0.045), (-0.05, -0.02, UP * 0.045, 0.048), (-0.12, 0.0, UP * 0.030, 0.050), (-0.17, 0.02, UP * 0.018, 0.038))], "black")


def helmet(part):
	# The light blue helmet over its dark visor, the mask and its hose
	make = Maker(part)
	c = np.array([*P["helmet"], 0.0])
	size = np.array([0.136, 0.128, 0.120])      # its half length, height and breadth

	def ball(turn, high, by=0.0):      # a place on the shell: turn round from ahead, and up, radians
		p = np.array([-math.cos(high) * math.cos(turn), math.sin(high), math.cos(high) * math.sin(turn)])
		return c + p * (size + by)

	def rim(turn):      # how low the shell comes round the head: over the brow ahead, down over the ears to the nape
		away = abs((turn + math.pi) % (2 * math.pi) - math.pi)
		return math.radians(10 - 68 * float(ease(away, 0.62, 0.98)))

	turns = np.linspace(0, 2 * math.pi, 44, endpoint=False)
	shares = np.linspace(0, 1, 13)
	outer = [[ball(t, rim(t) + (math.radians(88) - rim(t)) * k) for t in turns] for k in shares]
	inner = [[ball(t, rim(t) + (math.radians(88) - rim(t)) * k, -0.012) for t in turns] for k in (0.25, 0.0)]
	make.rings("pilot.helmet", [*inner, *outer], "helmet", (False, True))
	band = lambda a, b, low, high, by, finish, name, cols=17, rows_=7: make.rings(name, [[ball(t, v, y) for y, v_ in ((by, 0), (by - 0.006, 0)) for t, v in [(u, w) for u, w in zip(np.linspace(a, b, cols)[:: 1 if y == by else -1], np.full(cols, h))]] for h in np.linspace(low, high, rows_)], finish)
	band(-0.95, 0.95, math.radians(6), math.radians(52), 0.012, "helmet", "pilot.visor.cover")
	band(-0.82, 0.82, math.radians(-28), math.radians(7), 0.006, "visor", "pilot.visor")
	for z in (-1, 1):      # the ear cups and the visor's pivots
		m = Maker(part, z)
		m.turned("pilot.helmet.ear", c + [0.012, -0.040, 0.112], [0, -0.12, 1], [(0, 0.056), (0.008, 0.054), (0.014, 0.044), (0.016, 0.020)], "helmet", 24, (False, True))
		m.turned("pilot.visor.pivot", ball(1.0, 0.30, 0.006), [-0.6, 0.25, 0.8], [(0, 0.015), (0.008, 0.014), (0.010, 0.009)], "black", 14, (False, True))
		slot = np.linspace(0, 2 * math.pi, 20, endpoint=False)      # the dark oval on its side
		oval = lambda k, by: [ball(1.22 + 0.13 * k * math.cos(t), -0.02 + 0.27 * k * math.copysign(abs(math.sin(t)) ** 0.8, math.sin(t)), by) for t in slot]
		m.rings("pilot.helmet.slot", [oval(1.0, -0.002), oval(1.0, 0.003), oval(0.86, 0.0045)], "mask", (False, True))
	face = c + [-0.02, -0.055, 0]
	make.rings("pilot.face", [ellipse(face + [s, h, 0], UP * a, OUT * b, 18, 2.2) for s, h, a, b in ((0.06, 0.0, 0.085, 0.085), (-0.04, 0.0, 0.085, 0.082), (-0.085, 0.01, 0.060, 0.062), (-0.105, 0.015, 0.03, 0.035))], "cover")      # a dark cloth hood: no photo shows skin
	make.rings("pilot.neck", [ellipse(c + [0.035 + k * 0.012, -0.075 - k * 0.05, 0], AFT * (0.066 + 0.008 * k), OUT * (0.062 + 0.010 * k), 18, 2.1) for k in range(4)], "cover")
	m0 = c + [-0.125, -0.085, 0]
	make.rings("pilot.mask", [ellipse(m0 + [s, h, 0], a, OUT * b, 18, 2.4) for s, h, a, b in ((0.045, 0.015, [0.012, 0.058, 0], 0.052), (0.010, 0.005, [0.016, 0.052, 0], 0.047), (-0.018, -0.010, [0.018, 0.040, 0], 0.036), (-0.036, -0.022, [0.014, 0.026, 0], 0.024))], "mask")
	make.turned("pilot.mask.valve", m0 + [-0.030, -0.025, 0], [-0.8, -0.45, 0], [(0, 0.020), (0.014, 0.019), (0.016, 0.012)], "black", 18, (False, True))
	up, ahead = np.array([*LEAN, 0]), np.array([-LEAN[1], LEAN[0], 0])
	low = np.array([5.208, 0.415, 0]) + up * 0.22 + ahead * 0.335 + OUT * -0.11
	line = smooth([m0 + [-0.015, -0.055, 0.0], m0 + [-0.02, -0.12, -0.02], (m0 + low) / 2 + [-0.03, -0.01, -0.05], low, low + [0.06, -0.12, -0.07]], 34)
	make.tube("pilot.hose", line, [0.0165 + 0.0016 * (i % 2) for i in range(len(line))], "mask", 14)


def add(out):
	pit, glass, crew = Part(), Part(), Part()
	moved(None)
	tub(pit)
	panel(pit)
	fore(pit)
	moved("display")
	coaming(pit)
	display(pit, glass)
	moved("seat")
	seat(pit)
	pilot(crew)
	moved(None)
	out["cockpit"], out["cockpit_combiner"], out["pilot"] = pit, glass, crew
