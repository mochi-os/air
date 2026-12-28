# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs a build of the F-35 for the game, so that it draws in fewer calls and takes less to download and hold:

- What never moves is drawn as one mesh a paint (STILL).
- What moves and is always there (doors, petals, tails, the lift system) is drawn as one mesh a paint too (MOVING), each part's
  corners following its joint as a bone, and so are the legs with the wells they stow in (WELLS), which the engine leaves out while
  the gear's doors are shut (joints.ts BAYS). A joint keeps its name, place and parent, so the engine poses it as before.
- What the engine shows, hides, bends or lets fall by its name stays a part of its own (alone()).
- The images in KTX2 (../texswap.py), which stay compressed on the GPU, and the geometry meshopt-compressed (gltfpack), unquantised.

The packed model is then decoded with the game's own decoder and checked against the build, at rest, with every joint moved and with
the wings bent: every triangle there, in the same place, wound the same way, with the same normals, UVs and paint, in the same part.

usage: python3 pack.py BUILD.glb BUILD.json GAME.glb [--plain]        (--plain leaves the images and the geometry as they are)"""
import collections
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
spec = importlib.util.spec_from_file_location("fa18c_pack", HERE.parent / "fa18c" / "pack.py")        # its encoders, its bent normals and its matching of triangles
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
ford = base.ford
ford.WIDTH = {**ford.WIDTH, "MAT4": 16}

STILL, MOVING, WELLS = "airframe", "moving", "wells"
CABIN = ("canopy", "cockpit", "pilot")        # what first person hides, and what an ejection takes
DOOR = re.compile(r"(^|_)doors?(_|$)")        # as joints.ts tells one
STOWED = ("gear.nose", "gear.main")        # the drives of what stows behind the gear's doors, as joints.ts BAYS has them
QUALITY = 3        # of texswap's 1 to 10, for the finely encoded images: a fifth to a third smaller than its own, with nothing to see
# How each image is encoded: UASTC where it carries lettering or fine lines, which ETC1S's 4x4 blocks smear, or a different number in
# each channel, which ETC1S moves together
IMAGES = {f"{sheet}{kind}": "uastc" if kind or sheet in ("paint", "team") else "etc1s" for sheet in ("paint", "team", "fitting", "cockpit", "pod") for kind in ("", "_surface", "_normal")}
KIND = {"POSITION": (5126, "VEC3"), "NORMAL": (5126, "VEC3"), "TEXCOORD_0": (5126, "VEC2"), "JOINTS_0": (5121, "VEC4"), "WEIGHTS_0": (5126, "VEC4")}


def alone(points, entries):
	# The parts the engine finds by name to show, hide, bend or let fall, with all they carry
	named = {*CABIN, *points["stores"], *points["sheds"].values(), *(n for bay in points.get("bays", {}).values() for n in bay["parts"])}
	return named | {n for n, j in entries.items() if j["motion"] in ("show", "morph", "bend") or j.get("morphs")}


def homes(gltf, document):
	# {mesh node: what draws it once packed: itself, or STILL, MOVING or WELLS}
	entries, own = document["joints"], alone(document["points"], document["joints"])
	parent, _ = ford.tree(gltf)
	nodes = gltf["nodes"]

	def shuts(i):
		return bool(DOOR.search(nodes[i]["name"])) or any(shuts(c) for c in nodes[i].get("children", []))
	stowed = {n["name"] for i, n in enumerate(nodes) if entries.get(n["name"], {}).get("drive") in STOWED and not shuts(i)}
	out = {}
	for i, n in enumerate(nodes):
		if "mesh" not in n:
			continue
		line, above = [n["name"]], parent.get(i)
		while above is not None:
			line.append(nodes[above]["name"])
			above = parent.get(above)
		if own & set(line):
			out[i] = i
		elif n["name"] == WELLS or stowed & set(line):
			out[i] = WELLS
		else:
			out[i] = MOVING if any(name in entries for name in line) else STILL
	return out


def merged(data, document):
	# The build with its parts gathered at their homes, a primitive a paint, those that move on a skin
	gltf, binary = ford.read(data)
	parent, world = ford.tree(gltf)
	home, out = homes(gltf, document), ford.Writer()
	for image in gltf.get("images", []):
		v = gltf["bufferViews"][image["bufferView"]]
		image["bufferView"] = out.view(binary[v.get("byteOffset", 0) : v.get("byteOffset", 0) + v["byteLength"]])
	nodes, meshes, bones = gltf["nodes"], [], {MOVING: [], WELLS: []}
	groups = {name: collections.OrderedDict() for name in (STILL, MOVING, WELLS)}

	def put(key, values, target=34962):
		component, kind = KIND[key]
		like = {"componentType": component, "type": kind, **({"min": 0} if key == "POSITION" else {})}
		return out.accessor(values, like, target)

	def indices(index, count):
		wide = count > 65535
		return out.accessor(index.astype(np.uint32 if wide else np.uint16), {"componentType": 5125 if wide else 5123, "type": "SCALAR"}, 34963)
	for i, at in home.items():
		mesh = gltf["meshes"][nodes[i]["mesh"]]
		for p in mesh["primitives"]:
			values = {k: ford.accessor(gltf, binary, a) for k, a in p["attributes"].items()}
			index = ford.accessor(gltf, binary, p["indices"]).astype(np.int64)
			if at == i:
				p["attributes"] = {k: put(k, v) for k, v in values.items()}
				p["indices"] = indices(index, len(values["POSITION"]))
				p["targets"] = [{k: put("POSITION", base.dense(gltf, binary, a)) for k, a in t.items()} for t in p.get("targets", [])]
				if not p["targets"]:
					del p["targets"]
				continue
			assert not p.get("targets"), f"{nodes[i]['name']}: bends, and is not alone"
			values = base.carried(values, world[i])
			if at in bones:
				if i not in bones[at]:
					bones[at].append(i)
				values["JOINTS_0"] = np.repeat(np.array([[bones[at].index(i), 0, 0, 0]], np.uint8), len(values["POSITION"]), 0)
				values["WEIGHTS_0"] = np.repeat(np.array([[1, 0, 0, 0]], np.float32), len(values["POSITION"]), 0)
			g = groups[at].setdefault(p["material"], {"values": collections.defaultdict(list), "index": [], "count": 0})
			for k, v in values.items():
				g["values"][k].append(v)
			g["index"].append(index + g["count"])
			g["count"] += len(values["POSITION"])
	for i, at in home.items():
		if at == i:
			mesh = gltf["meshes"][nodes[i]["mesh"]]
			nodes[i]["mesh"] = len(meshes)
			meshes.append(mesh)
		else:
			del nodes[i]["mesh"]
	roots, skins = gltf["scenes"][0]["nodes"], []
	for i in [i for i, at in home.items() if at == STILL and not nodes[i].get("children")]:        # what is left of a merged part holds nothing: it goes, as its name is the mesh's or nobody's
		nodes[i]["name"] = None
	for name, paints in groups.items():
		if not paints:
			continue
		made = []
		for material, g in paints.items():
			values = {k: np.concatenate(v) for k, v in g["values"].items()}
			made.append({"attributes": {k: put(k, v) for k, v in values.items()}, "indices": indices(np.concatenate(g["index"]), g["count"]), "material": material})
		meshes.append({"name": name, "primitives": made})
		entry = {"name": name, "mesh": len(meshes) - 1}
		if name in bones:
			for i in bones[name]:
				if nodes[i]["name"] == name:        # what stands still among them, on a bone that never turns
					nodes[i]["name"] = name + "_still"
			assert len(bones[name]) < 256, f"{name}: {len(bones[name])} bones"
			bind = np.array([np.linalg.inv(world[i]).T for i in bones[name]], np.float32)
			skins.append({"name": name, "joints": bones[name], "inverseBindMatrices": out.accessor(bind.reshape(-1, 16), {"componentType": 5126, "type": "MAT4"}, None)})
			entry["skin"] = len(skins) - 1
		nodes.append(entry)
		roots.append(len(nodes) - 1)
	# the nodes numbered afresh without the empty ones
	stay = [i for i, n in enumerate(nodes) if n["name"] is not None]
	number = {old: new for new, old in enumerate(stay)}
	for i in stay:
		if "children" in nodes[i]:
			nodes[i]["children"] = [number[c] for c in nodes[i]["children"] if c in number]
	for skin in skins:
		skin["joints"] = [number[i] for i in skin["joints"]]
	gltf["scenes"][0]["nodes"] = [number[r] for r in roots if r in number]
	gltf.update(nodes=[nodes[i] for i in stay], meshes=meshes, accessors=out.accessors, bufferViews=out.views, **({"skins": skins} if skins else {}))
	blob = b"".join(out.chunks)
	gltf["buffers"] = [{"byteLength": len(blob)}]
	return ford.write(gltf, blob)


def posed(gltf, entries, share):
	# The nodes with every joint turned or slid to a share of its keys' range
	for n in gltf["nodes"]:
		j = entries.get(n.get("name"))
		if not j or j["motion"] not in ("rotate", "slide"):
			continue
		first, last = j["keys"][0][0], j["keys"][-1][0]
		value = float(np.interp(first + (last - first) * share, [k[0] for k in j["keys"]], [k[1] for k in j["keys"]]))
		axis, M = np.array(j["axis"], float) / np.linalg.norm(j["axis"]), np.eye(4)
		if j["motion"] == "rotate":
			k = np.cross(np.eye(3), axis)
			M[:3, :3] = np.eye(3) + np.sin(value) * k + (1 - np.cos(value)) * k @ k
		else:
			M[:3, 3] = axis * value
		matrix = ford.local(n) @ M
		for key in ("translation", "rotation", "scale"):
			n.pop(key, None)
		n["matrix"] = matrix.T.reshape(-1).tolist()


def drawn(data, entries, share, bend, owner):
	# {(what draws it, its paint): its triangles' corners, place, normal and UV, in the model's frame}, posed
	gltf, binary = ford.read(data)
	if share is not None:
		posed(gltf, entries, share)
	parent, world = ford.tree(gltf)
	out = collections.defaultdict(list)
	for i, n in enumerate(gltf["nodes"]):
		if "mesh" not in n:
			continue
		for p in gltf["meshes"][n["mesh"]]["primitives"]:
			values = {k: ford.accessor(gltf, binary, a).astype(float) for k, a in p["attributes"].items()}
			for t in p.get("targets", []):
				for k, a in t.items():
					values[k] = values[k] + bend * base.dense(gltf, binary, a)
			place, normal = values["POSITION"], values["NORMAL"]
			if "skin" in n:
				skin = gltf["skins"][n["skin"]]
				M = np.array([world[b] for b in skin["joints"]]) @ ford.accessor(gltf, binary, skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
				weights = values["WEIGHTS_0"] / values["WEIGHTS_0"].sum(1)[:, None]
				M = (M[values["JOINTS_0"].astype(int)] * weights[:, :, None, None]).sum(1)
			else:
				M = np.repeat(world[i][None], len(place), 0)
			corner = np.full((len(place), 8), np.nan)
			corner[:, :3] = np.einsum("kij,kj->ki", M[:, :3, :3], place) + M[:, :3, 3]
			turned = np.einsum("kij,kj->ki", M[:, :3, :3], normal)
			corner[:, 3:6] = turned / np.maximum(np.linalg.norm(turned, axis=1), 1e-12)[:, None]
			if "TEXCOORD_0" in values and ford.textured(gltf["materials"][p["material"]]):
				corner[:, 6:] = values["TEXCOORD_0"]
			index = ford.accessor(gltf, binary, p["indices"]).astype(np.int64).reshape(-1, 3)
			out[(owner(gltf, parent, i), gltf["materials"][p["material"]]["name"])].append(corner[index])
	return {k: np.concatenate(v) for k, v in out.items()}


def compare(build, game, document):
	# What differs between the build and its packed copy: a list of findings, none if alike
	entries, problems = document["joints"], []
	built, packed = ford.read(build)[0], ford.read(game)[0]
	home = {built["nodes"][i]["name"]: at if isinstance(at, str) else built["nodes"][at]["name"] for i, at in homes(built, document).items()}
	named = lambda gltf, parent, i: gltf["nodes"][ford.owner(gltf, parent, i)]["name"]
	for what, share, bend in (("at rest", None, 0.0), ("moved", 0.37, 0.0), ("bent", None, 1.0)):
		before = drawn(build, entries, share, bend, lambda gltf, parent, i: home[gltf["nodes"][i]["name"]])
		after = drawn(game, entries, share, bend, named)
		for key in sorted(set(before) | set(after)):
			lost, spare = base.differing(before.get(key), after.get(key))
			if lost or spare:
				problems.append(f"{what}, {key[0]} in {key[1]}: {lost} triangles of the build not in the packed model, {spare} in it not in the build")
	line = lambda gltf: {n["name"]: ([gltf["nodes"][p]["name"] for p in [ford.tree(gltf)[0].get(i)] if p is not None], ford.local(n).round(6).tolist()) for i, n in enumerate(gltf["nodes"]) if n.get("name") in entries}
	ours, theirs = line(built), line(packed)
	problems += [f"joint {n}: {'missing' if n not in theirs else 'moved or hung elsewhere'}" for n in ours if ours[n] != theirs.get(n)]
	number = lambda gltf: {m["name"]: ford.material(m) for m in gltf["materials"]}
	problems += [f"paint {n}: changed" for n in number(built) if number(built)[n] != number(packed).get(n)]
	return problems


def measured(name):
	# The sizes the distant stages stand in below, as claude/scripts/air/stagemeasure.py wrote them into the game's points file
	path = HERE.parent.parent / "web/src/assets" / name
	stages = json.loads(path.read_text()).get("stages") if path.exists() else None
	if stages:
		print(f"{name}: the stage sizes kept, {stages}; measure them again with claude/scripts/air/stagemeasure.py")
	return {"stages": stages} if stages else {}


def main():
	args = [a for a in sys.argv[1:] if a != "--plain"]
	build, points, out = (Path(a).resolve() for a in args)
	document, source = json.loads(points.read_text()), build.read_bytes()
	made = merged(source, document)
	if "--plain" in sys.argv:
		out.write_bytes(made)
	else:
		base.IMAGES = IMAGES
		base.packed(made, out, QUALITY)
	out.with_suffix(".json").write_text(json.dumps({**document, **measured(f"{out.stem}-new.json")}, indent=1) + "\n")
	problems = compare(source, ford.plain(out), document)
	for p in problems:
		print("FAIL", p)
	print(f"pack: {len(source) / 1e6:.1f} -> {out.stat().st_size / 1e6:.1f} MB, draws {ford.draws(source)} -> {ford.draws(out.read_bytes())}, {len(problems)} findings")
	sys.exit(1 if problems else 0)


if __name__ == "__main__":
	main()
