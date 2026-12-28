# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The clean-up, before the sheets are laid: which faces nobody can see, however
# her mounts, radars, doors and lids stand (../shown.py looks), and the rest in
# fewer triangles for the same shape (../fewer.py). numpy; Blender traces the
# looking, and the simplifier runs sandboxed.
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE, HERE.parent) if str(p) not in sys.path]
import atlas  # noqa: E402
import fewer  # noqa: E402
import points  # noqa: E402
import shape  # noqa: E402
import sheets  # noqa: E402
import shown  # noqa: E402

OFF = 0.002   # metres a surface may move: under a pixel from two metres away
WORST = 2.0   # and no place on it further than this many times that
FINE = {"glass": 0.0005, "lights": 0.0005, "rail": 0.001, "net": 0.0}   # by paint: what is thin itself, or drawn plain
BOW = (48.0, -1.0)   # her bow under water, forward of the one and below the other: left alone, as slivers of its long faces fold under the keel
FAR = 400.0   # metres a line must go to be out in the open: she is hollow, and a line can run her whole length inside her
LEAST = 2e-9   # twice the area of the least face kept, square metres
BATCH = 100000   # triangles looked at in one go: Cycles holds about 190 bytes a texel
COPIED = tuple(atlas.PATTERNS.values())   # what the engine copies, which lies inside her hull
# How she can stand: degrees each mount and radar is turned from rest, how far through its elevation, how far her
# hangar's doors are open, and what is off: the game opens a lid before a missile leaves
POSES = (
	(0, None, 0.0, ()),
	(70, 1.0, 1.0, ()),
	(-70, 0.0, 0.5, ("lids",)),
	(140, 0.5, 0.2, ()),
	(-140, 1.0, 0.8, ("lids",)),
)


def posed(soup, pose, joints):
	# Every triangle's corners as she stands in a pose
	turned, part, door, _ = pose
	node, out, made = np.array(soup.node), soup.places.copy(), {}

	def stands(name):
		# (turn, shift) of a node: a place at rest goes to turn @ it + shift
		if name not in made:
			parent, hinge = soup.nodes[name]
			turn, shift = stands(parent) if parent else (np.eye(3), np.zeros(3))
			joint = joints.get(name)
			if joint:
				keys, axis, hinge = np.array(joint["keys"], float), np.array(joint["axis"], float), np.array(hinge, float)
				if joint["motion"] == "scale":
					own = np.diag(1 + axis * (np.interp(door, keys[:, 0], keys[:, 1]) - 1))
				elif name.endswith("_elevation"):
					own = shape.turn(axis / np.linalg.norm(axis), 0.0 if part is None else math.degrees(keys[0, 1] + part * (keys[-1, 1] - keys[0, 1])))
				else:
					far = 35 if name.startswith("rudder_") else 360   # a rudder goes no further than its stops
					own = shape.turn(axis / np.linalg.norm(axis), max(-far, min(far, turned)))
				shift = shift + turn @ (hinge - own @ hinge)
				turn = turn @ own
			made[name] = turn, shift
		return made[name]
	for name in dict.fromkeys(soup.node):
		turn, shift = stands(name)
		mine = node == name
		out[mine] = out[mine] @ turn.T + shift
	return out


def fronted(soup, asked, folder=None):
	# Which of these faces of the fixed ship show past fronts alone. To a line traced, a face hides what lies behind it
	# from either side; the game draws one side, and looks through the other
	fixed, (_, size) = np.isin(soup.node, atlas.FIXED), sheets.flats(soup)
	left = np.flatnonzero(asked & fixed & (size > sheets.SMALL))
	if not len(left):
		return left
	return left[sheets.seen(soup, left, np.flatnonzero(fixed & (size > 0.1) & ~np.isin(soup.wears, atlas.PLAIN)), folder)[left]]


def seen(soup, folder=None, tell=print):
	# Whether to keep each triangle: one that shows in some pose, and what the engine copies, whole
	node = np.array(soup.node)
	copied = np.isin(node, COPIED)
	out, joints = copied.copy(), points.joints(points.mounts())
	for pose in POSES:
		off = copied | np.isin(node, pose[3])
		places, left = posed(soup, pose, joints), np.flatnonzero(~out & ~off)
		for some in np.array_split(left, math.ceil(len(left) / BATCH) or 1):
			asked = np.zeros(len(out), bool)
			asked[some] = True
			out |= shown.looked(places, asked, ~off, folder, FAR)
		tell(f"{int((~out).sum())} of {len(out)} not seen yet, turned {pose[0]} degrees")
	again = fronted(soup, ~out, folder)
	if len(again):
		out[again] = True
		near = np.round(soup.places[again].mean(1) / 2).astype(int)
		where, count = np.unique(near, axis=0, return_counts=True)
		tell(f"{len(again)} kept that show past a face's back, by place {[(int(c), (w * 2).tolist()) for w, c in sorted(zip(where, count), key=lambda p: -p[1])[:16]]}")
	return shown.ringed(soup.places, out)


def thinner(soup, folder=None, tell=print):
	# The same shape in fewer triangles: a face keeps its paint, its sheet and the stretch of the ship its island lies in.
	# The marks are left alone, since every ship's lie on the same faces
	soup.patch, before = atlas.pieces(soup).tolist(), len(soup.node)
	bow = (np.array(soup.node) == "hull") & (soup.places[..., 0].min(1) > BOW[0]) & (soup.places[..., 1].max(1) < BOW[1])
	fewer.held(soup, np.where(bow | (np.array(soup.wears) == "marks"), 0.0, [FINE.get(p, OFF) for p in soup.paint]), WORST, folder, lambda text, **_: tell(text))
	del soup.patch
	sheets.taken(soup, np.linalg.norm(np.cross(soup.places[:, 1] - soup.places[:, 0], soup.places[:, 2] - soup.places[:, 0]), axis=1) > LEAST)
	tell(f"{len(soup.node)} triangles, from {before}")
	return soup
