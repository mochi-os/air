#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lone dark pixels on a built ship, and what stands there: specks.py MODEL.glb. From 72 places round her, a pixel a milliradian across, faces turned away left
# out as the game leaves them: a pixel on the hull, decks or houses whose shade is under SHADE where those round it are over LIT, and few beside it as dark.
# "through": what it meets lies well behind its neighbours, so a gap; "sliver": it lies with them, so a face that is black there though it can be seen.
import collections, io, json, math, os, struct, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
SHADE, LIT, ACROSS, PIXEL, DEEP = 45, 100, 900, 1e-3, 0.3
MOST = 4000   # "sliver" pixels on the plating: 2,706 once the shut-in texels were lit (2026-12-27), the forty worst places looked at and all meant to be dark; 12,597 before
if "--" in sys.argv:   # inside Blender: the sight lines of some of the places
	from mathutils import Vector
	from mathutils.bvhtree import BVHTree
	source, target, part, parts = sys.argv[sys.argv.index("--") + 1:]; z = np.load(source); T, normal, eyes, aims = z["T"], z["normal"], z["eyes"], z["aims"]
	tree = BVHTree.FromPolygons([tuple(p) for p in T.reshape(-1, 3).tolist()], np.arange(len(T) * 3).reshape(-1, 3).tolist(), all_triangles=True, epsilon=0.0)
	N, found = normal.tolist(), {}
	for e in range(int(part), len(eyes), int(parts)):
		ahead = aims[e] - eyes[e]; ahead /= np.linalg.norm(ahead); right = np.cross(ahead, (0, 1, 0)); right /= np.linalg.norm(right); up = np.cross(right, ahead)
		g = (np.arange(ACROSS) - ACROSS / 2 + 0.5) * PIXEL; ways = ahead + g[None, :, None] * right - g[:, None, None] * up; ways /= np.linalg.norm(ways, axis=2)[..., None]
		face, depth = np.full((ACROSS, ACROSS), -1, np.int32), np.full((ACROSS, ACROSS), 1e6, np.float32); eye = Vector(eyes[e])
		for j, row in enumerate(ways.tolist()):
			for i, w in enumerate(row):
				way, gone, start = Vector(w), 0.0, eye
				for _ in range(40):
					hit, _, f, far = tree.ray_cast(start, way)
					if f is None: break
					gone += far; n = N[f]
					if n[0] * w[0] + n[1] * w[1] + n[2] * w[2] < 0: face[j, i], depth[j, i] = f, gone; break
					gone += 1e-5; start = eye + way * gone
		found[f"face{e}"], found[f"depth{e}"], found[f"ways{e}"] = face, depth, ways.astype(np.float32)
	np.savez(target, **found); sys.exit()
from PIL import Image
MODEL, HERE = Path(sys.argv[1]), Path(__file__).resolve().parent; sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "verify")]
import model as verify
Image.MAX_IMAGE_PIXELS = None
data = MODEL.read_bytes(); length = struct.unpack_from("<I", data, 12)[0]; doc = json.loads(data[20:20 + length]); m = verify.Model(str(MODEL))
names = {n["mesh"]: n["name"] for n in m.nodes if n.get("mesh") is not None}; rest = {n["mesh"]: m.rest[i][:3, 3] for i, n in enumerate(m.nodes) if n.get("mesh") is not None}
T, U, N, W = [], [], [], []
for i, (mesh, uvs) in enumerate(zip(m.meshes, m.uvs)):
	if names.get(i, "").startswith("cell_lid"): continue   # the pattern the engine copies, not a part of the ship
	for (t, w), uv in zip(mesh, uvs): T.append(t + rest.get(i, 0)); U.append(uv if uv is not None else np.zeros((len(t), 3, 2))); N += [names.get(i)] * len(t); W += [w] * len(t)
T, U, N, W = np.concatenate(T).astype(float), np.concatenate(U).astype(float), np.array(N), np.array(W)
normal = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-15)[:, None]
shade = {}
for mat in doc["materials"]:
	if o := mat.get("occlusionTexture"):
		v = doc["bufferViews"][doc["images"][doc["textures"][o["index"]]["source"]]["bufferView"]]; at = 28 + length + v.get("byteOffset", 0)
		shade[mat["name"]] = np.asarray(Image.open(io.BytesIO(data[at:at + v["byteLength"]])).convert("RGB"))[..., 0]
eyes, aims = [], []
for x in range(-80, 81, 20):
	for side in (-1, 1):
		for off, high in ((14, 9), (14, 24), (30, 14), (24, 45)): eyes.append((x + (9 if off == 14 else -13), high, side * (9 + off))); aims.append((x, 12 if off < 30 else 14, side * 6))
eyes, aims = np.array(eyes, float), np.array(aims, float); parts = min(4, os.cpu_count() or 1)
with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
	np.savez(f"{folder}/in.npz", T=T, normal=normal, eyes=eyes, aims=aims)
	jobs = [subprocess.Popen(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", __file__, "--", f"{folder}/in.npz", f"{folder}/{k}.npz", str(k), str(parts)], stdout=subprocess.DEVNULL) for k in range(parts)]
	if any(j.wait() for j in jobs): sys.exit("a sight line process failed")
	seen = {k: v for p in range(parts) for k, v in np.load(f"{folder}/{p}.npz").items()}
total, drawn, by, where = collections.Counter(), 0, collections.Counter(), {}; spots = []
for e in range(len(eyes)):
	face, depth, ways = seen[f"face{e}"], seen[f"depth{e}"], seen[f"ways{e}"]; drawn += int((face >= 0).sum()); dark = np.full(face.shape, 255, np.uint8)
	y, x = np.nonzero(face >= 0); f = face[y, x]; p = eyes[e] + ways[y, x] * depth[y, x][:, None]
	a, b, c = T[f, 1] - T[f, 0], T[f, 2] - T[f, 0], p - T[f, 0]; aa, ab, bb, ca, cb = ((q * r).sum(1) for q, r in ((a, a), (a, b), (b, b), (c, a), (c, b))); det = np.maximum(aa * bb - ab * ab, 1e-18)
	u, v = np.clip((bb * ca - ab * cb) / det, 0, 1), np.clip((aa * cb - ab * ca) / det, 0, 1); uv = U[f, 0] * (1 - u - v)[:, None] + U[f, 1] * u[:, None] + U[f, 2] * v[:, None]
	for name, sheet in shade.items():
		k = W[f] == name; h, w = sheet.shape; dark[y[k], x[k]] = sheet[np.clip((uv[k, 1] * h).astype(int), 0, h - 1), np.clip((uv[k, 0] * w).astype(int), 0, w - 1)]
	near = np.stack([np.roll(dark, (j, i), (0, 1)) for j in (-1, 0, 1) for i in (-1, 0, 1) if i or j]); deep = np.stack([np.roll(depth, (j, i), (0, 1)) for j in (-1, 0, 1) for i in (-1, 0, 1) if i or j])
	lone = (dark < SHADE) & (np.median(near, 0) > LIT) & ((near < 60).sum(0) <= 3); lone[[0, -1]] = lone[:, [0, -1]] = False
	for j, i in np.argwhere(lone):
		f = face[j, i]; kind = "through" if depth[j, i] > np.median(deep[:, j, i]) + DEEP else "sliver"; total[kind] += 1
		if N[f] in ("hull", "decks", "house"): total[kind, "plating"] += 1; key = (kind, N[f], *(np.round((eyes[e] + ways[j, i] * depth[j, i]) / 2) * 2).astype(int).tolist()); by[key] += 1; where[key] = (int(dark[j, i]), int(np.median(near[:, j, i])), int(f)); spots.append(eyes[e] + ways[j, i] * depth[j, i])
print(f"{drawn} pixels of her from {len(eyes)} places: lone dark ones {dict(total)}")
for key, n in by.most_common(40): print("  ", n, *key, "shade %d among %d, face %d" % where[key])
if len(sys.argv) > 2: np.save(sys.argv[2], np.array(spots))
if total["sliver", "plating"] > MOST: sys.exit(f"{total['sliver', 'plating']} dark slivers on the plating, more than {MOST}")
