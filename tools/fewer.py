# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Fewer triangles for the same shape: gltfpack's simplifier (gltfpack-native; texswap.py says where it comes from), run before
# the sheets are laid, so that no island's edge holds it. A face keeps the patch, the finish and the node it is of, an edge between two of them stays, and
# so does every open edge; a sliver left folded out of the surface is swapped away. A sheet seen from both sides, two faces back to back on the same corners, stays one. The simplifier keeps
# to the distance asked on the whole, not everywhere: asked for 2 mm, it moved a wire of HMS Defender's by 18, a dome by 16 and plating at
# her bow by 15. held() measures what it moved, and does again what went too far. numpy only, but that Blender measures; the simplifier runs
# sandboxed.
import copy, json, os, shutil, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TOOL, SANDBOX = HERE / "gltfpack-native", Path.home() / "bin" / "bwrap-build"
LEAST = 2e-10   # twice the area of the least face kept, square metres
FOLD, STEP = 6.0, 0.002   # degrees a face may stand from the shading its corners were given, before the edge under it is swapped; metres the surface may move there at most
KEPT = ("node", "paint", "wears", "smooth", "patch", "region", "piece")
SHARES = (1, 0.5, 0.25, 0.1, 0)   # of the distance asked, what held() asks the simplifier for in turn; 0 leaves a piece alone
ALONG = 16   # places along each diagonal, less one, at which a swap is measured
SPACE, MOST = 0.03, 60   # metres between the places strayed() measures along an edge, and the most of them


def paired(places):
	"""By triangle, the one that lies back to back with it on the same corners, or -1."""
	_, corner = np.unique(np.round(places.reshape(-1, 3) * 1e5).astype(np.int64), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	first = corner.argmin(1)
	corner = np.stack([corner[np.arange(len(corner)), (first + k) % 3] for k in range(3)], 1)   # from its least on, the way it is wound
	_, of, count = np.unique(np.sort(corner, 1), axis=0, return_inverse=True, return_counts=True)
	of = of.reshape(-1)
	order = np.argsort(of, kind="stable")
	order = order[count[of[order]] == 2].reshape(-1, 2)
	order = order[corner[order[:, 0], 1] == corner[order[:, 1], 2]]
	out = np.full(len(places), -1)
	out[order[:, 0]], out[order[:, 1]] = order[:, 1], order[:, 0]
	return out


def apart(places, gap=1e-4):
	"""The same with such pairs held a little apart, each on the side it is seen from: to a line traced from one, the other would lie over it."""
	way = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	way /= np.maximum(np.linalg.norm(way, axis=1), 1e-15)[:, None]
	return places + (way * (gap * (paired(places) >= 0))[:, None])[:, None]


def simpler(soup, off, folder=None, step=None):
	"""The model in fewer faces, each within about some metres of where it was (off, by triangle; 0 leaves it alone). Nothing holds a thin or
	a long part to that: held() does. `step`: how far the surface may move where a sliver is swapped away, `off` unless given. Asked for
	0.2 mm and held to it there, the SR22's skin kept 123 slivers over 45 degrees out of their shading, one of them half an inch proud;
	given 2 mm there, 2, and none through the letters over it."""
	names = [n for n in KEPT if hasattr(soup, n)]
	rows, joint, off = list(zip(*(getattr(soup, n) for n in names))), np.array(soup.node), np.array(off, float)
	twin = paired(soup.places)
	twin[joint[twin] != joint] = -1
	one = twin > np.arange(len(twin))   # the first of a pair stands for both
	off[one] = np.minimum(off[one], off[twin[one]])
	rows = [(r, rows[j] if j > i else None) for i, (r, j) in enumerate(zip(rows, twin.tolist()))]
	left = (twin < 0) | one
	number = {r: i for i, r in enumerate(dict.fromkeys(rows))}
	kind = np.array([number[r] for r in rows])
	jobs = [(node, by, np.flatnonzero(left & (joint == node) & (off == by))) for node in dict.fromkeys(soup.node) for by in np.unique(off[left & (joint == node)]).tolist()]
	with tempfile.TemporaryDirectory(dir=folder) as place, ThreadPoolExecutor(4) as pool:
		tool = Path(place) / "gltfpack"
		shutil.copy(TOOL, tool)

		def made(job):
			i, (_, by, mine) = job
			if not by or len(mine) < 24:
				return soup.places[mine], soup.normals[mine], kind[mine]
			return fair(*run(tool, Path(place) / str(i), soup.places[mine], soup.normals[mine], kind[mine], by), step=min(by, STEP) if step is None else step)
		out = list(pool.map(made, enumerate(jobs)))
	soup.places, soup.normals, of = (np.concatenate(v) for v in zip(*out))
	# one whose corners now stand in a line shows nothing, and has no way to lie on a sheet
	wide = np.linalg.norm(np.cross(soup.places[:, 1] - soup.places[:, 0], soup.places[:, 2] - soup.places[:, 0]), axis=1) > LEAST
	soup.places, soup.normals, of = soup.places[wide], soup.normals[wide], of[wide]
	back = list(number)
	rows = [back[k][0] for k in of.tolist()]
	two = np.flatnonzero([back[k][1] is not None for k in of.tolist()])   # the other side of each sheet
	soup.places, soup.normals = np.concatenate([soup.places, soup.places[two, ::-1]]), np.concatenate([soup.normals, -soup.normals[two, ::-1]])
	rows += [back[k][1] for k in of[two].tolist()]
	for i, n in enumerate(names):
		setattr(soup, n, [r[i] for r in rows])
	return soup


def joined(soup):
	"""The number of the connected piece each triangle is of, among those of its node."""
	corner = np.unique(np.round(soup.places.reshape(-1, 3) * 1e5).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1)
	node = np.unique(soup.node, return_inverse=True)[1]
	corner = np.unique(corner * (node.max() + 1) + np.repeat(node, 3), return_inverse=True)[1].reshape(-1, 3)
	least = np.arange(corner.max() + 1)
	while True:   # each corner takes the least number among its triangles' corners
		low, before = least[corner].min(1), least.copy()
		np.minimum.at(least, corner.reshape(-1), np.repeat(low, 3))
		least = least[least]
		if (least == before).all():
			return np.unique(least[corner[:, 0]], return_inverse=True)[1].reshape(-1)


def strayed(before, after, one, two, folder=None, both=True):
	"""By piece, the furthest any place on either shape lies from the other, metres; or, not `both`, any place on `after`. `one` and `two`
	number the pieces, from 0, of the triangles of each shape. Blender measures, four pieces at a time."""
	with tempfile.TemporaryDirectory(dir=folder) as place, ThreadPoolExecutor(4) as pool:
		source = Path(place) / "in.npz"
		np.savez(source, before=before, after=after, one=one, two=two, both=both)

		def part(k):
			target = Path(place) / f"{k}.npy"
			subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(Path(__file__).resolve()), "--", str(source), str(target), str(k)], check=True, stdout=subprocess.DEVNULL)
			return np.load(target)
		return np.max(list(pool.map(part, range(4))), axis=0)


def measure():
	"""In Blender: strayed() for each fourth piece."""
	from mathutils.bvhtree import BVHTree
	source, target, k = sys.argv[sys.argv.index("--") + 1 :][:3]
	given = np.load(source)
	shapes = []
	for places, piece in ((given["before"], given["one"]), (given["after"], given["two"])):
		order = np.argsort(piece, kind="stable")
		shapes.append((places[order].astype(float), piece[order]))
	count = int(max(p.max() for _, p in shapes)) + 1
	out = np.zeros(count)
	tree = lambda t: BVHTree.FromPolygons(t.reshape(-1, 3).tolist(), np.arange(len(t) * 3).reshape(-1, 3).tolist())
	alike = lambda t: np.sort(np.unique(np.round(t.reshape(-1, 3) * 1e4).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3), axis=1)
	for n in range(int(k), count, 4):
		a, b = (p[np.searchsorted(i, n) : np.searchsorted(i, n, "right")] for p, i in shapes)
		if not len(a) or not len(b):
			out[n] = np.inf if len(b) or len(a) and given["both"] else 0
			continue
		# the faces the one has and not the other: their middles, and places all along their edges
		same = alike(np.concatenate([a, b]))
		one, two = ({tuple(q) for q in s.tolist()} for s in (same[: len(a)], same[len(a) :]))
		for mine, keys, others, whole in ((b, same[len(a) :], one, a), (a, same[: len(a)], two, b))[: 2 if given["both"] else 1]:
			new = mine[[tuple(q) not in others for q in keys.tolist()]]
			if not len(new):
				continue
			ends = np.concatenate([new[:, [i, (i + 1) % 3]] for i in range(3)])
			steps = np.clip(np.ceil(np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1) / SPACE), 2, MOST).astype(int)
			at = [new.mean(1)]
			for s in np.unique(steps):
				some, share = ends[steps == s], (np.arange(s) / s)[:, None, None]
				at.append((some[:, 0][None] + share * (some[:, 1] - some[:, 0])[None]).reshape(-1, 3))
			near = tree(whole).find_nearest
			out[n] = max(out[n], max(near(p)[3] for p in np.concatenate(at).tolist()))
	np.save(target, out)


def held(soup, off, worst=2.0, folder=None, tell=lambda *_, **__: None):
	"""simpler(), and no place further than `worst` times the distance asked from where it was: any connected piece that went further is done
	again from where it stood, asked for less, and at last left alone."""
	soup.piece, off = joined(soup).tolist(), np.array(off, float)
	names, before, left, done = [n for n in KEPT if hasattr(soup, n)], copy.copy(soup), np.arange(len(soup.node)), []

	def some(whole, which):
		out = copy.copy(whole)
		out.places, out.normals = whole.places[which], whole.normals[which]
		for n in names:
			values = getattr(whole, n)
			setattr(out, n, [values[i] for i in which.tolist()])
		return out
	for share in SHARES:
		mine = some(before, left)
		made = simpler(copy.copy(mine), off[left] * share, folder)
		if not share:
			done.append(made)
			break
		pieces, one = np.unique(mine.piece, return_inverse=True)
		two, room = np.searchsorted(pieces, made.piece), np.full(len(pieces), np.inf)
		np.minimum.at(room, one, off[left] * worst)
		far = strayed(mine.places, made.places, one, two, folder)
		bad = far > room + 1e-6   # (0 asked for is 0 moved, but for the rounding)
		done.append(some(made, np.flatnonzero(~bad[two])))
		left = left[bad[one]]
		tell(f"asked for {share:.0%}: {int(bad.sum())} of {len(pieces)} pieces moved too far, the furthest {far[np.isfinite(far)].max() * 1000:.1f} mm; {len(left)} triangles to do again", flush=True)
		if not len(left):
			break
	soup.places, soup.normals = (np.concatenate([getattr(d, n) for d in done]) for n in ("places", "normals"))
	for n in names:
		setattr(soup, n, [v for d in done for v in getattr(d, n)])
	del soup.piece
	return soup


def turn(places, normals):
	"""How far each triangle stands from the shading of its corners, degrees."""
	way, mean = np.cross(places[..., 1, :] - places[..., 0, :], places[..., 2, :] - places[..., 0, :]), normals.sum(-2)
	size = np.maximum(np.linalg.norm(way, axis=-1) * np.linalg.norm(mean, axis=-1), 1e-20)
	return np.degrees(np.arccos(np.clip((way * mean).sum(-1) / size, -1, 1)))


def off_faces(at, faces):
	"""How far each place lies from the nearer of its own two triangles: places n x 3, faces n x 2 x 3 x 3."""
	out = np.full(len(at), np.inf)
	for k in range(faces.shape[1]):
		t = faces[:, k]
		way = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		wide = np.linalg.norm(way, axis=1)
		way /= np.maximum(wide, 1e-30)[:, None]
		inside, near = wide > 1e-15, np.full(len(at), np.inf)   # (one whose corners stand in a line has edges alone)
		for i in range(3):
			one, along, to = t[:, i], t[:, (i + 1) % 3] - t[:, i], at - t[:, i]
			inside &= (np.cross(along, to) * way).sum(1) >= 0
			share = np.clip((to * along).sum(1) / np.maximum((along**2).sum(1), 1e-30), 0, 1)
			near = np.minimum(near, np.linalg.norm(at - one - share[:, None] * along, axis=1))
		out = np.minimum(out, np.where(inside, np.abs(((at - t[:, 0]) * way).sum(1)), near))
	return out


def swapped(a, b, p, d):
	"""How far the surface of the triangles abp and bad moves where their shared edge ab is swapped for dp: the furthest any place on either
	diagonal lies from the surface it is not of. Where p stands folded over the other face the two do not cross, and the surface hardly
	moves; across the bend of a wire the lines they lie on may meet, far past their ends, and it goes far."""
	was, now = np.stack([np.stack([a, b, p], 1), np.stack([b, a, d], 1)], 1), np.stack([np.stack([a, d, p], 1), np.stack([d, b, p], 1)], 1)
	out = np.zeros(len(a))
	for share in np.arange(1, ALONG) / ALONG:
		out = np.maximum(out, np.maximum(off_faces(a + share * (b - a), now), off_faces(d + share * (p - d), was)))
	return out


def fair(places, normals, kind, rounds=12, step=STEP):
	"""The simplifier leaves slivers standing out of the surface, up to edge on, which shade as scratches. Each such one's edge with a
	neighbour is swapped for the other diagonal of the two, as long as both then lie better and the surface moves less than `step`;
	no corner moves. A smaller `step` holds the surface closer and leaves more slivers: on the J-15T's cockpit, 0.1 mm for 2 mm took
	the most moved from 1.9 to 0.64 mm and the faces over 20 degrees out of their shading from 552 to 707."""
	corner = np.concatenate([places.reshape(-1, 3), np.round(normals.reshape(-1, 3), 3), np.repeat(kind, 3)[:, None]], 1)
	points, face = np.unique(corner, axis=0, return_inverse=True)
	face, count = face.reshape(-1, 3), len(points)
	at, way = points[:, :3], points[:, 3:6]
	for _ in range(rounds):
		off = turn(at[face], way[face])
		edge = (face * count + np.roll(face, -1, 1)).ravel()   # each face's edges the way it winds
		order = np.argsort(edge, kind="stable")
		sorted_ = edge[order]

		def many(key):
			return np.searchsorted(sorted_, key, "right") - np.searchsorted(sorted_, key)
		# each edge of each such face that has one face on its other side, and no edge along the other diagonal
		f, k = (v.ravel() for v in np.meshgrid(np.flatnonzero(off > FOLD), np.arange(3), indexing="ij"))
		a, b, p = face[f, k], face[f, (k + 1) % 3], face[f, (k + 2) % 3]
		one = (many(a * count + b) == 1) & (many(b * count + a) == 1)
		f, a, b, p = f[one], a[one], b[one], p[one]
		other = order[np.searchsorted(sorted_, b * count + a)]
		g, d = other // 3, face[other // 3, (other % 3 + 2) % 3]
		one = (d != p) & (many(d * count + p) == 0) & (many(p * count + d) == 0)
		f, g, a, b, p, d = f[one], g[one], a[one], b[one], p[one], d[one]
		two = np.stack([np.stack([a, d, p], 1), np.stack([d, b, p], 1)], 1)
		size = np.linalg.norm(np.cross(at[two[:, :, 1]] - at[two[:, :, 0]], at[two[:, :, 2]] - at[two[:, :, 0]]), axis=2).min(1)
		gain = np.maximum(off[f], off[g]) - turn(at[two], way[two]).max(1)
		good = np.flatnonzero((size > LEAST) & (gain > 0.5))
		good = good[swapped(at[a[good]], at[b[good]], at[p[good]], at[d[good]]) < step]
		used, new, done = set(), set(), 0
		for i in good[np.argsort(-gain[good], kind="stable")].tolist():
			pair, line = {int(f[i]), int(g[i])}, (int(min(p[i], d[i])), int(max(p[i], d[i])))
			if pair & used or line in new:
				continue
			face[f[i]], face[g[i]] = two[i]
			used |= pair
			new.add(line)
			done += 1
		if not done:
			break
	return at[face], way[face], points[face[:, 0], 6].astype(int)


def run(tool, name, places, normals, kind, by):
	middle = (places.reshape(-1, 3).min(0) + places.reshape(-1, 3).max(0)) / 2
	near = (places - middle).reshape(-1, 3)
	corner = np.concatenate([near, normals.reshape(-1, 3), np.repeat(kind, 3)[:, None], np.zeros((len(near), 1))], 1).astype(np.float32)
	corner[:, 3:6] = np.round(corner[:, 3:6], 3)
	points, index = np.unique(corner + 0.0, axis=0, return_inverse=True)
	index = index.reshape(-1).astype(np.uint32)
	data, views, parts = b"", [], []
	for block, target in ((points[:, :3], 34962), (points[:, 3:6], 34962), (points[:, 6:], 34962), (index, 34963)):
		raw = block.tobytes()
		views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": target})
		data += raw
	for i, kind_ in enumerate(("VEC3", "VEC3", "VEC2")):
		parts.append({"bufferView": i, "componentType": 5126, "count": len(points), "type": kind_, **({"min": points[:, :3].min(0).tolist(), "max": points[:, :3].max(0).tolist()} if not i else {})})
	parts.append({"bufferView": 3, "componentType": 5125, "count": len(index), "type": "SCALAR"})
	head = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": "one", "mesh": 0}], "materials": [{"name": "one"}],
		"meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3, "material": 0}]}], "accessors": parts, "bufferViews": views, "buffers": [{"byteLength": len(data)}]}).encode()
	head += b" " * (-len(head) % 4)
	source, target = f"{name}.glb", f"{name}-out.glb"
	Path(source).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)
	far = float(np.ptp(points[:, :3], axis=0).max())
	command = [str(tool), "-i", source, "-o", target, "-noq", "-kv", "-kn", "-km", "-slb", "-si", "0.02", "-se", f"{by / far:.7f}"]
	where = {**os.environ, "BWRAP_PROJECT": str(tool.parent)}
	subprocess.run(([str(SANDBOX)] if SANDBOX.exists() else []) + command, check=True, stdout=subprocess.DEVNULL, env=where, cwd=tool.parent)
	return read(Path(target).read_bytes(), middle)


def read(raw, middle):
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20:20 + size]), raw[28 + size:]
	got = [[], [], []]
	for mesh in document["meshes"]:
		for p in mesh["primitives"]:
			def values(i, wide):
				a = document["accessors"][i]
				v = document["bufferViews"][a["bufferView"]]
				one = np.dtype({5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]])
				start, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", one.itemsize * wide)
				rows = np.frombuffer(data, np.uint8, step * (a["count"] - 1) + one.itemsize * wide, start)
				rows = np.lib.stride_tricks.as_strided(rows, (a["count"], one.itemsize * wide), (step, 1))
				return np.ascontiguousarray(rows).view(one).reshape(-1, wide)
			index = values(p["indices"], 1).ravel()
			at, way, which = (values(p["attributes"][n], w)[index] for n, w in (("POSITION", 3), ("NORMAL", 3), ("TEXCOORD_0", 2)))
			got[0].append(at.reshape(-1, 3, 3).astype(float) + middle)
			got[1].append(way.reshape(-1, 3, 3).astype(float))
			got[2].append(np.round(which[::3, 0]).astype(int))
			if not (which.reshape(-1, 3, 2)[:, :, 0] == which[::3, :1]).all():
				raise ValueError("a face of two patches")
	return tuple(np.concatenate(v) for v in got)


if __name__ == "__main__":
	measure()
