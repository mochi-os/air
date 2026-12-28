# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How the A-10's main legs hang and swing, for the pods whose skin gives them their doors (pods.py) and the legs themselves
# (gear.py): the strut's line, its pivot and swing, the plate hinged on the axle's foot that tilts as the oleo closes, and the
# rear door that two rods pull open as the leg comes down. In exterior.py's order: FS, BL, WL. The numbers are facts.json's `gear`.
import numpy as np

import airframe
import rig

FACTS = airframe.FACTS["gear"]
METRE = 0.0254
SIDES = ((1, "right"), (-1, "left"))
BEAM = np.array([0.0, 1.0, 0.0])
unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)


def turned(p, about, angle, axis=BEAM):
	return np.asarray(about, float) + (np.asarray(p, float) - about) @ rig.turning(axis, angle).T


def angle(a, b, axis):
	"""The turn about an axis that carries direction a onto b."""
	axis = unit(axis)
	a, b = (v - axis * (v @ axis) for v in (np.asarray(a, float), np.asarray(b, float)))
	return float(np.arctan2(np.cross(a, b) @ axis, a @ b))


def swing(pivot, hanging, up):
	"""How far a leg turns from hanging to stowed, positive forward and up."""
	return angle(np.asarray(hanging, float) - pivot, np.asarray(up, float) - pivot, BEAM) % (2 * np.pi)


def drawn(outline, by):
	"""A closed outline of the plan drawn in by a distance."""
	p = np.asarray(outline, float)
	way = lambda v: v / np.linalg.norm(v, axis=1, keepdims=True)
	a, b = way(p - np.roll(p, 1, 0)), way(np.roll(p, -1, 0) - p)
	turn = np.sign(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))
	n = np.stack([-a[:, 1] - b[:, 1], a[:, 0] + b[:, 0]], -1) * turn
	n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
	return p + n * by / np.maximum(np.abs(np.sum(n * np.stack([-a[:, 1], a[:, 0]], -1), 1, keepdims=True)), 0.5)


def rounded(corners, radius, count=5):
	"""An outline with its corners rounded off."""
	p, out = np.asarray(corners, float), []
	for a, b, c in zip(np.roll(p, 1, 0), p, np.roll(p, -1, 0)):
		u, v = a - b, c - b
		r = min(radius, 0.45 * np.linalg.norm(u), 0.45 * np.linalg.norm(v))
		one, two = b + unit(u) * r, b + unit(v) * r
		t = np.linspace(0, 1, count)[:, None]
		out.append(one * (1 - t) ** 2 + 2 * b * t * (1 - t) + two * t ** 2)
	return np.vstack(out)


def met(a, b, long, short, near):
	"""Where a point `long` from a and `short` from b lies, beamwise aside, of the two places the one nearer to `near`."""
	a, b, near = (np.asarray(v, float)[[0, 2]] for v in (a, b, near))
	d = np.linalg.norm(b - a)
	way = (b - a) / d
	along = (d * d + long * long - short * short) / (2 * d)
	rise = long * long - along * along
	if rise < 0:
		raise ValueError("the linkage does not reach")
	across = np.array([-way[1], way[0]]) * np.sqrt(rise)
	return min((a + way * along + k * across for k in (1, -1)), key=lambda p: np.linalg.norm(p - near))


def led(pivot, turn, a, hinge, b, opens, count=25):
	"""A door a rod from a leg draws open as the leg comes down: `a` on the leg and `b` on the door, as both stand down. The
	drive's values, the leg's turn from stowed at each, and the door's from shut, by the rod keeping its length."""
	a, b, hinge = (np.asarray(v, float) for v in (a, b, hinge))
	shut = turned(b, hinge, opens)
	long, reach = np.linalg.norm((turned(a, pivot, turn) - shut)[[0, 2]]), np.linalg.norm((shut - hinge)[[0, 2]])
	keys, out, last = rig.eased(-turn, count), [], shut
	for _, v in keys:
		p = met(hinge, turned(a, pivot, turn + v), reach, long, last)
		last = np.array([p[0], b[1], p[1]])
		out.append(angle(shut - hinge, last - hinge, BEAM))
	return [k for k, _ in keys], [v for _, v in keys], np.unwrap(out)


class Main:
	f = FACTS["main"]
	drop, stroke = f["drop"], f["stroke"]
	up = unit([-f["lean"], 0, 1.0])

	def __init__(self, side):
		k = np.array([1, side, 1.0])
		self.side, self.k = side, k
		self.hub, self.pivot = (np.array(self.f[n], float) * k for n in ("hub", "pivot"))
		self.foot = np.array([self.hub[0], self.pivot[1], self.hub[2]])       # the strut's line at the axle's height
		self.turn = swing(self.pivot, self.hub - self.up * self.drop, np.array(self.f["stowed"], float) * k)
		p = self.f["plate"]
		self.hinge, self.lug, self.boss = (np.array(p[n], float) * k for n in ("hinge", "lug", "boss"))      # as they hang

	def at(self, w, s=0.0, b=0.0):
		"""On the strut's middle at a waterline as it stands, then aft and outboard."""
		return self.foot + self.up * ((w - self.foot[2]) / self.up[2]) + [s, b * self.side, 0]

	def lowered(self, p):
		"""Places on the stowed leg, its oleo out, as they hang."""
		return turned(p, self.pivot, -self.turn)

	def tilts(self, step=0.5):
		"""How the plate over the axle tilts, by the oleo's travel from hanging: its lug keeps its distance from the collar's boss."""
		long, short = np.linalg.norm(self.lug - self.hinge), np.linalg.norm(self.lug - self.boss)
		travel, out, last = np.linspace(0, self.stroke, int(round(self.stroke / step)) + 1), [], self.lug
		for u in travel:
			h = self.hinge + self.up * u
			p = met(h, self.boss, long, short, last)
			last = np.array([p[0], self.lug[1], p[1]])
			out.append(angle(self.lug - self.hinge, last - h, BEAM))
		return travel, np.unwrap(out)

	def tilted(self, p, u):
		"""Places on the plate as they hang, moved to where the oleo has closed by u."""
		travel, turn = self.tilts()
		return turned(p, self.hinge, float(np.interp(u, travel, turn))) + self.up * u

	def door(self):
		"""The rear door's turn from shut as the leg comes down: (the drive, the leg's turn from stowed, the door's), and the rods."""
		d = self.f["door"]
		hinge = np.array(d["hinge"], float) * self.k
		rods = []
		for r in d["rods"]:
			a, b = (np.array([v[0], r["across"], v[1]], float) * self.k for v in (r["leg"], r["door"]))
			rods.append((a, b))
		a, b = rods[0]
		hinge[1] = b[1]
		keys, swings, turned_by = led(self.pivot, self.turn, a, hinge, b, np.radians(d["opens"]))
		return hinge, keys, swings, turned_by, rods
