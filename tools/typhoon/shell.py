# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What closes the cockpit round the pilot: the windscreen's arch and the canopy's frame from inside, the sills, the walls,
# floor and pedestal, the wells the feet work in, and what stands behind the seat. The arch, sills and pedestal are read
# off cRIAT2010 and cTribp; the canopy's rails, the shelf across its rear and what stands behind the seat are measured on
# dvids7636961 and dvids8848256, both with the canopy open; the walls below the sills and the floor are guessed. Nothing
# reaches the exterior's skin: every shell is laid a set way inside it. Working frame, millimetres. numpy only.
import numpy as np

import airframe as A
import exterior as X
import fittings
import front
import kit
import panels
import rig
import seat

SIDES = ((1, "right"), (-1, "left"))
FRAME = seat.Frame((0, 0, 0), 0)
REAR = 6106.0      # the deck's end, behind the last of the canopy's glass
FLOOR, DECK = -45.0, 620.0      # guessed: a heel's height under the seat's foot, and the shelf behind the seat
EYE = np.array(A.LAYOUT["pilot"]["eye"], float)
# the canopy's side rails, by station, from its foot: how far under it they reach, and how high their inner edge stands
UNDER = A.curved([[3722, -52], [3773, -53], [3830, -55], [3976, -47], [4177, -45], [4378, -42], [4579, -37], [4790, -33], [4850, -44], [4916, -43], [5106, -37], [5317, -30], [5530, -22], [5628, -20]])
OVER = A.curved([[3722, 104], [3745, 128], [3797, 134], [4169, 138], [4288, 126], [4467, 132], [4691, 139], [4784, 158], [4875, 184], [5083, 191], [5287, 210], [5394, 215], [5494, 229], [5628, 246]])
INNER = A.curved([[3722, 404], [3964, 402], [4202, 396], [4569, 390], [4693, 386], [4875, 368], [5083, 345], [5287, 312], [5494, 262], [5628, 222]])      # their inner face, out from the middle, at its top
LOWER = A.curved([[3722, 410], [3905, 398], [4163, 384], [4370, 376], [4600, 371], [4875, 358], [5083, 340], [5287, 318], [5494, 296], [5628, 280]])      # and at its foot
TRAY = A.curved([[4900, 730], [5000, 745], [5100, 757], [5175, 765], [5300, 771], [5500, 776], [5800, 778]])      # the shelf across the canopy's rear, by station


under = X.under


def within(s):
	# How far out the deck behind the seat reaches, clear of the canopy's rails as they close beside it
	z = foot(s)[1]
	t = (DECK - z - UNDER(s)) / (OVER(s) - UNDER(s))
	return LOWER(s) + (INNER(s) - LOWER(s)) * t - 9


def foot(s):
	p = X.on_spine(np.asarray(s, float), np.ones_like(np.asarray(s, float)))
	return p[..., 1], p[..., 2]


def half(stations, heights, inside=14.0):
	# The body's inner half width at heights below the canopy's foot
	out = []
	for ring, z in zip(A.fore(np.asarray(stations, float)), np.broadcast_to(heights, (len(stations), np.shape(heights)[-1]))):
		y, h = ring[:, 1], ring[:, 2]
		o = np.argsort(h)
		out.append(np.interp(z, h[o], np.abs(y[o])) - inside)
	return np.array(out)


# --- the arch ----------------------------------------------------------------------
def arch(m):
	# The windscreen's arch from inside: a black frame, close bolts round its aft face, a bracket at its top
	share = np.linspace(0, 1, 49)
	at = X.ARCH(share)
	rows = [(at - 2, 5), (at - 2, 40), (at - 8, 44), (at - 40, 42), (at - 50, 34), (at - 52, 5)]
	ring = np.array([under(s, share, d) for s, d in rows])
	m.pair("fixed", "arch", ring, "arch", inside=(3560, 0, 3000), smooth=False)
	line = under(at - 2, share, 21)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	count = int(step[-1] / 30)
	for side, word in SIDES:
		for k in range(count):
			t = np.interp((k + 0.5) * step[-1] / count, step, share)
			p, q = under(X.ARCH(t) - 2, t, 21), under(X.ARCH(t + 0.004) - 2, min(t + 0.004, 1), 21)
			inward = under(X.ARCH(t) - 2, t, 30) - p
			along = q - p
			turn = kit.Face(p * [1, side, 1], along * [1, side, 1], inward * [1, side, 1])
			if turn.normal[0] < 0:
				turn = kit.Face(turn.middle, -turn.across, turn.up)
			m.turned("fixed", f"arch.bolt.{word}.{k}", turn, 0, 0, [(5.4, -0.5), (5.4, 1.4), (3.6, 2.6)], "steel_dark", 8, smooth=False)
	# the bracket at the top: a dished plate with a hole through it, hanging aft and down
	top = under(np.array(X.ARCH(0.0) - 6), np.array(0.0), 44)
	face = kit.Face(top + [2, 0, -12], (0, 1, 0), (-0.35, 0, 1))
	plate = kit.rounded([(26, -18), (44, 16), (-44, 16), (-26, -18)], 8)
	outer, inner = front.star(plate, kit.circle(7, 16))
	m.frame("fixed", "arch.bracket", face, outer, inner, -9, 3, "arch", -9, 1.4)
	m.turned("fixed", "arch.bracket.eye", face, 0, 0, [(11, 2), (11, 5), (7.6, 5), (7.6, -6)], "steel_dark", 18, smooth=False)
	# at each foot, the canopy's lug: a round eye before a drum, on a plate over the sill's front
	for side, word in SIDES:
		eye = np.array([3694.0, side * 412, 557])      # in line with the canopy's socket
		z = eye[2] - 24
		m.tube("fixed", f"arch.drum.{word}", [eye - [58, 0, -6], eye - [10, 0, 0]], [30, 32], "arch", columns=26)
		f = kit.Face(eye - [10, 0, 0], (0, 1, 0), (0, 0, 1))
		block, hole = front.star(kit.rounded([(28, -30), (28, 14), (14, 30), (-14, 30), (-28, 14), (-28, -30)], 9), kit.circle(10.5, 20))
		m.frame("fixed", f"arch.lug.{word}", f, block, hole, -2, 16, "arch", 1, 1.6, "metal")
		m.turned("fixed", f"arch.lug.ring.{word}", f, 0, 0, [(15.5, 15), (15.5, 18), (10.6, 18), (10.6, 4)], "metal", 22, smooth=False)
		m.flat("fixed", f"arch.lug.back.{word}", f, kit.circle(10.6, 20), 2, "dark")
		m.box("fixed", f"arch.foot.{word}", (3666, side * 418, z - 8), (44, 48, 14), "arch", bevel=3)


# --- sills --------------------------------------------------------------------------
def sills(m):
	# A flat dark ledge each side, sunk below the skin's edge as deep as the canopy's rail reaches, its inner edge turned
	# down; ahead of the arch the same rail runs on to the keypad, level with the skin
	s = np.concatenate([np.linspace(3690, 4400, 9), np.linspace(4500, 4780, 4), [4830, 4870], np.linspace(4950, 5628, 8)])
	y, z = foot(s)
	deep, last = UNDER(s) - 8, np.maximum(LOWER(s) - 7, y - 100)
	rows = np.stack([np.stack([s, a, b], -1) for a, b in ((y + 4, z - 5.5), (y - 5, z - 6), (y - 5, z + 3), (y - 8, z + 3), (y - 9, z + deep + 3), (y - 13, z + deep), (last + 10, z + deep), (last + 2, z + deep - 4), (last, z + deep - 10), (last, z + deep - 30), (last + 6, z + deep - 34), (y - 40, z + deep - 34))], 1)
	m.pair("fixed", "sill", rows, lambda i, j: "black" if j < 4 or j > 7 else "sill", inside=(4400, 440, 510), smooth=False)
	for side, word in SIDES:
		m.cap("fixed", f"sill.end.{word}", rows[0][4:] * [1, side, 1], "black", rows[1][4:].mean(0) * [1, side, 1])
	s = np.linspace(3470, 3690, 5)
	y, z = foot(s)
	reach = np.interp(s, (3470, 3690), (62, 75))      # its inner face, clear of the jettison key as cRIAT2010 has it from beside the seat
	rail = np.array([[(a, *q) for q in [(b - 9, c - 60), (b - 9, c + 6), (b - 30, c + 3), (b - w + 14, c + 1), (b - w + 2, c - 8), (b - w, c - 62), (b - w + 12, c - 70)]] for a, b, c, w in zip(s, y, z, reach)])
	m.pair("fixed", "rail", rail, "black", inside=(3560, 430, 520), smooth=False)
	for side, word in SIDES:
		m.cap("fixed", f"rail.end.{word}", rail[0] * [1, side, 1], "black", rail[1].mean(0) * [1, side, 1])
		m.cap("fixed", f"rail.end.aft.{word}", rail[-1] * [1, side, 1], "black", rail[-2].mean(0) * [1, side, 1])
		for k, a in enumerate(np.linspace(3720, 4980, 15)):
			b, c = foot(a)
			m.screw("fixed", f"sill.screw.{word}.{k}", kit.Face((a, side * (b - 24), c + float(UNDER(a)) - 8), (0, 1, 0), (-1, 0, 0)), 0, 0, 3.6, "steel_dark")
	# the emergency undercarriage handle at the port rail's front: a black barrel with a red band, its end block and white wheel
	f = kit.Face((3536, -366, 560), (0.16, 0.98, 0.0), (-0.52, 0.085, 0.85))
	back = f.normal
	node = m.control("emergency_gear_handle", f.middle, "slide", back, [[0, 0], [1, 60]], positions=2, grip=(f.at(0, 0, 8), 17))
	m.tube(node, "gear.handle.barrel", [f.at(0, 0, -76), f.at(0, 0, -30)], [13, 13], "black", columns=22)
	m.tube(node, "gear.handle.band", [f.at(0, 0, -30), f.at(0, 0, -16)], [13.6, 13.6], "red", columns=22)
	m.solid(node, "gear.handle.block", f, kit.rounded([(18, -18), (18, 18), (-18, 18), (-18, -18)], 5), -16, 8, "black", 2.5, foot=True)
	m.mark([kit.circle(12, 25, 0)[list(range(25)) + [0]]] + [np.array([(np.cos(a) * 3, np.sin(a) * 3), (np.cos(a) * 12, np.sin(a) * 12)]) for a in np.arange(12) * np.pi / 6], f.moved(0, 0, 8), 3.4, node)
	m.box("fixed", "gear.handle.mount", f.at(0, 0, -62), (20, 20, 16), "black", np.array([f.across, f.up, f.normal]), bevel=4)


# --- the canopy's frame ---------------------------------------------------------------
def canopy(m):
	hinge = m.joint("canopy", X.PIVOT, None, "rotate", (0, 1, 0), "cockpit.canopy", rig.eased(X.OPENED))
	m.controls["canopy"] = {"flown": True}
	share = np.linspace(0, 1, 49)
	at = X.ARCH(share)
	ring = np.array([under(s, share, d) for s, d in ((at + 10, 6), (at + 10, 17), (at + 7.5, 19), (at + 7.5, 22), (at + 10, 24), (at + 10, 29), (at + 7.5, 31), (at + 7.5, 34), (at + 10, 36), (at + 10, 42), (at + 16, 47), (at + 38, 45), (at + 46, 36), (at + 48, 5))])
	m.pair(hinge, "canopy.arch", ring, "arch", inside=(3640, 0, 3000), smooth=False)
	# the rubber seal between it and the windscreen's arch, outboard of that one's bolts: no daylight passes the joint
	seal = np.array([under(s, share, d) for s, d in ((at + 10.5, 6.5), (at + 1, 7), (at - 1.4, 9), (at - 1.4, 12), (at + 1, 14.5), (at + 10.5, 15))])
	m.pair(hinge, "canopy.seal", seal, "black", inside=(3640, 0, 3000))
	rails(m, hinge)
	# behind the glass: the grey cover over the hinge's works
	s = np.concatenate([np.linspace(5560, 6085, 11), [6093, float(X.REAR(0.0)) - 1]])
	edge = np.minimum(X.PANE(s), 0.985)
	last = np.maximum(X.BOUND(s) - 0.06, edge + 0.02)
	heel = np.array([under(s, edge + (last - edge) * t, d) for t, d in ((0, 4), (0.03, 12), (0.5, 14), (1.0, 12))])
	m.pair(hinge, "canopy.heel", heel.transpose(1, 0, 2), "wall", inside=(5700, 900, 1400), smooth=False)
	# three mirrors round the top, and a long handle low on each side
	for word, middle, wide, tall in (("middle", (3662, 0, 1150), 188, 54), ("right", (3676, 248, 1056), 184, 46), ("left", (3676, -248, 1056), 184, 46)):
		p = np.array(middle, float)
		across = np.array([0.0, 1, 0]) if not p[1] else np.array([0.0, abs(p[1]), -np.sign(p[1]) * 0.76 * abs(p[1])])
		look = EYE - p
		look /= np.linalg.norm(look)
		back = np.array([1.0, 0, 0.12])      # it looks aft past the pilot's head
		normal = look + back / np.linalg.norm(back)
		up = np.cross(normal, across)
		f = kit.Face(p, across, up)
		if f.normal @ look < 0:
			f = kit.Face(p, -across, up)
		case, glass = kit.rectangle(wide, tall, tall * 0.42, 5), kit.rectangle(wide - 9, tall - 9, tall * 0.33, 5)
		m.solid(hinge, f"mirror.{word}", f, case, -16, 0, "arch", 2.0, foot=True)
		m.flat(hinge, f"mirror.glass.{word}", f, glass, 0.4, "metal")
		v = float(X.share_at(3650.0, out=abs(p[1]))) if p[1] else 0.0
		side = np.sign(p[1]) or 1
		m.tube(hinge, f"mirror.stem.{word}", [f.at(0, 0, -14), under(X.ARCH(v) + 28, np.array(v), np.array(40.0)) * [1, side, 1]], [8, 8], "arch", columns=12)
		m.mirrors.append({"at": f.at(0, 0, 0.6), "normal": f.normal, "right": f.across, "up": f.up, "size": [wide - 9, tall - 9], "outline": glass, "joint": hinge})
	for side, word in SIDES:
		grab = [under(X.ARCH(v) + o, np.array(v), np.array(d)) * [1, side, 1] for v, o, d in ((0.575, 34, 36), (0.58, 52, 48), (0.60, 78, 54), (0.64, 104, 55), (0.72, 113, 53), (0.80, 115, 50), (0.845, 113, 47), (0.868, 108, 44))]
		m.tube(hinge, f"canopy.grab.{word}", fittings.smooth(np.array(grab), 30, closed=False), 6.5, "arch", columns=14)
	beam(m, hinge)


def rails(m, hinge):
	# The canopy's side rails: a black box along each side that closes onto the sill, two seals along its underside, its
	# inner wall bolted on, and at its front the socket that meets the arch's lug
	s = np.array([3722, 3729, 3740, 3755, 3775, 3800, 3830, 3900, 3976, 4080, 4177, 4230, 4288, 4378, 4467, 4587, 4691, 4745, 4790, 4820, 4850, 4884, 4950, 5030, 5106, 5200, 5287, 5394, 5494, 5560, 5628], float)
	y, z = foot(s)
	low, top, a, b = z + UNDER(s), z + OVER(s), INNER(s), LOWER(s)
	glass = X.PANE(np.maximum(s, 3790))
	level = X.on_spine(s, glass)[:, 2]
	place = lambda out, up: np.stack([s, out, up], -1)
	def beside(up, d):      # against the glass at a height
		return under(s, np.array([float(X.share_at(q, h)) for q, h in zip(s, up)]), d)
	crest = np.maximum(top, level + 14)
	shoulder = beside(crest - 9, 9)
	middle = (b + y) / 2 - 6
	rows = [under(s, glass, 5), beside((level + crest) / 2, 8), shoulder, place(np.maximum(shoulder[:, 1] - 9, a + 6), crest), place(a + 7, crest), place(a, crest - 7), place(b, low + 8), place(b + 7, low)]
	for k in (-13, 13):      # the seals
		rows += [place(middle + k - 5, low), place(middle + k - 3, low - 4), place(middle + k + 3, low - 4), place(middle + k + 5, low)]
	rows += [place(y - 19, low), place(y - 13, low + 6), place(y - 13, z - 4), under(s, np.ones_like(s), 4)]
	rows = np.array(rows).transpose(1, 0, 2)
	m.pair(hinge, "canopy.rail", rows, lambda i, j: "sill" if j < 6 and s[i] < 4760 else "black", inside=(4400, 420, 610), smooth=False)
	for side, word in SIDES:
		w = np.array([1, side, 1])
		for row, name, way in ((rows[0], "front", 1), (rows[-1], "aft", -2)):
			m.cap(hinge, f"canopy.rail.{name}.{word}", row * w, "black", rows[way].mean(0) * w)
		f = kit.Face((3721.5, side * 412, 557), (0, side, 0), (0, 0, 1))
		if f.normal[0] > 0:
			f = kit.Face(f.middle, -f.across, f.up)
		m.turned(hinge, f"canopy.socket.{word}", f, 0, 0, [(19, -0.5), (19, 3), (17, 4.5), (11.5, 4.5), (10.5, 3)], "metal", 24, smooth=False)
		m.flat(hinge, f"canopy.socket.hole.{word}", f, kit.circle(10.6, 24), 3.1, "dark")
		m.box(hinge, f"canopy.lip.{word}", (3724, side * 488, 520), (6, 20, 14), "black", bevel=3)
		for k, a_ in enumerate((3778, 3890, 3985, 4110, 4210, 4400, 4590)):      # the inner wall's bolts
			p, q = np.array([a_, float(INNER(a_)), float(foot(a_)[1]) + 62]), np.array([a_, float(LOWER(a_)), float(foot(a_)[1]) + float(UNDER(a_)) + 8])
			p = q + (p - q) * (0.34 if k % 2 else 0.52)
			face = kit.Face(p * w, (1, 0, 0), (0, side * (float(INNER(a_)) - float(LOWER(a_))), 170))
			if face.normal[1] * side > 0:
				face = kit.Face(face.middle, -face.across, face.up)
			m.turned(hinge, f"canopy.rail.bolt.{word}.{k}", face, 0, 0, [(6, -1.5), (6, 1.8), (4, 3)], "steel", 10, smooth=False)
		for k, a_ in enumerate((4166, 4470)):      # the clips over its upper edge, where the glass's seal is joined
			p = np.array([a_, float(INNER(a_)) + 12, float(foot(a_)[1]) + float(OVER(a_)) - 8])
			m.box(hinge, f"canopy.clip.{word}.{k}", p * w, (9, 16, 13), "steel_dark", bevel=3)
		under_ = kit.Face((3765, side * 452, float(foot(3765.0)[1] + UNDER(3765.0))), (1, 0, 0), (0, side, 0))
		if under_.normal[2] > 0:
			under_ = kit.Face(under_.middle, -under_.across, under_.up)
		m.turned(hinge, f"canopy.rail.hole.{word}", under_, 0, 0, [(17, -0.5), (17, 2.5), (14, 3.5), (12, 1)], "black", 18, smooth=False)
		m.flat(hinge, f"canopy.rail.hole.back.{word}", under_, kit.circle(12.2, 18), 1.1, "dark")
	# the blue label on the port rail behind the glass, and the hook on the starboard one
	spot = np.array([float(v) for v in under(np.array(5118.0), np.array(float(X.share_at(5118.0, 757.0))), np.array(9.0))]) * [1, -1, 1]
	face = kit.Face(spot, (1, 0, 0), (0, 0.5, 1))
	if face.normal[1] > 0:
		face = kit.Face(face.middle, -face.across, face.up)
	m.solid(hinge, "canopy.label", face, kit.rectangle(72, 27, 2), -8, 1.5, "strap", 0)
	m.tube(hinge, "canopy.hook", fittings.smooth(np.array([(4914, 321, 722), (4896, 325, 736), (4884, 326, 758), (4882, 325, 790), (4876, 324, 822), (4866, 324, 832), (4857, 324, 826)], float), 18, closed=False), 7, "black", columns=10)


def beam(m, hinge):
	# Across the canopy's rear: the shelf between the rails with a tube under its front edge, the hood on it, and what
	# stands behind that. What lies under the shelf is guessed
	s = np.array([4900, 4950, 5000, 5100, 5175, 5300, 5400, 5500, 5600, 5700, 5790], float)
	h = TRAY(s)
	skin = np.array([float(X.on_spine(np.array(a), np.array(float(X.share_at(a, b))))[1]) for a, b in zip(s, h)]) - 15
	wide = np.minimum(np.where(s < 5628, INNER(np.minimum(s, 5628)) + 4, 1e9), skin)
	edge = np.stack([s, wide, h], -1)
	q = np.stack([edge * [1, k, 1] for k in np.linspace(1, -1, 7)], 1)
	drop = q[0] - [0, 0, 15]
	m.loft(hinge, "canopy.shelf", q, "black", inside=(5300, 0, -900), smooth=False)
	m.loft(hinge, "canopy.shelf.under", q - [0, 0, 6], "black", inside=(5300, 0, 3000), smooth=False)
	m.loft(hinge, "canopy.shelf.lip", np.stack([q[0], drop]), "black", inside=(6000, 0, 720), smooth=False)
	m.loft(hinge, "canopy.shelf.back", np.stack([drop, drop + [5, 0, 0], q[0] + [5, 0, -5]]), "black", inside=(4000, 0, 720), smooth=False)
	m.loft(hinge, "canopy.shelf.end", np.stack([q[-1], q[-1] - [0, 0, 6]]), "black", facing=(1, 0, 0), smooth=False)
	m.tube(hinge, "canopy.tube", [(4918, -330, 700), (4918, 330, 700)], [12.5, 12.5], "steel_dark", columns=18)
	m.tube(hinge, "canopy.tube.collar", [(4918, 6, 700), (4918, 44, 700)], [19, 19], "metal", columns=20)
	for k, a in enumerate((-318, -150, -20, 70, 190, 318)):
		m.box(hinge, f"canopy.tube.bracket.{k}", (4926, a, 712), (15, 7, 21), "black", bevel=3)
	# under it, a curved rib across and two cables (dvids8848256's canopy, read through its camera to some 40 mm)
	out = np.linspace(-330, 330, 13)
	rib = lambda aft, low: np.stack([5116 + aft + 74 * (out / 330) ** 2, out, TRAY(5116 + aft + 74 * (out / 330) ** 2) - low], -1)
	m.loft(hinge, "canopy.shelf.rib", np.array([rib(0, 5), rib(0, 34), rib(7, 40), rib(14, 34), rib(14, 5)]), "black", inside=(5123, 0, float(TRAY(5123.0)) - 18), smooth=False)
	for k, line in enumerate((((5160, -236), (5278, -214), (5390, -150), (5440, -96), (5520, -84)), ((5540, -60), (5640, -66), (5735, -92), (5780, -150), (5790, -210)))):
		m.tube(hinge, f"canopy.cable.{k}", fittings.smooth(np.array([(a, b, float(TRAY(a)) - 11) for a, b in line], float), 24, closed=False), 6, "hose", columns=8)
	# the hood: its front leaning aft, tallest to starboard, its top falling away behind
	face = np.array([(137, 728), (122, 906), (110, 922), (14, 922), (7, 908), (-40, 903), (-88, 850), (-124, 772), (-128, 728)], float)
	rings = []
	for a, rise, most, narrow in ((4905, 0, 999, 1), (4955, 14, 999, 1), (5007, 24, 999, 0.99), (5083, 24, 904, 0.97), (5126, 24, 848, 0.94), (5132, 24, 760, 0.94)):
		z_ = np.where(face[:, 1] > 800, np.minimum(face[:, 1] + rise, most), np.minimum(face[:, 1], most))
		lean = 0.24 * (z_ - 728) if a < 4950 else 0.12 * (z_ - 728) if a < 5000 else 0 * z_
		rings.append(np.stack([a + lean, face[:, 0] * narrow, np.maximum(z_, TRAY(a) - 4)], -1))
	m.loft(hinge, "canopy.hood", np.array(rings), "black", closed=True, inside=(5010, 0, 800), smooth=False)
	m.cap(hinge, "canopy.hood.front", rings[0], "black", (5010, 0, 800))
	m.cap(hinge, "canopy.hood.back", rings[-1], "black", (5010, 0, 800))
	f = kit.Face((5000, -110, 822), (1, 0, 0), (0, 0.44, 0.9))
	if f.normal[1] > 0:
		f = kit.Face(f.middle, -f.across, f.up)
	m.turned(hinge, "canopy.hood.disc", f, 0, 0, [(33, -8), (33, 3), (30, 5), (27, 4)], "steel", 26, smooth=False)
	for k, (b, c) in enumerate(((92, 770), (60, 770), (-60, 770))):
		f = kit.Face((4905 + 0.24 * (c - 728), b, c), (0, 1, 0), (0.24, 0, 1))
		if f.normal[0] > 0:
			f = kit.Face(f.middle, -f.across, f.up)
		m.turned(hinge, f"canopy.hood.bolt.{k}", f, 0, 0, [(6, -1), (6, 2), (4, 3)], "steel", 10, smooth=False)
	low = np.array([(5140, 800), (5150, 828), (5190, 846), (5250, 846), (5290, 836), (5310, 800)], float)
	side_ = [np.stack([low[:, 0], np.full(len(low), b), low[:, 1]], -1) for b in (-70, -62, 62, 70)]
	side_[0][:, 2] -= 12
	side_[3][:, 2] -= 12
	m.loft(hinge, "canopy.pack", np.array(side_), "black", smooth=False, facing=(0, 0, 1))
	m.box(hinge, "canopy.pack.foot", (5225, 0, 790), (84, 68, 26), "black", bevel=4)
	f = kit.Face((5432, 0, float(TRAY(5432.0))), (0, 1, 0), (-1, 0, 0))
	m.turned(hinge, "canopy.dome", f, 0, 0, [(46, -1), (46, 30), (34, 36), (34, 62), (30, 76), (20, 87), (0.01, 91)], "dial", 28)
	m.tube(hinge, "canopy.loop", fittings.smooth(np.array([(5846, 0, 774), (5846, 0, 822), (5846, 0, 866), (5852, 0, 884), (5880, 0, 890), (5896, 0, 880), (5906, 0, 848), (5904, 0, 812), (5890, 0, 784), (5866, 0, 768)], float), 26, closed=False), 4, "steel_dark", columns=10)


# --- walls, floor, pedestal --------------------------------------------------------------
def side_panels(m):
	return {k: panels.face(v) for k, v in panels.FACTS.items() if isinstance(v, dict)}


def quad(m, name, a, b, c, d, finish, toward=EYE, node="fixed"):
	p = np.array([a, b, c, d], float)
	kit.wall(m, node, name, p, finish, toward)


def walls(m):
	faces = side_panels(m)
	# the body's side from the canopy's foot to the floor, held inside its skin
	s = np.sort(np.append(np.linspace(2960, 4720, 23), [3691, 3697]))
	y, z = foot(s)
	z = np.where(s > 3694, z + UNDER(s) - 18, z)      # its top under the sill, where there is one
	down = np.array([0.0, 0.14, 0.3, 0.46, 0.62, 0.8, 1.0])
	heights = (z - 6)[:, None] + (FLOOR - z + 6)[:, None] * down
	wide = np.minimum(half(s, heights), 600)
	wide[:, 0] = y - 9
	side = np.stack([np.broadcast_to(s[:, None], heights.shape), wide, heights], -1)
	m.pair("fixed", "wall.side", side, "wall", inside=(3800, 2000, 300), inward=False, smooth=False)
	# below the windscreen's glass, black and studded with its bolts
	ahead = np.linspace(2960, 3664, 16)
	low = np.minimum(ahead, float(X.BEHIND(1.0)))      # its upper edge, along the glass's own, sweeps up into the arch
	share = X.SCREEN(low)
	rise = X.on_spine(low, share)[:, 2] + 0.3 * (ahead - low)
	share = np.array([min(float(a), float(X.share_at(b, c))) for a, b, c in zip(share, ahead, rise)])
	rows = np.array([under(ahead, share + (1 - share) * t, d) for t, d in ((-0.05, 3), (-0.03, 9), (0.1, 14), (0.55, 16), (1.0, 10), (1.0, 30))])
	m.pair("fixed", "wall.screen", rows.transpose(1, 0, 2), "arch", inside=(3300, 2000, 600), smooth=False)
	for sign, word in SIDES:
		for k, a in enumerate(np.linspace(3440, 3650, 8)):
			for j, t in enumerate((0.3, 0.78)):
				v = float(X.SCREEN(min(a, 3520)))
				p, q, r = (under(np.array(a + da), np.array(v + (1 - v) * (t + dt)), np.array(16.0)) * [1, sign, 1] for da, dt in ((0, 0), (-10, 0), (0, -0.05)))
				face = kit.Face(p, q - p, r - p)
				if face.normal[1] * sign > 0:
					face = kit.Face(p, p - q, r - p)
				m.turned("fixed", f"wall.bolt.{word}.{k}.{j}", face, 0, 0, [(6.5, -0.5), (6.5, 3), (4.4, 4.4)], "steel_dark", 6, smooth=False)
	# the floor, and the bulkheads before the feet and behind the seat
	floor = side[:, -1]
	m.loft("fixed", "floor", np.stack([floor, floor * [1, -1, 1]], 1), "floor", inside=(3800, 0, -400), smooth=False)
	fronts = np.vstack([side[0, :], side[0, ::-1] * [1, -1, 1]])
	m.cap("fixed", "bulkhead.front", fronts, "wall", (2000, 0, 300), middle=(2960, 0, 200))
	back = np.array([(4720, wide[-1, k], heights[-1, k]) for k in range(len(down))])
	lean = lambda p: p - np.array([1, 0, 0]) * (DECK - p[..., 2:3]) * 0.306
	w, ledge = float(within(4720.0)), float(z[-1] + UNDER(4720.0)) - 12      # its corners cut round the sills
	back = np.vstack([[4720, w, DECK], [4720, w, ledge], [4720, y[-1] - 11, ledge], back[back[:, 2] < ledge - 5]])
	b = np.vstack([back, back[::-1] * [1, -1, 1]])
	m.cap("fixed", "bulkhead.rear", lean(b), "wall", (6000, 0, 300), middle=lean(np.array([4720.0, 0, 300])))
	# the feet's wells: outer walls from the quarter panels forward, ribbed, and a dark ceiling under the displays
	for sign, word in SIDES:
		q = faces[f"{word}_quarter"]
		u = 66 if sign < 0 else -12
		top, low = q.at(u, 12, -14), q.at(u, -262, -14)
		ahead = lambda k: (top + (np.array([2960, top[1], 560]) - top) * k, low + (np.array([2960, low[1], FLOOR]) - low) * k)
		plate = np.array([ahead(k) for k in np.linspace(0, 1, 9)])
		m.loft("fixed", f"well.wall.{word}", plate, "wall", inside=(3200, sign * 900, 300), smooth=False)
		quad(m, f"well.wall.low.{word}", low, (low[0] + 20, low[1], FLOOR), (2960, low[1], FLOOR), (2960, low[1], FLOOR + 1), "wall", (3400, 0, 300))
		for k, a in enumerate((0.14, 0.38, 0.62, 0.86)):      # stiffeners, each a shallow channel laid up the wall
			head_, foot_ = ahead(a)
			ends = [head_ + (foot_ - head_) * j for j in (0.06, 0.94)]
			rib = np.array([[p + [d, -sign * h, 0] for d, h in ((13, -2), (8, 9), (-8, 9), (-13, -2))] for p in ends])
			m.loft("fixed", f"well.rib.{word}.{k}", rib, "wall", inside=tuple(ends[0] * 0.5 + ends[1] * 0.5 + [0, sign * 60, 0]), smooth=False)
			for j, row in enumerate(rib):
				m.cap("fixed", f"well.rib.end.{word}.{k}.{j}", row, "wall", ends[1 - j])
		quad(m, f"well.ceiling.{word}", (3376, sign * 86, 548), (3376, sign * 340, 548), (2960, sign * 340, 560), (2960, sign * 86, 560), "dark", (3400, sign * 200, 100))
		# from the sheet's end back to the panels beside it, and from their feet to the quarter panels' heads
		if sign < 0:
			k = faces["keypad"]
			a, b, c, d, e = k.at(87, 236, -8), k.at(87, -8, -8), k.at(-4, -8, -8), k.at(-6, 160, -8), k.at(77, 243, -8)
		else:
			k = faces["tactical"]
			a, b, c, d, e = k.at(2, 204, -8), k.at(2, 48, -8), k.at(72, 48, -8), k.at(76, 122, -8), k.at(38, 204, -8)
		sheet = np.array([3392.0, sign * 330, 0])
		quad(m, f"side.wall.{word}", a, b, sheet + [0, 0, b[2] - 8], sheet + [-26, 0, 806 if sign < 0 else 768], "black", (3700, 0, 700))
		quad(m, f"side.shelf.{word}", b, c, (3500, sign * 440, 560), q.at(u, 14, -4), "black", (3700, 0, 900))
		quad(m, f"side.fill.{word}", sheet + [0, 0, b[2] - 8], b, q.at(u, 14, -4), (3400, sign * 330, 540), "black", (3700, 0, 700))
		y1, z1 = front.frame_line(np.array([3430.0]))
		quad(m, f"side.back.{word}", a - [30, 0, 0], e - [30, 0, 0], d - [30, 0, 0], sheet + [-26, 0, 690], "black", (2500, sign * 900, 1300))
		quad(m, f"side.outer.{word}", d, c, (3500, sign * 440, 560), (3440, sign * float(y1[0]), float(z1[0])), "black", (4000, 0, 900))


def consoles(m):
	# The consoles' sides down to the floor, their fronts and the shelves behind them
	for sign, word in SIDES:
		f = faces_of(f"{word}_console")
		edge = [(q[0], q[1]) for q in ([(86, 200), (88, 60), (83, -150), (84, -250), (80, -430)] if sign < 0 else [(-104, 215), (-108, 110), (-108, 40), (-101, -50), (-94, -119), (-84, -250), (-82, -430)])]
		top = np.array([f.at(u, v, -13) for u, v in edge])
		rear = np.array([4640.0, top[-1, 1], top[-1, 2]])
		top = np.vstack([top, rear])
		low = np.stack([top[:, 0], top[:, 1] + sign * 6, np.full(len(top), FLOOR)], -1)
		m.loft("fixed", f"console.side.{word}", np.stack([top, low], 1), "wall", inside=(3900, sign * 900, 100), smooth=False)
		quad(m, f"console.front.{word}", top[0], low[0], low[0] + [0, sign * 280, 0], top[0] + [0, sign * 280, 0], "wall", (2900, sign * 300, 200))
		quad(m, f"console.shelf.{word}", top[-2], top[-1], top[-1] + [0, sign * 280, 0], top[-2] + [0, sign * 280, 0], "black", (4300, 0, 1200))
		m.box("fixed", f"console.box.{word}", (4270, sign * 430, top[-1, 2] + 34), (110, 90, 34), "wall", bevel=5)
		m.box("fixed", f"console.pack.{word}", (4470, sign * 420, top[-1, 2] + 50), (60, 80, 50), "black", bevel=8)
	# the black handle outlined in yellow and black under the sill, outboard of the throttles' aft end, on its dark box: its aft end cast
	# from cRIAT2010 onto the wall, its length off cTribp, its lean between the two
	f = kit.Face((3853, -533, 445), (1, 0, 0.27), (0.0, -0.7, 0.7))
	m.box("fixed", "canopy.handle.box", (3850, -555, 402), (40, 13, 36), "black", np.eye(3), bevel=2)
	if f.normal[1] < 0:
		f = kit.Face(f.middle, -f.across, f.up)
	ahead = float(np.sign(f.at(-1, 0, 0)[0] - f.at(1, 0, 0)[0]))     # which way along it lies forward
	m.solid("fixed", "canopy.handle.plate", f, kit.rectangle(92, 34, 5), -24, 0, "black", 1.5, foot=True)
	m.solid("fixed", "canopy.handle.lug", f, kit.rounded([(ahead * x, y) for x, y in ((43, -15), (68, -10), (72, 0), (66, 9), (43, 11))], 5), -24, -3, "black", 1.5, foot=True)
	m.screw("fixed", "canopy.handle.screw", f, ahead * 60, 0, 4.5, "steel", -3)
	a, b = front.star(kit.rectangle(88, 30, 4), kit.rectangle(72, 14, 4))
	ring = np.array([f.ring(a, 0.5), f.ring(b, 0.5)])
	m.loft("fixed", "canopy.handle.stripe", ring, "yellow", closed=True, inside=f.at(0, 0, -300), smooth=False)
	node = m.control("canopy_jettison", f.middle, "slide", f.normal, [[0, 0], [1, 40]], positions=2, grip=(f.at(0, 0, 18), 16))
	m.tube(node, "canopy.handle.bar", fittings.smooth(f.at(np.array([-31, -29, -18, 18, 29, 31]), 0, np.array([2, 13, 18, 18, 13, 2])), 24, closed=False), 5.5, "black", columns=12)
	for k in range(6):
		m.solid("fixed", f"canopy.handle.black.{k}", f, kit.rectangle(7.2, 8) + [-37 + k * 14.6, 11], 0.4, 0.9, "black", 0)
		m.solid("fixed", f"canopy.handle.black.low.{k}", f, kit.rectangle(7.2, 8) + [-33.5 + k * 14.6, -11], 0.4, 0.9, "black", 0)


def faces_of(name):
	return panels.face(panels.FACTS[name])


def pedestal(m):
	# Under its panel: a level deck for the stick, its aft corners cut back, its sides down to the floor
	deck = 330.0
	plan = lambda back, w, cut: np.array([(2965, -w), (back - 52, -w), (back, -cut), (back, cut), (back - 52, w), (2965, w)], float)
	rows = [(FLOOR - 1, 3556, 84, 42), (200, 3594, 88, 46), (deck - 4, 3634, 88, 47), (deck, 3631, 85, 45)]
	ring = np.array([np.column_stack([plan(b, w, c), np.full(6, z)]) for z, b, w, c in rows])
	m.loft("fixed", "pedestal", ring, "grey", closed=True, smooth=False)
	m.cap("fixed", "pedestal.deck", ring[-1], "grey", (3400, 0, 0))
	seat.across(m, FRAME, "fixed", "pedestal.head", [(-88, [(2965, 300), (3541, deck - 2), (3538, 339), (3436, 463), (3380, 470), (2965, 470)]), (88, [(2965, 300), (3541, deck - 2), (3538, 339), (3436, 463), (3380, 470), (2965, 470)])], "grey", smooth=False)
	for sign, word in SIDES:      # the long bolted strip on each side
		m.box("fixed", f"pedestal.strip.{word}", (3350, sign * 89, 160), (200, 2.4, 11), "grey", bevel=1)
		for k in range(8):
			face = kit.Face((3170 + k * 51, sign * 91.4, 160), (-sign, 0, 0), (0, 0, 1))
			if face.normal[1] * sign < 0:
				face = kit.Face(face.middle, -face.across, face.up)
			m.turned("fixed", f"pedestal.bolt.{word}.{k}", face, 0, 0, [(4, -0.5), (4, 1.6), (2.8, 2.6)], "steel", 8, smooth=False)
	return deck


def gear_lever(m):
	# The undercarriage lever on the port quarter panel: a grey wheel on an arm out of a round boot, up for up
	f = faces_of("left_quarter").moved(25, -138)
	m.turned("fixed", "gear.boot", f, 0, 0, [(24, -0.5), (24, 3), (21, 5), (12, 9), (10, 14)], "dial", 28)
	node = m.control("gear_handle", f.at(0, 0, 2), "rotate", -f.across, [[0, 0.42], [1, -0.42]], positions=2, rest=1, grip=(f.at(0, 0, 56), 18))
	m.tube(node, "gear.arm", [f.at(0, 0, 2), f.at(0, 0, 46)], [6, 6], "metal", columns=14)
	wheel = kit.Face(f.at(-9, 0, 56), f.up, f.normal)
	m.turned(node, "gear.wheel", wheel, 0, 0, [(12, 0), (16.5, 2), (17.5, 5), (17.5, 13), (16.5, 16), (12, 18), (6, 18), (5, 16)], "dial", 30, smooth=False)
	m.cap(node, "gear.wheel.back", wheel.ring(kit.circle(12, 30), 0), "dial", wheel.at(0, 0, 200))


def behind(m):
	# The shelf behind the seat and what stands on it: heights and stations off dvids7636961, sides off dvids8848256 and cTribp
	s = np.array([4714, 4850, 5000, 5150, 5300, 5450, 5550, 5626, 5628, 5650, 5750, 5900, 6040, REAR], float)
	wide = np.array([X.on_spine(np.array(a), np.array(X.share_at(a, DECK)))[1] for a in s]) - 14
	wide[s < 5628] = within(s[s < 5628])
	edge = np.stack([s, wide, np.full(len(s), DECK)], -1)
	drop = edge.copy()
	inside = s < 5628
	drop[inside, 2] = foot(s[inside])[1] + UNDER(s[inside]) - 46
	drop[~inside, 2] -= 12
	out = drop + np.where(inside, 40.0, 0.5)[:, None] * [0, 1, 0]      # turned out under the sills
	m.loft("fixed", "shelf", np.stack([out, drop, edge, edge * [1, 0, 1], edge * [1, -1, 1], drop * [1, -1, 1], out * [1, -1, 1]], 1), "wall", inside=(5300, 0, 0), smooth=False)
	# its sides up to the canopy's rear joint, and its end wall behind the last of the glass
	t = np.linspace(0, 1, 6)
	for side, word in SIDES:
		for part, y0, y1, top in (("inner", 240, float(wide[s == 5628][0]) + 1, DECK - 0.5), ("outer", float(wide[s == 5628][0]) - 1, 368, 571.5)):      # the plates that close the ends of the sills
			m.cap("fixed", f"shelf.corner.{part}.{word}", np.array([(5628.4, side * y, z) for y, z in ((y0, 504), (y1, 504), (y1, top), (y0, top))], float), "wall", (6000, 0, 560))
		s_ = np.array([5630, 5650, 5700, 5750, 5800, 5850, 5900, 5950, 6000, 6040, REAR], float)
		wall = np.array([under(np.full(6, a), float(X.BOUND(a)) + 0.012 + (float(X.share_at(a, DECK)) - float(X.BOUND(a)) - 0.012) * t, np.interp(t, [0, 0.15, 1], [7, 16, 14])) for a in s_])
		m.loft("fixed", f"shelf.side.{word}", wall * [1, side, 1], "wall", inside=(5850, side * 3000, 700), smooth=False)
	first, last = float(X.BOUND(REAR)) + 0.012, float(X.share_at(REAR, DECK))
	p = np.vstack([under(np.full(7, REAR), np.linspace(0.02, first - 0.02, 7), 26), under(np.full(6, REAR), first + (last - first) * t, np.interp(t, [0, 0.15, 1], [7, 16, 14]))])      # out to the very edges of the sides
	m.cap("fixed", "shelf.end", np.vstack([p, p[::-1] * [1, -1, 1]]), "wall", (7000, 0, 700))
	up = lambda a, b: kit.Face((a, b, DECK), (0, 1, 0), (-1, 0, 0))
	for k, (a, b) in enumerate(((5010, -235), (5010, 235))):      # a bolted drum either side
		f = up(a, b)
		m.turned("fixed", f"shelf.drum.{k}", f, 0, 0, [(66, -1), (66, 10), (50, 12), (50, 22), (40, 24), (40, 34), (36, 39), (22, 39), (20, 43)], "black", 36, smooth=False)
		for j in range(10):
			t = j * np.pi / 5
			m.turned("fixed", f"shelf.drum.bolt.{k}.{j}", f, 58 * np.cos(t), 58 * np.sin(t), [(4.4, 9.5), (4.4, 13), (3, 14)], "steel", 6, smooth=False)
	# the low cover ahead of the rear box, sloping aft, with a ringed pin
	line = np.array([(4858, 622), (4862, 672), (4913, 678), (4998, 667), (5093, 650), (5110, 622)], float)
	cover = np.stack([np.stack([line[:, 0], np.full(6, b), line[:, 1]], -1) for b in (150, 146, -146, -150)], 1)
	cover[:, [0, 3], 2] -= 5
	m.loft("fixed", "shelf.cover", cover, "wall", inside=(4980, 0, 630), smooth=False)
	for side, word in SIDES:
		m.cap("fixed", f"shelf.cover.{word}", cover[:, 0 if side > 0 else 3], "wall", (4980, 0, 640))
	m.box("fixed", "shelf.pin", (4998, -60, 672), (9, 5, 12), "black", bevel=2)
	m.turned("fixed", "shelf.pin.ring", kit.Face((4998, -66, 680), (1, 0, 0), (0, 0, 1)), 0, 0, [(10, -2), (10, 2), (6, 2), (6, -2)], "steel", 18, smooth=False)
	# the rear box and its plugs
	rows = np.array([[(a, b, c) for b, c in ((118, DECK - 2), (118, t - 5), (112, t), (-112, t), (-118, t - 5), (-118, DECK - 2))] for a, t in ((5175, 743), (5180, 746), (5462, 724), (5467, 720))], float)
	m.loft("fixed", "shelf.box", rows, lambda i, j: "arch" if j in (1, 2, 3) else "black", inside=(5320, 0, 660), smooth=False)
	for row, word, other in ((rows[0], "fore", 5300), (rows[-1], "aft", 5300)):
		m.cap("fixed", f"shelf.box.{word}", row, "black", (other, 0, 680))
	for k, a in enumerate(np.linspace(5196, 5446, 5)):
		for b in (-104, 104):
			m.turned("fixed", f"shelf.box.bolt.{k}.{b}", kit.Face((a, b, 746 - (a - 5180) * 0.078), (0, 1, 0), (-1, 0, 0)), 0, 0, [(4.5, -1), (4.5, 1.6), (3, 2.6)], "steel", 8, smooth=False)
	for k, b in enumerate((-70, -20, 40)):
		m.tube("fixed", f"shelf.box.plug.{k}", [(5178, b, 690), (5150, b, 690), (5132, b, 689), (5120, b, 682)], [11, 11, 8, 8], "steel" if k == 0 else "hose", columns=14)
		m.tube("fixed", f"shelf.box.lead.{k}", fittings.smooth(np.array([(5464, b, 700), (5500, b, 704), (5545, b - 10, 694), (5590, b - 24, 660), (5610, b - 30, 612)], float), 16, closed=False), 14 - 3 * k, "hose", columns=12)
	# behind the seat to port: a bolted plate box, the bottle on it, and the tall ribbed box with its hose
	m.box("fixed", "shelf.pack.left", (4554, -300, 672), (92, 44, 62), "black", bevel=5)
	m.box("fixed", "shelf.pack.right", (4570, 300, 672), (92, 50, 50), "black", bevel=6)
	for side, word in SIDES:     # the plate each stands on, from the shelf's front edge
		m.box("fixed", f"shelf.pack.tray.{word}", (4682, side * 300, DECK - 2), (52, 34, 5), "black", bevel=1.5)
	f = kit.Face((4554, -344, 672), (1, 0, 0), (0, 0, 1))
	if f.normal[1] > 0:
		f = kit.Face(f.middle, -f.across, f.up)
	k = 1 if f.across[0] > 0 else -1
	for j, (u, v) in enumerate(((-4, 14), (4, -6), (-4, -18), (-3, -46), (-74, -44), (-20, -52), (34, -48), (-76, 40), (76, 44))):
		m.turned("fixed", f"shelf.pack.bolt.{j}", f, k * u, v, [(4.4, -1), (4.4, 1.8), (3, 2.8)], "steel", 8, smooth=False)
	m.solid("fixed", "shelf.pack.latch", f, kit.rectangle(26, 9, 4) + [k * 22, 38], -1, 3, "strap", 1, foot=True)
	m.tube("fixed", "shelf.bottle", [(4644, -300, 709), (4652, -300, 709), (4776, -300, 709), (4784, -300, 709)], [14, 22, 22, 14], "steel_dark", columns=24)
	tall = np.array([[(a, b, c) for b, c in ((-98, 706), (-98, t - 5), (-104, t), (-226, t), (-232, t - 5), (-232, 706))] for a, t in ((4682, 836), (4686, 840), (4838, 863), (4842, 858))], float)
	m.loft("fixed", "shelf.case", tall, "black", inside=(4760, -165, 760), smooth=False)
	m.cap("fixed", "shelf.case.foot", tall[[0, 0, 3, 3], [0, 5, 5, 0]], "black", (4760, -165, 760))
	for row, word in ((tall[0], "fore"), (tall[-1], "aft")):
		m.cap("fixed", f"shelf.case.{word}", row, "black", (4760, -165, 770))
	for j in range(17):
		m.box("fixed", f"shelf.case.rib.{j}", (4694 + j * 8.6, -234, 756), (2, 4, 40), "black")
	m.box("fixed", "shelf.case.stand", (4762, -165, 662), (74, 52, 46), "black", bevel=4)
	m.box("fixed", "shelf.case.post", (4851, -165, 700), (9, 46, 80), "black", bevel=3)
	m.turned("fixed", "shelf.case.eye", kit.Face((4838, -236, 722), (1, 0, 0), (0, 0, 1)), 0, 0, [(9, -5), (9, 5), (5, 5), (5, -5)], "steel", 16, smooth=False)
	m.box("fixed", "shelf.case.right", (4770, 150, 672), (70, 64, 52), "black", bevel=8)
	m.tube("fixed", "shelf.hose", fittings.smooth(np.array([(4528, -212, 690), (4532, -208, 740), (4551, -202, 773), (4598, -198, 808), (4654, -194, 843), (4709, -190, 859), (4764, -188, 868), (4815, -188, 870), (4850, -188, 856), (4864, -188, 826), (4866, -188, 780)], float), 44, closed=False), 5.5, "hose", columns=12)
	m.tube("fixed", "shelf.hose.thick", fittings.smooth(np.array([(4690, -172, 800), (4660, -186, 800), (4646, -200, 786), (4644, -210, 752), (4644, -214, 716)], float), 22, closed=False), 8, "hose", columns=12)
	for side, word in SIDES:
		m.tube("fixed", f"shelf.pipe.{word}", fittings.smooth(np.array([(4730, side * 330, DECK + 7), (4900, side * 330, DECK + 7), (5200, side * 312, DECK + 7), (5500, side * 270, DECK + 7)], float), 20, closed=False), 8, "hose", columns=10)
		f = up(5230, side * 180)
		m.turned("fixed", f"shelf.fitting.{word}", f, 0, 0, [(24, -1), (24, 6), (15, 8), (15, 24), (19, 26), (19, 32), (9, 32), (8, 27)], "strap" if side > 0 else "steel", 24, smooth=False)
	# the canopy's jack in its black sleeve, from the shelf to the canopy's own, and the hose beside it
	foot_, pin = np.array([5650.0, 0, 612]), np.array([5842.0, 0, 681])
	hinge = m.joints["canopy"]
	turn = lambda t: rig.turning(hinge["axis"], t) @ (pin - hinge["at"]) + hinge["at"]
	first = pin - foot_
	keys, slid = [], []
	for t, out in hinge["keys"]:
		v = turn(out) - foot_
		keys.append([t, round(float(np.arctan2(np.cross(first, v)[1], first @ v)), 5)])
		slid.append([t, round(float(np.linalg.norm(v) - np.linalg.norm(first)), 3)])
	length = float(np.linalg.norm(first))
	way = first / length
	jack = m.joint("canopy_jack", foot_, None, "rotate", (0, 1, 0), hinge["drive"], keys)
	rod = m.joint("canopy_jack_rod", foot_, jack, "slide", way, hinge["drive"], slid)
	m.controls["canopy_jack"] = m.controls["canopy_jack_rod"] = {"flown": True}
	m.tube(jack, "canopy.jack", [foot_ - way * 14, foot_ + way * (length - 50)], [36, 36], "black", columns=24)
	folds = np.linspace(20, length - 6, 25)
	m.tube(rod, "canopy.jack.sleeve", [foot_ + way * a for a in folds], [46 + 5 * (k % 2) for k in range(25)], "black", columns=24)
	m.box("canopy", "canopy.jack.head", pin + [0, 0, 44], (30, 46, 54), "black", bevel=6)
	m.box("fixed", "canopy.jack.foot", foot_ + [0, 0, 6], (34, 62, 20), "black", bevel=5)
	m.tube("canopy", "canopy.hose", fittings.smooth(np.array([(5628, -262, 640), (5650, -258, 560), (5700, -254, 500), (5762, -252, 440), (5790, -250, 400)], float), 18, closed=False), 6, "hose", columns=10)


def build(m):
	arch(m)
	sills(m)
	canopy(m)
	walls(m)
	consoles(m)
	gear_lever(m)
	behind(m)
	return pedestal(m)
