# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Looks at the aircraft from all round for a face seen from its inside: a hole, a slit or a part wound the wrong way. The panes are
# left out, so the cabin is looked into as well. Names each part so seen, with where and how much. The first share of the views also
# looks for a part that nothing holds up, and for a small part whose middle is left open.
#
# usage: python3 -I check.py [--variant sr22|sr22t] [--cache DIR] [--pose drive=value,...] [--part K/N]
import math, sys

sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import look  # noqa: E402  first: it holds numpy to one thread
import numpy as np  # noqa: E402

import build  # noqa: E402
import exterior  # noqa: E402

ALLOWED = 3   # pixels of one part in one view, counting only those in a block of four: a line one wide is an edge's own rounding
PLACES = [(FS, WL, BL, away) for FS, WL, BL, away in ((190, 100, 0, 620), (75, 95, 0, 190), (150, 108, 0, 190), (150, 85, 45, 260), (165, 100, 190, 150), (315, 120, 0, 230))]
TOUCH, LARGE = 0.12, 40   # inches: parts nearer than this touch, and one longer than this needs nothing to hold it
PRICK = 0.3   # inches: the widest hole looked for by its edges alone
WIDTH, SURE, POWER, GROWN = 480, 60, 6, 6   # pixels across; what needs no second look; how much closer that is; and how many times more a gap shows there, of the 36 it would whole
BEHIND = 0.0005   # metres: how far apart two faces laid in one plane are told
WAYS = [(azimuth, elevation) for elevation in (-55, -15, 12, 45, 80) for azimuth in range(15, 360, 45)]


def seen(soup, places, views):
	"""The parts seen from their inside in some views, each with where and how much."""
	places = places.copy()
	places[np.isin(np.array(soup.paint), ("glass", "lens"))] = 0
	normal = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	patches, part = np.unique(np.array(soup.patch), return_inverse=True)
	corners = np.round(places * 1e5).astype(np.int64)
	order = np.lexsort(corners.transpose(2, 0, 1))
	way = np.linalg.det(np.eye(3)[order]) > 0
	_, same = np.unique(np.take_along_axis(corners, order[..., None], 1).reshape(len(places), -1), axis=0, return_inverse=True)
	ways = np.zeros((same.max() + 1, 2), bool)
	ways[same.ravel(), way.astype(int)] = True
	lined = ways.all(1)[same.ravel()]   # a face with another on the same three corners, wound the other way: one of the two always faces the eye
	look.PAINT["soup"] = soup
	look.painted = lambda: None

	def behind(numbers):
		"""The faces seen from behind in a view, a pixel each, and the eye."""
		azimuth, elevation, away, *target = numbers[:6]
		a, e = math.radians(azimuth), math.radians(elevation)
		eye = look.metres(target) + away * 0.0254 * np.array([math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
		middle = places.mean(1)
		turned = (((eye - middle) * normal).sum(1) < 0) & ~lined
		stood = places.copy()   # a face turned away stands a hair further off, so that where two lie in one plane the one facing the eye is seen, as the game draws it
		off = middle[turned] - eye
		stood[turned] += (off / np.linalg.norm(off, axis=1)[:, None] * BEHIND)[:, None]
		look.around((stood, np.zeros((len(places), 3))), numbers, WIDTH)
		which, eye = look.PAINT["which"], look.PAINT["eye"]
		back = np.append(turned, False)[which]
		block = back[1:, 1:] & back[1:, :-1] & back[:-1, 1:] & back[:-1, :-1]
		thick = np.zeros_like(back)
		for i, j in ((0, 0), (0, 1), (1, 0), (1, 1)):
			thick[i:i + block.shape[0], j:j + block.shape[1]] |= block
		return np.where(thick, which, -1), eye

	found = {}
	for (s, w, b, away), (azimuth, elevation) in views:
		which, eye = behind([azimuth, elevation, away, s, w, b])
		count = np.bincount(part[which[which >= 0]], minlength=len(patches))
		for i in np.nonzero(count > ALLOWED)[0]:
			y, x = np.nonzero((which >= 0) & (part[which] == i))
			n = np.argmin(np.abs(y - np.median(y)) + np.abs(x - np.median(x)))
			at = through(eye, (s, w, b), x[n], y[n], away)
			if count[i] < SURE:   # a few pixels: a gap grows with the power, an edge's rounding does not
				near = behind([*at[0], away, *at[1], 85 * POWER])[0]
				if ((near >= 0) & (part[near] == i)).sum() < GROWN * count[i]:
					continue
			middle = places[which[y, x]].mean((0, 1))
			found.setdefault(str(patches[i]), []).append((int(count[i]), azimuth, elevation, [round(float(v), 1) for v in (145 - middle[0] / 0.0254, 90 + middle[1] / 0.0254, middle[2] / 0.0254)]))
	return found


def loose(soup, places):
	"""The small parts that hang in the air: no chain of parts within TOUCH of one another leads from them to a large one."""
	names, part = np.unique(np.array(soup.patch), return_inverse=True)
	t = places / 0.0254
	order = np.argsort(part, kind="stable")
	own = np.split(order, np.searchsorted(part[order], np.arange(1, len(names))))
	boxes = [(t[k].min(1), t[k].max(1)) for k in own]
	low, high = np.array([b[0].min(0) for b in boxes]), np.array([b[1].max(0) for b in boxes])
	held = np.linalg.norm(high - low, axis=1) >= LARGE

	def meet(i, j):
		"""Whether some face of part i comes within TOUCH of one of part j's: looked for coarsely, then finely."""
		between = np.maximum(low[i], low[j]) - TOUCH, np.minimum(high[i], high[j]) + TOUCH
		mine, other = (t[own[n]][((boxes[n][0] < between[1]) & (boxes[n][1] > between[0])).all(1)] for n in (i, j))
		if not len(mine) or not len(other):
			return False
		first, last = other.min(1) - TOUCH, other.max(1) + TOUCH
		for step in (1.0, TOUCH):
			points = scattered(mine, step)
			points = points[((points > between[0]) & (points < between[1])).all(1)]
			for some in np.array_split(points, len(points) * len(other) // 1000000 + 1):
				p, f = np.nonzero(((some[:, None] > first) & (some[:, None] < last)).all(2))
				if len(f) and (apart(some[p], other[f]) < TOUCH).any():
					return True
		return False

	tried = set()
	while True:   # outward from the large parts, a layer at a time
		more = []
		for i in np.nonzero(~held)[0]:
			for j in np.nonzero(held & (low < high[i] + TOUCH).all(1) & (high > low[i] - TOUCH).all(1))[0]:
				if (i, j) not in tried:
					tried.add((i, j))
					if meet(i, j):
						more.append(i)
						break
		if not more:
			return [str(names[i]) for i in np.nonzero(~held)[0]]
		held[more] = True


def pricked(soup, places):
	"""The parts with a hole of their own no wider than PRICK: a ring of open edges, all one part's, however small to be seen from afar."""
	node, name = np.array(soup.node), np.array(soup.patch)
	out = set()
	for n in np.unique(node):
		mine = np.flatnonzero(node == n)
		spots, corner = np.unique(np.round(places[mine].reshape(-1, 3) / 0.0254, 4), axis=0, return_inverse=True)
		corner = corner.reshape(-1, 3)
		ends = np.concatenate([corner, np.roll(corner, -1, 1)]).reshape(2, -1)
		face = np.repeat(np.arange(len(mine)), 3)
		real = ends[0] != ends[1]
		ends, face = np.sort(ends[:, real], 0), face[real]
		_, first, count = np.unique(ends[0] * len(spots) + ends[1], return_index=True, return_counts=True)
		lone = first[count == 1]
		group = np.arange(len(spots))   # of the open edges, those that hang together
		while True:
			least = np.minimum(group[ends[0, lone]], group[ends[1, lone]])
			was = group.copy()
			for side in ends[:, lone]:
				np.minimum.at(group, side, least)
			if (group == was).all():
				break
		for g in np.unique(group[ends[0, lone]]):
			edges = lone[group[ends[0, lone]] == g]
			round_ = spots[np.unique(ends[:, edges])]
			parts = np.unique(name[mine][face[edges]])
			if len(edges) > 4 and len(parts) == 1 and TOUCH / 100 < np.linalg.norm(np.ptp(round_, axis=0)) < PRICK:
				out.add(str(parts[0]))
	return sorted(out)


def scattered(t, step):
	"""Points over some triangles, no further apart than a step."""
	out = []
	size = np.ceil(np.linalg.norm(t - np.roll(t, 1, 1), axis=2).max(1) / step).astype(int).clip(1, 200)
	for n in np.unique(size):
		i, j = np.nonzero(np.add.outer(np.arange(n + 1), np.arange(n + 1)) <= n)
		weight = np.stack([i, j, n - i - j], 1) / n
		out.append(np.einsum("pk,tkd->tpd", weight, t[size == n]).reshape(-1, 3))
	return np.concatenate(out)


def apart(p, t):
	"""How far each point is from its own triangle."""
	a, b, c = t[:, 0], t[:, 1], t[:, 2]
	best = np.full(len(p), np.inf)
	for u, v in ((a, b), (b, c), (c, a)):   # its edges
		e = v - u
		k = np.clip(((p - u) * e).sum(1) / np.maximum((e * e).sum(1), 1e-12), 0, 1)
		best = np.minimum(best, np.linalg.norm(p - u - e * k[:, None], axis=1))
	n = np.cross(b - a, c - a)
	size = np.linalg.norm(n, axis=1)
	n = n / np.maximum(size, 1e-12)[:, None]
	inside = size > 1e-9
	for u, v in ((a, b), (b, c), (c, a)):
		inside &= (np.cross(v - u, p - u) * n).sum(1) >= 0
	return np.where(inside, np.minimum(best, np.abs(((p - a) * n).sum(1))), best)


def through(eye, target, x, y, away):
	"""Where a pixel of a view looks: the bearing and elevation of the same line of sight, and a point along it [FS, WL, BL]."""
	way = look.metres(target) - eye
	way /= np.linalg.norm(way)
	right = np.cross(way, [0, 1, 0])
	right /= np.linalg.norm(right)
	d = way * WIDTH * 85 / 36 + right * (x + 0.5 - WIDTH / 2) - np.cross(right, way) * (y + 0.5 - WIDTH * 5 / 16)
	d /= np.linalg.norm(d)
	at = eye + d * away * 0.0254
	return (math.degrees(math.atan2(-d[2], -d[0])), math.degrees(math.asin(-d[1]))), (145 - at[0] / 0.0254, 90 + at[1] / 0.0254, at[2] / 0.0254)


def main():
	words = sys.argv[1:]
	options = {words[i][2:]: words[i + 1] for i in range(0, len(words), 2)}
	m, soup = look.gathered(build, options.get("variant", "sr22t"), options.get("cache"))
	pose = {k: float(v) for k, v in (one.split("=") for one in options.get("pose", "").split(",") if one)}
	node, places = np.array(soup.node), soup.places.copy()
	for name, matrix in exterior.posed(m, pose).items():
		places[node == name] = places[node == name] @ matrix[:3, :3].T + matrix[:3, 3]
	k, n = (int(v) for v in options.get("part", "1/1").split("/"))
	hung = loose(soup, places) if k == 1 else []
	for name in hung:
		print(f"{name}: nothing holds it")
	open_ = pricked(soup, places) if k == 1 else []
	for name in open_:
		print(f"{name}: its middle is left open")
	views = [(p, w) for p in PLACES for w in WAYS][k - 1::n]
	found = seen(soup, places, views)
	for name, views_ in sorted(found.items(), key=lambda q: -max(v[0] for v in q[1])):
		c, azimuth, elevation, at = max(views_)
		print(f"{name}: seen from inside in {len(views_)} views, most {c} pixels from {azimuth},{elevation} at {at}")
	print(f"{len(views)} views, {len(found)} parts" + (f", {len(hung)} loose, {len(open_)} open" if k == 1 else ""))
	return bool(found or hung or open_)


if __name__ == "__main__":
	sys.exit(main())
