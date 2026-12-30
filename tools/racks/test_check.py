# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The checker against a rack made here to its facts, and with each of its
# sizes put wrong in turn; and what this folder shares with ../rockets.
#
# usage: python3 -I test_check.py
import ast, json, math, re, struct, sys, tempfile, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))

import check  # noqa: E402
from test_verify import guess_counts  # noqa: E402

INCH = 0.0254
UNIT = {k: v.get("value") for k, v in check.FACTS["layout"]["bru33"]["unit"].items() if isinstance(v, dict)}
PLUG = check.FACTS["layout"]["bru55"]["tail"]["cable"]["value"]["plug"]["mouth"]
MIDDLE, REACH = -UNIT["middle"], UNIT["arm"]["reach"]


def block(low, high):
	# A closed box between two corners, inches: (corners, faces)
	v = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])], float)
	return v, np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])


def wedge(low, high, foot, top):
	# a block between two corners, inches, `foot` either side of its middle
	# fore and aft at its bottom and `top` at its top
	v, f = block(low, high)
	middle = (low[0] + high[0]) / 2
	return np.stack([middle + np.sign(v[:, 0] - middle) * np.where(v[:, 1] == low[1], foot, top), v[:, 1], v[:, 2]], -1), f


def write(path, nodes):
	# A minimal glTF binary: nodes {name: [(corners in metres, faces)]}
	blob, views, accessors, meshes, out = bytearray(), [], [], [], []
	for name, pieces in nodes.items():
		primitives = []
		for v, f in pieces:
			for data, kind, count, width in ((np.asarray(v, np.float32), 5126, len(v), "VEC3"), (np.asarray(f, np.uint32).ravel(), 5125, f.size, "SCALAR")):
				views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes})
				blob.extend(data.tobytes())
				accessors.append({"bufferView": len(views) - 1, "componentType": kind, "count": int(count), "type": width})
			primitives.append({"attributes": {"POSITION": len(accessors) - 2}, "indices": len(accessors) - 1})
		meshes.append({"primitives": primitives})
		out.append({"name": name, "mesh": len(meshes) - 1})
	text = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(out)))}], "nodes": out, "meshes": meshes,
		"accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}).encode()
	text += b" " * (-len(text) % 4)
	total = 12 + 8 + len(text) + 8 + len(blob)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def rack(root, length=70.0, spacing=30.0, height=2.151, shoulder=1.03, flare=0.625, width=2.485, eye=1.14, crossbar=1.396, blade=0.685, cant=5.0, lean=5.0, corner=11.72, foot=5.74, hooks=14.0,
		lost=False, twice=False, slack=0.0, spread=1.0, stroke=1.0, balance=0.0, shift=0.0, plug=None, aside=0.0, **marks):
	# A "BRU-33A/A" about its centre of gravity: a slab for its strongback,
	# two lugs, two canted units of a housing, a plate, two hooks and two
	# brace arms' ends, out past all that is on the plate, and the sway braces'
	# pads. `lost` leaves a hook out, `twice` lays a second block in the
	# strongback level with its crown, `slack` stops the pads short,
	# `spread` stretches how far they slide for a store's width, `stroke` how
	# far the pistons draw up; `plug`, on a smart rack, how far aft of the aft
	# hook its cable's plugs stand, `aside` how far off the hooks' line
	crown, middle = 3.07, 0.5 + balance   # the crown over the origin, and the lugs' middle ahead of it
	put = lambda v: np.stack([v[:, 0] + middle, v[:, 1] + crown, v[:, 2]], -1) * INCH   # from midway between the lugs, on the crown
	pieces = [block((-length / 2, -4.0, -9.0), (length / 2, 0.0, 9.0))]
	if twice:
		pieces.append(block((-3.0, -1.0, 4.0), (3.0, 0.0, 6.0)))
	for sign in (-1, 1):
		at = sign * spacing / 2
		pieces.append(block((at - blade / 2, crossbar, -width / 2), (at + blade / 2, height, width / 2)))
		turn = height - shoulder   # each leg flares out to its foot below here
		for side in (-1, 1):
			near, far = min(side * eye / 2, side * width / 2), max(side * eye / 2, side * width / 2)
			pieces.append(wedge((at - blade / 2, turn, near), (at + blade / 2, crossbar, far), blade / 2 + 0.03, blade / 2))
			pieces.append(wedge((at - blade / 2, -0.3, near), (at + blade / 2, turn, far), blade / 2 + 0.03 + flare * (turn + 0.3), blade / 2 + 0.03))

	def on(side, v, d, p, tilt):
		# a unit's own place: v to the right as its plate is faced, d down it, p out
		turn = math.radians(tilt)
		return np.array([side * v, UNIT["corner"][1] - d * math.cos(turn) + p * math.sin(turn), side * (corner + d * math.sin(turn) + p * math.cos(turn))])

	def canted(side, low, high):
		v, f = block(low, high)
		return np.array([on(side, *q, cant) for q in v]), f[:, ::-1]   # d runs down: the faces turn round

	drop = lambda wide: wide / 2 - math.sqrt((wide / 2) ** 2 - REACH ** 2)
	nodes, joints, seats = {}, {}, {}
	for name, side in (("left", -1), ("right", 1)):
		half, deep = UNIT["half"], UNIT["deep"]
		pieces += [canted(side, (-half, 0, -UNIT["wide"]), (half, deep, -0.3)), canted(side, (-half, 0, -0.3), (half, foot, 0.0)), canted(side, (-9.0, 4.0, 0.0), (-8.0, 5.0, 0.8))]
		pieces += [canted(side, (v - 0.5, 6.0, -1.0), (v + 0.5, 6.8, 2.2)) for v in (-10.0, 10.0)]
		for toe in (1, -1):
			if not (lost and side > 0 and toe > 0):
				at = UNIT["hook"] - toe * hooks / 2
				pieces.append(canted(side, (min(at - toe * UNIT["finger"], at + toe * 1.3), deep, MIDDLE - 0.28), (max(at - toe * UNIT["finger"], at + toe * 1.3), UNIT["top"] - 0.65, MIDDLE + 0.28)))
		if plug:
			at = UNIT["hook"] - side * (7 + plug)
			pieces.append(canted(side, (at - 1.0, PLUG - 2.0, MIDDLE - 1.0 + aside), (at + 1.0, PLUG, MIDDLE + 1.0 + aside)))
		seat = UNIT["top"] + 0.15 - slack
		pads = [canted(side, (v - 0.4, seat - 0.3, MIDDLE + a * REACH - 0.1), (v + 0.4, seat, MIDDLE + a * REACH + 0.1)) for v in (-9.6, 10.6) for a in (-1, 1)]
		nodes[f"brace_{name}"] = [(put(v), f) for v, f in pads]
		down = on(side, 0, 1, 0, cant) - on(side, 0, 0, 0, cant)
		joints[f"brace_{name}"] = {"motion": "slide", "drive": f"braces.{name}", "axis": list(down), "keys": [[0, 0]] + [[w * INCH, (drop(w) - 0.15) * spread * INCH] for w in range(9, 19)]}
		nodes[f"piston_{name}"] = [(put(v), f) for v, f in (canted(side, (v - 0.5, 7.0, MIDDLE - 0.5), (v + 0.5, 8.25, MIDDLE + 0.5)) for v in (-10.0, 10.0))]
		joints[f"piston_{name}"] = {"motion": "slide", "drive": f"braces.{name}", "axis": list(down), "keys": [[0, 0], [9 * INCH, (UNIT["top"] - 8.25) * stroke * INCH]]}
		up = on(side, 0, 0, 0, lean) - on(side, 0, 1, 0, lean)
		seats[name] = {"top": list(put(on(side, UNIT["hook"], UNIT["top"], MIDDLE, 5.0)[None])[0]), "forward": [1, 0, 0], "up": list(up)}
	nodes["body"] = [(put(v) + (shift * INCH, 0, 0), f) for v, f in pieces]
	points = {"nose": [(length / 2 + middle) * INCH, 0, 0], "tail": [(middle - length / 2) * INCH, 0, 0], "gravity": [0, 0, 0], "mount": [middle * INCH, crown * INCH, 0],
		"lugs": [[(middle + sign * spacing / 2) * INCH, crown * INCH, 0] for sign in (1, -1)], "seats": seats}
	for name, amount in marks.items():
		place = points["lugs"][name == "aft"] if name in ("forward", "aft") else points["seats"][name]["top"] if name in ("left", "right") else points[name]
		place[0] += amount * INCH
	write(root / "m.glb", nodes)
	(root / "m.json").write_text(json.dumps({"joints": joints, "points": points}))
	return root / "m.glb", root / "m.json"


class CheckTest(unittest.TestCase):
	def setUp(self):
		self.folder = tempfile.TemporaryDirectory()
		self.addCleanup(self.folder.cleanup)

	def rows(self, kind="bru33", **changes):
		return check.measure(kind, *rack(Path(self.folder.name), **changes))

	def failing(self, kind="bru33", **changes):
		rows = self.rows(kind, **changes)
		self.assertEqual(check.unaccounted(kind, rows), [])
		return {r["what"] for r in rows if check.failed(r)}

	def test_a_true_rack_passes(self):
		self.assertEqual(self.failing(), set())

	# each size put wrong, and every row that must fail for it: no other may
	both = lambda text: {text.format("left"), text.format("right")}   # noqa: E731
	ends = lambda text: {text.format("forward"), text.format("aft")}   # noqa: E731
	CASES = (
		({"length": 70.2}, {"the nose's end to the tail's"}),
		({"spacing": 30.1}, {"the lugs' centres apart", "the origin aft of the forward lug"}),
		({"height": 2.24, "shoulder": 1.119}, ends("the {} lug's top over the crown") | ends("the {} lug's shoulder under its top")),
		({"height": 2.2, "shoulder": 1.079}, ends("the {} lug's top over the crown")),
		({"shoulder": 1.1}, ends("the {} lug's shoulder under its top")),
		({"flare": 0.75}, ends("the {} lug's flare from level")),
		({"width": 2.6}, ends("the {} lug across")),
		({"eye": 1.2}, ends("the {} lug's eye across")),
		({"crossbar": 1.45}, ends("the {} lug's crossbar over the crown")),
		({"blade": 0.75}, ends("the {} lug's bail across its crown")),
		({"cant": 5.5}, both("the {} unit's plate from upright, its foot outboard")),
		({"lean": 5.5}, both("the {} seat's lean, a store's lugs inboard")),
		({"corner": 12.3}, {"across the units' brace arms"}),
		({"foot": 7.0}, {"the lugs' tops to the plates' lowest point"}),
		({"hooks": 14.1}, both("the {} unit's hooks apart, each one's nose taken off")),
		({"lost": True}, {"the seats' hooks standing where a store's lugs come", "the right unit's hooks apart, each one's nose taken off"}),
		({"twice": True}, {"the faces lying on another, their area"}),
		({"slack": 0.31}, both("the {} pads closed on the smallest store stand round") | both("the {} pads closed on the largest store stand round")),
		({"spread": 0.6}, both("the {} pads closed on the smallest store stand round")),
		({"stroke": 0.9}, both("the {} pistons off the top of the smallest store") | both("the {} pistons off the top of the largest store")),
		({"balance": 0.1}, {"the origin aft of the forward lug"}),
		({"gravity": 0.1}, {"the points file's gravity on the origin"}),
		({"mount": 0.1}, {"the points file's mount on the crown between the lugs"}),
		({"forward": 0.1}, {"the points file's forward lug off its lug"}),
		({"aft": 0.1}, {"the points file's aft lug off its lug"}),
		({"nose": 0.1}, {"the points file's nose off its end"}),
		({"tail": 0.1}, {"the points file's tail off its end"}),
		({"left": 0.1}, {"the seats' stations about the unit's middle, either side"}),
	)

	def test_each_miss_fails_its_own_rows(self):
		reached = set()
		for changes, rows in self.CASES:
			with self.subTest(**changes):
				self.assertEqual(self.failing(**changes), rows)
			reached |= rows
		# and no row is left that none of them fails, but the mirror's, below
		self.assertEqual({r["what"] for r in self.rows()} - reached, {"the seats' places, a mirror of each other across"})

	def test_a_smart_racks_plugs_stand_over_a_stores_connector(self):
		aft, off = ({text.format(side) for side in ("left", "right")} for text in ("the {} plug aft of the aft hook", "the {} plug off the line of the hooks"))
		self.assertEqual(self.failing("bru55", plug=17.0), set())
		self.assertEqual(self.failing("bru55", plug=17.2), aft)
		self.assertEqual(self.failing("bru55", plug=17.0, aside=0.2), off)
		self.assertEqual(self.failing("bru55"), aft | off)   # none there measures nothing: a failure, not a pass
		self.assertEqual({r["what"] for r in self.rows()} & (aft | off), set())

	def test_a_rack_takes_its_bases_facts_under_its_own(self):
		table = {"plain": {"cant": 5, "tail": {"arm": 1, "harness": 2}, "at": [3.4], "about": "a"},
			"smart": {"base": "plain", "tail": {"harness": None, "plug": {"mouth": 6}}, "at": [3.4, -3.4]}, "next": {"base": "smart", "tail": {"plug": {"nut": 1}}}}
		self.assertIs(check.merged(table, "plain"), table["plain"])
		self.assertEqual(check.merged(table, "smart"), {"cant": 5, "tail": {"arm": 1, "plug": {"mouth": 6}}, "at": [3.4, -3.4], "about": "a"})
		self.assertEqual(check.merged(table, "next")["tail"], {"arm": 1, "plug": {"mouth": 6, "nut": 1}})
		self.assertEqual(table["plain"]["tail"], {"arm": 1, "harness": 2})
		# and one leaving out what its base lacks says so: a name mistyped
		with self.assertRaises(KeyError):
			check.merged({"plain": {}, "smart": {"base": "plain", "flange": None}}, "smart")

	def test_a_smart_rack_states_nothing_its_base_does(self):
		# a number of the base's written out again would part from it unseen
		def same(own, under, path):
			if isinstance(own, dict) and isinstance(under, dict):
				return [p for k in own if k in under and k != "uncertainty" for p in same(own[k], under[k], f"{path}.{k}")]
			return [path] if own == under and not isinstance(own, str) else []
		for table in (check.FACTS, check.FACTS["layout"]):
			self.assertEqual(same(table["bru55"], table["bru33"], ""), [])

	def test_seats_not_mirrored_fail(self):
		model, points = rack(Path(self.folder.name))
		document = json.loads(points.read_text())
		document["points"]["seats"]["left"]["top"][2] -= 0.1 * INCH
		points.write_text(json.dumps(document))
		self.assertIn("the seats' places, a mirror of each other across", {r["what"] for r in check.measure("bru33", model, points) if check.failed(r)})

	def test_a_rack_without_its_lugs_fails(self):
		# nothing standing over the crown measures nothing: a failure, not a pass
		self.assertIn("the lugs' centres apart", self.failing(height=0.9, crossbar=0.5))

	def test_every_fact_is_measured_or_exempt(self):
		rows = self.rows()
		check.FACTS["bru33"]["stroke"] = {"value": 6.4}
		try:
			self.assertEqual(check.unaccounted("bru33", rows), ["bru33.stroke"])
		finally:
			del check.FACTS["bru33"]["stroke"]

	def test_every_exemption_names_a_fact(self):
		self.assertEqual({f"bru33.{name}" for name in check.EXEMPT} - set(check.sizes("bru33")), set())

	def test_every_guess_is_in_the_ledger(self):
		# any facts.json text saying it guesses is in check.GUESSES with what
		# was guessed and why, and every entry there names a text that still
		# says it, with as many guesses as it holds
		counts = guess_counts(check.FACTS)
		self.assertEqual(counts, {path: count for path, (count, _) in check.GUESSES.items()})

	def test_every_source_is_in_the_manifest(self):
		# each source an entry names, and each photo its text does, is a
		# reference fetch.py can bring back
		text = (HERE / "facts.json").read_text()
		cited = set(re.findall(r'"source": "([^"]+)"', text)) - {"photo match", "layout"} | set(re.findall(r"\b(?:dvids|commons)\d+", text))
		self.assertGreater(len(cited), 10)
		self.assertEqual(cited - {r["id"] for r in json.loads((HERE / "references.json").read_text())["references"]}, set())

	def test_no_key_repeats(self):
		# the second of two keys alike shadows the first silently
		def once(pairs):
			keys = [k for k, _ in pairs]
			self.assertEqual(len(keys), len(set(keys)), [k for k in keys if keys.count(k) > 1])
			return dict(pairs)
		for name in ("facts.json", "references.json"):
			json.loads((HERE / name).read_text(), object_pairs_hook=once)


class SharedTest(unittest.TestCase):
	# What the scripts here share with ../rockets, whose tests hold it: the same
	# text in both, but where a name does another thing here
	OWN = {
		"build.py": {"atlas", "points", "main", "unwrap", "node", "lug", "exported"},
		"paint.py": {"places", "colour", "paint", "floors"},
		"check.py": {"measure", "unaccounted"},
	}

	def functions(self, path):
		text = path.read_text()
		return {n.name: ast.get_source_segment(text, n) for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)}

	def test_shared_functions_are_the_same(self):
		for name, own in self.OWN.items():
			here, there = self.functions(HERE / name), self.functions(HERE.parent / "rockets" / name)
			shared = set(here) & set(there) - own
			with self.subTest(name=name):
				self.assertGreater(len(shared), 5)
				self.assertEqual({f for f in shared if here[f] != there[f]}, set())


if __name__ == "__main__":
	unittest.main()
