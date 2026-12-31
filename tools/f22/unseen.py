# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the jet nobody can see, so that the build leaves them out: those no line of sight from the open air
# reaches, however its doors, legs, surfaces and nozzles stand, whatever hangs under it and whatever has been shot or
# thrown off it. Glass hides nothing, and stays. ../shown.py looks, in a process of its own: it and this folder each have
# a sheets.py. After the Rafale's.
#
# usage: python3 unseen.py POSES.npz OUT.npy (kept() runs it)
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DEG = np.pi / 180
HUNG = ("pylon_", "tank_")
OUTER = ("wing_outer_", "flap_leading_outer_", "flaperon_outer_", "aileron_")     # what comes away with a wing (build.py sheds)
CREW = ("cockpit", "pilot")
SIDES = ("left", "right")
GEAR = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
STANDS = GEAR | {"oleo.nose": 0.1, "oleo.left": 0.08, "oleo.right": 0.08}
BAYS = {f"bay.{k}.{side}": 1.0 for k in ("main", "side") for side in SIDES}
RAILS = {f"launcher.{k}": 1.0 for k in ("1", "2", "3", "4", "5", "6", "side.left", "side.right")}
SMALL = {"receptacle": 1.0, "gun": 1.0, "intake.bleed": 1.0, "intake.bypass": 1.0}
partway = lambda poses, share: {k: v * share for k, v in poses.items()}
# The surfaces at their ends (the server's f22.go), one way and the other; each side's nozzle turns on its own
AWAY = {"stabilator.left": 30 * DEG, "stabilator.right": -25 * DEG, "trailing.left": 35 * DEG, "trailing.right": -20 * DEG, "aileron.left": 25 * DEG, "aileron.right": -30 * DEG, "rudder.left": 30 * DEG, "rudder.right": -30 * DEG, "vector.left": 20 * DEG, "vector.right": -20 * DEG, "slat": 35 * DEG}
BACK = {k: AWAY[f"{k.split('.')[0]}.{'right' if k.endswith('left') else 'left'}"] for k in AWAY if "." in k} | {"slat": 15 * DEG}
# How it can stand: its drives, the nodes gone, and those hung on it (none unless named)
POSES = (
	({}, (), ()),
	(GEAR | AWAY | BAYS | SMALL | {"canopy": 1.0, "nozzle": 1.0}, (), ()),
	(partway(GEAR, 0.5) | BACK | BAYS | RAILS | {"canopy": 0.4, "nozzle": 0.5}, (), ()),
	({"gear.doors": 1.0, "gear.nose": 0.2, "gear.main": 0.2} | partway(BAYS, 0.5) | partway(SMALL, 0.5), (), ()),
	({"gear.doors": 1.0, "gear.nose": 0.75, "gear.main": 0.75} | partway(BAYS, 0.75) | partway(RAILS, 0.5), (), ()),
	({"gear.doors": 0.5, "gear.main": 0.35} | partway(BAYS, 0.25), (), ()),
	(STANDS | {"steering": 60 * DEG}, (), HUNG),
	(STANDS | {"steering": -60 * DEG, "nozzle": 1.0}, (), HUNG),
	(AWAY, (), HUNG),
	(BACK, (), ("pylon_",)),
	({"slat": 5 * DEG}, (), HUNG),
	(AWAY, OUTER + HUNG, ()),                # both wings torn
	(BACK, OUTER + HUNG, ()),
	({"canopy": 1.0}, CREW, ()),             # from its own seat, whose cockpit is a file of its own
	({}, CREW, ()),
	({}, ("canopy", "pilot"), ()),           # left by its pilot
	(None, (), HUNG),                        # the torn wings alone, falling, with what hangs on them
	(None, (), ()),
)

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


def kept(parts, frame, clear, folder=None, tell=print):
	# {node: whether each of its faces is kept}. frame: build.py's, which moves the nodes; clear: the see-through finishes
	corner, node, face, glass = spread(parts, clear)
	names = list(parts)
	of_kind = lambda kinds: np.isin(node, [i for i, n in enumerate(names) if n.startswith(tuple(kinds))]) if kinds else np.zeros(len(node), bool)
	named = {n for kinds in (HUNG, OUTER, CREW) for n in kinds if not any(name.startswith(n) for name in names)}
	if named:
		raise ValueError(f"no part is named {sorted(named)}")
	given = {"clear": glass}
	for k, (pose, gone, hung) in enumerate(POSES):
		off = of_kind(gone) | of_kind([h for h in HUNG if h not in hung])
		if pose is None:
			off |= ~of_kind(OUTER + HUNG)
		at, places = frame.moved(pose or {}), corner.copy()
		for i, name in enumerate(names):
			turn, shift = at.get(name, (np.eye(3), np.zeros(3)))
			mine = node == i
			places[mine] = places[mine] @ turn.T + shift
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
	mirrored(parts, out)
	painted(parts, out)
	tell(f"unseen: {sum(int((~v).sum()) for v in out.values())} of {len(np.unique(np.stack([node, face], 1), axis=0))} faces", flush=True)
	return out


def mirrored(parts, keep):
	# A part and its twin on the other side lose the same faces: one a line of sight finds on either stays on both
	middles = lambda part, way: [tuple(np.round(np.mean([part.vertices[i] for i in f], 0) * [1, way, 1] * 2e4).astype(int).tolist()) for f in part.faces]
	for name in [n for n in parts if "left" in n]:
		twin = name.replace("left", "right")
		if twin not in parts:
			continue
		ours, theirs = middles(parts[name], 1), middles(parts[twin], -1)
		shown = {m for m, k in zip(ours, keep[name]) if k} | {m for m, k in zip(theirs, keep[twin]) if k}
		keep[name] |= np.array([m in shown for m in ours], bool)
		keep[twin] |= np.array([m in shown for m in theirs], bool)


def painted(parts, keep):
	# Copies of a shape share the sheet its first is painted on: a face of the first stays wherever a copy's own shows
	spot = lambda part, k: (part.islands[k], *sorted((round(float(u), 5), round(float(v), 5)) for u, v in part.flat[k]))
	shows = {spot(part, k) for name, part in parts.items() for k in np.flatnonzero(keep[name]).tolist() if part.copies[k]}
	for name, part in parts.items():
		for k in np.flatnonzero(~keep[name]).tolist():
			if not part.copies[k] and spot(part, k) in shows:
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
