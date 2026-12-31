# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What shows through the F-22's canopy: the cockpit, taken from the detailed one (aboard.py), what lies behind its seat, and
# the pilot. Places along the jet and up are read off dvids8370678, 9067672 and 6623427 laid on the middle plane
# (references/research/middle.py), which agree within an inch; widths and forms from close-ups with the canopy open
# (dvids7062361, 8645735, 8466072, 4581694). The mannequin is the Rafale's (its crew.py), after a public body survey, stood
# with its helmet where these photos see it. The player's cockpit is a file of its own. exterior.py's frame, inches.
import numpy as np

import exterior as X
import limbs as L

HEAD = np.array([162.0, 0, 50.4])
EYE = np.array([158.6, 0, 49.8])      # cockpit/place.py's
SIDES = X.SIDES
MM = 25.4


def slab(m, node, name, outline, low, high, finish, side=0, bevel=0.15, **how):
	# A plate or a block: an outline (aft, up) from one distance out to another; side: 0 as given, else mirrored onto that side
	p = np.asarray(outline, float)
	middle = p.mean(0)
	small = middle + (p - middle) * (1 - bevel / np.linalg.norm(p - middle, axis=1, keepdims=True))
	ring = lambda q, y: np.column_stack([q[:, 0], np.full(len(q), y * (side or 1)), q[:, 1]])
	k = min(bevel, abs(high - low) / 3)
	m.solid(node, name, np.array([ring(small, low), ring(p, low + k), ring(p, high - k), ring(small, high)]), finish, smooth=False, **how)


def dome(m, node, name, middle, half, finish, azimuth=(-180, 180), elevation=(-90, 90), columns=28, rows=16):
	# A piece of an ellipsoid, its bearing from dead ahead, starboard positive
	a, e = np.radians(np.linspace(*azimuth, columns)), np.clip(np.radians(np.linspace(*elevation, rows)), -np.pi / 2 + 0.02, np.pi / 2 - 0.02)
	p = np.stack([-np.cos(e)[:, None] * np.cos(a)[None], np.cos(e)[:, None] * np.sin(a)[None], np.repeat(np.sin(e)[:, None], columns, 1)], -1) * np.asarray(half, float)
	m.loft(node, name, p + middle, finish, inside=np.asarray(middle, float))


# --- cockpit --------------------------------------------------------------------------------------
def behind(m, node):
	# What stands on the deck behind the seat, from dvids4414297 and dvids7092310 solved together: a green oxygen bottle a side, strapped to
	# a cradle on the seat's post, its valve, gauge and hose; the frame from the post out to the sill; and a mesh-topped case a side of the canopy's jack
	m.box(node, "deck", (202.0, 0, 37.0), (11.4, 15.0, 0.8), "black", bevel=0.2)
	for side, word in SIDES:
		on = lambda *p, side=side: np.array(p, float) * [1, side, 1]
		top, way = on(190.72, 9.41, 47.0), L.unit(on(0.372, 0.181, -1.0))
		at = lambda t: top + way * t      # inches down the bottle's middle from waterline 47
		m.tube(node, f"bottle.{word}", [at(t) for t in (-3.7, -3.4, -3.15, -2.85, -2.5, -2.05, -1.5, 6.2, 6.8, 7.25, 7.6, 7.8)], [0.74, 0.85, 1.2, 1.55, 1.82, 2.0, 2.07, 2.07, 1.88, 1.48, 0.9, 0.3], "bottle", columns=28)
		m.tube(node, f"bottle.neck.{word}", [at(-4.7), at(-3.6)], 0.8, "bronze", columns=18)
		slab(m, node, f"bottle.cradle.{word}", [(184.6, 41.4), (185.0, 50.2), (188.2, 50.0), (189.4, 48.4), (191.4, 42.4), (190.6, 41.2)], 7.7, 8.45, "black", side)
		for k, t in enumerate((-0.2, 5.0)):      # its two clamps, each with a buckle and a wire bail behind
			m.tube(node, f"bottle.clamp.{word}.{k}", [at(t - 0.28), at(t + 0.28)], 2.2, "steel_dark", columns=28)
			aft = L.unit(np.cross(way, on(0, 1, 0)) * side)
			aft = L.unit(aft * np.sign(aft[0]) + on(0, 0.5, 0))
			across = np.cross(way, aft)
			m.box(node, f"bottle.buckle.{word}.{k}", at(t) + aft * 2.4, (0.42, 0.45, 0.3), "steel", axes=[way, across, aft], bevel=0.08)
			bail = [at(t + u) + aft * v + across * w for u, v, w in ((-0.5, 2.5, 0.45), (-0.9, 3.0, 0.45), (0.9, 3.2, 0.45), (0.9, 3.2, -0.45), (-0.9, 3.0, -0.45), (-0.5, 2.5, -0.45))]
			for j, (p, q) in enumerate(zip(bail[:-1], bail[1:])):
				m.tube(node, f"bottle.bail.{word}.{k}.{j}", [p - (q - p) * 0.03, q + (q - p) * 0.03], 0.07, "steel", columns=6)
		# the valve on its neck, the same part on both sides and so not mirrored: its gauge looks to port, its two knobs to starboard, the hooded lever over it
		put = lambda *p, side=side: np.array([188.5, side * 8.5, 52.3]) + p
		m.box(node, f"bottle.valve.{word}", put(0, 0, 0), (0.85, 0.9, 0.95), "black", bevel=0.25)
		m.box(node, f"bottle.valve.stem.{word}", put(-0.2, 0, 1.4), (0.5, 0.55, 0.8), "black", bevel=0.15)
		tilt = [L.unit(np.array([1, 0, 0.25])), (0, 1, 0), L.unit(np.array([-0.25, 0, 1]))]
		m.box(node, f"bottle.hood.{word}", put(-0.2, 0, 2.6), (1.05, 0.95, 0.42), "black", axes=tilt, bevel=0.12)
		m.box(node, f"bottle.hood.card.{word}", put(-0.3, 0, 3.03), (0.75, 0.65, 0.02), "case", axes=tilt)
		for k, p in enumerate(((0.35, 0.7, 0.25), (-0.5, 0.7, -0.3))):
			m.tube(node, f"bottle.knob.{word}.{k}", [put(*p) + [0, v, 0] for v in (0, 0.5, 0.55, 1.5)], [0.3, 0.3, 0.5, 0.5], "black", columns=16)
		dial, face = put(0.9, -0.5, -0.2), L.unit(np.array([0.25, -0.97, 0.05]))
		m.tube(node, f"bottle.gauge.{word}", [dial, dial + face * 1.0], 0.95, "black", columns=24)
		m.tube(node, f"bottle.gauge.ring.{word}", [dial + face * 0.98, dial + face * 1.03], 0.8, "grey_line", columns=24)
		m.tube(node, f"bottle.gauge.face.{word}", [dial + face * 1.0, dial + face * 1.06], 0.7, "dial", columns=24)
		# its hose, up over the bottle's shoulder and down behind it to a coupling on the plate outboard
		m.tube(node, f"bottle.hose.{word}", L.curve([on(*p) for p in ((189.0, 8.9, 52.9), (190.8, 9.3, 53.0), (192.6, 11.4, 51.6), (194.4, 13.9, 49.4), (194.9, 14.4, 47.7), (194.7, 13.7, 46.3), (194.3, 13.0, 45.4))], 5), 0.42, "cable", columns=12)
		m.tube(node, f"bottle.nut.{word}", [on(194.4, 13.1, 45.6), on(193.95, 12.95, 44.9)], 0.5, "steel", columns=6)
		m.tube(node, f"bottle.coupling.{word}", [on(193.95, 12.95, 44.9), on(192.8, 12.7, 43.3)], 0.42, "metal", columns=16)
		m.tube(node, f"bottle.elbow.{word}", [on(192.9, 12.7, 43.4), on(192.5, 12.55, 42.9), on(191.6, 12.45, 42.2)], [0.3, 0.3, 0.22], "steel", columns=10)
		slab(m, node, f"bottle.plate.{word}", [(184.0, 40.6), (184.0, 42.8), (188.1, 44.1), (190.8, 44.9), (191.8, 44.5), (193.3, 42.2), (193.0, 41.6), (189.0, 40.0)], 12.3, 12.6, "black", side, bevel=0.1)
		# the lead to its valve's switch, taped yellow, and the plug it ends in
		m.tube(node, f"bottle.lead.{word}", L.curve([on(*p) for p in ((189.2, 9.4, 52.6), (190.4, 11.2, 52.6), (190.9, 12.3, 51.0), (190.8, 12.3, 49.0))], 4), 0.13, "cable", columns=8)
		m.tube(node, f"bottle.tape.{word}", [on(190.92, 12.32, 50.4), on(190.85, 12.32, 49.3)], 0.22, "yellow", columns=10)
		m.tube(node, f"bottle.plug.{word}", [on(190.8, 12.3, 49.2), on(190.6, 12.3, 48.2), on(190.6, 12.3, 48.1), on(190.3, 12.3, 46.6), on(190.3, 12.3, 46.5), on(190.0, 12.35, 44.6)], [0.3, 0.34, 0.46, 0.46, 0.33, 0.33], "steel_dark", columns=14)
		# the frame: a bent plate from the post out and down to the bulkhead's foot, white blocks on its outer face
		outer = [(7.4, 47.4), (8.8, 46.2), (12.3, 44.6), (14.0, 43.7), (15.0, 42.3), (15.5, 40.6), (15.5, 33.0)]
		inner = [(7.4, 42.0), (8.8, 43.2), (11.6, 42.6), (12.8, 41.9), (13.5, 41.0), (13.8, 39.8), (13.8, 33.0)]
		rings = np.array([[on(s, *p) for s, p in ((183.4, a), (183.4, b), (184.5, b), (184.5, a))] for a, b in zip(outer, inner)])
		m.solid(node, f"frame.{word}", rings, "black", smooth=False)
		slab(m, node, f"frame.web.{word}", [(181.6, 53.4), (184.6, 53.2), (186.4, 49.5), (187.0, 46.0), (187.0, 40.0), (185.0, 37.0), (177.6, 37.0)], 8.2, 8.5, "black", side, bevel=0.1)      # the post's plate behind the seat, a rib down it
		slab(m, node, f"frame.rib.{word}", [(182.3, 50.1), (183.6, 50.1), (184.5, 44.6), (181.4, 44.6)], 8.9, 9.6, "black", side, bevel=0.12)
		for k, z in enumerate((49.4, 48.3, 47.0, 45.9)):
			m.tube(node, f"frame.bolt.{word}.{k}", [on(183.0, 9.55, z), on(183.0, 9.75, z)], 0.24, "steel_dark", columns=8)
		m.box(node, f"frame.foot.{word}", on(186.8, 14.6, 34.4), (3.43, 0.93, 1.43), "black", bevel=0.2)
		for k, (low, high) in enumerate(((39.5, 41.1), (37.2, 39.35))):
			m.box(node, f"frame.block.{word}.{k}", on(184.0, 15.85, (low + high) / 2), (0.85, 0.36, (high - low) / 2), "white", bevel=0.12)
			for q in (-0.33, 0.33):
				m.tube(node, f"frame.block.hole.{word}.{k}", [on(184.0 + q, 16.18, (low + high) / 2 + 0.1), on(184.0 + q, 16.23, (low + high) / 2 + 0.1)], 0.19, "dark", columns=12, copy=int(q > 0))
		# the case behind the bottle, ribbed under its mesh, a riveted strip along its top, and the duct outboard of it
		m.solid(node, f"deck.case.{word}", np.array([[on(s + d, y, z) for d, y, z in ((e, 3.5, 37.4), (e, 13.2, 37.4), (e, 13.2, 40.6), (e + f, 12.0, 43.4), (e + f, 3.8, 43.4), (e, 3.5, 40.6))] for s, e, f in ((196.2, 0.0, 0.9), (205.2, 0.0, -0.9))]), "steel_dark", smooth=False)
		for k, s in enumerate(np.arange(197.6, 204.2, 0.72)):
			m.box(node, f"deck.case.rib.{word}.{k}", on(s, 7.9, 43.42), (0.13, 3.95, 0.09), "case")
		m.box(node, f"deck.case.strip.{word}", on(200.7, 7.4, 43.56), (3.5, 0.42, 0.05), "steel", bevel=0.02)
		if side < 0:      # to port alone: dvids4414297 has a braided hose and thin lines in its place to starboard
			duct = L.curve([on(*p) for p in ((178.0, 12.3, 18.8), (178.0, 12.3, 30.0), (178.6, 12.3, 35.4), (181.4, 12.3, 38.3), (184.0, 12.3, 38.9), (187.4, 13.0, 39.0), (191.2, 14.8, 39.0), (195.0, 15.3, 39.0), (203.0, 15.0, 39.0), (207.6, 14.4, 36.8))], 6)
			m.tube(node, f"deck.duct.{word}", duct, 1.35, "black", columns=16)
			m.tube(node, f"deck.duct.card.{word}", duct[np.argmin(np.abs(duct[:, 0] - 180.2)) :][:6], 1.37, "card", columns=16)
		else:
			hose = L.curve([on(*p) for p in ((184.4, 14.2, 39.2), (184.0, 12.9, 39.4), (183.1, 12.7, 40.2), (182.0, 12.8, 39.4), (180.9, 13.0, 37.6), (180.2, 13.2, 34.0), (180.0, 13.2, 18.8))], 5)
			m.tube(node, f"deck.line.{word}", hose, 0.36, "steel_dark", columns=12)
			m.tube(node, f"deck.line.nut.{word}", [on(181.3, 12.93, 38.3), on(180.8, 13.03, 37.1)], 0.46, "metal", columns=8)
			for k, (z, out) in enumerate(((39.0, 11.0), (38.1, 10.6), (37.2, 11.3))):
				m.tube(node, f"deck.wire.{word}.{k}", L.curve([on(184.0, 8.6, z), on(182.6, out, z + 0.5), on(181.4, out + 0.5, z - 1.2), on(180.6 - 0.5 * k, out, z - 5.0), on(180.4 - 0.5 * k, out, 18.8)], 5), 0.17, "cable", columns=8)
	m.tube(node, "frame.cross", [(185.8, -8.3, 41.0), (185.8, 8.3, 41.0)], 0.7, "black", columns=16)      # what the canopy's jack turns on (canopy.py)


# --- pilot ----------------------------------------------------------------------------------------
def stood(points):
	# The Rafale's millimetres (aft, out, up) to where this helmet is
	p = np.asarray(points, float)
	return np.column_stack([HEAD[0] + (p[:, 0] - 3942) / MM, p[:, 1] / MM, HEAD[2] + (p[:, 2] - 1250) / MM])


HIP = stood([(3790.0, 0.0, 440.0)])[0]     # where the sitter's hips are


def limb(m, node, name, points, finish, columns=16):
	p = np.asarray(points, float)
	line = L.curve(p[:, :3], 6)
	at = np.linspace(0, 1, len(line))
	m.tube(node, name, stood(line), np.interp(at, np.linspace(0, 1, len(p)), p[:, 3]) / MM, finish, columns=columns)


def pilot(m):
	node = m.joint("pilot", (0, 0, 0))
	k = np.array([(3790, 440, 150, 96), (3800, 500, 184, 122), (3828, 600, 184, 122), (3868, 730, 170, 122), (3915, 850, 172, 138), (3956, 945, 182, 140), (3984, 1012, 176, 118), (3994, 1056, 138, 92), (3990, 1092, 82, 78), (3978, 1126, 66, 68)], float)
	t, want = np.linspace(0, 1, len(k)), np.linspace(0, 1, 40)
	trunk = np.stack([np.interp(want, t, k[:, i]) for i in range(4)], 1)
	for _ in range(4):
		trunk[1:-1] = (trunk[:-2] + 2 * trunk[1:-1] + trunk[2:]) / 4
	way = np.gradient(trunk[:, :2], axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	a = np.linspace(0, 2 * np.pi, 36, endpoint=False)
	power = lambda v: np.sign(v) * np.abs(v) ** 0.85
	rings = np.array([stood(np.column_stack([s + d * power(np.cos(a)) * w[1], b * power(np.sin(a)), z - d * power(np.cos(a)) * w[0]])) for (s, z, b, d), w in zip(trunk, way)])
	cut = int(np.argmin(np.abs(trunk[:, 1] - 700)))
	m.loft(node, "trunk.low", rings[: cut + 1], "suit", closed=True)
	m.loft(node, "trunk.high", rings[cut:], "vest", closed=True)
	m.cap(node, "trunk.neck", rings[-1], "suit", rings[-5].mean(0))
	m.cap(node, "trunk.seat", rings[0], "suit", rings[4].mean(0))
	limb(m, node, "collar", [(3914, 0, 1098, 19), (3950, 78, 1108, 19), (4030, 84, 1118, 19), (4062, 0, 1122, 19), (4030, -84, 1118, 19), (3950, -78, 1108, 19), (3914, 0, 1098, 19)], "suit", 8)
	own = lambda points: [((s - HEAD[0]) * MM + 3942, y * MM, (w - HEAD[2]) * MM + 1250, r) for s, y, w, r in points]      # the jet's inches to the mannequin's millimetres
	for side, word in SIDES:
		y = lambda v: side * v
		# the hands on the controls (cockpit/hands.py): the starboard one round the stick, the port one over the throttles
		arm = ([(164.3, 3.8, 42.4, 44), (164.1, 6.4, 41.2, 60), (163.8, 8.9, 38.6, 60), (163.0, 11.0, 33.6, 53), (162.2, 12.2, 28.6, 49), (160.4, 12.9, 26.8, 47), (156.8, 13.8, 27.2, 40), (153.6, 14.4, 28.2, 33)] if side > 0 else
			[(164.3, -3.8, 42.4, 44), (164.3, -6.4, 41.2, 60), (164.8, -9.0, 38.6, 60), (166.0, -11.2, 34.0, 53), (167.2, -12.6, 29.8, 49), (166.0, -13.2, 28.3, 47), (162.4, -14.0, 28.0, 40), (159.2, -14.6, 28.1, 33)])
		glove = [(153.9, 14.3, 28.1, 35), (151.6, 14.8, 28.9, 42), (149.6, 14.9, 29.4, 43), (148.0, 14.3, 29.6, 30)] if side > 0 else [(159.5, -14.6, 28.1, 35), (157.2, -15.0, 28.2, 42), (155.2, -15.2, 27.5, 43), (153.7, -15.2, 26.2, 30)]
		limb(m, node, f"arm.{word}", own(arm), "suit")
		limb(m, node, f"glove.{word}", own(glove), "glove", 12)
		limb(m, node, f"leg.{word}", own([(156.6, y(3.9), 22.4, 92), (150.6, y(5.2), 25.0, 90), (144.6, y(7.0), 27.0, 78), (141.6, y(7.6), 26.6, 70), (139.2, y(7.7), 23.6, 64), (135.0, y(7.7), 19.0, 60), (131.8, y(7.7), 15.4, 48)]), "suit")
		limb(m, node, f"boot.{word}", own([(132.0, y(7.7), 15.8, 56), (130.6, y(7.7), 12.4, 55), (129.4, y(7.7), 10.6, 48), (128.4, y(7.7), 13.2, 44), (127.6, y(7.7), 16.6, 40), (127.2, y(7.7), 18.8, 26)]), "black", 12)
		strap = []
		for s, out, z in L.curve([(4100, 84, 1100), (4060, 84, 1112), (0, 88, 1064), (0, 90, 1000), (0, 92, 900), (0, 80, 790), (0, 56, 690), (0, 30, 610)][2:], 8):
			i = np.interp(z, trunk[:, 1], np.arange(len(trunk)))
			middle, wide, deep = (np.interp(i, np.arange(len(trunk)), trunk[:, j]) for j in (0, 2, 3))
			strap.append(stood([(middle - deep * (1 - min(q / wide, 0.98) ** (2 / 0.85)) ** (0.85 / 2) - 9, y(q), z) for q in (out - 21, out + 21)]))
		m.loft(node, f"strap.{word}", np.array(strap), "webbing", facing=(-1, 0, 0))
	h = lambda *q: HEAD + np.array(q) / MM
	d = lambda *q: np.array(q) / MM
	dome(m, node, "helmet", HEAD, d(138, 126, 135), "helmet", columns=36, rows=20)
	dome(m, node, "face", h(-14, 0, -46), d(112, 84, 92), "mask", elevation=(-80, 20))
	dome(m, node, "visor", h(-5, 0, 2), d(143, 127, 135), "visor", (-74, 74), (-16, 33), 24, 10)
	edge = np.radians([*((v, -16) for v in np.linspace(-74, 74, 24)), *((74, v) for v in np.linspace(-16, 33, 10)[1:]), *((v, 33) for v in np.linspace(74, -74, 24)[1:]), *((-74, v) for v in np.linspace(33, -16, 10)[1:-1])])
	edge = np.stack([-np.cos(edge[:, 1]) * np.cos(edge[:, 0]), np.cos(edge[:, 1]) * np.sin(edge[:, 0]), np.sin(edge[:, 1])], 1) * d(143, 127, 135)
	m.loft(node, "visor.rim", np.array([edge, edge * 0.93]) + h(-5, 0, 2), "visor", closed=True, inside=h(-5, 0, 2) + edge.mean(0), smooth=False)
	for side, word in SIDES:
		m.tube(node, f"helmet.ear.{word}", [h(4, side * 104, -34), h(4, side * 126, -34), h(4, side * 131, -34)], d(52, 48, 34), "helmet", columns=16)
	limb(m, node, "mask", [(3856, 0, 1196, 44), (3822, 0, 1180, 47), (3790, 0, 1158, 40), (3772, 0, 1140, 26)], "mask")
	limb(m, node, "hose", [(3790, 0, 1140, 16), (3792, -14, 1090, 16), (3786, -50, 1010, 16), (3772, -92, 920, 16), (3790, -140, 830, 16), (3850, -190, 760, 16)], "cable", 10)


def fit(m):
	import aboard      # which takes what lies behind the seat from here
	aboard.fit(m, m.joint("cockpit", (0, 0, 0)))
	pilot(m)
