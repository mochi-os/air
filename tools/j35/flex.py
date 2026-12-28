# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The wing's bend under load (facts `flex`), in the engine's axes: x forward, y up, z to starboard, metres. Whatever is
# skin of the wing takes it as a shape key, `flex`, which holds 1 g's worth. A hinged surface, the folding panel and a
# pylon with all it carries each ride a joint of their own, `flex_<name>`, that carries them along as one stiff piece;
# a surface's key then holds what that leaves, so that its hinge line stays on the wing's. After tools/f35/flex.py.
# numpy only.
import numpy as np

from airframe import FACTS

F = FACTS["flex"]
ROOT, TIP, LOADS = F["root"], F["tip"], F["loads"]
RISE = F["rise"] / F["at"]
ORIGIN = 10.5
KEY = {"flex": {"drive": "load", "keys": [[v, v] for v in LOADS]}}
SIDES = ("left", "right")
PANELS = [f"wing_{side}" for side in SIDES]
HINGED = [f"{name}_{side}" for name in ("flap_leading_inner", "flap_trailing", "flap_leading_outer", "aileron") for side in SIDES]
BENT = ["body", *PANELS, *HINGED]      # what takes the key


def ahead(p):
	# A place in the facts' frame (aft, up, out) in the engine's axes
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], p[..., 1], p[..., 2]], -1)


def rise(p):
	# How far the wing lifts there at 1 g, and how steeply along the span: none for the body, nor the fins, which lean out past the wing's root above it
	out = np.where(p[..., 1] < F["top"], np.clip(np.abs(p[..., 2]) - ROOT, 0, None), 0.0) / (TIP - ROOT)
	return RISE * out ** 2, 2 * RISE * out / (TIP - ROOT) * np.sign(p[..., 2])


def bent(p, load=1.0):
	p = np.array(p, float)
	p[..., 1] += load * rise(p)[0]
	return p


def riding(p, hinge):
	# The turn about the hinge's place and the slide that best carry a stiff piece along at 1 g
	a = np.asarray(p, float).reshape(-1, 3)
	b = bent(a)
	u, _, v = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
	turn = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
	return turn, b.mean(0) + turn @ (hinge - a.mean(0)) - hinge


def standing(p, hinge):
	# The same for what hangs square from the wing, too tall and narrow for its corners to tell: the wing's own lift and slope where its top meets it
	p = np.asarray(p, float).reshape(-1, 3)
	foot = np.array([p[:, 0].mean(), p[:, 1].max(), p[:, 2].mean()])
	lift, slope = rise(foot)
	c, s = np.cos(np.arctan(slope)), np.sin(np.arctan(slope))
	turn = np.array([[1, 0, 0], [0, c, s], [0, -s, c]])
	return turn, foot + [0, lift, 0] + turn @ (hinge - foot) - hinge


def about(turn):
	# A small turn's axis and angle
	twist = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / 2
	return twist / np.linalg.norm(twist), float(np.arcsin(np.linalg.norm(twist)))


def join(rig, corners, joint):
	# The bend's joints laid over the jet's own. corners: {node: its points, engine's axes}; joint: the maker of one
	moved = {}

	def over(name, at, parent):
		hinge = ahead(at)
		turn, slide = standing(corners[name], hinge) if name.startswith("pylon_") else riding(corners[name], hinge)
		moved[name] = turn, hinge, slide
		if parent:      # what the panel it hangs on does not already do
			held, where, by = moved[parent]
			slide, turn = held.T @ (hinge + slide - where - by) - (hinge - where), held.T @ turn
		(axis, angle), far = about(turn), float(np.linalg.norm(slide))
		way = lambda v: [round(float(c), 6) + 0.0 for c in v]
		rig[f"flex_{name}"] = joint({"motion": "bend", "axis": way(axis), "direction": way(slide / far), "drive": "load", "keys": [[v, round(v * angle, 7), round(v * far, 7)] for v in LOADS]}, at, parent)

	for name in [*PANELS, *HINGED]:
		over(name, rig[name].origin, rig[name].parent)
		rig[name].parent = f"flex_{name}"
		rig[name].entry = rig[name].entry | {"morphs": KEY}
	for name in [n for n in rig if n.startswith("pylon_")]:
		over(name, rig[name].origin, rig[name].parent)
		number = name.split("_")[1]
		for own in [n for n in rig if n.split("_")[0] in ("pylon", "launcher", "rack") and n.split("_")[1] == number]:
			rig[own].parent = f"flex_{name}"
	rig["body"] = joint({"motion": "morph", "morphs": KEY}, [ORIGIN, 0, 0], None)
	return rig


def carried(rig, name):
	# Where the joints put a node at 1 g: how it is turned, and its origin
	own = rig[name]
	turn, at, home = carried(rig, own.parent) + (ahead(rig[own.parent].origin),) if own.parent else (np.eye(3), np.zeros(3), np.zeros(3))
	at = at + turn @ (ahead(own.origin) - home)
	if own.entry and own.entry["motion"] == "bend":
		top, angle, far = own.entry["keys"][-1]
		axis = np.array(own.entry["axis"]) / np.linalg.norm(own.entry["axis"])
		at = at + turn @ np.array(own.entry["direction"]) * far / top
		turn = turn @ (np.eye(3) + np.sin(angle / top) * skew(axis) + (1 - np.cos(angle / top)) * skew(axis) @ skew(axis))
	return turn, at


def skew(a):
	return np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])


def key(rig, name, p):
	# Where the key puts a node's points (engine's axes, whole jet's frame at rest) at 1 g, so that with its joints they lie as the wing bends
	turn, at = carried(rig, name)
	return (bent(p) - at) @ turn + ahead(rig[name].origin)
