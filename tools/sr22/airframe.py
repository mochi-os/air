# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The SR22's outer shape as functions and grids of points, in the aircraft's own frame: inches of fuselage station
# (FS, aft), waterline (WL, up) and buttline (BL, out to starboard). The numbers are facts.json's `body`. numpy only,
# so a shape can be measured and drawn over the photos without Blender.
#
# The body is two skins that share one closed section at every station, whichever stands further out:
#   hull   the cowl, the lower fuselage and the tail
#   cabin  the windscreen, the roof and the fairing behind it, which sinks into the hull at both ends
# Half a section is two quarters of a superellipse, |BL/width|^n + |WL/height|^n = 1, meeting at the widest point:
# the three-view's front view fits one of 3.6 at the firewall and one of 2.9 over the cabin.
#
# usage: python3 -I airframe.py    prints how far the shape stands from the three-view's outlines
import functools, json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
BODY = FACTS["body"]
AXIS = 100.0  # the waterline the sections' columns are spread around
CURVES = ("top", "bottom", "width", "side", "upper", "lower")  # each skin's lines: heights, half width, the widest point's height, exponents


def curved(points):
	"""A monotone cubic (Fritsch-Carlson) through [station, value] knots, held level past its ends."""
	p = np.asarray(points, float)
	x, y = p[:, 0], p[:, 1]
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	total = np.where(d[:-1] + d[1:] == 0, 1, d[:-1] + d[1:])
	inner = np.where(d[:-1] * d[1:] > 0, 2 * d[:-1] * d[1:] / total, 0)
	m = np.concatenate([[d[0]], inner, [d[-1]]])

	def at(v):
		v = np.clip(np.asarray(v, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, v, side="right") - 1, 0, len(h) - 1)
		t = (v - x[i]) / h[i]
		return (1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h[i] * m[i + 1]

	return at


@functools.cache
def faired(points, start, slack):
	"""The same knots run as one fair line aft of a station: of the lines within slack of every knot, one whose bend changes about
	least. A monotone cubic bends differently on every stretch, which a polished skin shows as waves."""
	line, p = curved(points), np.asarray(points, float)
	x = np.arange(start, p[-1, 0] + 0.01, 1.0)
	n, held = len(x), line(np.arange(start - 2, start + 1))   # the line's own samples, so that it leaves that without a corner
	third = sum(np.eye(n - 1, n + 2, k) * v for k, v in enumerate((-1, 3, -3, 1)))
	knots = p[p[:, 0] > start]
	i = np.minimum((knots[:, 0] - start).astype(int), n - 2)
	part = knots[:, 0] - start - i
	at = np.eye(n + 2)[i + 2] * (1 - part)[:, None] + np.eye(n + 2)[i + 3] * part[:, None]
	least, most, y = 0.0, 12.0, None
	for _ in range(20):   # how much its bend's change counts against its misses, as a power of e
		stiff = (least + most) / 2
		rows = np.vstack([third * np.exp(stiff), at])
		tried = np.linalg.lstsq(rows[:, 3:], np.concatenate([np.zeros(n - 1), knots[:, 1]]) - rows[:, :3] @ held, rcond=None)[0]
		if np.abs(at[:, 3:] @ tried + at[:, :3] @ held - knots[:, 1]).max() <= slack:
			least, y = stiff, tried
		else:
			most = stiff
	if y is None:
		raise ValueError(f"no fair line within {slack} of {points}")
	run = curved(np.stack([x, np.concatenate([held[-1:], y])], -1))
	return lambda v: np.where(np.asarray(v, float) < start, line(v), run(v))


class Skin:
	def __init__(self, which, table=None):
		table = (table or BODY)[which]
		fair = table.get("fair", {"slack": {}})
		self.lines = {n: faired(tuple(map(tuple, table[n])), fair["from"], fair["slack"][n]) if n in fair["slack"] else curved(table[n]) for n in CURVES}
		self.keel = table.get("keel")
		self.rise = self.keel and curved(self.keel["rise"])
		self.range = (table["top"][0][0], table["top"][-1][0])

	def reach(self, s, angle):
		"""How far the skin stands from AXIS on the middle line at a station, along angles from straight down (0) round
		the side (pi/2) to straight up (pi). None past its ends."""
		if not self.range[0] <= s <= self.range[1]:
			return None
		top, bottom, width, side, upper, lower = (float(self.lines[n](s)) for n in CURVES)
		across, up = np.sin(angle), -np.cos(angle)

		def outside(r):
			b, w = r * across / width, r * up + AXIS - side
			return np.where(w >= 0, np.abs(b) ** upper + (np.abs(w) / (top - side)) ** upper, np.abs(b) ** lower + (np.abs(w) / (side - bottom)) ** lower) - 1

		missed = np.zeros(len(across), bool)
		if outside(np.zeros(1))[0] > 0:  # the axis lies outside this skin (a cabin's roof): only its upper side counts
			missed = ~((up > 0) & (outside((side - AXIS) / np.maximum(up, 1e-9)) < 0))
		# from where the ray leaves the section's box, inward by Newton's steps on its gauge, which is convex
		r = np.minimum(width / np.maximum(across, 1e-9), np.where(up > 0, top - AXIS, AXIS - bottom) / np.maximum(np.abs(up), 1e-9))
		for _ in range(30):
			b, w = r * across / width, r * up + AXIS - side
			n, high = np.where(w >= 0, upper, lower), np.where(w >= 0, top - side, side - bottom)
			h = np.abs(w) / high
			gauge = np.maximum(b ** n + h ** n, 1e-30) ** (1 / n)
			slope = gauge ** (1 - n) * (b ** (n - 1) * across / width + h ** (n - 1) * np.sign(w) * up / high)
			step = np.where(missed, 0, (gauge - 1) / np.where(np.abs(slope) < 1e-12, 1, slope))
			r = r - step
			if np.abs(step).max() < 1e-10:
				break
		r = np.where(missed, 0, r)
		return self.keeled(s, angle, r, bottom, width) if self.keel else r

	def keeled(self, s, angle, r, bottom, width):
		"""The skin with its lower corners cut back to the keel: a bottom that climbs with the square of the distance from
		the middle, `rise` at the full width, turned into the side over `turn`. It takes over from `from` to `to`."""
		k = self.keel
		part = np.clip((s - k["from"]) / (k["to"] - k["from"]), 0, 1)
		part = float(part * part * (3 - 2 * part))
		if part == 0:
			return r
		deep, down = AXIS - bottom, np.cos(angle)
		bowl = float(self.rise(s)) * (np.sin(angle) / width) ** 2
		cut_ = 2 * deep / np.maximum(down + np.sqrt(down ** 2 + 4 * bowl * deep), 1e-6)
		# the box stands clear below the keel in the middle, or the two would round each other off where they coincide
		box = r + k["turn"] * np.clip(down, 0, 1) ** 8
		return r * (1 - part) - soft(-box, -cut_, k["turn"]) * part


def half(s, angle, table=None):
	"""Half a section: (angles, 2) as BL, WL, and True where the cabin owns it. Without the spinner's collar."""
	hull, cabin = Skin("hull", table).reach(s, angle), Skin("cabin", table).reach(s, angle)
	owned = np.zeros(len(angle), bool) if cabin is None else cabin > hull
	r = hull if cabin is None else np.maximum(hull, cabin)
	return np.stack([r * np.sin(angle), AXIS - r * np.cos(angle)], -1), owned


def inside(polygon, x, y):
	hit = False
	for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1], strict=True):
		if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
			hit = not hit
	return hit


def cuts(polygon, x):
	return [a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]) for a, b in zip(polygon, polygon[1:] + polygon[:1], strict=True) if (a[0] - x) * (b[0] - x) < 0]


# The flying surfaces, gear and nose: grids of points (rows, columns, 3) as [FS, WL, BL], the starboard one of a pair.

THICK, LIFT = curved(FACTS["section"]["thickness"]), FACTS["section"]["lift"]


def line(knots):
	"""Straight runs between [at, value] knots, carried on past both ends."""
	p = np.asarray(knots, float)

	def at(v):
		v = np.asarray(v, float)
		i = np.clip(np.searchsorted(p[:, 0], v, side="right") - 1, 0, len(p) - 2)
		return p[i, 1] + (v - p[i, 0]) * (p[i + 1, 1] - p[i, 1]) / (p[i + 1, 0] - p[i, 0])

	return at


def aerofoil(x, thickness, lift, edge):
	"""Upper and lower heights at parts x of the chord, in chords: edge is the trailing edge's half depth."""
	x = np.clip(np.asarray(x, float), 0, 1)
	half = THICK(x) / 100 * thickness / 0.15 + edge * x
	inner = np.clip(x, 1e-9, 1 - 1e-9)
	mean = -lift / (4 * np.pi) * ((1 - inner) * np.log(1 - inner) + inner * np.log(inner))
	return mean + half, mean - half


def spaced(count):
	"""Parts of a chord from the leading edge aft, close together round it."""
	return (1 - np.cos(np.linspace(0, np.pi, count))) / 2


class Wing:
	W = FACTS["wing"]

	def __init__(self):
		w = self.W
		self.fore, self.outboard = line(w["leading"]), line(w["leading outboard"])
		self.rise, self.aft, self.after, self.thick = line(w["leading height"]), line(w["trailing"]), line(w["trailing height"]), line(w["thickness"])
		self.below = curved(w["below"]["depth"])

	def point(self, b, x, side, outer=None):
		"""A point on the wing at a buttline, part x of the chord aft, side 1 above or -1 below."""
		b, x = np.broadcast_arrays(np.asarray(b, float), np.asarray(x, float))
		outer = b > 130 if outer is None else outer
		fore, aft = np.where(outer, self.outboard(b), self.fore(b)), self.aft(b)
		chord, low, high = aft - fore, self.rise(b), self.after(b)
		up, down = aerofoil(x, self.thick(b), LIFT, self.W["edge"] / 2 / chord)
		h = np.where(np.asarray(side) > 0, up * chord, down * chord - self.fuller(b, x))
		return np.stack([fore + x * chord, low + x * (high - low) + h, b - h * self.lean(b)], -1)

	def lean(self, b):
		"""How far a section leans inboard for each inch up, square to the wing."""
		return np.gradient(self.rise(np.array([b.min() - 1, b.max() + 1])))[0] / (b.max() - b.min() + 2)

	def raised(self, b, s, w, outer=None):
		"""The point at a station and waterline in a buttline's section, which leans with the wing."""
		b, x = np.asarray(b, float), self.part(b, s, outer)
		return np.array([s, w, b - (w - self.rise(b) - x * (self.after(b) - self.rise(b))) * self.lean(b)])

	def fuller(self, b, x):
		"""How much further down the lower skin stands than the section's own, in inches."""
		p, q = self.W["below"]["shape"]
		top = p / (p + q)
		x = np.clip(x, 0, 1)
		return self.below(b) * (x / top) ** p * ((1 - x) / (1 - top)) ** q

	def part(self, b, station, outer=None):
		outer = np.asarray(b) > 130 if outer is None else outer
		fore = np.where(outer, self.outboard(b), self.fore(b))
		return (station - fore) / (self.aft(b) - fore)


WING = Wing()


def around(top, bottom, count):
	"""Parts of the chord and sides round the leading edge, from `top` aft above to `bottom` aft below."""
	s = np.linspace(0, 1, count)
	ease = 1 - np.cos(s * np.pi / 2)
	x = np.concatenate([(ease * top)[::-1], (ease * bottom)[1:]])
	return x, np.concatenate([np.ones(count), -np.ones(count - 1)])


def panel(low, high, rows, count=33, seam=None, under=0.0, outer=None, lip=None):
	"""The wing between two buttlines, round the leading edge from its seam above to the one below (or the trailing edge).
	The lower seam is a line of its own (lip), or runs `under` ahead of the upper one."""
	out = []
	for b in np.linspace(low, high, rows):
		cut = 1.0 if seam is None else float(WING.part(b, line(seam)(b), outer))
		chord = float(WING.aft(b) - (WING.outboard if (outer if outer is not None else b > 130) else WING.fore)(b))
		x, side = around(cut, cut if seam is None else cut - under / chord if lip is None else float(WING.part(b, line(lip)(b), outer)), count)
		out.append(WING.point(np.full(len(x), b), x, side, outer))
	return np.array(out)


def shut(grid, inset=0.35, columns=4):
	"""The wall that closes an open sheet of sections behind: from each row's last point back to its first, set in ahead."""
	a, z = grid[:, 0], grid[:, -1]
	t = np.linspace(0, 1, columns)[None, :, None]
	wall = z[:, None] * (1 - t) + a[:, None] * t
	wall[:, 1:-1, 0] -= inset
	return wall


def cove(lip, level, wide):
	"""The wall ahead of the rudder at each level, from starboard to port, hollowed so that the rudder's nose turns into it on either side: in along the skin from
	its edge, and across no nearer the hinge than the nose comes at full travel."""
	lip, level, wide = (np.asarray(v, float) for v in (lip, level, wide))
	at = lambda share, ahead: np.stack([lip - ahead, level, wide * share], -1)
	deep = lambda share: 0.1 + np.sin(np.radians(21)) * wide * share
	half = [at(1, 0.02), at(1, deep(1) / 2), at(1, deep(1)), at(0.5, deep(0.5))]
	return np.array([*half, at(0, deep(0)), *(p * [1, 1, -1] for p in half[::-1])])


class Bay:
	"""The flap and the bay it turns out of, section by section. The flap's upper face runs on forward under the wing's as
	part of a drum about the hinge line, round a blunt nose behind the lip, and back along an underside that stands a little
	above the wing's own; the bay's lining is the same drum a little further out, down to the lip."""
	F = WING.W["flap"]

	def __init__(self):
		h = np.array([[q[1], q[2], q[0]] for q in self.F["hinge"]], float)
		self.foot, self.along = h[0], (h[-1] - h[0]) / np.linalg.norm(h[-1] - h[0])

	def square(self, at, plan, shift=0.0):
		"""Points [aft, up] of the hinge line at a buttline, in the plane square to it, `shift` inches outboard along it."""
		p, k = np.asarray(plan, float), self.along
		middle = self.foot + k * (at - self.foot[2]) / k[2]
		return middle + np.stack([p[..., 0], p[..., 1], -(p[..., 0] * k[0] + p[..., 1] * k[1]) / k[2]], -1) + np.multiply.outer(np.broadcast_to(shift, p.shape[:-1]), k)

	def section(self, b, outer=None):
		"""At a buttline: the lining from the lip up to the wing's upper seam, and the flap from its trailing edge above
		round its nose to the trailing edge below."""
		f = self.F
		outer = b > 130 if outer is None else outer
		upper, lower = (lambda s, side=side: WING.point(np.array(float(b)), WING.part(b, s, outer), side, outer) for side in (1, -1))
		middle = self.foot + self.along * (b - self.foot[2]) / self.along[2]
		for _ in range(6):   # where the hinge line passes the section, which leans
			middle = middle + self.along * (WING.raised(b, middle[0], middle[1], outer)[2] - middle[2]) / self.along[2]

		def polar(p):
			d = p - middle
			return np.arctan2(d[0], d[1]), np.sqrt(d @ d - (d @ self.along) ** 2)

		def drum(angle, radius):   # the section's point at a true distance from the hinge line
			way = WING.raised(b, middle[0] + np.sin(angle), middle[1] + np.cos(angle), outer) - middle
			way /= np.sqrt(way @ way - (way @ self.along) ** 2)
			p = middle + way * radius
			return WING.raised(b, p[0], p[1], outer)

		seam, lip = float(line(f["seam"])(b)), float(line(f["lip"])(b))
		edge, foot = upper(seam), lower(lip)
		(turn, whole), (start, first) = polar(edge), polar(upper(seam + f["gap"]))

		def cover(angle):   # the overhang's thickness: thin at its edge
			t = np.clip((turn - angle) * whole / f["taper"], 0, 1)
			return f["edge"] + (f["cover"] - f["edge"]) * t * t * (3 - 2 * t)

		def reach(outline, station):   # the angle at which a drum's outline comes forward to a station
			low, high = -1.2, turn
			for _ in range(40):
				half = (low + high) / 2
				low, high = (half, high) if drum(half, outline(half))[0] < station else (low, half)
			return high

		lining = lambda angle: whole - cover(angle)
		own = lambda angle: whole - cover(angle) - f["clear"] if angle < turn else whole + (first - whole) * (angle - turn) / (start - turn) - (f["edge"] + f["clear"]) * (start - angle) / (start - turn)
		turned_ = f["corner"] * (edge[1] - foot[1])   # the front corner's rounding, by the bay's depth
		far = reach(lining, lip + turned_)
		wall = [drum(a, lining(a)) for a in np.linspace(turn, far, 11)]
		corner = wall[-1]
		bend = [corner + (np.array([lip, corner[1] - turned_ * 1.1, 0]) - corner) * [np.sin(t), 1 - np.cos(t), 0] for t in np.linspace(0, np.pi / 2, 5)[1:]]
		bend = [WING.raised(b, p[0], p[1], outer) for p in bend]
		drop = [bend[-1] + (foot - bend[-1]) * t for t in (0.35, 0.7, 1.0)]
		bay = np.array([edge, *wall, *bend, *drop])[::-1]

		nose = lip + f["nose"]
		part = lambda s: (float(WING.part(b, s, outer)) - float(WING.part(b, lip, outer))) / (1 - float(WING.part(b, lip, outer)))
		under = lambda s: lower(s) + [0, f["rise"] * (1 - part(s)), 0]
		deep = drum(reach(own, nose + 0.6), own(reach(own, nose + 0.6)))[1] - under(nose + 0.6)[1]
		a = reach(own, nose + 0.62 * deep)
		top, low = drum(a, own(a)), under(nose + 0.45 * deep)
		into, away = drum(a - 0.01, own(a - 0.01)) - top, under(low[0] + 0.1) - low
		face = np.array([nose, low[1] + 0.42 * (top[1] - low[1]), 0])
		into, away, k = into / np.linalg.norm(into), away / np.linalg.norm(away), 0.5523

		def quarter(p, q, r, s, count):
			t = np.linspace(0, 1, count)[1:-1, None]
			return [WING.raised(b, v[0], v[1], outer) for v in (1 - t) ** 3 * p + 3 * t * (1 - t) ** 2 * q + 3 * t * t * (1 - t) * r + t ** 3 * s]
		round_ = [*quarter(top, top + into * k * (top[0] - nose), face + [0, k * (top[1] - face[1]), 0], face, 7), WING.raised(b, face[0], face[1], outer),
			*quarter(face, face - [0, k * (face[1] - low[1]), 0], low - away * k * (low[0] - nose), low, 6)]
		above = [WING.point(np.array(float(b)), x, 1, outer) for x in np.linspace(1, float(WING.part(b, seam + f["gap"], outer)), 13)]
		arc = [drum(v, own(v)) for v in np.concatenate([[turn], np.linspace(turn, a, 12)[1:]])]
		below = [under(s) for s in np.linspace(low[0], float(WING.aft(b)), 14)]
		return bay, np.array([*above, *arc, *round_, *below])

	def lining(self, low, high, rows, outer):
		return np.array([self.section(b, outer)[0] for b in np.linspace(low, high, rows)])

	def flap(self, rows):
		return np.array([self.section(b)[1] for b in np.linspace(*self.F["span"], rows)])


BAY = Bay()


def surface(low, high, rows, control, count=15):
	"""An aileron: closed sections from its trailing edge above round its nose to the trailing edge below."""
	out = []
	for b in np.linspace(low, high, rows):
		outer = b > 130
		chord = float(WING.aft(b) - (WING.outboard if outer else WING.fore)(b))
		first, last = float(WING.part(b, line(control["seam"])(b) + control["gap"])), 1.0
		under = first - control["under"] / chord
		above = np.linspace(last, first + 0.4 / chord, count)
		below = np.linspace(under + 0.4 / chord, last, count)
		up, down = WING.point(np.full(count, b), above, 1), WING.point(np.full(count, b), below, -1)
		a, z = up[-1], down[0]
		nose = [a * (1 - t) ** 3 + 3 * t * (1 - t) ** 2 * (a + (z - a) * 0.12 - [1.3 * abs(a[1] - z[1]) ** 0.5, 0, 0]) + 3 * t * t * (1 - t) * (z - (z - a) * 0.12 - [1.3 * abs(a[1] - z[1]) ** 0.5, 0, 0]) + t ** 3 * z for t in np.linspace(0, 1, 9)[1:-1]]
		out.append(np.concatenate([up, nose, down]))
	return np.array(out)


def tip(rows=26, count=49):
	"""The wing's upswept tip: the joint's section drawn out along curves to one rounded edge, which climbs aft."""
	t = FACTS["tip"]
	x, side = around(1, 1, count)
	joint = WING.point(np.full(len(x), WING.W["joint"]), x, side, True)
	before = WING.point(np.full(len(x), WING.W["joint"] - 1), x, side, True)
	way = joint - before
	e = np.asarray(t["edge"], float)
	run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(e[:, [0, 2]], axis=0).T))])
	at = np.interp(x, *np.asarray(t["spread"], float).T) * run[-1]
	edge = np.stack([curved(np.stack([run, e[:, k]], 1))(at) for k in range(3)], -1)
	reach = np.linalg.norm(edge - joint, axis=1)
	thick = np.abs(joint[:, 1] - joint[::-1, 1]) / 2
	radius = np.interp(at / run[-1], *np.asarray(t["round"], float).T)
	lift = np.minimum(np.sqrt(radius * reach * (1 - t["leave"]) / 1.5), np.maximum(thick, 0.12) * 0.75)   # upright at the edge, as a nose of that radius
	b = edge + np.stack([np.zeros(len(x)), side * lift, np.zeros(len(x))], -1)
	edge = edge + np.stack([np.zeros(len(x)), side * t["blunt"], np.zeros(len(x))], -1)
	a = joint + way * reach[:, None] * t["leave"]
	out = []
	for s in 1 - (1 - np.linspace(0, 1, rows)) ** 1.6:
		out.append(joint * (1 - s) ** 3 + 3 * s * (1 - s) ** 2 * a + 3 * s * s * (1 - s) * b + edge * s ** 3)
	return np.array(out)


def tailed(leading, trailing, height, thickness, b, x, side):
	"""A symmetrical section's points for the tailplane at a buttline."""
	chord = trailing - leading
	up, _ = aerofoil(x, thickness, 0, 0.09 / chord)
	return np.stack([leading + x * chord, height + side * up * chord, np.broadcast_to(b, np.shape(x))], -1)


TAIL = FACTS["tailplane"]


def tailplane(low, high, rows, start=0.0, end=1.0, count=25):
	"""The tailplane and elevator between two buttlines, round the leading edge."""
	fore, aft, height, thick = curved(TAIL["leading"]), curved(TAIL["trailing"]), line(TAIL["height"]), curved(TAIL["thickness"])
	out = []
	for b in low + (high - low) * np.sin(np.linspace(0, np.pi / 2, rows)) if high > 77 else np.linspace(low, high, rows):
		hinge = (TAIL["hinge"] - fore(b)) / (aft(b) - fore(b))
		x, side = around(1, 1, count)
		x = start * hinge + x * ((hinge if end == 0.5 else 1) - start * hinge)
		out.append(tailed(fore(b), aft(b), height(b), thick(b), b, x, side))
	return np.array(out)


FIN = FACTS["fin"]


def crossing(knots, w):
	"""The station at which a line of [station, waterline] knots, climbing aft, reaches a waterline."""
	p = np.asarray(knots, float)
	v = np.linspace(p[0, 1], p[-1, 1], 2000)
	return np.interp(w, curved(p[:, ::-1])(v), v)


def finned(s, w):
	"""The fin's half thickness at stations and waterlines: from its leading edge, the dorsal run's below, back to its
	thickest line and on to the trailing edge, both on the fin's own chord."""
	fore, aft, half = curved(FIN["leading"])(w), curved(FIN["trailing"])(np.maximum(w, 104.8)), curved(FIN["half"])(w)
	own = np.maximum(line(FIN["virtual"])(w), fore)
	own = np.where(w < FIN["cap"], line(FIN["virtual"])(w), own)
	crest = own + 0.37 * (aft - own)
	ahead = np.clip((s - fore) / np.maximum(crest - fore, 1e-6), 0, 1) * 0.37
	behind = np.clip((s - crest) / (aft - crest), 0, 1) * 0.63 + 0.37
	part = np.where(s < crest, ahead, behind)
	return np.interp(part, SHAPE[:, 0], SHAPE[:, 1]) * half + 0.09 * part * (s > fore)


def fin(low, high, rows, start=0.0, end=1.0, count=25, before=0.0):
	"""The fin and rudder between two waterlines: from part `start` to `end` of the way, the hinge at 0.5, round the leading edge."""
	fore, aft, hinge = curved(FIN["leading"]), curved(FIN["trailing"]), curved(FIN["hinge"])
	out = []
	for w in np.linspace(low, high, rows):
		a, z = float(fore(w)) if start == 0 else float(hinge(w)) + before, float(aft(w)) if end == 1 else float(hinge(w)) - before
		x, side = around(1, 1, count)
		s = a + x * (z - a)
		thick = finned(s, w)
		if start > 0:   # the rudder's nose, half a circle
			nose = float(finned(hinge(w), w))
			thick = np.minimum(thick, np.sqrt(np.maximum(nose ** 2 - np.maximum(a + nose - s, 0) ** 2, 0)))
		out.append(np.stack([s, np.full(len(s), w), side * thick], -1))
	return np.array(out)


def finlet(stations, rows=33):
	"""One side of the fin from where the fairing ends (`split`) up to its cap, its points there the fairing's own at those stations."""
	f = FIN["fairing"]
	fore, aft = curved(FIN["leading"]), lambda w: float(curved(FIN["hinge"])(w)) - 0.12
	a, z = float(fore(f["split"])), aft(f["split"])
	part = (np.asarray(stations, float) - a) / (z - a)
	out = []
	for w in np.linspace(f["split"], FIN["cap"], rows):
		s = float(fore(w)) + part * (aft(w) - float(fore(w)))
		thick = finned(s, np.full(len(s), w))
		thick[0] = 0
		out.append(np.stack([s, np.full(len(s), w), thick], -1))
	return np.array(out)


SHAPE = np.stack([np.linspace(0, 1, 201), THICK(np.linspace(0, 1, 201)) / 7.482], -1)


def blunt(knots, front, value):
	"""A line through knots that leaves a nose at `front` square to the way it flies, as a round one does, from one value there."""
	p = np.asarray(knots, float)
	line_ = curved(np.vstack([[0.0, value], np.stack([np.sqrt(p[1:, 0] - front), p[1:, 1]], 1)]))
	return lambda s: line_(np.sqrt(np.maximum(np.asarray(s, float) - front, 0.0)))


def around_pod(which, s, turn):
	"""A wheel fairing's skin at stations, and angles round its section from the top toward starboard."""
	g, power = FACTS["gear"][which], 2 / 2.25
	front = g["top"][0][0]
	middle = (g["top"][0][1] + g["bottom"][0][1]) / 2
	top, bottom, width = (blunt(g[k], front, v)(s) for k, v in (("top", middle), ("bottom", middle), ("width", 0.0)))
	across, up = np.sin(turn), np.cos(turn)
	return np.stack([s * np.ones_like(turn), (top + bottom) / 2 + (top - bottom) / 2 * np.sign(up) * np.abs(up) ** power, g.get("middle", 0.0) + width * np.sign(across) * np.abs(across) ** power], -1)


def pod(which, rows=60, count=56):
	"""A wheel's fairing: sections [FS, WL, BL] all round, from its nose aft to its square end."""
	g = FACTS["gear"][which]
	low, high = g["top"][0][0], g["top"][-1][0]
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	out = np.array([around_pod(which, np.full(count, v), turn) for v in low + (high - low) * (1 - np.cos(np.linspace(0.012, 1, rows) * np.pi / 2)) ** 1.35])
	late = np.clip((out[..., 0] - high + 9) / 9, 0, 1) ** 2   # its end leans aft toward the top
	out[..., 0] += late * g.get("lean", 0.0) * (out[..., 1] - (g["top"][-1][1] + g["bottom"][-1][1]) / 2)
	return out


def leg(which, rows=30, count=40, low=None, high=None):
	"""A gear leg: streamlined sections along its line, from the top down, between two waterlines where they are given.
	Knots are [WL, FS, BL, half chord, half depth] for a main leg and [FS, WL, BL, ...] for the nose's."""
	k = np.asarray(FACTS["gear"][which]["leg"], float)
	k = k if which == "main" else k[:, [1, 0, 2, 3, 4]]
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(k[:, :3], axis=0), axis=1))])
	lines = [curved(np.stack([run, k[:, i]], 1)) for i in range(5)]
	first, last = (run[0] if high is None else np.interp(-high, -k[:, 0], run)), (run[-1] if low is None else np.interp(-low, -k[:, 0], run))
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	c, d = np.cos(turn), np.sin(turn)
	out, ways = [], []
	for r in np.linspace(first, last, rows):
		w, s, b, chord, deep = (float(v(r)) for v in lines)
		way = np.array([float(lines[i](min(r + 0.2, run[-1])) - lines[i](max(r - 0.2, 0))) for i in (1, 0, 2)])
		way /= np.linalg.norm(way)
		along = np.array([1.0, 0, 0]) - way * way[0]
		along /= np.linalg.norm(along)
		side = np.cross(way, along)
		side *= np.sign(side[2]) or 1   # to starboard
		aft = np.where(c > 0, 1.15, 0.85)   # fuller ahead, drawn out behind
		out.append([s, w, b] + np.outer(c * aft * chord, along) + np.outer(d * (1 - 0.25 * np.maximum(c, 0)) * deep, side))
		ways.append(way)
	return np.array(out), np.array(ways)


def skirt(ring, way, contact, normal, rows=14, hold=(0.5, 0.5)):
	"""A fillet: from a ring round a leg, leaving along `way`, to where it lies down on what the leg meets, tangent to it."""
	back = ring - contact
	back -= normal * (back * normal).sum(1, keepdims=True)
	back /= np.linalg.norm(back, axis=1, keepdims=True)
	reach = np.linalg.norm(ring - contact, axis=1, keepdims=True)
	t = np.linspace(0, 1, rows)[:, None, None]
	a, b, end = ring + way * reach * hold[0], contact + back * reach * hold[1], contact - normal * 0.04
	return ring * (1 - t) ** 3 + 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + end * t ** 3


def normals(surface, u, v, outward, step=0.05):
	"""A surface's outward directions at (u, v), by its own differences."""
	n = np.cross(surface(u + step, v) - surface(u - step, v), surface(u, v + step) - surface(u, v - step))
	n /= np.linalg.norm(n, axis=1, keepdims=True)
	return n * np.sign((n * outward).sum(1, keepdims=True))


def rolled(p, about, angle):
	"""Points turned across the aircraft, outboard and up below the point they turn about."""
	p, about = np.asarray(p, float), np.asarray(about, float)
	w, b = p[..., 1] - about[1], p[..., 2] - about[2]
	return np.stack([p[..., 0], about[1] + w * np.cos(angle) + b * np.sin(angle), about[2] + b * np.cos(angle) - w * np.sin(angle)], -1)


@functools.cache
def strut():
	"""How the main leg bends. The photos give it standing: `turn` brings the facts' wheel and fairing there, about their root. In flight it springs back at joints down it, on rings of the leg, each by the share of the bend that a beam
	held at the wing takes about there. at: where each turns, in flight; whole: the bend at each of `rise` metres of the wheel."""
	g = FACTS["gear"]["main"]
	root, foot = np.array(g["root"]), np.array([g["axle"][0], g["axle"][1] - g["tyre"][0], g["axle"][2]])
	high, low, arm = g["joints"]["wing"]["from"], g["joints"]["pant"]["from"], root[1] - g["axle"][1]
	angle = np.linspace(0, 0.6, 6001)
	turn = float(np.interp(g["load"], rolled(np.broadcast_to(foot, (6001, 3)), root, angle)[:, 1] - foot[1], angle))
	middle = leg("main", LEG, 40, low, high)[0].mean(1)[g["bend"]]
	down = root[1] - middle[:, 1]
	ends = np.concatenate([[0], (down[1:] + down[:-1]) / 2, [root[1] - low]])
	share = np.diff(arm * ends - ends ** 2 / 2)
	share /= share.sum()

	def back(whole):
		at, foot_ = middle.copy(), rolled(foot, root, turn)
		for i in range(len(at)):
			for q in range(i + 1, len(at)):
				at[q] = rolled(at[q], at[i], -share[i] * whole)
			foot_ = rolled(foot_, at[i], -share[i] * whole)
		return at, foot_

	stood = float(rolled(foot, root, turn)[1])
	tried = np.linspace(0, 0.6, 301)
	whole = float(np.interp(g["load"], [stood - back(v)[1][1] for v in tried], tried))
	at, rest = back(whole)

	def risen(v):
		q = rest
		for i in reversed(range(len(at))):
			q = rolled(q, at[i], share[i] * v)
		return (q[1] - rest[1]) * 0.0254

	wide = np.linspace(0, 1.2, 601)
	rise = np.linspace(0, 0.2, 9)
	return {"root": root, "turn": turn, "at": at, "share": share, "load": whole, "rise": rise, "whole": np.interp(rise, [risen(v) for v in wide], wide)}


LEG = 25   # rings down the main leg between its fillets


def standing(p):
	"""The facts' wheel and fairing as they stand on the ground."""
	s = strut()
	return rolled(p, s["root"], s["turn"])


def sprung(p, joints):
	"""What hangs below so many of the leg's joints, from where it stands to where it is in flight."""
	s = strut()
	for i in range(joints):
		p = rolled(p, s["at"][i], -s["share"][i] * s["load"])
	return p


def flown(p):
	"""A point of the wheel or its fairing, in flight."""
	return sprung(standing(p), len(strut()["at"]))


def underside(s, b):
	"""The lowest skin over a point under the wing: the wing's, or the body's where that hangs lower."""
	x = np.linspace(0.02, 0.98, 97)
	out = []
	for p, q in zip(np.ravel(s), np.ravel(b), strict=True):
		r = section_whole(round(float(p), 1))[:721]
		out.append([p, min(np.interp(p, *WING.point(np.full(97, q), x, -1)[:, :2].T), np.interp(abs(q), r * np.sin(WHOLE[:721]), AXIS - r * np.cos(WHOLE[:721]), right=1e3)), q])
	return np.array(out)


def legs(count=40):
	"""The main leg as it stands, top down: the moulding it leaves the wing through and that one's flange, the leg's stretches
	between its joints, each in flight, and its fillet down to the pant, in flight. Two stretches part at a joint by half its
	bend either way, over a lip."""
	bend, s_ = FACTS["gear"]["main"]["bend"], strut()
	j = FACTS["gear"]["main"]["joints"]
	stood, way = leg("main", LEG, count, low=j["pant"]["from"], high=j["wing"]["from"])
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	c, d = np.cos(turn), np.sin(turn)
	middle = stood.mean(1)
	quarter = lambda i, r, sense: rolled(r, middle[bend[i]], sense * s_["share"][i] * s_["load"] / 4)

	w = j["wing"]
	f = w["flange"]

	def oval(v, inset=0.0):   # on the flange's flat underside
		x, y, t = (v["half"][0] - inset) * c, (v["half"][1] - inset) * d, v["turn"]
		s, b = v["middle"][0] + x * np.cos(t) - y * np.sin(t), v["middle"][1] + x * np.sin(t) + y * np.cos(t)
		return np.stack([s, f["level"] + f["slope"] * (b - f["middle"][1]), b], -1)

	along = np.roll(stood[0], -1, 0) - np.roll(stood[0], 1, 0)
	out = np.cross(along, way[0])
	out *= np.sign((out * (stood[0] - middle[0])).sum(1, keepdims=True)) / np.linalg.norm(out, axis=1, keepdims=True)
	edge, land = stood[0] + out * w["proud"], oval(w)
	back = np.array([w["middle"][0], f["level"] + f["slope"] * (w["middle"][1] - f["middle"][1]), w["middle"][1]]) - land
	back /= np.linalg.norm(back, axis=1, keepdims=True)
	reach = np.linalg.norm(edge - land, axis=1, keepdims=True)
	lead = np.hypot(((edge - land) * back).sum(1, keepdims=True), reach / 4)
	t = np.linspace(0, 1, 20)[:, None, None]
	top = edge * (1 - t) ** 3 + 3 * (edge - way[0] * reach * w["hold"][0]) * t * (1 - t) ** 2 + 3 * (land + back * lead * w["hold"][1]) * t * t * (1 - t) + (land + [0, 0.04, 0]) * t ** 3
	top = np.concatenate([[middle[0] + (stood[0] - middle[0]) * 0.8 - way[0] * 0.3, stood[0] - out * 0.02 - way[0] * 0.02], top])
	rim = oval(f)
	skin_ = underside(rim[:, 0], rim[:, 2])
	below = np.minimum(rim[:, 1], skin_[:, 1] - f["thick"])
	rows = [skin_ + [0, 0.12, 0]]
	for inset, part in ((0, 0.45), (0.09, 0.8), (0.3, 1.0)):
		q = oval(f, inset)
		q[:, 1] = skin_[:, 1] + (below - skin_[:, 1]) * part + (q[:, 1] - rim[:, 1])
		rows.append(q)
	flange = np.array([*rows, oval(f, 2.6)])
	parts = []
	for i, first in enumerate(bend):
		last = bend[i + 1] if i + 1 < len(bend) else len(stood) - 1
		part = stood[first:last + 1].copy()
		part[0] = quarter(i, part[0], 1)
		if i + 1 < len(bend):
			part[-1] = quarter(i + 1, part[-1], -1)
		lip = middle[first] + (part[0] - middle[first]) * 0.96
		part = np.concatenate([[lip - way[first] * 0.25, lip], part])
		parts.append(sprung(part, i + 1))
	w = j["pant"]

	def pant(s, turn_):
		return standing(around_pod("main", s, np.radians(turn_ * 10)))

	tried = np.linspace(-14, 0, 1401)   # tens of degrees round the pant: where the leg's line runs into it
	reach = pant(np.full(1401, middle[-1, 0]), tried) - middle[-1]
	into = tried[np.linalg.norm(np.cross(reach, way[-1]), axis=1).argmin()]
	s = middle[-1, 0] + np.where(c > 0, w["aft"], w["fore"]) * c
	a = into + np.where(d > 0, w["out"], w["in"]) / 10 * d
	at = pant(s, a)
	centre = standing(np.array([middle[-1, 0], 59.5, FACTS["gear"]["main"]["middle"]]))
	foot = skirt(stood[-1], way[-1], at, normals(pant, s, a, at - centre), hold=w["hold"])
	return top[::-1], flange, parts, sprung(foot, len(s_["at"]))


def neck(low, high, grow=0.0, aft=None, count=40, rows=22):
	"""The fairing round the nose leg between two heights, level sections: let out by `grow` for the collar that stands over it."""
	k = np.asarray(FACTS["gear"]["nose"]["neck"], float)
	lines = [curved(k[:, [0, i]]) for i in (1, 2, 3)]
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	c, d = np.cos(turn), np.sin(turn)
	out = []
	for w in np.linspace(high, low, rows):
		fore, back, half = (float(v(w)) for v in lines)
		back = min(back, aft or back)
		fore, back, half = fore - grow, back + grow, half + grow
		out.append(np.stack([(fore + back) / 2 + (back - fore) / 2 * c, np.full(count, w), half * np.sign(d) * np.abs(d) ** 0.85 * (1 - 0.2 * np.maximum(c, 0))], -1))
	return np.array(out)


def beside(s, w, grow=0.0, aft=None):
	"""How far out the leg's fairing stands at a station and a height."""
	g = neck(w, w, grow, aft, 720, 1)[0]
	g = g[:361]
	return float(np.interp(-s, -g[:, 0], g[:, 2]))


def level(s, b):
	"""The body's underside at a station and a buttline."""
	r = section_whole(round(float(s), 3))
	return np.interp(np.abs(b), r[:721] * np.sin(WHOLE[:721]), AXIS - r[:721] * np.cos(WHOLE[:721]))


def tray(s, b):
	"""The cowl's floor between the exhausts' hoods, which hangs below the body's section."""
	f = FACTS["nose"]["tray"]
	return level(s, b) - float(curved(f["drop"])(s)) * curved(f["across"])(np.abs(b))


def bulge(rows=84, count=25):
	"""The hood over an exhaust, swelling out of the cowl's underside and drawn on past its opening for the cut, and its inside:
	a quarter of a superellipse either side of its lowest line."""
	f = FACTS["exhaust"]
	low, high = f["swell"]
	turn = np.linspace(0, np.pi / 2, count)
	out, lined = [], []
	for s in np.linspace(low + 0.3, 106.5, rows):
		inner, ridge, edge, depth, power = (float(curved(f[k])(s)) for k in ("inner", "ridge", "edge", "depth", "power"))
		k = np.clip((s - low) / (high - low), 0, 1)
		at = float(level(s, ridge))
		stand = 0.15 * np.log1p(np.exp(min((at - depth) / 0.15, 60))) * k * k * (3 - 2 * k)
		sides = []
		for foot in (inner, edge):
			b, w = foot + (ridge - foot) * (1 - np.cos(turn) ** (2 / power)), np.sin(turn) ** (2 / power)   # from the foot in to the lowest line
			sides.append(np.column_stack([level(s, b) * (1 - w) + (at - stand) * w, b]))
		line = np.vstack([sides[0], sides[1][-2::-1]])
		line[:, 0] += 0.05 * np.exp(-stand / 0.1)   # inside the cowl until it stands clear of it
		line[[0, -1], 0] += 0.05
		way = np.gradient(line, axis=0)
		way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
		out.append(np.column_stack([np.full(len(line), s), line]))
		lined.append(np.column_stack([np.full(len(line), s), line + np.column_stack([way[:, 1], -way[:, 0]]) * 0.14]))
	return np.array(out), np.array(lined)


def turned(profile, axis, count=48, middle=(0.0, 0.0)):
	"""A body of revolution about a fore and aft line: profile [FS, radius]."""
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	p = np.asarray(profile, float)
	return np.stack([np.stack([np.full(count, s), axis + middle[0] + r * np.cos(turn), middle[1] + r * np.sin(turn)], -1) for s, r in p])


def tyre(which, rows=28, count=40):
	"""A tyre about its axle, its sections round and round."""
	(s, w, b), (radius, half) = FACTS["gear"][which]["axle"], FACTS["gear"][which]["tyre"]
	inner = radius * 0.42
	a = np.linspace(0, 2 * np.pi, rows + 1)[:-1]
	middle, deep = (radius + inner) / 2, (radius - inner) / 2
	across = half * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** 0.8
	out = middle + deep * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** 0.75
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	return np.stack([np.stack([s + r * np.sin(turn), w + r * np.cos(turn), np.full(count, b + x)], -1) for r, x in zip(out, across, strict=True)])


NOSE = FACTS["nose"]
TIP, _down = np.array(NOSE["thrust"]["tip"], float), np.radians(NOSE["thrust"]["down"])
THRUST = np.array([np.cos(_down), np.sin(_down), 0.0])   # aft along the propeller's axis, which falls going forward
RISE = np.array([-np.sin(_down), np.cos(_down), 0.0])   # square to it, up
DISC = TIP + THRUST * NOSE["disc"]   # where the blades' axes cross it


def spun(profile, count=48):
	"""A body of revolution about the propeller's axis: profile [distance aft of the spinner's tip, radius]."""
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1, None]
	ring = RISE * np.cos(turn) + np.array([0, 0, 1.0]) * np.sin(turn)
	return np.stack([TIP + THRUST * s + r * ring for s, r in np.asarray(profile, float)])


def about(p):
	"""Points by the propeller's axis: how far aft of the tip along it, up from it, and to starboard."""
	v = np.asarray(p, float) - TIP
	return np.stack([v @ THRUST, v @ RISE, v[..., 2]], -1)


def blade_shape(blades):
	"""The rows of facts.json's `propeller shape` for the propeller of so many blades."""
	s = FACTS["propeller shape"]
	return np.array((s["four"] if blades == 4 else s)["blade"], float)


def blade(rows=46, count=25, blades=3):
	"""One blade straight up, as [FS, WL, BL]: twisted sections, the leading edge to starboard. The propeller turns clockwise
	seen from behind, so the upper blade moves to starboard."""
	k = blade_shape(blades)
	t = np.linspace(0, 1, rows)
	r = k[0, 0] + (k[-1, 0] - k[0, 0]) * (t + 0.35 * t * (1 - t) * (2 * t - 1))   # closer at the root and the tip
	lead, trail, twist, off, thick = (curved(k[:, [0, i]])(r) for i in range(1, 6))
	x, side = around(1, 1, count)
	out = []
	for i in range(rows):
		chord = lead[i] - trail[i]
		up, down = aerofoil(x, float(thick[i]) if thick[i] < 0.3 else 0.3, 0.3 if thick[i] < 0.3 else 0, 0.03 / chord)
		h = np.where(side > 0, up, down) * chord
		if thick[i] >= 0.1:   # the shank rounds off toward the hub
			w = min(1.0, (thick[i] - 0.1) / 0.45)
			h = (1 - w) * h + w * side * np.sqrt(np.maximum(0.25 - (x - 0.5) ** 2, 0)) * thick[i] * chord
		along, turn = lead[i] - x * chord, np.radians(twist[i])   # toward the leading edge, which lies ahead; the flat face looks aft
		h = off[i] - h
		out.append(DISC + RISE * r[i] + np.outer(along * np.cos(turn) + h * np.sin(turn), [0, 0, 1.0]) + np.outer(h * np.cos(turn) - along * np.sin(turn), THRUST))
	return np.array(out)


WHOLE = np.linspace(0, np.pi, 1441)


def soft(a, b, k):
	"""The greater of two, rounded over where they come within k of each other."""
	h = np.clip(0.5 + (a - b) / (2 * k), 0, 1)
	return a * h + b * (1 - h) + k * h * (1 - h)


CONE = Skin("tail", {"tail": {**BODY["hull"], **{n: BODY["cone"][n] for n in ("top", "upper", "fair")}}})


def section(s, angle):
	"""Half the body's section as a distance from AXIS at each angle: the hull and the cabin joined by a fillet, and the
	spinner's collar ahead."""
	cone = BODY["cone"]
	if s >= cone["to"]:
		return CONE.reach(s, angle)
	hull, cabin = Skin("hull").reach(s, angle), Skin("cabin").reach(s, angle)
	r = hull
	if cabin is not None:
		k = 0.8
		f = BODY["fillet"]
		if s < f["to"]:   # as wide as the angle the two meet at asks: what they part by for each inch of skin, both ways
			step = 0.4
			ahead, behind = (Skin("cabin").reach(v, angle) - Skin("hull").reach(v, angle) for v in (max(s - step, f["from"]), s + step))
			along = (behind - ahead) / (s + step - max(s - step, f["from"]))
			round_ = np.gradient(cabin - hull, angle) / hull
			fade = float(np.clip((f["to"] - s) / 8, 0, 1))
			k = 0.8 + (np.clip(f["radius"] * (along ** 2 + round_ ** 2) / 2, 0.3, 4.0) - 0.8) * fade
		r = soft(hull, cabin, k)
	if s > cone["from"]:
		part = float(eased((s - cone["from"]) / (cone["to"] - cone["from"])))
		r = r * (1 - part) + CONE.reach(s, angle) * part
	if s < NOSE["shoulder"]["stations"][-1]:
		r = r + shoulder(angle, s)
	if s < JOIN:
		return np.interp(angle, WHOLE, _outermost(s))
	if s < 75:
		part = np.clip((s - 70) / 5, 0, 1)
		part = part * part * (3 - 2 * part)
		r = r * part + np.interp(angle, WHOLE, _outermost(s)) * (1 - part)
	return r


JOIN = 66.0   # the station the cowl's front, a height over [BL, WL], hands over to the body's sections
SPAN = np.arange(0, 26.001, 0.05)   # the front's table: distances from AXIS


@functools.cache
def hull_station():
	"""The station where the hull reaches each distance from AXIS, by angle: (WHOLE, SPAN)."""
	hull = Skin("hull")
	at = np.arange(54, 84.01, 0.25)
	reach = np.maximum.accumulate(np.array([hull.reach(float(v), WHOLE) for v in at]), 0) + np.arange(len(at))[:, None] * 1e-6
	out = np.empty((len(WHOLE), len(SPAN)))
	for i in range(len(WHOLE)):
		out[i] = np.interp(SPAN, reach[:, i], at) + np.minimum(SPAN - reach[0, i], 0) * 0.5 + np.maximum(SPAN - reach[-1, i], 0) * 4
	return out


def opening(b, w):
	"""How far outside an inlet's throat a point of the front lies, below 0 inside it."""
	n = NOSE["inlet"]
	(b0, w0), (a, h), k = n["middle"], n["half"], n["power"]
	y = w - w0
	x = np.abs(b) - b0 - n["skew"] * y
	u, v = np.maximum(np.abs(x / a), 1e-6), np.maximum(np.abs(y / h), 1e-6)
	g = (u ** k + v ** k) ** (1 / k)
	gx, gy = g ** (1 - k) * u ** (k - 1) * np.sign(x) / a, g ** (1 - k) * v ** (k - 1) * np.sign(y) / h
	return (g - 1) / np.hypot(gx, gy - n["skew"] * gx)


def lip(b, w):
	"""An inlet's lip: the station of its foremost line there, held past the lip itself."""
	n = NOSE["inlet"]
	(x, y), (wide, high) = n["middle"], n["half"]
	return n["front"][0] + n["front"][1] * held(np.abs(b) - x, wide, 2.0) + n["front"][2] * held(w - y, high, 1.5)


def held(v, limit, k):
	"""A value held within a limit either side of 0, eased onto it over k."""
	return soft(-soft(-v, -limit - k / 4, k), -limit - k / 4, k)


def eased(t):
	t = np.clip(t, 0, 1)
	return t * t * (3 - 2 * t)


def spread(x, knots):
	"""An even cubic spline's weights at x: a column for each knot and one past either end."""
	u = np.interp(x, knots, np.arange(len(knots)))
	j = np.clip(np.floor(u).astype(int), 0, len(knots) - 2)
	t = u - j
	out = np.zeros((*np.shape(u), len(knots) + 2))
	for i, v in enumerate(((1 - t) ** 3 / 6, (3 * t ** 3 - 6 * t ** 2 + 4) / 6, (-3 * t ** 3 + 3 * t ** 2 + 3 * t + 1) / 6, t ** 3 / 6)):
		np.put_along_axis(out, (j + i)[..., None], v[..., None], -1)
	return out


def shoulder(angle, s):
	"""How far the upper cowl stands out from the shape its hull, pods and collar make, by angle from its foot and station."""
	n = NOSE["shoulder"]
	up, s = np.pi - np.asarray(angle, float), np.asarray(s, float)
	knots, ends = np.radians(n["degrees"]), n["stations"]
	round_ = spread(np.clip(up, 0, knots[-1]), knots)
	round_[..., 2] += round_[..., 0]   # the same either side of the middle
	along = spread(s, np.array(ends, float))
	fade = eased((knots[-1] - up) / np.radians(16)) * eased((s - ends[0] + 0.4) / 2.2) * eased((ends[-1] - s) / 13)
	return np.einsum("...i,ij,...j->...", round_[..., 1:], np.array(n["rows"]), along) * fade


def front(b, w):
	"""The cowl's front as a height: the station of the skin over [BL, WL], its shoulders filled and hollowed as the photos'
	light shows, but for the inlets' lips."""
	b, w = np.abs(np.asarray(b, float)), np.asarray(w, float)
	r, angle = np.hypot(b, w - AXIS), np.arctan2(b, AXIS - w)
	part = eased((opening(b, w) - NOSE["inlet"]["inner"] - 0.5) / 1.5)
	s = plain(b, w)
	near = (s < NOSE["shoulder"]["stations"][-1] + 12) & (part > 0) & (angle > np.pi / 2)
	if near.any():
		q, x, a, k = r[near], s[near], angle[near], part[near]
		for _ in range(24):   # the station whose own correction brings the skin here: half steps, since the crown lies nearly along them
			back = q - shoulder(a, x) * k
			x = (x + plain(back * np.sin(a), AXIS - back * np.cos(a))) / 2
		s = s.copy()
		s[near] = x
	return s


def plain(b, w):
	"""The front before its shoulders are corrected: the collar behind the spinner, the two inlets' lips and the hull they
	stand on, rounded into one another."""
	n, p, c = NOSE["inlet"], NOSE["pod"], NOSE["collar"]
	b, w = np.abs(np.asarray(b, float)), np.asarray(w, float)
	r = np.hypot(b, w - AXIS)
	angle = np.arctan2(b, AXIS - w)
	i, j = np.clip(angle / np.pi * (len(WHOLE) - 1), 0, len(WHOLE) - 1.001), np.clip(r / 0.05, 0, len(SPAN) - 1.001)
	x, y = i.astype(int), j.astype(int)
	u, v, t = i - x, j - y, hull_station()
	hull = (t[x, y] * (1 - v) + t[x, y + 1] * v) * (1 - u) + (t[x + 1, y] * (1 - v) + t[x + 1, y + 1] * v) * u
	e = opening(b, w) - n["inner"]
	down = np.clip((n["middle"][1] - w) / (np.abs(e) + n["half"][1]), 0, 1) ** 2   # how nearly straight below the inlet
	down = down * down * (3 - 2 * down)   # eased at its limit, or a crease runs down the cowl from either end of the lip
	crest, slope = (n[k] * (1 - down) + low * down for k, low in zip(("crest", "slope"), n["below"], strict=True))
	run = slope / (2 * crest)   # where the lip's curve has turned to its slope
	inside = n["inner"] - np.sqrt(np.maximum(n["inner"] ** 2 - np.minimum(e, 0) ** 2, 0))
	pod = lip(b, w) + np.where(e < 0, inside, np.where(e < run, crest * e ** 2, crest * run ** 2 + slope * (e - run)))
	pod += 0.2 * np.maximum(pod - p["end"], 0) ** 2
	collar = c["face"] + 0.2 + np.maximum(r - c["radius"], 0) / c["ridge"]
	return soft_least(soft_least(hull, pod, p["blend"] + 0.35 * np.clip(hull - p["end"], 0, 8)), collar, 1.0)


def soft_least(a, b, k):
	"""The lesser of two, rounded over where they come within k of each other."""
	return -soft(-a, -b, k)


@functools.cache
def front_table():
	"""The front over the whole of its table: (WHOLE, SPAN) stations, and the distances."""
	return front(np.outer(np.sin(WHOLE), SPAN), AXIS - np.outer(np.cos(WHOLE), SPAN)), SPAN


@functools.cache
def _outermost(s):
	"""How far out the front reaches at a station, by WHOLE's angles."""
	h, r = front_table()
	last = len(r) - 1 - np.argmax((h <= s)[:, ::-1], 1)
	last = np.clip(last, 0, len(r) - 2)
	i = np.arange(len(h))
	a, b = h[i, last], h[i, last + 1]
	return r[last] + (r[1] - r[0]) * np.clip((s - a) / np.maximum(b - a, 1e-9), 0, 1)


def nose(angle, rows=90):
	"""The cowl's front skin, from the collar's edge out to the body's section at JOIN: evenly along each angle's own line."""
	c, reach = NOSE["collar"], np.interp(angle, WHOLE, _outermost(JOIN))
	out = []
	for a, last in zip(angle, reach, strict=True):
		r = np.linspace(c["radius"], last, 1500)
		s = front(r * np.sin(a), AXIS - r * np.cos(a))
		s[-1] = JOIN
		far = np.concatenate([[0], np.cumsum(np.hypot(np.diff(r), np.diff(s)))])
		at = np.linspace(0, far[-1], rows)
		q, h = np.interp(at, far, r), np.interp(at, far, s)
		out.append(np.stack([h, AXIS - q * np.cos(a), q * np.sin(a)], -1))
	skin_ = np.array(out).transpose(1, 0, 2)
	rim = [np.stack([np.full(len(angle), c["face"] + d), AXIS - q * np.cos(angle), q * np.sin(angle)], -1) for q, d in ((c["radius"] - 0.65, 0.25), (c["radius"] - 0.6, 0.06), (c["radius"] - 0.45, 0.0), (c["radius"] - 0.2, 0.0), (c["radius"] - 0.06, 0.06))]
	return np.vstack([rim, skin_])


def inlet(count=96):
	"""A cooling inlet: its lip, from the skin round into the throat, and the painted wall behind it. Rows of points."""
	n = NOSE["inlet"]
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	k = 2 / n["power"]
	y = np.sign(np.sin(turn)) * np.abs(np.sin(turn)) ** k * n["half"][1]
	x = np.sign(np.cos(turn)) * np.abs(np.cos(turn)) ** k * n["half"][0] + n["skew"] * y
	p = np.stack([x + n["middle"][0], y + n["middle"][1]], -1)
	fine = np.concatenate([[0], np.cumsum(np.linalg.norm(np.roll(p, -1, 0) - p, axis=1))])   # evenly round it
	even = np.linspace(0, fine[-1], count + 1)[:-1]
	p = np.stack([np.interp(even, fine, np.append(p[:, i], p[0, i])) for i in (0, 1)], -1)
	step = np.roll(p, -1, 0) - np.roll(p, 1, 0)
	normal = np.stack([step[:, 1], -step[:, 0]], -1) / np.linalg.norm(step, axis=1, keepdims=True)
	out = []
	for e in LIP:
		q = p + normal * e
		out.append(np.column_stack([front(q[:, 0], q[:, 1]) + (0.015 if e == LIP[0] else 0), q[:, 1], q[:, 0]]))
	last = lip(p[:, 0], p[:, 1]) + n["inner"]
	for deep in (0.0, n["wall"] / 2, n["wall"]):
		out.append(np.column_stack([last + deep, p[:, 1], p[:, 0]]))
	return np.array(out)


LIP = [0.95, 0.8, 0.65, 0.5, 0.4, 0.3, 0.22, 0.15, 0.09, 0.045, 0.012]   # the lip's rows: how far outside the throat
section_whole = functools.cache(lambda s: section(s, WHOLE))


def skin(s, w):
	"""The body's half width at a station and waterline."""
	a, r = WHOLE, section_whole(s)
	b, h = r * np.sin(a), AXIS - r * np.cos(a)
	return float(np.interp(w, h, b)) if h[0] <= w <= h[-1] else 0.0


def through(points, count=8):
	"""A smooth open line through points in a plane: Catmull and Rom's, by the square root of each step's length."""
	p = np.asarray(points, float)
	p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	knots = np.concatenate([[0], np.cumsum(np.sqrt(np.maximum(np.linalg.norm(np.diff(p, axis=0), axis=1), 1e-9)))])
	out = []
	for i in range(1, len(p) - 2):
		t = np.linspace(knots[i], knots[i + 1], count + 1)[:-1, None]
		k = knots[i - 1:i + 3]

		def mix(a, b, u, v):
			return (a * (v - t) + b * (t - u)) / (v - u)

		a, b, c = (mix(p[i - 1 + j], p[i + j], k[j], k[j + 1]) for j in range(3))
		out.append(mix(mix(a, b, k[0], k[2]), mix(b, c, k[1], k[3]), k[1], k[2]))
	return np.vstack([*out, p[-2:-1]])


def place(s, angle):
	"""A point of the body's skin."""
	r = float(np.interp(angle, WHOLE, section_whole(round(float(s), 3))))
	return np.array([s, AXIS - r * np.cos(angle), r * np.sin(angle)])


def way(s, angle):
	"""The skin's outward direction there."""
	fore, side = place(s + 0.5, angle) - place(s - 0.5, angle), place(s, angle + 0.02) - place(s, angle - 0.02)
	n = np.cross(fore, side)
	n = n if n @ [0, -np.cos(angle), np.sin(angle)] > 0 else -n
	return n / np.linalg.norm(n)


def contact(count=20):
	"""Where the wing root's fairing leaves the body, from its tail forward over the top, round the front and aft below:
	a line laid flat as [FS, angle]."""
	f = FACTS["fairing"]
	upper = [[s, float(np.arctan2(skin(s, w), AXIS - w))] for s, w in f["upper"]]
	loop = np.array(upper[::-1] + [[s, np.radians(a)] for s, a in f["lower"]] + [upper[-1]])
	return through(loop * [1, 25], count) / [1, 25]


def fairing(rows=121, columns=19):
	"""The wing root's fairing: a sheet from the wing's root rib, and its trailing edge drawn on aft, in to the body."""
	f, rib = FACTS["fairing"], WING.W["rib"]
	edge = np.asarray(f["edge"], float)
	loop = contact()
	length = np.concatenate([[0], np.cumsum(np.hypot(*(np.diff(loop, axis=0) * [1, 25]).T))])
	front = int(np.argmin(loop[:, 0]))
	above = float(np.interp(-f["corner"], -loop[:front, 0], length[:front]))
	below = float(np.interp(f["corner"], loop[front:, 0], length[front:]))
	corner = WING.point(np.array([rib]), np.array([1.0]), 0)[0]
	tail = place(loop[0, 0], loop[0, 1])
	x, side = around(1, 1, (rows - 25) // 2 + 1)
	wing, inner = (WING.point(np.full(len(x), b), x, side) for b in (rib, rib - 1))
	walk = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(wing, axis=0), axis=1))])
	nose = int(np.argmin(wing[:, 0]))
	share = np.where(walk <= walk[nose], (walk[nose] - walk) / walk[nose], (walk - walk[nose]) / (walk[-1] - walk[nose])) ** f["share"]
	along = np.where(walk <= walk[nose], length[front] + (above - length[front]) * share, length[front] + (below - length[front]) * share)
	run = 1 - (1 - np.linspace(0, 1, 13)[:-1]) ** 1.3   # the trailing edge, from the body out to the wing's corner
	runs = []
	for sign in (1, -1):
		s = tail[0] + (corner[0] - tail[0]) * run
		b = np.interp(s, edge[:, 0], edge[:, 1])
		b += (tail[2] - b[0]) * (1 - run) ** 4
		runs.append(np.stack([s, tail[1] + (corner[1] - tail[1]) * run + sign * 0.07 * np.minimum(1, run * 6), b], -1))
	outer = np.concatenate([runs[0], wing, runs[1][::-1]])
	inward = np.concatenate([np.tile([0.0, 0.0, -1.0], (len(run), 1)), inner - wing, np.tile([0.0, 0.0, -1.0], (len(run), 1))])
	inward /= np.linalg.norm(inward, axis=1, keepdims=True)
	along = np.concatenate([above * run, along, (length[-1] - (length[-1] - below) * run)[::-1]])
	at = np.stack([np.interp(along, length, loop[:, i]) for i in (0, 1)], -1)
	near, normal = (np.array([g(s, a) for s, a in at]) for g in (place, way))
	thread = np.gradient(near, np.maximum(np.arange(len(near)), 0), axis=0)
	thread /= np.maximum(np.linalg.norm(thread, axis=1, keepdims=True), 1e-9)
	into = np.cross(normal, thread)
	into *= np.sign((into * (outer - near)).sum())
	upper = np.concatenate([np.ones(len(run)), side, -np.ones(len(run))])
	lift = np.radians(np.where(upper > 0, *f["leave"]))
	lift = np.convolve(np.pad(lift, 6, mode="edge"), np.ones(13) / 13, "valid")[:, None]
	leave = into * np.cos(lift) + normal * np.sin(lift)
	reach = np.linalg.norm(near - outer, axis=1, keepdims=True)
	t = np.linspace(0, 1, columns)[None, :, None]
	start, end = near - normal * 0.04, outer
	front = np.exp(-(np.minimum(np.abs(np.arange(len(outer)) - len(run) - nose), 40) / 14.0) ** 2)[:, None]   # sooner round the leading edge
	a, b = end + inward * reach * f["hold"][0] * (1 - 0.6 * front), start + leave * reach * (f["hold"][1] + 0.12 * front)
	return end[:, None] * (1 - t) ** 3 + 3 * a[:, None] * t * (1 - t) ** 2 + 3 * b[:, None] * t * t * (1 - t) + start[:, None] * t ** 3


# the line along the tail's middle ahead of the fin's leading edge, from the body's own top
RUN = curved([*[[s, AXIS + float(section(s, np.array([np.pi]))[0]) if s <= FIN["fairing"]["from"] else w] for s, w in FIN["crest"]], *[[q[1], q[0]] for q in FIN["leading"] if q[1] > FIN["crest"][-1][0]][:2]]), FIN["crest"][-1]
UP = np.linspace(RUN[1][1], FIN["top"] - 0.3, 4000)
EDGE = curved(FIN["leading"])(UP), UP


FIN["fairing"]["split_at"] = float(curved(FIN["leading"])(FIN["fairing"]["split"]))
ROUND = curved([*FIN["fairing"]["round"], [FIN["fairing"]["split_at"], 0.0]])   # the radius its crest is rounded to


def crest(s):
	"""The height of the tail's top along the middle at a station: the fairing's run, then the fin's leading edge."""
	return np.where(s < RUN[1][0], RUN[0](s), np.interp(s, *EDGE))


def ridge(s, w):
	"""The half thickness, at a station and waterlines, of what stands on the body along its middle: the fin, and ahead of it the
	run of its fairing, as thick under its crest as the fin where that begins and thinning forward to a crest as broad as the body."""
	f = FIN["fairing"]
	own = finned(np.full(len(w), float(s)), w)
	if s >= f["split_at"]:
		return own
	deep = np.maximum(crest(s) - w, 0)
	return np.sqrt(leaf(s, w, own) ** 2 + 2 * ROUND(s) * deep / (1 + deep / f["fade"]))


def leaf(s, w, own):
	"""That without its crest's rounding. own: the fin's half thickness there."""
	f = FIN["fairing"]
	if s >= f["held"] + 7:
		return own
	grown = np.sin(np.pi / 2 * np.clip((s - f["from"]) / (f["held"] - f["from"]), 0, 1))
	ahead = finned(np.full(len(w), f["held"]), crest(f["held"]) - np.maximum(crest(s) - w, 0)) * grown
	part = eased((s - f["held"] + 7) / 14)
	return ahead * (1 - part) + own * part


@functools.cache
def rolled_in(s):
	"""The fairing's section at a station: the angle at which it leaves the body, and as [BL, WL] the arc of the ball that rolls along
	the body and the fin, from the one to the other, and the fin's own side from there up."""
	f = FIN["fairing"]
	angle = np.linspace(np.pi * 0.5, np.pi, 1441)
	at = min(s, 324.0)   # the body's last station; aft of it the rudder's hinge has cut all but the fin away
	r = section(at, angle)
	hull = np.stack([r * np.sin(angle), AXIS - r * np.cos(angle)], -1)
	way = np.gradient(hull, axis=0)
	normal = np.stack([way[:, 1], -way[:, 0]], -1)
	normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
	normal[-1] = 0, 1
	top = float(crest(s))
	high = top - hull[-1, 1]
	radius = -float(soft(-high * f["share"], -f["radius"], 2.0)) if high * f["share"] > f["radius"] - 2 else high * f["share"]
	deep = (high + 2) * np.linspace(0, 1, 1200) ** 2
	side = np.stack([ridge(s, top - deep), top - deep], -1)
	centre = hull + normal * radius
	clear = np.array([np.sqrt(((side - c) ** 2).sum(1).min()) - radius for c in centre[::12]])
	first = len(centre[::12]) - 1 - int(np.argmax(clear[::-1] > 0))   # down from the top, the first place the ball fits
	low, high_ = first * 12, min(first * 12 + 12, len(angle) - 1)
	place_ = lambda x: (centre[int(x)] * (1 - x % 1) + centre[min(int(x) + 1, len(angle) - 1)] * (x % 1))
	for _ in range(30):
		mid = (low + high_) / 2
		if np.sqrt(((side - place_(mid)) ** 2).sum(1).min()) > radius:
			low = mid
		else:
			high_ = mid
	c = place_(low)
	i = int(low)
	foot = hull[i] * (1 - low % 1) + hull[min(i + 1, len(angle) - 1)] * (low % 1)
	touch = side[((side - c) ** 2).sum(1).argmin()]
	return float(np.interp(low, np.arange(len(angle)), angle)), c, radius, foot, touch


def dorsal(stations, skin=7, round_=17, crown=24):
	"""The fairing between the tail's top and the fin, one side, a ring at each station: the body's own skin from `foot` to where the
	fairing leaves it, round the fillet, and up the fin's side to its leading edge, or to the waterline from which the fin has a skin
	of its own."""
	split = FIN["fairing"]["split"]
	out = []
	for s in stations:
		s = float(s)
		start, body = foot(s), lambda a, at=min(s, 324.0): np.stack([AXIS - section(at, a) * np.cos(a), section(at, a) * np.sin(a)], -1)
		if s <= FIN["fairing"]["from"]:   # nothing yet but the body's top
			ring = body(np.linspace(start, np.pi, skin + round_ + crown))
			ring[-1, 1] = 0
		else:
			leaves, c, radius, _, touch = rolled_in(s)
			ring = body(np.linspace(start, leaves, skin))
			first, last = np.arctan2(ring[-1, 0] - c[1], ring[-1, 1] - c[0]), np.arctan2(touch[1] - c[1], touch[0] - c[0])
			a = first + ((last - first + np.pi) % (2 * np.pi) - np.pi) * np.linspace(0, 1, round_ + 1)[1:]
			arc = np.stack([c[1] + radius * np.sin(a), c[0] + radius * np.cos(a)], -1)
			arc[-1] = touch[::-1]
			top = min(float(crest(s)), split)
			up = touch[1] + (top - touch[1]) * (1 - (1 - np.linspace(0, 1, crown + 1)[1:]) ** 2)
			side = ridge(s, up)
			if crest(s) <= split:
				side[-1] = 0   # both sides meet at the edge
			ring = np.vstack([ring, arc, np.stack([up, side], -1)])
		out.append(np.hstack([np.full((len(ring), 1), s), ring]))
	return np.array(out)


def aft():
	"""The stations of the tail's rings: the body's and the fairing's share them, and those past the fin's leading edge its columns too.
	Close where the fairing starts, and where the leading edge passes `split`, at which the fin's side turns fastest."""
	f = FIN["fairing"]
	nose = float(curved(FIN["leading"])(f["split"]))
	end = float(curved(FIN["hinge"])(f["split"])) - 0.12
	over = nose + (end - nose) * np.linspace(0, 1, 28) ** 1.7
	return np.concatenate([np.arange(f["lead"], f["from"], 1.0), np.arange(f["from"], 257, 0.5), np.arange(257, nose - 0.4, 1.0), over])


def foot(s):
	"""The angle at which the body's skin gives way to the fairing's. Ahead of where the fairing leaves the body the seam runs on
	along the body to its top at `lead`, so that the columns either side of it part slowly."""
	f = FIN["fairing"]
	if s <= f["lead"]:
		return np.pi
	if s >= f["meet"]:
		return rolled_in(float(s))[0]
	at, slope = seam_()
	t = (s - f["lead"]) / (f["meet"] - f["lead"])
	run = np.pi + (at - np.pi) * (3 * t * t - 2 * t ** 3) + slope * (f["meet"] - f["lead"]) * (t ** 3 - t * t)
	return min(run, rolled_in(float(s))[0]) if s > f["from"] else run


@functools.cache
def seam_():
	"""The seam's angle and slope where it takes up the fairing's own foot."""
	at = FIN["fairing"]["meet"]
	return rolled_in(at)[0], (rolled_in(at + 2.0)[0] - rolled_in(at)[0]) / 2


@functools.cache
def rump():
	"""What stands just ahead of the rudder, [WL, half width] knots: the body, the fillet over it and the fin."""
	hinge, out = curved(FIN["hinge"]), []
	for w in np.concatenate([np.arange(94.3, 96, 0.3), np.arange(96, 120, 1.0)]):
		s = float(hinge(w))
		fin_ = float(finned(np.array([s]), np.array([w]))[0]) if w > 104 else 0.0
		arc = dorsal([s], 2, 41)[0]   # (the gap slants: each level its own station)
		fillet = float(np.interp(w, arc[:, 1], arc[:, 2])) if arc[0, 1] <= w <= arc[-1, 1] else 0.0
		out.append([w, max(skin(min(round(s, 1), 324), w), fin_, fillet)])
	return np.array(out)


def rudder(rows=56, count=25, gap=0.03, nose=0.1):
	"""The rudder below its cap: as wide at its hinge as what stands ahead of it, drawn out from there to its trailing edge. Its nose is nearly square: from a
	quarter behind, the gap ahead of a rounder one reads three times as wide as the photos' 0.2 to 0.35 in."""
	hinge, aft, ahead = curved(FIN["hinge"]), curved(FIN["trailing"]), rump()
	low, high = ahead[0, 0] - 0.02, FIN["cap"] + 0.1
	out = []
	for w in low + (high - low) * np.linspace(0, 1, rows) ** 1.6:
		a, z = float(hinge(w)) + gap, float(aft(w))
		x, side = around(1, 1, count)
		s = a + x * (z - a)
		at = max(w, 104.0)
		own = finned(np.array([float(hinge(at))]), np.array([at]))[0]
		wide = float(np.interp(w, *ahead.T)) if w < ahead[-1, 0] else own
		where = float(hinge(at)) + x * (float(aft(at)) - float(hinge(at)))
		thick = finned(where, np.full(len(x), at)) * wide / own
		thick = np.minimum(thick, wide * np.sqrt(np.maximum(1 - (np.maximum(a + nose - s, 0) / nose) ** 2, 0)))
		out.append(np.stack([s, np.full(len(s), w), side * thick], -1))
	return np.array(out)


def stern(count=61, gap=0.2):
	"""The body's end along the rudder's hinge, one side, from below up."""
	hinge = curved(FIN["hinge"])
	out = []
	for a in np.linspace(0, np.pi, count):
		s = 321.0
		for _ in range(6):
			s = min(float(hinge(place(s, a)[1])) - gap, 324)
		out.append(place(s, a))
	return np.array(out)


def main():
	drawn = json.loads((HERE / "outlines.json").read_text())
	side, plan, front = drawn["side"], drawn["plan"], drawn["front"]
	angle = np.linspace(0, np.pi, 361)
	misses = {"top": [], "bottom": [], "width": []}
	for s in np.arange(58.01, 318, 2.0):
		points, _ = half(s, angle)
		top = [v for n in ("cowl_upper", "windscreen_side", "door", "cover_parachute", "fuselage") for v in cuts(side[n], s)]
		bottom = [v for n in ("cowl_lower", "fuselage", "root") for v in cuts(side[n], s)]
		width = [v for n in ("cowl", "scuttle", "roof", "door_starboard", "window_rear_starboard") for v in cuts(plan[n], s)]
		if top and s < 262 and not 100 < s < 103 and not 130 < s < 137:  # the fin's root begins there; two gaps are only the lines' thickness
			misses["top"].append((s, points[-1, 1] - max(top)))
		if bottom and not 95 < s < 200:  # the wing's root hides it
			misses["bottom"].append((s, points[0, 1] - min(bottom)))
		if width and s > 60 and not 120 < s < 200 and s < 290:  # ahead of it the cowl's face turns in to the spinner
			misses["width"].append((s, points[:, 0].max() - max(width)))
	for name, rows in misses.items():
		v = np.array(rows)
		worst = v[np.argsort(-np.abs(v[:, 1]))[:4]]
		print(f"{name:7} {len(v)} stations, median {np.median(np.abs(v[:, 1])):.2f} in, worst " + ", ".join(f"{m:+.2f} at FS {s:.0f}" for s, m in worst))
	# each front outline against the sections that can make it: the widest of the scuttle, the glass and the roof
	for name, stations, lowest in (("cowl", (100, 104, 110, 116), 101), ("windscreen", (122, 128, 140), 116), ("roof", (128, 155), 0)):
		sections = [half(float(s), angle)[0] for s in stations]
		off = []
		for b, w in front[name]:
			if -b < 6 or w < lowest or (name == "cowl" and inside([[-19, 96], [-6, 96], [-6, 107], [-19, 107]], b, w)):
				continue  # hidden by the propeller, another edge, or the inlet
			off.append(min(float(np.hypot(p[:, 0] + b, p[:, 1] - w).min()) for p in sections))
		print(f"front {name:11} {len(off)} points, median {np.median(off):.2f} in, worst {max(off):.2f}")


if __name__ == "__main__":
	main()
