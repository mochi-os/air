# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the Type 055 carries under water: the bow dome, the bilge keels and the
# skeg, which stand still, and what moves: two propellers with their shafts, two
# rudders and two pairs of stabiliser fins, each a node on its own axis.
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


def dome():
	# The bow dome: a body of revolution, flattened a little
	d = B["dome"]
	length, profile = d["nose"] - d["tail"], []
	for s in [0.32 * (k / 12) ** 2 for k in range(12)] + [0.32 + 0.68 * math.sin(math.pi / 2 * k / 15) for k in range(16)]:
		r = (1 - (1 - min(1, s / 0.32)) ** 2.3) ** 0.5 if s < 0.32 else (1 - ((s - 0.32) / 0.68) ** 2) ** 0.8
		profile.append((-s * length, r))
	profile[0], profile[-1] = (0.0, 0.0), (-length, 0.0)
	ball = lathe((0, 0, 0), (1, 0, 0), profile[::-1], 40, RED)
	return Mesh().add([(p[0] + d["nose"], p[1] * d["radius"][1] + d["height"], p[2] * d["radius"][0]) for p in ball.points], ball.faces, ball.paints, ball.smooth)


def keel():
	# The starboard bilge keel: a flat plate square to the bilge, its ends rounded away over the last of its length
	(x0, y0), (x1, y1) = B["keels"]["root"]
	run, long_ = B["keels"]["run"], x0 - x1
	ends = [run * (1 - math.cos(math.pi / 2 * k / 7)) for k in range(8)]
	loops = []
	for s in [*ends, *np.linspace(run, long_ - run, 16)[1:-1], *(long_ - e for e in ends[::-1])]:
		x, y = x0 - s, y0 + (y1 - y0) * s / long_
		z = ship.under(x, y)
		out = unit((0, -(ship.under(x, y + 0.2) - ship.under(x, y - 0.2)) / 0.4, 1))
		short = max(0.0, 1 - min(s, long_ - s) / run)
		reach = B["keels"]["depth"] * max(0.03, math.sqrt(1 - short * short))
		root, tip = np.array([x, y, z]) - out * 0.15, np.array([x, y, z]) + out * reach
		across = np.array([0, out[2], -out[1]])
		loops.append([root + across * 0.09, tip + across * 0.02, tip - across * 0.02, root - across * 0.09])
	return loft(loops, RED)


def skeg():
	# On the centreline, under her run
	a, c = B["skeg"]["x"]
	t, loops = B["skeg"]["thickness"] / 2, []
	for i, x in enumerate(np.linspace(a, c, 12)):
		foot = -7.8 + 1.2 * max(0, (i - 9) / 2) ** 2
		w = t * (1 - 0.75 * i / 11)
		loops.append([(x, foot, w), (x, ship.KEEL(x) + 0.3, t), (x, ship.KEEL(x) + 0.3, -t), (x, foot, -w)])
	return loft(loops, RED)


# --- the shafts and propellers ----------------------------------------------------

def line():
	# The starboard shaft: where it leaves her, the middle of its propeller's blades, and the way along it, forward
	s = B["shafts"]
	(x0, y0), (x1, y1) = s["leaves"], s["screw"]
	start, end = np.array([x0, y0, s["z"]]), np.array([x1, y1, s["z"]])
	return start, end, unit(start - end)


def bearings():
	# What holds the starboard shaft, and stands still: the bossing it leaves her by, its brackets, and the sleeve that
	# closes the last bracket up to the propeller
	s, w = B["shafts"], B["screws"]
	start, end, along = line()
	aft, r = -along, s["radius"]
	at = lambda x: start + aft * ((x - start[0]) / aft[0])
	(fore, back), wide = s["bossing"], s["barrel"]
	reach = (back - fore) / aft[0]
	mesh = lathe(at(fore), aft, [(0, wide * 1.1), (reach - 1.6, wide * 1.1), (reach - 0.5, wide), (reach - 0.1, r + 0.07), (reach, r + 0.02)], 28, RED)
	for x in s["brackets"]:
		p = at(x)
		mesh += lathe(p - aft * 0.75, aft, [(0, r + 0.02), (0.06, wide * 0.86), (0.25, wide), (1.25, wide), (1.44, wide * 0.86), (1.5, r + 0.02)], 28, RED)
		for lean in s["lean"]:
			way = unit((0, 1, lean))
			top = p + way * 0.3
			while top[1] < ship.KEEL(x) + 0.35 or abs(top[2]) > ship.under(x, top[1]) - 0.15:
				top = top + way * 0.1
				if top[1] > 1:
					raise ValueError("a shaft's bracket misses the hull")
			across = unit(np.cross(way, along))
			ring = lambda c, chord: [c + along * chord * (0.4 - q) + across * h * chord * 0.075 for q, h in SECTION]
			mesh += loft([ring(p, 1.25), ring(p + (top - p) * 0.5, 1.3), ring(top, 1.6)], RED, True)
	# the sleeve ends a hand's breadth ahead of the hub
	head = end + along * (w["length"] / 2 + 0.04)
	last = at(s["brackets"][-1]) + aft * 0.6
	gap = float((head - last) @ aft)
	mesh += lathe(last, aft, [(0, wide * 0.84), (0.04, wide * 1.04), (gap - 0.05, w["hub"] * 0.92), (gap, w["hub"] * 0.88)], 28, RED)
	return mesh


def propeller():
	# The starboard propeller with its shaft, and the middle of its blades on the axis. Seen from astern she turns
	# clockwise going ahead, so that the blades' tops go outward: by the right hand about the way forward. Each blade is
	# laid on the helix of its pitch, its leading edge forward, and falls back toward its tip within the one plane
	s, w = B["shafts"], B["screws"]
	start, end, along = line()
	hub, radius, lead = w["hub"], w["radius"], w["pitch"] / (2 * math.pi)
	shaft = start - along * ((start[0] - s["bossing"][1]) / along[0] - 0.6)
	mesh = tube(shaft, end + along * (w["length"] / 2 - 0.05), s["radius"], segments=28, paint=RED)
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


# --- the rudders and fins -----------------------------------------------------------

def inside(p):
	# Whether a place lies within her under water, on the starboard side
	x, y, z = p
	return y > ship.BOOTED or (y > ship.floor(x) and z < ship.under(x, y))


def reached(point, way, low=-2.5, high=2.5):
	# How far from a point along `way`, which leads out of her, her plating lies
	if not inside(point + way * low) or inside(point + way * high):
		raise ValueError(f"her plating is not met from {np.round(point, 2)}")
	for _ in range(24):
		middle = (low + high) / 2
		low, high = (middle, high) if inside(point + way * middle) else (low, middle)
	return low


def section(pair, tail, stock, share, thick):
	# A blade's section part way out: its corners ahead of the stock and to its side
	front, back = (p[0] + (p[1] - p[0]) * share - stock for p in (pair, tail))
	return [(front - (front - back) * s, h * thick / 2) for s, h in SECTION]


@functools.lru_cache(None)
def blade(kind, number=0):
	# A rudder or a fin on the starboard side: its mesh, where its stock's axis leaves the plating, that axis, outward,
	# and what stands still over it. Its root is cut to clear the plating however far it turns; where it has a pad, a
	# block of its own section fixed to the hull, the root is cut square to the stock and turns flat under that
	f = B[kind][number]
	lean = math.radians(f["lean"])   # how far below the level its stock points
	away = np.array([0, -math.sin(lean), math.cos(lean)])
	start = np.array([f["stock"], f.get("y", 0.0), f["z"] if "z" in f else ship.under(f["stock"], f["y"])])
	foot = start + away * reached(start, away)
	ahead = np.array([1.0, 0, 0])
	across = np.cross(away, ahead)
	thick, travel, span = f["thickness"], math.radians(f["travel"]), f["span"]

	def plating(u, v, turned=0.0):
		c, s = math.cos(turned), math.sin(turned)
		return reached(foot + ahead * (u * c - v * s) + across * (u * s + v * c), away)
	at = lambda share: section(f["lead"], f["trail"], f["stock"], share, thick[0] + (thick[1] - thick[0]) * share)
	place = lambda u, v, t: foot + ahead * u + across * v + away * t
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
		fixed = loft([[place(u, v, plating(u, v) - 0.12) for u, v in flare], [place(u, v, level - SLIT) for u, v in base]], RED, True)
	loops = [[place(u, v, t) for (u, v), t in zip(root, cuts)]]
	# each later section lies square to the stock, and the tip is rounded over
	for share, thin in ((0.4, 1), (0.7, 1), (1 - 0.09 / span, 1), (1 - 0.03 / span, 0.8), (1.0, 0.4)):
		loops.append([place(u, v * thin, span * share) for u, v in at(share)])
	mesh = loft(loops, RED, True) + tube(foot - away * 0.3, foot + away * (max(cuts) + 0.3), f["bar"], segments=20, paint=RED)
	return mesh, foot, away, fixed


# --- the whole ------------------------------------------------------------------------

def parts():
	# {node: (its mesh in the ship's axes, its parent, its hinge)}
	half = keel() + bearings() + blade("rudders")[3]
	out = {"appendages": (dome() + skeg() + half + half.mirrored(), "hull", (0, 0, 0))}
	pieces = {"propeller_{}_turn": propeller(), "rudder_{}": blade("rudders")[:2], "stabiliser_forward_{}": blade("fins", 0)[:2], "stabiliser_aft_{}": blade("fins", 1)[:2]}
	for name, (mesh, hinge) in pieces.items():
		hinge = np.asarray(hinge, float)
		out[name.format("starboard")] = (mesh, "hull", tuple(hinge))
		out[name.format("port")] = (mesh.mirrored(), "hull", tuple(hinge * (1, 1, -1)))
	return out


def joints():
	# How each goes (claude/plans/air-defences.md, Joints). Six decimals: a shaft is 20 m long, and an axis a
	# thousandth out would swing its end about
	out = {}
	along = line()[2]
	exact = lambda v: [round(float(c), 6) + 0.0 for c in v]
	for side, hand in (("port", -1), ("starboard", 1)):
		out[f"propeller_{side}_turn"] = {"motion": "rotate", "axis": exact(along), "drive": "turns made, without end", "keys": [[0, 0], [1, hand * round(2 * math.pi, 6)]], "rate": B["screws"]["rate"]}
		way = B["rudders"][0]["travel"]
		out[f"rudder_{side}"] = {"motion": "rotate", "axis": [0, -1, 0], "drive": "degrees from midships, positive turns her to port", "keys": [[k, round(math.radians(k), 6)] for k in (-way, way)], "pace": B["rudders"][0]["pace"]}
		for number, place in enumerate(("forward", "aft")):
			f = B["fins"][number]
			away = blade("fins", number)[2] * (1, 1, hand)
			# about the stock pointing inward, the port fin's nose goes up and the starboard one's down
			out[f"stabiliser_{place}_{side}"] = {"motion": "rotate", "axis": exact(-away), "drive": "degrees from rest, positive rolls her to starboard", "keys": [[k, round(math.radians(k), 6)] for k in (-f["travel"], f["travel"])], "pace": f["pace"]}
	return out
