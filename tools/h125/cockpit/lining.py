# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's finishes: each one's own colour and sheen, the grain of its coat, leather, cloth or carpet, the stitching on
# the seats, edges that catch the light, dust on what faces up and wear on what a boot or a hand reaches. Its shade goes
# into the surface map alone. Colours in sRGB, read off airbus-pm38-898593 and helixel-hx24_2 as shares of the white
# lettering and the grey trim beside them; the cloth's ribs and stitches from the same two and helixel-hx24_8; sheens guessed.
import numpy as np

from cockpit import chart
from cockpit.place import CABIN

SEEN = {
	"panel": (58, 60, 64), "plate": (44, 46, 49), "plate_edge": (74, 76, 80), "bezel": (40, 42, 45), "black": (22, 23, 25), "dark": (12, 12, 13), "gloss": (6, 6, 7), "screen": (5, 6, 7), "key": (34, 35, 38), "knob": (52, 54, 58), "lens": (60, 62, 62), "clear": (150, 158, 164),
	"steel": (150, 152, 154), "metal": (178, 179, 180), "brass": (150, 128, 84), "white": (222, 222, 218), "red": (196, 34, 26), "yellow": (222, 160, 28), "blue": (22, 98, 172), "green": (40, 150, 70),
	"hood": (52, 53, 56), "console": (40, 42, 45), "crackle": (36, 38, 42), "worn_steel": (150, 151, 152), "trim": (128, 131, 135), "frame": (88, 91, 95), "floor": (57, 50, 45), "rubber": (30, 30, 32), "grip": (26, 27, 29), "checked": (30, 31, 33), "boot": (28, 28, 30), "seat": (50, 48, 47), "seat_side": (98, 100, 107), "shell": (27, 28, 30), "webbing": (34, 35, 37), "lining": (176, 178, 178), "placard": (206, 206, 200), "thread": (150, 147, 140),
}
COLOURS = {k: tuple(float(v) for v in np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4)) for k, c in SEEN.items()}
COLOURS["glass"] = (0.9, 0.93, 0.93, 0.12)
# roughness, metalness. The engine (`model.ts`, LUSTERLESS) gives a paint all its sheen up to 0.6 and none from 0.85: a satin
# coat stands between, where the sky shows on it as a soft gradient and not as an even film over its own colour
SURFACES = {k: (0.9, 0.0) for k in SEEN} | {"panel": (0.74, 0), "plate": (0.74, 0), "plate_edge": (0.72, 0), "bezel": (0.8, 0), "black": (0.77, 0), "gloss": (0.08, 0), "screen": (0.12, 0), "key": (0.76, 0), "knob": (0.72, 0), "lens": (0.25, 0), "clear": (0.1, 0), "steel": (0.42, 0.9), "metal": (0.3, 1.0), "brass": (0.4, 0.9),
	"red": (0.6, 0), "yellow": (0.72, 0), "blue": (0.6, 0), "hood": (0.88, 0), "console": (0.8, 0), "crackle": (0.8, 0), "worn_steel": (0.38, 0.9), "trim": (0.74, 0), "frame": (0.8, 0), "floor": (1, 0), "rubber": (0.8, 0), "grip": (0.7, 0), "checked": (0.72, 0), "boot": (0.78, 0), "seat": (1, 0), "seat_side": (0.76, 0), "shell": (0.7, 0), "webbing": (0.95, 0), "thread": (0.95, 0), "glass": (0.05, 0)}
COATED = {"panel": 0.08, "plate": 0.08, "plate_edge": 0.05, "bezel": 0.07, "black": 0.08, "console": 0.12, "crackle": 0.14, "hood": 0.14, "frame": 0.05, "trim": 0.05, "lining": 0.03, "shell": 0.08, "key": 0.05, "knob": 0.05, "boot": 0.08, "rubber": 0.10, "grip": 0.08}      # how far the pebbles of a powder coat, or a moulding's grain, stand from its own colour: a panel's brightness varies by 4% over a centimetre and the console lid's by 5 (airbus-pm38-898593)
EDGED = {"panel": 0.8, "plate": 0.9, "plate_edge": 0.5, "bezel": 0.8, "black": 0.6, "console": 0.9, "crackle": 1.0, "key": 0.7, "knob": 0.6, "frame": 0.5, "trim": 0.3, "hood": 0.6, "shell": 0.8, "red": 0.3, "grip": 0.5, "boot": 0.5}      # how much lighter an edge is, where its small radius catches the light
RIM = 1.2      # mm of it
WORN = {"panel": 0.25, "plate": 0.3, "bezel": 0.25, "console": 0.4, "crackle": 0.4, "worn_steel": 0.9, "frame": 0.4, "trim": 0.35, "floor": 0.8, "red": 0.35, "knob": 0.35, "key": 0.25, "grip": 0.35, "checked": 0.3, "rubber": 0.6, "hood": 0.25, "shell": 0.5, "seat_side": 0.2}
RIB, SLUB = 3.5, 7.5      # the seat cloth's ribs, mm from one to the next and along one to its next break
PILE = 4.8      # and the carpet's ribs, which run across the cabin
STITCH = {"pair": 8.0, "wide": 1.5, "long": 4.6, "share": 0.3}      # a double row either side of a cushion's middle: mm between its rows, a thread's width, one stitch and its gap; how far out, of the half width


def ridged(q):
	# Noise to creases: 1 along its middle's lines, 0 away from them
	return 1 - np.abs(2 * q - 1)


def cloth(p, back):
	# The seats' ribbed cloth: broken pale ribs across a dark ground, as shares of its colour. p: millimetres; back: on a
	# seat's back, whose ribs lie one over another, where a cushion's lie one behind another
	along, across = np.where(back, p[:, 2], p[:, 0]), p[:, 1]
	bend = chart.noise(p + 7, 14, 2) - 0.5
	b = along / RIB + 0.5 * bend
	rib = np.floor(b)
	start = np.modf(np.abs(np.sin(rib * 12.9898) * 43758.5453))[0]
	a = across / SLUB + start + 0.35 * (chart.noise(p + 29, 6, 1) - 0.5)
	thread = np.sin(np.pi * (b - rib)) ** 2 * np.clip(np.sin(np.pi * (a - np.floor(a))) * 2.6, 0, 1)
	return 0.45 + 0.9 * thread + 0.4 * (chart.noise(p + 51, 1.4, 1) - 0.5)


def stitched(p, back, bench, origin):
	# How much of each place on that cloth a stitch covers
	seat = CABIN["bench" if bench else "seat"]
	centres = np.abs(np.array(seat["across"], float).reshape(-1))
	half = seat["half"] if bench else seat["cushion_half"]
	side = np.abs(p[:, 1])
	off = np.abs(side - centres[np.argmin(np.abs(side[:, None] - centres), 1)])
	line = seat["cushion"]
	nose, tail = (origin[0] - line[k][0] for k in (0, -1))
	flare = np.where(back, chart.step(p[:, 2], 1500 - origin[2], 1660 - origin[2]), chart.step((p[:, 0] - nose) / (tail - nose), 0.35, 0.75))
	row = np.abs(np.abs(off - half * STITCH["share"] - 26 * flare) - STITCH["pair"] / 2)
	along = np.where(back, p[:, 2], p[:, 0]) / STITCH["long"]
	one = np.abs(along - np.floor(along) - 0.5) * STITCH["long"]
	return np.clip(STITCH["wide"] / 2 + 0.5 - row, 0, 1) * np.clip(STITCH["long"] * 0.36 + 0.5 - one, 0, 1)


class Paint:
	# Called with places (metres, Blender's axes), each one's finish, its face's normal and how far it lies from its face's
	# nearest outer edge, mm. origin: the working frame's place there
	def __init__(self, origin):
		self.origin = np.asarray(origin, float)

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing, edge):
		p, n = where * 1000, facing.astype(float)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
		colours, surfaces = np.array([COLOURS[k][:3] for k in names]), np.array([SURFACES[k] for k in names], float)
		colour, surface = colours[finish].copy(), surfaces[finish].copy()
		fine, cloud, grain = chart.noise(p, 2.3, 2), chart.noise(p + 71, 46, 3), chart.noise(p + 19, 0.9, 1)
		wide = chart.noise(p + 311, 150, 3)
		named = {k: i for i, k in enumerate(names)}
		take = lambda table: np.array([table.get(k, 0.0) for k in names])[finish]
		of = lambda name: np.flatnonzero(finish == named.get(name, -1))
		coat = take(COATED)
		# grain; a coat's pebbles, and its sheen, which is no more even than the hands that wipe it
		plain = np.where(coat > 0, coat, 0.10)
		colour *= (1 + plain * (fine - 0.5) + 0.05 * (cloud - 0.5) + 1.5 * plain * (grain - 0.5))[:, None]
		sheen = np.where(coat > 0, 0.4 * coat * (fine - 0.5) + 0.08 * (cloud - 0.5) + 0.12 * (wide - 0.5), 0.05 * (fine - 0.5))
		own = of("seat")
		if len(own):
			word = np.array([[".back" in k, ".bench." in k] for k in islands])[island[own]]
			colour[own] *= cloth(p[own], word[:, 0])[:, None]
			sewn = np.zeros(len(own))
			for bench in (False, True):
				k = np.flatnonzero(word[:, 1] == bench)
				if len(k):
					sewn[k] = stitched(p[own[k]], word[k, 0], bench, self.origin)
			colour[own] += (np.array(COLOURS["thread"]) - colour[own]) * sewn[:, None]
		own = of("seat_side")
		if len(own):      # leather: its cells' creases, and folds drawn over them
			crease, fold = ridged(chart.noise(p[own] + 37, 2.6, 2)) ** 4, ridged(chart.noise(p[own] * [1, 1, 0.5] + 5, 55, 2)) ** 18
			colour[own] *= (1 - 0.13 * crease - 0.05 * fold)[:, None]
			sheen[own] += 0.05 * crease + 0.08 * (cloud[own] - 0.5)
		own = of("floor")
		if len(own):      # carpet: ribs of pile in mixed pale and dark yarns
			rib = 0.5 + 0.5 * np.cos(2 * np.pi * (p[own, 0] / PILE + 0.5 * (chart.noise(p[own] + 7, 30, 2) - 0.5)))
			yarn = np.clip((chart.noise(p[own] * [1, 0.6, 1] + 83, 1.9, 2) - 0.5) * 2.4 + 0.5, 0, 1)
			colour[own] *= ((0.62 + 0.76 * rib) * (0.4 + 1.2 * yarn))[:, None] * (1 + (yarn - 0.5)[:, None] * [0.10, 0.0, -0.10])
		own = of("webbing")
		if len(own):
			colour[own] *= (1 + 0.7 * (chart.noise(p[own] + 61, 1.9, 1) - 0.5))[:, None]
		# dust where it can lie, thin and dark: pale, it turns a black coat tan in the sun. Wear where boots and hands go
		up = np.clip(n[:, 2], 0, 1) ** 2
		screen, soft = np.isin(finish, [named.get(k, -1) for k in ("screen", "lens")]), np.isin(finish, [named.get(k, -1) for k in ("seat", "webbing", "floor")])
		dust = up * (0.01 + 0.055 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(screen, 0.15, np.where(soft, 0.6, 1.0))
		colour += (np.array([0.107, 0.100, 0.084]) - colour) * dust[:, None]
		scuff = take(WORN) * np.clip((chart.noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
		tone = np.where(colour.mean(1) > 0.12, 0.8, 2.1)
		colour *= 1 + ((tone - 1) * scuff * 0.32)[:, None]
		rim = np.clip(1.25 - edge / RIM, 0, 1) * np.clip(0.35 + 1.3 * chart.noise(p + 173, 24, 2), 0, 1)
		colour *= 1 + (take(EDGED) * rim)[:, None]
		surface[:, 0] = np.clip(surface[:, 0] + sheen + 0.25 * dust - 0.18 * scuff - 0.10 * rim * (take(EDGED) > 0), 0.05, 1)
		return np.clip(colour, 0, 1).astype(np.float32), surface.astype(np.float32)
