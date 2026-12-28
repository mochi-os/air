# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The clean-up, before the sheets are laid: which faces nobody can see, however
# her mounts, radars, doors and lids stand (../shown.py looks), and the rest in
# fewer triangles for the same shape (../fewer.py). numpy; Blender traces the
# looking, and the simplifier runs sandboxed.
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

OFF = 0.0005   # metres a surface may move: her thinnest fittings lie a few millimetres over what carries them, and at 0.002 crossed it
FINE = {"glass": 0.0002, "rail": 0, "net": 0}   # by paint: what is drawn plain, its shine showing its shape; long wires are left alone, since any move twists them
WORST = 2.0   # times that, the furthest any place may lie from where it was
FAR = 400.0   # metres a line must go to be out in the open: she is hollow, and a line can run her whole length inside her
LEAST, THIN = 2e-9, 2e-5   # twice the area of the least face kept, square metres, and its least height, metres: less is gone once written in 32 bits
BATCH = 100000   # triangles looked at in one go: Cycles holds about 190 bytes a texel
# How she can stand: degrees each mount and radar is trained from rest, as far as it goes, how far through its elevation, how
# far her doors are open, what is off (the game opens a lid of its own before a missile leaves), and how far through its
# elevation what looks out beside a gun's barrels stands, which moves apart from them
POSES = (
	(0, None, 0.0, (), None),
	(70, 1.0, 1.0, ("lids",), 0.0),
	(-70, 0.0, 0.5, ("lids",), 1.0),
	(140, 0.5, 0.2, (), 0.5),
	(-140, 1.0, 0.8, ("lids",), 1.0),
)
DOORS = ("hangar_", "boat_", "torpedo_")
EYES = ("cannon_dish_", "cannon_sight_")


def posed(soup, pose, joints):
	# Every triangle's corners as she stands in a pose
	train, part, door, _, eyes = pose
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
				axis, hinge = np.array(joint["axis"], float), np.array(hinge, float)
				if name.startswith(DOORS):
					value = np.interp(door, keys[:, 0], keys[:, 1])
				elif name.endswith("_elevation"):
					share = eyes if name.startswith(EYES) else part
					value = 0.0 if share is None else keys[0, 1] + share * (keys[-1, 1] - keys[0, 1])
				elif name.endswith("_turn"):
					value = math.radians(train)
				else:
					value = np.clip(math.radians(train), *sorted((keys[0, 1], keys[-1, 1])))
				if joint["motion"] == "scale":
					own = np.diag(np.where(axis > 0, value, 1.0))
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
	# The same shape in fewer triangles: a face keeps its paint, and the piece of the ship its island lies in. What
	# looks out beside the gun's barrels is left as it is: curved shells a millimetre or two apart
	soup.patch = atlas.pieces(soup).tolist()
	before = len(soup.node)
	soup.level = [0] * before
	fewer.held(soup, np.array([0 if n.startswith(EYES) else FINE.get(p, OFF) for n, p in zip(soup.node, soup.paint)]), WORST, folder or os.environ.get("TYPE055_SCRATCH"), tell)
	del soup.patch
	twice = np.linalg.norm(np.cross(soup.places[:, 1] - soup.places[:, 0], soup.places[:, 2] - soup.places[:, 0]), axis=1)
	atlas.taken(soup, twice > np.maximum(LEAST, THIN * np.linalg.norm(soup.places - np.roll(soup.places, -1, 1), axis=2).max(1)))
	soup.level = list(atlas.flats(soup)[0])
	tell(f"{len(soup.node)} triangles, from {before}", flush=True)
	return soup
