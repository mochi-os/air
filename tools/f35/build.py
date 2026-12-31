# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the F-35 (claude/plans/air-f35.md, Contract) from nothing on each run: its nodes and joints (parts.py) laid on sheets, shaded
# (occlude.py, which runs Blender), painted (paint.py) and written as one glTF binary (../sheets.py) with its points file beside it.
#
# usage: python3 -B build.py OUT.glb OUT.json [--draft] [--cache DIR] [--scratch DIR]
#   --draft: sheets a quarter of their size and no occlusion, for a look
import copy, json, os, struct, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
sys.dont_write_bytecode = True
import numpy as np

import airframe
import bays
import dorsal
import fitout
import flat
import flex
import gear
import hook
import lift
import nozzle
import paint
import parts
import pod
import pylon
import refuelling
import shade
import sheets
import unseen

ORIGIN = airframe.FACTS["layout"]["origin"]["s"]
INCH = 0.0254
EYE = json.load(open(os.path.join(HERE, "interior.json")))["eye"]["at"]
SIZES = {"paint": (8192, 8192), "team": (4096, 4096), "fitting": (4096, 4096), "cockpit": (4096, 4096), "pod": (2048, 2048)}        # texels across and down
# What wears no sheet, by the engine's names: only `glass` is seen through, and a name with glass, screen or oleo in it keeps its sheen
PLAIN = {"canopy": "glass", "glass": "lights", "sensor": "sensor_glass", "visor": "visor_glass", "display": "screen"}
CABIN = ("interior", "cord", "cushion", "suit", "vest", "helmet")
TEAM = ("rudder", "flaperon", "flap_leading", "flap_trailing", "aileron")        # what the engine tints: the surfaces that end at a joint all round
WEIGHT = {"duct": 0.5, "dark": 0.35, "burner": 0.6, "hose": 0.7}        # a finish's share of its sheet's density
LINED = 0.5        # what is not skin on the skin's sheet: the doors' insides
REACH, SAMPLES = 1.2, 48        # how far off a surface still shades another, metres; rays a texel
NEAR = 0.61        # the same for what shows only open, as the F/A-18C's: by its own castings and what stands beside it, not the whole jet over it, which with no ground below left white legs grey
OPENERS = ("gear.", "bay.", "hook", "receptacle", "gun", "probe", "bar", "lift.doors", "lift.fan", "lift.vane")        # the drives of what opens, and of what stands in it
SMOOTH = float(np.cos(np.radians(28)))
DRIVES = {"flap_leading": "slat", "flap_leading_inner": "slat", "flap_leading_outer": "slat", "flaperon": "trailing", "flaperon_outer": "trailing", "flap_trailing": "trailing", "aileron": "aileron", "rudder": "rudder", "tailplane": "stabilator", "wing": "fold"}


def engine(p):
	# Places of the measuring frame in the engine's axes: x forward, y up, z to starboard, metres. The frames mirror each other
	p = np.asarray(p, float)
	return np.stack([(ORIGIN - p[..., 0]) * INCH, p[..., 2] * INCH, -p[..., 1] * INCH], -1)


def told(p):
	return [round(float(v), 5) + 0.0 for v in engine(p)]


def joints():
	# {node: (its origin in the measuring frame, its entry in the points file, its parent)}. The measuring frame is left-handed and the
	# engine's right-handed, so an axis turned about goes over reversed, and one slid along as it lies
	out = {}
	turned = lambda along: [round(float(v), 5) + 0.0 for v in (along[0], -along[2], along[1])]
	slid = lambda along: [round(float(v), 5) + 0.0 for v in (-along[0], along[2], -along[1])]
	turn = [[-round(np.pi, 5), -round(np.pi, 5)], [round(np.pi, 5), round(np.pi, 5)]]
	for name, (place, along) in {**airframe.hinges(), **nozzle.hinges()}.items():
		if name.startswith("nozzle_petal"):
			drive, span, carrier = "nozzle", nozzle.F["petal"]["set"], "nozzle_third" if lift.F else None
			keys = [[0, round(np.radians(span["closed"]), 5)], [1, round(np.radians(span["open"]), 5)]]
		else:
			part, side = name.rsplit("_", 1)
			drive, keys = DRIVES[part] + ("" if DRIVES[part] in ("slat", "fold") else "." + side), turn
			if part == "wing":
				keys = [[0, 0.0], [1, round(np.radians(airframe.creased()[2]), 5)]]
			carrier = "wing_" + side if part in airframe.FOLDS else "wing_outer_" + side if part in airframe.SHED else None
		out[name] = place, {"motion": "rotate", "axis": turned(along), "drive": drive, "keys": keys}, carrier
	for name, (place, along, keys, j) in parts.rig().entries().items():
		if j["motion"] == "show":
			out[name] = place, {"motion": "show", "drive": j["drive"], "keys": keys}, ("wing_" if airframe.FOLDS else "wing_outer_") + name.rsplit("_", 1)[1] if name.startswith("pylon") else j["parent"]
			continue
		slide = j["motion"] == "slide"
		keys = [[round(v, 5), round(k * INCH if slide else k, 5) + 0.0] for v, k in keys]
		out[name] = place, {"motion": j["motion"], "axis": (slid if slide else turned)(along), "drive": j["drive"], "keys": keys}, j["parent"]
	return out


def heading(way, port=1):
	# A direction of the measuring frame in the engine's axes, or its mirror image's
	return [round(float(v), 5) + 0.0 for v in (-way[0], way[2], -way[1] * port)]


def hardpoints():
	# The stations that carry a missile, as Lockheed numbers them, port to starboard: the outer pylons and each bay's two. A round
	# rides beside the part it names, in that part's parent
	inside = fitout.seats()
	held = {"1": ("pylon_left", "aim9x", pylon.seat(), ["pylon_left"]), **{number: (part, "aim120c", inside[part], [part]) for number, part in (("4", "launcher_outer_left"), ("5", "launcher_inner_left"))}}
	out = {}
	for number, (part, kind, (place, nose, up), shown) in held.items():
		for other, port in ((number, 1), (str(12 - int(number)), -1)):
			named = lambda n: n if port > 0 else n.replace("left", "right")
			at, forward = told(place * [1, port, 1]), heading(nose, port)
			out[other] = {"name": named(part), "mount": at, "forward": forward, "bay": "" if number == "1" else named("left"), "parts": [named(n) for n in shown], "rounds": {named(part): {"kind": kind, "mount": at, "forward": forward, "up": heading(up, port)}}}
	if pod.F:
		out["6"] = {"name": "pod", "mount": told([(pod.F["fairing"]["corner"][0] + pod.F["fairing"]["bend"]) / 2, 0, pod.F["fairing"]["level"]]), "forward": [1.0, 0.0, 0.0], "bay": "", "parts": ["pod"], "rounds": {}}
	return {k: out[k] for k in sorted(out, key=int)}


def belly():
	# What the jet slides on with its gear up, as the server takes it: the lowest skin along the middle line, then each wingtip's lowest
	wing = airframe.Panel("wing")
	y = wing.last - 2
	s = (float(wing.line[0](y)) + float(wing.line[1](y))) / 2
	keel = lambda s: float(airframe.Body("hull" if s < airframe.SEAM else "cowl").half([s])[0][0, 1])
	return [told([s, 0, keel(s)]) for s in (110, 224, 320, 455)] + [told([s, side * y, float(wing.skins(s, y)[1])]) for side in (1, -1)]


def vapour(made):
	# Where the engine's vortices leave the starboard side, and what the vapour lies on (../fa18c/build.py, the same names): over the
	# intake's shoulder, the wing root's trailing edge, the flap's outer corner and the wingtip's
	wing, cowl = airframe.Panel("wing"), airframe.Body("cowl").half([262.0, 488.0])
	starboard = lambda s, y, z: told([s, -y, z])
	back = lambda y: float(wing.line[1](y))
	edge = lambda y: starboard(back(y), y, float(np.mean(wing.skins(back(y), y))))
	wide = cowl[0][:, 0].max()
	over_ = cowl[0][(cowl[0][:, 0] > wide - 6) & (cowl[0][:, 1] > 0)]
	glass = np.concatenate([t for t, f in made["canopy"] if f == "canopy"]).reshape(-1, 3)
	first, last = glass[:, 0].min(), glass[:, 0].max()
	step = (last - first) / 9
	joint = airframe.FACTS["joints"][airframe.TAIL]

	def over(s):
		q = glass[np.abs(glass[:, 0] - s) <= step / 2]
		return [round(float(v) * INCH, 5) for v in (ORIGIN - s, q[:, 2].max(), np.abs(q[:, 1]).max(), q[:, 2].min())]

	def span(y):
		s = np.linspace(float(wing.line[0](y)), back(y), 41)
		up = wing.skins(s, np.full(41, y))[0]
		front = starboard(s[0], y, up[0])
		return [front[2], front[0], edge(y)[0], round(float(up.max()) * INCH, 5)]
	return {
		"lex": starboard(262.0, wide - 2, over_[:, 1].max() + 2), "root": edge(70.0), "flap": edge(joint["outer"]), "tip": edge(wing.last - 1.5),
		"canopy": [over(last - step * k) for k in range(10)],
		"axis": round(float(cowl[1][:, 1].max() + cowl[1][:, 1].min()) / 2 * INCH, 5),
		"wing": [span(float(y)) for y in np.linspace(70.0, wing.last - 1.5, 6)],
	}


def lights():
	# The lamps the engine shines (facts.json `lights`)
	f, spine = airframe.FACTS["lights"], lambda s, k: float(airframe.Body("cowl" if s > 232 else "hull").half([s])[0][k, 1])
	out = {}
	for word, side, colour in (("left", 1, "red"), ("right", -1, "green")):
		out["position_wing_" + word] = {"position": told(np.array(f["wing"]) * [1, side, 1]), "colour": colour, "kind": "position", "node": "wing_outer_" + word}
		out["position_tail_" + word] = {"position": told(np.array(f["tail"]) * [1, side, 1]), "colour": "white", "kind": "position"}
	out["strobe_upper"] = {"position": told([f["flash"]["upper"], 0, spine(f["flash"]["upper"], -1) + 0.5]), "colour": "red", "kind": "strobe"}
	out["strobe_lower"] = {"position": told([f["flash"]["lower"], 0, spine(f["flash"]["lower"], 0) - 0.5]), "colour": "red", "kind": "strobe"}
	return out


def landing(moving):
	# The lamp on the nose leg, where the leg stands stowed at rest, which is where the engine hangs it on its node
	r = parts.rig()
	p = r.moved(np.array(gear.N["lamp"], float)[None], "gear_nose_strut", {})[0]
	return {"position": told(p), "colour": "white", "kind": "landing", "node": "gear_nose_strut"}


def vitals():
	# What a round can hit inside (facts.json `vitals`), as the server takes it: capsules by the engine slot, tank or leg each belongs to
	f, m, n = airframe.FACTS["vitals"], gear.M, gear.N
	volume = lambda v, index=0, port=1: {"a": told(np.multiply(v[0], [1, port, 1])), "b": told(np.multiply(v[1], [1, port, 1])), "radius": round(v[2] * INCH, 4), "index": index}
	trunnion = m["layout"]["trunnion"]
	low, high = np.array(m["foot"], float), np.array(m["boss"], float)
	top = trunnion if np.ndim(trunnion) else low + (high - low) * (trunnion - low[2]) / (high[2] - low[2])
	main = [top, (low + np.array(m["hub"], float)) / 2, f["legs"]["main"]]
	nose = [[n["line"], 0, n["layout"]["trunnion"] if np.ndim(n["layout"]["trunnion"]) == 0 else n["layout"]["trunnion"][-1]], [n["hub"][0], 0, n["hub"][2]], f["legs"]["nose"]]
	return {
		"engines": [volume(f["engine"])],
		"tanks": [volume(v, k) for k, v in enumerate(f["body"])] + [volume(v, len(f["body"]) + 2 * k + (port < 0), port) for k, v in enumerate(f["sides"]) for port in (1, -1)],
		"legs": [volume(nose), volume(main, 1), volume(main, 2, -1)],
		"belts": [volume(v) for v in f["belts"]],
		"fans": [volume(v, 1) for v in f["fans"]],
	}


def stowed(moving):
	# Each bay's launchers under a node of their own, which the game leaves out with their rounds while the bay's doors are shut
	for name in [n for n in moving if n.startswith("launcher_")]:
		place, entry, parent = moving[name]
		moving[name.replace("launcher", "stowed")] = place, None, parent
		moving[name] = place, entry, name.replace("launcher", "stowed")


def behind(soup):
	# What the game leaves out while the doors a drive opens are shut (the gear's it knows, joints.ts BAYS)
	parts = {"bay.left": ["bay_left_well", "stowed_inner_left", "stowed_outer_left"], "bay.right": ["bay_right_well", "stowed_inner_right", "stowed_outer_right"], "lift.doors": ["fan_well"]}
	return {drive: {"drives": [], "doors": [], "parts": there} for drive, names in parts.items() if (there := [n for n in names if n in soup.nodes])}


def sheds():
	# What comes away with a torn wing
	return {side: ("wing_" if airframe.FOLDS else "wing_outer_") + side for side in ("left", "right")}


def points(made, moving, soup):
	# What the engine needs beside the joints. The legs' places are as the jet stands loaded: `static` is the oleo's drive there, `full` its end
	m, n, h = gear.M, gear.N, bays.H
	leg = lambda g, hub, ext: {"axle": told(hub), "radius": round(g["tyre"]["radius"] * INCH, 4), "static": round(ext * INCH, 4), "full": round((ext + 4) * INCH, 4)}
	mirror = lambda p: [p[0], -p[1], p[2]]
	mounted, wing = {}, airframe.Panel("wing")
	if dorsal.G:
		mounted["gun"] = {"muzzle": told(dorsal.G["barrels"]["muzzle"]), "direction": [1.0, 0.0, 0.0]}
	if pod.F:
		mounted["gun"] = {"muzzle": told(pod.muzzle()), "direction": [1.0, 0.0, 0.0], "part": "pod"}
	if dorsal.R:
		seat, inward, fore = dorsal.refuelling()
		along = [round(float(v), 5) + 0.0 for v in (-inward[0], inward[2], -inward[1])]
		mounted["receptacle"] = {"seat": told(seat), "direction": along, "slipway": told(fore), "node": "airframe"}
	if refuelling.F:
		mounted["probe"] = told(refuelling.tip())
	return {
		"gear": {"nose": leg(n, [n["hub"][0], 0, n["hub"][2]], n["extension"]), "left": leg(m, m["hub"], m["layout"]["extension"]), "right": leg(m, mirror(m["hub"]), m["layout"]["extension"])},
		"ground": round((m["hub"][2] - m["tyre"]["radius"]) * INCH, 4),
		**mounted,
		**({"hook": {"pivot": told([h["pivot"][0], 0, h["pivot"][1]]), "point": told(hook.bite())}} if h else {}),
		"eye": told(EYE), "seat": told(airframe.FACTS["cockpit"]["pilot"]["hip"]),
		"nozzles": exits(made),
		"wingtips": {word: told([(wing.line[0](wing.last) + wing.line[1](wing.last)) / 2, side * wing.last, float(wing.line[2](wing.last))]) for word, side in (("left", 1), ("right", -1))},
		"hardpoints": hardpoints(),
		"stores": sorted(n for n, (_, j, _) in moving.items() if j and j.get("drive") == "stores"),
		"vitals": vitals(),
		"sheds": sheds(), "bays": behind(soup),
		"belly": belly(), "vapour": vapour(made),
		"lights": {**lights(), "landing": landing(moving)},
	}


def exits(made):
	# The one nozzle's exit, under both the names the engine looks for: the petals' rear ends as they rest
	p = np.concatenate([t for n, items in made.items() if n.startswith("nozzle_petal") for t, _ in items]).reshape(-1, 3)
	axis = airframe.FACTS["nozzle"]["axis"]
	rear = p[p[:, 0] > p[:, 0].max() - 3]
	exit = {"exit": told([rear[:, 0].max(), 0, axis]), "radius": round(float(np.hypot(rear[:, 1], rear[:, 2] - axis).min()) * INCH, 4)}
	return {"left": exit, "right": dict(exit)}


def sheet(node, finish):
	# A part wears one sheet where it can, inside and out, for each sheet it wears is drawn by itself: a door the skin's, the canopy's
	# frame the cockpit's
	if finish in PLAIN:
		return PLAIN[finish]
	if finish in CABIN or node == "cockpit":
		return "cockpit"
	if finish in ("skin", "radome") or "_door" in node or node.startswith(("wing_", *TEAM)):
		return "team" if node.startswith(TEAM) else "paint"
	return {"pod": "pod", "canopy": "cockpit"}.get(node, "fitting")


def gather(made, moving):
	# Every triangle at rest, turned over into the engine's axes, under its node and joint
	soup, order = sheets.Soup(), []
	def enter(name):        # a joint after the one it rides on
		if name in soup.nodes:
			return
		carrier = moving[name][2] if name in moving else None
		if carrier:
			enter(carrier)
		soup.nodes[name] = carrier, tuple(engine(moving[name][0]).tolist()) if name in moving else (0.0, 0.0, 0.0)
	for name in sorted({*made, *moving}):
		enter(name)
	placed = []
	for node, items in made.items():
		for t, finish in items:
			q = np.round(engine(t)[:, ::-1], 5)
			good = np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) > 2e-9
			placed.append(q[good])
			k = int(good.sum())
			soup.node += [node] * k
			soup.paint += [finish] * k
			soup.wears += [sheet(node, finish)] * k
	soup.places = np.concatenate(placed)
	soup.smooth = [SMOOTH] * len(soup.node)
	own = soup.node        # a wing is shaded as one skin across where it may be torn
	soup.node = [airframe.SHED[n.rsplit("_", 1)[0]] + n[n.rindex("_") :] if n.rsplit("_", 1)[0] in airframe.SHED else n for n in own]
	soup.normals = sheets.normals(soup)
	soup.node = own
	return soup


def opened(soup, entries):
	# What shows only with the legs down and every door open: which triangles, and in each of two poses which are there, without the wings'
	# stores, their places and normals. The second is for a door that swings wide to let something by and shuts again: it is shaded at its
	# widest. A door's outer skin and its edges stay as they are shut, or the crack round each would light up
	drive = {j["drive"]: 1 for j in entries.values() if j.get("drive", "").startswith((*OPENERS, "stores"))} | {"lift.vane": 90}
	riding, wide = set(), {}
	for name, (carrier, _) in soup.nodes.items():
		j = entries.get(name, {})
		if carrier in riding or name.startswith("launcher_") or j.get("drive", "").startswith(OPENERS):
			riding.add(name)
			if "_door" in name:
				most = max((k[1] for k in j["keys"]), key=abs)
				if abs(most) > 2 * abs(j["keys"][-1][1]):
					wide[name] = {**j, "keys": [[0, most], [1, most]]}
	bared = np.array([0 if n not in riding or f in ("skin", "radome") else 2 if n in wide else 1 for n, f in zip(soup.node, soup.paint)])
	ahead = copy.copy(soup)
	ahead.places = soup.places + soup.normals
	poses = []
	for standing in (entries, entries | wide)[: bared.max()]:
		places, there = unseen.posed(soup, standing, sheds(), drive, ())
		poses.append((there & ~np.array([n.startswith(("pylon_", "pod")) for n in soup.node]), places, unseen.posed(ahead, standing, sheds(), drive, ())[0] - places))
	return bared, poses, NEAR


def lay(soup, sizes):
	# The faces on their sheets: metres a texel by triangle
	piece = np.floor(paint.inches(soup.places.mean(1))[:, 0] / 130).astype(int)        # a long body is cut across, so that its length does not set the scale
	soup.island, count = sheets.islands(soup, sizes, piece.tolist())
	corners, boxes = sheets.spread(soup, soup.island, count)
	soup.uv = np.zeros((len(soup.node), 3, 2))
	wears, finish = np.array(soup.wears), np.array(soup.paint)
	weight, first = np.ones(count), np.unique(soup.island, return_index=True)
	for island, face in zip(*first):
		if island >= 0:
			weight[island] = WEIGHT.get(finish[face], 1.0) * (LINED if wears[face] == "paint" and finish[face] not in ("skin", "radome") else 1)
	texel = np.ones(len(soup.node), np.float32)
	for name, size in sizes.items():
		faces = np.flatnonzero(wears == name)
		mine = np.unique(soup.island[faces])
		soup.uv[faces], scale, cover = sheets.laid(corners, boxes, soup.island, mine, faces, weight, size[0])
		texel[faces] = 1 / (scale * weight[soup.island[faces]])
		print(f"{name}: {len(mine)} islands, {1000 / scale:.2f} mm a texel, {cover:.0%} covered", flush=True)
	return texel


def brushes(soup, sizes):
	node, finish = np.array(soup.node), np.array(soup.paint)
	cast = np.isin(finish, paint.CAST)
	fins = np.array([n.startswith(paint.FINS) for n in soup.node])
	coat = paint.Paint(paint.inches(soup.places[cast]), fins[cast])
	names = sorted(set(soup.paint))
	number = np.array([names.index(f) for f in soup.paint])
	painted = np.isin(finish, ("skin", "radome"))

	def brush(y, x, t, where, normal, sky, texel):
		p, n = paint.inches(where), np.stack([-normal[:, 0], -normal[:, 2], normal[:, 1]], 1)
		colour, rough, metal, relief = np.zeros((len(t), 3), np.float32), np.zeros(len(t), np.float32), np.zeros(len(t), np.float32), np.zeros(len(t), np.float32)
		skin = np.flatnonzero(painted[t])
		if len(skin):
			colour[skin], rough[skin], metal[skin], relief[skin] = coat.skin(p[skin], n[skin], fins[t[skin]], texel[skin] / INCH)
		for k in np.unique(number[t]):
			if names[k] not in ("skin", "radome"):
				at = np.flatnonzero(number[t] == k)
				colour[at], rough[at], metal[at] = paint.fitting(p[at], names[k])
		return colour, rough, metal, relief
	return {name: lambda: brush for name in sizes}


def finished(path, joints):
	# What the plain writer has no place for: the canopy's glass let through, its tint and alpha, and the wings' shape keys
	b = open(path, "rb").read()
	size = struct.unpack("<I", b[12:16])[0]
	document, data, glass = json.loads(b[20 : 20 + size]), bytearray(b[28 + size :]), paint.SPEC["glass"]
	for m in document["materials"]:
		if m["name"] == "glass":
			m["alphaMode"] = "BLEND"
			m["pbrMetallicRoughness"]["baseColorFactor"] = [*glass["tint"], glass["alpha"]]
	flex.write(document, data, joints)
	document["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	with open(path, "wb") as f:
		f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x004E4942) + data)


def measured():
	# The sizes each distant stage stands in below, which claude/scripts/air/stagemeasure.py measures in the game into the shipped points file:
	# carried over they are what the last model measured, so measure again after changing a model or a distant stage
	try:
		stages = json.load(open(os.path.join(HERE, "..", "..", "web", "src", "assets", airframe.JET + ".json"))).get("stages")
	except FileNotFoundError:
		stages = None
	return {"stages": stages} if stages else {}


def main():
	args, options = list(sys.argv[1:]), {}
	for name in ("--cache", "--scratch"):
		if name in args:
			options[name] = args.pop(args.index(name) + 1)
			args.remove(name)
			os.makedirs(options[name], exist_ok=True)
	draft = "--draft" in args
	lean = "--lean" in args or not draft and "--whole" not in args        # without what nobody can see: a painted build unless told not to
	args = [a for a in args if a not in ("--draft", "--lean", "--whole")]
	began = time.time()
	tell = lambda what: print(f"{time.time() - began:.0f} s: {what}", flush=True)
	for path in args:
		if os.path.exists(path):
			os.remove(path)
	made, moving = parts.nodes(fine=1.5), joints()
	flex.join(made, moving, engine)
	stowed(moving)
	carried = {parent for *_, parent in moving.values()}
	missing = [n for n in moving if n not in made and n not in carried and not n.endswith("_joint") and not n.startswith("flex_") and n not in ("wing_left", "wing_right")]
	if missing:
		raise SystemExit(f"joints with nothing on them: {missing}")
	soup = gather(made, moving)
	tell(f"{len(soup.node)} triangles in {len(soup.nodes)} nodes")
	if lean:
		soup = unseen.removed(soup, {n: e for n, (_, e, _) in moving.items() if e}, sheds(), told(EYE), options.get("--cache"), options.get("--scratch"))
		tell(f"{len(soup.node)} that can be seen")
	sizes = {n: (w // 4, h // 4) if draft else (w, h) for n, (w, h) in SIZES.items() if n != "pod" or pod.F}
	texel = lay(soup, sizes)
	tell("laid on their sheets")
	sky = None
	if not draft:
		key, bake = shade.occlusion(soup, sizes, np.array([moving.get(n, (0, {"motion": "morph"}))[1]["motion"] != "morph" for n in soup.node]), REACH, SAMPLES, options.get("--scratch"), opened=opened(soup, {n: e for n, (_, e, _) in moving.items() if e}))
		sky = sheets.kept(options.get("--cache"), "occlusion", key, bake)
		tell("shaded")
	plain = {name: tuple(paint.SPEC["finishes"].get(name, [[0.5, 0.5, 0.5], 0.05, 0.0])) for name in PLAIN.values()}
	with tempfile.TemporaryDirectory(dir=options.get("--scratch")) as folder:
		pictures = sheets.pictures(soup, sizes, texel, sky, brushes(soup, sizes), paint.SPEC["skin"], folder, quality=(93, 100, 94), fill=True)        # a metal's own value kept, and no blank beside an island to ripple into it
		tell("painted")
		sheets.write(soup, pictures, args[0], airframe.JET, plain, "apps/air/tools/f35/build.py")
	entries = {n: e for n, (_, e, _) in moving.items() if e}
	finished(args[0], entries)
	if (dropped := flat.without(args[0])):
		tell(f"without {', '.join(dropped)}, too flat to see")
	if len(args) > 1:
		with open(args[1], "w") as f:
			json.dump({"frame": {"about": "metres: x forward, y up, z starboard; the origin is the quarter point of the wing's mean chord", "station": ORIGIN}, "motion": airframe.FACTS["motion"], "joints": entries, "points": points(made, moving, soup),
				"preview": {"azimuth": 20, "elevation": -12},        # degrees: where the flight setup pages picture it from, looking into its open bays
				**measured()}, f, indent=1)
			f.write("\n")
	tell("written")


if __name__ == "__main__":
	main()
