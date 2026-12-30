# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs a build of the jet for the game, so that it draws in fewer calls and takes less to download and hold:

- A part that never moves is drawn with the others, one call a paint (MERGED); the main gear's wells apart (WELLS), so
  that the engine can leave them out while the doors are shut. A part fixed to a moving one joins it.
- The paints alike but for their names (white, chrome, red, hub, rubber, edge and team all show the one atlas) become
  one, unless the engine finds them by name (NAMED).
- A paint is drawn on its front only, except on the parts whose backs can be seen (FACES.json, faces.py).
- The images in KTX2 (../texswap.py), which stay compressed on the GPU, and the geometry meshopt-compressed
  (gltfpack), unquantised, but for how the flexing parts' normals turn (turned()).

The packed model is then decoded with the game's own decoder (../ford/unpack.mjs) and checked against the build: every
triangle under the part that carries it, in the same place, wound the same way, with the same normals, UVs and flex,
in the same look; the joints where they were; the parts the engine finds by name still there.

usage: python3 -I pack.py OUT.glb OUT.json FACES.json GAME.glb"""
import collections, importlib.util, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
spec = importlib.util.spec_from_file_location("ford_pack", HERE.parent / "ford" / "pack.py")   # its GLB reader and writer, and its matching of triangles
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)

MERGED, WELLS = "airframe", "wells"   # the nodes the merged parts are drawn from
WELL = ("well_main_left", "well_main_right")   # behind the main gear's doors; the nose well shows with its doors shut, through the gap behind the long one
# Parts kept whole though they are no joints, for the engine finds them by name (engine.ts): the simple cockpit and
# pilot, which first person hides, the speedbrake's well it leaves out while that is shut, the nose strut's lamps, and
# the wingtips' rails, which it hangs the missiles beside (hang.ts)
KEEP = ("cockpit_panels", "cockpit_combiner", "cockpit_canopy", "pilot", "well_speedbrake",
	"lamp_gear_nose", "lamp_approach_green", "lamp_approach_amber", "lamp_approach_red", "rail_1", "rail_9")
# Paints the engine finds by name: the burners' and the formation strips' glow, the lenses' (engine.ts LENSES), and what
# finish() leaves its sheen (model.ts SHEEN and its pattern)
NAMED = re.compile("burner|lights|(port|starboard|tail)(_clear)?|strobe|flash|metal|bare|bracket|wheel|.*(glass|screen|oleo|gear).*", re.I)
# How each image is encoded: UASTC where it carries lettering, which ETC1S's 4x4 blocks smear, or a different number in
# each channel (the pilot's roughness and metalness), which ETC1S moves together
IMAGES = {"paint": "uastc", "stores": "uastc", "paint_surface": "uastc", "stores_surface": "uastc", "cockpit": "etc1s", "pilot": "etc1s", "pilot_surface": "uastc",
	"burner": "etc1s", "burner_glow": "etc1s"}


def images(gltf, m):
	# A material's JSON with each texture's index replaced by its image's name and its sampler
	if isinstance(m, dict):
		out = {}
		for k, v in m.items():
			if k.endswith("Texture"):
				t = gltf["textures"][v["index"]]
				source = t.get("source", t.get("extensions", {}).get("KHR_texture_basisu", {}).get("source"))
				v = {**{x: y for x, y in v.items() if x != "index"}, "image": gltf["images"][source].get("name", source)}
			out[k] = images(gltf, v)
		return out
	if isinstance(m, list):
		return [images(gltf, x) for x in m]
	return float(np.float32(m)) if isinstance(m, (int, float)) and not isinstance(m, bool) else m   # as the renderer reads it: gltfpack writes numbers to 9 figures, and 1.0 as 1


def look(gltf, m):
	# What a material shows on its front, as text: all but its name, its extras and which sides it is drawn on. An
	# engine-named paint's look is its own
	shown = images(gltf, {k: v for k, v in m.items() if k not in ("name", "extras", "doubleSided")})
	return json.dumps([m["name"] if NAMED.fullmatch(m.get("name", "")) else None, shown], sort_keys=True)


def through(m):
	return m.get("alphaMode", "OPAQUE") != "OPAQUE"


def paint(gltf, backs, node, m):
	# How a part's paint is drawn: (its look, on both sides, the lining its back shows)
	material = gltf["materials"][m]
	both = through(material) or material.get("name") in backs.get(node, {})
	return look(gltf, material), both, json.dumps(material.get("extras", {}).get("lining")) if both else None


def homes(gltf, joints):
	# {mesh node: the node that draws it once packed, or MERGED or WELLS}: itself where it is a joint, kept by name,
	# flexes or is seen through; else the joint that carries it; else merged
	parent, _ = ford.tree(gltf)

	def whole(i):
		if "mesh" not in gltf["nodes"][i]:
			return False
		primitives = gltf["meshes"][gltf["nodes"][i]["mesh"]]["primitives"]
		return any(p.get("targets") or through(gltf["materials"][p["material"]]) for p in primitives)
	out = {}
	for i, n in enumerate(gltf["nodes"]):
		if "mesh" not in n:
			continue
		if n["name"] in joints or n["name"] in KEEP or whole(i):
			out[i] = i
			continue
		above = parent.get(i)
		while above is not None and gltf["nodes"][above]["name"] not in joints:
			above = parent.get(above)
		out[i] = (WELLS if n["name"] in WELL else MERGED) if above is None else i if whole(above) else above
	return out


def dense(gltf, binary, i):
	# An accessor's values, a sparse one's listed elements laid over its base (zeros where it has none): shape keys
	a = gltf["accessors"][i]
	if "sparse" not in a:
		return ford.accessor(gltf, binary, i)
	s = a["sparse"]
	plain = {k: v for k, v in a.items() if k != "sparse"}
	values = ford.accessor({**gltf, "accessors": [plain]}, binary, 0).copy() if "bufferView" in a else np.zeros((a["count"], ford.WIDTH[a["type"]]), ford.KIND[a["componentType"]])
	listed = [{"bufferView": s[k]["bufferView"], "byteOffset": s[k].get("byteOffset", 0), "count": s["count"],
		"componentType": s["indices"]["componentType"] if k == "indices" else a["componentType"], "type": "SCALAR" if k == "indices" else a["type"]} for k in ("indices", "values")]
	at, moved = (ford.accessor({**gltf, "accessors": listed}, binary, k) for k in (0, 1))
	values[at.astype(np.int64)] = moved
	return values


def carried(attributes, M):
	# A primitive's values carried by M: its places by it, its normals by its inverse transpose
	R, t = M[:3, :3], M[:3, 3]
	out = dict(attributes)
	out["POSITION"] = (attributes["POSITION"].astype(float) @ R.T + t).astype(np.float32)
	normal = attributes["NORMAL"].astype(float) @ np.linalg.inv(R)
	out["NORMAL"] = (normal / np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]).astype(np.float32)
	return out


def merge(data, joints, backs):
	# The build with its parts gathered at their homes, a primitive a paint
	gltf, binary = ford.read(data)
	assert not gltf.get("animations") and not gltf.get("skins"), "animated or skinned"
	parent, world = ford.tree(gltf)
	home = homes(gltf, joints)
	out = ford.Writer()
	like = {"POSITION": {"componentType": 5126, "type": "VEC3", "min": [], "max": []}, "NORMAL": {"componentType": 5126, "type": "VEC3"}, "TEXCOORD_0": {"componentType": 5126, "type": "VEC2"}}
	for image in gltf.get("images", []):
		v = gltf["bufferViews"][image["bufferView"]]
		image["bufferView"] = out.view(binary[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])
	groups, first = collections.OrderedDict(), {}
	for i, at in home.items():
		name = gltf["nodes"][i]["name"]
		M = world[i] if isinstance(at, str) else np.linalg.inv(world[at]) @ world[i]
		assert np.linalg.det(M[:3, :3]) > 0, f"{name}: mirrored"
		for p in gltf["meshes"][gltf["nodes"][i]["mesh"]]["primitives"]:
			assert p.get("mode", 4) == 4 and set(p["attributes"]) == set(like), f"{name}: attributes {sorted(p['attributes'])}"
			attributes = {k: ford.accessor(gltf, binary, a) for k, a in p["attributes"].items()}
			targets = [{k: dense(gltf, binary, a) for k, a in t.items()} for t in p.get("targets", [])]
			if at != i:
				assert not targets, f"{name}: flexes, and is not whole"
				attributes = carried(attributes, M)
			index = ford.accessor(gltf, binary, p["indices"]).astype(np.int64) if "indices" in p else np.arange(len(attributes["POSITION"]))
			drawn = paint(gltf, backs, name, p["material"])
			first.setdefault(drawn, p["material"])   # the paint the merged ones are named after
			g = groups.setdefault(at, collections.OrderedDict()).setdefault(drawn, {"values": collections.defaultdict(list), "targets": [], "index": [], "count": 0})
			assert not (g["targets"] or targets) or not g["count"], f"{name}: two flexing parts in one paint"
			for k, v in attributes.items():
				g["values"][k].append(v)
			g["targets"] = targets
			g["index"].append(index + g["count"])
			g["count"] += len(attributes["POSITION"])
	# the paints as drawn
	paints, place = [], {}
	for drawn, m in first.items():
		material = json.loads(json.dumps(gltf["materials"][m]))
		material["doubleSided"] = drawn[1]
		if not drawn[1]:
			material.pop("doubleSided")
			material.pop("extras", None)   # the lining is its back's
		place[drawn] = len(paints)
		paints.append(material)
	meshes, given = [], {}
	for at, drawings in groups.items():
		mesh = {"name": at if isinstance(at, str) else gltf["nodes"][at]["name"], "primitives": []}
		for drawn, g in drawings.items():
			index = np.concatenate(g["index"])
			kind = np.uint32 if g["count"] > 65535 else np.uint16
			primitive = {"attributes": {k: out.accessor(np.concatenate(v), like[k], 34962) for k, v in g["values"].items()},
				"indices": out.accessor(index.astype(kind), {"componentType": 5125 if kind is np.uint32 else 5123, "type": "SCALAR"}, 34963), "material": place[drawn]}
			if g["targets"]:
				primitive["targets"] = [{k: out.accessor(v, like[k], None) for k, v in t.items()} for t in g["targets"]]
			mesh["primitives"].append(primitive)
		old = None if isinstance(at, str) or "mesh" not in gltf["nodes"][at] else gltf["meshes"][gltf["nodes"][at]["mesh"]]
		for k in ("weights", "extras"):   # the shape keys' names and weights
			if old and k in old:
				mesh[k] = old[k]
		given[at] = len(meshes)
		meshes.append(mesh)
	# the nodes: each home's mesh its own, the merged parts' gone but for those that hold others
	nodes = gltf["nodes"]
	for i in home:
		nodes[i].pop("mesh", None)
	for at, m in given.items():
		if not isinstance(at, str):
			nodes[at]["mesh"] = m
	gone = set()
	for i in sorted(home, key=lambda i: -depth(parent, i)):
		if home[i] != i and all(c in gone for c in nodes[i].get("children", [])):
			gone.add(i)
	kept = [i for i in range(len(nodes)) if i not in gone]
	renumber = {old: new for new, old in enumerate(kept)}
	fresh = []
	for old in kept:
		n = nodes[old]
		n["children"] = [renumber[c] for c in n.get("children", []) if c in renumber]
		if not n["children"]:
			del n["children"]
		fresh.append(n)
	scene = gltf["scenes"][gltf.get("scene", 0)]
	scene["nodes"] = [renumber[r] for r in scene["nodes"] if r in renumber]
	for at in (MERGED, WELLS):
		if at in given:
			fresh.append({"name": at, "mesh": given[at]})
			scene["nodes"].append(len(fresh) - 1)
	gltf.update(nodes=fresh, meshes=meshes, materials=paints, accessors=out.accessors, bufferViews=out.views)
	blob = b"".join(out.chunks)
	gltf["buffers"] = [{"byteLength": len(blob)}]
	return ford.write(gltf, blob)


def depth(parent, i):
	n = 0
	while i in parent:
		i, n = parent[i], n + 1
	return n


def triangles(data, frames, drawn, weight=0.0):
	# {(name, paint as drawn): each triangle's corners' place, normal and UV}, a mesh node's triangles carried by
	# frames' matrix to the node frames names, its shape keys at a weight; drawn(gltf, node, material) says its paint
	gltf, binary = ford.read(data)
	out = collections.defaultdict(list)
	for i, (name, M) in frames(gltf).items():
		for p in gltf["meshes"][gltf["nodes"][i]["mesh"]]["primitives"]:
			attributes = {k: ford.accessor(gltf, binary, a) for k, a in p["attributes"].items()}
			for target in p.get("targets", []):
				for k, a in target.items():
					attributes[k] = attributes[k] + weight * dense(gltf, binary, a)
			attributes = carried(attributes, M)
			index = ford.accessor(gltf, binary, p["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in p else np.arange(len(attributes["POSITION"])).reshape(-1, 3)
			corner = np.full((len(attributes["POSITION"]), 8), np.nan)
			corner[:, :3], corner[:, 3:6] = attributes["POSITION"], attributes["NORMAL"]
			if "TEXCOORD_0" in attributes and ford.textured(gltf["materials"][p["material"]]):
				corner[:, 6:8] = attributes["TEXCOORD_0"]
			out[(name, drawn(gltf, i, p["material"]))].append(corner[index])
	return {k: np.concatenate(v) for k, v in out.items()}


def differing(x, y):
	# How many triangles of x have no match in y, and of y none in x: by their rounded corners first, then each with the
	# nearest within tolerance, since specks smaller than it fit one another too. A triangle of no area draws nothing, and
	# gltfpack drops it
	empty = np.zeros((0, 3, 8))
	(tx, kx), (ty, ky) = ford.canonical(x if x is not None else empty), ford.canonical(y if y is not None else empty)
	missing, extra = ford.unmatched(kx, ky), ford.unmatched(ky, kx)
	middles = collections.defaultdict(list)
	for j in extra:
		middles[tuple(np.round(ty[j][:, :3].mean(axis=0), 3))].append(j)
	spare, lost = set(extra), []
	around = [(a, b, c) for a in (0, -1, 1) for b in (0, -1, 1) for c in (0, -1, 1)]
	for i in missing:
		middle = tx[i][:, :3].mean(axis=0)
		near = (j for step in around for j in middles.get(tuple(np.round(middle + np.array(step) * 1e-3, 3)), ()))
		match = min((j for j in near if j in spare and ford.same(tx[i], ty[j])), key=lambda j: np.abs(ty[j][:, :3].mean(axis=0) - middle).sum(), default=None)
		if match is not None:
			spare.discard(match)
		elif not ford.degenerate(tx[i]):
			lost.append(i)
	return len(lost), len([j for j in spare if not ford.degenerate(ty[j])])


def compare(build, game, joints, backs):
	# What differs between the build and its packed copy (both plain): a list of findings, none if alike
	problems = []
	b, _ = ford.read(build)
	g, _ = ford.read(game)
	home = homes(b, joints)
	at_build = lambda gltf: {i: (at, ford.tree(gltf)[1][i]) if isinstance(at, str) else (gltf["nodes"][at]["name"], np.linalg.inv(world[at]) @ world[i]) for i, at in home.items()}
	parent, world = ford.tree(b)

	def at_game(gltf):
		above, places = ford.tree(gltf)
		found = {}
		for i, n in enumerate(gltf["nodes"]):
			if "mesh" in n:
				o = ford.owner(gltf, above, i)
				found[i] = (gltf["nodes"][o]["name"], np.linalg.inv(places[o]) @ places[i])
		return found

	def as_packed(gltf, node, m):
		material = gltf["materials"][m]
		both = bool(material.get("doubleSided"))
		return look(gltf, material), both, json.dumps(material.get("extras", {}).get("lining")) if both else None
	for weight in (0.0, 1.0):
		before = triangles(build, at_build, lambda gltf, i, m: paint(gltf, backs, gltf["nodes"][i]["name"], m), weight)
		after = triangles(game, at_game, as_packed, weight)
		for key in sorted(set(before) | set(after), key=str):
			lost, spare = differing(before.get(key), after.get(key))
			if lost or spare:
				problems.append(f"{key[0]} in {json.loads(key[1][0])[0] or 'the atlas'}, {'both sides' if key[1][1] else 'front'}, flex {weight:g}: {lost} triangles of the build not in the packed model, {spare} in it not in the build")
	at = {n["name"]: i for i, n in enumerate(b["nodes"])}
	now = {n["name"]: i for i, n in enumerate(g["nodes"]) if "name" in n}
	above, _ = ford.tree(g)
	for joint in joints:
		if joint not in at:
			continue
		if joint not in now:
			problems.append(f"joint {joint}: missing")
			continue
		if not np.allclose(ford.local(g["nodes"][now[joint]]), ford.local(b["nodes"][at[joint]]), atol=1e-6):
			problems.append(f"joint {joint}: moved")
		carrier = ford.owner(g, above, above.get(now[joint]))
		if (g["nodes"][carrier]["name"] if carrier is not None else None) != (b["nodes"][parent[at[joint]]]["name"] if at[joint] in parent else None):
			problems.append(f"joint {joint}: hangs from another node")
		shapes = lambda gltf, i: gltf["meshes"][gltf["nodes"][i]["mesh"]].get("extras", {}).get("targetNames") if "mesh" in gltf["nodes"][i] else None
		if shapes(b, at[joint]) != shapes(g, now[joint]):
			problems.append(f"joint {joint}: its shape keys' names {shapes(b, at[joint])} became {shapes(g, now[joint])}")
	for name in KEEP:
		if name in at and (name not in now or "mesh" not in g["nodes"][now[name]]):
			problems.append(f"{name}: not kept whole")
	for i, n in enumerate(g["nodes"]):
		if "mesh" in n:
			name = g["nodes"][ford.owner(g, above, i)]["name"]
			if g["meshes"][n["mesh"]].get("name") != name:
				problems.append(f"{name}: its mesh is named {g['meshes'][n['mesh']].get('name')!r}")
	return problems


def turned(source, path):
	# The packed model at path with how each flexing part's normals turn given back: gltfpack leaves a shape key's
	# normals out where none moves by a hundredth, and the engine drives the wing's to 7.5 times what the key holds.
	# Each corner takes its own from the build's corner at its place, the likest where several stand there
	built, held = ford.read(source)
	gltf, binary = ford.read(path.read_bytes())
	read, plain = ford.read(ford.plain(path))
	parent, _ = ford.tree(gltf)
	part = {n["name"]: built["meshes"][n["mesh"]]["primitives"] for n in built["nodes"] if "mesh" in n}
	order = ("POSITION", "NORMAL", "TEXCOORD_0")

	def corners(model, data, p, target):
		return np.concatenate([ford.accessor(model, data, p["attributes"][k]).astype(float) for k in order if k in p["attributes"]] + [dense(model, data, target["POSITION"]).astype(float)], axis=1)
	for i, n in enumerate(gltf["nodes"]):
		for p in gltf["meshes"][n["mesh"]]["primitives"] if "mesh" in n else []:
			for k, target in enumerate(p.get("targets", [])):
				if "NORMAL" in target:
					continue
				name = gltf["nodes"][ford.owner(gltf, parent, i)]["name"]
				if not any("NORMAL" in q["targets"][k] for q in part[name]):
					continue     # a key that only slides its part (the A-10C's pylon pads) turns none in the build either
				ours, turns = corners(read, plain, p, target), []
				like = [(corners(built, held, q, q["targets"][k]), dense(built, held, q["targets"][k]["NORMAL"])) for q in part[name] if "TEXCOORD_0" in p["attributes"] or not ford.textured(built["materials"][q["material"]])]
				like = [(c[:, [*range(6), *range(8, 11)]] if ours.shape[1] == 9 else c, turn) for c, turn in like]   # gltfpack drops an untextured paint's UVs
				theirs, turn = (np.concatenate(v) for v in zip(*like))
				at = collections.defaultdict(list)
				for j, c in enumerate(np.round(theirs[:, :3], 5)):
					at[tuple(c)].append(j)
				for c in ours:
					near = at[tuple(np.round(c[:3], 5))]
					assert near, f"{name}: a corner the build does not have"
					turns.append(turn[near[np.abs(theirs[near] - c).sum(axis=1).argmin()]])
				blob = np.array(turns, np.float32).tobytes()
				binary += b"\0" * (-len(binary) % 4)
				gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(blob)})
				gltf["accessors"].append({"bufferView": len(gltf["bufferViews"]) - 1, "componentType": 5126, "count": len(turns), "type": "VEC3"})
				target["NORMAL"] = len(gltf["accessors"]) - 1
				binary += blob
	gltf["buffers"][0]["byteLength"] = len(binary)
	path.write_bytes(ford.write(gltf, binary))


def packed(source, out, quality=None):
	# The images in KTX2 and the geometry compressed, by encoders sandboxed in a folder of their own. quality: how closely the finely encoded
	# images are kept (texswap.py), its own unless given
	import texswap
	with tempfile.TemporaryDirectory(prefix="fa18cpack") as folder:
		work = Path(folder)
		gltf, _ = ford.read(source)
		(work / "merged.glb").write_bytes(source)
		uastc = {i for i, image in enumerate(gltf.get("images", [])) if IMAGES[image["name"]] == "uastc"}
		texswap.swap(str(work / "merged.glb"), str(work / "ktx.glb"), "etc1s", uastc, quality)
		left = [image.get("name") for image in ford.read((work / "ktx.glb").read_bytes())[0].get("images", []) if image["mimeType"] != "image/ktx2"]
		assert not left, f"images texswap left as they were (it passes over small ones): {left}"
		shutil.copy(ford.GLTFPACK, work / "gltfpack")
		subprocess.run(texswap.boxed([str(work / "gltfpack"), "-i", str(work / "ktx.glb"), "-o", str(work / "packed.glb"), "-cc", "-noq", "-kn", "-km", "-ke"]),
			check=True, cwd=work, env=dict(os.environ, BWRAP_PROJECT=folder))
		out.write_bytes(ford.names((work / "packed.glb").read_bytes()))
		turned(source, out)


def main():
	build, points, faces, out = [Path(a).resolve() for a in sys.argv[1:5]]
	joints = set(json.loads(points.read_text())["joints"])
	backs = json.loads(faces.read_text())["backs"]
	source = build.read_bytes()
	packed(merge(source, joints, backs), out)
	problems = compare(source, ford.plain(out), joints, backs)
	for p in problems:
		print("FAIL", p)
	game = out.read_bytes()
	print(f"pack: {len(source) / 1e6:.2f} -> {len(game) / 1e6:.2f} MB, draws {ford.draws(source)} -> {ford.draws(game)}, {len(problems)} findings")
	sys.exit(1 if problems else 0)


if __name__ == "__main__":
	main()
