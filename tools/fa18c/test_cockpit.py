# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The detailed cockpit's build (cockpit.py): its controls bones of one
# armature, each resting unrotated on its hinge, drawn as one skinned mesh a
# material; each joint's grip and ring size, and its legends, in the points
# file; and the comparison build's controls nodes of their own. Runs Blender.

import collections, itertools, json, math, re, struct, subprocess, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def gltf(glb):
	# a GLB's JSON and its binary chunk
	data = Path(glb).read_bytes()
	length = struct.unpack("<I", data[12:16])[0]
	return json.loads(data[20:20 + length]), data[28 + length:]


def accessor(document, binary, index):
	# an accessor's values as rows of its components, normalised integers read as 0..1
	a = document["accessors"][index]
	view = document["bufferViews"][a["bufferView"]]
	width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
	kind, scale = {5126: ("f", 1), 5121: ("B", 255), 5123: ("H", 65535)}[a["componentType"]]
	size = struct.calcsize(kind)
	stride = view.get("byteStride", size * width)
	start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
	return [[v / scale for v in struct.unpack_from("<" + kind * width, binary, start + i * stride)] for i in range(a["count"])]


def build(*options):
	folder = tempfile.mkdtemp(prefix="cockpit")
	out, points = Path(folder) / "c.glb", Path(folder) / "c.json"
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE / "cockpit.py"), "--", str(out), str(points), "--draft", *options],
		capture_output=True, text=True, timeout=600)
	if run.returncode:
		raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
	document, binary = gltf(out)
	return document, binary, json.loads(points.read_text())


def stick_frame():
	# the trial stick's grip frame (its foot on the neck, its up along the neck's line to the crown, its ahead
	# level): a point in it (up, ahead, starboard inches) in the engine's frame, and a section's normal and
	# front for a lean (degrees forward of square to its up)
	g = [1 / math.sqrt(37), 6 / math.sqrt(37), 0]
	ahead = [6 / math.sqrt(37), -1 / math.sqrt(37), 0]
	foot = seat(258, 112, 20)
	def point(u, a, s):
		return [f + (gu * u + ga * a) * INCH + (s * INCH if k == 2 else 0) for k, (f, gu, ga) in enumerate(zip(foot, g, ahead))]
	def normal(lean):
		l = math.radians(lean)
		return [gu * math.cos(l) + ga * math.sin(l) for gu, ga in zip(g, ahead)]
	def front(lean):
		l = math.radians(lean)
		return [ga * math.cos(l) - gu * math.sin(l) for gu, ga in zip(g, ahead)]
	return point, (normal, front)


class BonesTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.document, cls.binary, cls.points = build("--prototype")

	def test_every_joint_is_a_bone_resting_unrotated_on_its_hinge(self):
		nodes = {n["name"]: n for n in self.document["nodes"]}
		skin = self.document["skins"][0]
		bones = {self.document["nodes"][i]["name"] for i in skin["joints"]}
		self.assertEqual(bones, {"fixed", *self.points["joints"]})
		for name in bones:
			self.assertNotIn("rotation", nodes[name], name)
			self.assertNotIn("scale", nodes[name], name)

	def test_the_cockpit_draws_as_one_skinned_mesh_a_material(self):
		meshes = [n for n in self.document["nodes"] if "mesh" in n]
		self.assertEqual(sorted(n["name"] for n in meshes), ["lenses", "panels"])
		self.assertTrue(all("skin" in n for n in meshes))
		self.assertEqual(sum(len(m["primitives"]) for m in self.document["meshes"]), 2)
		self.assertEqual(len(self.document["skins"]), 1)

	def test_each_vertex_follows_one_bone_wholly(self):
		# every primitive's weights: one of a vertex's four 1, the rest 0
		for mesh in self.document["meshes"]:
			for primitive in mesh["primitives"]:
				weights = accessor(self.document, self.binary, primitive["attributes"]["WEIGHTS_0"])
				self.assertTrue(len(weights))
				for row in weights:
					self.assertAlmostEqual(max(row), 1.0, 3, mesh["name"])
					self.assertAlmostEqual(sum(row), 1.0, 3, mesh["name"])

	def test_every_control_has_a_grip_and_a_ring_size_holding_it(self):
		grips, sizes = self.points["cockpit"]["grips"], self.points["cockpit"]["sizes"]
		self.assertEqual(set(grips), {n for n, j in self.points["joints"].items() if not j.get("flown")})
		self.assertEqual(set(sizes), {"small", "medium", "large"})
		for name, grip in grips.items():
			size = sizes[grip["size"]]
			self.assertLessEqual(grip["radius"], size["radius"] + 1e-9, name)
			if size["bound"] is not None:
				self.assertLessEqual(grip["radius"], size["bound"], name)
		bounds = sorted(s["bound"] for s in sizes.values() if s["bound"] is not None)
		radii = sorted(s["radius"] for s in sizes.values())
		self.assertEqual(len(bounds), 2)
		self.assertTrue(radii[0] < bounds[0] < radii[1] < bounds[1] < radii[2], (radii, bounds))

	def test_every_joint_says_how_a_hand_works_it(self):
		for name, joint in self.points["joints"].items():
			kinds = [k for k in ("positions", "smooth", "momentary", "flown") if joint.get(k)]
			self.assertEqual(len(kinds), 1, name)
			self.assertAlmostEqual(math.hypot(*joint["axis"]), 1.0, 6, name)

	def test_legends_ride_named_joints(self):
		legends = self.points["cockpit"]["legends"]
		self.assertTrue(legends)
		for legend in legends:
			self.assertIn(legend["joint"], {"fixed", *self.points["joints"]})
			self.assertGreater(legend["height"], 0)


INCH = 0.0254

# A panel face 6 in wide, its top 4 in further forward and 8 in higher than its
# bottom, so it leans back and looks up and aft at the pilot, as the
# instrument panel does: across is starboard, down runs (4, -8) in in station
# and waterline, and the face's normal, out toward the pilot, is aft and up
LAYOUT = {"modules": {"trial": {"corners": [[208, 140, -3], [208, 140, 3], [212, 132, 3], [212, 132, -3]], "depth": 0.3, "parts": [
	{"kind": "key", "name": "trial_key", "at": [1, 1], "size": [0.5, 0.4], "proud": 0.15, "travel": 0.06, "legends": [["1", [0, 0], 0.15]]},
	{"kind": "button", "name": "trial_button", "at": [5, 1], "radius": 0.2},
	{"kind": "knob", "name": "trial_knob", "at": [1, 4], "radius": 0.3, "turn": 135, "positions": 4},
	{"kind": "knob", "name": "trial_dimmer", "at": [5, 4], "radius": 0.25},
	{"kind": "knob", "name": "fluted_knob", "at": [1, 2.5], "radius": 0.25, "flutes": [40, 0.025], "pointer": "slot", "ring": [0.35, 0.12]},
	{"kind": "toggle", "name": "trial_toggle", "at": [3, 6], "positions": 2, "throw": 20, "ring": [0.3, 0.12]},
	{"kind": "lens", "at": [3, 2], "size": [1, 0.5]},
	{"kind": "block", "at": [3, 8], "size": [2, 0.5], "proud": 0.1},
	{"kind": "screen", "display": "trial", "corners": [[2, 3], [4, 3], [4, 5], [2, 5]]},
	{"kind": "dial", "dial": "trial_dial", "at": [5, 6.5], "flange": 1.2, "radius": 0.5, "proud": 0.3},
	# a knob at the dial's case's corner, wholly on its flange
	{"kind": "knob", "name": "case_knob", "at": [5.4, 6.9], "radius": 0.15, "proud": 0.2},
	# a switch the photos show but no legend names: drawn, fixed
	{"kind": "toggle", "at": [1, 7.5], "positions": 2}],
	"legends": [["TRIAL", [3, 0.5], 0.12]]},
	# a console's face well clear of the rest, looking up and leaning 9.5 deg
	# inboard as the left console does: its top forward, its across starboard
	# and down 1 in over 6, so its rows run neither level nor fore and aft
	"console_trial": {"corners": [[250, 121, -20], [250, 120, -14], [256, 120, -14], [256, 121, -20]], "legends": [["AFT", [3.0414, 3], 0.1]],
		# two panels with a 0.1 in seam between them, the aft one held by two red fasteners
		"panels": [{"box": [0, 0, 6.0828, 2.9]}, {"box": [0, 3.0, 6.0828, 6], "fasteners": [[0.3, 3.3], [5.78, 5.7]], "head": {"radius": 0.1, "finish": "red"}}]},
	# a unit placed as a module of its own, 10 in above the trial face: its
	# parts take the module's name, and its glass sits behind a window in its
	# bezel
	"pair_left": {"unit": "pair", "corners": [[208, 150, -3], [208, 150, 3], [212, 142, 3], [212, 142, -3]]},
	# the unit again, standing in holed_backing's plane well clear of the rest
	"hatch": {"unit": "pair", "corners": [[300.5, 189, -3], [300.5, 189, 3], [303.5, 183, 3], [303.5, 183, -3]]},
	# a level console of three panels well clear of the rest, its studs at the corners (layout studs): the first
	# panel takes all four; the second none at its top left, where a fastener the photos placed stands, and none at
	# its foot right, where a block stands; the third, too short for two rows, one each side across its middle, less
	# its right one, where a legend stands
	"stud_trial": {"corners": [[250, 101, -40], [250, 101, -34], [257, 101, -34], [257, 101, -40]], "parts": [{"kind": "block", "at": [5.5, 5.4], "size": [0.4, 0.4], "proud": 0.1}],
		"legends": [["TEST", [5.6, 6.5], 0.15]],
		"panels": [{"box": [0, 0, 6, 3]}, {"box": [0, 3.1, 6, 6], "fasteners": [[0.25, 3.6]], "head": {"radius": 0.12}}, {"box": [0, 6.1, 6, 6.9]}]},
	# an upright unit facing aft with a bezel, standing in its backing well clear of the rest: its top corners cut,
	# its window's corners rounded, a gap round it in the backing, and a screw on its face
	"bezel_trial": {"unit": "bezelled", "corners": [[261, 90, -48], [261, 90, -42], [261, 83.5, -42], [261, 83.5, -48]]},
	# two upright plates 4 in forward of the glareshield's lips, the faces its
	# underside closes on
	"wall_left": {"corners": [[232, 184, -12], [232, 184, -3], [232, 176, -3], [232, 176, -12]]},
	"wall_right": {"corners": [[232, 184, 3], [232, 184, 12], [232, 176, 12], [232, 176, 3]]},
	# a guarded panel 80 in below the trial face and clear of the rest, its
	# plate's top right corner chamfered off: a toggle in a bezel, a striped
	# placard, a guard hinged along its top edge (striped) and one along its
	# bottom edge
	"guard_trial": {"corners": [[208, 60, -3], [208, 60, 3], [212, 52, 3], [212, 52, -3]], "depth": 0.3,
		"outline": [[0, 0], [5, 0], [6, 1], [6, 8.9443], [0, 8.9443]],
		"parts": [{"kind": "toggle", "name": "bezel_toggle", "at": [1, 1], "positions": 3, "bezel": 0.3},
			{"kind": "block", "at": [1.5, 5], "size": [2, 2], "proud": 0.02, "finish": "red", "stripes": {"width": 0.2, "spacing": 0.6, "angle": 45}},
			{"kind": "guard", "name": "lid_top", "at": [4, 2], "size": [1, 2], "proud": 0.5, "open": 90, "stripes": {"width": 0.2, "spacing": 0.6, "angle": -40}, "holds": ["bezel_toggle", 1]},
			{"kind": "guard", "name": "lid_bottom", "at": [4, 7], "size": [1, 2], "proud": 0.5, "open": 90, "hinge": "bottom"},
			# a toggle thrown across, a gear handle's lever standing straight out
			# with a wheel on its end, a T-handle and a D-ring pulled out, an air
			# outlet, a red warning light and a push light lit amber
			{"kind": "toggle", "name": "side_toggle", "at": [1, 3], "positions": 2, "horizontal": True},
			{"kind": "lever", "name": "wheel_lever", "at": [5.5, 4.5], "length": 2, "rest": 90, "throw": 30, "grip": {"shape": "wheel", "size": 1, "thickness": 0.4}},
			{"kind": "pull", "name": "tee_pull", "at": [2.5, 1], "stem": 0.8, "travel": 1.5, "grip": {"shape": "t", "size": 1.2, "thickness": 0.3}},
			{"kind": "pull", "name": "ring_pull", "at": [5.5, 8], "stem": 0.4, "grip": {"shape": "ring", "size": 1.0, "thickness": 0.2}, "finish": "yellow"},
			{"kind": "vent", "at": [5.5, 6.5], "radius": 0.5, "proud": 0.15},
			{"kind": "lamp", "name": "warning_trial", "at": [1, 7.5], "size": [0.6, 0.4], "colour": "red", "legends": [["FIRE", [0, 0], 0.1]], "lit": ["side_toggle", 1]},
			# a knob whose detents point where its legends lie: its first up and to the left
			{"kind": "knob", "name": "detent_knob", "at": [2.5, 3], "radius": 0.25, "detents": [-60, 20, 100]},
			{"kind": "key", "name": "light_trial", "at": [2.5, 7.5], "size": [0.5, 0.5], "proud": 0.2, "lamp": "amber"}]},
	# a panel of compound controls 120 in below the trial face, clear of the
	# rest: knobs pulled, pushed, with a centre button, an inner knob, a crank
	# handle and a paddle; a framed guard; a pull that twists; a lever that
	# twists, pulls and carries a button; a lever springing back; louvers with
	# upright and level slats; a slider in its slot; a stowed block shown and
	# hidden; a strip swinging as a lever
	# and a well 0.6 in deep sunk into its plate, a knob with a rim and a
	# button standing on the well's floor (last, so the module's legend is
	# printed after a sunk part), and an oblong recess 0.1 in deep with a
	# screw head on its floor at either end
	"compound_trial": {"corners": [[208, 20, -3], [208, 20, 3], [212, 12, 3], [212, 12, -3]], "depth": 0.3,
		"wells": [{"at": [5, 2.3], "radius": 0.5, "depth": 0.6}, {"at": [1.3, 5.0], "size": [1.2, 0.4], "depth": 0.1, "screws": [[0.85, 5.0], [1.75, 5.0]], "head": {"radius": 0.07, "proud": 0.03}}], "legends": [["WELL", [3, 8.0], 0.1]], "parts": [
		{"kind": "knob", "name": "pull_knob", "at": [1, 1], "radius": 0.3, "proud": 0.4, "slide": {"name": "pull_knob_out", "travel": 0.25}},
		{"kind": "knob", "name": "push_knob", "at": [3, 1], "radius": 0.3, "proud": 0.4, "positions": 3, "turn": 90, "slide": {"name": "push_knob_in", "travel": -0.1, "momentary": True},
			"centre": {"name": "push_knob_button", "radius": 0.1, "travel": 0.05}, "inner": {"name": "push_knob_inner", "radius": 0.15, "proud": 0.2}},
		{"kind": "knob", "name": "crank_knob", "at": [5, 1], "radius": 0.3, "proud": 0.4, "crank": {"name": "crank_knob_handle", "length": 1.0, "radius": 0.12, "grip": 0.5},
			"paddle": {"length": 1.5, "width": 0.4, "out": 0.5, "angle": 0}},
		{"kind": "guard", "name": "frame_guard", "at": [1, 3], "size": [1, 1], "proud": 0.3, "bars": 0.1, "finish": "red"},
		{"kind": "pull", "name": "twist_pull", "at": [3, 3.5], "stem": 0.6, "travel": 1, "grip": {"shape": "t", "size": 1, "thickness": 0.3}, "twist": {"name": "twist_pull_turn", "turns": [0, 90, 135]}},
		{"kind": "lever", "name": "gear_trial", "at": [5, 4], "length": 1.5, "rest": 90, "throw": 40, "grip": {"shape": "wheel", "size": 1, "thickness": 0.4},
			"twist": {"name": "gear_trial_twist", "turns": [0, 90]}, "pull": {"name": "gear_trial_pull", "travel": 1.5}, "button": {"name": "gear_trial_button", "radius": 0.12}},
		{"kind": "lever", "name": "spring_lever", "at": [1, 7], "length": 1, "rest": 70, "throw": 25, "momentary": True},
		{"kind": "louver", "name": "upright_louver", "at": [3, 6], "size": [0.6, 2], "slats": 3, "proud": 0.3, "turn": 30},
		{"kind": "louver", "name": "level_louver", "at": [5, 6.5], "size": [1.5, 0.6], "slats": 2, "proud": 0.2, "turn": 60, "axis": "across"},
		{"kind": "slider", "name": "slot_slider", "from": [1, 8.5], "to": [3, 8.5], "size": [0.4, 0.3], "proud": 0.4},
		{"kind": "block", "at": [5, 8.5], "size": [1, 0.4], "proud": 0.2, "show": {"name": "stowed_block", "shown": True}},
		{"kind": "strip", "from": [0.5, 5], "to": [1.5, 4.5], "width": 0.2, "proud": 0.2, "swing": {"name": "swing_strip", "throw": 30, "knob": {"size": [0.2, 0.3], "proud": 0.4}}},
		{"kind": "lever", "name": "striped_lever", "at": [3, 7.6], "length": 1.0, "rest": 90, "throw": 30, "finish": "red", "bands": 0.25},
		{"kind": "knob", "name": "well_knob", "at": [5, 2.3], "radius": 0.4, "proud": 0.2, "sunk": 0.6, "rim": {"inner": 0.25, "height": 0.2}},
		{"kind": "button", "name": "well_button", "at": [5, 2.3], "radius": 0.2, "proud": 0.3, "sunk": 0.6}]},
	# a lever with a drum about its pivot and no panel under it, but a plate
	# leaning 30 deg beside the drum, held by a bolt: its face level at WL 60,
	# its across starboard and its down aft from FS 240, BL -62
	"mount_trial": {"corners": [[240, 60, -62], [240, 60, -58], [244, 60, -58], [244, 60, -62]],
		"mount": {"at": [2, 2], "lean": 30, "thickness": 0.2, "outline": [[-1, -0.5], [-1, 1], [-2, 1], [-2, -0.5]], "bolt": {"at": [-1.5, 0.5], "radius": 0.2, "proud": 0.15, "finish": "grey"}},
		"parts": [{"kind": "lever", "name": "drum_lever", "at": [2, 2], "length": 3, "rest": 60, "throw": 45, "finish": "red", "hub": {"radius": 0.5, "width": 0.8}}]},
	# the trial throttle's quadrant: a level face at WL 99.5 under its grip,
	# its top forward at FS 266, its across starboard from BL 26; its
	# legends 2 in apart along the slot under the stem, IDLE aft
	"trial_quadrant": {"corners": [[266, 99.5, 26], [266, 99.5, 34], [276, 99.5, 34], [276, 99.5, 26]],
		# and, clear of the grip, a strip from FS 267 to 271 at BL 26.5 with a
		# red screw at its middle, a slot's brushes at BL 33 and a legend
		# printed above the face, turned to read aft
		"parts": [{"kind": "strip", "from": [0.5, 1], "to": [0.5, 5], "width": 0.4, "proud": 0.1, "screws": [[0.5, 3]], "head": {"radius": 0.08, "finish": "red"}},
			{"kind": "brush", "from": [7, 1], "to": [7, 5], "width": 0.8}],
		"legends": [["IDLE", [4, 6], 0.1], ["MIL", [4, 4], 0.1], ["MAX", [4, 2], 0.1], ["SLOT", [7, 6], 0.1, 0.1, -90]]}},
	"units": {"bezelled": {"window": [0.7, 1.0, 5.3, 5.6], "depth": 0.3, "recess": 0.15, "parts": [],
		"bezel": {"chamfer": 1.8, "corner": 0.48, "gap": 0.1, "screws": [[3, 0.4]], "head": {"radius": 0.07, "proud": 0.02}}},
		"pair": {"window": [1, 1, 5, 4], "depth": 0.3, "recess": 0.2, "parts": [
		{"kind": "key", "name": "switch", "at": [3, 6], "size": [0.4, 0.4], "finish": "cap"},
		{"kind": "screen", "corners": [[1, 1], [5, 1], [5, 4], [1, 4]]}]}},
	"finishes": {"colours": {"black": [40, 41, 42], "grey": [130, 135, 140], "cap": [200, 201, 202], "red": [200, 30, 30], "knob": [90, 200, 90]}},
	# where controls rest when the cockpit opens, and the positions they spring back from
	"rests": {"joints": {"bezel_toggle": {"rest": 1, "springs": [0, 2]}, "trial_dimmer": {"rest": 0.5}, "detent_knob": {"rest": 2}}},
	# a stick well clear of the rest: its grip standing on the neck leaning
	# forward along the neck's line to the crown (atan 1/6): cast as a column
	# 0.8 in in radius and a round head 1.2 in in radius leaning 50 deg back,
	# its face's middle 5 in up and 1 in ahead; a collar under it with a
	# lettered plate; it pivots 10 in under its foot
	"stick": {"neck": [258, 112, 20], "top": [257, 118, 20],
		"grip": {"foot": [258, 112, 20], "lean": [9.462322, 0], "face": -50,
			"casting": {"solids": [{"solid": "rod", "from": [0, 0, 0], "to": [4.4, 0, 0], "radius": 0.8, "round": 0.05}, {"solid": "rod", "blend": 0.1, "from": [4.4858, 1.6128, 0], "to": [5, 1, 0], "radius": 1.2, "round": 0.03}],
				"low": [-0.3, -1.5, -1.6], "high": [6.4, 2.9, 1.6], "cell": 0.06, "faces": 3000}},
		"pivot": {"height": -10, "travel": [3, 2]},
		"fittings": [{"place": [0, 0, 0], "facing": "up", "toward": "ahead", "shapes": [{"turned": [[0.9, -1.5], [0.9, -0.5]], "finish": "metal"},
			{"outline": [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]], "from": -3.0, "to": -2.0, "still": True, "finish": "grey"}]}],
		# a trigger on the column's front half way up it, rocked through three positions, a hat and the red
		# release on the face (from points 0.3 in under its top section: 0.3 ahead and 0.5 to starboard, 0.2 aft and 0.6 to port)
		"switches": [{"name": "trial_trigger", "facing": "ahead", "at": [2, 0, 0.5], "size": [0.4, 0.8], "proud": 0.2, "motion": "rock", "positions": 3, "throw": 6},
			{"name": "trial_hat", "facing": "face", "at": [5.037, 1.4226, 0.5], "radius": 0.15, "proud": 0.1},
			{"name": "trial_release", "facing": "face", "at": [4.654, 1.1013, -0.6], "radius": 0.2, "proud": 0.1, "finish": "red", "motion": "press"},
			# a four-way hat on its left side and a paddle squeezed into its front low down
			{"facing": "port", "at": [3, 0, 0], "radius": 0.15, "proud": 0.1, "motion": "hat", "axes": [["trial_hat_along", "up"], ["trial_hat_across", "-right"]], "throw": 12},
			{"name": "trial_paddle", "facing": "ahead", "at": [1, 0, 0], "size": [0.5, 0.8], "proud": 0.15, "motion": "squeeze", "positions": 2, "throw": 10}]},
	# a seat well clear of the rest, its pads' front edge at FS 400, WL 60,
	# their backs at FS 411, WL 58; and pedals ahead of it
	"seat": {"cushion": {"front": [400, 60], "back": [411, 58], "half": 9.5, "notch": [2.6, 4], "thickness": 3, "round": 1},
		"bucket": {"front": 401, "back": 413, "bottom": 50, "half": 10},
		"plates": {"front": 402, "back": 415, "bottom": 51, "top": [64, 67], "half": 10.05, "thickness": 0.25},
		"back": {"foot": [411, 58.5], "head": [416, 80], "half": 7.5, "thickness": 3, "frame": 1.5},
		"headbox": {"front": [413, 416], "back": 425, "bottom": 78, "top": 97, "half": 6.5, "headrest": {"thickness": 1.2, "bottom": 80, "top": 93, "half": 5, "round": 0.8}, "breakers": {"rise": 0.5, "length": 3.0, "thickness": 0.25, "inset": 0.03}},
		"handle": {"top": [403, 68, 0], "width": 3.4, "height": 7.5, "tube": 0.3, "lead": 2.0, "corner": 0.6, "travel": 1, "ferrule": {"at": 4.2, "length": 0.9, "radius": 0.36}},
		"oxygen": {"at": [402, 61, -9.6], "radius": 0.9, "tube": 0.15, "travel": 1, "reset": {"radius": 0.15, "travel": 0.1}},
		"safe": {"pivot": [404, 63, 10.3], "tip": [406.5, 63.7, 10.3], "throw": 60, "tube": 0.15, "knob": 0.5,
			"button": {"name": "seat_safety_lock", "share": 0.75, "size": [0.5, 0.2], "motion": "squeeze", "throw": 15}},
		"override": {"pivot": [413, 66.8, 10.2], "tip": [405.5, 66.2, 10.2], "throw": 40, "knob": 0.7, "blade": {"width": 0.5, "thickness": 0.4, "text": "TRIAL", "height": 0.2, "stripes": {"width": 0.12, "spacing": 0.4}},
			"button": {"name": "seat_override_button", "share": 0.9, "radius": 0.2, "proud": 0.12, "travel": 0.08}},
		# the bucket rising 6 in, the backpad moving 1.6 in with its handle, the harness handle lifted then moved, the bucket switch,
		# the snubber tabs; the SAFE/ARMED handle's lever and the oxygen handle's reset
		"travel": 6, "backrest": {"travel": 1.6, "handle": {"pivot": [410, 60, 10.3], "tip": [408, 60.5, 10.3], "throw": 50, "tube": 0.15, "knob": 0.5}},
		"harness": {"pivot": [410, 61, -10.3], "tip": [407, 61.5, -10.3], "throw": 40, "tube": 0.15, "knob": 0.6, "pull": 0.3},
		"switch": {"at": [405, 59, -10.4]}, "snubber": {"at": [401, 55, 6.5], "size": [0.8, 0.5], "travel": 0.3},
		# what holds the headbox up: the beams 5 in behind the back pad's face and the catapult's axis 6 in, from WL 50 into the
		# headbox's bottom; the mechanisms' block from 5 in behind the face back to FS 424, from WL 70 up into the headbox
		"beams": {"half": 4, "width": 1.5, "behind": 5, "depth": 2, "bottom": 50, "sink": 0.1},
		"catapult": {"radius": 1, "behind": 6, "bottom": 50, "sink": 0.5},
		"mechanism": {"half": 5, "behind": 5, "back": 424, "bottom": 70, "sink": 0.1}},
	# a box on the deck behind the seat
	"equipment": {"boxes": [[430, 436, -3, 2, 60, 2.5, "grey"]]},
	# the canopy's mirrors and chart light, on joints copying the canopy's motion in facts.json
	"canopy": {"gone": 50, "finish": "red", "mirrors": {"centres": [[237.2, 156.6, 0], [237.6, 152.4, -9]], "sizes": [[5.6, 1.4], [1.0, 6.0]], "corners": [0.3, 0.5], "rolls": [0, 18], "mounts": [[236.0, 158.0, 0], [236.4, 152.0, -11.0]],
		"links": [[[-2.0, [236.0, 157.7, -2.1]], [2.0, [236.0, 157.7, 2.1]]], [[-2.4, [236.7, 149.7, -11.7]], [0.0, [236.4, 152.0, -11.0]], [2.4, [236.1, 154.3, -10.1]]]], "blocks": [[0.8, 0.4], None],
		"frame": 0.25, "depth": 0.5, "stalk": 0.15, "set": {"above": 13, "out": 20, "middle": 5.9}},
		# the hand-holds' lugs 5 in apart up the leg, their loop standing aft of them
		"handholds": {"lugs": [[237.0, 157.0, -4.0], [237.0, 153.0, -7.0]], "out": [1, 0, 0], "loop": [[0.4, 0], [0.7, 1.5], [3.6, 1.5], [4.6, 0]], "bends": [0.6, 0.9], "radius": 0.15,
			"lug": {"radius": 0.3, "hole": 0.12, "thickness": 0.14}, "boss": {"radius": 0.16, "length": 0.5}, "bolt": {"radius": 0.17, "height": 0.1}, "bolted": [-1]},
		"chart": {"at": [237.8, 154, 10.5], "mount": [237.8, 155.6, 12.0], "radius": 0.45, "length": 1.8, "turn": 120, "tilt": 40},
		"lights": {"at": [237.6, 151.2, 9.8], "mount": [237.6, 151.6, 11.5], "size": [0.7, 1.0], "cells": [["trial_lock", "LOCK", "green"], [None, "", None]]},
		# the bow's frame along the arch below, its band's edge 3 in aft of the bow, the skin 0.2 in outside the bow there;
		# its cable from the right foot over the crown to BL -3, a lead to a point either side of the crown
		"frame": {"edge": [[353, 200, -10], [353, 205, -9], [353, 208.5, -6], [353, 210, 0], [353, 208.5, 6], [353, 205, 9], [353, 200, 10]], "foot": 200.5, "skin": 0.2,
			"wall": {"gap": 0.04, "depth": 1.55, "thickness": 0.15}, "seal": {"depth": 1.25, "thickness": 0.08, "sunk": 0.1, "finish": "cap"}, "lip": {"depth": 0.5, "thickness": 0.12},
			"gussets": {"height": 5.0, "depth": 3.0, "bar": 0.3, "holes": 3},
			"cable": {"from": 1, "to": -3.0, "along": 0.3, "stand": 0.6, "radius": 0.25, "finish": "red", "leads": [[351.8, 209.9, 2.0], [351.8, 209.9, -3.0]],
				"clamps": {"pitch": 5.0, "width": 0.3, "thickness": 0.05, "finish": "grey"}}},
		# the side frames aft of the arch, FS 360-372: the outer wall's foot rising 0.5 in and out 0.5 in along them, its
		# top leaning in, the web 2.625 in high at the first hole and 3 in at FS 364
		"sides": {"from": 360.0, "to": 372.0, "outer": [[[360.0, 200.5, 10.5], [360.0, 203.0, 10.3]], [[372.0, 201.0, 11.0], [372.0, 205.0, 10.5]]],
			"depth": 1.0, "thickness": 0.1,
			"holes": {"first": 361.0, "pitch": 1.4, "count": 8, "size": [0.8, 0.6], "below": 0.65, "lower": {"from": 364.0, "to": 367.0, "below": 1.75}},
			"doubler": {"foot": 0.1, "height": 1.0, "clear": 0.15, "proud": 0.04, "rivets": {"rows": 2, "pitch": 0.7, "diameter": 0.12, "height": 0.04}},
			"seal": {"across": 0.4, "height": 0.15, "in": 0.5, "finish": "cap"},
			"camera": {"at": 362.0, "in": 0.6, "size": [2.0, 1.0, 1.0], "lens": 0.25, "glass": "grey"},
			"box": {"from": 366.0, "to": 368.0, "foot": 0.02, "height": 3.5, "depth": 0.8, "lamp": 0.15, "lamps": {"right": [[0.5, 3.0, "knob"]]}},
			"rocket": {"from": 368.5, "to": 371.5, "radius": 0.5, "up": 1.0, "stand": 0.1, "finish": "red", "band": {"from": 369.5, "to": 370.5, "finish": "grey"}},
			"cable": {"from": 369.0, "radius": 0.2, "finish": "knob", "grommets": {"pitch": 1.5, "radius": 0.28, "length": 0.3}}}},
	# a windscreen arch well clear of the rest: its bow in the plane of FS 350
	# from its feet (WL 200, BL -10 and 10) over its top (WL 210), the glass
	# line 2 in forward of it, its legs run down to WL 196, its face deeper at
	# the crown than on the legs over a narrower blend than its inner face's run
	"arch": {"bow": [[350, 200, -10], [350, 205, -9], [350, 208.5, -6], [350, 210, 0], [350, 208.5, 6], [350, 205, 9], [350, 200, 10]],
		"glass": [[348, 200, -10], [348, 205, -9], [348, 208.5, -6], [348, 210, 0], [348, 208.5, 6], [348, 205, 9], [348, 200, 10]],
		"depth": 0.7, "foot": 196, "inset": 0.03, "crown": {"face": {"depth": 1.2, "blend": [0.95, 1.0]}, "depth": 0.2, "run": 1.0, "blend": [0.3, 0.8]}, "finish": "grey", "flange": "black",
		"bolts": {"pitch": 1.8, "along": 0.75, "diameter": 0.28, "height": 0.08, "finish": "cap"}},
	"pedals": {"plate": [380, 50, 5.5], "size": [4.5, 6.5], "thickness": 0.6, "lean": 25, "travel": 3, "pivot": [370, 59], "arm": 0.4, "ribs": 5, "reach": 4, "brake": 7},
	# a glareshield, a face of the panel and a HUD, each well clear of the rest:
	# the glareshield's lips from their inboard ends out and down to their
	# feet, its base from the left foot round the front to the right, its top
	# ending on the base at FS 230 each side
	"glareshield": {"lips": {"left": [[236, 190, -3], [236, 191, -8], [237, 186, -12]], "right": [[236, 190, 3], [236, 191, 8], [237, 186, 12]]},
		"base": [[238, 178, -14], [200, 179, 0], [238, 178, 14]], "end": 230, "thickness": 1.0, "samples": 9, "meets": {"left": "wall_left", "right": "wall_right"}},
	"faces": {"trial_backing": {"outline": [[220, 228, -6], [220, 228, 6], [224, 220, 6], [224, 220, -6]], "depth": 0.25, "finish": "grey"},
		# a backing with a unit standing in it, open where the unit stands so its window shows its glass
		"holed_backing": {"outline": [[300, 190, -6], [300, 190, 6], [304, 182, 6], [304, 182, -6]], "depth": 0.25, "holes": ["hatch"]},
		"bezel_backing": {"outline": [[261, 92, -50], [261, 92, -40], [261, 81, -40], [261, 81, -50]], "depth": 0.25, "holes": ["bezel_trial"]}},
	"studs": {"modules": ["stud_trial"], "radius": 0.165, "proud": 0.08, "side": 0.025, "slot": {"width": 0.05, "depth": 0.035}, "edge": 0.175, "end": 0.55, "near": 0.6, "margin": 0.05, "finish": "red"},
	# a wall strip ruled between two lines of different point counts, a
	# strip whose lines pair point by point (no samples), its upper line's
	# kink and its lower line's middle at stations resampling would miss, and
	# a lining given as three rows, its middle row standing 1 in further out,
	# each well clear of the rest
	"surfaces": {"trial_wall": {"a": [[300, 140, 20], [310, 141, 20.5], [320, 141, 21]], "b": [[300, 130, 19], [320, 130, 20]], "samples": 5, "finish": "grey"},
		"trial_paired": {"a": [[330, 140, 20], [332, 141, 20], [340, 141, 20]], "b": [[330, 130, 20], [338, 130, 20], [340, 130, 20]], "finish": "grey"},
		"trial_lining": {"lent": ["a"], "rows": [[[300, 110, -20], [320, 110, -20]], [[300, 115, -21], [320, 115, -21]], [[300, 120, -20], [320, 120, -20]]], "samples": 3, "finish": "black"},
		# a shelf's inner edge on a wall's foot, lent to it
		"trial_shelf": {"a": [[330, 110, 20], [340, 110, 20]], "b": [[330, 110, 24], [340, 110, 24]], "lent": ["a"], "finish": "black"},
		"trial_side": {"a": [[330, 118, 20], [340, 118, 20]], "b": [[330, 110, 20], [340, 110, 20]], "finish": "black"}},
	# a throttle grip well clear of the rest: 3 in long forward from its base
	# at FS 270, WL 100, BL 30, 2 in across and 2 in tall, its plan
	# chamfered off at its forward starboard corner, on a stem 0.8 in long;
	# its lever through a slot along BL 30 (FS 266 to 276), its stops' legends
	# beside it at BL 29.5, resting at OFF a
	# quarter of the IDLE to MAX travel aft of IDLE, under the stem (FS
	# 268.5), pivoted at WL 90, 9.5 in below the quadrant; its bar up through
	# the slot to 0.1 in above the face, across to BL 29.4 at FS 268.3 and up
	# into the grip
	"throttles": {"trial": {"origin": [270, 100, 30], "x": [-1, 0, 0], "z": [0, 1, 0],
		"casting": {"solids": [{"solid": "plate", "axes": [0, 1], "span": [0, 2], "round": 0.05, "outline": [[0, -1], [3, -1], [3, 0], [2, 1], [0, 1]]}], "low": [-0.3, -1.3, -0.3], "high": [3.3, 1.3, 2.3], "cell": 0.05, "faces": 1500},
		"stem": {"at": [1.5, 0], "radius": 0.5, "length": 0.8}, "finish": "grey",
		"lever": {"waterline": 90, "face": "trial_quadrant", "slot": [[4, 0], [4, 10]], "stops": [[0, [3.5, 2]], [0.75, [3.5, 1]], [1, [3.5, 0]]], "off": [-0.1, -0.25], "rest": -0.1,
			"bar": {"thickness": 0.25, "chord": 0.4, "depth": 1.0, "turn": -0.4, "bracket": [1.7, -0.6], "reach": 0.6}},
		# a red button on its inboard face at its middle, a block on its forward face
		"parts": [{"face": "inboard", "at": [1.5, 1], "radius": 0.3, "proud": 0.2, "finish": "red", "name": "trial_press"},
			{"face": "forward", "at": [-0.5, 1.5], "size": [0.4, 0.2], "proud": 0.1, "finish": "cap", "name": "trial_wheel", "motion": "wheel", "turn": 60},
			# a thumb controller slewing both ways and pressed, aft on the inboard face, and a finger lift low on the front
			{"face": "inboard", "at": [2.5, 1.5], "radius": 0.2, "proud": 0.15, "motion": "slew", "axes": ["trial_slew_along", "trial_slew_across"], "press": "trial_slew_press", "throw": 12},
			{"face": "forward", "at": [0.5, 0.4], "size": [0.6, 0.25], "proud": 0.1, "name": "trial_lift", "motion": "lift", "throw": 30}]}},
	# a standby compass well clear of the rest, right of the centreline, its
	# face turned 10 deg inboard and tilted 30 deg up
	"compass": {"window": [208, 30, 12], "turn": 10, "tilt": 30, "face": [2.9, 2.6], "flange": 0.6, "opening": 1.0,
		"bezel": {"width": 0.08, "proud": 0.05}, "bowl": {"radius": 1.3, "length": 2.0, "dome": 0.6}, "top": {"reach": 0.3, "thickness": 0.12},
		"bracket": {"reach": 1.4, "height": 1.6, "thickness": 0.12},
		"card": {"radius": 0.9, "height": 0.55, "inset": 0.3, "legend": 0.16, "text": 0.08, "tick": -0.24, "ticks": [0.12, 0.07]}, "lubber": [0.03, 1.4]},
	# the HUD: its posts, its glass, and its video camera lying across the
	# glass's lower middle as the eye sees it
	"hud": {"posts": {"left": {"legs": [[[234, 200, -3.5], [230, 210, -3]], [[230, 200, -3.5], [230, 210, -3]]], "width": 0.4, "depth": 0.6},
		"right": {"legs": [[[234, 200, 3.5], [230, 210, 3]], [[230, 200, 3.5], [230, 210, 3]]], "width": 0.4, "depth": 0.6}},
		"glass": {"front": {"corners": [[229, 211, -2.5], [229, 211, 2.5], [231, 203, 2.5], [231, 203, -2.5]], "thickness": 0.2}},
		"camera": {"barrel": [[232, 201, -1.5], [232, 201, 1.0]], "radius": 0.5, "clamp": [[231.5, 200.2, -0.5], [232.6, 201.4, 0.6]],
			"screw": {"at": [200.9, 0.0], "radius": 0.15, "proud": 0.12}}}}


def seat(station, waterline, buttline):
	# a point in the jet's stations in the engine's frame, metres
	return [(456 - station) * INCH, (waterline - 105) * INCH, buttline * INCH]


def solved(point, registration, direction=False):
	# a point (or a direction) the cockpit photos' solve gives, [FS, WL, BL]
	# inches, in the jet's stations: turned nose up by the registration's
	# pitch about its pivot (layout.panel registration, cockpit.py Frame)
	turn = math.radians(registration["pitch"])
	pivot = [0.0, 0.0] if direction else registration["pivot"][:2]
	ahead, up = pivot[0] - point[0], point[1] - pivot[1]
	return [pivot[0] - (ahead * math.cos(turn) - up * math.sin(turn)), pivot[1] + ahead * math.sin(turn) + up * math.cos(turn), point[2]]


def on(across, down, out=0.0):
	# a point on LAYOUT's face, (across, down) in from its top left and out along its normal
	top = seat(208, 140, -3)
	slope = math.hypot(4, 8)
	along = [-4 / slope, -8 / slope, 0]   # down the face: aft and down, in the engine's frame
	normal = [-8 / slope, 4 / slope, 0]
	return [top[i] + (across * INCH if i == 2 else 0) + along[i] * down * INCH + normal[i] * out * INCH for i in range(3)]


def desk(across, down, out=0.0):
	# a point on LAYOUT's console_trial, (across, down) in from its top left
	# and out along its normal: its top left at FS 250, WL 121, BL -20, its
	# across starboard and down 1 in over 6.0828, its down aft
	slope = math.hypot(1, 6)
	normal = [0, 6 / slope, 1 / slope]
	return [((456 - 250) - down) * INCH + normal[0] * out * INCH, (16 - across / slope) * INCH + normal[1] * out * INCH,
		(-20 + 6 * across / slope) * INCH + normal[2] * out * INCH]


def studs(across, down, out=0.0):
	# a point on LAYOUT's stud_trial, level: its top left at FS 250, WL 101,
	# BL -40, its across starboard and its down aft
	return seat(250 + down, 101 + out, -40 + across)


def bezel(across, down, out=0.0):
	# a point on LAYOUT's bezel_trial, upright and facing aft: its top left at
	# FS 261, WL 90, BL -48, its across starboard and its down down
	return seat(261 + out, 90 - down, -48 + across)


def above(across, down, out=0.0):
	# the same point on the unit's module, 10 in above LAYOUT's trial face
	point = on(across, down, out)
	return [point[0], point[1] + 10 * INCH, point[2]]


def low(across, down, out=0.0):
	# the same point on LAYOUT's guard_trial, 80 in below the trial face
	point = on(across, down, out)
	return [point[0], point[1] - 80 * INCH, point[2]]


def deep(across, down, out=0.0):
	# the same point on LAYOUT's compound_trial, 120 in below the trial face
	point = on(across, down, out)
	return [point[0], point[1] - 120 * INCH, point[2]]


def crossed(start, point, faces, slack=0.002):
	# a face (a triangle's three corners) lies on the line from start to point, short of it by slack (cockpit.py
	# window's SLACK)
	import numpy as np
	start = np.asarray(start, float)
	d = np.asarray(point, float) - start
	length = np.linalg.norm(d)
	d = d / length
	a, e1, e2 = faces[:, 0], faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]
	h = np.cross(d, e2)
	det = (e1 * h).sum(1)
	ok = np.abs(det) > 1e-12
	f = np.where(ok, 1 / np.where(ok, det, 1), 0)
	s = start - a
	u = f * (s * h).sum(1)
	q = np.cross(s, e1)
	v = f * (q * d).sum(1)
	t = f * (e2 * q).sum(1)
	return bool((ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < length - slack)).any())


def dot(a, b):
	return sum(x * y for x, y in zip(a, b))


def cross(a, b):
	return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def place(point):
	# a point's (across, down, out) inches on guard_trial
	origin, slope = low(0, 0), math.hypot(4, 8)
	d = [(p - o) / INCH for p, o in zip(point, origin)]
	return d[2], (-4 * d[0] - 8 * d[1]) / slope, (-8 * d[0] + 4 * d[1]) / slope


def turned(vector, axis, angle):
	# vector turned angle radians about the unit axis (right-handed)
	c, s = math.cos(angle), math.sin(angle)
	dot = sum(a * b for a, b in zip(axis, vector))
	cross = [axis[1] * vector[2] - axis[2] * vector[1], axis[2] * vector[0] - axis[0] * vector[2], axis[0] * vector[1] - axis[1] * vector[0]]
	return [v * c + x * s + a * dot * (1 - c) for v, x, a in zip(vector, cross, axis)]


class PanelTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		folder = tempfile.mkdtemp(prefix="panel")
		layout = Path(folder) / "layout.json"
		layout.write_text(json.dumps(LAYOUT))
		cls.document, cls.binary, cls.points = build("--layout", str(layout))
		cls.nodes = {n["name"]: n for n in cls.document["nodes"]}

	def close(self, got, want, places=5, what=""):
		for g, w in zip(got, want):
			self.assertAlmostEqual(g, w, places, f"{what}: {got} against {want}")

	def test_each_part_rests_on_its_place_on_the_face(self):
		for name, (u, v) in {"trial_key": (1, 1), "trial_button": (5, 1), "trial_knob": (1, 4), "trial_dimmer": (5, 4), "trial_toggle": (3, 6)}.items():
			self.close(self.nodes[name]["translation"], on(u, v), 4, name)

	def test_keys_and_buttons_press_in_along_the_faces_normal(self):
		normal = [-8 / math.hypot(4, 8), 4 / math.hypot(4, 8), 0]
		for name in ("trial_key", "trial_button"):
			joint = self.points["joints"][name]
			self.assertEqual(joint["motion"], "slide", name)
			self.assertTrue(joint["momentary"], name)
			self.close(joint["axis"], normal, 4, name)
			self.assertEqual(joint["keys"][0], [0, 0])
			self.assertAlmostEqual(joint["keys"][1][1], -0.06 * INCH, 6)

	def test_knobs_turn_about_the_faces_normal_smooth_or_in_detents(self):
		normal = [-8 / math.hypot(4, 8), 4 / math.hypot(4, 8), 0]
		knob, dimmer = self.points["joints"]["trial_knob"], self.points["joints"]["trial_dimmer"]
		for joint in (knob, dimmer):
			self.assertEqual(joint["motion"], "rotate")
			self.close(joint["axis"], normal, 4)
		self.assertEqual(knob["positions"], 4)
		self.assertEqual(knob["keys"][-1][0], 3)
		self.assertAlmostEqual(knob["keys"][-1][1], -math.radians(135), 5)
		self.assertTrue(dimmer["smooth"])

	def test_a_knobs_detents_turn_it_from_its_first_to_each_and_its_pointer_starts_at_the_first(self):
		joint = self.points["joints"]["detent_knob"]
		self.assertEqual(joint["positions"], 3)
		for (k, angle), want in zip(joint["keys"], (0, 80, 160)):
			self.assertAlmostEqual(angle, -math.radians(want), 6, k)
		# the pointer ridge's top (0.015 in above the cap at 0.4) points 60 deg left of up
		positions = self.mesh("panels")[0]
		top = [q for q in map(place, positions) if math.hypot(q[0] - 2.5, q[1] - 3) < 0.25 and q[2] > 0.41]
		self.assertTrue(top)
		u, v = sum(q[0] for q in top) / len(top) - 2.5, sum(q[1] for q in top) / len(top) - 3
		self.assertAlmostEqual(math.degrees(math.atan2(u, -v)), -60, 1)

	def test_each_control_rests_where_the_facts_say_and_springs_back_from_its_sprung_positions(self):
		joints = self.points["joints"]
		self.assertEqual((joints["bezel_toggle"]["rest"], joints["bezel_toggle"]["springs"]), (1, [0, 2]))
		self.assertEqual(joints["trial_dimmer"]["rest"], 0.5)
		self.assertEqual(joints["detent_knob"]["rest"], 2)
		self.assertNotIn("rest", joints["trial_toggle"])   # unlisted: its first position
		self.assertNotIn("springs", joints["trial_dimmer"])

	def test_a_guard_holds_its_switch_and_a_lamp_lights_at_its_switchs_position(self):
		self.assertEqual(self.points["joints"]["lid_top"]["holds"], {"drive": "cockpit.bezel_toggle", "value": 1})
		self.assertNotIn("holds", self.points["joints"]["lid_bottom"])
		lamps = self.points["cockpit"]["lamps"]
		self.assertEqual(lamps["warning_trial"]["lit"], {"drive": "cockpit.side_toggle", "value": 1})
		self.assertNotIn("lit", lamps["light_trial"])

	def test_a_toggle_swings_about_the_faces_across(self):
		toggle = self.points["joints"]["trial_toggle"]
		self.assertEqual(toggle["motion"], "rotate")
		self.close(toggle["axis"], [0, 0, 1], 5)
		self.assertEqual([k for k, _ in toggle["keys"]], [0, 1])
		self.assertAlmostEqual(abs(toggle["keys"][0][1]), math.radians(20), 5)
		self.assertAlmostEqual(toggle["keys"][1][1], -toggle["keys"][0][1], 5)

	def test_a_toggles_first_position_leans_its_bat_up_or_left(self):
		# the bat stands out along the normal; its first position leans it 20
		# deg toward the face's up (or, thrown across, toward its left)
		slope = math.hypot(4, 8)
		up, normal, left = [4 / slope, 8 / slope, 0], [-8 / slope, 4 / slope, 0], [0, 0, -1]
		for name, toward in (("trial_toggle", up), ("side_toggle", left)):
			joint = self.points["joints"][name]
			first = turned(normal, joint["axis"], joint["keys"][0][1])
			last = turned(normal, joint["axis"], joint["keys"][-1][1])
			self.assertAlmostEqual(sum(a * b for a, b in zip(first, toward)), math.sin(math.radians(20)), 5, name)
			self.assertAlmostEqual(sum(a * b for a, b in zip(last, toward)), -math.sin(math.radians(20)), 5, name)

	def test_a_guard_lifts_its_free_end_toward_the_pilot_about_its_hinged_edge(self):
		slope = math.hypot(4, 8)
		down, normal = [-4 / slope, -8 / slope, 0], [-8 / slope, 4 / slope, 0]
		for name, hinge, sense in (("lid_top", (4, 2), 1), ("lid_bottom", (4, 7), -1)):
			joint = self.points["joints"][name]
			self.assertEqual((joint["motion"], joint["positions"]), ("rotate", 2), name)
			self.close(self.nodes[name]["translation"], low(*hinge, 0.25), 4, name)   # on its barrel's axis, half its depth out
			self.close(joint["axis"], [0, 0, -sense], 5, name)
			self.assertEqual([k for k, _ in joint["keys"]], [0, 1], name)
			self.assertAlmostEqual(joint["keys"][1][1], math.pi / 2, 5, name)
			# open, its free end 2 in along the face from the hinge stands out along the normal
			free = turned([d * sense * 2 for d in down], joint["axis"], joint["keys"][1][1])
			self.close(free, [n * 2 for n in normal], 5, name)

	def test_a_guards_hinge_barrel_runs_along_its_hinged_edge(self):
		positions = self.mesh("panels")[0]
		for name, (u, v) in (("lid_top", (4, 2)), ("lid_bottom", (4, 7))):
			for end in (u - 0.49, u + 0.49):   # just inside the lid's own sides
				ring = {round(math.degrees(math.atan2(q[2] - 0.25, q[1] - v))) for q in map(place, positions) if abs(q[0] - end) < 1e-3 and abs(math.hypot(q[1] - v, q[2] - 0.25) - 0.25) < 1e-3}
				self.assertGreaterEqual(len(ring), 12, f"{name} barrel end at {end}")   # its twelve sides, not just the lid's corners

	def test_stripes_are_cut_to_their_parts_rectangle(self):
		# the placard's bands stand 0.01 in above its top (0.02 proud), inside its 2 in square at (1.5, 5)
		bands = [q for q in map(place, self.mesh("panels")[0]) if abs(q[2] - 0.03) < 1e-4 and q[0] < 3 and q[1] > 3]
		self.assertGreater(len(bands), 12)
		for u, v, _ in bands:
			self.assertTrue(0.5 - 1e-4 <= u <= 2.5 + 1e-4 and 4 - 1e-4 <= v <= 6 + 1e-4, (u, v))
		self.assertTrue(any(abs(u - 0.5) < 1e-4 or abs(u - 2.5) < 1e-4 for u, v, _ in bands), "bands reach the rectangle's sides")
		# and the top-hinged guard's ride its joint on its top (0.5 proud)
		lid = [q for q in map(place, self.mesh("panels")[0]) if abs(q[2] - 0.51) < 1e-4]
		self.assertTrue(lid and all(3.5 - 1e-4 <= u <= 4.5 + 1e-4 and 2 - 1e-4 <= v <= 4 + 1e-4 for u, v, _ in lid))

	def test_a_plate_is_cut_to_its_outline(self):
		front = [q for q in map(place, self.mesh("panels")[0]) if abs(q[2]) < 1e-4 and q[1] < 1.5 and q[0] > 4.5]
		self.assertTrue(any(math.dist(q[:2], (5, 0)) < 1e-3 for q in front), "the chamfer's top end")
		self.assertTrue(any(math.dist(q[:2], (6, 1)) < 1e-3 for q in front), "the chamfer's side end")
		self.assertFalse(any(math.dist(q[:2], (6, 0)) < 1e-2 for q in front), "the corner cut off")

	def test_a_lever_stands_from_its_pivot_and_swings_its_grip_toward_down(self):
		slope = math.hypot(4, 8)
		down, normal = [-4 / slope, -8 / slope, 0], [-8 / slope, 4 / slope, 0]
		joint = self.points["joints"]["wheel_lever"]
		self.assertEqual((joint["motion"], joint["positions"]), ("rotate", 2))
		self.close(self.nodes["wheel_lever"]["translation"], low(5.5, 4.5), 4, "pivot")
		self.close(joint["axis"], [0, 0, 1], 5, "about across")
		self.assertEqual([k for k, _ in joint["keys"]], [0, 1])
		self.assertEqual(joint["keys"][0][1], 0)
		self.assertAlmostEqual(joint["keys"][1][1], math.radians(30), 5)
		grip = self.points["cockpit"]["grips"]["wheel_lever"]
		self.close(grip["centre"], [n * 2 * INCH for n in normal], 5, "grip 2 in straight out")
		self.assertAlmostEqual(grip["radius"], 0.5 * INCH, 5)
		thrown = turned(grip["centre"], joint["axis"], joint["keys"][1][1])
		self.close(thrown, [(n * math.cos(math.radians(30)) + d * math.sin(math.radians(30))) * 2 * INCH for n, d in zip(normal, down)], 5, "thrown toward down")
		# the wheel: a disc 1 in across turning on across, 0.4 in wide about the grip
		centre = place(low(5.5, 4.5, 2))
		rim = [q for q in map(place, self.mesh("panels")[0]) if abs(math.hypot(q[1] - centre[1], q[2] - centre[2]) - 0.5) < 1e-3 and abs(abs(q[0] - centre[0]) - 0.2) < 1e-3]
		self.assertGreaterEqual(len(rim), 48, "both faces of the wheel's rim")

	def test_a_lever_with_no_panel_under_it_stands_on_its_drum_beside_its_mounts_plate_and_bolt(self):
		positions = self.mesh("panels")[0]
		pivot = seat(242, 60, -60)
		off = [[a - b for a, b in zip(p, pivot)] for p in positions]
		rim = [q for q in off if abs(math.hypot(q[0], q[1]) / INCH - 0.5) < 1e-3 and abs(abs(q[2]) / INCH - 0.4) < 1e-3]
		self.assertGreaterEqual(len(rim), 48, "both faces of the drum's rim, square across the swing about the pivot")
		self.assertFalse([q for q in off if abs(math.dist(q, [0, q[1], 0]) / INCH - 0.12 * 2.2) < 1e-3 and 0 <= q[1] < 0.07 * INCH], "and no boss on the face")
		for corner in ([240, 60, -62], [240, 60, -58], [244, 60, -58], [244, 60, -62]):
			self.assertFalse(self.near(positions, seat(*corner), 2e-4), ("no panel", corner))
		lean = math.radians(30)
		def on_plate(across, up, out):
			# up the plate it leans forward, out of its front is aft and up
			return seat(242 - up * math.sin(lean) + out * math.cos(lean), 60 + up * math.cos(lean) + out * math.sin(lean), -60 + across)
		for corner in ((-1, -0.5), (-1, 1), (-2, 1), (-2, -0.5)):
			for out in (0, -0.2):
				self.assertTrue(self.near(positions, on_plate(*corner, out), 2e-4), ("the plate", corner, out))
		for across in (-0.2, 0.2):
			self.assertTrue(self.near(positions, on_plate(-1.5 + across, 0.5, 0.15), 2e-4), "the bolt's head standing on its front")
		self.close(self.points["cockpit"]["grips"]["drum_lever"]["centre"], [3 * math.cos(math.radians(60)) * INCH, 3 * math.sin(math.radians(60)) * INCH, 0], 4, "its grip 3 in from its pivot, 60 deg up from forward")

	def test_a_pull_handle_slides_out_along_the_normal_its_grip_on_its_stem(self):
		slope = math.hypot(4, 8)
		normal = [-8 / slope, 4 / slope, 0]
		for name, at, travel, reach, radius in (("tee_pull", (2.5, 1), 1.5, 0.8, 0.6), ("ring_pull", (5.5, 8), 1.0, 0.4 + 0.4, 0.5)):
			joint = self.points["joints"][name]
			self.assertEqual((joint["motion"], joint["positions"]), ("slide", 2), name)
			self.close(self.nodes[name]["translation"], low(*at), 4, name)
			self.close(joint["axis"], normal, 5, name)
			self.assertAlmostEqual(joint["keys"][1][1], travel * INCH, 5, name)
			grip = self.points["cockpit"]["grips"][name]
			self.close(grip["centre"], [n * reach * INCH for n in normal], 4, name)   # the points file rounds to 0.01 mm
			self.assertAlmostEqual(grip["radius"], radius * INCH, 5, name)
		# the T's bar runs 1.2 in along across at the stem's end
		bar = [q for q in map(place, self.mesh("panels")[0]) if abs(q[1] - 1) < 0.16 and abs(q[2] - 0.8) < 0.16 and abs(q[0] - 2.5) > 0.55]
		self.assertTrue(bar and max(q[0] for q in bar) > 3.09 and min(q[0] for q in bar) < 1.91, "the T's bar ends")
		# the D-ring's loop, 1.0 in across its outside, stands on its 0.4 in stem: its centreline meets the stem 0.4 in out and its far edge stands 1.3 in out
		ring = [q for q in map(place, self.mesh("panels")[0]) if abs(q[1] - 8) < 0.11 and abs(q[0] - 5.5) < 0.6]
		self.assertAlmostEqual(max(q[2] for q in ring), 1.3, 2)

	def test_an_air_outlet_is_a_ring_round_a_domed_ball(self):
		ring = [q for q in map(place, self.mesh("panels")[0]) if abs(q[2] - 0.15) < 1e-4 and abs(math.hypot(q[0] - 5.5, q[1] - 6.5) - 0.5) < 1e-3]
		self.assertGreaterEqual(len(ring), 24)
		# the ball's rings rise from its rim (0.36 in across) above the ring's face, narrowing
		ball = [q for q in map(place, self.mesh("panels")[0]) if 0.2 < math.hypot(q[0] - 5.5, q[1] - 6.5) < 0.37 and 0.18 < q[2] < 0.29]
		self.assertGreaterEqual(len(ball), 40, "the ball domes above the ring")

	def test_the_design_eye_is_recorded_for_the_engine_to_look_from(self):
		eye = json.loads((HERE / "facts.json").read_text())["layout"]["eye"]
		self.close(self.points["cockpit"]["eye"], [(456 - eye["station"]) * INCH, (eye["waterline"] - 105) * INCH, 0], 5)

	def test_lamps_are_recorded_with_their_colour_where_they_lie(self):
		slope = math.hypot(4, 8)
		normal = [-8 / slope, 4 / slope, 0]
		lamps = self.points["cockpit"]["lamps"]
		self.assertEqual(set(lamps), {"warning_trial", "light_trial", "trial_lock"})
		warning, light = lamps["warning_trial"], lamps["light_trial"]
		self.assertEqual((warning["colour"], warning["joint"]), ("red", "fixed"))
		self.close(warning["at"], low(1, 7.5, 0.06), 5, "on its lens's top")
		self.close(warning["size"], [0.6 * INCH, 0.4 * INCH], 5)
		self.close(warning["normal"], normal, 5)
		self.close(warning["right"], [0, 0, 1], 5)
		# a push light's lens is its key's top, riding the key
		self.assertEqual((light["colour"], light["joint"]), ("amber", "light_trial"))
		self.close(light["at"], [n * 0.2 * INCH for n in normal], 5, "the key's top, from its hinge")
		# the warning light's legend printed on its lens
		legend = next(l for l in self.points["cockpit"]["legends"] if l["text"] == "FIRE")
		self.close(legend["at"], low(1, 7.5, 0.07), 5)

	def test_a_toggles_bezel_is_a_bright_ring_round_a_dark_well(self):
		ring = [q for q in map(place, self.mesh("panels")[0]) if abs(q[2] - 0.03) < 1e-4 and abs(math.hypot(q[0] - 1, q[1] - 1) - 0.3) < 1e-3]
		well = [q for q in map(place, self.mesh("panels")[0]) if abs(q[2] - 0.035) < 1e-4 and abs(math.hypot(q[0] - 1, q[1] - 1) - 0.27) < 1e-3]
		self.assertGreaterEqual(len(ring), 24)
		self.assertGreaterEqual(len(well), 24)

	def test_the_compass_face_is_turned_and_tilted_as_its_facts_say(self):
		# the bezel's front ring lies 0.05 in out on the plane through the window
		# square to the face's normal: 10 deg inboard of aft (port, -z here) and 30 deg up
		t, p = math.radians(10), math.radians(30)
		normal = [-math.cos(p) * math.cos(t), math.sin(p), -math.cos(p) * math.sin(t)]
		window = seat(208, 30, 12)
		ring = [q for q in self.mesh("panels")[0] if abs(sum((a - b) * n for a, b, n in zip(q, window, normal)) - 0.05 * INCH) < 2e-5
			and abs(math.dist(q, window) - math.hypot(1.08, 0.05) * INCH) < 2e-4]
		self.assertGreaterEqual(len(ring), 32)

	def test_the_compass_bowls_back_is_rounded_over_on_its_axis(self):
		# the bowl ends 2.6 in behind the window (flange 0.6, length 2.0) and its dome runs on 0.6 in on the axis:
		# near the axis the panel reaches 3.1-3.2 in behind the window, and at the bowl's side (1.3 in off the axis) no
		# deeper than the bowl's end, as a longer bowl would
		t, p = math.radians(10), math.radians(30)
		normal = [-math.cos(p) * math.cos(t), math.sin(p), -math.cos(p) * math.sin(t)]
		window = seat(208, 30, 12)
		def place(q):
			d = [a - b for a, b in zip(q, window)]
			depth = -sum(x * n for x, n in zip(d, normal)) / INCH
			return depth, math.sqrt(max(sum(x * x for x in d) / INCH ** 2 - depth ** 2, 0))
		behind = [place(q) for q in self.mesh("panels")[0]]
		behind = [(depth, off) for depth, off in behind if off < 1.5 and 0 < depth < 4]
		self.assertTrue(3.1 < max(depth for depth, off in behind if off < 0.5) < 3.21)
		self.assertLess(max(depth for depth, off in behind if 1.28 < off < 1.5), 2.62)

	def test_the_compass_card_turns_with_the_heading_its_numbers_falling_to_the_right(self):
		joint = self.points["joints"]["compass_card"]
		self.assertTrue(joint.get("flown"))   # no grip: the engine sets it
		self.close(joint["axis"], [0, 1, 0], 5)   # the jet's vertical
		self.assertEqual([k for k, _ in joint["keys"]], [0, 360])
		self.assertAlmostEqual(joint["keys"][1][1] / joint["keys"][1][0], math.pi / 180, 9)
		labels = {l["text"]: l["at"] for l in self.points["cockpit"]["legends"] if l["joint"] == "compass_card"}
		self.assertEqual(set(labels), {"N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"})
		t = math.radians(10)
		aft = [-math.cos(t), 0, -math.sin(t)]
		right = [-math.sin(t), 0, math.cos(t)]   # the pilot's right at the card's aft side
		radius = (0.9 + 0.01) * INCH
		self.assertGreater(sum(a * b for a, b in zip(labels["N"], aft)), 0.99 * radius)   # N faces the window at rest
		self.assertLess(sum(a * b for a, b in zip(labels["3"], right)), -0.4 * radius)   # 3 to the left of N
		self.assertGreater(sum(a * b for a, b in zip(labels["33"], right)), 0.4 * radius)   # 33 to its right
		self.assertLess(sum(a * b for a, b in zip(labels["S"], aft)), -0.99 * radius)   # S at the far side

	def test_a_displays_glass_is_recorded_set_back_into_the_face(self):
		corners = self.points["cockpit"]["screens"]["trial"]
		for got, (u, v) in zip(corners, [(2, 3), (4, 3), (4, 5), (2, 5)]):
			self.close(got, on(u, v, -0.2), 4, "screen")

	def test_a_units_parts_take_their_modules_name_and_place(self):
		self.assertIn("pair_left_switch", self.points["joints"])
		self.assertNotIn("switch", self.points["joints"])
		self.close(self.nodes["pair_left_switch"]["translation"], above(3, 6), 4, "pair_left_switch")

	def test_a_dial_is_recorded_on_its_place_in_front_of_its_case(self):
		dial = self.points["cockpit"]["dials"]["trial_dial"]
		self.close(dial["centre"], on(5, 6.5, 0.3 + 0.13 + 0.01), 4, "dial face 0.14 in proud of its case's 0.3 in flange")
		self.close(dial["normal"], [-8 / math.hypot(4, 8), 4 / math.hypot(4, 8), 0], 4, "dial facing the pilot")
		self.assertAlmostEqual(dial["radius"], 0.5 * INCH, 5)

	def test_a_windows_glass_sits_behind_its_bezel(self):
		corners = self.points["cockpit"]["screens"]["pair_left"]
		for got, (u, v) in zip(corners, [(1, 1), (5, 1), (5, 4), (1, 4)]):
			self.close(got, above(u, v, -0.5), 4, "screen behind the bezel's depth and its recess")

	def test_a_window_is_open_down_to_its_glass(self):
		# rays from the pilot's side through points of the window reach the
		# glass without meeting a triangle of the panels mesh on the way
		primitive = self.document["meshes"][next(n for n in self.document["nodes"] if n.get("name") == "panels")["mesh"]]["primitives"][0]
		def read(index, width, kind):
			accessor = self.document["accessors"][index]
			view = self.document["bufferViews"][accessor["bufferView"]]
			start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
			return struct.unpack_from(f"<{accessor['count'] * width}{kind}", self.binary, start)
		values = read(primitive["attributes"]["POSITION"], 3, "f")
		code = {5121: "B", 5123: "H", 5125: "I"}[self.document["accessors"][primitive["indices"]]["componentType"]]
		indices = read(primitive["indices"], 1, code)
		vertices = [values[3 * k: 3 * k + 3] for k in range(len(values) // 3)]
		def sub(a, b):
			return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
		def cross(a, b):
			return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
		def dot(a, b):
			return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
		def hit(origin, direction, a, b, c):
			# the ray's distance to triangle abc (Moller-Trumbore), or None
			e1, e2 = sub(b, a), sub(c, a)
			p = cross(direction, e2)
			det = dot(e1, p)
			if abs(det) < 1e-12:
				return None
			t0 = sub(origin, a)
			u = dot(t0, p) / det
			q = cross(t0, e1)
			v = dot(direction, q) / det
			if u < 0 or v < 0 or u + v > 1:
				return None
			return dot(e2, q) / det
		for u, v in ((3, 2.5), (1.5, 1.5), (4.5, 3.5)):
			start = above(u, v, 2.0)
			direction = sub(above(u, v, -0.495), start)   # to just in front of the glass, 0.5 in behind the face
			blocked = [k for k in range(0, len(indices), 3)
				if (t := hit(start, direction, *(vertices[i] for i in indices[k: k + 3]))) is not None and 0 < t < 1]
			self.assertEqual(blocked, [], f"window at {(u, v)}")

	def test_every_joint_has_a_grip_out_on_its_face(self):
		grips = self.points["cockpit"]["grips"]
		self.assertEqual(set(grips), {n for n, j in self.points["joints"].items() if not j.get("flown")})
		normal = [-8 / math.hypot(4, 8), 4 / math.hypot(4, 8), 0]
		seated = {"seat_ejection", "seat_oxygen", "seat_safety", "seat_override"}   # the seat's handles stand on no face: their own test places their grips
		level = {"drum_lever"}   # the lever on its drum stands over a level face: its own test places its grip
		joints = self.points["joints"]
		for name, grip in grips.items():
			if name not in seated | level and joints[name]["parent"] == "fixed":   # a switch on a grip stands on the grip, not on a face: its own test places it
				# a grip riding the panel (an outer knob's, on: fixed) is given in the cockpit's frame: from its hinge
				centre = [g - h for g, h in zip(grip["centre"], self.nodes[name].get("translation", [0, 0, 0]))] if grip.get("on") == "fixed" else grip["centre"]
				self.assertGreater(sum(a * b for a, b in zip(centre, normal)), 0, name)

	def test_the_panel_draws_its_plates_lenses_screens_and_combiner(self):
		meshes = sorted(n["name"] for n in self.document["nodes"] if "mesh" in n)
		self.assertEqual(meshes, ["combiner", "lenses", "panels", "screens"])

	def mesh(self, name):
		# a mesh's vertices (engine frame, metres), triangles, UVs and normals
		primitive = self.document["meshes"][self.nodes[name]["mesh"]]["primitives"][0]
		positions = accessor(self.document, self.binary, primitive["attributes"]["POSITION"])
		a = self.document["accessors"][primitive["indices"]]
		code = {5121: "B", 5123: "H", 5125: "I"}[a["componentType"]]
		view = self.document["bufferViews"][a["bufferView"]]
		indices = struct.unpack_from(f"<{a['count']}{code}", self.binary, view.get("byteOffset", 0) + a.get("byteOffset", 0))
		uvs = accessor(self.document, self.binary, primitive["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in primitive["attributes"] else None
		normals = accessor(self.document, self.binary, primitive["attributes"]["NORMAL"])
		return positions, [indices[k: k + 3] for k in range(0, len(indices), 3)], uvs, normals

	def near(self, positions, point, within=1e-4):
		return [k for k, p in enumerate(positions) if math.dist(p, point) < within]

	def atlas(self):
		import io
		from PIL import Image
		view = self.document["bufferViews"][self.document["images"][0]["bufferView"]]
		start = view.get("byteOffset", 0)
		return Image.open(io.BytesIO(self.binary[start: start + view["byteLength"]])).convert("RGB")

	def bones(self):
		# each vertex of the panels' mesh's bone, by name
		primitive = self.document["meshes"][self.nodes["panels"]["mesh"]]["primitives"][0]
		owners = accessor(self.document, self.binary, primitive["attributes"]["JOINTS_0"])
		weights = accessor(self.document, self.binary, primitive["attributes"]["WEIGHTS_0"])
		scale = {5121: 255, 5123: 65535}[self.document["accessors"][primitive["attributes"]["JOINTS_0"]]["componentType"]]
		skin = self.document["skins"][0]["joints"]
		return [self.document["nodes"][skin[round(o[max(range(4), key=lambda j: w[j])] * scale)]]["name"] for o, w in zip(owners, weights)]

	def test_the_glareshield_runs_from_its_lip_to_the_windscreens_base(self):
		positions, _, _, normals = self.mesh("panels")
		for point in ([200, 179, 0], [237, 186, -12], [237, 186, 12]):
			self.assertTrue(self.near(positions, seat(*point)), point)
		for k in self.near(positions, seat(200, 179, 0)):
			self.assertGreater(normals[k][1], 0.3, "its top at the windscreen faces up")

	def test_the_glareshields_top_stops_on_the_base_at_its_end(self):
		# the fixture's end, FS 230: the top meets the base there each side, on the base's line from its front (FS 200,
		# WL 179) to its feet (FS 238, WL 178, BL 14 each side), and comes no further aft along it
		positions, _, _, _ = self.mesh("panels")
		share = 30 / 38
		for sign in (-1, 1):
			self.assertTrue(self.near(positions, seat(230, 179 - share, sign * 14 * share)), "the top's end on the base")
			for station in (232, 235, 238):
				along = (station - 200) / 38
				self.assertFalse(self.near(positions, seat(station, 179 - along, sign * 14 * along), 0.05 * INCH), f"nothing on the base at FS {station}")

	def test_the_glareshields_lip_rolls_round_its_traced_edge(self):
		# the lip's middle on the centreline (halfway along its traced edges, by
		# their symmetry) is the roll's outermost point, and the roll's top and
		# underside stand its 1 in thickness apart, each half of it in from the
		# edge and half of it off it
		positions, _, _, _ = self.mesh("panels")
		edge = seat(236, 190, 0)
		self.assertTrue(self.near(positions, edge), "the traced edge")
		half = 0.5 * INCH
		ends = [p for p in positions if abs(math.dist(p, edge) - half * math.sqrt(2)) < 1e-4]
		self.assertTrue(any(abs(math.dist(a, b) - 2 * half) < 1e-4 for a in ends for b in ends), "top and underside 1 in apart")

	def test_the_glareshields_underside_closes_on_the_faces_under_its_lips(self):
		# each column's underside ends on the plane of its side's plate (FS 232,
		# its top edge at WL 184, below the lips), level with the lip it rolls
		# from: none swings out past the plates or up over the lip where the
		# lip turns
		positions, _, _, _ = self.mesh("panels")
		face = (456 - 232) * INCH
		for sign in (-1, 1):
			feet = {tuple(round(v, 6) for v in p) for p in positions if abs(p[0] - face) < 1e-5 and 185 < 105 + p[1] / INCH < 192 and 2.5 < sign * p[2] / INCH < 12.5}
			self.assertGreaterEqual(len(feet), 4, f"underside feet on the {'right' if sign > 0 else 'left'} plate's plane")
			for p in feet:
				self.assertLess(105 + p[1] / INCH, 191.5, "below the lip")
				self.assertLessEqual(sign * p[2] / INCH, 12.01, "inside the plate")

	def test_the_stick_pitches_its_crown_aft_and_rolls_it_to_starboard_about_a_pivot_below_its_fitting(self):
		joints = self.points["joints"]
		pitch, roll = joints["stick_pitch"], joints["stick_roll"]
		self.assertEqual((pitch["drive"], roll["drive"], roll["parent"]), ("cockpit.pitch", "cockpit.roll", "stick_pitch"))
		self.assertTrue(pitch.get("flown") and roll.get("flown"))
		self.assertNotIn("stick_pitch", self.points["cockpit"]["grips"])
		# the pivot 10 in below the grip's foot along its up
		pivot = stick_frame()[0](-10, 0, 0)
		self.close(self.nodes["stick_pitch"]["translation"], pivot, 4, "pitch pivot")
		crown = [t - p_ for t, p_ in zip(seat(257, 118, 20), pivot)]
		back = turned(crown, pitch["axis"], pitch["keys"][1][1])
		right = turned(crown, roll["axis"], roll["keys"][1][1])
		self.assertAlmostEqual((crown[0] - back[0]) / INCH, 3, 0)   # full back stick: the crown about 3 in aft
		self.assertGreater(crown[0] - back[0], 0)
		self.assertAlmostEqual((right[2] - crown[2]) / INCH, 2, 0)   # full right: about 2 in to starboard
		self.assertGreater(right[2] - crown[2], 0)

	def test_grip_switches_ride_their_grips_pressed_rocked_or_turned(self):
		joints, grips = self.points["joints"], self.points["cockpit"]["grips"]
		trigger, hat, release = joints["trial_trigger"], joints["trial_hat"], joints["trial_release"]
		for name in ("trial_trigger", "trial_hat", "trial_release"):
			self.assertEqual(joints[name]["parent"], "stick_roll", name)
			self.assertIn(name, grips)
		self.assertEqual((trigger["motion"], trigger["positions"]), ("rotate", 3))
		self.assertEqual([round(math.degrees(v), 3) for _, v in trigger["keys"]], [-6, 0, 6])
		self.assertTrue(hat.get("momentary") and release.get("momentary"))
		# the trigger where a line ahead from 2 in up the column, 0.5 to starboard, leaves its 0.8 in radius; the
		# hat where a line from 0.3 in under the head's face leaves it out of the face, to the casting's own fineness
		point, (normal, front) = stick_frame()
		pivot = point(-10, 0, 0)   # each node's place is its parent's, the stick's pivot, plus its own
		def stands(name, target):
			self.assertLess(math.dist(self.nodes[name]["translation"], [t - q for t, q in zip(target, pivot)]) / INCH, 0.03, name)
		stands("trial_trigger", point(2, math.sqrt(0.8 ** 2 - 0.5 ** 2), 0.5))
		stands("trial_hat", [t + (f * 0.3 + s * 0.5) * INCH for t, f, s in zip(point(5, 1, 0), front(-50), (0, 0, 1))])
		button, wheel = joints["trial_press"], joints["trial_wheel"]
		self.assertEqual((button["parent"], wheel["parent"]), ("throttle_trial", "throttle_trial"))
		self.assertEqual(button["motion"], "slide")
		self.assertTrue(button.get("momentary"))
		self.assertEqual(wheel["motion"], "rotate")
		self.assertTrue(wheel.get("smooth"))
		self.assertAlmostEqual(wheel["keys"][1][1], math.radians(60), 5)

	def test_the_windscreens_arch_hangs_its_face_inside_the_bow_and_bolts_its_inner_face(self):
		primitive = self.document["meshes"][self.nodes["panels"]["mesh"]]["primitives"][0]
		positions, triangles, uvs, _ = self.mesh("panels")
		owners = accessor(self.document, self.binary, primitive["attributes"]["JOINTS_0"])
		weights = accessor(self.document, self.binary, primitive["attributes"]["WEIGHTS_0"])
		scale = {5121: 255, 5123: 65535}[self.document["accessors"][primitive["attributes"]["JOINTS_0"]]["componentType"]]
		skin = self.document["skins"][0]["joints"]
		def bone(k):
			return self.document["nodes"][skin[round(owners[k][max(range(4), key=lambda j: weights[k][j])] * scale)]]["name"]
		image = self.atlas()
		def colours(found):
			return {image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))) for k in found}
		grey, black, cap = (130, 135, 140), (40, 41, 42), (200, 201, 202)
		# the face from just inside the bow inward, 0.7 in on the legs (where
		# the inward runs level) and 1.2 in at the crown (where it points
		# down), its aft side on the bow's plane, 0.06 in thick; the inner face
		# from 0.01 in forward of it forward along the glass, on the legs (the
		# face's inner edge and the inner face's forward corner meet the foot
		# 0.017 in up) to the glass line 0.7 in inside it, and at the crown 1
		# in forward of the bow, halfway to the glass line, 0.2 in inside,
		# closing to 0.06 in inside the glass; both carried down to WL 196,
		# fixed
		for point, finish in (((350, 209.97, 0), grey), ((350, 208.8, 0), grey), ((349.94, 208.8, 0), grey), ((349.93, 208.8, 0), black), ((349, 209.8, 0), black),
				((349, 209.94, 0), black), ((349.93, 209.91, 0), black),
				((350, 196, -9.97), grey), ((350, 196, 9.97), grey), ((350, 196.017, -9.3), grey), ((350, 196.017, 9.3), grey), ((348, 196, -9.94), black), ((348, 196, 9.94), black),
				((348, 196.017, -9.3), black), ((348, 196.017, 9.3), black)):
			found = self.near(positions, seat(*point))
			self.assertTrue(found, f"the arch at {point}")
			self.assertIn(finish, colours(found), f"the arch's finish at {point}")
			self.assertEqual({bone(k) for k in found}, {"fixed"}, f"the arch at {point} fixed")
		self.assertFalse(self.near(positions, seat(349, 209.3, 0)) or self.near(positions, seat(348, 209.3, 0)), "the inner face as deep under the glass at the crown as on the legs")
		# at the bow's point at BL -6, where the inward points down too little
		# for the face's blend but enough for the run's: the face 0.7 in deep
		# as on the legs, the inner face's forward corner the crown's 1 in
		# forward of the bow (halfway to the glass line) and as deep as the face
		bow, glass = (seat(*q) for q in ((350, 208.5, -6), (348, 208.5, -6)))
		outer = [positions[k] for k in range(len(positions)) if abs(math.dist(positions[k], bow) - 0.03 * INCH) < 1e-5 and abs(positions[k][0] - bow[0]) < 1e-5]
		self.assertEqual(len({tuple(round(v, 6) for v in q) for q in outer}), 1, "the face's outer edge at BL -6")
		inward = [(a - b) / (0.03 * INCH) for a, b in zip(outer[0], bow)]
		for point, finish, what in (([b + u * 0.7 * INCH for b, u in zip(bow, inward)], grey, "the face 0.7 in deep at BL -6"),
				([b + (g - b) / 2 + u * 0.7 * INCH for b, g, u in zip(bow, glass, inward)], black, "the inner face's forward corner 1 in forward, 0.7 in deep at BL -6")):
			found = self.near(positions, point)
			self.assertTrue(found, what)
			self.assertIn(finish, colours(found), what)
		self.assertFalse(self.near(positions, seat(348, 209.94, 0)), "the inner face running on to the glass line at the crown")
		inside = lambda p: 347.5 < 456 - p[0] / INCH < 350.5 and 195 < p[1] / INCH + 105 < 211 and abs(p[2] / INCH) < 11
		region = [t for t in triangles if all(inside(positions[i]) for i in t)]
		# each piece a closed solid
		edges = collections.Counter()
		for t in region:
			for k in range(3):
				a, b = tuple(round(v, 6) for v in positions[t[k]]), tuple(round(v, 6) for v in positions[t[(k + 1) % 3]])
				edges[(a, b)] += 1
		self.assertTrue(region and all(edges[(b, a)] == n for (a, b), n in edges.items()), "closed solids")
		# the canopy's bow frame lying on it ends at the bow's feet
		riding = [p for t in region for p in (positions[i] for i in t) if bone(t[0]) == "canopy_gone"]
		self.assertTrue(riding)
		self.assertGreater(min(p[1] / INCH + 105 for p in riding), 199.5, "the canopy's frame ends at the bow's feet")
		# the bolts: closed domes 0.28 in across, each its own solid, on the
		# inner face three quarters of its run forward from the face (on the
		# legs FS 349.93 to 348: FS 348.4825; at the crown to 349: FS
		# 349.2325), facing into the cockpit, so their heads lie across the
		# jet's length (tilted at the crown with the inner face, rising 1 in
		# over its 0.93 in), in the bolts' finish, 1.8 in apart along it and
		# centred between the feet (joined by position: the exporter splits a
		# vertex where its faces' normals differ)
		key = lambda k: tuple(round(v, 6) for v in positions[k])
		parent = {}
		def root(k):
			while parent.setdefault(k, k) != k:
				k = parent[k]
			return k
		for t in region:
			for i in t[1:]:
				parent[root(key(i))] = root(key(t[0]))
		groups = collections.defaultdict(set)
		for t in region:
			groups[root(key(t[0]))].update(t)
		bolts = []
		for found in groups.values():
			points = list({key(k): positions[k] for k in found}.values())
			span = max(math.dist(a, b) for a in points for b in points) / INCH
			if span < 0.5:
				self.assertAlmostEqual(span, 0.28, 3, "a bolt's head across")
				self.assertEqual(colours(found), {cap}, "a bolt's finish")
				stations = [456 - p[0] / INCH for p in points]
				self.assertGreater(max(stations) - min(stations), 0.2, "a bolt's head across the jet's length, facing into the cockpit")
				bolts.append([sum(p[j] for p in points) / len(points) for j in range(3)])
		self.assertGreater(len(bolts), 10, "the bolts")
		bolts.sort(key=lambda p: p[2])
		for p in bolts:
			self.assertTrue(348.47 < 456 - p[0] / INCH < 349.245, f"a bolt three quarters along the inner face: FS {456 - p[0] / INCH}")
		for p in (bolts[0], bolts[-1]):
			self.assertAlmostEqual(456 - p[0] / INCH, 348.4825, delta=0.05, msg="a bolt by a foot three quarters along the inner face to the glass line")
		top = min(bolts, key=lambda p: abs(p[2]))
		self.assertLess(abs(top[2] / INCH), 1.0, "a bolt by the crown")
		self.assertAlmostEqual(456 - top[0] / INCH, 349.2325, delta=0.05, msg="the bolt by the crown three quarters along the inner face's shorter run")
		for a, b in zip(bolts, bolts[1:]):
			self.assertAlmostEqual(math.dist(a, b) / INCH, 1.8, delta=0.02, msg="the bolts' pitch")
		for a, b in zip(bolts, reversed(bolts)):
			self.close(a, [b[0], b[1], -b[2]], 4, "the bolts centred between the feet")
		self.assertTrue(199.8 < bolts[0][1] / INCH + 105 < 200.9, "the row starting within half a pitch of the foot")

	def test_the_canopys_bow_frame_stands_behind_the_arch_with_its_seal_webs_lip_and_cable(self):
		primitive = self.document["meshes"][self.nodes["panels"]["mesh"]]["primitives"][0]
		positions, triangles, uvs, _ = self.mesh("panels")
		owners = accessor(self.document, self.binary, primitive["attributes"]["JOINTS_0"])
		weights = accessor(self.document, self.binary, primitive["attributes"]["WEIGHTS_0"])
		scale = {5121: 255, 5123: 65535}[self.document["accessors"][primitive["attributes"]["JOINTS_0"]]["componentType"]]
		skin = self.document["skins"][0]["joints"]
		def bone(k):
			return self.document["nodes"][skin[round(owners[k][max(range(4), key=lambda j: weights[k][j])] * scale)]]["name"]
		image = self.atlas()
		def colours(found):
			return {image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))) for k in found}
		black, cap, red, grey = (40, 41, 42), (200, 201, 202), (200, 30, 30), (130, 135, 140)
		fs, wl, bl = (lambda p: 456 - p[0] / INCH), (lambda p: p[1] / INCH + 105), (lambda p: p[2] / INCH)
		inside = lambda p: 349.9 < fs(p) < 353.5 and 198 < wl(p) < 211 and abs(bl(p)) < 11
		region = [t for t in triangles if all(inside(positions[i]) for i in t) and bone(t[0]) == "canopy_gone"]
		self.assertTrue(region)
		edges = collections.Counter()
		for t in region:
			for k in range(3):
				edges[(tuple(round(v, 6) for v in positions[t[k]]), tuple(round(v, 6) for v in positions[t[(k + 1) % 3]]))] += 1
		self.assertTrue(all(edges[(b, a)] == n for (a, b), n in edges.items()), "closed solids")
		# at the crown (the bow FS 350 WL 210, the skin 0.2 in above it, the
		# band's edge FS 353 WL 210): the seal from 0.04 to 0.12 in aft of the
		# bow, from 0.1 in under the skin's inside to 1.25 in deep; the wall behind it to
		# 0.27 in aft, 1.55 in deep; the lip at the edge, 0.12 in thick and 0.5
		# in deep square to the skin; all riding the canopy
		for point, finish in (((350.04, 210.077333, 0), cap), ((350.12, 210.072, 0), cap), ((350.04, 208.947333, 0), cap), ((350.12, 208.942, 0), cap),
				((350.12, 208.642, 0), black), ((350.27, 208.632, 0), black), ((350.27, 210.162, 0), black),
				((352.878935, 209.988027, 0), black), ((352.847006, 209.50909, 0), black), ((352.96674, 209.501107, 0), black), ((352.99867, 209.980044, 0), black)):
			found = self.near(positions, seat(*point))
			self.assertTrue(found, f"the frame at {point}")
			self.assertIn(finish, colours(found), f"the frame's finish at {point}")
			self.assertEqual({bone(k) for k in found}, {"canopy_gone"}, f"the frame at {point} rides the canopy")
		# its feet stand on the sill at WL 200.5 at the bow, the seal's inner
		# edge leaning down the leg's slope (at most 1 in 5) from there
		for side in (-1, 1):
			seal = [positions[i] for t in region for i in t if fs(positions[i]) < 350.13 and bl(positions[i]) * side > 7 and cap in colours([i])]
			self.assertTrue(200.25 <= min(wl(p) for p in seal) <= 200.5, f"the seal's foot, side {side}")
		key = lambda k: tuple(round(v, 6) for v in positions[k])
		parent = {}
		def root(k):
			while parent.setdefault(k, k) != k:
				k = parent[k]
			return k
		for t in region:
			for i in t[1:]:
				parent[root(key(i))] = root(key(t[0]))
		groups = collections.defaultdict(set)
		for t in region:
			groups[root(key(t[0]))].update(t)
		pieces = [list({key(k): positions[k] for k in found}.values()) + [colours(found)] for found in groups.values()]
		# the web at the left foot: its bars in the wall's plane, 3 in deep
		# from the skin at the foot, leaving three holes: the foot, the
		# inner edge and two posts across
		web = [p[:-1] for p in pieces if p[-1] == {black} and all(350.1 < fs(q) < 350.3 and -10.6 < bl(q) < -6 and 199.5 < wl(q) < 206.5 for q in p[:-1])]
		self.assertEqual(len(web), 4, "the left foot's web's bars")
		self.assertTrue(-7.25 < max(bl(q) for p in web for q in p) < -6.85, "the web 3 in deep from the skin at the foot")
		# the cable: from the right foot over the crown, its middle there 0.3
		# of the band's width aft of the bow and 0.6 in inside the skin, 0.25
		# in round, to BL -3; a lead 0.125 in round ending on each target
		cable = [q for p in pieces if p[-1] == {red} for q in p[:-1]]
		crown = [q for q in cable if abs(bl(q)) < 0.01]
		self.assertTrue(crown, "the cable over the crown")
		for q in crown:
			self.assertAlmostEqual(math.dist((fs(q), wl(q)), (350.860089, 209.541329)), 0.25, 3, "the cable round its middle at the crown")
		self.assertTrue(-3.3 < min(bl(q) for q in cable) < -2.9, "the cable ends at BL -3")
		self.assertGreater(max(bl(q) for q in cable), 9, "the cable starts at the right foot")
		for target in ((351.8, 209.9, 2.0), (351.8, 209.9, -3.0)):
			self.assertTrue(any(abs(math.dist((fs(q), wl(q), bl(q)), target) - 0.125) < 0.005 for q in cable), f"a lead ends on {target}")
		# the clamps: a collar round the bundle and a tab out to the skin
		# each, 5 in apart along it
		clamps = [p[:-1] for p in pieces if p[-1] == {grey}]
		collars = [p for p in clamps if len(p) > 8]
		self.assertGreaterEqual(len(collars), 3, "the clamps")
		self.assertEqual(len(clamps), 2 * len(collars), "a tab to each collar")
		middles = sorted(([sum(q[j] for q in p) / len(p) for j in range(3)] for p in collars), key=lambda m: -m[2])
		for a, b in zip(middles, middles[1:]):
			self.assertTrue(4.8 < math.dist(a, b) / INCH < 5.0, "the clamps' pitch")

	def test_the_canopys_side_frames_are_holed_boxes_along_the_sills_carrying_the_seal_camera_box_rocket_and_cable(self):
		import numpy
		primitive = self.document["meshes"][self.nodes["panels"]["mesh"]]["primitives"][0]
		positions, triangles, uvs, _ = self.mesh("panels")
		owners = accessor(self.document, self.binary, primitive["attributes"]["JOINTS_0"])
		weights = accessor(self.document, self.binary, primitive["attributes"]["WEIGHTS_0"])
		scale = {5121: 255, 5123: 65535}[self.document["accessors"][primitive["attributes"]["JOINTS_0"]]["componentType"]]
		skin = self.document["skins"][0]["joints"]
		def bone(k):
			return self.document["nodes"][skin[round(owners[k][max(range(4), key=lambda j: weights[k][j])] * scale)]]["name"]
		image = self.atlas()
		def colours(found):
			return {image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))) for k in found}
		black, cap, red, grey, knob = (40, 41, 42), (200, 201, 202), (200, 30, 30), (130, 135, 140), (90, 200, 90)
		fs, wl, bl = (lambda p: 456 - p[0] / INCH), (lambda p: p[1] / INCH + 105), (lambda p: p[2] / INCH)
		inside = lambda p: 359.5 < fs(p) < 372.5 and 199 < wl(p) < 208 and 8 < abs(bl(p)) < 11.5
		found = [k for k, p in enumerate(positions) if inside(p)]
		self.assertGreater(len(found), 500)
		self.assertEqual({bone(k) for k in found}, {"canopy_gone"}, "the frames ride the canopy")
		mirrored = lambda point, side: (point[0], point[1], side * point[2])
		for side in (1, -1):
			# the web's foot 1 in inboard of the outer wall's at the frames' start, the seal's lowest point 0.3 in under
			# the foot, 0.5 in inboard of the outer wall, and the camera's foot on the top, from 0.1 to 1.1 in inboard
			for point, finish in (((360, 200.5, 9.5), black), ((360, 200.2, 10.0), cap), ((361, 203.333333, 10.233333), black), ((361, 203.333333, 9.233333), black)):
				near = self.near(positions, seat(*mirrored(point, side)), 2e-5)
				self.assertTrue(near, (point, side))
				self.assertIn(finish, colours(near), (point, side))
			# the top of each hole's rim, 0.3 in over its middle, 0.65 in under the web's top edge, and 1.75 in under it
			# where a second row runs (FS 364-367)
			for point in ((361.0, 202.817945, 9.346557), (362.4, 203.051499, 9.372361), (363.8, 203.285041, 9.39787), (365.2, 203.518572, 9.423134),
					(365.2, 202.424559, 9.537745), (366.6, 203.75209, 9.448192), (366.6, 202.658658, 9.568222), (368.0, 203.985597, 9.473075),
					(369.4, 204.219093, 9.497808), (370.8, 204.452579, 9.522412)):
				self.assertTrue(self.near(positions, seat(*mirrored(point, side)), 2e-5), ("a hole's rim", point, side))
			# no rim where no second row runs: under the first hole and under the hole aft of the row's end
			for point in ((361.0, 201.721964, 9.440498), (368.0, 202.892711, 9.597976)):
				self.assertFalse(self.near(positions, seat(*mirrored(point, side)), 2e-3), ("no hole", point, side))
			# the rocket: a cylinder 0.5 in round on its axis 1 in up the web, standing 0.1 in off it, from FS 368.5 to 371.5
			a, b = (numpy.array(seat(*mirrored(p, side))) for p in ((368.52768, 201.778591, 9.143762), (371.527852, 201.897946, 9.261484)))
			length = numpy.linalg.norm(b - a)
			axis = (b - a) / length
			rocket = [positions[k] for k in found if bl(positions[k]) * side > 0 and red in colours([k])]
			self.assertTrue(rocket, side)
			for p in rocket:
				v = numpy.array(p) - a
				self.assertAlmostEqual(numpy.linalg.norm(v - axis * v.dot(axis)) / INCH, 0.5, 3)
				self.assertTrue(-1e-6 < v.dot(axis) < length + 1e-6)
			# the lamp on the right box alone
			lamp = [k for k in found if 365.9 < fs(positions[k]) < 368.1 and bl(positions[k]) * side > 0 and knob in colours([k])]
			self.assertEqual(bool(lamp), side > 0, side)
			# the cable bundle lying on the top aft of FS 369 (WL 204.5 there, rising aft)
			cable = [positions[k] for k in found if bl(positions[k]) * side > 0 and knob in colours([k]) and fs(positions[k]) > 368.9]
			self.assertTrue(cable, side)
			self.assertTrue(204.5 < min(wl(p) for p in cable) < 204.6, side)

	def test_the_canopys_fittings_move_as_the_canopy_does_and_leave_with_it(self):
		import numpy
		facts = json.loads((HERE / "facts.json").read_text())["layout"]["motion"]["canopy"]["value"]
		joints = self.points["joints"]
		slide, frame, gone = joints["canopy_slide"], joints["canopy_frame"], joints["canopy_gone"]
		self.assertEqual((slide["drive"], frame["drive"], gone["drive"]), ("cockpit.canopy", "cockpit.canopy", "cockpit.canopy_gone"))
		self.assertEqual((frame["parent"], gone["parent"], joints["chart_light_pan"]["parent"], joints["chart_light_tilt"]["parent"]), ("canopy_slide", "canopy_frame", "canopy_gone", "chart_light_pan"))
		self.close(self.nodes["canopy_slide"]["translation"], seat(facts["hinge"][0], facts["hinge"][1], 0), 4, "hinge")
		# slid its full stroke by the unlatch share, then swung up to its open angle, its front rising
		self.assertAlmostEqual(dict(slide["keys"])[facts["unlatch"]], math.hypot(facts["slide"], facts["rise"]) * INCH, 5)
		self.assertAlmostEqual(dict(frame["keys"])[1], math.radians(facts["open"]), 5)
		front = turned([1, 0, 0], frame["axis"], dict(frame["keys"])[1])
		self.assertGreater(front[1], 0, "the canopy's front rises as it opens")
		self.assertAlmostEqual(dict(gone["keys"])[1], 50, 5)
		positions = self.mesh("panels")[0]
		self.assertTrue(self.near(positions, seat(237.2, 156.6, 0), 3 * INCH), "the top mirror")
		# each mirror set as a pilot sets his, as the engine sets its live glass
		# (mirror_setting): it sends the design eye's sight line to its middle
		# on dead aft 13 deg up (the centre one) or level 20 deg out to its own
		# side, so the engine turns that glass by nothing and it lies on this one
		eye = numpy.array(self.points["cockpit"]["eye"], float)
		up, out = math.radians(13), math.radians(20)
		for centre, mirror in zip([[237.2, 156.6, 0], [237.6, 152.4, -9]], self.points["cockpit"]["mirrors"]):
			toward = numpy.array([-math.cos(up), math.sin(up), 0] if abs(centre[2]) < 5.9 else [-math.cos(out), 0, math.copysign(math.sin(out), centre[2])])
			sight = eye - numpy.array(seat(*centre))
			wanted = sight / numpy.linalg.norm(sight) + toward
			self.close(mirror["normal"], list(wanted / numpy.linalg.norm(wanted)), 4, f"the mirror at {centre}")
		# each its own size, the side one turned 18 deg in its own plane, its
		# top toward the centreline (+z on the left), which leaves its setting
		self.close([v for m in self.points["cockpit"]["mirrors"] for v in m["size"]], [5.6 * INCH, 1.4 * INCH, 1.0 * INCH, 6.0 * INCH], 5, "the mirrors' sizes")
		# each glass's outline, which the engine lays its live glass on: the
		# top one's corners rounded 0.3 in, the side one's ends half round
		for mirror, corner in zip(self.points["cockpit"]["mirrors"], (0.3, 0.5)):
			outline, (w, h) = numpy.array(mirror["outline"]), mirror["size"]
			self.close(list(outline.max(0)), [w / 2, h / 2], 5, "the outline's reach")
			self.close(list(outline.min(0)), [-w / 2, -h / 2], 5, "the outline's reach")
			self.assertGreater(min(numpy.linalg.norm(outline - numpy.roll(outline, 1, 0), axis=1)), 1e-5, "no point repeated round the outline")
			r, corners = corner * INCH, numpy.array([[w / 2 - corner * INCH, h / 2 - corner * INCH]])
			rounded = outline[(numpy.abs(outline[:, 0]) > corners[0, 0] + 1e-6) & (numpy.abs(outline[:, 1]) > corners[0, 1] + 1e-6)]
			self.assertGreater(len(rounded), 4, "points on the rounded corners")
			for x, y in rounded:
				self.assertAlmostEqual(math.hypot(abs(x) - corners[0, 0], abs(y) - corners[0, 1]), r, delta=1e-5)   # each written to 10 um
		side = self.points["cockpit"]["mirrors"][1]
		face = numpy.array(side["normal"])
		level = numpy.cross([0, 1, 0], face)
		square = numpy.cross(face, level / numpy.linalg.norm(level))
		self.assertAlmostEqual(math.degrees(math.acos(min(1.0, float(numpy.dot(square, side["up"]))))), 18, 2)
		self.assertGreater(side["up"][2], 0, "the side mirror's top turned inboard")
		self.close(list(numpy.cross(side["right"], side["up"])), list(face), 4, "the side mirror's axes right-handed about its face")
		# each on its links to the bow, the top one on its arms and a block
		# from the middle of its back to its mount
		for end in ([236.0, 157.7, -2.1], [236.0, 157.7, 2.1], [236.7, 149.7, -11.7], [236.4, 152.0, -11.0], [236.1, 154.3, -10.1]):
			self.assertTrue(self.near(positions, seat(*end), 0.2 * INCH), f"a link to {end}")
		block = [math.dist(p, seat(236.0, 158.0, 0)) for p in positions]
		self.assertAlmostEqual(min(block), math.hypot(0.4, 0.2) * INCH, 5)   # the block's end square on its mount, 0.8 in across and 0.4 thick
		# a hand-hold either side: a loop of 0.3 in bar standing aft of the bow
		# between two eyelet lugs on bosses, straight over its grip, its bends
		# round, every point below given along the lugs' line and aft of it
		for side in (-1, 1):
			first, along = numpy.array([237.0, 157.0, side * 4.0]), numpy.array([0, -0.8, side * 0.6])
			place = lambda a, o, lift=0.0: numpy.array(seat(*(first + along * a + numpy.array([o, 0, 0]) + numpy.array([0, 0.6, side * 0.8]) * lift)))
			gap = lambda *p: float(numpy.linalg.norm(positions - place(*p), axis=1).min()) / INCH
			for lug in (0.0, 5.0):
				# a ring 0.3 in out round a hole 0.12 in out, 0.14 in thick; its boss 0.5 in on forward of it
				self.assertAlmostEqual(gap(lug, 0.0, 0.12), 0.0, 3)
				self.assertAlmostEqual(gap(lug, 0.0, 0.3), 0.0, 3)
				self.assertAlmostEqual(gap(lug, -0.14, 0.3), 0.0, 3)
				aft, off = place(lug, 1) - place(lug, 0), positions - place(lug, 0)
				stands = off @ aft / INCH ** 2
				across = numpy.linalg.norm(off - numpy.outer(stands, aft), axis=1) / INCH
				for end in (-0.64, -0.14):
					self.assertGreaterEqual(int(((abs(stands - end) < 0.003) & (abs(across - 0.16) < 0.003)).sum()), 12, f"the boss's end ring {end} aft of its lug's face")
				self.assertEqual(bool(((abs(stands - 0.1) < 0.01) & (across < 0.2)).any()), side == 1, "a bolt's head on the right side's lugs, the left's open")
			# the bar's rings about its line: the grip straight 1.5 in aft from 1.2 to 3.11 in along, the first corner
			# rounded to 0.6 in and the second to 0.9 (each bend's ends and its middle), each end inside its tab
			for a, o in ((0.8135, 1.3623), (1.196, 1.5), (3.106, 1.5), (3.539, 1.389)):
				self.assertAlmostEqual(gap(a, o), 0.15, delta=0.003, msg=f"the bar's ring {a} along, {o} aft")
			for a, corner in ((0.4, 0.7), (4.6, 3.6)):
				off = (positions - place(a, -0.07)) / INCH
				on = off @ (place(corner, 1.5) - place(a, -0.07)) / math.dist(place(corner, 1.5), place(a, -0.07))
				self.assertGreaterEqual(int(((abs(numpy.linalg.norm(off, axis=1) - 0.15) < 0.003) & (abs(on) < 0.003)).sum()), 12, f"the bar's end ring {a} along, in its tab")
			self.assertGreater(gap(2.1, 0.3), 0.9, "open under the grip")
		# all it carries on its bow in the finish it names, none left in the plain black
		image, uvs, bones = self.atlas(), self.mesh("panels")[2], self.bones()
		worn = lambda found: {image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))) for k in found}
		carried = [k for k, p in enumerate(positions) if bones[k] in ("canopy_gone", "chart_light_pan", "chart_light_tilt") and 230 < 456 - p[0] / INCH < 245]
		self.assertNotIn((40, 41, 42), worn(carried), "a fitting on the bow in black")
		for name, point, within in (("a mirror's link", (236.7, 149.7, -11.7), 0.2), ("the mirror's block", (236.0, 158.0, 0), 0.5), ("the lights' arm", (237.6, 151.6, 11.5), 0.2), ("the lights' box", (237.6, 151.2, 9.8), 0.7),
				("the chart light's arm", (237.8, 155.6, 12.0), 0.2), ("the chart light", (237.8, 154, 10.5), 0.5), ("the left hand-hold", (237.0, 157.0, 4.0), 0.35), ("the right hand-hold", (237.0, 153.0, -7.0), 0.35)):
			self.assertIn((200, 30, 30), worn(self.near(positions, seat(*point), within * INCH)), f"{name}'s finish")
		self.assertIn("chart_light_pan", self.points["cockpit"]["grips"])
		self.assertIn("chart_light_tilt", self.points["cockpit"]["grips"])
		self.assertAlmostEqual(dict(joints["chart_light_tilt"]["keys"])[1], math.radians(40), 5)   # tilting 40 deg either way
		# the chart light and the lights' box each reach their mount on the bow by an arm
		self.assertTrue(self.near(positions, seat(237.8, 155.6, 12.0), 0.25 * INCH), "the chart light's arm")
		self.assertTrue(self.near(positions, seat(237.6, 151.6, 11.5), 0.2 * INCH), "the lights' arm")
		lock = self.points["cockpit"]["lamps"]["trial_lock"]
		self.assertEqual((lock["joint"], lock["colour"]), ("canopy_gone", "green"))   # the LOCK light rides the canopy
		self.assertTrue(joints["chart_light_pan"].get("smooth") and joints["chart_light_tilt"].get("smooth"))

	def test_a_knob_pulls_or_pushes_carrying_its_centre_button_inner_knob_crank_and_paddle(self):
		joints, nodes = self.points["joints"], self.nodes
		normal = [-8 / math.hypot(4, 8), 4 / math.hypot(4, 8), 0]
		pull, push = joints["pull_knob_out"], joints["push_knob_in"]
		self.assertEqual((pull["motion"], pull["positions"], joints["pull_knob"]["parent"]), ("slide", 2, "pull_knob_out"))
		self.close(pull["axis"], normal, 5)
		self.assertAlmostEqual(dict(pull["keys"])[1], 0.25 * INCH, 6)   # out toward the pilot
		self.assertTrue(push.get("momentary"))
		self.assertAlmostEqual(dict(push["keys"])[1], -0.1 * INCH, 6)   # in, springing back
		self.assertEqual(joints["push_knob"]["parent"], "push_knob_in")
		button, inner = joints["push_knob_button"], joints["push_knob_inner"]
		self.assertEqual((button["parent"], button["motion"], bool(button.get("momentary"))), ("push_knob", "slide", True))
		self.close(nodes["push_knob_button"]["translation"], [n * 0.4 * INCH for n in normal], 5, "the button on the cap")
		self.assertEqual((inner["parent"], inner["motion"], bool(inner.get("smooth"))), ("push_knob_in", "rotate", True))
		self.close(inner["axis"], normal, 5)
		crank = joints["crank_knob_handle"]
		self.assertEqual((crank["motion"], crank["parent"], crank["keys"]), ("show", "crank_knob", [[0, 0], [1, 1]]))
		positions = self.mesh("panels")[0]
		self.assertTrue(self.near(positions, deep(5.2, -0.5, 0.63), 2e-4), "the paddle's far end up the face")

	def test_a_part_on_a_dials_case_stands_on_its_flange(self):
		# a knob wholly within the dial's 1.2 in flange stands on the flange's face, 0.3 in proud of the panel (#337)
		self.close(self.nodes["case_knob"]["translation"], on(5.4, 6.9, 0.3), 5, "on the case")
		self.close(self.nodes["trial_dimmer"]["translation"], on(5, 4), 5, "a knob off the case on the panel")

	def test_an_outer_knobs_grip_lies_on_its_ring_where_the_eye_sees_it_riding_its_mount(self):
		# round an inner knob or a button in a collar the cap's middle is another part's: the grip sits on the ring
		# between them, on the eye's side, or the far side for a knob down in a well, riding the knob's mount so the
		# knob's turn does not carry it behind the inner part (#337)
		grips, nodes = self.points["cockpit"]["grips"], self.nodes
		normal = [-8 / math.hypot(4, 8), 4 / math.hypot(4, 8), 0]
		eye = self.points["cockpit"]["eye"]
		for name, on_, mount, height, ring, side in (("push_knob", "push_knob_in", "push_knob_in", 0.4, (0.15 + 0.3) / 2, 1),
				("well_knob", "fixed", "well_knob", 0.2 + 0.2, (0.25 + 0.4) / 2, -1)):
			grip = grips[name]
			self.assertEqual(grip.get("on"), on_, name)
			hinge = nodes[mount]["translation"]
			centre = [g - (h if on_ == "fixed" else 0) for g, h in zip(grip["centre"], hinge)]
			out = dot(centre, normal)
			radial = [c - n * out for c, n in zip(centre, normal)]
			self.assertAlmostEqual(out, height * INCH, 4, name)   # to 0.1 mm: the points file rounds to 0.01 mm
			self.assertAlmostEqual(math.hypot(*radial), ring * INCH, 4, name)
			self.assertGreater(side * dot(radial, [e - h for e, h in zip(eye, hinge)]), 0, name)
		self.assertNotIn("on", grips["push_knob_inner"])

	def test_a_framed_guard_is_four_bars_open_in_its_middle(self):
		positions = self.mesh("panels")[0]
		self.assertEqual(self.points["joints"]["frame_guard"]["positions"], 2)
		for point in (deep(0.5, 3, 0.3), deep(0.6, 3.1, 0.3), deep(1.5, 3.9, 0.3), deep(1.5, 4, 0.3)):
			self.assertTrue(self.near(positions, point, 2e-4), point)   # the frame's outer and inner corners
		self.assertFalse(self.near(positions, deep(1, 3.5, 0.3), 0.3 * INCH), "nothing over the guarded part")
		# its grip on its free end's corner over a side bar, as far as the frame goes from the switch's bat standing
		# through it: a quarter of the way out, the generator tie switch's bat hid its guard's grip from the seat's whole
		# travel once that panel lay on the wall (2026-12-20)
		grip = self.points["cockpit"]["grips"]["frame_guard"]["centre"]
		self.close(grip, [a - b for a, b in zip(deep(1 + 0.9 / 2, 3.95, 0.3), deep(1, 3, 0.15))], 5)

	def test_a_pull_handle_twists_and_a_lever_twists_pulls_and_carries_its_button(self):
		joints, nodes = self.points["joints"], self.nodes
		normal = [-8 / math.hypot(4, 8), 4 / math.hypot(4, 8), 0]
		turn = joints["twist_pull_turn"]
		self.assertEqual((turn["parent"], turn["motion"], turn["positions"]), ("twist_pull", "rotate", 3))
		self.close(turn["axis"], normal, 5)
		self.close([k[1] for k in turn["keys"]], [0, math.pi / 2, math.radians(135)], 6, "anticlockwise as the pilot sees it")
		twist, pulled, button = joints["gear_trial_twist"], joints["gear_trial_pull"], joints["gear_trial_button"]
		self.assertEqual((twist["parent"], pulled["parent"], button["parent"]), ("gear_trial", "gear_trial_twist", "gear_trial_pull"))
		self.close(twist["axis"], [-n for n in normal], 5, "clockwise seen down the shaft from its grip")
		self.close(pulled["axis"], normal, 5)
		self.assertAlmostEqual(dict(pulled["keys"])[1], 1.5 * INCH, 6)
		self.assertTrue(button.get("momentary"))
		self.close(nodes["gear_trial_button"]["translation"], [n * 2.0 * INCH for n in normal], 5, "at the wheel's rim on the shaft's end")
		spring = joints["spring_lever"]
		self.assertTrue(spring.get("momentary"))
		self.assertNotIn("positions", spring)

	def test_louvers_turn_their_slats_and_a_slider_runs_along_its_slot(self):
		joints = self.points["joints"]
		down = [-4 / math.hypot(4, 8), -8 / math.hypot(4, 8), 0]
		upright, level = joints["upright_louver"], joints["level_louver"]
		self.close(upright["axis"], down, 5, "upright slats turn about the face's down")
		self.close(level["axis"], [0, 0, 1], 5, "level slats turn about its across")
		self.assertTrue(upright.get("smooth") and level.get("smooth"))
		self.close([k[1] for k in upright["keys"]], [-math.radians(30), math.radians(30)], 6)
		positions = self.mesh("panels")[0]
		self.assertTrue(self.near(positions, deep(3.225, 6.95, 0.3), 2e-4), "the right slat's top outer corner")
		slider = joints["slot_slider"]
		self.close(slider["axis"], [0, 0, 1], 5)
		self.close([k[1] for k in slider["keys"]], [-1 * INCH, 1 * INCH], 6, "a 2 in slot either way of its middle")
		self.close(self.nodes["slot_slider"]["translation"], deep(2, 8.5), 5)
		stowed = joints["stowed_block"]
		self.assertEqual((stowed["motion"], stowed["keys"]), ("show", [[0, 1], [1, 0]]))
		swing = joints["swing_strip"]
		self.assertTrue(swing.get("smooth"))
		self.close(swing["axis"], [-8 / math.hypot(4, 8), 4 / math.hypot(4, 8), 0], 5)
		self.close(self.nodes["swing_strip"]["translation"], deep(0.5, 5), 5, "about the strip's foot")

	def test_a_well_opens_the_plate_down_to_its_floor_where_a_sunk_knob_stands_with_its_rim(self):
		positions, triangles = self.mesh("panels")[:2]
		for out in (0, -0.3, -0.6):
			self.assertTrue(self.near(positions, deep(5.5, 2.3, out), 2e-4), f"the well's side at {out} in")   # the plate's hole and the wall below it
		back, floor = set(self.near(positions, deep(5.505, 2.3, -0.28), 2e-4)), set(self.near(positions, deep(5.505, 2.3, -0.6), 2e-4))
		self.assertTrue(any(set(tri) & back and set(tri) & floor for tri in triangles), "a wall face from the plate's back down to the floor")
		# a closed shell of its own, none of its corners the plate's: welded to it at the hole's edge, the exterior's
		# build turned the floor's face down
		key = [tuple(round(v / INCH, 3) for v in p) for p in positions]
		start = {key[i] for i in self.near(positions, deep(5, 2.3, -0.6), 2e-4)}
		cup, grown = set(), True
		reach = [t for t in triangles if all(math.dist(positions[i], deep(5, 2.3, -0.4)) < 1.2 * INCH for i in t)]
		while grown:
			more = [t for t in reach if t not in cup and any(key[i] in start for i in t)]
			grown = bool(more)
			cup |= set(more)
			start |= {key[i] for t in more for i in t}
		edges = collections.Counter(e for t in cup for e in ((key[t[0]], key[t[1]]), (key[t[1]], key[t[2]]), (key[t[2]], key[t[0]])))
		self.assertGreater(len(cup), 100)
		self.assertTrue(all(n == 1 and edges[(b, a)] == 1 for (a, b), n in edges.items()), "the well's cup closed, apart from the plate")
		self.close(self.nodes["well_knob"]["translation"], deep(5, 2.3, -0.6), 5, "the knob on the well's floor")
		self.close(self.nodes["well_button"]["translation"], deep(5, 2.3, -0.6), 5, "the button on the well's floor")
		self.assertTrue(self.near(positions, deep(5.25, 2.3, -0.2), 2e-4), "the rim's inner top edge")
		self.assertTrue(self.near(positions, deep(5.4, 2.3, -0.2), 2e-4), "the rim's outer top edge")
		self.close(self.legend("WELL")["at"], deep(3, 8.0, 0.01), 5, "the module's legend on its face, not a sunk part's")

	def test_an_oblong_well_opens_the_plate_round_its_floor_with_a_screw_head_at_either_end(self):
		# the oblong's straight sides' ends (its corners rounded to half its height) at the face and on the floor
		# 0.1 in down, the floor 0.02 in thick, and each screw head's rim on the floor and 0.03 in proud of it
		positions, _, _, _ = self.mesh("panels")
		for across in (0.9, 1.7):
			for down in (4.8, 5.2):
				for out in (0, -0.1, -0.12):
					self.assertTrue(self.near(positions, deep(across, down, out), 2e-4), (across, down, out))
		for across in (0.85, 1.75):
			for out in (-0.1, -0.07):
				self.assertTrue(self.near(positions, deep(across + 0.07, 5.0, out), 2e-4), (across, out))

	def test_a_banded_levers_shaft_is_striped_in_its_finish_and_black(self):
		positions, _, uvs, _ = self.mesh("panels")
		image = self.atlas()
		foot = deep(3, 7.6)
		normal = [-8 / math.hypot(4, 8), 4 / math.hypot(4, 8), 0]
		def ring(out):
			# the colours of the shaft's vertices out inches from its foot, on its surface
			found = set()
			for k, p in enumerate(positions):
				d = [a - b for a, b in zip(p, foot)]
				along = dot(d, normal) / INCH
				radial = math.dist(d, [n * along * INCH for n in normal]) / INCH
				if abs(along - out) < 1e-3 and abs(radial - 0.12) < 1e-3:
					u, v = uvs[k]
					found.add(image.getpixel((int(u * image.width), int(v * image.height)))[:3])
			return found
		self.assertEqual(ring(0.0), {(200, 30, 30)}, "its foot in its finish")
		self.assertEqual(ring(1.0), {(40, 41, 42)}, "its fourth band black")
		self.assertEqual(ring(0.5), {(200, 30, 30), (40, 41, 42)}, "a band's end meeting the next's")

	def test_grip_switches_rock_both_ways_squeeze_slew_and_lift(self):
		joints = self.points["joints"]
		g = [b - a for a, b in zip(seat(258, 112, 20), seat(257, 118, 20))]
		g = [v / math.hypot(*g) for v in g]
		normal = [0, 0, -1]   # the stick's left side
		right = cross(g, normal)
		along, across = joints["trial_hat_along"], joints["trial_hat_across"]
		self.assertEqual((along["parent"], across["parent"]), ("stick_roll", "trial_hat_along"))
		self.assertTrue(along.get("momentary") and across.get("momentary"))
		self.assertGreater(dot(turned(normal, along["axis"], dict(along["keys"])[-1]), g), 0.1, "drive -1 tips the cap up the grip")
		self.assertLess(dot(turned(normal, across["axis"], dict(across["keys"])[-1]), right), -0.1, "drive -1 tips the cap left on its face")
		self.assertAlmostEqual(dict(along["keys"])[0], 0, 9)
		ahead = [1 - g[0] * g[0], -g[0] * g[1], 0]
		ahead = [a / math.hypot(*ahead) for a in ahead]
		paddle = joints["trial_paddle"]
		self.assertTrue(paddle.get("momentary"))
		self.assertLess(dot(turned([-v for v in g], paddle["axis"], dict(paddle["keys"])[1]), ahead), -0.05, "squeezed, its face swings into the grip")
		slew = [joints[n] for n in ("trial_slew_along", "trial_slew_across", "trial_slew_press")]
		self.assertEqual([j["parent"] for j in slew], ["throttle_trial", "trial_slew_along", "trial_slew_across"])
		self.assertTrue(slew[0].get("smooth") and slew[1].get("smooth") and slew[2].get("momentary"))
		lift = joints["trial_lift"]
		self.assertEqual((lift["parent"], lift["positions"]), ("throttle_trial", 2))
		self.assertGreater(dot(turned([0, -1, 0], lift["axis"], dict(lift["keys"])[1]), [1, 0, 0]), 0.1, "raised, the lift swings out of the grip's front")

	def test_the_seats_bucket_carries_its_handles_and_its_small_controls_ride_theirs(self):
		joints = self.points["joints"]
		bucket = joints["seat_bucket"]
		self.assertEqual((bucket["motion"], bool(bucket.get("flown"))), ("slide", True))
		self.close(bucket["axis"], [0, 1, 0], 5)
		self.close([k[1] for k in bucket["keys"]], [-3 * INCH, 3 * INCH], 6, "6 in of travel about the built height")
		for name in ("seat_ejection", "seat_oxygen", "seat_safety", "seat_override", "seat_harness", "seat_backrest_handle", "seat_height", "seat_snubber_left", "seat_snubber_right", "seat_backrest"):
			self.assertEqual(joints[name]["parent"], "seat_bucket", name)
		self.assertEqual(joints["seat_backrest"]["drive"], joints["seat_backrest_handle"]["drive"])   # the pad follows its handle
		self.assertAlmostEqual(dict(joints["seat_backrest"]["keys"])[2], 1.6 * INCH, 6)
		for name, parent in (("seat_harness_pull", "seat_harness"), ("seat_safety_lock", "seat_safety"), ("seat_override_button", "seat_override"), ("seat_oxygen_reset", "seat_oxygen")):
			self.assertEqual(joints[name]["parent"], parent, name)
			self.assertTrue(joints[name].get("momentary"), name)
		self.assertTrue(joints["seat_height"].get("momentary"))
		# the pointer reaches round the stick and the seat, and every control they carry (#337), and nothing else
		around = set(self.points["cockpit"]["around"])
		self.assertTrue({"stick_pitch", "stick_roll", "trial_trigger", "trial_paddle", "seat_bucket", "seat_height", "seat_safety_lock"} <= around, around)
		self.assertFalse({"trial_key", "trial_toggle", "detent_knob", "frame_guard"} & around)
		# its lever stands up off its plate and rocks fore and aft, clear of the console's wall beside the bucket (#337)
		self.close(self.points["cockpit"]["grips"]["seat_height"]["centre"], [0, 0.5 * INCH, 0], 5, "the lever's tip above its foot")
		self.close(joints["seat_height"]["axis"], [0, 0, 1], 5, "about the lateral axis")
		self.close(joints["seat_snubber_left"]["axis"], [0, 0, 1], 5, "the left tab pulled inboard, to starboard")
		self.close(joints["seat_snubber_right"]["axis"], [0, 0, -1], 5)

	def test_the_pedals_ride_their_reach_and_tip_forward_for_the_brakes(self):
		joints = self.points["joints"]
		reach = joints["pedal_adjust"]
		self.assertEqual((reach["motion"], bool(reach.get("flown"))), ("slide", True))
		self.close(reach["axis"], [1, 0, 0], 5)
		self.assertAlmostEqual(dict(reach["keys"])[1], -4 * INCH, 6)   # aft
		lean = math.radians(25)
		up, face = [math.sin(lean), math.cos(lean), 0], [-math.cos(lean), math.sin(lean), 0]
		for name in ("pedal_left", "pedal_right"):
			self.assertEqual(joints[name]["parent"], "pedal_adjust", name)
			brake = joints[f"{name}_brake"]
			self.assertEqual((brake["parent"], bool(brake.get("flown"))), (name, True))
			self.assertLess(dot(turned(up, brake["axis"], dict(brake["keys"])[1]), face), -0.05, "braking tips the plate's top away from the foot")

	def test_the_pedals_slide_fore_and_aft_with_the_rudder_the_left_forward_for_left_rudder(self):
		for name, side in (("pedal_left", -1), ("pedal_right", 1)):
			joint = self.points["joints"][name]
			self.assertEqual((joint["motion"], joint["drive"]), ("slide", "cockpit.rudder"), name)
			self.assertTrue(joint.get("flown"))
			self.close(joint["axis"], [1, 0, 0], 5, name)
			self.close(self.nodes[name]["translation"], [a - b for a, b in zip(seat(380, 50, side * 5.5), seat(370, 59, 0))], 4, name)   # on the reach adjustment's slide
			left = dict(joint["keys"])[-1]
			self.assertAlmostEqual(left, -side * 3 * INCH, 5, name)   # left rudder: the left pedal forward (+x), the right aft

	def test_the_seat_stands_on_its_cushion_corner_with_its_handles_working(self):
		positions = self.mesh("panels")[0]
		for point in ([416, 97, 6.5], [413, 78, 6.5], [425, 78, -6.5]):
			self.assertTrue(self.near(positions, seat(*point), 2e-4), point)   # the headbox's corners, its front raked back to its top
		self.assertFalse(self.near(positions, seat(413, 97, 6.5), 0.5 * INCH))   # no square front at its top
		# the thigh pads, cushions 3 in thick on the line from FS 400, WL 60 to FS 411, WL 58, their up square to it
		# ((2, 11) over 11.18 in FS and WL): their front and outer edges rolled over on a 1 in round, so each
		# pad's top is drawn in 1 in from its front and its side, its walls rising straight to 1 in below it, and
		# nothing stands at the square corner; the seam on the centreline and the back square
		aft, rise = 2 / math.hypot(2, 11), 11 / math.hypot(2, 11)
		for side in (-1, 1):
			for point in ([400 + rise, 60 - aft, side * 8.5], [400 - aft, 60 - rise, side * 9.5], [411 - aft, 58 - rise, side * 9.5]):
				self.assertTrue(self.near(positions, seat(*point), 2e-4), point)   # the top's corner drawn in, the walls' tops at the front and back
			self.assertFalse(self.near(positions, seat(400, 60, side * 9.5), 0.3 * INCH), "no square corner")
		self.assertTrue(self.near(positions, seat(411, 58, 0), 2e-4), "the seam's back corner square")
		# the headrest pad lies on the raked face, a cushion: where its top's rounding (0.8 in) begins, its front
		# 1.2 in ahead of the face there and its sides 5 in out, the corners between them rounded, and nothing
		# at the square corner its top would have
		top = 93 - 0.8
		face = 413 + 3 * (top - 78) / 19
		for point in ([face - 1.2, top, 4.2], [face - 0.4, top, 5], [face - 1.2, top, -4.2], [face - 0.4, top, -5]):
			self.assertTrue(self.near(positions, seat(*point), 2e-4), point)
		self.assertFalse(self.near(positions, seat(413 + 3 * 15 / 19 - 1.2, 93, 5), 0.3 * INCH))
		# the canopy breakers: at each top corner a plate 0.25 in thick just inside the side, its tip 0.5 in above
		# the top on the raked face (0.03 in behind it), its top edge falling to the top 3 in aft
		def front(wl):
			return 413 + 3 * (wl - 78) / 19 + 0.03
		for side in (-1, 1):
			for across in (6.47, 6.22):
				for point in ([front(97.5), 97.5, side * across], [front(97) + 3, 97, side * across]):
					self.assertTrue(self.near(positions, seat(*point), 2e-4), point)
		joints, grips = self.points["joints"], self.points["cockpit"]["grips"]
		ejection = joints["seat_ejection"]
		bucket = seat(401, 50, 0)   # the bucket's slide: each handle's node lies relative to it
		def riding(point):
			return [a - b for a, b in zip(point, bucket)]
		self.assertEqual((ejection["motion"], ejection["positions"], ejection["parent"]), ("slide", 2, "seat_bucket"))
		self.close(ejection["axis"], [0, 1, 0], 5)
		self.assertAlmostEqual(ejection["keys"][1][1], 1 * INCH, 5)
		self.close(self.nodes["seat_ejection"]["translation"], riding(seat(403, 68 - 7.2, 0)), 4)   # between its legs' feet
		self.close(grips["seat_ejection"]["centre"], [0, 7.2 * INCH, 0], 4)   # its grip the top bar
		for name in ("seat_ejection", "seat_oxygen", "seat_safety", "seat_override"):
			self.assertIn(name, grips)
		self.close(joints["seat_safety"]["axis"], [0, 0, 1], 5)
		for name, pivot, tip in (("seat_safety", (404, 63, 10.3), (406.5, 63.7, 10.3)), ("seat_override", (413, 66.8, 10.2), (405.5, 66.2, 10.2))):
			self.close(self.nodes[name]["translation"], riding(seat(*pivot)), 4, name)
			self.close(grips[name]["centre"], [t - q for t, q in zip(seat(*tip), seat(*pivot))], 4, name)   # each lever's grip its knob at its tip
		# the override handle's button: round, 0.2 in in radius, domed 0.12 in over the bar 0.4 in thick at nine tenths of its length
		dome = [q for q, owner in zip(self.mesh("panels")[0], self.bones()) if owner == "seat_override_button"]
		middle = [f + (t - f) * 0.9 for f, t in zip(seat(413, 66.8, 10.2), seat(405.5, 66.2, 10.2))]
		self.assertAlmostEqual(max(math.hypot(q[0] - middle[0], q[2] - middle[2]) for q in dome) / INCH, 0.2, 2)
		self.assertAlmostEqual((max(q[1] for q in dome) - middle[1]) / INCH, 0.2 + 0.12, 1)   # the bar slopes under it
		self.assertAlmostEqual(grips["seat_override_button"]["radius"], 0.2 * INCH, 4)
		# the handle's loop: its top bar 7.5 in above its legs' ends, banded yellow and black
		loop = [q for q in positions if abs(q[0] - seat(403, 68, 0)[0]) < 0.4 * INCH and abs(q[2]) < 1.8 * INCH and q[1] > seat(0, 60, 0)[1]]
		self.assertAlmostEqual((max(q[1] for q in loop) - min(q[1] for q in loop)) / INCH, 7.5, 0)
		# its bands wind up it, half of it each: along the front of its starboard leg (its middle at BL 1.4) yellow and black
		# take turns every half of the 2 in one turn takes, and across one height both show
		vertices, triangles, uvs, _ = self.mesh("panels")
		def seen(low, high, across):
			out = {}
			for t in triangles:
				q = [sum(vertices[k][a] for k in t) / 3 for a in range(3)]
				if low < (q[1] - seat(0, 68, 0)[1]) / INCH < high and abs(math.hypot(q[0] - seat(403, 68, 0)[0], q[2] - 1.4 * INCH) / INCH - 0.29) < 0.03 and across(q):
					out.setdefault(round((q[1] - seat(0, 68, 0)[1]) / INCH, 1), set()).add(tuple(round(v, 3) for v in uvs[t[0]]))
			return out
		front = seen(-3.8, -1, lambda q: q[0] - seat(403, 68, 0)[0] > 0.27 * INCH)
		ahead = [front[k] for k in sorted(front) if len(front[k]) == 1]
		runs = [k for k, _ in itertools.groupby(ahead, key=lambda c: next(iter(c)))]
		self.assertEqual(len(set(runs)), 2)
		self.assertIn(len(runs), (3, 4), "2.8 in of leg, a turn every 2 in")
		self.assertEqual(len(set.union(*seen(-2.2, -1.8, lambda q: True).values())), 2, "both bands show at one height")
		# and each leg runs down into a bare ferrule 0.36 in round, 0.9 in long about 4.2 in up from its foot, 7.2 in under the bar
		for side in (-1, 1):
			ring = [(q[1] - seat(0, 68, 0)[1]) / INCH for q in vertices if abs(math.hypot(q[0] - seat(403, 68, 0)[0], q[2] - side * 1.4 * INCH) / INCH - 0.36) < 0.002]
			self.assertGreaterEqual(len(ring), 16)
			self.close([min(ring), max(ring)], [-3.45, -2.55], 1, f"side {side}")

	def test_the_headbox_stands_on_its_beams_and_catapult_over_its_mechanisms(self):
		# the back pad leaning 5 in aft over 21.5 in from FS 411, WL 58.5: a line `behind` inches behind its face, square to
		# it, lies behind * hypot(1, lean) aft of it at any waterline
		positions = self.mesh("panels")[0]
		lean = 5 / 21.5
		def face(wl, behind):
			return 411 + lean * (wl - 58.5) + behind * math.hypot(1, lean)
		# each beam's four side corners from WL 50 up to 0.1 in into the headbox's bottom (WL 78), 1.5 in across at BL 4
		for side in (-1, 1):
			for wl in (50, 78.1):
				for behind in (5, 7):
					for across in (3.25, 4.75):
						self.assertTrue(self.near(positions, seat(face(wl, behind), wl, side * across), 2e-4), (side, wl, behind, across))
		# the catapult: a tube of 1 in radius about its axis 6 in behind the face, from WL 50 to 0.5 in into the headbox
		base, top = seat(face(50, 6), 50, 0), seat(face(78.5, 6), 78.5, 0)
		axis = [b - a for a, b in zip(base, top)]
		length = math.sqrt(sum(a * a for a in axis))
		def off(p):
			# how far p lies from the axis's line, and where along it (a share of its length)
			d = [a - b for a, b in zip(p, base)]
			along = sum(a * b for a, b in zip(d, axis)) / length
			return math.sqrt(max(0.0, sum(a * a for a in d) - along * along)), along / length
		ring = [s for s in map(off, positions) if abs(s[0] - 1 * INCH) < 2e-5 and -1e-4 < s[1] < 1 + 1e-4]
		self.assertGreaterEqual(len(ring), 40)
		self.assertAlmostEqual(min(s[1] for s in ring), 0, 3)
		self.assertAlmostEqual(max(s[1] for s in ring), 1, 3)
		# the mechanisms' block: from 5 in behind the face back to FS 424, WL 70 up to 0.1 in into the headbox, 5 in either side
		for side in (-1, 1):
			for point in ([face(70, 5), 70, side * 5], [424, 70, side * 5], [424, 78.1, side * 5], [face(78.1, 5), 78.1, side * 5]):
				self.assertTrue(self.near(positions, seat(*point), 2e-4), point)
		# the box on the deck: its foot's and top's corners, 2.5 in up from WL 60
		for point in ([430, 60, -3], [436, 60, 2], [430, 62.5, 2], [436, 62.5, -3]):
			self.assertTrue(self.near(positions, seat(*point), 2e-4), point)

	def grip_points(self, origin, axes, positions=None):
		# every vertex in a grip's own frame, inches along its axes from its origin
		return [[sum((p[k] - origin[k]) * a[k] for k in range(3)) / INCH for a in axes] for p in positions or self.mesh("panels")[0]]

	def test_the_stick_is_cast_in_its_grips_frame_on_its_fittings(self):
		positions, triangles, uvs, normals = self.mesh("panels")
		point, (normal, front) = stick_frame()
		up, ahead, starboard = normal(0), front(0), (0, 0, 1)
		own = self.grip_points(point(0, 0, 0), (up, ahead, starboard), positions)
		# the column a round post 0.8 in in radius: its skin at that distance off its axis between its foot and its head
		# (its long thin triangles leave few corners between, so the middles of its triangles' edges are read)
		column = [[(a + b) / 2 for a, b in zip(own[i], own[j])] + [i] for t in triangles for i, j in zip(t, t[1:] + t[:1]) if all(math.hypot(*own[k][1:]) < 0.86 and -0.05 < own[k][0] < 4.7 for k in t)]
		column = [q for q in column if 0.3 < q[0] < 3.0 and not (q[1] > 0.3 or q[2] < -0.5)]   # clear of its switches
		self.assertGreaterEqual(len(column), 40, "the column's skin")
		for u, a, s, i in column:
			self.assertAlmostEqual(math.hypot(a, s), 0.8, delta=0.04, msg=f"the column at {u, a, s}")
			self.assertGreater(sum(n * (ahead[k] * own[i][1] + starboard[k] * own[i][2]) for k, n in enumerate(normals[i])), 0, "the grip wound outward")
		# the head's face square to a line leaning 50 deg back, its middle 5 in up and 1 ahead, 1.2 in in radius
		face, across = normal(-50), front(-50)
		plane = self.grip_points(point(5, 1, 0), (face, across, starboard), positions)
		disc = [q for q, bone in zip(plane, self.bones()) if bone == "stick_roll" and abs(q[0]) < 0.03 and math.hypot(q[1], q[2]) < 1.3]
		self.assertGreaterEqual(len(disc), 20, "the head's face")
		self.assertAlmostEqual(max(math.hypot(q[1], q[2]) for q in disc if q[1] > -0.5), 1.19, delta=0.03, msg="the head's face's edge, clear of where it runs into the column")
		self.assertFalse([q for q in plane if 0.13 < q[0] < 1 and math.hypot(q[1], q[2]) < 1.1], "nothing over its switches")
		# the collar turned round the grip's up, 0.9 in in radius from 1.5 to 0.5 in under its foot, and the plate
		# lower still, 1 in square and 1 in thick
		for height in (-1.5, -0.5):
			ring = [q for q in own if abs(q[0] - height) < 1e-3 and abs(math.hypot(q[1], q[2]) - 0.9) < 1e-3]
			self.assertGreaterEqual(len(ring), 16, f"the collar's rim at {height}")
		for height in (-3, -2):
			corners = {(round(a, 2), round(s, 2)) for u, a, s in own if abs(u - height) < 1e-3}
			self.assertTrue({(0.5, 0.5), (0.5, -0.5), (-0.5, 0.5), (-0.5, -0.5)} <= corners, (height, corners))
		# the red release button takes the red swatch
		image = self.atlas()
		button = [t + (f * -0.2 + s * -0.6) * INCH for t, f, s in zip(point(5, 1, 0), across, starboard)]
		near = [i for i, p in enumerate(positions) if math.dist(p, button) < 0.25 * INCH]
		self.assertTrue(near, "the release button")
		self.assertTrue(any(image.getpixel((int(uvs[i][0] * image.width), int(uvs[i][1] * image.height))) == (200, 30, 30) for i in near), "red")

	def test_a_grip_turned_about_its_axis_brings_its_starboard_side_forward(self):
		# the trial grip and what stands on it turned 30 deg about the grip's up: every vertex of the turned build
		# lies where the unturned one's is carried, and none of the head's is left where it was
		stick = json.loads(json.dumps(LAYOUT["stick"]))
		stick.pop("switches")
		def vertices(lean):
			stick["grip"]["lean"] = lean
			layout = Path(tempfile.mkdtemp(prefix="turn")) / "turn.json"
			layout.write_text(json.dumps({"modules": {}, "finishes": LAYOUT["finishes"], "stick": stick}))
			document, binary, _ = build("--layout", str(layout))
			node = next(n for n in document["nodes"] if n["name"] == "panels")
			return accessor(document, binary, document["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"])
		straight, turned = vertices([9.462322, 0]), vertices([9.462322, 0, 30])
		point, (normal, front) = stick_frame()
		axes = (normal(0), front(0), (0, 0, 1))
		turn = math.radians(30)
		def cells(points):
			return {tuple(round(v * 200) for v in q) for q in points}
		own = self.grip_points(point(0, 0, 0), axes, straight)
		carried = [[u, a * math.cos(turn) + s * math.sin(turn), s * math.cos(turn) - a * math.sin(turn)] for u, a, s in own]   # its starboard side forward
		found = self.grip_points(point(0, 0, 0), axes, turned)
		near = {tuple(c + d for c, d in zip(cell, step)) for cell in cells(found) for step in itertools.product((-1, 0, 1), repeat=3)}
		self.assertEqual([q for q in carried if tuple(round(v * 200) for v in q) not in near], [], "each vertex turned with the grip")
		left = [q for q in own if q[0] > 4.6 and tuple(round(v * 200) for v in q) in near]
		self.assertLess(len(left), 0.02 * len([q for q in own if q[0] > 4.6]), "the head not left where it was")

	def test_a_throttle_grip_is_cast_on_its_stem_with_its_switches_on_its_faces(self):
		positions, triangles, uvs, normals = self.mesh("panels")
		def grip(x, y, z):
			# a point in the trial grip's frame: x forward, y to starboard, z up, inches
			return seat(270 - x, 100 + z, 30 + y)
		def frame(p):
			o = seat(270, 100, 30)
			return (p[0] - o[0]) / INCH, (p[2] - o[2]) / INCH, (p[1] - o[1]) / INCH
		# its casting a plate 2 in tall, 3 in long and 2 across, cut off at its forward starboard corner: its flat
		# sides, base and top where they are given, its edges rounded in by no more than 0.1 in
		body = [q for q, bone in zip(map(frame, positions), self.bones()) if bone == "throttle_trial" and -0.05 <= q[0] <= 3.05 and -1.05 <= q[1] <= 1.05 and -0.02 <= q[2] <= 2.05]
		self.assertGreaterEqual(len(body), 200, "the casting's skin")
		for axis, low, high in ((0, 0, 3), (1, -1, 1), (2, 0, 2)):
			self.assertAlmostEqual(min(q[axis] for q in body), low, 1)
			self.assertAlmostEqual(max(q[axis] for q in body), high, 1)
		self.assertLess(max(q[0] + q[1] for q in body), 3.08, "nothing past the plan's cut corner")
		self.assertGreaterEqual(len([q for q in body if abs(q[0] + q[1] - 3) < 0.05 and 0.2 < q[1] < 0.8]), 4, "the cut corner's face")
		# the stem a round post 0.5 in in radius from the base 0.8 in down
		foot = [q for q in map(frame, positions) if abs(q[2] + 0.8) < 1e-4 and math.hypot(q[0] - 1.5, q[1]) < 0.6]
		self.assertGreaterEqual(len(foot), 16, "the stem's foot")
		for x, y, _ in foot:
			self.assertAlmostEqual(math.hypot(x - 1.5, y), 0.5, 4)
		# its faces turn outward: on its port side every normal points to port
		bones = self.bones()
		side = [i for i, p in enumerate(positions) if bones[i] == "throttle_trial" and abs(frame(p)[1] + 1) < 0.02 and 0.2 < frame(p)[0] < 2.8 and 0.2 < frame(p)[2] < 1.8]
		self.assertGreaterEqual(len(side), 4, "its port side")
		flat = [t for t in triangles if all(bones[k] == "throttle_trial" and abs(frame(positions[k])[1] + 1) < 0.02 and -0.05 < frame(positions[k])[0] < 3.05 and -0.05 < frame(positions[k])[2] < 2.05 for k in t)]
		self.assertGreaterEqual(len(flat), 2)
		facing = [cross([q - p for p, q in zip(positions[a], positions[b])], [q - p for p, q in zip(positions[a], positions[c])])[2] / INCH ** 2 / 2 for a, b, c in flat]
		self.assertLessEqual(max(facing), 0, "the grip wound outward")
		self.assertAlmostEqual(sum(facing), -6, delta=0.5, msg="the whole of its 3 by 2 in side")
		# in its finish
		image = self.atlas()
		self.assertTrue(any(image.getpixel((int(uvs[i][0] * image.width), int(uvs[i][1] * image.height))) == (130, 135, 140) for i in side), "grey")
		# the button stands on the inboard face (y 1 at x 1.5), 0.2 in proud, red
		top = [i for i, p in enumerate(positions) if abs(math.hypot(frame(p)[0] - 1.5, frame(p)[2] - 1) - 0.3) < 1e-4 and abs(frame(p)[1] - 1.2) < 0.02]
		self.assertGreaterEqual(len(top), 16, "the button's top rim")
		self.assertTrue(any(image.getpixel((int(uvs[i][0] * image.width), int(uvs[i][1] * image.height))) == (200, 30, 30) for i in top), "red")
		# the block on the forward face (x 3 at y -0.5), 0.1 in proud
		block = [frame(p) for p in positions if abs(frame(p)[0] - 3.1) < 0.02 and abs(frame(p)[1] + 0.5) <= 0.2 + 1e-4 and abs(frame(p)[2] - 1.5) <= 0.1 + 1e-4]
		self.assertGreaterEqual(len(block), 4, "the block's face")

	def test_a_throttle_lever_swings_its_grip_to_each_stop_along_its_slot(self):
		joint = self.points["joints"]["throttle_trial"]
		self.assertEqual((joint["motion"], joint["drive"], joint.get("flown")), ("rotate", "cockpit.throttle_trial", True))
		self.assertNotIn("throttle_trial", self.points["cockpit"]["grips"])   # flown, not clicked
		# pivoted under the stem's foot (FS 268.5, BL 30) at WL 90, turning
		# about the port axis so its grip goes forward
		self.close(self.nodes["throttle_trial"]["translation"], seat(268.5, 90, 30), 4, "pivot")
		self.close(joint["axis"], [0, 0, -1], 5, "axis")
		# upright at rest (OFF) and 9.5 in from the pivot to the level face,
		# the lever crosses the face d in along the slot when turned
		# atan(d / 9.5): IDLE 0.5 in forward of OFF, MIL 1.5 in, MAX 2.5 in
		keys = {value: angle for value, angle in joint["keys"]}
		for value, d in ((-0.1, 0), (0, 0.5), (0.75, 1.5), (1, 2.5)):
			self.assertAlmostEqual(keys[value], math.atan(d / 9.5), 4, f"the lever at {value}")
		self.assertEqual(sorted(keys), [-0.1, 0, 0.75, 1])
		# the grip, its stem and its parts ride the lever's bone, wholly
		primitive = self.document["meshes"][self.nodes["panels"]["mesh"]]["primitives"][0]
		positions = accessor(self.document, self.binary, primitive["attributes"]["POSITION"])
		owners = accessor(self.document, self.binary, primitive["attributes"]["JOINTS_0"])
		weights = accessor(self.document, self.binary, primitive["attributes"]["WEIGHTS_0"])
		scale = {5121: 255, 5123: 65535}[self.document["accessors"][primitive["attributes"]["JOINTS_0"]]["componentType"]]
		skin = self.document["skins"][0]["joints"]
		# the lever's bone and its switches' bones under it
		joints = self.points["joints"]
		def under(name):
			while name in joints:
				if name == "throttle_trial":
					return True
				name = joints[name]["parent"]
			return False
		bones = {i for i, n in enumerate(skin) if under(self.document["nodes"][n]["name"])}
		def rides(k):
			return round(owners[k][max(range(4), key=lambda j: weights[k][j])] * scale) in bones
		grip = [k for k, p in enumerate(positions) if math.dist(p, seat(268.5, 100.5, 30)) < 2.2 * INCH]
		self.assertGreater(len(grip), 24 * 32, "the grip's vertices")
		self.assertTrue(all(rides(k) for k in grip), "the grip rides its lever")
		self.assertTrue(any(rides(k) for k, p in enumerate(positions) if abs(p[1] - seat(0, 99.2, 0)[1]) < 1e-4), "its stem's foot too")
		self.assertFalse(any(rides(k) for k, p in enumerate(positions) if math.dist(p, seat(268.5, 100.5, 30)) > 4 * INCH), "nothing else")
		# its bar, on the lever's bone: up from 1 in below the face through the
		# slot where the lever crosses at OFF (FS 268.5, BL 30), across at WL
		# 99.6 to the bracket (FS 268.3, BL 29.4) and up there to WL 100.6,
		# inside the grip
		def level(wl):
			return [positions[k] for k in range(len(positions)) if rides(k) and abs(positions[k][1] - seat(0, wl, 0)[1]) < 1e-5]
		def within(points, fs, bl, half):
			return points and all(abs(p[0] - seat(fs, 0, 0)[0]) <= (half[0] + 1e-3) * INCH and abs(p[2] - seat(0, 0, bl)[2]) <= (half[1] + 1e-3) * INCH for p in points)
		self.assertTrue(within(level(98.5), 268.5, 30, (0.2, 0.125)), "the bar's foot in the slot below the face")
		self.assertTrue(within(level(100.6), 268.3, 29.4, (0.2, 0.125)), "the bracket's top up in the grip")
		run = level(99.715)   # the run's top, 0.01 in under the uprights' 0.125 in half thickness
		self.assertTrue(run and min(p[2] for p in run) < seat(0, 0, 29.4)[2] and max(p[2] for p in run) > seat(0, 0, 30)[2], "the run across under the grip from the slot to the bracket")

	def blocked(self, start, end):
		# the panels mesh's triangles the segment start-end crosses
		positions, triangles, _, _ = self.mesh("panels")
		d = [b - a for a, b in zip(start, end)]
		out = []
		for tri in triangles:
			a, b, c = (positions[i] for i in tri)
			e1, e2 = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
			p = [d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0]]
			det = sum(e1[k] * p[k] for k in range(3))
			if abs(det) < 1e-15:
				continue
			t0 = [start[k] - a[k] for k in range(3)]
			u = sum(t0[k] * p[k] for k in range(3)) / det
			q = [t0[1] * e1[2] - t0[2] * e1[1], t0[2] * e1[0] - t0[0] * e1[2], t0[0] * e1[1] - t0[1] * e1[0]]
			v = sum(d[k] * q[k] for k in range(3)) / det
			t = sum(e2[k] * q[k] for k in range(3)) / det
			if u >= 0 and v >= 0 and u + v <= 1 and 0 < t < 1:
				out.append(tri)
		return out

	def test_a_backing_is_open_where_a_module_stands_in_it(self):
		# hatch's window, (across, down) in its face: the ray to just in front
		# of its glass (0.5 in behind its face) meets nothing; one through the
		# backing beside the hatch meets its front
		slope = math.hypot(4, 8)
		def hatch(across, down, out):
			top = seat(300.5, 189, -3)
			along, normal = [4 / slope, -8 / slope, 0], [-8 / slope, 4 / slope, 0]
			along = [-along[0], along[1], 0]   # down the face: aft (FS up, x down) and down
			return [top[i] + (across * INCH if i == 2 else 0) + along[i] * down * INCH + normal[i] * out * INCH for i in range(3)]
		for u, v in ((3, 2.5), (1.5, 1.5), (4.5, 3.5)):
			self.assertEqual(self.blocked(hatch(u, v, 2.0), hatch(u, v, -0.495)), [], f"window at {(u, v)}")
		self.assertTrue(self.blocked(hatch(-1.5, 3, 2.0), hatch(-1.5, 3, -0.1)), "the backing beside the hatch")

	def test_a_backing_fills_its_outline_facing_the_pilot_in_its_finish(self):
		positions, triangles, uvs, _ = self.mesh("panels")
		middle = seat(222 - 0.02, 224, 0)   # 0.02 in ahead of its outline, behind its modules' faces
		slope = math.hypot(4, 8)
		normal = [-8 / slope, 4 / slope, 0]   # aft and up, toward the pilot
		front = [t for t in triangles if all(abs(sum((positions[i][j] - middle[j]) * normal[j] for j in range(3))) < 1e-5 for i in t)
			and all(math.dist(positions[i], middle) < 8 * INCH for i in t)]
		self.assertTrue(front, "the backing's front face")
		area = 0.0
		image = self.atlas()
		for a, b, d in front:
			e1 = [positions[b][j] - positions[a][j] for j in range(3)]
			e2 = [positions[d][j] - positions[a][j] for j in range(3)]
			cross = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]]
			self.assertGreater(sum(cross[j] * normal[j] for j in range(3)), 0, "wound to face the pilot")
			area += math.hypot(*cross) / 2
			u, v = uvs[a]
			self.assertEqual(image.getpixel((int(u * image.width), int(v * image.height))), (130, 135, 140))
		self.assertAlmostEqual(area / INCH ** 2, 12 * slope, delta=0.5, msg="fills its 12 in by 8.9 in outline")

	def test_a_surface_given_as_rows_is_ruled_between_each_row_and_the_next(self):
		# the lining's two bands meet on its middle row, which stands out 1 in
		# past the line between the outer rows: a surface ruled only from the
		# first row to the last would miss it
		positions, triangles, _, _ = self.mesh("panels")
		near = lambda p: 299.9 * INCH < 456 * INCH - p[0] < 320.1 * INCH and p[2] < -19.5 * INCH and (109.9 - 105) * INCH < p[1] < (120.1 - 105) * INCH
		lining = [t for t in triangles if all(near(positions[i]) for i in t)]
		self.assertTrue(lining, "the lining")
		for corner in ((300, 110, -20), (320, 110, -20), (300, 115, -21), (320, 115, -21), (300, 120, -20), (320, 120, -20)):
			self.assertLess(min(math.dist(positions[i], seat(*corner)) for t in lining for i in t), 1e-5, f"the lining reaches {corner}")
		# the two bands one closed shell, nothing between them on the row they share
		edges = collections.Counter()
		for t in lining:
			for k in range(3):
				a, b = tuple(round(v, 6) for v in positions[t[k]]), tuple(round(v, 6) for v in positions[t[(k + 1) % 3]])
				edges[(a, b)] += 1
		self.assertTrue(all(edges[(b, a)] == n for (a, b), n in edges.items()), "a closed shell")
		shared = [t for t in lining if all(abs(positions[i][1] - 10 * INCH) < 0.05 * INCH for i in t)]
		self.assertEqual(shared, [], "no edge faces inside it")
		# lent along its first row alone, its back stops half its thickness short there, the ruling's way, and nowhere else
		eye = json.loads((HERE / "facts.json").read_text())["layout"]["eye"]
		eye = (eye["station"], eye["waterline"], 0)
		for corner, along in (((300, 110, -20), (0, 5, -1)), ((300, 115, -21), None), ((300, 120, -20), None)):
			sight = [p - e for p, e in zip(corner, eye)]
			back = [p + 0.1 * s / math.hypot(*sight) + (0.05 * q / math.hypot(*along) if along else 0) for p, s, q in zip(corner, sight, along or (0, 0, 0))]
			self.assertLess(min(math.dist(positions[i], seat(*back)) for t in lining for i in t), 1e-5, f"the back behind {corner}")

	def test_no_piece_lies_on_another_facing_the_same_way(self):
		# two faces in one plane fight for the picture: a backing round the module standing in it, the lining's bands, a
		# shelf's edge along a wall's, a knob on its well's floor, the canopy's side frames, a throttle's arm, a framed
		# guard's bars, a lid's sides at its hinge's ends and the webs at the canopy bow's feet; and a button's collar
		# over the panel, whose floor so stands clear of the panel's face
		import numpy as np
		import check
		positions, triangles, _, _ = self.mesh("panels")
		faces = np.array(positions)[np.array(triangles)] / INCH
		def about(point, reach):
			return faces[(np.abs(faces - np.array(point) / INCH) < reach).all((1, 2))]
		foot, out = np.array(on(5, 1)) / INCH, np.array(on(5, 1, 1.0)) / INCH - np.array(on(5, 1)) / INCH
		some = about(on(5, 1), 0.4)
		facing = np.cross(some[:, 1] - some[:, 0], some[:, 2] - some[:, 0]) @ out > 0
		heights = ((some - foot) @ out).max(1)[facing]
		self.assertGreater((heights < 0.02).sum(), 11, "the collar's floor")
		self.assertGreater(heights.min(), 0.004, "the collar's floor over the panel's face")
		boxes = {"a backing": (seat(302, 186, 0), 7.0), "the lining": (seat(310, 115, -20.5), 10.5), "a shelf along a wall": (seat(335, 113, 22), 5.6), "a knob in its well": (deep(5, 2.3, -0.5), 0.6),
			"the left side frame": (seat(366, 203, -10.3), 6.6), "the right side frame": (seat(366, 203, 10.3), 6.6), "a throttle's arm": (seat(268.4, 99.6, 29.7), 1.2), "a framed guard": (deep(1, 3.5, 0.1), 0.8), "a lid and its hinge": (low(4, 2.8, 0.25), 1.4),
			"the bow's left web": (seat(351.5, 203, -9), 3.6), "the bow's right web": (seat(351.5, 203, 9), 3.6)}
		for name, (point, reach) in boxes.items():
			some = about(point, reach)
			if name == "a knob in its well":   # but for the foot of the button's collar, which only this trial stands inside a knob
				foot = np.array(deep(5, 2.3, -0.6)) / INCH
				some = some[(np.linalg.norm(some - foot, axis=2) > 0.265).any(1) | (np.abs((some - foot) @ (np.array(deep(5, 2.3, 0.4)) / INCH - foot)) > 0.002).any(1)]
			self.assertGreater(len(some), 11, name)
			self.assertLess(check.layered(some), 0.002, name)

	def test_a_surface_without_samples_rules_its_lines_point_by_point(self):
		# each line's points as given, and a ruling from each point of one to
		# the point of the other at its place in order: resampled along each
		# line's own length, the kink at FS 332 and the middle at FS 338 would
		# fall at FS 335 and 335, and the ruling between them would not exist
		positions, triangles, _, _ = self.mesh("panels")
		near = lambda p: 329.9 * INCH < 456 * INCH - p[0] < 340.1 * INCH and p[2] > 19.5 * INCH and (129.9 - 105) * INCH < p[1] < (141.1 - 105) * INCH
		strip = [t for t in triangles if all(near(positions[i]) for i in t)]
		self.assertTrue(strip, "the paired strip")
		def index(point):
			found = [i for t in strip for i in t if math.dist(positions[i], seat(*point)) < 1e-5]
			self.assertTrue(found, f"the strip reaches {point}")
			return {tuple(round(v, 6) for v in positions[i]) for i in found}
		kink, middle = index((332, 141, 20)), index((338, 130, 20))
		edges = {(tuple(round(v, 6) for v in positions[t[k]]), tuple(round(v, 6) for v in positions[t[(k + 1) % 3]])) for t in strip for k in range(3)}
		self.assertTrue(any((a, b) in edges or (b, a) in edges for a in kink for b in middle), "a ruling from the kink to the lower line's middle")

	def test_a_ruled_surfaces_back_is_cut_as_its_front_is(self):
		# a twisted ruling's four corners share no plane, so its face bows one way
		# or the other by the diagonal it is cut along: the back sheet, 0.1 in
		# behind, cut along the other diagonal stood out through the front, and
		# the eye met its black back on the right wall
		positions, triangles, _, _ = self.mesh("panels")
		near = lambda p: 299.9 * INCH < 456 * INCH - p[0] < 320.2 * INCH and abs(p[2]) > 18.5 * INCH and p[1] > (125 - 105) * INCH
		eye = seat(250.7, 152.6, 0)
		sheets = {True: set(), False: set()}
		for t in triangles:
			if not all(near(positions[i]) for i in t):
				continue
			a, b, d = (positions[i] for i in t)
			e1, e2 = [b[j] - a[j] for j in range(3)], [d[j] - a[j] for j in range(3)]
			cross = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]]
			if math.hypot(*cross) / 2 > INCH ** 2:   # the sheets' own, not the strips closing their edges
				sheets[sum(cross[j] * (eye[j] - a[j]) for j in range(3)) > 0].add(frozenset(tuple(round(v, 6) for v in p) for p in (a, b, d)))
		front, back = sheets[True], sheets[False]
		self.assertEqual([len(front), len(back)], [8, 8], "four rulings, two triangles a face")
		stands = {p for t in front for p in t}
		before = {q: min(stands, key=lambda p: math.dist(p, q)) for t in back for q in t}
		self.assertLess(max(math.dist(q, p) for q, p in before.items()), 0.11 * INCH, "each of the back's corners a tenth of an inch behind one of the front's")
		self.assertEqual({frozenset(before[q] for q in t) for t in back}, front, "each back triangle behind a front one")

	def test_a_ruled_surface_closes_between_its_lines_facing_the_eye_in_its_finish(self):
		positions, triangles, uvs, _ = self.mesh("panels")
		near = lambda p: 299.9 * INCH < 456 * INCH - p[0] < 320.2 * INCH and abs(p[2]) > 18.5 * INCH and p[1] > (125 - 105) * INCH
		strip = [t for t in triangles if all(near(positions[i]) for i in t)]
		self.assertTrue(strip, "the wall strip")
		for corner in ((300, 140, 20), (320, 141, 21), (300, 130, 19), (320, 130, 20)):
			self.assertLess(min(math.dist(positions[i], seat(*corner)) for t in strip for i in t), 1e-5, f"the strip reaches {corner}")
		# closed: every edge between two of its triangles, once each way
		edges = collections.Counter()
		for t in strip:
			for k in range(3):
				a, b = tuple(round(v, 6) for v in positions[t[k]]), tuple(round(v, 6) for v in positions[t[(k + 1) % 3]])
				edges[(a, b)] += 1
		self.assertTrue(all(edges[(b, a)] == n for (a, b), n in edges.items()), "a closed shell")
		# its face toward the eye (the design eye on the centreline) is the larger, and grey
		eye = seat(250.7, 152.6, 0)
		toward = away = 0.0
		near_side, far_side = [], []
		image = self.atlas()
		for a, b, d in strip:
			e1 = [positions[b][j] - positions[a][j] for j in range(3)]
			e2 = [positions[d][j] - positions[a][j] for j in range(3)]
			cross = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]]
			look = [eye[j] - positions[a][j] for j in range(3)]
			area = math.hypot(*cross) / 2 / INCH ** 2
			middle = [(positions[a][j] + positions[b][j] + positions[d][j]) / 3 for j in range(3)]
			if sum(cross[j] * look[j] for j in range(3)) > 0:
				toward += area
				near_side.append(math.dist(middle, eye))
				u, v = uvs[a]
				self.assertEqual(image.getpixel((int(u * image.width), int(v * image.height))), (130, 135, 140))
			else:
				away += area
				far_side.append(math.dist(middle, eye))
		self.assertAlmostEqual(toward, 200, delta=25, msg="its 20 by 10 in face turned to the eye")
		# turned outward: the faces toward the eye are the near layer, the thickness behind them
		self.assertLess(sum(near_side) / len(near_side), sum(far_side) / len(far_side), "the near layer faces the eye")

	def test_each_part_takes_its_finishes_swatch(self):
		# the unit's switch a cap, the trial face's plate black
		positions, _, uvs, _ = self.mesh("panels")
		image = self.atlas()
		def colour(point):
			k = min(range(len(positions)), key=lambda k: math.dist(positions[k], point))
			u, v = uvs[k]
			return image.getpixel((int(u * image.width), int(v * image.height)))
		self.assertEqual(colour(above(3, 6, 0.15)), (200, 201, 202))
		self.assertEqual(colour(on(0, 0)), (40, 41, 42))

	def test_the_huds_combiner_is_glass_on_its_corners(self):
		primitive = self.document["meshes"][self.nodes["combiner"]["mesh"]]["primitives"][0]
		self.assertEqual(self.document["materials"][primitive["material"]]["name"], "glass")
		positions, _, _, _ = self.mesh("combiner")
		for corner in ([229, 211, -2.5], [229, 211, 2.5], [231, 203, 2.5], [231, 203, -2.5]):
			self.assertTrue(self.near(positions, seat(*corner), 1e-5), corner)

	def test_the_huds_posts_stand_from_their_feet_to_their_tops(self):
		# each leg a bar from its foot to its post's top: a corner of it within
		# half its section's diagonal of either end
		positions, _, _, _ = self.mesh("panels")
		reach = math.hypot(0.2, 0.3) * INCH + 1e-5
		for point in ([234, 200, -3.5], [230, 200, -3.5], [230, 210, -3], [234, 200, 3.5], [230, 200, 3.5], [230, 210, 3]):
			self.assertTrue(self.near(positions, seat(*point), reach), point)

	def test_the_huds_camera_lies_across_in_its_clamp_with_the_thumbscrew_aft(self):
		# the barrel's rims at both ends, the clamp's corners and the thumbscrew's rim proud of the clamp's aft face,
		# all fixed; every one of their vertices in the points file's camera, for the engine to cut its outline
		# out of the glass's clip
		positions, _, _, _ = self.mesh("panels")
		rims = [[232, 201 + 0.5 * up, end] for end in (-1.5, 1.0) for up in (1, -1)]   # each rim's top and bottom
		corners = [[f, w, b] for f in (231.5, 232.6) for w in (200.2, 201.4) for b in (-0.5, 0.6)]
		screw = [[232.6 + 0.12, 200.9, 0.15], [232.6, 200.9, 0.15]]
		for point in rims + corners + screw:
			self.assertTrue(self.near(positions, seat(*point), 1e-5), point)
		camera = self.points["cockpit"]["camera"]
		self.assertEqual(len(camera), 2 * 20 + 8 + 2 * 16)   # the barrel's two rims, the clamp's corners, the thumbscrew's two rims
		for point in rims + corners + screw:
			self.assertTrue(any(math.dist(p, seat(*point)) < 2e-5 for p in camera), point)
		self.assertEqual(camera, sorted(camera))

	def test_the_huds_window_looks_past_its_camera(self):
		# the camera stands between the design eye and the glass's middle, hiding part of it over the window's floor;
		# the floor goes on down past it to where the rest of the cockpit cuts the view: just under each row's floor
		# a face not the camera's lies on the line from that row's eye. The camera's faces are those whose every
		# corner is one of the camera's points (rounded to 1e-5 m), found among those inside its box
		import numpy as np
		positions, triangles = self.mesh("panels")[:2]
		faces = np.array(positions, float)[np.array(triangles)]
		camera = np.array(self.points["cockpit"]["camera"], float)
		mine = ((faces >= camera.min(0) - 0.0005) & (faces <= camera.max(0) + 0.0005)).all(axis=(1, 2))
		corners = faces[mine].reshape(-1, 3)
		near = np.linalg.norm(corners[:, None] - camera[None], axis=-1).min(1) < 2e-5
		mine[mine] = near.reshape(-1, 3).all(1)
		self.assertTrue(mine.any())
		eye, x = np.array(self.points["cockpit"]["eye"], float), seat(230, 0, 0)[0]
		rows = self.points["cockpit"]["window"]
		for row in rows:
			self.assertTrue(crossed(eye + [0, row["rise"], 0], [x, row["floor"] - 0.0005, 0], faces[~mine]), row)
		floor = next(r["floor"] for r in rows if r["rise"] == 0)
		self.assertTrue(any(crossed(eye, [x, y, 0], faces[mine]) for y in np.linspace(floor, seat(230, 207, 0)[1], 40)), "the camera hides the glass over the floor")

	def legend(self, text):
		return next(l for l in self.points["cockpit"]["legends"] if l["text"] == text)

	def test_an_unnamed_control_is_drawn_fixed(self):
		# its bat's tip, 0.55 in proud of its foot, is in the fixed panels
		# mesh, and no joint or grip stands at its foot
		positions, _, _, _ = self.mesh("panels")
		self.assertTrue(self.near(positions, on(1, 7.5, 0.65), 0.13 * INCH), "the bat's knob")
		for name, node in self.nodes.items():
			if "translation" in node:
				self.assertGreater(math.dist(node["translation"], on(1, 7.5)), 1e-3, name)

	def test_a_keys_legend_rides_on_its_cap(self):
		# in the key's frame: on its hinge's normal, 0.01 in above its 0.15 in cap
		legend = self.legend("1")
		self.assertEqual(legend["joint"], "trial_key")
		self.close(legend["at"], [b - a for a, b in zip(on(1, 1), on(1, 1, 0.16))], 5, "legend on the key's cap")
		self.close(legend["right"], [0, 0, 1], 5, "reading starboard")

	def test_a_strip_stands_on_its_face_with_its_screws_and_a_brush_lies_along_its_slot(self):
		positions, _, uvs, _ = self.mesh("panels")
		image = self.atlas()
		# the strip's top 0.1 in above the face, its corners 0.2 in either side of its line at its ends
		for fs in (267, 271):
			for bl in (26.3, 26.7):
				self.assertTrue(self.near(positions, seat(fs, 99.6, bl)), f"the strip's top corner at FS {fs}, BL {bl}")
				self.assertTrue(self.near(positions, seat(fs, 99.5, bl)), f"its foot at FS {fs}, BL {bl}")
		# its screw a disc 0.08 in in radius on its top at FS 269, standing 0.02 in, red
		rim = [k for k, p in enumerate(positions) if abs(p[1] - seat(0, 99.62, 0)[1]) < 1e-5 and abs(math.hypot(p[0] - seat(269, 0, 0)[0], p[2] - seat(0, 0, 26.5)[2]) - 0.08 * INCH) < 1e-5]
		self.assertGreaterEqual(len(rim), 10, "the screw's top rim")
		self.assertTrue(any(image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))) == (200, 30, 30) for k in rim), "red")
		# the brushes 0.8 in across at BL 33: their lips 0.03 in proud at the slot's sides, meeting at the face along its middle
		for fs in (267, 271):
			for bl, wl, what in ((32.6, 99.53, "outboard lip"), (33.4, 99.53, "inboard lip"), (33.0, 99.5, "crease")):
				self.assertTrue(self.near(positions, seat(fs, wl, bl)), f"the brushes' {what} at FS {fs}")
		# a legend printed out above its face reads along the turn it is given: aft, its letters' tops to starboard
		legend = self.legend("SLOT")
		self.close(legend["at"], seat(272, 99.61, 33), 5, "0.11 in above the face")
		self.close(legend["right"], [-1, 0, 0], 5, "reading aft")
		self.close(legend["up"], [0, 0, 1], 5, "tops to starboard")

	def test_a_modules_legend_is_printed_on_its_face(self):
		legend = self.legend("TRIAL")
		self.assertEqual(legend["joint"], "fixed")
		self.assertEqual(legend["group"], "panel")
		self.assertAlmostEqual(legend["height"], 0.12 * INCH, 5)
		self.close(legend["at"], on(3, 0.5, 0.01), 5, "legend 0.01 in proud of the face")
		self.close(legend["right"], [0, 0, 1], 5, "reading starboard")
		slope = math.hypot(4, 8)
		self.close(legend["up"], [4 / slope, 8 / slope, 0], 5, "its top up the face")

	def test_a_toggles_ring_is_painted_round_its_pivot_with_the_legends(self):
		# a legend with no text: a ring 0.3 in in radius drawn in the 0.12 in
		# legends' stroke, 0.01 in proud of the face about the pivot, fixed to
		# the panel and lit in its group; and a knob's the same, round its
		# shaft (fluted_knob, 0.35 in)
		rings = [l for l in self.points["cockpit"]["legends"] if l.get("strokes") and l["joint"] == "fixed"]
		self.assertEqual(len(rings), 2)
		for (u, v), radius in (((3, 6), 0.3), ((1, 2.5), 0.35)):
			(ring,) = [l for l in rings if math.dist(l["at"], on(u, v, 0.01)) < 1e-4]
			self.assertEqual((ring["text"], ring["group"]), ("", "panel"))
			self.assertAlmostEqual(ring["height"], 0.12 * INCH, 5)
			self.close(ring["right"], [0, 0, 1], 5, "in the face's plane")
			(line,) = ring["strokes"]
			self.assertEqual(line[0], line[-1], "closed")
			self.assertGreaterEqual(len(line), 33)
			for x, y in line:
				self.assertAlmostEqual(math.hypot(x, y) * ring["height"], radius * INCH, 6)
			bearings = sorted(math.atan2(y, x) for x, y in line)
			self.assertLess(max(b - a for a, b in zip(bearings, bearings[1:])), 0.2, "all the way round")

	def test_a_fluted_knobs_side_runs_in_lands_and_grooves_and_a_slot_pointer_is_a_black_slot_with_a_painted_outline(self):
		# fluted_knob (0.25 in, 0.4 in proud, fluted 40 by 0.025 in, a slot
		# pointer): its side 40 lands at 0.25 in and 40 grooves at 0.225 in, two
		# corners each, nothing between, straight for 0.12 of its height and then
		# drawn in to 0.82 of that at its top, its edge broken
		positions, _, uvs, _ = self.mesh("panels")
		origin, slope = on(0, 0), math.hypot(4, 8)
		along, normal = [-4 / slope, -8 / slope, 0], [-8 / slope, 4 / slope, 0]
		def face(p):
			d = [(a - b) / INCH for a, b in zip(p, origin)]
			return d[2], sum(x * y for x, y in zip(d, along)), sum(x * y for x, y in zip(d, normal))
		cap = {tuple(round(q, 4) for q in face(p)) for p in positions}
		for height, scale in ((0.048, 1), (0.4, 0.82)):
			radii = [math.hypot(u - 1, v - 2.5) / scale for u, v, h in cap if abs(h - height) < 1e-3 and math.hypot(u - 1, v - 2.5) < 0.26]
			self.assertEqual(sum(abs(r - 0.25) < 3e-4 for r in radii), 80, f"the lands' corners at {height}")
			self.assertEqual(sum(abs(r - 0.225) < 3e-4 for r in radii), 80, f"the grooves' corners at {height}")
			self.assertFalse([r for r in radii if 0.226 < r < 0.249], f"nothing between at {height}")
		# the slot: a black slab 0.005 in on the cap, 0.4 of the radius wide, from
		# 0.0125 to 0.1728 in up the face (the pointer at its drive's 0), its
		# corners inside the grooves (nothing between, above); and on down the side
		image = self.atlas()
		top = [k for k, p in enumerate(positions) if abs(face(p)[2] - 0.405) < 1e-3 and math.hypot(face(p)[0] - 1, face(p)[1] - 2.5) < 0.26]
		self.assertTrue(top, "the slot's top")
		for k in top:
			u, v, _ = face(positions[k])
			self.assertLessEqual(abs(u - 1), 0.4 * 0.25 / 2 + 1e-3)
			self.assertTrue(2.5 - 0.1728 - 1e-3 <= v <= 2.5 - 0.0125 + 1e-3, v)
			self.assertEqual(image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))), (40, 41, 42), "black")
		# its outline a legend riding the knob, 0.006 in over the slot's foot at its middle, in the 0.12 in legends' stroke:
		# a closed loop 0.0184 in either side of the pointer's line and 0.0665 in either way along it; and a line on down
		# the side, facing up the face
		(outline, side) = sorted((l for l in self.points["cockpit"]["legends"] if l["joint"] == "fluted_knob"), key=lambda l: -len(l["strokes"][0]))
		self.assertEqual((side["text"], len(side["strokes"][0])), ("", 2))
		self.assertGreater(sum(a * b for a, b in zip(cross(side["right"], side["up"]), [-a for a in along])), 0.9, "the side's line faces up the face")
		self.assertEqual((outline["text"], outline["group"]), ("", "panel"))
		self.assertAlmostEqual(outline["height"], 0.12 * INCH, 5)
		self.close(outline["at"], [b - a for a, b in zip(on(1, 2.5), on(1, 2.5 - 0.09265, 0.406))], 5, "over the slot's middle, in the knob's frame")
		(line,) = outline["strokes"]
		self.assertEqual(line[0], line[-1], "closed")
		xs, ys = [x * outline["height"] / INCH for x, _ in line], [y * outline["height"] / INCH for _, y in line]
		self.assertAlmostEqual(max(xs), 0.0184, 4)
		self.assertAlmostEqual(min(xs), -0.0184, 4)
		self.assertAlmostEqual(max(ys), 0.0665, 3)
		self.assertAlmostEqual(min(ys), -0.0665, 3)
		self.close(outline["right"], [0, 0, 1], 5, "across the pointer, its length up the face")

	def depth(self, across, down, where=desk):
		# how far behind a face (console_trial's, or another `where` places
		# points on) a ray straight down onto it at (across, down) first meets
		# the panels mesh, in inches
		positions, triangles, _, _ = self.mesh("panels")
		start, end = where(across, down, 1.0), where(across, down, -1.0)
		direction = [b - a for a, b in zip(start, end)]
		best = None
		for tri in triangles:
			a, b, c = (positions[i] for i in tri)
			e1, e2 = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
			p = [direction[1] * e2[2] - direction[2] * e2[1], direction[2] * e2[0] - direction[0] * e2[2], direction[0] * e2[1] - direction[1] * e2[0]]
			det = sum(e1[k] * p[k] for k in range(3))
			if abs(det) < 1e-15:
				continue
			t0 = [start[k] - a[k] for k in range(3)]
			u = sum(t0[k] * p[k] for k in range(3)) / det
			q = [t0[1] * e1[2] - t0[2] * e1[1], t0[2] * e1[0] - t0[0] * e1[2], t0[0] * e1[1] - t0[1] * e1[0]]
			v = sum(direction[k] * q[k] for k in range(3)) / det
			t = sum(e2[k] * q[k] for k in range(3)) / det
			if u >= 0 and v >= 0 and u + v <= 1 and 0 <= t <= 1 and (best is None or t < best):
				best = t
		return None if best is None else round(best * 2 - 1, 4)

	def test_a_modules_panels_lie_on_its_face_with_seams_between(self):
		self.assertAlmostEqual(self.depth(3, 1.5), 0.0, 3, "the forward panel flush with the face")
		self.assertAlmostEqual(self.depth(3, 4.5), 0.0, 3, "the aft panel flush with the face")
		self.assertAlmostEqual(self.depth(3, 2.95), 0.05, 3, "the seam between them 0.05 in deep")

	def test_a_panels_fasteners_stand_on_it(self):
		self.assertAlmostEqual(self.depth(0.3, 3.3), -0.02, 3, "a head 0.02 in proud")
		self.assertAlmostEqual(self.depth(5.78, 5.7), -0.02, 3)
		self.assertAlmostEqual(self.depth(0.3, 0.3), 0.0, 3, "none on the forward panel")
		positions, _, uvs, _ = self.mesh("panels")
		image = self.atlas()
		k = min(range(len(positions)), key=lambda k: math.dist(positions[k], desk(0.3, 3.3, 0.02)))
		self.assertEqual(image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))), (200, 30, 30), "the head takes its finish")

	def test_a_consoles_studs_stand_at_its_panels_corners_domed_and_slotted(self):
		# stud_trial's panels (layout studs: radius 0.165, rim 0.025 high, top
		# 0.08 proud, a 0.05 in slot along the face's across, its floor 0.045
		# up); the dome's vertices across the slot from its edge stand 0.025 +
		# 0.055 x sqrt(1 - (r/0.165)^2) proud: 0.07454 at r 0.07167, 0.06333
		# at r 0.11833
		for u, v in ((0.175, 0.55), (5.825, 0.55), (0.175, 2.45), (5.825, 2.45), (5.825, 3.65), (0.175, 5.45), (0.175, 6.5)):
			self.assertAlmostEqual(self.depth(u, v, studs), -0.045, 3, f"the slot's floor at {(u, v)}")
			self.assertAlmostEqual(self.depth(u + 0.1, v, studs), -0.045, 3, f"along the slot at {(u, v)}")
			for side in (1, -1):
				self.assertAlmostEqual(self.depth(u + 0.002, v + side * 0.07167, studs), -0.0745, 3, f"the dome high by the slot at {(u, v)}")
				self.assertAlmostEqual(self.depth(u + 0.002, v + side * 0.11833, studs), -0.0633, 3, f"and lower toward the rim at {(u, v)}")
		self.assertAlmostEqual(self.depth(0.175, 0.55 + 0.25, studs), 0.0, 3, "the panel past the head's rim")

	def test_a_corner_with_its_own_fastener_a_control_or_a_legend_takes_no_stud(self):
		self.assertAlmostEqual(self.depth(0.25, 3.6, studs), -0.02, 3, "the photos' fastener, flat")
		self.assertAlmostEqual(self.depth(0.175, 3.65 + 0.1, studs), 0.0, 3, "no stud beside it")
		self.assertAlmostEqual(self.depth(5.825, 5.45 + 0.1, studs), 0.0, 3, "none beside the block")
		self.assertAlmostEqual(self.depth(5.825, 6.5 + 0.1, studs), 0.0, 3, "none under the legend")
		self.assertAlmostEqual(self.depth(3.0, 6.5 + 0.1, studs), 0.0, 3, "the short panel's at its sides only")

	def test_a_knob_takes_the_knobs_finish(self):
		# trial_knob names no finish of its own: its body is the knobs' (the
		# fixture's green), not the panel's grey
		primitive = self.document["meshes"][self.nodes["panels"]["mesh"]]["primitives"][0]
		positions, _, uvs, _ = self.mesh("panels")
		owners = accessor(self.document, self.binary, primitive["attributes"]["JOINTS_0"])
		weights = accessor(self.document, self.binary, primitive["attributes"]["WEIGHTS_0"])
		scale = {5121: 255, 5123: 65535}[self.document["accessors"][primitive["attributes"]["JOINTS_0"]]["componentType"]]
		skin = self.document["skins"][0]["joints"]
		bone = lambda k: self.document["nodes"][skin[round(owners[k][max(range(4), key=lambda j: weights[k][j])] * scale)]]["name"]
		image = self.atlas()
		colours = collections.Counter(image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))) for k in range(len(positions)) if bone(k) == "trial_knob")
		self.assertTrue(colours, "the knob's vertices")
		self.assertEqual(colours.most_common(1)[0][0], (90, 200, 90), colours)
		self.assertNotIn((130, 135, 140), colours)

	def test_a_stud_takes_the_studs_finish(self):
		positions, _, uvs, _ = self.mesh("panels")
		image = self.atlas()
		k = min(range(len(positions)), key=lambda k: math.dist(positions[k], studs(0.175 + 0.05, 0.55 + 0.1, 0.07)))
		self.assertEqual(image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))), (200, 30, 30))

	def test_a_bezels_window_has_round_corners_and_its_top_corners_are_cut(self):
		# bezel_trial: 6 across, 6.5 down; its window 0.7-5.3 across and
		# 1.0-5.6 down, its corners rounded 0.48; the back plate's front 0.46
		# in behind the face; the bezel's top corners cut on u + v = 1.8 (and
		# its mirror), its backing's hole that outline grown 0.1 all round
		# (the cut's line moved out to u + v = 1.8 - 0.1 x sqrt 2), a floor
		# behind the gap at the backing's depth, 0.25
		self.assertAlmostEqual(self.depth(0.7 + 0.06, 1.0 + 0.06, bezel), 0.0, 3, "the bezel fills the window's corner")
		self.assertAlmostEqual(self.depth(5.3 - 0.06, 5.6 - 0.06, bezel), 0.0, 3, "and its opposite one")
		self.assertAlmostEqual(self.depth(0.7 + 0.3, 1.0 + 0.3, bezel), 0.46, 3, "inside the arc: the window")
		self.assertAlmostEqual(self.depth(0.7 + 0.06, 3.0, bezel), 0.46, 3, "the window along its edge")
		for u in (0.8646, 6 - 0.8646):
			self.assertAlmostEqual(self.depth(u, 0.8646, bezel), 0.25, 3, f"the gap's floor past the cut at {u}")
			self.assertAlmostEqual(self.depth(u, 0.95, bezel), 0.0, 3, "the bezel inside the cut")
			self.assertAlmostEqual(self.depth(u, 0.75, bezel), 0.02, 3, "the backing beyond the gap, just behind the bezel's face")
		self.assertAlmostEqual(self.depth(0.05, 6.45, bezel), 0.0, 3, "the foot's corners whole")

	def test_a_bezel_stands_in_a_dark_gap_in_its_backing(self):
		self.assertAlmostEqual(self.depth(-0.05, 3.25, bezel), 0.25, 3, "the gap: its floor")
		self.assertAlmostEqual(self.depth(6.05, 3.25, bezel), 0.25, 3)
		self.assertAlmostEqual(self.depth(3.0, 6.55, bezel), 0.25, 3)
		self.assertAlmostEqual(self.depth(3.0, -0.05, bezel), 0.25, 3)
		self.assertAlmostEqual(self.depth(-0.3, 3.25, bezel), 0.02, 3, "the backing beyond it, just behind the bezel's face")
		self.assertAlmostEqual(self.depth(3.0, 0.4, bezel), -0.02, 3, "the bezel's screw")

	def test_a_legend_reads_along_its_faces_rows(self):
		# the console's across runs starboard and down 1 in over 6; the
		# text's up is forward, square to the rows (not level, as a face
		# looking up would read by the level rule alone)
		legend = self.legend("AFT")
		slope = math.hypot(1, 6)
		self.close(legend["right"], [0, -1 / slope, 6 / slope], 5, "along the console's rows")
		self.close(legend["up"], [1, 0, 0], 5, "its top forward")
		self.close(legend["at"], [(456 - 253) * INCH, 15.5 * INCH, -17 * INCH], 3, "the console's middle")


class RockerTest(unittest.TestCase):
	# The AMPCD's controls on LAYOUT's tilted face, alone: a rocker switch, an oblong grey cap rocking about the line
	# across its middle under the face, its first position pressing in the end it runs toward, a diamond painted on it;
	# one turned 45 deg on a corner of the window; the bezel's outline, its top corners cut an inch each way; and toggles
	# on a red bushing and on the plain dark one
	FACE = {"corners": [[208, 140, -3], [208, 140, 3], [212, 132, 3], [212, 132, -3]], "depth": 0.3, "recess": 0.15, "window": [1, 1, 5, 5], "bezel": {"outline": [[1, 0], [5, 0], [6, 1], [6, 8.9], [0, 8.9], [0, 1]], "corner": 0.1}, "parts": [
		{"kind": "rocker", "name": "upright_rocker", "at": [0.5, 6], "positions": 3, "throw": 12, "size": [0.36, 0.6]},
		{"kind": "rocker", "name": "tilted_rocker", "at": [1.2, 1.2], "positions": 3, "throw": 12, "size": [0.36, 0.6], "angle": 45},
		{"kind": "toggle", "name": "red_toggle", "at": [3, 7], "positions": 3, "bushing": "red"},
		{"kind": "toggle", "name": "plain_toggle", "at": [5, 7], "positions": 3}]}
	SLOPE = math.hypot(4, 8)
	UP, NORMAL, ACROSS = [4 / SLOPE, 8 / SLOPE, 0], [-8 / SLOPE, 4 / SLOPE, 0], [0, 0, 1]
	ROCKERS = (("upright_rocker", (0.5, 6), 0), ("tilted_rocker", (1.2, 1.2), 45))

	@classmethod
	def setUpClass(cls):
		layout = Path(tempfile.mkdtemp(prefix="rocker")) / "layout.json"
		layout.write_text(json.dumps({"modules": {"rocker_trial": cls.FACE}, "finishes": LAYOUT["finishes"]}))
		cls.document, cls.binary, cls.points = build("--layout", str(layout))
		cls.nodes = {n["name"]: n for n in cls.document["nodes"]}

	mesh, atlas, bones, close = PanelTest.mesh, PanelTest.atlas, PanelTest.bones, PanelTest.close

	def local(self, p):
		# a point's (across, down, out) inches on the face
		d = [(a - b) / INCH for a, b in zip(p, on(0, 0))]
		return d[2], -sum(x * u for x, u in zip(d, self.UP)), sum(x * n for x, n in zip(d, self.NORMAL))

	def runs(self, angle):
		# a rocker's line toward its first end, and the line across it it rocks about
		t = math.radians(angle)
		return [u * math.cos(t) + a * math.sin(t) for u, a in zip(self.UP, self.ACROSS)], [a * math.cos(t) - u * math.sin(t) for u, a in zip(self.UP, self.ACROSS)]

	def test_a_rocker_rocks_about_the_line_across_its_middle_under_the_face_pressing_in_the_end_it_runs_toward_first(self):
		for name, (u, v), angle in self.ROCKERS:
			along, axis = self.runs(angle)
			joint = self.points["joints"][name]
			self.assertEqual((joint["motion"], joint["positions"]), ("rotate", 3), name)
			self.close(joint["axis"], axis, 5, name)
			self.assertEqual([k for k, _ in joint["keys"]], [0, 1, 2], name)
			for (_, turn), want in zip(joint["keys"], (-12, 0, 12)):
				self.assertAlmostEqual(turn, math.radians(want), 5, name)
			self.close(self.nodes[name]["translation"], on(u, v, -0.15), 4, name)   # its hinge 0.15 in under the face
			# the top of the end it runs toward, 0.3 in along and 0.3 in out from the hinge: pressed in at the first
			# position, raised at the last
			end = [a * 0.3 + n * 0.3 for a, n in zip(along, self.NORMAL)]
			out = [sum(p * n for p, n in zip(turned(end, joint["axis"], joint["keys"][k][1]), self.NORMAL)) for k in (0, 2)]
			self.assertLess(out[0], 0.25, name)
			self.assertGreater(out[1], 0.35, name)

	def test_a_rockers_cap_is_an_oblong_on_the_face_riding_its_joint_in_grey_its_grip_on_its_tops_middle(self):
		positions, _, uvs, _ = self.mesh("panels")
		bones, image = self.bones(), self.atlas()
		name, (u, v), _ = self.ROCKERS[0]
		mine = [self.local(positions[k]) for k in range(len(positions)) if bones[k] == name]
		top = [p for p in mine if abs(p[2] - 0.15) < 1e-4]
		self.assertGreaterEqual(len(top), 8)
		self.assertAlmostEqual(min(p[0] for p in top), u - 0.18, 4)
		self.assertAlmostEqual(max(p[0] for p in top), u + 0.18, 4)
		self.assertAlmostEqual(min(p[1] for p in top), v - 0.3, 4)
		self.assertAlmostEqual(max(p[1] for p in top), v + 0.3, 4)
		self.assertAlmostEqual(min(p[2] for p in mine), -0.1, 4)   # sunk 0.1 in, so tilted its raised end's foot stays under the face
		colours = {image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))) for k in range(len(positions)) if bones[k] == name}
		self.assertEqual(colours, {(130, 135, 140)})
		for name, (u, v), _ in self.ROCKERS:
			grip = self.points["cockpit"]["grips"][name]
			self.close(grip["centre"], [n * 0.3 * INCH for n in self.NORMAL], 5, name)
			self.assertAlmostEqual(grip["radius"], math.hypot(0.36, 0.6) / 2 * INCH, 5, name)

	def test_a_rocker_carries_a_diamond_from_end_to_end_painted_on_its_top(self):
		for name, (u, v), angle in self.ROCKERS:
			along, axis = self.runs(angle)
			(mark,) = [l for l in self.points["cockpit"]["legends"] if l["joint"] == name]
			self.assertEqual(mark["text"], "")
			self.assertAlmostEqual(mark["height"], 0.12 * INCH, 5)
			self.close(mark["right"], axis, 5, name)
			self.close(mark["up"], along, 5, name)
			self.close([a + h for a, h in zip(mark["at"], on(u, v, -0.15))], on(u, v, 0.156), 5, name)
			(line,) = mark["strokes"]
			self.assertEqual(len(line), 5)
			self.assertEqual(line[0], line[-1], "closed")
			self.assertAlmostEqual(max(y for _, y in line) * 0.12, 0.24, 3)   # 0.4 of its length out either way along it
			self.assertAlmostEqual(min(y for _, y in line) * 0.12, -0.24, 3)
			self.assertAlmostEqual(max(x for x, _ in line) * 0.12, 0.1152, 3)   # 0.32 of its width across
			self.assertAlmostEqual(min(x for x, _ in line) * 0.12, -0.1152, 3)

	def test_a_bezel_given_its_outline_has_that_outline_from_its_face_to_its_back(self):
		positions, _, _, _ = self.mesh("panels")
		near = lambda point: any(math.dist(p, point) < 1e-5 for p in positions)
		back = 0.3 + 0.15 + 0.11   # the plate's back (framed())
		for u, v in ((1, 0), (5, 0), (6, 1), (6, 8.9), (0, 8.9), (0, 1)):
			self.assertTrue(near(on(u, v)) and near(on(u, v, -back)), (u, v))
		for u, v in ((0, 0), (6, 0)):
			self.assertFalse(near(on(u, v)), (u, v))

	def test_a_toggles_bushing_takes_its_finish_and_is_dark_without_one(self):
		positions, _, uvs, _ = self.mesh("panels")
		image = self.atlas()
		for (u, v), colour in (((3, 7), (200, 30, 30)), ((5, 7), (40, 41, 42))):
			boss = [k for k, p in enumerate(positions) if abs(self.local(p)[2] - 0.05) < 1e-4 and abs(math.hypot(self.local(p)[0] - u, self.local(p)[1] - v) - 0.134) < 1e-3]   # the seal's shoulder
			self.assertGreaterEqual(len(boss), 12, (u, v))
			self.assertEqual({image.getpixel((int(uvs[k][0] * image.width), int(uvs[k][1] * image.height))) for k in boss}, {colour}, (u, v))


# A level face at WL 50, its top left at FS 300, BL -6, its across starboard
# and its down aft, its normal up: a point (across, down, out) inches on it is
# (FS 300 + down, WL 50 + out, BL -6 + across). On it each kind of toggle, and
# the shapes switches and handles are made of that no other trial carries
SHAPES = {"modules": {"shapes": {"corners": [[300, 50, -6], [300, 50, 6], [312, 50, 6], [312, 50, -6]], "parts": [
	*({"kind": "toggle", "name": f"bat_{bat}", "at": [1 + 1.5 * k, 1], "positions": 2, "throw": 0.001, "bat": bat} for k, bat in enumerate(("baton", "ball", "cone", "cap", "tab", "paddle"))),
	{"kind": "toggle", "name": "bolted", "at": [10, 1], "positions": 2, "nut": True, "bushing": "red"},
	{"kind": "button", "name": "deep", "at": [1.5, 4], "radius": 0.5, "proud": 0.15, "finish": "yellow", "cup": {"radius": 0.8, "depth": 0.7, "plate": [0.6, 0.3], "stripe": {"count": 8, "lean": 0.5, "width": 0.1, "spacing": 0.3, "angle": 45}}},
	{"kind": "guard", "name": "lid", "at": [4, 3], "size": [0.8, 1.6], "proud": 0.6, "finish": "red", "cover": True},
	{"kind": "fence", "at": [6, 4], "size": [0.8, 1.2], "proud": 0.7, "finish": "red"},
	{"kind": "lamp", "name": "globe", "at": [8, 4], "size": [0.3, 0.3], "proud": 0.1, "colour": "green", "dome": True, "finish": "knob"},
	{"kind": "knob", "name": "stepped", "at": [10, 4], "radius": 0.8, "proud": 0.3, "rim": {"inner": 0.4, "outer": 0.6, "height": 0.25}, "pointer": "none"},
	{"kind": "lever", "name": "flag", "at": [1, 8], "length": 5, "rest": 0, "throw": 10, "finish": "yellow", "grip": {"shape": "none", "size": 0.5},
		"blade": {"width": 0.8, "thickness": 0.2, "text": "TRIAL", "height": 0.25, "bulb": 0.6, "stripes": {"width": 0.15, "spacing": 0.5, "angle": 40}}},
	{"kind": "lever", "name": "banner", "at": [4.5, 12], "length": 5, "rest": 0, "throw": 10, "finish": "yellow", "grip": {"shape": "none", "size": 0.5},
		"blade": {"width": 0.8, "thickness": 0.2, "finish": "black", "end": 0.8, "stripes": {"width": 0.3, "spacing": 1.0, "angle": 30, "reach": 0.25, "both": True}}},
	{"kind": "pull", "name": "slab", "at": [9, 9], "stem": 1.0, "finish": "yellow", "grip": {"shape": "bar", "size": 3.0, "height": 0.8, "thickness": 0.4, "legends": [["UPPER", 0.2, 0.2], ["LOWER", -0.2, 0.2]]}}]}},
	"finishes": LAYOUT["finishes"] | {"colours": LAYOUT["finishes"]["colours"] | {"yellow": [194, 155, 59]}}}


class ShapesTest(unittest.TestCase):
	# the shapes switches, covers, cups and handles are given (SHAPES)
	@classmethod
	def setUpClass(cls):
		folder = Path(tempfile.mkdtemp(prefix="shapes"))
		(folder / "shapes.json").write_text(json.dumps(SHAPES))
		cls.document, cls.binary, cls.points = build("--layout", str(folder / "shapes.json"))
		cls.nodes = {n["name"]: n for n in cls.document["nodes"]}
		own = cls("test_an_unknown_bat_is_refused")
		positions, _, uvs, _ = own.mesh("panels")
		image, owners = own.atlas(), own.bones()
		# every vertex as (across, down, out) inches, its bone and its colour
		cls.vertices = [((p[2] / INCH + 6, (456 - 300) - p[0] / INCH, p[1] / INCH + 105 - 50), bone, image.getpixel((min(int(u * image.width), image.width - 1), min(int(v * image.height), image.height - 1)))[:3])
			for p, (u, v), bone in zip(positions, uvs, owners)]

	mesh, atlas, bones = PanelTest.mesh, PanelTest.atlas, PanelTest.bones

	def about(self, place, bone=None, colour=None):
		# the vertices of a bone (and a colour), as [distance from a place across the face, height out of it]
		return [(math.hypot(q[0] - place[0], q[1] - place[1]), q[2]) for q, owner, c in self.vertices if (bone is None or owner == bone) and (colour is None or c == colour)]

	def test_each_kind_of_toggle_has_its_own_bat(self):
		# its height over the face, its widest and where, for a bat 0.55 in long; a tab and a paddle are wider across than along
		for k, (bat, height, widest, where) in enumerate((("baton", 0.66, 0.093, 0.55), ("ball", 0.76, 0.126, 0.61), ("cone", 0.70, 0.124, 0.495), ("cap", 0.65, 0.142, 0.58))):
			own = self.about((1 + 1.5 * k, 1), f"bat_{bat}")
			self.assertAlmostEqual(max(h for _, h in own), height, 3, bat)
			reach = max(own)
			self.assertAlmostEqual(reach[0], widest, 3, bat)
			self.assertAlmostEqual(reach[1], where, 1, bat)
		for bat, at, across, along in (("tab", 7, 0.27, 0.09), ("paddle", 8.5, 0.33, 0.13)):
			own = [q for q, owner, _ in self.vertices if owner == f"bat_{bat}"]
			self.assertAlmostEqual(max(abs(q[0] - at) for q in own), across, 3, bat)
			self.assertAlmostEqual(max(abs(q[1] - 1) for q in own), along, 3, bat)

	def test_a_toggle_stands_in_a_metal_collar_round_its_seal_over_its_nut(self):
		red = (200, 30, 30)
		# the hexagon nut 0.25 in to its corners, only under the one given it
		def nut(place):
			return [r for r, h in self.about(place, "fixed") if abs(h - 0.085) < 1e-3 and abs(r - 0.25) < 1e-3]
		self.assertGreaterEqual(len(nut((10, 1))), 6)
		self.assertEqual(nut((1, 1)), [])
		# its collar 0.2 in in radius, raised by the nut, and the red seal inside it
		# the collar's floor round the seal clear of the nut's top 0.1 in up, not in one plane with it
		self.assertTrue([1 for r, h in self.about((10, 1), "fixed") if abs(r - 0.142) < 1e-3 and abs(h - 0.11) < 1e-3])
		self.assertFalse([1 for r, h in self.about((10, 1), "fixed") if abs(r - 0.142) < 1e-3 and abs(h - 0.1) < 4e-3])
		for place, foot in (((10, 1), 0.09), ((1, 1), 0.0)):
			self.assertGreaterEqual(len([1 for r, h in self.about(place, "fixed") if abs(r - 0.2) < 1e-3 and abs(h - foot - 0.035) < 1e-3]), 16, place)
			self.assertGreaterEqual(len([1 for r, h in self.about(place, "fixed", red if foot else (40, 41, 42)) if abs(r - 0.112) < 1e-3 and abs(h - foot - 0.085) < 1e-3]), 10, place)

	def test_a_cupped_button_stands_at_the_bottom_of_an_open_striped_tube(self):
		yellow, black = (194, 155, 59), (40, 41, 42)
		own = self.about((1.5, 4), "deep")
		self.assertAlmostEqual(max(h for _, h in own), 0.15 + 0.012, 3)   # its word plate's top, under the cup's rim
		rim = [r for r, h in self.about((1.5, 4), "fixed", yellow) if abs(h - 0.7) < 1e-3]
		self.assertGreaterEqual(len(rim), 32)
		self.assertGreater(min(rim), 0.7, "open: nothing over the button")
		inside = [h for r, h in self.about((1.5, 4), "fixed", black) if 0.7 < r < 0.74]
		self.assertAlmostEqual(max(inside), 0.68, 2, "black inside, up to its rim")
		self.assertGreaterEqual(len([1 for r, h in self.about((1.5, 4), "fixed", black) if abs(r - 0.806) < 1e-3]), 8 * 4, "its outside striped black")
		self.assertTrue([1 for r, h in self.about((1.5, 4), "deep", black) if abs(h - 0.155) < 1e-3], "its top striped black")

	def test_a_cover_is_a_hollow_cap_and_a_fence_two_plates(self):
		lid = [q for q, owner, _ in self.vertices if owner == "lid"]
		self.assertAlmostEqual(max(q[2] for q in lid), 0.6, 3)
		self.assertAlmostEqual(max(q[0] for q in lid) - min(q[0] for q in lid), 0.8, 3)
		self.assertAlmostEqual(max(q[1] for q in lid), 3 + 1.6, 3)
		self.assertLess(max(q[2] for q in lid if q[1] > 4.55), 0.6 * 0.75, "its free end rounded down")
		self.assertTrue([1 for q in lid if abs(q[2] - (0.6 - 0.045)) < 1e-3], "its underside a wall's thickness under its top")
		plates = [q for q, owner, c in self.vertices if owner == "fixed" and c == (200, 30, 30) and 5 < q[0] < 7 and 3 < q[1] < 5]
		self.assertAlmostEqual(max(q[2] for q in plates), 0.7, 3)
		self.assertEqual([q for q in plates if abs(q[0] - 6) < 0.37], [], "open between its plates")
		for side in (-1, 1):
			self.assertTrue([1 for q in plates if abs(q[0] - (6 + side * 0.4)) < 0.03 and q[2] > 0.69], side)

	def test_a_dome_lamp_is_round_in_a_bare_collar_and_says_so(self):
		lamp = self.points["cockpit"]["lamps"]["globe"]
		self.assertTrue(lamp["round"])
		lens = self.about((8, 4), "fixed", (90, 200, 90))
		self.assertAlmostEqual(max(r for r, _ in lens), 0.15, 3)
		self.assertAlmostEqual(max(h for _, h in lens), 0.1, 3)
		self.assertGreaterEqual(len([1 for r, h in self.about((8, 4), "fixed") if abs(r - 0.2) < 1e-3]), 24, "its collar")

	def test_a_knob_steps_up_to_a_rim_inside_its_edge(self):
		own = self.about((10, 4), "stepped")
		self.assertAlmostEqual(max(h for _, h in own), 0.55, 3)
		self.assertAlmostEqual(max(r for r, h in own if h > 0.32), 0.6, 3)
		self.assertAlmostEqual(min(r for r, h in own if h > 0.32), 0.4, 3)
		self.assertAlmostEqual(max(r for r, h in own), 0.8, 3)

	def test_a_blade_and_a_bar_are_flat_and_lettered_in_black(self):
		legends = {l["text"]: l for l in self.points["cockpit"]["legends"]}
		for text, joint in (("TRIAL", "flag"), ("UPPER", "slab"), ("LOWER", "slab")):
			self.assertEqual((legends[text]["group"], legends[text]["joint"]), ("stencil", joint), text)
		flag = [(q, c) for q, owner, c in self.vertices if owner == "flag"]
		self.assertTrue({(194, 155, 59), (40, 41, 42)} <= {c for _, c in flag}, "yellow, striped black")
		slab = [q for q, owner, _ in self.vertices if owner == "slab"]
		self.assertAlmostEqual(max(q[0] for q in slab) - min(q[0] for q in slab), 3.0, 3)
		rows = [q for q in slab if abs(q[0] - 9) > 0.3]
		self.assertAlmostEqual(max(q[1] for q in rows) - min(q[1] for q in rows), 0.8, 3)
		self.assertAlmostEqual(max(q[2] for q in rows) - min(q[2] for q in rows), 0.4, 3)
		self.assertGreater(legends["UPPER"]["at"][0], legends["LOWER"]["at"][0], "the first line the upper: nearer the face's top, which lies forward")

	def test_a_blades_stripes_cross_it_whole_and_its_plate_stops_short_of_its_tip(self):
		# as (across, along from the pivot, out): the handle runs forward from (4.5, 12), 0.8 in wide
		own = [((q[0] - 4.5, 12 - q[1], q[2]), c) for q, owner, c in self.vertices if owner == "banner"]
		yellow, black = [q for q, c in own if c == (194, 155, 59)], [q for q, c in own if c == (40, 41, 42)]
		self.assertAlmostEqual(max(q[1] for q in yellow), 4.0, 2)   # the plate 0.8 of its 5 in, the black bar bare from there
		self.assertAlmostEqual(max(q[1] for q in black), 5.0, 2)
		top = max(q[2] for q in black)
		self.assertGreater(top, max(q[2] for q in yellow))
		marks = {}
		for q in black:
			if top - q[2] < 1e-4:
				marks.setdefault(round(q[0], 2), set()).add(round(q[1], 3))
		# each stripe reaches a quarter of the plate in from both its edges, the far end on the near end's own line
		self.assertEqual(sorted(marks), [-0.38, -0.19, 0.19, 0.38])
		self.assertGreaterEqual(len(marks[-0.19]), 6)
		near, far = sorted((marks[-0.19], marks[0.19]), key=min)
		self.assertGreaterEqual(len(far), 4)
		for along in far:
			self.assertLess(min(abs(along - 0.384 * math.tan(math.radians(30)) - n) for n in near), 0.005, along)
		self.assertLessEqual(max(max(m) for m in marks.values()), 4.0)

	def test_a_blades_bar_starts_at_the_end_of_its_bulb(self):
		# its sides run on from the bulb's, not along them under it: laid over each other they bake black
		import numpy as np
		import check
		positions, triangles, _, _ = self.mesh("panels")
		faces = np.array([[p[2] / INCH + 6, (456 - 300) - p[0] / INCH, p[1] / INCH + 105 - 50] for p in positions])[np.array(triangles)]
		side = faces[(np.abs(np.abs(faces[:, :, 0] - 1) - 0.4) < 1e-4).all(1) & (faces[:, :, 1] < 8).all(1)]   # the flag's two sides, forward of its pivot
		self.assertGreaterEqual(len(side), 8)   # the bulb's and the bar's, two triangles each
		self.assertLess(check.layered(side), 0.002)

	def test_an_unknown_bat_is_refused(self):
		layout = json.loads(json.dumps(SHAPES))
		layout["modules"]["shapes"]["parts"][0]["bat"] = "spoon"
		path = Path(tempfile.mkdtemp(prefix="bat")) / "bat.json"
		path.write_text(json.dumps(layout))
		with self.assertRaises(AssertionError) as caught:
			build("--layout", str(path))
		self.assertIn("bat spoon is none of", str(caught.exception))


class RestsTest(unittest.TestCase):
	def test_a_rest_or_a_hold_outside_its_controls_travel_fails_the_build(self):
		face = {"corners": [[208, 140, -3], [208, 140, 3], [212, 132, 3], [212, 132, -3]], "parts": [
			{"kind": "toggle", "name": "lone_toggle", "at": [1, 1], "positions": 2},
			{"kind": "guard", "name": "lone_guard", "at": [3, 1], "size": [1, 1], "holds": ["lone_toggle", 1]}]}
		folder = Path(tempfile.mkdtemp(prefix="rests"))
		for name, change in (("rest", {"rests": {"joints": {"lone_toggle": {"rest": 2}}}}), ("spring", {"rests": {"joints": {"lone_toggle": {"rest": 0, "springs": [0]}}}}),
				("name", {"rests": {"joints": {"lone_missing": {"rest": 0}}}}), ("hold", {})):
			module = json.loads(json.dumps(face))
			if name == "hold":
				module["parts"][1]["holds"] = ["lone_toggle", 2]
			layout = folder / f"{name}.json"
			layout.write_text(json.dumps({"modules": {"lone": module}, "finishes": LAYOUT["finishes"], **change}))
			with self.assertRaises(AssertionError, msg=name) as caught:
				build("--layout", str(layout))
			self.assertIn("ValueError", str(caught.exception), name)


class RefusedTest(unittest.TestCase):
	# A layout the build refuses, saying what is wrong: an arch whose glass
	# line has another count of points than its bow, or that repeats a point
	# (its legs' feet included), and a stick switch whose point lies inside
	# none of the grip's solids
	def refused(self, name, part, spec):
		folder = Path(tempfile.mkdtemp(prefix="refused"))
		layout = folder / f"{name}.json"
		layout.write_text(json.dumps({"modules": {}, "finishes": LAYOUT["finishes"], part: spec}))
		with self.assertRaises(AssertionError, msg=name) as caught:
			build("--layout", str(layout))
		self.assertIn("ValueError", str(caught.exception), name)
		return str(caught.exception)

	def test_an_arch_whose_lines_differ_in_count_is_refused(self):
		arch = json.loads(json.dumps(LAYOUT["arch"]))
		arch["glass"].insert(3, [348, 209.5, -3])
		self.assertIn("the arch's bow has 7 points and its glass line 8", self.refused("count", "arch", arch))

	def test_an_arch_repeating_a_point_is_refused(self):
		arch = json.loads(json.dumps(LAYOUT["arch"]))
		arch["bow"][2] = list(arch["bow"][3])
		self.assertIn("the arch's bow line repeats its point [350, 210, 0] (its points 3 and 4", self.refused("repeat", "arch", arch))
		# a leg's foot on its first point
		arch = json.loads(json.dumps(LAYOUT["arch"]))
		arch["foot"] = arch["glass"][0][1]
		self.assertIn("the arch's bow line repeats its point [350, 200, -10] (its points 0 and 1", self.refused("foot", "arch", arch))

	def test_an_arch_whose_face_or_inner_face_closes_on_the_glass_or_runs_aft_at_the_crown_is_refused(self):
		arch = json.loads(json.dumps(LAYOUT["arch"]))
		arch["crown"]["depth"] = 0.05
		self.assertIn("the arch's inner face reaches 0.05 in under the glass at the crown", self.refused("under", "arch", arch))
		arch = json.loads(json.dumps(LAYOUT["arch"]))
		arch["crown"]["depth"] = 1.3
		self.assertIn("the arch's inner face reaches 1.3 in under the glass at the crown: it must lie between twice the inset and the face's depth there", self.refused("deeper", "arch", arch))
		arch = json.loads(json.dumps(LAYOUT["arch"]))
		arch["crown"]["face"]["depth"] = 0.05
		self.assertIn("the arch's face hangs 0.05 in from the bow at the crown", self.refused("face", "arch", arch))
		arch = json.loads(json.dumps(LAYOUT["arch"]))
		arch["crown"]["face"]["blend"] = [0.9, 0.8]
		self.assertIn("the arch's crown face blend runs from 0.9 to 0.8 of the inward's downward share", self.refused("blend", "arch", arch))
		arch = json.loads(json.dumps(LAYOUT["arch"]))
		arch["crown"]["run"] = 0
		self.assertIn("the arch's inner face runs 0 in forward of the bow at the crown", self.refused("run", "arch", arch))
		arch = json.loads(json.dumps(LAYOUT["arch"]))
		arch["band"] = {"width": arch["depth"] + 0.1, "proud": 0.02, "finish": arch["flange"]}
		self.assertIn("in wide: it must lie between the inset and the face's depth on the legs", self.refused("band", "arch", arch))

	def test_a_grip_lean_of_more_than_three_values_is_refused(self):
		stick = json.loads(json.dumps(LAYOUT["stick"]))
		stick["grip"]["lean"] = stick["grip"]["lean"] + [10, 5]
		self.assertIn("the stick's grip leans by forward, sideways and an optional turn, not", self.refused("lean", "stick", stick))

	def test_a_surface_whose_lines_differ_in_count_without_samples_is_refused(self):
		# with no samples to resample them to, the two lines pair point by point
		surfaces = {"uneven": {"a": [[330, 140, 20], [335, 141, 20], [340, 141, 20]], "b": [[330, 130, 20], [340, 130, 20]]}}
		self.assertIn("layout.panel surfaces uneven: its lines pair point by point, but a has 3 points and b 2", self.refused("uneven", "surfaces", surfaces))

	def test_a_stick_switch_off_the_grip_is_refused(self):
		stick = json.loads(json.dumps(LAYOUT["stick"]))
		stick["switches"].append({"name": "trial_far", "facing": "ahead", "at": [2, 5, 0], "radius": 0.15})
		self.assertIn("the stick's switch trial_far: its point [2, 5, 0] lies inside none of the grip's solids", self.refused("switch", "stick", stick))


class PartsTest(unittest.TestCase):
	def test_the_comparison_builds_each_control_a_node_of_its_own(self):
		document, _, points = build("--prototype", "--parts")
		self.assertNotIn("skins", document)
		names = {n["name"] for n in document["nodes"]}
		self.assertTrue(set(points["joints"]) <= names)
		self.assertEqual(sum(len(m["primitives"]) for m in document["meshes"]), len(points["joints"]) + 1)



class SizesTest(unittest.TestCase):
	# The ring sizes (cockpit.py Cockpit.sizes()) from the grips' radii, without
	# Blender: python3 -m unittest test_cockpit.SizesTest. Groups are cut only
	# in a gap of 5% or more between neighbouring radii: three groups where
	# there are two such gaps or more, else a group either side of each gap
	@classmethod
	def setUpClass(cls):
		import ast, itertools
		tree = ast.parse((HERE / "cockpit.py").read_text())
		owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Cockpit")
		found = [n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == "sizes"]
		space = {"math": math, "itertools": itertools}
		exec(compile(ast.Module(body=found, type_ignores=[]), "cockpit.py", "exec"), space)
		cls.function = staticmethod(space["sizes"])

	def sized(self, radii):
		# the sizes for grips of these radii, and each grip's size in order
		import types
		grips = {f"grip{k}": {"radius": r} for k, r in enumerate(radii)}
		out = self.function(types.SimpleNamespace(grips=grips))
		return out, [grips[f"grip{k}"]["size"] for k in range(len(radii))]

	def held(self, out, radii, given):
		# every grip within its ring and its bound, the bounds between the groups' rings
		for r, size in zip(radii, given):
			self.assertLessEqual(r, out[size]["radius"] + 1e-9)
			if out[size]["bound"] is not None:
				self.assertLessEqual(r, out[size]["bound"])
		self.assertEqual(sum(s["bound"] is None for s in out.values()), 1)

	def test_two_wide_gaps_make_three_sizes(self):
		radii = [0.005, 0.0051, 0.0052, 0.008, 0.0081, 0.012]
		out, given = self.sized(radii)
		self.assertEqual(given, ["small"] * 3 + ["medium"] * 2 + ["large"])
		self.held(out, radii, given)

	def test_one_wide_gap_makes_two_sizes(self):
		radii = [0.005, 0.0051, 0.0052, 0.008, 0.0081]
		out, given = self.sized(radii)
		self.assertEqual(given, ["medium"] * 3 + ["large"] * 2)
		self.assertEqual(set(out), {"medium", "large"})
		self.assertAlmostEqual(out["medium"]["bound"], math.sqrt(0.0052 * 0.008), 5)
		self.held(out, radii, given)

	def test_no_wide_gap_makes_one_size(self):
		radii = [0.005, 0.0051, 0.0052, 0.0053]
		out, given = self.sized(radii)
		self.assertEqual(given, ["large"] * 4)
		self.assertEqual(out, {"large": {"radius": 0.0053, "bound": None}})

	def test_one_grip_makes_one_size_and_none_makes_none(self):
		self.assertEqual(self.sized([0.006]), ({"large": {"radius": 0.006, "bound": None}}, ["large"]))
		self.assertEqual(self.sized([]), ({}, []))


class PaintTest(unittest.TestCase):
	# The panels' paint over their bakes (cockpit.py painted()), without
	# Blender: PYTHONPATH=. python3 -m unittest test_cockpit.PaintTest
	@classmethod
	def setUpClass(cls):
		import ast, sys
		import numpy
		sys.path.insert(0, str(HERE))
		tree = ast.parse((HERE / "cockpit.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("lattice", "noise", "spread", "linear", "weave", "weathered", "painted", "surfaced", "normalled")]
		cls.space = {"np": numpy, "math": math, "INCH": 0.0254, "FINISHES": {"black": [48, 51, 53], "grey": [131, 135, 141], "cushion": [93, 90, 80], "red": [163, 18, 27], "screw": [174, 175, 174]}}
		exec(compile(ast.Module(body=found, type_ignores=[]), "cockpit.py", "exec"), cls.space)
		cls.spec = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]["paint"]
		cls.names = sorted(cls.space["FINISHES"])
		cls.np = numpy

	def baked(self, finish, occlusion=1.0, cavity=1.0, edge=0.0, normal=(0.0, 1.0, 0.0), n=64):
		# a flat patch n texels square, a millimetre a texel, facing `normal`
		# (sideways: no dust settles on it for facing up), all of `finish`,
		# each bake the given value; `edge` the share of a right-angled edge's
		# turn the bevel's normal takes (one less its cosine, 0.29 at the edge)
		np = self.np
		j, i = np.mgrid[0:n, 0:n].astype(float)
		where = np.stack([i * 0.001, np.zeros_like(i), j * 0.001], -1) if normal[1] else np.stack([i * 0.001, j * 0.001, np.zeros_like(i)], -1)
		z = 1.0 - edge * self.spec["wear"]["edge"]
		bevel = (0.5 + 0.5 * math.sqrt(max(0.0, 1.0 - z * z)), 0.5, 0.5 + 0.5 * z)
		return {"finish": np.full((n, n), self.names.index(finish) + 1.0), "where": where, "normal": np.broadcast_to(np.array(normal), (n, n, 3)).copy(),
			"occlusion": np.full((n, n), occlusion), "cavity": np.full((n, n), cavity), "bevel": np.broadcast_to(np.array(bevel), (n, n, 3)).copy()}

	def paint(self, finish, spec=None, **bakes):
		# the patch's paint (baked()) in linear light
		np = self.np
		out = self.space["painted"](self.baked(finish, **bakes), self.names, spec or self.spec)
		return np.where(out <= 0.04045, out / 12.92, ((out + 0.055) / 1.055) ** 2.4)

	def surface(self, finish, spec=None, **bakes):
		# the patch's surface map (surfaced()): its occlusion, roughness and metalness
		return self.space["surfaced"](self.baked(finish, **bakes), self.names, spec or self.spec)

	def test_each_finish_takes_its_own_roughness_and_metalness(self):
		# open and flat, nothing rubbed or dusted: the lusterless paints
		# matte, the bare metal smoother and partly metallic; nothing
		# occluding it
		surface = self.spec["surface"]
		for name in ("black", "grey", "red", "screw"):
			got = self.surface(name).reshape(-1, 3).mean(0)
			want = (1.0, surface["roughness"][name], surface["metalness"].get(name, 0.0))
			for g, w in zip(got, want):
				self.assertAlmostEqual(float(g), w, places=6, msg=name)
		self.assertLess(surface["roughness"]["screw"], surface["roughness"]["black"])

	def test_the_red_carries_the_occlusion_alone(self):
		# the bake's occlusion in the red, whatever the finish; its roughness
		# and metalness as they are in the open
		np = self.np
		for name in ("black", "screw"):
			shut, open_ = self.surface(name, occlusion=0.3), self.surface(name, occlusion=1.0)
			self.assertTrue(np.allclose(shut[..., 0], 0.3), name)
			self.assertTrue(np.allclose(shut[..., 1:], open_[..., 1:]), name)

	def test_a_rubbed_edge_is_smoother_on_the_finishes_that_wear_alone(self):
		# the edge rubbed toward `worn` by the share its colour wears by
		np = self.np
		edge, flat = self.surface("black", edge=1.0)[..., 1], self.surface("black", edge=0.0)[..., 1]
		self.assertLess(float(edge.mean()), float(flat.mean()) - 0.05)
		self.assertGreaterEqual(float(edge.min()), self.spec["surface"]["worn"] - 1e-9)
		self.assertTrue(np.allclose(self.surface("red", edge=1.0), self.surface("red", edge=0.0)))

	def test_dust_in_a_hollow_roughens_the_surface(self):
		up = (0.0, 0.0, 1.0)
		hollow, open_ = self.surface("red", cavity=0.0, normal=up)[..., 1], self.surface("red", cavity=1.0, normal=up)[..., 1]
		self.assertGreater(float(hollow.mean()), float(open_.mean()) + 0.05)
		self.assertLessEqual(float(hollow.max()), self.spec["surface"]["dust"] + 1e-9)

	def test_a_finish_without_a_roughness_is_refused(self):
		spec = {**self.spec, "surface": {**self.spec["surface"], "roughness": {k: v for k, v in self.spec["surface"]["roughness"].items() if k != "grey"}}}
		with self.assertRaises(ValueError) as caught:
			self.surface("black", spec=spec)
		self.assertIn("no roughness for the finishes ['grey']", str(caught.exception))

	def test_every_finish_the_facts_colour_has_a_roughness(self):
		# a draft bakes no surface map, so a finish given a colour and no
		# roughness would first fail the painted build
		colours = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]["finishes"]["colours"]
		self.assertEqual(sorted(set(colours) - set(self.spec["surface"]["roughness"])), [])

	def bumps(self, finish, **bakes):
		# the patch's normal map (normalled()), decoded to unit vectors
		return 2.0 * self.space["normalled"](self.baked(finish, **bakes), self.names, self.spec) - 1.0

	def test_the_paint_carries_no_occlusion(self):
		# the engine shades the sky's light by the surface map's occlusion
		# (model.ts sky): the paint is the same wherever the bake saw nothing
		for name in ("black", "grey"):
			dark, open_ = self.paint(name, occlusion=0.0), self.paint(name, occlusion=1.0)
			self.assertTrue(self.np.allclose(dark, open_), name)

	def test_each_finish_keeps_its_measured_colour_on_average(self):
		for name in ("black", "grey"):
			got = self.paint(name).reshape(-1, 3).mean(0)
			want = self.space["linear"](self.space["FINISHES"][name])
			for g, w in zip(got, want):
				self.assertAlmostEqual(g / w, 1.0, delta=0.06, msg=name)

	def test_a_finish_varies_by_its_grain_and_mottle_but_not_beyond_them(self):
		np = self.np
		for name in ("black", "grey"):
			lum = self.paint(name).mean(-1)
			spread = float(lum.std() / lum.mean())
			self.assertGreater(spread, 0.005, name)
			self.assertLess(spread, self.spec["grain"]["spread"][name] + self.spec["mottle"]["spread"], name)

	def test_the_grain_alone_gives_each_finish_its_measured_spread(self):
		# with the mottle stilled, a flat open patch's tone spreads as much as
		# the photo's paint did (layout.panel paint grain, 4 px means of
		# c30798309): the noise scaled to that spread, not its own
		still = {**self.spec, "mottle": {**self.spec["mottle"], "spread": 0.0}}
		for name in ("black", "grey"):
			lum = self.paint(name, spec=still).mean(-1)
			self.assertAlmostEqual(float(lum.std() / lum.mean()), self.spec["grain"]["spread"][name], delta=0.25 * self.spec["grain"]["spread"][name], msg=name)

	def test_wear_lightens_the_convex_edges_of_the_finishes_that_wear_alone(self):
		edge, flat = self.paint("black", edge=1.0), self.paint("black", edge=0.0)
		self.assertGreater(float(edge.mean()), 1.3 * float(flat.mean()))
		red_edge, red_flat = self.paint("red", edge=1.0), self.paint("red", edge=0.0)
		self.assertTrue(self.np.allclose(red_edge, red_flat))

	def test_an_edge_in_a_hollow_does_not_wear(self):
		# a concave edge: the cavity's rays meet the faces beside it
		hollow, flat = self.paint("black", edge=1.0, cavity=0.5), self.paint("black", edge=0.0, cavity=0.5)
		self.assertTrue(self.np.allclose(hollow, flat))

	def test_dust_settles_on_what_faces_up_the_most_in_the_hollows_and_none_on_a_wall(self):
		up, tilted = (0.0, 0.0, 1.0), (0.0, 0.8, 0.6)
		hollow, open_ = self.paint("black", cavity=0.4, normal=up), self.paint("black", cavity=1.0, normal=up)
		self.assertGreater(float(hollow.mean()), 1.2 * float(open_.mean()))
		# the open patch facing up, with and without the share that settles
		# in patches on what faces up
		bare = self.paint("black", normal=up, spec={**self.spec, "dust": {**self.spec["dust"], "up": 0.0}})
		self.assertGreater(float(open_.mean()), 1.03 * float(bare.mean()))
		# a wall's hollow as clean as its open face: the bezels' black between
		# the displays' buttons; a face half turned up between the two
		clean = self.paint("black", cavity=1.0, spec={**self.spec, "dust": {**self.spec["dust"], "amount": 0.0}})
		self.assertTrue(self.np.allclose(self.paint("black", cavity=0.4), clean))
		self.assertTrue(self.np.allclose(self.paint("black", cavity=1.0), clean))
		half = self.paint("black", cavity=0.4, normal=tilted)
		self.assertGreater(float(half.mean()), 1.05 * float(clean.mean()))
		self.assertLess(float(half.mean()), 0.95 * float(hollow.mean()))

	def test_the_weave_marks_the_cushions_alone(self):
		cushion = self.paint("cushion").mean(-1)
		plain = self.paint("cushion", spec={**self.spec, "weave": {**self.spec["weave"], "depth": 0.0}}).mean(-1)
		self.assertGreater(float(cushion.std() / cushion.mean()), 1.1 * float(plain.std() / plain.mean()))
		grey = self.paint("grey", spec={**self.spec, "weave": {**self.spec["weave"], "finishes": ["cushion", "grey"]}}).mean(-1)
		self.assertTrue(self.np.allclose(self.paint("grey").mean(-1), self.paint("grey", spec={**self.spec, "weave": {**self.spec["weave"], "depth": 0.0}}).mean(-1)))
		self.assertFalse(self.np.allclose(grey, self.paint("grey").mean(-1)))
		# its cells repeat at the pitch: the patch's columns' means, a
		# millimetre apart, correlate most at the pitch's lag
		np = self.np
		columns = cushion.mean(0) - cushion.mean()
		lags = range(4, 15)
		best = max(lags, key=lambda k: float(np.dot(columns[:-k], columns[k:])) / (len(columns) - k))
		self.assertAlmostEqual(best * 0.001, self.spec["weave"]["pitch"] * 0.0254, delta=0.0015)

	def test_it_paints_the_same_every_run(self):
		self.assertTrue(self.np.array_equal(self.paint("grey", edge=0.5, cavity=0.9), self.paint("grey", edge=0.5, cavity=0.9)))

	def test_a_band_of_rows_at_a_time_paints_as_the_whole_atlas_at_once(self):
		# two islands of cushion and grey 2 m apart on the jet, uncovered rows
		# and a column between them and round them, every bake varying: the
		# paint and the normal map a few rows at a time (finish.bands()) are
		# the same to the bit as in one band
		import finish
		np = self.np
		rng = np.random.default_rng(5)
		j, i = np.mgrid[0:45, 0:30].astype(float)
		where = np.stack([i * 0.001, j * 0.0012, 0.0003 * np.sin(i / 3.0)], -1)
		where[23:, :, 0] += 2.0
		surface = np.where(j < 23, self.names.index("cushion") + 1.0, self.names.index("grey") + 1.0)
		surface[20:26], surface[:, 14], surface[:2], surface[-2:] = 0.0, 0.0, 0.0, 0.0
		baked = {"finish": surface, "where": where, "normal": np.broadcast_to(np.array([0.0, 0.3, 0.95]), (45, 30, 3)).copy(),
			"occlusion": rng.uniform(0.3, 1.0, (45, 30)), "cavity": rng.uniform(0.7, 1.0, (45, 30)), "bevel": np.clip(0.5 + rng.normal(0.0, 0.05, (45, 30, 3)) + [0.0, 0.0, 0.45], 0.0, 1.0)}
		whole, normals = self.space["painted"](baked, self.names, self.spec), self.space["normalled"](baked, self.names, self.spec)
		band = finish.BAND
		try:
			finish.BAND = 4
			self.assertTrue(np.array_equal(self.space["painted"](baked, self.names, self.spec), whole))
			self.assertTrue(np.array_equal(self.space["normalled"](baked, self.names, self.spec), normals))
		finally:
			finish.BAND = band

	def test_the_normal_map_carries_the_bevels_turn_and_is_flat_on_a_flat_face(self):
		np = self.np
		flat = self.bumps("black")
		self.assertTrue(np.allclose(flat, (0.0, 0.0, 1.0), atol=0.01))
		turned = self.bumps("black", edge=1.0)
		self.assertAlmostEqual(float(turned[..., 2].mean()), 1.0 - self.spec["wear"]["edge"], delta=0.01)

	def test_the_normal_map_raises_the_cushions_weave_alone(self):
		# the weave's pads and grooves tilt the cushion's normals about the face,
		# both ways along each axis; the grey beside it stays flat
		np = self.np
		cushion = self.bumps("cushion")
		self.assertGreater(float(np.abs(cushion[..., 0]).max()), 0.05)
		self.assertGreater(float(np.abs(cushion[..., 1]).max()), 0.05)
		self.assertLess(abs(float(cushion[..., 0].mean())), 0.02)
		self.assertTrue(np.allclose(self.bumps("grey"), (0.0, 0.0, 1.0), atol=0.01))
		self.assertTrue(np.allclose(np.linalg.norm(cushion, axis=-1), 1.0, atol=0.02))


# A driver that loads cockpit.py as a module (its main() does not run) and
# writes what simple() and figure() return, in inches: run inside Blender
DRIVER = r"""
import json, sys
sys.path.insert(0, %(here)r)
import bpy
from mathutils import Vector
import cockpit as d
args = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
layout = json.loads(open(args[1]).read()) if args[1] != "-" else None
c = d.assembled(layout)
def st(v):
	return [d.ORIGIN["station"] - v[0] / d.INCH, v[2] / d.INCH + d.ORIGIN["waterline"], -v[1] / d.INCH]
rests = {}
for j in c.joints.values():
	if "rest" in j:
		rests.setdefault(j["drive"], j["rest"])
shown = lambda bone: bone == "fixed" or d.posed(c, bone, lambda drive: rests.get(drive, 0)) is not None
out = {"simple": {}, "triangles": sum(sum(len(f) - 2 for f in fs) for e in c.pieces.values() for _, fs, bone, _ in e if shown(bone)),
	"hidden": sum(sum(len(f) - 2 for f in fs) for e in c.pieces.values() for _, fs, bone, _ in e if not shown(bone))}
for smallest in (0.0, 1.0, 1e6):
	groups = d.simple(c, smallest)
	out["simple"][str(smallest)] = {g: {m: {"vertices": [st(v) for v in vs], "triangles": sum(len(f) - 2 for f in fs)} for m, (vs, fs, fi) in mats.items()} for g, mats in groups.items()}
out["posed"] = {}
for name in args[2].split(","):
	if not name:
		continue
	corner = max((Vector(v) for entries in c.pieces.values() for e in entries if e[2] == name for v in e[0]), key=lambda v: (v - c.hinges[name]).length)
	move = d.posed(c, name, lambda drive: rests.get(drive, 0))
	out["posed"][name] = {"rest": st(move @ corner), "built": st(corner)}
if layout is None:
	pieces, info = d.figure(c, d.FACTS["layout"]["pilot"])
	out["figure"] = {"vertices": [st(v) for vs, fs, f in pieces for v in vs], "finishes": sorted({f for _, _, f in pieces}),
		"eye": st(info["eye"]), "stick": st(info["stick"]), "throttle": st(info["throttle"]), "seat": list(info["seat reference"])}
	# the middle of the two throttles' tops where they rest (their highest eighth)
	levers = sorted(d.rested(c, ("throttle_left", "throttle_right")), key=lambda p: -p.z)
	levers = levers[:len(levers) // 8]
	out["figure"]["levers"] = st(sum(levers, Vector()) / len(levers))
	parts = {name: pieces[at] for name, at in info["parts"].items()}   # each named part's first piece
	out["figure"]["parts"] = {name: [st(v) for v in vs] for name, (vs, fs, f) in parts.items()}
	out["figure"]["triangles"] = sum(sum(len(face) - 2 for face in fs) for _, fs, _ in pieces)
	# the seams as laid, and how far each point lies off the clothes' surface
	from mathutils.bvhtree import BVHTree
	def tree(*finishes):
		vertices, faces = [], []
		for vs, fs, f in pieces:
			if f in finishes:
				faces += [[len(vertices) + i for i in face] for face in fs]
				vertices += vs
		return BVHTree.FromPolygons(vertices, faces)
	clothes = tree("suit", "vest", "collar")
	out["seams"] = [[kind, [st(p) for p in points], max(clothes.find_nearest(p)[3] for p in points) / d.INCH] for kind, points in info["seams"]]
	# how far the suit covers each acromion, and how deep in the suit, the
	# vest or the collar each point of the harness's and hose's routes lies
	# (negative inside: a ray from it crosses the part an odd number of times)
	worn = [BVHTree.FromPolygons(*parts[name][:2]) for name in ("suit", "vest", "collar")]
	def crossings(body, p, direction):
		n, q = 0, p
		while True:
			hit = body.ray_cast(q, direction)[0]
			if hit is None:
				return n
			n, q = n + 1, hit + direction * 1e-6
	def off(body, p):
		gap = body.find_nearest(p)[3] / d.INCH
		inside = sum(crossings(body, p, v) %% 2 for v in (Vector((0, 0, 1)), Vector((0.3, 0.9, 0.2)).normalized(), Vector((0.4, -0.8, 0.3)).normalized())) >= 2
		return -gap if inside else gap
	out["figure"]["acromions"] = [off(worn[0], joints[0]) for joints in info["arms"]]
	out["figure"]["clearance"] = [min(off(body, p) for body in worn) for path, _ in info["harness"] for p in path]
	# how far each corner of his visor lies off the sight's housing (negative inside)
	unit = BVHTree.FromPolygons(*parts["sight"][:2])
	out["figure"]["sunk"] = [off(unit, p) for p in parts["visor"][0]]
	# the shade of his cloth over 12 in squares, a point a twentieth of an inch: a sleeve's side, a thigh's top, his chest
	import numpy
	a, b = (g * d.INCH for g in numpy.meshgrid(numpy.arange(0, 12, 0.05), numpy.arange(0, 12, 0.05)))
	out["figure"]["cloth"] = [d.cloth(numpy.stack(q, -1).reshape(-1, 3), d.FACTS["layout"]["pilot"]["paint"]["cloth"]).reshape(a.shape).tolist()
		for q in ((a, a * 0 + 0.25, b), (a, b, a * 0 + 0.5), (a * 0 + 0.13, a, b))]
open(args[0], "w").write(json.dumps(out))
"""


def drive(layout, posed=()):
	# runs DRIVER in Blender over a layout (None: the facts' own) and returns its JSON
	folder = Path(tempfile.mkdtemp(prefix="simple"))
	script, out = folder / "driver.py", folder / "out.json"
	script.write_text(DRIVER % {"here": str(HERE)})
	source = "-"
	if layout is not None:
		source = folder / "layout.json"
		source.write_text(json.dumps(layout))
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(out), str(source), ",".join(posed)],
		capture_output=True, text=True, timeout=900)
	if run.returncode:
		raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
	return json.loads(out.read_text())


BAND = r"""
import sys
sys.path.insert(0, %(here)r)
import bpy
import numpy as np
import cockpit as d
args = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.world = bpy.data.worlds.new("world")
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 1
material = bpy.data.materials.new("panels")
material.use_nodes = True
nodes, links = material.node_tree.nodes, material.node_tree.links
geometry, emission = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeEmission")
# a tenth of the place, within the 8-bit image's range
scale = nodes.new("ShaderNodeVectorMath")
scale.operation = "SCALE"
scale.inputs["Scale"].default_value = 0.1
links.new(geometry.outputs["Position"], scale.inputs[0])
links.new(scale.outputs["Vector"], emission.inputs["Color"])
links.new(emission.outputs["Emission"], nodes["Material Output"].inputs["Surface"])
target = nodes.new("ShaderNodeTexImage")
nodes.active = target
SIZE = 64
objects = []
# two meshes, an island each, a grid of cells 8 texels by 5 (no triangle's
# edge through a texel's centre) running across the bands' edges
for name, (left, bottom, columns, rows) in (("a", (4, 3, 3, 7)), ("b", (36, 10, 3, 10))):
	vertices, uvs, faces = [], [], []
	for j in range(rows + 1):
		for i in range(columns + 1):
			u, v = left + 8 * i, bottom + 5 * j
			vertices.append((u / 10, v / 10, 0.002 * u * v))
			uvs.append((u / SIZE, v / SIZE))
	for j in range(rows):
		for i in range(columns):
			k = j * (columns + 1) + i
			faces.append((k, k + 1, k + columns + 2, k + columns + 1))
	mesh = bpy.data.meshes.new(name)
	mesh.from_pydata(vertices, [], faces)
	layer = mesh.uv_layers.new(name="UVMap")
	for loop in mesh.loops:
		layer.data[loop.index].uv = uvs[loop.vertex_index]
	mesh.materials.append(material)
	o = bpy.data.objects.new(name, mesh)
	scene.collection.objects.link(o)
	objects.append(o)


def run():
	bpy.ops.object.select_all(action="DESELECT")
	for o in objects:
		o.select_set(True)
	bpy.context.view_layer.objects.active = objects[0]
	bpy.ops.object.bake(type="EMIT", use_clear=True, margin=3, margin_type="EXTEND")


def layers():
	out = []
	for o in objects:
		uv = np.empty(len(o.data.uv_layers.active.data) * 2, np.float32)
		o.data.uv_layers.active.data.foreach_get("uv", uv)
		out.append(uv)
	return np.concatenate(out)


before = layers()
image = bpy.data.images.new("whole", SIZE, SIZE, alpha=False, float_buffer=True)
image.colorspace_settings.name = "Non-Color"
target.image = image
run()
np.save(args[0] + "/whole.npy", d.texels(image))
byte = bpy.data.images.new("byte", SIZE, SIZE, alpha=False)
target.image = byte
run()
np.save(args[0] + "/byte.npy", d.texels(byte))
np.save(args[0] + "/banded.npy", d.banded(objects, [target], SIZE, 3, run, rows=16))
np.save(args[0] + "/bytes.npy", d.banded(objects, [target], SIZE, 3, run, rows=16, data=False))
np.save(args[0] + "/bare.npy", d.banded(objects, [target], SIZE, 0, run, rows=16))
np.save(args[0] + "/uvs.npy", np.stack([before, layers()]))
"""


class BandTest(unittest.TestCase):
	# cockpit.py banded(): a bake a band of rows at a time, each band's image
	# with the bake's margin in rows either side, gives what the whole atlas
	# baked at once does, its margin included, and leaves the UVs as they
	# were
	@classmethod
	def setUpClass(cls):
		import numpy
		folder = Path(tempfile.mkdtemp(prefix="band"))
		script = folder / "driver.py"
		script.write_text(BAND % {"here": str(HERE)})
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(folder)],
			capture_output=True, text=True, timeout=600)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = {k: numpy.load(folder / f"{k}.npy") for k in ("whole", "banded", "byte", "bytes", "bare", "uvs")}
		cls.np = numpy

	def test_the_bands_bake_what_the_whole_atlas_does(self):
		whole, banded = self.out["whole"], self.out["banded"]
		reached = whole[..., :3].any(-1)   # the faces' texels and the margin round them
		self.assertGreater(int(reached.sum()), 1000)
		self.np.testing.assert_array_equal(banded[..., :3].any(-1), reached)
		self.np.testing.assert_allclose(banded, whole, atol=1e-5)

	def test_the_bands_bake_8_bits_as_the_whole_atlas_does(self):
		# a colour bake's bands in 8 bits, as Blender keeps the whole atlas's
		whole, banded = self.out["byte"], self.out["bytes"]
		self.assertGreater(len(self.np.unique(whole)), 50)
		self.np.testing.assert_array_equal(banded, whole)

	def test_the_margin_reaches_across_the_bands_edges(self):
		# told to take no rows past its own, a band's margin at its edges
		# misses what lies past them: the islands cross the edges
		self.assertGreater(float(self.np.abs(self.out["bare"] - self.out["whole"]).max()), 1e-3)

	def test_the_uvs_are_as_they_were(self):
		before, after = self.out["uvs"]
		self.np.testing.assert_array_equal(after, before)


CLEAR = r"""
import json, sys, types
sys.path.insert(0, %(here)r)
import bpy
import numpy as np
import cockpit as d, sight
args = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.world = bpy.data.worlds.new("world")
eye = d.at(*[d.FACTS["layout"]["eye"][k] for k in ("station", "waterline")], 0.0)
vertices, faces, groups = [], [], []


def box(low, high, group, skip=()):
	base = len(vertices)
	vertices.extend((x, y, z) for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2]))
	groups.extend([group] * 8)
	for name, f in (("bottom", (0, 2, 6, 4)), ("top", (1, 5, 7, 3)), ("aft", (0, 1, 3, 2)), ("fore", (4, 6, 7, 5)), ("right", (0, 4, 5, 1)), ("left", (2, 3, 7, 6))):
		if name not in skip:
			faces.append(tuple(base + i for i in f))


# a floor of tiles 0.1 m square under the eye, a box riding a joint of the lever's (`hand`) and a box that stays, each 0.02 m over it
F = eye.z - 0.8
for i in range(8):
	for j in range(4):
		x, y = eye.x + 0.1 * i, 0.1 * (j - 2)
		base = len(vertices)
		vertices.extend([(x, y, F), (x + 0.1, y, F), (x + 0.1, y + 0.1, F), (x, y + 0.1, F)])
		groups.extend(["fixed"] * 4)
		faces.append((base, base + 1, base + 2, base + 3))
box((eye.x + 0.1, -0.1, F + 0.02), (eye.x + 0.3, 0.1, F + 0.12), "hand")
box((eye.x + 0.5, -0.1, F + 0.02), (eye.x + 0.7, 0.1, F + 0.12), "post")
mesh = bpy.data.meshes.new("panels")
mesh.from_pydata([tuple(v) for v in vertices], [], faces)
mesh.uv_layers.new(name="UVMap")
mesh.attributes.new("finish", "FLOAT", "FACE").data.foreach_set("value", [1.0] * len(faces))
material = bpy.data.materials.new("cockpit")
material.use_nodes = True
mesh.materials.append(material)
o = bpy.data.objects.new("panels", mesh)
scene.collection.objects.link(o)
for g in sorted(set(groups)):
	o.vertex_groups.new(name=g).add([i for i, x in enumerate(groups) if x == g], 1.0, "REPLACE")
spec = dict(d.FACTS["layout"]["panel"]["paint"], atlas=256, samples=32)
joints = {"lever": {"parent": "fixed"}, "hand": {"parent": "lever"}, "post": {"parent": "fixed"}}
moving = d.riding(joints, ["lever"])
out = {"moving": sorted(moving), "travelling": int(d.travelling(o, moving).sum()), "groups": groups.count("hand")}
place = lambda: [list(v.co) for v in mesh.vertices]
before = place()


def shade(clear, states=(sight.SEEN,) * 44):
	target = material.node_tree.nodes.new("ShaderNodeTexImage")
	material.node_tree.nodes.active = target
	baked = d.bakes(o, spec, target, states, clear)
	material.node_tree.nodes.remove(target)
	have = np.rint(baked["finish"]) == 1
	w = baked["where"] - np.array(eye)
	h = w[..., 2] + 0.8
	def mean(kind, x0, x1, height):
		m = have & (np.abs(w[..., 0] - (x0 + x1) / 2) < (x1 - x0) / 2) & (np.abs(w[..., 1]) < 0.09) & (np.abs(h - height) < 0.002)
		return [float(baked[kind][m].mean()), int(m.sum())]
	return {k: {"hand floor": mean(k, 0.11, 0.29, 0.0), "post floor": mean(k, 0.51, 0.69, 0.0), "open floor": mean(k, 0.35, 0.45, 0.0), "hand under": mean(k, 0.11, 0.29, 0.02), "post under": mean(k, 0.51, 0.69, 0.02)} for k in ("occlusion", "cavity")}


out["rest"] = shade(None)
out["clear"] = shade(lambda: d.cleared([o], moving))
out["restored"] = place() == before
# the box that stays, left out as if nothing saw it, the other seen in a mirror alone, and the first tile kept for its shade
out["cut"] = shade(None, [sight.SHADE] + [sight.SEEN] * 31 + [sight.GLIMPSED] * 6 + [sight.OUT] * 6)
def share(p):
	points = [mesh.uv_layers.active.data[i].uv for i in p.loop_indices]
	return (abs(sum(a.x * b.y - b.x * a.y for a, b in zip(points, points[1:] + points[:1]))) / 2 / p.area) ** 0.5 * (p.center - eye).length
out["sharp"] = [share(p) for p in mesh.polygons[:38]]
out["corners"] = [sorted({tuple(mesh.uv_layers.active.data[i].uv) for i in p.loop_indices}) for p in mesh.polygons]
try:
	with d.cleared([o], moving):
		out["lifted"] = max(v[2] for v in place()) - max(v[2] for v in before)
		raise KeyError
except KeyError:
	out["restored after a fault"] = place() == before
out["keys"] = [d.keyed(o, [o], spec).hex(), d.keyed(o, [o], spec, moving).hex(), d.keyed(o, [o], spec, {"post"}).hex()]
# two warped faces side by side under the eye, alike but for the corner their lists start at, so that one is cut into
# triangles along the line between its high corners, a ridge, and the other between its low ones, a dip; and over each a
# lid that the ridge alone stands through
vertices, faces = [], []
for y, start in ((-0.2, 0), (0.2, 1)):
	base = len(vertices)
	corners = [(-1, -1, 0.02), (1, -1, -0.02), (1, 1, 0.02), (-1, 1, -0.02)]
	vertices += [(eye.x + 0.1 * i, y + 0.1 * j, F + h) for i, j, h in corners] + [(eye.x + 0.14 * i, y + 0.14 * j, F + 1.4 * h + 0.005) for i, j, h in corners] + [(eye.x, y, F + 0.005)]
	faces += [tuple(base + (k + start) %% 4 for k in range(4))] + [(base + 4 + k, base + 4 + (k + 1) %% 4, base + 8) for k in range(4)]
warped = bpy.data.meshes.new("warped")
warped.from_pydata(vertices, [], faces)
o = bpy.data.objects.new("warped", warped)
o.vertex_groups.new(name="fixed").add(range(len(vertices)), 1.0, "REPLACE")
warped.calc_loop_triangles()
out["cuts"] = [sorted(max(vertices[i][2] for i in e) > F for e in [set(a.vertices) & set(b.vertices)])[0] for a, b in [[t for t in warped.loop_triangles if t.polygon_index == p] for p in (0, 5)]]
sight.LOOKS, sight.BROAD = 0, 0.05
out["warped"] = d.sighted(types.SimpleNamespace(joints={}, hinges={}, mirrors=[]), [o])[0]
open(args[0], "w").write(json.dumps(out))
"""


class ClearTest(unittest.TestCase):
	# The parts that travel far (cockpit.py riding(), travelling(), cleared(),
	# layout.panel paint clear: the throttles) leave no shade baked on what
	# they stand over at rest: a floor under two boxes, one riding a joint of
	# a lever set aside, one that stays
	@classmethod
	def setUpClass(cls):
		folder = Path(tempfile.mkdtemp(prefix="clear"))
		script, out = folder / "driver.py", folder / "out.json"
		script.write_text(CLEAR % {"here": str(HERE)})
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(out)], capture_output=True, text=True, timeout=600)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads(out.read_text())

	def test_what_rides_a_joint_goes_with_it(self):
		self.assertEqual(self.out["moving"], ["hand", "lever"])
		self.assertEqual(self.out["travelling"], self.out["groups"])
		self.assertAlmostEqual(self.out["lifted"], 10.0, 4)

	def test_the_floor_under_it_is_baked_open_and_nothing_else_changes(self):
		rest, clear = self.out["rest"], self.out["clear"]
		for v in (*rest["occlusion"].values(), *clear["occlusion"].values()):
			self.assertGreater(v[1], 20, "texels")
		self.assertLess(rest["occlusion"]["hand floor"][0], 0.4)
		self.assertGreater(clear["occlusion"]["hand floor"][0], 0.85)
		for part in ("post floor", "hand under", "post under"):
			self.assertAlmostEqual(clear["occlusion"][part][0], rest["occlusion"][part][0], delta=0.05, msg=part)
			self.assertLess(clear["occlusion"][part][0], 0.4, part)

	def test_a_face_nothing_sees_takes_no_texels_and_still_shades_the_bakes(self):
		cut, rest, corners = self.out["cut"]["occlusion"], self.out["rest"]["occlusion"], self.out["corners"]
		self.assertEqual(cut["post under"][1], 0)   # no texel of the box left out
		self.assertAlmostEqual(cut["post floor"][0], rest["post floor"][0], delta=0.05)   # the floor under it as dark
		self.assertEqual(corners[38:], [[[-1, -1]]] * 6)   # which the build takes off (trimmed())
		self.assertEqual(corners[0], [[0, 0]])   # kept for its shade: one point of the atlas
		for uv in corners[1:38]:
			self.assertEqual(len(uv), 4)

	def test_a_warped_face_is_judged_as_the_file_cuts_it(self):
		# in the game the ridge stands through the lid, which hides the dip
		self.assertEqual(self.out["cuts"], [True, False])
		self.assertEqual(self.out["warped"][0], 3)
		self.assertLess(self.out["warped"][5], 2)
		self.assertEqual([self.out["warped"][k] for k in (1, 2, 3, 4, 6, 7, 8, 9)], [3] * 8)

	def test_what_only_a_mirror_shows_is_painted_small(self):
		tile, top = self.out["sharp"][10], self.out["sharp"][33]
		hidden = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]["paint"]["hidden"]
		self.assertAlmostEqual(top / tile, hidden, delta=0.2 * hidden)

	def test_every_part_goes_back_where_it_was(self):
		self.assertTrue(self.out["restored"])
		self.assertTrue(self.out["restored after a fault"])

	def test_the_key_knows_which_parts_were_set_aside(self):
		self.assertEqual(len(set(self.out["keys"])), 3)

	def test_the_facts_set_aside_joints_the_cockpit_has_over_regions_it_has(self):
		facts = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]["paint"]
		points = json.loads((HERE.parents[1] / "web/src/assets/fa18c-cockpit.json").read_text())
		self.assertLessEqual(set(facts["clear"]["joints"]), set(points["joints"]))
		self.assertLessEqual(set(facts["clear"]["regions"]), {r["name"] for r in facts["regions"]})


class LabelTest(unittest.TestCase):
	# The panels' lettering laid out in the facts (layout.panel modules'
	# legends, rules and rings) reads: no letter runs into another, into a
	# line or a switch's ring, over its panel's edge or under a knob
	CLEAR = 0.003   # inches between one piece's ink and the next at least

	@classmethod
	def setUpClass(cls):
		import numpy
		cls.np = numpy
		panel = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]
		# a module with a unit's parts beside its own
		cls.modules = {name: module | {"parts": module.get("parts", []) + panel["units"].get(module.get("unit"), {}).get("parts", [])} for name, module in panel["modules"].items()}
		font = json.loads((HERE.parents[1] / "web/src/assets/ms33558.json").read_text())
		cls.glyphs, cls.pen = font["glyphs"], font["stroke"]   # and a stroke's width, a share of the capitals' height

	def dense(self, lines, step):
		# points along each line, `step` apart at most
		np = self.np
		out = []
		for line in lines:
			q = np.array(line, float)
			out += [a + (b - a) * t for a, b in zip(q[:-1], q[1:]) for t in np.linspace(0, 1, 2 + int(np.linalg.norm(b - a) / step))] if len(q) > 1 else [q[0]]
		return np.array(out)

	def letters(self, text, at, height, out=0.0, turn=0.0):
		np, glyphs = self.np, self.glyphs
		x = -(sum(glyphs[c]["advance"] for c in text) - glyphs[text[-1]]["advance"] + glyphs[text[-1]]["width"]) / 2
		lines = []
		for c in text:
			lines += [np.array(s, float) + [x, -0.5] for s in glyphs[c]["strokes"] if len(s)]
			x += glyphs[c]["advance"]
		p, t = self.dense(lines, 0.1) * height, math.radians(turn)
		return np.array(at) + p[:, :1] * [math.cos(t), -math.sin(t)] + p[:, 1:] * [-math.sin(t), -math.cos(t)]

	def faults(self, module):
		np = self.np
		text = [(l[0], l[2], self.letters(*l)) for l in module.get("legends", []) if len(l) < 4 or l[3] < 0.05]
		turns = np.linspace(0, 2 * math.pi, 181)
		drawn = [(f"{p.get('name')}'s ring", p["ring"][1], np.array(p["at"]) + p["ring"][0] * np.stack([np.cos(turns), np.sin(turns)], 1)) for p in module.get("parts", []) if "ring" in p]
		drawn += [(f"rule {k}", height, self.dense(lines, 0.01)) for k, (lines, height) in enumerate(module.get("rules", []))]
		out = []
		for i, (a, h, p) in enumerate(text):
			for b, k, q in text[i + 1:] + drawn:
				reach = (h + k) / 2 * self.pen + self.CLEAR
				if (p.min(0) - reach < q.max(0)).all() and (q.min(0) - reach < p.max(0)).all():
					if np.linalg.norm(p[:, None] - q[None], axis=-1).min() < reach:
						out.append(f"{a} at {p.mean(0).round(2)} touches {b}")
			for panel in module.get("panels", []):
				low, high = np.array(panel["box"][:2]), np.array(panel["box"][2:])
				if (p.max(0) > low).all() and (p.min(0) < high).all() and not ((p.min(0) >= low).all() and (p.max(0) <= high).all()):
					out.append(f"{a} at {p.mean(0).round(2)} runs over the edge of the panel {panel['box']}")
			for part in module.get("parts", []):
				if part["kind"] == "knob" and np.linalg.norm(p - part["at"], axis=1).min() < max(part["radius"], part.get("skirt", [0])[0]):
					out.append(f"{a} at {p.mean(0).round(2)} lies under the knob {part['name']}")
		return out

	def test_every_label_stands_clear(self):
		counted = 0
		for name, module in self.modules.items():
			self.assertEqual(self.faults(module), [], name)
			counted += len(module.get("legends", []))
		self.assertGreater(counted, 300)

	def test_the_engine_starting_panels_switches_stand_as_the_photos_see_them(self):
		# their stations by the cockpit's photos, turned into the jet's frame: the APU's 2.1 in ahead of the crank's; the
		# APU's ON ahead of its OFF, the crank's L outboard of its R
		module = self.modules["starter"]
		top, inboard, _, aft = module["corners"]
		reach = lambda a, b: math.dist(a, b)
		station = lambda at: top[0] + (inboard[0] - top[0]) * at[0] / reach(top, inboard) + (aft[0] - top[0]) * at[1] / reach(top, aft)
		buttline = lambda at: top[2] + (inboard[2] - top[2]) * at[0] / reach(top, inboard) + (aft[2] - top[2]) * at[1] / reach(top, aft)
		parts = {p["name"]: p for p in module["parts"]}
		self.assertAlmostEqual(station(parts["auxiliary_power"]["at"]), 251.0, delta=0.2)
		self.assertAlmostEqual(station(parts["engine_crank"]["at"]), 253.1, delta=0.2)
		self.assertFalse(parts["auxiliary_power"].get("horizontal"), "the APU switch goes fore and aft")
		self.assertTrue(parts["engine_crank"]["horizontal"], "the crank goes across")
		legends = collections.defaultdict(list)
		for text, at, *_ in module["legends"]:
			legends[text].append(at)
		self.assertLess(station(legends["ON"][0]), station(parts["auxiliary_power"]["at"]))
		self.assertGreater(min(map(station, legends["OFF"])), station(parts["auxiliary_power"]["at"]))
		self.assertLess(buttline(legends["L"][0]), buttline(legends["R"][0]))

	def test_a_label_that_touches_is_found(self):
		sides = lambda **more: {"legends": [["OFF", [1.0, 1.0], 0.12]], **more}
		self.assertEqual(self.faults(sides()), [])
		for name, module in {"another": {"legends": [["OFF", [1.0, 1.0], 0.12], ["ON", [1.0, 1.11], 0.12]]},
			"ring": sides(parts=[{"kind": "toggle", "name": "t", "at": [1.0, 1.34], "ring": [0.29, 0.13]}]),
			"rule": sides(rules=[[[[[0.8, 1.07], [1.2, 1.07]]], 0.1]]),
			"edge": sides(panels=[{"box": [0.0, 0.95, 2.0, 2.0]}]),
			"knob": sides(parts=[{"kind": "knob", "name": "k", "at": [1.0, 1.4], "radius": 0.37}]),
			"skirt": sides(parts=[{"kind": "knob", "name": "k", "at": [1.0, 1.5], "radius": 0.37, "skirt": [0.55, 0.08]}])}.items():
			self.assertEqual(len(self.faults(module)), 1, name)
		# clear of each by a pen's width it stands
		self.assertEqual(self.faults(sides(parts=[{"kind": "toggle", "name": "t", "at": [1.0, 1.38], "ring": [0.29, 0.13]}, {"kind": "knob", "name": "k", "at": [1.0, 0.5], "radius": 0.37}], panels=[{"box": [0.0, 0.9, 2.0, 2.0]}])), [])


class CastingTest(unittest.TestCase):
	# casting.py: the grips' castings, solids joined and cut by their distances and meshed where the distance is
	# nought. No Blender
	@classmethod
	def setUpClass(cls):
		import sys, numpy
		sys.path.insert(0, str(HERE))
		import casting
		cls.casting, cls.np = casting, numpy

	def at(self, solids, *points):
		return self.casting.field(solids, self.np.array(points, float))

	BAR = {"solid": "rod", "from": [0, 0, 0], "to": [2, 0, 0], "radius": 0.5, "round": 0.05}

	def test_a_casting_is_one_closed_skin_facing_out(self):
		vertices, faces = self.casting.cast([self.BAR], [-0.3, -0.8, -0.8], [2.3, 0.8, 0.8], 0.1)
		edges = collections.Counter((int(a), int(b)) for q in faces for a, b in zip(q, self.np.roll(q, -1)))
		self.assertEqual(set(edges.values()), {1})
		self.assertTrue(all((b, a) in edges for a, b in edges), "each edge runs once each way")
		a, b, c, d = (vertices[faces[:, k]] for k in range(4))
		volume = (self.np.cross(a, b) * c).sum() / 6 + (self.np.cross(a, c) * d).sum() / 6
		self.assertAlmostEqual(volume, math.pi * 0.25 * 2, 1)   # facing in, less than nought
		self.assertLess(self.np.abs(self.casting.field([self.BAR], vertices)).max(), 0.02, "its corners lie on the surface, a cell being 0.1")

	def test_the_same_solids_cast_the_same_mesh(self):
		first, second = (self.casting.cast([self.BAR], [-0.3, -0.8, -0.8], [2.3, 0.8, 0.8], 0.1) for _ in range(2))
		for a, b in zip(first, second):
			self.np.testing.assert_array_equal(a, b)

	def test_a_casting_reaching_out_of_its_box_and_an_unknown_solid_are_refused(self):
		with self.assertRaisesRegex(ValueError, "out of its box"):
			self.casting.cast([self.BAR], [-0.3, -0.8, -0.8], [1.8, 0.8, 0.8], 0.1)
		with self.assertRaisesRegex(ValueError, "no solid cone"):
			self.at([{"solid": "cone"}], [0, 0, 0])

	def test_solids_join_and_cut_with_their_blends(self):
		post = {"solid": "rod", "from": [1, 0, 0], "to": [1, 2, 0], "radius": 0.3, "round": 0.05}
		corner = [1.35, 0.55, 0]   # 0.05 off both: in the crease between them
		sharp, filled = (self.at([self.BAR, {**post, "blend": b}], corner)[0] for b in (0, 0.3))
		self.assertAlmostEqual(sharp, 0.05, 6)
		self.assertAlmostEqual(filled, 0.05 - 0.3 / 4, 6)   # a quarter of the blend where both stand as far
		inside, beside = self.at([self.BAR, {**post, "cut": True}], [1, 0.4, 0], [0.4, 0.4, 0])
		self.assertGreater(inside, 0)
		self.assertLess(beside, 0)

	def test_a_plate_keeps_its_outline_between_its_faces_and_stands_in_its_own_frame(self):
		plate = {"solid": "plate", "axes": [0, 1], "span": [1, 1.5], "round": 0, "outline": [[0, 0], [2, 0], [2, 1], [1, 1], [1, 3], [0, 3]]}
		self.np.testing.assert_allclose(self.at([plate], [0.5, 2, 1.25], [1.5, 2, 1.25], [1, 0.5, 1.7], [1, 0.5, 1.3]), [-0.25, 0.5, 0.2, -0.2], atol=1e-9)
		# turned a quarter about the third axis and stood at (5, 5, 5): its own (0.5, 2) lies at (-2, 0.5) from there
		turned = {**plate, "in": {"origin": [5, 5, 5], "turns": [[2, 90]]}}
		self.np.testing.assert_allclose(self.at([turned], [3, 5.5, 6.25], [5.5, 7, 6.25]), [-0.25, math.hypot(0.5, 0)], atol=0.6)
		self.assertAlmostEqual(self.at([turned], [3, 5.5, 6.25])[0], -0.25, 9)

	def test_a_limb_passes_through_its_sections(self):
		rows = [[0, -1, 0, 1, 0, 0.8, 0.3, 0.3], [2, -0.8, 1.6, 0.9, 0.1, 0.6, 0.2, 0.2], [4, 0, 3, 1.4, 0.2, 0.7, 0.2, 0.2]]
		limb = {"solid": "limb", "round": 0.02, "rows": rows}
		z = 0.2   # its middle there, across
		aft, fore, middle, half = rows[1][:2], rows[1][2:4], rows[1][4], rows[1][5]
		centre = [(a + b) / 2 for a, b in zip(aft, fore)]
		on = self.at([limb], [*aft, middle], [*fore, middle], [*centre, middle + half], [*centre, middle - half])
		self.np.testing.assert_allclose(on, 0, atol=1e-6)
		self.assertGreater(self.at([limb], [fore[0], fore[1], middle + half])[0], 0.05)   # its corner rounded
		self.assertAlmostEqual(self.at([limb], [-0.5, 0, 0])[0], 0.5, 6)   # it ends at its first section

	def test_a_shells_height_follows_its_crest_and_its_end_leans(self):
		shell = {"solid": "shell", "round": 0, "height": 3, "base": 1, "crest": [[0, 3], [1, 3], [2, 2]], "outline": [[0, 0], [4, 0], [4, 3], [0, 3]], "inboard": [2, 9, 0], "outboard": [0, 1, 45]}
		inboard = {**shell, "inboard": [3, 9, 0]}   # its end well clear of what is read
		on = self.at([inboard], [2, 1, 3], [2, 2, 2])
		self.np.testing.assert_allclose(on, 0, atol=1e-6)
		self.assertGreater(self.at([inboard], [2, 2, 2.3])[0], 0.1)
		leaning = self.at([shell], [2, 0, 0.5], [2, -0.6, 1.6])   # upright below 1, then out by as much as it rises
		self.np.testing.assert_allclose(leaning, 0, atol=1e-6)

	def test_the_grips_own_solids_stand_as_the_facts_say(self):
		# the swell's peak over its plane and the bowl's lip over its face, on the jet's own castings
		panel = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]
		swell = next(s for s in panel["throttles"]["right"]["casting"]["solids"] if s["solid"] == "swell")
		high, peak = max(swell["height"], key=lambda r: r[1])
		foot = self.casting.curve(swell["line"], self.np.array([high]))[0]
		on, over = self.at([swell], [foot + swell["rise"], swell["plane"] + peak, high], [foot + swell["rise"], swell["plane"] + peak + 0.1, high])
		self.assertAlmostEqual(on, 0, 2)
		self.assertGreater(over, 0.05)
		bowl = {k: v for k, v in next(s for s in panel["stick"]["grip"]["casting"]["solids"] if s["solid"] == "bowl").items() if k != "in"}
		top = bowl["rows"][-1]   # the face: [height, fore, aft, right, left]
		wall, hood = top[1] + bowl["proud"] / 2 - bowl["wall"] / 2, self.np.interp(top[1], *self.np.array(bowl["rim"]["right"]).T)
		across = (top[3] + top[4]) / 2
		face, lip, clear = self.at([bowl], [0.1, 0, across], [0.1, wall, across], [hood + 0.3, wall, across])
		self.assertGreater(face, 0, "nothing stands on the face's middle")
		self.assertLess(lip, 0, "the lip stands round it")
		self.assertGreater(clear, 0, "and ends at its rim")


LAID = r"""
import json, sys
sys.path.insert(0, %(here)r)
import bpy
from mathutils import Vector
import cockpit as d
class Record:
	def __init__(self):
		self.out = []
	def piece(self, material, shape, bone="fixed", finish="black"):
		self.out.append({"bone": bone, "finish": finish, "points": [[v / d.INCH for v in p] for p in shape[0]]})
	def legend(self, text, *rest, **more):
		self.out.append({"text": text, "bone": rest[4]})
x, y, z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
def laid(*shapes, still="grip"):
	c = Record()
	d.shaped(c, shapes, Vector(), (x, y, z), "switch", still, "grey")
	return c.out
bar = {"outline": [[0, -0.1], [1, -0.1], [1, 0.1], [0, 0.1]], "from": 0.2, "to": 0.5}
cone = {"turned": [[0.3, 0], [0.3, 0.6], [0.1, 0.8]]}
json.dump({"carried": laid(cone, {**cone, "still": True, "finish": "red"}), "alone": laid({**cone, "still": True}, still=None), "text": laid({"text": "A", "height": 0.1, "still": True}),
	"round": laid({**bar, "count": 4}), "turn": laid({**bar, "turn": 90, "at": [2, 3, 1]}), "right": laid({**cone, "about": "right"}), "up": laid({**cone, "about": "up"}),
	"ribs": laid({"ribs": [3, 0.2, 0.1], "within": [1.2, 0.8, 0], "from": 0.5, "dish": 0.25}), "across": laid({"ribs": [3, 0.2, 0.1], "within": [1.2, 0.8, 0], "from": 0.5, "run": "right"})},
	open(sys.argv[sys.argv.index("--") + 1], "w"))
"""


class LaidTest(unittest.TestCase):
	# cockpit.py shaped(): each of a switch's shapes laid on its axes (across x, up y, out z), read back in inches
	@classmethod
	def setUpClass(cls):
		folder = Path(tempfile.mkdtemp(prefix="laid"))
		script = folder / "driver.py"
		script.write_text(LAID % {"here": str(HERE)})
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(folder / "out.json")],
			capture_output=True, text=True, timeout=600)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads((folder / "out.json").read_text())

	def spans(self, piece):
		return [[round(f(p[k] for p in piece["points"]), 3) for f in (min, max)] for k in range(3)]

	def test_a_shape_rides_its_switch_or_stays_on_the_grip_in_its_own_finish(self):
		self.assertEqual([(p["bone"], p["finish"]) for p in self.out["carried"]], [("switch", "grey"), ("grip", "red")])
		self.assertEqual(self.out["alone"][0]["bone"], "fixed")   # still, on nothing that moves
		self.assertEqual(self.out["text"], [{"text": "A", "bone": "grip"}])

	def test_an_outline_is_carried_between_its_heights_as_often_round_as_it_says(self):
		self.assertEqual([self.spans(p) for p in self.out["round"]], [
			[[0, 1], [-0.1, 0.1], [0.2, 0.5]], [[-0.1, 0.1], [0, 1], [0.2, 0.5]], [[-1, 0], [-0.1, 0.1], [0.2, 0.5]], [[-0.1, 0.1], [-1, 0], [0.2, 0.5]]])
		self.assertEqual(self.spans(self.out["turn"][0]), [[1.9, 2.1], [3, 4], [1.2, 1.5]])   # turned a quarter and stood at its place

	def test_a_shape_about_another_way_stands_along_it(self):
		self.assertEqual(self.spans(self.out["carried"][0]), [[-0.3, 0.3], [-0.3, 0.3], [0, 0.8]])
		self.assertEqual(self.spans(self.out["right"][0]), [[0, 0.8], [-0.3, 0.3], [-0.3, 0.3]])
		self.assertEqual(self.spans(self.out["up"][0]), [[-0.3, 0.3], [0, 0.8], [-0.3, 0.3]])

	def test_ribs_run_the_way_they_say_the_outer_ones_higher_by_the_dish(self):
		self.assertEqual([self.spans(p) for p in self.out["ribs"]], [[[a, b], [-0.4, 0.4], [0.5, top]] for a, b, top in ((-0.5, -0.3, 0.85), (-0.1, 0.1, 0.6), (0.3, 0.5, 0.85))])
		self.assertEqual([self.spans(p) for p in self.out["across"]], [[[-0.4, 0.4], [a, b], [0.5, 0.6]] for a, b in ((-0.5, -0.3), (-0.1, 0.1), (0.3, 0.5))])


SMOOTH = r"""
import json, math, sys
sys.path.insert(0, %(here)r)
import bpy
from mathutils import Vector
import cockpit as d
out = sys.argv[sys.argv.index("--") + 1]
def made(name, shape):
	vertices, faces = shape
	mesh = bpy.data.meshes.new(name)
	mesh.from_pydata(vertices, [], faces)
	o = bpy.data.objects.new(name, mesh)
	bpy.context.scene.collection.objects.link(o)
	d.smoothed(o)
	return {"modifiers": len(o.modifiers), "corners": [[list(mesh.vertices[mesh.loops[l].vertex_index].co), list(mesh.corner_normals[l].vector), list(p.normal)] for p in mesh.polygons for l in p.loop_indices]}
x, y, z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
turn = math.radians(30)
strip = ([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0), (1, 1 + 0.1 * math.cos(turn), -0.1 * math.sin(turn)), (-1, 1 + 0.1 * math.cos(turn), -0.1 * math.sin(turn))], [(0, 1, 2, 3), (3, 2, 4, 5)])
json.dump({"round": made("round", d.disc(Vector(), x, y, z, 0.3, 0.4, 20)), "octagon": made("octagon", d.disc(Vector(), x, y, z, 0.3, 0.4, 8)),
	"hexagon": made("hexagon", d.disc(Vector(), x, y, z, 0.3, 0.4, 6)), "strip": made("strip", strip)}, open(out, "w"))
"""


class SmoothTest(unittest.TestCase):
	# cockpit.py smoothed(): the panels shaded smooth but across edges turning
	# more than 46 degrees, each corner's normal weighted by its faces' areas
	@classmethod
	def setUpClass(cls):
		folder = Path(tempfile.mkdtemp(prefix="smooth"))
		script = folder / "driver.py"
		script.write_text(SMOOTH % {"here": str(HERE)})
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(folder / "out.json")],
			capture_output=True, text=True, timeout=600)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads((folder / "out.json").read_text())

	def lean(self, a, b):
		return math.degrees(math.acos(max(-1.0, min(1.0, sum(p * q for p, q in zip(a, b)) / math.hypot(*a) / math.hypot(*b)))))

	def test_a_round_parts_side_shades_round_and_its_caps_flat(self):
		# a 20-sided and an 8-sided disc (45 degrees a face): each side corner's
		# normal straight out from the axis (flat faces lean 9 and 22.5 degrees
		# off it), each cap's corners along the axis, split from the side
		for name in ("round", "octagon"):
			corners = self.out[name]["corners"]
			sides = [c for c in corners if abs(c[2][2]) < 0.5]
			caps = [c for c in corners if abs(c[2][2]) > 0.5]
			self.assertTrue(sides and caps, name)
			for at, normal, _ in sides:
				self.assertLess(self.lean(normal, [at[0], at[1], 0]), 0.5, name)
			for at, normal, face in caps:
				self.assertLess(self.lean(normal, face), 0.01, f"{name}: a cap's corner keeps the cap's normal")
			self.assertEqual(self.out[name]["modifiers"], 0, "the weighting applied, no modifier left for the bake key to refuse")

	def test_a_hexagon_keeps_its_facets(self):
		# 60 degrees a face, past 46: every corner keeps its own face's normal
		for at, normal, face in self.out["hexagon"]["corners"]:
			self.assertLess(self.lean(normal, face), 0.01)

	def test_a_broad_face_stays_flat_beside_a_narrow_one_across_a_smooth_edge(self):
		# a 2 in square and a strip 0.1 in wide off one edge, turned down 30
		# degrees: the square's corners on the shared edge lean under 2 degrees
		# (by its area, 4 against 0.2), the strip's take the turn; shaded by the
		# corners' angles alone they would lean 15 each
		corners = self.out["strip"]["corners"]
		square = [c for c in corners if c[2][2] > 0.99]
		edge = [c for c in square if abs(c[0][1] - 1) < 1e-6]
		self.assertEqual(len(edge), 2)
		for at, normal, face in edge:
			self.assertLess(self.lean(normal, face), 2, "the square's corner on the edge")
		strip = [c for c in corners if c[2][2] < 0.99 and abs(c[0][1] - 1) < 1e-6]
		self.assertEqual(len(strip), 2)
		for at, normal, face in strip:
			self.assertGreater(self.lean(normal, face), 25, "the strip's corner on the edge takes the turn")


MARKS = r"""
import json, math, sys
sys.path.insert(0, %(here)r)
import bpy
from mathutils import Vector
import cockpit as d
out = sys.argv[sys.argv.index("--") + 1]
I = d.INCH
# a flat face 6 in square: across +x, down -y, its normal +z
face = d.Face([Vector((0, 0, 0)), Vector((6 * I, 0, 0)), Vector((6 * I, -6 * I, 0)), Vector((0, -6 * I, 0))])
d.FINISHES.update({"grey": [130, 135, 140], "black": [40, 41, 42]})
c = d.Cockpit({})
painted = []
legend = c.legend
def caught(text, centre, normal, height, group, joint="fixed", right=None, light=None, strokes=None):
	painted.append((centre.copy(), normal.copy(), right.copy(), strokes, joint))
	return legend(text, centre, normal, height, group, joint, right, light, strokes)
c.legend = caught
def local(p):
	q = p - face.origin
	return [q.dot(face.across) / I, q.dot(face.down) / I, q.dot(face.normal) / I]
cases = {
	"wedge": dict(at=(1, 1), radius=0.3, shape="wedge", pointer_kind="slot"),
	"bar": dict(at=(3, 1), radius=0.35, shape="bar", pointer_kind="slot"),
	"arrow": dict(at=(5, 1), radius=0.2, flutes=[10, 0.02], pointer_kind="arrow"),
	"turned": dict(at=(1, 3), radius=0.2, flutes=[10, 0.02], pointer_kind="arrow", detents=[90, 180]),
	"line": dict(at=(3, 3), radius=0.3, pointer_kind="line"),
	"collar": dict(at=(5, 3), radius=0.8, pointer_kind="line", rim={"inner": 0.45, "height": 0.3}),
	"dot": dict(at=(1, 5), radius=0.22, pointer_kind="dot"),
	"tab": dict(at=(3, 5), radius=0.17, pointer_kind="tab"),
	"none": dict(at=(5, 5), radius=0.25, pointer_kind="none"),
	"skirt": dict(at=(1, 7), radius=0.3, pointer_kind="none", skirt=[0.42, 0.15, [12, 0.04]]),
	"inner": dict(at=(3, 7), radius=0.4, pointer_kind="slot", inner={"name": "inner_inner", "radius": 0.24, "proud": 0.25, "pointer": "slot"}),
	"ridge": dict(at=(5, 7), radius=0.25),
}
result = {}
for name, kw in cases.items():
	before = {m: len(v) for m, v in c.pieces.items()}
	mark = len(painted)
	kw.setdefault("finish", "grey")
	d.knob(c, "knob_" + name, face, kw.pop("at"), kw.pop("radius"), 0.5, math.radians(270), "cockpit.k", **kw)
	pieces = [{"finish": finish, "bone": bone, "vertices": [local(v) for v in vertices]}
		for m, v in c.pieces.items() for vertices, faces, bone, finish in v[before.get(m, 0):]]
	legends = []
	for centre, normal, right, strokes, joint in painted[mark:]:
		right = (right - normal * right.dot(normal)).normalized()
		up = normal.normalized().cross(right)
		legends.append({"joint": joint, "lines": [[local(centre + right * x + up * y) for x, y in line] for line in strokes]})
	result[name] = {"hinge": local(c.hinges["knob_" + name]), "pieces": pieces, "legends": legends}
json.dump(result, open(out, "w"))
"""


class MarkTest(unittest.TestCase):
	# cockpit.py cap(): a knob's body (round, fluted, a wedge, a bar) and the
	# mark saying where it points (a ridge, a slot, an arrow, a line, a dot, a
	# tab, none), on a flat face 6 in square (across +x, down -y, out +z),
	# each knob 0.5 in proud at its drive's 0, its pointer up the face
	@classmethod
	def setUpClass(cls):
		folder = Path(tempfile.mkdtemp(prefix="marks"))
		script = folder / "driver.py"
		script.write_text(MARKS % {"here": str(HERE)})
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(folder / "out.json")],
			capture_output=True, text=True, timeout=600)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads((folder / "out.json").read_text())

	def plan(self, name, finish=None, bone=None):
		# a knob's pieces' vertices (or those of one finish or bone) in its own
		# plan: across and up the face from its hinge, and out, inches
		case = self.out[name]
		u0, v0, _ = case["hinge"]
		return [(u - u0, v0 - v, w) for p in case["pieces"] if (finish is None or p["finish"] == finish) and (bone is None or p["bone"] == bone)
			for u, v, w in p["vertices"]]

	def lines(self, name, joint=None):
		case = self.out[name]
		u0, v0, _ = case["hinge"]
		return [[(u - u0, v0 - v, w) for u, v, w in line] for l in case["legends"] if joint is None or l["joint"] == joint for line in l["lines"]]

	def test_a_wedge_narrows_to_its_nose_along_the_pointer_its_slot_inside_it(self):
		r = 0.3
		body = [(x, y) for x, y, w in self.plan("wedge", "grey") if w < 1e-6]
		self.assertAlmostEqual(max(y for x, y in body), r, 4, "its nose reaches the radius along the pointer")
		self.assertAlmostEqual(min(y for x, y in body), -r, 4, "its back the radius behind")
		self.assertTrue(0.78 * r < max(abs(x) for x, y in body) <= 0.8 * r + 1e-6, "0.8 of it across")
		# narrower toward the nose: its half width at 0.85 of the radius out under 0.27 of it
		ring = sorted({(round(x, 6), round(y, 6)) for x, y in body}, key=lambda p: math.atan2(p[1], p[0]))
		def half(at):
			widths = []
			for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
				if (y0 - at) * (y1 - at) <= 0 and y0 != y1:
					widths.append(abs(x0 + (x1 - x0) * (at - y0) / (y1 - y0)))
			return max(widths)
		self.assertLess(half(0.85 * r), 0.27 * r)
		# its top drawn in to 0.62 of that across and 0.9 along, the slot's corners inside it; the slot running on down
		# the nose no further off it than its own thickness
		slot = [(x, y) for x, y, w in self.plan("wedge", "black") if w > 0.5 - 1e-6]
		self.assertTrue(slot)
		for x, y in slot:
			self.assertLessEqual(abs(x), half(y / 0.9) * 0.62 + 1e-6, f"the slot's corner {x:.3f}, {y:.3f} inside the wedge's top")
		side = [(x, y) for x, y, w in self.plan("wedge", "black") if w < 0.47]
		self.assertTrue(side, "on down its side")
		self.assertLess(max(y for x, y in side), r + 0.02)
		for line in self.lines("wedge"):
			for x, y, w in line:
				self.assertLessEqual(abs(x), 0.2 * r + 1e-6, "its outline inside the slot")

	def test_a_bar_knob_stands_a_bar_across_a_low_base_its_slot_along_the_bar(self):
		r = 0.35
		pieces = self.out["bar"]["pieces"]
		base, bar = [p for p in pieces if p["finish"] == "grey"]
		u0, v0, _ = self.out["bar"]["hinge"]
		self.assertAlmostEqual(max(w for u, v, w in base["vertices"]), 0.5 * 0.42, 4, "the base 0.42 of the knob's height")
		self.assertAlmostEqual(max(math.hypot(u - u0, v - v0) for u, v, w in base["vertices"]), r, 4)
		self.assertAlmostEqual(max(w for u, v, w in bar["vertices"]), 0.5, 4, "the bar the knob's full height")
		self.assertAlmostEqual(max(abs(u - u0) for u, v, w in bar["vertices"]), 0.33 * r, 4, "0.66 of the radius wide at its foot")
		self.assertAlmostEqual(max(abs(v - v0) for u, v, w in bar["vertices"]), 0.93 * r, 4, "nearly across the knob along the pointer")
		self.assertAlmostEqual(max(abs(u - u0) for u, v, w in bar["vertices"] if w > 0.499), 0.33 * 0.72 * r, 4, "drawn in to its top")
		for x, y, w in self.plan("bar", "black"):
			self.assertLessEqual(abs(x), 0.125 * r + 1e-6, "the slot within the bar's top")
			self.assertGreaterEqual(w, 0.5 - 1e-6)

	def test_an_arrow_points_out_in_a_black_notch_inside_the_grooves(self):
		for name, pointer in (("arrow", (0, 1)), ("turned", (1, 0))):
			r, inside = 0.2, 0.18
			notch = self.plan(name, "black")
			self.assertTrue(notch, name)
			for x, y, w in notch:
				self.assertLessEqual(math.hypot(x, y), inside + 1e-6, f"{name}: the notch's corner inside the grooves")
				self.assertGreaterEqual(x * pointer[0] + y * pointer[1], 0.15 * r - 1e-6, name)
			# the arrow's tip, the farthest point out along the pointer, on its
			# shaft's line, the barbs behind it either side
			points = [(x * pointer[0] + y * pointer[1], x * pointer[1] - y * pointer[0]) for line in self.lines(name) for x, y, w in line]
			tip = max(points)
			self.assertAlmostEqual(tip[1], 0, 6, name)
			self.assertAlmostEqual(tip[0], 0.1193, 4, f"{name}: the tip out toward the rim, not back toward the middle")
			self.assertAlmostEqual(min(points)[0], 0.0490, 4, name)
			barbs = [p for p in points if abs(p[1]) > 1e-6]
			self.assertEqual(len(barbs), 2, name)
			self.assertTrue(all(p[0] < tip[0] - 0.1 * r for p in barbs), name)

	def test_a_line_runs_out_to_the_rim_on_the_cap_or_a_collars_top(self):
		(line,) = self.lines("line")
		self.assertEqual([(round(x, 6), round(y, 6), round(w, 6)) for x, y, w in line], [(0, round(0.2 * 0.3, 6), 0.506), (0, 0.23959, 0.506)], "out to 0.97 of the top inside its broken edge")
		(line,) = self.lines("collar")
		self.assertAlmostEqual(line[0][1], 0.45 + 0.05 * 0.8, 6, "starting a twentieth of the radius outside the collar's 0.45 in hole")
		self.assertAlmostEqual(line[1][1], 0.92 * 0.8, 6)
		self.assertAlmostEqual(line[0][2], 0.5 + 0.3 + 0.006, 6, "on the collar's top")

	def test_a_dot_is_painted_near_the_rim(self):
		(dot,) = self.lines("dot")
		self.assertEqual(dot[0], dot[-1], "closed")
		middle = (sum(x for x, y, w in dot[:-1]) / (len(dot) - 1), sum(y for x, y, w in dot[:-1]) / (len(dot) - 1))
		self.assertAlmostEqual(middle[0], 0, 6)
		self.assertAlmostEqual(middle[1], 0.72 * 0.82 * 0.22, 6)   # 0.72 of its top's radius out
		for x, y, w in dot:
			self.assertAlmostEqual(math.hypot(x - middle[0], y - middle[1]), 0.012, 6)

	def test_a_tab_stands_past_the_rim_with_its_outline_along_it(self):
		r = 0.17
		disc, tab = [p for p in self.out["tab"]["pieces"]]
		u0, v0, _ = self.out["tab"]["hinge"]
		self.assertAlmostEqual(max(v0 - v for u, v, w in tab["vertices"]), 1.5 * r, 6, "out past the rim to 1.5 of the radius")
		self.assertAlmostEqual(min(v0 - v for u, v, w in tab["vertices"]), 0, 6, "from the middle")
		self.assertAlmostEqual(max(abs(u - u0) for u, v, w in tab["vertices"]), 0.175 * r, 6)
		self.assertAlmostEqual(max(w for u, v, w in tab["vertices"]), 0.5, 6, "as tall as the cap")
		(outline,) = self.lines("tab")
		ys = [y for x, y, w in outline]
		self.assertAlmostEqual((max(ys) + min(ys)) / 2, 0.8 * r, 6)
		self.assertAlmostEqual(max(ys) - min(ys), 2 * (0.55 + 0.09) * r, 6)

	def test_none_leaves_the_cap_bare_and_a_ridge_is_still_the_default(self):
		self.assertEqual([p["finish"] for p in self.out["none"]["pieces"]], ["grey"])
		self.assertEqual(self.out["none"]["legends"], [])
		cap, ridge = self.out["ridge"]["pieces"]
		u0, v0, _ = self.out["ridge"]["hinge"]
		self.assertAlmostEqual(max(w for u, v, w in ridge["vertices"]), 0.53, 6)
		self.assertAlmostEqual(max(v0 - v for u, v, w in ridge["vertices"]), 0.95 * 0.82 * 0.25, 6)   # to 0.95 of its top's radius
		self.assertEqual(self.out["ridge"]["legends"], [])

	def test_a_skirt_may_be_scalloped(self):
		skirt = self.out["skirt"]["pieces"][0]
		u0, v0, _ = self.out["skirt"]["hinge"]
		radii = sorted({round(math.hypot(u - u0, v - v0), 5) for u, v, w in skirt["vertices"]})
		self.assertEqual(radii, [0.38, 0.42])
		self.assertEqual(len(skirt["vertices"]), 2 * 4 * 12)
		self.assertAlmostEqual(max(w for u, v, w in skirt["vertices"]), 0.15, 6)

	def test_an_inner_knob_takes_its_own_mark_riding_it(self):
		slot = self.plan("inner", "black", "inner_inner")
		self.assertTrue(slot, "a black slot on the inner knob, riding its joint")
		self.assertTrue(all(abs(w - 0.755) < 1e-6 for x, y, w in slot if w > 0.751), "on its cap, 0.25 in over the outer's")
		self.assertTrue(all(math.hypot(x, y) < 0.24 for x, y, w in slot if w > 0.751), "inside its top")
		self.assertEqual(len(self.lines("inner", "inner_inner")), 2, "its outline and its side's line riding it")
		self.assertEqual(len(self.lines("inner", "knob_inner")), 2, "and the outer's riding the outer")


WINDOW = r"""
import json, sys
sys.path.insert(0, %(here)r)
import bpy
import cockpit as d
args = sys.argv[sys.argv.index("--") + 1:]


def block(low, high):
	# a closed box between two corners, each (FS, WL, BL)
	vertices = [d.at(f, w, b) for f in (low[0], high[0]) for w in (low[1], high[1]) for b in (low[2], high[2])]
	return vertices, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


# the camera an L: a bar across the eye's line to the glass's middle and a post
# down from its starboard end, so its box holds room that is none of its own
CAMERA = (block((234.9, 152.3, -1.0), (235.1, 152.5, 1.0)), block((234.9, 151.5, 0.8), (235.1, 152.3, 1.0)))
out = {}
for case, others, marked in (("camera", [], True), ("unmarked", [], False),
		("inside", [block((234.95, 151.8, -0.2), (235.05, 152.0, 0.2))], True),   # in the camera's box, below its bar
		("outside", [block((234.95, 151.0, -0.2), (235.05, 151.2, 0.2))], True)):   # below the box
	c = d.assembled({"modules": {}}, False, False)
	# the combiner a plate square to the jet's axis at FS 230, WL 150 to 158, BL -3 to 3: its middle WL 154
	c.combiner = [[d.exported(d.at(230, w, b)) for w, b in ((158, -3), (158, 3), (150, 3), (150, -3))]]
	for shape in CAMERA:
		laid = c.piece("cockpit", shape)
		if marked:
			c.overlooked.add(laid)
		c.camera += [d.exported(v) for v in shape[0]]
	for shape in others:
		c.piece("cockpit", shape)
	row = c.window()[0]
	out[case] = {"floor": row["floor"] / d.INCH + 105, "side": row["side"] / d.INCH}
open(args[0], "w").write(json.dumps(out))
"""


class WindowTest(unittest.TestCase):
	# cockpit.py Cockpit.window(): the HUD's window looks past the camera's own
	# faces and no other, a part standing inside the camera's box cutting the
	# view as one standing beside it does. The design eye (FS 250.7, WL 154.5)
	# looks at a combiner at FS 230 past an L-shaped camera at FS 235; a part
	# cuts the view where the line over its top forward corner meets the glass,
	# the floor the last step (0.01 in) above that
	@classmethod
	def setUpClass(cls):
		folder = Path(tempfile.mkdtemp(prefix="window"))
		script, out = folder / "driver.py", folder / "out.json"
		script.write_text(WINDOW % {"here": str(HERE)})
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(out)],
			capture_output=True, text=True, timeout=600)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads(out.read_text())

	def test_the_window_looks_past_the_camera_to_the_foot_of_the_glass(self):
		self.assertAlmostEqual(self.out["camera"]["floor"], 150.0, delta=0.02, msg=self.out)
		self.assertAlmostEqual(self.out["camera"]["side"], 3.0, delta=0.02, msg=self.out)

	def test_the_camera_unmarked_cuts_the_view_at_its_bar(self):
		# the bar's top forward corner (FS 234.9, WL 152.5): the glass at WL 151.880
		self.assertAlmostEqual(self.out["unmarked"]["floor"], 151.885, delta=0.01, msg=self.out)

	def test_a_part_inside_the_cameras_box_cuts_the_view(self):
		# its top forward corner (FS 234.95, WL 152.0): the glass at WL 151.214
		self.assertAlmostEqual(self.out["inside"]["floor"], 151.219, delta=0.01, msg=self.out)

	def test_a_part_beside_the_camera_cuts_the_view(self):
		# its top forward corner (FS 234.95, WL 151.2): the glass at WL 150.163
		self.assertAlmostEqual(self.out["outside"]["floor"], 150.168, delta=0.01, msg=self.out)


REGION = r"""
import json, math, sys
sys.path.insert(0, %(here)r)
import bpy
import numpy as np
from mathutils import Vector
import cockpit as d
out, source = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
result = {}
# the split: the test layout's panels, a region taking what lies to port of
# the centreline and one taking nothing
spec = {"regions": [{"name": "port", "buttline": [None, 0.0]}, {"name": "empty", "station": [None, 0.0]}]}
c = d.assembled(json.loads(open(source).read()))
c.build()
o, finishes = c.meshes["cockpit"]
o.data.attributes.new("finish", "FLOAT", "FACE")
pieces = c.owners["cockpit"]
regions = d.regioned(o, pieces, spec)
co = [v.co.copy() for v in o.data.vertices]
middles = {}
for p, k in zip(o.data.polygons, pieces):
	for i in p.vertices:
		low, high = middles.get(k, (co[i].copy(), co[i].copy()))
		middles[k] = (Vector(map(min, low, co[i])), Vector(map(max, high, co[i])))
result["pieces"] = {str(k): {"regions": sorted({str(r) for r, j in zip(regions, pieces) if j == k}),
	"buttline": -((low + high) / 2)[1] / d.INCH, "across": [(-high[1]) / d.INCH, (-low[1]) / d.INCH]} for k, (low, high) in middles.items()}
total = len(o.data.polygons)
groups = sorted(g.name for g in o.vertex_groups)
parts = d.divided(o, regions, spec)
result["total"] = total
result["parts"] = [{"material": m, "name": x.name, "faces": len(x.data.polygons), "materials": [s.material.name for s in x.material_slots],
	"groups": sorted(g.name for g in x.vertex_groups) == groups, "armature": [md.type for md in x.modifiers], "finish": "finish" in x.data.attributes,
	"buttlines": [-p.center[1] / d.INCH for p in x.data.polygons]} for m, x in parts]
result["materials"] = sorted(m.name for m in bpy.data.materials)
# the unwrap: unit squares facing the design eye at distances from it, one
# facing away
eye = d.at(d.FACTS["layout"]["eye"]["station"], d.FACTS["layout"]["eye"]["waterline"], 0.0)
ahead = Vector((1, 0, 0))
vertices, faces, sees = [], [], []
for k, (distance, facing) in enumerate(((6, 1), (15, 1), (30, 1), (45, 1), (90, 1), (30, -1))):
	middle = eye + ahead * distance * d.INCH   # all on one sight line: the unwrap reads no sight
	base = len(vertices)
	h = 0.5 * d.INCH
	square = [middle + Vector((0, -h, -h)), middle + Vector((0, h, -h)), middle + Vector((0, h, h)), middle + Vector((0, -h, h))]
	vertices += square
	faces.append((base, base + 1, base + 2, base + 3) if facing < 0 else (base + 3, base + 2, base + 1, base))
	sees.append(facing > 0)
mesh = bpy.data.meshes.new("squares")
mesh.from_pydata([tuple(v) for v in vertices], [], faces)
squares = bpy.data.objects.new("squares", mesh)
bpy.context.scene.collection.objects.link(squares)
mesh.uv_layers.new(name="UVMap")
d.unwrapped(squares, sees, {"hidden": 0.15, "distance": {"near": 12.0, "far": 60.0}, "longest": 16.0, "margin": 3, "atlas": 1024})
uv = mesh.uv_layers.active.data
def area(p):
	points = [uv[i].uv for i in p.loop_indices]
	return abs(sum(a.x * b.y - b.x * a.y for a, b in zip(points, points[1:] + points[:1]))) / 2
result["areas"] = [area(p) for p in mesh.polygons]
result["facing"] = [p.normal.dot(eye - p.center) > 0 for p in mesh.polygons]
# the same squares with two of them left out of the atlas
d.unwrapped(squares, sees, {"hidden": 0.15, "distance": {"near": 12.0, "far": 60.0}, "longest": 16.0, "margin": 3, "atlas": 1024}, [True, False, True, True, False, True])
result["left"] = [[tuple(uv[i].uv) for i in p.loop_indices] for p in mesh.polygons]
# a strip 64 inches long, a cell an inch, beside a square of 4: whole, then divided at 16
def strip():
	vs, fs = [], []
	for k in range(65):
		vs += [eye + Vector((30.0, 32.0 - k, 0.0)) * d.INCH, eye + Vector((30.0, 32.0 - k, 2.0)) * d.INCH]
	fs += [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(64)]
	fs.append(tuple(range(len(vs), len(vs) + 4)))
	vs += [eye + Vector((30.0, y, z)) * d.INCH for y, z in ((-2, 10), (-2, 14), (2, 14), (2, 10))]
	m = bpy.data.meshes.new("strip")
	m.from_pydata([tuple(v) for v in vs], [], fs)
	x = bpy.data.objects.new("strip", m)
	bpy.context.scene.collection.objects.link(x)
	m.uv_layers.new(name="UVMap")
	return x
result["strips"] = {}
for longest in (1000.0, 16.0):
	x = strip()
	d.unwrapped(x, [True] * 65, {"hidden": 0.15, "distance": {"near": 12.0, "far": 12.0}, "longest": longest, "margin": 3, "atlas": 1024})
	owner = d.islands(x.data, "UVMap")
	inches = [sum(1 for k in range(64) if owner[k] == i) for i in dict.fromkeys(owner[:64])]
	layer = x.data.uv_layers.active.data
	square_ = [layer[i].uv for i in x.data.polygons[64].loop_indices]
	result["strips"][str(longest)] = {"lengths": inches, "side": max((a - b).length for a, b in zip(square_, square_[1:]))}
# a painted mesh losing the faces its UVs leave out: a roof of two slopes shaded round its ridge, and a face beside it
roof = bpy.data.meshes.new("roof")
roof.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 1), (0, 1, 1), (1, 2, 0), (0, 2, 0), (3, 0, 0), (4, 0, 0), (4, 1, 0)], [], [(0, 1, 2, 3), (3, 2, 4, 5), (6, 7, 8)])
roof.polygons.foreach_set("use_smooth", [True] * 3)
held = bpy.data.objects.new("roof", roof)
bpy.context.scene.collection.objects.link(held)
layer = roof.uv_layers.new(name="UVMap").data
for p, out_ in zip(roof.polygons, (False, True, False)):
	for i in p.loop_indices:
		layer[i].uv = (d.CUT, d.CUT) if out_ else (0.25 * i / 16, 0.5)
before = [list(n.vector) for n in roof.corner_normals]
gone = d.trimmed(held)
result["roof"] = {"gone": gone, "faces": [len(p.vertices) for p in roof.polygons], "vertices": len(roof.vertices), "before": before[:4] + before[8:], "after": [list(n.vector) for n in roof.corner_normals], "again": d.trimmed(held)}
open(out, "w").write(json.dumps(result))
"""


class RegionTest(unittest.TestCase):
	# The panels' atlases by region (cockpit.py regioned(), divided()) and an
	# island's share of its atlas by its distance from the eye (unwrapped())
	@classmethod
	def setUpClass(cls):
		folder = Path(tempfile.mkdtemp(prefix="region"))
		script, out, source = folder / "driver.py", folder / "out.json", folder / "layout.json"
		script.write_text(REGION % {"here": str(HERE)})
		source.write_text(json.dumps(LAYOUT))
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(out), str(source)],
			capture_output=True, text=True, timeout=900)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads(out.read_text())

	def test_a_piece_goes_whole_to_the_region_its_middle_lies_in(self):
		straddling = 0
		for k, piece in self.out["pieces"].items():
			self.assertEqual(len(piece["regions"]), 1, piece)
			self.assertEqual(piece["regions"][0], "port" if piece["buttline"] < 0 else "None", piece)
			straddling += piece["across"][0] < -0.1 and piece["across"][1] > 0.1
		self.assertGreater(straddling, 0)   # some pieces cross the region's edge: whole, not cut

	def test_each_region_is_a_mesh_of_its_own_in_a_material_of_its_own(self):
		parts = self.out["parts"]
		self.assertEqual([(p["material"], p["name"]) for p in parts], [("cockpit", "panels"), ("cockpit_port", "panels_port")])
		self.assertEqual(sum(p["faces"] for p in parts), self.out["total"])
		for p in parts:
			self.assertEqual(p["materials"], [p["material"]], p["name"])
			self.assertTrue(p["groups"], p["name"])   # its bones' weights kept
			self.assertEqual(p["armature"], ["ARMATURE"], p["name"])
			self.assertTrue(p["finish"], p["name"])
		self.assertGreater(min(p["faces"] for p in parts), 50)

	def test_a_region_with_no_piece_makes_nothing(self):
		self.assertNotIn("cockpit_empty", self.out["materials"])

	def test_an_island_takes_its_atlas_by_its_distance_from_the_eye_held_near_and_far(self):
		a6, a15, a30, a45, a90, away = self.out["areas"]
		self.assertEqual(self.out["facing"], [True] * 5 + [False])
		self.assertAlmostEqual(a15 / a30, (30 / 15) ** 2, delta=0.05 * 4)
		self.assertAlmostEqual(a30 / a45, (45 / 30) ** 2, delta=0.05 * 2.25)
		self.assertAlmostEqual(a6 / a15, (15 / 12) ** 2, delta=0.05 * 1.56)   # held at near: as at 12 in
		self.assertAlmostEqual(a45 / a90, (60 / 45) ** 2, delta=0.05 * 1.78)   # held at far: as at 60 in
		self.assertAlmostEqual(away / a30, 0.15 ** 2, delta=0.05 * 0.0225)   # unseen: hidden's share across too

	def test_a_face_left_out_takes_no_place_in_the_atlas(self):
		left = self.out["left"]
		for k, corners in enumerate(left):
			if k in (1, 4):
				self.assertEqual(corners, [[-1, -1]] * 4)
			else:
				self.assertTrue(all(0 <= x <= 1 for corner in corners for x in corner), corners)
		wide = max(abs(a[0] - b[0]) for a in left[0] for b in left[0])
		self.assertGreater(wide, 0.3)   # the squares that stay fill the square between them

	def test_a_long_island_is_divided_so_the_rest_may_be_larger(self):
		whole, divided = self.out["strips"]["1000.0"], self.out["strips"]["16.0"]
		self.assertEqual(whole["lengths"], [64])
		self.assertEqual(divided["lengths"], [16] * 4)
		self.assertGreater(divided["side"], 2 * whole["side"])

	def test_what_the_atlas_leaves_out_is_taken_off_and_the_rest_keeps_its_shading(self):
		roof = self.out["roof"]
		self.assertEqual((roof["gone"], roof["faces"], roof["vertices"], roof["again"]), (1, [4, 3], 7, 0))
		self.assertEqual(len(roof["after"]), len(roof["before"]))
		for a, b in zip(roof["before"], roof["after"]):
			self.assertLess(math.dist(a, b), 1e-3)
		self.assertGreater(roof["after"][2][2], 0.99)   # the ridge's, straight up between the two slopes


DETAILS = r"""
import importlib.util, json, math, sys
from pathlib import Path
sys.path.insert(0, %(here)r)
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import details
laid = details.laid
caught = {}
def spied(c, spec, cockpit):
	# the jet's own details as panel() lays them: which pieces and legends are theirs
	pieces, legends = len(c.pieces["cockpit"]), len(c.legends)
	parts = laid(c, spec, cockpit)
	caught["pieces"], caught["legends"] = [pieces, len(c.pieces["cockpit"])], [legends, len(c.legends)]
	return parts
details.laid = spied
import cockpit as d
folder = sys.argv[sys.argv.index("--") + 1]
I = d.INCH

def place(v):
	# a point of the cockpit's frame as (FS, WL, BL) inches
	return [456 - v.x / I, v.z / I + 105, -v.y / I]

def direction(v):
	return [-v.x, v.z, -v.y]

def rig():
	# a flat wall at BL -15 facing inboard over FS 240-280, WL 130-150; a floor
	# at WL 136 from it to BL -5; a step 0.3 in proud on the wall over FS
	# 244-246, WL 140-150; a switch's grip a quarter inch off the wall at FS
	# 266, WL 141.5 and a legend on the wall at FS 266, WL 146; a handle along
	# BL at FS 276, WL 139, its joint at its pivot
	c = d.assembled({"modules": {}}, False, False)
	for low, high in (((240, 130, -15.5), (280, 150, -15)), ((240, 135.5, -15), (280, 136, -5)), ((244, 140, -15), (246, 150, -14.7))):
		c.piece("cockpit", d.box_between(d.at(*low), d.at(*high)))
	c.joint("switch", d.at(266, 141.5, -14.75), "rotate", d.FORWARD, "cockpit.switch", [[0, 0], [1, 0.5]], positions=2)
	c.grip("switch", d.at(266, 141.5, -14.75), 0.25 * I)
	c.legend("SWITCH", d.at(266, 146, -14.99), -d.PORT, 0.12 * I, "panel", right=d.FORWARD)
	return c

SPEC = {
	"placards": {"plate": {"at": [250, 141, -15], "facing": [0, 0, 1], "turn": 10, "size": [2.0, 1.0], "depth": 0.04, "finish": "black",
		"columns": [{"at": [0.2, 0.3], "pitch": 0.3, "height": 0.12, "lines": ["AB 12", "", "CD-3/4"]}]}},
	"stencils": {"letters": {"at": [256, 143, -15], "facing": [0, 0, 1], "right": [0, -1, 0], "columns": [{"at": [0, 0], "pitch": 0.2, "height": 0.1, "lines": ["XY 9", "Z"]}]}},
	"rivets": {"row": {"from": [260, 140, -15], "to": [264.5, 140, -15], "facing": [0, 0, 1], "pitch": 1.0, "diameter": 0.2, "height": 0.06, "finish": "black"}},
	"cords": {"lead": {"top": [270, 144, -14.2], "facing": [0, 0, 1], "connector": {"length": 1.7, "radius": 0.5}, "ring": {"length": 0.3, "radius": 0.56}, "bracket": [0.5, 0.8],
		"coil": {"to": [270.3, 136.5, -13.8], "radius": 0.43, "thickness": 0.14, "pitch": 0.16}, "finish": "black"}},
}

def kind(name):
	return {k: {name: v} for k, items in SPEC.items() for n, v in items.items() if n == name}

out = {"flat": {}, "refused": {}}
for name in ("plate", "letters", "row", "lead"):
	c = rig()
	pieces, legends = len(c.pieces["cockpit"]), len(c.legends)
	laid(c, kind(name), d)
	out["flat"][name] = {
		"pieces": [{"vertices": [place(Vector(v)) for v in vertices], "bone": bone, "finish": finish} for vertices, faces, bone, finish in c.pieces["cockpit"][pieces:]],
		"legends": [{"text": l["text"], "at": place(c.hinges[l["joint"]] + Vector((l["at"][0], -l["at"][2], l["at"][1]))), "right": direction(Vector((l["right"][0], -l["right"][2], l["right"][1]))),
			"height": l["height"] / I, "group": l["group"], "joint": l["joint"]} for l in c.legends[legends:]]}

def refused(name, spec):
	try:
		laid(rig(), spec, d)
	except ValueError as e:
		out["refused"][name] = str(e)
	else:
		out["refused"][name] = None

plate = SPEC["placards"]["plate"]
refused("bare", {"placards": {"plate": {**plate, "at": [250, 141, -10]}}})
refused("step", {"placards": {"plate": {**plate, "at": [245.9, 145, -14.85], "turn": 0, "size": [1.0, 1.0]}}})
refused("glyph", {"placards": {"plate": {**plate, "columns": [{"at": [0.2, 0.3], "pitch": 0.3, "height": 0.12, "lines": ["A,B"]}]}}})
refused("long", {"placards": {"plate": {**plate, "columns": [{"at": [0.2, 0.3], "pitch": 0.3, "height": 0.12, "lines": ["ABCDEFGHIJKLMNOPQRSTUVWXYZ"]}]}}})
refused("grip", {"rivets": {"row": {**SPEC["rivets"]["row"], "from": [264.5, 141.5, -15], "to": [267.5, 141.5, -15], "pitch": 0.5}}})
refused("legend", {"stencils": {"letters": {**SPEC["stencils"]["letters"], "at": [265.8, 146.1, -15], "right": [-1, 0, 0]}}})
refused("wall", {"cords": {"lead": {**SPEC["cords"]["lead"], "coil": {**SPEC["cords"]["lead"]["coil"], "to": [270.3, 136.5, -12.5], "thickness": 0.8}}}})
refused("bracket", {"cords": {"lead": {**SPEC["cords"]["lead"], "top": [270, 144, -14.6]}}})

# the bakes' key reads details.py's code: a copy of it with a line added keys
# differently, an exact copy the same
mesh = bpy.data.meshes.new("plate")
mesh.from_pydata([(0, 0, 0), (0.1, 0, 0), (0.1, 0.1, 0), (0, 0.1, 0)], [], [(0, 1, 2, 3)])
mesh.attributes.new("finish", "FLOAT", "FACE")
mesh.materials.append(bpy.data.materials.new("cockpit"))   # keyed() names a region's key by its material
o = bpy.data.objects.new("plate", mesh)
bpy.context.scene.collection.objects.link(o)
paint = d.FACTS["layout"]["panel"]["paint"]
keys = {"base": d.keyed(o, [o], paint).hex()}
source = open(details.__file__).read()
for case, text in (("copy", source), ("changed", source + "\n# a line more\n")):
	path = Path(folder) / case / "details.py"
	path.parent.mkdir()
	path.write_text(text)
	spec = importlib.util.spec_from_file_location("details", path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	sys.modules["details"] = module
	keys[case] = d.keyed(o, [o], paint).hex()
sys.modules["details"] = details
out["keys"] = keys

# the jet's own cockpit: every detail seen from the seat's eyes, none near a grip
c = d.assembled(None)
# its closed pieces built inside out: those whose faces enclose less than nothing
inverted, closed = [], 0
for material, pieces in c.pieces.items():
	for vertices, faces, bone, finish in pieces:
		edges = [(f[k], f[(k + 1) %% len(f)]) for f in faces for k in range(len(f))]
		if len(set(edges)) != len(edges) or {(b, a) for a, b in edges} != set(edges):
			continue
		closed += 1
		middle = sum(vertices, Vector()) / len(vertices)
		if sum((vertices[f[0]] - middle).dot((vertices[f[k]] - middle).cross(vertices[f[k + 1]] - middle)) for f in faces for k in range(1, len(f) - 1)) < 0:
			inverted.append([material, finish, bone, [round(v / 0.0254, 2) for v in vertices[0]]])
out["shells"] = {"closed": closed, "inverted": inverted}
first, last = caught["pieces"]
vertices, triangles, owners = [], [], []
for material, entries in c.pieces.items():
	for k, (points, faces, bone, finish) in enumerate(entries):
		base = len(vertices)
		vertices += [Vector(p) for p in points]
		for face in faces:
			for j in range(1, len(face) - 1):
				triangles.append((base + face[0], base + face[j], base + face[j + 1]))
				owners.append(k if material == "cockpit" else -1)
tree = BVHTree.FromPolygons(vertices, triangles, epsilon=0.0)
eyes = d.places()
unseen = []
for k in range(first, last):
	points, faces, bone, finish = c.pieces["cockpit"][k]
	seen = False
	for face in faces:
		corners = [Vector(points[i]) for i in face]
		middle = sum(corners, Vector()) / len(corners)
		normal = (corners[1] - corners[0]).cross(corners[2] - corners[0])
		for eye in eyes:
			if normal.dot(eye - middle) <= 0:
				continue
			ray = middle - eye
			hit = tree.ray_cast(eye, ray.normalized(), ray.length + 0.001)
			if hit[0] is not None and owners[hit[2]] == k and (hit[0] - middle).length < 0.0005:
				seen = True
				break
		if seen:
			break
	if not seen:
		unseen.append([round(x, 2) for x in place(sum((Vector(p) for p in points), Vector()) / len(points))])
hidden = []
for l in c.legends[caught["legends"][0]:caught["legends"][1]]:
	centre = c.hinges[l["joint"]] + Vector((l["at"][0], -l["at"][2], l["at"][1]))
	normal = Vector((l["right"][0], -l["right"][2], l["right"][1])).cross(Vector((l["up"][0], -l["up"][2], l["up"][1])))
	if not any(normal.dot(eye - centre) > 0 and tree.ray_cast(eye, (centre - eye).normalized(), (centre - eye).length - 0.003)[0] is None for eye in eyes):
		hidden.append(l["text"])
gaps = {}
for name, grip in c.grips.items():
	centre = c.hinges[grip.get("on", name)] + Vector((grip["centre"][0], -grip["centre"][2], grip["centre"][1]))
	gaps[name] = min((Vector(p) - centre).length for points, faces, bone, finish in c.pieces["cockpit"][first:last] for p in points) - grip["radius"]
out["jet"] = {"pieces": last - first, "legends": [l["text"] for l in c.legends[caught["legends"][0]:caught["legends"][1]]],
	"groups": sorted({l["group"] for l in c.legends[caught["legends"][0]:caught["legends"][1]]}), "unseen": unseen, "hidden": hidden,
	"gap": min(gaps.values()) / I, "nearest": min(gaps, key=gaps.get)}
json.dump(out, open(folder + "/out.json", "w"))
"""


class DetailsTest(unittest.TestCase):
	# details.py: each kind of small fitting laid on a flat wall (BL -15,
	# facing inboard) by its ray, sitting on it; the parts refused that would
	# stand off their surface, over a step, in letters the legends' face lacks,
	# past their plate, by a grip, over a legend or through the wall; the bakes keyed by details.py's code; and on the jet's
	# own cockpit, every detail seen from the seat's eyes and clear of every
	# control's grip
	@classmethod
	def setUpClass(cls):
		folder = Path(tempfile.mkdtemp(prefix="details"))
		script = folder / "driver.py"
		script.write_text(DETAILS % {"here": str(HERE)})
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(folder)],
			capture_output=True, text=True, timeout=1200)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads((folder / "out.json").read_text())

	def test_no_piece_of_the_jets_own_cockpit_is_built_inside_out(self):
		# its faces turned in, only its far side shows, on whatever it lies on: the handles' black stripes lay in the
		# plane of their yellow
		self.assertGreater(self.out["shells"]["closed"], 1500)
		self.assertEqual(self.out["shells"]["inverted"], [])

	def test_a_placard_stands_its_depth_off_the_wall_turned_with_its_lines_on_its_front(self):
		case = self.out["flat"]["plate"]
		(plate,) = case["pieces"]
		self.assertEqual(plate["finish"], "black")
		buttlines = [v[2] for v in plate["vertices"]]
		self.assertAlmostEqual(min(buttlines), -15 - 0.01, places=3)   # its back sunk 0.01 in into the wall
		self.assertAlmostEqual(max(buttlines), -15 + 0.04, places=3)   # its front its depth off it
		self.assertEqual([l["text"] for l in case["legends"]], ["AB 12", "CD-3/4"])   # the blank line skipped
		for l in case["legends"]:
			self.assertAlmostEqual(l["at"][2], -15 + 0.05, places=3)   # on the front
			self.assertEqual(l["group"], "placard")
			# turned 10 deg from level: forward (as the pilot sees the left wall) and rising
			self.assertAlmostEqual(l["right"][0], -math.cos(math.radians(10)), places=4)
			self.assertAlmostEqual(l["right"][1], math.sin(math.radians(10)), places=4)
		# the second line two pitches down the plate from the first (the blank
		# one between), each centred on its own ink from the column's left end
		first, second = (l["at"] for l in case["legends"])
		offset = [b - a for a, b in zip(first, second)]
		right = [-math.cos(math.radians(10)), math.sin(math.radians(10)), 0]
		up = [math.sin(math.radians(10)), math.cos(math.radians(10)), 0]
		self.assertAlmostEqual(-sum(o * u for o, u in zip(offset, up)), 0.6, places=3)
		self.assertAlmostEqual(sum(o * r for o, r in zip(offset, right)), 0.12 * (self.span("CD-3/4") - self.span("AB 12")) / 2, places=3)
		# the first's left end 0.2 in in from the plate's left edge (the plate
		# 2 in wide about FS 250, WL 141)
		left = [f - 0.12 * self.span("AB 12") / 2 * r for f, r in zip(first, right)]
		edge = [c - 1.0 * r for c, r in zip((250, 141), right[:2])]
		self.assertAlmostEqual(sum((a - b) * r for a, b, r in zip(left[:2], edge, right[:2])), 0.2, places=3)

	def test_a_stencil_lies_on_its_surface_along_its_right(self):
		case = self.out["flat"]["letters"]
		self.assertEqual(case["pieces"], [])
		self.assertEqual([l["text"] for l in case["legends"]], ["XY 9", "Z"])
		for l in case["legends"]:
			self.assertAlmostEqual(l["at"][2], -15 + 0.01, places=3)
			self.assertEqual([round(x, 4) for x in l["right"]], [0, -1, 0])   # reading down the wall
		# each line starts at its column's left end: the first at the place, the next a pitch aft (up is forward)
		first, second = case["legends"]
		self.assertAlmostEqual(first["at"][1], 143 - 0.5 * first["height"] * self.span("XY 9"), places=3)
		self.assertAlmostEqual(second["at"][0] - first["at"][0], 0.2, places=3)

	def span(self, text):
		face = json.loads((HERE.parent.parent / "web/src/assets/ms33558.json").read_text())["glyphs"]
		return sum(face[c]["advance"] for c in text) - face[text[-1]]["advance"] + face[text[-1]]["width"]

	def test_a_rivet_row_is_centred_on_its_line_each_head_on_the_surface(self):
		pieces = self.out["flat"]["row"]["pieces"]
		self.assertEqual(len(pieces), 5)   # 4.5 in at 1 in apart: 5 heads, a quarter inch in from each end
		middles = []
		for piece in pieces:
			buttlines = [v[2] for v in piece["vertices"]]
			self.assertAlmostEqual(max(buttlines), -15 + 0.06, places=3)   # standing its height off the wall
			self.assertAlmostEqual((max(buttlines) + min(buttlines)) / 2, -15, places=3)   # its middle on the wall
			stations = [v[0] for v in piece["vertices"]]
			self.assertAlmostEqual(max(stations) - min(stations), 0.2, places=3)
			middles.append((max(stations) + min(stations)) / 2)
		self.assertEqual([round(m, 3) for m in middles], [260.25, 261.25, 262.25, 263.25, 264.25])

	def test_a_cords_connector_hangs_off_the_wall_on_its_bracket_its_coil_ending_on_the_floor(self):
		ring, body, bracket, coil = self.out["flat"]["lead"]["pieces"]
		for piece in (ring, body, coil):
			self.assertGreater(min(v[2] for v in piece["vertices"]), -15 + 0.05)   # clear of the wall
		self.assertAlmostEqual(min(v[2] for v in bracket["vertices"]), -15 - 0.01, places=3)   # the bracket into the wall
		self.assertAlmostEqual(max(v[1] for v in ring["vertices"]), 144, places=3)   # hanging from its top
		self.assertAlmostEqual(min(v[1] for v in body["vertices"]), 144 - 1.7, places=3)
		# its last turn, leaning with the coil, resting 0.01 in over the floor (WL 136)
		self.assertGreater(min(v[1] for v in coil["vertices"]), 136 + 0.01 - 1e-3)
		self.assertLess(min(v[1] for v in coil["vertices"]), 136 + 0.025)
		# every point of the coil within its turns' radius and the cord's of
		# its axis, from just inside the connector's foot to its end over the
		# floor under `to`, its middle the cord's radius and its lean's dip up
		foot, end = [270, 144 - 1.7 + 0.05, -14.2], [270.3, 136, -13.8]
		for k in range(3):
			axis = [e - f for e, f in zip(end, foot)]
			length = math.sqrt(sum(a * a for a in axis))
			end[1] = 136 + 0.07 + 0.01 + 0.43 * math.sqrt(1 - (axis[1] / length) ** 2)
		axis = [e - f for e, f in zip(end, foot)]
		length = math.sqrt(sum(a * a for a in axis))
		for v in coil["vertices"]:
			offset = [p - f for p, f in zip(v, foot)]
			along = sum(o * a for o, a in zip(offset, axis)) / length
			self.assertLess(math.sqrt(max(sum(o * o for o in offset) - along * along, 0)), 0.43 + 0.07 + 1e-3)
			self.assertGreater(along, -0.07 - 1e-3)
			self.assertLess(along, length + 0.07 + 1e-3)

	def test_a_part_is_refused_off_its_surface_over_a_step_in_a_letter_outside_the_face_or_past_its_plate(self):
		refused = self.out["refused"]
		self.assertIn("no surface", refused["bare"] or "")
		self.assertIn("out of flat", refused["step"] or "")
		self.assertIn("not in the legends' face", refused["glyph"] or "")
		self.assertIn("past its column", refused["long"] or "")

	def test_a_part_is_refused_by_a_grip_a_legend_a_wall_its_coil_or_ring_meets_or_a_handle_narrower_than_it(self):
		refused = self.out["refused"]
		self.assertIn("switch's grip", refused["grip"] or "")
		self.assertIn("over the legend 'SWITCH'", refused["legend"] or "")
		self.assertIn("surface behind it", refused["wall"] or "")
		self.assertIn("inside its own ring", refused["bracket"] or "")

	def test_the_bakes_are_keyed_by_the_details_code(self):
		keys = self.out["keys"]
		self.assertEqual(keys["copy"], keys["base"])
		self.assertNotEqual(keys["changed"], keys["base"])

	def test_on_the_jet_every_detail_is_seen_from_the_seat_and_clear_of_every_grip(self):
		jet = self.out["jet"]
		self.assertGreater(jet["pieces"], 0)
		self.assertTrue(jet["legends"])
		self.assertEqual(jet["groups"], ["placard"])
		self.assertEqual(jet["unseen"], [], "details no eye in the head's travel sees")
		self.assertEqual(jet["hidden"], [], "detail lettering no eye in the head's travel sees")
		self.assertGreater(jet["gap"], 0.05, f"a detail {jet['gap']:.3f} in from {jet['nearest']}'s grip")


class SplitTest(unittest.TestCase):
	# The jet's paint regions (layout.panel paint regions, cockpit.py region()), without Blender: the panel's atlas
	# takes every module whose middle stands forward of the consoles' fronts (the instrument panel, its side panels
	# and the pedestal), and each console's atlas every module aft of them on its side
	@classmethod
	def setUpClass(cls):
		import ast
		tree = ast.parse((HERE / "cockpit.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "region"]
		space = {}
		exec(compile(ast.Module(body=found, type_ignores=[]), "cockpit.py", "exec"), space)
		cls.region = staticmethod(space["region"])
		layout = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]
		cls.regions = layout["paint"]["regions"]
		cls.modules = {n: m["corners"] for n, m in layout["modules"].items() if isinstance(m.get("corners"), list) and isinstance(m["corners"][0], list)}

	def test_the_panel_takes_what_stands_forward_of_the_consoles_and_each_console_what_stands_aft_on_its_side(self):
		front = min(c[0] for n, corners in self.modules.items() if n.startswith("console_") for c in corners)
		ahead = 0
		for name, corners in sorted(self.modules.items()):
			station = (min(c[0] for c in corners) + max(c[0] for c in corners)) / 2
			buttline = (min(c[2] for c in corners) + max(c[2] for c in corners)) / 2
			want = "panel" if station < front else ("left" if buttline < 0 else "right")
			ahead += want == "panel"
			self.assertEqual(self.region(self.regions, station, buttline), want, f"{name} at FS {station:.1f}, BL {buttline:.1f}")
		self.assertGreater(ahead, 20)   # the displays, the UFC, the side panels and the rest of the instrument panel


class KeyTest(unittest.TestCase):
	# The key the panels' bakes are kept under (cockpit.py keyed(), --keys):
	# the same for the same layout; changed by a mesh the bakes' rays meet
	# beside the panels (the HUD's combiner moved 0.1 in forward, the panels
	# themselves unchanged); unchanged by what no bake sees (a legend's wording);
	# written from a draft as from a painted build
	CASES = {"base": lambda l: None, "again": lambda l: None, "draft": lambda l: None,
		"combiner": lambda l: [p.__setitem__(0, p[0] - 0.1) for p in l["hud"]["glass"]["front"]["corners"]],
		"legend": lambda l: l["modules"]["trial"]["parts"][0]["legends"][0].__setitem__(0, "2"),
		"rest": lambda l: l["rests"]["joints"]["trial_dimmer"].__setitem__("rest", 0.6)}

	@classmethod
	def setUpClass(cls):
		from concurrent.futures import ThreadPoolExecutor
		cls.folder = Path(tempfile.mkdtemp(prefix="keys"))
		with ThreadPoolExecutor(2) as pool:
			cls.keys = dict(zip(cls.CASES, pool.map(cls.keyed, cls.CASES)))

	@classmethod
	def keyed(cls, name):
		layout = json.loads(json.dumps(LAYOUT))
		cls.CASES[name](layout)
		where = cls.folder / name
		where.mkdir()
		(where / "layout.json").write_text(json.dumps(layout))
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE / "cockpit.py"), "--",
			str(where / "c.glb"), str(where / "c.json"), "--layout", str(where / "layout.json"), "--keys", str(where / "keys.json"), *(["--draft"] if name == "draft" else [])],
			capture_output=True, text=True, timeout=600)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		return json.loads((where / "keys.json").read_text())

	def test_the_same_layout_keys_the_same(self):
		self.assertEqual(self.keys["again"], self.keys["base"])

	def test_each_region_keys_its_own_bakes(self):
		# the panels' own and each region the layout's pieces reach
		# (layout.panel paint regions: the test layout reaches all three),
		# each under a key of its own
		base = self.keys["base"]
		self.assertEqual(sorted(base), ["cockpit", "cockpit_left", "cockpit_panel", "cockpit_right"])
		self.assertEqual(len(set(base.values())), len(base))

	def test_a_mesh_beside_the_panels_counts(self):
		for region, key in self.keys["base"].items():
			self.assertNotEqual(self.keys["combiner"][region], key, region)

	def test_how_a_control_stands_counts(self):
		# the faces nothing sees depend on where the controls may stand (cockpit.py sighted())
		for region, key in self.keys["base"].items():
			self.assertNotEqual(self.keys["rest"][region], key, region)

	def test_what_no_bake_sees_does_not_count(self):
		self.assertEqual(self.keys["legend"], self.keys["base"])

	def test_a_draft_writes_the_key_a_painted_build_bakes_under(self):
		self.assertEqual(self.keys["draft"], self.keys["base"])


class SimpleTest(unittest.TestCase):
	# The exterior's simple cockpit (cockpit.py simple()): the detailed
	# cockpit's pieces, each where its controls rest, the small ones dropped
	@classmethod
	def setUpClass(cls):
		cls.out = drive(LAYOUT, ("trial_dimmer", "detent_knob"))

	def triangles(self, smallest):
		return sum(m["triangles"] for g in self.out["simple"][smallest].values() for m in g.values())

	def test_it_keeps_every_piece_at_no_floor_and_drops_the_small_ones_at_one(self):
		# every piece its controls show at rest, none they hide (a stowed part)
		self.assertEqual(self.triangles("0.0"), self.out["triangles"])
		self.assertGreater(self.out["hidden"], 0)
		self.assertLess(self.triangles("1.0"), self.triangles("0.0"))
		self.assertGreater(self.triangles("1.0"), 0)
		self.assertEqual(self.triangles("1000000.0"), 0)

	def test_each_control_stands_where_it_rests(self):
		# trial_dimmer rests at 0.5 and detent_knob at 2 (LAYOUT rests): their
		# corners furthest from their hinges, posed at those rests, are among
		# the simple cockpit's corners, and as built (their first detent) are not
		corners = [v for g in self.out["simple"]["0.0"].values() for m in g.values() for v in m["vertices"]]
		for name, pose in self.out["posed"].items():
			self.assertGreater(math.dist(pose["rest"], pose["built"]), 0.02, name)
			self.assertLess(min(math.dist(pose["rest"], v) for v in corners), 1e-3, name)
			self.assertGreater(min(math.dist(pose["built"], v) for v in corners), 1e-3, name)


class FrameTest(unittest.TestCase):
	# The cockpit photos' solve's frame against the jet's (layout.panel
	# registration, cockpit.py Frame): a module given in the solve's frame
	# built turned nose up by the registration's pitch about its pivot, and
	# one marked `frame`: "jet" built where its corners say
	REGISTRATION = {"pivot": [200, 146, 0], "pitch": 5.0}   # 13 in from the trial module: 1.1 in of turn

	@classmethod
	def setUpClass(cls):
		turned = json.loads(json.dumps(LAYOUT))
		turned["registration"] = cls.REGISTRATION
		jet = json.loads(json.dumps(turned))
		jet["modules"]["trial"]["frame"] = "jet"
		from concurrent.futures import ThreadPoolExecutor
		with ThreadPoolExecutor(3) as pool:
			cls.base, cls.turned, cls.jet = pool.map(lambda layout: drive(layout, ("trial_dimmer",))["posed"]["trial_dimmer"]["built"], (LAYOUT, turned, jet))

	def test_a_module_in_the_solves_frame_is_turned_into_the_jets(self):
		want = solved(self.base, self.REGISTRATION)
		self.assertGreater(math.dist(want, self.base), 0.1)   # the turn moves it measurably
		self.assertLess(math.dist(self.turned, want), 1e-4, (self.turned, want))

	def test_a_module_in_the_jets_frame_is_built_where_its_corners_say(self):
		self.assertLess(math.dist(self.jet, self.base), 1e-4, (self.jet, self.base))


class FigureTest(unittest.TestCase):
	# The pilot (pilot.py figure()) in the facts' own cockpit: his helmet
	# where the exterior's photos see it, his right hand on the stick's grip, his left on the
	# throttles, his feet on the pedals, all of him inside the cockpit's
	# walls and under the canopy
	@classmethod
	def setUpClass(cls):
		cls.out = drive(None)
		cls.facts = json.loads((HERE / "facts.json").read_text())["layout"]

	def nearest(self, point):
		return min(math.dist(point, v) for v in self.out["figure"]["vertices"])

	def closed(self, grip):
		# how far a grip stands off the middle of what of him lies within 3 in of it: a hand closed round the grip
		# lies on every side of it, one beside it on one side alone
		round_ = [v for v in self.out["figure"]["vertices"] if math.dist(grip, v) < 3.0]
		self.assertGreater(len(round_), 100, grip)
		return math.dist(grip, [sum(axis) / len(round_) for axis in zip(*round_)])

	def test_his_helmet_stands_where_the_exterior_photos_see_it_clear_of_the_headrest(self):
		# his head placed by the photos' helmet (layout.cockpit helmet): the
		# highest of what he wears on it, the sight's cover, on its top and the
		# shell's back on its back; nothing of it over the headrest pad's
		# height passing behind the pad's front, the pad `thickness` ahead of
		# the headbox's raked face; and his eyes behind the visor's middle
		helmet, parts = self.facts["cockpit"]["helmet"], self.out["figure"]["parts"]
		worn = [v for name in ("helmet", "roll", "sight", "cover", "visor", "pads") for v in parts[name]]
		self.assertAlmostEqual(max(v[1] for v in worn), helmet["top"], delta=0.05)
		self.assertAlmostEqual(max(v[0] for v in parts["helmet"]), helmet["back"], delta=0.1)
		box = self.facts["panel"]["seat"]["headbox"]
		pad, (low, high) = box["headrest"], box["front"]
		behind = [v[0] - (low + (high - low) * (v[1] - box["bottom"]) / (box["top"] - box["bottom"]) - pad["thickness"])
			for v in worn if pad["bottom"] < v[1] < pad["top"]]
		self.assertLess(max(behind), -0.5)
		eye = self.out["figure"]["eye"]
		ahead = [eye[0] - v[0] for v in parts["visor"] if abs(v[1] - eye[1]) < 0.75 and abs(v[2]) < 0.75]
		self.assertTrue(ahead and 1.0 < min(ahead) and max(ahead) < 3.5, ahead)

	def columns(self):
		# his visor's corners ring by ring round his face, each ring's outer ones from the hem up (pilot.py bowl())
		levels, corners = self.facts["pilot"]["gear"]["visor"]["levels"] + 1, self.out["figure"]["parts"]["visor"]
		rings = [corners[k:k + 2 * levels] for k in range(0, len(corners), 2 * levels)]
		self.assertEqual(len(rings), self.facts["pilot"]["gear"]["visor"]["turns"] + 1)
		return [ring[:levels] for ring in rings]

	def test_his_sight_covers_his_brow_with_the_visor_up_inside_its_lip(self):
		# the sight as the jets' pilots wear it (dvids9820808, dvids9633877): its display unit out over the brow to 11.6 to
		# 12.2 in ahead of the shell's back, its lip there 2.5 to 3.1 in under the helmet's top; and the visor's top edge a
		# tenth of an inch or more inside it all the way round, so no part of the visor grazes or breaks its surface
		helmet, sight = self.facts["cockpit"]["helmet"], self.out["figure"]["parts"]["sight"]
		self.assertAlmostEqual(helmet["back"] - min(v[0] for v in sight), 11.9, delta=0.3)
		front = [v for v in sight if helmet["back"] - v[0] > 11.0 and abs(v[2]) < 1.0]
		self.assertAlmostEqual(helmet["top"] - min(v[1] for v in front), 2.8, delta=0.3)
		levels, sunk = self.facts["pilot"]["gear"]["visor"]["levels"] + 1, self.out["figure"]["sunk"]
		top = [max(sunk[k + levels - 1: k + levels + 1]) for k in range(0, len(sunk), 2 * levels)]
		self.assertLess(max(top), -0.1, top)

	def test_his_visors_hem_is_unbroken_and_comes_down_over_the_masks_top(self):
		# each of the visor's rows up from its hem a rise and never a fold back on itself, its hem's height moving by less
		# than 0.4 in from one column to the next; and at the nose and at either cheek the mask's top edge up behind the
		# hem, no face bare between them (dvids9633877, dvids9820808)
		columns = self.columns()
		for column in columns:
			for a, b in zip(column, column[1:]):
				self.assertGreater(b[1] - a[1], 0.2, column)
				self.assertLess(math.hypot(b[0] - a[0], b[2] - a[2]), 1.2 * (b[1] - a[1]), column)
		hem = [column[0] for column in columns]
		self.assertLess(max(abs(b[1] - a[1]) for a, b in zip(hem, hem[1:])), 0.4)
		mask = self.out["figure"]["parts"]["mask"]
		for low, high in ((-1.6, -1.0), (-0.4, 0.4), (1.0, 1.6)):
			edge = [v[1] for v in hem if low <= v[2] <= high]
			self.assertTrue(edge, (low, high))
			self.assertGreater(max(v[1] for v in mask if low <= v[2] <= high), max(edge), (low, high))

	def test_his_cloth_folds_softly_with_no_lines_on_it(self):
		# the shade his cloth wears (cockpit.py cloth()) moving by less than a twelfth over a tenth of an inch, and as far
		# to the light as to the dark, within a third: a line drawn on it does neither
		for shade in self.out["figure"]["cloth"]:
			step = max(max(abs(row[k + 2] - row[k]) for row in shade for k in range(len(row) - 2)), max(abs(b - a) for one, two in zip(shade, shade[2:]) for a, b in zip(one, two)))
			self.assertLess(step, 1 / 12)
			values = sorted(v for row in shade for v in row)
			low, middle, high = (values[int(len(values) * share)] for share in (0.02, 0.5, 0.98))
			self.assertGreater(high - low, 0.1)
			self.assertLess((middle - low) / (high - middle), 4 / 3)

	def test_his_neck_and_collar_stand_clear_of_the_seats_back(self):
		# the head and neck, down into the collar, a quarter inch or more
		# ahead of the back pad's face, its line carried on up past the pad's
		# head, and the collar behind the neck ahead of it too
		(f0, w0), (f1, w1) = (self.facts["panel"]["seat"]["back"][k] for k in ("foot", "head"))
		for name, room in (("head", 0.25), ("collar", 0.0)):
			behind = max(v[0] - (f0 + (f1 - f0) * (v[1] - w0) / (w1 - w0)) for v in self.out["figure"]["parts"][name])
			self.assertLess(behind, -room, name)

	def test_he_wears_what_the_photos_show_in_its_own_finishes(self):
		# the parts that make him a pilot and not a mannequin, each in its own
		# finish, each finish painted and given its roughness, inside the
		# triangles the outside views can spend on him
		want = {"suit", "vest", "collar", "riser", "webbing", "helmet", "sight", "visor", "roll", "mask", "muzzle", "hose", "glove", "boot", "skin", "rubber", "fitting"}
		self.assertLessEqual(want, set(self.out["figure"]["finishes"]))
		surface = self.facts["panel"]["paint"]["surface"]["roughness"]
		for name in self.out["figure"]["finishes"]:
			self.assertIn(name, self.facts["panel"]["finishes"]["colours"])
			self.assertIn(name, surface)
		self.assertLess(self.out["figure"]["triangles"], 32000)

	def test_his_hands_close_on_the_stick_and_the_throttles(self):
		# the stick's grip, 0.42 of the way from its collar to its crown (the
		# facts' own points), in the middle of the glove round it; the tops of
		# both throttles, where they rest, in the middle of the left glove, its
		# surface within an inch and three quarters of the left one's grip's
		# middle (layout.panel throttles: its foot, along and up it), read in
		# the solve's frame as the stick is and carried into the jet's
		registration = self.facts["panel"]["registration"]
		stick = self.facts["panel"]["stick"]
		grip = solved([n + (t - n) * 0.42 for n, t in zip(stick["neck"], stick["top"])], registration)
		self.assertLess(self.closed(grip), 0.5)
		left = self.facts["panel"]["throttles"]["left"]
		origin, x, z = solved(left["origin"], registration), solved(left["x"], registration, True), solved(left["z"], registration, True)
		middle = [o + 1.6 * a + 1.9 * b for o, a, b in zip(origin, x, z)]   # half the grip's profile along and up from its foot
		self.assertLess(self.nearest(middle), 1.75)
		self.assertLess(self.closed(self.out["figure"]["levers"]), 0.6)

	def test_his_feet_are_on_the_pedals(self):
		# each boot on its pedal's plate by the ball of the foot, its toe 3.5 to 5 in past the plate's middle
		plate = self.facts["panel"]["pedals"]["plate"]
		for side in (-1, 1):
			self.assertLess(self.nearest([plate[0], plate[1], side * plate[2]]), 2.5, side)
			toe = min(v[0] for v in self.out["figure"]["vertices"] if v[2] * side > 1.0)
			self.assertTrue(3.5 < plate[0] - toe < 5.0, (side, toe))

	def test_his_seams_lie_on_his_clothes_in_unbroken_lines(self):
		# each seam, zip and row of webbing as laid (pilot.py stitching()): on
		# the surface of the suit, the vest or the collar, each point no
		# further from the next than a little over its quarter-inch step (laid
		# on the nearest of the whole figure, the zip hopped 2.7 in onto the
		# hose and across the chest, and the sleeves' seams 0.4-0.7 in onto
		# the trunk and across the elbows, each painting as dashes)
		seams = self.out["seams"]
		self.assertEqual({kind for kind, _, _ in seams}, {"seam", "zip", "row"})
		for n, (kind, points, off) in enumerate(seams):
			self.assertLess(off, 0.01, (n, kind))
			self.assertGreaterEqual(len(points), 4, (n, kind))   # no scraps, where a line passes under what lies over it
			self.assertLess(max(math.dist(a, b) for a, b in zip(points, points[1:])), 0.6, (n, kind))

	def test_his_shoulders_round_over_the_acromions_under_the_harness(self):
		# the suit covers the joints under the acromions by the arm's own
		# flesh, and the harness and the hose lie on what he wears, never
		# through it
		self.assertLess(max(self.out["figure"]["acromions"]), -1.0)
		self.assertGreater(min(self.out["figure"]["clearance"]), -0.05)

	def test_he_stays_inside_the_walls_and_under_the_canopy(self):
		vertices = self.out["figure"]["vertices"]
		self.assertLess(max(abs(v[2]) for v in vertices), 16.0)   # the walls at BL 14.6-16.9
		self.assertLess(max(v[1] for v in vertices), 162.3)       # the canopy's crown
		self.assertGreater(min(v[1] for v in vertices), 118.0)   # the floor


FORMS = r"""
import json, sys
sys.path.insert(0, %(here)r)
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import cockpit as d
out, trials = sys.argv[sys.argv.index("--") + 1:][:2]
trials = json.loads(open(trials).read())
I = d.INCH

def st(v):
	return [d.ORIGIN["station"] - v[0] / I, v[2] / I + d.ORIGIN["waterline"], -v[1] / I]

def back(v):
	# the engine's frame to Blender's
	return Vector((v[0], -v[2], v[1]))

class Rays:
	# the fixed parts, a ray from a point along a direction meeting them: how far (in) and in what finish
	def __init__(self, c):
		vertices, faces, self.finishes = [], [], []
		for vs, fs, bone, finish in c.pieces.get("cockpit", []):
			if bone == "fixed":
				faces += [[len(vertices) + i for i in f] for f in fs]
				vertices += [Vector(v) for v in vs]
				self.finishes += [finish] * len(fs)
		self.tree = BVHTree.FromPolygons(vertices, faces)
	def __call__(self, start, along):
		place, normal, index, distance = self.tree.ray_cast(start, along.normalized())
		return None if place is None else [distance / I, self.finishes[index], st(place)]

result = {}
for name, trial in trials.items():
	c = d.assembled(trial["layout"])
	entry = {"pieces": [{"finish": finish, "bone": bone, "vertices": [st(v) for v in vs], "faces": [list(f) for f in fs]} for vs, fs, bone, finish in c.pieces["cockpit"]]}
	module = trial["layout"]["modules"].get(name)
	if module:
		face = d.Face([d.at(*p) for p in module["corners"]])
		def local(p):
			q = p - face.origin
			return [q.dot(face.across) / I, q.dot(face.down) / I, q.dot(face.normal) / I]
		entry["pieces"] = [{"finish": finish, "bone": bone, "vertices": [local(Vector(v)) for v in vs]} for vs, fs, bone, finish in c.pieces["cockpit"]]
		entry["strokes"] = [[[local(back(l["at"]) + back(l["right"]) * (x * l["height"]) + back(l["up"]) * (y * l["height"])) for x, y in line] for line in l["strokes"]] for l in c.legends if "strokes" in l]
		cast = Rays(c)
		entry["cast"] = [cast(face.at(u, v, 3.0), -face.normal) for u, v in trial.get("cast", [])]
	result[name] = entry

# the facts' own cockpit
c = d.assembled(None)
panel = d.FACTS["layout"]["panel"]
cast = Rays(c)
bow, glass, ends, lean, inwards = d.bowline(panel["arch"])
result["arch"] = [{"bow": st(bow[i]), "down": -inwards[i].z, "cast": [cast(bow[i] + inwards[i] * (depth * I) + lean * (0.5 * I), -lean) for depth in (0.1, 0.3, 0.42, 0.48, 0.7, 0.85, 1.0, 1.2, 1.5, 1.55, 1.66, 1.75)]}
	for i in range(ends[0], ends[1] + 1, d.STEPS)]
foot, eye = (d.at(*panel["actuator"][k]) for k in ("foot", "eye"))
result["actuator"] = []
for k in range(17):
	at = lambda drive: k / 16 if drive == "cockpit.canopy" else 0.0
	canopy, tube, rod = (d.posed(c, bone, at) for bone in ("canopy_gone", "actuator_slide", "actuator_swing"))
	result["actuator"].append({"drive": k / 16, "off": (canopy @ eye - tube @ eye).length / I, "foot": (rod @ foot - foot).length / I, "eye": st(canopy @ eye), "slide": (tube @ eye - rod @ eye).length / I})
result["ends"] = [max((v - foot).dot((eye - foot).normalized()) for vs, _, b, f in c.pieces["cockpit"] if b == bone and f == panel["actuator"][part]["finish"] for v in vs) / I
	for part, bone in (("rod", "actuator_swing"), ("tube", "actuator_slide"))]
result["bones"] = {bone: sum(len(fs) for vs, fs, b, f in c.pieces["cockpit"] if b == bone) for bone in ("canopy_gone", "actuator_slide", "actuator_swing")}
box = d.Face([d.at(*p) for p in panel["modules"]["canopy_switch"]["corners"]])
seat = d.at(d.FACTS["layout"]["eye"]["station"], d.FACTS["layout"]["eye"]["waterline"], 0)
def seen(point):
	hit = cast(seat, point - seat)
	return None if hit is None else [(point - seat).length / I - hit[0], hit[1], hit[2]]
result["box"] = {"top": [seen(box.at(box.width * a / 8, 0.0, -depth)) for a in range(1, 8) for depth in (0.1, 0.25, 0.4)],
	"face": [seen(box.at(box.width * a / 8, box.height / 2, 0.0)) for a in (1, 7)]}
aft = d.Face([d.at(*p) for p in panel["modules"]["console_left_aft"]["corners"]])
def spot(p):
	q = p - aft.origin
	return [q.dot(aft.across) / I, q.dot(aft.down) / I, q.dot(aft.normal) / I]
result["comm"] = {"joints": {n: spot(p) for n, p in c.hinges.items() if n.startswith(("volume_", "radio_", "landing_", "identification_", "antenna_", "hydraulic_isolate", "computer_power", "oxygen_"))},
	"stations": {n: st(p) for n, p in c.hinges.items() if n.startswith(("volume_", "radio_", "antenna_", "hydraulic_isolate", "computer_power"))},
	"legends": [[l["text"], spot(back(l["at"]))] for l in c.legends if l["text"]], "strokes": [[spot(back(l["at"])), [[spot(back(l["at"]) + back(l["right"]) * (x * l["height"]) + back(l["up"]) * (y * l["height"])) for x, y in line] for line in l["strokes"]]] for l in c.legends if "strokes" in l]}
json.dump(result, open(out, "w"))
"""


class FormsTest(unittest.TestCase):
	# The panel's fixed fittings on faces of their own (a boss, a plaque, an
	# upright tab, painted rules, a bezel hung in its bracket, a HUD's posts
	# given in the jet's frame), and in the facts' own cockpit the arch's
	# painted face, the canopy's actuator, the canopy switch's box and the
	# left console aft
	FORMS = {"corners": [[250, 101, -40], [250, 101, -34], [256, 101, -34], [256, 101, -40]], "depth": 0.2, "parts": [
		{"kind": "boss", "at": [1, 1], "steps": [[0.5, 0.15, "red"], [0.4, 0.3, "grey", 0.25], [0.1, 0.28, "black"]]},
		{"kind": "plaque", "outline": [[2, 0.5], [3, 0.5], [3.4, 1], [3, 2], [2, 2]], "proud": 0.25, "finish": "grey"},
		{"kind": "tab", "from": [1, 4], "to": [2, 4], "outline": [[0, -0.05], [1, -0.05], [1, 1.2], [0, 1.2]], "holes": [[[0.2, 0.8], [0.8, 0.8], [0.8, 1.0], [0.2, 1.0]]], "thickness": 0.1, "lean": 20, "finish": "red"}],
		"rules": [[[[[4, 1], [5, 1]], [[4.5, 1], [4.5, 2]]], 0.3]]}
	HUNG = {"corners": [[250, 60, -3], [250, 60, 3], [250, 54, 3], [250, 54, -3]], "depth": 0.3, "recess": 0.15, "window": [1, 1.5, 5, 5],
		"bezel": {"outline": [[1.4, 0.4], [4.6, 0.4], [5.8, 1.6], [5.8, 5.8], [0.2, 5.8], [0.2, 1.6]], "corner": 0.1},
		"bracket": {"outline": [[-0.3, 0], [6.3, 0], [6.3, 1.5], [5.75, 1.5], [4.65, 0.35], [1.35, 0.35], [0.25, 1.5], [-0.3, 1.5]], "proud": 0.1, "floor": [-0.2, 0.05, 6.2, 1.4],
			"screws": [[0.0, 1.0], [6.0, 1.0]], "head": {"radius": 0.11, "proud": 0.02, "finish": "red"}}}
	POSTS = {"legs": [[[230, 150, -3], [231, 154, -3]]], "width": 0.4, "depth": 0.3, "plate": {"outline": [[236, 142], [237, 143], [238, 142.5], [237, 140]], "buttline": -3}}

	@classmethod
	def setUpClass(cls):
		cls.facts = json.loads((HERE / "facts.json").read_text())["layout"]
		folder = Path(tempfile.mkdtemp(prefix="forms"))
		finishes = {"finishes": LAYOUT["finishes"]}
		starboard = [[[f, w, -b] for f, w, b in leg] for leg in cls.POSTS["legs"]]
		trials = {"forms": {"layout": {**finishes, "modules": {"forms": cls.FORMS}}, "cast": [[0.05, 0.05]]},
			"hung": {"layout": {**finishes, "modules": {"hung": cls.HUNG}}, "cast": [[3, 0.2], [3, 0.38], [3, 1.0], [0.4, 0.6], [5.6, 0.6], [0.6, 1.167], [0.5, 3], [3, 3]]},
			"posts": {"layout": {**finishes, "modules": {}, "registration": {"pitch": 20, "pivot": [230, 150, 0]},
				"hud": {**LAYOUT["hud"], "posts": {"left": {**cls.POSTS, "frame": "jet"}, "right": {**cls.POSTS, "legs": starboard, "plate": {**cls.POSTS["plate"], "buttline": 3}}}}}}}
		(folder / "trials.json").write_text(json.dumps(trials))
		script = folder / "driver.py"
		script.write_text(FORMS % {"here": str(HERE)})
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(folder / "out.json"), str(folder / "trials.json")],
			capture_output=True, text=True, timeout=900)
		if run.returncode:
			raise AssertionError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.out = json.loads((folder / "out.json").read_text())

	def about(self, middle, within, finish):
		# the trial fittings' pieces in a finish whose every point lies within `within` in of a middle on the face
		return [p["vertices"] for p in self.out["forms"]["pieces"] if p["finish"] == finish and all(math.hypot(u - middle[0], v - middle[1]) < within for u, v, _ in p["vertices"])]

	def test_a_boss_is_its_steps_on_one_middle_a_ring_where_a_step_has_a_hole(self):
		for finish, radius, proud, hole in (("red", 0.5, 0.15, None), ("grey", 0.4, 0.3, 0.25), ("black", 0.1, 0.28, None)):
			(vertices,) = self.about((1, 1), 0.6, finish)
			reach = [math.hypot(u - 1, v - 1) for u, v, _ in vertices]
			self.assertAlmostEqual(max(reach), radius, 3, finish)
			self.assertAlmostEqual(max(w for _, _, w in vertices), proud, 3, finish)
			if hole:
				self.assertAlmostEqual(min(reach), hole, 3, finish)

	def test_a_plaque_stands_its_outline_proud_of_the_face(self):
		(vertices,) = self.about((2.7, 1.2), 1.2, "grey")
		top = {(round(u, 3), round(v, 3)) for u, v, w in vertices if abs(w - 0.25) < 1e-3}
		self.assertEqual(top, {(2, 0.5), (3, 0.5), (3.4, 1), (3, 2), (2, 2)})
		self.assertAlmostEqual(min(w for _, _, w in vertices), 0, 3)

	def test_a_tab_stands_up_from_the_face_leaning_down_it_slotted(self):
		(vertices,) = self.about((1.5, 4), 1.0, "red")
		self.assertAlmostEqual(min(u for u, _, _ in vertices), 1, 3)
		self.assertAlmostEqual(max(u for u, _, _ in vertices), 2, 3)
		t = math.radians(20)
		self.assertAlmostEqual(max(w for _, _, w in vertices), 1.2 * math.cos(t) + 0.1 * math.sin(t), 3)   # its upper edge's near corner
		high = [v for _, v, w in vertices if w > 1.05]
		self.assertTrue(min(high) > 4.2 and max(high) < 4.6, high)   # 1.2 in up it stands 0.41 in down the face
		slot = [u for u, _, _ in vertices if 1.1 < u < 1.9]
		self.assertTrue(slot and abs(min(slot) - 1.2) < 1e-3 and abs(max(slot) - 1.8) < 1e-3)

	def test_a_modules_rules_are_painted_where_its_facts_draw_them(self):
		((first, second),) = self.out["forms"]["strokes"]
		for got, want in zip(first + second, ((4, 1), (5, 1), (4.5, 1), (4.5, 2))):
			self.assertLess(math.dist(got[:2], want), 1e-3)
			self.assertTrue(0.0 < got[2] < 0.03, got)

	def test_a_hung_bezel_stands_in_its_bracket_with_a_dark_floor_in_the_seam_between(self):
		# out from the face: the bracket's plate across its top 0.1 in proud, the seam under it down to the floor behind
		# the bezel, the bezel's own face level, its chamfered shoulder open to the bracket's plate, and the window's glass
		# behind the bezel's face
		bracket, seam, bezel, left, right, corner, side, window = ([3.0 - hit[0], hit[1]] if hit else None for hit in self.out["hung"]["cast"])
		self.assertTrue(all((bracket, seam, bezel, left, right, corner, side)), (bracket, seam, bezel, left, right, corner, side))
		for name, hit in (("bracket", bracket), ("left", left), ("right", right)):
			self.assertAlmostEqual(hit[0], 0.1, 3, name)
		self.assertTrue(seam and seam[0] < -0.25, seam)
		self.assertTrue(corner and corner[0] < -0.25, corner)
		for name, hit in (("bezel", bezel), ("side", side)):
			self.assertAlmostEqual(hit[0], 0.0, 3, name)
		self.assertTrue(window is None or window[0] < -0.1, window)
		heads = [p["vertices"] for p in self.out["hung"]["pieces"] if p["finish"] == "red"]
		self.assertEqual(len(heads), 2)
		self.assertEqual({round(max(w for _, _, w in head), 3) for head in heads}, {0.12})

	def test_a_huds_post_given_in_the_jets_frame_stands_where_its_points_say(self):
		# the port post is given in the jet's own frame, the starboard one, its mirror, in the cockpit photos' solve,
		# turned 20 deg nose up about its foot
		tops = {}
		for side in (-1, 1):
			points = [v for p in self.out["posts"]["pieces"] for v in p["vertices"] if 2.5 < side * v[2] < 3.5 and 145 < v[1] < 160]
			top = max(points, key=lambda v: v[1])
			tops[side] = top
		self.assertLess(math.dist(tops[-1][:2], (231, 154)), 0.35)
		t = math.radians(20)
		ahead, up = 230 - 231, 154 - 150
		self.assertLess(math.dist(tops[1][:2], (230 - (ahead * math.cos(t) - up * math.sin(t)), 150 + ahead * math.sin(t) + up * math.cos(t))), 0.35)

	def test_a_huds_posts_plate_stands_on_its_outline_as_thick_as_the_bars_are_wide_facing_out(self):
		t = math.radians(20)
		wanted = {-1: self.POSTS["plate"]["outline"]}
		# the right one's given in the photos' solve, turned about the registration's pivot
		wanted[1] = [(230 - ((230 - f) * math.cos(t) - (w - 150) * math.sin(t)), 150 + (230 - f) * math.sin(t) + (w - 150) * math.cos(t)) for f, w in wanted[-1]]
		plates = {}
		for piece in self.out["posts"]["pieces"]:
			side = 1 if piece["vertices"][0][2] > 0 else -1
			if all(min(math.dist(v[:2], p) for p in wanted[side]) < 0.002 for v in piece["vertices"]):
				plates[side] = piece
		self.assertEqual(set(plates), {-1, 1})
		for side, piece in plates.items():
			for f, w in wanted[side]:
				self.assertEqual(sorted(round(v[2], 3) for v in piece["vertices"] if math.dist(v[:2], (f, w)) < 0.002), sorted([side * 2.8, side * 3.2]))
			# each face turned out of the solid: its volume by them is its own, not less than nought
			volume = 0.0
			for face in piece["faces"]:
				a, *rest = (piece["vertices"][k] for k in face)
				for b, c in zip(rest, rest[1:]):
					volume -= sum(a[i] * (b[(i + 1) % 3] * c[(i + 2) % 3] - b[(i + 2) % 3] * c[(i + 1) % 3]) for i in range(3)) / 6   # stations mirror an axis
			self.assertAlmostEqual(volume, 0.4 * 3.0, 2)

	def test_the_arches_face_is_black_along_the_whole_bow_grey_inside_it_and_beaded_over_the_crown(self):
		# read off the face square to it at each of the bow's points: the black band 0.45 in wide everywhere, grey inside it
		# down both legs and over the crown, the pale bead on the last eighth of an inch of the crown's face and not on the legs
		arch, depths = self.facts["panel"]["arch"], (0.1, 0.3, 0.42, 0.48, 0.7, 0.85, 1.0, 1.2, 1.5, 1.55, 1.66, 1.75)
		legs = crown = 0
		for point in self.out["arch"]:
			at = dict(zip(depths, point["cast"]))
			near = {d: hit for d, hit in at.items() if hit and hit[0] < 0.6}   # on the face, half an inch in front of it
			self.assertLessEqual({0.1, 0.3, 0.42, 0.48, 0.7, 0.85}, set(near), point["bow"])   # face there everywhere, down to the legs' 0.9 in
			for d in (0.1, 0.3, 0.42):
				self.assertEqual(near[d][1], arch["band"]["finish"], (point["bow"], d))
				self.assertAlmostEqual(near[d][0], 0.5 - arch["band"]["proud"], 2, (point["bow"], d))
			self.assertEqual(near[0.48][1], arch["finish"], point["bow"])
			self.assertEqual(near[0.7][1], arch["finish"], point["bow"])
			if point["down"] < 0.4:
				legs += 1
				self.assertEqual(near[0.85][1], arch["finish"], point["bow"])   # no bead on the legs
				self.assertNotIn(1.0, near, point["bow"])                       # the face 0.9 in deep
			if point["down"] > 0.97:
				crown += 1
				self.assertEqual([near[d][1] for d in (1.2, 1.5, 1.55)], [arch["finish"], arch["finish"], arch["bead"]["finish"]], point["bow"])
				self.assertNotIn(1.66, near, point["bow"])                      # the face 1.63 in deep, the bow leaning at its crown
		self.assertTrue(legs >= 6 and crown == 1, (legs, crown))

	def test_the_canopys_actuator_stays_in_the_canopys_lugs_all_the_way_up(self):
		# its eye rides the canopy's lugs from shut to open while its foot's pin stays in the bracket, the tube sliding out
		for step in self.out["actuator"]:
			self.assertLess(step["off"], 0.12, step["drive"])
			self.assertLess(step["foot"], 1e-3, step["drive"])
		first, last = self.out["actuator"][0], self.out["actuator"][-1]
		self.assertAlmostEqual(first["slide"], 0, 3)
		self.assertGreater(last["eye"][1] - first["eye"][1], 8.0)   # up with the canopy's aft end (dvids7418477, dvids8678629)
		self.assertGreater(last["slide"], 3.0)
		rod, tube = self.out["ends"]
		self.assertLess(rod, tube - 0.5, "the rod ends inside the tube, not in one plane with its end")
		for bone in ("canopy_gone", "actuator_slide", "actuator_swing"):
			self.assertGreater(self.out["bones"][bone], 0, bone)

	def test_the_canopy_switchs_boxs_top_is_hidden_behind_the_sills_lip_from_the_seat(self):
		# from the design eye the rail's lip lies on every sight line to the box's top, so its face runs up behind the lip
		# with no ledge showing under it, while its face shows
		for hit in self.out["box"]["top"]:
			self.assertTrue(hit and hit[0] > 0.02, hit)
		for hit in self.out["box"]["face"]:
			self.assertLess(abs(hit[0]), 0.35, hit)

	def test_the_left_wall_leans_out_over_the_consoles_edge_inside_the_lining(self):
		# the wall's foot, from the console's edge out to WL 130, carries the plates outboard of the comm panel: inside the
		# lining at WL 130 by 0.05 in or more all along, and turned up toward the eye
		surfaces = self.facts["panel"]["surfaces"]
		def along(row, station, k):
			for p, q in zip(row, row[1:]):
				if p[0] <= station <= q[0]:
					return p[k] + (q[k] - p[k]) * (station - p[0]) / (q[0] - p[0])
		_, _, facet, foot = surfaces["wall_left"]["rows"]
		(lining,) = [row for row in surfaces["lining_left"]["rows"] if row[0][1] == 130]
		for station in range(248, 278, 2):
			out, low = along(facet, station, 2), along(foot, station, 2)
			self.assertGreater(out - along(lining, station, 2), 0.05, station)
			self.assertGreater(low - out, 0.6, station)

	def test_the_comm_panels_channel_numbers_stand_at_their_detents_with_its_legends_and_rules(self):
		# 20 ticks round the ILS CHANNEL knob, 15 deg a channel, each printed number at its own channel's tick; COLD MIC
		# behind VOX and HOT MIC ahead of it; and the painted lines, MC's from HYD's among them
		comm = self.out["comm"]
		u0, v0, _ = comm["joints"]["landing_channel"]
		(ticks,) = [lines for at, lines in comm["strokes"] if len(lines) == 20]
		detents = next(p["detents"] for p in self.facts["panel"]["modules"]["console_left_aft"]["parts"] if p.get("name") == "landing_channel")
		self.assertEqual([b - a for a, b in zip(detents, detents[1:])], [15] * 19)
		bearing = lambda u, v: math.degrees(math.atan2(u - u0, -(v - v0))) % 360
		apart = lambda a, b: abs((a - b + 180) % 360 - 180)
		numbers = {text: at for text, at in comm["legends"] if text.isdigit() and 0.6 < math.dist(at[:2], (u0, v0)) < 0.9}
		self.assertEqual(sorted(map(int, numbers)), [1, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20])
		for text, at in numbers.items():
			self.assertLess(apart(bearing(*at[:2]), detents[int(text) - 1]), 2.0, text)
		for tick, detent in zip(ticks, detents):
			self.assertLess(apart(bearing(*tick[0][:2]), detent), 2.0, detent)
		volume = comm["joints"]["volume_voice"]
		near = lambda word: [at for text, at in comm["legends"] if text == word and math.dist(at[:2], volume[:2]) < 1.0]
		self.assertEqual([len(near(word)) for word in ("HOT", "COLD", "MIC")], [1, 1, 2])
		self.assertLess(near("HOT")[0][1], volume[1])
		self.assertGreater(near("COLD")[0][1], volume[1])

	def test_the_straps_anchor_stands_between_the_plates_outboard_of_the_comm_panel(self):
		modules = self.facts["panel"]["modules"]
		span = lambda name: (min(p[0] for p in modules[name]["corners"]), max(p[0] for p in modules[name]["corners"]))
		self.assertLess(span("anchor")[1], span("computer")[0] + 0.01)
		self.assertLess(max(span("antenna")[1], span("anchor")[0]), span("anchor")[1])
		self.assertLess(span("antenna")[1], span("anchor")[0] + 0.3)
		line = [lines for at, lines in self.out["comm"]["strokes"] if len(lines) == 1 and len(lines[0]) == 2]
		mission, isolate = (self.out["comm"]["stations"][n][0] for n in ("computer_power", "hydraulic_isolate"))
		self.assertTrue(isolate < mission)
		rules = [l for l in modules["computer"]["rules"]]
		self.assertEqual(len(rules), 1)
		((a, b),), _ = rules[0]
		self.assertGreater(b[0] - a[0], 1.2)   # MC's painted line across the plate from HYD ISOL's
		self.assertTrue(line)


class AtlasTest(unittest.TestCase):
	# The shipped cockpit's atlases (cockpit.py paint(), encoded by
	# texswap.py): the panels' own and each region's material, and no other
	# (no pilot sits in the seat), wearing its colour, normal map and surface
	# map (also its occlusion), each KTX2 by KHR_texture_basisu, UASTC (no
	# ETC1S blocks on the grain, the bevels or the occlusion), with its mip
	# levels and the transfer function its slot takes, the colour and normal
	# map `atlas` a side (what no region takes `rest`) and the surface map
	# `surface atlas` (no larger than its own)
	glb = HERE.parent.parent / "web/src/assets/fa18c-cockpit.glb"

	@classmethod
	def setUpClass(cls):
		data = cls.glb.read_bytes()
		size = struct.unpack_from("<I", data, 12)[0]
		cls.document = json.loads(data[20:20 + size])
		start = 20 + size
		cls.binary = data[start + 8:start + 8 + struct.unpack_from("<I", data, start)[0]]
		cls.spec = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]["paint"]

	def image(self, slot):
		texture = self.document["textures"][slot["index"]]
		self.assertNotIn("source", texture)
		image = self.document["images"][texture["extensions"]["KHR_texture_basisu"]["source"]]
		self.assertEqual(image["mimeType"], "image/ktx2")
		view = self.document["bufferViews"][image["bufferView"]]
		ktx = self.binary[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]
		width, height, _, _, _, levels, _ = struct.unpack_from("<7I", ktx, 20)
		(dfd,) = struct.unpack_from("<I", ktx, 48)
		return {"size": [width, height], "levels": levels, "transfer": {1: "linear", 2: "srgb"}[ktx[dfd + 14]], "model": ktx[dfd + 12]}

	def test_each_region_wears_its_maps(self):
		materials = {m["name"]: m for m in self.document["materials"]}
		surfaces = {"cockpit": self.spec["surface"]["atlas"]} | {f"cockpit_{r['name']}": r["surface"] for r in self.spec["regions"]}
		atlas = {"cockpit": self.spec["rest"]} | {f"cockpit_{r['name']}": r["atlas"] for r in self.spec["regions"]}
		self.assertEqual(sorted(m for m in materials if m.startswith("cockpit")), sorted(atlas))
		for name, side in atlas.items():
			full, surface = [side] * 2, [min(side, surfaces[name])] * 2
			m = materials[name]
			pbr = m["pbrMetallicRoughness"]
			self.assertEqual(pbr["metallicRoughnessTexture"]["index"], m["occlusionTexture"]["index"], name)
			for slot, size, transfer in ((pbr["baseColorTexture"], full, "srgb"), (m["normalTexture"], full, "linear"), (pbr["metallicRoughnessTexture"], surface, "linear")):
				got = self.image(slot)
				self.assertEqual(got["size"], size, name)
				self.assertEqual(got["transfer"], transfer, name)
				self.assertEqual(got["levels"], 1 + int(math.log2(size[0])), name)   # every mip level down to one texel
				self.assertEqual(got["model"], 166, name)   # KHR_DF_MODEL_UASTC (ETC1S is 163)

	def test_each_panels_atlas_is_packed_full(self):
		# The panels' atlases (what no region takes, and each region's) are
		# packed by their islands' outlines (cockpit.py unwrapped()): the small
		# islands nest inside the canopy bow's arcs, and at least 40% of each
		# square carries faces. Packed by the islands' boxes, the panel's
		# filled 33%
		import numpy
		names = ["cockpit"] + [f"cockpit_{r['name']}" for r in self.spec["regions"]]
		fills = {}
		for mesh in self.document["meshes"]:
			for primitive in mesh["primitives"]:
				name = self.document["materials"][primitive["material"]]["name"]
				if name not in names:
					continue
				uv = self.accessor(primitive["attributes"]["TEXCOORD_0"]).astype(float)
				corners = uv[self.accessor(primitive["indices"]).reshape(-1, 3)]
				one, two = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
				fills[name] = fills.get(name, 0.0) + float(numpy.abs(one[:, 0] * two[:, 1] - one[:, 1] * two[:, 0]).sum() / 2)
		self.assertEqual(sorted(fills), sorted(names))
		for name, fill in fills.items():
			self.assertGreater(fill, 0.4, name)

	def test_the_eye_meets_no_face_left_without_paint(self):
		# A face kept for its shade alone takes one point of the atlas
		# (cockpit.py bakes()): of lines cast all round from the design eye,
		# none may meet one first, by the file's own triangles
		import numpy
		places, corners = [], []
		for mesh in self.document["meshes"]:
			for primitive in mesh["primitives"]:
				if self.document["materials"][primitive["material"]]["name"].startswith("cockpit"):
					of = self.accessor(primitive["indices"]).reshape(-1, 3)
					places.append(self.accessor(primitive["attributes"]["POSITION"])[of])
					corners.append(self.accessor(primitive["attributes"]["TEXCOORD_0"])[of])
		places, corners = numpy.concatenate(places), numpy.concatenate(corners)
		bare = numpy.ptp(corners, 1).max(1) == 0
		self.assertGreater(bare.sum(), 1000)
		eye = json.loads((HERE / "facts.json").read_text())["layout"]["eye"]
		eye = numpy.array([(456 - eye["station"]) * 0.0254, (eye["waterline"] - 105) * 0.0254, 0], numpy.float32)
		ways = numpy.random.default_rng(3).normal(size=(12000, 3)).astype(numpy.float32)
		one, two, start = places[:, 1] - places[:, 0], places[:, 2] - places[:, 0], eye - places[:, 0]
		across = numpy.cross(start, one)
		reach, right, facing = (two * across).sum(1), numpy.cross(two, start), numpy.cross(one, two)
		met, showing = 0, set()
		for k in range(0, len(ways), 64):
			lines = ways[k:k + 64]
			with numpy.errstate(all="ignore"):
				size = -(lines @ facing.T)
				u, v, far = (lines @ right.T) / size, (lines @ across.T) / size, reach / size
				far = numpy.where((u >= 0) & (v >= 0) & (u + v <= 1) & (far > 0), far, numpy.inf)
			first = far.argmin(1)
			first = first[numpy.isfinite(far[numpy.arange(len(lines)), first])]
			met += len(first)
			showing |= {tuple(numpy.round(places[f].mean(0), 2).tolist()) for f in first if bare[f]}
		self.assertGreater(met, 3000)   # a quarter of the lines: enough of them met the cockpit to judge by
		self.assertEqual(showing, set())

	def accessor(self, index):
		# an accessor's values (numpy), its view packed or strided
		import numpy
		a = self.document["accessors"][index]
		view = self.document["bufferViews"][a["bufferView"]]
		width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
		kind = numpy.dtype({5126: numpy.float32, 5125: numpy.uint32, 5123: numpy.uint16, 5121: numpy.uint8}[a["componentType"]])
		start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
		stride = view.get("byteStride", width * kind.itemsize)
		rows = numpy.frombuffer(self.binary, numpy.uint8, (a["count"] - 1) * stride + width * kind.itemsize, start)
		return numpy.lib.stride_tricks.as_strided(rows, (a["count"], width * kind.itemsize), (stride, 1)).copy().view(kind).reshape(a["count"], width)


class LayeredTest(unittest.TestCase):
	# The shipped cockpit's parts (left as the game first draws them): none has faces lying on others of it facing the
	# same way, which shade each other black in the bake and fight for the picture where their finishes differ
	ASSETS = HERE.parent.parent / "web/src/assets"

	def test_no_part_has_faces_lying_on_its_others(self):
		import check
		doubled = {name: check.layered(check.FRAME.source(tris)) for name, tris in check.verify.Model(self.ASSETS / "fa18c-cockpit.glb").parts().items() if len(tris)}
		self.assertLessEqual({"panels", "panels_panel", "panels_left", "panels_right"}, set(doubled))
		self.assertLess(max(doubled.values()), 1.0, sorted(((round(v, 2), k) for k, v in doubled.items()), reverse=True)[:6])   # sq in


class IndexerTest(unittest.TestCase):
	# The shipped cockpit seen from the seat (#336): the AOA indexer, the pilot's approach cue, stands beside the
	# HUD's left post above the video box, so the eye sees all three lamps from the design eye and wherever the
	# seat's bucket (the engine's seat_move) takes it
	ASSETS = HERE.parent.parent / "web/src/assets"

	@classmethod
	def setUpClass(cls):
		import sys
		import numpy
		sys.path.insert(0, str(HERE.parent / "verify"))
		import model as mod
		cls.np = numpy
		assets = cls.ASSETS
		cls.points = json.loads((assets / "fa18c-cockpit.json").read_text())
		tris = mod.Model(assets / "fa18c-cockpit.glb").parts()
		cls.solid = numpy.concatenate([t for name, t in tris.items() if not name.startswith(("lamp_", "lit_", "legends", "screen_", "window_", "dial_", "mirror_", "combiner"))])

	def blocked(self, eye, at):
		# whether a solid face stands between eye and at (Moller-Trumbore over every triangle)
		np = self.np
		d = at - eye
		length = np.linalg.norm(d)
		d = d / length
		a, b, c = self.solid[:, 0], self.solid[:, 1], self.solid[:, 2]
		e1, e2 = b - a, c - a
		h = np.cross(d, e2)
		det = (e1 * h).sum(1)
		ok = np.abs(det) > 1e-12
		f = np.where(ok, 1 / np.where(ok, det, 1), 0)
		s = eye - a
		u = f * (s * h).sum(1)
		q = np.cross(s, e1)
		v = f * (q * d).sum(1)
		t = f * (e2 * q).sum(1)
		return bool((ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4) & (t < length - 0.003)).any())

	def lamps(self):
		return {name: self.np.array(self.points["cockpit"]["lamps"][name]["at"], float) for name in ("indexer_slow", "indexer_centre", "indexer_fast")}

	def test_the_design_eye_sees_every_lamp(self):
		np = self.np
		eye = np.array(self.points["cockpit"]["eye"], float)
		for name, at in self.lamps().items():
			self.assertFalse(self.blocked(eye, at), f"{name} from the design eye")

	def test_the_eye_sees_every_lamp_from_the_design_eye_up_through_the_seats_travel(self):
		# the approach is flown with the eye at the design eye or the seat raised; at the bottom of its travel the
		# eye stands 3 in under the video box's top line, as a pilot sunk in the seat sees little over the nose
		np = self.np
		eye = np.array(self.points["cockpit"]["eye"], float)
		rise = self.points["joints"]["seat_bucket"]["keys"][-1][1]
		self.assertGreater(rise, 0.07)   # the bucket's half travel, 6.1 in in all
		for lift in np.linspace(0, rise, 5):
			for name, at in self.lamps().items():
				self.assertFalse(self.blocked(eye + [0, lift, 0], at), f"{name} with the eye {lift / 0.0254:+.2f} in")


class SightTest(unittest.TestCase):
	# The shipped cockpit from the seat (#337): from somewhere in the seat's travel the eye sees every control's grip,
	# wherever the control may be left standing, its sight line meeting nothing but the control's own parts, those of
	# the joints sharing its grip, and the parts a hand reaches round (the stick, the throttles, the seat:
	# cockpit.around), as the engine's pointer finds it. Each control it cannot see is named here with why; a newly
	# hidden control, or one this names that is seen, fails
	KNOWN = {
		"canopy_crank": "turned by its handle's ring: the handle has no wire, so the engine makes them one family",
		"chart_light_pan": "swung by its head's ring (chart_light_tilt): neither has a wire, one family",
		"spin_recovery": "its guard rests closed over it; a click there lifts the guard",
		"flight_gain": "its guard rests closed over it; a click there lifts the guard",
		"generator_tie": "its guard rests closed over it; a click there lifts the guard",
		"wing_fold_pull": "the handle's turn (wing_fold, which steps it) works the pull with the rest of the handle",
		"throttle_lights": "a HOTAS switch on the left throttle's outboard face, behind the wall's bend there, worked by its key",
		"breaker_flight_3": "under the armpit video camera, both where f5540697267 and c1715390 cast them: the camera's body, NATOPS's 1.19 in at its thinnest and standing out of the wall over the breaker, hides it from anywhere above",
		"indicator_mode": "the IFEI's top key, under the left DDI's lower edge, which stands 4.7 in aft of and 3 in above the IFEI's top where the photos' solve puts both: from the design eye the DDI hides the IFEI's top 40% (seen 4 in lower; f55289467443, from 3.8 in aft of the eye and 2.7 in lower, sees the IFEI whole, as the build does from its camera)",
	}

	ASSETS = HERE.parent.parent / "web/src/assets"

	@classmethod
	def setUpClass(cls):
		import numpy
		cls.np = np = numpy
		assets = cls.ASSETS
		data = (assets / "fa18c-cockpit.glb").read_bytes()
		cls.points = json.loads((assets / "fa18c-cockpit.json").read_text())
		size = struct.unpack_from("<I", data, 12)[0]
		document = json.loads(data[20:20 + size])
		start = 20 + size
		binary = data[start + 8:start + 8 + struct.unpack_from("<I", data, start)[0]]
		kinds, widths = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}, {"SCALAR": 1, "VEC3": 3, "VEC4": 4}

		def read(index):
			a = document["accessors"][index]
			view = document["bufferViews"][a["bufferView"]]
			kind, width = kinds[a["componentType"]], widths[a["type"]]
			offset, stride, item = view.get("byteOffset", 0) + a.get("byteOffset", 0), view.get("byteStride", 0), np.dtype(kind).itemsize * widths[a["type"]]
			if stride and stride != item:
				raw = np.frombuffer(binary, np.uint8, stride * (a["count"] - 1) + item, offset)
				return np.frombuffer(np.lib.stride_tricks.as_strided(raw, (a["count"], item), (stride, 1)).copy().tobytes(), kind).reshape(a["count"], width)
			return np.frombuffer(binary, kind, a["count"] * width, offset).reshape(a["count"], width)

		nodes = document["nodes"]
		cls.names = names = [n.get("name", "") for n in nodes]
		parents = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}

		def place(i):
			# a node's rest position: every rest is a translation alone (the rig contract)
			at = np.zeros(3)
			while i is not None:
				at += nodes[i].get("translation", [0, 0, 0])
				i = parents.get(i)
			return at
		cls.place = staticmethod(place)
		skip = ("lamp_", "lit_", "legends", "screen_", "window_", "dial_", "mirror_", "combiner")
		triangles, bones, materials = [], [], []
		for i, node in enumerate(nodes):
			if "mesh" not in node or "skin" not in node:
				continue
			joints = document["skins"][node["skin"]]["joints"]
			for primitive in document["meshes"][node["mesh"]]["primitives"]:
				material = document["materials"][primitive["material"]]["name"]
				if material.startswith(skip):
					continue
				corners = read(primitive["indices"]).reshape(-1).astype(np.int64).reshape(-1, 3)
				triangles.append(read(primitive["attributes"]["POSITION"]).astype(float)[corners])
				bones.append(np.array([names[joints[j]] for j in read(primitive["attributes"]["JOINTS_0"])[:, 0][corners[:, 0]]]))
				materials.append(np.full(len(corners), material))
		cls.triangles, cls.bones, cls.materials = np.concatenate(triangles), np.concatenate(bones), np.concatenate(materials)
		cls.eyes = {}   # clear's products, by eye
		cls.joints, cls.riders = np.unique(cls.bones, return_inverse=True)   # each triangle's joint by number, for rides

	def rides(self, joints):
		# which triangles ride one of joints
		return self.np.isin(self.joints, list(joints))[self.riders]

	def grip(self, name):
		grip = self.points["cockpit"]["grips"][name]
		on = grip.get("on", name)
		return self.np.array(grip["centre"]) + (self.place(self.names.index(on)) if on != "fixed" else 0)

	def stands(self, name):
		# where a control's grip may be left standing, its own joint alone moved: at each of its detents, at both ends of a
		# travel without them, and at its rest where it springs back
		np = self.np
		joint, point = self.points["joints"][name], self.grip(name)
		keys = joint["keys"]
		if "on" in self.points["cockpit"]["grips"][name]:   # a grip on another joint stays as this one turns
			return [point]
		if joint.get("momentary"):
			drives = [joint.get("rest", 0)]
		else:
			drives = range(joint["positions"]) if joint.get("positions") else [keys[0][0], keys[-1][0]]
		out = []
		for drive in drives:
			at = point
			if joint["motion"] in ("rotate", "slide"):
				value = np.interp(drive, [k[0] for k in keys], [k[1] for k in keys])
				pivot, axis = self.place(self.names.index(name)), np.array(joint["axis"], float)
				at = point + axis * value if joint["motion"] == "slide" else pivot + turned(point - pivot, axis, value)
			if not any(np.linalg.norm(at - q) < 1e-4 for q in out):
				out.append(np.asarray(at, float))
		return out

	def clear(self, start, point, passes, slack):
		# nothing but the parts passed over lies on the sight line from start to point, short of it by slack: crossed,
		# its products that hold for every line from one eye worked out once an eye
		np = self.np
		eye = tuple(start)
		if eye not in self.eyes:
			a = self.triangles[:, 0]
			e1, e2, s = self.triangles[:, 1] - a, self.triangles[:, 2] - a, np.asarray(start, float) - a
			q = np.cross(s, e1)
			self.eyes[eye] = np.cross(e2, e1), np.cross(e2, s), q, (e2 * q).sum(1)
		area, across, up, depth = self.eyes[eye]
		d = np.asarray(point, float) - start
		length = np.linalg.norm(d)
		d = d / length
		det = area @ d
		ok = np.abs(det) > 1e-12
		f = np.where(ok, 1 / np.where(ok, det, 1), 0)
		u, v, t = f * (across @ d), f * (up @ d), f * depth
		return not (ok & ~passes & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < length - slack)).any()

	def start(self):
		# the seat's rise where a flight starts it (engine.ts SEAT_START), metres above the design eye
		start = re.search(r"\bSEAT_START=(-?[\d.]+)(?:/(\d+))?;", (HERE.parent.parent / "web/src/game/engine.ts").read_text())
		return float(start[1]) / float(start[2] or 1) * self.points["joints"]["seat_bucket"]["keys"][-1][1]

	def hidden(self, lifts=None):
		# the controls the eye does not see, somewhere they may be left standing, from any of the seat's rises given:
		# its travel's bottom, middle and top without them
		np = self.np
		joints, grips = self.points["joints"], self.points["cockpit"]["grips"]
		eye = np.array(self.points["cockpit"]["eye"], float)
		rise = joints["seat_bucket"]["keys"][-1][1]
		lifts = (-rise, 0.0, rise) if lifts is None else lifts
		around = set(self.points["cockpit"]["around"])
		at = {n: self.grip(n) for n in grips}
		out = set()
		for name, point in at.items():
			own = {name} | {m for m in at if np.linalg.norm(at[m] - point) < 1e-3} | around
			parent = joints[name].get("parent")
			if parent in at and np.linalg.norm(at[parent] - point) < 1e-3:
				own.add(parent)
			passes = self.rides(own)
			for stand in self.stands(name):
				if not any(self.clear(eye + [0, lift, 0], stand, passes, 0.003) for lift in lifts):   # the engine's sight slack, 3 mm
					out.add(name)
		return out

	def lights(self):
		# every light the game can light, by name: the lamps, and the words lit in a button's face, each as a lamp its
		# letters' size
		np, cockpit = self.np, self.points["cockpit"]
		face = json.loads((self.ASSETS / "ms33558.json").read_text())["glyphs"]
		words = {}
		for word in cockpit["legends"]:
			if word.get("lamp"):
				wide = sum(face[c]["advance"] for c in word["text"]) - face[word["text"][-1]]["advance"] + face[word["text"][-1]]["width"]
				words[word["lamp"]] = dict(word, normal=np.cross(word["right"], word["up"]), size=[wide * word["height"], word["height"]])
		return {**words, **cockpit["lamps"]}

	def shown(self, around=()):
		# each light's share the eye sees where a flight starts it (engine.ts SEAT_START): of 25 points over the light,
		# 1 mm out from it, those no face stands before, the light where its part rests, past the faces of the parts
		# named in around
		np, past = self.np, self.rides(around)
		joints, cockpit = self.points["joints"], self.points["cockpit"]
		eye = np.array(cockpit["eye"], float) + [0, self.start(), 0]
		out = {}
		for name, lamp in self.lights().items():
			centre, normal, right, up = (np.array(lamp[k], float) for k in ("at", "normal", "right", "up"))
			bone, passes = lamp["joint"], past
			if bone != "fixed":
				joint, passes = joints[bone], past | self.rides({bone})
				value = np.interp(joint.get("rest", 0), [k[0] for k in joint["keys"]], [k[1] for k in joint["keys"]])
				if joint["motion"] == "rotate":
					centre, normal, right, up = (np.array(turned(v, joint["axis"], value)) for v in (centre, normal, right, up))
				centre = centre + self.place(self.names.index(bone))
			points = [centre + normal * 0.001 + right * (lamp["size"][0] * x) + up * (lamp["size"][1] * y) for x in (-0.4, -0.2, 0, 0.2, 0.4) for y in (-0.4, -0.2, 0, 0.2, 0.4)]
			out[name] = sum(self.clear(eye, p, passes, 0.0005) for p in points) / 25
		return out

	def camera(self):
		# which triangles are the HUD video camera's: those inside the box round the points file's camera, 0.5 mm out
		np = self.np
		points = np.array(self.points["cockpit"]["camera"], float)
		low, high = points.min(0) - 0.0005, points.max(0) + 0.0005
		return ((self.triangles >= low) & (self.triangles <= high)).all(axis=(1, 2))

	def blocked(self, start, point, slack=0.002, past=True):
		# a face of the cockpit but the combiner's lies on the sight line from start to point, short of it by slack (the
		# engine's HUD rule); but the camera's, past which the window looks (cockpit.py window), unless past is False
		np = self.np
		solid = (self.materials != "glass") & ~self.camera() if past else self.materials != "glass"
		a, b, c = self.triangles[solid, 0], self.triangles[solid, 1], self.triangles[solid, 2]
		e1, e2 = b - a, c - a
		d = np.asarray(point, float) - start
		length = np.linalg.norm(d)
		d = d / length
		h = np.cross(d, e2)
		det = (e1 * h).sum(1)
		ok = np.abs(det) > 1e-12
		f = np.where(ok, 1 / np.where(ok, det, 1), 0)
		s = start - a
		u = f * (s * h).sum(1)
		q = np.cross(s, e1)
		v = f * (q * d).sum(1)
		t = f * (e2 * q).sum(1)
		return bool((ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < length - slack)).any())

	def test_the_huds_window_is_where_the_sight_lines_clear_the_housing_and_the_frame(self):
		# cockpit.window (cockpit.py window), which the engine's pit_hud reads in place of casting sight lines: at each eye
		# up the seat's travel, the glass seen clear down its middle to the floor, and across it from there to the side
		# both ways, the housing below the floor and the frame past the side; the rows running from the bottom of the
		# travel to its top
		np = self.np
		cockpit = self.points["cockpit"]
		rows, design = cockpit["window"], np.array(cockpit["eye"], float)
		travel = self.points["joints"]["seat_bucket"]["keys"][-1][1]
		self.assertEqual(len(rows), 9)
		self.assertAlmostEqual(rows[0]["rise"], -travel, 4)
		self.assertAlmostEqual(rows[-1]["rise"], travel, 4)
		self.assertEqual([r["rise"] for r in rows], sorted(r["rise"] for r in rows))
		corners = np.array([p for plate in cockpit["combiner"] for p in plate], float)
		lo, hi = corners.min(0), corners.max(0)
		x, middle, half = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (hi[2] - lo[2]) / 2
		near = 0.0005
		for row in rows:
			eye = design + [0, row["rise"], 0]
			floor, side = row["floor"], row["side"]
			for y in np.linspace(floor + near, middle, 6):
				self.assertFalse(self.blocked(eye, [x, y, 0]), (row, "down the middle", y))
			if floor > lo[1] + near:
				self.assertTrue(self.blocked(eye, [x, floor - near, 0]), (row, "below the floor"))
			height = min(max(eye[1], floor), hi[1])   # held to the glass: from the top of the travel a line at the eye's height meets the canopy's bow
			self.assertGreater(side, 0.03, row)   # every eye sees the HUD's glass across
			for z in np.linspace(0, side - near, 6):
				self.assertFalse(self.blocked(eye, [x, height, z]) or self.blocked(eye, [x, height, -z]), (row, "across", z))
			if side < half - near:
				self.assertTrue(self.blocked(eye, [x, height, side + near]) or self.blocked(eye, [x, height, -side - near]), (row, "past the side"))

	def test_the_huds_camera_rests_on_the_box_above_the_ufc_and_hides_the_glasss_lower_middle(self):
		# under the camera's middle, the barrel's underside within 0.1 in of the box's top and the clamp's foot on it
		# or in it; and from the seat's lowest the camera alone hides the glass's middle just above the window's floor,
		# which the engine's clip cuts out of the glass (cockpit.camera)
		np = self.np
		cockpit = self.points["cockpit"]
		points = np.array(cockpit["camera"], float)
		mine = self.camera()
		self.assertGreater(mine.sum(), 0)
		middle = (points.min(0) + points.max(0)) / 2
		solid = (self.materials != "glass") & ~mine
		a, b, c = self.triangles[solid, 0], self.triangles[solid, 1], self.triangles[solid, 2]
		down = np.array([0, -1.0, 0])
		e1, e2 = b - a, c - a
		h = np.cross(down, e2)
		det = (e1 * h).sum(1)
		ok = np.abs(det) > 1e-12
		f = np.where(ok, 1 / np.where(ok, det, 1), 0)
		s = middle - a
		u = f * (s * h).sum(1)
		q = np.cross(s, e1)
		v = f * (q * down).sum(1)
		t = f * (e2 * q).sum(1)
		hits = t[ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)]
		self.assertTrue(len(hits), "the box under the camera")
		panel = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]
		spec = panel["hud"]["camera"]
		axis, box = (solved(spec["barrel"][0], panel["registration"])[1] - 105) * INCH, middle[1] - hits.min()   # the barrel's axis in the solve, registered
		self.assertLess(abs(axis - box - spec["radius"] * INCH), 0.1 * INCH, "the barrel's underside within 0.1 in of the box's top")
		self.assertLess(points[:, 1].min(), box + 1e-4, "the clamp's foot on the box or in it")
		corners = np.array([p for plate in cockpit["combiner"] for p in plate], float)
		x = (corners[:, 0].min() + corners[:, 0].max()) / 2
		# from the seat's lowest (the window's first row): from the design eye, the cockpit registered to the jet
		# (2026-12-19), the sight line over the camera's top meets the glass 0.33 in over its floor
		low = cockpit["window"][0]
		eye = np.array(cockpit["eye"], float) + [0, low["rise"], 0]
		self.assertLess(low["rise"], 0)
		self.assertTrue(self.blocked(eye, [x, low["floor"] + 0.002, 0], past=False), "the camera hides the glass's middle over the floor")
		self.assertFalse(self.blocked(eye, [x, low["floor"] + 0.002, 0]), "and nothing else does")

	def compass(self):
		# the standby compass's window (facts layout.panel compass) in the engine's frame: its centre and four
		# points 0.6 of the way to its rim, each 0.02 in out in front of its face, and the centre in inches; the facts
		# give it in the cockpit photos' solve, carried into the jet's stations by the registration
		np = self.np
		panel = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]
		spec, registration = panel["compass"], panel["registration"]
		turn, tilt = math.radians(spec["turn"]), math.radians(spec["tilt"])
		inboard = -1 if spec["window"][2] > 0 else 1
		centre = np.array(solved(spec["window"], registration), float)
		normal = np.array(solved([math.cos(turn) * math.cos(tilt), math.sin(tilt), inboard * math.sin(turn) * math.cos(tilt)], registration, True))   # FS, WL, BL: aft, up and inboard
		across = np.cross([0, 1, 0], normal)
		across /= np.linalg.norm(across)
		along = np.cross(normal, across)
		reach = 0.6 * spec["opening"]
		points = [centre + normal * 0.02 + a * across * reach + b * along * reach for a, b in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))]
		frame = lambda p: np.array([(456 - p[0]) * 0.0254, (p[1] - 105) * 0.0254, p[2] * 0.0254])
		return [frame(p) for p in points], centre

	def canopy(self):
		# which triangles ride the canopy: every bone whose joints chain up to canopy_slide
		joints = self.points["joints"]
		def rides(name):
			while name in joints:
				if name == "canopy_slide":
					return True
				name = joints[name].get("parent")
			return False
		return self.np.array([rides(b) for b in self.bones])

	def test_the_eye_sees_the_standby_compass_across_its_window_from_the_design_eye_up_through_the_seats_travel(self):
		# a pilot reads the compass in a glance from the seat, so with the canopy shut nothing stands between the eye and
		# its window: not the canopy's bow frame, nor the right side mirror on its leg beside it
		np = self.np
		eye = np.array(self.points["cockpit"]["eye"], float)
		rise = self.points["joints"]["seat_bucket"]["keys"][-1][1]
		points, _ = self.compass()
		for lift in np.linspace(0, rise, 3):
			for k, point in enumerate(points):
				self.assertFalse(self.blocked(eye + [0, lift, 0], point), f"the compass's window, point {k}, with the eye {lift / 0.0254:+.2f} in")

	def test_each_hand_holds_bosses_run_forward_into_the_bow_frames_wall(self):
		# each lug stands off the frame on a boss: a look forward from the lug, close by the boss on every side of it, meets
		# the frame's wall no further on than the boss reaches
		np = self.np
		holds = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]["canopy"]["handholds"]
		tris = self.triangles[self.canopy()]
		a, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
		frame = lambda p: np.array([(456 - p[0]) * 0.0254, (p[1] - 105) * 0.0254, p[2] * 0.0254])
		reach = (holds["boss"]["length"] - 0.01) * 0.0254
		for side in (1, -1):
			first, second = (frame([s, w, side * b]) for s, w, b in holds["lugs"])
			along = (second - first) / np.linalg.norm(second - first)
			ahead = np.array([holds["out"][0], -holds["out"][1], -side * holds["out"][2]])
			ahead -= along * ahead.dot(along)
			ahead /= np.linalg.norm(ahead)
			across = np.cross(ahead, along)
			for name, lug in (("upper", first), ("lower", second)):
				for way in (along, -along, across, -across):
					start = lug + (way * (holds["boss"]["radius"] + 0.02) + ahead * (holds["lug"]["thickness"] + 0.01)) * 0.0254
					h = np.cross(ahead, e2)
					det = (e1 * h).sum(1)
					ok = np.abs(det) > 1e-12
					f = np.where(ok, 1 / np.where(ok, det, 1), 0)
					s = start - a
					u = f * (s * h).sum(1)
					q = np.cross(s, e1)
					v = f * (q * ahead).sum(1)
					t = f * (e2 * q).sum(1)
					hits = t[ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)]
					self.assertTrue(len(hits) and hits.min() < reach, f"the {'left' if side > 0 else 'right'} hand-hold's {name} boss: the wall {hits.min() / 0.0254 if len(hits) else math.inf:.2f} in on, its reach {reach / 0.0254:.2f}")

	def test_each_hand_holds_grip_stands_as_far_behind_the_bow_frame_as_the_photo_from_the_side_shows(self):
		# dvids8813925, the canopy shut, level from the left: at the middle of the grip its aft side is 52 px behind the
		# frame's aft edge at 54.2 px/in, 0.96 in, read to about 0.15 in
		np = self.np
		canopy = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]["canopy"]
		edge = np.array(canopy["frame"]["edge"], float)
		edge = edge[: len(edge) // 2 + 1]   # the left half, up to the crown
		points = self.triangles[self.canopy()].reshape(-1, 3)
		at = np.stack([456 - points[:, 0] / 0.0254, points[:, 1] / 0.0254 + 105, points[:, 2] / 0.0254], 1)
		for side in (1, -1):
			lugs = np.array(canopy["handholds"]["lugs"], float)
			level = lugs[:, 1].mean()
			reach = np.abs(lugs[:, 2] * side).min() - 0.5, np.abs(lugs[:, 2]).max() + 0.5
			near = (np.abs(at[:, 1] - level) < 1.5) & (np.sign(at[:, 2]) == -side) & (np.abs(at[:, 2]) > reach[0]) & (np.abs(at[:, 2]) < reach[1]) & (at[:, 0] < 246)
			behind = (at[near, 0] - np.interp(at[near, 1], edge[:, 1], edge[:, 0])).max()
			self.assertAlmostEqual(behind, 0.96, delta=0.2, msg=f"the {'left' if side > 0 else 'right'} hand-hold's grip behind the frame's aft edge, in")

	def legend(self, text, near):
		# the points file's legend reading text nearest the point near (the engine's frame)
		np = self.np
		found = [l for l in self.points["cockpit"]["legends"] if l["text"] == text]
		return min(found, key=lambda l: np.linalg.norm(np.array(l["at"]) - near))

	def test_from_the_design_eye_the_hdg_and_crs_switches_and_their_legends_show_under_the_hud_control_panel(self):
		# the HUD control panel's lower edge stands above the AMPCD's top edge (c30798309, c11609676), so from the
		# design eye, before any seat travel, nothing but each switch's own bat lies on the sight line to its grip, and
		# nothing on those to its legend's middle and the middle of its legend's top
		np = self.np
		eye = np.array(self.points["cockpit"]["eye"], float)
		a, b, c = self.triangles[:, 0], self.triangles[:, 1], self.triangles[:, 2]
		e1, e2 = b - a, c - a
		for name, text in (("heading_set", "HDG"), ("course_set", "CRS")):
			point = self.grip(name)
			d = point - eye
			length = np.linalg.norm(d)
			d = d / length
			h = np.cross(d, e2)
			det = (e1 * h).sum(1)
			ok = np.abs(det) > 1e-12
			f = np.where(ok, 1 / np.where(ok, det, 1), 0)
			s = eye - a
			u = f * (s * h).sum(1)
			q = np.cross(s, e1)
			v = f * (q * d).sum(1)
			t = f * (e2 * q).sum(1)
			hits = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < length - 0.003) & (self.bones != name)
			self.assertFalse(hits.any(), (name, sorted(set(self.bones[hits]))))
			legend = self.legend(text, point)
			self.assertLess(np.linalg.norm(np.array(legend["at"]) - point), 1.5 * 0.0254, text)   # its own switch's legend
			for k, at in enumerate((np.array(legend["at"]), np.array(legend["at"]) + np.array(legend["up"]) * legend["height"] / 2)):
				self.assertFalse(self.blocked(eye, at, past=False), (text, k))

	def test_the_ampcds_night_and_day_rocker_presses_its_ngt_end_in_at_its_first_position(self):
		# the engine reads the rocker's first position as the night range (engine.ts, display_centre_range), so that
		# position presses in the end its NGT legend marks and lifts the DAY end (f211307031: NGT at its lower end)
		np = self.np
		joint = self.points["joints"]["display_centre_range"]
		hinge = self.place(self.names.index("display_centre_range"))
		axis = np.array(joint["axis"], float)
		axis = axis / np.linalg.norm(axis)
		turn = dict(joint["keys"])[0]
		moves = {}
		for text in ("NGT", "DAY"):
			legend = self.legend(text, hinge)
			at = np.array(legend["at"], float)
			self.assertLess(np.linalg.norm(at - hinge), 1.2 * 0.0254, text)   # the rocker's own legend
			normal = np.cross(legend["right"], legend["up"])
			r = at - hinge
			turned = r * math.cos(turn) + np.cross(axis, r) * math.sin(turn) + axis * (axis @ r) * (1 - math.cos(turn))
			moves[text] = float((turned - r) @ normal)
		self.assertLess(moves["NGT"], -1e-4, moves)   # pressed in, toward the panel
		self.assertGreater(moves["DAY"], 1e-4, moves)

	def test_from_the_design_eye_the_canopy_switchs_plate_reads_open_hold_close_and_canopy_on_its_box(self):
		# the switch's plate stands on its box's face, OPEN, HOLD, CLOSE and CANOPY on it beside the switch (f5540697267,
		# c1715390), so from the design eye nothing lies on the sight line to each legend's middle or the middle of its top
		np = self.np
		eye = np.array(self.points["cockpit"]["eye"], float)
		switch = self.grip("canopy_switch")
		for text in ("OPEN", "HOLD", "CLOSE", "CANOPY"):
			legend = self.legend(text, switch)
			at = np.array(legend["at"], float)
			self.assertLess(np.linalg.norm(at - switch), 2.0 * 0.0254, text)   # the switch's own plate
			for k, point in enumerate((at, at + np.array(legend["up"]) * legend["height"] / 2)):
				self.assertFalse(self.blocked(eye, point, past=False), (text, k))

	def test_the_canopy_crank_stands_in_its_stowage_clips_place_aft_of_the_equipment_placard(self):
		# the crank's socket and its stowed handle stand where f3361896761 and f24417612740, through their registered
		# cameras, put the handle's stowage clip: under the left rail top's inner edge (WL 137.8 there), aft of the
		# equipment placard (its aft edge cast onto the wall at FS 248.12 on the photos' mean) and forward of the left
		# breakers' panel (its forward edge at FS 250.17), standing off the wall (BL -13.3 there)
		for name in ("canopy_crank", "canopy_crank_stowed"):
			x, y, z = self.grip(name)
			station, waterline, buttline = 456 - x / 0.0254, 105 + y / 0.0254, z / 0.0254
			self.assertTrue(248.12 < station < 250.17, (name, station))
			self.assertTrue(135.9 < waterline < 137.8 and -13.3 < buttline < -12.4, (name, waterline, buttline))

	def test_the_comm_panel_spreads_as_the_photos_with_ant_sel_and_mc_hyd_isol_outboard_of_it_on_the_walls_foot(self):
		# c11609592 and c11609658 laid square through one fit that holds every toggle's ring round, FO-5's 5.75 in panel
		# agreeing (references/research/comm-panel-2026-12-21): the comm panel's switches 1.26 in apart fore and aft
		# (G XMT to RLY), its volume knobs 1.25 in apart across, the panel ending 7.4 in aft of the face's forward edge; ANT
		# SEL's two switches (IFF ahead of COMM 1) and then HYD ISOL and MC lie outboard of it on the wall's foot, which
		# leans out along the skin, each where its line of sight from the design eye meets the console's top 0.5 to 2 in
		# outboard of the comm panel's edge
		np = self.np
		module = json.loads((HERE / "facts.json").read_text())["layout"]["panel"]["modules"]["console_left_aft"]
		corners = np.array(module["corners"], float)
		across, aft = corners[1] - corners[0], corners[3] - corners[0]
		across, aft = across / np.linalg.norm(across), aft / np.linalg.norm(aft)
		normal = np.cross(across, aft)
		normal *= np.sign(normal[1])   # up out of the top
		def at(name, cast=False):
			x, y, z = self.place(self.names.index(name))
			point = np.array([456 - x / 0.0254, 105 + y / 0.0254, z / 0.0254])
			if cast:   # on down its line of sight to the console's top
				ex, ey, ez = self.points["cockpit"]["eye"]
				eye = np.array([456 - ex / 0.0254, 105 + ey / 0.0254, ez / 0.0254])
				point = eye + (point - eye) * float(np.dot(corners[0] - eye, normal) / np.dot(point - eye, normal))
			return [float(np.dot(point - corners[0], axis)) for axis in (across, aft, normal)]
		comm = ("radio_guard", "radio_relay", "landing_source", "identification_master", "identification_mode", "identification_keys", "landing_channel",
			"volume_intercom", "volume_weapon", "volume_link_1", "volume_auxiliary", "volume_voice", "volume_warning", "volume_link_2", "volume_navigation")
		self.assertAlmostEqual(math.dist(at("radio_relay"), at("radio_guard")), 1.26, delta=0.1)
		self.assertAlmostEqual(math.dist(at("volume_warning"), at("volume_voice")), 1.25, delta=0.1)
		left, front, right, back = next(p["box"] for p in module["panels"] if p["title"] == "comm")
		self.assertAlmostEqual(back - front, 7.04, delta=0.1)
		for name in comm:
			u, v, out = at(name)
			self.assertTrue(left < u < right and front < v < back and -0.05 < out < 0.4, (name, u, v, out))
		outboard = ("antenna_identification", "antenna_radio", "hydraulic_isolate", "computer_power")
		stations = [at(name)[1] for name in outboard]
		self.assertEqual(stations, sorted(stations), "IFF, COMM 1, HYD ISOL, MC from fore to aft")
		for name, want in zip(outboard, (3.35, 4.6, 9.48, 11.8)):
			self.assertAlmostEqual(at(name)[1], want, delta=0.15)   # as far aft as the photos have it
			self.assertGreater(at(name)[2], 0.5, name)              # up the wall's foot, not on the top
			self.assertTrue(-2.0 < at(name, cast=True)[0] - left < -0.5, (name, at(name, cast=True)[0] - left))

	def test_with_the_canopy_shut_none_of_its_pieces_pass_through_the_fixed_cockpit_round_its_bow_and_sills(self):
		# the canopy closes over the standby compass on the right windscreen arch, over the glareshield's ends at the
		# arch's feet and onto the rail tops along the sills: no edge of a piece riding the canopy (its bow frame, its
		# feet's webs, the cable, the mirrors and their links, the side frames, their seals and what they carry) crosses a
		# face of the fixed cockpit between FS 233.5 and 318 above WL 134, nor a fixed edge there a canopy face
		np = self.np
		frame = lambda p: np.array([(456 - p[0]) * 0.0254, (p[1] - 105) * 0.0254, p[2] * 0.0254])
		centres = self.triangles.mean(1)
		box = (centres[:, 0] > frame([318.0, 0, 0])[0]) & (centres[:, 0] < frame([233.5, 0, 0])[0]) & (centres[:, 1] > frame([0, 134, 0])[1])
		rides = self.canopy()
		moving, still = self.triangles[box & rides], self.triangles[box & ~rides]
		_, compass = self.compass()
		layout = json.loads((HERE / "facts.json").read_text())["layout"]
		bow, sill = layout["panel"]["arch"]["bow"], np.array(layout["canopy"]["sill"], float)
		def on_sill(station, side):
			# the exterior's canopy sill at a station, where the side frames' seals meet the rail tops: 0.4 in over it, 0.2 in in
			waterline, buttline = np.interp(station, sill[:, 0], sill[:, 1]), np.interp(station, sill[:, 0], sill[:, 2])
			return [station, waterline + 0.4, side * (buttline - 0.2)]
		sills = [(f"the {name} sill at FS {station}", on_sill(station, side)) for station in (250, 270) for name, side in (("left", -1), ("right", 1))]
		for name, point in [("the compass", compass), ("the left foot", bow[0]), ("the right foot", bow[-1])] + sills:
			for side, tris in (("the canopy's", moving), ("the fixed", still)):   # both sides are there to test: faces with a corner within 3 in
				near = (np.linalg.norm(tris - frame(point), axis=2) < 3 * 0.0254).any(1)
				self.assertGreater(int(near.sum()), 50, (name, side))

		def crossings(tris, faces):
			# each edge of `tris` against each of `faces` whose box its own meets (Moller-Trumbore), counted
			edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
			low, high = edges.min(1), edges.max(1)
			bottom, top = faces.min(1), faces.max(1)
			count = 0
			for k in range(0, len(edges), 500):
				i, j = np.nonzero(((low[k:k + 500, None] <= top[None]) & (high[k:k + 500, None] >= bottom[None])).all(-1))
				p, d = edges[k + i, 0], edges[k + i, 1] - edges[k + i, 0]
				a, e1, e2 = faces[j, 0], faces[j, 1] - faces[j, 0], faces[j, 2] - faces[j, 0]
				h = np.cross(d, e2)
				det = (e1 * h).sum(1)
				ok = np.abs(det) > 1e-12
				f = np.where(ok, 1 / np.where(ok, det, 1), 0)
				s = p - a
				u = f * (s * h).sum(1)
				w = np.cross(s, e1)
				v = f * (w * d).sum(1)
				t = f * (e2 * w).sum(1)
				count += int((ok & (u > 1e-6) & (v > 1e-6) & (u + v < 1 - 1e-6) & (t > 1e-6) & (t < 1 - 1e-6)).sum())
			return count
		self.assertEqual(crossings(moving, still) + crossings(still, moving), 0)

	def test_a_lifted_guard_shows_the_switch_it_held(self):
		# each guard lifted, the eye sees its switch wherever it may stand, from somewhere in the seat's travel: a click then works it
		np = self.np
		joints = self.points["joints"]
		eye = np.array(self.points["cockpit"]["eye"], float)
		rise = joints["seat_bucket"]["keys"][-1][1]
		held = {n: next(m for m in joints if joints[m]["drive"] == j["holds"]["drive"]) for n, j in joints.items() if "holds" in j}
		self.assertLessEqual({"flight_gain_guard", "generator_tie_guard", "spin_recovery_guard"}, set(held))
		for guard, name in held.items():
			joint, mine = joints[guard], self.rides({guard})
			whole, eyes = self.triangles, self.eyes
			pivot, axis, value = self.place(self.names.index(guard)), np.array(joint["axis"], float), joint["keys"][-1][1]
			lifted = whole.copy()
			lifted[mine] = [[pivot + turned(p - pivot, axis, value) for p in t] for t in whole[mine]]
			self.triangles, self.eyes = lifted, {}
			try:
				for stand in self.stands(name):
					self.assertTrue(any(self.clear(eye + [0, lift, 0], stand, self.rides({name}), 0.003) for lift in (-rise, 0.0, rise)), (guard, name, stand))
			finally:
				self.triangles, self.eyes = whole, eyes

	def test_from_somewhere_in_the_seats_travel_the_eye_sees_every_control_but_those_named(self):
		self.assertEqual(sorted(self.hidden()), sorted(self.KNOWN))

	def test_from_where_a_flight_starts_the_eye_sees_every_control_but_those_named(self):
		# beside those hidden from the whole of the seat's travel
		moved = {
			"fire_right_guard": "raised, behind the glareshield's lip until the seat is 1 in up",
			"gear_override": "behind the canopy jettison handle's drum and its mount until the seat is well down",
			"indicator_quantity": "under the left DDI's lower edge until the seat is 1.5 in down",
			"louver_centre": "under the centre display's lower edge until the seat is down",
		}
		self.assertEqual(sorted(self.hidden([self.start()]) - set(self.KNOWN)), sorted(moved))

	def test_from_where_a_flight_starts_the_eye_sees_every_light(self):
		# at least a third of each light: the lamps, and the seven words lit in the fire extinguisher's and the radar
		# warning panel's buttons
		shown, past = self.shown(), self.shown(self.points["cockpit"]["around"])
		self.assertEqual(len(shown), len(self.points["cockpit"]["lamps"]) + 7)
		self.assertEqual({n: share for n, share in past.items() if share < 1 / 3}, {})
		# the stick's grip, upright, stands before two words of the radar warning panel behind it, as the jet's does: a
		# head 3 in (76 mm) to the right sees both
		self.assertEqual(sorted(n for n, share in shown.items() if share < 1 / 3), ["threat_fail", "threat_offset_enable"])

	def test_a_plate_before_a_light_hides_that_light_alone(self):
		# a lamp and a lit word, each behind a plate 1 in (25 mm) across standing 10 mm out from it, square to the eye's line
		np, before = self.np, self.shown()
		eye = np.array(self.points["cockpit"]["eye"], float) + [0, self.start(), 0]
		whole = self.triangles, self.bones, self.riders
		for name in ("master_caution", "threat_on"):
			light = self.lights()[name]
			at = np.array(light["at"], float) + (0 if light["joint"] == "fixed" else self.place(self.names.index(light["joint"])))
			line = (eye - at) / np.linalg.norm(eye - at)
			across = np.cross(line, [0, 1, 0]) / np.linalg.norm(np.cross(line, [0, 1, 0]))
			a, b, c, d = (at + line * 0.01 + across * (x * 0.0127) + np.cross(across, line) * (y * 0.0127) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
			self.triangles = np.concatenate([whole[0], [[a, b, c], [a, c, d]]])
			self.bones = np.concatenate([whole[1], ["fixed", "fixed"]])
			self.riders = np.concatenate([whole[2], [list(self.joints).index("fixed")] * 2])
			self.eyes = {}   # this test's own, and its faces': the class keeps what it has
			after = self.shown()
			self.assertGreater(before[name], 0.9, name)
			self.assertEqual(after[name], 0.0, name)
			self.assertEqual([n for n in after if before[n] >= 1 / 3 > after[n]], [name])

	def test_the_shipped_rings_hold_no_grip_at_a_bound_and_the_displays_buttons_close(self):
		# no grip near a bound, where a small change to it would move it to the next size, and a display's buttons,
		# the controls most often worked, ringed close round
		grips, sizes = self.points["cockpit"]["grips"], self.points["cockpit"]["sizes"]
		bounds = [s["bound"] for s in sizes.values() if s["bound"] is not None]
		for name, grip in grips.items():
			for bound in bounds:
				self.assertGreater(abs(math.log(grip["radius"] / bound)), math.log(1.02), (name, grip["radius"], bound))
		buttons = [g for n, g in grips.items() if n.startswith(("display_left_button_", "display_right_button_", "display_centre_button_"))]
		self.assertEqual(len(buttons), 60)
		for grip in buttons:
			self.assertLess(sizes[grip["size"]]["radius"] / grip["radius"], 1.5, grip)

	def test_the_parts_a_hand_reaches_round_are_the_stick_the_throttles_and_the_seat_with_what_they_carry(self):
		around = set(self.points["cockpit"]["around"])
		joints = self.points["joints"]
		self.assertTrue({"stick_pitch", "stick_roll", "stick_trigger", "throttle_left", "throttle_right", "throttle_cage", "seat_bucket", "seat_safety", "seat_safety_lock"} <= around)
		for name in around:   # every one rides one of the four
			while name not in ("stick_pitch", "throttle_left", "throttle_right", "seat_bucket"):
				name = joints[name]["parent"]
				self.assertNotEqual(name, "fixed")


if __name__ == "__main__":
	unittest.main()
