# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How the Typhoon's joints move, in the working frame of airframe.py. A part is
# drawn in the pose its photos show it in (`built`, a value of its drive); rest()
# carries it back to where every drive stands at 0, as the game's file wants it,
# and posed() moves a rested model for a look. numpy only.
import numpy as np


def turning(axis, angle):
	x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k


def moved(joint, value):
	# A joint's own motion at a value of its drive: (turn, shift) with place -> turn @ place + shift
	out = float(np.interp(value, *np.array(joint["keys"], float).T))
	at, axis = np.asarray(joint["at"], float), np.asarray(joint["axis"], float)
	if joint["motion"] == "rotate":
		turn = turning(axis, out)
		return turn, at - turn @ at
	return np.eye(3), axis / np.linalg.norm(axis) * out


def chained(joints, name, values, found):
	# The whole motion of a node, its parents' included, `values` a function joint -> its drive's value
	if name is None or name not in joints:
		return np.eye(3), np.zeros(3)
	if name not in found:
		joint = joints[name]
		turn, shift = chained(joints, joint["parent"], values, found)
		if joint.get("motion") in ("rotate", "slide"):
			own, by = moved(joint, values(joint))
			turn, shift = turn @ own, turn @ by + shift
		found[name] = turn, shift
	return found[name]


def rest(parts, joints):
	# The model with every drive at 0: (vertices by node, joints). Joints and faces come drawn at each joint's `built`
	done, carried = {}, {}

	def settle(name):
		if name is None:
			return np.eye(3), np.zeros(3)
		if name not in carried:
			joint = dict(joints[name])
			turn, shift = settle(joint["parent"])
			joint["at"] = turn.T @ (np.asarray(joint["at"], float) - shift)
			if "axis" in joint:
				joint["axis"] = turn.T @ np.asarray(joint["axis"], float)
			done[name] = joint
			if joint.get("motion") in ("rotate", "slide"):   # keys counted from where the joint stands at 0, so rest is no motion
				start = float(np.interp(0.0, *np.array(joint["keys"], float).T))
				joint["keys"] = [[float(a), round(float(b) - start, 6)] for a, b in joint["keys"]]
				own, by = moved(joint, joint.get("built", 0.0))
				turn, shift = turn @ own, turn @ by + shift
			carried[name] = turn, shift
		return carried[name]

	out = {}
	for name in joints:
		settle(name)
	for name, part in parts.items():
		turn, shift = settle(name) if name in joints else (np.eye(3), np.zeros(3))
		out[name] = (np.array(part.vertices) - shift) @ turn
	return out, done


def posed(vertices, joints, drives):
	# The rested model's vertices moved to a pose: drives {drive: value}, 0 where not given; what a joint hides is left out
	found = {}
	values = lambda joint: drives.get(joint.get("drive"), 0.0)
	out = {}
	for name, v in vertices.items():
		at, hidden = name, False
		while at in joints:
			joint = joints[at]
			if joint.get("motion") == "show" and np.interp(values(joint), *np.array(joint["keys"], float).T) < 0.5:
				hidden = True
			at = joint["parent"]
		if not hidden:
			turn, shift = chained(joints, name, values, found)
			out[name] = v @ turn.T + shift
	return out


def eased(end, count=17, start=0.0):
	# Keys that ease a whole travel from 0 to `end` over a drive's 0 to 1
	t = np.linspace(0, 1, count)
	return [[round(float(a), 5), round(float(start + (end - start) * a * a * (3 - 2 * a)), 6)] for a in t]


def late(end, start=0.25, count=17):
	# The same, held at 0 until `start` of the drive has passed: what waits for its door
	return [[0.0, 0.0]] + [[float(start + (1 - start) * a), b] for a, b in eased(end, count)] if start else eased(end, count)


def early(end, by=0.45, count=17):
	# The same over the first part of the drive: a door clear before what it covers comes through it
	t = np.linspace(0, 1, count)
	k = np.clip(t / by, 0, 1)
	return [[round(float(a), 5), round(float(end * q * q * (3 - 2 * q)), 6)] for a, q in zip(t, k)]


def passing(end, by=0.18, count=17):
	# A door open only while something passes: eased open over the first `by` of the drive and shut again over its last
	return [[round(a * by, 5), b] for a, b in eased(end, count)] + [[round(1 - a * by, 5), b] for a, b in eased(end, count)[::-1]]


def elbow(a, b, first, second, axis, bend):
	# The knee of two links from `a` and `b`, of lengths first and second, in the plane square to `axis`; bend 1 or -1 picks its side
	a, b, axis = (np.asarray(v, float) for v in (a, b, axis))
	axis = axis / np.linalg.norm(axis)
	reach = b - a
	reach = reach - axis * (reach @ axis)
	d = np.linalg.norm(reach)
	if d > first + second or d < abs(first - second):
		raise ValueError(f"the links do not reach: {d:.0f} between ends, {first:.0f} and {second:.0f} long")
	along = reach / d
	x = (first ** 2 - second ** 2 + d * d) / (2 * d)
	return a + along * x + np.cross(axis, along) * bend * np.sqrt(first ** 2 - x * x)
