# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Ford's check for surfaces the depth buffer can't tell apart (../ford/stacks.py), on HMS Prince of Wales. Her railings share posts, and her plates
# meet at their corners, in one plane: a place no wider than SMALL whose two faces are drawn in one colour there shows nothing whichever is in front.
# Those are counted, not failed, each by the colours read off the build's own sheets; two faces in one plain paint are one colour wherever they lie.
#
# usage: python3 -I overlaps.py OUT.glb OUT.json
import importlib.util
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ford_stacks", HERE.parent / "ford" / "stacks.py")
ford = importlib.util.module_from_spec(spec)
path = list(sys.path)
spec.loader.exec_module(ford)
sys.path[:] = path   # its folders hold modules named as some here are

SMALL = 0.1    # metres
ALIKE = 0.05   # the most two colours differ by, of the screen's 0 to 1, in the mean over the place


class Colours:
	# What colour a face is drawn at a point in its plane, as the screen shows it, by the model's own sheets
	def __init__(self, path):
		data = Path(path).read_bytes()
		size = struct.unpack_from("<I", data, 12)[0]
		self.gltf, self.binary, self.sheets = json.loads(data[20:20 + size]), data[28 + size:], {}
		self.paints = {m["name"]: m["pbrMetallicRoughness"] for m in self.gltf["materials"]}

	def sheet(self, name):
		if name not in self.sheets:
			from PIL import Image
			at = self.paints[name].get("baseColorTexture")
			if at is None:
				plain = np.array(self.paints[name].get("baseColorFactor", (1, 1, 1, 1))[:3], float)
				self.sheets[name] = np.where(plain < 0.0031308, plain * 12.92, 1.055 * plain ** (1 / 2.4) - 0.055)[None, None]
			else:
				view = self.gltf["bufferViews"][self.gltf["images"][self.gltf["textures"][at["index"]]["source"]]["bufferView"]]
				start = view.get("byteOffset", 0)
				self.sheets[name] = np.asarray(Image.open(io.BytesIO(self.binary[start:start + view["byteLength"]])).convert("RGB")) / 255
		return self.sheets[name]

	def at(self, tris, uvs, faces, name, points):
		# The colour at each point of whichever of these faces it lies on, NaN off them all
		a, b, c = (tris[faces][:, k][:, None] for k in range(3))
		e, f, q = b - a, c - a, points[None] - a
		dot = lambda u, v: (u * v).sum(2)
		ee, ef, ff, qe, qf = dot(e, e), dot(e, f), dot(f, f), dot(q, e), dot(q, f)
		over = ee * ff - ef * ef
		v, w = (ff * qe - ef * qf) / over, (ee * qf - ef * qe) / over
		normal = np.cross(e, f)
		off = np.abs(dot(q, normal)) / np.linalg.norm(normal, axis=2)
		inside = (v > -0.01) & (w > -0.01) & (v + w < 1.01) & (off < 2 * ford.EDGE)
		out = np.full((len(points), 3), np.nan)
		sheet = self.sheet(name)
		for k in np.flatnonzero(inside.any(0)):
			i = int(inside[:, k].argmax())
			if sheet.shape[:2] == (1, 1):
				out[k] = sheet[0, 0]
				continue
			corner = uvs[faces[i]]
			u = corner[0] + v[i, k] * (corner[1] - corner[0]) + w[i, k] * (corner[2] - corner[0])
			row, column = (min(int((u[1 - d] % 1) * sheet.shape[d]), sheet.shape[d] - 1) for d in (0, 1))
			out[k] = sheet[row, column]
		return out


def alike(place, tris, nodes, names, uvs, colours):
	# Whether the two faces of a small place in one plane are drawn in one colour
	if place["size"] > SMALL:
		return False
	if place["behind"][1] == place["front"][1] and colours.sheet(place["front"][1]).shape[:2] == (1, 1):
		return True
	if place["gap"] > 1e-4:
		return False
	points = place["points"][np.linspace(0, len(place["points"]) - 1, min(60, len(place["points"]))).astype(int)]
	low, high = points.min(0) - 0.01, points.max(0) + 0.01
	near = ((tris.min(1) <= high) & (tris.max(1) >= low)).all(1)
	normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	near &= np.abs(normal @ place["normal"]) > ford.FACING * np.linalg.norm(normal, axis=1)
	near &= np.linalg.norm(normal, axis=1) > 1e-9
	drawn = {}
	for i in np.flatnonzero(near).tolist():
		if (nodes[i], names[i]) in (place["behind"][:2], place["front"][:2]):
			drawn.setdefault(names[i], []).append(i)
	if not drawn:
		return False
	# every face there that could be the one drawn, against the others
	each = []
	for name, faces in drawn.items():
		for i in faces:
			each.append(colours.at(tris, uvs, np.array([i]), name, points))
	each = np.array(each)
	held = ~np.isnan(each[..., 0])
	if (held.sum(0) < 2).mean() > 0.5:
		return False   # the two faces were not both found
	low, high = np.nanmin(np.where(held[..., None], each, np.nan), 0), np.nanmax(np.where(held[..., None], each, np.nan), 0)
	return bool(np.nanmean(high - low, 0).max() <= ALIKE)


def main():
	passed, colours, failing, told = set(), Colours(sys.argv[1]), ford.failing, {}
	triangles = ford.triangles

	def kept(shown, posed, with_uvs=False):
		found = triangles(shown, posed, with_uvs=True)
		told["model"] = found
		return found if with_uvs else found[:3]

	def judged(tris, names, sides, places):
		out = []
		for place in failing(tris, names, sides, places):
			if alike(place, *told["model"], colours):
				passed.add((place["behind"], place["front"], tuple(np.round(place["points"].mean(0), 1))))
			else:
				out.append(place)
		return out
	ford.triangles, ford.failing = kept, judged
	try:
		ford.main()
	finally:
		print(f"stacks: {len(passed)} places under {SMALL} m across in one plane and one colour, which show nothing")


if __name__ == "__main__":
	main()
