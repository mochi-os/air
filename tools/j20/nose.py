# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# nose.py [--write]: fits the hull ahead of the intakes (facts.json `body`, the lines up to 6.65 m) as one plain form: at
# each of a few stations a dome over the chine, a side nearly flat below it and a round belly. Nine numbers a station, each
# run along the nose on one smooth curve, so nothing the photos do not ask for can wave. The intake's bump, the chin sensor
# and the canopy stand on this skin and are shaped apart. The cowl (fit.py) is held as it is.
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import fit  # noqa: E402
from fit import TABLES, airframe  # noqa: E402

AT = (0.4, 0.9, 1.8, 2.9, 4.0, 5.1, 6.15, 6.65)
LAST = 7.2                                     # where the cowl's own knots take over
SHARE = {"brow": 0.80, "shoulder": 0.55, "sill": 0.28}
NAMES = ("chine_out", "chine_up", "spine", "dome", "keel", "bilge_out", "bilge_up", "belly", "swell")
START = {"dome": 2.0, "belly": 0.15, "swell": 0.02}
SENSOR = (1.7, 2.8)


class Nose(fit.Fit):
	def __init__(self):
		super().__init__()
		self.grid_ = [k[0] for k in self.body["shared"]["keel"]["at"] if 0 < k[0] < LAST]
		line = lambda g, n, c: airframe.curved(self.body[g][n]["at"], c)
		first = {"chine_out": line("shared", "chine", 1), "chine_up": line("shared", "chine", 2), "spine": line("shared", "spine", 2), "keel": line("shared", "keel", 2), "bilge_out": line("shared", "bilge", 1), "bilge_up": line("shared", "bilge", 2)}
		self.q = np.array([[float(first[n](s)) if n in first else START[n] for n in NAMES] for s in AT])
		self.end = [float(first[n](LAST)) if n in first else None for n in NAMES]
		lift = [1 - (float(line("shared", n, 2)(LAST)) - self.end[1]) / (self.end[2] - self.end[1]) for n in SHARE]
		self.end[3] = float(np.median([np.log(max(v, 1e-3)) / np.log(f) for v, f in zip(lift, SHARE.values())]))
		self.end[7], self.end[8] = 0.05, 0.02
		self.origin = {}
		keep = []
		for p in self.points["nose"]:
			if not p[0].startswith(("bump_top", "nose_frame", "lip")):
				keep.append(p)
		keep += [("canopy_apex", 2.685, (0.0, 0.751), 0.012, None), ("canopy_end", 5.95, (0.0, 1.07), 0.02, None)]
		self.points["nose"] = keep
		self.points["cowl"] = []
		self.at = {t: np.array([p[1] for p in self.points[t]]) for t in TABLES}
		self.sharp = {t: [(airframe.HULL if t == "nose" else airframe.COWL).index(p[4] or "keel") for p in self.points[t]] for t in TABLES}
		self.lay(self.q)

	def lay(self, q):
		# The body's lines ahead of the cowl from the few numbers
		s = np.array(self.grid_)
		knots = lambda i: [[0.0, 0.0 if NAMES[i] not in START else q[0, i]]] + [[a, v] for a, v in zip(AT, q[:, i])] + [[LAST, self.end[i]]]
		v = {n: airframe.curved(knots(i))(s) for i, n in enumerate(NAMES)}
		out = {("shared", "chine"): (v["chine_out"], v["chine_up"]), ("shared", "spine"): (0 * s, v["spine"]), ("shared", "keel"): (0 * s, v["keel"]), ("shared", "bilge"): (v["bilge_out"], v["bilge_up"])}
		for n, f in SHARE.items():
			out[("shared", n)] = v["chine_out"] * f, v["chine_up"] + (v["spine"] - v["chine_up"]) * (1 - f ** v["dome"])
		out[("shared", "belly")] = v["bilge_out"] * 0.55, v["keel"] + (v["bilge_up"] - v["keel"]) * v["belly"]
		a, b = np.stack([v["bilge_out"], v["bilge_up"]], -1), np.stack([v["chine_out"], v["chine_up"]], -1)
		d = b - a
		side = np.stack([d[:, 1], -d[:, 0]], -1) * v["swell"][:, None]        # outward, in shares of the side's own length
		for n, f in (("lower", 1 / 3), ("upper", 2 / 3)):
			p = a + d * f + side
			out[("nose", n)] = p[:, 0], p[:, 1]
		for (t, n), (y, z) in out.items():
			index = {k[0]: k for k in self.body[t][n]["at"]}
			for x, i, j in zip(self.grid_, y, z):
				index[x][1:3] = [float(i), float(j)]

	def solve(self, turns=6):
		for n in ("lower", "upper"):
			for k in self.body["nose"][n]["at"]:
				k[3] = 0.6 if k[0] else 0.0
		for n in SHARE:
			for k in self.body["shared"][n]["at"]:
				if k[0] < LAST:
					k[3] = 1.0
		wide = 0.12
		for turn in range(turns):
			self.lay(self.q)
			base = self.grids(("nose",))
			base["cowl"] = self.grids(("cowl",))["cowl"]
			slopes = {t: [np.zeros(b.shape + (self.q.size,), np.float32) for b in base[t]] for t in TABLES}
			for m in range(self.q.size):
				q = self.q.copy()
				q.flat[m] += 1e-4
				self.lay(q)
				for t, g in self.grids(("nose",)).items():
					for whole, a, b in zip(slopes[t], g, base[t]):
						whole[..., m] = (a - b) / 1e-4
			self.lay(self.q)
			v, j, note = self.rows(base, slopes, wide if turn < 3 else 0.06)
			ours = np.array([k[0] == "point" or k[2] < 6.9 for k in note]) & (np.abs(j).sum(1) > 0)
			# the chin sensor hangs below the keel, and is not the skin's
			chin = np.array([k[0] == "outline" and SENSOR[0] < k[2] < SENSOR[1] for k in note])
			under = np.abs(j.reshape(len(j), len(AT), -1)[:, :, 4]).sum(1) > 0
			ours &= ~(chin & under)
			v, j, note = v[ours], j[ours], [k for k, o in zip(note, ours) if o]
			w = 1 / (1 + (v / 2.0) ** 2)
			B, k = [], []
			hold = lambda i, m, value, sigma: (B.append((self.q[i, m] - value) / sigma), k.append(np.eye(self.q.size)[i * len(NAMES) + m] / sigma))
			for i in range(len(AT)):
				hold(i, 3, 2.0, 0.35), hold(i, 7, 0.15, 0.1), hold(i, 8, 0.02, 0.03)
			ends = np.concatenate([[0], AT, [LAST]])
			for m in range(len(NAMES)):   # little bending between the few stations
				for i in range(1, len(ends) - 1):
					a, b, c = ends[i - 1 : i + 2]
					wt = np.array([1 / (b - a), -1 / (b - a) - 1 / (c - b), 1 / (c - b)]) / np.sqrt((c - a) / 2)
					row, val = np.zeros(self.q.size), 0
					for e, x in zip((i - 1, i, i + 1), wt):
						if 1 <= e <= len(AT):
							row[(e - 1) * len(NAMES) + m] += x
							val += x * self.q[e - 1, m]
						elif e > len(AT):
							val += x * self.end[m]
						elif NAMES[m] in START:
							row[m] += x
							val += x * self.q[0, m]
					sigma = (0.5 if NAMES[m] in ("dome", "belly") else 0.05) if NAMES[m] in START else 0.15 if ends[i] < 1.5 else 0.06
					B.append(val / sigma), k.append(row / sigma)
			B, k = np.array(B), np.array(k)
			step = np.linalg.solve((j * w[:, None]).T @ j + k.T @ k + 1e-6 * np.eye(self.q.size), -(j.T @ (v * w)) - k.T @ B).reshape(self.q.shape)
			self.q += np.clip(step, -0.1, 0.1)
			print("turn %d: %d rows, rms %.2f sigma, moved %.3f" % (turn, len(v), np.sqrt((w * v * v).sum() / w.sum()), np.abs(step).max()), flush=True)
		self.lay(self.q)
		return v, note


def main():
	n = Nose()
	v, note = n.solve()
	sigma = {p[0]: p[3] for p in n.points["nose"]}
	left = sorted(((abs(e) * sigma[k[1]], k[1], k[2]) for e, k in zip(v, note) if k[0] == "point"), reverse=True)
	print("points: median %.3f m, nine in ten under %.3f; worst " % (np.median([a for a, *_ in left]), np.quantile([a for a, *_ in left], 0.9)) + ", ".join("%s %.3f at %.1f" % (b, a, s) for a, b, s in left[:16]))
	for name in fit.SKY:
		m = np.array([abs(e) * 0.02 for e, k in zip(v, note) if k[0] == "outline" and k[1] == name])
		if len(m):
			print("outline %-30s %4d pixels, median %.3f m, nine in ten under %.3f" % (name, len(m), np.median(m), np.quantile(m, 0.9)))
	print("aft   " + " ".join("%9s" % x for x in NAMES))
	for s, q in zip(AT, n.q):
		print("%5.2f " % s + " ".join("%9.3f" % x for x in q))
	fit.keep(n.body)


if __name__ == "__main__":
	main()
