# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the jet nobody can see, so that the build leaves them out: those no line of sight from the open air reaches,
# however its doors, bays, legs and surfaces stand and whatever has been shot off it. Glass hides nothing, and stays.
# ../shown.py looks, in a process of its own: it and this folder each have a sheets.py.
#
# usage: python3 unseen.py POSES.npz OUT.npy (kept() runs it)
import hashlib
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import airframe as shape

HERE = Path(__file__).resolve().parent
CLEAR = ("glass", "windscreen", "combiner", "lens", "lamp", "port", "starboard", "tail", "flash")      # how the finishes that hide nothing begin
FITTED = {"stores": 1.0}
GEAR = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
STANDING = {"oleo.nose": 0.25, "oleo.left": 0.2, "oleo.right": 0.2}
OPEN = {f"bay.{b}": 1.0 for b in ("main.forward", "main.aft", "left.door", "right.door", "left.rail", "right.rail")} | {"canopy": 1.0, "probe": 1.0, "parachute": 1.0}
HALF = {"bay.main.forward": 0.4, "bay.main.aft": 0.6, "bay.left.door": 0.5, "bay.right.door": 1.0, "bay.right.rail": 0.5, "canopy": 0.4, "probe": 0.5, "parachute": 0.4}
OUT = {f"launcher.main.{which}.{side}": 1.0 for which in ("forward", "aft") for side in ("left", "right")}


def turned(way):
	# Every surface toward one of its ends, a pair's two sides apart, and with way -1 toward the other
	pairs = {"stabilator": (-25, 15), "rudder": (-20, 20), "trailing": (30, -20), "aileron": (-25, 25)}
	out = {f"{part}.{side}": math.radians(v) for part, both in pairs.items() for side, v in zip(("left", "right"), both[::way])}
	return out | {"vector.left": way, "vector.right": -way, "slat": math.radians(30 if way > 0 else 12), "extension": math.radians(25 if way > 0 else 8), "nozzle": max(way, 0)}


# How it can stand: its drives, and the parts gone
POSES = (
	({}, ()),
	(FITTED | GEAR | OPEN | turned(1), ()),
	(OPEN | OUT | turned(-1), ()),
	(GEAR | HALF | {"gear.nose": 0.5, "gear.main": 0.5} | turned(-1), ()),
	(FITTED | GEAR | {"gear.nose": 0.15, "gear.main": 0.2, "bay.main.forward": 1.0, "bay.main.aft": 1.0}, ()),
	(GEAR | STANDING | {"steering": 0.8}, ()),
	(turned(1), ("wing_outer_left", "wing_outer_right")),      # both wings torn
	(None, ()),                                                  # their outer halves alone, falling
	({}, ("cockpit", "cockpit_canopy", "pilot")),              # from its own seat, whose cockpit is a file of its own
	({}, ("canopy", "pilot")),                                 # left by its pilot
)


def placed(rig, welded, aboard):
	# The parts as verify/model.py's Model holds an exported file's, so that its joints pose them, and the joint each rides on
	sys.path.insert(0, str(HERE.parent / "verify"))
	import model as verify
	above = {**rig.parent, **{name: joint if joint in rig.origin else None for name, (joint, _, _) in aboard.items()}}
	origin = {**rig.origin, **{name: rig.origin["body"] for name in aboard}}
	names = list(origin)
	number = {name: i for i, name in enumerate(names)}
	made = verify.Model.__new__(verify.Model)
	made.nodes, made.meshes, made.shapes = [], [], []
	turn = lambda p: np.asarray(p, float) @ np.array([[-1.0, 0, 0], [0, 0, 1], [0, 1, 0]])      # the working frame's axes to the engine's
	for name in names:
		parent, local = above[name], np.eye(4)
		local[:3, 3] = turn(origin[name] - (origin[parent] if parent else 0))
		if name in welded:
			place, corners = welded[name][:2]
			made.meshes.append([(turn(place[corners] - rig.origin[name]), "")])
			made.shapes.append([{}])
		elif name in aboard:
			made.meshes.append([(aboard[name][1] + turn(shape.ORIGIN - origin[name]), "")])
			made.shapes.append([{}])
		made.nodes.append({"name": name, "local": local, "children": [], "mesh": len(made.meshes) - 1 if name in welded or name in aboard else None})
	made.roots = [number[name] for name in names if not above[name]]
	for name in names:
		if above[name]:
			made.nodes[number[above[name]]]["children"].append(number[name])
	made.rest = {}
	made.rest = made.worlds()
	return above, lambda pose: made.parts(verify.pose(rig.entries, pose))


def under(above, name):
	# Whether each part rides, at any remove, on one of the named ones
	def rides(part):
		while part:
			if part in name:
				return True
			part = above[part]
		return False
	return rides


def kept(welded, finishes, rig, aboard, folder=None):
	# {part: whether each of its triangles is kept}. aboard: {what stands under the glass: (the joint it rides on, its triangles in
	# the engine's axes, each one's finish)}
	above, posed = placed(rig, welded, aboard)
	many = {**{n: len(v[1]) for n, v in welded.items()}, **{n: len(v[1]) for n, v in aboard.items()}}
	names = list(many)
	node = np.repeat(np.arange(len(names)), list(many.values()))
	clear = lambda wears: np.array([k.startswith(CLEAR) for k in wears])
	given = {"clear": np.concatenate([clear(finishes[n])[welded[n][3]] if n in welded else clear(aboard[n][2]) for n in names])}
	torn = under(above, ("wing_outer_left", "wing_outer_right"))
	for k, (pose, gone) in enumerate(POSES):
		parts, away = posed(pose or {}), under(above, gone)
		off = np.array([n not in parts or (not torn(n) if pose is None else away(n)) for n in names])
		given[f"places{k}"] = np.concatenate([parts.get(n, np.zeros((many[n], 3, 3))) for n in names]).astype(np.float32)
		given[f"off{k}"] = off[node]
	code = [(HERE.parent / name).read_bytes() for name in ("shown.py", "occlude.py")]
	key = hashlib.sha256(b"".join([*code, *(given[k].tobytes() for k in sorted(given))])).hexdigest()[:24]
	known = Path(folder) / f"unseen-{key}.npy" if folder else None
	if known and known.exists():
		seen = np.load(known)
	else:
		with tempfile.TemporaryDirectory(dir=folder) as place:
			source, target = Path(place) / "poses.npz", Path(place) / "seen.npy"
			np.savez(source, **given)
			subprocess.run([sys.executable if "python" in Path(sys.executable).name else "python3", "-B", str(HERE / "unseen.py"), str(source), str(target)], check=True, env={**os.environ, "TMPDIR": str(place)})
			seen = np.load(target)
		if known:
			for old in Path(folder).glob("unseen-*.npy"):
				old.unlink()
			np.save(known, seen)
	print(f"unseen: {int((~seen).sum())} of {len(seen)} triangles", flush=True)
	out = {name: seen[node == i] for i, name in enumerate(names)}
	middle = lambda name: welded[name][0][welded[name][1]].mean(1)
	for name in welded:      # a pair keeps the same faces: rays from either side miss a sliver here and there
		other = name[:-5] + "_right"
		if name.endswith("_left") and other in welded and many[name] == many[other] and np.allclose(middle(name) * [1, -1, 1], middle(other), atol=1e-4):
			out[name] = out[other] = out[name] | out[other]
	return out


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
