# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What shows through the Rafale's glass: the coaming and its displays, the
# ejection seat, the ribbed cover behind it, the canopy's mirrors, and the
# pilot. Side outlines are read off six photos laid on the middle plane through
# their solved cameras (facts.json layout.cockpit), widths and the parts' forms
# from close-ups of the seat and of two French cockpits. The pilot is a
# mannequin of the US Army's 2012 body survey (ANSUR II, public). The detailed
# cockpit is a file of its own; the engine hides these nodes from the seat.
import numpy as np

import airframe as A
import exterior as X
import mesh
from cockpit import front

EYE = np.array([3862.0, 0, 1238.0])      # where the helmets of four photos put the pilot's eyes, mean
HEAD = np.array([3942.0, 0, 1250.0])     # the middle of their helmets
CENTRE, UP = np.array([0.0, 0, 0]), np.array([0.0, 0, 1])


def slab(m, node, name, outline, low, high, finish, side=0, bevel=4.0, **how):
	# A plate or a block: an outline (aft, up) from one distance out to another; side: 0 as given, else mirrored onto that side
	p = np.asarray(outline, float)
	middle = p.mean(0)
	small = middle + (p - middle) * (1 - bevel / np.linalg.norm(p - middle, axis=1, keepdims=True))
	ring = lambda q, y: np.column_stack([q[:, 0], np.full(len(q), y * (side or 1)), q[:, 1]])
	k = min(bevel, abs(high - low) / 3)
	rings = [ring(small, low), ring(p, low + k), ring(p, high - k), ring(small, high)]
	m.loft(node, name, rings, finish, closed=True, smooth=False, **how)
	inside = ring(p, (low + high) / 2).mean(0)
	m.cap(node, f"{name}.a", rings[0], finish, inside, **how)
	m.cap(node, f"{name}.b", rings[-1], finish, inside, **how)


def curve(points, count=14):
	# A smooth line through points (Catmull-Rom), and whatever else their columns hold
	p = np.asarray(points, float)
	q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	out = []
	for i in range(1, len(q) - 2):
		t = np.linspace(0, 1, count, endpoint=i == len(q) - 3)[:, None]
		a, b, c, d = q[i - 1 : i + 3]
		out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
	return np.vstack(out)


def limb(m, node, name, points, finish, columns=16):
	# A round limb: points of (aft, out, up, radius)
	p = curve(points, 7)
	m.tube(node, name, p[:, :3], p[:, 3], finish, columns=columns)


def dome(m, node, name, middle, half, finish, azimuth=(-180, 180), elevation=(-90, 90), columns=28, rows=16, pitch=0.0, **how):
	# A piece of an ellipsoid, its bearing from dead ahead, starboard positive; pitch turns its front down
	a, e = np.radians(np.linspace(*azimuth, columns)), np.radians(np.linspace(*elevation, rows))
	e = np.clip(e, -np.pi / 2 + 0.02, np.pi / 2 - 0.02)
	p = np.stack([-np.cos(e)[:, None] * np.cos(a)[None], np.cos(e)[:, None] * np.sin(a)[None], np.repeat(np.sin(e)[:, None], columns, 1)], -1) * np.asarray(half, float)
	c, s = np.cos(np.radians(pitch)), np.sin(np.radians(pitch))
	p = p @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
	m.loft(node, name, p + middle, finish, inside=np.asarray(middle, float), **how)


# --- cockpit -----------------------------------------------------------------------
def coaming(m):
	s = np.unique(np.concatenate([X.steps(2420, 2690, 45), [2690, 2705, 2722, 2742], X.steps(2742, 3440, 50)]))
	edge = X.on_spine(s, X.foot(s))
	top = front.TOP(s)
	share, fall = np.array([0, 0.22, 0.42, 0.45, 0.60, 0.76, 0.93, 0.965]), np.array([0, 0.0, 0.003, 0.02, 0.25, 0.50, 0.78, 1.02])     # as the detailed cockpit's (front.py)
	rows = np.stack([np.column_stack([s, edge[:, 1] * u, top + (np.minimum(edge[:, 2], top) - top) * f]) for u, f in zip(share, fall)], 1)
	m.pair("cockpit", "coaming", rows, "cockpit", inside=(3200, 0, 400))
	last = np.vstack([rows[-1], rows[-1][-2:0:-1] * X.PORT])
	low = np.where(last[:, 2:] < 0, 0, 1) * last
	low[:, 2] = np.minimum(last[:, 2], 742)     # over the pilot's knees, a pedestal between them
	m.loft("cockpit", "panel", [last, last + [14, 0, -30], low + [30, 0, 0]], "cockpit", closed=True, smooth=False)
	m.cap("cockpit", "panel.face", last + [14, 0, -30], "black", (3000, 0, 700))
	slab(m, "cockpit", "pedestal", [(3380, 280), (3420, 760), (3462, 760), (3520, 560), (3470, 280)], -52, 52, "cockpit")
	slab(m, "cockpit", "coaming.sensor", [(3066, 925), (3066, 984), (3108, 984), (3108, 940)], -30, 30, "black")
	# the head-up display's hood, its combiner leaning back, and the display on its pedestal behind
	slab(m, "cockpit", "hud.hood", [(3322, 1010), (3336, 1096), (3352, 1142), (3392, 1158), (3480, 1108), (3490, 960), (3330, 960)], -104, 104, "black", bevel=8)
	slab(m, "cockpit", "hud.display", [(3480, 900), (3484, 1112), (3530, 1124), (3632, 1130), (3668, 984), (3600, 900)], -83, 83, "black", bevel=8)
	face = np.array([[3636, 0, 1112], [3666, 0, 1000]], float)
	m.loft("cockpit", "hud.face", [[q + [3, y, 0] for y in (-w, w)] for q, w in zip(face, (56, 48))], "sensor", facing=(1, 0, 0.27), smooth=False)
	ring = np.array([front.pane(k) + [0, y, 0] for k, y in [*front.COMBINER, *((k, -y) for k, y in front.COMBINER[::-1])]])[::-1]
	m.cap("cockpit", "hud.combiner.fore", ring, "glass", ring.mean(0) + [50, 0, 0])
	m.cap("cockpit", "hud.combiner.aft", ring + [5, 0, 0], "glass", ring.mean(0) - [50, 0, 0])
	m.tube("cockpit", "hud.combiner.edge", np.vstack([ring[1:], ring[:1]]) + [2.5, 0, 0], 3.4, "black", columns=6)
	for side in (-1, 1):
		plate = front.POST * [1, side, 1]
		m.loft("cockpit", f"hud.post.{side}", np.array([plate - [0, 2, 0], plate + [0, 2, 0]]), "black", closed=True, smooth=False)
		for k in (-2, 2):
			m.cap("cockpit", f"hud.post.{side}.{k}", plate + [0, k, 0], "black", plate.mean(0))


def seat(m):
	# The ejection seat (Martin-Baker's Mk 16F): head pad, side plates with their ears, the parachute's box behind with its DANGER label, the gun tubes, back and pan
	node = "cockpit"
	slab(m, node, "seat.pad", [(4200, 1046), (4182, 1120), (4172, 1200), (4180, 1330), (4200, 1342), (4286, 1332), (4300, 1050)], -118, 118, "cloth", bevel=14)
	for y in (-74, 74):     # the straps over it
		band = np.array([(4290, 1337), (4204, 1347), (4174, 1331), (4166, 1200), (4176, 1120), (4194, 1050), (4170, 1020)], float)
		way = np.gradient(band, axis=0) @ np.array([(0, 1), (-1, 0)])     # inward, square to it
		inner = band + way / np.linalg.norm(way, axis=1, keepdims=True) * 3
		rows = np.array([[(s, y - 21, z), (s, y + 21, z), (u, y + 21, v), (u, y - 21, v)] for (s, z), (u, v) in zip(band, inner)])
		m.loft(node, f"seat.strap.{y}", rows, "webbing", closed=True, smooth=False)
		m.cap(node, f"seat.strap.{y}.a", rows[0], "webbing", rows[1].mean(0))
		m.cap(node, f"seat.strap.{y}.b", rows[-1], "webbing", rows[-2].mean(0))
	slab(m, node, "seat.box", [(4306, 1210), (4330, 1322), (4500, 1314), (4648, 1240), (4592, 1098), (4470, 1076), (4340, 1086)], -150, 150, "black", bevel=8)
	for side, word in X.SIDES:
		slab(m, node, f"seat.plate.{word}", [(4238, 940), (4214, 1060), (4216, 1200), (4258, 1340), (4274, 1366), (4292, 1366), (4306, 1338), (4370, 1180), (4420, 940)], 122, 131, "black", side, bevel=3)
		label = np.array([[4398, 0, 1186], [4444, 0, 1158], [4508, 0, 1264], [4462, 0, 1292]], float)
		m.cap(node, f"seat.label.{word}", label + [0, side * 151.5, 0], "label", (4450, 0, 1220))
		m.tube(node, f"seat.gun.{word}", [(4512, side * 158, 1116), (4492, side * 158, 1080), (4380, side * 158, 880), (4060, side * 158, 330)], [26, 31, 31, 28], "black", columns=14)
		m.tube(node, f"seat.damper.{word}", [(4566, side * 188, 1088), (4536, side * 188, 1034), (4452, side * 188, 884), (4430, side * 188, 846)], [15, 21, 21, 13], "steel", columns=12)
		m.tube(node, f"seat.link.{word}", [(4286, side * 146, 1168), (4290, side * 150, 1062), (4330, side * 150, 940)], [15, 9, 9], "steel", columns=10)
		slab(m, node, f"seat.side.{word}", [(3478, 330), (3476, 560), (3530, 612), (3840, 560), (4120, 940), (4400, 930), (4010, 214), (3560, 230)], 206, 224, "black", side, bevel=5)
	slab(m, node, "seat.back", [(3912, 440), (4146, 1036), (4330, 1040), (4420, 990), (4060, 240), (3930, 240)], -196, 196, "black", bevel=6)
	slab(m, node, "seat.lining", [(3872, 470), (3884, 560), (4090, 1000), (4130, 1046), (4170, 1030), (3950, 470)], -165, 165, "cloth", bevel=16)
	slab(m, node, "seat.cushion", [(3488, 400), (3480, 470), (3506, 498), (3700, 470), (3900, 440), (3920, 370)], -200, 200, "cloth", bevel=16)
	m.tube(node, "seat.handle", curve([(3520, -30, 480), (3500, -44, 560), (3492, 0, 604), (3500, 44, 560), (3520, 30, 480)], 6), 9, "strip", columns=8)


def cover(m):
	# The ribbed cover over what lies behind the seat, and the deck round it (ck-hu-4, ex-FR4GX, ex-IN028a)
	high = A.curved([[4836, 1098], [4960, 1118], [5230, 1132], [5400, 1104], [5600, 1054], [5800, 1000]])
	ribs = np.array([4981, 5123, 5248, 5355, 5444, 5533, 5620, 5710], float)
	s = np.unique(np.concatenate([X.steps(4836, 5800, 48), *(ribs + d for d in (-15, -7, 0, 7, 15))]))
	proud = 9.0 * np.exp(-((s[:, None] - ribs) / 6.5) ** 2).sum(1)
	wide = np.minimum(np.interp(s, [4836, 5200, 5800], [322, 330, 290]), X.on_spine(s, X.foot(s))[:, 1] - 62)
	t = np.linspace(0, np.pi / 2, 14)
	squash = lambda v: np.sign(v) * np.abs(v) ** 0.8
	rows = np.stack([np.column_stack([s, (wide + proud) * squash(np.sin(a)), 820 + (high(s) - 820 + proud) * squash(np.cos(a))]) for a in t], 1)
	m.pair("cockpit", "cover", rows, "cover", inside=(5300, 0, 700))
	for i, end in ((0, "face"), (-1, "tail")):
		m.cap("cockpit", f"cover.{end}", np.vstack([rows[i], rows[i][-1:0:-1] * X.PORT]), "cover", (5300, 0, 900))
	s = X.steps(4460, 5940, 90)
	edge = X.on_spine(s, X.foot(s)) - [0, 32, 0]
	level = np.minimum(edge[:, 2] + 8, 852)
	joint = X.hem(np.minimum(s, 5960))[:, 2] - 8     # down its sides to the canopy's joint
	m.pair("cockpit", "deck", np.stack([np.column_stack([s, 0 * s, level]), np.column_stack([s, edge[:, 1], level]), np.column_stack([s, edge[:, 1], np.minimum(joint, level - 1)])], 1), "cockpit", inside=(5000, 0, 300), smooth=False)
	for side, word in X.SIDES:     # the consoles beside the pilot
		slab(m, "cockpit", f"console.{word}", [(3440, 480), (3440, 726), (3560, 742), (4300, 742), (4440, 700), (4440, 480)], 236, 352, "cockpit", side, bevel=5)
	m.tube("cockpit", "stick", [(3566, 292, 742), (3556, 292, 800), (3540, 291, 846)], [15, 17, 14], "black", columns=10)
	m.tube("cockpit", "throttle", [(3530, -292, 742), (3520, -292, 790)], [12, 12], "black", columns=10)
	m.tube("cockpit", "throttle.grip", [(3520, -330, 796), (3520, -254, 796)], [23, 23], "black", columns=12)


def mirrors(m):
	# Three mirrors on brackets from the canopy's front frame: a long one at its crown and a shorter one down each side, their sizes and
	# places read off hu-151 (the canopy open on its side, so its crown lies to the left) and the heights off ex-IN025, to about 20
	node = m.joint("cockpit_canopy", (0, 0, 0), "canopy")
	for name, round_, long, deep, back in (("middle", 0.0, 118.0, 52.0, 50.0), ("left", -500.0, 70.0, 48.0, 32.0), ("right", 500.0, 70.0, 48.0, 32.0)):
		side, edge = np.sign(round_) or 1, float(X.FRONT(abs(round_)))     # the frame's rear edge there
		skin = lambda s, r: X.on_spine(np.array([s]), np.array([r]))[0] * [1, side, 1]
		at = skin(edge + back, abs(round_))
		out = skin(edge + back, abs(round_) + 40) - at
		out[0] = 0
		out /= np.linalg.norm(out)
		inward = np.cross([1.0, 0, 0], out)
		inward *= np.sign(inward @ (np.array([at[0], 0, 900.0]) - at))
		face = np.array([0.97, 0, 0]) + 0.24 * inward
		face /= np.linalg.norm(face)
		up, middle = np.cross(face, out), at + inward * deep
		half = 21.0
		turn = np.linspace(-np.pi / 2, np.pi / 2, 9)
		ends = np.vstack([np.column_stack([long - half + half * np.cos(turn), half * np.sin(turn)]), np.column_stack([half - long - half * np.cos(turn), -half * np.sin(turn)])])
		ring = lambda d, less: middle + face * d + np.outer(ends[:, 0] - np.sign(ends[:, 0]) * less, out) + np.outer(ends[:, 1] * (1 - less / half), up)
		m.loft(node, f"mirror.{name}", np.array([ring(-8, 5), ring(-5, 1), ring(5, 0), ring(8, 1)]), "black", closed=True)
		m.cap(node, f"mirror.{name}.back", ring(-8, 5), "black", middle)
		m.cap(node, f"mirror.{name}.rim", ring(8, 1), "black", middle)
		m.cap(node, f"mirror.{name}.glass", ring(9.5, 3.5), "mirror", middle)
		m.box(node, f"mirror.{name}.block", middle - face * 14, (8, 15, 12), "black", axes=[face, out, up], bevel=3)
		m.tube(node, f"mirror.{name}.arm", [middle - face * 14, skin(edge - 14, abs(round_)) + inward * 16], 8, "black", columns=10)


def tabs(m):
	# The pale tongue on each side of the canopy's middle frame, reaching forward over the glass (ex-FR4GX, ex-IN028a, ex-IN8468424, ck-hu-160)
	low, high, deep = 402.0, 470.0, 138.0
	v = np.linspace(low, high, 13)
	tip = X.REAR((low + high) / 2) - deep + 30 - np.sqrt(np.maximum(30 ** 2 - np.maximum(np.abs(v - (low + high) / 2) - 4, 0) ** 2, 0))
	t = np.linspace(0, 1, 7)[:, None]
	s = tip + (X.REAR(v) + 6 - tip) * t
	p = X.on_spine(s, np.broadcast_to(v, s.shape))
	way = p - np.stack([p[..., 0], 0 * p[..., 0], np.full(s.shape, 640.0)], -1)
	way /= np.linalg.norm(way, axis=2, keepdims=True)
	m.pair("canopy", "canopy.tab", p + way * 3, "paint", inside=(4600, 0, 640), smooth=False)
	m.pair("canopy", "canopy.tab.lining", p - way * 5, "cockpit", inside=(4600, 0, 640), inward=True, smooth=False)
	a, b = p + way * 3, p - way * 5     # its edge
	round_ = lambda q: np.vstack([q[0], q[1:, -1], q[-1, -2::-1], q[-2:0:-1, 0]])
	m.pair("canopy", "canopy.tab.edge", np.array([round_(a), round_(b)]), "paint", closed=True, inside=p.mean((0, 1)), smooth=False)


# --- pilot -----------------------------------------------------------------------------
def pilot(m):
	node = m.joint("pilot", (0, 0, 0), None)
	# the trunk, leaning back as the seat does: aft, up, half width, half depth
	trunk = curve([(3790, 440, 150, 96), (3800, 500, 184, 122), (3828, 600, 184, 122), (3868, 730, 170, 122), (3915, 850, 172, 138), (3956, 945, 182, 140), (3984, 1012, 176, 118), (3994, 1056, 138, 92), (3990, 1092, 82, 78), (3978, 1126, 66, 68)], 5)
	way = np.gradient(trunk[:, :2], axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	a = np.linspace(0, 2 * np.pi, 36, endpoint=False)
	power = lambda v: np.sign(v) * np.abs(v) ** 0.85
	rings = [np.column_stack([s + d * power(np.cos(a)) * w[1], b * power(np.sin(a)), z - d * power(np.cos(a)) * w[0]]) for (s, z, b, d), w in zip(trunk, way)]
	cut = int(np.argmin(np.abs(trunk[:, 1] - 700)))
	m.loft(node, "trunk.low", rings[: cut + 1], "suit", closed=True)
	m.loft(node, "trunk.high", rings[cut:], "vest", closed=True)
	m.cap(node, "trunk.seat", rings[0], "suit", (3830, 0, 600))
	m.tube(node, "collar", curve([(3914, 0, 1098), (3950, 78, 1108), (4030, 84, 1118), (4062, 0, 1122), (4030, -84, 1118), (3950, -78, 1108), (3914, 0, 1098)], 6), 19, "suit", columns=8)
	for side, word in X.SIDES:
		y = lambda v, side=side: side * v
		limb(m, node, f"arm.{word}", [(4000, y(96), 1046, 44), (3994, y(148), 1022, 60), (3968, y(202), 966, 61), (3904, y(248), 852, 53), (3840, y(276), 752, 49), (3760, y(290), 742, 48), (3668, y(294), 780, 40), (3612, y(293), 800, 33)], "suit")
		limb(m, node, f"glove.{word}", [(3622, y(293), 798, 35), (3580, y(292), 812, 43), (3544, y(291), 826, 43), (3520, y(290), 832, 26)], "glove", 12)
		limb(m, node, f"leg.{word}", [(3800, y(96), 520, 92), (3640, y(116), 580, 92), (3470, y(136), 640, 76), (3392, y(142), 640, 70), (3340, y(140), 560, 66), (3250, y(134), 420, 62), (3170, y(128), 300, 47)], "suit")
		limb(m, node, f"boot.{word}", [(3190, y(128), 330, 56), (3148, y(126), 262, 55), (3100, y(126), 222, 50), (3000, y(126), 236, 44), (2948, y(126), 256, 30)], "black", 12)
		# the harness: down over the shoulder and the chest to the buckle, on the vest
		strap = []
		for s, out, z in curve([(4120, 80, 1080), (4060, 84, 1104), (0, 88, 1064), (0, 90, 1000), (0, 92, 900), (0, 80, 790), (0, 56, 690), (0, 30, 610)], 8):
			row = []
			for q in (out - 21, out + 21):
				if s < 3990 or z < 1062:
					nearest = np.interp(z, trunk[:, 1], np.arange(len(trunk)))
					middle, wide, deep = (np.interp(nearest, np.arange(len(trunk)), trunk[:, k]) for k in (0, 2, 3))
					row.append((middle - deep * (1 - min(q / wide, 0.98) ** (2 / 0.85)) ** (0.85 / 2) - 9, y(q), z))
				else:
					row.append((s, y(q), max(z, 1092)))
			strap.append(row)
		m.loft(node, f"strap.{word}", strap, "webbing", inside=(3920, 0, 850))
	# the helmet, its visor down over the face, the oxygen mask and its hose
	dome(m, node, "helmet", HEAD, (143, 126, 137), "helmet", columns=36, rows=20)
	dome(m, node, "face", HEAD + [-14, 0, -46], (112, 84, 92), "mask", elevation=(-80, 20))
	dome(m, node, "visor", HEAD + [-5, 0, 2], (148, 126, 136), "visor", (-74, 74), (-16, 33), 24, 10)
	m.tube(node, "helmet.rim", [HEAD + [-5 - 150 * np.cos(np.radians(e)) * np.cos(np.radians(b)), 128 * np.cos(np.radians(e)) * np.sin(np.radians(b)), 2 + 138 * np.sin(np.radians(e))] for b, e in zip(np.linspace(-76, 76, 21), np.full(21, 35.0))], 5, "black", columns=6)
	for side, word in X.SIDES:
		m.tube(node, f"helmet.ear.{word}", [HEAD + [4, side * 104, -34], HEAD + [4, side * 126, -34], HEAD + [4, side * 131, -34]], [52, 48, 34], "helmet", columns=16)
	limb(m, node, "mask", [(3856, 0, 1196, 44), (3822, 0, 1180, 47), (3790, 0, 1158, 40), (3772, 0, 1140, 26)], "mask")
	hose = curve([(3790, 0, 1140), (3792, -14, 1090), (3786, -50, 1010), (3772, -92, 920), (3790, -140, 830), (3850, -190, 760)], 10)
	ripple = 16 + 1.8 * np.cos(np.arange(len(hose)) * np.pi)
	m.tube(node, "hose", hose, ripple, "cable", columns=10)


def apart(m):
	# The walls and floor under the glass and the inner sides of the frames go with the nodes the engine hides from the seat, whose
	# own cockpit has them: left on the body and the canopy, they stood 10 to 70 before the detailed walls and consoles
	for node, inner in (("airframe", "cockpit"), ("canopy", "cockpit_canopy")):
		rest, moved = mesh.parted(m.part(node), lambda finish: finish != "cockpit")
		if not moved.faces:
			raise ValueError(f"{node}: nothing of the cockpit's on it")
		m.parts[node] = rest
		mesh.merge(m.part(inner), moved)


def aboard(m):
	m.joint("cockpit", (0, 0, 0), None)
	coaming(m)
	seat(m)
	cover(m)
	mirrors(m)
	tabs(m)
	pilot(m)
