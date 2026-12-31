# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds a build in fewer faces to the whole one (build.py --whole): both are drawn from all round, at rest, with everything
# that opens open, with its stores and with its wings torn, and compared a pixel at a time: another finish showing (a skin
# lifted through a seam or a screw's head), a surface moved, or one shaded another way (a sliver folded out of it). An edge
# may move a pixel, and a surface that and 2 mm more: how far each place moved is thin.py's to hold. Another colour is
# judged from the painted sheets, so a mark finer than a texel can differ by where it falls on them. After the Rafale's.
#
# usage: python3 -B same.py WHOLE.glb FEWER.glb POINTS.json [--pixel 0.005] [--view K/N] [--rest]     (some of the views, to run them side by side)
#        python3 -B same.py MODEL.glb POINTS.json --backs [--pixel 0.005] [--view K/N]      what shows a back the engine does not draw
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "verify")]
import check  # noqa: E402
import rig  # noqa: E402
import unseen  # noqa: E402

POSES = {
	"rest": ({}, ()), "open": (unseen.STANDS | unseen.AWAY | unseen.BAYS | unseen.SMALL | {"canopy": 1, "nozzle": 1}, ()),
	"stores": ({"stores": 1} | unseen.BACK | unseen.BAYS | unseen.RAILS, ()), "torn": ({}, unseen.OUTER), "loaded": ({"load": 9.0, "stores": 1}, ()),
}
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
		flex = [self.array(p["targets"][0]["POSITION"]) for p in pieces if p.get("targets")]
		return points, (np.vstack(flex).astype(float) if flex else None)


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
				turn = rig.turning(j["axis"], value(j))
			elif j and j["motion"] == "slide":
				shift = shift + np.array(j["axis"]) / np.linalg.norm(j["axis"]) * value(j)
			elif j and j["motion"] == "bend":
				keys = np.array(j["keys"], float)
				g = drives.get(j["drive"], 0.0)
				turn = rig.turning(j["axis"], np.interp(g, keys[:, 0], keys[:, 1]))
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
		points, flex = glb.mesh(name)
		if points is None or hidden(name):
			continue
		morphs = (joints.get(name) or {}).get("morphs")
		if morphs and flex is not None:
			points = points + flex * np.interp(drives.get("load", 0.0), *np.array(morphs["flex"]["keys"], float).T)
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


def faces(glb, joints, drives, gone):
	# Every triangle as it stands: its corners, their normals, their places on its sheet, and its node and finish
	places, ways, flat, names = [], [], [], []
	posed = world(glb, joints, drives)
	load = lambda name: np.interp(drives.get("load", 0.0), *np.array(joints[name]["morphs"]["flex"]["keys"], float).T) if (joints.get(name) or {}).get("morphs") else 0.0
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
			dressed = lambda key, wide: glb.array(piece["attributes"][key]).astype(float) if key in piece["attributes"] else np.zeros((len(points), wide))     # plain.py's has neither
			shade = dressed("NORMAL", 3)
			if "NORMAL" in piece.get("targets", [{}])[0]:
				shade = shade + load(name) * glb.array(piece["targets"][0]["NORMAL"])
			ways.append((shade @ turn)[index])
			flat.append(dressed("TEXCOORD_0", 2)[index])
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
	which = check.shown(q[some] + 0.5, -deep[some], size, size)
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


def backs(model, points, pixel, step, of):
	# What shows its back from all round, where the engine draws nothing: a face turned the wrong way, or a room left open
	glb, joints = Glb(model), json.loads(Path(points).read_text())["joints"]
	both = {m["name"] for m in glb.document["materials"] if m.get("doubleSided")}
	total, found, spots = 0, {}, {}
	for pose, (drives, gone) in POSES.items():
		p, _, _, names = faces(glb, joints, drives, gone)
		solid = np.array([not m.startswith("glass") for _, m in names])
		p, names = p[solid], [n for n, k in zip(names, solid) if k]
		single = np.array([m not in both for _, m in names])
		middle = (p.min((0, 1)) + p.max((0, 1))) / 2
		size = int(2 * np.linalg.norm(p.reshape(-1, 3) - middle, axis=1).max() / pixel) + 4
		for way in WAYS[step::of]:
			a, e = np.radians(way)
			eye = np.array([np.cos(a) * np.cos(e), np.sin(e), np.sin(a) * np.cos(e)])
			right = np.cross([0, 1.0, 0], eye)
			right /= np.linalg.norm(right)
			q = np.stack([(p - middle) @ right, -((p - middle) @ np.cross(eye, right))], 2) / pixel + size / 2
			which = check.shown(q + 0.5, (p - middle) @ eye, size, size).reshape(size, size)
			wrong = single & (np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) @ eye < 0)
			on = (which >= 0) & wrong[which]
			total += int((which >= 0).sum())
			block = on & np.roll(on, 1, 0) & np.roll(on, 1, 1) & np.roll(on, (1, 1), (0, 1))     # as above
			for k, count in zip(*np.unique(which[block], return_counts=True)):
				found[names[k]] = found.get(names[k], 0) + int(count)
				spots.setdefault(names[k], []).append((int(count), pose, way, np.round(p[k].mean(0), 3).tolist()))
	print(f"{total} pixels of {pixel * 1000:g} mm looked at")
	for key, count in sorted(found.items(), key=lambda kv: -kv[1]):
		print(f"  back: {key[0]}:{key[1]}: {count} pixels")
		for n, pose, way, at in sorted(spots[key], reverse=True)[:4]:
			print(f"    {n} on one face, {pose}, from {way[0]} degrees round, {way[1]} up, about {at}")


def main():
	args = sys.argv[1:]
	option = lambda name, default: args[args.index(name) + 1] if name in args else default
	pixel = float(option("--pixel", 0.005))
	step, of = (int(x) for x in option("--view", "0/1").split("/"))
	if "--backs" in args:
		return backs(args[0], args[1], pixel, step, of)
	before, after, joints = Glb(args[0]), Glb(args[1]), json.loads(Path(args[2]).read_text())["joints"]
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
