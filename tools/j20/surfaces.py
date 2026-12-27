# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-20's wings, canards, fins and booms as closed rings of points, starboard
# side, in the facts' frame (metres aft of the nose tip, up, out), from
# facts.json. A ring runs along the upper (or outer) face from front to back,
# round the back, and along the lower one to the front, so a loft through the
# rings is the solid. numpy only.
import numpy as np

import airframe
from airframe import FACTS, WING, aerofoil, leading, trailing, wing

GAP = 0.004        # round each hinge's drum
BLUNT = 0.002      # half a trailing edge's thickness


def along(points, y):
	# A straight line through two (aft, out) points at places out, carried on past them
	return airframe._line(points, y)


def height(s, y):
	# The wing's middle and half thickness, its trailing edge left a little blunt
	middle, half = wing(s, y)
	return middle, np.maximum(half, BLUNT)


def drum(s, y):
	# The radius of a hinge's drum: half the wing's thickness there
	return float(height(s, y)[1])


def reach(r):
	# How far from a hinge its cove's lips stand, where the drum's clearance meets the skin
	return np.sqrt((r + GAP) ** 2 - r**2)


def arc(centre, radius, first, last, count):
	# Points round a hinge in a section's plane: angles from aft towards up, (aft, up)
	t = np.linspace(first, last, count)
	return np.stack([centre[0] + radius * np.cos(t), centre[1] + radius * np.sin(t)], -1)


SLAT, FLAP = WING["slat_hinge"], WING["flap_hinge"]
ROOT = WING["leading"][0][1]
BREAK = WING["break"]["at"]      # how far out a wing that is shot through parts
LIPS = (float(along(SLAT, ROOT)), float(along(FLAP, ROOT)))
LIPS = (LIPS[0] + reach(drum(LIPS[0], ROOT)), LIPS[1] - reach(drum(LIPS[1], ROOT)))      # the coves' lips at the root


def rooted():
	# The stations the body and the wing's root share: nose and box
	front = WING["leading"][0][0]
	nose = front + (LIPS[0] - front) * np.linspace(0, 1, 13) ** 2.2
	box = np.linspace(*LIPS, 45)
	return nose, box


def beside(stops):
	# Places out along the wing with a ring where it parts and one close on each side, so that both halves' shading meets there
	near = [BREAK - 0.03, BREAK, BREAK + 0.03]
	return sorted([y for y in stops if min(abs(y - n) for n in near) > 0.02] + near)


def slant(y):
	# How far out a place ahead of the slat's lip lies from one at the lip, for each metre between them: as the slat's outer
	# end is cut, eased away to either side of it
	(fore, out), (aft, inner) = WING["slat_end"]["at"]
	return float(np.interp(y, [5.0, WING["slat_ends"][1], WING["tip"]], [0, 1, 0])) * (out - inner) / (aft - fore)


def lip(y):
	hinge = float(along(SLAT, y))
	return hinge + float(reach(drum(hinge, y)))


def ahead(line, y, off=0.0):
	# Where the slanted way ahead from the lip at y meets a line, or stands so far behind it: (aft, out)
	rest, k = float(along(line, 0.0)), slant(y)
	out = (y + k * (lip(y) - rest - off)) / (1 + k * (float(along(line, 1.0)) - rest))
	return np.stack([along(line, out) + off, out], -1)


def nose(y, end, share):
	# The wing's nose along that way, from its edge to end: (aft, out), the height of its middle and half its thickness
	front = ahead(WING["leading"], y)
	p = front + (end - front) * np.asarray(share)[:, None]
	middle, half = height(p[:, 0], p[:, 1])
	half[0] = 0
	return p, middle, half


def round_hinge(y, grown, turns):
	# The slat's drum, or the cove round it, along that way: (aft, up, out)
	at = ahead(SLAT, y)
	r = drum(*at) + grown
	p = ahead(SLAT, y, r * np.cos(turns))
	return np.stack([p[:, 0], height(along(SLAT, p[:, 1]), p[:, 1])[0] + r * np.sin(turns), p[:, 1]], -1)


def fixed():
	# The wing less its slat and flaps, from the body out: closed rings. The nose is whole at both ends of the slat
	first, box = rooted()
	front = (first - first[0]) / (first[-1] - first[0])
	run = (box - box[0]) / (box[-1] - box[0])
	a, b = WING["slat_ends"]
	stops = [(y, True) for y in np.linspace(ROOT, a, 3)] + [(y, False) for y in beside(np.linspace(a, b, 19))] + [(y, True) for y in np.linspace(b, WING["tip"], 5)]
	out = []
	for y, whole in stops:
		hinges = [float(along(line, y)) for line in (SLAT, FLAP)]
		middle = [float(height(h, y)[0]) for h in hinges]
		r = [drum(h, y) for h in hinges]
		lips = hinges[0] + reach(r[0]), hinges[1] - reach(r[1])
		s = lips[0] + (lips[1] - lips[0]) * run
		m, h = height(s, y)
		upper, lower = np.stack([s, m + h], -1), np.stack([s, m - h], -1)
		wide = [np.arctan2(float(np.interp(l, s, h)), abs(l - c)) for l, c in zip(lips, hinges)]
		aft = arc((hinges[1], middle[1]), r[1] + GAP, np.pi - wide[1], np.pi + wide[1], 11)[1:-1]
		if whole:
			p, m, h = nose(y, np.array([lips[0], y]), front)
			fore = np.concatenate([np.stack([p[:, 0], m - h, p[:, 1]], -1)[::-1][1:], np.stack([p[:, 0], m + h, p[:, 1]], -1)[1:-1]])
		else:
			fore = round_hinge(y, GAP, np.linspace(-wide[0], wide[0], 2 * len(front) - 1))[1:-1]
		ring = np.concatenate([upper, aft, lower[::-1]])
		out.append(np.concatenate([np.stack([ring[:, 0], ring[:, 1], np.full(len(ring), y)], -1), fore]))
	return np.array(out)


def tail(inner, outer, count, slant=None):
	# A panel behind the flaps' hinge between two places out: a drum at its front, its trailing edge; slant: (aft, out)
	# points its inner end runs through
	t = np.linspace(0, 1, 22)
	if slant:      # a column on each of its corners
		corners = [(p[0] - slant[0][0]) / (slant[-1][0] - slant[0][0]) for p in slant]
		t = np.unique(np.concatenate([corners, [v for v in t if min(abs(v - c) for c in corners) > 0.02]]))
	rings = []
	for u in np.linspace(0, 1, count):
		def place(s):
			start = np.interp(s, [p[0] for p in slant], [p[1] for p in slant]) if slant else inner
			return start + (outer - start) * u

		y0 = float(place(0.0))
		y = y0
		hinge = float(along(FLAP, y))
		r = drum(hinge, y)
		# where this line across the span meets the trailing edge
		end = float(trailing(y))
		for _ in range(20):
			end = float(trailing(place(end)))
		s = hinge + (end - hinge) * t
		out = np.broadcast_to(place(s), s.shape)
		m, h = height(s, out)
		upper, lower = np.stack([s, m + h, out], -1), np.stack([s, m - h, out], -1)
		nose = arc((hinge, float(height(hinge, y)[0])), r, 1.5 * np.pi, 0.5 * np.pi, 13)[1:-1]
		nose = np.concatenate([nose, np.full((len(nose), 1), y)], 1)
		rings.append(np.concatenate([upper, lower[::-1], nose]))
	return np.array(rings)


def slat():
	# Its rings inboard of where the wing parts, and those outboard
	a, b = WING["slat_ends"]
	x = np.linspace(0, 1, 16) ** 2.0
	rings = []
	lean = slant(b)
	stops = beside(np.linspace(a + GAP, b - GAP * np.hypot(1, lean) / (1 + lean * float(along(SLAT, 1.0) - along(SLAT, 0.0))), 19))
	for y in stops:
		p, m, h = nose(y, ahead(SLAT, y), x)
		upper, lower = np.stack([p[:, 0], m + h, p[:, 1]], -1), np.stack([p[:, 0], m - h, p[:, 1]], -1)
		back = round_hinge(y, 0.0, np.linspace(0.5 * np.pi, -0.5 * np.pi, 13))[1:-1]
		rings.append(np.concatenate([upper, back, lower[::-1][:-1]]))
	k = stops.index(BREAK)
	return np.array(rings[: k + 1]), np.array(rings[k:])


# --- the flat tails: canards, fins and ventral fins, each a plane with a section along it --------------------------
class Panel:
	# A flat surface in its own plane: s aft and v across it (from the foot out), laid between a leading and a trailing
	# line; thickness as a share of the chord the two lines hold there
	def __init__(self, points, thick, crest=0.42):
		p = np.asarray(points, float)
		self.middle = p.mean(0)
		n = np.linalg.svd(p - self.middle)[2][2]
		self.normal = n * np.sign(n[2] if abs(n[2]) > abs(n[1]) else n[1])     # out, or up
		self.across = np.cross(self.normal, [1.0, 0, 0])
		self.across /= np.linalg.norm(self.across)
		self.across *= np.sign(self.across @ (p[-1] - p[0])) or 1
		self.ahead = np.cross(self.across, self.normal)
		self.ahead *= np.sign(self.ahead[0])                                     # aft, in the plane
		self.thick, self.crest = thick, crest

	def flat(self, point):
		# (aft, across) of a point laid on the plane
		d = np.asarray(point, float) - self.middle
		return np.stack([d @ self.ahead, d @ self.across], -1)

	def place(self, s, v, off):
		s, v, off = np.broadcast_arrays(*(np.asarray(x, float) for x in (s, v, off)))
		return self.middle + s[..., None] * self.ahead + v[..., None] * self.across + off[..., None] * self.normal

	def rings(self, stops, count=19, first=None):
		# stops: (v, front, back, leading, trailing) in the plane: a ring at v from front to back whose section is the one
		# the chord from leading to trailing holds there. Round at a front that is the leading edge, flat at one that is not
		out = []
		x = (1 - np.cos(np.linspace(0, np.pi, count))) / 2 if np.ndim(count) == 0 else count
		for v, front, back, lead, trail in stops:
			s = front + (back - front) * x
			chord = trail - lead
			q = np.clip((s - lead) / chord, 0, 1)
			h = np.maximum(aerofoil(q) * self.thick * chord / 2, BLUNT)
			if front - lead < 1e-6:
				h[0] = 0
			ring = [self.place(s, v, h), self.place(s, v, -h)[::-1]]
			out.append(np.concatenate(ring if h[0] > 0 else [ring[0], ring[1][:-1], self.place(s[:1], v, -np.zeros(1) - 1e-5)]))
		return np.array(out)


def between(a, b, v):
	# The line through two (aft, across) points at a place across
	return a[0] + (b[0] - a[0]) * (v - a[1]) / (b[1] - a[1])


def canard():
	c = FACTS["canard"]
	front, aft, tip, cut, rear = (np.array(c[k], float)[[0, 1, 2]] for k in ("root_front", "root_aft", "tip_front", "cut_tip", "cut_rear"))
	panel = Panel([front, aft, rear, cut, tip], c["thickness"])
	a, b, t, u, r = (panel.flat(p) for p in (front, aft, tip, cut, rear))
	foot, end = (a[1] + b[1]) / 2, (t[1] + u[1]) / 2
	stops = []
	for v in np.concatenate([np.linspace(foot, r[1], 14), np.linspace(r[1], end, 5)[1:]]):
		lead, trail = between(a, t, v), between(b, r, v)
		back = trail if v <= r[1] else r[0] + (u[0] - r[0]) * (v - r[1]) / (end - r[1])
		stops.append((v, lead, back, lead, trail))
	return panel.rings(stops), panel


def fin():
	# (the moving fin's rings, the fixed stub's, their plane, the fixed ridge's behind)
	f = FACTS["fin"]
	names = ("root_front", "foot_bend", "root_aft", "cut_lower", "cut_upper", "tip_front")
	panel = Panel([f[k] for k in names], f["thickness"])
	front, bend, aft, low, high, tip = (panel.flat(np.array(f[k], float)) for k in names)
	stub = panel.flat(np.array(f["stub_front"], float))
	foot, end = min(bend[1], aft[1]), (tip[1] + high[1]) / 2
	lead = lambda v: between(front, tip, v)
	trail = lambda v: between(aft, low, v)
	# its foot: what lies ahead of the kink and round it is cut chord by chord, and the rest runs down in columns to the edge
	fore, notch = (np.stack([(q[:, 0] - panel.middle[0]) / panel.ahead[0], q[:, 1] + bend[1]], -1) for q in (np.array(f["foot"][k], float) for k in ("front", "notch")))
	edge = np.concatenate([front[None], fore])
	begin = lambda v: float(np.interp(-v, -edge[:, 1], edge[:, 0]))
	knee = notch[:, 1].max() + 0.026
	top = np.array([begin(knee), *notch[:, 0], trail(knee)])
	low_ = np.array([fore[-1], *notch, aft])
	run = (1 - np.cos(np.linspace(0, np.pi, 19))) / 2
	pins = (top - top[0]) / (top[-1] - top[0])
	run = np.unique(np.concatenate([pins, [x for x in run if abs(x - pins).min() > 0.012]]))
	stops = []
	for v in np.unique(np.concatenate([[knee], fore[fore[:, 1] > knee + 0.004, 1], np.linspace(fore[0, 1], front[1], 4), np.linspace(front[1], low[1], 13), np.linspace(low[1], end, 4)])):
		start = begin(v) if v < front[1] else lead(v)
		back = trail(v) if v <= low[1] else low[0] + (high[0] - low[0]) * (v - low[1]) / (end - low[1])
		stops.append((v, start, back, lead(v), trail(v)))
	upper = panel.rings(stops, run)
	s = top[0] + (top[-1] - top[0]) * run
	below = np.stack([np.interp(s, top, low_[:, 0]), np.interp(s, top, low_[:, 1])], -1)
	skirt = []
	for r in (0.0, 0.5):
		a, v = below[:, 0] + (s - below[:, 0]) * r, below[:, 1] + (knee - below[:, 1]) * r
		if r:
			a[0] = begin(v[0])
		ahead, behind = (np.array([line(x) for x in v]) for line in (lead, trail))
		h = np.maximum(aerofoil(np.clip((a - ahead) / (behind - ahead), 0, 1)) * panel.thick * (behind - ahead) / 2, BLUNT)
		skirt.append(np.concatenate([panel.place(a, v, h), panel.place(a, v, -h)[::-1]]))
	moving = np.concatenate([np.array(skirt), upper])
	fixed = []
	base = foot - 0.12      # the stub's foot stands in the boom
	for v in np.concatenate([[base], np.linspace(foot, front[1] - 0.03, 6)]):
		fore = between(stub, front, v)
		edge = between(bend, front, max(v, foot)) - 0.012
		fixed.append((v, min(fore, edge - 0.01), edge, lead(v), trail(v)))
	# the stub's own leading edge is rounded from its thickness there
	rings = []
	for v, start, back, a, b in fixed:
		s = start + (back - start) * (1 - np.cos(np.linspace(0, np.pi, 13))) / 2
		h = np.maximum(aerofoil(np.clip((s - a) / (b - a), 0, 1)) * panel.thick * (b - a) / 2, BLUNT)
		h = np.minimum(h, 0.02 + 0.35 * np.sqrt(np.maximum(s - start, 0) * 0.05))
		h[0] = BLUNT
		rings.append(np.concatenate([panel.place(s, v, h), panel.place(s, v, -h)[::-1]]))
	# the ridge, thin as the fin above it: its foot in the fairing, its top sloping to its aft corner
	g = np.array(f["ridge"]["top"] + [f["ridge"]["foot"]], float)
	at, up = (g[:, 0] - panel.middle[0]) / panel.ahead[0], g[:, 1] + bend[1]
	behind = []
	for v, back in ((up[2], at[2]), (up[1], at[1])):
		s = at[0] + (back - at[0]) * (1 - np.cos(np.linspace(0, np.pi, 13))) / 2
		over = np.full(len(s), v) if not behind else np.interp(s, at[:2], up[:2])
		ahead, trailing_ = (np.array([edge_(x) for x in over]) for edge_ in (lead, trail))
		h = np.maximum(aerofoil(np.clip((s - ahead) / (trailing_ - ahead), 0, 1)) * panel.thick * (trailing_ - ahead) / 2, BLUNT)
		behind.append(np.concatenate([panel.place(s, over, h), panel.place(s, over, -h)[::-1]]))
	return moving, np.array(rings), panel, np.array(behind)


def ventral():
	f = FACTS["ventral"]
	names = ("root_front", "root_aft", "tip_aft", "tip_front")
	panel = Panel([f[k] for k in names], f["thickness"])
	a, b, c, d = (panel.flat(np.array(f[k], float)) for k in names)
	# its tip slopes: past the rear corner a ring runs back only to the tip's own line, and the last is a sliver at the front one
	foot = min(a[1], b[1]) - 0.1
	stops = [(v, between(a, d, v), min(between(b, c, v), between(c, d, v)) if v > c[1] else between(b, c, v), between(a, d, v), between(b, c, v)) for v in np.concatenate([np.linspace(foot, c[1], 8), np.linspace(c[1], d[1] - 0.003, 6)[1:]])]
	return panel.rings(stops), panel


def line(points, column=1):
	# Straight between [aft, ...] knots
	p = np.array(points, float)
	return lambda s: np.interp(s, p[:, 0], p[:, column])


TOP = ("shoulder", "brow", "fairing_outer", "fairing_top", "fairing_back", "fairing_near", "fairing_inner", "fairing_far", "high")      # the boom's corners over its top, outboard first
FLOOR = (("low", 5), ("foot", 3), ("flank", 2))                 # those of its underside, inboard first, and the faces from each to the next
STEEP = 0.25, 0.5, 0.75                                         # where its outer face is cut across


def corners(s):
	# The tail boom's corners at a station, each (up, out). Behind the fairing's end its four lie on the level top, and behind
	# the brow on the fold across it
	b = FACTS["boom"]
	at = lambda run, k=1: float(line(run, k)(s))
	knot = lambda n, x=s: np.array([float(line(b[n], k)(x)) for k in (1, 2)])
	out = {n: knot(n) for n in ("outer", "shoulder", "high", "low", "foot", "flank")}
	f = b["fairing"]
	first, last = b["brow"]
	out["brow"] = out["shoulder"]
	if s > first:
		a, c = knot("shoulder", first), knot("high", last)
		out["brow"] = a + (c - a) * min((s - first) / (last - first), 1) if s < last else out["high"]
	end = f["outer"][-1][0]
	if s < end - 1e-6:
		foot = np.array([at(f["outer"], 1), at(f["outer"], 2)])
		place = lambda z: foot + (out["high"] - foot) * (z - foot[1]) / (out["high"][1] - foot[1])
		inner = place(at(f["inner"]))
		top = np.array([max(at(f["top"], 1), foot[0]), at(f["top"], 2)])
		back = np.array([at(f["back"], 1), at(f["back"], 2)])
		back[0] = max(back[0], place(back[1])[0])
	else:      # each keeps its share of the way over the top
		a, c = knot("shoulder", end), knot("high", end)
		over = lambda z: out["brow"] + (out["high"] - out["brow"]) * (z - a[1]) / (c[1] - a[1])
		foot, top, back, inner = over(f["outer"][-1][2]), over(f["top"][-1][2]), over(f["back"][-1][2]), over(f["inner"][-1][1])
	out |= {"fairing_outer": foot, "fairing_top": top, "fairing_back": back, "fairing_inner": inner}
	# the skin beside the fairing's inner foot keeps its own slope up to it
	near = lambda to: inner + (to - inner) * min(0.015 / max(np.hypot(*(to - inner)), 1e-9), 0.5)
	return out | {"fairing_near": near(back), "fairing_far": near(out["high"])}


def boom(stations):
	# The tail boom behind the body: rings from its outer edge up over the top, down the inner wall and out along the underside.
	# The columns over the top and under it are the body's own there (aft.reshaped)
	rings = []
	for s in stations:
		c = corners(float(s))
		p, q = c["outer"], c["shoulder"]
		ring = [p, *(p + (q - p) * t for t in STEEP)] + [c[n] for n in TOP[:-1]]
		far, high = c["fairing_far"], c["high"]
		ring += [far + (high - far) * t for t in (0.25, 0.5, 0.75)] + [high]
		for (n, count), after in zip(FLOOR, [n for n, _ in FLOOR[1:]] + ["outer"]):
			ring += [c[n] + (c[after] - c[n]) * k / count for k in range(count)]
		rings.append([[s, *x] for x in ring])
	return np.array(rings)


def underside(s):
	# The boom's underside at a station: (up, out), out from the inner wall's foot to the outer edge
	return boom([s])[0][-sum(n for _, n in FLOOR) :, 1:]
