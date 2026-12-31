# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Moves the body's lines (shape.json) onto the photos: the skin through the solved points and surface.py's readings, and just
# touching each photo's outline cut from the sky, with bending along each line held down. Prints what is left. The points,
# cameras, readings and outlines are in references/research (not in git).
#
# usage: python3 -B fit.py [--write] [--readings FILE,FILE] [--stiff FACTOR] [--turns N]
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import airframe as air
import look
import parts

air.SPLIT, air.RUN = 4, 2          # half the columns are enough to fit by
RESEARCH = os.path.join(HERE, "references", "research")
CUTS = os.path.join(RESEARCH, "outlines")
SKY = ("dvids9067683", "dvids9954806", "dvids9954847", "dvids8603290", "dvids7780499", "dvids9954840", "dvids9954832", "dvids6158899", "dvids10112354", "dvids5756191")
# Solved points that lie on a skin, and those on the sharp edge, with what each may miss by (inches)
ON = {
	"top": ("nose_sensor", "canopy_frame_front", "canopy_front", "canopy_bow_seam_low", "canopy_frame_corner", "canopy_bow_corner", "sill_seam_front_low", "sill_seam_front_top", "sill_seam_aft_low",
		"sill_seam_aft_top", "canopy_glass_aft", "canopy_frame_aft", "canopy_aft", "window_upper", "slot_front", "slot_aft", "sensor_spine", "hatch_upper", "wing_seam_front", "wing_seam_jog", "guide_front",
		"guide_aft", "fuel_door_front", "fuel_door_aft", "door_port", "door_starboard", "exhaust_port", "spine_vent_notch", "spine_vent_aft", "skirt_inner", "skirt_outer"),
	"front": ("nose_window", "nose_hole", "strip_nose_front", "strip_nose_aft"),
	"cowl": ("bay_front", "bay_aft", "diamond_bay_port", "diamond_front_port", "diamond_front_starboard", "diamond_side_port", "diamond_side_starboard", "diamond_aft_port", "diamond_aft_starboard", "hex_outer_port",
		"belly_panel_aft", "skirt_lower_inner", "skirt_lower_outer", "skirt_lower_notch", "side_hole_port"),
}
EDGE = ("inlet_upper_inner", "inlet_upper_outer", "wing_root_leading")
CROWN = (166.1, 60.5)              # the canopy's top (references/research/movers.py)
BEND = 0.035                       # a line's bend, one sigma: slope an inch, over an inch, times 39
PLACE = 8.0                        # how far a knot may wander from where it began, one sigma
FORM = 0.6                         # and from where its neighbours round the section carry it: keeps each section's first, smooth form
READ = 1.2                         # a skin reading's own error: many share one photo's local error, so each counts for little
CLEAR = 3.0                        # inches round the other parts where an outline may be theirs


class Fit:
	def __init__(self, stiff=1.0, readings=()):
		self.stiff = stiff
		self.shape = json.loads(json.dumps(air.SHAPE))
		self.first = json.load(open(os.path.join(RESEARCH, "shape-first.json")))["body"]     # smooth sections drawn by hand
		body = self.shape["body"]
		self.moves = []
		for skin, lines in body.items():
			for line, knots in lines.items():
				for k, v in enumerate(knots):
					for c in (2,) if line in air.CENTRED else (1, 2):
						if v[0] > 0.5 and not (skin == "front" and line == "edge" and v[0] <= self.shape["breaks"][0]):
							self.moves.append((skin, line, k, c))
		self.where = {m: i for i, m in enumerate(self.moves)}
		self.points = {n: [] for n in air.SKINS}
		solved = {n: {"at": v[:3], "spread": v[3:4]} for n, v in json.load(open(os.path.join(HERE, "facts.json")))["layout"]["solved"]["value"].items()}
		for skin, names in ON.items():
			for n in names:
				if n in solved:
					s, w, b = solved[n]["at"]
					self.points[skin].append((n, s, (abs(b), w), float(np.hypot(0.3, max(solved[n]["spread"])))))
		self.points["top"].append(("canopy_crown", CROWN[0], (0.0, CROWN[1]), 0.5))
		self.edge = [(n, *solved[n]["at"]) for n in EDGE]
		self.read = 0
		for path in readings:
			for r in json.load(open(path)):
				if r["peak"] > 0.75 and r["peak"] - r["next"] > 0.12:
					p = np.array(r["at"]) + np.array(r["normal"]) * r["off"]
					if r["skin"] == "top" and 335 < p[0] and abs(p[2]) > 72 or r["skin"] != "top" and p[0] > 335 and p[1] > 2 or p[0] > 612:
						continue           # the wing's or the boom's, not the body's
					self.points[r["skin"]].append(("reading", p[0], (abs(p[2]), p[1]), READ))
					self.read += 1
		self.rims = self.outlines()

	def others(self, project, size, shape):
		# Where the photo may show a part that is not the body: the other parts' triangles, drawn CLEAR inches wider
		k = shape[1] / size[0]
		im = Image.new("L", (shape[1], shape[0]))
		d = ImageDraw.Draw(im)
		for t in self.apart:
			q, z = project(t.reshape(-1, 3))
			q = (q * k).reshape(-1, 3, 2)
			for a in q[(z.reshape(-1, 3) > 10).all(1)]:
				d.polygon([tuple(p) for p in a], fill=255)
		inch = self.inch(project) * k
		r = max(1, int(round(CLEAR * inch)))
		small = im.resize((max(1, im.width * 3 // r), max(1, im.height * 3 // r)), Image.BOX).point(lambda v: 255 if v else 0) if r > 3 else im
		return np.asarray(small.filter(ImageFilter.MaxFilter(7 if r > 3 else 2 * r + 1)).resize(im.size)) > 0

	@staticmethod
	def inch(project):
		return np.linalg.norm(np.diff(project(np.array([[300.0, 0, 0], [300, 1, 0], [300, 0, 0], [301, 0, 0], [300, 0, 0], [300, 0, 1]]))[0], axis=0)[::2], axis=1).max()

	def outlines(self):
		out = {}
		every = parts.nodes(self.shape, 8.0)
		self.apart = [t for n in ("wing", "tailplane", "fin", "nozzle") for t, _ in every[n]] + [parts.both(parts.solid(parts.boom(self.shape))), parts.solid(parts.stinger(self.shape))]
		for name in SKY:
			file = os.path.join(CUTS, name + ".png")
			if not os.path.exists(file):
				continue
			m = np.asarray(Image.open(file)) > 0
			project, _, size = look.through(name)
			f = m.astype(np.float32)
			for _ in range(4):
				f = (f + np.roll(f, 1, 0) + np.roll(f, -1, 0) + np.roll(f, 1, 1) + np.roll(f, -1, 1)) / 5
			gy, gx = (np.roll(f, -1, 0) - np.roll(f, 1, 0)) / 2, (np.roll(f, -1, 1) - np.roll(f, 1, 1)) / 2
			rim = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
			rim[:3], rim[-3:], rim[:, :3], rim[:, -3:] = 0, 0, 0, 0
			y, x = np.nonzero(rim)
			keep = ((x + 2 * y) % 5 == 0) & ~self.others(project, size, m.shape)[y, x]
			y, x = y[keep], x[keep]
			n = -np.stack([gx[y, x], gy[y, x]], -1)
			long = np.hypot(*n.T)
			good, k = long > 1e-3, size[0] / m.shape[1]
			out[name] = (np.stack([x + 0.5, y + 0.5], -1)[good] * k, n[good] / long[good][:, None], project, k)
		return out

	def section(self, skin, s):
		return air.Skin(skin, self.shape).half(s)

	def slopes(self, skin, s, base):
		# How sections move with each knot, by a small step: (stations, columns, 2, moves), as {move: (rows, values)}
		out = {}
		for (v, n, k, c), i in self.where.items():
			if v != skin and not (n == "edge" and v == "top"):
				continue
			at = self.shape["body"][v][n]
			held = np.flatnonzero((s >= at[max(k - 2, 0)][0]) & (s <= at[min(k + 2, len(at) - 1)][0]))
			if len(held):
				at[k][c] += 1e-3
				out[i] = (held, (self.section(skin, s[held]) - base[held]) / 1e-3)
				at[k][c] -= 1e-3
		return out

	def grids(self):
		out = {}
		mouth = air.Mouth(self.shape)
		for skin, s in {"top": np.arange(3.0, 614, 3), "front": np.arange(3.0, 256, 3), "cowl": np.arange(214.0, 614, 3)}.items():
			h = self.section(skin, s)
			g = np.concatenate([np.broadcast_to(s[:, None, None], (*h.shape[:2], 1)), h[..., ::-1]], -1)
			use = np.ones(g.shape[:2], bool)
			if skin == "cowl":
				use = (mouth.behind(g) > 0) & ((g[..., 2] > 20) | (g[..., 0] > 264 - 2 * g[..., 2]))
			out[skin] = (s, h, g, use, self.slopes(skin, s, h))
		return out

	def rows(self, near):
		value, note, entry = [], [], []

		def add(v, pairs, what):
			for i, x in pairs:
				entry.append((len(value), i, x))
			value.append(float(v))
			note.append(what)
		for skin, listed in self.points.items():
			t = np.array([p[1] for p in listed])
			h = self.section(skin, t)
			slope = self.slopes(skin, t, h)
			hold = [[] for _ in t]
			for i, (rows, d) in slope.items():
				for r, x in zip(rows, d):
					hold[r].append((i, x))
			for i, (name, at, p, slack) in enumerate(listed):
				a, d = h[i, :-1], np.diff(h[i], axis=0)
				f = np.clip(((np.array(p) - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
				q = a + d * f[:, None]
				k = np.hypot(*(np.array(p) - q).T).argmin()
				n = np.array([d[k, 1], -d[k, 0]]) / max(np.hypot(*d[k]), 1e-9)
				miss = (q[k] - p) @ n
				if name == "reading" and abs(miss) > 9:
					continue
				add(miss / slack, [(j, n @ (x[k] * (1 - f[k]) + x[k + 1] * f[k]) / slack) for j, x in hold[i]], ("reading" if name == "reading" else "point", name, at, slack))
		knots = self.shape["body"]["top"]["edge"]
		for name, s, w, b in self.edge:
			for c, want in ((1, b), (2, w)):
				got = air.curved(knots, c, self.shape["breaks"])(s)
				pairs = []
				for k in range(len(knots)):
					if ("top", "edge", k, c) in self.where:
						knots[k][c] += 1e-3
						pairs.append((self.where[("top", "edge", k, c)], (air.curved(knots, c, self.shape["breaks"])(s) - got) / 1e-3 / 0.3))
						knots[k][c] -= 1e-3
				add((got - want) / 0.3, pairs, ("point", name, s, 0.3))
		grids = self.grids()
		every, tag = [], []
		for skin, (s, h, g, use, _) in grids.items():
			i, j = np.nonzero(use)
			for flip in (1, -1):
				every.append(g[i, j] * [1, 1, flip])
				tag.extend((skin, a, b, flip) for a, b in zip(i, j))
		every = np.vstack(every)
		for name, (pixel, normal, project, scale) in self.rims.items():
			q, _ = project(every)
			per = np.stack([(project(every + np.eye(3)[a] * 0.01)[0] - q) / 0.01 for a in range(3)], -1)
			inch = np.linalg.norm(per, axis=1).max(1).mean()
			for p, n in zip(pixel, normal):
				away = q - p
				idx = np.flatnonzero(np.abs(away[:, 0] * n[1] - away[:, 1] * n[0]) < 1.8 * inch)
				if not len(idx):
					continue
				k = idx[(away[idx] @ n).argmax()]
				miss = float(away[k] @ n) / inch
				if abs(miss) > near:
					continue
				skin, a, b, flip = tag[k]
				sigma = max(0.6, scale / inch) * 1.5
				pairs = []
				for i, (rows_, d) in grids[skin][4].items():
					at = np.searchsorted(rows_, a)
					if at < len(rows_) and rows_[at] == a:
						x = d[at, b]
						pairs.append((i, (x[0] * (per[k][:, 2] @ n) * flip + x[1] * (per[k][:, 1] @ n)) / inch / sigma))
				add(miss / sigma, pairs, ("outline", name, float(grids[skin][0][a]), sigma))
		wide = np.zeros((len(value), len(self.moves)), np.float32)
		for r, i, x in entry:
			wide[r, i] += x
		return np.array(value), wide, note

	def bends(self):
		# What holds the lines where no photo does: little bending along each, and the first shape's place
		value, wide = [], []
		for (skin, n, k, c), i in self.where.items():
			at, was = self.shape["body"][skin][n], self.first[skin][n]
			row = np.zeros(len(self.moves))
			row[i] = 1 / PLACE
			value.append((at[k][c] - was[k][c]) / PLACE)
			wide.append(row)
			if 0 < k < len(at) - 1 and not (n == "edge" and at[k][0] in self.shape["breaks"]):
				a, b, d = (at[m][0] for m in (k - 1, k, k + 1))
				loose = 4.0 if b < 30 else 2.0 if 85 < b < 235 and skin == "top" else 1.0      # the nose's tip and the canopy's ends turn faster
				e = np.array([1 / (b - a), -1 / (b - a) - 1 / (d - b), 1 / (d - b)]) / np.sqrt((d - a) / 2) * 39 ** 0.5 / BEND / 2 * self.stiff / loose
				row, v = np.zeros(len(self.moves)), 0.0
				for m, x in zip((k - 1, k, k + 1), e):
					v += x * at[m][c]
					if (skin, n, m, c) in self.where:
						row[self.where[(skin, n, m, c)]] += x
				value.append(v)
				wide.append(row)
		# Round a section each line moves with its neighbours, so the sections keep their form and no line crowds another
		for skin, names in air.SKINS.items():
			lines, first = self.shape["body"][skin], self.first[skin]
			for n, low, high in zip(names[1:-1], names, names[2:]):
				if not all(q in lines for q in (low, high)):
					continue
				for k in range(len(lines[n])):
					if not all(k < len(lines[q]) and lines[q][k][0] == lines[n][k][0] for q in (low, high)):
						continue
					p, a, b = (np.array(first[q][k][1:3], float) for q in (n, low, high))
					t = b - a
					share = float(np.clip((p - a) @ t / max(t @ t, 1e-9), 0.2, 0.8))
					sigma = FORM * min(1.0, 0.25 + lines[n][k][0] / 60.0)
					for c in (1, 2):
						row, v = np.zeros(len(self.moves)), 0.0
						for q, x in ((n, 1.0), (low, share - 1), (high, -share)):
							v += x * (lines[q][k][c] - first[q][k][c]) / sigma
							if (skin, q, k, c) in self.where:
								row[self.where[(skin, q, k, c)]] += x / sigma
						value.append(v)
						wide.append(row)
		return np.array(value), np.array(wide)

	def run(self, turns=8):
		for turn in range(turns):
			v, j, note = self.rows(6 if turn < 3 else 3)
			w = 1 / (1 + (v / 2.5) ** 2)
			b, k = self.bends()
			step = np.linalg.solve((j * w[:, None]).T @ j + k.T @ k + 0.1 * np.eye(len(self.moves)), -(j.T @ (v * w)) - k.T @ b)
			step = np.clip(step, -2.5, 2.5)
			for (s, n, i, c), x in zip(self.moves, step):
				self.shape["body"][s][n][i][c] += float(x)
			print(f"turn {turn}: {len(v)} rows, rms {np.sqrt((w * v * v).sum() / w.sum()):.2f} sigma, moved {np.abs(step).max():.2f} in at most", flush=True)
		return self.rows(6)


def main():
	get = lambda key, other: sys.argv[sys.argv.index(key) + 1] if key in sys.argv else other
	fit = Fit(float(get("--stiff", 1)), [p for p in get("--readings", "").split(",") if p])
	v, _, note = fit.run(int(get("--turns", 8)))
	left = sorted(((abs(e) * n[3], n[1], n[2]) for e, n in zip(v, note) if n[0] == "point"), reverse=True)
	print(f"{len(left)} point rows: median {np.median([m for m, *_ in left]):.2f} in, nine in ten under {np.quantile([m for m, *_ in left], 0.9):.2f}; worst " + ", ".join(f"{n} {m:.1f} at {s:.0f}" for m, n, s in left[:12]))
	r = np.array([abs(e) * n[3] for e, n in zip(v, note) if n[0] == "reading"])
	if len(r):
		print(f"{len(r)} of {fit.read} readings: median {np.median(r):.2f} in, nine in ten under {np.quantile(r, 0.9):.2f}")
	for name in fit.rims:
		m = np.array([(abs(e) * n[3], n[2]) for e, n in zip(v, note) if n[0] == "outline" and n[1] == name])
		if len(m):
			print(f"outline {name:16s} {len(m):4d} places, median {np.median(m[:, 0]):.2f} in, nine in ten under {np.quantile(m[:, 0], 0.9):.2f}, worst near {m[m[:, 0].argmax(), 1]:.0f}")
	if "--write" in sys.argv:
		fit.shape["body"] = {s: {n: [[round(float(c), 3) for c in k] for k in at] for n, at in lines.items()} for s, lines in fit.shape["body"].items()}
		path = os.path.join(HERE, "shape.json")
		with open(path + ".edit", "w") as f:
			f.write(json.dumps(fit.shape).replace('], "', '],\n "').replace('}, "', '},\n"') + "\n")
		os.replace(path + ".edit", path)


if __name__ == "__main__":
	main()
