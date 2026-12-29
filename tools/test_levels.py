# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for levels.py: a picture's largest copies kept byte for byte with what describes them, the rest gone; a model whose other
# pictures and geometry are as they were; and what cannot be cut refused.
#
# usage: python3 -I test_levels.py
import contextlib
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import levels  # noqa: E402
import texswap  # noqa: E402

DESCRIPTION, WRITER = bytes(range(44)), b"\x0d\0\0\0KTXwriter\0ab\0\0\0"


def picture(sizes, scheme=2):
	"""A KTX2 picture whose copies are these many bytes, the full size first, each of a byte of its own."""
	start = levels.HEAD + levels.ENTRY * len(sizes)
	data, entries, at = [], [], start + len(DESCRIPTION) + len(WRITER)
	for i in reversed(range(len(sizes))):
		entries.insert(0, struct.pack("<3Q", at, sizes[i], sizes[i] * 3))
		data.append(bytes([i + 1]) * sizes[i])
		at += sizes[i]
	head = b"\xabKTX 20\xbb\r\n\x1a\n" + struct.pack("<9I", 0, 1, 4096, 4096, 0, 0, 1, len(sizes), scheme)
	head += struct.pack("<4I2Q", start, len(DESCRIPTION), start + len(DESCRIPTION), len(WRITER), 0, 0)
	return head + b"".join(entries) + DESCRIPTION + WRITER + b"".join(data)


class Cut(unittest.TestCase):
	def test_cut(self):
		whole = picture([90, 31, 12, 5, 2])
		for count in range(1, 6):
			self.assertEqual(levels.cut(whole, count), picture([90, 31, 12, 5, 2][:count]), count)

	def test_refused(self):
		for ktx, count in ((picture([9, 4], scheme=1), 1), (picture([9, 4]), 0), (picture([9, 4]), 3)):
			with self.assertRaises(SystemExit):
				levels.cut(ktx, count)
		with self.assertRaises(AssertionError):
			levels.cut(b"\x89PNG" + bytes(200), 1)

	def test_model(self):
		pictures, mesh = [picture([90, 31, 12]), picture([50, 7, 3])], b"mesh, packed"
		binary, views = b"", []
		for data in (*pictures, mesh):
			binary += bytes(-len(binary) % 8)
			views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data)})
			binary += data
		packed = views.pop()
		views.append({"buffer": 1, "byteOffset": 0, "byteLength": 48, "extensions": {"EXT_meshopt_compression": {**packed, "count": 4, "byteStride": 12}}})
		js = {"asset": {"version": "2.0"}, "images": [{"name": "paint", "bufferView": 0}, {"name": "surface", "bufferView": 1}], "bufferViews": views, "buffers": [{"byteLength": len(binary)}, {"byteLength": 48}]}
		with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
			source, target = f"{folder}/a.glb", f"{folder}/b.glb"
			texswap.save_glb(source, js, binary)
			levels.main(source, target, "paint=1")
			made, data = texswap.load_glb(target)
			with self.assertRaises(SystemExit):
				levels.main(source, target, "wings=1")
		at = lambda view: data[view["byteOffset"]:view["byteOffset"] + view["byteLength"]]
		self.assertEqual(at(made["bufferViews"][0]), picture([90]))
		self.assertEqual(at(made["bufferViews"][1]), pictures[1])
		self.assertEqual(at(made["bufferViews"][2]["extensions"]["EXT_meshopt_compression"]), mesh)
		self.assertEqual([made["bufferViews"][2][k] for k in ("buffer", "byteOffset", "byteLength")], [1, 0, 48])
		self.assertEqual(made["buffers"][1], {"byteLength": 48})
		self.assertGreaterEqual(made["buffers"][0]["byteLength"], len(data) - 7)


if __name__ == "__main__":
	unittest.main()
