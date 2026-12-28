# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Hairlines and slots in the A-10C's skin, without Blender: pixels that look past two neighbours lying in one surface, listed
# by the pieces either side, from 32 views all round; and any face seen from behind, where a shell stands open. After the
# J-15T's, with a wider reach for slots of up to two inches.
#
# usage: python3 -B cracks.py [N OF] [drive=value ...] [--all] [--near]
#   --near looks from 8 m at each stretch of the starboard side and the middle, for faces seen from behind alone: an open
#   back two inches across is too small for the views of the whole jet.
#   N OF takes every OFth view from the Nth, to run several beside one another. Without --all, pieces of two nodes (a door
#   and its frame) are left out: they part by design.
import collections
import math
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import numpy as np

import exterior, look, rig  # noqa: E402

LEAVE = ("pylon_", "pilot", "cockpit")
VIEWS = [(a, e) for e in (-40, -8, 25, 60) for a in (0, 15, 60, 90, 120, 165, 180, -90)]
WIDE, HIGH, AWAY, MIDDLE = 2800, 1750, 46.0, np.array([0.3, 0.4, 0.0])
NEAR = [(150, 85, 0), (215, 90, 0), (215, 135, 0), (300, 85, 0), (300, 170, 0), (400, 80, 25), (440, 85, 103), (440, 95, 180), (440, 95, 260), (440, 100, 330),
	(500, 140, 57), (600, 140, 57), (520, 95, 0), (640, 100, 0), (715, 70, 60), (715, 95, 113), (715, 145, 113), (750, 95, 0)]     # FS, WL, BL
REACH = (1, 3)                          # how far off the neighbours are, in pixels of some 7 mm
PORTION = 3_600_000                     # pixels gone over at a time
LAID = 0.001                            # how near a face lies to one it is laid on (m)
LEVEL, DEEP, LEAST = 0.04, 0.02, 4      # how near one another they lie, how far past them the pixel looks (m), and how many make a finding


def runs(first, last):
	# Every whole number from each first to its last: (whose it is, the number)
	count = np.maximum(last - first + 1, 0)
	owner = np.repeat(np.arange(len(count)), count)
	return owner, first[owner] + np.arange(len(owner)) - np.repeat(np.cumsum(count) - count, count)


def nearest(corner, project):
	# The triangle whose middle-of-pixel depth is least at each pixel, -1 for none, and that depth
	uv, deep = project(corner.reshape(-1, 3))
	uv, close = uv.reshape(-1, 3, 2), 1 / np.maximum(deep.reshape(-1, 3), 1e-3)
	near, which = np.zeros(WIDE * HIGH), np.full(WIDE * HIGH, -1)
	size = np.array([WIDE, HIGH])
	box = np.clip(uv.max(1) + 1, 0, size) - np.clip(uv.min(1) - 1, 0, size)
	inside = np.nonzero((box > 0).all(1))[0]
	share = np.cumsum(box[inside].prod(1) + 60)      # a few at a time where they fill the picture, for the memory's sake
	for some in np.split(inside, np.searchsorted(share, np.arange(PORTION, share[-1], PORTION))) if len(inside) else ():
		c = uv[some]
		owner, y = runs(np.maximum(np.ceil(c[:, :, 1].min(1) - 0.5), 0).astype(int), np.minimum(np.floor(c[:, :, 1].max(1) - 0.5), HIGH - 1).astype(int))
		at, left, right = y + 0.5, np.full(len(y), 1e9), np.full(len(y), -1e9)
		for i in range(3):
			(ax, ay), (bx, by) = c[owner, i].T, c[owner, (i + 1) % 3].T
			cut = (np.minimum(ay, by) <= at) & (at <= np.maximum(ay, by)) & (ay != by)
			x = ax + (at - ay) / np.where(cut, by - ay, 1) * (bx - ax)
			left, right = np.where(cut, np.minimum(left, x), left), np.where(cut, np.maximum(right, x), right)
		line, x = runs(np.maximum(np.ceil(left - 0.5 - 1e-7), 0).astype(int), np.minimum(np.floor(right - 0.5 + 1e-7), WIDE - 1).astype(int))
		owner, y = owner[line], y[line]
		a, u, v = c[:, 0], c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]
		area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
		area = np.where(np.abs(area) < 1e-9, np.inf, area)
		p, q = x + 0.5 - a[owner, 0], y + 0.5 - a[owner, 1]
		s, r = (p * v[owner, 1] - q * v[owner, 0]) / area[owner], (q * u[owner, 0] - p * u[owner, 1]) / area[owner]
		k = close[some]
		level = np.clip(k[owner, 0] + s * (k[owner, 1] - k[owner, 0]) + r * (k[owner, 2] - k[owner, 0]), k.min(1)[owner], k.max(1)[owner])
		cell = y * WIDE + x
		best = np.zeros(WIDE * HIGH)
		np.maximum.at(best, cell, level)
		front = (level == best[cell]) & (level > near[cell])
		near[cell[front]], which[cell[front]] = level[front], some[owner[front]]
	return which.reshape(HIGH, WIDE), np.where(which >= 0, 1 / np.maximum(near, 1e-9), 1e3).reshape(HIGH, WIDE)


def pieces(pose):
	# Every triangle, posed, in the engine's metres, with its node and island
	m = exterior.assemble()
	rested, joints = rig.rest(m.parts, m.joints)
	corner, names = [], []
	for node, v in rig.posed(rested, joints, pose).items():
		if node.startswith(LEAVE):
			continue
		part = m.parts[node]
		rows = [(f[0], f[i], f[i + 1]) for f in part.faces for i in range(1, len(f) - 1)]
		corner.append(look.frame(np.asarray(v)[np.array(rows)].reshape(-1, 3)[:, [0, 2, 1]]).reshape(-1, 3, 3))
		names += [f"{node}/{re.sub(r'[-_. ]*[0-9]+$', '', island)}" for f, island in zip(part.faces, part.islands) for _ in f[2:]]
	return np.concatenate(corner), names


def clipped(corner, deep):
	# The triangles' parts ahead of a plane, and which triangle each is of: one left out for reaching past the eye would open the skin on its own inside
	count = (deep > 0).sum(1)
	whole = np.nonzero(count == 3)[0]
	out, of = [corner[whole]], [whole]
	for some in (1, 2):
		i = np.nonzero(count == some)[0]
		first = ((deep[i] > 0) == (some == 1)).argmax(1)      # the corner alone on its side
		turn = (first[:, None] + np.arange(3)) % 3
		(a, b, c), (p, q, r) = (corner[i[:, None], turn][:, k] for k in range(3)), (deep[i[:, None], turn][:, k, None] for k in range(3))
		near, far = a + (b - a) * p / (p - q), a + (c - a) * p / (p - r)
		out += [np.stack([a, near, far], 1)] if some == 1 else [np.stack([near, b, c], 1), np.stack([near, c, far], 1)]
		of += [i] * some
	return np.concatenate(out), np.concatenate(of)


def inside(corner, eye):
	# Whether an eye stands inside the jet, by how far its faces close round it: what it saw from there would read as a fault
	a, b, c = (corner[:, k] - eye for k in range(3))
	x, y, z = (np.linalg.norm(v, axis=1) for v in (a, b, c))
	below = x * y * z + (a * b).sum(1) * z + (b * c).sum(1) * x + (c * a).sum(1) * y
	return np.arctan2((a * np.cross(b, c)).sum(1), below).sum() / (2 * np.pi) > 0.5


def main():
	words = [a for a in sys.argv[1:] if not a.startswith("--")]
	corner, names = pieces({k: float(v) for k, v in (w.split("=") for w in words if "=" in w)})
	first, step = ([int(w) for w in words if "=" not in w] or [0, 1])[:2]
	found, behind = collections.defaultdict(list), collections.defaultdict(list)
	normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
	close = "--near" in sys.argv
	stands = [(look.frame(np.array(at, float)), 8.0, v) for at in NEAR for v in VIEWS] if close else [(MIDDLE, AWAY, v) for v in VIEWS]
	every, all_names, all_normals = corner, names, normal
	for middle_of, away_from, (azimuth, elevation) in stands[first::step]:
		a, e = math.radians(azimuth), math.radians(elevation)
		eye = middle_of + away_from * np.array([math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
		ahead = (middle_of - eye) / away_from
		if close and inside(every, eye):
			continue
		if close:      # what lies behind the eye, or beside it, is not in the picture
			corner, kept = clipped(every, (every - eye) @ ahead - 0.02)
			names, normal = [all_names[i] for i in kept], all_normals[kept]
		right = np.cross(ahead, [0, 1, 0])
		right /= np.linalg.norm(right)
		up, focal = np.cross(right, ahead), WIDE * 85 / 36

		def project(p):
			d = p - eye
			deep = d @ ahead
			return np.stack([WIDE / 2 + focal * (d @ right) / deep, HIGH / 2 - focal * (d @ up) / deep], 1), deep

		shown, far = nearest(corner, project)
		turned = ((eye - corner[:, 0]) * normal).sum(1) < 0
		away = np.append(turned, False)[shown]      # -1, for none, reads the last
		if away.any():      # one with a face toward the eye lying on it is not seen: the game leaves out faces turned away
			away &= nearest(corner[~turned], project)[1] - far > LAID
		away = away[:-1, :-1] & away[1:, :-1] & away[:-1, 1:] & away[1:, 1:]      # two pixels each way: one alone is a rim's
		for i, count in zip(*np.unique(shown[:-1, :-1][away], return_counts=True)):
			behind[names[i]].append((int(count), corner[i].mean(0), (azimuth, elevation)))
		seen = set()
		for reach in () if close else REACH:
			for down, across in ((reach, 0), (0, reach)):
				middle = slice(down, HIGH - down), slice(across, WIDE - across)
				one, two = (slice(0, HIGH - 2 * down), slice(0, WIDE - 2 * across)), (slice(2 * down, HIGH), slice(2 * across, WIDE))
				past = (shown[one] >= 0) & (shown[two] >= 0) & (np.abs(far[one] - far[two]) < LEVEL) & (far[middle] - np.maximum(far[one], far[two]) > DEEP)
				for y, x in zip(*np.nonzero(past)):
					if (y + down, x + across) in seen:
						continue
					seen.add((y + down, x + across))
					i, j, k = shown[one][y, x], shown[two][y, x], shown[middle][y, x]
					found[tuple(sorted((names[i], names[j])))].append((corner[i].mean(0), names[k] if k >= 0 else "sky", (azimuth, elevation)))
	common = lambda items: collections.Counter(items).most_common(1)[0][0]
	for (a, b), marks in sorted(found.items(), key=lambda x: -len(x[1])):
		if len(marks) < LEAST or "--all" not in sys.argv and a.split("/")[0] != b.split("/")[0]:
			continue
		low, high = np.min([m[0] for m in marks], 0), np.max([m[0] for m in marks], 0)
		fs = sorted((432.3 - low[0] / 0.0254, 432.3 - high[0] / 0.0254))
		print(f"{len(marks):5d} {a:34} {b:34} FS {fs[0]:.0f}-{fs[1]:.0f} BL {low[2] / 0.0254:.0f}-{high[2] / 0.0254:.0f} WL {100 + low[1] / 0.0254:.0f}-{100 + high[1] / 0.0254:.0f} sees {common([m[1] for m in marks])} from {common([m[2] for m in marks])}")
	for name, marks in sorted(behind.items(), key=lambda x: -sum(m[0] for m in x[1])):
		if sum(m[0] for m in marks) < LEAST:
			continue
		low, high = np.min([m[1] for m in marks], 0), np.max([m[1] for m in marks], 0)
		print(f"BEHIND {sum(m[0] for m in marks):5d} {name:34} FS {432.3 - high[0] / 0.0254:.0f}-{432.3 - low[0] / 0.0254:.0f} BL {low[2] / 0.0254:.0f}-{high[2] / 0.0254:.0f} WL {100 + low[1] / 0.0254:.0f}-{100 + high[1] / 0.0254:.0f} most from {max(marks, key=lambda m: m[0])[2]}")


if __name__ == "__main__":
	main()
