# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds a thinned build to the one it was thinned from: both are drawn from all round, as they stand at rest and with the
# gear, the canopy and the airbrake out, and compared a pixel at a time: another finish showing (a skin lifted through a seam
# or a screw's head), a surface moved, or one shaded another way (a sliver folded out of it). An edge may move a pixel.
# Another colour is judged from the painted sheets, so a mark finer than a texel can differ by where it falls on them.
#
# usage: python3 -B same.py BEFORE.glb AFTER.glb POINTS.json [--texel 0.005] [--view K/N]      (points of AFTER; some of the views, to run them side by side)
import io, json, math, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
sys.dont_write_bytecode = True
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import check, look  # noqa: E402
from model import Model  # noqa: E402

POSES = {"rest": {}, "open": {"gear.main": 1, "gear.nose": 1, "gear.doors": 1, "canopy": 1, "speedbrake": 1, "hook": 1}, "folded": {"fold": 1, "trailing.left": 0.61, "trailing.right": 0.61, "aileron.left": 0.61, "aileron.right": 0.61}}
WAYS = [(a + 11, e) for e in (-80, -35, -8, 12, 40, 75) for a in range(0, 360, 60)]
MOVED, TURNED, TINT = 0.002, 12.0, 60      # metres, degrees and steps of 255 a surface may differ by and look the same
FAR = 400.0


def sheets(path):
	# Each finish's painted sheet, or its one colour
	data = Path(path).read_bytes()
	length = struct.unpack_from("<I", data, 12)[0]
	gltf, start, out = json.loads(data[20 : 20 + length]), 28 + length, {}
	for m in gltf["materials"]:
		paint = m.get("pbrMetallicRoughness", {})
		if "baseColorTexture" in paint:
			view = gltf["bufferViews"][gltf["images"][gltf["textures"][paint["baseColorTexture"]["index"]]["source"]]["bufferView"]]
			at = start + view.get("byteOffset", 0)
			out[m["name"]] = np.asarray(Image.open(io.BytesIO(data[at : at + view["byteLength"]])).convert("RGB"))
		else:
			out[m["name"]] = (np.clip(np.array(paint.get("baseColorFactor", [1, 1, 1, 1])[:3]), 0, 1) ** (1 / 2.2) * 255).astype(np.uint8).reshape(1, 1, 3)
	return out


def faces(model, posed):
	# Every triangle in the measuring frame, its corners' normals there and places on its sheet, and what node and finish it is
	straight = lambda n: check.back(n) - check.back(np.zeros(3))
	tris, normals, flat, names = [], [], [], []
	worlds = model.worlds(posed)
	for i, node in enumerate(model.nodes):
		if node["mesh"] is None or i not in worlds:
			continue
		if posed and node["name"] in posed and posed[node["name"]][0] == "show" and posed[node["name"]][2] <= 0.5:
			continue
		W = worlds[i]
		for (t, material), n, uv in zip(model.meshes[node["mesh"]], model.normals[node["mesh"]], model.uvs[node["mesh"]]):
			tris.append(check.back(t @ W[:3, :3].T + W[:3, 3]))
			normals.append(straight(n @ W[:3, :3].T))
			flat.append(np.zeros((len(t), 3, 2)) if uv is None else uv)
			names += [(node["name"], material)] * len(t)
	return np.concatenate(tris), np.concatenate(normals), np.concatenate(flat), names


def drawn(side, kind, finishes, paint, way, middle, size, texel):
	# What each pixel shows from one way: its finish, how far off it lies, its normal, its face, its colour
	tris, normals, flat, _ = side
	a, e = (math.radians(x) for x in way)
	toward = np.array([-math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
	right = np.array([math.sin(a), 0, math.cos(a)])
	up = np.cross(right, toward)
	up *= np.sign(up[1]) or 1
	eye = middle + toward * FAR

	def project(p):
		q = p - eye
		depth = -(q @ toward)
		return np.stack([size / 2 + q @ right / depth * FAR / texel, size / 2 - q @ up / depth * FAR / texel], -1), depth

	look.draw(tris, np.zeros((len(tris), 3)), project, eye, (size, size))
	which, near = look.draw.map.copy(), look.draw.near.copy()
	hit = which >= 0
	depth = np.where(hit, 1 / np.where(hit, near, 1), np.inf)
	n = np.zeros((size, size, 3), np.float32)
	# where in its triangle each pixel falls, for the normal there
	y, x = np.nonzero(hit)
	t = tris[which[hit]]
	d = depth[hit]
	at = eye - toward * d[:, None] + right * ((x + 0.5 - size / 2) * texel * d / FAR)[:, None] - up * ((y + 0.5 - size / 2) * texel * d / FAR)[:, None]
	u, v, w = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0], at - t[:, 0]
	uu, uv, vv, wu, wv = ((p * q).sum(1) for p, q in ((u, u), (u, v), (v, v), (w, u), (w, v)))
	under = np.maximum(uu * vv - uv * uv, 1e-18)
	b, c = np.clip((vv * wu - uv * wv) / under, 0, 1), np.clip((uu * wv - uv * wu) / under, 0, 1)
	m = normals[which[hit]]
	s = m[:, 0] * (1 - b - c)[:, None] + m[:, 1] * b[:, None] + m[:, 2] * c[:, None]
	n[hit] = s / np.maximum(np.linalg.norm(s, axis=1), 1e-9)[:, None]
	colour, own = np.zeros((size, size, 3), np.int16), kind[which[hit]]
	g = flat[which[hit]]
	g = g[:, 0] * (1 - b - c)[:, None] + g[:, 1] * b[:, None] + g[:, 2] * c[:, None]
	mine = np.zeros((len(own), 3), np.int16)
	for k, name in enumerate(finishes):
		on, sheet = own == k, paint[name]
		if on.any():
			mine[on] = sheet[(g[on, 1] * sheet.shape[0]).astype(int).clip(0, sheet.shape[0] - 1), (g[on, 0] * sheet.shape[1]).astype(int).clip(0, sheet.shape[1] - 1)]
	colour[hit] = mine
	return np.where(hit, kind[which], -1), depth, n, which, colour


def nearby(values):
	# The nine pixels round each, one after another: all at once they take gigabytes
	return (np.roll(values, (dy, dx), (0, 1)) for dy in (-1, 0, 1) for dx in (-1, 0, 1))


def main():
	args = sys.argv[1:]
	option = lambda name, default: args[args.index(name) + 1] if name in args else default
	texel = float(option("--texel", 0.005))
	step, of = (int(x) for x in option("--view", "0/1").split("/"))
	before, after, document = Model(args[0]), Model(args[1]), json.loads(Path(args[2]).read_text())
	paints = [sheets(args[0]), sheets(args[1])]
	total, found, spots = 0, {}, {}
	for pose, drives in POSES.items():
		posed = check.posed(document, drives)
		one, two = faces(before, posed), faces(after, posed)
		finishes = sorted({m for _, m in one[3] + two[3]}, key=str)
		kinds = [np.array([finishes.index(m) for _, m in side[3]] + [-1]) for side in (one, two)]
		corners = np.concatenate([one[0], two[0]]).reshape(-1, 3)
		middle = (corners.min(0) + corners.max(0)) / 2
		size = int(2 * np.linalg.norm(corners - middle, axis=1).max() / texel)
		for way in WAYS[step::of]:
			a = drawn(one, kinds[0], finishes, paints[0], way, middle, size, texel)
			b = drawn(two, kinds[1], finishes, paints[1], way, middle, size, texel)
			seen = a[0] >= 0
			total += int(seen.sum())
			# whatever a pixel of the one shows, one of the nine round it in the other shows too
			painted = moved = turned = tinted = False
			for kind, depth, normal, colour in zip(nearby(b[0]), nearby(b[1]), nearby(b[2]), nearby(b[4])):
				same = kind == a[0]
				with np.errstate(invalid="ignore"):
					close = same & (np.abs(depth - a[1]) < MOVED + texel)
				painted, moved, turned = painted | same, moved | close, turned | close & ((normal * a[2]).sum(-1) > math.cos(math.radians(TURNED)))
				tinted = tinted | close & (np.abs(colour - a[4]).max(-1) < TINT)
			# and the other way about, for what only the thinned one shows
			extra = b[0] >= 0
			for kind in nearby(a[0]):
				extra &= kind != b[0]
			for what, wrong, (names, map_) in (("another finish", seen & ~painted, (one[3], a[3])), ("moved", seen & painted & ~moved, (one[3], a[3])), ("shaded otherwise", seen & moved & ~turned, (one[3], a[3])), ("another colour", seen & moved & ~tinted, (one[3], a[3])), ("shows only after", extra, (two[3], b[3]))):
				# a lone pixel is an edge's; two by two of them are not
				block = wrong & np.roll(wrong, 1, 0) & np.roll(wrong, 1, 1) & np.roll(wrong, (1, 1), (0, 1))
				for k in np.unique(map_[block]):
					tri = (two if what == "shows only after" else one)[0][k]
					key = (what, *names[k])
					count = int((map_[block] == k).sum())
					found[key] = found.get(key, 0) + count
					if count > spots.get(key, (0,))[0]:
						spots[key] = (count, pose, way, np.round(tri.mean(0), 3).tolist())
	print(f"{total} pixels of {texel * 1000:g} mm compared")
	for key, count in sorted(found.items(), key=lambda kv: -kv[1]):
		n, pose, way, at = spots[key]
		print(f"  {key[0]}: {key[1]}:{key[2]}: {count} pixels, {count / total * 1e6:.1f} in a million; most {n} on one face, {pose}, from azimuth {way[0]}, elevation {way[1]}, about {at}")


if __name__ == "__main__":
	main()
