# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C's refuelling probe of 2026: an adapter bolted over the open receptacle, whose plug fills the receptacle's socket and
# whose tube runs up, forward and out to starboard, then straight ahead to a probe's nozzle. It is shaped in the aircraft's own
# stations and laid about a place in the middle of its foot. Sizes from facts.json. numpy only.
import numpy as np

import forms
from forms import FACTS, INCH, kit

KINDS = ["probe"]
P = FACTS["layout"]["probe"]
ORIGIN = np.array([P["origin"][0], 0.0, P["origin"][1]])      # aft, starboard, up: the store's own frame about the aircraft's


def own(v):
	# A place given as the aircraft's station, buttline and waterline
	return np.asarray(v, float) - ORIGIN


def unit(v):
	return np.asarray(v, float) / np.linalg.norm(v)


def leaning(degrees_down, degrees_out):
	# A way aft, so far down and so far toward the middle from starboard
	d, o = np.radians([degrees_down, degrees_out])
	return np.array([np.cos(d) * np.cos(o), -np.cos(d) * np.sin(o), -np.sin(d)])


ELBOW = own(P["axis"]["elbow"])
AHEAD = np.array([-np.cos(np.radians(P["axis"]["droop"])), 0, -np.sin(np.radians(P["axis"]["droop"]))])      # along the nozzle
BACK = leaning(*P["axis"]["slant"])      # along the long tube, aft
SOCKET, INTO = own(P["plug"]["socket"]), unit([1, 0, -P["plug"]["lean"]])      # the plug's end, and the way it goes in


def skin(station, out=6.4):
	# The nose's own height under the adapter's foot, as the aircraft's model has it
	at, high = np.array(P["skin"]["at"]).T
	return np.interp(station, at, high) - P["skin"]["falls"] * (abs(out) - 6.4)


def half(station, level):
	# How far out the side plates' outer faces stand: each a flat plate leaning in as it rises
	s = P["plate"]
	return s["half"] + s["widens"] * (station - s["low"][0]) - s["leans"] * (level - s["low"][1])


def across(axis):
	# Two ways square to an axis, the second as near up as it can be, so that a Face on them looks along the axis
	up = unit(np.array([0, 0, 1.0]) - axis * axis[2])
	return np.cross(up, axis), up


def standing(place, axis):
	return kit.Face(place, *across(axis))


def bent(a, along_a, b, along_b, reach, steps):
	# A curve leaving a place one way and coming to another another way
	p = [a, a + along_a * reach[0], b - along_b * reach[1], b]
	t = np.linspace(0, 1, steps)[:, None]
	return (1 - t) ** 3 * p[0] + 3 * (1 - t) ** 2 * t * p[1] + 3 * (1 - t) * t**2 * p[2] + t**3 * p[3]


def build(kind):
	m = forms.Store([(-60.0, 1.0), (60.0, 1.0)])
	m.part("body")
	nozzle(m)
	tube(m)
	plug(m)
	for side in (1, -1):
		wall(m, side)
		foot(m, side)
	front(m)
	lid(m)
	butted(m.parts["body"])
	return m


def butted(part):
	# Two pieces standing edge to edge keep no wall between them: a pair of faces back to back on the same corners goes
	places, first, gone = np.round(np.asarray(part.vertices, float) / 1e-4).astype(int), {}, set()
	for k, face in enumerate(part.faces):
		corners = frozenset(map(tuple, places[list(face)]))
		if len(corners) > 2 and corners in first:
			gone |= {k, first.pop(corners)}
		else:
			first[corners] = k
	for name in ("faces", "finishes", "flat", "islands", "copies", "smooth"):
		held = getattr(part, name)
		setattr(part, name, [v for k, v in enumerate(held) if k not in gone])


def nozzle(m):
	# The probe's nozzle: a glossy black dome in a steel rim, a flared steel body with three slots, and a collar on the tube
	q = P["nozzle"]
	face = standing(ELBOW, AHEAD)
	tip, rim, flare, wide, groove, collar = (q[k] for k in ("tip", "rim", "flare", "wide", "groove", "collar"))
	r, ball = q["radius"], q["dome"]
	arc = np.linspace(0, np.pi / 2, 9)
	m.turned("body", "dome", face, 0, 0, [(ball, rim - 0.1), *[(ball * np.cos(a), rim + 0.05 + (tip - rim - 0.05) * np.sin(a)) for a in arc]], "radome", 40)
	m.turned("body", "nozzle", face, 0, 0, [(r - 0.17, groove), (r, groove), (r, wide), (q["neck"] + 0.05, flare), (q["neck"], flare + 0.15), (q["neck"], rim - 0.35), (q["lip"] - 0.05, rim - 0.33), (q["lip"], rim - 0.26), (q["lip"], rim - 0.02), (ball + 0.02, rim + 0.06)], "steel", 40, smooth=False)
	m.turned("body", "groove", face, 0, 0, [(r - 0.14, groove - 0.2), (r - 0.14, groove + 0.02)], "dark", 40, smooth=False)
	bare = q["bare"]
	m.turned("body", "band", face, 0, 0, [(r, bare), (r, groove - 0.24), (r - 0.05, groove - 0.18)], "steel", 40, smooth=False)
	m.turned("body", "collar", face, 0, 0, [(P["tube"]["fore"], collar - 1.5), (P["tube"]["fore"] + 0.03, collar - 1.4), (r, collar), (r + 0.01, bare - 0.02), (r + 0.01, bare + 0.01), (r - 0.05, bare + 0.01)], "rack", 40)
	girth = lambda along: np.interp(along, [wide, flare], [r, q["neck"] + 0.05])
	w = q["window"]
	for k, a in enumerate((w["turn"], w["turn"] + 180)):
		window(m, f"window.{k}", face, np.radians(a), w["at"], girth, (w["wide"] / 2, w["long"] / 2), "dark", 0.012)
		window(m, f"latch.{k}", face, np.radians(a - 3), w["at"] + 0.08, girth, (w["wide"] / 5, w["long"] / 2 - 0.16), "bright", 0.024)
		slot(m, f"slit.{k}", face, np.radians(a + 32), w["at"] - w["long"] / 2 + 0.25, girth, (0.2, 0.05), "dark", 0.008, 1)
	for k in range(12):
		slot(m, f"hole.{k}", face, np.radians(12 + 30 * k), bare - 0.3, r + 0.01, (0.075, 0.075), "dark", 0.008)


def slot(m, name, face, a, along, r, size, finish, proud=0.012, steps=3):
	# An oval laid on a round body, or on one whose radius r gives along its axis: half its size across and along, so far along
	w, h = size
	if callable(r):
		girth, r = r, r(along)
		slope = (girth(along + h) - girth(along - h)) / (2 * h)
	else:
		slope = 0.0
	spot = r * (np.cos(a) * face.across + np.sin(a) * face.up) + face.normal * along + face.middle
	out = np.cos(a) * face.across + np.sin(a) * face.up
	seat = kit.Face(spot, np.cross(face.normal, out), face.normal)
	flat = kit.rectangle(2 * w, 2 * h, min(w, h) * 0.98, steps)
	ring = lambda up: np.array([spot + seat.up * v + out * v * slope + (np.cos(u / r) - 1) * r * out + np.sin(u / r) * r * seat.across + out * up for u, v in flat])
	m.loft("body", f"{name}.edge", np.array([ring(-0.03), ring(proud)]), finish, closed=True, smooth=False)
	m.flatted("body", f"{name}.top", ring(proud), finish, spot - out * 1000)


def window(m, name, face, a, along, girth, size, finish, proud):
	# A square cornered patch following a round body: half its size across and along
	w, h = size
	crease = P["nozzle"]["wide"] - along      # where the cone under it starts
	steps, rings = [crease] if abs(crease) < h - 0.02 else [], []
	for u in np.linspace(-w, w, 5) / girth(along):
		out = np.cos(a + u) * face.across + np.sin(a + u) * face.up
		rings.append([face.middle + face.normal * (along + v) + out * (girth(along + v) + lift) for v, lift in ((-h, -0.04), (-h, proud), *((v, proud) for v in steps), (h, proud), (h, -0.04))])
	rings = np.array(rings)
	m.loft("body", f"{name}.edge", rings, finish, closed=True, smooth=False)
	for ring, end in ((rings[0], "near"), (rings[-1], "far")):
		m.cap("body", f"{name}.{end}", ring, finish, rings.mean((0, 1)))


def tube(m):
	# From the nozzle back to the elbow, round it, and down the long tube to the stub that enters the foot
	t = P["tube"]
	fore, thick, thin, stub = (t[k] for k in ("fore", "thick", "thin", "stub"))
	face = standing(ELBOW, AHEAD)
	begin, end = t["bend"]
	m.turned("body", "arm", face, 0, 0, [(fore, begin - 0.02), (fore, P["nozzle"]["collar"] - 1.45)], "rack", 40, smooth=True)
	line = bent(ELBOW + AHEAD * begin, -AHEAD, ELBOW + BACK * end, BACK, (begin * t["tight"], end * t["tight"]), 11)
	m.tube("body", "elbow", line, np.linspace(fore, t["elbow"], len(line)), "rack", 40, ends=False)
	down = standing(ELBOW, BACK)
	clamp(m, "clamp.fore", down, t["clamps"][0], thick)
	a, b, c, d = t["steps"]
	low = t["clamps"][1]
	m.turned("body", "sleeve", down, 0, 0, [(thick, t["clamps"][0][0] + 0.3), (thick, a), (thick - 0.02, a + 0.12), (thin + 0.02, b - 0.12), (thin, b), (thin, c), (thin + 0.02, c + 0.12), (thick - 0.02, d - 0.12), (thick, d), (thick, low[0] + 0.3)], "rack", 40)
	clamp(m, "clamp.aft", down, low, thick)
	m.turned("body", "ring", down, 0, 0, [(thick + 0.02, low[1] - 0.05), (thick + 0.02, low[1] + 0.2), (thick - 0.08, low[1] + 0.22), (thick - 0.08, t["mouth"] + 0.1)], "steel", 40, smooth=False)
	m.turned("body", "mouth", down, 0, 0, [(thick - 0.12, t["mouth"]), (stub - 0.06, t["mouth"]), (stub, t["mouth"] + 0.07), (stub, t["ends"] + 0.02)], "rack", 40, smooth=False)
	# the milled pockets behind the clamp and the index line between them, on both sides
	for word, turn in (("port", 1), ("starboard", -1)):
		for k, a in enumerate(t["pockets"]):
			slot(m, f"pocket.{word}.{k}", down, np.radians(90 - turn * a), t["mouth"] + 0.72, stub, (0.27, 0.5), "shade", 0.008, 4)
		slot(m, f"index.{word}", down, np.radians(90 - turn * np.mean(t["pockets"])), t["mouth"] + 0.45, stub, (0.05, 0.6), "black", 0.02, 2)


def clamp(m, name, face, ends, radius):
	# A clamp round a joint: a band of eight flats, each with its screw
	low, high = ends
	r = radius + P["tube"]["band"]
	flats = kit.circle(r / np.cos(np.pi / 8), 8, np.pi / 8)
	small = kit.circle((r - 0.09) / np.cos(np.pi / 8), 8, np.pi / 8)
	rings = [face.ring(small, low), face.ring(flats, low + 0.1), face.ring(flats, high - 0.1), face.ring(small, high)]
	m.loft("body", f"{name}.edge", np.array(rings), "bright", closed=True, smooth=False)
	middle = face.at(0, 0, (low + high) / 2)
	m.cap("body", f"{name}.near", rings[0], "bright", middle)
	m.cap("body", f"{name}.far", rings[-1], "bright", middle)
	for k in range(8):
		a = np.radians(45 * k)
		out = np.cos(a) * face.across + np.sin(a) * face.up
		seat = kit.Face(face.at(0, 0, (low + high) / 2) + out * r, np.cross(face.normal, out), face.normal)
		m.solid("body", f"{name}.screw.{k}", seat, kit.circle(0.1, 10), -0.03, 0.012, "dark")


def plug(m):
	# Under the stub, the plug that fills the receptacle's socket: its body, the castellated collar and its steel end
	q, t = P["plug"], P["tube"]
	face = standing(SOCKET, -INTO)
	a, b = q["body"]
	c, d = q["collar"]
	e, f = q["end"]
	m.turned("body", "plug", face, 0, 0, [(q["wide"][1], c - 0.02), (q["wide"][1], d - 0.05), (q["wide"][0], a), (q["wide"][0], b - 0.9), (q["neck"], b - 0.3), (q["neck"], b + q["neck"] * 0.4), (q["neck"] * 0.86, b + q["neck"] * 0.8), (q["neck"] * 0.5, b + q["neck"] * 1.05)], "rack", 32, smooth=False)
	m.turned("body", "plug.end", face, 0, 0, [(q["wide"][2], e), (q["wide"][2], f), (q["wide"][2] + 0.05, f + 0.02), (q["wide"][1] - 0.1, f + 0.1), (q["wide"][1] - 0.1, c)], "steel", 32, smooth=False)
	back = kit.Face(SOCKET, -face.across, face.up)
	m.flat("body", "plug.face", back, kit.circle(q["wide"][2], 32), -e, "steel")
	for k in range(8):
		slot(m, f"tooth.{k}", face, np.radians(45 * k), (c + d) / 2, q["wide"][1], (0.32, 0.3), "dark", 0.02)


def outline():
	# A side plate's outline as [(station, waterline)]: from the foot of its front edge up it, back along its top, down round its tail
	# and forward along the skin
	s = P["plate"]
	low, top, tail = (np.array(s[k], float) for k in ("low", "top", "tail"))
	way = unit(top - low)
	back = np.array([way[1], -way[0]]) * (s["front"] - 0.06)      # it stands behind the front plate, its edge let into it
	first = low + back
	corner = first[0] + way[0] / way[1] * (top[1] - first[1]), top[1]
	arc = np.linspace(0, np.pi / 2, 7)
	r = s["round"]
	turned = [(tail[0] - r + r * np.sin(a), tail[1] - r + r * np.cos(a)) for a in arc]
	heel = s["heel"]
	hollow = [(heel[0] - (heel[0] - tail[0]) * np.cos(a), heel[1] + (turned[-1][1] - heel[1]) * (1 - np.sin(a))) for a in np.linspace(0.15, np.pi / 2, 6)]
	run = np.linspace(heel[0], first[0] + 0.35, 16)
	under = [(x, skin(x) + s["over"]) for x in run]
	return [tuple(first), tuple(corner), *turned, *hollow, *under]


def split(points, station):
	# An outline cut in two along a station: (what lies ahead of it, what lies behind it)
	out = []
	for keep in (lambda x: x <= station, lambda x: x >= station):
		ring = []
		for (a, b), (c, d) in zip(points, points[1:] + points[:1]):
			if keep(a):
				ring.append((a, b))
			if (a - station) * (c - station) < 0:
				ring.append((station, b + (d - b) * (station - a) / (c - a)))
		out.append(ring)
	return out


def wall(m, side):
	# One side plate, with the cup its through bolt sits in
	s, c = P["plate"], P["bolt"]
	word = "starboard" if side > 0 else "port"
	at, level = c["at"]
	r = c["cup"]
	outward = unit(np.cross([1, side * s["widens"], 0], [0, -side * s["leans"], 1]))
	outward = outward * side * np.sign(outward[1])
	place = lambda x, z, deep=0.0: own((x, side * half(x, z), z)) - outward * deep
	arc = np.linspace(-np.pi / 2, np.pi / 2, 11)
	for name, ring, way in zip(("fore", "aft"), split(outline(), at), (-1, 1)):
		on = [k for k, (x, _) in enumerate(ring) if abs(x - at) < 1e-9]
		last = on[0] if on[1] == on[0] + 1 else on[1]      # the cut runs from here to the next
		ring = ring[last + 1 :] + ring[: last + 1]
		rise = 1 if ring[-1][1] < level else -1      # up the cut or down it, round the cup's edge on the way
		ring += [(at + way * r * np.cos(a), level + rise * r * np.sin(a)) for a in arc]
		near = np.array([place(x, z) for x, z in ring])
		far = np.array([place(x, z, s["thick"]) for x, z in ring])
		m.prism("body", f"wall.{word}.{name}", near, far, "rack")
	face = kit.Face(place(at, level), [-side, 0, 0], unit(np.array([0, -side * s["leans"], 1])))
	face = face if face.normal[1] * side > 0 else kit.Face(place(at, level), [side, 0, 0], [0, -side * s["leans"], 1])
	m.loft("body", f"cup.{word}", np.array([face.ring(kit.circle(r + 0.03, 24), -s["thick"] + 0.02), face.ring(kit.circle(r + 0.03, 24), -c["deep"])]), "rack", closed=True, inside=face.at(0, 0, -0.3), inward=True, smooth=True)
	m.flat("body", f"cup.{word}.floor", face, kit.circle(r + 0.03, 24), -c["deep"], "rack")
	behind = kit.Face(face.middle, -face.across, face.up)
	m.turned("body", f"cup.{word}.back", behind, 0, 0, [(r + 0.15, s["thick"] - 0.04), (r + 0.15, c["deep"] + 0.06), (r + 0.07, c["deep"] + 0.14)], "rack", 24, smooth=False)
	m.turned("body", f"bolt.{word}", face, 0, 0, [(c["head"][0], -c["deep"]), (c["head"][0], -0.16), (c["head"][0] - 0.08, -0.08), (c["head"][1] + 0.02, -0.07)], "brass", 24, smooth=False)
	m.solid("body", f"bolt.{word}.head", face, kit.circle(c["head"][1], 12), -0.1, c["proud"], "brass", bevel=0.05)
	# a ledge inside its top edge, which the lid lies on
	a, b = s["ledge"]
	top = lambda x: np.interp(x, [s["top"][0], s["tail"][0]], [s["top"][1], s["tail"][1]])
	rings = []
	for x in (a, b):
		z = top(x)
		inner = half(x, z) - s["thick"] * 1.1
		rings.append([own((x, side * u, z + v)) for u, v in ((inner + 0.05, -0.02), (inner - s["shelf"], -0.02), (inner - s["shelf"], -0.2), (inner + 0.05, -0.2))])
	m.prism("body", f"ledge.{word}", rings[0], rings[1], "rack")


def front(m):
	# The sloping front plate, notched for the tube, its two rows of screws, and the bridge behind its top
	s = P["plate"]
	low, top = np.array(s["low"], float), np.array(s["top"], float)
	long = np.linalg.norm(top - low)
	way = (top - low) / long
	face = kit.Face(own((low[0], 0, low[1])), (0, -1, 0), (way[0], 0, way[1]))
	w0, w1 = half(*low), half(*top)
	n = s["notch"]
	edge = lambda t: w0 + (w1 - w0) * t
	shape = [(-w0, 0), (w0, 0), (w1, long), (w1 - n["strip"], long), (n["half"], n["from"] * long), (-n["half"], n["from"] * long), (-w1 + n["strip"], long), (-w1, long)]
	m.plate("body", "front", face, shape, -s["front"], 0.0, "rack")
	g = n["saddle"]
	inner = lambda t: n["half"] + (w1 - n["strip"] - n["half"]) * (t - n["from"]) / (1 - n["from"])
	saddle = [(-inner(g) - 0.1, g * long), (inner(g) + 0.1, g * long), (inner(1) + 0.1, long), (-inner(1) - 0.1, long)]
	m.plate("body", "saddle", face, saddle, -s["front"] - 0.05, -0.12, "rack")
	for side, word in ((-1, "starboard"), (1, "port")):
		for k, t in enumerate(np.linspace(*s["screws"][:2], int(s["screws"][2]))):
			m.turned("body", f"screw.{word}.{k}", face, side * (edge(t) - s["screws"][3]), t * long, [(0.12, -0.02), (0.12, 0.012), (0.1, 0.022)], "arm", 12, smooth=False)
	x, z = top
	b = n["bridge"]
	u = half(x + b / 2, z) - s["thick"]
	m.box("body", "bridge", own((x + b / 2 + 0.1, 0, z - 0.13)), (b / 2, u, 0.12), "rack")


def lid(m):
	# The raised plate over its aft half, its ends bevelled
	s, q = P["plate"], P["lid"]
	top = lambda x: np.interp(x, [s["top"][0], s["tail"][0]], [s["top"][1], s["tail"][1]])
	a, b = q["from"], q["to"]
	corners = lambda out, lift: np.array([own((x, u * (half(x, top(x)) - s["thick"] * 0.2 - out), top(x) + lift)) for x, u in ((a + out, -1), (a + out, 1), (b - out, 1), (b - out, -1))])
	m.prism("body", "lid", corners(0, 0.0), corners(0, q["high"] - 0.05), "rack", (corners(0.05, -q["deep"]), corners(0.12, q["high"])))
	slope = unit([s["tail"][0] - s["top"][0], 0, s["tail"][1] - s["top"][1]])
	for side, word in ((-1, "starboard"), (1, "port")):
		for k, x in enumerate(np.linspace(a + 0.8, b - 0.8, 5)):
			spot = kit.Face(own((x, -side * (half(x, top(x)) - 0.6), top(x) + q["high"])), (0, -1, 0), slope)
			m.turned("body", f"lid.screw.{word}.{k}", spot, 0, 0, [(0.12, -0.02), (0.12, 0.012), (0.1, 0.022)], "arm", 12, smooth=False)


def foot(m, side):
	# The lugs it is bolted down by, fore and aft of the receptacle: a round ended foot on the skin, a bolt and its washer, and ahead the
	# hollowed leg that carries the front plate
	word = "starboard" if side > 0 else "port"
	f, s = P["foot"], P["plate"]
	for name, spec, way in (("fore", f["fore"], 1), ("aft", f["aft"], -1)):
		x, y = spec["at"]
		rise = (skin(x + 1) - skin(x - 1)) / 2
		face = kit.Face(own((x, side * y, skin(x, y))), (1, 0, rise), (0, side, -P["skin"]["falls"]))
		if face.normal[2] < 0:
			face = kit.Face(face.middle, face.across, -face.up)
		r, long = f["round"], spec["long"]
		arc = np.linspace(np.pi / 2, 3 * np.pi / 2, 11)
		plan = [(r * np.cos(a), r * np.sin(a)) for a in arc] + [(long, -r), (long, r)]
		plan = np.array(plan) * [way, 1]
		plan = plan if (plan[:, 0] * np.roll(plan[:, 1], -1) - np.roll(plan[:, 0], -1) * plan[:, 1]).sum() > 0 else plan[::-1]
		m.solid("body", f"lug.{word}.{name}", face, plan, -0.06, spec["thick"], "rack", bevel=0.04, foot=True)
		m.bolt("body", f"lug.{word}.{name}.bolt", face.moved(0, 0, spec["thick"]), 0.27, 0.24, "steel", washer=0.6, sides=12, thread=0.2)
		m.solid("body", f"lug.{word}.{name}.stripe", face.moved(0.24, 0.1, spec["thick"] + 0.05), kit.rectangle(0.5, 0.09), 0.0, 0.05, "flag")
	low = np.array(s["low"], float)
	x = f["fore"]["at"][0]
	a, b = x + 0.7, low[0] + 0.45
	base = skin(a) + f["fore"]["thick"] - 0.06
	hollow = [(a + (b - 0.55 - a) * np.sin(t), low[1] - 0.12 - (low[1] - 0.12 - base) * np.cos(t)) for t in np.linspace(0, np.pi / 2, 8)]
	shape = [*hollow, (b + 0.5, low[1] - 0.12), (b + 0.5, skin(b + 0.5) + 0.04), (a, skin(a) + 0.04)]
	rings = [np.array([own((u, side * (half(u, v) - 0.02 - d), v)) for u, v in shape]) for d in (0.0, f["wide"])]
	m.prism("body", f"leg.{word}", rings[0], rings[1], "rack")


# --- what the game reads ---------------------------------------------------------------
ABOUT = "in the aircraft's middle plane over its open receptacle: `seat` is the aircraft's station and waterline there, in inches; stations are inches aft of it"


def gravity(kind):
	return 0.0


def points(kind, place, turned):
	tip = ELBOW + AHEAD * P["nozzle"]["tip"]
	return {
		"seat": list(P["origin"]), "mount": place((0, 0, 0)), "gravity": place(own(P["gravity"]["at"])),
		"nozzle": {"tip": place(tip), "forward": turned(AHEAD), "diameter": round(2 * P["nozzle"]["radius"] * INCH, 5)},
	}
