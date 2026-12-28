# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the tanker nobody can see, so that the build leaves them out: those no line of sight from the open air
# reaches, however its gear, doors, surfaces, reversers and boom stand, and whatever has been shot off it, the pieces
# that fall included. The cameras' clear domes hide nothing, and stay. ../shown.py looks, in a process of its own: it and
# this folder each have a sheets.py. After the F-22's.
#
# usage: python3 unseen.py POSES.npz OUT.npy (kept() runs it)
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SPREAD = 100.0     # metres between the pieces of one shot apart, so that none hides another
CLEAR = ("clear",)
NEAR, DOOR = 0.0025, 0.012     # metres between a face and its twin's on the other side: each may have moved 1 mm, and the doors are cut from a skin that is up to 10 mm off its twin
GEAR = {"gear.nose": 1.0, "gear.main": 1.0}
STANDS = GEAR | {"oleo.nose": 0.16, "oleo.left": 0.49, "oleo.right": 0.49}
# The surfaces at their ends, one way and the other, and so the boom
AWAY = {"aileron.left": 0.436, "aileron.right": -0.436, "spoiler.left": 1.047, "spoiler.right": 0.5, "slat": 0.402, "flap": 0.558, "elevator": -0.524, "rudder": 0.524, "trim": -0.2, "reverser.left": 1.0, "reverser.right": 1.0}
BACK = {"aileron.left": -0.436, "aileron.right": 0.436, "spoiler.left": 0.5, "spoiler.right": 1.047, "slat": 0.2, "flap": 0.28, "elevator": 0.349, "rudder": -0.524, "trim": 0.035, "reverser.left": 0.5, "reverser.right": 0.5}
LOWERED = {"boom.pitch": 0.52, "boom.roll": 0.3, "boom.extend": 3.5, "boom.nozzle.pitch": 0.3, "boom.nozzle.yaw": 0.3, "boom.rudder.left": -1.047, "boom.rudder.right": 0.349}
LOWEST = {"boom.pitch": 0.96, "boom.roll": -0.3, "boom.extend": 6.4, "boom.nozzle.pitch": -0.3, "boom.nozzle.yaw": -0.3, "boom.rudder.left": 0.349, "boom.rudder.right": -1.047}
STOWED = {"stowed.left": 1.0, "stowed.right": 1.0}     # the hoses wound in
TURNED = {"fan": 0.06, "turbine": 0.35, "wheel.left": 0.4, "wheel.right": 0.4, "wheel.nose": 0.4}
# How it can stand: its drives, and whether it is in pieces
POSES = (
	(STOWED, False),
	(AWAY | LOWERED | TURNED, False),
	(BACK | LOWEST, False),
	({"boom.pitch": 0.12, "slat": 0.1, "flap": 0.1, "spoiler.left": 0.2, "spoiler.right": 0.2, "trim": -0.1, "reverser.left": 0.25, "reverser.right": 0.25}, False),
	(GEAR | {"gear.doors": 1.0}, False),
	({"gear.nose": 0.75, "gear.main": 0.75, "gear.doors": 1.0}, False),
	({"gear.nose": 0.5, "gear.main": 0.5, "gear.doors": 1.0}, False),
	({"gear.nose": 0.25, "gear.main": 0.25, "gear.doors": 1.0}, False),
	({"gear.doors": 0.4}, False),
	(STANDS | AWAY | TURNED | {"steering": 1.36}, False),
	(STANDS | STOWED | {"steering": -1.36, "oleo.left": 0.1, "oleo.right": 0.1, "oleo.nose": 0.0}, False),
	(STOWED, True),
	(AWAY | LOWERED, True),
	(BACK | LOWEST | TURNED, True),
	(STANDS | {"gear.doors": 1.0, "boom.pitch": 0.3}, True),
)


def turned(axis, angle):
	x, y, z = axis
	c, s = np.cos(angle), np.sin(angle)
	return np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s], [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s], [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])


def moved(rig, metres, drives):
	# {joint: (turn, shift, whether it is drawn)}: how these drives stand each from where it is built, metres and Blender's axes. A wing's bend, a few
	# degrees over its whole length, uncovers nothing and is left out
	out, axes = {}, lambda v: np.array([v[0], -v[2], v[1]], float)

	def stand(name):
		if name not in out:
			entry, origin, parent = rig[name]
			turn, shift, drawn = np.eye(3), np.zeros(3), True
			if entry and entry["motion"] != "morph":
				at = metres(np.array(origin, float))
				value, *slide = (float(np.interp(drives.get(entry["drive"], 0.0), *np.array(entry["keys"], float)[:, [0, k]].T)) for k in range(1, len(entry["keys"][0])))
				if entry["motion"] == "show":
					drawn = value > 0.5
				elif entry["motion"] == "slide":
					shift = axes(entry["axis"]) * value
				else:
					turn = turned(axes(entry["axis"]), value)
					shift = at - turn @ at + (axes(entry["direction"]) * slide[0] if slide else 0)
			if parent:
				above, by, shown_ = stand(parent)
				turn, shift, drawn = above @ turn, above @ shift + by, drawn and shown_
			out[name] = turn, shift, drawn
		return out[name]
	for name in rig:
		stand(name)
	return out


def pieces(rig, names, sheds):
	# The number of the piece each node goes with when it is shot apart: 0 for what flies on, and for what a piece is broken from the piece itself
	roots, out = {node: k + 1 for k, node in enumerate(sheds)}, {}
	for name in names:
		at = name
		while at is not None and at not in roots:
			at = rig[at][2] if at in rig else None
		out[name] = roots.get(at, 0)
	return out


def spread(parts, clear):
	# Every face as triangles, in Blender's metres, with its node, its face there and whether it is see-through
	corner, node, face, glass = [], [], [], []
	for i, part in enumerate(parts.values()):
		v = np.array(part.vertices, float)
		rows = [(f[0], f[j], f[j + 1]) for f in part.faces for j in range(1, len(f) - 1)]
		many = [len(f) - 2 for f in part.faces]
		corner.append(v[np.array(rows, int)].reshape(-1, 3, 3))
		node.append(np.full(len(rows), i))
		face.append(np.repeat(np.arange(len(many)), many))
		glass.append(np.repeat([f in clear for f in part.finishes], many))
	return tuple(np.concatenate(v) for v in (corner, node, face, glass))


def kept(parts, rig, metres, sheds, folder=None, tell=print, poses=POSES, clear=CLEAR):
	# {node: whether each of its faces is kept}. rig, metres: build.py's joints and its working frame's places in metres; sheds: the nodes that come away.
	# clear: the finishes that hide nothing, and stay
	corner, node, face, glass = spread(parts, clear)
	apart, given = pieces(rig, parts, sheds), {"clear": glass}
	for k, (drives, broken) in enumerate(poses):
		wrong = set(drives) - {e["drive"] for e, _, _ in rig.values() if e and "drive" in e}
		if wrong:
			raise ValueError(f"no joint takes {sorted(wrong)}")
		at, places, off = moved(rig, metres, drives), corner.copy(), np.zeros(len(node), bool)
		for i, name in enumerate(parts):
			turn, shift, drawn = at.get(name, (np.eye(3), np.zeros(3), True))
			mine = node == i
			places[mine] = places[mine] @ turn.T + shift + ([0, 0, SPREAD * apart[name]] if broken else 0)
			off[mine] = not drawn
		given[f"places{k}"], given[f"off{k}"] = places.astype(np.float32), off
	if folder:
		Path(folder).mkdir(parents=True, exist_ok=True)
	with tempfile.TemporaryDirectory(dir=folder) as place:
		source, target = Path(place) / "poses.npz", Path(place) / "seen.npy"
		np.savez(source, **given)
		python = sys.executable if "python" in Path(sys.executable).name else "python3"
		subprocess.run([python, "-B", str(HERE / "unseen.py"), str(source), str(target)], check=True, env={**os.environ, "TMPDIR": str(place)})
		seen = np.load(target)
	out = {}
	for i, (name, part) in enumerate(parts.items()):
		out[name] = np.zeros(len(part.faces), bool)
		np.logical_or.at(out[name], face[node == i], seen[node == i])
	was = -1
	while was != (was := sum(int(v.sum()) for v in out.values())):   # each may ask more of the other
		mirrored(parts, out)
		painted(parts, out)
	tell(f"unseen: {sum(int((~v).sum()) for v in out.values())} of {len(np.unique(np.stack([node, face], 1), axis=0))} faces", flush=True)
	return out


def mirrored(parts, keep):
	# A part and its twin on the other side lose the same faces, and so do the two sides of one: what a line of sight finds on either stays on both.
	# Cut into fewer faces apart, the two no longer match one for one: each face kept keeps what its middle, its corners and its edges' middles lie
	# on across from it, facing its way
	from mathutils import Vector
	from mathutils.bvhtree import BVHTree
	share = np.array([[1, 1, 1], [1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [0, 1, 1], [1, 0, 1]], float)
	share = share / share.sum(1, keepdims=True) * 0.97 + 0.01
	trees = {name: BVHTree.FromPolygons([tuple(v) for v in part.vertices], part.faces) for name, part in parts.items() if part.faces}
	was = {name: v.copy() for name, v in keep.items()}
	for name, part in parts.items():
		twin = name.replace("left", "+").replace("right", "left").replace("+", "right")
		if twin not in trees:
			continue
		for k in np.flatnonzero(was[name]):
			corners = np.array([part.vertices[i] for i in part.faces[k]], float)[:3] * [1, -1, 1]
			facing = np.cross(corners[2] - corners[0], corners[1] - corners[0])   # wound the other way, across
			for spot in share @ corners:
				for _, normal, other, _ in trees[twin].find_nearest_range(Vector(spot), DOOR if "door" in name else NEAR):
					if not keep[twin][other] and np.array(normal) @ facing > 0.9 * np.linalg.norm(facing):
						keep[twin][other] = True


def painted(parts, keep):
	# Copies of a shape share the sheet its first is painted on: a face of the first stays wherever on that sheet a copy's own shows. Cut into fewer
	# faces apart, the two no longer match one for one: each copy's face is looked for at places all over it
	share = np.array([[a, b, 6 - a - b] for a in range(7) for b in range(7 - a)]) / 6 * 0.98 + 0.02 / 3
	shows, asked = {}, {}
	for name, part in parts.items():
		for k in range(len(part.faces)):
			if part.copies[k] and keep[name][k]:
				shows.setdefault(part.islands[k], []).append(np.asarray(part.flat[k], float)[:3])
			elif not part.copies[k] and not keep[name][k]:
				asked.setdefault(part.islands[k], []).append((name, k))
	for island in shows.keys() & asked.keys():
		spots = np.unique(np.round((share @ np.array(shows[island])).reshape(-1, 2), 4), axis=0)
		for name, k in asked[island]:
			q = np.asarray(parts[name].flat[k], float)
			if len(q) != 3:
				raise ValueError(f"{name}: a face of {len(q)} corners")
			near = spots[((spots > q.min(0) - 1e-4) & (spots < q.max(0) + 1e-4)).all(1)]
			off = [np.cross(q[(i + 1) % 3] - q[i], near - q[i]) for i in range(3)]
			if len(near) and (np.all([o >= -1e-9 for o in off], 0) | np.all([o <= 1e-9 for o in off], 0)).any():
				keep[name][k] = True


def left(part, keep, normals=None):
	# A part, and the shading of its corners if it was given any, without the faces not kept
	import mesh
	out, number = mesh.Part(), {}
	for k in np.flatnonzero(keep).tolist():
		out.faces.append([number.setdefault(i, len(number)) for i in part.faces[k]])
		for field in ("finishes", "flat", "islands", "copies", "smooth"):
			getattr(out, field).append(getattr(part, field)[k])
	out.vertices = [part.vertices[i] for i in number]
	return out, None if normals is None else normals[keep]


def main():
	sys.path[:] = [str(HERE.parent)] + [p for p in sys.path if p and Path(p).resolve() != HERE]
	import shown
	source, target = sys.argv[1:]
	given = np.load(source)
	clear = given["clear"]
	seen = clear.copy()
	for k in range(sum(name.startswith("places") for name in given.files)):
		places, off = given[f"places{k}"].astype(float), given[f"off{k}"]
		if not (~seen & ~off).any():
			continue
		new = shown.looked(places, ~seen & ~off, ~clear & ~off)
		print(f"pose {k}: {int(new.sum())} more seen, {int((~seen & ~new).sum())} left", flush=True)
		seen |= new
	np.save(target, shown.ringed(given["places0"].astype(float), seen))


if __name__ == "__main__":
	main()
