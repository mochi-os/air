# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The clean-up, before the sheets are laid: which faces nobody can see, however
# her mounts, radars, doors and lids stand (../shown.py looks), and the rest in
# fewer triangles for the same shape (../fewer.py). numpy; Blender traces the
# looking and measures how far the shape moved, and the simplifier runs sandboxed.
import math
import os
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))
import atlas
import fewer
import points
import shape
import shown

OFF = 0.002   # metres a surface may move: under a pixel from two metres away
FINE = {"glass": 0.0005, "badge": 0.0005, "rail": 0.0005}   # by paint: what is looked at closest, is drawn plain, or is thin
WORST = 2     # times that, the furthest any place may lie from where it was
FAR = 400.0   # metres a line must go to be out in the open: she is hollow, and a line can run her whole length inside her
LEAST = 2e-9   # twice the area of the least face kept, square metres
BATCH = 100000   # triangles looked at in one go: Cycles holds about 190 bytes a texel
# How she can stand: degrees each mount and radar is trained from rest, how far through its elevation, how far the
# hangar's door is open, and what is off: the game hides the caps, and opens a lid before a missile leaves
POSES = (
	(0, None, 0.0, ()),
	(70, 1.0, 1.0, ("caps",)),
	(-70, 0.0, 0.5, ("lids", "caps")),
	(140, 0.5, 0.2, ("caps",)),
	(-140, 1.0, 0.8, ("lids", "caps")),
)


def posed(soup, pose, joints):
	# Every triangle's corners as she stands in a pose
	train, part, door, _ = pose
	node, out = np.array(soup.node), soup.places.copy()
	made = {}

	def stands(name):
		# (turn, shift) of a node: a place at rest goes to turn @ it + shift
		if name not in made:
			parent, hinge = soup.nodes[name]
			turn, shift = stands(parent) if parent else (np.eye(3), np.zeros(3))
			joint = joints.get(name)
			if joint:
				keys = np.array(joint["keys"], float)
				if name.startswith("hangar"):
					value = np.interp(door, keys[:, 0], keys[:, 1])
				elif name.startswith(("rudder_", "stabiliser_")):   # no further than each turns
					value = np.interp(train, keys[:, 0], keys[:, 1])
				elif name.endswith("_elevation"):
					value = 0.0 if part is None else keys[0, 1] + part * (keys[-1, 1] - keys[0, 1])
				else:
					value = math.radians(train)
				axis, hinge = np.array(joint["axis"], float), np.array(hinge, float)
				if joint["motion"] == "slide":
					shift = shift + turn @ (axis * value)
				else:
					own = shape.turn(axis / np.linalg.norm(axis), math.degrees(value))
					shift = shift + turn @ (hinge - own @ hinge)
					turn = turn @ own
			made[name] = turn, shift
		return made[name]
	for name in dict.fromkeys(soup.node):
		turn, shift = stands(name)
		mine = node == name
		out[mine] = out[mine] @ turn.T + shift
	return out


def seen(soup, folder=None, tell=print):
	# Whether to keep each triangle. The patterns the engine copies lie inside the hull, and are kept whole
	node = np.array(soup.node)
	copied = np.array([n.startswith(atlas.PATTERNS) for n in soup.node])
	out, joints = copied.copy(), points.joints()
	for pose in POSES:
		off = copied | np.isin(node, pose[3])
		places, left = posed(soup, pose, joints), np.flatnonzero(~out & ~off)
		for some in np.array_split(left, math.ceil(len(left) / BATCH) or 1):
			asked = np.zeros(len(out), bool)
			asked[some] = True
			out |= shown.looked(places, asked, ~off, folder, FAR)
		tell(f"unseen: {int((~out).sum())} of {len(out)} left at {pose[0]} degrees", flush=True)
	return shown.ringed(soup.places, out)


def thinner(soup, folder=None, tell=print):
	# The same shape in fewer triangles: a face keeps its paint, and the piece of the ship its island lies in
	soup.patch = atlas.pieces(soup).tolist()
	before = len(soup.node)
	soup.level = [0] * before
	fewer.held(soup, [FINE.get(p, OFF) for p in soup.paint], WORST, folder or os.environ.get("TYPE45_SCRATCH"), tell)
	del soup.patch
	soup.level = [0] * len(soup.node)
	# as the file will hold them: rounded, from their node's hinge
	at = (soup.places - np.array([soup.nodes[n][1] for n in soup.node])[:, None]).astype(np.float32).astype(float)
	atlas.taken(soup, np.linalg.norm(np.cross(at[:, 1] - at[:, 0], at[:, 2] - at[:, 0]), axis=1) > LEAST)
	soup.level = list(atlas.flats(soup)[0])
	tell(f"{len(soup.node)} triangles, from {before}", flush=True)
	return soup
