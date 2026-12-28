# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Aster 30's and Sea Ceptor's distant stages: every missile's own (../../j15t/missiles/far.py), and then the thinned body cut round
# at the edges of its paint. Theirs reads the paint at the missile's own corners, which lie on those edges, and the thinning leaves
# corners at the body's ends alone, whose colours run on to each other: a black booster came out grey, and a dark band between two
# white ones was not there at all. The cuts lie in the faces they part, so the shape stays the thinned one's.
#
# usage: python3 -P far.py FOLDER NAME=MODEL.glb [...]     (writes FOLDER/NAME-far.glb)
import importlib.util, json, struct, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]
OUT = 1.3        # of the body's radius: what reaches past it is a fin
SLICE = 0.05     # metres of the body its colour is compared over
FINE = 0.03      # metres between the places its paint is read at,
ALONG = 4        # and that much closer along it, where a band may be 26 mm wide
STEP = 0.08      # how far the mean linear colours either side of an edge differ where the body is cut there
COLOUR = 0.12    # how far a slice's mean linear colour may stray from the missile's: cut, the worst is 0.09; uncut, over 20 slices of either are past 0.15
MOST = 1500      # triangles in a stage once cut, which the thinning's own budget does not count


def module(path):
	spec = importlib.util.spec_from_file_location(f"stage_{path.stem}", path)
	made = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(made)
	return made


shared = module(HERE.parents[1] / "j15t" / "missiles" / "far.py")
stages, farcheck = shared.tool("stages"), shared.tool("farcheck")


def rounds(name, points):
	# The missile's parts end to end: each one's place of its nose along the model, its radius by station and the edges of its paint
	out = []
	for part, nose in ((name, points["frame"]["origin"]["station"] * 0.0254), *([("booster", points["booster"]["nose"][0])] if "booster" in points else [])):
		q = LAYOUT[part]
		profile = np.array(q["profile"]["value"], float) / 1000
		labels = [m["station"] for m in q["markings"]["value"].get("stencils", []) if m.get("kind") == "label" and np.ptp(m["arc"]) > 180]
		edges = {0.0, profile[-1, 0] * 1000, *(x for b in q["bands"]["value"] for x in b[:2]), *(x for one in labels for x in one), *([q["radome"]["value"]["end"]] if "radome" in q else [])}
		out.append((nose, profile, [x / 1000 for x in sorted(edges)]))
	return out


def radius(parts, x):
	# The body's own radius at places along the model
	far = np.zeros(len(x))
	for nose, profile, _ in parts:
		s = nose - x
		within = (s >= -1e-4) & (s <= profile[-1, 0] + 1e-4)
		far = np.where(within, np.maximum(far, np.interp(s, profile[:, 0], profile[:, 1])), far)
	return np.where(far > 0, far, parts[-1][1][-1, 1])   # past the tail, the nozzles


def finned(parts, tris):
	# Which faces are a fin's: those with a corner well clear of the body
	points = tris.reshape(-1, 3)
	return (np.hypot(points[:, 1], points[:, 2]) > np.maximum(radius(parts, points[:, 0]) * OUT, 0.03)).reshape(-1, 3).any(1)


def facing(tris):
	ways = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	return ways / np.maximum(np.linalg.norm(ways, axis=1), 1e-15)[:, None]


def skinned(parts, tris):
	# Which small faces are the body's own: near its radius and looking away from its axis, which a fin's root does not
	middle = tris.mean(1) * (0, 1, 1)
	return ~finned(parts, tris) & ((facing(tris) * middle).sum(1) > 0.7 * np.linalg.norm(middle, axis=1))


def cut(corners, x):
	# Triangles (n, 3, anything, x first) cut by the plane at x
	sides = corners[..., 0] - x
	whole = (sides > -1e-6).all(1) | (sides < 1e-6).all(1)
	out = []
	for c, side in zip(corners[~whole], sides[~whole]):
		for way in (1, -1):
			ring = []
			for a, b, p, q in zip(c, np.roll(c, -1, 0), side * way, np.roll(side, -1) * way):
				if p >= 0:
					ring.append(a)
				if p * q < 0:
					ring.append(a + (b - a) * p / (p - q))
			out += [np.array([ring[0], ring[k], ring[k + 1]]) for k in range(1, len(ring) - 1)]
	return np.concatenate([corners[whole], np.array(out).reshape(-1, *corners.shape[1:])])


def mean(tris, colours):
	size = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
	return (colours.mean(1) * size[:, None]).sum(0) / size.sum() if size.sum() > 0 else None


def fine(tris, uvs):
	# Triangles and their UVs halved across their longest sides until none is over FINE, its length along the missile counted ALONG times
	done, rows = [], np.concatenate([tris, uvs], axis=2)
	while len(rows):
		long = np.linalg.norm((rows[:, :, :3] - np.roll(rows, -1, 1)[:, :, :3]) * (ALONG, 1, 1), axis=2)
		small = long.max(1) <= FINE
		done.append(rows[small])
		rows, first = rows[~small], long[~small].argmax(1)
		a, b, c = (rows[np.arange(len(rows)), (first + k) % 3] for k in range(3))
		middle = (a + b) / 2
		rows = np.concatenate([np.stack([a, middle, c], 1), np.stack([middle, b, c], 1)])
	rows = np.concatenate(done)
	return rows[..., :3], rows[..., 3:]


def near(model, parts):
	# The missile's own outer faces, cut small, of its body and (True) of its fins: how far along it each lies, in that order,
	# its area, its paint's colour and the way it faces
	missile, images = stages.mod.Model(model), stages.atlases(model)
	pieces = stages.posed(missile, {}, {}, images)
	uvs = [uv for n in missile.nodes if n["mesh"] is not None for uv in missile.uvs[n["mesh"]]]
	assert [len(p[1]) for p in pieces] == [len(m[0]) for n in missile.nodes if n["mesh"] is not None for m in missile.meshes[n["mesh"]]], "a part is hidden at rest"
	outer = np.split(stages.exterior(np.concatenate([p[1] for p in pieces]), stages.ROUND), np.cumsum([len(p[1]) for p in pieces])[:-1])
	tris, colours = [], []   # a colour a face
	for (_, own, flat, material, _), uv, kept in zip(pieces, uvs, outer):
		if not kept.any():
			continue
		image, factor = images.get(material, (None, None))
		small, places = fine(own[kept], uv[kept] if uv is not None else np.zeros((kept.sum(), 3, 2)))
		tris.append(small)
		if image is None or uv is None or material in stages.FLAT:
			colours.append(np.broadcast_to(flat[0, 0], (len(small), 3)))
		else:
			colours.append(stages.sample(image, places.reshape(-1, 2)).reshape(small.shape).mean(1) * factor)
	tris, colours = np.concatenate(tris), np.concatenate(colours)
	order = np.argsort(tris[..., 0].mean(1))
	tris, colours = tris[order], colours[order]
	size = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
	return {fin: (tris[k][..., 0].mean(1), size[k], colours[k], facing(tris[k])) for fin, k in ((False, skinned(parts, tris)), (True, finned(parts, tris)))}


def tone(skin, a, b, fin=False, way=None):
	# The missile's mean colour from one place along it to another: of its body or its fins, facing one way or any
	middle, size, colours, ways = skin[fin]
	here = slice(*np.searchsorted(middle, (a, b)))
	size, colours = size[here], colours[here]
	if way is not None:
		size = size * (ways[here] @ way > 0.7)
	return size @ colours / size.sum() if size.sum() > 0 else None


def slices(parts, tris, colours):
	# The body's mean colour over each stretch of it, by the stretch
	body = ~finned(parts, tris)
	out, tris, colours = {}, tris[body], colours[body]
	low, high = tris[..., 0].min(1), tris[..., 0].max(1)
	for k in range(int(np.floor(low.min() / SLICE)), int(np.ceil(high.max() / SLICE))):
		here = (low < (k + 1) * SLICE) & (high > k * SLICE)
		joined = np.concatenate([tris[here], colours[here]], axis=2)
		for x in (k * SLICE, (k + 1) * SLICE):
			joined = cut(joined, x) if len(joined) else joined
		middle = joined[..., 0].mean(1)
		inside = joined[(middle > k * SLICE) & (middle < (k + 1) * SLICE)]
		if len(inside):
			out[k] = mean(inside[..., :3], inside[..., 3:])
	return out


def strays(name, points, far, skin):
	# The stretches of the body whose colour is not the missile's
	parts = rounds(name, points)
	tris, colours = next(iter(farcheck.load(far).values()))
	ours = slices(parts, tris.astype(float), colours.astype(float))
	theirs = {k: tone(skin, k * SLICE, (k + 1) * SLICE) for k in ours}
	off = {k: float(np.abs(ours[k] - theirs[k]).max()) for k in ours if ours[k] is not None and theirs[k] is not None}
	return [f"{name}: its body's colour is {d:.2f} off the missile's from x {k * SLICE:.2f} to {(k + 1) * SLICE:.2f}" for k, d in off.items() if d > COLOUR] if off else [f"{name}: no body to compare"]


def banded(name, points, far, skin):
	# The thinned missile cut at its paint's edges, each band and each set of fins in the mean colour of the missile's own there
	parts = rounds(name, points)
	data = far.read_bytes()
	size = struct.unpack("<I", data[12:16])[0]
	gltf, blob = json.loads(data[20:20 + size]), data[28 + size:]
	[primitive] = gltf["meshes"][0]["primitives"]

	def read(k):
		a = gltf["accessors"][k]
		kind, wide = {5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]], {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
		return np.frombuffer(blob, kind, a["count"] * wide, gltf["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)
	order = read(primitive["indices"]).ravel().astype(int)
	corners = np.concatenate([read(primitive["attributes"][n]) for n in ("POSITION", "NORMAL")], axis=1).astype(float)[order].reshape(-1, 3, 6)
	fins = finned(parts, corners[..., :3])
	places, edges = [-np.inf, *sorted({nose - s for nose, _, own in parts for s in own}), np.inf], []
	for k, x in enumerate(places[1:-1], 1):
		before, after = tone(skin, (edges or [-np.inf])[-1], x), tone(skin, x, places[k + 1])
		if before is not None and after is not None and np.abs(before - after).max() > STEP:
			edges.append(x)
	body = corners[~fins]
	for x in edges:
		body = cut(body, x)

	def painted(faces, fin):
		# by the stretch between two edges (a body's band) or the run of faces that overlap along the missile (a set of fins), each
		# face as the missile's own that look the same way
		out, runs = np.zeros((len(faces), 3)), list(zip([-np.inf, *edges], [*edges, np.inf]))
		if fin:
			runs = []
			for a, b in sorted((f[:, 0].min(), f[:, 0].max()) for f in faces):
				if runs and a <= runs[-1][1]:
					runs[-1][1] = max(b, runs[-1][1])
				else:
					runs.append([a, b])
		ways, middle = facing(faces[..., :3]), faces[..., 0].mean(1)
		for a, b in runs:
			for k in np.flatnonzero((middle >= a) & (middle <= b)):
				tried = (tone(skin, *place, fin, way) for place, way in (((a, b), ways[k]), ((a, b), None), ((-np.inf, np.inf), None)))
				out[k] = next(q for q in tried if q is not None)
		return out
	faces = np.concatenate([body, corners[fins]])
	tones = np.concatenate([painted(body, False), painted(corners[fins], True)])
	rows = np.concatenate([faces, np.repeat(tones[:, None], 3, 1)], axis=2).reshape(-1, 9)
	rows[:, 3:6] /= np.linalg.norm(rows[:, 3:6], axis=1)[:, None]
	kept, order = np.unique(rows.round(6), axis=0, return_inverse=True)
	alpha = np.ones((len(kept), 1))
	pieces = [kept[:, :3].astype("<f4"), kept[:, 3:6].astype("<f4"), (np.concatenate([kept[:, 6:].clip(0, 1), alpha], 1) * 65535).round().astype("<u2"), order.ravel().astype("<u2").reshape(-1, 1)]
	views, accessors, body = [], [], b""
	for piece, kind, component in zip(pieces, ("VEC3", "VEC3", "VEC4", "SCALAR"), (5126, 5126, 5123, 5123)):
		views.append({"buffer": 0, "byteOffset": len(body), "byteLength": piece.nbytes, "target": 34963 if kind == "SCALAR" else 34962})
		accessors.append({"bufferView": len(views) - 1, "componentType": component, "count": len(piece), "type": kind, **({"normalized": True} if kind == "VEC4" else {})})
		body += piece.tobytes() + bytes(-piece.nbytes % 4)
	accessors[0].update(min=pieces[0].min(0).tolist(), max=pieces[0].max(0).tolist())
	primitive.update(attributes={"POSITION": 0, "NORMAL": 1, "COLOR_0": 2}, indices=3)
	gltf.update(bufferViews=views, accessors=accessors, buffers=[{"byteLength": len(body)}])
	text = json.dumps(gltf, separators=(",", ":")).encode()
	text += b" " * (-len(text) % 4)
	far.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(body), b"BIN\0") + body)
	return len(faces)


def made(folder, name, model):
	wrong = shared.made(folder, name, model)
	if wrong:
		return wrong
	far, points = folder / f"{name}-far.glb", json.loads(Path(model).with_suffix(".json").read_text())
	skin = near(model, rounds(name, points))
	if not strays(name, points, far, skin):
		print(f"{name}: its colours held without a cut")
		return []
	print(f"{name}: {banded(name, points, far, skin)} triangles once cut at its paint's edges")
	farcheck.BUDGET[name] = MOST
	return strays(name, points, far, skin) + farcheck.rounds(far, [Path(model)])


if __name__ == "__main__":
	wrong = [f for one in sys.argv[2:] for f in made(Path(sys.argv[1]), *one.split("="))]
	print(*wrong or ["every step passed"], sep="\n")
	sys.exit(bool(wrong))
