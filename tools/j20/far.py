# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-20's distant stages, by the F/A-18C's scripts: this poses the painted build gear up and gear down and cuts it into
# coloured parts (../fa18c/stages.py), which ../fa18c/decimate.py collapses in Blender and ../fa18c/farcheck.py holds to the
# jet. The burners lie too deep to be seen from far off, so the burner part is a disc across each nozzle's mouth. Each colour
# carries the share of the sky it sees in a fourth value, as the F/A-18C's do; the Su-57's script (../su57/far.py) uses this one's.
#
# usage: python3 -I far.py MODEL.glb POINTS.json PARTS.glb POSE.json
#        blender -b --factory-startup --python-exit-code 1 -P ../fa18c/decimate.py -- PARTS.glb FAR.glb
#        python3 -I ../fa18c/farcheck.py -v FAR.glb POSE.json
import functools
import importlib.util
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("stages", HERE.parent / "fa18c" / "stages.py")
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)

CANOPY = np.array([0.004, 0.006, 0.010])      # linear: as dark as the full model's canopy in the game, its glint counted, the mean of six views from above
MOUTH = (0.051, 0.051, 0.056)      # linear: as dark as the full model's nozzles from behind in the game; a jet in reheat glows by its flames
METAL = 0.4      # how metallic the stages are all over: the mean of the skin's own surface map, as web/src/game/j20.ts has it (shine)
GLINT = 0.6      # how much of a metal's own colour comes back, as the Su-57's nozzles in the game (../su57/far.py)
LEAST = 0.22     # m², the length by the width of a piece of the lowered gear that is drawn from afar
FACTS = json.loads((HERE / "facts.json").read_text(encoding="utf-8"))
GEAR = ("gear.nose", "gear.main", "gear.doors")     # what the F/A-18C drives as one
stages.INSIDE = (*stages.INSIDE, "combiner")
plain, whole = stages.posed, stages.atlases


def atlases(path):
	# The skin's paint as it scatters light: a stage without metal in its paint (the Su-57's) leaves out the share of its colour that mirrors
	out, data, done = whole(path), Path(path).read_bytes(), set()
	length = struct.unpack_from("<I", data, 12)[0]
	gltf, binary = json.loads(data[20 : 20 + length]), data[28 + length :]
	for material in gltf["materials"]:
		image, pbr = out[material.get("name")][0], material.get("pbrMetallicRoughness", {})
		if material.get("name") not in ("paint", "team") or image is None or id(image) in done:
			continue
		done.add(id(image))
		view = gltf["bufferViews"][gltf["images"][gltf["textures"][pbr["metallicRoughnessTexture"]["index"]]["source"]]["bufferView"]]
		start = view.get("byteOffset", 0)
		metal = np.asarray(Image.open(io.BytesIO(binary[start : start + view["byteLength"]])).convert("RGB"))[..., 2]
		coarse = len(image) // len(metal)
		assert (len(metal) * coarse, metal.shape[1] * coarse) == image.shape[:2]
		for row in range(len(metal)):
			image[row * coarse : (row + 1) * coarse] *= 1 - np.repeat(metal[row], coarse)[None, :, None].astype(np.float32) / 255
	return out


stages.atlases = atlases


def discs(points, sides=16, deep=0.2):
	# A disc across each nozzle's mouth, a little inside it, facing aft
	out = []
	for nozzle in points["points"]["nozzles"].values():
		middle, radius = np.array(nozzle["exit"], float) + [deep, 0, 0], float(nozzle["radius"]) * 0.9
		ring = [middle + radius * np.array([0, np.sin(t), np.cos(t)]) for t in np.linspace(0, 2 * np.pi, sides, endpoint=False)]
		out += [np.stack([middle, ring[k], ring[(k + 1) % sides]]) for k in range(sides)]
	return np.array(out)


def plugs(points):
	# What shuts the ducts and the pipes a little way in, black: left open, the flood runs down them and the stages spend their
	# triangles on walls nobody sees
	aft, low, high, near, wide, _ = FACTS["duct"]["bounds"][0]
	x, out = 12.4 - aft, [discs(points, deep=0.35)]
	for side in (1, -1):
		a, b, c, d = (np.array([x, y, z * side]) for y, z in ((low, near), (low, wide), (high, wide), (high, near)))
		out.append(np.array([[a, b, c], [a, c, d]])[:, ::-side])
	return np.concatenate(out)


def large(tris):
	# Which triangles belong to pieces of the landing gear that show at the ranges this is drawn at, each judged by its own
	# size, the same however the leg stands
	places, corner = np.unique(np.round(tris.reshape(-1, 3), 5), axis=0, return_inverse=True)
	corner, piece = corner.reshape(-1, 3), np.arange(len(places))
	while True:
		low = piece.copy()
		np.minimum.at(low, corner.ravel(), np.repeat(piece[corner].min(1), 3))
		low = low[low]
		if (low == piece).all():
			break
		piece = low
	number = np.unique(piece, return_inverse=True)[1].reshape(-1)
	size = np.zeros(number.max() + 1)
	for k in range(len(size)):
		own = places[number == k] - places[number == k].mean(0)
		long, wide = np.sort(np.ptp(own @ np.linalg.eigh(own.T @ own)[1], axis=0))[:0:-1]
		size[k] = long * wide
	return size[number[corner[:, 0]]] > LEAST


KEPT, SHUT = {}, {}      # by place: which triangles are kept, and a door's inside as it stands shut


def posed(model, joints, drives, images, owner=None):
	drives = {k: v for k, v in drives.items() if k != "gear"} | ({k: drives["gear"] for k in GEAR} if "gear" in drives else {})
	glow, shut = discs(DOCUMENT), plugs(DOCUMENT)
	shown = []
	# a lens is far smaller than the triangles left, and one corner landing on it would colour a square metre of wing: it wears
	# the paint round it. So does the wheel wells' white, close under the wing's top, which the collapsed skin dips into
	whole = plain(model, joints, drives, images, owner)
	paint = np.median(np.concatenate([c.reshape(-1, c.shape[2]) for _, _, c, wears, *_ in whole if wears == "paint"]), axis=0)
	whole = [(name, tris, np.broadcast_to(paint, colours.shape).copy() if wears.startswith(("lamp_", "glass_")) or (name, wears) == ("body", "fitting") else colours, wears, *rest) for name, tris, colours, wears, *rest in whole]
	for place, (name, tris, colours, *rest) in enumerate(whole):
		if name.startswith("gear_"):
			if place not in KEPT:
				KEPT[place] = large(tris)
			tris, colours = tris[KEPT[place]], colours[KEPT[place]]
			if not len(tris):
				continue
			door = "door" in name
			if door and rest[0] == "fitting" and not drives.get("gear.main"):
				SHUT[place] = tris
			if np.allclose(SHUT[place], tris, atol=1e-6) if place in SHUT else not door and not drives.get("gear.main"):
				# stowed: the shut doors' skins hide it but for their cracks, through which the flood would keep thousands of its
				# triangles, and a shut door hides its own inside, in both poses where it shuts again behind the leg. Both poses must
				# list the same parts, so it is folded into one point deep in the body, which the flood leaves out
				tris = np.zeros_like(tris)
		shown.append((name, tris, colours, *rest))
	for name, tris, colour in (("plug", shut, FACTS["paint"]["finishes"]["value"]["duct"][0]), ("burner", glow, stages.FLAT["burner"])):
		colour = np.float32([*colour, 1][: len(paint)])      # the whole of the sky, where the colours carry its share
		shown.append((name, tris, np.broadcast_to(colour, (*tris.shape[:2], len(colour))).copy(), name, None))
	return shown


stages.posed = posed

if __name__ == "__main__":
	DOCUMENT = json.loads(Path(sys.argv[2]).read_text())
	# One paint all over: what has less metal in it than that, or more, takes a colour that gives back as much light
	stages.atlases, stages.GLINT, stages.FLAT = whole, GLINT, stages.FLAT | {"burner": MOUTH}
	laid, shade = functools.partial(plain, surface=stages.surfaces(sys.argv[1]), glass=CANOPY), 1 - METAL * (1 - GLINT)

	def plain(*args):
		return [(name, tris, np.concatenate([np.minimum(colours[..., :3] / shade, 1), colours[..., 3:]], -1), *rest) for name, tris, colours, *rest in laid(*args)]
	stages.build(*sys.argv[1:5])
