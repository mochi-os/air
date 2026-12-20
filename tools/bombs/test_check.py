# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# usage: python3 -I test_check.py
import json, math, struct, sys, tempfile, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))

import check  # noqa: E402
from test_verify import guess_counts  # noqa: E402

INCH = 0.0254


def prism(x0, x1, radius, sides=16, top=0.0):
	# A closed prism along x (inches) with a vertex straight up, its corners
	# `radius` off the axis, raised `top` inches: (vertices in metres, faces)
	ring = [(radius * math.cos(2 * math.pi * k / sides), radius * math.sin(2 * math.pi * k / sides)) for k in range(sides)]
	v = [(x * INCH, (y + top) * INCH, z * INCH) for x in (x0, x1) for y, z in ring]
	f = [tuple(range(sides)), tuple(range(2 * sides - 1, sides - 1, -1))]
	f += [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]
	tris = [(a[0], a[i], a[i + 1]) for a in f for i in range(1, len(a) - 1)]
	return np.array(v, float), np.array(tris, int)


def block(x0, x1, y0, y1, z0, z1):
	# A closed box, inches: (vertices in metres, faces)
	v = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float) * INCH
	f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
	return v, np.array(f, int)


def write(path, nodes):
	# A minimal glTF binary whose nodes each hold pieces of several finishes:
	# nodes {name: [(vertices, faces, finish)]}, one primitive a piece
	blob = bytearray()
	views, accessors, meshes, out = [], [], [], []
	finishes = sorted({finish for pieces in nodes.values() for _, _, finish in pieces})

	def view(data):
		while len(blob) % 4:
			blob.append(0)
		views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes})
		blob.extend(data.tobytes())
		return len(views) - 1

	for name, pieces in nodes.items():
		primitives = []
		for v, f, finish in pieces:
			for data, kind, count, width in ((np.asarray(v, np.float32), 5126, len(v), "VEC3"), (np.asarray(f, np.uint32).ravel(), 5125, f.size, "SCALAR")):
				accessors.append({"bufferView": view(data), "componentType": kind, "count": int(count), "type": width})
			primitives.append({"attributes": {"POSITION": len(accessors) - 2}, "indices": len(accessors) - 1, "material": finishes.index(finish)})
		meshes.append({"primitives": primitives})
		out.append({"name": name, "mesh": len(meshes) - 1})
	gltf = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(out)))}], "nodes": out, "meshes": meshes,
		"accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}], "materials": [{"name": f} for f in finishes]}
	text = json.dumps(gltf).encode()
	text += b" " * (-len(text) % 4)
	while len(blob) % 4:
		blob.append(0)
	total = 12 + 8 + len(text) + 8 + len(blob)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(text), 0x4E4F534A) + text +
		struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def bomb(path, radius=5.48, aft=-7.0, forward=7.0, height=1.596, width=1.74, switch=3.5, collar=2.76, skirt=2.38, head=None, reach=7.55,
		fin=True, nose=None, tail=-50.72, mount=None, gravity=0.0, marks=0.0, bulge=0.0, bore=None):
	# A prism "BLU-111" about its centre of gravity, inches: the case, two
	# lugs `height` over its top and `width` across, `forward` and `aft` of
	# the origin, the switch `switch` aft of the forward lug, the proximity
	# sensor (its collar `collar` round on the nose face, its radome `skirt`
	# round with its tip `head` ahead of the face, where the facts draw it),
	# and a fin whose blades reach `reach`; and its points file, its nose (on the
	# sensor's tip), tail, mount and gravity where given and its lugs `marks`
	# aft of the lugs; the case `bulge` wider from 10 to 20 in ahead of the
	# origin, its widest there and not between the lugs; the fin's tube open
	# aft round a `bore` that wide, 4 in deep
	layout = check.FACTS["layout"]["blu111"]["sensor"]
	tip = layout["dome"]["value"][1]
	head = tip if head is None else head
	nose = 33.78 + head if nose is None else nose
	thick = layout["collar"]["value"]
	body = [prism(-24.7, 33.78, radius) + ("paint",), prism(33.78, 33.78 + thick, collar) + ("collar",), prism(33.78 + thick, 33.78 + head, skirt, sides=64) + ("sensor",),   # round enough that its facets' sag stays inside the skirt's tolerance
		block(33.78 + thick, 33.78 + 1.63, skirt - 0.1, collar - 0.06, -0.4, 0.4) + ("sensor",)]   # a tab standing on the skirt and sunk into it, which the skirt's row must not read
	if bulge:
		body.append(prism(10.0, 20.0, radius + bulge) + ("paint",))
	for at in (forward, aft):
		body.append(block(at - 0.6, at + 0.6, radius - 0.25, radius + height, -width / 2, width / 2) + ("metal",))
	body.append(prism(forward - switch - 0.95, forward - switch + 0.95, 0.4, top=radius) + ("red",))
	body.append(prism(forward - switch - 0.72, forward - switch + 0.72, 0.3, top=radius + 0.8) + ("brass",))
	nodes = {"body": body}
	if fin:
		nodes["fin"] = [prism(-50.72, -24.7, 4.4) + ("fin",), block(-50.4, -43.0, -reach, reach, -0.05, 0.05) + ("fin",)]
		if bore:
			nodes["fin"].append(prism(-50.72, -46.72, bore) + ("fin",))
	write(path / "b.glb", nodes)
	points = {"joints": {}, "points": {"nose": [nose * INCH, 0, 0], "tail": [tail * INCH, 0, 0], "gravity": [gravity * INCH, 0, 0],
		"mount": [0, (mount if mount is not None else radius) * INCH, 0], "lugs": [[(forward - marks) * INCH, radius * INCH, 0], [(aft - marks) * INCH, radius * INCH, 0]]}}
	(path / "b.json").write_text(json.dumps(points))
	return path / "b.glb", path / "b.json"


class CheckTest(unittest.TestCase):
	def setUp(self):
		self.dir = tempfile.TemporaryDirectory()
		self.root = Path(self.dir.name)

	def tearDown(self):
		self.dir.cleanup()

	def failures(self, **mutation):
		results = check.measure("blu111", *bomb(self.root, **mutation))
		return {r["fact"] for r in results if check.failed(r)}

	def failing(self, **mutation):
		results = check.measure("blu111", *bomb(self.root, **mutation))
		return {r["what"] for r in results if check.failed(r)}

	def test_a_true_build_passes(self):
		self.assertEqual(self.failures(), set())

	def test_the_sensors_rows_fail_apart(self):
		# a radome drawn short fails its tip alone (the points file's nose
		# moved with it); a collar or a skirt drawn wide, its own row
		tip = check.FACTS["layout"]["blu111"]["sensor"]["dome"]["value"][1]
		self.assertEqual(self.failing(head=tip - 0.2), {"the sensor's tip ahead of the case's nose face"})
		self.assertEqual(self.failing(collar=2.9), {"the sensor's collar across"})
		self.assertEqual(self.failing(skirt=2.5), {"the radome's skirt across"})

	MISSES = {"radius": (5.8, "diameter"), "aft": (-7.2, "lugs"), "height": (1.75, "lug"), "width": (1.85, "lug"), "switch": (3.7, "charging"),
		"collar": (2.9, "sensor"), "skirt": (2.5, "sensor"), "head": (4.8, "sensor"), "reach": (7.4, "span"), "nose": (34.5, "nose"), "tail": (-50.5, "tail"), "mount": (5.6, "mount"),
		"gravity": (0.2, "gravity"), "marks": (0.2, "lugs")}

	def test_each_miss_fails_its_own_fact(self):
		for name, (amount, fact) in self.MISSES.items():
			with self.subTest(miss=name):
				self.assertEqual(self.failures(**{name: amount}), {fact})

	def test_the_mount_is_read_between_the_lugs(self):
		# a case widest ahead of its lugs (the BLU-110's) still has its mount
		# on its top midway between them, not at its widest
		self.assertEqual(self.failures(radius=5.4, bulge=0.1), set())

	def test_an_open_fin_reads_its_bore(self):
		# a fin whose layout opens its aft end (the Mk 84's) has its bore's
		# wall measured; drawn closed, or the bore drawn wide, it fails
		fin = check.FACTS["layout"]["blu111"]["fin"]
		fin["bore"] = {"value": {"radius": 1.8, "depth": 4.0}}
		try:
			self.assertEqual(self.failures(bore=1.8), set())
			self.assertEqual(self.failures(), {"bore"})
			self.assertEqual(self.failures(bore=2.0), {"bore"})
		finally:
			del fin["bore"]

	def test_the_lugs_off_the_origin_fail_the_centre_of_gravity(self):
		# both lugs moved together keep their spacing: the origin is no longer midway
		self.assertIn("gravity", self.failures(forward=7.2, aft=-6.8))

	def test_no_fin_fails_the_span(self):
		# a bomb built without its blades measures no span: a failure, not a pass
		self.assertIn("span", self.failures(fin=False))

	def test_every_fact_is_measured_or_exempt(self):
		results = check.measure("blu111", *bomb(self.root))
		self.assertEqual(check.unaccounted("blu111", results), [])
		# a new fact neither measures nor exempts fails
		check.FACTS["blu111"]["fineness"] = {"value": 7.8}
		try:
			self.assertEqual(check.unaccounted("blu111", results), ["fineness"])
		finally:
			del check.FACTS["blu111"]["fineness"]

	def test_a_kind_takes_its_base(self):
		# a kind built on another takes the base's entries, its own replacing
		# each whole, and never carries the base's name as an entry
		table = {"blu111": {"diameter": {"value": 10.75}, "fin": {"span": 15.1, "blades": 4}},
			"bsu86": {"base": "blu111", "fin": {"span": 15.4}}, "tail": {"base": "bsu86", "drag": 1.1}}
		self.assertIs(check.kind(table, "blu111"), table["blu111"])
		self.assertEqual(check.kind(table, "bsu86"), {"diameter": {"value": 10.75}, "fin": {"span": 15.4}})
		self.assertEqual(check.kind(table, "tail"), {"diameter": {"value": 10.75}, "fin": {"span": 15.4}, "drag": 1.1})

	def test_every_guess_is_in_the_ledger(self):
		# Where no source shows a value it is guessed and recorded: any
		# facts.json text saying so (verify's GUESS words) is in check.GUESSES
		# with what was guessed and why, and every entry there names a text
		# that still says it, with as many guesses as it holds
		counts = guess_counts(check.FACTS)
		unlisted = [f"{p}: says it is guessed (verify's GUESS words) but check.GUESSES has no entry for it" for p in sorted(set(counts) - set(check.GUESSES))]
		stale = [f"{p}: in check.GUESSES but no longer says it is guessed" for p in sorted(set(check.GUESSES) - set(counts))]
		grown = [f"{p}: holds {counts[p]} guesses where its entry covers {check.GUESSES[p][0]}: say what the new one is" for p in sorted(set(counts) & set(check.GUESSES)) if counts[p] != check.GUESSES[p][0]]
		self.assertFalse(unlisted + stale + grown, "\n" + "\n".join(unlisted + stale + grown))


if __name__ == "__main__":
	unittest.main()
