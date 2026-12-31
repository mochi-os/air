# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built Su-57, or one of its missiles, against its facts: the exported
# triangles, posed and looked at, never the numbers the build was given. And
# holds every guess in the facts to the ledger here. Metres.
#
# usage: python3 -I check.py guesses | aircraft OUT.glb OUT.json MISSILES | missile NAME OUT.glb OUT.json
# MISSILES: the folder that holds the missiles' own models, <name>.glb and .json
import ast, io, json, math, struct, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
import model as verify  # noqa: E402

FACTS, ARMS = (json.loads((HERE / name).read_text()) for name in ("facts.json", "arms.json"))
TEAR = json.loads((HERE / "points.json").read_text())["moving"]["flying"]["aileron_hinge_inner_right"][2]     # how far out a torn wing parts: where the aileron begins

# Every entry whose source is "guess", with what it rests on where its own note leaves that out. The user's rule of
# 2026-12-21: guess where the sources and photos end, and keep the guesses counted.
GUESSES = {
	"facts": {
		"layout.motion.gear_doors", "layout.motion.bay_side.door", "layout.motion.bay_side.rail", "layout.motion.bay_main.door", "layout.motion.parachute", "layout.origin",
		"body.wing.flex", "body.wing.torn", "body.intake.face", "body.intake.waist", "body.tailplane", "body.fin",
		"gear.main.swing", "gear.main.brace", "gear.main.well", "gear.main.ram", "gear.nose.swing", "gear.nose.well",
		"bays.main.launcher", "bays.side.arms",
		"nozzles.pivot", "nozzles.open", "nozzles.lip", "nozzles.throat", "nozzles.inside",
		"paint.finishes", "paint.sheet", "paint.wear", "vitals", "gun.line",
	},
	"arms": {
		"r77m.gravity", "r77m.wing_thickness", "r77m.fin_thickness", "r77m.colours",
		"r74m2.gravity", "r74m2.strake_thickness", "r74m2.canard_thickness", "r74m2.wing_thickness", "r74m2.nozzle", "r74m2.exit", "r74m2.vane", "r74m2.arm", "r74m2.colours", "r74m2.brackets",
		"kh58.gravity", "kh58.wing_thickness", "kh58.wing_turn", "kh58.fin_thickness", "kh58.fin_turn", "kh58.spindle", "kh58.colours",
		"kh69.gravity", "kh69.corner", "kh69.bore", "kh69.colours",
	},
	"cockpit": {
		"crew: its heading", "hands: its heading", "lining: its heading", "shell: its heading",      # how he sits; the pedals' form; sheens; the floor and what lies behind the seat
		"fittings: its heading", "fittings.beside", "fittings.boxes", "fittings.bulkhead", "fittings.covers", "fittings.dimmer", "fittings.footwell", "fittings.gusset", "fittings.under",      # what no photo shows of the consoles' black units, behind the seat, on the walls, round the feet and under the displays, after its neighbours and Sukhoi's practice
		"front.GLASS", "hands.pedals", "seat.PLACE", "seat.RISE", "seat.harness", "seat.port", "seat.starboard", "shell.FLOOR", "shell.AFT", "shell.CREST", "sight.HEADS",      # the head-up glass's lean, the links and rods of the pedals, the seat's lean, how the straps lie, what its side boxes hold, a heel's height, the unit's slot, the shield's height, the head's travel
		"panels.pillar_starboard", "panels.port_console", "panels.port_forward", "panels.starboard_console", "panels.starboard_corner", "panels.starboard_forward", "panels.starboard_side", "panels.strip_port",
		"legends.canopy: 1", "legends.fire: 4", "legends.fuel: 3", "legends.oxygen: 2", "legends.port_console: 7", "legends.port_forward: 2", "legends.starboard_console: 28",      # after the Su-35's cockpit practice and what a legend's neighbours do
		"legends.starboard_forward: 1", "legends.starboard_side: 18", "legends.stick: 2", "legends.throttle: 8",
	},
}
CONTROLS = ("fin_lower_left", "fin_lower_right", "fin_upper_left", "fin_upper_right")
CITED = {"r77m": "r77m", "r74m2": "r74m2", "kh58": "kh58ushk", "kh69": "kh69"}   # each missile's entry in the facts
FOLDED = 0.4    # across a folded Kh-58UShK or Kh-69, as their makers give it; its hooks stand out of that
ROUND = [(azimuth, elevation) for elevation in (-65, -20, 0, 20, 65) for azimuth in range(0, 360, 45)]


def cross(a, b):
	return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def guessed(entry, path=""):
	# The paths of the entries a facts file marks as guesses
	if not isinstance(entry, dict):
		return set()
	own = {path} if entry.get("source") == "guess" else set()
	return own.union(*(guessed(v, f"{path}.{k}" if path else k) for k, v in entry.items() if k != "value"))


def supposed():
	# The cockpit's: legends no photo reads, counted by panel; panels whose note says guessed; and what the scripts' own
	# comments say is, by the name it stands beside
	found = set()
	for panel in json.loads((HERE / "cockpit.json").read_text())["panels"]:
		count = sum(c["reading"] == "guess" for c in panel["controls"])
		if count:
			found.add(f"legends.{panel['id']}: {count}")
	for name, panel in json.loads((HERE / "cockpit" / "panels.json").read_text()).items():
		if isinstance(panel, dict) and "guess" in panel.get("note", ""):
			found.add(f"panels.{name}")
	for path in sorted((HERE / "cockpit").glob("*.py")):
		text = path.read_text()
		names = [(n.end_lineno, n) for n in ast.parse(text).body if isinstance(n, (ast.Assign, ast.FunctionDef, ast.ClassDef))]
		for line, words in enumerate(text.splitlines(), 1):
			if "guess" in words.partition("#")[2]:
				node = next(n for end, n in names if end >= line)
				inside = node.lineno <= line or line > 15
				target = node.targets[0] if isinstance(node, ast.Assign) else None
				name = node.name if target is None else ast.unparse(target).split(",")[0].strip("(")
				found.add(f"{path.stem}.{name}" if inside else f"{path.stem}: its heading")
	return found


def ledger():
	rows = []
	for name, found in (("facts", guessed(FACTS)), ("arms", guessed(ARMS)), ("cockpit", supposed())):
		for path in sorted(found ^ GUESSES[name]):
			print(f"  {name}: {path}: {'a guess not in the ledger' if path in found else 'in the ledger, no guess in the facts'}")
		rows.append((f"{name}: guesses and ledger apart", 0, len(found ^ GUESSES[name]), 0))
	return rows


def runs(first, last):
	# Every whole number from each first to its last: (which run, the number)
	count = np.maximum(last - first + 1, 0)
	which = np.repeat(np.arange(len(count)), count)
	return which, first[which] + np.arange(len(which)) - np.repeat(np.cumsum(count) - count, count)


def seen(flat, near, size):
	# The triangle each pixel of a view shows, -1 for none: flat (n, 3, 2) in pixels; near (n, 3) larger nearer
	a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
	double = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
	kept = np.flatnonzero(np.abs(double) > 1e-9)
	flat, near, double = flat[kept], near[kept], double[kept]
	t, y = runs(np.maximum(np.ceil(flat[..., 1].min(1) - 0.5).astype(int), 0), np.minimum(np.floor(flat[..., 1].max(1) - 0.5).astype(int), size[1] - 1))
	low, high = np.full(len(t), -np.inf), np.full(len(t), np.inf)
	slope, level = np.zeros(len(kept)), np.zeros(len(t))   # the depth along a row: slope x + level
	for k in range(3):   # each corner's share, from 0 on the far edge to 1: across + down on a row
		p, q = flat[:, (k + 1) % 3], flat[:, (k + 2) % 3]
		across = (p[:, 1] - q[:, 1]) / double
		start = ((q[t, 0] - p[t, 0]) * (y + 0.5 - p[t, 1]) + (q[t, 1] - p[t, 1]) * p[t, 0]) / double[t]
		with np.errstate(divide="ignore", invalid="ignore"):
			edge = -start / across[t]
		low, high = np.where(across[t] > 0, np.maximum(low, edge), low), np.where(across[t] < 0, np.minimum(high, edge), high)
		high[(across[t] == 0) & (start < 0)] = -np.inf
		slope += across * near[:, k]
		level += start * near[t, k]
	inside = high >= low
	t, y, low, high, level = t[inside], y[inside], low[inside], high[inside], level[inside]
	row, x = runs(np.ceil(np.clip(low, 0, size[0]) - 0.5).astype(int), np.floor(np.clip(high, 0, size[0]) - 0.5).astype(int))
	order = np.argsort(slope[t[row]] * (x + 0.5) + level[row], kind="stable")
	shown = np.full(size[0] * size[1], -1)
	shown[(x + y[row] * size[0])[order]] = kept[t[row]][order]   # the nearest of each pixel comes last
	return shown


def looks(parts, texel, turn=0, about=None):
	# The parts from all round, one view after another: which part each pixel shows, whether it is a face's back, and from
	# where. turn: degrees the views stand off the jet's own axes, for parts whose edges run along those: a strip thinner
	# than a pixel counts as a whole row of them where it lies along one. about: the part to look no further round than
	tris, names = np.concatenate([t for t, _ in parts]), np.repeat([name for _, name in parts], [len(t) for t, _ in parts])
	middle = (tris.reshape(-1, 3).min(0) + tris.reshape(-1, 3).max(0)) / 2
	normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	for azimuth, elevation in ROUND:
		a, e = math.radians(azimuth + turn), math.radians(elevation)
		toward = np.array([math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
		right = np.array([math.sin(a), 0, -math.cos(a)])
		flat = np.stack([(tris - middle) @ right, (tris - middle) @ np.cross(right, toward)], -1) / texel
		framed = flat[names == about] if about else flat
		least = framed.reshape(-1, 2).min(0)
		size = np.ceil(framed.reshape(-1, 2).max(0) - least).astype(int) + 1
		shown = seen(flat - least, (tris - middle) @ toward, size)
		shown = shown[shown >= 0]
		yield names[shown], normal[shown] @ toward < 0, azimuth + turn, elevation


def most(views, texel, backs=True):
	# {part: the most square metres any one view shows of it, and from where}, of its faces' backs alone or of all
	out = {}
	for names, back, azimuth, elevation in views:
		label, count = np.unique(names[back] if backs else names, return_counts=True)
		for name, n in zip(label, count):
			area = n * texel ** 2
			if area > out.get(str(name), (0,))[0]:
				out[str(name)] = (area, azimuth, elevation)
	return out


def split(model, posed=None):
	# Every triangle with its node's and its material's name
	materials = sorted({m for mesh in model.meshes for _, m in mesh})
	return [(t, f"{node}:{m}") for m in materials for node, t in model.parts(posed, materials=[m]).items() if len(t)]


def inward(tris):
	# The closed islands whose faces point in
	key = np.unique(np.round(tris.reshape(-1, 3), 6), axis=0, return_inverse=True)[1].reshape(-1, 3)
	parent = np.arange(key.max() + 1)
	while True:
		low, new = parent[key].min(1), parent.copy()
		for k in range(3):
			np.minimum.at(new, key[:, k], low)
		new = new[new]
		if (new == parent).all():
			break
		parent = new
	label = np.unique(parent[key[:, 0]], return_inverse=True)[1]
	area = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]) / 2
	total = np.stack([np.bincount(label, area[:, k]) for k in range(3)], -1)
	closed = np.linalg.norm(total, axis=1) < 1e-6 * np.bincount(label, np.linalg.norm(area, axis=1))
	volume = np.bincount(label, (tris.mean(1) * area).sum(1))
	return int((closed & (volume < -1e-12)).sum()), int(closed.sum())


def rig(model, document):
	# What every model's joints must keep: a node for each, unit axes, rest at no turn, and a drive that moves something
	joints = document["joints"]
	rows = [("nodes resting turned", 0, len(model.rotated()), 0), ("joints without a node", 0, len(set(joints) - {n["name"] for n in model.nodes}), 0)]
	rows.append(("axes not of unit length", 0, sum(abs(np.linalg.norm(j["axis"]) - 1) > 1e-3 for j in joints.values() if "axis" in j), 0))
	return rows


def leaks(views, texel, allowed):
	# Where the outside shows a face's back: an opening in a skin shows the backs of the faces beyond it
	found = {k: v for k, v in most(views, texel).items() if v[0] > allowed}
	for name, (area, azimuth, elevation) in sorted(found.items(), key=lambda x: -x[1][0]):
		print(f"  back seen: {name}: {area * 1e4:.0f} cm2 from azimuth {azimuth}, elevation {elevation}")
	return "faces whose backs show from outside", 0, len(found), 0


PANES = {"glass", "windscreen"}      # the finishes the game draws as panes of glass (game/model.ts GLASS)


def refracting(glb):
	# Finishes the file lets light through that the game does not draw as panes: one in view has three.js draw the whole
	# scene a second time, and freezes the game while it readies that the first time
	data = Path(glb).read_bytes()
	document = json.loads(data[20 : 20 + struct.unpack_from("<I", data, 12)[0]])
	through = {m["name"] for m in document["materials"] if "KHR_materials_transmission" in m.get("extensions", {})}
	return [("the canopy's finishes that let light through", len(PANES), len(PANES & through), 0), ("other finishes that let light through", 0, len(through - PANES), 0)]


def shades(glb):
	# Each material's occlusion as its picture holds it, by name
	from PIL import Image
	data = Path(glb).read_bytes()
	length = struct.unpack_from("<I", data, 12)[0]
	document, binary = json.loads(data[20 : 20 + length]), data[28 + length :]
	out = {}
	for m in document["materials"]:
		if "occlusionTexture" in m:
			view = document["bufferViews"][document["images"][document["textures"][m["occlusionTexture"]["index"]]["source"]]["bufferView"]]
			start = view.get("byteOffset", 0)
			out[m["name"]] = np.asarray(Image.open(io.BytesIO(binary[start : start + view["byteLength"]])).convert("RGB"))[..., 0].astype(float)
	return out


def embers(glb, model):
	# How much brighter the flame holders glow than the liner beside the throat, by the picture of the burner's light: one light
	# over them both shows a flat disc in place of the engine. And how strongly it glows by itself, where no game sets it
	from PIL import Image
	data = Path(glb).read_bytes()
	length = struct.unpack_from("<I", data, 12)[0]
	document, binary = json.loads(data[20 : 20 + length]), data[28 + length :]
	made = next(m for m in document["materials"] if m["name"] == "burner")
	what, spec = "flame holders' light over the liner's", FACTS["nozzles"]["inside"]
	hot = spec["heat"]
	expected = float(np.mean(hot["holder"]) / hot["liner"][1])
	if "emissiveTexture" not in made:
		return [(what, expected, 1.0, 0.3 * expected)]
	view = document["bufferViews"][document["images"][document["textures"][made["emissiveTexture"]["index"]]["source"]]["bufferView"]]
	start = view.get("byteOffset", 0)
	light = (np.asarray(Image.open(io.BytesIO(binary[start : start + view["byteLength"]])).convert("RGB"))[..., 0].astype(float) / 255) ** 2.2
	tris, uv = (np.concatenate(x) for x in zip(*((t, u) for node in model.nodes if node["name"] == "body" for (t, material), u in zip(model.meshes[node["mesh"]], model.uvs[node["mesh"]]) if material == "burner")))
	level = light[light.shape[0] // 2][np.clip((uv.reshape(-1, 2)[:, 0] * light.shape[1]).astype(int), 0, light.shape[1] - 1)]
	stand = model.worlds()[next(i for i, node in enumerate(model.nodes) if node["name"] == "body")]   # its faces are written about its own origin
	place, line = tris.reshape(-1, 3) @ stand[:3, :3].T + stand[:3, 3], np.array(FACTS["body"]["aft"]["nozzle"]["at"])
	station = 12 - place[:, 0]
	out = np.hypot(*(p - np.interp(station, line[:, 0], line[:, k]) for p, k in ((np.abs(place[:, 2]), 1), (place[:, 1] + 0.1, 2))))
	holders = (np.abs(station - spec["holder"]) < 0.06) & (np.abs(out - spec["rings"][1]) < 0.03)
	wall = np.abs(out - spec["liner"]) < 0.01
	pipe = wall & (station > station[wall].max(initial=0) - 0.01)
	return [(what, expected, level[holders].mean() / level[pipe].mean() if holders.any() and pipe.any() else math.inf, 0.35 * expected), ("the burner's own light, by itself", 0, max(made.get("emissiveFactor", [0])), 0.02)]


def torn(glb, model, allowed, step=0.004, turn=20, apart=60, narrow=3):
	# The metres of edge along which a smooth surface, cut there on its sheet, reads one shade of sky on one side and another
	# (`apart` levels of 256) on the other: a dark line down the skin. A face less than `narrow` texels across (a rib's edge deep in
	# a well) is left out, no paint holding a shade on it
	def read(image, uv):
		high, wide = image.shape
		x, y = uv[:, 0] * wide - 0.5, uv[:, 1] * high - 0.5
		i, j = np.floor(x).astype(int), np.floor(y).astype(int)
		f, g = x - i, y - j
		at = lambda j, i: image[np.clip(j, 0, high - 1), np.clip(i, 0, wide - 1)]
		return (at(j, i) * (1 - f) + at(j, i + 1) * f) * (1 - g) + (at(j + 1, i) * (1 - f) + at(j + 1, i + 1) * f) * g

	images, total, met, worst = shades(glb), 0.0, 0.0, []
	for node in model.nodes:
		if node["mesh"] is None:
			continue
		for (tris, material), uv in zip(model.meshes[node["mesh"]], model.uvs[node["mesh"]]):
			if material not in images or uv is None:
				continue
			_, place = np.unique(np.round(tris.reshape(-1, 3), 4), axis=0, return_inverse=True)
			corner = np.arange(place.size).reshape(-1, 3)
			edge = np.concatenate([corner[:, [0, 1]], corner[:, [1, 2]], corner[:, [2, 0]]])
			ends = place.ravel()[edge]
			edge = np.where((ends[:, 0] > ends[:, 1])[:, None], edge[:, ::-1], edge)
			ends = np.sort(ends, 1)
			order = np.lexsort((ends[:, 1], ends[:, 0]))
			one = np.flatnonzero((ends[order][1:] == ends[order][:-1]).all(1))
			a, b = edge[order[one]], edge[order[one + 1]]
			cross_ = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
			normal = cross_ / np.maximum(np.linalg.norm(cross_, axis=1, keepdims=True), 1e-15)
			flat, points = uv.reshape(-1, 2), tris.reshape(-1, 3)
			# how far each face reaches from the edge, in texels: twice its area on the sheet by the edge's length there
			turned = np.abs(cross((uv[:, 1] - uv[:, 0]) * images[material].shape[::-1], (uv[:, 2] - uv[:, 0]) * images[material].shape[::-1]))
			thin = np.minimum(*(turned[q[:, 0] // 3] / np.maximum(np.linalg.norm((flat[q[:, 1]] - flat[q[:, 0]]) * images[material].shape[::-1], axis=1), 1e-9) for q in (a, b)))
			cut = (thin >= narrow) & ((normal[a[:, 0] // 3] * normal[b[:, 0] // 3]).sum(1) > math.cos(math.radians(turn))) & (np.abs(flat[a] - flat[b]).max((1, 2)) > 1e-6)
			a, b = a[cut], b[cut]
			if not len(a):
				continue
			long = np.linalg.norm(points[a[:, 0]] - points[a[:, 1]], axis=1)
			count = np.maximum(1, np.ceil(long / step)).astype(int)
			of = np.repeat(np.arange(len(a)), count)
			t = ((np.arange(len(of)) - np.repeat(np.cumsum(count) - count, count) + 0.5) / count[of])[:, None]
			here, there = (read(images[material], flat[q[of, 0]] * (1 - t) + flat[q[of, 1]] * t) for q in (a, b))
			bad = float((long / count)[of][np.abs(here - there) > apart].sum())
			total, met = total + bad, met + float(long.sum())
			worst.append((bad, node["name"], material))
	for bad, name, material in sorted(worst, reverse=True)[:5]:
		if bad > allowed / 10:
			print(f"  seam seen: {name}, {material}: {bad:.2f} m")
	return "metres of seam whose two sides differ", 0, total if met else math.inf, allowed


def within(at, way, tris):
	# Whether a place lies inside a closed body, by how many faces a line from it crosses
	a, b, c = np.moveaxis(tris, 1, 0)
	n = np.cross(b - a, c - a)
	slope = n @ way
	level = np.abs(slope) < 1e-15
	t = np.where(level, -1.0, np.einsum("ij,ij->i", a - at, n) / np.where(level, 1.0, slope))
	h, hit = at + t[:, None] * way, t > 1e-5
	for s, e in ((a, b), (b, c), (c, a)):
		hit &= np.einsum("ij,ij->i", np.cross(e - s, h - s), n) >= 0
	return bool(hit.sum() % 2)


def shut(glb, model):
	# The faces that close a folding fin and its root at the fold, two of six each at every panel, at rest: how many of either's
	# faces lie on the other's, how far inside its own skin the nearest corner of an end stands, and how many are painted
	# black, but for what lies inside the hinge's barrel, which nobody sees. A face that reaches the skin's edge there shows through it as dashes along the fold
	images, worlds = shades(glb), model.worlds()
	spots = [(node["name"], tris @ worlds[i][:3, :3].T + worlds[i][:3, 3], images[material], uv) for i, node in enumerate(model.nodes) if node["mesh"] is not None
		for (tris, material), uv in zip(model.meshes[node["mesh"]], model.uvs[node["mesh"]]) if material in images]
	found, met, black, inside = 0, 0, 0, []
	panels = [(i, node["name"]) for i, node in enumerate(model.nodes) if "_panel_" in node["name"]]
	for i, panel in panels:
		middle = worlds[i][:3, 3]
		out = np.concatenate([t.reshape(-1, 3) for n, t, _, _ in spots if n == panel]).mean(0) - middle
		out = out * [0, 1, 1] / np.hypot(*out[1:])
		frame = np.stack([[1.0, 0, 0], out, np.cross([1.0, 0, 0], out)])   # along the fold, out from it, through the fin
		own = np.concatenate([t.reshape(-1, 3) for n, t, _, _ in spots if n == panel])
		rest = np.concatenate([t.reshape(-1, 3) for n, t, _, _ in spots if n != panel])
		for name, tris, image, uv in spots:
			q = (tris - middle) @ frame.T
			near = (np.abs(q[..., 2]) < 0.03).all(1) & (np.abs(q[..., 1]).min(1) < 0.003) & (q[..., 0].min(1) < own[:, 0].max() - middle[0] + 0.05) & (q[..., 0].max(1) > own[:, 0].min() - middle[0] - 0.05)
			end = near & (np.ptp(q[..., 1], axis=1) < 1e-4) & (np.abs(q[..., 1]) < 0.003).all(1)
			if not end.any():
				continue
			found += int(end.sum())
			met += int((verify.nearest(tris[end].reshape(-1, 3), rest if name == panel else own)[0].reshape(-1, 3) < 2e-5).all(1).sum())
			at = (uv[end].mean(1) * image.shape[::-1]).astype(int)
			dark = image[np.clip(at[:, 1], 0, image.shape[0] - 1), np.clip(at[:, 0], 0, image.shape[1] - 1)] < 40
			others, away = np.concatenate([t for n, t, _, _ in spots if n != panel]), (-out if name == panel else out)
			black += sum(not within(x, away, others) for x in tris[end][dark].mean(1))
			skin = q[near & ~end]
			a, b, c = (skin[:, k, :2] for k in range(3))
			area = cross(b - a, c - a)
			a, b, c, skin, area = (v[np.abs(area) > 1e-9] for v in (a, b, c, skin, area))
			for corner in q[end].reshape(-1, 3):
				s, t = cross(corner[:2] - a, c - a) / area, cross(b - a, corner[:2] - a) / area
				over = (s >= -1e-6) & (t >= -1e-6) & (s + t <= 1 + 1e-6)
				inside.append(np.abs(skin[:, 0, 2] + s * (skin[:, 1, 2] - skin[:, 0, 2]) + t * (skin[:, 2, 2] - skin[:, 0, 2]) - corner[2])[over].min() if over.any() else 0.0)
	return [("folds' end faces, twelve at each", 12 * len(panels), found, 0), ("of them, lying on another part's", 0, met, 0),
		("their corners inside the skin, least, mm", 0.6, 1000 * min(inside, default=0.0), 0.3), ("of them, painted black", 0, black if found else math.inf, 0)]


def shaded(glb, model):
	# The body's top close under the wings, open: the lightest of its occlusion there, of 255. Light there beside the wings'
	# own shade shows as a ragged line
	images, parts = shades(glb), {}
	for i, node in enumerate(model.nodes):
		if node["mesh"] is not None:
			world = model.worlds()[i]
			parts[node["name"]] = [(tris @ world[:3, :3].T + world[:3, 3], images[material], uv) for (tris, material), uv in zip(model.meshes[node["mesh"]], model.uvs[node["mesh"]]) if material in images]
	light = []
	for name, pieces in parts.items():
		if not name.startswith("wing_main_"):
			continue
		wing = np.concatenate([tris for tris, _, _ in pieces]).reshape(-1, 3)
		(x0, y0, _), (x1, _, _) = wing.min(0), wing.max(0)
		for tris, image, uv in parts["body"]:
			level = np.flatnonzero((np.ptp(tris[..., 1], axis=1) < 1e-4) & (tris[:, 0, 1] < y0) & (tris[:, 0, 1] > y0 - 0.04))
			a, b, c = (tris[level][:, k][:, [0, 2]] for k in range(3))
			area = cross(b - a, c - a)
			for spot in np.stack(np.meshgrid(np.arange(x0 + 0.05, x1 - 0.05, 0.01), np.sign(wing[:, 2].mean()) * np.arange(0.03, 0.13, 0.01)), -1).reshape(-1, 2):
				s, t = cross(spot - a, c - a) / area, cross(b - a, spot - a) / area
				for k in np.flatnonzero((s >= 0) & (t >= 0) & (s + t <= 1))[:1]:
					u = uv[level[k]]
					at = ((u[0] + s[k] * (u[1] - u[0]) + t[k] * (u[2] - u[0])) * image.shape[::-1]).astype(int)
					light.append(image[min(at[1], image.shape[0] - 1), min(at[0], image.shape[1] - 1)])
	return [("the top close under the wings, lightest of 255", 0, max(light) if len(light) > 100 else math.inf, 60)]


def lit(glb, joints):
	# How far a wing's or a hinged part's shading at 9 g stands from its shading at rest, turned as its own face has turned
	data = Path(glb).read_bytes()
	length = struct.unpack_from("<I", data, 12)[0]
	document, binary = json.loads(data[20 : 20 + length]), data[28 + length :]

	def read(number):
		a = document["accessors"][number]
		wide = {"SCALAR": 1, "VEC3": 3}[a["type"]]
		of = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}
		start = lambda held: document["bufferViews"][held["bufferView"]].get("byteOffset", 0) + held.get("byteOffset", 0)
		if "bufferView" in a:
			out = np.frombuffer(binary, of[a["componentType"]], a["count"] * wide, start(a)).reshape(-1, wide)
		else:
			out = np.zeros((a["count"], wide), of[a["componentType"]])
		if "sparse" in a:      # only the corners that move, by number: most of a wing's root does not bend
			few, out = a["sparse"], out.copy()
			out[np.frombuffer(binary, of[few["indices"]["componentType"]], few["count"], start(few["indices"]))] = np.frombuffer(binary, of[a["componentType"]], few["count"] * wide, start(few["values"])).reshape(-1, wide)
		return out

	worst, found = (0.0, "none"), 0
	size = lambda v: np.linalg.norm(v, axis=-1, keepdims=True)
	for name, joint in joints.items():
		if "morphs" not in joint:
			continue
		load = np.interp(9.0, *np.array(joint["morphs"]["flex"]["keys"], float).T)
		for piece in document["meshes"][next(n["mesh"] for n in document["nodes"] if n.get("name") == name)]["primitives"]:
			target, corners = piece["targets"][0], read(piece["indices"]).astype(int).reshape(-1, 3)
			rest, facing = (read(piece["attributes"][k]).astype(float) for k in ("POSITION", "NORMAL"))
			drawn = facing + load * read(target["NORMAL"]) if "NORMAL" in target else facing
			drawn = drawn / size(drawn)
			before, after = (np.cross(p[corners[:, 1]] - p[corners[:, 0]], p[corners[:, 2]] - p[corners[:, 0]]) for p in (rest, rest + load * read(target["POSITION"])))
			edge = np.linalg.norm(rest[corners] - rest[np.roll(corners, 1, 1)], axis=2).max(1)
			broad = np.linalg.norm(before, axis=1) / np.maximum(edge, 1e-9) > np.maximum(0.003, 0.6 * edge ** 2)   # a sliver's own turn is noise, a long narrow face's the bend's curve along it
			before, after = (v[broad][:, None] / size(v[broad][:, None]) for v in (before, after))
			own = facing[corners[broad]]
			axis = np.cross(before, after)
			held = own + np.cross(axis, own) + np.cross(axis, np.cross(axis, own)) / (1 + (before * after).sum(-1, keepdims=True))
			flat = ((own * before).sum(-1) > math.cos(math.radians(5))).all(1)
			if flat.any():   # a face's three corners together: each turns with the bend at its own place, the face with the bend at its middle
				found += int(flat.sum())
				one, other = (v[flat].mean(1) / size(v[flat].mean(1)) for v in (held, drawn[corners[broad]]))
				worst = max(worst, (float(np.degrees(np.arcsin(np.clip(np.linalg.norm(np.cross(one, other), axis=1), 0, 1))).max()), name))
	return [("faces of the bending wings whose shading was read, at least 5000", 5000, min(found, 5000), 0), (f"9 g: shading off the bent skin, degrees, worst on {worst[1]}", 0, worst[0], 0.4)]


def housed(cockpit):
	# The nose wheels' well stands higher than the cockpit's floor, under the seat: the places over its roof where nothing
	# of the cockpit lies between it and the glass, and those where the cockpit reaches down into it
	roof, tris = FACTS["gear"]["nose"]["well"]["roof"], cockpit * [-1, 1, 1] + [12, 0.1, 0]      # station, height, offset
	place = np.stack(np.meshgrid(np.arange(4.46, 4.8, 0.02), np.arange(-0.31, 0.311, 0.02), indexing="ij"), -1).reshape(-1, 2)
	a, b, c = (tris[:, i][:, [0, 2]] for i in range(3))
	area = cross(b - a, c - a)
	flat = np.abs(area) > 1e-9
	a, b, c, area, high, up = a[flat], b[flat], c[flat], area[flat], tris[flat][..., 1], area[flat] > 0
	u, v = (cross(p, q) / area for p, q in ((place[:, None] - a, (c - a)[None]), ((b - a)[None], place[:, None] - a)))
	over = (u >= 0) & (v >= 0) & (u + v <= 1)
	level = np.where(over, high[:, 0] + u * (high[:, 1] - high[:, 0]) + v * (high[:, 2] - high[:, 0]), np.nan)
	return int((~((level > roof) & up).any(1)).sum()), int((level < roof - 0.001).any(1).sum())


def wires(model):
	# How far the windscreen's heating strips stand off its glass, at worst: from each of their corners to the glass straight above or below it
	parts = split(model)
	glass = np.concatenate([t for t, n in parts if n == "body:windscreen"])
	chrome = np.concatenate([t for t, n in parts if n == "body:chrome"]).reshape(-1, 3)
	line = np.array(FACTS["body"]["canopy"]["heater"]["line"])
	station, across = 12 - chrome[:, 0], np.abs(chrome[:, 2])
	p = chrome[(station > line[0, 0] - 0.01) & (station < line[-1, 0] + 0.01) & (np.abs(across - np.interp(station, *line.T)) < 0.01) & (chrome[:, 1] > 0.5)]
	if len(p) < 40:
		return math.inf      # the strips are not there to measure
	a, b, c = glass[:, 0], glass[:, 1], glass[:, 2]
	d, e = (b - a)[:, [0, 2]], (c - a)[:, [0, 2]]
	area = d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0]
	a, b, c, d, e, area = (x[np.abs(area) > 1e-9] for x in (a, b, c, d, e, area))
	off = []
	for q in p:
		w = q[[0, 2]] - a[:, [0, 2]]
		u, v = (w[:, 0] * e[:, 1] - w[:, 1] * e[:, 0]) / area, (d[:, 0] * w[:, 1] - d[:, 1] * w[:, 0]) / area
		over = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
		height = (a[:, 1] + u * (b - a)[:, 1] + v * (c - a)[:, 1])[over]
		off.append(np.abs(height - q[1]).min() if len(height) else math.inf)
	return max(off)


def pierced(p, q, tris):
	# Of the lines from p to q, which pass through any of the triangles beside them, one for one
	a, u, v = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	along = q - p
	h = np.cross(along, v)
	size = np.einsum("ij,ij->i", u, h)
	flat = np.abs(size) < 1e-14
	size = np.where(flat, 1.0, size)
	x = np.einsum("ij,ij->i", p - a, h) / size
	k = np.cross(p - a, u)
	y, t = np.einsum("ij,ij->i", along, k) / size, np.einsum("ij,ij->i", v, k) / size
	return ~flat & (x >= 0) & (y >= 0) & (x + y <= 1) & (t >= 0) & (t <= 1)


def through(mover, still):
	# How many of a body's triangles pass through another's
	low, high = mover.reshape(-1, 3).min(0), mover.reshape(-1, 3).max(0)
	still = still[((still.min(1) <= high) & (still.max(1) >= low)).all(1)]
	least, most, count = still.min(1), still.max(1), 0
	for tri in mover:
		near = still[((least <= tri.max(0)) & (most >= tri.min(0))).all(1)]
		if len(near):
			one = np.broadcast_to(tri, near.shape)
			count += any(pierced(one[:, k], one[:, k - 1], near).any() or pierced(near[:, k], near[:, k - 1], one).any() for k in range(3))
	return count


def reach(p, tris):
	# How far the nearest of the triangles is from a place
	a, u, v, w = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0], p - tris[:, 0]
	n = np.cross(u, v)
	size = np.maximum((n ** 2).sum(1), 1e-18)
	x, y = (np.cross(w, v) * n).sum(1) / size, (np.cross(u, w) * n).sum(1) / size
	level = np.where((x >= 0) & (y >= 0) & (x + y <= 1), np.abs((w * n).sum(1)) / np.sqrt(size), math.inf)
	for k in range(3):      # or an edge, where the place is not over the face
		side, off = tris[:, (k + 1) % 3] - tris[:, k], p - tris[:, k]
		t = np.clip((off * side).sum(1) / np.maximum((side ** 2).sum(1), 1e-18), 0, 1)
		level = np.minimum(level, np.linalg.norm(off - side * t[:, None], axis=1))
	return float(level.min())


def loaded(model, document, missiles):
	# Each starboard launcher with each round it carries, folded: none of the round through the jet with the doors shut, skin
	# under all of it there, and none of it or of its launcher through the jet with the doors open, the launcher stowed to fully out
	joints, rows, names = verify.joints(document), [], {n["name"]: i for i, n in enumerate(model.nodes)}
	own = {n for n, j in joints.items() if j.get("drive", "").startswith(("launcher.", "bay.", "stores")) and "_door" not in n}
	carried = [(station, point, node, seat, kind) for station, point in document["points"]["hardpoints"].items() for node, seat in point["rounds"].items() if seat["mount"][2] > 0 for kind in seat.get("kinds", [seat["kind"]])]
	for station, point, node, seat, kind in carried:
		what, file = f"station {station}, {kind}", Path(missiles) / f"{kind}.json"
		document_ = json.loads(file.read_text())
		folded = verify.pose(verify.joints(document_), {"fold": 1.0})
		ahead, up = np.array(seat["forward"], float), np.array(seat["up"], float)
		round_ = (np.concatenate(list(verify.Model(file.with_suffix(".glb")).parts(folded).values())) - document_["points"]["mount"]) @ np.stack([ahead, up, np.cross(ahead, up)]) + seat["mount"]
		launcher, bay = point["parts"][0], f"bay.{point['bay']}"
		holds = under(model, launcher)
		drive = joints[launcher]["drive"]
		doors = bay + ".door" if drive.endswith(".rail") else bay
		rest = np.linalg.inv(model.worlds()[names[node]])
		def stood(open_, out):   # the jet but its launchers, the round, and the launcher that holds it
			posed = verify.pose(joints, {doors: open_, drive: out, "stores": float("parts" in seat)})
			there, carry = model.parts(posed), model.worlds(posed)[names[node]] @ rest
			return np.concatenate([t for n, t in there.items() if n not in own]), round_ @ carry[:3, :3].T + carry[:3, 3], np.concatenate([t for n, t in there.items() if n in holds])
		jet, held, holder = stood(0.0, 0.0)
		corners = held.reshape(-1, 3)
		middle = corners[:: max(len(corners) // 60, 1)]
		over = jet[(jet.min(1)[:, 0] < middle[:, 0].max()) & (jet.max(1)[:, 0] > middle[:, 0].min())]
		bare = sum(not pierced(np.broadcast_to(p, (len(over), 3)), np.broadcast_to(p - [0, 2.0, 0], (len(over), 3)), over).any() for p in middle)
		rows += [(f"{what}, doors shut: its faces through the jet", 0, through(held, jet), 0), (f"{what}, doors shut: places on it with no skin under", 0, bare, 0)]
		if not drive.endswith(".rail"):
			lug = corners[(np.abs(corners - seat["mount"])[:, [0, 2]] < 0.1).all(1)]
			rows.append((f"{what}: how far its lug stands short of what holds it, mm", 0, 1000 * min(reach(p, holder) for p in lug[lug[:, 1] > lug[:, 1].max() - 0.001]), 10))      # a lug has room in its hook
		steps = [stood(1.0, out) for out in np.linspace(0, 1, 9)]
		rows.append((f"{what}, doors open: its faces through the jet, worst of its launcher's travel", 0, max(through(h, j) for j, h, _ in steps), 0))
		if drive.endswith(".rail"):
			rows.append((f"{what}, doors open: its launcher's faces through the jet, worst of its travel", 0, max(through(l, j) for j, _, l in steps), 0))
	return rows + [("stores measured in their bays", 5, sum("skin under" in r[0] for r in rows), 0)]


def under(model, name):
	# A node and every one that stands on it
	beside, found = [next(i for i, n in enumerate(model.nodes) if n["name"] == name)], set()
	while beside:
		node = model.nodes[beside.pop()]
		found.add(node["name"])
		beside += node["children"]
	return found


def parted(model, document):
	# A wing that comes away: what goes and what stays at the tear, no face's back seen on either, nothing of the break seen
	# while the wing is whole, and its two halves one surface as the load bends it and its leading edge droops
	joints, tear = verify.joints(document), TEAR
	rest, rows, pieces = model.parts(), [], split(model)
	for side, m in (("left", -1), ("right", 1)):
		gone = under(model, document["points"]["sheds"][side]) & set(rest)
		reach = lambda names: np.concatenate([rest[n].reshape(-1, 3) for n in names])[:, 2] * m
		rows += [(f"torn {side}: parts that go", 3, len(gone), 0), (f"torn {side}: how far they reach inboard of the tear", 0, max(tear - reach(gone).min(), 0), 0.001),
			(f"torn {side}: how far the wing left behind reaches past it", 0, max(reach([f"{n}_{side}" for n in ("wing", "flap_leading", "flaperon")]).max() - tear, 0), 0.001)]
		for word, own, texel in (("the jet without it", False, 0.014), ("the half that goes", True, 0.006)):
			what, *found = leaks(looks([q for q in pieces if (q[1].split(":")[0] in gone) == own], texel, 9), texel, 0.004)
			rows.append((f"torn {side}: {word}: {what}", *found))
	for name in ("wing", "flap_leading"):      # the corners both halves have at the tear: how far apart the load leaves them
		one, two = (rest[f"{name}{word}_right"].reshape(-1, 3) for word in ("", "_outer"))
		a, b = (np.flatnonzero(np.abs(v[:, 2] - tear) < 1e-4) for v in (one, two))
		apart, which = verify.nearest(one[a], two[b])
		a, b = a[apart < 1e-4], b[which[apart < 1e-4]]
		rows.append((f"{name}: corners its halves share at the tear, twenty or more", 20, min(len(np.unique(one[a].round(4), axis=0)), 20), 0))
		for load, droop in ((9.0, 0.0), (-3.0, 0.0), (9.0, 1.0)):
			posed = model.parts(verify.pose(joints, {"load": load, "slat": droop * math.radians(30)}))
			step = np.linalg.norm(posed[f"{name}_right"].reshape(-1, 3)[a] - posed[f"{name}_outer_right"].reshape(-1, 3)[b], axis=1)
			rows.append((f"{name}: its halves apart at {load:g} g{', drooped' if droop else ''}, mm", 0, 1000 * step.max(initial=0), 1.0))
	return rows


def marked(model):
	# A model's parts, what a torn wing's break shows told apart: the wing's metal and primer within a hand of the tear, which a
	# painted build wears as fittings, as it does the coves at the hinges fore and aft of the wing's box
	parts = []
	for t, name in split(model):
		node, material = name.split(":")
		station, nose = 12 - t[..., 0], node.startswith("flap_leading_")
		box = (station > 12.72).all(1) & (station < 15.1).all(1)
		own = (np.abs(np.abs(t[..., 2]) - TEAR) < 0.1).all(1) & (nose or node.startswith("wing_")) & (material in ("metal", "primer") or (material == "fittings") & (nose | box))
		parts += [(t[k], word) for k, word in ((own, "break"), (~own, name)) if k.any()]
	return parts


def aboard(model, document):
	# What a round can hit inside (points.vitals): an engine within the skin, a tank and the gun's drum clear of all that is
	# drawn, and each with skin over and under its whole length
	every, skin, rows = np.concatenate(list(model.parts().values())), np.concatenate(list(model.parts(materials=["paint", "under", "skin"]).values())), []
	for kind in ("engines", "tanks", "drum"):
		for k, one in enumerate(document["points"]["vitals"][kind]):
			a, b = np.array(one["ends"])
			line = a + (b - a) * np.linspace(0, 1, 13)[:, None]
			room = min(reach(p, skin if kind == "engines" else every) for p in line)
			clad = sum(all(pierced(np.broadcast_to(p, (len(skin), 3)), np.broadcast_to(p + [0, way, 0], (len(skin), 3)), skin).any() for way in (3.0, -3.0)) for p in line)
			rows += [(f"{kind} {k}: how far it stands out of its room", 0, max(one["radius"] - room, 0.0), 0.05 if kind == "engines" else 0.001), (f"{kind} {k}: its places with skin over and under", len(line), clad, 0)]
	return rows


def fired(model, document):
	# What the gun fires: lines ahead from the middle and the rim of its bore, which nothing drawn may cross, and one back into its cap
	every, at = np.concatenate(list(model.parts().values())), np.array(document["points"]["gun"]["muzzle"])
	bore = FACTS["gun"]["calibre"]["value"] / 2000 * np.array([(0, 0, 0), *((0, math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, 13)[:-1])])
	meets = lambda p, x: pierced(np.broadcast_to(p, (len(every), 3)), np.broadcast_to(p + [x, 0, 0], (len(every), 3)), every).any()
	return [("lines from the gun's bore that meet the jet", 0, sum(meets(at + b + [0.001, 0, 0], 12.0) for b in bore), 0), ("its muzzle at its cap", 1, int(meets(at, -0.12)), 0)]


def glazed(model, document):
	# The outside lamps whose glass, at the place the points file gives, wears no finish the game lights it by (engine.ts LENSES)
	named, dark = {("position", "red"): "port", ("position", "green"): "starboard", ("position", "white"): "tail", ("beacon", "white"): "flash"}, 0
	for lamp in document["points"]["lights"].values():
		glass = named.get((lamp["kind"], lamp["colour"]))
		if glass:
			own = model.parts(materials=[glass]).get(lamp["node"], np.zeros((0, 3, 3)))
			dark += not len(own) or reach(np.array(lamp["position"]), own) > 0.03
	return "outside lamps the game cannot light", 0, dark, 0


def undrawn(told, document):
	# The skin the engine leaves out with every door shut (game/joints.ts, bays), m2: a well stands open where it was
	joints, out = document["joints"], 0.0
	every = {"gear.doors": {"drives": ["gear.nose", "gear.main"], "doors": ["gear_nose_brace"]}, **document["points"]["bays"]}   # the engine's own, unless the file has one
	kept = lambda name, bay: name in bay["doors"] or {"door", "doors"} & set(name.split("_"))
	away = {name for bay in every.values() for name, joint in joints.items() if joint.get("drive") in bay["drives"] and not kept(name, bay)}
	for t, name in told:
		part, _, finish = name.partition(":")
		if part in away and finish in ("skin", "paint", "under"):
			out += np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2
	return "skin that goes with the stowed gear and launchers, m2", 0, out, 0


def aircraft(glb, points, missiles):
	model, document = verify.Model(glb), json.loads(Path(points).read_text())
	rest = model.parts()
	whole = np.concatenate(list(rest.values()))
	rows = [("overall length", FACTS["overall"]["length"]["value"], np.ptp(np.concatenate([rest["body"]])[..., 0]), 0.05), ("span", FACTS["overall"]["span"]["value"], np.ptp(whole[..., 2]), 0.05)]
	wrong, closed = zip(*(inward(t) for t in rest.values()))
	rows += [("closed islands facing inward", 0, sum(wrong), 0), ("closed islands found", 1, min(sum(closed), 1), 0)]
	for name in ("wing", "wing_outer", "tailplane", "aileron", "flaperon", "flap_leading", "flap_leading_outer", "extension"):
		a, b = (np.unique(np.round(rest[f"{name}_{s}"].reshape(-1, 3), 5), axis=0) for s in ("left", "right"))
		rows.append((f"{name}: its pair mirrored", 0, verify.nearest(a[:: max(len(a) // 900, 1)] * [1, 1, -1], b)[0].max(), 0.001))
	bare, sunk = housed(rest["cockpit"])
	rows += [("nose well's roof bare to the cockpit", 0, bare, 0), ("cockpit reaching into the nose well", 0, sunk, 0)]
	for side, out in (("left", -1), ("right", 1)):      # which way a jet goes as its nozzle turns down: in from straight down
		joint = document["joints"][f"vector_{side}"]
		_, down, across = np.cross(joint["axis"], [-1, 0, 0]) * joint["keys"][-1][1]
		rows.append((f"nozzle {side}: its plane off vertical", FACTS["nozzles"]["cant"]["value"], np.degrees(np.arctan2(-out * across, -down)), 0.5))
	rows.append(("windscreen's heating strips off its glass", 0.003, wires(model), 0.004))
	told = marked(model)
	views = list(looks(told, 0.014))
	rows += [undrawn(told, document), leaks(views, 0.014, 0.004), ("the break's faces, five hundred or more", 500, min(sum(len(t) for t, name in told if name == "break"), 500), 0), ("the break seen while the wing is whole, square centimetres", 0, 1e4 * most(looks(told, 0.004, about="break"), 0.004, False).get("break", (0.0,))[0], 1.0), *parted(model, document)]
	rows += [torn(glb, model, 5.0), *embers(glb, model), *lit(glb, document["joints"]), *loaded(model, document, missiles), *aboard(model, document), *fired(model, document), glazed(model, document), *refracting(glb)]
	return rows + rig(model, document)


def missile(name, glb, points):
	model, document, cited = verify.Model(glb), json.loads(Path(points).read_text()), FACTS["missiles"][CITED[name]]
	joints, at = document["joints"], document["points"]
	whole = np.concatenate(list(model.parts().values()))
	metres = lambda entry: entry["value"] * {"m": 1, "mm": 0.001}[entry["unit"]]
	rows = [("length", metres(cited["length"]), np.ptp(whole[..., 0]), 0.02), ("nose", at["nose"][0], whole[..., 0].max(), 0.005)]
	reach = lambda fins: 2 * np.hypot(*np.concatenate([t.reshape(-1, 3) for n, t in model.parts().items() if n.startswith("fin_") == fins])[:, 1:].T).max()
	if "wings" in cited:
		rows.append(("wings, tip to tip", metres(cited["wings"]), reach(False), 0.03))
	elif "wing" in ARMS[name]:     # no span is cited: as the photos measure it
		rows += [(f"{part}s, tip to tip", 2 * max(r for _, r in ARMS[name][part]["value"]), reach(part == "fin"), 0.01) for part in ("wing", "fin")]
	rows += [("closed islands facing inward", 0, sum(inward(t)[0] for t in model.parts().values()), 0), ("its fins or canards without a joint", 0, sum(c not in joints and c.replace("fin", "canard") not in joints for c in CONTROLS), 0)]
	if any(j["drive"] == "fold" for j in joints.values()):
		folded = np.concatenate(list(model.parts(verify.pose(verify.joints(document), {"fold": 1.0})).values()))
		rows += [("folded, across", FOLDED, np.ptp(folded[..., 2]), 0.03), ("folded, hooks to belly", FOLDED, np.ptp(folded[..., 1]), 0.03)]
	if any("_panel_" in node["name"] for node in model.nodes):
		rows += shut(glb, model)
	if any(node["name"].startswith("wing_main_") for node in model.nodes):
		rows += shaded(glb, model)
	rows += [leaks(looks(split(model), 0.003), 0.003, 0.0006), torn(glb, model, 0.5)]
	return rows + rig(model, document)


def main():
	kind, rest = sys.argv[1], sys.argv[2:]
	rows = {"guesses": ledger, "aircraft": aircraft, "missile": missile}[kind](*rest)
	bad = [r for r in rows if not abs(r[2] - r[1]) <= r[3]]
	for what, expected, measured, slack in rows:
		print(f"{'FAIL' if (what, expected, measured, slack) in bad else 'ok':5}{what}: {measured:.4g} against {expected:.4g} (+/- {slack:g})")
	sys.exit(1 if bad else 0)


main()
