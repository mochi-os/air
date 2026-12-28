# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# fit.py [--write]: moves the body's lines (facts.json `body`) onto the photos: the skin through the solved points, and just
# touching each photo's outline, with bending along each line and across the sections held down. Prints what is left: points
# by distance, outlines by photo. The points, cameras and outlines are in references/research (not in git).
import json, os, sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
sys.dont_write_bytecode = True
import airframe, camera  # noqa: E402

airframe.SPLIT, airframe.RUN = 4, 2   # half the columns are enough to fit by

RESEARCH = os.path.join(HERE, "references", "research")
CUTS = os.path.join(RESEARCH, "outlines-2026-12-23")
SOLVED = json.load(open(os.path.join(HERE, "photos.json")))
SKY = ("p23", "p942", "p947")
# Parts of each cut's rim that are not the body's: x0, y0, x1, y1, and which way they face (every way, up or down)
IGNORE = {
	"p23": [(2050, 0, 3277, 1010, "up"), (0, 0, 1870, 2168, "")],                                           # the canopy and the light top went with the sky
	"p942": [(0, 0, 3150, 2260, "down"), (0, 0, 1240, 2260, ""), (3280, 884, 3840, 1200, "")],              # the nose's dark underside was lost: traced instead
	"p947": [(0, 0, 1960, 2260, "down"), (0, 0, 1000, 2260, ""), (2300, 1500, 3600, 2260, ""), (2940, 1138, 3840, 1500, ""), (2400, 1240, 3080, 1500, "")],   # and the open nose door
}
HALO = 0.5         # pixels of the cut's own picture the cut stands outside the aircraft
BEND = 0.035       # a line's bend, one sigma: slope a metre, over a metre
END = 15.3         # the body's last ring: the skin's end at the nozzles
# Points on the skin, by the start of their names, and the sharp line each corner lies on
ON = ("radome_edge", "strip_nose", "window_side", "window_high", "window_low", "window_shoulder", "probe_door", "patch", "frame", "sill", "canopy", "bow_top", "bow_foot", "triangle", "strip_intake", "chevron", "diverter", "nose_doors", "nose_panel", "bay_", "hook_front", "hook_panel", "spine_door", "spine_bulge", "vane_right")
OFF = ("nose_doors", "bay_corner_aft", "sill_low", "fin_cap", "window_shoulder_bottom", "window_shoulder_top", "nose_fitting")
CORNER = {"intake_tip": "edge", "intake_notch": "chine", "wing_root_front": "edge"}
TABLES = ("nose", "cowl")
GROUPS = ("shared", "nose", "cowl")
STEP = 0.1


def knots(body):
	# Every number that may move: (group, line, knot, column)
	out = []
	for t in GROUPS:
		for n in body[t]:
			for k, v in enumerate(body[t][n]["at"]):
				if v[0] < 0.01 or v[0] > 4.9 and (t == "nose" or n == "heel" and v[0] < 6):      # the bump and the heel are set from p959
					continue
				out += [(t, n, k, c) for c in ((2,) if n in ("keel", "spine") else (1, 2))]
	return out


def stations(t):
	return np.round(np.arange(0.1, 5.71, STEP) if t == "nose" else np.arange(5.1, END + 0.01, STEP), 3)


def placed():
	# The solved points on the skins, by skin: name, station, (out, up), sigma, the sharp line it lies on or None
	out = {t: [] for t in TABLES}
	for n, p in SOLVED["points"].items():
		if n.endswith("_left"):
			continue
		b = n[:-6] if n.endswith("_right") else n
		s, up, side = -p[0], p[1], abs(p[2])
		if b in CORNER or b.startswith(ON) and not b.startswith(OFF) and s < END:
			which = "cowl" if CORNER.get(b) == "edge" or s > 5.65 or not airframe.ahead([s, up, side]) else "nose"
			loose = float(np.hypot(*SOLVED["spread"][n][1:]))
			out[which].append((b, s, (side, up), np.hypot(0.010, loose), CORNER.get(b)))
	c = airframe.BODY["mouth"]["corners"]      # the intake's side and lower lips are straight between their corners (p959)
	for a, b, name in ((c["tip"], c["bottom_outer"], "lip_side"), (c["bottom_outer"], c["bottom_inner"], "lip_low")):
		for t in np.linspace(0, 1, 8):
			p = np.array(a) + (np.array(b) - a) * t
			out["cowl"].append((name, p[0], (p[1], p[2]), 0.006, None))
	return out


def outlines():
	# Each outline: pixels (at the photo's own size), outward normals
	out = {}
	for name in SKY:
		m = np.asarray(Image.open(os.path.join(CUTS, name + ".png"))) > 0
		h, w = m.shape
		size = Image.open(os.path.join(HERE, "references", "photos", name + ".jpg")).size
		f = m.astype(np.float32)
		for _ in range(3):   # softened, so the slope across the rim gives its direction
			f = (f + np.roll(f, 1, 0) + np.roll(f, -1, 0) + np.roll(f, 1, 1) + np.roll(f, -1, 1)) / 5
		gy, gx = (np.roll(f, -1, 0) - np.roll(f, 1, 0)) / 2, (np.roll(f, -1, 1) - np.roll(f, 1, 1)) / 2
		rim = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
		rim[:3], rim[-3:], rim[:, :3], rim[:, -3:] = 0, 0, 0, 0
		y, x = np.nonzero(rim)
		pick = (x + y) % 6 == 0
		y, x = y[pick], x[pick]
		n = -np.stack([gx[y, x], gy[y, x]], -1)
		long = np.hypot(*n.T)
		good = long > 1e-3
		k = size[0] / w
		p, n = np.stack([x + 0.5, y + 0.5], -1)[good] * k - (n[good] / long[good][:, None]) * HALO * k, n[good] / long[good][:, None]
		for x0, y0, x1, y1, what in IGNORE[name]:
			inside = (p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)
			if what:
				inside &= (n[:, 1] < 0) == (what == "up")
			p, n = p[~inside], n[~inside]
		out[name] = (p, n, size, k)
	for name, lines in json.load(open(os.path.join(CUTS, "traced.json"))).items():
		size = Image.open(os.path.join(HERE, "references", "photos", name + ".jpg")).size
		rows = [r for n, l in lines.items() if not n.startswith("boom") for r in l[:: 2 if name == "p735" else 1]]
		r = np.array(rows)
		out[name + "-traced"] = (r[:, :2], r[:, 2:], size, 1.0 if name == "p735" else size[0] / 2600)
	return out


class Fit:
	def __init__(self):
		self.body = json.loads(json.dumps(airframe.FACTS["body"]))
		self.moves = knots(self.body)
		self.points, self.rims = placed(), outlines()
		self.lost = {}                    # pixels over 0.3 m off, dropped for good, by photo: a wing's, or a line drawn backwards
		self.at = {t: np.array([p[1] for p in self.points[t]]) for t in TABLES}
		self.even = {t: stations(t) for t in TABLES}
		self.sharp = {t: [(airframe.HULL if t == "nose" else airframe.COWL).index(p[4] or "keel") for p in self.points[t]] for t in TABLES}

	def read(self):
		return np.array([self.body[t][n]["at"][k][c] for t, n, k, c in self.moves])

	def set(self, x):
		for (t, n, k, c), v in zip(self.moves, x):
			self.body[t][n]["at"][k][c] = float(v)

	def grids(self, tables=TABLES, reach=(-1, 99)):
		# Each skin's sections at the even stations and at its points', within a stretch
		out = {}
		for t in tables:
			b = airframe.Body(t, self.body)
			near, close = self.even[t], self.at[t]
			near, close = near[(near >= reach[0]) & (near <= reach[1])], (close >= reach[0]) & (close <= reach[1])
			out[t] = b.half(near), b.half(self.at[t][close]), b.corners(self.at[t][close])[np.arange(close.sum()), np.array(self.sharp[t], int)[close], :2]
		return out

	def slopes(self, base):
		# How every section moves with each knot, by a small step
		out = {t: [np.zeros(b.shape + (len(self.moves),), np.float32) for b in base[t]] for t in TABLES}
		for m, (t, n, k, c) in enumerate(self.moves):
			at = self.body[t][n]["at"]
			v = at[k][c]
			at[k][c] = v + 1e-4
			touched = TABLES if t == "shared" else (t,)
			reach = (at[max(k - 3, 0)][0], at[min(k + 3, len(at) - 1)][0])   # a knot hardly bends its line further
			g = self.grids(touched, reach)
			at[k][c] = v
			for u in touched:
				for whole, a, b, own in zip(out[u], g[u], base[u], (self.even[u], self.at[u], self.at[u])):
					held = (own >= reach[0]) & (own <= reach[1])
					whole[held, ..., m] = (a - b[held]) / 1e-4
		return out

	def rows(self, base, slopes, near):
		# Residuals in sigmas and what each depends on
		value, wide, note = [], [], []
		self.far = {}                     # the outline's pixels set aside: station, miss, place in the photo
		def add(v, j, what):
			value.append(v), wide.append(j), note.append(what)
		for t in TABLES:
			skin, edge = base[t][1], base[t][2]
			for i, (name, s, p, sigma, on) in enumerate(self.points[t]):
				p = np.array(p)
				if on:
					for c in (0, 1):
						add((edge[i, c] - p[c]) / sigma, slopes[t][2][i, c] / sigma, ("point", name, s))
					continue
				a, b = skin[i, :-1], skin[i, 1:]
				d = b - a
				f = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
				q = a + d * f[:, None]
				k = np.hypot(*(p - q).T).argmin()
				normal = np.array([d[k, 1], -d[k, 0]]) / max(np.hypot(*d[k]), 1e-9)   # keel to spine: outward
				add(float((q[k] - p) @ normal) / sigma, normal @ (slopes[t][1][i, k] * (1 - f[k]) + slopes[t][1][i, k + 1] * f[k]) / sigma, ("point", name, s))
		for name, (pixel, normal, size, scale) in list(self.rims.items()):
			C, middle = np.array(SOLVED["cameras"][name.split("-")[0]]), (size[0] / 2, size[1] / 2)
			every, tag = [], []
			for t in TABLES:
				st, h = stations(t), base[t][0]
				g = np.stack([np.broadcast_to(st[:, None], h.shape[:-1]), h[..., 1], h[..., 0]], -1)
				i, j = np.nonzero(airframe.ahead(g) == (t == "nose"))
				for flip in (1, -1):
					every.append(airframe.frame(g[i, j] * [1, 1, flip])), tag.extend((t, a, b, flip) for a, b in zip(i, j))
			every = np.vstack(every)
			q, _ = camera.project(C, every, middle)
			per = np.stack([(camera.project(C, every + np.eye(3)[a] * 1e-3, middle)[0] - q) / 1e-3 for a in range(3)], -1)   # pixels a metre
			metre = np.linalg.norm(per, axis=1).max(1).mean()
			kept = []
			for p, n in zip(pixel, normal):
				away = q - p
				close = np.abs(away[:, 0] * n[1] - away[:, 1] * n[0]) < 0.06 * metre
				if not close.any():
					continue
				idx = np.flatnonzero(close)
				k = idx[(away[idx] @ n).argmax()]
				miss = float(away[k] @ n) / metre
				if abs(miss) < 0.3:
					kept.append((p, n))
				else:
					self.lost[name] = self.lost.get(name, 0) + 1
				if abs(miss) > near:
					self.far.setdefault(name, []).append((float(stations(tag[k][0])[tag[k][1]]), miss, *p.tolist()))
					continue
				t, a, b, flip = tag[k]
				du, do = per[k][:, 1] @ n, per[k][:, 2] @ n * flip
				sigma = max(0.02, 1.0 * scale / metre)
				add(miss / sigma, (slopes[t][0][a, b, 1] * du + slopes[t][0][a, b, 0] * do) / metre / sigma, ("outline", name, stations(t)[a]))
			if kept:   # the wings' and tails' rims are not the body's
				self.rims[name] = np.array([p for p, _ in kept]), np.array([n for _, n in kept]), size, scale
		return np.array(value), np.array(wide), note

	def bends(self, x):
		# What holds the lines where no photo does: little bending along each, the corners across a section keeping the
		# places the first drawing gave them between their neighbours, and the belly flat ahead of the engines
		value, wide = [], []
		where = {m: i for i, m in enumerate(self.moves)}
		def add(terms, target, sigma):
			row, v = np.zeros(len(x)), -target
			for (t, n, k, c), w in terms:
				v += w * self.body[t][n]["at"][k][c]
				if (t, n, k, c) in where:
					row[where[(t, n, k, c)]] += w
			value.append(v / sigma), wide.append(row / sigma)
		station = {(n, v[0]): (t, k) for t in GROUPS for n in self.body[t] for k, v in enumerate(self.body[t][n]["at"])}
		for (t, n, k, c), i in where.items():
			at = self.body[t][n]["at"]
			s = at[k][0]
			if 0 < k < len(at) - 1:
				a, b, d = (at[m][0] for m in (k - 1, k, k + 1))
				w = np.array([1 / (b - a), -1 / (b - a) - 1 / (d - b), 1 / (d - b)]) / np.sqrt((d - a) / 2)
				free = 6 if s < 1.2 else 6 if 2 < s < 5.2 and n in ("ridge", "crown", "shoulder", "spine") else 2 if 4.8 < s < 8 else 1.5
				add([((t, n, m, c), e) for m, e in zip((k - 1, k, k + 1), w)], 0, BEND * free)
			names = airframe.COWL if s > 5.65 or t == "cowl" else airframe.HULL
			j = names.index(n)
			if 0 < j < len(names) - 1 and (names[j - 1], s) in station and (names[j + 1], s) in station:
				# across: this corner's offset from the line between its neighbours, as first drawn
				p, q = names[j - 1], names[j + 1]
				o0, o1, o2 = self.origin[(p, s)][c - 1], self.origin[(n, s)][c - 1], self.origin[(q, s)][c - 1]
				tp, tq = station[(p, s)], station[(q, s)]
				add([((t, n, k, c), 1), ((tp[0], p, tp[1], c), -0.5), ((tq[0], q, tq[1], c), -0.5)], o1 - (o0 + o2) / 2, 0.006 + 0.008 * min(s, 4))
			ring = s > 15 and n not in ("edge", "chine", "spine")   # the last ring lies on the engines' housings, measured from astern
			add([((t, n, k, c), 1)], self.origin[(n, s)][c - 1], 0.008 if ring else 0.02 + 0.03 * min(s, 3))
			if n in ("belly", "bilge", "heel") and c == 2 and 6 < s < 12.5:
				add([((t, n, k, 2), 1), (("shared", "keel", station[("keel", s)][1], 2), -1)], 0, 0.008)
		return np.array(value), np.array(wide)

	def run(self, turns=9):
		self.origin = {(n, v[0]): (v[1], v[2]) for t in GROUPS for n in self.body[t] for k, v in enumerate(self.body[t][n]["at"])}
		x = self.read()
		for turn in range(turns):
			base = self.grids()
			if turn % 2 == 0:
				slopes = self.slopes(base)
			v, j, note = self.rows(base, slopes, 0.3 if turn < 4 else 0.12)
			w = 1 / (1 + (v / 2.5) ** 2)
			b, k = self.bends(x)
			A = (j * w[:, None]).T @ j + k.T @ k
			step = np.linalg.solve(A + 1e-6 * np.eye(len(x)), -(j.T @ (v * w)) - k.T @ b)
			step = np.clip(step, -0.08, 0.08)
			x = x + step
			self.set(x)
			print("turn %d: %d rows, rms %.2f sigma, bends %.2f, moved %.3f m at most" % (turn, len(v), np.sqrt((w * v * v).sum() / w.sum()), np.sqrt((b * b).mean()), np.abs(step).max()), flush=True)
		keep(self.body)
		base = self.grids()
		return self.rows(base, self.slopes(base), 0.12)


def keep(body):
	if "--write" not in sys.argv:
		return
	path = os.path.join(HERE, "facts.json")
	facts = json.load(open(path))
	for t in GROUPS:
		for n in facts["body"][t]:
			facts["body"][t][n]["at"] = [[round(float(c), 4) for c in k] for k in body[t][n]["at"]]
	facts["body"]["source"] = "photo match: fit.py, on the solved points and five outlines (references/research)"
	with open(path + ".edit", "w") as f:
		json.dump(facts, f, indent=1, ensure_ascii=False)
	os.replace(path + ".edit", path)


def main():
	fit = Fit()
	v, _, note = fit.run()
	sigma = {p[0]: p[3] for t in TABLES for p in fit.points[t]}
	miss = {}
	for e, (kind, name, s) in zip(v, note):
		miss.setdefault((kind, name), []).append((abs(e) * (sigma[name] if kind == "point" else 0.02), s))
	left = sorted(((max(m for m, _ in e), k[1], e[0][1]) for k, e in miss.items() if k[0] == "point"), reverse=True)
	print("points: %d, median %.3f m, nine in ten under %.3f m; worst " % (len(left), np.median([m for m, *_ in left]), np.quantile([m for m, *_ in left], 0.9)) + ", ".join("%s %.3f at %.1f" % (n, m, s) for m, n, s in left[:16]))
	for (kind, name), e in miss.items():
		if kind == "outline":
			m, s = np.array(e).T
			print("outline %-14s %4d pixels, median %.3f m, nine in ten under %.3f; by station " % (name, len(m), np.median(m), np.quantile(m, 0.9)) + " ".join("%d:%.3f" % (a, np.median(m[(s >= a) & (s < a + 1)])) for a in range(16) if ((s >= a) & (s < a + 1)).sum() > 3))
	print("over 0.3 m off and dropped:", ", ".join("%s %d" % e for e in fit.lost.items()) or "none")
	for name, e in fit.far.items():      # what the fit did not reach, or is not the body's: to be looked at, never passed over
		e = np.array(e)
		print("set aside %-12s %4d pixels: " % (name, len(e)) + "; ".join("station %d: %d, %+.2f m about (%d, %d)" % (a, k.sum(), np.median(e[k, 1]), *np.median(e[k, 2:], 0)) for a in range(16) for k in [(e[:, 0] >= a) & (e[:, 0] < a + 1)] if k.sum() > 2))


if __name__ == "__main__":
	main()
