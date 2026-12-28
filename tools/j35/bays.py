# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The weapons bay under the belly: its two halves either side of a wall, three racks in each, and a door each side that
# folds in two as it opens. Places are in the facts' frame, starboard ones carried to port. numpy only.
import math

import numpy as np

import airframe as shape
import mesh
from gear import Rig
from shapes import Maker, turning
from wells import LIP, SKINS, UP, Cast, Ribs, bitten, leaf, lipped, stretch, tray, unit

FACTS = shape.FACTS["bay"]
SHOES = shape.FACTS["stores"]
ALONG = np.array([1.0, 0, 0])


def line(points):
	p = np.array(points, float)
	return lambda s: float(np.interp(s, p[:, 0], p[:, 1]))


def ends():
	# The two ends' teeth, starboard, from the middle line out, each parted at the fold: (front, aft) as [aft, out]
	out = []
	for name in ("front", "aft"):
		p = np.array(FACTS[name], float)
		p = p[np.argsort(p[:, 1])]
		fold = FACTS["fold"]
		if np.abs(p[:, 1] - fold).min() > 0.006:
			p = np.vstack([p, [np.interp(fold, p[:, 1], p[:, 0]), fold]])
			p = p[np.argsort(p[:, 1])]
		else:
			p[np.abs(p[:, 1] - fold).argmin(), 1] = fold
		out.append(p)
	return out


def axis(under, front, aft):
	# The line a door turns about: straight, under the belly's bowed edge and touching it, so that no part of the leaf turns
	# into the skin outside it. Its goosenecks carry it there; the room left at the ends is the least a straight line leaves
	s = np.linspace(front[0], aft[0], 40)
	z = np.interp(s, [front[0], aft[0]], [front[1], aft[1]])
	h = np.array([under(*p) for p in zip(s, z)])
	slope = min(np.linspace(-0.1, 0.1, 2001), key=lambda m: np.ptp(h - m * s))
	low = (h - slope * s).min() - 0.002
	return tuple(np.array([p[0], low + slope * p[0], p[1]]) for p in (front, aft))


def plan(points, side=1):
	return np.array([[s, 0.0, z * side] for s, z in points])


def build(body):
	front, aft = ends()
	near, far = stretch(body, [6.9, -1.4, -1.35], [12.4, -0.35, 1.35])
	own = np.array([f in SKINS for f in near.finishes])
	floor = Cast(mesh.chosen(near, lambda middle, normal: own & (normal[:, 2] < -0.15))[0], UP)
	under = lambda s, z: float(floor.on([s, 0, z])[0][0, 1])
	room_ = lambda q: (q[:, 1] < -0.4) & (q[:, 0] > 7.0) & (q[:, 0] < 12.3)
	panels = {}
	for side, sign in (("left", -1), ("right", 1)):
		panels[side], near = bitten(near, plan([*front, *aft[::-1]], sign), UP, room_, 0.0, 0.5)
	body.__dict__.update(mesh.joining(far, mesh.stitched(mesh.cleaned(near))).__dict__)
	lipped(body, list(panels.values()), "bay", UP)
	rigs = []
	for side, sign in (("left", -1), ("right", 1)):
		room(body, side, sign, under, front, aft)
		rigs.append(doors(panels[side], side, sign, under, front, aft))
	return rigs


def room(body, side, sign, under, front, aft):
	# Half the bay: a shelf inside the skin where the doors' teeth close, the deep box between, its frames, runs and racks
	r = FACTS["room"]
	roof, beam, walled = line(r["roof"]), r["beam"], line(r["wall"])
	side_ = line([front[-1], aft[-1]])                             # the door's hinge line, which the shelf reaches just past
	first, last, start, stop = r["shelf"][0], r["shelf"][1], r["box"][0], r["box"][1]
	sill = 0.036
	sections = []

	def section(s, deep, rise=sill):
		edge, wall = side_(s) + r["edge"], walled(s)
		rim = under(s, edge) + LIP * 0.6
		if deep:                                                      # the shelf stands over the outer leaf's ribs
			t, k, h = roof(s), 0.035, under(s, 1.0) + r["rise"]
			low = under(s, 0.0) + 0.055
			ring = [[s, low, 0.0], [s, low + 1e-4, beam], [s, t - k, beam], [s, t, beam + k], [s, t, wall - k], [s, t - k, wall], [s, h, wall], [s, h, edge - 0.036], [s, rim, edge]]
		else:
			outs = [0.0, beam, beam + 0.01, 0.30, 0.60, wall - 0.01, wall, edge - 0.036, edge]
			ring = [[s, under(s, z) + (LIP * 0.6 if z == edge else rise), z] for z in outs]
		sections.append(ring)

	section(first, False, LIP * 0.6)                                  # down to the skin at either end, past the teeth
	for s in np.linspace(first + 0.02, start - 1e-3, 4):
		section(s, False)
	for s in np.unique(np.concatenate([[start, stop], np.arange(start + 0.2, stop, 0.24)])):
		section(s, True)
	for s in np.linspace(stop + 1e-3, last - 0.02, 4):
		section(s, False)
	section(last, False, LIP * 0.6)
	tray(body, f"bay.{side}", sections, "well", sign, ends=False)
	make = Maker(body, sign)
	for s in np.arange(start + 0.14, stop - 0.05, 0.20):         # frames over the roof and down both walls
		t, wall = roof(s), walled(s)
		make.block("frame", [s, t - 0.004, (beam + wall) / 2], [0.007, 0, 0], [0, 0.008, 0], [0, 0, (wall - beam) / 2 - 0.004], "well", 0.002)
		for z, k in ((wall, -0.006), (beam, 0.001)):
			foot = under(s, 1.0) + r["rise"] + 0.03 if z == wall else under(s, z) + 0.08
			make.block("frame", [s, (t + foot) / 2, z + k], [0.007, 0, 0], [0, (t - foot) / 2, 0], [0, 0, 0.010], "well", 0.002)
	long = lambda s0, s1, drop, z: [[s, roof(s) - drop, z if z > 0 else walled(s) + z] for s in np.linspace(s0, s1, 24)]      # z below nought: in from the wall
	for z, drop, radius, wear in ((0.066, 0.016, 0.010, "metal"), (0.090, 0.014, 0.008, "metal"), (0.335, 0.016, 0.010, "dark"), (0.358, 0.014, 0.008, "yellow"), (0.632, 0.016, 0.010, "dark"), (-0.017, 0.09, 0.012, "dark"), (-0.017, 0.125, 0.008, "orange")):
		make.tube("run", long(start + 0.08, stop - 0.06, drop, z), radius, wear, sides=8)
	for s in np.arange(start + 0.45, stop - 0.2, 0.60):
		for z in (0.345, 0.632):
			make.block("clip", [s, roof(s) - 0.008, z], [0.012, 0, 0], [0, 0.013, 0], [0, 0, 0.030], "well", 0.003)
	for s, z, size, wear in ((start + 0.10, 0.345, (0.05, 0.05, 0.05), "dark"), (start + 0.10, 0.63, (0.05, 0.05, 0.05), "metal"), (stop - 0.10, 0.345, (0.05, 0.045, 0.05), "metal"), (stop - 0.12, 0.63, (0.07, 0.045, 0.045), "dark")):
		make.block("unit", [s, roof(s) - 0.055, z], [size[0], 0, 0], [0, size[1], 0], [0, 0, size[2]], wear, 0.008)
	# a rack over each missile: a deep beam, its two pairs of feet on the missile's back, its plug and lead
	m = FACTS["missiles"]
	lugs = SHOES["pl15"]["shoes"]
	nose = m["from"]
	middle = nose + sum(lugs) / 2
	for z, up in zip(m["out"], m["up"]):
		low, half = up + m["radius"] + 0.004, m["rack"] / 2
		tops = [min(roof(s) for s in np.linspace(middle - half, middle + half, 9)) - 0.002] * 4
		ring = []
		for s, share in ((middle - half, 0.35), (middle - half + 0.10, 1.0), (middle + half - 0.10, 1.0), (middle + half, 0.35)):
			t = tops[0]
			b = t - (t - low - 0.030) * share
			ring.append([[s, t, z - 0.040], [s, t, z + 0.040], [s, b + 0.010, z + 0.040], [s, b, z + 0.030], [s, b, z - 0.030], [s, b + 0.010, z - 0.040]])
		make.rings("rack", ring, "green", smooth=False)
		for s in (middle - 0.52, middle - 0.26, middle + 0.26, middle + 0.52):
			for way in (-1, 1):
				make.block("foot", [s, low + 0.022, z + way * 0.046], [0.020, 0, 0], [0, 0.020, way * 0.012], [0, 0.005, way * -0.009], "dark", 0.003)
		for s in (nose + lugs[0], nose + lugs[1]):
			make.block("hook", [s, low + 0.018, z], [0.026, 0, 0], [0, 0.018, 0], [0, 0, 0.010], "metal", 0.003)
		make.block("plate", [middle, (tops[0] + low) / 2 + 0.012, z + 0.0405], [0.16, 0, 0], [0, 0.022, 0], [0, 0, 0.0015], "metal", 0.001)
		make.tube("lead", [[middle - half + 0.05, tops[0] - 0.020, z], [middle - half - 0.05, tops[0] - 0.030, z + 0.02], [middle - half - 0.13, tops[0] - 0.012, z + 0.06]], 0.008, "dark", sides=8)


def doors(panel, side, sign, under, front, aft):
	# One door: its outer leaf hinged on the belly's edge, and the inner one on the outer's free edge, turning in as the outer
	# goes down, with a strut between the two
	flip, fold = np.array([1, 1, sign]), FACTS["fold"]
	rig = Rig(sign)
	first, second = (math.radians(FACTS["angle"][k]) for k in ("outer", "inner"))
	at = lambda p, up: np.array([p[0], under(*p) + up, p[1]])
	k = int(np.abs(front[:, 1] - fold).argmin()), int(np.abs(aft[:, 1] - fold).argmin())
	hinge = axis(under, front[-1], aft[-1])
	bend = at(front[k[0]], 0.020), at(aft[k[1]], 0.020)            # the leaves fold about their insides
	way = unit(hinge[1] - hinge[0])
	outer, inner = [*front[k[0]:], *aft[k[1]:][::-1]], [*front[: k[0] + 1], *aft[: k[1] + 1][::-1]]
	down = first * (1 if (turning(way, 0.3, hinge[0])[0] @ (bend[0] - hinge[0]))[1] < (bend[0] - hinge[0])[1] else -1)
	name, own, drive = f"door_bay_{side}", f"door_bay_{side}_inner", f"bay.{side}"
	spot = lambda s, z: [s, 0.0, z]
	stations = np.arange(7.72, 11.75, 0.40)

	make = rig.add(name, None, way, hinge[0], 0.0, drive, [[0, 0], [1, down]])
	rig.parts[name].__dict__.update(leaf(panel, plan(outer, sign), UP, f"bay.outer.{side}").__dict__)
	draw = Ribs(make, Cast(panel, UP), flip)
	for z, h in ((1.02, 0.024), (0.80, 0.013), (0.58, 0.013), (0.365, 0.016)):
		draw.line("stringer", [spot(s, z) for s in np.linspace(7.52, 11.76, 24)], h)
	for s in stations:
		draw.line("rib", [spot(s, z) for z in np.linspace(1.05, 0.37, 11)], np.concatenate([[0.036, 0.028], np.full(9, 0.017)]))
	for s in (7.52, 11.76):
		draw.line("rib", [spot(s, z) for z in np.linspace(0.96, 0.37, 9)], 0.028)
	for s in FACTS["brackets"]:                       # its hinges: arms from the door's inside to a pin just within the belly's edge, where p23 shows nothing outside
		p, out = draw.cast([spot(s, 1.05), spot(s, 0.86)])
		pin = hinge[0] + way * (s - hinge[0][0]) / way[0]
		for off in (-0.026, 0.026):
			curve = np.array([p[1] - out[1] * 0.014, p[0] - out[0] * 0.030, pin + [0, 0.052, -0.080], pin + [0, 0.046, -0.050]])
			curve[:, 0] = s + off
			make.tube("hinge", curve, [0.010, 0.014, 0.014, 0.012], "well", sides=8)
		end = pin + [0, 0.046, -0.050]
		make.turned("pin", end, way, [(-0.040, 0.010), (0.040, 0.010)], "chrome", sides=12)

	make = rig.add(own, name, way, bend[0], 0.0, drive, [[0, 0], [1, -second * np.sign(down)]])
	rig.parts[own].__dict__.update(leaf(panel, plan(inner, sign), UP, f"bay.inner.{side}").__dict__)
	draw = Ribs(make, Cast(panel, UP), flip)
	for z in (0.045, 0.300):
		draw.line("stringer", [spot(s, z) for s in np.linspace(7.60, 11.80, 24)], 0.013)
	for s in stations:
		draw.line("rib", [spot(s, z) for z in np.linspace(0.05, 0.295, 7)], 0.015)
	for s in FACTS["latches"]:                        # hooks to port, the plates they catch to starboard
		p, out = draw.cast([spot(s, 0.030)])
		if side == "left":
			make.block("hook", p[0] - out[0] * 0.030 + [0, 0, -0.012], [0.020, 0, 0], [0, 0.010, 0], [0, 0, 0.024], "metal", 0.004)
		else:
			make.block("catch", p[0] - out[0] * 0.024 + [0, 0, 0.020], [0.030, 0, 0], [0, 0.008, 0], [0, 0, 0.018], "metal", 0.003)
	return rig
