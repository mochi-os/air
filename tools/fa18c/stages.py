# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Our F/A-18C's distant models, step one (before decimate.py and farcheck.py):
# from the model build.py wrote and its points file, posed gear up and gear down
# as the engine poses it, the vertex-coloured parts decimate.py reduces
# (PARTS.glb), and the posed jet farcheck.py checks the stages against (POSE.json,
# in the format it reads):
#   airframe   everything that does not move with the gear and no loadout hides, gear up
#   up, down   what moves with the gear (legs, wheels, doors), in each pose; of the gear stowed, what the shut doors leave to be seen (STOWED)
#   burner     the nozzles' glowing faces
#   <store>    each part the loadout shows or hides (a "show" joint on the stores
#              drive: pylon_2, rack_3, tank_5 ...), named as its joint, so a distant
#              jet carries the same pylons, racks, launchers and tanks as the near one
#   hull       the airframe alone as a voxel flood from outside leaves it, a closed surface, its wells open
#   outline    the same of the airframe with the gear up: decimate.py shapes the airframe's and the far
#              stage from these, not from the open skin
# Each corner takes its colour from its material's own image where its UV falls,
# in linear light as glTF vertex colours are; glass reads as a dark tint at range,
# the lamps' lenses and the burner their own colours. Our own jet's also carry the share
# of the sky each corner sees, in a fourth value, and its metal is dimmed (surfaces()).
# Faces no ray from outside
# reaches (the ducts, the cockpit under the closed canopy, the wheel wells, a
# pylon's root inside its rack) are dropped by a voxel flood from outside, so the
# decimator spends nothing on them.
#
# The rounds' distant stage, one part per missile in its own frame (x forward, the
# origin at its centre of gravity), its fins at rest:
#   python3 -I stages.py rounds PARTS.glb aim9m.glb aim120c.glb ...
#
# usage: python3 -I stages.py MODEL.glb POINTS.json PARTS.glb POSE.json
import io, json, struct, sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))   # run with -I, which leaves the script's folders off the path
import model as mod  # noqa: E402

VOXEL = 0.08   # metres
WINDOW = 0.25   # metres round a store part the airframe is flooded with it
ROUND = 0.008   # metres: a round's flood grid, a sixteenth of an AIM-9M's body
TINT = np.array([0.020, 0.026, 0.034])   # canopy glass seen from outside at range, linear
CANOPY = np.array([0.041, 0.050, 0.054])   # our own jet's: as bright as the full model's canopy in the game, the mean of six views from above
GLINT = 0.15   # how much of a metal's own colour comes back as its glint (../sr22/far.py): it scatters none, and a stage has no gloss of its own there
FLAT = {"lights": (0.34, 0.35, 0.32), "display": (0.05, 0.08, 0.05), "burner": (1.0, 0.6, 0.2)}   # build.py's COLOURS


def linear(srgb):
	s = np.asarray(srgb, np.float64)
	return np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)


# the lamps' lenses, each its glass's colour unlit (layout.lights lenses), as build.py lays them
FLAT.update({name: tuple(linear(np.asarray(c) / 255)) for name, c in json.loads((HERE / "facts.json").read_text())["layout"]["lights"]["lenses"]["colours"].items()})
LINEAR = linear(np.arange(256) / 255.0).astype(np.float32)   # each 8-bit sRGB level in linear light
# What lies under the canopy (the simple cockpit, its displays and the pilot) takes the glass's dark tint: at range the
# canopy reads as that tint alone, but the flood keeps whatever lies within a voxel of the glass, and a stage would
# wear the seat's and the panels' light colours through it. Left out instead, the tub would leave the cockpit open,
# and the flood would run into the fuselage.
INSIDE = ("cockpit", "pilot", "display")
# What stands inside the engines, seen from near alone: the turbines, which would take the burner's stage's few
# triangles from the pipe that glows, and the fans at the ducts' ends
WORKS = ("turbine_", "fan_")
# The finish of all the gear shows with its doors shut: the skins of the doors. The legs and wheels fold within a voxel or
# two of them, so the flood takes those for the outside too, and they would leave the doors few of the stage's triangles
# and stand out through them once thinned
STOWED = "paint"


def sample(image, uv):
	# The nearest texel at each UV, repeating, glTF's top-left origin
	h, w, _ = image.shape
	x = np.floor(np.mod(uv[:, 0], 1.0) * w).astype(int) % w
	y = np.floor(np.mod(uv[:, 1], 1.0) * h).astype(int) % h
	return image[y, x]


CUTS = 8
INNER = np.array([[(a + k) / CUTS, (b + k) / CUTS] for a in range(CUTS) for b in range(CUTS - a) for k in (1 / 3, 2 / 3) if a + b + 2 * k < CUTS])
INNER = np.column_stack([1 - INNER.sum(1), INNER])   # the middles of a triangle's 64 equal pieces, each by its corners' weights


def spread(image, uvs):
	# The colours at triangles' corners (n, 3, 3) that fit best the paint all over each (its UVs, (n, 3, 2)), their
	# mean the paint's. Read at the corners alone, a part of few triangles took the dark seam its corners lie on for
	# the whole of it: the shut gear doors came out 7-14% too dark, the fences and blades 40%. A band at a time
	fit = INNER @ np.linalg.inv(INNER.T @ INNER)
	out = np.empty((len(uvs), 3, image.shape[2]))
	for start in range(0, len(uvs), 20000):
		some = uvs[start:start + 20000]
		found = sample(image, np.einsum("sk,tkc->tsc", INNER, some).reshape(-1, 2)).reshape(len(some), len(INNER), -1)
		out[start:start + 20000] = np.clip(np.einsum("sk,tsc->tkc", fit, found), found.min(1, keepdims=True), found.max(1, keepdims=True))
	return out


def flood(tris, voxel):
	# A flood from outside the triangles' bounding box on a grid of this size: the grid's corner, which voxels
	# the flood reaches, and the voxels each triangle passes through, with the triangle. A long thin one takes
	# tens of thousands of samples, so they go a few million at a time
	lo = tris.reshape(-1, 3).min(0) - 2 * voxel
	dims = np.ceil((tris.reshape(-1, 3).max(0) + 2 * voxel - lo) / voxel).astype(int) + 1
	solid = np.zeros(dims, bool)
	owner_points, owner = [], []
	a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
	longest = np.max(np.stack([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)]), 0)
	steps = np.clip(np.ceil(longest / (voxel * 0.5)).astype(int), 1, 400)
	for k in np.unique(steps):
		sel = np.where(steps == k)[0]
		u, v = np.meshgrid(np.arange(k + 1) / k, np.arange(k + 1) / k)
		keep = (u + v) <= 1.0 + 1e-9
		u, v = u[keep], v[keep]
		for some in np.array_split(sel, len(sel) * len(u) // 2_000_000 + 1):
			pts = a[some, None] + u[None, :, None] * (b - a)[some, None] + v[None, :, None] * (c - a)[some, None]
			cells = np.floor((pts - lo) / voxel).astype(int)
			who = np.unique(np.ravel_multi_index(np.moveaxis(cells, -1, 0), dims) + solid.size * np.arange(len(some))[:, None])
			found = np.stack(np.unravel_index(who % solid.size, dims), 1)
			solid[tuple(found.T)] = True
			owner_points.append(found)
			owner.append(some[who // solid.size])
	air = ~solid
	outside = np.zeros(dims, bool)
	outside[0, :, :] = outside[-1, :, :] = outside[:, 0, :] = outside[:, -1, :] = outside[:, :, 0] = outside[:, :, -1] = True
	outside &= air
	while True:
		grown = outside.copy()
		grown[1:] |= outside[:-1]
		grown[:-1] |= outside[1:]
		grown[:, 1:] |= outside[:, :-1]
		grown[:, :-1] |= outside[:, 1:]
		grown[:, :, 1:] |= outside[:, :, :-1]
		grown[:, :, :-1] |= outside[:, :, 1:]
		grown &= air
		if grown.sum() == outside.sum():
			break
		outside = grown
	return lo, outside, np.concatenate(owner_points), np.concatenate(owner)


def exterior(tris, voxel):
	# Which triangles touch air a flood from outside the bounding box reaches
	_, outside, cells, who = flood(tris, voxel)
	near = outside.copy()   # solid voxels with outside air beside them
	near[1:] |= outside[:-1]
	near[:-1] |= outside[1:]
	near[:, 1:] |= outside[:, :-1]
	near[:, :-1] |= outside[:, 1:]
	near[:, :, 1:] |= outside[:, :, :-1]
	near[:, :, :-1] |= outside[:, :, 1:]
	hit = near[cells[:, 0], cells[:, 1], cells[:, 2]]
	keep = np.zeros(len(tris), bool)
	keep[who[hit]] = True
	return keep


def hull(tris, voxel):
	# The solid a flood from outside leaves, as a closed surface wound outward: two triangles on each face
	# between a voxel the flood did not reach and one it did. decimate.py shapes a stage from it: the skin is
	# open (the ducts, the nozzles), so a remesh thickens it into two walls a voxel apart, which a collapse
	# pushes through each other, holes from outside
	lo, outside, _, _ = flood(tris, voxel)
	solid = ~outside
	pieces = []
	for axis in range(3):
		u, v = np.eye(3, dtype=int)[(axis + 1) % 3], np.eye(3, dtype=int)[(axis + 2) % 3]   # u x v along the axis
		others = [k for k in range(3) if k != axis]
		inner, outer = np.moveaxis(solid, axis, 0), np.moveaxis(outside, axis, 0)
		for facing, mask in ((1, inner[:-1] & outer[1:]), (-1, outer[:-1] & inner[1:])):
			found = np.argwhere(mask)
			base = np.zeros((len(found), 3), int)
			base[:, axis] = found[:, 0] + 1
			base[:, others[0]], base[:, others[1]] = found[:, 1], found[:, 2]
			square = [base, base + u, base + u + v, base + v]
			order = ((0, 1, 2), (0, 2, 3)) if facing > 0 else ((0, 2, 1), (0, 3, 2))
			for a, b, c in order:
				pieces.append(np.stack([square[a], square[b], square[c]], 1))
	return lo + np.concatenate(pieces) * voxel


def volume(tris):
	# The volume a closed surface wound outward encloses (cubic model units)
	return float(np.einsum("ij,ij->i", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])).sum() / 6)


def write(path, parts):
	# A glTF with one node and mesh per part: positions and linear vertex colours, a triangle soup
	data, views, accessors, meshes, nodes = bytearray(), [], [], [], []

	def add(array, kind, target):
		offset = len(data)
		raw = np.ascontiguousarray(array, np.float32).tobytes()
		data.extend(raw)
		while len(data) % 4:
			data.append(0)
		views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw), "target": target})
		accessor = {"bufferView": len(views) - 1, "componentType": 5126, "count": len(array), "type": kind}
		if kind == "VEC3" and target == 34962 and len(accessors) % 2 == 0:
			accessor["min"] = np.asarray(array).min(0).tolist()
			accessor["max"] = np.asarray(array).max(0).tolist()
		accessors.append(accessor)
		return len(accessors) - 1

	for name, (tris, colours) in parts.items():
		if not len(tris):
			continue
		p = add(tris.reshape(-1, 3), "VEC3", 34962)
		c = add(colours.reshape(-1, colours.shape[2]), f"VEC{colours.shape[2]}", 34962)   # three values, or a fourth: the share of the sky seen
		meshes.append({"name": name, "primitives": [{"attributes": {"POSITION": p, "COLOR_0": c}}]})
		nodes.append({"name": name, "mesh": len(meshes) - 1})
	document = {"asset": {"version": "2.0", "generator": "apps/air/tools/fa18c/stages.py"}, "scene": 0,
		"scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
		"accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(data)}]}
	text = json.dumps(document).encode()
	text += b" " * ((4 - len(text) % 4) % 4)
	out = (struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(text) + 8 + len(data)) + struct.pack("<II", len(text), 0x4E4F534A) + text
		+ struct.pack("<II", len(data), 0x004E4942) + bytes(data))
	Path(path).write_bytes(out)


def atlases(path):
	# Each material's base colour, as linear RGB: {material: (image or None, factor)}, the image
	# its baseColorTexture's (decoded once each), the factor its baseColorFactor's
	data = Path(path).read_bytes()
	length = struct.unpack_from("<I", data, 12)[0]
	gltf = json.loads(data[20:20 + length])
	binary = data[20 + length + 8:]
	decoded = {}

	def image(index):
		if index not in decoded:
			view = gltf["bufferViews"][gltf["images"][index]["bufferView"]]
			raw = binary[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]
			decoded[index] = LINEAR[np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"))]   # 8-bit sRGB through a table: a float copy of a 4096 atlas is 400 MB
		return decoded[index]

	out = {}
	for m in gltf.get("materials", []):
		pbr = m.get("pbrMetallicRoughness", {})
		texture = pbr.get("baseColorTexture", {}).get("index")
		source = gltf["textures"][texture].get("source") if texture is not None else None
		if texture is not None and source is None:
			raise ValueError(f"{path}: {m.get('name')}'s picture is packed for the graphics card and cannot be read here: give the build it was packed from")
		out[m.get("name")] = (image(source) if source is not None else None, np.array(pbr.get("baseColorFactor", [1, 1, 1, 1])[:3], float))
	return out


def surfaces(path):
	# Each material's surface picture, {material: 0 to 255 by texel}: the share of the sky it sees, its roughness and
	# how metallic it is. A material without one is matte and open to the whole sky
	data = Path(path).read_bytes()
	length = struct.unpack_from("<I", data, 12)[0]
	gltf, binary, decoded, out = json.loads(data[20:20 + length]), data[28 + length:], {}, {}
	for m in gltf.get("materials", []):
		texture = m.get("pbrMetallicRoughness", {}).get("metallicRoughnessTexture", {}).get("index")
		if texture is None:
			continue
		index = gltf["textures"][texture]["source"]
		if index not in decoded:
			view = gltf["bufferViews"][gltf["images"][index]["bufferView"]]
			start = view.get("byteOffset", 0)
			decoded[index] = np.asarray(Image.open(io.BytesIO(binary[start:start + view["byteLength"]])).convert("RGB"))
		out[m.get("name")] = decoded[index]
	return out


def posed(model, joints, drives, images, owner=None, surface=None, glass=TINT):
	# Every shown triangle of the model posed, with its UVs' colours: [(node, tris, colours, material, owner)],
	# owner the store joint above the node (owner()) or None; a part a "show" joint hides is left out. Given the
	# materials' surface pictures (surfaces()), each colour is as bright as its paint scatters light, a metal's dimmed
	# to its glint, with the share of the sky it sees after it, by which the engine dims the sky's light alone
	# (engine.ts ship_occlude); a material whose occlusion the game does not read (no picture) sees the whole sky
	posing = mod.pose(joints, drives)
	worlds = model.worlds(posing)
	out = []
	for i, node in enumerate(model.nodes):
		if node["mesh"] is None or i not in worlds or hidden(model, posing, i):
			continue
		W = worlds[i]
		for (tris, material), uv in zip(model.meshes[node["mesh"]], model.uvs[node["mesh"]]):
			placed = tris @ W[:3, :3].T + W[:3, 3]
			n = len(tris)
			image, factor = images.get(material, (None, np.ones(3)))
			if material in ("glass", "windscreen") or material in INSIDE:
				colours = np.broadcast_to(glass, (n, 3, 3)).copy()
			elif material in FLAT:
				colours = np.broadcast_to(np.array(FLAT[material]), (n, 3, 3)).copy()
			elif image is not None and uv is not None:
				colours = spread(image, uv.reshape(n, 3, 2)) * factor
			else:
				colours = np.broadcast_to(factor, (n, 3, 3)).copy()
			if surface is not None:
				seen = spread(surface[material], uv.reshape(n, 3, 2)) / 255 if material in surface and material not in INSIDE and uv is not None else np.broadcast_to([1.0, 1.0, 0.0], (n, 3, 3))
				colours = np.concatenate([colours * (1 - seen[:, :, 2:] * (1 - GLINT)), seen[:, :, :1]], 2)
			out.append((node["name"], placed, colours, material, owner(i) if owner else None))
	return out


def hidden(model, posing, i):
	# Whether a "show" joint at or above node i hides it
	while i is not None:
		name = model.nodes[i]["name"]
		if name in posing and posing[name][0] == "show" and posing[name][2] <= 0.5:
			return True
		i = model.nodes[i]["parent"]
	return False


def owners(model, joints):
	# The store joint at or above each node (a "show" joint on the stores drive), or None
	stores = {name for name, j in joints.items() if j.get("motion") == "show" and j.get("drive") == "stores"}

	def owner(i):
		while i is not None:
			if model.nodes[i]["name"] in stores:
				return model.nodes[i]["name"]
			i = model.nodes[i]["parent"]
		return None
	return owner


def joined(pieces):
	# (tris, colours) of a list of (tris, colours), empty when there are none
	if not pieces:
		return np.zeros((0, 3, 3)), np.zeros((0, 3, 3))
	return np.concatenate([t for t, _ in pieces]), np.concatenate([c for _, c in pieces])


def mean(tris, colours):
	# The triangles' mean colour, each by its area
	area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
	return (colours.mean(1) * area[:, None]).sum(0) / max(area.sum(), 1e-9)


def build(model_path, points_path, parts_path, pose_path, stowed=None, **look):
	# stowed names the one finish that shows of the gear folded behind shut doors, None where a jet's legs or wheels show too; look, what posed() takes beside the pose
	model = mod.Model(model_path)
	joints = mod.joints(json.loads(Path(points_path).read_text()))
	images = atlases(model_path)
	owner = owners(model, joints)
	# every store part shown, so each is cut; the engine shows those the loadout hangs
	up = posed(model, joints, {"stores": 1}, images, owner, **look)
	down = posed(model, joints, {"stores": 1, "gear": 1}, images, owner, **look)
	if [p[0] for p in up] != [p[0] for p in down]:
		raise ValueError("stages: the gear-up and gear-down poses show different parts")
	groups = {"airframe": [], "up": [], "down": [], "burner": []}
	stores = {}
	pose = {"up": [], "down": []}
	for (name, tu, cu, material, store), (_, td, cd, _, _) in zip(up, down):
		for key, tris in (("up", tu), ("down", td)):
			pose[key].append({"name": name, "material": material, "store": store, "positions": tris.reshape(-1).tolist(), "indices": None})
		if store:
			if np.abs(tu - td).max() > 1e-5:
				raise ValueError(f"stages: store part {store} moves with the gear")
			stores.setdefault(store, []).append((tu, cu))
		elif name.startswith(WORKS):
			continue
		elif material == "burner":
			groups["burner"].append((tu, cu))
		elif np.abs(tu - td).max() > 1e-5:
			if stowed is None or material == stowed:
				groups["up"].append((tu, cu))
			groups["down"].append((td, cd))
		else:
			groups["airframe"].append((tu, cu))
	whole = {k: joined(v) for k, v in groups.items()}
	parts = {}
	keep = {}
	# the airframe and the gear flooded without the loadout, so a clean jet stays closed where a pylon meets it
	for gear in ("up", "down"):
		frame = np.concatenate([whole["airframe"][0], whole[gear][0]])
		outside = exterior(frame, VOXEL)
		n = len(whole["airframe"][0])
		keep["airframe"] = keep.get("airframe", np.zeros(n, bool)) | outside[:n]
		keep[gear] = outside[n:]
	for k in ("airframe", "up", "down"):
		tris, colours = whole[k]
		parts[k] = (tris[keep[k]], colours[keep[k]])
		print(f"stages: {k}: {keep[k].sum()} of {len(keep[k])} triangles face the outside")
	parts["burner"] = whole["burner"]
	# the solids decimate.py shapes the airframe's stage and the far silhouette from: the airframe alone, its
	# wells open for the gear's parts to fill, and the airframe with the gear up, closed
	for name, tris in (("hull", whole["airframe"][0]), ("outline", np.concatenate([whole["airframe"][0], whole["up"][0]]))):
		shape = hull(tris, VOXEL)
		parts[name] = (shape, np.full((len(shape), 3, 3), 0.5, np.float32))
		print(f"stages: {name}: {len(shape)} triangles, {volume(shape):.1f} cubic metres")
	# each store part flooded with itself and the airframe round it alone (within WINDOW), gear up: a face
	# inside the part or against the skin is never seen, whatever else the loadout hangs, but one against
	# another part may be (a launcher's rail with no round, a rack under no tank)
	for name, pieces in sorted(stores.items()):
		tris, colours = joined(pieces)
		corners = tris.reshape(-1, 3)
		lo, hi = corners.min(0) - WINDOW, corners.max(0) + WINDOW
		around = np.concatenate([whole["airframe"][0], whole["up"][0]])
		near = ((around >= lo) & (around <= hi)).all(axis=2).any(axis=1)
		outside = exterior(np.concatenate([around[near], tris]), VOXEL / 2)
		mine = outside[near.sum():]
		parts[name] = (tris[mine], colours[mine])
		print(f"stages: {name}: {mine.sum()} of {len(mine)} triangles face the outside")
	pose["colours"] = {name: mean(*part).tolist() for name, part in parts.items() if name not in ("hull", "outline")}   # farcheck.py holds each stage to them
	write(parts_path, parts)
	Path(pose_path).write_text(json.dumps(pose))
	print(f"stages: wrote {parts_path} and {pose_path}")


def skin(path):
	# A round's whole model at rest, coloured and flooded: the triangles that face the outside, their colours, and how many it has in all
	tris, colours = joined([(t, c) for _, t, c, _, _ in posed(mod.Model(path), {}, {}, atlases(path))])
	mine = exterior(tris, ROUND)
	return tris[mine], colours[mine], len(mine)


def rounds(parts_path, models):
	# Each round's outside, one part named for its file (aim9m.glb: aim9m)
	parts = {}
	for path in models:
		tris, colours, whole = skin(path)
		name = Path(path).stem
		parts[name] = (tris, colours)
		print(f"stages: {name}: {len(tris)} of {whole} triangles face the outside")
	write(parts_path, parts)
	print(f"stages: wrote {parts_path}")


if __name__ == "__main__":
	if sys.argv[1] == "rounds":
		rounds(sys.argv[2], sys.argv[3:])
	else:
		build(*sys.argv[1:5], STOWED, surface=surfaces(sys.argv[1]), glass=CANOPY)
