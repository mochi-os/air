# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's finishes and how its sheets are painted: each finish's colour and sheen, its grain, the cushions' weave,
# dust on what faces up and wear where a boot or a hand reaches. The shade goes into the surface map alone. Colours in
# sRGB: the panels' grey and the key panels' black read off the J-10C's (g-j10c-panel) against the white of its
# lettering, the rest guessed from it and the J-15 trainer's (g-j15-replica).
import numpy as np

SEEN = {
	"grey": (124, 132, 140), "wall": (78, 85, 93), "panel": (50, 53, 57), "black": (36, 37, 39), "bezel_black": (42, 43, 46), "dark": (22, 23, 25), "bay": (104, 107, 107), "duct": (150, 153, 154), "ledge": (150, 153, 152), "seal": (92, 86, 80),
	"key": (24, 25, 27), "knob": (56, 58, 60), "metal": (176, 177, 178), "steel": (120, 122, 125), "strut": (150, 150, 150), "bare": (166, 167, 168), "screw": (150, 151, 152), "bronze": (140, 112, 70), "trim": (132, 132, 128),
	"grip": (30, 30, 31), "rubber": (27, 27, 28), "brush": (62, 52, 42), "hose": (84, 88, 92), "circuit": (52, 92, 60), "cloth": (66, 70, 56), "leather": (54, 52, 49), "webbing": (104, 98, 76),
	"yellow": (214, 158, 28), "red": (176, 32, 24), "white": (205, 206, 202), "screen": (12, 16, 16), "lens": (44, 50, 46),
}
COLOURS = {k: np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4) for k, c in SEEN.items()}
# roughness, metalness. Matt paints stand past 0.85, where the engine (`model.ts`, LUSTERLESS) adds no sheen: under it the sun
# lights a black by its sheen more than by its colour
SURFACES = {k: (0.91, 0.0) for k in SEEN} | {
	"knob": (0.75, 0), "key": (0.8, 0), "grip": (0.72, 0), "metal": (0.3, 1), "steel": (0.45, 1), "strut": (0.45, 1), "bare": (0.4, 1), "screw": (0.4, 1), "bronze": (0.42, 1), "screen": (0.16, 0), "lens": (0.25, 0), "rubber": (0.7, 0), "hose": (0.6, 0),
	"cloth": (1, 0), "webbing": (1, 0), "brush": (1, 0), "leather": (0.62, 0), "red": (0.7, 0), "yellow": (0.8, 0), "bezel_black": (0.85, 0),
}
WOVEN = {"cloth": (1.6, 0.22), "webbing": (1.5, 0.24)}      # the weave's pitch, mm, and how dark its hollows are
WORN = {"grey": 0.35, "wall": 0.3, "panel": 0.35, "black": 0.4, "ledge": 0.9, "bezel_black": 0.25, "yellow": 0.5, "red": 0.35, "knob": 0.4, "grip": 0.35, "leather": 0.6, "metal": 0.3}
LATTICE = np.random.default_rng(35).random((64, 64, 64), np.float32)
TURN = np.array([[0.36, 0.48, -0.8], [-0.8, 0.6, 0.0], [0.48, 0.64, 0.6]], np.float32)


def noise(p, scale, octaves=3):
	# Smooth noise in space, 0..1 with its middle at a half, `scale` a cell of its coarsest octave
	out, q = np.zeros(len(p), np.float32), (p @ TURN).astype(np.float32) / scale
	for k in range(octaves):
		i = np.floor(q)
		f = q - i
		f, i = f * f * (3 - 2 * f), i.astype(np.int32)
		for corner in range(8):
			o = np.array([corner & 1, corner >> 1 & 1, corner >> 2 & 1])
			out += LATTICE[tuple(((i + o) & 63).T)] * np.prod(np.where(o, f, 1 - f), -1) * 0.5**k
		q = q @ TURN * 2 + 11.3
	return out / (2 - 0.5 ** (octaves - 1))


def paint(p, n, finish, names, texel):
	# Places in millimetres, each one's face's normal (Blender's axes) and finish, an index into names; texel in millimetres:
	# its colour, linear, and its roughness and metalness
	colour = np.array([COLOURS[k] for k in names])[finish]
	surface = np.array([SURFACES[k] for k in names], float)[finish]
	fine, cloud, grain = noise(p, 2.3, 2), noise(p + 71, 46, 3), noise(p + 19, 0.9, 1)
	take = lambda table: np.array([table.get(k, 0.0) for k in names], float)[finish]
	colour = colour * (1 + 0.10 * (fine - 0.5) + 0.12 * (cloud - 0.5) + 0.10 * (grain - 0.5))[:, None]
	for name, (pitch, deep) in WOVEN.items():      # laid the two ways across each face that lie nearest level and upright
		own = finish == names.index(name) if name in names else np.zeros(len(p), bool)
		if not own.any():
			continue
		m = n[own]
		u = np.cross(m, [0.0, 0.0, 1.0])
		flat = np.linalg.norm(u, axis=1) < 0.2
		u[flat] = np.cross(m[flat], [1.0, 0.0, 0.0])
		u /= np.maximum(np.linalg.norm(u, axis=1, keepdims=True), 1e-6)
		a, b = (p[own] * u).sum(1) / pitch, (p[own] * np.cross(m, u)).sum(1) / pitch
		pad = np.abs(np.sin(np.pi * a)) * np.abs(np.sin(np.pi * b))
		colour[own] *= (1 + np.clip((pitch / texel - 2) / 2, 0, 1) * (1.5 * deep * np.sqrt(pad) - deep))[:, None]      # too fine for the sheet, it is left out
	up = np.clip(n[:, 2], 0, 1) ** 2      # dust near even, thin and dark: in patches it reads as camouflage, and light it turns a black tan in the sun
	dust = up * (0.01 + 0.055 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(take({"screen": 1, "lens": 1}) > 0, 0.15, np.where(take({k: 1 for k in WOVEN}) > 0, 0.6, 1.0))
	colour += (np.array([0.107, 0.100, 0.084]) - colour) * dust[:, None]
	scuff = take(WORN) * np.clip((noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
	tone = np.where(colour.mean(1) > 0.12, 0.8, 2.1)
	colour *= 1 + ((tone - 1) * scuff * 0.32)[:, None]
	surface[:, 0] = np.clip(surface[:, 0] + 0.10 * (fine - 0.5) + 0.25 * dust - 0.18 * scuff, 0.05, 1)
	return np.clip(colour, 0, 1).astype(np.float32), surface.astype(np.float32)
