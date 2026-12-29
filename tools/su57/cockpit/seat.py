# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ejection seat, a K-36D-5, in a frame of its own: `aft` square to its back, `out` to starboard and `up` along its
# rails, millimetres from where a sitter's back meets the cushion. The cushion, its straps, the red handles in their
# holsters and what stands at either side are cast from georgen-509-cockpit; the back, its
# bolsters, the arm paddles and the straps over them by eye off maks2021-exhibit-cockpit, the head box off the
# techinsider photos of the seat with a dummy. Its place is off the exhibit's cushion and the two photos' red handles.
import numpy as np

from cockpit import kit
from cockpit import panels
from cockpit.fittings import bent, bolt, connector, faced, lathe, ribbed, rivets, spaced, stitches
from cockpit.forms import SIDES, Frame, across, body, oval, padded, ribbon, slab, smooth, unit

PLACE, TILT = (4300.0, 0.0, 487.0), 22.0      # the crease of the exhibit's cushion (5 cm), 28 lower: the rest's top as 2026-starboard-takeoff and 02glits-port see it, 1372 and 1378 up. The lean is guessed

RISE = 65.0      # how far it runs either way along its rails: guessed, no lower than clears the floor

LEAN = 0.14      # the way the thighs lie, 8 degrees up from level going forward
FRONT, HALF = -280.0, 206.0      # the cushion's front edge and half its width


def front(y):
	# The cushion's front edge: round corners, and a notch the handles stand in
	y = np.abs(np.asarray(y, float))
	return FRONT + 24 / (1 + (y / 22) ** 4) + 28 - np.sqrt(np.clip(28 ** 2 - np.clip(y - (HALF - 28), 0, 28) ** 2, 0, None))


def build(m, at=PLACE, tilt=TILT, wide=430.0):
	f, g = Frame(at, tilt), Frame(at, 0.0)
	half = wide / 2
	node = m.control("seat_bucket", f((0, 0, 0)), "slide", f.up, [[-1, -RISE], [0, 0], [1, RISE]], positions=None, flown=True)
	pan(m, f, g, node, half)
	lay = cushions(m, g, node)
	handles(m, g, node)
	rest = back(m, f, node, half)
	harness(m, g, node, lay, rest)
	head(m, f, node, half)
	starboard(m, g, node)
	port(m, g, node)


# --- the pan --------------------------------------------------------------------------
def pan(m, f, g, node, half):
	# Its two sides, the black tub between them and the soft guards that hang before the calves
	for side, word in SIDES:
		outline = [(60, -120), (90, 60), (30, 60), (-120, 34), (-300, 40), (-334, 14), (-330, -150), (-290, -190), (20, -190)]
		slab(m, g, node, f"seat.side.{word}", outline, side * half, side * (half - 8), "pan", 1.6)
		face = lambda a, u: faced(g((a, side * half, u)), (0, side, 0))
		rivets(m, node, f"seat.rivet.{word}", [g((a, side * half, u)) for a, u in [(-318, u) for u in range(-130, 11, 28)] + [(a, -176) for a in range(-270, 20, 32)] + [(a, 22) for a in range(-280, 40, 32)]], (0, side, 0), 3.4, "steel_dark")
		m.solid(node, f"seat.side.plate.{word}", face(-110, -70), kit.rectangle(190, 120, 8), -0.5, 2.4, "pan", 0.8)
		for u, v in ((-85, 50), (85, 50), (-85, -50), (85, -50)):
			m.screw(node, f"seat.side.screw.{word}.{u}.{v}", face(-110, -70).moved(0, 0, 2.4), u, v, 4.0)
		roll = [(-331, 6), (-356, 0), (-370, -60), (-363, -150), (-340, -176), (-318, -150), (-312, -10)]
		across(m, g, node, f"seat.guard.{word}", [(side * y, [(a + d, u) for a, u in roll]) for y, d in ((112, 14), (126, 3), (160, 0), (188, 3), (204, 16))], "hide")
	tub = [(-324, 26), (-324, -150), (-284, -186), (10, -186), (50, -120), (60, 30)]
	across(m, g, node, "seat.tub", [(-half + 8, tub), (half - 8, tub)], "pan", smooth=False)
	for k, y in enumerate((-78, 78)):      # the front's stiffeners and the lettered plate between them
		bent(m, node, f"seat.tub.rib.{k}", [g((-327, y, 20)), g((-327, y, -146))], (0, 1.0, 0), 20, 8, "pan")
	plate = faced(g((-324.5, 0, -96)), (-1.0, 0, 0))
	m.solid(node, "seat.tub.plate", plate, kit.rectangle(92, 40, 3), -0.5, 1.2, "tin", 0.4)
	panels.rows(m, plate, node, 0, 0, "КРЕСЛО К-36Д-5\nПРОВЕРЬ ЧЕКИ", 5.0, out=1.3)


def cushions(m, g, node):
	# The cushion in its waffle cloth, a lower one whose front corners show beyond it, and the leg straps lying on it
	n = unit((LEAN, 0, 1.0))
	base = lambda y, v, drop=0.0: np.stack([v, y, 34 - drop - LEAN * (v + 182)], -1)
	place = lambda y, v, h: g(base(y, v) + np.asarray(h)[..., None] * n)
	seams = [([(s * 58, FRONT + 6), (s * 62, -120), (s * 58, 16)], 7.0, 6.5) for s in (1, -1)]
	high = padded(m, node, "seat.cushion", place, HALF, front, 22.0, 52, "waffle", 34, 0.24, seams, (-60, 60), columns=22, rows=16, piping="waffle", skirt=24)
	for side, word in SIDES:
		corner = lambda y: -334 + 24 - np.sqrt(np.clip(24 ** 2 - np.clip(np.abs(y) - 18, 0, 24) ** 2, 0, None))
		under = lambda y, v, h: g(base(y + side * 163, v, 26) + np.asarray(h)[..., None] * n)
		padded(m, node, f"seat.cushion.under.{word}", under, 42, corner, -215.0, 40, "waffle", 24, 0.2, columns=10, rows=10, piping="waffle", skirt=16)

	def lay(s, y, off=0.0):
		# A place on the cushion and the way it looks, by how far aft and out: past its front edge it hangs over, 34 round
		s0 = FRONT + 34
		if s >= s0:
			return place(np.array(float(y)), np.array(float(s)), high(y, s) + off), n
		turn = min((s0 - s) / 34, np.pi / 2)
		rest = max(s0 - s - 34 * np.pi / 2, 0)
		p = base(np.array(float(y)), np.array(s0)) + high(y, s0) * n
		ahead = unit((-1.0, 0, LEAN))
		look = n * np.cos(turn) + ahead * np.sin(turn)
		return g(p - 34 * n + (34 + off) * look - rest * n), look

	for side, word in SIDES:
		y = side * 90
		aft, tip = -212 if side > 0 else -160, np.array([-322.0, y, 122])      # 509's rise off the cushion toward the holsters, where the webbing draws them

		def sleeve(s, o):
			p, look = lay(s, y + o)
			p = g.back(p)
			rise = p[2] + (tip[2] - p[2]) * np.clip((aft - s) / (aft - tip[0]), 0, 1) ** 1.3
			if s >= tip[0]:
				return g(np.array([s, y + o, max(rise, p[2])])), unit((0.22 * np.clip((aft - s) / 60, 0, 1) + LEAN * np.clip(1 - (aft - s) / 60, 0, 1), 0, 1.0))
			turn = min((tip[0] - s) / 15, 1.35)
			rest = max(tip[0] - s - 15 * 1.35, 0)
			return g(np.array([tip[0], y + o, tip[2] - 15]) + 15 * np.array([-np.sin(turn), 0, np.cos(turn)]) - rest * np.array([0.2, 0, 1.0])), np.array([-np.sin(turn), 0, np.cos(turn)])
		grid = [[sleeve(s, o) for o in np.linspace(-31, 31, 9)] for s in np.unique(np.concatenate([np.linspace(tip[0] - 34, tip[0], 7), np.linspace(tip[0], aft, 13)]))]
		p, w = np.array([[q for q, _ in r] for r in grid]), np.array([[q for _, q in r] for r in grid])
		i, j = np.mgrid[0:19, 0:9]
		lift = 2.4 + 7.5 * np.sqrt(np.clip(1 - (1 - np.minimum(np.minimum(np.minimum(j, 8 - j) * 7.7, np.minimum(i, 18 - i) * 9.0) / 9, 1)) ** 2, 0, 1))
		lift -= 1.8 * np.where((np.isin(j, (2, 6)) & (i >= 5) & (i <= 14)) | (np.isin(i, (5, 14)) & (j >= 2) & (j <= 6)), 1, 0)      # the stitched rectangle draws it in
		m.loft(node, f"seat.sleeve.{word}", p + w * lift[..., None], "sleeve", inside=p[9, 4] - w[9, 4] * 200)
		rim = lambda a: np.concatenate([a[0], a[1:, -1], a[-1, -2::-1], a[-2:0:-1, 0]])
		m.loft(node, f"seat.sleeve.edge.{word}", np.array([rim(p + w * lift[..., None]), rim(p)]), "sleeve", closed=True, smooth=False)
		for k, line in enumerate(([(5, 2), (14, 2)], [(5, 6), (14, 6)], [(5, 2), (5, 6)], [(14, 2), (14, 6)])):
			a, b = line
			q = p + w * (lift + 0.2)[..., None]
			places = np.array([q[u, v] for u, v in zip(np.linspace(a[0], b[0], 10).round().astype(int), np.linspace(a[1], b[1], 10).round().astype(int))])
			stitches(m, node, f"seat.sleeve.stitch.{word}.{k}", places[np.concatenate([[True], np.linalg.norm(np.diff(places, axis=0), axis=1) > 0.1])], w[9, 4], "stitch", 3.4, 2.0, 0.8)
		run = [lay(s, y, 1.0) for s in (14, -20, -60, -110, -160)]      # its webbing, aft under the lap straps to the crease
		p, over, across_ = ribbon(m, node, f"seat.leg.{word}", [q for q, _ in run], [q for _, q in run], 44, "webbing")
		hang = [(-314, y, 106), (-327, y * 0.98, 112), (-342, y * 0.94, 92), (-350, y * 0.88, 40), (-346, y * 0.80, -40), (-342, y * 0.78, -120)]      # and on down before the pan
		ribbon(m, node, f"seat.leg.fore.{word}", g(np.array(hang)), [(0.1, 0, 1), (-0.3, 0, 1), (-1, 0, 0.5), (-1, 0, 0.1), (-1, 0, 0), (-1, 0, 0)], 40, "webbing")
		for k, o in enumerate((-19, 19)):
			stitches(m, node, f"seat.leg.stitch.{word}.{k}", p[2:-1] + across_[2:-1] * o + over[2:-1] * 2.2, n, "stitch", 4.0, 2.2, 0.8)
	tab = [lay(s, -90, 3.4) for s in (-70, -96, -124)]      # the port one's end, folded and sewn: gold thread, a black binding
	p, over, across_ = ribbon(m, node, "seat.leg.fold", [q for q, _ in tab], [q for _, q in tab], 45, "webbing", 2.0)
	for k, o in enumerate((-13, 0, 13)):
		zigzag = p[1:-1] + over[1:-1] * 2.1 + across_[1:-1] * (o + 3.4 * (-1.0) ** np.arange(len(p) - 2))[:, None]
		stitches(m, node, f"seat.leg.fold.stitch.{k}", zigzag, n, "thread", 5.4, 1.2, 1.1)
	edge = [lay(s, -90, 3.2) for s in (-66, -74)]
	ribbon(m, node, "seat.leg.fold.binding", [q for q, _ in edge], [q for _, q in edge], 46.5, "black", 3.2)
	return lay


# --- the red handles ----------------------------------------------------------------------
def handles(m, g, node):
	# Two flat loops standing in a V, each in a leather holster: triangulated from the pair, one the other's mirror
	pull = m.control("eject", g((-318, 0, 120)), "slide", unit((-0.45, 0, 0.89)), [[0, 0], [1, 60]], parent=node, positions=2, rest=0, grip=(g((-364, 0, 200)), 46))
	for side, word in SIDES:
		q = np.array([1, side, 1.0])
		look = unit((0.598, 0.724, 0.344)) * q
		along = unit(np.cross((0, 0, 1.0), look)) * side
		plane = kit.Face(g(np.array([-256.0, 14.5, 110]) * q), along * side, np.cross(look, along * side))      # it looks aft and up, at the pilot
		place = lambda p, o=0.0: plane.at(p[0] * side, p[1], o)
		line = smooth(np.array([(30, 14), (40, 50), (47, 80), (60, 112), (80, 126), (108, 107), (133, 81), (143, 62), (134, 42), (112, 22), (92, 6)], float), 54, closed=False)
		way = np.gradient(line, axis=0)
		way /= np.linalg.norm(way, axis=1, keepdims=True)
		out = np.stack([-way[:, 1], way[:, 0]], 1)
		rows = np.array([[place(p + o * w, h) for w, h in ((11.5, 3.6), (9.6, 5.5), (-9.6, 5.5), (-11.5, 3.6), (-11.5, -3.6), (-9.6, -5.5), (9.6, -5.5), (11.5, -3.6))] for p, o in zip(line, out)])
		m.loft(pull, f"seat.handle.{word}", rows, "red", closed=True, smooth=False)
		m.cap(pull, f"seat.handle.a.{word}", rows[0], "red", rows[1].mean(0))
		m.cap(pull, f"seat.handle.b.{word}", rows[-1], "red", rows[-2].mean(0))
		for k, i in enumerate((12, 16, 19, 22, 34, 37, 40, 43)):      # the holes drilled round its bends
			f = plane.moved(*(line[i] * [side, 1]))
			m.flat(pull, f"seat.handle.hole.{word}.{k}", f, kit.circle(2.5, 12), 5.6, "dark")
		a, b = line[21], line[33]
		way = unit(place(b) - place(a)) * side
		plate = kit.Face(place((a + b) / 2, 5.5), way, np.cross(look, way))
		m.solid(pull, f"seat.handle.plate.{word}", plate, kit.rectangle(46, 17, 3), -0.6, 0.7, "scarlet", 0.3)
		panels.rows(m, plate, pull, 0, 0, "ТЯНУТЬ ТОЛЬКО ПРИ\nКАТАПУЛЬТИРОВАНИИ", 3.5, out=0.8)
		# its holster: a flat wedge, open along its upper edge, whose lip is rolled
		mouth = np.array([(36, 64), (148, 36)], float)
		outline = np.array([(-8, -4), *mouth, (146, 20), (78, -14), (10, -34)], float) * [side, 1]
		m.solid(node, f"seat.holster.{word}", plane, kit.rounded(outline, 6), -12, 12, "hide", 3.0, foot=True)
		slot = kit.Face(place(mouth.mean(0) + [1, 4.6]), plane.across, look)
		slot = faced(place(mouth.mean(0) + np.array([0.24, 0.97]) * 0.6), unit(place((0.24, 0.97)) - place((0, 0))), look)
		m.flat(node, f"seat.holster.mouth.{word}", slot, kit.rectangle(100, 17, 6), 0.15, "dark")
		m.flat(node, f"seat.holster.lining.{word}", slot, kit.rectangle(98, 15, 6), 0.3, "dark")
		lip = np.array([place(mouth[0] + [4, 1], -11), place(mouth[0] + [-1, -1]), place(mouth[0] + [4, 1], 11), place(mouth.mean(0) + [0, 1], 12.5), place(mouth[1] + [-4, 1], 11), place(mouth[1] + [1, -1]), place(mouth[1] + [-4, 1], -11), place(mouth.mean(0) + [0, 1], -12.5)])
		ring = smooth(lip, 48)
		m.tube(node, f"seat.holster.lip.{word}", np.vstack([ring, ring[:2]]), 2.4, "hide", 8)
		for k, (a, b) in enumerate((((4, 2), (38, 54)), ((44, 55), (138, 31)), ((136, 20), (16, -26)))):
			stitches(m, node, f"seat.holster.stitch.{word}.{k}", np.array([place(np.array(a) + (np.array(b) - a) * t, 12.0) for t in np.linspace(0, 1, 6)]), look, "stitch", 4.4, 2.6, 0.9)
	across(m, g, node, "seat.holster.root", [(y, [(-284, 84), (-322, 84), (-346, 10), (-332, -80), (-284, -80)]) for y in (-32, 32)], "pan", smooth=False)
	m.box(node, "seat.tab", g((-263, -7, 112)), (3, 6, 11), "red", np.array([unit((1, 0, 0.35)), (0, 1.0, 0), unit((-0.35, 0, 1))]), bevel=1.5)
	m.flat(node, "seat.tab.eye", faced(g((-259.6, -7, 118)), unit((1, 0, 0.35))), kit.circle(2.6, 12), 0.2, "white")


# --- the back -----------------------------------------------------------------------------
def back(m, f, node, half):
	# Its shell, a quilted pad of open green mesh with a bolster either side, and the black paddles that hold the arms in
	slab(m, f, node, "seat.shell", [(92, -60), (92, 640), (46, 640), (46, -20)], -half + 6, half - 6, "pan", 3.0)
	narrow = lambda v: np.interp(v, [20, 300, 590], [1.0, 1.0, 0.86])
	place = lambda y, v, h: f(np.stack([40 - np.asarray(h, float), y * narrow(v), np.asarray(v, float)], -1))
	seams = [([(-170, v), (170, v)], 7.0, 7.0) for v in (138, 262, 386, 500)] + [([(s * 96, 18), (s * 96, 590)], 5.0, 6.0) for s in (1, -1)]
	high = padded(m, node, "seat.back", place, 172, 16.0, 592.0, 44, "mesh", 32, 0.2, seams, (-96, 96), [(v - 16) / 576 for v in (138, 262, 386, 500)], columns=16, rows=22, piping="sleeve", skirt=10, bulge=lambda y, v: 9 * np.exp(-((v - 180) / 110) ** 2))
	for side, word in SIDES:
		slab(m, f, node, f"seat.wing.{word}", [(92, -40), (92, 585), (52, 585), (-22, 500), (-46, 430), (-46, 70), (20, -20)], side * half, side * (half - 7), "pan", 1.6)
		wedge = [np.array([(44, side * 164), (-34, side * (half - 6)), (44, side * (half - 6))]) for _ in range(2)]
		rows = np.array([[f((a, y, v)) for a, y in w] for w, v in zip(wedge, (52, 486))])
		m.loft(node, f"seat.wedge.{word}", rows, "pan", closed=True, smooth=False)
		m.cap(node, f"seat.wedge.a.{word}", rows[0], "pan", rows[1].mean(0))
		m.cap(node, f"seat.wedge.b.{word}", rows[1], "pan", rows[0].mean(0))
		w, n = unit((-0.80, side * 0.60, 0)), unit((-0.60, -side * 0.80, 0))
		round_ = lambda y: 30 - np.sqrt(np.clip(30 ** 2 - np.clip(np.abs(y) - 14, 0, 30) ** 2, 0, None))
		own = lambda y, v, h: f(np.array([4.0, side * 189, 0]) + np.asarray(y, float)[..., None] * w + np.asarray(v, float)[..., None] * np.array([0, 0, 1.0]) + np.asarray(h, float)[..., None] * n)
		lift = padded(m, node, f"seat.bolster.{word}", own, 44, lambda y: 40 + round_(y), lambda y: 496 - round_(y), 24, "mesh", 20, 0.25, [([(-40, v), (40, v)], 4.0, 5.0) for v in (178, 330)], bands=[(v - 40) / 456 for v in (178, 330)], columns=10, rows=16, piping="sleeve", skirt=8)
		eye = faced(own(np.array(10.0), np.array(112.0), lift(10.0, 112.0)), f.way(n))
		m.turned(node, f"seat.eyelet.{word}", eye, 0, 0, [(12, -2), (12, 1.4), (9, 2.4), (6.6, 1.6), (6.4, -1)], "black", 24, top="dark", smooth=False)
		# the paddle: a long plate on a drum at its foot, folded against the seat's side, tied up by a cord
		y0, y1 = side * (half + 20), side * (half + 34)
		slab(m, f, node, f"seat.paddle.{word}", [(58, 168), (92, 232), (90, 486), (66, 514), (6, 514), (-16, 474), (-10, 250), (22, 168)], y0, y1, "black", 3.0)
		plate = faced(f((38, y1, 420)), (0, side, 0), f.up)
		inner = faced(f((38, y0, 420)), (0, -side, 0), f.up)
		for k, o in enumerate((plate, inner)):
			m.solid(node, f"seat.paddle.pad.{word}.{k}", o, kit.rectangle(72, 140, 14), -0.5, 3.0, "leather", 2.2)
			for v in (-90, -74, 82):
				m.screw(node, f"seat.paddle.screw.{word}.{k}.{v}", o, 0, v, 3.2)
			for v in (-52, 58):
				m.solid(node, f"seat.paddle.mark.{word}.{k}.{v}", o.moved(0, v, 3), kit.rectangle(26, 3.6), -0.4, 0.3, "red", 0.1)
		pivot = f((40, side * (half - 4), 196))
		lathe(m, node, f"seat.drum.{word}", pivot, f((40, side * (half + 44), 196)), [(0, 27), (16, 27), (17, 30), (22, 30), (23, 25), (40, 25), (42, 22), (46, 22), (48, 12)], "steel_dark", 30)
		for k in range(6):
			a = k * np.pi / 3
			bolt(m, node, f"seat.drum.bolt.{word}.{k}", faced(f((40 + 18 * np.cos(a), side * (half + 42), 196 + 18 * np.sin(a))), (0, side, 0)), 0, 0, 2.4, 2.0, "steel")
		lathe(m, node, f"seat.drum.spring.{word}", f((62, side * (half - 2), 128)), f((62, side * (half - 2), 128)) + f.way((0, side * 24.0, 0)), [(0, 14), (3, 16), (21, 16), (24, 12)], "tin", 22)
		cord = [(2, y1 + side * 3, 488), (-14, y1 + side * 9, 452), (-20, y1 + side * 2, 414), (-34, y0, 396), (-50, side * (half - 6), 410), (-46, side * (half - 14), 436)]
		m.tube(node, f"seat.cord.{word}", spaced(f(np.array(cord)), 9), 2.6, "sleeve", 8)
		lathe(m, node, f"seat.cord.eye.{word}", f((4, y1 - side * 1, 492)), f((4, y1 + side * 4, 492)), [(0, 6), (4, 6), (5, 4.6)], "metal", 16)

	def rest(v, y, off=0.0):
		# A place on the pad and the way it looks, taut across the quilting
		h = (44 + 9 * np.exp(-((v - 180) / 110) ** 2)) * np.sqrt(np.clip(1 - (1 - min((592 - v) / 32, 1)) ** 2, 0, 1))
		return place(np.array(y / narrow(v)), np.array(float(v)), h + off), -f.aft
	return rest


def adjuster(m, node, name, face, wide=54.0, long=40.0, tab="red"):
	# A strap's adjuster: a pressed frame, its two bars, the knurled one that grips and the tab that frees it
	m.frame(node, name, face, kit.rectangle(wide, long, 5), kit.rectangle(wide - 12, long - 14, 3), -1.5, 4.0, "tin", -1.0, 1.0)
	for k, (v, r, finish) in enumerate(((long * 0.22, 3.2, "tin"), (-long * 0.12, 4.4, "steel"))):
		lathe(m, node, f"{name}.bar.{k}", face.at(-wide / 2 + 4, v, 4.2), face.at(wide / 2 - 4, v, 4.2), [(0, r), (wide - 8, r)], finish, 12)
	m.solid(node, f"{name}.tab", face, kit.rounded([(13, -long / 2 - 9), (13, -long / 2 + 5), (-13, -long / 2 + 5), (-13, -long / 2 - 9)], 3), 1.0, 6.4, tab, 1.2, foot=True)
	for x in (-1, 1):
		m.turned(node, f"{name}.rivet.{x}", face, x * (wide / 2 - 4), -long * 0.12, [(3.0, 3.0), (3.0, 5.0), (2.0, 5.8)], "steel", 12)


def harness(m, g, node, lay, rest):
	# The straps lie where a pilot leaves them: down the back, over the cushion's sides and forward to the clasp between them.
	# How they lie, their lugs and the clasp's form are guessed
	clasp, n = lay(-132, 0, 4.0)
	face = kit.Face(clasp, (0, -1.0, 0), np.cross(n, (0, -1.0, 0)))
	m.solid(node, "seat.clasp", face, kit.rounded([(30, -22), (32, 8), (18, 26), (-18, 26), (-32, 8), (-30, -22)], 8), -4, 11, "tin", 2.0, foot=True)
	m.turned(node, "seat.clasp.dial", face, 0, 0, [(17, 10), (17, 15), (15, 16.4), (11, 16.4), (10.4, 15)], "steel_dark", 32, smooth=False)
	m.solid(node, "seat.clasp.bar", face, kit.rectangle(25, 7.5, 3), 14, 21, "red", 1.6)
	for x, y in ((-24, 0), (24, 0), (-20, -15), (20, -15)):
		m.turned(node, f"seat.clasp.rivet.{x}.{y}", face, x, y, [(2.8, 10.5), (2.8, 11.8), (1.8, 12.4)], "steel", 12)

	def lug(name, end, way, over):
		# A strap's end folded round the plate that plugs into the clasp
		f = kit.Face(end, np.cross(way, over), way)
		m.solid(node, f"seat.lug.fold.{name}", f, kit.rectangle(46, 34, 2) + [0, -17], -1.0, 5.0, "webbing", 1.2)
		for v in (-6, -28):
			stitches(m, node, f"seat.lug.stitch.{name}.{v}", np.array([f.at(-19, v, 5.0), f.at(19, v, 5.0)]), over, "stitch", 3.6, 2.0, 0.8)
		m.solid(node, f"seat.lug.{name}", f, kit.rounded([(22, -3), (22, 9), (10, 17), (9, 40), (-9, 40), (-10, 17), (-22, 9), (-22, -3)], 2.5), 0.4, 3.2, "tin", 0.6, foot=True)

	for side, word in SIDES:
		# over the shoulders: from the slots under the head box down the pad, and forward to the clasp
		run = [rest(v, side * y, 1.6) for v, y in ((586, 50), (560, 52), (500, 56), (420, 62), (330, 66), (240, 62), (160, 54), (96, 46))]
		run += [lay(s, side * y, 1.8) for s, y in ((-34, 38), (-70, 28))]
		run[-3] = (run[-3][0], unit(run[-3][1] + [0, 0, 0.5]))
		p, over, across_ = ribbon(m, node, f"seat.shoulder.{word}", [q for q, _ in run], [q for _, q in run], 48, "webbing", 2.4, 60)
		for k, o in enumerate((-20, 20)):
			stitches(m, node, f"seat.shoulder.stitch.{word}.{k}", p[1:44] + across_[1:44] * o + over[1:44] * 2.4, rest(300, 0)[1], "stitch", 5.0, 2.8, 1.0)
		slot = rest(588, side * 50, 6)[0]
		m.box(node, f"seat.shoulder.slot.{word}", slot + [10, 0, 4], (14, 31, 7), "black", bevel=2)
		grid = [[rest(v, side * 60 + o, 0) for o in np.linspace(-31, 31, 7)] for v in np.linspace(520, 372, 13)]      # a pad sewn round it over the collar bone
		q, w = np.array([[c for c, _ in r] for r in grid]), rest(300, 0)[1]
		i, j = np.mgrid[0:13, 0:7]
		lift = 4.4 + 8.0 * np.sqrt(np.clip(1 - (1 - np.minimum(np.minimum(np.minimum(j, 6 - j) * 10.0, np.minimum(i, 12 - i) * 12.0) / 12, 1)) ** 2, 0, 1))
		m.loft(node, f"seat.shoulder.pad.{word}", q + w * lift[..., None], "sleeve", inside=q[6, 3] - w * 200)
		rim = lambda a: np.concatenate([a[0], a[1:, -1], a[-1, -2::-1], a[-2:0:-1, 0]])
		m.loft(node, f"seat.shoulder.pad.edge.{word}", np.array([rim(q + w * lift[..., None]), rim(q + w * 1.0)]), "sleeve", closed=True, smooth=False)
		c, look = rest(318, side * 66, 4.2)
		adjuster(m, node, f"seat.adjuster.{word}", kit.Face(c, np.cross(unit((0.37, 0, 0.93)), look), unit((0.37, 0, 0.93))))
		tail = [rest(v, side * y, 5.6) for v, y in ((330, 68), (290, 78), (236, 90), (190, 96))]      # the strap's loose end
		ribbon(m, node, f"seat.shoulder.tail.{word}", [c for c, _ in tail], [c for _, c in tail], 30, "webbing", 2.0)
		end, look = lay(-73, side * 27, 4.0)
		lug(f"shoulder.{word}", end, unit(clasp - end - n * ((clasp - end) @ n)), n)
		# across the hips: up from the pan's side, over the cushion's edge and the leg strap
		run = [(g(np.array([10.0, side * 211, 18])), (0, side, 0)), (g(np.array([4.0, side * 211, 44])), (0, side, 0.3)), (lay(-6, side * 194, 3)[0], unit((0, side, 1.2)))]
		run += [lay(s, side * y, 5.0) for s, y in ((-28, 160), (-66, 110), (-104, 59))]
		p, over, across_ = ribbon(m, node, f"seat.lap.{word}", [q for q, _ in run], [q for _, q in run], 46, "webbing", 2.4, 30)
		for k, o in enumerate((-19, 19)):
			stitches(m, node, f"seat.lap.stitch.{word}.{k}", p[12:-1] + across_[12:-1] * o + over[12:-1] * 2.4, n, "stitch", 5.0, 2.8, 1.0)
		way = unit(p[-1] - p[-4])
		c = p[-7] + n * 3.4
		adjuster(m, node, f"seat.lap.adjuster.{word}", kit.Face(c, np.cross(way, n), way), 56, 38, "black")
		end = p[-1] + n * 1.5
		lug(f"lap.{word}", end, unit(clasp - end - n * ((clasp - end) @ n)), n)


# --- the head box -----------------------------------------------------------------------------
def head(m, f, node, half):
	# The rest's pad, the riveted box behind it with its straps and plate, and the two stabilising booms' tubes
	box = [(196, 640), (208, 930), (170, 985), (92, 985), (60, 940), (52, 700), (70, 640)]
	across(m, f, node, "seat.headbox", [(y, [(a + (d if a < 100 else -d), u) for a, u in box]) for y, d in ((-150, 22), (-136, 0), (136, 0), (150, 22))], "pan", smooth=False)
	top = f((130, 0, 985))
	for side, word in SIDES:
		rivets(m, node, f"seat.headbox.rivet.{word}", [f((a, side * 126, 985)) for a in range(100, 169, 17)], f.up, 2.6, "steel_dark")
		rivets(m, node, f"seat.headbox.rivet.side.{word}", [f((a, side * 150, u)) for u in range(690, 921, 33) for a in (94, 176)], (0, side, 0), 2.6, "steel_dark")
		plate = faced(f((134, side * 150, 846)), (0, side, 0), f.up)
		m.solid(node, f"seat.headbox.plate.{word}", plate, kit.rectangle(58, 92, 6), -0.5, 2.2, "pan", 0.7)
		m.solid(node, f"seat.headbox.latch.{word}", plate, kit.rectangle(16, 46, 4), 1.5, 9, "tin", 2.0)
		m.turned(node, f"seat.headbox.latch.pin.{word}", plate, 0, 14, [(5, 8), (5, 11), (3.4, 12)], "steel", 16, smooth=False)
		strap = f(np.array([(52, side * 92, 668), (48, side * 92, 708), (60, side * 92, 948), (86, side * 92, 990), (150, side * 92, 991), (204, side * 92, 958)]))
		ribbon(m, node, f"seat.headbox.strap.{word}", strap, [f.way(w) for w in ((-1, 0, 0), (-1, 0, 0), (-1, 0, 0.5), (-0.4, 0, 1), (0, 0, 1), (1, 0, 0.6))], 30, "strap", 2.4, 36)
	ribbon(m, node, "seat.headbox.grip", f(np.array([(120, -44, 986), (122, -30, 1004), (124, 0, 1010), (122, 30, 1004), (120, 44, 986)])), [f.way(w) for w in ((0, -1, 0.6), (0, -0.5, 1), (0, 0, 1), (0, 0.5, 1), (0, 1, 0.6))], 24, "strap", 3.0, 24)
	outline = smooth(np.array([(108, -112), (134, -40), (126, 70), (84, 128), (0, 138), (-84, 128), (-126, 70), (-134, -40), (-108, -112), (0, -122)], float), 56, closed=True)
	rest = faced(f((52, 0, 838)), -f.aft, f.up)
	seam = lambda k: 1 - 0.0 * k
	rows = [rest.ring(outline * k, o) for k, o in ((0.97, -14), (1.0, 6), (0.985, 20), (0.92, 31), (0.80, 36.5), (0.755, 34.5), (0.71, 37.5), (0.5, 41), (0.2, 42))]
	m.loft(node, "seat.rest", np.array(rows), "mesh", closed=True, inside=rest.at(0, 0, -200))
	m.cap(node, "seat.rest.middle", rows[-1], "mesh", rest.at(0, 0, -200), smooth=True)
	for k, (size, o) in enumerate(((1.002, 8), (0.755, 35.2))):
		ring = rest.ring(outline * size, o)
		m.tube(node, f"seat.rest.piping.{k}", np.vstack([ring, ring[:2]]), 2.4 if k == 0 else 1.2, "sleeve", 7)
	for side, word in SIDES:
		tube = faced(f((30, side * 176, 700)), -f.aft, f.up)
		m.turned(node, f"seat.boom.{word}", tube, 0, 0, [(31, -230), (33, -226), (33, -8)], "black", 30, smooth=False)
		m.turned(node, f"seat.boom.end.{word}", tube, 0, 0, [(34.5, -40), (34.5, -30), (37.5, -29), (37.5, -20), (34.5, -19), (34.5, 0), (31, 5), (25, 5), (23.5, 1), (23, -14)], "tin", 30, top="dark", smooth=False)
		m.turned(node, f"seat.boom.plug.{word}", tube, 0, 0, [(15, -15), (15, -4), (12, -2), (6, -2), (5, -6)], "steel_dark", 24, top="dark", smooth=False)
		for k in range(6):
			a = (k + 0.5) * np.pi / 3
			m.turned(node, f"seat.boom.bolt.{word}.{k}", tube, 28 * np.cos(a), 28 * np.sin(a), [(2.2, 4), (2.2, 6.4), (1.4, 7)], "steel_dark", 10)
		for o in (-70, -150):
			m.turned(node, f"seat.boom.band.{word}.{o}", tube, 0, 0, [(33.2, o), (35, o), (35, o + 14), (33.2, o + 14)], "steel_dark", 30, smooth=False)
		m.box(node, f"seat.boom.clamp.{word}", f((130, side * 158, 700)), (26, 20, 40), "pan", np.array([f.aft, f.out, f.up]), bevel=4)
		m.box("fixed", f"seat.rail.{word}", f((130, side * 120, 468)), (16, 18, 422), "steel_dark", np.array([f.aft, f.out, f.up]), bevel=3)      # its rails up the bulkhead
	plate = faced(f((58.5, 0, 676)), -f.aft, f.up)
	m.solid(node, "seat.headbox.data", plate, kit.rectangle(104, 30, 3), -8, 1.4, "tin", 0.4)
	panels.rows(m, plate, node, 0, 0, "К-36Д-5\nСЕРИЯ 3,5", 5.0, out=1.5)


# --- what is worked and plugged in at its sides ---------------------------------------------------
def starboard(m, g, node):
	# A black ledge with a padded lever, a switch, a clip and the emergency oxygen's red knob on it, all as 509 has them, and the
	# breathing hose beside it. What each is for but the last is guessed, and so are the hose's ends
	at = lambda a, y, u: g(np.array([a, y, u], float))
	m.box(node, "seat.ledge", at(-228, 236, -12), (168, 21, 20), "pan", bevel=3)
	for k, a in enumerate((-384, -330, -262, -160, -78)):
		m.screw(node, f"seat.ledge.screw.{k}", faced(at(a, 246 if k % 2 else 226, 8), (0, 0, 1.0)), 0, 0, 3.4)
	lathe(m, node, "seat.lever.foot", at(-268, 224, 6), at(-276, 224, 60), [(0, 9), (4, 9), (5, 6.5), (56, 6.5)], "steel", 16)
	spine = np.array([(-272, 224, 58), (-282, 223, 80), (-306, 222, 92), (-342, 222, 97), (-376, 222, 100)])
	p = g(smooth(spine, 24, closed=False))
	way = np.gradient(p, axis=0)
	sections = [(q, (0, 1.0, 0), np.cross(unit(w), (0, 1.0, 0)), oval(10.5 * k, 15 * k, 2.6, 24)) for q, w, k in zip(p, way, [0.8, 0.95] + [1.0] * 20 + [0.95, 0.86])]
	rows = np.array([c + o[:, :1] * np.asarray(a) + o[:, 1:2] * unit(b) for c, a, b, o in sections])
	m.loft(node, "seat.lever", rows, "waffle", closed=True)
	m.cap(node, "seat.lever.a", rows[0], "waffle", rows[1].mean(0))
	m.cap(node, "seat.lever.b", rows[-1], "waffle", rows[-2].mean(0))
	top = np.array([r[np.argmax(r[:, 2])] for r in rows])
	stitches(m, node, "seat.lever.stitch", top[2:-1] + [0, 0, 0.4], (0, 0, 1.0), "stitch", 4.0, 2.4, 1.0)
	lathe(m, node, "seat.lever.grip", at(-374, 222, 99.6), at(-408, 222, 91), [(0, 9.5), (4, 11), (28, 10), (34, 7)], "black", 20, smooth=True)
	nut = faced(at(-372, 230, 8), (0, 0, 1.0))      # a steel switch
	m.turned(node, "seat.switch.nut", nut, 0, 0, [(9, -0.5), (9, 5), (7, 6), (5, 6)], "steel_dark", 6, smooth=False)
	m.turned(node, "seat.switch", nut, 0, 0, [(3.0, 4), (3.4, 20), (5.0, 24), (4.6, 34), (2.4, 36)], "steel", 16)
	m.turned(node, "seat.pin", faced(at(-313, 232, 8), (0, 0, 1.0)), 0, 0, [(6, -0.5), (6, 3), (3.4, 4), (3.4, 27), (2.4, 28)], "white", 14, smooth=False)
	bent(m, node, "seat.clip", [at(-250, 246, 8), at(-250, 246, 58), at(-258, 240, 84), at(-240, 228, 86), at(-233, 224, 66)], (0.6, 0.8, 0), 18, 2.0, "steel")
	stem = [at(-226, 236, 6), at(-232, 236, 26), at(-240, 235, 42)]
	m.tube(node, "seat.block.stem", stem, [5, 5, 6], "steel_dark", columns=12)
	m.box(node, "seat.block", at(-243, 234, 50), (17, 13, 11), "tin", np.array([unit((1, 0, 0.3)), (0, 1.0, 0), unit((-0.3, 0, 1))]), bevel=4)
	knob = kit.Face(at(-200, 226, 8), (0, 1.0, 0), (-1.0, 0, 0))
	m.turned(node, "seat.oxygen.neck", knob, 0, 0, [(14, -0.5), (14, 8), (11, 10), (11, 34), (8, 36)], "steel_dark", 22, smooth=False)
	m.control("oxygen_emergency", knob.at(0, 0, 34), "rotate", knob.normal, [[0, 0], [1, -np.pi / 2]], parent=node, positions=2, rest=0, grip=(knob.at(0, 0, 62), 15))
	m.turned("oxygen_emergency", "knob.oxygen_emergency", knob, 0, 0, [(6, 34), (6, 50), (12, 53), (15, 57), (15.4, 61), (14.4, 65), (11, 67.6), (6, 68.8), (0.4, 69.2)], "red", 32)
	panels.rows(m, knob, "oxygen_emergency", 0, 0, "КИСЛОРОД\nАВАРИЙНЫЙ", 3.0, out=69.6)
	line = [at(-396, 263, -44), at(-330, 265, -26), at(-230, 266, -18), at(-130, 265, -14), at(-50, 262, 0), at(30, 252, 60), at(110, 246, 150), at(190, 236, 200)]
	ribbed(m, node, "seat.hose", line, 14, "rubber", 8.5, 12, 0.14)
	end, way = np.asarray(line[-1]), unit(np.subtract(line[-1], line[-2]))      # the coupling the mask's hose plugs into
	m.turned(node, "seat.hose.end", faced(end, way), 0, 0, [(15.5, -20), (18.5, -18), (18.5, 2), (21, 4), (21, 17), (18, 19), (13.5, 19), (13, 6)], "tin", 26, top="dark", smooth=False)
	m.turned(node, "seat.hose.foot", faced(np.asarray(line[0]), unit(np.subtract(line[0], line[1]))), 0, 0, [(15, -16), (17, -14), (17, 6), (13, 8)], "steel_dark", 22, smooth=False)
	block = at(-120, 236, 26)      # the services' block behind the knob, a mate of the port one
	services(m, node, "right", block, 1)


def port(m, g, node):
	# The harness's lock, a padded guard with its lettered binding, the services' block with its two sockets, and the switch that
	# runs the seat up and down, sprung to its middle: that last is guessed, after the F/A-18C's, and so are the letters
	at = lambda a, y, u: g(np.array([a, y, u], float))
	m.box(node, "seat.shelf", at(-222, -236, -12), (156, 21, 20), "pan", bevel=3)
	foot = at(-280, -235, 8)
	pull = m.control("harness_lock", foot, "rotate", (0, 1, 0), [[0, 0], [1, 0.5]], parent=node, positions=2, grip=(at(-304, -235, 116), 16))
	m.box(node, "seat.lock.slot", at(-280, -235, 9), (20, 10, 2.4), "black", bevel=1)
	spine = [(at(-280, -235, 6), 7.0, 4.6), (at(-285, -235, 40), 8.2, 5.0), (at(-296, -235, 88), 9.4, 5.4), (at(-302, -235, 110), 9.8, 6.0)]
	rows = np.array([c + o[:, :1] * unit((1, 0, 0.18)) + o[:, 1:2] * np.array([0, 1.0, 0]) for c, a, b in spine for o in [oval(a, b, 3.2, 20)]])
	m.loft(pull, "seat.lock", rows, "tin", closed=True)
	head = kit.Face(at(-304, -235, 108), (0, 1.0, 0), (-1.0, 0, 0))
	m.solid(pull, "seat.lock.head", head, kit.rectangle(34, 19, 5), 0, 15, "tin", 3.0, foot=True)
	# the guard: a stuffed flap standing beside the thigh, bound at its top
	look = unit((0.55, 0.62, 0.56))
	corner = np.array([(-363, -240, 48), (-316, -240, 60), (-330, -240, 150), (-370, -240, 146)], float)
	u, v = unit(corner[1] - corner[0]), unit(corner[3] - corner[0])
	middle = corner.mean(0)
	n = np.cross(u, v) * np.sign(np.cross(u, v)[1])
	place = lambda y, z, h: g(middle + np.asarray(y, float)[..., None] * u + np.asarray(z, float)[..., None] * v + np.asarray(h, float)[..., None] * n)
	padded(m, node, "seat.flap", place, 22, -48.0, 46.0, 9, "waffle", 9, 0.2, [([(-16, -48), (-16, 46)], 1.5, 2.5), ([(16, -48), (16, 46)], 1.5, 2.5)], (-16, 16), columns=8, rows=10, piping="waffle", skirt=9)
	padded(m, node, "seat.flap.back", lambda y, z, h: place(y, z, -np.asarray(h, float) - 9), 22, -48.0, 46.0, 5, "waffle", 9, 0.2, columns=8, rows=8, piping=None, skirt=1)
	binding = kit.Face(place(0.0, 50.0, -1.0), u * -1 if np.cross(u * -1, v) @ n > 0 else u, v)
	m.solid(node, "seat.flap.binding", binding, kit.rectangle(48, 19, 3), -13, 9, "hide", 2.5, foot=True)
	panels.rows(m, binding, node, 0, 0, "ЛЕВ", 5.0, out=9.2)
	m.tube(node, "seat.flap.stay", [at(-338, -240, 6), at(-341, -242, 52)], 5, "steel_dark", columns=12)
	services(m, node, "left", at(-172, -236, 26), -1)
	box = faced(at(-238, -228, 24), (0, -1.0, 0))
	m.box(node, "seat.height.box", at(-238, -230, 24), (20, 12, 17), "pan", bevel=2)
	ahead = box.moved(0, 0, 14)
	m.turned(node, "seat.height.nut", ahead, 0, 0, [(5.5, -0.5), (5.5, 2.0), (3.6, 2.6), (3.2, 5.0)], "steel", 14, smooth=False)
	pull = m.control("seat_height", ahead.at(0, 0, 2), "rotate", -ahead.across, [[0, -0.35], [1, 0], [2, 0.35]], parent=node, positions=3, rest=1, springs=[0, 2], grip=(ahead.at(0, 0, 19), 6))
	m.turned(pull, "seat.height.lever", ahead, 0, 0, [(1.8, 2), (1.8, 11), (3.0, 19), (2.7, 23), (1.6, 25)], "tin", 14)


def services(m, node, word, middle, side):
	# The silver block the pilot's hoses and lead plug into: bolted halves, two round sockets, a red button; off the dummy's
	m.box(node, f"seat.services.{word}", middle + [0, 0, 22], (38, 19, 40), "tin", bevel=4)
	m.box(node, f"seat.services.band.{word}", middle + [0, 0, 20], (39.5, 20.5, 5), "steel_dark", bevel=1.5)
	top = kit.Face(middle + [0, 0, 62], (0, 1.0, 0), (-1.0, 0, 0))
	for k, (u, v, r) in enumerate(((0, -18, 13), (0, 16, 10))):
		m.turned(node, f"seat.services.socket.{word}.{k}", top, u, v, [(r + 3, -1), (r + 3, 6), (r + 1.4, 8), (r - 1, 8), (r - 1.6, 1.5)], "steel", 26, top="dark", smooth=False)
	for k, (a, u) in enumerate(((-28, 50), (28, 50), (-28, -8), (28, -8))):
		bolt(m, node, f"seat.services.bolt.{word}.{k}", faced(middle + [a, side * 19, u], (0, side, 0)), 0, 0, 3.6, 2.6, "steel")
	m.turned(node, f"seat.services.button.{word}", faced(middle + [-38, 0, 40], (-1.0, 0, 0)), 0, 0, [(8, -0.5), (8, 3), (6.4, 3.4), (6.4, 8), (5, 9)], "red", 20, smooth=False)
	b = middle + np.array([30.0, side * 4, -4])
	ribbed(m, node, f"seat.services.hose.{word}", [b, b + [40, side * 4, -10], b + [110, side * 6, 10], b + [180, side * 2, 60]], 8.5, "hose", 7.0, 10)
