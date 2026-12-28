# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ships' shared check for surfaces the depth buffer can't tell apart
# (../ford/stacks.py) on the whole of her, some 750,000 triangles, which it
# can't finish in an hour by itself. Its own functions do the judging, on a
# length of her at a time, several side by side; each length runs past the
# next's start by more than the largest place the check can fail measures
# corner to corner, so every such place lies whole in one of them. What
# hides a place is still the whole ship. The shared check measures a place on
# a grid of cells and can miss a strip narrower than one, so such a strip
# counts here by its area and how wide that makes it.
#
# usage: python3 -I fights.py MODEL.glb SHIP.json [--at X0 X1]
import importlib.util
import json
import math
import multiprocessing
import sys
from pathlib import Path

import numpy as np

SCRIPT = Path(__file__).resolve().parent.parent / "ford" / "stacks.py"
spec = importlib.util.spec_from_file_location("stacks", SCRIPT)
stacks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stacks)

STEP = 10.0      # metres of her a turn takes
# metres each runs past the next's start: the corner to corner of the largest square whose needed gap the check looks for
OVER = math.sqrt(2) * math.sqrt(stacks.GAP / stacks.needed(1.0))
WORKERS = 4
STRIP = 1e-4     # m2 of a strip narrower than a cell of the shared check's grid that counts as a place
THIN = 1e-3      # m: one narrower than this fills no pixel from any place a player or the viewer looks from

every, widest = stacks.escapes, stacks.widest


def wide(polygons, masks=None):
	# How far across a place is, a strip the grid has no cell for included
	size = widest(polygons, masks)
	if size > 0:
		return size
	polygons = [p for p in polygons if len(p) > 2]
	if not polygons:
		return 0.0
	areas = [abs(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])) / 2 for p in polygons]
	# each piece by itself, as a triangle of its area and length is high: a strip cut into two is measured whole, one left whole as twice its width, and none thinner for lying far from the next
	broad = max(2 * a / max(np.linalg.norm(p.max(axis=0) - p.min(axis=0)), 1e-9) for a, p in zip(areas, polygons))
	return broad if sum(areas) > STRIP and broad > THIN else 0.0


def escapes(tris, points, direction):
	# The check's own test on the triangles near enough to the points' rays to meet one
	middle, radius = near(tris)
	heart = points.mean(axis=0)
	reach = radius + np.linalg.norm(points - heart, axis=1).max() + 1e-3
	away = middle - heart
	along = away @ direction
	return every(tris[(away * away).sum(axis=1) - along * along <= reach * reach], points, direction)


known = {}


def near(tris):
	# Each triangle's middle and how far its corners lie from it, worked out once for one set
	if known.get("tris") is not tris:
		middle = tris.mean(axis=1)
		known.update(tris=tris, middle=middle, radius=np.linalg.norm(tris - middle[:, None], axis=2).max(axis=1))
	return known["middle"], known["radius"]


def length(turn):
	# The places one length fails, in one pose
	label, start = turn
	tris, nodes, names, uvs, sides, cut, opaque = SHIP[label]
	k = (tris[:, :, 0].max(axis=1) >= start) & (tris[:, :, 0].min(axis=1) <= start + STEP + OVER)
	if not k.any():
		return label, []
	places = stacks.stacks(tris[k], nodes[k], names[k], sides, drawn=stacks.drawer(tris[k], names[k], uvs[k], cut))
	# failing() sorts the see-through paints out of what hides a place: they are out already, and one set serves every place
	return label, [dict(p, points=np.stack([p["points"].min(axis=0), p["points"].max(axis=0)])) for p in stacks.failing(opaque, np.array(["hull"] * len(opaque)), {}, places)]


SHIP = {}


def main():
	args = sys.argv[1:]
	at = [float(v) for v in args[args.index("--at") + 1:][:2]] if "--at" in args else [-95.0, 95.0]
	shown, ship = stacks.verify.Model(args[0]), json.loads(Path(args[1]).read_text())
	sides, cut = stacks.paints(args[0]), stacks.cutouts(args[0])
	for label, posed in stacks.poses(ship).items():
		tris, nodes, names, uvs = stacks.triangles(shown, posed, with_uvs=True)
		SHIP[label] = tris, nodes, names, uvs, sides, cut, tris[np.array([not sides.get(n, (True, False))[1] for n in names])]
	stacks.escapes, stacks.widest = escapes, wide
	turns = [(label, float(start)) for start in np.arange(at[0], at[1], STEP) for label in SHIP]
	found = {}
	with multiprocessing.get_context("fork").Pool(WORKERS) as pool:
		for label, places in pool.imap_unordered(length, turns, chunksize=1):
			for p in places:
				# two lengths see a place the same way but for its ends: the larger reading stands
				key = (p["behind"], p["front"], round(p["gap"], 3), tuple(np.round(p["points"].mean(axis=0)[1:], 1)), tuple(np.round(p["normal"], 1)))
				old = found.get(key)
				if old is None or p["size"] > old[0]["size"]:
					found[key] = p, (old[1] if old else set()) | {label}
				else:
					old[1].add(label)
	for p, labels in sorted(found.values(), key=lambda f: f[0]["gap"] / f[0]["needed"]):
		low, high = np.round(p["points"], 1)
		print(f"FAIL {p['behind'][0]}/{p['behind'][1]} ({'facing the same way' if p['behind'][2] == 'same' else 'its back drawn'}) {p['gap'] * 100:.1f} cm behind {p['front'][0]}/{p['front'][1]}:"
			f" {p['size']:.4f} m across, {p['area'] * 1e4:.1f} cm2, which needs {p['needed'] * 100:.1f} cm; seen {p['seen']}/{p['tried']}, x {low[0]}..{high[0]} y {low[1]}..{high[1]} z {low[2]}..{high[2]} ({', '.join(sorted(labels))})")
	print(f"fights: {len(found)} seen with less gap than their size needs")
	return 1 if found else 0


if __name__ == "__main__":
	sys.exit(main())
