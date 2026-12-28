# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35s' distant stages, by the F/A-18C's scripts: this poses a painted build (before pack.py, its parts still nodes) gear up
# and gear down and cuts it into coloured parts (../fa18c/stages.py), which ../fa18c/decimate.py collapses in Blender and
# ../fa18c/farcheck.py holds to the jet. MODEL is a build with its hidden faces kept (build.py --whole): through the walls a
# trimmed one lacks, the flood that shapes the stages runs from an open wheel well into the body, and the skin takes the bays'
# white. The flameholder lies too deep to show, so the burner part is a dark disc across the nozzle's mouth: the jet glows by
# its flame alone. The medium stage is shaped with the wheel wells shut, gear up or down: open, a well's roof lies so close under
# the skin of the back that the collapse breaks through it. --grey takes the white of the bays off the collapsed stages.
#
# usage: python3 -I far.py MODEL.glb POINTS.json PARTS.glb POSE.json
#        blender -b --factory-startup --python-exit-code 1 -P ../fa18c/decimate.py -- PARTS.glb FAR.glb
#        python3 -I far.py --grey FAR.glb
#        python3 -I ../fa18c/farcheck.py -v FAR.glb POSE.json
import importlib.util
import json
import os
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("stages", HERE.parent / "fa18c" / "stages.py")
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)

GEAR = ("gear.nose", "gear.main", "gear.doors")        # what the F/A-18C drives as one
WITHIN = ("cockpit", "pilot")        # what the canopy's dark tint covers: here by part, since the canopy's frame wears the cockpit's sheet
SHEETS = ("paint", "team", "pod")        # skins drawn in one colour, a stage's triangle being far larger than any mark
SOLID = ((330, 0, 20), (440, 0, 0))        # places inside every variant's body: inches aft of the radome's tip, to port and up
AWAY = ("gear.", "bay.", "hook", "probe", "receptacle", "gun", "lift.", "canopy")        # the drives of what opens
MOUTH = (0.03, 0.028, 0.025)        # linear: guessed, the pipe's own metal in its shade
stages.INSIDE = ()
plain, flood, hull = stages.posed, stages.flood, stages.hull
SHUT = []        # the jet's triangles with the gear up and no stores


def evened(tris, colours):
	# A skin in one colour, its middle one by area: the jet is one grey, and a corner that lands on the white round the refuelling
	# receptacle, a formation light or a lamp's edge would colour a square metre of back or wing
	area = np.repeat(np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1), 3)
	each = colours.reshape(-1, 3)
	order = np.argsort(each.sum(1), kind="stable")
	return each[order[np.searchsorted(np.cumsum(area[order]), area.sum() / 2)]]


def posed(model, joints, drives, images, owner=None):
	drives = {k: v for k, v in drives.items() if k != "gear"} | ({k: drives["gear"] for k in GEAR} if "gear" in drives else {})
	raw = plain(model, joints, drives, images, owner)
	skins = {sheet: [(tris, colours) for _, tris, colours, material, _ in raw if material == sheet and len(tris)] for sheet in SHEETS}
	tones = {sheet: evened(*map(np.concatenate, zip(*pieces))) for sheet, pieces in skins.items() if pieces}
	shown = [(name, tris, np.broadcast_to(stages.TINT if name.startswith(WITHIN) else tones[material], colours.shape).copy() if name.startswith(WITHIN) or material in tones else colours, material, store)
		for name, tris, colours, material, store in raw]
	if GEAR[0] not in drives:
		SHUT[:] = [tris for _, tris, _, _, store in raw if not store and len(tris)]
	mouth = disc()
	return shown + [("burner", mouth, np.broadcast_to(np.array(MOUTH), mouth.shape).copy(), "burner", None)]


def disc(sides=16):
	# Across the nozzle, a foot (0.3 m) inside its petals' ends, facing aft
	nozzle = DOCUMENT["points"]["nozzles"]["left"]
	middle, radius = np.array(nozzle["exit"], float) + [0.3, 0, 0], float(nozzle["radius"])
	ring = [middle + radius * np.array([0, np.sin(t), np.cos(t)]) for t in np.linspace(0, 2 * np.pi, sides, endpoint=False)]
	return np.array([np.stack([middle, ring[k], ring[(k + 1) % sides]]) for k in range(sides)])


def place(aft, port, up):
	return np.array([(DOCUMENT["frame"]["station"] - aft) * 0.0254, up * 0.0254, -port * 0.0254])


def closed(tris, voxel):
	# The flood, which must leave the inside of the body dry
	found = flood(tris, voxel)
	if len(tris) > 100000:        # the jet, not a store and what is round it
		for spot in SOLID:
			if found[1][tuple(np.floor((place(*spot) - found[0]) / voxel).astype(int))]:
				raise SystemExit(f"far: the flood reaches the inside of the body at {spot}: is this a build with its hidden faces kept?")
	return found


def shut(tris, voxel):
	# The solid of either stage: the jet with its wells shut
	return hull(np.concatenate(SHUT), voxel)


def sealed(path):
	# The same with every door, hatch and leg taken away: what stands behind each must close the body
	model, joints = stages.mod.Model(path), stages.mod.joints(DOCUMENT)
	away = {n for n, j in joints.items() if j.get("drive", "").startswith(AWAY)}

	def owner(i):
		while i is not None:
			if model.nodes[i]["name"] in away:
				return "away"
			i = model.nodes[i]["parent"]
	closed(np.concatenate([tris for _, tris, _, _, away in plain(model, joints, {}, {}, owner) if not away]), stages.VOXEL)


def grey(path):
	# The collapsed stages' pale corners in the skin's grey: a door is an inch (25 mm) thick, and a coarse face's corner lands on its
	# white inside, or on the bay's behind it
	data = bytearray(Path(path).read_bytes())
	size = struct.unpack("<I", data[12:16])[0]
	document, start = json.loads(data[20:20 + size]), 28 + size

	def view(accessor):
		a = document["accessors"][accessor]
		v = document["bufferViews"][a["bufferView"]]
		kind, wide = {5126: "<f4", 5123: "<u2", 5121: "u1"}[a["componentType"]], {"VEC3": 3, "VEC4": 4}[a["type"]]
		step = v.get("byteStride") or np.dtype(kind).itemsize * wide
		return np.ndarray((a["count"], wide), kind, data, start + v.get("byteOffset", 0) + a.get("byteOffset", 0), (step, np.dtype(kind).itemsize))
	count = {}
	for node in document["nodes"]:
		if node["name"] not in ("airframe", "up", "far"):
			continue
		for p in document["meshes"][node["mesh"]]["primitives"]:
			colours = view(p["attributes"]["COLOR_0"])
			tone = np.median(colours[:, :3], axis=0)
			pale = colours[:, :3].mean(1) > 1.2 * tone.mean()
			colours[pale, :3] = tone.astype(colours.dtype)
			count[node["name"]] = int(pale.sum())
	if set(count) != {"airframe", "up", "far"}:
		raise SystemExit(f"far: {path} lacks a stage: {sorted(count)}")
	Path(path + ".part").write_bytes(data)
	os.replace(path + ".part", path)
	print("far: pale corners turned grey:", count)


stages.posed, stages.flood, stages.hull = posed, closed, shut

if __name__ == "__main__" and sys.argv[1] == "--grey":
	grey(sys.argv[2])
elif __name__ == "__main__":
	DOCUMENT = json.loads(Path(sys.argv[2]).read_text())
	sealed(sys.argv[1])
	stages.build(*sys.argv[1:5])
