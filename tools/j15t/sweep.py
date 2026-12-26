# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Moves every control of the cockpit through its travel and fails any that passes through something it does not touch at
# rest: each at its every position beside each other control's, and the stick, the throttles, the pedals and the seat with
# all they carry at the corners of theirs. Without Blender.
#
# usage: python3 -P sweep.py [--part K/N]      (every Nth control from the Kth, to run them side by side)
import itertools, math, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
sys.dont_write_bytecode = True
import numpy as np  # noqa: E402

import interior  # noqa: E402
import sit  # noqa: E402


def frame(v):
	# aft, out to starboard, up, mm, from the parts' own metres (as sit.py turns them)
	w = np.asarray(v, float) @ np.array([[-1.0, 0, 0], [0, 0, -1], [0, 1, 0]]) + [interior.ORIGIN / 1000, 0, 0]
	return w[:, [0, 2, 1]] * 1000


def turn(axis, angle):
	a = np.asarray(axis, float) / np.linalg.norm(axis)
	k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
	return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k


def crossings(edges, tris):
	# Which triangles the edges pass through: pairs of indices
	low, high = edges.min((0, 1)) - 0.01, edges.max((0, 1)) + 0.01
	near = np.nonzero(((tris.min(1) < high) & (tris.max(1) > low)).all(1))[0]
	if not len(near):
		return np.zeros((0, 2), int)
	t = tris[near]
	keep = np.nonzero(((edges.min(1) < t.max((0, 1))) & (edges.max(1) > t.min((0, 1)))).all(1))[0]
	e, found = edges[keep], []
	u, v = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
	n = np.cross(u, v)
	for at in range(0, len(e), 400):
		o, d = e[at : at + 400, 0], e[at : at + 400, 1] - e[at : at + 400, 0]
		slope = d @ n.T
		with np.errstate(all="ignore"):
			reach = (np.einsum("ij,ij->i", t[:, 0], n)[None] - o @ n.T) / slope
			hit = (np.abs(slope) > 1e-9) & (reach > 0.001) & (reach < 0.999)
		i, j = np.nonzero(hit)
		if not len(i):
			continue
		p = o[i] + d[i] * reach[i, j][:, None] - t[j, 0]
		square = np.einsum("ij,ij->i", n[j], n[j]) + 1e-12
		a = np.einsum("ij,ij->i", np.cross(p, v[j]), n[j]) / square
		b = np.einsum("ij,ij->i", np.cross(u[j], p), n[j]) / square
		inside = (a > 1e-4) & (b > 1e-4) & (a + b < 0.9999)
		found.append(np.stack([keep[at + i[inside]], near[j[inside]]], 1))
	return np.concatenate(found) if found else np.zeros((0, 2), int)


def main():
	step, of = (int(x) for x in sys.argv[sys.argv.index("--part") + 1].split("/")) if "--part" in sys.argv else (0, 1)
	pit, _ = sit.shared()
	m = interior.assemble()
	joints, shapes = m.joints, {}
	for name, part in interior.whole(m, pit).items():
		if not part.faces:
			continue
		v = frame(part.vertices)
		tri = np.array([(f[0], f[i], f[i + 1]) for f in part.faces for i in range(1, len(f) - 1)])
		names = sorted(set(part.islands))
		which = np.array([names.index(k) for f, k in zip(part.faces, part.islands) for _ in range(len(f) - 2)])
		ends, owner = {}, []
		for f, k in zip(part.faces, part.islands):
			for a, b in zip(f, f[1:] + f[:1]) if isinstance(f, list) else zip(f, tuple(f[1:]) + tuple(f[:1])):
				ends.setdefault((min(a, b), max(a, b)), names.index(k))
		shapes[name] = {"v": v, "tri": tri, "of": which, "edge": np.array(list(ends)), "whose": np.array(list(ends.values())), "names": names}
	rest = {n: float(m.controls[n].get("rest") or 0) for n in joints}

	def chain(name):
		up = []
		while name:
			up.append(name)
			name = joints[name]["parent"]
		return up

	def posed(name, values):
		# where a node stands, its own and its parents' joints at the values given or at rest
		v = shapes[name]["v"]
		for n in chain(name) if name in joints else ():
			j = joints[n]
			at = np.interp(values.get(n, rest[n]), *zip(*j["keys"]))
			axis = np.asarray(j["axis"], float)
			v = v + axis * at if j["motion"] == "slide" else (v - j["at"]) @ turn(axis, at).T + j["at"]
		return v

	def places(name):
		return [a for a, _ in joints[name]["keys"]]

	still = {n: posed(n, {}) for n in shapes}
	box = lambda v: (v.min(0), v.max(0))
	spots = {n: {at: (v, box(v)) for at in (dict.fromkeys([rest[n], *places(n)]) if n in joints else [None]) for v in [posed(n, {n: at})]} for n in shapes}
	reach = {n: (np.min([b[0] for _, b in all_.values()], 0), np.max([b[1] for _, b in all_.values()], 0)) for n, all_ in spots.items()}

	def meets(a, va, b, vb):
		sa, sb = shapes[a], shapes[b]
		out = set()
		for (one, p, other, q), swap in (((sa, va, sb, vb), False), ((sb, vb, sa, va), True)):
			for i, j in crossings(p[one["edge"]], q[other["tri"]]):
				x, y = one["names"][one["whose"][i]], other["names"][other["of"][j]]
				out.add((y, x) if swap else (x, y))
		return out

	def overlap(p, q):
		return (p[0] < q[1]).all() and (q[0] < p[1]).all()

	touching = {}

	def judged(a, va, b, vb, how):
		hit = meets(a, va, b, vb)
		if not hit:
			return
		if (a, b) not in touching:
			touching[a, b] = meets(a, still[a], b, still[b]) if overlap(box(still[a]), box(still[b])) else set()
		for pair in sorted(hit - touching[a, b]):
			if pair[0].startswith("toggle.") and pair[1].startswith("nut." + a + "."):
				continue      # a lever leaves the ball inside its own nut
			if pair[0].startswith(("button.", "hat.")) and b in chain(a):
				continue      # and a key or a hat goes down inside what bears it
			failed.setdefault((a, pair[0], b, pair[1]), []).append(how)

	failed, moving = {}, [n for n in sorted(joints) if n in shapes and any(abs(b) > 0 for _, b in joints[n]["keys"])]
	trees = [n for n in sorted(joints) if any(joints[k]["parent"] == n for k in joints) or m.controls[n].get("flown")]
	count = 0

	def against(name, here, others, how, bearer=False):
		nonlocal count
		mine = box(here)
		for other in others:
			if not overlap(mine, reach[other]):
				continue
			for spot, (v, bounds) in spots[other].items():
				count += 1
				if bearer and spot not in (None, rest[other]):
					continue      # what bears it takes it along
				if overlap(mine, bounds):
					judged(name, here, other, v, (*how, other, spot))

	for name in moving[step::of]:
		others = [n for n in shapes if n != name and not (n in joints and name in chain(n)) and n not in chain(name)]
		bearers = [n for n in chain(name)[1:] if n in shapes]
		for at in places(name):
			against(name, posed(name, {name: at}), others, (name, at))
			against(name, posed(name, {name: at}), bearers, (name, at), True)
	# what carries others, or is flown, at the corners of its own and its parents' travel
	for root in [n for n in trees if not joints[n]["parent"]][step::of]:
		tree = [n for n in shapes if n in joints and root in chain(n)]
		carriers = [n for n in trees if root in chain(n)]
		corners = itertools.product(*[(places(n)[0], rest[n], places(n)[-1]) if len(carriers) < 4 else (places(n)[0], places(n)[-1]) for n in carriers])
		others = [n for n in shapes if n not in tree]
		for values in dict.fromkeys(corners):
			pose = dict(zip(carriers, values))
			for name in tree:
				against(name, posed(name, pose), others, tuple(f"{n} {v:g}" for n, v in pose.items()))
	print(f"{len(moving[step::of])} controls, {count} poses compared, {len(failed)} pairs meet")
	for (a, x, b, y), how in sorted(failed.items()):
		print(f"  {a} ({x}) passes {b} ({y}): {len(how)} poses, first {how[0]}")
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
