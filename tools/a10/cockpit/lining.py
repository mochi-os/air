# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C cockpit's finishes and how its sheets are painted (after the F-16C's, ../../f16/cockpit/lining.py): each
# finish's own colour and sheen, its grain, the cushions' weave, dust on what faces up and wear on what a boot or a hand
# reaches. Its shade goes into the surface map alone. Colours in sRGB: the grey structure is FS 36231's own, and the rest
# the F-16C's, but for the few read off commons-a10c-cockpit-2012 as shares of the grey beside them, to about a fifth: the
# faded plum and rose, the throttles' worn plate, the quilted wall, the green-grey of the cushions, and the clear bars of the
# fire handles over their dark core, 1.1 to 1.3 times as light as the black beside them there and in dvidsv393813-t132. The
# lusterless paints are as rough as the F/A-18C's (0.88): the game drops the reflection of a paint past 0.85 (model.ts
# LUSTERLESS), which under it lights a black more than its own colour does. The other sheens are guessed, and the dust is the
# F/A-18C's, thin.
import numpy as np

from cockpit import chart

SEEN = {
	"frame": (120, 124, 126), "wall": (112, 116, 118), "floor": (62, 63, 62), "plate": (158, 161, 163), "rail": (40, 37, 35), "seal": (26, 26, 27), "shield": (31, 32, 33), "panel": (47, 48, 50), "case": (52, 54, 56),
	"black": (38, 39, 41), "dark": (16, 17, 18), "bezel": (58, 63, 65), "key": (30, 31, 33), "key_grey": (112, 118, 121), "key_pale": (118, 122, 119), "ivory": (182, 179, 169), "panel_grey": (82, 85, 87), "knob": (104, 109, 113), "dial": (14, 15, 16), "grip": (30, 30, 31), "boot": (104, 104, 103),
	"metal": (176, 177, 178), "steel": (120, 122, 125), "steel_dark": (66, 67, 68), "screw": (74, 76, 78), "bronze": (112, 88, 60), "tan": (150, 128, 98),
	"yellow": (222, 160, 28), "red": (176, 34, 30), "white": (208, 208, 203), "orange": (204, 104, 30), "green": (40, 110, 62), "bottle": (34, 116, 62), "card": (206, 204, 196), "screen": (10, 11, 13), "lens": (30, 32, 32), "clear": (150, 156, 160),
	"cushion": (110, 118, 109), "cushion_dark": (86, 92, 85), "pack": (42, 44, 42), "pad": (74, 77, 80), "webbing": (174, 177, 176),
	"plum": (90, 67, 72), "russet": (70, 51, 43), "frosted": (56, 59, 63), "rose": (168, 78, 74), "worn": (84, 78, 72), "quilt": (96, 102, 106), "deck": (118, 122, 124), "olive": (92, 94, 62), "seat": (132, 138, 142), "fleece": (30, 30, 30), "green_webbing": (92, 112, 100), "leather": (36, 36, 37),
}
COLOURS = {k: tuple(float(v) for v in np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4)) for k, c in SEEN.items()}
COLOURS["glass"] = (0.88, 0.94, 0.86, 0.10)
# roughness, metalness
SURFACES = {k: (0.88, 0.0) for k in SEEN} | {"knob": (0.55, 0), "key_grey": (0.55, 0), "key_pale": (0.5, 0), "ivory": (0.55, 0), "steel_dark": (0.5, 0.6), "dial": (0.5, 0), "metal": (0.32, 1.0), "steel": (0.45, 1.0), "screw": (0.5, 0.7), "bronze": (0.45, 0.6), "screen": (0.16, 0), "lens": (0.25, 0), "key": (0.5, 0), "grip": (0.42, 0), "clear": (0.12, 0),
	"cushion": (1, 0), "cushion_dark": (1, 0), "pack": (1, 0), "pad": (0.95, 0), "webbing": (1, 0), "shield": (0.95, 0), "boot": (0.75, 0), "seal": (0.7, 0), "red": (0.45, 0), "rail": (0.6, 0), "bottle": (0.4, 0), "glass": (0.05, 0),
	"russet": (0.5, 0.3), "frosted": (0.2, 0), "rose": (0.6, 0), "quilt": (0.95, 0), "olive": (0.7, 0), "seat": (0.6, 0), "fleece": (1, 0), "green_webbing": (0.95, 0), "leather": (0.6, 0)}
WOVEN = {"quilt": (1.3, 0.12), "green_webbing": (1.6, 0.2), "fleece": (3.2, 0.3), "cushion": (1.5, 0.16), "cushion_dark": (1.5, 0.16), "pack": (1.6, 0.2), "webbing": (1.6, 0.2), "pad": (1.2, 0.12), "shield": (0.9, 0.12)}      # pitch of the weave, mm, and how dark its hollows are
WORN = {"deck": 1.0, "worn": 0.8, "plum": 0.3, "russet": 0.8, "seat": 0.5, "panel": 0.3, "panel_grey": 0.45, "frame": 0.45, "wall": 0.35, "floor": 1.0, "plate": 0.5, "rail": 1.0, "black": 0.35, "case": 0.3, "bezel": 0.25, "yellow": 0.45, "red": 0.35, "knob": 0.4, "ivory": 0.4, "key_grey": 0.3, "grip": 0.35, "shield": 0.3}


class Paint:
	# Called with places (metres, Blender's axes), each one's finish, and its face's normal
	def __init__(self):
		self.names = None

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing):
		p, n = where * 1000, facing.astype(float)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
		colours, surfaces = np.array([COLOURS[k][:3] for k in names]), np.array([SURFACES[k] for k in names])
		colour, surface = colours[finish].copy(), surfaces[finish].copy()
		fine, cloud, grain = chart.noise(p, 2.3, 2), chart.noise(p + 71, 46, 3), chart.noise(p + 19, 0.9, 1)
		named = {k: i for i, k in enumerate(names)}
		take = lambda table: np.array([table.get(k, 0.0) for k in names])[finish]
		# grain and mottle
		colour *= (1 + 0.10 * (fine - 0.5) + 0.12 * (cloud - 0.5) + 0.10 * (grain - 0.5))[:, None]
		# the weave, laid in the two ways across each face that lie nearest level and nearest upright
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
			fine_ = np.clip((pitch / np.asarray(texel, float) - 2) / 2, 0, 1)      # too fine for the sheet, it is left out
			colour[own] *= (1 + fine_ * (1.5 * deep * np.sqrt(pad) - deep))[:, None]
		# dust where it can lie, wear where boots and hands go
		up = np.clip(n[:, 2], 0, 1) ** 2
		cloth = np.isin(finish, [named.get(k, -1) for k in WOVEN])
		screen = np.isin(finish, [named.get(k, -1) for k in ("screen", "lens")])
		dust = up * (0.01 + 0.055 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(screen, 0.15, np.where(cloth, 0.6, 1.0))
		colour += (np.array([0.107, 0.100, 0.084]) - colour) * dust[:, None]
		scuff = take(WORN) * np.clip((chart.noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
		tone = np.where(colour.mean(1) > 0.12, 0.8, 2.1)
		colour *= 1 + ((tone - 1) * scuff * 0.32)[:, None]
		surface[:, 0] = np.clip(surface[:, 0] + 0.10 * (fine - 0.5) + 0.25 * dust - 0.18 * scuff, 0.05, 1)
		return np.clip(colour, 0, 1).astype(np.float32), surface.astype(np.float32)
