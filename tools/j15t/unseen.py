# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the jet nobody can see, so that the build leaves them out: those no line of sight from the open air reaches, however
# its doors, bays, legs and surfaces stand, whatever hangs under its wings and whatever has been shot or thrown off it. Glass hides
# nothing, and stays. ../shown.py looks, in a process of its own: it and this folder each have a sheets.py. After the J-20's.
#
# usage: python3 unseen.py POSES.npz OUT.npy (kept() runs it)
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CLEAR = ("glass", "windscreen", "combiner")
HUNG = ("pylon_", "launcher_", "rack_", "ejector_", "holdback")
OUTER = ("wing_", "flap_leading_outer_", "flap_trailing_outer_", "flap_aft_outer_", "aileron_", "rail_")     # what comes away with a wing at its fold
GEAR = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
STANDS = GEAR | {"oleo.nose": 0.44, "oleo.left": 0.45, "oleo.right": 0.45}
OPEN = {"canopy": 1.0, "speedbrake": 1.0, "probe": 1.0, "hook": 1.0, "sensor": 1.5}
HALF = {"canopy": 0.4, "speedbrake": 0.35, "probe": 0.5, "hook": 0.4, "sensor": -2.5}
FOLD = {"fold": 1.0, "trailing.left": 0.61, "trailing.right": 0.61, "aileron.left": 0.61, "aileron.right": 0.61}
AWAY = {"canard.left": 0.26, "canard.right": -0.87, "slat": 0.52, "trailing.left": 0.61, "trailing.right": 0.3, "aileron.left": -0.44, "aileron.right": 0.44, "rudder": 0.44, "stabilator.left": 0.26, "stabilator.right": -0.35}
BACK = {"canard.left": -0.87, "canard.right": 0.26, "slat": 0.25, "trailing.left": 0.3, "trailing.right": 0.61, "aileron.left": 0.44, "aileron.right": -0.44, "rudder": -0.44, "stabilator.left": -0.35, "stabilator.right": 0.26}
CREW = ("cockpit", "pilot")
# How it can stand: its drives, the nodes gone, and those hung on it (none unless named)
POSES = (
	({}, (), ()),
	(GEAR | OPEN | AWAY, (), ()),
	({"gear.nose": 0.5, "gear.main": 0.5, "gear.doors": 1.0} | HALF | BACK, (), ()),
	({"gear.nose": 0.2, "gear.main": 0.2, "gear.doors": 1.0}, (), ()),
	(STANDS | {"bar": 1.0, "steering": 0.9}, (), ("holdback",)),
	(GEAR | {"gear.doors": 0.4, "steering": -0.9}, (), ()),
	(STANDS | FOLD, (), ()),
	(STANDS | FOLD | {"fold": 0.5}, (), ("pylon_", "launcher_")),
	(AWAY, (), ("pylon_",)),
	(BACK, (), ("pylon_", "launcher_", "ejector_")),
	({}, (), ("pylon_", "rack_")),
	(AWAY, OUTER, ()),                       # both wings torn at the fold
	(OPEN, CREW, ()),                        # from its own seat, whose cockpit is a file of its own
	({}, ("canopy", "pilot"), ()),           # left by its pilot
	(None, (), ()),                          # the torn wings alone, falling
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
		off = ~of_kind(OUTER) if pose is None else of_kind(gone) | of_kind([h for h in HUNG if h not in hung])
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
