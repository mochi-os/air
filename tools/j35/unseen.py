# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the jet nobody can see, so that the build leaves them out: those no line of sight from the open air reaches, however
# its doors, bays, legs and surfaces stand, whatever hangs under its wings and whatever has been shot or thrown off it. Glass hides
# nothing, and stays. After tools/j20/unseen.py. ../shown.py looks, in a process of its own: it and this folder each have a sheets.py.
#
# usage: python3 unseen.py POSES.npz OUT.npy (kept() runs it)
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CLEAR = ("glass", "combiner", "windscreen")
HUNG = ("pylon_", "launcher_", "rack_", "reflector")
OUTER = ("wing_", "flap_leading_outer_", "aileron_", "pylon_1", "launcher_1")     # what comes away with a wing, at its fold; pylons 10 and 11 stay on, and are looked at in the other poses
GEAR = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
OPEN = {"bay.left": 1.0, "bay.right": 1.0, "canopy": 1.0, "probe": 1.0, "hook": 1.0, "bar": 1.0}
HALF = {"bay.left": 0.4, "bay.right": 0.7, "canopy": 0.4, "probe": 0.5, "hook": 0.5, "bar": 0.5}
AWAY = {"slat": 0.61, "trailing.left": 0.61, "trailing.right": -0.35, "aileron.left": -0.44, "aileron.right": 0.61, "stabilator.left": 0.42, "stabilator.right": -0.42, "rudder": 0.52}
BACK = {"slat": 0.3, "trailing.left": -0.35, "trailing.right": 0.61, "aileron.left": 0.61, "aileron.right": -0.44, "stabilator.left": -0.42, "stabilator.right": 0.42, "rudder": -0.52}
# How it can stand: its drives, the nodes gone, and those hung on it (none unless named)
POSES = (
	({}, (), ()),
	(GEAR | OPEN | AWAY, (), ()),
	({"gear.nose": 0.5, "gear.main": 0.5, "gear.doors": 1.0} | HALF | BACK, (), ()),
	({"gear.nose": 0.2, "gear.main": 0.25, "gear.doors": 1.0}, (), ()),
	(GEAR | {"oleo.nose": 0.2, "oleo.left": 0.31, "oleo.right": 0.31, "steering": 0.6, "fold": 1.0}, (), ("reflector",)),
	(GEAR | {"gear.doors": 0.5, "fold": 0.5}, (), ("pylon_",)),
	(GEAR | {"fold": 1.0} | BACK, (), ("pylon_", "launcher_")),
	(AWAY, (), ("pylon_", "launcher_")),
	(BACK, (), ("pylon_", "rack_")),
	(AWAY | {"bay.left": 1.0, "bay.right": 1.0}, OUTER, ("pylon_", "launcher_")),      # a wing gone
	({}, ("cockpit", "pilot"), ()),          # from its own seat, whose cockpit is a file of its own
	({}, ("canopy", "pilot"), ()),           # left by its pilot
	(None, (), ()),                          # the wings' outer halves alone, falling
	(None, (), ("pylon_", "launcher_")),
)

def spread(parts):
	# Every face as triangles, facts' frame, with its node, its face there and whether it is glass
	import parts as built
	corner, node, face, clear = [], [], [], []
	for i, part in enumerate(parts.values()):
		v = built.back(np.array(part.vertices))
		for k, f in enumerate(part.faces):
			for j in range(1, len(f) - 1):
				corner.append((f[0], f[j], f[j + 1]))
				face.append(k)
			clear += [part.finishes[k] in CLEAR] * (len(f) - 2)
		n = len(face) - len(node)
		corner[len(corner) - n :] = list(v[np.array(corner[len(corner) - n :], int)]) if n else []
		node += [i] * n
	return np.array(corner), np.array(node), np.array(face), np.array(clear)


def kept(parts, rig, folder=None, tell=print):
	# {node: whether each of its faces is kept}
	import look
	corner, node, face, clear = spread(parts)
	names = list(parts)
	of_kind = lambda kinds: np.isin(node, [i for i, n in enumerate(names) if n.startswith(tuple(kinds))]) if kinds else np.zeros(len(node), bool)
	given = {"clear": clear}
	for k, (pose, gone, hung) in enumerate(POSES):
		off = (~of_kind(OUTER) if pose is None else of_kind(gone)) | of_kind([h for h in HUNG if h not in hung])
		at, places = look.places(rig, pose or {}), corner.copy()
		for i, name in enumerate(names):
			turn, shift = at(name if name in rig else None)
			places[node == i] = places[node == i] @ turn.T + shift
		given[f"places{k}"], given[f"off{k}"] = (places * [-1, 1, 1]).astype(np.float32), off
	with tempfile.TemporaryDirectory(dir=folder) as place:
		source, target = Path(place) / "poses.npz", Path(place) / "seen.npy"
		np.savez(source, **given)
		subprocess.run([sys.executable if "python" in Path(sys.executable).name else "python3", "-B", str(HERE / "unseen.py"), str(source), str(target)], check=True, env={**os.environ, "TMPDIR": str(place)})
		seen = np.load(target)
	tell(f"unseen: {int((~seen).sum())} of {len(seen)} triangles", flush=True)
	out = {}
	for i, (name, part) in enumerate(parts.items()):
		out[name] = np.zeros(len(part.faces), bool)
		np.logical_or.at(out[name], face[node == i], seen[node == i])
	more = {name: twins(corner, face, node == i, node == names.index(other), out[name], out[other]) for i, name in enumerate(names) for other in [other_side(name)] if other in out}
	tell(f"kept as their twins are: {sum(int((v & ~out[n]).sum()) for n, v in more.items())} faces", flush=True)
	return {name: out[name] | more.get(name, False) for name in out}


def other_side(name):
	return name.replace("left", "right") if "left" in name else name.replace("right", "left")


def twins(corner, face, own, other, keep, seen):
	# The faces of a part on which a face kept on the other side of the jet lies, mirrored: what is seen of one side is kept on both
	here, there = corner[own], corner[other][seen[face[other]]] * [1, 1, -1]
	out, facing = np.zeros(len(keep), bool), lambda t: np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	left_out = np.flatnonzero(~keep[face[own]])
	if not len(left_out) or not len(there):
		return out
	share = np.array([[1, 1, 1], [2.94, 0.03, 0.03], [0.03, 2.94, 0.03], [0.03, 0.03, 2.94]]) / 3      # its middle, and just inside its corners
	places, way = np.einsum("sc,tcx->tsx", share, there).reshape(-1, 3), -np.repeat(facing(there), len(share), 0)      # a mirrored face winds the other way
	order = np.argsort(places[:, 0], kind="stable")
	places, way = places[order], way[order]
	for k in left_out.tolist():
		a, b, c = here[k]
		low, high = here[k].min(0) - 0.001, here[k].max(0) + 0.001
		i, j = np.searchsorted(places[:, 0], [low[0], high[0]])
		near = np.flatnonzero(((places[i:j, 1:] > low[1:]) & (places[i:j, 1:] < high[1:])).all(1)) + i
		n = np.cross(b - a, c - a)
		size = n @ n
		if not len(near) or size < 1e-20:
			continue
		p = places[near] - a
		v, w = np.cross(p, c - a) @ n / size, np.cross(b - a, p) @ n / size
		on = (np.abs(p @ n) < 0.001 * np.sqrt(size)) & (v > -1e-3) & (w > -1e-3) & (v + w < 1.001) & (way[near] @ n > 0)
		if on.any():
			out[face[own][k]] = True
	return out


def left(part, normals, keep):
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
		new = shown.looked(places, ~seen & ~off, ~clear & ~off)
		print(f"pose {k}: {int(new.sum())} more seen, {int((~seen & ~new).sum())} left", flush=True)
		seen |= new
	np.save(target, shown.ringed(given["places0"].astype(float), seen))


if __name__ == "__main__":
	main()
