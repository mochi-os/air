# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Checks a built Rafale (build.py) as the engine reads it: every node is where
# the points file's joints expect it, every drive moves the drawn parts as the
# scripts pose them, its points lie where the shape has them, both sides
# mirror, and no part is seen from behind. numpy only.
#
# usage: python3 check.py MODEL.glb MODEL.json
import json
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent)]
import build  # noqa: E402
import exterior  # noqa: E402
import rig  # noqa: E402

KINDS = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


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


def shaded(glb, joints, load=9.0):
	# How far each bending part's shading is from its rest's turned as its own faces have turned, degrees: {node: the most}
	unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
	out = {}
	for name, joint in joints.items():
		if not joint.get("morphs") or "mesh" not in glb.nodes.get(name, {}):
			continue
		g = np.interp(load, *np.array(joint["morphs"]["flex"]["keys"], float).T)
		for piece in glb.document["meshes"][glb.nodes[name]["mesh"]]["primitives"]:
			index, target = glb.array(piece["indices"])[:, 0].astype(int).reshape(-1, 3), piece["targets"][0]
			rest, normal = (glb.array(piece["attributes"][k]).astype(float) for k in ("POSITION", "NORMAL"))
			drawn = unit(normal + g * glb.array(target["NORMAL"])) if "NORMAL" in target else normal
			before, after = (np.cross(p[index[:, 1]] - p[index[:, 0]], p[index[:, 2]] - p[index[:, 0]]) for p in (rest, rest + g * glb.array(target["POSITION"])))
			edge = np.linalg.norm(rest[index] - rest[np.roll(index, 1, 1)], axis=2).max(1)
			broad = np.linalg.norm(before, axis=1) / edge > np.maximum(0.003, 0.6 * edge ** 2)     # metres; a sliver's own turn is noise, a long narrow one's the bend's curve along it
			before, after = unit(before)[:, None], unit(after)[:, None]
			axis, own = np.cross(before, after), unit(normal[index])
			held = own + np.cross(axis, own) + np.cross(axis, np.cross(axis, own)) / (1 + (before * after).sum(-1, keepdims=True))
			flat = broad[:, None] & ((own * before).sum(-1) > np.cos(np.radians(5)))
			if flat.any():
				out[name] = max(out.get(name, 0.0), float(np.degrees(np.arccos(np.clip((held * drawn[index]).sum(-1)[flat], -1, 1))).max()))
	return out


AROUND = [(20, -40), (70, -15), (110, -60), (160, -15), (200, -40), (250, -15), (290, -60), (340, -15), (20, 30), (110, 30), (200, 30), (290, 30)]     # degrees round from ahead, and up
PIXEL = 0.010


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


def behind(glb, posed):
	# The engine draws no face from behind, so where one is the first thing seen the model has a hole: [(square metres, node, material, where, view)]
	corners, owner = [], []
	for name, points in posed.items():
		start = 0
		for piece in glb.document["meshes"][glb.nodes[name]["mesh"]]["primitives"]:
			material = glb.document["materials"][piece["material"]]
			index = glb.array(piece["indices"])[:, 0].astype(int).reshape(-1, 3) + start
			start += glb.document["accessors"][piece["attributes"]["POSITION"]]["count"]
			if "glass" not in material["name"] and not material.get("doubleSided"):
				corners.append(points[index])
				owner += [(name, material["name"])] * len(index)
	p = np.concatenate(corners).astype(np.float32)
	normal = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
	normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
	middle, found = p.mean(1), {}
	for azimuth, rise in AROUND:
		a, e = np.radians([azimuth, rise])
		eye = np.array([np.cos(a) * np.cos(e), np.sin(e), np.sin(a) * np.cos(e)])
		right = np.cross([0, 1.0, 0], eye)
		right /= np.linalg.norm(right)
		q = np.stack([p @ right, -(p @ np.cross(eye, right))], 2) / PIXEL
		q -= q.min((0, 1))
		wide, high = np.ceil(q.max((0, 1))).astype(int) + 1
		which = nearest(q, -(p @ eye), wide, high)
		seen, count = np.unique(which[which >= 0], return_counts=True)
		view = {}
		for j, n in zip(seen, count):
			if normal[j] @ eye < -0.02:
				key = (*owner[j], *np.round(middle[j] / 0.5).astype(int))
				view[key] = view.get(key, 0) + n
		for key, n in view.items():
			found[key] = max(found.get(key, (0, None)), (n * PIXEL ** 2, (azimuth, rise)))
	return sorted(((area, *key[:2], tuple(float(k) / 2 for k in key[2:]), view) for key, (area, view) in found.items()), reverse=True)


def matched(points, shape, cell=0.001):
	# The nearest of a shape's corners to each point, and how far off the worst of them is (as good as infinite past a cell)
	far, index = np.full(len(points), np.inf), np.zeros(len(points), int)
	key = lambda q: (q + 100_000) @ np.array([1 << 40, 1 << 20, 1])
	at = np.floor(shape / cell).astype(np.int64)
	order = np.argsort(key(at), kind="stable")
	keys, home = key(at)[order], np.floor(points / cell).astype(np.int64)
	for step in np.stack(np.meshgrid(*[(-1, 0, 1)] * 3, indexing="ij"), -1).reshape(-1, 3):
		wanted = key(home + step)
		first, last = np.searchsorted(keys, wanted), np.searchsorted(keys, wanted, "right")
		for k in range(int((last - first).max(initial=0))):
			some = np.flatnonzero(first + k < last)
			mine = order[first[some] + k]
			d = np.linalg.norm(points[some] - shape[mine], axis=1)
			better = d < far[some]
			far[some[better]], index[some[better]] = d[better], mine[better]
	return index, float(far.max(initial=0))


def outside(vitals, frame):
	# What stands out through the skin of the parts a round finds inside (the legs apart, which hang below it)
	import airframe as A
	from PIL import Image, ImageDraw
	failed, masks = [], {}

	def held(s, y, z):
		y = abs(y)
		if y > 1300 and A.LEADING(np.array(y))[0] < s < A.TRAILING(np.array(y))[0]:
			share = np.array((s - A.LEADING(np.array(y))[0]) / (A.TRAILING(np.array(y))[0] - A.LEADING(np.array(y))[0]))
			if A.wing(np.array(y), share, -1)[2] < z < A.wing(np.array(y), share, 1)[2]:
				return True
		k = round(s / 50) * 50.0
		if k not in masks:     # the body's section there, a pixel to 4 mm
			top, (up, low) = A.spine(np.array([k]), 80)[0], (v[0] for v in A.aft(np.array([k])))
			ring = np.vstack([top, up, low])[:, 1:]
			im = Image.new("1", (500, 500))
			ImageDraw.Draw(im).polygon([((q[0] + 40) / 4, (q[1] + 700) / 4) for q in [*ring, (-30, ring[-1, 1]), (-30, ring[0, 1])]], fill=1)
			masks[k] = np.array(im)
		return bool(masks[k][int(np.clip((z + 700) / 4, 0, 499)), int(np.clip((y + 40) / 4, 0, 499))])

	for kind in ("engines", "tanks", "belts"):
		if not vitals[kind]:
			failed.append(f"vitals: no {kind}")
		for v in vitals[kind]:
			a, b = (np.array([-q[0], q[2], q[1]]) * 1000 + frame.origin for q in (v["a"], v["b"]))
			along = (b - a) / np.linalg.norm(b - a)
			one = np.cross(along, [0, 0, 1.0])
			one /= np.linalg.norm(one)
			two = np.cross(along, one)
			out = sum(not held(*(a + (b - a) * t + v["radius"] * 1000 * (one * np.cos(k) + two * np.sin(k)))) for t in np.linspace(0, 1, 9) for k in np.linspace(0, 2 * np.pi, 16, endpoint=False))
			if out:
				failed.append(f"vitals: {kind} {v['index']} stands out of the skin at {out} of 144 places")
	return failed


def bores(glb, joints, at, radius=0.015):
	# What the gun's rounds would fly through: [node], along straight lines ahead from the middle and rim of its mouth, at rest and with the canard hard over
	struck = set()
	for turned in (0.0, -0.5, 0.5):
		for name, points in world(glb, joints, {"canard.right": turned}).items():
			start = 0
			for piece in glb.document["meshes"][glb.nodes[name]["mesh"]]["primitives"]:
				index = glb.array(piece["indices"])[:, 0].astype(int).reshape(-1, 3) + start
				start += glb.document["accessors"][piece["attributes"]["POSITION"]]["count"]
				t = points[index]
				t = t[t[..., 0].max(1) > at[0] + 0.001]
				a, b, c = (t[:, k, 1:] - at[1:] for k in range(3))
				for q in [(0.0, 0.0), *((radius * np.sin(k), radius * np.cos(k)) for k in np.linspace(0, 2 * np.pi, 16, endpoint=False))]:
					cross = lambda u, v: (u[:, 0] - q[0]) * (v[:, 1] - q[1]) - (u[:, 1] - q[1]) * (v[:, 0] - q[0])
					w = np.stack([cross(b, c), cross(c, a), cross(a, b)], 1)
					whole = w.sum(1)
					inside = (np.abs(whole) > 1e-12) & ((w >= 0).all(1) | (w <= 0).all(1))
					if ((w[inside] / whole[inside, None] * t[inside, :, 0]).sum(1) > at[0] + 0.001).any():
						struck.add(name)
	return sorted(struck)


def floors(glb):
	# How much of the sky's light the painted sheet leaves each pylon's floor, 0 to 1: it is bare once what hung there has gone
	import io
	from PIL import Image
	out, pictures = {}, {}
	document, data = glb.document, glb.binary
	for node in document["nodes"]:
		if not node.get("name", "").startswith("pylon_"):
			continue
		light = area = 0.0
		for part in document["meshes"][node["mesh"]]["primitives"]:
			texture = document["materials"][part["material"]].get("occlusionTexture")
			if not texture:     # a draft's flat colour
				continue
			source = document["textures"][texture["index"]]["source"]
			if source not in pictures:
				view = document["bufferViews"][document["images"][source]["bufferView"]]
				pictures[source] = np.asarray(Image.open(io.BytesIO(data[view.get("byteOffset", 0) :][: view["byteLength"]])).convert("RGB"))[..., 0]
			sheet = pictures[source]
			rows = glb.array(part["indices"]).reshape(-1, 3).astype(int)
			points, at = glb.array(part["attributes"]["POSITION"])[rows], glb.array(part["attributes"]["TEXCOORD_0"])[rows].mean(1)
			across = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
			size = np.linalg.norm(across, axis=1)
			down = across[:, 1] < -0.95 * size
			column, row = (np.clip((at[down] * sheet.shape[::-1]).astype(int), 0, np.array(sheet.shape[::-1]) - 1)).T
			light, area = light + float((sheet[row, column] / 255 * size[down]).sum()), area + float(size[down].sum())
		if area:
			out[node["name"]] = light / area
	return out


def main():
	glb, document = Glb(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
	joints, failed = document["joints"], []
	frame = build.Frame(exterior.assemble())
	engine = lambda p: (np.asarray(p, float) - frame.origin) @ np.array([[-1, 0, 0], [0, 0, 1], [0, 1, 0]], float) / 1000
	for name in joints:
		if name not in glb.nodes:
			failed.append(f"{name} is in the points file and not in the model")
	def apart(a, b, at="points"):     # where two points files differ
		if isinstance(a, dict):
			return [m for k in sorted({*a, *b}) for m in (apart(a[k], b[k], f"{at}.{k}") if k in a and k in b else [f"{at}.{k} is in one only"])]
		return [] if a == b or not isinstance(a, str) and np.shape(a) == np.shape(b) and np.allclose(a, b, atol=1e-4) else [f"{at} is {b}, and {a} on the shape"]

	failed += apart(json.loads(json.dumps(build.points(frame))), document["points"])
	failed += outside(document["points"]["vitals"], frame)
	failed += [f"gun: its rounds fly through {name}" for name in bores(glb, joints, np.array(document["points"]["gun"]["muzzle"]))]
	poses = {"rest": {}, "gear down": {"gear.nose": 1, "gear.main": 1, "gear.doors": 0.5, "oleo.nose": 0.25, "oleo.left": 0.3, "oleo.right": 0.3, "steering": 0.5}, "gear half": {"gear.nose": 0.45, "gear.main": 0.55, "gear.doors": 0.4},
		"surfaces": {"canard.left": 0.3, "canard.right": -0.3, "trailing.left": 0.3, "trailing.right": -0.2, "aileron.left": -0.3, "aileron.right": 0.3, "slat": 0.4, "rudder": 0.4}, "open": {"canopy": 1, "nozzle": 1, "hook": 1}, "stores": {"stores": 1}}
	everything = {j["drive"]: 1.0 for j in joints.values() if j["motion"] == "show"}
	drawn, built, own = world(glb, joints, everything), rig.posed(frame.vertices, frame.joints, everything), {}
	for name, points in drawn.items():     # which of the shape's corners each of the model's is: the faces nobody sees are left out of it, and corners a simpler surface has no need of
		own[name], far = matched(points, engine(built[name])) if name in built else (None, 0.0)
		if far > 0.0001:
			failed.append(f"{name} has a corner {far * 1000:.2f} mm from any on the shape")
	for pose, drives in poses.items():
		built = rig.posed(frame.vertices, frame.joints, drives)
		drawn = world(glb, joints, drives)
		worst = (0.0, None)
		if drawn.keys() != built.keys():
			failed.append(f"{pose}: {sorted(drawn.keys() ^ built.keys())} show in the model or on the shape alone")
		for name, points in drawn.items():
			if name not in built:
				continue
			miss = np.abs(points - engine(built[name])[own[name]]).max()
			worst = max(worst, (float(miss), name))
		print(f"{pose}: the worst part is {worst[0] * 1000:.2f} mm from its pose ({worst[1]})")
		if worst[0] > 0.0005:
			failed.append(f"{pose}: {worst[1]} is off by {worst[0] * 1000:.1f} mm")
	for pose in ("rest", "gear down", "stores"):
		holes = behind(glb, world(glb, joints, poses[pose]))
		print(f"{pose}: seen from behind, square centimetres: " + ", ".join(f"{area * 1e4:.0f} {node} {material} by {where} from {view}" for area, node, material, where, view in holes[:4]))
		failed += [f"{pose}: {area * 1e4:.0f} square centimetres of {node}'s {material} are seen from behind by {where}, from {view}" for area, node, material, where, view in holes if area > 0.004]
	drawn, bent = world(glb, joints, {"stores": 1.0}), world(glb, joints, {"stores": 1.0, "load": 9.0})
	for name in drawn:     # on the wing every part rises with it: what rides it stays on it to 1 mm
		if not np.allclose(drawn[name], bent[name], atol=1e-6):
			lift = bent[name][:, 1] - drawn[name][:, 1]
			want = build.rise(drawn[name][:, 2] * 1000)[0] * 9 / 1000
			print(f"9 g: {name} rises {lift.min() * 1000:.0f} to {lift.max() * 1000:.0f} mm, off the wing's bend by {np.abs(lift - want).max() * 1000:.1f}")
			if np.abs(lift - want).max() > 0.004:
				failed.append(f"9 g: {name} leaves the wing's bend by {np.abs(lift - want).max() * 1000:.1f} mm")
	lit = shaded(glb, joints)
	worst = max(lit, key=lit.get)
	print(f"9 g: the shading of {len(lit)} bending parts, the worst {lit[worst]:.2f} degrees off its bent skin ({worst})")
	failed += [f"9 g: {name}'s shading is {off:.1f} degrees off its bent skin" for name, off in lit.items() if off > 0.4]
	bare = floors(glb)
	print("bare pylons: the light their floors keep: " + (", ".join(f"{name} {share:.0%}" for name, share in bare.items()) or "a draft, with none painted"))
	failed += [f"{name}'s floor is shaded to {share:.0%} by what hangs on it" for name, share in bare.items() if share < 0.7]
	sides = {}
	for name, points in drawn.items():     # a nozzle's petals are counted round it, so its ring is compared whole
		if "left" in name or "right" in name:
			side = "left" if "left" in name else "right"
			key = name.replace(side, "side").rstrip("0123456789") if "nozzle" in name else name.replace(side, "side")
			sides.setdefault(key, {}).setdefault(side, []).append(points)
	for name, pair in sides.items():
		a, b = np.vstack(pair["right"]), np.vstack(pair["left"]) * [1, 1, -1]
		miss = max(np.abs(a.min(0) - b.min(0)).max(), np.abs(a.max(0) - b.max(0)).max())
		if miss > 0.002:
			failed.append(f"{name}: right and left differ by {miss * 1000:.1f} mm")
	print("\n".join(["FAILED"] + failed) if failed else "ok")
	sys.exit(bool(failed))


if __name__ == "__main__":
	main()
