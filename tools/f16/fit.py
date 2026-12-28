# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Moves the body's lines (facts.json `body`, airframe.py) onto the photos: the skin through the points solved or matched
# between photos, and just touching each traced outline, with the bending along every line held down.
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
RUNS = {"nose": (-6, 223, 3.0), "intake": (161, 205, 3.0), "body": (205, 495, 3.5), "housing": (495, 526, 3.1), "glass": (92, 215, 3.0), "base": (347, 531, 3.0)}
# Each outline: the skins that make it, and the lines it may touch
OUTLINES = {
	"radome_upper": ({"nose": ("brow", "spine")}, (-7, 66)), "radome_lower": ({"nose": ("chin", "bilge")}, (-7, 66)),
	"nose_upper": ({"nose": ("brow", "spine")}, (62, 92)), "chin": ({"nose": ("chin", "bilge")}, (62, 158)),
	"new_nose_side": ({"nose": ("chin", "spine")}, (-7, 97)), "canopy_top": ({"glass": ("flank", "crown")}, (91, 216)),
	"canopy_side": ({"glass": ("foot", "crown")}, (91, 216)),
	"finbase_top": ({"base": ("rim", "ridge")}, (346, 440)), "finbase_side": ({"base": ("hem", "ridge")}, (346, 531)),
	"spine": ({"nose": ("shoulder", "spine"), "body": ("shoulder", "spine")}, (215, 348)),
	"housing_side": ({"body": ("brow", "spine"), "housing": ("side", "spine")}, (440, 526)),
	"body_side": ({"nose": ("over", "spine"), "body": ("over", "spine")}, (90, 495)),
	"keel": ({"body": ("keel", "corner"), "housing": ("keel", "corner")}, (205, 526)), "intake_side": ({"intake": ("keel", "top"), "body": ("keel", "root")}, (161, 420)),
}
# Points of the shared solve that lie on the skin, and how near to it: [skins, inches]
POINTS = {
	"radome_top": 0.4, "radome_bottom": 0.4, "radome_side": 0.4, "receptacle_fore": 0.4, "receptacle_aft": 0.4, "vane": 0.4, "bow_foot": 0.5, "sill_fore": 0.5,
	"finbase_fore": 0.5, "glass_aft": 0.4, "canopy_foot": 0.4, "ventral_fore_root": 0.6, "ventral_aft_root": 0.6,
	"fin_foot_leading": 0.5, "new_finbase_plate": 0.6, "new_finbase_scoop_bottom_fore": 0.6, "new_finbase_scoop_top_fore": 0.6, "finbase_aft_top": 0.5,
	"gunport_fore": 0.8, "gunport_aft": 0.8, "intake_light": 0.8, "new_light_fairing_aft": 0.6, "new_light_fairing_fore": 0.6, "new_belly_light": 1.0,
	"new_belly_patch_aft": 0.6, "new_belly_patch_fore": 0.6, "new_blister_aft": 0.6, "new_canopy_panel_corner": 0.4, "new_chin_oval": 0.6, "new_chin_panel_aft": 0.6,
	"new_chin_panel_fore": 0.6, "new_grid_slot": 0.6, "new_gun_panel_fore": 0.6, "new_radome_strip_aft": 0.5, "new_radome_strip_fore": 0.5,
	"new_radome_strip_side": 0.5, "new_shelf_vent": 0.6, "new_spine_disc": 0.5, "new_static_lower": 0.5, "new_static_upper": 0.5, "new_gun_bar_inner": 0.8, "new_gun_bar_outer": 0.8,
}
# Edges solved in space (references/research/curves.json) that a line follows, and those that lie on a skin
TIES = {"frame_top": ("sill", "foot"), "glass_aft_edge": ("sill", "foot"), "shelf_top": ("over",), "shelf_bottom": ("under",), "strake_crease": ("root",), "shelf_crease": ("root",), "finbase_foot": ("hem",)}
LAID = {
	"sill": "nose", "bow_fore": "glass", "bow_aft": "glass", "lip_outer": "intake", "seam_446": "body",
	"ring_seam": "body", "seam_495": "housing", "ring_seam_low": "housing", "main_door_fore": "body", "main_door_aft": "body",
}
CENTRES = {"bow_fore": 121, "bow_aft": 121, "lip_outer": 77, "seam_446": 95, "ring_seam": 99.6, "seam_495": 99.6, "ring_seam_low": 99.6, "main_door_fore": 85, "main_door_aft": 85}
HOOK, BARE = (416, 484), ("dvids10105785", "dvids8702274", "dvids7325553")  # where the stowed hook hangs under the belly, and the photos whose belly line is the skin's own there
APART = ("speedbrake", "shelf_aft", "scoop_")  # points on parts that stand off the skin
RING = {"cheek": -64, "bilge": -38, "under": -13, "over": 13, "brow": 38, "shoulder": 61, "sill": 78}  # the nose lines' places round the radome, degrees
BASE = ("fairing_inlet", "fin_foot", "new_finbase_plate", "new_finbase_scoop", "new_finbase_aft_low", "finbase_")
BEND = 0.035  # one sigma of a line's bend: change of slope over a foot


def shares(skin, s):
	"""How far each column of each section follows each line: (stations, lines, columns, 2), and the lines' shares of their knots."""
	r = skin.corners(s)[..., 2]
	n = len(skin.names)
	unit = np.broadcast_to(np.eye(n)[:, :, None], (n, n, 2))
	whole = np.stack([airframe.rounded(np.broadcast_to(unit[k], (len(s), n, 2)), r, 4, 2, open=skin.which in airframe.OPEN) for k in range(n)], 1)
	return whole


def follow(at, column, s):
	"""A line's value at stations and its slope by each knot's own: (stations,), (stations, knots)."""
	p = [list(k) for k in at]
	first = airframe.curved(p, column)(s)
	out = np.zeros((len(s), len(p)))
	for k in range(len(p)):
		p[k][column] += 1e-4
		out[:, k] = (airframe.curved(p, column)(s) - first) / 1e-4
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
					if c == 1 and line in airframe.MIDDLE or knot[0] > entry.get("held", 999) or line in ("under", "over") and 100 < knot[0] < 382 or line in airframe.SKINS["glass"] and not (105 if line == "foot" else 94) < knot[0] < 213:
						continue
					self.slot[line, k, c] = len(self.slot)
		self.traces, self.points, self.ties = self.outlines(), self.places(), []
		for name, rows in json.loads((RESEARCH / "curves.json").read_text()).items():
			for at, x, y, dx, dy in rows:
				if name in CENTRES:
					a, s = np.radians(at), x
					p, sigma = np.array([y * np.cos(a), CENTRES[name] + y * np.sin(a)]), dy
				else:
					s, p, sigma = at, np.array([x, y]), max(dx, dy)
				if name == "splitter":  # its knots stand at buttlines
					s, p, sigma = x, np.array([at, y]), dy
				if name in LAID and sigma < 1:
					self.points.append((f"{LAID[name]}:{name}_{at:.0f}", s, p, float(np.hypot(sigma, 0.3))))
				for line in TIES.get(name, ()):
					self.ties += [(line, c, s, float(p[c - 1]), float(np.hypot((dx, dy)[c - 1], 0.2))) for c in (1, 2)]

	def outlines(self):
		out, marks = [], solve.load(RESEARCH / "marks")
		extra = RESEARCH / "traces.json"
		if extra.exists():
			for photo, edges in json.loads(extra.read_text()).items():
				marks.setdefault(match.named(photo), {}).setdefault("edges", {}).update(edges)
		for photo, entry in marks.items():
			c, middle = match.CAMERAS[photo]
			for name, line in entry.get("edges", {}).items():
				bare = name.removesuffix("_left").removesuffix("_right")
				if bare not in OUTLINES or len(line) < 4 or f"{photo}:{name}" in airframe.BODY.get("aside", {}):
					continue
				t = np.array(line, float)
				way = np.gradient(t, axis=0)
				normal = np.stack([-way[:, 1], way[:, 0]], 1) / np.linalg.norm(way, axis=1)[:, None]
				# outward is away from the body's middle at the same place
				axis = np.array([[f, 105.0 if f > 90 else 91 + 0.1 * f, 0] for f in np.linspace(*OUTLINES[bare][1], 80)])
				if bare in ("canopy_top", "canopy_side"):
					axis[:, 1] = 121
				if bare.startswith("finbase"):
					axis[:, 1] = 124
				q = camera.project(c, np.array([solve.metres(a) for a in axis]), middle)[0]
				near = q[np.linalg.norm(t[:, None] - q[None], axis=2).argmin(1)]
				normal *= np.sign(((t - near) * normal).sum(1))[:, None]
				out.append((photo, name, bare, t, normal))
		return out

	def places(self):
		out = []
		for name, p in match.json.loads((RESEARCH / "solved.json").read_text())["points"].items():
			bare = name.removesuffix("_left").removesuffix("_right")
			if bare in POINTS:
				s, w, b = p["at"]
				if any(n.removesuffix("_left") == bare for n, *_ in out):  # a pair is one point
					continue
				out.append((name, s, np.array([abs(b), w]), float(np.hypot(POINTS[bare], np.mean(p["sigma"][1:])))))
		for file in sorted((RESEARCH / "matches").glob("*.json")):
			if file.stem.endswith("-edges"):
				continue
			for name, seen in json.loads(file.read_text()).items():
				if len(seen) < 2 or name in airframe.BODY.get("aside", {}) or name.startswith(APART):
					continue
				at, off, apart = match.triangulated(seen)
				if off.max() < 1.2 and apart > 10:
					out.append((name, at[0], np.array([abs(at[2]), at[1]]), 0.5 + float(off.max()) / 2))
		return out

	def section(self, which, s):
		"""The skin's points at stations (stations, columns, 2) and what each follows: a list of (slots, slopes)."""
		skin = airframe.Skin(which, self.table)
		h = skin.half(s, 4, 2)
		own = shares(skin, s)
		wide = np.zeros((*h.shape, len(self.slot)), np.float32)
		for i, line in enumerate(skin.names):
			for c in (1, 2):
				_, by = follow(self.table[line]["at"], c, s)
				for k in range(by.shape[1]):
					j = self.slot.get((line, k, c))
					if j is not None and by[:, k].any():
						wide[:, :, c - 1, j] += by[:, k, None] * own[:, i, :, c - 1]
		return h, wide

	def skins(self, s, bilateral, w):
		"""Which skin a point belongs to by its station and height."""
		if s < airframe.BODY["step"]:
			if s > airframe.BODY["lip"] and w < 85 + (s - 160) * 0.1:
				return "intake"
			return "nose"
		return "body" if s < airframe.BODY["aft"] else "housing" if s < airframe.BODY["ring"] else None

	def rows(self, near):
		value, wide, note = [], [], []
		grids = {}
		for which, (a, b, step) in RUNS.items():
			s = np.arange(a, b + 0.1, step)
			grids[which] = (s, *self.section(which, s))
		groups = {}
		for name, s, p, sigma in self.points:
			which = name.split(":")[0] if ":" in name else "glass" if name.startswith(("canopy_foot", "glass_aft")) else "base" if name.startswith(BASE) else self.skins(s, *p)
			if which is not None:
				groups.setdefault(which, []).append((name, s, p, sigma))
		every = []
		for which, those in groups.items():
			h, by = self.section(which, np.array([s for _, s, _, _ in those]))
			every += [(*one, h[i : i + 1], by[i : i + 1]) for i, one in enumerate(those)]
		for name, s, p, sigma, h, by in every:
			a, b = h[0, :-1], h[0, 1:]
			d = b - a
			f = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
			q = a + d * f[:, None]
			k = np.hypot(*(p - q).T).argmin()
			normal = np.array([d[k, 1], -d[k, 0]]) / max(np.hypot(*d[k]), 1e-9)
			slope = normal @ (by[0, k] * (1 - f[k]) + by[0, k + 1] * f[k])
			value.append(float((q[k] - p) @ normal) / sigma), wide.append(slope / sigma), note.append(("point", name, s, sigma))
		for photo, name, bare, t, normal in self.traces:
			c, middle = match.CAMERAS[photo]
			every, tag = [], []
			for which, (first, last) in OUTLINES[bare][0].items():
				s, h, _ = grids[which]
				lo, hi = (airframe.column(which, n, 4, 2) for n in (first, last))
				lo, hi = (0 if lo == airframe.column(which, airframe.SKINS[which][0], 4, 2) else lo), (h.shape[1] - 1 if last == airframe.SKINS[which][-1] else hi)
				i = np.flatnonzero((s >= OUTLINES[bare][1][0]) & (s <= OUTLINES[bare][1][1]) & ((s <= 205) | (which != "nose")))
				j = np.arange(max(lo, 0), hi + 1)
				ii, jj = (v.ravel() for v in np.meshgrid(i, j, indexing="ij"))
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
				strip = np.flatnonzero(np.abs(away[:, 0] * n[1] - away[:, 1] * n[0]) < 2.2 * inch)
				if not len(strip):
					continue
				k = strip[(away[strip] @ n).argmax()]
				miss = float(away[k] @ n) / inch
				if abs(miss) > near:
					continue
				which, a, b, side = tag[k]
				if bare == "keel" and HOOK[0] < every[k, 0] < HOOK[1] and photo not in BARE:
					continue
				by = grids[which][2][a, b]
				value.append(miss / sigma), wide.append((by[1] * (up[k] @ n) + by[0] * (out[k] @ n) * side) / inch / sigma)
				note.append((photo, name, every[k, 0], sigma))
		return np.array(value), np.array(wide), note

	def bends(self):
		"""What holds the lines where no photo does: little bending along each, and loosely the first shape."""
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
				add([((line, m, c), e) for m, e in zip((k - 1, k, k + 1), w)], own * 0.5, BEND * (4 if at[k][0] < 30 else 2 if line in ("crown", "haunch", "flank") else 1))
			add([((line, k, c), 1)], first[k][c], self.table[line].get("loose", 3.0))
		for line, c, s, target, sigma in self.ties:
			_, by = follow(self.table[line]["at"], c, np.array([s]))
			now = float(airframe.curved(self.table[line]["at"], c)(s))
			row = np.zeros(len(self.slot))
			for k in np.flatnonzero(by[0]):
				if (line, k, c) in self.slot:
					row[self.slot[line, k, c]] = by[0, k] / sigma
			value.append((now - target) / sigma), wide.append(row)
		for k, knot in enumerate(self.table["chin"]["at"]):
			s = knot[0]
			if s > 64.5:
				break
			loose = 0.05 if s < 60 else 0.15
			for line in ("cheek", "bilge", "under", "over", "brow", "shoulder", "sill"):
				a = np.radians(RING[line])
				if line != "over":  # half the width, by the line just over the widest place
					add([((line, k, 1), 1), (("over", k, 1), -np.cos(a) / np.cos(np.radians(RING["over"])))], 0, loose)
				if line not in ("over", "under"):  # its height between the widest place's, read off the line over it, and the far end's
					share, low = np.sin(abs(a)), np.sin(np.radians(RING["over"]))
					near, end = ("over", "spine") if a > 0 else ("under", "chin")
					middle = (1 - share) / (1 - low)
					add([((line, k, 2), 1), ((near, k, 2), -middle), ((end, k, 2), middle * low - share)], 0, loose)
			low = np.sin(np.radians(RING["over"]))
			add([(("over", k, 2), 1), (("spine", k, 2), -low), (("under", k, 2), -1), (("chin", k, 2), low)], 0, loose)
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
