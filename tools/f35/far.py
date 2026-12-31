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
# Each corner carries the share of the sky it sees after its colour, as the F/A-18C's do. The lowered gear is let 1,400 triangles
# to the F/A-18C's 700, at which the C's great doors shrank to slivers; --judge runs farcheck.py's checks as well as its own.
#
# usage: python3 -I far.py MODEL.glb POINTS.json PARTS.glb POSE.json
#        blender -b --factory-startup --python-exit-code 1 -P ../fa18c/decimate.py -- PARTS.glb FAR.glb down=1400
#        python3 -I far.py --grey FAR.glb
#        python3 -I far.py --judge FAR.glb POSE.json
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
CANOPY = np.array([0.040, 0.036, 0.034])        # linear: the canopy from outside, the shade the A's own shows from above in the game, six ways round
MOUTH = (0.03, 0.028, 0.025)        # linear: guessed, the pipe's own metal in its shade
stages.INSIDE = ()
DOORS = "paint"        # of the gear stowed, all that shows is its doors' skin
plain, flood, hull, beside = stages.posed, stages.flood, stages.hull, stages.exterior
JET = 100000        # triangles: more than this is the jet, not a store and what is round it
SPREAD = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4]]) / [[3], [6], [6], [6]]        # where on a triangle it is asked whether the air is before it
LEGS = 1450        # triangles: the most the lowered gear may keep, collapsed to 1,400
GRAIN = 0.04        # metres: how finely shown() looks
SHUT = []        # the jet's triangles with the gear up and no stores


def evened(tris, colours):
	# A skin in one colour, its middle one by area: the jet is one grey, and a corner that lands on the white round the refuelling
	# receptacle, a formation light or a lamp's edge would colour a square metre of back or wing
	area = np.repeat(np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1), 3)
	each = colours[..., :3].reshape(-1, 3)
	order = np.argsort(each.sum(1), kind="stable")
	return each[order[np.searchsorted(np.cumsum(area[order]), area.sum() / 2)]]


def toned(name, material, colours, tones, glass):
	# A part's colours with its skin's one tone laid over them, or the canopy's; the share of the sky it sees stays, all of it for the canopy
	tone = np.append(glass, 1.0) if name.startswith(WITHIN) else tones.get(material)
	if tone is None:
		return colours
	out = colours.copy()
	out[..., :len(tone)] = tone
	return out


def posed(model, joints, drives, images, owner=None, **look):
	drives = {k: v for k, v in drives.items() if k != "gear"} | ({k: drives["gear"] for k in GEAR} if "gear" in drives else {})
	raw = plain(model, joints, drives, images, owner, **look)
	skins = {sheet: [(tris, colours) for _, tris, colours, material, _ in raw if material == sheet and len(tris)] for sheet in SHEETS}
	tones = {sheet: evened(*map(np.concatenate, zip(*pieces))) for sheet, pieces in skins.items() if pieces}
	shown = [(name, tris, toned(name, material, colours, tones, look["glass"]), material, store) for name, tris, colours, material, store in raw]
	if GEAR[0] not in drives:
		SHUT[:] = [tris for _, tris, _, _, store in raw if not store and len(tris)]
	mouth = disc()
	return shown + [("burner", mouth, np.broadcast_to([*MOUTH, 1.0], (len(mouth), 3, 4)).copy(), "burner", None)]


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
	if len(tris) > JET:
		for spot in SOLID:
			if found[1][tuple(np.floor((place(*spot) - found[0]) / voxel).astype(int))]:
				raise SystemExit(f"far: the flood reaches the inside of the body at {spot}: is this a build with its hidden faces kept?")
	return found


def facing(tris, voxel):
	# Which triangles have the open air in front of them, the jet's wells shut whatever the pose: the shared script keeps each one near that
	# air, and so a shut door's inside and what lies behind it, which nobody sees and which would colour the skin. Legs and open doors keep its rule:
	# thinned by this one they fall into more pieces than their stage has triangles
	low, outside, _, _ = closed(np.concatenate([tris, *SHUT]) if len(tris) > JET else tris, voxel)
	out = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	out /= np.maximum(np.linalg.norm(out, axis=1), 1e-12)[:, None]
	seen = np.zeros(len(tris), bool)
	for share in SPREAD:
		for step in (1, 2, 3):
			cell = np.clip(np.floor((np.tensordot(tris, share, (1, 0)) + step * voxel * out - low) / voxel).astype(int), 0, np.array(outside.shape) - 1)
			seen |= outside[tuple(cell.T)]
	if len(tris) > JET:
		moved = ~np.isin(keys(tris), keys(np.concatenate(SHUT)))
		if moved.any():
			seen[moved] = beside(tris, voxel)[moved]
	return seen


def keys(tris):
	# Each triangle as one value, to find it in another pose
	flat = np.ascontiguousarray(np.round(tris.reshape(len(tris), 9) * 1e4).astype(np.int32))
	return flat.view([("", np.int32)] * 9).ravel()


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


def shown(parts):
	# Each part's mean colour as it shows from all round, and not by every face: a duct or a nozzle a hand's breadth in is dark, and large, and
	# hardly seen. Points spread over the skin are looked at from 26 ways round, and those counted that nothing stands before. A part nobody sees
	# (a launcher in a shut bay) is left out
	rng = np.random.default_rng(1)
	colours = {}
	for gear in ("up", "down"):
		names = [n for n in parts if n not in ("hull", "outline", "far") and (gear == "down" or n != "down")]        # the doors' places stay shut
		tris, paint = (np.concatenate([parts[n][k] for n in names]) for k in (0, 1))
		part = np.repeat(np.arange(len(names)), [len(parts[n][0]) for n in names])
		out = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
		area = np.linalg.norm(out, axis=1)
		out /= np.maximum(area, 1e-12)[:, None]
		pick = rng.choice(len(tris), 3000000, p=area / area.sum())
		share = rng.dirichlet([1, 1, 1], len(pick))
		spots, shades = (np.einsum("ij,ijk->ik", share, of[pick]) for of in (tris, paint))
		sums, alone = np.zeros((len(names), 5)), np.zeros(len(names))
		for way in np.argwhere(np.ones((3, 3, 3))) - 1:
			if not way.any():
				continue
			way = way / np.linalg.norm(way)
			across = np.linalg.svd(way[None])[2][1:]
			cells = np.floor(spots @ across.T / GRAIN).astype(int)
			cells -= cells.min(0)
			cell, near = cells[:, 0] * (cells[:, 1].max() + 1) + cells[:, 1], spots @ way
			front = np.full(cell.max() + 1, -np.inf)
			np.maximum.at(front, cell, near)
			toward = out[pick] @ way
			alone += np.bincount(part[pick], np.where(toward > 0.1, toward, 0), len(names))
			shows = (near > front[cell] - 2 * GRAIN) & (toward > 0.1)
			weight = toward[shows]
			np.add.at(sums, part[pick][shows], np.concatenate([shades[shows], np.ones((shows.sum(), 1))], 1) * weight[:, None])
		for k, name in enumerate(names):
			if (gear == "up" or name == "down") and sums[k, 4] > 0.02 * alone[k]:
				colours[name] = (sums[k, :4] / sums[k, 4]).tolist()
	return colours


def judge(path, pose):
	# farcheck.py's checks, and each stage part's colour as it shows against its skin's, as far apart as that lets them be, and nothing
	# showing in the one alone
	spec = importlib.util.spec_from_file_location("farcheck", HERE.parent / "fa18c" / "farcheck.py")
	farcheck = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(farcheck)
	farcheck.BUDGET["down"] = LEGS
	missed = farcheck.check(path, pose, True)
	want, have, bad = json.loads(Path(pose).read_text())["shown"], shown(farcheck.load(path, sky=True)), []
	for name in sorted(set(want) | set(have)):
		skin, stage = want.get(name), have.get(name)
		print(f"far: {name} shows {np.round(stage, 3).tolist() if stage else 'nowhere'}, its skin {np.round(skin, 3).tolist() if skin else 'nowhere'}")
		if not skin or not stage or np.abs(np.array(skin) - stage).max() > farcheck.COLOUR:
			bad.append(name)
	if bad:
		missed.append(f"strays from its skin: {', '.join(bad)}")
	if missed:
		raise SystemExit("\n".join(f"far: FAIL: {m}" for m in missed))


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
			colours[pale] = np.median(colours, axis=0).astype(colours.dtype)
			count[node["name"]] = int(pale.sum())
	if set(count) != {"airframe", "up", "far"}:
		raise SystemExit(f"far: {path} lacks a stage: {sorted(count)}")
	Path(path + ".part").write_bytes(data)
	os.replace(path + ".part", path)
	print("far: pale corners turned grey:", count)


stages.posed, stages.flood, stages.exterior, stages.hull = posed, closed, facing, shut

if __name__ == "__main__" and sys.argv[1] == "--grey":
	grey(sys.argv[2])
elif __name__ == "__main__" and sys.argv[1] == "--judge":
	judge(*sys.argv[2:4])
elif __name__ == "__main__":
	DOCUMENT = json.loads(Path(sys.argv[2]).read_text())
	sealed(sys.argv[1])
	made, write = {}, stages.write
	stages.write = lambda path, parts: (made.update(parts), write(path, parts))
	stages.build(*sys.argv[1:5], DOORS, surface=stages.surfaces(sys.argv[1]), glass=CANOPY)
	pose = json.loads(Path(sys.argv[4]).read_text()) | {"colours": {}, "shown": shown(made)}        # judged as they show, by judge(), and not by every face
	Path(sys.argv[4]).write_text(json.dumps(pose))
