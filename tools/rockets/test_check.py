# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The checker against rockets and pods made here to its facts, and with each
# of their sizes put wrong in turn.
#
# usage: python3 -I test_check.py
import io, json, math, re, struct, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))

import check  # noqa: E402
import layout as plan  # noqa: E402
import model as verify  # noqa: E402
from test_verify import guess_counts  # noqa: E402

INCH = 0.0254


def turned(path, centre=(0.0, 0.0), sides=64):
	# A surface of revolution about a line along x at `centre` (up, right):
	# its path's (x, radius), inches, left open at its ends
	v = [(x * INCH, (centre[0] + r * math.cos(2 * math.pi * k / sides)) * INCH, (centre[1] + r * math.sin(2 * math.pi * k / sides)) * INCH) for x, r in path for k in range(sides)]
	f = []
	for i in range(len(path) - 1):
		for k in range(sides):
			a, b, c, d = i * sides + k, i * sides + (k + 1) % sides, (i + 1) * sides + (k + 1) % sides, (i + 1) * sides + k
			f += [(a, b, c), (a, c, d)]
	return np.array(v), np.array(f)


def disc(x, radius, centre, sides=32):
	v, _ = turned([(x, 0.0), (x, radius)], centre, sides)
	return v, np.array([(k, sides + k, sides + (k + 1) % sides) for k in range(sides)])


def block(x0, x1, y0, y1, z0, z1):
	# A closed box, inches: (vertices in metres, faces)
	v = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float) * INCH
	return v, np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])


def write(path, nodes):
	# A minimal glTF binary: nodes {name: (translation in metres, [(vertices, faces)])}
	blob, views, accessors, meshes, out = bytearray(), [], [], [], []
	for name, (place, pieces) in nodes.items():
		primitives = []
		for v, f in pieces:
			for data, kind, count, width in ((np.asarray(v, np.float32), 5126, len(v), "VEC3"), (np.asarray(f, np.uint32).ravel(), 5125, f.size, "SCALAR")):
				views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes})
				blob.extend(data.tobytes())
				accessors.append({"bufferView": len(views) - 1, "componentType": kind, "count": int(count), "type": width})
			primitives.append({"attributes": {"POSITION": len(accessors) - 2}, "indices": len(accessors) - 1})
		meshes.append({"primitives": primitives})
		out.append({"name": name, "mesh": len(meshes) - 1, "translation": [float(c) for c in place]})
	text = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(out)))}], "nodes": out, "meshes": meshes,
		"accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}).encode()
	text += b" " * (-len(text) % 4)
	total = 12 + 8 + len(text) + 8 + len(blob)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def saved(root, nodes, joints, points):
	write(root / "m.glb", nodes)
	(root / "m.json").write_text(json.dumps({"joints": joints, "points": points}))
	return root / "m.glb", root / "m.json"


# Each rocket's true sizes, inches: `fins` their stations, then their hinges'
# and their open tips' places off the axis, `wings` how many and how far across
# open; and each pod's, with its tubes' places (up, right), what it weighs, lb,
# empty and a round, and where the other rockets it takes stand
ROCKETS = {
	"hydra70": {"fuze": 3.103, "thick": 0.875, "warhead": 10.2, "motor": 41.7, "wide": 1.375, "count": 3, "ahead": 29.96, "swing": 148, "fins": (50.6, 53.5, 1.26, 3.397)},
	"apkws": {"fuze": 3.103, "thick": 0.875, "warhead": 10.2, "section": 18.5, "motor": 41.7, "wide": 1.375, "count": 3, "ahead": 41.39, "swing": 148, "fins": (69.1, 72.0, 1.26, 3.397), "wings": 4, "span": 9.55},
	"zuni": {"fuze": 2.07, "thick": 1.33, "warhead": 16.1, "motor": 76.31, "wide": 2.56, "count": 4, "ahead": 53.5, "swing": 132, "fins": (87.36, 94.2, 2.21, 5.242)},
}
PODS = {
	"lau61": {"length": 59.8, "skin": 8.0, "count": 19, "bore": 1.415, "seat": 0.5, "middle": 23.35, "faces": (0.7, 58.64), "empty": 29.7, "weights": (155, 22.95),
		"centres": [((2 - i) * 3.013 * math.sqrt(3) / 2, ((n - 1) / 2 - k) * 3.013) for i, n in enumerate((3, 4, 5, 4, 3)) for k in range(n)], "round": "hydra70"},
	"lau131": {"length": 71.1, "skin": 5.0615, "count": 7, "bore": 1.415, "seat": 12.0, "middle": 30.7, "faces": (0.7, 70.19), "empty": 35.3, "weights": (78, 22.95),
		"centres": [((1 - i) * 3.013 * math.sqrt(3) / 2, ((n - 1) / 2 - k) * 3.013) for i, n in enumerate((2, 3, 2)) for k in range(n)], "round": "hydra70", "loads": {"apkws": -6.5}},
	"lau68": {"length": 71.1, "skin": 5.0625, "count": 7, "bore": 1.415, "seat": -6.5, "middle": 30.7, "faces": (0.7, 70.19), "empty": 35.3, "weights": (92, 32.8),
		"centres": [((1 - i) * 3.013 * math.sqrt(3) / 2, ((n - 1) / 2 - k) * 3.013) for i, n in enumerate((2, 3, 2)) for k in range(n)], "round": "apkws"},
	"lau10": {"length": 94.92, "skin": 6.95, "count": 4, "bore": 2.59, "seat": -13.8, "middle": 34.92, "faces": (0.8, 93.9), "empty": 47.0, "weights": (113, 125.2),
		"centres": [(up, right) for up in (2.8, -2.8) for right in (2.8, -2.8)], "round": "zuni"},
}


def balance_of(kind):
	# how far behind its fuze's tip a rocket's centre of gravity lies
	true = ROCKETS[kind]
	return true["fuze"] + true["warhead"] + true.get("section", 0) + true["motor"] - true["ahead"]


def rocket(root, kind="hydra70", turn=1.0, balance=0.0, deep=0.0, **changes):
	# A rocket about its centre of gravity: its body, `count` fins that lie
	# along their chords folded and turn `turn` of the way to standing out, and
	# its wings, folded along inside it (`deep` out from there)
	true = {**ROCKETS[kind], **{k: v for k, v in changes.items() if k in ROCKETS[kind]}}
	fuze, thick, wide, count = (true[k] for k in ("fuze", "thick", "wide", "count"))
	shoulder = fuze + true["warhead"]
	neck = shoulder + true.get("section", 0)
	tail = neck + true["motor"]
	x = lambda station: tail - true["ahead"] + balance - station
	path = [(0, 0.2), (0.78, thick), (fuze, thick), (fuze, 0.955), (fuze + 4.6, wide), (shoulder - 0.03, wide), (shoulder, 1.335), (neck + 2.6, 1.335), (neck + 2.7, wide), (tail - 5, wide), (tail - 5, 1.19), (tail, 1.33)]
	if "section" in true:
		path[7:7] = [(shoulder + 0.03, wide), (neck - 0.03, wide), (neck, 1.335)]
	if kind == "zuni":
		path = [(0, 0.55), (0.84, 0.6), (fuze, thick), (fuze, 1.38), (fuze + 9.4, 2.5), (shoulder - 0.03, 2.5), (shoulder, 2.47), (shoulder + 0.03, wide), (tail - 7.2, wide), (tail - 7.2, 1.83), (tail - 0.25, 1.83), (tail - 0.25, wide), (tail, wide - 0.04)]
	nodes, joints = {"body": ((0, 0, 0), [turned([(x(s), r) for s, r in path])])}, {}
	fore, aft, off, tip = true["fins"]
	swing = math.radians(true["swing"])
	for k in range(count):
		v, f = block(x(aft), x(fore), 0.0, tip - off, -0.02, 0.02)   # standing out from its hinge, straight up
		around = lambda angle: np.asarray(verify.rotation(np.array([1.0, 0, 0]), angle))[:3, :3]
		bearing = around(2 * math.pi * k / ROCKETS[kind]["count"])
		hinge = bearing @ np.array([0.0, off * INCH, 0.0])
		nodes[f"fin_{k + 1}"] = (hinge, [((bearing @ around(swing) @ v.T).T, f)])
		joints[f"fin_{k + 1}"] = {"motion": "rotate", "drive": "open", "axis": [1, 0, 0], "keys": [[0, 0], [1, -swing * turn]]}
	for k in range(true.get("wings", 0)):
		# a plate 8 in long about a pin at its forward end, half its depth in
		roll, middle, high = math.radians(45 + 360 * k / ROCKETS[kind]["wings"]), 0.75 + deep, 0.45
		v, f = block(-8.0, 0.0, -high, high, -0.05, 0.05)
		bearing = np.asarray(verify.rotation(np.array([1.0, 0, 0]), roll))[:3, :3]
		nodes[f"wing_{k + 1}"] = (bearing @ np.array([x(shoulder + 2) , middle, 0.0]) * INCH, [((bearing @ v.T).T, f)])
		out = math.asin((true["span"] / 2 - middle) / math.hypot(8.0, high)) - math.atan2(high, 8.0)
		joints[f"wing_{k + 1}"] = {"motion": "rotate", "drive": "open", "axis": [0, math.sin(roll), -math.cos(roll)], "keys": [[0, 0], [1, out]]}
	points = {"nose": [x(0) * INCH, 0, 0], "tail": [x(tail) * INCH, 0, 0], "gravity": [0, 0, 0], "mount": [0, 0, 0]}
	for name in set(points) & set(changes):
		points[name] = [points[name][0] + changes[name] * INCH, 0, 0]
	return saved(root, nodes, joints, points)


def pod(root, kind="lau61", spacing=14.0, height=1.596, width=1.74, eye=0.72, crossbar=1.0, blade=0.422, short=False, capped=False, aside=0.0, lost=False, balance=0.0, stands=0.0, **changes):
	# A pod about its loaded centre of gravity: its skin, its tubes right
	# through it (`short` ends one before the aft bulkhead, `capped` closes
	# one), two lugs, and a place for each tube's rocket, whichever it takes
	# (`stands` moves the others')
	true = {**PODS[kind], **{k: v for k, v in changes.items() if k in ("length", "skin", "count", "bore", "seat")}}
	length, skin, middle, centres, (fore, aft) = (true[k] for k in ("length", "skin", "middle", "centres", "faces"))
	behind, (bare, load), chosen = balance_of(true["round"]), true["weights"], len(centres) // 3
	loaded = (bare * true["empty"] + len(centres) * load * (PODS[kind]["seat"] + behind)) / (bare + len(centres) * load)
	x = lambda station: loaded + balance - station
	pieces = [turned([(x(0), skin - 0.2), (x(1.5), skin - 0.2), (x(1.5), skin), (x(length - 1.5), skin), (x(length - 1.5), skin - 0.2), (x(length), skin - 0.2)])]
	for sign in (-1, 1):
		at = x(middle + sign * spacing / 2)
		pieces.append(block(at - blade / 2, at + blade / 2, skin + crossbar, skin + height, -width / 2, width / 2))
		pieces += [block(at - blade / 2, at + blade / 2, skin - 0.3, skin + crossbar, *sorted((side * eye / 2, side * width / 2))) for side in (-1, 1)]
	for i, centre in enumerate(centres[:true["count"]]):
		pieces.append(turned([(x(fore), true["bore"]), (x(50.0 if short and i == chosen else aft), true["bore"])], centre, 32))
		if capped and i == chosen:
			pieces.append(disc(x(20.0), true["bore"], centre))
	seated = lambda tip, reach: [{"number": len(centres) if lost and i == 0 else i + 1, "place": [(x(tip) - reach) * INCH, (up + (aside if i == chosen else 0)) * INCH, right * INCH]} for i, (up, right) in enumerate(centres)]
	points = {"nose": [x(0) * INCH, 0, 0], "tail": [x(length) * INCH, 0, 0], "gravity": [0, 0, 0], "empty": [x(true["empty"]) * INCH, 0, 0], "mount": [x(middle) * INCH, skin * INCH, 0],
		"lugs": [[x(middle + sign * spacing / 2) * INCH, skin * INCH, 0] for sign in (-1, 1)], "tubes": seated(true["seat"], behind)}
	if "loads" in true:
		points["loads"] = {other: {"tubes": seated(tip + stands, balance_of(other))} for other, tip in true["loads"].items()}
	for name, amount in changes.items():
		if name in ("forward", "aft"):
			points["lugs"][name == "aft"][0] += amount * INCH
		elif name in points:
			points[name][0] += amount * INCH
	return saved(root, {"body": ((0, 0, 0), pieces)}, {}, points)


def made(root, kind, **changes):
	return (rocket if kind in ROCKETS else pod)(Path(root), kind, **changes)


class CheckTest(unittest.TestCase):
	def setUp(self):
		self.folder = tempfile.TemporaryDirectory()
		self.addCleanup(self.folder.cleanup)

	def failing(self, kind, **changes):
		rows = check.measure(kind, *made(self.folder.name, kind, **changes))
		self.assertEqual(check.unaccounted(kind, rows), [])
		return {r["what"] for r in rows if check.failed(r)}

	def test_true_rockets_and_pods_pass(self):
		self.assertEqual({*ROCKETS, *PODS}, set(check.FACTS["layout"]))
		for kind in (*ROCKETS, *PODS):
			with self.subTest(kind=kind):
				self.assertEqual(self.failing(kind), set())

	# each size put wrong, and every row that must fail for it: no other may
	HYDRA = (
		({"fuze": 3.2, "motor": 41.603}, {"the fuze's tip to the warhead's front", "the warhead's shoulder to the nozzle's end"}),
		({"thick": 0.905}, {"the fuze across"}),
		({"warhead": 10.3, "motor": 41.6}, {"the warhead's front to its shoulder", "the warhead's shoulder to the nozzle's end"}),
		({"motor": 42.0}, {"the fuze's tip to the nozzle's end", "the warhead's shoulder to the nozzle's end"}),
		({"wide": 1.41}, {"the widest, fins folded and taped"}),
		({"count": 2}, {"the fins standing out, open"}),
	)
	APKWS = (
		({"fuze": 3.2, "motor": 41.603}, {"the fuze's tip to the warhead's front", "the section's end to the nozzle's end"}),
		({"thick": 0.905}, {"the fuze across"}),
		({"warhead": 10.3, "motor": 41.6}, {"the warhead's front to its shoulder", "the section's end to the nozzle's end"}),
		({"section": 18.6, "motor": 41.6}, {"the warhead's shoulder to the motor's head", "the section's end to the nozzle's end"}),
		({"motor": 41.0}, {"the fuze's tip to the nozzle's end", "the section's end to the nozzle's end"}),
		({"wide": 1.41}, {"the widest, fins folded and taped"}),
		({"count": 2}, {"the fins standing out, open"}),
		({"wings": 3}, {"the wings standing out, open"}),
		({"span": 9.7}, {"the open wings, tip to tip"}),
		({"deep": 0.15}, {"the folded wings' reach inside the skin"}),
	)
	ZUNI = (
		({"fuze": 2.17, "motor": 76.21}, {"the fuze's tip to the warhead's front", "the warhead's shoulder to the nozzle's end"}),
		({"warhead": 16.2, "motor": 76.21}, {"the warhead's front to its shoulder", "the warhead's shoulder to the nozzle's end"}),
		({"motor": 76.51}, {"the fuze's tip to the nozzle's end", "the warhead's shoulder to the nozzle's end"}),
		({"wide": 2.58}, {"the widest, fins folded and taped"}),
		({"count": 3}, {"the fins standing out, open"}),
	)
	ROCKET = (
		({"turn": 0.8}, {"the open fins' tips off the axis"}),
		({"turn": -1.0}, {"the open fins' tips off the axis"}),
		({"balance": 0.1}, {"the origin ahead of the nozzle's end"}),
		({"nose": 0.1}, {"the points file's nose on the fuze's tip"}),
		({"tail": 0.1}, {"the points file's tail on the nozzle's end"}),
		({"gravity": 0.1}, {"the points file's gravity on the origin"}),
		({"mount": 0.1}, {"the points file's mount on the origin"}),
	)
	LAU61 = (
		({"length": 60.0}, {"the front ring's face to the aft ring's"}),
		({"skin": 8.05}, {"the pod across its bare skin"}),
		({"bore": 1.38}, {"the narrowest bore across"}),
		({"capped": True}, {"the tubes closed anywhere ahead of their contacts"}),
		({"seat": 0.6}, {"the loaded rockets' tips aft of the front face, the least", "the loaded rockets' tips aft of the front face, the most"}),
	)
	LAU131 = (
		({"length": 71.3}, {"the front ring's face to the aft ring's"}),
		({"skin": 5.11}, {"the pod across its bare skin"}),
		({"bore": 1.38}, {"the narrowest bore across"}),
		({"capped": True}, {"the tubes closed anywhere ahead of their contacts"}),
		({"seat": 12.1}, {"the loaded rockets' tips aft of the front face, the least", "the loaded rockets' tips aft of the front face, the most"}),
	)
	LOADS = (({"stands": 0.1}, {"each apkws's place off its tube's and its tip's, the most"}),)   # one that takes another rocket too
	LAU10 = (
		({"length": 95.1}, {"the front ring's face to the aft ring's"}),
		({"skin": 7.0}, {"the pod across its bare skin"}),
		({"bore": 2.55}, {"the narrowest bore across"}),
		({"capped": True}, {"the tubes closed anywhere"}),
		({"seat": -13.7}, {"the loaded rockets' tips aft of the front face, the least", "the loaded rockets' tips aft of the front face, the most"}),
	)
	POD = (
		({"spacing": 14.1}, {"the lugs' centres apart"}),
		({"height": 1.65}, {"the forward lug's top over the skin", "the aft lug's top over the skin"}),
		({"width": 1.8}, {"the forward lug across", "the aft lug across"}),
		({"eye": 0.8}, {"the forward lug's eye across", "the aft lug's eye across"}),
		({"crossbar": 1.05}, {"the forward lug's crossbar over the skin", "the aft lug's crossbar over the skin"}),
		({"blade": 0.5}, {"the forward lug's bail across its crown", "the aft lug's bail across its crown"}),
		({"count": 3}, {"the tubes at the front, middle and aft, the least", "the points file's tubes off their bores' centres, the most"}),
		({"short": True}, {"the tubes at the front, middle and aft, the least"}),
		({"aside": -0.1}, {"the points file's tubes off their bores' centres, the most", "the nearest two places apart, a tube's pitch"}),
		({"lost": True}, {"the places numbered from 1 with none missing"}),
		({"balance": 0.1}, {"the origin aft of the front face, the loaded pod's balance"}),
		({"nose": 0.1}, {"the points file's nose on the front ring's face"}),
		({"tail": 0.1}, {"the points file's tail on the aft ring's face"}),
		({"gravity": 0.1}, {"the points file's gravity on the origin"}),
		({"empty": 0.1}, {"the points file's empty on the empty pod's balance"}),
		({"mount": 0.1}, {"the points file's mount on the skin between the lugs"}),
		({"forward": 0.1}, {"the points file's forward lug off its lug"}),
		({"aft": 0.1}, {"the points file's aft lug off its lug"}),
	)

	def test_each_miss_fails_its_own_rows(self):
		for kind, cases in (("hydra70", self.HYDRA + self.ROCKET), ("apkws", self.APKWS + self.ROCKET), ("zuni", self.ZUNI + self.ROCKET), ("lau61", self.LAU61 + self.POD), ("lau131", self.LAU131 + self.LOADS + self.POD), ("lau68", self.LAU131 + self.POD), ("lau10", self.LAU10 + self.POD)):
			reached = set()
			for changes, rows in cases:
				with self.subTest(kind=kind, **changes):
					self.assertEqual(self.failing(kind, **changes), rows)
				reached |= rows
			# and no row is left that none of them fails
			every = {r["what"] for r in check.measure(kind, *made(self.folder.name, kind))}
			self.assertEqual(every - reached, set())

	def test_every_round_fits_its_tube(self):
		# clear of the bore all round, the tubes clear of each other and the ring
		for kind in PODS:
			with self.subTest(kind=kind):
				layout = plan.of(check.FACTS, kind)
				tubes, (up, right) = layout["tubes"], max(PODS[kind]["centres"], key=lambda c: math.hypot(*c))
				for name in (layout["rocket"], *layout.get("loads", {})):
					self.assertGreater(tubes["bore"], check.FACTS[name]["diameter"]["value"] / 2 + 0.02)
				self.assertGreater(tubes["pitch"], 2 * tubes["mouth"])
				self.assertLess(math.hypot(up, right) + tubes["mouth"], layout["ring"]["radius"] - layout["ring"]["wall"])

	def test_every_rocket_a_pod_takes_stands_on_the_one_stop(self):
		# their tails level inside its aft face, however far their tips reach
		loads = {kind: plan.of(check.FACTS, kind) for kind in PODS}
		self.assertTrue(any("loads" in lay for lay in loads.values()))
		for kind, lay in loads.items():
			for other, tip in lay.get("loads", {}).items():
				self.assertAlmostEqual(tip + check.total(other), lay["seated"] + check.total(lay["rocket"]), delta=0.03, msg=f"{kind} {other}")

	def test_a_kind_on_another_takes_its_layout_moved(self):
		# the APKWS's motor is the Hydra 70's, a section further aft; and a kind
		# on the APKWS with a longer warhead moves the section's lines too
		hydra, apkws = (plan.of(check.FACTS, kind) for kind in ("hydra70", "apkws"))
		section = check.value(check.FACTS["apkws"]["section"])
		np.testing.assert_allclose(apkws["fins"]["station"], np.add(hydra["fins"]["station"], section))
		self.assertEqual({k: v for k, v in apkws["fins"].items() if k != "station"}, {k: v for k, v in hydra["fins"].items() if k != "station"})
		self.assertEqual(apkws["ogive"], hydra["ogive"])
		facts = json.loads(json.dumps(check.FACTS))
		facts["other"] = {**facts["apkws"], "warhead": {"value": check.value(facts["apkws"]["warhead"]) + 1}}
		facts["layout"]["other"] = {"base": {"value": "apkws"}}
		other = plan.of(facts, "other")
		np.testing.assert_allclose(other["fins"]["station"], np.add(apkws["fins"]["station"], 1))
		for a, b in zip(apkws["lines"], other["lines"]):
			np.testing.assert_allclose(b["station"], np.add(a["station"], 1))
		aft = [b["station"][0] - a["station"][0] for a, b in zip(apkws["stencils"], other["stencils"])]
		self.assertEqual({round(d, 6) for d in aft}, {0.0, 1.0})   # the warhead's own lettering stays

	def test_a_pod_on_its_twin_takes_its_layout_as_it_stands(self):
		# the LAU-68 is the LAU-131's parts where they are, in its own coat and
		# with its own lettering in place of the other's
		twin, own, table = plan.of(check.FACTS, "lau131"), plan.of(check.FACTS, "lau68"), check.FACTS["layout"]["lau68"]
		for name in twin:
			if name not in table:
				self.assertEqual(own[name], twin[name], name)
		for name in ("finishes", "surfaces"):
			self.assertEqual(own[name], {**twin[name], **plan.plain(table[name])})
		self.assertNotEqual(own["finishes"]["paint"], twin["finishes"]["paint"])
		self.assertEqual(own["stencils"], table["stencils"]["value"])
		self.assertNotIn("131", json.dumps([own[name] for name in ("stencils", "marks", "lettering")]))
		self.assertFalse(own["loads"])

	def test_a_model_without_its_lugs_fails(self):
		# nothing standing over the skin measures nothing: a failure, not a pass
		self.assertIn("the lugs' centres apart", self.failing("lau61", height=0.9, crossbar=0.5))

	def test_every_fact_is_measured_or_exempt(self):
		rows = check.measure("lau61", *made(self.folder.name, "lau61"))
		check.FACTS["lau61"]["fairing"] = {"length": {"value": 7.8}}
		try:
			self.assertEqual(check.unaccounted("lau61", rows), ["lau61.fairing.length"])
		finally:
			del check.FACTS["lau61"]["fairing"]

	def test_every_exemption_names_a_fact(self):
		cited = {fact for kind in check.FACTS["layout"] for fact in check.leaves(check.FACTS[kind], kind)}
		self.assertEqual(set(check.EXEMPT) - set(cited), set())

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
		cited = set(re.findall(r'"source": "([^"]+)"', text)) - {"photo match", "layout"} | set(re.findall(r"\b(?:dvids\d+|ph[A-Z]\w+|arnold131\w+|ndiaapkws)", text))
		self.assertGreater(len(cited), 8)
		self.assertEqual(cited - {r["id"] for r in json.loads((HERE / "references.json").read_text())["references"]}, set())

	def test_no_key_repeats(self):
		# the second of two keys alike shadows the first silently
		def once(pairs):
			keys = [k for k, _ in pairs]
			self.assertEqual(len(keys), len(set(keys)), [k for k in keys if keys.count(k) > 1])
			return dict(pairs)
		json.loads((HERE / "facts.json").read_text(), object_pairs_hook=once)


class AtlasTest(unittest.TestCase):
	# Flat squares of a model an inch across each, laid in a 64-texel atlas

	def square(self, x0, y0, x1, y1, at=0.0):
		# two triangles with their corners' places (metres) and texels
		corners = [((x, y), (at + (x - x0) * 0.001, (y - y0) * 0.001, 0.0)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
		return [[corners[i] for i in triangle] for triangle in ((0, 1, 2), (0, 2, 3))]

	def faults(self, *squares):
		faces = [face for s in squares for face in s]
		places = np.array([[c[1] for c in face] for face in faces], float)
		uvs = np.array([[c[0] for c in face] for face in faces], float) / 64
		rows = []
		sheet = SimpleNamespace(model=SimpleNamespace(meshes=[[(places, "paint")]], uvs=[[uvs]]), result=lambda fact, what, expected, measured, *rest: rows.append(measured))
		check.atlas(sheet, 64)
		return tuple(rows)   # faces reading another's paint, texels crossed, cm2 wearing another place's

	def test_islands_standing_clear_pass(self):
		self.assertEqual(self.faults(self.square(10, 10, 20, 20), self.square(25, 10, 35, 20, 1.0)), (0, 0, 0))

	def test_islands_side_by_side_fail(self):
		faces, crossed, twice = self.faults(self.square(10, 10, 20.2, 20), self.square(20.4, 10, 30, 20, 1.0))
		self.assertGreater(faces, 0)
		self.assertEqual((crossed, twice), (0, 0))

	def test_islands_one_over_the_other_fail(self):
		faces, crossed, twice = self.faults(self.square(10, 10, 20, 20), self.square(15, 10, 25, 20, 1.0))
		self.assertGreater(faces, 0)
		self.assertEqual(crossed, 50)
		self.assertGreater(twice, 0.5)

	def test_an_island_lying_over_itself_fails(self):
		# the sheet runs out to 30 and folds back over what it has laid, its last square standing up off the model
		back = [[((30, 10), (0.02, 0.0, 0.0)), ((20, 10), (0.02, 0.0, 0.01)), ((20, 20), (0.02, 0.01, 0.01))], [((30, 10), (0.02, 0.0, 0.0)), ((20, 20), (0.02, 0.01, 0.01)), ((30, 20), (0.02, 0.01, 0.0))]]
		faces, crossed, twice = self.faults(self.square(10, 10, 30, 20), back)
		self.assertEqual((faces, crossed), (0, 0))
		self.assertGreater(twice, 0.5)

	def test_faces_joined_on_the_model_and_the_atlas_are_one_island(self):
		self.assertEqual(self.faults(self.square(10, 10, 20.2, 20), self.square(20.2, 10, 30, 20, 0.0102)), (0, 0, 0))

	def test_faces_joined_on_the_model_alone_are_two(self):
		# a seam: the model runs on, the atlas does not
		self.assertGreater(self.faults(self.square(10, 10, 20.2, 20), self.square(20.4, 10, 30, 20, 0.0102))[0], 0)

	def test_an_island_holding_no_texels_middle_fails(self):
		self.assertEqual(self.faults(self.square(10, 10, 20, 20), self.square(40.6, 40, 40.9, 60, 1.0))[0], 2)

	def test_a_face_reaching_past_the_margin_fails(self):
		spike = [[((10, 10), (0.0, 0.0, 0.0)), ((20, 10), (0.01, 0.0, 0.0)), ((20, 20), (0.01, 0.01, 0.0))], [((20, 10), (0.01, 0.0, 0.0)), ((20, 10.3), (0.01, 0.0003, 0.0)), ((44, 10.1), (0.034, 0.0001, 0.0))]]
		self.assertGreater(self.faults(spike)[0], 0)

	def test_a_draft_has_no_atlas(self):
		with tempfile.TemporaryDirectory() as folder:
			root = Path(folder)
			write(root / "draft.glb", {"body": ((0, 0, 0), [block(0, 1, 0, 1, 0, 1)])})
			self.assertIsNone(check.picture(root / "draft.glb"))
			from PIL import Image
			picture = io.BytesIO()
			Image.new("RGB", (48, 48)).save(picture, "PNG")
			blob = picture.getvalue() + b"\0" * (-len(picture.getvalue()) % 4)
			text = json.dumps({"images": [{"bufferView": 0}], "bufferViews": [{"buffer": 0, "byteLength": len(picture.getvalue())}]}).encode()
			text += b" " * (-len(text) % 4)
			(root / "painted.glb").write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + blob)
			self.assertEqual(check.picture(root / "painted.glb"), 48)


if __name__ == "__main__":
	unittest.main()
