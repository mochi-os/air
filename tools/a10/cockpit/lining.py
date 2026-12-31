# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C cockpit's finishes and how its sheets are painted (after the F-16C's, ../../f16/cockpit/lining.py): each
# finish's own colour and sheen, its grain, the cloth's weave and folds, dust on what faces up and wear on what a boot or a
# hand reaches. Its shade goes into the surface map alone.
#
# Colours in sRGB. The blacks are read in linear light as shares of the displays' grey keys beside them in the same light: the
# panels 0.045 (dvids2968112) and 0.056 (commons-a10c-cockpit-2012), a display's bezel 0.055 (dvidsv953583-t2805_7), the
# instruments' cases 0.028 to 0.041, the glareshield 0.042, the grip 0.028 to 0.031 with highlights to 0.2, the bow in its own
# shade 0.047 to 0.053; the grey structure is five to ten times the panels' black. The keys' own grey, the quilted wall, the
# faded plum and rose, the throttles' worn plate and the clear bars of the fire handles over their dark core are off
# commons-a10c-cockpit-2012, the grey structure's tint FS 36231's. One box's black differs a little from the next's, as there.
# The lusterless paints are as rough as the F/A-18C's (0.88): the game drops the reflection of a paint past 0.85 and shows it
# whole under 0.6 (model.ts LUSTERLESS). Under an open sky that reflection outshines a black's own colour, and in the sun a
# broad sheen turns it cream, so the grip and the leather stand between the two and take a third or less of it. The canopy's
# rails take nearly all: darker or rougher ones looked no better in the sun, and drove the eye's gain to its limit of 64 (model.ts)
# where these leave it at 54. The other sheens are guessed.
# The cushion and the harness are darker than their share in commons-a10c-cockpit-2012, by eye from the seat in the game:
# its eye opens to a cockpit mostly in shade where that camera was set for the field outside, and at their share they stood
# out as pale as vinyl.
#
# Wear, by eye. The blacks are clean and even over their faces (dvids2968112, commons-a10c-cockpit-2012): what shows on them
# is a thin pale line along their corners, broken by chips to bright metal, brown dirt round the screws and a little dust.
# The canopy's frames and sills chip to a cream primer along their edges alone (-t2807_5), the consoles' brown plate and the
# floor lose more. The console fasteners' heads are flickr-rocbolt-51492448664's, 100 to 147 in sRGB from one to the next.
# Paint lies smooth and even on metal in every photo: a grain or soft blotches on it read as moulded plastic, so both are kept
# faint there, and nothing finer than a sheet's texel is drawn, where it would break into blocks.
# Guessed: how strongly paint fades, stains and is rubbed; how deep the grain, the folds and the scratches lie; and the
# coarse weave, as fine as the sheet holds, where the real one is finer.
import numpy as np

from cockpit import chart
from cockpit import kit
from cockpit.forms import LAID

ORIGIN = np.array([432.3, 0.0, 100.0]) * kit.I      # build.py's

SEEN = {
	"frame": (76, 78, 80), "wall": (68, 71, 73), "floor": (36, 37, 36), "plate": (80, 82, 84), "rail": (29, 29, 30), "seal": (26, 26, 27), "shield": (18, 18, 18), "panel": (21, 22, 23), "case": (18, 19, 20),
	"black": (17, 18, 19), "dark": (16, 17, 18), "bezel": (21, 22, 23), "key": (18, 19, 20), "key_grey": (108, 114, 117), "key_pale": (118, 122, 119), "ivory": (182, 179, 169), "panel_grey": (46, 48, 50), "knob": (88, 92, 96), "dial": (14, 15, 16), "grip": (13, 13, 14), "boot": (104, 104, 103),
	"metal": (194, 192, 186), "steel": (120, 122, 125), "steel_dark": (54, 55, 57), "screw": (74, 76, 78), "bronze": (112, 88, 60), "tan": (150, 128, 98),
	"yellow": (222, 160, 28), "red": (176, 34, 30), "white": (208, 208, 203), "orange": (204, 104, 30), "green": (40, 110, 62), "bottle": (34, 116, 62), "card": (206, 204, 196), "screen": (10, 11, 13), "lens": (30, 32, 32), "clear": (150, 156, 160),
	"cushion": (28, 32, 26), "cushion_dark": (26, 29, 25), "pack": (42, 44, 42), "pad": (74, 77, 80), "webbing": (174, 177, 176),
	"plum": (48, 35, 38), "russet": (46, 34, 29), "frosted": (30, 31, 34), "rose": (168, 78, 74), "worn": (46, 43, 40), "quilt": (54, 57, 60), "deck": (43, 45, 45), "olive": (92, 94, 62), "seat": (96, 101, 104), "fleece": (20, 20, 20), "green_webbing": (46, 56, 55), "leather": (20, 20, 21), "stud": (84, 78, 73), "rubber": (50, 47, 45), "buckle": (124, 126, 126), "nut": (92, 84, 76),
}
COLOURS = {k: tuple(float(v) for v in np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4)) for k, c in SEEN.items()}
COLOURS["glass"] = (0.88, 0.94, 0.86, 0.10)
# roughness, metalness
SURFACES = {k: (0.88, 0.0) for k in SEEN} | {"knob": (0.62, 0), "key_grey": (0.62, 0), "key_pale": (0.5, 0), "ivory": (0.55, 0), "steel_dark": (0.5, 0.6), "dial": (0.5, 0), "metal": (0.24, 1.0), "steel": (0.36, 1.0), "screw": (0.42, 0.85), "bronze": (0.4, 0.8), "screen": (0.16, 0), "lens": (0.25, 0), "key": (0.6, 0), "grip": (0.76, 0), "stud": (0.46, 0.65), "rubber": (0.9, 0), "buckle": (0.4, 0.85), "nut": (0.42, 0.7), "clear": (0.12, 0),
	"cushion": (1, 0), "cushion_dark": (1, 0), "pack": (1, 0), "pad": (0.95, 0), "webbing": (1, 0), "shield": (0.95, 0), "boot": (0.75, 0), "seal": (0.7, 0), "red": (0.45, 0), "rail": (0.62, 0), "bottle": (0.4, 0), "glass": (0.05, 0),
	"russet": (0.5, 0.3), "frosted": (0.2, 0), "rose": (0.6, 0), "quilt": (0.95, 0), "olive": (0.7, 0), "seat": (0.8, 0), "fleece": (1, 0), "green_webbing": (0.95, 0), "leather": (0.8, 0)}
WOVEN = {"quilt": (1.3, 0.12), "fleece": (3.2, 0.3), "cushion": (2.3, 0.34), "cushion_dark": (2.3, 0.2), "pack": (3.0, 0.25), "webbing": (3.0, 0.3), "pad": (1.2, 0.12), "shield": (0.9, 0.12)}      # pitch of the weave, mm, no finer than the sheet can hold, and how dark its hollows are
WORN = {"deck": 1.0, "worn": 0.8, "plum": 0.3, "russet": 0.8, "seat": 0.5, "panel": 0.3, "panel_grey": 0.45, "frame": 0.45, "wall": 0.35, "floor": 1.0, "plate": 0.5, "rail": 1.0, "black": 0.35, "case": 0.3, "bezel": 0.25, "yellow": 0.45, "red": 0.35, "knob": 0.4, "ivory": 0.4, "key_grey": 0.3, "grip": 0.35, "shield": 0.3}
# how deep paint is chipped back from a corner at most, mm, and what shows: the primer with metal inside it, or metal alone
CHIPPED = {"rail": (1.6, "primer"), "frame": (1.8, "primer"), "deck": (1.8, "primer"), "wall": (1.5, "primer"), "plate": (1.3, "primer"), "olive": (1.5, "primer"), "panel_grey": (1.4, "primer"), "floor": (2.5, "bare"), "worn": (2.0, "bare"),
	"seat": (1.8, "bare"), "yellow": (1.8, "bare"), "panel": (0.8, "bare"), "case": (0.8, "bare"), "black": (0.8, "bare"), "bezel": (0.8, "bare"), "grip": (0.7, "bare"), "red": (0.9, "bare"), "bottle": (1.5, "bare"), "russet": (1.5, "bare"), "plum": (0.8, "bare")}
BENEATH = {"primer": ((138, 135, 108), 0.86, 0.0), "bare": ((160, 157, 148), 0.38, 0.9)}      # sRGB, roughness, metalness
SCRATCHED = {"panel": 0.5, "case": 0.4, "black": 0.35, "bezel": 0.3, "rail": 0.4, "frame": 0.5, "deck": 0.9, "floor": 0.9, "worn": 0.9, "plate": 0.6, "seat": 0.6, "wall": 0.3, "yellow": 0.5, "panel_grey": 0.5, "plum": 0.4, "russet": 0.8, "bottle": 0.5, "olive": 0.5, "metal": 0.5, "steel": 0.5, "buckle": 0.8}
FLAKED = {"rail": 0.77, "deck": 0.78, "floor": 0.80, "worn": 0.74, "russet": 0.76, "olive": 0.74}      # where paint has come away in patches up to 20 mm across (dvidsv393813-t132), the slow noise it is gone past.
# A patch eats in from an edge, never out of the middle of a face: the canopy frames and the windscreen bow are black all over in dvids2968112, worn only along their own edges
DIRT, SPECK, RUBBED = (76, 65, 53), (150, 143, 128), (104, 102, 98)      # sRGB
CLEAN = {"dial": 0.2, "card": 0.4, "white": 0.5, "ivory": 0.6, "lens": 0.0, "screen": 0.0, "glass": 0.0, "clear": 0.3, "frosted": 0.4, "fleece": 0.3, "leather": 0.6, "grip": 0.3, "key": 0.5, "rubber": 0.6}      # what keeps cleaner than the rest, and how far
# How far paint fades and stains in patches. The blacks are even in every photo: what shows on them is chips, dust and brown dirt at the screws
MOTTLED = {"worn": 0.35, "russet": 0.4, "deck": 0.2, "floor": 0.12, "quilt": 0.2, "olive": 0.5, "rubber": 0.25} | {k: 0.09 for k in ("frame", "wall", "plate", "panel_grey", "seat")} | {k: 0.12 for k in ("cushion", "cushion_dark", "green_webbing", "webbing", "pack", "pad", "yellow", "red", "bottle", "ivory", "boot")} | {k: 0.18 for k in ("shield", "leather", "knob", "key_pale")} | {k: 0.07 for k in ("panel", "case", "black", "bezel", "rail", "plum")} | {k: 0.08 for k in ("grip", "key", "key_grey")}
EVEN = ("panel", "case", "black", "bezel", "rail", "plate", "wall", "frame", "seat", "panel_grey", "plum", "yellow", "red")      # painted metal
SPECKED = ("panel", "worn", "deck", "floor", "frame")      # what stands open to boots and grit: the consoles and the floor
BOXED = ("panel", "case", "black", "bezel", "plum")      # paints of the boxes bolted in, each from its own maker: a little lighter or browner than the next
TARNISHED = {"stud": 0.5, "screw": 0.45, "steel": 0.4, "steel_dark": 0.35, "metal": 0.3, "bronze": 0.4, "buckle": 0.35, "nut": 0.55}
SMOOTH = ("grip", "key", "key_grey", "key_pale", "knob", "ivory", "leather", "seal", "boot", "red", "rose")      # moulded or handled: its sheen is uneven with the hands' grease
CREASED = {"quilt": (26.0, 0.9), "cushion": (38.0, 0.7), "cushion_dark": (38.0, 0.7), "pack": (24.0, 0.7), "pad": (30.0, 0.5), "leather": (16.0, 0.4), "boot": (18.0, 0.4), "shield": (45.0, 0.25)}      # how far apart cloth's creases lie, and how deep, mm
GRAINED = {"panel": 0.02, "case": 0.02, "black": 0.02, "bezel": 0.02, "shield": 0.03, "rail": 0.015, "frame": 0.02, "deck": 0.04, "wall": 0.02, "plate": 0.015, "worn": 0.04, "seat": 0.02, "panel_grey": 0.02, "plum": 0.02, "yellow": 0.015, "russet": 0.03, "grip": 0.012, "key": 0.01, "floor": 0.03, "leather": 0.09, "rubber": 0.10, "seal": 0.05, "boot": 0.08}      # the paint's or the moulding's own grain, mm


def linear(c):
	c = np.array(c, float) / 255
	return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def tone(word):
	# How much lighter and warmer one box's black is than the next's, by its name
	k = 7
	for c in word:
		k = (k * 131 + ord(c)) % 1000003
	light, warm = (k % 97) / 96 - 0.5, (k // 97 % 89) / 88 - 0.5
	return (1 + 0.22 * light) * np.array([1 + 0.07 * warm, 1.0, 1 - 0.07 * warm])


RIB = 2.6      # mm from one rib of the harness's webbing to the next: a guess, as fine as the sheet holds


def along(p, middle, way, side, half, sewn):
	# Where places lie on a strap (forms.py's LAID): along it from its first end and across it from its middle, mm
	middle = (middle - ORIGIN) * [-1, -1, 1]      # the build's axes to Blender's
	way, side = way * [-1, -1, 1], side * [-1, -1, 1]
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(middle, axis=0), axis=1))])
	k = np.concatenate([np.argmin(((q[:, None] - middle) ** 2).sum(-1), axis=1) for q in np.array_split(p, max(1, len(p) // 20000))])
	d = p - middle[k]
	return run[k] + (d * way[k]).sum(1), (d * side[k]).sum(1), half, sewn, run[-1]


WAYS = [np.linalg.qr(np.random.default_rng(k + 5).normal(size=(3, 3)))[0] for k in range(3)]      # the ways scratches run


class Paint:
	# Called with places (metres, Blender's axes), each one's finish, its face's normal, how far it lies from a corner that stands out
	# (mm), how open it is to what lies within 12 mm (1 on an open face), and its own texel's size (mm). Gives colour, sheen and height (mm)
	def __init__(self):
		self.names = None

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing, edge, nook):
		p, n = where * 1000, facing.astype(float)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
		colours, surfaces = np.array([COLOURS[k][:3] for k in names]), np.array([SURFACES[k] for k in names])
		colour, surface = colours[finish].copy(), surfaces[finish].copy()
		held = lambda pitch: np.clip((pitch / texel - 1.6) / 1.6, 0, 1)      # noise finer than the sheet can hold would break into its texels: it fades out as it nears their size
		fine, cloud, grain = 0.5 + held(2.3) * (chart.noise(p, 2.3, 2) - 0.5), chart.noise(p + 71, 46, 3), 0.5 + held(0.9) * (chart.noise(p + 19, 0.9, 1) - 0.5)
		named = {k: i for i, k in enumerate(names)}
		take = lambda table: np.array([table.get(k, 0.0) for k in names])[finish]
		# grain and mottle
		even = np.where(np.isin(finish, [named.get(k, -1) for k in EVEN]), 0.4, 1.0)      # hard paint lies smooth; a moulded face and cloth do not
		colour *= (1 + even * (0.08 * (fine - 0.5) + 0.06 * (cloud - 0.5) + 0.08 * (grain - 0.5)))[:, None]
		boxed = np.isin(finish, [named.get(k, -1) for k in BOXED])
		if boxed.any():
			own = np.array([tone(k.split(".")[0]) for k in islands])
			colour[boxed] *= own[island[boxed]]
		woven = np.zeros(len(p))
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
			fine_ = np.clip((pitch / texel[own] - 2) / 2, 0, 1)      # too fine for the sheet, it is left out
			colour[own] *= (1 + fine_ * (1.5 * deep * np.sqrt(pad) - deep))[:, None]
			woven[own] = fine_ * 0.16 * pitch * np.sqrt(pad)
		# webbing, laid along itself: ribs side by side, each a half pick on from the next, bound edges, and the thread it is sewn with
		for i in np.unique(island[finish == named.get("green_webbing", -1)]):
			if (run := next((v for k, v in LAID.items() if islands[i] == k or islands[i].startswith(k + ".")), None)) is None:
				continue
			own = np.nonzero((island == i) & (finish == named["green_webbing"]))[0]
			a, b, half, sewn, whole = along(p[own], *run)
			fine_ = np.clip((RIB / texel[own] - 2) / 2, 0, 1)
			k = np.floor(b / RIB)
			rib = np.sqrt(np.abs(np.sin(np.pi * b / RIB))) * (0.55 + 0.45 * np.abs(np.sin(np.pi * (a / (RIB * 1.25) + 0.5 * k))))
			bound = np.clip((np.abs(b) - (half - 3.2)) / 0.6, 0, 1)
			rib = rib + (0.85 - rib) * bound
			groove = np.exp(-(((np.abs(b) - (half - 3.4)) / 0.6) ** 2))
			colour[own] *= ((1 + fine_ * 0.62 * (rib - 0.68)) * (1 - 0.35 * groove))[:, None]
			woven[own] = fine_ * 0.4 * rib - 0.25 * groove
			for near, far in sewn:
				near, far = (v if v >= 0 else whole + v for v in (near, far))
				u, w, long, wide = a - (near + far) / 2, b, (far - near) / 2, half - 6.5
				box = np.abs(np.maximum(np.abs(u) - long, np.abs(w) - wide))
				cross = np.where((np.abs(u) < long) & (np.abs(w) < wide), np.minimum(np.abs(u * wide - w * long), np.abs(u * wide + w * long)) / np.hypot(long, wide), 9.0) if long > 12 else 9.0
				near_ = np.minimum(box, cross)
				thread = np.clip((0.75 - near_) / np.maximum(texel[own], 0.3) + 0.5, 0, 1) * np.clip(1.6 * np.abs(np.sin(np.pi * (u + 0.6 * w) / 4.2)) - 0.1, 0, 1)
				sunk = np.exp(-((near_ / 1.6) ** 2))
				colour[own] *= (1 - 0.30 * sunk)[:, None]
				colour[own] += (linear((92, 97, 87)) - colour[own]) * (0.75 * thread)[:, None]
				woven[own] += 0.35 * thread - 0.3 * sunk
		# dust where it can lie, wear where boots and hands go
		up = np.clip(n[:, 2], 0, 1) ** 2
		cloth = np.isin(finish, [named.get(k, -1) for k in (*WOVEN, "green_webbing")])
		screen = np.isin(finish, [named.get(k, -1) for k in ("screen", "lens")])
		dust = up * (0.005 + 0.028 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(screen, 0.15, np.where(colours[finish].mean(1) < 0.02, 0.35, np.where(cloth, 0.6, 1.0)))
		colour += (np.array([0.107, 0.100, 0.084]) - colour) * dust[:, None]
		scuff = take(WORN) * np.clip((chart.noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
		shine = np.where(colour.mean(1) > 0.12, 0.8, 1.8)
		colour *= 1 + ((shine - 1) * scuff * 0.2)[:, None]
		surface[:, 0] += 0.10 * (fine - 0.5) + 0.25 * dust - 0.18 * scuff
		rough = held(1.7) * (chart.noise(p + 47, 1.7, 2) - 0.5)
		height = take(GRAINED) * np.clip(2.2 - texel, 0, 1) * rough * 3.2
		colour *= (1 + 0.09 * even * rough * (take(GRAINED) > 0))[:, None]
		height += woven
		# the folds cloth takes: long soft ridges, most of them running one way
		apart, deep = take({k: v[0] for k, v in CREASED.items()}), take({k: v[1] for k, v in CREASED.items()})
		if (own := apart > 0).any():
			fold = chart.noise(p[own] @ WAYS[0].T / apart[own][:, None] / np.array([3.2, 0.6, 0.6]) + 601, 1.0, 2) - 0.5
			height[own] += 2.4 * deep[own] * fold
			colour[own] *= (1 + 0.15 * fold)[:, None]      # a fold shows by its shading, not its dye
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
		where_ = np.clip((chart.noise(p + 503, 55, 2) - 0.50) * 4.5, 0, 1) * amount
		cut = np.zeros(len(p), np.float32)
		for k, way in enumerate(WAYS):
			long = p @ way.T / np.array([38.0 + 9 * k, 0.8, 0.8])
			lies = np.clip((0.5 - (n @ way[0]) ** 2) * 2.5, 0, 1)      # a scratch runs along its face: one that would run into it shows as a dot
			cut = np.maximum(cut, lies * np.clip((chart.noise(long + 37 * k, 1.0, 1) - 0.88) * 18, 0, 1))
		cut *= where_ * held(1.6)
		dark = colour.mean(1) < 0.12
		colour += (linear((128, 126, 120)) - colour) * (cut * np.where(dark, 0.42, 0.28))[:, None]
		height -= 0.05 * cut
		# dirt in the corners and round what stands on a face, pale specks on what faces up
		clean = np.array([CLEAN.get(k, 1.0) for k in names])[finish]
		dirt = np.clip((0.86 - nook) * 1.9, 0, 1) * np.clip(0.35 + 1.3 * (cloud - 0.2), 0.2, 1) * clean
		# on a grey it darkens; on a black it only browns
		grime = np.where(dark[:, None], colour * np.array([1.45, 1.18, 0.92]), linear(DIRT) * (0.55 + 0.5 * fine)[:, None])
		colour += (grime - colour) * (0.55 * dirt)[:, None]
		level = np.clip(up * 1.6 - 0.6, 0, 1) * np.isin(finish, [named.get(k, -1) for k in SPECKED])      # and only where it is all but level
		speck = held(1.5) * np.clip((chart.noise(p + 907, 1.5, 1) - 0.90) * 14, 0, 1) * np.clip(chart.noise(p + 947, 60, 2) * 2.4 - 0.9, 0, 1) * level * clean * np.where(cloth, 0.2, 1.0)
		colour += (linear(SPECK) - colour) * (0.13 * speck)[:, None]
		surface[:, 0] += 0.25 * dirt + 0.1 * speck
		# hands' grease
		smooth = np.isin(finish, [named.get(k, -1) for k in SMOOTH])
		smear = chart.noise(p + 701, 15, 3)
		surface[smooth, 0] += 0.35 * (smear[smooth] - 0.45)
		# what is lusterless stays so: under 0.85 the game brings a sky's reflection back (model.ts), which clouds a black
		dull = surfaces[finish, 0] >= 0.8
		surface[dull, 0] = np.maximum(surface[dull, 0], surfaces[finish[dull], 0] - 0.03)
		# and between 0.6 and 0.85 it takes a share of that reflection by its roughness: an uneven one there comes out in swirls
		part = (surfaces[finish, 0] > 0.6) & (surfaces[finish, 0] < 0.8) & (surfaces[finish, 1] == 0)
		surface[part, 0] = np.clip(surface[part, 0], surfaces[finish[part], 0] - 0.02, surfaces[finish[part], 0] + 0.03)
		# paint chipped off the corners, deeper where a slow noise says it is handled, and in loose spots beside them
		back = take({k: v[0] for k, v in CHIPPED.items()})
		patch, ragged = np.clip((chart.noise(p + 307, 60, 2) - 0.54) * 4.0, 0.0, 1.25), np.clip((chart.noise(p + 211, 5.0, 3) - 0.40) * 3.6, 0, 1.4)
		# the paint thins to a pale line along every corner a hand or sleeve passes, before it goes
		line = np.clip(1.3 - edge / 0.45, 0, 1) * (back > 0) * dark * np.clip(chart.noise(p + 331, 40, 2) * 2.4 - 0.6, 0.1, 1) * np.clip(chart.noise(p + 353, 3.0, 2) * 2.0 - 0.3, 0.2, 1)
		colour += (linear(RUBBED) - colour) * (0.14 * line)[:, None]
		depth = back * patch * ragged
		chip = np.clip((depth - edge) / texel + 0.5, 0, 1) * np.clip(depth / texel, 0, 1)
		loose = np.clip((chart.noise(p + 401, 4.2, 2) - 0.87) * 14, 0, 1) * np.clip(patch * 1.4 - 0.4, 0, 1) * np.clip(1.3 - edge / np.maximum(back * 2, 1e-3), 0, 1) * (back > 0)
		chip = np.maximum(chip, loose)
		gone = take(FLAKED)
		if (own := gone > 0).any():
			near = np.clip(1.5 - edge[own] / np.maximum(back[own] * 4, 1e-3), 0, 1)
			chip[own] = np.maximum(chip[own], np.clip((chart.noise(p[own] + 1201, 30, 4) - gone[own]) * 40, 0, 1) * (near > 0.5))
		for name, (shade, rough, metal) in BENEATH.items():
			own = np.array([CHIPPED.get(k, (0, ""))[1] == name for k in names])[finish]
			tint = linear(shade)[None] * (0.78 + 0.44 * fine)[:, None]
			kind = np.array([[rough, metal]]).repeat(len(p), 0)
			if name == "primer":      # metal shows inside the primer, nearest the corner
				core = np.clip((0.42 * depth - edge) / texel + 0.5, 0, 1) * np.clip(depth / texel - 1, 0, 1)
				tint = tint + (linear(BENEATH["bare"][0])[None] - tint) * core[:, None]
				kind = kind + (np.array([BENEATH["bare"][1:]]) - kind) * core[:, None]
			w = (chip * own)[:, None]
			colour += (tint - colour) * w * (0.9 if name == "primer" else 0.8)
			surface += (kind - surface) * w * 0.85
		height -= 0.07 * chip
		surface[:, 0] = np.clip(surface[:, 0], 0.05, 1)
		return np.clip(colour, 0, 1).astype(np.float32), np.clip(surface, 0, 1).astype(np.float32), height.astype(np.float32)
