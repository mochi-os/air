# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The facts' own rules (every guess in the ledger, no key twice, every source in a manifest, every cited size measured or
# exempt), and the launcher's paint.
#
# usage: python3 -I test_check.py
import json, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import check  # noqa: E402
from test_verify import guess_counts  # noqa: E402

paint = check.module("harm_paint", HERE / "paint.py")


def guessed(node, path=""):
	# the texts under a "guessed" key, which are guesses whatever their words
	if not isinstance(node, dict):
		return {}
	out = {f"{path}.guessed": 1} if "guessed" in node else {}
	for k, v in node.items():
		out.update(guessed(v, f"{path}.{k}" if path else k))
	return out


class Facts(unittest.TestCase):
	def test_every_guess_is_in_the_ledger(self):
		self.assertEqual({**guessed(check.FACTS), **guess_counts(check.FACTS)}, {k: n for k, (n, _) in check.GUESSES.items()})

	def test_no_key_repeats(self):
		def once(pairs):
			keys = [k for k, _ in pairs]
			self.assertEqual(len(keys), len(set(keys)), [k for k in keys if keys.count(k) > 1])
			return dict(pairs)
		for name in ("launcher.json", "references.json"):
			json.loads((HERE / name).read_text(), object_pairs_hook=once)

	def test_every_source_named_is_in_the_manifest(self):
		held = {r["id"] for r in json.loads((HERE / "references.json").read_text())["references"]}
		read = lambda text: {word.strip(":,;.()") for word in text.split() if word.startswith("dvids")}

		def named(node):
			if isinstance(node, dict):
				own = ({node["source"]} if "source" in node else set()) | read(node.get("measured", "")) | read(node.get("also", ""))
				return own.union(*(named(v) for v in node.values()))
			return set()
		shared = {"milstd8591"}      # the lugs' drawing, in ../racks/references.json
		self.assertGreater(len(named(check.FACTS)), 5)
		self.assertEqual(named(check.FACTS) - held - shared, set())

	def test_a_new_cited_size_goes_unaccounted(self):
		rows = [{"fact": f"lau118.{k}"} for k in ("spacing", "lug.height", "lug.crossbar")]
		self.assertEqual(check.unaccounted("lau118", rows), [])
		self.assertEqual(check.unaccounted("lau118", rows[1:]), ["lau118.spacing"])


class Paint(unittest.TestCase):
	# a sheet of texels laid flat on one side of the launcher
	LAYOUT = {k: check.value(v) for k, v in check.FACTS["layout"]["lau118"].items()}

	def sheet(self, side, stations, ups, finish="paint"):
		s, z = np.meshgrid(np.linspace(*stations, 360), np.linspace(*ups, 120))
		centre = (self.LAYOUT["gravity"][0], 0.0, self.LAYOUT["gravity"][1])
		where = np.stack([(centre[0] - s) * 0.0254, np.full(s.shape, -side * 1.7 * 0.0254), (z - centre[2]) * 0.0254], -1)
		normal = np.zeros(where.shape)
		normal[..., 1] = -side
		number = paint.finishes(self.LAYOUT).index(finish) + 1
		return s, z, paint.colour(self.LAYOUT, centre, np.full(s.shape, number), np.ones(s.shape), where, normal, 0.02)[0].mean(-1)

	def test_the_loading_words_read_the_right_way_round(self):
		# on the port side, read aft: its first letter, the T of TO LOAD, stands at the forward end of the top line, a bar
		# over a stem, and the last line is the shorter
		s, z, tone = self.sheet(-1, (100.1, 103.95), (8.12, 9.85))
		dark = tone < 0.6 * np.median(tone)
		self.assertGreater(dark.mean(), 0.08)
		columns = s[0][dark[z[:, 0] < 8.5].any(0)]
		lines = [s[0][dark[(z[:, 0] > a) & (z[:, 0] < b)].any(0)] for a, b in ((9.45, 9.8), (8.6, 8.93))]
		self.assertLess(abs((columns.min() + columns.max()) / 2 - 102.0), 0.35)
		self.assertLess(np.ptp(lines[0]), np.ptp(lines[1]))

	def test_the_number_is_on_the_port_side_alone(self):
		port, starboard = ((lambda tone: (tone < 0.6 * np.median(tone)).mean())(self.sheet(side, (73.4, 76.3), (8.95, 10.05))[2]) for side in (-1, 1))
		self.assertGreater(port, 0.08)
		self.assertLess(starboard, 0.02)

	def test_the_bolts_the_holes_and_the_seams_are_dark(self):
		clear = np.median(self.sheet(1, (107.0, 119.0), (8.0, 10.0))[2])
		for name, side, station, up, share in (("a hole", 1, 124.9, 8.32, 0.35), ("the handle's slot", 1, 100.2, 6.6, 0.35), ("the after joint", 1, 126.02, 9.0, 0.5), ("the lanyard's slot", -1, 84.8, 8.35, 0.35)):
			tone = self.sheet(side, (station - 0.02, station + 0.02), (up - 0.02, up + 0.02))[2]
			self.assertLess(tone.mean(), share * clear, name)

	def test_the_fairings_are_lighter_than_the_box(self):
		# the forward one well, the after one a little, over the broad mottle of each
		tone = lambda *where: np.median(self.sheet(1, *where)[2])
		box = tone((107.0, 119.0), (8.0, 10.0))
		self.assertGreater(tone((73.0, 76.0), (8.0, 11.0)), 1.1 * box)
		self.assertGreater(tone((126.3, 127.5), (8.0, 11.0)), 1.02 * tone((124.0, 125.7), (9.5, 11.0)))


if __name__ == "__main__":
	unittest.main()
