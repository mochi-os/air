# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C's paint. markings.json holds the two greys' bounds and every seam, fastener row, stencil and insignia, as read from
# photos laid flat on the skin (laid.py), by the part of the jet and the way it is looked at (left, right, top, below). Each
# is drawn once on a clear flat layer, and a texel of the model takes the layer its face looks out of, over its finish's own
# colour, then its wear. Inches throughout. numpy and Pillow only: python3 paint.py FOLDER draws the layers as images.
import json, sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chart  # noqa: E402
import pens  # noqa: E402
import pylons  # noqa: E402

INCH = 0.0254
# The paints, linear, from FED-STD-595C's measured colours (jaffer595c in ../bombs/references.json, illuminant C to D65). The
# greys the jet wears are named by model makers' and collectors' lists only; the photos bear their order out
GREYS = {"36320": (0.258, 0.306, 0.345), "36375": (0.326, 0.367, 0.403), "36118": (0.099, 0.114, 0.132)}
SKIN = GREYS["36375"]
TONES = {
	"skin": SKIN, "coat": GREYS["36320"], "canopy": GREYS["36118"],
	"seam": (0.040, 0.042, 0.046), "head": (0.050, 0.052, 0.056), "dark": (0.014, 0.014, 0.015), "ink": (0.050, 0.054, 0.060), "grey": (0.120, 0.132, 0.145), "black": (0.022, 0.022, 0.024),
	"pale": (0.52, 0.54, 0.54), "white": (0.78, 0.79, 0.76), "tape": (0.30, 0.25, 0.19), "yellow": (0.62, 0.40, 0.03), "red": (0.35, 0.035, 0.035), "green": (0.012, 0.085, 0.045), "blue": (0.030, 0.060, 0.190),
	"tan": (0.36, 0.24, 0.12), "chip": (0.24, 0.19, 0.13), "soot": (0.055, 0.050, 0.046), "patch": (0.38, 0.42, 0.45), "bare": (0.42, 0.40, 0.37), "insignia": (0.034, 0.038, 0.050), "shadow": (0.17, 0.19, 0.20), "dirt": (0.15, 0.13, 0.105), "rust": (0.30, 0.17, 0.075), 
}
# Every finish: its linear colour (a fourth number is how solid it is), roughness and metalness: none more than half metallic,
# as the engine gives the jet nothing to mirror and a wholly metallic one draws black (web/src/game/model.ts SHEEN)
FINISHES = {
	"paint": (SKIN, 0.62, 0), "radome": ((0.42, 0.40, 0.35), 0.55, 0), "slipway": ((0.30, 0.27, 0.24), 0.45, 0.35), "glass": ((0.55, 0.56, 0.50, 0.14), 0.05, 0), "windscreen": ((0.50, 0.55, 0.50, 0.20), 0.05, 0),
	"frame": ((0.030, 0.031, 0.033), 0.6, 0), "seal": ((0.030, 0.030, 0.031), 0.8, 0), "black": ((0.022, 0.022, 0.023), 0.62, 0), "dark": ((0.012, 0.012, 0.013), 0.88, 0), "gap": ((0.045, 0.047, 0.050), 0.8, 0),
	"bay": ((0.68, 0.68, 0.63), 0.55, 0), "gear": ((0.72, 0.73, 0.71), 0.42, 0), "duct": ((0.70, 0.70, 0.66), 0.45, 0), "steel": ((0.42, 0.42, 0.42), 0.38, 0.5), "chrome": ((0.62, 0.62, 0.63), 0.18, 0.5), "bare": ((0.40, 0.385, 0.36), 0.42, 0.5),
	"copper": ((0.42, 0.20, 0.10), 0.42, 0.5), "brown": ((0.10, 0.065, 0.040), 0.7, 0), "olive": ((0.13, 0.13, 0.075), 0.6, 0), "hose": ((0.50, 0.50, 0.47), 0.6, 0), "tyre": ((0.018, 0.018, 0.019), 0.88, 0), "wheel": ((0.70, 0.71, 0.70), 0.45, 0), "brake": ((0.10, 0.10, 0.10), 0.6, 0.4),
	"gun": ((0.12, 0.12, 0.125), 0.45, 0.5), "burnt": ((0.17, 0.155, 0.14), 0.5, 0.5), "fan": ((0.10, 0.10, 0.11), 0.4, 0.5), "spinner": ((0.42, 0.44, 0.45), 0.5, 0),
	"red": ((0.35, 0.035, 0.035), 0.6, 0), "white": ((0.75, 0.75, 0.72), 0.5, 0), "lamp": ((0.62, 0.62, 0.60), 0.18, 0.5), "lights": ((0.50, 0.48, 0.33), 0.4, 0),
	"lens": ((0.020, 0.022, 0.030), 0.06, 0), "tail": ((0.80, 0.80, 0.76), 0.1, 0), "flash": ((0.80, 0.80, 0.76), 0.1, 0), "starboard": ((0.01, 0.26, 0.09), 0.12, 0), "port": ((0.46, 0.02, 0.015), 0.12, 0), "amber": ((0.62, 0.42, 0.10), 0.12, 0),
}
# Each region's layers: stations (buttlines from ahead) from, to, across from, to, and inches a pixel
FIELDS = {
	("body", "left"): (128, 768, 52, 156, 0.07), ("body", "right"): (128, 768, 52, 156, 0.07), ("body", "top"): (128, 768, -36, 36, 0.07), ("body", "below"): (128, 768, -36, 36, 0.08),
	("body", "ahead"): (-20, 20, 70, 110, 0.05), ("body", "chin"): (125, 165, -20, 20, 0.08),
	("wing", "top"): (380, 530, -350, 350, 0.08), ("wing", "below"): (380, 530, -350, 350, 0.08),
	("tail", "top"): (680, 790, -120, 120, 0.08), ("tail", "below"): (680, 790, -120, 120, 0.08),
} | {(f"{part}_{side}", view): box for part, views in {
	"pod": {"left": (320, 520, 40, 84, 0.07), "right": (320, 520, 40, 84, 0.07), "below": (320, 520, None, 24, 0.08), "top": (320, 520, None, 24, 0.08)},
	"nacelle": {"left": (495, 645, 80, 156, 0.07), "right": (495, 645, 80, 156, 0.07), "below": (495, 645, None, 60, 0.08), "top": (495, 645, None, 60, 0.08)},
	"fin": {"left": (670, 770, 64, 176, 0.06), "right": (670, 770, 64, 176, 0.06)},
}.items() for side, sign in (("left", -1), ("right", 1)) for view, box in ((v, b if b[2] is not None else (b[0], b[1], *sorted((sign * (101.1 - b[3]) if part == "pod" else sign * 10, sign * (101.1 + b[3]) if part == "pod" else sign * 95)), b[4])) for v, b in views.items())}
FIELDS |= {(f"pylon_{kind}", view): (-24, 72, -1, 20, 0.05) for kind in set(pylons.KIND.values()) for view in ("left", "right")}      # inches aft of the lug, and up from the foot
WORN = {("body", "top"): 0.7, ("wing", "top"): 0.6, ("body", "left"): 0.3, ("body", "right"): 0.3}
MARKED = {"paint", "radome", "slipway"}      # the finishes marks lie on
PAINTED = MARKED | {"bay", "gear", "wheel", "duct", "spinner", "frame"}
ROOT = 31.0      # BL: where the wing leaves the body
AHEAD = 0.55      # how squarely the nose's front face looks ahead, to be marked as seen from there: a side's layer would smear across it
CHIN = 74.6      # WL of the line under the mouth: the nose's underside above it is the mouth's
AXES = {"left": (0, 2), "right": (0, 2), "ahead": (1, 2)}      # what a layer runs along and across; stations and buttlines else
SIDED = {"pod", "nacelle", "fin"}      # the regions with one each side
BODY = {"fore", "waist", "tail", "nose", "blade", "blister", "disc", "dome", "fairing", "fillet", "mast", "satellite", "strip", "stalk", "strake", "vent", "windscreen", "vane", "gun", "scoop", "sensor", "receptacle", "beacon"}
REGIONS = {"pylon": "pylon"} | {k: "body" for k in BODY} | {"middle": "middle"} | {k: "wing" for k in ("outer", "tip", "aileron", "flap", "slat", "fence", "boom", "shoe", "cover", "bay")} | {"pod": "pod", "cowl": "nacelle", "nacelle": "nacelle", "fin": "fin", "rudder": "fin", "tailplane": "tail", "elevator": "tail", "strap": "tail", "cap": "tail"}


def region(island):
	"""Which part of the jet an island's marks are listed under, None for one that bears none."""
	return REGIONS.get(island.split(".")[0])


def station(island):
	"""The station whose pylon's side skin an island is (mesh.loft names it by the pylon and its own two numbers), 0 for any other."""
	head, *rest = island.split(".")
	return int(rest[0]) if head == "pylon" and len(rest) == 3 and all(k.isdigit() for k in rest) else 0


def settled(regions, out):
	"""The regions by place, out from the middle line: the wings' inner panels run on into the body."""
	regions = regions.copy()
	k = regions == "middle"
	regions[k] = np.where(np.abs(out[k]) < ROOT, "body", "wing")
	return regions


def layers(wanted=None):
	"""{(region, view): Layer} of the marks, those wanted."""
	document, out = json.loads((HERE / "markings.json").read_text()), {}
	for group in document["groups"]:
		for view in group["view"]:
			for place in group["region"] if isinstance(group["region"], list) else [group["region"]]:
				key = (place, view)
				if wanted is not None and key not in wanted:
					continue
				if key not in out:
					out[key] = pens.Layer(*FIELDS[key], TONES, WORN.get(key, 0))
				for side in (1, -1) if group.get("mirror") else (1,):
					pen = pens.Pen(out[key], view, side)
					for mark in group["marks"]:
						pen.draw(mark)
	return out


def viewed(p, n, regions, plate):
	"""Which way each place's skin is looked at. plate: the engines' own pylons, level as a wing is."""
	port = np.where(np.abs(n[:, 1]) > 0.05, n[:, 1] < 0, p[:, 1] < 0)
	out = np.where(port, "left", "right").astype("<U5")
	flat = np.isin(regions, ("wing", "tail")) | plate
	out[flat] = np.where(n[flat, 2] > 0, "top", "below")
	round_ = (np.char.startswith(regions, "pod") | np.char.startswith(regions, "nacelle")) & ~plate
	body = regions == "body"
	out[(body & (n[:, 2] > 0.72)) | (round_ & (n[:, 2] > 0.76))] = "top"
	out[(body & (n[:, 2] < -0.72)) | (round_ & (n[:, 2] < -0.76))] = "below"
	out[body & (out != "top") & (out != "below") & (p[:, 0] < 150) & (n[:, 0] < -AHEAD)] = "ahead"
	return out


class Paint:
	"""The colour and surface of places on the model; origin: the model's in the working frame (FS, BL, WL)."""

	def __init__(self, origin, finishes=None):
		self.origin, self.finishes, self.sheet, self.layers = np.asarray(origin, float), finishes or FINISHES, None, {}

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing):
		p = np.stack([-where[:, 0], -where[:, 1], where[:, 2]], -1) / INCH + self.origin
		n = np.stack([-facing[:, 0], -facing[:, 1], facing[:, 2]], -1).astype(np.float32)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
		colours = np.array([self.finishes[k][0][:3] for k in names], np.float32)
		surfaces = np.array([self.finishes[k][1:] for k in names], np.float32)
		base, surface = colours[finish], surfaces[finish].copy()
		is_ = lambda *which: np.isin(finish, [names.index(k) for k in which if k in names])
		regions = np.array([region(i) or "" for i in islands], "<U16")[island]
		regions = settled(regions, p[:, 1])
		sided = np.isin(regions, list(SIDED))
		regions[sided] = np.char.add(regions[sided], np.where(p[sided, 1] > 0, "_right", "_left"))
		if sheet != self.sheet:
			here = {region(i) for i in islands} - {None}
			here |= {"body", "wing"} if "middle" in here else set()
			self.sheet, self.layers = sheet, layers({k for k in FIELDS if k[0].split("_")[0] in here})
		number = np.array([station(i) for i in islands])[island]
		regions = np.where(number > 0, np.array(["", *(f"pylon_{pylons.KIND[min(k, 12 - k)]}" for k in range(1, 12))])[number], regions).astype("<U16")
		skin, views = is_(*MARKED), viewed(p, n, regions, np.array([i.startswith("nacelle.pylon.") for i in islands])[island])
		heads = np.array([i.split(".")[0] for i in islands])[island]
		chin = (regions == "body") & np.isin(heads, ("nose", "fore")) & (p[:, 0] < 160) & (p[:, 2] > CHIN) & (views == "below")
		views[chin] = "chin"
		at = p.copy()      # a pylon's marks lie by its own lug and foot
		for k in set(number.tolist()) - {0}:
			mine = number == k
			at[mine, 0] -= pylons.under(k, 0, 0, 0)[0]
			at[mine, 2] -= pylons.foot(k, p[mine, 0])
		for (place, view), layer in self.layers.items():
			k = np.flatnonzero(skin & (regions == place) & (views == view))
			if not len(k):
				continue
			colour, rough, solid = layer.sample(*(at[k, i] for i in AXES.get(view, (0, 1))), texel / 25.4)
			base[k] += (colour - base[k]) * solid[:, None]
			surface[k, 0] += (rough - surface[k, 0]) * solid
		base, surface = self.weathered(p, n, base, surface, regions, heads, is_)
		return np.clip(base, 0, 1), np.clip(surface, 0.05, 1)

	def weathered(self, p, n, base, surface, regions, heads, is_):
		"""Each finish's unevenness in service: a mottle, streaks the air drew aft, and the dirt where the photos show it."""
		s, y, z = p.T
		large, small, grain = chart.noise(p, 16, 3) - 0.5, chart.noise(p, 3.4, 3) - 0.5, chart.noise(p, 0.28, 2) - 0.5
		streak = chart.noise(p * [0.09, 1, 1], 1.8, 3) - 0.5
		painted, skin = is_(*PAINTED), is_(*MARKED)
		shade = np.where(painted, 1 + 0.13 * large + 0.09 * small + 0.04 * grain, 1 + 0.22 * large + 0.20 * small + 0.10 * grain)
		shade = np.where(skin, shade + 0.14 * streak, shade)
		base = base * shade[:, None].astype(np.float32)
		surface[:, 0] += 0.10 * small + 0.06 * large
		return base, surface


if __name__ == "__main__":
	for (place, view), layer in layers().items():
		mixed = np.asarray(layer.image).astype(float) + np.array(layer.bytes(SKIN)) * (1 - np.asarray(layer.solid)[..., None] / 255.0)
		picture = Image.fromarray(mixed.clip(0, 255).astype(np.uint8))
		if view != "below":
			picture = picture.transpose(Image.FLIP_TOP_BOTTOM)
		if view == "right":
			picture = picture.transpose(Image.FLIP_LEFT_RIGHT)
		picture.save(Path(sys.argv[1]) / f"{place}-{view}.png")
		print(place, view, picture.size)
