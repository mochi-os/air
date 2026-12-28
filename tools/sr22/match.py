# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures the built aircraft against the points the photos fixed (photos.json, solve.py): each one's distance
# from the part it names, an opening's corners from that opening's edge. Those within the plan's precision (Decided 9) and the
# point's own uncertainty pass; the rest are listed, and fail unless facts.json names them under `match` with the reason.
#
# usage: python3 -I match.py [--cache DIR] [--all yes]
import json, sys

sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import look  # noqa: E402  first: it holds numpy to one thread
import numpy as np  # noqa: E402

import build  # noqa: E402
import exterior  # noqa: E402

CLOSE, FAR = 0.5, 1.0   # inches: on windows, doors, cowling and propeller, and over the rest
DOUBT = 1.0   # and a point less sure than this, in any direction, measures nothing
# what a point's name begins with: the patches it lies on (their names' beginnings), whether it is on their edge (or "aft": where they end), its precision;
# or the opening whose straight edges cross there when carried on (marking.md), rounded though its corner is
PARTS = [
	("window_door", "window door", None, CLOSE), ("window_rear_aft", ("window.rear.{}.seal",), True, CLOSE), ("window_rear", "window rear", None, CLOSE),
	("baggage_lock", ("door.baggage",), False, CLOSE), ("baggage_stud", ("body.{}", "door.baggage"), False, CLOSE), ("baggage", "door baggage", None, CLOSE),
	("handle_lock", ("lock.{}",), False, CLOSE), ("handle", ("handle.{}",), False, CLOSE), ("door_hinge", ("door.{}", "body.{}"), False, CLOSE),
	("cowl", ("body.{}", "nose.{}"), False, CLOSE), ("spinner", ("spinner",), False, CLOSE), ("inlet", ("inlet.{}", "nose.{}"), False, CLOSE), ("blade_top", ("twin.",), False, FAR), ("cuff", ("wing.{}",), False, FAR),
	("side_light", ("light.side.",), False, CLOSE), ("exhaust", ("pipe.{}",), False, FAR),
	("bracket_in", ("bracket.0.",), False, FAR), ("bracket_middle", ("bracket.1.",), False, FAR), ("bracket_out", ("bracket.2.",), False, FAR),
	("grab", ("grab.{}",), False, FAR), ("pitot", ("pitot.",), False, FAR), ("ring", ("ring.",), False, FAR), ("roof_puck", ("puck.",), False, FAR), ("dome", ("twin.",), False, FAR),
	("step", ("step.",), False, FAR), ("strake", ("strake.{}",), False, FAR), ("tab_", ("tab.rudder", "rudder"), False, FAR), ("tail_vent", ("louvre.",), False, FAR),
	("tail_fairing", ("hump.{}",), False, FAR), ("tiedown", ("tiedown",), False, FAR), ("whip", ("whip.",), False, FAR), ("whisker", ("whisker.{}",), False, FAR), ("wire", ("wire.",), False, FAR),
	("wing_tab", ("cap.tab.{}",), False, FAR), ("belly_blade_slot", ("blade.belly.", "body.{}"), False, FAR), ("belly_blade_tip", ("blade.belly.",), False, FAR), ("belly_blade", ("strake.{}",), False, FAR), ("belly_rod", ("rod.",), False, FAR),
	("horn_nose", ("horn.{}",), False, FAR), ("wick_out", ("wick.", "tip.{}"), False, FAR), ("rudder_wick", ("wick.rudder", "rudder"), False, FAR),
	("pant_inner", ("pant.main.{}", "leg."), False, FAR), ("pant_main_aft", ("pant.main.{}",), "aft", FAR), ("pant", ("pant.main.{}",), False, FAR), ("contact_main", ("tyre.main.{}",), False, FAR), ("contact_nose", ("tyre.nose",), False, FAR),
	("", ("",), False, FAR),
]
LOADED = ("contact", "pant")   # read standing on the wheels
STANDING = {"oleo.left": 0.076, "oleo.right": 0.076, "oleo.nose": 0.043}


def nearest(p, t):
	"""The least distance from a point to triangles (n, 3, 3)."""
	a, b, c = t[:, 0], t[:, 1], t[:, 2]
	n = np.cross(b - a, c - a)
	n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
	inside = np.ones(len(t), bool)
	low = np.full(len(t), np.inf)
	for u, v in ((a, b), (b, c), (c, a)):
		inside &= (np.cross(v - u, p - u) * n).sum(1) >= 0
		low = np.minimum(low, along(p, u, v))
	return float(np.where(inside, np.abs(((p - a) * n).sum(1)), low).min())


def along(p, u, v):
	d = v - u
	k = np.clip(((p - u) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
	return np.linalg.norm(p - u - d * k[:, None], axis=1)


def rim(points, faces):
	"""A patch's open edges, [start, end]."""
	key = np.unique(np.round(points, 5), axis=0, return_inverse=True)[1].reshape(-1)
	edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
	pair, index, count = np.unique(np.sort(key[edges], 1), axis=0, return_index=True, return_counts=True)
	return points[edges[index[(count == 1) & (pair[:, 0] != pair[:, 1])]]]


def crossing(p, name):
	"""How far a mark lies from the two straight edges either side of an opening's nearest corner, whichever is further."""
	line = exterior.outline(name)
	here = exterior.flat(np.asarray(p, float))
	step = np.roll(line, -1, 0) - line
	way = np.unwrap(np.arctan2(step[:, 1], step[:, 0]))
	n, i = len(line), int(np.linalg.norm(line - here, axis=1).argmin())
	out = []
	for sense in (1, -1):
		at = np.arange(5, 45) * sense   # from 1 in past the corner to 9 in, where the outline turns least over 3 in
		turn = [abs(np.angle(np.exp(1j * (way[(i + k + 15 * sense) % n] - way[(i + k) % n])))) for k in at]
		k = at[int(np.argmin(np.array(turn) + 0.002 * np.abs(at)))]
		a, b = line[(i + k) % n], line[(i + k + 15 * sense) % n]
		d = (b - a) / np.linalg.norm(b - a)
		out.append(abs(d[0] * (here - a)[1] - d[1] * (here - a)[0]))
	return max(out)


def measure(m):
	"""Every solved point: (miss, allowed, name, at, how many photos)."""
	solved = json.loads((HERE / "photos.json").read_text())["points"]
	shape = {}
	for loaded in (False, True):
		pose = exterior.posed(m, STANDING if loaded else {})
		for node, part in m.parts.items():
			for patch, (p, f, _) in part.patches.items():
				q = exterior.metres(p) @ pose[node][:3, :3].T + pose[node][:3, 3]
				shape[loaded, patch] = q / 0.0254, f
	out = []
	for name, v in sorted(solved.items()):
		if not v["photos"]:   # a twin the solver mirrored: no photo saw it
			continue
		if max(v["sigma"]) > DOUBT:
			continue
		side = "left" if name.endswith("_left") else "right"
		start, heads, edge, precise = next(row for row in PARTS if name.startswith(row[0]))
		allowed = precise + float(np.linalg.norm(v["sigma"]))
		if edge is None:
			out.append((crossing(v["at"], heads), allowed, name, v["at"], len(v["photos"])))
			continue
		heads = tuple(h.format(side) for h in heads)
		loaded = name.startswith(LOADED)
		p = exterior.metres(v["at"]) / 0.0254
		best, found = np.inf, False
		for (state, patch), (q, f) in shape.items():
			if state != loaded or not patch.startswith(heads):
				continue
			found = True
			if edge == "aft":
				best = min(best, float(abs(q[np.abs(q[:, 1] - p[1]) < 0.8, 0].min() - p[0])))
			elif edge:
				lines = rim(q, f)
				best = min(best, float(along(p, lines[:, 0], lines[:, 1]).min()))
			elif np.all((p > q.min(0) - best) & (p < q.max(0) + best)):
				t = q[f]
				t = t[((t.min(1) < p + min(best, 30)) & (t.max(1) > p - min(best, 30))).all(1)]
				if len(t):
					best = min(best, nearest(p, t))
		if not found:
			raise SystemExit(f"{name}: the model has none of {heads}")
		out.append((best, allowed, name, v["at"], len(v["photos"])))
	return out


def main():
	words = sys.argv[1:]
	options = {words[i][2:]: words[i + 1] for i in range(0, len(words), 2)}
	rows = measure(look.gathered(build, "sr22t", options.get("cache"))[0])
	known = exterior.FACTS.get("match", {})
	misses = np.array([r[0] for r in rows])
	print(f"{len(rows)} points: median miss {np.median(misses):.2f} in ({np.median(misses) * 25.4:.0f} mm), nine in ten within {np.quantile(misses, 0.9):.2f} in ({np.quantile(misses, 0.9) * 25.4:.0f} mm)")
	bad = 0
	for miss, allowed, name, at, count in sorted(rows, reverse=True):
		over = miss > allowed
		if over or options.get("all"):
			why = known.get(name, "")
			bad += over and not why
			print(f"{'MISS' if over and not why else 'known' if over else 'ok'} {name}: {miss:.2f} in ({miss * 25.4:.0f} mm), allowed {allowed:.2f}, {count} photos, at {at} {why}")
	for name in set(known) - {r[2] for r in rows if r[0] > r[1]} - {"note"}:
		print(f"known miss that no longer misses: {name}")
		bad += 1
	return bool(bad)


if __name__ == "__main__":
	sys.exit(main())
