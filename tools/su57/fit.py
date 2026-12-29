# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# fit.py [--write]: moves the body's lines (facts.json, body) onto what the photos measured: the solved points on the
# skin (points.json), the side profile of a production aircraft and Sukhoi's section through the engines, with bending
# along each line and across the lines held down. Prints what is left. The profile is in references/research (not in git).
import json, math, os, re, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
sys.path.insert(1, os.path.join(HERE, "..", "verify"))
import airframe, camera  # noqa: E402

RESEARCH = os.path.join(HERE, "references", "research", "marks-2026-12-22")
RIMS = json.load(open(os.path.join(RESEARCH, "rims.json")))        # each photo's own outline (rims.py)
SOLVED = json.load(open(os.path.join(RESEARCH, "solved.json")))["cameras"]
PHOTOS = {e["id"]: e for e in json.load(open(os.path.join(HERE, "references.json")))["references"]}
RIM = {"52-head-on-snow": 0.012, "2026-front-above": 0.015, "2026-rear-above": 0.015, "2026-rear-starboard": 0.012, "2026-starboard-takeoff": 0.015, "52-takeoff": 0.02, "p-below-bay": 0.015, "p509-below": 0.015}   # one sigma, metres
KEEP = {"2026-front-above": (0, 6.2), "2026-rear-above": (4.5, 14), "2026-rear-starboard": (0, 14.5), "2026-starboard-takeoff": (0, 14.5), "52-takeoff": (0, 14.5)}   # past these a fin or a tailplane hides the body
GEAR = {"52-head-on-snow": 0}   # its belly outline is the nose gear's doors; with the gear down the others end at the doors' front
PROUD = ((2.1, 3.0), (6.0, 6.7))   # the seeker ball and the turret stand on the outline here
PROFILE = json.load(open(os.path.join(RESEARCH, "profile.json")))
SPLIT, RUN = 4, 2      # half the columns are enough to fit by
BEND = 0.05            # a line's bend, one sigma: slope a metre, over a metre
HOLD = 0.12            # how far a knot may wander from its start where nothing measures it, metres
ON = {   # the solved points that lie on each sheet of the skin; what stands proud or is cut in is left out
	"upper": ("radome_strip_top", "radome_strip_high", "radome_strip_middle", "radome_top", "hatch_fore", "hatch_aft", "nose_light_middle", "blister_front", "windscreen_aft_low", "bow_foot", "bow_top", "window_aft_low", "canopy_panel", "side_vent_upper", "spine_louvre", "dorsal_fitting", "nacelle_joint_top", "fin_foot_front", "boom_disc_middle", "nacelle_vent_inner", "nacelle_vent_outer"),
	"hull": ("radome_strip_chine", "radome_strip_low", "trefoil_radome", "belly_panel", "belly_disc", "trefoil_nose", "diamond_hole_nose", "cheek_opening", "bay_forward_front"),
	"cowl": ("intake_bottom", "intake_stripe_low", "nacelle_grille", "bay_forward_aft", "centre_fitting", "bay_aft_front", "bay_aft_aft", "side_bay_front", "side_bay_aft", "trefoil_nacelle", "nacelle_metal_joint_outer", "intake_top_outer"),
}
RANGE = {"upper": (0.05, 17.8), "hull": (0.05, 9.4), "cowl": (7.6, 17.6)}


def rims():
	# {(photo, sheet): (pixels, normals, stations, sides, sigma in metres)}
	from PIL import Image
	out = {}
	for name, rows in RIMS.items():
		if name not in RIM:
			continue
		size = Image.open(os.path.join(HERE, "references", PHOTOS[name]["file"])).size
		low, high = KEEP.get(name, (0, 99))
		for w in ("upper", "hull"):
			q = [r for r in rows if r[4] == w and low <= r[5] <= (high if w == "upper" or name.startswith("p") else GEAR.get(name, 4.3)) and not (w == "upper" and any(a < r[5] < b for a, b in PROUD))]
			if len(q) > 8:
				out[name, w] = np.array([r[:2] for r in q]), np.array([r[2:4] for r in q]), np.array([r[5] for r in q]), np.array([r[6] for r in q]), RIM[name], np.array(size) / 2
	return out


def placed():
	# {sheet: (names, stations, points as offset and height, sigmas)}
	out = {}
	for which, starts in ON.items():
		rows = [(n, v[0], abs(v[2]), v[1], float(np.hypot(v[4], v[5]))) for n, v in airframe.POINTS["fixed"].items() if n.startswith(starts) and RANGE[which][0] <= v[0] <= RANGE[which][1]]
		if which in ("upper", "cowl"):   # the nacelle is round where the nozzle takes over
			for s in (15.6, 16.2, 16.75):
				for q in np.radians((55, 75, 90, 105, 125) if which == "upper" else (-10, -40, -65, -90, -115, -140, -170)):
					y, z = airframe.tube("nacelle", [s], [q])[0, 0, 1:]
					rows.append(("round_%d" % round(math.degrees(q)), s, y, z, 0.015))
		out[which] = [r[0] for r in rows], np.array([r[1] for r in rows]), np.array([r[2:4] for r in rows]), np.maximum([r[4] for r in rows], 0.012)
	return out


class Fit:
	def __init__(self):
		self.table = json.loads(json.dumps(airframe.FACTS["body"]))
		lines = self.table["lines"]
		lines["chine"] = {"at": self.table["edge"]["nose"]}   # the nose's edge moves too
		self.moves = [(n, k, c) for n in lines for k, r in enumerate(lines[n]["at"]) for c in ((2,) if n in ("spine", "keel") else (1, 2)) if r[0] > 0.01]
		self.first = np.array([lines[n]["at"][k][c] for n, k, c in self.moves])
		self.points, self.rims = placed(), rims()
		self.even = {w: np.arange(a, b, 0.25) for w, (a, b) in RANGE.items()}
		top = [(s, z, 0.012) for s, z in PROFILE["spine"]]
		self.runs = [("upper", "top", np.array(top)), ("hull", "bottom", np.array([(s, z, 0.012) for s, z in PROFILE["belly"]])),
			("upper", "top", np.array([(s, z, 0.015) for s, z in PROFILE["hump"] if s < 17.3])), ("cowl", "bottom", np.array([(s, z, 0.015) for s, z in PROFILE["nacelle"] if s < 17.4]))]

	def set(self, x):
		for (n, k, c), v in zip(self.moves, x):
			self.table["lines"][n]["at"][k][c] = float(v)

	def supports(self):
		# For each outline reading, the place on the skin that stands furthest out along its normal, near it
		out = {}
		for (name, w), (p, n, s, side, sigma, centre) in self.rims.items():
			even = np.arange(0.05, 14.6 if w == "upper" else 7.6, 0.05); C = np.array(SOLVED[name])
			h = airframe.Sheet(w, self.table).section(even, SPLIT, RUN); shape = h.shape[:2]
			g = np.concatenate([np.broadcast_to(even[:, None, None], (*shape, 1)), h], -1)
			near, pick = np.empty(len(p)), np.empty(len(p), int)
			for q in (1, -1):
				m = np.flatnonzero(side == q)
				if not len(m):
					continue
				xy, z = camera.project(C, np.stack([-g[..., 0], g[..., 2], g[..., 1] * q], -1).reshape(-1, 3), centre)
				for i in m:
					d = xy - p[i]; reach = 0.12 * C[0] / z.mean()
					along = np.abs(d @ [-n[i, 1], n[i, 0]]) < reach
					row = np.repeat(np.abs(even - s[i]) < 0.8, shape[1])
					v = np.where(along & row, d @ n[i], -1e9); pick[i] = v.argmax()
			out[name, w] = even[pick // g.shape[1]], pick % g.shape[1]
		return out

	def residuals(self, normals=None, moved=None):
		# In sigmas. normals: the direction and place each point is judged against, held through one step's derivatives.
		# moved: the line one knot of which has moved since the last full reading, so only its sheets are read again
		out, keep = [], []
		fresh = set(airframe.SHEETS) if moved is None else {"upper", "hull"} if moved == "chine" else {w for w, names in airframe.SHEETS.items() if moved in names}
		if moved is None:
			self.memo = {}

		def read(key, w, work):
			if moved is None:
				self.memo[key] = work()
			return self.memo[key] if moved is None or w not in fresh else work()

		sheets = {w: airframe.Sheet(w, self.table) for w in airframe.SHEETS}
		for i, (w, (names, s, p, sigma)) in enumerate(self.points.items()):
			g = read(("points", w), w, lambda: sheets[w].section(s, SPLIT, RUN))
			a, b = g[:, :-1], g[:, 1:]
			if normals is None:
				d = b - a
				u = np.clip(((p[:, None] - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-12), 0, 1)
				far = np.hypot(*np.moveaxis(p[:, None] - a - u[..., None] * d, -1, 0))
				j = far.argmin(1)
				r = np.arange(len(s))
				t = d[r, j] / np.maximum(np.hypot(*d[r, j].T), 1e-9)[:, None]
				keep.append((j, u[r, j], np.stack([-t[:, 1], t[:, 0]], -1)))
			else:
				keep.append(normals[i])
			j, u, n = keep[-1]
			r = np.arange(len(s))
			on = a[r, j] * (1 - u[:, None]) + b[r, j] * u[:, None]
			out.append(((on - p) * n).sum(-1) / sigma)
		for i, (w, how, rows) in enumerate(self.runs):
			h = read(("run", i), w, lambda: sheets[w].section(rows[:, 0], SPLIT, RUN)[..., 1])
			out.append(((h.max(1) if how == "top" else h.min(1)) - rows[:, 1]) / rows[:, 2])
		for (name, w), (p, n, s, side, sigma, centre) in self.rims.items():
			def work():
				at, j = self.support[name, w]; C = np.array(SOLVED[name])
				h = sheets[w].section(at, SPLIT, RUN)[np.arange(len(at)), j]
				xy, z = camera.project(C, np.stack([-at, h[:, 1], h[:, 0] * side], -1), centre)
				return ((xy - p) * n).sum(-1) * z / C[0] / sigma
			out.append(read((name, w), w, work))
		measured = sum(len(v) for v in out)
		x = np.array([self.table["lines"][n]["at"][k][c] for n, k, c in self.moves])
		out.append((x - self.first) / HOLD)
		for n, line in self.table["lines"].items():   # bending along the line
			at = np.array(line["at"])
			for c in ((2,) if n in ("spine", "keel") else (1, 2)):
				h, d = np.diff(at[:, 0]), np.diff(at[:, c]) / np.diff(at[:, 0])
				out.append((np.diff(d) / np.sqrt((h[1:] + h[:-1]) / 2) / BEND * (0.35 if n in ("spine", "keel") else 1) / np.where(at[1:-1, 0] < 2.2, 4, 1))[1 if at[0, 0] < 0.01 else 0:])
		s, z = np.array(PROFILE["chine"]).T   # the chine's own line in the side view, and its solved points
		out.append((airframe.edge(s, table=self.table)[:, 1] - z) / 0.015)
		for name in ("radome_chine_right", "chine_extension_right", "radome_strip_chine_front_right"):
			q = airframe.point(name); out.append((airframe.edge(q[:1], table=self.table)[0] - q[1:]) / 0.012)
		nose = np.array(self.table["edge"]["nose"]); drawn = np.array(airframe.PATENT["width"]["rows"]) * airframe.DRAWN
		out.append((nose[1:, 1] - np.interp(nose[1:, 0], drawn[:, 0], drawn[:, 1:].mean(1) - 0.025))[nose[1:, 0] < 5.6] / 0.015)   # less the drawing's line: two photos from below measure 25 mm under it, 0.3 to 5 m aft
		# across the nose and the canopy: each corner turns about as much as the next, and lies about as far from it
		for w, at, even in (("upper", np.array([0.35, 0.7, 1.04, 1.4, 1.8, 2.2]), 0.25), ("hull", np.array([0.35, 0.7, 1.04, 1.4, 1.8, 2.2, 3, 4, 5]), 0.25), ("upper", np.array([2.6, 3.0, 3.4, 3.8, 4.2, 4.6, 5.0, 5.4, 5.8]), 0.3)):
			c = sheets[w].corners(at)[..., :2]; d = np.diff(c, axis=1); long = np.hypot(*np.moveaxis(d, -1, 0))
			turn = np.diff(np.unwrap(np.arctan2(d[..., 1], d[..., 0]), axis=1), axis=1)
			out.append((np.diff(turn, axis=1) / even).ravel()); out.append((np.diff(long, axis=1) / long.mean(1, keepdims=True) / 0.5).ravel())
		return np.concatenate(out), keep, measured

	def run(self, rounds=5):
		x = self.first.copy()
		for step in range(rounds):
			self.set(x)
			self.support = self.supports()
			r, keep, m = self.residuals()
			print("round %d: measured rms %.2f sigmas, all %.1f" % (step, np.sqrt((np.clip(r[:m], -20, 20) ** 2).mean()), (r**2).sum()))
			J = np.empty((len(r), len(x)))
			for i in range(len(x)):
				y = x.copy(); y[i] += 1e-4
				self.set(y)
				J[:, i] = (self.residuals(keep, self.moves[i][0])[0] - r) / 1e-4
			self.set(x)
			w = np.ones(len(r)); w[:m] = 1 / np.sqrt(1 + (r[:m] / 3) ** 2)   # a point far off pulls less
			A, b = J * w[:, None], -r * w
			x = x + np.clip(np.linalg.solve(A.T @ A + 1e-6 * np.eye(len(x)), A.T @ b), -0.15, 0.15)
		self.set(x)
		return x

	def report(self):
		self.support = self.supports()
		r, _, m = self.residuals()
		i = 0
		for w, (names, s, p, sigma) in self.points.items():
			rows = sorted(zip(names, s, r[i:i + len(s)] * sigma, sigma), key=lambda q: -abs(q[2]))
			print("%s: %d points, median %.0f mm; worst " % (w, len(s), 1000 * np.median(np.abs(r[i:i + len(s)] * sigma))) + ", ".join("%s %.1f %+.0f" % (n, t, 1000 * d) for n, t, d, _ in rows[:9]))
			i += len(s)
		for w, how, rows in self.runs:
			d = r[i:i + len(rows)] * rows[:, 2]; i += len(rows)
			k = np.abs(d).argsort()[::-1][:5]
			print("%s %s: median %.0f mm; worst " % (w, how, 1000 * np.median(np.abs(d))) + ", ".join("%.1f %+.0f" % (rows[q, 0], 1000 * d[q]) for q in k))
		for (name, w), (p, n, s, side, sigma, _) in self.rims.items():
			d = r[i:i + len(p)] * sigma; i += len(p)
			bins = [(b, d[(s >= b) & (s < b + 1.5)]) for b in np.arange(0, 15, 1.5)]
			print("%-24s %-5s %3d readings, median %.0f mm; by station " % (name, w, len(p), 1000 * np.median(np.abs(d))) + " ".join("%.1f:%+.0f" % (b, 1000 * np.median(v)) for b, v in bins if len(v) > 3))


def write(table):
	path = os.path.join(HERE, "facts.json")
	facts = json.loads(open(path).read())
	facts["body"]["edge"]["nose"] = [[round(v, 4) for v in r] for r in table["edge"]["nose"]]
	table["lines"].pop("chine", None)
	facts["body"]["lines"] = {n: {**facts["body"]["lines"][n], "at": [[round(v, 4) for v in r] for r in line["at"]]} for n, line in table["lines"].items()}
	text = json.dumps(facts, indent="\t", ensure_ascii=False)
	text = re.sub(r"\[\s*(-?[\d.e-]+(?:,\s*-?[\d.e-]+)*)\s*\]", lambda m: "[" + ", ".join(v.strip() for v in m[1].split(",")) + "]", text)
	assert json.loads(text) == facts
	open(path, "w").write(text + "\n")


if __name__ == "__main__":
	fit = Fit()
	fit.run()
	fit.report()
	if "--write" in sys.argv:
		write(fit.table)
