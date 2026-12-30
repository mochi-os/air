# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What shows through the Su-57's glass from outside: the detailed cockpit's own parts without the small ones, and the
# pilot, in the exterior's nodes `cockpit`, `cockpit_canopy` and `pilot`, which the engine hides from the pilot's own seat.
# The pilot is a mannequin of a median man's sizes (the US Army's 2012 body survey, ANSUR II, public) sat on the seat's
# cushions, hands and feet on the controls. What he wears is off stills of Su-57 pilots in flight (references.json
# inside-video-stills-rt-2025-pilot-44, -mod-2020-22, -izvestia-2025-148, inside-cockpit-zvezda-pilot-canopy-inside): a
# white helmet with a bracket on its brow and dark air holes, a smoked visor, a grey mask on a black hose, an olive suit,
# and the seat's grey straps with red and white buckles. How he sits and is folded is guessed.
import numpy as np

from cockpit import build, kit, lining, mesh, seat, shell

EYE = np.asarray(shell.EYE, float)
HEAD = EYE + [66, 0, 14]      # the middle of the helmet
FRAME = seat.Frame(seat.PLACE, 14.0)      # his trunk leans less than the seat: his neck then meets the photos' helmet
BACK = seat.Frame(seat.PLACE, seat.TILT)
LEAST = 40.0      # the smallest part kept, corner to corner
FINE = ("screw", "nut", "key", "knob", "lens", "toggle", "button", "hat", "guard",      # left out whatever their size
	"fitting.beside", "fitting.binding", "fitting.display", "fitting.footwell", "fitting.hose", "fitting.lamp", "fitting.spring", "seat.hose")
OFF = ("seat.shoulder", "seat.lap", "seat.buckle", "seat.release", "seat.clasp", "seat.cushion.seam", "seat.rivet", "seat.tag")      # the straps are on the pilot
SIDES = ((1, "right"), (-1, "left"))
SHEET = 4096
ABOARD = {"cockpit": "body", "cockpit_canopy": "canopy", "pilot": "body"}      # its nodes in the exterior, and the joint each rides on

CLOTHES = {      # linear colour, roughness, metalness
	"crew_suit": ((0.105, 0.112, 0.066), 0.95, 0), "crew_flap": ((0.075, 0.080, 0.048), 0.95, 0), "crew_glove": ((0.085, 0.062, 0.040), 0.7, 0), "crew_boot": ((0.018, 0.017, 0.016), 0.5, 0), "crew_neck": ((0.030, 0.030, 0.030), 0.9, 0),
	"crew_helmet": ((0.62, 0.63, 0.62), 0.35, 0), "crew_edge": ((0.020, 0.020, 0.021), 0.6, 0), "crew_visor": ((0.020, 0.017, 0.014), 0.06, 0), "crew_face": ((0.42, 0.25, 0.18), 0.6, 0),
	"crew_mask": ((0.25, 0.27, 0.28), 0.55, 0), "crew_hose": ((0.020, 0.020, 0.021), 0.7, 0), "crew_strap": ((0.36, 0.36, 0.34), 0.9, 0), "crew_red": ((0.42, 0.020, 0.018), 0.5, 0), "crew_steel": ((0.45, 0.46, 0.46), 0.4, 0.8),
}
WOVEN = {"crew_suit": (2.2, 0.15, 0, ""), "crew_flap": (2.4, 0.18, 0, ""), "crew_strap": (3.0, 0.2, 0, "")}
lining.COLOURS.update({k: v[0] for k, v in CLOTHES.items()})
lining.SURFACES.update({k: v[1:] for k, v in CLOTHES.items()})
lining.WOVEN.update(WOVEN)
lining.SEEN.update({k: tuple(int(round(255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))) for c in v[0]) for k, v in CLOTHES.items()})      # look.py's


# --- the cockpit ---------------------------------------------------------------------
def carried(target, part):
	# The parts of one of the detailed cockpit's nodes that are large enough to see
	p = np.asarray(part.vertices, float)
	low, high = {}, {}
	for face, island in zip(part.faces, part.islands):
		q = p[face]
		low[island] = np.minimum(low.get(island, np.inf), q.min(0))
		high[island] = np.maximum(high.get(island, -np.inf), q.max(0))
	whole = lambda k: k.removesuffix(".0.0").removesuffix(".top").removesuffix(".foot").removesuffix(".a").removesuffix(".b")
	size = {}      # an end cap goes or stays with what it closes
	for k in low:
		a, b = size.get(whole(k), (np.full(3, np.inf), np.full(3, -np.inf)))
		size[whole(k)] = np.minimum(a, low[k]), np.maximum(b, high[k])
	keep = {k for k in low if np.linalg.norm(size[whole(k)][1] - size[whole(k)][0]) >= LEAST and not k.startswith(FINE + OFF)}
	new = {}
	for k, face in enumerate(part.faces):
		if part.islands[k] not in keep:
			continue
		for i in face:
			if i not in new:
				new[i] = len(target.vertices)
				target.vertices.append(part.vertices[i])
		target.faces.append([new[i] for i in face])
		target.finishes.append(part.finishes[k])
		target.flat.append(part.flat[k])
		target.islands.append(f"pit.{part.islands[k]}")
		target.copies.append(part.copies[k])
		target.smooth.append(part.smooth[k])


def interior(m):
	pit = build.model()

	def ridden(name):
		while name in pit.joints and name != "canopy":
			name = pit.joints[name]["parent"]
		return name == "canopy"
	for name in sorted(pit.parts):
		carried(m.part("cockpit_canopy" if ridden(name) else "cockpit"), pit.parts[name])
	return pit


# --- the pilot -------------------------------------------------------------------------
def seated(a, y, u):
	# A place in the frame of his trunk, from where he meets the cushion: aft square to it, out, and up along it
	return FRAME((a, y, u))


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


def bearing(half, azimuth, elevation):
	# A place on the head from its middle, its bearing from dead ahead, starboard positive; below the ears the sides fall straight
	a, e = np.radians(azimuth), np.radians(elevation)
	wide = np.where(e >= 0, np.cos(e), np.cos(e) ** 0.45)
	return np.stack([-wide * np.cos(a), wide * np.sin(a), np.sin(e)], -1) * np.asarray(half, float)


def shell_(m, name, half, finish, azimuth, low, high, rows=16, middle=HEAD):
	# A piece of the head's shape between two edges, each an elevation at every bearing
	t = np.linspace(0, 1, rows)[:, None]
	p = np.array([middle + bearing(half, azimuth, low + (high - low) * k) for k in t[:, 0]])
	m.loft("pilot", name, p, finish, inside=np.asarray(middle, float))
	return p


def trunk(m):
	# Hips to neck: aft, up, half width, half depth
	rows = curve([(-122, 34, 168, 96), (-124, 96, 186, 118), (-122, 200, 172, 114), (-126, 320, 170, 118), (-136, 420, 182, 130), (-136, 500, 192, 124), (-122, 556, 184, 102), (-110, 598, 140, 84), (-114, 640, 84, 72), (-128, 676, 66, 64)], 6)
	way = np.gradient(rows[:, :2], axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	turn = np.linspace(0, 2 * np.pi, 40, endpoint=False)
	power = lambda v: np.sign(v) * np.abs(v) ** 0.84
	folds = lambda i: 1 + 0.010 * np.sin(1.9 * i + 2 * turn) + 0.008 * np.sin(3.1 * i - 3 * turn + 1) + 0.005 * np.sin(5 * turn + 0.7 * i)      # the cloth's
	rings = []
	for i, ((a, u, b, d), w) in enumerate(zip(rows, way)):
		x, y = d * folds(i) * power(np.cos(turn)), b * folds(i) * power(np.sin(turn))
		rings.append(np.array([seated(a + q * w[1], r, u - q * w[0]) for q, r in zip(x, y)]))
	m.loft("pilot", "trunk", rings, "crew_suit", closed=True)
	m.cap("pilot", "trunk.seat", rings[0], "crew_suit", seated(-122, 0, 200))
	m.cap("pilot", "trunk.neck", rings[-1], "crew_suit", seated(-122, 0, 400))

	def front(y, u, proud):
		# A place on the chest
		a, b, d = (np.interp(u, rows[:, 1], rows[:, k]) for k in (0, 2, 3))
		return seated(a - d * (1 - min(abs(y) / b, 0.985) ** (2 / 0.84)) ** (0.84 / 2) - proud, y, u)

	for side, word in SIDES:
		m.box("pilot", f"pocket.{word}", front(side * 104, 470, 3), (6, 37, 43), "crew_flap", FRAME.way(np.eye(3)), bevel=5)
		# the seat's shoulder straps to the clasp, their red and white buckles high on the chest, and the leg straps to it
		over = curve([(74, 640), (84, 586), (86, 520), (78, 430), (62, 340), (42, 250), (20, 176)], 6)
		deep = lambda u: 9 + 26 * np.exp(-(((u - 600) / 50) ** 2))
		m.loft("pilot", f"strap.{word}", np.array([[front(side * (y + k * 23), min(u, 596), deep(u)) + (seated(0, 0, max(u - 596, 0)) - seated(0, 0, 0)) for k in (-1, 0, 1)] for y, u in over]), "crew_strap", inside=seated(-120, side * 40, 380))
		m.box("pilot", f"strap.buckle.{word}", front(side * 85, 505, 22), (8, 29, 36), "crew_red", FRAME.way(np.eye(3)), bevel=6)
		m.box("pilot", f"strap.plate.{word}", front(side * 85, 505, 32), (3, 16, 26), "crew_strap", FRAME.way(np.eye(3)), bevel=4)
		m.box("pilot", f"strap.slide.{word}", front(side * 72, 392, 14), (4, 26, 18), "crew_steel", FRAME.way(np.eye(3)), bevel=3)
		tie = curve([seated(-104, side * 74, 632), (seated(-104, side * 70, 632) + BACK((-20, side * 52, 590))) / 2 + [0, 0, 10], BACK((-4, side * 46, 584))], 5)      # on over the shoulder to the seat
		m.loft("pilot", f"strap.tie.{word}", np.array([[p + [0, k * 23, 0] for k in (-1, 0, 1)] for p in tie]), "crew_strap", inside=seated(-104, side * 70, 300))
		lap = curve([(18, 170), (70, 150), (120, 118), (164, 78)], 6)
		m.loft("pilot", f"strap.lap.{word}", np.array([[front(side * y, u + k * 21, 10) for k in (-1, 1)] for y, u in lap]), "crew_strap", inside=seated(-120, 0, 120))
	collar = curve([seated(-190, 0, 650), seated(-160, 66, 660), seated(-98, 74, 668), seated(-60, 0, 672), seated(-98, -74, 668), seated(-160, -66, 660), seated(-190, 0, 650)], 6)
	m.tube("pilot", "collar", collar, 14, "crew_suit", columns=10)
	limb(m, "neck", [(*seated(-118, 0, 640), 62), (*seated(-140, 0, 690), 59), (*(HEAD + [26, 0, -62]), 61), (*(HEAD + [16, 0, -30]), 60)], "crew_neck", 20)
	m.tube("pilot", "clasp", [front(0, 176, 6), front(0, 176, 34)], [40, 36], "crew_steel", columns=22)


def helmet(m):
	half = np.array([140.0, 124.0, 134.0])
	azimuth = np.linspace(-180, 180, 73)
	reach = np.abs(azimuth)
	ease = lambda a, b: np.clip((reach - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((reach - a) / (b - a), 0, 1))
	edge = 24 - 78 * ease(52, 80) + 16 * ease(100, 150)      # its lower edge: over the brow, down before the ears and round the nape
	p = shell_(m, "helmet", half, "crew_helmet", azimuth, edge, np.full(73, 88.5), 20)
	m.cap("pilot", "helmet.crown", p[-1], "crew_helmet", HEAD)
	m.tube("pilot", "helmet.edge", np.vstack([p[0], p[0][:1]])[:-1], 6.5, "crew_edge", columns=8)
	# what the opening shows: the face, and the smoked visor let down before it
	bow = np.linspace(-84, 84, 31)
	shell_(m, "helmet.lining", half - 8, "crew_edge", np.linspace(-120, 120, 41), np.full(41, -58.0), np.full(41, 34.0), 12)
	shell_(m, "face", (112, 88, 100), "crew_face", bow, np.full(31, -66.0), np.full(31, 30.0), 12, HEAD + [-6, 0, 0])
	low = -21 + 13 * (bow / 84) ** 2 + 8 * np.exp(-(bow / 14) ** 2)      # cut up over the nose
	shell_(m, "visor", half + [3, -3, 2], "crew_visor", bow * 0.94, low, np.full(31, 30.0), 12)
	for side, word in SIDES:
		m.tube("pilot", f"helmet.pivot.{word}", [HEAD + [-8, side * 118, 14], HEAD + [-8, side * 131, 14], HEAD + [-8, side * 136, 14]], [21, 21, 15], "crew_edge", columns=18)
		m.tube("pilot", f"mask.strap.{word}", curve([HEAD + [2, side * 120, -58], HEAD + [-52, side * 98, -74], HEAD + [-104, side * 44, -80]], 5), 8, "crew_edge", columns=8)
		for k, (a, e) in enumerate(((24, 58), (52, 54), (82, 50), (28, 74))):      # the air holes over the crown
			at = bearing(half, side * a, e)
			way = at / half ** 2
			way /= np.linalg.norm(way)
			m.tube("pilot", f"helmet.hole.{word}.{k}", [HEAD + at - way * 2, HEAD + at + way * 1.2], [9, 8.4], "crew_edge", columns=12)
	at = bearing(half, 0, 46)
	way = at / half ** 2
	way /= np.linalg.norm(way)
	turn = np.array([way, [0, 1.0, 0], np.cross(way, [0, 1.0, 0])])
	m.box("pilot", "helmet.bracket", HEAD + at + way * 7, (9, 21, 18), "crew_steel", turn, bevel=3)
	m.box("pilot", "helmet.bracket.slot", HEAD + at + way * 16.5, (3, 10, 13), "crew_edge", turn, bevel=2)
	# the oxygen mask, its valve, and its hose down over the chest to the seat's starboard side
	limb(m, "mask", [(*(HEAD + [-76, 0, -44]), 40), (*(HEAD + [-104, 0, -62]), 45), (*(HEAD + [-130, 0, -84]), 39), (*(HEAD + [-143, 0, -106]), 28)], "crew_mask", 20)
	m.tube("pilot", "mask.valve", [HEAD + [-138, 0, -98], HEAD + [-150, 0, -124]], [30, 27], "crew_edge", columns=18)
	start = HEAD + [-146, 0, -116]
	line = curve([start, start + [-8, 6, -62], seated(-306, 22, 520), seated(-318, 46, 420), seated(-300, 78, 325), seated(-262, 132, 250), seated(-180, 200, 190), seated(-120, 226, 120)], 10)
	m.tube("pilot", "mask.hose", line, 16 + 1.8 * np.cos(np.arange(len(line)) * np.pi), "crew_hose", columns=12)


def bent(a, b, first, second, toward):
	# Where a limb of two lengths between two places bends, on the side of `toward`
	way, far = (b - a) / np.linalg.norm(b - a), np.linalg.norm(b - a)
	along = np.clip((first ** 2 - second ** 2 + far ** 2) / (2 * far), 0, first)
	side = np.asarray(toward, float) - way * (np.asarray(toward, float) @ way)
	return a + way * along + side / np.linalg.norm(side) * np.sqrt(max(first ** 2 - along ** 2, 0))


def limbs(m, pit):
	stick, throttle = (np.mean([v[0] for k, v in pit.grips.items() if k.startswith(word)], axis=0) for word in ("stick", "throttle"))
	stick = stick - [0, 0, 40]
	for side, word, hand in ((1, "right", stick), (-1, "left", throttle)):
		shoulder = seated(-122, side * 172, 540)
		wrist = hand + (np.array([92.0, 34, 20]) if side > 0 else np.array([96.0, 4, 34]))
		elbow = bent(shoulder, wrist, 300, 262, (0.5, side * 0.9, -1))
		limb(m, f"arm.{word}", [(*seated(-114, side * 66, 600), 46), (*seated(-118, side * 124, 582), 61), (*shoulder, 70), (*(shoulder * 0.55 + elbow * 0.45 + [0, side * 12, 0]), 65), (*elbow, 57), (*(elbow * 0.5 + wrist * 0.5), 52), (*wrist, 41)], "crew_suit", 24, 0.032)
		limb(m, f"cuff.{word}", [(*(wrist + (elbow - wrist) * 0.05), 38), (*wrist, 37), (*(wrist * 0.6 + hand * 0.4), 35), (*(wrist * 0.25 + hand * 0.75 + [0, side * 6, 8]), 41), (*(hand + [-8, side * 16, 10]), 38), (*(hand + [-30, side * 14, 6]), 23)], "crew_glove", 16)
		for k in range(4 if side > 0 else 3):      # the fingers round the grip
			top = hand + [-22, 0, 26 - 19 * k]
			limb(m, f"finger.{word}.{k}", [(*(top + [34, side * 34, 2]), 11), (*(top + [4, side * 34, 0]), 11.5), (*(top + [-26, side * 12, 0]), 11), (*(top + [-24, side * -14, 0]), 10), (*(top + [-4, side * -28, 0]), 8.5)], "crew_glove", 10)
		foot = np.array([3612.0, side * 150, 470.0])      # the ball of it on the pedal
		ankle, hip = foot + [104, 0, -58], seated(-122, side * 92, 92)
		knee = bent(hip, ankle, 432, 425, (0, side * 0.32, 1))
		limb(m, f"leg.{word}", [(*hip, 96), (*(hip * 0.6 + knee * 0.4), 92), (*(hip * 0.2 + knee * 0.8), 78), (*(knee + [-14, 0, 2]), 70), (*(knee * 0.68 + ankle * 0.32 + [-12, 0, -8]), 66), (*(knee * 0.25 + ankle * 0.75), 57), (*(ankle + [6, 0, 34]), 50)], "crew_suit", 24, 0.026)
		limb(m, f"boot.{word}", [(*(ankle + [8, 0, 76]), 56), (*(ankle + [8, 0, 10]), 56), (*(ankle + [-20, 0, -34]), 52), (*(foot + [20, 0, -26]), 47), (*(foot + [-6, 0, 34]), 42), (*(foot + [-14, 0, 72]), 26)], "crew_boot", 16)
		over = hip * 0.45 + knee * 0.55
		way = (knee - hip) / np.linalg.norm(knee - hip)
		out = np.array([0, side * 1.0, 0]) - way * way[1] * side
		out /= np.linalg.norm(out)
		m.box("pilot", f"pocket.leg.{word}", over + out * 78, (55, 8, 42), "crew_flap", np.array([way, out, np.cross(way, out)]), bevel=5)


def seen():
	# What the exterior carries under its glass: {node: part}, places in Blender's axes, metres
	m = kit.Pit()
	pit = interior(m)
	trunk(m)
	helmet(m)
	limbs(m, pit)
	parts = {}
	for name in ("cockpit", "cockpit_canopy", "pilot"):
		part = m.parts[name]
		p = build.blender(part.vertices)
		if not np.isfinite(p).all():
			raise ValueError(f"{name}: places that are not numbers")
		part.vertices, part.flat = [tuple(v) for v in p], [np.asarray(q, float) / 1000 for q in part.flat]
		parts[name] = part
	return parts


def triangles(part):
	# A part's faces as triangles in the engine's axes, and the face each is of
	place = np.array(part.vertices)[:, [0, 2, 1]] * [1, 1, -1]
	corners = np.array([(f[0], f[k], f[k + 1], n) for n, f in enumerate(part.faces) for k in range(1, len(f) - 1)])
	return place[corners[:, :3]], corners[:, 3]


def left(part, keep):
	# A part without the faces not kept
	mesh.left(part, mesh.together(part, keep))


def share(island, finish):
	# How fine a part's paint is beside the pilot's: the seat's most, what lies low or ahead least
	if not island.startswith("pit."):
		return 1.0
	word = island.split(".")[1]
	return (1.0 if word == "seat" else 0.7 * build.SHELL.get(word, 0.8)) * (0.4 if finish == "dark" else 1.0)


def laid(parts, draft, folder):
	# seen()'s nodes made in the exterior's scene, places from the airframe's origin: {node: Blender's object}
	from cockpit import blend

	plain = lambda finish: "combiner" if finish == "glass" else None
	sheet = lambda node, island, finish: plain(finish) or "cockpit"
	unknown = {f for p in parts.values() for f in p.finishes} - set(lining.COLOURS)
	if unknown:
		raise ValueError(f"finishes without a colour: {sorted(unknown)}")
	every = lambda node: True
	dress = blend.Dress("su57_crew", {"cockpit": SHEET}, sheet, share, lining.COLOURS, lining.SURFACES, lining.Paint(), reach=1.2, shaded=2048, poses={"rest": ({}, every, every)}, facing=True, worn=True)
	return blend.laid(parts, {}, dress, draft, folder and folder / "crew")
