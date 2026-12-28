# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-35's wings, tailplanes, fins and booms as closed rings of points,
# starboard side, in the facts' frame (metres aft of the nose tip, up, out),
# from facts.json. A ring runs along the upper (or outer) face from front to
# back, round the back, and along the lower one to the front, so a loft through
# the rings is the solid. numpy only.
import functools

import numpy as np

import airframe
from airframe import FACTS, WING, aerofoil, curved, leading, trailing, wing

GAP = 0.004        # round each hinge's drum
BESIDE = 0.012     # how far behind the flap's hinge line the outer wing's tab begins
BLUNT = 0.002      # half a trailing edge's thickness
TIP = WING["tip"]
SLAT, FLAP, AILERON = WING["slat_hinge"], WING["flap_hinge"], WING["aileron_hinge"]
FOLD, TAB = WING["fold"], WING["tab"]


def bent(points):
	# Straight between (aft, out) knots, carried on past the ends: aft by out
	p = np.array(points, float)

	def at(y):
		y = np.asarray(y, float)
		out = np.interp(y, p[:, 1], p[:, 0])
		for a, b, side in ((p[0], p[1], y < p[0, 1]), (p[-1], p[-2], y > p[-1, 1])):
			out = np.where(side, a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]), out)
		return out

	return at


slat_hinge, flap_hinge, aileron_hinge = bent(SLAT), bent(FLAP), bent(AILERON)
_side = [curved(airframe.BODY["cowl"]["edge"]["at"], k) for k in (1, 2)]


def side(s):
	# How far out the body's edge stands: where the wing grows from it
	return _side[0](s)


def off(s, y, a, b):
	# How far points lie inboard of the line from a to b, (aft, out) each
	a, b = np.asarray(a, float), np.asarray(b, float)
	d = (b - a) / np.linalg.norm(b - a)
	return np.abs(d[1] * (s - a[0]) - d[0] * (y - a[1]))


def height(s, y):
	# The wing's middle and half thickness: its trailing edge left a little blunt, its tip's edges drawn down to one
	s, y = np.broadcast_arrays(np.asarray(s, float), np.asarray(y, float))
	middle, half = wing(s, y)
	edge = np.minimum(off(s, y, TIP["front"], TIP["outer"]), off(s, y, TIP["outer"], TIP["aft"]))
	edge = np.where(y > 5.7, edge, 9.0)
	half = half * (1 - np.exp(-edge / 0.05))
	return middle, np.maximum(half, BLUNT)


def drum(s, y):
	# The radius of a hinge's drum: half the wing's thickness there
	return float(height(s, y)[1])


def swept(line, y, thin=True):
	# How much longer a drum is cut along the jet than square to its hinge, which leans back: round about its own axis, its
	# section here is an ellipse. At the wing's very tip, where the drum is thinner than its clearance is wide, a circle does
	long = float(np.hypot(1, (line(y + 0.01) - line(y - 0.01)) / 0.02))
	return 1 + (long - 1) * float(np.clip((drum(float(line(y)), y) - 0.006) / 0.012, 0, 1)) if thin else long


def reach(r):
	# How far from a hinge its cove's lips stand, square to it, where the drum's clearance meets the skin
	return np.sqrt((r + GAP) ** 2 - r**2)


def arc(centre, radius, first, last, count, long=1.0):
	# Points round a hinge in a section's plane: angles from aft towards up, (aft, up); long: `swept`
	t = np.linspace(first, last, count)
	return np.stack([centre[0] + radius * long * np.cos(t), centre[1] + radius * np.sin(t)], -1)


def lips(y, back):
	# Where the fixed wing starts and ends at a place out, between its hinges' coves: (lips, hinges, radii)
	hinges = [float(slat_hinge(y)), float(back(y))]
	r = [drum(h, y) for h in hinges]
	return (hinges[0] + reach(r[0]) * swept(slat_hinge, y), hinges[1] - reach(r[1]) * swept(back, y)), hinges, r


ROOT_LIPS = lips(WING["inner"], flap_hinge)[0]


def rooted():
	# The stations the body and the wing's root share: its nose, from where the body's edge meets the wing's, and its box
	front = WING["leading"][0][0]
	for _ in range(20):
		front = float(leading(side(front)))
	return front + (ROOT_LIPS[0] - front) * np.linspace(0, 1, 13) ** 2.2, np.linspace(*ROOT_LIPS, 45)


def ring(s, y, fore, aft):
	# A ring from its upper and lower faces at stations s, places out y, and the points that close its front and back
	m, h = height(s, y)
	y = np.broadcast_to(y, s.shape)
	upper, lower = np.stack([s, m + h, y], -1), np.stack([s, m - h, y], -1)
	return np.concatenate([upper, aft, lower[::-1], fore])


def cove(line, y, lip, back):
	# The hollow a drum turns in, from the upper lip round to the lower (back: at the wing's rear), or the other way
	hinge, long = float(line(y)), swept(line, y)
	middle, r = float(height(hinge, y)[0]), drum(hinge, y)
	wide = np.arctan2(float(height(lip, y)[1]), abs(lip - hinge) / long)
	turn = (np.pi - wide, np.pi + wide) if back else (-wide, wide)
	p = arc((hinge, middle), r + GAP, *turn, 11 if back else 25, long)[1:-1]
	return np.concatenate([p, np.full((len(p), 1), y)], 1)


def fixed(stops, back, count=45):
	# The wing between its hinged edges at places out: [(y, whole nose, whole back)]: closed rings. back(y) is the hinge
	# line behind, or with a whole back the edge itself, `tail_edge` or the one given. The first ring may follow the body's side
	out = []
	root = rooted()[0]
	front = (root - root[0]) / np.ptp(root)
	for y, nose, tail, along in stops:
		(first, last), hinges, r = lips(y, back)
		if tail:
			last = float((tail if callable(tail) else tail_edge)(y))
		box = np.linspace(first, last, count)
		lateral = side(box) if along else np.full(count, y)
		if nose:
			t = root if along else float(leading(y)) + (first - float(leading(y))) * front
			o = side(t) if along else np.full(len(t), y)
			m, h = height(t, o)
			h = h.copy()
			h[0] = 0
			fore = np.concatenate([np.stack([t, m - h, o], -1)[::-1][1:], np.stack([t, m + h, o], -1)[1:-1]])
		else:
			fore = cove(slat_hinge, y, first, False)
		if tail:
			m, h = (float(v) for v in height(last, y))
			aft = np.stack([np.full(9, last), np.linspace(m + h, m - h, 11)[1:-1], np.full(9, y)], -1)
		else:
			aft = cove(back, y, last, True)
			if along:
				aft[:, 2] = side(aft[:, 0])
		out.append(ring(box, lateral, fore, aft))
	return np.array(out)


def tail_edge(y):
	# The wing's back edge out past the ailerons, the tip's slanting cut included
	a, b = np.array(TIP["outer"]), np.array(TIP["aft"])
	return np.minimum(trailing(y), a[0] + (b[0] - a[0]) * (np.asarray(y, float) - a[1]) / (b[1] - a[1]))


def beside(y):
	# The inner wing's back edge past the flap's end, a fine seam ahead of the outer wing's tab (p23: a line under a pixel, 6 mm, wide)
	return flap_hinge(y) + BESIDE - GAP


def inner():
	# The wing inboard of the fold: hollowed for the flap as far as it goes, then square to the tab behind
	a, b = WING["slat_ends"][:2]
	start = WING["inner"]
	places = [(start, True, False, True), (start + 0.05, True, False, False), (a, True, False, False)]
	return fixed(places + [(y, False, False, False) for y in np.linspace(a, TAB, 14)] + [(y, False, beside, False) for y in np.linspace(TAB + 0.003, FOLD - 0.002, 4)], flap_hinge)


def heel():
	# The body's side behind the hollow at the wing's root, which the wing leaves open there: rows from the hollow's edge aft
	# to where the body's own skin begins, starboard
	y, last = WING["inner"], rooted()[1][-1]
	m, h = (float(v) for v in height(last, y))
	edge = np.concatenate([[[last, m + h, y]], cove(flap_hinge, y, last, True), [[last, m - h, y]]])
	rows = np.stack([edge, edge], 0)
	rows[1, :, 0] = last
	rows[..., 2] = side(rows[..., 0])
	return rows


def outer():
	# The wing outboard of the fold: from its front corner to the aileron's end, and the tip behind and beyond it
	stop, end = WING["aileron_ends"][1], WING["slat_ends"][2]
	some = fixed([(y, False, False, False) for y in np.linspace(FOLD + 0.002, stop, 11)], aileron_hinge)
	tip = fixed([(y, False, True, False) for y in np.concatenate([np.linspace(stop, TIP["aft"][1], 3), np.linspace(TIP["aft"][1], end - 0.012, 9)[1:]])], aileron_hinge)
	return some, tip


def tab():
	# The piece of the outer wing inboard of the fold's line, between the flap's end and the aileron
	out = []
	for y in np.linspace(TAB + 0.004, FOLD + 0.002, 4):
		first = float(flap_hinge(y)) + BESIDE
		hinge = float(aileron_hinge(y))
		last = hinge - reach(drum(hinge, y)) * swept(aileron_hinge, y)
		s = np.linspace(first, last, 7)
		m, h = (float(v) for v in height(first, y))
		fore = np.stack([np.full(3, first), np.linspace(m - h, m + h, 5)[1:-1], np.full(3, y)], -1)
		out.append(ring(s, y, fore, cove(aileron_hinge, y, last, True)))
	return np.array(out)


def slat(inner, outer, count):
	x = np.linspace(0, 1, 16) ** 2.0
	rings = []
	for y in np.linspace(inner, outer, count):
		hinge = float(slat_hinge(y))
		s = float(leading(y)) + (hinge - float(leading(y))) * x
		m, h = height(s, y)
		h = h.copy()
		h[0] = 0
		upper, lower = np.stack([s, m + h], -1), np.stack([s, m - h], -1)
		back = arc((hinge, float(height(hinge, y)[0])), drum(hinge, y), 0.5 * np.pi, -0.5 * np.pi, 13, swept(slat_hinge, y))[1:-1]
		p = np.concatenate([upper, back, lower[::-1][:-1]])
		rings.append(np.stack([p[:, 0], p[:, 1], np.full(len(p), y)], -1))
	return np.array(rings)


def flap(line, inner, outer, count, corner=None):
	# A panel behind a hinge line between two places out: a drum at its front, its trailing edge. corner: the (aft, out)
	# points its inner end is cut to
	t = np.linspace(0, 1, 22)
	rings = []
	for u in np.linspace(0, 1, count):
		def place(s):
			start = np.interp(s, [p[0] for p in corner], [p[1] for p in corner]) if corner else inner
			return start + (outer - start) * u

		y0 = float(place(0.0))
		hinge = float(line(y0))
		r = drum(hinge, y0)
		end = float(trailing(y0))
		for _ in range(20):   # where this line across the span meets the trailing edge
			end = float(trailing(place(end)))
		s = hinge + (end - hinge) * t
		o = np.broadcast_to(place(s), s.shape)
		m, h = height(s, o)
		upper, lower = np.stack([s, m + h, o], -1), np.stack([s, m - h, o], -1)
		nose = arc((hinge, float(height(hinge, y0)[0])), r, 1.5 * np.pi, 0.5 * np.pi, 13, swept(line, y0))[1:-1]
		rings.append(np.concatenate([upper, lower[::-1], np.concatenate([nose, np.full((len(nose), 1), y0)], 1)]))
	return np.array(rings)


def blister():
	# The aileron actuator's fairing under the wing: two halves, parted at the aileron's hinge
	b = WING["blister"]
	fore, aft, middle = (np.array(b[k], float) for k in ("fore", "aft", "middle"))
	hinge = float(aileron_hinge(middle[1]))
	halves = []
	for first, last in ((fore[0], hinge - 0.012), (hinge + 0.012, aft[0])):
		rings = []
		for s in np.linspace(first, last, 17):
			u = (s - fore[0]) / (aft[0] - fore[0])
			o = fore[1] + (aft[1] - fore[1]) * u
			swell = np.sin(np.pi * np.clip(u, 0, 1) ** 0.92) ** 0.8 if 0 < u < 1 else 0.0
			wide, deep = max(b["half"] * swell, 0.012), max(0.13 * swell, 0.006)
			t = np.linspace(0, np.pi, 19)
			y = o + wide * np.cos(t)
			m, h = height(np.full(19, s), y)
			under = np.stack([np.full(19, s), m - h + 0.004 - deep * np.sin(t) ** 1.35, y], -1)
			top = np.stack([np.full(19, s), m, y], -1)[::-1]
			rings.append(np.concatenate([under, top]))
		halves.append(np.array(rings))
	return halves


# --- the flat tails: each a plane with a section along it ---------------------------------------------------------
class Panel:
	# A flat surface in its own plane: s aft and v across it (from the foot out); thickness as a share of the chord its
	# leading and trailing lines hold at a place across
	def __init__(self, points, thick, crest=0.42):
		p = np.asarray(points, float)
		self.middle = p.mean(0)
		n = np.linalg.svd(p - self.middle)[2][2]
		self.normal = n * np.sign(n[2] if abs(n[2]) > abs(n[1]) else n[1])     # out, or up
		self.across = np.cross(self.normal, [1.0, 0, 0])
		self.across /= np.linalg.norm(self.across)
		self.across *= np.sign(self.across @ [0, 1, 1])
		self.ahead = np.cross(self.across, self.normal)
		self.ahead *= np.sign(self.ahead[0])                                     # aft, in the plane
		self.thick, self.crest = thick, crest

	def flat(self, point):
		d = np.asarray(point, float) - self.middle
		return np.stack([d @ self.ahead, d @ self.across], -1)

	def place(self, s, v, off):
		s, v, off = np.broadcast_arrays(*(np.asarray(x, float) for x in (s, v, off)))
		return self.middle + s[..., None] * self.ahead + v[..., None] * self.across + off[..., None] * self.normal

	def half(self, s, v, lead, trail):
		# Half its thickness at places in its plane
		chord = trail - lead
		return np.maximum(aerofoil(np.clip((s - lead) / chord, 0, 1)) * self.thick * chord / 2, BLUNT)

	def rings(self, stops, count=19):
		# stops: (v, front, back, leading, trailing) in the plane: a ring at v from front to back whose section is the one
		# the chord from leading to trailing holds there. Round at a front that is the leading edge, flat at one that is not
		out = []
		x = (1 - np.cos(np.linspace(0, np.pi, count))) / 2
		for v, front, back, lead, trail in stops:
			s = front + (back - front) * x
			h = self.half(s, v, lead, trail)
			if front - lead < 1e-6:
				h[0] = 0
			ring = [self.place(s, v, h), self.place(s, v, -h)[::-1]]
			out.append(np.concatenate(ring if h[0] > 0 else [ring[0], ring[1][:-1], self.place(s[:1], v, -np.zeros(1) - 1e-5)]))
		return np.array(out)


def between(a, b, v):
	# The line through two (aft, across) points at a place across
	return a[0] + (b[0] - a[0]) * (v - a[1]) / (b[1] - a[1])


def tailplane():
	c = FACTS["tailplane"]
	names = ("root_front", "tip_front", "tip_outer", "tip_aft", "root_aft")
	panel = Panel([c[k] for k in names], c["thickness"])
	a, t, o, r, b = (panel.flat(c[k]) for k in names)
	end = (t[1] + o[1]) / 2
	stops = []
	root = max(a[1], b[1])
	for v in np.concatenate([np.linspace(root, r[1], 14), np.linspace(r[1], end, 6)[1:]]):
		lead, trail = between(a, t, v), between(b, r, v)
		stops.append((v, lead, trail if v <= r[1] else r[0] + (o[0] - r[0]) * (v - r[1]) / (end - r[1]), lead, trail))
	return panel.rings(stops), panel


def fin():
	# (the fixed fin's rings, the rudder's, the stub's below the rudder, their plane): the fin ahead of the rudder's hinge,
	# whole above the rudder
	f = FACTS["fin"]
	names = ("root_front", "tip_front", "tip_aft", "tip_low", "rudder_top", "rudder_bottom", "root_aft")
	panel = Panel([f[k] for k in names], f["thickness"])
	front, tip, high, low, top, bottom, root = (panel.flat(f[k]) for k in names)
	stub, foot, heel = (panel.flat(f[k]) for k in ("stub_aft", "rudder_foot", "rudder_heel"))
	lead, hinge = lambda v: between(front, tip, v), lambda v: between(bottom, top, v)
	trail = lambda v: between(heel, low, v)
	end = (tip[1] + high[1]) / 2
	split = (top[1] + low[1]) / 2
	base = front[1] - 0.10                     # its foot stands in the boom
	r = lambda v: float(panel.half(np.array([hinge(v)]), v, lead(v), trail(v))[0])
	long = swept(hinge, (bottom[1] + top[1]) / 2, False)
	blades, x = [], (1 - np.cos(np.linspace(0, np.pi, 23))) / 2
	for v in np.concatenate([[base], np.linspace(front[1], bottom[1], 5), np.linspace(bottom[1], split - GAP, 12)[1:]]):
		s0, s1 = lead(v), hinge(v) - reach(r(v)) * long
		s = s0 + (s1 - s0) * x
		h = panel.half(s, v, lead(v), trail(v))
		h[0] = 0
		wide = np.arctan2(h[-1], (hinge(v) - s1) / long)
		t = np.linspace(np.pi - wide, np.pi + wide, 11)[1:-1]
		back = panel.place(hinge(v) + (r(v) + GAP) * long * np.cos(t), v, (r(v) + GAP) * np.sin(t))
		blades.append(np.concatenate([panel.place(s, v, h), back, panel.place(s, v, -h)[::-1][:-1]]))
	cap = []
	for v in np.concatenate([[split - GAP], np.linspace(split, end, 5)]):
		back = low[0] + (high[0] - low[0]) * np.clip((v - split) / (end - split), 0, 1)
		cap.append((v, lead(v), back, lead(v), max(trail(v), back)))
	below = []
	for v in np.linspace(base, foot[1] - 0.004, 5):
		start = hinge(v) - 0.03
		below.append((v, start, between(root, stub, v), lead(v), trail(v)))
	rudder = []
	for v in np.linspace(bottom[1], split - GAP * 2.5, 13):
		s = hinge(v) + (trail(v) - hinge(v)) * np.linspace(0, 1, 16)
		h = panel.half(s, v, lead(v), trail(v))
		t = np.linspace(1.5 * np.pi, 0.5 * np.pi, 13)[1:-1]
		nose = panel.place(hinge(v) + h[0] * long * np.cos(t), v, h[0] * np.sin(t))
		rudder.append(np.concatenate([panel.place(s, v, h), panel.place(s, v, -h)[::-1], nose]))
	return np.array(blades), panel.rings(cap), np.array(rudder), panel.rings(below, 9), panel


BOOM = FACTS["boom"]
_boom = {n: [curved(BOOM[n], k) for k in (1, 2, 3)] for n in ("low", "wall", "edge", "chine", "valley")}


@functools.lru_cache(maxsize=1)
def _finned():
	f, panel = FACTS["fin"], fin()[4]
	return panel, {k: panel.flat(f[k]) for k in ("root_front", "tip_front", "rudder_heel", "tip_low")}


def face(s, up, way):
	# How far out the fin's outboard (way 1) or inboard (way -1) face stands at stations and heights; 0 its middle
	panel, p = _finned()
	n, s, up = panel.normal, np.asarray(s, float), np.asarray(up, float)
	out = panel.middle[2] - (n[0] * (s - panel.middle[0]) + n[1] * (up - panel.middle[1])) / n[2]
	at = panel.flat(np.stack(np.broadcast_arrays(s, up, out), -1))
	lead, trail = between(p["root_front"], p["tip_front"], at[..., 1]), between(p["rudder_heel"], p["tip_low"], at[..., 1])
	return out + way * panel.half(at[..., 0], at[..., 1], lead, trail) / n[2]


def boom(stations, split=6, run=3):
	# The tail boom behind the body's last ring: closed rings from the underside's inner corner round the edge over the crest
	s = np.asarray(stations, float)
	c = np.stack([np.stack([f(s) for f in _boom[n]], -1) for n in ("low", "wall", "edge", "chine", "valley")], 1)
	p, r = c[..., :2], np.clip(c[..., 2:], 0, 1)
	before, after = np.roll(p, 1, 1), np.roll(p, -1, 1)
	start, end = p + (before - p) * r / 2, p + (after - p) * r / 2
	out = []
	for k in range(5):
		for t in np.linspace(0, 1, split + 1):
			out.append((1 - t) ** 2 * start[:, k] + 2 * t * (1 - t) * p[:, k] + t * t * end[:, k])
		for t in np.linspace(0, 1, run + 1)[1:-1]:
			out.append(end[:, k] * (1 - t) + start[:, (k + 1) % 5] * t)
	q = np.stack(out, 1)
	return np.stack([np.broadcast_to(s[:, None], q.shape[:-1]), q[..., 1], q[..., 0]], -1)
