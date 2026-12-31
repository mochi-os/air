# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's finishes and how its sheets are painted: each finish's own colour and sheen, its grain, the cloth's weave,
# folds and stitching, dust on what faces up, dirt in the corners, and paint worn off what a boot, a sleeve or a hand
# reaches (after the A-10C's, ../../a10/cockpit/lining.py). Its shade goes into the surface map alone.
# Colours in sRGB: the grey structure is FS 36231's own, and the rest are read off flickr4133245772 and flickr4542377490
# as shares of it, in linear light, to about a fifth (the ivory of the up-front thumbwheels as 2.45 times the keys beside them, 2.7 there and 2.2 in flickr6949384472).
# Laid darker than read, by eye from the seat in the game, whose eye opens to a cockpit mostly in shade, so that what the sun strikes comes
# out paler than in a photo: the cushion (0.57 of the seat side's grey beside it in flickr4542377490), the straps (2.1 of the grey in
# flickr4133245772's sun), the stick, the throttle and the canopy's sill.
# The lusterless paints are as rough as the F/A-18C's (0.88): the game drops the reflection of a paint past 0.85 (model.ts
# LUSTERLESS), which under it lights a black more than its own colour does. The canopy's sill is kept rough too: at 0.72 the sun
# spread over it as a beige as light as the seat, where the photos have it black. The throttle and the stick are a gloss black in both, worn to
# metal at the stick's neck; they are laid rough as well, since a gloss in the game's sun turns whole faces of them white. The other sheens are guessed.
#
# Wear, by eye off flickr4133245772, flickr4542377490 and flickr51284201813: the sill's black chipped along its edges to pale
# metal and in patches to a yellow-green primer; the grey plates' and the seat's edges rubbed to bright metal; the canopy
# handle's yellow rubbed to pale metal along its edges; brown dirt round the fasteners; the black panels clean but for their corners.
# Guessed: how deep the grain, the folds and the scratches lie.
import numpy as np

from cockpit import chart

SEEN = {
	"frame": (120, 124, 126), "wall": (112, 116, 118), "floor": (62, 63, 62), "plate": (158, 161, 163), "rail": (31, 29, 28), "seal": (26, 26, 27), "shield": (31, 32, 33), "panel": (47, 48, 50), "case": (52, 54, 56),
	"black": (38, 39, 41), "dark": (16, 17, 18), "bezel": (58, 63, 65), "key": (30, 31, 33), "key_grey": (112, 118, 121), "key_pale": (118, 122, 119), "ivory": (182, 179, 169), "panel_grey": (82, 85, 87), "knob": (104, 109, 113), "dial": (14, 15, 16), "grip": (24, 24, 25), "boot": (104, 104, 103),
	"metal": (176, 177, 178), "steel": (120, 122, 125), "steel_dark": (66, 67, 68), "screw": (74, 76, 78), "bronze": (112, 88, 60), "tan": (150, 128, 98),
	"yellow": (208, 142, 22), "red": (176, 34, 30), "white": (208, 208, 203), "orange": (204, 104, 30), "green": (40, 110, 62), "bottle": (34, 116, 62), "card": (206, 204, 196), "screen": (10, 11, 13), "lens": (30, 32, 32), "clear": (150, 156, 160),
	"cushion": (68, 72, 58), "cushion_dark": (50, 53, 44), "pack": (42, 44, 42), "pad": (74, 77, 80), "webbing": (124, 130, 126), "buckle": (112, 114, 115),
}
COLOURS = {k: tuple(float(v) for v in np.where(np.array(c) / 255 <= 0.04045, np.array(c) / 255 / 12.92, ((np.array(c) / 255 + 0.055) / 1.055) ** 2.4)) for k, c in SEEN.items()}
COLOURS["glass"] = (0.88, 0.94, 0.86, 0.10)
# roughness, metalness
SURFACES = {k: (0.88, 0.0) for k in SEEN} | {"knob": (0.72, 0), "key_grey": (0.72, 0), "key_pale": (0.5, 0), "ivory": (0.55, 0), "steel_dark": (0.5, 0.6), "dial": (0.5, 0), "metal": (0.32, 1.0), "steel": (0.45, 1.0), "screw": (0.5, 0.7), "bronze": (0.45, 0.6), "screen": (0.16, 0), "lens": (0.25, 0), "key": (0.6, 0), "grip": (0.84, 0), "buckle": (0.5, 0.6), "clear": (0.12, 0),
	"cushion": (1, 0), "cushion_dark": (1, 0), "pack": (1, 0), "pad": (0.95, 0), "webbing": (1, 0), "shield": (0.95, 0), "boot": (0.75, 0), "seal": (0.7, 0), "red": (0.45, 0), "yellow": (0.7, 0), "bottle": (0.4, 0), "glass": (0.05, 0)}
WOVEN = {"cushion": (1.7, 0.26), "cushion_dark": (1.7, 0.18), "pack": (1.8, 0.22), "pad": (1.2, 0.12), "shield": (0.9, 0.12)}      # pitch of the weave, mm, no finer than the sheet can hold, and how dark its hollows are
WORN = {"panel": 0.3, "panel_grey": 0.45, "frame": 0.45, "wall": 0.35, "floor": 1.0, "plate": 0.5, "rail": 1.0, "black": 0.35, "case": 0.3, "bezel": 0.25, "yellow": 0.45, "red": 0.35, "knob": 0.4, "ivory": 0.4, "key_grey": 0.3, "grip": 0.35, "shield": 0.3}
# How deep paint is chipped back from a corner at most, mm, and what shows: the primer with metal inside it, or metal alone
CHIPPED = {"rail": (2.4, "primer"), "frame": (2.4, "bare"), "wall": (1.8, "bare"), "plate": (1.9, "bare"), "panel_grey": (1.2, "bare"), "floor": (2.5, "bare"), "shield": (1.5, "bare"),
	"yellow": (1.7, "bare"), "panel": (1.0, "bare"), "case": (1.0, "bare"), "black": (1.0, "bare"), "bezel": (1.1, "bare"), "grip": (1.3, "bare"), "red": (0.8, "bare"), "bottle": (1.2, "bare"), "knob": (0.5, "bare")}
BENEATH = {"primer": ((148, 148, 92), 0.86, 0.0), "bare": ((158, 157, 152), 0.5, 0.75), "brown": ((78, 62, 44), 0.7, 0.2)}      # sRGB, roughness, metalness
SCRATCHED = {"panel": 0.5, "case": 0.4, "black": 0.35, "bezel": 0.3, "rail": 0.5, "frame": 0.5, "floor": 0.9, "plate": 0.6, "wall": 0.5, "yellow": 0.5, "panel_grey": 0.5, "shield": 0.3, "bottle": 0.5, "metal": 0.5, "steel": 0.5, "buckle": 0.8}
FLAKED = {"grip": 0.79, "rail": 0.755, "floor": 0.78, "wall": 0.80}      # where paint has come away in patches up to 20 mm across, the slow noise it is gone past. A patch eats in from an edge, never out of the middle of a face
DIRT, SPECK = (76, 65, 53), (150, 143, 128)      # sRGB
CLEAN = {"dial": 0.2, "card": 0.4, "white": 0.5, "ivory": 0.6, "lens": 0.0, "screen": 0.0, "glass": 0.0, "clear": 0.3, "grip": 0.3, "key": 0.5}      # what keeps cleaner than the rest, and how far
# How far paint fades and stains in patches
MOTTLED = {k: 0.32 for k in ("frame", "wall", "plate", "panel_grey", "cushion", "cushion_dark", "pack", "pad", "yellow", "red", "bottle", "ivory", "boot")} | {"floor": 0.35, "webbing": 0.2} | {k: 0.18 for k in ("panel", "case", "black", "bezel", "rail", "shield", "knob", "key_pale")} | {k: 0.08 for k in ("grip", "key", "key_grey")}
SPECKED = ("panel", "floor", "frame")      # what stands open to boots and grit: the consoles and the floor
BOXED = ("panel", "case", "black", "bezel")      # paints of the boxes bolted in, each from its own maker: a little lighter or browner than the next
TARNISHED = {"screw": 0.45, "steel": 0.4, "steel_dark": 0.35, "metal": 0.3, "bronze": 0.4, "buckle": 0.35}
SMOOTH = ("grip", "key", "key_grey", "key_pale", "knob", "ivory", "seal", "boot", "red")      # moulded or handled: its sheen is uneven with the hands' grease
CREASED = {"cushion": (34.0, 0.8), "cushion_dark": (34.0, 0.5), "pack": (24.0, 0.7), "pad": (30.0, 0.5), "boot": (18.0, 0.4)}      # how far apart cloth's creases lie, and how deep, mm
GRAINED = {"panel": 0.08, "case": 0.09, "black": 0.08, "bezel": 0.07, "shield": 0.12, "rail": 0.09, "frame": 0.07, "wall": 0.07, "plate": 0.06, "panel_grey": 0.07, "yellow": 0.05, "grip": 0.03, "key": 0.02, "floor": 0.12, "seal": 0.05, "boot": 0.08}      # the paint's or the moulding's own grain, mm
RIB, THREAD = 2.4, (104, 110, 106)      # mm from one rib of the harness's webbing to the next, a guess as fine as the sheet holds, and the stitching's colour
WAYS = [np.linalg.qr(np.random.default_rng(k + 5).normal(size=(3, 3)))[0] for k in range(3)]      # the ways scratches run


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


def along(p, middle, way, side, half, sewn):
	# Where places lie on a strap (forms.py's LAID, given in Blender's axes): along it from its first end and across it from its middle, mm
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(middle, axis=0), axis=1))])
	k = np.concatenate([np.argmin(((q[:, None] - middle) ** 2).sum(-1), axis=1) for q in np.array_split(p, max(1, len(p) // 20000))])
	d = p - middle[k]
	return run[k] + (d * way[k]).sum(1), (d * side[k]).sum(1), half, sewn, run[-1]


class Paint:
	# Called with places (metres, Blender's axes), each one's finish, its face's normal, how far it lies from a corner that stands out
	# (mm), how open it is to what lies within 12 mm (1 on an open face), and its own texel's size (mm). Gives colour, sheen and height
	# (mm). straps: forms.py's LAID in the same axes, millimetres
	def __init__(self, straps):
		self.straps = straps

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing, edge, nook):
		p, n = where * 1000, facing.astype(float)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
		colours, surfaces = np.array([COLOURS[k][:3] for k in names]), np.array([SURFACES[k] for k in names])
		colour, surface = colours[finish].copy(), surfaces[finish].copy()
		fine, cloud, grain = chart.noise(p, 2.3, 2), chart.noise(p + 71, 46, 3), chart.noise(p + 19, 0.9, 1)
		named = {k: i for i, k in enumerate(names)}
		take = lambda table: np.array([table.get(k, 0.0) for k in names])[finish]
		among = lambda chosen: np.isin(finish, [named.get(k, -1) for k in chosen])
		# grain and mottle, the grain only as far as the texels hold it
		held = np.clip(2.0 - texel, 0.25, 1)
		colour *= (1 + held * (0.08 * (fine - 0.5) + 0.08 * (grain - 0.5)) + 0.06 * (cloud - 0.5))[:, None]
		boxed = among(BOXED)
		if boxed.any():
			own = np.array([tone(".".join(k.split(".")[:2])) for k in islands])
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
		# webbing, laid along itself: fine ribs across it, bound edges, a line of stitching down its middle and boxes where it is sewn to
		# itself (flickr4133245772)
		for i in np.unique(island[finish == named.get("webbing", -1)]):
			if (run := next((v for k, v in self.straps.items() if islands[i] == k or islands[i].startswith(k + ".")), None)) is None:
				continue
			own = np.nonzero((island == i) & (finish == named["webbing"]))[0]
			a, b, half, sewn, whole = along(p[own], *run)
			fine_ = np.clip((RIB / texel[own] - 2) / 2, 0, 1)
			k = np.floor(b / (RIB * 1.6))
			rib = np.sqrt(np.abs(np.sin(np.pi * (a / RIB + 0.5 * k)))) * (0.75 + 0.25 * np.abs(np.sin(np.pi * b / (RIB * 1.6))))
			bound = np.clip((np.abs(b) - (half - 3.0)) / 0.6, 0, 1)
			rib = rib + (0.85 - rib) * bound
			groove = np.exp(-(((np.abs(b) - (half - 3.2)) / 0.6) ** 2)) + 0.6 * np.exp(-((b / 0.9) ** 2))
			colour[own] *= ((1 + fine_ * 0.5 * (rib - 0.7)) * (1 - 0.35 * groove))[:, None]
			woven[own] = fine_ * 0.34 * rib - 0.25 * groove
			middle_ = np.clip((0.7 - np.abs(b)) / np.maximum(texel[own], 0.3) + 0.5, 0, 1) * np.clip(2.2 * np.abs(np.sin(np.pi * a / 5.0)) - 0.6, 0, 1)
			colour[own] += (linear(THREAD) - colour[own]) * (0.7 * middle_)[:, None]
			for near, far in sewn:
				near, far = (v if v >= 0 else whole + v for v in (near, far))
				u, w, long, wide = a - (near + far) / 2, b, (far - near) / 2, half - 6.5
				box = np.abs(np.maximum(np.abs(u) - long, np.abs(w) - wide))
				cross = np.where((np.abs(u) < long) & (np.abs(w) < wide), np.minimum(np.abs(u * wide - w * long), np.abs(u * wide + w * long)) / np.hypot(long, wide), 9.0) if long > 12 else 9.0
				near_ = np.minimum(box, cross)
				thread = np.clip((0.75 - near_) / np.maximum(texel[own], 0.3) + 0.5, 0, 1) * np.clip(1.6 * np.abs(np.sin(np.pi * (u + 0.6 * w) / 4.2)) - 0.1, 0, 1)
				sunk = np.exp(-((near_ / 1.6) ** 2))
				colour[own] *= (1 - 0.30 * sunk)[:, None]
				colour[own] += (linear(THREAD) - colour[own]) * (0.75 * thread)[:, None]
				woven[own] += 0.35 * thread - 0.3 * sunk
		# dust where it can lie, wear where boots and hands go
		up = np.clip(n[:, 2], 0, 1) ** 2
		cloth, screen = among((*WOVEN, "webbing")), among(("screen", "lens"))
		dust = up * (0.005 + 0.028 * np.clip(cloud * 1.7 - 0.45, 0, 1)) * np.where(screen, 0.15, np.where(cloth, 0.6, 1.0))
		colour += (np.array([0.107, 0.100, 0.084]) - colour) * dust[:, None]
		scuff = take(WORN) * np.clip((chart.noise(p + 131, 11, 3) - 0.66) * 6, 0, 1) * np.clip((fine - 0.35) * 2, 0, 1)
		shine = np.where(colour.mean(1) > 0.12, 0.8, 1.8)
		colour *= 1 + ((shine - 1) * scuff * 0.2)[:, None]
		surface[:, 0] += 0.10 * (fine - 0.5) + 0.25 * dust - 0.18 * scuff
		rough = chart.noise(p + 47, 1.7, 2) - 0.5
		height = take(GRAINED) * np.clip(2.2 - texel, 0, 1) * rough * 3.2
		colour *= (1 + 0.09 * held * rough * (take(GRAINED) > 0))[:, None]
		height += woven
		# the folds cloth takes: long soft ridges, most of them running one way
		apart, deep = take({k: v[0] for k, v in CREASED.items()}), take({k: v[1] for k, v in CREASED.items()})
		if (own := apart > 0).any():
			fold = chart.noise(p[own] / apart[own][:, None] / np.array([0.6, 3.0, 0.6]) + 601, 1.0, 2) - 0.5      # athwart, as a sitter leaves them
			height[own] += 2.4 * deep[own] * fold
			colour[own] *= (1 + 0.4 * fold)[:, None]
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
			cut = np.maximum(cut, np.clip((chart.noise(long + 37 * k, 1.0, 1) - 0.88) * 18, 0, 1))
		cut *= where_
		dark = colour.mean(1) < 0.12
		# pale on a dark paint, dark on a light one
		colour += (np.where(dark[:, None], linear((128, 126, 120)), 0.45 * colour) - colour) * (cut * np.where(dark, 0.42, 0.55))[:, None]
		height -= 0.05 * cut
		# the canopy handle's yellow is pitted (flickr4133245772)
		if "yellow" in named:
			own = finish == named["yellow"]
			pit = np.clip((chart.noise(p[own] + 733, 1.6, 1) - 0.84) * 12, 0, 1) * np.clip(chart.noise(p[own] + 739, 24, 2) * 2.6 - 0.8, 0, 1)
			colour[own] += (linear((58, 44, 26)) - colour[own]) * (0.75 * pit)[:, None]
			height[own] -= 0.05 * pit
		# dirt in the corners and round what stands on a face, pale specks on what faces up
		clean = np.array([CLEAN.get(k, 1.0) for k in names])[finish]
		dirt = np.clip((0.86 - nook) * 1.9, 0, 1) * np.clip(0.35 + 1.3 * (cloud - 0.2), 0.2, 1) * clean
		# on a grey it darkens; on a black it only browns
		grime = np.where(dark[:, None], colour * np.array([1.45, 1.18, 0.92]), linear(DIRT) * (0.55 + 0.5 * fine)[:, None])
		colour += (grime - colour) * (0.55 * dirt)[:, None]
		level = np.clip(up * 1.6 - 0.6, 0, 1) * among(SPECKED)      # and only where it is all but level
		speck = np.clip((chart.noise(p + 907, 1.5, 1) - 0.90) * 14, 0, 1) * np.clip(chart.noise(p + 947, 60, 2) * 2.4 - 0.9, 0, 1) * level * clean
		colour += (linear(SPECK) - colour) * (0.13 * speck)[:, None]
		surface[:, 0] += 0.25 * dirt + 0.1 * speck
		# hands' grease
		smooth = among(SMOOTH)
		surface[smooth, 0] += 0.5 * (chart.noise(p[smooth] + 701, 15, 3) - 0.45)
		# what is lusterless stays so: under 0.85 the game brings a sky's reflection back (model.ts), which clouds a black
		dull = surfaces[finish, 0] >= 0.8
		surface[dull, 0] = np.maximum(surface[dull, 0], surfaces[finish[dull], 0] - 0.03)
		# paint chipped off the corners, deeper where a slow noise says it is handled, and in loose spots beside them
		back = take({k: v[0] for k, v in CHIPPED.items()})
		if "grip" in named:      # the hats and buttons on the stick and the throttle are moulded in their black: no metal shows
			back[(finish == named["grip"]) & ~np.array([k.startswith(("stick.", "throttle.")) for k in islands])[island]] = 0
		patch, ragged = np.clip((chart.noise(p + 307, 60, 2) - 0.48) * 4.0, 0.0, 1.25), np.clip((chart.noise(p + 211, 5.0, 3) - 0.40) * 3.6, 0, 1.4)
		# the paint thins to a pale line along every corner a hand or sleeve passes, before it goes
		line = np.clip(1.6 - edge / 0.7, 0, 1) * (back > 0) * np.where(dark, 0.55, 0.22) * np.clip(chart.noise(p + 331, 40, 2) * 1.8 - 0.4, 0, 1)
		colour *= (1 + line)[:, None]
		depth = back * patch * ragged
		chip = np.clip((depth - edge) / texel + 0.5, 0, 1) * np.clip(depth / texel, 0, 1)
		loose = np.clip((chart.noise(p + 401, 4.2, 2) - 0.87) * 14, 0, 1) * np.clip(patch * 1.4 - 0.4, 0, 1) * np.clip(1.3 - edge / np.maximum(back * 2, 1e-3), 0, 1) * (back > 0)
		chip = np.maximum(chip, loose)
		gone = take(FLAKED)
		if (own := gone > 0).any():
			near = np.clip(1.5 - edge[own] / np.maximum(back[own] * 4, 1e-3), 0, 1) * (back[own] > 0)
			chip[own] = np.maximum(chip[own], np.clip((chart.noise(p[own] + 1201, 30, 4) - gone[own]) * 40, 0, 1) * (near > 0.5))
		for name, (shade, rough_, metal) in BENEATH.items():
			own = np.array([CHIPPED.get(k, (0, ""))[1] == name for k in names])[finish]
			tint = linear(shade)[None] * (0.78 + 0.44 * fine)[:, None]
			kind = np.array([[rough_, metal]]).repeat(len(p), 0)
			if name == "primer":      # metal shows inside the primer, nearest the corner
				core = np.clip((0.55 * depth - edge) / texel + 0.5, 0, 1) * np.clip(depth / texel - 1, 0, 1)
				tint = tint + (linear(BENEATH["bare"][0])[None] - tint) * core[:, None]
				kind = kind + (np.array([BENEATH["bare"][1:]]) - kind) * core[:, None]
			w = (chip * own)[:, None]
			colour += (tint - colour) * w * (0.9 if name == "primer" else 0.8)
			surface += (kind - surface) * w * 0.85
		height -= 0.07 * chip
		surface[:, 0] = np.clip(surface[:, 0], 0.05, 1)
		return np.clip(colour, 0, 1).astype(np.float32), np.clip(surface, 0, 1).astype(np.float32), height.astype(np.float32)
