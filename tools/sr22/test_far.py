# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""far.py's own pieces on small made shapes: python3 test_far.py"""
import io
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import far  # noqa: E402

WHITE, RED = np.array([0.8, 0.8, 0.8]), np.array([0.4, 0.02, 0.03])


def plate(height, count=40, step=0.02):
	"""A level square of triangles, facing up."""
	x, y = np.meshgrid(np.arange(count) * step, np.arange(count) * step, indexing="ij")
	at = np.stack([x, y, np.full_like(x, height)], -1).reshape(-1, 3)
	corner = lambda i, j: at + np.array([i * step, j * step, 0])
	return np.concatenate([np.stack([corner(0, 0), corner(1, 0), corner(1, 1)], 1), np.stack([corner(0, 0), corner(1, 1), corner(0, 1)], 1)])


def area(places):
	return np.linalg.norm(np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]), axis=1).sum() / 2


def painted(folder, *names):
	"""A model of a plate a node, half its faces metal and half matte, all of one red."""
	places, uv = plate(0, 2).astype(np.float32).reshape(-1, 3), np.repeat(np.array([[0.25, 0.5], [0.75, 0.5]], np.float32), 12, 0)   # half the faces on the metal, half on the matte
	def picture(*texels):
		held = io.BytesIO()
		Image.fromarray(np.array([texels], np.uint8)).save(held, "PNG")
		return held.getvalue()
	blocks = [places.tobytes(), uv.tobytes(), picture((200, 40, 60), (200, 40, 60)), picture((102, 70, 102), (255, 70, 0))]
	blocks = [b + bytes(-len(b) % 4) for b in blocks]
	starts = np.cumsum([0] + [len(b) for b in blocks])
	document = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(names)))}], "nodes": [{"name": name, "mesh": 0} for name in names], "buffers": [{"byteLength": int(starts[-1])}],
		"bufferViews": [{"buffer": 0, "byteOffset": int(a), "byteLength": len(b)} for a, b in zip(starts, blocks)], "images": [{"bufferView": k, "mimeType": "image/png"} for k in (2, 3)], "textures": [{"source": 0}, {"source": 1}],
		"accessors": [{"bufferView": k, "componentType": 5126, "count": len(places), "type": kind} for k, kind in ((0, "VEC3"), (1, "VEC2"))],
		"meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}], "materials": [{"name": "paint", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1}}}]}
	text, data = json.dumps(document).encode(), b"".join(blocks)
	text += b" " * (-len(text) % 4)
	path = Path(folder) / "one.glb"
	path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data)
	return path


class Far(unittest.TestCase):
	def test_halved(self):
		"""Long edges are split, nothing is lost, and two faces that shared an edge still share its pieces."""
		places = np.array([[[0, 0, 0], [0.4, 0, 0], [0, 0.3, 0]], [[0.4, 0, 0], [0.4, 0.3, 0], [0, 0.3, 0]]], float)
		out, uv = far.halved(places, places[:, :, :2])
		self.assertLessEqual(np.linalg.norm(out - np.roll(out, -1, 1), axis=2).max(), far.EDGE)
		self.assertAlmostEqual(area(out), area(places), 12)
		np.testing.assert_allclose(uv, out[:, :, :2], atol=1e-12)
		_, at = np.unique(np.round(out.reshape(-1, 3), 9), axis=0, return_inverse=True)
		edges = np.sort(np.concatenate([np.stack([at.reshape(-1, 3)[:, k], at.reshape(-1, 3)[:, k - 2]], 1) for k in range(3)]), 1)
		of, count = np.unique(edges, axis=0, return_counts=True)
		points = np.unique(np.round(out.reshape(-1, 3), 9), axis=0)[of[count == 1]]
		border = [np.isclose(points[:, :, k], v).all(1) for k, v in ((0, 0), (0, 0.4), (1, 0), (1, 0.3))]
		self.assertTrue(np.any(border, 0).all(), "an edge inside the square has one face")

	def test_flat(self):
		"""Each paint is told in its own colour, whatever share of what it stands for is an edge where it meets another."""
		places = np.concatenate([plate(0), plate(1)])
		colours = np.repeat(np.repeat(np.stack([RED, WHITE]), len(places) // 2, 0)[:, None], 3, 1)
		share = np.random.default_rng(1).uniform(0, 0.25, len(places) // 2 * 4 // 10)[:, None, None]
		colours[:len(share)] = RED * (1 - share) + WHITE * share
		told = far.flat(places, colours)
		self.assertLessEqual(len(np.unique(told.reshape(-1, 3), axis=0)), far.COLOURS)
		np.testing.assert_allclose(told[len(share):len(places) // 2], np.broadcast_to(RED, (len(places) // 2 - len(share), 3, 3)), atol=1e-9)
		np.testing.assert_allclose(told[len(places) // 2:], np.broadcast_to(WHITE, (len(places) // 2, 3, 3)), atol=1e-9)

	def test_specks(self):
		"""Lamps' lenses, vivid and tiny, take no colour from the paints: each paint is told as it is."""
		paints = np.array([[0.25, 0.004, 0.012], [0.087, 0.076, 0.065], [0.79, 0.79, 0.776], [0.434, 0.418, 0.381], [0.009, 0.009, 0.009], [0.042, 0.032, 0.028]])
		lenses = np.array([[0.01, 0.01, 0.3], [0.82, 0.32, 0.21], [0.01, 0.6, 0.05], [0.9, 0.8, 0.02]])
		small = plate(9, 2) * 0.01   # a lens, and the fittings, small as it, that are most of a model's faces
		each, fittings = len(plate(0)), 8 * len(plate(0)) * len(paints) // len(small)
		places = np.concatenate([plate(k) for k in range(len(paints))] + [small] * (len(lenses) + fittings))
		colours = np.concatenate([np.broadcast_to(c, (each, 3, 3)) for c in paints] + [np.broadcast_to(c, (len(small), 3, 3)) for c in lenses] + [np.broadcast_to(paints[4], (len(small) * fittings, 3, 3))])
		told = far.flat(places, colours)
		for k, c in enumerate(paints):
			np.testing.assert_allclose(told[k * each:(k + 1) * each], np.broadcast_to(c, (each, 3, 3)), atol=1e-6)

	def test_closed(self):
		"""A face the flood stepped over is taken with those round it, and one far off is not."""
		places = np.concatenate([plate(0, 20), plate(1, 2)])
		seen = np.ones(len(places), bool)
		seen[100:104] = False
		seen[800:] = False
		out = far.closed(places, seen)
		self.assertTrue(out[:800].all())
		self.assertFalse(out[800:].any())

	def test_pieces(self):
		size = far.pieces(np.concatenate([plate(0, 20), plate(1, 2)]))
		np.testing.assert_allclose(size[:800], 0.4)
		np.testing.assert_allclose(size[800:], 0.04)

	def test_repainted(self):
		"""A hidden face let through takes the paint over it; one beside a line between two paints keeps its own."""
		top, under = plate(0), plate(-0.01)
		paint = np.concatenate([np.where((top.mean(1)[:, 0] > 0.4)[:, None], WHITE, RED), np.tile(RED, (len(under), 1))])
		faces = np.array([[[0.5, 0.2, -0.008], [0.7, 0.2, -0.008], [0.6, 0.4, -0.008]], [[0.41, 0.2, 0], [0.6, 0.2, 0], [0.5, 0.4, 0]], [[0.1, 0.2, 0], [0.38, 0.2, 0], [0.3, 0.4, 0]]])
		own = np.stack([np.tile(c, (3, 1)) for c in (RED, WHITE, RED)])
		_, _, out = far.repainted((faces, faces * 0, own), np.concatenate([top, under]), np.repeat(paint[:, None], 3, 1))
		np.testing.assert_allclose(out[:, 0], [WHITE, WHITE, RED])

	def test_metals(self):
		"""A metallic paint is told darker by the light it neither scatters nor glints with; a matte one as it is; and each with the share of the sky its surface picture has it see."""
		with tempfile.TemporaryDirectory() as folder:
			_, colours, skies = far.gather(painted(folder, "airframe"), {"joints": {}})
		red = far.stages.LINEAR[np.array([200, 40, 60])]
		half = len(colours) // 2
		np.testing.assert_allclose(skies[:half], 0.4, rtol=1e-4)
		np.testing.assert_allclose(skies[half:], 1, rtol=1e-4)
		np.testing.assert_allclose(colours[:half], np.broadcast_to(red * (1 - 0.4 * (1 - far.GLINT)), (half, 3, 3)), rtol=1e-4)
		np.testing.assert_allclose(colours[half:], np.broadcast_to(red, (half, 3, 3)), rtol=1e-4)

	def test_spinner(self):
		"""The spinner is part of the outline; the blades, their disc and the player's own letters are left out."""
		with tempfile.TemporaryDirectory() as folder:
			alone, *_ = far.gather(painted(folder, "airframe"), {"joints": {}})
			both, *_ = far.gather(painted(folder, "airframe", "propeller", "propeller_blade_1", "propeller_disc", "registration_left"), {"joints": {}})
		self.assertEqual(len(both), 2 * len(alone))

	def test_skylit(self):
		"""A corner sees the sky the faces round it that look its way see, whatever those under it do; one with none round it sees it all."""
		top, under = plate(0), plate(-0.02)[:, ::-1]
		places = np.concatenate([top, under])
		across = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
		areas = np.linalg.norm(across, axis=1)
		skies = np.where(places.mean(1)[:, 0] < 0.4, 0.2, 0.6)
		skies[len(top):] = 0.9
		points = np.array([[0.2, 0.4, 0], [0.6, 0.4, 0], [0.4, 0.4, 0], [0.4, 0.4, -0.02], [0.4, 0.4, 5]])
		ways = np.array([[0, 0, 1], [0, 0, 1], [0, 0, 1], [0, 0, -1], [0, 0, 1.0]])
		got = far.skylit(points, ways, places.mean(1), across / areas[:, None], areas, skies, 0.1)
		np.testing.assert_allclose(got, [0.2, 0.6, 0.4, 0.9, 1], atol=0.02)

	def test_shaded(self):
		"""A fourth value of the colours is written beside them, and leaves them as they were."""
		places = plate(0, 4)
		colours = np.concatenate([np.broadcast_to(RED, places.shape), np.where(places[:, :, :1] > 0.03, 0.5, 1)], 2)
		with tempfile.TemporaryDirectory() as folder:
			far.write(f"{folder}/one.glb", {"one": (places, np.broadcast_to([0.0, 0, 1], places.shape), colours)})
			np.testing.assert_allclose(far.read(f"{folder}/one.glb", 4)[2], colours, atol=1e-6)
			np.testing.assert_allclose(far.read(f"{folder}/one.glb")[2], colours[:, :, :3], atol=1e-6)

	def test_written(self):
		"""What is written reads back as it was, but for faces of no area."""
		places = np.concatenate([plate(0, 4), np.zeros((1, 3, 3))])
		normals, colours = np.broadcast_to([0.0, 0, 1], places.shape), np.broadcast_to(RED, places.shape)
		with tempfile.TemporaryDirectory() as folder:
			far.write(f"{folder}/one.glb", {"one": (places, normals, colours)})
			back = far.read(f"{folder}/one.glb")
		self.assertEqual(len(back[0]), len(places) - 1)
		np.testing.assert_allclose(back[0], places[:-1], atol=1e-5)
		np.testing.assert_allclose(back[2], colours[:-1], atol=1e-6)


if __name__ == "__main__":
	unittest.main()
