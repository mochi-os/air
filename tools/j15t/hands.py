# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the pilot's hands and feet work: the stick between the knees, its grip that of the later J-11B's (j11b-new-panel: a
# chequered black grip under a wide head, a round shoulder to port, a run-up brake lever low on its front with a placard under
# it), the two throttles side by side on the port console and the pedals. Those last are guessed from the J-20's here and the
# J-15 simulator a hobbyist built (tools/j35's g-j15-replica). Millimetres: aft, out, up. numpy only.
import numpy as np

import kit
from seat import smooth


def unit(v):
	return np.asarray(v, float) / np.linalg.norm(v)


def oval(a, b, power=2.4, columns=30, left=1.0, ahead=1.0):
	# A rounded outline, `a` half across and `b` half deep; left, ahead: how far its port and forward halves reach
	t = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	c, s = np.cos(t), np.sin(t)
	u, v = a * np.sign(c) * np.abs(c) ** (2 / power), b * np.sign(s) * np.abs(s) ** (2 / power)
	return np.stack([np.where(u < 0, u * left, u), np.where(v < 0, v * ahead, v)], 1)


def body(m, node, name, sections, finish, rows=0, ends=(True, True), under=None):
	# A body through outlines, each (middle, its across way, its deep way, outline); rows: eased through them along each column;
	# under: a face it is cut off flat at
	p = np.array([np.asarray(c, float) + q[:, :1] * unit(a) + q[:, 1:2] * unit(b) for c, a, b, q in sections])
	if rows:
		p = np.stack([smooth(p[:, k], rows) for k in range(p.shape[1])], 1)
	if under is not None:
		p = p - np.maximum(0, under.of(p)[..., 2:]) * under.normal
	m.loft(node, name, p, finish, closed=True)
	for k, other, wanted in ((0, 1, ends[0]), (-1, -2, ends[1])):
		if wanted:
			m.cap(node, f"{name}.{k}", p[k], finish, p[other if under is None else -1 - k].mean(0), smooth=True)


def hat(m, name, face, u, v, node, radius=8.0, tall=11.0, root=-2.0):
	# A small cap worked four ways, ribbed across, in a round seat
	f = face.moved(u, v)
	m.turned(node, f"hat.{name}.seat", f, 0, 0, [(radius * 1.3, root), (radius * 1.3, 1.0), (radius * 1.05, 2.2)], "dark", 22)
	m.control(f"{name}_longitudinal", f.at(0, 0, 1), "rotate", f.across, [[-1, 0.2], [0, 0], [1, -0.2]], parent=node, momentary=True, grip=(f.at(0, 0, tall), radius))
	own = f"{name}_lateral"
	m.control(own, f.at(0, 0, 1), "rotate", f.up, [[-1, -0.2], [0, 0], [1, 0.2]], parent=f"{name}_longitudinal", momentary=True)
	m.turned(own, f"hat.{name}", f, 0, 0, [(radius * 0.5, 0.5), (radius * 0.5, tall * 0.5), (radius, tall * 0.62), (radius, tall * 0.88), (radius * 0.86, tall)], "grip", 22)
	for k in range(4):
		m.solid(own, f"hat.{name}.rib.{k}", f, kit.rectangle(radius * 1.25, radius * 0.17) + [0, (k - 1.5) * radius * 0.36], tall * 0.98, tall * 1.1, "grip", 0.3)


def button(m, name, face, u, v, node, radius=5.0, tall=5.0, finish="grip", root=-2.0):
	f = face.moved(u, v)
	m.turned(node, f"button.{name}.collar", f, 0, 0, [(radius * 1.45, root), (radius * 1.45, tall * 0.4), (radius * 1.15, tall * 0.55), (radius * 1.08, -0.4)], "dark", 20)
	m.control(name, f.middle, "slide", f.normal, [[0, 0], [1, -1.6]], parent=node, momentary=True, grip=(f.at(0, 0, tall), max(radius, 5)))
	m.turned(name, f"button.{name}", f, 0, 0, [(radius, -0.8), (radius, tall * 0.8), (radius * 0.72, tall)], finish, 20)


def stick(m, foot=(4890.0, 0.0, 102.0), hinge=88.0, high=366.0):
	# The centre stick: its bellows on the floor, the column, and the grip on it, `high` its foot over the floor; hinge: how
	# high over the floor it turns
	foot = np.asarray(foot, float)
	base = kit.Face(foot, (0, 1, 0), (-1, 0, 0))
	m.solid("fixed", "stick.base", base, kit.rectangle(168, 168, 14), -2, 7, "black", 2.0)
	for x in (-1, 1):
		for y in (-1, 1):
			m.screw("fixed", f"stick.base.bolt.{x}.{y}", base.moved(0, 0, 7), x * 72, y * 72, 4.4)
	at = foot + [0, 0, hinge]
	m.joint("stick_pitch", at, None, "rotate", (0, 1, 0), "cockpit.pitch", [[-1, -0.13], [1, 0.10]])      # aft as far as the firing loops leave the grip room
	m.joint("stick_roll", at, "stick_pitch", "rotate", (-1, 0, 0), "cockpit.roll", [[-1, -0.13], [1, 0.13]])
	for name in ("stick_pitch", "stick_roll"):
		m.controls[name] = {"flown": True}
	node = "stick_roll"
	m.turned("fixed", "stick.base.ring", base, 0, 0, [(80, 6), (80, 11), (77, 13), (68, 13)], "steel", 40, smooth=False)
	# the bellows: the folds below the hinge stay with the floor, and those above it, hung a little into them, go with the stick
	for part, name, folds, rows in (("fixed", "stick.bellows", range(5), [(74, 5)]), (node, "stick.gaiter", range(5, 8), [(33, 74)])):
		for k in folds:
			up, r = 9 + k * 14.0 + (2.5 if k > 4 else 0), 72 - k * 6.4
			rows += [(r - 6, up), (r, up + 4.0), (r, up + 7.5), (r - 7.5, up + (11.0 if k == 4 else 13.0))]
		m.turned(part, name, base, 0, 0, rows, "rubber", 36)
	grip = foot + [3.0, 0, high]
	collar = kit.Face(grip, (0, 1, 0), (-1, 0, 0))
	m.tube(node, "stick.column", smooth([foot + [0, 0, 112], foot + [0, 0, 190], foot + [1, 0, 280], grip + [0, 0, -8]], 12), 17.0, "black", 26)
	m.turned(node, "stick.column.band", kit.Face(foot + [0, 0, 122], (0, 1, 0), (-1, 0, 0)), 0, 0, [(17, -4), (22, -2), (22, 12), (17, 15)], "steel", 26, smooth=False)
	m.turned(node, "stick.collar", collar, 0, 0, [(17, -20), (22, -16), (22, -4), (24, 0), (24, 8), (20, 11)], "black", 28, smooth=False)
	placard = kit.Face(foot + [17.8, 0, 262], (0, 1, 0), (0, 0, 1))      # under it, on the column's face toward the pilot
	m.solid(node, "stick.placard", placard, kit.rectangle(46, 17, 2.5), -6, 2.2, "black", 0.8)
	m.text("起飞线刹车|RUN-UP BRAKE", placard, 0, 0, 3.9, node, out=2.3)
	wire = [foot + p for p in ([14, 13, 130], [22, 18, 170], [22, 18, 205], [17, 14, 240], [13, 14, high - 24])]
	m.tube(node, "stick.lead", smooth(wire, 20), 4.2, "rubber", 12)
	a, d = (0, 1, 0), (1, 0, 0.12)
	g = lambda aft, out, high: grip + [aft, out, high]
	top = kit.Face(g(-14, -6, 186), (0, 1, 0), unit((-0.86, 0, 0.51)))      # the head's face, looking back and up at the pilot
	body(m, node, "stick.grip", [
		(g(0, 0, 4), a, d, oval(21, 23)), (g(0, 0, 16), a, d, oval(27, 31, 2.6, left=1.05)), (g(-1, 1, 25), a, d, oval(31, 35, 2.6, left=1.05)), (g(-3, 1, 34), a, d, oval(25, 29, 2.4)),
		(g(-6, -1, 58), a, (1, 0, 0.18), oval(21, 26, 2.3)), (g(-10, -3, 86), a, (1, 0, 0.22), oval(21.5, 27, 2.3, left=1.05)), (g(-15, -5, 114), a, (1, 0, 0.26), oval(22, 26, 2.3, left=1.12)),
		(g(-20, -6, 136), a, (1, 0, 0.30), oval(24, 27, 2.4, left=1.15)), (g(-25, -6, 154), a, (1, 0, 0.34), oval(29, 31, 2.6, left=1.08)), (g(-29, -6, 172), a, (1, 0, 0.40), oval(32, 32, 2.8)), (g(-32, -6, 184), a, (1, 0, 0.45), oval(29, 28, 2.8)), (g(-34, -6, 190), a, (1, 0, 0.48), oval(21, 20, 2.6))], "grip", rows=48, under=top.moved(0, 0, -0.5))
	for side in (-1, 1):      # the chequered panels each side of it
		for i in range(9):
			for j in range(4):
				t = i / 8
				middle = g(-6 - 11 * t + (j - 1.5) * 7.5, side * (20.6 + 1.6 * t) + (-1 - 4 * t) - (1.1 if side < 0 else 0) * t * 1.8, 56 + 60 * t + (j - 1.5) * 1.4)
				f = kit.Face(middle, unit((-side, 0, -0.18 * side)), unit((-0.18, 0, 1)))
				if f.normal[1] * side < 0:
					f = kit.Face(middle, -f.across, f.up)
				m.solid(node, f"stick.chequer.{side}.{i}.{j}", f.moved(0, 0, -1.0 if abs(j - 1.5) < 1 else -2.4), kit.rectangle(5.4, 5.4, 0.6), -1.5, 1.0, "grip", 0.7)
	m.solid(node, "stick.face", top, kit.rounded([(-27, -21), (27, -21), (33, -4), (28, 23), (-28, 23), (-33, -4)], 9), -14, 2, "black", 2.0)
	f = top.moved(0, 0, 2)
	button(m, "stick_release", f, -19, 9, node, 6.0, 5.0, "red")
	hat(m, "stick_trim", f, 3, 10, node, 8.0, 11)
	button(m, "stick_event", f, 22, 9, node, 4.6, 4.5, "steel")
	m.control("stick_weapon", f.at(17, -12, 0), "slide", f.across, [[0, -4], [1, 0], [2, 4]], parent=node, positions=3, rest=1, grip=(f.at(17, -12, 5), 8))
	m.solid(node, "stick.weapon.track", f, kit.rectangle(24, 11, 2) + [17, -12], -0.5, 1.2, "dark", 0.4)
	m.solid("stick_weapon", "stick.weapon", f, kit.rectangle(11, 8, 1.5) + [17, -12], 1.0, 6.0, "grip", 1.2)
	port = kit.Face(g(-18, -36, 150), unit((1, -0.1, 0.25)), unit((-0.25, 0, 1)))
	if port.normal[1] > 0:
		port = kit.Face(port.middle, -port.across, port.up)
	m.turned(node, "stick.shoulder", port, 0, 0, [(19, -32), (24, -24), (25.5, -12), (25.5, 26), (24, 29), (21, 30.5)], "grip", 36)      # the wide barrel, its number plate toward the pilot
	face = unit(np.array([0.80, 0, 0.60]) - port.normal * (np.array([0.80, 0, 0.60]) @ port.normal))
	plate = kit.Face(port.at(0, 0, 8) + face * 25.3, -port.normal, np.cross(face, -port.normal))
	m.solid(node, "stick.number", plate, kit.rectangle(29, 12, 1.5), -4, 0.9, "black", 0.4)
	m.text("JSG-5", plate, 0, 0, 3.4, node, out=1.0)
	end = port.moved(0, 0, 30.5)
	hat(m, "stick_sensor", end, 2, 6, node, 7.0, 9, -1)
	button(m, "stick_undesignate", end, 2, -13, node, 4.2, 4.0, root=-1)
	pivot = g(-52, -6, 146)
	m.control("stick_trigger", pivot, "rotate", (0, 1, 0), [[0, 0], [1, 0.1], [2, 0.2]], parent=node, momentary=True, grip=(g(-60, -6, 122), 13))
	line = smooth([g(-46, -6, 152), g(-58, -6, 140), g(-61, -6, 124), g(-55, -6, 108), g(-54, -6, 97)], 14)
	rows = np.stack([line + [p, q, 0] for p, q in ((-3, -5), (-3, 5), (0, 7.5), (4, 6.5), (4, -6.5), (0, -7.5))], 1)
	m.loft("stick_trigger", "stick.trigger", rows, "red", closed=True)
	for k, other in ((0, 1), (-1, -2)):
		m.cap("stick_trigger", f"stick.trigger.{k}", rows[k], "red", line[other])
	m.control("stick_paddle", g(-20, 0, 60), "rotate", (0, 1, 0), [[0, 0], [1, -0.16]], parent=node, momentary=True, grip=(g(-50, 0, 24), 13))
	line = smooth([g(-20, 0, 62), g(-40, 0, 58), g(-47, 0, 40), g(-49, 0, 16), g(-56, 0, -12)], 18)
	rows = np.stack([line + [p, q, 0] for p, q in ((-2.5, -8), (-2.5, 8), (0, 10), (3.5, 9), (3.5, -9), (0, -10))], 1)
	m.loft("stick_paddle", "stick.paddle", rows, "metal", closed=True)
	for k, other in ((0, 1), (-1, -2)):
		m.cap("stick_paddle", f"stick.paddle.{k}", rows[k], "metal", line[other])


def throttles(m, f, stroke=(24.0, 131.0), slots=(-8.0, 50.0), idle=-18.0):
	# The two throttles on their stems, side by side as one grip: drawn at idle; stroke: how far back each goes to its stop,
	# and forward to full reheat. f: the console's face
	back, ahead = stroke
	for name, u in zip(("throttle_left", "throttle_right"), slots):
		m.joint(name, f.at(u, 190 + idle, 0), None, "slide", f.up, f"cockpit.{name}", [[-0.1, -back], [0, 0], [0.75, ahead * 0.72], [1, ahead]])
		m.controls[name] = {"flown": True}
	at = lambda u, v, o: f.at(u, 190 + idle + v, o)
	side = np.array([(-46, 44), (-40, 70), (-20, 84), (12, 86), (36, 76), (46, 58), (42, 44), (20, 36), (-20, 34)], float)      # ahead and up, round the fist
	line = np.vstack([side, side[:1]])
	round_ = smooth(line, 41)[:-1]
	middle = round_.mean(0)

	def shell(node, name, rows):
		p = np.array([at(u, 0, 0) + np.outer((round_[:, 0] - middle[0]) * k + middle[0] + s, f.up) + np.outer((round_[:, 1] - middle[1]) * k + middle[1], f.normal) for u, k, s in [(u + slots[0] - 8.0, k, s) for u, k, s in rows]])
		m.loft(node, name, p, "grip", closed=True)
		for k, other in ((0, 1), (-1, -2)):
			m.cap(node, f"{name}.{k}", p[k], "grip", p[other].mean(0), smooth=True)
	shell("throttle_left", "throttle.left", [(-26, 0.5, 0), (-24.5, 0.76, 0), (-20, 0.93, 0), (-12, 1.0, 0), (22, 1.02, 0), (34.5, 1.01, 0), (36, 0.97, 0)])
	shell("throttle_right", "throttle.right", [(37.4, 0.97, 0), (39, 1.01, 0), (52, 1.02, 0), (76, 1.0, 0), (90, 0.93, 1), (97, 0.78, 2), (99.5, 0.55, 2)])
	for name, u in zip(("throttle_left", "throttle_right"), slots):
		m.box(name, f"throttle.stem.{name}", at(u, 0, 15), (9, 3.4, 26), "metal", np.array([f.up, f.across, f.normal]), 1.5)
		for k in range(6):      # ribs over the grip
			g = kit.Face(at(u, -22 + k * 9, 0), f.across, f.up)
			high = float(np.interp(-22 + k * 9, side[:6, 0], side[:6, 1]))
			m.solid(name, f"throttle.rib.{name}.{k}", g, kit.rectangle(38, 3.6, 1), high - 4, high + 1.3, "grip", 0.8)
	node = "throttle_right"
	thumb = kit.Face(at(slots[1] + 33, 8, 62), -f.up, f.normal)      # the inboard end, under the thumb
	if thumb.normal @ f.across < 0:
		thumb = kit.Face(thumb.middle, f.up, f.normal)
	m.solid(node, "throttle.thumb", thumb, kit.rounded(kit.rectangle(66, 38), 12), -9, 2.5, "black", 2.0)
	t = thumb.moved(0, 0, 2.5)
	sign = 1 if thumb.across @ f.up > 0 else -1
	hat(m, "throttle_communication", t, -20 * sign, 6, node, 6.6, 9)
	m.control("throttle_speedbrake", t.at(0, 8, 0), "slide", t.across, [[0, -4], [1, 0], [2, 4]], parent=node, positions=3, rest=1, springs=[0], grip=(t.at(0, 8, 4), 7))
	m.solid(node, "throttle.brake.track", t, kit.rectangle(21, 9, 2) + [0, 8], -0.5, 1.0, "dark", 0.4)
	m.solid("throttle_speedbrake", "throttle.brake", t, kit.rectangle(10, 7, 1.2) + [0, 8], 0.8, 5.0, "grip", 1.0)
	button(m, "throttle_cage", t, 2 * sign, -10, node, 4.2, 4.5)
	button(m, "throttle_dispense", t, -18 * sign, -11, node, 4.2, 4.5, "red")
	m.control("throttle_designator_longitudinal", t.at(21 * sign, 0, 0), "rotate", t.across, [[-1, 0.2], [1, -0.2]], parent=node, smooth=True, rest=0.0, grip=(t.at(21 * sign, 0, 7), 9))
	m.control("throttle_designator_lateral", t.at(21 * sign, 0, 0), "rotate", t.up, [[-1, -0.2], [1, 0.2]], parent="throttle_designator_longitudinal", smooth=True, rest=0.0)
	m.turned("throttle_designator_lateral", "throttle.designator", t, 21 * sign, 0, [(5, -0.5), (5, 5), (9, 6.5), (9, 9), (7.5, 8.2)], "steel", 24)
	for name, u in zip(("throttle_left", "throttle_right"), (slots[0] - 14, slots[1] + 2)):      # the catches ahead of the levers that let them back past idle
		m.control(f"{name}_lift", at(u, 47, 44), "slide", f.normal, [[0, 0], [1, 8]], parent=name, positions=2, rest=0, grip=(at(u, 58, 46), 10))
		m.box(f"{name}_lift", f"throttle.catch.{name}", at(u, 53, 46), (11, 13, 3), "red", np.array([f.up, f.across, f.normal]), 1.5)


def pedals(m, at=(4255.0, 150.0, 300.0), lean=22.0, reach=80.0, ground=102.0):
	# The rudder pedals: each a pierced plate leaning away at its top, a toe bar across it, on an arm to a rail along the floor
	m.joint("pedal_adjust", (at[0], 0, at[2]), None, "slide", (1, 0, 0), "cockpit.pedal_adjust", [[0, 0], [1, reach]])
	m.controls["pedal_adjust"] = {"flown": True}
	c, s = np.cos(np.radians(lean)), np.sin(np.radians(lean))
	for side, word in ((-1, "left"), (1, "right")):
		middle = np.array([at[0], side * at[1], at[2]])
		slide, brake = f"pedal_{word}", f"pedal_{word}_brake"
		m.joint(slide, middle, "pedal_adjust", "slide", (-1, 0, 0), "cockpit.rudder", [[-1, -70.0 * side], [1, 70.0 * side]])
		f = kit.Face(middle, (0, 1, 0), (-s, 0, c))
		m.joint(brake, f.at(0, -92, -8), slide, "rotate", (0, -1, 0), f"cockpit.{brake}", [[0, 0], [1, 0.2]])
		m.controls[slide], m.controls[brake] = {"flown": True}, {"flown": True}
		for k, v in enumerate((-66, -22, 22, 66)):      # the plate, a slot at a time
			tile = f.moved(0, v)
			outer, inner = square(96, 44, 8), square(62, 20, 8)
			for high, way in ((0, 1), (-6, -1)):
				m.loft(brake, f"pedal.{word}.{k}.{high}", np.array([tile.ring(outer, high), tile.ring(inner, high)]), "metal", closed=True, inside=tile.at(0, 0, high - 1000 * way), smooth=False)
			m.loft(brake, f"pedal.{word}.{k}.slot", np.array([tile.ring(inner, 0), tile.ring(inner, -6)]), "metal", closed=True, inside=tile.at(0, 0, -3), inward=True, smooth=False)
		m.loft(brake, f"pedal.{word}.edge", np.array([f.ring(square(96, 176, 8), -6), f.ring(square(96, 176, 8), 0)]), "metal", closed=True, inside=f.at(0, 0, -3), smooth=False)
		for v in (-44, 0, 44, 84):      # its treads
			m.solid(brake, f"pedal.{word}.tread.{v}", f, kit.rectangle(88, 6, 2) + [0, v], -0.4, 4.0, "rubber", 1.2)
		for x in (-1, 1):
			m.solid(brake, f"pedal.{word}.cheek.{x}", f, kit.rectangle(5, 168, 2) + [x * 46, 0], -8, 15, "metal", 1.5)
		m.box(slide, f"pedal.{word}.shoe", middle + [-22, 0, -92], (46, 50, 5), "steel", bevel=2)
		m.tube(slide, f"pedal.{word}.pin", [f.at(-58, -92, -8), f.at(58, -92, -8)], 7, "steel", 14)
		foot, head = ground + 16, at[2] - 88      # the post down to its shoe on the rail
		m.box(slide, f"pedal.{word}.post", [middle[0] - 26, middle[1], (foot + head) / 2], (22, 13, (head - foot) / 2), "black", bevel=3)
		m.box(slide, f"pedal.{word}.slide", [middle[0] - 26, middle[1], ground + 17], (44, 22, 10), "steel", bevel=2)      # clear of the heel plates' ribs
		m.box("fixed", f"pedal.{word}.rail", [at[0] - 20, side * at[1], ground + 7], (210, 13, 8), "steel", bevel=2)


def square(wide, tall, columns):
	# A rectangle's outline of 4 * columns points, so that one inside another meets it point for point
	t = np.linspace(-1, 1, columns, endpoint=False)
	return np.vstack([np.stack([t, 0 * t - 1], 1), np.stack([0 * t + 1, t], 1), np.stack([-t, 0 * t + 1], 1), np.stack([0 * t - 1, -t], 1)]) * [wide / 2, tall / 2]
