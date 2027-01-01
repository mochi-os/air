# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the BLU-111 with Blender and probes it: its lugs, switch, sensor and
# blades by points their shapes make solid and points they leave empty, each
# tested against the built mesh by its winding number; every closed island
# turned outward; the BSU-86 retarding tail's blades, walls and struts and
# the Paveways' folded wing groups the same way; no face left that no view can see, and no slit through which
# one shows its back; that two builds make the same bytes; its paint, by the atlas
# the case's own UVs show where the bands and stencils lie; and the atlas's
# cache, on builds at a smaller atlas.
#
# usage: python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 3600 python3 -I test_build.py
import io, json, math, os, re, shutil, struct, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))
import check  # noqa: E402
import model as verify  # noqa: E402

INCH = 0.0254
FACTS = json.loads((HERE / "facts.json").read_text())


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def plain(entry):
	# a layout entry as build.py reads it: each {"value": ...} its value, each
	# other table its keys' plain values (texts dropped)
	if isinstance(entry, dict):
		if "value" in entry:
			return entry["value"]
		return {k: plain(v) for k, v in entry.items() if not isinstance(v, str)}
	return entry


LAYOUT = plain(FACTS["layout"]["blu111"])
SPEC = FACTS["blu111"]
LUGS = [value(LAYOUT["lug"]), value(LAYOUT["lug"]) + value(SPEC["lugs"]["spacing"])]
CHARGING = LUGS[0] + value(SPEC["charging"])


def monotone(knots):
	# the build's monotone cubic (Fritsch-Carlson) through (station, radius)
	# knots, held level past its ends: the case's and the cone's radii
	x, y = np.array(knots, float).T
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	m = np.zeros(len(x))
	m[0], m[-1] = d[0], d[-1]
	for i in range(1, len(x) - 1):
		if d[i - 1] * d[i] > 0:
			w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
			m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])

	def radius(s):
		if s <= x[0]:
			return float(y[0])
		if s >= x[-1]:
			return float(y[-1])
		i = int(np.searchsorted(x, s) - 1)
		t = (s - x[i]) / h[i]
		return float((2 * t ** 3 - 3 * t ** 2 + 1) * y[i] + (t ** 3 - 2 * t ** 2 + t) * h[i] * m[i] + (-2 * t ** 3 + 3 * t ** 2) * y[i + 1] + (t ** 3 - t ** 2) * h[i] * m[i + 1])

	return radius


CASE = monotone(LAYOUT["profile"])
CONE = monotone(LAYOUT["fin"]["cone"])


def winding(triangles, point):
	# How many times the closed surfaces wind round the point: 1 inside one
	# solid, 0 outside them all (the solid angle of every triangle, summed)
	a, b, c = (triangles[:, k] - point for k in range(3))
	la, lb, lc = (np.linalg.norm(v, axis=1) for v in (a, b, c))
	top = np.einsum("ij,ij->i", a, np.cross(b, c))
	bottom = la * lb * lc + np.einsum("ij,ij->i", a, b) * lc + np.einsum("ij,ij->i", b, c) * la + np.einsum("ij,ij->i", c, a) * lb
	return float(np.sum(2 * np.arctan2(top, bottom)) / (4 * math.pi))


BUILT = {}


def build(name, *options, script=None, bomb="blu111", folder=None):
	folder = Path(folder or BUILT["dir"].name)
	glb, points = folder / f"{name}.glb", folder / f"{name}.json"
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script or HERE / "build.py"), "--",
		bomb, str(glb), str(points), *options], capture_output=True, text=True)
	if run.returncode or "Traceback" in run.stdout + run.stderr:
		raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
	return glb, points, run.stdout


def setUpModule():
	# the BLU-111 as it ships, painted, and its shape alone with every part a
	# closed solid (a draft that keeps the faces no view can see), for the probes
	BUILT["dir"] = tempfile.TemporaryDirectory()
	BUILT["glb"], BUILT["points"], BUILT["log"] = build("m")
	BUILT["twice"] = build("twice")[:2]
	BUILT["document"] = json.loads(BUILT["points"].read_text())
	BUILT["whole"], _, _ = build("whole", "--draft", "--whole")


def tearDownModule():
	BUILT["dir"].cleanup()


class ShapeTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		document = BUILT["document"]
		cls.parts = verify.Model(str(BUILT["whole"])).parts(verify.pose(document["joints"], {"hung": 1}))
		cls.centre = document["frame"]["origin"]["station"]
		model = verify.Model(str(BUILT["whole"]))
		cls.finishes = {name: model.parts(verify.pose(document["joints"], {"hung": 1}), {name}) for name in ("paint", "sensor", "collar", "metal", "red", "brass", "fin")}

	def at(self, station, across, up):
		# a point inches aft of the nose face, to the right and above the axis, in the model's metres
		return np.array([(self.centre - station) * INCH, up * INCH, across * INCH])

	def solid(self, finish, node, station, across, up):
		return winding(self.finishes[finish][node], self.at(station, across, up)) > 0.5

	def test_the_winding_number_tells_inside_from_outside(self):
		cube = np.array([[[0, 0, 0], [1, 1, 0], [1, 0, 0]], [[0, 0, 0], [0, 1, 0], [1, 1, 0]], [[0, 0, 1], [1, 0, 1], [1, 1, 1]], [[0, 0, 1], [1, 1, 1], [0, 1, 1]],
			[[0, 0, 0], [1, 0, 0], [1, 0, 1]], [[0, 0, 0], [1, 0, 1], [0, 0, 1]], [[0, 1, 0], [1, 1, 1], [1, 1, 0]], [[0, 1, 0], [0, 1, 1], [1, 1, 1]],
			[[0, 0, 0], [0, 0, 1], [0, 1, 1]], [[0, 0, 0], [0, 1, 1], [0, 1, 0]], [[1, 0, 0], [1, 1, 0], [1, 1, 1]], [[1, 0, 0], [1, 1, 1], [1, 0, 1]]], float)
		self.assertAlmostEqual(abs(winding(cube, np.array([0.5, 0.3, 0.6]))), 1.0, 6)
		self.assertAlmostEqual(winding(cube, np.array([1.5, 0.3, 0.6])), 0.0, 6)

	def test_each_lug_is_pierced_by_its_eye_under_its_crossbar(self):
		lug = SPEC["lug"]
		eye, base, under, height = value(lug["eye"]) / 2, value(lug["width"]) / 2, value(lug["crossbar"]), value(lug["height"])
		for station in LUGS:
			top = CASE(station)
			self.assertFalse(self.solid("metal", "body", station, 0.0, top + under / 2), f"{station}: the eye")
			self.assertTrue(self.solid("metal", "body", station, 0.0, top + (under + height) / 2), f"{station}: the crossbar")
			for side in (1, -1):
				self.assertTrue(self.solid("metal", "body", station, side * (eye + base) / 2, top + under / 2), f"{station}: a leg")
				self.assertFalse(self.solid("metal", "body", station, side * (base + 0.05), top + under / 2), f"{station}: beside the head")
			self.assertFalse(self.solid("metal", "body", station, 0.0, top + height + 0.03), f"{station}: over the crown")

	def test_each_lug_is_its_side_outline_thick(self):
		# seen from the side, the bail drafted from its crown's round down to
		# where the flare widens it to the base: the flare at half the kink's
		# height, the draft where a bail without it would meet the flare (the
		# height a lug drawn without draft parts from the drawing most), and
		# the crown's round
		lug = SPEC["lug"]
		base, height, bail = value(lug["width"]) / 2, value(lug["height"]), value(lug["blade"]) / 2
		draft, flare = math.tan(math.radians(value(lug["draft"]))), 1 / math.tan(math.radians(value(lug["flare"])))
		crown = height - bail
		kink = (base - bail - draft * crown) / (flare - draft)
		leg = (value(lug["eye"]) / 2 + base) / 2   # across, the middle of a leg: under the crossbar the eye is open
		for station in LUGS:
			top = CASE(station)
			straight = (base - bail) / flare
			for z, across, half in ((kink / 2, leg, base - flare * kink / 2), (straight, 0.0, bail + draft * (crown - straight)), (crown + bail / 2, 0.0, bail * math.sqrt(0.75))):
				for side in (1, -1):
					self.assertTrue(self.solid("metal", "body", station + side * (half - 0.02), across, top + z), f"{station}: inside at {z:.2f}")
					self.assertFalse(self.solid("metal", "body", station + side * (half + 0.02), across, top + z), f"{station}: outside at {z:.2f}")

	def test_the_lugs_and_switch_stand_in_the_case(self):
		# the lugs' legs and the switch's red ring run under the case's top
		# line, so no light shows under them
		sink = LAYOUT["lugsink"]
		for station in LUGS:
			point = (station, 0.6, CASE(station) - sink / 2)
			self.assertTrue(self.solid("metal", "body", *point), f"{station}: the leg's foot")
			self.assertTrue(self.solid("paint", "body", *point), f"{station}: the case round it")
		# the red ring's foot at its rim, beside the switch, where the case's
		# skin has fallen furthest below its top line
		ring, unit = LAYOUT["charging"]["parts"][0], LAYOUT["charging"]["parts"][-1]
		foot = (CHARGING, ring["radius"] - 0.02, CASE(CHARGING) + ring["bottom"] + 0.005)
		self.assertTrue(self.solid("red", "body", *foot), "the red ring's foot")
		self.assertTrue(self.solid("paint", "body", *foot), "the case round the red ring's foot")
		self.assertTrue(self.solid("brass", "body", CHARGING, 0.0, CASE(CHARGING) + unit["top"] - 0.05))
		self.assertFalse(self.solid("brass", "body", CHARGING, 0.0, CASE(CHARGING) + unit["top"] + 0.05))

	def test_the_sensor_stands_ahead_of_the_nose_face_and_into_its_well(self):
		sensor = LAYOUT["sensor"]
		(spring, tip), skirt, thick = sensor["dome"], sensor["skirt"], sensor["collar"]
		wide = value(SPEC["sensor"]["diameter"]) / 2
		self.assertTrue(self.solid("sensor", "body", -tip + 0.05, 0.0, 0.0), "just behind the dome's tip")
		self.assertFalse(self.solid("sensor", "body", -tip - 0.05, 0.0, 0.0), "ahead of its tip")
		self.assertTrue(self.solid("sensor", "body", -spring + 0.1, 0.0, skirt - 0.05), "its skirt behind the dome's spring")
		self.assertFalse(self.solid("sensor", "body", -spring + 0.1, 0.0, skirt + 0.05), "outside its skirt")
		self.assertFalse(self.solid("sensor", "body", -(spring + tip) / 2, 0.0, skirt - 0.05), "outside its dome, where the skirt would run on")
		self.assertTrue(self.solid("collar", "body", -thick / 2, wide - 0.05, 0.0), "its collar's rim")
		self.assertFalse(self.solid("collar", "body", -thick / 2, wide + 0.05, 0.0), "outside its collar")
		self.assertFalse(self.solid("collar", "body", -thick - 0.05, wide - 0.1, 0.0), "ahead of its collar")
		# its rim steps in round each boss, an eighth of a turn from a tab
		eighth = math.sqrt(0.5)
		step = sensor["lobes"]["step"]
		self.assertFalse(self.solid("collar", "body", -thick / 2, (wide - 0.05) * eighth, (wide - 0.05) * eighth), "in the rim's recess round a boss")
		self.assertTrue(self.solid("collar", "body", -thick / 2, (wide - step - 0.05) * eighth, (wide - step - 0.05) * eighth), "the collar under that recess")
		self.assertTrue(self.solid("paint", "body", 0.05, 0.0, 2.4), "the case's face behind it")
		# a tab at the top, to the collar's rim and sloping to the skirt, and a
		# screw boss an eighth of a turn round
		tabs, bosses = sensor["tabs"], sensor["bosses"]
		self.assertTrue(self.solid("sensor", "body", -thick - tabs["length"] / 2, 0.0, wide - 0.15), "the top tab")
		self.assertFalse(self.solid("sensor", "body", -thick - tabs["length"] / 2, tabs["width"] / 2 + 0.1, wide - 0.15), "beside the top tab")
		self.assertFalse(self.solid("sensor", "body", -thick - tabs["length"] - tabs["ramp"] + 0.05, 0.0, wide - 0.15), "over the tab's slope")
		crown = skirt + bosses["height"] - 0.05
		gap, deep = bosses["pocket"]
		self.assertTrue(self.solid("sensor", "body", -thick - (bosses["length"] - deep) / 2, crown * eighth, crown * eighth), "a screw boss")
		self.assertFalse(self.solid("sensor", "body", -thick - bosses["length"] - 0.2, crown * eighth, crown * eighth), "ahead of the boss")
		# its pocket open at the front between two cheeks
		within = -thick - bosses["length"] + deep / 2
		cheek = (gap + bosses["width"]) / 4
		self.assertFalse(self.solid("sensor", "body", within, crown * eighth, crown * eighth), "in the boss's pocket")
		self.assertTrue(self.solid("sensor", "body", within, (crown + cheek) * eighth, (crown - cheek) * eighth), "the pocket's cheek")
		# a rib along the skirt's top ahead of the tab, and none half a pitch round
		ribs = sensor["ribs"]
		along, crest = -(ribs["span"][0] + ribs["span"][1]) / 2, skirt + ribs["depth"] / 2
		half = math.radians(180 / ribs["count"])
		self.assertTrue(self.solid("sensor", "body", along, 0.0, crest), "the top rib")
		self.assertFalse(self.solid("sensor", "body", along, crest * math.sin(half), crest * math.cos(half)), "between two ribs")
		self.assertFalse(self.solid("sensor", "body", -ribs["span"][1] - 0.1, 0.0, crest), "ahead of the rib")
		self.assertFalse(self.solid("sensor", "body", -ribs["span"][1] + 0.05, 0.0, skirt + ribs["depth"] - 0.01), "over the rib's sloping end")
		# in the well: its neck, and its body to the cited length behind its tip
		depth, neck = sensor["neck"]
		end = value(SPEC["sensor"]["length"]) - tip
		self.assertTrue(self.solid("collar", "body", depth / 2, 0.0, neck - 0.1), "its neck in the well")
		self.assertTrue(self.solid("sensor", "body", end - 0.1, 0.0, sensor["body"] - 0.1), "its body's end")
		self.assertFalse(self.solid("sensor", "body", end + 0.1, 0.0, sensor["body"] - 0.1), "behind its body's end")
		self.assertTrue(self.solid("paint", "body", end - 0.1, 0.0, sensor["body"] - 0.1), "the case round its body")

	def test_each_blade_is_its_sheet_thick_and_rooted_in_the_cone(self):
		half, plate = LAYOUT["fin"]["blades"]["thickness"] / 2, LAYOUT["fin"]["blades"]["plate"]
		for roll in (45, 135, 225, 315):
			a = math.radians(roll)
			span, normal = np.array([math.sin(a), math.cos(a)]), np.array([math.cos(a), -math.sin(a)])

			def point(station, off, across):
				p = span * off + normal * across   # (to the right, up)
				return station, float(p[0]), float(p[1])

			for across, solid in ((half - 0.02, True), (half + 0.02, False), (-half + 0.02, True), (-half - 0.02, False)):
				self.assertEqual(self.solid("fin", "fin", *point(80.0, 5.0, across)), solid, f"{roll}: {across:+.2f} in off the blade's plane")
			root = point(80.0, CONE(80.0) - 0.05, 0.0)
			self.assertTrue(self.solid("fin", "fin", *root), f"{roll}: the root inside the blade")
			self.assertFalse(self.solid("fin", "fin", *point(80.0, 7.7, 0.0)), f"{roll}: past the tip")
			# the plate riveted on its side of the lesser roll alone
			lay = plate["outline"]
			middle = [(min(p[i] for p in lay) + max(p[i] for p in lay)) / 2 for i in (0, 1)]
			for across, solid in ((-half - plate["thickness"] + 0.02, True), (-half - plate["thickness"] - 0.02, False), (half + 0.02, False)):
				self.assertEqual(self.solid("fin", "fin", *point(*middle, across)), solid, f"{roll}: {across:+.2f} in off the blade at its plate")
			# the skin turning out into the blade on both sides: solid in the
			# corner between the two, and hollow a radius out from it
			turn = float(np.interp(78.0, *zip(*LAYOUT["fin"]["flare"])))
			for side in (1, -1):
				corner = math.sqrt(CONE(78.0) ** 2 - (half + 0.15 * turn) ** 2)
				self.assertTrue(self.solid("fin", "fin", *point(78.0, corner + 0.1 * turn, side * (half + 0.15 * turn))), f"{roll}: the skin's turn into the blade")
				self.assertFalse(self.solid("fin", "fin", *point(78.0, corner + turn, side * (half + turn))), f"{roll}: past the turn")

	def test_the_fin_ends_in_an_open_tube(self):
		end, wall, bore = LAYOUT["fin"]["cone"][-1][0], LAYOUT["fin"]["cone"][-1][1], LAYOUT["fin"]["bore"]
		for roll in range(0, 360, 45):
			a = math.radians(roll)
			at = lambda s, r: (s, r * math.sin(a), r * math.cos(a))
			self.assertTrue(self.solid("fin", "fin", *at(end - 0.2, (wall + bore["radius"]) / 2)), f"{roll}: the tube's wall")
			self.assertFalse(self.solid("fin", "fin", *at(end - bore["depth"] / 2, bore["radius"] - 0.05)), f"{roll}: inside the tube")

	def test_every_closed_island_faces_outward(self):
		# each island's signed volume, its corners welded where the export
		# splits them at sharp edges and seams
		for name, tris in self.parts.items():
			corners = tris.reshape(-1, 3)
			_, welded = np.unique(np.round(corners / 1e-6).astype(np.int64), axis=0, return_inverse=True)
			welded = welded.ravel().reshape(-1, 3)
			parent = list(range(welded.max() + 1))

			def find(i):
				while parent[i] != i:
					parent[i] = parent[parent[i]]
					i = parent[i]
				return i

			for a, b, c in welded:
				for x, y in ((a, b), (b, c)):
					rx, ry = find(x), find(y)
					if rx != ry:
						parent[rx] = ry
			island = np.array([find(a) for a in welded[:, 0]])
			for key in np.unique(island):
				t = tris[island == key]
				middle = t.reshape(-1, 3).mean(0)
				volume = float(np.einsum("ij,ij->i", t[:, 0] - middle, np.cross(t[:, 1] - middle, t[:, 2] - middle)).sum() / 6)
				self.assertGreater(volume, 0, f"{name}: an island of {len(t)} triangles faces inward")


class BalluteTest(unittest.TestCase):
	# the inflatable retarder's tail (bsu49), its shape alone with every part a
	# closed solid
	@classmethod
	def setUpClass(cls):
		cls.dir = tempfile.TemporaryDirectory()
		cls.glb, cls.points, _ = build("bsu49", "--draft", "--whole", bomb="bsu49", folder=cls.dir.name)
		cls.document = json.loads(cls.points.read_text())
		cls.model = verify.Model(str(cls.glb))
		cls.centre = cls.document["frame"]["origin"]["station"]
		cls.fin = plain(check.kind(FACTS["layout"], "bsu49"))["fin"]
		cls.shut = cls.finishes(0.0)

	@classmethod
	def tearDownClass(cls):
		cls.dir.cleanup()

	@classmethod
	def finishes(cls, drive):
		posed = verify.pose(cls.document["joints"], {"open": drive})
		return {name: cls.model.parts(posed, {name}) for name in ("fin", "brass", "pad", "cloth", "collar")}

	def solid(self, finish, node, station, off, roll, across=0.0):
		# whether a finish is solid at a station, `off` the axis and `across`
		# toward increasing roll
		a = math.radians(roll)
		place = np.array([(self.centre - station) * INCH, (off * math.cos(a) - across * math.sin(a)) * INCH, (off * math.sin(a) + across * math.cos(a)) * INCH])
		return winding(self.shut[finish][node], place) > 0.5

	def test_its_blades_step_up_behind_its_weld(self):
		(front, _), (_, low), (step, _), (_, high), (back, _), _ = self.fin["blades"]["outline"]
		for roll in (45, 135, 225, 315):
			self.assertTrue(self.solid("fin", "fin", step - 1, low - 0.05, roll), f"{roll}: ahead of the step")
			self.assertFalse(self.solid("fin", "fin", step - 1, low + 0.05, roll), f"{roll}: over it")
			self.assertTrue(self.solid("fin", "fin", back - 0.3, high - 0.05, roll), f"{roll}: its tip")
			self.assertFalse(self.solid("fin", "fin", back - 0.3, high + 0.05, roll), f"{roll}: past its tip")
			self.assertFalse(self.solid("fin", "fin", front - 0.05, 4.6, roll), f"{roll}: ahead of the drum")

	def test_two_screws_hold_it_beside_each_blade(self):
		# solid where each stands, and nowhere on a turn round the drum a head's
		# width or more from one
		screws, radius = self.fin["drum"]["screws"], self.fin["cone"][0][1]
		stands = [blade + side * screws["aside"] for blade in (45, 135, 225, 315) for side in (-1, 1)]
		held = lambda roll: self.solid("brass", "fin", screws["station"], radius + screws["head"][1] - 0.02, roll)
		self.assertEqual([held(roll) for roll in stands], [True] * 8)
		width = math.degrees(screws["head"][0] / radius)
		between = [roll for roll in range(360) if min(abs((roll - stand + 180) % 360 - 180) for stand in stands) > width]
		self.assertGreater(len(between), 300)
		self.assertEqual([roll for roll in between if held(roll)], [])

	def test_the_pad_is_on_one_side_of_one_blade(self):
		pad, half = self.fin["drum"]["pad"], self.fin["blades"]["thickness"] / 2 + 0.02
		middle = [(a + b) / 2 for a, b in (pad["station"], pad["reach"])]
		for roll in (45, 135, 225, 315):
			for side in (-1, 1):
				self.assertEqual(self.solid("pad", "fin", *middle, roll, side * half), roll == pad["roll"] and side == pad["side"], f"{roll} {side}")

	def test_packed_the_ballute_is_out_of_sight_and_the_lid_shuts_the_drum(self):
		# unposed as posed at 0, since nothing poses a bomb that hangs
		rest = verify.Model(str(self.glb)).parts({})["ballute"].reshape(-1, 3)
		self.assertLess(np.hypot(rest[:, 1], rest[:, 2]).max(), 0.05 * INCH)
		np.testing.assert_allclose(rest, self.shut["cloth"]["ballute"].reshape(-1, 3), atol=1e-6)
		lid = self.shut["fin"]["lid"].reshape(-1, 3)
		self.assertGreater(self.centre - lid[:, 0].max() / INCH, self.fin["cone"][-1][0])
		self.assertGreater(np.hypot(lid[:, 1], lid[:, 2]).max() / INCH, self.fin["cone"][-1][1])

	def test_it_grows_from_the_mouth_with_the_lid_on_its_back(self):
		spec = self.fin["ballute"]
		for drive in (0.5, 1.0):
			wide = self.finishes(drive)
			cloth, lid = wide["cloth"]["ballute"].reshape(-1, 3), wide["fin"]["lid"].reshape(-1, 3)
			front = self.centre - cloth[:, 0].max() / INCH
			self.assertAlmostEqual(front, spec["mouth"], delta=0.05)
			seat = spec["mouth"] + spec["pillow"]["seat"] * drive
			self.assertLess(abs(self.centre - lid[:, 0].max() / INCH - seat), 0.5, f"open {drive}: the lid on the ballute's back")

	def test_its_frontal_area_is_its_square_less_the_cases_disc(self):
		wide = self.finishes(1.0)["cloth"]["ballute"].reshape(-1, 3)
		box = np.ptp(wide[:, 1]) * np.ptp(wide[:, 2])
		self.assertGreater(self.document["points"]["open"]["area"], 0.85 * box)
		self.assertLess(self.document["points"]["open"]["area"], box)

	def test_a_ballute_of_another_size_fails_its_rows(self):
		def failing(change):
			document = json.loads(self.points.read_text())
			change(document)
			path = Path(self.dir.name) / "changed.json"
			path.write_text(json.dumps(document))
			return {r["fact"] for r in check.measure("bsu49", str(self.glb), str(path)) if check.failed(r)}
		self.assertEqual(failing(lambda d: None), set())
		self.assertEqual(failing(lambda d: d["joints"]["ballute"].update(keys=[[0, 1], [1, 900]])), {"depth", "across"})


class TailTest(unittest.TestCase):
	# the retarding tail (bsu86), its shape alone with every part a closed
	# solid: points its sheets, hollow walls and fittings make solid or leave
	# empty, in a blade's own frame, and its struts through the drive's run
	@classmethod
	def setUpClass(cls):
		cls.fin = plain(FACTS["layout"]["bsu86"])["fin"]
		with tempfile.TemporaryDirectory() as folder:
			glb, points, _ = build("tail", "--draft", "--whole", bomb="bsu86", folder=folder)
			cls.document = json.loads(points.read_text())
			cls.model = verify.Model(str(glb))
		cls.centre = cls.document["frame"]["origin"]["station"]
		cls.shut = cls.posed(0.0)

	@classmethod
	def posed(cls, share):
		return {name: cls.model.parts(verify.pose(cls.document["joints"], {"open": share}), {name}) for name in ("fin", "metal", "brass")}

	def solid(self, finish, node, station, across, out, roll, parts=None):
		a = math.radians(roll)
		right, up = out * math.sin(a) + across * math.cos(a), out * math.cos(a) - across * math.sin(a)
		return winding((parts or self.shut)[finish][node], np.array([(self.centre - station) * INCH, up * INCH, right * INCH])) > 0.5

	def wings(self):
		# each blade's node and roll, and its two sides
		for i, roll in enumerate((0, 90, 180, 270), 1):
			for side in (1, -1):
				yield f"blade_{i}", roll, side

	def wing(self, node, roll, side, station, along, lift=0.0):
		# whether a wing is solid at a place along its diagonal, `lift` off its outer face
		off = self.fin["blade"]["offset"] + lift
		return self.solid("fin", node, station, side * (along - off) / math.sqrt(2), (along + off) / math.sqrt(2), roll)

	def test_the_eight_wings_are_alike(self):
		(s0, p0), (s1, p1), (s2, p2) = self.fin["wings"]["outline"]
		middle = -self.fin["blade"]["thickness"] / 2
		s = (s0 + s1) / 2
		edge = (p0 + p1) / 2
		window = np.array(self.fin["wings"]["window"])
		middles = [(window[k] + window[k - 1]) / 2 for k in range(4)]
		for blade in self.wings():
			for station, along, solid in ((s, edge - 0.1, True), (s, edge + 0.1, False), (s0 + 0.15, 6.5, True), (s0 - 0.15, 6.5, False), (s2 - 0.1, p2 - 0.35, True), (s2 + 0.3, p2 - 0.35, False),
				*((*(m + 0.2 * way * (window.mean(0) - m) / np.linalg.norm(window.mean(0) - m)), way < 0) for m in middles for way in (1, -1))):
				self.assertEqual(self.wing(*blade, station, along, middle), solid, f"{blade}: {station:.1f}, {along:.1f} in out")
			for lift, solid in ((-0.02, True), (0.03, False), (2 * middle + 0.02, True), (2 * middle - 0.03, False)):
				self.assertEqual(self.wing(*blade, (self.fin["wings"]["window"][2][0] + s1) / 2, 7.0, lift), solid, f"{blade}: {lift:+.2f} in off its face")

	def test_the_wedge_and_the_hole_are_on_the_side_of_increasing_roll(self):
		wedge = self.fin["wedge"]
		s, p, _ = self.fin["wings"]["hole"]
		rise = (wedge["back"] - 0.3 - wedge["front"]) * math.tan(math.radians(wedge["angle"]))
		for node, roll, side in self.wings():
			self.assertEqual(self.wing(node, roll, side, wedge["back"] - 0.3, 6.5, rise - 0.08), side > 0, f"{node} {side}: under the wedge's slope")
			self.assertFalse(self.wing(node, roll, side, wedge["back"] - 0.3, 6.5, rise + 0.08), f"{node} {side}: over it")
			self.assertEqual(self.wing(node, roll, side, s, p, -self.fin["blade"]["thickness"] / 2), side < 0, f"{node} {side}: the hole")

	def test_the_walls_are_hollow_round_the_hubs_fingers(self):
		sheet, pin = self.fin["blade"], self.fin["pin"]
		s = pin["station"] - 1.5
		inner, outer = (float(np.interp(s, [k[0] for k in sheet[n]], [k[1] for k in sheet[n]])) for n in ("inner", "outer"))
		crest = monotone([[k[0], k[2]] for k in sheet["outer"]])(s)
		for node, roll, side in self.wings():
			middle = side * (inner + outer) / 2
			self.assertTrue(self.solid("fin", node, s, middle, crest - 0.08, roll), f"{node} {side}: its top")
			self.assertFalse(self.solid("fin", node, s, middle, crest - 0.6, roll), f"{node} {side}: its hollow")
			self.assertTrue(self.solid("fin", node, s, side * (inner + 0.08), crest - 0.9, roll), f"{node} {side}: its inner sheet")
			if roll:   # the arming wire's box stands in the top blade's
				self.assertFalse(self.solid("fin", node, s, 0.0, crest - 0.6, roll), f"{node}: its channel")
			self.assertTrue(self.solid("metal", "fin", pin["station"], side * np.mean(self.fin["hub"]["fingers"]["across"]), self.fin["hub"]["fingers"]["reach"] - 0.1, roll), f"{node} {side}: the finger in it")

	def test_the_box_and_the_latch_are_on_top_and_the_clamp_underneath(self):
		box, latch, clamp = self.fin["box"], self.fin["release"], self.fin["latch"]
		s = box["top"][-1][0] - 8
		for node, roll, side in self.wings():
			if side > 0:
				self.assertEqual(self.solid("fin", node, s, 0.0, float(np.interp(s, *zip(*box["top"]))) - box["thickness"] / 2, roll), roll == 0, f"{node}: the box")
		out = self.fin["strap"]["radius"] + 0.05
		for part in (latch, clamp):
			self.assertTrue(self.solid("metal", "fin", part["station"], 0.0, out, part["roll"]))
			self.assertFalse(self.solid("metal", "fin", part["station"], 0.0, out, part["roll"] + 90))
		self.assertLess(abs(latch["roll"]), 45)
		self.assertLess(abs(clamp["roll"] - 180), 45)

	def test_the_struts_stay_on_their_bolts_and_clear_of_the_blades(self):
		struts, bolt, pin = self.fin["struts"], self.fin["bolt"], self.fin["pin"]
		for share in (0.0, 0.3, 0.6, 1.0):
			parts = self.posed(share)
			turn = math.radians(value(FACTS["bsu86"]["open"]) * share)
			ahead, off = pin["station"] - bolt["station"], bolt["radius"] - pin["radius"]
			station, out = pin["station"] - (ahead * math.cos(turn) - off * math.sin(turn)), pin["radius"] + ahead * math.sin(turn) + off * math.cos(turn)
			for i, roll in enumerate((0, 90, 180, 270), 1):
				a = math.radians(roll)
				centre = np.array([(self.centre - station) * INCH, out * math.cos(a) * INCH, out * math.sin(a) * INCH])
				corners = np.unique(np.round(parts["metal"][f"strut_{i}"].reshape(-1, 3), 6), axis=0)
				near = np.linalg.norm(corners - centre, axis=1)
				aft = corners[np.argsort(near)[:8]]
				self.assertLess(np.linalg.norm(aft.mean(0) - centre) / INCH, 0.02, f"blade {i}, {share:.0%} open: its struts' ends off the bolt")
				fore = corners[np.argsort(near)[8:]]
				self.assertAlmostEqual(np.linalg.norm(fore.mean(0) - centre) / INCH, struts["length"], delta=0.02, msg=f"blade {i}, {share:.0%} open: its struts' length")
				for side in (1, -1):
					ends = [np.mean([p for p in end if side * ((p[2] * math.cos(a) - p[1] * math.sin(a))) > 0], axis=0) for end in (fore, aft)]
					for t in np.linspace(0.02, 0.98, 25):
						self.assertLess(winding(parts["fin"][f"blade_{i}"], ends[0] + (ends[1] - ends[0]) * t), 0.5, f"blade {i}, {share:.0%} open: a strut through its sheet")


class WingGroupTest(unittest.TestCase):
	# the Paveways' folded wing groups: each arm, in its own frame, against
	# what the photos read of it (inches), and against facts.json's places
	# where it only has to be all there
	@classmethod
	def setUpClass(cls):
		cls.groups = {}
		with tempfile.TemporaryDirectory() as folder:
			for bomb in ("gbu12", "gbu10"):
				glb, points, _ = build(bomb, "--draft", "--whole", bomb=bomb, folder=folder)
				document = json.loads(points.read_text())
				model, pose = verify.Model(str(glb)), verify.pose(document["joints"], {"open": 0.0})
				cls.groups[bomb] = document["frame"]["origin"]["station"], {name: model.parts(pose, {name}) for name in ("fin", "collar")}, plain(FACTS["layout"][bomb])["fin"]

	def solid(self, bomb, station, across, out, roll, finish="fin", node="fin"):
		centre, parts, _ = self.groups[bomb]
		a = math.radians(roll)
		right, up = out * math.sin(a) + across * math.cos(a), out * math.cos(a) - across * math.sin(a)
		return winding(parts[finish][node], np.array([(centre - station) * INCH, up * INCH, right * INCH])) > 0.5

	def faces(self, bomb, station, out, half, slack):
		# both faces of all four arms, `half` off their middles within `slack`
		for roll in (45, 135, 225, 315):
			for side in (1, -1):
				self.assertTrue(self.solid(bomb, station, side * (half - slack), out, roll), f"{bomb} {roll} {side}: thinner than {half} at {station}, {out} off the axis")
				self.assertFalse(self.solid(bomb, station, side * (half + slack), out, roll), f"{bomb} {roll} {side}: thicker than {half} at {station}, {out} off the axis")

	def test_the_arms_thin_aft_and_toward_their_tips(self):
		for station, half in ((65.5, 0.73), (71.9, 0.565), (75.0, 0.485), (78.9, 0.43)):   # navy070511's, laid flat at the tip
			self.faces("gbu12", station, 8.4, half, 0.05)
		self.faces("gbu12", 84.2, 5.7, 0.53, 0.05)   # dvids3589827's, from astern
		for out, half in ((6.55, 0.96), (9.7, 0.77), (11.2, 0.65), (13.6, 0.49)):   # dvids6227559's, from astern
			self.faces("gbu10", 126.1, out, half, 0.09)

	def test_the_nose_is_drawn_in_to_a_sharp_edge(self):
		for station, out in ((58.5, 8.1), (57.62, 6.51), (57.02, 5.36)):   # dvids8879645's leading edge
			for roll in (45, 135, 225, 315):
				self.assertTrue(self.solid("gbu12", station + 0.2, 0.0, out, roll), f"{roll}: behind its edge at {out}")
				self.assertFalse(self.solid("gbu12", station - 0.2, 0.0, out, roll), f"{roll}: ahead of it")
				self.assertFalse(self.solid("gbu12", station + 0.2, 0.35, out, roll), f"{roll}: blunt at {out}")
		self.faces("gbu12", 59.0, 6.5, 0.45, 0.13)

	def test_the_slot_opens_in_a_round_notch_and_steps_wider(self):
		for bomb, (centre, parts, fin) in self.groups.items():
			slot, reach = fin["slot"], fin["arms"]["reach"]
			for roll in (45, 135, 225, 315):
				for station, across, solid in ((slot["front"] - 0.15, 0.0, True), (slot["front"] + 0.15, 0.0, False), (slot["front"] + 0.02, slot["notch"], True), (slot["step"] - 0.2, slot["notch"] + 0.05, True),
						(slot["step"] + 0.2, slot["notch"] + 0.05, False), (slot["back"] - slot["wall"] / 2, 0.0, True)):
					self.assertEqual(self.solid(bomb, station, across, reach - 0.3, roll), solid, f"{bomb} {roll}: {station:.2f}, {across:.2f} across")

	def test_the_casting_ends_in_a_ridge_behind_the_skins(self):
		for roll in (45, 135, 225, 315):
			for out in (4.5, 6.5, 8.2):
				for station, across, solid in ((85.1, 0.25, True), (86.1, 0.15, True), (86.1, 0.42, False), (86.8, 0.0, True), (86.8, 0.15, False), (87.1, 0.0, False)):
					self.assertEqual(self.solid("gbu12", station, across, out, roll), solid, f"{roll}: {station}, {across} across, {out} off the axis")
			self.assertFalse(self.solid("gbu12", 86.0, 0.0, 2.8, roll), f"{roll}: cut off at the bore")
			self.assertFalse(self.solid("gbu10", 126.6, 0.0, 10.0, roll), f"{roll}: the 2,000 lb's ends square")

	def test_the_2000_lb_groups_end_is_one_flat_plate(self):
		# dvids6227559, square on from astern: ring and arms one sheet, its corners round, in two halves
		def solid(across, out, roll):
			return self.solid("gbu10", 126.34, across, out, roll)
		for roll in (20, 70, 110, 160, 200, 250, 290, 340):
			for out, there in ((3.3, False), (3.6, True), (4.8, True), (5.1, False)):
				self.assertEqual(solid(0.0, out, roll), there, f"ring at {roll}, {out} off the axis")
		for roll in (354, 174):
			self.assertFalse(solid(0.0, 4.2, roll), f"{roll}: its joint")
		for roll in (45, 135, 225, 315):
			for side in (1, -1):
				for across, out, there in ((0.0, 13.35, True), (0.0, 13.7, False), (0.62, 10.0, True), (0.85, 10.0, False), (1.2, 4.95, True), (1.25, 5.15, False)):
					self.assertEqual(solid(side * across, out, roll), there, f"arm at {roll}: {side * across} across, {out} out")

	def test_the_ribs_crests_stand_level(self):
		for bomb, (centre, parts, fin) in self.groups.items():
			rib = fin["rib"]
			out = (rib["low"] + rib["high"]) / 2
			for station in (rib["front"] + 2.2, rib["back"] - 2.2):
				self.faces(bomb, station, out, rib["crest"], 0.06)
			self.assertFalse(self.solid(bomb, rib["back"] + 0.3, rib["crest"] - 0.2, out, 45))

	def test_no_gap_shows_under_a_ribs_edge(self):
		# from the slot's wall out through the arm's skin, just inside the rib's foot and all along it: solid, then open, never solid again
		for bomb, (_, _, fin) in self.groups.items():
			rib = fin["rib"]
			for station in np.linspace(rib["front"] + 1.2, rib["back"] - 1.2, 6):
				for out in (rib["low"] + 0.03, rib["high"] - 0.03):
					for side in (1, -1):
						through = [self.solid(bomb, station, side * across, out, 45) for across in np.arange(np.interp(station, *zip(*fin["slot"]["half"])) + 0.05, 1.0, 0.012)]
						self.assertEqual((through[0], through[-1]), (True, False), f"{bomb} {side}: at {station:.1f}, {out:.2f} off the axis")
						self.assertEqual(sum(a != b for a, b in zip(through, through[1:])), 1, f"{bomb} {side}: at {station:.1f}, {out:.2f} off the axis")

	def test_the_tube_is_open_and_dark_inside(self):
		for bomb, wall, skin, end in (("gbu12", 2.95, 3.68, 84.95), ("gbu10", 3.45, 5.0, 126.3)):
			for roll in (0, 90, 180, 270):
				for out, solid in ((wall - 0.12, False), (wall + 0.15, True), (skin - 0.15, True), (skin + 0.15, False)):
					self.assertEqual(self.solid(bomb, end - 0.15, 0.0, out, roll), solid, f"{bomb} {roll}: {out:.2f} off the axis")
				self.assertFalse(self.solid(bomb, end - 5.0, 0.0, wall - 0.2, roll), f"{bomb} {roll}: deep")
				self.assertTrue(self.solid(bomb, end - 5.0, 0.0, self.groups[bomb][2]["bore"]["radius"], roll, "collar"), f"{bomb} {roll}: its dark lining")


class KitFinTest(unittest.TestCase):
	# the JDAM kits' fins (inches: a station, off the fin's middle, off the axis)
	@classmethod
	def setUpClass(cls):
		cls.kits, cls.shipped = {}, {}
		with tempfile.TemporaryDirectory() as folder:
			for bomb in ("gbu38", "gbu32", "gbu31"):
				glb, points, _ = build(bomb, "--draft", "--whole", bomb=bomb, folder=folder)
				document = json.loads(points.read_text())
				shipped = verify.Model(str(build(bomb + "-shipped", "--draft", bomb=bomb, folder=folder)[0]))   # the hidden faces' removal is what splits a facet
				place, node = shipped.worlds()[shipped.index["fin"]], shipped.nodes[shipped.index["fin"]]["mesh"]
				cls.shipped[bomb] = tuple(np.concatenate([part @ place[:3, :3].T + shift for part in parts]) for parts, shift in (([t for t, _ in shipped.meshes[node]], place[:3, 3]), (shipped.normals[node], 0)))
				cls.kits[bomb] = document["frame"]["origin"]["station"], verify.Model(str(glb)).parts(verify.pose(document["joints"], {"hung": 1}), {"fin"})["fin"]

	def solid(self, bomb, station, across, out, roll):
		centre, triangles = self.kits[bomb]
		a = math.radians(roll)
		right, up = out * math.sin(a) + across * math.cos(a), out * math.cos(a) - across * math.sin(a)
		return winding(triangles, np.array([(centre - station) * INCH, up * INCH, right * INCH])) > 0.5

	def test_no_daylight_shows_under_a_fin(self):
		# out along each fin's middle from inside the cone into the fin: solid all the way
		for bomb, front, back, cone in (("gbu38", 74.5, 83.5, (3.1, 2.26)), ("gbu32", 98.0, 108.7, (3.76, 2.58)), ("gbu31", 129.5, 144.8, (4.17, 2.14))):
			for roll in (45, 135, 225, 315):
				for share in np.linspace(0, 1, 7):
					station, skin = front + (back - front) * share, cone[0] + (cone[1] - cone[0]) * share
					for off in np.arange(-0.2, 0.6, 0.02):
						self.assertTrue(self.solid(bomb, station, 0.0, skin + off, roll), f"{bomb} {roll}: a gap at {station:.1f}, {skin + off:.2f} off the axis")

	def test_the_cone_runs_straight_under_the_fins(self):
		# dvids7528178's: from the joint's ring to the tube, no hollow between
		for roll in (90, 270):
			for station, skin in ((74.0, 3.138), (79.5, 2.632), (83.0, 2.31)):
				self.assertTrue(self.solid("gbu38", station, 0.0, skin - 0.05, roll))
				self.assertFalse(self.solid("gbu38", station, 0.0, skin + 0.05, roll), f"{station} at {roll}")

	def test_a_fins_facets_are_ground_flat(self):
		# every face at a fin's tip, on either side of it, looks out from that
		# side, none folded back; and its flat middle is shaded flat, the light
		# never rounded over the creases about it
		for bomb, tip, half in (("gbu38", 8.4, 0.15), ("gbu32", 9.7, 0.18), ("gbu31", 12.5, 0.21)):
			triangles, corners = self.shipped[bomb]
			normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
			normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-15)[:, None]
			bent = np.degrees(np.arccos(np.clip((corners * normals[:, None]).sum(2), -1, 1))).max(1)
			for roll in (45, 135, 225, 315):
				a = math.radians(roll)
				out, across = np.array([0, math.cos(a), math.sin(a)]), np.array([0, -math.sin(a), math.cos(a)])
				off, reach = triangles @ across / INCH, (triangles @ out).max(1) / INCH
				facets = (reach > tip) & (np.abs(off).max(1) < 0.3) & ((off.min(1) > 0) | (off.max(1) < 0))
				self.assertGreaterEqual(facets.sum(), 8, f"{bomb} {roll}: the fin's facets")
				self.assertGreater((normals @ across * np.sign(off.mean(1)))[facets].min(), 0.3, f"{bomb} {roll}: a facet folded back")
				middle = (reach > tip * 0.5) & (np.abs(np.abs(off) - half).max(1) < 0.002) & (np.ptp(off, axis=1) < half)
				self.assertGreaterEqual(middle.sum(), 2, f"{bomb} {roll}: the fin's flat middle")
				self.assertLess(bent[middle].max(), 1, f"{bomb} {roll}: the flat middle shaded round")

	def test_a_fin_is_thickest_along_its_crease(self):
		# dvids7944822's near fins: thick from the hub out along a crease to the trailing tip corner, thin to either side of it
		for roll in (45, 135, 225, 315):
			for side in (1, -1):
				for station, out, thick in ((105.5, 7.4, True), (102.0, 5.0, True), (103.0, 8.8, False), (107.5, 5.0, False), (99.0, 5.5, False)):
					self.assertEqual(self.solid("gbu32", station, side * 0.15, out, roll), thick, f"{roll} {side}: {station}, {out} off the axis")


def hidden(glb):
	# the triangles no view can see that a model keeps (../hidden.py), per
	# part: [triangles, square inches]
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE.parent / "hidden.py"), "--", str(glb), str(BUILT["points"])],
		capture_output=True, text=True)
	line = next((l for l in run.stdout.splitlines() if l.startswith("hidden ")), None)
	if run.returncode or line is None:
		raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
	return json.loads(line[len("hidden ") :])


class HiddenTest(unittest.TestCase):
	def test_no_face_lies_inside_or_against_another_part(self):
		self.assertEqual(hidden(BUILT["glb"]), {})

	def test_the_parts_whole_hide_what_the_build_leaves_out(self):
		# the lugs' feet and the switch's ring under the case's skin, the
		# sensor's neck and body in its well, the blades' roots in the cone
		found = hidden(BUILT["whole"])
		for part in ("body", "fin"):
			self.assertIn(part, found)


class RepeatTest(unittest.TestCase):
	# A kit of each kind, drafted twice: what builds the same bytes both times,
	# and what shows the back of a face (through a slit, left where two parts
	# only touch and the hidden faces' removal takes one of them)
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		with ThreadPoolExecutor(3) as pool:
			twice = [(kind, n) for kind in ("gbu10", "gbu54", "bsu86", "bsu49", "paveway4") for n in (0, 1)]
			cls.built = dict(zip(twice, pool.map(lambda at: build(f"{at[0]}-{at[1]}", "--draft", bomb=at[0], folder=cls.folder.name)[:2], twice)))
		cls.built["blu111", 0], cls.built["blu111", 1] = (BUILT["glb"], BUILT["points"]), BUILT["twice"]

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_the_same_inputs_build_the_same_bytes(self):
		for kind in sorted({kind for kind, _ in self.built}):
			for a, b in zip(self.built[kind, 0], self.built[kind, 1]):
				with self.subTest(kind, file=a.suffix):
					self.assertEqual(a.read_bytes(), b.read_bytes())

	def test_no_back_of_a_face_shows(self):
		# but down cracks too fine to see, for which pack.py draws a part on both
		# sides: beside the GBU-54's straps and seeker, along the edges of the
		# GBU-10's arms, and between the Paveway IV's cover and the slots
		# beside its tongue, where a line alone gets in and several never do
		def shown(case):
			(kind, hits), out = case, Path(self.folder.name) / f"{case[0]}-{case[1]}-seen.json"
			code = f"import sys; sys.path.insert(0, {str(HERE)!r}); import seen; seen.HITS = {hits}; seen.main()"
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", code, "--", *map(str, self.built[kind, 0]), str(out)], capture_output=True, text=True)
			self.assertEqual(run.returncode, 0, run.stdout[-2000:] + run.stderr[-2000:])
			return set(json.loads(out.read_text()))
		cases = {("blu111", 1): set(), ("gbu10", 1): {"fin"}, ("gbu10", 6): set(), ("gbu54", 1): {"body"}, ("paveway4", 1): {"body"}, ("paveway4", 6): set()}   # the lines that must reach a back, and the parts that may show theirs
		with ThreadPoolExecutor(3) as pool:
			for case, found in zip(cases, pool.map(shown, cases)):
				with self.subTest(case):
					self.assertLessEqual(found, cases[case])


def glb_parts(path):
	# the glTF's JSON, its binary chunk and a reader for an accessor
	b = Path(path).read_bytes()
	n = struct.unpack("<I", b[12:16])[0]
	j = json.loads(b[20 : 20 + n])
	base = 20 + n + 8

	def accessor(i):
		a = j["accessors"][i]
		v = j["bufferViews"][a["bufferView"]]
		kind, width = {5126: ("f", 4), 5123: ("H", 2), 5125: ("I", 4)}[a["componentType"]]
		k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
		start = base + v.get("byteOffset", 0) + a.get("byteOffset", 0)
		return np.frombuffer(b[start : start + a["count"] * k * width], dtype="<" + kind).reshape(a["count"], k)

	return j, b, base, accessor


def image(j, b, base, index):
	view = j["bufferViews"][j["images"][index]["bufferView"]]
	start = base + view.get("byteOffset", 0)
	return np.asarray(Image.open(io.BytesIO(b[start : start + view["byteLength"]])).convert("RGB"), float) / 255


class PaintTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		j, b, base, accessor = glb_parts(BUILT["glb"])
		cls.json = j
		colour = j["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["index"]
		cls.atlas = image(j, b, base, j["textures"][colour]["source"])   # the base colour's, whichever image the exporter writes first
		body = next(n for n in j["nodes"] if n.get("name") == "body")
		triangles, uvs = [], []
		for p in j["meshes"][body["mesh"]]["primitives"]:
			index = accessor(p["indices"]).ravel()
			triangles.append(accessor(p["attributes"]["POSITION"])[index].reshape(-1, 3, 3))
			uvs.append(accessor(p["attributes"]["TEXCOORD_0"])[index].reshape(-1, 3, 2))
		cls.triangles, cls.uvs = np.concatenate(triangles), np.concatenate(uvs)
		cls.centre = BUILT["document"]["frame"]["origin"]["station"]
		cls.paint = np.array(LAYOUT["finishes"]["paint"]) / 255

	def hit(self, origin, direction, last=True):
		# the atlas's colour where a ray (inches: station, right, up) meets the
		# body, its outermost crossing (last) or its first
		o = np.array([(self.centre - origin[0]) * INCH, origin[2] * INCH, origin[1] * INCH])
		d = np.array([-direction[0], direction[2], direction[1]], float)
		a, b, c = self.triangles[:, 0], self.triangles[:, 1], self.triangles[:, 2]
		e1, e2 = b - a, c - a
		p = np.cross(d, e2)
		det = np.einsum("ij,ij->i", e1, p)
		ok = np.abs(det) > 1e-12
		inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
		s = o - a
		u = np.einsum("ij,ij->i", s, p) * inv
		q = np.cross(s, e1)
		v = (q @ d) * inv
		t = np.einsum("ij,ij->i", e2, q) * inv
		hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)
		if not hit.any():
			raise AssertionError(f"no face along {direction} from {origin}")
		i = int(np.nonzero(hit)[0][np.argmax(t[hit]) if last else np.argmin(t[hit])])
		uv = (1 - u[i] - v[i]) * self.uvs[i, 0] + u[i] * self.uvs[i, 1] + v[i] * self.uvs[i, 2]
		size = self.atlas.shape[0]
		return self.atlas[min(size - 1, int(uv[1] * size)), min(size - 1, int(uv[0] * size))]

	def skin(self, station, roll):
		# the case's skin at (station, roll), by a ray out from the axis
		a = math.radians(roll)
		return self.hit((station, 0.0, 0.0), (0.0, math.sin(a), math.cos(a)))

	@staticmethod
	def yellow(colour):
		return (colour[0] + colour[1]) / 2 - colour[2] > 0.3

	def dark(self, colour):
		weights = [0.2126, 0.7152, 0.0722]
		return float(np.dot(colour, weights)) < 0.75 * float(np.dot(self.paint, weights))   # a faded stencil's ink

	def patch(self, stations, rolls):
		# the skin's colours over a patch: its specks and pits are the wear's, so no one texel tells its paint
		return [self.skin(s, r % 360) for s in np.linspace(*stations, 6) for r in np.linspace(*rolls, 6)]

	def test_one_atlas_one_surface_map_and_one_normal_map_for_every_material(self):
		self.assertEqual(len(self.json["images"]), 3)
		self.assertEqual(self.atlas.shape[:2], (LAYOUT["atlas"], LAYOUT["atlas"]))
		colours = {self.json["textures"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"] for m in self.json["materials"]}
		normals = {self.json["textures"][m["normalTexture"]["index"]]["source"] for m in self.json["materials"]}
		surfaces = {self.json["textures"][slot["index"]]["source"] for m in self.json["materials"] for slot in (m["pbrMetallicRoughness"]["metallicRoughnessTexture"], m["occlusionTexture"])}
		self.assertEqual([len(colours), len(surfaces), len(normals)], [1, 1, 1])
		self.assertEqual(len(colours | surfaces | normals), 3)
		self.assertEqual([self.json["images"][i]["mimeType"] for (i,) in (colours, surfaces, normals)], ["image/jpeg", "image/png", "image/jpeg"])   # the surface without loss

	def test_the_paint_passes_its_own_check(self):
		self.assertEqual([r["what"] for r in check.paint("blu111", BUILT["glb"]) if check.failed(r)], [])

	def test_the_bands_ring_the_nose(self):
		for band in LAYOUT["bands"]:
			s0, s1 = band["station"]
			edge = 0.15 * (s1 - s0)
			for roll in (0, 90, 180, 270):
				self.assertGreater(np.mean([self.yellow(c) for c in self.patch((s0 + edge, s1 - edge), (roll + 5, roll + 35))]), 0.9, f"band {s0}-{s1} at {roll + 20} deg")
		for station in (2.9, 6.8, 11.5, 20.0):
			for roll in (20, 110, 200, 290):
				self.assertFalse(any(self.yellow(c) for c in self.patch((station - 0.3, station + 0.3), (roll - 10, roll + 10))), f"{station} at {roll} deg, between the bands")

	def test_the_white_ring_ends_the_coat(self):
		front, back = LAYOUT["wear"]["ring"]
		light = lambda s0, s1: float(np.median([c.mean() for c in self.patch((s0, s1), (240, 300))]))
		ring = light(front + 0.2, back - 0.4)
		self.assertGreater(ring, 1.1 * light(front - 2.0, front - 0.5))
		self.assertGreater(ring, 1.1 * light(back + 0.7, back + 2.0))

	def test_the_sensors_collar_covers_the_nose_face(self):
		# looking aft from ahead of the nose, outside the radome's skirt, its
		# ribs, tabs and bosses: the collar's black front, no yellow face
		wide = value(SPEC["sensor"]["diameter"]) / 2
		recess = wide - LAYOUT["sensor"]["lobes"]["step"]
		# over a lobe beside each of three tabs, and in the rim's recess beside a boss
		for roll, off in ((14, wide - 0.08), (104, wide - 0.08), (256, wide - 0.08), (30, recess - 0.08)):
			a = math.radians(roll)
			colour = self.hit((-3.0, off * math.sin(a), off * math.cos(a)), (1.0, 0.0, 0.0), last=False)
			self.assertLess(float(np.max(colour)), 0.2, f"at {roll} deg: {colour}")

	def test_each_boss_wears_its_screws_head(self):
		# looking aft at a screw boss's front, midway up it: bare metal, darker than the radome round it
		sensor = LAYOUT["sensor"]
		middle = sensor["skirt"] + sensor["bosses"]["height"] / 2
		metal, cream = (np.array(LAYOUT["finishes"][name]) / 255 for name in ("metal", "sensor"))
		for roll in (45, 135, 225, 315):
			a = math.radians(roll)
			colour = np.asarray(self.hit((-3.0, middle * math.sin(a), middle * math.cos(a)), (1.0, 0.0, 0.0), last=False), float)
			self.assertLess(float(np.abs(colour - metal).max()), float(np.abs(colour - cream).max()), f"at {roll} deg: {colour}")

	def test_the_stencils_are_on_the_left_alone(self):
		marking = next(m for m in LAYOUT["stencils"] if m["text"][0].startswith("BLU-111"))
		(s0, s1), (a0, a1) = marking["station"], marking["arc"]
		grid = [(s, a) for s in np.linspace(s0 + 0.1, s1 - 0.1, 30) for a in np.linspace(a0 + 0.2, a1 - 0.2, 12)]
		# the arc runs up from each side's middle: the left's at roll 270, the right's at 90
		share = lambda middle, up: np.mean([self.dark(self.skin(s, (middle + up * math.degrees(a / CASE(s))) % 360)) for s, a in grid])
		self.assertGreater(share(270, 1), 0.12)    # the left: lettered
		self.assertLess(share(90, -1), 0.05)       # its mirror on the right: plain but for its specks

	def test_every_texel_a_fitting_reads_wears_its_own_finish(self):
		# the lugs, the switch's rings and its unit, their creases included:
		# each texel a lookup on one of their faces reads (the four round each
		# point, as bilinear filtering takes them) is the face's own finish,
		# never the coat's that fills the atlas between the islands: no such
		# texel is brighter than the finish by more than JPEG itself makes it,
		# saving the same atlas with those texels the finish's own colour
		j, b, base, accessor = glb_parts(BUILT["glb"])
		names = [m["name"] for m in j["materials"]]
		body = next(n for n in j["nodes"] if n.get("name") == "body")
		size = self.atlas.shape[0]
		reads, own = {}, self.atlas.copy()
		for p in j["meshes"][body["mesh"]]["primitives"]:
			name = names[p["material"]]
			if name not in ("metal", "red", "brass"):
				continue
			uv = accessor(p["attributes"]["TEXCOORD_0"])[accessor(p["indices"]).ravel()].reshape(-1, 3, 2) * size
			read = set()
			for a, b2, c in uv:
				n = int(np.ceil(max(np.linalg.norm(b2 - a), np.linalg.norm(c - a), np.linalg.norm(c - b2)) / 0.5)) + 1
				i, k = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
				keep = i + k <= n
				points = a + np.outer(i[keep] / n, b2 - a) + np.outer(k[keep] / n, c - a)
				corner = np.floor(points - 0.5).astype(int)
				for dx in (0, 1):
					for dy in (0, 1):
						read.update(zip(np.clip(corner[:, 1] + dy, 0, size - 1).tolist(), np.clip(corner[:, 0] + dx, 0, size - 1).tolist()))
			reads[name] = tuple(np.array(sorted(read)).T)
			own[reads[name]] = np.array(LAYOUT["finishes"][name]) / 255
		self.assertEqual(set(reads), {"metal", "red", "brass"})
		saved = io.BytesIO()
		Image.fromarray((own * 255 + 0.5).astype(np.uint8)).save(saved, "JPEG", quality=90, subsampling=0)   # as build.py saves it
		saved = np.asarray(Image.open(saved).convert("RGB"), float) / 255
		for name, at in reads.items():
			finish = np.array(LAYOUT["finishes"][name]) / 255
			self.assertLess(float((self.atlas[at] - finish).max()), float((saved[at] - finish).max()) + 0.03, name)

	def test_the_plain_coat_is_the_measured_coat(self):
		# along the top between the bands and the lugs, the atlas is the
		# measured coating under its light mottle, but where a speck or a stain lies
		top = np.array([self.skin(s, r) for s in np.linspace(14, 24, 20) for r in np.linspace(-35, 35, 8)])
		np.testing.assert_allclose(np.median(top, 0), self.paint, atol=0.05)
		self.assertLess(float(np.percentile(np.abs(top - np.median(top, 0)).max(-1), 80)), 0.08)


def changed(change):
	# A copy of the facts at a small atlas, changed in place by `change`
	facts = json.loads((HERE / "facts.json").read_text())
	facts["layout"]["blu111"]["atlas"]["value"] = 512
	if change:
		change(facts)
	return facts


class CacheTest(unittest.TestCase):
	# The atlas kept between builds (build.py --cache), at a 512 atlas: the
	# cache changes nothing about the model; a build whose parts, unwrap and
	# colours are unchanged takes its UVs and bakes from the cache and makes
	# the same model, byte for byte; a change to the paint alone bakes nothing
	# again; a change to anything the bakes come from bakes again. Each case
	# builds against its own copy of the cache the first build left
	@classmethod
	def setUpClass(cls):
		cls.plain = cls.make("plain", cache=False)
		cls.first = cls.make("first", cache=False, into=Path(BUILT["dir"].name) / "cache")

	@classmethod
	def make(cls, name, change=None, cache=True, edit=None, into=None):
		folder = Path(BUILT["dir"].name)
		if cache:
			into = folder / f"{name}-cache"
			shutil.copytree(folder / "cache", into)
		facts = folder / f"{name}-facts.json"
		facts.write_text(json.dumps(changed(change)))
		options = ["--facts", str(facts)] + (["--cache", str(into)] if into else [])
		script = None
		if edit:
			source = (HERE / "build.py").read_text()
			if source.count(edit[0]) != 1:
				raise RuntimeError(f"{name}: the line to change is not in build.py once")
			script = HERE / f".cache-{os.getpid()}-{name}.py"
			script.write_text(source.replace(*edit))
		try:
			glb, _, log = build(name, *options, script=script)
		finally:
			if script:
				script.unlink()
		return glb.read_bytes(), re.findall(r"^bakes blu111: (baked|from the cache)", log, re.M)

	def bakes(self, name, change=None, edit=None):
		_, said = self.make(name, change, edit=edit)
		self.assertEqual(said, ["baked"])

	def test_the_cache_changes_nothing(self):
		self.assertEqual(self.plain[1], ["baked"])
		self.assertEqual(self.first[1], ["baked"])
		self.assertEqual(self.first[0], self.plain[0])

	def test_an_unchanged_build_takes_the_bakes_from_the_cache(self):
		again, said = self.make("again")
		self.assertEqual(said, ["from the cache"])
		self.assertEqual(again, self.first[0])

	def test_the_paint_alone_bakes_nothing_again(self):
		# the nomenclature a tenth of an inch further aft (a band's ends are
		# the case's rings, so they are its shape)
		model, said = self.make("painted", lambda f: f["layout"]["blu111"]["stencils"]["value"][0]["station"].__setitem__(1, 41.0))
		self.assertEqual(said, ["from the cache"])
		self.assertNotEqual(model, self.first[0])

	def test_the_shape_bakes_again(self):
		# the case's widest knot out a twentieth of an inch
		self.bakes("shaped", lambda f: f["layout"]["blu111"]["profile"]["value"][27].__setitem__(1, 5.53))

	def test_a_colour_the_bakes_lay_bakes_again(self):
		self.bakes("coloured", lambda f: f["layout"]["blu111"]["finishes"]["value"].update(sensor=[190, 190, 170]))

	def test_the_atlas_size_bakes_again(self):
		self.bakes("sized", lambda f: f["layout"]["blu111"]["atlas"].update(value=640))

	def test_the_unwraps_pieces_bake_again(self):
		self.bakes("pieced", edit=("PIECE = 36.0\n", "PIECE = 30.0\n"))

	def test_the_rays_bake_again(self):
		self.bakes("rayed", edit=("SAMPLES = 32", "SAMPLES = 31"))

	def test_the_code_bakes_again(self):
		self.bakes("unwrapped", edit=("least * 1.1 / thin", "least * 1.11 / thin"))

	def test_the_atlass_layout_bakes_again(self):
		for name, edit in {"density": ('"fin": 0.55', '"fin": 0.5'), "lettered": ("LETTERED = 1.9\n", "LETTERED = 1.8\n"), "gap": ("GAP = 5\n", "GAP = 6\n"), "least": ("LEAST = 2.3\n", "LEAST = 2.4\n"), "margin": ("MARGIN = 8\n", "MARGIN = 7\n")}.items():
			with self.subTest(name):
				self.bakes(name, edit=edit)


if __name__ == "__main__":
	unittest.main()
