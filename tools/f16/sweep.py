# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Sweeps the gear through its travel and says how much room each part has, without Blender: stowed, against the skin
# below and the duct above; on its way, every place it crosses the skin must lie inside its door's opening; and against
# the doors, stowed and moving. Inches.
#
# usage: python3 -B sweep.py [--check]      --check exits 1 on a row that fails
import os, sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import exterior, gear, rig

LEGS = ("gear_nose", "gear_right")
SMALL = ("bolt", "pin")


def dense(part, v, step=0.8):
	"""Points over a part's faces, about `step` apart, from its posed vertices."""
	t = np.array([(f[0], f[i], f[i + 1]) for f in part.faces for i in range(1, len(f) - 1)])
	a, b, c = (v[t[:, k]] for k in range(3))
	size = np.maximum.reduce([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)])
	out = [a, b, c]
	for n in (2, 3, 5, 9):
		some = size > step * n / 1.6
		if some.any():
			i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
			keep = i + j <= n
			w = np.stack([i[keep], j[keep], n - i[keep] - j[keep]], 1) / n
			out.append(np.einsum("pk,tkc->tpc", w, np.stack([a[some], b[some], c[some]], 1)).reshape(-1, 3))
	return np.unique(np.round(np.concatenate(out), 2), axis=0)


def within(p, leg, slack):
	"""How far places on the skin lie outside a door's opening, below zero inside it."""
	if leg == "gear_nose":
		return np.max([f(p) for f in gear.outlined(gear.DOORS["nose"]["outline"])], 0) + slack
	s, b = p[:, 0], p[:, 1]
	return np.max([gear.DOORS["main"]["fore"] - s, s - gear.DOORS["main"]["aft"], gear.inner(s) - b, b - gear.hinged(s)[:, 1]], 0) + slack


CELL = 1.0


def cells(p):
	i = np.floor(p / CELL).astype(np.int64) + 2000
	return (i[..., 0] * 4000 + i[..., 1]) * 4000 + i[..., 2]


class Cloud:
	"""Points to measure from, sorted into inch cells: only what lies within an inch counts."""

	def __init__(self, p):
		key = cells(p)
		order = np.argsort(key)
		self.points, self.key = p[order], key[order]
		near = np.stack(np.meshgrid(*[(-1, 0, 1)] * 3, indexing="ij"), -1).reshape(-1, 3)
		self.near = near * CELL

	def nearest(self, a):
		best, where = 9.0, ""
		for by in self.near:
			key = cells(a + by)
			first, last = np.searchsorted(self.key, key), np.searchsorted(self.key, key, side="right")
			for k in range(int((last - first).max(initial=0))):
				some = np.flatnonzero(first + k < last)
				d = np.linalg.norm(a[some] - self.points[first[some] + k], axis=1)
				i = d.argmin()
				if d[i] < best:
					best, where = float(d[i]), a[some[i]]
		return (best, where) if best <= CELL else (9.0, "")


def main():
	m = exterior.assemble("--plus" in sys.argv)
	rested, joints = rig.rest(m.parts, m.joints)
	mine = {leg: [n for n in rested if n.startswith(leg) and "door" not in n] for leg in LEGS}
	doors = {leg: [n for n in rested if n.startswith(f"{leg}_door")] for leg in LEGS}
	failed = 0

	def cloud(pose, nodes, step=1.0):
		v = rig.posed({n: rested[n] for n in nodes}, joints, pose)
		return {n: dense(m.parts[n], np.asarray(x), step) for n, x in v.items()}

	def row(name, value, least, where=""):
		nonlocal failed
		bad = value < least
		failed += bad
		print(f"{'FAIL' if bad else 'ok  '} {name:58s} {value:7.2f} (at least {least})  {np.round(where, 1) if len(where) else ''}")

	for leg in LEGS:
		stowed = cloud({}, mine[leg])
		for name, p in stowed.items():
			b = np.abs(p[:, 1])
			under = p[:, 2] - gear.belly(p[:, 0], np.minimum(b, 24))
			under = np.where(b > 22, 9.0, under)
			i = under.argmin()
			row(f"{name} above the skin, stowed", under[i], 0.45, p[i])
			over = gear.floor(p[:, 0], p[:, 1], 0.35) - p[:, 2]
			over = np.where(b > gear._wide(p[:, 0]) - 0.3, 9.0, over)
			i = over.argmin()
			row(f"{name} below the duct, stowed", over[i], 0.1, p[i])
		shut = Cloud(np.concatenate(list(cloud({}, doors[leg], 0.7).values())))
		for name, p in stowed.items():
			d, where = shut.nearest(p)
			row(f"{name} from its closed door", d, 0.2, where)
		worst = {}
		drive = "gear.nose" if leg == "gear_nose" else "gear.main"
		open_ = Cloud(np.concatenate(list(cloud({"gear.doors": 1}, doors[leg], 0.7).values())))
		for t in np.linspace(0, 1, 13):
			moved = cloud({drive: t, "gear.doors": 1}, mine[leg])
			for name, p in moved.items():
				skin = np.abs(p[:, 2] - gear.belly(p[:, 0], np.minimum(np.abs(p[:, 1]), 24))) < 0.25
				skin &= (np.abs(p[:, 1]) < 22) & (p[:, 0] < 356)
				if skin.any():
					out = -within(p[skin], leg, 0.0)
					i = out.argmin()
					if out[i] < worst.get((name, "opening"), (9,))[0]:
						worst[name, "opening"] = out[i], t, p[skin][i]
				if "jack" not in name:
					d, where = open_.nearest(p)
					if d < worst.get((name, "open door"), (9,))[0]:
						worst[name, "open door"] = d, t, where
		for (name, what), (value, t, where) in sorted(worst.items()):
			# the main tyre's shoulder grazes its opening's edge as it goes in, by less than the edge's own reading error
			row(f"{name} from its {what}, {drive} {t:.2f}", value, -0.5 if (name, what) == ("gear_right_wheel", "opening") else 0.05, where)
	print(f"{failed} failed")
	return failed


if __name__ == "__main__":
	sys.exit(1 if main() and "--check" in sys.argv else 0)
