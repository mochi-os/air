# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C's pilot as the glass shows them: a mannequin of a median man (the US Army's 2012 body survey, ANSUR II, public)
# in the seat, the helmet where four outside photos have it (facts.json `pilot`), the right hand on the stick, the left on
# the throttles, feet on the pedals. The figure follows the F-16's crew.py. The helmet, its round black visor, the box of its
# sight on the crown and the tan suit under a dark harness are off dvids9908697, 9908687, 9655618 and 8635693; how the
# pilot is folded into them is guessed. Millimetres in here, in exterior.py's axes (aft, starboard, up); the engine hides
# this node from the pilot's own seat.
import numpy as np

import airframe

MM = 25.4
FACTS = airframe.FACTS["pilot"]
SEAT, HEAD = (np.array(FACTS[k], float) * MM for k in ("seat", "head"))
LEAN = np.radians(FACTS["lean"])
SIDES = ((1, "right"), (-1, "left"))
FINISHES = {
	"crew_suit": ((0.40, 0.25, 0.15), 0.95, 0), "crew_vest": ((0.050, 0.052, 0.046), 0.95, 0), "crew_harness": ((0.085, 0.092, 0.078), 0.9, 0), "crew_glove": ((0.075, 0.082, 0.050), 0.8, 0), "crew_boot": ((0.020, 0.019, 0.018), 0.5, 0),
	"crew_helmet": ((0.27, 0.28, 0.285), 0.4, 0), "crew_visor": ((0.018, 0.015, 0.012), 0.05, 0), "crew_mask": ((0.030, 0.031, 0.032), 0.6, 0), "crew_hose": ((0.20, 0.21, 0.20), 0.6, 0), "crew_metal": ((0.40, 0.40, 0.40), 0.35, 1), "crew_card": ((0.45, 0.46, 0.44), 0.6, 0),
}


class Metric:
	"""The model, taking millimetres."""

	def __init__(self, m):
		self.m = m

	def _how(self, how):
		return how | ({"inside": np.asarray(how["inside"], float) / MM} if how.get("inside") is not None else {})

	def loft(self, name, rings, finish, **how):
		self.m.loft("pilot", name, np.asarray(rings, float) / MM, finish, **self._how(how))

	def cap(self, name, ring, finish, inside, **how):
		self.m.cap("pilot", name, np.asarray(ring, float) / MM, finish, np.asarray(inside, float) / MM, **how)

	def tube(self, name, line, radius, finish, **how):
		self.m.tube("pilot", name, np.asarray(line, float) / MM, np.asarray(radius, float) / MM, finish, **how)

	def box(self, name, middle, half, finish, axes=None, bevel=0.0, **how):
		self.m.box("pilot", name, np.asarray(middle, float) / MM, np.asarray(half, float) / MM, finish, axes=axes, bevel=bevel / MM, **how)


def seated(a, y, u):
	"""A place in the seat's own frame: aft square to its back, out, up along it."""
	return SEAT + [a * np.cos(LEAN) + u * np.sin(LEAN), y, u * np.cos(LEAN) - a * np.sin(LEAN)]


def curve(points, count=8):
	"""A smooth line through points, and whatever else their columns hold (Catmull-Rom)."""
	p = np.asarray(points, float)
	q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	out = []
	for i in range(1, len(q) - 2):
		t = np.linspace(0, 1, count, endpoint=i == len(q) - 3)[:, None]
		a, b, c, d = q[i - 1 : i + 3]
		out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
	return np.vstack(out)


def limb(m, name, points, finish, columns=18, creased=0.0):
	"""A round limb through (aft, out, up, radius); creased: how deep its cloth's folds are, of its radius, most where it bends."""
	p = curve(points, 11 if creased else 8)
	way = np.gradient(p[:, :3], axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	bend = np.linalg.norm(np.gradient(way, axis=0), axis=1)
	bend = np.convolve(bend / max(bend.max(), 1e-6), np.ones(9) / 9, "same")
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p[:, :3], axis=0), axis=1))])
	u = np.cross(way[0], [0, 0, 1.0] if abs(way[0][2]) < 0.9 else [1.0, 0, 0])
	turn, rings = np.linspace(0, 2 * np.pi, columns, endpoint=False), []
	for at, w, r, k, s in zip(p[:, :3], way, p[:, 3], bend, run):
		u = u - w * (u @ w)
		u /= np.linalg.norm(u)
		fold = 0.6 * np.sin(s / 9.5 + 1.6 * np.sin(turn + s / 90)) + 0.5 * np.sin(s / 15 - 2 * turn + 1.3) + 0.35 * np.sin(3 * turn + s / 38)
		rings.append(at + (r * (1 + creased * (0.4 + 1.4 * k) * fold))[:, None] * (np.cos(turn)[:, None] * u + np.sin(turn)[:, None] * np.cross(w, u)))
	m.loft(name, rings, finish, closed=True)
	for ring, word, other in ((rings[0], "a", p[1, :3]), (rings[-1], "b", p[-2, :3])):
		m.cap(f"{name}.{word}", ring, finish, other)


def bearing(half, azimuth, elevation):
	a, e = np.broadcast_arrays(np.radians(np.asarray(azimuth, float)), np.radians(np.asarray(elevation, float)))
	return np.stack([-np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)], -1) * np.asarray(half, float)


def dome(m, name, middle, half, finish, azimuth=(-180, 180), elevation=(-90, 90), columns=32, rows=18):
	"""A piece of an ellipsoid, its bearing from dead ahead, starboard positive."""
	e = np.clip(np.linspace(*elevation, rows), -88.5, 88.5)
	m.loft(name, np.array([bearing(half, np.linspace(*azimuth, columns), v) + middle for v in e]), finish, inside=np.asarray(middle, float))


def trunk(m):
	# Hips to neck, in the seat's frame: aft, up, half width, half depth
	rows = curve([(-128, 34, 168, 96), (-128, 96, 188, 122), (-122, 200, 176, 118), (-126, 320, 172, 122), (-134, 420, 184, 132), (-132, 500, 194, 126), (-118, 556, 186, 104), (-108, 598, 146, 86), (-112, 636, 92, 74), (-124, 664, 72, 66)], 6)
	way = np.gradient(rows[:, :2], axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	turn = np.linspace(0, 2 * np.pi, 40, endpoint=False)
	power = lambda v: np.sign(v) * np.abs(v) ** 0.84
	folds = lambda i: 1 + 0.010 * np.sin(1.9 * i + 2 * turn) + 0.008 * np.sin(3.1 * i - 3 * turn + 1) + 0.005 * np.sin(5 * turn + 0.7 * i)
	rings = []
	for i, ((a, u, b, d), w) in enumerate(zip(rows, way)):
		x, y = d * folds(i) * power(np.cos(turn)), b * folds(i) * power(np.sin(turn))
		rings.append([seated(a + q * w[1], r, u - q * w[0]) for q, r in zip(x, y)])
	m.loft("trunk", rings, "crew_suit", closed=True)
	m.cap("trunk.seat", rings[0], "crew_suit", seated(-128, 0, 200))
	m.cap("trunk.top", rings[-1], "crew_suit", seated(-128, 0, 200))

	def front(y, u, proud):
		"""A place on the chest."""
		a, b, d = (np.interp(u, rows[:, 1], rows[:, k]) for k in (0, 2, 3))
		return seated(a - d * (1 - min(abs(y) / b, 0.985) ** (2 / 0.84)) ** (0.84 / 2) - proud, y, u)

	for side, word in SIDES:
		vest = np.array([[front(side * y, u, 6) for y in np.linspace(24, 150, 9)] for u in np.linspace(262, 540, 14)])
		m.loft(f"vest.{word}", vest, "crew_vest", inside=seated(-120, side * 60, 400))
		# the preserver's collar and lobe, and the harness's strap over it down from the seat, with its fitting on the collar bone
		lobe = [(*seated(-46, side * 44, 646), 26), (*seated(-84, side * 100, 632), 32), (*front(side * 112, 556, 12), 33), (*front(side * 92, 480, 14), 30), (*front(side * 80, 400, 12), 26), (*front(side * 76, 340, 9), 16)]
		limb(m, f"preserver.{word}", lobe, "crew_vest", 14)
		strap = np.array([[front(side * (y + k * 22), u, 28 + 16 * np.exp(-(((u - 500) / 90) ** 2))) for k in (-1, 1)] for y, u in curve([(118, 560), (112, 500), (100, 420), (80, 330), (52, 250), (26, 186)], 6)])
		m.loft(f"harness.{word}", strap, "crew_harness", inside=seated(-120, side * 40, 380))
		m.loft(f"harness.back.{word}", strap + (seated(3, 0, 0) - seated(0, 0, 0)), "crew_harness", inside=seated(-120, side * 40, 380), inward=True)      # webbing has two sides
		over = np.array([[seated(a, side * (104 + k * 22), u) for k in (-1, 1)] for a, u in ((-4, 640), (-30, 640), (-90, 634), (-150, 604), (-196, 566))])
		m.loft(f"harness.over.{word}", over, "crew_harness", inside=seated(-120, side * 100, 500))
		m.loft(f"harness.over.back.{word}", over + (seated(0, 0, -3) - seated(0, 0, 0)), "crew_harness", inside=seated(-120, side * 100, 500), inward=True)
		m.box(f"harness.fitting.{word}", strap[2].mean(0), (9, 27, 17), "crew_metal", bevel=4)
		for k, u in enumerate((300, 366)):
			m.box(f"pouch.{word}.{k}", front(side * 128, u, 12), (22, 32, 28), "crew_vest", bevel=8)
	limb(m, "neck", [(*seated(-114, 0, 626), 70), (*(HEAD + [44, 0, -120]), 64), (*(HEAD + [26, 0, -60]), 62)], "crew_mask", 20)
	middle = front(0, 178, 22)
	m.tube("harness.box", [middle, middle + seated(-18, 0, 0) - seated(0, 0, 0)], [34, 30], "crew_metal", columns=18)


def helmet(m):
	half = np.array([138.0, 124.0, 134.0])
	dome(m, "helmet", HEAD, half, "crew_helmet", elevation=(-8, 90), columns=44, rows=18)
	rows = []
	for t in np.linspace(0, 1, 7):
		p = bearing(half, np.linspace(58, 302, 30), np.full(30, -8.0))
		p = p * [1 - 0.10 * t ** 2, 1 - 0.13 * t ** 2, 1] - [0, 0, 100 * t]
		p[:, 0] = np.maximum(p[:, 0], -58 + 26 * t)
		rows.append(HEAD + p)
	m.loft("helmet.side", rows, "crew_helmet", inside=HEAD - [0, 0, 60])
	m.loft("helmet.lining", [HEAD + (np.array(r) - HEAD) * [0.95, 0.95, 1] for r in rows], "crew_mask", inside=HEAD - [0, 0, 60], inward=True)
	m.tube("helmet.edge", np.vstack([[r[0] for r in rows], rows[-1], [r[-1] for r in rows[::-1]]]), 5, "crew_mask", columns=8)
	dome(m, "helmet.face", HEAD + [6, 0, -42], (110, 96, 92), "crew_mask", elevation=(-84, 50), columns=26, rows=12)
	# the visor, a round black shade from the crown to the mask, cut up over the nose, turning on a knob at each side; the
	# sight's box on the crown, its lead down the back
	shade = half + [13, 7, 9]
	azimuth = np.linspace(-84, 84, 33)
	crown = 44 - 16 * (np.abs(azimuth) / 84) ** 2
	foot = -36 + 15 * (azimuth / 84) ** 2 + 9 * np.exp(-(azimuth / 13) ** 2)
	round_ = lambda q, a, b, t: HEAD + bearing(shade, q, a + (b - a) * t)
	face = np.array([[round_(q, a, b, t) for q, a, b in zip(azimuth, crown, foot)] for t in np.linspace(0, 1, 17)])
	m.loft("visor", face, "crew_visor", inside=HEAD)
	m.loft("visor.edge", np.array([face[0], face[0] + (HEAD - face[0]) * 0.07]), "crew_mask", facing=(0.6, 0, 1), smooth=False)
	for k in (0, -1):
		m.loft(f"visor.end.{k}", np.array([face[:, k], face[:, k] + (HEAD - face[:, k]) * 0.06]), "crew_mask", facing=(1, 0, 0), smooth=False)
	for side, word in SIDES:
		at = HEAD + bearing(half + 6, side * 84, 4)
		m.tube(f"visor.knob.{word}", [at, at + [0, side * 12, 0], at + [0, side * 16, 0]], [17, 16, 11], "crew_mask", columns=18)
	m.box("sight.box", HEAD + [30, 0, half[2] + 8], (30, 21, 13), "crew_helmet", bevel=6)
	m.box("sight.foot", HEAD + [-14, 0, half[2] + 6], (18, 13, 8), "crew_mask", bevel=4)
	m.tube("sight.lead", curve([HEAD + [56, 4, half[2] + 4], HEAD + [120, 8, 96], HEAD + [156, 12, 20], HEAD + [150, 18, -80], HEAD + [118, 40, -150], seated(-60, 90, 610)], 8), 5, "crew_mask", columns=8)
	for side, word in SIDES:
		m.tube(f"helmet.ear.{word}", [HEAD + [16, side * 92, -52], HEAD + [16, side * 118, -52], HEAD + [16, side * 124, -52]], [44, 40, 28], "crew_helmet", columns=18)
		m.tube(f"mask.strap.{word}", curve([HEAD + [-8, side * 112, -66], HEAD + [-60, side * 96, -90], HEAD + [-104, side * 50, -92]], 5), 7, "crew_mask", columns=8)
	limb(m, "mask", [(*(HEAD + [-72, 0, -58]), 44), (*(HEAD + [-104, 0, -76]), 46), (*(HEAD + [-128, 0, -98]), 38), (*(HEAD + [-134, 0, -118]), 24)], "crew_mask", 18)
	# its hose, down over the chest to the starboard strap (paf10801close, dvids4300957)
	at = HEAD + [-126, 8, -116]
	line = curve([at, at + [4, 14, -50], seated(-282, 30, 500), seated(-288, 26, 420), seated(-274, 62, 352), seated(-242, 112, 330), seated(-206, 134, 350)], 14)
	m.tube("mask.hose", line, 15 + 1.7 * np.cos(np.arange(len(line)) * np.pi), "crew_hose", columns=12)


def folded(a, b, upper, lower, way):
	"""Where a limb's middle joint stands between two ends, leaning a way."""
	along = b - a
	far = np.linalg.norm(along)
	along = along / far
	reach = min(far, (upper + lower) * 0.995)
	run = (upper ** 2 - lower ** 2 + reach ** 2) / (2 * reach)
	way = np.asarray(way, float) - along * (along @ np.asarray(way, float))
	return a + along * run + way / np.linalg.norm(way) * np.sqrt(max(upper ** 2 - run ** 2, 0))


def limbs(m):
	stick, throttle, pedal = (np.array(FACTS[k], float) * MM for k in ("stick", "throttle", "pedal"))
	for side, word, hand in ((1, "right", stick), (-1, "left", throttle)):
		shoulder = seated(-118, side * 172, 536)
		wrist = hand + (np.array([70.0, 46, -14]) if side > 0 else np.array([92.0, 6, 26]))
		elbow = folded(shoulder, wrist, 318, 262, (0.55, side * 0.75, -1.0) if side > 0 else (0.6, side * 0.25, -0.6))
		limb(m, f"arm.{word}", [(*seated(-112, side * 66, 596), 46), (*seated(-116, side * 124, 578), 60), (*shoulder, 68), (*(shoulder * 0.55 + elbow * 0.45 + [0, side * 8, 0]), 60), (*elbow, 53), (*((elbow + wrist) / 2), 48), (*wrist, 40)], "crew_suit", 24, 0.032)
		limb(m, f"cuff.{word}", [(*(wrist + (elbow - wrist) * 0.05), 39), (*wrist, 39), (*(wrist * 0.6 + hand * 0.4), 37), (*(wrist * 0.25 + hand * 0.75 + [0, side * 6, 8]), 43), (*(hand + [-8, side * 16, 10]), 39), (*(hand + [-30, side * 14, 6]), 24)], "crew_glove", 18)
		for k in range(4 if side > 0 else 3):
			top = hand + [-22, 0, 26 - 19 * k]
			limb(m, f"finger.{word}.{k}", [(*(top + [34, side * 34, 2]), 11), (*(top + [4, side * 34, 0]), 11.5), (*(top + [-26, side * 12, 0]), 11), (*(top + [-24, side * -14, 0]), 10), (*(top + [-4, side * -28, 0]), 8.5)], "crew_glove", 10)
		foot = pedal * [1, side, 1]
		ankle = foot + [100, 0, -62]
		hip = seated(-135, side * 88, 92)
		joint = folded(hip, ankle, 432, 408, (-0.35, side * 0.05, 1.0))
		limb(m, f"leg.{word}", [(*hip, 92), (*(hip * 0.6 + joint * 0.4), 84), (*(hip * 0.2 + joint * 0.8), 70), (*(joint + [-14, 0, 2]), 66), (*(joint * 0.68 + ankle * 0.32 + [-12, 0, -8]), 62), (*(joint * 0.25 + ankle * 0.75), 55), (*(ankle + [6, 0, 34]), 50)], "crew_suit", 24, 0.03)
		limb(m, f"boot.{word}", [(*(ankle + [8, 0, 76]), 56), (*(ankle + [8, 0, 10]), 56), (*(ankle + [-20, 0, -34]), 52), (*(foot + [20, 0, -26]), 47), (*(foot + [-6, 0, 34]), 42), (*(foot + [-14, 0, 72]), 26)], "crew_boot", 16)
		way = (joint - hip) / np.linalg.norm(joint - hip)
		up = np.cross(way, [0, 1.0, 0])
		up *= np.sign(up[2])
		m.box(f"card.{word}", hip * 0.42 + joint * 0.58 + up * 82, (88, 52, 5), "crew_card" if side > 0 else "crew_vest", axes=np.array([way, np.cross(up, way), up]), bevel=2)


def aboard(m):
	m.joint("pilot", (0, 0, 0))
	metric = Metric(m)
	trunk(metric)
	helmet(metric)
	limbs(metric)
