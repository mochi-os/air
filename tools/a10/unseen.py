# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the A-10C nobody can see, so that the build leaves them out: those no line of sight from the open air
# reaches, however its doors, legs and surfaces stand and whatever has been shot or thrown off it. Glass hides nothing, and
# stays; so do the pylons' screws and pads, which run down onto a store. ../shown.py looks, in a process of its own: it and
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
DEG = np.pi / 180
FINE = 0.001     # metres: the narrowest strip looked at along an edge
CREW = ("cockpit", "cockpit_canopy", "pilot")
MOVES = ("pylon.screw", "pylon.pad", "pylon.seat")     # by shape keys, which no pose here holds
GEAR = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
STANDS = GEAR | {"oleo.nose": 0.193, "oleo.left": 0.2794, "oleo.right": 0.2794}
partway = lambda poses, share: {k: v * share for k, v in poses.items()}
# The surfaces at their ends (facts.json travel), one way and the other, those of each side against each other
AWAY = {"aileron.left": 25 * DEG, "aileron.right": -25 * DEG, "elevator": -25 * DEG, "elevator_tab": 15 * DEG, "rudder": 25 * DEG}
BACK = {"aileron.left": -25 * DEG, "aileron.right": 25 * DEG, "elevator": 15 * DEG, "elevator_tab": -15 * DEG, "rudder": -25 * DEG}
OPEN = {"flap": 1.0, "slat": 1.0, "speedbrake": 1.0, "receptacle": 1.0, "canopy": 1.0}
# How it can stand: its drives, what has gone, and whether the torn wings alone are looked at
POSES = (
	({}, (), False),
	(GEAR | AWAY | OPEN, (), False),
	(partway(GEAR, 0.5) | BACK | partway(OPEN, 0.5), (), False),
	({"gear.doors": 1.0, "gear.nose": 0.25, "gear.main": 0.25, "flap": 1.0, "speedbrake": 0.25} | AWAY, (), False),
	({"gear.doors": 1.0, "gear.nose": 0.75, "gear.main": 0.75, "slat": 0.5, "speedbrake": 0.75} | BACK, (), False),
	(STANDS | {"steering": 55 * DEG, "flap": 0.35}, (), False),
	(STANDS | {"steering": -55 * DEG}, (), False),
	(AWAY, ("wing",), False),
	(GEAR | BACK | {"flap": 1.0}, ("wing",), False),
	({"canopy": 1.0}, CREW, False),              # from its own seat, whose cockpit is a file of its own
	({}, CREW, False),
	({}, ("canopy", "pilot"), False),            # left by its pilot
	(AWAY | {"speedbrake": 1.0}, (), True),
	(BACK | {"slat": 1.0}, (), True),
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


def riding(joints, node, wing=("wing_left", "wing_right")):
	# Whether a node comes away with a wing
	while node:
		if node in wing:
			return True
		node = joints[node]["parent"] if node in joints else None
	return False


def asked(given, folder=None):
	# Which triangles show, from main() below: given: whether each is see-through, and their places and those missing in each pose
	if folder:
		Path(folder).mkdir(parents=True, exist_ok=True)
	with tempfile.TemporaryDirectory(dir=folder) as place:
		source, target = Path(place) / "poses.npz", Path(place) / "seen.npy"
		np.savez(source, **given)
		python = sys.executable if "python" in Path(sys.executable).name else "python3"
		subprocess.run([python, "-B", str(HERE / "unseen.py"), str(source), str(target)], check=True, env={**os.environ, "TMPDIR": str(place)})
		return np.load(target)


def kept(parts, joints, opened, clear, folder=None, tell=print):
	# {node: whether each of its faces is kept}. opened: build.py's, which moves the nodes; clear: the see-through finishes
	corner, node, face, glass = spread(parts, clear)
	names = list(parts)
	out_on = np.array([riding(joints, n) for n in names])
	if not out_on.any() or not {n for kinds in POSES for n in kinds[1]} - {"wing"} <= set(names):
		raise ValueError("a part unseen.py names is not in the model")
	given = {"clear": glass}
	for k, (pose, gone, alone) in enumerate(POSES):
		off = np.isin(node, [i for i, n in enumerate(names) if n in gone])
		off |= out_on[node] if "wing" in gone else np.zeros(len(node), bool)
		off |= ~out_on[node] if alone else np.zeros(len(node), bool)
		at, places = opened(joints, pose), corner.copy()
		for i, name in enumerate(names):
			if name in at:
				turn, shift = at[name]
				mine = node == i
				places[mine] = places[mine] @ turn.T + shift
		given[f"places{k}"], given[f"off{k}"] = places.astype(np.float32), off
	seen = asked(given, folder)
	out = {}
	for i, (name, part) in enumerate(parts.items()):
		out[name] = np.array([island.startswith(MOVES) for island in part.islands], bool)
		np.logical_or.at(out[name], face[node == i], seen[node == i])
	mirrored(parts, out)
	painted(parts, out)
	tell(f"unseen: {sum(int((~v).sum()) for v in out.values())} of {len(np.unique(np.stack([node, face], 1), axis=0))} faces", flush=True)
	return out


def twin(name):
	# The node on the other side: a pylon's by its number, any other's by its word
	if name.startswith("pylon_"):
		return f"pylon_{12 - int(name[6:])}"
	return name.replace("left", "right") if "left" in name else name.replace("right", "left")


def mirrored(parts, keep):
	# A part and its twin on the other side lose the same faces: one a line of sight finds on either stays on both
	middles = lambda part, way: [tuple(np.round(np.mean([part.vertices[i] for i in f], 0) * [1, way, 1] * 2e4).astype(int).tolist()) for f in part.faces]
	for name in parts:
		other = twin(name)
		if other <= name or other not in parts:
			continue
		ours, theirs = middles(parts[name], 1), middles(parts[other], -1)
		shown = {m for m, k in zip(ours, keep[name]) if k} | {m for m, k in zip(theirs, keep[other]) if k}
		keep[name] |= np.array([m in shown for m in ours], bool)
		keep[other] |= np.array([m in shown for m in theirs], bool)


def painted(parts, keep):
	# Copies of a shape share the sheet its first is painted on, each cut into triangles of its own (thin.py): the faces of the first
	# stay wherever on the sheet a copy's face shows
	fans = lambda q: np.stack([np.repeat(q[:1], len(q) - 2, 0), q[1:-1], q[2:]], 1)
	inside = np.array([(a, b, 6 - a - b) for a in range(7) for b in range(7 - a)]) / 6 * 0.98 + 0.02 / 3
	shows, firsts = {}, {}
	for name, part in parts.items():
		for k, copy in enumerate(part.copies):
			if copy and keep[name][k]:
				shows.setdefault(part.islands[k], []).append(np.einsum("wi,tij->twj", inside, fans(np.asarray(part.flat[k], float))).reshape(-1, 2))
			elif not copy and not keep[name][k]:
				firsts.setdefault(part.islands[k], []).append((name, k))
	for island in sorted(set(shows) & set(firsts)):
		spots = np.unique(np.concatenate(shows[island]).round(6), axis=0)
		for name, k in firsts[island]:
			for a, b, c in fans(np.asarray(parts[name].flat[k], float)):
				near = spots[((spots >= np.minimum(np.minimum(a, b), c)) & (spots <= np.maximum(np.maximum(a, b), c))).all(1)]
				turn = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
				if not len(near) or abs(turn) < 1e-15:
					continue
				u = ((near[:, 0] - a[0]) * (c[1] - a[1]) - (near[:, 1] - a[1]) * (c[0] - a[0])) / turn
				v = ((b[0] - a[0]) * (near[:, 1] - a[1]) - (b[1] - a[1]) * (near[:, 0] - a[0])) / turn
				if ((u >= 0) & (v >= 0) & (u + v <= 1)).any():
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


def edges(places, which, cells, paired):
	# Strips along the edges of these triangles, and whose each is. The rim of a wide face can show past what covers the rest of
	# it, thinner than the lines looked()'s patch starts from are apart: one strip is as wide as one of those steps, with a patch of
	# its own, and one FINE, since that patch starts no line within its own first half step. Of two faces back to back each is looked at from its own side, as fewer.py's apart() holds them
	p = places[which]
	longest = np.linalg.norm(p - np.roll(p, 1, 1), axis=2).max(1)
	across = np.full(len(p), cells[-1][1])
	for most, count in cells[::-1]:
		across[longest < most] = count
	way = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
	twice = np.linalg.norm(way, axis=1)
	p = p + (way / np.maximum(twice, 1e-15)[:, None] * (1e-4 * (paired[which] >= 0))[:, None])[:, None]
	out = []
	for k in range(3):
		a, b, c = p[:, k], p[:, (k + 1) % 3], p[:, (k + 2) % 3]
		high = twice / np.maximum(np.linalg.norm(b - a, axis=1), 1e-15)
		for wide in (longest / across, FINE):
			share = np.minimum(wide / np.maximum(high, 1e-15), 0.5)[:, None]
			out.append(np.stack([a, b, (a + b) / 2 * (1 - share) + c * share], 1))
	return np.concatenate(out), np.tile(which, 6)


def main():
	sys.path[:] = [str(HERE.parent)] + [p for p in sys.path if p and Path(p).resolve() != HERE]
	import fewer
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
	# again along the edges of what is left, but for the small faces, whose lines start close enough together
	for k in range(sum(name.startswith("places") for name in given.files)):
		places, off = given[f"places{k}"].astype(float), given[f"off{k}"]
		longest = np.linalg.norm(places - np.roll(places, 1, 1), axis=2).max(1)
		left = np.flatnonzero(~seen & ~off & (longest > shown.CELLS[0][0]))
		if not len(left):
			continue
		strips, whose = edges(places, left, shown.CELLS, fewer.paired(places))
		new = shown.looked(np.concatenate([places, strips]), np.arange(len(places) + len(strips)) >= len(places), np.concatenate([~clear & ~off, np.zeros(len(strips), bool)]))
		found = np.unique(whose[new[len(places):]])
		print(f"edges {k}: {len(found)} more seen of {len(left)}", flush=True)
		seen[found] = True
	np.save(target, shown.ringed(given["places0"].astype(float), seen))


if __name__ == "__main__":
	main()
