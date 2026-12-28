# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds a build in fewer faces to the whole one (build.py --whole): both are drawn from all round, at rest, with everything
# that opens open, with its stores and with its wings torn, and compared a pixel at a time: another finish showing (a skin
# lifted through a seam or a screw's head), a surface moved, or one shaded another way (a sliver folded out of it). An edge
# may move a pixel. Another colour is judged from the painted sheets, so a mark finer than a texel can differ by where it
# falls on them. After the J-15T's.
#
# usage: python3 -B same.py WHOLE.glb FEWER.glb POINTS.json [--pixel 0.005] [--view K/N] [--rest]     (some of the views, to run them side by side; a missile only at rest)
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import unseen  # noqa: E402

LEGS = {"gear.main": 1, "gear.nose": 1, "gear.doors": 1, "oleo.nose": 0.25, "oleo.left": 0.345, "oleo.right": 0.345}
AWAY = {k: v for k, v in unseen.AWAY.items()}
POSES = {"rest": ({}, ()), "open": (LEGS | AWAY | {"canopy": 1, "hook": 1, "nozzle": 1}, ()), "stores": ({"stores": 1} | unseen.BACK, ()), "torn": ({}, unseen.OUTER)}
WAYS = [(a + 11, e) for e in (-80, -35, -8, 12, 40, 75) for a in range(0, 360, 60)]
MOVED, TURNED, TINT = 0.002, 12.0, 60     # metres, degrees and steps of 255 a surface may differ by and look the same


def painted(glb):
	# Each finish's painted sheet, or its one colour
	out, d = {}, glb.document
	for m in d["materials"]:
		paint = m.get("pbrMetallicRoughness", {})
		if "baseColorTexture" in paint:
			view = d["bufferViews"][d["images"][d["textures"][paint["baseColorTexture"]["index"]]["source"]]["bufferView"]]
			at = view.get("byteOffset", 0)
			out[m["name"]] = np.asarray(Image.open(io.BytesIO(glb.binary[at : at + view["byteLength"]])).convert("RGB"))
		else:
			out[m["name"]] = (np.clip(np.array(paint.get("baseColorFactor", [1, 1, 1, 1])[:3]), 0, 1) ** (1 / 2.2) * 255).astype(np.uint8).reshape(1, 1, 3)
	return out


def faces(glb, joints, drives, gone):
	# Every triangle as it stands: its corners, their normals, their places on its sheet, and its node and finish
	places, ways, flat, names = [], [], [], []
	posed = check.world(glb, joints, drives)
	# each node's turn, from where three far points go
	for name, points in posed.items():
		if name.startswith(tuple(gone)) if gone else False:
			continue
		rest, flex = glb.mesh(name)
		turn = np.linalg.lstsq(rest - rest.mean(0), points - points.mean(0), rcond=None)[0] if len(rest) > 3 else np.eye(3)
		u, _, v = np.linalg.svd(turn)
		turn, start = u @ v, 0
		for piece in glb.document["meshes"][glb.nodes[name]["mesh"]]["primitives"]:
			index = glb.array(piece["indices"])[:, 0].astype(int).reshape(-1, 3)
			places.append(points[index + start])
			ways.append((glb.array(piece["attributes"]["NORMAL"]).astype(float) @ turn)[index])
			flat.append(glb.array(piece["attributes"]["TEXCOORD_0"]).astype(float)[index])
			names += [(name, glb.document["materials"][piece["material"]]["name"])] * len(index)
			start += glb.document["accessors"][piece["attributes"]["POSITION"]]["count"]
	return np.concatenate(places), np.concatenate(ways), np.concatenate(flat), names


def drawn(side, kind, finishes, paint, way, middle, size, pixel):
	# What each pixel shows from one way, far off: its finish, how far off it lies, its normal, its face, its colour
	p, ways, flat, _ = side
	a, e = np.radians(way)
	eye = np.array([np.cos(a) * np.cos(e), np.sin(e), np.sin(a) * np.cos(e)])
	right = np.cross([0, 1.0, 0], eye)
	right /= np.linalg.norm(right)
	q = np.stack([(p - middle) @ right, -((p - middle) @ np.cross(eye, right))], 2) / pixel + size / 2
	deep = -((p - middle) @ eye)
	front = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) @ eye > 0     # the engine draws no other
	some = np.flatnonzero(front)
	which = check.nearest(q[some].astype(np.float32), deep[some].astype(np.float32), size, size)
	hit = which >= 0
	which[hit] = some[which[hit]]
	y, x = np.divmod(np.flatnonzero(hit), size)
	i = which[hit]
	A, B, C = q[i, 0], q[i, 1], q[i, 2]
	area = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
	u = ((B[:, 0] - x) * (C[:, 1] - y) - (B[:, 1] - y) * (C[:, 0] - x)) / area
	v = ((C[:, 0] - x) * (A[:, 1] - y) - (C[:, 1] - y) * (A[:, 0] - x)) / area
	share = np.clip(np.stack([u, v, 1 - u - v], 1), 0, 1)
	depth, normal, colour = np.full(size * size, np.inf), np.zeros((size * size, 3), np.float32), np.zeros((size * size, 3), np.int16)
	depth[hit] = (deep[i] * share).sum(1)
	n = (ways[i] * share[..., None]).sum(1)
	normal[hit] = n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
	g, own, mine = (flat[i] * share[..., None]).sum(1), kind[i], np.zeros((len(i), 3), np.int16)
	for k, name in enumerate(finishes):
		on, sheet = own == k, paint.get(name)
		if on.any():
			mine[on] = sheet[(g[on, 1] * sheet.shape[0]).astype(int) % sheet.shape[0], (g[on, 0] * sheet.shape[1]).astype(int) % sheet.shape[1]]
	colour[hit] = mine
	shape = (size, size)
	return np.where(hit, kind[which], -1).reshape(shape), depth.reshape(shape), normal.reshape(*shape, 3), which.reshape(shape), colour.reshape(*shape, 3)


def nearby(values):
	# The nine pixels round each, one after another: all at once they take gigabytes
	return (np.roll(values, (dy, dx), (0, 1)) for dy in (-1, 0, 1) for dx in (-1, 0, 1))


def main():
	args = sys.argv[1:]
	option = lambda name, default: args[args.index(name) + 1] if name in args else default
	pixel = float(option("--pixel", 0.005))
	step, of = (int(x) for x in option("--view", "0/1").split("/"))
	before, after, joints = check.Glb(args[0]), check.Glb(args[1]), json.loads(Path(args[2]).read_text())["joints"]
	paints, total, found, spots = [painted(before), painted(after)], 0, {}, {}
	for pose, (drives, gone) in {"rest": ({}, ())}.items() if "--rest" in args else POSES.items():
		one, two = faces(before, joints, drives, gone), faces(after, joints, drives, gone)
		finishes = sorted({m for _, m in one[3] + two[3]})
		kinds = [np.array([finishes.index(m) for _, m in side[3]] + [-1]) for side in (one, two)]
		corners = one[0].reshape(-1, 3)
		middle = (corners.min(0) + corners.max(0)) / 2
		size = int(2 * np.linalg.norm(corners - middle, axis=1).max() / pixel) + 4
		for way in WAYS[step::of]:
			a = drawn(one, kinds[0], finishes, paints[0], way, middle, size, pixel)
			b = drawn(two, kinds[1], finishes, paints[1], way, middle, size, pixel)
			seen = a[0] >= 0
			total += int(seen.sum())
			# whatever a pixel of the one shows, one of the nine round it in the other shows too
			finish = moved = turned = tinted = np.zeros(seen.shape, bool)
			for kind, depth, normal, colour in zip(nearby(b[0]), nearby(b[1]), nearby(b[2]), nearby(b[4])):
				same = kind == a[0]
				with np.errstate(invalid="ignore"):
					close = same & (np.abs(depth - a[1]) < MOVED + pixel)
				finish, moved, turned = finish | same, moved | close, turned | close & ((normal * a[2]).sum(-1) > np.cos(np.radians(TURNED)))
				tinted = tinted | close & (np.abs(colour - a[4]).max(-1) < TINT)
			extra = b[0] >= 0     # and the other way about, for what only the simpler one shows
			for kind in nearby(a[0]):
				extra &= kind != b[0]
			for what, wrong, (names, faced) in (("another finish", seen & ~finish, (one[3], a[3])), ("moved", seen & finish & ~moved, (one[3], a[3])), ("shaded otherwise", seen & moved & ~turned, (one[3], a[3])),
				("another colour", seen & moved & ~tinted, (one[3], a[3])), ("shows only after", extra, (two[3], b[3]))):
				# a lone pixel is an edge's; two by two of them are not
				block = wrong & np.roll(wrong, 1, 0) & np.roll(wrong, 1, 1) & np.roll(wrong, (1, 1), (0, 1))
				for k in np.unique(faced[block]):
					key, count = (what, *names[k]), int((faced[block] == k).sum())
					found[key] = found.get(key, 0) + count
					if count > spots.get(key, (0,))[0]:
						spots[key] = count, pose, way, np.round((two if what == "shows only after" else one)[0][k].mean(0), 3).tolist()
	print(f"{total} pixels of {pixel * 1000:g} mm compared")
	for key, count in sorted(found.items(), key=lambda kv: -kv[1]):
		n, pose, way, at = spots[key]
		print(f"  {key[0]}: {key[1]}:{key[2]}: {count} pixels, {count / total * 1e6:.1f} in a million; most {n} on one face, {pose}, from {way[0]} degrees round, {way[1]} up, about {at}")


if __name__ == "__main__":
	main()
