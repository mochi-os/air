# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Standard Missiles' distant stages, made as the Ford's rounds' are (../../ford/missiles/far.py), by their own facts.
#
# usage: python3 -P far.py FOLDER sm2=MODEL.glb [sm6=MODEL.glb]      (writes FOLDER/sm2-far.glb; the points file beside each model)
import importlib.util, json, sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ford_far", HERE.parents[1] / "ford/missiles/far.py")
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)
ford.shared.LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]
ford.shared.MOST = 3500      # the 6 is two bodies with a dozen edges of paint between them, each of which cuts every face it crosses

COVERED = 0.002    # metres off the body's own radius within which a face is its skin, whatever covers it
AFT = 0.03         # metres the thinning may carry a face that looks aft past the edge of paint it lies on
SIDE = 0.5         # the share of a fin's faces the thinning must leave on each of its sides: kept, the least is 0.6; lost, the most is 0.13
FIN = 0.01         # square metres on a side below which what stands off the body is a fitting and not a fin

ford_rounds = ford.shared.rounds


def rounds(name, points):
	# The 6's body is dark where no band of paint is: under the clamp on its booster's neck and the pads that reach aft of it, and round
	# its tail fins' feet, with their covers' and hubs' black edges. The far body is cut at the ends of each of those stretches, and
	# nowhere nearer: a slice a few millimetres long holds too little of the missile to tell its colour
	parts = ford_rounds(name, points)
	if name != "sm6":
		return parts
	fitted = lambda part, kind: next(f for f in ford.shared.LAYOUT[part]["fittings"]["value"] if f["name"] == kind)
	clamp, pad, cover, seat = fitted("booster", "clamp")["ring"], fitted("booster", "pad")["box"], fitted("sm6", "cover_edge")["cover"], fitted("sm6", "seat")["post"]
	missile, booster = (nose for nose, _, _ in parts)
	dark = [(missile - cover[0][0] / 1000, missile - (seat["centre"] + seat["radius"]) / 1000), (booster - clamp[0][0] / 1000, booster - clamp[2][0] / 1000, booster - pad[0][1] / 1000)]
	clear = [(nose, profile, [s for s in edges if not any(run[-1] - 0.003 < nose - s < run[0] + 0.003 for run in dark)]) for nose, profile, edges in parts]
	return [(nose, profile, sorted([*edges, *(nose - x for x in ends)])) for (nose, profile, edges), ends in zip(clear, dark)]


every = ford.shared.slices


def slices(parts, tris, colours):
	# The far body's faces that look away from the axis, as the missile's own are taken: the booster's steep shoulder is in neither
	body = ford.shared.skinned(parts, tris)
	return every(parts, tris[body], colours[body])


ford_near, ford_tone = ford.shared.near, ford.shared.tone


def near(model, parts):
	# With the missile's faces that look aft, which are neither its body's nor its fins': the plate its booster's nozzles stand in is black
	# in a white tail
	tris, colours, _ = ford.shared.stages.skin(model)
	kept = (ford.shared.facing(tris)[:, 0] < -0.7) & ~ford.shared.finned(parts, tris)
	tris, colours = tris[kept], colours[kept].mean(1)
	order = np.argsort(tris[..., 0].mean(1))
	tris, colours = tris[order], colours[order]
	size = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
	return {**ford_near(model, parts), "aft": (tris[..., 0].mean(1), size, colours, ford.shared.facing(tris))}


def tone(skin, a, b, fin=False, way=None):
	aft = ford_tone(skin, a - AFT, b + AFT, "aft", way) if way is not None and not fin and way[0] < -0.7 else None
	return ford_tone(skin, a, b, fin, way) if aft is None else aft


ford.shared.rounds, ford.shared.slices, ford.shared.near, ford.shared.tone = rounds, slices, near, tone

thinning = ford.shared.shared      # every missile's own steps, whose first drops the faces no view from outside meets
tool = thinning.tool


def under(parts):
	# The strip of body under the 6's eight tail covers, a hair inside it. The model has none there, where no view meets it, and the
	# thinning drops the covers themselves, which are too small for it to keep
	nose, profile, _ = parts[0]
	cover = next(f for f in ford.shared.LAYOUT["sm6"]["fittings"]["value"] if f["name"] == "cover_edge")["cover"]
	turns = np.linspace(0, 2 * np.pi, 25)
	fore, aft = (np.stack([np.full(25, nose - s), (at := np.interp(s, profile[:, 0], profile[:, 1]) - 0.001) * np.cos(turns), at * np.sin(turns)], 1) for s in (cover[0][0] / 1000 - 0.005, cover[-1][0] / 1000 + 0.005))
	return np.concatenate([np.stack([fore[:-1], aft[:-1], aft[1:]], 1), np.stack([fore[:-1], aft[1:], fore[1:]], 1)])


def halved(name, model, far):
	# The fins with a side missing, which the game, drawing no face from behind, leaves out of every view of that side. They stand in an
	# X, one to a quarter, and each set of them is a run of faces along the missile
	parts = rounds(name, json.loads(Path(model).with_suffix(".json").read_text()))

	def fins(tris):
		tris = tris[ford.shared.finned(parts, tris)].astype(float)
		return tris, tris.mean(1), np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]) / 2
	theirs, ours = fins(ford.shared.stages.skin(model)[0]), fins(next(iter(ford.shared.farcheck.load(far).values()))[0])
	runs = []
	for a, b in sorted((t[:, 0].min(), t[:, 0].max()) for t in theirs[0]):
		if runs and a <= runs[-1][1]:
			runs[-1][1] = max(b, runs[-1][1])
		else:
			runs.append([a, b])

	def area(faces, a, b, quarter, side):
		_, middle, ways = faces
		turn = np.radians(90 * quarter + 45)
		here = (middle[:, 0] >= a) & (middle[:, 0] <= b) & (np.degrees(np.arctan2(middle[:, 2], middle[:, 1])) % 360 // 90 == quarter)
		return (ways[here] @ (0, -np.sin(turn), np.cos(turn)) * side).clip(0).sum()
	wrong, seen = [], 0
	for a, b in runs:
		for quarter in range(4):
			for side in (1, -1):
				want, have = (area(faces, a, b, quarter, side) for faces in (theirs, ours))
				if want > FIN:
					seen += 1
					if have < SIDE * want:
						wrong.append(f"{name}: the fin at {90 * quarter + 45} degrees from x {a:.2f} to {b:.2f} keeps {have / want:.0%} of its faces on one side")
	return wrong if seen else [f"{name}: no fins to compare"]


def made(folder, name, model):
	# The 6 is thinned from a closed body. Without the skin that its strakes, its fins' feet and its booster's clamp cover, the thinning
	# drew the edges left there apart: slits along the strakes, and a gap round the booster's neck
	parts = rounds(name, json.loads(Path(model).with_suffix(".json").read_text()))

	def closed(which):
		module = tool(which)
		if name == "sm6" and which == "stages":
			outside, shown = module.exterior, module.skin

			def exterior(tris, voxel):
				reach = np.hypot(tris[..., 1], tris[..., 2])
				own = (np.abs(reach - ford.shared.radius(parts, tris[..., 0].ravel()).reshape(reach.shape)) < COVERED).all(1)
				return outside(tris, voxel) | own & ford.shared.skinned(parts, tris)

			def skin(path):
				tris, colours, whole = shown(path)
				strip = under(parts)
				return np.concatenate([tris, strip]), np.concatenate([colours, np.broadcast_to(colours.mean((0, 1)), strip.shape)]), whole
			module.exterior, module.skin = exterior, skin
		return module
	thinning.tool = closed
	return ford.shared.made(folder, name, model) + halved(name, model, folder / f"{name}-far.glb")


if __name__ == "__main__":
	wrong = [f for one in sys.argv[2:] for f in made(Path(sys.argv[1]), *one.split("="))]
	print(*wrong or ["every step passed"], sep="\n")
	sys.exit(bool(wrong))
