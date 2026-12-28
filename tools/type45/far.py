# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Defender's distant model, drawn in place of the whole ship once she is small
# on screen, by the Ford's tool (../ford/far.py): every part at rest carried into
# one mesh, each corner coloured by the mean paint of the faces it is on, simplified
# and compressed, and its extent held to the build's within a pixel at the nearest
# it is drawn.
#
# usage: python3 -I far.py OUT.glb OUT.json FAR.glb [--ratio R] [--work DIR]
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ford"))   # its far.py's own imports
spec = importlib.util.spec_from_file_location("ford_far", HERE.parent / "ford" / "far.py")
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)
pack = ford.pack

# Left out: the lids the engine copies, which lie out of sight inside the hull, and the caps, which the game never shows (the points file's
# `hidden`). The closed lids stay: the copies drawn in their place look the same
ford.KEEP = re.compile(r"^(caps$|(cell_lid|vent_leaf)_)")
# The least share of the triangles kept, and how far a surface may move, as a share of her length. Measured in the game (stagemeasure.py,
# 2026-12-26): at 15,000 triangles she stands in unseen up to the same size as at 95,000
RATIO, STRAY = 0.02, 0.008
LENGTH = 152.4
WIDE = 0.305   # metres: half a lid's breadth and a little
UNDER = {"cells_aft": 0.2, "cells_forward": 0.5}   # metres from a lid's top down to the sheet beneath its block: within the block's plating, and under the deck
DEEP = 0.8   # metres a line from above may go down past a lid's top
# Her points file once she is released, and beside it, until then, the one named -new
SHIPPED = HERE.parent.parent / "web" / "src" / "assets" / "type45.json"


def stages():
	# The size she swaps at, as stagemeasure.py measured it in the game; None until it has
	found = next((p for p in (SHIPPED, SHIPPED.with_name(f"{SHIPPED.stem}-new.json")) if p.exists()), None)
	return json.loads(found.read_text()).get("stages") if found else None


def pixel():
	# Metres a pixel spans at the nearest the game draws the distant model; until that is measured, at the Ford's size on screen
	measured = stages()
	return LENGTH / ((measured["far"] if measured else ford.LIMIT) * ford.MARGIN)


def shut(parts, ship):
	# Without the insides of her launch cells, which stay under their lids from afar. A sheet of the lids' own colour lies beneath each
	# block of them: the simplifier takes the small lids away, and would leave a line down through the ship
	corners, keep = parts["positions"][parts["triangles"]], np.ones(len(parts["triangles"]), bool)
	blocks = {}
	for c in ship["cells"] + ship["vents"]:
		way = np.array(c.get("direction", (0, 1, 0)), float)
		way /= np.linalg.norm(way)
		side = np.cross(way, (1.0, 0, 0))
		side /= np.linalg.norm(side)
		q, long = corners - np.array(c["position"], float), 1.22 if c["pattern"] == "sylver_vent" else WIDE
		within = ((np.abs(q @ side) < WIDE) & (np.abs(q @ np.cross(side, way)) < long)).all(1)
		keep &= ~(within & (q @ way < -0.02).all(1))
		if c in ship["cells"]:
			blocks.setdefault((c["group"], c["position"][2] > 0), []).append((c["position"], within & (q @ way >= -0.02).any(1)))
	sheets = {k: [] for k in ("positions", "normals", "colours", "paints")}
	for (group, _), lids in blocks.items():
		at = np.array([p for p, _ in lids])
		(aft, _, port), (fore, _, starboard) = at.min(0) - WIDE, at.max(0) + WIDE
		height = {x: at[np.abs(at[:, 0] - x) < 2 * WIDE, 1].min() - UNDER[group] for x in (aft, fore)}
		sheets["positions"] += [(x, height[x], z) for x, z in ((aft, port), (aft, starboard), (fore, starboard), (fore, port))]
		sheets["normals"] += [(0, 1, 0)] * 4
		sheets["paints"] += [-1] * 2
		if "colours" in parts:
			sheets["colours"] += [parts["colours"][parts["triangles"][np.any([m for _, m in lids], 0)]].mean((0, 1))] * 4
	faces = np.array([(0, 1, 2), (0, 2, 3)]) + 4 * np.arange(len(blocks))[:, None, None] + len(parts["positions"])
	out = {k: np.concatenate([v[keep] if k == "paints" else v, sheets[k]]) for k, v in parts.items() if k != "triangles"}
	return {**out, "triangles": np.concatenate([parts["triangles"][keep], faces.reshape(-1, 3)])}


def faces(made):
	# Every triangle of a distant model, decoded
	gltf, binary = pack.read(made)
	_, world = pack.tree(gltf)
	out = []
	for i, n in enumerate(gltf["nodes"]):
		for p in gltf["meshes"][n["mesh"]]["primitives"] if "mesh" in n else ():
			raw, index = pack.accessor(gltf, binary, p["attributes"]["POSITION"]), pack.accessor(gltf, binary, p["indices"]).astype(np.int64).reshape(-1, 3)
			at = raw / np.iinfo(raw.dtype).max if gltf["accessors"][p["attributes"]["POSITION"]].get("normalized") else raw.astype(float)
			out.append((at @ world[i][:3, :3].T + world[i][:3, 3])[index])
	return np.concatenate(out)


def fallen(places, ship):
	# Her launch cells a line from straight above falls into, past a lid's top by more than DEEP: only a face turned up stops it
	a, b, c = places[:, 0], places[:, 1], places[:, 2]
	area = (b[:, 2] - a[:, 2]) * (c[:, 0] - a[:, 0]) - (b[:, 0] - a[:, 0]) * (c[:, 2] - a[:, 2])   # over none for one turned up
	up = area > 1e-9
	a, b, c, area = a[up], b[up], c[up], area[up]
	out = []
	for cell in ship["cells"] + ship["vents"]:
		x, y, z = cell["position"]
		for i, j in ((0, 0), (0.2, 0), (-0.2, 0), (0, 0.05), (0, -0.05)):
			one = ((b[:, 2] - z - j) * (c[:, 0] - x - i) - (b[:, 0] - x - i) * (c[:, 2] - z - j)) / area
			two = ((c[:, 2] - z - j) * (a[:, 0] - x - i) - (c[:, 0] - x - i) * (a[:, 2] - z - j)) / area
			hit = (one >= -1e-6) & (two >= -1e-6) & (one + two <= 1 + 1e-6)
			height = one * a[:, 1] + two * b[:, 1] + (1 - one - two) * c[:, 1]
			if height[hit].max(initial=-np.inf) < y - DEEP:
				out.append(f"{cell['group']} {cell['pattern']} {cell['number']}")
				break
	return out


def main():
	args = sys.argv[1:]
	ratio = float(args[args.index("--ratio") + 1]) if "--ratio" in args else RATIO
	work = Path(args[args.index("--work") + 1] if "--work" in args else pack.WORK / "type45").resolve()
	source, ship, out = [Path(a).resolve() for a in args[:3]]
	work.mkdir(parents=True, exist_ok=True)
	parts = shut(ford.gather(source, json.loads(ship.read_text()), whole=True), json.loads(ship.read_text()))
	(work / "far-raw.glb").write_bytes(ford.model(parts))
	pack.sandboxed([str(pack.GLTFPACK), "-i", str(work / "far-raw.glb"), "-o", str(work / "far.glb"), "-cc", "-si", str(ratio), "-se", str(STRAY)])
	made = pack.plain(work / "far.glb")
	problems = ford.check(parts, made, pixel())
	holes = fallen(faces(made), json.loads(ship.read_text()))
	if holes:
		problems.append(f"{len(holes)} of her launch cells are open to the ship's bottom: {holes[:6]}")
	for p in problems:
		print("FAIL", p)
	gltf, _ = pack.read(made)
	triangles = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
	print(f"far: {len(parts['triangles'])} triangles -> {triangles}, {(work / 'far.glb').stat().st_size / 1e6:.2f} MB, a pixel {pixel():.1f} m, {len(problems)} findings")
	if problems:
		return 1
	out.write_bytes((work / "far.glb").read_bytes())
	return 0


if __name__ == "__main__":
	sys.exit(main())
