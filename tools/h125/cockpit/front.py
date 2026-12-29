# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The instrument panel: its sheet, Garmin's units, the engine display, the rotor speed gauge, the warning lights and the
# lighting, engine and beacon plates, from fittings.json. Places are millimetres on the panel's own face (place.PANEL).
# numpy only.
import numpy as np

from cockpit import kit
from cockpit.kit import circle, rectangle, rounded, star
from cockpit.place import CABIN, EYE, FITTINGS, PANEL, outline

PROUD = FITTINGS["plates"]["proud"]
PLACE = {name: PANEL.moved(*by) for name, by in CABIN["panel"]["units"].items()}      # each unit's own face: the panel's, moved to where the unit stands


def size(box):
	# A box's middle and size
	x0, y0, x1, y1 = box
	return (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0


def plate(m, face, name, box, high, finish="plate", radius=2.0, bevel=0.8, low=0.0):
	x, y, wide, tall = size(box)
	m.solid("fixed", name, face, rectangle(wide, tall, radius) + [x, y], low, high, finish, bevel)


def opened(m, face, name, box, hole, high, low, finish="plate", radius=2.0, corner=1.0, bevel=0.8, deep=None, lining=None):
	# A plate with one opening, both boxes on the panel
	(x, y, wide, tall), (u, v, w, t) = size(box), size(hole)
	outer, inner = star(rectangle(wide, tall, radius) + [x - u, y - v], rectangle(w, t, corner))
	m.frame("fixed", name, face.moved(u, v), outer, inner, low, high, finish, deep, bevel, lining)


def glass(m, face, name, box, out, finish="screen", shown=None):
	# A screen's face, and the part of it the game draws on
	x, y, wide, tall = size(box)
	m.flat("fixed", f"{name}.glass", face, rectangle(wide, tall) + [x, y], out, finish)
	x, y, wide, tall = size(shown or box)
	m.screens[name] = [face.at(x + a * wide / 2, y + b * tall / 2, out + 0.15) for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]


def lines(m, points, face, wide=0.6, **how):
	# White lines painted on a face, in millimetres on it, `wide` across: the game draws a legend's strokes 0.13 of its height
	high = wide / 0.13
	m.mark([np.asarray(line, float) / high for line in points], face, high, **how)


def ribbed(m, node, name, face, radius, low, high, finish="knob", flutes=24, collar=0.0):
	# A finely fluted knob's body
	n = flutes * 2
	a = np.arange(n) * 2 * np.pi / n
	way = np.stack([np.cos(a), np.sin(a)], 1)
	grip = way * radius * (1 - 0.06 * (np.arange(n) % 2))[:, None]
	rows = [face.ring(way * (radius + collar), low), face.ring(way * (radius + collar), low + 1.2)] if collar else []
	rows += [face.ring(grip, low + 1.2 * bool(collar)), face.ring(grip, high - 1.2), face.ring(way * radius * 0.86, high)]
	m.loft(node, f"knob.{name}", np.array(rows), finish, closed=True, inside=face.at(0, 0, (low + high) / 2), smooth=False)
	m.cap(node, f"knob.{name}.top", rows[-1], finish, face.at(0, 0, low))


def pushed(m, name, f, turner, radius, tall, side):
	# A knob that pushes in: its middle is taken to push it, its rim, on the side away from the pilot's own, to turn it
	m.control(f"{name}_push", f.middle, "slide", f.normal, [[0, 0], [1, -1.5]], momentary=True, grip=(f.at(0, 0, tall), radius * 0.7))
	m.control(turner, f.middle, "rotate", f.normal, [[0, 0.0], [1, -2 * np.pi]], parent=f"{name}_push", smooth=True, endless=True, grip=(f.at(*(-side * radius * 0.8), tall - 1.5), radius * 0.55, "fixed"))


def dual(m, name, face, u, v, outer=(6.6, 12.5), inner=(4.6, 25.0), ring=9.0):
	# Two knobs on one shaft that pushes in, both turned without end: name_outer, name_inner, name_push
	f = face.moved(u, v)
	turn = [[0, 0.0], [1, -2 * np.pi]]
	m.turned("fixed", f"seat.{name}", f, 0, 0, [(ring, -0.4), (ring, 0.8), (ring - 1.2, 1.4)], "black", 28)
	# the outer one is taken by the ring it shows round the inner one, on the pilot's side
	side = f.of(EYE)[:2]
	side = side / np.linalg.norm(side)
	at = side * (outer[0] + inner[0]) / 2
	m.control(f"{name}_outer", f.middle, "rotate", f.normal, turn, smooth=True, endless=True, grip=(f.at(*at, outer[1] - 1), outer[0], "fixed"))
	ribbed(m, f"{name}_outer", f"{name}.outer", f, outer[0], 0.8, outer[1], collar=0.5)
	pushed(m, name, f, f"{name}_inner", inner[0], inner[1], side)
	ribbed(m, f"{name}_inner", f"{name}.inner", f, inner[0], outer[1] - 2, inner[1])


def single(m, name, face, u, v, radius=4.6, tall=16.0, ring=7.0):
	# One knob without end, with a push
	f = face.moved(u, v)
	m.turned("fixed", f"seat.{name}", f, 0, 0, [(ring, -0.4), (ring, 0.8), (ring - 1.2, 1.4)], "black", 24)
	side = f.of(EYE)[:2]
	pushed(m, name, f, name, radius, tall, side / np.linalg.norm(side))
	ribbed(m, name, name, f, radius, 0.8, tall, collar=0.4)


def bolt(m, name, face, u, v, radius=5.2):
	# A panel's bolt: a cupped washer round a dished head with its socket
	f = face.moved(u, v)
	m.turned("fixed", f"bolt.{name}", f, 0, 0, [(radius, -0.2), (radius, 1.0), (radius * 0.86, 1.8), (radius * 0.66, 1.9), (radius * 0.62, 1.2)], "steel", 22, smooth=False)
	m.turned("fixed", f"bolt.{name}.head", f, 0, 0, [(radius * 0.6, 1.0), (radius * 0.58, 2.4), (radius * 0.44, 3.0), (radius * 0.24, 3.0), (radius * 0.2, 1.8)], "steel", 18, top="black", smooth=False)


def cross(m, name, face, u, v, radius=3.4, finish="steel", proud=1.4):
	m.screw("fixed", f"screw.{name}", face, u, v, radius, finish, proud)


def sheet(m):
	m.solid("fixed", "panel", PANEL, outline()[::-1], -CABIN["panel"]["thick"], 0, "panel", 0.8, foot=True)
	for k, (x, y) in enumerate(FITTINGS["sheet"]["bolts"]):
		bolt(m, f"sheet.{k}", PANEL, x, y)
	for x, y, high, words in FITTINGS["sheet"]["prints"]:
		for k, line in enumerate(words):
			m.text(line, PANEL, x, y - k * high * 1.7, high)
	for k, (x, y) in enumerate(FITTINGS["sheet"]["spare"]):
		m.solid("fixed", f"plate.spare.{k}", PANEL, rectangle(20, 21, 1.5) + [x, y], 0, 1.6, "black", 0.4)
		m.solid("fixed", f"key.spare.{k}", PANEL, rectangle(16.5, 17.5, 1.2) + [x, y], 1.6, 4.4, "key", 0.8)
	for k, (x, y) in enumerate(FITTINGS["vents"]["at"]):
		vent(m, k, x, y, FITTINGS["vents"]["radius"])
	x, y, wide, tall = FITTINGS["sheet"]["placard"]
	m.solid("fixed", "placard", PANEL, rectangle(wide, tall, wide * 0.45) + [x, y], 0, 0.8, "black", 0.2)
	for k, c in enumerate("COM1 NAV1"):
		if c != " ":
			m.text(c, PANEL, x, y + (4 - k) * 5.6, 3.4, out=0.95)


def vent(m, name, x, y, radius):
	# An air vent: a flange, a short round mouth that stands off it, and the vane that shuts it
	r = radius
	m.turned("fixed", f"vent.{name}", PANEL, x, y, [(r, -0.2), (r, 2.6), (r - 1.6, 4), (r - 7.5, 5), (r - 8.5, 21), (r - 9.6, 23), (r - 12.4, 23), (r - 13.6, 20.5), (r - 15.5, 1.2)], "black", 40, top="dark", smooth=False)
	f = PANEL.moved(x, y)
	m.solid("fixed", f"vent.{name}.vane", f, np.array([(-(r - 15), -3.5), (r - 15, 0.5), (r - 15, 3), (-(r - 15), -1)]), 2, 13, "black", 0.4)
	m.turned("fixed", f"vent.{name}.hub", f, 0, -0.3, [(4, 2), (4, 14.5), (3, 15.5)], "black", 14)
	for k in (-1, 1):
		cross(m, f"vent.{name}.{k}", f.moved(0, 0, 3.4), k * (r - 4.4), 0, 2.0, "black", 0.8)


def engine(m):
	# The engine display's two screens in one plate, its keys down a black strip
	here = PLACE["engine"]
	e, p = FITTINGS["engine"], FITTINGS["plates"]
	x0, y0, x1, y1 = p["engine"]
	left, foot, middle = p["strip"][0], -124.0, -24.7
	for name, window, low, high in (("engine_upper", e["windows"][0], middle, y1), ("engine_lower", e["windows"][1], foot, middle)):
		opened(m, here, f"plate.{name}", (x0, low, left, high), window, PROUD, 0, radius=0, corner=1.5, bevel=0, deep=PROUD - 6, lining="plate")
		x, y, wide, tall = size(window)
		m.frame("fixed", f"lip.{name}", here.moved(x, y), rectangle(wide + 4, tall + 4, 2.5), rectangle(wide, tall, 1.5), PROUD - 0.3, PROUD + 1.6, "plate_edge", PROUD - 1, 0.9)
		glass(m, here, name, window, PROUD - 6)
	m.solid("fixed", "plate.engine.side", here, rectangle(x1 - left, y1 - foot) + [(x1 + left) / 2, (y1 + foot) / 2], 0, PROUD, "plate", 0)
	notches = e["notches"]
	for k, (a, b) in enumerate(((notches[0] + 8.5, notches[1] - 9), (notches[1] + 9, notches[2] - 8.5))):
		m.solid("fixed", f"plate.engine.tab.{k}", here, rectangle(b - a, foot - y0, 2) + [(a + b) / 2, (foot + y0) / 2], 0, PROUD, "plate", 0.6)
	m.solid("fixed", "plate.engine.flange", here, rectangle(x1 - x0, foot - y0 + 2) + [(x0 + x1) / 2, (foot + y0) / 2 + 1], 0, 6, "plate", 0.6)
	for k, x in enumerate(notches):
		cross(m, f"engine.foot.{k}", here.moved(0, 0, 6), x, -131)
	for k, (x, y) in enumerate(e["screws"]):
		cross(m, f"engine.head.{k}", here.moved(0, 0, PROUD), x, y)
	# the keys: a black strip printed with white brackets
	x, y, wide, tall = size(p["strip"])
	m.solid("fixed", "strip.engine", here, rectangle(wide, tall, 2) + [x, y], PROUD, PROUD + 0.5, "black", 0.2)
	f = here.moved(e["across"], 0, PROUD + 0.5)
	bracket = lambda low, high, over=True: [[(-s * 5.5, high), (-s * 8, high), (-s * 8, low), (-s * 5.5, low)] for s in (1, -1)]
	for name, v, word in e["keys"]:
		m.key(f"vemd_{name}", f, 0, v, 14.5, 9.6, proud=0.5, finish="black", travel=0.4, rim=0)
		lines(m, bracket(v - 5.2, v + 5.2), f, 0.55)
		if word == "+":
			lines(m, [[(-1.4, v + 7.6), (1.4, v + 7.6)], [(0, v + 6.2), (0, v + 9.0)]], f, 0.55)
		else:
			m.text(word, f, 0, v + 7.8, 3.1)
	for name, v, word, at in (("brighter", e["rocker"][0], "BRT", 6.8), ("dimmer", e["rocker"][1], "BRT-", -7.8)):
		m.key(f"vemd_{name}", f, 0, v, 14.5, 9.6, proud=0.5, finish="black", travel=0.4, rim=0)
		m.text(word, f, -1 if name == "brighter" else 0, v + at, 3.1)
	v = sum(e["rocker"]) / 2
	lines(m, [[(-8, v + 11), (-8, v - 11)], [(8, v + 11), (8, v - 11)], [(-8, v), (8, v)]] + [[(5.0, e["rocker"][0] + 6.8), (7.4, e["rocker"][0] + 6.8)], [(6.2, e["rocker"][0] + 5.6), (6.2, e["rocker"][0] + 8.0)]], f, 0.55)


def light(m):
	# Over the engine display: what the lights are set to, how bright, and the pulse light's sign
	here = PLACE["light"]
	box = FITTINGS["plates"]["light"]
	plate(m, here, "plate.light", box, PROUD, radius=5)
	f = here.moved(0, 0, PROUD)
	cross(m, "light.0", f, 51, 118)
	cross(m, "light.1", f, -91, 100)
	knob(m, "lighting", f, -55, 106, (-42, 0, 42), rest=1)
	knob(m, "lighting_level", f, -9, 107)
	m.text("DAY", f, -55, 124.0 - 0.6, 3.4)
	m.text("OFF", f, -71, 118.6, 3.4)
	m.text("NIGHT", f, -36.5, 118.6, 3.4)
	lines(m, [[(-55, 117.5), (-55, 121)], [(-65, 119), (-63.5, 119), (-61.2, 115.6)], [(-45, 119), (-46.5, 119), (-48.8, 115.6)]], f, 0.55)
	m.text("INT", f, -12.6, 122.6, 3.4)
	m.text("LT", f, -3.6, 122.6, 3.4)
	lines(m, [[(-7.6, 120.9), (-7.3, 120.9)]], f, 0.6)
	arc = [(-9 + 13.4 * np.cos(a), 107 + 13.4 * np.sin(a)) for a in np.radians(np.linspace(140, -28, 24))]
	lines(m, [arc, [(3.6 - 1.4, 98), (3.6 + 1.4, 98)], [(3.6, 96.6), (3.6, 99.4)], [(-23.6, 98), (-20.8, 98)]], f, 0.55)
	window(m, "pulse_light", f, 37, 100, 19, 9)


def window(m, name, face, u, v, wide, tall):
	# A small dark window whose words show only when it is lit
	f = face.moved(u, v)
	m.frame("fixed", f"window.{name}", f, rectangle(wide + 2.4, tall + 2.4, 1), rectangle(wide, tall, 0.5), -0.2, 0.5, "black", 0.12, 0.2)
	m.flat("fixed", f"window.{name}.glass", f, rectangle(wide + 0.2, tall + 0.2), 0.14, "screen")
	m.screens[name] = [f.at(a * wide / 2, b * tall / 2, 0.25) for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]


def knob(m, name, face, u, v, points=None, rest=0.6, radius=8.6, tall=19.0):
	# A seven-lobed black knob over its dark seat
	f = face.moved(u, v)
	m.turned("fixed", f"seat.{name}", f, 0, 0, [(12, -0.4), (12, 1.4), (10.8, 2.0), (9.6, 2.0), (9.2, 1.2)], "black", 30, smooth=False)
	spin = lambda degrees: float(-np.radians(degrees))
	if points:
		m.control(name, f.middle, "rotate", f.normal, [[i, spin(p)] for i, p in enumerate(points)], positions=len(points), rest=rest, grip=(f.at(0, 0, tall * 0.7), radius))
	else:
		m.control(name, f.middle, "rotate", f.normal, [[0, spin(-140)], [1, spin(118)]], smooth=True, rest=rest, grip=(f.at(0, 0, tall * 0.7), radius))
	n = 70
	a = np.arange(n) * 2 * np.pi / n
	reach = radius * (0.95 + 0.05 * np.cos(7 * a))
	way = np.stack([np.sin(a), np.cos(a)], 1)
	rows = [f.ring(way * reach[:, None] * k, z) for k, z in ((0.96, 1.2), (1.0, 3), (1.0, tall - 1.6), (0.94, tall - 0.4), (0.86, tall))]
	m.loft(name, f"knob.{name}", np.array(rows), "knob", closed=True, inside=f.at(0, 0, tall / 2))
	m.cap(name, f"knob.{name}.top", rows[-1], "knob", f.middle)
	m.flat(name, f"knob.{name}.mark", f, np.array([(-1.6, radius * 0.45), (1.6, radius * 0.45), (0, radius * 0.86)]), tall + 0.08, "white")


def beacon(m):
	# The emergency beacon's remote switch
	f = PLACE["beacon"]
	m.solid("fixed", "plate.elt", f, rectangle(37, 54, 2) + [96.5, 85], 0, 1.6, "black", 0.4)
	g = f.moved(0, 0, 1.6)
	for k, (x, y) in enumerate(((83, 107), (110, 107), (83, 62.6), (110, 62.8))):
		cross(m, f"elt.{k}", g, x, y, 2.7)
	m.text("ELT", g, 97.5, 105, 4.6)
	m.text("ON", g, 85, 93.6, 2.4)
	m.text("ARMED", g, 87, 85, 2.4)
	m.text("RESET", g, 86.8, 76.4, 2.4)
	m.text("TEST", g, 86, 73.0, 2.4)
	m.text("RC200", g, 93.5, 62.4, 2.4)
	for k, words in enumerate(("FOR AVIATION EMERGENCY USE ONLY", "UNAUTHORIZED OPERATION PROHIBITED")):
		m.text(words, g, 110.4 + 2.5 * k, 85, 1.35, turn=-90)
	m.lamp("elt", g, 89.7, 94, 3, 3, "#ff3322", outline=circle(1.7, 14))
	# the rocker in its well, up for on, down for the test it springs back from
	r = g.moved(102, 85)
	m.frame("fixed", "well.elt", r, rectangle(15, 32, 2), rectangle(10.4, 22, 1), -0.4, 0.6, "dark", -0.2, 0.2)
	m.control("elt", r.at(0, 0, 0.6), "rotate", -r.across, [[0, float(np.radians(-9))], [1, 0.0], [2, float(np.radians(9))]], positions=3, rest=1, springs=[0], grip=(r.at(0, 0, 4), 9))
	side = [(-10.4, 0.2), (-10.2, 5.4), (0, 3.4), (10.2, 5.4), (10.4, 0.2)]
	rows = np.array([[r.at(x, v, z) for v, z in side] for x in (-4.6, 4.6)])
	m.loft("elt", "rocker.elt", rows, "red", inside=r.at(0, 0, -20), smooth=False)
	for x, ring_ in zip((-4.6, 4.6), rows):
		m.cap("elt", f"rocker.elt.{int(x > 0)}", ring_, "red", r.at(0, 0, 2), middle=r.at(x, 0, 2))
	m.solid("fixed", "guard.elt", r, rectangle(12, 2.4, 0.6) + [0, 13.4], 0, 5, "dark", 0.5)


def starter(m):
	# The engine's switch behind its red catch, on a plate of its own
	here = PLACE["starter"]
	plate(m, here, "plate.starter", FITTINGS["plates"]["starter"], PROUD - 6, radius=4)
	f = here.moved(0, 0, PROUD - 6)
	m.text("ENGINE", f, 88.5, 46.2, 3.7)
	shape = [(-15.5, 15), (-15.5, -15), (1, -15), *[(1 + 15 * np.cos(a), 15 * np.sin(a)) for a in np.radians(np.linspace(-80, 80, 15))], (1, 15), (-15.5, 15)]
	lines(m, [[(94 + x, 26 + y) for x, y in shape]], f, 0.8)
	m.text("ON", f, 113.5, 37.2, 3.2)
	m.text("OFF", f, 114, 15.2, 3.2)
	for k, (x, y) in enumerate(((124.5, 50.5), (67.5, 7.5), (124.5, 7.5))):
		cross(m, f"starter.{k}", f, x, y, 3.0)
	s = f.moved(97.5, 26)
	catch(m, "engine", s, -13, (0, 0), 1)
	m.toggle("engine", s, 0, 0, points=(-1, 1), rest=0, throw=22, tall=27, radius=3.6, nut=9, shape="tip", cap="knob", finish="metal")


def catch(m, name, face, side, at, on):
	# The red catch beside a switch, hinged along its far edge. Shut, its long finger lies under the lever and holds it ON,
	# the battery's in Airbus's photo pm38-898593; with the lever at OFF it stands aside, the engine's in the same photo
	f = face.moved(*at)
	hinge = f.at(side, 0, 2)
	m.control(f"{name}_guard", hinge, "rotate", f.up, [[0, 0], [1, float(np.radians(-75 if side < 0 else 75))]], positions=2, rest=1, grip=(f.at(side * 0.8, 0, 9), 7), holds={"drive": f"cockpit.{name}", "value": on})
	way = np.sign(side)
	arm = kit.Face(f.at(side, 0, 0), f.across * -way, f.up)      # across it: from the hinge toward the lever; its own out points at or from the seat
	out = f.normal
	node = f"{name}_guard"
	put = lambda u, v, z: f.at(side - way * u, v, z)
	block = lambda word, u0, u1, v0, v1, z0, z1: m.box(node, f"catch.{name}.{word}", put((u0 + u1) / 2, (v0 + v1) / 2, (z0 + z1) / 2), (abs(u1 - u0) / 2, abs(v1 - v0) / 2, abs(z1 - z0) / 2), "red", np.array([f.across, f.up, out]), 0.6)
	block("spine", -2, 2, -12, 12, 1.5, 15)
	block("upper", 0, 5, 7, 11, 11.5, 15)
	block("lower", 0, 15, -11, -5, 11.5, 15)
	block("tail", -9, 0, -13, -7, 9, 15)
	for k in (-1, 1):
		m.box("fixed", f"catch.{name}.lug.{k}", put(-0.5, k * 13.5, 2), (3, 1.4, 3), "metal", np.array([f.across, f.up, out]), 0.4)


def rotor(m):
	# The rotor's and the power turbine's speeds: a round gauge the game draws, its test knob in a lug at its foot
	here = PLACE["rotor"]
	plate(m, here, "plate.rotor", FITTINGS["plates"]["rotor"], PROUD - 6, radius=6)
	f = here.moved(0, 0, PROUD - 6)
	cross(m, "rotor.0", f, 142.5, 87, 4.0)
	cross(m, "rotor.1", f, 195, 17.5, 4.0)
	m.turned("fixed", "gauge.rotor", f, 169.5, 54, [(29, -0.3), (29, 6.5), (27.8, 7.8), (26, 7.8), (25.2, 5.0), (25.2, 2.0)], "bezel", 48, top="screen", smooth=False)
	m.dials["rotor_speed"] = {"centre": f.at(169.5, 54, 2.2), "normal": f.normal, "up": f.up, "radius": 25}
	m.solid("fixed", "gauge.rotor.lug", f, rounded([(161, 30), (150, 26), (145, 17), (151, 11), (160, 13), (168, 25)], 4), 0, 5.5, "bezel", 0.8)
	k = f.moved(152.5, 19, 5.5)
	m.control("rotor_gauge_test", k.middle, "rotate", k.normal, [[0, 0], [1, float(np.radians(-60))]], momentary=True, grip=(k.at(0, 0, 4), 6))
	ribbed(m, "rotor_gauge_test", "rotor_gauge_test", k, 5.4, 0, 7, "black")
	for a in range(4):
		d = np.array([np.cos(a * np.pi / 4 + 0.3), np.sin(a * np.pi / 4 + 0.3)])
		n = np.array([-d[1], d[0]]) * 0.3
		m.flat("rotor_gauge_test", f"mark.rotor_gauge_test.{a}", k, np.array([d * 4 + n, -d * 4 + n, -d * 4 - n, d * 4 - n]), 7.1 + 0.05 * a, "white")


def warning(m):
	# Thirty-two dark windows sunk in one block, one screen behind them all
	here = PLACE["warning"]
	w, box = FITTINGS["warning"], FITTINGS["plates"]["warning"]
	x0, y0, x1, y1 = box
	wide, tall = w["window"]
	high, deep = PROUD + 2, PROUD - 2.5
	xs, ys = np.array(w["columns"]), np.array(w["rows"])
	left, right = xs[0] - wide / 2 - 3, xs[-1] + wide / 2 + 3
	for name, a, b in (("left", x0, left), ("right", right, x1)):
		m.solid("fixed", f"plate.warning.{name}", here, rectangle(b - a - 0.6, y1 - y0, 1) + [(a + b) / 2, (y0 + y1) / 2], 0, high, "plate", 0.6)
	for k, (x, y) in enumerate(((217.6, 64.5), (217.6, 18.6), (356, 64.5), (356, 18.6))):
		cross(m, f"warning.{k}", here.moved(0, 0, high), x, y, 3.0)
	edges = lambda at, half, low, up: [low, *[v for q in at for v in (q - half, q + half)], up]
	us, vs = edges(xs, wide / 2, left, right), edges(np.sort(ys), tall / 2, y0, y1)
	face = here.moved(0, 0, high)
	for j in range(len(vs) - 1):      # the face between the windows, bar by bar
		if j % 2 == 0:
			m.flat("fixed", f"grid.row.{j}", face, rectangle(right - left, vs[j + 1] - vs[j]) + [(left + right) / 2, (vs[j] + vs[j + 1]) / 2], 0, "plate")
		else:
			for i in range(0, len(us) - 1, 2):
				m.flat("fixed", f"grid.post.{j}.{i}", face, rectangle(us[i + 1] - us[i], vs[j + 1] - vs[j]) + [(us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2], 0, "plate")
	for j, y in enumerate(ys):
		for i, x in enumerate(xs):
			q = rectangle(wide, tall)
			f = here.moved(x, y)
			m.loft("fixed", f"grid.well.{j}.{i}", np.array([f.ring(q, high), f.ring(kit.inset(q, 0.5), deep)]), "plate", closed=True, inside=f.at(0, 0, (high + deep) / 2), inward=True, smooth=False)
			m.flat("fixed", f"grid.pane.{j}.{i}", f, kit.inset(q, 0.4), deep, "screen")
	m.loft("fixed", "grid.side", np.array([here.ring(rectangle(right - left, y1 - y0) + [(left + right) / 2, (y0 + y1) / 2], z) for z in (0, high)]), "plate", closed=True, inside=here.at((left + right) / 2, (y0 + y1) / 2, 5), smooth=False)
	for k, (x, y) in enumerate([(a, b) for a in (240.7, 287, 333.4) for b in (55, 25.7)]):
		m.turned("fixed", f"grid.screw.{k}", face, x, y, [(1.7, -0.1), (1.7, 0.3), (0.6, 0.3), (0.5, -0.05)], "black", 10, smooth=False)
	u0, u1, v0, v1 = xs[0] - wide / 2, xs[-1] + wide / 2, ys[-1] - tall / 2, ys[0] + tall / 2
	m.screens["warning"] = [here.at(x, y, deep + 0.2) for x, y in ((u0, v1), (u1, v1), (u1, v0), (u0, v0))]
	for k, x in enumerate((226.5, 267)):
		m.turned("fixed", f"hole.warning.{k}", here, x, 85, [(2.4, -0.2), (2.4, 0.12)], "dark", 12)


def garmin(m):
	here = PLACE["display"]
	g = FITTINGS["garmin"]
	# the big display: a bezel with a post either side and a sloping foot
	high = 17.0
	opened(m, here, "bezel.display", g["display"], g["display_glass"], high, 0, "bezel", radius=4, corner=1, bevel=1.2, deep=high - 2.4)
	x0, y0, x1, y1 = g["display_glass"]
	x, y, wide, tall = size(g["display_glass"])
	m.frame("fixed", "bezel.display.lip", here.moved(x, y), rectangle(wide + 2.4, tall + 2.4, 1.6), rectangle(wide, tall, 1), high - 0.4, high + 0.7, "plate_edge", high - 1, 0.4)
	m.flat("fixed", "display.pane", here, rectangle(wide, tall) + [x, y], high - 2.4, "gloss")
	x, y, wide, tall = size(g["display_screen"])
	m.flat("fixed", "display.glass", here, rectangle(wide, tall) + [x, y], high - 2.3, "screen")
	m.screens["display"] = [here.at(x + a * wide / 2, y + b * tall / 2, high - 2.1) for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	f = here.moved(0, 0, high)
	lower = g["display"][1]
	m.solid("fixed", "bezel.display.foot", f, np.array([(112, -173), (106, -181), (108, -181.5), (346, -181.5), (353, -181), (347, -173)])[::-1], -0.3, 2.2, "bezel", 0.8)
	for k, side in enumerate((1, -1)):      # each post stands a little prouder, chamfered toward the glass
		a, b = (g["display"][0], x0 - 1.5) if side > 0 else (x1 + 1.5, g["display"][2])
		m.solid("fixed", f"bezel.display.post.{k}", f, rounded([(a, lower + 5), (b, lower + 15), (b, y1 - 4), (a, y1 - 7)] if side > 0 else [(b, lower + 5), (b, y1 - 7), (a, y1 - 4), (a, lower + 15)], 2.5), -0.3, 2.4, "bezel", 1.2)
	for k, (u, v) in enumerate(((88.2, -3.8), (87.5, -182), (373, -3.5), (373, -183))):
		cross(m, f"display.{k}", f, u, v, 2.4, "brass", 1.0)
	p = f.moved(0, 0, 2.4)
	m.key("display_power", p, 366.8, -18, 7.6, 7.6, proud=0.6, finish="black", travel=0.6, rim=0.6)
	arc = [(366.8 + 1.7 * np.sin(a), -18.2 + 1.7 * np.cos(a)) for a in np.radians(np.linspace(38, 322, 18))]
	lines(m, [arc, [(366.8, -17.4), (366.8, -15.2)]], p, 0.45, out=0.75, node="display_power")
	m.turned("fixed", "display.cell", p, 367, -39, [(2, -0.1), (2, 0.2), (1.4, 0.2)], "black", 12)
	for k, (v, long) in enumerate(((-78, 27), (-109, 26))):
		m.frame("fixed", f"slot.display.{k}", p.moved(366.8, v), rectangle(6.2, long + 2, 2.8), rectangle(4.4, long, 2.0), -0.1, 0.4, "bezel", 0.05, 0.2)
		m.flat("fixed", f"slot.display.{k}.floor", p.moved(366.8, v), rectangle(4.6, long + 0.2, 2.0), 0.1, "dark")
	dual(m, "display_left", p, 91, -162)
	dual(m, "display_right", p, 370.5, -160)
	word(m, "GARMIN", f, 228.5, -9.7, 4.3, out=-2.2)
	# the navigator
	here, high = PLACE["navigator"], 17.0
	opened(m, here, "bezel.navigator", g["navigator"], g["navigator_glass"], high, 0, "bezel", radius=2, corner=1, bevel=1.0, deep=high - 1.6)
	x, y, wide, tall = size(g["navigator_glass"])
	m.flat("fixed", "navigator.pane", here, rectangle(wide, tall) + [x, y], high - 1.6, "gloss")
	x, y, wide, tall = size(g["navigator_screen"])
	m.flat("fixed", "navigator.glass", here, rectangle(wide, tall) + [x, y], high - 1.5, "screen")
	m.screens["navigator"] = [here.at(x + a * wide / 2, y + b * tall / 2, high - 1.3) for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	f = here.moved(0, 0, high)
	word(m, "GARMIN", f, -30, -144.3, 2.8, out=-1.4)
	single(m, "navigator_volume", f, -101.7, -149, 4.4, 15)
	dual(m, "navigator", f, 43.3, -195)
	for name, v, tall in (("navigator_home", -164, 7), ("navigator_direct", -178, 5.6)):
		m.key(name, f, 43.5, v, 9.4, tall, proud=1.6, finish="key", travel=0.8, rim=0.7)
	m.text("HOME", f, 43.5, -164, 1.9, node="navigator_home", out=1.75)
	d = [(43.1 + 1.7 * np.cos(a), -178 + 1.4 * np.sin(a)) for a in np.radians(np.linspace(-90, 90, 9))]
	lines(m, [[(43.1, -176.6), *d[::-1], (43.1, -179.4), (43.1, -176.6)], [(40.6, -178), (47, -178)], [(45.8, -177), (47, -178), (45.8, -179)]], f, 0.4, node="navigator_direct", out=1.75)
	m.turned("fixed", "navigator.cell", f, 44, -147.6, [(3.2, -0.1), (3.2, 1.0), (2.2, 1.2), (2.0, 0.5)], "metal", 16, top="lens")
	m.frame("fixed", "slot.navigator", f.moved(-102.4, -180), rectangle(5.6, 28, 2.5), rectangle(3.6, 25.5, 1.6), -0.1, 0.5, "bezel", 0.05, 0.2)
	m.flat("fixed", "slot.navigator.floor", f.moved(-102.4, -180), rectangle(3.8, 25.8, 1.6), 0.1, "dark")
	m.turned("fixed", "navigator.screw", f, -102.4, -202.6, [(2.7, -0.1), (2.7, 0.2), (1.9, 0.2), (1.8, -0.02)], "dark", 14)
	# the round standby
	here = PLACE["standby"]
	x, y, radius = g["standby"]
	inner = g["standby_face"]
	m.turned("fixed", "bezel.standby", here, x, y, [(radius, 0), (radius, 11), (radius - 0.8, 13.5), (radius - 2.6, 14.6), (inner + 1.2, 14.6), (inner + 0.2, 13.6)], "bezel", 64, top="gloss", smooth=False)
	f = here.moved(x, y, 13.6)
	m.dials["standby"] = {"centre": f.at(0, 0, 0.25), "normal": f.normal, "up": f.up, "radius": inner}
	u, v = g["standby_knob"]
	lug = np.array([(u - 8, v + 3), (u - 6, v - 6), (u + 2, v - 9), (x - 22, y - 34), (x - 34, y - 20)], float)
	m.solid("fixed", "bezel.standby.lug", here, rounded(lug[::1] if kitwise(lug) else lug[::-1], 4), 0, 9, "bezel", 1.2)
	dual(m, "standby", here.moved(0, 0, 9), u, v, (6.2, 13), (4.6, 27), 8)
	for k, (a, b) in enumerate(((-203, 34.5), (-140, 34.5), (-140, -29))):
		cross(m, f"standby.{k}", here, a, b, 4.0, "steel", 3.2)


def kitwise(outline):
	q = np.asarray(outline, float)
	return np.sum(q[:, 0] * np.roll(q[:, 1], -1) - q[:, 1] * np.roll(q[:, 0], -1)) > 0


def word(m, words, face, u, v, height, out=0.15, **how):
	# A maker's name, spaced as Garmin's own
	m.text(words, face, u, v, height, out=out, **how)


def build(m):
	m.lit = "panel"
	sheet(m)
	engine(m)
	light(m)
	beacon(m)
	starter(m)
	rotor(m)
	warning(m)
	garmin(m)
