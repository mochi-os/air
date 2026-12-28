# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the Arleigh Burke carries under water: the bilge keels, the skeg, the stern
# flap, the shafts' bossings and struts and the rudders' stubs, which stand still,
# and what moves: two propellers with their shafts, and two rudders. Heights over
# the band, as ship.py has them.
import functools
import math

import numpy as np

import ship
from shape import basis, lathe, loft, monotone, tube, unit

B = ship.L["below"]
RED, METAL = "antifouling", "bronze"
MOVING = ("propeller_", "rudder_")   # how the names of its moving parts begin
# An aerofoil's half-thickness along its chord, as a share of its greatest: a rounded nose, thickest at 0.3, a thin tail
FOIL = [(0.0, 0.0), (0.012, 0.3), (0.05, 0.56), (0.12, 0.8), (0.3, 1.0), (0.5, 0.88), (0.72, 0.56), (0.9, 0.24), (1.0, 0.04)]
SECTION = FOIL + [(s, -t) for s, t in FOIL[:0:-1]]   # round it, from the nose down one side and back up the other
SLIT = 0.05   # metres between a rudder and the stub it turns under


def skin(x, z):
	# How high her plating stands over a place under her, starboard
	low, high = ship.KEEL(x), 0.0
	for _ in range(24):
		middle = (low + high) / 2
		low, high = (low, middle) if ship.under(x, middle) >= abs(z) else (middle, high)
	return high


def keel():
	# The starboard bilge keel
	(x0, y0), (x1, y1) = B["keels"]["root"]
	loops = []
	for i, x in enumerate(np.linspace(x0, x1, 18)):
		y = y0 + (y1 - y0) * i / 17
		z = ship.under(x, y)
		out = unit((0, -(ship.under(x, y + 0.2) - ship.under(x, y - 0.2)) / 0.4, 1))
		reach = B["keels"]["depth"] * min(1, 0.15 + min(i, 17 - i) / 2.5)
		root, tip = np.array([x, y, z]) - out * 0.15, np.array([x, y, z]) + out * reach
		across = np.array([0, out[2], -out[1]])
		loops.append([root + across * 0.08, tip + across * 0.02, tip - across * 0.02, root - across * 0.08])
	return loft(loops, RED)


def skeg():
	# On the centreline, under her run
	loops = []
	for i, x in enumerate(np.linspace(-20, -46, 12)):
		foot = ship.KEEL(-12) - 0.02 + 1.9 * max(0, (i - 7) / 4) ** 2
		loops.append([(x, foot, 0.12), (x, ship.KEEL(x) + 0.3, 0.3), (x, ship.KEEL(x) + 0.3, -0.3), (x, foot, -0.12)])
	return loft(loops, RED)


def flap():
	# The plate that carries her underside on past the transom
	f = B["flap"]
	(x0, y0, y1), (x1, y2, y3) = f["root"], f["tip"]
	loop = lambda z: [(x0, y0, z), (x1 + 0.05, y2, z), (x1, (y2 + y3) / 2, z), (x1 + 0.05, y3, z), (x0, y1, z)]
	return loft([loop(-f["half"]), loop(f["half"])], RED)


# --- the shafts and propellers ----------------------------------------------------

def line():
	# The starboard shaft: where it leaves her, the middle of its propeller's blades, and the way along it, forward
	s = B["shafts"]
	(x0, y0), (x1, y1) = s["leaves"], s["screw"]
	start, end = np.array([x0, y0, s["z"]]), np.array([x1, y1, s["z"]])
	return start, end, unit(start - end)


def bearings():
	# What holds the starboard shaft, and stands still: the bossing it leaves her by, and the long bearing ahead of the propeller on its two struts
	s, w = B["shafts"], B["screws"]
	start, end, along = line()
	aft, r = -along, s["radius"]
	at = lambda x: start + aft * ((x - start[0]) / aft[0])
	(fore, back), wide = s["bossing"], s["barrel"]
	reach = (back - fore) / aft[0]
	mesh = lathe(at(fore), aft, [(0, wide * 0.95), (reach * 0.55, wide * 0.95), (reach - 0.6, r + 0.12), (reach - 0.05, r + 0.05), (reach, r + 0.02)], 28, RED)
	x = s["struts"]["x"]
	head = float((end + along * (w["length"] / 2 + 0.04) - at(x)) @ aft)   # it ends a hand's breadth ahead of the hub
	mesh += lathe(at(x), aft, [(-s["struts"]["nose"], r + 0.02), (-s["struts"]["nose"] + 0.05, r + 0.08), (-2.4, wide * 0.80), (-1.5, wide * 0.97), (-1.0, wide), (head - 0.25, wide), (head - 0.04, w["hub"] * 0.94), (head, w["hub"] * 0.88)], 32, RED)
	for lean in s["struts"]["lean"]:
		way = unit((0, 1, lean))
		p = at(x)
		top = p + way * 0.3
		while top[1] < ship.KEEL(x) + 0.3 or abs(top[2]) > ship.under(x, top[1]) - 0.15:
			top = top + way * 0.1
			if top[1] > 1:
				raise ValueError("a shaft's strut misses the hull")
		across = unit(np.cross(way, along))
		ring = lambda c, chord: [c + along * chord * (0.4 - q) + across * h * chord * 0.08 for q, h in SECTION]
		mesh += loft([ring(p, s["struts"]["chord"]), ring(p + (top - p) * 0.5, s["struts"]["chord"]), ring(top, s["struts"]["chord"] * 1.15)], RED, True)
	return mesh


def propeller():
	# The starboard propeller with its shaft, and the middle of its blades on the axis. Seen from astern she turns
	# clockwise going ahead, so that the blades' tops go outward: by the right hand about the way forward. Each blade is
	# laid on the helix of its pitch, its leading edge forward, and falls back toward its tip within the one plane
	s, w = B["shafts"], B["screws"]
	start, end, along = line()
	hub, radius, lead = w["hub"], w["radius"], w["pitch"] / (2 * math.pi)
	first = start - along * ((start[0] - s["bossing"][1]) / along[0] - 0.6)
	mesh = tube(first, end + along * (w["length"] / 2 - 0.05), s["radius"], segments=28, paint=RED)
	n, cap = w["length"] / 2, w["cap"]
	mesh += lathe(end, -along, [(-n, s["radius"] + 0.02), (-n + 0.03, hub * 0.9), (-n + 0.16, hub * 0.98), (-n * 0.4, hub), (n * 0.5, hub), (n, hub * 0.9), (n + 0.04, hub * 0.84)]
		+ [(n + 0.04 + cap * t, hub * 0.84 * (1 - t ** 2.2) ** 0.8) for t in (0.15, 0.3, 0.45, 0.6, 0.75, 0.87, 0.95)] + [(n + 0.04 + cap, 0.0)], 36, METAL)
	up = basis(along)[1]
	side = np.cross(along, up)
	chord = monotone(w["chord"])
	spans = [hub * 0.9 / radius, *np.linspace(hub * 1.04 / radius, 0.9, 11), 0.94, 0.965, 0.985, 0.996, 1.0]
	for k in range(w["blades"]):
		head = 2 * math.pi * k / w["blades"]
		out = lambda a: up * math.cos(a) + side * math.sin(a)
		loops = []
		for share in spans:
			r = share * radius
			t = max(0.0, (share - hub / radius) / (1 - hub / radius))
			lag = -math.radians(w["skew"]) * (1.3 * t * t - 0.3 * t)   # how far its middle lies behind the blade's own line
			long_ = chord(share)
			half = long_ / 2 / math.hypot(r, lead)
			thick = w["thickness"][0] + (w["thickness"][1] - w["thickness"][0]) * t ** 0.7
			loop = []
			for q, h in SECTION:
				a = half * (1 - 2 * q)
				turned = head + lag + a
				way = out(turned + math.pi / 2)
				normal = unit(along * r - way * lead)   # out of the back of the blade, which faces forward
				bow = w["camber"] * long_ * (1 - (1 - 2 * q) ** 2)
				loop.append(end + out(turned) * r + along * lead * a + normal * (thick * h / 2 + bow))
			loops.append(loop)
		mesh += loft(loops, METAL, True)
		# the round plate each blade is bolted down by, which turns it in the hub
		root = out(head)
		mesh += lathe(end + root * hub * 0.9, root, [(0, w["palm"]), (hub * 0.1 + 0.03, w["palm"]), (hub * 0.1 + 0.055, w["palm"] - 0.03)], 24, METAL)
	return mesh, end


# --- the rudders ----------------------------------------------------------------------

def foil(lead, tail, toe, thick):
	# A section of a starboard rudder or its stub, as (x, z): its nose and tail at those stations with no toe, turned
	# about the stock by `toe` degrees, its nose outboard
	r = B["rudders"]
	a, stock = math.radians(toe), r["stock"]
	out = []
	for s, h in SECTION:
		d, side = lead + (tail - lead) * s - stock, h * thick / 2
		out.append((stock + d * math.cos(a) - side * math.sin(a), r["z"] + d * math.sin(a) + side * math.cos(a)))
	return out


def rudder():
	# The starboard rudder, twisted along its height to meet the water as the propeller sends it aft, and what stands
	# still over it: the stub of its own section, let into her plating. With them its stock's place where the two part
	r = B["rudders"]
	split, foot = r["split"], r["foot"]
	thick, toe = monotone(r["thickness"]), monotone(r["toe"])
	lead, tail = (lambda y, p=p: p[0] + (p[1] - p[0]) * (y - split) / (foot - split) for p in (r["lead"], r["tail"]))
	section = lambda y, thin=1.0: foil(lead(y), tail(y), toe(y), thick(y) * thin)
	top = foil(*r["stub"], toe(split), thick(split))
	stub = loft([[(x, skin(x, z) + 0.12, z) for x, z in top], [(x, split, z) for x, z in section(split)]], RED, True)
	heights = [split - SLIT, *np.linspace(split - SLIT, foot + 0.12, 15)[1:]]
	loops = [[(x, y, z) for x, z in section(y)] for y in heights]
	loops += [[(x, y, z) for x, z in section(y, thin)] for y, thin in ((foot + 0.04, 0.85), (foot, 0.45))]
	stock = np.array([r["stock"], split, r["z"]])
	mesh = loft(loops, RED, True) + tube(stock + (0, 0.2, 0), stock - (0, SLIT + 0.2, 0), r["bar"], segments=20, paint=RED)
	return mesh, stock, stub


# --- the whole ------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def fixed():
	# What stands still, both sides
	half = keel() + bearings() + rudder()[2]
	return skeg() + flap() + half + half.mirrored()


def moving():
	# {node: (its mesh, its hinge)}
	out = {}
	for name, (mesh, hinge) in (("propeller_{}_turn", propeller()), ("rudder_{}", rudder()[:2])):
		out[name.format("starboard")] = (mesh, tuple(hinge))
		out[name.format("port")] = (mesh.mirrored(), tuple(hinge * (1, 1, -1)))
	return out


def joints():
	# How each goes (claude/plans/air-defences.md, Joints). Six decimals: a shaft is 27 m long, and an axis a
	# thousandth out would swing its end about
	out, r = {}, B["rudders"]
	axis = [round(float(c), 6) + 0.0 for c in line()[2]]
	for side, hand in (("port", -1), ("starboard", 1)):
		out[f"propeller_{side}_turn"] = {"motion": "rotate", "axis": axis, "drive": "turns made, without end", "keys": [[0, 0], [1, hand * round(2 * math.pi, 6)]], "rate": B["screws"]["rate"]}
		out[f"rudder_{side}"] = {"motion": "rotate", "axis": [0, -1, 0], "drive": "degrees from midships, positive turns her to port", "keys": [[k, round(math.radians(k), 6)] for k in (-r["travel"], r["travel"])], "pace": r["pace"]}
	return out
