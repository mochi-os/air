# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's finishes and how its sheets are painted: each finish's own colour and sheen, its grain, the cloth's weave,
# dust on what faces up and wear on what a boot or a hand reaches. Its shade goes into the surface map alone. Colours in
# sRGB, read off three photos of a Rafale B's front seat (ck-m194's front-04, -05 and -10) as shares of the white placard
# on its wall, taken as three quarters white, in linear light; they agree to about a third. Its paints are lusterless in the
# photos, so 0.88 rough, past where the game drops the reflection (web/src/game/model.ts, LUSTERLESS), which lights a black
# more than its own colour does; the sills' rails alone keep a little, as front-07 and -10 show. The other sheens are
# guessed. The dust is the F/A-18C's: in the photos a level black has the colour of an upright one, but in the corners.
import numpy as np

from cockpit import chart

SEEN = {
	"panel": (62, 65, 69), "panel_grey": (98, 105, 113), "frame": (74, 75, 79), "case": (60, 62, 66), "black": (37, 37, 38), "dark": (15, 16, 17), "shield": (44, 44, 43), "edge": (128, 127, 122), "bezel": (47, 49, 52), "rail": (43, 43, 44), "seal": (142, 142, 136), "floor": (50, 51, 51), "ramp": (64, 65, 66), "cover": (112, 115, 118), "brush": (24, 24, 25),
	"key": (34, 35, 38), "key_grey": (112, 118, 121), "key_pale": (150, 150, 144), "knob": (70, 73, 76), "knob_dark": (40, 41, 43), "dial": (14, 15, 16), "grip": (52, 53, 56), "boot": (40, 40, 40), "leather": (47, 45, 43),
	"metal": (176, 177, 178), "steel": (120, 122, 125), "steel_dark": (64, 66, 68), "screw": (82, 84, 87), "copper": (156, 102, 66), "brass": (168, 134, 74), "worn": (176, 172, 166), "tin": (200, 203, 205),
	"yellow": (222, 160, 28), "red": (172, 38, 32), "white": (208, 208, 203), "orange": (226, 116, 34), "green": (40, 110, 62), "card": (214, 210, 202), "label": (166, 36, 32), "dot_green": (58, 142, 84), "dot_pink": (204, 122, 140), "dot_blue": (66, 104, 164),
	"screen": (10, 11, 13), "screen_blue": (12, 13, 20), "lens": (30, 32, 32), "lens_violet": (52, 38, 88), "lens_blue": (28, 40, 78), "edge_glass": (120, 142, 130),
	"cushion": (122, 119, 114), "cushion_dark": (84, 81, 77), "cloth": (46, 46, 47), "webbing": (62, 61, 62), "stitch": (142, 138, 130), "flag": (188, 48, 38), "rose": (170, 58, 54), "hose": (112, 126, 88), "pink": (198, 118, 132), "teal": (52, 96, 108),
}
COLOURS = {k: tuple(float(v) for v in np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4)) for k, c in SEEN.items()}
COLOURS["glass"] = (0.88, 0.94, 0.86, 0.10)
# roughness, metalness
SURFACES = {k: (0.88, 0.0) for k in SEEN} | {
	"rail": (0.78, 0), "shield": (0.95, 0), "edge": (0.6, 0.3),
	"key": (0.5, 0), "key_grey": (0.55, 0), "key_pale": (0.5, 0), "knob": (0.55, 0), "knob_dark": (0.5, 0), "dial": (0.5, 0), "grip": (0.72, 0), "leather": (0.78, 0),
	"metal": (0.3, 1.0), "steel": (0.45, 1.0), "steel_dark": (0.5, 0.6), "screw": (0.5, 0.7), "copper": (0.4, 0.9), "brass": (0.4, 0.9), "worn": (0.45, 0.6), "tin": (0.12, 1.0),
	"yellow": (0.8, 0), "red": (0.8, 0), "orange": (0.8, 0), "label": (0.8, 0), "screen": (0.16, 0), "screen_blue": (0.14, 0), "lens": (0.25, 0), "lens_violet": (0.08, 0), "lens_blue": (0.1, 0), "edge_glass": (0.2, 0),
	"cushion": (1, 0), "cushion_dark": (1, 0), "cloth": (1, 0), "webbing": (1, 0), "stitch": (1, 0), "flag": (1, 0), "rose": (0.5, 0), "hose": (0.9, 0), "pink": (0.7, 0), "teal": (0.6, 0), "glass": (0.05, 0)}
WOVEN = {"cushion": (1.5, 0.16), "cushion_dark": (1.5, 0.16), "cloth": (1.6, 0.22), "webbing": (1.6, 0.2), "hose": (1.8, 0.25), "flag": (1.2, 0.12), "shield": (0.9, 0.12)}      # pitch of the weave, mm, and how dark its hollows are
WORN = {"panel": 0.4, "panel_grey": 0.45, "frame": 0.5, "case": 0.6, "black": 0.5, "floor": 1.0, "ramp": 1.2, "rail": 0.6, "bezel": 0.3, "yellow": 0.45, "orange": 0.5, "red": 0.35, "knob_dark": 0.4, "grip": 0.5, "leather": 0.5, "key_grey": 0.3, "shield": 0.3, "cover": 0.3}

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
		screen = np.isin(finish, [named.get(k, -1) for k in ("screen", "screen_blue", "lens", "lens_violet", "lens_blue", "tin")])
		dust = up * (0.01 + 0.055 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(screen, 0.15, np.where(cloth, 0.6, 1.0))
		colour += (np.array([0.107, 0.100, 0.084]) - colour) * dust[:, None]
		scuff = take(WORN) * np.clip((chart.noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
		tone = np.where(colour.mean(1) > 0.12, 0.8, 2.1)
		colour *= 1 + ((tone - 1) * scuff * 0.32)[:, None]
		surface[:, 0] = np.clip(surface[:, 0] + 0.10 * (fine - 0.5) + 0.25 * dust - 0.18 * scuff, 0.05, 1)
		return np.clip(colour, 0, 1).astype(np.float32), surface.astype(np.float32)
