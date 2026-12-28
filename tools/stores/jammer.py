# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The AN/ALQ-184 jammer pod with its three bands: a round upper body, a deep box with a canoe under its fore half and a
# shallow canoe under its aft half, black where its aerials look out. Sizes from facts.json. numpy only.
import numpy as np

import forms
from forms import FACTS, INCH, kit, value

KINDS = ["alq184"]
P = FACTS["layout"]["jammer"]
LENGTH = value(FACTS["jammer"]["alq184"]["length"])
SHARE = LENGTH / P["long"]      # the photos' stations drawn in to the published length
R = P["tube"]["radius"]
LUGS = value(FACTS["jammer"]["alq184"]["lugs"])
MIDDLE = sum(P["lugs"]["at"]) / 2 * SHARE


def x(station):
	# A station read off the photos on the pod as built
	return np.asarray(station, float) * SHARE


def build(kind):
	q = P["tube"]
	t = np.concatenate([np.linspace(0, 0.09, 6), np.linspace(0.13, 1, 14)])
	n, power = q["ogive"]
	nose = [(float(x(q["radome"])) * k, R * (1 - (1 - k) ** n) ** power) for k in t]
	b = np.linspace(0, np.pi / 2, 13)
	first, last = float(x(q["cap"])), LENGTH
	round_ = float(x(q["rounding"]))
	cap = [(first, R), (round_, R)] + [(round_ + (last - round_) * np.sin(a) ** (2 / q["blunt"]), R * np.cos(a) ** (2 / q["blunt"])) for a in b[1:]]
	m = forms.Store([*nose, (first, R), *cap[1:]])
	m.part("body")
	m.revolved("body", "radome", nose, "radome", ends=(False, False), along=2, round_=2, columns=64)
	m.revolved("body", "tube", [(s, R) for s in np.linspace(nose[-1][0], first, 9)], "pod", ends=(False, False), along=4, round_=2, columns=64)
	m.revolved("body", "cap", cap, "radome", ends=(False, False), along=1, round_=2, columns=64)
	tip, girth = q["tip"]
	m.revolved("body", "tip", [(-0.05, 0.0), (0.0, 0.14), (0.12, 0.27), (tip, girth), (tip, girth - 0.12)], "bright", columns=24, ends=(False, False))
	box(m)
	canoe(m)
	blades(m)
	for i in (0, 1):
		door(m, i)
	bands(m)
	crown(m)
	heads(m)
	return m


# --- under the tube --------------------------------------------------------------------
def trough(half, flat, deep, top):
	# Half of what hangs under the tube, from its side's top round to its foot: [(out, height)], flat sided down to `flat`, then an
	# ellipse to `deep`
	a = np.linspace(0, np.pi / 2, 13)
	side = [(half, z) for z in np.linspace(top, flat, 5)[:-1]]
	return np.array(side + [(half * np.cos(t), flat - (flat - deep) * np.sin(t)) for t in a])


def both(half):
	# The half and its mirror as one line from starboard's top under to port's
	return np.concatenate([half, half[-2::-1] * [-1, 1]])


def hull(m, name, first, last, half, finish, along=3):
	line = both(half)
	rings = [np.stack([np.full(len(line), s), line[:, 0], line[:, 1]], 1) for s in np.linspace(first, last, 5)]
	m.loft("body", name, rings, finish, inside=np.array([(first + last) / 2, 0, float(half[:, 1].max())]), along=along, round_=3)


def end(m, name, half, joint, reach, corner, finish):
	# A blunt end closing such a hull at its joint: at each height its plan runs forward (or aft) to reach(z), its corners rounded
	# by corner(z), square across between them
	way = np.sign(reach(half[0, 1]) - joint)
	turn = np.linspace(0, np.pi / 2, 9)
	rings = []
	for w, z in half:
		w = max(float(w), 0.004)
		tip = float(reach(z))
		r = min(float(corner(z)), w)
		deep = min(max((tip - joint) * way, 0.01), 1.6 * r)
		side = [(s, w) for s in np.linspace(joint, tip - way * deep, 5)]
		arc = [(tip - way * deep * (1 - np.sin(t)), w - r * (1 - np.cos(t))) for t in turn[1:]]
		across = [(tip, v) for v in np.linspace(w - r, 0, 4)[1:]]
		line = np.array(side + arc + across)
		line = np.concatenate([line, line[-2::-1] * [1, -1]])
		rings.append(np.stack([line[:, 0], line[:, 1], np.full(len(line), z)], 1))
	m.loft("body", name, rings, finish, inside=np.array([joint - way * 0.5, 0, float(half[:, 1].mean())]), round_=3)
	return np.array(rings)


def line(table):
	table = np.asarray(table, float)
	return lambda z: np.interp(-z, -table[:, 1], x(table[:, 0]))


def box(m):
	# The deep box under the fore half, the canoe below it, and their black ends
	q = P["box"]
	half, foot, top = q["half"], q["foot"], q["top"]
	wall = np.array([(half, z) for z in np.linspace(top, foot, 5)])
	first, last = float(x(q["from"])), float(x(q["to"]))
	for side in (1, -1):
		rings = [np.stack([np.full(5, s), side * wall[:, 0], wall[:, 1]], 1) for s in np.linspace(first, last, 5)]
		m.loft("body", f"box.{'starboard' if side > 0 else 'port'}", rings, "pod", facing=(0, side, 0), along=3, smooth=False)
	m.cap("body", "box.back", [(last, half, top), (last, half, foot), (last, -half, foot), (last, -half, top)], "pod", (last - 1000, 0, foot))
	corner = q["corner"]
	rings = end(m, "box.front", wall, first, line(q["front"]), lambda z: corner, "radome")
	m.cap("body", "box.front.foot", rings[-1], "radome", (first, 0, 1000))
	c = q["canoe"]
	under = trough(half, c["flat"], c["deep"], foot)
	fore, aft = float(x(c["from"])), float(x(c["to"]))
	hull(m, "canoe", fore, aft, under, "pod")
	grow = lambda low, high: lambda z: np.interp(-z, [-foot, -c["deep"]], [low, high])
	end(m, "canoe.front", under, fore, line(c["front"]), grow(3.3, 3.6), "radome")
	end(m, "canoe.back", under, aft, line(c["back"]), grow(3.2, 3.6), "radome")
	m.cap("body", "box.foot", [(aft - 0.5, half, foot), (aft - 0.5, -half, foot), (last, -half, foot), (last, half, foot)], "pod", (last, 0, 1000))
	aerials(m, q)
	# the shoe that steps the box down to the aft canoe
	side = np.array([(float(x(s)), z) for s, z in P["shoe"]["side"]])
	small = kit.inset(side if area(side) > 0 else side[::-1], 0.45)
	small = small if area(side) > 0 else small[::-1]
	place = lambda q_, y: np.stack([q_[:, 0], np.full(len(q_), y), q_[:, 1]], 1)
	w = P["shoe"]["half"]
	m.prism("body", "shoe", place(side, w - 0.45), place(side, 0.45 - w), "radome", (place(small, w), place(small, -w)))


def aerials(m, q):
	# What stands off the raked front: two aerials as fins along it, each one's inner side steep and its outer side canted down, and a
	# round-ended block between them at their foot
	(s0, z0), (s1, z1) = q["front"][1], q["front"][-2]
	down = np.array([float(x(s1) - x(s0)), 0, z1 - z0])
	long = np.linalg.norm(down)
	down /= long
	face = kit.Face((float(x(s0)), 0, z0), (0, 1, 0), down)
	face = face if face.normal[0] < 0 else kit.Face((float(x(s0)), 0, z0), (0, -1, 0), down)
	at = lambda z: (z0 - z) / -down[2]
	f = q["fins"]
	low, high = at(f["from"]), at(f["to"])
	for word, section in f["section"].items():
		ends = []
		for v, lean in ((low, 0.12), (high, -0.12)):
			ends.append(np.array([face.at(u * face.across[1], v + lean * max(out, 0), out) for u, out in section]))
		m.prism("body", f"fin.{word}", ends[0], ends[1], "radome")
	b = q["boss"]
	turn = np.linspace(np.pi, 2 * np.pi, 11)
	outline = [(b["half"] * np.cos(a), at(b["from"]) + b["half"] * (1 + np.sin(a))) for a in turn] + [(b["half"], at(b["to"])), (-b["half"], at(b["to"]))]
	m.solid("body", "boss", face, np.array(outline), -0.4, b["proud"], "radome", bevel=0.18)


def area(p):
	return float((p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]).sum() / 2)


def canoe(m):
	# The shallow canoe under the aft half, and its black end under the tail
	q = P["canoe"]
	half = trough(q["half"], q["flat"], q["deep"], q["top"])
	first, last = float(x(q["from"])), float(x(q["to"]))
	hull(m, "aft", first, last, half, "pod")
	end(m, "aft.back", half, last, line(q["back"]), lambda z: np.interp(-z, [-q["top"], -q["deep"]], [1.4, q["half"]]), "radome")
	s0, s1, wide, deep = q["foot"]
	m.box("body", "aft.foot", (float(x(s0 + s1) / 2), 0, -R - deep / 2 + 0.2), (float(x(s1 - s0)) / 2, wide / 2, deep / 2 + 0.2), "radome", bevel=0.2)


# --- what stands on it -----------------------------------------------------------------
def shell(m, name, stations, degrees, low, high, finish, columns=17, edges=True, fore=None):
	# A plate wrapped on the tube on one side: stations and degrees round from the top, between two heights over the skin; fore: how
	# far its fore edge leaves the first station at each share of the way round
	(a, b), (c, d) = stations, degrees
	turn = np.linspace(c, d, columns)
	shift = np.zeros(columns) if fore is None else np.interp(np.linspace(0, 1, columns), *np.asarray(fore, float).T)
	place = lambda s, out: np.array([m.on(s + (shift[i] if s == a else 0), t, out) if s != a else m.on(a + shift[i], t, out) for i, t in enumerate(turn)])
	axis = np.array([(a + b) / 2, 0, 0])
	m.loft("body", name, [place(a, high), place((a + b) / 2, high), place(b, high)], finish, inside=axis)
	if edges:
		away = m.on((a + b) / 2, (c + d) / 2, (low + high) / 2)
		m.loft("body", f"{name}.fore", [place(a, low), place(a, high)], finish, inside=away, smooth=False)
		m.loft("body", f"{name}.aft", [place(b, low), place(b, high)], finish, inside=away, smooth=False)
		for word, i in (("over", 0), ("under", -1)):
			m.loft("body", f"{name}.{word}", [np.array([place(s, low)[i], place(s, high)[i]]) for s in (a, b)], finish, inside=away, smooth=False)


def door(m, i):
	# One of the two places each side opens at: a curved plate with a waved fore edge, a sunk pocket, then the long cover, whose
	# fore edge is a bead
	q = P["doors"][i]
	low, high = q["round"]
	for port in (1, -1):
		word = f"door.{i}.{'port' if port > 0 else 'starboard'}"
		turn = (port * low, port * high)
		a, b, c, d = (float(x(s)) for s in (q["plate"][0], q["plate"][1], q["cover"][0], q["cover"][1]))
		shell(m, f"{word}.plate", (a, b), turn, -0.05, 0.34, "pod", fore=[(0, 0.9), (0.18, 0.55), (0.32, 0), (0.62, 0), (0.75, 0.35), (0.88, 0.55), (1, 1.0)])
		shell(m, f"{word}.pocket", (b, c), (port * (low + 3), port * (high - 3)), 0.0, 0.03, "shade", edges=False)
		for k, t in enumerate((low + 1.5, high - 1.5)):
			shell(m, f"{word}.rail.{k}", (b - 0.05, c + 0.05), (port * (t - 1.5), port * (t + 1.5)), -0.05, 0.30, "pod", columns=3)
		shell(m, f"{word}.cover", (c, d), (port * q["over"], port * (high + 1)), -0.05, 0.10, "pod", columns=25)
		rim = [m.on(c, port * t, 0.12) for t in np.linspace(low, high, 19)]
		m.tube("body", f"{word}.bead", rim, 0.17, "pod", 10)
		rim = [m.on(d, port * t, 0.05) for t in np.linspace(q["over"] + 6, high, 19)]
		m.tube("body", f"{word}.bead.aft", rim, 0.13, "pod", 8)
		for k, t in enumerate((low + 6, high - 6)):
			m.turned("body", f"{word}.latch.{k}", m.seat(float(x(q["plate"][1])) + 0.7, port * t), 0, 0, [(0.26, -0.03), (0.26, 0.16), (0.2, 0.22)], "steel", 12, smooth=False)
	for k, (s, t) in enumerate(q["bolts"]):
		for port in (1, -1):
			face = m.seat(float(x(s)), port * t)
			word = f"door.{i}.bolt.{k}.{port}"
			m.box("body", f"{word}.foot", face.at(0, 0, 0.12), (0.42, 0.24, 0.2), "steel", axes=[face.at(1, 0) - face.at(0, 0), face.at(0, 1) - face.at(0, 0), face.normal], bevel=0.05)
			m.turned("body", word, face, 0, 0, [(0.3, 0.2), (0.3, 0.52), (0.22, 0.62)], "bright", 6, smooth=False)


def bands(m):
	# The three clamps round the tube, open where the canoes cross them
	for i, (a, b) in enumerate(P["bands"]):
		a, b = float(x(a)), float(x(b))
		m.revolved("body", f"band.{i}", [(a, R - 0.05), (a, R + 0.07), (a + 0.05, R + 0.1), (b - 0.05, R + 0.1), (b, R + 0.07), (b, R - 0.05)], "bright", ends=(False, False), smooth=False, columns=64)


def blades(m):
	# The aerials under the radome and under the tail: thick fins that ramp up from the skin to a round crest and fall away behind it
	for i, (fore, crest, aft, t, high, thick) in enumerate(P["blades"]):
		fore, crest, aft, t = float(x(fore)), float(x(crest)), float(x(aft)), np.radians(t)
		out, across = np.array([0, -np.sin(t), np.cos(t)]), np.array([0, np.cos(t), np.sin(t)])
		under = lambda at: float(m.radius(at))
		level, r = under(crest) + high, min(0.55, high * 0.45)
		foot = [(at, under(at) - 0.35) for at in np.linspace(fore, aft, 7)]
		round_ = [(crest + r * np.sin(a), level - r * (1 - np.cos(a))) for a in np.linspace(0, np.pi * 0.42, 6)]
		ring = np.array([np.array([s, 0, 0]) + out * h for s, h in foot + [(aft, under(aft) - 0.05)] + round_[::-1] + [(fore, under(fore) + 0.05)]])
		m.prism("body", f"blade.{i}", ring + across * thick / 2, ring - across * thick / 2, "radome")


def crown(m):
	# Along its top: the conduit, the connectors, the lugs, the blocks the pylon's sway braces bear on, and the duct over its tail
	c = P["conduit"]
	section = [(-c["half"], -0.3), (-c["half"], c["high"] - 0.18), (-c["half"] + 0.2, c["high"]), (c["half"] - 0.2, c["high"]), (c["half"], c["high"] - 0.18), (c["half"], -0.3)]
	run = lambda a, b, section_, name, finish: m.loft("body", name, [np.array([(s, y, R + z) for y, z in section_]) for s in (a, b)], finish, inside=np.array([(a + b) / 2, 0, R - 0.3]), smooth=False)
	ends = [float(x(s)) for s in c["runs"]]
	for k, (a, b) in enumerate(zip(ends[::2], ends[1::2])):
		run(a, b, section, f"conduit.{k}", "pod")
		for word, s, far in (("fore", a, b), ("aft", b, a)):
			m.cap("body", f"conduit.{k}.{word}", [(s, y, R + z) for y, z in section], "pod", (far, 0, R))
	for k, s in enumerate(c["clips"]):
		m.box("body", f"clip.{k}", (float(x(s)), 0, R + c["high"] - 0.05), (0.35, c["half"] + 0.12, 0.12), "chromate", bevel=0.04)
	top = lambda s, z=0.0: kit.Face((float(x(s)), 0, R + z), (1, 0, 0), (0, 1, 0))
	q = P["connector"]
	a, b = q["from"], q["to"]
	long = float(x(b - a))
	plate = np.array([(-long / 2, -q["half"] + 0.6), (-long / 2 + 0.6, -q["half"]), (long / 2 - 0.3, -q["half"]), (long / 2, -q["half"] + 0.3), (long / 2, q["half"] - 0.3), (long / 2 - 0.3, q["half"]), (-long / 2 + 0.6, q["half"]), (-long / 2, q["half"] - 0.6)])
	m.solid("body", "connector", top((a + b) / 2), plate, -0.9, q["high"], "plug", bevel=0.12)
	for k, (s, radius, high) in enumerate(q["plugs"]):
		face = top(s, q["high"])
		m.turned("body", f"connector.{k}", face, 0, 0, [(radius + 0.14, -0.02), (radius + 0.14, 0.18), (radius, 0.2), (radius, high - 0.08), (radius - 0.08, high)], "plug" if k == 0 else "black", 20, smooth=False)
		for n in range(4):
			t = np.pi / 4 + n * np.pi / 2
			m.turned("body", f"connector.{k}.screw.{n}", face, (radius + 0.3) * np.cos(t), (radius + 0.3) * np.sin(t), [(0.1, -0.02), (0.1, 0.06), (0.06, 0.08)], "steel", 8, smooth=False)
	for i in range(2):
		m.tall("body", f"lug.{i}", MIDDLE + (i - 0.5) * LUGS, R, {**P["lugs"], "high": P["lugs"]["top"] - R})
	q = P["blocks"]
	for i, (a, b) in enumerate(q["at"]):
		long, w = float(x(b - a)), q["half"]
		outline = np.array([(-long / 2, -w + 0.9), (-long / 2 + 0.9, -w), (long / 2 - 0.9, -w), (long / 2, -w + 0.9), (long / 2, w - 0.9), (long / 2 - 0.9, w), (-long / 2 + 0.9, w), (-long / 2, w - 0.9)])
		m.solid("body", f"block.{i}", top((a + b) / 2), outline, -1.1, q["high"], "chromate", bevel=0.14)
		for k, (u, v) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1))):
			m.bolt("body", f"block.{i}.bolt.{k}", top((a + b) / 2, q["high"]).moved(u * (long / 2 - 1.0), v * (w - 0.75)), 0.24, 0.1, "steel")
	duct(m)


def duct(m):
	# The duct over the tail: a flat trunk in two lengths, open ahead, its after end run down to the tube
	q = P["duct"]
	(a, joint, b, c), high, up, foot = (float(x(s)) for s in q["at"]), q["top"] - R, q["half"], q["foot"]
	low = np.sqrt(R * R - foot * foot) - R - 0.12
	section = np.array([(-foot, low), (-up, high), (up, high), (foot, low)])
	for word, first, last, s in (("fore", a, joint - 0.03, "pod"), ("aft", joint + 0.03, b, "shade")):
		m.loft("body", f"duct.{word}", [np.array([(t, y, R + z) for y, z in section]) for t in (first, last)], s, inside=np.array([(a + b) / 2, 0, R]), smooth=False)
	end_ = [(c, -foot * 0.86, R + low + 0.05), (c, foot * 0.86, R + low + 0.05)]
	near = [(b, y, R + z) for y, z in section]
	m.loft("body", "duct.end", [np.array([near[1], near[2]]), np.array(end_)], "shade", facing=(0.6, 0, 0.8), smooth=False)
	for k, (p, r, side) in enumerate(((near[0], near[1], -1), (near[3], near[2], 1))):
		m.cap("body", f"duct.cheek.{k}", [p, r, end_[0 if side < 0 else 1]], "shade", (b, -side * 1000, 0))
	# its mouth: a lip, and the dark behind it
	wall = 0.12
	small = np.array([(-foot + 0.3, low + 0.3), (-up + wall, high - wall), (up - wall, high - wall), (foot - 0.3, low + 0.3)])
	at = lambda t, p: np.array([(t, y, R + z) for y, z in p])
	m.loft("body", "duct.lip", [at(a, section), at(a, small)], "pod", facing=(-1, 0, 0), smooth=False)
	m.loft("body", "duct.throat", [at(a, small), at(a + 3.0, small)], "dark", inside=np.array([a + 1.5, 0, R + high / 2]), inward=True, smooth=False)
	m.cap("body", "duct.back", at(a + 3.0, small), "dark", (1000, 0, R))


def heads(m):
	# The screws that stand out on it: round the tube's joints, along its covers' edges and down its box's
	k = 0

	def round_head(face, size=0.17, finish="steel"):
		nonlocal k
		m.turned("body", f"head.{k}", face, 0, 0, [(size, -0.03), (size, 0.03), (size * 0.6, 0.06)], finish, 8, smooth=False)
		k += 1
	for s, turns in P["rings"]:
		for t in turns:
			for port in (1, -1):
				round_head(m.seat(float(x(s)), port * t))
	for i, q in enumerate(P["doors"]):
		for s, t in q["screws"]:
			for port in (1, -1):
				round_head(m.seat(float(x(s)), port * t, 0.1))
	half = P["box"]["half"]
	for side in (1, -1):
		wall = lambda s, z, w=half: kit.Face((float(x(s)), side * w, z), (-side, 0, 0), (0, 0, 1))
		probe = wall(30, -7)
		if probe.normal[1] * side < 0:
			wall = lambda s, z, w=half: kit.Face((float(x(s)), side * w, z), (side, 0, 0), (0, 0, 1))
		for s, z in P["box"]["screws"]:
			round_head(wall(s, z))
		for s, z in P["canoe"]["screws"]:
			round_head(wall(s, z, P["canoe"]["half"]), 0.15)


# --- what the game reads ---------------------------------------------------------------
ABOUT = "midway between its lugs, its centre of gravity being guessed there; stations are inches aft of its nose's tip"


def gravity(kind):
	return MIDDLE


def points(kind, where, turned):
	# It hangs as any store does, by its lugs' crests in the pylon's hooks: its lugs are taller than a bomb's, so its place lies over
	# its skin, where a bomb's skin would be under the same hooks
	seat = P["lugs"]["top"] - value(FACTS["lug"]["height"])
	at = [MIDDLE + k * LUGS / 2 for k in (-1, 1)]
	return {
		"length": round(LENGTH * INCH, 5), "diameter": round(2 * R * INCH, 5), "nose": where((0, 0, 0)), "tail": where((LENGTH, 0, 0)),
		"gravity": [0.0, 0.0, 0.0], "mount": where((MIDDLE, 0, seat)), "lugs": [where((s, 0, seat)) for s in at],
	}
