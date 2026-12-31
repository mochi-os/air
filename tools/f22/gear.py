# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The undercarriage: legs, wheels, wells and doors, in exterior.py's frame (inches: aft, starboard, up). Legs are drawn down
# and off the ground, their doors closed in the skin. Places are read from the photos (references/research/gear.md); what no
# photo shows (the pivots, the stowed wheels, the jacks) is guessed from the room there is.
import numpy as np

import exterior as X
import limbs as L
import rig

SIDES = X.SIDES
INCH = 39.3701                    # a metre of strut travel, in inches
# parked: how far each wheel has risen from where it hangs
SINK = {"nose": 7.0, "main": 6.0}
NOSE = {"pivot": (245.0, 0.0, -17.0), "axle": (223.5, 0.0, -58.3), "top": (227.9, 0.0, -35.0), "stowed": -12.0, "radius": 11.75, "loaded": 9.7, "width": 7.5, "rim": 6.2}
MAIN = {"pivot": (461.2, 34.45, -18.9), "wheel": (461.2, 64.2, -50.2), "top": (461.2, 50.0, -25.0), "low": (461.2, 53.5, -45.0), "radius": 18.5, "loaded": 16.4, "width": 11.5, "rim": 10.5}
# outlines on the skin: station and distance round the section from the centreline (chart.py)
NOSE_DOOR = ((178.0, 0.0), (186.2, 11.1), (243.5, 11.4), (240.0, 0.0))
LEG_DOOR = ((441.6, 42.8), (465.4, 42.8), (482.1, 67.8), (449.2, 68.7), (441.0, 53.4), (437.0, 48.3))
OUTER_DOOR = ((449.2, 68.7), (482.1, 67.8), (485.8, 73.5), (484.1, 80.8), (488.8, 87.4), (471.0, 107.8), (446.0, 108.8), (437.0, 101.6), (440.6, 97.0), (436.8, 93.0), (440.0, 88.5), (437.0, 84.5))
ROOM = ((447.5, 31.0), (477.0, 31.0), (482.1, 58.0), (482.1, 62.0), (473.0, 90.0), (473.0, 102.5), (445.0, 102.5), (442.0, 72.0), (442.0, 50.0))      # a main well inside, over the skin
# How far each door turns, and the main doors' pins, fitted to their outlines in dvids6158900 and 6737733 at once (within 0.3 in
# for the leg's own, 1.0 for the outer one, which swings on arms from inside the wing)
OPEN = {"nose": np.radians(51), "leg": np.radians(107.3), "outer": np.radians(72.1)}
LEG_PIN, OUTER_PIN = (41.25, -27.86), (100.0, 9.6)


def under(s, y):
	# The jet's underside at places: the body's or the wing's, whichever hangs lower
	s, y = np.broadcast_arrays(np.asarray(s, float), np.asarray(y, float))
	body = X.height("cowl", s, np.minimum(y, 90.0))
	wing = np.array([X.WING.at(b, a, -1)[2] if b > 62 else 99.0 for a, b in zip(s.ravel(), y.ravel())]).reshape(s.shape)
	return np.where(y > 90, wing, np.minimum(body, wing))


def over(s, y):
	# The jet's upper side at places round the main wells: the body's or the wing's, whichever stands higher
	s, y = np.broadcast_arrays(np.asarray(s, float), np.abs(np.asarray(y, float)))
	wing = np.array([X.WING.at(b, a, 1)[2] if b > 64 else -99.0 for a, b in zip(s.ravel(), y.ravel())]).reshape(s.shape)
	return np.maximum(np.where(y < 84, X.height("top", s, np.minimum(y, 84.0)), -99.0), wing)


def hollow(m, word, outline, side):
	# Empties a main well: the body's edge and the wing's inner ends stand in it, out of sight until its doors open
	low, high = (lambda c: float(under(c[0], abs(c[1])))), (lambda c: float(over(c[0], c[1])))
	within = lambda f, n, c: f not in ("duct", "dark") and low(c) + 0.45 <= c[2] < high(c) - 0.3   # from where a door stops taking the skin; the inlet's duct passes in front
	box = np.array([outline[:, 0].min(), outline[:, 0].max()])
	for name in ("airframe", f"wing_{word}"):
		part = m.part(name)
		L.carved(part, outline, L.plan, within)
		for y in np.unique(np.round([np.array(part.vertices)[f].mean(0)[1] for f in part.faces if name != "airframe" and np.ptp(np.array(part.vertices)[f][:, 1]) < 0.05 and 60 < abs(np.array(part.vertices)[f[0]][1]) < 99], 2)):
			# the wing's own ends, upright: cut by station and height
			s = np.linspace(*box, 2000)
			s = s[L.within(np.column_stack([s, np.full(len(s), y)]), outline)]
			if len(s) > 1:
				z = [float(under(s.mean(), abs(y))) - 0.3, high((s.mean(), y)) - 0.4]
				a, b = s[0] - 0.3, s[-1] + 0.3                                  # on behind the well's wall: ended short of it, a strip stands in its corner
				frame = np.array([(a, z[0]), (b, z[0]), (b, z[1]), (a, z[1])])
				L.mesh.cut(part, frame, lambda p: p[:, [0, 2]], lambda f, n, c, y=y: abs(n[1]) > 0.98 and abs(c[1] - y) < 0.1, spare=True)


def scored(m, word, side, a, b):
	# Cuts the body's skin and the wing's along the line where they cross underneath, so that a door takes each only to there
	y = np.linspace(80, 91, 221)
	line = [(s, side * float(np.interp(0, X.height("cowl", s, y) - [X.WING.at(v, s, -1)[2] for v in y], y))) for s in np.linspace(a, b, 8)]
	for name in ("airframe", f"wing_{word}"):
		part = m.part(name)
		for p, q in zip(line, line[1:]):
			beyond = np.array([p, q, (q[0], side * 112.0), (p[0], side * 112.0)])
			L.mesh.merge(part, L.mesh.cut(part, beyond, L.plan, lambda f, n, c: f in L.SKIN and n[2] < 0.1 and abs(float(under(c[0], abs(c[1]))) - c[2]) < 4, spare=True))


def laid(name, s, v):
	# A place on a skin: its station and how far round the section from the centreline, the wing's underside carrying on from the body's
	if name == "front":
		y = np.linspace(0, 40, 401)
		z = X.height("front", s, y)
	else:
		y = np.linspace(0, 112, 561)
		z = under(np.full(len(y), s), y)
	step = np.concatenate([[0], np.cumsum(np.hypot(np.diff(y), np.diff(z)))])
	return np.array([s, np.interp(v, step, y), np.interp(v, step, z)])


def door(m, node, name, outline, sheet, side, rows, sources=("airframe",), along=0, depth=0.5, high=1.3, ribbed=None):
	# A door out of the skin by its corners on it, each a laid() place or all three of its own: gives its corners in place.
	# ribbed: the outline its rim and ribs keep to, in plan, where the whole door has no room for them
	at = np.array([laid(sheet, *q) if len(q) == 2 else q for q in outline], float) * [1, side, 1]
	level = (lambda s, y: X.height("front", s, np.abs(y))) if sheet == "front" else (lambda s, y: under(s, np.abs(y)))
	near = lambda f, n, c: f in L.SKIN and n[2] < 0.1 and abs(float(level(c[0], c[1])) - c[2]) < 0.45
	found = L.mesh.Part()
	for source in sources:
		L.mesh.merge(found, L.carved(m.part(source), at[:, :2], L.plan, near))
	if not found.faces:
		raise ValueError(f"{name}: nothing cut")
	L.mesh.plate(found, name, depth, "bay", "paint")
	L.mesh.merge(m.part(node), found)
	if rows:
		L.ribs(m, node, name, at[:, :2] if ribbed is None else np.array(ribbed, float) * [1, side], rows, along=along, high=high)
	return at


def swung(first, last, start=0.0, count=21):
	# Keys that hold until `start`, then ease from first to last
	t = np.linspace(0, 1, count)
	k = np.clip((t - start) / (1 - start), 0, 1)
	return [[round(float(a), 5), round(float(first + (last - first) * q * q * (3 - 2 * q)), 6)] for a, q in zip(t, k)]


def lamp(m, node, name, at, radius, copy):
	# A lamp in its housing, facing forward
	a = np.linspace(0, 2 * np.pi, 20, endpoint=False)
	ring = lambda s, r: np.stack([np.full(20, at[0] + s), at[1] + r * np.sin(a), at[2] + r * np.cos(a)], -1)
	m.loft(node, f"{name}.case", np.array([ring(-0.9, radius * 0.94), ring(-1.0, radius), ring(-0.8, radius * 1.08), ring(1.0, radius * 1.05), ring(2.4, radius * 0.6)]), "gear", closed=True, copy=copy)
	m.cap(node, f"{name}.back", ring(2.4, radius * 0.6), "gear", at, copy=copy)
	m.cap(node, f"{name}.glass", ring(-0.9, radius * 0.94), "lamp", at + np.array([4.0, 0, 0]), middle=at - np.array([1.2, 0, 0]), copy=copy, smooth=True)


# --- nose leg -----------------------------------------------------------------------------------
def nose(m):
	for side, word in SIDES:
		node = f"gear_nose_door_{word}"
		at = door(m, node, f"nose.door.{word}", NOSE_DOOR, "front", side, 6)
		pin = at[1] + [0, -side * 1.7, 1.4]                                 # inside the bay, behind the door's edge: fitted to dvids6158900 and 6623427, within 0.4 in
		m.joint(node, pin, None, "rotate", side * (at[2] - at[1]), "gear.doors", [[a, round(b * OPEN["nose"], 5)] for a, b in rig.early(1.0, 1.0)], built=0.0)
	edge = np.array([laid("front", *q) for q in NOSE_DOOR])
	# round the opening, and an inch out past its sides, where the open doors' edges swing up over the skin; the hanging doors hide the ledge
	past = np.array([edge[1, :2] + [-0.3, 1.0], edge[2, :2] + [0.3, 1.0]])
	half = np.vstack([edge[:2, :2], past, edge[2:, :2]])
	line = L.dense(np.vstack([half, (half[1:-1] * [1, -1])[::-1]]), 2.0)                      # close enough that its walls follow the skin's curve
	rim = L.outset(line)
	foot = np.column_stack([rim, X.height("front", rim[:, 0], np.abs(rim[:, 1])) + 0.02])
	above = lambda s: np.interp(s, [178, 228, 238, 250], [4.5, 4.5, 2.0, -3.0])       # its roof, over the stowed leg
	L.cavern(m, "nose.bay", foot, lambda s, y: above(s), np.column_stack([np.where(line[:, 0] > 238, 250.0, rim[:, 0]), rim[:, 1]]))      # its aft end cut in over the skin for the trunnion
	for i, s in enumerate((192.0, 201.0, 211.0, 221.0, 231.0)):       # frames up the bay's sides, pipes along them
		for side in (-1, 1):
			wide = np.interp(s, [186.2, 243.5], edge[1:3, 1])
			low, high = float(X.height("front", s, wide)) + 1.2, above(s) - 0.3
			m.box("airframe", f"nose.frame.{side}", (s, side * (wide - 0.6), (low + high) / 2), (0.35, 0.7, (high - low) / 2), "bay", copy=i)
	for k, (y, z, r) in enumerate(((0.93, -8, 0.45), (0.92, -11, 0.3), (-0.93, -9, 0.5), (-0.92, -12, 0.3))):
		m.tube("airframe", "nose.pipe", [(s, y * np.interp(s, [186.2, 243.5], edge[1:3, 1]), z + (s - 215) * -0.06) for s in (189.0, 215.0, 243.0)], r, "pipe", columns=8, copy=k)

	pivot, parked, top = (np.array(NOSE[k]) for k in ("pivot", "axle", "top"))
	along = L.unit(parked - top)
	wheel = parked + along * SINK["nose"]
	leg = "gear_nose_strut"
	down = wheel - pivot
	reach, rise = np.hypot(down[0], down[2]), NOSE["stowed"] - pivot[2]
	home = np.array([-np.sqrt(reach ** 2 - rise ** 2), 0, rise])
	swing = float(np.arccos(np.clip(down @ home / reach ** 2, -1, 1)))
	m.joint(leg, pivot, None, "rotate", (0, -1, 0), "gear.nose", swung(0, swing, 0.12), built=1.0)
	fore = np.array([along[2], 0, -along[0]])
	fore *= -np.sign(fore[0])
	at = lambda z, f=0.0, y=0.0: top + along * ((z - top[2]) / along[2]) + fore * f + [0, y, 0]
	frame = [fore, (0, 1, 0), along]
	lift = lambda z: z - SINK["nose"] * abs(along[2])         # a height read off a parked jet, where the leg hangs

	m.tube(leg, "nose.trunnion", [pivot - [0, 8.0, 0], pivot + [0, 8.0, 0]], 1.55, "gear", columns=18)
	case = at(-16.5)
	for k, side in enumerate((-1, 1)):                          # its two arms from the case back to the trunnion, a web between
		y = np.array([0, side, 0])
		L.bar(m, leg, "nose.arm", [case + y * 1.6 - along * 1.5, (case + pivot) / 2 + y * 4.2, pivot + y * 6.2], (0, 1, 0), [(1.6, 4.6), (1.5, 4.0), (1.7, 3.6)], copy=k)
		L.bar(m, leg, "nose.strut", [at(-30, -1.6, side * 1.2), pivot + y * 4.4 + [0, 0, -0.6]], (0, 1, 0), [(1.3, 1.8), (1.3, 1.8)], copy=k)
	m.tube(leg, "nose.case", [at(z) for z in (-12.6, -13.0, -14.0, -24.0, -24.3, -26.0, -26.3, -31.2, -31.5, -34.2, -34.6)], [1.2, 2.3, 2.6, 2.6, 3.0, 3.0, 2.6, 2.6, 3.0, 3.0, 2.5], "gear", columns=26)
	# the lamps on their bar ahead of the case
	m.box(leg, "nose.lamp.bar", at(-32.4, 3.3), (0.7, 4.6, 0.7), "gear", axes=frame, bevel=0.2)
	for k, side in enumerate((-1, 1)):
		lamp(m, leg, "nose.lamp", at(-34.6, 4.4, side * 3.3), 2.05, k)
		m.box(leg, "nose.lamp.stay", at(-33.4, 3.7, side * 3.3), (0.5, 0.5, 1.1), "gear", axes=frame, bevel=0.12, copy=k)
	# the steering motor behind the case, and its collar that turns with the wheel
	m.tube(leg, "nose.motor", [at(z, -3.9) for z in (-26.6, -27.0, -31.0, -31.4)], [1.3, 1.9, 1.9, 1.3], "gear", columns=16)
	turn = m.joint("gear_nose_steering", at(-35.0), leg, "rotate", -along, "steering", X.WHOLE)
	m.tube(turn, "nose.collar", [at(z) for z in (-34.6, -34.8, -36.6, -36.8)], [2.4, 3.05, 3.05, 2.4], "gear", columns=26)
	slide = m.joint("gear_nose_oleo", at(-36.0), turn, "slide", -along, "oleo.nose", [[0, 0], [1, INCH]])
	crown = lift(-43.5)
	m.tube(slide, "nose.piston", [at(-24.0), at(crown)], 1.55, "oleo", columns=26)
	# the fork: a cuff round the piston's foot, an arch over the tyre, a leg down each side to the axle
	m.tube(slide, "nose.cuff", [at(z) for z in (crown + 0.6, crown + 0.4, crown - 1.6)], [1.6, 2.5, 2.7], "gear", columns=24)
	arch = [at(crown + 0.7 - 5.6 * (1 - np.sin(t)), 0, 5.25 * np.cos(t)) for t in np.linspace(np.pi, 0, 15)]
	line = [wheel - along * 0.2 - [0, 5.45, 0], wheel - along * 5.0 - [0, 5.35, 0], *arch, wheel - along * 5.0 + [0, 5.35, 0], wheel - along * 0.2 + [0, 5.45, 0]]
	wide = [(1.9, 1.0), (2.5, 1.0), *[(3.3 - 0.3 * np.sin(t), 1.35 + 0.65 * np.sin(t)) for t in np.linspace(np.pi, 0, 15)], (2.5, 1.0), (1.9, 1.0)]
	L.bar(m, slide, "nose.fork", line, (1, 0, 0), wide, bevel=0.3)
	for k, side in enumerate((-1, 1)):
		y = np.array([0, side, 0])
		m.tube(slide, "nose.hub", [wheel + y * d for d in (4.4, 4.7, 6.2, 6.4)], [1.5, 1.7, 1.7, 1.2], "gear", columns=20, copy=k)
		m.tube(slide, "nose.nut", [wheel + y * d for d in (6.3, 7.0, 7.1)], [1.0, 1.0, 0.7], "dark", columns=6, copy=k)
	ring = [at(crown - 1.4, 3.1) + 1.25 * (np.cos(t) * fore - np.sin(t) * along) for t in np.linspace(-np.pi * 0.85, np.pi * 0.85, 15)]      # the towing ring ahead of the crown
	m.tube(slide, "nose.towing", ring, 0.3, "steel", columns=8)
	spin = m.joint("gear_nose_wheel", wheel, slide, "rotate", (0, -1, 0), "wheel.nose", X.WHOLE)
	L.tyre(m, spin, wheel, NOSE["radius"], NOSE["width"], NOSE["rim"], "nose", (-0.3, 0.0, 0.3))
	for side, word in SIDES:
		L.disc(m, spin, f"nose.rim.{word}", wheel, side, [(2.5, 6.15), (2.7, 6.6), (2.95, 6.4), (2.95, 5.7), (2.6, 5.4), (1.8, 4.9), (1.5, 3.4), (2.2, 2.4), (3.2, 2.2), (4.6, 2.0), (4.6, 1.5)], "wheel")
		for i in range(10):
			t = 2 * np.pi * i / 10
			p = wheel + np.array([3.8 * np.sin(t), side * 1.55, 3.8 * np.cos(t)])
			m.tube(spin, f"nose.bolt.{word}", [p, p + [0, side * 0.45, 0]], 0.42, "dark", columns=8, copy=i)
	# the torque links behind the leg: from the steering collar to the fork's crown
	a, b, knee = np.array([236.0, 0, -29.5]), np.array([228.2, 0, -45.4]) + along * SINK["nose"], np.array([239.4, 0, -43.5])
	first, second = float(np.linalg.norm(knee - a)), float(np.linalg.norm(knee - (b - along * SINK["nose"])))
	bend = 1 if L.rig.elbow(a, b, first, second, (0, 1.0, 0), 1)[0] > L.rig.elbow(a, b, first, second, (0, 1.0, 0), -1)[0] else -1
	upper, lower, knee = L.links(m, "nose", turn, slide, a, b, first, second, (0, 1, 0), bend, along, SINK["nose"] + 3.0, "oleo.nose")
	for k, side in enumerate((-1, 1)):
		y = np.array([0, side, 0])
		L.shackle(m, upper, "nose.link.upper", a + y * 1.5, knee + y * 0.75, (2.2, 1.7), 0.5, (0, 1, 0))
		L.shackle(m, lower, "nose.link.lower", b + y * 1.5, knee + y * 0.1, (2.2, 1.7), 0.5, (0, 1, 0))
		L.bar(m, turn, "nose.link.arm", [at(-35.6, -2.4, side * 1.7), a + y * 2.1], (0, 1, 0), [(0.6, 2.2), (0.6, 1.8)], copy=k)
	m.tube(slide, "nose.link.lug", [b - [0, 1.9, 0], b + [0, 1.9, 0]], 0.6, "steel", columns=10)
	m.box(slide, "nose.link.foot", (b + at(b[2])) / 2, (abs((b - at(b[2]))[0]) / 2 + 0.4, 1.0, 1.0), "gear", axes=frame, bevel=0.2)
	m.tube(turn, "nose.link.pin", [a - [0, 2.6, 0], a + [0, 2.6, 0]], 0.55, "steel", columns=10)
	m.tube(upper, "nose.link.knee", [knee - [0, 1.6, 0], knee + [0, 1.6, 0]], 0.5, "steel", columns=10)
	# the jack that draws it forward, and the hoses down it
	pin = at(-24.6, 3.4)
	m.box(leg, "nose.jack.lug", at(-24.6, 2.8), (1.5, 1.1, 0.9), "gear", axes=frame, bevel=0.2)
	L.jack(m, "nose", leg, np.array([213.0, 0, 1.0]), pin, (0, 1, 0), "gear.nose", 13.0, 1.5, 0.85)
	for k, side in enumerate((-1, 1)):
		m.tube(leg, "nose.hose", L.curve([at(-15, -1, side * 2.8), at(-22, -1.6, side * 3.0), at(-29, -1.8, side * 3.1), at(-34, -1.4, side * 3.0)]), 0.3, "cable", columns=6, copy=k)


# --- main legs ----------------------------------------------------------------------------------
def main(m):
	for side, word in SIDES:
		mirror = np.array([1.0, side, 1])
		place = lambda *v: np.array(v, float) * mirror
		pivot, parked, top, low = (np.array(MAIN[k]) * mirror for k in ("pivot", "wheel", "top", "low"))
		along = L.unit(low - top)
		wheel = parked + along * SINK["main"]
		foot = top + along * ((wheel[2] - top[2]) / along[2])            # where the leg's own line passes the axle
		length = float(np.linalg.norm(foot - top))
		at = lambda d, f=0.0, o=0.0: top + along * d + np.array([-f, 0, 0]) + np.cross([1.0, 0, 0], along) * o     # down the leg, ahead of it, out from it
		out = np.cross([1.0, 0, 0], along)
		out *= np.sign(out[1]) * side
		at = lambda d, f=0.0, o=0.0: top + along * d + np.array([-f, 0, 0]) + out * o
		frame = [np.array([1.0, 0, 0]), out, along]
		leg = f"gear_{word}_strut"
		m.joint(leg, pivot, None, "rotate", (-side, 0, 0), "gear.main", swung(0, np.pi / 2, 0.14), built=1.0)

		# doors
		outer, inner = f"gear_main_{word}_door_outer", f"gear_main_{word}_door_inner"
		wing = f"wing_{word}"
		corners = door(m, inner, f"main.leg.{word}", LEG_DOOR, "cowl", side, 3)
		scored(m, word, side, 430.0, 495.0)
		edge = door(m, outer, f"main.outer.{word}", OUTER_DOOR, "cowl", side, 5, ("airframe", wing), depth=0.4, high=0.5)
		a, b = edge[6], edge[5]                                             # its outer edge, front and rear
		hinge = np.array([[q[0], side * OUTER_PIN[0], OUTER_PIN[1]] for q in (a, b)])
		# clear of the tyre from 0.3 of the leg's travel, and no wider than it stands, where a tank would meet it (clear.py)
		keys = [[t, round(float(OPEN["outer"] * f), 6)] for t, f in ((0.0, 0.0), (0.12, 0.45), (0.3, 1.0), (1.0, 1.0))]
		m.joint(outer, hinge[0], None, "rotate", side * (hinge[1] - hinge[0]), "gear.main", keys, built=0.0)
		line = np.array([[corners[k][0], side * LEG_PIN[0], LEG_PIN[1]] for k in (0, 1)])
		axis = L.unit(line[1] - line[0]) * -side
		m.joint(inner, line[0], None, "rotate", axis, "gear.main", [[0, 0], [1, 1]], built=0.0)
		up = lambda s, y, z: line[0] * [0, 1, 1] + [s, 0, 0] + rig.turning(axis, -OPEN["leg"]) @ (np.array([0, side * y, z]) - line[0] * [0, 1, 1])      # a place on the open door, as it lies shut
		L.bar(m, inner, f"main.leg.arm.{word}", [up(449.2, *q) for q in ((46.9, -27.4), (45.6, -31.4), (43.0, -35.4))], (1, 0, 0), [(0.7, 3.2), (0.7, 4.2), (0.7, 3.0)], bevel=0.15)
		m.box(inner, f"main.leg.bracket.{word}", up(449.2, 43.0, -35.0), (1.6, 0.9, 1.5), "gear", bevel=0.15)
		# the rod between the leg and its door sets the door's angle all the way
		grip = (corners[2] + corners[3]) / 2 * 0.62 + (corners[0] + corners[1]) / 2 * 0.38 + [0, 0, 1.6]
		opened = line[0] + rig.turning(axis, OPEN["leg"]) @ (grip - line[0])
		turned = lambda p, back: pivot + rig.turning((-side, 0, 0), back) @ (p - pivot)
		best = None
		for d in np.linspace(2, 24, 221):
			q = at(d, 0, -4.4)
			q[0] = grip[0]
			miss = np.linalg.norm(q - opened) - np.linalg.norm(turned(q, -np.pi / 2) - grip)
			if best is None or abs(miss) < best[0]:
				best = (abs(miss), q, d)
		pin = best[1]
		rod = float(np.linalg.norm(pin - opened))
		drawn, last = [], 0.0
		for share, angle in m.joints[leg]["keys"]:
			goal = turned(pin, angle - np.pi / 2)
			span = np.linspace(last - 0.05, last + 0.5, 400)
			gap = np.array([np.linalg.norm(line[0] + rig.turning(axis, v) @ (grip - line[0]) - goal) for v in span]) - rod
			last = float(span[np.argmin(np.abs(gap))]) if share > 0 else 0.0
			drawn.append([share, round(last, 5)])
		m.joints[inner]["keys"] = drawn
		m.rods = getattr(m, "rods", {}) | {word: (best[0], rod, drawn[-1][1])}
		foot_ = [[share, 0.0] for share, _ in drawn]
		carry = m.joint(f"gear_main_{word}_door_rod", grip, inner, "rotate", (1, 0, 0), "gear.main", foot_, built=1.0)
		row = []
		start = None
		for share, angle in m.joints[leg]["keys"]:
			turn_ = rig.turning(axis, dict((a, b) for a, b in drawn)[share])
			way = turn_.T @ (turned(pin, angle - np.pi / 2) - (line[0] + turn_ @ (grip - line[0])))
			row.append([share, float(np.arctan2(way[2], way[1]))])
		values = np.unwrap([v for _, v in row])
		m.joints[carry]["keys"] = [[share, round(float(v - values[-1]), 5)] for (share, _), v in zip(row, values)]
		end = line[0] + rig.turning(axis, drawn[-1][1]).T @ (pin - line[0])      # drawn on the shut door, turned as it stands with the leg down
		m.joints[inner]["built"] = 0.0
		m.tube(carry, f"main.rod.{word}", [grip, end], 0.55, "gear", columns=12)
		m.tube(carry, f"main.rod.eye.{word}", [end - [1.1, 0, 0], end + [1.1, 0, 0]], 0.95, "gear", columns=14)
		L.web(m, leg, f"main.rod.lug.{word}", [end + along * 1.2, end - along * 1.2, at(best[2] - 1.8, 0, -2.8) * [0, 1, 1] + [end[0], 0, 0], at(best[2] + 1.8, 0, -2.8) * [0, 1, 1] + [end[0], 0, 0]], (1, 0, 0), 0.6)

		# the well: the leg's room inboard, the wheel's outboard, under the wing's upper skin
		whole = np.vstack([corners[:3], edge[2:], corners[3:]])
		around = L.dense(whole[:, :2], 5.0)
		rim = L.outset(around)
		base = np.column_stack([rim, under(rim[:, 0], np.abs(rim[:, 1])) + 0.05])
		hollow(m, word, whole[:, :2], side)
		hollow(m, word, np.array(ROOM) * [1, side], side)
		# over the skin it runs in to the trunnion, behind the engine's face
		lowest = lambda s, y: np.min([over(s + d, np.maximum(y + e, 0)) for d in (-2.5, 0, 2.5) for e in (-2.5, 0, 2.5)], 0)      # the roof runs straight between its points: under the skin's dips there
		roof = lambda s, y: np.minimum(np.interp(y, [31.0, 36, 40, 44, 48, 112], [3.0, 7.0, 13.0, 17.0, 19.4, 19.4]), lowest(s, y) - 0.6)      # the wing's own skin, over the wheel, clear of the crease where it meets the body's
		grown = around.copy()
		inner = np.abs(around[:, 1]) < 58
		t = np.clip((np.abs(around[inner, 1]) - 42.7) / 15.3, 0, 1)
		fore = around[inner, 0] < 453.5
		flat = np.interp(around[inner, 0], [441.6, 465.4], [447.5, 477.0])
		past = np.clip((t - 0.6) / 0.4, 0, 1)                                   # the front wall stays behind the duct until it is out past it
		grown[inner, 0] = np.where(t < 0.01, flat, np.where(fore, 447.5 + (around[inner, 0] - 447.5) * past, 477.0 + (around[inner, 0] - 477.0) * t))
		grown[inner, 1] = side * (31.0 + 27.0 * t)
		rim_ = np.abs(around[:, 1]) > 95                                     # and out over the wing's skin to the outer door's pins
		grown[rim_, 1] = side * 102.0
		notch = (np.abs(around[:, 1]) > 53) & (np.abs(around[:, 1]) < 73) & (around[:, 0] < 453.5)      # clear of the wheel where the two doors meet
		grown[notch, 0] = np.minimum(grown[notch, 0], 442.0)
		L.cavern(m, f"main.bay.{word}", base, roof, grown)
		for i, y in enumerate((68.0, 76.0, 84.0, 92.0)):                    # frames across its ends
			for k, s in enumerate((441.8, 483.2)):
				bottom, ceiling = float(under(s, y)) + 2.4, float(roof(np.array([s]), np.array([y]))[0])       # up into the roof, no further
				m.box("airframe", f"main.frame.{k}.{word}", (s, side * y, (bottom + ceiling) / 2), (0.6, 0.35, (ceiling - bottom) / 2), "bay", copy=i)
		for k, (z, r) in enumerate(((12.0, 0.5), (14.0, 0.35), (16.0, 0.6))):
			m.tube("airframe", f"main.pipe.{word}", [place(442.0, y, z) for y in (58.0, 72.0, 90.0)], r, "pipe", columns=8, copy=k)

		# the leg: its case, and the two arms that carry it from the trunnion
		slide = m.joint(f"gear_{word}_oleo", at(16), leg, "slide", -along, f"oleo.{word}", [[0, 0], [1, INCH]])
		m.tube(leg, f"main.trunnion.{word}", [pivot + [d, 0, 0] for d in (-12.4, -12.0, 12.0, 12.4)], [1.6, 2.1, 2.1, 1.6], "gear", columns=20)
		m.tube(leg, f"main.case.{word}", [at(d) for d in (-1.4, -0.6, 2.0, 2.4, 4.4, 4.8, 11.0, 11.3, 13.4, 13.7, 16.6, 16.9, 18.9, 19.3)], [2.2, 3.1, 3.3, 3.7, 3.7, 3.3, 3.2, 3.6, 3.6, 3.2, 3.2, 3.7, 3.7, 3.1], "gear", columns=28)
		for k, s in enumerate((-7.0, 7.0)):
			root = pivot + [s, 0, 0]
			L.bar(m, leg, f"main.arm.{word}", [root, (root + at(3.4, -s * 0.32)) / 2, at(3.4, -s * 0.32)], (1, 0, 0), [(3.0, 3.8), (2.6, 3.4), (2.6, 4.4)], bevel=0.4, copy=k)
			L.bar(m, leg, f"main.brace.{word}", [(root + at(3.4, -s * 0.32)) / 2 + [0, 0, 0.5], at(14.6, -s * 0.22, -1.0)], (1, 0, 0), [(2.0, 2.4), (2.0, 2.8)], bevel=0.3, copy=k)
		# the towing ring and its pin at the leg's outer shoulder
		apex = at(-1.2, 0, 4.4)
		m.box(leg, f"main.shoulder.{word}", at(0.6, 0, 3.0), (1.5, 1.4, 1.8), "gear", axes=frame, bevel=0.3)
		m.tube(leg, f"main.towing.{word}", [apex + 1.3 * (np.cos(t) * out - np.sin(t) * along) for t in np.linspace(-2.6, 2.6, 13)], 0.32, "steel", columns=8)
		m.tube(slide, f"main.piston.{word}", [at(12), at(length - 4.0)], 2.75, "oleo", columns=28)
		m.tube(slide, f"main.foot.{word}", [at(length + d) for d in (-5.0, -4.6, -1.8, 1.4, 2.2)], [2.9, 3.4, 3.9, 3.6, 2.4], "gear", columns=24)
		m.tube(slide, f"main.axle.{word}", [foot, wheel + [0, side * 3.0, 0]], 2.3, "gear", columns=20)
		spin = m.joint(f"gear_{word}_wheel", wheel, slide, "rotate", (0, -1, 0), f"wheel.{word}", X.WHOLE)
		L.tyre(m, spin, wheel, MAIN["radius"], MAIN["width"], MAIN["rim"], f"main.{word}")
		# outer face: a flange, a deep dish pierced by eight slots, the hub's cap; inner face: open to the brake
		L.disc(m, spin, f"main.rim.{word}", wheel, side, [(3.6, 9.6), (4.2, 11.0), (4.6, 10.8), (4.6, 9.8), (3.6, 9.0), (2.2, 8.4), (1.7, 7.2), (2.0, 4.6), (3.0, 3.8), (4.2, 3.4), (4.6, 2.8), (4.7, 0.05)], "wheel")
		L.disc(m, spin, f"main.back.{word}", wheel, -side, [(3.6, 9.6), (4.2, 11.0), (4.6, 10.8), (4.6, 9.6), (2.6, 9.0), (-0.6, 8.8)], "wheel")
		L.disc(m, spin, f"main.web.{word}", wheel, -side, [(-0.6, 8.8), (-0.6, 2.6)], "dark")          # behind the brake, round the axle
		for i in range(8):
			t = 2 * np.pi * (i + 0.5) / 8
			u, w = np.array([np.sin(t), 0, np.cos(t)]), np.array([np.cos(t), 0, -np.sin(t)])
			hole = [wheel + [0, side * (1.95 - 0.02 * abs(v)), 0] + u * (6.0 + 1.35 * np.cos(k)) + w * 0.85 * np.sin(k) for k in np.linspace(0, 2 * np.pi, 14, endpoint=False) for v in (0,)]
			m.cap(spin, f"main.slot.{word}", np.array(hole), "dark", wheel - [0, side * 20, 0], copy=i)
			p = wheel + u * 8.0 + [0, side * 1.95, 0]
			p = wheel + (np.sin(t + np.pi / 8) * np.array([1.0, 0, 0]) + np.cos(t + np.pi / 8) * np.array([0, 0, 1.0])) * 7.6 + [0, side * 1.75, 0]
			m.tube(spin, f"main.bolt.{word}", [p, p + [0, side * 0.6, 0]], 0.42, "steel", columns=6, copy=i)
		m.tube(slide, f"main.brake.{word}", [wheel - [0, side * d, 0] for d in (6.0, 5.6, 0.0)], [7.2, 8.4, 8.4], "metal", columns=32)
		for i in range(6):
			t = 2 * np.pi * (i + 0.5) / 6
			p = wheel + np.array([5.6 * np.sin(t), 0, 5.6 * np.cos(t)])
			m.tube(slide, f"main.brake.piston.{word}", [p - [0, side * d, 0] for d in (5.4, 6.9, 7.1)], [1.15, 1.15, 0.8], "gear", columns=12, copy=i)
		# torque links behind the leg
		a, b = at(16.9, -3.9), at(length - 1.6, -3.7)
		long = float(np.linalg.norm(b - a)) * 0.60
		bend = 1 if rig.elbow(a, b, long, long, out, 1)[0] > a[0] else -1
		upper, lower, knee = L.links(m, word, leg, slide, a, b, long, long, out, bend, along, SINK["main"] + 4.0, f"oleo.{word}")
		for k, q in enumerate((-1, 1)):
			L.shackle(m, upper, f"main.link.upper.{word}", a + out * q * 2.2, knee + out * q * 0.9, (2.4, 1.8), 0.6, out)
			L.shackle(m, lower, f"main.link.lower.{word}", b + out * q * 2.2, knee + out * q * 0.2, (2.4, 1.8), 0.6, out)
			m.box(leg, f"main.link.lug.{word}", at(16.9, -2.9, q * 2.9), (1.6, 0.35, 1.1), "gear", axes=frame, bevel=0.15, copy=k)
			m.box(slide, f"main.link.foot.{word}", at(length - 1.6, -2.9, q * 2.9), (1.6, 0.35, 1.1), "gear", axes=frame, bevel=0.15, copy=k)
		for q, home in ((a, leg), (b, slide)):
			m.tube(home, f"main.link.pin.{word}.{home}", [q - out * 3.5, q + out * 3.5], 0.65, "steel", columns=10)
		m.tube(upper, f"main.link.knee.{word}", [knee - out * 1.8, knee + out * 1.8], 0.6, "steel", columns=10)
		# what swings it: a jack from the well's roof to a pin between the leg's arms
		pin = place(464.0, 46.5, -18.0)
		root = place(464.0, 50.5, 14.0)
		m.tube(leg, f"main.jack.pin.{word}", [pin - [3.2, 0, 0], pin + [3.2, 0, 0]], 0.8, "gear", columns=12)
		for k, q in enumerate((-2.4, 2.4)):                             # its lugs on the arm
			m.box(leg, f"main.jack.lug.{word}", pin + [q, 0, -2.6], (0.45, 1.5, 3.2), "gear", bevel=0.15, copy=k)
		L.jack(m, word, leg, root, pin, (1, 0, 0), "gear.main", 21.0, 1.6, 0.95)
		# the outer door's gussets, from its hinge down its inside, and its strut
		def lie(s, y, z):
			root = hinge[0] + (hinge[1] - hinge[0]) * (s - hinge[0][0]) / (hinge[1][0] - hinge[0][0])
			return root + rig.turning(m.joints[outer]["axis"], -OPEN["outer"]) @ (np.array([s, side * y, z]) - root)
		for s in (448.4, 470.4):
			arm = [place(s, *q) for q in ((100.0, 9.6), (97.5, 13.0), (94.2, 13.7), (92.3, 10.6), (91.2, 6.8))]      # over the opening's edge as the door hangs, and clear of the stowed wheel
			L.bar(m, outer, f"main.gusset.{word}", arm, (1, 0, 0), [(0.7, 2.2), (0.7, 1.6), (0.7, 1.6), (0.7, 1.7), (0.7, 2.4)], "bay", bevel=0.12)
		grip = place(444.4, 97.4, -10.4)
		m.box(outer, f"main.outer.foot.{word}", lie(444.4, 98.2, -10.6), (0.9, 1.4, 1.0), "gear", bevel=0.2)
		L.jack(m, f"{word}_outer", outer, place(444.4, 89.9, 15.6), grip, (1, 0, 0), "gear.main", 20.0, 1.0, 0.6)
		for k, q in enumerate((-1, 1)):
			m.tube(leg, f"main.hose.{word}", L.curve([at(1, 3.0, q * 2.4), at(7, 3.6, q * 2.6), at(12, 4.0, q * 2.4), at(17, 3.9, q * 2.6)]), 0.24, "cable", columns=6, copy=k)
			m.tube(slide, f"main.hose.low.{word}", L.curve([at(length - 8, 3.6, q * 2.6), at(length - 5.5, 4.6, q * 2.8), at(length - 3, 4.4, q * 2.6), at(length, 3.4, -q * 1.0) - [0, side * 2.2, 0]]), 0.24, "cable", columns=6, copy=k)


def fit(m):
	nose(m)
	main(m)
