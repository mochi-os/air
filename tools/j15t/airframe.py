# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-15T's outer shape as functions and grids of points, in the measuring
# frame (frame.py): station aft of the radome's tip, height over the reference
# line, side to starboard, metres. The numbers are facts.json's. numpy only:
# build.py makes the mesh, overlay.py draws it over the photos.
#
# The body is one skin. Each section joins the shapes that make it up there
# (the nose and spine's tube, the strake and wing centre's deck, the nacelle,
# the tail boom, the shelf beside the sting) and fills the hollows between them
# (mesh.joined). The intake's cowl ahead of it, and the sting, booms and
# nozzles behind it, carry on the same shapes alone.
import hashlib, json, math, multiprocessing, os, sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mesh  # noqa: E402

FACTS = json.load(open(os.path.join(HERE, "facts.json")))
LINES = FACTS["lines"]
WING = FACTS["wing"]


def curved(points, column=1):
	# A monotone cubic (Fritsch-Carlson) through points, held level past its ends
	p = np.asarray(points, float)
	x, y = p[:, 0], p[:, column]
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	m = np.concatenate([[d[0]], np.where(d[:-1] * d[1:] > 0, 2 * d[:-1] * d[1:] / np.where(d[:-1] + d[1:] == 0, 1, d[:-1] + d[1:]), 0), [d[-1]]])

	def at(v):
		v = np.clip(np.asarray(v, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, v, side="right") - 1, 0, len(h) - 1)
		t = (v - x[i]) / h[i]
		return (1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h[i] * m[i + 1]

	return at


def straight(points):
	# A line through two points, run on past both
	(a, b), (c, d) = points
	return lambda v: b + (np.asarray(v, float) - a) * (d - b) / (c - a)


def ease(x, a, b):
	t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


# --- wing -------------------------------------------------------------------
LEADING, TRAILING = straight(WING["leading"]), straight(WING["trailing"])
SLAT, FLAP = straight(WING["slat_hinge"]), straight(WING["flap_hinge"])
_leading_height, _nose_height, _trailing_height, _thickness = (curved(WING[k]) for k in ("leading_height", "nose_height", "trailing_height", "thickness"))


def aerofoil(x):
	# Half thickness of a four-figure section one chord long, shut at its trailing edge
	x = np.clip(x, 0, 1)
	return 5 * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)


def wing(s, z, side):
	# The wing's surface, side 1 its upper and -1 its lower: heights at stations and sides
	lead, trail = LEADING(z), TRAILING(z)
	s = np.asarray(s, float)
	x = (s - lead) / (trail - lead)
	turned = (_leading_height(z) - _nose_height(z)) * (1 - ease(s, lead, SLAT(z)))      # its nose hangs down ahead of the leading flap's hinge
	return _leading_height(z) * (1 - x) + _trailing_height(z) * x - turned + side * _thickness(z) * (trail - lead) * aerofoil(x)


# --- the body's parts, each a closed outline in a section ---------------------
TOP = curved(LINES["top"]["points"] + LINES["hidden_top"]["points"] + LINES["spine"]["points"])
BOTTOM, HALF, MIDDLE = (curved(LINES[k]["points"]) for k in ("bottom", "half", "middle"))
STRAKE, STRAKE_HEIGHT = curved(LINES["strake"]["points"]), curved(LINES["strake"]["points"], 2)
UPPER = curved([(0, 2.24), (2.6, 2.15), (3.6, 2.12), (4.2, 1.93), (4.9, 1.88), (5.5, 1.87), (6.3, 2.05), (7.0, 2.27), (7.8, 2.42), (8.6, 2.32), (9.4, 2.2), (10.5, 2.05), (13, 2.0), (21.9, 2.0)])      # 3.5 to 6.3 with the hidden top (facts), from 7.8 to 9 from 1518-headon's outline
LOWER = curved([(0, 1.88), (5.5, 1.95), (9, 2.0), (21.9, 2.0)])
DECK = curved([(3.4, -0.1), (4.3, -0.06), (6.0, 0.1), (8.0, 0.29), (9.5, 0.38), (11.5, 0.41), (12.6, 0.395), (13.5, 0.36), (14.5, 0.27), (15.6, 0.12), (16.6, 0.0), (17.0, -0.032), (17.4, -0.06), (17.8, -0.082), (18.2, -0.1), (18.72, -0.125), (19.3, -0.15)])      # aft of 16.6 its crease on the engine in 06-top-rear
KEEL = curved([(3.4, -0.2), (4.3, -0.22), (6, -0.24), (8.0, -0.32), (9, -0.31), (19.3, -0.28)])
SQUARE = curved([(3.4, 1.5), (7, 1.7), (9.5, 2.4), (11, 3.0), (13, 3.0), (19.3, 3.0)])
TURN = np.arange(64) * 2 * math.pi / 64


KEPT = os.path.join(HERE, "references", "sections")   # joined sections, kept by what they are made from
CODE = hashlib.sha1(open(os.path.join(HERE, "mesh.py"), "rb").read()).digest()


def joined(stages, step=mesh.STEP):
	# mesh.joined(), each result kept on disk, so a change to the shape works out only the stations it moves
	key = hashlib.sha1(CODE + repr(step).encode())
	for shapes, radius in stages:
		key.update(repr((len(shapes), round(radius, 9))).encode())
		for shape in shapes:
			key.update(np.round(np.asarray(shape, float), 9).tobytes())
	path = os.path.join(KEPT, key.hexdigest() + ".npy")
	try:
		return np.load(path)
	except (OSError, ValueError):
		pass
	out = mesh.joined(stages, step)
	os.makedirs(KEPT, exist_ok=True)
	part = f"{path[:-4]}.{os.getpid()}.npy"
	np.save(part, out)
	os.replace(part, path)
	return out


def rounded(turn, half, top, bottom, middle, upper=2.0, lower=2.0):
	c, d = np.cos(turn), np.sin(turn)
	n = np.where(c > 0, upper, lower)
	reach = np.where(c > 0, top - middle, middle - bottom)
	return np.stack([half * np.sign(d) * np.abs(d) ** (2 / n), middle + reach * np.sign(c) * np.abs(c) ** (2 / n)], -1)


def tube(s):
	return rounded(TURN, max(float(HALF(s)), 1e-4), float(TOP(s)), float(BOTTOM(s)), float(MIDDLE(s)), float(UPPER(s)), float(LOWER(s)))


ROOT = 9.2                   # where the strake's sharp edge starts to open into the wing's root, a corner above and below
_edge = [curved(LINES["root"]["points"], k) for k in (1, 2, 3)]      # behind the canard: its side, height, and how tall it stands
NOSE = 10.72                 # where it comes to the leading flap's nose, whose inner end stands against it from there to the hinge
HINGE = LINES["root"]["points"][-1][0]


def edge(s):
	# Where the deck ends: its side, and its upper and lower heights there. Ahead of
	# the wing it is the strake's sharp edge, which dips behind the canard and flares
	# out to the leading flap's nose; then a flat face with the wing's own section,
	# that the flap's end stands against; and behind the flap's hinge, the root the
	# wing's own panels carry on from
	if s < 8.27:
		return float(STRAKE(s)), float(STRAKE_HEIGHT(s)), float(STRAKE_HEIGHT(s))
	if s >= HINGE:
		z = min(2.04 + (s - 11.37) / (15.37 - 11.37) * (6.87 - 2.04), WING["root"])
		return z, float(wing(s, z, 1)), float(wing(s, z, -1))
	z, high, tall = (float(f(s)) for f in _edge)
	if s < NOSE:
		return z, high, high - (tall if s > ROOT else 0.0)
	upper, lower = float(wing(s, z, 1)), float(wing(s, z, -1))
	return z, upper, min(lower, upper - tall)


# Where the curves its top and underside follow out from the middle would end if they did not turn to that edge (station, side, upper
# and lower height): a straight climb from the strake to the wing's root
BROW = [(8.27, 1.95, -0.011, -0.011), (8.5, 1.95, -0.008, -0.008), (8.75, 1.951, 0.001, 0.001), (9.0, 1.952, 0.015, 0.015), (9.25, 1.954, 0.032, 0.029), (9.5, 1.955, 0.049, 0.034), (9.75, 1.957, 0.067, 0.042),
	(10.0, 1.958, 0.082, 0.051), (10.2, 1.959, 0.092, 0.056), (10.35, 1.96, 0.0985, 0.059), (10.5, 1.96, 0.108, 0.065), (10.62, 1.963, 0.127, 0.069), (10.75, 1.976, 0.158, 0.031), (10.88, 1.99, 0.188, 0.010),
	(11.0, 2.002, 0.210, -0.003), (11.1, 2.012, 0.221, -0.012), (11.2, 2.0225, 0.230, -0.019), (11.3, 2.033, 0.238, -0.025), (HINGE, 2.039, 0.242, -0.028)]
_brow = [curved(BROW, k) for k in (1, 2, 3)]
FOLD = curved(LINES["root"]["band"])      # how far in from the edge it turns


_soft = curved([(s, edge(s)[2]) for s in (9.9, 10.05, 10.2, 11.05, 11.15, 11.3)])      # the underside's outer end but for the flap's nose, which starts at once and dies out this far in
IN = 0.14


STEP = 15.37, 15.385         # behind the flap's hinge the wing's root ends, and the boom's side runs on inside the flap's inner end


def deck(s):
	# The strake, the wing's centre and what fairs them to the body, one plate
	end, upper, lower = edge(s)
	if s > STEP[0]:   # behind the wing it steps in inside the boom, whose own corner stands beside the flap
		t = float(ease(s, *STEP))
		end, upper, lower = end + (float(BOOM_OUT(s)) - 0.1 - end) * t - 0.3 * float(ease(s, 17.1, 18.2)), upper + (float(BOOM_TOP(s)) - 0.012 - upper) * t, lower + (-0.1 - lower) * t
	turned = 8.27 < s < HINGE
	z = end * np.linspace(-1, 1, 201 if turned else 41 if s <= SHOULDER[0] else 321)
	out = np.abs(z)
	share = out / end
	if turned:
		broad, high, deep = (float(f(s)) for f in _brow)
		run = lambda v: high + (float(DECK(s)) - high) * (1 - (v / broad) ** float(SQUARE(s)))
		wide = float(FOLD(s))
		top = run(out) - (run(end) - upper) * np.clip((out - end + wide) / wide, 0, 1) ** 1.5
	else:
		top = upper + (float(DECK(s)) - upper) * (1 - share ** float(SQUARE(s)))
	if s > SHOULDER[0]:
		top = np.where(z > 1.257, shouldered(s, np.stack([z, top], 1)), top)
	low = lower + (float(KEEL(s)) - lower) * (1 - share**1.1)
	if turned:      # straight from the edge in to where the intake's wall meets it, and there as low as that
		side = float(cheek(s, float(EDGE(s)), 1)[0])
		under = lambda v: deep + (float(KEEL(s)) - deep) * (1 - (v / broad) ** 1.1) - float(SLOPE(s)) * ease(v, side - 0.3, side - 0.08)
		level = float(_soft(s)) if 10.2 < s < 11.05 else lower
		low = np.where(out > side, under(side) + (level - under(side)) * np.clip((out - side) / (end - side), 0, 1), under(out)) + (lower - level) * (1 - ease(end - out, 0, IN))
	low = np.minimum(low, top - 1e-4)
	return np.vstack([np.stack([z, top], 1), np.stack([z, low], 1)[::-1]])


# The nacelle: a canted box at the intake, round at the engine
_nacelle = [
	# station, middle (side, height), half width, half height, squareness, lean (degrees)
	(9.0, 1.085, -0.735, 0.395, 0.485, 14, 8.6),
	(10.6, 1.115, -0.70, 0.400, 0.52, 14, 8.4),
	(11.2, 1.150, -0.665, 0.415, 0.60, 12, 8.0),
	(12.4, 1.215, -0.62, 0.480, 0.66, 7, 6.5),
	(13.6, 1.250, -0.55, 0.590, 0.72, 4, 3.5),
	(15.0, 1.257, -0.50, 0.680, 0.745, 2.7, 1.0),
	(16.5, 1.257, -0.485, 0.725, 0.725, 2.2, 0),
	(18.0, 1.257, -0.47, 0.715, 0.70, 2.0, 0),
	(18.9, 1.257, -0.45, 0.668, 0.668, 2.0, 0),
	(19.5, 1.257, -0.435, 0.646, 0.644, 2.0, 0),
]
NACELLE = [curved([(r[0], r[k]) for r in _nacelle]) for k in range(1, 7)]
# Under the housing and the sting's shelf, which hide where the change comes, it is narrower and stands more upright:
# station, half width outboard and inboard, squareness. The outboard side from six small marks met by four photos and the
# daylight beside both legs in 1518-headon, 20 mm apart; the inboard from two marks met by 1518-below-official and
# 1518-below-rear-stbd, 15.45 and 16.37 (references/research/flank-2026-12-23)
_flank = [
	(9.0, 0.395, 0.395, 14),
	(10.6, 0.400, 0.400, 14),
	(11.2, 0.415, 0.415, 12),
	(12.0, 0.430, 0.455, 8.5),
	(12.4, 0.435, 0.480, 7),
	(13.0, 0.447, 0.525, 5.3),
	(13.6, 0.463, 0.570, 4.2),
	(14.3, 0.503, 0.605, 3.5),
	(15.0, 0.540, 0.622, 3.0),
	(15.5, 0.575, 0.630, 2.75),
	(15.95, 0.617, 0.634, 2.5),
	(16.4, 0.643, 0.643, 2.25),
	(17.0, 0.690, 0.690, 2.1),
	(17.76, 0.713, 0.713, 2.0),
	(18.9, 0.668, 0.668, 2.0),
	(19.5, 0.646, 0.646, 2.0),
]
OUTBOARD, INBOARD, UPRIGHT = (curved([(r[0], r[k]) for r in _flank]) for k in range(1, 4))
NARROWS = -0.17, -0.30      # the heights between which the one width becomes the other


# The walls beside the intake: a place on each (side, station, height), how far out it runs a metre aft and a metre up, and where it
# has eased into the section's own side. The outboard one through the mouth's corners, the chevron's, the screens', the yellow strips', the
# stencil box's and the round port's, each met by three to eight photos, 10 mm; the inboard through the mouth's alone, 20 mm
# (references/research/mouth-2026-12-23)
WALLS = {"outboard": (1.334, 9.039, -0.225, 0.0733, -0.089, 12.4, 13.8), "inboard": (0.592, 9.089, -0.303, 0.019, -0.155, 10.75, 12.4)}


def cheek(s, h, way):
	# How far out the flat side stands at a height, outboard (way 1) or inboard (-1), and how far that is from the section's own side
	side, height, half, _, _, lean = (f(s) for f in NACELLE)
	c, d = np.cos(np.radians(lean)), np.sin(np.radians(lean))
	own = side + way * half * c - (h - height - way * half * d) * d / c
	z0, s0, h0, along_, up, first, last = WALLS["outboard" if way > 0 else "inboard"]
	off = (z0 + along_ * (s - s0) + up * (h - h0) - own) * (1 - ease(s, first, last))
	return own + off, off


def walled(s, h, z, share):
	# A section's places brought onto its flat walls, each by its share of the half width
	return z + cheek(s, h, 1)[1] * np.clip(share, 0, 1) + cheek(s, h, -1)[1] * np.clip(-share, 0, 1)


def nacelle(s, turn=TURN, grown=0.0):
	# Its outline at a station, or at each angle's own station
	side, height, half, reach, square, lean = (f(s) for f in NACELLE)
	p = rounded(turn, half + grown, reach + grown, -reach - grown, 0, square, UPRIGHT(s))
	p[:, 0] *= 1 + (np.where(p[:, 0] > 0, OUTBOARD(s), INBOARD(s)) / half - 1) * ease(-height - p[:, 1], -NARROWS[0], -NARROWS[1])
	c, d = np.cos(np.radians(lean)), np.sin(np.radians(lean))
	z, h = side + p[:, 0] * c - p[:, 1] * d, height + p[:, 0] * d + p[:, 1] * c
	return np.stack([walled(s, h, z, p[:, 0] / half), h], -1)


def crown(s, z):
	# The height of the nacelle's upper side at a place out from the body
	_, height, half, reach, square, _ = (float(f(s)) for f in NACELLE)
	return height + reach * (1 - min(abs(z - 1.257) / half, 1.0) ** square) ** (1 / square)


BOOM_TOP = curved([(9.5, 0.06), (10.2, 0.056), (10.6, 0.062), (10.75, 0.035), (11.0, 0.02), (14.5, 0.13), (15.4, 0.205), (16.0, 0.175), (16.46, 0.138), (17.1, 0.09), (18.6, 0.086), (18.85, 0.079), (18.95, 0.063), (19.0, 0.047), (19.06, 0.026)])
# The bulge's nose: its low side where it meets the intake's wall from 10.2 to 11.4, met by 1518-below-official and 1518-approach-stbd-hires within 30 mm, and
# its outer side to 11.1 along the crease it leaves the strake's underside at, from the first, 60 mm (references/research/mouth-2026-12-23/bulgeline.py);
# its tip, behind the wall's top edge, guessed. Ahead of it the strake's underside slopes down to that edge, how far, 30 mm, from the dark
# line left between them in 14-airbrake-stbd, 1518-gear-down-stbd and 1518-below-official
SLOPE = curved([(9.53, 0.0), (9.6, 0.06), (9.72, 0.13), (10.0, 0.125), (10.3, 0.105), (10.7, 0.07), (11.3, 0.0)])
BOOM_LOW = curved([(9.8, 0.0), (10.0, -0.13), (10.18, -0.185), (10.28, -0.21), (10.4, -0.24), (10.55, -0.28), (10.65, -0.31), (10.9, -0.36), (11.12, -0.395), (11.42, -0.43), (11.8, -0.56), (12.4, -0.63), (13.2, -0.64), (14.5, -0.625), (15.5, -0.61), (16.5, -0.62), (18.4, -0.64), (19.06, -0.6)])
# Its top from 15.4 to 16.5 lies level with the flap beside it.
# Its side from 11.4 to 15.6 where the shut housing meets the wing in 2024-pair-below and trio-below, gear up (references/research/doors-2026-12-22/rootcast.py):
# with the gear down the open doors stand 0.2 m outside it
BOOM_OUT = curved([(9.8, 1.38), (10.1, 1.42), (10.28, 1.46), (10.44, 1.53), (10.63, 1.64), (10.79, 1.73), (10.97, 1.82), (11.14, 1.91), (11.4, 2.12), (11.65, 2.20), (11.8, 2.21), (12.8, 2.18), (13.4, 2.19), (14.2, 2.22), (15.0, 2.27), (15.6, 2.32), (16.1, 2.32), (16.7, 2.265), (18.6, 2.267), (19.06, 2.27)])
BOOM_IN = curved([(9.8, 1.28), (10.8, 1.3), (18.6, 1.5), (19.06, 1.55)])
BOOM_SQUARE = curved([(9.8, 2.2), (10.3, 1.9), (10.6, 1.5), (11.0, 1.7), (11.4, 2.25), (13.0, 2.4), (15.5, 3.0), (17.0, 5.0), (19.06, 5.0)])
# Its shoulder, a band beside the engine under the wall that carries the fin's inner face down, from 06-top-rear, 06-planform-top and
# 06-above-port, the wall's side from both booms in 1516-trap-rear-port (references/research/shoulder-2026-12-23/shoulder8.py, rootband.py):
# the wall's side, how high the band lies at its foot, and how high it meets the engine's bare metal
RIDGE = curved([(15.5, 2.2), (16.46, 2.165), (17.2, 2.155), (18.0, 2.155), (19.06, 2.15)])
LEDGE = curved([(16.0, 0.16), (16.46, 0.095), (17.0, -0.015), (17.4, -0.08), (17.8, -0.165), (18.2, -0.24), (18.6, -0.30), (18.9, -0.325), (19.06, -0.33)])
SEAT = curved([(15.5, -0.068), (16.0, -0.083), (16.46, -0.11), (17.0, -0.172), (17.4, -0.21), (17.7, -0.26), (18.0, -0.315), (18.4, -0.345), (18.72, -0.367), (19.06, -0.38)])
SHOULDER = 15.5, 16.46      # it grows out of the flat deck ahead of the metal
GATHER = 13.2, 15.4          # where the skin's columns draw over to its corners, before there is a corner for them to cross
CAP = 0.11, 0.06             # the wall's round top, how tall and how wide


def beside(s, h):
	# How far out the nacelle's outboard side stands at a height
	_, height, half, reach, square, _ = (float(f(s)) for f in NACELLE)
	half += (float(OUTBOARD(s)) - half) * float(ease(-h, -NARROWS[0], -NARROWS[1]))
	return 1.257 + half * (1 - min(abs(h - height) / reach, 1.0) ** square) ** (1 / square)


CREASE = curved([(s, beside(s, float(SEAT(s)))) for s in np.linspace(15.5, 19.06, 37)])


def brow(s):
	# How square the boom's upper corners are: sharp beside the flap and the fin's foot, rounder at its end
	square = float(BOOM_SQUARE(s))
	return square + (8.0 - square) * float(ease(s, 14.9, STEP[0])) - 3.5 * float(ease(s, 18.6, 19.05))


def boom(s, count=160):
	# The main gear's housing beside the nacelle, and the tail boom it becomes
	top, low, out, within, square = (float(f(s)) for f in (BOOM_TOP, BOOM_LOW, BOOM_OUT, BOOM_IN, BOOM_SQUARE))
	low = min(low, top - 0.02)
	upper = brow(s)
	fine = s > SHOULDER[0]
	middle = (top + low) / 2
	middle += (-0.01 - middle) * (1 - float(ease(s, 10.9, 11.5)))      # the nose is widest up where it leaves the strake
	p = rounded(np.arange(720) * math.pi / 360 if fine else TURN, (out - within) / 2, top, low, middle, upper, square)
	p = p + [(out + within) / 2, 0]
	if not fine:
		return p
	over = (p[:, 0] < float(RIDGE(s))) | (p[:, 1] > (top + low) / 2)
	p[over, 1] = np.maximum(shouldered(s, p[over]), low)
	_, foot, wall, crest = corners(s)
	k = int(np.argmax(p[:, 0] >= foot[0]))
	j = int(np.argmax(p[:, 0] >= crest[0]))
	lines = np.vstack([p[:k], [foot]]), np.array([foot, wall]), np.vstack([[wall], p[k:j], [crest]]), np.vstack([[crest], p[j:], p[:1]])
	counts = [round(count * share) for share in (0.09, 0.06, 0.06)]      # each corner keeps its point from station to station
	return np.vstack([mesh.even(line, n + 1)[:-1] for line, n in zip(lines, [*counts, count - sum(counts)])])


def wall(s):
	# The shoulder's wall: its side, the height at its foot, and how tall the round over it is
	top = float(BOOM_TOP(s))
	ledge = min(float(LEDGE(s)), top - 0.004)
	return float(RIDGE(s)), ledge, min(CAP[0], 0.7 * (top - ledge))


def shouldered(s, p):
	# Heights of points on an upper side, held under the boom's shoulder
	top = float(BOOM_TOP(s))
	ridge, ledge, tall = wall(s)
	crease = float(CREASE(s))
	foot = crown(s, crease)
	round_ = np.clip(1 - (p[:, 0] - ridge) / CAP[1], 0, 1)
	band = np.maximum(ledge + (p[:, 0] - ridge) * (ledge - foot) / (ridge - crease), foot - 0.03)      # no lower inside the engine
	limit = np.where(p[:, 0] < ridge, band, top - tall * (1 - np.sqrt(1 - round_**2)))
	return np.minimum(p[:, 1], np.maximum(p[:, 1], top) + (limit - np.maximum(p[:, 1], top)) * float(ease(s, *SHOULDER)))


def corners(s):
	# The shoulder's corners in a section: where it meets the engine, the wall's foot, where its round begins and where that ends
	top, out, within, low = (float(f(s)) for f in (BOOM_TOP, BOOM_OUT, BOOM_IN, BOOM_LOW))
	ridge, crease = float(RIDGE(s)), float(CREASE(s))
	own = lambda z: (top + low) / 2 + (top - low) / 2 * (1 - abs((z - (out + within) / 2) / ((out - within) / 2)) ** brow(s)) ** (1 / brow(s))
	at = [(ridge - 1e-7, own(ridge)), (ridge, own(ridge)), (ridge + CAP[1], own(ridge + CAP[1]))]
	h = shouldered(s, np.array(at))
	return np.array([(crease, crown(s, crease)), *((z, y) for (z, _), y in zip(at, h))])


SHELF = curved([(14.0, 0.45), (15.5, 0.76), (18.3, 0.82), (18.9, 0.82)])


def shelf(s):
	# What fills the space between the sting and the engines under the deck, its edge inside the engine
	top = min(-0.05, float(DECK(s)) - 0.02)
	return rounded(TURN, float(SHELF(s)), top, -0.285, (top - 0.285) / 2, 3.0, 5.0)


JOIN, PART = 10.75, 18.72     # where the nacelle joins the body's skin, and where it parts again into sting, booms and nozzles
WIDE = curved([(0, 0.0), (3.4, 0.05), (4.5, 0.35), (7.0, 0.8), (10.0, 0.6), (13.0, 0.4), (15.0, 0.2), (16.5, 0.08), (18.72, 0.02)])
CLOSE = curved([(9.5, 0.04), (10.75, 0.05), (11.5, 0.1), (13.0, 0.16), (15.2, 0.16), (16.46, 0.06), (18.72, 0.01)])

CRISP = 11.5, 12.3           # the gear's bulge meets the intake's side in a crisp corner back to the wheel's well (1518-below-official, 1518-approach-stbd-hires), rounder behind


def section(s, whole, crisp=False):
	# The body's half outline at a station, from the top of the middle round to its bottom,
	# crisp where the nacelle meets what it hangs from
	shapes = [tube(s)] + ([deck(s)] if 3.4 < s < PART + 0.05 else [])
	if s > 14:
		shapes.append(shelf(s))
	if whole:
		close = float(CLOSE(s))
		if crisp:
			return joined([(shapes, float(WIDE(s))), ([boom(s)], close), ([nacelle(s)], 0.02)])
		return joined([(shapes, float(WIDE(s))), ([nacelle(s), boom(s)], close)])
	if s > 9.8:      # the fairing ahead of the main wheel's well grows out of the strake's underside
		return joined([(shapes, float(WIDE(s))), ([boom(s)], float(CLOSE(s)))])
	return joined([(shapes, float(WIDE(s)))]) if len(shapes) > 1 else tube(s)[: len(TURN) // 2 + 1]


def at_side(half, z):
	# The point of an outline's upper part at a side
	k = int(np.argmax(half[:, 0] >= z))
	if k == 0:
		return 0, half[0]
	p, q = half[k - 1], half[k]
	t = (z - p[0]) / (q[0] - p[0])
	return k, p + (q - p) * t


UP, SIDE, DOWN = 48, 6, 76      # columns: from the middle's top to the deck's edge, down that edge, and on to the bottom


def nook(s):
	# Where the sting's shelf meets the engine's side, out from the middle
	z = np.linspace(0.45, 1.2, 751)
	return float(z[int(np.argmax([crown(s, x) > float(DECK(s)) + 0.003 for x in z]))])


PINNED = 14, 31, 35, 37, 42      # the columns that run along the creases beside the engine: the sting's shelf, the shoulder's two edges, and its wall's round top


def respaced(over, s):
	# The upper side's outline and its columns' places along it, shares of its
	# length: even, then drawn over to the creases either side of the engine
	t = float(ease(s, *GATHER))
	places = []
	if t > 0:
		at = max(s, SHOULDER[0])      # ahead of the first corner, the side it starts at
		places = [np.array(p) for p in ((nook(at), float(DECK(at)) + 0.003), *corners(at))]
		places[2] = places[2] - [0.04 * (1 - float(ease(s, SHOULDER[0], 16.1))), 0]      # the wall's foot, clear of its top until it has some height
	def pinned(line):      # its running length, and where along it the creases lie
		run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
		off = lambda place: np.hypot(*(line - place).T) if s >= SHOULDER[0] else abs(line[:, 0] - place[0])
		return run, [0, *(run[int(off(place).argmin())] for place in places), run[-1]]

	sharp = float(ease(s, 16.1, SHOULDER[1]))
	if sharp > 0:      # the creases themselves, which the trace rounds off, and the shoulder between them as it is drawn, coming in over a stretch
		inner, crease, *_ = places
		edge_ = boom(s, 480)
		edge_ = edge_[: int(np.hypot(*(edge_ - over[-1]).T).argmin())]
		edge_ = edge_[(edge_[:, 0] > crease[0] + 0.003) & (np.arange(len(edge_)) < 240)]
		engine = over[(np.hypot(*(over - inner).T) > 0.03) & (over[:, 0] < crease[0] - 0.02)]
		k = int(np.argmax(engine[:, 0] > inner[0]))
		drawn = np.vstack([engine[:k], [inner], engine[k:], [crease], edge_, over[-1:]])
		if sharp < 1:      # the two lines' points paired crease for crease
			steps = np.linspace(0, len(places) + 1, 160 * (len(places) + 1) + 1)
			both = []
			for line in (over, drawn):
				run, pins = pinned(line)
				at = np.interp(steps, np.arange(len(pins)), pins)
				both.append(np.stack([np.interp(at, run, line[:, k]) for k in (0, 1)], 1))
			drawn = both[0] + (both[1] - both[0]) * sharp
		over = drawn
	run, pins = pinned(over)
	at = np.linspace(0, run[-1], UP)
	if t > 0:
		at += (np.interp(np.arange(UP), [0, *PINNED, UP - 1], pins) - at) * t
	return over, at / run[-1]


def along(line, share):
	# The points of a line at shares of its length
	run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
	return np.stack([np.interp(share * run[-1], run, line[:, k]) for k in (0, 1)], 1)


TURNED = [(23, 110), (26, 123), (29, 135), (32, 147), (35, 160), (41, 200), (44, 213), (47, 225), (50, 237), (53, 250)]


def crisped(under, s):
	# A crisp section's lower side with the corner itself put in, which the trace
	# cuts across: where the bulge's underside meets the intake's side
	side = mesh.even(nacelle(s, np.radians(np.linspace(60, 120, 1201))), 2001)      # its points stand far apart along its flat side
	low = boom(s)
	low = low[np.argsort(low[:, 0])]
	low = low[low[:, 1] < float(BOOM_LOW(s)) + 0.12]
	corner = side[int(np.abs(side[:, 1] - np.interp(side[:, 0], low[:, 0], low[:, 1])).argmin())]
	away = np.hypot(*(under - corner).T)
	k, left = int(away.argmin()), np.arange(len(under))
	return np.vstack([under[(left < k) & (away > 0.04)], [corner], under[(left > k) & (away > 0.04)]]), corner


def cornered(under, s, corner=None):
	# The lower side's columns' places along it, shares of its length: some held
	# to the nacelle's two lower corners and to where it leaves what it hangs
	# from (corner, where it is known), so none slides over a corner from ring to ring. TURNED: (column, the angle round the nacelle, degrees, its
	# corners at 135 and 225)
	run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(under, axis=0).T))])
	places = nacelle(s, np.radians([a for _, a in TURNED]))
	pins = [run[int(np.hypot(*(under - p).T).argmin())] for p in places]

	def furthest(first, last, way):      # the place between two points along it that stands furthest out from the line between them, or in
		k = np.flatnonzero((run > first) & (run < last))
		a, b = (np.array([np.interp(r, run, under[:, i]) for i in (0, 1)]) for r in (first, last))
		off = np.maximum((under[k] - a) @ np.array([a[1] - b[1], b[0] - a[0]]) * way, 1e-9)
		weight = (off / off.max()) ** 40 * np.gradient(run[k])      # a mean about it: the very furthest wanders along a round one
		return float((run[k] * weight).sum() / weight.sum())

	bulge = min(run[int(np.hypot(*(under - [float(BOOM_OUT(s)), float(BOOM_LOW(s))]).T).argmin())], pins[0] - 0.05)      # past the gear bulge's lower corner, or the crease over it can take the place of the one under it
	inner = furthest(bulge, pins[0], -1)
	if corner is not None:
		inner = run[int(np.hypot(*(under - corner).T).argmin())]
	brink = furthest(0, inner, 1)
	brink += (inner * 6 / 14 - brink) * (1 - float(ease(s, 11.0, 11.5)))      # over the bulge's nose, spread evenly from the wing's root to the wall
	columns, pins = [k for k, _ in TURNED], [brink, inner, *pins, furthest(pins[-1], run[-1], -1)]
	at = np.interp(np.arange(DOWN), [0, 6, 14, *columns, 64, DOWN - 1], [0, *np.maximum.accumulate(pins), run[-1]])
	t = float(ease(s, 14.2, 15.0))      # behind the wheels, columns run along both sides of the round corner between the engine's inner wall and the flat belly
	if t > 0:
		back = under[int(np.searchsorted(run, pins[-2])) :]
		wall = float(back[int(np.abs(back[:, 1] + 0.42).argmin()), 0])
		c = run[len(under) - len(back) + int(np.hypot(*(back - [wall, -0.284]).T).argmin())]
		near = np.maximum.accumulate([0, *pins[:-1], c - 0.11, c - 0.05, c, c + 0.05, c + 0.11])
		at += (np.interp(np.arange(DOWN), [0, 6, 14, *columns, 58, 61, 64, 67, 70, DOWN - 1], [*near, run[-1]]) - at) * t
	return at / run[-1]


def read(line, over, side, rest, under, s):
	# A whole ring from its outline in three parts and its columns' places along the first and the last
	return np.vstack([along(line, over), side, settled(along(rest, under), s)[1:]])


def settled(out, s):
	# The lower side's points beside the cowl brought onto it
	held = 1 - float(ease(s, JOIN, JOIN + 0.35))      # it sets out from the cowl's own side, which the blend above stands a little out from
	if held > 0:
		ring = nacelle(s, np.linspace(0, 2 * math.pi, 2880, endpoint=False))
		step = np.roll(ring, -1, 0) - ring
		share = np.clip(((out[:, None] - ring) * step).sum(2) / np.maximum((step * step).sum(1), 1e-12), 0, 1)
		foot = ring + step * share[..., None]      # on the outline between its points, which stand far apart along its flat sides
		own = foot[np.arange(DOWN), np.hypot(*(out[:, None] - foot).transpose(2, 0, 1)).argmin(1)]
		k = np.arange(DOWN)
		out += (own - out) * (held * np.clip((k - 14) / 3, 0, 1) * np.clip((64 - k) / 3, 0, 1))[:, None]
	return out


def _ring(job):
	# One ring of the skin: its points from the top of the middle (or from the
	# cockpit's opening) to the deck's edge, down the edge and on round to the
	# bottom, a column kept on each corner
	s, whole, open_ = job
	half = section(s, whole, whole and (open_ is None or s <= CRISP[0]))      # open_ None: a crisp section's lower side alone
	low = None
	if s <= 3.4:   # easing down to where the strake's edge will come out of the skin
		pin = [float(HALF(s)), float(MIDDLE(s)) + (float(STRAKE_HEIGHT(3.4)) - float(MIDDLE(3.4))) * float(ease(s, 1.0, 3.4))]
	else:
		z, upper, lower = edge(s)
		if s > STEP[0]:      # behind the wing the columns move over from its root to the boom's corner
			t = float(ease(s, *STEP))
			z, upper, lower = (a + (b - a) * t for a, b in zip((z, upper, lower), (float(BOOM_OUT(s)), float(BOOM_TOP(s)) - 0.05, float(BOOM_TOP(s)) - 0.2)))
		pin = [z, upper]
		low = [z, lower] if s > ROOT else None
	k = int(np.hypot(*(half - pin).T).argmin())
	over, under = half[: k + 1], half[k:]
	if 3.4 < s <= STEP[0] and (pin[0] > half[k, 0] - 0.002 or s > ROOT):   # the sharp edge itself, which the grid rounds off, once it is out of the skin
		clear = np.hypot(*(half - pin).T) > (0.03 if s > ROOT else 0.0)
		over = np.vstack([half[:k][clear[:k]], [pin]])
		under = half[k + 1 :][clear[k + 1 :]]
		thin = low is not None and pin[1] - low[1] < 0.04      # an edge thinner than the grid sees: its lower corner put back as well
		under = np.vstack([[pin], [low], under[np.hypot(*(under - low).T) > 0.02]] if thin else [[pin], under])
	run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(under, axis=0).T))])
	if low is None:   # no lower corner: its column runs along just under the edge
		at = min(0.06, 0.1 * run[-1]) * (1 - 0.95 * float(ease(s, ROOT - 0.5, ROOT)))
		corner = np.array([np.interp(at, run, under[:, 0]), np.interp(at, run, under[:, 1])])
	else:             # the lower corner, where the nacelle's housing has not taken it in
		away = np.hypot(*(under - low).T)
		away[run < 0.4 * (pin[1] - low[1])] = np.inf
		j = int(away.argmin())
		at, corner = run[j], under[j] + (np.array(low) - under[j]) * (1 - float(ease(away[j], 0.015, 0.035)))
	near = np.hypot(*(under - corner).T) < 0.02
	side, rest = np.vstack([under[(run < at) & ~near], [corner]]), np.vstack([[corner], under[(run > at) & ~near]])
	if len(side) < 2:
		side = np.vstack([under[:1], [corner]])
	if open_ is None:
		return rest
	if open_:
		k, point = at_side(over, float(under_lid(s)))
		over = np.vstack([[point], over[max(k, 1) :]])
	if whole:
		corner = None
		if s < CRISP[1]:
			sharp, corner = crisped(_ring((s, True, None)) if s > CRISP[0] else rest, s)
			if s > CRISP[0]:      # the two outlines' points paired column for column
				steps = np.linspace(0, DOWN - 1, 40 * (DOWN - 1) + 1)
				both = [along(line, np.interp(steps, np.arange(DOWN), at)) for line, at in ((sharp, cornered(sharp, s, corner)), (rest, cornered(rest, s)))]
				rest = both[0] + (both[1] - both[0]) * float(ease(s, *CRISP))
				corner = rest[40 * 14]
			else:
				rest = sharp
		return (*respaced(over, s), mesh.even(side, SIDE + 1)[1:], rest, cornered(rest, s, corner))
	below = mesh.even(rest, DOWN)
	nosed = float(ease(s, 8.3, 9.4))
	if nosed > 0:      # columns held to the bulge's nose: its outer side, its low line and its inboard side
		run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(rest, axis=0).T))])
		out, within = max(float(BOOM_OUT(max(s, 9.8))), 1.62) + 0.03, 1.2
		first, last = int(np.argmax(rest[:, 0] <= out)), int(np.argmax(rest[:, 0] <= within))
		middle = run[first] + (run[last] - run[first]) * 0.6
		held = np.interp(np.arange(DOWN), [0, 8, 24, 32, DOWN - 1], [0, run[first], middle, run[last], run[-1]])
		below = along(rest, (np.linspace(0, run[-1], DOWN) * (1 - nosed) + held * nosed) / run[-1])
	return np.vstack([mesh.even(over, UP), mesh.even(side, SIDE + 1)[1:], below[1:]])


CANOPY = FACTS["canopy"]
_sill, _parted = curved(CANOPY["sill"]), curved(CANOPY["seam"])


def _seam(s):
	# The lid's joint in the skin. Aft it runs in to the canopy's foot and along it: carried on inside, it left a tongue of skin the lid's tail swung through
	return np.where(np.asarray(s) > 6.5, np.maximum(_parted(s), _sill(s)), _parted(s))


def cut(s):
	# Half the width of the opening in the skin: the windscreen's base, the lid's lower edge, and its cone's foot
	seam = CANOPY["seam"]
	return _seam(s) if seam[0][0] < s < seam[-1][0] else _sill(s)


SEAM = np.unique(np.concatenate([np.linspace(CANOPY["seam"][0][0], CANOPY["seam"][1][0], 9), np.linspace(4.97, 6.9, 25), np.linspace(6.93, CANOPY["seam"][-1][0], 9)]))      # the stations the skin and the lid share along the joint between them


def under_lid(s):
	# Half the width the columns begin at beside the cockpit: a smooth line inside the
	# opening's edge, or on it, that leaves the middle gently and comes back to it so
	return max(float(_sill(s) * ease(s, CANOPY["front"], 4.25) * (1 - ease(s, 7.0, CANOPY["tail"]))) - 0.07 * float(ease(s, 6.5, 6.95) * (1 - ease(s, 7.0, 7.4))), 0.0)


TRIMMED = 18      # the columns that take up the step in the opening's edge; those below them run on straight


def trimmed(grid):
	# The skin beside the cockpit cut to the opening's edge, which steps out from the
	# windscreen's foot to the lid's within a hand's breadth: only its first columns
	# move over, once the skin is faired, or every column would climb the step and
	# wrinkle it
	out = grid.copy()
	column = np.arange(TRIMMED + 1)
	for ring in out:
		wide = float(cut(ring[0, 0]))
		if wide <= max(ring[0, 2] + 1e-6, 0.006):      # its two ends, which the closed skin fore and aft shares
			continue
		first = np.interp(wide, ring[: TRIMMED + 1, 2], column)
		reach = first + 2 + (TRIMMED - first - 2) * float(ease(ring[0, 0], CANOPY["front"], CANOPY["front"] + 0.3))      # at its blunt front the edge runs along the rings: there only the columns it cuts off move, packed beside it
		places = np.where(column < reach, first + column * (reach - first) / reach, column)
		ring[: TRIMMED + 1, 1:] = np.stack([curved(np.stack([column, ring[: TRIMMED + 1, k]], 1))(places) for k in (1, 2)], 1)
	return out


def body():
	# The skin of its starboard half as grids (rings, columns, 3): the nose, the
	# stretch open under the canopy, the shoulders behind it, and the rest with the nacelles
	front, end = CANOPY["front"], CANOPY["tail"]
	seam = CANOPY["seam"]
	jobs = {
		"nose": (np.concatenate([3.4 * np.linspace(0.03, 1, 26) ** 1.7, [3.48, front]]), False, False),
		"cockpit": (np.unique(np.concatenate([front + np.array([0, 0.004, 0.01, 0.02, 0.04, 0.07, 0.11, 0.16, 0.22, 0.3]), np.arange(3.95, seam[0][0], 0.08), SEAM, np.linspace(7.1, end, 10)])), False, True),
		"shoulder": (np.concatenate([np.linspace(end, ROOT, 30), np.linspace(ROOT + 0.02, 9.44, 6), np.arange(9.46, 9.7, 0.03), np.linspace(9.73, 10.6, 18), [10.63, 10.655, 10.68, 10.7, NOSE, 10.735, JOIN]]), False, False),
		"aft": (np.concatenate([[JOIN, 10.765, 10.785, 10.81, 10.835, 10.865, 10.9, 10.95, 11.0], np.arange(11.05, 11.27, 0.05), np.linspace(11.3, 11.35, 3), [HINGE], np.linspace(11.375, 11.7, 14), np.arange(11.75, 11.97, 0.05), np.linspace(12.0, 15.34, 29), STEP, [15.42, 15.47], np.linspace(15.53, 16.71, 21), np.linspace(16.71, PART, 18)[1:]]), True, False),
	}
	work = [(name, i, (float(s), whole, open_)) for name, (stations, whole, open_) in jobs.items() for i, s in enumerate(stations)]
	with ProcessPoolExecutor(4, multiprocessing.get_context("fork")) as pool:
		rings = list(pool.map(_ring, [w[2] for w in work], chunksize=4))
	# the columns' places faired from ring to ring before their points are read, so none jitters along the skin
	last = [i for i, w in enumerate(work) if w[2][1]]
	where = np.array([work[i][2][0] for i in last])
	over, under = (matched(where, [rings[i][k - 1] for i in last], stretches(where, np.stack([rings[i][k] for i in last]), faired_places)) for k in (1, 4))
	for i, s, a, b in zip(last, where, over, under):
		line, _, side, rest, own = rings[i]
		if s < CRISP[1]:      # the column along the crisp corner stays on it
			b = b + (own[14] - b[14]) * np.interp(np.arange(DOWN), [6, 14, 23], [0, 1, 0])
		rings[i] = read(line, a, side, rest, b, s)
	out = {name: [] for name in jobs}
	for (name, _, (s, *_)), r in zip(work, rings):
		out[name].append(np.concatenate([np.full((len(r), 1), s), r[:, 1:2], r[:, 0:1]], 1))
	fore = smoothed(np.concatenate([np.stack(out["nose"]), np.stack(out["cockpit"])[1:], np.stack(out["shoulder"])[1:]]))      # one skin: faired apart, the stretches would kink where they meet
	k, n = len(out["nose"]) - 1, len(out["nose"]) + len(out["cockpit"]) - 2
	out = {"nose": fore[: k + 1], "cockpit": fore[k : n + 1], "shoulder": fore[n:], "aft": mended(where, stretches(where, np.stack(out["aft"]), lambda _, grid: smoothed(grid, least=3.3)))}
	out["cockpit"] = trimmed(out["cockpit"])
	out["shoulder"], out["aft"] = pinned(out["shoulder"]), pinned(out["aft"])
	near = np.linalg.norm(out["aft"][0] - out["shoulder"][-1], axis=1) < 0.004      # where the nacelle changes nothing the two stretches share their edge to the point, or a cut across it finds a crack
	out["aft"][0][near] = out["shoulder"][-1][near]
	out["shoulder"] = slid(out["shoulder"], out["aft"][0])
	return out


def slid(grid, onto):
	# The last rings' columns moved along their own outlines to where the next stretch's stand,
	# as far as the two skins are one: columns that miss each other leave hairlines between them
	line = grid[-1, :, 1:]
	run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
	fine = np.linspace(0, run[-1], 20001)
	points = np.stack([np.interp(fine, run, line[:, k]) for k in (0, 1)], 1)
	away = np.array([np.hypot(*(points - p).T) for p in onto[:, 1:]])
	place, held = fine[away.argmin(1)], np.minimum.accumulate(away.min(1) < 0.001)
	k = int(held.sum()) - 1
	place[k + 1 :] = run[-1] - (run[-1] - run[k + 1 :]) * (run[-1] - place[k]) / (run[-1] - run[k])      # those past it spread over what is left
	shift = np.where(np.abs(place - run) < 0.004, 0, place - run) / run[-1]
	out = grid.copy()
	for ring in out:
		t = float(ease(ring[0, 0], JOIN - 0.4, JOIN))
		if t > 0:
			own = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(ring[:, 1:], axis=0).T))])
			ring[:, 1:] = np.stack([np.interp(own + shift * t * own[-1], own, ring[:, c]) for c in (1, 2)], 1)
	out[-1][held] = onto[held]
	return out


def pinned(grid):
	# Fairing draws the edge a few millimetres off its line, which shows in the crack beside
	# the leading flap and along its hinge: the edge's columns put back, but where something else has taken a corner in
	out = grid.copy()
	for ring in out:
		s = float(ring[0, 0])
		if ROOT < s < 12.0:
			z, upper, lower = edge(s)
			off = np.array([[upper, z], [lower, z]]) - ring[[UP - 1, UP + SIDE - 1], 1:]
			off *= ((np.hypot(*off.T) < 0.01) * (1 - ease(s, 11.7, 12.0)))[:, None]
			ring[UP - 1 : UP + SIDE, 1:] += off[0] + (off[1] - off[0]) * np.linspace(0, 1, SIDE + 1)[:, None]
	return out


def stretches(s, rows, fair):
	# Rows a station, faired each side of the step behind the wing's root, never across it
	k = int(np.searchsorted(s, sum(STEP) / 2))
	return np.concatenate([fair(s[:k], rows[:k]), fair(s[k:], rows[k:])])


def matched(s, lines, places):
	# The columns behind the step begin where those before it end, and ease back to
	# their own places over the next metre: where the skin runs on unbroken they
	# would otherwise jump along it. Those on the wing's root, which ends there, are spread between
	k = int(np.searchsorted(s, sum(STEP) / 2))
	points, line = along(lines[k - 1], places[k - 1]), along(lines[k], np.linspace(0, 1, 4001))
	away = np.hypot(*(points[:, None] - line).transpose(2, 0, 1))
	found, held = away.argmin(1) / 4000, away.min(1) < 0.006
	held[[0, -1]] = True
	column = np.flatnonzero(held)
	column = column[np.concatenate([[True], np.diff(np.maximum.accumulate(found[column])) > 1e-4])]
	begin = np.interp(np.arange(len(points)), column, found[column])
	out = places.copy()
	out[k:] += (begin - places[k]) * (1 - ease(s[k:], STEP[1], STEP[1] + 1.0))[:, None]
	return np.maximum.accumulate(out, axis=1)


def mended(s, grid):
	# Faired by themselves the two sides of the step part by a few millimetres where
	# the skin runs on unbroken: those behind meet the ring before it, the difference dying out over half a metre
	k = int(np.searchsorted(s, sum(STEP) / 2))
	gap = grid[k - 1, :, 1:] - grid[k, :, 1:]
	root = np.flatnonzero(np.hypot(*gap.T) > 0.012)
	share = np.clip((np.abs(np.arange(grid.shape[1])[:, None] - root).min(1) - 1) / 3, 0, 1)
	out = grid.copy()
	out[k:, :, 1:] += gap * share[:, None] * (1 - ease(s[k:], STEP[1], STEP[1] + 0.5))[:, None, None]
	return out


def faired_places(s, places, reach=0.3, least=3.0):
	# Shares along an outline, a row a ring, each column's on a quadratic
	# through its neighbours', the two end rings' kept
	out = places.copy()
	for i in range(1, len(s) - 1):
		by = min(max(reach, least * (s[i + 1] - s[i - 1]) / 2), 3.0 * (s[-1] - s[i]), 3.0 * (s[i] - s[0]))
		near = np.nonzero(np.abs(s - s[i]) < max(by, 1e-9))[0]
		if len(near) < 5:
			continue
		d = (s[near] - s[i]) / by
		weight = (1 - np.abs(d) ** 3) ** 1.5
		m = np.stack([np.ones_like(d), d, d * d], 1) * weight[:, None]
		out[i] = (np.linalg.pinv(m)[0] * weight) @ places[near]
	return np.maximum.accumulate(out, axis=1)


def smoothed(grid, reach=0.24, least=0):
	# Each column faired along the stations: a quadratic through its neighbours
	# within reach, or so many rings' spacing where they stand further apart,
	# nearest counting most. The section's trace leaves a few
	# millimetres of ripple from ring to ring; the two end rings stay as they are,
	# and so does a place it would move by a centimetre: a real corner
	s = grid[:, 0, 0]
	out = grid.copy()
	for i in range(1, len(s) - 1):
		by = min(max(reach, least * (s[i + 1] - s[i - 1]) / 2), 3.0 * (s[-1] - s[i]), 3.0 * (s[i] - s[0]))      # less near the ends, which are held
		near = np.nonzero(np.abs(s - s[i]) < max(by, 1e-9))[0]
		if len(near) < 5:
			continue
		d = (s[near] - s[i]) / by
		weight = (1 - np.abs(d) ** 3) ** 1.5
		m = np.stack([np.ones_like(d), d, d * d], 1) * weight[:, None]
		new = np.tensordot(np.linalg.pinv(m)[0] * weight, grid[near][:, :, 1:], 1) - grid[i, :, 1:]
		out[i, :, 1:] += new * np.clip((0.010 - np.linalg.norm(new, axis=1)) / 0.004, 0, 1)[:, None]
	return out


def diverter(count=40):
	# What closes the gap between the intake's top and the strake's underside, at
	# the join, and the step to the skin that takes over there: columns of (under
	# the strake, the intake's top or the new skin), each a little inside what it meets
	before, after, top = _ring((JOIN, False, False)), read(*_ring((JOIN, True, False)), JOIN), nacelle(JOIN)
	over, under = np.split(before, [int(before[:, 0].argmax())])
	first = UP + SIDE - 1                          # the new skin's lower corner, and its columns on to the hollow over the cowl
	step = after[first : first + 15]
	step = step[np.argsort(step[:, 0])]
	wall, tunnel = float(top[:, 0].min()), after[int(after[:, 0].argmax()) :]
	tunnel = tunnel[(tunnel[:, 1] > under[-1, 1] - 0.02) & (tunnel[:, 0] < wall - 0.002)]
	tunnel = tunnel[np.argsort(tunnel[:, 0])]
	z = np.concatenate([np.linspace(wall - 0.06, wall - 0.0005, 5), np.linspace(wall + 0.0015, step[-1, 0] - 0.001, count - 5)])
	up = np.interp(z, under[::-1, 0], under[::-1, 1]) + 0.012      # past the chords its columns cut across the skin's bend
	up = np.minimum(up, np.interp(z, over[:, 0], over[:, 1]) - 0.004)      # but inside the skin's top, where its edge is thin
	ordered = top[top[:, 1] > float(NACELLE[1](JOIN)) + 0.3]
	ordered = ordered[np.argsort(ordered[:, 0])]
	new = np.interp(z, step[:, 0], step[:, 1])
	new += 0.002 - 0.004 * ease(up - 0.012 - new, 0.0005, 0.002)      # inside where the two skins meet
	low = np.where(z < step[0, 0], np.interp(z, ordered[:, 0], ordered[:, 1]) - 0.03, new)
	low = np.where(z < wall, np.interp(z, tunnel[:, 0], tunnel[:, 1]) + 0.001, low)      # inboard of the intake only the step between the two skins
	return np.stack([np.stack([np.full(count, JOIN), h, z], 1) for h in (up, np.minimum(low, up - 0.0005))])


def splitter():
	# The wedge in the gap between the ramp's upper side and the strake's underside: its nose, its face out to where the wall's edge meets the
	# strake, on along that edge, and its inboard side: from 1518-headon, which sees the gap open deep inboard of its nose and shut outboard;
	# how far aft the nose stands is guessed
	nose, out = FACTS["fittings"]["intake"]["wedge"]
	ends = np.linspace(out[0], JOIN + 0.05, 14)
	face = [np.array(nose) + (np.array(out) - nose) * t for t in np.linspace(0, 1, 12, endpoint=False)]
	plan = [(JOIN + 0.05, nose[1] - 0.02), *[(s, nose[1] - 0.02 * (s - nose[0])) for s in np.linspace(JOIN - 0.1, nose[0], 12, endpoint=False)], *face,
		*[(s, float(cheek(s, float(EDGE(s)), 1)[0]) - 0.003) for s in ends]]
	low, high = [], []
	for s, z in plan:
		ring = _ring((min(s, JOIN), False, False))
		below = ring[int(ring[:, 0].argmax()) :][::-1]
		low.append((s, float(EDGE(s)) - (float(cheek(s, float(EDGE(s)), 1)[0]) - z) * 0.105 - 0.006, z))
		if z > float(cheek(s, float(EDGE(s)), 1)[0]) - 0.004:      # its outboard side stands down inside the intake's wall, whose edge is cut into other lengths
			low[-1] = (s, low[-1][1] - 0.012, z)
		high.append((s, max(float(np.interp(z, below[:, 0], below[:, 1])) + 0.006, low[-1][1] + 0.003), z))      # inside the bulge's nose where that hangs lower
	return np.array(low), np.array(high), np.array(plan)


# --- what carries on past the body's one skin ---------------------------------
# The mouth's corners (station, height, side): the ramp's edge outboard and inboard, where each side wall's edge turns down at the lower lip's
# hinge, and the lower lip's corners; from marks in eleven photos, both sides folded together, 15 mm (references/research/mouth-2026-12-23)
MOUTH = [(9.039, -0.225, 1.334), (10.565, -0.889, 1.505), (10.582, -1.137, 1.527), (10.601, -1.233, 0.765), (10.582, -1.0, 0.729), (9.089, -0.303, 0.592)]
ROUND = 0.045      # the lower lip's corners' radius
# How far its top edge lies under the section's own corner: level to where it meets the strake's underside, met by four photos, 10 mm
EDGE = curved([(9.04, -0.225), (9.4, -0.231), (9.75, -0.217), (9.95, -0.205), (10.4, -0.158), (JOIN, -0.116), (11.0, -0.09)])


def mouth():
	# The mouth's edge from the middle of the ramp's round by the outboard wall: its places, and for each the way it lies out from the section's middle, on a square
	a, b, c, d, e, f = (np.array(p) for p in MOUTH)
	run = lambda p, q, n: [p + (q - p) * t for t in np.linspace(0, 1, n, endpoint=False)]

	def corner(p, q, r, n=7):      # rounded between two edges
		u, v = (p - q) / np.linalg.norm(p - q), (r - q) / np.linalg.norm(r - q)
		return [q + (u * (1 - math.sin(t)) + v * (1 - math.cos(t))) * ROUND for t in np.linspace(0, math.pi / 2, n)]

	top = (a + f) / 2
	first, second = corner(b, c, d), corner(c, d, e)
	line = [*run(top, a, 7), *run(a, b, 22), *run(b, first[0], 4), *first[:-1], *run(first[-1], second[0], 14), *second[:-1], *run(second[-1], e, 4), *run(e, f, 22), *run(f, top, 7)]
	p = np.array(line)
	side, height, half, reach, _, lean = (g(p[:, 0]) for g in NACELLE)
	c, d = np.cos(np.radians(lean)), np.sin(np.radians(lean))
	y = ((p[:, 1] - height) * c - (p[:, 2] - side) * d) / reach
	x = ((p[:, 2] - side) * c + (p[:, 1] - height) * d) / half
	k = np.arange(len(p))
	wall = np.select([(k >= 7) & (k <= 33), (k >= len(p) - 33) & (k <= len(p) - 7)], [1.0, -1.0], x)
	return p, np.stack([np.clip(wall, -1, 1), np.where((k <= 7) | (k >= len(p) - 7), 1.0, np.clip(y, -1, 1))], 1)


def squared(s, way):
	# The section's outline at each place's own station, met along each place's way out from its middle: its upper corners sharp until the body takes them in
	side, height, half, reach, square, lean = (g(s) for g in NACELLE)
	n = np.where(way[:, 1] > 0, square + 60 * (1 - ease(s, JOIN - 0.5, JOIN)), UPRIGHT(s))
	size = (np.abs(way[:, 0]) ** n + np.abs(way[:, 1]) ** n) ** (-1 / n)
	x, y = way[:, 0] * size, way[:, 1] * size
	c, d = np.cos(np.radians(lean)), np.sin(np.radians(lean))
	z, h = side + x * half * c - y * reach * d, height + x * half * d + y * reach * c
	h = h + (EDGE(s) - (height + half * d + reach * c)) * np.clip(y, 0, 1) ** 4
	return np.stack([s, h, walled(s, h, z, x)], 1)


def intake(rings=16):
	# The cowl from its edge to where the body takes it in, all round
	edge, way = mouth()
	off = edge - squared(edge[:, 0], way)      # the section stands a little outside the edge, a wedge's thickness
	last = JOIN + 0.15
	out = []
	for t in np.linspace(0, 1, rings) ** 1.4:
		s = edge[:, 0] + t * (last - edge[:, 0])
		near = np.clip((s - edge[:, 0]) / np.minimum(JOIN - edge[:, 0], 0.6), 0, 1)
		out.append(squared(s, way) + off * ((1 - near) ** 2)[:, None])
	out = np.array(out)
	middle = out.mean(1, keepdims=True)
	d = (out - middle) * [0, 1, 1]
	out -= d / np.linalg.norm(d, axis=2, keepdims=True) * 0.006 * ease(out[:, :, :1], JOIN, JOIN + 0.08)      # its end inside the skin that takes over
	return out


def arc(a, b, c, weight, count):
	# A smooth curve from a to c, leaving and arriving along the lines to b and held closer to it by its weight: the points after a
	t = np.linspace(0, 1, count + 1)[1:, None]
	p, q, r = (1 - t) ** 2, 2 * t * (1 - t) * weight, t**2
	return (p * np.array(a) + q * np.array(b) + r * np.array(c)) / (p + q + r)


def tail(s):
	# The sting's half outline from its top round to its bottom: its round upper
	# side, the hollow out to the shelf's lip (aft of the shelf's tip the corner
	# there, rounding off to the cone), the lip, and the flat underside. Each
	# column keeps to one of these lines, so none slides from ring to ring
	f = FACTS["shelf"]
	tip = f["tip"]
	half, top, bottom, middle = max(float(HALF(s)), 1e-3), float(TOP(s)), float(BOTTOM(s)), float(MIDDLE(s))
	down = middle - bottom
	turn = np.linspace(0, math.pi / 2, 21)
	over = np.stack([half * np.sin(turn), middle + (top - middle) * np.cos(turn)], 1)
	at = min(s, tip)
	side, height = (float(curved([(p[0], p[k]) for p in f["edge"]])(at)) for k in (1, 2))
	corner, weight = (float(curved([(p[0], p[k]) for p in f["fill"]])(at)) for k in (1, 2))
	if s > tip:      # drawn in with the body
		side *= half / float(HALF(tip))
		height, corner = (middle + (h - float(MIDDLE(tip))) * down / (float(MIDDLE(tip)) - float(BOTTOM(tip))) for h in (height, corner))
	k, eighth = float(ease(s, tip, f["cone"])), math.tan(math.pi / 8)
	blend = lambda sharp, round_: np.array(sharp) * (1 - k) + np.array(round_) * k
	out = blend([side, height], [half * math.sqrt(0.5), middle - down * math.sqrt(0.5)])
	thick = float(curved(f["lip"])(at)) * min(1, half / 0.3)
	under = out - [0.1 * min(thick, 0.014), thick]
	if s < tip:      # clear of the nozzle
		under[0] = min(under[0], 1.257 - math.sqrt(f["clear"] ** 2 - (under[1] + 0.43) ** 2))
	flat = 0.95 - 0.33 * float(ease(s, PART, 20.0))      # how far out the underside runs level
	weights = blend([weight, 1.0], [math.cos(math.pi / 8)] * 2)
	return np.vstack([over, arc([half, middle], blend([half, corner], [half, middle - down * eighth]), out, weights[0], 12), [under],
		arc(under, blend([flat * under[0], bottom], [half * eighth, bottom]), [0, bottom], weights[1], 15)])


def sting():
	tip = FACTS["shelf"]["tip"]      # rings closer as its edge turns in
	stations = np.concatenate([[PART - 0.1, PART - 0.004], np.linspace(PART, 19.9, 7), tip - (tip - 19.9) * np.linspace(0.94, 0, 22) ** 2, np.linspace(tip, 21.44, 12)[1:], 21.89 - 0.45 * np.linspace(1, 0.004, 12)[1:] ** 1.4])
	rings = [tail(float(s)) for s in stations]
	return sleeved(np.stack([np.concatenate([np.full((len(r), 1), s), r[:, 1:2], r[:, 0:1]], 1) for s, r in zip(stations, rings)]), [1, 0, 0])


def sleeved(grid, middle=None):
	# A stretch's first two rings, which lie inside the skin before it, drawn in a
	# little, so the two are not in one place there. middle: weights for a half
	# ring, whose middle stands on the centreline
	grid = grid.copy()
	for ring in grid[:2]:
		c = ring.mean(0) * ([1, 1, 0] if middle is not None else [1, 1, 1])
		d = ring - c
		ring -= d * (0.006 / np.maximum(np.linalg.norm(d, axis=1), 0.006))[:, None]
	return grid


def outer(shape, stations):
	return np.stack([np.concatenate([np.full((64, 1), s), r[:, 1:2], r[:, 0:1]], 1) for s in stations for r in [shape(s)]])


def panel(corners, height, thick, count=17, spans=9, dihedral=0.0, root=None):
	# A tail surface from its four corners (station, side), root leading, tip
	# leading, tip trailing, root trailing: rings along the span, columns round
	# the section from its trailing edge over the top and back beneath
	lead0, lead1, trail1, trail0 = (np.array(c, float) for c in corners)
	x = (1 - np.cos(np.linspace(0, math.pi, count))) / 2
	out = []
	for t in np.linspace(0, 1, spans):
		a, b = lead0 + (lead1 - lead0) * t, trail0 + (trail1 - trail0) * t
		chord = np.linalg.norm(b - a)
		over = np.concatenate([x[::-1], x[1:-1]])
		side = np.concatenate([np.ones(count), -np.ones(count - 2)])
		p = a + (b - a) * over[:, None]
		h = height + (p[:, 1] - lead0[1]) * math.tan(math.radians(dihedral)) + side * thick * chord * aerofoil(over)
		out.append(np.stack([p[:, 0], h, p[:, 1]], 1))
	return np.array(out)


def upright(leading, trailing, side, thick, spans=10, count=15, low=()):
	# A fin from its leading and trailing edges' points (station, height), one of
	# each to a ring: rings up it, columns round the section. side: two points
	# (height, side) its plane passes; thick: its root's and its tip's share of the chord; low: heights of further rings near its foot
	a, b = np.array(leading, float), np.array(trailing, float)
	x = (1 - np.cos(np.linspace(0, math.pi, count))) / 2
	over, sign = np.concatenate([x[::-1], x[1:-1]]), np.concatenate([np.ones(count), -np.ones(count - 2)])
	out = []
	for t in np.unique(np.concatenate([np.linspace(0, len(a) - 1, spans), np.arange(len(a)), (np.array(low, float) - a[0][1]) / (a[1][1] - a[0][1])])):
		k = min(int(t), len(a) - 2)
		p, q = a[k] + (a[k + 1] - a[k]) * (t - k), b[k] + (b[k + 1] - b[k]) * (t - k)
		line = p + (q - p) * over[:, None]
		height = (p[1] - a[0][1]) / (a[-1][1] - a[0][1])
		middle = side[0][1] + (side[1][1] - side[0][1]) * (line[:, 1] - side[0][0]) / (side[1][0] - side[0][0])
		out.append(np.stack([line[:, 0], line[:, 1], middle + sign * (thick[0] + (thick[1] - thick[0]) * height) * np.linalg.norm(q - p) * aerofoil(over)], 1))
	return np.array(out)


SPLIT = straight(WING["flap_split"])      # where a flap's aft element leaves its fore one
GAP = 0.004      # half the crack between two parts that move against each other


def strip(sides, front, back, bows=(0.0, 0.0), count=13):
	# A part of the starboard wing between two lines along it, `front` and `back`
	# (side -> station): rings along the span, columns round the section from the
	# back of its upper side. bows: how far its cut front and back stand out from
	# straight, as shares of the half thickness there, hollow below zero. A side may be
	# a line over the wing (station -> side) in place of one figure
	x = (1 - np.cos(np.linspace(0, math.pi, count))) / 2
	turn = np.linspace(0, math.pi, 7)[1:-1]
	out = []
	for z in sides:
		at_ = z if callable(z) else lambda s, z=z: np.full(np.shape(s), z)
		a, b = (met(line, at_) for line in (front, back))
		over = b + (a - b) * x
		upper, lower = np.stack([over, wing(over, at_(over), 1)], 1), np.stack([over[::-1], wing(over[::-1], at_(over[::-1]), -1)], 1)
		ring = [upper]
		for at, way, bow, (p, q) in ((a, -1, bows[0], (upper[-1], lower[0])), (b, 1, bows[1], (lower[-1], upper[0]))):
			reach = bow * np.linalg.norm(p - q) / 2
			t = turn[:, None] / math.pi
			ring += [p + (q - p) * (1 - np.cos(turn[:, None])) / 2 + np.stack([way * reach * np.sin(turn), 0 * turn], 1)]
			if at == a:
				ring += [lower]
		ring = np.vstack(ring)
		out.append(np.concatenate([ring, at_(ring[:, :1])], 1))
	return np.array(out)


def met(line, across):
	# The station where a line along the wing (side -> station) crosses one over it (station -> side)
	s = 11.0
	for _ in range(30):
		s = float(line(float(across(s))))
	return s


def inner(s):
	# The leading flap's inner end: along the body's face, a crack out from it
	return _edge[0](s) + 2 * GAP


def wings():
	# The starboard wing outboard of the body, each part a grid
	fold, join, notch, tip, root = (WING[k] for k in ("fold", "junction", "notch", "tip", "root"))
	at = lambda line, off: (lambda z: line(z) + off)
	out = lambda a, b, n: np.linspace(a, b, n)
	tipped = lambda z: SLAT(z) + GAP if z < notch else LEADING(z)
	return {
		"flap leading inner": strip([inner, *out(2.2, fold - 0.006, 6)], LEADING, at(SLAT, -GAP), (0, -0.8)),
		"flap leading outer": strip(out(fold + 0.006, notch - 0.006, 10), LEADING, at(SLAT, -GAP), (0, -0.8)),
		"wing inner": strip(out(root, fold - 0.022, 6), at(SLAT, GAP), at(FLAP, -GAP), (0.75, -0.75)),
		"wing outer": strip(np.concatenate([out(fold + 0.022, notch - 0.001, 11), [notch, tip + 0.06]]), tipped, at(FLAP, -GAP), (0.75, -0.75)),
		"flap trailing inner": strip(out(WING["flap_root"], fold - 0.006, 5), at(FLAP, GAP), at(SPLIT, -GAP), (0.7, -0.7)),
		"flap trailing outer": strip(out(fold + 0.006, join - 0.005, 6), at(FLAP, GAP), at(SPLIT, -GAP), (0.7, -0.7)),
		"flap aft inner": strip(out(WING["flap_root"], fold - 0.006, 5), at(SPLIT, GAP), TRAILING, (0.65, 0)),
		"flap aft outer": strip(out(fold + 0.006, join - 0.005, 6), at(SPLIT, GAP), TRAILING, (0.65, 0)),
		"aileron": strip(out(join + 0.005, tip - 0.09, 6), at(FLAP, GAP), TRAILING, (0.7, 0)),
	}


def nozzle():
	# The engine's bare end, from the skin to the petals' rim
	line = [(19.3, 0.655), (19.55, 0.645), (19.62, 0.655), (19.9, 0.63), (20.15, 0.605), (20.39, 0.575)]
	t = np.arange(48) * 2 * math.pi / 48
	return np.array([[[s, -0.43 - 0.046 * float(ease(s, 19.4, 20.3)) + r * math.cos(v), 1.257 + r * math.sin(v)] for v in t] for s, r in line])


_canopy = {k: curved(CANOPY[k]) for k in ("half", "middle", "top", "square")}


def bubble(s, count=33):
	# The canopy's outline at a station, from its foot to port over to starboard:
	# drawn in a little below its widest, down to its foot on the skin
	half, middle, top, square = (float(_canopy[k](s)) for k in ("half", "middle", "top", "square"))
	sill = float(_sill(s))
	_, foot = at_side(tube(s)[: len(TURN) // 2 + 1], sill)
	low = min(float(foot[1]), middle)
	t = np.linspace(0, math.pi / 2, count // 2 + 1 - 4)
	arc = np.stack([half * np.sin(t) ** (2 / square), middle + (top - middle) * np.cos(t) ** (2 / square)], 1)
	u = np.linspace(0, 1, 5)[1:, None]
	side = np.concatenate([half + (sill - half) * u**2, middle + (low - middle) * u], 1)
	line = np.vstack([mesh.even(np.vstack([arc, side]), count // 2), [max(sill - 0.004, 0), low - 0.012]])   # its foot tucked under the skin
	return np.vstack([(line * [-1, 1])[:0:-1], line])


def canopy(first=None, last=None, count=44):
	front, tail = CANOPY["front"], CANOPY["tail"]
	stations = np.concatenate([front + np.array([0.001, 0.01, 0.03, 0.06, 0.1, 0.16, 0.23]), np.linspace(3.88, tail - 0.002, count)])
	stations = stations[(stations >= (first or 0)) & (stations <= (last or 99))]
	return np.stack([np.concatenate([np.full((len(r), 1), s), r[:, 1:2], r[:, 0:1]], 1) for s in stations for r in [bubble(s)]])


def about(grid, pivot, angle):
	# A grid turned about a side-to-side axis through (station, height), trailing edge down positive, degrees
	a = math.radians(angle)
	s, h = grid[..., 0] - pivot[0], grid[..., 1] - pivot[1]
	return np.stack([pivot[0] + s * math.cos(a) + h * math.sin(a), pivot[1] + h * math.cos(a) - s * math.sin(a), grid[..., 2]], -1)


def flipped(grid):
	return (grid * [1, 1, -1])[:, ::-1]


def pieces(canard=(0, 0), tailplane=(0, 0), skin=None):
	# Every part as (grid, whether its columns close on themselves), port and starboard
	skin = skin or body()
	c, t, f, v = FACTS["canard"], FACTS["tailplane"], FACTS["fin"], FACTS["ventral"]
	half = {**{"body " + k: v for k, v in skin.items()}, "sting": sting()}
	round_ = {"intake": intake(), "boom": np.stack([np.concatenate([np.full((160, 1), s), r[:, 1:2], r[:, 0:1]], 1) for s in np.linspace(PART - 0.1, 19.05, 6) for r in [boom(s)]]), "engine": outer(nacelle, np.linspace(PART - 0.1, 19.4, 4)), "nozzle": nozzle(), **wings(),
		"fin": upright(f["leading"], f["trailing"], f["side"], f["thickness"]), "ventral": upright(v["leading"], v["trailing"], [(0, v["side"]), (1, v["side"])], (0.03, 0.03))}
	out = {}
	for name, grid in half.items():
		out[name + " starboard"], out[name + " port"] = (grid, False), (flipped(grid), False)
	for name, grid in round_.items():
		out[name + " starboard"], out[name + " port"] = (grid, True), (flipped(grid), True)
	for name, fact, thick, turn in (("canard", c, 0.04, canard), ("tailplane", t, 0.04, tailplane)):
		grid = panel(fact["corners"], fact["pivot"][1], thick, dihedral=fact["dihedral"])
		out[name + " starboard"], out[name + " port"] = (about(grid, fact["pivot"], turn[0]), True), (flipped(about(grid, fact["pivot"], turn[1])), True)
	out["canopy"] = (canopy(), False)
	return out
