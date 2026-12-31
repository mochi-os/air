# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The weapon bays: the main pair under the belly, each side shut by two leaves that fold outward, and one in each flank shut
# by two doors; their launchers and what shows inside. exterior.py's frame, inches. Outlines and the open leaves are read
# from the photos (references/research/bays.md); the rooms behind and the fittings in them follow the load crews' close-ups,
# their depths guessed from the ducts' room above.
import numpy as np

import exterior as X
import gear as G
import limbs as L
import rig

SIDES = X.SIDES
SEAM = 12.9                                    # how far out the main bay's two leaves join
# corners by station and distance out
INNER = ((268.0, 0.0), (260.0, 10.0), (262.5, SEAM), (438.9, SEAM), (429.0, 0.0))
OUTER = ((262.5, SEAM), (259.5, 18.6), (262.8, 22.9), (259.3, 27.9), (268.5, 39.3), (264.5, 41.5), (266.0, 43.5), (426.0, 43.5), (429.0, 41.0), (427.0, 39.0), (441.0, 15.0), (438.9, SEAM))
HINGE = (40.5, 1.5)                            # the outer leaf's line: how far out, and how high over the skin
TURNED = 2.3                                   # how far each rim stays from the joint, where the leaves close on one another
OPEN = {"main": np.radians(115.8), "side": np.radians(90.0)}
ROOF = -10.0
ASIDE = 1.3                                    # how far the room's sides stand out past the leaves
SHELF = (41.0, -20.3, -17.3)                   # and how far in they stand over a shelf, from one height to the other, under the side bays' backs
ENDS = (262.0, 426.5)                          # the roof's: the front wall upright, the rear one leaning aft from there, clear of the outer rounds' fins
# corners by station and distance round the section
LOWER = ((279.0, 56.0), (274.5, 70.0), (407.5, 70.0), (410.0, 56.0))
UPPER = ((274.5, 70.0), (279.0, 83.5), (407.5, 83.5), (404.0, 77.0), (407.5, 70.0))
DEEP = 14.0
SHOE = 10.1                                    # how far in the side rail's guide holds a round's back
# the main launchers, port to starboard: how far out, their forward ends, and how far aft of those a round's first lug hangs, the middle
# rounds clear of the spoiler and staggered so that the fins pass one another; 40 in long, their undersides at w -15
RAILS = ((-30.0, 337.0, 10.9), (-19.6, 324.0, 12.8), (-8.5, 337.0, 10.9), (8.5, 337.0, 10.9), (19.6, 324.0, 12.8), (30.0, 337.0, 10.9))


def spread(count, seed):
	# Numbers in 0 to 1 that look scattered and never change
	return np.modf(np.sin(np.arange(1, count + 1) * 12.9898 + seed * 78.233) * 43758.5453)[0] % 1.0


# --- main bay -----------------------------------------------------------------------------------
def trimmed(outline, least, most):
	# A door's outline between two lines along the jet
	out = []
	for (s, y), (u, v) in zip(outline, (*outline[1:], outline[0])):
		for limit in sorted((least, most), key=lambda q: (q - y) * (v - y)):
			if (y - limit) * (v - limit) < 0:
				out.append((s + (u - s) * (limit - y) / (v - y), limit))
		if least <= v <= most:
			out.append((u, v))
	return [p for p, q in zip(out, (*out[1:], out[0])) if np.hypot(p[0] - q[0], p[1] - q[1]) > 1]     # a corner cut off within an inch leaves a rim no room


def leaves(m):
	for side, word in SIDES:
		outer, inner = f"bay_main_{word}_door_outer", f"bay_main_{word}_door_inner"
		under = lambda s, y: float(G.under(s, y))
		put = lambda outline: [(s, y, under(s, y)) for s, y in outline]
		G.door(m, outer, f"bay.outer.{word}", put(OUTER), "cowl", side, 9, high=1.5, ribbed=trimmed(OUTER, SEAM + TURNED, HINGE[0] - 1.5))
		G.door(m, inner, f"bay.inner.{word}", put(INNER), "cowl", side, 9, high=1.5, ribbed=trimmed(INNER, 0.0, SEAM - TURNED))
		line = np.array([(s, side * HINGE[0], under(290.0, HINGE[0]) + (under(410.0, HINGE[0]) - under(290.0, HINGE[0])) * (s - 290.0) / 120.0 + HINGE[1]) for s in (270.0, 424.0)])      # along the skin
		at = lambda s, y=0.0, z=0.0: line[0] + (line[1] - line[0]) * (s - 270.0) / 154.0 + [0, side * y, z]
		axis = L.unit(line[1] - line[0]) * side
		m.joint(outer, at(345.0), None, "rotate", axis, f"bay.main.{word}", rig.eased(OPEN["main"]), built=0.0)
		seam = lambda s: np.array([s, side * SEAM, 0.5 + under(264.0, SEAM) + (under(436.0, SEAM) - under(264.0, SEAM)) * (s - 264.0) / 172.0])
		m.joint(inner, seam(345.0), outer, "rotate", -side * L.unit(seam(430.0) - seam(270.0)), f"bay.main.{word}", rig.eased(OPEN["main"]), built=0.0)
		# the tube that turns the outer leaf, and its arms down to it
		m.tube("airframe", f"bay.tube.{word}", [at(273.0), at(418.0)], 0.6, "oleo", columns=16)
		for k, s in enumerate((276.0, 303.0, 330.0, 357.0, 384.0, 411.0)):
			m.tube("airframe", f"bay.bearing.{word}", [at(s + d) for d in (-2.0, -1.8, 1.8, 2.0)], [0.75, 0.85, 0.85, 0.75], "gear", columns=16, copy=k)
			L.bar(m, "airframe", f"bay.bracket.{word}", [at(s, -1.3, 0.1), at(s, -2.4, 5.6)], (1, 0, 0), [(1.4, 1.0), (1.2, 1.8)], "bay", bevel=0.2, copy=k)
			low = lambda y, s=s: under(s + 3.4, y) + 0.45
			web = [(s + 3.4, side * y, z) for y, z in ((HINGE[0] + 0.7, at(s)[2] - 0.7), (HINGE[0] + 0.7, at(s)[2] + 0.6), (HINGE[0] - 0.2, at(s)[2] + 1.1), (35.0, low(35.0) + 3.4), (28.0, low(28.0) + 2.0), (28.0, low(28.0)), (HINGE[0] - 1.0, low(HINGE[0] - 1.0)))]
			L.web(m, outer, f"bay.arm.{word}", web, (1, 0, 0), 0.7, "gear")
			for q, (node, d) in enumerate(((outer, 2.2), (inner, 0.0), (outer, -2.2))):          # the knuckles of the joint between the leaves
				m.tube(node, f"bay.knuckle.{word}.{q}", [seam(s + d - 1.0), seam(s + d + 1.0)], 0.42, "gear", columns=10, copy=k)
			L.bar(m, inner, f"bay.link.{word}", [(s, side * (SEAM - 3.2), under(s, SEAM - 3.2) + 1.2), (s, side * 3.0, under(s, 3.0) + 1.2)], (1, 0, 0), [(1.3, 1.3), (0.9, 0.9)], bevel=0.15, copy=k)


def room(m):
	# The room behind the leaves, one from side to side: its front wall upright, its rear one leaning aft
	front, back = [*INNER[:2], *OUTER[1:7]], [*OUTER[7:11], *INNER[4:]]
	half = np.array(front + back)
	whole = np.vstack([half, (half[1:-1] * [1, -1])[::-1]])
	line = L.dense(whole, 5.0)
	rim = L.outset(line, 0.35)
	foot = np.column_stack([rim, G.under(rim[:, 0], np.abs(rim[:, 1])) + 0.05])
	wide = np.abs(line[:, 1])                                               # over the hinges it steps out, for the strip of the leaf that swings up there
	out = (np.abs(rim[:, 1]) + ASIDE * np.clip((wide - 37.5) / 3.5, 0, 1)) * np.sign(rim[:, 1])
	fore, turn = line[:, 0] < 350, np.clip((wide - 36) / 2, 0, 1)
	along = rim[:, 0] + turn * np.where(fore, np.minimum(line[:, 0], 264.5) - 0.8 - rim[:, 0], np.where(line[:, 0] > 420, np.maximum(line[:, 0], 429.0) + 0.8 - rim[:, 0], 0))
	inside = np.maximum(foot[:, 2] + 0.05, G.under(along, np.abs(out)) + 0.3)           # past the hole's edge it stays over the skin, which turns up there
	step = np.column_stack([along, out, inside])
	high = np.column_stack([along, out, np.maximum(foot[:, 2] + 3.0, inside + 0.5)])
	narrow = np.clip(out, -SHELF[0], SHELF[0])
	rise = lambda z: (z - high[:, 2]) / (ROOF - high[:, 2])
	at = lambda z, y: np.column_stack([high[:, 0] + (np.clip(line[:, 0], *ENDS) - high[:, 0]) * rise(z), y, np.full(len(line), z)])
	top = at(ROOF, narrow)
	rim_ = np.column_stack([along, out, np.minimum(inside + 0.7 + 1.8 * np.clip(wide - 37.5, 0, 1), high[:, 2] - 0.05)])      # the outer paint to here, higher where it steps out: white would shine out of the shut leaves' seams
	middle = (foot.mean(0) + top.mean(0)) / 2
	m.loft("airframe", "bay.main.rim", np.array([foot, step, rim_]), "paint", closed=True, inside=middle, inward=True, smooth=False)
	m.loft("airframe", "bay.main.walls", np.array([rim_, high, at(SHELF[1], out), at(SHELF[2], narrow), top]), "bay", closed=True, inside=middle, inward=True, smooth=False)
	m.cap("airframe", "bay.main.roof", top, "bay", (350.0, 0.0, 60.0))
	aft = np.array(sorted((v, s) for s, v in back))
	rear = lambda v, z: ENDS[1] + (np.interp(v, aft[:, 0], aft[:, 1]) - ENDS[1]) * min(1.0, (ROOF - z) / (ROOF - 3.15 - float(G.under(430.0, v))))     # the rear wall's station
	# the beam the leaves meet on, hung from the roof by posts and struts (6858838)
	m.box("airframe", "bay.beam", (350.0, 0.0, -23.8), (78.5, 1.3, 2.3), "gear", bevel=0.3)
	for k, z in enumerate((-26.1, -21.6)):
		m.box("airframe", "bay.beam.foot", (350.0, 0.0, z), (78.5, 2.1, 0.4), "gear", bevel=0.12, copy=k)
	for k, s in enumerate((284.0, 299.0, 313.0, 342.0, 370.0, 385.0, 399.0)):
		m.box("airframe", "bay.beam.post", (s, 0.0, (ROOF - 21.5) / 2), (0.8, 1.0, (ROOF + 21.5) / 2), "gear", bevel=0.2, copy=k)
		if k in (0, 2, 6):                                                 # not where a launcher hangs
			for q, d in enumerate((-1, 1)):
				L.bar(m, "airframe", f"bay.beam.strut.{q}", [(s, d * 0.8, -21.5), (s + 3.0, d * 9.0, ROOF - 0.5)], (1, 0, 0), [(1.0, 0.7), (1.0, 0.7)], bevel=0.12, copy=k)
	for side, word in SIDES:
		y = lambda v: side * v
		# the spoiler across the bay's front, and the stay from it to the beam (9954846)
		m.box("airframe", f"bay.spoiler.{word}", (267.6, y(17.6), -26.4), (1.4, 13.2, 1.5), "gear", bevel=0.25)
		L.bar(m, "airframe", f"bay.spoiler.stay.{word}", [(268.6, y(6.3), -26.2), (292.0, y(2.0), -25.0)], (0, 0, 1), [(1.0, 0.8), (1.0, 0.8)], bevel=0.12)
		for i, (s, deep) in enumerate(((284.0, 1.9), (299.0, 1.9), (313.0, 1.9), (385.0, 1.9), (399.0, 1.25), (412.0, 1.25))):          # frames across the roof and down the side, shallow over the fins
			m.box("airframe", f"bay.frame.{word}.{deep}", (s, y(22.4), ROOF - deep), (1.0, 21.4, deep), "bay", bevel=0.2, copy=i)
			m.box("airframe", f"bay.post.{word}", (s, y(SHELF[0] - 0.8), (ROOF + SHELF[2]) / 2), (0.8, 1.0, (ROOF - SHELF[2]) / 2), "bay", bevel=0.2, copy=i)
			m.box("airframe", f"bay.foot.{word}", (s, y(43.6), SHELF[1] - 1.8), (0.8, 1.0, 1.8), "bay", bevel=0.2, copy=i)
		for i, (s, long) in enumerate(((330.0, 12.0), (365.0, 14.0))):
			m.box("airframe", f"bay.stringer.{word}", (s, y(40.5), ROOF - 1.2), (long, 0.7, 1.2), "bay", bevel=0.15, copy=i)
		for i, v in enumerate((8.5, 19.6, 39.0)):                # webs up the leaning rear wall
			L.web(m, "airframe", f"bay.web.{word}", [(rear(v, ROOF - 0.4) - 0.8, y(v), ROOF - 0.4), (rear(v, -22.0) - 1.2, y(v), -22.0), (rear(v, -23.5) + 0.3, y(v), -23.5), (rear(v, ROOF - 0.4) + 0.5, y(v), ROOF - 0.4)], (0, 1, 0), 0.4, "bay")
		# boxes, bottles, pipes and looms: scattered as the photos show them, not traced
		r = spread(40, 1 + (side < 0))
		for i in range(9):
			s, v = 276.0 + 15.0 * (i % 3) + 4 * r[i], 7.0 + 11.0 * (i // 3) + 3 * r[i + 9]
			deep = 1.2 + 1.1 * r[i + 18]                                       # they stop over the missiles
			m.box("airframe", f"bay.box.{word}.{i}", (s, y(v), ROOF - deep), (2.4 + 2 * r[i + 27], 2.0 + 1.6 * r[i], deep), ("bay", "dark", "steel")[i % 3 if r[i] > 0.4 else 0], bevel=0.25)
		m.tube("airframe", f"bay.bottle.{word}", [(s, y(36.2), ROOF - 3.0) for s in (381.0, 383.0, 402.0, 404.0)], [0.9, 2.2, 2.2, 0.9], "gear", columns=18)
		m.tube("airframe", f"bay.bottle.low.{word}", [(s, y(24.8), ROOF - 2.2) for s in (379.5, 380.7, 389.3, 390.5)], [0.7, 1.6, 1.6, 0.7], "metal", columns=16)
		for k, (v, z, q, finish) in enumerate(((2.0, -11.2, 0.55, "cable"), (3.1, -11.4, 0.4, "cable"), (4.1, -11.1, 0.5, "pipe"), (35.4, -11.3, 0.55, "cable"), (37.0, -11.6, 0.35, "pipe"), (13.9, -11.2, 0.45, "cable"), (24.8, -11.1, 0.4, "cable"))):
			line = [(s, y(v + 0.3 * np.sin(s * 0.09 + k)), z + 0.4 * np.sin(s * 0.13 + 2 * k)) for s in np.linspace(272.0, 416.0, 18)]
			m.tube("airframe", f"bay.loom.{word}.{k}", L.curve(line, 2), q, finish, columns=8)
		for k in range(8):                                                    # shorter hoses hanging across between the frames
			s = (286.5, 291.0, 301.5, 306.0, 315.5, 380.0, 387.5, 401.0)[k] + 1.5 * r[k]
			drop = 1.0 if s < 320 else 0.45
			a, b = 5.0 + 10 * r[k + 8], 20.0 + 14 * r[k + 16]
			line = [(s, y(a), ROOF - 1.0), (s + 2, y(a + 1), ROOF - 3.6 * drop), (s + 4 * r[k + 3], y((a + b) / 2), ROOF - 4.6 * drop), (s + 3, y(b), ROOF - 3.0 * drop), (s + 5, y(b + 1), ROOF - 0.6)]
			m.tube("airframe", f"bay.hose.{word}.{k}", L.curve(line, 4), 0.35 + 0.25 * r[k + 24], "cable" if k % 3 else "pipe", columns=7)


def launchers(m):
	for i, (y, first, lug) in enumerate(RAILS):
		node = m.joint(f"launcher_main_{i + 1}", (first + 20.0, y, -14.0), None, "slide", (0, 0, -1), f"launcher.{i + 1}", rig.eased(9.0))
		p = lambda s, a, z: (first + s, y + a, z)
		m.points.setdefault("seats", {})[f"launcher_main_{i + 1}"] = {"kind": "aim120c", "mount": np.array(p(lug, 0.0, -15.7)), "forward": np.array([-1.0, 0, 0]), "up": np.array([0, 0, 1.0])}
		# its body: a deep box that thins toward the rear, the fore end a block with the two hooks' housings
		rows = []
		for s, half, low, high in ((0.0, 2.8, -13.6, -11.5), (0.8, 3.5, -14.6, -11.2), (9.5, 3.6, -15.0, -11.2), (10.2, 3.1, -14.6, -11.2), (24.0, 3.0, -14.4, -11.2), (33.0, 2.6, -13.8, -11.3), (39.4, 2.3, -13.2, -11.5), (40.0, 1.7, -12.8, -11.7)):
			b = 0.45
			rows.append([p(s, half, low + b), p(s, half, high), p(s, -half, high), p(s, -half, low + b), p(s, -half + b, low), p(s, half - b, low)])
		m.solid(node, f"launcher.body.{i}", np.array(rows), "gear", smooth=False)
		for k, a in enumerate((-1.2, 1.2)):
			m.tube(node, f"launcher.hook.{i}", [p(6.0, a, -14.6), p(6.0, a, -15.5), p(6.0, a, -15.6)], [0.75, 0.75, 0.5], "steel", columns=10, copy=k)
			m.box(node, f"launcher.guide.{i}", p(2.4, a * 2.2, -14.9), (1.6, 0.35, 0.7), "steel", bevel=0.1, copy=k)
		m.tube(node, f"launcher.eye.{i}", [p(14.0, 0, -14.4), p(14.0, 0, -14.62)], 0.9, "dark", columns=14)
		m.box(node, f"launcher.label.{i}", p(20.0, 0.0, -14.5), (1.8, 1.5, 0.1), "steel", bevel=0.03)
		# what throws it down: rods in two stages out of sleeves in the roof, each stage going half as far as the next
		stage = m.joint(f"launcher_main_{i + 1}_sleeve", (first + 20.0, y, -12.0), None, "slide", (0, 0, -1), f"launcher.{i + 1}", rig.eased(4.5))
		for k, s in enumerate((8.0, 31.0)):
			m.box("airframe", f"launcher.housing.{i}", p(s, 0.0, ROOF - 0.35), (3.2, 2.6, 0.5), "steel", bevel=0.2, copy=k)
			for q, a in enumerate((-1.3, 1.3)):
				m.tube(node, f"launcher.rod.{i}.{q}", [p(s, a, -14.0), p(s, a, -9.4)], 0.55, "oleo", columns=10, copy=k)
				m.tube(stage, f"launcher.stage.{i}.{q}", [p(s, a, -13.8), p(s, a, -13.6), p(s, a, -9.2)], [0.72, 0.8, 0.8], "oleo", columns=12, copy=k)
				m.tube("airframe", f"launcher.sleeve.{i}.{q}", [p(s, a, -13.4), p(s, a, -9.0)], 1.05, "steel", columns=12, copy=k)


# --- side bays ----------------------------------------------------------------------------------
def flanks(m):
	for side, word in SIDES:
		mirror = np.array([1.0, side, 1])
		low, high = f"bay_side_{word}_door_lower", f"bay_side_{word}_door_upper"
		a = G.door(m, low, f"side.lower.{word}", LOWER, "cowl", side, 7, high=0.75)
		b = G.door(m, high, f"side.upper.{word}", UPPER, "cowl", side, 7, high=0.75)
		out = L.unit(np.cross([1.0, 0, 0], (b[1] - a[0]) * mirror) * [0, 1, 1]) * mirror     # square to the skin, outward
		out = out if out[1] * side > 0 else -out
		inside = -out
		p, q = a[0], a[3]                                                                    # hinged on the skin they open toward
		m.joint(low, p, None, "rotate", -side * (q - p), f"bay.side.{word}", rig.eased(OPEN["side"]), built=0.0)
		p, q = b[1], b[2]
		m.joint(high, p, None, "rotate", side * (q - p), f"bay.side.{word}", rig.eased(OPEN["side"]), built=0.0)
		whole = np.vstack([a[[0, 1]], b[1:], a[[3]]])
		line = L.dense(whole[:, :2], 5.0)
		foot = np.column_stack([line, G.under(line[:, 0], np.abs(line[:, 1]))]) + inside * 0.6
		middle = foot.mean(0)
		top = foot + inside * DEEP
		up = L.unit(np.cross([1.0, 0, 0], out))
		level = (top - middle) @ inside
		top = top + inside * (DEEP - level)[:, None]                                         # its back is flat
		top[:, 0] = np.clip(top[:, 0], 280.0, 403.0)
		rim = L.outset(line)
		L.well(m, f"side.bay.{word}", foot, top, lip=np.column_stack([rim, G.under(rim[:, 0], np.abs(rim[:, 1]))]) + inside * 0.05)
		up = up if up[2] > 0 else -up
		put = lambda s, h, d: np.array([s, middle[1], middle[2]]) + up * h + inside * d       # along, up the skin, in from it
		frame = [np.array([1.0, 0, 0]), up, inside]
		for i, s in enumerate((290.0, 304.0, 320.0, 336.0, 352.0, 366.0, 379.0, 398.0)):       # frames up its back, either side of the rail and none behind the fins, and hinge arms at its lips
			for k, h in enumerate((-7.7, 7.7) if s < 390 else ()):
				m.box("airframe", f"side.frame.{word}.{k}", put(s, h, DEEP - 1.2), (0.45, 3.8, 1.2), "bay", axes=frame, bevel=0.12, copy=i)
			for k, h in enumerate((-12.4, 12.4)):
				m.box("airframe", f"side.lip.{word}.{k}", put(s, h, 3.5), (0.6, 0.9, 1.4), "gear", axes=frame, bevel=0.15, copy=i)
		for k, (h, d, q, finish) in enumerate(((8.6, 11.2, 0.55, "cable"), (7.4, 11.8, 0.4, "pipe"), (-8.4, 11.6, 0.6, "pipe"), (-9.6, 10.6, 0.45, "cable"))):
			line = [put(s, h + 0.7 * np.sin(s * 0.11 + k), d + 0.5 * np.sin(s * 0.07 + 2 * k)) for s in np.linspace(283.0, 401.0, 14)]
			m.tube("airframe", f"side.loom.{word}.{k}", L.curve(line, 2), q, finish, columns=8)
		# the rail: it swings its nose out about a pin near its rear, set back so an AIM-9X's fins, spread to 45 degrees, clear the doors
		node = f"launcher_side_{word}"
		m.joint(node, put(398.0, 0, 12.0), None, "rotate", np.cross([-1.0, 0, 0], out), f"launcher.side.{word}", rig.eased(np.radians(9.0)))
		m.box(node, f"rail.body.{word}", put(343.0, 0, 12.45), (53.0, 1.6, 1.35), "gear", axes=frame, bevel=0.3)
		m.box(node, f"rail.guide.{word}", put(343.0, 0, SHOE + 0.55), (49.0, 1.1, 0.55), "steel", axes=frame, bevel=0.12)
		m.box(node, f"rail.head.{word}", put(287.5, 0, 12.2), (3.0, 2.0, 1.6), "gear", axes=frame, bevel=0.5)
		for k, s in enumerate((306.0, 344.0, 380.0)):
			m.box(node, f"rail.clamp.{word}", put(s, 0, 12.4), (2.2, 2.2, 1.4), "gear", axes=frame, bevel=0.3, copy=k)
		m.box("airframe", f"rail.root.{word}", put(398.0, 0, 12.6), (2.6, 3.0, 1.3), "gear", axes=frame, bevel=0.4)
		m.box("airframe", f"rail.jack.{word}", put(327.0, -4.6, 12.6), (7.0, 1.4, 1.2), "gear", axes=frame, bevel=0.3)
		m.points.setdefault("seats", {})[f"launcher_side_{word}"] = {"kind": "aim9x", "mount": put(343.0, 0, SHOE - 0.1), "forward": np.array([-1.0, 0, 0]), "up": inside}


def fit(m):
	leaves(m)
	room(m)
	launchers(m)
	flanks(m)
