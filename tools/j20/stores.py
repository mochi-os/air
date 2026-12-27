# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the J-20 carries outside: a pylon under each wing's two stations, a drop tank or a twin rack under each,
# with its two rails. Each is a node the engine shows by the loadout, and rides on the bending wing. In the facts'
# frame, metres; numpy only.
import math

import numpy as np

import mesh
import surfaces
from airframe import FACTS, curved
from shapes import Maker

STORES = FACTS["stores"]
SHOW = {"motion": "show", "drive": "stores", "keys": [[0, 0], [1, 1]]}


def stations():
	# (number, side, which) of each, port to starboard
	return sorted((number, side, which) for which in ("inner", "outer") for number, side in zip(STORES[which]["numbers"], (-1, 1)))


def under(s, y):
	# The wing's lower face
	middle, half = surfaces.height(s, y)
	return middle - half


def round_(along):
	# The tank's radius so far behind its nose
	return curved(STORES["tank"]["profile"])(along)


def spine(along):
	# The height of the tank's axis so far behind its nose
	low, high = STORES["tank"]["height"]
	return low + (high - low) * np.asarray(along, float) / STORES["tank"]["profile"][-1][0]


def foot(which, s):
	# Where a pylon ends: level, or let into the tank's back where that falls away
	along = np.asarray(s, float) - STORES[which]["nose"]
	return np.minimum(STORES["pylon"]["foot"], spine(along) + round_(along) - 0.025)


def pylon(make, which):
	# Lens-shaped level sections from the tank's back to the wing's lower face, raked with the leading edge
	f, y = STORES[which], STORES[which]["out"]
	x = (1 - np.cos(np.linspace(0, np.pi, 33))) / 2
	wide = STORES["pylon"]["half"] * (1 - (2 * x - 1) ** 2) ** 0.62
	ring = np.concatenate([np.stack([x, wide], 1), np.stack([x, -wide], 1)[-2:0:-1]])
	low, high = np.array(f["foot"], float), np.array(f["head"], float)
	rings = []
	for t in np.linspace(0, 1, 7):
		fore, aft = low + (high - low) * t
		down, up = foot(which, low[0] + (low[1] - low[0]) * ring[:, 0]), under(high[0] + (high[1] - high[0]) * ring[:, 0], y) + 0.012
		rings.append(np.stack([fore + (aft - fore) * ring[:, 0], down + (up - down) * t, y + ring[:, 1]], 1))
	make.rings("pylon", rings, "store")


def tank(make, which):
	t, f = STORES["tank"], STORES[which]
	nose, (length, back) = np.array([f["nose"], spine(0), f["out"]]), t["profile"][-1]
	axis = np.array([length, spine(length) - spine(0), 0.0])
	along = np.unique(np.concatenate([length * np.linspace(0, 1, 49) ** 1.35, [0.004, 0.02]]))
	profile = [(float(a), float(max(round_(a), 0.0015))) for a in along]
	make.turned("tank", nose, axis, [*profile, (length + 0.004, back - 0.012), (length - 0.02, back - 0.02), (length - 0.03, 0.03)], "store", sides=56, recess="dark")
	# two fins canted down and out, and no others
	cant, half = math.radians(t["fins"]["cant"]), t["fins"]["half"]
	for name, sign in (("fin.out", 1), ("fin.in", -1)):
		out, across = np.array([0, -math.sin(cant), sign * math.cos(cant)]), np.array([0, math.cos(cant), sign * math.sin(cant)])
		make.plate(name, [nose + [a, float(spine(a) - spine(0)), 0] + out * b for a, b in t["fins"]["corners"]], across * 2 * half, "store")


def beam(make, name, s, low, high, half, y, ends, finish="store"):
	# A box along the jet with its corners taken off, drawn in at both ends
	bevel = min(half, (high - low) / 2) * 0.35
	section = np.array([[low, -half + bevel], [low, half - bevel], [low + bevel, half], [high - bevel, half], [high, half - bevel], [high, -half + bevel], [high - bevel, -half], [low + bevel, -half]])
	middle = np.array([high, 0.0])
	rings = [np.column_stack([np.full(8, a), *(middle + (section - middle) * k + [0, y]).T]) for a, k in ((s[0], 0.35), (s[0] + ends, 1), (s[1] - ends, 1), (s[1], 0.35))]
	make.rings(name, rings, finish, smooth=False)


def rack(make, which):
	# The fork: a beam under the pylon and two yokes that spread to the rails
	r, f = STORES["rack"], STORES[which]
	y, c, apart = f["out"], f["round"], r["apart"] / 2
	top, low, rail = STORES["pylon"]["foot"] + 0.03, r["beam"], r["rail"][0]
	beam(make, "beam", (c - r["length"] / 2, c + r["length"] / 2), low, top, 0.062, y, 0.22)
	for s in (c - r["yokes"], c + r["yokes"]):
		shape = [(top - 0.05, 0.0), (top - 0.05, 0.062), (rail + 0.025, apart + 0.036), (rail - 0.02, apart + 0.036), (rail - 0.02, apart - 0.036), (low - 0.012, 0.05), (low - 0.012, 0.0)]
		shape = shape + [(h, -z) for h, z in shape[-2:0:-1]]
		make.slab("yoke", [[[s + a, h, y + z] for h, z in shape] for a in (-0.11, 0.11)], "store")
		for z in (-apart, apart):
			make.turned("yoke.bolt", [s, rail + 0.030, y + z], [0, 1, 0], [(-0.02, 0.013), (0.004, 0.013), (0.008, 0.009)], "metal", sides=8)


def rail(make, which, out):
	# One round's launcher, its two feet pressed to the round's back
	r, f = STORES["rack"], STORES[which]
	c, y, (top, low) = f["round"], f["out"] + out * r["apart"] / 2, r["rail"]
	beam(make, "rail", (c - r["reach"], c + r["reach"]), low, top, 0.038, y, 0.10)
	for s in (c - r["feet"], c + r["feet"]):
		make.block("foot", [s, low - 0.004, y], [0.045, 0, 0], [0, 0.012, 0], [0, 0, 0.026], "metal", 0.004)
		for z in (-1, 1):
			make.plate("brace", [[s, low + 0.004, y + z * 0.020], [s, low + 0.004, y + z * 0.044], [s, low - 0.030, y + z * 0.074], [s, low - 0.040, y + z * 0.066]], [0.030, 0, 0], "metal")


def build():
	# ({node: its part}, {joint: its entry})
	from parts import Joint, bend
	out, rig = {}, {}
	def add(name, side, draw, *rest):
		part = mesh.Part()
		draw(Maker(part, side), *rest)
		out[name] = mesh.stitched(mesh.cleaned(part))
		rig[name] = Joint(dict(SHOW), rig[flex].origin, flex)
	for number, side, which in stations():
		f = STORES[which]
		flex, s = f"flex_pylon_{number}", sum(f["head"]) / 2
		rig[flex] = bend(np.array([s, float(under(s, f["out"])), f["out"] * side]))
		add(f"pylon_{number}", side, pylon, which)
		add(f"tank_{number}", side, tank, which)
		add(f"rack_{number}", side, rack, which)
		for letter, out_ in (("a", -side), ("b", side)):       # a is the port one on either wing
			add(f"rail_{number}{letter}", side, rail, which, out_)
	return out, rig


def mounts(number, side, which):
	# Where the pylon meets the wing, and the place on each rail a missile's back is held at
	r, f = STORES["rack"], STORES[which]
	s = sum(f["head"]) / 2
	return [s, float(under(s, f["out"])), f["out"] * side], {f"rail_{number}{letter}": [f["round"], r["rail"][1] - 0.016, f["out"] * side + out * r["apart"] / 2] for letter, out in (("a", -1), ("b", 1))}
