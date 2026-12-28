# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands on the A-10's skin or is cut into it: aerials, vents, blisters, formation lights, the refuelling slipway,
# the spine's scoop, the warning receivers, the tail cone's end, the fins' and tips' fittings. Placed last, on the built
# skin. Inches, in exterior.py's frame (FS, BL, WL). Numbers from facts.json's `fittings`.
import numpy as np

import airframe
import fittings as F
import mesh
import rig
import tail as tail_

FACTS = airframe.FACTS["fittings"]
SIDES = ((1, "right"), (-1, "left"))
DOWN, UP = np.array([0, 0, -1.0]), np.array([0, 0, 1.0])
BODY = ("nose.0", "nose.1", "nose.tip", "fore.", "waist.", "tail.")


def body(m, extra=()):
	return F.Skin(m, "airframe", BODY + tuple(extra))


def flank(skin, side, s, w, **how):
	return F.Seat(skin, (s, side * 30, w), (0, -side, 0), **how)


def below(skin, s, b, **how):
	return F.Seat(skin, (s, b, 62), UP, **how)


def above(skin, s, b, **how):
	return F.Seat(skin, (s, b, float(airframe.line(airframe.BODY["lines"]["spine"]["at"], 2)(s)) + 3), DOWN, **how)


def openings(m, skin):
	"""The vents, grilles, drains and boxes let into the body."""
	for c in FACTS["openings"]["side"]:
		for side in c["sides"]:
			word = "right" if side > 0 else "left"
			place = np.array(c["round"] if "round" in c else np.mean(c["corners"], 0), float)
			opening(m, flank(skin, side, *place, reach=10), f"vent.{c['name']}.{word}", c, lambda p: [(s, side * 26, w) for s, w in p])
	for c in FACTS["openings"]["under"]:
		place = np.array(c["round"] if "round" in c else np.mean(c["corners"], 0), float)
		seat = below(skin, *place, reach=10)
		opening(m, seat, f"vent.{c['name']}", c, lambda p: [(s, b, 66) for s, b in p])


def opening(m, seat, name, c, place):
	if "round" in c:
		a, b = np.broadcast_to(c["radius"], 2)
		outline = F.oval(a, b, 28)
		slats = np.array([(-a, b), (a, b), (a, -b), (-a, -b)]) * 0.98
	else:
		# The corners as the flank shows them; the seat's own frame leans with the skin
		outline = seat.seen(np.array(place(c["corners"])))
		outline = outline - outline.mean(0)
		slats = outline
	deep, (fore, aft) = c["deep"], (outline[:, 0].min(), outline[:, 0].max())
	F.hole(m, seat, name, outline, (lambda x, y: 0.05 + deep * (x - fore) / (aft - fore)) if c.get("ramp") else deep, c["finish"], reach=16)
	if "bars" in c:
		if "round" in c:
			for i, x in enumerate(np.linspace(-1, 1, c["bars"] + 2)[1:-1]):
				h = b * np.sqrt(1 - x * x) * 0.99
				F.bars(m, seat, f"{name}.{i}", np.array([(a * x - 0.2, h), (a * x + 0.2, h), (a * x + 0.2, -h), (a * x - 0.2, -h)]), 1, "paint")
		else:
			F.bars(m, seat, name, slats, c["bars"], "paint")


def blisters(m, skin):
	"""Half teardrops on the shoulders, open aft."""
	for i, (side, nose, end, level, half, high) in enumerate(FACTS["blisters"]["list"]):
		seat = flank(skin, side, (nose + end) / 2, level, reach=16)
		a, b = (nose - end) / 2, (end - nose) / 2
		k = (1 - np.cos(np.linspace(0, np.pi / 2, 9))) * 0.62
		k = np.concatenate([k, np.linspace(0.62, 1, 5)[1:]])
		full = np.where(k < 0.62, np.sqrt(np.clip(1 - (1 - k / 0.62) ** 2, 0, 1)), 1) * np.where(k > 0.62, 1 - 0.12 * ((k - 0.62) / 0.38) ** 2, 1)
		t = np.linspace(0, np.pi, 15)
		lean = 0.55          # its top runs on past its foot
		ring = lambda x, r, z=1.0: seat.at(x + lean * r * np.sin(t) * z, half * r * np.cos(t), high * r * np.sin(t) * z - 0.05 * (np.sin(t) < 0.01))
		rows = np.array([ring(a + (b - a) * q, max(r, 0.03)) for q, r in zip(k, full)])
		name = f"blister.shoulder.{i}"
		m.loft("airframe", name, rows, "paint", inside=seat.o - seat.n * 5)
		last = max(full[-1], 0.03)
		lips = np.array([rows[-1], ring(b, last * 0.86), ring(b - 1.6, last * 0.8)])
		m.loft("airframe", f"{name}.lip", lips, lambda r, c: "paint" if r == 0 else "dark", facing=seat.x, smooth=False)
		m.cap("airframe", f"{name}.back", lips[-1], "dark", seat.at(a, 0, 0.5))


def vane(m, skin):
	"""The angle-of-attack vane: a hub on the port side, its arm run aft and a flat blade standing out from the arm's end, level as it trails in flight."""
	c = FACTS["vane"]
	seat = flank(skin, -1, *c["at"])
	x, y = seat.seen(np.array([(c["at"][0], -26.4, c["at"][1])]))[0]
	F.drum(m, seat, "vane.hub", [(c["hub"][0], -0.1), (c["hub"][0], c["hub"][1]), (c["hub"][0] - 0.12, c["hub"][1] + 0.1)], "black", (x, y), 20)
	foot, aft, out, up = seat.at(x, y, 0), np.array([1.0, 0, 0]), np.array([0, -1.0, 0]), np.array([0, 0, 1.0])
	place = lambda a, o, h=0.0: foot + aft * a + out * o + up * h
	m.tube("airframe", "vane.arm", [place(0, 0.35), place(1.1, 0.5), place(c["blade"][0][0] + 0.5, c["blade"][0][1] + 0.25)], 0.17, "steel", columns=8)
	(a, b), (p, q) = [np.array(v, float) for v in c["blade"][:2]], [np.array(v, float) for v in c["blade"][2:]]
	rings = []
	for t, thick in ((0.0, c["thick"][0]), (1.0, c["thick"][1])):      # from the arm to the tip: a leading edge and a trailing one, thickest a third back
		lead, trail = a + (b - a) * t, p + (q - p) * t
		third = lead + (trail - lead) / 3
		rings.append([place(*lead), place(*third, thick / 2), place(*trail), place(*third, -thick / 2)])
	rings, middle = np.array(rings), place(*(a + b + p + q) / 4)
	m.loft("airframe", "vane.blade", rings, "steel", closed=True, inside=middle, smooth=False)
	for ring, end in ((rings[0], "root"), (rings[1], "tip")):
		m.cap("airframe", f"vane.blade.{end}", ring, "steel", middle)


def strips(m, skin):
	"""The formation lights: the flanks', the pair under the tail and the fins'."""
	c = FACTS["strips"]["body"]
	quad = lambda s0, s1, a, b: np.array([(s0, a), (s1, a), (s1, b), (s0, b)], float)
	for side, word in SIDES:
		seat = flank(skin, side, 278, 84.7)
		for k, high, finish in (("frame", 0.1, "paint"), ("lamp", 0.2, "lights")):
			q = quad(*c[k])
			F.plate(m, seat, f"strip.{k}.{word}", seat.seen(np.column_stack([q[:, 0], np.full(4, side * 26.8), q[:, 1]])), high, finish, bevel=0.05)
	for i, q in enumerate(FACTS["strips"]["tail"]):
		q = quad(*q)
		seat = below(skin, *q.mean(0))
		p = seat.seen(np.column_stack([q, np.full(4, 73.3)]))
		p = p - p.mean(0)
		F.plate(m, seat, f"strip.tail.frame.{i}", p * [1.08, 1.35], 0.1, "paint", bevel=0.05)
		F.plate(m, seat, f"strip.tail.{i}", p, 0.18, "lights", bevel=0.05)
	for i, q in enumerate(FACTS["strips"]["top"]):
		q = np.array(q, float)
		seat = above(skin, *q.mean(0))
		p = seat.seen(np.column_stack([q, np.full(4, seat.o[2])]))
		p, middle = p - p.mean(0), p.mean(0)
		out = p + np.sign((p[1] - p[0])[None] @ p.T).T * F.unit(p[1] - p[0]) * 0.35 + np.sign((p[2] - p[1])[None] @ p.T).T * F.unit(p[2] - p[1]) * 0.35
		F.plate(m, seat, f"strip.top.frame.{i}", middle + out, 0.1, "paint", bevel=0.05)
		F.plate(m, seat, f"strip.top.{i}", middle + p, 0.18, "lights", bevel=0.05)
	q = np.array(FACTS["strips"]["fin"], float)
	for side, word in SIDES:
		fin = F.Skin(m, f"fin_{word}", f"fin.{word}")
		seat = F.Seat(fin, (*[q[:, 0].mean()], side * 121, q[:, 1].mean()), (0, -side, 0), reach=40)
		p = seat.seen(np.column_stack([q[:, 0], np.full(4, side * 117.5), q[:, 1]]))
		F.plate(m, seat, f"fin.strip.frame.{word}", p.mean(0) + (p - p.mean(0)) * [1.12, 1.03], 0.07, "paint", bevel=0.05)
		F.plate(m, seat, f"fin.strip.{word}", p, 0.14, "lights", bevel=0.05)


def aerials(m, skin):
	"""Blades, domes and plates below and on the spine; the T aerial; the stalk."""
	for where, seated, way in (("under", below, DOWN), ("top", above, UP)):
		for i, (foot, tip, across, high, thick, finish) in enumerate(FACTS["blades"][where]):
			seat = seated(skin, np.mean(foot), across)
			z = float(seat.o[2])
			down = [seat.at(*seat.seen((s, across, z)), 0) for s in foot]
			F.blade(m, "airframe", f"blade.{where}.{i}", down, [(s, across, z + way[2] * high) for s in tip], (0, 1, 0), thick, finish)
			if thick > 1 or high > 5 and where == "top":
				a, b = foot
				F.plate(m, seat, f"blade.foot.{where}.{i}", F.oval((b - a) / 2 + 1.2, thick / 2 + 1.0, 24), 0.12, "paint")
		for i, (s, b, r, high, finish) in enumerate(FACTS["domes"][where]):
			F.swell(m, seated(skin, s, b), f"dome.{where}.{i}", F.oval(r * (1.2 if where == "under" and i == 0 else 1), r, 20), high, finish)
		for i, (s, b, r, high, finish) in enumerate(FACTS["discs"][where]):
			F.plate(m, seated(skin, s, b), f"disc.{where}.{i}", F.oval(r, r, 28), high, finish, bevel=0.05)
	for i, (s, w, r, high, finish) in enumerate(FACTS["domes"]["side"]):
		F.swell(m, flank(skin, 1, s, w), f"dome.side.{i}", F.oval(r, r, 20), high, finish)
	c = FACTS["satellite"]
	seat = above(skin, *c["at"])
	r, h = c["radius"], c["high"]
	F.plate(m, seat, "satellite.foot", F.oval(r[0], r[0], 36), h[0], "paint", bevel=0.4)
	cone = np.array([seat.at(*(F.oval(r[1], r[1], 36) * k).T, h[0] * 0.7 + h[1] * v) for k, v in ((1, 0), (0.93, 0.1), (0.75, 0.36), (0.55, 0.68), (0.4, 0.88), (r[2] / r[1], 1.0), (0.05, 1.0))])
	m.loft(seat.node, "satellite.cone", cone, "paint", closed=True, inside=seat.o - seat.n * 6)
	F.swell(m, F.Seat(skin, seat.o + UP * 3, DOWN), "satellite", F.oval(r[2], r[2], 24), h[0] * 0.7 + h[1] + h[2], "radome", rows=9, shape=2.6)
	c = FACTS["mast"]
	a, b, half, rise = c["skirt"]
	seat = above(skin, (a + b) / 2, 0)
	F.mound(m, seat, "mast.skirt", [(a - seat.o[0], 0, 0.6, 0.3), (a + 0.5 - seat.o[0], 0, half * 0.5, rise * 0.7), (a + 2.5 - seat.o[0], 0, half, rise), (b - 6 - seat.o[0], 0, half * 0.9, rise), (b - 1 - seat.o[0], 0, half * 0.45, rise * 0.85), (b - seat.o[0], 0, 0.5, 0.2)], "paint")
	z = float(seat.o[2])
	F.blade(m, "airframe", "mast.leg", [(s, 0, z) for s in c["leg"]], [(s, 0, c["level"] + 0.1) for s in c["neck"]], (0, 1, 0), c["thick"][0], "paint")
	p, t = np.array(c["plate"], float), c["thick"][1]
	middle = p.mean(0)
	rings = [np.column_stack([middle + (F.split(p, 2.0) - middle) * k, np.full(len(F.split(p, 2.0)), c["level"] + z)]) for k, z in ((0.3, 0), (0.95, 0), (1, t * 0.3), (1, t * 0.7), (0.95, t), (0.3, t))]
	inside = (*middle, c["level"] + t / 2)
	m.loft("airframe", "mast.plate", np.array(rings), "paint", closed=True, inside=inside, smooth=False)
	for k in (0, -1):
		m.cap("airframe", f"mast.plate.{k}", rings[k], "paint", inside)
	c = FACTS["stalk"]
	seat = above(skin, *c["foot"])
	F.plate(m, seat, "stalk.foot", F.oval(1.9, 1.9, 20), 0.2, "paint")
	way = F.unit(c["way"])
	m.tube("airframe", "stalk", [seat.o - way * 0.6, seat.o + way * c["long"]], c["radius"], "black", columns=14)


def beacon(m, skin):
	"""The flash light on the spine: a clear wedge, its back upright, on a metal foot."""
	c = FACTS["beacon"]
	a, b = c["stations"]
	seat = above(skin, (a + b) / 2, c["across"])
	long, half, high = (b - a) / 2, c["half"], c["high"]
	F.plate(m, seat, "beacon.foot", F.oval(long + 0.25, half + 0.25, 28), 0.7, "bare", bevel=0.1)
	rows = []
	for x, tall in ((-1, 0.72), (-0.8, 1.15), (-0.4, 1.7), (0.1, 2.25), (0.5, high), (0.8, high), (0.97, high * 0.93), (1.0, high * 0.8)):
		wide = half * np.sqrt(max(1 - max(-x, 0) ** 2.2, 0.03)) * (0.85 if x >= 0.97 else 1)
		t = np.linspace(0, np.pi, 13)
		rows.append(seat.at(np.full(13, x * long), -wide * np.cos(t), 0.6 + (tall - 0.6) * np.sin(t) ** 0.7))
	rows = np.array(rows)
	m.loft(seat.node, "beacon", rows, "flash", inside=seat.o)
	m.cap(seat.node, "beacon.back", rows[-1], "flash", seat.o)


def scoop(m, skin):
	"""The box along the spine, open at both ends, dark within."""
	c = FACTS["scoop"]
	(a, b), (out, into), (over, under) = c["stations"], c["half"], c["high"]
	outer, inner = [], []
	for s in np.linspace(a, b, 12):
		seat = above(skin, s, 0, reach=8)
		foot = seat.at(*seat.seen((s, out, seat.o[2])))[2]
		high, mid = float(seat.o[2]) + over, float(seat.o[2]) + 0.35
		outer.append([(s, -out, foot - 0.5), (s, -out, high - 0.5), (s, -out + 0.5, high), (s, out - 0.5, high), (s, out, high - 0.5), (s, out, foot - 0.5)])
		inner.append([(s, -into, mid - 0.4), (s, -into, high - over + under), (s, into, high - over + under), (s, into, mid - 0.4), (s, 0, mid)])
	outer, inner = np.array(outer), np.array(inner)
	m.loft("airframe", "scoop.box", outer, "paint", inside=outer.mean((0, 1)), smooth=False)
	m.loft("airframe", "scoop.duct", inner, "dark", closed=True, inside=inner.mean((0, 1)), inward=True, smooth=False)
	for k, way in ((0, -1.0), (-1, 1.0)):
		o, i = outer[k], inner[k]
		across = i[2] - i[1]
		m.loft("airframe", f"scoop.lip.{k}", np.array([o, [i[0], i[1], i[1] + across * 0.1, i[2] - across * 0.1, i[2], i[3]]]), "paint", facing=(way, 0, 0), smooth=False)
		sill = np.array([i[0], i[4], i[3]])          # the floor stands over the spine: close under its end
		m.loft("airframe", f"scoop.sill.{k}", np.array([sill, sill - [0, 0, 1.0]]), "dark", facing=(way, 0, 0), smooth=False)


def receptacle(m, skin):
	"""The refuelling slipway on the nose: its door hinged ahead and let down to be the ramp, the wall at its foot and the socket in it."""
	c = FACTS["receptacle"]
	p = np.array(c["outline"], float)
	seat = F.Seat(skin, ((p[0, 0] + p[-1, 0]) / 2, 0, 120), DOWN, reach=24)
	level = lambda s: float(airframe.Skin("body").half(np.array([s]))[0][-1][1])
	x = seat.seen(np.array([(s, 0, level(s)) for s in p[:, 0]]))[:, 0]
	outline = np.concatenate([np.column_stack([x, p[:, 1]]), np.column_stack([x, -p[:, 1]])[::-1]])
	near, far, floor = c["deep"]
	lip = 0.7
	piece = F.hole(m, seat, "receptacle", outline, lip, "bare", floor="open", reach=26, behind=12)
	# under the lip a square space: its roof, its walls and its floor
	line = F.split(outline, 0.8)
	(a, b), half = (x[0] - 0.1, x[-1] + 0.5), p[0, 1] + 0.2
	middle = np.array([(a + b) / 2, 0])
	size = np.array([(b - a) / 2, half])
	square = middle + (line - middle) / np.max(np.abs(line - middle) / size, axis=1)[:, None]
	under = [seat.flat(*q.T, seat.lift(*q.T) - z) for q, z in ((line, lip), (square, lip))]
	low = seat.flat(*square.T, np.full(len(square), -floor))
	inside = low.mean(0) + seat.n * floor / 2
	m.loft("airframe", "receptacle.space", np.array([*under, (under[1] + low) / 2, low]), "dark", closed=True, inside=inside, inward=True, smooth=False)
	m.cap("airframe", "receptacle.floor", low, "dark", low.mean(0) - seat.n * 20)
	hinge = seat.at(x[0], 0, -0.3)
	fall = np.arctan2(far - near - 0.6, x[1] - x[0])
	m.joint("receptacle_door", hinge, None, "rotate", (0, 1, 0), "receptacle", rig.eased(fall))
	piece.finishes[:] = ["slipway"] * len(piece.finishes)   # bare and scuffed by booms, shut or open
	m.add("receptacle_door", mesh.thick(piece, "receptacle.door", 0.3, "bay", "seal"))
	# the wall across its foot, leaning aft as it rises, the socket let into it
	r = c["socket"]
	at, depth, lean, crown = c["wall"]
	line = lambda s: np.interp(s, p[:2, 0], [level(v) for v in p[:2, 0]]) if s < p[1, 0] else level(p[1, 0]) + (level(p[1, 0]) - level(p[0, 0])) * (s - p[1, 0]) / (p[1, 0] - p[0, 0])
	middle = np.array([at, 0, line(at) - depth])
	up, across = F.unit((lean, 0, 1)), seat.y
	way = F.unit((1, 0, -lean))
	on = lambda u, v, d=0.0: middle + across * np.asarray(u)[..., None] + up * np.asarray(v)[..., None] - way * np.asarray(d)[..., None]
	a = np.linspace(0, 2 * np.pi, 48, endpoint=False) + np.pi / 48
	circle = lambda q, d=0.0: on(q * np.cos(a), q * np.sin(a), np.full(48, d))
	half, low, high = half - 0.05, (depth - far - 1.2) / up[2], (depth - crown) / up[2]
	reach = np.minimum(half / np.maximum(np.abs(np.cos(a)), 1e-6), np.where(np.sin(a) > 0, high, -low) / np.maximum(np.abs(np.sin(a)), 1e-6))
	edge = on(np.clip(reach * np.cos(a), -half, half), np.clip(reach * np.sin(a), low, high), np.zeros(48))
	m.loft("airframe", "receptacle.wall", np.array([edge, circle(r + 0.3), circle(r + 0.22, 0.12), circle(r)]), "burnt", closed=True, facing=-way, smooth=False)
	bore = middle + way * 1.2
	m.loft("airframe", "receptacle.socket", np.array([circle(r), circle(r - 0.1, -c["cup"][3] - 1.9)]), "dark", closed=True, inside=bore, inward=True, smooth=False)
	big, ring, hole, cup = c["cup"]
	m.loft("airframe", "receptacle.back", np.array([circle(r - 0.1, -cup - 1.9), circle(big, -cup - 1.9)]), "dark", closed=True, facing=-way, smooth=False)
	m.loft("airframe", "receptacle.cup", np.array([circle(big, -cup - 1.9), circle(big, -cup), circle(big - 0.12, 0.15 - cup), circle(big * 0.8, -cup - 0.1), circle(ring + 0.1, -cup - 0.4)]), "burnt", closed=True, inside=middle + way * (cup + 2), smooth=False)
	m.loft("airframe", "receptacle.ring", np.array([circle(ring + 0.1, -cup - 0.4), circle(ring, -cup - 0.15), circle(hole + 0.05, -cup - 0.15), circle(hole, -cup - 0.3)]), "steel", closed=True, inside=middle + way * (cup + 2), smooth=False)
	m.loft("airframe", "receptacle.bore", np.array([circle(hole, -cup - 0.3), circle(hole, -cup - 1.5)]), "dark", closed=True, inside=middle + way * (cup + 0.9), inward=True, smooth=False)
	m.cap("airframe", "receptacle.bore.back", circle(hole, -cup - 1.5), "dark", middle + way * 12)
	wide, long, thick = c["latches"]["size"]
	for i, t in enumerate(np.radians(c["latches"]["at"])):
		out = across * np.cos(t) + up * np.sin(t)
		along = up * np.cos(t) - across * np.sin(t)
		at = middle + out * (r + 0.12)
		ends = [np.array([at + along * long * v + out * wide * w - way * d for w, d in ((-1, -0.3), (-1, thick * 0.7), (-0.5, thick), (0.5, thick), (1, thick * 0.7), (1, -0.3))]) for v in (-1, 1)]
		m.loft("airframe", f"receptacle.latch.{i}", np.array(ends), "steel", closed=True, inside=at, smooth=False)
		for k in (0, 1):
			m.cap("airframe", f"receptacle.latch.{i}.{k}", ends[k], "steel", at)
	for i, (v, d) in enumerate(c["shelves"]):
		for side, word in SIDES:
			near_ = side * np.sqrt(max((r + 0.35) ** 2 - v * v, 0.2))
			box = np.array([[on(u, v + w, e) for e, w in ((-0.05, -0.55), (d, -0.12), (d, 0), (-0.05, 0.05))] for u in (near_, side * half)])
			inside = box.mean((0, 1))
			m.loft("airframe", f"receptacle.shelf.{i}.{word}", box, "burnt", closed=True, inside=inside, smooth=False)
			for k in (0, 1):
				m.cap("airframe", f"receptacle.shelf.{i}.{word}.{k}", box[k], "burnt", inside)


def sensors(m, skin):
	"""The warning receivers' heads on the nose, the tail cone and the fins."""
	for name, (place, look, flange, radius, high, finish) in {k: v for k, v in FACTS["sensors"].items() if k != "about"}.items():
		for side, word in SIDES:
			mirror = np.array([1, side, 1])
			on = F.Skin(m, f"fin_{word}", f"fin.{word}") if name.startswith("fin") else skin
			seat = F.Seat(on, np.array(place) * mirror, np.array(look) * mirror, reach=8, wide=1.5)
			F.plate(m, seat, f"sensor.{name}.flange.{word}", F.oval(*flange, 24), 0.18, "paint")
			F.drum(m, seat, f"sensor.{name}.{word}", [(radius, -0.6), (radius, high * 0.9), (radius * 0.88, high), (radius * 0.5, high)], lambda i, j, finish=finish: "paint" if i == 0 and finish == "black" else finish)
			if name == "nose":
				F.drum(m, seat, f"sensor.{name}.collar.{word}", [(radius + 0.55, 0.1), (radius + 0.4, 0.45), (radius + 0.12, high * 0.55), (radius - 0.05, high * 0.6)], "paint")
			if name == "tail":
				q = np.linspace(0, 2 * np.pi, 10, endpoint=False) + 0.31
				bolted(m, seat, f"sensor.tail.bolt.{word}", (0, 0), np.column_stack([np.cos(q) * (flange[0] - 0.22), np.sin(q) * (flange[1] - 0.25)]), 0.13)


def bolted(m, seat, name, middle, spots, r=0.17, finish="steel"):
	"""Round bolt heads on a seat, each at its own place."""
	for i, (x, y) in enumerate(np.asarray(middle, float) + spots):
		F.drum(m, seat, f"{name}.{i}", [(r, -0.05), (r, 0.26), (r * 0.55, 0.34)], finish, (x, y), 8)


def tail(m, skin):
	"""The end of the tail cone: the warning eye, its lamps and the pipe hanging under it."""
	c = FACTS["tail"]
	aft = np.array([-1.0, 0, 0])
	circle = lambda s, r, b, w, n=28: np.array([(s, b + r * np.cos(a), w + r * np.sin(a)) for a in np.linspace(0, 2 * np.pi, n, endpoint=False)])
	turn = lambda q: q[0] * np.stack([np.cos(np.radians(q[1])), np.sin(np.radians(q[1]))], -1)
	e = c["eye"]
	(b, w), r, (s0, s2) = e["at"], e["radius"], e["stations"]
	seat = F.Seat(skin, (760, b, w), aft, reach=8, wide=1.0)
	middle = seat.seen((760, b, w))
	F.plate(m, seat, "tail.eye.flange", F.oval(e["flange"], e["flange"], 36, middle), 0.18, "paint")
	bolted(m, seat, "tail.eye.bolt", middle, turn(e["bolts"]))
	rings = [circle(s, q, b, w) for s, q in ((s0, r), (s2 - 0.12, r), (s2, r - 0.15), (s2, e["well"]), (s2 - 0.75, e["well"] - 0.05), (s2 - 0.75, e["well"] * 0.4))]
	m.loft("airframe", "tail.eye", np.array(rings[:4]), "paint", closed=True, inside=((s0 + s2) / 2, b, w), smooth=False)
	m.loft("airframe", "tail.eye.well", np.array(rings[3:5]), "dark", closed=True, inside=(s2 - 0.4, b, w), inward=True, smooth=False)
	m.loft("airframe", "tail.eye.plate", np.array(rings[4:]), "paint", closed=True, facing=(1.0, 0, 0), smooth=False)
	m.cap("airframe", "tail.eye.back", rings[-1], "paint", (s0, b, w))
	for i, (y, z, q) in enumerate(e["lenses"]):
		m.loft("airframe", f"tail.eye.lens.ring.{i}", np.array([circle(s2 - 0.8, q + 0.12, b + y, w + z, 18), circle(s2 - 0.6, q + 0.1, b + y, w + z, 18), circle(s2 - 0.6, q, b + y, w + z, 18)]), "black", closed=True, inside=(s2 - 0.8, b + y, w + z), smooth=False)
		dome(m, f"tail.eye.lens.{i}", (s2 - 0.62, b + y, w + z), q, 0.14, "lens")
	for name, places in (("lamp", [c["lamp"]]), ("small", [(*v, *c["small"][2:]) for v in c["small"][:2]])):
		for i, (b, w, r, out) in enumerate(places):
			seat = F.Seat(skin, (760, b, w), aft, reach=8, wide=0.8)
			F.drum(m, seat, f"tail.{name}.foot.{i}", [(r + 0.25, -0.5), (r + 0.25, 0.35), (r + 0.05, 0.5), (r * 0.9, 0.5)], "steel", columns=6 if name == "lamp" else 14)
			dome(m, f"tail.{name}.lens.{i}", seat.at(0, 0, 0.45), r * 0.92, out - 0.45, "tail" if name == "lamp" else "lens", way=seat.n)
	e = c["stub"]
	s, b, (top, foot), (high, low) = e["station"], e["across"], e["radius"], e["levels"]
	level = lambda z, r: np.array([(s + r * np.cos(a), b + r * np.sin(a), z) for a in np.linspace(0, 2 * np.pi, 28, endpoint=False)])
	rings = [level(high, top), level(low + 0.2, foot), level(low, foot - 0.15), level(low, foot * 0.62)]
	m.loft("airframe", "tail.stub", np.array(rings), "paint", closed=True, inside=(s, b, (high + low) / 2), smooth=False)
	m.loft("airframe", "tail.stub.well", np.array([rings[-1], level(low + 1.0, foot * 0.6)]), "dark", closed=True, inside=(s, b, low + 0.5), inward=True, smooth=False)
	m.cap("airframe", "tail.stub.back", level(low + 1.0, foot * 0.6), "dark", (s, b, high))
	half, under, over = e["foot"]
	seat = F.Seat(skin, (s, b, (under + over) / 2), aft, reach=10)
	round_ = [(b + half * np.cos(a), under + 1.0 + (over - under - 1.0) * np.sin(a)) for a in np.linspace(0, np.pi, 17)]
	F.plate(m, seat, "tail.stub.foot", seat.seen([(s, y, z) for y, z in [(b - half, under), (b + half, under), *round_]]), 0.12, "paint", bevel=0.06)
	q = turn(e["bolts"])
	bolted(m, seat, "tail.stub.bolt", (0, 0), seat.seen([(s, b + y * 1.02, under + 1.0 + z * (over - under - 1.6) / e["bolts"][0]) for y, z in q]))


def stalk(m, name, a, b, r, finish, columns=18):
	m.tube("airframe", name, [a, b], r, finish, columns=columns)


def dome(m, name, foot, r, high, finish, node="airframe", way=(1.0, 0, 0), columns=18, rows=5):
	way = F.unit(way)
	u, v = F.around(way)
	foot = np.asarray(foot, float)
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	rings = [foot + way * high * np.sin(t) + r * np.cos(t) * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v) for t in np.linspace(0, np.pi / 2, rows)[:-1]]
	m.loft(node, name, np.array(rings), finish, closed=True, inside=foot - way * r)
	m.cap(node, f"{name}.top", rings[-1], finish, foot - way * r, middle=foot + way * high, smooth=True)


def fins(m):
	"""The fairing over each rudder's rod and the hinges' brackets."""
	for side, word in SIDES:
		fin = F.Skin(m, f"fin_{word}", f"fin.{word}")
		rows = np.array(FACTS["fairing"]["rows"], float)
		seat = F.Seat(fin, (rows[:, 0].mean(), side * 121, rows[:, 1].mean()), (0, -side, 0), reach=24)
		p = seat.seen(np.column_stack([rows[:, 0], np.full(len(rows), side * 117.5), rows[:, 1]]))
		F.mound(m, seat, f"fin.fairing.{word}", np.column_stack([p, rows[:, 2:]]), "paint")
		rudder = F.Skin(m, f"rudder_{word}", f"rudder.{word}")
		for i, (s, w) in enumerate(FACTS["hinges"]["at"]):
			fore = float(np.interp(w, *tail_.fin.gap[np.argsort(tail_.fin.gap[:, 1])][:, ::-1].T)) + 0.3
			seat = F.Seat(rudder, ((fore + s) / 2, side * 121, w), (0, -side, 0), reach=8, wide=0.8)
			long = (s - fore) / 2
			F.plate(m, seat, f"rudder.notch.{word}.{i}", [(-long, -1.2), (long, -0.7), (long, 0.7), (-long, 1.2)], 0.05, "gap", bevel=0.02)
			F.plate(m, seat, f"rudder.arm.{word}.{i}", [(-long, -0.75), (long * 0.8, -0.3), (long * 0.8, 0.3), (-long, 0.75)], 0.3, "paint", bevel=0.1)
		a, b, low, high, off = FACTS["fairing"]["horn"]
		seat = F.Seat(rudder, ((a + b) / 2, side * 121, (low + high) / 2), (0, -side, 0), reach=10)
		half, up = (b - a) / 2, (high - low) / 2
		F.plate(m, seat, f"rudder.horn.{word}", [(-half, -up * 0.6), (half * 0.6, -up), (half, -up * 0.5), (half, up * 0.5), (half * 0.6, up), (-half, up * 0.6)], off, "steel", bevel=0.25)


def cornered(corners, steps=7):
	"""An outline with each corner [x, y, radius] rounded off, by an arc touching both its edges."""
	p = np.asarray(corners, float)
	out = []
	for i, (x, y, r) in enumerate(p):
		q = np.array([x, y])
		a, b = (p[k % len(p), :2] - q for k in (i - 1, i + 1))
		la, lb = np.linalg.norm(a), np.linalg.norm(b)
		a, b = a / la, b / lb
		half = np.arccos(np.clip(a @ b, -1, 1)) / 2
		back = min(r / np.tan(half), la * 0.45, lb * 0.45)
		if back < 0.05:
			out.append(q)
			continue
		r = back * np.tan(half)
		middle = q + F.unit(a + b) * r / np.sin(half)
		u, v = q + a * back - middle, q + b * back - middle
		turn = np.arctan2(u[0] * v[1] - u[1] * v[0], u @ v)
		out += [middle + np.array([u[0] * np.cos(t) - u[1] * np.sin(t), u[0] * np.sin(t) + u[1] * np.cos(t)]) for t in np.linspace(0, turn, steps)]
	return np.array(out)


def strakes(m):
	"""The plate along the body's side under each wing root, its top laid on the side, the rest hanging clear of the body's round."""
	c = FACTS["strakes"]
	line = F.split(cornered(c["outline"]), 3.0)
	hull = airframe.Skin("body")
	wide = np.array([(lambda half: half[np.abs(half[:, 1] - 72) < 6, 0].max())(hull.half(float(s))) for s in line[:, 0]])
	middle = np.array([line[:, 0].mean(), 64.0])
	near = middle + (line - middle) * (1 - 0.08 / np.linalg.norm(line - middle, axis=1))[:, None]
	for side, word in SIDES:
		ring = lambda q, off: np.column_stack([q[:, 0], side * (wide + c["off"] + off), q[:, 1]])
		rings = np.array([ring(near, 0), ring(line, 0.06), ring(line, c["thick"] - 0.06), ring(near, c["thick"])])
		inside = rings.mean((0, 1))
		m.loft("airframe", f"strake.{word}", rings, "paint", closed=True, inside=inside, smooth=False)
		for k in (0, -1):
			m.cap("airframe", f"strake.{word}.{k}", rings[k], "paint", inside)


def stabiliser(m):
	"""The round heads under the tailplane's roots and the elevator's hinge straps."""
	c = FACTS["caps"]
	for side, word in SIDES:
		skin = F.Skin(m, f"tailplane_{word}", f"tailplane.{word}")
		s, b = c["at"]
		seat = F.Seat(skin, (s, side * b, 74), UP)
		F.plate(m, seat, f"cap.foot.{word}", F.oval(c["radius"][0], c["radius"][0], 28), 0.35, "paint", bevel=0.3)
		F.drum(m, seat, f"cap.{word}", [(c["radius"][1], 0), (c["radius"][1], c["high"]), (c["radius"][1] * 0.85, c["high"] + 0.1)], lambda i, j: "paint" if i == 0 else "black")
		for i, (s0, s1, b0, b1) in enumerate(c["straps"]):
			seat = F.Seat(skin, ((s0 + s1) / 2, side * (b0 + b1) / 2, 76), UP)
			F.plate(m, seat, f"strap.{word}.{i}", [(-(s1 - s0) / 2, -(b1 - b0) / 2), ((s1 - s0) / 2, -(b1 - b0) / 2), ((s1 - s0) / 2, (b1 - b0) / 2), (-(s1 - s0) / 2, (b1 - b0) / 2)], 0.45, "paint", bevel=0.2)


def tips(m):
	"""The dispenser cells in their fairing under each tip, what stands on the tip's outer face, and the starboard boom."""
	c = FACTS["tip"]
	b0, b1 = c["across"]
	for side, word in SIDES:
		node, k = f"wing_{word}", np.array([1, side, 1])
		box, skin = F.Skin(m, node, f"tip.box.{word}"), F.Skin(m, node, f"tip.{word}")
		for i, (s0, s1) in enumerate(c["cells"]):
			seat = F.Seat(box, ((s0 + s1) / 2, side * (b0 + b1) / 2, 92), UP, reach=14)
			q = seat.seen([(s, side * b, seat.o[2]) for s, b in ((s0, b0), (s1, b0), (s1, b1), (s0, b1))])
			F.hole(m, seat, f"tip.cell.{word}.{i}", q, c["deep"][i], "gap", floor="dark", behind=3)
		s = c["sensor"]
		seat = F.Seat(skin, np.array(s["place"]) * k, np.array(s["look"]) * k, reach=10, wide=1.5).turned(np.array(s["faces"]) * k)
		(low, high, stands), glass, ring = s["cup"], s["glass"], s["ring"]
		# the flange follows the skin, and the cup stands out of it square to the way the sensor faces
		on = lambda r, z: seat.at(*F.oval(r, r, 48).T, z)
		out = lambda r, z: seat.flat(*F.oval(r, r, 48).T, z)
		m.loft(node, f"tip.sensor.ring.{word}", np.array([on(ring, -0.2), on(ring, 0.1)] + [on(r, 0.2) for r in np.linspace(ring - 0.12, low - 0.5, 7)]), "paint", closed=True, inside=seat.flat(0, 0, -6), smooth=False)
		m.loft(node, f"tip.sensor.{word}", np.array([on(low, -0.2), out(high, stands), out(high - 0.35, stands + 0.05), out(glass, stands - 0.5)]), lambda i, j: "gap" if i == 2 else "paint", closed=True, inside=seat.flat(0, 0, -6), smooth=False)
		F.drum(m, seat, f"tip.sensor.glass.{word}", [(glass + 0.1, stands - 0.7), (glass, stands - 0.42), (glass * 0.6, stands - 0.4)], "black", columns=24)
		way = np.array([0, -side, 0.0])
		on = lambda s, w: F.Seat(skin, (s, side * 344, w), way, reach=10, wide=1.0)
		for i, (s, w) in enumerate(c["heads"]):
			seat = on(s, w)
			F.plate(m, seat, f"tip.head.flange.{word}.{i}", F.oval(1.15, 1.35, 20), 0.12, "paint")
			F.drum(m, seat, f"tip.head.{word}.{i}", [(0.62, -0.2), (0.55, 0.3), (0.3, 0.75), (0.12, 0.85)], "steel", columns=12)
		s, w = c["light"]
		seat = on(s, w)
		F.plate(m, seat, f"tip.light.foot.{word}", F.oval(3.6, 1.45, 28, (0.6, 0)), 0.25, "paint")
		F.drum(m, seat, f"tip.light.stem.{word}", [(1.15, -0.2), (1.05, 0.7), (0.98, 0.9)], "steel", (-0.6, 0), columns=16)
		dome(m, f"tip.light.{word}", seat.flat(-0.6, 0, 0.85 + float(seat.lift(np.array([-0.6]), np.array([0.0]))[0])), 0.95, 1.5, "starboard" if side > 0 else "port", node=node, way=seat.n)
		shield = [[seat.flat(x, y, z) for x, y in ((1.0 + d + 0.9 * abs(np.cos(t)), 1.15 * np.sin(t) * 1.05) for t in np.linspace(-np.pi / 2, np.pi / 2, 9))] for d, z in ((0, -0.3), (0, 2.5))]
		outer = [[seat.flat(x, y, z) for x, y in ((1.1 + 0.9 * abs(np.cos(t)) + 0.06, 1.25 * np.sin(t) * 1.05) for t in np.linspace(-np.pi / 2, np.pi / 2, 9))] for z in (2.5, -0.3)]
		m.loft(node, f"tip.light.shield.{word}", np.array(shield + outer + shield[:1]), "steel", inside=np.mean(shield + outer, axis=(0, 1)), inward=False, smooth=False)
		for end in (0, -1):
			m.cap(node, f"tip.light.shield.end.{word}", np.array([ring[end] for ring in shield + outer]), "steel", shield[0][4], copy=end)
		m.box(node, f"tip.light.bracket.{word}", seat.flat(2.9, 0, 1.0), (1.1, 0.9, 1.25), "steel", axes=np.array([seat.x, seat.y, seat.n]), bevel=0.2)
		quad = lambda s0, s1, a, b: np.array([(s, side * 345, w) for s, w in ((s0, a), (s1, a), (s1, b), (s0, b))], float)
		for kind, high, finish in (("frames", 0.1, "paint"), ("lamps", 0.18, "lights")):
			for i, q in enumerate(c["strips"][kind]):
				seat = on((q[0] + q[1]) / 2, (q[2] + q[3]) / 2)
				F.plate(m, seat, f"tip.strip.{kind}.{word}.{i}", seat.seen(quad(*q)), high + 0.02 * (i == 2), finish, bevel=0.05)
	c = c["boom"]
	tip, root = np.array(c["tip"], float), np.array(c["root"], float)
	k = np.array([0, 0.02, 0.1, 0.32, 0.36, 0.92, 1])
	r = np.array([0.18, c["radius"][0], c["radius"][1], c["radius"][1], c["radius"][2], c["radius"][2], 1.1])
	m.tube("wing_right", "boom", [tip + (root - tip) * q for q in k], r, lambda i, j: "steel" if i < 3 else "paint", columns=14)


def fit(m):
	skin = body(m)
	blisters(m, skin)
	vane(m, skin)
	strips(m, skin)
	aerials(m, skin)
	beacon(m, skin)
	scoop(m, skin)
	sensors(m, skin)
	tail(m, skin)
	openings(m, skin)
	receptacle(m, skin)
	fins(m)
	strakes(m)
	stabiliser(m)
	tips(m)
