# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the F-16 carries its stores on, its tanks and its targeting pod, each a
# node of its own that the loadout shows. Stations count from the port wingtip:
# 1 and 9 the tip launchers, 2 and 8 a launcher on a deep pylon, 3 and 7 the
# bomb pylons, 4 and 6 the wing tanks', 5 the tank on the middle line, 5r the
# pod to starboard of the intake. Numbers in facts.json under `stores`; places as in exterior.py: FS,
# BL, WL, inches.
import json
from pathlib import Path

import numpy as np

import airframe
import details as D
import fittings as F
import surfaces

FACTS = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())["stores"]
SHOW = [[0.0, 0.0], [1.0, 1.0]]
BODY = airframe.Skin("body")
WING = surfaces.Wing()
SIDES = ((1, "right"), (-1, "left"))
STATION = {(1, "tip"): 9, (1, "outer"): 8, (1, "middle"): 7, (1, "inner"): 6, (-1, "tip"): 1, (-1, "outer"): 2, (-1, "middle"): 3, (-1, "inner"): 4}


class Axis:
	# A store's own axes: s along it from its nose, a across it, h up from it
	def __init__(self, nose, tail, up=(0, 0, 1), flip=1):
		self.o = np.asarray(nose, float)
		self.s = F.unit(np.asarray(tail, float) - self.o)
		up = np.asarray(up, float)
		self.h = F.unit(up - self.s * (up @ self.s))
		self.a = np.cross(self.h, self.s) * flip

	def at(self, s, a, h):
		s, a, h = np.broadcast_arrays(*(np.asarray(v, float) for v in (s, a, h)))
		return self.o + s[..., None] * self.s + a[..., None] * self.a + h[..., None] * self.h


def solid(m, node, name, rings, finish, smooth=False, ends=(None, None)):
	"""A closed loft with both ends shut."""
	rings = np.asarray(rings, float)
	m.loft(node, name, rings, finish, closed=True, smooth=smooth)
	for k, other, tag in ((0, 1, "a"), (-1, -2, "b")):
		m.cap(node, f"{name}.{tag}", rings[k], ends[k] or finish, rings[other].mean(0) + (rings[other].mean(0) - rings[k].mean(0)))


def slab(m, node, name, side, rows, low, high, finish, columns=9, cover=None):
	"""An upright fairing from its sections. rows: [share of the way up, front, rear, middle BL, half thickness, half at the front, nose's
	length, tail's length, half at the rear]; low, high: the WL of its foot and head by FS and BL; cover: the foot's own finish."""
	rings = []
	for q, front, rear, y, half, fore, nose, tail, back in rows:
		k = np.linspace(0, 1, 6)
		s = np.concatenate([front + nose * k, np.linspace(front + nose, rear - tail, columns)[1:-1], rear - tail + tail * k[::5]])
		w = np.concatenate([fore + (half - fore) * np.sqrt(1 - (1 - k) ** 2), np.full(columns - 2, half), [half, back]])
		at = lambda sign, s, w: np.column_stack([s, side * y + sign * w, low(s, y + side * sign * w) * (1 - q) + high(s, y + side * sign * w) * q])
		rings.append(np.vstack([at(1, s[::-1], w[::-1]), at(-1, s, w)]))
	m.loft(node, name, np.array(rings), finish, closed=True, smooth=False)
	for k, other, tag, wears in ((0, 1, "foot", cover or finish), (-1, -2, "head", finish)):
		ring = rings[k]
		n = len(ring) // 2       # a strip across, not a fan: the section is long and may be stepped
		m.loft(node, f"{name}.{tag}", np.stack([ring[:n][::-1], ring[n:]]), wears, inside=rings[other].mean(0) + (rings[other].mean(0) - ring.mean(0)) * 4, smooth=False)
	return rings


def launcher(m, node, axis, name):
	"""The rail launcher both tips and the outer pylons carry: h up from the rail's face to the side that is bolted on."""
	f = FACTS["launcher"]
	long, half, tall, rail = f["length"], f["half"], f["tall"], f["rail"]
	s = np.concatenate([[p[0] for p in f["nose"]], np.linspace(12, long, 9)])
	top = np.interp(s, *np.array(f["nose"]).T)
	slim = np.interp(s, [0, 0.8, 2.0, 4.0], [0.62, 0.84, 0.96, 1.0]) * half
	r = np.minimum(0.45, (top - rail) * 0.3)
	rings = [axis.at(v, np.array([-w, w, w, w - e, e - w, -w]), np.array([rail, rail, t - e, t, t, t - e])) for v, w, t, e in zip(s, slim, top, r)]
	solid(m, node, f"{name}.body", rings, "launcher")
	for k in (-1, 1):     # the rail's lips, stepped back where a missile's hangers go on
		edge = np.array([(0.42, rail + 0.05), (0.42, 0), (f["lip"], 0), (f["lip"], rail + 0.05)]) * [k, 1]
		solid(m, node, f"{name}.rail.{k}", [axis.at(v, edge[:, 0], edge[:, 1]) for v in (3.2, long - 0.4)], "rail")
	m.loft(node, f"{name}.slot", axis.at(np.array([[3.3, 3.3], [long - 0.5] * 2]), np.array([[-0.42, 0.42]] * 2), np.full((2, 2), rail - 0.04)), "dark", facing=-axis.h)
	for k in (-1, 1):     # the latch in each cheek with its lever, and the bolts below its middle
		x, h = f["latch"]
		m.loft(node, f"{name}.latch.{k}", axis.at(np.array([[x - 0.9, x + 0.9]] * 2), k * (half + 0.06), np.array([[h - 0.65] * 2, [h + 0.65] * 2])), "dark", facing=axis.a * k)
		m.box(node, f"{name}.lever.{k}", axis.at(x - 0.35, k * (half + 0.12), h - 0.7), (0.28, 0.14, 1.2), "launcher", axes=[axis.s, axis.a, axis.h], bevel=0.04)
		for i, (x, h) in enumerate(f["bolts"]):
			ring = np.linspace(0, 2 * np.pi, 9)[:-1]
			m.cap(node, f"{name}.bolt.{k}.{i}", axis.at(x + 0.3 * np.cos(ring), k * (half + 0.06), h + 0.3 * np.sin(ring)), "dark", axis.at(x, 0, h))
		# the row of fasteners along its upper edge stands under a thin strap
		m.loft(node, f"{name}.strap.{k}", np.stack([axis.at(np.array([12.5, 60.0]), k * (half + v), h) for v, h in ((0.0, tall - 0.55), (0.04, tall - 0.57), (0.04, tall - 1.2), (0.0, tall - 1.22))]), "launcher", inside=axis.at(36, 0, 3), smooth=False)


def word(side):
	return "right" if side > 0 else "left"


def seats(m, node, at):
	# The game hangs a round from the node named for its seat (places.py): the AIM-9M's is the launcher's own
	for kind in ("aim9x", "aim120c"):
		m.joint(f"{node}_{kind}", at, node)


def tip(m, side):
	f = FACTS["tip"]
	number = STATION[side, "tip"]
	home = m.joint(f"flex_station_{number}", (365, side * 180.0, 100.0), f"wing_outer_{word(side)}", "bend")
	node = m.joint(f"rail_{number}", (365, side * 180.0, 100.0), home)
	seats(m, node, (365, side * 180.0, 100.0))
	nose, tail = (np.array(p) * [1, side, 1] for p in (f["nose"], f["tail"]))
	launcher(m, node, Axis(nose, tail, (0, -side, 0)), node)
	x = (1 - np.cos(np.linspace(0, np.pi, 15))) / 2     # it bolts straight to the wing's end, in the wing's own section
	solid(m, node, f"{node}.seat", [WING.grid([b], x)[0][:, [0, 2, 1]] * [1, side, 1] for b in (179.7, 180.8)], "paint")
	lamp = tail + [0.0, -side * 2.4, 0.0]
	m.tube(node, f"{node}.lamp", [lamp + [-0.2, 0, 0], lamp + [0.5, 0, 0], lamp + [0.75, 0, 0]], [0.55, 0.5, 0.2], "formation", columns=10)
	c = f["light"]
	foot, top = (np.array(p) * [1, side, 1] for p in (c["foot"], c["top"]))
	r = c["radius"]
	at = lambda k: foot + (top - foot) * k
	m.tube(node, f"{node}.light.base", [at(-0.5), at(0.3)], r * 1.02, "starboard" if side > 0 else "port", columns=16)
	m.tube(node, f"{node}.light", [at(0.3), at(0.62), at(0.85), at(0.97), at(1.0)], [r, r * 0.94, r * 0.7, r * 0.35, 0.03], "starboard_clear" if side > 0 else "port_clear", columns=16)
	(s0, s1), (b0, b1) = c["notch"]
	roof = lambda s: nose[2] + (s - nose[0]) * (tail[2] - nose[2]) / (tail[0] - nose[0]) + FACTS["launcher"]["half"] + 0.04
	m.loft(node, f"{node}.notch", np.array([[[s, side * b, roof(s)] for b in (b0, b1)] for s in (s0, s1)]), "dark", facing=(0, 0, 1), smooth=False)


def outer(m, side, under):
	f = FACTS["outer"]
	number, y = STATION[side, "outer"], f["bl"]
	home = m.joint(f"flex_station_{number}", (387, side * y, 98.0), f"wing_outer_{word(side)}", "bend")
	node = m.joint(f"pylon_{number}", (387, side * y, 98.0), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	head = lambda s, b=y: under(np.minimum(s, 408.5), b) + 0.35
	s0, s1, s2, s3 = f["stations"]      # its front, where it starts to widen, where the box is full, and its open rear
	low = lambda s, b=y: np.interp(s, f["low"][0], f["low"][1])
	slab(m, node, f"{node}.front", side, [[q, s0 + 2.2 * q, s1 + 1, y, 1.7, 0.45, 5.0, 1.0, 1.7] for q in (0, 0.5, 1)], low, head, "paint")
	rings = []
	wide, e = f["wide"] / 2, 2.0
	for s in np.concatenate([np.linspace(s1, s2, 5), np.linspace(s2, s3, 5)[1:]]):
		k = np.clip((s - s1) / (s2 - s1), 0, 1)
		w, c, z, t = 1.7 + (wide - 1.7) * k, 0.2 + (e - 0.2) * k, float(low(s)), float(head(s))
		rings.append([[s, side * y + a, h] for a, h in ((-w + c, z), (w - c, z), (w, z + c * 1.3), (w, t), (-w, t), (-w, z + c * 1.3))])
	rings = np.array(rings)
	m.loft(node, f"{node}.box", rings, "paint", closed=True, smooth=False)
	m.cap(node, f"{node}.box.a", rings[0], "paint", rings[-1].mean(0))
	middle = rings[-1].mean(0)
	rim = middle + (rings[-1] - middle) * [1, 0.91, 0.87]
	deep = rim - [9.0, 0, 0]
	m.loft(node, f"{node}.rim", np.array([rings[-1], rim]), "paint", closed=True, inside=middle - [5, 0, 0], smooth=False)
	m.loft(node, f"{node}.well", np.array([rim, deep]), "dark", closed=True, inward=True, smooth=False)
	m.cap(node, f"{node}.well.floor", deep, "dark", middle - [30, 0, 0])
	z = f["bar"]
	m.box(node, f"{node}.bar", (s3 - 0.9, side * y, z), (0.7, wide * 0.94, 1.35), "paint", bevel=0.06)
	for k in (-1, 1):
		m.loft(node, f"{node}.bar.{k}", np.array([[[s3 - 0.18, side * y + k * 1.85 + a, z + h] for a in (-1.45, 1.45)] for h in (-0.85, 0.85)]), "bare", facing=(1, 0, 0))
	# the missile's launcher under it, its shoe let into the notch in the launcher's top
	rail = m.joint(f"rail_{number}", (357, side * y, 87.0), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	seats(m, rail, (357, side * y, 87.0))
	nose, tail = (np.array([p[0], side * y, p[1]]) for p in f["rail"])
	launcher(m, rail, Axis(nose, tail), rail)


def middle(m, side, under):
	f = FACTS["middle"]
	number, y = STATION[side, "middle"], f["bl"]
	home = m.joint(f"flex_station_{number}", (355, side * y, 97.0), f"wing_outer_{word(side)}", "bend")
	node = m.joint(f"pylon_{number}", (355, side * y, 97.0), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	(s0, z0), (s1, z1) = f["foot"]
	line = lambda s, b=y: z0 + (np.asarray(s, float) - s0) * (z1 - z0) / (s1 - s0)
	head = lambda s, b: under(np.clip(s, 316.0, 407.0), b) + 0.35
	half = f["half"]
	slab(m, node, f"{node}.body", side, [[0, s0, s1, y, half, 0.12, 13.0, 9.0, 0.15], [0.5, s0 + (f["front"] - s0) * 0.5, s1 - (s1 - f["rear"]) * 0.5, y, half, 0.3, 12.0, 9.0, 0.25], [1, f["front"], f["rear"], y, half, 0.4, 11.0, 9.0, 0.3]], line, head, "paint", columns=12)
	# the ejector rack's bay: a six-sided bulge round it, open below
	a, b, c, d = f["bay"]["fs"]
	w = f["bay"]["half"]
	plan = lambda grow, out: np.array([(a - grow, 0.9), (b, out), (c, out), (d + grow, 0.9), (d + grow, -0.9), (c, -out), (b, -out), (a - grow, -0.9)])
	ring = lambda p, up: np.column_stack([p[:, 0], side * y + p[:, 1], line(p[:, 0]) + up])
	deep = f["bay"]["deep"]
	rows = [ring(plan(2.0, half * 0.9), f["bay"]["high"] + 3.0), ring(plan(0, w * 0.97), f["bay"]["high"]), ring(plan(0, w), 0.8), ring(plan(0, w), -0.06), ring(plan(-0.8, w - 0.55), -0.06)]
	m.loft(node, f"{node}.bay", np.array(rows), "paint", closed=True, inside=ring(plan(0, 0.1), 2.0).mean(0), smooth=False)
	well = [ring(plan(-0.8, w - 0.55), -0.06), ring(plan(-0.8, w - 0.55), deep)]
	m.loft(node, f"{node}.bay.well", np.array(well), "dark", closed=True, inside=ring(plan(0, 0.1), 1.0).mean(0), inward=True, smooth=False)
	m.cap(node, f"{node}.bay.roof", well[1], "dark", ring(plan(0, w), 20.0).mean(0))
	slope = np.arctan2(z1 - z0, s1 - s0)
	axes = np.array([[np.cos(slope), 0, np.sin(slope)], [0, 1, 0], [-np.sin(slope), 0, np.cos(slope)]])
	m.box(node, f"{node}.rack", ((a + d) / 2, side * y, float(line((a + d) / 2)) + 1.35), ((d - a) / 2 - 1.2, 1.55, 1.3), "steel", axes=axes, bevel=0.2)
	for i, s in enumerate(f["bay"]["braces"]):      # the sway braces: an arm across, a screw and a pad each side
		z = float(line(s))
		m.box(node, f"{node}.brace.{i}", (s, side * y, z + 0.75), (0.7, w - 0.7, 0.55), "steel", axes=axes, bevel=0.15)
		for k in (-1, 1):
			at = np.array([s, side * y + k * (w - 1.5), z])
			m.tube(node, f"{node}.screw.{i}.{k}", [at + [0, 0, 1.6], at + [0, -k * 0.2, -0.5]], 0.32, "steel", columns=8)
			m.tube(node, f"{node}.pad.{i}.{k}", [at + [0, -k * 0.2, -0.45], at + [0, -k * 0.3, -0.75]], 0.75, "steel", columns=10)
	for i, s in enumerate(((a + d) / 2 - 7, (a + d) / 2 + 7)):      # hooks for lugs 14 in apart
		m.box(node, f"{node}.hook.{i}", (s, side * y, float(line(s)) - 0.2), (0.75, 0.3, 0.65), "steel", axes=axes, bevel=0.15)
	for i, (s, e) in enumerate(f["slots"]):
		p = np.array([[s, -0.42], [s + 0.6, -0.75], [e - 0.6, -0.75], [e, -0.42], [e, 0.42], [e - 0.6, 0.75], [s + 0.6, 0.75], [s, 0.42]])
		m.cap(node, f"{node}.slot.{i}", ring(p, -0.03), "dark", ring(p, 5.0).mean(0))
	gusset(m, node, side, y, f["gusset"], under, (1,))
	harm(m, side, home, number, (a + d) / 2)


def seat(side):
	"""The axis of a HARM under the bomb pylon, from its nose; h up toward the pylon."""
	f, p = FACTS["harm"], FACTS["middle"]
	(s0, z0), (s1, z1) = p["foot"]
	line = lambda s: np.array([s, side * p["bl"], z0 + (s - s0) * (z1 - z0) / (s1 - s0) - f["under"]])
	return Axis(line(f["nose"]), line(400.0), flip=side)


def harm(m, side, home, number, middle):
	"""The HARM's launcher: a long box hung by two lugs, a drooping skirt along its top for the sway braces, its ends open,
	and the shoes that hold the round's hangers."""
	f, axis = FACTS["harm"], seat(side)
	node = m.joint(f"rail_{number}", (346, side * FACTS["middle"]["bl"], 78.0), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	on = lambda s, a, h: axis.at(np.asarray(s, float) - f["nose"], a, h)
	front, joint, aft = f["run"]
	w, low, high, e = f["half"], f["low"], f["high"], 0.25
	box = lambda s, grow=0.0: on(s, np.array([-w + e, w - e, w, w, w - e, -w + e, -w, -w]) - grow * np.array([-1, 1, 1, 1, 1, -1, -1, -1]), np.array([low, low, low + e, high - e, high, high, high - e, low + e]) + grow * np.array([1, 1, 1, -1, -1, -1, -1, 1]))
	for a, b, name in ((front, joint - 0.08, "body"), (joint + 0.08, aft, "tail")):
		m.loft(node, f"{node}.{name}", np.array([box(a), box(b)]), "launcher", closed=True, smooth=False)
	m.loft(node, f"{node}.joint", np.array([box(joint - 0.1, 0.12), box(joint + 0.1, 0.12)]), "dark", closed=True, smooth=False)
	for s, way, deep, name in ((front, 1, 9.0, "fore"), (aft, -1, 1.2, "aft")):     # each end an open box with its connector in it
		m.loft(node, f"{node}.{name}.rim", np.array([box(s), box(s, 0.22)]), "launcher", closed=True, facing=-axis.s * way, smooth=False)
		m.loft(node, f"{node}.{name}.well", np.array([box(s, 0.22), box(s + way * deep, 0.22)]), "dark", closed=True, inward=True, inside=on(s + way * deep / 2, 0, (low + high) / 2), smooth=False)
		m.cap(node, f"{node}.{name}.floor", box(s + way * deep, 0.22), "launcher", on(s + way * 40, 0, (low + high) / 2))
		m.tube(node, f"{node}.{name}.plug", [on(s + way * (deep + 0.1), 0.2, high - 2.6), on(s + way * (deep - 0.8), 0.2, high - 2.6), on(s + way * (deep - 0.83), 0.2, high - 2.6)], [1.15, 1.15, 0.05], "steel", columns=14)
	a, b = f["skirt"]["run"]
	wide, drop = f["skirt"]["half"], f["skirt"]["drop"]
	t = np.linspace(0, 1, 7)
	for k in (-1, 1):
		out, down = w - 0.3 + (wide - w + 0.3) * t, high - 0.02 - drop * t**2
		edge = np.concatenate([np.column_stack([out, down]), np.column_stack([out, down - 0.16])[::-1]]) * [k, 1]
		solid(m, node, f"{node}.skirt.{k}", [on(s, edge[:, 0], edge[:, 1]) for s in (a, b)], "launcher")
		c, d, flange = f["shoe"]     # a claw either side, under the forward hanger's flange
		claw = np.array([(1.6, low + 0.1), (1.6, flange - 0.3), (1.45, flange - 0.5), (0.68, flange - 0.5), (0.68, flange - 0.06), (1.2, flange - 0.06), (1.2, low + 0.1)]) * [k, 1]
		solid(m, node, f"{node}.shoe.{k}", [on(s, claw[:, 0], claw[:, 1]) for s in (c, d)], "rail")
		ring = np.linspace(0, 2 * np.pi, 7)[:-1]
		spots = [(s, low + 0.62) for s in np.arange(*f["bolts"]["run"], f["bolts"]["pitch"])] + [(s, h) for s in f["bolts"]["columns"] for h in np.linspace(low + 2.0, high - 2.4, 3)]
		for i, (s, h) in enumerate(spots):
			m.cap(node, f"{node}.bolt.{k}.{i}", on(s + 0.24 * np.cos(ring), k * (w + 0.05), h + 0.24 * np.sin(ring)), "dark", on(s, 0, h))
		for i, s in enumerate(FACTS["middle"]["bay"]["braces"]):     # the pylon's sway braces run down onto the skirt
			rest = high - drop * ((4.3 - w + 0.3) / (wide - w + 0.3)) ** 2
			m.tube(node, f"{node}.screw.{i}.{k}", [on(s, k * 4.3, f["under"] - 0.5), on(s, k * 4.3, rest + 0.2)], 0.32, "steel", columns=8)
			m.tube(node, f"{node}.pad.{i}.{k}", [on(s, k * 4.3, rest + 0.35), on(s, k * 4.3, rest - 0.1)], 0.75, "steel", columns=10)
	c, d, lip = f["track"]     # a tee the aft hanger closes round from outside
	tee = np.array([(0.72, low + 0.1), (0.72, lip), (1.6, lip), (1.6, lip - 0.3), (1.5, lip - 0.4)])
	tee = np.concatenate([tee, tee[::-1] * [-1, 1]])
	solid(m, node, f"{node}.track", [on(s, tee[:, 0], tee[:, 1]) for s in (c, d)], "rail")
	for i in (-1, 1):     # the lugs the rack's outer hooks take
		m.box(node, f"{node}.lug.{i}", on(middle + i * f["lugs"], 0, (high + f["under"]) / 2 + 0.1), (0.85, 0.32, (f["under"] - high) / 2 + 0.5), "steel", axes=[axis.s, axis.a, axis.h], bevel=0.12)


def gusset(m, node, side, y, f, under, ways):
	"""The flat arms at a pylon's head that lie against the wing, outboard, inboard or both: its plan by FS and how far out."""
	plan = np.array(f["plan"])
	for way in ways:
		rows = []
		for drop, slim in ((-0.35, 1.0), (f["thick"] * 0.7, 1.0), (f["thick"], 0.9)):
			b = y + way * (0.6 + plan[:, 1] * slim)
			rows.append(np.column_stack([plan[:, 0], side * b, [float(under(s, v)) - drop for s, v in zip(plan[:, 0], b)]]))
		solid(m, node, f"{node}.arm.{way}", rows, "paint")


def inner(m, side, under):
	f = FACTS["inner"]
	number, y = STATION[side, "inner"], f["bl"]
	home = m.joint(f"flex_station_{number}", (330, side * y, 97.0), None, "bend")
	node = m.joint(f"pylon_{number}", (330, side * y, 97.0), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	low = lambda s, b: np.interp(s, *np.array(f["foot"]).T)
	head = lambda s, b: under(np.clip(s, 280.0, 407.0), b) + 0.35
	a, b, c = f["fore"], f["head"], f["rear"]
	h = f["half"]
	slab(m, node, f"{node}.body", side, [[q, a + (b - a) * q, c, y, h, 0.5, 9.0, 5.0, 1.2] for q in (0, 0.33, 0.67, 1)], low, head, "paint", columns=10)
	gusset(m, node, side, y, f["gusset"], under, (-1, 1))
	tank(m, side, home, number)


def tank(m, side, home, number):
	f = FACTS["tank"]
	y = FACTS["inner"]["bl"]
	node = m.joint(f"tank_{number}", (290, side * y, 70.0), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	axis = Axis([f["nose"][0], side * y, f["nose"][1]], [f["tail"][0], side * y, f["tail"][1]], flip=side)
	curved = airframe.curved
	knots = np.array(f["profile"])
	fine = np.concatenate([knots[0, 0] + (30 - knots[0, 0]) * np.linspace(0, 1, 16) ** 1.7, np.linspace(30, 75, 13)[1:], [84.2, 84.6, 85.4, 85.8, 108, 135, 161.4, 161.8, 162.6, 163.0], np.linspace(166, knots[-1, 0], 13)])
	r = curved(knots)(fine)
	r = r + np.where((np.abs(fine - 85) < 0.5) | (np.abs(fine - 162.2) < 0.5), 0.16, 0)      # the two clamped rings
	t = np.linspace(0, 2 * np.pi, 49)[:-1]
	rings = np.array([axis.at(s, v * np.sin(t), v * np.cos(t)) for s, v in zip(fine, np.maximum(r, 0.02))])
	m.loft(node, f"{node}.body", rings, "tank", closed=True)
	last, end = float(r[-1]), float(fine[-1])
	lip = [axis.at(s, v * np.sin(t), v * np.cos(t)) for s, v in ((end, last), (end + 0.15, last - 0.4), (end - 0.8, last - 0.5))]
	m.loft(node, f"{node}.lip", np.array(lip[:2]), "tank", closed=True, inside=axis.at(end - 8, 0, 0), smooth=False)
	m.loft(node, f"{node}.lip.wall", np.array(lip[1:]), "tank", closed=True, inside=axis.at(end - 0.4, 0, 0), inward=True, smooth=False)
	m.cap(node, f"{node}.tail", lip[-1], "tank", axis.at(end - 20, 0, 0))
	for way in (-1, 1):
		# the clamp rail along each lower flank, and the tail's fin
		q = np.radians(f["rail"]["angle"])
		out = lambda s, v, w: axis.at(s, way * (v * np.cos(q) - w * np.sin(q)), v * np.sin(q) + w * np.cos(q))
		rad = curved(knots)
		s = np.linspace(*f["rail"]["run"], 12)
		rows = [np.array([out(v, float(rad(v)) + a, b) for a, b in ((-0.1, -0.35), (0.32, -0.3), (0.32, 0.3), (-0.1, 0.35))]) for v in s]
		solid(m, node, f"{node}.rail.{way}", rows, "tank")
		s0, s1, wide = f["fin"]
		foot = [axis.at(v, way * (float(rad(v)) - 0.4), 0) for v in (s0, s1)]
		tip_ = [axis.at(v, way * w, 0) for v, w in ((s1 - 5.0, wide), (s1, wide))]
		D.fin(m, node, f"{node}.fin.{way}", foot, tip_, axis.h, 0.5, "tank", sunk=0.1)


def line(m):
	"""The 300 gallon tank on the middle line and its pylon."""
	f = FACTS["line"]
	g, p = f["form"], f["pylon"]
	node = m.joint("pylon_5", (331.0, 0, 61.0), None, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	foot = np.array(p["foot"])
	low = lambda s, b: np.interp(s, foot[:, 0], foot[:, 1])
	high = lambda s, b: chin(s, np.maximum(np.abs(b), 0.3)) + 0.3
	for name, a, b in (("fore", foot[0, 0], p["gap"][0]), ("aft", p["gap"][1], foot[-1, 0])):
		slab(m, node, f"{node}.{name}", 1, [[q, a, b, 0, p["half"], p["half"] - 0.5, 0.6, 0.6, p["half"] - 0.5] for q in (0, 0.5, 1)], low, high, "paint", columns=12)
	slab(m, node, f"{node}.spine", 1, [[q, p["gap"][0] - 1, p["gap"][1] + 1, 0, 1.2, 1.2, 0.5, 0.5, 1.2] for q in (0, 0.5, 1)], lambda s, b: high(s, b) - 2.6, high, "paint", columns=8)
	axis = Axis([f["nose"][0], 0, f["nose"][1]], [f["tail"][0], 0, f["tail"][1]])
	long = float(np.hypot(f["tail"][0] - f["nose"][0], f["tail"][1] - f["nose"][1]))
	wide, tall = f["half"]
	def rad(s):
		s = np.asarray(s, float) / long
		return np.where(s < g["nose"], (1 - np.clip(1 - s / g["nose"], 0, 1) ** g["power"]) ** g["round"], 1 - (1 - g["end"]) * np.clip((s - g["from"]) / (1 - g["from"]), 0, 1) ** g["taper"])
	for i, s in enumerate(p["braces"]):     # the sway braces' arms, down onto the tank's shoulders
		at = s - f["nose"][0]
		k = np.radians(24.0)
		top = lambda q: axis.at(at, wide * float(rad(at)) * np.sin(q), tall * float(rad(at)) * np.cos(q))
		for way in (-1, 1):
			rest = top(way * k)
			head = np.array([s, way * (p["half"] - 0.3), float(low(s, 0)) + 1.6])
			m.tube(node, f"{node}.brace.{i}.{way}", [head, [s, way * 6.4, float(low(s, 0)) + 0.9]], 0.75, "steel", columns=8)
			m.tube(node, f"{node}.pad.{i}.{way}", [[s, way * 6.0, float(low(s, 0)) + 1.5], rest + [0, 0, -0.1]], 0.45, "steel", columns=8)
	for i in (-1, 1):     # the lugs its hooks take
		s = np.mean(p["braces"]) + 7.0 * i
		m.tube(node, f"{node}.lug.{i}", [[s, 0, float(low(s, 0)) + 0.5], axis.at(s - f["nose"][0], 0, tall * float(rad(s - f["nose"][0])) - 0.3)], 0.6, "steel", columns=8)
	node = m.joint("tank_5", (331.0, 0, 45.0), None, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	rings = [long * r for r in f["rings"]]
	knots = np.unique(np.concatenate([long * g["nose"] * np.linspace(0, 1, 18) ** 1.8, np.linspace(long * g["nose"], long, 26), *[[r - 0.8, r - 0.4, r + 0.4, r + 0.8] for r in rings]]))
	r = rad(knots)
	grow = np.where(np.min([np.abs(knots - v) for v in rings], 0) < 0.5, 0.16, 0)     # the two clamped rings
	t = np.linspace(0, 2 * np.pi, 57)[:-1]
	oval = lambda s, k, more=0.0: axis.at(s, (np.maximum(wide * k, 0.02) + more) * np.sin(t), (np.maximum(tall * k, 0.02) + more) * np.cos(t))
	m.loft(node, f"{node}.body", np.array([oval(s, k, more) for s, k, more in zip(knots, r, grow)]), "tank", closed=True)
	last = float(r[-1])
	lip = [oval(long, last), oval(long + 0.15, last, -0.4), oval(long - 0.8, last, -0.5)]
	m.loft(node, f"{node}.lip", np.array(lip[:2]), "tank", closed=True, inside=axis.at(long - 8, 0, 0), smooth=False)
	m.loft(node, f"{node}.lip.wall", np.array(lip[1:]), "tank", closed=True, inside=axis.at(long - 0.4, 0, 0), inward=True, smooth=False)
	m.cap(node, f"{node}.tail", lip[-1], "tank", axis.at(long - 20, 0, 0))


def chin(s, b):
	"""The WL of the intake's outside under a buttline: the first crossing up from the keel."""
	out = []
	for x, y in zip(*np.broadcast_arrays(np.asarray(s, float), np.asarray(b, float))):
		line = np.asarray(BODY.half(float(x)), float)
		k = int(np.argmax(line[:, 0] >= y)) or int(np.argmax(line[:, 0]))
		out.append(np.interp(y, line[k - 1 : k + 1, 0], line[k - 1 : k + 1, 1]))
	return np.array(out)


def upright(m, node, f, side):
	"""A pod's fairing: a plate from its foot on the pod to just inside the intake's skin."""
	foot, head = np.array(f["foot"], float), f["head"]
	y = f["bl"]
	low = lambda s, b: np.interp(s, foot[:, 0], foot[:, 1])
	high = lambda s, b: chin(np.maximum(s, 172.0), b) + 0.3
	rows = [[q, foot[0, 0] + (head[0] - foot[0, 0]) * q, foot[-1, 0] + (head[1] - foot[-1, 0]) * q, y, f["half"], 0.4, 6.0, 9.0, 0.3] for q in (0, 0.33, 0.67, 1)]
	slab(m, node, f"{node}.fairing", side, rows, low, high, "pod", columns=10)


PANE = (0.3, 4.8)     # from the wedge's edge out to either side, where the Sniper's two windows begin and end


def sniper(m):
	"""The targeting pod on its fairing, starboard side of the intake."""
	f = FACTS["sniper"]
	node = m.joint("pod_5r", (200, f["nose"][1], 60), None, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	axis = Axis(f["nose"], f["tail"])
	r, wedge = f["radius"], f["wedge"]
	t = np.linspace(0, 2 * np.pi, 41)[:-1] + np.pi / 40
	a, h = r * np.sin(t), r * np.cos(t)
	flat = np.clip(a, -f["cheek"], f["cheek"])      # the head's flattened cheeks
	head = wedge * np.abs(h) / r
	m.loft(node, f"{node}.head", np.array([axis.at(head, flat, h), axis.at(np.maximum(head, 26.0), flat, h)]), "pod", closed=True, smooth=False)
	rows, wears = [], []
	for s, k in ((26.0, 1.0), (26.05, 0.955), (26.5, 0.955), (26.55, 1.0), (71.8, 1.0), (72.0, 0.86), (72.4, 0.86), (72.6, 0.93), (90, 0.88), (96.5, 0.8), (98.2, 0.7)):
		rows.append(axis.at(s, (a if s > 26 else flat) * k, h * k))
	m.loft(node, f"{node}.body", np.array(rows), "pod", closed=True)
	m.cap(node, f"{node}.tail", rows[-1], "dark", axis.at(80, 0, 0))
	# the wedge's two faces: the frame, then the window laid just over it
	for k in (-1, 1):
		x = np.sort(np.concatenate([np.unique(np.round(np.abs(h[h * k > 0]), 6)), [0, 0.35, 4.9]]))
		wide = np.minimum(np.sqrt(np.maximum(r * r - x * x, 0)), f["cheek"])
		glass = np.minimum(f["window"], wide)
		m.loft(node, f"{node}.face.{k}", np.array([axis.at(wedge * x / r, w, k * x) for w in (-wide, -glass, glass, wide)]), lambda i, j: "window" if i == 1 and PANE[0] < x[j] < PANE[1] else "pod", inside=axis.at(30, 0, 0), smooth=False)
	m.box(node, f"{node}.tracker", axis.at(f["tracker"], 0, -r - 0.35), (2.4, 1.7, 1.1), "pod", axes=[axis.s, axis.a, axis.h], bevel=0.35)
	upright(m, node, f["fairing"], 1)


def fit(m, under):
	"""Everything, on the wing's underside: under(FS, BL) -> WL, starboard."""
	for side, _ in SIDES:
		tip(m, side)
		outer(m, side, under)
		middle(m, side, under)
		inner(m, side, under)
	line(m)
	sniper(m)
