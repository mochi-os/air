# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35B's turning pipe (facts.json `swivel`): three bearings between four lengths of pipe. The first bearing is square to the
# engine's line; the second and third are cut across it at a slope, one leaning back and the other forward, so that the length
# between them is a wedge. Turning the wedge half round, and what follows it back by as much, bends the pipe by four slopes; the first
# bearing takes out the sideways lean the pipe has on the way. In the measuring frame. numpy only.
import numpy as np

import airframe
from solids import turning

F = airframe.FACTS.get("swivel")
AFT = np.array([1.0, 0, 0])


def bearings(slope):
	# What each bearing turns about, at rest
	s = np.radians(slope)
	return AFT, np.array([np.cos(s), 0, -np.sin(s)]), np.array([np.cos(s), 0, np.sin(s)])


def way(turns, slope):
	# Which way the pipe's end points with its bearings turned, radians
	a, b, c = (turning(axis, angle) for axis, angle in zip(bearings(slope), turns))
	return a @ b @ c @ AFT


def turned(bend, slope):
	# The bearings' turns, radians, that point the pipe's end `bend` degrees down from straight aft
	most = 4 * slope
	if not 0 <= bend <= most:
		raise ValueError(f"a pipe cut at {slope} degrees bends {most} at most, not {bend}")
	if bend == 0:
		return 0.0, 0.0, 0.0
	low, high = 0.0, np.pi
	for _ in range(60):
		half = (low + high) / 2
		if way((0.0, half, -half), slope)[0] > np.cos(np.radians(bend)):
			low = half
		else:
			high = half
	w = way((0.0, low, -low), slope)
	lean = float(np.arctan2(w[1], -w[2]))
	return min((lean, -lean), key=lambda angle: way((angle, low, -low), slope)[1] ** 2), low, -low


def keys(slope, most):
	# Each bearing's turn against the pipe's bend: [[bend, radians], ...] for each. The first bearing stands a quarter turn round as
	# soon as the pipe bends at all, so it makes that turn over the first few degrees, where the lean it leaves is too small to see
	bends = [0.0, 4.0, 8.0, *np.linspace(15, most, 14)]
	rows = [turned(b, slope) for b in bends]
	return [[[round(float(b), 3), round(r[k], 5) + 0.0] for b, r in zip(bends, rows)] for k in range(3)]
