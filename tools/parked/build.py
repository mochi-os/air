# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# An aircraft as it stands parked on an airfield (claude/plans/air-kc30a.md, Parked at Midway), made from its game model: nobody aboard,
# its canopy shut, its wheels down and its legs closed as far as its weight closes them. The game's own model is a hundred draw calls and
# up to 90 MB on the graphics card, too much for every type on the airfield at once, so this one keeps what shows from outside, in fewer
# faces, with its paint cut out of the model's sheets and laid on one of its own. Nothing is painted afresh. The nodes, each in the
# aircraft's frame, its datum at the origin:
#   body, legs   the airframe, and what a wreck lying on its belly has lost: its wheels, legs and their doors, a rotor's blades
#   far_body, far_legs, dim_body, dim_legs   the same from far off and from farther, in fewer faces still, on the same sheet: each
#                tells how far its surface may be out ("moved", metres), which the game chooses between them by
#   glass        what is seen through, black, and at its corners as opaque as what it keeps back
#   registration the faces the game letters, where the type has any
#
# usage: python3 build.py TYPE GAME.glb POINTS.json STANCES.json OUT.glb     (STANCES: world/games/air/parked/stances.json)
#        python3 build.py --gather TYPE GAME.glb POINTS.json STANCES.json KEPT.npz, then --from KEPT.npz TYPE OUT.glb     (to try sizes)
#        python3 build.py --pack OUT.plain.glb OUT.glb     (only its last step, which compresses it)
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path[:0] = [str(HERE), str(TOOLS), str(TOOLS / "verify"), str(TOOLS / "kc30a")]
import fewer  # noqa: E402
import shown  # noqa: E402     (before same, which puts the tanker's own folder, with a sheets.py of its own, ahead of the shared tools)
import model as rigged  # noqa: E402
import same  # noqa: E402
import sheets  # noqa: E402
import texswap  # noqa: E402


def tool(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	out = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(out)
	return out


thin, hornet = tool("tanker_far", TOOLS / "kc30a" / "far.py"), tool("hornet_pack", TOOLS / "fa18c" / "pack.py")
LIBS = TOOLS.parent / "web" / "node_modules" / "three" / "examples" / "jsm" / "libs"


@dataclass
class Kind:
	off: float = 0.004     # metres a surface may move
	afar: float = 0.03     # on the far one
	dim: float = 0.15     # and on the farthest; 0: it has none, as a small one that wears more than one colour needs its paint at any size
	sheet: int = 2048     # texels across its sheet; the surface's is half that
	source: int = 2048     # texels across the model's sheets as they are read
	carries: tuple = ()     # what hangs under it: the first words of the parts its stores drive shows
	drives: tuple = ()     # what else stands otherwise than at rest


FIGHTER = Kind()
FOLDED = (("fold", 1.0),)     # as they stand on a carrier's deck: such a type is its name with -folded after it
TYPES = {
	"kc30a": Kind(off=0.012, afar=0.08, dim=0.4, sheet=4096, source=4096, drives=(("stowed.left", 1.0), ("stowed.right", 1.0))),
	"fa18c": Kind(carries=("pylon_",)),
	"f16c52": Kind(carries=("pylon_2", "pylon_3", "pylon_4", "pylon_6", "pylon_7", "pylon_8", "rail_2", "rail_8")),
	"f35a": FIGHTER, "f35b": FIGHTER, "f35c": FIGHTER, "f22": FIGHTER, "a10c": FIGHTER,
	"typhoon": Kind(carries=("pylon_",)),
	"rafale": Kind(carries=("pylon_",)),
	"fa18c-folded": Kind(carries=("pylon_",), drives=FOLDED), "f35c-folded": Kind(drives=FOLDED), "j35-folded": Kind(drives=FOLDED),
	"j15t-folded": Kind(carries=("pylon_",), drives=FOLDED + tuple((f"{s}.{d}", 0.61) for s in ("trailing", "aileron") for d in ("left", "right"))),     # its points file's motion.fold
	"sr22": Kind(off=0.003, afar=0.02, dim=0), "sr22t": Kind(off=0.003, afar=0.02, dim=0), "h125": Kind(off=0.003, afar=0.02, dim=0),
}
ABOARD = re.compile("pilot|crew")     # nobody is
DOWN = {"gear": 1.0, "gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
LEGS = ("gear.", "oleo.", "wheel.", "steering", "skid.")     # the drives of what a wreck has lost
BLADES = re.compile("blades")
UNSEEN = re.compile("hud|combiner|.*_disc|lamp_glass")     # finishes of what is not worth a face here: a sight's glass, a turning rotor's
LETTERED = "registration"
SLACK = {"indices": 0, "POSITION": 1e-5, "NORMAL": 0.02, "TEXCOORD_0": 1e-5, "COLOR_0": 0.005}     # what packing may move each by
KEPT = re.compile("metal|bare|bracket|wheel|.*(glass|screen|oleo|gear).*", re.I)     # finishes the game leaves their own sheen (model.ts finish)
MATTE = (0.88, 0.0)     # the roughness and metalness it gives any other that wears no surface map
LEAST = 0.03     # metres: a loose piece smaller all round is left out
MERGED = 1e4   # corners to a metre that are one where they are laid out
SLIVER, EVENED = 0.0002, 4   # a back that sees less of the sky than this is left out, evened over the faces round it so many times: at 0.01 the walls behind the slot round the F/A-18C's windscreen were, and the sky showed through it
AFAR, SLIGHT = 0.01, "slight_"     # and one that sees less than this is left out of the farther versions, where such a slot is narrower than a pixel: what begins the name of its part
WITHIN = 1e-4   # metres a back is held inside its front as it is looked for
GAP = 4     # texels between two islands
SPECK = 0.002     # square metres: an island smaller takes one colour throughout, from a swatch
SWATCH, SWATCHES = 8, 1024     # texels across one of those, and how many there are, along the foot of the sheet
AROUND = [(a + 17, up) for up, step in ((-75, 120), (-35, 60), (0, 45), (35, 60), (75, 120)) for a in range(0, 360, step)]     # degrees: the ways the farthest one's colours are looked at from
HEED = np.array([1, 1, 1, 0.25, 0.25, 0.25])     # how much a swatch minds its colour, and its shade, roughness and metal
FINER = 2     # places looked at across a texel
LINEAR = np.where(np.arange(256) <= 10, np.arange(256) / 255 / 12.92, ((np.arange(256) / 255 + 0.055) / 1.055) ** 2.4).astype(np.float32)


def stance(path, name):
	"""How a type stands (stances.json): the same with its wings folded."""
	return json.loads(Path(path).read_text())[name.removesuffix("-folded")]


def told(text, since=[time.time()]):
	print(f"{time.time() - since[0]:6.1f} s  {text}", flush=True)


def encoded(v):
	return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(np.maximum(v, 1e-9), 1 / 2.4) - 0.055)


class Rig:
	"""A model unpacked, with where each of its corners goes as its joints are driven."""

	def __init__(self, path, points):
		self.glb, self.model = same.Glb(path), rigged.Model(path)
		self.joints = rigged.joints(points)
		self.materials = self.glb.document["materials"]
		self.nodes = self.glb.document["nodes"]

	def line(self, i):
		while i is not None:
			yield i
			i = self.model.nodes[i]["parent"]

	def array(self, index):
		a = self.glb.document["accessors"][index]
		out = strided(self.glb, index).astype(float)
		if a.get("normalized"):
			out = np.maximum(out / {5120: 127, 5121: 255, 5122: 32767, 5123: 65535}[a["componentType"]], -1)
		return out

	def posed(self, drives, only=None):
		"""Each mesh node's faces as they stand, a finish at a time: its number, its finish, its corners, normals, places on its sheet, and by face the node that carries it."""
		posing = rigged.pose(self.joints, drives)
		worlds = self.model.worlds(posing)
		hides = {n for n, (motion, _, value) in posing.items() if motion == "show" and value <= 0.5}
		for i, node in enumerate(self.nodes):
			if "mesh" not in node or only is not None and i not in only:
				continue
			names = [self.model.nodes[k]["name"] for k in self.line(i)]
			if hides & set(names) or any(ABOARD.search(n) for n in names):
				continue
			weights, mesh = posing.weights.get(node["name"], {}), self.glb.document["meshes"][node["mesh"]]
			keys = mesh.get("extras", {}).get("targetNames", [])
			for p in mesh["primitives"]:
				at, way = self.array(p["attributes"]["POSITION"]), self.array(p["attributes"]["NORMAL"])
				flat = self.array(p["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in p["attributes"] else np.zeros((len(at), 2))
				for key, target in zip(keys, p.get("targets", [])):
					if weights.get(key):
						at = at + weights[key] * self.array(target["POSITION"])
						way = way + weights[key] * self.array(target["NORMAL"]) if "NORMAL" in target else way
				carrier = np.full(len(at), i)
				if "skin" in node:
					skin = self.glb.document["skins"][node["skin"]]
					back = self.array(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
					gone = np.array([bool(hides & {self.model.nodes[k]["name"] for k in self.line(j)}) for j in skin["joints"]])
					moves = np.stack([worlds[j] @ back[k] for k, j in enumerate(skin["joints"])])
					bone, share = strided(self.glb, p["attributes"]["JOINTS_0"]).astype(int), self.array(p["attributes"]["WEIGHTS_0"])
					share = share / share.sum(1, keepdims=True)
					turn = (moves[bone] * share[..., None, None]).sum(1)
					first = bone[np.arange(len(bone)), share.argmax(1)]
					carrier = np.where(gone[first], -1, np.array(skin["joints"])[first])
				else:
					turn = np.broadcast_to(worlds[i], (len(at), 4, 4))
				at, way = np.einsum("nij,nj->ni", turn[:, :3, :3], at) + turn[:, :3, 3], np.einsum("nij,nj->ni", turn[:, :3, :3], way)
				index = strided(self.glb, p["indices"])[:, 0].astype(int).reshape(-1, 3)
				index = index[(carrier[index] >= 0).all(1)]
				yield p["material"], at[index], way[index], flat[index], carrier[index[:, 0]]


def strided(glb, index):
	"""An accessor's values, however its rows are spaced."""
	a = glb.document["accessors"][index]
	if "sparse" in a or "bufferView" not in a:
		return glb.array(index)
	view, kind, wide = glb.document["bufferViews"][a["bufferView"]], np.dtype(same.KINDS[a["componentType"]]), {**same.WIDE, "MAT4": 16}[a["type"]]
	item = kind.itemsize * wide
	step = view.get("byteStride") or item
	rows = np.frombuffer(glb.binary, np.uint8, step * (a["count"] - 1) + item, view.get("byteOffset", 0) + a.get("byteOffset", 0))
	return np.ascontiguousarray(np.lib.stride_tricks.as_strided(rows, (a["count"], item), (step, 1))).view(kind).reshape(-1, wide)


def ground(places, stance):
	"""How high places in the aircraft's frame are over the ground it stands on."""
	c, s = np.cos(stance["pitch"]), np.sin(stance["pitch"])
	return stance["height"] + places[..., 0] * s + places[..., 1] * c


def standing(rig, points, stance, drives):
	"""The drives with each leg closed until its tyres meet the ground, pressed in as the model says they are."""
	legs = {}
	for name, joint in rig.joints.items():
		if (joint.get("drive") or "").startswith("wheel."):
			legs.setdefault(joint["drive"].split(".")[1], set()).add(rig.model.index[name])
	for leg, wheels in legs.items():
		given = points["points"]["gear"][leg]
		pressed = given["radius"] - given["loaded"] if "loaded" in given else 0.0
		only = {i for i in range(len(rig.nodes)) if wheels & set(rig.line(i))}
		skinned = {i for i, n in enumerate(rig.nodes) if "skin" in n}

		def low(value):
			found = [ground(at[np.isin(carrier, list(only))], stance) for _, at, _, _, carrier in rig.posed(drives | {f"oleo.{leg}": value}, only | skinned)]
			return min(f.min() for f in found if f.size) + pressed
		short, long = 0.0, float(given["full"])
		if low(short) > 0.01 or low(long) < -0.01:
			raise SystemExit(f"{leg}: the tyre is {low(short):.3f} m over the ground with its leg hanging and {low(long):.3f} m with it closed")
		for _ in range(12):
			middle = (short + long) / 2
			short, long = (middle, long) if low(middle) < 0 else (short, middle)
		drives = drives | {f"oleo.{leg}": (short + long) / 2}
		told(f"{leg} leg closed {drives[f'oleo.{leg}']:.3f} m of {given['full']}; its model stands on {given.get('static')}")
	return drives


def stood(kind, game, points, stance):
	"""The game's model as it stands: its rig, its pictures, and by face its finish, corners, normals, places on its sheet, the node that carries it and whether it is a back made here."""
	with tempfile.TemporaryDirectory() as folder:
		subprocess.run(["node", str(TOOLS / "ford" / "unpack.mjs"), str(game), f"{folder}/plain.glb"], check=True)
		subprocess.run(["node", str(HERE / "pictures.mjs"), str(game), folder, str(LIBS), str(kind.source)], check=True)
		listed = json.loads(Path(f"{folder}/list.json").read_text())
		pictures = [np.fromfile(f"{folder}/{i}.raw", np.uint8).reshape(p["height"], p["width"], 4)[..., :3].copy() for i, p in enumerate(listed)]
		rig = Rig(f"{folder}/plain.glb", points)
	drives = DOWN | {k: v for k, v in kind.drives}
	hung = {n: float(n.startswith(kind.carries) if kind.carries else False) for n, j in rig.joints.items() if j["motion"] == "show" and j.get("drive") == "stores"}
	drives["joints"] = hung
	drives = standing(rig, points, stance, drives)
	soup = [np.concatenate(v) for v in zip(*((np.full(len(at), m), at, way, flat, carrier) for m, at, way, flat, carrier in rig.posed(drives)))]
	told(f"{len(soup[0])} triangles; its lowest point stands {ground(soup[1], stance).min() * 1000:.0f} mm over the ground")
	# a finish drawn from both sides, on a face with no other lying on its back: that back is a face of its own
	both = np.array([m.get("doubleSided", False) and m.get("alphaMode", "OPAQUE") == "OPAQUE" for m in rig.materials])[soup[0]]
	both &= fewer.paired(soup[1]) < 0
	finish, at, way, flat, carrier = (np.concatenate([v, b]) for v, b in zip(soup, (soup[0][both], soup[1][both][:, ::-1], -soup[2][both][:, ::-1], soup[3][both][:, ::-1], soup[4][both])))
	return rig, pictures, finish, at, way, flat, carrier, np.arange(len(at)) >= len(soup[0])


def open_sky(places, solid, some):
	"""The share of the open sky some faces see, each made here as the back of another: a hollow body's skin has a few lines from its inside out
	through a well or a cockpit, a face here and a face there, so each is taken with those round it."""
	way = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	size = np.linalg.norm(way, axis=1)
	way /= np.maximum(size, 1e-15)[:, None]
	mine = np.zeros(len(places), bool)
	mine[some] = True
	use = np.flatnonzero(solid)
	uv = np.zeros((len(use), 3, 2))
	uv[mine[use]], across, wide = shown.cells(places[some])
	from_ = places + (way * (mine * WITHIN)[:, None])[:, None]     # a little inside its front, which is left where it is: moved, the skin would part at its creases
	soup = SimpleNamespace(places=from_[use], normals=np.repeat(way[use][:, None], 3, 1), uv=uv, wears=np.where(mine[use], "look", "").tolist())
	light = sheets.occlusion(soup, {"look": (wide, wide)}, np.zeros(len(use), bool), shown.FAR, shown.SAMPLES, None)[1]()["look"] / 255
	corner, sky = np.floor(uv[mine[use]][:, 0] * wide + 0.001).astype(int), np.zeros(len(some))
	for n in set(across.tolist()):
		these, half = np.flatnonzero(across == n), [(i, j) for i in range(n) for j in range(n - i)]
		sky[these] = np.mean([light[np.minimum(corner[these, 1] + j, wide - 1), np.minimum(corner[these, 0] + i, wide - 1)] for i, j in half], axis=0)
	_, at = np.unique(np.round(places[some].reshape(-1, 3) * 1e5).astype(np.int64), axis=0, return_inverse=True)
	at, weight = at.reshape(-1, 3), np.maximum(size[some], 1e-12)
	total = np.bincount(at.ravel(), np.repeat(weight, 3))
	for _ in range(EVENED):
		sky = (np.bincount(at.ravel(), np.repeat(sky * weight, 3)) / total)[at].mean(1)
	return sky


def gathered(kind, game, points, stance):
	"""What shows of the aircraft standing: {(node, finish's number): corners, normals, places on its sheet}, and its finishes and pictures."""
	rig, pictures, finish, at, way, flat, carrier, back = stood(kind, game, points, stance)
	lost = {}
	for i in np.unique(carrier):
		names = [rig.model.nodes[k]["name"] for k in rig.line(int(i))]
		lost[i] = any((rig.joints.get(n, {}).get("drive") or "").startswith(LEGS) or BLADES.search(n) for n in names)
	lost = np.array([lost[i] for i in carrier])
	through = np.array([m.get("alphaMode", "OPAQUE") != "OPAQUE" for m in rig.materials])[finish]
	names = np.array([m["name"] for m in rig.materials])[finish]
	keep = ~np.array([bool(UNSEEN.fullmatch(m["name"])) for m in rig.materials])[finish]
	solid = ~through & keep
	small = np.zeros(len(at), bool)
	small[solid] = thin.pieces(at[solid]) < LEAST
	solid &= ~small
	back &= solid
	slight = np.zeros(len(at), bool)
	seen = shown.looked(at, solid & ~back, solid & ~back)
	seen |= shown.ringed(at, seen) & solid & ~back   # and those that touch one: a sliver no line met leaves a hairline of sky along a hinge
	told(f"{seen.sum()} of {(solid & ~back).sum()} triangles can be seen from outside; {small.sum()} were of loose pieces under {LEAST * 1000:.0f} mm")
	if back.any():
		some = np.flatnonzero(back)
		sky = open_sky(at, solid, some)
		seen[some], slight[some] = sky > SLIVER, (sky > SLIVER) & (sky <= AFAR)
		told(f"and {seen[some].sum()} of {len(some)} backs, {slight.sum()} of them only close by")
	parts = {}
	for node, mine in (("body", seen & ~lost & ~slight), ("legs", seen & lost & ~slight), (f"{SLIGHT}body", slight & ~lost), (f"{SLIGHT}legs", slight & lost), (LETTERED, keep & (names == LETTERED)), ("glass", keep & through & (names != LETTERED))):
		for m in np.unique(finish[mine]):
			some = mine & (finish == m)
			parts[node, int(m)] = at[some], way[some] / np.maximum(np.linalg.norm(way[some], axis=2, keepdims=True), 1e-9), flat[some]
	return parts, [finished(rig.glb.document, m) for m in rig.materials], pictures


def finished(document, material):
	"""A finish as the game draws it: its colour, linear, with its clearness, its roughness and metalness, and the pictures it wears."""
	paint = material.get("pbrMetallicRoughness", {})

	def picture(ref):
		if ref is None:
			return None
		texture = document["textures"][ref["index"]]
		return texture.get("extensions", {}).get("KHR_texture_basisu", {}).get("source", texture.get("source"))
	out = {"name": material["name"], "colour": [float(v) for v in paint.get("baseColorFactor", [1, 1, 1, 1])], "paint": picture(paint.get("baseColorTexture")), "surface": picture(paint.get("metallicRoughnessTexture")),
		"shaded": "occlusionTexture" in material}
	if out["surface"] is not None:
		out["sheen"] = [1.0, 1.0]
	else:
		out["sheen"] = [paint.get("roughnessFactor", 1.0), paint.get("metallicFactor", 1.0)] if KEPT.fullmatch(material["name"]) else list(MATTE)
	return out


def thinned(parts, off):
	"""Each part in fewer faces, every corner keeping its place on its sheet."""
	named = {(node, str(m)): v for (node, m), v in parts.items()}
	made = {k: v for k, v in named.items() if len(v[0]) < 24}
	made |= thin.thinned({k: v for k, v in named.items() if k not in made}, {node: off for node, _ in named})
	return {(node, int(m)): made[node, m] for node, m in named if (node, m) in made}


def laid(places, flat, sheets, size):
	"""Every face's place on one sheet of its own."""
	corner = np.round(places.reshape(-1, 3) * MERGED).astype(np.int64)
	twin = fewer.paired(places)
	second = np.repeat((twin >= 0) & (twin < np.arange(len(twin))), 3)     # the other side of a thin sheet, on corners of its own
	_, first, corner = np.unique(np.concatenate([corner, second[:, None]], 1), axis=0, return_index=True, return_inverse=True)
	corner = corner.reshape(-1, 3)
	uv = flat.copy()
	uv[..., 1] = 1 - uv[..., 1]
	for k, (wide, high) in enumerate(sheets["sizes"]):
		mine = sheets["of"] == k
		uv[mine] = uv[mine] * [wide / max(wide, high), high / max(wide, high)] + [2 * k, 0]
	with tempfile.TemporaryDirectory() as folder:
		np.savez(f"{folder}/in.npz", corner=corner, places=places.reshape(-1, 3)[first], uv=uv, gap=GAP / size)
		subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(HERE / "lay.py"), "--", f"{folder}/in.npz", f"{folder}/out.npy"], check=True, stdout=subprocess.DEVNULL)
		out = np.load(f"{folder}/out.npy").astype(float)
	out[..., 1] = 1 - out[..., 1]
	if out.min() < -1e-4 or out.max() > 1 + 1e-4:
		raise SystemExit("an island lies off the sheet")
	return out


def specks(places, flat, of, finishes):
	"""The faces of islands too small to need their paint laid out, those of one colour (a flat finish's, and any whose corners share a place on
	its sheet), and those two of whose corners are one where they are laid out: Blender never comes back from a face that has a corner twice."""
	_, at = np.unique(np.concatenate([np.repeat(of, 3)[:, None], np.round(flat.reshape(-1, 2) * 1e6).astype(np.int64), np.round(places.reshape(-1, 3) * 1e4).astype(np.int64)], 1), axis=0, return_inverse=True)
	at, area = at.reshape(-1, 3), np.linalg.norm(np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]), axis=1) / 2
	label = np.arange(at.max() + 1)
	while True:     # each corner takes the least number round it, and then that one's own
		least, new = label[at].min(1), label.copy()
		for k in range(3):
			np.minimum.at(new, at[:, k], least)
		new = new[new]
		if (new == label).all():
			break
		label = new
	_, island = np.unique(label[at[:, 0]], return_inverse=True)
	bare = np.array([f["paint"] is None and f["surface"] is None for f in finishes])[of]
	a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
	bare |= np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) < 1e-9
	spot = np.round(places * MERGED).astype(np.int64)
	bare |= (spot == np.roll(spot, 1, 1)).all(2).any(1)
	return bare | (np.bincount(island, area)[island] < SPECK), island, area


def toned(flat, of, finishes, paints, surfaces):
	"""Each face's own colour, linear, and its surface: its finish's, and its sheets' at its middle, over about its size."""
	colour, surface, middle = np.empty((len(of), 3), np.float32), np.empty((len(of), 3), np.float32), flat.mean(1)
	a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
	size = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2
	for m in np.unique(of):
		mine, f = of == m, finishes[m]
		colour[mine], surface[mine] = np.array(f["colour"][:3], np.float32), (1.0, *f["sheen"])
		for picture, into, all_ in ((f["paint"], colour, paints), (f["surface"], surface, surfaces)):
			if picture is not None:
				h, w = all_[picture][0].shape[:2]
				into[mine] *= looked_up(all_[picture], middle[mine], np.round(np.log2(np.maximum(np.sqrt(size[mine] * w * h), 1))).astype(int))
		if f["surface"] is not None and not f["shaded"]:
			surface[mine, 0] = 1.0
	return colour, surface


def swatched(tones, weight):
	"""At most SWATCHES tones that stand for many, by halving the most varied lot of them again and again; and which stands for each."""
	which = np.zeros(len(tones), int)
	lots = [np.arange(len(tones))]
	varied = lambda lot: (np.average((tones[lot] - np.average(tones[lot], axis=0, weights=weight[lot])) ** 2, axis=0, weights=weight[lot]) * weight[lot].sum())
	spread = [varied(lots[0])]
	while len(lots) < SWATCHES:
		worst = int(np.argmax([s.max() for s in spread]))
		if spread[worst].max() < 1e-9:
			break
		lot, axis = lots.pop(worst), int(spread.pop(worst).argmax())
		over = tones[lot, axis] > np.average(tones[lot, axis], weights=weight[lot])
		for half in (lot[over], lot[~over]):
			lots.append(half)
			spread.append(varied(half))
	for k, lot in enumerate(lots):
		which[lot] = k
	return np.array([np.average(tones[lot], axis=0, weights=weight[lot]) for lot in lots]), which


def closest(tones, swatches):
	"""The swatch nearest each tone."""
	out = np.empty(len(tones), int)
	for k in range(0, len(tones), 4096):
		out[k:k + 4096] = (((tones[k:k + 4096, None] - swatches) * HEED) ** 2).sum(2).argmin(1)
	return out


def nearest(places, ways, to, facing):
	"""The eight faces nearest each of others' middles that face as it does."""
	middle, normal = places.mean(1).astype(np.float32), ways.mean(1).astype(np.float32)
	to, facing = to.astype(np.float32), facing.astype(np.float32)
	out = np.empty((len(to), 8), int)
	for i in range(0, len(to), 256):
		far = ((to[i:i + 256, None] - middle) ** 2).sum(2) + 100 * ((facing[i:i + 256, None] * normal).sum(2) < 0.3)
		out[i:i + 256] = np.argpartition(far, 8, axis=1)[:, :8]
	return out


def worn(near, tones, far, off):
	"""The mean tone of what shows of the near one over each face of a farther one, looked at from all round, and how many places showed it. off:
	metres the farther one's surface may be out."""
	pixel, corners = off / 4, near[0].reshape(-1, 3)
	middle = (corners.min(0) + corners.max(0)) / 2
	total, count = np.zeros((len(far[0]), tones.shape[1])), np.zeros(len(far[0]), int)
	for way in AROUND:
		views = [same.looked(side, np.zeros(len(side[0]), bool), way, middle, pixel) for side in (near, far)]
		low = np.floor(np.minimum(*(v[1].min((0, 1)) for v in views))) - 2
		size = int((np.maximum(*(v[1].max((0, 1)) for v in views)) - low).max()) + 2
		one, two = (same.drawn(side, np.append(np.zeros(len(side[0]), int), -1), [], {}, v, low, size) for side, v in zip((near, far), views))
		both = (one[0] >= 0) & (two[0] >= 0)
		both[both] = np.abs(one[1][both] - two[1][both]) < off + pixel
		face, from_ = two[3][both], one[3][both]
		count += np.bincount(face, minlength=len(count))
		for k in range(tones.shape[1]):
			total[:, k] += np.bincount(face, tones[from_, k], len(count))
	return total / np.maximum(count, 1)[:, None], count


def halves(picture, coloured):
	"""A picture and its halves, each texel the mean of four, linear if it is a colour."""
	level = (LINEAR[picture] if coloured else picture.astype(np.float32) / 255).astype(np.float16)
	out = [level]
	while min(level.shape[:2]) > 8:
		h, w = (n // 2 * 2 for n in level.shape[:2])
		level = level[:h, :w].astype(np.float32).reshape(h // 2, 2, w // 2, 2, 3).mean((1, 3)).astype(np.float16)
		out.append(level)
	return out


def looked_up(levels, uv, level):
	"""The picture at places on it, between its four nearest texels, from the halves asked for."""
	out = np.zeros((len(uv), 3), np.float32)
	level = np.clip(level, 0, len(levels) - 1)
	for k in np.unique(level):
		mine, picture = level == k, levels[k]
		h, w = picture.shape[:2]
		x, y = uv[mine, 0] * w - 0.5, uv[mine, 1] * h - 0.5
		i, j = np.floor(x).astype(int), np.floor(y).astype(int)
		fx, fy = (x - i)[:, None].astype(np.float32), (y - j)[:, None].astype(np.float32)
		take = lambda di, dj: picture[(j + dj) % h, (i + di) % w].astype(np.float32)
		out[mine] = (take(0, 0) * (1 - fx) + take(1, 0) * fx) * (1 - fy) + (take(0, 1) * (1 - fx) + take(1, 1) * fx) * fy
	return out


def filled(picture, weight):
	"""A picture with the texels nobody covers given the paint nearest, as a graphics card's halves of it want."""
	stack = [(picture * weight[..., None], weight)]
	while min(stack[-1][1].shape) > 1:
		c, w = stack[-1]
		h, v = c.shape[0] // 2, c.shape[1] // 2
		stack.append((c.reshape(h, 2, v, 2, 3).sum((1, 3)), w.reshape(h, 2, v, 2).sum((1, 3))))
	whole = stack[-1][0] / max(stack[-1][1].max(), 1e-9)
	for c, w in stack[-2::-1]:
		whole = np.where(w[..., None] > 1e-6, c / np.maximum(w, 1e-6)[..., None], whole.repeat(2, 0).repeat(2, 1)[:c.shape[0], :c.shape[1]])
	return whole


def painted(flat, uv, of, finishes, paints, surfaces, size):
	"""The sheet and its surface: at each texel, what the model's own sheets show where the face there lies on them."""
	wide = size * FINER
	colour, surface, weight = np.zeros((size, size, 3), np.float32), np.zeros((size, size, 3), np.float32), np.zeros((size, size), np.float32)
	cross = lambda a: (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 1, 1] - a[:, 0, 1]) * (a[:, 2, 0] - a[:, 0, 0])
	across = uv * wide
	new = np.maximum(np.abs(cross(across)), 1e-9)
	step = min(2048, wide)
	for y0 in range(0, wide, step):
		for x0 in range(0, wide, step):
			q = across - [x0, y0]
			near = np.flatnonzero(((q.max(1) > 0) & (q.min(1) < step)).all(1))
			if not len(near):
				continue
			which = same.shown(q[near], np.zeros((len(near), 3)), step)
			hit = np.flatnonzero(which >= 0)
			y, x = np.divmod(hit, step)
			t = near[which[hit]]
			A, B, C = (q[t, k] for k in range(3))
			px, py = x + 0.5, y + 0.5
			area = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
			u = ((B[:, 0] - px) * (C[:, 1] - py) - (B[:, 1] - py) * (C[:, 0] - px)) / area
			v = ((C[:, 0] - px) * (A[:, 1] - py) - (C[:, 1] - py) * (A[:, 0] - px)) / area
			share = np.stack([u, v, 1 - u - v], 1)
			from_ = (flat[t] * share[..., None]).sum(1)
			c, s = np.empty((len(t), 3), np.float32), np.empty((len(t), 3), np.float32)
			for m in np.unique(of[t]):
				mine, f = of[t] == m, finishes[m]
				c[mine], s[mine] = np.array(f["colour"][:3], np.float32), (1.0, *f["sheen"])
				for picture, into in ((f["paint"], c), (f["surface"], s)):
					if picture is None:
						continue
					levels = (paints if into is c else surfaces)[picture]
					h, w = levels[0].shape[:2]
					fine = np.sqrt(np.abs(cross(flat[t[mine]] * [w, h])) / new[t[mine]])     # the model's texels to a place looked at
					into[mine] *= looked_up(levels, from_[mine], np.round(np.log2(np.maximum(fine, 1e-6))).astype(int))
				if f["surface"] is not None and not f["shaded"]:
					s[mine, 0] = 1.0
			at = (y + y0) // FINER * size + (x + x0) // FINER
			for k in range(3):
				colour[..., k] += np.bincount(at, c[:, k], size * size).reshape(size, size)
				surface[..., k] += np.bincount(at, s[:, k], size * size).reshape(size, size)
			weight += np.bincount(at, minlength=size * size).reshape(size, size)
	held = np.maximum(weight, 1e-9)[..., None]
	colour, surface = filled(colour / held, weight), filled(surface / held, weight)
	h = size // 2
	surface = surface.reshape(h, 2, h, 2, 3).mean((1, 3))
	told(f"{(weight > 0).mean():.0%} of the sheet is covered")
	return (encoded(np.clip(colour, 0, 1)) * 255 + 0.5).astype(np.uint8), (np.clip(surface, 0, 1) * 255 + 0.5).astype(np.uint8)


def density(places, uv, size):
	"""The metres a texel covers, over the median square metre."""
	area = np.linalg.norm(np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]), axis=1)
	flat = np.abs((uv[:, 1, 0] - uv[:, 0, 0]) * (uv[:, 2, 1] - uv[:, 0, 1]) - (uv[:, 1, 1] - uv[:, 0, 1]) * (uv[:, 2, 0] - uv[:, 0, 0])) * size * size
	return np.sqrt(area.sum() / flat.sum()), area.sum() / 2


def kept_back(colour):
	"""The share of the light a glass finish keeps back: its colour is what it lets through (model.ts pane), but on the light aircraft a dark tint laid on by its opacity."""
	return colour[3] if max(colour[:3]) < 0.1 else 1 - sum(colour[:3]) / 3


class Out:
	"""A glTF being written."""

	def __init__(self):
		self.data, self.views, self.accessors, self.meshes, self.nodes, self.images = b"", [], [], [], [], []

	def view(self, raw, **more):
		self.views.append({"buffer": 0, "byteOffset": len(self.data), "byteLength": len(raw), **more})
		self.data += raw + b"\0" * (-len(raw) % 4)
		return len(self.views) - 1

	def add(self, array, kind, code, target, **more):
		self.accessors.append({"bufferView": self.view(array.tobytes(), target=target), "componentType": code, "count": len(array), "type": kind, **more})
		return len(self.accessors) - 1

	def node(self, name, material, places, ways, flat=None, tint=None):
		"""A node of one finish, its corners that are alike made one."""
		columns = [np.round(places.reshape(-1, 3), 5), np.round(ways.reshape(-1, 3), 3)] + [np.round(v.reshape(len(places) * 3, -1), 6) for v in (flat, tint) if v is not None]
		one, index = np.unique(np.concatenate(columns, 1).astype(np.float32) + 0.0, axis=0, return_inverse=True)
		index = index.reshape(-1, 3)
		index = index[(index != np.roll(index, 1, 1)).all(1)].astype(np.uint32).ravel()
		attributes = {"POSITION": self.add(one[:, :3], "VEC3", 5126, 34962, min=one[:, :3].min(0).tolist(), max=one[:, :3].max(0).tolist()), "NORMAL": self.add(one[:, 3:6], "VEC3", 5126, 34962)}
		if flat is not None:
			attributes["TEXCOORD_0"] = self.add(one[:, 6:8], "VEC2", 5126, 34962)
		if tint is not None:
			attributes["COLOR_0"] = self.add(one[:, -4:], "VEC4", 5126, 34962)
		self.meshes.append({"name": name, "primitives": [{"attributes": attributes, "indices": self.add(index, "SCALAR", 5125, 34963), "material": material}]})
		self.nodes.append({"name": name, "mesh": len(self.meshes) - 1})

	def picture(self, name, pixels, folder):
		Image.fromarray(pixels).save(f"{folder}/{name}.png")
		self.images.append({"name": name, "mimeType": "image/png", "bufferView": self.view(Path(f"{folder}/{name}.png").read_bytes())})

	def bytes(self, materials):
		return hornet.ford.write({"asset": {"version": "2.0", "generator": "apps/air/tools/parked/build.py"}, "scene": 0, "scenes": [{"nodes": list(range(len(self.nodes)))}], "nodes": self.nodes, "meshes": self.meshes,
			"materials": materials, "textures": [{"source": i} for i in range(len(self.images))], "images": self.images, "accessors": self.accessors, "bufferViews": self.views, "buffers": [{"byteLength": len(self.data)}]}, self.data)


MATERIALS = [
	{"name": "paint", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1}}, "occlusionTexture": {"index": 1}},
	{"name": "parked_glass", "alphaMode": "BLEND", "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.05}},     # not "glass", which the game draws in two passes of its own (model.ts GLASS)
	{"name": LETTERED, "alphaMode": "BLEND", "pbrMetallicRoughness": {"baseColorFactor": [0.0091, 0.0091, 0.011, 0.0], "metallicFactor": 0.0, "roughnessFactor": 0.27}},
]


def packed(data, out):
	"""The model compressed: its sheets in KTX2, its shape by gltfpack, told to keep a corner's coordinates where its finish has no picture
	(-kv), as the faces the game letters have none until it does."""
	ford = hornet.ford
	with tempfile.TemporaryDirectory(prefix="parkedpack") as folder:
		work = Path(folder)
		(work / "plain.glb").write_bytes(data)
		texswap.swap(str(work / "plain.glb"), str(work / "ktx.glb"), "etc1s", {i for i, m in enumerate(ford.read(data)[0]["images"]) if m["name"] == "paint"}, 1)
		left = [m["name"] for m in ford.read((work / "ktx.glb").read_bytes())[0]["images"] if m["mimeType"] != "image/ktx2"]
		assert not left, f"sheets left as they were: {left}"
		shutil.copy(ford.GLTFPACK, work / "gltfpack")
		subprocess.run(texswap.boxed([str(work / "gltfpack"), "-i", str(work / "ktx.glb"), "-o", str(work / "packed.glb"), "-cc", "-noq", "-kn", "-km", "-ke", "-kv"]),
			check=True, cwd=work, env=dict(os.environ, BWRAP_PROJECT=folder))
		done = ford.names((work / "packed.glb").read_bytes())
		(work / "done.glb").write_bytes(done)
		lost = differing(data, ford.plain(work / "done.glb"))
	assert not lost, f"packing changed {lost}"
	out.write_bytes(done)


def differing(one, two):
	"""What a model's packed copy does not hold as it does: a node's triangles, or one of the things its corners carry. They come in another
	order, so each is compared as the values it takes over all the corners. Packing keeps colours in 255ths."""
	held = []

	def values(document, binary, i):
		out = hornet.ford.accessor(document, binary, i)
		return out / (np.iinfo(out.dtype).max if document["accessors"][i].get("normalized") else 1)
	for data in (one, two):
		document, binary = hornet.ford.read(data)
		held.append({n["name"]: {"indices": len(index), **{k: np.sort(values(document, binary, a)[index], 0) for k, a in p["attributes"].items()}}
			for n in document["nodes"] if "mesh" in n for p in document["meshes"][n["mesh"]]["primitives"] for index in [hornet.ford.accessor(document, binary, p["indices"]).astype(int).ravel()]})
	one, two = held
	return [f"{n} {k}" for n in sorted({*one, *two}) for k in sorted({*one.get(n, {}), *two.get(n, {})})
		if n not in one or n not in two or k not in one[n] or k not in two[n] or np.shape(one[n][k]) != np.shape(two[n][k]) or np.abs(one[n][k] - two[n][k]).max(initial=0) > SLACK[k]]


def built(kind, parts, finishes, pictures, out):
	drawn = {k: v for k, v in parts.items() if k[0].removeprefix(SLIGHT) in ("body", "legs")}
	near = thinned(drawn, kind.off)
	places, ways, flat = (np.concatenate([v[i] for v in near.values()]) for i in range(3))
	of = np.concatenate([np.full(len(v[0]), m) for (_, m), v in near.items()])
	node = np.concatenate([np.full(len(v[0]), n.removeprefix(SLIGHT)) for (n, _), v in near.items()])
	bold = np.concatenate([np.full(len(v[0]), not n.startswith(SLIGHT)) for (n, _), v in near.items()])     # what the farther versions are made from
	farther = {n: bold & (node == n) for n in ("body", "legs")}
	told(f"{len(places)} triangles kept")
	sizes = [pictures[f["paint"]].shape[1::-1] if f["paint"] is not None else (1, 1) for f in finishes]
	paints = {i: halves(pictures[i], True) for i in {f["paint"] for f in finishes if f["paint"] is not None}}
	surfaces = {i: halves(pictures[i], False) for i in {f["surface"] for f in finishes if f["surface"] is not None}}
	speck, island, area = specks(places, flat, of, finishes)
	tones = np.concatenate([v if k else encoded(np.clip(v, 0, 1)) for k, v in enumerate(toned(flat, of, finishes, paints, surfaces))], 1)
	for k in range(6):     # one tone to an island
		tones[speck, k] = (np.bincount(island[speck], (tones[:, k] * area)[speck]) / np.maximum(np.bincount(island[speck], area[speck]), 1e-12))[island[speck]]
	swatches, which = swatched(tones * HEED, np.maximum(area, 1e-9))
	swatches = swatches / HEED
	row, foot = kind.sheet // SWATCH, -(-SWATCHES // (kind.sheet // SWATCH)) * SWATCH
	cells = np.stack([np.arange(SWATCHES) % row, np.arange(SWATCHES) // row], 1) * SWATCH + [0, kind.sheet - foot]
	uv = np.repeat(((cells + SWATCH / 2) / kind.sheet)[which][:, None], 3, 1)
	uv[~speck] = laid(places[~speck], flat[~speck], {"of": of[~speck], "sizes": sizes}, kind.sheet) * (1 - foot / kind.sheet)
	texel, whole = density(places[~speck], uv[~speck], kind.sheet)
	told(f"laid out: {texel * 1000:.1f} mm a texel over {whole:.0f} square metres; {speck.sum()} faces take a swatch")
	paint, surface = painted(flat[~speck], uv[~speck], of[~speck], finishes, paints, surfaces, kind.sheet)
	for (x, y), tone in zip(cells, swatches):
		paint[y:y + SWATCH, x:x + SWATCH] = tone[:3] * 255 + 0.5
		surface[y // 2:(y + SWATCH) // 2, x // 2:(x + SWATCH) // 2] = np.clip(tone[3:], 0, 1) * 255 + 0.5
	afar = thinned(thin.whole({(f"far_{n}", 0): (places[mine], ways[mine], uv[mine]) for n, mine in farther.items()}, dict.fromkeys(("far_body", "far_legs"), kind.afar)), kind.afar)
	dim = thinned(thin.whole({(f"dim_{n}", 0): (places[mine], ways[mine], 0 * uv[mine]) for n, mine in farther.items()}, dict.fromkeys(("dim_body", "dim_legs"), kind.dim / 2)), kind.dim) if kind.dim else {}
	for key, (at, way, _) in dim.items():     # each face in the swatch nearest what shows there, or, where nothing does, what lies nearest its middle
		mine = np.flatnonzero(node == key[0][4:])
		normal = np.cross(at[:, 1] - at[:, 0], at[:, 2] - at[:, 0])
		near_ = mine[nearest(places[mine], ways[mine], at.mean(1), normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12))]
		share = area[near_] + 1e-9
		tone = (tones[near_] * share[..., None]).sum(1) / share.sum(1, keepdims=True)
		seen, count = worn((places, ways, uv, None), tones, (at, way, np.zeros((len(at), 3, 2)), None), kind.dim)
		tone = np.where(count[:, None] > 0, seen, tone)
		dim[key] = at, way, np.repeat(((cells + SWATCH / 2) / kind.sheet)[closest(tone, swatches)][:, None], 3, 1)
	glb = Out()
	for n in ("body", "legs"):
		glb.node(n, 0, places[node == n], ways[node == n], uv[node == n])
	for made, moved in ((afar, kind.afar), (dim, kind.dim)):
		for (n, _), v in made.items():
			glb.node(n, 0, *v)
			glb.nodes[-1]["extras"] = {"moved": moved}
	clear = {k: v for k, v in parts.items() if k[0] == "glass"}
	if clear:
		clear = thinned(clear, kind.off / 2)
		tint = np.concatenate([np.broadcast_to([0, 0, 0, kept_back(finishes[m]["colour"])], (len(v[0]), 3, 4)) for (_, m), v in clear.items()])
		glb.node("glass", 1, *(np.concatenate([v[i] for v in clear.values()]) for i in (0, 1)), None, tint)
	lettered = [v for k, v in parts.items() if k[0] == LETTERED]
	if lettered:
		glb.node(LETTERED, 2, *(np.concatenate([v[i] for v in lettered]) for i in range(3)))
	with tempfile.TemporaryDirectory() as folder:
		glb.picture("paint", paint, folder)
		glb.picture("surface", surface, folder)
	data = glb.bytes(MATERIALS)
	out.with_suffix(".plain.glb").write_bytes(data)
	packed(data, out)
	for n in glb.nodes:
		mesh = glb.meshes[n["mesh"]]["primitives"][0]
		told(f"{n['name']}: {glb.accessors[mesh['indices']]['count'] // 3} triangles")
	told(f"{out.stat().st_size} bytes")


def kept(path, parts, finishes, pictures):
	arrays = {f"part/{n}/{m}/{i}": v for (n, m), value in parts.items() for i, v in enumerate(value)}
	np.savez(path, finishes=json.dumps(finishes), **arrays, **{f"picture/{i}": p for i, p in enumerate(pictures)})


def given(path):
	held = np.load(path)
	names = [k.split("/") for k in held.files]
	parts = {(n[1], int(n[2])): tuple(held[f"part/{n[1]}/{n[2]}/{i}"] for i in range(3)) for n in names if n[0] == "part" and n[3] == "0"}
	return parts, json.loads(str(held["finishes"])), [held[f"picture/{i}"] for i in range(sum(n[0] == "picture" for n in names))]


def main():
	words = sys.argv[1:]
	mode = words.pop(0) if words[0].startswith("--") else None
	if mode == "--pack":
		return packed(Path(words[0]).read_bytes(), Path(words[1]).resolve())
	if mode == "--from":
		path, name, out = words
		return built(TYPES[name], *given(path), Path(out).resolve())
	name, game, points, stances, out = words
	found = gathered(TYPES[name], Path(game).resolve(), json.loads(Path(points).read_text()), stance(stances, name))
	if mode == "--gather":
		return kept(out, *found)
	built(TYPES[name], *found, Path(out).resolve())


if __name__ == "__main__":
	main()
