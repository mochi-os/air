# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Overhead: the ceiling's panel with its test button, spot lamps and dimmer, the fuel and rotor brake levers ahead of it,
# the cockpit lights' box, and the compass and cards on the windscreen's post. numpy only.
import numpy as np

from cockpit import console, front, kit
from cockpit.forms import unit
from cockpit.kit import circle, rectangle, rounded
from cockpit.place import CABIN, CEILING, EYE, FITTINGS, LAYOUT, SKIN

R, C, P = FITTINGS["roof"], CABIN["roof"], FITTINGS["post"]
FORE = C["side"][1][0]      # the station of the ceiling panel's fore edge, where its face's middle lies


def on(x, y):
	# A place on the panel's face, by its station and how far to starboard
	return y, (x - FORE) / CEILING.up[0]


def panel(m):
	f = CEILING
	half, long = C["fore"], on(C["side"][4][0], 0)[1]
	outline = rounded([(half * 0.93, 0), (half, long), (-half, long), (-half * 0.93, 0)], 7)
	m.solid("fixed", "ceiling", f, outline, -44, 0, "hood", 2.0)
	x0, x1, y0, y1 = R["aft_plate"]
	(a, v0), (b, v1) = on(x0, y0), on(x1, y1)
	m.solid("fixed", "ceiling.plate", f, rectangle(b - a, v1 - v0, 5) + [(a + b) / 2, (v0 + v1) / 2], 0, 2.2, "plate", 0.6)
	g = f.moved(0, 0, 2.2)
	for k, u in enumerate((a + 12, b - 12)):
		front.cross(m, f"ceiling.plate.{k}", g, u, (v0 + v1) / 2 - 3, 3.4, "black", 1.0)
	for k, (x, y) in enumerate(((1756, -79), (1756, 79), (1631, -80), (1631, 80), (1478, -76), (1478, 76))):
		front.cross(m, f"ceiling.{k}", f, *on(x, y), 4.2, "steel", 1.2)
	m.lit = "console"
	u, v = on(*R["test"])
	console.push(m, "engine_backup_test", g, u, v, "TEST", 17)
	console.clear(m, "engine_backup_test", g, u, v, 22, 24)
	front.lines(m, [[(u - 14, v - 14), (u + 14, v - 14), (u + 14, v + 15), (u - 14, v + 15), (u - 14, v - 14)]], g, 0.6)
	m.text("EBCAU TEST", g, u, v + 19.5, 3.4)
	# the dimmer between the lamps, its two arcs and arrows
	u, v = on(*R["dimmer"])
	front.knob(m, "ceiling_level", f, u, v, radius=8.0, tall=17.0)
	for a, b in ((25, 155), (205, 335)):
		front.lines(m, [[(u + 18 * np.cos(t), v + 18 * np.sin(t)) for t in np.radians(np.linspace(a, b, 16))]], f, 1.4)
	u, v = on(*R["stud"])
	m.turned("fixed", "ceiling.stud", f, u, v, [(8, -0.5), (8, 2), (6, 5), (3, 6.4)], "black", 22)
	for side, word in ((-1, "port"), (1, "starboard")):
		for where, (x, y, r, long_) in zip(("aft", "fore"), R["spots"]):
			spot(m, f"lamp_{word}_{where}", f.moved(*on(x, side * y - 3)), r, long_, side, "white" if where == "aft" or side > 0 else "yellow")
	# the hooks the headsets hang from: flat strips bent out from the panel's sides
	(ex, ey), (tx, ty) = R["hooks"]
	for side, word in ((-1, "port"), (1, "starboard")):
		z = 2126.0
		line = np.array([(ex + 60, side * (ey - 6), z + 16), (ex, side * ey, z - 2), (ex + 1, side * (ey + 5), z - 5), (tx, side * ty, z - 2), (tx + 2, side * (ty + 3), z + 10)])
		wide = np.array([4.0, 0, 11.0])
		rows = np.array([[p + wide, p + wide + [1.6, 0, 0], p - wide + [1.6, 0, 0], p - wide] for p in line])
		m.loft("fixed", f"hook.{word}", rows, "black", closed=True, smooth=False)
		m.cap("fixed", f"hook.{word}.end", rows[-1], "black", rows[-2].mean(0))


def spot(m, name, f, radius, long_, side, colour):
	# A lamp in a ball: a socket ring, a ball, a short barrel aimed at the lap of whoever sits under it, its lens
	m.turned("fixed", f"seat.{name}", f, 0, 0, [(radius * 1.12, -1), (radius * 1.12, 3), (radius * 0.98, 7), (radius * 0.86, 7)], "black", 30, smooth=False)
	middle = f.at(0, 0, 2)
	to = np.array([EYE[0] - 250, side * EYE[1], 1300.0])
	way = unit(unit(to - middle) + np.array([0, 0, -0.55]))
	across = unit(np.cross(way, (1.0, 0, 0)))
	g = kit.Face(middle, across, np.cross(way, across))
	g = g if g.normal @ way > 0 else kit.Face(middle, -across, g.up)
	m.control(name, middle, "rotate", f.up, [[-1, -0.35], [0, 0], [1, 0.35]], smooth=True, rest=0, grip=(g.at(0, 0, long_ * 0.8), radius * 0.8))
	r = radius * 0.86
	ball = [(r * np.cos(t), r * np.sin(t)) for t in np.radians(np.linspace(-20, 48, 6))]
	m.turned(name, f"lamp.{name}", g, 0, 0, ball + [(radius * 0.66, long_ * 0.72), (radius * 0.68, long_ - 4), (radius * 0.7, long_), (radius * 0.6, long_), (radius * 0.57, long_ - 3)], "black", 30, top="lens")
	m.lamps[name] = {"at": g.at(0, 0, long_ - 2.8), "normal": g.normal, "right": g.across, "up": g.up, "size": [radius * 1.1, radius * 1.1], "colour": "#ffd9a0" if colour == "yellow" else "#fff4e0", "joint": name}


def levers(m):
	# Both swing down and aft about one shaft across the front of the panel. The fuel lever's red catch keeps it forward
	(x0, y0, z0, x1, y1, z1), (u0, v0, w0, u1, v1, w1) = C["levers"]
	m.tube("fixed", "lever.shaft", [(x0 + 4, y0 - 26, z0 + 2), (x0 + 4, v0 + 22, z0 + 2)], 9, "black", 16)
	m.box("fixed", "lever.block", (x0 + 14, (y0 + v0) / 2, z0 + 8), (14, 62, 12), "black", bevel=3)
	for name, a, b, wide, turn in (("fuel_lever", (x0, y0, z0), (x1, y1, z1), 13, 62), ("rotor_brake", (u0, v0, w0), (u1, v1, w1), 13, 58)):
		a, b = np.array(a, float), np.array(b, float)
		way = unit(b - a)
		up = np.cross((0, 1.0, 0), way)
		up = up if up[2] > 0 else -up
		long_ = np.linalg.norm(b - a)
		m.control(name, a, "rotate", (0, 1, 0), [[0, 0], [1, -np.radians(turn)]], smooth=True, rest=0, grip=(b, 16))
		q = np.array([(-9, -8), (long_ * 0.72, -7), (long_ + 6, -9), (long_ + 8, 4), (long_ * 0.72, 5), (-9, 8)], float)
		rows = np.array([[a + way * u + up * v + np.array([0, s * wide / 2, 0]) for u, v in q] for s in (-1, 1)])
		m.loft(name, f"lever.{name}", rows, "black", closed=True, smooth=False)
		for s, r in zip((-1, 1), rows):
			m.cap(name, f"lever.{name}.{s}", r, "black", (a + b) / 2)
		m.turned(name, f"lever.{name}.boss", kit.Face(a, (1, 0, 0), (0, 0, 1)), 0, 0, [(0, -wide / 2 - 4), (12, -wide / 2 - 4), (15, -wide / 2 - 3), (15, wide / 2 + 3), (12, wide / 2 + 4)], "black", 22, smooth=False)
		if name == "rotor_brake":
			m.turned(name, "lever.rotor_brake.roller", kit.Face(a + way * long_ * 0.62 - up * 4, (1, 0, 0), (0, 0, 1)), 0, 0, [(0, -9), (7, -9), (9, -8), (9, 8), (7, 9), (0, 9)], "metal", 18, smooth=False)
		else:
			for k in (0, 1):
				f = kit.Face(b - up * 9.4 - way * (10 + k * 14), (0, 1, 0), way)
				f = f if f.normal[2] < 0 else kit.Face(f.middle, -f.across, f.up)
				m.flat(name, f"lever.fuel.mark.{k}", f, np.array([(-5, -3), (5, 0), (5, 5), (-5, 2)]) if f.across[1] > 0 else np.array([(-5, 0), (5, -3), (5, 2), (-5, 5)]), 0.2, "yellow")
			guard = "fuel_guard"
			hinge = a + np.array([4, 0, -2])
			m.control(guard, hinge, "rotate", (0, 1, 0), [[0, 0], [1, -np.radians(80)]], positions=2, rest=0, grip=(a + way * long_ * 0.55 - up * 20, 14), holds={"drive": "cockpit.fuel_lever", "value": 0})
			plate = kit.Face(a + way * long_ * 0.5 + np.array([0, -10.5, 0]), way, up)
			m.solid(guard, "catch.fuel", plate, rounded([(-30, -26), (14, -26), (14, 10), (-30, 10)], 3), -1.2, 1.2, "red", 0.5, foot=True)
			m.box(guard, "catch.fuel.arm", a + way * long_ * 0.22 + np.array([0, -10.5, 0]) + up * 6, (long_ * 0.26, 1.2, 4), "red", np.array([way, (0, 1.0, 0), up]), 0.4)
			m.box(guard, "catch.fuel.lip", a + way * long_ * 0.42 - up * 26, (22, 11, 1.4), "red", np.array([way, (0, 1.0, 0), up]), 0.5)


def lights(m):
	# The cockpit and cabin lights' box on the lining's front edge
	(x0, x1), (y0, y1) = R["lights"]
	deep = 38.0
	corner = lambda x, y: np.array((x, y, lining(x, y, deep)))
	f = kit.Face((corner(x0, y0) + corner(x0, y1) + corner(x1, y0) + corner(x1, y1)) / 4, (0, 1, 0), corner(x1, y0) - corner(x0, y0))
	f = f if f.normal[2] < 0 else kit.Face(f.middle, f.across, -f.up)
	f = f.moved(0, 0, 4)
	wide, tall = y1 - y0, np.linalg.norm(corner(x1, y0) - corner(x0, y0))
	m.solid("fixed", "lights", f, rectangle(wide, tall, 4), -16, 0, "black", 1.4)
	m.lit = "console"
	front.knob(m, "cockpit_light", f, -24, 0, radius=8, tall=16)
	for name, u, words in (("cockpit_light_mode", 6, "COCKPIT"), ("cabin_light", 28, "CABIN")):
		m.key(name, f, u, -3, 12, 17, proud=2, finish="key", travel=1.0, rim=0.6)
		m.text(words, f, u, 11, 2.4)
	for k, u in enumerate((-wide / 2 + 7, wide / 2 - 7)):
		front.cross(m, f"lights.{k}", f, u, tall / 2 - 7, 2.8, "steel", 0.9)


def lining(x, y, deep):
	# How high the lining's face stands, `deep` inside the skin
	low, high = float(SKIN.centre(x)), 3200.0
	for _ in range(40):
		mid = (low + high) / 2
		low, high = (mid, high) if SKIN.distance(np.array([float(x)]), np.array([float(y)]), np.array([mid]))[0] < -deep else (low, mid)
	return low


def down(x, deep, y=0.0):
	# A place on the windscreen's post at a station of the skin over it, `deep` in from the skin, and which way out from there is inward
	p = np.array([float(x), 0.0, lining(x, 0.0, 0.0)])
	e = np.eye(3) * 4
	d = lambda q: float(SKIN.distance(*(np.array([v]) for v in q))[0])
	n = -unit(np.array([d(p + s) - d(p - s) for s in e]))
	return p + n * deep + (0, y, 0), n


def card(m, name, face, size, words, ruled, holder=0.0):
	# A printed card on the post: its rows of words, in two columns, and the lines ruled between them
	wide, tall = size
	low = 0.0
	if holder:
		m.solid("fixed", f"{name}.holder", face, rectangle(wide + 2 * holder, tall + 2 * holder, 1), -1, 1.4, "black", 0.5)
		low = 1.4
	m.solid("fixed", name, face, rectangle(wide, tall, 2.5), low - 0.4, low + 0.6, "placard", 0.15)
	top = low + 0.6
	line = lambda k, a, b: m.flat("fixed", f"{name}.line.{k}", face, np.array([a, (b[0], a[1]), b, (a[0], b[1])]) if a[0] != b[0] else a, top + 0.08, "dark")
	for k, v in enumerate(ruled["rows"]):
		line(k, (-wide / 2 + 0.4, tall / 2 - v - 0.2), (wide / 2 - 0.4, tall / 2 - v + 0.2))
	(v0, v1), u = ruled["column"], ruled["at"]
	line("column", (u - 0.2, tall / 2 - v1), (u + 0.2, tall / 2 - v0))
	for text, u, v, height in words:
		m.painted(text, face, u, tall / 2 - v, height, finish="dark", out=top + 0.12, bold=0.15)


def cards(m):
	# The compass's correction card and, below it, the speeds never to be exceeded
	deep = LAYOUT["windscreen"]["inside"]["section"][-1][1]
	def face(fore, aft):
		# The face between two places on the post, its up along the post
		(a, _), (b, _) = down(fore, deep), down(aft, deep)
		up = unit(b - a)
		f = kit.Face((a + b) / 2, (0, 1, 0), up)
		return f if f.normal[2] < 0 else kit.Face(f.middle, (0, -1, 0), up)
	def station(place):
		# The skin's station over a place on the post's face
		xs = np.arange(place - 60, place + 10, 5.0)
		return float(np.interp(place, [down(x, deep)[0][0] for x in xs], xs))
	c = P["speeds"]
	f = face(station(c["fore"]), station(c["aft"]))
	assert f.across[1] > 0
	wide, tall = c["size"]
	head, row, u = c["head"], c["row"], c["column"]
	left, right = (u - wide / 2) / 2, (u + wide / 2) / 2
	words = [("VNE", left, 5.4, 3.6), ("POWER ON", right, 6.0, 1.9), ("HP FT", left, 11.8, 2.9), ("IAS KT", right, 11.8, 2.6)]
	for k, (height, speed) in enumerate(c["speeds"]):
		v = head + row * (k + 0.5)
		words += [(height, left, v, 3.3), (str(speed), right, v, 3.3)]
	foot = head + row * len(c["speeds"])
	words += [("POWER OFF", 0, foot + 4.2, 2.2), (c["off"], 0, foot + 8.6, 2.2)]
	card(m, "speeds", f, (wide, tall), words, {"rows": [head + row * k for k in range(len(c["speeds"]) + 1)], "column": (8.8, foot), "at": u})
	c = P["correction"]
	f = face(station(c["fore"]), station(c["aft"]))
	wide, tall = c["size"]
	head = c["head"]
	row = (tall - head) / 8
	words = [("FOR", -wide / 4, 3.0, 2.2), ("STEER", wide / 4, 3.0, 2.2), ("MAG", -wide / 4, 6.6, 2.0), ("COMPASS", wide / 4, 6.6, 1.8)]
	for k in range(8):
		v = head + row * (k + 0.5)
		words += [(f"{k * 45:03d}", s * wide / 4, v, 2.7) for s in (-1, 1)]
	card(m, "correction", f, (wide, tall), words, {"rows": [4.8] + [head + row * k for k in range(8)], "column": (4.8, tall - 0.5), "at": 0}, c["holder"])


def compass(m):
	# The compass hangs from a level plate on the post: a black bowl with a window aft, the card floating level in it, and
	# the box that corrects it beneath. Its cable runs to the post's port side
	c = P["compass"]
	x, y, z = c["at"]
	r = c["radius"]
	fore, aft, foot, top, half = c["plate"]
	inside = LAYOUT["windscreen"]["inside"]
	level = lambda h, x_=0.0: kit.Face((x_, y, h), (0, 1, 0), (-1, 0, 0))      # its out is up and its up forward
	plan = lambda a, b, w: np.array([(-w, -b), (w, -b), (w, -a), (-w, -a)], float)
	m.solid("fixed", "compass.plate", level(top - 2.4), plan(fore, aft, half), 0, 2.4, "panel", 0.5, foot=True)
	m.solid("fixed", "compass.lip", level(foot), plan(aft - 2.2, aft, half), 0, top - foot - 1, "panel", 0.4, foot=True)
	for s in (-1, 1):
		m.solid("fixed", f"compass.flange.{s}", level(top - 4.4), plan(fore + 12, aft - 1, 1.0) + [s * (half - 1), 0], 0, 3, "panel", 0.3, foot=True)
		for k, at in enumerate(c["bolts"]):
			m.turned("fixed", f"compass.bolt.{s}.{k}", level(top, at), s * c["bolt"], 0, [(2.6, -0.2), (2.6, 2.4), (1.5, 2.6), (1.5, 4.4), (1.1, 4.8)], "steel", 8, smooth=False)
		m.turned("fixed", f"compass.nut.{s}", kit.Face((aft, y, foot + 1.6), (0, 1, 0), (0, 0, 1)), s * c["bolt"], 0, [(1.7, -0.2), (1.7, 0.9), (1.2, 1.2)], "steel", 10, smooth=False)
	lip = kit.Face((aft, y, (top + foot) / 2), (0, 1, 0), (0, 0, 1))
	m.text(c["words"], lip, 0, 0, 2.1)
	ball = kit.Face((x, y, z), (0, 1, 0), (0, 0, 1))      # out is aft
	bearing = lambda a, b, n: np.radians(np.linspace(a, b, n))      # round from straight aft, to starboard
	globe = lambda size, rounds, heights: np.array([[ball.middle + size * np.array((np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e))) for a in rounds] for e in heights])
	w, low, high = c["window"]
	tall = np.concatenate([bearing(-80, low, 4)[:-1], bearing(low, high, 9), bearing(high, 80, 4)[1:]])      # the rim's own heights beside the window: others leave slits between the two
	m.loft("fixed", "compass.shell", globe(r, bearing(w, 360 - w, 25), tall), "black", inside=ball.middle)
	m.loft("fixed", "compass.shell.within", globe(r - 0.9, bearing(w, 360 - w, 25), tall), "black", inside=ball.middle, inward=True)
	for name, a, b in (("sill", -80, low), ("head", high, 80)):
		m.loft("fixed", f"compass.{name}", globe(r, bearing(-w, w, 9), bearing(a, b, 4)), "black", inside=ball.middle)
		m.loft("fixed", f"compass.{name}.within", globe(r - 0.9, bearing(-w, w, 9), bearing(a, b, 4)), "black", inside=ball.middle, inward=True)
	m.loft("fixed", "compass.glass", globe(r - 0.45, bearing(-w, w, 11), bearing(low, high, 11)), "glass", inside=ball.middle)
	edge = [globe(1, [np.radians(a)], [np.radians(b)])[0, 0] - ball.middle for a, b in [(-w, b) for b in np.linspace(low, high, 9)] + [(a, high) for a in np.linspace(-w, w, 9)[1:]] + [(w, b) for b in np.linspace(high, low, 9)[1:]] + [(a, low) for a in np.linspace(w, -w, 9)[1:-1]]]
	rim = np.array([[ball.middle + q * h for q in edge] for h in (r, r - 0.9)])
	m.loft("fixed", "compass.rim", np.concatenate([rim, rim[:, :1]], 1), "black", inside=ball.middle + np.array((r * 0.8, 0, 0)), inward=True, smooth=False)
	m.turned("fixed", "compass.band", ball, 0, 0, [(r - 0.3, -1.2), (r + 1.4, -1.2), (r + 1.4, 1.4), (r - 0.3, 1.4)], "black", 32)
	upright = level(z, x)
	m.joint("compass", ball.middle, None, "rotate", (0, 0, 1), "flight.heading", [[-np.pi, -np.pi], [np.pi, np.pi]])
	m.controls["compass"] = {"smooth": True, "flown": True}
	w = c["card"]
	m.turned("compass", "compass.card", upright, 0, 0, [(w - 1.5, -13.2), (w, -12.6), (w, -2.6), (w - 1.2, -2.2)], "black", 36, smooth=False)
	m.turned("compass", "compass.dome", upright, 0, 0, [(w - 5, -2.4), (w - 7.5, 1.5), (4, 5.5), (1.6, 8.5)], "black", 24)
	for k in range(36):
		a = np.radians(k * 10)
		out = np.array([-np.cos(a), np.sin(a), 0])      # the mark seen from aft is the heading's opposite side of the card
		g = kit.Face(ball.middle - out * (w + 0.12), np.cross((0, 0, 1.0), -out), (0, 0, 1.0))
		g = g if g.normal @ -out > 0 else kit.Face(g.middle, -g.across, g.up)
		if k % 3 == 0:
			m.text({0: "N", 9: "E", 18: "S", 27: "W"}.get(k, str(k)), g, 0, -8.9, 4.6, node="compass")
		front.lines(m, [[(0, -5.8), (0, -4.4 if k % 3 else -3.4)]], g, 0.5, node="compass")
	for s in (-1, 1):
		m.tube("fixed", f"compass.rod.{s}", [(x + 9, y + s * 5.5, foot + 1), (x + 9, y + s * 5.5, z + 5)], 1.3, "steel", 8)
	m.box("fixed", "compass.lubber", (x + r - 2.6, y, z - 1.5), (0.3, 0.35, 10.5), "white")
	fore, aft, foot, high, half = c["box"]
	bend = np.radians(np.linspace(-90, 90, 13))
	plan_ = lambda a, b, w: np.r_[[(w, -a), (-w, -a)], [(w * np.sin(q), -(b - w * 0.72) - w * 0.72 * np.cos(q)) for q in bend]]
	m.solid("fixed", "compass.box", level(foot + 4), plan_(fore, aft, half), 0, high - foot - 4, "panel", 2.5, foot=True)
	m.solid("fixed", "compass.box.foot", level(foot), plan_(fore - 1, aft + 1, half + 1), 0, 3.6, "panel", 0.5, foot=True)
	for s in (-1, 1):
		m.screw("fixed", f"compass.box.screw.{s}", kit.Face((aft - 5, y, foot), (0, 1, 0), (1, 0, 0)), s * 6, 0, 1.8, "steel", 0.7)
	(a, b, wide) = c["tag"]
	a, b = (np.array([v[0], y - 2, v[1]], float) for v in (a, b))
	m.box("fixed", "compass.tag", (a + b) / 2, (np.linalg.norm(b - a) / 2, wide / 2, 0.7), "red", np.array([unit(b - a), (0, 1.0, 0), np.cross(unit(b - a), (0, 1.0, 0))]), 0.2)
	# the cable, from under the plate's port fore corner to its grommet in the post's side
	(y0, d0), (y1, d1) = inside["section"][1:3]
	d = c["grommet"]["deep"]
	wall = y0 + (y1 - y0) * (d - d0) / (d1 - d0)
	(p, n), (q, _) = down(c["grommet"]["station"], d, -wall), down(c["grommet"]["station"], d + 4, -(wall + (y1 - y0) / (d1 - d0) * 4))
	inward = unit(q - p)
	along = unit(np.cross(n, (0, 1.0, 0)))
	hole = kit.Face(p, along, inward)
	hole = hole if hole.normal[1] < 0 else kit.Face(p, -along, inward)
	m.turned("fixed", "compass.grommet", hole, 0, 0, [(6.2, -0.4), (6.2, 1.2), (5.0, 2.0), (3.2, 1.4)], "rubber", 16, top="dark")
	start = p - hole.normal * 2
	end = np.array([c["plate"][0] + 22, y - c["plate"][4] + 3, top - 5.0])
	bow = lambda t: (1 - t) ** 3 * start + 3 * t * (1 - t) ** 2 * (start + hole.normal * 13) + 3 * t * t * (1 - t) * (end + np.array([-8, -9, 1.0])) + t ** 3 * end
	m.tube("fixed", "compass.cable", [bow(t) for t in np.linspace(0, 1, 11)], 1.5, "black", 8)


def post(m):
	# On the windscreen's middle post, whose own shape is the exterior's: the compass, its card and the speeds' card, and a button above them
	compass(m)
	cards(m)
	b = P["button"]
	p, n = down(b["station"], LAYOUT["windscreen"]["inside"]["section"][-1][1], b["across"])
	f = kit.Face(p, (0, 1, 0), unit(np.cross(n, (0, 1.0, 0))))
	f = f if f.normal @ n > 0 else kit.Face(p, (0, -1, 0), f.up)
	r = b["radius"]
	m.turned("fixed", "post.button", f, 0, 0, [(r, -0.5), (r, 1.6), (r - 1.2, 2.6), (r - 2.6, 2.4), (r - 3.2, 1.2)], "steel", 20, top="dark")


def build(m):
	panel(m)
	levers(m)
	lights(m)
	post(m)
