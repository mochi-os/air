# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the F-22A (claude/plans/air-f22.md, Contract) from nothing on each run: the shapes are exterior.py's, in numpy; this
# sets them in the engine's frame, gives the joints their rest, and writes the model and its points file. Runs inside Blender.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json [--draft | --small] [--whole] [--cache DIR] [--images DIR]
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent)]
import crew  # noqa: E402
import exterior  # noqa: E402
import gear  # noqa: E402
import paint  # noqa: E402
import rig  # noqa: E402
import stores  # noqa: E402

INCH = 0.0254
FACTS = json.loads((HERE / "facts.json").read_text())
ORIGIN = np.array([445.7, 0.0, 4.0])     # the flight model's centre of gravity: aft of the nose, starboard, up (facts.json mass.gravity, layout.origin)
RISE = 0.5                               # how far the wing's tip rises for each g, inches: guessed, no loaded photo measured
ROOT, SPAN = 62.0, 205.0                 # where the wing starts to bend, and how far out from there its tip is
TURN = np.diag([-1.0, -1.0, 1.0])        # the working frame's axes to Blender's


class Frame:
	# The model at rest, and the ways between the working frame (exterior.py), Blender's and the engine's
	def __init__(self, model):
		self.model = model
		self.vertices, self.joints = rig.rest(model.parts, model.joints)

	def blender(self, p):
		return (np.asarray(p, float) - ORIGIN) @ TURN * INCH

	def working(self, p):
		return np.asarray(p, float) @ TURN / INCH + ORIGIN

	def engine(self, p):
		p = (np.asarray(p, float) - ORIGIN) * INCH
		return [round(float(v), 5) + 0.0 for v in (-p[0], p[2], p[1])]

	def moved(self, drives):
		# How each node stands with its drives at these values, from rest: Blender's (turn, shift in metres)
		found, out = {}, {}
		for name in self.vertices:
			turn, shift = rig.chained(self.joints, name, lambda j: drives.get(j.get("drive"), 0.0), found)
			out[name] = TURN @ turn @ TURN, TURN @ (turn @ ORIGIN + shift - ORIGIN) * INCH
		return out


def heading(v):
	return [round(float(x), 5) + 0.0 for x in (-v[0], v[2], v[1])]


def rise(y):
	# How far the wing stands up at a distance out, for each g, and its slope there
	t = np.clip((np.abs(y) - ROOT) / SPAN, 0, None)
	return RISE * t * t, 2 * RISE * t / SPAN


def bent(frame):
	# The meshes' own bend for each g: the whole of it on the wing, on a part that rides a bend joint what is left over
	out = {}
	for name, joint in frame.joints.items():
		if name.startswith("wing_"):
			home = None
		elif (joint.get("parent") or "").startswith("flex_") and name in frame.vertices:
			home = abs(frame.joints[joint["parent"]]["at"][1])
		else:
			continue

		def bend(p, home=home):
			y = np.abs(p[:, 1]) / INCH
			lift = rise(y)[0]
			if home is not None:
				z, slope = rise(home)
				lift = lift - z - slope * (y - home)
			q = np.array(p, float)
			q[:, 2] += lift * INCH
			return q

		out[name] = bend
	return out


def schedule(frame, bends):
	# The joints as the points file has them (web/src/game/joints.ts)
	LOAD = {"flex": {"drive": "load", "keys": [[-3.0, -3.0], [9.0, 9.0]]}}
	out = {}
	for name, joint in sorted(frame.joints.items()):
		motion = joint.get("motion")
		if motion == "morph":
			out[name] = {"motion": "morph", "morphs": LOAD}
		elif motion == "bend":
			lift, slope = (float(v) for v in rise(joint["at"][1]))
			turn = -slope * float(np.sign(joint["at"][1]))
			out[name] = {"motion": "bend", "axis": [1.0, 0.0, 0.0], "direction": [0.0, 1.0, 0.0], "drive": "load", "keys": [[g, round(turn * g, 7), round(lift * g * INCH, 7)] for g in (-3.0, 9.0)]}
		elif motion:
			by = INCH if motion == "slide" else 1
			out[name] = {"motion": motion, "axis": heading(joint["axis"]), "drive": joint["drive"], "keys": [[k, round(v * by, 6)] for k, v in joint["keys"]]}
			if name in bends:
				out[name]["morphs"] = LOAD
	return out


def points(frame):
	# What the engine and the server read of it, each fitting's place taken from the part as built
	at = frame.engine
	part_y = lambda node, i: frame.vertices[node][i][1]

	def middle(node, island, side=0):
		# The middle of a built piece at rest: of its corners on one side of the jet, where it has copies on both
		part = frame.model.parts[node]
		found = sorted({i for f, n in zip(part.faces, part.islands) if n.startswith(island) for i in f if side * part_y(node, i) >= 0})
		if not found:
			raise ValueError(f"{node} has no {island}")
		q = frame.vertices[node][found]
		return (q.min(0) + q.max(0)) / 2

	def leg(key, side=1):
		g = gear.NOSE if key == "nose" else gear.MAIN
		stroke = gear.SINK[key] * INCH
		return {"axle": at(np.array(g["axle" if key == "nose" else "wheel"], float) * [1, side, 1]), "radius": round(g["loaded"] * INCH, 4), "static": round(stroke, 4), "full": round(stroke + 0.05, 4)}

	legs = {"nose": leg("nose"), "left": leg("main", -1), "right": leg("main")}
	lights = {}

	def lamp(name, node, island, colour, kind, side=0):
		lights[name] = {"position": at(middle(node, island, side)), "colour": colour, "kind": kind} | ({} if node == "airframe" else {"node": node})

	for side, word, colour in ((-1, "left", "red"), (1, "right", "green")):
		for tag in ("low", "high"):
			lamp(f"position_wing_{word}_{tag}", f"wing_outer_{word}", f"lamp.tip.{tag}.{word}", colour, "position")
		lamp(f"landing_{word}", "gear_nose_strut", "nose.lamp.glass", "white", "landing", side)
		for place in ("fin", "nose"):
			lamp(f"formation_{place}_{word}", "airframe", f"strip.{place}.{word}", "green", "formation")
	lamp("position_tail", "airframe", "lamp.tail", "white", "position")
	lamp("strobe_upper", "airframe", "lamp.flash.high", "red", "strobe")
	lamp("strobe_lower", "airframe", "lamp.flash.low", "red", "strobe")

	exits = {}
	for side, word in ((-1, "left"), (1, "right")):
		flaps = {name: frame.vertices[f"nozzle_{word}_{name}"] for name in ("upper", "lower")}
		both = np.vstack(list(flaps.values()))
		lips = {name: q[q[:, 0] > q[:, 0].max() - 1.0] for name, q in flaps.items()}
		wide = float(np.ptp(both[:, 1]))
		high = float(lips["upper"][:, 2].min() - lips["lower"][:, 2].max())
		hinges = [frame.joints[f"vector_{word}_{name}"]["at"] for name in flaps]
		exits[word] = {
			"exit": at((both[:, 0].max(), both[:, 1].mean(), (lips["upper"][:, 2].min() + lips["lower"][:, 2].max()) / 2)),
			"hinge": at(np.mean(hinges, 0)), "width": round(wide * INCH, 4), "height": round(high * INCH, 4),
			"radius": round(float(np.sqrt(wide * abs(high) / np.pi)) * INCH, 4),     # of the round exit of as much area
		}
	tips = np.vstack([frame.vertices["wing_outer_right"]])
	tips = tips[tips[:, 1] > tips[:, 1].max() - 0.5]
	drogue, gun = frame.model.points["receptacle"], frame.model.points["gun"]
	return {
		"eye": at(crew.EYE), "seat": at(crew.HIP),
		"gun": {"muzzle": at(gun["muzzle"]), "direction": heading(gun["direction"]), "bore": round(gun["bore"] * INCH, 5)},
		"nozzles": exits,
		"gear": legs, "ground": round(min(v["axle"][1] - v["radius"] for v in legs.values()), 4),
		"receptacle": {"seat": at(drogue["seat"]), "direction": heading(drogue["direction"]), "slipway": at(drogue["slipway"]), "node": drogue["node"]},
		"wingtips": {word: at((tips[:, 0].mean(), side * tips[:, 1].max(), tips[:, 2].mean())) for side, word in ((-1, "left"), (1, "right"))},
		"hardpoints": hardpoints(frame),
		"stores": sorted(n for n, j in frame.joints.items() if j.get("drive") == "stores"),
		"bays": {f"bay.{bay}": {"drives": drives, "doors": [], "parts": []} for bay, drives in (                       # what the engine leaves undrawn while a bay is shut: its launchers with their missiles
			("main.left", ["launcher.1", "launcher.2", "launcher.3"]), ("main.right", ["launcher.4", "launcher.5", "launcher.6"]),
			("side.left", ["launcher.side.left"]), ("side.right", ["launcher.side.right"]))},
		"belly": belly(frame), "vapour": vapour(frame),
		"lights": lights,
		"sheds": {word: f"wing_outer_{word}" for word in ("left", "right")}, "strips": {"left": [4, 5], "right": [21, 5]},     # what comes away with a torn wing, and the server's strips it stands for: the first, how many
		"vitals": vitals(frame),
		"landmarks": landmarks(frame),
	}


def vitals(frame):
	# What a round can hit inside (facts.json layout.guessed.vitals), as the server takes it: capsules by the engine, tank or leg each belongs to
	f, at = FACTS["layout"]["guessed"]["vitals"]["value"], frame.engine
	volume = lambda a, b, radius, index=0, side=1: {"a": at(np.multiply(a, [1, side, 1])), "b": at(np.multiply(b, [1, side, 1])), "radius": round(radius * INCH, 4), "index": index}
	main = gear.MAIN["pivot"], gear.MAIN["wheel"], f["legs"][1]
	return {
		"engines": [volume(*f["engine"], 0, -1), volume(*f["engine"], 1)],
		"tanks": [volume(*v, k) for k, *v in f["middle"]] + [volume(*v, k + (side > 0), side) for k, *v in f["sides"] for side in (-1, 1)],
		"legs": [volume(gear.NOSE["pivot"], gear.NOSE["axle"], f["legs"][0]), volume(*main, 1, -1), volume(*main, 2)],
		"belts": [volume(*f["shells"])],
	}


def belly(frame):
	# What the jet slides on with its gear up, in the order the server takes it: the lowest skin about four stations along the middle,
	# doors and all, then each wingtip's lowest point
	at, tip = frame.engine, frame.vertices["wing_outer_right"]
	skin = np.vstack([v for n, v in frame.vertices.items() if n == "airframe" or "_door" in n])
	low = tip[tip[:, 1] > tip[:, 1].max() - 6]
	low = low[low[:, 2].argmin()]
	return [at((s, 0, skin[np.abs(skin[:, 0] - s) <= 12][:, 2].min())) for s in (170, 290, 430, 570)] + [at(low * [1, side, 1]) for side in (-1, 1)]


def vapour(frame):
	# Where the engine's vortices leave the starboard side, and what the vapour lies on (../fa18c/build.py, the same names): over the
	# inlet's shoulder, the wing root's trailing edge, the flaperon's outer corner and the wingtip's
	at, skin, wing = frame.engine, frame.vertices["airframe"], exterior.WING
	edge = lambda y: wing.middle(y, float(wing.back(y)))
	near = skin[np.abs(skin[:, 0] - 285) <= 3]
	out = near[:, 1].max()
	top = near[(near[:, 1] > out - 6) & (near[:, 1] < out - 1)][:, 2].max()
	root, body = edge(60.0), skin[np.abs(skin[:, 0] - float(wing.back(60.0))) <= 12]
	glass = frame.vertices["canopy"]
	first, last = glass[:, 0].min(), glass[:, 0].max()
	step = (last - first) / 9

	def over(s):
		q = glass[np.abs(glass[:, 0] - s) <= step / 2] - ORIGIN
		return [round(float(v) * INCH, 5) for v in (ORIGIN[0] - s, q[:, 2].max(), np.abs(q[:, 1]).max(), q[:, 2].min())]

	def span(y):
		front, back = at(wing.middle(y, float(wing.front(y)))), at(edge(y))
		high = max(at(p)[1] for p in wing.at(y, np.linspace(float(wing.front(y)), float(wing.back(y)), 41), 1))
		return [front[2], front[0], back[0], high]

	return {
		"lex": at((285.0, out - 2, top + 2)), "root": at(root), "flap": at(edge(exterior.SPLIT)), "tip": at(edge(262.0)),
		"canopy": [over(last - step * k) for k in range(10)],
		"axis": round(float(body[:, 2].max() + body[:, 2].min() - 2 * ORIGIN[2]) / 2 * INCH, 5),
		"wing": [span(62.0 + 38.6 * k) for k in range(6)],
	}


def landmarks(frame):
	# Fixed places the game measures from, and the checks hold to the photos (facts.json layout.solved)
	solved = FACTS["layout"]["solved"]["value"]
	out = {"nose": frame.engine((0, 0, 0))}
	for name in ("canopy_front", "canopy_aft", "fin_tip_leading", "fin_root_leading", "boom_aft_outer", "boom_aft_inner"):
		s, w, b = solved[name][:3]
		sides = ((1, ""),) if abs(b) < 1 else ((1, "_right"), (-1, "_left"))
		for side, word in sides:
			out[name + word] = frame.engine((s, side * abs(b), w))
	return out


def hardpoints(frame):
	# Each station that carries something, port to starboard: where it is, the part that carries, how a round sits, the doors over it
	at = frame.engine
	ORDER = ("side_left", "main_1", "main_2", "main_3", "main_4", "main_5", "main_6", "side_right")
	out = {}
	for i, name in enumerate(ORDER):
		node, seat = f"launcher_{name}", frame.model.points["seats"][f"launcher_{name}"]
		word = name[5:] if name.startswith("side") else ("left" if seat["mount"][1] < 0 else "right")
		bay = f"{name[:4]}.{word}"
		out[str(i + 1)] = {"name": name, "mount": at(seat["mount"]), "forward": [1.0, 0.0, 0.0], "bay": bay, "parts": [node], "rounds": {node: {"kind": seat["kind"], "mount": at(seat["mount"]), "forward": heading(seat["forward"]), "up": heading(seat["up"])}}}
	for number, side, word in (("9", -1, "left"), ("10", 1, "right")):       # a pylon and its tank, with nothing on them to fire: where the pylon meets the wing
		out[number] = {"name": f"wing_{word}", "mount": at((440.0, side * stores.OUT, 7.4)), "forward": [1.0, 0.0, 0.0], "bay": "", "parts": [f"pylon_{word}", f"tank_{word}"], "rounds": {}}
	return out


def described(frame, bends, read):
	# The points file: the frame, how long each motion takes, the joints and the places read off the built parts
	motion = FACTS["layout"]["motion"]
	shut = float(np.mean(motion["bay_close"]["value"]))
	return {
		"frame": {"origin": {"station": ORIGIN[0], "waterline": ORIGIN[2], "buttline": 0, "about": "inches aft of the nose's tip and above it: the flight model's centre of gravity, its height guessed"}},
		"motion": {
			"seconds": {"canopy": 9.0, "receptacle": 2.0, "gun": 0.4, "gear": 5.0},     # guessed but for the bays': the canopy's, the receptacle's and the gun door's from like parts
			"bay": {"main": {"open": motion["bay_main_open"]["value"], "extend": 0.2, "shut": shut}, "side": {"open": motion["bay_side_open"]["value"], "extend": 0.2, "shut": shut}},
			"gear": {"up": {"nose": [0.0, 0.74], "main": [0.0, 0.8], "doors": [0.74, 1.0]}, "down": {"doors": [0.0, 0.2], "nose": [0.15, 0.95], "main": [0.1, 1.0]}},
		},
		"joints": schedule(frame, bends), "points": read,
		"preview": {"azimuth": 20, "elevation": -12},      # degrees: where the flight setup pages picture it from, looking into its open bays
	}


def measured(name):
	# The sizes each distant stage stands in below, which claude/scripts/air/stagemeasure.py measures in the game into the
	# installed points file: carried over until it measures again. A build machine has none: install.py carries them there
	path = HERE.parents[1] / "web/src/assets" / name
	stages = json.loads(path.read_text()).get("stages") if path.exists() else None
	return {"stages": stages} if stages else {}


def main():
	import bpy
	import blend
	import mesh
	import thin
	import unseen

	arguments, options = sys.argv[sys.argv.index("--") + 1 :], {}
	for option in ("--cache", "--images"):
		if option in arguments:
			i = arguments.index(option)
			options[option] = Path(arguments[i + 1])
			del arguments[i : i + 2]
	if "--images" in options:
		options["--images"].mkdir(parents=True, exist_ok=True)
	draft = "--draft" in arguments
	small = "--small" in arguments     # painted at a quarter of the size, for a look
	whole = "--whole" in arguments     # every triangle left in what shows, to hold the thinned one to (same.py)
	model, document = [a for a in arguments if not a.startswith("--")]
	for old in (model, document):
		Path(old).unlink(missing_ok=True)
	bpy.ops.wm.read_factory_settings(use_empty=True)
	frame = Frame(exterior.assemble())
	read = points(frame)     # before the tidying renumbers the corners
	parts = {}
	for name, part in frame.model.parts.items():
		if not part.faces:
			continue
		part.vertices = [tuple(p) for p in frame.blender(frame.vertices[name])]
		part.flat = [(np.asarray(f, float) * INCH).tolist() for f in part.flat]
		mesh.tidy(part)
		parts[name] = part
	nodes = {name: (frame.blender(j["at"]), j["parent"]) for name, j in frame.joints.items()}
	bends = {name: f for name, f in bent(frame).items() if name in parts}
	dress, normals = paint.dressed(frame, small), {}
	if not draft:     # as few faces as look the same (thin.py), and none that nobody can see (unseen.py)
		if not whole:
			for name, (part, shading) in thin.thinned(parts, bends, options.get("--cache")).items():
				parts[name], normals[name] = part, shading
		for name, keep in unseen.kept(parts, frame, set(thin.CLEAR), options.get("--cache")).items():
			parts[name], shading = unseen.left(parts[name], keep, normals.get(name))
			if shading is not None:
				normals[name] = shading
	blend.export(parts, nodes, model, dress, draft, options.get("--cache"), bends, options.get("--images"), normals)
	Path(document).write_text(json.dumps({**described(frame, bends, read), **measured("f22.json")}, indent="\t") + "\n")
	print(f"{sum(len(f) - 2 for p in parts.values() for f in p.faces)} triangles in {len(parts)} parts", flush=True)


if __name__ == "__main__":
	main()
