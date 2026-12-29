# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's finishes and how its sheets are painted: each finish's own colour and sheen, its grain, the cushions'
# weave, dust on what faces up and wear on what a boot or a hand reaches. Its shade goes into the surface map alone.
# Colours in sRGB, read off the two cockpit photos against the white of their lettering (taken as 0.65 in linear light);
# the exhibit's photo is the bluer, so the panels' is their mean. Sheens guessed, and how deep each cloth's weave lies.
import numpy as np

from cockpit import chart

SEEN = {
	"panel": (83, 108, 123), "panel_light": (98, 126, 141), "wall": (65, 90, 104), "floor": (58, 66, 70), "sill": (122, 146, 156), "arch": (30, 32, 34), "seal": (22, 22, 23),
	"black": (36, 37, 39), "dark": (20, 21, 23), "bezel": (30, 31, 33), "key": (24, 25, 27), "knob": (40, 41, 43), "dial": (96, 98, 100), "grip": (44, 43, 42), "shield": (28, 29, 30),
	"metal": (176, 177, 178), "steel": (120, 122, 125), "steel_dark": (74, 74, 72), "screw": (120, 130, 134), "bronze": (150, 128, 92), "tin": (160, 168, 174),
	"yellow": (212, 176, 74), "red": (178, 38, 34), "white": (205, 206, 202), "orange": (196, 128, 44), "screen": (12, 14, 17), "lens": (44, 50, 46), "clear": (92, 97, 100),
	"cushion": (150, 150, 128), "cloth": (128, 134, 126), "pad": (92, 97, 104), "webbing": (156, 153, 149), "strap": (104, 124, 132), "pan": (50, 50, 48), "seat": (66, 82, 90), "rubber": (26, 26, 27), "hose": (88, 91, 95), "tan": (120, 100, 70), "leather": (72, 70, 68),
	"lamp": (84, 114, 132), "tread": (88, 108, 116), "thread": (196, 160, 84), "stitch": (52, 56, 60), "knurl": (52, 53, 58), "hide": (40, 39, 38), "waffle": (124, 122, 94), "mesh": (116, 140, 104), "sleeve": (92, 104, 116), "scarlet": (132, 26, 26), "worn": (122, 124, 126),
}
COLOURS = {k: tuple(float(v) for v in np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4)) for k, c in SEEN.items()}
COLOURS["glass"] = (0.80, 0.93, 0.86, 0.12)
# roughness, metalness. A colour read off a photo holds its sheen already, so the matt paints stand past 0.85, where the engine (`model.ts`, LUSTERLESS) adds none: under it, the sun lights a black by its sheen more than by its colour
SURFACES = {k: (0.9, 0.0) for k in SEEN} | {"knob": (0.75, 0), "steel_dark": (0.5, 0.6), "dial": (0.5, 0), "metal": (0.3, 1.0), "steel": (0.45, 1.0), "screw": (0.45, 0.8), "bronze": (0.42, 1.0), "tin": (0.5, 0.8), "screen": (0.16, 0), "lens": (0.25, 0), "key": (0.88, 0), "grip": (0.72, 0),
	"cushion": (1, 0), "cloth": (1, 0), "pad": (0.95, 0), "tan": (1, 0), "webbing": (1, 0), "strap": (0.95, 0), "leather": (0.78, 0), "seat": (0.78, 0), "pan": (0.8, 0), "red": (0.8, 0), "yellow": (0.8, 0), "hose": (0.75, 0), "glass": (0.05, 0),
	"lamp": (0.6, 0), "tread": (0.8, 0), "thread": (0.8, 0), "stitch": (0.9, 0), "knurl": (0.72, 0), "hide": (0.85, 0), "waffle": (1, 0), "mesh": (1, 0), "sleeve": (0.95, 0), "scarlet": (0.8, 0), "worn": (0.45, 0.7)}
# the weave's pitch, mm, how dark its hollows are, how deep they lie, mm, and how it runs: square, on the slant, staggered or staggered round holes
WOVEN = {"cushion": (4.4, 0.34, 0.4, ""), "cloth": (1.4, 0.16, 0.12, ""), "tan": (1.6, 0.2, 0.15, ""), "webbing": (2.2, 0.22, 0.22, "slant"), "strap": (2.0, 0.2, 0.2, "slant"), "pad": (1.2, 0.12, 0.1, ""), "waffle": (4.2, 0.44, 0.6, "staggered"), "mesh": (4.0, 0.42, 0.7, "holes"), "sleeve": (1.4, 0.16, 0.1, ""), "knurl": (1.9, 0.4, 0.28, "slant")}
CREASED = {"waffle": 0.5, "mesh": 0.4, "sleeve": 1.1, "webbing": 0.35, "strap": 0.3, "pad": 0.6, "hide": 0.8, "tan": 0.6}      # how far its folds rise and fall, mm
WORN = {"panel": 0.3, "panel_light": 0.3, "wall": 0.3, "floor": 0.9, "black": 0.35, "sill": 0.8, "arch": 0.5, "seat": 0.7, "pan": 0.7, "bezel": 0.25, "yellow": 0.4, "red": 0.35, "knob": 0.4, "grip": 0.35, "leather": 0.6, "tread": 2.2, "lamp": 0.4, "knurl": 0.5, "hide": 0.5, "scarlet": 0.4, "steel_dark": 0.5}
# how far paint is gone from the edges that stand out, and the metal or primer under it
EDGED = {"panel": 0.55, "panel_light": 0.5, "wall": 0.35, "black": 0.6, "bezel": 0.3, "key": 0.25, "knob": 0.45, "grip": 0.75, "knurl": 0.9, "pan": 0.6, "tread": 0.9, "lamp": 0.6, "red": 0.5, "scarlet": 0.5, "yellow": 0.6, "seat": 0.6, "steel_dark": 0.5, "shield": 0.2, "floor": 0.8}
BARE, METAL = np.array([0.30, 0.31, 0.31]), (0.42, 0.75)


class Paint:
	# Called with places (metres, Blender's axes), each one's finish, its face's normal and how near it lies to an edge that
	# stands out. Gives colour, (roughness, metalness) and depth, mm
	def __init__(self):
		self.names = None

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing, near):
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
		depth = take(CREASED) * (chart.noise(p + 211, 17, 2) - 0.5) * 2
		for name, (pitch, dark, deep, runs) in WOVEN.items():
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
			if runs == "slant":
				a, b = (a + b) * 0.7071, (a - b) * 0.7071
			elif runs == "staggered":
				a = a + 0.5 * (np.floor(b) % 2)
			elif runs == "holes":
				b = b / 0.866
				a = a + 0.5 * (np.floor(b) % 2)
			rise = np.sqrt(np.abs(np.sin(np.pi * a)) * np.abs(np.sin(np.pi * b))) if runs != "holes" else np.clip((np.hypot(a % 1 - 0.5, (b % 1 - 0.5) * 0.866) - 0.20) / 0.14, 0, 1)
			fine_ = np.clip((pitch / np.asarray(texel, float) - 2) / 2, 0, 1)      # too fine for the sheet, it is left out
			colour[own] *= (1 + fine_ * (1.5 * dark * rise - dark))[:, None]
			depth[own] += fine_ * deep * (1 - rise)
		# dust where it can lie, near even (in patches it reads as camouflage on the black), wear where boots and hands go
		up = np.clip(n[:, 2], 0, 1) ** 2
		cloth = np.isin(finish, [named.get(k, -1) for k in WOVEN])
		screen = np.isin(finish, [named.get(k, -1) for k in ("screen", "lens")])
		dust = up * (0.01 + 0.055 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(screen, 0.15, np.where(cloth, 0.6, 1.0))
		colour += (np.array([0.107, 0.100, 0.084]) - colour) * dust[:, None]
		scuff = take(WORN) * np.clip((chart.noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
		tone = np.where(colour.mean(1) > 0.12, 0.8, 2.1)
		colour *= 1 + ((tone - 1) * scuff * 0.32)[:, None]
		# paint chipped from the edges, and rubbed bare in patches on the sill's tread
		chip = np.clip(near * take(EDGED) * 1.7 + (chart.noise(p + 307, 2.6, 2) - 0.5) * 1.5 + (chart.noise(p + 401, 24, 2) - 0.5) * 1.6 - 0.72, 0, 1) * (near > 0)
		tread = finish == named.get("tread", -1)
		chip = np.where(tread, np.maximum(chip, np.clip((chart.noise(p * [0.3, 1, 1] + 503, 9, 3) - 0.60) * 6, 0, 0.7) * np.clip(0.4 + 1.2 * fine, 0, 1)), chip)
		colour += (BARE * (0.85 + 0.3 * grain)[:, None] - colour) * (chip * 0.8)[:, None]
		surface[:, 0] = np.clip(surface[:, 0] + 0.10 * (fine - 0.5) + 0.25 * dust - 0.18 * scuff, 0.05, 1)
		surface += (np.array(METAL) - surface) * (chip * 0.7)[:, None]
		return np.clip(colour, 0, 1).astype(np.float32), surface.astype(np.float32), depth.astype(np.float32)
