# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Moves the body's lines (facts.json `body`, airframe.py) onto the photos: the skin through the points solved or matched
# between photos, just touching each traced outline, near the two three-views' own profiles where no photo looks, and
# with the bending along every line held down.
#
# usage: python3 -B fit.py [--write] [--turns N] [--list yes]     --list prints every point's miss, not only the worst
#
# A section is linear in its lines' places once their rounding is given, so each row's slope comes from two small
# tables: the section's share of each line, and each line's share of its knots. Reads references/research (not in git).
import json, os, sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import numpy as np

import airframe, camera, match, solve  # noqa: E402

RESEARCH = HERE / "references" / "research"
RUNS = {"body": (133, 759, 4.0), "glass": (183, 329, 3.0)}
# Each outline: the skins that make it with the lines it may touch, and the stations it runs between
OUTLINES = {
	"body_top": ({"body": ("shoulder", "spine")}, (131, 760)), "body_bottom": ({"body": ("keel", "side")}, (198, 760)),
	"body_side": ({"body": ("chine", "brow")}, (131, 760)), "canopy_top": ({"glass": ("flank", "crown")}, (183, 329)),
	"canopy_side": ({"glass": ("foot", "crown")}, (183, 329)),
	"tail_cone": ({"body": ("keel", "spine")}, (690, 760)), "tail_cone_top": ({"body": ("shoulder", "spine")}, (640, 760)), "tail_cone_bottom": ({"body": ("keel", "side")}, (640, 760)),
}
# Points of the shared solve that lie on the skin, and how near to it, in
POINTS = {
	"receptacle_fore": 0.4, "receptacle_aft": 0.4, "glass_foot": 0.4, "bow_foot": 0.5, "window_fore": 0.5, "window_low": 0.5, "window_top": 0.6, "hole_upper": 0.5, "hole_lower": 0.5,
	"star": 0.6, "lamp_fore": 0.5, "lamp_aft": 0.5, "strake_fore": 0.5, "vent": 0.5, "canopy_aft": 0.6, "nose_tip": 0.5, "mast_foot": 0.6,
}
GLASS = ("window_top", "bow_top", "canopy_crown", "canopy_aft", "glass_foot")  # those on the glass
APART = ("disc", "scoop", "mast", "belly_mast", "tail_eye", "tail_stub")  # points on parts that stand off the skin
BEND = 0.035  # one sigma of a line's bend: change of slope over a foot


def shares(skin, s):
	"""How far each column of each section follows each line: (stations, lines, columns, 2)."""
	r = skin.corners(s)[..., 2]
	n = len(skin.names)
	unit = np.broadcast_to(np.eye(n)[:, :, None], (n, n, 2))
	return np.stack([airframe.rounded(np.broadcast_to(unit[k], (len(s), n, 2)), r, 4, 2, open=skin.which in airframe.OPEN) for k in range(n)], 1)


def follow(at, column, s):
	"""A line's value at stations and its slope by each knot's own: (stations,), (stations, knots)."""
	p = [list(k) for k in at]
	first = airframe.line(p, column)(s)
	out = np.zeros((len(s), len(p)))
	for k in range(len(p)):
		p[k][column] += 1e-4
		out[:, k] = (airframe.line(p, column)(s) - first) / 1e-4
		p[k][column] -= 1e-4
	return first, out


class Fit:
	def __init__(self):
		self.table = json.loads(json.dumps(airframe.BODY["lines"]))
		self.first = json.loads(json.dumps(self.table))
		self.slot = {}
		for line, entry in self.table.items():
			for k, knot in enumerate(entry["at"]):
				for c in (1, 2):
					if not (c == 1 and line in airframe.MIDDLE):
						self.slot[line, k, c] = len(self.slot)
		self.traces, self.points, self.drawn = self.outlines(), self.places(), self.drawings()

	def outlines(self):
		out, marks = [], solve.load(RESEARCH / "marks")
		extra = RESEARCH / "traces.json"
		if extra.exists():
			for photo, edges in json.loads(extra.read_text()).items():
				marks.setdefault(match.named(photo), {}).setdefault("edges", {}).update(edges)
		crown, belly = (airframe.line(self.table[n]["at"], 2) for n in ("spine", "keel"))
		for photo, entry in marks.items():
			if photo not in match.CAMERAS:
				continue
			c, middle = match.CAMERAS[photo]
			for name, line in entry.get("edges", {}).items():
				bare = name.removesuffix("_left").removesuffix("_right").removesuffix("_port").removesuffix("_starboard")
				if bare not in OUTLINES or len(line) < 4 or f"{photo}:{name}" in airframe.BODY.get("aside", {}):
					continue
				t = np.array(line, float)
				way = np.gradient(t, axis=0)
				normal = np.stack([-way[:, 1], way[:, 0]], 1) / np.linalg.norm(way, axis=1)[:, None]
				# outward is away from the body's middle at the same place
				axis = np.array([[f, 0.5 * (crown(f) + belly(f)) if not bare.startswith("canopy") else crown(f), 0] for f in np.linspace(*OUTLINES[bare][1], 120)])
				q = camera.project(c, np.array([solve.metres(a) for a in axis]), middle)[0]
				near = q[np.linalg.norm(t[:, None] - q[None], axis=2).argmin(1)]
				normal *= np.sign(((t - near) * normal).sum(1))[:, None]
				out.append((photo, name, bare, t, normal))
		return out

	def places(self):
		out = []
		for name, p in json.loads((RESEARCH / "solved.json").read_text())["points"].items():
			bare = name.removesuffix("_left").removesuffix("_right").removesuffix("_port").removesuffix("_starboard")
			if bare in POINTS and name not in airframe.BODY.get("aside", {}):
				s, w, b = p["at"]
				out.append((name, s, np.array([abs(b), w]), float(np.hypot(POINTS[bare], np.mean(p["sigma"][1:])))))
		for file in sorted((RESEARCH / "matches").glob("*.json")):
			for name, seen in json.loads(file.read_text()).items():
				if len(seen) < 2 or name in airframe.BODY.get("aside", {}) or name.startswith(APART):
					continue
				at, off, apart = match.triangulated(seen)
				if off.max() < 1.2 and apart > 10:
					out.append((name, at[0], np.array([abs(at[2]), at[1]]), 0.5 + float(off.max()) / 2))
		return out + [(name, s, np.array([b, w]), near) for name, s, b, w, near in airframe.BODY.get("held", {}).get("skin", {}).get("points", [])]

	def drawings(self):
		"""The two three-views' own readings (drawing.py): [line, column, station, value], loosely held."""
		file = RESEARCH / "drawn.json"
		held = [tuple(r) for r in airframe.BODY.get("held", {}).get("rows", [])]
		read = [tuple(r) for r in json.loads(file.read_text())["body"]] if file.exists() else []
		return held + [r for r in read if not any(r[0] == h[0] and r[1] == h[1] and r[2] < max(k[2] for k in held if k[0] == h[0]) for h in held)]

	def section(self, which, s):
		"""The skin's points at stations (stations, columns, 2) and each one's slope by every slot."""
		skin = airframe.Skin(which, self.table)
		h, own = skin.half(s, 4, 2), shares(skin, s)
		wide = np.zeros((*h.shape, len(self.slot)), np.float32)
		for i, line in enumerate(skin.names):
			for c in (1, 2):
				_, by = follow(self.table[line]["at"], c, s)
				for k in range(by.shape[1]):
					j = self.slot.get((line, k, c))
					if j is not None and by[:, k].any():
						wide[:, :, c - 1, j] += by[:, k, None] * own[:, i, :, c - 1]
		return h, wide

	def rows(self, near):
		value, wide, note = [], [], []
		grids = {}
		for which, (a, b, step) in RUNS.items():
			s = np.arange(a, b + 0.1, step)
			grids[which] = (s, *self.section(which, s))
		for which in RUNS:
			those = [p for p in self.points if (p[0].startswith(GLASS)) == (which == "glass")]
			if not those:
				continue
			h, by = self.section(which, np.array([s for _, s, _, _ in those]))
			for (name, s, p, sigma), h, by in zip(those, h, by):
				a, b = h[:-1], h[1:]
				d = b - a
				f = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
				q = a + d * f[:, None]
				k = np.hypot(*(p - q).T).argmin()
				normal = np.array([d[k, 1], -d[k, 0]]) / max(np.hypot(*d[k]), 1e-9)
				value.append(float((q[k] - p) @ normal) / sigma), wide.append(normal @ (by[k] * (1 - f[k]) + by[k + 1] * f[k]) / sigma), note.append(("point", name, s, sigma))
		for photo, name, bare, t, normal in self.traces:
			c, middle = match.CAMERAS[photo]
			every, tag = [], []
			for which, (first, last) in OUTLINES[bare][0].items():
				s, h, _ = grids[which]
				names = airframe.SKINS[which]
				lo = 0 if first == names[0] else airframe.column(which, first, 4, 2)
				hi = h.shape[1] - 1 if last == names[-1] else airframe.column(which, last, 4, 2)
				i = np.flatnonzero((s >= OUTLINES[bare][1][0]) & (s <= OUTLINES[bare][1][1]))
				ii, jj = (v.ravel() for v in np.meshgrid(i, np.arange(lo, hi + 1), indexing="ij"))
				for side in (1, -1):
					every.append(np.stack([s[ii], h[ii, jj, 1], side * h[ii, jj, 0]], -1))
					tag += [(which, a, b, side) for a, b in zip(ii, jj)]
			every = np.concatenate(every)
			at = np.stack([solve.ORIGIN[0] - every[:, 0], every[:, 1] - solve.ORIGIN[1], every[:, 2]], -1) * solve.INCH
			q, z = camera.project(c, at, middle)
			inch = c[0] / z.mean() * solve.INCH  # pixels an inch
			up = (camera.project(c, at + [0, 1e-3, 0], middle)[0] - q) / 1e-3 * solve.INCH
			out = (camera.project(c, at + [0, 0, 1e-3], middle)[0] - q) / 1e-3 * solve.INCH
			sigma = max(0.35, 2.5 / inch)
			for p, n in zip(t, normal):
				away = q - p
				strip = np.flatnonzero(np.abs(away[:, 0] * n[1] - away[:, 1] * n[0]) < 2.6 * inch)
				if not len(strip):
					continue
				k = strip[(away[strip] @ n).argmax()]
				miss = float(away[k] @ n) / inch
				if abs(miss) > near:
					continue
				which, a, b, side = tag[k]
				by = grids[which][2][a, b]
				value.append(miss / sigma), wide.append((by[1] * (up[k] @ n) + by[0] * (out[k] @ n) * side) / inch / sigma)
				note.append((photo, name, every[k, 0], sigma))
		return np.array(value), np.array(wide), note

	def bends(self):
		"""What holds the lines where no photo does: little bending along each, loosely the first shape, and the drawings."""
		value, wide = [], []

		def add(terms, target, sigma):
			row, v = np.zeros(len(self.slot)), -target
			for (line, k, c), w in terms:
				v += w * self.table[line]["at"][k][c]
				if (line, k, c) in self.slot:
					row[self.slot[line, k, c]] += w
			value.append(v / sigma), wide.append(row / sigma)

		for (line, k, c) in self.slot:
			at, first = self.table[line]["at"], self.first[line]["at"]
			if 0 < k < len(at) - 1:
				a, b, d = (at[m][0] for m in (k - 1, k, k + 1))
				w = np.array([1 / (b - a), -1 / (b - a) - 1 / (d - b), 1 / (d - b)]) / np.sqrt((d - a) / 24)
				own = sum(e * first[m][c] for e, m in zip(w, (k - 1, k, k + 1)))
				blunt = at[k][0] < 160 or at[k][0] > 735
				add([((line, m, c), e) for m, e in zip((k - 1, k, k + 1), w)], own * (1 if blunt else 0.5), BEND * (4 if blunt else 2 if line in airframe.SKINS["glass"] else 1))
			end, tip = k in (0, len(at) - 1), at[k][0] < 150 or at[k][0] > 750          # the blunt ends are held near their first shape, their last rings almost on it: the nose ahead of FS 150 was fitted apart, to finer traces (facts.json `body.nose`), and no outline shows the tail's end alone
			add([((line, k, c), 1)], first[k][c], 0.03 if end else 0.4 if tip else self.table[line].get("loose", 3.0))
		for line, c, s, target, sigma in self.drawn:
			now, by = follow(self.table[line]["at"], c, np.array([s]))
			row = np.zeros(len(self.slot))
			for k in np.flatnonzero(by[0]):
				if (line, k, c) in self.slot:
					row[self.slot[line, k, c]] = by[0, k] / sigma
			value.append((float(now[0]) - target) / sigma), wide.append(row)
		return np.array(value), np.array(wide)

	def run(self, turns):
		for turn in range(turns):
			v, j, note = self.rows(12 if turn < 2 else 5 if turn < 4 else 3)
			w = 1 / (1 + (v / 2.5) ** 2)
			b, k = self.bends()
			A = (j * w[:, None]).T @ j + k.T @ k
			step = np.clip(np.linalg.solve(A + 1e-6 * np.eye(len(A)), -(j.T @ (v * w)) - k.T @ b), -4, 4)
			for (line, i, c), at in self.slot.items():
				self.table[line]["at"][i][c] += float(step[at])
			print(f"turn {turn}: {len(v)} rows, rms {np.sqrt((w * v * v).sum() / w.sum()):.2f} sigma, moved {np.abs(step).max():.2f} in at most", flush=True)
		return self.rows(12)


def option(name, value):
	return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else value


def main():
	fit = Fit()
	v, _, note = fit.run(int(option("--turns", 8)))
	if "--write" in sys.argv:
		path = HERE / "facts.json"
		facts = json.loads(path.read_text())
		facts["body"]["lines"] = {n: {**e, "at": [[round(float(c), 2) for c in k] for k in e["at"]]} for n, e in fit.table.items()}
		path.write_text(json.dumps(facts, indent=1, ensure_ascii=False) + "\n")
	misses = {}
	for e, (kind, name, s, sigma) in zip(v, note):
		misses.setdefault((kind, name), []).append((e * sigma, s))
	points = sorted(((abs(m[0][0]), n, *m[0]) for (kind, n), m in misses.items() if kind == "point"), reverse=True)
	print(f"{len(points)} points: median {np.median([p[0] for p in points]):.2f} in, nine in ten under {np.quantile([p[0] for p in points], 0.9):.2f}")
	for _, n, m, s in points if "--list" in sys.argv else points[:16]:
		print(f"  {n:36} {m:+.2f} at FS {s:.0f}")
	for (photo, name), m in misses.items():
		if photo != "point":
			m = np.array(m)
			print(f"{photo:14} {name:24} {len(m):3} pixels, median {np.median(m[:, 0]):+.2f} in, middle size {np.median(np.abs(m[:, 0])):.2f}, worst {m[np.abs(m[:, 0]).argmax(), 0]:+.1f} at FS {m[np.abs(m[:, 0]).argmax(), 1]:.0f}")


if __name__ == "__main__":
	main()
