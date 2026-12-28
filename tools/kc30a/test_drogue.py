# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the drogue as drafts, whole and with one size broken at a time, and
# holds check.py to noticing each.
#
# usage: python3 -B test_drogue.py (needs blender)
import copy, io, json, struct, subprocess, sys, tempfile, unittest
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())


def build(folder, facts, name="d"):
	file = Path(folder) / f"{name}.facts.json"
	file.write_text(json.dumps(facts))
	out = [Path(folder) / f"{name}.glb", Path(folder) / f"{name}.json"]
	subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE / "drogue.py"), "--", *map(str, out), "--draft", "--facts", str(file)], check=True, capture_output=True)
	return out


def failures(out, spoil=None):
	# a draft names its materials by finish, so that row is the painted build's
	return {r["what"] for r in checked(out, spoil) if check.failed(r)} - {"materials"}


def checked(out, spoil=None):
	# spoil: what becomes of the ribs' sides before they are measured
	import model
	whole = model.Model

	class Draft(whole):
		def __init__(self, path):
			super().__init__(path)
			if spoil:
				self.meshes = [[(spoil(t) if m == "rib" else t, m) for t, m in mesh] for mesh in self.meshes]
			finish = {"tab": "canopy", "webbing": "canopy", "strap": "canopy", "net": "net"}
			self.meshes = [[(t, finish.get(m, "drogue")) for t, m in mesh] for mesh in self.meshes]

	model.Model = Draft
	try:
		rows = []
		check.drogue(*out, rows)
		return rows
	finally:
		model.Model = whole


class DrogueTest(unittest.TestCase):
	def setUp(self):
		self.folder = tempfile.TemporaryDirectory()
		self.addCleanup(self.folder.cleanup)

	def broken(self, change, expected):
		facts = copy.deepcopy(FACTS)
		change({k: v for k, v in facts["layout"]["drogue"].items()})
		self.assertNotEqual(facts, FACTS)
		found = failures(build(self.folder.name, facts))
		self.assertTrue(set(expected) <= found, f"{expected} not all in {found}")

	def test_true_build_passes_and_repeats(self):
		first, second = build(self.folder.name, FACTS, "a"), build(self.folder.name, FACTS, "b")
		self.assertEqual(failures(first), set())
		self.assertEqual(first[0].read_bytes(), second[0].read_bytes())

	def test_ribs(self):
		self.broken(lambda d: d["ribs"].update(value=30), {"ribs"})

	def test_ribs_inside_out(self):
		found = failures(build(self.folder.name, FACTS), lambda t: t[:, ::-1])
		self.assertIn("the inside of a rib or the coupling seen from outside", found)

	def test_rib_sides_gone(self):
		found = failures(build(self.folder.name, FACTS), lambda t: t[: len(t) // 2])
		self.assertIn("the inside of a rib or the coupling seen from outside", found)

	def test_rib_outline(self):
		self.broken(lambda d: d["rib_outer"].update(value=[[s, r - 15] for s, r in d["rib_outer"]["value"]]), {"rib outer edge"})

	def test_rings(self):
		self.broken(lambda d: d["rings"]["value"].update(body_aft=[0, 151]), {"body_aft radius"})

	def test_rim(self):
		# the holes come in with the edge: the last one's border would hold the tab out to where it was
		short = lambda s: s if s < 400 else s - 12
		self.broken(lambda d: d["canopy"]["value"].update(outer=[[short(s), r] for s, r in d["canopy"]["value"]["outer"]], holes=[short(s) for s in d["canopy"]["value"]["holes"]]), {"rim station"})

	def test_holes(self):
		self.broken(lambda d: d["canopy"]["value"].update(holes=[372, 390, 430]), {"open holes at 404"})

	def test_guard(self):
		self.broken(lambda d: d["guard"]["value"].update(turns=33, length=1200), {"guard's turns", "guard's length"})

	def test_net(self):
		self.broken(lambda d: d["net"]["value"].update(front=160), {"net's front"})


class ShineTest(unittest.TestCase):
	# The maps' rows on a file made here: one image of shading, roughness and
	# metalness beside the colour, then each fault alone
	def rows(self, named=True, flat=None, painted=False, metal=0.55):
		size = 256
		x, y = np.meshgrid(np.linspace(0, 1, size), np.linspace(0, 1, size))
		surface = np.stack([0.55 + 0.45 * np.sin(16 * np.pi * x), 0.3 + 0.6 * y, np.where(y > 0.9, metal, 0.0)], -1)   # shading steep enough to read the paint against
		if flat is not None:
			surface[..., flat] = 0.5 if flat < 2 else 0.0
		colour = np.full((size, size, 3), 0.7) * (surface[..., :1] if painted else 1)
		blobs = []
		for image in (colour, surface):
			data = io.BytesIO()
			Image.fromarray((image * 255 + 0.5).astype(np.uint8)).save(data, "PNG")
			blobs.append(data.getvalue() + b"\0" * (-len(data.getvalue()) % 4))
		material = {"name": "drogue", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1}}}
		if named:
			material["occlusionTexture"] = {"index": 1}
		views = [{"buffer": 0, "byteOffset": sum(map(len, blobs[:k])), "byteLength": len(b)} for k, b in enumerate(blobs)]
		text = json.dumps({"materials": [material], "textures": [{"source": 0}, {"source": 1}], "images": [{"bufferView": 0}, {"bufferView": 1}], "bufferViews": views}).encode()
		text += b" " * (-len(text) % 4)
		with tempfile.TemporaryDirectory() as folder:
			file, body = Path(folder) / "a.glb", b"".join(blobs)
			file.write_bytes(b"glTF" + struct.pack("<II", 2, 28 + len(text) + len(body)) + struct.pack("<I", len(text)) + b"JSON" + text + struct.pack("<I", len(body)) + b"BIN\0" + body)
			out = []
			check.shone(file, lambda what, expected, measured, tolerance: out.append({"what": what, "expected": expected, "measured": float(measured), "tolerance": tolerance}))
		return {r["what"].split(": ")[1] for r in out if check.failed(r)}, len(out), {r["what"].split(": ")[1]: r["measured"] for r in out}

	def test_true_maps_pass(self):
		failed, count, measured = self.rows()
		self.assertEqual((failed, count), (set(), 4))
		self.assertAlmostEqual(measured["drogue's paint darkened with its shading"], 0, 2)

	def test_shading_not_named(self):
		self.assertEqual(self.rows(named=False)[0], {"painted ones without a map of shading and shine"})

	def test_flat(self):
		for channel in range(2):
			self.assertIn("drogue's shading and roughness left flat", self.rows(flat=channel)[0])
		self.assertIn("drogue's barest metal", self.rows(flat=2)[0])

	def test_all_metal(self):
		self.assertEqual(self.rows(metal=1.0)[0], {"drogue's barest metal"})

	def test_shading_in_the_paint_too(self):
		failed, _, measured = self.rows(painted=True)
		self.assertEqual(failed, {"drogue's paint darkened with its shading"})
		self.assertGreater(measured["drogue's paint darkened with its shading"], 1)   # measured, not left empty


if __name__ == "__main__":
	unittest.main()
