# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands on the skin or opens in it besides the gear and the bays: the flap actuators' bulges, the refuelling receptacle,
# the gun's door, the inlets' flaps and louvres, the air data probes and the lamps. Places read off photos laid on the skin
# (references/research/marks-upper.md); depths and angles no photo gives are guessed. exterior.py's frame, inches.
import numpy as np

import canopy
import exterior as X
import gear as G
import limbs as L
import mesh
import rig

SIDES = X.SIDES
RECEPTACLE = ((373.5, 0.0), (379.0, 8.2), (397.5, 8.2), (403.0, 0.0))
PROBE = np.array([70.6, 23.1, -3.2])                  # the air data probe's tip (facts.json layout.solved)
SEAT = np.array([389.0, 0.0, 0.0])                    # the receptacle's mouth, its height under the skin worked out below
GUN = ((329.5, 60.0), (332.0, 64.0), (329.5, 67.5), (331.5, 70.6), (361.0, 70.6), (363.5, 66.5), (361.0, 62.5), (362.5, 60.0))
BARRELS = {"butt": 65.0, "mouth": 361.0, "circle": 1.55, "radius": 0.62, "bore": 0.39, "clear": 0.1}      # the M61A2's six; clear: what is left between a shot and the front of the door's opening
FLAP = ((240.8, 73.0), (254.4, 55.4), (257.2, 57.4), (246.6, 71.2))
OPEN = {"receptacle": np.radians(112), "gun": np.radians(90), "flap": np.radians(24), "louvre": np.radians(22)}
ZIGZAG = tuple((d, v) for d, v in ((0.0, 14.7), (3.2, 20.0), (-1.6, 25.0), (3.2, 30.0), (-1.6, 35.0), (3.2, 40.0), (0.0, 42.3)))
LOUVRES = (377.6, 387.4, 396.6, 405.6)


def bulges(m):
	# Under each wing, over what works the aileron and the flaperon: a long low swelling, its aft part riding the surface
	for side, word in SIDES:
		# lean: how much further aft the moving part starts for each inch down from the pin, so that it clears the wing at full travel
		for name, y, first, last, half, high, hinge, short, lean in (("aileron", 193.0, 512.0, 586.0, 9.0, 2.7, X.AILERON, 1.0, 0.47), ("flaperon", 95.0, 539.0, 598.0, 8.4, 3.0, X.FLAPERON, 1.5, 0.7)):
			turn = hinge(y)
			pin = X.WING.middle(y, turn)[2]
			for node, a, b, share in ((f"wing_outer_{word}" if y > X.BREAK else f"wing_{word}", first, turn - short, 1.0), (f"{name}_{word}", turn, last, 0.95)):
				rows = []
				for s in X.steps(a, b, 2.5):
					t = (s - first) / (last - first)
					swell = np.sin(np.pi * t ** 0.88) ** 1.15
					wide = half * share * max(swell, 0.02) ** 0.55
					u = np.linspace(-1, 1, 19)
					out = y + u * wide
					skin = np.array([X.WING.at(v, min(s, float(X.WING.back(v)) - 0.4), -1)[2] for v in out])
					down = skin + 0.12 - high * share * swell * (1 - u * u) ** 1.3
					rows.append(np.column_stack([s if share == 1 else s + (pin - down) * lean * (b - s) / (b - a), out, down] if share < 1 else [np.full(19, s), out, down]))
				rows = np.array(rows) * [1, side, 1]
				m.loft(node, f"bulge.{name}.{'fore' if share == 1 else 'aft'}.{word}", rows, "paint", inside=((a + b) / 2, side * y, 40.0))
				end, way = (rows[-1], -20) if share == 1 else (rows[0], 20)          # both ends close where the two parts meet
				up = end + [0, 0, 2.4]
				if share == 1:                                                          # no higher than the wing's skin, where the moving part's nose turns
					up[:, 2] = skin + 0.12
				lid = np.vstack([end, up[::-1]])
				m.cap(node, f"bulge.{name}.end.{word}", lid, "gap", lid.mean(0) + [way, 0, 0])


def receptacle(m, r):
	# The boom's receptacle on the spine: two doors that open like wings, their insides striped, over a slipway down to its mouth
	outline = canopy.whole(RECEPTACLE)
	skin = lambda f, n, c: f == "paint" and n[2] > 0.3
	plan = lambda p: np.where((p[:, 2] > 20)[:, None], p[:, :2], np.nan)
	top = lambda s, y: X.height("top", s, np.abs(y))
	for side, word in SIDES:
		node = f"receptacle_door_{word}"
		half = np.array(RECEPTACLE) * [1, side]
		door = L.carved(m.part("airframe"), half, plan, skin)
		mesh.plate(door, f"receptacle.door.{word}", 0.45, "bay", "paint")
		mesh.merge(m.part(node), door)
		pin = np.array([388.0, side * 8.25, float(top(388.0, 8.25))])                  # hinged on the skin
		m.joint(node, pin, None, "rotate", (-side, 0, 0), "receptacle", rig.eased(OPEN["receptacle"]))
		# inside it: a rim, and the curved plate that leads the boom down between the doors
		at = lambda s, y, d: np.array([s, side * y, float(top(s, y)) - d])
		m.box(node, f"receptacle.rib.{word}", at(388.5, 6.2, 0.9), (8.6, 0.3, 0.55), "bay", bevel=0.1)
		guide = np.array([[at(s, y, d) for s in (381.0, 386.0, 391.0, 396.0)] for y, d in ((1.0, 0.7), (1.4, 1.9), (2.8, 2.9), (4.6, 3.1), (5.8, 2.5))])
		thick = np.concatenate([guide, (guide + [0, 0, 0.35])[::-1]])
		m.loft(node, f"receptacle.guide.{word}", np.vstack([thick, thick[:1]]), lambda i, j: "stripe" if i < 4 else "bay", facing=(0, 0, -1), smooth=False)
		for k, s in enumerate((381.0, 396.0)):
			web = np.array([at(s, y, d) for y, d in ((1.0, 0.5), (1.0, 0.8), (1.4, 1.9), (2.8, 2.9), (4.6, 3.1), (5.8, 2.5), (5.8, 0.5))])
			L.web(m, node, f"receptacle.web.{word}.{k}", web, (1, 0, 0), 0.3, "bay")
	line = L.dense(canopy.offset(outline, -0.06), 2.0)                             # just outside the doors, and up to the skin
	foot = np.column_stack([line, top(line[:, 0], line[:, 1]) - 0.04])
	deep = lambda s: np.interp(s, [373, 377, 390, 396, 403], [2.0, 4.0, 11.0, 11.0, 8.0])
	floor = np.column_stack([np.interp(line[:, 0], [373.5, 403], [375, 401]), line[:, 1] * 0.9, top(line[:, 0], 0 * line[:, 1]) - deep(line[:, 0])])
	sill = foot - [0, 0, 0.6]                                                       # square down past the doors' thickness before it draws in
	m.loft("airframe", "receptacle.well", np.array([foot, sill, sill * 0.4 + floor * 0.6, floor]), "bay", closed=True, inward=True, smooth=False)
	m.cap("airframe", "receptacle.floor", floor, "metal", floor.mean(0) - [0, 0, 60])
	mouth = np.array([388.4, 0, float(top(388.0, 0.0)) - 7.4])
	way = L.unit(np.array([0.87, 0, -0.5]))                    # down and aft, as the boom comes
	m.tube("airframe", "receptacle.mouth", [mouth - way * 0.1, mouth, mouth + way * 6.0], [2.9, 3.3, 3.3], "steel", columns=24)
	m.tube("airframe", "receptacle.throat", [mouth - way * 0.6, mouth - way * 0.12], 2.5, "dark", columns=24)
	m.points["receptacle"] = {"seat": mouth, "direction": way, "slipway": np.array([376.0, 0, float(top(376.0, 0.0)) - 3.0]), "node": "airframe"}


def recess(m, r, name, outline, side, deep, finish="dark", across=None):
	# What shows under a small door: a shallow box. deep: how far down, or by station and place across. across: its front and back edges, point for point, where the skin curves between its
	# sides: one flat floor would cut down through what lies under it
	line = canopy.offset(L.dense(np.asarray(outline, float), 3.0), -0.06)          # just outside the door's edge and up to the skin, or an open door shows past it
	at = lambda d: r.at(line[:, 0], side * line[:, 1], d)
	down = deep if callable(deep) else lambda s, v: deep
	m.loft("airframe", f"{name}.wall", np.array([at(0.04), at(down(line[:, 0], line[:, 1]))]), finish, closed=True, inward=True, smooth=False)
	if across is None:
		m.cap("airframe", f"{name}.back", at(deep), finish, at(deep + 30).mean(0))
	else:
		v = np.unique(np.concatenate([np.linspace(across[0][0][1] - 0.06, across[0][-1][1] + 0.06, 21), [q for e in across for _, q in e]]))
		ends = [np.interp(v, [q for _, q in e], [s for s, _ in e]) for e in across]
		m.loft("airframe", f"{name}.back", np.array([r.at(s, side * v, down(s, v)) for s in np.linspace(ends[0] - 0.06, ends[1] + 0.06, 4)]), finish, facing=(0, 0, 1), smooth=False)


def panel(m, r, node, name, outline, side, depth=0.35, inside="bay"):
	skin = lambda f, n, c: f == "paint" and n[2] > -0.1
	reach = np.asarray(outline, float)[:, 0]
	cut = L.carved(m.part("airframe"), np.asarray(outline, float) * [1, side], lambda p: r.flat(p, reach.min() - 8, reach.max() + 8), skin)
	if not cut.faces:
		raise ValueError(f"{name}: nothing cut")
	mesh.plate(cut, name, depth, inside, "gap")
	mesh.merge(m.part(node), cut)


def barrels(m, r):
	# The gun fires straight ahead from the barrel nearest the skin, low over the front of its door's opening, which the photos fix:
	# only from the trough's aft end does the skin, falling away forward, leave it room
	g, way, turn = BARRELS, np.array([1.0, 0, 0]), np.linspace(0, 2 * np.pi, 16, endpoint=False)
	v = np.linspace(52.0, 78.0, 131)

	def skin(station, butt):
		p = r.at(station, v, 0.0)
		return float(np.interp(butt, p[:, 1], p[:, 2]))

	edge = L.dense(np.array(GUN[:4], float), 0.25)
	edge = r.at(edge[:, 0], edge[:, 1], 0.0)[:, :2]                      # the opening's front edge: station, buttline
	over = np.linspace(-1, 1, 9) * g["bore"]
	high = max(skin(float(np.interp(g["butt"] + o, edge[:, 1], edge[:, 0])), g["butt"] + o) + np.sqrt(g["bore"] ** 2 - o ** 2) for o in over) + g["clear"]
	mouth = np.array([g["mouth"], g["butt"], high])
	out = np.array([0, skin(g["mouth"], g["butt"] - 0.5) - skin(g["mouth"], g["butt"] + 0.5), 1.0])
	out /= np.linalg.norm(out)                                           # square to the skin there
	side, middle = np.cross(way, out), mouth - out * g["circle"]
	ring = lambda at, radius: at + radius * (np.cos(turn)[:, None] * out + np.sin(turn)[:, None] * side)
	for k in range(6):
		w = k * np.pi / 3
		at = middle + g["circle"] * (out * np.cos(w) + side * np.sin(w))
		m.loft("airframe", "gun.barrel", np.array([ring(at + way * 11, g["radius"]), ring(at, g["radius"])]), "steel", closed=True, copy=k)
		m.loft("airframe", "gun.mouth", np.array([ring(at, g["radius"]), ring(at, g["bore"])]), "steel", closed=True, inside=at + way * 9, smooth=False, copy=k)
		m.loft("airframe", "gun.bore", np.array([ring(at, g["bore"]), ring(at + way * 4, g["bore"])]), "dark", closed=True, inward=True, copy=k)
		m.cap("airframe", "gun.bore.end", ring(at + way * 4, g["bore"]), "dark", at + way * 9, copy=k)
	m.tube("airframe", "gun.clamp", [middle + way * 1.0, middle + way * 1.8], g["circle"] + g["radius"] + 0.18, "steel", columns=24)
	m.points["gun"] = {"muzzle": mouth, "direction": -way, "bore": g["bore"]}


def hatches(m, r):
	# The gun's door, on the starboard side: hinged along its inner edge, over the trough the barrels fire along
	panel(m, r, "gun_door", "gun.door", GUN, 1)
	a, b = r.at([330.0, 362.0], [60.0, 60.0], 0.0)
	m.joint("gun_door", a, None, "rotate", b - a, "gun", rig.eased(OPEN["gun"]))
	floor = lambda s, v: np.interp(s, [329.5, 361.0], [2.2, 5.5]) * np.interp(v, [66.5, 70.6], [1, 0.78])     # under the barrels aft, over the wing's root outboard
	recess(m, r, "gun.trough", GUN, 1, floor, "bay", across=(GUN[:4], GUN[:3:-1]))
	barrels(m, r)
	for side, word in SIDES:
		# the flap on top of each inlet, hinged along its forward edge
		node = f"intake_bleed_{word}"
		panel(m, r, node, f"bleed.{word}", FLAP, side)
		a, b = r.at([FLAP[0][0], FLAP[1][0]], [side * FLAP[0][1], side * FLAP[1][1]], 0.0)
		m.joint(node, a, None, "rotate", (b - a) * side, "intake.bleed", rig.eased(OPEN["flap"]))
		recess(m, r, f"bleed.{word}", FLAP, side, 2.6)                # short of the duct's roof, 3.0 under the skin at the least
		# and the louvres further aft, three rows of saw-edged strips, each hinged along its forward edge
		for k in range(3):
			node = f"intake_bypass_{word}_{k + 1}"
			front, back = ([(LOUVRES[k + e] + d, v) for d, v in ZIGZAG] for e in (0, 1))
			outline = [*front, *back[::-1]]
			panel(m, r, node, f"bypass.{word}.{k + 1}", outline, side)
			a, b = r.at([LOUVRES[k], LOUVRES[k]], [side * 14.7, side * 42.3], 0.0)
			m.joint(node, a, None, "rotate", (a - b) * side, "intake.bypass", rig.eased(OPEN["louvre"]))
		front, back = ([(LOUVRES[k] + d, v) for d, v in ZIGZAG] for k in (0, 3))
		recess(m, r, f"bypass.{word}", front + back[::-1], side, 3.0, across=(front, back))


def probes(m):
	# An air data probe on each side of the nose's underside: a swept strut and its tube, pointing forward
	for side, word in SIDES:
		place = G.laid("front", 81.0, 27.0) * [1, side, 1]
		a, b = (G.laid("front", 81.0, v) * [1, side, 1] for v in (26.0, 28.0))
		out = L.unit(np.cross([1.0, 0, 0], b - a))
		out = out if out[2] < 0 else -out
		elbow = PROBE * [1, side, 1] + [7.9, 0, 0]
		rows = []
		for t, chord, thick in ((-0.1, 5.2, 0.62), (0.0, 5.0, 0.55), (0.5, 3.6, 0.42), (1.0, 2.6, 0.4)):
			middle = place + (elbow - place) * t
			across = np.cross(out, [1.0, 0, 0])
			k = np.linspace(0, 2 * np.pi, 16, endpoint=False)
			rows.append(middle + np.cos(k)[:, None] * [chord / 2, 0, 0] + np.sin(k)[:, None] * across * thick)
		m.solid("airframe", f"probe.strut.{word}", np.array(rows), "steel")
		m.tube("airframe", f"probe.{word}", [elbow + [1.4, 0, 0], elbow + [0.6, 0, 0], elbow - [3.0, 0, 0], elbow - [7.4, 0, 0], elbow - [8.0, 0, 0]], [0.1, 0.46, 0.44, 0.3, 0.22], "steel", columns=12)


def lamps(m, r):
	# Red to port and green to starboard near each wing tip, above and below, under clear lenses let into the skin; the strips
	# that glow at night on the fins and the forward body; a white lamp aft and the two that flash, whose places are guessed
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		colour = "green" if side > 0 else "red"
		home = f"wing_outer_{word}"
		for face, tag in ((-1, "low"), (1, "high")):
			at = X.WING.at(250.0, 527.0, face)
			k = np.linspace(0, 2 * np.pi, 20, endpoint=False)
			ring = lambda q, d: np.array([[527.0 + 3.2 * q * np.cos(a), 250.0 + 2.4 * q * np.sin(a), at[2] + face * d] for a in k]) * mirror
			m.loft(home, f"lamp.tip.{tag}.{word}", np.array([ring(1.05, -0.4), ring(1.0, 0.1), ring(0.75, 0.42), ring(0.4, 0.58)]), colour, closed=True)
			m.cap(home, f"lamp.tip.{tag}.top.{word}", ring(0.4, 0.58), colour, (at - [0, 0, face * 5]) * mirror, smooth=True)
		low, high = np.array([559.8, 92.0]), np.array([572.2, 120.0])
		t = np.linspace(0, 1, 6)
		rows = [np.array([X.FIN.at(low[1] + (high[1] - low[1]) * q, low[0] + (high[0] - low[0]) * q + d, 1) for q in t]) for d in (0.0, 2.2)]
		for q in rows:
			q[:, 1] += 0.09
		m.loft("airframe", f"strip.fin.{word}", np.array(rows) * mirror, "strip", facing=(0, side, 0.4), smooth=False)
		rows = np.array([[G.laid("front", s, v) + [0, 0.05, -0.06] for s in np.linspace(136.0, 150.0, 7)] for v in (43.2, 44.8)]) * mirror
		m.loft("airframe", f"strip.nose.{word}", rows, "strip", facing=(0, side, -0.5), smooth=False)
	for name, at, way, finish in (("tail", (690.6, 0.0, 8.1), (1, 0, 0), "lamp"), ("flash.high", (438.0, 0.0, None), (0, 0, 1), "red"), ("flash.low", (506.0, 0.0, None), (0, 0, -1), "red")):
		at = [float(X.height("top" if way[2] > 0 else "cowl", at[0], 0.0)) if v is None else v for v in at]
		at, way = np.array(at), np.array(way, float)
		m.tube("airframe", f"lamp.{name}", [at - way * 0.6, at + way * 0.2, at + way * 0.7, at + way * 0.95], [1.5, 1.45, 1.0, 0.45] if name != "tail" else [0.7, 0.7, 0.5, 0.2], finish, columns=16)


def fit(m):
	r = canopy.Round(222.0, 440.0)
	receptacle(m, r)
	hatches(m, r)
	probes(m)
	bulges(m)
	lamps(m, r)
