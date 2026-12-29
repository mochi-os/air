# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Fujian's weapons: the Zhuhai's decoy launcher (../type055/arms.py), read from there; her close-in gun, the Zhuhai's barrels, drum and chute in a housing
# of this ship's own (facts.json's layout.cannon); and her own missile launcher, the one of eighteen tubes (layout.launcher). All stand on this ship's sponsons by
# layout.mounts. mounts() gives each with its pivot, trunnion and muzzles for the points file.
import contextlib
import importlib.util
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "type055"
KINDS = {"decoy": "decoy_forward_starboard"}
HOUSING = 33.5   # where the well's back wall stands along the Zhuhai (housing() in her arms.py)
MODULES = ("shape", "ship", "fittings", "arms", "parts")
_made = {}
_modules = {}
_tools = []


@contextlib.contextmanager
def _theirs():
	# the Zhuhai's modules under their own names while her code runs, which imports some as it goes, and this ship's back in their places after
	mine = {name: sys.modules.pop(name) for name in MODULES if name in sys.modules}
	sys.modules.update(_modules)
	sys.path.insert(0, str(SHARED))
	try:
		yield
	finally:
		sys.path.remove(str(SHARED))
		_modules.update({name: sys.modules.pop(name) for name in MODULES if name in sys.modules})
		sys.modules.update(mine)


def _shared():
	if not _made:
		with _theirs():
			spec = importlib.util.spec_from_file_location("type055_arms", SHARED / "arms.py")
			module = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(module)
			_made.update({m["name"]: m for m in module.mounts()})
			_tools.append(module)
	return _made


def _launcher(g):
	# Muzzles toward +x, x and z from the axis it trains about, y from the floor
	_shared()
	t = _tools[0]
	arms, (rear, front, low, high, half), (tx, ty) = g["arms"], g["box"], g["trunnion"]
	fixed = t.lathe((0, 0, 0), t.UP, [(y, r) for y, r in g["disc"]], 40)
	# the arms: an outer face, bevelled toward the muzzles, the bevel widening to the foot
	ring = lambda k: [(k[0], k[3], k[5]), (k[0], k[3], k[6] - 0.05), (k[0] + 0.05, k[3], k[6]), (k[1], k[3], k[6]), (k[2], k[3], k[4]), (k[2], k[3], k[5])]
	arm = t.loft([ring(k) for k in arms])
	outer = t.Face((0, arms[1][3], arms[1][6]), (0, arms[1][6] - arms[2][6], arms[2][3] - arms[1][3]))
	for y0, y1 in g["doors"]:
		(u0, v0), (u1, v1) = (outer.flat((x, y, arms[1][6])) for x, y in ((arms[2][0] + 0.12, y0), (arms[2][1] - 0.05, y1)))
		arm += outer.slab(t.rectangle(u0, v0, u1, v1, 0.03, 2), 0.018)
		arm += t.sweep([outer.at(u0, v1 + 0.02, -0.01), outer.at(u0, v1 + 0.02, 0.06), outer.at(u1, v1 + 0.02, 0.06), outer.at(u1, v1 + 0.02, -0.01)], 0.014, 6)
	for x in (arms[2][0] + 0.16, arms[2][1] - 0.02):
		arm += t.sweep([(x - 0.07, arms[2][3] - 0.01, arms[2][5] + 0.06), (x - 0.03, arms[2][3] + 0.12, arms[2][5] + 0.06), (x + 0.03, arms[2][3] + 0.12, arms[2][5] + 0.06), (x + 0.07, arms[2][3] - 0.01, arms[2][5] + 0.06)], 0.014, 6)
	arm += t.tube((tx, ty, arms[2][5] - 0.12), (tx, ty, arms[2][5] + 0.05), 0.2, segments=24)
	train = arm.both()
	x0, x1, y0, y1 = g["beam"]
	train += t.between((x0, y0, -arms[0][5] - 0.02), (x1, y1, arms[0][5] + 0.02)) + t.lathe((0, 0, 0), t.UP, [(g["disc"][-1][0] - 0.02, 0.78), (y0 + 0.02, 0.78)], 32, "dark")
	# the box of tubes, a raised band round each end, the tubes in their rows, each open behind its cover: the band at their mouths goes over the box and
	# down its sides, clear of them
	laid = t.between((rear, low, -half), (front, high, half))
	closed = [i for i, f in enumerate(laid.faces) if all(laid.points[k][0] > front - 1e-6 for k in f)]
	if len(closed) != 1:
		raise ValueError(f"{len(closed)} faces close the launcher's box ahead, not 1")
	for values in (laid.faces, laid.paints, laid.smooth):
		del values[closed[0]]
	laid += t.between((rear + 0.004, low + 0.02, -half - 0.018), (rear + 0.36, high + 0.018, half + 0.018))
	arch = [(low + 0.02, half + 0.018), (high + 0.018, half + 0.018), (high + 0.018, -half - 0.018), (low + 0.02, -half - 0.018), (low + 0.02, 0.01 - half), (high - 0.01, 0.01 - half), (high - 0.01, half - 0.01), (low + 0.02, half - 0.01)]
	laid += t.loft([[(x, y, z) for y, z in arch] for x in (front - 0.36, front - 0.004)])
	ahead = t.Face((front, 0, 0), (1, 0, 0))
	across, down = g["pitch"]
	muzzles, mouths, covers = [], [], t.Mesh()
	for r, count in enumerate(g["rows"]):
		for k in range(count):
			y, z = g["top"] - down * r, (k - (count - 1) / 2) * across
			u, v = ahead.flat((front, y, z))
			mouth = t.ellipse(g["tube"] - 0.002, g["tube"] - 0.002, 24, (u, v))
			laid += ahead.ring(t.ellipse(g["tube"] + 0.01, g["tube"] + 0.01, 24, (u, v)), mouth, 0.012, 0.0) + ahead.recess(mouth, g["bore"], "bore", "bore")
			covers += t.lathe((front, y, z), (1, 0, 0), [(0.0, g["tube"]), (0.03, g["tube"]), (0.055, g["tube"] * 0.7), (0.065, 0.0)], 24, "white")
			mouths.append(mouth)
			muzzles.append((front + 0.065, y, z))
	corners = [ahead.flat((front, y, z)) for y, z in ((low, -half), (low, half), (high, half), (high, -half))]
	laid += ahead.sheet(corners, mouths)
	for s in (1, -1):
		side = t.Face((0, 0, s * half), (0, 0, s))
		for x in (front - 0.13, rear + 0.13):
			for y in (high - 0.32, high - 0.86):
				u, v = side.flat((x, y, s * half))
				laid += side.slab(t.rectangle(u - 0.09, v - 0.025, u + 0.09, v + 0.025), 0.045) + side.slab(t.rectangle(u - 0.02, v - 0.07, u + 0.02, v + 0.07), 0.035, 0.0, "dark")
		for y in (low + 0.42, low - 0.02):
			laid += t.sweep([(tx - 0.62, y, s * (half - 0.01)), (tx - 0.66, y + 0.02, s * (half + 0.03)), (tx - 0.8, y + 0.1, s * (half + 0.03)), (tx - 0.84, y + 0.12, s * (half - 0.01))], 0.02, 6, "white")
	# what hangs under it: the belly behind the muzzles and the machinery between the arms
	x0, x1, drop, wide = g["belly"]
	laid += t.loft([[(x, y, z) for y, z in ((low + 0.02, -w), (low + 0.02, w), (low - d, w - 0.12), (low - d, 0.12 - w))] for x, d, w in ((x0, drop, wide), (x1 - 0.25, drop, wide), (x1, 0.03, wide))])
	laid += t.between((tx - 0.3, low - 0.3, -0.46), (x0 - 0.02, low + 0.02, 0.46), "dark")
	return {"name": "launcher", "weapon": "hq10", "train": train, "elevation": laid, "covers": covers, "fixed": fixed, "pivot": (0, g["disc"][-1][0], 0), "trunnion": (tx, ty, 0), "axis": (0, 0, 1),
		"heading": 0, "muzzles": muzzles, "travel": g["travel"]}


def _cannon(g):
	# The close-in gun: the Zhuhai's barrels, drum, chute and frame, stood by the trunnion the two share, in this ship's own housing: hoods over the
	# drum's ends, a cabinet behind that carries the sight and an eight-sided flat aerial in its fork. x from the axis it trains about, y from the floor
	_shared()
	t = _tools[0]
	theirs = t.L["cannon"]
	(tx, ty), (hx, hy) = theirs["trunnion"], g["trunnion"]
	ox, oy = tx - hx, ty - hy
	at = lambda x, y, z: (ox + x, oy + y, z)
	foot, (zi, zo), roof, sole = g["foot"], g["hood"]["z"], g["hood"]["roof"], g["hood"]["sole"]
	x0, x1, top = g["cabinet"]
	frame = {**theirs, "axis": [ox, 0], "cone": [[oy + y, r] for y, r in (g["cone"][0], g["cone"][-1])], "body": {**theirs["body"], "foot": oy + foot, "z": [zi, zo], "aft": [ox + x0, ox + x0], "fore": [ox + roof[-1][0], oy + roof[-1][1], ox + sole]},
		"housing": {"aft": ox + x0 + 0.05, "top": oy + top - 0.17, "tiers": [oy + 1.05, oy + 0.76]}}
	drop = oy + foot - theirs["body"]["foot"]
	c = theirs["chute"]
	frame["chute"] = {"mouth": [*c["mouth"][:2], c["mouth"][2] + drop], "tray": [c["tray"][0], c["tray"][1] + drop, *c["tray"][2:]], "cabinet": [*c["cabinet"][:2], c["cabinet"][2] + drop]}
	train = t.housing(frame)
	# the well's back wall, which stands on the Zhuhai where this ship's grip comes down as the barrels go up: moved back into the cabinet, whose front is the wall here
	wall = [k for k, p in enumerate(train.points) if min(abs(p[0] - HOUSING), abs(p[0] - HOUSING + 0.01)) < 1e-6]   # the last is the foot of the well, a centimetre into it
	if len(wall) != 12:
		raise ValueError(f"the Zhuhai's housing has {len(wall)} corners at the well's back wall, not 12")
	for k in wall:
		train.points[k] = train.points[k] - (0.1, 0, 0)
	half = t.Mesh()
	# a hood over each end of the drum: rounded to a sharp brow, its face leaning out to the foot
	line = [tuple(p) for p in roof]
	crown = [at(x, y, z) for x, y in line for z in (zi, zo)]
	n = len(line)
	half.add(crown, [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(n - 1)], "grey", True)
	inner = x1 - 0.06   # the cabinet's front between the hoods, clear of the grip on the lid over the drum as it goes back and down
	outline = [(inner, foot), (sole, foot)] + line[::-1] + [(x1, top), (inner, top)]
	m = len(outline)
	ring = [at(x, y, z) for z in (zi, zo) for x, y in outline]
	flat = [(0, 1, m + 1, m), (1, 2, m + 2, m + 1), (n + 1, n + 2, m + n + 2, m + n + 1), (n + 2, n + 3, m + n + 3, m + n + 2), (n + 3, 0, m, m + n + 3)]
	half.add(ring, [tuple(range(m))[::-1], tuple(range(m, 2 * m))] + flat)
	if half.volume() < 0:
		half = t.outward(half)
	out = t.Face((0, 0, zo), (0, 0, 1))
	side = lambda x, y: out.flat(at(x, y, zo))
	half += out.slab(t.rounded([side(x, y) for x, y in ((x0 + 0.05, foot + 0.07), (x1 - 0.03, foot + 0.07), (x1 - 0.03, top - 0.07), (x0 + 0.05, top - 0.07))], 0.03, 3), 0.014)
	for y in (foot + 0.3, top - 0.3):
		half += out.slab(t.rectangle(*side(x0 + 0.02, y - 0.05), *side(x0 + 0.08, y + 0.05)), 0.03)
	half += out.slab(t.rounded([side(x, y) for x, y in ((x0 + 0.62, 0.95), (x0 + 0.7, 0.95), (x0 + 0.7, 1.06), (x0 + 0.62, 1.06))], 0.01, 2), 0.03, 0.0, "shade")
	# the round cover on its side, over the trunnion, and the plate across its lower half with four catches
	d = theirs["dome"]
	half += t.lathe((tx, ty, zo), (0, 0, 1), [(-0.02, d["flange"]), (0.01, d["flange"]), (0.014, d["flange"] - 0.01)], 72)
	half += t.lathe((tx, ty, 0), (0, 0, 1), [(zo + 0.012, d["radius"] + 0.004)] + [tuple(p) for p in d["profile"]] + [(d["face"], 0)], 72)
	half += t.bolts(t.Face((0, 0, zo + 0.014), (0, 0, 1)), t.around((tx, ty), *d["bolts"]))
	face = t.Face((0, 0, d["face"]), (0, 0, 1))
	plate = [face.flat(at(x, y, 0)) for x, y in g["plate"]]
	half += face.slab(t.rounded(plate, 0.03, 3), 0.045)
	(ua, va), (ub, vb) = plate[0], plate[1]
	for k in (0.1, 0.36, 0.64, 0.9):
		u, v = ua + (ub - ua) * k, va + (vb - va) * k - 0.05
		half += face.slab(t.rectangle(u - 0.022, v - 0.03, u + 0.022, v + 0.03), 0.06, 0.0, "dark")
	# the ring at its inner side that the drum turns in
	zr, rr = theirs["rings"]
	half += t.lathe((tx, ty, 0), (0, 0, 1), [(zr, rr - 0.03), (zr, rr + 0.02), (zi + 0.01, rr + 0.02)], 72)
	train += half.both()
	# a door in each hood's face: hinged outboard, the same upper corner cut off both, a catch across it
	low, high = t.np.array([sole, foot, 0.0]), t.np.array([*roof[-1], 0.0])
	fore = t.Face(at(*low), t.np.cross((0, 0, -1.0), high - low), high - low)
	lean = lambda y, z: t.np.array(fore.flat(at(sole + (roof[-1][0] - sole) * (y - foot) / (roof[-1][1] - foot), y, z)))
	for s, door in ((1, g["doors"][0]), (-1, g["doors"][1])):
		q = [lean(y, z) for z, y in door]
		q = q if t.S_area(q) > 0 else q[::-1]
		train += fore.slab(t.rounded(q, 0.02, 3), 0.016)
		for y in (foot + 0.24, foot + 0.72):
			a, b = lean(y - 0.05, s * (zo - 0.07)), lean(y + 0.05, s * (zo - 0.03))
			train += fore.slab(t.rectangle(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])), 0.032)
		c = lean(g["catch"][1], s * g["catch"][0])
		train += fore.slab(t.rectangle(c[0] - 0.1, c[1] - 0.026, c[0] + 0.1, c[1] + 0.026), 0.02, 0.0, "dark") + fore.slab(t.rectangle(c[0] - 0.05, c[1] - 0.01, c[0] + 0.07, c[1] + 0.01), 0.034, 0.0)
	# the cabinet behind, the bar that joins the hoods over the drum, two doors and a vent in its back
	train += t.between(at(x0, foot, -zo), at(inner, top, zo)) + t.between(at(roof[0][0] - 0.05, roof[0][1] - 0.045, -zi - 0.01), at(roof[0][0] + 0.02, roof[0][1] - 0.004, zi + 0.01))
	back = t.Face(at(x0, 0, 0), (-1, 0, 0))
	for s in (1, -1):
		a, b = back.flat(at(x0, foot + 0.09, s * 0.5)), back.flat(at(x0, top - 0.09, s * 1.27))
		train += back.slab(t.rectangle(min(a[0], b[0]), a[1], max(a[0], b[0]), b[1], 0.03, 3), 0.016)
		for y in (foot + 0.3, top - 0.3):
			u, v = back.flat(at(x0, y, s * 1.29))
			train += back.slab(t.rectangle(u - 0.03, v - 0.05, u + 0.03, v + 0.05), 0.03)
		u, v = back.flat(at(x0, (foot + top) / 2, s * 0.58))
		train += back.slab(t.rectangle(u - 0.02, v - 0.07, u + 0.02, v + 0.07), 0.035, 0.0, "shade")
	u, v = back.flat(at(x0, foot + 0.5, 0))
	train += back.slab(t.rectangle(u - 0.36, v - 0.3, u + 0.36, v + 0.3, 0.02, 2), 0.012)
	for k in range(6):
		train += back.slab(t.rectangle(u - 0.3, v - 0.22 + 0.08 * k, u + 0.3, v - 0.19 + 0.08 * k), 0.02, 0.0, "shade")
	# the sight: the Zhuhai's kind of shell with a ball turning in it, larger, on a neck; three dark lenses ahead
	sx, sy, sz, grow = g["sight"]["place"][0], g["sight"]["place"][1], g["sight"]["place"][2], g["sight"]["grow"]
	centre = t.np.array(at(sx, sy, sz))
	r, across, collar = theirs["sight"][3], theirs["shell"][0], g["sight"]["collar"] / grow
	shell, _ = t.eye((0, 0, 0), r, across, collar)
	shell.points = [t.np.asarray(p) * grow + centre for p in shell.points]
	q, cut = r * 1.01 * grow, (across * 0.62 + 0.002) * grow
	ball = t.lathe(centre, (0, 0, 1), [(-cut, 0)] + [(z, math.sqrt(q * q - z * z)) for z in t.np.linspace(-cut, cut, 15)] + [(cut, 0)], 56)
	for y, z, wide, tall in g["sight"]["lenses"]:
		for spare, paint, proud in ((0.008, "dark", 0.0015), (0.0, "glass", 0.003)):
			piece, sides, rings = t.Mesh(), 20, 3
			on = lambda v, w: centre + t.np.array([math.sqrt(q * q - v * v - w * w), v, w]) * (1 + proud / q)
			spots = [on(y, z)] + [on(y + (tall + spare) * j / rings * math.sin(a), z + (wide + spare) * j / rings * math.cos(a)) for j in range(1, rings + 1) for a in (2 * math.pi * i / sides for i in range(sides))]
			faces = [(0, 1 + i, 1 + (i + 1) % sides) for i in range(sides)] + [(1 + j * sides + i, 1 + (j + 1) * sides + i, 1 + (j + 1) * sides + (i + 1) % sides, 1 + j * sides + (i + 1) % sides) for j in range(rings - 1) for i in range(sides)]
			ball += piece.add(spots, [f[::-1] for f in faces], paint, True)
	r0, r1 = g["sight"]["neck"]
	base, neck = oy + top, oy + sy + g["sight"]["collar"] - 0.055 * grow
	train += shell + t.lathe((centre[0], 0, sz), t.UP, [(base - 0.004, r0 + 0.02), (base + 0.02, r0 + 0.02), (base + 0.02, r0 - 0.004), (base + 0.035, r0 - 0.01), (neck, r1)], 40)
	train += t.bolts(t.Face((centre[0], base + 0.02, sz), t.UP, (1, 0, 0)), t.around((0, 0), r0 + 0.008, 14), 0.01, 0.008)
	# the aerial's fork: a foot, a trough whose sides slope out, two arms with a round boss at the top of each
	a = g["aerial"]
	(fx0, fx1), (bx0, bx1), az, (ay, br) = a["fork"], a["foot"], a["middle"], a["hinge"]
	train += t.lathe((ox + (bx0 + bx1) / 2, 0, az), t.UP, [(base - 0.004, 0.36), (base + 0.03, 0.36), (base + 0.03, 0.31), (base + 0.08, 0.31), (base + 0.08, 0)], 40)
	(ob, ib), (ok, ik), (yb, yf), (yo, yi) = a["trough"], a["arms"], a["floor"], a["bends"]
	pieces = [[(-ob, top + 0.06), (ob, top + 0.06), (ob, yb), (-ob, yb)], [(-ob, yb), (ob, yb), (ib, yf), (-ib, yf)]]
	for s in (1, -1):
		pieces += [[(s * ob, yb), (s * ok, yo), (s * ik, yi), (s * ib, yf)], [(s * ok, yo), (s * ok, ay), (s * ik, ay), (s * ik, yi)]]
		train += t.lathe((ox + (fx0 + fx1) / 2, oy + ay, az), (0, 0, s), [(ik, 0), (ik, br), (ok + 0.02, br), (ok + 0.035, br - 0.015), (ok + 0.035, 0)], 28)
		cover = t.Face((ox + (fx0 + fx1) / 2, oy + (yo + ay) / 2, az + s * ok), (0, 0, s))
		train += cover.slab(t.rectangle(-0.08, -(ay - yo) / 2 + 0.05, 0.08, (ay - yo) / 2 - br - 0.02, 0.015, 2), 0.015)
	for piece, ends in zip(pieces, [(bx0, bx1)] * 2 + [(fx0, fx1)] * 4):
		train += t.outward(t.loft([[at(x, y, az + z) for z, y in piece] for x in ends]))
	train += t.between(at(bx1 - 0.01, yf - 0.24, az - 0.16), at(bx1 + 0.06, yf - 0.05, az + 0.16))
	# the aerial: a flat eight-sided box, a dark joint round its face, stepped in behind
	wide, tall, bevel, rise = a["face"]
	eight = lambda k: [(s * u * k, ay + a["lift"] + v * k) for s, u, v in ((1, wide - bevel, -tall), (1, wide, rise - tall), (1, wide, tall - rise), (1, wide - bevel, tall), (-1, wide - bevel, tall), (-1, wide, tall - rise), (-1, wide, rise - tall), (-1, wide - bevel, -tall))]
	aerial = t.Mesh()
	for (xa, ka), (xb, kb) in zip(a["body"], a["body"][1:]):
		if xa != xb:
			aerial += t.outward(t.loft([[at(x, y, az + z) for z, y in eight(k)] for x, k in ((xa, ka), (xb, kb))]))
	xf = a["body"][0][0]
	aerial += t.outward(t.loft([[at(x, y, az + z) for z, y in eight(k)] for x, k in ((xf - 0.01, 0.985), (xf + 0.004, 0.985))], "dark")) + t.outward(t.loft([[at(x, y, az + z) for z, y in eight(k)] for x, k in ((xf, 0.955), (xf + 0.02, 0.95))]))
	aerial += t.tube(at((fx0 + fx1) / 2, ay, az - ik - 0.004), at((fx0 + fx1) / 2, ay, az + ik + 0.004), br - 0.02, segments=24)
	rear = t.Face(at(a["body"][-1][0], ay + a["lift"], az), (-1, 0, 0))
	aerial += rear.slab(t.rectangle(-0.24, -0.34, 0.24, 0.34, 0.03, 3), 0.015)
	# what lifts: her barrels and drum, and the curved cover over the drum behind the plate, with its lip, a grip and two studs
	laid = t.barrels(theirs)
	(t0, t1), outer, thick, broad = g["cover"]["arc"], g["cover"]["radius"], g["cover"]["thick"], g["cover"]["half"]
	arc = lambda q: [(tx + q * math.cos(math.radians(v)), ty + q * math.sin(math.radians(v))) for v in t.np.linspace(t0, t1, 10)]
	over, under = arc(outer), arc(outer - thick)
	for k in range(9):
		laid += t.outward(t.loft([[(x, y, z) for x, y in (over[k], over[k + 1], under[k + 1], under[k])] for z in (-broad, broad)]))
	(lx0, lx1), (ly0, ly1) = g["cover"]["lip"]
	laid += t.outward(t.loft([[at(x, y, z) for x, y in ((lx0, ly0), (lx1, ly0), (lx1, ly1 - 0.03), (lx0, ly1))] for z in (-broad, broad)]))
	laid += t.sweep([at(0.24, hy + outer + h, z) for h, z in ((-0.01, -0.12), (0.04, -0.12), (0.04, 0.12), (-0.01, 0.12))], 0.01, 8)
	for z in (0.05, -0.24):
		laid += t.lathe(at(lx0 + 0.02, ly1 - 0.02, z), t.UP, [(0, 0.022), (0.05, 0.022), (0.05, 0)], 10, "black")
	fixed = t.lathe((ox, 0, 0), t.UP, [(oy + y, q) for y, q in g["cone"]] + [(oy + g["cone"][-1][0], 0.0)], 32, "coaming")
	return {"name": "cannon", "weapon": "gun_30", "train": train, "elevation": laid, "fixed": fixed, "pivot": at(0, foot, 0), "trunnion": (tx, ty, 0), "axis": (0, 0, 1), "heading": 0,
		"muzzles": [(theirs["barrels"][0], ty + theirs["bore"], 0)], "travel": theirs["travel"], "ranges": {"dish_elevation": a["travel"]}, "more": {"cannon_dish_elevation": (aerial, at((fx0 + fx1) / 2, ay, az)), "cannon_sight_elevation": (ball, tuple(centre))}}


def mounts(layout):
	# each mount at its place: `heading` is degrees from ahead toward port, as the train joint's positive
	out = []
	_shared()
	with _theirs():
		own = {"launcher": _launcher(layout["launcher"]), "cannon": _cannon(layout["cannon"])}
	for entry in layout["mounts"]:
		model = own.get(entry["kind"]) or _shared()[KINDS[entry["kind"]]]
		pivot, turn = [float(v) for v in model["pivot"]], math.radians(entry["heading"] - model["heading"])
		c, s = math.cos(turn), math.sin(turn)
		lowest = min(float(p[1]) for p in model["fixed"].points)
		x, y, z = entry["place"]

		def put(p, x=x, y=y, z=z, c=c, s=s, pivot=pivot, lowest=lowest):
			# turned about the upright through the pivot, positive toward port (z falls as x is turned to port)
			a, b = float(p[0]) - pivot[0], float(p[2]) - pivot[2]
			return (x + a * c + b * s, y + float(p[1]) - lowest, z - a * s + b * c)

		# the decoy launchers without the wide plinth they have on the Zhuhai's roof: here they stand on a round one of their own (layout's plinth_*)
		kept = {part: [i for i, paint in enumerate(model[part].paints) if (entry["kind"], part, paint) != ("decoy", "fixed", "coaming")] for part in ("fixed", "train", "elevation")}
		pieces = {part: ([put(p) for p in model[part].points], *([values[i] for i in rows] for values in (model[part].faces, model[part].paints, model[part].smooth))) for part, rows in kept.items()}
		hinges = {"train": put(pivot), "elevation": put(model["trunnion"])}
		for name, (mesh, hinge) in model.get("more", {}).items():
			pieces[name] = ([put(p) for p in mesh.points], mesh.faces, mesh.paints, mesh.smooth)
			hinges[name] = put(hinge)
		covers = model.get("covers")   # over its tubes' mouths: they ride what lifts, and the game takes off each as its missile leaves (web/src/game/covers.ts)
		if covers:
			pieces["covers"] = ([put(p) for p in covers.points], covers.faces, covers.paints, covers.smooth)
		out.append({"name": entry["name"], "kind": entry["kind"], "heading": entry["heading"], "pivot": put(pivot), "trunnion": put(model["trunnion"]),
			"muzzles": [put(q) for q in model["muzzles"]], "travel": {**model["travel"], **entry.get("travel", {})}, "ranges": model.get("ranges", {}), "parts": pieces, "hinges": hinges, "covers": f"{entry['name']}_covers" if covers else None, "weapon": model["weapon"], "tilt": model.get("tilt", 0),
			"axis": (model["axis"][0] * c + model["axis"][2] * s, model["axis"][1], model["axis"][2] * c - model["axis"][0] * s)})
	return out
