# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds a build in fewer faces to the whole one (build.py --whole): both are drawn from all round, at rest, with everything
# that opens open, with its stores and with its wings torn, and compared a pixel at a time: another finish showing (a skin
# lifted through a seam or a screw's head), a surface moved, or one shaded another way (a sliver folded out of it). An edge
# may move a pixel. Another colour is judged from the painted sheets, so a mark finer than a texel can differ by where it
# falls on them. After the Rafale's.
#
# usage: python3 -B same.py WHOLE.glb FEWER.glb POINTS.json [--plus] [--pixel 0.005] [--view K/N] [--rest]     (some of the views, to run them side by side)
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import unseen  # noqa: E402

OPEN = unseen.STANDS | unseen.AWAY | unseen.OPEN
POSES = {"rest": ({}, False), "open": (OPEN, False), "stores": ({"stores": 1.0} | unseen.BACK, False), "torn": ({}, True)}
WAYS = [(a + 11, e) for e in (-80, -35, -8, 12, 40, 75) for a in range(0, 360, 60)]
MOVED, TURNED, TINT = 0.002, 12.0, 60     # metres, degrees and steps of 255 a surface may differ by and look the same


def painted(path):
	# Each finish's painted sheet, or its one colour
	data = Path(path).read_bytes()
	size = struct.unpack_from("<I", data, 12)[0]
	d, binary, out = json.loads(data[20 : 20 + size]), data[28 + size :], {}
	for m in d["materials"]:
		paint = m.get("pbrMetallicRoughness", {})
		if "baseColorTexture" in paint:
			view = d["bufferViews"][d["images"][d["textures"][paint["baseColorTexture"]["index"]]["source"]]["bufferView"]]
			at = view.get("byteOffset", 0)
			out[m["name"]] = np.asarray(Image.open(io.BytesIO(binary[at : at + view["byteLength"]])).convert("RGB"))
		else:
			out[m["name"]] = (np.clip(np.array(paint.get("baseColorFactor", [1, 1, 1, 1])[:3]), 0, 1) ** (1 / 2.2) * 255).astype(np.uint8).reshape(1, 1, 3)
	return out


def faces(built, drives, torn):
	# Every triangle as it stands: its corners, their normals, their places on its sheet, and its node and finish
	places, ways, flat, names, model = [], [], [], [], built.model
	rest, posed = model.parts(None), model.parts(check.verify.pose(built.joints, drives))
	gone = unseen.chained({n["name"]: {"parent": model.nodes[n["parent"]]["name"] if n.get("parent") is not None else None} for n in model.nodes}, built.document["points"]["sheds"].values()) if torn else ()
	for node in model.nodes:
		name = node["name"]
		if name in gone or not len(posed.get(name, ())):
			continue
		before, after = rest[name].reshape(-1, 3), posed[name].reshape(-1, 3)
		u, _, v = np.linalg.svd(np.linalg.lstsq(before - before.mean(0), after - after.mean(0), rcond=None)[0])      # the node's turn
		mesh = node["mesh"]
		normals, uvs = (np.concatenate([q if q is not None else np.zeros((len(p), 3, w)) for q, (p, _) in zip(lot[mesh], model.meshes[mesh])]) for lot, w in ((model.normals, 3), (model.uvs, 2)))
		places.append(posed[name])
		ways.append(normals @ (u @ v))
		flat.append(uvs)
		names += [(name, m) for p, m in model.meshes[mesh] for _ in range(len(p))]
	return np.concatenate(places), np.concatenate(ways), np.concatenate(flat), names


def nearest(q, depth, wide, high, most=6_000_000):
	# Which triangle each pixel of a level view meets first, -1 for none: corners (n, 3, 2) in pixels, their depths (n, 3)
	low = np.maximum(np.ceil(q.min(1)), 0).astype(int)
	size = np.minimum(np.floor(q.max(1)), [wide - 1, high - 1]).astype(int) - low + 1
	a, b, c = q[:, 0], q[:, 1], q[:, 2]
	area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
	chosen = np.flatnonzero((size > 0).all(1) & (np.abs(area) > 1e-9))
	count = size[chosen].prod(1)
	total = np.cumsum(count)
	near, which, at = np.full(wide * high, np.inf, np.float32), np.full(wide * high, -1), 0
	while at < len(chosen):
		to = max(np.searchsorted(total, (total[at - 1] if at else 0) + most, "right"), at + 1)
		some, m = chosen[at:to], count[at:to]
		at = to
		j = np.repeat(some, m)
		k = np.arange(m.sum()) - np.repeat(np.cumsum(m) - m, m)
		x, y = low[j, 0] + k % size[j, 0], low[j, 1] + k // size[j, 0]
		u = ((b[j, 0] - x) * (c[j, 1] - y) - (b[j, 1] - y) * (c[j, 0] - x)) / area[j]
		v = ((c[j, 0] - x) * (a[j, 1] - y) - (c[j, 1] - y) * (a[j, 0] - x)) / area[j]
		on = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
		j, u, v, place = j[on], u[on], v[on], (y * wide + x)[on]
		z = u * depth[j, 0] + v * depth[j, 1] + (1 - u - v) * depth[j, 2]
		order = np.lexsort((z, place))
		place, z, j = place[order], z[order], j[order]
		first = np.r_[True, place[1:] != place[:-1]] if len(place) else np.zeros(0, bool)
		place, z, j = place[first], z[first], j[first]
		better = z < near[place]
		near[place[better]], which[place[better]] = z[better], j[better]
	return which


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
	which = nearest(q[some].astype(np.float32), deep[some].astype(np.float32), size, size)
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
	document = json.loads(Path(args[2]).read_text())
	before, after = (check.Built(path, document, "--plus" in args) for path in args[:2])
	paints, total, found, spots = [painted(path) for path in args[:2]], 0, {}, {}
	for pose, (drives, torn) in {"rest": ({}, False)}.items() if "--rest" in args else POSES.items():
		one, two = faces(before, drives, torn), faces(after, drives, torn)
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
