# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""The clean-up on a scene of its own: a wall with a box inside it, a box standing on it, a tray under a lid that
lifts, and a ball half sunk in a box. What nobody can see goes, what a lifted lid shows stays, and the ball keeps its
shading where its hidden half went."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENE = '''
import json, math, sys
from pathlib import Path
sys.path[:0] = [%(here)r, %(tools)r]
import bpy
from mathutils import Vector
import build as b
b.LAYOUT = {}
bpy.ops.wm.read_factory_settings(use_empty=True)
box = lambda centre, size: b.shape({"kind": "box", "centre": centre, "size": size, "paint": "grey"})
def add(name, *pieces, **more):
	return b.node(name, mesh=b.merge(list(pieces))[:3], **more)
add("wall", box([0, 1, 0], [4, 2, 6]), box([0, 1, 0], [1, 1, 1]), box([0, 2.5, 0], [1, 1, 1]))
add("tray", box([10, 0.5, 0], [2, 1, 2]))
add("lid", box([10, 1.005, 0], [2.2, 0.01, 2.2]))
b.joint("lid", Vector((0, 1, 0)), Vector((1, 0, 0)), Vector((0, 0, 1)), "lifted", [[0, 0], [1, 1.2]])
ball = [[round(1 - math.cos(math.radians(a)), 6), round(math.sin(math.radians(a)), 6)] for a in range(0, 181, 15)]   # half sunk in a box
add("ball", b.shape({"kind": "lathe", "centre": [20, 0], "profile": ball, "segments": 24, "paint": "grey"}), box([20, 0.5, 0], [4, 1, 4]), smooth=True)
def seen():
	out = {}
	for o in bpy.data.objects:
		m = o.data
		out[o.name] = [[[round(v, 3) for v in p.center], [[round(v, 3) for v in m.corner_normals[i].vector] for i in p.loop_indices]] for p in m.polygons]
	return out
before = seen()
b.clean_up(Path(%(out)r))
Path(%(out)r, "seen.json").write_text(json.dumps([before, seen()]))
'''


class CleanUpTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		with tempfile.TemporaryDirectory() as folder:
			script = Path(folder) / "scene.py"
			script.write_text(SCENE % {"here": str(HERE), "tools": str(HERE.parent), "out": folder})
			done = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script)], capture_output=True, text=True)
			assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
			cls.before, cls.after = json.loads((Path(folder) / "seen.json").read_text())

	def gone(self, name):
		left, out = [middle for middle, _ in self.after[name]], []
		for middle, _ in self.before[name]:
			if middle in left:
				left.remove(middle)
			else:
				out.append(middle)
		return out

	def test_hidden_faces_go(self):
		# the whole of the box inside, and the foot of the one on top; not the wall's top round it
		self.assertEqual((len(self.gone("wall")), len(self.before["wall"])), (7, 18))
		self.assertIn([0.0, 0.0, 2.0], self.gone("wall"))
		self.assertIn([0.0, 0.0, 2.0], [middle for middle, _ in self.after["wall"]])

	def test_what_moves_uncovers(self):
		self.assertEqual((self.gone("tray"), self.gone("lid")), ([], []))

	def test_normals_stay(self):
		self.assertGreater(len(self.gone("ball")), 24 * 5 - 1)   # its lower half, whose faces its edge at the box shares
		for name, faces in self.after.items():
			for middle, ways in faces:
				was = [w for at, w in self.before[name] if at == middle]
				self.assertTrue(any(max(abs(a - b) for p, q in zip(w, ways) for a, b in zip(p, q)) < 0.01 for w in was), (name, middle))


if __name__ == "__main__":
	unittest.main()
