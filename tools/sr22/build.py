# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the SR22 or the SR22T (claude/plans/air-sr22.md, Contract) and its points file from nothing on each run: the shape is
# exterior.py's, laid on two painted sheets and written by ../sheets.py, the paint paint.py's. numpy and Pillow; Blender only traces
# the occlusion and what nobody can see, which a draft goes without.
#
# usage: python3 -I build.py sr22|sr22t OUT.glb OUT.json [--draft] [--size TEXELS] [--cache DIR] [--scratch DIR] [--cockpit COCKPIT.glb]
import json, math, os, sys, tempfile, time, types
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import exterior  # noqa: E402
import fewer  # noqa: E402
import paint  # noqa: E402
import sheets  # noqa: E402
import unseen  # noqa: E402

SMOOTH = {"paint": 38, "white": 38, "glass": 50, "lens": 50, "seal": 38, "cockpit": 60, "fabric": 60, "propeller": 45, "rubber": 45, "metal": 45, "exhaust": 60, "dark": 30}
WINGS = ("wing", "tip", "aileron", "flap", "bracket", "tailplane", "elevator", "horn", "pant", "leg", "neck", "blade", "spinner", "twin", "whip", "puck", "pitot")   # what lies on the sheet the body leaves to them
CLEAR = ("glass", "lens")   # drawn apart, as what is behind them shows,
LIT = ("port", "starboard", "flash")   # and so are these, which the game lights by name (engine.ts LENSES)
MARKED = 2.5   # how fine a blade's forward face lies, which carries the maker's small plate
SPARE = 0.4   # how fine a plain finish lies on its sheet beside the paint, which carries the lines and marks
AWAY = ("wing_outer", "flap", "aileron", "elevator", "gear", "propeller")   # and every part of these, so that each is drawn in one go
SHEETS = ("paint", "wings")
PARTED = ("door_right", "door_left", "door_baggage", "parachute_cover", "strap_cover_right", "strap_cover_left", "wing_outer_right", "wing_outer_left")   # cut from the skin, whose shading they keep
REACH, SAMPLES = 1.2, 64
INSIDES = {"door_baggage": 1.0, "door_right": 0.5, "door_left": 0.5}   # how much of the shade on a door's inside is what it has when open
OFF = 0.0002   # metres a surface may move as its triangles are thinned: under a pixel from a foot away
STEP = 0.002   # and where a sliver the thinning left standing out of the surface is swapped away: held to OFF there, one stood through the letters
DEEP = {"dark": 0.0006, "cockpit": 0.0006}   # and what stands behind the panes or inside an opening, which nobody comes so near
THIN = ("leg.seam", "leg.screw", "spinner.screw", "flange", "louvre", "chin.", "bracket.")   # left as they are: thin over another surface, which would come through them
UNDER = 0.003   # and so is that surface, this near them, metres


def room(soup):
	"""How far each triangle may move as they are thinned, metres."""
	off, patch = np.array([DEEP.get(p, OFF) for p in soup.paint]), np.array(soup.patch)
	thin = np.char.startswith(patch, THIN[0])
	for name in THIN[1:]:
		thin |= np.char.startswith(patch, name)
	low, high = soup.places.min(1) - UNDER, soup.places.max(1) + UNDER
	off[thin] = 0
	for name in np.unique(patch[thin]):
		mine = np.flatnonzero(patch == name)
		near = np.flatnonzero((low < soup.places[mine].max((0, 1))).all(1) & (high > soup.places[mine].min((0, 1))).all(1))
		for some in np.array_split(near, len(near) // 5000 + 1):
			meet = (low[some][:, None] < soup.places[mine].max(1)).all(2) & (high[some][:, None] > soup.places[mine].min(1)).all(2)
			off[some[meet.any(1)]] = 0
	return off


RIGID = ("airframe", "wing_outer_right", "wing_outer_left")   # never move against each other
JOINT = 0.0014   # metres: how far apart two edges may lie that are meant to meet, as the most of them do
ONE = 0.0003   # and two points of them that become one


def joined(soup, reach=JOINT, one=ONE):
	"""The wing's skins where they meet, brought to the same points: each stretch is laid at its own spacing and thinned by itself, and
	whatever lies behind a crack shows through it as dots. Only a stretch's own rim is ever cut, so that no cut calls for another."""
	names = [n for n in fewer.KEPT if hasattr(soup, n)]
	node, patch, paint_ = np.array(soup.node), np.array(soup.patch), np.array(soup.paint)
	mine = np.isin(node, RIGID) & (np.char.startswith(patch, "wing.") | np.char.startswith(patch, "tip.")) & (paint_ == "paint")
	p, f, of = soup.places[mine].reshape(-1, 3), None, np.flatnonzero(mine)
	normals, sheet = soup.normals[mine], np.unique(patch, return_inverse=True)[1]
	_, first, f = np.unique(np.round(p / 1e-6).astype(np.int64), axis=0, return_index=True, return_inverse=True)
	p, f = p[first], f.reshape(-1, 3)

	def rims():
		"""Each stretch's own open edges: the stretch, and the edge."""
		rows = np.concatenate([np.column_stack([sheet[of], np.sort(f[:, k], 1)]) for k in ([0, 1], [1, 2], [2, 0])])
		edges, count = np.unique(rows, axis=0, return_counts=True)
		return edges[count == 1]

	def whole():
		keep = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 2] != f[:, 0])
		return f[keep], normals[keep], of[keep]
	# rims' points that all but coincide become one
	some, to = np.unique(rims()[:, 1:]), np.arange(len(p))
	for i, a in enumerate(some):
		if to[a] == a:
			close = some[i + 1:][np.linalg.norm(p[some[i + 1:]] - p[a], axis=1) < one]
			to[close[to[close] == close]] = a
	f = to[f]
	f, normals, of = whole()
	merged, split = int((to != np.arange(len(p))).sum()), 0
	# and a point of one that lies along another's becomes a corner there
	for _ in range(40):
		edges = rims()
		some, inner = np.unique(edges[:, 1:]), {}
		owned = {q: set(edges[edges[:, 0] == q, 1:].ravel().tolist()) for q in np.unique(edges[:, 0]).tolist()}
		for q, a, b in edges.tolist():
			long, from_, to_ = np.linalg.norm(p[b] - p[a]), np.linalg.norm(p[some] - p[a], axis=1), np.linalg.norm(p[some] - p[b], axis=1)
			on = np.flatnonzero((from_ < long) & (to_ < long))
			t = (p[some[on]] - p[a]) @ (p[b] - p[a]) / long ** 2
			on, t = (v[np.linalg.norm(p[a] + t[:, None] * (p[b] - p[a]) - p[some[on]], axis=1) < reach] for v in (on, t))
			line = [c for c in some[on[np.argsort(t)]].tolist() if c not in owned[q]]
			if line:
				inner[q, a, b] = line
		cuts = {}
		for i, (x, y, z) in enumerate(f.tolist()):   # one edge of a triangle at a time
			for k, (a, b) in enumerate(((x, y), (y, z), (z, x))):
				if (sheet[of[i]], min(a, b), max(a, b)) in inner:
					cuts[i] = k
					break
		if not cuts:
			break
		more = []
		for i, k in cuts.items():
			a, b, c = np.roll(f[i], -k).tolist()
			na, nb, nc = np.roll(normals[i], -k, 0)
			line = inner[sheet[of[i]], min(a, b), max(a, b)]
			line = [a, *(line if a < b else line[::-1]), b]
			t = np.linalg.norm(p[line] - p[a], axis=1) / np.linalg.norm(p[b] - p[a])
			n = na + (nb - na) * t[:, None]
			n /= np.linalg.norm(n, axis=1)[:, None]
			more += [((u, v, c), np.array([n[j], n[j + 1], nc]), of[i]) for j, (u, v) in enumerate(zip(line, line[1:])) if c not in (u, v)]
		split += len(cuts)
		rest = np.ones(len(f), bool)
		rest[list(cuts)] = False
		f, normals, of = f[rest], normals[rest], of[rest]
		if more:
			f, normals, of = (np.concatenate([old, np.array(new)]) for old, new in zip((f, normals, of), zip(*more)))
	else:
		raise ValueError(f"the wing's joints are still being cut: {len(cuts)}")
	# a sliver thinner than the crack it was drawn across has turned over: the skins either side of it overlap without it
	way = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
	keep, size = (way * normals.sum(1)).sum(1) > 0, np.linalg.norm(way, axis=1)
	if size[~keep].sum() > 0.001 * size.sum():
		raise ValueError("the wing's skins are wound against their normals")
	f, normals, of = f[keep], normals[keep], of[keep]
	left = np.flatnonzero(~mine)
	rows = left.tolist() + of.tolist()
	soup.places, soup.normals = np.concatenate([soup.places[left], p[f]]), np.concatenate([soup.normals[left], normals])
	for n in names:
		held = getattr(soup, n)
		setattr(soup, n, [held[i] for i in rows])
	return merged, split


def order(joints, nodes):
	"""Every node after the one it rides on."""
	out = {}

	def put(name):
		if name in out:
			return
		j = joints.get(name)
		if j and j["parent"]:
			put(j["parent"])
		out[name] = (j["parent"], tuple(float(round(v, 6)) for v in exterior.metres(j["at"]))) if j else (None, (0.0, 0.0, 0.0))
	for name in [*nodes, *joints]:
		put(name)
	return out


def gather(variant):
	m = exterior.assemble(variant)
	return m, faces(m)


def faces(m):
	"""A shape's faces, each with its finish, its patch, its sheet and its shading."""
	soup = sheets.Soup()
	soup.nodes, soup.patch, places = order(m.joints, m.parts), [], []
	for node, part in m.parts.items():
		for patch, (points, faces, finish) in part.patches.items():
			p = exterior.metres(points)[faces]
			keep = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) > 2e-10
			p = p[keep]
			places.append(p)
			soup.node += [node] * len(p)
			soup.paint += [finish] * len(p)
			soup.patch += [patch] * len(p)
			soup.wears += [finish if finish in CLEAR + LIT else "wings" if patch.split(".")[0] in WINGS or node.startswith(AWAY) else "paint"] * len(p)
			soup.smooth += [math.cos(math.radians(SMOOTH.get(finish, 40)))] * len(p)
	soup.places = np.concatenate(places)
	# a panel cut from the skin is shaded with it
	own, soup.node = soup.node, ["airframe" if n in PARTED else n for n in soup.node]
	soup.normals = sheets.normals(soup)
	soup.node = own
	return soup


def marked(soup, index, count):
	"""Which islands are the forward faces of the propeller's blades."""
	on = np.flatnonzero((index >= 0) & np.array([p.startswith("blade.") and p[6:].isdigit() for p in soup.patch], bool))
	p = soup.places[on]
	across = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
	ahead, whole = np.bincount(index[on], across[:, 0], count), np.bincount(index[on], np.linalg.norm(across, axis=1), count)
	return ahead > 0.5 * np.maximum(whole, 1e-12)


def lay(soup, size):
	"""Each painted face's place on its sheet; the metres a texel covers, by triangle."""
	wears = np.array(soup.wears)
	# a thin sheet's two sides stand on the same corners, where no face would find its one neighbour, and each would be an island alone
	aside = types.SimpleNamespace(**vars(soup))
	aside.places = soup.places + 50.0 * np.char.endswith(np.array(soup.patch), ".back")[:, None, None]
	# an island ends where the body's sheet hands over to the wings': one across it would have a place on neither
	index, count = sheets.islands(aside, SHEETS, np.select([wears == n for n in SHEETS], range(len(SHEETS)), -1))
	corners, boxes = sheets.spread(aside, index, count)
	first = np.zeros(count, int)
	first[index[index >= 0]] = np.flatnonzero(index >= 0)
	fine = np.where(np.isin(np.array(soup.paint)[first], list(paint.PLAIN)), SPARE, 1.0)
	fine[marked(soup, index, count)] = MARKED
	soup.uv, soup.island, texel = np.zeros((len(index), 3, 2)), index, np.ones(len(index), np.float32)
	for name in SHEETS:
		faces, mine = np.flatnonzero(wears == name), np.flatnonzero(wears[first] == name)
		soup.uv[faces], scale, used = sheets.laid(corners, boxes, index, mine, faces, fine, size)
		if len(faces) and not (soup.uv[faces].min() >= 0 and soup.uv[faces].max() <= 1):
			raise ValueError(f"{name}: faces laid off the sheet")
		texel[faces] = 1 / (scale * fine[index[faces]])
		print(f"{name}: {len(faces)} triangles, {len(mine)} islands, {1000 / scale:.2f} mm a texel at {size}, {used:.0%} of the sheet", flush=True)
	return texel


def evened(soup, name, shade, turns=2):
	"""A sheet's share of the sky, 0..255, with the grain of its sampling taken out: each texel the mean of those within three of it on its own island
	that say about the same, so that a shadow keeps its edge."""
	high, wide = shade.shape
	_, index, _ = sheets.raster(soup, name, (wide, high))
	island = np.where(index >= 0, soup.island[index], -1)
	out = shade.astype(np.float32)
	taps = [(y, x) for y in range(-3, 4) for x in range(-3, 4) if x * x + y * y <= 10]
	pair = lambda y, x: ((slice(max(-y, 0), high - max(y, 0)), slice(max(-x, 0), wide - max(x, 0))), (slice(max(y, 0), high - max(-y, 0)), slice(max(x, 0), wide - max(-x, 0))))
	# the bake leaves black a texel whose middle lies on the line between two faces: one black among lit ones takes their mean
	total, lit, own = np.zeros_like(out), np.zeros_like(out), np.zeros_like(out)
	for y, x in taps:
		here, there = pair(y, x)
		same = (island[here] >= 0) & (island[there] == island[here])
		total[here] += same * out[there]
		lit[here] += same & (out[there] > 0)
		own[here] += same
	missed = (out == 0) & (lit > 0) & (lit * 3 >= own * 2)
	out[missed] = total[missed] / lit[missed]
	for _ in range(turns):
		total, weight = np.zeros_like(out), np.zeros_like(out)
		for y, x in taps:
			here, there = pair(y, x)
			w = np.exp(np.float32(-(x * x + y * y) / 8) - ((out[there] - out[here]) / 32) ** 2) * (island[there] == island[here])
			total[here] += w * out[there]
			weight[here] += w
		out = np.where((island >= 0) & (out > 0), total / np.maximum(weight, 1e-6), out)
	return (out + 0.5).astype(np.uint8)


def bled(soup, made, size, reach=12, quality=(96, 98)):
	"""Each sheet's colour and surface again with every island's edge carried `reach` texels out over the bare sheet: a JPEG rings all through a block of
	eight texels that holds another colour, which shows on a glossy finish as patches along its seams."""
	for name, files in made.items():
		known = sheets.grown(sheets.raster(soup, name, (size, size))[1]) >= 0
		for file, q in zip(files, quality):
			picture = np.array(Image.open(file))
			while len(known) > len(picture):
				known = known.reshape(len(known) // 2, 2, -1, 2).all((1, 3))
			had = known.copy()
			for _ in range(reach):
				before = had.copy()
				for to, of in ((np.s_[1:], np.s_[:-1]), (np.s_[:-1], np.s_[1:]), (np.s_[:, 1:], np.s_[:, :-1]), (np.s_[:, :-1], np.s_[:, 1:])):
					take = ~had[to] & before[of]
					picture[to][take] = picture[of][take]
					had[to] |= take
			Image.fromarray(picture).save(file, "JPEG", quality=q, subsampling=0)
	return made


def shading(soup):
	"""What shades the sheets: everything but the panes, which let the sky in."""
	keep = np.flatnonzero(~np.isin(np.array(soup.paint), CLEAR))
	return types.SimpleNamespace(places=fewer.apart(soup.places[keep]), normals=soup.normals[keep], uv=soup.uv[keep], island=soup.island[keep], **{k: [getattr(soup, k)[i] for i in keep.tolist()] for k in ("node", "wears", "paint")})


def ajar(m, solid):
	"""The same with the doors open and only their insides to be shaded, and by triangle how much of that shade each takes: a door's inside is
	shut up in the dark at rest, and seen when it opens; a cabin door's is seen shut as well, through the windows across from it."""
	node, share = np.array(solid.node), np.zeros(len(solid.node), np.float32)
	places, normals = solid.places.copy(), solid.normals.copy()
	turned = exterior.posed(m, unseen.travel(m, {j["drive"]: 1.0 for j in m.joints.values() if j["drive"].startswith("door.")}))
	for name, part in INSIDES.items():
		share[(node == name) & (np.array(solid.paint) == "cockpit")] = part
	for name, matrix in turned.items():
		mine = node == name
		places[mine], normals[mine] = places[mine] @ matrix[:3, :3].T + matrix[:3, 3], normals[mine] @ matrix[:3, :3].T
	return types.SimpleNamespace(places=places, normals=normals, uv=solid.uv, node=solid.node, wears=[w if s else "" for w, s in zip(solid.wears, share.tolist())]), share


def lit(solid, share, shut, open_):
	"""The share of the sky by sheet, the doors' insides given theirs of what they see open."""
	out = {}
	for name, rest in shut.items():
		index = sheets.raster(solid, name, rest.shape[::-1])[1]
		part = np.where(index >= 0, share[index], 0)
		out[name] = np.where(part > 0, rest * (1 - part) + open_[name] * part + 0.5, rest).astype(np.uint8)
	return out


def channel(count=12):
	"""The line a forward strap lies along, starboard, from its plate to the parachute's cover: evenly spaced places on the skin, and the way
	out of it at each. The port one is its mirror."""
	line = exterior.A.through(exterior.FACTS["rig"]["straps"]["channel"]["middle"], 4) / [1, exterior.GIRTH]
	on = np.array([exterior.A.place(*q) for q in line])
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(on, axis=0), axis=1))])
	made = []
	for d in np.linspace(0, along[-1], count):
		s, turn = (float(np.interp(d, along, line[:, k])) for k in (0, 1))
		made.append({"at": [round(float(v), 5) for v in exterior.metres(exterior.A.place(s, turn))], "out": [round(float(v), 4) + 0.0 for v in exterior.A.way(s, turn) * [-1, 1, 1]]})
	return made


def points(m, variant):
	"""What the engine and the server read of the model, in metres."""
	f, at = exterior.FACTS, lambda v: [round(float(q), 5) for q in exterior.metres(v)]
	g, e, w = f["gear"], f["exhaust"]["pipe"], f["layout"]["points"]
	pick = lambda name: w[name]["at"] if isinstance(w[name], dict) else w[name]
	pair = lambda v: {"left": at(np.array(v) * [1, 1, -1]), "right": at(v)}
	joints = {}
	for name, j in m.joints.items():
		joints[name] = {"motion": {"turn": "rotate", "slide": "slide", "show": "show"}[j["kind"]], **({"axis": [round(float(v), 5) for v in j["axis"]]} if j["axis"] is not None else {}), "drive": j["drive"], "keys": j["keys"]}
	stance = f["rig"]["stance"]
	wheel = lambda k, axle: {"axle": axle, "radius": round(g[k]["tyre"][0] * 0.0254, 4), "width": round(g[k]["tyre"][1] * 0.0508, 4), "static": stance[k], "full": f["rig"]["travel"][k]}
	main = pair(exterior.A.flown(g["main"]["axle"]))
	axle, sole = np.array(g["main"]["axle"]), g["main"]["tyre"][0]
	crew, straps = f["rig"]["crew"], f["rig"]["straps"]
	keel = [[s, exterior.A.AXIS - float(exterior.A.section(s, np.linspace(0, np.pi, 9))[0]), 0] for s in f["rig"]["belly"]["stations"]]
	return {
		"frame": {"origin": {"station": 145, "waterline": 90, "buttline": 0}},
		"preview": {"azimuth": 55, "elevation": 10},     # degrees: where the flight setup pages picture it from, its side, wing and registration filling their low box
		"joints": joints,
		"points": {
			"propeller": {"hub": at(exterior.A.DISC), "axis": [round(float(v), 6) for v in exterior.A.THRUST * [1, -1, 0]], "radius": 0.9906, "blades": 4 if variant == "sr22t" else 3},
			"gear": {"nose": wheel("nose", at(g["nose"]["axle"])), **{side: wheel("main", main[side]) for side in main}},
			"ground": at(exterior.A.standing(axle) - [0, sole, 0])[1],
			"eye": at(crew["eye"]),
			"seat": at(crew["hips"]),
			"belly": [at(v) for v in [*keel, f["rig"]["belly"]["tail"]]],
			"lights": {name: {"position": at(place), "colour": colour, "kind": kind} | ({"node": "wing_outer_right" if place[2] > 0 else "wing_outer_left"} if abs(place[2]) > exterior.BREAK else {}) for name, (place, colour, kind) in sorted(m.lights.items())},
			"parachute": {"rocket": at(straps["rocket"]), "straps": {**pair(straps["fore"]), "aft": at(straps["aft"])}, "lip": at(exterior.A.place(float(exterior.outline("cover parachute")[:, 0].min()), np.pi)), "channel": channel()},
			"vapour": {"tip": at(pick("tip_aft"))},
			"exhaust": pair([*e["to"], e["middle"]]),
			"wingtips": pair(pick("tip_aft")),
		},
	}


def measured(variant):
	"""The sizes each distant stage stands in below, which claude/scripts/air/stagemeasure.py measured in the game into the shipped
	data file: carried over, they are the last model's, so measure again after changing a model or a distant stage."""
	for name in (f"{variant}.json", f"{variant}-new.json"):
		path = HERE.parent.parent / "web/src/assets" / name
		stages = json.loads(path.read_text()).get("stages") if path.exists() else None
		if stages:
			print(f"{name}: the shipped stage sizes kept, {stages}; measure them again with claude/scripts/air/stagemeasure.py")
			return {"stages": stages}
	return {}


def main():
	words = sys.argv[1:]
	options = {}
	for name in ("size", "cache", "scratch", "cockpit"):
		if f"--{name}" in words:
			i = words.index(f"--{name}")
			options[name] = words[i + 1]
			del words[i:i + 2]
	draft = "--draft" in words
	variant, model, data = [w for w in words if w != "--draft"]
	if not draft and "cockpit" not in options:
		raise SystemExit("--cockpit: the cockpit's own model, past which the seats see")
	model, data = Path(model).resolve(), Path(data).resolve()
	for old in (model, data):
		old.unlink(missing_ok=True)
	began, size = time.time(), int(options.get("size", 2048 if draft else 4096))
	m, soup = gather(variant)
	print(f"{time.time() - began:.0f} s: {len(soup.node)} triangles gathered", flush=True)
	fewer.simpler(soup, room(soup), options.get("scratch"), STEP)
	print(f"{time.time() - began:.0f} s: {len(soup.node)} triangles after thinning", flush=True)
	print("{} points of the wing's joints made one, {} edges cut to meet them".format(*joined(soup)), flush=True)
	if not draft:
		unseen.left(soup, unseen.kept(m, soup, options["cockpit"], options.get("cache"), variant, options.get("scratch")))
		print(f"{time.time() - began:.0f} s: {len(soup.node)} triangles seen", flush=True)
	texel = lay(soup, size)
	sky = None
	if not draft:
		half = {n: (size // 2, size // 2) for n in SHEETS}
		solid = shading(soup)
		moving = ~np.isin(solid.node, ("airframe", "cockpit", "wing_outer_right", "wing_outer_left"))
		(swung, share), shades = ajar(m, solid), []
		for name, thing in ((f"occlusion-{variant}", solid), (f"occlusion-open-{variant}", swung)):
			key, bake = sheets.occlusion(thing, half, moving, REACH, SAMPLES, options.get("scratch"))
			shades.append(sheets.kept(options.get("cache"), name, key, bake))
		sky = {n: np.repeat(np.repeat(evened(soup, n, v), 2, 0), 2, 1) for n, v in lit(solid, share, *shades).items()}
		print(f"{time.time() - began:.0f} s: shaded", flush=True)
	with tempfile.TemporaryDirectory(dir=options.get("scratch")) as folder:
		made = sheets.pictures(soup, {n: (size, size) for n in SHEETS}, texel, sky, {n: lambda: paint.brush(soup, variant) for n in SHEETS}, paint.BLANK, folder, quality=(100, 100, 94), fill=True)   # no blank for the smaller copies to pick up
		bled(soup, made, size)
		print(f"{time.time() - began:.0f} s: painted", flush=True)
		sheets.write(soup, made, model, variant, paint.PLAIN, "apps/air/tools/sr22/build.py")
	paint.glaze(model, exterior.lettering(m), exterior.disc(4 if variant == "sr22t" else 3))
	data.write_text(json.dumps(points(m, variant) | measured(variant), indent=1) + "\n")
	print(f"{time.time() - began:.0f} s: written", flush=True)


if __name__ == "__main__":
	main()
