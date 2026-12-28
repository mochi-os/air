# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds a build in fewer faces to the whole one (build.py --whole): both are drawn from all round, at rest, with its gear,
# surfaces and reversers out, with its boom down, and in pieces, and compared a pixel at a time: another finish showing (a skin
# lifted through a seam or a rivet's head), a surface moved, or one shaded another way (a sliver folded out of it). An edge
# may move a pixel, and a surface that and 2 mm more: how far each place moved is thin.py's to hold. Another colour is
# judged from the painted sheets, so a mark finer than a texel can differ by where it falls on them. After the F-22's.
#
# The drogue has no joints of its own and comes closer: --pose rest --pixel 0.0005 --moved 0.0004.
#
# usage: python3 -B same.py WHOLE.glb FEWER.glb POINTS.json [--pixel 0.01] [--moved 0.002] [--view K/N] [--pose NAME]     (some of the views, to run them side by side)
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import unseen  # noqa: E402

POSES = {     # its drives, and whether it is in pieces
	"rest": (unseen.STOWED, False), "down": (unseen.STANDS | unseen.AWAY | {"gear.doors": 1.0}, False), "boom": (unseen.LOWERED | unseen.BACK, False), "pieces": ({"boom.pitch": 0.3}, True),
	"loaded": ({"load": 2.5}, False),
}
WINDOW = 2000     # pixels across what is drawn at a time
KINDS = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
WAYS = [(a + 11, e) for e in (-80, -35, -8, 12, 40, 75) for a in range(0, 360, 60)]
MOVED, TURNED, TINT = 0.002, 12.0, 60     # metres, degrees and steps of 255 a surface may differ by and look the same


class Glb:
	def __init__(self, path):
		data = Path(path).read_bytes()
		size = struct.unpack_from("<I", data, 12)[0]
		self.document = json.loads(data[20 : 20 + size])
		self.binary = data[28 + size :]
		self.nodes = {n["name"]: n for n in self.document["nodes"]}
		self.parent = {self.document["nodes"][c]["name"]: n["name"] for n in self.document["nodes"] for c in n.get("children", [])}

	def array(self, index):
		a = self.document["accessors"][index]
		kind, wide = KINDS[a["componentType"]], WIDE[a["type"]]

		def read(place, kind, count, wide):
			view = self.document["bufferViews"][place["bufferView"]]
			return np.frombuffer(self.binary, kind, count * wide, view.get("byteOffset", 0) + place.get("byteOffset", 0)).reshape(count, wide)

		out = read(a, kind, a["count"], wide) if "bufferView" in a else np.zeros((a["count"], wide), kind)
		if "sparse" in a:     # as the exporter writes a shape key that moves few of its vertices
			few = a["sparse"]
			out = out.copy()
			out[read(few["indices"], KINDS[few["indices"]["componentType"]], few["count"], 1)[:, 0]] = read(few["values"], kind, few["count"], wide)
		return out

	def mesh(self, name):
		node = self.nodes[name]
		if "mesh" not in node:
			return None, None
		pieces = self.document["meshes"][node["mesh"]]["primitives"]
		points = np.vstack([self.array(p["attributes"]["POSITION"]) for p in pieces]).astype(float)
		names = self.document["meshes"][node["mesh"]].get("extras", {}).get("targetNames", [])
		return points, {key: np.vstack([self.array(p["targets"][k]["POSITION"]) for p in pieces]).astype(float) for k, key in enumerate(names)}


def unit(v):
	return np.array(v, float) / np.linalg.norm(v)


def shapes(joints, name, drives):
	# How far each of a node's shape keys stands in: {key: its weight}
	keys = lambda m: np.array(m["keys"], float).T
	return {k: np.interp(drives.get(m["drive"], 0.0), *keys(m)) for k, m in ((joints.get(name) or {}).get("morphs") or {}).items()}


def world(glb, joints, drives):
	# {node: its vertices in the engine's frame, posed as game/joints.ts does}; what a joint hides is left out, with all it carries
	value = lambda j: float(np.interp(drives.get(j["drive"], 0.0), *np.array(j["keys"], float)[:, :2].T))
	found = {}

	def stand(name):
		if name not in found:
			node, j = glb.nodes[name], joints.get(name)
			turn, shift = np.eye(3), np.array(node.get("translation", (0, 0, 0)), float)
			if node.get("rotation") and np.abs(np.array(node["rotation"]) - [0, 0, 0, 1]).max() > 1e-6:
				raise ValueError(f"{name} does not rest square")
			if j and j["motion"] == "rotate":
				turn = unseen.turned(unit(j["axis"]), value(j))
			elif j and j["motion"] == "slide":
				shift = shift + unit(j["axis"]) * value(j)
			elif j and j["motion"] == "bend":
				keys = np.array(j["keys"], float)
				g = drives.get(j["drive"], 0.0)
				turn = unseen.turned(unit(j["axis"]), np.interp(g, keys[:, 0], keys[:, 1]))
				shift = shift + np.array(j["direction"]) * np.interp(g, keys[:, 0], keys[:, 2])
			if name in glb.parent:
				t, s = stand(glb.parent[name])
				turn, shift = t @ turn, t @ shift + s
			found[name] = turn, shift
		return found[name]

	def hidden(name):
		j = joints.get(name)
		return bool(j and j["motion"] == "show" and value(j) < 0.5) or name in glb.parent and hidden(glb.parent[name])

	out = {}
	for name in glb.nodes:
		points, keys = glb.mesh(name)
		if points is None or hidden(name):
			continue
		for key, weight in shapes(joints, name, drives).items():
			points = points + keys[key] * weight
		turn, shift = stand(name)
		out[name] = points @ turn.T + shift
	return out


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


def faces(glb, joints, drives, sheds):
	# Every triangle as it stands: its corners, their normals, their places on its sheet, and its node and finish
	places, ways, flat, names = [], [], [], []
	# (sheds: the nodes that come away, each then set down apart from the rest)
	posed = world(glb, joints, drives)
	roots = {node: k + 1 for k, node in enumerate(sheds)}

	def piece(name):
		return roots[name] if name in roots else piece(glb.parent[name]) if name in glb.parent else 0
	# each node's turn, from where three far points go
	for name, points in posed.items():
		rest, keys = glb.mesh(name)
		stands = shapes(joints, name, drives)
		turn = np.linalg.lstsq(rest - rest.mean(0), points - points.mean(0), rcond=None)[0] if len(rest) > 3 else np.eye(3)
		u, _, v = np.linalg.svd(turn)
		turn, start = u @ v, 0
		points = points + [0, 0, 40.0 * piece(name)]
		for sort in glb.document["meshes"][glb.nodes[name]["mesh"]]["primitives"]:
			index = glb.array(sort["indices"])[:, 0].astype(int).reshape(-1, 3)
			places.append(points[index + start])
			dressed = lambda key, wide: glb.array(sort["attributes"][key]).astype(float) if key in sort["attributes"] else np.zeros((len(points), wide))     # plain.py's has neither
			shade = dressed("NORMAL", 3)
			for key, to in zip(keys, sort.get("targets", [])):
				if "NORMAL" in to:
					shade = shade + stands.get(key, 0.0) * glb.array(to["NORMAL"])
			ways.append((shade @ turn)[index])
			flat.append(dressed("TEXCOORD_0", 2)[index])
			names += [(name, glb.document["materials"][sort["material"]]["name"])] * len(index)
			start += glb.document["accessors"][sort["attributes"]["POSITION"]]["count"]
	return np.concatenate(places), np.concatenate(ways), np.concatenate(flat), names


def shown(flat, near, size):
	# The triangle each pixel of a window shows, -1 for none: flat (n, 3, 2) in its pixels, near (n, 3) larger nearer
	a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
	double = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
	low, high = np.clip(np.ceil(flat.min(1) - 0.5), 0, size).astype(int), np.clip(np.floor(flat.max(1) - 0.5) + 1, 0, size).astype(int)
	span = np.maximum(high - low, 0)
	kept = np.flatnonzero((np.abs(double) > 1e-9) & (span.prod(1) > 0))
	best, which = np.full(size * size, -np.inf), np.full(size * size, -1)
	total, at = np.cumsum(span[kept].prod(1)), 0
	while at < len(kept):     # a few million pixels at a time
		to = max(int(np.searchsorted(total, (total[at - 1] if at else 0) + 4_000_000, "right")), at + 1)
		some = kept[at:to]
		many = span[some].prod(1)
		t = np.repeat(some, many)
		k = np.arange(len(t)) - np.repeat(np.cumsum(many) - many, many)
		x, y = low[t, 0] + k % span[t, 0], low[t, 1] + k // span[t, 0]
		p, q, r = (flat[t, i] for i in range(3))
		u = ((q[:, 0] - x - 0.5) * (r[:, 1] - y - 0.5) - (q[:, 1] - y - 0.5) * (r[:, 0] - x - 0.5)) / double[t]
		v = ((r[:, 0] - x - 0.5) * (p[:, 1] - y - 0.5) - (r[:, 1] - y - 0.5) * (p[:, 0] - x - 0.5)) / double[t]
		on = (u >= 0) & (v >= 0) & (u + v <= 1)
		t, u, v, place = t[on], u[on], v[on], (y * size + x)[on]
		z = u * near[t, 0] + v * near[t, 1] + (1 - u - v) * near[t, 2]
		order = np.lexsort((z, place))
		t, z, place = t[order], z[order], place[order]
		last = np.r_[place[1:] != place[:-1], True] if len(place) else np.zeros(0, bool)
		t, z, place = t[last], z[last], place[last]
		better = z > best[place]
		best[place[better]], which[place[better]] = z[better], t[better]
		at = to
	return which


def looked(side, both, way, middle, pixel):
	# The triangles of a side the engine draws from one way, far off: (their numbers, their corners in pixels, how far off each lies). both: those it
	# draws from behind as well
	p = side[0]
	a, e = np.radians(way)
	eye = np.array([np.cos(a) * np.cos(e), np.sin(e), np.sin(a) * np.cos(e)])
	right = unit(np.cross([0, 1.0, 0], eye))
	faced = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) @ eye
	front = np.flatnonzero((faced > 0) | both & (faced < 0))
	off = p[front] - middle
	return front, np.stack([off @ right, -(off @ np.cross(eye, right))], 2) / pixel, -(off @ eye)


def drawn(side, kind, finishes, paint, view, corner, size):
	# What each pixel of a window shows: its finish, how far off it lies, its normal, its face, its colour
	_, ways, flat, _ = side
	some, q, deep = view
	near = ((q.max(1) > corner) & (q.min(1) < corner + size)).all(1)
	some, q, deep = some[near], q[near] - corner, deep[near]
	which = shown(q, -deep, size)
	hit = which >= 0
	y, x = np.divmod(np.flatnonzero(hit), size)
	i = which[hit]
	x, y, (A, B, C) = x + 0.5, y + 0.5, (q[i, k] for k in range(3))
	area = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
	u = ((B[:, 0] - x) * (C[:, 1] - y) - (B[:, 1] - y) * (C[:, 0] - x)) / area
	v = ((C[:, 0] - x) * (A[:, 1] - y) - (C[:, 1] - y) * (A[:, 0] - x)) / area
	share = np.clip(np.stack([u, v, 1 - u - v], 1), 0, 1)
	depth, normal, colour = np.full(size * size, np.inf), np.zeros((size * size, 3), np.float32), np.zeros((size * size, 3), np.int16)
	depth[hit] = (deep[i] * share).sum(1)
	i = some[i]
	which[hit] = i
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


def compared(one, two, finishes, sheer, paints, pixel, within, ways, pose, found, spots):
	# Two sides, as faces() gives them, looked at from each way: what differs goes into found, {(what, node, finish): pixels}, and where it shows most into spots
	total = 0
	kinds = [np.array([finishes.index(m) for _, m in side[3]] + [-1]) for side in (one, two)]
	both = [np.array([m in sheer for _, m in side[3]]) for side in (one, two)]
	corners = one[0].reshape(-1, 3)
	middle = (corners.min(0) + corners.max(0)) / 2
	windows = [(way, view, x, y) for way in ways for view in [[looked(side, thin, way, middle, pixel) for side, thin in zip((one, two), both)]] for low, high in [(view[0][1].min((0, 1)) - 4, view[0][1].max((0, 1)) + 4)]
		for x in np.arange(low[0], high[0], WINDOW - 4) for y in np.arange(low[1], high[1], WINDOW - 4)]
	for way, view, x, y in windows:
		a = drawn(one, kinds[0], finishes, paints[0], view[0], np.array([x, y]), WINDOW)
		b = drawn(two, kinds[1], finishes, paints[1], view[1], np.array([x, y]), WINDOW)
		if not ((a[0] >= 0) | (b[0] >= 0)).any():
			continue
		seen = a[0] >= 0
		total += int(seen.sum())
		# whatever a pixel of the one shows, one of the nine round it in the other shows too
		finish = moved = turned = tinted = np.zeros(seen.shape, bool)
		for kind, depth, normal, colour in zip(nearby(b[0]), nearby(b[1]), nearby(b[2]), nearby(b[4])):
			same = kind == a[0]
			with np.errstate(invalid="ignore"):
				close = same & (np.abs(depth - a[1]) < within + pixel)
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
	return total


def told(total, pixel, found, spots):
	print(f"{total} pixels of {pixel * 1000:g} mm compared")
	for key, count in sorted(found.items(), key=lambda kv: -kv[1]):
		n, pose, way, at = spots[key]
		print(f"  {key[0]}: {key[1]}:{key[2]}: {count} pixels, {count / total * 1e6:.1f} in a million; most {n} on one face, {pose}, from {way[0]} degrees round, {way[1]} up, about {at}")


def main():
	args = sys.argv[1:]
	option = lambda name, default: args[args.index(name) + 1] if name in args else default
	pixel, poses = float(option("--pixel", 0.01)), option("--pose", None)
	step, of = (int(x) for x in option("--view", "0/1").split("/"))
	within = float(option("--moved", MOVED))
	before, after, document = Glb(args[0]), Glb(args[1]), json.loads(Path(args[2]).read_text())
	joints, sheds = document["joints"], list(document["points"].get("sheds", {}).values())
	sheer = {m["name"] for glb in (before, after) for m in glb.document["materials"] if m.get("doubleSided")}
	paints, total, found, spots = [painted(before), painted(after)], 0, {}, {}
	for pose, (drives, broken) in POSES.items():
		if poses and pose not in poses.split(","):
			continue
		one, two = (faces(glb, joints, drives, sheds if broken else ()) for glb in (before, after))
		finishes = sorted({m for _, m in one[3] + two[3]})
		total += compared(one, two, finishes, sheer, paints, pixel, within, WAYS[step::of], pose, found, spots)
	told(total, pixel, found, spots)


if __name__ == "__main__":
	main()
