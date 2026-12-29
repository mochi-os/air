# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Paints the H125 build.py made (claude/plans/air-h125.md, Contract): its faces
# are laid on three sheets (../sheets.py), the skin's, the parts' and the cabin
# trim's, each texel painted from where it lies on the aircraft, with how much of
# the sky it sees traced by Blender (../occlude.py). Lines and lettering cut into
# the skin stay as sharp as their faces: each wears one flat patch of the parts'
# sheet. Glass, lamps, mirrors and displays keep materials of their own, for the
# engine. The white paint takes the scheme's red and dark lines (livery.py), and
# clear faces are added for the player's registration, after the shading so they
# cast none. With the cockpit's model to look past, the faces are laid in fewer
# triangles and those nobody can see left out (unseen.py). numpy and Pillow; the
# nodes and shape keys are the plain build's.
#
# usage: python3 -I paint.py PLAIN.glb OUT.glb [--points PLAIN.json --cockpit COCKPIT.glb] [--skin TEXELS] [--parts TEXELS] [--trim TEXELS] [--draft] [--cache DIR] [--scratch DIR] [--keep DIR]
import json
import os
import shutil
import struct
import sys
import tempfile
import time
import types
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np  # noqa: E402

import brush as B  # noqa: E402
import check  # noqa: E402
import discs  # noqa: E402
from glb import Model  # noqa: E402
import livery  # noqa: E402
import sheets  # noqa: E402
import unseen  # noqa: E402

LAYOUT = json.loads((HERE / "layout.json").read_text())
FINISHES = {name: f for name, f in LAYOUT["finishes"].items() if isinstance(f, dict)}
# what keeps a material of its own: seen through, lit, mirrored, drawn on, or seen from both sides
OWN = ("glass", "tinted", "mirror", "lamp", "port", "starboard", "tail", "strobe", "display")
# what is cut into the skin or too small to shade: one flat patch each
PATCHED = ("seam", "gap", "black", "danger", "silver", "white", "soot", "clip_yellow", "clip_red", "clip_blue", "screen")
INSIDE = ("lining", "post", "spine")      # what lines the cabin, which the game lights as it does the cockpit
SKIN = ("airframe", "tail", "door_front_right", "door_rear_right", "door_front_left", "door_rear_left", "door_hold_right", "door_hold_left")
REACH, SAMPLES = 1.0, 64   # metres; rays a texel
OPEN = ("door_hold_right", "door_hold_left", "door_hold_rear")      # their insides are seen only when they stand open
STEEP = 0.77   # the cosine of the most a face of the skin leans from its island, where a texel covers 1.3 times as much one way as the other


def linear(srgb):
	return np.array([c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in srgb)], np.float32)


def gather(model):
	# Every face at rest in the aircraft's axes, and what it wears
	soup, names = sheets.Soup(), {i: n["name"] for i, n in enumerate(model.document["nodes"])}
	for i in model.place:
		parent = model.parent[i]
		soup.nodes[names[i]] = (names[parent] if parent is not None else None, tuple(model.place[i]))
	places, normals, soup.finish = [], [], []
	for i, finish, corners, turned, _ in model.pieces:
		count = len(corners) // 3
		places.append((corners + model.place[i]).reshape(-1, 3, 3))
		normals.append(turned.reshape(-1, 3, 3))
		soup.node += [names[i]] * count
		soup.finish += [finish] * count
		soup.wears += [finish if finish in OWN else "patch" if finish in PATCHED else "skin" if names[i] in SKIN and finish == "paint" else "trim" if finish in INSIDE else "parts"] * count
	# the patches: a square of each, far off, where it sees the whole sky
	for k, finish in enumerate(PATCHED):
		x = 100 + k
		a, b, c, d = ((x, 0, 0), (x, 0, 0.02), (x + 0.02, 0, 0.02), (x + 0.02, 0, 0))
		places.append(np.array([[a, b, c], [a, c, d]], float))
		normals.append(np.tile((0.0, 1.0, 0.0), (2, 3, 1)))
		soup.node += ["patches"] * 2
		soup.finish += [finish] * 2
		soup.wears += ["parts"] * 2
	soup.nodes["patches"] = (None, (0, 0, 0))
	soup.places, soup.normals = np.concatenate(places), np.concatenate(normals)
	soup.paint = soup.finish
	return soup


def islands(soup, sizes, piece):
	# The sheets' islands, the skin's faces that lie too steep in theirs for a line across them to be drawn clean taken out into others
	skin, (flat, size) = np.array(soup.wears) == "skin", sheets.flats(soup)
	for _ in range(20):
		index, count = sheets.islands(soup, sizes, piece)
		way = np.stack([np.bincount(index[index >= 0], (flat[:, k] * size)[index >= 0], count) for k in range(3)], 1)
		way /= np.linalg.norm(way, axis=1)[:, None]
		steep = skin & (index >= 0) & ((flat * way[index]).sum(1) < STEEP)
		if not steep.any():
			return index, count
		piece = piece + 2 * steep
	raise ValueError(f"{steep.sum()} of the skin's faces lie steep in every island")


def lay(soup, sizes):
	# Each face's place on its sheet, and the metres a texel covers there
	wears, finish = np.array(soup.wears), np.array(soup.finish)
	# the trim no seat sees is painted coarsely: behind the cabin's rear wall, over its ceiling, under its floor
	middle = soup.places.mean(1)
	unseen = (finish == "lining") & (np.array(soup.node) != "cockpit") & ((middle[:, 0] < 0.4) | (middle[:, 1] < -0.56) | ((middle[:, 0] < 1.4) & (middle[:, 1] > 0.72)))
	index, count = islands(soup, tuple(sizes), unseen.astype(int))
	corners, boxes = sheets.spread(soup, index, count)
	first = np.zeros(count, int)
	first[index[index >= 0]] = np.flatnonzero(index >= 0)
	share = np.array([LAYOUT["sheets"]["share"].get(f, 1.0) for f in finish[first]])
	share[np.array(soup.node)[first] == "patches"] = 1.6   # wide enough that no smaller picture mixes them
	share[unseen[first]] = 0.15
	texel = np.ones(len(index), np.float32)
	soup.uv, soup.island = np.zeros((len(index), 3, 2)), index
	for name, size in sizes.items():
		faces, mine = np.flatnonzero(wears == name), np.flatnonzero(wears[first] == name)
		soup.uv[faces], scale, used = sheets.laid(corners, boxes, index, mine, faces, share, size)
		texel[faces] = 1 / (scale * share[index[faces]])
		print(f"{name}: {len(faces)} triangles, {len(mine)} islands, {1000 / scale:.2f} mm a texel at {size}, {used:.0%} of the sheet", flush=True)
	for f in PATCHED:
		patch = np.flatnonzero((finish == f) & (np.array(soup.node) == "patches"))
		soup.uv[(finish == f) & (wears == "patch")] = soup.uv[patch].reshape(-1, 2).mean(0)
	return texel


class Studs:
	# The heads of rivets and screws: rows of them along lines on the skin
	# (layout.json rivets), found by the cell each lies in
	CELL = 0.012

	def __init__(self, rows):
		heads = []
		for row in rows:
			line = np.array(row["line"], float)
			line = np.stack([3320 - line[:, 0], line[:, 2] - 1500, line[:, 1]], 1) / 1000
			for side in (1, -1) if row.get("both", True) else (1,):
				p = line * (1, 1, side)
				along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
				at = np.linspace(0, along[-1], max(int(round(along[-1] / (row["spacing"] / 1000))), 1) + 1)
				heads.append(np.column_stack([*(np.interp(at, along, p[:, k]) for k in range(3)), np.full(len(at), row.get("radius", 3.2) / 1000)]))
		self.heads = np.concatenate(heads) if heads else np.zeros((0, 4))
		cell = np.floor(self.heads[:, :3] / self.CELL).astype(np.int64)
		steps = np.stack(np.meshgrid(*[(-1, 0, 1)] * 3), -1).reshape(-1, 3)
		self.keys = self.number((cell[:, None] + steps).reshape(-1, 3))
		self.which = np.repeat(np.arange(len(self.heads)), 27)
		order = np.argsort(self.keys, kind="stable")
		self.keys, self.which = self.keys[order], self.which[order]

	@staticmethod
	def number(cell):
		return (cell[:, 0] + 4000) * 64000000 + (cell[:, 1] + 4000) * 8000 + cell[:, 2] + 4000

	def near(self, where, normal):
		# How far each place is from the nearest head's middle along the skin,
		# and that head's radius: a row may lie a little off the skin it was cast on
		far, radius = np.full(len(where), 1.0, np.float32), np.full(len(where), 0.003, np.float32)
		if not len(self.heads):
			return far, radius
		key = self.number(np.floor(where / self.CELL).astype(np.int64))
		start, stop = np.searchsorted(self.keys, key), np.searchsorted(self.keys, key, "right")
		for step in range(int((stop - start).max(initial=0))):
			m = np.flatnonzero(start + step < stop)
			h = self.heads[self.which[start[m] + step]]
			d = where[m] - h[:, :3]
			off = np.einsum("ij,ij->i", d, normal[m])
			d = np.where(np.abs(off) < 0.012, np.sqrt(np.maximum((d**2).sum(1) - off**2, 0)), 1.0)
			nearer = d < far[m]
			far[m[nearer]], radius[m[nearer]] = d[nearer], h[nearer, 3]
		return far, radius


def brush(soup):
	names = sorted(set(soup.finish))
	kind = np.array([names.index(f) for f in soup.finish])
	tone = np.stack([linear(FINISHES[n]["colour"]) for n in names])
	rough = np.array([FINISHES[n].get("rough", 0.5) for n in names], np.float32)
	metal = np.array([FINISHES[n].get("metal", 0.0) for n in names], np.float32)
	# how far each finish strays: its colour, its roughness, and over what length
	stray = np.array([(0.012, 0.03, 0.35) if n in ("paint", "skid") else (0.06, 0.08, 0.05) if n in ("metal", "steel", "exhaust", "composite") else (0.03, 0.05, 0.08) for n in names], np.float32)
	flat = np.array([n in PATCHED for n in names])
	skin = np.array([w == "skin" for w in soup.wears])
	studs = Studs(LAYOUT.get("rivets", {}).get("rows", ()))
	scheme, lines = LAYOUT["livery"], livery.Livery(LAYOUT["livery"])
	coats = [(linear(scheme[n]["colour"]), scheme[n].get("rough", 0.3), scheme[n].get("metal", 0.0)) for n in ("red", "line")]
	dressed = np.array([f == "paint" and n not in scheme["plain"] for f, n in zip(soup.finish, soup.node)])

	def lay_(y, x, t, where, normal, sky, texel):
		k = kind[t]
		colour, r, m = tone[k].copy(), rough[k].copy(), metal[k].copy()
		relief = np.zeros(len(t), np.float32)
		worn = ~flat[k]
		on = np.flatnonzero(dressed[t])
		if len(on):
			shares = lines.shares(3320 - where[on, 0] * 1000, 1500 + where[on, 1] * 1000, -normal[on, 0], normal[on, 1], texel[on] * 1000)
			bare = 1 - sum(shares)
			colour[on] = colour[on] * bare[:, None] + sum(tone_ * share[:, None] for (tone_, _, _), share in zip(coats, shares))
			r[on] = r[on] * bare + sum(rough_ * share for (_, rough_, _), share in zip(coats, shares))
			m[on] = m[on] * bare + sum(metal_ * share for (_, _, metal_), share in zip(coats, shares))
		broad, fine = B.noise(where, 0.6, 11), B.noise(where, 0.03, 12)
		change = np.where(worn, stray[k, 0] * (0.65 * broad + 0.35 * fine), 0)
		colour *= (1 + change)[:, None]
		r += np.where(worn, stray[k, 1] * (0.5 * broad + 0.5 * fine), 0)
		on = np.flatnonzero(skin[t])
		if len(on):
			far, radius = studs.near(where[on], normal[on])
			size = np.maximum(texel[on], 1e-4)
			head = B.covered_at(far - radius, size)
			rim = B.covered_at(np.abs(far - radius) - 0.0004, size)
			relief[on] += 0.0003 * np.sqrt(np.clip(1 - (far / np.maximum(radius, 1e-4)) ** 2, 0, 1))
			colour[on] *= (1 - 0.16 * np.clip(rim, 0, 1) - 0.03 * head)[:, None]
		return colour, np.clip(r, 0.02, 1), m, relief
	return lay_


def write(model, soup, pictures, path):
	# The plain build's document with its faces laid on the sheets
	old, data = model.document, bytearray()
	new = {k: old[k] for k in ("asset", "scene", "scenes", "nodes")}
	new = json.loads(json.dumps(new))
	new.update(meshes=[], materials=[], accessors=[], bufferViews=[], buffers=[{}])
	new["asset"]["generator"] = "apps/air/tools/h125/paint.py"

	def view(raw, target=None):
		data.extend(b"\0" * (-len(data) % 4))
		new["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), **({"target": target} if target else {})})
		data.extend(raw)
		return len(new["bufferViews"]) - 1

	def accessor(array, shape, target, bounds=False):
		component = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123}[array.dtype]
		entry = {"bufferView": view(array.tobytes(), target), "componentType": component, "count": len(array), "type": shape}
		if bounds:
			entry.update(min=array.min(0).tolist(), max=array.max(0).tolist())
		new["accessors"].append(entry)
		return len(new["accessors"]) - 1

	numbers = {}
	def material(name):
		if name in numbers:
			return numbers[name]
		numbers[name] = len(new["materials"])
		if name not in pictures:
			new["materials"].append(next(m for m in old["materials"] if m["name"] == name))
			return numbers[name]
		textures = []
		for ending, file in zip(("", "_surface", "_normal"), pictures[name]):
			new.setdefault("images", []).append({"name": f"{name}{ending}", "mimeType": "image/jpeg", "bufferView": view(Path(file).read_bytes())})
			new.setdefault("samplers", [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}])
			new.setdefault("textures", []).append({"sampler": 0, "source": len(new["images"]) - 1})
			textures.append(len(new["textures"]) - 1)
		new["materials"].append({"name": name, "pbrMetallicRoughness": {"baseColorTexture": {"index": textures[0]}, "metallicRoughnessTexture": {"index": textures[1]}},
			"occlusionTexture": {"index": textures[1]}, "normalTexture": {"index": textures[2]}})
		return numbers[name]

	by = {}   # each node's corners by the material they end up in
	number, node = {n["name"]: i for i, n in enumerate(old["nodes"])}, np.array(soup.node)
	wears = np.array(["parts" if w == "patch" else w for w in soup.wears])
	first = np.r_[0, np.cumsum([len(p[2]) // 3 for p in model.pieces])]   # the number of each piece's first triangle
	bent = {}
	for k, (i, _, places, _, targets) in enumerate(model.pieces):
		if targets:
			bent.setdefault(i, []).append((first[k], np.concatenate([a for t in targets for a in t], 1).reshape(len(places) // 3, 3, -1)))
	for name in dict.fromkeys(soup.node):
		if name == "patches":
			continue
		i, mine = number[name], np.flatnonzero(node == name)
		columns = np.concatenate([soup.places[mine] - model.place[i], soup.normals[mine], soup.uv[mine]], 2)
		if i in bent:   # the triangles a shape key moves are the plain build's own, by number
			tags, moves = np.array([int(soup.patch[t]) for t in mine.tolist()]), None
			for start, by_triangle in bent[i]:
				moves = np.zeros((len(mine), 3, by_triangle.shape[2])) if moves is None else moves
				here = (tags >= start) & (tags < start + len(by_triangle))
				moves[here] = by_triangle[tags[here] - start]
			columns = np.concatenate([columns, moves], 2)
		columns = columns.astype(np.float32)
		for worn in sorted(set(wears[mine])):
			by[i, worn] = [columns[wears[mine] == worn].reshape(-1, columns.shape[2])]
	for i, n in enumerate(new["nodes"]):
		if "mesh" not in n:
			continue
		mesh = {k: v for k, v in old["meshes"][old["nodes"][i]["mesh"]].items() if k != "primitives"}
		mesh["primitives"] = []
		for (j, name), blocks in sorted(by.items()):
			if j != i:
				continue
			corners = np.concatenate(blocks)
			corners[:, 3:6] = np.round(corners[:, 3:6], 4)
			corners += 0.0   # no negative noughts
			points, index = np.unique(corners, axis=0, return_inverse=True)
			attributes = {"POSITION": accessor(points[:, :3].copy(), "VEC3", 34962, True), "NORMAL": accessor(points[:, 3:6] / np.maximum(np.linalg.norm(points[:, 3:6], axis=1), 1e-9)[:, None], "VEC3", 34962)}
			if name in pictures:
				attributes["TEXCOORD_0"] = accessor(points[:, 6:8].copy(), "VEC2", 34962)
			primitive = {"attributes": attributes, "indices": accessor(index.ravel().astype(np.uint16 if len(points) < 65536 else np.uint32), "SCALAR", 34963), "material": material(name)}
			if points.shape[1] > 8:
				primitive["targets"] = [{"POSITION": accessor(points[:, k:k + 3].copy(), "VEC3", 34962, True), "NORMAL": accessor(points[:, k + 3:k + 6].copy(), "VEC3", 34962)} for k in range(8, points.shape[1], 6)]
			mesh["primitives"].append(primitive)
		n["mesh"] = len(new["meshes"])
		new["meshes"].append(mesh)
	places, normals, uv = livery.registration(model, LAYOUT["livery"]["registration"])
	new["materials"].append({"name": "registration", "alphaMode": "BLEND", "pbrMetallicRoughness": {"baseColorFactor": [*(round(float(v), 5) for v in linear(LAYOUT["livery"]["line"]["colour"])), 0], "metallicFactor": 0, "roughnessFactor": LAYOUT["livery"]["line"]["rough"]}})
	attributes = {"POSITION": accessor(places, "VEC3", 34962, True), "NORMAL": accessor(normals, "VEC3", 34962), "TEXCOORD_0": accessor(uv, "VEC2", 34962)}
	new["meshes"].append({"name": "registration", "primitives": [{"attributes": attributes, "indices": accessor(np.arange(len(places), dtype=np.uint16), "SCALAR", 34963), "material": len(new["materials"]) - 1}]})
	new["nodes"].append({"name": "registration", "mesh": len(new["meshes"]) - 1})
	new["scenes"][0]["nodes"].append(len(new["nodes"]) - 1)
	# what the turning rotors are seen as, from either side
	new["materials"].append({"name": "rotor_disc", "alphaMode": "BLEND", "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.6}})
	for name, (frame, (points, bent, faces, cover, worn)) in (("rotor_main_disc", discs.main_disc(LAYOUT["rotor"])), ("rotor_tail_disc", discs.tail_disc(LAYOUT["tail_rotor"]))):
		engine = lambda v: (np.stack([-v[..., 0], v[..., 2], v[..., 1]], -1) / 1000).astype(np.float32)   # about the hub, where its node is
		tone = {n: linear(LAYOUT["finishes"][n]["colour"]) for n in set(worn)}
		colours = np.column_stack([[tone[n] for n in worn], cover]).astype(np.float32)
		up = np.repeat(engine(frame.axis * 1000)[None], len(points), 0)
		attributes = {"POSITION": accessor(np.tile(engine(points), (2, 1)), "VEC3", 34962, True), "NORMAL": accessor(np.concatenate([up, -up]), "VEC3", 34962), "COLOR_0": accessor(np.tile(colours, (2, 1)), "VEC4", 34962)}
		mesh = {"name": name, "primitives": [{"attributes": attributes, "indices": accessor(np.concatenate([faces, faces[:, ::-1] + len(points)]).ravel().astype(np.uint16), "SCALAR", 34963), "material": len(new["materials"]) - 1}]}
		if bent.any():
			mesh["primitives"][0]["targets"] = [{"POSITION": accessor(np.tile(engine(bent), (2, 1)), "VEC3", 34962, True)}]
			mesh.update(weights=[0], extras={"targetNames": ["cone"]})
		next(n for n in new["nodes"] if n["name"] == name)["mesh"] = len(new["meshes"])
		new["meshes"].append(mesh)
	data.extend(b"\0" * (-len(data) % 4))
	new["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(new, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x004E4942) + bytes(data))
	print(f"{path}: {len(soup.node)} triangles, {len(new['nodes'])} nodes, {sum(len(m['primitives']) for m in new['meshes'])} primitives, {os.path.getsize(path) / 1e6:.1f} MB")


def opened(craft, solid, light, sizes, options):
	"""The light on the insides of the holds' doors, laid into the sheets' (light), as the doors stand open. Shut, where nobody sees them, no light reaches them."""
	node, drives = np.array(solid.node), {craft.data["joints"][n]["drive"]: 1 for n in OPEN}
	apart = types.SimpleNamespace(places=solid.places.copy(), normals=solid.normals.copy(), uv=solid.uv, node=solid.node, wears=np.full(len(node), "", object), island=np.zeros(len(node), int))
	for name in OPEN:
		mine, i = np.flatnonzero(node == name), craft.number[name]
		p = solid.places[mine]
		middle, out = p.mean(1), np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
		out /= np.maximum(np.linalg.norm(out, axis=1), 1e-12)[:, None]
		deep = [check.SKIN.distance(q[:, 0], np.abs(q[:, 1]), q[:, 2]) for q in (check.millimetres(middle), check.millimetres(middle + 0.01 * out))]
		apart.wears[mine[(deep[1] - deep[0] < -5) & (np.array(solid.wears, object)[mine] == "trim")]] = "trim"
		turn, place = craft.stands(i, drives)
		apart.places[mine], apart.normals[mine] = (p - craft.model.place[i]) @ turn.T + place, solid.normals[mine] @ turn.T
	size = sizes["trim"]
	key, bake = sheets.occlusion(apart, {"trim": (size // 2, size // 2)}, np.isin(node, OPEN), REACH, SAMPLES, options.get("scratch"))
	made = sheets.kept(options.get("cache"), "opened", key, bake)["trim"]
	light["trim"] = np.where(sheets.raster(apart, "trim", (size, size))[1] >= 0, np.repeat(np.repeat(made, 2, 0), 2, 1), light["trim"])


def main():
	words, options = sys.argv[1:], {}
	for name in ("skin", "parts", "trim", "cache", "scratch", "keep", "points", "cockpit"):
		if f"--{name}" in words:
			i = words.index(f"--{name}")
			options[name] = words[i + 1]
			del words[i:i + 2]
	draft = "--draft" in words
	source, target = [Path(w).resolve() for w in words if w != "--draft"]
	target.unlink(missing_ok=True)
	began = time.time()
	sizes = {"skin": int(options.get("skin", 2048 if draft else 4096)), "parts": int(options.get("parts", 1024 if draft else 2048)), "trim": int(options.get("trim", 1024 if draft else 2048))}
	model = Model(source)
	soup = gather(model)
	print(f"{time.time() - began:.0f} s: {len(soup.node)} triangles gathered", flush=True)
	shown = np.ones(len(soup.node), bool)
	if "cockpit" in options:
		unseen.thinner(model, soup, options.get("scratch"))
		print(f"{time.time() - began:.0f} s: {len(soup.node)} triangles after thinning", flush=True)
		shown = unseen.kept(check.Craft(source, options["points"]), soup, options["cockpit"], options.get("cache"), options.get("scratch"))
		whole = types.SimpleNamespace(places=soup.places, normals=soup.normals, node=soup.node)
		unseen.left(soup, shown)
		print(f"{time.time() - began:.0f} s: {len(soup.node)} triangles seen", flush=True)
	else:
		unseen.tagged(model, soup)
	texel = lay(soup, sizes)
	sky = None
	if not draft:
		solid = soup
		if not shown.all():   # what nobody sees still stands in the light's way
			solid = types.SimpleNamespace(places=whole.places, normals=whole.normals, node=whole.node, uv=np.zeros((len(shown), 3, 2)), wears=np.full(len(shown), "", object))
			solid.uv[shown], solid.wears[shown] = soup.uv, soup.wears
		half = {n: (s // 2, s // 2) for n, s in sizes.items()}
		still = {"airframe", "patches", *LAYOUT["sheets"]["still"]}
		key, bake = sheets.occlusion(solid, half, np.array([n not in still for n in solid.node]), REACH, SAMPLES, options.get("scratch"))
		sky = {n: np.repeat(np.repeat(v, 2, 0), 2, 1) for n, v in sheets.kept(options.get("cache"), "occlusion", key, bake).items()}
		if "points" in options:
			opened(check.Craft(source, options["points"]), solid, sky, sizes, options)
		print(f"{time.time() - began:.0f} s: shaded", flush=True)
	with tempfile.TemporaryDirectory(dir=options.get("scratch")) as folder:
		# the surface at 100: its blue is the metalness, and at 90 a steel of one value blotched by a tenth either way
		made = sheets.pictures(soup, {n: (s, s) for n, s in sizes.items()}, texel, sky, {n: lambda: brush(soup) for n in sizes}, linear(FINISHES["paint"]["colour"]), folder, quality=(94, 100, 95), fill=True)
		if "keep" in options:
			for files in made.values():
				for f in files:
					shutil.copy(f, options["keep"])
		print(f"{time.time() - began:.0f} s: painted", flush=True)
		write(model, soup, made, target)


if __name__ == "__main__":
	main()
