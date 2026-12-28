# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Looks along the body's skin, from above and square from each side, for what a polished surface shows and no hole or misplaced edge
# does: a fold or a wave, where the way the skin's shading turns along the body changes within a couple of inches, and one painted
# skin lying a hair over another, whose facets come through each other as patches. And that the faces the registration is drawn on
# stand clear of the skin once it is thinned, which came through the letters as slits.
#
# The two aircraft share this skin, so it is made once, without what stands on it: half a minute.
#
# usage: python3 -I smooth.py
import sys

sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import look  # noqa: E402  first: it holds numpy to one thread
import numpy as np  # noqa: E402

import build  # noqa: E402
import fewer  # noqa: E402
import exterior  # noqa: E402

INCH = 0.0254
STEP, SPAN = 0.25, 8   # inches between the places looked at, and how many of them the turn is taken over, before and after
FOLD = 2.5   # degrees the turn over one span may differ from the next's. The body as first shown, which stepped in at FS 248, came to 10.3; as faired it comes to 1.4
EDGE = 3   # places left out beside whatever cuts the skin
NEAR, FACING = 0.1, 0.35   # inches: skins nearer than this lie on one another; and how squarely a skin must face the view to be judged in it
CLEAR = 0.04   # inches the letters' faces stand off the thinned skin, at the least
TAIL = 230, 326   # the stations the three skins below meet over
OUTER = ("body", "dorsal", "fin")   # what is one smooth skin to the eye: the body, the fin's fairing, and the fin
VIEWS = {   # by view, the stations looked over; the span across them; and what of that is the body's own, clear of the fin's fairing, whose foot turns by design: photos r-flaps, n-g7-left, p-g7-left and m-g6-right show the top line's corner where it leaves the body, about FS 252
	"above": ((140, 300), (-26, 26), lambda s, t: np.abs(t) > np.where(s < 247, -1, np.minimum(5 + (s - 247) * 0.05, 7))),
	"right": ((140, 284), (92, 108), lambda s, t: t < 108),
	"left": ((140, 284), (92, 108), lambda s, t: t < 108),
}


def square(places, normals, view, field):
	"""The faces seen square on from a view's side over a field of stations and what lies across them, on an even grid of [across, station]: how high the nearest stands toward the eye, in
	inches, and the way its shading faces there."""
	(first, last), (low, high) = field
	s, w, b = 145 - places[..., 0] / INCH, 90 + places[..., 1] / INCH, places[..., 2] / INCH
	across, up = (b, w) if view == "above" else (w, b if view == "right" else -b)
	spots = np.stack([(s - first) / STEP, (across - low) / STEP, up], -1)
	size = int((last - first) / STEP), int((high - low) / STEP)
	eye = places.mean((0, 1)) + 1e5 * {"above": np.array([0, 1.0, 0]), "right": np.array([0, 0, 1.0]), "left": np.array([0, 0, -1.0])}[view]
	kept = look.PAINT.copy()
	look.PAINT["soup"] = None
	look.draw(places, np.zeros((len(places), 3)), lambda _: (spots[..., :2].reshape(-1, 2), 1e4 - spots[..., 2].reshape(-1)), eye, size)
	which = look.PAINT["which"]
	look.PAINT.clear()
	look.PAINT.update(kept)
	y, x = np.nonzero(which >= 0)
	p, q, r = (spots[which[y, x], i] for i in range(3))
	size = (q[:, 0] - p[:, 0]) * (r[:, 1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (r[:, 0] - p[:, 0])
	size = np.where(np.abs(size) < 1e-9, 1e-9, size)
	u = ((x + 0.5 - p[:, 0]) * (r[:, 1] - p[:, 1]) - (y + 0.5 - p[:, 1]) * (r[:, 0] - p[:, 0])) / size
	v = ((q[:, 0] - p[:, 0]) * (y + 0.5 - p[:, 1]) - (q[:, 1] - p[:, 1]) * (x + 0.5 - p[:, 0])) / size
	flat = np.stack([1 - u - v, u, v], 1)   # the face's own plane at the middle of the place, which may lie just past its edge
	weight = np.clip(flat, 0, 1)
	weight /= weight.sum(1)[:, None]
	way, height = np.zeros((*which.shape, 3)), np.full(which.shape, np.nan)
	n = (normals[which[y, x]] * weight[..., None]).sum(1)
	way[y, x] = n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
	height[y, x] = (spots[which[y, x], :, 2] * flat).sum(1)
	return height, way


def facing(way, view):
	"""Where a skin's outside is seen, and squarely enough to be judged."""
	return way @ {"above": (0, 1, 0), "right": (0, 0, 1), "left": (0, 0, -1)}[view] > FACING


def skin():
	"""The body, its openings cut, and the tail: the shape, and its faces."""
	m = exterior.Model()
	for part in (exterior.fuselage, exterior.openings, exterior.tail):
		part(m)
	return m, build.faces(m)


def skins(soup):
	"""The painted faces of each of OUTER, by its name."""
	first, paint = np.array([p.split(".")[0] for p in soup.patch]), np.array(soup.paint)
	fixed = np.array(soup.node) == "airframe"
	return {name: np.flatnonzero(fixed & (first == name) & np.isin(paint, ("paint", "white"))) for name in OUTER}


def folds(soup, places=None):
	"""By view, the most the skin's turn over one SPAN differs from its turn over the next, degrees, and where: [FS, WL or BL]."""
	places = soup.places if places is None else places
	mine = np.concatenate(list(skins(soup).values()))
	out = {}
	for view, (*field, own) in VIEWS.items():
		(first, _), (low, _) = field
		_, way = square(places[mine], soup.normals[mine], view, field)
		n, on = way, facing(way, view)
		on[[0, -1]] = on[:, [0, -1]] = False
		for _ in range(EDGE):   # an opening's rim is an edge by design
			on[1:-1, 1:-1] &= on[:-2, 1:-1] & on[2:, 1:-1] & on[1:-1, :-2] & on[1:-1, 2:]
			n[1:-1, 1:-1] = (4 * n[1:-1, 1:-1] + n[:-2, 1:-1] + n[2:, 1:-1] + n[1:-1, :-2] + n[1:-1, 2:]) / 8   # a round corner turns by degrees between two places
		bend = np.degrees(np.linalg.norm(n[:, 2 * SPAN:] - 2 * n[:, SPAN:-SPAN] + n[:, :-2 * SPAN], axis=2))
		s, t = np.meshgrid(first + (np.arange(bend.shape[1]) + SPAN + 0.5) * STEP, low + (np.arange(bend.shape[0]) + 0.5) * STEP)
		judged = on[:, 2 * SPAN:] & on[:, SPAN:-SPAN] & on[:, :-2 * SPAN] & own(s, t)
		if judged.sum() < 2000:
			raise ValueError(f"{view}: only {judged.sum()} places of the skin seen")
		bend[~judged] = 0
		i = np.unravel_index(bend.argmax(), bend.shape)
		out[view] = float(bend[i]), (round(float(s[i]), 1), round(float(t[i]), 1))
	return out


def doubled(soup, places=None):
	"""Each two of the skins that lie on one another, in any view: how many square inches of them, and where."""
	places = soup.places if places is None else places
	parts, out = skins(soup), {}
	for view in VIEWS:
		field = TAIL, (-12, 12) if view == "above" else (96, 140)
		(first, _), (low, _) = field
		seen = {name: square(places[mine], soup.normals[mine], view, field) for name, mine in parts.items()}
		for i, a in enumerate(OUTER):
			for b in OUTER[i + 1:]:
				close = (np.abs(seen[a][0] - seen[b][0]) < NEAR) & facing(seen[a][1], view) & facing(seen[b][1], view)
				close[1:-1, 1:-1] &= close[:-2, 1:-1] & close[2:, 1:-1] & close[1:-1, :-2] & close[1:-1, 2:]   # a joint's own line is a place wide
				close[[0, -1]] = close[:, [0, -1]] = False
				if close.sum() > out.get((a, b), (0,))[0] / STEP ** 2:
					y, x = np.nonzero(close)
					out[a, b] = float(close.sum() * STEP ** 2), view, (round(float(first + np.median(x) * STEP), 1), round(float(low + np.median(y) * STEP), 1))
	return out


def clearance(m, soup):
	"""The least the registration's faces stand off the skin, inches, by side, and where: [FS, WL]. The skin as thinned."""
	points, faces, normals, _ = exterior.lettering(m)
	letters, ways = exterior.metres(points)[faces], (normals * [-1, 1, 1])[faces]
	mine, out = skins(soup)["body"], {}
	for view in ("right", "left"):
		field = (226, 285), (84, 112)
		here = letters[:, :, 2].mean(1) * (1 if view == "right" else -1) > 0
		over, way = square(letters[here], ways[here], view, field)
		under, _ = square(soup.places[mine], soup.normals[mine], view, field)
		gap = np.where(facing(way, view) & np.isfinite(under), over - under, np.inf)
		if np.isfinite(gap).sum() < 5000:
			raise ValueError(f"{view}: only {np.isfinite(gap).sum()} places of the registration's faces seen")
		i = np.unravel_index(gap.argmin(), gap.shape)
		out[view] = float(gap[i]), (round(float(226 + i[1] * STEP), 1), round(float(84 + i[0] * STEP), 1))
	return out


def main():
	(m, soup), bad = skin(), False
	for view, (most, at) in folds(soup).items():
		print(f"seen from {'above' if view == 'above' else 'its ' + view}: the skin's turn changes by {most:.1f} degrees at most, at {at}")
		bad |= most > FOLD
	for (a, b), (much, view, at) in doubled(soup).items():
		print(f"{a} and {b} lie on one another over {much:.1f} square inches, seen from {view}, about {at}")
		bad = True
	fewer.simpler(soup, build.room(soup), step=build.STEP)
	for side, (least, at) in clearance(m, soup).items():
		print(f"the registration on the {side} stands at least {least:.3f} in off the skin, at {at}")
		bad |= least < CLEAR
	return bad


if __name__ == "__main__":
	sys.exit(main())
