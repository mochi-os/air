# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Drives each mechanism over its range and finds where a part that moves passes through one it neither carries nor rides:
# each one's edges against the other's faces, on the parts as they are assembled. A contact that is there at rest too
# (a hinge in its lug) is told apart from one the motion makes. usage: python3 -P sweep.py [NAME,...] [--steps N]
import collections, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import look
import parts

DOORS = {"gear.doors": 1.0}
DOWN = DOORS | {"gear.nose": 1.0, "gear.main": 1.0}
# name: the drive, from, to (surfaces and steering in radians, struts in metres: guesses at each one's travel), what else is held, and only the parts of one side where both do the same
RUNS = {
	"doors up": ("gear.doors", 0, 1, {}, "right"), "doors down": ("gear.doors", 0, 1, {"gear.nose": 1.0, "gear.main": 1.0}, "right"),
	"nose leg": ("gear.nose", 0, 1, DOORS, None), "main leg": ("gear.main", 0, 1, DOORS, "right"),
	"nose oleo": ("oleo.nose", 0, 0.20, DOWN, None), "main oleo": ("oleo.right", 0, 0.31, DOWN, "right"),
	"steering": ("steering", -1.05, 1.05, DOWN, None), "bar": ("bar", 0, 1, DOWN, None),
	"hook": ("hook", 0, 1, {}, None), "probe": ("probe", 0, 1, {}, None), "canopy": ("canopy", 0, 1, {}, None),
	"bay": ("bay.right", 0, 1, {}, "right"), "bay with gear": ("bay.right", 0, 1, DOWN, "right"), "fold": ("fold", 0, 1, {}, "right"),
	"slats": ("slat", 0, 0.61, {}, "right"), "flap": ("trailing.right", -0.35, 0.61, {}, "right"), "aileron": ("aileron.right", -0.44, 0.61, {}, "right"),
	"tailplane": ("stabilator.right", -0.42, 0.42, {}, "right"), "rudder": ("rudder", -0.52, 0.52, {}, "right"),
}
SLICE = (0.05, 0.08)


def edges(t):
	return np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])


def pierced(edge, face):
	# For each edge, a face it passes through, or -1, how far its nearer end lies behind that face, and where it goes through: both sorted into slices along the jet and across it
	out, deep, at = np.full(len(edge), -1), np.zeros(len(edge)), np.zeros((len(edge), 3))
	low, high = np.maximum(edge.min((0, 1)), face.min((0, 1))), np.minimum(edge.max((0, 1)), face.max((0, 1)))
	if (low > high).any():
		return out, deep, at
	some, those = (np.flatnonzero(((q.min(1) <= high) & (q.max(1) >= low)).all(1)) for q in (edge, face))
	e, f = edge[some], face[those]
	least, most, under, over = e.min(1), e.max(1), f.min(1), f.max(1)
	u, v = f[:, 1] - f[:, 0], f[:, 2] - f[:, 0]
	for x in np.arange(low[0], high[0] + 1e-9, SLICE[0]):
		a0, b0 = ((q[0][:, 0] <= x + SLICE[0]) & (q[1][:, 0] >= x) for q in ((least, most), (under, over)))
		if not a0.any() or not b0.any():
			continue
		for z in np.arange(low[2], high[2] + 1e-9, SLICE[1]):
			a = np.flatnonzero(a0 & (least[:, 2] <= z + SLICE[1]) & (most[:, 2] >= z))
			b = np.flatnonzero(b0 & (under[:, 2] <= z + SLICE[1]) & (over[:, 2] >= z))
			for i in range(0, len(a) if len(b) else 0, 1500):
				c = a[i : i + 1500]
				m, n = np.nonzero(((least[c][:, None] <= over[b][None]) & (most[c][:, None] >= under[b][None])).all(2))
				if not len(m):
					continue
				m, n = c[m], b[n]
				o = e[m, 0]
				d = e[m, 1] - o
				h = np.cross(d, v[n])
				det = (u[n] * h).sum(1)
				ok = np.abs(det) > 1e-14
				det = np.where(ok, det, 1)
				q = o - f[n, 0]
				r = np.cross(q, u[n])
				s, t, w = (q * h).sum(1) / det, (d * r).sum(1) / det, (v[n] * r).sum(1) / det
				hit = ok & (s > 0) & (t > 0) & (s + t < 1) & (w > 1e-4) & (w < 1 - 1e-4)
				out[some[m[hit]]] = those[n[hit]]
				flat = np.cross(u[n[hit]], v[n[hit]])
				past = np.minimum(w[hit], 1 - w[hit]) * np.abs((d[hit] * flat).sum(1)) / np.maximum(np.linalg.norm(flat, axis=1), 1e-12)
				np.maximum.at(deep, some[m[hit]], past)
				at[some[m[hit]]] = o[hit] + w[hit][:, None] * d[hit]
	return out, deep, at


def laid(part):
	# A part's triangles at rest, and the island each belongs to
	v = parts.back(np.array(part.vertices))
	corner = np.array([(f[0], f[i], f[i + 1]) for f in part.faces for i in range(1, len(f) - 1)])
	return v[corner], np.array([str(island).split(".")[0] for f, island in zip(part.faces, part.islands) for _ in range(len(f) - 2)])


def related(rig, a, b):
	return any(q in rig and rig[q].parent == p for p, q in ((a, b), (b, a)))


def swept(nodes, rig, name, steps, laid_):
	# {(moving part, its island, other part, its island): (most edges through, the drive's value then, near where, how deep at most, metres)}
	drive, start, end, held, side = RUNS[name]
	some = [n for n in laid_ if not (side and n.endswith("_left") or side and "_left_" in n)]
	first, found = look.places(rig, held), {}
	reach = [look.read(j.entry["keys"], end) for j in rig.values() if j.entry and j.entry.get("drive") == drive]
	if not reach:
		raise ValueError(f"nothing answers to {drive}")
	for value in np.linspace(start, end, steps):
		of = look.places(rig, held | {drive: value})
		pose = {n: of(n if n in rig else None) for n in some}
		still = {n: first(n if n in rig else None) for n in some}
		moving = {n for n in some if not all(np.allclose(p, q, atol=1e-7) for p, q in zip(pose[n], still[n]))}
		if not moving:
			continue
		at = {n: laid_[n][0] @ pose[n][0].T + pose[n][1] for n in some}
		edge = {n: edges(at[n]) for n in some}
		for n in sorted(moving):
			for m in some:
				if m == n or m in moving and m < n or related(rig, n, m):
					continue
				for a, b in ((n, m), (m, n)):      # a fixed edge can go through a moving face where no moving edge meets a fixed one
					hit, deep, through = pierced(edge[a], at[b])
					lit = hit >= 0
					own, other = np.tile(laid_[a][1], 3)[lit], laid_[b][1][hit[lit]]
					for pair, count in collections.Counter(zip(own.tolist(), other.tolist())).items():
						key = (n, pair[0], m, pair[1]) if a == n else (n, pair[1], m, pair[0])
						these = (own == pair[0]) & (other == pair[1])
						was = found.get(key, (0, 0, 0, 0))
						far = max(was[3], float(deep[lit][these].max()))
						found[key] = (count, round(float(value), 3), through[lit][these].mean(0).round(2).tolist(), far) if count > was[0] else (*was[:3], far)
	return found


def main():
	arguments, steps = sys.argv[1:], 13
	if "--steps" in arguments:
		i = arguments.index("--steps")
		steps = int(arguments[i + 1])
		del arguments[i : i + 2]
	nodes, rig = look.built()
	shapes = {name: laid(part) for name, part in nodes.items() if part.faces and not name.startswith(("rack_", "launcher_", "pylon_", "reflector"))}
	for name in arguments[0].split(",") if arguments else RUNS:
		found = swept(nodes, rig, name, steps, shapes)
		print(f"--- {name}: {len(found)} contacts", flush=True)
		for (n, own, m, other), (count, value, where, far) in sorted(found.items(), key=lambda x: -x[1][3]):
			print(f"  {1000 * far:.0f} mm: {n} ({own}) through {m} ({other}): {count} edges at {value}, near {where}", flush=True)


if __name__ == "__main__":
	main()
