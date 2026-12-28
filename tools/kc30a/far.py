# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The tanker, its boom and its drogue as they are drawn from afar: the painted builds with whatever no line of sight reaches in flight
# left out, one shape for each paint, thinned. They wear the near models' own sheets, so that the game has one picture to hold for
# both, and each colour, seam and stencil lies where it did: a face that stays keeps its places on its sheet. Four nodes:
#   airframe   the aircraft in level flight, its wheels up and its hoses out, but for what the boom moves
#   boom, tube what boom_mast and boom_tube carry, each in that node's own frame
#   drogue     the drogue, its stem and its guard, straight along the hose
# Another aircraft's distant stages are a few thousand triangles painted at their corners, and stand in unseen from 2 or 3 pixels
# down: a tanker is met from miles away and flown up to, and a coarse one would change under the receiver's eyes.
#
# usage: python3 far.py MODEL.glb POINTS.json DROGUE.glb OUT.glb [--off TIMES] [--plain FILE.glb]     (--off: times OFF's distances; --plain: before it is packed)
#        python3 far.py --gather FACES.npz MODEL.glb POINTS.json DROGUE.glb, then --from FACES.npz OUT.glb [...]     (to try several distances)
#        python3 far.py --check FILE.glb MODEL.glb POINTS.json DROGUE.glb     (the plain one held to the near models)
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import same  # noqa: E402
import unseen  # noqa: E402

LEVEL = {"load": 1.0}     # how it flies for a receiver: its wings bent by its own weight
DOWN = unseen.LOWERED | LEVEL
OFF = {"airframe": 0.02, "boom": 0.01, "tube": 0.01, "drogue": 0.004}     # metres a surface may move
LEAST = 5     # times that: a loose piece smaller is left out
AWAY = ("glass",)     # finishes of parts too small to show: the lamps' lenses, whose light is drawn apart
RIDES = {"boom": "boom_mast", "tube": "boom_tube"}
NODES = tuple(OFF)
MOST = {"another finish": 0.001, "moved": 0.001, "shaded otherwise": 0.001, "another colour": 0.001, "shows only after": 0.001}     # the share of what shows that may differ


def above(glb, name):
	while name in glb.parent:
		name = glb.parent[name]
		yield name


def part(glb, name):
	# Which of the far nodes a near one's faces go to: a rudder with the mast, a nozzle with its tube
	line = [name, *above(glb, name)]
	return "tube" if "boom_tube" in line else "boom" if "boom_pitch" in line else "airframe"


def stood(glb, joints, drives):
	# Every face posed: its corners, their normals, their places on its sheet, and by face its node and finish
	places, ways, flat, names = same.faces(glb, joints, drives, ())
	return places, ways, flat, np.array([n for n, _ in names]), np.array([m for _, m in names])


def seen(poses):
	# The faces some line of sight reaches in one of the poses, looked for in a process of its own (unseen.py says why)
	with tempfile.TemporaryDirectory() as place:
		source, target = Path(place) / "poses.npz", Path(place) / "seen.npy"
		given = {"clear": np.zeros(len(poses[0]), bool)}
		for k, places in enumerate(poses):
			given[f"places{k}"], given[f"off{k}"] = places.astype(np.float32), np.zeros(len(places), bool)
		np.savez(source, **given)
		subprocess.run(["python3", "-B", str(HERE / "unseen.py"), str(source), str(target)], check=True, env={**os.environ, "TMPDIR": place})
		return np.load(target)


def pieces(places):
	# The size of the loose piece each face is of: the longest side of the box round it, metres
	_, at = np.unique(np.round(places.reshape(-1, 3) * 1e4).astype(np.int64), axis=0, return_inverse=True)
	at = at.reshape(-1, 3)
	label = np.arange(at.max() + 1)
	while True:     # each corner takes the least number round it, and then that one's own
		least, new = label[at].min(1), label.copy()
		for k in range(3):
			np.minimum.at(new, at[:, k], least)
		new = new[new]
		if (new == label).all():
			break
		label = new
	_, of = np.unique(label[at[:, 0]], return_inverse=True)
	low, high = np.full((of.max() + 1, 3), np.inf), np.full((of.max() + 1, 3), -np.inf)
	np.minimum.at(low, of, places.min(1))
	np.maximum.at(high, of, places.max(1))
	return (high - low).max(1)[of]


def placed(glb, rides):
	# Where a node of the boom's stands with the boom stowed
	return np.sum([glb.nodes[n].get("translation", (0, 0, 0)) for n in (rides, *above(glb, rides))], 0)


def gathered(model, points, drogue):
	# {(far node, finish): its faces' corners, normals and places on the sheet}, each node's in its own frame
	glb, joints, out = same.Glb(model), json.loads(Path(points).read_text())["joints"], {}
	places, ways, flat, node, finish = stood(glb, joints, LEVEL)
	lowered = stood(glb, joints, DOWN)[0]
	of = np.array([part(glb, n) for n in node])
	shows = seen([places, lowered])
	print(f"airframe: {shows.sum()} of {len(shows)} triangles can be seen in flight", flush=True)
	for name, rides in RIDES.items():
		places[of == name] -= placed(glb, rides)
	hook = same.Glb(drogue)
	hung = stood(hook, {}, {})
	hangs = seen([hung[0]])
	print(f"drogue: {hangs.sum()} of {len(hangs)} triangles can be seen", flush=True)
	for places, ways, flat, of, finish, shows in ((places, ways, flat, of, finish, shows), (*hung[:3], np.full(len(hung[0]), "drogue"), hung[4], hangs)):
		for name in dict.fromkeys(of.tolist()):
			mine = np.flatnonzero((of == name) & shows & ~np.isin(finish, AWAY))
			for sort in sorted(set(finish[mine])):
				some = mine[finish[mine] == sort]
				out[name, sort] = places[some], ways[some] / np.maximum(np.linalg.norm(ways[some], axis=2, keepdims=True), 1e-9), flat[some]
	return out


def write(path, parts):
	# {(node, finish): (corners, normals, places on the sheet)}: a node for each, its corners that are alike made one
	data, views, accessors, meshes, nodes, finishes = b"", [], [], [], [], sorted({f for _, f in parts})

	def add(array, kind, code, target, **more):
		nonlocal data
		raw = array.tobytes()
		views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": target})
		data += raw + b"\0" * (-len(raw) % 4)
		accessors.append({"bufferView": len(views) - 1, "componentType": code, "count": len(array), "type": kind, **more})
		return len(accessors) - 1
	for name in dict.fromkeys(n for n, _ in parts):
		sorts = []
		for finish in (f for n, f in parts if n == name):
			places, ways, flat = parts[name, finish]
			corner = np.concatenate([np.round(places.reshape(-1, 3), 5), np.round(ways.reshape(-1, 3), 3), np.round(flat.reshape(-1, 2), 6)], 1).astype(np.float32) + 0.0
			one, index = np.unique(corner, axis=0, return_inverse=True)
			index = index.reshape(-1, 3)
			index = index[(index != np.roll(index, 1, 1)).all(1)].astype(np.uint32).ravel()
			sorts.append({"material": finishes.index(finish), "indices": add(index, "SCALAR", 5125, 34963), "attributes": {
				"POSITION": add(one[:, :3], "VEC3", 5126, 34962, min=one[:, :3].min(0).tolist(), max=one[:, :3].max(0).tolist()), "NORMAL": add(one[:, 3:6], "VEC3", 5126, 34962), "TEXCOORD_0": add(one[:, 6:], "VEC2", 5126, 34962)}})
		meshes.append({"name": name, "primitives": sorts})
		nodes.append({"name": name, "mesh": len(meshes) - 1})
	head = json.dumps({"asset": {"version": "2.0", "generator": "apps/air/tools/kc30a/far.py"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "materials": [{"name": f} for f in finishes],
		"meshes": meshes, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(data)}]}).encode()
	head += b" " * (-len(head) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)


def packed(folder, source, target, *options):
	import fewer
	tool = Path(folder) / "gltfpack"
	if not tool.exists():
		shutil.copy(fewer.TOOL, tool)
	command = [str(tool), "-i", str(source), "-o", str(target), "-kv", "-kn", "-km", *options]
	subprocess.run(([str(fewer.SANDBOX)] if fewer.SANDBOX.exists() else []) + command, check=True, stdout=subprocess.DEVNULL, env={**os.environ, "BWRAP_PROJECT": str(folder)}, cwd=folder)


def read(path):
	glb, out = same.Glb(path), {}
	for node in glb.document["nodes"]:
		for p in glb.document["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
			index = glb.array(p["indices"])[:, 0].astype(int).reshape(-1, 3)
			out[node["name"], glb.document["materials"][p["material"]]["name"]] = tuple(glb.array(p["attributes"][k]).astype(float)[index] for k in ("POSITION", "NORMAL", "TEXCOORD_0"))
	return out


def thinned(parts, off):
	# Each piece in fewer faces, its surface moved no more than about its node's distance
	with tempfile.TemporaryDirectory() as folder:
		import fewer
		shutil.copy(fewer.TOOL, Path(folder) / "gltfpack")

		def one(job):
			k, (key, value) = job
			write(f"{folder}/{k}.glb", {key: value})
			packed(folder, f"{folder}/{k}.glb", f"{folder}/{k}-thin.glb", "-noq", "-si", "0.001", "-se", f"{off[key[0]] / np.ptp(value[0].reshape(-1, 3), axis=0).max():.7f}")
			return key, read(f"{folder}/{k}-thin.glb").get(key)
		with ThreadPoolExecutor(4) as pool:
			made = dict(pool.map(one, enumerate(parts.items())))
	for key, value in made.items():
		print(f"  {key[0]} {key[1]}: {len(parts[key][0])} -> {0 if value is None else len(value[0])}", flush=True)
	return {k: v for k, v in made.items() if v is not None}


def whole(parts, off):
	# Without the loose pieces too small for the distance: a piece may wear several finishes
	out = {}
	for name in dict.fromkeys(n for n, _ in parts):
		mine = [k for k in parts if k[0] == name]
		large = pieces(np.concatenate([parts[k][0] for k in mine])) >= LEAST * off[name]
		at = 0
		for k in mine:
			some = large[at:(at := at + len(parts[k][0]))]
			if some.any():
				out[k] = tuple(v[some] for v in parts[k])
	return out


def held(made, model, points, drogue, ways=same.WAYS, sides=("airframe", "drogue")):
	# The far model over the near ones, drawn from all round at the size of a pixel it is held to: what they differ in beyond what they may
	glb, hook, wrong = same.Glb(model), same.Glb(drogue), []
	joints = json.loads(Path(points).read_text())["joints"]
	for name, near, one, drives in (("airframe", glb, joints, LEVEL), ("drogue", hook, {}, {})):
		if name not in sides:
			continue
		mine = {k: v for k, v in made.items() if (k[0] == "drogue") == (name == "drogue")}
		places = [v[0] + (placed(glb, RIDES[k[0]]) if k[0] in RIDES else 0) for k, v in mine.items()]
		two = np.concatenate(places), *(np.concatenate([v[i] for v in mine.values()]) for i in (1, 2)), [k for k, v in mine.items() for _ in v[0]]
		whole, found, spots = same.faces(near, one, drives, ()), {}, {}
		paints, pixel = same.painted(near), 2 * OFF[name]
		total = same.compared(whole, two, sorted({m for _, m in whole[3] + two[3]}), set(), [paints, paints], pixel, pixel, ways, "level", found, spots)
		same.told(total, pixel, found, spots)
		for what, most in MOST.items():
			share = sum(n for (w, _, m), n in found.items() if w == what and m not in AWAY) / total
			if share > most:
				wrong.append((name, what))
			print(f"{'ok  ' if share <= most else 'FAIL'} {name}: {what} at {share:.2%} of what shows, of {most:.1%} at most")
	return wrong


def main():
	sys.path.append(str(HERE.parent))
	if sys.argv[1] == "--check":
		sys.exit(bool(held(read(sys.argv[2]), *sys.argv[3:])))
	words, options = sys.argv[1:], {}
	for name in ("off", "plain", "gather", "from"):
		if f"--{name}" in words:
			i = words.index(f"--{name}")
			options[name] = words[i + 1]
			del words[i:i + 2]
	if "from" in options:
		kept = np.load(options["from"])
		parts = {tuple(k.split("/")[:2]): tuple(kept[f"{k.rpartition('/')[0]}/{i}"] for i in range(3)) for k in kept.files}
	else:
		parts = gathered(*words[:3])
	if "gather" in options:
		return np.savez(options["gather"], **{f"{n}/{f}/{i}": v for (n, f), value in parts.items() for i, v in enumerate(value)})
	out = str(Path(words[-1]).resolve())
	Path(out).unlink(missing_ok=True)
	off = {n: v * float(options.get("off", 1)) for n, v in OFF.items()}
	parts = thinned(whole(parts, off), off)
	with tempfile.TemporaryDirectory() as folder:
		write(f"{folder}/all.glb", parts)
		if "plain" in options:
			shutil.copy(f"{folder}/all.glb", options["plain"])
		packed(folder, f"{folder}/all.glb", f"{folder}/out.glb", "-cc", "-vpf", "-vtf", "-vn", "10")
		shutil.copy(f"{folder}/out.glb", out)
	for name in NODES:
		print(f"{name}: {sum(len(v[0]) for (n, _), v in parts.items() if n == name)} triangles in {sum(n == name for n, _ in parts)} finishes")
	print(f"{Path(out).stat().st_size} bytes")


if __name__ == "__main__":
	main()
