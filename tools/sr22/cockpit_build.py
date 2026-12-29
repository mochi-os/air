# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the SR22's and SR22T's cockpit (cockpit.py) as the game reads one (web/src/game/cockpit.ts): a skinned mesh for each material,
# every control a bone at its hinge, laid on three sheets, shaded (../occlude.py, which runs Blender) and painted, with its points file
# beside it. One file serves both aircraft.
#
# usage: python3 -I cockpit_build.py OUT.glb OUT.json [--draft] [--cache DIR] [--scratch DIR]
#   --draft: sheets a quarter of their size and no occlusion, for a look
import itertools, json, math, os, struct, sys, tempfile, time, types
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np  # noqa: E402

import brush as B  # noqa: E402
import cockpit  # noqa: E402
import exterior  # noqa: E402
import fewer  # noqa: E402
import sheets  # noqa: E402
import unseen  # noqa: E402
from build import STEP, bled, evened  # noqa: E402

INCH = 0.0254
SIZE = 4096
MESHES = {"cockpit": "panels", "cockpit_shell": "panels_shell", "cockpit_seat": "panels_seat", "display": "screens", "lights": "lenses"}   # each material's mesh, as the game knows it
PLAIN = {"screen": "display", "lens": "lights"}
SHEET = {"hood": "cockpit_shell", "trim": "cockpit_shell", "footwell": "cockpit_shell", "seat": "cockpit_seat", "seats": "cockpit_seat"}   # by region; the rest is worked by hand
WEIGHT = {"dark": 0.35, "headliner": 0.45, "carpet": 0.6, "speckle": 0.6, "footwell": 0.6, "hood": 0.8}   # a finish's or a region's share of its sheet's density
AROUND = ("stick_", "seat_", "armrest")   # what a hand reaches round
VARIANTS = {"sr22": ["variant_sr22"], "sr22t": ["variant_sr22t"]}   # what only one of the two has, by the joint that shows it
REACH, SAMPLES = 1.6, 64
SEWN = 0.7   # of the sky the leather beside it sees, what a line of stitching drawn down into it sees: a guess
OFF = 0.0001   # metres a surface may move as its triangles are thinned: under a pixel from the seat, looked at closely
SMOOTH = float(np.cos(np.radians(32)))

# --- paint ------------------------------------------------------------------------------------
# each finish's surface: grain (its pitch in inches, how much it lightens and darkens, its depth in metres), a weave (its pitch, how dark
# between the threads, its depth), and how far its edges are rubbed on an aircraft a year or two old
GRAIN = {"trim": (0.035, 0.1, 5e-5), "hood": (0.05, 0.12, 8e-5), "leather": (0.06, 0.05, 4e-5), "charcoal": (0.06, 0.08, 4e-5), "rubber": (0.03, 0.06, 3e-5), "speckle": (0.05, 0.22, 3e-5), "bezel": (0.02, 0.05, 1e-5),
	"black": (0.02, 0.05, 1e-5), "headliner": (0.04, 0.05, 6e-5), "brushed": (0.015, 0.05, 0.0), "carpet": (0.09, 0.3, 4e-4)}
WEAVE = {"belt": (0.06, 0.35, 1.2e-4)}
WORN = {"knob": 0.25, "key": 0.2, "black": 0.15, "bezel": 0.12, "red": 0.15, "screw": 0.35, "silver": 0.15, "leather": 0.15}
DUST = np.array([0.2, 0.185, 0.16], np.float32)


def creases(soup):
	"""By triangle, which of its edges are sharp and stand out: where a hand rubs."""
	t = soup.places
	index = sheets.welded(soup)
	n, _ = sheets.flats(soup)
	middle, out = t.mean(1), np.zeros((len(t), 3), bool)
	a, b = index.reshape(-1).astype(np.int64), np.roll(index, -1, 1).reshape(-1).astype(np.int64)
	key = np.minimum(a, b) * (int(index.max()) + 1) + np.maximum(a, b)
	order = np.argsort(key, kind="stable")
	same = np.flatnonzero(key[order[1:]] == key[order[:-1]])
	i, j = order[same], order[same + 1]
	f, g = i // 3, j // 3
	sharp = ((n[f] * n[g]).sum(1) < SMOOTH) & (((middle[g] - middle[f]) * n[f]).sum(1) < 0)
	out.reshape(-1)[i[sharp]] = True
	out.reshape(-1)[j[sharp]] = True
	return out


def brush(soup):
	names = sorted(set(soup.paint))
	number = np.array([names.index(f) for f in soup.paint])
	rows = [cockpit.FINISHES[f] for f in names]
	base, rough_, metal_ = np.array([r[0] for r in rows], np.float32), np.array([r[1] for r in rows], np.float32), np.array([r[2] for r in rows], np.float32)
	worn = np.array([WORN.get(f, 0.0) for f in names], np.float32)
	pitch, tone, deep = (np.array([GRAIN.get(f, (0.03, 0.0, 0.0))[i] for f in names], np.float32) for i in range(3))
	edge = creases(soup)

	def lay(y, x, t, where, normal, sky, texel):
		k, wide = number[t], np.clip(texel / INCH, 1e-4, None)   # inches a texel
		colour, rough, metal, relief = base[k].copy(), rough_[k].copy(), metal_[k].copy(), np.zeros(len(t), np.float32)
		cloud, fine = B.noise(where, 3.0 * INCH, 21), B.noise(where, 0.4 * INCH, 22)
		# the grain, as far as the sheet holds it: a texel coarser than half its pitch shows none
		grain = B.noise(where / (pitch[k] * INCH)[:, None], 1.0, 23)
		held = np.clip(2 - 2 * wide / pitch[k], 0, 1)
		colour *= (1 + 0.03 * cloud + 0.03 * fine + tone[k] * grain * held)[:, None]
		relief += deep[k] * grain * held
		rough += 0.04 * cloud + 0.03 * fine
		up = np.where(np.abs(normal[:, 1:2]) < 0.9, [[0.0, 1.0, 0.0]], [[1.0, 0.0, 0.0]])
		u = np.cross(up, normal)
		u /= np.maximum(np.linalg.norm(u, axis=1), 1e-6)[:, None]
		a, b = (where * u).sum(1) / INCH, (where * np.cross(normal, u)).sum(1) / INCH
		for name, (step, dark, depth) in WEAVE.items():
			own = np.flatnonzero(k == names.index(name)) if name in names else []
			if len(own):
				show = np.clip((step / wide[own] - 2) / 2, 0, 1)
				lie = np.sqrt(np.abs(np.sin(np.pi * a[own] / step)) * np.abs(np.sin(np.pi * b[own] / step)))
				colour[own] *= (1 + show * dark * (1.6 * lie - 1))[:, None]
				relief[own] += show * depth * lie
		if "leather" in names:   # hides wrinkle where they are drawn over the bolsters
			own = np.flatnonzero(k == names.index("leather"))
			fold = np.abs(B.noise(where[own], np.array([0.5, 2.2, 1.1]) * INCH, 31))
			relief[own] -= 1.2e-4 * np.clip(1 - fold / 0.12, 0, 1) * np.clip(cloud[own] + 0.2, 0, 1)
		if "brushed" in names:   # fine lines across the aircraft
			own = np.flatnonzero(k == names.index("brushed"))
			colour[own] *= (1 + 0.1 * B.noise(where[own], np.array([0.03, 0.03, 4.0]) * INCH, 32) * np.clip(2 - wide[own] / 0.02, 0, 1))[:, None]
		# rubbed edges
		corners, off = soup.places[t], np.full(len(t), 1.0, np.float32)
		for e in range(3):
			has = np.flatnonzero(edge[t, e] & (worn[k] > 0))
			if len(has):
				q, way = corners[has, e], corners[has, (e + 1) % 3] - corners[has, e]
				d = where[has] - q
				s = np.clip((d * way).sum(1) / np.maximum((way * way).sum(1), 1e-14), 0, 1)
				off[has] = np.minimum(off[has], np.linalg.norm(d - way * s[:, None], axis=1))
		width = np.maximum(0.01 + 0.01 * B.noise(where, 0.5 * INCH, 24), 0.002)
		rub = np.clip((width - off / INCH) / np.maximum(wide, 0.004) + 0.5, 0, 1) * np.clip(0.5 + 0.9 * B.noise(where, 0.8 * INCH, 25), 0, 1) * worn[k]
		colour += (np.minimum(colour * 1.8 + 0.03, 1) - colour) * rub[:, None]
		rough -= 0.1 * rub
		# a little dust where it lies, most in the corners the sky hardly reaches
		dust = np.clip(normal[:, 1], 0, 1) ** 2 * (0.01 + 0.03 * np.clip(cloud + 0.3, 0, 1) + 0.04 * (1 - sky)) * np.where(metal > 0.3, 0.4, 1)
		colour += (DUST - colour) * dust[:, None]
		return np.clip(colour, 0, 1), np.clip(rough, 0.05, 1), np.clip(metal, 0, 1), relief
	return lay


def sewn(soup, sky, reach=(0.4, 1.6)):
	"""The sheets' shares of the sky with the stitching's taken from the leather beside it on the same bone, within about the first reach, in inches, or
	the next where the eye sees none so near. A stitch is half sunk in the hide and about a texel wide: baked for itself, it came out black wherever a
	texel's middle lay under the leather."""
	paint, bone = np.array(soup.paint), np.unique(soup.node, return_inverse=True)[1]
	around = np.array(list(itertools.product((-1, 0, 1), repeat=3)))
	found = {}
	for name, shade in sky.items():
		_, index, _ = sheets.raster(soup, name, shade.shape[::-1])
		for finish in ("leather", "seam"):
			y, x, t, where, _ = sheets.places(soup, np.where((index >= 0) & (paint[index] == finish), index, -1), shade.shape[::-1], slice(0, len(shade)))
			found[name, finish] = y, x, t, where
	light, many = ({n: np.zeros(len(found[n, "seam"][0])) for n in sky} for _ in range(2))
	for cell in np.array(reach) * INCH:
		def packed(where, t, step=0):
			at = np.floor(where / cell).astype(np.int64) + 1024 + step
			return ((at[:, 0] * 4096 + at[:, 1]) * 4096 + at[:, 2]) * 4096 + bone[t]
		keys, shades = (np.concatenate(v) for v in zip(*((packed(where, t), sky[name][y, x].astype(float)) for (name, finish), (y, x, t, where) in found.items() if finish == "leather")))
		keys, own = np.unique(keys, return_inverse=True)
		total, count = np.bincount(own, shades), np.bincount(own)
		for name in sky:
			_, _, t, where = found[name, "seam"]
			left = np.flatnonzero(many[name] == 0)
			for step in around if len(left) else ():
				key = packed(where[left], t[left], step)
				i = np.minimum(np.searchsorted(keys, key), len(keys) - 1)
				hit = keys[i] == key
				light[name][left] += np.where(hit, total[i], 0)
				many[name][left] += np.where(hit, count[i], 0)
	out = {n: v.copy() for n, v in sky.items()}
	for name in sky:
		y, x, _, where = found[name, "seam"]
		if (many[name] == 0).any():
			raise ValueError(f"{name}: {(many[name] == 0).sum()} texels of stitching with no leather beside them, the first at {where[many[name] == 0][0] / INCH} in")
		out[name][y, x] = light[name] / np.maximum(many[name], 1) * SEWN + 0.5
	return out


# --- the mesh ---------------------------------------------------------------------------------
def gather(m):
	"""Every triangle at rest in the engine's axes, under its bone."""
	soup = sheets.Soup()
	soup.nodes["fixed"] = None, (0.0, 0.0, 0.0)

	def enter(name):
		if name not in soup.nodes:
			parent = m.joints[name]["parent"] or "fixed"
			enter(parent)
			soup.nodes[name] = parent, tuple(float(v) for v in np.round(exterior.metres(m.joints[name]["place"]), 6))
	for name in sorted(m.joints):
		enter(name)
	placed, soup.region = [], []
	for node, items in m.nodes.items():
		if node not in soup.nodes:
			raise ValueError(f"{node}: shapes on no joint")
		for (t, finish), region in zip(items, m.regions[node], strict=True):
			q = np.round(exterior.metres(t)[:, ::-1], 6)   # the working frame is left-handed, so a face turns over with it
			if not np.isfinite(q).all():
				raise ValueError(f"{node}, {region}, {finish}: places that are not numbers")
			q = q[np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) > 1e-10]
			placed.append(q)
			soup.node += [node] * len(q)
			soup.paint += [finish] * len(q)
			soup.region += [region] * len(q)
			soup.wears += [PLAIN.get(finish) or SHEET.get(region, "cockpit")] * len(q)
	soup.places = np.concatenate(placed)
	soup.smooth = [SMOOTH] * len(soup.node)
	soup.normals = sheets.normals(soup)
	return soup


def lay(soup, size):
	"""Each face's place on its sheet; the metres a texel covers, by triangle."""
	names = [n for n in MESHES if n not in PLAIN.values()]
	wears, regions = np.array(soup.wears), sorted(set(soup.region))
	soup.island, count = sheets.islands(soup, names, [regions.index(r) for r in soup.region])
	corners, boxes = sheets.spread(soup, soup.island, count)
	weight = np.ones(count)
	for island, face in zip(*np.unique(soup.island, return_index=True)):
		if island >= 0:
			weight[island] = WEIGHT.get(soup.paint[face], WEIGHT.get(soup.region[face], 1.0))
	soup.uv, texel = np.zeros((len(soup.node), 3, 2)), np.ones(len(soup.node), np.float32)
	for name in names:
		faces = np.flatnonzero(wears == name)
		soup.uv[faces], scale, used = sheets.laid(corners, boxes, soup.island, np.unique(soup.island[faces]), faces, weight, size)
		texel[faces] = 1 / (scale * weight[soup.island[faces]])
		print(f"{name}: {len(faces)} triangles, {len(np.unique(soup.island[faces]))} islands, {1000 / scale:.2f} mm a texel at {size}, {used:.0%} of the sheet", flush=True)
	return names, texel


def write(soup, pictures, path):
	"""glTF binary: a mesh a material, all on one skin, the bones unturned at rest."""
	document = {"asset": {"version": "2.0", "generator": "apps/air/tools/sr22/cockpit_build.py"}, "scene": 0, "scenes": [{"name": "sr22-cockpit", "nodes": [0]}], "nodes": [{"name": "cockpit", "children": []}],
		"meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": [{}], "images": [], "textures": [], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]}
	data = bytearray()

	def view(raw, target=None):
		data.extend(b"\0" * (-len(data) % 4))
		document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), **({"target": target} if target else {})})
		data.extend(raw)
		return len(document["bufferViews"]) - 1

	def accessor(array, kind, target=None, bounds=False):
		component = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123, np.dtype(np.uint8): 5121}[array.dtype]
		entry = {"bufferView": view(array.tobytes(), target), "componentType": component, "count": len(array), "type": kind}
		if bounds:
			entry.update(min=array.min(0).tolist(), max=array.max(0).tolist())
		document["accessors"].append(entry)
		return len(document["accessors"]) - 1

	bones = list(soup.nodes)
	if len(bones) > 255:
		raise ValueError(f"{len(bones)} bones: more than a byte numbers")
	place = np.array([soup.nodes[name][1] for name in bones])
	for i, name in enumerate(bones):
		parent = soup.nodes[name][0]
		above = place[bones.index(parent)] if parent else np.zeros(3)
		document["nodes"].append({"name": name, "translation": [round(float(v), 6) + 0.0 for v in place[i] - above]})
	for i, name in enumerate(bones):
		parent = soup.nodes[name][0]
		document["nodes"][bones.index(parent) + 1 if parent else 0].setdefault("children", []).append(i + 1)
	bind = np.tile(np.eye(4, dtype=np.float32).reshape(-1), (len(bones), 1))
	bind[:, 12:15] = -place
	document["skins"] = [{"name": "cockpit", "inverseBindMatrices": accessor(bind, "MAT4"), "joints": [i + 1 for i in range(len(bones))], "skeleton": 1}]
	number = {name: i for i, name in enumerate(bones)}
	bone, wears = np.array([number[n] for n in soup.node]), np.array(soup.wears)
	for sheet, mesh in MESHES.items():
		mine = np.flatnonzero(wears == sheet)
		if not len(mine):
			raise ValueError(f"nothing wears {sheet}")
		if sheet in pictures:
			textures = []
			for kind, file in zip(("", "_surface", "_normal"), pictures[sheet], strict=True):
				document["images"].append({"name": f"{sheet}{kind}", "mimeType": "image/jpeg", "bufferView": view(Path(file).read_bytes())})
				document["textures"].append({"sampler": 0, "source": len(document["images"]) - 1})
				textures.append({"index": len(document["textures"]) - 1})
			look = {"name": sheet, "pbrMetallicRoughness": {"baseColorTexture": textures[0], "metallicRoughnessTexture": textures[1]}, "occlusionTexture": textures[1], "normalTexture": textures[2]}
		else:
			colour, rough, metal, _ = next(cockpit.FINISHES[f] for f, s in PLAIN.items() if s == sheet)
			look = {"name": sheet, "pbrMetallicRoughness": {"baseColorFactor": [*colour, 1.0], "metallicFactor": metal, "roughnessFactor": rough}}
		document["materials"].append(look)
		corners = np.concatenate([soup.places[mine].reshape(-1, 3), np.round(soup.normals[mine].reshape(-1, 3), 4), soup.uv[mine].reshape(-1, 2), np.repeat(bone[mine], 3)[:, None]], 1).astype(np.float32) + 0.0
		points, index = np.unique(corners, axis=0, return_inverse=True)
		n = points[:, 3:6] / np.maximum(np.linalg.norm(points[:, 3:6], axis=1), 1e-9)[:, None]
		joints, weights = np.zeros((len(points), 4), np.uint8), np.zeros((len(points), 4), np.float32)
		joints[:, 0], weights[:, 0] = points[:, 8], 1
		attributes = {"POSITION": accessor(points[:, :3].copy(), "VEC3", 34962, True), "NORMAL": accessor(n.astype(np.float32), "VEC3", 34962), "TEXCOORD_0": accessor(points[:, 6:8].copy(), "VEC2", 34962),
			"JOINTS_0": accessor(joints, "VEC4", 34962), "WEIGHTS_0": accessor(weights, "VEC4", 34962)}
		kind = np.uint16 if len(points) < 65536 else np.uint32
		document["meshes"].append({"name": mesh, "primitives": [{"attributes": attributes, "indices": accessor(index.reshape(-1).astype(kind), "SCALAR", 34963), "material": len(document["materials"]) - 1}]})
		document["nodes"][0]["children"].append(len(document["nodes"]))
		document["nodes"].append({"name": mesh, "mesh": len(document["meshes"]) - 1, "skin": 0})
	data.extend(b"\0" * (-len(data) % 4))
	document["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	with open(path, "wb") as f:
		f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x004E4942) + data)
	print(f"{path}: {len(soup.places)} triangles, {len(bones)} bones, {len(document['meshes'])} meshes, {os.path.getsize(path) / 1e6:.1f} MB", flush=True)


# --- the points file --------------------------------------------------------------------------
class Points:
	"""What the game reads of the cockpit, each place in its joint's frame or, on none, the engine's own."""
	def __init__(self, m):
		self.m = m
		self.glyphs = set(json.loads((HERE.parents[1] / "web" / "src" / "assets" / "ms33558.json").read_text())["glyphs"])

	def place(self, p, joint=None):
		p = exterior.metres(p) - (exterior.metres(self.m.joints[joint]["place"]) if joint in self.m.joints else 0)
		return [round(float(v), 5) + 0.0 for v in p]

	@staticmethod
	def heading(v):
		return [round(float(x), 5) + 0.0 for x in (-v[0], v[1], v[2])]

	def joints(self):
		out = {}
		for name, j in sorted(self.m.joints.items()):
			slide, turn = j["motion"] == "slide", j["motion"] == "rotate"
			keys = [[round(float(v), 5) + 0.0, round(float(k) * (INCH if slide else 1), 6) + 0.0] for v, k in j["keys"]]
			if any(b <= a for (a, _), (b, _) in itertools.pairwise(keys)):
				raise ValueError(f"{name}: its keys do not climb: {keys}")
			if j["motion"] != "show" and not min(k for _, k in keys) <= 0 <= max(k for _, k in keys):
				raise ValueError(f"{name}: it is never where it is drawn: {keys}")
			how = {k: v for k, v in j["how"].items() if v is not None}
			if "positions" in how and [a for a, _ in keys] != list(range(how["positions"])):
				raise ValueError(f"{name}: {how['positions']} positions, keys at {[a for a, _ in keys]}")
			axis = self.heading(j["axis"])
			if turn:   # an axis turned about goes over reversed from a left-handed frame
				axis = [-v + 0.0 for v in axis]
			out[name] = {"motion": j["motion"], **({"axis": axis} if j["motion"] != "show" else {}), "drive": j["drive"], "keys": keys, "parent": j["parent"] or "fixed"} | how
		drives = {j["drive"] for j in out.values()}
		for name, j in out.items():
			if "holds" in j and j["holds"]["drive"] not in drives:
				raise ValueError(f"{name} holds {j['holds']['drive']}, which nothing drives")
		return out

	def grips(self):
		out = {name: {"centre": self.place(middle, on or name), "radius": round(radius * INCH, 5), **({"on": on} if on else {})} for name, (middle, radius, on) in sorted(self.m.grips.items())}
		sizes = sized([g["radius"] for g in out.values()])
		for g in out.values():
			g["size"] = next(k for k, v in sizes.items() if v["bound"] is None or g["radius"] <= v["bound"])
		return out, sizes

	def legends(self):
		out = []
		for row in self.m.legends:
			lost = set(row["text"].upper()) - self.glyphs
			if lost:
				raise ValueError(f"legend {row['text']!r}: the face has no {sorted(lost)}")
			joint = row["joint"] if row["joint"] in self.m.joints else None
			new = {"text": row["text"], "at": self.place(row["at"], joint), "right": self.heading(row["right"]), "up": self.heading(row["up"]), "height": round(row["height"] * INCH, 5), "group": row["group"], "joint": joint or "fixed"}
			new |= {k: row[k] for k in ("lamp", "colour") if row.get(k)}
			if "strokes" in row:
				new["strokes"] = [[[round(float(v), 4) + 0.0 for v in p] for p in line] for line in row["strokes"]]
			out.append(new)
		return out

	def document(self):
		m, (grips, sizes) = self.m, self.grips()
		lamps = {n: {"at": self.place(v["at"], v["joint"]), "normal": self.heading(v["normal"]), "right": self.heading(v["right"]), "up": self.heading(v["up"]), "size": [round(s * INCH, 5) for s in v["size"]], "colour": v["colour"],
			"joint": v["joint"] or "fixed"} for n, v in sorted(m.lamps.items())}
		return {
			"frame": {"origin": {"station": 145, "waterline": 90, "buttline": 0}},
			"joints": self.joints(),
			"cockpit": {
				"eye": self.place(cockpit.F["eye"]["at"]), "around": [n for n in sorted(m.joints) if n.startswith(AROUND)], "grips": grips, "sizes": sizes, "legends": self.legends(),
				"screens": {n: [self.place(p) for p in c] for n, c in sorted(m.screens.items())}, "soft": {}, "dials": {}, "lamps": lamps, "mirrors": [], "combiner": [], "camera": [], "window": [], "variants": VARIANTS,
			},
		}


def sized(radii):
	"""The rings the pointer shows, in three sizes: each holds the largest grip of its group, cut where the rings sit closest round their
	grips, and only where one grip is a twentieth larger than the next, as the other cockpits' are."""
	steps = sorted(set(radii))
	cuts = [i for i in range(1, len(steps)) if steps[i] >= steps[i - 1] * 1.05]

	def spread(chosen):
		rings = [steps[i - 1] for i in (*chosen, len(steps))]
		return sum(math.log(next(r for r in rings if g <= r) / g) for g in sorted(radii))
	chosen = min(itertools.combinations(cuts, min(2, len(cuts))), key=spread)
	bounds = [round(math.sqrt(steps[i - 1] * steps[i]), 5) for i in chosen] + [None]
	return {name: {"radius": steps[i - 1], "bound": b} for name, i, b in zip(("small", "medium", "large")[-len(bounds):], (*chosen, len(steps)), bounds, strict=True)}


def main():
	words, options = sys.argv[1:], {}
	for name in ("cache", "scratch"):
		if f"--{name}" in words:
			i = words.index(f"--{name}")
			options[name] = words[i + 1]
			del words[i:i + 2]
			Path(options[name]).mkdir(parents=True, exist_ok=True)
	draft = "--draft" in words
	model, data = (Path(w).resolve() for w in words if w != "--draft")
	for old in (model, data):
		old.unlink(missing_ok=True)
	began = time.time()
	tell = lambda what: print(f"{time.time() - began:.0f} s: {what}", flush=True)
	m = cockpit.assemble()
	unknown = {f for some in m.nodes.values() for _, f in some} - set(cockpit.FINISHES)
	if unknown:
		raise SystemExit(f"finishes without a colour: {sorted(unknown)}")
	lost = {j for some in VARIANTS.values() for j in some} - set(m.joints)
	if lost:
		raise SystemExit(f"nothing shows or hides {sorted(lost)}")
	document, soup = Points(m).document(), gather(m)
	tell(f"{len(soup.node)} triangles on {len(soup.nodes)} bones")
	fewer.simpler(soup, np.full(len(soup.node), OFF), options.get("scratch"), STEP)
	tell(f"{len(soup.node)} triangles after thinning")
	if not draft:
		keep = unseen.within(soup, options.get("cache"), options.get("scratch"))
		sheets.taken(soup, keep)
		soup.region = [v for v, k in zip(soup.region, keep.tolist()) if k]
		tell(f"{len(soup.node)} triangles seen")
	size = SIZE // 4 if draft else SIZE
	names, texel = lay(soup, size)
	tell("laid on its sheets")
	sky = None
	if not draft:
		half = {n: (size // 2, size // 2) for n in names}
		on = np.array(soup.paint) != "seam"   # the stitching throws no shade: the leather under it, black for a texel's width, broke it into dashes
		key, bake = sheets.occlusion(types.SimpleNamespace(places=fewer.apart(soup.places)[on], normals=soup.normals[on], uv=soup.uv[on], wears=np.array(soup.wears)[on].tolist()), half, np.array(soup.node)[on] != "fixed", REACH, SAMPLES, options.get("scratch"))
		sky = sewn(soup, {n: evened(soup, n, v) for n, v in sheets.kept(options.get("cache"), "occlusion-cockpit", key, bake).items()})
		sky = {n: np.repeat(np.repeat(v, 2, 0), 2, 1) for n, v in sky.items()}
		tell("shaded")
	with tempfile.TemporaryDirectory(dir=options.get("scratch")) as folder:
		made = sheets.pictures(soup, {n: (size, size) for n in names}, texel, sky, {n: lambda: brush(soup) for n in names}, cockpit.FINISHES["black"][0], folder, quality=(100, 100, 94))
		bled(soup, made, size)
		tell("painted")
		write(soup, made, model)
	data.write_text(json.dumps(document, indent=1) + "\n")
	tell("written")


if __name__ == "__main__":
	main()
