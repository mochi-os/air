# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit as every view from outside sees it through the glass: the tub under the canopy's opening with the ledge the
# lid locks to, the hood over the panel, the head-up display on its box, the seat (seat.py), the panel and consoles, and
# the pilot. Four nodes, so the pilot's own view can put them away: `cockpit`, `cockpit_combiner` (the display's glass),
# `cockpit_canopy` (the lid's inside, lid.py) and `pilot`. Places from facts.json cockpit, metres: aft of the nose, up, out. numpy only.
import functools
import math
import re

import numpy as np

import airframe as shape
import lid
import mesh
import seat
from mesh import Part, loft
from seat import AFT, AHEAD, LEAN, OUT, UP, ellipse, smooth
from shapes import Maker

P = shape.FACTS["cockpit"]
LEAST = 24.0      # millimetres
PLAINER = {"key": "black", "knob": "pit", "grip": "black", "bezel_black": "black", "pale": "label", "amber": "orange", "brush": "dark", "rubber": "black", "steel": "bare", "screw": "bare", "metal": "bare", "lens": "black", "cover": "leather"}      # the interior's finishes as the exterior's


def sheet(make, name, grid, thickness, finish, back, inside):
	# A plate from a grid of points (rows, columns), its back a thickness behind it, away from the side seen
	g, name = np.asarray(grid, float), make.name(name)
	one = Part()
	loft(one, name, make.place(g), finish, inside=make.place(inside), smooth=True)
	for k in range(len(one.faces)):      # in triangles, so its back lies behind its face where a quad is bent
		f, t = one.faces[k], one.flat[k]
		one.faces[k], one.flat[k] = f[:3], t[:3]
		one.faces.append([f[0], *f[2:]]), one.flat.append([t[0], *t[2:]])
		for each in ("finishes", "islands", "copies", "smooth"):
			getattr(one, each).append(getattr(one, each)[k])
	made = mesh.thick(mesh.cleaned(one), name, thickness, back, finish)
	make.part.__dict__.update(mesh.joining(make.part, made).__dict__)


# --- the tub ------------------------------------------------------------------------------------------------------
@functools.cache
def edge():
	# The opening's own edge in the skin, its starboard half from the front round to the back, and where its aft corner is
	import parts
	keep = (parts.NOSE >= 2.684) & (parts.NOSE <= parts.LID + 1e-6)
	line = parts.skins()[0][keep][:, parts.columns("nose")["chine"] + parts.SKIN - 1]
	corner = max(P_corner(), 0)
	return line, int(np.abs(line[:, 0] - corner).argmin())


def P_corner():
	frame = np.array(shape.FACTS["canopy"]["frame"], float)      # aft, out, up: the last point before the edge turns in
	return float(frame[np.flatnonzero(np.diff(frame[:, 1]) < -0.2 * np.diff(frame[:, 0]))[0], 0])


@functools.cache
def ledge():
	# The opening's edge as far as its aft corner, the wall under its ledge, and which way is inward along it. The wall runs
	# straight where the edge bows out: the ledge is that much wider there
	line, k = edge()
	half = line[: k + 1]
	(a, y), (b, z) = P["sill"]["straight"]
	wide = P["sill"]["wide"] + np.where((half[:, 0] > a) & (half[:, 0] < b), np.maximum(half[:, 2] - np.interp(half[:, 0], [a, b], [y, z]), 0), 0)
	d = np.gradient(half[:, [0, 2]], axis=0)
	d /= np.linalg.norm(d, axis=1)[:, None]
	inward = np.stack([d[:, 1], 0 * d[:, 0], -d[:, 0]], -1)      # to the right hand of the way along it, seen from above
	inward[0] = [1, 0, 0]
	for i in range(1, len(inward)):      # no two of them may cross in the middle
		inward[i, 2] = -min(-inward[i, 2], half[i, 2] / (wide[i] + 0.07))
	wall = half + inward * (wide + 0.012)[:, None]
	wall[:, 0] = np.maximum(wall[:, 0], P["front"])
	wall[:, 2] = np.maximum(wall[:, 2], 0)
	return half, wall, inward


@functools.cache
def shelf():
	# The ledge's section all along the opening, front to back, from the skin's edge in: the edge, down its lip, a gutter for
	# what hangs from the shut lid, and the land its seal lies on
	line, _ = edge()
	seal, into = lid.under(line)
	low = UP * (0.0115 + 0.003 * np.exp(-(((line[:, 0] - 5.53) / 0.10) ** 2)))[:, None]      # lower round the aft corner, where the edge's sections stand wide apart
	step, near, far = line + into * 0.002 - UP * 0.0145, seal - into * 0.014 - low, seal + into * 0.014 - low
	deep = UP * np.interp(line[:, 0], *P["sill"]["gutter"])[:, None]
	return np.stack([line - UP * 0.0004, step, step + (near - step) * 0.12 - deep, step + (near - step) * 0.90 - deep, near, far])


@functools.cache
def brink():
	# The ledge's inner edge: just under the shut lid's seal, and a little further in
	return shelf()[-1]


def tub(part):
	make, floor = Maker(part), P["floor"]
	line, k = edge()
	half, wall, inward = ledge()
	inner = brink()
	low = lambda h, share: np.stack([wall[:, 0], np.full(len(half), h), wall[:, 2] * share], -1)
	head = np.minimum(half[:, 1] - 0.075, inner[: k + 1, 1] - 0.045)
	middle = [4.1, 0.6, 0.0]
	whole = lambda rows: make.place([np.vstack([r[:0:-1] * [1, 1, -1], r]) for r in np.array(rows)])
	loft(part, make.name("tub.ledge"), whole(shelf()), lambda i, j: "satin" if i else "seal", inside=make.place(middle), inward=True)
	rows = [inner[: k + 1], inner[: k + 1] - UP * 0.012, np.stack([wall[:, 0], head, wall[:, 2]], -1), low(0.44, 0.985), low(floor + 0.10, 0.92), low(floor, 0.86)]
	loft(part, make.name("tub.side"), whole(rows), lambda i, j: ("satin", "black", "pit", "pit", "pit")[i], inside=make.place(middle), inward=True, smooth=False)
	# behind the seat: from the opening's aft edge down to a deck, and from its fore edge to the floor
	arch = np.vstack([inner[k:], inner[k:-1][::-1] * [1, 1, -1]])
	(deep, high), share = P["deck"], np.linspace(1, -1, len(arch))
	reach = float(wall[-1, 2]) + 0.010
	lip = arch - UP * 0.012
	deck = np.stack([deep + 0.22 * (1 - np.abs(share) ** 3), np.full(len(arch), high), share * reach], -1)
	back_ = np.stack([np.full(len(arch), deep), np.full(len(arch), high - 0.004), share * reach], -1)
	rows = [arch, lip, *[lip + (deck - lip) * t + np.outer(1 - share**2, [0.03, 0, 0]) * 4 * t * (1 - t) for t in (0.25, 0.5, 0.75, 1.0)], back_, np.stack([back_[:, 0], np.full(len(arch), floor - 0.004), share * reach], -1)]
	loft(part, make.name("tub.aft"), make.place(rows), lambda i, j: "satin" if i == 0 else "pit", inside=make.place(middle), inward=True, smooth=False)
	make.block("tub.floor", [(P["front"] + deep) / 2, floor - 0.004, 0], AFT * ((deep - P["front"]) / 2 + 0.02), UP * 0.006, OUT * (reach + 0.01), "black", 0)
	for z in (-1, 1):
		m = Maker(part, z)

		def on(s, by, up=0.0):      # a place on the ledge, that far in from the opening's edge
			rows = np.array([[np.interp(s, half[:, 0], r[: k + 1, i]) for i in range(3)] for r in shelf()[1:]])
			far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rows, axis=0)[:, [0, 2]], axis=1))])
			return np.array([np.interp(by, far, rows[:, i]) for i in range(3)]) + UP * up
		eyes = P["sill"]["eyes"]
		for s in P["sill"]["locks"]:
			lug(m, on(s, eyes))
		for s, up in ((P["sill"]["locks"][1] + 0.11, 0.013), (P["sill"]["locks"][-1] - 0.09, 0.008)):      # the lid's catches between them
			m.block("tub.catch", on(s, eyes - 0.008, up), AFT * 0.007, UP * up, OUT * 0.011, "bare", 0.002)
			m.block("tub.catch.foot", on(s + 0.022, eyes - 0.008, 0.005), AFT * 0.016, UP * 0.005, OUT * 0.008, "bare", 0.002)
		# what stands on the deck behind the seat
		m.block("tub.unit", [deep + 0.105, high + 0.048, 0.30], AFT * 0.085, UP * 0.05, OUT * 0.075, "pit", 0.010)
		m.block("tub.unit.lid", [deep + 0.105, high + 0.099, 0.30], AFT * 0.070, UP * 0.004, OUT * 0.060, "black", 0.004)
		m.tube("tub.lead", smooth([[deep + 0.03, high + 0.05, 0.225], [deep + 0.06, high + 0.12, 0.17], [deep + 0.15, high + 0.10, 0.12], [deep + 0.18, high + 0.004, 0.09]], 14), 0.011, "black", 10)
	make.block("tub.unit", [deep + 0.11, high + 0.035, 0], AFT * 0.07, UP * 0.036, OUT * 0.055, "pit", 0.008)


def lug(make, at):
	# One of the eyes the lid's hooks take: a plate across the ledge on a foot with two bolts
	outline = [(-0.018, 0.004), (-0.018, 0.009)] + [(0.0105 * math.cos(t), 0.020 + 0.0105 * math.sin(t)) for t in np.linspace(math.radians(158), math.radians(22), 9)] + [(0.018, 0.009), (0.018, 0.004)]
	hole = [(0.0055 * math.cos(t), 0.020 + 0.0055 * math.sin(t)) for t in np.linspace(math.radians(270), math.radians(-90), 17)]
	# cut round the hole and out through its foot, so that one outline holds both
	line = outline + [(0.0004, 0.004), *[(max(x, 0.0004) if i == 0 else min(x, -0.0004) if i == 16 else x, y) for i, (x, y) in enumerate([(-x, y) for x, y in hole])], (-0.0004, 0.004)]
	make.slab("tub.lug", [[at + [t, h, z] for z, h in line] for t in (-0.0035, 0.0035)], "bare")
	make.block("tub.lug.foot", at + [0, 0.003, 0.005], AFT * 0.012, UP * 0.003, OUT * 0.021, "bare", 0.002)
	for z in (-0.013, 0.013):
		make.turned("tub.lug.bolt", at + [-0.0075, 0.005, z], UP, [(0, 0.0036), (0.004, 0.0036)], "bare", 6, (False, True))


# --- the hood -----------------------------------------------------------------------------------------------------
def eased(a, b, c, reach, count):
	# A round corner at b between the lines from a and to c, that far along each at most
	p, q = (b + (e - b) * np.minimum(reach / np.maximum(np.linalg.norm(e - b, axis=1), 1e-6), 0.45)[:, None] for e in (a, c))
	return [p * (1 - t) ** 2 + b * 2 * t * (1 - t) + q * t * t for t in np.linspace(0, 1, count)]


def drawn(line, corner=None, each=6):
	# A line of places drawn as a smooth curve, so many steps from one to the next; at a corner it turns sharp
	p = np.asarray(line, float)
	if corner:
		return np.vstack([drawn(p[: corner + 1], None, each)[:-1], drawn(p[corner:], None, each)])
	run = np.maximum(np.linalg.norm(np.diff(p, axis=0), axis=1), 1e-6)
	slope = np.gradient(p, np.concatenate([[0], np.cumsum(run)]), axis=0)
	if p[0, 2] == 0:      # straight across the middle, where its other half meets it
		slope[0] *= [0, 0, 1]
	t = np.linspace(0, 1, each + 1)[:-1, None]
	rows = [(2 * t**3 - 3 * t**2 + 1) * p[k] + (t**3 - 2 * t**2 + t) * d * slope[k] + (3 * t**2 - 2 * t**3) * p[k + 1] + (t**3 - t**2) * d * slope[k + 1] for k, d in enumerate(run)]
	return np.vstack([*rows, p[-1:]])


def hood(part):
	q = {k: np.array(v, float) for k, v in P["hood"].items() if isinstance(v, list)}
	inside, corner = [3.5, 0.55, 0.0], q["corner"]
	# round from the middle of its front and back along its side: the collar's rim or the top's inner edge, its outer edge, the
	# shoulder and the foot, line by line
	middle = lambda one, first, share: np.vstack([[*one, 0.0], [one[0] + (first[0] - one[0]) * 0.3, one[1] + (first[1] - one[1]) * 0.3, first[2] * share], first])
	edge_ = np.vstack([middle(q["collar"], q["ridge"][0], 0.55), q["ridge"][1:]])
	low, foot = (np.vstack([middle(q[one], q[line][0], 0.55), q[line][1:]]) for one, line in (("brow", "shoulder"), ("nose", "foot")))
	rim = middle(q["rim"], corner, 0.55)
	a, b, c = drawn(edge_, 2), drawn(low), drawn(foot)
	n = 2 * 6      # the columns ahead of the top's fore corner
	inner = drawn(q["inner"], 1)      # from that corner beside the collar, then beside the box
	above = np.vstack([drawn(rim)[:n], inner])
	rows = eased(above, a, b, 0.012, 4) + eased(a, b, c, 0.05, 6) + [c]
	rows[0][n], top = a[n], np.vstack([a[n : n + 1], rows[0][n + 1 :]])
	seam = n + int(np.abs(a[n:, 0] - P["hood"]["seam"]).argmin())
	for z in (-1, 1):
		make = Maker(part, z)
		sheet(make, "hood.top", np.stack([inner + (top - inner) * t for t in (0, 0.25, 0.5, 0.75, 1)]), 0.004, "satin", "black", inside)
		sheet(make, "hood.side", np.array(rows), 0.004, "satin", "black", inside)
		# the collar round the fore end of the display's box: up from the hood's front edge to its rim, and in to the box
		up = drawn(rim)
		back = np.stack([np.full(n + 1, P["box"]["top"][1][0] + 0.012), np.full(n + 1, q["rim"][1] + 0.002), np.linspace(0, P["box"]["half"], n + 1)], -1)
		sheet(make, "hood.collar", np.array([rows[0][: n + 1], (rows[0][: n + 1] + up) / 2 - AFT * 0.003, *eased(rows[0][: n + 1], up, back, 0.008, 4), back]), 0.003, "satin", "black", [3.5, 0.6, 0.0])
		foot_ = inner[:7]      # and its cheek, back to where it meets the box's side
		sheet(make, "hood.cheek", np.array([foot_ + (corner + (inner[6] - corner) * np.linspace(0, 1, 7)[:, None] - foot_) * t for t in (0, 0.5, 1)]), 0.003, "satin", "black", [3.5, 0.6, 0.0])
		sheet(make, "hood.cheek.top", np.array([corner + (inner[6] - corner) * np.linspace(0, 1, 7)[:, None], back[-1] + (inner[6] - back[-1]) * np.linspace(0, 1, 7)[:, None]]), 0.003, "satin", "black", [3.5, 0.6, 0.0])
		apron(make, c)
		lip = np.array([inner[-1], (inner[-1] + top[-1]) / 2, *(r[-1] for r in rows)])      # a rubber bead along its aft edge
		make.tube("hood.bead", smooth(lip, 48), 0.0055, "black", 12)
		sheet(make, "hood.wall", np.array([inner[6:], inner[6:] - UP * 0.10]), 0.002, "black", "black", [3.5, 0.85, 0.5])
		make.tube("hood.seam", np.array([top[seam - n], *(r[seam] for r in rows[1:])]), 0.0009, "black", 6)
		skin = np.concatenate([inner[None], np.array(rows)[:, n:]])
		for p in q["screws"]:
			make.turned("hood.screw", *laid(skin, p), [(-0.001, 0.0045), (0.0035, 0.0045), (0.0045, 0.003)], "bare", 8, (False, True))


def laid(grid, p):
	# The place on a sheet nearest a point, and the sheet's own way out there, up or outboard
	g = grid[:, :, None, None]
	a, b, c, d = g[:-1, :-1], g[1:, :-1], g[:-1, 1:], g[1:, 1:]
	u, v = (w[..., None] for w in np.meshgrid(*[np.linspace(0, 1, 9)] * 2))
	at = (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v
	i, j, k, m = np.unravel_index(np.linalg.norm(at - p, axis=-1).argmin(), at.shape[:4])
	n = np.cross(b - a + d - c, c - a + d - b)[i, j, 0, 0]
	n /= np.linalg.norm(n)
	return at[i, j, k, m], n * (1 if n @ [0, 1, 0.6] > 0 else -1)


def apron(make, foot):
	# The dust cover that closes the gap between the hood's foot and the wall under the ledge, back to the panel beside it
	half, wall, _ = ledge()
	k = len(half)
	lip = brink()[:k] - UP * 0.012
	head = np.minimum(half[:, 1] - 0.075, brink()[:k, 1] - 0.045)
	low = np.stack([wall[:, 0], head, wall[:, 2]], -1)
	line = lip + (low - lip) * np.minimum(0.018 / np.maximum(lip[:, 1] - head, 1e-6), 1)[:, None]      # on that wall, just under the ledge
	cut = lambda p: np.vstack([p[p[:, 0] < 3.725], [[np.interp(3.725, p[:, 0], p[:, i]) for i in range(3)]]])
	arc = lambda p: np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	near, far = cut(foot), cut(line)
	at, by = arc(near), arc(far)
	far = np.stack([np.interp(at / at[-1], by / by[-1], far[:, i]) for i in range(3)], -1)
	far[:, 1] = np.minimum(far[:, 1], near[:, 1])
	run = np.gradient(far, axis=0)      # and a little into it
	far += np.stack([-run[:, 2], 0 * run[:, 0], run[:, 0]], -1) / np.linalg.norm(run[:, [0, 2]], axis=1)[:, None] * 0.006
	near = near + UP * 0.004
	sheet(make, "hood.apron", [near, (near + far) / 2 - UP * 0.010, far], 0.002, "cloth", "black", [3.4, 0.1, 0.4])


# --- the head-up display ------------------------------------------------------------------------------------------
def leaning(h, z, off=0.0):
	# A place on the combiner's plane, off it along its own square
	(s1, h1), (s0, h0) = P["combiner"]["top"], P["combiner"]["foot"]
	n = np.array([h1 - h0, -(s1 - s0), 0]) / math.hypot(h1 - h0, s1 - s0)
	return np.array([s0 + (s1 - s0) * (h - h0) / (h1 - h0), h, z]) + n * off


def loop(line, off=0.0, out=0.0, count=96):
	# The whole outline from its starboard half, evenly divided, corners at the foot kept
	half = smooth(np.array([[0, *q] for q in line]), count // 2 - 6)[:, 1:]
	foot = [[half[-1][0], z] for z in np.linspace(half[-1][1], -half[-1][1], 14)[1:-1]]
	whole = np.vstack([half, foot, (half * [1, -1])[:0:-1]])
	run = np.roll(whole, -1, 0) - np.roll(whole, 1, 0)
	whole = whole + np.stack([run[:, 1], -run[:, 0]], 1) / np.linalg.norm(run, axis=1)[:, None] * out
	return np.array([leaning(h, z, off) for h, z in whole])


def display(part, glass):
	make, q, box = Maker(part), P["combiner"], P["box"]
	outer, inner = (lambda off: loop(q["glass"], off, q["rim"])), (lambda off: loop(q["glass"], off))
	rings = np.stack([outer(-0.006), outer(0.006), inner(0.006), inner(-0.006)]).transpose(1, 0, 2)
	loft(part, make.name("combiner.frame"), make.place(np.concatenate([rings, rings[:1]])), "black", closed=True, smooth=False)
	for ring in rings[3:42:6]:      # its fasteners
		for z in (1, -1):
			p = (ring[0] + ring[3]) / 2 * [1, 1, z]
			n = leaning(1, 0, 1.0) - leaning(1, 0)
			make.turned("combiner.screw", p, -n, [(0, 0.0028), (0.0016, 0.0024)], "bare", 8, (False, True))
	clear = Maker(glass)
	for off, way in ((0.0015, 1), (-0.0015, -1)):
		ring = loop(q["glass"], off)
		mesh.cap(glass, clear.name("combiner"), clear.place(ring), "combiner", clear.place(ring.mean(0) - way * AFT))
	for side in (-1, 1):
		make = Maker(part, side)      # the arms that hold it, broad fore and aft
		grid = smooth_rows([[[a + (b - a) * t, h, z] for t in (0, 0.33, 0.67, 1)] for h, a, b, z in q["arm"]], 22)
		sheet(make, "combiner.arm", grid, 0.007, "black", "black", [3.75, 1.05, 0])
		low = [leaning(h, z) for h, z in ((1.052, 0.128), (1.022, 0.112), (0.996, 0.088))]      # the clamps on the frame's lower corners
		for a, b in zip(low, low[1:]):
			d = b - a
			side_ = np.cross(d, AFT)
			make.block("combiner.clamp", (a + b) / 2, d * 0.53, side_ / np.linalg.norm(side_) * 0.011, AFT * 0.013, "black", 0.002)
		rail = [([a, h, z], up, w) for a, h, z, up, w in ((3.58, 0.955, 0.108, 0.010, 0.007), (3.61, 0.958, 0.109, 0.017, 0.010), (3.80, 0.976, 0.113, 0.017, 0.010), (3.86, 0.983, 0.115, 0.012, 0.009), (3.888, 0.988, 0.116, 0.005, 0.006))]      # and the rails they stand on, beside the box, drawn in at their ends
		make.rings("combiner.rail", [ellipse(np.array(p), UP * up, OUT * w, 20, 6) for p, up, w in rail], "black")
		make.block("combiner.foot", [3.74, 0.975, 0.119], AFT * 0.075, UP * 0.022, OUT * 0.008, "black", 0.004)
		for s in (3.69, 3.79):
			make.turned("combiner.bolt", [s, 0.977, 0.126], OUT, [(0, 0.0075), (0.004, 0.0075), (0.005, 0.005)], "bare", 12, (False, True))
	# the box it stands on, let into the hood: two plates on its top, its two eyes at the front
	make, w = Maker(part), box["half"]
	aft, fore = np.array(box["top"], float)
	at = lambda t, by=0.0, z=0.0: np.array([*(fore + (aft - fore) * t), z]) + up * by
	along = np.array([*(aft - fore), 0.0]) / np.linalg.norm(aft - fore)
	up = np.array([-along[1], along[0], 0.0])
	ring = [at(0), at(1), at(1) + [0.10, -0.010, 0], at(1) + [0.10, -0.16, 0], at(0) + [0.01, -0.13, 0]]
	make.rings("display.box", [[p + OUT * z for p in ring] for z in (-w, w)], "satin", smooth=False)
	for a, b in ((0.012, 0.425), (0.44, 0.985)):
		make.rings("display.lid", [[at(s, by, z) for s, z in ((a, w - 0.003), (a, 0.003 - w), (b, 0.003 - w), (b, w - 0.003))] for by in (-0.001, 0.0025)], "satin", (False, True), smooth=False)
		for s in np.linspace(a + 0.03, b - 0.03, 4):
			for z in (0.010 - w, w - 0.010):
				make.turned("display.screw", at(s, 0.002, z), up, [(0, 0.003), (0.0018, 0.0026)], "bare", 8, (False, True))
	make.rings("display.label", [[at(s, by, z) for s, z in ((0.68, 0.012), (0.68, -0.022), (0.75, -0.022), (0.75, 0.012))] for by in (0.002, 0.0031)], "label", (False, True), smooth=False)
	h = np.array(box["camera"], float)
	make.rings("display.camera", [ellipse(h + [s, 0.0, -0.018], UP * a, OUT * b, 24, 4) for s, a, b in ((-0.012, 0.0165, 0.036), (0.0, 0.0185, 0.0375), (0.035, 0.0185, 0.0375), (0.062, 0.010, 0.030))], "satin")
	for p, r, finish in ((h, 0.0150, "lens_blue"), (np.array(box["second"], float), 0.0100, "screen")):
		make.turned("display.eye", p + [-0.010, 0, 0], -AFT, [(0, r + 0.002), (0.012, r + 0.002), (0.013, r), (0.006, r)], "black", 24, (False, False))
		make.turned("display.eye.glass", p + [-0.014, 0, 0], -AFT, [(0, r + 0.0005), (0.0025, r * 0.75), (0.0035, r * 0.35)], finish, 24, (False, True))
	p = np.array(box["plunger"], float)
	make.turned("display.plunger", p - UP * 0.010, UP + AFT * -0.3, [(0, 0.007), (0.016, 0.007), (0.020, 0.0045)], "black", 14, (False, True))


def smooth_rows(rows, count):
	# A grid of rows drawn as more of them, on smooth curves through each column
	p = np.asarray(rows, float)
	return np.stack([smooth(p[:, k], count) for k in range(p.shape[1])], 1)


# --- the panel ----------------------------------------------------------------------------------------------------
def fitted(part):
	# The panels, consoles, stick, throttles and walls of the pilot's own view (interior.py), without what is too small to see
	# through the glass: a piece under LEAST across, its lettering, and the rows of rivets, keys' wells and treads
	import interior
	for own in interior.outside().parts.values():
		v, islands = np.array(own.vertices), {}
		for k, name in enumerate(own.islands):
			islands.setdefault(re.sub(r"(\.(top|foot|a|b|0|-1|pointer|line|floor))+$", "", name), []).append(k)
		for name, faces in islands.items():
			corners = v[sorted({i for k in faces for i in own.faces[k]})]
			if np.ptp(corners, axis=0).max() < LEAST or any(word in name for word in ("well.", "rivet", "screw", "rib.", "tread", "chequer", ".rim", "gaiter")):
				continue
			for k in faces:
				part.add(interior.metres(v[own.faces[k]]), [list(range(len(own.faces[k])))], PLAINER.get(own.finishes[k], own.finishes[k]), [[tuple(np.asarray(p, float) / 1000) for p in own.flat[k]]], name, smooth=own.smooth[k])


# --- the pilot ----------------------------------------------------------------------------------------------------
# ANSUR II's median male, metres, as the F/A-18C's pilot (tools/fa18c, layout.pilot)
BODY = {"waist": 0.22, "chest": 0.44, "arm": 0.363, "fore": 0.3485, "thigh": 0.52, "shin": 0.42}


def limb(make, name, points, radii, finish, count=9):
	p = smooth(points, count)
	make.tube(name, p, np.interp(np.linspace(0, 1, count), np.linspace(0, 1, len(radii)), radii), finish, 18)


def pilot(part):
	make, up, ahead = Maker(part), LEAN, AHEAD
	at = lambda high, fore, z=0.0: seat.at(high + 0.005, fore + 0.012, z)
	rows = []
	for high, wide, deep, power in ((-0.01, 0.15, 0.20, 2.6), (0.03, 0.186, 0.245, 2.6), (0.12, 0.183, 0.245, 2.5), (BODY["waist"], 0.170, 0.250, 2.4), (0.34, 0.172, 0.275, 2.4), (BODY["chest"], 0.182, 0.290, 2.4), (0.52, 0.192, 0.262, 2.5), (0.565, 0.188, 0.220, 2.5), (0.60, 0.162, 0.180, 2.3), (0.63, 0.115, 0.150, 2.1), (0.655, 0.080, 0.130, 2.0)):
		rows.append(ellipse(at(high, 0.004 + deep / 2), OUT * wide, ahead * deep / 2, 30, power))
	make.rings("pilot.trunk", rows, "suit")
	vest = []
	for high, wide, deep, power in ((0.16, 0.176, 0.250, 2.6), (0.17, 0.187, 0.272, 2.6), (0.30, 0.186, 0.290, 2.6), (0.42, 0.190, 0.306, 2.6), (0.52, 0.176, 0.282, 2.6), (0.575, 0.150, 0.232, 2.6), (0.585, 0.135, 0.212, 2.4)):
		vest.append(ellipse(at(high, 0.002 + deep / 2), OUT * wide, ahead * deep / 2, 30, power))
	make.rings("pilot.vest", vest, "vest")
	for z in (-1, 1):
		m = Maker(part, z)
		m.block("pilot.pouch", at(0.27, 0.300, 0.085), up * 0.050, OUT * 0.045, ahead * 0.018, "vest", 0.010)
		line = smooth([at(0.17, 0.272, 0.05), at(0.32, 0.304, 0.066), at(0.45, 0.314, 0.086), at(0.545, 0.268, 0.100), at(0.605, 0.175, 0.104), at(0.62, 0.05, 0.098)], 18)
		m.rings("pilot.strap", [[p + OUT * w + n * k for w, k in ((-0.021, 0), (-0.021, 0.004), (0.021, 0.004), (0.021, 0))] for p, n in zip(line, normals(line))], "webbing", smooth=False)
		c, n = line[10], normals(line)[10]      # the harness's release: a black block with a white ring round its button
		side_ = np.cross(n, OUT)
		m.block("pilot.release", c + n * 0.012, side_ / np.linalg.norm(side_) * 0.034, OUT * 0.026, n * 0.010, "black", 0.006)
		m.turned("pilot.release.ring", c + n * 0.022, n, [(0, 0.017), (0.0015, 0.017)], "white", 20, (False, True))
		m.turned("pilot.release.button", c + n * 0.023, n, [(0, 0.0085), (0.003, 0.0080)], "black", 16, (False, True))
	head = np.array([*P["helmet"], 0.0])
	neck = at(0.625, 0.085)
	make.tube("pilot.neck", [neck - up * 0.02, neck + (head - neck) * 0.45, head - UP * 0.05], [0.084, 0.072, 0.070], "suit", 20)
	helmet(part, head)
	right, left = np.array(P["hands"]["right"]), np.array(P["hands"]["left"])
	for z, hand in ((1, right), (-1, left)):
		shoulder = at(0.552, 0.080, 0.200 * z)
		span = hand - shoulder
		far = min(float(np.linalg.norm(span)), BODY["arm"] + BODY["fore"] - 0.02)
		d = span / np.linalg.norm(span)
		along = (BODY["arm"] ** 2 - BODY["fore"] ** 2 + far**2) / (2 * far)
		out_ = math.sqrt(max(BODY["arm"] ** 2 - along**2, 0))
		way = np.array([0.35, -0.80, 0.30 * z])
		way -= d * (way @ d)
		elbow = shoulder + d * along + way / np.linalg.norm(way) * out_
		limb(make, "pilot.arm", [shoulder + [0.01, 0.015, -0.03 * z], (shoulder + elbow) / 2 + [0, 0.004, 0.006 * z], elbow], [0.072, 0.070, 0.062, 0.055, 0.052], "suit", 11)
		limb(make, "pilot.arm", [elbow + (elbow - hand) / np.linalg.norm(elbow - hand) * 0.02, elbow + (hand - elbow) * 0.45, hand - (hand - elbow) * 0.16], [0.052, 0.054, 0.046, 0.038], "suit", 9)
		w = (hand - elbow) / np.linalg.norm(hand - elbow)
		make.tube("pilot.glove", [hand - w * 0.085, hand - w * 0.05, hand - w * 0.01, hand + w * 0.03, hand + w * 0.05], [0.036, 0.034, 0.045, 0.042, 0.020], "glove", 14)
		hip, knee, ankle = at(0.085, 0.10, 0.095 * z), np.array([3.805, 0.545, 0.152 * z]), np.array([3.475, 0.285, 0.155 * z])
		limb(make, "pilot.leg", [hip, (hip + knee) / 2 + [0, 0.018, 0], knee], [0.098, 0.094, 0.084, 0.070, 0.062], "suit", 11)
		limb(make, "pilot.leg", [knee + [0.015, 0.012, 0], (knee + ankle) / 2 + [0.012, -0.012, 0], ankle], [0.062, 0.060, 0.056, 0.044], "suit", 9)
		make.rings("pilot.boot", [ellipse(ankle + [s, h, 0], a, OUT * b, 16, 2.6) for s, h, a, b in ((0.055, -0.01, UP * 0.045, 0.040), (0.02, -0.035, UP * 0.060, 0.045), (-0.05, -0.02, UP * 0.045, 0.048), (-0.11, 0.02, UP * 0.030, 0.050), (-0.155, 0.055, UP * 0.018, 0.038))], "black")


def normals(line):
	# Square to a line that runs up the body's front, away from it
	d = np.gradient(line, axis=0)
	n = np.cross(d, OUT)
	n *= np.sign((n * (line - seat.at(0.35, 0.08))).sum(1))[:, None]
	return n / np.linalg.norm(n, axis=1)[:, None]


def helmet(part, c):
	# The pale helmet with its visor down, the mask and its hose
	make = Maker(part)
	size = np.array([0.138, 0.126, 0.120])      # its half length, height and breadth

	def ball(turn, high, by=0.0):      # a place on the shell: turn round from ahead, and up, radians
		p = np.array([-math.cos(high) * math.cos(turn), math.sin(high), math.cos(high) * math.sin(turn)])
		return c + p * (size + by)

	def ease(x, a, b):
		t = min(max((x - a) / (b - a), 0), 1)
		return t * t * (3 - 2 * t)

	def low(turn):      # how low the shell comes round the head: over the brow ahead, down over the ears to the nape
		away = abs((turn + math.pi) % (2 * math.pi) - math.pi)
		return math.radians(14 - 72 * ease(away, 0.72, 1.12))

	turns, shares = np.linspace(0, 2 * math.pi, 48, endpoint=False), np.linspace(0, 1, 13)
	outer = [[ball(t, low(t) + (math.radians(88) - low(t)) * k) for t in turns] for k in shares]
	inner = [[ball(t, low(t) + (math.radians(88) - low(t)) * k, -0.012) for t in turns] for k in (0.25, 0.0)]
	make.rings("pilot.helmet", [*inner, *outer], "helmet", (False, True))

	def band(name, wide, foot, head, by, finish, cols=23, count=8):      # a shell over the shell: the visor, its cover
		face = lambda y: [[ball(t, foot(t) + (head(t) - foot(t)) * k, y) for t in np.linspace(-wide, wide, cols)] for k in np.linspace(0, 1, count)]
		sheet(make, name, face(by), 0.005, finish, finish, c)

	band("pilot.visor.cover", 1.12, lambda t: math.radians(13 + 9 * (t / 1.12) ** 2), lambda t: math.radians(58 - 26 * (t / 1.12) ** 2), 0.011, "helmet")
	band("pilot.visor", 1.05, lambda t: math.radians(-32 + 26 * abs(t / 1.05) ** 2.5), lambda t: math.radians(16 + 6 * (t / 1.05) ** 2), 0.007, "visor")
	for z in (-1, 1):
		m = Maker(part, z)
		m.turned("pilot.helmet.ear", c + [0.014, -0.045, 0.108], [0, -0.12, 1], [(0, 0.052), (0.010, 0.050), (0.017, 0.038), (0.019, 0.016)], "mask", 24)
		m.turned("pilot.visor.pivot", ball(1.16, 0.30, 0.008), [-0.45, 0.25, 0.86], [(0, 0.019), (0.008, 0.018), (0.011, 0.011)], "black", 16)
		m.block("pilot.mask.clip", c + [-0.055, -0.066, 0.092], [0.034, -0.004, 0.018], [0, 0.011, 0], [0.002, 0, -0.006], "bare", 0.003)
	face = c + [-0.02, -0.055, 0]
	make.rings("pilot.face", [ellipse(face + [s, h, 0], UP * a, OUT * b, 18, 2.2) for s, h, a, b in ((0.06, 0.0, 0.085, 0.085), (-0.04, 0.0, 0.085, 0.082), (-0.085, 0.01, 0.060, 0.062), (-0.105, 0.015, 0.03, 0.035))], "cover")      # a dark cloth hood: no photo shows skin
	m0 = c + [-0.122, -0.082, 0]
	make.rings("pilot.mask", [ellipse(m0 + [s, h, 0], a, OUT * b, 20, 2.4) for s, h, a, b in ((0.045, 0.015, [0.012, 0.060, 0], 0.054), (0.010, 0.005, [0.016, 0.054, 0], 0.049), (-0.018, -0.008, [0.018, 0.042, 0], 0.037), (-0.038, -0.020, [0.014, 0.027, 0], 0.024))], "mask")
	for z in (-1, 1):      # its pale cheeks
		m = Maker(part, z)
		m.rings("pilot.mask.cheek", [[m0 + p for p in ([0.012, 0.052, 0.026 + by], [-0.022, 0.022, 0.030 + by], [-0.020, -0.028, 0.034 + by], [0.014, -0.030, 0.048 + by], [0.020, 0.020, 0.048 + by])] for by in (-0.004, 0.0045)], "hose", smooth=False)
	make.turned("pilot.mask.valve", m0 + [-0.032, -0.024, 0], [-0.8, -0.45, 0], [(0, 0.020), (0.014, 0.019), (0.016, 0.012)], "black", 18)
	foot = seat.at(0.24, 0.34, -0.105)
	line = smooth([m0 + [-0.018, -0.050, 0.0], m0 + [-0.02, -0.12, -0.02], (m0 + foot) / 2 + [-0.03, -0.01, -0.05], foot, foot + [0.06, -0.12, -0.05]], 42)
	make.tube("pilot.hose", line, [0.0165 + 0.0022 * (i % 2) for i in range(len(line))], "hose", 14)


def build():
	# The nodes' parts
	pit, glass, crew = Part(), Part(), Part()
	tub(pit)
	hood(pit)
	display(pit, glass)
	fitted(pit)
	seat.build(pit, empty=False)
	pilot(crew)
	return {"cockpit": pit, "cockpit_combiner": glass, "cockpit_canopy": lid.build(), "pilot": crew}


def add(out):
	out.update({name: mesh.stitched(mesh.cleaned(part)) for name, part in build().items()})
