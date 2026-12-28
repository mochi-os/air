# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C's exterior as gathered faces (mesh.py), one part a joint, in the jet's own frame: inches of fuselage
# station (aft), buttline (out to starboard) and waterline (up), in that order. numpy only, so it can be looked at and
# measured without Blender (look.py); build.py makes the model of it. The joints' pattern is rig.py's, and Model
# follows the F-16's exterior.py, so the jets share one build.
import numpy as np

import airframe
import mesh
import rig

SIDES = ((1, "right"), (-1, "left"))
PORT = np.array([1, -1, 1])
FACTS = airframe.FACTS
BODY = airframe.BODY
curved = airframe.curved


def framed(grid):
	"""Points as airframe.py and its fellows give them, FS, WL, BL, put in this file's order."""
	return np.asarray(grid, float)[..., [0, 2, 1]]


def steps(a, b, step):
	return np.linspace(a, b, max(2, int(np.ceil(abs(b - a) / step)) + 1))


class Model:
	# parts: {joint: Part}; joints: {name: its place, parent and motion (rig.py)}
	def __init__(self):
		self.parts, self.joints = {}, {}

	def part(self, node):
		return self.parts.setdefault(node, mesh.Part())

	def joint(self, name, at, parent=None, motion=None, axis=None, drive=None, keys=None, built=0.0):
		# A moving part's node: its hinge, the node it rides on and how it moves; `built` is the value of its drive it is drawn at
		self.joints[name] = {"at": np.asarray(at, float), "parent": parent}
		if motion:
			self.joints[name] |= {"motion": motion, "drive": drive, "keys": keys, "built": built} | ({"axis": np.asarray(axis, float) / np.linalg.norm(axis)} if axis is not None else {})
		return name

	def loft(self, node, name, rings, finish, **how):
		mesh.loft(node if isinstance(node, mesh.Part) else self.part(node), name, rings, finish, **how)

	def cap(self, node, name, ring, finish, inside, **how):
		mesh.cap(node if isinstance(node, mesh.Part) else self.part(node), name, ring, finish, inside, **how)

	def add(self, node, part):
		self.parts[node] = mesh.joining(self.part(node), part)

	def pair(self, node, name, rings, finish, inside=None, facing=None, **how):
		# A starboard sheet and its mirror image on one part
		for side, word in SIDES:
			k = np.array([1, side, 1])
			self.loft(node.format(word) if isinstance(node, str) else node, f"{name}.{word}", np.asarray(rings, float) * k, finish, inside=None if inside is None else np.asarray(inside, float) * k, facing=None if facing is None else np.asarray(facing, float) * k, **how)

	def tube(self, node, name, line, radius, finish, columns=12, ends=True, **how):
		# A round bar along a line of points; radius one or one a point
		p = np.asarray(line, float)
		r = np.broadcast_to(np.asarray(radius, float), len(p))
		way = np.gradient(p, axis=0)
		way /= np.linalg.norm(way, axis=1, keepdims=True)
		u = np.cross(way[0], np.eye(3)[np.argmin(np.abs(way[0]))])
		u /= np.linalg.norm(u)
		a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
		rings = []
		for i in range(len(p)):
			u = u - way[i] * (u @ way[i])
			u /= np.linalg.norm(u)
			v = np.cross(way[i], u)
			rings.append(p[i] + r[i] * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v))
		self.loft(node, name, rings, finish, closed=True, **how)
		if ends:
			for k, at, other in ((0, "a", 1), (-1, "b", -2)):
				self.cap(node, f"{name}.{at}", rings[k], finish if not callable(finish) else finish(0 if k == 0 else len(p) - 2, 0), p[other], copy=how.get("copy", 0))

	def box(self, node, name, middle, half, finish, axes=None, bevel=0.0, **how):
		# A block about a place, its half sizes along axes (rows; the frame's by default), its long edges bevelled
		axes = np.eye(3) if axes is None else np.asarray(axes, float)
		a, b, c = half
		k = bevel
		out = [(b - k, -c), (b, -c + k), (b, c - k), (b - k, c), (-b + k, c), (-b, c - k), (-b, -c + k), (-b + k, -c)] if k else [(b, -c), (b, c), (-b, c), (-b, -c)]
		rings = [np.asarray(middle, float) + np.array([[s, y, z] for y, z in out]) @ axes for s in (-a, a)]
		self.loft(node, name, rings, finish, closed=True, smooth=False, **how)
		self.cap(node, f"{name}.a", rings[0], finish, middle, copy=how.get("copy", 0))
		self.cap(node, f"{name}.b", rings[1], finish, middle, copy=how.get("copy", 0))


def both(ring):
	"""A half section from the keel round to the spine, with its twin: one closed ring."""
	ring = np.asarray(ring, float)
	return np.concatenate([ring, ring[..., -2:0:-1, :] * PORT], -2)


# --- body ------------------------------------------------------------------------------------------------------------
hull = airframe.Skin("body")


def mated(ring, on):
	"""A half section with its columns laid on a neighbour's coarser one, a corner of it at each of the neighbour's, so that the
	two skins share an edge and nothing shows between them."""
	ring, on = np.array(ring, float), np.asarray(on, float)
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(on, axis=0), axis=1))])
	way = np.diff(on, axis=0)
	t = np.clip(np.einsum("ijk,jk->ij", ring[:, None] - on[None, :-1], way) / (way ** 2).sum(1), 0, 1)
	off = np.linalg.norm(on[None, :-1] + t[..., None] * way - ring[:, None], axis=2)
	k = off.argmin(1)
	at = run[k] + t[np.arange(len(ring)), k] * np.diff(run)[k]
	at[0], at[-1] = run[0], run[-1]
	if len(run) > len(at):
		raise ValueError("fewer columns than the neighbour they are laid on")
	pin = np.array([int(np.abs(at - r).argmin()) for r in run])      # one column for each of its corners, and none for two
	pin = np.maximum.accumulate(pin - np.arange(len(pin))) + np.arange(len(pin))
	back = len(at) - 1 - np.arange(len(pin))[::-1]
	pin = np.minimum(pin, back)
	at = np.interp(np.arange(len(at)), pin, run)
	return np.column_stack([np.interp(at, run, on[:, c]) for c in range(3)])


def body(m):
	import canopy, gear, gun
	first, last = BODY["ends"]
	nose, middle = (framed(hull.even(s, inch)) for s, inch in ((first + 30 * np.linspace(0, 1, 26) ** 1.8, 1.5), (steps(345, 560, 3), 1.6)))
	tail = framed(hull.even(np.concatenate([steps(560, last - 30, 3), last - 30 * np.linspace(1, 0, 24)[1:] ** 1.8]), 1.6))
	fore = canopy.grid(canopy.stations(first + 30, 345))
	fore[0], fore[-1] = mated(fore[0], nose[-1]), mated(fore[-1], middle[0])
	if middle.shape[1] < tail.shape[1]:
		tail[0] = mated(tail[0], middle[-1])
	else:
		middle[-1] = mated(middle[-1], tail[0])
	skin = mesh.Part()
	m.loft(skin, "nose", both(nose), "paint", closed=True, round_=2)
	m.cap(skin, "nose.tip", both(nose)[0], "paint", (first + 20, 0, 88))
	skin = mesh.clip(skin, gun.mouth)[1]
	hood = mesh.Part()
	m.pair(hood, "fore", fore, "paint", inside=(240, 0, 90), along=2, round_=2)
	hood = canopy.fit(m, hood)
	parts = [skin, gear.openings(m, hood)]
	gear.nose_well(m, hood)
	rear = mesh.Part()
	m.pair(rear, "waist", middle, "paint", inside=(450, 0, 90), along=2, round_=2)
	m.loft(rear, "tail", both(tail), "paint", closed=True, along=2, round_=2)
	m.cap(rear, "tail.end", both(tail)[-1], "paint", (last - 20, 0, 92))
	m.add("airframe", mesh.stitched(mesh.joining(*parts, rear)))


def assemble():
	import cabin, crew, details, gear, gun, nacelle, pods, pylons, tail, wing
	m = Model()
	body(m)
	wing.fit(m)
	pods.fit(m)
	pylons.fit(m)
	gun.fit(m)
	gear.fit(m)
	gear.pod_doors(m)
	nacelle.fit(m)
	tail.fit(m)
	details.fit(m)
	cabin.aboard(m)
	crew.aboard(m)
	return m
