# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Looks out of the cockpit every way from the head's travel, and fails any line of sight that meets the inside of the
# exterior's skin, or nothing at all below the sill, without crossing the canopy's glass: the game draws no face from
# behind, so there the ground would show through. Without Blender.
#
# usage: python3 -P sight.py [OUT.jpg]
import math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
sys.dont_write_bytecode = True
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import interior  # noqa: E402
import look  # noqa: E402
import sit  # noqa: E402

HEADS = [(0, 0, 0), (0, 0, 45), (0, 0, -45), (-110, 0, 10), (-60, -120, 0), (-60, 120, 0), (30, -90, 30), (30, 90, 30)]      # aft, out and up from the eye, mm: the head's travel
SIZE = 700
OUTSIDE = ("glass", "combiner")
FOLD = 0.004      # m: a face turned away with one that faces the eye this close behind it is a fold, and no hole: the game draws the one behind


def soup():
	# Every triangle, aft, up, out: corners, and whose: inside the cockpit or the exterior's (its node and finish)
	pit, _ = sit.shared()
	corner, owner = [], []
	for name, part in interior.whole(interior.assemble(), pit).items():
		v = np.array(part.vertices) @ np.array([[-1.0, 0, 0], [0, 0, -1], [0, 1, 0]]) + [interior.ORIGIN / 1000, 0, 0]
		corner.append(v[np.array([(f[0], f[i], f[i + 1]) for f in part.faces for i in range(1, len(f) - 1)])])
		owner += [("", f"{name} {i} {c}") for f, c, i in zip(part.faces, part.finishes, part.islands) for _ in range(len(f) - 2)]
	nodes, rig = look.built()
	of = look.places(rig, {})
	import parts
	for name, part in nodes.items():
		if not part.faces or name.startswith(("cockpit", "pilot")):
			continue
		turn, shift = of(name if name in rig else None)
		v = parts.back(np.array(part.vertices)) @ turn.T + shift
		near = [(f, c) for f, c in zip(part.faces, part.finishes) if v[f][:, 0].min() < 9 and c not in OUTSIDE]
		if near:
			corner.append(v[np.array([(f[0], f[i], f[i + 1]) for f, _ in near for i in range(1, len(f) - 1)])])
			owner += [(name, c) for f, c in near for _ in range(len(f) - 2)]
	corner = np.concatenate(corner)
	while True:      # the largest halved until the renderer's points cover them close up
		edge = np.linalg.norm(corner - np.roll(corner, -1, 1), axis=2)
		large = np.flatnonzero(edge.max(1) > 0.3)
		if not len(large):
			return corner, owner
		k = edge[large].argmax(1)
		a, b, c = (corner[large, (k + i) % 3] for i in range(3))
		corner[large] = np.stack([a, (a + b) / 2, c], 1)
		corner = np.concatenate([corner, np.stack([(a + b) / 2, b, c], 1)])
		owner += [owner[i] for i in large]


def nearest(corner, eye, project, way, right, up, rows, columns):
	# The first triangle the line of sight through the middle of each of these pixels truly meets, or -1, and whether one
	# that faces the eye stands within FOLD behind it: the picture is drawn in points, which at an edge can show the face
	# behind
	place, deep = project(corner.reshape(-1, 3))
	place, deep = place.reshape(-1, 3, 2), deep.reshape(-1, 3)
	ahead = np.flatnonzero((deep > 0).any(1))
	place, across = place[ahead], (deep[ahead] <= 0).any(1)
	low, high = np.where(across[:, None], -np.inf, place.min(1)), np.where(across[:, None], np.inf, place.max(1))
	a, b, c = (corner[ahead, i] for i in range(3))
	out, folded = np.full(len(rows), -1), np.zeros(len(rows), bool)
	for n, (i, j) in enumerate(zip(rows + 0.5, columns + 0.5)):
		k = np.flatnonzero((low[:, 0] <= j) & (high[:, 0] >= j) & (low[:, 1] <= i) & (high[:, 1] >= i))
		d = way + right * (j - SIZE / 2) / (SIZE / 2) - up * (i - SIZE / 2) / (SIZE / 2)
		e, f, s = b[k] - a[k], c[k] - a[k], eye - a[k]
		p = np.cross(d, f)
		flat = (e * p).sum(1)
		flat = np.where(np.abs(flat) < 1e-15, np.nan, flat)
		q = np.cross(s, e)
		u, v, t = (s * p).sum(1) / flat, (q @ d) / flat, (f * q).sum(1) / flat
		hit = np.flatnonzero((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4))
		if len(hit):
			first = hit[t[hit].argmin()]
			out[n] = ahead[k[first]]
			folded[n] = ((flat[hit] < 0) & ((t[hit] - t[first]) * np.linalg.norm(d) < FOLD)).any()
	return out, folded


def main():
	corner, owner = soup()
	exterior = np.array([bool(o[0]) for o in owner])
	grey, sheet, failed, asked, folds = np.zeros((len(corner), 3)), [], {}, 0, 0
	for head in HEADS:
		eye = (interior.EYE + head)[[0, 2, 1]] / 1000
		row = []
		for right_, down in ((0, 0), (90, 0), (180, 0), (270, 0), (0, 90)):      # a cube's faces but its top
			a, b = math.radians(right_), math.radians(down)
			way = np.array([-math.cos(a) * math.cos(b), -math.sin(b), math.sin(a) * math.cos(b)])
			right = np.array([math.sin(a), 0, math.cos(a)])
			up = np.array([-math.cos(a) * math.sin(b), math.cos(b), math.sin(a) * math.sin(b)])

			def project(p):
				d = p - eye
				deep = d @ way
				safe = np.where(np.abs(deep) < 1e-6, 1e-6, deep)
				return np.stack([SIZE / 2 + SIZE / 2 * (d @ right) / safe, SIZE / 2 - SIZE / 2 * (d @ up) / safe], 1), deep
			look.draw(corner, grey, project, eye, (SIZE, SIZE))
			seen = look.draw.map
			t = corner[np.maximum(seen, 0)]
			n = -np.cross(t[..., 1, :] - t[..., 0, :], t[..., 2, :] - t[..., 0, :])
			behind = ((eye - t.mean(2)) * n).sum(-1) <= 0
			bad = (seen >= 0) & behind
			rows, columns = np.nonzero(bad)
			first, folded = nearest(corner, eye, project, way, right, up, rows, columns)
			facing = np.array([((eye - corner[i, 0]) * -np.cross(corner[i, 1] - corner[i, 0], corner[i, 2] - corner[i, 0])).sum() for i in first])
			true = (first >= 0) & (facing <= 0)
			asked += len(rows)
			folds += int((true & folded).sum())
			true &= ~folded
			for i in first[true]:
				failed.setdefault(" ".join(owner[i]), []).append((corner[i].mean(0), head))
			bad = np.zeros_like(bad)
			bad[rows[true], columns[true]] = True
			picture = np.full((SIZE, SIZE, 3), (196, 208, 222), np.uint8)
			picture[(seen >= 0) & exterior[np.maximum(seen, 0)]] = (120, 150, 120)
			picture[(seen >= 0) & ~exterior[np.maximum(seen, 0)]] = (70, 70, 74)
			picture[bad] = (230, 40, 200)
			row.append(picture)
		sheet.append(np.hstack(row))
	for name, them in sorted(failed.items(), key=lambda f: -len(f[1]))[:30]:
		at = np.array([p for p, _ in them])[:, [0, 2, 1]] * 1000
		print(f"{name}: {len(them)} pixels, {at.min(0).round().tolist()} to {at.max(0).round().tolist()}, from {sorted({h for _, h in them})[:3]}")
	print(f"{sum(map(len, failed.values()))} of {len(HEADS) * 5 * SIZE * SIZE} lines of sight reach the back of a face ({asked} asked again exactly), and {folds} more a fold with a drawn face behind it")
	if len(sys.argv) > 1:
		whole = Image.fromarray(np.vstack(sheet))
		whole.resize((whole.width // 2, whole.height // 2), Image.LANCZOS).save(sys.argv[1], quality=88)
	return bool(failed)


if __name__ == "__main__":
	sys.exit(main())
