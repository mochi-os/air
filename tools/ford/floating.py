# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which pieces of a built ship touch nothing: every connected piece of her
# mesh, the pieces that cross or come within GAP of each other joined, and
# whatever that leaves apart from the hull named with its place, its size and
# how far it stands off. A mount above its deck or a rail beside its catwalk
# passes every check of its own place; this one finds it.
#
# usage: python3 -I floating.py SHIP.glb [NODE...]
#   with nodes, only the pieces of those are named (all of her still carries them)
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))   # run with -I, which leaves the script's own folder off the path
import model as verify  # noqa: E402

GAP = 0.02      # metres two pieces may stand apart and still pass for touching
PROUD = 0.1     # and a flat sheet, which is a face laid proud of a wall for the depth buffer's sake (build.py's STANDOFF)
WELD = 1e-3     # metres within which corners are one
STOWED = ("barricade_", "catapult_console_")   # parts that lie sunk under the deck, clear of it, on lifts and hinges nobody sees


class Groups:
	# Union-find over a count of things
	def __init__(self, count):
		self.up = list(range(count))

	def find(self, i):
		while self.up[i] != i:
			self.up[i] = self.up[self.up[i]]
			i = self.up[i]
		return i

	def join(self, i, j):
		i, j = self.find(i), self.find(j)
		if i != j:
			self.up[max(i, j)] = min(i, j)


def pieces(triangles):
	# Each triangle's connected piece, by corners in one place
	_, corner = np.unique(np.round(triangles.reshape(-1, 3) / WELD).astype(np.int64), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	groups = Groups(corner.max() + 1)
	for a, b, c in corner.tolist():
		groups.join(a, b)
		groups.join(a, c)
	root = np.array([groups.find(i) for i in range(len(groups.up))])
	return np.unique(root[corner[:, 0]], return_inverse=True)[1].reshape(-1)


def crosses(a, b, triangles):
	# Whether any segment a[i] to b[i] meets any of the triangles
	o, u, v = triangles[:, 0], triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
	for start in range(0, len(a), 256):
		p, d = a[start:start + 256, None], (b - a)[start:start + 256, None]
		h = np.cross(d, v[None])
		det = (u[None] * h).sum(2)
		flat = np.abs(det) < 1e-12
		f = 1 / np.where(flat, 1, det)
		s = p - o[None]
		x = (s * h).sum(2) * f
		q = np.cross(s, u[None])
		y, t = (d * q).sum(2) * f, (v[None] * q).sum(2) * f
		if (~flat & (x >= 0) & (y >= 0) & (x + y <= 1) & (t >= 0) & (t <= 1)).any():
			return True
	return False


def apart(points, triangles):
	# The least distance from any of the points to any of the triangles
	a, b, c = triangles[None, :, 0], triangles[None, :, 1], triangles[None, :, 2]
	n = np.cross(b - a, c - a)
	size = np.linalg.norm(n, axis=2)
	n = n / np.maximum(size, 1e-14)[..., None]
	best = np.inf
	for start in range(0, len(points), 256):
		p = points[start:start + 256, None]
		off = ((p - a) * n).sum(2)
		foot = p - n * off[..., None]
		inside = np.broadcast_to(size > 1e-10, off.shape).copy()
		near = np.full(off.shape, np.inf)
		for q, r in ((a, b), (b, c), (c, a)):
			way = r - q
			inside &= (np.cross(way, foot - q) * n).sum(2) >= -1e-10
			s = np.clip(((p - q) * way).sum(2) / np.maximum((way**2).sum(2), 1e-14), 0, 1)
			near = np.minimum(near, np.linalg.norm(p - q - way * s[..., None], axis=2))
		best = min(best, float(np.where(inside, np.abs(off), near).min()))
	return best


def flat(triangles):
	# Whether a piece is one flat sheet, no body to it
	points = triangles.reshape(-1, 3)
	normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
	normal = normal[np.linalg.norm(normal, axis=1).argmax()]
	off = (points - points[0]) @ (normal / max(np.linalg.norm(normal), 1e-14))
	return off.max() - off.min() < 1e-3


def boxed(triangles, low, high):
	# The triangles whose own box reaches into another
	return triangles[(triangles.min(1) <= high).all(1) & (triangles.max(1) >= low).all(1)]


def touching(a, b, gap=GAP):
	# Whether two pieces cross, or come within a gap of each other at a corner of either
	low, high = np.maximum(a.min((0, 1)), b.min((0, 1))) - gap, np.minimum(a.max((0, 1)), b.max((0, 1))) + gap
	a, b = boxed(a, low, high), boxed(b, low, high)
	if not len(a) or not len(b):
		return False
	for one, other in ((a, b), (b, a)):
		if crosses(one.reshape(-1, 3), np.roll(one, -1, 1).reshape(-1, 3), other):
			return True
	for one, other in ((a, b), (b, a)):
		points = one.reshape(-1, 3)
		points = np.unique(points[((points >= low) & (points <= high)).all(1)], axis=0)
		if len(points) and apart(points, other) <= gap:
			return True
	return False


def floating(parts, gap=GAP):
	# The groups of pieces that touch neither the hull nor anything that does:
	# each its nodes, its box and how far it stands from the rest
	names = [n for n, t in parts.items() if len(t)]
	soup = np.concatenate([parts[n] for n in names])
	owner = np.repeat(np.arange(len(names)), [len(parts[n]) for n in names])
	piece = np.empty(len(soup), int)
	count = 0
	for k in range(len(names)):
		mine = owner == k
		piece[mine] = pieces(soup[mine]) + count
		count = piece[mine].max() + 1
	order = np.argsort(piece, kind="stable")
	soup, piece, owner = soup[order], piece[order], owner[order]
	ends = np.searchsorted(piece, np.arange(count + 1))
	of = [soup[a:b] for a, b in zip(ends, ends[1:])]
	low, high = np.array([t.min((0, 1)) for t in of]), np.array([t.max((0, 1)) for t in of])
	reach = np.array([PROUD if flat(t) else gap for t in of])
	groups = Groups(count)
	# the largest first, so that what stands on them needs no other look
	size = (high - low).max(1)
	for i in np.argsort(-size, kind="stable"):
		near = np.flatnonzero((low <= high[i] + PROUD).all(1) & (high >= low[i] - PROUD).all(1))
		for j in near[np.argsort(-size[near], kind="stable")]:
			if j != i and groups.find(i) != groups.find(j) and touching(of[i], of[j], max(reach[i], reach[j])):
				groups.join(i, j)
	root = np.array([groups.find(i) for i in range(count)])
	hull = root[int(np.argmax([np.prod(h - l) for l, h in zip(low, high)]))]
	held = np.concatenate([of[i] for i in np.flatnonzero(root == hull)])
	out = []
	for r in np.unique(root[root != hull]):
		mine = np.flatnonzero(root == r)
		l, h = low[mine].min(0), high[mine].max(0)
		points = np.unique(np.concatenate([of[i] for i in mine]).reshape(-1, 3), axis=0)[:400]
		wide = 0.1
		while not len(near := boxed(held, l - wide, h + wide)):
			wide *= 3
		off = apart(points, near[:20000])
		out.append({"nodes": sorted({names[owner[ends[i]]] for i in mine}), "low": l, "high": h, "pieces": len(mine), "off": off})
	return out, count


def main():
	model = verify.Model(Path(sys.argv[1]))
	found, count = floating(model.parts())
	wanted = set(sys.argv[2:])
	found = [f for f in found if not all(n.startswith(STOWED) for n in f["nodes"]) and (not wanted or wanted & set(f["nodes"]))]
	for f in sorted(found, key=lambda f: (f["nodes"], f["low"][0])):
		middle, size = (f["low"] + f["high"]) / 2, f["high"] - f["low"]
		print(f"{'+'.join(f['nodes'])}: {f['pieces']} pieces at x {middle[0]:.2f} y {middle[1]:.2f} z {middle[2]:.2f}, {size[0]:.2f} by {size[1]:.2f} by {size[2]:.2f} m, about {f['off'] * 100:.0f} cm off")
	print(f"{count} pieces, {len(found)} groups of them touching nothing that the hull carries")
	sys.exit(1 if found else 0)


if __name__ == "__main__":
	main()
