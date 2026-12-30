# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What fills the parts of the F-35's cockpit that no photo shows: the sills aft of the pilot's hands, the walls under them beside the
# elbows, the edges of the consoles, and the foot well. All of it is guessed (interior.json, `furnish`) from what a fighter keeps in such
# places and as thickly as the F/A-18C's own cockpit is filled, but for the sills' seam, screws and ports, which dvDem5529921 and
# dvFms2390272 show. Nothing here is a control. numpy only.
import numpy as np

from forms import banded, flat_pad, piped, rivets, webbing
from kit import Face, circle, inset, rectangle, rounded
from solids import box, rings, round_, unit

X, Y, Z = np.eye(3)
NODE = "fixed"


# --- small parts ---------------------------------------------------------------------------------
def upright(line, sign, s, z):
	# A face on a wall that runs fore and aft: line(s) is how far out it stands; looked at from the middle of the cockpit
	along = unit([1.0, float(line(s + 0.5)) - float(line(s - 0.5)), 0]) * [1, sign, 1]
	return Face([s, sign * float(line(s)), z], -sign * along, Z)


def turn(m, face, u, v, radius=0.15, finish="steel"):
	# A quarter-turn fastener in its dished seat
	m.flat(NODE, face, circle(radius * 1.45, 12) + [u, v], 0.005, "dark")
	m.screw(NODE, face, u, v, radius, finish, 0.03)


def panel(m, face, outline, turns=(), finish="black", high=0.045):
	# An access panel: a dark joint round it, its plate, its fasteners
	m.flat(NODE, face, inset(outline, -0.05), 0.004, "dark")
	m.solid(NODE, face, outline, 0.0, high, finish, 0.015)
	for u, v in turns:
		turn(m, face.moved(0, 0, high), u, v)


def plate(m, face, u, v, wide, tall, words=None, height=0.13, finish="satin"):
	# A placard: a thin plate, its corners riveted, its words (or, on a maker's plate, rows too small to read)
	f = face.moved(u, v)
	m.solid(NODE, f, rounded(rectangle(wide, tall), 0.05), 0.0, 0.025, finish, 0.008)
	rivets(m, NODE, [f.at(x * (wide / 2 - 0.09), y * (tall / 2 - 0.09), 0.025) for x in (-1, 1) for y in (-1, 1)], f.normal, 0.035, 0.012, "steel")
	if words:
		m.text(words, f, 0, 0, height, NODE, group="placard", out=0.03)
	else:
		for k, share in enumerate((0.7, 0.5, 0.62, 0.4)):
			y = tall * (0.27 - 0.18 * k)
			m.flat(NODE, f, rectangle(wide * share, min(tall * 0.07, 0.05)) + [-wide * (0.78 - share) / 2, y], 0.029, "dark")


def connector(m, face, u, v, radius, capped=True):
	# A round connector on its square flange: under a dust cap on a cord, or with its plug in. Where its cable leaves it, and which way
	f = face.moved(u, v)
	m.solid(NODE, f, rounded(rectangle(radius * 2.5, radius * 2.5), 0.09), 0.0, 0.07, "fitting", 0.02)
	rivets(m, NODE, [f.at(x * radius, y * radius, 0.07) for x in (-1, 1) for y in (-1, 1)], f.normal, 0.05, 0.02, "steel")
	m.turned(NODE, f, 0, 0, [(radius * 0.92, 0.07), (radius * 0.92, 0.3)], "bronze", 18)
	if capped:
		m.turned(NODE, f, 0, 0, [(radius * 1.0, 0.24), (radius * 1.05, 0.28), (radius * 1.05, 0.52), (radius * 0.94, 0.58), (radius * 0.5, 0.58), (radius * 0.45, 0.54)], "satin", 18)
		piped(m, NODE, [f.at(radius * 0.95, 0, 0.45), f.at(radius * 1.55, -radius * 0.5, 0.42), f.at(radius * 1.5, -radius * 1.25, 0.24), f.at(radius * 1.05, -radius * 1.05, 0.09)], 0.03, "cord", 5)
		return None
	m.turned(NODE, f, 0, 0, [(radius * 1.04, 0.26), (radius * 1.08, 0.3), (radius * 1.08, 0.5), (radius * 1.0, 0.54), (radius * 0.98, 0.72), (radius * 0.62, 0.92), (radius * 0.6, 1.1)], "steel", 18)
	return f.at(0, 0, 1.05), f.normal


def lead(m, start, places, radius, finish="rubber", bands=()):
	# A cable from a plug's back through some places
	at, way = start
	places = np.asarray(places, float)
	turn = max(radius * 2.2, 0.35)        # its elbow behind the plug, no tighter than it bends
	then = unit(places[0] - at - way * ((places[0] - at) @ way))
	elbow = [at + way * (0.1 + turn * np.sin(a)) + then * turn * (1 - np.cos(a)) for a in np.linspace(0, np.pi / 2, 5)]
	places = [p for p in places if (p - elbow[-1]) @ then > 0.1]
	line = piped(m, NODE, [at, *elbow, *places], radius, finish, 12, 44)
	banded(m, NODE, line, radius, [(share, 0.32, radius * 1.12, paint) for share, paint in bands])


def handle(m, face, u, v, wide, high=0.75, radius=0.11, upright_=False):
	# A bent rod to lift a box by, on its two feet
	f = face.moved(u, v)
	put = (lambda a, h: f.at(0, a, h)) if upright_ else (lambda a, h: f.at(a, 0, h))
	w, h = wide / 2, high
	piped(m, NODE, [put(-w, 0), put(-w, h * 0.6), put(-w + 0.12, h * 0.93), put(-w + 0.4, h), put(0, h), put(w - 0.4, h), put(w - 0.12, h * 0.93), put(w, h * 0.6), put(w, 0)], radius, "steel", 8, 26)
	for x in (-w, w):
		m.put(NODE, round_(put(x, 0), f.normal, [(0, radius * 2), (0.05, radius * 2), (0.09, radius * 1.3)], 12), "steel")


def unit_(m, face, wide, tall, deep, finish="satin"):
	# An equipment box on a wall: its case, the joint round its front, a fastener at each corner. Its front
	m.solid(NODE, face, rounded(rectangle(wide, tall), 0.14), -0.05, deep, finish, 0.07)
	for x in (-1, 1):        # the feet it is bolted down by
		m.solid(NODE, face, rounded(rectangle(0.55, tall * 0.55) + [x * (wide / 2 + 0.18), 0], 0.08), -0.02, 0.1, finish, 0.03)
		for v in (-tall * 0.16, tall * 0.16):
			m.screw(NODE, face.moved(0, 0, 0.1), x * (wide / 2 + 0.24), v, 0.1, "steel")
	f = face.moved(0, 0, deep)
	outer = rounded(rectangle(wide - 0.3, tall - 0.3), 0.1)
	m.frame(NODE, f, outer, inset(outer, 0.045), 0.0, 0.004, "dark", 0.0)
	for x in (-1, 1):
		for y in (-1, 1):
			m.screw(NODE, f, x * (wide / 2 - 0.32), y * (tall / 2 - 0.32), 0.1, "steel")
	return f


def clip(m, at, way, over, radius):
	# A loop clamp that holds a cable to a wall: its band and its foot, screwed down. over: away from the wall
	way, over = unit(way), unit(over)
	m.put(NODE, round_(np.asarray(at) - way * 0.16, way, [(0, radius + 0.05), (0.32, radius + 0.05)], 12), "satin")
	side = unit(np.cross(way, over))
	foot = Face(np.asarray(at) - over * radius + side * (radius + 0.22), side, way if np.cross(way, side) @ over > 0 else -way)
	m.solid(NODE, foot, rounded(rectangle(0.62, 0.32), 0.08), -0.02, 0.07, "satin", 0.02)
	m.screw(NODE, foot.moved(0, 0, 0.07), 0.1 if foot.across @ side > 0 else -0.1, 0, 0.09, "steel")


# --- the sills -------------------------------------------------------------------------------------
def sills(m, d, wall, height, reach, hole):
	# The top of each sill: the joints of its plates with their four screws, a covered slot to port; the wall under it: a long joint, small
	# screws above it, round ports. height(s): the sill's; reach(s): its depth to the skin; hole(face, u, v, radius) draws a port
	for sign in (1, -1):
		ports = d["ports"]["left" if sign > 0 else "right"]

		def top(s, out):
			along = unit([1.0, sign * (float(wall(s + 0.5)) - float(wall(s - 0.5))), float(height(s + 0.5)) - float(height(s - 0.5))])
			return Face([s, sign * (float(wall(s)) + out), float(height(s)) - 0.012], -sign * along, sign * Y)
		for s in d["joints"]["left" if sign > 0 else "right"]:
			deep = float(reach(s)) - 0.5
			f = top(s, deep / 2)
			m.flat(NODE, f, rectangle(0.045, deep - 0.25), 0.008, "dark")
			for x in (-0.8, 1.3):        # two either side, broad in the head
				for out in (1.06, min(2.64, deep - 1.0)):
					m.screw(NODE, f, -sign * x, out - deep / 2, 0.175, "steel", 0.02)
		edge = np.arange(d["seam"][0], d["seam"][1], 1.5)
		m.put(NODE, rings(np.array([[upright(wall, sign, s, float(height(s)) - 0.4).at(0, b, a) for a, b in ((-0.02, -0.022), (0.006, -0.022), (0.006, 0.022), (-0.02, 0.022))] for s in edge])), "dark")
		for s in np.arange(d["seam"][0] + 0.8, d["seam"][1] - 0.5, 2.15):
			if min(abs(s - p[0]) for p in ports) > 0.9:
				m.screw(NODE, upright(wall, sign, s, float(height(s)) - 0.68), 0, 0, 0.085, "screw", 0.02)
		for s, z, radius in ports:
			hole(upright(wall, sign, s, z), 0, 0, radius)
	s0, s1 = d["slot"]
	along = lambda s, out: np.array([s, float(wall(s)) + out, float(height(s)) - 0.012])
	f = Face(along((s0 + s1) / 2, 1.55), -unit(along(s1, 1.55) - along(s0, 1.55)), Y)
	outer = rounded(rectangle(s1 - s0 + 0.5, 1.25), 0.2)
	m.frame(NODE, f, outer, rounded(rectangle(s1 - s0, 0.72), 0.2), 0.0, 0.07, "satin", 0.0, 0.02)
	m.flat(NODE, f, rounded(rectangle(s1 - s0 + 0.02, 0.74), 0.2), 0.012, "dark")
	for x in np.linspace(-1, 1, 5):
		m.solid(NODE, f, rectangle(0.1, 0.7) + [x * (s1 - s0) * 0.42, 0], 0.0, 0.05, "satin", 0.01)


# --- the walls beside the elbows ---------------------------------------------------------------------
def walls(m, d, wall):
	for sign, side in ((1, "left"), (-1, "right")):
		for s, z, wide, tall, words, high in d[side]["placards"]:
			plate(m, upright(wall, sign, s, z), 0, 0, wide, tall, words, high)
	# to port the intercom's box: two leads down to the loom, a third connector capped
	c = d["left"]["box"]
	f = unit_(m, upright(wall, 1, *c["at"]), *c["size"])
	plate(m, f, 0.75, 0.62, 1.7, 0.5, c["words"], 0.14)
	plate(m, f, 0.8, 0.0, 1.3, 0.45, None, finish="fitting")
	for k, u in enumerate((-1.45, -0.35)):
		start = connector(m, f, u, 0.35, 0.3, False)
		q = lambda a, b, h: f.at(u + a, b, h)
		lead(m, start, [q(0.1, -1.1, 1.35), q(0.35, -2.0, 0.7), q(1.2 + 0.4 * k, -2.75, -0.2), q(2.6, -3.05 - 0.2 * k, -0.7)], 0.13, "rubber", [(0.3, "yellow"), (0.62, "white")])
	connector(m, f, 0.75, -0.72, 0.26)
	# and a service plate behind it, its connectors capped
	c = d["left"]["service"]
	f = upright(wall, 1, *c["at"])
	outer = rounded(rectangle(*c["size"]), 0.12)
	w, h = c["size"][0] / 2 - 0.22, c["size"][1] / 2 - 0.22
	panel(m, f, outer, [(x, y) for x in (-w, w) for y in (-h, h)], "satin", 0.08)
	f = f.moved(0, 0, 0.08)
	for v, words in ((0.55, c["words"][0]), (-0.62, c["words"][1])):
		connector(m, f, -0.35, v, 0.34)
		m.text(words, f, 0.62, v, 0.12, NODE, group="placard", out=0.008)
	# to starboard the receptacle for the memory cassettes: two in their slots, each with its bail, a lid's hinge over them
	c = d["right"]["cassettes"]
	f = unit_(m, upright(wall, -1, *c["at"]), *c["size"])
	wide, tall, _ = c["size"]
	for k, x in enumerate((-1, 1)):
		g = f.moved(x * wide * 0.215, -0.15)
		m.frame(NODE, g, rounded(rectangle(1.8, 1.75), 0.1), rounded(rectangle(1.56, 1.45), 0.06), -0.01, 0.07, "satin", -0.0, 0.02)
		m.flat(NODE, g, rectangle(1.6, 1.5), 0.012, "dark")
		m.solid(NODE, g, rounded(rectangle(1.42, 1.3), 0.06), 0.0, 0.16, "black", 0.03)
		h_ = g.moved(0, 0, 0.16)
		handle(m, h_, 0, -0.22, 0.95, 0.36, 0.055)
		m.flat(NODE, h_, rectangle(0.9, 0.3) + [0, 0.36], 0.006, "cream")
		m.text(c["words"][k + 1], h_, 0, 0.36, 0.16, NODE, group="stencil", out=0.01)
	plate(m, f, 0, tall / 2 - 0.42, 2.3, 0.4, c["words"][0], 0.14)
	m.put(NODE, round_(f.at(-wide / 2 + 0.5, tall / 2 - 0.02, 0.02), f.across, [(0, 0.09), (wide - 1.0, 0.09)], 10), "steel")
	# and behind it a finned converter, its lead run forward in clips
	c = d["right"]["converter"]
	base = upright(wall, -1, *c["at"])
	f = unit_(m, base, *c["size"], "satin")
	for u in np.linspace(-c["size"][0] / 2 + 0.55, c["size"][0] / 2 - 0.55, 6):
		m.solid(NODE, f, rectangle(0.1, c["size"][1] - 0.95) + [u, 0.18], -0.02, 0.14, "satin", 0.02)
	plate(m, f, 0, -c["size"][1] / 2 + 0.3, 1.2, 0.3, None, finish="fitting")
	g = upright(wall, -1, *c["lead"][-1])        # where it goes through the wall, in a collar
	piped(m, NODE, [upright(wall, -1, s, z).at(0, 0, 0.2) for s, z in c["lead"][:-1]] + [g.at(0, 0, 0.3), g.at(0, 0, -0.1)], 0.13, "webbing", 9)
	m.turned(NODE, g, 0, 0, [(0.33, 0.0), (0.33, 0.07), (0.25, 0.1), (0.22, 0.24), (0.13, 0.26)], "satin", 18)
	for s, z in c["clips"]:
		g = upright(wall, -1, s, z)
		clip(m, g.at(0, 0, 0.2), X, g.normal, 0.15)


# --- the consoles --------------------------------------------------------------------------------------
def consoles(m, d, top, plated):
	# The joints and fasteners of the consoles' plates. top: the consoles' top, a place on it (to the right, forward); plated(s0, s1, y0, y1)
	# an outline on it by station and buttline to port
	flank = lambda sign, s, z: Face([s, sign * 9.62, z], -sign * X, Z)        # a console's inner side, looked at from the seat
	for side, sign in (("left", 1), ("right", -1)):
		c = d[side]
		on = lambda *box_: plated(*box_) * [sign, 1]
		for s0, s1, y0, y1, high in c["joints"]:
			m.flat(NODE, top.moved(0, 0, high), on(s0, s1, y0, y1), 0.006, "dark")
		for s, y, high in c["turns"]:
			turn(m, top.moved(0, 0, high), -y * sign, -s)
		for s0, s1, y0, y1, high in c["lips"]:        # raised edges
			m.solid(NODE, top, on(s0, s1, y0, y1), -0.02, high, "grey", 0.04)
		for s, y, radius, high in c["holes"]:
			m.flat(NODE, top.moved(0, 0, high), circle(radius, 14) + [-y * sign, -s], 0.006, "dark")
		for s, y, wide, tall, words, high in c["placards"]:
			plate(m, top.moved(0, 0, high), -y * sign, -s, wide, tall, words, 0.12)
		for s0_, s1_, y0, y1 in c.get("covers", ()):        # blank plates over what is not fitted, a fastener at each corner
			w, h = (y1 - y0) / 2, (s1_ - s0_) / 2
			panel(m, top.moved(-sign * (y0 + y1) / 2, -(s0_ + s1_) / 2, 0), rounded(rectangle(2 * w, 2 * h), 0.2), [(x * (w - 0.35), v * (h - 0.35)) for x in (-1, 1) for v in (-1, 1)])
		# the angle down its inner edge, riveted
		s0, s1 = d["edge"]
		z = float(top.middle[2])
		m.put(NODE, rings([[[s, sign * y, z + h] for y, h in ((10.25, 0.0), (10.25, 0.06), (9.53, 0.06), (9.53, -0.75), (9.6, -0.75), (9.6, 0.0))] for s in np.linspace(s0, s1, 5)]), "satin")
		rivets(m, NODE, [[s, sign * 9.9, z + 0.06] for s in np.arange(s0 + 0.5, s1, 1.25)], Z, 0.08, 0.03)
		rivets(m, NODE, [[s, sign * 9.53, z - 0.45] for s in np.arange(s0 + 1.1, s1, 1.25)], [0, -sign, 0], 0.08, 0.03)
		for s, z_, wide, tall in d["flanks"]:        # panels in its inner side, beside the seat
			w, h = wide / 2 - 0.3, tall / 2 - 0.3
			panel(m, flank(sign, s, z_), rounded(rectangle(wide, tall), 0.2), [(x, y) for x in (-w, 0, w) for y in (-h, h)])


# --- the foot well --------------------------------------------------------------------------------------
def well(m, d, floor):
	# On each wall between its ribs: panels, a box with its leads, a stowage pouch; plates over the floor
	for side, sign in (("left", 1), ("right", -1)):
		face = lambda s, z: Face([s, sign * d["wall"], floor + z], -sign * X, Z)
		for s, z, wide, tall in d["panels"]:
			w, h = wide / 2 - 0.28, tall / 2 - 0.28
			panel(m, face(s, z), rounded(rectangle(wide, tall), 0.2), [(x, y) for x in (-w, w) for y in (-h, 0, h)])
			plate(m, face(s, z).moved(0, 0, 0.045), 0, h * 0.45, 1.3, 0.55, None, finish="fitting")
		c = d["box"][side]
		f = unit_(m, face(*c["at"]), *c["size"])
		plate(m, f, 0, c["size"][1] / 2 - 0.62, 2.0, 0.5, c["words"], 0.16)
		handle(m, f, 0, -0.05, 1.9)
		for u in (-0.95, 0.95):
			start = connector(m, f, u, -c["size"][1] / 2 + 0.85, 0.36, False)
			lead(m, start, [f.at(u, -c["size"][1] / 2 - 0.2, 0.95), f.at(u + 0.5, -c["size"][1] / 2 - 1.5, 0.1), f.at(u + 1.9, -c["size"][1] / 2 - 2.1, -0.45)], 0.17, "rubber", [(0.35, "yellow")])
		if side == "right":        # a pouch for charts and gloves, its flap strapped down
			s, z, wide, tall = d["pouch"]
			f = face(s, z)
			flat_pad(m, NODE, f.at(0, 0, 0.1), X, f.normal, wide, tall, 0.75, "cloth", round_=0.5, crown=0.3, uneven=0.09, cells=0.35)
			flat_pad(m, NODE, f.at(0, tall * 0.31, 0.72), X, unit(f.normal + 0.12 * Z), wide + 0.1, tall * 0.42, 0.2, "cloth", round_=0.3, crown=0.2, uneven=0.05, cells=0.35)
			for x in (-wide * 0.28, wide * 0.28):
				webbing(m, NODE, [f.at(x, tall * 0.5, 0.3), f.at(x, tall * 0.4, 0.97), f.at(x, 0, 1.08), f.at(x, -tall * 0.3, 0.92)], 0.6, "webbing", f.normal, 0.05, 14)
				m.solid(NODE, f.moved(x, -tall * 0.1, 1.05), rounded(rectangle(0.85, 0.5), 0.08), 0.0, 0.14, "black", 0.03)
	f = Face([0, 0, floor], -Y, -X)
	for s in d["floor"]["joints"]:
		m.flat(NODE, f, rectangle(16.5, 0.05) + [0, -s], 0.012, "dark")
		for y in np.arange(-7.8, 8, 1.95):
			m.screw(NODE, f, y, -s - 0.45, 0.12, "steel", 0.025)
	for s, y, wide, tall in d["floor"]["covers"]:        # a plate either side over what runs beneath, between the treadplate and the pedals
		w, h = wide / 2 - 0.35, tall / 2 - 0.35
		for sign in (1, -1):
			panel(m, f.moved(sign * y, -s), rounded(rectangle(wide, tall), 0.3), [(x, v) for x in (-w, 0, w) for v in (-h, h)], "satin", 0.07)
