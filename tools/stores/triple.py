# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The LAU-88A/A triple Maverick launcher: three rails, one below and one out from each shoulder, on two arched frames, the
# electronics box between the after one and the lower rail. Sizes from facts.json. numpy only.
import numpy as np

import forms
from forms import FACTS, INCH, kit, value

KINDS = list(FACTS["triple"])
LAYOUT = FACTS["layout"]["triple"]
R, CAP, FRAME, BOX, TAIL, SPRING = (LAYOUT[k] for k in ("rail", "cap", "frame", "box", "tail", "spring"))
MIDDLE = LAYOUT["middle"]      # midway between the lugs
END = value(FACTS["triple"]["lau88"]["length"])
SIDES = ("left", "centre", "right")
MOUNT = (52.0, 6.0)      # an AGM-65's own mount: inches aft of its nose and up from its axis (../maverick/facts.json)
AFT = np.array([1.0, 0, 0])


class Rail:
	# A rail's own frame: a station, across it to its round's right, and up from its round's axis to the rail and past it
	def __init__(self, side):
		self.side = side
		out, down = R["side"]
		self.axis = np.array({"left": [0, -out, down], "centre": [0, 0, R["low"]], "right": [0, out, down]}[side], float)
		self.up = np.array({"left": [0, 1.0, 0], "centre": [0, 0, 1.0], "right": [0, -1.0, 0]}[side])
		self.right = np.cross(self.up, AFT)
		self.high = 1 if side == "right" else -1      # which edge is uppermost; on the lower rail, port

	def at(self, s, across, up):
		s, across, up = np.broadcast_arrays(np.asarray(s, float), np.asarray(across, float), np.asarray(up, float))
		return self.axis + s[..., None] * AFT + across[..., None] * self.right + up[..., None] * self.up

	def face(self, way, s, across, up):
		# A face looking up, down to the round, right, left, fore or aft
		look = {"up": self.up, "down": -self.up, "right": self.right, "left": -self.right, "aft": AFT, "fore": -AFT}[way]
		top = self.up if way in ("fore", "aft", "right", "left") else self.right
		return kit.Face(self.at(s, across, up), np.cross(top, look), top)

	def ring(self, s, half, low, high, radius, steps=3):
		return self.at(s, *(kit.rectangle(2 * half, high - low, radius, steps) + [0, (low + high) / 2]).T)


def line(points, x):
	return np.interp(x, *np.array(points, float).T)


def build(kind):
	m = forms.Store([(0, 1), (END, 1)])
	m.part("body")
	for side in SIDES:
		rail = Rail(side)
		beam(m, rail)
		cap(m, rail)
		tail(m, rail)
		spring(m, rail)
	frames(m)
	box(m)
	for i in range(2):
		s, spec = MIDDLE + (i - 0.5) * value(FACTS["triple"][kind]["lugs"]), LAYOUT["lug"]
		m.tall("body", f"lug.{i}", s, 0.0, spec)
		up = kit.Face((s, 0, 0), (1, 0, 0), (0, 1, 0))
		m.turned("body", f"lug.boss.{i}", up, 0, 0, [(spec["boss"] + 0.35, -0.6), (spec["boss"] + 0.08, -0.12), (spec["boss"], 0.0)], "pale", 32, smooth=False)
	return m


# --- a rail ----------------------------------------------------------------------------
def beam(m, rail):
	name, half, back = f"rail.{rail.side}", R["half"], R["back"]
	b = R["bars"]
	(inner, outer), (low, high) = b["across"], b["up"]
	first, second, third = R["clamp"]
	# its body from the cap's joint to the tail's: a channel, its slot open toward the round
	foot, deep, edge = high - 0.02, R["slot"], 0.14
	ring = lambda s: [rail.at(s, x, y) for x, y in (
		(-inner, deep), (-inner, foot), (-half, foot), (-half, back - edge), (-half + edge, back), (half - edge, back), (half, back - edge), (half, foot), (inner, foot), (inner, deep))]
	m.loft("body", name, np.array([ring(s) for s in np.linspace(R["joint"] + 0.03, first + 0.1, 5)]), "pale", closed=True, along=4, round_=10, smooth=False)
	rings = [rail.ring(s, half, 6.3, back, edge, 1) for s in (third - 0.1, R["tail"])]
	m.loft("body", f"{name}.after", np.array(rings), "pale", closed=True, round_=4, smooth=False)
	m.cap("body", f"{name}.after.end", rings[1], "pale", rings[0].mean(0))
	m.flatted("body", f"{name}.end", [rail.at(R["joint"] + 0.03, x, y) for x, y in ((-half, high), (half, high), (half, back), (-half, back))], "pale", rail.at(20, 0, 7))
	# the bars the round's shoes hook on, their fore ends cut back outward
	for word, way in (("right", 1), ("left", -1)):
		c = b["chamfer"]
		outline = lambda y, by=0.0: [rail.at(s, way * x, y) for s, x in ((b["from"] + by, inner + by), (b["from"] + by, outer - 0.62), (b["from"] + c + by, outer - by), (b["to"] - by, outer - by), (b["to"] - by, inner + by))]
		m.prism("body", f"{name}.bar.{word}", outline(low + 0.05), outline(high), "rail", bevel=(outline(low, 0.05), outline(high)))
		# the stop their after end runs into
		m.box("body", f"{name}.stop.{word}", rail.at(b["to"] + 0.55, way * (outer - 0.55), low + 0.25), (0.55, 0.4, 0.3), "steel", axes=[AFT, rail.right, rail.up], bevel=0.05)
	m.flat("body", f"{name}.slot", rail.face("down", (b["from"] + first) / 2, 0, R["slot"] - 0.02), kit.rectangle(first - R["joint"] - 0.4, 2 * inner + 0.02), 0.0, "dark")
	# the clamp round it, in two steps
	for k, (a, z, wide, foot, top) in enumerate(((first, second, half + 0.2, 6.13, back + 0.07), (second - 0.02, third, half + 0.34, 6.08, back + 0.14))):
		rings = [rail.ring(s, wide - by, foot + by, top - by, 0.16) for s, by in ((a, 0.06), (a + 0.06, 0), (z - 0.06, 0), (z, 0.06))]
		m.loft("body", f"{name}.clamp.{k}", np.array(rings), "pale", closed=True, round_=4, smooth=False)
		for word, ring, other in (("fore", rings[0], rings[-1]), ("aft", rings[-1], rings[0])):
			m.cap("body", f"{name}.clamp.{k}.{word}", ring, "pale", other.mean(0))
	for way, word in ((1, "right"), (-1, "left")):
		for k, s in enumerate(((first + second) / 2, (second + third) / 2)):
			m.bolt("body", f"{name}.clamp.bolt.{word}.{k}", rail.face(word, s, way * (half + (0.2, 0.34)[k]), 7.1), 0.24, 0.14, "steel", washer=0.36)
	# the rod that drives the round's connector
	rod = 6.28
	m.tube("body", f"{name}.rod", rail.at([b["to"] - 0.3, 80, TAIL["housing"]["from"] + 0.3], 0, rod - 0.06), 0.14, "steel", 12)
	for k, s in enumerate((77.2, 82.6)):
		m.tube("body", f"{name}.rod.collar.{k}", rail.at([s, s + 0.7], 0, rod - 0.02), 0.22, "steel", 14)


def cap(m, rail):
	# Its nose: from behind a blunt arrow, thinning toward its round; behind the bars' fore ends it covers them
	name, first, face = f"rail.{rail.side}.cap", R["bars"]["from"], R["face"]
	rings = []
	for s in (0.0, 0.05, 0.12, 0.25, 0.45, 0.8, 1.2, 1.8, 2.4, 3.1, 3.8, 4.7, first - 0.08, first - 0.06, 6.5, 8.0, R["joint"]):
		half, back, low = float(line(CAP["half"], s)), float(line(CAP["back"], s)), face if s < first - 0.07 else R["bars"]["up"][1]
		low += 0.12 * max(0.0, 1 - s / 0.25)
		q = kit.rectangle(2, 2, 0.0)
		# its back's edges rounded more toward the tip, its edges toward the round nearly sharp
		r, k = float(np.interp(s, [0, 3, 6], [0.42, 0.42, 0.2])), 0.08
		r = min(r, (back - low) * 0.6, half * 0.7)
		turn = np.linspace(0, np.pi / 2, 6)
		upper = [(half - r + r * np.cos(t), back - r + r * np.sin(t)) for t in turn]
		lower = [(half - k, low), (half, low + k)]
		side = lower + upper
		rings.append(rail.at(s, *np.array(side + [(-x, y) for x, y in side[::-1]]).T))
	m.loft("body", name, np.array(rings), "pale", closed=True, along=1, round_=1)
	m.cap("body", f"{name}.tip", rings[0], "pale", rings[6].mean(0))
	m.cap("body", f"{name}.aft", rings[-1], "pale", rings[-3].mean(0))
	for k, s in enumerate(CAP["bolts"]):
		f = rail.face("up", s, 0, float(line(CAP["back"], s)))
		m.turned("body", f"{name}.bolt.{k}", f, 0, 0, [(0.3, -0.05), (0.3, 0.03), (0.24, 0.07)], "steel", 16, smooth=False)


def tail(m, rail):
	# Behind the rail's last joint: its rounded end, and the housing that puts the plug into the round's base
	name, h, axis = f"rail.{rail.side}.tail", TAIL["housing"], TAIL["housing"]["axis"]
	rings = []
	for s in (R["tail"] + 0.03, 84, 87, 89.4, 90.4, 91.0, 91.6, 92.1, 92.6, 92.95, 93.2, 93.35, END):
		half, back = float(line(TAIL["half"], s)), float(line(TAIL["back"], s))
		rings.append(rail.ring(s, half, 6.2, back, min(0.14 + 0.5 * np.clip((s - 89) / 4, 0, 1), half * 0.6, (back - 6.2) * 0.45)))
	m.loft("body", name, np.array(rings), "pale", closed=True, along=2, round_=4)
	m.cap("body", f"{name}.fore", rings[0], "pale", rings[2].mean(0))
	m.cap("body", f"{name}.end", rings[-1], "pale", rings[2].mean(0))

	def section(share, low, half):
		# The housing's: square at the rail, round toward the round
		c = h["corner"] * share
		turn = np.radians(np.linspace(0, -90, 8))
		side = [(half, 6.35)] + [(half - c + c * np.cos(t), low + c + c * np.sin(t)) for t in turn]
		return np.array(side + [(-x, y) for x, y in side[::-1]])
	rows = [(h["from"], 0.92, h["low"] + 0.12, h["half"] - 0.12), (h["from"] + 0.12, 1, h["low"], h["half"]), (91.4, 1, h["low"], h["half"])]
	rows += [(s, 1, h["low"] + 1.5 * k, h["half"] - 0.75 * k) for s, k in ((92.0, 0.06), (92.5, 0.2), (92.9, 0.42), (93.2, 0.7), (END - 0.03, 1.0))]
	rings = [rail.at(s, *section(share, low, half).T) for s, share, low, half in rows]
	m.loft("body", f"{name}.housing", np.array(rings), "shade", closed=True, along=2, round_=3)
	m.cap("body", f"{name}.housing.fore", rings[0], "shade", rings[2].mean(0))
	m.cap("body", f"{name}.housing.aft", rings[-1], "shade", rings[2].mean(0))
	for word, path, finish in (("collar", TAIL["collar"], "steel"), ("plug", TAIL["plug"], "plug"), ("shell", TAIL["shell"], "black")):
		start, finish_ = path[-1][0], finish
		f = rail.face("fore", start, 0, axis)
		m.turned("body", f"{name}.{word}", f, 0, 0, [(r, start - s) for s, r in path[::-1]], finish_, 28, smooth=False)
	for k, (x, y) in enumerate(((1.35, 5.6), (-1.35, 5.6), (1.35, 3.4), (-1.35, 3.4))):
		m.bolt("body", f"{name}.housing.screw.{k}", rail.face("fore", h["from"] + 0.02, x, y), 0.17, 0.1, "steel")


def spring(m, rail):
	# On its upper edge: a coil on a rod between two collars, and the channel that carries on aft of it
	name, h = f"rail.{rail.side}.spring", rail.high
	first, last = SPRING["rod"]
	a, z = SPRING["coil"]
	across = R["half"] + 0.34 + 0.68
	at = lambda s, x=0.0, y=0.0: rail.at(s, h * (across + x), SPRING["up"] + y)
	m.tube("body", f"{name}.rod", at(np.array([first, 75, last])), 0.3, "steel", 16)
	for k, (s, long, r, finish) in enumerate(((first + 0.2, 0.55, 0.5, "steel"), (a - 0.75, 0.75, 0.8, "arm"), (z, 0.6, 0.85, "arm"))):
		m.tube("body", f"{name}.collar.{k}", at(np.array([s, s + long])), r, finish, 24)
	t = np.linspace(0, 1, 5 * 16 + 1)
	coil = np.array([at(a + 0.06 + (z - a - 0.12) * v, 0.56 * np.cos(10 * np.pi * v), 0.56 * np.sin(10 * np.pi * v)) for v in t])
	m.tube("body", f"{name}.coil", coil, 0.13, "bright", 8)
	# what it stands on
	for k, (s, long) in enumerate(((a - 0.7, 0.62), (z + 0.03, 0.5))):
		m.box("body", f"{name}.foot.{k}", at(s + long / 2, -0.55, 0), (long / 2, 0.5, 0.52), "pale", axes=[AFT, h * rail.right, rail.up], bevel=0.06)
	b, c = SPRING["channel"]
	m.box("body", f"{name}.channel", rail.at((b + c) / 2, h * (R["half"] + 0.18), SPRING["up"]), ((c - b) / 2, 0.25, 0.42), "pale", axes=[AFT, h * rail.right, rail.up], bevel=0.12)
	for k, s in enumerate((b + 1.2, (b + c) / 2, c - 1.2)):
		m.box("body", f"{name}.strap.{k}", rail.at(s, h * (R["half"] + 0.2), SPRING["up"]), (0.3, 0.28, 0.62), "steel", axes=[AFT, h * rail.right, rail.up], bevel=0.05)


# --- what holds them -------------------------------------------------------------------
def outline(post, by=0.0):
	# A frame's across the launcher, drawn in by a bevel: the crown, an arm falling to a pad on each side, and, where it has
	# one, the post to the lower rail
	half = [tuple(p) for p in FRAME["half"]]
	half = half + [(FRAME["foot"], R["low"] + R["back"] - 0.02)] if post else half[:13] + [(2.9, -3.24)]
	corners = np.array(half[1:] + [(-y, z) for y, z in half[:0:-1]])
	soft = [9.0, 7.0, 4.0, 1.6, 0.5, 0.3, 0.05, 0.05, 0.4, 3.0, 9.0, 9.0, 1.6, 1.4, 4.0, 4.0, 1.2, 0]
	soft = np.array(soft if post else soft[:12] + [0])
	return kit.rounded(kit.inset(corners, by), np.concatenate([soft, soft[::-1]]), 5)      # drawn in first: a rounded corner tighter than the bevel would cross itself


def frames(m):
	bevel = FRAME["bevel"]
	for word, post in (("forward", True), ("after", False)):
		(a, z), wide, thin = FRAME[word], outline(post), outline(post, bevel)
		place = lambda s, q: np.concatenate([np.full((len(q), 1), s), q], 1)
		m.prism("body", f"frame.{word}", place(a + bevel, wide), place(z - bevel, wide), "pale", bevel=(place(a, thin), place(z, thin)), smooth=True)
		# a bolt through each arm near either end, and two through each pad
		for side, k in (("right", 1), ("left", -1)):
			slope = np.array([0, 1.8, -1.1]) / np.hypot(1.8, 1.1)
			for i, s in enumerate((a + 1.7, z - 1.9)):
				f = kit.Face((s, k * 4.7, -1.55), AFT, slope * [1, k, 1])
				f = f if f.normal[2] > 0 else kit.Face(f.middle, -AFT, f.up)
				m.turned("body", f"frame.{word}.arm.bolt.{side}.{i}", f, 0, 0, [(0.62, -0.12), (0.62, 0.05), (0.55, 0.1), (0.3, 0.1), (0.3, 0.26), (0.22, 0.32)], "steel" if i else "pale", 20, smooth=False)
			for i, s in enumerate((a + 1.4, (a + z) / 2, z - 1.4)):
				f = kit.Face((s, k * 8.12, -5.7), AFT, np.cross((0, -k, 0), AFT))
				m.bolt("body", f"frame.{word}.pad.bolt.{side}.{i}", f, 0.26, 0.2, "steel", washer=0.36)
	a = FRAME["forward"][0]
	face = kit.Face((a, 0, FRAME["bolt"]), (0, 1, 0), (0, 0, 1))
	face = face if face.normal[0] < 0 else kit.Face(face.middle, (0, -1, 0), (0, 0, 1))
	m.solid("body", "frame.forward.boss", face, kit.rounded([(1.15, -0.7), (0.75, 0.75), (-0.75, 0.75), (-1.15, -0.7)], 0.25, 3), -0.1, 0.12, "pale", bevel=0.06)
	m.bolt("body", "frame.forward.bolt", face.moved(0, 0, 0.12), 0.3, 0.2, "steel", washer=0.42)
	for i, (y, z) in enumerate(((8.42, -2.7), (8.48, -5.85))):
		for side, k in (("right", 1), ("left", -1)):
			m.turned("body", f"frame.forward.pin.{side}.{i}", face.moved(k * y * face.across[1], z - FRAME["bolt"]), 0, 0, [(0.17, -0.05), (0.17, 0.05), (0.12, 0.08)], "steel", 12, smooth=False)


def box(m):
	# The electronics box: under the after frame's crown at first, then up level with it, standing on the lower rail
	half, foot, top = BOX["half"], R["low"] + R["back"] - 0.03, BOX["top"]
	step = FRAME["after"][1] - 0.3

	def ring(s, high, by=0.0, corner=0.45):
		q = [(half - by, foot), *((half - by - corner + corner * np.cos(t), high - by - corner + corner * np.sin(t)) for t in np.linspace(0, np.pi / 2, 5))]
		return np.array([(s, y, z) for y, z in q + [(-y, z) for y, z in q[::-1]]])
	for word, rings in (("fore", [ring(BOX["from"], -1.3, 0.08), ring(BOX["from"] + 0.08, -1.3), ring(step + 0.2, -1.3)]), ("aft", [ring(step, top), ring((step + BOX["to"]) / 2, top), ring(BOX["to"] - 0.08, top), ring(BOX["to"], top, 0.08)])):
		m.loft("body", f"box.{word}", np.array(rings), "pale", closed=True, along=1, round_=3, smooth=True)
		m.flatted("body", f"box.{word}.front", rings[0], "pale", rings[-1].mean(0))
		m.flatted("body", f"box.{word}.back", rings[-1], "pale", rings[0].mean(0))
	# its front's cover, and the two bolts that hold it
	wide, high, low = BOX["cover"]
	face = kit.Face((BOX["from"], 0, (high + low) / 2), (0, -1, 0), (0, 0, 1))
	face = face if face.normal[0] < 0 else kit.Face(face.middle, (0, 1, 0), (0, 0, 1))
	m.solid("body", "box.cover", face, kit.rectangle(2 * wide, high - low, 0.8, 5), -0.05, 0.12, "shade", bevel=0.05)
	y, z = BOX["bolts"]
	for k in (1, -1):
		m.turned("body", f"box.cover.bolt.{k}", face.moved(k * y, z - (high + low) / 2, 0.12), 0, 0, [(0.36, -0.02), (0.36, 0.06), (0.24, 0.1), (0.24, 0.24), (0.18, 0.28)], "bright", 16, smooth=False)
	# the rivets under its top's edges, and round its after end
	first, last, count = BOX["rivets"]
	for side, k in (("right", 1), ("left", -1)):
		f = kit.Face((0, k * half, 0), AFT, np.cross((0, k, 0), AFT))
		f = kit.Face(f.middle, f.across, f.up if f.up[2] > 0 else -f.up) if f.up[2] > 0 else kit.Face(f.middle, -AFT, (0, 0, 1))
		for i, s in enumerate(np.linspace(first, last, count)):
			m.turned("body", f"box.rivet.{side}.{i}", kit.Face((s, k * half, top - 0.75), f.across, f.up), 0, 0, [(0.13, -0.05), (0.13, 0.02), (0.08, 0.05)], "pale", 10)
		# the arm from its side to the shoulder rail's lower edge, and its foot there
		a, z_, under, over = BOX["arm"]
		m.box("body", f"arm.{side}", ((a + z_) / 2, k * 6.0, (under + over) / 2), ((z_ - a) / 2, 3.2, (over - under) / 2), "pale", bevel=0.12)
		edge = R["side"][1] - R["half"]
		m.box("body", f"arm.foot.{side}", ((a + z_) / 2, k * 9.5, (under + edge) / 2), ((z_ - a) / 2 + 0.35, 0.7, (edge - under) / 2 + 0.1), "pale", bevel=0.12)
		m.bolt("body", f"arm.bolt.{side}", kit.Face(((a + z_) / 2, k * 9.5, under - 0.1), AFT, (0, -1, 0)), 0.3, 0.2, "steel", washer=0.45)
	back = kit.Face((BOX["to"], 0, -5.2), (0, 1, 0), (0, 0, 1))
	m.solid("body", "box.lid", back, kit.rectangle(4.8, 7.0, 0.5, 4), -0.05, 0.1, "pale", bevel=0.04)
	for i, (y, z) in enumerate((y, z) for y in (-2.0, 2.0) for z in (-3.1, 0, 3.1)):
		m.bolt("body", f"box.lid.bolt.{i}", back.moved(y, z, 0.1), 0.17, 0.12, "steel")
	# the connector the pylon's cable comes to
	up = kit.Face((BOX["plug"], 0, top), (1, 0, 0), (0, 1, 0))
	m.solid("body", "box.flange", up, kit.rectangle(2.2, 2.2, 0.35), -0.04, 0.14, "steel", bevel=0.04)
	m.turned("body", "box.plug", up, 0, 0, [(0.85, 0.1), (0.85, 0.8), (0.78, 0.86), (0.66, 0.86), (0.66, 0.4)], "plug", 24, top="dark", smooth=False)
	for i, (u, v) in enumerate(((-0.85, -0.85), (0.85, -0.85), (0.85, 0.85), (-0.85, 0.85))):
		m.turned("body", f"box.flange.screw.{i}", up.moved(u, v, 0.14), 0, 0, [(0.13, -0.02), (0.13, 0.05), (0.08, 0.08)], "bright", 10)


# --- what the game reads ---------------------------------------------------------------
ABOUT = "midway between its lugs, on the crown they stand on; stations are inches aft of the rails' tips"


def gravity(kind):
	return LAYOUT["hang"]["gravity"]


def points(kind, place, turned):
	facts, seats = {k: value(v) for k, v in FACTS["triple"][kind].items()}, {}
	for side in SIDES:
		rail = Rail(side)
		seats[side] = {"top": place(rail.at(MOUNT[0] - R["ahead"], 0, MOUNT[1])), "forward": turned(-AFT), "up": turned(rail.up)}
	low = Rail("centre")
	return {
		"length": round(facts["length"] * INCH, 5), "width": round(facts["width"] * INCH, 5),
		"nose": place(low.at(0, 0, R["face"])), "tail": place(low.at(END, 0, R["face"])), "gravity": [0.0, 0.0, 0.0], "mount": place((MIDDLE, 0, 0)),
		"lugs": [place((MIDDLE + k * facts["lugs"] / 2, 0, 0)) for k in (-1, 1)], "seats": seats,
	}
