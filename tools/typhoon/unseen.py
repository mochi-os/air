# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the Typhoon nobody can see, so that the build leaves them out: those no line of sight from the open air
# reaches, however its doors, legs and surfaces stand, whatever hangs on it, and whatever has been shot or thrown off it.
# Glass hides nothing, and stays. ../shown.py looks, in a process of its own: it and this folder each have a sheets.py.
# After the A-10's.
#
# usage: python3 unseen.py POSES.npz OUT.npy (kept() runs it)
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DEG = np.pi / 180
FINE = 0.001         # metres: the narrowest strip looked at along an edge
ONCE = 150_000       # faces asked about at a time, which take under 4 GB
KEPT = 8             # answers left in the cache's folder, the latest made or used
CODE = [HERE / "unseen.py"] + [HERE.parent / name for name in ("shown.py", "fewer.py", "sheets.py", "occlude.py")]
CREW = ("cockpit", "cockpit_canopy", "canopy_jack", "canopy_jack_rod", "pilot")     # what the engine hides from the pilot's own seat
HUNG = ("rail_", "pylon_", "tank_")
TORN = ("wing_outer_",)
# The surfaces at their ends (facts.json), one way and the other, those of each side against each other
AWAY = {"aileron.left": 25 * DEG, "aileron.right": -25 * DEG, "trailing.left": 25 * DEG, "trailing.right": -25 * DEG, "canard.left": 20 * DEG, "canard.right": 20 * DEG, "rudder": 30 * DEG, "slat": 20 * DEG, "intake": 1.0}
BACK = {"aileron.left": -25 * DEG, "aileron.right": 25 * DEG, "trailing.left": -25 * DEG, "trailing.right": 25 * DEG, "canard.left": -60 * DEG, "canard.right": -60 * DEG, "rudder": -30 * DEG}
OPEN = {name: 1.0 for name in ("canopy", "hook", "nozzle", "speedbrake", "probe", "parachute")}
partway = lambda poses, share: {k: v * share for k, v in poses.items()}


def legs(share):
	# The undercarriage so far through its stroke, in its order (build.py GEAR)
	return {"gear.doors": share, "gear.nose": float(np.clip((share - 0.18) / 0.6, 0, 1)), "gear.main": float(np.clip((share - 0.18) / 0.64, 0, 1))}


STANDS = legs(1.0) | {"oleo.nose": 0.3, "oleo.left": 0.34, "oleo.right": 0.34}
# How it can stand: its drives, the nodes that have gone, by how their names begin, and whether the torn wings alone are looked at
POSES = (
	({}, HUNG, False),
	({}, (), False),
	(legs(1.0) | AWAY | OPEN, HUNG, False),
	(legs(1.0) | BACK | partway(OPEN, 0.5), ("tank_",), False),
	(legs(0.15) | AWAY, HUNG, False),
	(legs(0.3) | BACK | partway(OPEN, 0.25), HUNG, False),
	(legs(0.5) | AWAY | partway(OPEN, 0.75), HUNG, False),
	(legs(0.75), HUNG, False),
	(STANDS | {"steering": 45 * DEG}, (), False),
	(STANDS | {"steering": -45 * DEG}, HUNG, False),
	(AWAY, TORN, False),
	(legs(1.0) | BACK, TORN + HUNG, False),
	({"canopy": 1.0}, CREW, False),      # from its own seat, whose cockpit is a file of its own
	({}, CREW, False),
	({}, ("canopy", "cockpit_canopy", "pilot"), False),      # left by its pilot
	(AWAY, (), True),
	(BACK, HUNG, True),
)
LEGS = ("gear_nose_strut", "gear_left_strut", "gear_right_strut")
SHUT = (({}, LEGS + HUNG, False), (AWAY | OPEN, LEGS, False))      # with its bays shut, when the game draws neither the legs nor what only the open doors show (joints.ts BAYS)
STORE = (({}, (), False), ({}, ("fin_",), False), ({}, ("body",), False))      # a missile whole, and what each of its fins and its body can show the other turned away from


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


def riding(joints, node, words):
	# Whether a node is one of these, or hangs from one
	while node:
		if node.startswith(words):
			return True
		node = joints[node]["parent"] if node in joints else None
	return False


def asked(given, folder=None):
	# Which triangles show, from main() below: given: whether each is see-through, and their places and those missing in each pose.
	# folder: where the answer is kept, under everything it comes from: a look at the whole jet takes an hour
	answer = None
	if folder:
		Path(folder).mkdir(parents=True, exist_ok=True)
		answer = Path(folder) / f"unseen-{named(given)}.npy"
		if answer.exists():
			os.utime(answer)
			return np.load(answer)
	with tempfile.TemporaryDirectory(dir=folder) as place:
		source, target = Path(place) / "poses.npz", Path(place) / "seen.npy"
		np.savez(source, **given)
		python = sys.executable if "python" in Path(sys.executable).name else "python3"
		subprocess.run([python, "-B", str(HERE / "unseen.py"), str(source), str(target)], check=True, env={**os.environ, "TMPDIR": str(place)})
		if answer:
			os.replace(target, answer)
			for old in sorted(Path(folder).glob("unseen-*.npy"), key=lambda p: p.stat().st_mtime)[:-KEPT]:
				old.unlink()
		return np.load(answer or target)


def named(given):
	# A name for all an answer comes from: every array, the code that looks and the Blender that traces
	h = hashlib.sha256(getattr(getattr(sys.modules.get("bpy"), "app", None), "version_string", "").encode())
	for name in sorted(given):
		v = np.asarray(given[name])
		h.update(f"{name} {v.dtype} {v.shape} ".encode() + v.tobytes())
	for path in CODE:
		h.update(hashlib.sha256(path.read_bytes()).digest())
	return h.hexdigest()[:24]


def kept(parts, joints, opened, clear, folder=None, tell=print, poses=POSES):
	# {node: whether each of its faces is kept}. opened: build.py's, which moves the nodes; clear: the see-through finishes
	corner, node, face, glass = spread(parts, clear)
	names = list(parts)
	lost = {word for _, gone, _ in poses for word in gone if not any(n.startswith(word) for n in names)}
	if lost:
		raise ValueError(f"unseen.py names what is not in the model: {sorted(lost)}")
	torn = np.array([riding(joints, n, TORN) for n in names])
	given = {"clear": glass}
	for k, (pose, gone, alone) in enumerate(poses):
		off = np.array([bool(gone) and riding(joints, n, gone) for n in names])
		if alone:
			off |= ~torn
		at, places = opened(joints, pose), corner.copy()
		for i, name in enumerate(names):
			if name in at:
				turn, shift = at[name]
				mine = node == i
				places[mine] = places[mine] @ turn.T + shift
		given[f"places{k}"], given[f"off{k}"] = places.astype(np.float32), off[node]
	seen, out = asked(given, folder), {}
	for i, (name, part) in enumerate(parts.items()):
		out[name] = np.zeros(len(part.faces), bool)
		np.logical_or.at(out[name], face[node == i], seen[node == i])
	painted(parts, out)
	tell(f"unseen: {sum(int((~v).sum()) for v in out.values())} of {sum(len(v) for v in out.values())} faces", flush=True)
	return out


def bared(parts):
	# A missile in as few faces as look the same (lean.py), and none that nobody can see: {node: (its part, each corner's normal)}
	import lean
	cut = lean.thinned(parts, within=lean.NEAR)
	keep = kept({name: part for name, (part, _) in cut.items()}, {}, lambda *_: {}, set(lean.CLEAR), poses=STORE)
	return {name: left(part, keep[name], normals) for name, (part, normals) in cut.items()}


def painted(parts, keep):
	# Copies of a shape share the sheet its first is painted on, each cut into triangles of its own (lean.py): the faces of the first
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
	# its own, and one FINE, since that patch starts no line within its own first half step. Of two faces back to back each is
	# looked at from its own side, as fewer.py's apart() holds them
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

	def looked(places, asked, solid):
		# shown.py's, some faces at a time
		out, rows = np.zeros(len(asked), bool), np.flatnonzero(asked)
		for some in np.array_split(rows, max(1, -(-len(rows) // ONCE))):
			mine = np.zeros(len(asked), bool)
			mine[some] = True
			out |= shown.looked(places, mine, solid)
		return out
	source, target = sys.argv[1:]
	given = np.load(source)
	clear, poses = given["clear"], sum(name.startswith("places") for name in given.files)
	seen = clear.copy()
	for k in range(poses):
		places, off = given[f"places{k}"].astype(float), given[f"off{k}"]
		if not (~seen & ~off).any():
			continue
		new = looked(places, ~seen & ~off, ~clear & ~off)
		print(f"pose {k}: {int(new.sum())} more seen, {int((~seen & ~new).sum())} left", flush=True)
		seen |= new
	# again along the edges of what is left, but for the small faces, whose lines start close enough together
	for k in range(poses):
		places, off = given[f"places{k}"].astype(float), given[f"off{k}"]
		longest = np.linalg.norm(places - np.roll(places, 1, 1), axis=2).max(1)
		rows = np.flatnonzero(~seen & ~off & (longest > shown.CELLS[0][0]))
		if not len(rows):
			continue
		strips, whose = edges(places, rows, shown.CELLS, fewer.paired(places))
		new = looked(np.concatenate([places, strips]), np.arange(len(places) + len(strips)) >= len(places), np.concatenate([~clear & ~off, np.zeros(len(strips), bool)]))
		found = np.unique(whose[new[len(places):]])
		print(f"edges {k}: {len(found)} more seen of {len(rows)}", flush=True)
		seen[found] = True
	np.save(target, shown.ringed(given["places0"].astype(float), seen))


if __name__ == "__main__":
	main()
