# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The weapon bays: the main one's two folding doors under the belly, and a bay in either side with its door and the rail
# that swings a missile out past it. Places are in the facts' frame, starboard ones carried to port. numpy only.
import math

import numpy as np

import airframe as shape
import mesh
from gear import Rig
from shapes import Maker, turning
from wells import SKINS, UP, Cast, Ribs, bitten, ground, leaf, lipped, stretch, tray, unit

FACTS = shape.FACTS["bays"]
ALONG = np.array([1.0, 0, 0])
DEEP = 0.026           # how deep the skin is where it is cut: a door and what lies behind its edge
SEAT = 0.022           # what lies behind a shut door starts here


def line(points):
	p = np.array(points, float)
	return lambda s: float(np.interp(s, p[:, 0], p[:, 1]))


def edge(points):
	# How far aft a door's end stands at a distance out
	p = np.array(points, float)
	return lambda z: float(np.interp(z, p[:, 1], p[:, 0]))


def plan(points, side=1):
	return np.array([[s, 0.0, z * side] for s, z in points])


def cut(body, low, high, outlines, way, away):
	# The body's skin parted by outlines within a box: (what each takes out, the skin before the cut)
	near, far = stretch(body, low, high)
	own = np.array([f in SKINS for f in near.finishes])
	whole, _ = mesh.chosen(near, lambda middle, normal: own)
	room = lambda q: ((q > np.asarray(low) - 0.05) & (q < np.asarray(high) + 0.05)).all(1)
	out = []
	for o in outlines:
		panel, near = bitten(near, o, way, room, 0.0, away)
		out.append(panel)
	body.__dict__.update(mesh.joining(far, mesh.stitched(mesh.cleaned(near))).__dict__)
	return out, whole


# --- the main bay -------------------------------------------------------------
def main(body):
	f, r = FACTS["main"], FACTS["room"]
	front, aft = f["front"], f["aft"]
	mirrored = lambda p: [[s, -z] for s, z in p]
	outline = mirrored(front[:0:-1]) + front + aft[::-1] + mirrored(aft[1:])
	(panel,), whole = cut(body, [7.4, -1.4, -1.35], [13.2, -0.7, 1.35], [plan(outline)], UP, 0.5)
	lipped(body, [panel], "bay.main", UP, deep=DEEP)
	floor = Cast(mesh.chosen(whole, lambda middle, normal: normal[:, 2] < -0.3)[0], UP)
	under = lambda s, z: float(floor.on([s, 0, z])[0][0, 1])
	rigs = []
	for side, sign in (("left", -1), ("right", 1)):
		room(body, side, sign, under)
		rigs.append(doors(panel, side, sign, under))
	return rigs


def room(body, side, sign, under):
	# One half of the bay: its lining, the box at its front, the ramp behind it, and what stands inside
	f, r = FACTS["main"], FACTS["room"]
	roof, edge_ = line(r["roof"]), r["wall"]
	first, box, back, beam = r["shelf"], r["box"], r["back"], r["beam"]
	(a, b), (c, d) = f["front"][:2], f["front"][-2:]
	near = lambda s: max(beam, b[1] * (a[0] - s) / (a[0] - b[0]))                       # the opening narrows to its front corners
	far = lambda s: min(edge_, c[1] + (d[1] - c[1]) * (s - c[0]) / (d[0] - c[0]))
	sections = []

	def section(s, top, foot=None, deep=0.05):       # foot: how high over the skin it starts, where a ramp has risen to it; deep: the channel along the middle beam
		z0, z1 = near(s), far(s)
		h0, h1, m = under(s, z0), under(s, z1), under(s, 0.0)
		e = min(0.03, (z1 - z0) / 6, max(top - h1, 0.02) / 4)
		h1 += foot or SEAT
		m = min(m + (foot or 0.050), top - e - 0.004)
		middle_ = [[s, m, z0 - 0.012], [s, m + deep, z0 - 0.014], [s, m + deep, 0.0]] if deep else [[s, m - 1e-4 * k, z0 * (1 - k / 3)] for k in (1, 2, 3)]
		sections.append([[s, h1, z1 + 0.013], [s, h1 + 1e-4, z1], [s, top - e, z1], [s, top, z1 - e], [s, top, z0 + e], [s, top - e, z0], [s, m, z0], *middle_])

	middle = under(first, 0.5)
	for s, up in ((first, 0.080), (first + 0.03, 0.085), (first + 0.09, 0.09), (first + 0.11, 0.095), (8.02, 0.14), (box - 1e-4, 0.20)):
		section(s, middle + up, None, 0.05 if s > first else 0.0)
	for s in np.unique(np.concatenate([np.arange(box, back, 0.25), [8.6, 9.2, back - 1e-4]])):
		section(s, roof(s))
	section(back, roof(back), r["ramp"], 0.0)
	tray(body, f"bay.main.{side}", sections, "well", sign)
	make = Maker(body, sign)
	# the shelf the doors' teeth close on, bare yellow, and the ramp behind, pleated from tooth to straight edge
	teeth = [[first, b[1] * (a[0] - first) / (a[0] - b[0])], *f["front"][1:-1], [first, c[1] + (d[1] - c[1]) * (first - c[0]) / (d[0] - c[0])]]
	low = np.array([[s, under(s, z) + SEAT, z] for s, z in teeth])
	make.slab("shelf", np.array([low, low + [0, 0.012, 0]]), "yellow")
	run = [[back, edge_], *f["aft"][::-1]]
	low = np.array([[s, under(s, z) + SEAT, z] for s, z in run])
	foot = under(back, 0.0), under(back, edge_)                   # its head lies along the bulkhead's own foot
	high = np.array([[back, float(np.interp(z, [near(back), edge_], foot)) + r["ramp"], z] for s, z in run])
	mesh.loft(body, f"bay.ramp.{side}", make.place(np.array([low, high])), "well", inside=make.place(np.array([12.5, 1.0, 0.5])), smooth=False)
	# the box at its front: a beam across, five cells and a second beam
	z0, z1 = 0.13, 0.95
	h = max(under(first, z) for z in (z0, 0.3, 0.5, 0.7, z1)) + 0.036             # clear of the shut doors under it
	make.block("beam", [first + 0.012, h + 0.02, (z0 + z1) / 2], [0.016, 0, 0], [0, 0.022, 0], [0, 0, (z1 - z0) / 2], "well", 0.003)
	make.block("beam", [box - 0.012, h + 0.03, (beam + edge_) / 2], [0.018, 0, 0], [0, 0.035, 0], [0, 0, (edge_ - beam) / 2 - 0.002], "well", 0.004)
	for z in np.linspace(z0, z1, 6):
		make.block("cell", [first + 0.06, h + 0.022, z], [0.05, 0, 0], [0, 0.018, 0], [0, 0, 0.006], "well", 0.002)
	# frames over the roof and down both walls
	for s in np.arange(box + 0.16, back - 0.05, 0.19):
		t = roof(s)
		make.block("frame", [s, t - 0.024, (beam + edge_) / 2], [0.007, 0, 0], [0, 0.026, 0], [0, 0, (edge_ - beam) / 2 - 0.004], "well", 0.002)
		foot = under(s, edge_) + 0.05
		if min(abs(s - q) for q in f["brackets"]) > 0.06:           # none where a door's hinge stands
			make.block("frame", [s, (t + foot) / 2, edge_ - 0.014], [0.007, 0, 0], [0, (t - foot) / 2, 0], [0, 0, 0.016], "well", 0.002)
		foot = under(s, 0.0) + 0.05
		make.block("frame", [s, (t + foot) / 2, beam + 0.008], [0.007, 0, 0], [0, (t - foot) / 2, 0], [0, 0, 0.010], "well", 0.002)
	long = lambda s0, s1, h, z: [[s, min(h, roof(s) - 0.055), z] for s in np.linspace(s0, s1, 12)]
	for z, h, radius, wear in ((0.115, -0.47, 0.011, "metal"), (0.150, -0.47, 0.008, "metal"), (0.540, -0.47, 0.012, "dark"), (0.575, -0.475, 0.009, "dark"), (0.990, -0.47, 0.013, "dark"), (1.030, -0.485, 0.008, "orange")):
		make.tube("run", long(box + 0.1, back - 0.05, h, z), radius, wear, sides=8)
	for s in np.arange(8.7, 12.2, 0.55):
		make.block("clip", [s, roof(s) - 0.06, 0.558], [0.012, 0, 0], [0, 0.020, 0], [0, 0, 0.036], "well", 0.003)
	for s0, s1 in ((8.98, 10.22), (10.84, 12.02)):      # slotted channels between the missiles, black plugs and boxes on them
		t = roof((s0 + s1) / 2) - 0.105
		make.block("channel", [(s0 + s1) / 2, t, 0.54], [(s1 - s0) / 2, 0, 0], [0, 0.028, 0], [0, 0, 0.040], "well", 0.004)
		for s in np.arange(s0 + 0.10, s1 - 0.04, 0.14):
			make.block("slot", [s, t - 0.0285, 0.54], [0.034, 0, 0], [0, 0.002, 0], [0, 0, 0.018], "dark", 0.0008)
		make.block("unit", [s1 + 0.09, t + 0.01, 0.54], [0.060, 0, 0], [0, 0.040, 0], [0, 0, 0.045], "dark", 0.005)
	for s in (8.55, 10.10, 11.60, 12.10):                 # lugs across the middle beam's channel
		make.block("lug", [s, under(s, 0.0) + 0.052, 0.0165], [0.028, 0, 0], [0, 0.022, 0], [0, 0, 0.0165], "well", 0.003)
	for s, z in ((8.45, 0.20), (8.45, 0.72), (9.02, 0.92), (10.52, 0.19), (11.72, 0.92)):
		make.block("unit", [s, roof(s) - 0.055, z], [0.050, 0, 0], [0, 0.050, 0], [0, 0, 0.032], "dark", 0.005)
	# a launcher over each missile, its feet on the missile's back
	m = r["missiles"]
	for z in m["out"]:
		top, low = -0.40, m["up"] + 0.1015
		make.block("launcher", [10.42, (top + low) / 2 + 0.022, z], [1.02, 0, 0], [0, (top - low) / 2 - 0.022, 0], [0, 0, 0.042], "metal", 0.012)
		for s in (9.62, 9.98, 10.86, 11.22):
			for way in (-1, 1):
				make.block("foot", [s, low + 0.030, z + way * 0.052], [0.020, 0, 0], [0, 0.026, way * 0.016], [0, 0.006, way * -0.010], "dark", 0.003)
		make.turned("plug", [9.30, (top + low) / 2 + 0.01, z], ALONG, [(0, 0.026), (0.06, 0.026), (0.075, 0.018), (0.10, 0.018)], "dark", sides=12)
		make.tube("lead", [[9.29, (top + low) / 2 + 0.01, z], [9.22, -0.46, z + 0.03], [9.16, -0.44, z + 0.10], [9.13, -0.425, z + 0.18]], 0.009, "dark", sides=8)


def doors(panel, side, sign, under):
	# One door: its outer leaf on the belly's edge, the inner one on it, and the rods that hold the inner one level
	f = FACTS["main"]
	flip = np.array([1, 1, sign])
	front, aft = f["front"], f["aft"]
	rig, angle = Rig(sign), math.radians(f["angle"])
	at = lambda s, z, up: np.array([s, under(s, z) + up, z])
	fold = front[2][1]
	hinge = at(front[-1][0], f["hinge"], 0.0), at(aft[-1][0], f["hinge"], 0.0)         # on the skin itself, so that its edge turns away from the belly
	bend = at(front[2][0], fold, 0.023), at(aft[2][0], fold, 0.023)            # and the leaves fold about their insides
	way = unit(hinge[1] - hinge[0])
	name, own, link = f"bay_main_door_{side}", f"bay_main_leaf_{side}", f"bay_main_rod_{side}"
	make = rig.add(name, None, way, hinge[0], 0.0, "bay.main", [[0, 0], [1, -angle]])
	outer, inner = front[2:] + aft[:1:-1], front[:3] + aft[2::-1]
	rig.parts[name].__dict__.update(leaf(panel, plan(outer, sign), UP, f"bay.outer.{side}").__dict__)
	draw = Ribs(make, Cast(panel, UP), flip)
	spot = lambda s, z: [s, 0.0, z]
	along = np.linspace(8.15, 12.40, 24)
	for z, h in ((1.05, 0.020), (0.86, 0.018), (0.64, 0.018), (0.452, 0.026)):
		draw.line("stringer", [spot(s, z) for s in along], h)
	for s in f["ribs"]:
		draw.line("rib", [spot(s, z) for z in np.linspace(1.055, 0.455, 11)], np.linspace(0.045, 0.026, 11))
	for s in f["brackets"]:                        # its hinges: a pair of cheeks down the door from the pin
		p, out = draw.cast([spot(s, 1.02), spot(s, 0.80)])
		pin = hinge[0] + (hinge[1] - hinge[0]) * (s - hinge[0][0]) / (hinge[1][0] - hinge[0][0]) + [0, 0.046, -0.046]
		for k in (-0.030, 0.030):
			plate = np.array([p[0] - out[0] * 0.012, p[1] - out[1] * 0.012, p[1] - out[1] * 0.045, p[0] - out[0] * 0.075, pin + [0, 0.014, 0.0], pin + [0, -0.030, 0.026]]) + [k, 0, 0]
			make.slab("hinge", np.array([plate - [0.006, 0, 0], plate + [0.006, 0, 0]]), "well")
		make.turned("pin", pin, way, [(-0.045, 0.011), (0.045, 0.011)], "chrome", sides=12)

	make = rig.add(own, name, way, bend[0], 0.0, "bay.main", [[0, 0], [1, angle]])
	rig.parts[own].__dict__.update(leaf(panel, plan(inner, sign), UP, f"bay.inner.{side}").__dict__)
	draw = Ribs(make, Cast(panel, UP), flip)
	for z in (0.045, 0.322):
		draw.line("stringer", [spot(s, z) for s in np.linspace(8.15, 12.45, 24)], 0.018)
	for s in f["ribs"]:
		draw.line("rib", [spot(s, z) for z in np.linspace(0.05, 0.32, 7)], 0.022)
	for s in f["latches"]:                         # hooks to port, the plates they catch to starboard
		p, out = draw.cast([spot(s, 0.03)])
		if side == "left":
			make.block("hook", p[0] - out[0] * 0.034 + [0, 0, -0.022], [0.020, 0, 0], [0, 0.010, 0], [0, 0, 0.034], "metal", 0.004)
		else:
			make.block("catch", p[0] - out[0] * 0.026 + [0, 0, 0.020], [0.030, 0, 0], [0, 0.008, 0], [0, 0, 0.024], "metal", 0.003)

	# rods beside the outer leaf, as long as it is wide: the inner leaf stays level all the way
	off = np.array([0, 0.070, -0.19])
	make = rig.add(link, None, way, hinge[0] + off, 0.0, "bay.main", [[0, 0], [1, -angle]])
	lugs = Maker(rig.parts[own], sign, rig.stow[own])
	reach = bend[0] - hinge[0]
	reach = reach - way * (reach @ way)
	for s in (8.36, 9.70, 11.43):
		a = hinge[0] + off + way * (s - hinge[0][0]) / way[0]
		b = a + reach
		make.turned("rod", a, b - a, [(0, 0.008), (0.05, 0.012), (np.linalg.norm(reach) - 0.05, 0.012), (np.linalg.norm(reach), 0.008)], "well", sides=10)
		for c in (a, b):
			make.turned("eye", c, way, [(-0.010, 0.018), (0.010, 0.018)], "well", sides=12)
		for k in (-0.018, 0.018):
			p, out = draw.cast([[b[0] + k, 0, b[2]]])
			lugs.block("lug", (p[0] + [b[0] + k, b[1], b[2]]) / 2, [0.005, 0, 0], [0, (b[1] - p[0][1]) / 2 + 0.012, 0], [0, 0, 0.018], "well", 0.002)
	return rig


# --- a side bay ---------------------------------------------------------------
def side(body, name, sign):
	import parts
	f, r, k = FACTS["side"], FACTS["rail"], FACTS["pocket"]
	flip = np.array([1, 1, sign])
	outline, covers = np.array(f["outline"], float), [np.array(c, float) for c in f["covers"]]
	top, aft, point, low, fore, tip = outline
	run = unit(aft - top)
	up = unit((top - fore) - run * ((top - fore) @ run))
	way = unit(np.cross(run, up))
	way = way * -np.sign(way[2])                                       # looking in
	lows, highs = np.array([7.5, -0.95, 1.2]), np.array([11.3, 0.15, 2.05])
	if sign < 0:
		lows[2], highs[2] = -2.05, -1.2
	(panel,), whole = cut(body, lows, highs, [outline * flip], way * flip, 0.5)
	lipped(body, [panel], f"bay.{name}", way * flip, deep=DEEP)
	cast = Cast(mesh.chosen(whole, lambda middle, normal: normal[:, 1] * -sign > 0.2)[0], way * flip)
	skin = lambda p: tuple(v * flip for v in cast.on(np.asarray(p, float) * flip))
	ring = lambda chain: (lambda s: np.array([np.interp(s, chain[:, 0], chain[:, i]) for i in (1, 2)]))
	under, over = ring(np.array([tip, fore, low, point])), ring(np.array([tip, top, aft, point]))
	floor, inner, shoulder, roof = line(k["floor"]), line(k["inner"]), line(k["shoulder"]), line(k["top"])
	_, wall = ground(parts.skins()[1], 51)

	def head(s, t, q):                    # its roof's outer end, down the skin's inside where that is hollow, and a corner by the skin over the door: the fins' tips swing up past it, and the door's straps lie in it
		at = q[1] + 0.045
		a, b = np.array([s, t, wall(s, t) - 0.045]), np.array([s, at, wall(s, at) - 0.006])
		between = [a + (b - a) * k for k in (0.2, 0.4, 0.6, 0.8)]
		return [a, *([s, u, min(z, wall(s, u) - 0.006 - 0.039 * (u - at) / (t - at))] for _, u, z in between), b]

	sections = []
	for s in np.unique(np.concatenate([[7.74, 7.80, 7.83, 7.87, 7.94], np.arange(8.05, 11.0, 0.2), [8.85, 8.98, 10.87, 10.95, 11.0, 11.055]])):
		a, b = under(max(s, 7.83)), over(max(s, 7.83))
		(p, q), (o, w) = skin([[s, *a], [s, *b]])
		h, z, t = floor(s), inner(s), float(roof(s))
		p, q = p - o * SEAT, q - w * SEAT
		deep = min(h, p[1] - 0.05)
		sill = max(deep, r["pivot"][0] - 0.055)
		side_ = [[s, u, wall(s, u) - 0.003] for u in (p[1] - 0.02, *np.linspace(r["pivot"][0] + 0.045, sill, 4), *np.linspace(sill, deep, 3)[1:])]          # down the skin's own inside, which the arms' pivots stand close to
		sections.append([p, *side_, [s, deep, z + 0.02], [s, deep + 0.10, z], [s, t - 0.26, z], [s, t - 0.12, shoulder(s)], [s, t, z + 0.10], *head(s, t, q), q])
	tray(body, f"bay.{name}", sections, "well", sign)
	make = Maker(body, sign)
	for s in np.arange(8.25, 11.0, 0.24):
		z, h, t = inner(s), floor(s) + 0.10, float(roof(s))
		if 10.45 < s < 10.85 or min(abs(s - a) for a in r["arms"]) < 0.12:      # none where the fins' tips and the arms come nearest
			continue
		make.block("frame", [s, (t - 0.26 + h) / 2, z + 0.010], [0.007, 0, 0], [0, (t - 0.26 - h) / 2, 0], [0, 0, 0.014], "well", 0.002)
		make.block("frame", [s, t - 0.010, (z + 0.10 + 1.45) / 2], [0.007, 0, 0], [0, 0.014, 0], [0, 0, (1.45 - z - 0.10) / 2], "well", 0.002)
	for h, wear, radius in ((-0.02, "dark", 0.010), (-0.06, "metal", 0.007)):
		make.tube("run", [[s, h, max(shoulder(s), inner(s)) + (inner(s) + 0.10 - shoulder(s)) * (h - roof(s) + 0.12) / 0.12 + 0.030] for s in np.linspace(8.1, 10.95, 12)], radius, wear, sides=8)
	pivot = np.array([0.0, *r["pivot"]])
	make.turned("shaft", pivot + [9.02, 0, 0], ALONG, [(0, 0.016), (1.80, 0.016)], "chrome", sides=16)
	for s in (9.02, 9.55, 10.32, 10.82):
		near, far = pivot[2] - 0.056, min(pivot[2] - 0.004, min(wall(s + k, pivot[1] - 0.111) for k in (-0.018, 0.018)) - 0.004)      # its foot no further out than the bay's lining
		make.block("bearing", [s, pivot[1] - 0.045, (near + far) / 2], [0.018, 0, 0], [0, 0.066, 0], [0, 0, (far - near) / 2], "well", 0.005)

	rig = Rig(sign)
	door, rail = f"bay_{name}_door", f"bay_{name}_rail"
	angle = math.radians(f["angle"])
	axis_ = skin([top])[0][0] - way * f["proud"]
	make = rig.add(door, None, run, axis_, 0.0, f"bay.{name}.door", [[0, 0], [1, -angle]])
	notched = np.array([top, aft, point, *[c[i] for c in covers[2:]for i in (1, 0, 3)], *[c[i] for c in covers[1::-1] for i in (2, 1, 0, 3)], fore, tip])
	rig.parts[door].__dict__.update(leaf(panel, notched * flip, way * flip, f"bay.leaf.{name}").__dict__)
	draw = Ribs(make, Cast(panel, way * flip), flip)
	mix = lambda s, t: np.array([s, *(over(s) * (1 - t) + under(s) * t)])
	for t, h in ((0.07, 0.022), (0.40, 0.018), (0.70, 0.022)):
		draw.line("stringer", [mix(s, t) for s in np.linspace(8.0, 10.92, 20)], h)
	for s in (8.06, 8.40, 8.76, 9.44, 9.66, 10.32, 10.44):
		draw.line("rib", [mix(s, t) for t in np.linspace(0.08, 0.93, 9)], 0.026)
	for s in (9.165, 9.97):
		draw.line("rib", [mix(s, t) for t in np.linspace(0.08, 0.70, 7)], 0.026)
	for s in (8.40, 9.44, 10.44):                  # its hinges
		# curved straps about its axis, which slide out from behind the skin above as it opens
		c, turn_ = axis_ + run * (s - axis_[0]) / run[0], np.radians(np.linspace(27, 157, 18))
		ring = np.vstack([(c + far * (np.cos(turn_)[:, None] * -up + np.sin(turn_)[:, None] * way))[::k] for far, k in ((0.100, 1), (0.092, -1))])
		make.slab("strap", np.array([ring - run * 0.016, ring + run * 0.016]), "metal")

	arms, turn, pin = f"bay_{name}_arms", math.radians(r["angle"]), np.array([9.9, *r["pin"]])
	rock, share = shape.curved(r["rock"]), shape.curved(r["fold"])
	draw = rig.add(arms, None, ALONG, pivot + [9.9, 0, 0], -turn, f"bay.{name}.rail", [[0, -turn], [1, 0]])
	make = rig.add(rail, arms, ALONG, pin, -math.radians(float(rock(1.0))), f"bay.{name}.rail", [[u, -math.radians(float(rock(1 - u)))] for u in np.linspace(0, 1, 33)])
	out, tail = np.array(r["nose"], float), np.array(r["tail"], float)
	axis = lambda s: out + (tail - out) * (s - out[0]) / (tail[0] - out[0])
	u, v = np.array([0, 1, -1]) / math.sqrt(2), np.array([0, 1, 1]) / math.sqrt(2)
	near, half, full = r["radius"] + 0.016, r["width"] / 2, r["depth"]
	first, last = r["from"], r["to"]
	rings = []
	for s, deep, wide in ((first, 0.030, 0.3), (first + 0.05, 0.062, 0.62), (first + 0.12, 0.096, 0.86), (first + 0.22, 0.132, 1), (first + 0.34, 0.158, 1), (first + 0.48, full, 1), (last - 0.08, full, 1), (last, full - 0.03, 0.9)):
		c, w = axis(s) + u * near, half * wide
		e = min(0.022, deep / 3)
		rings.append([c + v * w, c + u * (deep - e) + v * w, c + u * deep + v * (w - e), c + u * deep - v * (w - e), c + u * (deep - e) - v * w, c - v * w])
	make.rings("rail", rings, "well", smooth=False)
	for s in r["round"]["shoes"]:                  # the shoes the missile's hangers ride in
		c = axis(out[0] + s + 0.045) + u * (near - 0.006)
		make.block("shoe", c, [0.055, 0, 0], u * 0.009, v * 0.030, "metal", 0.002)
	for s, wear in ((8.95, "dark"), (9.42, "metal"), (10.15, "dark")):
		for way_ in (-1, 1):
			make.block("cover", axis(s) + u * (near + 0.09) + v * way_ * half, [0.030, 0, 0], u * 0.024, v * 0.003, wear, 0.002)
	# the goosenecks: each two cheeks and a web, over the sill and down to the rail's pin, and a rib on to the hinge of the plate that fills the door's notch
	polar = np.array(r["path"], float)
	round_ = lambda far, at: np.array([r["pivot"][0] + far * math.cos(math.radians(at)), r["pivot"][1] + far * math.sin(math.radians(at))])
	t = np.linspace(0, len(polar) - 1, 25)
	far, at, half = (np.interp(t, np.arange(len(polar)), v) for v in (*polar.T, r["thick"]))
	path = np.array([round_(*p) for p in zip(far, at)])
	step = np.gradient(path, axis=0)
	square = np.stack([-step[:, 1], step[:, 0]], -1) / np.linalg.norm(step, axis=1)[:, None]            # towards the pivot
	outer = path - square * half[:, None]
	near_ = path + square * half[:, None]
	own = mesh.Part()
	out_of = turning(ALONG, turn, pivot + [9.9, 0, 0])              # from shut to out
	hinge = out_of[0] @ np.array([9.9, *r["hinge"]]) + out_of[1]
	fold = turn - math.radians(r["plates"])
	plates = f"bay_{name}_plates"
	rig.add(plates, arms, ALONG, hinge, fold, f"bay.{name}.rail", [[u, fold * (1 - float(share(u)))] for u in np.linspace(0, 1, 33)])
	for s, stay, half_, cover in zip(r["arms"], r["stays"], r["half"], covers):
		def plate(name_, ring, middle, wide, finish):
			made = np.column_stack([np.full(len(ring), middle), ring])
			draw.slab(name_, np.array([made - [wide, 0, 0], made + [wide, 0, 0]]), finish)
		whole = np.vstack([outer, near_[::-1]])
		for k_ in (-0.070, 0.070):
			plate("arm", whole, s + k_, 0.022, "yellow")
		plate("web", np.vstack([outer - square * -0.012, near_[::-1]]), s, 0.050, "yellow")
		face = outer[13:19] + square[13:19] * 0.012            # its window, on the side seen from below
		plate("window", np.vstack([face - square[13:19] * 0.0015, (face + square[13:19] * 0.004)[::-1]]), s, 0.034, "dark")
		draw.turned("hub", [s, *r["pivot"]], ALONG, [(-0.100, 0.031), (0.100, 0.031)], "metal", sides=18)
		draw.turned("pin", [s, *r["pin"]], ALONG, [(-0.105, 0.016), (0.105, 0.016)], "chrome", sides=14)
		piece = leaf(panel, cover * flip, way * flip, f"bay.cover.{name}.{len(own.faces)}", 0.012)
		own.__dict__.update(mesh.joining(own, piece).__dict__)
		foot = hinge[1:] - r["pivot"]
		end = math.degrees(math.atan2(foot[1], foot[0])) % 360
		sweep = np.linspace(100, end, 15)
		reach = np.interp(sweep, [100, end - 25, end], [r["stay"], r["stay"], float(np.hypot(*foot))])
		rib_ = np.array([round_(*p) for p in zip(reach, sweep)])
		out_ = np.array([round_(*p) for p in zip(reach + 0.012, sweep)])
		plate("stay", np.vstack([rib_, out_[::-1]]), stay, half_, "yellow")
		at = -r["hinge"][0]
		low, high = np.interp(at, -cover[[0, 3], 1], cover[[0, 3], 0]), np.interp(at, -cover[[1, 2], 1], cover[[1, 2], 0])      # the notch's edges where it lies shut
		draw.turned("barrel", [0, *hinge[1:]], ALONG, [(max(stay - half_, low + 0.008), 0.007), (min(stay + half_ + 0.02, high - 0.008), 0.007)], "metal", sides=10)
		if stay != s:                                              # the last one stands aft of the missile's fins
			draw.block("bridge", [(stay + s) / 2, *round_(r["stay"] + 0.006, 104)], [abs(stay - s) / 2 + 0.03, 0, 0], np.array([0, *(round_(1, 104) - r["pivot"])]) * 0.008, np.array([0, *(round_(1, 194) - r["pivot"])]) * 0.020, "yellow", 0.003)
	rig.parts[plates].__dict__.update(own.__dict__)
	return rig


def build(body):
	return [*main(body), side(body, "left", -1), side(body, "right", 1)]
