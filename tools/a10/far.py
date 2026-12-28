# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C's distant stages, by the F/A-18C's scripts: this poses a painted build gear up and gear down and cuts it into
# coloured parts (../fa18c/stages.py), which ../fa18c/decimate.py collapses in Blender and ../fa18c/farcheck.py holds to the jet.
# MODEL is a build with its hidden faces kept (build.py --whole): through the walls a trimmed one lacks, the flood that shapes
# the stages would run into the body. The pylons never come off, so the jet names no store part and they belong to the airframe.
# The engines have no reheat: the burner part is a dark disc across each pipe. The fans stay, since they close the ducts.
#
# usage: python3 -I far.py MODEL.glb POINTS.json PARTS.glb POSE.json
#        blender -b --factory-startup --python-exit-code 1 -P ../fa18c/decimate.py -- PARTS.glb FAR.glb
#        python3 -I far.py --check FAR.glb POSE.json     (writes views.png beside farcheck.py: run a copy)
import importlib.util
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent


def taken(name):
	spec = importlib.util.spec_from_file_location(name, HERE.parent / "fa18c" / f"{name}.py")
	out = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(out)
	return out


stages = taken("stages")
GEAR = ("gear.nose", "gear.main", "gear.doors")        # what the F/A-18C drives as one
WITHIN = ("cockpit", "pilot")        # nodes under the canopy, which wear its dark tint
SHEETS = ("nose", "body", "wings", "fins", "nacelles")        # the painted skins
LENSES = ("port", "starboard", "tail", "strobe", "flash", "lens", "lights", "amber")
MOUTH = (0.03, 0.028, 0.025)        # linear: guessed, the pipe's own metal in its shade
OPEN = 0.8          # the share of the sky from which up a face counts as lit in full
DEEP = 0.15        # what is left of the paint where no sky is seen: guessed
GRID = 0.025        # metres: the wheels and doors are shaped from solids of their own (../fa18c/decimate.py SOLID), a door one cell thick
SOLID = ((350, 0, 100), (480, 0, 100), (600, 0, 90))        # places inside the body: FS, BL, WL
stages.INSIDE = ("combiner",)
stages.FLAT = {}        # its lenses' names are the F/A-18C's own: ours are dealt with here
stages.WORKS = ()
plain, flood, exterior, write, atlases = stages.posed, stages.flood, stages.exterior, stages.write, stages.atlases


def disc(nozzle, sides=16):
	# Across a pipe, 4 in (0.1 m) inside its end, facing aft
	middle, radius = np.array(nozzle["exit"], float) + [0.1, 0, 0], float(nozzle["radius"])
	ring = [middle + radius * np.array([0, np.sin(t), np.cos(t)]) for t in np.linspace(0, 2 * np.pi, sides, endpoint=False)]
	return np.array([np.stack([middle, ring[k], ring[(k + 1) % sides]]) for k in range(sides)])


def posed(model, joints, drives, images, owner=None):
	drives = {k: v for k, v in drives.items() if k != "gear"} | ({k: drives["gear"] for k in GEAR} if "gear" in drives else {})
	parts = plain(model, joints, drives, images, owner)
	for sheet in SHEETS:
		worn = [colours.reshape(-1, 3) for _, _, colours, name, _ in parts if name == sheet]
		if not worn or not np.ptp(np.concatenate(worn), 0).any():
			raise SystemExit(f"far: {sheet} is one plain colour, not its paint")
	# a corner landing on a lens would colour a square metre of wing: lenses wear the paint round them
	paint = np.median(np.concatenate([colours.reshape(-1, 3) for _, _, colours, name, _ in parts if name in SHEETS]), axis=0)

	def worn(name, colours, material):
		if name.startswith(WITHIN):
			return np.broadcast_to(stages.TINT, colours.shape).copy()
		return np.broadcast_to(paint, colours.shape).copy() if material in LENSES else colours
	mouths = np.concatenate([disc(n) for n in DOCUMENT["points"]["nozzles"].values()])
	return [(name, tris, worn(name, colours, material), material, store) for name, tris, colours, material, store in parts] + [
		("burner", mouths, np.broadcast_to(np.array(MOUTH), mouths.shape).copy(), "burner", None)]


def closed(tris, voxel):
	# The flood, which must leave the inside of the body dry
	found = flood(tris, voxel)
	for station, line, water in SOLID:
		spot = np.array([(DOCUMENT["frame"]["origin"]["station"] - station), water - DOCUMENT["frame"]["origin"]["waterline"], line]) * 0.0254
		if found[1][tuple(np.floor((spot - found[0]) / voxel).astype(int))]:
			raise SystemExit(f"far: the flood reaches the inside of the body at FS {station}: is this a build with its hidden faces kept?")
	return found


def faced(tris, voxel):
	# The faces that look out on the air as well as touch it: a shut door's inside lies a thumb's breadth behind its skin,
	# on the same grid, and its paint shows through where the collapse opens the door
	normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-15)
	corner, outside, _, _ = flood(tris, voxel)
	cell = np.floor((tris.mean(1) + normal * 1.5 * voxel - corner) / voxel).astype(int)
	return exterior(tris, voxel) & outside[tuple(cell.T)]


def shaded(path):
	# Each paint darkened where the build's own map has it shut away from the sky: a far stage carries no such map, and the ducts
	# and wells would shine out of their mouths
	out, data = atlases(path), Path(path).read_bytes()
	length = struct.unpack_from("<I", data, 12)[0]
	document, binary = json.loads(data[20:20 + length]), data[28 + length:]
	for m in document["materials"]:
		image, factor = out[m["name"]]
		if image is None or "occlusionTexture" not in m:
			continue
		view = document["bufferViews"][document["images"][document["textures"][m["occlusionTexture"]["index"]]["source"]]["bufferView"]]
		start = view.get("byteOffset", 0)
		sky = Image.open(io.BytesIO(binary[start:start + view["byteLength"]])).convert("RGB").getchannel(0).resize(image.shape[1::-1], Image.BILINEAR)
		light = DEEP + (1 - DEEP) * np.minimum(np.asarray(sky, np.float32) / 255 / OPEN, 1)
		out[m["name"]] = (image * light[..., None], factor)
	return out


def solids(path, parts):
	# Collapsed as they are, the shut doors break up and the pale wells show between the pieces
	stages.flood = flood          # these hold no part of the body to test
	for gear in ("up", "down"):
		shape = stages.hull(parts[gear][0], GRID)
		parts[f"{gear} solid {GRID}"] = (shape, np.full((len(shape), 3, 3), 0.5, np.float32))
	write(path, parts)


stages.posed, stages.flood, stages.exterior, stages.write, stages.atlases = posed, closed, faced, solids, shaded

if __name__ == "__main__" and sys.argv[1] == "--check":
	bad = [line for line in taken("farcheck").check(sys.argv[2], sys.argv[3], True) if line != "pose.json names no store parts"]        # this jet has none
	print("\n".join([f"FAIL {line}" for line in bad]) or "ALL PASS")
	sys.exit(bool(bad))
elif __name__ == "__main__":
	DOCUMENT = json.loads(Path(sys.argv[2]).read_text())
	stages.build(*sys.argv[1:5])
