# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-35's distant stages, by the F/A-18C's scripts and after the J-20's: this poses the painted build gear up and gear down and cuts it into
# coloured parts (../fa18c/stages.py), which ../fa18c/decimate.py collapses in Blender and ../fa18c/farcheck.py holds to the
# jet. The burners lie too deep to be seen from far off, so the burner part is a disc across each nozzle's mouth.
#
# usage: python3 -I far.py MODEL.glb POINTS.json PARTS.glb POSE.json
#        blender -b --factory-startup --python-exit-code 1 -P ../fa18c/decimate.py -- PARTS.glb FAR.glb
#        python3 -I ../fa18c/farcheck.py -v FAR.glb POSE.json
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("stages", HERE.parent / "fa18c" / "stages.py")
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)

LEAST = 0.22     # m², the length by the width of a piece of the lowered gear's doors that is drawn from afar
FILLED = 0.3     # and the least share of that its faces cover: the rubber strip, edge band and rim round each door cover 5 to 22 hundredths, its skin and lining over half. A ring is under a pixel wide and no collapse can close it
LEG = 0.10       # m², the same for a piece of a leg
THIN = 0.05      # metres: a flatter piece of a leg is a plate, left as it is; any other is drawn as a plain prism
ROD, ROD_LENGTH, ROD_WIDTH = "gear_nose_oleo", 1.0, 0.16      # the nose leg's sliding rod, metres: as long as from inside the strut drawn above it to below its axle, for all the small pieces between
BRAKES, BRAKE_WIDTH = ("gear_left_oleo", "gear_right_oleo"), 0.36      # each main leg's brake: from inside its wheel to its leg, which stands beside it
MOVES = ("gear_", "door_main", "door_nose", "launch_bar")     # the nodes whose name begins so, which the gear moves
GEAR = ("gear.nose", "gear.main", "gear.doors")     # what the F/A-18C drives as one
WITHIN = ("cockpit", "pilot")      # nodes under the canopy, which wear its dark tint: the pilot shares a finish with parts outside
LENSES = ("lights", "port", "starboard", "tail")
stages.INSIDE = (*stages.INSIDE, "combiner")
MOUTH = (0.095, 0.09, 0.086)     # linear: as dark as the full model's nozzles from behind in the game; a jet in reheat glows by its flames
plain = stages.posed


def discs(points, sides=16):
	# A disc across each nozzle's mouth, a little inside it, facing aft
	out = []
	for nozzle in points["points"]["nozzles"].values():
		middle, radius = np.array(nozzle["exit"], float) + [0.2, 0, 0], float(nozzle["radius"]) * 0.8
		ring = [middle + radius * np.array([0, np.sin(t), np.cos(t)]) for t in np.linspace(0, 2 * np.pi, sides, endpoint=False)]
		out += [np.stack([middle, ring[k], ring[(k + 1) % sides]]) for k in range(sides)]
	return np.array(out)


def pieces(tris):
	# Each triangle's piece, by the corners it shares
	places, corner = np.unique(np.round(tris.reshape(-1, 3), 5), axis=0, return_inverse=True)
	corner, piece = corner.reshape(-1, 3), np.arange(len(places))
	while True:
		low = piece.copy()
		np.minimum.at(low, corner.ravel(), np.repeat(piece[corner].min(1), 3))
		low = low[low]
		if (low == piece).all():
			break
		piece = low
	return np.unique(piece[corner[:, 0]], return_inverse=True)[1].reshape(-1)


def box(tris):
	# A piece's middle, its own axes as rows and its extents along them, the longest first
	points = np.unique(np.round(tris.reshape(-1, 3), 5), axis=0)
	middle = points.mean(0)
	axes = np.linalg.eigh((points - middle).T @ (points - middle))[1].T[::-1]
	along = (points - middle) @ axes.T
	size, middle = np.ptp(along, axis=0), middle + (along.min(0) + along.max(0)) / 2 @ axes
	order = np.argsort(-size, kind="stable")
	return middle, axes[order], size[order]


def prism(tris, width=0, length=0):
	# A wheel or a length of a leg as a closed prism about its own axis: the odd one of its three extents, a wheel's the shortest and a leg's
	# the longest. width, length: the least it is drawn, along a wheel's axis or across and along a leg's
	middle, axes, size = box(tris)
	k = 2 if size[0] - size[1] < size[1] - size[2] else 0
	one, two = [i for i in range(3) if i != k]
	half = max(size[k], width if k == 2 else length) / 2 * axes[k]
	size = size if k == 2 else np.maximum(size, width)
	sides = 12 if k == 2 else 6
	ring = np.array([np.cos(t) * axes[one] * size[one] + np.sin(t) * axes[two] * size[two] for t in np.arange(sides) * 2 * np.pi / sides]) * 0.52
	low, high, after = middle - half + ring, middle + half + ring, np.roll(np.arange(sides), -1)
	out = np.concatenate([np.stack([low, low[after], high[after]], 1), np.stack([low, high[after], high], 1),
		np.stack([np.repeat(low[:1], sides - 2, 0), low[2:], low[1:-1]], 1), np.stack([np.repeat(high[:1], sides - 2, 0), high[1:-1], high[2:]], 1)])
	return out if np.linalg.det(np.array([axes[one], axes[two], axes[k]])) > 0 else out[:, ::-1]


def shown(name, tris, colours, known):
	# What is drawn from afar of a node the gear moves, and the same pieces of it however it stands: each piece one colour, its own mean, since
	# the few corners a collapse leaves lie on its edges, where a door's paint is its black outline
	if known is None:
		number = pieces(tris)
		area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2
		found = []
		for k in range(number.max() + 1):
			own = number == k
			_, axes, size = box(tris[own])
			face = size[0] * size[1]
			leg = not name.startswith("door") and size[2] > THIN
			rod = name == ROD and size[0] > 0.3 and abs(axes[0][2]) < 0.1      # and not its axle, which lies across the jet
			if rod or face > (LEG if leg else LEAST) and (leg or area[own].sum() > FILLED * face):
				found.append((np.flatnonzero(own), leg, rod, size, (colours[own].mean(1) * area[own, None]).sum(0) / area[own].sum()))
		widest = max((size[2] for _, leg, _, size, _ in found if leg), default=0)
		known = []
		for own, leg, rod, size, colour in found:
			# a wheel's hub reaches through its tyre and shows either side
			width = ROD_WIDTH if rod else BRAKE_WIDTH if name in BRAKES and size[0] - size[1] < size[1] - size[2] else widest + 0.02 if name.endswith("wheel") and size[2] < widest else 0
			known.append((own, (width, ROD_LENGTH if rod else 0) if leg or rod else None, colour))
	faces = [tris[own] if least is None else prism(tris[own], *least) for own, least, _ in known]
	if not faces:
		return known, tris[:0], colours[:0]
	return known, np.concatenate(faces), np.concatenate([np.broadcast_to(colour, f.shape) for f, (_, _, colour) in zip(faces, known)]).copy()


KEPT = {}


def posed(model, joints, drives, images, owner=None):
	drives = {k: v for k, v in drives.items() if k != "gear"} | ({k: drives["gear"] for k in GEAR} if "gear" in drives else {})
	glow = discs(DOCUMENT)
	out = []
	# a lens is far smaller than the triangles left, and one corner landing on it would colour a square metre of wing: it wears
	# the paint round it
	whole = plain(model, joints, drives, images, owner)
	paint = np.median(np.concatenate([c.reshape(-1, 3) for _, _, c, wears, *_ in whole if wears == "paint"]), axis=0)
	worn = lambda name, wears, colours: stages.TINT if name.startswith(WITHIN) else paint if wears in LENSES else colours
	whole = [(name, tris, np.broadcast_to(worn(name, wears, colours), colours.shape).copy(), wears, *rest) for name, tris, colours, wears, *rest in whole]
	for place, (name, tris, colours, *rest) in enumerate(whole):
		if name.startswith("reflector"):      # the pod no load shows in a fight, and smaller than a triangle of these
			continue
		if name.startswith(MOVES):
			KEPT[place], tris, colours = shown(name, tris, colours, KEPT.get(place))
			if not len(tris):
				continue
			if rest[0] != "paint" and not drives.get("gear.main"):
				# stowed, only what wears the outside's paint shows: the doors, and the panel under the nose leg's brace. Through their cracks
				# the flood would keep thousands of the triangles within, and a door's lining, 4 cm behind its skin, comes through it once
				# both are thinned. Both poses must list the same parts, so the rest is folded into one point deep in the body, which the flood leaves out
				tris = np.zeros_like(tris)
		out.append((name, tris, colours, *rest))
	return out + [("burner", glow, np.broadcast_to(MOUTH, glow.shape).copy(), "burner", None)]


stages.posed = posed

if __name__ == "__main__":
	DOCUMENT = json.loads(Path(sys.argv[2]).read_text())
	stages.build(*sys.argv[1:5])
