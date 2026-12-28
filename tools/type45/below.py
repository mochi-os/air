# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What HMS Defender carries under water: her bilge keels, skeg and shaft
# brackets, which stand still, and what moves: two propellers with their shafts,
# two rudders and a pair of stabiliser fins, each a node on its own axis.
# After the Type 055's (../type055/below.py).
import functools
import math

import numpy as np

import ship
from shape import Mesh, basis, lathe, loft, monotone, tube, turn, unit

B = ship.L["below"]
RED, METAL = "antifouling", "bronze"
MOVING = ("propeller_", "rudder_", "stabiliser_")   # how the names of its moving parts begin
# An aerofoil's half-thickness along its chord, as a share of its greatest: a rounded nose, thickest at 0.3, a thin tail
FOIL = [(0.0, 0.0), (0.012, 0.3), (0.05, 0.56), (0.12, 0.8), (0.3, 1.0), (0.5, 0.88), (0.72, 0.56), (0.9, 0.24), (1.0, 0.04)]
SECTION = FOIL + [(s, -t) for s, t in FOIL[:0:-1]]   # round it, from the nose down one side and back up the other
SLIT = 0.05   # metres kept between a turning blade's root and the plating it sweeps under


def plated(x, z):
	# The height of her bottom's plating at a station, so far out
	low, high = ship.KEEL(x), 0.0
	if ship.under(x, low) >= z:
		return low
	for _ in range(30):
		middle = (low + high) / 2
		low, high = (low, middle) if ship.under(x, middle) >= z else (middle, high)
	return low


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
		loops.append([root + across * 0.09, tip + across * 0.02, tip - across * 0.02, root - across * 0.09])
	return loft(loops, RED)


def skeg():
	# On the centreline, under her run
	a, c = B["skeg"]["x"]
	loops, t = [], B["skeg"]["thickness"] / 2
	for i, x in enumerate(np.linspace(a, c, 12)):
		foot = -5.3 + 1.0 * max(0, (i - 9) / 2) ** 2
		w = t * (1 - 0.75 * i / 11)
		loops.append([(x, foot, w), (x, ship.KEEL(x) + 0.3, t), (x, ship.KEEL(x) + 0.3, -t), (x, foot, -w)])
	return loft(loops, RED)


# --- the shafts and propellers ----------------------------------------------------

def line():
	# The starboard shaft: the middle of its propeller's blades, and the way along it, forward: up, and outward
	s = B["shafts"]
	x, y = s["screw"]
	return np.array([x, y, s["z"]]), unit((1, s["rise"], s["splay"]))


def on(x):
	# The middle of the starboard shaft at a station
	end, along = line()
	return end + along * ((x - end[0]) / along[0])


def bearings():
	# What holds the starboard shaft, and stands still: the bossing it leaves her by, its brackets, and the sleeve that
	# closes the after one up to the propeller
	s, w = B["shafts"], B["screws"]
	end, along = line()
	aft, r, wide = -along, s["radius"], s["barrel"]
	run = lambda a, b: (b - a) / aft[0]   # how far along it lies between two stations
	fore, full, back = s["bossing"]
	long_ = run(fore, back)
	mesh = lathe(on(fore), aft, [(0, 0.05), (run(fore, full), wide), (long_ - 1.2, wide), (long_ - 0.3, wide * 0.88), (long_ - 0.06, r + 0.08), (long_, r + 0.02)], 28, RED)
	# the web that joins the bossing to her plating, a foil in plan
	chord, foot, head = back + 0.9 - full, [], []
	for q, h in SECTION:
		x = full + chord * q
		p = on(x) + (0, 0, h * wide * 0.8)
		foot.append(p)
		head.append((x, plated(x, p[2]) + 0.25, p[2]))
	mesh += loft([foot, head], RED, True)
	for bracket in s["brackets"]:
		a, b = bracket["barrel"]
		n, p = run(a, b), on(bracket["arms"])
		mesh += lathe(on(a), aft, [(0, r + 0.02), (0.06, wide * 0.8), (0.4, wide), (n - 0.06, wide), (n, wide - 0.05), (n + 0.001, r + 0.02)], 28, RED)
		for lean in s["lean"]:
			way = unit((0, 1, lean))
			top = p + way * 0.3
			while top[1] < plated(top[0], top[2]) + 0.3:
				top = top + way * 0.05
				if top[1] > 1:
					raise ValueError("a shaft's bracket misses the hull")
			across = unit(np.cross(way, along))
			ring = lambda c, chord: [c + along * chord * (0.45 - q) + across * h * chord * 0.09 for q, h in SECTION]
			mesh += loft([ring(p, 0.95), ring(p + (top - p) * 0.5, 0.95), ring(top, 1.0)], RED, True)
	last, head = on(s["brackets"][-1]["barrel"][1]), end + along * (w["length"] / 2 + 0.04)
	gap = float((head - last) @ aft)
	return mesh + lathe(last + aft * 0.03, aft, [(0, wide * 0.86), (0.05, wide * 1.02), (gap - 0.09, w["hub"] * 0.92), (gap - 0.03, w["hub"] * 0.88)], 28, RED)


def propeller():
	# The starboard propeller with its shaft and the coupling on that, and the middle of its blades on the axis. Seen from
	# astern she turns clockwise going ahead, so that the blades' tops go outward: by the right hand about the way
	# forward. Each blade is laid on the helix of its pitch, its leading edge forward, and falls back toward its tip
	s, w = B["shafts"], B["screws"]
	end, along = line()
	hub, radius, lead = w["hub"], w["radius"], w["pitch"] / (2 * math.pi)
	mesh = tube(on(s["bossing"][2]) + along * 0.6, end + along * (w["length"] / 2 - 0.05), s["radius"], segments=28, paint=RED)
	a, b = s["coupling"]
	n, wide = (a - b) / along[0], s["barrel"]
	mesh += lathe(on(a), -along, [(0, s["radius"] + 0.02), (0.001, wide - 0.04), (0.04, wide), (n - 0.16, wide), (n - 0.12, wide - 0.05), (n - 0.02, wide - 0.05), (n, s["radius"] + 0.02)], 28, RED)
	n, cap = w["length"] / 2, w["cap"]
	mesh += lathe(end, -along, [(-n, s["radius"] + 0.02), (-n + 0.03, hub * 0.9), (-n + 0.16, hub * 0.98), (-n * 0.4, hub), (n * 0.5, hub), (n, hub * 0.9), (n + 0.04, hub * 0.84)]
		+ [(n + 0.04 + cap * t, hub * 0.84 * (1 - t ** 2.2) ** 0.8) for t in (0.15, 0.3, 0.45, 0.6, 0.75, 0.87, 0.95)] + [(n + 0.04 + cap, 0.0)], 36, METAL)
	up = basis(along)[1]
	side = np.cross(along, up)
	chord = monotone(w["chord"])
	spans = [hub * 0.88 / radius, *np.linspace(hub * 1.04 / radius, 0.9, 11), 0.94, 0.965, 0.985, 0.996, 1.0]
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
	return mesh, end


# --- the rudders and fins -----------------------------------------------------------

def inside(p):
	# Whether a place lies within her under water, on the starboard side
	x, y, z = p
	return y > 0 or (y > ship.KEEL(x) and z < ship.under(x, y))


def reached(point, way, low=-2.5, high=2.5):
	# How far from a point along `way`, which leads out of her, her plating lies
	if not inside(point + way * low) or inside(point + way * high):
		raise ValueError(f"her plating is not met from {np.round(point, 2)}")
	for _ in range(24):
		middle = (low + high) / 2
		low, high = (middle, high) if inside(point + way * middle) else (low, middle)
	return low


@functools.lru_cache(None)
def blade(kind):
	# A rudder or a fin on the starboard side: its mesh, where its stock's axis leaves the plating, that axis, outward,
	# and what stands still over it. Its root is cut to clear the plating however far it turns; where it has a pad, a
	# block of its own section fixed to the hull, the root is cut square to the stock and turns flat under that
	f, paint = B[kind], "boot" if kind == "rudders" else RED
	lean = math.radians(f["lean"])   # how far below the level its stock points
	away = np.array([0, -math.sin(lean), math.cos(lean)])
	start = np.array([f["stock"], f["y"], f["z"] if "z" in f else ship.under(f["stock"], f["y"])])
	foot = start + away * reached(start, away)
	ahead = np.array([1.0, 0, 0])
	across = np.cross(away, ahead)
	thick, travel, span, curve = f["thickness"], math.radians(f["travel"]), f["span"], f["round"]
	place = lambda u, v, t: foot + ahead * u + across * v + away * t

	def at(share):
		# Its section part way out: its corners ahead of the stock and to its side. The leading corner of its tip is a quarter circle
		front, back = (p[0] + (p[1] - p[0]) * share - f["stock"] for p in (f["lead"], f["trail"]))
		past = max(0.0, 1 - (1 - share) * span / curve)
		front -= curve * (1 - math.sqrt(1 - past * past))
		t = thick[0] + (thick[1] - thick[0]) * share
		return [(front - (front - back) * s, h * t / 2) for s, h in SECTION]

	def plating(u, v, turned=0.0):
		c, s = math.cos(turned), math.sin(turned)
		return reached(foot + ahead * (u * c - v * s) + across * (u * s + v * c), away)
	most = lambda u, v: max(plating(u, v, a) for a in np.linspace(-travel, travel, 11)) + SLIT
	root = at(0)
	cuts = [most(u, v) for u, v in root]
	# the section where each corner is cut, not at the stock's foot
	root = [at(max(0.0, t) / span)[k] for k, t in enumerate(cuts)]
	cuts = [most(u, v) for u, v in root]
	fixed = Mesh()
	if "pad" in f:
		level = max(cuts) + 0.02
		cuts = [level] * len(cuts)
		wide = f["pad"]   # how much longer and thicker the pad is than the root under it
		base = [(u * (1 + wide / 4), v * (1 + wide)) for u, v in root]
		flare = [(u * (1 + wide / 2), v * (1 + wide * 2.5)) for u, v in root]
		fixed = loft([[place(u, v, plating(u, v) - 0.12) for u, v in flare], [place(u, v, level - SLIT) for u, v in base]], paint, True)
	loops = [[place(u, v, t) for (u, v), t in zip(root, cuts)]]
	# each later section lies square to the stock, and the tip is rounded over
	for out, thin in ((span * 0.4, 1), (span * 0.7, 1), *((span - curve * c, 1) for c in (1.0, 0.6, 0.3)), (span - 0.09, 1), (span - 0.03, 0.8), (span, 0.4)):
		loops.append([place(u, v * thin, out) for u, v in at(out / span)])
	mesh = loft(loops, paint, True) + tube(foot - away * 0.3, foot + away * (max(cuts) + 0.3), f["bar"], segments=20, paint=paint)
	return mesh, foot, away, fixed


# --- the whole ------------------------------------------------------------------------

def parts():
	# {node: (its mesh in the ship's axes, its parent, its hinge)}
	half = keel() + bearings() + blade("rudders")[3]
	out = {"appendages": (skeg() + half + half.mirrored(), "hull", (0, 0, 0))}
	for name, (mesh, hinge) in {"propeller_{}_turn": propeller(), "rudder_{}": blade("rudders")[:2], "stabiliser_middle_{}": blade("fins")[:2]}.items():
		out[name.format("starboard")] = (mesh, "hull", tuple(hinge))
		out[name.format("port")] = (mesh.mirrored(), "hull", tuple(hinge * (1, 1, -1)))
	return out


def joints():
	# How each goes (claude/plans/air-defences.md, Joints)
	out, keys = {}, lambda way: [[k, math.radians(k)] for k in (-way, way)]
	for side, hand in (("port", -1), ("starboard", 1)):
		mirror = np.array([1, 1, hand])
		out[f"propeller_{side}_turn"] = {"motion": "rotate", "axis": line()[1] * mirror, "drive": "turns made, without end", "keys": [[0, 0], [1, hand * 2 * math.pi]], "rate": B["screws"]["rate"]}
		# about a stock pointing down, a rudder's tail goes to port
		out[f"rudder_{side}"] = {"motion": "rotate", "axis": blade("rudders")[2] * mirror, "drive": "degrees from midships, positive turns her to port", "keys": keys(B["rudders"]["travel"]), "pace": B["rudders"]["pace"]}
		# about one pointing inward, the port fin's nose goes up and the starboard one's down
		out[f"stabiliser_middle_{side}"] = {"motion": "rotate", "axis": -blade("fins")[2] * mirror, "drive": "degrees from rest, positive rolls her to starboard", "keys": keys(B["fins"]["travel"]), "pace": B["fins"]["pace"]}
	return out
