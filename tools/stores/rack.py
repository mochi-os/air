# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The TER-9/A triple ejector rack: a beam with a fairing at each end, hung by two lugs, and three ejector units on it, one
# below and one at each shoulder, each with two hooks and two sway braces whose pads close onto its store on
# `braces.<side>`, metres across the store. Sizes from facts.json, most off the side view drawn in the weapons file. numpy only.
import numpy as np

import forms
from forms import FACTS, INCH, ROOM, kit, value

KINDS = list(FACTS["rack"])
LAYOUT = FACTS["layout"]["rack"]
D, A = LAYOUT["drawing"], LAYOUT["across"]
HALF = 0.5 ** 0.5
SIDES = ("left", "centre", "right")


def station(x):
	return (np.asarray(x, float) - D["nose"]) / D["scale"]


def level(y):
	return (D["crown"] - np.asarray(y, float)) / D["scale"]


def line(points, x):
	p = np.asarray(points, float)
	return np.interp(x, p[:, 0], p[:, 1])


def smoothed(points, x):
	# A line through places on a monotone cubic (Fritsch-Carlson), so that a skin run along it has no creases
	p = np.asarray(points, float)
	h, d = np.diff(p[:, 0]), np.diff(p[:, 1]) / np.diff(p[:, 0])
	m = np.zeros(len(p))
	m[0], m[-1] = d[0], d[-1]
	for i in range(1, len(p) - 1):
		if d[i - 1] * d[i] > 0:
			a, b = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
			m[i] = (a + b) / (a / d[i - 1] + b / d[i])
	x = np.clip(np.asarray(x, float), p[0, 0], p[-1, 0])
	i = np.clip(np.searchsorted(p[:, 0], x, "right") - 1, 0, len(h) - 1)
	t = (x - p[i, 0]) / h[i]
	return (1 + 2 * t) * (1 - t) ** 2 * p[i, 1] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * p[i + 1, 1] + t * t * (t - 1) * h[i] * m[i + 1]


class Unit:
	# An ejector unit's own frame: a station, how far down its store's way from its foot, and how far across toward the side its
	# knob is on: to port on the lower one, up and out on a shoulder
	def __init__(self, side):
		self.side = side
		u = D["unit"]
		if side == "centre":
			self.foot, self.down, self.across = np.array([0, 0, level(u["bottom"])]), np.array([0, 0, -1.0]), np.array([0, -1.0, 0])
		else:
			out = 1 if side == "right" else -1
			self.foot = np.array([0, out * A["shoulder"], level(np.mean(u["shoulder"]))])
			self.down, self.across = np.array([0, out * HALF, -HALF]), np.array([0, out * HALF, HALF])

	def at(self, s, down, across=0.0):
		s, down, across = np.broadcast_arrays(np.asarray(s, float), np.asarray(down, float), np.asarray(across, float))
		return self.foot + s[..., None] * np.array([1.0, 0, 0]) + down[..., None] * self.down + across[..., None] * self.across

	def face(self, way, s, down, across=0.0):
		# A face at a place, looking down, up, over (its knob's side), back (the other), aft or fore. Its right runs along the
		# stations, or across for the last two; which way round is as its look needs
		look = {"down": self.down, "up": -self.down, "over": self.across, "back": -self.across, "aft": np.array([1.0, 0, 0]), "fore": np.array([-1.0, 0, 0])}[way]
		up = self.across if way in ("down", "up") else -self.down
		return kit.Face(self.at(s, down, across), np.cross(up, look), up)


def deep(y):
	# Down from a unit's foot, for a height on the lower one in the drawing
	return (np.asarray(y, float) - D["unit"]["bottom"]) / D["scale"]


def build(kind):
	m = forms.Store([(0, 1), (67, 1)])
	m.part("body")
	fairing(m)
	bearing(m)
	beam(m)
	tail(m)
	for side in SIDES:
		unit(m, side)
	hanger(m)
	cables(m)
	return m


# --- the beam and its fairings -------------------------------------------------------
def ring(s, corners, share, steps=6):
	# A closed section at a station from one half's corners, (out, height, how much of the edges beside it its rounding takes),
	# the first and last on the middle plane; share: 1 rounds every corner as far as it goes
	q = np.array([(o, z) for o, z, _ in corners], float)
	cut = np.array([c for *_, c in corners], float)
	cut = np.maximum(cut, share * 0.5)
	whole = np.concatenate([q, (q * [-1, 1])[::-1][1:-1]])
	cuts = np.concatenate([cut, cut[::-1][1:-1]])
	out = []
	for i, b in enumerate(whole):
		a, c = whole[i - 1], whole[(i + 1) % len(whole)]
		for t in np.linspace(0, 1, steps):
			out.append(b + (a - b) * cuts[i] * (1 - t) ** 2 + (c - b) * cuts[i] * t ** 2)
	out = np.array(out)
	return np.concatenate([np.full((len(out), 1), s), out], 1)


def fairing(m):
	f = A["fairing"]
	x = np.unique(np.concatenate([[115.3, 116, 117.5, 120, 124, 129, 135, 143, 152, 163, 176, 192, 212, 236, 264, 296], np.linspace(330, D["joint"], 18), [D["joint"], 1100, 1200, D["front"]]]))
	def section_(at):
		top, bottom = (float(smoothed(D[k], at)) for k in ("top", "bottom"))
		upper, wide = float(smoothed(D["crease"]["upper"], at)) + 6, float(smoothed(A["plan"], at))
		k = wide / f["corner"]
		# the trough in its top, which the pylon's foot and the forward lug stand in, runs out forward into the nose
		sink = A["floor"] - top
		sink = (sink + (sink * sink + 200) ** 0.5) / 2      # rounded where it leaves the nose
		lower = min(D["crease"]["lower"], upper + 0.55 * (bottom - upper))
		half = [(0, top + sink, 0), (f["trough"] * k, top + sink, 0.35), (f["crown"] * k, top + 4, 0.3), (f["shoulder"] * k, top + 1, 0.4), (wide, upper, 0.2), (f["crease"] * k, lower, 0.3), (f["foot"] * k, bottom, 0.42), (0, bottom, 0)]
		q = ring(float(station(at)), [(o, float(level(y)), c) for o, y, c in half], 0)
		return q, wide, float(level(upper)), float(level(top)), float(level(bottom))

	def bearing(q, wide, middle, up, low):
		return np.arctan2((q[:, 2] - middle) / np.where(q[:, 2] > middle, up - middle, middle - low), q[:, 1] / wide)

	turn, rings = bearing(*section_(D["joint"])), []
	for at in x:
		# the nose is round, and its creases come in aft of it
		q, wide, middle, up, low = section_(at)
		blend = np.clip((at - 150) / 480, 0, 1)
		blend = blend * blend * (3 - 2 * blend)
		egg = np.stack([q[:, 0], wide * np.cos(turn), middle + np.sin(turn) * np.where(np.sin(turn) > 0, up - middle, middle - low)], 1)
		rings.append(egg + (q - egg) * blend)
	m.loft("body", "fairing", np.array(rings), "rack", closed=True, along=2, round_=4)
	m.cap("body", "fairing.tip", rings[0], "rack", rings[4].mean(0))
	m.flatted("body", "fairing.aft", rings[-1], "rack", rings[-3].mean(0))
	# its fasteners, on both sides, and what holds its foot
	for k, (at, high, way) in enumerate(((965, 520, "under"), (1268, 517, "under"), (1268, 305, "over"), (1268, 170, "over"))):
		for out in (1, -1):
			face = on(rings, float(station(at)), out, float(level(high)))
			m.bolt("body", f"fairing.bolt.{k}.{'right' if out > 0 else 'left'}", face, 0.2, 0.1, sides=12)


def on(rings, s, out, height):
	# The face on a lofted skin's side at a station and a height, looking out
	i = int(np.argmin([abs(r[0, 0] - s) for r in rings]))
	r = rings[i]
	q = r[r[:, 1] * out > 0]
	q = q[np.argsort(q[:, 2])]
	j = int(np.clip(np.searchsorted(q[:, 2], height), 1, len(q) - 1))
	a, b = q[j - 1], q[j]
	place = a + (b - a) * (height - a[2]) / max(b[2] - a[2], 1e-9)
	up = (b - a) / np.linalg.norm(b - a)
	face = kit.Face((s, place[1], place[2]), (1, 0, 0), up)
	return face if face.normal[1] * out > 0 else kit.Face(face.middle, (-1, 0, 0), up)


def section(s, top, corner, bottom, wide):
	# The beam's: a flat top and foot, and a corner each side where its shoulders' slope turns under
	b = A["body"]
	k = wide / b["corner"]
	return ring(s, [(0, level(top), 0), (b["top"] * k, level(top), 0.03), (wide, level(corner), 0.03), (wide, level(corner + 0.01), 0.03), (b["bottom"] * k, level(bottom), 0.03), (0, level(bottom), 0)], 0)


def beam(m):
	b, first = D["body"], D["front"] - 40
	rings = [section(float(station(x)), b["top"], b["corner"], b["bottom"], A["body"]["corner"]) for x in (first, 1700, 2150, 2600, b["tail"])]
	m.loft("body", "beam", np.array(rings), "rack", closed=True, along=2, round_=4, smooth=False)
	# the rails its lugs hang from
	r = D["rails"]
	for k, (a, c) in enumerate(r["runs"]):
		for out in (1, -1):
			word = f"rail.{k}.{'right' if out > 0 else 'left'}"
			face = kit.Face((float(station((a + c) / 2)), out * A["rail"], float(level((r["top"] + r["foot"]) / 2))), (1, 0, 0), (0, 0, 1))
			face = face if face.normal[1] * out > 0 else kit.Face(face.middle, (-1, 0, 0), (0, 0, 1))
			wide, tall = (c - a) / D["scale"], (r["foot"] - r["top"]) / D["scale"] + 0.1
			m.solid("body", word, face, kit.rectangle(wide, tall, 0.12), -0.12, 0.12, "rack", bevel=0.03, foot=True)
			for hole in (x for x in r["holes"] if a < x < c):
				u = (float(station(hole)) - face.middle[0]) * face.across[0]
				m.bolt("body", f"{word}.bolt.{hole}", face.moved(u, 0.27, 0.12), 0.2, 0.1, sides=6)
			for boss in (x for x in D["bosses"] if a < x < c):
				u = (float(station(boss)) - face.middle[0])
				top = kit.Face((float(station(boss)), out * A["rail"], float(level(r["top"]))), (1, 0, 0), (0, 1, 0))
				m.turned("body", f"{word}.boss.{boss}", top, 0, 0, [(0.3, -0.05), (0.3, 0.1), (0.24, 0.146)], "unit", 16, smooth=False)
	# the cover and the drain in the beam's after flanks, and its fasteners
	for out in (1, -1):
		word = "right" if out > 0 else "left"
		a, c, high, low = D["plate"]
		face = flank(out, (a + c) / 2, (high + low) / 2)
		slope = np.linalg.norm([A["body"]["corner"] - A["body"]["bottom"], (b["bottom"] - b["corner"]) / D["scale"]]) / (b["bottom"] - b["corner"])
		wide, tall = (c - a) / D["scale"], (low - high) * slope
		m.solid("body", f"plate.{word}", face, kit.rectangle(wide, tall, 0.25), -0.02, 0.05, "rack", bevel=0.02)
		for i, (u, v) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
			m.turned("body", f"plate.screw.{word}.{i}", face, u * (wide / 2 - 0.26), v * (tall / 2 - 0.26), [(0.11, 0.0), (0.11, 0.08), (0.08, 0.1)], "bright", 10, smooth=False)
		a, c, high, low = D["pear"]
		face = flank(out, (a + c) / 2, (high + low) / 2)
		wide, tall = (c - a) / D["scale"], (low - high) * slope
		pear = np.array([(wide / 2 * np.cos(t) * (1 - 0.18 * max(0, -np.sin(t))), tall / 2 * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 24, endpoint=False)])
		m.frame("body", f"pear.{word}", face, pear * 1.12, pear, -0.02, 0.04, "rack", deep=0.012)
		m.flat("body", f"pear.floor.{word}", face, pear, 0.014, "dark")
		for i, (x, y) in enumerate(((2650, 596), (3145, 480))):
			m.bolt("body", f"beam.bolt.{word}.{i}", flank(out, x, y), 0.2, 0.12, sides=12)


def flank(out, x, y):
	# The face of the beam's lower slope at a place in the drawing, looking down and out
	b, a = D["body"], A["body"]
	t = (y - b["corner"]) / (b["bottom"] - b["corner"])
	low, high = np.array([0, out * a["bottom"], level(b["bottom"])]), np.array([0, out * a["corner"], level(b["corner"])])
	up = (high - low) / np.linalg.norm(high - low)
	middle = high + (low - high) * t + [float(station(x)), 0, 0]
	face = kit.Face(middle, (1, 0, 0), up)
	return face if face.normal[2] < 0 else kit.Face(middle, (-1, 0, 0), up)


def tail(m):
	t, start = D["tail"], D["body"]["tail"]
	rings = []
	for x in np.unique(np.concatenate([np.linspace(start, 3590, 9), np.linspace(3590, 3750, 8), [3760, 3768]])):
		top, bottom, wide = float(smoothed(t["top"], x)), float(smoothed(t["bottom"], x)), float(smoothed(A["tail"], x))
		blend = np.clip((x - 3480) / 260, 0, 1)
		blend = blend * blend * (3 - 2 * blend)      # its corner fades and its end squares off
		b, k = A["body"], wide / A["body"]["corner"]
		corner = D["body"]["corner"]
		up, low = corner - 0.55 * (corner - top) * blend, corner + 0.55 * (bottom - corner) * blend
		half = [(0, top, 0), ((b["top"] * k) * (1 - blend) + wide * 0.72 * blend, top, 0.03 + 0.4 * blend), (wide, up, 0.03 + 0.35 * blend), (wide, low + 0.01, 0.03 + 0.35 * blend), ((b["bottom"] * k) * (1 - blend) + wide * 0.72 * blend, bottom, 0.03 + 0.4 * blend), (0, bottom, 0)]
		if x == 3768:
			half = [(o * 0.95, top + 5 if y == top else bottom - 5 if y == bottom else y, c) for o, y, c in half]
		rings.append(ring(float(station(x)), [(o, float(level(y)), c) for o, y, c in half], 0))
	m.loft("body", "tail", np.array(rings), "rack", closed=True, along=1, round_=4)
	m.cap("body", "tail.end", rings[-1], "rack", rings[0].mean(0))
	for i, (x, high, r) in enumerate(D["sockets"]):
		s, foot = float(station(x)), float(level(smoothed(t["top"], x)))
		face, tall, r = kit.Face((s, 0, foot), (1, 0, 0), (0, 1, 0)), float(level(high)) - foot, r / D["scale"]
		m.turned("body", f"socket.{i}", face, 0, 0, [(r * 1.5, -0.1), (r * 1.5, 0.1), (r, 0.12), (r, tall * 0.5), (r * 1.12, tall * 0.55), (r * 1.12, tall - 0.05), (r, tall)], "plug", 20, smooth=False)


# --- an ejector unit -----------------------------------------------------------------
def unit(m, side):
	u, own = D["unit"], Unit(side)
	a, c = float(station(u["from"])), float(station(u["to"]))
	top, half = float(deep(u["top"])), A["unit"]
	name = f"unit.{side}"
	middle = own.at((a + c) / 2, top / 2)
	m.box("body", f"{name}.case", middle, ((c - a) / 2, -top / 2, half), "unit", [[1, 0, 0], own.down, own.across], 0.07)
	if side == "centre":      # the raked web ahead of it, its edge rounded to the wind
		w, rows = A["web"], np.array(D["web"], float)
		turn = np.linspace(-np.pi / 2, np.pi / 2, 9)
		rings = [[own.at(s, deep(y) - (0.05 if y < 610 else 0), q) for s, q in [(float(station(e)), -w), *((float(station(f)) + 0.45 * (1 - np.cos(t)), w * np.sin(t)) for t in turn), (float(station(e)), w)]] for y, f, e in rows]
		m.loft("body", f"{name}.web", np.array(rings), "rack", closed=True, smooth=False)
		m.cap("body", f"{name}.web.foot", rings[-1], "rack", np.mean(rings[0], 0))
		m.cap("body", f"{name}.web.top", rings[0], "rack", np.mean(rings[-1], 0))
		for i, (x, y) in enumerate(((1087, 633), (1272, 633), (1395, 773))):
			for way in ("over", "back"):
				m.bolt("body", f"{name}.web.bolt.{i}.{way}", own.face(way, float(station(x)), float(deep(y)), w if way == "over" else -w), 0.2, 0.12, "thread", sides=12)
	# hooks in their housings
	h = D["housing"]
	for i, at in enumerate(D["hooks"]):
		housing(m, f"{name}.hook.{i}", own, float(station(at)), i)
	for i, (x, y) in enumerate(h["bolts"]):
		for way in ("over", "back"):
			across = A["housing"][0] - 0.02
			m.bolt("body", f"{name}.housing.bolt.{i}.{way}", own.face(way, float(station(x)), float(deep(y)), across if way == "over" else -across), 0.24, 0.12, washer=0.36)
	# the ejector's foot
	p, foot = D["piston"], float(deep(D["piston"]["foot"]))
	r = p["radius"] / D["scale"]
	m.turned("body", f"{name}.piston", own.face("down", float(station(p["at"])), 0), 0, 0, [(r * 0.62, -0.05), (r * 0.62, 0.2), (r, 0.24), (r, 0.68), (r * 0.9, 0.74), (r * 0.5, 0.76), (r * 0.5, foot)], "bright", 24, smooth=False)
	# what its knob's side carries
	knob = D["knob"]
	s, d, r, stem = float(station(knob["at"][0])), float(deep(knob["at"][1])), knob["radius"] / D["scale"], knob["stem"] / D["scale"]
	over = own.face("over", s, d, half)
	m.turned("body", f"{name}.knob", over, 0, 0, [(stem, -0.05), (stem, 0.95), (r, 1.0), (r, 1.32), (r * 0.9, 1.4)], "plug", 24, smooth=False)
	m.turned("body", f"{name}.knob.eye", over.moved(0, 0, 1.4), 0, 0, [(0.13, -0.01), (0.13, 0.05), (0.1, 0.06)], "arm", 12, smooth=False)
	s, d = float(station(D["key"][0])), float(deep(D["key"][1]))
	m.solid("body", f"{name}.key", own.face("over", s, d, half), kit.rectangle(0.72, 1.1, 0.3), -0.05, 0.42, "bright", bevel=0.06)
	a, c, high, low = D["strip"]
	m.solid("body", f"{name}.strip", own.face("over", float(station((a + c) / 2)), float(deep((high + low) / 2)), half), kit.rectangle((c - a) / D["scale"], (low - high) / D["scale"], 0.06), -0.02, 0.2, "placard", bevel=0.03)
	cord = [own.at(float(station(x)), float(deep(y)), half + out) for x, y, out in ((1996, 812, 1.0), (1994, 850, 0.55), (2012, 884, 0.34), (2045, 900, 0.3), (2075, 885, 0.34), (2092, 850, 0.42), (2093, 815, 0.45))]
	m.tube("body", f"{name}.cord", bent(cord, 22), 0.055, "arm", 8)
	for i, (x, y) in enumerate(D["heads"]):
		for way in ("over", "back"):
			m.bolt("body", f"{name}.head.{i}.{way}", own.face(way, float(station(x)), float(deep(y)), half if way == "over" else -half), 0.2, 0.13, "unit" if i % 3 else "bright", sides=12)
	if side != "centre":      # its breech's cover and its label
		tilt = lambda y: float(deep(D["unit"]["bottom"]) + (y - np.mean(D["unit"]["shoulder"])) / D["scale"] / HALF + half)
		for word, key, proud, finish in (("cover", "box", 0.16, "unit"), ("label", "label", 0.05, "bright")):
			a, c, high, low = D[key]
			m.solid("body", f"{name}.{word}", own.face("over", float(station((a + c) / 2)), (tilt(high) + tilt(low)) / 2, half), kit.rectangle((c - a) / D["scale"], tilt(low) - tilt(high), 0.12), -0.02, proud, finish, bevel=0.04)
	# the forward hook's lever, and the clips an arming wire runs through
	a, c, high, low = D["lever"]
	s, e, high, low = float(station(a)), float(station(c)), float(deep(high)), float(deep(low))
	outline = [(s, low), (e, low), (e, high), (s + 0.3, high), (s + 0.3, high + 0.25), (e - 0.32, high + 0.25), (e - 0.32, high + 1.0), (s, high + 1.45)]
	near, far = ([own.at(x, y, half + w) for x, y in outline] for w in (0.03, 0.2))
	m.prism("body", f"{name}.lever", near, far, "bright")
	for i, x in enumerate(D["clips"]):
		for word, w in (("over", half * 0.8), ("back", -half * 0.8)):
			s, r = float(station(x)), 0.42
			loop = [own.at(s - r, -0.35, w * 1.35), own.at(s - r, 0.05, w * 1.35), *(own.at(s - r * np.cos(t), 0.12 + 0.44 * np.sin(t), w * 1.35) for t in np.linspace(0, np.pi, 9)), own.at(s + r, 0.05, w * 1.35), own.at(s + r, -0.35, w * 1.35)]
			m.tube("body", f"{name}.clip.{i}.{word}", loop, 0.07, "bright", 8)
	# the plug at its after end, and the cap of its breech below it
	face = own.face("aft", 0, float(deep(D["plug"]["height"])))
	m.turned("body", f"{name}.plug", face, 0, 0, [(r / D["scale"], float(station(x))) for x, r in D["plug"]["rings"]], "plug", 28, smooth=False)
	cap = D["cap"]
	a, c = (float(station(x)) for x in cap["at"])
	r = cap["radius"] / D["scale"]
	face = own.face("aft", 0, float(deep(cap["height"])))
	m.turned("body", f"{name}.breech", face, 0, 0, [(0.62, a - 0.3), (0.62, a + 0.12), (r, a + 0.14), (r, a + 0.5), (r * 0.92, a + 0.6), (0.36, a + 0.62), (0.36, c + 0.1), (0.3, c + 0.16)], "plug", 24, smooth=False)
	for i, at in enumerate(D["braces"]["at"]):
		arm(m, side, own, i, float(station(at)))
	brackets(m, side, own)
	pads(m, side, own)


def housing(m, name, own, s, turned_):
	# The lug's well: a plate across the unit's foot, wider about the lug, with the hook in it
	(narrow, wide), (long, tall) = A["housing"], A["mouth"]
	low = float(deep(D["housing"]["bottom"]))
	e = D["housing"]["ends"] / D["scale"]
	half = [(e, 0.0), (e, narrow * 0.62), (e - 0.45, narrow), (1.35, narrow), (0.8, wide), (-0.8, wide), (-1.35, narrow), (-e + 0.45, narrow), (-e, narrow * 0.62)]
	outline = kit.rounded(np.array(half + [(-x, -y) for x, y in half]), 0.35, 3)
	face = own.face("down", s, 0)
	# its mouth has as many places as its rim, each on the same bearing
	a = np.arctan2(outline[:, 1], outline[:, 0])
	k = (np.abs(np.cos(a) / long) ** 4 + np.abs(np.sin(a) / tall) ** 4) ** -0.25
	mouth = np.stack([np.cos(a), np.sin(a)], 1) * k[:, None]
	m.frame("body", name, face, outline, mouth, 0.0, low, "unit", deep=0.02, bevel=0.1, lining="dark")
	m.flat("body", f"{name}.floor", face, mouth, 0.03, "dark")
	# the hook: a claw across the well, its point aft
	claw = [(0.75, 0.0), (0.75, 0.62), (0.2, 0.78), (-0.62, 0.72), (-0.7, 0.55), (-0.1, 0.5), (0.18, 0.35), (0.2, 0.0)]
	way = 1 if turned_ else -1
	near, far = ([own.at(s + way * x, y, w) for x, y in claw] for w in (-0.24, 0.24))
	m.prism("body", f"{name}.claw", near, far, "bright")


def bent(points, count):
	# A curve through places (Catmull-Rom), evenly spaced
	p = np.asarray(points, float)
	q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
	out = []
	for i in range(1, len(q) - 2):
		for t in np.linspace(0, 1, 9)[: 9 if i == len(q) - 3 else 8]:
			a, b, c, d = q[i - 1 : i + 3]
			out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
	out = np.array(out)
	far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(out, axis=0), axis=1))])
	at = np.linspace(0, far[-1], count)
	return np.stack([np.interp(at, far, out[:, k]) for k in range(3)], 1)


def arm(m, side, own, i, s):
	# A sway brace: one forging across the unit's foot, with a threaded eye at each end
	reach, pad = A["arm"], A["pad"]
	rings = []
	for w in np.concatenate([[-reach], np.linspace(-pad, pad, 17), [reach]]):
		t = min(abs(w) / pad, 1.0)
		middle, tall, wide = 0.16 + 0.44 * t ** 1.4, 0.58 - 0.27 * t, 0.62 - 0.14 * np.sin(np.pi * t)
		if abs(w) > pad:
			tall, wide = tall * 0.75, wide * 0.7
		a = np.linspace(0, 2 * np.pi, 16, endpoint=False)
		rings.append([own.at(s + wide * np.sign(np.cos(b)) * abs(np.cos(b)) ** 0.7, middle + tall * np.sign(np.sin(b)) * abs(np.sin(b)) ** 0.7, w) for b in a])
	name = f"brace.{side}.{i}"
	m.loft("body", name, np.array(rings), "arm", closed=True, smooth=True)
	for k, other in ((0, 2), (-1, -3)):
		m.cap("body", f"{name}.end{k}", rings[k], "arm", np.mean(rings[other], 0))
	for word, w in (("over", pad), ("back", -pad)):
		m.turned("body", f"{name}.eye.{word}", own.face("down", s, 0, w), 0, 0, [(0.5, 0.08), (0.5, 0.98), (0.42, 1.05)], "arm", 20, smooth=False)
		m.turned("body", f"{name}.eye.top.{word}", own.face("up", s, 0.2, w), 0, 0, [(0.5, 0.12), (0.4, 0.2)], "arm", 20, smooth=False)
	m.bolt("body", f"{name}.bolt", own.face("down", s, 0.72), 0.3, 0.12, "thread")
	if side != "centre":      # the hole in the beam's flank that its inner screw runs up through
		slope = float((np.array([0, A["body"]["corner"], level(D["body"]["corner"])]) - own.foot * [1, np.sign(own.down[1]), 1]) @ [0, HALF, -HALF])
		m.flat("body", f"{name}.clearance", own.face("down", s, slope, -pad), kit.circle(0.46, 20), 0.012, "dark")
	if i == 0:      # the plate that fairs the forward one
		half = np.array(A["plate"], float)
		outline = np.concatenate([half, (half * [-1, 1])[::-1][1:-1]])
		near, far = ([own.at(s - x, d, w) for w, d in outline] for x in (0.9, 0.78))
		m.prism("body", f"{name}.plate", near, far, "unit")
		for w in (-2.4, 2.4):
			m.bolt("body", f"{name}.plate.bolt.{w}", kit.Face(own.at(s - 0.9, 0.55, w), own.across, np.cross(own.across, (-1.0, 0, 0)) * -1), 0.2, 0.1, "thread")


def pads(m, side, own):
	# The braces' screws, all four turned down together, and the pads on them, which lie as the store's side does
	pad, face_ = A["pad"], float(deep(D["braces"]["pad"]))
	hinge, thick = face_ - 0.14, 0.14
	places = [float(station(x)) for x in D["braces"]["at"]]
	slide, tilt = [[0.0, 0.0]], [[0.0, 0.0]]
	first, last = value(FACTS["rack"]["ter9a"]["stores"])
	for across in np.arange(first, last + 0.5):
		r = across / 2
		slide.append([across * INCH, (A["crown"] + r - np.sqrt((r + thick) ** 2 - pad ** 2) - hinge) * INCH])
		tilt.append([across * INCH, float(np.arcsin(pad / (r + thick)))])
	screws = m.joint(f"screws_{side}", own.at(np.mean(places), 0), None, "slide", own.down, f"braces.{side}", slide)
	for s in places:
		for word, w in (("over", pad), ("back", -pad)):
			name = f"screw.{side}.{'fore' if s == places[0] else 'aft'}.{word}"
			ridges = lambda low, high: [(0.27 if i % 2 else 0.225, z) for i, z in enumerate(np.linspace(low, high, 2 * int((high - low) / 0.15) + 1))]
			m.turned(screws, f"{name}.foot", own.face("down", s, 1.55, w), 0, 0, ridges(0.0, hinge - 1.95) + [(0.2, hinge - 1.91), (0.2, hinge - 1.71)], "thread", 12, smooth=False)
			m.turned(screws, name, own.face("up", s, 0.1, w), 0, 0, ridges(0.0, 0.7), "thread", 12, smooth=False)
			m.solid(screws, f"{name}.head", own.face("up", s, -0.6, w), kit.circle(0.29, 6), 0.0, 0.42, "thread", bevel=0.05, foot=True)
			m.solid(screws, f"{name}.nut", own.face("down", s, 1.34, w), kit.circle(0.42, 6), 0.0, 0.26, "thread", bevel=0.05, foot=True)
	for word, w in (("over", pad), ("back", -pad)):
		at = own.at(np.mean(places), hinge, w)
		# turned so that its face looks at the store's middle
		turn = np.cross(own.down, -np.sign(w) * own.across)
		node = m.joint(f"pads_{side}_{'outer' if word == 'over' else 'inner'}", at, screws, "rotate", turn, f"braces.{side}", tilt)
		for s in places:
			face = own.face("down", s, hinge, w)
			m.turned(node, f"pad.{side}.{'fore' if s == places[0] else 'aft'}.{word}", face, 0, 0, [(0.2, -0.24), (0.3, -0.1), (0.62, 0.0), (0.72, thick - 0.05), (0.72, thick - 0.01), (0.66, thick)], "bright", 24, smooth=False)


def brackets(m, side, own):
	# The plates that join each unit to the beam and take its braces
	half = A["unit"]
	for word, rows in D["brackets"].items():
		rows = np.array(rows, float)
		down = deep(rows[:, 0])
		if side != "centre":      # a shoulder's run up over the beam
			down[0] = float(deep(D["unit"]["top"])) - 0.45
		outline = [(float(station(x)), y) for y, x in zip(down, rows[:, 1])] + [(float(station(x)), y) for y, x in zip(down[::-1], rows[::-1, 2])]
		for way in ("over", "back") if side == "centre" else ("over",):
			sign = 1 if way == "over" else -1
			near, far = ([own.at(s, y, sign * (half + w)) for s, y in outline] for w in (0.0, 0.2))
			m.prism("body", f"bracket.{side}.{word}.{way}", near, far, "rack")
			middle = (rows[1:3, 1:].mean(), float(deep(772)))
			m.bolt("body", f"bracket.{side}.{word}.{way}.bolt", own.face(way, float(station(middle[0])), middle[1], sign * (half + 0.2)), 0.26, 0.12, washer=0.36)


def bearing(m):
	# The plates the pylon's fore braces press on, one on each flank behind the fairing
	b, middle = A["bearing"], float(station(np.mean(D["lugs"])))
	fore, after = (middle - v for v in b["at"])
	for word, side in (("right", 1), ("left", -1)):
		face = kit.Face(((fore + after) / 2, 0, 0), (0, -side, 0), (0, 0, 1))      # looking along the rack, each plate the other's mirror image
		way = -1 if face.normal[0] < 0 else 1
		outline = np.array(b["outline"], float) * [-1, 1]
		half = (after - fore) / 2
		m.solid("body", f"bearing.{word}", face, outline, -half, half, "unit", bevel=b["bevel"], foot=True)


def hanger(m):
	# The two lugs, each a forged eye pinned across the rails, and the studs that hold the lower unit off the beam
	for i, x in enumerate(D["lugs"]):
		s, floor = float(station(x)), float(level(D["body"]["top"]))
		face = kit.Face((s, 0, 0), (0, 1, 0), (0, 0, 1))      # looking along the rack
		arc = np.linspace(0, np.pi, 13)
		top = value(FACTS["lug"]["height"]) - ROOM
		wide, eye = 0.92, 0.42
		outer = [(wide, floor), (wide, top - wide), *((wide * np.cos(t), top - wide + wide * np.sin(t)) for t in arc[1:-1]), (-wide, top - wide), (-wide, floor)]
		inner = [(eye, 0.05), (eye, top - wide), *((eye * np.cos(t), top - wide + eye * np.sin(t)) for t in arc[1:-1]), (-eye, top - wide), (-eye, 0.05)]
		for sign, word in ((1, "a"), (-1, "b")):
			rows = [face.ring(outer, sign * 0.42), face.ring(inner, sign * 0.42)]
			m.loft("body", f"lug.{i}.side.{word}", np.array(rows), "unit", inside=(s - sign * 100 * face.normal[0], 0, 0.5), smooth=False)
		m.loft("body", f"lug.{i}.rim", np.array([face.ring(outer, w) for w in (-0.42, 0.42)]), "unit", inside=(s, 0, 0.3), smooth=False)
		m.loft("body", f"lug.{i}.eye", np.array([face.ring(inner, w) for w in (-0.42, 0.42)]), "unit", inside=(s, 0, 0.6), inward=True, smooth=False)
		m.box("body", f"lug.{i}.foot", [s, 0, (floor + 0.05) / 2], (0.62, 0.95, (0.05 - floor) / 2), "unit", bevel=0.05)
		m.tube("body", f"lug.{i}.pin", [(s, -A["rail"] - 0.1, floor * 0.45), (s, A["rail"] + 0.1, floor * 0.45)], 0.3, "bright", 14)
		for out in (1, -1):
			side_ = kit.Face((s, out * (A["rail"] + 0.12), floor * 0.45), (1, 0, 0), (0, 0, 1))
			side_ = side_ if side_.normal[1] * out > 0 else kit.Face(side_.middle, (-1, 0, 0), (0, 0, 1))
			m.bolt("body", f"lug.{i}.nut.{'right' if out > 0 else 'left'}", side_, 0.42, 0.3, "bright", thread=0.18)
	low, high = float(level(D["unit"]["top"])), float(level(D["body"]["bottom"]))
	for i, x in enumerate((1816, 1872)):
		r = 0.28 if i == 0 else 0.5
		face = kit.Face((float(station(x)), 0, low), (1, 0, 0), (0, 1, 0))
		m.turned("body", f"stud.{i}", face, 0, 0, [(r, -0.02), (r, 0.3), (r * 0.8, 0.32), (r * 0.8, high - low + 0.05)], "bright", 16, smooth=False)


def cables(m):
	h = D["hoses"]
	r = h["radius"] / D["scale"]
	low = [(float(station(x)), 0.0, float(level(y))) for x, y in h["lower"]]
	m.tube("body", "hose.centre", bent(low, 34), r, "hose", 10)
	foot = kit.Face((low[-1][0], 0, float(level(600))), (1, 0, 0), (0, 1, 0))
	foot = foot if foot.normal[2] < 0 else kit.Face(foot.middle, (1, 0, 0), (0, -1, 0))
	m.turned("body", "hose.boss.centre", foot, 0, 0, [(0.5, -0.1), (0.5, 0.95), (0.42, 1.0), (0.42, 1.3), (0.3, 1.35), (0.3, 1.6)], "plug", 20, smooth=False)
	for side in ("left", "right"):
		out = 1 if side == "right" else -1
		own = Unit(side)
		start = own.at(0, float(deep(D["plug"]["height"])))
		line_ = []
		end = h["shoulder"][-1]
		# it leaves along the plug's axis and comes down onto the tail's shoulder
		foot = np.array([float(station(end[0])), out * 3.55, float(level(end[1])) - 0.15])
		for k, (x, y) in enumerate(h["shoulder"]):
			t = np.clip((x - h["shoulder"][0][0]) / (end[0] - h["shoulder"][0][0]), 0, 1)
			t = t * t * (3 - 2 * t)
			line_.append((float(station(x)), start[1] * (1 - t) + (foot[1] + out * 0.25) * t, float(level(y))))
		line_[-1] = tuple(foot)
		m.tube("body", f"hose.{side}", bent(line_, 34), r, "hose", 10)
		normal = np.array([0, out * HALF, HALF])
		face = kit.Face(foot - normal * 0.75, (1, 0, 0), np.cross(normal, (1, 0, 0)))
		face = face if face.normal @ normal > 0 else kit.Face(face.middle, (-1, 0, 0), np.cross(normal, (1, 0, 0)))
		m.turned("body", f"hose.boss.{side}", face, 0, 0, [(0.55, -0.3), (0.55, 0.3), (0.45, 0.36), (0.45, 0.7), (0.3, 0.74), (0.3, 0.95)], "plug", 20, smooth=False)


# --- what the game reads ---------------------------------------------------------------
def gravity(kind):
	return float(station(np.mean(D["lugs"])))      # guessed midway between its lugs


def points(kind, place, turned):
	# What the game reads of its places: `seats` is where the top of the store on each side comes, midway between its lugs
	first, last = (float(station(x)) for x in D["lugs"])
	facts, middle = FACTS["rack"][kind], float(station(np.mean(D["hooks"])))
	seats = {}
	for side in SIDES:
		own = Unit(side)
		seats[side] = {"top": place(own.at(middle, A["crown"])), "forward": turned((-1, 0, 0)), "up": turned(-own.down)}
	return {
		"length": round(value(facts["length"]) * INCH, 5), "width": round(value(facts["width"]) * INCH, 5),
		"nose": place((0, 0, float(level(D["top"][0][1])))), "tail": place((float(station(D["tail"]["top"][-1][0])), 0, float(level(D["body"]["corner"])))),
		"gravity": [0.0, 0.0, 0.0], "mount": place(((first + last) / 2, 0, -ROOM)), "lugs": [place((s, 0, -ROOM)) for s in (first, last)], "seats": seats,
	}


ABOUT = "between the lugs, on the crown where the pylon's foot meets it, the mount as far under that foot as any store's: its centre of gravity along the rack; stations are inches aft of the nose"
