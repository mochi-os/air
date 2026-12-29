# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Finds what the exterior hides of the cockpit from the pilot's eye: a part laid on the airframe's own lining, a card or
# a plate, that the lining stands just in front of. Two pictures of how far off everything is, one of each model, and
# where the exterior is nearer by less than CLOSE and lies along the cockpit's face, that was meant to be seen there. The
# foot of a fitting sunk in the lining stands across it, and is as it should be. numpy only.
#
# usage: python3 -I buried.py COCKPIT.glb COCKPIT.json EXTERIOR.glb
import json
import struct
import sys

import numpy as np

STEP = 0.2      # degrees between lines of sight
AROUND, LOW, HIGH = 110, -65, 75      # how far round either way, down and up
CLOSE = 0.012      # m: nearer than this in front of a cockpit's face, the exterior buries it
ALONG = 0.9      # the least cosine between two faces that lie along each other
FEW = 12      # lines of sight in a patch too small to matter
LINED = "cockpit_shell"      # the cockpit's own walls: one lining over another shows nothing amiss
PLAIN = {"cockpit", "cockpit_canopy", "pilot"}      # the exterior's own, which the game hides from the seat
CLEAR = {"glass", "tinted", "registration", "rotor_disc"}


def triangles(path, hidden=()):
	# Every triangle of a model, m, in its own frame, at rest, but for what is seen through; and the part and finish of each
	b = open(path, "rb").read()
	n = struct.unpack("<I", b[12:16])[0]
	g, start = json.loads(b[20:20 + n]), 28 + n

	def read(i):
		a = g["accessors"][i]
		v = g["bufferViews"][a["bufferView"]]
		kind = np.dtype({5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]])
		wide = {"SCALAR": 1, "VEC3": 3}[a["type"]]
		stride, at = v.get("byteStride") or kind.itemsize * wide, start + v.get("byteOffset", 0) + a.get("byteOffset", 0)
		return np.ndarray((a["count"], wide), kind, b, at, (stride, kind.itemsize)).copy()

	def placed(node):
		m = np.eye(4)
		if "matrix" in node:
			return np.array(node["matrix"], float).reshape(4, 4).T
		x, y, z, w = node.get("rotation", (0, 0, 0, 1))
		m[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
		m[:3, :3] *= node.get("scale", (1, 1, 1))
		m[:3, 3] = node.get("translation", (0, 0, 0))
		return m
	out, names = [], []

	def walk(i, m):
		node = g["nodes"][i]
		if node.get("name") in hidden:
			return
		m = m @ placed(node)
		for p in g["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
			if g["materials"][p["material"]]["name"] not in CLEAR:
				v = read(p["attributes"]["POSITION"]) @ m[:3, :3].T + m[:3, 3]
				out.append(v[read(p["indices"]).reshape(-1, 3).astype(int)])
				names.extend([f"{node.get('name')}/{g['materials'][p['material']]['name']}"] * len(out[-1]))
		for child in node.get("children", ()):
			walk(child, m)
	for root in g["scenes"][0]["nodes"]:
		walk(root, np.eye(4))
	return np.concatenate(out), np.array(names)


def distances(faces, eye):
	# How far off the nearest face turned to the eye is, along each line of sight, and which it is
	round_, up = np.radians(np.arange(-AROUND, AROUND + STEP / 2, STEP)), np.radians(np.arange(LOW, HIGH + STEP / 2, STEP))
	ways = np.stack([np.cos(up)[:, None] * np.cos(round_), np.broadcast_to(np.sin(up)[:, None], (len(up), len(round_))), np.cos(up)[:, None] * np.sin(round_)], -1)
	t = faces - eye
	normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	turned = np.flatnonzero((normal * t[:, 0]).sum(1) < 0)
	t = t[turned]
	a, e = np.arctan2(t[..., 2], t[..., 0]), np.arctan2(t[..., 1], np.hypot(t[..., 0], t[..., 2]))
	wraps = np.ptp(a, axis=1) > np.pi
	step = np.radians(STEP)
	# a face's middle can stand higher than its corners as the eye sees it: a cell either way, and more for a wide one
	slack = 1 + np.ptp(a, axis=1) ** 2 / 8 / step
	i0, i1 = np.ceil((e.min(1) - up[0]) / step - slack).astype(int).clip(0), np.floor((e.max(1) - up[0]) / step + slack).astype(int).clip(max=len(up) - 1)
	j0, j1 = np.ceil((a.min(1) - round_[0]) / step - 0.01).astype(int).clip(0), np.floor((a.max(1) - round_[0]) / step + 0.01).astype(int).clip(max=len(round_) - 1)
	j0[wraps], j1[wraps] = 0, len(round_) - 1
	near, whose = np.full(ways.shape[:2], np.inf), np.zeros(ways.shape[:2], int)
	for k in np.flatnonzero((i1 >= i0) & (j1 >= j0)):
		cell = np.s_[i0[k]:i1[k] + 1, j0[k]:j1[k] + 1]
		d, (p, q, r) = ways[cell], t[k]
		n = np.cross(q - p, r - p)
		facing = d @ n
		with np.errstate(divide="ignore", invalid="ignore"):
			far = (p @ n) / facing
			inside = (facing < 0) & (far > 0.02)
			for u, v in ((p, q), (q, r), (r, p)):
				inside &= d @ np.cross(u, v) <= 1e-12
		nearer = inside & (far < near[cell])
		near[cell], whose[cell] = np.where(nearer, far, near[cell]), np.where(nearer, turned[k], whose[cell])
	return near, whose, ways


def patches(found):
	# Lines of sight side by side, gathered
	left = found.copy()
	while left.any():
		grown, front = [], [tuple(np.argwhere(left)[0])]
		left[front[0]] = False
		while front:
			i, j = front.pop()
			grown.append((i, j))
			for y, x in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
				if 0 <= y < left.shape[0] and 0 <= x < left.shape[1] and left[y, x]:
					left[y, x] = False
					front.append((y, x))
		yield np.array(grown)


def main():
	cockpit, points, exterior = sys.argv[1:4]
	eye = np.array(json.load(open(points))["cockpit"]["eye"], float)
	(faces, parts), (skin, named) = triangles(cockpit), triangles(exterior, PLAIN)
	(inner, mine, ways), (outer, theirs, _) = distances(faces, eye), distances(skin, eye)
	assert np.isfinite(inner).mean() > 0.2 and np.isfinite(outer).mean() > 0.1, "one of the models is not seen"
	way = lambda t: (lambda n: n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12))(np.cross(t[..., 1, :] - t[..., 0, :], t[..., 2, :] - t[..., 0, :]))
	hidden = np.isfinite(inner) & (outer < inner) & (outer > inner - CLOSE) & ((way(faces[mine]) * way(skin[theirs])).sum(-1) > ALONG)
	bad = 0
	for patch in sorted(patches(hidden), key=len, reverse=True):
		if len(patch) < FEW:
			break
		lined = (np.char.endswith(parts[mine[tuple(patch.T)]], LINED)).mean() > 0.5
		bad += not lined
		i, j = patch.T
		at = eye + ways[i, j] * inner[i, j, None]
		x, y, z = 3320 - at[:, 0] * 1000, at[:, 2] * 1000, at[:, 1] * 1000 + 1500
		deep = np.median(inner[i, j] - outer[i, j]) * 1000
		most = lambda names: max(set(names), key=list(names).count)
		print(f"{'walls' if lined else 'FAIL '} {len(patch):5} lines of sight, {most(parts[mine[i, j]])} {deep:.1f} mm behind {most(named[theirs[i, j]])}: x {x.min():.0f} to {x.max():.0f}, y {y.min():.0f} to {y.max():.0f}, z {z.min():.0f} to {z.max():.0f}")
	print(f"{bad} places where the exterior buries the cockpit, of {int(np.isfinite(inner).sum())} lines of sight to it")
	sys.exit(bad > 0)


if __name__ == "__main__":
	main()
