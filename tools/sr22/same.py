# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Whether a painted build still shows what the whole shape does, once what nobody sees has been left out of it and the rest thinned:
# lines drawn at the whole shape from all round, however its doors, surfaces, legs and covers stand and with each outer wing gone, and
# from both seats past the cockpit, must meet the build where they meet the shape, to within OFF of it. And what lies close over another
# surface, a seam's strip or a screw's head, must still lie over it once both are thinned.
#
# usage: python3 -I same.py sr22|sr22t MODEL.glb COCKPIT.glb [--lines COUNT] [--scratch DIR]     (the shape is gathered, then Blender casts)
#        exits 1 where more than FEW lines in a million miss
import collections, json, math, os, struct, subprocess, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
OFF, FEW = 0.0025, 20   # metres, the most the thinning moves a surface where it curves tightest; lines in a million
SHUT = 0.7   # of the lines round a place that meet the aircraft: more, and it is inside it
PATCHED, LOST = 300, 0.02   # points looked at on each patch; the share of them another finish may come to cover
ASIDE = 0.0004   # metres: an edge between two finishes may move by what each of them may, so a point counts as covered only where its own shows nowhere this near
RANDOM = 8   # poses of its own beside unseen.POSES, every drive anywhere in its travel


def meshes(path):
	"""A build's triangles at rest by node: {name: places}, its panes and what is drawn over the skin left out."""
	import numpy as np
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data, out = json.loads(raw[20:20 + size]), raw[28 + size:], {}

	def read(i, wide):
		a = document["accessors"][i]
		view = document["bufferViews"][a["bufferView"]]
		return np.frombuffer(data, {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]], a["count"] * wide, view.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)

	def walk(i, at):
		node = document["nodes"][i]
		at = at + np.array(node.get("translation", (0, 0, 0)))
		if "mesh" in node and node["name"] not in ("registration", "propeller_disc"):
			parts = [read(p["attributes"]["POSITION"], 3)[read(p["indices"], 1).ravel()].reshape(-1, 3, 3) + at for p in document["meshes"][node["mesh"]]["primitives"] if document["materials"][p["material"]]["name"] not in ("glass", "lens")]
			if parts:
				out[node["name"]] = np.concatenate(parts)
		for kid in node.get("children", ()):
			walk(kid, at)
	for i in document["scenes"][0]["nodes"]:
		walk(i, np.zeros(3))
	return out


def main():
	sys.path[:0] = [str(HERE), str(HERE.parent)]
	import numpy as np
	import build, exterior, unseen
	words, options = sys.argv[1:], {}
	for name in ("lines", "scratch"):
		if f"--{name}" in words:
			i = words.index(f"--{name}")
			options[name] = words[i + 1]
			del words[i:i + 2]
	variant, model, cockpit = words
	m, soup = build.gather(variant)
	bad = covered(soup, options.get("scratch"))
	solid = ~np.isin(np.array(soup.paint), unseen.CLEAR)
	node, patch = np.array(soup.node)[solid], np.array(soup.patch)[solid]
	m_all, node_all = soup.places, np.array(soup.node)
	whole, made = soup.places[solid], meshes(model)
	rest = {n: exterior.posed(m, {})[n] for n in made if n in exterior.posed(m, {})}
	missing = [n for n in made if n not in set(node.tolist())]
	if missing:
		raise SystemExit(f"nodes the shape has not: {missing}")
	rng = np.random.default_rng(7)
	drives = {}
	for pose, _ in unseen.POSES:
		for k, v in pose.items():
			low, high = drives.get(k, (0, 0))
			drives[k] = min(low, v), max(high, v)
	poses = list(unseen.POSES) + [({k: float(rng.uniform(a, b)) for k, (a, b) in drives.items() if k != "parachute"}, ()) for _ in range(RANDOM)]
	with tempfile.TemporaryDirectory(dir=options.get("scratch")) as folder:
		jobs = []
		for i, (pose, gone) in enumerate([*poses, ({}, "seats")]):
			shut = exterior.posed(m, unseen.travel(m, pose))
			off = {n for n in set(node.tolist()) if (gone == "all but the outer wings" and n not in unseen.OUTER) or (isinstance(gone, tuple) and n in gone)}
			if "parachute" in pose:
				off |= {"parachute_cover", "strap_cover_right", "strap_cover_left"}
			move = lambda places, n: places @ shut[n][:3, :3].T + shut[n][:3, 3] if n in shut else places
			one, two = whole.copy(), []
			for n in set(node.tolist()):
				one[node == n] = move(one[node == n], n)
			keep = ~np.isin(node, list(off))
			two = np.concatenate([move(p, n) for n, p in made.items() if n not in off])
			extra = {"eyes": np.array([exterior.metres(np.array(e, float)) for e in unseen.EYES]), "pit": unseen.inside(cockpit)} if gone == "seats" else {}
			shell = m_all.copy()   # with its panes: what shuts a camera out
			for n in shut:
				shell[node_all == n] = move(shell[node_all == n], n)
			np.savez(f"{folder}/{i}.npz", one=one[keep], two=two, shell=shell[~np.isin(node_all, list(off))], patch=np.flatnonzero(keep), **extra)
			jobs.append((i, pose, gone))
		kids = [subprocess.Popen(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(HERE / "same.py"), "--", folder, str(k), "4", str(len(jobs)), options.get("lines", "200000")], stdout=subprocess.DEVNULL) for k in range(4)]
		if any([kid.wait() for kid in kids]):
			raise SystemExit("a cast failed")
		for i, pose, gone in jobs:
			z = np.load(f"{folder}/{i}-out.npz")
			lost = collections.Counter(patch[z["face"]].tolist())
			share = len(z["face"]) / max(int(z["count"]), 1) * 1e6
			bad += share > FEW
			print(f"{'FAIL' if share > FEW else 'ok'}: {share:.0f} lines in a million miss, of {int(z['count'])}, the furthest {z['far'].max(initial=0) * 1000:.1f} mm: {gone or json.dumps({k: round(v, 2) for k, v in pose.items()}) or 'at rest'} {lost.most_common(8)}", flush=True)
			for k in np.argsort(-z["far"])[:4]:
				print("      ", patch[z["face"][k]], np.round(z["at"][k] / 0.0254 * (-1, 1, 1) + (145, 90, 0), 1).tolist(), f"{z['far'][k] * 1000:.1f} mm")
	return bad > 0


def covered(soup, folder=None):
	"""How many patches come under another finish as the shape is thinned, each named."""
	import copy
	import build, fewer
	return under(soup, fewer.simpler(copy.copy(soup), build.room(soup), folder, build.STEP), folder)


def under(soup, after, folder=None):
	"""And how many do from one shape to another of the same patches."""
	import numpy as np
	import build
	tell = lambda s: (np.array([f"{a}/{b}" for a, b in zip(s.node, s.patch)]), np.array(s.paint))
	names, number = np.unique(tell(soup)[0], return_inverse=True)
	finishes = np.unique(soup.paint)
	with tempfile.TemporaryDirectory(dir=folder) as place:
		coat = lambda s: np.searchsorted(finishes, tell(s)[1])
		of, paint = number, coat(soup)
		size = np.linalg.norm(np.cross(soup.places[:, 1] - soup.places[:, 0], soup.places[:, 2] - soup.places[:, 0]), axis=1)
		order = np.argsort(of, kind="stable")
		starts, rng = np.searchsorted(of[order], np.arange(len(names) + 1)), np.random.default_rng(3)
		face = np.concatenate([rng.choice(mine, PATCHED, p=size[mine] / size[mine].sum()) for mine in np.split(order, starts[1:-1])])
		at = np.einsum("ij,ijk->ik", rng.dirichlet((1, 1, 1), len(face)), soup.places[face])
		way = np.cross(soup.places[face, 1] - soup.places[face, 0], soup.places[face, 2] - soup.places[face, 0]) / size[face][:, None]
		across = np.cross(way, np.eye(3)[np.abs(way).argmin(1)])
		across /= np.linalg.norm(across, axis=1)[:, None]
		beside = np.concatenate([at + ASIDE * v for v in (across, -across, np.cross(way, across), -np.cross(way, across))])
		kids = []
		for name, s, spots in (("one", soup, at), ("two", after, np.concatenate([at, beside]))):
			np.savez(f"{place}/{name}.npz", places=s.places, at=spots, way=np.tile(way, (len(spots) // len(at), 1)))
			kids.append(subprocess.Popen(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(HERE / "same.py"), "--", f"{place}/{name}"], stdout=subprocess.DEVNULL))
		if any([kid.wait() for kid in kids]):
			raise SystemExit("a cast failed")
		one, two = np.load(f"{place}/one.npy"), np.load(f"{place}/two.npy")
		top = (one >= 0) & (of[one] == of[face])
		shows = ((two >= 0) & (coat(after)[two] == np.tile(paint[face], 5))).reshape(5, -1)
		gone = top & (two[:len(face)] >= 0) & ~shows.any(0)
		shown, lost = top.reshape(-1, PATCHED).sum(1), gone.reshape(-1, PATCHED).sum(1)
	deep = np.isin(np.arange(len(names)), number[np.isin(np.array(soup.paint), list(build.DEEP))])
	bad = np.flatnonzero(lost > np.where(deep, 3 * LOST, LOST) * PATCHED)   # more where it is seen through a pane or an opening, as it may move more
	print(f"{'FAIL' if len(bad) else 'ok'}: {len(bad)} of {(shown > 0).sum()} patches come under another finish, the worst by {(lost / PATCHED).max():.0%}", flush=True)
	for i in bad[np.argsort(-lost[bad])]:
		print(f"       {names[i]}: {shown[i] / PATCHED:.0%} of it on top, {lost[i] / PATCHED:.0%} lost", flush=True)
	return len(bad)


def down(name, high=0.003):
	"""The face seen looking straight down at each place from close over it, -1 where none is."""
	import numpy as np
	from mathutils import Vector
	from mathutils.bvhtree import BVHTree
	z = np.load(f"{name}.npz")
	tree = BVHTree.FromPolygons(z["places"].reshape(-1, 3).tolist(), np.arange(len(z["places"]) * 3).reshape(-1, 3).tolist())
	out = np.full(len(z["at"]), -1)
	for i, (p, w) in enumerate(zip(z["at"].tolist(), z["way"].tolist())):
		way = -Vector(w)
		at, left = Vector(p) - way * high, 2 * high
		while left > 0:
			hit, normal, k, off = tree.ray_cast(at, way, left)
			if hit is None:
				break
			front = [f for _, n, f, _ in [*tree.find_nearest_range(hit, 1e-6), (hit, normal, k, 0)] if n.dot(way) < 0]   # drawn from here: a sheet's two sides lie on one place, and on a long sliver the hit lies off it by more than the search
			if front:
				out[i] = min(front)
				break
			at, left = hit + way * 1e-6, left - off - 1e-6
	np.save(f"{name}.npy", out)


def cast(folder, first, step, count, lines):
	import numpy as np
	from mathutils import Vector
	from mathutils.bvhtree import BVHTree
	for i in range(first, count, step):
		z = np.load(f"{folder}/{i}.npz")
		one, two = z["one"], z["two"]
		tree = lambda t: BVHTree.FromPolygons(t.reshape(-1, 3).tolist(), np.arange(len(t) * 3).reshape(-1, 3).tolist())
		rng = np.random.default_rng(i)
		area = np.linalg.norm(np.cross(one[:, 1] - one[:, 0], one[:, 2] - one[:, 0]), axis=1)
		aim = rng.choice(len(one), lines, p=(np.sqrt(area) + area * 100) / (np.sqrt(area) + area * 100).sum())   # the small faces too
		mix = rng.dirichlet((1, 1, 1), lines)
		at = np.einsum("ij,ijk->ik", mix, one[aim])
		if "eyes" in z:
			start = z["eyes"][rng.integers(len(z["eyes"]), size=lines)] + rng.normal(0, 0.02, (lines, 3))
			solid = np.concatenate([one, z["pit"]]), np.concatenate([two, z["pit"]])
		else:
			way = rng.normal(size=(lines, 3))
			start = at + way / np.linalg.norm(way, axis=1, keepdims=True) * rng.uniform(1, 14, (lines, 1))
			solid = one, two
		a, b, shell = tree(solid[0]), tree(solid[1]), tree(z["shell"])
		round_about = [Vector(v).normalized() for v in rng.normal(size=(24, 3)).tolist()]
		low, high = z["shell"].reshape(-1, 3).min(0), z["shell"].reshape(-1, 3).max(0)
		face, far, where, cast = [], [], [], 0
		for s, t in zip(start.tolist(), at.tolist()):
			if "eyes" not in z and all(low[q] < s[q] < high[q] for q in range(3)) and sum(shell.ray_cast(Vector(s), v)[0] is not None for v in round_about) > SHUT * len(round_about):
				continue   # inside the closed body, where no camera stands
			cast += 1
			s = Vector(s)
			way = (Vector(t) - s).normalized()
			hit, normal, k, _ = a.ray_cast(s, way)
			if hit is None or k >= len(one) or normal.dot(way) > 0:   # past it, into the cockpit, or on a back, which is not drawn
				continue
			new, _, _, _ = b.ray_cast(s, way)
			gap = b.find_nearest(hit)[3]
			if new is not None and (new - s).length < (hit - s).length:
				gap = max(gap, a.find_nearest(new)[3])   # what now stands before it was there before
			if gap > OFF:
				face.append(int(z["patch"][k]))
				far.append(gap)
				where.append(tuple(hit))
		np.savez(f"{folder}/{i}-out.npz", face=np.array(face, int), far=np.array(far, float), at=np.array(where, float).reshape(-1, 3), count=cast)


if __name__ == "__main__":
	if "--" in sys.argv:
		folder, *numbers = sys.argv[sys.argv.index("--") + 1:]
		cast(folder, *map(int, numbers)) if numbers else down(folder)
	else:
		raise SystemExit(main())
