# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The engines' thrust reversers: the aft part of each cowl, both its halves,
# slides back and bares the cascades, rows of vanes that turn the fan's air
# forward. What stays put: the strip under the pylon with the ledges the
# halves slide along, the narrow beam under the engine, and the dark duct.
import math

import numpy as np

import airframe as shape
from mesh import Part, loft

metres = shape.metres
SPEC = shape.LAYOUT["engine"]["reverser"]["value"]
START, STROKE, EDGE, BEAM = (float(SPEC[k]) for k in ("start", "stroke", "edge", "beam"))
SKIN, VANES, LINING, INNER = (float(v) for v in SPEC["depths"])   # how far under the cowl's skin each layer lies
NODES = ("reverser_left", "reverser_right")
CRACK = 4.0
FRONT = shape._cowl["front"]
END = FRONT + shape._COWL_LONG   # the cowl's end


def over(s, roll):
	# The cowl's skin at a station and roll from its crown toward port
	s, roll = np.broadcast_arrays(np.asarray(s, float), np.asarray(roll, float))
	c = np.cos(roll)
	rake = shape._COWL_RAKE * (1 - c) / 2
	return shape.nacelle(np.clip((s - FRONT - rake) / (shape._COWL_LONG - rake), 0, 1), roll)


def under(s, roll, deep):
	# So deep under it, toward the engine's own middle; past its end, in line with it
	p = over(s, roll)
	middle = np.stack([p[..., 0], np.full(p.shape[:-1], shape.ENGINE["y"]), np.full(p.shape[:-1], shape.ENGINE["z"])], -1)
	way = middle - p
	return p + way / np.linalg.norm(way, axis=-1)[..., None] * np.asarray(deep, float)[..., None]


def ends(s, half, gap=0.0):
	# Where a half begins and ends round the engine at a station: beside the
	# pylon's ledge and beside the beam under it; half: 1 outboard, -1 inboard
	a = np.linspace(0, math.pi, 721) * half
	p = over(np.full(a.shape, float(s)), a)
	top = np.interp(EDGE + gap, half * (p[:361, 1] - shape.PYLON), a[:361] * half) * half
	low = np.interp(BEAM + gap, (half * (p[360:, 1] - shape.ENGINE["y"]))[::-1], (a[360:] * half)[::-1]) * half
	return float(top), float(low)


def last(roll):
	# The cowl's own end
	return shape.nacelle(1.0, roll)[..., 0]


def _rows(rolls, deep):
	# Rings along the cowl at given stations: rolls(s) -> round it; deep: (station, how deep) each
	return np.array([under(s, rolls(min(s, END - 5)), np.full(rolls(21060.0).shape, d)) for s, d in deep])


def build(fixed, moving, port, carve, lay):
	# Cuts the halves out of a finished cowl and builds what stands behind them
	name, mirror = "left" if port else "right", 1 if port else -1
	yc, zc = shape.ENGINE["y"], shape.ENGINE["z"]

	def place(q):
		return metres(np.array(q, float) * [1, mirror, 1])

	def plan(vertices):
		p = np.array(vertices) * [-1000, 1000 * mirror, 1000] + [shape.ORIGIN, 0, 0]
		return np.stack([p[:, 0], np.arctan2(p[:, 1] - yc, p[:, 2] - zc) * 1400], -1)

	flat = plan(fixed.vertices)
	mine = [k for k, n in enumerate(fixed.islands) if n.startswith(f"cowl_{name}.") and ".ledge" not in n and fixed.finishes[k] == "skin" and flat[fixed.faces[k], 0].max() > START - CRACK and np.ptp(flat[fixed.faces[k], 1]) < 3000]
	run = np.linspace(START, END + 60, 15)
	outlines, cut = {}, {}
	for half in (1, -1):
		for kind, gap in (("sleeve", CRACK), ("gap", -CRACK)):
			cut[half, gap] = np.array([ends(s, half, gap) for s in np.minimum(run, END - 5)])
			sides = cut[half, gap] * 1400
			outlines[kind, half] = [(START + gap, sides[0, 0]), *zip(run[1:], sides[1:, 0]), *list(zip(run[1:], sides[1:, 1]))[::-1], (START + gap, sides[0, 1])]
	pieces = carve(fixed, mine, plan, outlines)
	edges = lambda s, half, gap=CRACK: tuple(float(np.interp(s, run, c)) for c in cut[half, gap].T)   # as the skin is cut, in straight runs: a lining on the curve itself shows past its wall
	real = lambda vertices: np.array(vertices) * [-1000, 1000 * mirror, 1000] + [shape.ORIGIN, 0, 0]
	turn = lambda p, low=-math.pi: (np.arctan2(p[:, 1] - yc, p[:, 2] - zc) - low) % (2 * math.pi) + low

	# The walls and linings begin on the cut skin's own corners: on the curve
	# the skin's flat faces stand for, a wall's edge shows over them as a hair
	def side(kind, half, k):
		# A piece's rim beside the pylon (k 0) or the beam (-1), front to back
		sheet, line = pieces[kind, half], np.array(outlines[kind, half])
		line = line[:len(run)] if k == 0 else line[len(run):][::-1]
		p = real(sheet.vertices)[sorted({i for e in sheet.rim() for i in e})]
		p = p[(np.abs(turn(p) * 1400 - np.interp(p[:, 0], *line.T)) < 1.5) & (p[:, 0] > line[0, 0] - 1)]
		p = p[np.argsort(p[:, 0])]
		p = p[np.append(True, np.diff(p[:, 0]) > 0.5)]
		at = np.unique(np.append(p[:, 0], [21500.0, END - 400, END - 200, END - 60]))   # its corners are the lining's
		return np.stack([np.interp(at, p[:, 0], p[:, n]) for n in range(3)], -1)

	def wall(p, more=0.0):
		# Down from a rim to the lining's edge; more: how much deeper that lies ahead
		deep = np.interp(p[:, 0], [21500, END - 400, END - 200, END - 60, END - 8], [INNER + more, INNER, 70, 24, 3])
		way = np.array([0, yc, zc]) - p * [0, 1, 1]
		return np.stack([p, p + way / np.linalg.norm(way, axis=1)[:, None] * deep[:, None]], 1)

	def head(kind, half):
		# A piece's rim across its front, from beside the pylon round, and each corner's roll
		sheet, gap = pieces[kind, half], CRACK if kind == "sleeve" else -CRACK
		p = real(sheet.vertices)[sorted({i for e in sheet.rim() for i in e})]
		p = p[np.abs(p[:, 0] - START - gap) < 0.5]
		a = turn(p) * half
		order = np.argsort(a)
		order = order[np.append(True, np.diff(a[order]) > 2e-4)]
		if len(order) < 9:
			raise ValueError(f"the reverser's joint shows {len(order)} corners round its front")
		return p[order], a[order] * half

	def close(p, low, high):
		# The corners of the skin's own end between two rolls, and how far round between them each stands
		a = turn(p, low - 0.5)
		keep = (np.abs(p[:, 0] - last(a)) < 2) & (a > low - 1e-3) & (a < high + 1e-3)
		p, a = p[keep], a[keep]
		order = np.argsort(a)
		order = order[np.append(True, np.diff(a[order]) > 2e-4)]
		part_ = (a[order] - low) / (high - low)
		if len(order) < 4 or part_[0] > 0.02 or part_[-1] < 0.98:
			raise ValueError(f"the cowl's end shows {len(order)} corners between {low:.2f} and {high:.2f}")
		part_[[0, -1]] = 0, 1
		return p[order], part_

	for half in (1, -1):
		lay(moving, pieces["sleeve", half])
		wide = lambda s, gap=0.0, half=half, n=33: np.linspace(*edges(s, half, gap), n)
		inside, outside = place([21500, yc, zc]), None
		a, b = edges(END - 5, half, CRACK)
		end, across = close(real(pieces["sleeve", half].vertices), min(a, b), max(a, b))
		if a > b:
			end, across = end[::-1], 1 - across[::-1]
		own = lambda s, across=across, half=half: (lambda a, b: a + (b - a) * across)(*edges(s, half, CRACK))
		# the sleeve: its edges, its dark inner wall and the lip it runs out in
		aft = [21900.0, 21500.0, START + 30]
		lip = np.array([under(last(r) - 60, r, np.array(24.0)) for r in own(END - 5)])
		inner = np.concatenate([[end, lip], _rows(own, [(END - 200, 70.0), (END - 400, INNER)] + [(s, INNER) for s in aft[1:]])])
		loft(moving, f"well_sleeve_{half}", place(inner), "dark", inside=inside, inward=True, along=2)
		edge, a = head("sleeve", half)
		front = np.concatenate([[edge], [under(s, a, np.full(a.shape, d)) for s, d in ((START + CRACK, SKIN - 12.0), (START + 30, INNER))]])
		loft(moving, f"well_sleeve_{half}.front", place(front), "door", facing=[1, 0, 0], smooth=False)
		for k in (0, -1):   # along the pylon's ledge and the beam below
			rows = wall(side("sleeve", half, k))
			away = over(21700.0, own(21700.0)[len(across) // 2])
			loft(moving, f"well_sleeve_{half}.side.{k}", place(rows), "door", inside=place(away), smooth=False)
		# the cascades: a frame round their front, a dark lining, the rows of vanes, the beams between their boxes and a ring at the back
		back = START + STROKE + 45
		bay = lambda s: wide(s, -CRACK)
		edge, a = head("gap", half)
		loft(fixed, f"well_reverser_{half}.frame", place(np.concatenate([[edge], [under(s, a, np.full(a.shape, d)) for s, d in ((START + 2.0, SKIN), (START + 14.0, SKIN), (START + 14.0, LINING))]])), "door", facing=[-1, 0, 0], smooth=False)
		skin = _rows(bay, [(s, LINING) for s in np.linspace(START, back + 20, 5)])
		loft(fixed, f"well_reverser_{half}.lining", place(skin), "dark", inside=inside)
		loft(fixed, f"well_reverser_{half}.within", place(_rows(bay, [(s, LINING + 6) for s in np.linspace(START, back + 20, 5)] + [(back + 21, LINING)])), "dark", inside=inside, inward=True)
		loft(fixed, f"well_reverser_{half}.back", place(_rows(bay, [(back - 14, LINING), (back - 14, SKIN), (back + 20, SKIN), (back + 20, LINING)])), "link", facing=None, inside=place([back, yc, zc]), smooth=False)
		count = SPEC["vanes"]
		for k in range(count):   # each leans forward as it runs out
			s = START + 40 + (back - START - 80) * (k + 0.5) / count
			loft(fixed, f"well_reverser_{half}.vane.{k}", place(_rows(bay, [(s + 26, LINING - 2), (s + 12, (VANES + SKIN) / 2), (s - 8, SKIN + 4), (s - 3, SKIN + 4), (s + 17, (VANES + SKIN) / 2), (s + 31, LINING - 2)])), "link", facing=None, inside=place([s + 10, yc, zc]), smooth=False)
		turns, a = np.linspace(0, 1, SPEC["boxes"] + 1), np.abs(edges(21400.0, half, -CRACK))
		bar = (math.radians(SPEC["bar"]) - a[0]) / (a[1] - a[0])   # the pale one, in the place of the beam nearest it
		pale = int(np.argmin(np.abs(turns - bar)))
		turns[pale] = bar
		for k, t in enumerate(turns):
			rows = []
			for s in np.linspace(START + 14, back - 14, 4):
				a = edges(s, half, -CRACK)
				middle = a[0] + (a[1] - a[0]) * min(max(t, 0.012), 0.988)
				rows.append([under(s, middle + e / 1400, np.array(d)) for e, d in ((-11, LINING), (-11, SKIN + 1), (11, SKIN + 1), (11, LINING))])
			loft(fixed, f"well_reverser_{half}.beam.{k}", place(rows), "leg" if k == pale else "link", inside=place(under(21400.0, a[0] + (a[1] - a[0]) * min(max(t, 0.012), 0.988), np.array(400.0))), smooth=False)
	# what stays: the strip under the pylon and the beam below, each with its own dark inside, and the duct's end
	for part_, low, high in (("strip", lambda s: edges(s, -1, -CRACK)[0], lambda s: edges(s, 1, -CRACK)[0]), ("beam", lambda s: edges(s, 1, -CRACK)[1], lambda s: edges(s, -1, -CRACK)[1] + 2 * math.pi)):
		skin = [k for k, n in enumerate(fixed.islands) if n.startswith(f"cowl_{name}.") and ".ledge" not in n and fixed.finishes[k] == "skin"]
		end, across = close(real(np.array(fixed.vertices)[sorted({i for k in skin for i in fixed.faces[k]})]), low(END - 5), high(END - 5))
		around = lambda s, across=across: low(s) + (high(s) - low(s)) * across
		lip = np.array([under(last(r) - 60, r, np.array(24.0)) for r in around(END - 5)])
		inner = np.concatenate([[end, lip], _rows(around, [(END - 200, 70.0), (END - 400, INNER), (21500.0, INNER + 20), (START, INNER + 20)])])
		loft(fixed, f"well_reverser_{part_}", place(inner), "dark", inside=place([21900, yc, zc]), inward=True)
		for k, half in ((0, -1), (-1, 1)) if part_ == "strip" else ((0, 1), (-1, -1)):
			loft(fixed, f"well_reverser_{part_}.side.{k}", place(wall(side("gap", half, 0 if part_ == "strip" else -1), 20.0)), "door", inside=place(over(21700.0, around(21700.0)[len(across) // 2])), smooth=False)
	a = np.linspace(0, 2 * math.pi, 65)
	ring = lambda s, r: np.stack([np.full(a.shape, float(s)), yc + r * np.sin(a), zc + r * np.cos(a)], -1)
	loft(fixed, f"duct_{name}", place([under(np.full(a.shape, 21500.0), a, np.full(a.shape, LINING + 6)), ring(21500, 1130), ring(21450, 700)]), "dark", facing=[-1, 0, 0])


def joints():
	# {joint: (its rig entry, its node's origin in the working frame, its parent)}
	return {
		f"reverser_{side}": ({"motion": "slide", "axis": [-1.0, 0.0, 0.0], "drive": f"reverser.{side}", "keys": [[0.0, 0.0], [1.0, STROKE / 1000]]}, (START, m * shape.ENGINE["y"], shape.ENGINE["z"]), f"flex_engine_{side}")
		for side, m in (("left", 1), ("right", -1))
	}
