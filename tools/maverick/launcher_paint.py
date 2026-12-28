# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The LAU-117's paint: what each texel of its atlas shows, from the bakes launcher.py makes and the layout
# (launcher.json): its finishes' colours, the lettering cast and stencilled on it, the sealant over its seams, and
# service wear; and its surface, how the light finds it there: open to the sky, rough, and metal. The noise, lettering and sampling are the store racks' (../racks/paint.py). Plain numpy and Pillow, so it
# runs and is tested outside Blender.
#
# Places are the facts': station aft of the hung missile's nose, right of the middle, up from the missile's axis, inches.
import importlib.util
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("racks_paint", Path(__file__).resolve().parent.parent / "racks/paint.py")
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
Image, finishes, linear, encoded, noise, cover = shared.Image, shared.finishes, shared.linear, shared.encoded, shared.noise, shared.cover


def places(where, centre):
	# each texel's station, right and up, from its place in Blender's axes (metres from the centre of gravity)
	return centre[0] - where[..., 0] / shared.INCH, -where[..., 1] / shared.INCH, centre[2] + where[..., 2] / shared.INCH


def reading(side, station, up, box, rise):
	# where a place on one side falls in a box of lettering, across and down (0..1): the port side reads aft, the
	# starboard side forward
	(a, b), (low, high) = box, rise
	across = (station - a) / (b - a)
	return np.where(side > 0, 1 - across, across), (high - up) / (high - low)


def colour(layout, centre, finish, occlusion, where, normal, texel):
	# The atlas's linear colour and its surface as glTF packs it (occlusion, roughness, metalness), texel by texel. The
	# colour carries no occlusion: the engine shades the sky's light by the surface's. finish: each one's place in finishes(layout), from 1 (0 where no face
	# reaches); occlusion: ambient occlusion 0..1; where: its place (Blender's axes, metres); normal: its surface's;
	# texel: the atlas's usual texel on the model, inches
	names = finishes(layout)
	number = {n: i + 1 for i, n in enumerate(names)}
	table = np.stack([np.zeros(3)] + [linear(layout["finishes"][n]) for n in names])
	shine = layout["finishes"]["shine"]
	skins = np.array([shine["paint"]] + [shine[n] for n in names], float)
	wear = layout["wear"]
	s, y, z = places(where, centre)
	inches = np.stack([s, y, z], -1)
	out, surface = table[finish], skins[finish]

	def over(mask, tint, amount, skin=None):
		# lay a colour over the masked texels, by its cover there, and its roughness and metalness (`shine`) with it
		out[mask] = out[mask] + (tint - out[mask]) * amount[..., None]
		if skin:
			surface[mask] = surface[mask] + (np.array(shine[skin]) - surface[mask]) * amount[..., None]

	painted = finish == number["paint"]
	bare = np.isin(finish, [number[n] for n in layout["finishes"]["sheen"]["of"]])
	broad = (noise(inches, 6.0, 2) - 0.5) / shared.SPREAD
	mottle = (noise(inches, 1.5, 1) - 0.5 + 0.5 * (noise(inches, 0.6, 7) - 0.5)) / (shared.SPREAD * 1.118)
	grain = (noise(inches, 0.15, 8) - 0.5) / shared.SPREAD
	out = out * np.where(bare, 1 + 0.07 * mottle, 1 + wear["mottle"] * (0.7 * broad + mottle) + wear["grain"] * grain)[..., None]
	surface[..., 0] += np.where(bare, 0.05, 0.03) * mottle + 0.02 * grain   # handled and weathered unevenly, as the colour is
	# the lettering, on both sides or one
	side = np.sign(-normal[..., 1])
	for mark in layout["markings"]:
		(a, b), (low, high) = mark["station"], mark["up"]
		here = (finish == number[mark["finish"]]) & (np.abs(normal[..., 1]) > 0.6) & (s > a) & (s < b) & (z > low) & (z < high) & ((mark["side"] == 0) | (side == mark["side"]))
		if here.any():
			drawn = shared.softened(shared.lettered(mark["text"], (b - a) * shared.DENSITY, (high - low) * shared.DENSITY, 0.8, 0.03, True), shared.DENSITY, texel)
			over(here, linear(mark["colour"]), shared.sample(drawn, *reading(side[here], s[here], z[here], (a, b), (low, high))) * 0.9, "ink")
	# the panel of small print: white, its lines unread
	label = layout["label"]
	(a, b), (low, high) = label["station"], label["up"]
	here = painted & (np.abs(normal[..., 1]) > 0.8) & (side == label["side"]) & (s > a) & (s < b) & (z > low) & (z < high)
	if here.any():
		edge = np.minimum(np.minimum(s[here] - a, b - s[here]), np.minimum(z[here] - low, high - z[here]))
		over(here, linear([204, 204, 198]), cover(edge, texel) * 0.9, "label")
		line = (z[here] - low) / 0.17
		words = (np.abs(line % 1 - 0.5) < 0.24) & (edge > 0.14) & (noise(np.stack([s[here], np.floor(line), line * 0], -1), 0.12, 14) > 0.4)
		over(here, linear([52, 52, 56]), words * 0.6)
	# sealant smeared over the caps' seams and the after box's screws, its edges ragged
	ragged = 0.6 * (noise(inches, 0.5, 41) - 0.5) + 0.35 * (noise(inches, 0.17, 42) - 0.5)
	for seam in layout["seams"]:
		here = painted & (np.abs(s - seam) < 1)
		over(here, linear(wear["sealant"]) * 0.97, cover(wear["bead"] - np.abs(s[here] - seam) + ragged[here], texel) * 0.85, "sealant")
		over(here, linear([70, 72, 76]), cover(0.03 - np.abs(s[here] - seam), texel) * 0.35)
	# dirt: under the shelves, along the beam's foot and round what stands on it, in patches
	patches = np.clip((0.65 * noise(inches, 2.6, 21) + 0.35 * noise(inches, 0.7, 22) - 0.4) / 0.3, 0, 1)
	low = np.clip((8.6 - z) / 2.4, 0, 1) * 0.55 + np.clip(-normal[..., 2], 0, 1) * 0.5
	dirt = wear["grime"] * np.clip(low + (1 - occlusion) * 1.0, 0, 1.2) * patches
	dull = painted | (finish == number["housing"])
	over(dull, linear([88, 80, 68]), dirt[dull], "dirt")
	# paint worn to the metal along the shelves' edges, where the sway braces' pads bear, and in a few scars
	chip = 0.7 * noise(inches, 0.32, 31) + 0.3 * noise(inches, 0.11, 32)
	shelf = painted & (np.abs(y) > 2.2) & (z > 10) & (s < 67.4)
	rim = np.where(shelf, np.clip(5.5 - np.abs(y), 0, 9), 9.0)
	worn = np.maximum(np.clip((chip - 0.58 - rim * 0.5) / 0.05, 0, 1), np.clip((chip - 0.8) / 0.04, 0, 1))
	over(painted, linear([176, 174, 168]), (worn * wear["chips"])[painted], "metal")
	out[finish == 0] = linear(layout["finishes"]["paint"])   # past the islands, so that smaller pictures bleed no black
	surface = np.concatenate([np.where(finish == 0, 1.0, occlusion)[..., None], surface], -1)
	return np.clip(out, 0, 1), np.clip(surface, 0, 1)
