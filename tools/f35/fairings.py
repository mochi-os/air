# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Fits the gun's and the small inlet's fairings (facts.json `fairings`) to the photos, over the body as it stands: run after fit.py, which
# moves the skin under them. Their marked corners are met in place, and the gun's upper outline in the two photos that see it against the body.
#
# usage: python3 -B fairings.py [--write]
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np

import airframe
import look

SURFACE, CREST = "references/research/surface-2026-12-23/points.json", "references/research/fairings-2026-12-23/crest.json"
SOLVE = "references/research/solve-2026-12-22/all.json"
BODY = airframe.Body("cowl")
FOOT = {"gun": 5.0, "inlet": 3.0}        # how far from what it was a foot or a crest may lie before it costs an inch's miss


def load(path):
	return json.load(open(os.path.join(HERE, path)))


def top(s, y):
	out = []
	for h, v in zip(BODY.half(np.asarray(s, float)), y):
		upper = h[int(np.argmax(h[:, 0])) :][::-1]
		out.append(np.interp(v, np.maximum.accumulate(upper[:, 0]), upper[:, 1]))
	return np.array(out)


def marked(name):
	# The triangulated corners that stand on a fairing: (names, places with outward positive)
	found = {n: e["at"] for n, e in load(SURFACE).items()}
	found.update({n: [p[0], abs(p[1]), p[2]] for n, p in load(SOLVE)["points"].items()})
	begin = ("gun",) if name == "gun" else ("inlet", "shoulder_inlet")
	names = sorted(n for n in found if n.startswith(begin))
	return names, np.array([found[n] for n in names], float)


def main():
	facts = json.load(open(os.path.join(HERE, "facts.json")))
	for name, side in (("gun", 1), ("inlet", -1)):
		was = np.array(facts["fairings"][name]["stations"], float)
		names, places = marked(name)
		base = top(places[:, 0], places[:, 1])
		s = np.unique(np.concatenate([np.arange(was[0, 0] + 1, was[-1, 0], 2.5)]))
		y = np.arange(44, 71, 0.5)
		sheet = np.stack(np.broadcast_arrays(s[:, None], y[None], np.stack([top(np.full(len(y), v), y) for v in s])), -1)
		views = []
		if name == "gun":
			for photo, line in load(CREST).items():
				proj, _, _ = look.through(photo)
				inch = np.linalg.norm(np.diff(proj(np.array([[240, 60, 15.0], [240, 60, 16.0]]))[0], axis=0))
				views.append((photo, proj, np.array(line, float), inch))

		def raised(p, x):
			airframe.FACTS["fairings"][name]["stations"] = laid(x).tolist()
			return airframe.swollen(p, side)

		def laid(x):
			x = x.reshape(-1, 4)
			return np.column_stack([was[:, 0], x])

		def crests(x):
			out, g = [], raised(sheet, x)
			for photo, proj, line, inch in views:
				q = proj(g.reshape(-1, 3))[0].reshape(g.shape[:2] + (2,))
				q[g[..., 1] < 53] = np.nan        # inboard is the body's own rise, not the fairing's outline
				k = np.nanargmin(q[..., 1], 1)
				at = q[np.arange(len(q)), k]
				order = np.argsort(at[:, 0])
				out.append((np.interp(line[:, 0], at[order, 0], at[order, 1]) - line[:, 1]) / inch)
			return out

		def misses(x):
			r = laid(x)
			points = raised(np.column_stack([places[:, :2], base]), x)[:, 2] - places[:, 2]
			d = np.diff(r[:, 1:], axis=0) / np.diff(r[:, 0])[:, None]
			bend = np.diff(d, axis=0)[name == "inlet" :] * [8, 8, 8, 3]        # the small inlet's front is a step
			return np.concatenate([points / 0.4, *(c / 0.4 for c in crests(x)), bend.ravel(), ((r - was)[:, 1:4] / FOOT[name]).ravel(), (r[[0, -1], 4]) * 20, np.minimum(r[:, 4], 0) * 20,
				np.minimum(r[:, 2] - r[:, 1] - 4, 0) * 4, np.minimum(r[:, 3] - r[:, 2] - 4, 0) * 4])

		x = was[:, 1:].ravel()
		before = raised(np.column_stack([places[:, :2], base]), x)[:, 2] - places[:, 2], crests(x)
		cost, damp = (misses(x) ** 2).sum(), 1.0
		for _ in range(40):
			e = misses(x)
			J = np.stack([(misses(x + d) - e) / 1e-3 for d in np.eye(len(x)) * 1e-3], 1)
			step = np.linalg.solve(J.T @ J + damp * np.eye(len(x)), -J.T @ e)
			new = (misses(x + step) ** 2).sum()
			if new < cost:
				done = cost - new < 1e-3 * cost
				x, cost, damp = x + step, new, damp / 4
				if done:
					break
			else:
				damp *= 5
		after = raised(np.column_stack([places[:, :2], base]), x)[:, 2] - places[:, 2], crests(x)
		print(f"{name}: corners {np.median(abs(before[0])):.2f} in median, {abs(before[0]).max():.2f} most; now {np.median(abs(after[0])):.2f}, {abs(after[0]).max():.2f}")
		for (photo, *_), a, b in zip(views, before[1], after[1]):
			print(f"  {photo} outline {np.round(a, 1).tolist()} now {np.round(b, 1).tolist()}")
		for n, p, v in zip(names, places, after[0]):
			if abs(v) > 0.5:
				print(f"  {n} s {p[0]:.0f} y {p[1]:.0f}: {v:+.2f}")
		facts["fairings"][name]["stations"] = np.round(laid(x), 2).tolist()
		print("  " + str(facts["fairings"][name]["stations"]))
	if "--write" in sys.argv and airframe.JET != "f35a":
		sys.exit("the fit writes the A's own lines (facts.json): a variant's go in its file by hand")
	if "--write" in sys.argv:
		facts["fairings"]["note"] = "Fitted by fairings.py over the fitted body to the triangulated corners of the gun's door and vent and of the inlet's grilles (surface-2026-12-23), and the gun's to its upper outline in dvids-8445966 and 9744865 (fairings-2026-12-23)."
		with open(os.path.join(HERE, "facts.json"), "w") as f:
			json.dump(facts, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
	main()
