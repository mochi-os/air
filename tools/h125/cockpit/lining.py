# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's finishes: each one's own colour and sheen, its grain, the cloth's weave, dust on what faces up and wear on
# what a boot or a hand reaches. Its shade goes into the surface map alone. Colours in sRGB, read off
# airbus-pm38-898593 and helixel-hx24_2 as shares of the white lettering and the grey trim beside them; sheens guessed.
import numpy as np

from cockpit import chart

SEEN = {
	"panel": (58, 60, 64), "plate": (44, 46, 49), "plate_edge": (74, 76, 80), "bezel": (40, 42, 45), "black": (22, 23, 25), "dark": (12, 12, 13), "gloss": (6, 6, 7), "screen": (5, 6, 7), "key": (34, 35, 38), "knob": (52, 54, 58), "lens": (60, 62, 62), "clear": (150, 158, 164),
	"steel": (150, 152, 154), "metal": (178, 179, 180), "brass": (150, 128, 84), "white": (222, 222, 218), "red": (196, 34, 26), "yellow": (222, 160, 28), "blue": (22, 98, 172), "green": (40, 150, 70),
	"hood": (52, 53, 56), "console": (40, 42, 45), "crackle": (36, 38, 42), "worn_steel": (150, 151, 152), "trim": (128, 131, 135), "frame": (88, 91, 95), "floor": (58, 55, 54), "rubber": (30, 30, 32), "grip": (26, 27, 29), "checked": (30, 31, 33), "boot": (28, 28, 30), "seat": (40, 40, 43), "seat_side": (98, 100, 107), "shell": (27, 28, 30), "webbing": (34, 35, 37), "lining": (176, 178, 178), "placard": (206, 206, 200),
}
COLOURS = {k: tuple(float(v) for v in np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4)) for k, c in SEEN.items()}
COLOURS["glass"] = (0.9, 0.93, 0.93, 0.12)
# roughness, metalness
SURFACES = {k: (0.8, 0.0) for k in SEEN} | {"panel": (0.62, 0), "plate": (0.6, 0), "plate_edge": (0.55, 0), "bezel": (0.58, 0), "black": (0.5, 0), "gloss": (0.08, 0), "screen": (0.12, 0), "key": (0.5, 0), "knob": (0.5, 0), "lens": (0.25, 0), "clear": (0.1, 0), "steel": (0.42, 0.9), "metal": (0.3, 1.0), "brass": (0.4, 0.9),
	"red": (0.42, 0), "yellow": (0.5, 0), "blue": (0.45, 0), "hood": (0.85, 0), "console": (0.6, 0), "crackle": (0.7, 0), "worn_steel": (0.38, 0.9), "trim": (0.62, 0), "floor": (1, 0), "rubber": (0.72, 0), "grip": (0.45, 0), "checked": (0.55, 0), "boot": (0.7, 0), "seat": (1, 0), "seat_side": (1, 0), "shell": (0.55, 0), "webbing": (0.95, 0), "glass": (0.05, 0)}
WOVEN = {"seat": (1.6, 0.18), "seat_side": (1.5, 0.14), "webbing": (1.5, 0.2), "floor": (2.4, 0.3)}      # pitch of the weave, mm, and how dark its hollows are
WORN = {"panel": 0.25, "plate": 0.3, "bezel": 0.25, "console": 0.4, "crackle": 0.4, "worn_steel": 0.9, "frame": 0.4, "trim": 0.35, "floor": 0.8, "red": 0.35, "knob": 0.35, "key": 0.25, "grip": 0.35, "checked": 0.3, "rubber": 0.6, "hood": 0.25, "shell": 0.5, "seat": 0.2}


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
		dust = up * (0.05 + 0.22 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(screen, 0.15, np.where(cloth, 0.6, 1.0))
		colour += (np.array([0.20, 0.185, 0.155]) - colour) * dust[:, None]
		scuff = take(WORN) * np.clip((chart.noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
		tone = np.where(colour.mean(1) > 0.12, 0.8, 2.1)
		colour *= 1 + ((tone - 1) * scuff * 0.32)[:, None]
		surface[:, 0] = np.clip(surface[:, 0] + 0.10 * (fine - 0.5) + 0.25 * dust - 0.18 * scuff, 0.05, 1)
		return np.clip(colour, 0, 1).astype(np.float32), surface.astype(np.float32)
