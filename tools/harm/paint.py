# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The LAU-118's paint: what each texel of its atlas shows, from the bakes launcher.py makes and the layout
# (launcher.json): its finishes' colours, the bolts, holes, rivets, screws and seams that lie flush in its sides, its
# lettering and data plate, and service wear; and its surface, how the light finds it there: open to the sky, rough, and
# metal. The noise, lettering and sampling are the store racks' (../racks/paint.py). Plain numpy and Pillow, so it runs
# and is tested outside Blender.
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


def reading(side, along, down, box, rise):
	# where a place falls in a box of lettering, across and down (0..1), as it is read from its own side: the port side
	# reads aft, the starboard side forward
	(a, b), (low, high) = box, rise
	across = (along - a) / (b - a)
	return np.where(side > 0, 1 - across, across), (high - down) / (high - low)


def off(s, z, line):
	# how far each place lies from a run of straight lines through (station, up) places
	best = np.full(np.shape(s), np.inf)
	for (a, u), (b, v) in zip(line, line[1:]):
		long = (b - a) ** 2 + (v - u) ** 2
		t = np.clip(((s - a) * (b - a) + (z - u) * (v - u)) / long, 0, 1) if long else 0.0
		best = np.minimum(best, np.hypot(s - a - t * (b - a), z - u - t * (v - u)))
	return best


def colour(layout, centre, finish, occlusion, where, normal, texel):
	# The atlas's linear colour and its surface as glTF packs it (occlusion, roughness, metalness), texel by texel. The
	# colour carries no occlusion: the engine shades the sky's light by the surface's. finish: each one's place in
	# finishes(layout), from 1 (0 where no face reaches); occlusion: ambient occlusion 0..1; where: its place (Blender's
	# axes, metres); normal: its surface's; texel: the atlas's usual texel on the model, inches
	names = finishes(layout)
	number = {n: i + 1 for i, n in enumerate(names)}
	table = np.stack([np.zeros(3)] + [linear(layout["finishes"][n]) for n in names])
	shine, wear = layout["finishes"]["shine"], layout["wear"]
	skins = np.array([shine["paint"]] + [shine[n] for n in names], float)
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
	# the fairings are of a lighter grey than the box between them, the forward one to its joint on each side
	side = np.sign(y)
	joints = {seam["side"]: seam["line"] for seam in layout["seams"] if len(seam["line"]) > 4}
	ahead = np.zeros(s.shape, bool)
	for way, line in joints.items():
		knots = sorted((up, station) for station, up in line)
		ahead |= (side == way) & (s < np.interp(z, [k[0] for k in knots], [k[1] for k in knots]))
	box = np.abs(y) < 1.75
	out[painted & box & ahead] *= layout["finishes"]["forward"]
	out[painted & (s > 126.02)] *= layout["finishes"]["aft"]
	broad = (noise(inches, 5.0, 2) - 0.5) / shared.SPREAD
	mottle = (noise(inches, 1.3, 1) - 0.5 + 0.6 * (noise(inches, 0.5, 7) - 0.5)) / (shared.SPREAD * 1.166)
	grain = (noise(inches, 0.13, 8) - 0.5) / shared.SPREAD
	rubbed = np.where(finish == number["lug"], 0.22, 0.07)      # the lugs worn bright in patches, as the photos have them
	out = out * np.where(bare, 1 + rubbed * mottle, 1 + wear["mottle"] * (0.8 * broad + 0.6 * mottle) + wear["grain"] * grain)[..., None]
	surface[..., 0] += np.where(bare, 0.05, 0.05) * mottle + 0.02 * grain   # handled and weathered unevenly, as the colour is
	flat = painted & (np.abs(normal[..., 1]) > 0.7) & box      # the box's two sides
	bore, brass, steel = linear([22, 22, 24]), linear([134, 112, 74]), linear([140, 142, 142])

	def near(own, places, reach):
		# the side's texels that may lie within reach of any of the places, for speed
		mask = flat & ((own == 0) | (side == own))
		held = np.zeros(s.shape, bool)
		held[mask] = np.min([np.hypot(s[mask] - a, z[mask] - b) for a, b in places], axis=0) < reach
		return held

	# the seams between the fairings and the box, the hinge's knuckles, and the slots and cut-outs, dark inside
	for seam in layout["seams"]:
		here = flat & ((seam["side"] == 0) | (side == seam["side"]))
		far = off(s[here], z[here], seam["line"])
		over(here, linear([34, 35, 38]), cover(seam["wide"] / 2 - far, texel) * 0.92, "bore")
		over(here, linear([176, 180, 182]), cover(0.03 - np.abs(far - seam["wide"] / 2 - 0.05), texel) * 0.25)      # an edge worn bright beside it
	k = layout["segments"]
	here = flat & (side == k["side"]) & (np.abs(s - k["station"]) < 0.5) & (z > k["up"][0]) & (z < k["up"][1])
	step = (z[here] - k["up"][0]) % k["pitch"]
	over(here, linear([36, 37, 40]), cover(np.minimum(0.05 - np.abs(s[here] - k["station"]), k["long"] / 2 - np.abs(step - k["pitch"] / 2)), texel) * 0.9, "bore")
	for slot in layout["slots"]:
		here = flat & (side == slot["side"])
		over(here, bore, cover(slot["radius"] - off(s[here], z[here], [slot["from"], slot["to"]]), texel) * 0.93, "bore")
	for row in layout["holes"]:
		here = near(row.get("side", 0), row["places"], row["radius"] + 0.2)
		for a, b in row["places"]:
			over(here, bore, cover(row["radius"] - np.hypot(s[here] - a, z[here] - b), texel) * 0.93, "bore")
	# each bolt in its counterbore: the ring round it in shadow under its upper edge and lit along its lower one
	for row in layout["bolts"]:
		here = near(0, row["places"], row["ring"] + 0.2)
		for a, b in row["places"]:
			x, up = s[here] - a, z[here] - b
			far = np.hypot(x, up)
			ring = np.minimum(cover(row["ring"] - far, texel), cover(far - row["head"], texel))
			lit = np.clip(-up / row["ring"], 0, 1) ** 2
			over(here, linear([40, 42, 46]) + (linear([92, 95, 98]) - linear([40, 42, 46])) * lit[..., None], ring * 0.9, "bore")
			over(here, steel * 0.75, cover(row["head"] - far, texel) * 0.6, "metal")
	for row in layout["rivets"]:
		here = near(0, row["places"], row["radius"] + 0.2)
		for a, b in row["places"]:
			over(here, linear([58, 60, 62]), cover(0.035 - np.abs(np.hypot(s[here] - a, z[here] - b) - row["radius"] + 0.03), texel) * 0.65)
	for row in layout["screws"]:
		here = near(row["side"], row["places"], row["radius"] + 0.2)
		for a, b in row["places"]:
			x, up = s[here] - a, z[here] - b
			far = np.hypot(x, up)
			over(here, linear([44, 42, 40]), cover(row["radius"] + 0.05 - far, texel) * 0.85)
			over(here, brass, cover(row["radius"] - far, texel) * 0.8, "brass")
			turn = np.hypot(a, b) * 7      # each slot as it was left
			over(here, linear([40, 34, 26]), np.minimum(cover(0.045 - np.abs(x * np.sin(turn) + up * np.cos(turn)), texel), cover(row["radius"] * 0.8 - far, texel)) * 0.8)
	# the lettering, on the sides and along the skirt's top; and the data plate
	top = painted & (normal[..., 2] > 0.4) & (np.abs(y) > 1.9)
	for mark in layout["markings"]:
		(a, b), sides = mark["station"], mark["face"] == "side"
		low, high = mark["up"] if sides else (-mark["across"][1], -mark["across"][0])
		rise = z if sides else -np.abs(y)
		here = (flat if sides else top) & (side == mark["side"]) & (s > a) & (s < b) & (rise > low) & (rise < high)
		if here.any():
			drawn = shared.softened(shared.lettered(mark["text"], (b - a) * shared.DENSITY, (high - low) * shared.DENSITY, 0.8, 0.02, True), shared.DENSITY, texel)
			faded = np.clip(1.1 - 0.9 * np.clip((noise(inches[here], 0.5, 15) - 0.55) / 0.2, 0, 1), 0, 1)
			over(here, linear(mark["colour"]), shared.sample(drawn, *reading(side[here], s[here], rise[here], (a, b), (low, high))) * 0.88 * faded, "ink")
	plate = layout["plate"]
	(a, b), (low, high) = plate["station"], plate["up"]
	here = flat & (side == plate["side"]) & (s > a - 0.1) & (s < b + 0.1) & (z > low - 0.1) & (z < high + 0.1)
	if here.any():
		edge = np.minimum(np.minimum(s[here] - a, b - s[here]), np.minimum(z[here] - low, high - z[here]))
		over(here, steel, cover(edge, texel) * 0.45, "metal")
		line = (z[here] - low) / 0.18
		words = (np.abs(line % 1 - 0.5) < 0.22) & (edge > 0.12) & (noise(np.stack([s[here], np.floor(line), line * 0], -1), 0.12, 14) > 0.42)
		over(here, linear([52, 53, 56]), words * 0.6)
		over(here, linear([60, 62, 64]), cover(0.02 - np.abs(edge), texel) * 0.6)
	# pale sealant on the after cap, its edge ragged
	ragged = 0.9 * (noise(inches, 0.7, 41) - 0.5) + 0.4 * (noise(inches, 0.2, 42) - 0.5)
	here = painted & (s > 138.2)
	over(here, linear(wear["sealant"]), cover(np.minimum(s[here] - 138.5, 9.6 - z[here]) + ragged[here], texel) * 0.3, "sealant")
	# dirt: along the box's foot, under the skirt and round what stands on it, in patches; and thin stains run down the sides
	patches = np.clip((0.65 * noise(inches, 2.4, 21) + 0.35 * noise(inches, 0.6, 22) - 0.38) / 0.3, 0, 1)
	foot = np.clip((8.2 - z) / 2.0, 0, 1) * 0.6 + np.clip(-normal[..., 2], 0, 1) * 0.5
	dirt = wear["grime"] * np.clip(foot + (1 - occlusion) * 0.9, 0, 1.2) * patches
	over(painted, linear([62, 58, 52]), dirt[painted], "dirt")
	run = np.clip((noise(np.stack([s, y * 0, z * 0.18], -1), 0.8, 23) - 0.6) / 0.3, 0, 1) * np.clip((11.2 - z) / 1.5, 0, 1)
	over(flat, linear([74, 70, 64]), (run * wear["stain"])[flat])
	# worn to the metal along the skirt's edges, the box's lower edges and the nose, and in a few scars
	chip = 0.45 * noise(inches, 0.24, 31) + 0.35 * noise(inches, 0.09, 32) + 0.2 * noise(inches, 0.045, 33)
	rim = np.full(s.shape, 9.0)
	shelf = painted & (np.abs(y) > 2.2)
	rim[shelf] = np.minimum(5.6 - np.abs(y[shelf]), np.minimum(s[shelf] - 80.8, 120.1 - s[shelf]) + 0.12)
	ends = painted & box
	rim[ends] = np.minimum(np.maximum(s[ends] - 71.7, 0) * 0.6, 9.0)
	worn = np.maximum(np.clip((chip - 0.55 - np.clip(rim, 0, 9) * 0.6) / 0.06, 0, 1), np.clip((chip - 0.79) / 0.04, 0, 1))
	over(painted, linear([150, 152, 151]), (0.35 * np.clip(1 - rim / 0.3, 0, 1) * np.clip(2 * chip, 0, 1))[painted])      # rubbed thin along them
	over(painted, linear([172, 173, 170]), (worn * wear["chips"])[painted], "metal")
	out[finish == 0] = linear(layout["finishes"]["paint"])   # past the islands, so that smaller pictures bleed no black
	surface = np.concatenate([np.where(finish == 0, 1.0, occlusion)[..., None], surface], -1)
	return np.clip(out, 0, 1), np.clip(surface, 0, 1)
