# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# fit.py [--write] [--only LINES FROM TO]: moves the body's lines (facts.json `body`) onto the photos: the skin through the solved points, and
# just touching each photo's outline cut from the sky, with bending along each line held down. Prints what is left:
# points by distance, outlines by photo. --only moves those lines alone (corner,wall), at the knots between two stations. The points, cameras and outlines are in references/research (not in git).
import json, os, sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
sys.dont_write_bytecode = True
import airframe, camera  # noqa: E402

airframe.SPLIT, airframe.RUN = 4, 2   # half the columns are enough to fit by

RESEARCH = os.path.join(HERE, "references", "research")
SOLVED = json.load(open(os.path.join(HERE, "photos.json")))
SOLVED["points"].update(SOLVED["flank"])
ONLY = sys.argv[sys.argv.index("--only") + 1 :][:3] if "--only" in sys.argv else None
PHOTOS = {e["id"]: e for e in json.load(open(os.path.join(HERE, "references.json")))["references"]}
SKY = ["j20-78232-port-level", "j20-plan-below", "j20-63106-gear-transit-port", "j20-63106-gear-transit-stbd", "j20-78038-port-gear-down", "j20-port-above", "j20-below-behind", "j20-main-bay-below"]
HALO = 1.3         # pixels the cut stands outside the aircraft, by the strips on the nose's centreline
BEND = 0.035        # a line's bend, one sigma: slope a metre, over a metre
OFF = ("probe", "sensor", "canopy", "bow", "sill", "blister", "belly_pod", "belly_lamp", "boom", "fairing", "nozzle", "ventral", "wing_", "tip_", "split", "slat", "centre_tail", "red_cap", "apex", "root_fairing", "fin", "star_wing", "petal", "spine_lamp", "chute", "parachute")
CORNER = {"chine_radome": "chine", "nose_frame_foot": "chine", "bump_top": "chine", "intake_top_inner": "chine", "intake_top_outer": "edge", "intake_bottom_outer": "corner", "intake_bottom_inner": "bilge"}   # points on a sharp line
TABLES = ("nose", "cowl")
GROUPS = ("shared", "nose", "cowl")
CANOPY = (2.75, 6.0)      # under the frame and glass, where no outline or point is the skin's
STEP = 0.1


def knots(body):
	# Every number that may move: (group, line, knot, column)
	out = []
	for t in GROUPS:
		for n in body[t]:
			for k, v in enumerate(body[t][n]["at"]):
				if v[0] < 0.01 or n in ("shoulder", "sill", "spine") and 3.2 < v[0] < 5.2 or n == "edge" and v[0] > body[t][n]["held"]:
					continue
				if ONLY and not (n in ONLY[0].split(",") and float(ONLY[1]) < v[0] < float(ONLY[2])):
					continue
				out += [(t, n, k, c) for c in ((2,) if n in ("keel", "spine") else (1, 2, 3) if ONLY and n == "wall" else (1, 2))]
	return out


def stations(t):
	return np.round(np.arange(0.1, 7.11, STEP) if t == "nose" else np.arange(5.7, 18.41, STEP), 3)


def placed():
	# The solved points on the skins, by skin: name, station, (out, up), sigma, the sharp line it lies on or None
	out = {t: [] for t in TABLES}
	for n, p in SOLVED["points"].items():
		if n.endswith("_left"):
			continue
		b = n[:-6] if n.endswith("_right") else n
		s, up, side = -p[0], p[1], abs(p[2])
		if b in CORNER or not b.startswith(OFF) and s < 18.3:
			which = "cowl" if CORNER.get(b) in ("edge", "corner") else "nose" if s < 5.6 or b in CORNER or airframe.ahead([s, up, side]) else "cowl"
			out[which].append((b, s, (side, up), 0.012 if s < 6 else 0.02, CORNER.get(b)))
	return out


def outlines():
	# Each cut's rim: pixels (at the photo's own size), outward normals
	out = {}
	for name in SKY:
		m = np.asarray(Image.open(os.path.join(RESEARCH, "outlines-2026-12-22", name + ".png"))) > 0
		h, w = m.shape
		size = Image.open(os.path.join(HERE, "references", PHOTOS[name]["file"])).size
		f = m.astype(np.float32)
		for _ in range(3):   # softened, so the slope across the rim gives its direction
			f = (f + np.roll(f, 1, 0) + np.roll(f, -1, 0) + np.roll(f, 1, 1) + np.roll(f, -1, 1)) / 5
		gy, gx = (np.roll(f, -1, 0) - np.roll(f, 1, 0)) / 2, (np.roll(f, -1, 1) - np.roll(f, 1, 1)) / 2
		rim = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
		rim[:3], rim[-3:], rim[:, :3], rim[:, -3:] = 0, 0, 0, 0
		y, x = np.nonzero(rim)
		pick = (x + y) % 8 == 0
		y, x = y[pick], x[pick]
		n = -np.stack([gx[y, x], gy[y, x]], -1)
		long = np.hypot(*n.T)
		good = long > 1e-3
		k = size[0] / w
		out[name] = (np.stack([x + 0.5, y + 0.5], -1)[good] * k - (n[good] / long[good][:, None]) * HALO * k, n[good] / long[good][:, None], size, k)
	return out


class Fit:
	def __init__(self):
		self.body = json.loads(json.dumps(airframe.FACTS["body"]))
		self.moves = knots(self.body)
		self.first = self.read()
		self.points, self.rims = placed(), outlines()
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
		x = self.read()
		for m, ((t, n, k, c), v) in enumerate(zip(self.moves, x)):
			self.body[t][n]["at"][k][c] = v + 1e-4
			touched = TABLES if t == "shared" else (t,)
			at = self.body[t][n]["at"]
			reach = (at[max(k - 2, 0)][0], at[min(k + 2, len(at) - 1)][0])   # a knot bends its line no further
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
			C, middle = np.array(SOLVED["cameras"][name]), (size[0] / 2, size[1] / 2)
			every, tag = [], []
			for t in TABLES:
				st, h = stations(t), base[t][0]
				g = np.stack([np.broadcast_to(st[:, None], h.shape[:-1]), h[..., 1], h[..., 0]], -1)
				hide = airframe.ahead(g) != (t == "nose")
				hide |= (st[:, None] > CANOPY[0]) & (st[:, None] < CANOPY[1]) & (np.arange(h.shape[1])[None] > h.shape[1] - 18)
				i, j = np.nonzero(~hide)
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
				if abs(miss) > near:
					continue
				t, a, b, flip = tag[k]
				du, do = per[k][:, 1] @ n, per[k][:, 2] @ n * flip
				sigma = max(0.02, 1.0 * scale / metre)
				add(miss / sigma, (slopes[t][0][a, b, 1] * du + slopes[t][0][a, b, 0] * do) / metre / sigma, ("outline", name, stations(t)[a]))
			if kept:   # the wings' and tails' rims are not the body's
				self.rims[name] = np.array([p for p, _ in kept]), np.array([n for _, n in kept]), size, scale
		return np.array(value), np.array(wide), note

	def bends(self, x):
		# What holds the lines where no photo does: little bending along each, the nose's one shape in every section,
		# the belly flat ahead of the engines, and the first pass's place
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
			chine = station.get(("chine", s))
			above = n in ("brow", "shoulder", "sill")
			shaped = chine and n not in ("keel", "chine", "spine") and t != "cowl" and (s < 2.9 or s > 5.4 if above else s < 5.2)
			if 0 < k < len(at) - 1 and not shaped and c < 3:
				a, b, d = (at[m][0] for m in (k - 1, k, k + 1))
				w = np.array([1 / (b - a), -1 / (b - a) - 1 / (d - b), 1 / (d - b)]) / np.sqrt((d - a) / 2)
				free = 8 if n == "wall" and 11.5 < s < 14 else 5 if s < 1.2 else 2.5 if n in ("keel", "chine", "spine") and s < 9 or 4.8 < s < 8.5 else 1
				add([((t, n, m, c), e) for m, e in zip((k - 1, k, k + 1), w)], 0, BEND * free)
			if shaped:   # its place between the chine and the middle line, as in the first pass's nose
				e, far = chine[1], "spine" if above else "keel"
				first = [self.origin[("shared", q, e)] for q in ("chine", far)]
				own = self.origin[(t, n, k)]
				if c == 1:
					add([((t, n, k, 1), 1), (("shared", "chine", e, 1), -own[0] / first[0][0])], 0, 0.004 + 0.006 * min(s, 6))
				else:
					w = (own[1] - first[0][1]) / (first[1][1] - first[0][1])
					add([((t, n, k, 2), 1), (("shared", "chine", e, 2), w - 1), (("shared", far, station[(far, s)][1], 2), -w)], 0, 0.004 + 0.006 * min(s, 3) if s < 15 else 0.04)
			else:
				add([((t, n, k, c), 1)], self.origin[(t, n, k)][c - 1], 0.5 if c == 3 else 0.3 if n == "wall" and ONLY else 0.04 if c == 1 and n not in ("chine", "edge") and not ONLY else 0.10)
			if n == "belly" and c == 2 and 7.8 < s < 12.7:
				add([((t, "belly", k, 2), 1), ((t, "keel", k, 2), -1)], 0, 0.008)
				add([((t, "bilge", k, 2), 1), ((t, "belly", k, 2), -1)], 0, 0.02)
		return np.array(value), np.array(wide)

	def run(self, turns=7):
		self.origin = {(t, n, k): (v[1], v[2], v[3]) for t in GROUPS for n in self.body[t] for k, v in enumerate(self.body[t][n]["at"])}
		x = self.read()
		for turn in range(turns):
			base = self.grids()
			if turn % 2 == 0:
				slopes = self.slopes(base)
			v, j, note = self.rows(base, slopes, 0.12 if turn < 3 else 0.07)
			w = 1 / (1 + (v / 2.5) ** 2)
			b, k = self.bends(x)
			A = (j * w[:, None]).T @ j + k.T @ k
			step = np.linalg.solve(A + 1e-6 * np.eye(len(x)), -(j.T @ (v * w)) - k.T @ b)
			step = np.clip(step, -0.08, 0.08)
			x = x + step
			x = np.array([np.clip(v, 0, 0.9) if m[3] == 3 else v for m, v in zip(self.moves, x)])
			self.set(x)
			keep(self.body)
			print("turn %d: %d rows, rms %.2f sigma, moved %.3f m at most" % (turn, len(v), np.sqrt((w * v * v).sum() / w.sum()), np.abs(step).max()), flush=True)
		base = self.grids()
		return self.rows(base, self.slopes(base), 0.12)


def keep(body):
	if "--write" not in sys.argv:
		return
	facts = json.load(open(os.path.join(HERE, "facts.json")))
	for t in GROUPS:
		for n in facts["body"][t]:
			facts["body"][t][n]["at"] = [[round(float(c), 4) for c in k] for k in body[t][n]["at"]]
	facts["body"]["source"] = "photo match: fit.py, on the solved points and eight outlines (references/research)"
	path = os.path.join(HERE, "facts.json")
	with open(path + ".edit", "w") as f:
		f.write(json.dumps(facts, indent="\t", ensure_ascii=False) + "\n")
	os.replace(path + ".edit", path)


def main():
	fit = Fit()
	v, _, note = fit.run()
	sigma = {p[0]: p[3] for t in TABLES for p in fit.points[t]}
	miss = {}
	for e, (kind, name, s) in zip(v, note):
		miss.setdefault((kind, name), []).append((abs(e) * (sigma[name] if kind == "point" else 0.02), s))
	left = sorted(((max(m for m, _ in e), k[1], e[0][1]) for k, e in miss.items() if k[0] == "point"), reverse=True)
	print("points: median %.3f m, nine in ten under %.3f m; worst " % (np.median([m for m, *_ in left]), np.quantile([m for m, *_ in left], 0.9)) + ", ".join("%s %.3f at %.1f" % (n, m, s) for m, n, s in left[:14]))
	for (kind, name), e in miss.items():
		if kind == "outline":
			m = np.array([a for a, _ in e])
			print("outline %-30s %4d pixels, median %.3f m, nine in ten under %.3f" % (name, len(m), np.median(m), np.quantile(m, 0.9)))

if __name__ == "__main__":
	main()
