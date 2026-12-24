# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The jet's faces as a renderer meets them, by the Ford's two checks (../ford/sides.py, ../ford/stacks.py):
#
# - Which parts' faces are seen from behind. The build draws every paint on both sides (glTF doubleSided); pack.py
#   draws on its front only each part's paint none of whose backs can be seen, and reads which those are from the
#   file this writes: {"backs": {node: {paint: [faces, m2, pose]}}}. A back is seen where a ray behind the face meets
#   nothing opaque, in any of POSES, from outside and from the seat (first person draws the jet without its simple
#   cockpit and pilot, SEAT), or where nothing opaque stands between it and the pilot's eye or a mirror's glass
#   (EYES), which lie inside the jet. A store part is tried alone too, since a loadout can hang it without its
#   neighbours.
# - Which faces lie too little behind another facing the same way for the depth buffer to part them (near): from
#   outside at the range where the place still spans three pixels (../ford/depth.py), and from the seat, whose camera's
#   near plane is far closer (SEATED), where it lies. Printed as findings for build.py, and written as "stacks". They
#   tear however the paint is drawn. The ship's own search pairs every two faces nearly in one plane, which a finely
#   curved skin is made of; this one looks down from points on each face instead.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P faces.py -- OUT.glb OUT.json FACES.json [--no-stacks]
import collections, json, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ford"))
sys.path.insert(0, str(HERE.parent / "verify"))
import model as verify  # noqa: E402
import sides  # noqa: E402
import stacks  # noqa: E402

# m2: the smallest face tried. From the seat the canopy's frame is half a metre off, where a pixel is half a
# millimetre; the ship's check passes over a square centimetre
SMALL = 1e-6
# What the poses drive (the points file's drives): at rest, in the air clean and drooped, each mechanism part way and
# at its far end, the gear part way with its doors open, the wings folded
POSES = {
	"rest": {},
	"flying": {"load": 7.5, "stabilator.left": 0.3, "stabilator.right": -0.3, "aileron.left": 0.4, "aileron.right": -0.4, "rudder": 0.5, "slat": 0.5, "nozzle": 1, "speedbrake": 1, "stores": 1},
	"landing": {"gear": 1, "slat": 0.6, "trailing.left": 0.78, "trailing.right": 0.78, "aileron.left": 0.5, "aileron.right": 0.5, "hook": 1, "swing": 0.2, "probe": 1, "bar": 1, "oleo.nose": 0.3, "oleo.left": 0.3, "oleo.right": 0.3},
	"travelling": {"gear.doors": 1, "gear.nose": 0.5, "gear.main": 0.5, "hook": 0.5, "probe": 0.5, "speedbrake": 0.5, "canopy": 0.5, "trailing.left": 0.4, "trailing.right": 0.4, "nozzle": 0.5},
	"parked": {"gear": 1, "fold": 1, "canopy": 1, "scoop": 1, "cabin": 1, "stores": 1, "steering": 1.2},
}
SEAT = ("cockpit", "cockpit_panels", "cockpit_combiner", "cockpit_canopy", "canopy_actuator", "canopy_actuator_tube", "pilot")   # what first person hides (engine.ts pit_new_attach)

# Where first person looks from, metres from the design eye (the points file's `eye`): the eye as the head and the seat
# move it, and the canopy's three mirrors (the cockpit's points file), whose rear view is drawn from their glass
EYES = np.array([(x, y, z) for x in (-0.15, 0, 0.15) for y in (-0.1, 0, 0.1) for z in (-0.15, 0, 0.15)] + [(0.281, 0.095, 0), (0.213, -0.193, -0.33), (0.213, -0.193, 0.33)])


# The squares sought where faces lie one behind another, metres across, each found where CELLS by CELLS of its cells
# are all covered; the points tried stand SPACING apart; a face is sought behind another as deep as the largest needs;
# and faces within EVEN of each other lie in one plane
SIZES = [2 * 2 ** (-k / 2) for k in range(11)]   # to 6 cm
CELLS = 4
SPACING = 0.012
BEHIND = stacks.needed(SIZES[0])
EVEN = 2e-5
SEATED = 0.05   # metres: the cockpit pass's near plane (engine.ts cockpit_cam)


def unbroken(cast, point, eye):
	# Whether nothing the caster holds stands between a point and an eye: sides.py casts as far as its REACH
	away = eye - point
	distance = float(np.linalg.norm(away))
	reach, sides.REACH = sides.REACH, distance
	try:
		return not cast(point, away / distance)
	finally:
		sides.REACH = reach


def seen(tris, nodes, names, clear, known=(), eyes=()):
	# {(node, paint): [their places in tris]} of the opaque faces whose backs are seen, leaving out the node paints
	# already known: what sides.failing answers for paints drawn on one side, casting behind each face alone, only until
	# a ray gets away, and asking for a twin only then; and those whose backs one of `eyes` sees
	opaque = ~np.isin(names, list(clear))
	cast, covered = sides.caster(tris[opaque]), sides.twins(tris[opaque])
	pairs, which = np.unique(np.char.add(np.char.add(nodes, "\t"), names), return_inverse=True)
	done = np.array([tuple(p.split("\t")) in known for p in pairs])[which]
	normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	size = np.linalg.norm(normal, axis=1) / 2
	rays, out = sides.hemisphere(), collections.defaultdict(list)
	for i in np.flatnonzero(opaque & ~done & (size > SMALL)):
		n = normal[i] / (2 * size[i])
		u = np.cross(n, [0, 0, 1] if abs(n[2]) < 0.9 else [1, 0, 0])
		u /= np.linalg.norm(u)
		behind = rays @ np.array([u, np.cross(n, u), -n])
		middle = tris[i].mean(axis=0)
		points = [middle] if size[i] < sides.LARGE else [middle] + [middle + 0.6 * (corner - middle) for corner in tris[i]]
		before = [e for e in eyes if (e - middle) @ n < -2e-3]   # the eyes behind the face
		if any((not all(cast(p - n * 2e-3, ray) for ray in behind) or any(unbroken(cast, p - n * 2e-3, e) for e in before)) and not covered(np.array([p]), n)[0] for p in points):
			out[(str(nodes[i]), str(names[i]))].append(i)
	return out


def area(tris):
	return float(np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1).sum() / 2)


def backs(shown, joints, clear, stores=(), poses=POSES, eyes=()):
	# {node: {paint: [faces, m2, pose]}} of the parts' paints any of whose backs is seen in any pose, as the first pose
	# that shows one shows them ("alone" a store part's without its neighbours)
	found = {}

	def note(pose, tris, nodes, names, eyes=()):
		known = {(node, paint) for node, paints in found.items() for paint in paints}
		for (node, paint), places in seen(tris, nodes, names, clear, known, eyes).items():
			found.setdefault(node, {})[paint] = [len(places), round(area(tris[places]), 6), pose]
	for label, drives in poses.items():
		tris, nodes, names = stacks.triangles(shown, verify.pose(joints, drives))
		note(label, tris, nodes, names)
		keep = ~np.isin(nodes, SEAT)
		if len(eyes) or not keep.all():
			note(label, tris[keep], nodes[keep], names[keep], eyes)
	tris, nodes, names = stacks.triangles(shown, verify.pose(joints, {"stores": 1}))
	for part in stores:
		own = nodes == part
		if own.any():
			note("alone", tris[own], nodes[own], names[own])
	return found


def piercer(tris):
	# The faces a line meets from a point down along a direction, to BEHIND: [(face, how far)], those in the point's own
	# plane among them. In Blender by a BVH tree, else numpy (slow: for a small model)
	try:
		from mathutils import Vector
		from mathutils.bvhtree import BVHTree
	except ImportError:
		a, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]

		def pierced(point, down):
			p = np.cross(down, e2)
			det = np.einsum("ij,ij->i", e1, p)
			inv = 1 / np.where(np.abs(det) > 1e-12, det, np.inf)
			q = point - a
			u, c = np.einsum("ij,ij->i", q, p) * inv, np.cross(q, e1)
			v, t = (c @ down) * inv, np.einsum("ij,ij->i", e2, c) * inv
			return [(int(i), max(float(t[i]), 0.0)) for i in np.flatnonzero((inv != 0) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= -EVEN) & (t < BEHIND))]
		return pierced
	verts = tris.reshape(-1, 3)
	tree = BVHTree.FromPolygons([Vector(v) for v in verts], [tuple(f) for f in np.arange(len(verts)).reshape(-1, 3)], all_triangles=True, epsilon=0.0)

	def pierced(point, down):
		at, way, out, depth = Vector(point), Vector(down), [], EVEN
		for _, _, i, _ in tree.find_nearest_range(at, EVEN):
			out.append((i, 0.0))
		while depth < BEHIND:
			_, _, i, d = tree.ray_cast(at + way * depth, way, BEHIND - depth)
			if i is None:
				break
			out.append((i, depth + d))
			depth += d + EVEN
		return out
	return pierced


def spread(t):
	# Points inside a triangle, about SPACING apart, in rows along its longest side, each low enough in its strip to reach
	# near the ends of a sliver
	first = int(np.linalg.norm(np.roll(t, -1, axis=0) - t, axis=1).argmax())
	a, b, c = np.roll(t, -first, axis=0)
	length = np.linalg.norm(b - a)
	rows = max(1, int(np.ceil(np.linalg.norm(np.cross(b - a, c - a)) / length / SPACING)))
	low, out = min(0.5, rows * SPACING / 2 / max(np.linalg.norm(c - a), np.linalg.norm(c - b))), []
	for up in (np.arange(rows) + low) / rows:
		count = max(1, int(np.ceil(length * (1 - up) / SPACING)))
		out.append(a + up * (c - a) + ((np.arange(count) + 0.5) / count * (1 - up))[:, None] * (b - a))
	return np.concatenate(out)


def covered(flat, size):
	# Which of some points in a plane lie in the first square, `size` across, whose every cell holds one: none where no square does
	cell = np.floor(flat / (size / CELLS)).astype(int)
	cell -= cell.min(axis=0)
	grid = np.zeros(cell.max(axis=0) + 2, int)
	grid[cell[:, 0] + 1, cell[:, 1] + 1] = 1
	total = grid.cumsum(axis=0).cumsum(axis=1)
	full = total[CELLS:, CELLS:] - total[:-CELLS, CELLS:] - total[CELLS:, :-CELLS] + total[:-CELLS, :-CELLS] if min(total.shape) > CELLS else np.zeros((0, 0))
	places = np.argwhere(full == CELLS * CELLS)
	return ((cell >= places[0]) & (cell < places[0] + CELLS)).all(axis=1) if len(places) else np.zeros(len(flat), bool)


def beneath(tris, nodes, names, eye=None):
	# Where a face lies behind another facing the same way: {(behind, front, the axis they face most): rows of the point,
	# the gap and how near the eye lets them lie (0 where it does not see the point; infinite, seen from outside)}
	normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	size = np.linalg.norm(normal, axis=1) / 2
	normal /= np.maximum(2 * size, 1e-12)[:, None]
	pierced, cast, out = piercer(tris), sides.caster(tris), collections.defaultdict(list)
	for j in np.flatnonzero(size > SMALL):
		n = normal[j]
		facing = int(np.abs(n).argmax())
		for p in spread(tris[j]):
			under = [(i, gap) for i, gap in pierced(p, -n) if i != j and normal[i] @ n > stacks.FACING]
			if not under:
				continue
			above = p + n * 2e-3
			outside, seat = not cast(above, n), 0.0
			if eye is not None and unbroken(cast, above, eye):
				seat = stacks.STEPS * float((eye - p) @ (eye - p)) / (SEATED * 2 ** 24)
			for i, gap in under if outside or seat else ():
				out[(str(nodes[i]), str(names[i])), (str(nodes[j]), str(names[j])), facing].append((*p, gap, seat, outside))
	return out


def near(shown, joints, paints, eye=None, poses=("rest", "landing")):
	# The places a face lies too little behind another facing the same way, worst first: each {behind, front (node, paint),
	# view, gap, needed, size, points}, the largest of a pair in each view; from the seat without what first person hides
	out = {}
	for label in poses:
		tris, nodes, names = stacks.triangles(shown, verify.pose(joints, POSES[label]))
		keep = ~np.isin(nodes, SEAT)
		for view, some, at in [("outside", np.ones(len(tris), bool), None)] + ([("the seat", keep, np.asarray(eye, float))] if eye is not None else []):
			for (behind, front, facing), rows in beneath(tris[some], nodes[some], names[some], at).items():
				rows = np.array(rows)
				points, gap, seat = rows[:, :3], rows[:, 3], rows[:, 4]
				for size in SIZES:
					low = gap < seat if at is not None else (rows[:, 5] > 0) & (gap < stacks.needed(size))
					if not low.any():
						continue
					held = covered(np.delete(points[low], facing, axis=1), size)
					if held.any():
						gaps = gap[low][held]
						key = (frozenset((behind, front)) if gaps.max() < EVEN else (behind, front), view)   # two in one plane lie each behind the other
						place = {"behind": behind, "front": front, "view": view, "gap": float(np.median(gaps)), "size": size, "points": points[low][held],
							"needed": float(np.median(seat[low][held])) if at is not None else stacks.needed(size)}
						if key not in out or place["gap"] / place["needed"] < out[key]["gap"] / out[key]["needed"]:
							out[key] = place
						break
	return sorted(out.values(), key=lambda p: p["gap"] / p["needed"])


def main():
	args = sys.argv[sys.argv.index("--") + 1:]
	shown, document = verify.Model(args[0]), json.loads(Path(args[1]).read_text())
	joints, paints = verify.joints(document), stacks.paints(args[0])
	clear = {n for n, (_, through) in paints.items() if through}
	points = document.get("points", {})
	found = backs(shown, joints, clear, points.get("stores", ()), eyes=np.array(points["eye"]) + EYES if "eye" in points else ())
	for node in sorted(found):
		print(f"{node}: " + ", ".join(f"{paint} {count} faces ({size * 1e4:.1f} cm2, {pose})" for paint, (count, size, pose) in sorted(found[node].items())), flush=True)
	drawn = sum(1 for n in shown.nodes if n["mesh"] is not None for _ in shown.meshes[n["mesh"]])
	print(f"backs: seen in {sum(len(p) for p in found.values())} of {drawn} parts' paints", flush=True)
	written = {"backs": found, "stacks": []}
	Path(args[2]).write_text(json.dumps(written, indent=1) + "\n")   # what pack.py reads, before the longer search
	for p in [] if "--no-stacks" in args else near(shown, joints, paints, points.get("eye")):
		at = p["points"].mean(axis=0)
		print(f"NEAR {'/'.join(p['behind'][:2])} {p['gap'] * 1000:.2f} mm behind {'/'.join(p['front'])}: {p['size'] * 1000:.0f} mm across, needs {p['needed'] * 1000:.2f} mm from {p['view']}; at ({at[0]:.3f}, {at[1]:.3f}, {at[2]:.3f})")
		written["stacks"].append({"behind": list(p["behind"][:2]), "front": list(p["front"]), "view": p["view"], "gap": p["gap"], "needed": p["needed"], "size": p["size"], "at": np.round(at, 4).tolist()})
	print(f"stacks: {len(written['stacks'])} places nearer than their size needs", flush=True)
	Path(args[2]).write_text(json.dumps(written, indent=1) + "\n")


if __name__ == "__main__":
	main()
