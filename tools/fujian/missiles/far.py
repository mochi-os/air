# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The HQ-10's distant stage: closed solids drawn from facts.json, its body, rods, feet, pads, canards and tail fins, in the
# painted missile's own mean colours. Thinned from the missile instead, as the other ships' are, it tore: holes in the nose, a
# rod's tip down to one face. Held to the missile by the same checks (../../type45/missiles/far.py, ../../fa18c/farcheck.py) and to
# having no open edge.
#
# usage: python3 -P far.py FOLDER hq10=MODEL.glb     (writes FOLDER/hq10-far.glb; the points file beside the model)
#        python3 -P far.py check FAR.glb hq10=MODEL.glb
import importlib.util, json, struct, sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("banded_far", HERE.parents[1] / "type45/missiles/far.py")
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
shared.LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]
finning, slicing = shared.finned, shared.slices
LONGEST = 0.3     # metres: no fin, rod or foot runs as far along it, the rods with their caps 0.24
MOST = 1000       # triangles
ROOT = 50         # mm off the axis: where what stands on the body starts, inside it
MIRROR = 0.3      # polished metal shows its surroundings: drawn matt, this share of its colour, by eye from the model viewer
ROD = 6           # sides


def finned(parts, tris):
	# a strip from the tail to the nose stands clear of the cone there, and is the body's all the same
	return finning(parts, tris) & (np.ptp(tris[..., 0], axis=1) < LONGEST)


def slices(parts, tris, colours):
	# only the faces that look out from the axis, as the missile's own are read: not the nozzle's mouth
	out = shared.skinned(parts, tris)
	return slicing(parts, tris[out], colours[out])


shared.finned, shared.slices = finned, slices


def linear(colour):
	c = np.array(colour) / 255
	return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def solid(rings, colours, smooth=False):
	# A closed solid through rings of as many points, capped at both ends: faces, corner normals and colours, one a stretch between
	# rings (or one a side of it), then the caps' two
	count, faces, tones, turned = len(rings[0]), [], [], []
	for k, (a, b) in enumerate(zip(rings, rings[1:])):
		across = [np.cross(b[n] + b[(n + 1) % count] - a[n] - a[(n + 1) % count], a[(n + 1) % count] - a[n] + b[(n + 1) % count] - b[n]) for n in range(count)]
		across = np.array([w / max(np.linalg.norm(w), 1e-12) for w in across])
		round_ = (across + np.roll(across, 1, 0)) if smooth else None
		for n in range(count):
			m = (n + 1) % count
			for face, whose in (((a[n], b[n], b[m]), (n, n, m)), ((a[n], b[m], a[m]), (n, m, m))):
				faces.append(face)
				tones.append(np.asarray(colours[k])[n] if np.ndim(colours[k]) == 2 else colours[k])
				turned.append([round_[w] for w in whose] if smooth else [across[n]] * 3)
	for ring, colour, flip in ((rings[0], colours[-2], 1), (rings[-1], colours[-1], -1)):
		for n in range(1, count - 1):
			face = (ring[0], ring[n], ring[n + 1])[::flip]
			faces.append(face)
			tones.append(colour)
			turned.append([np.cross(np.subtract(face[1], face[0]), np.subtract(face[2], face[0]))] * 3)
	faces, tones, turned = np.array(faces), np.array(tones), np.array(turned, float)
	ways = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
	real = np.linalg.norm(ways, axis=1) > 1e-10
	faces, tones, turned, ways = faces[real], tones[real], turned[real], ways[real]
	if np.einsum("ij,ij->i", faces[:, 0], np.cross(faces[:, 1], faces[:, 2])).sum() < 0:
		faces, turned, ways = faces[:, ::-1], turned[:, ::-1], -ways
	turned = np.where((turned @ np.ones(3) == 0)[..., None] & (np.linalg.norm(turned, axis=2) < 1e-12)[..., None], ways[:, None], turned)
	turned *= np.sign((turned * ways[:, None]).sum(2))[..., None]
	return faces, turned / np.linalg.norm(turned, axis=2)[..., None], tones


def placed(station, lateral, height, roll, origin):
	# millimetres on the missile, `height` off the axis toward `roll` from the top to its right, in the model's frame
	a = np.radians(roll)
	return np.array([origin - station, height * np.cos(a) - lateral * np.sin(a), height * np.sin(a) + lateral * np.cos(a)]) / 1000


def drawn(name, points, skin):
	q, origin = shared.LAYOUT[name], points["frame"]["origin"]["station"] * 25.4
	fittings = {f["name"]: f for f in q["fittings"]["value"]}
	paint = {k: linear(v) for k, v in q["finishes"]["value"].items() if isinstance(v, list)}
	paint["chrome"] = paint["chrome"] * MIRROR
	out = []

	def plate(outline, thick, roll, colour):
		out.append(solid([np.array([placed(s, w, h, roll, origin) for s, h in outline]) for w in (-thick / 2, thick / 2)], [colour] * 3))

	def loft(sections, roll, colour):
		out.append(solid([np.array([placed(s, w, h, roll, origin) for w, h in ring]) for s, ring in sections], [colour] * (len(sections) + 1)))

	# the body: a ring at each edge of its paint and its windows and at the ends of its curves, its sides meeting at the windows' edges
	profile, panes = np.array(q["profile"]["value"], float), [fittings[n]["pane"] for n in ("window", "window_small")]
	bands = {tuple(b[:2]): b[2] for b in q["bands"]["value"]}
	stations = sorted({0.0, 7.0, 163.0, *profile[-2:, 0], *(float(x) for b in bands for x in b), *(float(x) for pane, _ in panes for x in pane)})
	half = panes[0][1]
	rolls = sorted({(r + e) % 360 for r in fittings["window"]["rolls"] for e in (-half, 0, half, 45)})
	rings = [np.array([placed(s, 0, np.interp(s, *profile.T), r, origin) for r in rolls]) for s in stations]
	black = {tuple(map(float, pane)): wide / half for pane, wide in panes}     # the share of a window's side each pane covers
	tones = []
	for a, b in zip(stations, stations[1:]):
		start, end, finish = next((c, d, p) for (c, d), p in bands.items() if c <= a < d)
		mean = shared.tone(skin, (origin - end) / 1000, (origin - start) / 1000)
		if finish == "chrome":
			mean = mean * MIRROR
		dark = mean + (paint["window"] - mean) * black.get((a, b), 0)
		tones.append([dark if any((r - w + half) % 360 < 2 * half - 1e-6 for w in fittings["window"]["rolls"]) else mean for r in rolls])
	mouth = q["nozzle"]["value"]["exit"]
	rings.append(np.array([placed(stations[-1], 0, mouth, r, origin) for r in rolls]))
	out.append(solid(rings, [*tones, paint["tail"], paint["dome"], paint["soot"]], smooth=True))

	# its rods, each one solid from tip to end: the fore cap, the rod and the aft cap
	fore, rod, aft = (fittings[n]["pipe"] for n in ("rod_cap", "rod", "rod_cap_aft"))
	knots = [(fore[0][0], 0.0, "chrome"), (fore[2][0], fore[2][3], "chrome"), (fore[4][0], fore[4][3], "chrome"), (fore[-1][0], fore[-1][3], "chrome"), (fore[-1][0], rod[0][3], "front"),
		(aft[0][0], rod[-1][3], "cap"), (aft[0][0], aft[0][3], "cap"), (aft[-1][0], aft[-1][3], "cap")]
	height, turns = rod[0][2], np.radians(np.arange(ROD) * 360 / ROD)
	for roll in fittings["rod"]["rolls"]:
		out.append(solid([np.array([placed(s, r * np.sin(t), height + r * np.cos(t), roll, origin) for t in turns]) for s, r, _ in knots], [*(paint[p] for _, _, p in knots[:-1]), paint["chrome"], paint["cap"]], smooth=True))
	foot = fittings["rod_foot"]["drawn"]
	low, top, wide = foot["foot"], max(h for _, h in foot["section"]), max(w for w, _ in foot["section"])
	ends = [(s, low + (top - low) * tall) for s, _, tall in foot["along"]]
	for roll in fittings["rod_foot"]["rolls"]:
		plate([(ends[0][0], low), *ends, (ends[-1][0], low)], wide * 1.4, roll, paint["front"])
	for roll in fittings["pad"]["rolls"]:
		loft([(s, [(-max(w for w, _ in ring), ROOT), (-max(w for w, _ in ring), max(h for _, h in ring)), (max(w for w, _ in ring), max(h for _, h in ring)), (max(w for w, _ in ring), ROOT)]) for s, ring in fittings["pad"]["loft"]], roll, paint["front"])

	# its canards and tail fins, open, the tail's on their roots
	for kind in ("canards", "fins"):
		f = q[kind]["value"]
		reach = [(origin - x) / 1000 for x in (max(s for s, _ in f["outline"]), min(s for s, _ in f["outline"]))]
		for roll in f["rolls"].values():
			plate([(s, h if h > 65 else ROOT) for s, h in f["outline"]], f["thickness"], roll, shared.tone(skin, *reach, True))
			for root in (p["loft"] for p in f["parts"] if "loft" in p):
				loft([(s, [(w, max(h, ROOT + 2)) for w, h in ring]) for s, ring in root], roll, paint["tail"])
	return [np.concatenate(p) for p in zip(*out)]


def write(path, name, faces, normals, colours):
	rows = np.concatenate([faces, normals, np.repeat(colours[:, None], 3, 1).clip(0, 1)], axis=2).reshape(-1, 9).round(6)
	kept, order = np.unique(rows, axis=0, return_inverse=True)
	pieces = [kept[:, :3].astype("<f4"), kept[:, 3:6].astype("<f4"), (np.concatenate([kept[:, 6:], np.ones((len(kept), 1))], 1) * 65535).round().astype("<u2"), order.ravel().astype("<u2").reshape(-1, 1)]
	views, accessors, body = [], [], b""
	for piece, kind, component in zip(pieces, ("VEC3", "VEC3", "VEC4", "SCALAR"), (5126, 5126, 5123, 5123)):
		views.append({"buffer": 0, "byteOffset": len(body), "byteLength": piece.nbytes, "target": 34963 if kind == "SCALAR" else 34962})
		accessors.append({"bufferView": len(views) - 1, "componentType": component, "count": len(piece), "type": kind, **({"normalized": True} if kind == "VEC4" else {})})
		body += piece.tobytes() + bytes(-piece.nbytes % 4)
	accessors[0].update(min=pieces[0].min(0).tolist(), max=pieces[0].max(0).tolist())
	document = {"asset": {"version": "2.0", "generator": "apps/air/tools/fujian/missiles/far.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}],
		"meshes": [{"name": name, "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2}, "indices": 3}]}], "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(body)}]}
	text = json.dumps(document, separators=(",", ":")).encode()
	text += b" " * (-len(text) % 4)
	path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(body), b"BIN\0") + body)


def torn(tris):
	# how many edges have no other face along them the other way: every solid is closed
	corners = [[tuple(p) for p in face] for face in tris.round(5).tolist()]
	edges = Counter((face[k], face[(k + 1) % 3]) for face in corners for k in range(3))
	return sum(max(0, n - edges[(b, a)]) for (a, b), n in edges.items())


def held(name, points, far, model, skin):
	shared.farcheck.BUDGET[name] = MOST
	open_ = torn(next(iter(shared.farcheck.load(far).values()))[0])
	return ([f"{name}: {open_} open edges"] if open_ else []) + shared.strays(name, points, far, skin) + shared.farcheck.rounds(far, [Path(model)])


if __name__ == "__main__":
	[(name, model)] = [one.split("=") for one in sys.argv[-1:]]
	points = json.loads(Path(model).with_suffix(".json").read_text())
	skin = shared.near(model, shared.rounds(name, points))
	far = Path(sys.argv[2]) if sys.argv[1] == "check" else Path(sys.argv[1]) / f"{name}-far.glb"
	if sys.argv[1] != "check":
		write(far, name, *drawn(name, points, skin))
	wrong = held(name, points, far, model, skin)
	print(*wrong or ["every step passed"], sep="\n")
	sys.exit(bool(wrong))
