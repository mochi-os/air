# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands ahead of the pilot: the six displays, the glare shield, the head-up display, the control panel's housing, the
# fire lights under the shield's lip and the pedestal's body. Places are read on the main panel's plane off mit-slides p. 3
# and forms off commons-lockheed-martin-f-22a-raptor-cockpit (panels.json's note); the shield's top ahead of the panel and
# the head-up display's projector are guessed. Inches in, millimetres out. numpy only.
import numpy as np

from cockpit import kit
from cockpit import panels
from cockpit import place
from cockpit.forms import SIDES, unit

I = kit.I
MAIN = panels.face(panels.FACTS["main"]).moved(0, 0, 0.5 * I)      # the displays' own plane: the plate they are let into lies half an inch behind


def quad(m, name, corners, finish, toward, node="fixed"):
	kit.wall(m, node, name, np.asarray(corners, float) * I, finish, np.asarray(toward, float) * I)


def shifted(outline, u, v):
	return np.asarray(outline, float) + [u, v]


# --- the displays ----------------------------------------------------------------------------
WHITE = {"size": 0.5 * I, "rim": 0.035 * I, "proud": 0.11 * I, "finish": "key_white", "travel": 1.2}


def tipped(m, name, face, u, v, radius=0.24):
	# A display's black fluted knob with its white end and pointer
	f = m.knob(name, face, u * I, v * I, radius=radius * I, tall=0.62 * I, finish="black", flutes=12, pointer=False)
	m.turned(name, f"knob.{name}.tip", f, 0, 0, [(radius * 0.8 * I, 0.58 * I), (radius * 0.8 * I, 0.65 * I), (radius * 0.66 * I, 0.68 * I)], "key_white", 20)
	m.solid(name, f"knob.{name}.point", f, kit.rectangle(0.09 * I, radius * 0.5 * I) + [0, radius * 0.86 * I], 0.12 * I, 0.6 * I, "key_white", 0.3)


def screen(m, name, face, outline, glass, lift=0.0, deep=1.2):
	# A display's case: a black plate, its glass let in behind a grey rim. glass: (left, right, foot, top) on the face
	a, b, c, d = np.asarray(glass, float)
	middle = np.array([(a + b) / 2, (c + d) / 2])
	f = face.moved(middle[0] * I, middle[1] * I, lift * I)
	outer, inner = kit.star(kit.rounded(shifted(outline, *-middle) * I, 0.12 * I, 2), kit.rectangle((b - a) * I, (d - c) * I, 0.22 * I))
	m.frame("fixed", name, f, outer, inner, -deep * I, 0, "bezel", -0.14 * I, 0.05 * I, "dark")
	rim = kit.rectangle((b - a + 0.2) * I, (d - c + 0.2) * I, 0.3 * I)
	m.loft("fixed", f"{name}.rim", np.array([f.ring(rim, 0.3), f.ring(kit.rectangle((b - a) * I, (d - c) * I, 0.22 * I), 0.3)]), "grey_line", closed=True, inside=f.at(0, 0, -1000), smooth=False)
	wide, tall = (b - a) / 2 * I, (d - c) / 2 * I
	m.flat("fixed", f"{name}.glass", f, kit.rectangle(2 * wide + 0.6, 2 * tall + 0.6), -0.13 * I, "screen")
	m.screens[name] = [f.at(x * wide, y * tall, -0.13 * I) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	return face.moved(0, 0, lift * I)


def display(m, name, face, at, outline, glass, column, rows, foot, top=None, knob=None, lift=0.0):
	# A display on its face about `at`: five keys up each side and across its foot, others across its top, a knob over each side
	u0, v0 = at
	f = screen(m, name, face, shifted(outline, u0, v0), (glass[0] + u0, glass[1] + u0, glass[2] + v0, glass[3] + v0), lift)
	pitch, middle = rows
	for k in range(5):
		for word, x in (("left", -column), ("right", column)):
			m.key(f"{name}_{word}_{k + 1}", f, (u0 + x) * I, (v0 + middle + (2 - k) * pitch) * I, **WHITE)
		m.key(f"{name}_bottom_{k + 1}", f, (u0 + (k - 2) * pitch) * I, (v0 + foot) * I, **WHITE)
		if top is not None:
			m.key(f"{name}_top_{k + 1}", f, (u0 + (k - 2) * pitch) * I, (v0 + top) * I, **WHITE)
	if knob:
		for word, kind, x in (("left", "bright", -knob[0]), ("right", "contrast", knob[0])):
			tipped(m, f"{name}_{kind}", f, u0 + x, v0 + knob[1])
	return f


def displays(m):
	# Their keys stand as in mit-slides p. 3, an in-service jet's, each read back on to its own face: the museum's jet has the centre one's keys closer, and lower at its sides
	# The centre one, its glass 8 in square
	display(m, "display_centre", MAIN, (0, 0), [(5.1, -3.6), (5.1, 6.3), (-5.1, 6.3), (-5.1, -3.6)], (-4.0, 4.0, -2.45, 5.55), 4.55, (1.23, 0.87), -2.96, 5.92, (4.66, 4.85))
	# those either side, their glass 6.25 in square; the lining of the shield's side takes the plate's upper outer corner (the museum's jet)
	for side, word, at in ((-1, "left", (-9.4, 1.42)), (1, "right", (9.4, 1.42))):
		q = [(4.1, -3.6), (4.1, 4.5), (-3.5, 4.5), (-4.15, 3.7), (-4.15, -3.6)]
		q = q if side < 0 else [(-x, y) for x, y in q][::-1]
		f = screen(m, f"display_{word}", MAIN, shifted(q, *at), (at[0] - 3.125, at[0] + 3.125, at[1] - 2.65, at[1] + 3.6))
		for k in range(5):
			m.key(f"display_{word}_bottom_{k + 1}", f, (at[0] + (k - 2) * 0.98) * I, (at[1] - 3.17) * I, **WHITE)
			for tag, x in (("left", -3.71), ("right", 3.71)):
				m.key(f"display_{word}_{tag}_{k + 1}", f, (at[0] + x) * I, (at[1] + (2 - k) * 0.98 - 0.07) * I, **WHITE)
			m.key(f"display_{word}_top_{k + 1}", f, (at[0] + (k - 2) * 0.98) * I, (at[1] + 4.08) * I, **WHITE)
		tipped(m, f"display_{word}_bright", f, at[0] - side * 3.72, at[1] + 3.05)
		tipped(m, f"display_{word}_contrast", f, at[0] + side * 3.68, at[1] + 3.05)
	# the up-front pair under the shield's top, 3 by 4 in
	for side, word in SIDES:
		q = [(5.3, 6.2), (11.3, 6.2), (11.3, 8.4), (10.0, 10.95), (5.3, 10.95)]
		q = q if side > 0 else [(-x, y) for x, y in q][::-1]
		x, own = side * 8.0, side * 8.32      # the glass's middle, and its keys'
		f = screen(m, f"display_front_{word}", MAIN, q, (x - 2.0, x + 2.0, 7.15, 10.15))
		for k in range(3):
			m.key(f"display_front_{word}_bottom_{k + 1}", f, (own + (k - 1) * 0.98) * I, 6.62 * I, **WHITE)
		tipped(m, f"display_front_{word}_bright", f, own - 2.42, 6.62, 0.21)
		tipped(m, f"display_front_{word}_select", f, own + 2.42, 6.62, 0.21)
	# and the lower one on the pedestal
	low = panels.face(panels.FACTS["pedestal"])
	display(m, "display_lower", low, (0, 0.4), [(4.15, -4.1), (4.15, 4.5), (-4.15, 4.5), (-4.15, -4.1)], (-3.125, 3.125, -2.95, 3.3), 3.65, (0.98, -0.44), -3.55, 3.85, (3.65, 2.85), lift=0.35)


# --- the glare shield --------------------------------------------------------------------------
# Its half section at each station: the top's edge, the knee and the foot, out and up. The last is its lip, cast from the
# slide; ahead of it the top falls away under the glass, a guess, and its foot stands on the sill
SHIELD = (
	(107.0, (2.4, 32.0), (4.2, 30.9), (6.0, 29.2)),
	(112.0, (4.0, 35.6), (6.6, 33.6), (9.0, 30.2)),
	(118.0, (5.6, 38.0), (8.8, 34.8), (11.2, 30.2)),
	(126.0, (7.3, 40.4), (10.9, 35.8), (13.0, 30.2)),
	(133.0, (8.7, 42.0), (12.7, 36.0), (14.7, 30.8)),
	(137.0, (9.2, 42.8), (13.05, 36.4), (15.1, 31.6)),
	(138.0, (9.3, 43.0), (13.1, 36.5), (15.2, 32.0)),
)
LIP = 138.0
THICK = lambda s: np.interp(s, (135.2, 137.6), (0.3, 0.75))      # it thins ahead of its lip, clear of the displays' corners


def section(s, inset=0.0):
	# From the middle of the top out and down to the foot, its two corners turned on a curve; `inset` within its outside
	t = np.array([r[0] for r in SHIELD])
	a, b, c = (np.array([np.interp(s, t, [r[k][j] for r in SHIELD]) for j in (0, 1)]) for k in (1, 2, 3))
	crown = np.array([0.0, a[1] + 0.35])
	way = unit(b - a)
	n = np.array([way[1], -way[0]])      # in from the sloping side
	a, b, c, crown = a + n * inset * 0.7 + [0, -inset * 0.6], b + n * inset, c + n * inset, crown - [0, inset]
	out = [crown, crown + (a - crown) * 0.4]
	for p, q, r, reach in ((crown, a, b, 1.1),):
		u, v = q + unit(p - q) * reach, q + unit(r - q) * reach
		out += [u * (1 - k) ** 2 + q * 2 * k * (1 - k) + v * k * k for k in np.linspace(0, 1, 7)]
	return np.array(out + [b, c])


def shield(m):
	stations = np.unique(np.concatenate([np.linspace(107.0, 133.0, 14), np.linspace(133.0, LIP, 4)]))
	put = lambda rows, side: np.array([[(s, side * y, w) for y, w in line] for s, line in rows]) * I
	inside = np.array([125.0, 0, 30.0]) * I
	for side, word in SIDES:
		m.loft("fixed", f"hood.{word}", put([(s, section(s)) for s in stations], side), "shield", inside=inside)
		q = section(107.0)
		low = np.stack([q[:, 0], np.full(len(q), 28.4)], 1)
		m.loft("fixed", f"hood.nose.{word}", put([(105.6, low * [0.9, 1]), (107.0, q)], side), "shield", inside=np.array([112.0, 0, 29.0]) * I)
		# the lip: rolled over a bead, broad down the side, then the lining back to the panel
		outer, edge, inner = section(LIP), section(LIP, 0.22), section(LIP - 0.05, THICK(LIP - 0.05))
		deep = np.array([131.5, 133.0, 134.2, 135.2, 136.0, 137.0, 137.6])
		m.loft("fixed", f"hood.lip.{word}", put([(LIP, outer), (LIP + 0.16, section(LIP, 0.07)), (LIP + 0.22, edge), (LIP + 0.1, section(LIP, 0.6)), (LIP - 0.05, inner)], side), "shield_edge", facing=(1, 0, 0))
		m.loft("fixed", f"hood.lining.{word}", put([(LIP - 0.05, inner)] + [(s, section(s, THICK(s))) for s in deep[::-1]], side), "shield", inside=np.array([134.0, 0, 34.0]) * I, inward=True)
		ends = np.array([[(s, side * q[-1, 0], q[-1, 1]) for s in [*deep, LIP - 0.05] for q in [section(s, i * THICK(s))]] for i in (0, 1)])
		m.loft("fixed", f"hood.foot.{word}", ends * I, "shield", facing=(0, 0, -1), smooth=False)
		for k, s in enumerate(np.arange(110.0, 137.0, 3.6)):      # the covers' joints and fasteners along its top (the museum's jet)
			q = section(s)
			for j, t in ((1, 0.0), (9, 0.35)):
				if j >= len(q):
					continue
				p = q[j] + (q[min(j + 1, len(q) - 1)] - q[j]) * t
				d = q[min(j + 1, len(q) - 1)] - q[max(j - 1, 0)]
				g = kit.Face(np.array([s, side * p[0], p[1]]) * I, (1, 0, 0), np.array([0, -side * d[0], -d[1]]))
				g = g if g.normal[2] > 0 else kit.Face(g.middle, -g.across, g.up)
				m.screw("fixed", f"hood.screw.{word}.{k}.{j}", g, 0, 0, 3.0, "steel_dark")
	# two flat covers on its top, ahead of the head-up display
	top = lambda s, y: np.interp(abs(y), section(s)[:, 0], section(s)[:, 1])
	for k, (a, b, wide) in enumerate(((112.5, 119.5, 3.0), (120.2, 127.2, 4.6))):
		rows = np.array([[(s, y, top(s, y) + lift) for y in np.linspace(-wide, wide, 9)] for s, lift in ((a, 0.0), (a + 0.1, 0.1), (b - 0.1, 0.1), (b, 0.0))])
		m.loft("fixed", f"hood.cover.{k}", rows * I, "shield", facing=(0, 0, 1), smooth=False)


# --- the head-up display ----------------------------------------------------------------------------
FOOT, HEAD = np.array([135.4, 0, 42.2]), np.array([137.9, 0, 50.8])      # the pane's plane up its middle: photo match with the outside views
OUTER = ((4.1, 0.2), (4.2, 2.3), (4.1, 4.6), (3.9, 6.3), (3.4, 7.5), (2.8, 8.5), (2.0, 8.9), (0.0, 9.0))
INNER = ((3.0, 0.2), (3.2, 1.4), (3.4, 3.0), (3.4, 4.5), (3.2, 6.1), (2.8, 7.3), (2.2, 8.2), (1.4, 8.6), (0.0, 8.7))
HUD = kit.Face(FOOT * I, (0, 1, 0), HEAD - FOOT)      # facing the pilot


def mirrored(line):
	q = np.array(line, float)
	return np.vstack([q, (q[:-1] * [-1, 1])[::-1]])


def along(line, count):
	q = np.asarray(line, float)
	s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
	t = np.linspace(0, s[-1], count)
	return np.stack([np.interp(t, s, q[:, k]) for k in (0, 1)], 1)


def bow(y, z):
	# The pane's near side, millimetres: how far aft it stands at a place out and up
	t = (np.asarray(z, float) / I - FOOT[2]) / (HEAD[2] - FOOT[2])
	return (FOOT[0] + t * (HEAD[0] - FOOT[0])) * I


def headup(m):
	a, b = along(mirrored(OUTER), 41) * I, along(mirrored(INNER), 41) * I
	deep = np.interp(np.abs(np.linspace(-1, 1, 41)), [0, 0.45, 1], [0.16, 0.3, 0.75]) * I      # the frame, thin over its top and thickening to its feet
	rows = [np.array([HUD.at(*p, d) for p, d in zip(q, s * deep)]) for q, s in ((a, 1), (b, 1), (b, -1), (a, -1))]
	for k, (p, q) in enumerate(zip(rows, rows[1:] + rows[:1])):      # its aft face, its inside, its fore face, its outside
		way = ((1, 0, 0.3), None, (-1, 0, -0.3), None)[k]
		if way:
			m.loft("fixed", f"hud.frame.{k}", np.stack([p, q]), "black", facing=way, smooth=False)
		else:
			m.loft("fixed", f"hud.frame.{k}", np.stack([p, q]), "black", inside=HUD.at(0, 4.4 * I), inward=k == 1, smooth=True)
	pane = np.vstack([b, [[0, 0.2 * I]]])[:-1]
	m.cap("pane", "hud.glass", HUD.ring(pane, 0), "glass", HUD.at(0, 4 * I, -1000))
	m.combiner.append(HUD.ring(pane, 0))
	bright = np.array([(x, 6.3 + 0.5 * (x / 2.9) ** 2) for x in np.linspace(-3.0, 3.0, 15)])      # the bright line across it: the coating's edge
	m.loft("fixed", "hud.line", np.stack([HUD.ring(bright * I, 0.4), HUD.ring((bright - [0, 0.035]) * I, 0.4)]), "grey_line", facing=(1, 0, 0.3), smooth=False)
	# the two brackets that carry it, from the outside photos' outline: down aft of the frame on to the shield beside the control panel
	for side, word in SIDES:
		q = np.array([(134.9, 42.0), (135.6, 44.2), (136.2, 46.6), (136.9, 46.6), (138.0, 45.6), (139.4, 44.9), (141.4, 44.3), (141.4, 42.0)])
		face = kit.Face(np.array([0, side * 3.95, 0]) * I, (-side, 0, 0), (0, 0, 1))      # looks outboard
		outline = np.stack([-side * q[:, 0], q[:, 1]], 1) * I
		m.solid("fixed", f"hud.bracket.{word}", face, outline, -0.5 * I, 0, "black", 1.6, foot=True)
		for k, (s, w) in enumerate(((137.2, 43.2), (140.2, 43.2))):
			g = kit.Face(np.array([s, side * 3.95, w]) * I, face.across, (0, 0, 1))
			m.screw("fixed", f"hud.screw.{word}.{k}", g, 0, 0, 3.0, "steel_dark")
	# the projector under it: a dark lens in a sloping plate between the brackets, its body ahead under the shield's covers
	rows = [np.array([(s, -wide, 40.0), (s, -wide, w - 0.25), (s, -wide + 0.3, w), (s, wide - 0.3, w), (s, wide, w - 0.25), (s, wide, 40.0)]) * I for s, wide, w in ((125.6, 1.5, 41.3), (130.6, 2.6, 41.75), (135.6, 3.4, 42.2))]
	m.loft("fixed", "hud.body", np.array(rows), "black", closed=True, inside=np.array([131, 0, 40.8]) * I, smooth=False)
	m.cap("fixed", "hud.body.end", rows[0], "black", np.array([131, 0, 40.5]) * I)
	m.cap("fixed", "hud.body.face", rows[-1], "black", np.array([131, 0, 40.5]) * I)
	plate = kit.Face(np.array([137.4, 0, 42.4]) * I, (0, 1, 0), (-0.985, 0, 0.17))
	m.frame("fixed", "hud.tray", plate, *kit.star(kit.rectangle(6.8 * I, 4.6 * I, 4), kit.rectangle(4.6 * I, 3.0 * I, 14)), -0.5 * I, 0, "black", -0.3 * I, 1.0, "dark")
	m.flat("fixed", "hud.lens", plate, kit.rectangle(4.7 * I, 3.1 * I, 14), -0.28 * I, "lens")


# --- the control panel's housing and the fire lights ------------------------------------------------
def corners(m, name, face, wide, low, high, depth):
	# A square body ends open behind a plate whose corners are round: close it across each corner, or its inside shows past them. Inches
	for k, (u, v) in enumerate(((wide, low), (wide, high), (-wide, high), (-wide, low))):
		a, b = -0.6 if u > 0 else 0.6, -0.6 if v > 0 else 0.6
		m.flat("fixed", f"{name}.corner.{k}", face, np.array([(u, v), (u + a, v), (u, v + b)][::1 if a * b > 0 else -1]) * I, -depth * I, "black")


def housing(m):
	c = panels.face(panels.FACTS["controller"])
	back = lambda u, v, d: c.at(u * I, v * I, -d * I)
	q = [(3.85, -2.73), (3.85, 1.7), (-3.85, 1.7), (-3.85, -2.73)]      # inside the plate's own edges
	rear = [(4.1, -2.2), (4.1, 1.5), (-4.1, 1.5), (-4.1, -2.2)]
	rows = np.array([[back(u, v, 0.45) for u, v in q], [back(u * 1.03, v, 2.2) for u, v in q], [back(u, v, 5.6) for u, v in rear]])
	m.loft("fixed", "case", rows, "black", closed=True, inside=back(0, -0.5, 2.5), smooth=False)
	m.cap("fixed", "case.back", rows[-1], "black", back(0, 0, 0))
	corners(m, "case", c, 3.85, -2.75, 1.72, 0.45)
	for side, word in SIDES:      # two ribbed cream wheels let into each side edge of the plate, rolling up and down, beside the number keys' first two rows and their last two (mit-slides p. 3 and the museum's jet agree within 0.1 in)
		for name, v in (("first", -0.27), ("second", -1.83)):
			label, words = {"right": {"first": ("head_brightness", "HUD BRT"), "second": ("controller_brightness", "PNL BRT")}, "left": {"first": ("volume_first", "COM 1 VOL"), "second": ("volume_second", "COM 2 VOL")}}[word][name]      # look-topmach-manual's
			m.text(words, c, side * 3.3 * I, v * I, 0.085 * I, turn=-90 * side)
			m.flat("fixed", f"case.slot.{word}.{name}", c, shifted(kit.rectangle(0.37 * I, 1.02 * I), side * 3.65 * I, v * I), 0.3, "dark")
			m.wheel(label, c.moved(side * 3.67 * I, v * I, -0.08 * I), 0, 0, 0.92 * I, 0.33 * I, finish="cream", sweep=-2.6)      # its rim up for more
	for u, v in ((-2.9, -2.72), (2.9, -2.72)):      # the feet it stands on, down to the centre display's top
		m.box("fixed", f"case.foot.{u}", back(u, v - 0.35, 1.6), np.array([0.7, 0.45, 0.55]) * I, "black", bevel=3)


FIRES = {"left": (("fire_bay", "BAY"), ("fire_left", "L ENG")), "right": (("fire_right", "R ENG"), ("fire_auxiliary", "APU"))}      # from port; the starboard pair's labels are the museum jet's, the port pair's guessed to mirror them


def fires(m):
	# A pair of fire lights a side in a grey housing on the shield's lip, each a dark lens behind a red cage of four panes: pressed, it arms that bottle.
	# The museum's jet has them there; mit-slides p. 3 shows none, nor where an in-service jet has them instead
	for side, word in SIDES:
		out = unit((0.98, 0.0, 0.2))
		across = np.array([0, 1.0, 0])
		f = kit.Face(np.array([140.6, side * 6.2, 43.45]) * I, across, np.cross(out, across))
		f = f if f.up[2] > 0 else kit.Face(f.middle, -f.across, -f.up)
		f = f if f.normal[0] > 0 else kit.Face(f.middle, -f.across, f.up)
		m.solid("fixed", f"fire.housing.{word}", f, kit.rounded(np.array([(1.45, -0.62), (1.45, 0.62), (-1.45, 0.62), (-1.45, -0.62)]) * I, 5), -2.7 * I, 0, "grey", 2.0, foot=True)
		m.solid("fixed", f"fire.lug.{word}", f, shifted(kit.rectangle(0.5 * I, 0.75 * I, 3), -side * 1.6 * I, -0.05 * I), -2.7 * I, -0.25 * I, "cream", 1.5, foot=True)
		for (name, words), u in zip(FIRES[word], (-0.62, 0.62)):
			g = m.key(name, f, u * I, 0, size=1.0 * I, tall=0.86 * I, rim=1.0, proud=0.16 * I, travel=1.6, finish="window", well="red", lit="red")
			for a, b in ((-0.245, 0.15), (0.245, 0.15), (-0.245, -0.215), (0.245, -0.215)):      # a word in each pane, dark until it lights
				m.text("FIRE", g, a * I, b * I, 0.1 * I, name, group="stencil", lamp=name, colour="white", out=0.16 * I + 0.1)
			top = g.moved(0, 0, 0.16 * I)
			for k, (w, h, x, y) in enumerate(((1.04, 0.07, 0, 0.44), (1.04, 0.07, 0, -0.44), (0.07, 0.9, -0.5, 0), (0.07, 0.9, 0.5, 0), (1.0, 0.05, 0, 0), (0.05, 0.86, 0, 0))):
				m.solid(name, f"fire.cage.{name}.{k}", top, shifted(kit.rectangle(w * I, h * I), x * I, y * I), -1.0 if k < 4 else 2.4, 3.6, "red", 0.4)
			m.solid(name, f"fire.label.{name}", top, shifted(kit.rectangle(0.72 * I, 0.2 * I, 1.5), 0, 0.37 * I), 3.4, 4.3, "white", 0.3)      # a white label over its upper bar (the museum's jet)
			m.painted(words, top, 0, 0.37 * I, 0.12 * I, name, "ink", 4.38)
		stem = np.array([[137.2, side * 6.2, 43.0], [139.0, side * 6.2, 43.2]]) * I      # a bracket back to the lip
		m.box("fixed", f"fire.arm.{word}", stem.mean(0), np.array([1.2, 0.8, 0.12]) * I, "grey", bevel=1.5)


# --- the pedestal's body ------------------------------------------------------------------------------
def pedestal(m):
	p = panels.face(panels.FACTS["pedestal"])
	foot, crest = p.at(0, -5.6 * I, -0.5 * I) / I, p.at(0, 5.9 * I, -0.5 * I) / I
	f0 = place.FLOOR
	for side, word in SIDES:
		h = side * 4.48
		quad(m, f"pedestal.side.{word}", [(crest[0], h, crest[2]), (foot[0], h, foot[2]), (145.0, h, f0), (128.0, h, f0), (128.0, h, crest[2])], "panel", (138, side * 20, 16))
	quad(m, "pedestal.front", [(foot[0], -4.5, foot[2]), (foot[0], 4.5, foot[2]), (145.0, 4.5, f0), (145.0, -4.5, f0)], "panel", (170, 0, 14))
	quad(m, "pedestal.shelf", [(crest[0], -4.5, crest[2]), (crest[0], 4.5, crest[2]), (134.0, 4.5, crest[2]), (134.0, -4.5, crest[2])], "panel", (140, 0, 60))
	corners(m, "pedestal", p, 4.5, -5.6, 5.9, 0.5)
	# the pedals' handle, white, at the port side of its foot
	g = p.moved(-3.0 * I, -5.05 * I)
	node = m.control("pedal_release", g.middle, "slide", g.normal, [[0, 0], [1, 22]], positions=2, rest=0, grip=(g.at(0, 0, 12), 14))
	m.solid(node, "pedal.release", g, kit.rounded(np.array([(0.85, -0.32), (0.85, 0.2), (0.6, 0.36), (-0.6, 0.36), (-0.85, 0.2), (-0.85, -0.32)]) * I, 3), 4, 0.6 * I, "white", 2.0, foot=True)
	m.tube(node, "pedal.release.stem", [g.at(0, 0, -20), g.at(0, 0, 5)], 4, "metal", columns=12)
	m.text("PEDALS", g, 1.7 * I, 0, 0.1 * I)


def build(m):
	displays(m)
	shield(m)
	headup(m)
	housing(m)
	fires(m)
	pedestal(m)
