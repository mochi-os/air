# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Hairlines in the skin: pixels that look past two neighbours lying in one surface,
# listed by the pieces either side, from 24 views all round:
#   cracks.py [N OF] [drive=value ...] [--all] [--scene KEPT.pickle]
# N OF takes every OFth view from the Nth, to run several beside one another. Without
# --all, pieces of two nodes (a door and its frame) are left out: they part by design.
import collections
import math
import pickle
import sys

import numpy as np

import clear
import look

LEAVE = ("pylon_", "tank_", "rack_", "rail_", "pilot", "cockpit")
VIEWS = [(a, e) for e in (-40, -8, 25, 60) for a in (15, 60, 90, 120, 165, -90)]
WIDE, HIGH, AWAY, MIDDLE = 2400, 1500, 52, np.array([10.8, 0.6, 0])
LEVEL, DEEP, LEAST = 0.04, 0.02, 4      # how near one another the neighbours lie, how far past them the pixel looks, and how many make a finding


def main():
	words = [a for a in sys.argv[1:] if a != "--all"]
	scene = None
	if "--scene" in words:
		k = words.index("--scene")
		scene, words = words[k + 1], words[:k] + words[k + 2 :]
	pose = {k: float(v) for k, v in (w.split("=") for w in words if "=" in w)}
	first, step = ([int(w) for w in words if "=" not in w] or [0, 1])[:2]
	nodes, rig = pickle.load(open(scene, "rb")) if scene else look.built()
	nodes = {k: v for k, v in nodes.items() if not k.startswith(LEAVE)}
	corner, colour = look.soup(nodes, rig, pose)
	names = [f"{name}/{clear.plain(island)}" for name, part in nodes.items() for face, island in zip(part.faces, part.islands) for _ in face[2:]]
	if len(names) != len(corner):
		sys.exit("a hidden node's faces were left out of the drawing: name it in LEAVE")
	found = collections.defaultdict(list)
	for azimuth, elevation in VIEWS[first::step]:
		a, e = math.radians(azimuth), math.radians(elevation)
		eye = MIDDLE + AWAY * np.array([-math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
		ahead = (MIDDLE - eye) / AWAY
		right = np.cross(ahead, [0, 1, 0])
		right /= -np.linalg.norm(right)
		up = np.cross(ahead, right)
		up *= np.sign(up[1]) or 1
		focal = WIDE * 85 / 36

		def project(p):
			d = p - eye
			deep = d @ ahead
			return np.stack([WIDE / 2 + focal * (d @ right) / deep, HIGH / 2 - focal * (d @ up) / deep], 1), deep

		look.draw(corner, colour, project, eye, (WIDE, HIGH))
		shown = look.draw.map
		far = np.where(shown >= 0, look.draw.near, 1e3)
		for down, across in ((1, 0), (0, 1)):
			middle = slice(down, HIGH - down), slice(across, WIDE - across)
			one, two = (slice(0, HIGH - 2 * down), slice(0, WIDE - 2 * across)), (slice(2 * down, HIGH), slice(2 * across, WIDE))
			past = (shown[one] >= 0) & (shown[two] >= 0) & (np.abs(far[one] - far[two]) < LEVEL) & (far[middle] - np.maximum(far[one], far[two]) > DEEP)
			for y, x in zip(*np.nonzero(past)):
				i, j, k = shown[one][y, x], shown[two][y, x], shown[middle][y, x]
				found[tuple(sorted((names[i], names[j])))].append((corner[i].mean(0), names[k] if k >= 0 else "sky", (azimuth, elevation)))
	common = lambda items: collections.Counter(items).most_common(1)[0][0]
	for (a, b), marks in sorted(found.items(), key=lambda x: -len(x[1])):
		if len(marks) < LEAST or "--all" not in sys.argv and a.split("/")[0] != b.split("/")[0]:
			continue
		low, high = np.min([m[0] for m in marks], 0), np.max([m[0] for m in marks], 0)
		print(f"{len(marks):4d} {a:32} {b:32} s {low[0]:.2f}-{high[0]:.2f} h {low[1]:.2f}-{high[1]:.2f} z {low[2]:.2f}-{high[2]:.2f} sees {common([m[1] for m in marks])} from {common([m[2] for m in marks])}")


if __name__ == "__main__":
	main()
