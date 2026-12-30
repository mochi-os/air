# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds a build in fewer faces, of the jet or a missile, to the whole one (--whole): both are drawn from all round and compared a
# pixel at a time, by the F-16's tool (../f16/same.py), which says what it looks for. The jet at rest with its stores, with
# everything that opens open and none, half way there, its wheels up and its wings torn off; a missile at rest, with its fins turned.
#
# usage: python3 -B same.py WHOLE.glb FEWER.glb POINTS.json [--pixel 0.005] [--view K/N] [--rest]     (some of the views, to run them side by side)
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import check  # noqa: E402  (this folder's, before the F-16's own of that name)
import unseen  # noqa: E402

spec = importlib.util.spec_from_file_location("falcon_same", HERE.parent / "f16" / "same.py")
same = importlib.util.module_from_spec(spec)
spec.loader.exec_module(same)
SHUT = ("wells",) + unseen.LEGS      # what the game leaves out while the doors are shut (joints.ts BAYS): the whole build has no node `wells`, so a gap they show through is found
JET = {"stores": ({"stores": 1.0}, SHUT), "open": (unseen.legs(1.0) | unseen.AWAY | unseen.OPEN, ()), "half": (unseen.legs(0.5) | unseen.BACK | unseen.partway(unseen.OPEN, 0.5), ()), "torn": ({}, unseen.TORN + SHUT)}      # its stores show only while asked for
MISSILE = {"rest": ({}, ()), "turned": ({"control": 0.5}, ())}
drawn = same.faces


class Built:
	def __init__(self, path, document, _=False):
		self.model, self.joints, self.document = check.verify.Model(path), check.verify.joints(document), document


def faces(built, drives, gone):
	# Every triangle as it stands, without the nodes whose names begin so and all that hangs on them
	unseen.chained = lambda joints, _: {n for n in joints if gone and unseen.riding(joints, n, gone)}
	built.document["points"].setdefault("sheds", {})
	return drawn(built, drives, bool(gone))


if __name__ == "__main__":
	same.check.Built, same.faces = Built, faces
	same.POSES = JET if json.loads(Path(sys.argv[3]).read_text())["points"].get("sheds") else MISSILE
	same.main()
