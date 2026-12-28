# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C's 600 gallon drop tank: a long body of revolution with four swept fins on its tail, hung a little nose up from the
# pylon's foot. Sizes from facts.json. numpy only.
import numpy as np

import forms
from forms import FACTS, FINS, INCH, ROOM, kit, value

KINDS = ["tank600"]
P = FACTS["layout"]["tank"]
LENGTH = value(FACTS["tank"]["tank600"]["length"])
R = value(FACTS["tank"]["tank600"]["diameter"]) / 2
LUGS = value(FACTS["tank"]["tank600"]["lugs"])
MIDDLE = P["hang"]["middle"]
TURN = np.radians(P["hang"]["turn"])


def profile():
	# Its skin as [(station, radius)]: a monotone cubic through the fitted sections, rounded in to a point at each end
	knots = np.asarray(P["body"]["profile"], float)
	x, y = knots.T
	step, rise = np.diff(x), np.diff(y) / np.diff(x)
	slope = np.concatenate([[rise[0]], np.where(rise[:-1] * rise[1:] > 0, 2 * rise[:-1] * rise[1:] / np.where(rise[:-1] + rise[1:] == 0, 1, rise[:-1] + rise[1:]), 0), [rise[-1]]])
	out = []
	for i, h in enumerate(step):
		pieces = max(2, int(np.ceil(h / 2.6)))
		for t in np.linspace(0, 1, pieces, endpoint=False):
			out.append((x[i] + t * h, (2 * t**3 - 3 * t**2 + 1) * y[i] + (t**3 - 2 * t**2 + t) * h * slope[i] + (3 * t**2 - 2 * t**3) * y[i + 1] + (t**3 - t**2) * h * slope[i + 1]))
	end, last = x[-1], y[-1]
	turn = np.linspace(0, np.pi / 2, 7)
	return out + [(end + (LENGTH - end) * np.sin(a), last * np.cos(a)) for a in turn]


SKIN = profile()
CROWN = float(np.interp(MIDDLE, *np.array(SKIN).T))
MOUNT = CROWN + P["hang"]["gap"] - ROOM      # over the axis midway between the lugs, as far under the pylon's foot as any store's


def hung(v, way=False, back=False):
	# From the tank's own frame to the pylon's foot, or back: turned about where it hangs from
	middle = [0, 0, 0] if way else [MIDDLE, 0, MOUNT]
	v = np.asarray(v, float) - middle
	x, z, turn = v[..., 0], v[..., 2], -TURN if back else TURN
	return np.stack([x * np.cos(turn) + z * np.sin(turn), v[..., 1], z * np.cos(turn) - x * np.sin(turn)], -1) + middle


def foot(offset):
	# The place level with the mount as it hangs, so far aft of midway between the lugs, in the tank's frame: (station, height)
	at = hung([MIDDLE + offset, 0, MOUNT], back=True)
	return float(at[0]), float(at[2])


def build(kind):
	m = forms.Store([(0.0, 0.0), *SKIN])
	m.part("body")
	joints = P["body"]["joints"]
	cuts = [SKIN[0][0], *joints, LENGTH]
	names = ("nose", "fore", "middle", "aft", "tail")
	for name, a, b in zip(names, cuts, cuts[1:]):
		run = [(a, float(m.radius(a)))] + [q for q in SKIN if a + 0.4 < q[0] < b - (0.4 if b < LENGTH else 0)] + ([(b, float(m.radius(b)))] if b < LENGTH else [(LENGTH, 0.0)])
		m.revolved("body", name, run, "rack", ends=(False, False), along=2, round_=2, columns=72)
	tip(m)
	for word in FINS:
		fin(m, word)
	cap(m)
	coupling(m)
	for i in (0, 1):
		station, top = foot((i - 0.5) * LUGS)
		base = float(m.radius(station))
		m.tall("body", f"lug.{i}", station, base, {**P["lug"], "high": top + value(FACTS["lug"]["height"]) - base})
	for part in m.parts.values():
		part.vertices = [tuple(v) for v in hung(part.vertices)]
	return m


def tip(m):
	# The small steel point let into its nose
	(shoulder, girth), first = P["body"]["tip"], SKIN[0]
	m.revolved("body", "tip", [(0.0, 0.0), (0.05, girth * 0.42), (0.22, girth * 0.8), (0.5, girth), (shoulder, girth)], "bright", columns=36, ends=(False, False))
	m.disc("body", "tip.seat", shoulder, first[1], girth - 0.02, "rack", aft=False, columns=72)


def wound(outline):
	# An outline turned to run anticlockwise, as a plate's bevel takes it
	q = np.asarray(outline, float)
	return q if (q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]).sum() > 0 else q[::-1]


def fin(m, word):
	# One swept fin on the tail cone, its root sunk in the skin, and the housing on each side of it
	side, up = FINS[word]
	out = np.array([0, side, up]) * 0.5 ** 0.5
	face = kit.Face((0, 0, 0), (1, 0, 0), out)
	q = P["fin"]
	first, last = q["root"]
	under = [(s, max(float(m.radius(s)) - 0.5, 0.45)) for s in np.linspace(last - 0.6, first + 2.0, 9)]
	outline = np.array([(first, float(m.radius(first)) - 0.45), *q["tip"], (last, float(m.radius(last)) - 0.35), *under])
	half = q["thick"] / 2
	m.plate("body", f"fin.{word}", face, wound(outline), -half, half, "rack", bevel=q["edge"])
	b = P["boss"]
	a, c, cut = b["from"], b["to"], b["chamfer"]
	low = lambda s: float(m.radius(s)) - 0.35
	shape = np.array([(a, low(a)), (a, b["top"] - cut), (a + cut, b["top"]), (c - cut, b["top"]), (c, b["top"] - cut), (c, low(c))])
	for k, way in enumerate((1, -1)):
		seat = face if way > 0 else kit.Face((0, 0, 0), (-1, 0, 0), out)
		m.plate("body", f"boss.{word}.{k}", seat, wound(shape * [way, 1]), half - 0.1, half + b["proud"], "rack", bevel=0.12)
		m.bolt("body", f"boss.{word}.{k}.bolt", seat.moved(way * (a + c) / 2, b["top"] - 1.5, half + b["proud"]), 0.36, 0.16, "steel", washer=0.55)


def cap(m):
	# The filler on its port shoulder: a flat ring, its lid and the handle folded in it
	q = P["cap"]
	face = m.seat(*q["at"])
	sink = q["ring"] ** 2 / (2 * float(m.radius(q["at"][0]))) + 0.06      # the skin falls away under the ring's sides
	high = q["high"]
	lid = q["lid"]
	line = [(q["ring"], -sink), (q["ring"], high - 0.06), (q["ring"] - 0.08, high), (lid + 0.12, high), (lid + 0.12, high - 0.1), (lid, high - 0.1), (lid, high + 0.1), (lid - 0.1, high + 0.18)]
	m.turned("body", "cap.lid", face, 0, 0, line, "rack", 48, smooth=False)
	m.solid("body", "cap.handle", face, kit.rectangle(3.6, 0.75, 0.3), high + 0.1, high + 0.42, "bright", bevel=0.1)


def coupling(m):
	# The joint its fuel runs up through, two bright flanges between the skin and the pylon's foot
	q = P["coupling"]
	station, top = foot(q["at"])
	base = float(m.radius(station))
	face = kit.Face((station, 0, base), (1, 0, 0), (0, 1, 0))
	high, disc, stem = top - base - 0.06, q["disc"], q["stem"]
	m.turned("body", "coupling", face, 0, 0, [(q["flange"], -0.35), (q["flange"], 0.14), (q["flange"] - 0.08, 0.2), (stem, 0.2), (stem, high - 0.85)], "rack", 32, smooth=False)
	line = [(stem, high - 0.95), (disc - 0.1, high - 0.95), (disc, high - 0.88), (disc, high - 0.62), (disc - 0.14, high - 0.56), (disc - 0.14, high - 0.42), (disc, high - 0.36), (disc, high - 0.08), (disc - 0.08, high)]
	m.turned("body", "coupling.flange", face, 0, 0, line, "bright", 32, smooth=False)


# --- what the game reads ---------------------------------------------------------------
ABOUT = "on its axis midway between its lugs, near enough its centre of gravity full or empty; stations are inches aft of its nose's tip"


def gravity(kind):
	return MIDDLE


def points(kind, place, turned):
	own = lambda *v: place(hung(np.array(v, float)))
	return {
		"length": round(LENGTH * INCH, 5), "diameter": round(2 * R * INCH, 5), "nose": own(0, 0, 0), "tail": own(LENGTH, 0, 0),
		"gravity": [0.0, 0.0, 0.0], "mount": place((MIDDLE, 0, MOUNT)), "lugs": [place((MIDDLE + k * LUGS / 2, 0, MOUNT)) for k in (-1, 1)],
	}
