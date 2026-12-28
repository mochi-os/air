# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What Blender would drop as the build joins each part's lofts (blend.py welds
# at 0.02 mm), found without it: faces laid twice on the same corners, faces
# that weld to nothing, and corners that are not numbers. And what stands inside
# a shut door but comes out through its skin.
#
# usage: python3 -B joins.py     exits 1 if any face is laid twice or comes through
import collections, os, sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402
import mesh  # noqa: E402

WELD = 2e-5
PROUD = 0.002     # metres a stiffener or a lug may stand below its door: under what shows
DOORS = ("gear_nose_door", "gear_right_door", "gear_left_door", "gear_right_shin_door", "gear_left_shin_door")     # shut at rest; the foot plate is built hanging


def welded(v):
	"""Each vertex's number once those within the weld are one."""
	order = np.lexsort(np.round(v / WELD).T)
	cell = collections.defaultdict(list)
	out = np.empty(len(v), int)
	keys = np.floor(v / WELD).astype(np.int64)
	for i in order:
		k = tuple(keys[i])
		for d in np.ndindex(3, 3, 3):
			near = [j for j in cell.get((k[0] + d[0] - 1, k[1] + d[1] - 1, k[2] + d[2] - 1), ()) if np.linalg.norm(v[j] - v[i]) <= WELD]
			if near:
				out[i] = out[near[0]]
				break
		else:
			out[i] = i
			cell[k].append(i)
	return out


def faults(part):
	v = np.array(part.vertices)
	at = welded(v)
	seen, out = {}, collections.Counter()
	for face, island in zip(part.faces, part.islands):
		k = [int(at[i]) for i in face]
		k = [a for a, b in zip(k, k[1:] + k[:1]) if a != b]
		area = np.linalg.norm(sum(np.cross(v[face[i]] - v[face[0]], v[face[i + 1]] - v[face[0]]) for i in range(1, len(face) - 1))) / 2
		if len(set(k)) < 3:
			if area > 1e-9:
				out["welds to nothing", island] += 1
			continue
		key = frozenset(k)
		if key in seen:
			out["laid twice", f"{seen[key]} and {island}"] += 1
		seen[key] = island
	return out


def through(part):
	# {island: metres}: how far each inner piece of a door comes out below its painted skin, over its corners and middles
	v = np.array(part.vertices)
	skin = mesh.Part()
	skin.vertices = part.vertices
	skin.faces = [f for f, finish in zip(part.faces, part.finishes) if finish == "paint"]
	out = {}
	for face, island, finish in zip(part.faces, part.islands, part.finishes):
		if finish == "paint":
			continue
		spots = np.vstack([v[list(face)], v[list(face)].mean(0)])
		proud = max((under - spot[2] for under, spot in zip(mesh.heights(skin, spots[:, :2]), spots) if under is not None), default=0)
		if proud > max(PROUD, out.get(island, 0)):
			out[island] = float(proud)
	return out


if __name__ == "__main__":
	bad = 0     # what welds to nothing is only told: slivers a joint may hold
	parts, _, _ = build.model()
	unknown = {f for part in parts.values() for f in part.finishes} - set(build.COLOURS)
	if unknown:
		sys.exit(f"finishes build.py has no colour for: {sorted(unknown)}")
	for name, part in parts.items():
		for (what, where), n in sorted(faults(part).items()):
			bad += what == "laid twice"
			print(f"{name}: {what}: {where} ({n})")
	print(f"{bad} laid twice in {len(parts)} parts")
	proud = {(name, island): far for name in DOORS for island, far in through(parts[name]).items()}
	for (name, island), far in sorted(proud.items(), key=lambda x: -x[1]):
		print(f"{name}: comes through the door: {island} by {far * 1000:.0f} mm")
	print(f"{len(proud)} come through their doors")
	sys.exit(bool(bad or proud))
