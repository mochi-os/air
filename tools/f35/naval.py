# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35C's landing gear, where it is not the A's (gear.py): the nose leg, with two wheels and a launch bar ahead of it, held by a ram
# behind that is its drag brace too and folds it forward; the door that ram lies over; and the main legs, upright and longer in their
# stroke. Places are facts.json `gear` as f35c.json gives it. As gear.py: solids where the legs stand on the ground, and the joints that
# move them. numpy only.
import numpy as np

import gear
from gear import AFT, DOWN, INCH, LINKS as SCISSORS, M, N, OUT, UP, at, eased, folded, ram, rams, smooth, swing, turned, tyre
from solids import angle, bar, beam, box, hose, plate, round_, tube, turning, unit

LINE, LOW = N["line"], -UP
flat = lambda p, y=0.0: np.array([p[0], y, p[1]], float)
on = lambda z, y=0.0, back=0.0: np.array([LINE + back, y, z], float)
TOP, LUG, HUB, FOOT = flat(N["layout"]["trunnion"]), np.array(N["lug"], float), np.array(N["hub"], float), np.array(N["layout"]["anchor"], float)
BAR, LINKS = N["bar"], {k: flat(v) for k, v in N["links"].items()}
SWING = np.radians(N["layout"]["swing"])
STEPS = np.linspace(0, 1, 41)


def swung(v):
	# The leg's turn about its trunnion, against its drive: 0 on the ground, forward and up to the bay
	return (1.0 if (turning(OUT, 0.1) @ LOW)[0] < 0 else -1.0) * SWING * (1 - eased(v))


def share(v):
	# How far open the ram's turn leaves the door over it, of its whole way
	place = lambda v: turning(OUT, swung(v)) @ (LUG - TOP) + TOP - FOOT
	return angle(place(0.0), place(v), OUT) / angle(place(0.0), place(1.0), OUT)


def rig(r):
	p, ext = "gear_nose_", N["extension"]
	r.add(p + "strut", TOP, OUT, "gear.nose", swung, steps=STEPS)
	r.add(p + "steering", on(-52), UP, "steering", lambda v: v, p + "strut", steps=(-np.pi, np.pi))
	r.add(p + "oleo", on(-55), UP, "oleo.nose", lambda v: v / INCH - ext, p + "steering", "slide", steps=(0, 1))
	r.add(p + "wheel", [HUB[0], 0, HUB[2]], OUT, "wheel.nose", lambda v: v, p + "oleo", steps=(-np.pi, np.pi))
	travel = np.linspace(0, (ext + 4) * INCH, 33)
	one, two, _ = folded(LINKS["upper"], LINKS["apex"], [LINKS["lower"] + UP * (v / INCH - ext) for v in np.concatenate([[ext * INCH], travel])], OUT)
	r.add(p + "link_upper", LINKS["upper"], OUT, "oleo.nose", smooth(one[1:], travel), p + "steering", steps=travel)
	r.add(p + "link", LINKS["apex"], OUT, "oleo.nose", smooth(two[1:], travel), p + "link_upper", steps=travel)
	# the launch bar: down to the shuttle on its own drive, and on down between the wheels as the leg goes up
	pivot, tip = flat(BAR["pivot"]), flat(BAR["tip"])
	way = 1.0 if (turning(OUT, 0.1) @ (tip - pivot) - (tip - pivot))[2] < 0 else -1.0
	r.add("launch_bar_fold", pivot, OUT, "gear.nose", lambda v: way * np.radians(BAR["fold"]) * eased((1 - v) / 0.6), p + "steering", steps=STEPS)
	r.add("launch_bar", pivot, OUT, "bar", lambda v: way * np.radians(BAR["down"]) * v, "launch_bar_fold")
	ends = [(r.matrix(p + "strut", {"gear.nose": v}) @ np.r_[LUG, 1])[:3] for v in np.concatenate([[1.0], STEPS])]
	ram(r, p, FOOT, LUG, OUT, "gear.nose", ends, STEPS, None)


def wheels():
	out = {"rubber": [], "white": [], "steel": [], "dark": []}
	radius, wide, r = (N["tyre"][k] for k in ("radius", "width", "rim"))
	for k in (-1, 1):
		c, d = HUB * [1, k, 1], OUT * k
		out["rubber"].append(tyre(c, OUT, radius, wide, r, (-1.8, -0.6, 0.6, 1.8), 56))
		out["white"] += [round_(c, d, [(0, 2.9), (0.75, 2.9), (0.85, 3.1), (1.35, 4.7), (1.6, 5.15), (2.65, 5.45), (3.0, 5.6), (3.05, 6.0), (2.85, r + 0.12), (1.8, r + 0.12), (0, r + 0.12)], 48),
			round_(c, -d, [(0, 2.4), (1.6, 2.4), (1.7, 4.6), (2.4, 5.4), (2.95, 5.6), (3.0, 6.0), (2.8, r + 0.12), (1.8, r + 0.12), (0, r + 0.12)], 48),
			round_(c + d * 0.6, d, [(0, 2.0), (1.9, 2.0), (2.05, 1.85), (2.1, 0.0)], 28)]
		out["steel"].append(round_(c + d * 2.6, d, [(0, 1.35), (1.15, 1.35), (1.3, 1.15), (1.3, 0.72), (0.4, 0.7), (0.4, 0.0)], 6))
		out["steel"] += [tube(c + d * 1.2 + q, c + d * 1.75 + q, 0.26, n=8) for t in np.radians(np.arange(0, 360, 40)) for q in [4.35 * (np.cos(t) * AFT + np.sin(t) * UP)]]
		out["dark"].append(turned(c, d, [(0.7, 2.05), (0.7, 2.85), (0.9, 2.85), (0.9, 2.05)], 32))
	return [(np.concatenate(v), f) for f, v in out.items()]


def lamp(middle):
	# The landing light on the leg: a square mount, a ring and a dish that looks ahead
	face = unit([-1.0, 0, -0.06])
	up = unit(np.cross(OUT, face))
	up = up if up[2] > 0 else -up
	mount = plate(middle - face * 0.2, OUT, up, [(-2.75, -2.75), (2.75, -2.75), (2.75, 2.75), (-2.75, 2.75)], 0.3, bevel=0.08)
	bezel = turned(middle, face, [(-0.1, 2.15), (0.45, 2.15), (0.6, 2.3), (0.45, 2.5), (-0.1, 2.5)], 36)
	dish = round_(middle - face * 1.6, face, [(-0.1, 0.0), (-0.1, 1.2), (0.6, 2.0), (1.55, 2.2), (1.7, 2.2), (0.75, 1.9), (0.1, 0.9), (0.05, 0.0)], 30)
	stay = [beam(middle - face * 1.4 + up * k * 1.6, on(middle[2] + 1.6 * k, middle[1] * 0.5, -2.6), OUT, [(0, 2.2, 0.7), (1, 2.8, 0.9)]) for k in (-1, 1)]
	return mount, bezel, dish, stay


def leg():
	out = {}
	pair = lambda f: [f(k) for k in (-1, 1)]
	# the cylinder, its collar, the arm behind it that takes the ram, and the steering gear ahead of it
	body = round_(on(-11.6, back=0.2), LOW, [(0, 2.2), (0.7, 3.1), (3.0, 3.4), (20.0, 3.4), (20.2, 3.62), (21.4, 3.62), (21.6, 3.4), (25.4, 3.4), (26.6, 4.35), (35.2, 4.35), (35.35, 4.8), (38.8, 4.8), (38.95, 4.3), (40.0, 4.3), (40.1, 4.5), (41.6, 4.5), (41.8, 4.1), (41.8, 0)], 40)
	head = [tube(TOP - OUT * 9.2, TOP + OUT * 9.2, 1.6, bevel=0.2), tube(TOP - OUT * 5.2, TOP + OUT * 5.2, 2.7, bevel=0.3), beam(TOP, on(-14.5), OUT, [(0, 9.6, 4.6), (1, 6.4, 5.0)], 0.7), *pair(lambda k: beam(TOP + OUT * 8.2 * k, on(-33, 3.0 * k, 1.0), AFT, [(0, 2.2, 2.4), (0.5, 1.7, 3.4), (1, 1.6, 4.4)]))]
	web = [(156.5, -38.6), (160.0, -39.8), (166.4, -45.0), (167.4, -47.0), (165.6, -49.4), (163.6, -49.0), (160.0, -47.4), (156.5, -47.6)]
	arm = [plate([0, 1.75 * k, 0], AFT, UP, web, 0.85, bevel=0.12) for k in (-1, 1)] + [plate([0, 0, 0], AFT, UP, [(157, -40.4), (160.4, -41.8), (163.0, -44.6), (162.4, -47.6), (157, -47.6)], 2.9)]
	keeper = [box(LUG + OUT * 2.95 * k - AFT * 1.3, AFT, UP, (0.7, 2.6, 0.4), 0.1) for k in (-1, 1)]
	knuckle = [turned(LUG + OUT * 1.75 * k, OUT, [(-0.75, 0.8), (-0.75, 2.1), (0.75, 2.1), (0.95, 1.9), (0.95, 0.8)] if k > 0 else [(-0.95, 0.8), (-0.95, 1.9), (-0.75, 2.1), (0.75, 2.1), (0.75, 0.8)], 32) for k in (-1, 1)]
	case = [box(on(-42.6, 0.9, -3.7), OUT, AFT, (9.0, 3.4, 7.4), 0.5), box(on(-39.6, 3.0, -4.2), OUT, AFT, (3.0, 3.0, 2.4), 0.3), box(on(-31.8, -0.65, -5.6), OUT, AFT, (3.7, 3.0, 5.8), 0.25), box(on(-31.6, -0.4, -3.4), OUT, AFT, (2.4, 2.4, 3.0), 0.2),
		round_([150.6, -0.4, -34.6], LOW, [(0, 1.3), (0.2, 1.8), (8.6, 1.8), (8.8, 2.1), (11.6, 2.1), (11.8, 1.5), (12.6, 1.5), (12.8, 1.0), (12.8, 0)], 28)]
	port = round_([150.9, 4.85, -35.4], LOW, [(0, 1.2), (0.15, 1.75), (4.6, 1.75), (4.8, 2.35), (11.6, 2.35), (11.8, 2.65), (12.6, 2.65), (12.7, 2.45), (15.0, 2.45), (15.2, 2.65), (15.8, 2.65), (15.9, 1.6), (15.9, 0)], 28)
	starboard = round_([150.6, -6.2, -32.6], LOW, [(0, 1.0), (0.15, 1.75), (8.6, 1.75), (8.8, 1.95), (10.0, 1.95), (10.2, 1.2), (11.0, 1.2), (11.2, 1.7), (12.4, 1.95), (13.8, 1.95), (14.7, 1.4), (14.9, 0)], 28)
	rods = [tube([151.2, 1.2, -33.2], [151.2, 1.2, -41], 0.75, bevel=0.1), tube([152.4, -2.6, -34], [152.4, -2.6, -41], 0.55, bevel=0.1), box(on(-36.6, 4.6, -3.2), OUT, AFT, (1.4, 3.0, 2.2), 0.2), box(on(-37.4, -5.0, -2.6), OUT, AFT, (1.6, 2.6, 2.6), 0.2)]
	mount, bezel, dish, stay = lamp(np.array(N["lamp"], float))
	pins = [tube(LUG - OUT * 3.35, LUG + OUT * 3.35, 0.85, bevel=0.15), *[tube([150.9 + 2.75 * np.cos(t), 4.85 + 2.75 * np.sin(t), z], [150.9 + 2.75 * np.cos(t), 4.85 + 2.75 * np.sin(t), z - 0.9], 0.24, n=8) for z in (-47.2, -50.7) for t in np.radians(np.arange(20, 380, 45))], *[tube(on(-43.2 + z, 5.3, b), on(-43.2 + z, 5.65, b), 0.42, n=10) for z, b in ((2.6, -4.8), (-2.2, -4.8), (2.6, -2.6), (-2.2, -2.6))]]
	studs = [tube(on(-50.3) + q, on(-50.9) + q, 0.24, n=8) for t in np.radians(np.arange(0, 360, 30)) for q in [4.52 * np.array([np.cos(t), np.sin(t), 0])]]
	ports = [tube(on(z, 4.0, b), on(z, r + 0.02, b), 0.55, n=14) for z, b, r in ((-48.0, -0.4, 4.78), (-47.9, 2.0, 4.38))] + [tube([148.6, -0.6, -33.0], [148.65, -0.6, -33.0], 0.5, n=16) + [-0.02, 0, 0]]
	black = [hose([on(-22, 1.8, 4.0), on(-30, 2.4, 3.9), on(-36.6, 3.4, 3.5), on(-39.6, 4.4, 2.2), on(-43.3, 4.5, 1.9), on(-46.2, 4.0, 3.4), on(-50.3, 3.9, 3.7), on(-52.8, 3.7, 3.6)], 0.34),
		*[hose([[150.2 + d, -6.7 - d, -23], [149.6 + d, -6.8 - d, -29.6], [149.2 + d, -4.4 - d * 0.6, -34.4 - d], [149.0 + d, -1.2, -35.9 - d], [149.6 + d, 1.4, -35.4 - d], [151.6, 2.6, -36.4 - d]], 0.42) for d in (0, 1.0)],
		hose([on(-24, -1.8, 3.9), on(-33, -2.6, 3.6), on(-37, -3.6, 3.0), on(-41, -4.4, 1.8), on(-46, -4.6, 1.8), on(-50.6, -4.5, 2.2)], 0.24), hose([on(-30, 2.6, -3.4), on(-35.6, 3.0, -5.8), on(-38.4, 2.6, -6.8), on(-41.0, 2.2, -6.6)], 0.24),
		hose([on(-28, -3.4, -3.4), on(-33.8, -4.0, -7.0), on(-41.4, -4.7, -7.4), on(-45.6, -4.0, -7.6), on(-49.6, -3.0, -5.4)], 0.22), hose([[149.7, 4.4, -34.2], [150.4, 3.4, -35.8], on(-37.4, 2.4, -3.8)], 0.18)]
	out["strut"] = [(np.concatenate([body, *head, *arm, *knuckle, *case, port, starboard, *rods, mount, *stay]), "white"), (np.concatenate([bezel, *keeper, *pins, *studs]), "steel"), (np.concatenate(ports), "dark"), (np.concatenate(black), "hose"), (dish, "chrome")]

	# what turns with the wheels: the swivel, the launch bar's bearing, its links and the drum that works them
	swivel = round_(on(-53.5), LOW, [(0, 3.4), (0.1, 4.35), (0.9, 4.35), (1.0, 4.55), (4.6, 4.55), (4.9, 4.35), (5.4, 4.35), (5.5, 4.95), (6.5, 4.95), (6.7, 4.6), (6.7, 1.9)], 36)
	pivot, U = flat(BAR["pivot"]), LINKS["upper"]
	bearing = [beam(on(-57.4, 3.1 * k, -2.0), pivot + OUT * 3.7 * k, OUT, [(0, 1.7, 4.6), (0.7, 1.5, 3.2), (1.18, 1.4, 2.2)], 0.3) for k in (-1, 1)]
	links = [plate([0, 5.05 * k, 0], AFT, UP, [(147.0, -54.9), (147.4, -54.4), (148.3, -54.3), (148.75, -54.8), (149.05, -57.6), (149.0, -60.5), (148.6, -61.0), (147.8, -61.1), (147.35, -60.6), (147.3, -57.6)], 0.45, bevel=0.1) for k in (-1, 1)]
	drum = np.array([165.2, 0, -55.0])
	barrel = round_(drum - OUT * 3.4, OUT, [(0, 1.8), (0.15, 2.5), (1.0, 2.5), (1.1, 2.8), (5.6, 2.8), (5.7, 2.5), (6.5, 2.5), (6.7, 2.2), (6.7, 1.1), (6.95, 1.0), (6.95, 0)], 32)
	carrier = [beam(on(-57.0, 1.9 * k, 3.4), drum + OUT * 1.9 * k - UP * 0.3, OUT, [(0, 1.1, 3.6), (0.5, 1.0, 2.8), (1, 1.0, 3.0)], 0.2) for k in (-1, 1)]
	crank = [beam(drum + OUT * 4.0 * k, [164.9, 4.0 * k, -52.2], OUT, [(-0.3, 0.6, 1.8), (0.5, 0.6, 1.5), (1.25, 0.6, 1.1)], 0.12) for k in (-1, 1)]
	draw = [q for k in (-1, 1) for q in (tube([148.4, 4.6 * k, -56.8], [164.9, 4.6 * k, -52.4], 0.36, n=12), tube([161.8, 4.6 * k, -53.23], [164.0, 4.6 * k, -52.64], 0.52, n=12), tube([149.3, 4.6 * k, -56.56], [151.4, 4.6 * k, -56.0], 0.5, n=12))]
	carrier += [round_(np.array([160.7, 0, -56.8]) + OUT * 3.0 * k, OUT * k, [(0, 1.5), (1.3, 1.5), (1.5, 1.3), (1.5, 0.7), (1.2, 0.6), (1.2, 0)], 20) for k in (-1, 1)] + [beam([160.7, 3.7 * k, -56.8], drum + OUT * 3.7 * k, OUT, [(0, 0.9, 2.6), (1, 0.9, 3.6)], 0.15) for k in (-1, 1)]
	ears = [beam(on(-56.4, 1.55 * k, 3.4), U + OUT * 1.55 * k, OUT, [(0, 0.8, 2.6), (1.3, 0.8, 1.6)]) for k in (-1, 1)]
	pins = [tube(pivot - OUT * 5.4, pivot + OUT * 5.4, 0.75, bevel=0.12), tube(U - OUT * 2.2, U + OUT * 2.2, 0.45, bevel=0.08), tube(drum - OUT * 4.4, drum + OUT * 4.4, 0.7, bevel=0.1), *[tube([164.9, 3.6 * k, -52.4], [164.9, 5.1 * k, -52.4], 0.4) for k in (-1, 1)], *[tube(drum + OUT * 3.1 + q, drum + OUT * 3.45 + q, 0.2, n=8) for t in np.radians(np.arange(0, 360, 36)) for q in [2.15 * (np.cos(t) * AFT + np.sin(t) * UP)]]]
	holes = [tube([s, 5.2 * k, z], [s, 5.32 * k, z], 0.32, n=12) for k in (-1, 1) for s, z in ((147.95, -55.4), (148.1, -57.0), (148.2, -60.0))]
	out["steering"] = [(np.concatenate([swivel, *bearing, *links, barrel, *carrier, *crank, *draw, *ears]), "white"), (np.concatenate(pins), "steel"), (np.concatenate(holes), "dark")]

	hub = np.array([HUB[0], 0, HUB[2]])
	crown = round_(on(-67.5), LOW, [(0, 1.75), (0.1, 2.3), (1.3, 2.35), (1.6, 2.6), (4.2, 2.6), (4.6, 2.2), (4.6, 0)], 32)
	yoke = beam(on(-69.6, 0, -0.6), hub, OUT, [(0, 4.4, 4.2), (1, 5.0, 4.0)], 0.8)
	axle = [tube(hub - OUT * 4.6, hub + OUT * 4.6, 2.0, bevel=0.2), tube(hub - OUT * (HUB[1] + 3.0), hub + OUT * (HUB[1] + 3.0), 1.25)]
	out["oleo"] = [(tube(on(-30), on(-68), 1.75, n=32), "chrome"), (np.concatenate([crown, yoke, *axle]), "white"), (np.concatenate([round_(on(-67.2), LOW, [(0, 1.76), (0, 1.95), (0.35, 1.95), (0.35, 1.76)], 28), *pair(lambda k: turned(hub, OUT * k, [(3.5, 2.0), (3.5, 2.45), (4.3, 2.45), (4.3, 2.0)], 28))]), "steel")]
	out["wheel"] = wheels()

	# the scissors behind it, which carry the fitting the catapult's hold-back takes
	A, L = LINKS["apex"], LINKS["lower"]
	d = unit(A - U)
	n = unit(np.cross(OUT, d))
	n = n if n[2] > 0 else -n
	arms = [beam(U + OUT * 0.75 * k, A + OUT * 0.95 * k, OUT, [(-0.08, 0.55, 1.2), (0, 0.6, 1.6), (0.5, 0.55, 1.2), (1, 0.6, 1.5), (1.1, 0.55, 1.1)]) for k in (-1, 1)] + [beam(U + d * 2.0, U + d * 8.0, OUT, [(0, 1.9, 0.5), (1, 1.9, 0.5)], 0.1)]
	deck = U + d * 11.2 + n * 3.0
	seats = [beam(U + d * 8.6, U + d * 10.6 + n * 1.9, OUT, [(0, 3.0, 1.4), (1, 6.4, 1.2)], 0.2), beam(U + d * 10.6 + n * 1.7, U + d * 14.4 + n * 1.7, OUT, [(0, 6.4, 0.5), (1, 5.6, 0.5)], 0.1)]
	cans = [round_(deck + OUT * 2.0 * k - d * 1.6, d, [(0, 0.9), (0.15, 1.2), (0.9, 1.2), (1.0, 1.45), (1.5, 1.45), (1.6, 1.15), (2.3, 1.15), (2.4, 1.45), (2.9, 1.45), (3.0, 1.15), (4.6, 1.15), (4.8, 0.95), (4.8, 0)], 20) for k in (-1, 1)]
	tail = unit([1.0, 0, -0.33])
	hold = [box(A + tail * 1.5, OUT, tail, (3.6, 3.4, 2.4), 0.3), round_(A + tail * 2.8, tail, [(0, 1.05), (1.4, 1.05), (1.5, 0.7), (4.2, 0.7), (4.3, 0.95), (5.3, 0.95), (5.4, 0.7), (5.4, 0)], 18)]
	out["link_upper"] = [(np.concatenate([*arms, *seats]), "white"), (np.concatenate(cans), "dark"), (np.concatenate([*hold, tube(A - OUT * 2.1, A + OUT * 2.1, 0.5, bevel=0.08)]), "steel"), (hose([U + d * 1.5 + n * 1.0 + OUT * 1.2, U + d * 5.0 + n * 1.5 + OUT * 1.3, deck + OUT * 1.9 - d * 1.9], 0.18), "hose")]
	e = unit(A - L)
	out["link"] = [(np.concatenate([q for k in (-1, 1) for q in (turned(L + OUT * 2.95 * k, OUT, [(-0.4, 2.02), (-0.4, 2.75), (0.4, 2.75), (0.4, 2.02)], 28), beam(L + OUT * 2.95 * k + e * 2.4, A + OUT * 1.75 * k, OUT, [(0, 0.8, 2.2), (0.5, 0.7, 1.7), (1, 0.6, 1.5), (1.08, 0.55, 1.1)]))] + [beam(L + e * 6.5, L + e * 9.0, OUT, [(0, 5.4, 0.7), (1, 4.8, 0.7)], 0.1)]), "white")]

	# the launch bar
	tip = flat(BAR["tip"])
	u, joint = unit(tip - pivot), flat(BAR["joint"])
	across = unit(np.cross(OUT, u))
	long = np.linalg.norm(tip - joint)
	at = lambda t: joint + unit(tip - joint) * t
	band = [np.linalg.norm(flat(q) - joint) for q in BAR["band"]]
	forks = [beam(pivot + OUT * 2.3 * k, joint + OUT * 0.8 * k, OUT, [(-0.13, 0.9, 1.6), (0, 1.1, 2.3), (0.6, 1.1, 2.1), (1.0, 1.0, 1.9), (1.2, 0.8, 1.6)], 0.2) for k in (-1, 1)]
	shaft = [beam(at(-0.8), at(band[0]), OUT, [(0, 2.9, 1.8), (0.1, 3.0, 2.1), (0.5, 2.6, 2.1), (1, 2.3, 1.9)], 0.35), *[beam(at(1.0) + OUT * 0.75 * k + across * 1.05, at(band[0] - 0.8) + OUT * 0.6 * k + across * 0.95, OUT, [(0, 0.35, 0.3), (1, 0.35, 0.3)], 0.08) for k in (-1, 1)]]
	grip = beam(at(band[0]), at(band[1]), OUT, [(0, 2.32, 1.92), (1, 2.1, 1.7)], 0.35)
	nose = [beam(at(band[1]), at(long), OUT, [(0, 2.1, 1.7), (0.5, 1.7, 1.5), (1, 2.2, 1.8)], 0.3), tube(tip - OUT * 2.3, tip + OUT * 2.3, 0.95, n=20, bevel=0.2)]
	out["launch_bar"] = [(np.concatenate([*forks, *shaft, *nose]), "white"), (grip, "hose"), (tube(joint - OUT * 1.8, joint + OUT * 1.8, 0.5, bevel=0.1), "steel")]

	# the ram: its rod's end a white fitting, which hides the rod until the leg swings
	v = unit(LUG - FOOT)
	whole, (thick, thin, reach) = np.linalg.norm(LUG - FOOT), N["layout"]["ram"]
	barrel = round_(FOOT, v, [(-1.6, 0.9), (-1.4, 1.6), (1.6, 1.6), (2.0, thick * 0.92), (5.0, thick * 0.92), (5.2, thick), (reach - 3.6, thick), (reach - 3.5, thick * 1.06), (reach - 2.2, thick * 1.06), (reach - 2.1, thick * 0.98), (reach - 0.4, thick * 0.98), (reach, thick * 0.86), (reach, thin)], 32)
	side = unit(np.cross(OUT, v))
	side = side if side[2] > 0 else -side
	pipes = [hose([FOOT + v * 6 + OUT * 2.4 + side * 1.6, FOOT + v * (reach * 0.5) + OUT * 2.4 + side * 1.6, FOOT + v * (reach - 5) + OUT * 2.4 + side * 1.6, FOOT + v * (reach - 3) + OUT * 2.3 + side * 1.5], 0.24)]
	gland = [turned(FOOT + v * (reach - 0.2), v, [(-2.3, thick * 0.9), (-2.3, thick * 1.1), (-1.5, thick * 1.1), (-1.4, thick * 1.02), (-0.5, thick * 1.02), (-0.4, thick * 1.08), (0.1, thick * 1.08), (0.2, thick * 0.93), (0.2, thin)], 32), box(FOOT + v * (reach - 2.8) + side * 2.6 + OUT * 1.4, v, OUT, (2.6, 2.0, 1.2), 0.2), tube(FOOT - OUT * 3.0, FOOT + OUT * 3.0, 0.8)]
	out["ram"] = [(barrel, "white"), (np.concatenate(gland), "dark"), (np.concatenate(pipes), "steel")]
	end = whole - reach - 0.6
	out["ram_rod"] = [(tube(FOOT + v * 0.6, LUG - v * 1.5, thin, n=24), "chrome"), (np.concatenate([round_(LUG - v * end, v, [(0, thin), (0.1, thin + 0.25), (end * 0.5, thin + 0.2), (end - 2.2, 1.45), (end - 1.0, 1.35), (end - 1.0, 0)], 28), tube(LUG - OUT * 1.3, LUG + OUT * 1.3, 1.75, bevel=0.2)]), "white")]
	return out


def door(thick):
	# What the third door carries inside, over the skin it is cut from: the stiffeners' zigzag, and the two arms that hang it. `thick` is its own
	import bays
	o = bays.OUTLINE["nose_rear"]
	z = lambda s, y: float(np.interp(abs(y), *lower(s)))
	turns, side = np.arange(170.5, 206, 4.4), 1
	path = []
	for s in turns:
		half = 7.4 if s > 180 else 10.4
		path.append([s, side * half])
		side = -side
	ribs = []
	for m in (1, -1):
		q = [np.array([s, y * m, z(s, y) + thick + 0.25]) for s, y in path]
		ribs += [bar(a, b, UP, 0.7, 0.3) for a, b in zip(q, q[1:])]
	d = flat(bays.F["hinges"]["nose_rear"]["pivot"])
	arms = [hose([[199.0, 5.0 * k, z(199, 5) + thick - 0.2], [200.6, 5.0 * k, -23.9], [204.2, 5.0 * k, -21.4], [208.5, 5.0 * k, -21.0], [213.5, 5.0 * k, -22.0], d + OUT * 5.0 * k], 0.75, 10) for k in (-1, 1)]        # up over the skin's edge, which they pass as the door hangs open
	return [(np.concatenate(ribs), "steel"), (np.concatenate(arms + [box([199.0, 5.0 * k, z(199, 5) + thick + 0.2], AFT, OUT, (4.4, 2.6, 0.9), 0.15) for k in (-1, 1)]), "white")]


def arms():
	# What hangs the port rear wheel door: a bent plate from its inner face to the line it turns about, at each of `arms`
	import bays
	h = bays.F["hinges"]["wheel_aft"]
	a, b = (np.array(p, float) for p in h["line"])
	white, steel = [], []
	for s in h["arms"]:
		c = a + (b - a) * (s - a[0]) / (b[0] - a[0])
		low = lambda y: float(bays.under(s, y)) + bays.F["thick"]["wheel_aft"]
		foot, along = [low(y) for y in (71.0, 80.0, 84.5)], np.linspace(71.0, 84.5, 10)
		outline = [(y, low(y)) for y in along] + [(86.0, foot[2] + 2.6), (88.0, c[2] - 2.6), (c[1] + 1.2, c[2] - 0.9), (c[1] + 0.9, c[2] + 0.9), (c[1] - 1.0, c[2] + 1.0), (86.0, c[2] - 0.6), (83.0, foot[2] + 3.4), (78.0, foot[1] + 2.0), (71.0, foot[0] + 0.7)]
		white += [plate([s, 0, 0], OUT, UP, outline, 0.9, bevel=0.12), plate([s, 0, 0], OUT, UP, [(y, low(y)) for y in along] + [(y, low(y) + 0.45) for y in along[::-1]], 4.4)]
		steel.append(tube([s - 1.4, c[1], c[2]], [s + 1.4, c[1], c[2]], 0.6, bevel=0.1))
	return [(np.concatenate(white), "white"), (np.concatenate(steel), "steel")]


def lower(s):
	# The hull's underside at a station: (places out, heights)
	import airframe
	h = airframe.hull(np.array([float(s)]))[0]
	e = h[:, 1].argmax()
	return np.maximum.accumulate(h[: e + 1, 1]), h[: e + 1, 2]


def nodes():
	return {n if n == "launch_bar" else "gear_nose_" + n: v for n, v in leg().items()}


# ---- the main leg ----

def main_leg():
	out = {}
	axis, _ = swing()
	trunnion, far = gear.TRUNNION, lambda z: np.linalg.norm(at(z) - at(-2))
	clevis, boss = (np.array(M[k], float) for k in ("clevis", "boss"))
	across = unit(np.cross(DOWN, OUT))
	across = across if across[0] > 0 else -across        # aft
	# the cylinder; round it the casting that takes the brace, two flanges with posts between
	cylinder = round_(at(-2), DOWN, [(far(-11.5), 2.4), (far(-13), 3.3), (far(-22), 3.55), (far(-23.4), 3.85), (far(-24), 3.85), (far(-34.3), 3.85), (far(-34.5), 4.0), (far(-36.7), 4.0), (far(-36.9), 3.8), (far(-42.6), 3.8), (far(-42.8), 4.1), (far(-47.4), 4.1), (far(-47.6), 4.3), (far(-49.7), 4.3), (far(-50.9), 3.95), (far(-51.0), 2.4)], 40)
	bands = [turned(at(z), DOWN, [(-0.22, 3.8), (-0.22, r), (0.22, r), (0.22, 3.8)], 40) for z, r in ((-31.4, 4.0), (-34.6, 4.15), (-42.7, 4.25))]
	rim = [(-6.7, 2.9), (-6.2, 4.4), (-3.2, 4.7), (3.8, 4.3), (5.4, 3.2), (5.6, -1.5), (4.0, -4.0), (-2.6, -4.2), (-5.0, -1.6), (-6.6, 0.2)]
	flanges = [plate(at(z), across, OUT, rim, 1.0, bevel=0.18) for z in (-37.6, -41.7)]
	posts = [tube(at(-37.2, y, x), at(-42.2, y, x), r, bevel=0.1) for x, y, r in ((4.5, 2.4, 1.0), (4.6, -1.2, 0.9), (-3.0, 3.6, 0.9))]
	jaw = [tube(clevis - UP * 0.4 + UP * 2.6, clevis - UP * 3.1, 1.25, bevel=0.15), beam(clevis + UP * 1.7 + across * 0.4, at(-38.0, 1.6, -2.4), UP, [(-0.35, 2.4, 1.0), (1, 3.4, 1.2)], 0.2), beam(clevis - UP * 2.4 + across * 0.4, at(-41.4, 1.6, -2.4), UP, [(-0.35, 2.4, 1.0), (1, 3.4, 1.2)], 0.2)]
	head = [tube(trunnion - axis * 8.0, trunnion + axis * 8.0, 2.0, bevel=0.2), tube(trunnion - axis * 5.4, trunnion + axis * 5.4, 2.9, bevel=0.3), *[beam(trunnion + axis * 5.2 * k, at(-17), OUT, [(0, 2.6, 2.6), (1, 1.8, 2.2)]) for k in (-1, 1)]]
	horn = [beam(at(boss[2] - 0.8), boss + OUT * 1.5 * k, OUT, [(0, 2.0, 7.0), (0.6, 1.1, 4.0), (1, 0.9, 2.8), (1.2, 0.8, 2.0)], 0.2) for k in (-1, 1)]
	upper, low, apex = SCISSORS
	ears = [beam(at(-47.0, 1.7 * k, 2.4), upper + OUT * 1.7 * k, OUT, [(0, 0.95, 4.2), (0.8, 0.9, 2.6), (1.2, 0.85, 1.8)], 0.18) for k in (-1, 1)]
	guard = [hose([at(-43.6, 2.9, -3.2), at(-46.2, 3.2, -4.6), at(-50.4, 3.6, -5.2), at(-52.0, 4.2, -5.0)], 0.55, 10), box(at(-45.0, 3.0, -4.0), OUT, DOWN, (1.6, 2.4, 1.6), 0.2)]
	steel = bands + [tube(upper - OUT * 2.8, upper + OUT * 2.8, 0.55, bevel=0.1), tube(clevis - UP * 3.5, clevis + UP * 2.6, 0.62, bevel=0.1), tube(boss - OUT * 2.4, boss + OUT * 2.4, 0.7, bevel=0.1), tube(at(-52.0, 4.2, -5.0), at(-52.8, 4.6, -4.9), 0.62), *[tube(at(-36.7, y, x), at(-36.95, y, x), 0.55, n=6) for x, y in ((4.5, 2.4), (4.6, -1.2), (-3.0, 3.6))]]
	catch = [box(at(-33.6, -0.6, 5.0), OUT, DOWN, (2.4, 2.4, 3.0), 0.2), beam(at(-34.4, -0.6, 5.2), at(-37.0, -0.6, 7.8), OUT, [(0, 0.8, 1.2), (1, 0.7, 0.9)], 0.1)]
	black = [hose([at(-14, -2.6, 1.6), at(-24, -3.9, 1.8), at(-30, -4.4, 1.6), at(-34.6, -4.9, 1.2), at(-37.4, -6.0, 0.8), at(-41.6, -6.1, 0.8), at(-43.2, -4.9, 1.2), at(-47.4, -4.6, 1.8)], 0.32), hose([at(-14, -2.4, -1.4), at(-26, -4.0, -1.0), at(-35, -4.7, -0.6), at(-38, -5.6, -0.6), at(-42, -5.6, -0.6), at(-46.6, -4.6, 0.4)], 0.22),
		hose([at(-41.4, 1.0, 5.6), at(-41.2, 0.6, 9.2), at(-43.0, 0.4, 11.6), at(-46.6, 0.4, 11.4), upper + OUT * 1.0 + AFT * 1.4 + UP * 1.0], 0.24), hose([at(-42.2, -1.0, 5.4), at(-42.0, -1.4, 7.8), at(-44.8, -1.6, 10.4), upper - OUT * 1.0 + AFT * 1.2 + UP * 1.0], 0.2)]
	sleeve = turned(at(-24.2), DOWN, [(0, 3.8), (0, 4.02), (6.9, 4.02), (6.9, 3.8)], 40)
	out["strut"] = [(np.concatenate([cylinder, *flanges, *posts, *jaw, *head, *horn, *ears, *guard, *catch]), "white"), (np.concatenate(steel), "steel"), (np.concatenate(black), "hose"), (np.concatenate([sleeve, turned(at(-31.7), DOWN, [(0, 3.8), (0, 4.02), (2.6, 4.02), (2.6, 3.8)], 40)]), "dark")]

	hub = np.array(M["hub"], float)
	foot = round_(at(-56.2), DOWN, [(0, 2.4), (0.05, 3.1), (0.5, 3.45), (6.9, 3.45), (7.3, 3.2), (7.5, 2.6), (7.5, 0)], 36)
	arm = beam(at(-60.6, 1.0), hub - OUT * 6.2, UP, [(0, 6.8, 5.4), (0.35, 5.8, 5.0), (0.75, 4.6, 4.6), (1, 4.4, 4.4)], 1.1)
	lugs = [beam(at(-60.2, 1.6 * k, 1.6), low + OUT * 1.6 * k, OUT, [(0, 0.85, 3.4), (1.25, 0.8, 1.7)]) for k in (-1, 1)]
	eye = turned(at(-61.4, -3.7), across, [(-0.25, 0.6), (-0.25, 1.05), (0.25, 1.05), (0.25, 0.6)], 20)
	ring = turned(at(-64.3), across, [(-0.22, 0.55), (-0.22, 1.0), (0.22, 1.0), (0.22, 0.55)], 20)
	bolts = [tube(at(-63.6) + q, at(-64.1) + q, 0.28, n=8) for t in np.radians(np.arange(0, 360, 45)) for q in [2.2 * (np.cos(t) * OUT + np.sin(t) * across)]]
	stack = [turned(hub, OUT, [(-4.4, 2.2), (-4.4, 8.0), (-3.6, 8.0), (-3.6, 2.2)], 40), *[turned(hub, OUT, [(w, 4.4), (w, 7.6), (w + 0.45, 7.6), (w + 0.45, 4.4)], 40) for w in (-3.3, -2.6, -1.9, -1.2, -0.5, 0.2)]]
	pots = [round_(hub - OUT * 4.3 + q, -OUT, [(0, 1.15), (1.15, 1.15), (1.35, 0.95), (1.35, 0)], 14) for t in np.radians(np.arange(15, 375, 60)) for q in [6.1 * (np.cos(t) * AFT + np.sin(t) * UP)]]
	out["oleo"] = [(tube(at(-26), at(-57), 2.42, n=36), "chrome"), (np.concatenate([foot, arm, tube(hub - OUT * 6.4, hub + OUT * 3.4, 1.5), *lugs, *pots]), "white"), (np.concatenate([*stack, eye, ring, *bolts, tube(low - OUT * 2.6, low + OUT * 2.6, 0.55, bevel=0.1)]), "steel"),
		(np.concatenate([hose([low + AFT * 0.8 - OUT * 1.6, at(-62.6, 0.4, 6.4), at(-61.6, 3.4, 6.6), hub - OUT * 5.4 + UP * 2.0 + AFT * 4.2], 0.24)]), "hose")]
	out["wheel"] = gear.main_wheel()

	link = lambda a, b, w0, w1, gap: [beam(a + OUT * gap * k * w0, b + OUT * k * w1, OUT, [(-0.07, 0.65, 1.5), (0, 0.7, 2.0), (0.5, 0.65, 1.6), (1, 0.7, 1.4), (1.06, 0.65, 1.0)]) for k in (-1, 1)] + [beam(a + (b - a) * 0.18, a + (b - a) * 0.55, OUT, [(0, 1.9, 0.5), (1, 1.6, 0.5)], 0.1)]
	d, e = unit(apex - upper), unit(apex - low)
	n = unit(np.cross(OUT, d))
	n = n if n[2] > 0 else -n
	loops = [hose([upper + OUT * 1.0 + AFT * 1.4 + UP * 1.0, upper + d * 5.6 + n * 1.9 + OUT * 0.9, apex + n * 2.0 + OUT * 0.8, apex + d * 4.0 + n * 0.2 + OUT * 0.6, apex + d * 4.4 - n * 2.8 + OUT * 0.4, apex + d * 1.2 - n * 3.4 + OUT * 0.3], 0.24), hose([upper - OUT * 1.0 + AFT * 1.2 + UP * 1.0, upper + d * 6.4 + n * 1.5 - OUT * 0.8, apex + n * 1.4 - OUT * 0.6, apex + d * 2.6 - n * 0.8 - OUT * 0.5, apex + d * 1.6 - n * 2.4 - OUT * 0.4], 0.2)]
	out["link_upper"] = [(np.concatenate(link(upper, apex, 0.55, 0.62, 1.0)), "white"), (np.concatenate([tube(apex - OUT * 1.4, apex + OUT * 1.4, 0.45, bevel=0.08), box(apex + d * 1.4 + n * 0.6, OUT, d, (2.2, 1.6, 1.4), 0.2), box(upper + d * 9.6 + n * 1.3, OUT, d, (1.8, 2.2, 1.0), 0.2)]), "steel"), (np.concatenate(loops), "hose")]
	out["link"] = [(np.concatenate(link(apex, low, 0.62, 0.55, 1.0)), "white"), (hose([apex - n * 1.6 + OUT * 0.3 - e * 0.6, apex - e * 6 - np.cross(OUT, e) * 1.4, low + e * 1.4 - np.cross(OUT, e) * 1.2 - OUT * 0.6], 0.22), "hose")]

	k, c, q = (np.array(M[n_], float) for n_ in ("knee", "clevis", "pin"))
	side = unit(gear.brace_hinge())
	lower = lambda t, w=0.0: c + (k - c) * t + side * w
	out["brace"] = [(np.concatenate([beam(c, lower(0.8), side, [(-0.05, 2.0, 1.5), (0, 2.4, 2.3), (0.18, 2.2, 2.0), (0.6, 2.4, 2.2), (0.9, 3.0, 2.4), (1.05, 3.4, 2.2)], 0.5), *[beam(lower(0.78, 1.0 * s), k + side * s * 1.9, side, [(-0.1, 1.3, 2.2), (0.4, 1.3, 2.4), (1.0, 1.1, 2.6), (1.1, 1.0, 1.8)]) for s in (-1, 1)]]), "white"), (np.concatenate([tube(k - side * 2.7, k + side * 2.7, 0.65, bevel=0.1), round_(c, unit(np.cross(side, k - c)), [(-1.3, 1.5), (1.3, 1.5)], 20)]), "steel")]
	out["brace_upper"] = [(np.concatenate([beam(q, k, side, [(-0.08, 2.0, 1.6), (0, 2.3, 2.4), (0.2, 1.6, 1.8), (0.8, 1.6, 1.8), (1.0, 2.2, 2.4), (1.07, 2.0, 1.7)], 0.4)]), "white"), (tube(q - side * 2.2, q + side * 2.2, 0.65, bevel=0.1), "steel")]
	out.update(rams(M["layout"]["anchor"], M["boss"], *M["layout"]["ram"]))
	return out
