# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's wing as parts (exterior.py's Model): the middle wing through the body out to the crank, each outer wing with its
# drooped tip, and what moves on them: the slats between the body and the gear pods, two slotted flaps a side running aft
# under the wing's upper edge, and the ailerons, whose halves part as the speedbrake. In exterior.py's order: FS, BL, WL.
# Every curve of a section stands in its own fore and aft plane. The numbers are facts.json's `wing`.
import numpy as np

import airframe
import mesh
import pods
import rig
import surfaces

FACTS = surfaces.FACTS["wing"]
SIDES = ((1, "right"), (-1, "left"))
wing = surfaces.Wing()
LIP = 0.22          # the thickness of a skin's free edge
value = lambda *keys: _dig(keys)


def _dig(keys):
	at = FACTS
	for k in keys:
		at = at[k]
	return at["value"] if isinstance(at, dict) and "value" in at else at


def put(s, w, b):
	"""Points from their stations and waterlines (..., columns) at buttlines (stations,): FS, BL, WL."""
	b = np.broadcast_to(np.asarray(b, float)[:, None], np.shape(s))
	return np.stack([s, b, w], -1)


def aft(b, inches):
	"""The share of the chord this far ahead of the trailing edge."""
	return 1 - np.asarray(inches, float) / wing.chord(b)


def curve(b, first, last, side, count, close=1.0):
	"""One skin of each section between two shares of the chord: (stations, columns, 3)."""
	b = np.asarray(b, float)
	t = np.linspace(0, 1, count)[None] ** close
	first, last = (np.broadcast_to(np.asarray(v, float), b.shape)[:, None] for v in (first, last))
	return wing.point(first + (last - first) * t, b[:, None], side)[..., [0, 2, 1]]


def bowed(a, b, way_a, way_b, count):
	"""A smooth curve between two rows of points leaving and arriving along given ways (each as long as its pull): (stations, count, 3)."""
	t = np.linspace(0, 1, count)[None, :, None]
	a, b, u, v = (np.asarray(x, float)[:, None] for x in (a, b, way_a, way_b))
	return (2 * t**3 - 3 * t**2 + 1) * a + (t**3 - 2 * t**2 + t) * u + (3 * t**2 - 2 * t**3) * b + (t**3 - t**2) * v


def moved(rows, by):
	return rows + np.asarray(by, float)


def ends(m, node, name, rows, finish, side):
	"""Both ends of a closed ring of rows, square to the span."""
	for i, at, way in ((0, "in", -side), (-1, "out", side)):
		m.cap(node, f"{name}.{at}", rows[i], finish, rows[i].mean(0) - np.array([0, way, 0]))


def stations(a, b, step=9.0, keep=()):
	return np.unique(np.concatenate([np.linspace(a, b, max(2, int(np.ceil((b - a) / step)) + 1)), [k for k in keep if a < k < b]]))


# --- the flaps --------------------------------------------------------------------------------------------------------
def flap(b):
	"""A flap's closed section from its nose aft: (upper from the nose to the trailing edge, lower the same way), and the wing's
	own cove round it (from the upper lip forward and down to the lower lip)."""
	f = FACTS["flap"]
	upper, lower, ahead = f["upper"]["value"], f["lower"]["value"], f["chord"]["value"]
	b = np.asarray(b, float)
	seam = f["seam"]["value"]          # between a lip and the flap's own skin, which steps down there to run in over or under it
	top = curve(b, aft(b, upper - seam), 1.0, 1, 9)
	base = curve(b, share(lower + seam, b), 1.0, -1, 14)
	lip, under_lip = curve(b, aft(b, upper), 1.0, 1, 2)[:, 0], curve(b, share(lower, b), 1.0, -1, 2)[:, 0]
	slope = top[:, 1] - top[:, 0]
	slope /= np.linalg.norm(slope, axis=1, keepdims=True)
	low = base[:, 1] - base[:, 0]
	low /= np.linalg.norm(low, axis=1, keepdims=True)
	nose = base[:, 0] + np.array([-ahead, 0, f["nose"]["value"]])
	up = np.array([0.0, 0, 1])
	step = up * (LIP + seam)
	reach = np.linalg.norm(top[:, 0] - step - nose, axis=1, keepdims=True)
	fore = bowed(nose, top[:, 0] - step, np.tile(up * f["nose"]["value"] * 3.2, (len(b), 1)), slope * reach * 0.9, 14)
	under = bowed(nose, base[:, 0] + step, np.tile(-up * f["nose"]["value"] * 1.6, (len(b), 1)), low * ahead * 1.8, 6)
	# the cove stands off the flap's shape by a gap, and ends at the wing's two lips
	gap = f["gap"]["value"]
	way = np.gradient(fore, axis=1)
	out = np.stack([-way[..., 2], np.zeros(way.shape[:2]), way[..., 0]], -1)
	out /= np.linalg.norm(out, axis=-1, keepdims=True)
	cove = fore + out * gap
	cove[:, -1] = lip - up * LIP
	over = curve(b, 0.6, 1.0, 1, 80)          # and lies inside the upper skin
	cove[..., 2] = np.minimum(cove[..., 2], [np.interp(c[:, 0], o[:, 0], o[:, 2]) - LIP for c, o in zip(cove, over)])
	sill = under_lip + up * LIP          # the lower skin runs on under the flap's nose
	cove = np.concatenate([sill[:, None], np.stack([cove[:, 0, 0], b, sill[:, 2]], 1)[:, None], cove], 1)
	return np.concatenate([fore, top], 1), np.concatenate([under, base], 1), cove


def flaps(m):
	f = FACTS["flap"]
	turn = np.radians(f["turn"]["value"])
	for which in ("inner", "outer"):
		a, c = f[which]["value"]
		b = stations(a + 0.35, c - (0.35 if which == "inner" else 0.7))          # swept and canted, the outer one runs outboard as it goes down
		over, under, _ = flap(b)
		ring = np.concatenate([over, under[:, -1:0:-1]], 1)     # from the nose over the top to the trailing edge and back beneath
		drop, back = f["hinge"]["value"]
		mid = wing.point(np.full(2, 0.7), np.array([a, c]), 0)[:, [0, 2, 1]]
		at = np.array([ring[[0, -1], 0, 0].mean() + back, 0, 0]) * [1, 0, 0] + mid * [0, 1, 1] - [0, 0, drop]
		for side, word in SIDES:
			k = np.array([1, side, 1])
			node = f"flap_{which}_{word}"
			parent = None
			if which == "outer":
				parent = m.joint(f"flex_flap_{word}", at[0] * k, f"wing_{word}", "bend")      # on the outer wing, which takes it along when it is torn off
			m.joint(node, at[0] * k, parent, "rotate", (at[1] - at[0]) * k * side, "flap", [[0.0, 0.0], [1.0, turn]])
			m.loft(node, f"flap.{which}.{word}", ring * k, "paint", closed=True)
			ends(m, node, f"flap.{which}.{word}", ring * k, "paint", side)


# --- the box ------------------------------------------------------------------------------------------------------------
LAST = np.array([0.35, 0.7, 1.0])          # the columns behind a neighbour's lip, where a stretch runs on to the trailing edge


def lips(kind, b):
	"""Where the fixed skins end ahead of a flap or an aileron, as shares of the chord: the lower one, the upper one."""
	if kind == "flap":
		return share(FACTS["flap"]["lower"]["value"], b), aft(b, FACTS["flap"]["upper"]["value"])
	return (share(FACTS["aileron"]["lip"]["value"], b),) * 2


def box(m, node, name, b, rear, side, finish="paint", closed=(True, True), beside=("flap", "flap"), slatted=(), end=None):
	"""A stretch of fixed wing: its skins from the lower lip round the leading edge to the upper one, and what closes it behind:
	`rear` is "flap", "aileron" or "edge" (the wing's own trailing edge). An "edge" stretch has the columns of its neighbours
	`beside` it, inboard and outboard, so that no crack opens between them. Behind a slat its nose is the hollow the slat lies in."""
	k = np.array([1, side, 1])
	x = surfaces.spread(30)
	if rear == "flap":
		low, high = lips(rear, b)
		_, _, cove = flap(b)
		back = cove[:, ::-1]
	elif rear == "aileron":
		low, high = lips(rear, b)
		one, two = curve(b, low, low, -1, 1)[:, 0], curve(b, high, high, 1, 1)[:, 0]
		wall = np.array([0.55, 0, 0])
		back = np.stack([two - [0, 0, LIP], two - [0, 0, LIP] - wall, one + [0, 0, LIP] - wall, one + [0, 0, LIP]], 1)
	else:
		back = None
	if back is None:
		kind = lambda i: beside[0] if i < len(b) - 1 else beside[1]
		columns = lambda which, u: [surfaces.spread(30 + len(LAST))] * 2 if which == "tip" else [np.concatenate([x * v, v + (1 - v) * LAST]) for v in lips(which, u)]
		on = [columns(kind(i), u) for i, u in enumerate(b)]
		if beside[0] != beside[1]:          # both neighbours' columns right across, each running straight aft
			both = [[np.concatenate(v) for v in zip(columns(beside[0], u), columns(beside[1], u))] for u in b]
			for n in (0, 1):
				order = np.argsort(both[0][n], kind="stable")
				order = order[np.concatenate([[True], np.diff(both[0][n][order]) > 1e-4])]
				for i in range(len(b)):
					on[i][n] = np.maximum.accumulate(both[i][n][order])
		if end is not None:          # cut off square ahead of the trailing edge
			stop = share(end, b)
			keep = [on[0][n] < stop[0] - 0.004 for n in (0, 1)]
			on = [[np.append(q[n][keep[n]], v) for n in (0, 1)] for q, v in zip(on, stop)]
	else:
		on = [(x * v, x * w) for v, w in zip(low, high)]
	under = np.stack([wing.point(q[0][::-1], u, -1) for q, u in zip(on, b)])[..., [0, 2, 1]]
	over = np.stack([wing.point(q[1][1:], u, 1) for q, u in zip(on, b)])[..., [0, 2, 1]]
	skin = np.concatenate([under, over], 1)
	if slatted:
		x, whole = FACTS["slat"]["chord"]["value"] / wing.root, skin
		nose = np.concatenate([np.array([q[0][::-1] for q in on]).min(0) < x * 0.42 + 0.004, np.array([q[1][1:] for q in on]).min(0) < x + 0.004])
		skin = skin.copy()
		skin[:, nose] = hollow(b, x, int(nose.sum()))
		for i, way in slatted:          # the ends of the hollow, which face the slat's
			ring = np.concatenate([whole[i, nose], skin[i, nose][::-1]])
			m.cap(node, f"{name}.hollow.{'out' if i else 'in'}", ring * k, finish, (ring.mean(0) - [0, way, 0]) * k)
	inside = wing.point(np.array(0.4), b.mean(), 0)[[0, 2, 1]]
	m.loft(node, f"{name}", skin * k, finish, inside=inside * k, round_=2)
	if back is None:
		m.loft(node, f"{name}.edge", np.stack([skin[:, -1], skin[:, 0]], 1) * k, finish, facing=(1, 0, 0), smooth=False)
	else:
		rows = np.concatenate([skin[:, -1:], back, skin[:, :1]], 1)
		last = rows.shape[1] - 2
		m.loft(node, f"{name}.rear", rows * k, lambda i, j: finish if j in (0, last) else "gap", inside=(inside - [40, 0, 0]) * k)
	for i, way, on in ((0, -1, closed[0]), (-1, 1, closed[1])):
		if on:
			ring = skin[i] if back is None else np.concatenate([skin[i], back[i]])
			m.cap(node, f"{name}.{'out' if i else 'in'}", ring * k, "gap" if rear != "edge" else finish, (skin[i].mean(0) - [0, way, 0]) * k)


def share(station, b):
	"""A station as a share of the chord at buttlines."""
	return (np.asarray(station, float) - wing.spar) / wing.chord(b) + 0.58


# --- the ailerons ---------------------------------------------------------------------------------------------------------
class Aileron:
	"""One aileron's sections, starboard, rigged: a beam whose round nose turns in the wing, and the two halves pinned to it."""

	def __init__(self):
		a = FACTS["aileron"]
		self.rig = a["rig"]["value"]
		ends_ = np.array(a["beam"]["value"])
		mid = []
		for b in ends_:
			s = a["lip"]["value"] + 2
			for _ in range(20):          # the nose is a circle about the hinge as wide as the wing is thick there
				low, high = float(wing.skin(s, b, -1)), float(wing.skin(s, b, 1))
				s = a["lip"]["value"] + a["beam"]["clear"] + (high - low) / 2
			mid.append([s, b, (low + high) / 2])
		self.hinge = np.array(mid)
		self.ends = ends_
		pin = a["pins"]["value"]
		self.pin = np.array([[pin, b, (float(wing.skin(pin, b, -1)) + float(wing.skin(pin, b, 1))) / 2] for b in ends_])

	def on(self, line, b):
		k = ((np.asarray(b, float) - self.ends[0]) / (self.ends[1] - self.ends[0]))[..., None]
		return line[0] + (line[1] - line[0]) * k

	def rigged(self, p, b, angle=None, about=None):
		"""Points in rows by buttline turned up about the hinge."""
		at = self.on(self.hinge, b)[:, None] if about is None else about
		t = np.radians(self.rig if angle is None else angle)
		q = p - at
		return at + np.stack([q[..., 0] * np.cos(t) - q[..., 2] * np.sin(t), q[..., 1], q[..., 2] * np.cos(t) + q[..., 0] * np.sin(t)], -1)

	def skin(self, b, first, last, side, count):
		"""One skin between two stations (each one, or one a buttline), before rigging."""
		first, last = (np.broadcast_to(np.asarray(v, float), b.shape)[:, None] for v in (first, last))
		s = first + (last - first) * np.linspace(0, 1, count)[None]
		return wing.point(share(s, b[:, None]), b[:, None], side)[..., [0, 2, 1]]


def ailerons(m):
	a, body = FACTS["aileron"], Aileron()
	first, last = a["span"]["value"]
	tab, thick, seam = a["tab"], a["skin"]["value"], a["seam"]["value"]
	outer = tab["value"][1]
	pins, wide = np.array(a["pins"]["at"]), a["seam"]["half"]
	web, cut = a["beam"]["web"], a["beam"]["web"] + 0.7
	trailing = lambda b: wing.edge(b, 1)
	up = np.array([0, 0, 1.0])

	def beam(b, whole):
		"""The beam's ring: over the top, round the nose, back beneath, and in behind to its web; short of the seam where a hinge stands."""
		h = body.on(body.hinge, b)
		q = np.linspace(np.pi / 2, 3 * np.pi / 2, 15)[1:-1]
		over, under = (body.skin(b, h[:, 0], cut if whole else web + a["seam"]["open"], side, 4) for side in (1, -1))
		radius = (over[:, 0, 2] - under[:, 0, 2])[:, None] / 2
		middle = (over[:, :1] + under[:, :1]) / 2
		nose = middle + np.stack([radius * np.cos(q), 0 * radius * q, radius * np.sin(q)], -1)
		if whole:
			over, under = (np.concatenate([v, body.skin(b, cut, seam - 0.12, side, 4)[:, 1:]], 1) for v, side in ((over, 1), (under, -1)))
		back = np.array([web, 0, 0])
		inner = lambda v, sign: np.stack([v[:, -1] + up * sign * LIP, v[:, -1] * [0, 1, 0] + back + (v[:, 3] + up * sign * LIP) * [0, 0, 1]], 1)
		return body.rigged(np.concatenate([over[:, ::-1], nose, under, inner(under, 1), inner(over, -1)[:, ::-1]], 1), b)

	def half(b, front, rear, side):
		"""A half's outer face and inner one behind it, from a front edge aft to `rear`; to its trailing edge where that is None."""
		end = trailing(b) if rear is None else rear
		skin = body.skin(b, front, end, side, 12)
		other = body.skin(b, front, end, -side, 12)
		k = np.clip((skin[..., 0] - seam) / (trailing(b)[:, None] - seam), 0, 1)
		deep = np.minimum(thick * (1 - k) ** 0.6 + 0.12 * k, np.abs(skin[..., 2] - other[..., 2]) / 2 - 0.02)
		inside = skin - np.stack([0 * deep, 0 * deep, side * deep], -1)
		return body.rigged(skin, b), body.rigged(inside, b)

	# starboard sections, each (name, ring)
	edges = np.concatenate([[body.ends[0]], *[[max(v - wide - 0.2, body.ends[0]), min(v + wide + 0.2, body.ends[1])] for v in pins], [body.ends[1]]])
	spans = [(p, q, bool(i % 2 == 0)) for i, (p, q) in enumerate(zip(edges, edges[1:])) if q - p > 0.05]
	beams = [beam(stations(p, q, 9.0) if whole else np.array([p, q]), whole) for p, q, whole in spans]
	inner, far = stations(first, outer, 9.0), stations(outer + 0.02, last, 9.0)
	corner, short = tab["corner"]
	behind = lambda b: trailing(b) - tab["chord"] - 0.12
	halves = {"upper": [half(inner, seam, behind(inner), 1), half(far, seam, None, 1)],
		"lower": [half(stations(first, corner), seam, short, -1), half(stations(corner, outer, 9.0), seam, behind(stations(corner, outer, 9.0)), -1), half(far, seam, None, -1)]}
	for word, side in (("upper", 1), ("lower", -1)):          # a tongue forward at each hinge
		for v in pins:
			b = np.array([max(v - wide, first), min(v + wide, last)])
			halves[word].append(half(b, a["seam"]["tongue"], seam + 0.05, side))
	# the tab: the whole section behind its own hinge, tipped up a little more
	b = inner - np.linspace(0, tab["gap"], len(inner))
	top, low = (body.rigged(body.skin(b, trailing(b) - tab["chord"], trailing(b), side, 5), b) for side in (1, -1))
	line = (top[:, :1] + low[:, :1]) / 2
	flap_ = np.concatenate([body.rigged(top, b, tab["up"], line), body.rigged(low, b, tab["up"], line)[:, ::-1]], 1)
	pin = body.rigged(body.pin[:, None], body.ends)[:, 0]
	about = lambda b: body.on(pin, b)
	opens = np.radians(a["opens"]["value"])
	for side, word in SIDES:
		k = np.array([1, side, 1])
		axis = (body.hinge[1] - body.hinge[0]) * k * side     # turned about starboard, a trailing edge goes down
		m.joint(f"flex_aileron_{word}", body.hinge[0] * k, f"wing_{word}", "bend")
		node = m.joint(f"aileron_{word}", body.hinge[0] * k, f"flex_aileron_{word}", "rotate", axis, f"aileron.{word}", [[-1.0, -1.0], [1.0, 1.0]])
		for i, ring in enumerate(beams):
			m.loft(node, f"aileron.beam.{word}", ring * k, "paint", closed=True, copy=i)
			ends(m, node, f"aileron.beam.{word}.{i}", ring * k, "paint", side)
		for which, sign in (("upper", -1), ("lower", 1)):
			node = f"aileron_{word}_{which}"
			m.joint(node, pin[0] * k, f"aileron_{word}", "rotate", (pin[1] - pin[0]) * k * side * sign, "speedbrake", rig.eased(opens))
			for i, (skin, inside) in enumerate(halves[which]):
				ring = np.concatenate([skin, inside[:, ::-1]], 1)
				m.loft(node, f"aileron.{which}.{word}", ring * k, "paint", closed=True, copy=i)
				ends(m, node, f"aileron.{which}.{word}.{i}", ring * k, "paint", side)
			tongues = halves[which][-len(pins):]
			for i, v in enumerate(pins):          # the arms its tongue is held by: the upper half's outside the lower one's
				foot, (skin, inside) = about(v), tongues[i]
				z = lambda s: float(np.interp(s, inside[0, :, 0], inside[0, :, 2])) + 0.05 * -sign
				s0, s1 = a["seam"]["tongue"] + 0.1, seam + 2.5
				slope = (inside[0, -1, 2] - inside[0, 0, 2]) / (inside[0, -1, 0] - inside[0, 0, 0])
				far_ = z(seam) + slope * (s1 - seam) + sign * 0.35
				plate = np.array([[s0, v, z(s0)], [seam, v, z(seam)], [s1, v, far_], foot + [0.8, 0, sign * 0.3], foot + [0.35, 0, sign * 0.8], foot + [-0.35, 0, sign * 0.8], foot + [-0.8, 0, sign * 0.3], foot + [-0.8, 0, -sign * 0.4]])
				for j, w in enumerate((-1, 1)):
					w = w * (1.35 if which == "upper" else 0.6)
					rows = np.array([plate + [0, w - 0.2, 0], plate + [0, w + 0.2, 0]]) * k
					m.loft(node, f"aileron.arm.{which}.{word}", rows, "paint", closed=True, smooth=False, copy=2 * i + j)
					for r in (0, 1):
						m.cap(node, f"aileron.arm.{which}.{word}.{r}", rows[r], "paint", rows[1 - r].mean(0), copy=2 * i + j)
		m.loft(f"aileron_{word}_upper", f"aileron.tab.{word}", flap_ * k, "paint", closed=True, smooth=False)
		ends(m, f"aileron_{word}_upper", f"aileron.tab.{word}", flap_ * k, "paint", side)
		line = np.array([body.rigged(np.array([[[v, q, float(wing.skin(v, q, -1)) + 0.75]]]), np.array([q]))[0, 0] for v, q in a["rod"]["line"]]) * k
		m.tube(f"aileron_{word}_upper", f"aileron.rod.{word}", line, a["rod"]["radius"], "steel", columns=10)
		for i, (v, q, r) in enumerate(a["rod"]["knobs"]):
			at = np.array([[np.interp(v + d, *np.array(a["rod"]["line"]).T[[0, 0]]), q, 0] for d in (0, 1.4)])
			at[:, 2] = [np.interp(p, line[:, 0], line[:, 2]) for p in at[:, 0]]
			m.tube(f"aileron_{word}_upper", f"aileron.knob.{word}", at * k, r, "paint", columns=10, copy=i)
		bay(m, f"aileron_{word}", word, side, body, about)


def bay(m, node, word, side, body, about):
	"""What stands behind the parted halves, on the beam's web: stiffeners, lightening holes, two hoses, two boxes, and the lugs that
	hold the halves' pins."""
	a = FACTS["aileron"]
	k = np.array([1, side, 1])
	web, pins = a["beam"]["web"], a["pins"]["at"]
	height = lambda b: (float(wing.skin(web, b, -1)), float(wing.skin(web, b, 1)))
	turned = lambda p: body.rigged(np.asarray(p, float)[None], np.array([np.asarray(p, float)[0, 1]]))[0] * k
	at = lambda b, share_, out=0.0: np.array([web + out, b, height(b)[0] + (height(b)[1] - height(b)[0]) * share_])
	holes = a["holes"]["value"]
	for i, b in enumerate(np.arange(205.5, 309.0, 5.6)):
		if min(abs(b - v) for v in pins) > 2.6 and min(abs(b - v) for v in holes) > 1.8:
			ring = np.array([at(b - 0.08, 0.05), at(b + 0.08, 0.05), at(b + 0.08, 0.95), at(b - 0.08, 0.95)])
			rows = np.array([turned(ring), turned(ring + [0.8, 0, 0])])
			m.loft(node, f"bay.stiffener.{word}", rows, "paint", closed=True, smooth=False, copy=i)
			m.cap(node, f"bay.stiffener.{word}", rows[1], "paint", rows[0].mean(0), copy=i)
	for i, b in enumerate(holes):
		t = np.linspace(0, 2 * np.pi, 20, endpoint=False)
		r = min(a["holes"]["radius"], (height(b)[1] - height(b)[0]) * 0.3)
		ring = at(b, 0.5, 0.04) + np.column_stack([0 * t, r * np.cos(t), r * np.sin(t)])
		m.cap(node, f"bay.hole.{word}", turned(ring), "dark", turned(ring - [5, 0, 0]).mean(0), copy=i)
	for i, (up, r, finish) in enumerate(((0.72, 0.17, "hose"), (0.24, 0.22, "black"))):
		line = np.array([at(b, up + 0.03 * np.sin(b * 0.17 + 2 * i), 1.05 + 0.15 * np.sin(b * 0.31 + i)) for b in np.linspace(204, 309, 28)])
		m.tube(node, f"bay.hose.{word}.{i}", turned(line), r, finish, columns=8)
	for i, (b, wide, tall, finish) in enumerate(((265.7, 3.2, 1.1, "white"), (253.5, 1.5, 0.8, "white"))):
		middle = at(b, 0.5, 0.75)
		axes = np.diff(turned(np.array([middle, middle + [1, 0, 0]])), axis=0)[0]
		m.box(node, f"bay.box.{word}", turned(middle[None])[0], (0.75, wide, tall), finish, axes=np.array([axes, [0, 1, 0], np.cross(axes, [0, 1, 0])]), copy=i)
	for i, b in enumerate(pins):
		foot = about(b)
		low, high = (turned(at(b, v)[None])[0] * k for v in (0.2, 0.8))
		for j, w in enumerate((-1.95, 1.95)):
			plate = np.array([high, foot + [-0.2, 0, 0.75], foot + [0.55, 0, 0.45], foot + [0.55, 0, -0.45], foot + [-0.2, 0, -0.75], low])
			rows = np.array([plate + [0, w - 0.13, 0], plate + [0, w + 0.13, 0]]) * k
			m.loft(node, f"bay.lug.{word}", rows, "paint", closed=True, smooth=False, copy=2 * i + j)
			for r in (0, 1):
				m.cap(node, f"bay.lug.{word}.{r}", rows[r], "paint", rows[1 - r].mean(0), copy=2 * i + j)
		core = np.array([at(b, 0.42), at(b, 0.58), at(b, 0.58, 2.4), at(b, 0.42, 2.4)])          # dark, so that no light passes the two holes in line
		rows = np.array([turned(core + [0, w, 0]) for w in (-1.8, 1.8)])
		m.loft(node, f"bay.core.{word}", rows, "dark", closed=True, smooth=False, copy=i)
		m.tube(node, f"bay.pin.{word}", np.array([foot - [0, 2.2, 0], foot + [0, 2.2, 0]]) * k, 0.32, "bare", columns=10, copy=i)


def bow(front, count=7):
	"""A round nose through three rows of points: top, foremost, bottom."""
	a, c, d = front[:, 0], front[:, 1], front[:, 2]
	t = np.linspace(0, 1, count)[None, :, None]
	control = 2 * c - (a + d) / 2
	return (1 - t) ** 2 * a[:, None] + 2 * t * (1 - t) * control[:, None] + t * t * d[:, None]


# --- the slats --------------------------------------------------------------------------------------------------------------
def behind(high, low, count):
	"""A slat's back between its two rear edges, bowed in round the wing's nose under it."""
	n = len(high)
	return bowed(high, low, np.tile([-14.0, 0, -1.5], (n, 1)), np.tile([5.0, 0, -5.0], (n, 1)), count)


def hollow(b, x, count):
	"""The wing's nose behind a slat, clear of its back: from the lower skin round to the upper one."""
	gap = FACTS["slat"]["clear"]["value"] / wing.chord(b)
	low, high = (wing.point(v, b, side)[..., [0, 2, 1]] for v, side in ((x * 0.42 + gap, -1), (x + gap, 1)))
	up = np.array([0, 0, 0.35])
	return np.concatenate([low[:, None], behind(high - up, low + up, count - 2)[:, ::-1], high[:, None]], 1)


def slats(m):
	s = FACTS["slat"]
	first, last = s["span"]["value"]
	b = stations(first + 0.1, last - 0.1)
	x = s["chord"]["value"] / wing.root
	turn = np.radians(s["turn"]["value"])
	low = curve(b, 0.0, x * 0.42, -1, 7, 1.8)
	top = curve(b, 0.0, x, 1, 13, 1.8)
	lift = lambda rows, n: np.gradient(rows, axis=1) @ np.array([[0, 0, 1.0], [0, 0, 0], [-1.0, 0, 0]]) * n
	out = lift(top, 1)
	out = out / np.maximum(np.linalg.norm(out, axis=-1, keepdims=True), 1e-9)
	out *= np.where(out[..., 2:] < 0, -1, 1)
	proud = s["proud"]["value"]
	top = top + np.array([0, 0, proud]) * np.linspace(0, 1, 13)[None, :, None]
	back = behind(top[:, -1] - [0, 0, 0.12], low[:, -1] + [0, 0, 0.15], 9)
	ring = np.concatenate([low[:, ::-1], top[:, 1:], back], 1)
	at = low[:, -1] + np.array(s["hinge"]["value"])[[0, 0, 1]] * [1, 0, 1]
	for side, word in SIDES:
		k = np.array([1, side, 1])
		node = m.joint(f"slat_{word}", at[0] * k, None, "rotate", (at[0] - at[-1]) * k * side, "slat", [[0.0, 0.0], [1.0, turn]])
		m.loft(node, f"slat.{word}", ring * k, "paint", closed=True)
		ends(m, node, f"slat.{word}", ring * k, "paint", side)


# --- the tips ---------------------------------------------------------------------------------------------------------------
def tip(count=30, over=26, round_=6, under=22):
	"""The drooped tip's skin, starboard: rows from the wing's upper skin over to the outer face, down it to the sharp lower
	edge and back under to the wing's lower skin, each from the leading edge to the trailing one. Where the edge comes, too."""
	t = {k: v["value"] for k, v in FACTS["droop"].items() if k != "layout"}
	begins, corner = t["begins"], t["corner"]
	x = surfaces.spread(count + len(LAST))
	line = np.array(t["chine"], float)
	station = line[0, 0] + (wing.edge(line[-1, 1], 1) - line[0, 0]) * x     # to the trailing edge: 0.64 in past it, the traced end stood out as a point
	edge = np.column_stack([station, airframe.curved(line, 1)(station), airframe.curved(line, 2)(station)])
	outer = airframe.curved(t["outer"])(station)
	fall = airframe.curved(t["fall"])(x)
	full = 4 * x * (1 - x)     # nothing at either end of the chord

	def on(reach, a, side):
		"""The wing carried out to a share of the way across, and where its row lies."""
		b = begins + (reach - begins) * a
		lead = wing.edge(begins + (corner - begins) * a, 0)
		s = lead + (wing.edge(b[-1], 1) - lead) * x
		return b, wing.point((s - wing.spar) / wing.chord(b) + 0.58, b, side)

	top = on(outer, 1.0, 1)[1][:, 1] - t["sag"] * full
	widest = edge[:, 2] + t["widest"] * (top - edge[:, 2]) * np.minimum(1, 8 * x) * (1 - x**8)

	def upper(a, reach=outer):
		b, p = on(reach, a, 1)
		high = p[:, 1] - t["sag"] * full * min(1, 2 * a)
		return p, widest + (high - widest) * np.maximum(0, 1 - a ** t["round"]) ** fall

	rows = []
	share = 1 - (1 - np.linspace(0, 1, over)) ** 2.2
	for a in share:
		p, high = upper(a)
		high[0] = p[0, 1]
		rows.append(np.column_stack([p[:, 0], p[:, 2], high]))
	for a in np.linspace(0, 1, round_)[1:]:
		rows.append(np.column_stack([station, outer - (outer - edge[:, 1]) * a * a, widest + (edge[:, 2] - widest) * a]))
	turn, power = t["hook"]
	for a in (1 - (1 - np.linspace(0, 1, under)) ** 1.8)[::-1][1:]:
		b, p = on(edge[:, 1], a, -1)
		out = np.clip((b - turn) / np.maximum(edge[:, 1] - turn, 0.1), 0, 1)
		low = p[:, 1] + (edge[:, 2] - p[:, 1]) * (1 - (1 - out**2) ** (power + (0.5 - power) * x**6))
		q, high = upper(a, edge[:, 1])
		low = np.minimum(low, high - (q[:, 1] - p[:, 1]) * (0.35 + 0.65 * (1 - a**6)) * (1 if a < 1 else 0))     # never up through the skin over it
		low[0] = p[0, 1]
		rows.append(np.column_stack([p[:, 0], p[:, 2], low]))
	return np.array(rows), over - 1 + round_ - 1


def tips(m):
	"""The outermost wing: its upper skin rolls over into an upright outer face, its lower one curls down to the face's sharp lower edge."""
	rows, edge = tip()
	inside = (rows[0].mean(0) + rows[-1].mean(0)) / 2
	for side, word in SIDES:
		k, node = np.array([1, side, 1]), f"wing_{word}"
		m.loft(node, f"tip.{word}", rows[: edge + 1] * k, "paint", inside=inside * k)
		skin = mesh.Part()
		m.loft(skin, f"tip.under.{word}", rows[edge:] * k, "paint", facing=(0, 0, -1))
		foot = fairing(m, side, word)
		m.add(node, mesh.window(skin, foot, lambda p: np.asarray(p)[..., :2] * [1, side], lambda c, n: n[:, 2] < 0)[1])
		m.cap(node, f"tip.edge.{word}", rows[:, -1] * k, "paint", inside=inside * k)


def fairing(m, side, word):
	"""The box the tip's dispensers stand in: a flat face that hangs out of the lower skin, rounded ahead and run out aft.
	Returns the outline within which it stands in the skin's place, [FS, BL] to starboard."""
	f = FACTS["droop"]["fairing"]["value"]
	(s0, b0, w0), (rise, out) = f["level"], f["rise"]
	face = lambda s, b: w0 + rise * (s - s0) + out * (b - b0)
	front, (first, last), aft, (near, far) = f["front"], f["face"], f["aft"], f["across"]
	middle = (near + far) / 2
	rows = []
	for s in np.unique(np.concatenate([front + (first - front) * (1 - np.cos(np.linspace(0.12, np.pi / 2, 9))), np.linspace(first, last, 12), np.linspace(last, aft - 0.15, 9)])):
		ahead = np.sqrt(max(0.0, 1 - ((first - s) / (first - front)) ** 2)) if s < first else 1.0
		behind = np.clip((s - last) / (aft - last), 0, 1)
		one, two = middle + (near - middle) * ahead, middle + (far - middle) * ahead
		one, two = one + (f["apex"] - one) * behind**1.6, two + (f["apex"] - two) * behind**1.2
		skin = lambda b: float(under(s, b))
		drop = lambda b: skin(b) - face(s, b)
		shape = (1 - behind**1.7) * min(1.0, 0.25 + ahead)
		low = [skin(b) - max(0.05, drop(b)) * shape - 0.04 for b in (one, two)]
		foot = one - f["lean"] * max(0.0, skin(one) - low[0])
		turn = min(0.12, (two - one) / 5)     # its corners' round, less where it runs out to a point
		rows.append([(s, foot, float(under(s, foot)) + 0.3), (s, one - turn, low[0] + 0.12), (s, one + turn, low[0]), (s, (one + two) / 2, sum(low) / 2), (s, two - turn, low[1]), (s, two + 0.05, low[1] + 0.12), (s, two + 0.25, skin(two) + 0.4)])
	rows = np.array(rows)
	inner = rows[(rows[:, 0, 0] > front + 0.8) & (rows[:, 0, 0] < aft - 1.5)]
	foot = np.concatenate([inner[:, 1, :2] + [0, 0.1], inner[::-1, 5, :2] - [0, 0.15]])
	rows = rows * [1, side, 1]
	node = f"wing_{word}"
	m.loft(node, f"tip.box.{word}", rows, "paint", inside=rows.mean((0, 1)) + [0, 0, 6], smooth=False)
	for i, end in ((0, "a"), (-1, "b")):
		m.cap(node, f"tip.box.{word}.{end}", rows[i], "paint", rows.mean((0, 1)))
	return foot


def under(s, b, cache={}):
	"""The waterline of the tip's lower skin at a station and buttline, starboard, off the built rows."""
	if "p" not in cache:
		rows, edge = tip()
		cache["p"] = rows[edge:].reshape(-1, 3)
	p = cache["p"]
	d = (p[:, 0] - s) ** 2 + (p[:, 1] - b) ** 2
	i = np.argsort(d)[:12]
	a = np.column_stack([np.ones(len(i)), p[i, 0] - s, p[i, 1] - b])
	k = 1 / (d[i] + 0.05)
	return np.linalg.lstsq(a * k[:, None], p[i, 2] * k, rcond=None)[0][0]


def shoes(m, node, side, word):
	"""The plates that carry the wing's skins a little way over the aileron's nose, at its hinges to the wing."""
	k = np.array([1, side, 1])
	for i, (way, (b0, b1), (s0, s1)) in enumerate(FACTS["shoes"]["at"]):
		s = np.linspace(s0, s1, 7)
		b = np.array([b0, b1])
		z = np.array([[float(wing.skin(v, q, way)) for q in b] for v in s])
		off = FACTS["shoes"]["clear"][i] * np.clip((s - FACTS["aileron"]["lip"]["value"]) / (s1 - FACTS["aileron"]["lip"]["value"]), 0, 1)[:, None]
		rows = lambda by: np.stack([np.repeat(s[:, None], 2, 1), np.tile(b, (len(s), 1)), z + way * (by + off)], -1)
		out, back = rows(FACTS["shoes"]["thick"]), rows(0.03)
		m.loft(node, f"shoe.{word}", np.concatenate([out, back[:, ::-1]], 1) * k, "paint", closed=True, smooth=False, copy=i)
		for r in (0, -1):
			m.cap(node, f"shoe.{word}.end", np.concatenate([out[r], back[r][::-1]]) * k, "paint", out.mean((0, 1)) * k, copy=2 * i + r)


def fence(m, side, word):
	"""The plate standing round the leading edge at the slat's outer end."""
	f = FACTS["fence"]
	k = np.array([1, side, 1])
	line = np.array(f["outline"] + f["within"], float)
	sheet = lambda b: np.column_stack([line[:, 0], np.full(len(line), b), line[:, 1]]) * k
	one, two = sheet(f["at"] - f["thick"] / 2), sheet(f["at"] + f["thick"] / 2)
	m.loft("airframe", f"fence.edge.{word}", np.array([one, two]), "paint", closed=True, smooth=False)
	for i, (ring, other) in enumerate(((one, two), (two, one))):
		m.cap("airframe", f"fence.{word}", ring, "paint", other.mean(0), copy=i)


def cover(m, side, word):
	"""The ridged cover over the joint between the middle wing and the outer one, on both their skins."""
	f = FACTS["cover"]
	k = np.array([1, side, 1])
	(s0, s1), (b0, b1), ridge, rise = f["along"], f["across"], f["ridge"], f["rise"]
	s = np.unique(np.concatenate([np.linspace(s0, s1, 18), [s0 + f["slope"], s1 - f["slope"]]]))
	up = np.interp(s, [s0, s0 + f["slope"], s1 - f["slope"], s1], [0, 1, 1, 0])
	b = np.array([b0, ridge - 0.5, ridge + 0.5, b1])
	z = np.array([[float(wing.skin(v, q, 1)) for q in b] for v in s]) + up[:, None] * np.array([0.12, 1, 1, 0.12]) * rise
	low = np.array([[float(wing.skin(v, q, 1)) - 0.3 for q in (b1, b0)] for v in s])
	rows = np.stack([np.repeat(s[:, None], 6, 1), np.tile([*b, b1, b0], (len(s), 1)), np.concatenate([z, low], 1)], -1)
	m.loft("airframe", f"cover.{word}", rows * k, "paint", closed=True, along=1, smooth=False)
	ends(m, "airframe", f"cover.{word}", rows * k, "paint", side)


def roomed(part, side):
	"""A stretch of wing less what the gear pod's well takes of its leading edge and underside, all of it inside the pod."""
	r = pods.ROOM
	out = []
	for field in (lambda v: v[:, 2] - r["top"], lambda v: v[:, 0] - r["aft"], lambda v: v[:, 1] * side - (pods.MIDDLE + r["wide"]), lambda v: pods.MIDDLE - r["wide"] - v[:, 1] * side):
		part, rest = mesh.clip(part, field)
		out.append(rest)
	return mesh.joining(*out)


def fit(m):
	f, a, s = FACTS["flap"], FACTS["aileron"], FACTS["slat"]
	crank = wing.crank
	inner, outer = f["inner"]["value"], f["outer"]["value"]
	first, last = a["bay"]["value"]
	for side, word in SIDES:
		m.joint(f"wing_{word}", (wing.spar, side * crank, wing.height), None, "morph")
		node = f"wing_{word}"
		near, far = s["span"]["value"]
		box(m, "airframe", f"middle.root.{word}", np.linspace(12, near, 3), "edge", side, closed=(False, False))
		box(m, "airframe", f"middle.root.slat.{word}", np.linspace(near, inner[0], 3), "edge", side, closed=(False, True), slatted=((0, 1),))
		box(m, "airframe", f"middle.slat.{word}", stations(inner[0], far), "flap", side, closed=(True, False), slatted=((-1, -1),))
		for where, name, b, rear, closed in (("airframe", "middle", stations(far, inner[1]), "flap", (False, True)), ("airframe", "middle.end", np.linspace(inner[1], crank, 2), "edge", (True, False)),
				(node, "outer.root", np.linspace(crank, outer[0] + 0.01, 2), "edge", (False, True))):
			piece = mesh.Part()
			box(m, piece, f"{name}.{word}", b, rear, side, closed=closed)
			m.add(where, roomed(piece, side))
		box(m, node, f"outer.{word}", stations(outer[0], outer[1]), "flap", side)
		(one, two), (part, cut), = FACTS["stub"]["span"], FACTS["stub"]["cut"]
		box(m, node, f"outer.mid.{word}", np.array([one, part]), "edge", side, beside=("flap", "aileron"), end=cut[0])
		box(m, node, f"outer.mid.far.{word}", np.array([part, two]), "edge", side, beside=("flap", "aileron"), end=cut[1])
		box(m, node, f"outer.brake.{word}", stations(first, last), "aileron", side)
		box(m, node, f"outer.end.{word}", np.linspace(last, FACTS["droop"]["begins"]["value"], 2), "edge", side, closed=(True, False), beside=("aileron", "tip"))
		shoes(m, node, side, word)
		fence(m, side, word)
		cover(m, side, word)
	flaps(m)
	ailerons(m)
	slats(m)
	tips(m)
