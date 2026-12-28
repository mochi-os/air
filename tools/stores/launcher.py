# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's twin Sidewinder launcher: two LAU-105s laid on their sides on one flat adapter, their rails facing out. Sizes from
# facts.json. numpy only.
import numpy as np

import forms
from forms import FACTS, INCH, ROOM, kit, value

KINDS = list(FACTS["launcher"])
LAYOUT = FACTS["layout"]["launcher"]
P, U = LAYOUT["plan"], LAYOUT["upright"]
PITCH = np.radians(LAYOUT["hang"]["pitch"])      # the launchers ride nose up from the pylon's foot
SIDES = {"left": -1, "right": 1}


def hung(v, way=False, back=False):
	# From the launchers' own frame to the pylon's foot, or back: turned about the middle between the lugs
	v = np.asarray(v, float) - ([0, 0, 0] if way else [P["middle"], 0, 0])
	x, z, turn = v[..., 0], v[..., 2], -PITCH if back else PITCH
	out = np.stack([x * np.cos(turn) + z * np.sin(turn), v[..., 1], z * np.cos(turn) - x * np.sin(turn)], -1)
	return out + ([0, 0, 0] if way else [P["middle"], 0, 0])


def carrier(s):
	# The pylon's foot over a station, in the launchers' frame
	return (float(s) - P["middle"]) * np.tan(PITCH)


def crown(s):
	# The adapter's roof: level with the launchers, but nowhere through the pylon
	return min(U["roof"], carrier(s) - 0.03)


def build(kind):
	m = forms.Store([(0, 1), (91, 1)])
	m.part("body")
	adapter(m)
	for word, side in SIDES.items():
		launcher(m, word, side)
	for part in m.parts.values():
		part.vertices = [tuple(v) for v in hung(part.vertices)]
	return m


def level(z, s=0.0, out=0.0, way=1):
	# A level face at a height, looking up or down, its right running aft
	face = kit.Face((s, out, z), (1, 0, 0), (0, 1, 0))
	return face if face.normal[2] * way > 0 else kit.Face((s, out, z), (1, 0, 0), (0, -1, 0))


def upright(s, out, z, side):
	# An upright face looking out to one side, its up up
	face = kit.Face((s, out, z), (1, 0, 0), (0, 0, 1))
	return face if face.normal[1] * side > 0 else kit.Face((s, out, z), (-1, 0, 0), (0, 0, 1))


def adapter(m):
	a = P["adapter"]
	half, first, last = a["half"], a["from"], a["to"]
	low, high = a["bevel"]
	foot, side, flat, lip, tail = U["foot"], U["side"], U["crown"], U["lip"], U["tail"]

	def section(s, bottom, less=0.0):
		# Flat below, a roof that falls from under the pylon to its sides
		top, edge = crown(s) - less, side - less
		return [(s, y, z) for y, z in ((-half, bottom), (half, bottom), (half, edge), (flat, top), (-flat, top), (-half, edge))]
	rings = [
		section(first, lip + 0.22, 0.3), section(first + 0.08, lip + 0.08, 0.12), section(first + 0.3, lip - 0.08), section(low, foot),
		*(section(s, foot) for s in np.linspace(low, 40, 4)[1:]), section(high, foot), section(last - 0.25, tail - 0.06), section(last, tail + 0.12, 0.2),
	]
	m.loft("body", "adapter", np.array(rings), "pale", closed=True, along=6, round_=6, smooth=False)
	for word, ring in (("fore", rings[0]), ("aft", rings[-1])):
		m.flatted("body", f"adapter.{word}", ring, "pale", (P["middle"], 0, foot / 2))
	for i, (s, out) in enumerate(P["knobs"]):
		for word, way in SIDES.items():
			m.turned("body", f"adapter.knob.{i}.{word}", level(foot, s, way * out, -1), 0, 0, [(0.62, -0.05), (0.62, 0.12), (0.5, 0.22), (0.3, 0.24), (0.3, 0.34), (0.22, 0.38)], "steel", 20, smooth=False)
	# the bolts that hold the launchers to it, in slots along both edges
	for i, s in enumerate(P["slots"]):
		for word, way in SIDES.items():
			f = level(foot, s, way * (half - 0.45), -1)
			m.flat("body", f"adapter.slot.{i}.{word}", f, kit.rectangle(4.0, 0.8, 0.3), 0.012, "dark")
			for k in (-1.2, 1.2):
				m.bolt("body", f"adapter.slot.{i}.{word}.bolt.{k}", f.moved(k, 0), 0.24, 0.12, "steel")
	# screws across the plates under its two ends, square to the slope each lies on
	slopes = (((first + 0.3, lip - 0.08), (low, foot), (31.2, 33.2)), ((high, foot), (last - 0.25, tail - 0.06), (78.0, 80.8)))
	for i, ((s0, z0), (s1, z1), rows) in enumerate(slopes):
		along = np.array([s1 - s0, 0, z1 - z0]) / np.hypot(s1 - s0, z1 - z0)
		for j, s in enumerate(rows):
			for y in (-5.6, -2.8, 0, 2.8, 5.6):
				f = kit.Face((s, y, z0 + (z1 - z0) * (s - s0) / (s1 - s0)), along, (0, 1, 0))
				f = f if f.normal[2] < 0 else kit.Face(f.middle, along, (0, -1, 0))
				m.turned("body", f"adapter.screw.{i}.{j}.{y}", f, 0, 0, [(0.17, -0.06), (0.17, 0.03), (0.12, 0.05)], "steel", 10, smooth=False)
	# its two lugs, square to the pylon's foot
	for k in (-7, 7):
		s = P["middle"] + k
		way = np.array([1, 0, np.tan(PITCH)]) * np.cos(PITCH)
		f, deep = kit.Face((s, 0, carrier(s)), way, (0, 1, 0)), carrier(s) - crown(s)
		m.solid("body", f"lug.{k}", f, kit.rectangle(1.1, 1.8, 0.3), -0.1, 0.72, "steel", bevel=0.18)
		m.turned("body", f"lug.boss.{k}", f, 0, 0, [(1.7, -deep - 0.12), (1.5, -0.12), (1.4, -0.02)], "pale", 28, smooth=False)


def launcher(m, word, side):
	low, high = U["launcher"][1], U["launcher"][0]
	middle, half = (low + high) / 2, (high - low) / 2
	deep = value(FACTS["launcher"]["lau105"]["deep"])
	inner = P["adapter"]["half"]
	outer = inner + deep
	at = lambda s, out, z: np.array([s, side * out, z], float)
	name = f"launcher.{word}"
	nose(m, name, side, middle, half)
	# its body: a box, its rail along its outer side
	first, end = P["rail"], P["end"]
	seat = outer - P["band"]
	step, back = P["step"]
	(e0, o0), (e1, o1) = P["corner"]
	plan = [(first, inner), (step - 0.6, inner), (step, back), (e1, o1), (e0, o0), (e0, seat), (first, seat)]
	c = 0.12
	rows = []
	for z, by in ((-half, c), (-half + c, 0), (half - c, 0), (half, c)):
		q = kit.inset(np.array(plan, float), by)
		q[0, 0] = q[-1, 0] = first
		rows.append([at(s, o, middle + z) for s, o in q])
	m.loft("body", name, np.array(rows), "pale", closed=True, along=3, round_=7, smooth=False)
	for k, way in ((0, "under"), (-1, "over")):
		m.flatted("body", f"{name}.{way}", rows[k], "pale", at(50, inner + 2, middle))
	rail(m, f"{name}.rail", side, middle, seat, outer)
	# rivets along both edges, the plate over its wiring and the filler's cap
	for way, z in ((1, high), (-1, low)):
		for i, s in enumerate(np.arange(first + 2.2, end - 2, 2.9)):
			for k, o in enumerate((inner + 0.45, seat - 0.4)):
				if s > step - 1 and k == 0:
					continue
				m.turned("body", f"{name}.rivet.{way}.{i}.{k}", level(z, s, side * o, way), 0, 0, [(0.13, -0.05), (0.13, 0.015), (0.08, 0.045)], "pale", 8)
		m.solid("body", f"{name}.plate.{way}", level(z, 47.5, side * (inner + 1.7), way), kit.rectangle(4.6, 1.5, 0.2), -0.02, 0.05, "pale", bevel=0.02)
	m.turned("body", f"{name}.filler", level(low, 24.0, side * (inner + 1.6), -1), 0, 0, [(0.55, -0.02), (0.55, 0.05), (0.45, 0.07)], "steel", 20, smooth=False)


def nose(m, name, side, middle, half):
	# Its forward fairing: in plan off the photo, a little thinner at its blunt tip; on it what holds and wires the round
	q = np.array(P["nose"], float)
	tip, rail = q[0], q[:5]
	inside = np.concatenate([q[:1], q[5:][::-1]])      # the tip back along its inner side
	outer, inner = (lambda s: np.interp(s, rail[:, 0], rail[:, 1])), (lambda s: np.interp(s, inside[:, 0], inside[:, 1]))
	thin = np.array(U["thin"], float)
	deep = lambda s: float(np.interp(s, thin[:, 0], thin[:, 1])) / 2
	rings = []
	for s in (0.0, 0.08, 0.25, 0.5, 1.0, 1.6, 2.4, 3.4, 4.6, 6.0, 7.6, 9.3, 10.6, 12.0, P["rail"]):
		x = max(s, 0.12)
		a, b = float(inner(x)), float(outer(x))
		t = deep(s) * (1 - 0.25 * np.clip(1 - s / 0.25, 0, 1) ** 2)
		r = min(0.14 + 0.35 * np.clip(1 - s / 6, 0, 1), t * 0.9, (b - a) * 0.42)
		rings.append([(s, side * o, h) for o, h in kit.rectangle(b - a, 2 * t, r, 4) + [(a + b) / 2, middle]])
	within = np.mean(rings[6], 0)
	m.loft("body", f"{name}.nose", np.array(rings), "pale", closed=True, along=1, round_=4)
	m.cap("body", f"{name}.nose.tip", rings[0], "pale", within)
	m.cap("body", f"{name}.nose.aft", rings[-1], "pale", within)
	low, high = middle - half, middle + half
	# the safety pin's well under a red cover, and the bolts that hold the fairing on, on both of its broad sides
	for word, z, way in (("under", low, -1), ("over", high, 1)):
		s, o = P["pin"]
		m.turned("body", f"{name}.pin.{word}", level(z, s, side * o, way), 0, 0, [(0.95, -0.05), (0.95, 0.03), (0.88, 0.05)], "flag" if way < 0 else "steel", 28, smooth=False)
		for i, o_ in enumerate((7.4, 9.2, 10.9)):
			m.turned("body", f"{name}.screw.{word}.{i}", level(z, 12.9, side * o_, way), 0, 0, [(0.2, -0.05), (0.2, 0.03), (0.15, 0.05)], "steel", 12, smooth=False)
	fittings(m, name, side, middle)


def fittings(m, name, side, middle):
	# On the rail's side of the nose: the block the round's cable comes to, a loop hanging under it and a catch standing over it
	s, wide, tall = U["loop"]
	o = float(np.interp(s, [v[0] for v in P["nose"][:5]], [v[1] for v in P["nose"][:5]]))
	low, high = middle - 1.35, middle + 1.35
	at = lambda out, z, k=0.0: (s + k, side * (o + out), z)
	m.box("body", f"{name}.block", at(-0.05, middle), (1.05, 0.3, 1.2), "steel", bevel=0.1)
	for i, (k, r, finish) in enumerate(((-0.45, 0.36, "rail"), (0.5, 0.22, "brass"))):
		m.turned("body", f"{name}.block.pin.{i}", upright(s + k, side * (o + 0.25), middle, side), 0, 0, [(r, -0.05), (r, 0.1), (r * 0.75, 0.13)], finish, 16, smooth=False)
	# the loop: a rounded eye on a stem
	eye = kit.Face(at(0.1, middle - 0.95 - tall / 2), (1, 0, 0), (0, 0, 1))
	m.frame("body", f"{name}.loop", eye, kit.rectangle(wide, tall * 0.94, 0.42), kit.rectangle(wide * 0.5, tall * 0.44, 0.22), 0.0, 0.2, "rail", bevel=0.05)
	m.frame("body", f"{name}.loop.back", kit.Face(eye.middle, (-1, 0, 0), (0, 0, 1)), kit.rectangle(wide, tall * 0.94, 0.42), kit.rectangle(wide * 0.5, tall * 0.44, 0.22), 0.0, 0.2, "rail", bevel=0.05)
	# the catch: two jaws and their pin
	for k in (-0.5, 0.5):
		m.box("body", f"{name}.catch.{k}", at(0.1, high + 0.35, k), (0.22, 0.34, 0.6), "steel", bevel=0.1)
	m.tube("body", f"{name}.catch.pin", [at(0.1, high + 0.62, -0.85), at(0.1, high + 0.62, 0.85)], 0.16, "steel", 12)


def rail(m, name, side, middle, seat, outer):
	# The channel the round's hangers run in: a web and two lips, the lips notched where a hanger goes in
	c = U["channel"]
	first, end = P["rail"], P["end"]
	tall = (U["launcher"][0] - U["launcher"][1]) / 2 - 0.06
	mouth, wide, lip, floor = c["mouth"] / 2, c["wide"] / 2, c["lip"], outer - c["deep"]
	whole = lambda s, open_: [(s, side * o, middle + z) for o, z in (
		(seat - 0.05, -tall), (outer - 0.1, -tall), (outer, -tall + 0.1), (outer, -open_), (outer - lip, -open_), (outer - lip, -wide), (floor, -wide),
		(floor, wide), (outer - lip, wide), (outer - lip, open_), (outer, open_), (outer, tall - 0.1), (outer - 0.1, tall), (seat - 0.05, tall))]
	edges, half = [first], c["notch"] / 2
	for at in c["notches"]:
		edges += [at - half, at + half]
	edges.append(end)
	for i, (a, b) in enumerate(zip(edges[:-1], edges[1:])):
		open_ = wide if i % 2 else mouth
		rings = np.array([whole(a, open_), whole(b, open_)])
		m.loft("body", f"{name}.{i}", rings, "rail", closed=True, round_=14, smooth=False)
		if a == first:
			m.flatted("body", f"{name}.{i}.fore", rings[0], "rail", rings[1].mean(0))
		if b == end:
			m.flatted("body", f"{name}.{i}.aft", rings[1], "rail", rings[0].mean(0))
		if i % 2:      # the lips' ends, looking into the notch from either side
			for word, s, other in (("fore", a, a - 1), ("aft", b, b + 1)):
				for k in (-1, 1):
					lips = [(s, side * o, middle + k * z) for o, z in ((outer, mouth), (outer, wide), (outer - lip, wide), (outer - lip, mouth))]
					m.flatted("body", f"{name}.{i}.lip.{word}.{k}", lips, "rail", (other, *lips[0][1:]))
	# the detent's shoe behind the forward notch, and the stop at the after end
	m.box("body", f"{name}.shoe", (c["notches"][1] + 3.2, side * (floor + 0.2), middle), (0.9, 0.2, 0.55), "steel", bevel=0.08)


# --- what the game reads ---------------------------------------------------------------
ABOUT = "midway between its lugs, where the pylon's foot meets the adapter; stations are inches aft of the launchers' tips"
MOUNT = 63.9      # inches aft of an AIM-9M's nose: its points file's mount (../missiles), its own surface where it lies on a rail


def gravity(kind):
	return P["middle"]


def points(kind, place, turned):
	facts, seats = FACTS["launcher"][kind], {}
	outer = P["adapter"]["half"] + value(facts["deep"])
	z = sum(U["launcher"]) / 2
	own, way = (lambda *v: place(hung(np.array(v, float)))), (lambda *v: turned(hung(np.array(v, float), True)))
	for word, side in SIDES.items():
		seats[word] = {"top": own(P["round"] + MOUNT, side * (outer + P["gap"]), z), "forward": way(-1, 0, 0), "up": way(0, -side, 0)}
	return {
		"length": round(value(facts["length"]) * INCH, 5), "width": round(2 * outer * INCH, 5),
		"nose": own(0, 0, z), "tail": own(P["end"], 0, z), "gravity": [0.0, 0.0, 0.0], "mount": place((P["middle"], 0, -ROOM)),
		"lugs": [place((P["middle"] + k, 0, -ROOM)) for k in (-7, 7)], "seats": seats,
	}
