# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The parachute's own checks, on what parachute.py writes: cloth and lines keep their lengths through every shape and between them, the
# canopy's faces look out, its colours stand where the facts put them, each finish wears its own shine and shading where they belong,
# and two builds are the same file.
#
# usage: python3 -I test_parachute.py
import io, json, struct, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parent)]
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import parachute as P  # noqa: E402

failed = []


def check(name, good, told=""):
	print("ok  " if good else "FAIL", name, told)
	if not good:
		failed.append(name)


def read(path):
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20:20 + size]), raw[28 + size:]

	def array(i):
		a = document["accessors"][i]
		kind = {5126: np.float32, 5125: np.uint32}[a["componentType"]]
		width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
		return np.frombuffer(data, kind, a["count"] * width, document["bufferViews"][a["bufferView"]]["byteOffset"]).reshape(-1, width).astype(float)
	def image(i):
		v = document["bufferViews"][document["images"][document["textures"][i]["source"]]["bufferView"]]
		return np.asarray(Image.open(io.BytesIO(data[v["byteOffset"]:v["byteOffset"] + v["byteLength"]])).convert("RGB"), float)
	return document, array, image


with tempfile.TemporaryDirectory() as folder:
	one, two = Path(folder, "one.glb"), Path(folder, "two.glb")
	P.write(P.pieces(), one)
	P.write(P.pieces(), two)
	check("two builds are one file", one.read_bytes() == two.read_bytes())
	document, array, image = read(one)
mesh = next(m for m in document["meshes"] if m["name"] == "parachute_canopy")
names = mesh["extras"]["targetNames"]
check("every shape is written", names == list(P.SHAPES[1:]), str(names))
cloth, lines = mesh["primitives"]
at = {"full": array(cloth["attributes"]["POSITION"])}
cord = {"full": array(lines["attributes"]["POSITION"])}
for i, n in enumerate(names):
	at[n] = at["full"] + array(cloth["targets"][i]["POSITION"])
	cord[n] = cord["full"] + array(lines["targets"][i]["POSITION"])
rows, columns, gores = len(P.ROWS), P.COLUMNS, P.GORES
seam = lambda p: p[:gores * rows * columns].reshape(gores, rows, columns, 3)[:, :, 0]
length = lambda p: np.linalg.norm(np.diff(seam(p), axis=1), axis=2).sum(1)
rope = lambda p: sum(np.linalg.norm(p[:gores * 12].reshape(gores, 2, 2, 3, 3).mean(3)[:, k, 1] - p[:gores * 12].reshape(gores, 2, 2, 3, 3).mean(3)[:, k, 0], axis=1) for k in (0, 1))
want, line = P.CLOTH * P.INCH, P.LINE * P.INCH
flying = [n for n in P.SHAPES if n != "ground"]
for n in flying:
	c, r = length(at[n]), rope(cord[n])
	check(f"{n}: a seam's length", abs(c / want - 1).max() < 0.015, "%.3f of %.3f m" % (c.mean(), want))
	check(f"{n}: a line's length", abs(r / line - 1).max() < 0.01, "%.3f of %.3f m" % (r.mean(), line))
order = [*P.STAGES, "full"]
for a, b in zip(order[:-1], order[1:]):
	c, r = length((at[a] + at[b]) / 2), rope((cord[a] + cord[b]) / 2)
	check(f"half way from {a} to {b}", c.min() > 0.93 * want and r.min() > 0.97 * line, "seam %.3f, line %.3f of their lengths" % (c.min() / want, r.min() / line))
wide = [np.hypot(seam(at[n])[..., 0], seam(at[n])[..., 2]).max() for n in order]
seconds = [s for s, _ in P.points()["stages"]]
share = [((s - 2) / 6) for s in seconds]                         # the flight core's: its area grows with the square of the time
check("it widens as the flight core fills it", wide[0] < 0.16 * wide[-1] and all(abs(w / wide[-1] - q) < 0.04 for w, q in zip(wide[1:], share[1:])), " ".join("%.2f/%.2f" % (w / wide[-1], q) for w, q in zip(wide, share)))
p, f = at["full"], array(cloth["indices"]).astype(int).reshape(-1, 3)
mine = f[(f < gores * rows * columns).all(1)]
middle, way = p[mine].mean(1), np.cross(p[mine[:, 1]] - p[mine[:, 0]], p[mine[:, 2]] - p[mine[:, 0]])
inside = np.array([0, P.RINGS[-1][1] * P.INCH, 0])
check("the cloth faces out", ((way * (middle - inside)).sum(1) > 0).mean() > 0.99)
sheet = np.asarray(P.painted()[0], int)
row = lambda v: sheet[min(int(v / P.CLOTH * len(sheet)), len(sheet) - 1), sheet.shape[1] // 3]
for k, name in enumerate(P.C["bands"]):
	c = row(P.ALONG[k] + (P.ALONG[k + 1] - P.ALONG[k]) * 0.3)
	check(f"band {k} is {name}", (c[0] > 2.5 * c[1]) == (name == "red"), str(c))
for n in document["nodes"]:
	if n["name"].startswith("parachute_strap_"):
		x, y, z, w = n["rotation"]
		tip = np.array([2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)]) * n["scale"][1]
		way = P.STRAPS[n["name"].removeprefix("parachute_strap_")] * P.INCH
		check(f"{n['name']} reaches its fixing", np.linalg.norm(tip - way) < 1e-4 and way[1] < 0, str(np.round(way, 2)))


def worn(name, material):
	"""A node's faces of one material: their middles, their normals, their areas on the piece and on the sheet, and its colour and surface at each."""
	part = next(q for q in next(m for m in document["meshes"] if m["name"] == name)["primitives"] if document["materials"][q["material"]]["name"] == material)
	look = document["materials"][material_ := part["material"]]["pbrMetallicRoughness"]
	p, f, spot = array(part["attributes"]["POSITION"]) / P.INCH, array(part["indices"]).astype(int).reshape(-1, 3), array(part["attributes"]["TEXCOORD_0"])
	a, b, c = (p[f[:, k]] for k in range(3))
	n, q = np.cross(b - a, c - a), spot[f]
	one, two = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
	flat = np.abs(one[:, 0] * two[:, 1] - one[:, 1] * two[:, 0]) / 2
	out = [(p[f].mean(1)), n / np.linalg.norm(n, axis=1)[:, None], np.linalg.norm(n, axis=1) / 2, flat]
	for i in (look["baseColorTexture"]["index"], look["metallicRoughnessTexture"]["index"]):
		sheet, m = image(i), q.mean(1)
		out.append(sheet[(m[:, 1] * len(sheet)).astype(int), (m[:, 0] * sheet.shape[1]).astype(int)])
	check(f"{name}: every face has its place on the sheet", spot.min() >= 0 and spot.max() <= 1 and flat.min() > 0, "%.2e" % flat.min())
	check(f"{name}: its shading is read from the map its shine is", ("occlusionTexture" in document["materials"][material_]) == (material in ("strap", "rocket")) and document["materials"][material_].get("occlusionTexture", {"index": -1})["index"] in (-1, look["metallicRoughnessTexture"]["index"]))
	return out


middle, way, _, _, _, shine = worn("parachute_canopy", "canopy")
check("the cloth is not metal, nor shaded by a fold it has in one shape alone", shine[:, 2].max() == 0 and shine[:, 0].min() == 255)
middle, way, _, _, colour, shine = worn("parachute_riser", "strap")
facing = way[:, 2] * middle[:, 2] < -0.5 * np.abs(middle[:, 2])                                  # a half's broad face turned to the other's
half = np.abs(middle[:, 1] / P.C["riser"]["long"] - 0.5) < 0.2
check("the riser's halves shade each other, most where they meet", 0.6 < shine[facing & half, 0].mean() / 255 < 0.75 and shine[facing & (middle[:, 1] < 10), 0].mean() / 255 < 0.45, "%.2f, %.2f" % (shine[facing & half, 0].mean() / 255, shine[facing & (middle[:, 1] < 10), 0].mean() / 255))
check("and nothing else on them is shaded", shine[~facing, 0].min() == 255)
middle, way, area, flat, _, shine = worn("parachute_bag", "bag")
broad = np.abs(way[:, 2]) > 0.9
check("the bag's cloth lies evenly on its sheet", (flat[broad] / area[broad]).std() < 0.35 * (flat[broad] / area[broad]).mean())
middle, way, _, _, colour, shine = worn("parachute_rocket", "rocket")
case, throat = (middle[:, 1] > 3) & (middle[:, 1] < 18), (way[:, 1] < -0.1) & (np.hypot(middle[:, 0], middle[:, 2]) < P.C["rocket"]["radius"] * 0.5)
check("the rocket's case is bare metal in the open", shine[case, 2].min() > 120 and shine[case, 0].min() > 250 and colour[case].mean() > 150)
wrap = [np.abs(s[:, 0] - s[:, -1]).mean() / np.abs(np.diff(s, axis=1))[:, 1::2].mean() for s in (np.asarray(q, float) for q in P.fired())]   # the streaks are drawn at half the sheet's columns
check("and its streaks meet where the sheet comes round to itself", max(wrap) < 1.7, "%.2f and %.2f of the step between neighbours" % tuple(wrap))
part = next(m for m in document["meshes"] if m["name"] == "parachute_rocket")["primitives"][0]["attributes"]
spot, smooth = array(part["TEXCOORD_0"]).reshape(-1, P.TURN + 1, 2), array(part["NORMAL"]).reshape(-1, P.TURN + 1, 3)
round_, apart = np.ptp(spot[:, :, 1], axis=1).max() == 0, np.linalg.norm(smooth[1:-1, 0] - smooth[1:-1, -1], axis=1).max()   # the first and last rings are points
check("and its sides shade smoothly across that join", round_ and np.allclose(spot[:, 0, 0], 0) and np.allclose(spot[:, -1, 0], 1) and apart < 1e-5 and np.linalg.norm(smooth[1:-1, 0], axis=1).min() > 0.99, "%.4f apart" % apart)
check("and its nozzle's inside sooted, dull and shaded", shine[throat, 2].max() < 30 and shine[throat, 1].min() > 200 and shine[throat, 0].max() < 215 and colour[throat].max() < 60, str((throat.sum(), shine[throat].mean(0).round(), colour[throat].mean(0).round())))
low = at["ground"][:, 2].min(), at["ground"][:, 2].max()
check("on the ground it lies on it", low[0] >= -0.01 and low[1] < 0.5, "%.2f to %.2f m" % low)
sys.exit(bool(failed) and f"{len(failed)} failed: " + ", ".join(failed))
