# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the launcher as a draft with every part a closed solid, and tests what check.py does not: its openings open and
# its solids solid, every piece of it held by another, clear of the missile that hangs from it, and the same bytes from the
# same inputs.
#
# usage: python3 /home/alistair/mochi/claude/scripts/heavy.py 2 -- timeout 600 python3 -I test_build.py
import importlib.util, json, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import check  # noqa: E402
import model as verify  # noqa: E402

# the Maverick's launcher's: how many solids lie round a place, and the closed pieces
spec = importlib.util.spec_from_file_location("maverick_build", HERE.parent / "maverick/test_build.py")
maverick = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(HERE.parent / "maverick"))
sys.modules.pop("check")      # it imports the Maverick's own
spec.loader.exec_module(maverick)
sys.modules["check"] = check
winding, pieces = maverick.winding, maverick.pieces

INCH = 0.0254
LAYOUT = {k: check.value(v) for k, v in check.FACTS["layout"]["lau118"].items()}
BUILT = {}


def build(name, *options):
	folder = Path(BUILT["folder"].name)
	glb, points = folder / f"{name}.glb", folder / f"{name}.json"
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-t", "2", "-P", str(HERE / "launcher.py"), "--", "lau118", str(glb), str(points), *options], capture_output=True, text=True)
	if run.returncode:
		raise RuntimeError(f"{name}: exit {run.returncode}\n" + run.stdout[-3000:] + run.stderr[-3000:])
	return glb, points


def setUpModule():
	BUILT["folder"] = tempfile.TemporaryDirectory()
	jobs = {"whole": ("--draft", "--whole"), "draft": ("--draft",), "again": ("--draft",)}
	with ThreadPoolExecutor(3) as pool:
		made = {name: pool.submit(build, name, *options) for name, options in jobs.items()}
		BUILT.update({name: job.result() for name, job in made.items()})


def tearDownModule():
	BUILT["folder"].cleanup()


def at(*places):
	# the model's axes of places in the launcher's facts: station, right, up
	s, y, z = np.array(places, float).T
	return np.stack([LAYOUT["gravity"][0] - s, z - LAYOUT["gravity"][1], y], -1) * INCH


class Launcher(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		glb, points = BUILT["whole"]
		cls.body = verify.Model(str(glb)).parts(verify.pose({}, {}))["body"]

	def held(self, places):
		return dict(zip(places, winding(self.body, at(*places.values())) > 0.5))

	def test_the_checker_passes_it(self):
		for how in ("whole", "draft"):
			rows = check.measure("lau118", *BUILT[how])
			self.assertEqual([r for r in rows if check.failed(r)], [], how)
			self.assertEqual(check.unaccounted("lau118", rows), [])

	def test_its_parts_are_solid(self):
		solid = {"the box": (105, 1.2, 9), "the forward fairing": (74, 0.3, 9), "the after fairing": (130, 1.2, 9), "the skirt's shelf": (100, 4.5, 11.9), "the forward track's side": (88, 1.4, 5.9), "its lip": (88, 1.0, 5.77), "the after track's web": (120, 0.7, 6.0), "its foot": (120, 1.3, 5.4),
			"a lug's bar": (86.15, 0, 14.8), "a lug's leg": (116.15, 0.8, 13.9), "the umbilical's bumper": (77.9, 0, 6.6), "its block": (81.3, 0.5, 6.6), "a connector": (136.2, 0, 13.1)}
		self.assertEqual({k for k, v in self.held(solid).items() if not v}, set())

	def test_its_openings_are_open(self):
		empty = {"under the skirt": (100, 3.8, 11.0), "a lug's eye": (86.15, 0, 13.8), "the forward track's slot": (88, 0.62, 5.77), "over its lips, where a hanger's flange runs": (88, 1.1, 5.86), "and over that": (88, 1.1, 6.16),
			"beside the after track's web, under a hanger's lip": (122, 0.85, 5.8), "and over it": (122, 0.85, 6.35), "beside its foot": (122, 1.75, 5.4), "between the tracks": (105, 0, 5.7)}
		self.assertEqual({k for k, v in self.held(empty).items() if v}, set())

	def test_every_piece_is_held_by_another(self):
		number = pieces(self.body)
		loose = []
		for n in range(number.max() + 1):
			own, rest = self.body[number == n], self.body[number != n]
			corners = own.reshape(-1, 3)
			spots = np.concatenate([corners, own.mean(1), (own + np.roll(own, 1, axis=1)).reshape(-1, 3) / 2])
			if (winding(rest, spots) > 0.5).any():
				continue
			near = rest.reshape(-1, 3)
			near = near[((near > corners.min(0)) & (near < corners.max(0))).all(1)]
			if not len(near) or not (winding(own, near) > 0.5).any():
				loose.append([round(float(v), 3) for v in corners.mean(0)])
		self.assertEqual(loose, [])
		self.assertGreater(number.max(), 15)

	def test_it_stands_clear_of_the_missiles_body(self):
		# whose axis is the frame's, 10 in across: nothing of the launcher comes nearer than its after track's foot
		low = at((100, 0, 0))[0, 1]
		mid = np.concatenate([self.body.reshape(-1, 3), self.body.mean(1)])
		self.assertGreater(np.hypot(mid[:, 1] - low, mid[:, 2]).min() / INCH, 5.15)

	def test_the_same_inputs_build_the_same_bytes(self):
		self.assertEqual(BUILT["draft"][0].read_bytes(), BUILT["again"][0].read_bytes())
		self.assertEqual(BUILT["draft"][1].read_bytes(), BUILT["again"][1].read_bytes())


if __name__ == "__main__":
	unittest.main()
