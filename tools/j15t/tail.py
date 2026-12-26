# The J-15T's tail where the skin has parted: the boom's end, an arch the
# tailplane's blade turns inside, and the tailplane with its root carried in
# beneath the boom to the engine. Places in the measuring frame (frame.py), metres
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import numpy as np  # noqa: E402

import airframe as shape  # noqa: E402
import mesh  # noqa: E402
from airframe import FACTS, curved  # noqa: E402
from mesh import Part, cap, ladder, loft  # noqa: E402
from shapes import Maker  # noqa: E402
from wells import back, metres  # noqa: E402

F = FACTS["fittings"]["tail"]


def placed(rows, sign):
	# Rings of (station, height, side) in Blender's axes, on their own side
	return metres(np.asarray(rows, float) * [1, 1, sign])


def columns(s):
	# The boom's outline there, its columns held to the shoulder's corners and, down its outer side, to the heights the arch steps at
	p = shape.boom(s, 480)
	p = np.vstack([p, p[:1]])
	run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
	crest = 101      # boom()'s own corners: 0.09, 0.06 and 0.06 of its columns
	side = slice(crest, crest + int(np.argmin(p[crest:, 1] > -0.58)) + 1)
	steps = [h for a, b in zip(F["arch"], F["arch"][1:]) if b[0] - a[0] < 0.006 for h in (a[0], b[0])]
	pins = [0, *run[[43, 72, crest]], *np.interp([0.05, *(-h for h in sorted(steps, reverse=True)), 0.55], -p[side][:, 1], run[side]), run[-1]]
	counts = [14, 8, 10, 6, 6, 1, 16, 1, 8, 80]
	at = np.concatenate([np.linspace(a, b, n + 1)[:-1] for a, b, n in zip(pins[:-1], pins[1:], counts, strict=True)])
	return np.stack([np.interp(at, run, p[:, k]) for k in (0, 1)], 1)


def boom(part, sign):
	# The boom from where the skin parts to its open end, its walls' thickness and the dark inside
	middle = (float(shape.RIDGE(19.0)) + float(shape.BOOM_OUT(19.0))) / 2

	def end(p):      # its foot, which the arch cuts ahead of there, only just out of the skin; the shoulder's band ends at a joint across it
		s = np.maximum(np.interp(p[:, 1], *zip(*F["arch"])), shape.PART + 0.008)
		s = np.where((p[:, 0] < middle) & (p[:, 1] > -0.4), np.interp(p[:, 1], *zip(*F["lip"])), s)      # the side by the engine runs smoothly
		return np.where((p[:, 0] < float(shape.RIDGE(19.0)) + 0.002) & (p[:, 1] > -0.5), np.maximum(s, F["joint"]), s)

	stations = np.linspace(shape.PART - 0.12, 19.08, 26)
	grid = np.stack([columns(float(s)) for s in stations])

	def ring(t, inset=0.0, ahead=0.0):
		p = grid[8]
		for _ in range(14):
			s = shape.PART + t * (end(p) - shape.PART) - ahead
			k = np.clip((s - stations[0]) / (stations[1] - stations[0]), 0, len(stations) - 1.001)
			i, w = k.astype(int), (k % 1)[:, None]
			p = grid[i, np.arange(grid.shape[1])] * (1 - w) + grid[i + 1, np.arange(grid.shape[1])] * w
		if inset:
			d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
			normal = np.stack([d[:, 1], -d[:, 0]], 1) / np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
			inward = np.sign(np.sum((p.mean(0) - p) * normal))
			p = p + normal * inward * inset
		return np.stack([s, p[:, 1], p[:, 0]], 1)

	def clear(p, reach=0.612):      # its inner side kept between the engine's skin and its pipe
		p = p.copy()
		d = p[:, 1:] - [-0.43, 1.257]
		r = np.maximum(np.hypot(*d.T), 1e-6)
		p[:, 1:] += d * np.maximum(reach / r - 1, 0)[:, None]
		return p

	rows = [ring(0, 0.006) for _ in range(2)] + [ring(t) for t in np.linspace(0, 1, 9)]      # the first two inside the skin before it
	for row, by in zip(rows[:2], (0.02, 0.004)):
		row[:, 0] -= by
	rows = np.stack([clear(r) for r in rows])
	loft(part, f"boom_{sign}", placed(rows, sign), "skin", closed=True)
	rim = clear(ring(1, F["wall"]), 0.622)
	near = (rim[:, 2] > middle) & (rim[:, 1] > -0.45)      # its lip's inner edge close beside the blade
	rim[near, 2] = np.minimum(rim[near, 2], F["blade"]["outside"][0][1] + 0.004)
	aft = placed([1, 0, 0], sign) - placed([0, 0, 0], sign)
	loft(part, f"boom_{sign}.rim", placed([np.vstack([r, r[:1]]) for r in (rows[-1], rim)], sign), "skin", facing=aft)
	behind = lambda p: np.column_stack([p[:, :2], np.minimum(p[:, 2], F["blade"]["outside"][0][1] - 0.007)])      # the blade's outer face hides it
	bore = behind(clear(rim - [0.004, 0, 0], 0.622))
	def drawn(p, by):      # a section drawn in towards the one place that sees the whole of its bend, clear of the engine: an inset by its walls crosses itself in the thin lip there
		eye = np.array([0, float(shape.LEDGE(p[:, 0].mean())) - 0.1, middle])
		return clear(p + (eye - p) * [0, by, by], 0.624)

	inner = [rim, bore, behind(drawn(ring(0.35), 0.3)), behind(drawn(ring(0, ahead=0.09), 0.5))]      # narrowing in the dark, within its own section all the way
	loft(part, f"boom_{sign}.inside", placed(inner, sign), "dark", closed=True, inward=True)
	cap(part, f"boom_{sign}.back", placed(inner[-1], sign), "dark", placed(inner[-1].mean(0) - [1, 0, 0], sign))


# --- the tailplane --------------------------------------------------------------
T = FACTS["tailplane"]
LEAN = math.tan(math.radians(T["dihedral"]))
FORE, AFT = (np.array(T["corners"][k], float) for k in (0, 3))


def edge(s):
	# The side of the line the tailplane's own section ends on, at a station
	return FORE[1] + (AFT[1] - FORE[1]) * (s - FORE[0]) / (AFT[0] - FORE[0])


def half(s):
	# Its half thickness there
	return 0.04 * float(np.linalg.norm(AFT - FORE)) * float(shape.aerofoil((s - FORE[0]) / (AFT[0] - FORE[0])))


FOLD = T["fold"]


def across(z):
	# The leading and trailing edges where the tailplane is cut chordwise at a side
	lead0, lead1, trail1, trail0 = (np.array(c, float) for c in T["corners"])
	return [a + (b - a) * (z - a[1]) / (b[1] - a[1]) for a, b in ((lead0, lead1), (trail0, trail1))]


def rib(s, z):
	# The section's middle height and half thickness at a place out along it
	(a, _), (b, _) = across(z)
	return T["pivot"][1] + (z - FORE[1]) * LEAN, 0.04 * (b - a) * float(shape.aerofoil((s - a) / (b - a)))


def slotted(part, name, z, sign, out):
	# A flat rib closing the panel at a side, facing out or in, notched from above where the arms pass
	(a, _), (b, _) = across(z)
	wide = FOLD["width"] / 2 + 0.003
	cuts = [s + k * wide + j for s in FOLD["arms"] for k in (-1, 1) for j in (-1e-4, 1e-4)]
	stations = np.unique(np.concatenate([(a + b) / 2 - (b - a) / 2 * np.cos(np.linspace(0, math.pi, 29)), cuts]))
	rows = []
	for s in stations:
		middle, t = rib(s, z)
		notch = out and any(abs(s - x) < wide for x in FOLD["arms"])
		rows.append([(s, middle - t, z), (s, middle - t + 0.008 if notch else middle + t, z)])
	loft(part, name, placed(rows, sign), "skin", facing=placed([0, 0, 1 if out else -1], sign) - placed([0, 0, 0], sign), smooth=False)


def stabilator(sign):
	# The tailplane as far as its fold, with the slots its outer part's arms lie in
	part, side = Part(), "right" if sign > 0 else "left"
	line = FOLD["line"] - shape.GAP / 2
	lead, trail = across(line)
	p = placed(shape.panel([T["corners"][0], lead, trail, T["corners"][3]], T["pivot"][1], 0.04, spans=6, dihedral=T["dihedral"]), sign)
	loft(part, f"stabilator_{side}", p, "skin", closed=True)
	ladder(part, f"stabilator_{side}.root", p[0], 0, "skin", p.mean((0, 1)))
	slotted(part, f"stabilator_{side}.rib", line, sign, True)
	flat = lambda v: back(v)[:, [0, 2]] * [1, sign]
	inner, wide = FOLD["hinge"][0] - FOLD["end"] - 0.014, FOLD["width"] / 2 + 0.003
	for k, s in enumerate(FOLD["arms"]):
		corners = [(s - wide, inner), (s + wide, inner), (s + wide, line + 0.01), (s - wide, line + 0.01)]
		_, rest = mesh.window(part, corners, flat, lambda m, n: (n[:, 2] > 0.5) & (back(m)[:, 2] * sign > inner - 0.3) & (np.abs(back(m)[:, 0] - s) < 0.6))
		part.__dict__.update(rest.__dict__)
		top, low = (lambda s, z: sum(rib(s, z))), (lambda s, z: rib(s, z)[0] - rib(s, z)[1] + 0.008)
		sides = np.linspace(inner, line, 5)
		for x, way in ((s - wide, 1), (s + wide, -1)):
			loft(part, f"slot_{side}.{k}.{way}", placed([[(x, low(x, z), z), (x, top(x, z), z)] for z in sides], sign), "strut", facing=placed([way, 0, 0], sign) - placed([0, 0, 0], sign), smooth=False)
		ends = np.linspace(s - wide, s + wide, 3)
		loft(part, f"slot_{side}.{k}.back", placed([[(x, low(x, inner), inner), (x, top(x, inner), inner)] for x in ends], sign), "strut", facing=placed([0, 0, 1], sign) - placed([0, 0, 0], sign), smooth=False)
		loft(part, f"slot_{side}.{k}.floor", placed([[(x, low(x, z), z) for x in ends] for z in sides], sign), "dark", facing=placed([0, 1, 0], sign) - placed([0, 0, 0], sign), smooth=False)
		make = Maker(part, sign)
		make.tube(f"slot.pin", [[s - wide, rib(s, 3.265)[0] + FOLD["hinge"][1], FOLD["hinge"][0]], [s + wide, rib(s, 3.265)[0] + FOLD["hinge"][1], FOLD["hinge"][0]]], 0.011, "chrome", 12)
	first, last, count = FOLD["bolts"]
	make = Maker(part, sign)
	for i, s in enumerate(np.linspace(first, last, count)):      # the rows of bolts between the arms
		for up in (-0.35, 0.05, 0.45):
			middle, t = rib(s, line)
			make.turned("rib.bolt", [s + 0.03 * (up > 0.2), middle + t * up, line - 0.001], [0, 0, 1], [(0, 0.0055), (0.0035, 0.005)], "chrome", 8, (False, True))
	root(part, sign)
	blade(part, sign)
	return part


def tailplane(sign):
	# Its outer part, which folds up on two arms reaching in over the fixed part's rib
	part, side = Part(), "right" if sign > 0 else "left"
	line = FOLD["line"] + shape.GAP / 2
	lead, trail = across(line)
	p = placed(shape.panel([lead, T["corners"][1], T["corners"][2], trail], rib(lead[0], line)[0], 0.04, spans=7, dihedral=T["dihedral"]), sign)
	loft(part, f"tailplane_{side}", p, "skin", closed=True)
	ladder(part, f"tailplane_{side}.tip", p[-1], 0, "skin", p.mean((0, 1)))
	slotted(part, f"tailplane_{side}.rib", line, sign, False)
	half_, pivot, end = FOLD["width"] / 2, FOLD["hinge"][0], FOLD["end"]
	for k, s in enumerate(FOLD["arms"]):
		rows = []
		for z in np.concatenate([pivot - end * np.cos(np.linspace(0, math.pi / 2, 6)), np.linspace(pivot, line + 0.02, 6)[1:]]):
			middle, t = rib(s, z)
			deep = FOLD["depth"] * t
			round_ = math.sqrt(max(1 - (max(pivot - z, 0) / end) ** 2, 0.0))      # its end rounded about the hinge
			axis = middle + FOLD["hinge"][1]
			high = [min(sum(rib(x, z)) - 0.0008, axis + (sum(rib(x, z)) - axis) * (0.25 + 0.75 * round_)) for x in (s - half_, s + half_)]
			low = axis + (middle + t - deep - axis) * (0.25 + 0.75 * round_)
			rows.append([(s - half_, low, z), (s - half_, high[0], z), (s + half_, high[1], z), (s + half_, low, z)])
		p = placed(rows, sign)
		loft(part, f"arm_{side}.{k}", p, lambda i, j: "skin" if j == 1 else "strut", closed=True, smooth=False)
		cap(part, f"arm_{side}.{k}.end", p[0], "strut", p[3].mean(0))
	make = Maker(part, sign)
	for z in FACTS["fittings"]["tail"]["wicks"]:      # the static dischargers along its trailing edge
		s, h = across(z)[1][0], rib(across(z)[1][0], z)[0]
		make.tube("wick", [[s - 0.03, h, z], [s + 0.035, h, z]], [0.009, 0.007], "skin", sides=10)
		make.tube("wick.rod", [[s + 0.03, h, z], [s + 0.11, h, z]], [0.004, 0.003], "black", sides=8)
	return part


def root(part, sign):
	# Its root inboard of its own section, beneath the boom, out to the engine
	within = lambda s: float(np.interp(s, *zip(*F["root"])))
	start, stop = F["root"][0][0], F["root"][-1][0]
	hub = F["recess"]
	joint, high, far_ = (np.array(c) for c in zip(*F["hump"]))
	fore = joint[0]
	stations = np.concatenate([[start, fore - 0.001], np.linspace(fore, hub["stations"][1] - 0.003, 4), [hub["stations"][1]], np.linspace(hub["stations"][1] + 0.08, F["root"][-2][0], 7)[:-1], np.linspace(F["root"][-2][0], stop, 8)])
	rows = []
	for s in stations:
		out, reach, t = edge(s) - 0.001, edge(s) - within(s), half(s)
		k = min(reach / 0.3, 1)      # near its aft corner it narrows to nothing, its columns with it
		far = reach / k
		sunk = hub["depth"] if s < hub["stations"][1] - 1e-6 else 0
		near, off = (float(np.interp(s, joint, c)) - T["pivot"][1] if fore <= s < joint[-1] else 0.0 for c in (high, far_))      # the hump that carries the shoulder's band on between the blade and the engine
		top = [(0, t), (0.003, t), (0.004, t - sunk), (0.085, t - sunk), (0.086, t), (0.1, max(t, near)), (far - 0.09, max(t, near + (off - near) * 0.6)), (far - 0.012, max(0.012 * k, off)), (far, max(0.006 * k, off - 0.012))]
		low = [(q, -h) for q, h in top[::-1] if q not in (0.003, 0.004, 0.085, 0.086)]
		low = [(q, -t if q == 0 else h) for q, h in low]
		rows.append([(s, T["pivot"][1] + h - q * k * LEAN, out - q * k) for q, h in top + low])
	finish = lambda i, j: "bay" if j in (1, 2, 3) and stations[i] < hub["stations"][1] - 0.002 else "skin"
	p = placed(rows, sign)
	loft(part, f"root_{sign}", p, finish, closed=True, smooth=False)
	cap(part, f"root_{sign}.fore", p[0], "dark", p[3].mean(0))
	# The spindle's fairing carried on ahead of it, in the open beneath the boom
	(a, _), floor = hub["stations"], T["pivot"][1] + half(start) - hub["depth"] - 0.004
	box = [[(s, h, z) for z, h in ((edge(s) - 0.012, floor), (edge(s) - 0.085, floor), (edge(s) - 0.085, floor - 0.06), (edge(s) - 0.012, floor - 0.06))] for s in (a, start)]
	p = placed(box, sign)
	loft(part, f"hub_{sign}", p, "dark", closed=True, smooth=False)
	cap(part, f"hub_{sign}.fore", p[0], "dark", p.mean((0, 1)))
	# The low fairing that runs aft along its top from the blade's foot
	rows = []
	for s in np.linspace(hub["stations"][1] + 0.004, F["ridge"][-1][0], 16):
		tall, wide = (float(np.interp(s, [r[0] for r in F["ridge"]], [r[k] for r in F["ridge"]])) for k in (1, 2))
		a = np.linspace(0, math.pi, 9)
		foot = T["pivot"][1] + half(min(s, AFT[0] - 0.01)) - 0.004
		rows.append([(s, foot + tall * math.sin(x) ** 1.2, edge(min(s, AFT[0])) + F["ridge_side"] + wide * math.cos(x)) for x in a])
	p = placed(rows, sign)
	loft(part, f"ridge_{sign}", p, "skin", inside=placed([19.6, -0.9, 2.25], sign))
	cap(part, f"ridge_{sign}.fore", p[0], "skin", p[4].mean(0))


def blade(part, sign):
	# The upright blade on the tailplane's root, turning in the boom's arch
	f = F["blade"]
	top, out, within = (curved(f[k]) for k in ("top", "outside", "inside"))
	base = lambda s: T["pivot"][1] + half(s) - 0.012
	last = f["top"][-1][0]
	stations = np.concatenate([np.linspace(f["top"][0][0], 19.0, 9), np.linspace(19.0, last, 18)[1:]])
	rows = []
	for s in stations:
		t, o, i, b = float(top(s)), float(out(s)), float(within(s)), base(s)
		w = (o - i) / 2
		crown = min(3 * w, max(t - b, 0.002) * 0.8)
		a = np.linspace(0, math.pi, 17)
		arch = [(t - crown * (1 - math.sin(x) ** 0.9), (o + i) / 2 + w * math.cos(x)) for x in a]
		wall = np.linspace(0, 1, 9)[:-1]
		ring = [(b + (t - crown - b) * q, o) for q in wall] + arch + [(b + (t - crown - b) * q, i) for q in wall[::-1]]
		rows.append([(s, h, z) for h, z in ring])
	p = placed(rows, sign)
	made = Part()
	loft(made, f"blade_{sign}", p, "skin", closed=True)
	cap(made, f"blade_{sign}.aft", p[-1], "skin", p[-3].mean(0), smooth=True)
	cap(made, f"blade_{sign}.fore", p[0], "skin", p[3].mean(0))
	# Its outer face cut away round the spindle, whose cover stands in the cut and stops short of the open recess
	(s0, h0), r, deep = f["arc"], f["radius"], f["deep"]
	face, rest = mesh.chosen(made, lambda m, n: back(m)[:, 2] * sign > float(within(18.9) + out(18.9)) / 2)
	face, _ = mesh.clip(face, lambda v: r - np.hypot(back(v)[:, 0] - s0, back(v)[:, 1] - h0))
	part.__dict__.update(mesh.joining(part, rest, face).__dict__)
	z, outward = float(out(18.9)), placed([0, 0, 1], sign) - placed([0, 0, 0], sign)
	a = np.linspace(0, math.pi, 41)
	arc = lambda reach, z: [(s0 + reach * math.cos(x), h0 + reach * math.sin(x), z) for x in a]
	loft(part, f"blade_{sign}.reveal", placed([arc(r, z), arc(r, z - deep)], sign), "skin", inside=placed([s0, h0 + 9, z], sign), smooth=True)
	(fore, low), (aft, _) = f["plate"]
	across_ = np.linspace(fore, aft + 0.004, 24)
	high = [h0 + math.sqrt((r + 0.004) ** 2 - (s - s0) ** 2) for s in across_]
	edges = [[(s, max(h, low), z - deep + d) for s, h in zip(across_, high)] for d in (0,)] + [[(s, low, z - deep + d) for s in across_] for d in (0, -0.01)]
	loft(part, f"blade_{sign}.cover", placed(edges[:2], sign), "skin", facing=outward)
	loft(part, f"blade_{sign}.cover.foot", placed(edges[1:], sign), "skin", facing=placed([0, -1, 0], sign) - placed([0, 0, 0], sign))
	loft(part, f"blade_{sign}.cover.fore", placed([[(fore, h, z - deep) for h in (low, high[0])], [(fore, h, z - deep - 0.01) for h in (low, high[0])]], sign), "skin", facing=placed([-1, 0, 0], sign) - placed([0, 0, 0], sign))
	behind = f["behind"]      # the recess's inner wall, closed behind the whole cut: with the trailing edge down its fore part comes out from under the boom
	sill = s0 - (r - 0.001) * np.cos(np.linspace(0, math.pi, 25))
	floor = lambda s: base(s) - F["recess"]["depth"]
	loft(part, f"blade_{sign}.back", placed([[(s, h0 + math.sqrt(max((r + 0.004) ** 2 - (s - s0) ** 2, 0)), z - deep - behind) for s in sill], [(s, floor(s), z - deep - behind) for s in sill]], sign), "bay", facing=outward)
	loft(part, f"blade_{sign}.sill", placed([[(s, base(s) + 0.001, z - deep - behind) for s in sill], [(s, base(s) + 0.001, float(out(s))) for s in sill]], sign), "bay", facing=np.array([0.0, 0.0, 1.0]))      # the blade's underside, closed where its face is cut away

