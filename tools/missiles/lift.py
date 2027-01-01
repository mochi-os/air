# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a round's LIFTING PLANFORM from its own finished model: the area
# its body and surfaces present to the air when it flies at an angle of
# attack, which is what decides how hard it can turn (world/games/air/round
# kind.go, Body.Lift, "its greatest lift coefficient times its area").
#
# The model is laid along its own longest axis and its silhouette measured
# looking straight across that axis, averaged over roll in ten-degree steps
# from 0 to 90: a cruciform round shows more planform with two surfaces in the
# plane than with four at 45 degrees, and a round rolls freely in flight, so
# the mean over roll is the figure that does not depend on how it happens to
# hang. The silhouette is rasterised rather than summed triangle by triangle,
# since the surfaces overlap the body in the projection and must not be
# counted twice.
#
# Only one round in the game has a measured polar to calibrate against - the
# AIM-120C, whose lift area is fitted to the reference's 30 g corner speeds
# (claude/plans/air-amraam.md) - so every other round's lift area is its own
# planform times the coefficient that round implies. That is each round's own
# published shape, photo-matched and built, in place of a figure scaled from
# another round's.
#
# The models' textures are packed (KTX2), which Blender's glTF importer will
# not read, so the geometry is read here: a GLB is a JSON chunk and a binary
# one, and only the positions, the indices and the nodes' transforms are
# needed.
#
# usage: python3 -I lift.py MODEL.glb [MODEL.glb ...]
import json
import struct
import sys
from pathlib import Path

import numpy as np

STEP = 0.002  # m a pixel
ROLLS = range(0, 91, 10)  # degrees
SIZES = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
PARTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def glb(path):
	raw = Path(path).read_bytes()
	magic, version, total = struct.unpack_from("<III", raw, 0)
	if magic != 0x46546C67:
		raise SystemExit(f"{path}: not a GLB")
	at, document, binary = 12, None, b""
	while at < total:
		length, kind = struct.unpack_from("<II", raw, at)
		chunk = raw[at + 8 : at + 8 + length]
		if kind == 0x4E4F534A:
			document = json.loads(chunk)
		elif kind == 0x004E4942:
			binary = chunk
		at += 8 + length + (-length % 4)
	return document, binary


def read(document, binary, index):
	accessor = document["accessors"][index]
	parts = PARTS[accessor["type"]]
	code = SIZES[accessor["componentType"]]
	width = struct.calcsize(code)
	view = document["bufferViews"][accessor["bufferView"]]
	start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
	stride = view.get("byteStride") or parts * width
	if stride == parts * width:
		flat = np.frombuffer(binary, dtype=np.dtype("<" + code), count=accessor["count"] * parts, offset=start)
		return flat.reshape(accessor["count"], parts).astype(float)
	rows = [
		np.frombuffer(binary, dtype=np.dtype("<" + code), count=parts, offset=start + row * stride)
		for row in range(accessor["count"])
	]
	return np.array(rows, dtype=float)


def placing(node):
	if "matrix" in node:
		return np.array(node["matrix"], dtype=float).reshape(4, 4).T
	matrix = np.eye(4)
	if "scale" in node:
		matrix = np.diag(list(node["scale"]) + [1.0]) @ matrix
	if "rotation" in node:
		x, y, z, w = node["rotation"]
		turn = np.array(
			[
				[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 0],
				[2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 0],
				[2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), 0],
				[0, 0, 0, 1],
			]
		)
		matrix = turn @ matrix
	if "translation" in node:
		move = np.eye(4)
		move[:3, 3] = node["translation"]
		matrix = move @ matrix
	return matrix


def triangles(path):
	document, binary = glb(path)
	faces = []

	def walk(index, parent):
		node = document["nodes"][index]
		here = parent @ placing(node)
		if "mesh" in node:
			for primitive in document["meshes"][node["mesh"]].get("primitives", []):
				if primitive.get("mode", 4) != 4 or "POSITION" not in primitive.get("attributes", {}):
					continue
				points = read(document, binary, primitive["attributes"]["POSITION"])
				points = (here @ np.hstack([points, np.ones((len(points), 1))]).T).T[:, :3]
				if "indices" in primitive:
					order = read(document, binary, primitive["indices"]).astype(int).reshape(-1)
				else:
					order = np.arange(len(points))
				faces.append(points[order[: len(order) // 3 * 3].reshape(-1, 3)])
		for child in node.get("children", []):
			walk(child, here)

	scene = document.get("scenes", [{}])[document.get("scene", 0)]
	for index in scene.get("nodes", range(len(document.get("nodes", [])))):
		walk(index, np.eye(4))
	if not faces:
		raise SystemExit(f"{path}: no geometry")
	return np.concatenate(faces)


def area(flat):
	# The union of the projected triangles, rasterised: flat is (n, 3, 2) in
	# metres, its first column along the body.
	least, most = flat.reshape(-1, 2).min(axis=0), flat.reshape(-1, 2).max(axis=0)
	size = np.maximum(((most - least) / STEP).astype(int) + 2, 2)
	canvas = np.zeros(size[::-1], dtype=bool)
	pixels = (flat - least) / STEP
	for triangle in pixels:
		low = np.floor(triangle.min(axis=0)).astype(int)
		high = np.ceil(triangle.max(axis=0)).astype(int) + 1
		x = np.arange(low[0], high[0]) + 0.5
		y = np.arange(low[1], high[1]) + 0.5
		grid_x, grid_y = np.meshgrid(x, y)
		(ax, ay), (bx, by), (cx, cy) = triangle
		twice = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
		if abs(twice) < 1e-12:
			continue
		one = ((by - cy) * (grid_x - cx) + (cx - bx) * (grid_y - cy)) / twice
		two = ((cy - ay) * (grid_x - cx) + (ax - cx) * (grid_y - cy)) / twice
		inside = (one >= 0) & (two >= 0) & (one + two <= 1)
		if inside.any():
			canvas[low[1] : high[1], low[0] : high[0]] |= inside
	return canvas.sum() * STEP * STEP


def planform(path):
	faces = triangles(path)
	points = faces.reshape(-1, 3)
	span = points.max(axis=0) - points.min(axis=0)
	axis = int(np.argmax(span))
	first, second = [i for i in range(3) if i != axis]
	measured = []
	for roll in ROLLS:
		angle = np.radians(roll)
		turned = faces.copy()
		a, b = faces[:, :, first], faces[:, :, second]
		turned[:, :, first] = a * np.cos(angle) - b * np.sin(angle)
		turned[:, :, second] = a * np.sin(angle) + b * np.cos(angle)
		measured.append(area(turned[:, :, [axis, first]]))
	return span[axis], max(span[first], span[second]), np.array(measured)


def main():
	print(f"{'model':<18} {'length':>7} {'span':>7} {'planform':>9} {'least':>7} {'most':>7}")
	for name in sys.argv[1:]:
		length, across, measured = planform(name)
		print(
			f"{Path(name).stem:<18} {length:7.3f} {across:7.3f} {measured.mean():9.4f} "
			f"{measured.min():7.4f} {measured.max():7.4f}"
		)


main()
