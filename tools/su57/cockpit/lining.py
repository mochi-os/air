# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's finishes and how its sheets are painted: each finish's own colour and sheen, its grain, the cushions'
# weave, dust on what faces up and wear on what a boot or a hand reaches. Its shade goes into the surface map alone.
# Colours in sRGB, read off the two cockpit photos against the white of their lettering (taken as 0.65 in linear light);
# the exhibit's photo is the bluer, so the panels' is their mean. Sheens guessed.
import numpy as np

from cockpit import chart

SEEN = {
	"panel": (86, 108, 121), "panel_light": (101, 125, 138), "wall": (70, 90, 101), "floor": (58, 66, 70), "sill": (122, 146, 156), "arch": (30, 32, 34), "seal": (22, 22, 23),
	"black": (36, 37, 39), "dark": (20, 21, 23), "bezel": (30, 31, 33), "key": (24, 25, 27), "knob": (40, 41, 43), "dial": (96, 98, 100), "grip": (44, 43, 42), "shield": (28, 29, 30),
	"metal": (176, 177, 178), "steel": (120, 122, 125), "steel_dark": (74, 74, 72), "screw": (120, 130, 134), "bronze": (150, 128, 92), "tin": (160, 168, 174),
	"yellow": (212, 176, 74), "red": (178, 38, 34), "white": (205, 206, 202), "orange": (196, 128, 44), "screen": (12, 14, 17), "lens": (44, 50, 46), "clear": (92, 97, 100),
	"cushion": (150, 150, 128), "cloth": (128, 134, 126), "pad": (92, 97, 104), "webbing": (196, 192, 180), "strap": (104, 124, 132), "pan": (50, 50, 48), "seat": (66, 82, 90), "rubber": (26, 26, 27), "hose": (88, 91, 95), "tan": (120, 100, 70), "leather": (72, 70, 68),
}
COLOURS = {k: tuple(float(v) for v in np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4)) for k, c in SEEN.items()}
COLOURS["glass"] = (0.80, 0.93, 0.86, 0.12)
# roughness, metalness
SURFACES = {k: (0.86, 0.0) for k in SEEN} | {"panel": (0.72, 0), "panel_light": (0.72, 0), "knob": (0.55, 0), "steel_dark": (0.5, 0.6), "dial": (0.5, 0), "metal": (0.3, 1.0), "steel": (0.45, 1.0), "screw": (0.45, 0.8), "bronze": (0.42, 1.0), "tin": (0.5, 0.8), "screen": (0.16, 0), "lens": (0.25, 0), "key": (0.5, 0), "grip": (0.45, 0),
	"cushion": (1, 0), "cloth": (1, 0), "pad": (0.95, 0), "tan": (1, 0), "webbing": (1, 0), "strap": (0.95, 0), "leather": (0.62, 0), "rubber": (0.7, 0), "seal": (0.7, 0), "seat": (0.6, 0), "pan": (0.6, 0), "red": (0.5, 0), "yellow": (0.6, 0), "hose": (0.6, 0), "arch": (0.6, 0), "glass": (0.05, 0)}
WOVEN = {"cushion": (4.4, 0.34), "cloth": (1.4, 0.16), "tan": (1.6, 0.2), "webbing": (1.6, 0.2), "strap": (1.4, 0.2), "pad": (1.2, 0.12)}      # pitch of the weave, mm, and how dark its hollows are
WORN = {"panel": 0.3, "panel_light": 0.3, "wall": 0.25, "floor": 0.9, "black": 0.35, "sill": 0.8, "arch": 0.5, "seat": 0.7, "pan": 0.7, "bezel": 0.25, "yellow": 0.4, "red": 0.35, "knob": 0.4, "grip": 0.35, "leather": 0.6}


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
		# dust where it can lie, near even (in patches it reads as camouflage on the black), wear where boots and hands go
		up = np.clip(n[:, 2], 0, 1) ** 2
		cloth = np.isin(finish, [named.get(k, -1) for k in WOVEN])
		screen = np.isin(finish, [named.get(k, -1) for k in ("screen", "lens")])
		dust = up * (0.05 + 0.04 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(screen, 0.15, np.where(cloth, 0.6, 1.0))
		colour += (np.array([0.20, 0.185, 0.155]) - colour) * dust[:, None]
		scuff = take(WORN) * np.clip((chart.noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
		tone = np.where(colour.mean(1) > 0.12, 0.8, 2.1)
		colour *= 1 + ((tone - 1) * scuff * 0.32)[:, None]
		surface[:, 0] = np.clip(surface[:, 0] + 0.10 * (fine - 0.5) + 0.25 * dust - 0.18 * scuff, 0.05, 1)
		return np.clip(colour, 0, 1).astype(np.float32), surface.astype(np.float32)
