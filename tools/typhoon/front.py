# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands ahead of the pilot: the three displays on their sheet, the head-up unit with its glass, and the shield over
# them. Sizes from the full-size replica's photos (nine_*, 2 mm), moved to where cRIAT2010 and cTribp have them on service
# aircraft; the head-up unit's cheeks and what lies behind it off cTribp by eye. Working frame, millimetres. numpy only.
import numpy as np

import exterior as X
import kit
import seat

SIDES = ((1, "right"), (-1, "left"))
UNIT = np.array([-25.0, 0.0, 12.0])      # the head-up unit's shift from the replica's
GLASS = 158.75
PLACES = {"display_left": ((3400.5, -221, 671.5), 7.5), "display_middle": ((3406, 0, 606), 12.2), "display_right": ((3400.5, 221, 671.5), 7.5)}
FRAME = seat.Frame((0, 0, 0), 0)


def leaning(middle, lean):
	# A face looking aft whose top leans forward
	a = np.radians(lean)
	return kit.Face(middle, (0, 1, 0), (-np.sin(a), 0, np.cos(a)))


def star(outer, inner):
	# Two outlines about one middle, each given a point on every ray that meets a corner of either
	a, b = np.asarray(outer, float), np.asarray(inner, float)
	turn = np.unique(np.round(np.concatenate([np.arctan2(q[:, 1], q[:, 0]) for q in (a, b)]), 6))
	keep = np.concatenate([[True], np.diff(turn) > 2e-3])
	turn = turn[keep]

	def meet(q, t):
		d = np.array([np.cos(t), np.sin(t)])
		p, r = q, np.roll(q, -1, 0) - q
		cross = r[:, 0] * d[1] - r[:, 1] * d[0]
		with np.errstate(divide="ignore", invalid="ignore"):
			k = (p[:, 1] * d[0] - p[:, 0] * d[1]) / cross
			reach = ((p + r * k[:, None]) @ d)
		good = (np.abs(cross) > 1e-9) & (k >= -1e-6) & (k <= 1 + 1e-6) & (reach > 0)
		return d * reach[good].max()

	return np.array([meet(a, t) for t in turn]), np.array([meet(b, t) for t in turn])


# --- displays --------------------------------------------------------------------
def display(m, name):
	middle, lean = PLACES[name]
	f = leaning(middle, lean)
	bezel = kit.rounded([(106, -94), (106, 88), (-106, 88), (-106, -94), (-95, -106), (95, -106)], [2, 5, 5, 2, 4, 4])
	outer, inner = star(bezel, kit.rectangle(GLASS, GLASS, 12, 5))
	m.frame("fixed", name, f, outer, inner, -46, 14, "bezel", 0.0, 1.6, "dark")
	m.flat("fixed", f"{name}.glass", f, kit.rectangle(GLASS + 1, GLASS + 1, 12, 5), 0.2, "screen")
	m.screens[name] = [f.at(x * GLASS / 2, y * GLASS / 2, 0.2) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	top = f.moved(0, 0, 14)
	how = {"soft": True, "size": 16.6, "rim": 0.9, "proud": 1.5, "travel": 1.2}
	for side, word in SIDES:
		for k, v in enumerate((73.5, 45.5, 17.7, -10.3, -38.3, -66)):
			m.key(f"{name}_{word}_{k + 1}", top, side * 91, v, **how)
			if k < 5:      # the ridge between two keys
				m.solid("fixed", f"{name}.ridge.{word}.{k}", top, kit.rectangle(19, 2.0, 0.6) + [side * 91, v - 14], -0.5, 2.4, "bezel", 0.6)
	for k, u in enumerate((-56.5, -28, 0, 28, 56)):
		m.key(f"{name}_foot_{k + 1}", top, u, -88, **how)
		if k < 4:
			m.solid("fixed", f"{name}.ridge.foot.{k}", top, kit.rectangle(2.0, 19, 0.6) + [u + 14.1, -88], -0.5, 2.4, "bezel", 0.6)
	m.knob(f"{name}_brightness", top, -89, -87, radius=11.5, tall=18, finish="dial")
	m.knob(f"{name}_contrast", top, 89, -87, radius=11.5, tall=18, finish="dial")
	for u, word in ((-72.5, "gain"), (72.5, "scale")):      # what each does is guessed
		m.key(f"{name}_{word}", top, u, -88, size=8, tall=17, finish="dial", rim=0.8, proud=2.4)
		m.mark([[(-2, 4.4), (2, 4.4)], [(0, 2.4), (0, 6.4)], [(-2, -4.4), (2, -4.4)]], top.moved(u, -88, 2.4), 2.6, f"{name}_{word}")
	m.toggle(f"{name}_power", top, 0, 83.5, tall=8, radius=2.0, nut=3.0, shape="lever", finish="black", turn=90, rest=1)
	m.text("OFF", top, -15, 83.5, 2.4)
	m.text("ON", top, 14, 83.5, 2.4)
	for u, v in ((-101, 83), (101, 83), (-60, -101.5), (60, -101.5)):
		m.screw("fixed", f"{name}.screw.{u}.{v}", top, u, v, 2.2, "steel", 0.6)
	# the catch that lets it out, below its foot
	m.solid("fixed", f"{name}.catch", f, kit.rounded([(15, -124), (15, -104), (-15, -104), (-15, -124)], 7), -30, 11, "metal", 1.5, foot=True)
	m.turned("fixed", f"{name}.catch.bolt", f, 0, -114, [(6.5, 11), (6.5, 14), (5, 15.5), (3.2, 15.5), (3, 13.5)], "steel", 6, smooth=False)


def sheet(m):
	# The light sheet they stand through, its lower edge stepping down round the middle one
	f = leaning((3384, 0, 606), 9.0)
	arc = [(182 - 62 * np.sin(a), -66 - 62 * (1 - np.cos(a))) for a in np.radians(np.linspace(0, 90, 7))]
	half = [(334, 176), (334, -66)] + arc + [(112, -136)]
	half = np.array(half, float)
	outline = np.vstack([half[::-1] * [1, 1], half * [-1, 1]])
	m.solid("fixed", "sheet", f, outline, -5, 0, "bezel", 0.8, foot=True, middle=(0, 20))
	for side in (1, -1):
		for k, (u, v) in enumerate(((320, -54), (240, -54), (186, -60), (118, -124), (324, 20), (324, 100))):
			m.screw("fixed", f"sheet.screw.{side}.{k}", f, side * u, v, 3.6, "steel")
	return f


def blocks(m):
	# Two keys either side of the radio panel, on blocks of their own
	for side, word, name in ((-1, "left", "warning_reset"), (1, "right", "master_arm")):      # level with the displays' first keys and beside them
		f = leaning((3416, side * 107.5, 743), 9.0)
		m.solid("fixed", f"block.{word}", f, kit.rectangle(26, 38, 2), -46, 0, "bezel", 1.2)
		if side > 0:
			m.hazard("fixed", "block.stripe", f, kit.rectangle(24, 36), 0.35, pitch=17, lean=-35)
		m.solid("fixed", f"block.frame.{word}", f, kit.rectangle(19, 19, 2.4), -0.5, 4, "bronze" if side > 0 else "bezel", 1.0)
		m.key(name, f.moved(0, 0, 3.8), 0, 0, size=12.5, rim=0.8, lit="red" if side > 0 else None, words="ARM" if side > 0 else None, height=3.0)
	# a striped ring round a small green key, on a bracket under the port display, and a green key under the starboard one
	f = leaning((3404, -273, 541), 9.0)
	m.solid("fixed", "chute.bracket", f, kit.rounded([(18, -16), (18, 22), (-18, 22), (-18, -16)], 8), -30, 0, "bezel", 1.2)
	n = 48
	a = np.linspace(0, 2 * np.pi, n, endpoint=False)
	way = np.stack([np.cos(a), np.sin(a)], 1)
	rings = np.array([f.ring(way * r, o) for r, o in ((15, -0.5), (15, 7), (14, 8.2), (10, 8.2), (9.4, 7), (9.4, 0.3))])
	m.loft("fixed", "chute.ring", rings, lambda i, j: "yellow" if (j // 4) % 2 else "black", closed=True, inside=f.at(0, 0, 3), smooth=False)
	m.key("parachute", f, 0, 0, size=11, rim=0, lit="green", words="BRK", height=2.6)
	f = leaning((3431, 279, 553), 9.0)
	m.solid("fixed", "ladder.housing", f, kit.rectangle(22, 35, 3), -44, 0, "black", 1.6, foot=True)
	m.key("ladder", f, 0, 5, size=12.5, rim=1.2, lit="green", words="LAD", height=3.2)
	m.screw("fixed", "ladder.screw", f, 0, -11, 2.4, "steel")


# --- the head-up unit -------------------------------------------------------------
def bow(y, z):
	# The head-up glass's near side: it leans aft going up and curves aft toward its edges
	return 3336 + 0.307 * (z - 884) + 0.0036 * np.square(y)


def half_glass(z):
	# Its half width at a height: widening from its foot, its shoulders rounded
	z = np.asarray(z, float)
	wide = 105 + 23 * np.clip((z - 884) / 110, 0, 1) ** 0.8
	round_ = np.clip((z - 1050) / 52, 0, 1)
	return wide - 58 * (1 - np.sqrt(np.clip(1 - round_ ** 2.4, 0, 1)))


def head(m):
	f = FRAME
	deck = kit.Face(np.array([3480.0, 0, 906.0]), (0, 1, 0), (-190, 0, -42))
	# its body: a block whose aft side is the strip of keys, the screen, a ledge, and the radio panel below
	side = [(3582, 926), (3572, 896), (3541, 834), (3508, 826), (3474, 738), (3446, 734), (3420, 770), (3392, 830), (3386, 884), (3392, 888)]
	body = [(-80, side), (80, side)]
	seat.across(m, f, "fixed", "head.body", body, "black", smooth=False)
	for s, word in SIDES:      # its cheeks, and the housing's sides behind them drawing in toward the foot
		m_cheek = [(3570, 904), (3556, 866), (3530, 836), (3498, 800), (3478, 752), (3452, 748), (3440, 790), (3446, 850), (3470, 904)]
		seat.slab(m, f, "fixed", f"head.cheek.{word}", m_cheek, s * 80, s * 88, "black", 3.0)
		rows = [np.array([(3556, s * 87, 919), (3400, s * 92, 885), (3392, s * 90, 868), (3550, s * 86, 898)]), np.array([(3500, s * 86, 830), (3400, s * 86, 822), (3396, s * 84, 812), (3496, s * 85, 820)]), np.array([(3452, s * 74, 746), (3400, s * 74, 746), (3396, s * 72, 740), (3448, s * 72, 740)])]
		m.loft("fixed", f"head.housing.{word}", np.array(rows), "olive_drab", closed=True, smooth=False)
		m.cap("fixed", f"head.housing.top.{word}", rows[0], "black", (3480, s * 90, 800))
		plate = kit.Face((3420, s * 70, 760), (-s, 0, 0), (0, 0, 1))      # its mounting: a bracket with two round bosses, each bolted through a bright washer
		m.solid("fixed", f"head.bracket.{word}", plate, kit.rounded([(12, -13), (12, 14), (-12, 14), (-12, -13)], 4), 0, 16, "black", 1.2, foot=True)
		for k, up in enumerate((774, 747)):
			boss = kit.Face((3420, s * 70, up), (-s, 0, 0), (0, 0, 1))
			m.turned("fixed", f"head.boss.{word}.{k}", boss, 0, 0, [(13, 0), (13, 17), (12, 18)], "black", 28, smooth=False)
			m.turned("fixed", f"head.washer.{word}.{k}", boss, 0, 0, [(9, 17.5), (9, 19.2), (8.4, 19.8)], "metal", 24, smooth=False)
			m.turned("fixed", f"head.bolt.{word}.{k}", boss, 0, 0, [(4.6, 19.5), (4.6, 23.0), (4.0, 23.8), (2.2, 23.8), (2.2, 21.5)], "steel", 6, smooth=False)
	# the strip of five keys
	strip = leaning((3587, 0, 914), 11.0)
	m.solid("fixed", "head.strip", strip, kit.rounded([(80, -14.5), (80, 14.5), (-80, 14.5), (-80, -14.5)], 4), -26, 0, "dial_dark", 1.8, foot=True)
	for k in range(5):
		m.key(f"head_{k + 1}", strip, (k - 2) * 22.3, 0, size=17.5, soft=True, rim=1.3, proud=2.2)
	for u in (-67, 67):
		m.screw("fixed", f"head.strip.screw.{u}", strip, u, 0, 3.0, "steel")
	# its small screen, and three keys a side with a bright lip under each
	screen = kit.Face((3557.5, 0, 864), (0, 1, 0), (23.5, 0, 50.5))
	m.window("head_screen", screen, 0, 0, 87, 54, rim=3.0, deep=3.0, radius=2.0)
	for s, word in SIDES:
		keys = kit.Face((3562, s * 67.5, 869.5), (0, 1, 0), (22, 0, 37))
		m.solid("fixed", f"head.keys.{word}", keys, kit.rectangle(24, 66, 3), -14, 0, "black", 1.4)
		for k, v in enumerate((21, 0, -21)):
			m.key(f"head_{word}_{k + 1}", keys, s * 1.0, v, size=14.5, tall=11.5, soft=True, rim=1.1, proud=2.0)
			m.solid("fixed", f"head.lip.{word}.{k}", keys, kit.rectangle(16.5, 1.8, 0.5) + [s * 1.0, v - 8.4], -0.5, 3.4, "steel", 0.5)
	small = screen.moved(0, 0, 0.0)
	m.text("OFF", small, -51.5, 21, 2.4)
	m.toggle("head_power", small, -51.5, 12, tall=8, radius=1.6, nut=2.6, shape="lever", finish="black", rest=1)
	# the top: a housing with an oval opening, its gasket, the ribbed edge on the pilot's side, and the lens
	n = 56
	a = np.linspace(0, 2 * np.pi, n, endpoint=False)
	way = np.stack([np.cos(a), np.sin(a)], 1)
	oval = lambda wide, long: way * [wide, long]
	outer, inner = star(kit.rounded([(80, -100), (88, -80), (93, 60), (74, 92), (-74, 92), (-93, 60), (-88, -80), (-80, -100)], [3, 6, 14, 14, 14, 14, 6, 3]), oval(85, 68) + [0, 0])
	m.frame("fixed", "head.top", deck, outer, inner, -26, 0, "black", -24, 2.0)
	gasket = np.array([deck.ring(oval(85 + r, 68 + r), o) for r, o in ((3.4, -0.2), (3.4, 2.0), (1.8, 2.8), (0.2, 2.0), (0.0, -3.0))])
	m.loft("fixed", "head.gasket", gasket, "orange", closed=True, inside=deck.at(0, 0, -400), smooth=False)
	for k in range(17):
		t = np.radians(206 + k * 128 / 16)
		tooth = deck.moved(np.cos(t) * 93, np.sin(t) * 76)
		m.solid("fixed", f"head.rib.{k}", tooth, kit.rectangle(7.5, 7.0, 1.0), -0.5, 3.6, "black", 1.0)
	lens = np.array([deck.ring(oval(85.2 * k, 68.2 * k), -13 + 9 * (1 - k ** 2)) for k in (1.0, 0.85, 0.7, 0.5, 0.3, 0.12)])
	m.loft("fixed", "head.lens", lens, "lens", closed=True, inside=deck.at(0, 0, -400))
	m.cap("fixed", "head.lens.middle", lens[-1], "lens", deck.at(0, 0, -400), smooth=True)
	# the glass: a curved pane on a bar across the housing's forward edge, held by an arm from either end of the strip
	z = np.concatenate([np.linspace(886, 1050, 10), 1050 + 52 * np.sin(np.linspace(0, np.pi / 2, 9)[1:])])
	t = np.linspace(-1, 1, 21)
	pane = np.array([[(bow(k * half_glass(h), h), k * half_glass(h), h) for k in t] for h in z])
	m.loft("pane", "head.glass", pane, "glass", inside=(3000, 0, 900))
	m.loft("pane", "head.glass.far", pane - [5, 0, 0], "glass", inside=(4500, 0, 900))
	edge = np.concatenate([pane[0], pane[1:, -1], pane[-1, -2::-1], pane[-2:0:-1, 0]])
	m.loft("fixed", "head.glass.edge", np.array([edge, edge - [5, 0, 0]]), "clear", closed=True, smooth=False)
	m.combiner.append(edge[::2])
	bar = np.array([(bow(y, 884) - 2.5, y, 884) for y in np.linspace(-110, 110, 15)])
	m.loft("fixed", "head.bar", np.array([p + np.array([(9, 0, -10), (9, 0, 5), (-9, 0, 5), (-9, 0, -10)]) for p in bar]), "black", closed=True, smooth=False)
	for k, p in ((0, bar[0]), (1, bar[-1])):
		m.cap("fixed", f"head.bar.end.{k}", p + np.array([(9, 0, -10), (9, 0, 5), (-9, 0, 5), (-9, 0, -10)]), "black", (3380, 0, 884))
	for s, word in SIDES:
		m.box("fixed", f"head.foot.{word}", (bow(98, 890) - 2.5, s * 98, 893), (7, 9, 8), "white", bevel=1.5)
		at = np.array([3566.0, s * 80, 932.0])      # the clamp at the strip's end, across it
		m.tube("fixed", f"head.clamp.{word}", [at - [0, 9.5, 0], at + [0, 9.5, 0]], [6.8, 6.8], "black", columns=20)
		m.tube("fixed", f"head.clamp.bolt.{word}", [at + [0, s * 8.5, 0], at + [0, s * 13, 0]], [5.5, 4.6], "steel", columns=6)
		top = np.array([bow(126, 1012) + 6, s * 126, 1012.0])
		line = np.array([at, at + [-6, s * 1, 12], (3535, s * 97, 958), (3500, s * 108, 976), (3462, s * 120, 990), top - [-10, 0, 8], top])
		m.tube("fixed", f"head.arm.{word}", X_smooth(line, 40), 6.0, "steel_dark", columns=16)
		m.box("fixed", f"head.grip.{word}", top + [-4, 0, 6], (11, 6, 15), "black", bevel=2)


def X_smooth(line, count):
	import fittings
	return fittings.smooth(np.asarray(line, float), count, closed=False)


# --- the shield over them ----------------------------------------------------------
CREST = ((2290, 640), (2700, 736), (2960, 800), (3220, 862), (3412, 885))      # its height along the middle, read off the replica's side and carried on
FALL = ((0, 0), (0.331, 0), (0.346, 0.03), (0.615, 0.325), (0.66, 0.37), (0.74, 0.46), (0.86, 0.68), (1.0, 1.0))      # share of the way out -> share of its fall, off the glareshields' outline


def frame_line(s, inside=9.0):
	# Where the windscreen's glass ends below, just inside it
	p = X.on_spine(s, X.SCREEN(s))
	return p[..., 1] - inside, p[..., 2] + 4


def shield(m):
	s = np.array([3412, 3380, 3340, 3300, 3240, 3180, 3100, 3020, 2940, 2860, 2780, 2700, 2620, 2540, 2470, 2410, 2360, 2325], float)
	crown = X.on_spine(s, np.zeros_like(s))[:, 2]
	crest = np.minimum(np.interp(s, *np.transpose(CREST)), crown - 26)
	wide, foot = frame_line(s)
	share, fall = np.transpose(FALL)
	columns = np.unique(np.concatenate([share, np.linspace(0, 1, 13)]))
	drop = np.interp(columns, share, fall)
	for side, word in SIDES:
		p = np.stack([np.broadcast_to(s[:, None], (len(s), len(columns))), side * wide[:, None] * columns, crest[:, None] - (crest - np.minimum(foot, crest - 8))[:, None] * drop], -1)
		m.loft("fixed", f"shield.{word}", p, "bezel", inside=(3000, 0, 300), smooth=False)
		# three slots and a row of screws across it, as the starboard side shows
		at = lambda a, k: np.array([a, side * np.interp(a, s[::-1], wide[::-1]) * k, np.interp(a, s[::-1], crest[::-1]) - np.interp(a, s[::-1], (crest - np.minimum(foot, crest - 8))[::-1]) * np.interp(k, columns, drop)])
		for k, (a, u) in enumerate(((3340, 0.44), (3240, 0.47), (3140, 0.50))):
			middle, ahead, out = at(a, u), at(a - 10, u), at(a, u + 0.02)
			face = kit.Face(middle, (out - middle) * side, ahead - middle)
			m.solid("fixed", f"shield.slot.{word}.{k}", face, kit.rectangle(30, 9, 4), -0.5, 1.2, "dark", 0.4)
		for k, a in enumerate(np.linspace(3396, 2800, 8)):
			for j, u in enumerate((0.33, 0.6)):
				middle, ahead, out = at(a, u), at(a - 10, u), at(a, u + 0.02)
				m.screw("fixed", f"shield.screw.{word}.{k}.{j}", kit.Face(middle, (out - middle) * side, ahead - middle), 0, 0, 4.0, "steel")
		# its black rim, out to the frame round the glass's foot and nose
		side_, ahead_ = s[s <= 2960], np.linspace(1, 0, 33)
		edge = np.vstack([p[s <= 2960][:, -1], [[p[-1, -1, 0], p[-1, -1, 1] * k, np.interp(abs(p[-1, -1, 1]) * k, side * p[-1, :, 1], p[-1, :, 2])] for k in ahead_[1:]]])
		share_ = np.concatenate([X.SCREEN(side_) + 0.02, float(X.SCREEN(side_[-1]) + 0.02) * ahead_[1:]])
		at_ = np.concatenate([side_, side_[-1] + (X.SILL[-1] + 2 - side_[-1]) * np.sqrt(1 - ahead_[1:] ** 2)])
		skin = X.under(at_, share_, 3.0) * [1, side, 1]
		m.loft("fixed", f"shield.rim.{word}", np.stack([edge - [0, 0, 1], skin]), "black", inside=(2800, 0, -900), smooth=False)
	arch = [(3286 - 60 * np.sin(a), 20 + 62 * np.cos(a), 868 + 30 * np.sin(a)) for a in np.linspace(0, np.pi, 13)]      # a loop on the shield ahead of the glass
	m.tube("fixed", "shield.loop", np.array(arch) - [30, 0, 0], 4.0, "steel_dark", columns=12)


def build(m):
	for name in PLACES:
		display(m, name)
	sheet(m)
	blocks(m)
	head(m)
	shield(m)
