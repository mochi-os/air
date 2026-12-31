# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Harpoon as drafts, one with every part a closed solid, and tests what check.py does not: its openings open and
# its solids solid, the intake's ramp let into a skin with no hole in it, its wings and fins thinner at the tip, its bands
# where they are laid, every piece of it held by another, and the same bytes from the same inputs. Painted, that its sheet
# is read where it was painted, the ramp's floor included.
#
# usage: python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 1200 python3 -I test_build.py
import importlib.util, json, math, subprocess, sys, tempfile, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import check  # noqa: E402
import convert  # noqa: E402
import model as verify  # noqa: E402

found = importlib.util.spec_from_file_location("rounds", HERE.parent / "missiles/test_build.py")
rounds = importlib.util.module_from_spec(found)
found.loader.exec_module(rounds)

INCH = 0.0254
LAYOUT = check.missiles.FACTS["layout"]["agm84d"]
ZERO = 9.63   # the nose's own station
BUILT = {}


def build(name, *options):
	folder = Path(BUILT["folder"].name)
	glb, points = folder / f"{name}.glb", folder / f"{name}.json"
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-t", "2", "-P", str(HERE.parent / "missiles/build.py"), "--", "agm84d", str(glb), str(points), *options, "--facts", str(folder / "facts.json")],
		capture_output=True, text=True)
	if run.returncode:
		raise RuntimeError(f"{name}: exit {run.returncode}\n" + run.stdout[-3000:] + run.stderr[-3000:])
	return glb, points


def setUpModule():
	BUILT["folder"] = tempfile.TemporaryDirectory()
	(Path(BUILT["folder"].name) / "facts.json").write_text(json.dumps(convert.converted(check.FACTS)))
	BUILT.update(whole=build("whole", "--draft", "--whole"), draft=build("draft", "--draft"), again=build("again", "--draft"))


def tearDownModule():
	BUILT["folder"].cleanup()


def winding(triangles, points, chunk=400):
	# how many times the closed surfaces wind round each point
	out = np.zeros(len(points))
	for i in range(0, len(points), chunk):
		p = points[i : i + chunk, None, None]
		a, b, c = (triangles[None, :, k] - p[:, :, 0] for k in range(3))
		la, lb, lc = (np.linalg.norm(v, axis=-1) for v in (a, b, c))
		top = np.einsum("...j,...j->...", a, np.cross(b, c))
		bottom = la * lb * lc + np.einsum("...j,...j->...", a, b) * lc + np.einsum("...j,...j->...", b, c) * la + np.einsum("...j,...j->...", c, a) * lb
		out[i : i + chunk] = np.sum(2 * np.arctan2(top, bottom), axis=1) / (4 * math.pi)
	return out


def pieces(triangles):
	# which closed piece each triangle lies in: those sharing an edge
	_, corner = np.unique(np.round(triangles.reshape(-1, 3), 6), axis=0, return_inverse=True)
	corner, owner, edges = corner.reshape(-1, 3), np.arange(len(triangles)), {}

	def root(i):
		while owner[i] != i:
			owner[i] = owner[owner[i]]
			i = owner[i]
		return i
	for t, (a, b, c) in enumerate(corner.tolist()):
		for e in ((a, b), (b, c), (c, a)):
			other = edges.setdefault((min(e), max(e)), t)
			owner[root(t)] = root(other)
	return np.unique([root(i) for i in range(len(triangles))], return_inverse=True)[1]


def parts(name, materials=None):
	glb, points = BUILT[name]
	document = json.loads(points.read_text())
	return verify.Model(str(glb)).parts(verify.pose(document["joints"], {}), materials=materials), document["points"]


def at(*places):
	# the model's axes of places given by the Navy's station, inches off the axis and degrees from the top toward starboard
	s, r, roll = np.array(places, float).T
	a = np.radians(roll)
	return np.stack([LAYOUT["gravity"] + ZERO - s, r * np.cos(a), r * np.sin(a)], -1) * INCH


class Shape(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.parts = parts("whole")[0]
		cls.all = np.concatenate(list(cls.parts.values()))

	def held(self, triangles, places):
		return {k for k, inside in zip(places, winding(triangles, at(*places.values())) > 0.5) if inside}

	def test_the_checker_passes_it(self):
		for how in ("whole", "draft"):
			rows = check.measure("agm84d", *BUILT[how])
			self.assertEqual([r for r in rows if check.failed(r)], [], how)
			self.assertEqual(check.unaccounted("agm84d", rows), [])

	def test_its_solids_are_solid_and_its_openings_open(self):
		beside = lambda station, off, across, roll: (station, math.hypot(off, across), roll + math.degrees(math.atan2(across, off)))   # off a wing's or a fin's middle
		solid = {"the body": (100, 3, 0), "beside the ramp": (105, 6.5, 214), "under the ramp's floor": (112.5, 5.2, 180), "the intake's fairing": (120, 7.6, 180), "the spine": (126, 7.1, 0),
			"the altimeter's housing": (32.5, 7.1, 180), "beside its window": (35.3, 7.2, 206), "its thin end": (38.2, 6.9, 180), "a lug's crown": (68.4, 9.05, 0), "a wing": (105, 14, 45), "a wing's glove": beside(90, 8.0, 0.48, 135), "its clamp": beside(98, 7.6, 0.8, 225), "the blister ahead of an upper wing": (84.5, 7.0, 315), "a fin": (156, 14, 225),
			"a fin's shaft": beside(152.8, 7.5, 0.58, 315)}
		empty = {"the ramp": (112.5, 6.2, 180), "the ramp's narrow end": (92, 6.65, 180), "ahead of the ramp": (88, 6.8, 180), "a lug's eye": (68.4, 7.8, 0), "between the wings": (105, 9, 90),
			"over the altimeter's window": (35.3, 7.2, 180), "over its thin end": (38.2, 7.2, 180), "the open tail": (160, 1, 0), "ahead of a lower wing": (84.5, 7.0, 135), "over the clamp": beside(98, 8.4, 0.8, 225), "over the shaft": beside(152.8, 8.1, 0.58, 315)}
		self.assertEqual(self.held(self.all, {**solid, **empty}), set(solid))

	def test_the_skin_is_one_closed_surface_round_the_ramp(self):
		body = self.parts["body"]
		_, corner = np.unique(np.round(body.reshape(-1, 3), 6), axis=0, return_inverse=True)
		seen = {}
		for a, b, c in corner.reshape(-1, 3).tolist():
			self.assertEqual(len({a, b, c}), 3)   # no face with two corners in one place
			for edge in ((a, b), (b, c), (c, a)):
				seen[edge] = seen.get(edge, 0) + 1
		self.assertEqual({e for e, n in seen.items() if n != 1 or seen.get(e[::-1]) != 1}, set())

	def test_its_wings_and_fins_thin_toward_the_tip(self):
		for part, station in (("wings", 108.0), ("fins", 157.0)):
			section = LAYOUT[part]["section"]
			tip = max(r for _, r in LAYOUT[part]["outline"])
			root = min(r for _, r in LAYOUT[part]["outline"])
			blade = self.parts[f"{part[:-1]}_upper_right"]
			for off in (tip - 0.4, (tip + root) / 2 + 2):
				share = (off - root) / (tip - root)
				half = (section["full"] + (section["tip"]["full"] - section["full"]) * share) / 2
				for side in (1, -1):
					turn = lambda across: 45 + side * math.degrees(math.atan2(across, off))
					places = {"in": (station, math.hypot(off, half - 0.03), turn(half - 0.03)), "out": (station, math.hypot(off, half + 0.03), turn(half + 0.03))}
					self.assertEqual(self.held(blade, places), {"in"}, f"{part} {off:.1f} in off the axis")

	def test_its_bands_lie_where_they_are_laid(self):
		for name, (fore, aft) in (("explosive", (47.96, 49.88)), ("propellant", (142.0, 143.85))):
			band = parts("draft", [name])[0]["body"].reshape(-1, 3)
			stations = LAYOUT["gravity"] + ZERO - band[:, 0] / INCH
			self.assertAlmostEqual(stations.min(), fore, 3)
			self.assertAlmostEqual(stations.max(), aft, 3)
			self.assertGreater(np.ptp(np.arctan2(band[:, 2], band[:, 1])), 6.0)   # right round

	def test_every_piece_is_held_by_another(self):
		metal = self.parts["fittings"]
		number, loose = pieces(metal), []
		for n in range(number.max() + 1):
			own = metal[number == n]
			rest = np.concatenate([metal[number != n], *(p for k, p in self.parts.items() if k != "fittings")])
			spots = np.concatenate([own.reshape(-1, 3), own.mean(1), (own + np.roll(own, 1, axis=1)).reshape(-1, 3) / 2])
			if not (winding(rest, spots) > 0.5).any():
				loose.append([round(float(v) / INCH, 1) for v in own.reshape(-1, 3).mean(0)])
		self.assertEqual(loose, [])
		self.assertGreater(number.max(), 60)

	def test_every_lookup_reads_the_place_it_looks_at(self):
		# painted: no other round wears a ramp, whose floor lies apart on the sheet from the skin its sides stand it off
		kept = Path(BUILT["folder"].name) / "bakes.npz"
		glb, _ = build("painted", "--bakes", str(kept))
		self.assertEqual(rounds.Sheet(glb, kept).strays(), ({}, {}))

	def test_the_same_inputs_build_the_same_bytes(self):
		for k in range(2):
			self.assertEqual(BUILT["draft"][k].read_bytes(), BUILT["again"][k].read_bytes())


if __name__ == "__main__":
	unittest.main()
