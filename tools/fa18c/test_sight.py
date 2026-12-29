# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The sight test the detailed cockpit's painted build leaves faces out by
# (sight.py), on boxes laid round an eye: each holds a card, and what closes its
# mouth decides whether the card can be seen. Runs Blender.
import json, subprocess, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

DRIVER = r"""
import json, math, sys
sys.path.insert(0, %(here)r)
from mathutils import Matrix, Vector
import sight
out = sys.argv[sys.argv.index("--") + 1]
vertices, faces, bones, names = [], [], [], []


def quad(name, corners, bone="fixed"):
	base = len(vertices)
	vertices.extend(Vector(c) for c in corners)
	faces.append((base, base + 1, base + 2, base + 3))
	bones.append(bone)
	names.append(name)


def upright(name, x, y, z, half, bone="fixed"):
	quad(name, [(x, y - half, z - half), (x, y + half, z - half), (x, y + half, z + half), (x, y - half, z + half)], bone)


def box(name, y, bone="fixed", roof=True, x=1.0, way=1):
	# a box 0.2 m a side round a card, its mouth toward the eye at x = 0
	h, near, far = 0.1, x - 0.1 * way, x + 0.1 * way
	quad(name + "_left", [(near, y - h, -h), (far, y - h, -h), (far, y - h, h), (near, y - h, h)], bone)
	quad(name + "_right", [(near, y + h, -h), (far, y + h, -h), (far, y + h, h), (near, y + h, h)], bone)
	quad(name + "_floor", [(near, y - h, -h), (far, y - h, -h), (far, y + h, -h), (near, y + h, -h)], bone)
	if roof:
		quad(name + "_roof", [(near, y - h, h), (far, y - h, h), (far, y + h, h), (near, y + h, h)], bone)
	upright(name + "_back", far, y, 0, h, bone)


def card(name, y, bone="fixed", x=1.0):
	upright(name, x, y, 0, 0.05, bone)


def lid(name, y, bone="fixed", half=0.12):
	upright(name + "_lid", 0.899, y, 0, half, bone)


box("open", 0.0); card("open", 0.0)
box("shut", 0.4); card("shut", 0.4); lid("shut", 0.4)
upright("buried", 1.0005, 0.4, 0, 0.02); upright("shut_other", 1.001, 0.4, 0, 0.05)   # between two cards, which every line across the shut box meets first
box("guarded", 0.8); card("guarded", 0.8); lid("guarded", 0.8, "guard")
box("knobbed", -0.4); card("knobbed", -0.4); lid("knobbed", -0.4, "knob", 0.18)   # round enough to cover the mouth however it is turned
box("canopied", -0.8); card("canopied", -0.8); lid("canopied", -0.8, "canopy")
box("roofless", 1.2, roof=False); card("roofless", 1.2); lid("roofless", 1.2)
# a card inside a box that moves with it, and one inside a box that moves without it
for name, y, bone in (("ridden", -1.4, "switch"), ("passed", 2.0, "stranger")):
	box(name, y, name); card(name, y, bone); lid(name, y, name)
# a card that moves a little inside a box that never does
box("caged", 2.4); card("caged", 2.4, "caged"); lid("caged", 2.4)
# a card behind the eye: its box's mouth toward the eye, a screen between them
box("behind", 0.0, x=-1.0, way=-1); card("behind", 0.0, x=-1.0)
upright("screen", -0.3, 0.0, 0.0, 0.1)
# a card under an awning, behind a screen an eye must lean to the side to see past
upright("aside", 2.0, 0.0, 1.5, 0.05)
upright("aside_screen", 1.5, 0.0, 1.125, 0.1)
quad("aside_awning", [(1.9, -0.1, 1.6), (2.1, -0.1, 1.6), (2.1, 0.1, 1.6), (1.9, 0.1, 1.6)])
# a card that hides behind a wall and under an awning, and shades the wall's back
upright("wall", 3.0, 0.0, 1.0, 0.2)
upright("shading", 3.05, 0.0, 1.0, 0.15)
quad("awning", [(3.03, -0.2, 1.2), (3.2, -0.2, 1.2), (3.2, 0.2, 1.2), (3.03, 0.2, 1.2)])

joints = {"guard": {"motion": "slide", "axis": [0, 0, 1], "keys": [[0, 0.0], [1, 0.3]], "drive": "guard", "parent": "fixed"},
	"knob": {"motion": "rotate", "axis": [1, 0, 0], "keys": [[0, 0.0], [1, math.pi]], "drive": "knob", "parent": "fixed"},
	"canopy_gone": {"motion": "slide", "axis": [0, 0, 1], "keys": [[0, 0.0], [1, 50.0]], "drive": "gone", "parent": "fixed"},
	"canopy": {"motion": "slide", "axis": [0, 0, 1], "keys": [[0, 0.0], [1, 0.001]], "drive": "canopy", "parent": "canopy_gone"},
	"ridden": {"motion": "slide", "axis": [0, -1, 0], "keys": [[0, 0.0], [1, 0.4]], "drive": "stick", "parent": "fixed"},
	"switch": {"motion": "slide", "axis": [1, 0, 0], "keys": [[0, 0.0], [1, 0.01]], "drive": "press", "parent": "ridden"},
	"passed": {"motion": "slide", "axis": [0, -1, 0], "keys": [[0, 0.0], [1, 0.4]], "drive": "other", "parent": "fixed"},
	"caged": {"motion": "slide", "axis": [1, 0, 0], "keys": [[0, 0.0], [1, 0.01]], "drive": "caged", "parent": "fixed"},
	"stranger": {"motion": "slide", "axis": [0, -1, 0], "keys": [[0, 0.0], [1, 0.4]], "drive": "stray", "parent": "fixed"}}
middles = {"knob": Vector((0.899, -0.4, 0.0))}


def pose(bone, values):
	matrix = Matrix.Identity(4)
	while bone != "fixed":
		j = joints[bone]
		(a, low), (b, high) = j["keys"]
		y = low + (high - low) * (values.get(j["drive"], 0) - a) / (b - a)
		axis = Vector(j["axis"])
		if j["motion"] == "slide":
			own = Matrix.Translation(axis * y)
		else:
			own = Matrix.Translation(middles[bone]) @ Matrix.Rotation(y, 4, axis) @ Matrix.Translation(-middles[bone])
		matrix, bone = own @ matrix, j["parent"]
	return matrix


eye, at, card_at = Vector((0, 0, 0)), Vector((0.3, 0, 0.6)), Vector((-1, 0, 0))
def mirror(turn, aside=0.0):
	normal = Matrix.Rotation(turn, 3, Vector((0, 1, 0))) @ ((eye - at).normalized() + (card_at - at).normalized()).normalized()
	right = Vector((0, 1, 0))
	return {"at": at + right * aside, "normal": normal, "right": right, "up": normal.cross(right), "size": [0.1, 0.05], "given": {}}


moving = sorted(set(bones) - {"fixed"})
travel = {b: sight.travels(joints, b) for b in moving}
loose = {b for b in moving if any(map(sight.carried, sight.chained(joints, b)))}
result = {"loose": sorted(loose), "travels": {b: travel[b] for b in ("guard", "knob", "canopy", "switch")}}
lean = Vector((0, 0.6, 0))


def judged(mirrors, beyond):
	state = sight.seen(vertices, faces, bones, travel, pose, [eye], mirrors, loose, beyond).tolist()
	return {level: sorted(n for n, k in zip(names, state) if k == getattr(sight, level.upper())) for level in ("seen", "glimpsed", "shade", "out")}


# the lines cast at every face by themselves, then those cast at random
sight.LOOKS, looks = 0, 24
for case, mirrors, beyond in (("plain", [], []), ("mirror", [mirror(0.0)], []), ("turned", [mirror(0.6)], []), ("beside", [mirror(0.0, 0.2)], []), ("leaned", [], [lean])):
	result[case] = judged(mirrors, beyond)
sight.LOOKS = looks
sight.looked = sight.moved = sight.reached = lambda *_: set()
result["strayed"], result["strayed mirror"] = judged([], [lean]), judged([mirror(0.0)], [])
open(out, "w").write(json.dumps(result))
"""


class SightTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		folder = Path(tempfile.mkdtemp(prefix="sight"))
		(folder / "driver.py").write_text(DRIVER % {"here": str(HERE)})
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(folder / "driver.py"), "--", str(folder / "out.json")],
			capture_output=True, text=True, timeout=600)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads((folder / "out.json").read_text())
		cls.seen = set(cls.out["plain"]["seen"])
		cls.kept = cls.seen | set(cls.out["plain"]["glimpsed"])

	def test_a_card_in_the_open_is_seen_and_one_shut_in_is_not(self):
		self.assertIn("open", self.seen)
		self.assertIn("shut_lid", self.kept)
		self.assertNotIn("shut", self.kept)
		self.assertNotIn("shut_back", self.kept)

	def test_what_a_control_uncovers_somewhere_in_its_travel_is_seen(self):
		self.assertIn("guarded", self.seen)

	def test_what_a_control_covers_wherever_it_stands_is_not(self):
		self.assertNotIn("knobbed", self.kept)

	def test_what_the_still_cockpit_covers_wherever_it_moves_is_not(self):
		self.assertNotIn("caged", self.kept)

	def test_what_the_canopy_covers_is_seen_since_it_may_be_let_go(self):
		self.assertEqual(self.out["loose"], ["canopy"])
		self.assertIn("canopied", self.seen)

	def test_what_shows_from_straight_above_is_kept_for_the_glasss_reflection(self):
		self.assertIn("roofless", self.out["plain"]["glimpsed"])

	def test_parts_on_one_drive_move_together(self):
		self.assertNotIn("ridden", self.kept)   # inside its box wherever the stick takes both
		self.assertIn("passed", self.seen)      # out of its box where one has moved and the other has not

	def test_a_mirror_shows_what_it_reflects_and_nothing_else(self):
		self.assertNotIn("behind", self.kept)
		self.assertIn("behind", self.out["mirror"]["glimpsed"])
		for away in ("turned", "beside"):   # its glass facing elsewhere, and in the same plane but past the lines to the card
			self.assertNotIn("behind", self.out[away]["glimpsed"] + self.out[away]["seen"], away)

	def test_what_only_a_leaning_head_shows_is_kept_apart_from_what_the_eye_sees(self):
		self.assertNotIn("aside", self.kept)
		self.assertIn("aside", self.out["leaned"]["glimpsed"])
		self.assertEqual(self.out["leaned"]["seen"], self.out["plain"]["seen"])

	def test_lines_cast_at_random_find_what_the_rest_would_miss(self):
		strayed = self.out["strayed"]
		self.assertLessEqual({"open", "guarded", "passed"}, set(strayed["seen"]))
		self.assertLessEqual({"aside", "roofless_floor"}, set(strayed["glimpsed"]))   # leaning, and from above
		self.assertIn("behind", self.out["strayed mirror"]["glimpsed"])
		self.assertFalse({"shut", "knobbed", "ridden", "caged", "buried"} & set(strayed["seen"] + strayed["glimpsed"]))

	def test_what_alone_shades_a_kept_face_comes_back_and_what_shades_nothing_does_not(self):
		shade, out = self.out["plain"]["shade"], self.out["plain"]["out"]
		self.assertIn("wall", self.seen)
		self.assertIn("shading", shade)
		self.assertIn("buried", out)

	def test_travels_take_each_drive_over_its_whole_range_and_hold_the_canopy(self):
		travels = self.out["travels"]
		self.assertEqual([v["guard"] for v in travels["guard"]][:1] + [v["guard"] for v in travels["guard"]][-1:], [0, 1])
		self.assertGreaterEqual(len(travels["knob"]), 10)   # half a turn in steps of 20 degrees
		self.assertEqual({v["gone"] for v in travels["canopy"]}, {0})
		self.assertEqual({(v["stick"], v["press"]) for v in travels["switch"] if v["stick"] in (0, 1) and v["press"] in (0, 1)}, {(0, 0), (0, 1), (1, 0), (1, 1)})


if __name__ == "__main__":
	unittest.main()
