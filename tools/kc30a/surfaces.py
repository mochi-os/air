# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The KC-30A's moving surfaces on the wing: slats, flaps, spoilers, ailerons and
# the flap track fairings' aft parts. Each is cut out of the built skin
# (cuts.py), so it keeps the wing's shape and paint, and given what the skin
# hid: the flaps' noses, the slats' backs, the wing's own nose behind them, the
# cove the flaps run out of. The port side's hidden faces are drawn and mirrored
# for the starboard. Shapes and motions are numpy only, so they can be measured
# without Blender.
import json
import math
from pathlib import Path

import numpy as np

import airframe as shape
from mesh import Part, cap, loft

metres = shape.metres
SPEC = {k: v["value"] for k, v in shape.LAYOUT["surfaces"].items()}
_marks = {k: json.loads((Path(__file__).resolve().parent / "markings.json").read_text())[k]["value"] for k in ("wing", "below")}
KINK = float(_marks["wing"]["kink"]["at"])
SHELF = 44.0    # millimetres from the upper skin down to the cove's roof


def turned(v, way, angle):
	# Points turned about a line's way through nothing, in the working frame's own hand
	v = np.asarray(v, float)
	return v * math.cos(angle) + np.cross(way, v) * math.sin(angle) + np.multiply.outer(v @ way, way) * (1 - math.cos(angle))


class Move:
	# How a surface goes from rest: at each input a turn about a line's way
	# through its origin and a slide, port side, working frame, millimetres
	def __init__(self, origin, way, direction, keys):
		self.origin, self.way, self.direction = (np.asarray(v, float) for v in (origin, way, direction))
		self.way = self.way / np.linalg.norm(self.way)
		self.keys = np.array(keys, float)

	def at(self, value):
		return tuple(float(np.interp(value, self.keys[:, 0], self.keys[:, k])) for k in (1, 2))

	def __call__(self, points, value):
		turn, slide = self.at(value)
		return turned(np.asarray(points, float) - self.origin, self.way, turn) + self.origin + self.direction * slide

	def back(self, points, value):
		# where a point of the wing lies on the surface when it stands there
		turn, slide = self.at(value)
		return turned(np.asarray(points, float) - self.origin - self.direction * slide, self.way, -turn) + self.origin


def _out(name):
	# One of the CAD's lines across the wing, its station by the distance out, run on straight past its ends
	p = np.asarray(shape.LINES[name], float)[:, ::-1]
	p = p[np.argsort(p[:, 0], kind="stable")]
	fore, aft = ((p[k] - p[j]) / (p[k, 0] - p[j, 0]) * 500 for k, j in ((1, 0), (-1, -2)))
	return shape.table(np.vstack([p[0] - fore, p, p[-1] + aft]))


_slat, _spoiler, _inner, _outer = (_out(n) for n in ("slat", "spoiler_front", "flap_inner", "flap_outer"))
_joint = shape.table(_marks["below"]["flap"])
_end = shape.table(shape.LINES["flap_end"])      # how far out the outer flap ends at a station
_aileron = np.asarray(shape.LINES["aileron"], float)
_aileron = _aileron[np.argsort(_aileron[:, 1])]


def shroud(y):
	# The edge the upper skin ends on over the flaps, the spoilers' own too
	y = np.asarray(y, float)
	return np.where(y < KINK, _inner(y), _outer(y))


def _over(name):
	# The shroud's edge over one flap alone
	return _inner if name == "inner" else _outer


def lip(y):
	# The edge the lower skin ends on ahead of the flaps
	return shape.WING_AFT(y) + _joint(y)


def aileron(y):
	# The ailerons' front edge, run on inboard to the flap's end
	y, (s, o) = np.asarray(y, float), _aileron[0]
	slope = (_aileron[1, 0] - s) / (_aileron[1, 1] - o)
	return np.where(y < o, s + (y - o) * slope, np.interp(y, _aileron[:, 1], _aileron[:, 0]))


def skin(y, s, side):
	# The wing's height at a span and station, on its upper (1) or lower (-1) side
	fore, aft = shape.WING_FORE(y), shape.WING_AFT(y)
	return shape.wing(y, np.clip((np.asarray(s, float) - fore) / (aft - fore), 0, 1), side)[..., 2]


# --- motions ----------------------------------------------------------------
def _screw(p, q, near):
	# The line a rigid move of points p to q turns about: a point of it nearest `near`, its way, the turn, and the slide along it
	u, _, v = np.linalg.svd((p - p.mean(0)).T @ (q - q.mean(0)))
	r = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
	t = q.mean(0) - r @ p.mean(0)
	angle = math.acos((np.trace(r) - 1) / 2)
	way = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]]) / (2 * math.sin(angle))
	along = float(t @ way)
	middle, *_ = np.linalg.lstsq(np.eye(3) - r, t - way * along, rcond=None)
	return middle + way * ((near - middle) @ way), way, angle, along


def slat(name):
	# A slat runs out on a round track: about the one line that carries it from in to fully out
	spec, all_ = SPEC["slats"][name], SPEC["slats"]
	spans = np.linspace(3900, all_["gap"][0][0], 8) if name == "inner" else np.linspace(all_["gap"][1][0], all_["tip"][0], 12)
	rows = []
	for y in spans:
		fore, back = float(shape.WING_FORE(y)), float(_slat(y))
		s = fore + (back - fore) * (1 - np.linspace(0, 1, 20)) ** 2
		rows += [np.stack([s, np.full(20, y), skin(y, s, 1)], -1)]
	p = np.vstack(rows)
	way = np.array(spec["axis"], float) / np.linalg.norm(spec["axis"])
	at = np.array([shape.WING_FORE(spec["at"]), spec["at"], shape.FORE_HEIGHT(spec["at"])], float)
	turn = math.radians(spec["turn"])
	if turned([-500.0, 0, 0], way, turn)[2] > 0:   # nose down
		turn = -turn
	forward = np.array([-1, way[0] / way[1], 0])
	travel = forward / np.linalg.norm(forward) * spec["forward"] - [0, 0, spec["down"]]
	share = 1 + spec["taper"] * np.clip((p[:, 1:2] - 18000) / 10000, -1, 1.04)
	middle, way, turn, along = _screw(p, turned(p - at, way, turn) + at + travel * share, p.mean(0))
	return Move(middle, way, way * np.sign(along), [[0, 0, 0], [turn, turn, abs(along)]])


def chord_nose(name, y):
	# The flap's hidden nose, its line in plan: a chord ahead of the trailing
	# edge, short of the gear's bay and never behind the lower skin's edge
	spec, y = SPEC["flaps"][name], np.asarray(y, float)
	edge = shape.WING_AFT(y)
	if name == "inner":   # the edge's own line, without its turn at the kink
		a, b = spec["rise"]
		edge = shape.WING_AFT(a) + (shape.WING_AFT(b) - shape.WING_AFT(a)) * (y - a) / (b - a)
	s = edge - spec["chord"] - spec["taper"] * (y - spec["at"])
	if name == "inner":
		return _smooth(s, SPEC["flaps"]["wall"], 60)
	return -_smooth(-s, -(lip(y) - 110), 60)


def _smooth(a, b, over):
	# The greater of two, rounded where they cross
	return (a + b + np.sqrt((a - b) ** 2 + over**2)) / 2


def flap(name):
	spec, all_ = SPEC["flaps"][name], SPEC["flaps"]
	(a, b), y, turn = spec["rise"], float(spec["at"]), math.radians(all_["turn"])
	way = np.array([spec["slope"], 1, float(shape.AFT_HEIGHT(b) - shape.AFT_HEIGHT(a)) / (b - a)])
	way /= np.linalg.norm(way)
	if turned([-1000.0, 0, 0], way, turn)[2] < 0:   # the edge down, the nose up about it
		way = -way
	edge = np.array([shape.WING_AFT(y), y, shape.AFT_HEIGHT(y)], float)
	s = float(chord_nose(name, y))
	nose = np.array([s, y, float(skin(y, s, -1) * 0.6 + skin(y, s, 1) * 0.4)])
	travel = turned(nose - edge, way, turn) + edge + [spec["aft"], -spec["aft"] * spec["slope"], -spec["drop"]] - nose
	size = float(np.linalg.norm(travel))
	return Move(nose, way, travel / size, [[math.radians(v), math.radians(v), k * size] for v, k in all_["share"]])


def _hinge(points, turn, lowers=None):
	# A plain hinge along two points, its way set so that a positive turn raises (or lowers) what lies aft of it
	a, b = (np.asarray(p, float) for p in points)
	way = (b - a) / np.linalg.norm(b - a)
	if (turned([1000.0, 0, 0], way, 0.1)[2] < 0) != bool(lowers):
		way = -way
	low, high = turn
	return Move((a + b) / 2, way, way, [[low, low, 0], [0, 0, 0], [high, high, 0]] if low < 0 else [[0, 0, 0], [high, high, 0]])


def spoiler(k):
	a, b = SPEC["spoilers"]["spans"][k]
	return _hinge([(float(_spoiler(y)), y, float(skin(y, _spoiler(y), 1))) for y in (a, b)], (0, math.radians(SPEC["spoilers"]["turn"][k])))


def pivot(y):
	# The ailerons' hinge line, close over the lower skin
	s, share = float(aileron(y)), SPEC["ailerons"]["hinge"]
	return np.array([s, float(y), float(skin(y, s, -1) * (1 - share) + skin(y, s, 1) * share)])


def ailerons(k):
	split, turn = SPEC["ailerons"]["split"], math.radians(SPEC["ailerons"]["turn"])
	a, b = ((20109.0, split), (split, 27816.0))[k]
	return _hinge([pivot(a), pivot(b)], (-turn, turn), True)


def fairing(number):
	spec = SPEC["tracks"][str(number)]
	(s, z), y, whole = spec["hinge"], shape.TRACKS[number], SPEC["flaps"]["turn"]
	move = _hinge([(s, y - 100, z), (s, y + 100, z)], (0, math.radians(spec["turn"])), True)
	# as the flap goes: by its slide as much as by its turn
	return Move(move.origin, move.way, move.way, [[math.radians(v), math.radians(spec["turn"]) * (k + v / whole) / 2, 0] for v, k in SPEC["flaps"]["share"]])


MOVES = {"slat_inner": slat("inner"), "slat_outer": slat("outer"), "flap_inner": flap("inner"), "flap_outer": flap("outer"), "spoiler_inner": spoiler(0), "spoiler_outer": spoiler(1), "aileron_inner": ailerons(0), "aileron_outer": ailerons(1), **{f"flap_track_{n}": fairing(n) for n in shape.TRACKS}}
DRIVES = {"slat": "slat", "flap": "flap", "spoiler": "spoiler.left", "aileron": "aileron.left"}
KINDS = ("slat_", "flap_", "spoiler_", "aileron_")                                       # how their nodes' names begin
WELLS = ("well_slot_", "well_slat_", "well_flap_", "well_cove", "well_shroud_", "well_spoiler_", "well_aileron_", "well_hollow")   # and what they uncover
OUT = {"slat": math.radians(SPEC["slats"]["inner"]["turn"]), "flap": math.radians(SPEC["flaps"]["turn"]), "spoiler.left": 0.45, "spoiler.right": 0.45}   # the pose that is seen in


# --- the sections the skin hides --------------------------------------------
def _smoothed(points, count):
	# A run of points as a curve through them, read closer where it turns
	p = np.asarray(points, float)
	at = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	read = lambda t: np.stack([shape.curved(np.stack([at, c], -1))(t) for c in p.T], -1)
	fine = np.linspace(0, at[-1], 400)
	way = np.unwrap(np.arctan2(*np.gradient(read(fine), axis=0).T))
	bend = np.concatenate([[0], np.cumsum(np.abs(np.diff(way)))])
	share = fine / at[-1] + bend / max(bend[-1], 1)
	return read(np.interp(np.linspace(0, share[-1], count), share, fine))


SLOT = (4.0, 30.0)   # how far over the wing's own nose the slat's edge passes: in, and more as it runs out


def behind_slat(name, y, off=0.0, count=34):
	# The wing's own nose behind a slat at a span, from the upper skin's edge
	# round to the lower one's: (station, height). It passes under the way the
	# slat's own edge takes; off: the slat's back, that far out from it at its
	# edges and three times as far between, so that it turns clear of the nose
	move, spec = MOVES[f"slat_{name}"], SPEC["slats"]
	fore, chord = float(shape.WING_FORE(y)), float(shape.WING_AFT(y) - shape.WING_FORE(y))
	back, low = float(_slat(y)), fore + spec["lip"] * chord
	full = move.keys[-1, 0]
	edge = np.array([back, y, float(skin(y, back, 1))])
	upper = [(back, edge[2] - spec["edge"] - 1)]
	for t in (0.12, 0.25, 0.4, 0.55, 0.7, 0.85, 1.0):
		q = move(edge, t * full)
		deep = float(skin(q[1], q[0], 1)) - q[2] + SLOT[0] + (SLOT[1] - SLOT[0]) * t * min(chord / 6000, 1.2)
		s = q[0] + float(shape.WING_FORE(y) - shape.WING_FORE(q[1]))   # the same distance behind this span's own nose
		upper.append((s, float(skin(y, s, 1)) - deep))
	last, before = (np.array(upper[k]) for k in (-1, -2))
	under = [(low, float(skin(y, low, -1)) + spec["edge"] + 1)]
	bottom = min(low - 0.02 * chord, last[0] + 0.02 * chord)
	for t in (0.35, 0.7, 1.0):
		s = low + (bottom - low) * t
		under.append((s, float(skin(y, s, -1)) + spec["edge"] + 1 + 0.0044 * chord * t))
	foot, after = np.array(under[-1]), np.array(under[-2])
	tall = last[1] - foot[1]
	nose = np.array([min(last[0], foot[0]) - max(0.42 * tall, 30.0), foot[1] + 0.42 * tall])
	def bend(a, way, b):   # from an edge, the way it runs, round to the nose, upright there
		way = way / np.linalg.norm(way)
		reach = (b[0] - a[0]) / min(way[0], -0.3) * 0.62
		c = a + way * reach
		c[1] = max(c[1], b[1] + 0.12 * tall) if a[1] > b[1] else min(c[1], b[1] - 0.12 * tall)
		d = b + [0, (c[1] - b[1]) * 0.9]
		u = np.linspace(0, 1, 10)[1:-1, None]
		return (1 - u) ** 3 * a + 3 * u * (1 - u) ** 2 * c + 3 * u**2 * (1 - u) * d + u**3 * b
	p = _smoothed([*upper, *bend(last, last - before, nose), nose, *bend(foot, foot - after, nose)[::-1], *under[::-1]], count)
	if off:
		way = np.gradient(p, axis=0)
		way /= np.linalg.norm(way, axis=1)[:, None]
		run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
		ends = shape.ease(run, 0, 0.35 * run[-1]) * shape.ease(run[-1] - run, 0, 0.2 * run[-1])
		p = p + np.stack([way[:, 1], -way[:, 0]], -1) * (off * (0.4 + 2.6 * ends))[:, None]
		p[0, 0], p[-1, 0] = back, low
	return p


def _traced(name, y, points):
	# Where an edge of the wing runs over the flap at this span as the flap goes out: (station, height) on the flap at rest
	move, rows = MOVES[f"flap_{name}"], []
	for value in np.radians(np.concatenate([[0.0, 0.8, 1.6, 2.6, 4, 6], np.linspace(8, SPEC["flaps"]["turn"], 9)])):
		line = move.back(points, value)
		k = np.argsort(line[:, 1])
		rows.append([np.interp(y, line[k, 1], line[k, c]) for c in (0, 2)])
	return np.array(rows)


def _edge(name, side):
	# The wing's edge over (1) or under (-1) a flap, the face it turns to it
	a, b = SPEC["flaps"][name]["ends"]
	y = np.linspace(a - 500, (b or 19407) + 500, 40)
	if side > 0:
		s = _over(name)(y)
		return np.stack([s, y, skin(y, s, 1) - SPEC["spoilers"]["thick"][0]], -1)
	s = lip(y)
	return np.stack([s, y, skin(y, s, -1) + 8], -1)


_EDGES = {(n, k): _edge(n, k) for n in ("inner", "outer") for k in (1, -1)}


def hidden(name, y):
	# The part of a flap the wing hides with it up, from the shroud's edge over
	# the top, round the nose and back under to the lower skin's edge: (station, height)
	top, foot, nose = float(shroud(y)), float(lip(y)), float(chord_nose(name, y))
	upper, lower = (lambda s: skin(y, s, 1)), (lambda s: skin(y, s, -1))
	chord = float(shape.WING_AFT(y)) - nose
	over, under = (_traced(name, y, _EDGES[name, k]) for k in (1, -1))
	s = np.linspace(nose, foot, 30)
	held = lambda rows, base, sign: lambda v: np.interp(v, rows[np.argsort(rows[:, 0]), 0], ((rows[:, 1] - base(rows[:, 0])) * sign)[np.argsort(rows[:, 0])])
	rise = held(under[under[:, 0] > nose - 200], lower, 1)   # how far over the lower skin's line the lip runs
	clear = np.maximum.accumulate((rise(s) + 10)[::-1])[::-1] * np.clip((foot - s) / 25, 0, 1)
	raised = lambda v: np.interp(v, s, clear)
	whole = float(upper(nose) - lower(nose))
	deep = max(whole - float(raised(nose)) - SPEC["flaps"]["thick"] * chord, 64.0)
	t = np.linspace(top, nose, 40)
	depth = 15 * np.clip((top - t) / 25, 0, 1) + (deep - 15) * ((top - t) / (top - nose)) ** 1.6
	depth = np.maximum(depth, (held(over[over[:, 0] > nose - 200], upper, -1)(t) + 10) * np.clip((top - t) / 25, 0, 1))
	sunk = lambda v: np.interp(v, t[::-1], depth[::-1])
	# rounded off to the nose within what the two edges leave
	tall = float(upper(nose) - sunk(nose) - lower(nose) - raised(nose))
	ends = min(nose + 0.75 * tall, top - 90), min(nose + 0.75 * tall, foot - 40)
	def side(v, k):
		a, b = float(upper(v) - sunk(v)), float(lower(v) + raised(v))
		middle = b + 0.42 * (a - b)
		share = math.sqrt(max(1 - ((ends[k] - v) / (ends[k] - nose)) ** 2, 0)) if v < ends[k] else 1.0
		return middle + ((a, b)[k] - middle) * share
	fore = [nose + (e - nose) * (1 - np.sin(np.linspace(math.pi / 2, 0, 12))) for e in ends]
	a = [(v, side(v, 0)) for v in [top - 25, *np.linspace(top - 70, ends[0], 12)[:-1], *fore[0][::-1]]]
	b = [(v, side(v, 1)) for v in [*fore[1][1:], *np.linspace(ends[1], foot - 14, 8)[1:]]]
	return np.array([(top, float(upper(top))), *a, *b, (foot, float(lower(foot)))])


def wall(name, y):
	# How far forward the cove runs: clear of the flap's nose
	return float(chord_nose(name, y)) - 28


def cove(name, y):
	# The cove a flap runs out of, from the spoilers' front edge down it, along
	# under the skin to its front wall, down that and aft to the lower skin's edge
	front, back, foot = float(_spoiler(y)), wall(name, y), float(lip(y))
	up, low = (lambda s: float(skin(y, s, 1))), (lambda s: float(skin(y, s, -1)))
	roof = [(front + (back - front) * t, up(front + (back - front) * t) - SHELF - 2 * t) for t in np.linspace(0, 1, 5)]
	floor = [(back + (foot - back) * t, low(back + (foot - back) * t) + 18 - 12 * t * t) for t in np.linspace(0, 1, 7)]
	return np.array([(front, up(front)), *roof, *floor, (foot, low(foot))])


def lining(y, edge=shroud):
	# The underside of the fixed skin over the flaps: its edge, then forward to the spoilers' front line
	thin, thick = SPEC["spoilers"]["thick"]
	s = np.linspace(float(edge(y)), float(_spoiler(y)), 8)
	return np.array([(s[0], float(skin(y, s[0], 1))), *((v, float(skin(y, v, 1)) - thin - (SHELF - thin) * k / 7) for k, v in enumerate(s))])


def rolled(y, off=0.0, count=14):
	# The ailerons' round nose at a span, from its upper edge to its lower one,
	# cut away below so that it stays in the wing with the aileron up; off: the
	# wing's hollow round it, down to a lip over the lower skin
	up, low = SPEC["ailerons"]["gap"]
	at = pivot(y)
	s, top, foot = at[0], float(skin(y, at[0], 1)), float(skin(y, at[0], -1))
	r, turn = top - at[2] + off, math.radians(SPEC["ailerons"]["turn"])
	place = lambda v: (s + r * np.cos(v), at[2] + r * np.sin(v))
	if off:
		edge = s - up / 2
		lid = float(skin(y, edge, 1))
		a = np.linspace(math.pi / 2, 1.5 * math.pi, 181)
		a = a[(place(a)[0] < edge - 4) & (place(a)[1] < lid - 3) & (place(a)[1] > skin(y, place(a)[0], -1) + 9)]
		arc = [place(v) for v in np.linspace(a[0], a[-1], count - 3)]
		floor = [(v, float(skin(y, v, -1)) + 7) for v in np.linspace(arc[-1][0] + 12, s - low / 2, 3)]
		return np.array([(edge, lid), (edge, lid - 5), *arc, *floor, (s - low / 2, float(skin(y, s - low / 2, -1)))])
	last = math.pi - turn + 0.5 * math.asin(min((at[2] - foot) / r, 1))
	arc = [place(v) for v in np.linspace(math.pi / 2, last, count)]
	arc[0] = (s + up / 2, float(skin(y, s + up / 2, 1)))
	return np.array([*arc, (s + low / 2, float(skin(y, s + low / 2, -1)))])


# --- outlines on the skin ---------------------------------------------------
def _nodes(a, b):
	# How far out a line's corners stand between two ends: on the wing's own rings
	low, high = min(a, b), max(a, b)
	inner = [float(v) for v in shape.SPANS if low + 30 < v < high - 30]
	return [low, *inner, high] if a < b else [high, *inner[::-1], low]


def _on(f, y):
	# A line across the wing, straight between the wing's rings, at one or many
	k = np.clip(np.searchsorted(shape.SPANS, y, side="right") - 1, 0, len(shape.SPANS) - 2)
	a, b = shape.SPANS[k], shape.SPANS[k + 1]
	t = (y - a) / (b - a)
	return f(a) * (1 - t) + f(b) * t


def _along(f, a, b):
	return [(float(_on(f, v)), float(v)) for v in _nodes(a, b)]


def _past(y):
	return shape.WING_AFT(y) + 60


def _low(y):
	# The slats' lower edge
	return shape.WING_FORE(y) + SPEC["slats"]["lip"] * (shape.WING_AFT(y) - shape.WING_FORE(y))


def _tip(s):
	# How far out the last aileron ends at a station
	(s0, y0), (s1, y1) = SPEC["ailerons"]["outer"]
	return y0 + (y1 - y0) * (np.asarray(s, float) - s0) / (s1 - s0)


def _clear(which):
	# How far out the ailerons' own end stands at a station, by the outer flap (inner) or the wing's tip (outer):
	# off what stands beside it by what their turn about a swept hinge asks, from their front edge to the trailing one
	end, m = (_end, 1) if which == "inner" else (_tip, -1)
	y = float(end(aileron(19440.0 if which == "inner" else 27816.0)))
	a, b = float(aileron(y)), float(shape.WING_AFT(y))
	return lambda s: end(s) + m * np.interp(s, [a, b], SPEC["ailerons"]["clear"][which])


def _meets(f, end, y):
	# How far out a line across the wing meets a surface's slanted end
	for _ in range(12):
		y = float(end(_on(f, y)))
	return y


def _slant(y, back):
	# A slat's end, cut across its own line rather than along the airflow: how
	# far out it stands at a station, given where it meets the nose and how
	# much further in it stands for each 1 behind the nose there
	fore = float(shape.WING_FORE(y))
	sweep = (fore - float(shape.WING_FORE(y - 500))) / 500
	return lambda s: y - back / (1 - back * sweep) * (np.asarray(s, float) - fore)


def _root(s, y, under):
	# How far out slat 1's inner end stands so far behind the nose, from over the top (0) round to under (1)
	off, (top, nose, low) = np.asarray(s, float) - shape.WING_FORE(y), SPEC["slats"]["root"]
	over = np.interp(off, [0, 20, 73, 516, float(_slat(top) - shape.WING_FORE(top))], [nose, 3660, 3600, 3525, top])
	return over + under * (np.interp(off, [0, 90, 266, float(_low(low) - shape.WING_FORE(low))], [nose, 3770, 3825, low]) - over)


def _flank(s, z):
	# How far out the body's side stands beside the flaps
	p = np.array([shape.fuselage(float(s), v) for v in np.linspace(math.pi * 0.35, math.pi * 0.8, 60)])[:, -2:]
	p = p[np.argsort(p[:, 1])]
	return float(np.interp(z, p[:, 1], p[:, 0]))


def _foot(edge, y, side):
	# The inner flap's root end on one side of the wing, from the edge it leaves the wing by to its trailing edge and past
	# it: beneath, along the body's side wherever that stands further in, so that nothing fixed is left beside it there
	beside = lambda s, k: min(y, _flank(s, float(skin(y, s, k))) - 4)
	last = float(_on(shape.WING_AFT, y))
	end = beside(last, -1)
	if side > 0:
		run = [(float(_on(edge, y)), float(y))]
	else:
		run = [(float(s), beside(s, -1)) for s in np.linspace(float(_on(edge, y)), last, 9)[:-1]]
		run[0] = float(_on(edge, run[0][1])), run[0][1]
	return [*run, (float(_on(shape.WING_AFT, end)), end), (float(_on(_past, end)), end)]


def outlines():
	# What is cut from the upper and the lower skin, port side: {node: its
	# edges, each a run of (station, out)}. "edge" is the one it leaves the
	# wing by, from the root out, "far" the one beyond the wing's own, "inner"
	# and "outer" its ends, from edge to far
	out = {}
	across = lambda f, g, end, y0, y1: [(float(_on(f, y0)), y0), *[(float(s), float(end(s))) for s in np.linspace(_on(f, y0), _on(g, y1), 8)[1:-1]], (float(_on(g, y1)), y1)]
	top, nose, low = SPEC["slats"]["root"]
	ends = SPEC["slats"]["gap"][0], SPEC["slats"]["gap"][1], SPEC["slats"]["tip"]
	ahead, fore = lambda y: shape.WING_FORE(y) - 80, lambda y: float(shape.WING_FORE(y))
	split = SPEC["ailerons"]["split"]
	(y0, y1), (y2, _) = (SPEC["flaps"][n]["ends"] for n in ("inner", "outer"))
	straight = lambda f, g, y: [(float(_on(f, y)), y), (float(_on(g, y)), y)]
	for side, edge, line, y, gap_ in ((1, _slat, _over, top, SPEC["ailerons"]["gap"][0]), (-1, _low, lambda name: lip, low, SPEC["ailerons"]["gap"][1])):
		mine = out[side] = {}
		near = [(fore(3525) + 516, 3525.0), (fore(3600) + 73, 3600.0), (fore(3660) + 20, 3660.0), (fore(nose), float(nose))] if side > 0 else [(fore(3825) + 266, 3825.0), (fore(3770) + 90, 3770.0), (fore(nose), float(nose))]
		a, b, c = ([_meets(line_, _slant(*end), float(end[0])) for line_ in (edge, ahead)] for end in ends)
		slanted = lambda at: [(float(_on(line_, v)), v) for line_, v in zip((edge, ahead), at)]
		mine["slat_inner"] = {"edge": _along(edge, y, a[0]), "far": _along(ahead, nose, a[1]), "inner": [(float(_on(edge, y)), float(y)), *near, (float(_on(ahead, nose)), float(nose))], "outer": slanted(a)}
		mine["slat_outer"] = {"edge": _along(edge, b[0], c[0]), "far": _along(ahead, b[1], c[1]), "inner": slanted(b), "outer": slanted(c)}
		f, g = line("inner"), line("outer")
		foot = _foot(f, y0, side)
		mine["flap_inner"] = {"edge": _along(f, foot[0][1], y1), "far": _along(_past, foot[-1][1], y1), "inner": foot, "outer": straight(f, _past, y1)}
		mine["slot"] = {"edge": [*_along(f, y1, KINK), *_along(g, KINK, y2)[int(f is g):]], "far": _along(_past, y1, y2), "inner": straight(f, _past, y1), "outer": straight(g, _past, y2)}
		y3, y4 = _meets(g, _end, 19440.0), _meets(_past, _end, 19470.0)
		mine["flap_outer"] = {"edge": _along(g, y2, y3), "far": _along(_past, y2, y4), "inner": straight(g, _past, y2), "outer": across(g, _past, _end, y3, y4)}
		if side > 0:
			(a, b), (c, _) = SPEC["spoilers"]["spans"]
			mine["spoiler_inner"] = {"edge": _along(_spoiler, a, b), "far": _along(f, a, b), "inner": straight(_spoiler, f, a), "outer": straight(_spoiler, f, b)}
			d = _meets(_spoiler, _end, 19400.0)
			mine["spoiler_outer"] = {"edge": _along(_spoiler, c, d), "far": _along(g, c, y3), "inner": straight(_spoiler, g, c), "outer": across(_spoiler, g, _end, d, y3)}
		front, back = (lambda y, k=k: aileron(y) + k * gap_ / 2 for k in (1, -1))
		in_, out_ = _clear("inner"), _clear("outer")
		(i, p, inner, q, rear), (o, r, outer, t, last) = ([_meets(back, end, v), *(_meets(f_, e, v) for f_ in (front, _past) for e in (end, mine_))] for end, mine_, v in ((_end, in_, 19450.0), (_tip, out_, 27800.0)))
		mine["aileron_inner"] = {"edge": _along(front, inner, split), "far": _along(_past, rear, split), "inner": across(front, _past, in_, inner, rear), "outer": straight(front, _past, split)}
		mine["aileron_outer"] = {"edge": _along(front, split, outer), "far": _along(_past, split, last), "inner": straight(front, _past, split), "outer": across(front, _past, out_, outer, last)}
		at = lambda f_, y_: (float(_on(f_, y_)), y_)
		mine["crack_inner"] = {"edge": [at(front, p), at(front, inner)], "far": [at(_past, q), at(_past, rear)], "inner": across(front, _past, lambda s: _end(s) - 5, p - 5, q - 5), "outer": mine["aileron_inner"]["inner"]}   # over the flap's own line, which the flap takes first
		mine["crack_outer"] = {"edge": [at(front, outer), at(front, r)], "far": [at(_past, last), at(_past, t)], "inner": mine["aileron_outer"]["outer"], "outer": across(front, _past, _tip, r, t)}
		mine["joint"] = {"edge": _along(back, i, o), "far": [at(front, p), *mine["aileron_inner"]["edge"], *mine["aileron_outer"]["edge"][1:], at(front, r)], "inner": across(back, front, _end, i, p), "outer": across(back, front, _tip, o, r)}
	return out


def ring(edges):
	# A piece's edges as one closed line
	return [*edges["edge"], *edges["outer"][1:], *edges["far"][::-1][1:], *edges["inner"][::-1][1:-1]]


# --- laid out as meshes -----------------------------------------------------
def working(v):
	# Blender's metres back to the working frame's millimetres
	v = np.asarray(v, float)
	return np.stack([shape.ORIGIN - v[..., 0] * 1000, v[..., 1] * 1000, v[..., 2] * 1000], -1)


def _rim(sheet, line):
	# A cut piece's own corners along one of its outline's edges, in order: (station, out, height)
	p = working(np.array(sheet.vertices)[sorted({k for e in sheet.rim() for k in e})])
	line, best = np.asarray(line, float), np.full(len(p), 1e9)
	at, run = np.zeros(len(p)), 0.0
	for a, b in zip(line, line[1:]):
		long = np.linalg.norm(b - a)
		if long < 1e-6:
			continue
		t = np.clip((p[:, :2] - a) @ (b - a) / long**2, 0, 1)
		off = np.linalg.norm(p[:, :2] - a - t[:, None] * (b - a), axis=1)
		nearer = off < best - 1e-6
		best, at, run = np.where(nearer, off, best), np.where(nearer, run + t * long, at), run + long
	keep = np.nonzero(best < 0.6)[0]
	return p[keep[np.argsort(at[keep], kind="stable")]]


def _ring(section, y, ends=None):
	# A section's points (station, out, height) at a span, or, given how far
	# out an end stands at each (ends(stations) -> out), along that end
	if ends is None:
		p = section(y)
		return np.stack([p[:, 0], np.full(len(p), float(y)), p[:, 1]], -1)
	at = np.array([y - 60.0, y, y + 60.0])
	rows = np.array([section(v) for v in at])
	out = np.full(rows.shape[1], float(y))
	for _ in range(8):
		s = np.array([np.interp(o, at, rows[:, k, 0]) for k, o in enumerate(out)])
		out = np.clip(ends(s), at[0], at[-1])
	return np.stack([s, out, [np.interp(o, at, rows[:, k, 1]) for k, o in enumerate(out)]], -1)


def _pinned(ring_, first=None, last=None, thick=0.0):
	# A section with its ends put on the corners of the skin it meets, what lies near them raised or lowered along with
	# them. thick: how far under the upper skin's corner, and over the lower's, its next points stay
	ring_ = np.array(ring_)
	fade = np.clip(1 - np.arange(len(ring_)) / (len(ring_) / 2.5), 0, 1) ** 2
	for k, line, up in ((0, first, 1), (-1, last, -1)):
		if line is not None:
			y = ring_[k, 1]
			at = line if line.ndim == 1 else np.array([np.interp(y, line[:, 1], line[:, 0]), y, np.interp(y, line[:, 1], line[:, 2])])
			ring_[:, 2] += (at[2] - up * thick - ring_[k, 2]) * (fade if k == 0 else fade[::-1])
			ring_[k] = at
	return ring_


def _spans(a, b, *lines):
	# Where the rings between two ends stand: at every corner of the skin's edges they meet
	out = [a]
	for y in sorted(float(y) for line in lines for y in line[:, 1]):
		if out[-1] + 8 < y < b - 8:
			out.append(y)
	return [*out, b]


def _laid(part, name, rings, finish, smooth=True):
	# An open run of sections from the root out, each going round so that the side it shows lies on its left: port, y across, z up
	p = np.array(rings)
	way = p[:, -1] - p[:, 0]
	facing = np.array([way[:, 2].sum(), 0, way[:, 0].sum()])   # in Blender's axes, whose x runs forward
	long = max(1, int(np.linalg.norm(p[-1].mean(0) - p[0].mean(0)) // 2600))   # in lengths the atlas has room for
	loft(part, name, metres(p), finish, along=long, facing=facing / np.linalg.norm(facing), smooth=smooth)


def _closed(part, name, rings, finish, out):
	# A flat end over runs of points, facing out (1) or in (-1) along the span
	p = np.concatenate(rings)
	p = metres(p[[k for k in range(len(p)) if np.linalg.norm(p[k] - p[k - 1]) > 0.5]])
	cap(part, name, p, finish, p.mean(0) - [0, out * 50.0, 0])


def _walled(part, name, ring_, over, under, finish, out):
	# The end between a section round the wing's nose and the skin's edges over and under it, which bends across the
	# span: a band of triangles from the one line to the other, facing out (1) or in (-1)
	a, b = np.asarray(ring_, float), np.concatenate([over, under[::-1]])
	b = b[[k for k in range(len(b)) if k == 0 or np.linalg.norm(b[k] - b[k - 1]) > 0.5]]
	run = [np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]) for p in (a, b)]
	run = [r / r[-1] for r in run]
	p, faces, i, j = np.vstack([a, b]), [], 0, 0
	while i < len(a) - 1 or j < len(b) - 1:
		if j == len(b) - 1 or (i < len(a) - 1 and run[0][i + 1] <= run[1][j + 1]):
			face, i = (i, i + 1, len(a) + j), i + 1
		else:
			face, j = (i, len(a) + j + 1, len(a) + j), j + 1
		if np.linalg.norm(np.cross(p[face[1]] - p[face[0]], p[face[2]] - p[face[0]])) > 1:   # square millimetres, twice over
			faces.append(face)
	flat, p = p[:, [0, 2]] / 1000, metres(p)
	way = sum(np.cross(p[f[1]] - p[f[0]], p[f[2]] - p[f[0]])[1] for f in faces)
	faces = [f if way * out > 0 else f[::-1] for f in faces]
	part.add(p, faces, finish, [[tuple(map(float, flat[k])) for k in f] for f in faces], name, 0, False)


def _level(y, a, b, side, count=6):
	# The skin's own points between two stations of a span
	s = np.linspace(a, b, count)
	return np.stack([s, np.full(count, float(y)), skin(y, s, side)], -1)


def slats(parts, rim):
	room, (gap, after), tip = (SPEC["slats"][k] for k in ("room", "gap", "tip"))
	pinned = lambda r, *e: _pinned(r, *e, thick=SPEC["slats"]["edge"] + 1)
	for name, a, b in (("inner", None, gap), ("outer", after, tip)):
		top, low = (rim[side, f"slat_{name}"] for side in (1, -1))
		edges = top["edge"], low["edge"]
		for part, off, label in ((parts["wing"], 0.0, "well_slot_"), (parts[f"slat_{name}"], room, "well_slat_")):
			def section(y, name=name, off=off):   # its first and last points stand on the skin's edges
				p = behind_slat(name, y, off)
				return np.concatenate([p[:1], p, p[-1:]])

			first = _ended(section, np.linspace(3440.0, 4000.0, 8), _root) if a is None else _cut(section, *a)
			last = _cut(section, *b)
			first, last = (pinned(r, *(e[k] for e in edges)) for r, k in ((first, 0), (last, -1)))
			rings = [pinned(_ring(section, y), *edges) for y in _spans(4200.0 if a is None else first[:, 1].max() + 40, last[:, 1].min() - 40, *edges)]
			rings = [first, *_between(first, rings[0], 0, edges, pinned), *rings, *_between(last, rings[-1], -1, edges, pinned)[::-1], last]
			_laid(part, label + name, rings if off else [r[::-1] for r in rings], "door")   # the wing's nose shows its outer side, the slat its inner one
			for r, end, out in ((first, "inner", -1), (last, "outer", 1)):
				_walled(part, f"{label}{name}.{end}", r, top[end], low[end], "door", out if off else -out)


def _between(end, ring_, k, edges, pinned):
	# The rings from a slanted end to the first straight one: one at each corner of the skin's edges on the way
	share = set()
	for e in edges:
		y0, y1 = e[k, 1], ring_[0, 1]
		share |= {round(float((y - y0) / (y1 - y0)), 4) for y in e[:, 1] if min(y0, y1) + 1 < y < max(y0, y1) - 1}
	return [pinned(end + (ring_ - end) * t, *edges) for t in sorted(share)]


def _cut(section, y, back):
	# A section round the wing's nose along a slat's slanted end
	end = _slant(y, back)
	return _ended(section, np.linspace(float(end(_slat(y))) - 60, y + 60, 8), lambda s, y, under: end(s))


def _ended(section, at, end):
	# A section round the wing's nose along an end that stands end(station, out, how far round it is from over to under) out
	rows = np.array([section(v) for v in at])
	fore, out = int(np.argmin(rows[len(at) // 2 - 1, :, 0])), []
	for k in range(rows.shape[1]):
		under, y = float(shape.ease(k, fore - 6, fore + 6)), float(at.mean())
		for _ in range(24):
			s = float(np.interp(y, at, rows[:, k, 0]))
			y = 0.5 * y + 0.5 * float(np.clip(end(s, y, under), at[0], at[-1]))
		out.append((float(np.interp(y, at, rows[:, k, 0])), y, float(np.interp(y, at, rows[:, k, 1]))))
	return np.array(out)


def flaps(parts, rim):
	for name in ("inner", "outer"):
		part, (a, b), (top, low) = parts[f"flap_{name}"], SPEC["flaps"][name]["ends"], (rim[side, f"flap_{name}"] for side in (1, -1))
		section = lambda y, name=name: hidden(name, y)
		spans = _spans(a, b or 19407.0, top["edge"], low["edge"])
		rings = [_pinned(_ring(section, y), top["edge"], low["edge"]) for y in (spans if b else spans[:-1])]
		if b is None:
			rings.append(_pinned(_ring(section, 19430.0, _end), top["edge"][-1], low["edge"][-1]))
		_laid(part, f"well_flap_{name}", [r[::-1] for r in rings], "door")
		for r, end, out in ((rings[0], "inner", -1), (rings[-1], "outer", 1)):
			_closed(part, f"well_flap_{name}.{end}", [r, low[end], top[end][::-1]], "door", out)


def coves(parts, rim):
	# What the wing shows with its surfaces away: the cove, the fixed skin's underside over it and the hollow the ailerons turn in
	part, (a, b), (c, _) = parts["wing"], SPEC["flaps"]["inner"]["ends"], SPEC["flaps"]["outer"]["ends"]
	(y0, y1), (y2, _) = SPEC["spoilers"]["spans"]
	top, low = ({n: rim[side, n] for n in ("flap_inner", "slot", "flap_outer")} for side in (1, -1))
	foot = np.concatenate([low[n]["edge"] for n in low])
	lifted = [rim[1, n]["edge"] for n in ("spoiler_inner", "spoiler_outer")]

	def front(y):   # the edge the cove's roof starts at: the skin's own corners where a spoiler lifts off it
		for line in lifted:
			if line[0, 1] - 1 <= y <= line[-1, 1] + 1:
				return line

	rings = []
	for y in _spans(a, 19407.0, foot, *lifted)[:-1]:
		if abs(y - KINK) > 30:
			rings.append(_pinned(_ring(lambda v: cove("inner" if y < KINK else "outer", v), y), front(y), foot))
	at = next(k for k, r in enumerate(rings) if r[-1, 1] > KINK)
	rings[at:at] = [_pinned(_ring(lambda v, n=n: cove(n, v), KINK), None, foot) for n in ("inner", "outer")]
	rings.append(_pinned(_ring(lambda v: cove("outer", v), 19430.0, _end), lifted[1][-1], foot[-1]))
	_laid(part, "well_cove", rings, "cove")
	edge = top["flap_inner"]["edge"][0]
	_closed(part, "well_cove.inner", [rings[0], low["flap_inner"]["inner"], top["flap_inner"]["inner"][::-1], _level(a, edge[0], rings[0][0, 0], 1)], "cove", 1)
	hollow = _hollow(rim)
	# the wall at the cove's end, back to the ailerons' joint
	box = [r[r[:, 0] < e[0] - 1] for r, e in ((low["flap_outer"]["outer"], hollow[0][-1]), (np.concatenate([rim[1, "spoiler_outer"]["outer"], top["flap_outer"]["outer"]]), hollow[0][0]))]
	_closed(part, "well_cove.outer", [rings[-1], box[0], hollow[0][[-1, 0]], box[1][::-1]], "cove", -1)
	_closed(part, "well_hollow.inner", [r + [0, 3, 0] for r in (rings[-1], box[0], hollow[0][[-1, 0]], box[1][::-1])], "cove", 1)   # its back, seen past the first aileron's nose: far enough behind that the checks can tell the two sides apart at their edge
	_closed(part, "well_hollow.front", [hollow[0] + [0, 1.5, 0]], "cove", 1)   # and where the hollow stands ahead of the cove
	_laid(part, "well_hollow", hollow, "cove")
	past = [np.concatenate([rim[side, "joint"]["outer"], rim[side, "crack_outer"]["outer"]]) for side in (1, -1)]
	_closed(part, "well_hollow.outer", [hollow[-1], past[1], past[0][::-1]], "cove", -1)
	for k, (first, last) in enumerate(((a, y0), (y1, y2))):
		rings = []
		for name, edge in (("inner", np.concatenate([top["flap_inner"]["edge"], top["slot"]["edge"][:-1]])), ("outer", np.concatenate([top["slot"]["edge"], top["flap_outer"]["edge"]]))):
			edge = edge[edge[:, 1] < KINK + 0.5] if name == "inner" else edge[edge[:, 1] > KINK - 0.5]
			low_, high = max(first, KINK) if name == "outer" else first, min(last, KINK) if name == "inner" else last
			if high - low_ < 1:
				continue
			jog = edge[np.abs(edge[:, 1] - KINK) < 0.5]
			if len(jog) > 1:   # the two corners at the kink: each flap's own
				edge = np.concatenate([edge[np.abs(edge[:, 1] - KINK) >= 0.5], [min(jog, key=lambda p: abs(p[0] - float(_over(name)(KINK))))]])
				edge = edge[np.argsort(edge[:, 1], kind="stable")]
			rings += [_pinned(_ring(lambda v, name=name: lining(v, _over(name)), y), edge) for y in _spans(low_, high, edge)]
		_laid(part, f"well_shroud_{k}", rings, "cove")
		for r, end, out in ((rings[-1], rim[1, "spoiler_inner" if k == 0 else "spoiler_outer"]["inner"], 1), *(((rings[0], rim[1, "spoiler_inner"]["outer"], -1),) if k else ())):
			_closed(part, f"well_shroud_{k}.{'outer' if out > 0 else 'inner'}", [r, end], "cove", out)


def _hollow(rim):
	# The rings of the hollow in the wing round the ailerons' noses, from its upper edge to its lower one
	top, low = (rim[side, "joint"]["edge"] for side in (1, -1))
	section = lambda y: rolled(y, 9.0)
	spans = _spans(max(top[0, 1], low[0, 1]) + 20, min(top[-1, 1], low[-1, 1]) - 20, top, low)
	ends = [_pinned(_ring(section, y, end), top[k], low[k]) for k, y, end in ((0, 19425.0, _end), (-1, 27815.0, _tip))]
	return [ends[0], *(_pinned(_ring(section, y), top, low) for y in spans), ends[1]]


def noses(parts, rim):
	# The ailerons' round noses and their ends
	for name in ("inner", "outer"):
		part, (top, low) = parts[f"aileron_{name}"], (rim[side, f"aileron_{name}"] for side in (1, -1))
		first, last = max(top["edge"][0, 1], low["edge"][0, 1]), min(top["edge"][-1, 1], low["edge"][-1, 1])
		spans = _spans(first + 20 * (name == "inner"), last - 20 * (name == "outer"), top["edge"], low["edge"])
		rings = [_pinned(_ring(rolled, y), top["edge"], low["edge"]) for y in spans]
		if name == "inner":
			rings.insert(0, _pinned(_ring(rolled, 19450.0, _clear("inner")), top["edge"][0], low["edge"][0]))
		else:
			rings.append(_pinned(_ring(rolled, 27800.0, _clear("outer")), top["edge"][-1], low["edge"][-1]))
		_laid(part, f"well_aileron_{name}", [r[::-1] for r in rings], "door")
		for r, end, out in ((rings[0], "inner", -1), (rings[-1], "outer", 1)):
			_closed(part, f"well_aileron_{name}.{end}", [r, low[end], top[end][::-1]], "door", out)


NODES = ("slat_inner", "slat_outer", "flap_inner", "flap_outer", "spoiler_inner", "spoiler_outer", "aileron_inner", "aileron_outer")


def openings(parts, mirrored, append):
	# Each surface's skin off the wings' onto its own node, and what the cut lays open
	import cuts

	lines, rim = outlines(), {}
	thin, thick = SPEC["spoilers"]["thick"]
	for side, m in (("left", 1), ("right", -1)):
		wing = parts[f"wing_{side}"]
		plan = lambda v, m=m: working(v)[:, :2] * [1, m]
		for face, end in ((1, ".0"), (-1, ".1")):
			chosen = [k for k, name in enumerate(wing.islands) if name.startswith(f"wing_{side}.") and ".tip" not in name and name.endswith(end)]
			for name, sheet in cuts.carve(wing, chosen, plan, {n: ring(e) for n, e in lines[face].items()}).items():
				if m > 0:
					rim[face, name] = {k: _rim(sheet, line) for k, line in lines[face][name].items()}
				if name in ("slot", "joint", "crack_inner", "crack_outer"):
					continue
				part = parts.setdefault(f"{name}_{side}", Part())
				cuts.lay(part, sheet)
				if name.startswith("spoiler"):   # a wedge, thin behind
					q = plan(np.array(sheet.vertices))
					front, back = _spoiler(q[:, 1]), shroud(q[:, 1])
					deep = (thick + (thin - thick) * np.clip((q[:, 0] - front) / (back - front), 0, 1)) / 1000
					cuts.behind(part, "well_" + name, sheet, deep, "door", lambda v: plan(v) / 1000, "door", copy=int(m < 0))
	mine = {name: Part() for name in ("wing", *NODES)}
	for build in (slats, flaps, coves, noses):
		build(mine, rim)
	for name, part in mine.items():
		if part.faces:
			append(parts[f"{name}_left"], part)
			mirrored(part, parts[f"{name}_right"])


# --- joints -----------------------------------------------------------------
def carrier(y):
	# The surface the wing's trailing edge belongs to at a span
	(a, b), (c, _) = (SPEC["flaps"][n]["ends"] for n in ("inner", "outer"))
	for low, high, name in ((a, b, "flap_inner"), (c, 19470.0, "flap_outer"), (19470.0, SPEC["ailerons"]["split"], "aileron_inner"), (SPEC["ailerons"]["split"], 27840.0, "aileron_outer")):
		if low <= y < high:
			return name
	return "wing"


def held(name):
	# Points of the wing where a surface hangs, port side: what it rides on as the wing bends
	if name.startswith("flap_track"):
		number = int(name[-1])
		y, s = shape.TRACKS[number], SPEC["tracks"][str(number)]["hinge"][0]
		return np.array([(v, y + e, float(shape.under(y + e, v))) for v in np.linspace(s - 700, s + 900, 7) for e in (-150, 150)])
	kind, which = name.split("_")
	spans = {"slat": {"inner": (3900, 8500), "outer": (9560, 28280)}, "flap": {"inner": (3339, 9125), "outer": (9235, 19430)}, "spoiler": {"inner": (5350, 7950), "outer": (9400, 19400)}, "aileron": {"inner": (19470, 23850), "outer": (23850, 27816)}}[kind][which]
	line = {"slat": lambda y: shape.WING_FORE(y) + 500, "flap": lambda y: chord_nose(which, y) + 300, "spoiler": _spoiler, "aileron": aileron}[kind]
	return np.array([(float(line(y)) + e, y, float(skin(y, line(y), k))) for y in np.linspace(*spans, 12) for e in (-250, 250) for k in (1, -1)])


def joints(heading, riding, loads):
	# {joint: (its rig entry, its node's origin in the working frame, its parent)}, both sides
	number = lambda v: [round(float(x), 5) + 0.0 for x in v]
	out = {}
	for name, move in MOVES.items():
		points = held(name)
		drive = DRIVES[name.split("_")[0]]
		for side, m in (("left", 1), ("right", -1)):
			mirror = np.array([1, m, 1])
			axis, angle, direction, distance = riding(points * mirror, move.origin * mirror)
			node = f"{name}_{side}"
			out[f"flex_{node}"] = ({"motion": "bend", "axis": number(axis), "direction": number(direction), "drive": "load", "keys": [[v, round(v * angle, 6), round(v * distance, 6)] for v in loads]}, tuple(move.origin * mirror), None)
			entry = {"motion": "bend" if np.any(move.keys[:, 2]) else "rotate", "axis": number(-m * np.array(heading(move.way * mirror)))}
			if entry["motion"] == "bend":
				entry["direction"] = heading(move.direction * mirror)
			entry["drive"] = drive.replace("left", side)
			keys = np.round(move.keys / [1, 1, 1000], 6) + 0.0
			if name == "spoiler_inner":   # with the others, by its share of their way
				keys[-1, 0] = round(math.radians(SPEC["spoilers"]["turn"][1]), 6)
			entry["keys"] = (keys if entry["motion"] == "bend" else keys[:, :2]).tolist()
			entry["morphs"] = {"flex": {"drive": "load", "keys": [[v, v] for v in loads]}}   # what the joint above leaves of the wing's bend
			out[node] = (entry, tuple(move.origin * mirror), f"flex_{node}")
	return out
