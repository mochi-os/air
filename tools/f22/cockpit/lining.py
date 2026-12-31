# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's finishes and how its sheets are painted: each finish's own colour and sheen, its grain, the cushions'
# weave, dust on what faces up, dirt in the corners, and wear on what a boot or a hand reaches (after the A-10C's,
# ../../a10/cockpit/lining.py). Its shade goes into the surface map alone.
# Colours in sRGB, set between mit-slides p. 3 (a whole cockpit by daylight, its contrast raised by whoever made the slide)
# and commons-lockheed-martin-f-22a-raptor-cockpit (the museum's jet by flash): each finish's lightness against the white
# keys of its own photo, to about a quarter. The seat's own from dvids8630196, against the white placard behind it.
#
# How it wears is the museum jet's, by eye, taken at about half its strength since that one is the most worn: dull black
# plates with pale scuffs and lint, their edges and the yellow handles' chipped to bare grey metal, fine scratches along
# the ledges, brown rubbing under the sill, one fastener's head bright and the next one dull, the cloth on the shield's lip
# worn pale. Sheens are guessed, and so are how deep the grain, the folds and the scratches lie.
import re
import zlib

import numpy as np

from cockpit import chart

SEEN = {
	"wall": (74, 76, 80), "wall_pale": (138, 141, 144), "floor": (52, 56, 64), "tray": (62, 65, 70), "sill": (70, 71, 74), "panel": (52, 51, 52), "console": (50, 54, 62), "seat": (44, 49, 51), "seat_edge": (44, 49, 51), "plate": (150, 153, 156),
	"shield": (36, 36, 38), "shield_edge": (60, 66, 78), "black": (34, 34, 36), "dark": (15, 16, 17), "bezel": (37, 37, 39), "grey": (112, 113, 110), "grey_line": (150, 153, 152), "case": (52, 54, 56),
	"key": (30, 31, 33), "key_white": (212, 214, 210), "ink": (22, 22, 24), "hat_pale": (198, 199, 194), "cream": (194, 184, 156), "knob": (182, 180, 172), "dial": (14, 15, 16), "grip": (64, 60, 59), "throttle": (32, 32, 33), "boot": (27, 27, 28),
	"metal": (176, 177, 178), "steel": (120, 122, 125), "steel_dark": (62, 63, 65), "screw": (78, 80, 82), "bronze": (150, 116, 62), "tan": (166, 152, 126),
	"yellow": (222, 166, 26), "red": (176, 34, 30), "white": (210, 210, 205), "orange": (206, 104, 34), "green": (44, 124, 66), "bottle": (56, 129, 47), "card": (206, 204, 196), "screen": (10, 11, 13), "lens": (26, 28, 30), "window": (58, 60, 64), "clear": (170, 172, 172), "glass": (170, 200, 170),
	"fleece": (24, 26, 28), "pack": (42, 44, 42), "pad": (70, 72, 74), "webbing": (90, 110, 102), "webbing_pale": (110, 120, 111), "teal": (56, 95, 99), "cord": (78, 88, 88),
}
COLOURS = {k: tuple(float(v) for v in np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4)) for k, c in SEEN.items()}
COLOURS["glass"] = (0.88, 0.94, 0.86, 0.10)
# roughness, metalness. The lusterless paints stand at 0.88: from 0.85 up the game gives a finish no reflection of its own (model.ts, LUSTERLESS), and the colours above, read from photos, already hold what little they have
SURFACES = {k: (0.88, 0.0) for k in SEEN} | {
	"seat": (0.6, 0), "seat_edge": (0.6, 0), "knob": (0.68, 0), "key_white": (0.66, 0), "hat_pale": (0.6, 0), "cream": (0.66, 0), "grey": (0.7, 0), "grey_line": (0.6, 0), "dial": (0.5, 0),
	"metal": (0.38, 1.0), "steel": (0.45, 1.0), "steel_dark": (0.5, 0.6), "screw": (0.5, 0.7), "bronze": (0.45, 0.6), "screen": (0.16, 0), "lens": (0.12, 0), "window": (0.45, 0), "key": (0.6, 0), "grip": (0.7, 0), "throttle": (0.62, 0), "clear": (0.2, 0),
	"fleece": (1, 0), "pack": (1, 0), "pad": (0.95, 0), "webbing": (1, 0), "webbing_pale": (1, 0), "teal": (1, 0), "cord": (1, 0), "shield": (0.95, 0), "shield_edge": (1, 0), "boot": (0.75, 0), "red": (0.58, 0), "yellow": (0.66, 0), "bottle": (0.45, 0), "glass": (0.05, 0),
}
WOVEN = {"fleece": (3.4, 0.0), "pack": (2.7, 0.2), "webbing": (3.2, 0.24), "webbing_pale": (3.2, 0.24), "teal": (3.2, 0.24), "cord": (2.6, 0.35), "pad": (2.6, 0.14), "shield": (0.9, 0.12), "shield_edge": (1.7, 0.2)}      # pitch of the weave, mm, and how dark its hollows are
WORN = {"panel": 0.5, "console": 0.6, "tray": 0.6, "wall": 0.45, "wall_pale": 1.0, "floor": 1.0, "sill": 1.0, "seat": 0.5, "seat_edge": 0.5, "black": 0.55, "case": 0.45, "bezel": 0.35, "yellow": 0.6, "red": 0.35, "knob": 0.4, "grip": 0.35, "throttle": 0.25, "shield": 0.5, "shield_edge": 1.0}
CHIPPED = {"seat": (0.80, (1, 1, 1)), "seat_edge": (0.68, (0.22, 1.7, 0.22))}      # where the seat's black is worn through to its yellow primer: the noise it is left above, and how close that lies each way. In runs along its plates' edges most, thin and in patches (dvids8630196)
# how deep paint is chipped back from a corner that stands out at most, mm; metal shows there
BARED = {"console": 1.3, "panel": 1.3, "case": 1.2, "black": 1.4, "bezel": 1.6, "sill": 1.7, "tray": 1.8, "floor": 2.2, "wall": 1.0, "wall_pale": 1.2, "plate": 1.0, "grey": 0.9, "yellow": 1.7, "red": 0.8, "throttle": 0.9, "tan": 0.9, "bottle": 0.8}
METAL = ((148, 146, 140), 0.5, 0.8)      # sRGB, roughness, metalness
SCRATCHED = {"panel": 0.6, "console": 0.7, "case": 0.5, "black": 0.65, "bezel": 0.45, "sill": 0.9, "tray": 0.8, "floor": 1.0, "wall": 0.5, "wall_pale": 0.6, "plate": 0.6, "seat": 0.6, "seat_edge": 0.5, "yellow": 0.6, "grey": 0.4, "throttle": 0.25, "metal": 0.6, "steel": 0.5, "steel_dark": 0.5, "grip": 0.25, "bottle": 0.5}
FLAKED = {"floor": 0.80, "tray": 0.83}      # where boots and gear have taken the paint off in patches, near an edge: the slow noise it is gone past
DIRT, SPECK = (72, 64, 54), (150, 143, 128)      # sRGB
CLEAN = {"dial": 0.2, "card": 0.4, "white": 0.5, "cream": 0.6, "lens": 0.0, "screen": 0.0, "glass": 0.0, "clear": 0.3, "fleece": 0.3, "window": 0.3, "grip": 0.35, "throttle": 0.35, "key": 0.5, "key_white": 0.7, "knob": 0.8, "hat_pale": 0.4}      # what keeps cleaner than the rest, and how far
MOTTLED = {"panel": 0.6, "console": 0.6, "case": 0.6, "black": 0.65, "bezel": 0.45, "tray": 0.7, "floor": 0.9, "sill": 0.7, "wall": 0.6, "wall_pale": 0.7, "plate": 0.5, "shield": 0.8, "shield_edge": 1.0, "seat": 0.5, "seat_edge": 0.5, "yellow": 0.35, "red": 0.3, "pad": 0.4, "pack": 0.45, "webbing": 0.45, "webbing_pale": 0.45, "teal": 0.4, "cord": 0.4, "knob": 0.3, "key_white": 0.25, "hat_pale": 0.2, "cream": 0.45, "grip": 0.5, "throttle": 0.45, "boot": 0.5, "tan": 0.5, "grey": 0.4, "bottle": 0.35}
TARNISHED = {"screw": 0.45, "steel": 0.4, "steel_dark": 0.35, "metal": 0.35, "bronze": 0.45}
APART = {"screw": (0.75, 2.1), "steel_dark": (0.85, 1.25), "metal": (0.8, 1.05), "knob": (0.9, 1.04), "key_white": (0.94, 1.03), "cream": (0.88, 1.05)}      # how far one part of a finish stands from the next in lightness, the least and the most
SMOOTH = ("grip", "key", "key_white", "hat_pale", "knob", "cream", "boot", "red", "throttle")      # moulded or handled: its sheen is uneven with the hands' grease
CREASED = {"pack": (24.0, 0.7), "pad": (30.0, 0.5), "boot": (18.0, 0.4), "shield": (45.0, 0.3), "shield_edge": (26.0, 0.25), "webbing": (40.0, 0.2)}      # how far apart cloth's creases lie, and how deep, mm
GRAINED = {"panel": 0.08, "console": 0.08, "case": 0.08, "black": 0.08, "bezel": 0.07, "shield": 0.12, "shield_edge": 0.10, "sill": 0.08, "tray": 0.09, "floor": 0.12, "wall": 0.07, "wall_pale": 0.07, "plate": 0.06, "seat": 0.06, "seat_edge": 0.06, "yellow": 0.04, "red": 0.02, "grey": 0.05, "throttle": 0.03, "grip": 0.04, "boot": 0.08, "knob": 0.025, "key_white": 0.015, "cream": 0.04, "tan": 0.05}      # the paint's or the moulding's own grain, mm
MOULDED = ("grip", "throttle")      # a satin moulding, its grain as fine as the sheet can hold
PRIMER = (0.52, 0.46, 0.19)


def linear(c):
	c = np.array(c, float) / 255
	return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


PART = re.compile(r"(\.(top|foot|head|ring|edge|pointer|slot)(\.\d+)*|\.\d+\.\d+)$")      # what an island's name says beyond the part it is of
WAYS = [np.linalg.qr(np.random.default_rng(k + 5).normal(size=(3, 3)))[0] for k in range(3)]      # the ways scratches run


class Paint:
	# Called with places (metres, Blender's axes), each one's finish, its own texel's size (mm), its face's normal, how far it lies from a
	# corner that stands out (mm) and how open it is to what lies within 12 mm (1 on an open face). Gives colour, sheen and height (mm)
	def __init__(self):
		self.names = None

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing, edge, nook):
		p, n = where * 1000, facing.astype(float)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
		colours, surfaces = np.array([COLOURS[k][:3] for k in names]), np.array([SURFACES[k] for k in names])
		colour, surface = colours[finish].copy(), surfaces[finish].copy()
		fine, cloud, grain = chart.noise(p, 2.3, 2), chart.noise(p + 71, 46, 3), chart.noise(p + 19, 0.9, 1)
		named = {k: i for i, k in enumerate(names)}
		take = lambda table, other=0.0: np.array([table.get(k, other) for k in names])[finish]
		# grain and mottle, and one part from the next
		colour *= (1 + 0.10 * (fine - 0.5) + 0.12 * (cloud - 0.5) + 0.10 * (grain - 0.5))[:, None]
		least, most = take({k: v[0] for k, v in APART.items()}, 1.0), take({k: v[1] for k, v in APART.items()}, 1.0)
		colour *= (least + (most - least) * np.array([zlib.crc32(PART.sub("", str(k)).encode()) % 997 / 997 for k in islands])[island])[:, None]
		# the weave, laid in the two ways across each face that lie nearest level and nearest upright
		height = np.zeros(len(p))
		for name, (pitch, deep) in WOVEN.items():
			own = finish == named.get(name, -1)
			if not own.any():
				continue
			q, m = p[own], n[own]
			u = np.cross(m, [0.0, 0.0, 1.0])
			flat = np.linalg.norm(u, axis=1) < 0.2
			u[flat] = np.cross(m[flat], [1.0, 0.0, 0.0])
			u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-6)
			v = np.cross(m, u)
			a, b = (q * u).sum(1) / pitch, (q * v).sum(1) / pitch
			pad = np.abs(np.sin(np.pi * a)) * np.abs(np.sin(np.pi * b))
			fine_ = np.clip((pitch / texel[own] - 2) / 2, 0, 1)      # too fine for the sheet, it is left out
			colour[own] *= (1 + fine_ * (1.5 * deep * np.sqrt(pad) - deep))[:, None]
			height[own] = fine_ * 0.16 * pitch * np.sqrt(pad)
		# the fleece's tufts, a few millimetres each
		own = finish == named.get("fleece", -1)
		if own.any():
			tuft = chart.noise(p[own] + 47, 5.5, 3)
			colour[own] *= (0.45 + 1.1 * tuft)[:, None]
			height[own] += 1.6 * (tuft - 0.5)
		# the paint's own grain, and the folds cloth takes: long soft ridges, most of them running one way
		rough, grained = chart.noise((p + 47) * np.where(np.isin(finish, [named.get(k, -1) for k in MOULDED]), 1.5, 1.0)[:, None], 1.7, 2) - 0.5, take(GRAINED)
		height += grained * np.clip(2.2 - texel, 0, 1) * rough * 3.2
		colour *= (1 + 0.16 * rough * (grained > 0.03))[:, None]
		apart, deep = take({k: v[0] for k, v in CREASED.items()}), take({k: v[1] for k, v in CREASED.items()})
		if (own := apart > 0).any():
			fold = chart.noise(p[own] @ WAYS[0].T / apart[own][:, None] / np.array([3.2, 0.6, 0.6]) + 601, 1.0, 2) - 0.5
			height[own] += 2.4 * deep[own] * fold
			colour[own] *= (1 + 0.5 * fold)[:, None]
		# the seat's black worn through to its primer
		for name, (over, close) in CHIPPED.items():
			own = finish == named.get(name, -1)
			if own.any():
				bare = np.clip((chart.noise((p[own] + 211) * close, 7, 4) + 0.5 * (chart.noise(p[own] + 83, 95, 2) - 0.5) - over) * 22, 0, 1)
				colour[own] += (np.array(PRIMER) - colour[own]) * bare[:, None]
				height[own] -= 0.06 * bare
		# dust where it can lie, wear where boots and hands go
		up = np.clip(n[:, 2], 0, 1) ** 2
		cloth = np.isin(finish, [named.get(k, -1) for k in WOVEN])
		screen = np.isin(finish, [named.get(k, -1) for k in ("screen", "lens")])
		dust = up * (0.01 + 0.055 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(screen, 0.15, np.where(cloth, 0.6, 1.0))
		colour += (np.array([0.107, 0.100, 0.084]) - colour) * dust[:, None]
		scuff = take(WORN) * np.clip((chart.noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
		tone = np.where(colour.mean(1) > 0.12, 0.8, 2.1)
		colour *= 1 + ((tone - 1) * scuff * 0.32)[:, None]
		surface[:, 0] += 0.10 * (fine - 0.5) + 0.25 * dust - 0.18 * scuff
		# paint faded and stained in patches, and rubbed pale where hands and sleeves pass
		painted = take(MOTTLED)
		patchy, spot = chart.noise(p + 811, 34, 3) - 0.5, chart.noise(p + 857, 9, 3)
		colour *= (1 + painted * (0.75 * patchy + 0.35 * (spot - 0.5)))[:, None]
		rubbed = painted * np.clip((chart.noise(p + 877, 24, 4) - 0.56) * 5, 0, 1) * np.clip((spot - 0.3) * 2.5, 0, 1)
		colour += (np.maximum(colour * 1.9, linear((74, 72, 68))) - colour) * (0.34 * rubbed)[:, None]
		surface[:, 0] -= 0.10 * rubbed
		stain = painted * np.clip((chart.noise(p + 1009, 19, 3) - 0.60) * 6, 0, 1)
		colour *= 1 - (0.34 * stain)[:, None] * np.array([0.88, 1.0, 1.1])
		# a metal dulls unevenly, one fastener from the next
		tarnish = take(TARNISHED)
		colour *= (1 - tarnish * np.clip(1.5 - 2.2 * chart.noise(p + 67, 17, 2), 0, 1) - 0.4 * tarnish * np.clip(1.6 - 2.4 * spot, 0, 1))[:, None]
		surface[:, 0] += 0.35 * tarnish * (spot - 0.4)
		# scratches: a noise drawn out long one of three ways
		amount = take(SCRATCHED)
		where_ = np.clip((chart.noise(p + 503, 55, 2) - 0.40) * 3.6, 0, 1) * amount
		cut = np.zeros(len(p), np.float32)
		for k, way in enumerate(WAYS):
			long = p @ way.T / np.array([24.0 + 9 * k, 0.9, 0.9])
			cut = np.maximum(cut, np.clip((chart.noise(long + 37 * k, 1.0, 1) - 0.89) * 18, 0, 1))
		cut *= where_
		colour += (linear((128, 126, 120)) - colour) * (cut * np.where(colour.mean(1) < 0.12, 0.15, 0.28))[:, None]      # faint on black, where strong ones look like snow
		height -= 0.05 * cut
		# dirt in the corners and round what stands on a face, pale specks on what faces up
		clean = take(CLEAN, 1.0)
		dirt = np.clip((0.90 - nook) * 1.9, 0, 1) * np.clip(0.35 + 1.3 * (cloud - 0.2), 0.2, 1) * clean
		colour += (linear(DIRT) * (0.55 + 0.5 * fine)[:, None] - colour) * (0.5 * dirt)[:, None]
		speck = np.clip((chart.noise(p + 907, 2.0, 1) - 0.90) * 14, 0, 1) * np.clip(0.25 + up, 0, 1) * clean * np.where(cloth, 0.5, 1.0)
		colour += (linear(SPECK) - colour) * (0.05 * speck)[:, None]
		surface[:, 0] += 0.25 * dirt + 0.1 * speck
		# hands' grease
		smooth = np.isin(finish, [named.get(k, -1) for k in SMOOTH])
		surface[smooth, 0] += 0.5 * (chart.noise(p[smooth] + 701, 15, 3) - 0.45)
		# paint chipped off the corners, deeper where a slow noise says it is handled, and in loose spots beside them
		back = take(BARED)
		patch, ragged = np.clip((chart.noise(p + 307, 75, 2) - 0.34) * 2.6, 0.0, 1.25), np.clip((chart.noise(p + 211, 6.5, 3) - 0.36) * 3.0, 0, 1.3)
		depth = back * patch * ragged
		chip = np.clip((depth - edge) / texel + 0.5, 0, 1) * np.clip(depth / texel, 0, 1)
		loose = np.clip((chart.noise(p + 401, 4.2, 2) - 0.87) * 14, 0, 1) * np.clip(patch * 1.4 - 0.4, 0, 1) * np.clip(1.3 - edge / np.maximum(back * 2, 1e-3), 0, 1) * (back > 0)
		chip = np.maximum(chip, loose)
		gone = take(FLAKED)
		if (own := gone > 0).any():
			near = np.clip(1.5 - edge[own] / np.maximum(back[own] * 6, 1e-3), 0, 1)
			chip[own] = np.maximum(chip[own], np.clip((chart.noise(p[own] + 1201, 30, 4) - gone[own]) * 40, 0, 1) * near * 0.6)
		shown, smoothness, metal = METAL
		colour += (linear(shown)[None] * (0.78 + 0.44 * fine)[:, None] - colour) * (0.66 * chip)[:, None]
		surface += (np.array([[smoothness, metal]]) - surface) * (0.85 * chip)[:, None]
		height -= 0.07 * chip
		surface[:, 0] = np.clip(surface[:, 0], 0.05, 1)
		return np.clip(colour, 0, 1).astype(np.float32), np.clip(surface, 0, 1).astype(np.float32), height.astype(np.float32)
