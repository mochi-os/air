# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How narrow an island of an atlas is, for a build that widens those too thin
# to hold a texel (stretched() in bombs, racks and rockets). Blender's own
# convex_hull_2d (5.0) leaves a corner out of some right-angled triangles, and
# such an island then measures as a line.
import math


def outline(points):
	# The corners of the points' convex outline in order round it, those on a
	# straight side left out (within what a float leaves of it)
	points = sorted(set((float(x), float(y)) for x, y in points))
	if len(points) < 3:
		return points

	def side(points):
		kept = []
		for p in points:
			while len(kept) > 1 and (kept[-1][0] - kept[-2][0]) * (p[1] - kept[-2][1]) - (kept[-1][1] - kept[-2][1]) * (p[0] - kept[-2][0]) < 1e-12:
				kept.pop()
			kept.append(p)
		return kept[:-1]
	return side(points) + side(points[::-1])


def narrowest(points):
	# (width, direction, start): the points' least width over every direction,
	# the way it runs across them as a unit (x, y), and where along that way
	# they begin
	corners = outline(points)
	best = 0.0, (1.0, 0.0), corners[0][0]
	if len(corners) < 2:
		return best
	found = math.inf
	for a, b in zip(corners, corners[1:] + corners[:1]):
		long = math.hypot(b[0] - a[0], b[1] - a[1])
		way = (a[1] - b[1]) / long, (b[0] - a[0]) / long
		reach = [way[0] * x + way[1] * y for x, y in corners]
		if max(reach) - min(reach) < found:
			found = max(reach) - min(reach)
			best = found, way, min(reach)
	return best
