# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What closes the cockpit round the pilot: the windscreen's arch and the canopy's frame from inside, the sills, the walls,
# floor and pedestal, the pillars either side of the displays, the shield over them, and what stands behind the seat.
# The arch, sills, pillars, shield and pedestal are read off the two solved cockpit photos; the walls below them, the
# floor and what lies behind the seat are guessed. Nothing reaches the exterior's skin: every shell is laid a set way
# inside it. Millimetres. numpy only.
import json
import sys
from pathlib import Path

import numpy as np

from cockpit import fittings
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, Frame, across, smooth

ABOVE = Path(__file__).resolve().parent.parent
sys.path[:0] = [] if str(ABOVE) in sys.path else [str(ABOVE)]
import airframe  # noqa: E402

FACTS = json.loads((ABOVE / "facts.json").read_text())
UPPER = airframe.Sheet("upper")
# The eye, off four photos of pilots from outside (2026-starboard-takeoff, 02glits-port, 2026-rear-starboard, 2026-front-above):
# their helmets' tops cast on the middle plane 1339 to 1375 up and their middles 4254 to 4401 aft, a man's eye standing 148 mm
# under the one and 66 ahead of the other. It leaves the head-up glass's middle 5 degrees under the level sight line
EYE = np.array([4240.0, 0.0, 1210.0])
FLOOR = 232.0      # guessed: a heel's height under the pedals the exhibit's photo sees
STEP = (4424.0, 484.0)      # where the floor steps up over the nose wheels' well, whose roof is at 470
CENTRE = 700.0      # the height the skin's sections are swept round
SILL = np.array([(2500, 735), (2690, 710), (2820, 690), (3180, 685), (3620, 730), (3840, 765), (4130, 735), (4330, 800), (4620, 890), (4950, 1010), (5390, 1150), (5900, 1270)], float)      # the glass's foot, across the arch's, then the canopy's seam


# --- inside the skin ----------------------------------------------------------------
GRID, TURNS, HEIGHTS = np.arange(2400.0, 5601, 10), np.linspace(0, 1.75, 351), np.arange(300.0, 1481, 4)


def tabled():
	# The skin's sections once over a grid of stations: its reach at each turn from straight up, its half width at each height
	turns, widths, crests = [], [], []
	for q in UPPER.section(GRID / 1000):
		q = np.asarray(q) * 1000
		a, r = np.arctan2(q[:, 0], q[:, 1] - CENTRE), np.hypot(q[:, 0], q[:, 1] - CENTRE)
		o, up = np.argsort(a), np.argsort(q[:, 1])
		turns.append(np.interp(TURNS, a[o], r[o]))
		widths.append(np.interp(HEIGHTS, q[up, 1], q[up, 0], right=0.0))
		crests.append(q[:, 1].max())
	return np.array(turns), np.array(widths), np.array(crests)


REACH, WIDTH, CREST_OF = tabled()


def between(table, columns, s, x):
	# A table's value between its rows (GRID) and columns
	i = np.clip((s - GRID[0]) / (GRID[1] - GRID[0]), 0, len(GRID) - 1.001)
	k = np.clip((x - columns[0]) / (columns[1] - columns[0]), 0, len(columns) - 1.001)
	a, b = i.astype(int), k.astype(int)
	u, v = i - a, k - b
	return (table[a, b] * (1 - v) + table[a, b + 1] * v) * (1 - u) + (table[a + 1, b] * (1 - v) + table[a + 1, b + 1] * v) * u


def reach(s, turn):
	# The skin's distance from the sweep's middle at stations and turns (radians from straight up)
	s, turn = np.broadcast_arrays(np.asarray(s, float), np.asarray(turn, float))
	return between(REACH, TURNS, s, turn)


def skin(s, turn):
	s, turn = np.broadcast_arrays(np.asarray(s, float), np.asarray(turn, float))
	r = reach(s, turn)
	return np.stack([s, r * np.sin(turn), CENTRE + r * np.cos(turn)], -1)


def under(s, turn, depth):
	# Places `depth` inside the skin, square to it, on the starboard side
	s, turn, depth = np.broadcast_arrays(np.asarray(s, float), np.asarray(turn, float), np.asarray(depth, float))
	p = skin(s, turn)
	a, b = skin(s + 15, turn) - skin(s - 15, turn), skin(s, turn + 0.02) - skin(s, np.maximum(turn - 0.02, 0.0))
	n = np.cross(a, b)
	n /= np.linalg.norm(n, axis=-1, keepdims=True)
	middle = np.stack([s, np.zeros_like(s), np.full_like(s, CENTRE)], -1)
	n *= np.sign((n * (middle - p)).sum(-1))[..., None]
	q = p + n * depth[..., None]
	q[..., 1] = np.where(turn <= 1e-6, 0.0, np.maximum(q[..., 1], 0.0))
	return q


def half(s, z, inside=14.0):
	# The body's inner half width at a height
	s, z = np.broadcast_arrays(np.asarray(s, float), np.asarray(z, float))
	return between(WIDTH, HEIGHTS, s, z) - inside


def edge(name, first, last, count, crown=True):
	# A stretch of a canopy line seen from the side (facts.json body.canopy), from height `first` over to `last`, as
	# (station, turn) pairs on the skin, running up to the middle where `crown`
	q = np.array(FACTS["body"]["canopy"][name], float) * 1000
	i, j = (min(range(len(q)), key=lambda k: np.hypot(*(q[k] - np.asarray(p, float)))) for p in (first, last))
	line = q[i:j + 1] if i < j else q[j:i + 1][::-1]
	line = smooth(line, 60, closed=False)
	if crown:      # it ends where the skin's own middle does
		top = np.interp(line[:, 0], GRID, CREST_OF)
		over = np.nonzero(line[:, 1] >= top - 0.5)[0]
		if len(over):
			line = line[:over[0] + 1]
	turn = np.arctan2(np.maximum(half(line[:, 0], line[:, 1], 0), 0), line[:, 1] - CENTRE)
	if crown:
		turn[-1] = 0.0
	p = skin(line[:, 0], turn)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	at = np.linspace(0, step[-1], count)
	return np.interp(at, step, line[:, 0]), np.interp(at, step, turn)


def sill(s):
	return np.interp(s, *SILL.T)


FOOT = np.array([*SILL[SILL[:, 0] <= 3840], (3965, 800), (4050, 785), *SILL[SILL[:, 0] >= 4130]])      # where the walls end: the sill, but up round the windscreen's lower corner


def foot(s):
	return np.interp(s, *FOOT.T)


def looked(p, a, b, toward):
	# The way a surface through a place and two beside it looks, on the side a place lies
	n = np.cross(a - p, b - p)
	n /= np.linalg.norm(n)
	return p, n * (np.sign(n @ (np.asarray(toward, float) - p)) or 1)


def lining(mix, count, depth):
	# Places on a frame laid under the skin: by the share of the way up it and the share across it. depth: (share, how deep) of its section
	shares, deep = np.transpose(depth)
	def web(x, k):
		pick = lambda x, k: np.array([np.interp(np.clip(x, 0, 1) * (count - 1), np.arange(count), c) for c in mix(k, np.interp(k, shares, deep)).T])
		p = pick(x, k)
		return looked(p, pick(x + 0.01, k) if x < 0.98 else pick(x - 0.01, k), pick(x, k + 0.05), (p[0], 0, 800))
	return web


# --- the arch ----------------------------------------------------------------------
def arch(m):
	# The windscreen's rear frame from inside: a pale ledge the canopy shuts on, three dark ribs of its seal, a broad
	# blue-grey web and a turned-in lip along the glass, a few millimetres over its edge
	n = 44
	(sa, ta), (sb, tb) = edge("windscreen", (3965, 800), (3775, 1340), n), edge("seam", (4050, 785), (3800, 1345), n)
	mix = lambda k, d: under(sa + (sb - sa) * k, ta + (tb - ta) * k, d)
	rows = np.array([mix(-0.25, 1.5), mix(-0.25, 14), mix(0.0, 17), mix(0.05, 26), mix(0.4, 34), mix(0.76, 34), mix(0.77, 14)])
	m.pair("fixed", "arch", rows, "wall", inside=(3700, 0, 3000), smooth=False)
	rows = np.array([mix(0.77, 14), mix(0.88, 12)])
	m.pair("fixed", "arch.seal", rows, "seal", inside=(3000, 0, 700), smooth=False)
	for k in range(2):      # two ribs of rubber on it
		rows = np.array([mix(0.785 + k * 0.048, 10), mix(0.79 + k * 0.048, 18), mix(0.81 + k * 0.048, 18), mix(0.816 + k * 0.048, 10)])
		m.pair("fixed", f"arch.rib.{k}", rows, "seal", inside=(3000, 0, 700), smooth=False)
	rows = np.array([mix(0.88, 12), mix(1.0, 9), mix(1.0, 1.0), mix(1.35, 1.0)])      # and on under the canopy's frame, so that nothing shows between the two
	m.pair("fixed", "arch.ledge", rows, "sill", inside=(3000, 0, 700), smooth=False)
	for i in range(3, n - 1, 4):      # screws along the web
		p, ahead, up = mix(0.3, 32.0)[i], mix(0.36, 33.3)[i], mix(0.3, 32.0)[i + 1]
		for side, word in SIDES:
			q = np.array([1, side, 1])
			f = kit.Face(p * q, (ahead - p) * q, (up - p) * q)
			if (EYE - p * q) @ f.normal < 0:
				f = kit.Face(p * q, (p - ahead) * q, (up - p) * q)
			m.screw("fixed", f"arch.screw.{word}.{i}", f, 0, 0, 3.4)
	fittings.tabs(m, lining(mix, n, [(0, 17), (0.05, 26), (0.4, 34), (0.76, 34)]), EYE)
	# the lifting handle over the middle and the lamp ahead of it
	top = mix(0.4, 30)[-1]
	m.box("fixed", "arch.bracket", top + [0, 0, -7], (22, 34, 8), "wall", bevel=3)
	m.tube("fixed", "arch.lamp", [top + [8, 0, -14], top + [34, 0, -24]], [7.5, 9], "black", columns=16)


# --- the sills and the walls ----------------------------------------------------------
STATIONS = np.unique(np.concatenate([np.arange(3300, 5081, 40), [3840, 3965, 4050, 4130]])).astype(float)
ROOM = {4: 500.0, 5: 503.0}      # how far out the port wall stands beside the forward panel, by the row of its section: the panel reaches 493
WALL = 468.0      # how far out the side panel over the console stands at its top


PORT = ((3780, 3880, 3960, 4050, 4130), (600, 440, 474, 511, 600))      # its edge to port: cast on its own level off 509


def shelf(s):
	# The sill's tread: how far out its inner edge is, how high
	z = sill(s) - 26
	return np.minimum(half(s, z, 14) - 44, np.interp(s, [3300, 3800, 4000, 4300, 5080], [430, 445, 500, 520, 540])), z


def recess(s):
	# How far out the wall stands at the tread, clear of the skin: 509's plug and hose lie in there
	z = sill(s) - 22
	y = half(s, z, 17)
	return y - np.interp(s, [3780, 3840], [1, 0]) * np.maximum(y - shelf(s)[0] - 8, 0)


def section(s):
	# The walls' section at each station, from the sill down
	y, z = shelf(s)
	top = foot(s) + 7 + np.interp(s, [3930, 3960, 4010, 4050], [0, 28, 28, 0])      # a little over the glass's edge, and in behind the arch's foot
	outer = half(s, top, 1.2)
	low = np.interp(s, [3300, 3800, 4000, 4500, 5080], [640, 690, 712, 716, 716])
	return np.array([np.stack([s, outer, top], 1), np.stack([s, half(s, top - 12, 16), top - 12], 1), np.stack([s, recess(s), z + 4], 1), np.stack([s, y, z - 2], 1), np.stack([s, np.minimum(y, WALL + 4), low], 1), np.stack([s, np.full_like(s, 440), np.full_like(s, 628)], 1), np.stack([s, np.full_like(s, 440), np.full_like(s, 470)], 1)])


def walls(m):
	s = STATIONS
	rows = section(s)
	for k, (a, b) in enumerate(zip(rows[:-1], rows[1:])):      # a strip at a time, so that only the turns between them are sharp
		for side, word in SIDES:
			p = np.array([a, b]) * [1, side, 1]
			for row, i in zip(p, (k, k + 1)):
				if side < 0 and i in ROOM:      # the port one gives way to the panel beside it, as the photo of 509 has it
					row[:, 1] += np.interp(s, [3740, 3780, 3940, 3980], [0, 1, 1, 0]) * (-ROOM[i] - row[:, 1])
				if side < 0 and i == 3:
					row[:, 1] = np.maximum(row[:, 1], -np.interp(s, *PORT))
			m.loft("fixed", f"wall.side.{k}.{word}", p, "tread" if k == 2 else "wall", inside=(4200, side * 900, 640), smooth=True)
	# the console carried on to it: at its outer edge's level, and forward of its end on its own slope, under the panel
	quad(m, "console.deck.left", (3700, -434, 626), (4010, -434, 626), (4010, -506, 626), (3700, -506, 626), "panel", (3900, -470, 2000))
	quad(m, "console.deck.slope.left", (3700, -434, 626), (3934, -434, 626), (3934, -330, 548), (3700, -330, 548), "panel", (3900, -380, 2000))
	m.pair("fixed", "wall.lip", np.array([rows[0], np.stack([s, half(s, rows[0][:, 2] - 30, 1.2), rows[0][:, 2] - 30], 1)]), "wall", inside=(4200, 0, -4000), smooth=False)      # out to the skin, under the glass's edge
	aft = s >= 4050      # the canopy's own ledge and seal go on along the sill
	a = s[aft]
	ledge = np.array([np.stack([a, half(a, foot(a), 2), foot(a) + 1], 1), np.stack([a, half(a, foot(a), 26), foot(a) - 3], 1), np.stack([a, half(a, foot(a), 27), foot(a) - 12], 1)])
	m.pair("fixed", "sill.ledge", ledge, "seal", inside=(4200, 0, -4000), smooth=False)
	ribs = []
	for k in range(3):
		ribs += [np.stack([a, half(a, foot(a), 27 + k * 7), foot(a) - 8], 1), np.stack([a, half(a, foot(a), 28.5 + k * 7), foot(a) - 1], 1), np.stack([a, half(a, foot(a), 32 + k * 7), foot(a) - 1], 1), np.stack([a, half(a, foot(a), 33.5 + k * 7), foot(a) - 9], 1)]
	m.pair("fixed", "sill.seal", np.array(ribs), "seal", inside=(4200, 0, -4000), smooth=False)
	# the floor, the tub's lower sides, and the wells the feet work in
	quad(m, "floor", (3050, -340, FLOOR), (3050, 340, FLOOR), (STEP[0], 340, FLOOR), (STEP[0], -340, FLOOR), "floor", (4000, 0, 2000))
	far = leaning(STEP[1]) + 4      # stepped up under the seat's back, over the nose wheels' well
	quad(m, "floor.step.riser", (STEP[0], -340, FLOOR), (STEP[0], 340, FLOOR), (STEP[0], 340, STEP[1]), (STEP[0], -340, STEP[1]), "floor", (4000, 0, 300))
	quad(m, "floor.step", (STEP[0], -340, STEP[1]), (STEP[0], 340, STEP[1]), (far, 340, STEP[1]), (far, -340, STEP[1]), "floor", (4500, 0, 2000))
	for side, word in SIDES:      # on under the consoles, beside the seat
		quad(m, f"floor.step.side.{word}", (STEP[0], side * 340, FLOOR), (far, side * 340, FLOOR), (far, side * 340, STEP[1]), (STEP[0], side * 340, STEP[1]), "floor", (4600, side * 900, 300))
		quad(m, f"floor.beside.{word}", (3780, side * 336, FLOOR), (3780, side * 490, FLOOR), (4790, side * 490, FLOOR), (4790, side * 336, FLOOR), "floor", (4000, 0, 2000))
	for side, word in SIDES:
		quad(m, f"footwell.side.{word}", (3050, side * 300, FLOOR), (3050, side * 300, 760), (3790, side * 300, 760), (3790, side * 300, FLOOR), "wall", (3400, 0, 500))
		quad(m, f"footwell.beside.{word}", (3300, side * 296, 486), (3300, side * 446, 486), (3900, side * 446, 486), (3900, side * 296, 486), "dark", (3600, 0, 3000))      # what lies outboard of it, under the shield
		quad(m, f"footwell.beside.front.{word}", (3300, side * 296, 486), (3300, side * 446, 486), (3300, side * float(min(half(3300, 696, 4), 460)), 696), (3300, side * 296, 730), "dark", (4000, 0, 600))
	quad(m, "footwell.front", (3050, -300, FLOOR), (3050, 300, FLOOR), (3050, 300, 760), (3050, -300, 760), "dark", (4000, 0, 500))
	quad(m, "footwell.top", (3050, -300, 700), (3050, 300, 700), (3600, 300, 700), (3600, -300, 700), "dark", (3300, 0, 0))

	def side_(station, strip, down):
		# A place on a strip of the walls and the way it looks
		pick = lambda s, k: (lambda r: r[strip] * (1 - k) + r[strip + 1] * k)(section(np.array([float(s)]))[:, 0])
		p = pick(station, down)
		return looked(p, pick(station + 5, down), pick(station, down + 0.1), (station, 0, 900))
	fittings.runs(m, lambda s, z: half(s, z, 17))
	fittings.lamps(m)
	fittings.studs(m, side_)
	fittings.covers(m, side_)
	fittings.boxes(m)
	fittings.beside(m)
	fittings.parachute(m)
	fittings.footwell(m, FLOOR)
	fittings.shelf(m)
	fittings.under(m)
	fittings.edges(m)


def quad(m, name, a, b, c, d, finish, toward=EYE, node="fixed", thick=0.0):
	kit.wall(m, node, name, [a, b, c, d], finish, toward, thick)


# --- the pillars either side of the displays -------------------------------------------
RIDGE = ((3774, 247, 933), (3836, 247, 733))      # met by the two photos as mirror images, 3 and 16 mm apart
OUTER = ((3817, 322, 879), (3854, 313, 774))
DISPLAY = ((3664, 304, 905), (3708, 304, 655))      # the display's own edge, which their inner faces run in to


def pillars(m):
	for side, word in SIDES:
		q = np.array([1, side, 1])
		(a, b), (c, d), (e, f) = ((np.array(p[0], float) * q, np.array(p[1], float) * q) for p in (RIDGE, OUTER, DISPLAY))
		quad(m, f"pillar.inner.{word}", a, b, f, e, "panel", (4300, 0, 900))
		for k, (u, v) in enumerate(((0.45, 0.2), (0.75, 0.24), (0.45, 0.72), (0.75, 0.75))):
			at = (a + (e - a) * u) * (1 - v) + (b + (f - b) * u) * v
			face = kit.Face(at, (a - e) * side, a - b)
			m.screw("fixed", f"pillar.screw.{word}.{k}", face, 0, 0, 3.4)
		quad(m, f"pillar.outer.{word}", c, d, d + [-100, 0, -10], c + [-100, 0, -14], "panel", (3900, side * 600, 900))
		quad(m, f"pillar.top.{word}", a, c, c + [-100, 0, -14], e, "panel", (3900, 0, 1400))
		# it stands on the panel before it, forward of all that is on it (georgen-509-cockpit)
		g, h = (landing(panels.FACTS["starboard_forward" if side > 0 else "port_forward"], p) for p in (b + (f - b) * 0.5, d))      # its inner corner on its own inner face
		low = lambda p: np.array([p[0], p[1], b[2] - 140])
		quad(m, f"pillar.foot.{word}", b, f, f + [0, 0, -140], low(g), "panel", (4300, 0, 600))
		kit.wall(m, "fixed", f"pillar.foot.aft.{word}", [b, g, low(g)], "panel", (4300, 0, 600))
		quad(m, f"pillar.under.{word}", b, g, h, d, "panel", (4300, 0, 300))
		quad(m, f"pillar.base.{word}", g, low(g), low(h), h, "panel", (4300, 0, 700))
		kit.wall(m, "fixed", f"pillar.outer.foot.{word}", [d, d + [-100, 0, -10], h], "panel", (3900, side * 600, 700))


def landing(spec, p, clear=3.0):
	# Where a line along a panel's top edge, carried on past its ends, stands as far out as a place, on the panel's plane
	face, q = panels.face(spec), np.asarray(spec["outline"], float)
	top = np.array(sorted(q[q[:, 1] > q[:, 1].max() * 0.6].tolist()))
	u = 0.0
	for _ in range(6):
		v = np.interp(u, *top.T) + clear
		u = (p[1] - face.at(0, v)[1]) / face.across[1]
	return face.at(u, v)


# --- the shield ---------------------------------------------------------------------------
AFT = np.array([(3738, 0, 975), (3738, 113.5, 975), (3738, 116, 1040), (3738, 140, 1042), (3792, 227, 1028), (3813, 298, 936), (3852, 378, 872), (3861, 396, 752)], float)      # its aft edge: one line and its mirror image through both photos' three outlines of it, 5 px; the slot the head-up unit stands in is guessed
CREST = ((2560, 742), (2800, 756), (3050, 798), (3300, 858), (3500, 925), (3600, 965), (3700, 1032), (3738, 1042))      # its height either side of the unit, a guess: no higher ahead of it than the 971 where 52-head-on-snow sees the unit's front end


def shield(m):
	s = np.array([3738, 3700, 3660, 3600, 3500, 3400, 3300, 3200, 3100, 3000, 2900, 2800, 2700, 2620, 2560], float)
	crest = np.interp(s, *np.transpose(CREST))
	k = np.clip((s - 3100) / (3738 - 3100), 0, 1)
	k = k * k * (3 - 2 * k)
	glass = np.interp(s, *(np.array(FACTS["body"]["canopy"]["windscreen"][1:10], float) * 1000).T)      # the glass's foot
	wide = half(s, glass + 14, 10)
	drop = crest - glass - 14
	ahead = [(np.zeros_like(s), 0.0), (wide * 0.29, 0.0), (wide * 0.30, 0.0), (wide * 0.35, 0.0), (wide * 0.55, 0.10), (wide * 0.76, 0.42), (wide * 0.93, 0.74), (wide, 1.0)]
	rows = np.empty((len(s), len(AFT), 3))
	for j, (y, fall) in enumerate(ahead):
		rows[:, j, 0] = s + (AFT[j, 0] - 3738) * k
		rows[:, j, 1] = y * (1 - k) + AFT[j, 1] * k
		rows[:, j, 2] = (crest - drop * fall) * (1 - k) + (crest - (1042 - AFT[j, 2])) * k
	level = np.interp(s, [3480, 3630, 3700, 3738], [0, 1, 1, 0])[:, None]      # held up over the panels' tops, then falling to the glass
	rows[:, 4:7, 2] += level * np.maximum(AFT[4:7, 2] + 18 - rows[:, 4:7, 2], 0)
	rows[..., 1] = np.minimum(rows[..., 1], np.maximum(half(rows[..., 0], rows[..., 2], 10), 0))
	m.pair("fixed", "shield", rows, "shield", inside=(3400, 0, 300), smooth=False)
	t = np.linspace(5, len(s) - 1, 4 * (len(s) - 6) + 1)      # its skirt, in shorter runs than the shield so that it follows the skin: close on the glass over its edge, then inside the skin
	rim = np.stack([np.interp(t, np.arange(len(s)), rows[:, -1, k]) for k in range(3)], 1)
	low = np.minimum(rim[:, 2], np.interp(t, np.arange(len(s)), glass) + 14)
	tucked = rim - np.stack([np.zeros(len(rim)), np.minimum(rim[:, 1], 7), np.full(len(rim), 2.5)], 1)      # lapped under the shield's edge, which it meets between corners
	m.pair("fixed", "shield.foot", np.array([tucked, rim, *(np.stack([rim[:, 0], half(rim[:, 0], low - d, deep), low - d], 1) for d, deep in ((3, 0.4), (28, 2.0)))]), "shield", inside=(3200, 0, -4000), smooth=False)
	edge = np.array([*rows[-1], *(((rim[-1, 0], float(half(rim[-1, 0], low[-1] - d, deep)), low[-1] - d) for d, deep in ((3, 0.4), (28, 2.0))))], float)      # its front end and the skirt's, carried on under the skin ahead of the glass
	z = np.arange(600.0, 730.0, 0.5)
	y = half(np.full(len(z), 2490.0), z, 4.0)
	y, z = y[y > 1], z[y > 1]
	m.pair("fixed", "shield.front", np.array([edge, np.stack([np.full(len(edge), 2490.0), edge[:, 1] * 0.9, np.interp(edge[:, 1] * 0.9, y[::-1], z[::-1])], 1)]), "shield", inside=(3200, 0, -4000), smooth=False)
	low = rows[:9].copy()
	low[..., 2] -= [3, 3, 3, 3, 3, 2, 2, 0]
	low[..., 1] -= [0, 0, 0, 0, 1.5, 2.5, 2.5, 3]
	m.pair("fixed", "shield.under", low, "black", inside=(3500, 0, 3000), smooth=False)
	m.pair("fixed", "shield.edge", np.array([rows[0], low[0]]), "black", facing=(1, 0, 0), smooth=False)
	bound = rows[0][rows[0][:, 1] >= 104]      # corded from the head-up unit's side out
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(bound, axis=0), axis=1))])
	fittings.shade(m, np.stack([np.interp(np.arange(0, step[-1], 14), step, bound[:, k]) for k in range(3)], 1))
	for side, word in SIDES:
		q = np.array([1, side, 1])
		for i, (a, u) in enumerate(((0.35, 3.5), (1.6, 3.55), (0.4, 4.5), (1.7, 4.5), (0.5, 5.5), (1.6, 5.6))):      # its screws, in rows and columns of the sheet
			at = lambda a, u: (rows[int(a), int(u)] * (1 - u % 1) + rows[int(a), int(u) + 1] * (u % 1)) * (1 - a % 1) + (rows[int(a) + 1, int(u)] * (1 - u % 1) + rows[int(a) + 1, int(u) + 1] * (u % 1)) * (a % 1)
			p, d, e = at(a, u) * q, at(a, u + 0.1) * q, at(a + 0.1, u) * q
			f = kit.Face(p, (d - p) * side, e - p)
			m.screw("fixed", f"shield.screw.{word}.{i}", f, 0, 0, 3.6)
	# what closes the recess over the displays
	for k in (-1, 0, 1):      # lower behind the unit
		a, b, h = (114, 368, 1010) if k else (-114, 114, 966)
		k = k or 1
		quad(m, f"shield.back.{a * k}", (3655, k * a, 860), (3655, k * b, 860), (3600, k * min(b, 232), h), (3600, k * a, h), "dark", (4300, 0, 950))


# --- the pedestal ----------------------------------------------------------------------------
def pedestal(m):
	# The box the stick stands on, ahead of the seat, and the plate its bellows are clamped to
	side = [(3990, FLOOR), (3990, 380), (3880, 494), (3745, 536), (3706, 505), (3700, FLOOR)]
	f = Frame((0, 0, 0), 0)
	outline = [(a, u) for a, u in side]
	across(m, f, "fixed", "pedestal", [(-74, outline), (74, outline)], "seat", smooth=False)
	for s_, word in SIDES:
		for k, (a, u) in enumerate(((3960, 330), (3960, 270), (3760, 470), (3740, 280), (3860, 300))):
			face = kit.Face((a, s_ * 74, u), (-s_, 0, 0), (0, 0, 1))
			m.screw("fixed", f"pedestal.screw.{word}.{k}", face, 0, 0, 3.4)


# --- the canopy's frame ----------------------------------------------------------------------
def canopy(m):
	path = np.array(FACTS["body"]["canopy"]["motion"]["path"], float)
	slide = m.joint("canopy_slide", (4500, 0, 900), None, "slide", (1, 0, 0), "cockpit.canopy", [[a, b * 1000] for a, b, _ in path])
	node = m.joint("canopy", (4500, 0, 900), slide, "slide", (0, 0, 1), "cockpit.canopy", [[a, b * 1000] for a, _, b in path])
	for name in (slide, node):
		m.controls[name] = {"flown": True}
	n = 44
	(sa, ta), (sb, tb) = edge("seam", (4130, 735), (3800, 1345), n), edge("glass", (4140, 857), (3885, 1390), n)
	mix = lambda k, d: under(sa + (sb - sa) * k, ta + (tb - ta) * k, d)
	rows = np.array([mix(0.04, 2), mix(0.04, 25), mix(0.2, 27), mix(0.7, 27), mix(0.94, 24), mix(1.08, 12), mix(1.08, 1.5)])      # a few millimetres over the glass's edge
	m.pair(node, "canopy.arch", rows, lambda i, j: "seal" if i < 1 else "wall", inside=(3700, 0, 3000), smooth=False)
	a = np.linspace(4140, 4814, 22)      # along the sill, from the arch's foot to the glass's rear corner
	low, high = sill(a) + 4, np.interp(a, *(np.array(FACTS["body"]["canopy"]["glass"][9:12], float) * 1000).T) + 4 + 14 * np.clip((a - 4760) / 40, 0, 1)      # up round the corner
	turn = lambda z: np.arctan2(half(a, z, 0), z - CENTRE)
	mixed = lambda k, d: under(a, turn(low + (high - low) * k), d)
	rows = np.array([mixed(0.0, 2), mixed(0.0, 26), mixed(0.25, 28), mixed(0.8, 24), mixed(1.0, 14), mixed(1.0, 1.5)])
	m.pair(node, "canopy.side", rows, "wall", inside=(4500, 900, 900), smooth=False)
	bow, rail = lining(mix, n, [(0.04, 25), (0.2, 27), (0.7, 27), (0.94, 24), (1.08, 12)]), lining(mixed, len(a), [(0, 26), (0.25, 28), (0.8, 24), (1.0, 14)])
	fittings.pockets(m, node, bow)
	fittings.gusset(m, node, bow, rail)

	def hooded(station, share):
		pick = lambda s, t: under(s, np.arctan2(half(s, sill(s) + 6, 0), sill(s) + 6 - CENTRE) * t, 22).ravel()
		p = pick(station, share)
		return looked(p, pick(station + 5, share), pick(station, share + 0.02 if share < 0.9 else share - 0.02), (station, 0, 900))
	fittings.hood(m, node, rail, hooded)
	# the opaque hood behind the glass, from the glass's rear edge and what is left of the sill's strip aft
	sc, tc = edge("glass", (4820, 1075), (5030, 1360), 16)
	foot_ = np.linspace(0, 1, 5)[:-1]
	first = np.arctan2(half(4800, sill(4800) + 4, 0), sill(4800) + 4 - CENTRE)
	s0, t0 = np.concatenate([4800 + (sc[0] - 4800) * foot_, sc]), np.concatenate([first + (tc[0] - first) * foot_, tc])
	aft = np.linspace(0, 1, 9)[1:, None]
	rows = [under(s0 - 10, t0, 1.5), under(s0 - 10, t0, 13), under(s0 + 24, t0, 24)]
	for k in aft[:, 0]:
		at = s0 + 24 + (5500 - s0 - 24) * k
		base = np.arctan2(half(at, sill(at) + 6, 0), sill(at) + 6 - CENTRE)
		rows.append(under(at, base * t0 / t0[0], 22))
	m.pair(node, "canopy.hood", np.array(rows), "wall", inside=(5250, 0, 3000), smooth=True)
	last = rows[-1]
	m.pair(node, "canopy.hood.end", np.array([last, last + [4, 0, 0], np.stack([last[:, 0] + 4, last[:, 1], np.full(len(last), sill(5500) - 40)], 1)]), "dark", inside=(6500, 0, 1000), smooth=False)
	# two mirrors on the frame, their backs in its colour
	for side, word in SIDES:
		q = np.array([1, side, 1])
		p, up, ahead = mix(0.75, 34)[27], mix(0.75, 34)[31], mix(0.75, 34)[23]
		middle = (p + [14, -26, -8]) * q
		along = (up - ahead) * q
		look = np.array([1.0, -side * 0.42, 0.02])
		way = along - look * (along @ look) / (look @ look)
		f = kit.Face(middle, np.cross(way, look), way)
		if f.normal @ look < 0:
			f = kit.Face(middle, -np.cross(way, look), way)
		shape = kit.rounded([(24, -92), (30, 20), (18, 84), (-14, 92), (-30, 40), (-24, -84)], [14, 20, 14, 16, 20, 14], 5)
		m.solid(node, f"mirror.{word}", f, shape, -13, 0, "wall", 2.0, foot=True)
		m.flat(node, f"mirror.rim.{word}", f, shape * 0.93, 0.3, "seal")
		glass = shape * 0.88
		m.flat(node, f"mirror.glass.{word}", f, glass, 0.7, "tin")
		m.mirrors.append({"at": f.at(0, 0, 0.7), "normal": f.normal, "right": f.across, "up": f.up, "size": [60 * 0.88, 184 * 0.88], "outline": glass, "joint": node})
		m.box(node, f"mirror.stalk.{word}", (middle + p * q) / 2 + f.normal * -10, (12, 9, 14), "wall", bevel=2)


def leaning(z):      # the bulkhead's station
	return 4760 + (z - FLOOR) * 0.262


# --- behind the seat ------------------------------------------------------------------------
def behind(m):
	# A bulkhead leaning back with the seat's rails, the deck over it, and the canopy's jack
	lean = leaning
	rows, levels = [], [STEP[1] - 4, 628, 716, 800, 850, 900, 940, 968, 992]
	for z in levels:      # out to the walls, a little into them
		wall = section(np.array([lean(z)]))[:, 0]
		y = np.interp(z, wall[::-1, 2], wall[::-1, 1]) + 3 if z > STEP[1] else 490.0
		rows.append([(lean(z), k * y, z) for k in (-1, -0.5, 0, 0.5, 1)])
	m.loft("fixed", "bulkhead", np.array(rows), "dark", inside=(6000, 0, 600), smooth=False)
	for side, word in SIDES:      # its foot, either side of the well
		quad(m, f"bulkhead.foot.{word}", (lean(FLOOR), side * 326, FLOOR), (lean(FLOOR), side * 490, FLOOR), (lean(STEP[1]), side * 490, STEP[1]), (lean(STEP[1]), side * 326, STEP[1]), "dark", (4000, 0, 600))
	deck = []
	for a in np.linspace(4950, 5596, 9):      # turned up along its sides to the canopy's hood
		z, up = sill(a) - 24, sill(a) + 16
		row = [(a, y * half(a, z, 40), z + 26 * (1 - y * y)) for y in np.linspace(-1, 1, 13)]
		deck.append([(a, -half(a, up, 3), up), *row, (a, half(a, up, 3), up)])
	deck = np.array(deck, float)
	m.loft("fixed", "deck", deck, "black", inside=(5200, 0, -3000), smooth=False)
	m.loft("fixed", "deck.lip", np.array([deck[0], deck[0] + [2, 0, -46]]), "black", inside=(6000, 0, 900), smooth=False)
	fittings.bulkhead(m, lean, STEP[1])
	for side, word in SIDES:
		m.box("fixed", f"deck.rib.{word}", (5140, side * 250, 1085), (150, 12, 22), "black", bevel=3)
		m.tube("fixed", f"jack.{word}", [(5010, side * 330, 960), (5230, side * 330, 1080)], [24, 24], "wall", columns=20)
		m.tube("fixed", f"jack.rod.{word}", [(4965, side * 330, 936), (5012, side * 330, 961)], [13, 13], "metal", columns=16)


def skirt(m, name, spec, down=FLOOR, finish="wall"):
	# What a panel stands on: walls from its outline straight down
	f = panels.face(spec)
	ring = f.ring(panels.outline(spec["outline"], 0), -4.0)
	low = ring.copy()
	low[:, 2] = np.minimum(down, ring[:, 2] - 1)
	m.loft("fixed", name, np.array([ring, low]), finish, closed=True, inside=np.append(ring[:, :2].mean(0), 400.0), smooth=False)


def consoles(m):
	for name in ("port_forward", "starboard_forward", "starboard_corner", "starboard_console", "port_console"):
		skirt(m, f"console.{name}", panels.FACTS[name])
	skirt(m, "pedestal.refuel", panels.FACTS["refuel"], 500.0)
	for side, word in SIDES:      # aft of the consoles, beside the seat
		quad(m, f"console.aft.{word}", (4420, side * 270, 520), (4420, side * 450, 640), (4960, side * 470, 640), (4960, side * 270, 520), "wall", (4300, 0, 1200))
		quad(m, f"console.aft.side.{word}", (4420, side * 270, 520), (4960, side * 270, 520), (4960, side * 270, STEP[1] - 4), (4420, side * 270, STEP[1] - 4), "wall", (4300, 0, 500))
	# the canopy's jettison handle on the starboard wall, and the second red handle under the small display (the exhibit)
	for name, foot, top, words in (("canopy_jettison", (3938, 424, 672), (3870, 430, 768), "СБРОС ФОНАРЯ"), ("canopy_lever", (3846, 262, 584), (3772, 262, 690), None)):
		a, b = np.array(foot, float), np.array(top, float)
		node = m.control(name, a, "rotate", (0, -1, 0), [[0, 0], [1, -0.7]], positions=2, rest=0, grip=((a + b) / 2, 22))
		way = (b - a) / np.linalg.norm(b - a)
		wide = np.cross(way, (0, 1.0, 0))
		line = np.array([a + (b - a) * t for t in (0, 0.06, 0.12, 0.9, 1.0)])
		rows = np.array([[p + wide * x * w + np.array([0, y * 6.0, 0]) for x, y in ((1, 0.6), (0.7, 1), (-0.7, 1), (-1, 0.6), (-1, -0.6), (-0.7, -1), (0.7, -1), (1, -0.6))] for p, w in zip(line, (11, 11, 9, 11, 7))])
		m.loft(node, f"{name}.bar", rows, "red", closed=True, smooth=False)
		m.cap(node, f"{name}.a", rows[0], "red", rows[1].mean(0))
		m.cap(node, f"{name}.b", rows[-1], "red", rows[-2].mean(0))
		m.tube("fixed", f"{name}.pin", [a + [0, -12, 0], a + [0, 14, 0]], 7, "metal", columns=16)
		m.box("fixed", f"{name}.lug", a + [0, 13, 0], (14, 5, 14), "panel", bevel=2)
		if words:
			face = kit.Face((a + b) / 2 + [0, -6.0, 0], way, np.cross((0, -1.0, 0), way))
			m.text(words, face, 0, 0, 7.0, node, out=0.4)


def build(m):
	arch(m)
	walls(m)
	pillars(m)
	shield(m)
	pedestal(m)
	consoles(m)
	canopy(m)
	behind(m)
