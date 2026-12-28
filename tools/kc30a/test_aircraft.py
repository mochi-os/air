# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the aircraft as drafts, whole and with one thing broken at a time, and
# holds check.py to noticing each. Every variant is a copy of the build's own
# files with one edit, all taken from the files as they stood when the tests
# began, so nothing reads the real tree and an edit to it meanwhile changes nothing.
#
# usage: python3 -B test_aircraft.py (needs blender; heavy: about two minutes a build)
import contextlib, json, math, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402

FOLDER = Path(tempfile.mkdtemp(prefix="kc30a-", dir=sys.argv.pop(1) if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir() else None))

SOURCE = FOLDER / "source"
SOURCE.mkdir()
for pattern in ("*.py", "*.json", "*.txt"):
	for file in HERE.glob(pattern):
		shutil.copy(file, SOURCE)
for file in HERE.parent.glob("*.py"):   # the shared tools
	shutil.copy(file, FOLDER)


def build(name, edits=(), facts=None):
	# A draft of a copy of the build's files: edits [(file, old, new)], and
	# facts(document), which changes the facts in place
	folder = FOLDER / name
	shutil.copytree(SOURCE, folder / "kc30a")
	for file in FOLDER.glob("*.py"):
		shutil.copy(file, folder)
	for file, old, new in edits:
		text = (folder / "kc30a" / file).read_text()
		if text.count(old) != 1:
			raise AssertionError(f"{name}: the edit finds {text.count(old)} places in {file}")
		(folder / "kc30a" / file).write_text(text.replace(old, new))
	if facts:
		document = json.loads((folder / "kc30a" / "facts.json").read_text())
		facts(document)
		(folder / "kc30a" / "facts.json").write_text(json.dumps(document))
	out = [folder / "kc30a.glb", folder / "kc30a.json", folder / "features.json"]
	done = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(folder / "kc30a" / "build.py"), "--", *map(str, out), "--draft"], capture_output=True, text=True)
	if done.returncode:
		raise AssertionError(f"{name}: {done.stdout[-1500:]}{done.stderr[-1500:]}")
	return out


# What check.py spends its time in, and what each says when it is left out: that nothing is wrong
SLOW = {"gaps": lambda tris, own, *_: np.zeros(own.max() + 1, int), "insides": lambda *_: 0, "travel": lambda *_: None, "broken": lambda *_: None}


def failures(out, slow=tuple(SLOW)):
	# The rows that fail, measuring only what is asked for of the slow ones
	rows = []
	with contextlib.ExitStack() as left:
		for name in SLOW.keys() - set(slow):
			left.enter_context(mock.patch.object(check, name, SLOW[name]))
		check.aircraft(*out[:2], rows)
	if len(rows) < 50:
		raise AssertionError(f"only {len(rows)} rows measured")
	return {r["what"] for r in rows if check.failed(r)}


def caught(out, expected):
	# Those of the expected rows that no failing row begins with, the quick ones measured first and then each slow one until all are found.
	# Leaving one out can only lose a row that should fail, never make one
	found = set()
	for slow in ((), ("insides",), ("gaps",), ("travel",), ("gaps", "broken")):
		found |= failures(out, slow)
		missed = [each for each in expected if not any(what.startswith(each) for what in found)]
		if not missed:
			return [], found
	return missed, found


class LedgerTest(unittest.TestCase):
	def test_guesses(self):
		self.assertFalse(check.failed(check.ledger()))
		more = json.loads(json.dumps(check.FACTS))
		more["layout"]["gear"]["main"]["trimmer"]["where"] = "a guess"
		self.assertTrue(check.failed(check.ledger(more)))
		fewer = json.loads(json.dumps(check.FACTS))
		fewer["layout"]["tail"]["rudder"]["where"] = ""
		self.assertTrue(check.failed(check.ledger(fewer)))


class AircraftTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.whole = build("whole")

	@classmethod
	def tearDownClass(cls):
		shutil.rmtree(FOLDER)

	def broken(self, name, expected, **change):
		# expected: how the row that must fail begins, or, for faults that have
		# nothing to do with each other built together, one for each
		out = build(name, **change)
		self.addCleanup(shutil.rmtree, FOLDER / name)
		self.assertNotEqual(out[0].read_bytes() + out[1].read_bytes(), self.whole[0].read_bytes() + self.whole[1].read_bytes(), "the edit changed nothing")
		missed, found = caught(out, [expected] if isinstance(expected, str) else expected)
		self.assertEqual(missed, [], f"not among {found}")

	def test_true_build_passes_and_repeats(self):
		self.assertEqual(failures(self.whole), set())
		again = build("again")
		self.assertEqual([p.read_bytes() for p in self.whole], [p.read_bytes() for p in again])

	def test_engine_out(self):
		self.broken("engine", "engines' spacing", facts=lambda f: f["layout"]["engine"]["side"].update(value=9283))

	def test_plug(self):
		self.broken("plug", "engine's length", facts=lambda f: f["layout"]["engine"]["plug"].update(value=[[23800, 470], [24260, 455], [25190, 70], [25250, 55]]))

	def test_cowl_width(self):
		self.broken("cowl", "cowl's width", facts=lambda f: f["layout"]["engine"]["cowl"]["value"].update(wide=0.96))

	def test_cowl_depth(self):
		self.broken("depth", "cowl's depth", facts=lambda f: f["layout"]["engine"]["cowl"]["value"].update(bottom=[[s, r + 60] for s, r in f["layout"]["engine"]["cowl"]["value"]["bottom"]]))

	def test_fan(self):
		self.broken("fan", "left fan's blades", facts=lambda f: f["layout"]["engine"]["fan"]["value"].update(tip=[19600, 1222]))

	def test_inlet(self):
		self.broken("inlet", "left inlet's half width at 19495", facts=lambda f: f["layout"]["engine"]["inlet"]["value"].update(flange=[19495, 1175]))

	def test_pylon_crest(self):
		self.broken("crest", "pylon's crest", facts=lambda f: f["layout"]["engine"]["nose"]["value"].update(crest=[[s, z + (50 if 19700 < s < 23700 else 0)] for s, z in f["layout"]["engine"]["nose"]["value"]["crest"]]))

	def test_fin_top(self):
		self.broken("fin", "fin's top", facts=lambda f: f["layout"]["fin"]["drop"].update(value=[[45400, 0], [58900, 0]]))

	def test_tail_crown(self):
		self.broken("crown", "tail's crown", facts=lambda f: f["layout"]["crown"]["value"].update(line=[[s, z + (90 if s > 55300 else 0)] for s, z in f["layout"]["crown"]["value"]["line"]]))

	def test_fairing(self):
		# drawn in by 90 mm along its middle
		def slim(f):
			spec = f["layout"]["fillet"]["value"]
			spec["foot"] = [[s, half - 90 * (48000 < s < 52000)] for s, half in spec["foot"]]
		self.broken("fairing", "fin's fairing", facts=slim)

	def test_outlet(self):
		self.broken("outlet", "air outlet's peak", facts=lambda f: f["layout"]["exhaust"]["outlet"]["value"].update(proud=105))

	def test_wicks(self):
		self.broken("wicks", "static wicks", facts=lambda f: f["layout"]["fittings"]["wicks"]["value"]["wing"].pop())

	def test_pod_tilt(self):
		# the axis run through the dome's middle, which stands 172 mm over it
		self.broken("tilt", "left pod's dome, the height", facts=lambda f: f["layout"]["pod"]["tail"].update(value=[34784, 19528, -508]))

	def test_recess(self):
		self.broken("recess", "left pod's signal recess", facts=lambda f: f["layout"]["pod"]["signals"]["value"].update(fore=[71, 272], aft=[71, 272]))

	def test_pod_fairing(self):
		self.broken("overhang", "left pod fairing's end", facts=lambda f: f["layout"]["pod"]["fairing"]["value"].update(at=[1960, 6480]))

	def test_track_end(self):
		# its top run on level behind the trailing edge
		self.broken("level", "left flap track 4's end, how tall", facts=lambda f: f["layout"]["tracks"]["value"]["4"].update(half=280))

	def test_track_width(self):
		self.broken("broad", "left flap track 1's end, how wide", facts=lambda f: f["layout"]["tracks"]["value"].update(end=120))

	def test_track_keel(self):
		# the CAD airliner's own keel
		self.broken("keel", "left flap track 4's keel", facts=lambda f: f["layout"]["tracks"]["value"]["4"].update(keel=[[34600, -280]]))

	def test_pipe(self):
		self.broken("pipe", "left pipe behind", facts=lambda f: f["layout"]["fittings"]["pipe"]["value"].update(track=0))

	def test_trailing_height(self):
		# the edge's height as it was first worked out, from an assumed section
		self.broken("edge", "left trailing edge at 8600, its height", facts=lambda f: f["layout"]["wing"]["trailing"]["value"].update(height=[[3300, -1889], [5500, -1429], [8500, -946], [11500, -489], [14500, -88], [17500, 251], [20500, 581], [28839, 1378]]))

	def test_tail_bow(self):
		# a tailplane whose section is the same above and below
		self.broken("bow", ["left tailplane's edges over the middle of its section, 5000", "right tailplane's edges over the middle of its section, 8200"], facts=lambda f: f["layout"]["tailplane"]["section"]["value"].update(lift=0, bow=0))

	def test_trailing_plan(self):
		# the CAD airliner's own plan line
		self.broken("plan", "left trailing edge at 11500, its station", facts=lambda f: f["layout"]["wing"]["trailing"]["value"].update(aft=[[3300, 0], [15000, 0], [28839, 0]]))

	def section(self, name, expected, side, rows):
		def swap(f):
			value = f["layout"]["wing"]["section"]["value"]
			for to, weights in rows.items():
				value[side][to] = weights(value[side]) if callable(weights) else weights
		self.broken(name, expected, facts=swap)

	def test_under_inner(self):
		# the inner wing hollowed behind like the outer
		self.section("inner", "left wing's underside at 7690", "lower", {k: lambda rows: rows[5] for k in range(4)})

	def test_under_outer(self):
		# the outer wing full behind like the inner
		self.section("outer", "left wing's underside at 17880", "lower", {k: lambda rows: rows[1] for k in range(4, 8)})

	def test_nose(self):
		# the section that stood in for the wing's before: as deep behind the nose as it is over it
		self.section("nose", "left wing's nose from below at 5500", "lower", {k: [0.228, 0.074, 0.315, -0.053, 0.412, 0.049, -0.051, -0.299] for k in range(4)})

	def test_leading_plan(self):
		self.section("lead", "left leading edge at 11800, its station", "nose", {k: [140, 0] for k in range(2, 6)})

	def test_actuators(self):
		self.broken("actuator", "left aileron fairing at 24120", facts=lambda f: f["layout"]["fittings"]["aileron"]["value"].update(depth=[35, 5, 50]))

	def test_opening_wedge(self):
		self.broken("wedge", "left pod's skin and its tunnel's wall apart", edits=[("build.py", "np.concatenate([[ends[0]], a[first : last + 1], [ends[1]]]), np.concatenate([[0], np.arccos(cos[first : last + 1]), [0]])", "a[first : last + 1], np.arccos(cos[first : last + 1])")])

	def test_winglet_lean(self):
		self.broken("lean", "winglet tip's lean", facts=lambda f: f["layout"]["flex"]["lean"].update(value=0))

	def gap(self, name, expected, old, new, file="build.py"):
		self.broken(name, f"{expected}: gaps into its inside", edits=[(file, old, new)])

	def test_left_open(self):
		# one thing left open on each of these: a flap track's nose, a fan's blade roots, a pod's dome, the boom's ball, its tube's slot and
		# the mast's cheek, and an engine's nozzle that leads into its inside
		self.broken("open", [*(f"{n}: gaps into its inside" for n in ("wing_left", "fan_left", "pod_left", "boom_roll", "boom_tube", "boom_pitch")), "left engine's inside seen up its nozzles"], edits=[
			("build.py", 'cap(part, name + ".fore", rings[0], "skin", rings[1].mean(0))', "pass"),
			("build.py", "for t in (-0.03, *np.linspace(0, 1, 6)):", "for t in np.linspace(0, 1, 6):"),
			("build.py", "a = rolls(2 * columns)   # the skin's own columns, so that the two meet", "a = rolls(32)"),
			("boom.py", "((0, -1), (-1, 1)):   # its plate's edges", "():   # its plate's edges"),
			("boom.py", "((0, 1), (-1, -2)):   # the slot's walls", "():   # the slot's walls"),
			("boom.py", 'loft(part, "boom.cheek.edge"', 'False and loft(part, "boom.cheek.edge"'),
			("build.py", '(23800, 580, "dark"), (23800, 470, None)]', '(23800, 580, None)]'),
		])

	def test_lamp_ends(self):
		self.gap("strips", "body", '(".fore", 0), (".aft", -1)):\n\t\tcap(part, name + end', '(".fore", 0),):\n\t\tcap(part, name + end')

	def test_camera_back(self):
		self.gap("camera", "body", 'if ahead == 0:   # its back', 'if False:   # its back')

	def test_pylon_front(self):
		self.broken("front", "left pod's pylon, how far its front", edits=[("build.py", "u + 5 + 60 * (1 - shape.ease(x, 0.05, 0.4))", "np.full(x.shape, u + 5.0)")])

	def test_strip_end(self):
		self.broken("end", "the fin fairing's end, closed", edits=[("build.py", 'cap(part, f"fillet.{side}.aft", np.vstack([metres([aft, 0, high]), rows[-1][1:], metres([aft, 0, row[-1, 1]])]), "skin", rows[-2].mean(0))', "pass")])

	def test_pod_shoulder(self):
		self.broken("shoulder", "left pod's skin, where it begins", edits=[("build.py", "(shoulder / 1400) ** (1 / 1.3)", "0.101")])

	def test_vision_front(self):
		self.gap("vision", "body", " if s > line[0, 0] else skin + 10))   # its front starts inside the skin", "))")

	def test_housing_edges(self):
		self.gap("housing", "body", "for q in (row[0], row[-1]):   # its edges", "for q in ():   # its edges")

	def test_cheek_eye(self):
		self.broken("cheekeye", "boom_pitch: gaps into its inside, the boom lowered", edits=[("boom.py", "for k in (0, -1):\n\t\tloft(part, f\"boom.cheek.eye", "for k in ():\n\t\tloft(part, f\"boom.cheek.eye")])

	def test_pod_lip(self):
		self.broken("lip", "left pod's tunnel wall below its skin", edits=[("build.py", "[fore, aft, *lips]", "[fore, aft, lips[0], lips[-1]]")])

	def test_boom_pivot(self):
		# the pivot moved alone: the root sweeps through its housing
		self.broken("pivot", "boom through", facts=lambda f: f["layout"]["boom"]["pivot"].update(value=[f["layout"]["boom"]["pivot"]["value"][0], 0, f["layout"]["boom"]["pivot"]["value"][2] + 120]))

	def test_boom_travel(self):
		self.broken("travel", "boom's lowest", facts=lambda f: f["layout"]["boom"]["limits"]["value"].update(pitch=[0, 0.83]))

	def test_boom_hollow(self):
		self.broken("hollow", "boom through its housing, lowered 0.96", facts=lambda f: f["layout"]["boom"]["rim"]["value"].update(hollow=5))

	def test_belly(self):
		self.broken("belly", "boom through the belly", facts=lambda f: f["layout"]["keel"].update(value=[[s, -90 if 49400 < s < 56400 else 0] for s, _ in f["layout"]["keel"]["value"]]))

	def test_roll_sign(self):
		self.broken("roll", "boom.roll swings", edits=[("build.py", '"axis": [-1.0, 0.0, 0.0], "drive": "boom.roll"', '"axis": [1.0, 0.0, 0.0], "drive": "boom.roll"')])

	def test_tube(self):
		self.broken("tube", "tube through the mast", facts=lambda f: f["layout"]["boom"]["tube"]["value"].update(half=175))

	def test_cable(self):
		self.broken("cable", "cable short", facts=lambda f: f["layout"]["boom"]["cable"]["value"].update(length=3000))

	def test_surfaces_short(self):
		# each stops well short of its travel, or goes the wrong way out
		def short(f):
			spec = f["layout"]["surfaces"]
			spec["flaps"]["value"]["outer"].update(drop=399, aft=-100)
			spec["slats"]["value"]["inner"].update(forward=200)
			spec["slats"]["value"]["outer"].update(forward=60)
			spec["spoilers"]["value"].update(turn=[35, 30])
			f["layout"]["engine"]["reverser"]["value"].update(stroke=400)
		self.broken("short", ["flaps out: the outer flap's outer end", "outer flap through the wing", "slats go forward", "outer slats through the wing", "spoilers up: at 13250", "a reverser's sleeve slides aft"], facts=short)

	def test_surface_signs(self):
		self.broken("signs", ["flap lowers", "aileron.left, positive", "aileron.right, positive", "spoiler.left raises", "spoilers through the wing's skin", "elevator, positive", "trim, negative", "rudder, positive"], edits=[
			("surfaces.py", 'number(-m * np.array(heading(move.way * mirror)))', 'number(m * np.array(heading(move.way * mirror)))'),
			("tail.py", '"axis": [0.0, 0.0, 1.0], "drive": "trim"', '"axis": [0.0, 0.0, -1.0], "drive": "trim"'),
			("tail.py", 'number(-m * np.array(heading(move["elevator"].way * mirror)))', 'number(m * np.array(heading(move["elevator"].way * mirror)))'),
			("tail.py", 'number(-np.array(heading(move["rudder"].way)))', 'number(np.array(heading(move["rudder"].way)))'),
		])

	def test_tail_clearance(self):
		def tight(f):
			f["layout"]["tail"]["elevator"]["value"].update(inner=-60)
			f["layout"]["tail"]["rudder"]["value"].update(foot=[-60, -90])
		self.broken("tight", ["elevator through the tail", "rudder through the fairing under it, turned a little"], facts=tight)

	def test_surfaces_stiff(self):
		# what hangs on the wing bends as far again as its joint has carried it
		self.broken("stiff", [f"{name}_left stays on the wing" for name in ("slat_inner", "slat_outer", "flap_inner", "flap_outer", "aileron_inner", "aileron_outer", "spoiler_inner", "spoiler_outer", "flap_track_1", "flap_track_4")], edits=[("build.py", 'return surfaces.turned(p - turned(entry["direction"]) * slide * 1000, turned(entry["axis"]), angle)', "return p")])

	def test_wheels(self):
		def moved(f):
			spec = f["layout"]["gear"]
			spec["nose"]["hub"]["value"]["hanging"][0] += 150
			spec["main"]["pivot"]["value"]["hanging"][1] += 60
			spec["main"]["wheels"]["value"].update(radius=680, cap=spec["main"]["wheels"]["value"]["cap"] + 40)
		self.broken("wheels", ["wheelbase", "nose wheels' station", "main legs' track", "gear_left_wheels_fore: tyres' radius", "gear_left_wheels_fore: how far a hub cap's face"], facts=moved)

	def test_stance(self):
		self.broken("stance", ["nose down, parked", "tyres off one level ground"], facts=lambda f: f["layout"]["gear"]["main"]["closure"]["value"].update(static=350))

	def test_axle(self):
		self.broken("axle", "gear_left_bogie: hangs where", edits=[("build.py", '{"axle": exported(at), "radius"', '{"axle": exported(np.array(at, float) + [0, 0, 50]), "radius"')])


	def test_band_crossed(self):
		# a door's edge band left folded over at its tight corners
		with self.assertRaisesRegex(AssertionError, "crosses itself"):
			build("band", edits=[("cuts.py", "inner[other] = inner[corner] + way", "inner[other] = inner[other] + 0 * way")])

	def test_pylon_end(self):
		self.broken("tail", "outer flap through the pylon", edits=[("build.py", "if s > 29300:", "if s > 99999:")])

	def test_skin_beside_door(self):
		# the bay's line begun early, a sliver of skin gone at either end of the belly door's top
		self.broken("beside", "body: gaps into its inside", edits=[("bays.py", "for end in (top[0], top[-1]) for step in (-1, 1)", "for end in () for step in ()")])

	def test_breaks_open(self):
		# what stays, then what goes, left without the faces that close its break
		for name, side, expected in (("stays", "[1:]", ["wing_left: gaps into its inside, left standing", "body: gaps into its inside, left standing", "tailplane: gaps into its inside, left standing", "boom_pitch: gaps into its inside, left standing", "engine_right: gaps into its inside, shot away", "fin: faces that close its break"]),
				("goes", "[:1]", ["wing_outer_right: gaps into its inside, shot away", "fin: gaps into its inside, shot away", "tailplane_left: gaps into its inside, shot away", "boom_mast: gaps into its inside, shot away", "engine_mount_left: gaps into its inside, left standing"])):
			with self.subTest(name):
				self.broken(name, expected, edits=[("torn.py", "for side, to in enumerate((part, other)):", f"for side, to in list(enumerate((part, other))){side}:")])

	def test_breaks_hold(self):
		# a pod and the rudder that stay where they were as the wing and the fin go, and a flap's outer half that never moves
		self.broken("hold", ["left shot away: how far past its break anything stays", "fin shot away: how far past its break anything stays", "flap_tip_left parted from flap_outer_left"], edits=[
			("torn.py", '"flex_flap_track_4", "flex_pod")', '"flex_flap_track_4")'), ("torn.py", 'under("rudder", "fin")', "pass"),
			("torn.py", 'rig[f"{tip}_{side}"] = (*rig[f"{whole}_{side}"][:2], f"flex_{tip}_{side}")', 'rig[f"{tip}_{side}"] = (None if tip == "flap_tip" else rig[f"{whole}_{side}"][0], rig[f"{whole}_{side}"][1], f"flex_{tip}_{side}")')])

	def test_lamps(self):
		self.broken("lamps", "lights off", edits=[("build.py", "crest(sum(red[:2]) / 2, 0, -1) - 10)", "float(shape.KEEL(sum(red[:2]) / 2)) - 10)")])


class HoleTest(unittest.TestCase):
	# The search for holes on shapes made here: a disc of slivers round one
	# middle, as a cap is, over a wall seen from behind
	def seen(self, covered):
		turn = np.radians(np.arange(0, 360, 3.75))
		rim = np.stack([np.zeros(96), 0.21 * np.cos(turn), 0.21 * np.sin(turn)], -1)
		disc = np.stack([np.roll(rim, -1, 0), rim, np.zeros((96, 3))], 1)
		a, b, c, d = np.array([[2, -0.1, -0.1], [2, 0.1, -0.1], [2, 0.1, 0.1], [2, -0.1, 0.1]])
		return check.insides(np.concatenate([disc if covered else disc[:0], [[a, b, c], [a, c, d]]]), 0.017, 0.03, [(180, 0)])

	def test_disc_covers(self):
		self.assertEqual(self.seen(True), 0)

	def test_wall_uncovered(self):
		self.assertGreater(self.seen(False), 50)


if __name__ == "__main__":
	unittest.main()
