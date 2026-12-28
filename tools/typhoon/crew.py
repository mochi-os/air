# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What shows through the Typhoon's glass from outside: the detailed cockpit's
# own parts (cockpit.py) without the small ones, and the pilot. The pilot is a
# mannequin of a median man (the US Army's 2012 body survey, ANSUR II, public)
# sat on the seat's cushions with his hands and feet on the controls, his head
# where the exterior's photos see the helmet (facts.json layout.pilot). His
# Striker helmet's form is off cMod8393 and ap_striker_da756, his clothes'
# colours off cMod2842; how he is folded into them is guessed. The engine hides
# these nodes from the pilot's own seat.
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import airframe as A
import chart
import cockpit
import lining
import paint


SEAT, TILT = np.array(cockpit.SEAT), np.radians(cockpit.TILT)
EYE = np.array(A.LAYOUT["pilot"]["eye"], float)
HEAD = EYE + [62, 0, 6]      # the middle of the helmet, its crown and back then where the photos have them
LEAST = 40.0      # the smallest part kept, corner to corner
FINE = ("screw", "wheel", "knob", "key", "lamp", "text")      # left out whatever their size
JACK = ("canopy_jack", "canopy_jack_rod")      # what moves with the canopy but on hinges of its own
WANTED = ("seat.danger", "seat.head", "seat.cheek", "keypad.")      # and kept: the keypad's own panel is no key
BACKED = tuple(f"pit.{k}" for k in ("side.", "wall.screen", "tactical", "keypad", "well.wall", "well.ceiling", "left_quarter", "right_quarter", "arch.left", "arch.right", "vent.", "head.housing", "canopy.rail", "canopy.heel", "canopy.arch", "canopy.shelf.under"))
SIDES = ((1, "right"), (-1, "left"))

CLOTHES = {      # linear colour, roughness, metalness
	"jacket": ((0.105, 0.118, 0.072), 0.95, 0), "vest": ((0.068, 0.078, 0.047), 0.95, 0), "trousers": ((0.150, 0.152, 0.098), 0.95, 0), "glove": ((0.016, 0.016, 0.017), 0.55, 0), "boot": ((0.018, 0.017, 0.016), 0.5, 0),
	"helmet": ((0.36, 0.38, 0.33), 0.5, 0), "visor": ((0.022, 0.026, 0.022), 0.05, 0), "coating": ((0.012, 0.230, 0.035), 0.06, 0), "mask": ((0.022, 0.022, 0.023), 0.6, 0), "hose": ((0.030, 0.030, 0.031), 0.7, 0),
	"harness": ((0.050, 0.052, 0.040), 0.9, 0), "card": ((0.55, 0.56, 0.55), 0.5, 0),
}
FINISHES = {f"pit_{k}": (c[:3], *lining.SURFACES[k]) for k, c in lining.COLOURS.items()} | {f"crew_{k}": v for k, v in CLOTHES.items()}
WOVEN = {"jacket": (2.2, 0.16), "vest": (2.8, 0.22), "trousers": (2.2, 0.14), "harness": (3.0, 0.2)}


# --- the cockpit ---------------------------------------------------------------------
def carried(target, part):
	# The parts of one of the detailed cockpit's nodes that are large enough to see
	p = np.asarray(part.vertices, float)
	low, high = {}, {}
	for face, island in zip(part.faces, part.islands):
		q = p[face]
		low[island] = np.minimum(low.get(island, np.inf), q.min(0))
		high[island] = np.maximum(high.get(island, -np.inf), q.max(0))
	keep = {k for k in low if k.startswith(WANTED) or (np.linalg.norm(high[k] - low[k]) >= LEAST and not k.startswith(FINE))}
	# and the small caps that close them, which share their corners
	where = [tuple(v) for v in p.round(2).tolist()]
	mine = {where[i] for face, island in zip(part.faces, part.islands) if island in keep for i in face}
	corners = {}
	for face, island in zip(part.faces, part.islands):
		if island not in keep:
			corners.setdefault(island, set()).update(where[i] for i in face)
	keep |= {k for k, c in corners.items() if not k.startswith(FINE) and len(c & mine) >= 3}
	new = {}
	for k, face in enumerate(part.faces):
		if part.islands[k] not in keep:
			continue
		for i in face:
			if i not in new:
				new[i] = len(target.vertices)
				target.vertices.append(part.vertices[i])
		finish = part.finishes[k]
		target.faces.append([new[i] for i in face])
		target.finishes.append("glass" if finish == "glass" else f"pit_{finish}")
		target.flat.append(part.flat[k])
		target.islands.append(f"pit.{part.islands[k]}")
		target.copies.append(part.copies[k])
		target.smooth.append(part.smooth[k])


def backed(part):
	# The black backs of the thin panels that whoever looks in through the glass sees from behind
	p = np.asarray(part.vertices, float)
	faces = [(k, f) for k, f in enumerate(part.faces) if part.islands[k].startswith(BACKED)]
	normal = np.zeros_like(p)
	for _, f in faces:
		n = np.cross(p[f[1]] - p[f[0]], p[f[2]] - p[f[0]]) if len(f) == 3 else np.cross(p[f[2]] - p[f[0]], p[f[3]] - p[f[1]])
		normal[f] += n / max(np.linalg.norm(n), 1e-9)
	normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
	new = {}
	for k, f in faces:
		for i in f:
			if i not in new:
				new[i] = len(part.vertices)
				part.vertices.append(tuple(p[i] - normal[i] * 1.2))
		part.faces.append([new[i] for i in (f[0], *f[:0:-1])])      # turned about its first corner, so that both split along the same line
		part.finishes.append("pit_black")
		part.flat.append([part.flat[k][0], *part.flat[k][:0:-1]])
		part.islands.append(part.islands[k] + ".back")
		part.copies.append(0)
		part.smooth.append(False)


def interior(m):
	pit = cockpit.assemble()

	def ridden(name):
		while name in pit.joints and name != "canopy":
			name = pit.joints[name]["parent"]
		return name == "canopy"
	for name in JACK:
		m.joints[name] = pit.joints[name] | {"parent": pit.joints[name]["parent"] or "cockpit", "drive": "canopy"}
	for name in sorted(pit.parts):
		carried(m.part(name if name in JACK else "cockpit_canopy" if ridden(name) else "cockpit"), pit.parts[name])
	backed(m.part("cockpit"))
	backed(m.part("cockpit_canopy"))
	return pit


def dense(island):
	# How fine a cockpit part's paint is beside the pilot's: the seat's most, what lies low or ahead least
	word = island.split(".")[1]
	return 1.0 if word == "seat" else 0.75 * cockpit.SHELL.get(word, 0.8)


# --- the pilot -------------------------------------------------------------------------
def seated(a, y, u):
	# A place in the seat's own frame: aft square to its back, out, and up along it
	return SEAT + [a * np.cos(TILT) + u * np.sin(TILT), y, u * np.cos(TILT) - a * np.sin(TILT)]


def curve(points, count=8):
	# A smooth line through points, and whatever else their columns hold (Catmull-Rom)
	p = np.asarray(points, float)
	q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	out = []
	for i in range(1, len(q) - 2):
		t = np.linspace(0, 1, count, endpoint=i == len(q) - 3)[:, None]
		a, b, c, d = q[i - 1 : i + 3]
		out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
	return np.vstack(out)


def limb(m, name, points, finish, columns=18, creased=0.0):
	# A round limb through (aft, out, up, radius); creased: how deep its cloth's folds are, of its radius, most where it bends
	p = curve(points, 8 if not creased else 11)
	if not creased:
		m.tube("pilot", name, p[:, :3], p[:, 3], finish, columns=columns)
		return p
	way = np.gradient(p[:, :3], axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	bend = np.linalg.norm(np.gradient(way, axis=0), axis=1)
	bend = np.convolve(bend / max(bend.max(), 1e-6), np.ones(9) / 9, "same")
	along_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p[:, :3], axis=0), axis=1))])
	u = np.cross(way[0], [0, 0, 1.0] if abs(way[0][2]) < 0.9 else [1.0, 0, 0])
	turn, rings = np.linspace(0, 2 * np.pi, columns, endpoint=False), []
	for at, w, r, k, s in zip(p[:, :3], way, p[:, 3], bend, along_):
		u = u - w * (u @ w)
		u /= np.linalg.norm(u)
		fold = 0.6 * np.sin(s / 9.5 + 1.6 * np.sin(turn + s / 90)) + 0.5 * np.sin(s / 15 - 2 * turn + 1.3) + 0.35 * np.sin(3 * turn + s / 38)
		rings.append(at + (r * (1 + creased * (0.4 + 1.4 * k) * fold))[:, None] * (np.cos(turn)[:, None] * u + np.sin(turn)[:, None] * np.cross(w, u)))
	m.loft("pilot", name, rings, finish, closed=True)
	for ring, word, other in ((rings[0], "a", p[1, :3]), (rings[-1], "b", p[-2, :3])):
		m.cap("pilot", f"{name}.{word}", ring, finish, other)
	return p


def dome(m, name, middle, half, finish, azimuth=(-180, 180), elevation=(-90, 90), columns=32, rows=18, thick=0.0):
	# A piece of an ellipsoid, its bearing from dead ahead, starboard positive
	a, e = np.radians(np.linspace(*azimuth, columns)), np.radians(np.clip(np.linspace(*elevation, rows), -88.5, 88.5))
	p = np.stack([-np.cos(e)[:, None] * np.cos(a)[None], np.cos(e)[:, None] * np.sin(a)[None], np.repeat(np.sin(e)[:, None], columns, 1)], -1)
	m.loft("pilot", name, p * np.asarray(half, float) + middle, finish, inside=np.asarray(middle, float))


def bearing(half, azimuth, elevation):
	a, e = np.radians(azimuth), np.radians(elevation)
	return np.stack([-np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)], -1) * np.asarray(half, float)


def trunk(m):
	# Hips to neck, in the seat's frame: aft, up, half width, half depth
	rows = curve([(-128, 34, 168, 96), (-128, 96, 188, 122), (-122, 200, 176, 118), (-126, 320, 172, 122), (-138, 420, 184, 136), (-138, 500, 194, 132), (-122, 556, 186, 108), (-108, 598, 146, 88), (-112, 640, 88, 74), (-128, 676, 68, 66)], 6)
	way = np.gradient(rows[:, :2], axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	turn = np.linspace(0, 2 * np.pi, 40, endpoint=False)
	power = lambda v: np.sign(v) * np.abs(v) ** 0.84
	folds = lambda i: 1 + 0.010 * np.sin(1.9 * i + 2 * turn) + 0.008 * np.sin(3.1 * i - 3 * turn + 1) + 0.005 * np.sin(5 * turn + 0.7 * i)      # the cloth's
	rings = [seated(0, 0, 0) + np.column_stack([np.zeros(40)] * 3) for _ in rows]
	for i, ((a, u, b, d), w) in enumerate(zip(rows, way)):
		x, y = d * folds(i) * power(np.cos(turn)), b * folds(i) * power(np.sin(turn))
		rings[i] = np.array([seated(a + q * w[1], r, u - q * w[0]) for q, r in zip(x, y)])
	cut = int(np.argmin(np.abs(rows[:, 1] - 250)))
	m.loft("pilot", "trunk.low", rings[: cut + 1], "crew_trousers", closed=True)
	m.loft("pilot", "trunk.high", rings[cut:], "crew_jacket", closed=True)
	m.cap("pilot", "trunk.seat", rings[0], "crew_trousers", seated(-128, 0, 200))

	def front(y, u, proud):
		# A place on the chest
		a, b, d = (np.interp(u, rows[:, 1], rows[:, k]) for k in (0, 2, 3))
		return seated(a - d * (1 - min(abs(y) / b, 0.985) ** (2 / 0.84)) ** (0.84 / 2) - proud, y, u)

	# the life preserver: a thick collar round the neck, its two lobes down the chest, over a vest
	for side, word in SIDES:
		vest = np.array([[front(side * y, u, 5) for y in np.linspace(16, 150, 9)] for u in np.linspace(250, 545, 14)])
		m.loft("pilot", f"vest.{word}", vest, "crew_vest", inside=seated(-120, side * 60, 400))
		lobe = [(*seated(-52, side * 40, 652), 30), (*seated(-88, side * 98, 640), 37), (*front(side * 108, 560, 14), 38), (*front(side * 84, 480, 18), 36), (*front(side * 70, 390, 16), 32), (*front(side * 64, 320, 12), 22)]
		limb(m, f"preserver.{word}", lobe, "crew_vest", 14)
		strap = np.array([[front(side * (y + k * 21), u, 24 + 20 * np.exp(-(((u - 500) / 90) ** 2))) for k in (-1, 1)] for y, u in curve([(122, 556), (112, 500), (92, 420), (66, 330), (40, 250), (22, 186)], 6)])
		m.loft("pilot", f"harness.{word}", strap, "crew_harness", inside=seated(-120, side * 40, 380))
		m.box("pilot", f"harness.buckle.{word}", strap[14].mean(0), (6, 28, 20), "crew_mask", bevel=4)
		for k, u in enumerate((300, 372)):      # pouches
			m.box("pilot", f"pouch.{word}.{k}", front(side * 128, u, 12), (22, 34, 30), "crew_vest", bevel=8)
	m.tube("pilot", "collar", curve([(*seated(-190, 0, 652),), (*seated(-160, 66, 664),), (*seated(-96, 74, 676),), (*seated(-62, 0, 682),), (*seated(-96, -74, 676),), (*seated(-160, -66, 664),), (*seated(-190, 0, 652),)], 6), 15, "crew_jacket", columns=10)
	limb(m, "neck", [(*seated(-118, 0, 640), 64), (*seated(-140, 0, 690), 60), (*(HEAD + [34, 0, -84]), 62), (*(HEAD + [20, 0, -40]), 60)], "crew_mask", 20)
	middle = front(0, 176, 24)
	m.tube("pilot", "harness.box", [middle, middle + seated(-20, 0, 0) - seated(0, 0, 0)], [40, 36], "crew_mask", columns=22)


def helmet(m):
	half = np.array([140.0, 128.0, 136.0])
	# the shell, open at the face; its lower sides and nape; the dark lining inside its edge
	dome(m, "helmet", HEAD, half, "crew_helmet", elevation=(-8, 90), columns=44, rows=18)
	rows = []
	for t in np.linspace(0, 1, 7):
		reach = np.linspace(58, 302, 30)
		p = bearing(half, reach, np.full(30, -8.0))
		p = p * [1 - 0.10 * t ** 2, 1 - 0.13 * t ** 2, 1] - [0, 0, 104 * t]
		p[:, 0] = np.maximum(p[:, 0], -58 + 26 * t)
		rows.append(HEAD + p)
	m.loft("pilot", "helmet.side", rows, "crew_helmet", inside=HEAD - [0, 0, 60])
	m.tube("pilot", "helmet.edge", np.vstack([rows[0][:1], [r[0] for r in rows], rows[-1], [r[-1] for r in rows[::-1]]])[1:], 5, "crew_mask", columns=8)
	dome(m, "helmet.face", HEAD + [6, 0, -42], (112, 98, 92), "crew_mask", elevation=(-84, 50), columns=26, rows=12)
	# the visors, one piece here: dark over the brow, and below it the band the displays are thrown on, green to whoever looks in
	outer = half + [11, 6, 9]
	dome(m, "visor.brow", HEAD, outer, "crew_visor", (-84, 84), (16, 90), 30, 12)
	azimuth = np.linspace(-84, 84, 31)
	foot = -36 + 14 * (azimuth / 84) ** 2 + 7 * np.exp(-(azimuth / 13) ** 2)      # cut up over the nose
	grid = np.array([[HEAD + bearing(outer, q, 16 + (f - 16) * t) for q, f in zip(azimuth, foot)] for t in np.linspace(0, 1, 11)])
	m.loft("pilot", "visor", grid, "crew_coating", inside=HEAD)
	brow = np.array([HEAD + bearing(outer + 3, q, 16 + 9 * np.cos(np.radians(q * 1.05))) for q in np.linspace(-84, 84, 29)])
	m.tube("pilot", "visor.edge", brow, 3.2, "crew_helmet", columns=6)
	rim = [bearing(np.ones(3), q, e) for q, e in [(-84, e) for e in np.linspace(-20, 88, 14)] + [(84, e) for e in np.linspace(88, -20, 14)]]      # the visors' edges, turned in to the shell
	m.loft("pilot", "visor.rim", np.array([[HEAD + r * outer for r in rim], [HEAD + r * (half - 1) for r in rim]]), "crew_mask", inside=HEAD - [400, 0, 0], smooth=False)
	for side, word in SIDES:
		m.tube("pilot", f"helmet.pivot.{word}", [HEAD + [4, side * 122, 8], HEAD + [4, side * 142, 8], HEAD + [4, side * 147, 8]], [25, 25, 19], "crew_mask", columns=18)
		m.tube("pilot", f"helmet.ear.{word}", [HEAD + [16, side * 92, -52], HEAD + [16, side * 120, -52], HEAD + [16, side * 126, -52]], [44, 41, 30], "crew_mask", columns=18)
		m.tube("pilot", f"mask.strap.{word}", curve([HEAD + [-8, side * 116, -66], HEAD + [-60, side * 98, -92], HEAD + [-108, side * 52, -92]], 5), 7, "crew_mask", columns=8)
		# the small round marks the helmet's trackers read, in rows over the shell
		for k, (a, e) in enumerate(((104, 12), (104, 34), (104, 56), (132, 12), (132, 34), (132, 56), (160, 12), (160, 34), (160, 58))):
			at = bearing(half, side * a, e)
			way = at / half ** 2
			way /= np.linalg.norm(way)
			m.tube("pilot", f"helmet.stud.{word}.{k}", [HEAD + at - way, HEAD + at + way * 3.4], [5.2, 4.2], "crew_mask", columns=8)
	# the oxygen mask and its hose, down over the chest
	limb(m, "mask", [(*(HEAD + [-72, 0, -58]), 44), (*(HEAD + [-106, 0, -76]), 46), (*(HEAD + [-132, 0, -98]), 38), (*(HEAD + [-140, 0, -118]), 24)], "crew_mask", 18)
	at = HEAD + [-132, 0, -112]
	line = curve([at, at + [10, -10, -60], seated(-300, -34, 520), seated(-302, -62, 420), seated(-286, -86, 330), seated(-250, -130, 270), seated(-190, -196, 236)], 10)
	m.tube("pilot", "mask.hose", line, 15 + 1.7 * np.cos(np.arange(len(line)) * np.pi), "crew_hose", columns=12)


def limbs(m, pit):
	stick, throttle = (np.mean([v[0] for k, v in pit.grips.items() if k.startswith(word)], axis=0) for word in ("stick", "throttle"))
	stick = stick - [0, 0, 34]
	for side, word, hand in ((1, "right", stick), (-1, "left", throttle)):
		shoulder = seated(-122, side * 172, 540)
		wrist = hand + (np.array([92.0, 34, 26]) if side > 0 else np.array([92.0, -8, 40]))
		elbow = (shoulder + wrist) / 2 + [96, side * 62, -96]
		limb(m, f"arm.{word}", [(*seated(-114, side * 66, 600), 46), (*seated(-118, side * 124, 582), 61), (*shoulder, 70), (*(shoulder * 0.55 + elbow * 0.45 + [0, side * 12, 0]), 66), (*elbow, 58), (*(elbow * 0.5 + wrist * 0.5), 54), (*wrist, 41)], "crew_jacket", 24, 0.032)
		limb(m, f"cuff.{word}", [(*(wrist + (elbow - wrist) * 0.05), 40), (*wrist, 40), (*(wrist * 0.6 + hand * 0.4), 38), (*(wrist * 0.25 + hand * 0.75 + [0, side * 6, 8]), 44), (*(hand + [-8, side * 16, 10]), 40), (*(hand + [-30, side * 14, 6]), 24)], "crew_glove", 16)
		for k in range(4 if side > 0 else 3):      # the fingers round the grip
			top = hand + [-22, 0, 26 - 19 * k]
			limb(m, f"finger.{word}.{k}", [(*(top + [34, side * 34, 2]), 11), (*(top + [4, side * 34, 0]), 11.5), (*(top + [-26, side * 12, 0]), 11), (*(top + [-24, side * -14, 0]), 10), (*(top + [-4, side * -28, 0]), 8.5)], "crew_glove", 10)
		foot = np.array([cockpit.PEDALS[0], side * cockpit.APART, cockpit.PEDALS[2]], float)
		knee = np.array([3528.0, side * 168, 420.0])
		ankle = foot + [104, 0, -58]
		hip = np.array(A.LAYOUT["pilot"]["hips"], float) + [-6, side * 92, 0]
		limb(m, f"leg.{word}", [(*hip, 98), (*(hip * 0.6 + knee * 0.4), 94), (*(hip * 0.2 + knee * 0.8), 80), (*(knee + [-14, 0, 2]), 72), (*(knee * 0.68 + ankle * 0.32 + [-12, 0, -8]), 68), (*(knee * 0.25 + ankle * 0.75), 58), (*(ankle + [6, 0, 34]), 50)], "crew_trousers", 24, 0.026)
		limb(m, f"boot.{word}", [(*(ankle + [8, 0, 76]), 56), (*(ankle + [8, 0, 10]), 56), (*(ankle + [-20, 0, -34]), 52), (*(foot + [20, 0, -26]), 47), (*(foot + [-6, 0, 34]), 42), (*(foot + [-14, 0, 72]), 26)], "crew_boot", 16)
		over = hip * 0.38 + knee * 0.62
		way = (knee - hip) / np.linalg.norm(knee - hip)
		up = np.cross(way, [0, 1.0, 0])
		up *= np.sign(up[2])
		m.box("pilot", f"card.{word}", over + up * 95, (92, 58, 5), "crew_card" if side > 0 else "crew_vest", np.array([way, np.cross(up, way), up]), bevel=2)


def aboard(m):
	m.joint("cockpit", (0, 0, 0))
	m.joint("cockpit_canopy", (0, 0, 0), "canopy")
	m.joint("pilot", (0, 0, 0))
	pit = interior(m)
	trunk(m)
	helmet(m)
	limbs(m, pit)


# --- paint -----------------------------------------------------------------------------
class Paint:
	# The jet's painter (paint.Paint) for its skin; the cockpit's own (lining.Paint) and its lettering for what is inside
	def __init__(self, skin, origin):
		self.skin, self.origin, self.lining = skin, np.asarray(origin, float), lining.Paint()
		lining.COLOURS.update({k: v[0] for k, v in FINISHES.items() if k.startswith("crew_")})
		lining.SURFACES.update({k: v[1:] for k, v in FINISHES.items() if k.startswith("crew_")})
		lining.WOVEN.update({f"crew_{k}": v for k, v in WOVEN.items()})
		self.marks = [self.lettered(row) for row in cockpit.assemble().legends if row["joint"] == "seat_bucket" and row["text"] and row["height"] >= 4]

	def lettered(self, row, fine=0.25):
		# A legend as a small picture on its own plane
		font = ImageFont.truetype(paint.FONT, int(round(row["height"] / fine / 0.729)))
		a, b, c, d = font.getbbox(row["text"])
		image = Image.new("L", (c - a + 8, d - b + 8))
		ImageDraw.Draw(image).text((4 - a, 4 - b), row["text"], font=font, fill=255)
		across, up = (np.asarray(row[k], float) for k in ("right", "up"))
		return np.asarray(row["at"], float), across, up, np.asarray(image, np.float32) / 255, fine

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing):
		inner = np.array([n.startswith(("pit_", "crew_")) for n in names])
		if not inner[finish].any():
			return self.skin(where, finish, names, island, islands, texel, sheet, facing)
		if not inner[np.unique(finish)].all():
			raise ValueError(f"{sheet}: the cockpit shares its sheet with the skin")
		colour, surface = self.lining(where, finish, [n.removeprefix("pit_") if n.startswith("pit_") else n if n.startswith("crew_") else "grey" for n in names], island, islands, texel, sheet, facing)
		p = np.stack([-where[:, 0], -where[:, 1], where[:, 2]], -1) * 1000 + self.origin
		n = np.stack([-facing[:, 0], -facing[:, 1], facing[:, 2]], -1)
		for at, across, up, picture, fine in self.marks:
			normal = np.cross(across, up)
			normal *= np.sign(normal[1] * at[1]) or 1
			tall, wide = np.array(picture.shape) * fine / 2
			d = p - at
			k = np.flatnonzero(np.abs(d @ normal) < 12)
			u, v = d[k] @ across, d[k] @ up
			k, u, v = (q[(np.abs(u) < wide) & (np.abs(v) < tall) & (n[k] @ normal > 0)] for q in (k, u, v))
			if len(k):
				x, y = np.clip((wide + u) / fine, 0, picture.shape[1] - 1).astype(int), np.clip((tall - v) / fine, 0, picture.shape[0] - 1).astype(int)
				colour[k] += (np.array(lining.COLOURS["white"], np.float32) - colour[k]) * picture[y, x][:, None] * 0.92
		if "crew_coating" in names:      # the coating shows in the middle of the visor, its edges soft, brightest low down
			k = np.flatnonzero(finish == names.index("crew_coating"))
			q = (p[k] - HEAD) / np.linalg.norm(p[k] - HEAD, axis=1, keepdims=True)
			round_, rise = np.degrees(np.arctan2(q[:, 1], -q[:, 0])), np.degrees(np.arcsin(q[:, 2]))
			inside = 1 - chart.step(np.abs(round_ / 46) ** 3 + np.abs((rise + 8) / 31) ** 4, 0.7, 1.15)
			lit = inside * (0.30 + 0.70 * (1 - chart.step(rise, -24, 4)))
			dark, green = np.array(CLOTHES["visor"][0]), np.array(CLOTHES["coating"][0])
			colour[k], surface[k, 0] = dark + (green - dark) * lit[:, None], 0.05
		return colour, surface
