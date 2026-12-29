# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Rafale EH (claude/plans/air-rafale.md, Contract) from nothing on
# each run: the shapes are exterior.py's, in numpy; this sets them in the
# engine's frame, gives the joints their rest, and writes the model and its
# points file. Runs inside Blender.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json [--draft | --small] [--whole] [--cache DIR] [--images DIR]
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent)]
import airframe as A  # noqa: E402
import carriage  # noqa: E402
import crew  # noqa: E402
import exterior  # noqa: E402
import gear  # noqa: E402
import paint  # noqa: E402
import rig  # noqa: E402
import stations  # noqa: E402
import thin  # noqa: E402
import unseen  # noqa: E402

# The engine's origin, the empty jet's centre of gravity: no figure is published. Guessed ahead of the main wheels by the
# tenth of the wheelbase that puts a tenth of the weight on the nose, and at the height of the body's middle there
ORIGIN = (9050.0, 80.0)
RISE = 14.0     # how far the wing's tip rises for each g, mm: guessed, no figure or loaded photo measured
ROOT, SPAN = 1600.0, 3440.0     # where the wing starts to bend, and how far out from there its tip is
TURN = np.diag([-1.0, -1.0, 1.0])     # the working frame's axes to Blender's


class Frame:
	# The model at rest, and the ways between the working frame (airframe.py), Blender's and the engine's
	def __init__(self, model):
		self.model = model
		self.vertices, self.joints = rig.rest(model.parts, model.joints)
		self.origin = np.array([ORIGIN[0], 0, ORIGIN[1]])

	def blender(self, p):
		return (np.asarray(p, float) - self.origin) @ TURN / 1000

	def working(self, p):
		return np.asarray(p, float) @ TURN * 1000 + self.origin

	def engine(self, p):
		p = (np.asarray(p, float) - self.origin) / 1000
		return [round(float(v), 5) + 0.0 for v in (-p[0], p[2], p[1])]

	def moved(self, drives):
		# How each node stands with its drives at these values, from rest: Blender's (turn, shift in metres)
		found, out = {}, {}
		for name in self.vertices:
			turn, shift = rig.chained(self.joints, name, lambda j: drives.get(j.get("drive"), 0.0), found)
			out[name] = TURN @ turn @ TURN, TURN @ (turn @ self.origin + shift - self.origin) / 1000
		return out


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
		elif (joint.get("parent") or "").startswith("flex_") and name in frame.vertices and not name.startswith(("rail_", "pylon", "tank", "launcher", "ejector")):
			home = abs(frame.joints[joint["parent"]]["at"][1])
		else:
			continue

		def bend(p, home=home):
			y = np.abs(p[:, 1]) * 1000
			lift = rise(y)[0]
			if home is not None:
				z, slope = rise(home)
				lift = lift - z - slope * (y - home)
			q = np.array(p, float)
			q[:, 2] += lift / 1000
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
			out[name] = {"motion": "bend", "axis": [1.0, 0.0, 0.0], "direction": [0.0, 1.0, 0.0], "drive": "load", "keys": [[g, round(turn * g, 7), round(lift * g / 1000, 7)] for g in (-3.0, 9.0)]}
		elif motion:
			a = joint["axis"]
			by = 1000 if motion == "slide" else 1
			out[name] = {"motion": motion, "axis": [round(float(v), 5) + 0.0 for v in (-a[0], a[2], a[1])], "drive": joint["drive"], "keys": [[k, round(v / by, 6)] for k, v in joint["keys"]]}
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

	nose, main = gear.NOSE, gear.MAIN
	drawn = lambda g: np.array(g["wheel"], float)
	ground = min(at(drawn(g) + [0, 0, gear.STROKE[key] - g["radius"]])[1] for g, key in ((nose, "nose"), (main, "main")))
	leg = lambda g, side, key: {"axle": at(drawn(g) * [1, side, 1] + [0, 0, gear.STROKE[key]]), "radius": round(g["radius"] / 1000, 4), "static": gear.STROKE[key] / 1000, "full": round(gear.STROKE[key] / 1000 + 0.05, 4)}
	lights = {}

	def lamp(name, node, island, colour, kind, side=0):
		lights[name] = {"position": at(middle(node, island, side)), "colour": colour, "kind": kind} | ({} if node == "airframe" else {"node": node})

	for side, word, colour in ((-1, "left", "red"), (1, "right", "green")):
		lamp(f"position_wing_{word}", f"wing_{word}", f"light.position.{word}", colour, "position")
		lamp(f"position_tip_{word}", f"rail_{word}", f"rail.lamp.{word}", colour, "position")
		lamp(f"landing_wing_{word}", f"wing_{word}", f"light.landing.{word}", "white", "landing")
		lamp(f"landing_nose_{word}", "gear_nose_strut", "nose.lamp.glass", "white", "landing", side)
		for place in ("fore", "aft", "fin"):
			lamp(f"formation_{place}_{word}", "airframe", f"strip.{place}.{word}", "green", "formation")
	lamp("position_tail", "airframe", "light.tail", "white", "position")
	reach = np.vstack([q for name, q in frame.vertices.items() if name.startswith("rail_")])
	exits = {}
	for side, word in ((-1, "left"), (1, "right")):
		petals = np.vstack([q for name, q in frame.vertices.items() if name.startswith(f"nozzle_{word}_petal")])
		lip = petals[petals[:, 0] > petals[:, 0].max() - 30]
		centre = (petals.min(0) + petals.max(0)) / 2
		centre[0] = petals[:, 0].max()
		exits[word] = {"exit": at(centre), "radius": round(float(np.linalg.norm(lip[:, 1:] - centre[1:], axis=1).min()) / 1000, 4)}
	return {
		"eye": at(crew.EYE), "seat": at((3800, 0, 500)),     # where the photos' helmets put his eyes; his hips below them
		"gun": {"muzzle": at(middle("airframe", "gun.nose.tip") + np.array(A.FACTS["layout"]["gun"]["muzzle"])), "direction": [1.0, 0.0, 0.0]},
		"infrared": {"position": at(middle("airframe", "infrared.ball")), "direction": [1.0, 0.0, 0.0]},
		"nozzles": exits,
		"gear": {"nose": leg(nose, 1, "nose"), "left": leg(main, -1, "main"), "right": leg(main, 1, "main")}, "ground": round(ground, 4),
		"probe": at(A.POINT["probe_tip"]),
		"hook": hook(frame), "vapour": vapour(frame), "vitals": vitals(frame),
		"sheds": {word: f"wing_outer_{word}" for word in ("left", "right")}, "strips": {"left": [4, 4], "right": [12, 4]},     # what comes away with a torn wing, and the server's strips it stands for: the first, how many
		"wingtips": {word: at((reach[:, 0].mean(), side * np.abs(reach[:, 1]).max(), reach[:, 2].mean())) for side, word in ((-1, "left"), (1, "right"))},
		"hardpoints": hardpoints(frame),
		"stores": sorted(n for n, j in frame.joints.items() if j.get("drive") == "stores"),
		"lights": lights,
		"landmarks": {"nose": at((0, 0, 0)), "aerial": at(A.POINT["spine_blade_tip"]), "tail": at(A.POINT["rudder_foot_trailing"])},
	}


def vitals(frame):
	# What a round can hit inside (facts.json layout.vitals), as the server takes it: capsules by the engine, tank or leg each belongs to
	f, at = A.FACTS["layout"]["vitals"], frame.engine
	volume = lambda v, index=0, side=1: {"a": at(np.multiply(v[0], [1, side, 1])), "b": at(np.multiply(v[1], [1, side, 1])), "radius": v[2] / 1000, "index": index}
	n, g = gear.NOSE, gear.MAIN
	main = [g["top"], (np.array(g["foot"]) + g["wheel"]) / 2, f["legs"][1]]
	body, sides = f["body"], f["sides"]
	return {
		"engines": [volume(f["engine"], 0, -1), volume(f["engine"], 1)],
		"tanks": [volume(v, k) for k, v in enumerate(body)] + [volume(v, len(body) + 2 * k + (side > 0), side) for k, v in enumerate(sides) for side in (-1, 1)],
		"legs": [volume([n["pivot"], n["wheel"], f["legs"][0]]), volume(main, 1, -1), volume(main, 2)],
		"belts": [volume(f["drum"])],
	}


def hook(frame):
	# Its pivot, and the point of the claw that comes down lowest with it all the way out
	joint = frame.joints["hook"]
	pivot, q = np.array(joint["at"], float), frame.vertices["hook"]
	turn, shift = rig.chained(frame.joints, "hook", lambda j: 1.0 if j.get("drive") == "hook" else 0.0, {})
	low = q[(q @ turn.T + shift)[:, 2].argmin()]
	return {"pivot": at_middle(frame, pivot), "point": at_middle(frame, low)}


def at_middle(frame, p):
	return frame.engine((p[0], 0, p[2]))


def vapour(frame):
	# Where the engine's vortices leave the starboard side, and what the vapour lies on (../fa18c/build.py, the same names): over the
	# wing's front corner behind the canard, the wing root's trailing edge, the corner between the elevons and the wingtip's
	at, skin, glass = frame.engine, frame.vertices["airframe"], frame.vertices["canopy"]
	edge = lambda y, share: A.wing(y, share, 1)
	front = float(A.LEADING(1560.0)[..., 0]) + 160
	first, last = glass[:, 0].min(), glass[:, 0].max()
	step = (last - first) / 9
	body = skin[np.abs(skin[:, 0] - float(A.TRAILING(1262.0)[..., 0])) <= 300]

	def over(s):
		q = glass[np.abs(glass[:, 0] - s) <= step / 2]
		return [round(float(v) / 1000, 5) for v in (ORIGIN[0] - s, q[:, 2].max() - ORIGIN[1], np.abs(q[:, 1]).max(), q[:, 2].min() - ORIGIN[1])]

	def span(y):
		ahead, behind = at(edge(y, 0.0)), at(edge(y, 1.0))
		return [ahead[2], ahead[0], behind[0], max(at(p)[1] for p in edge(y, np.linspace(0, 1, 41)))]

	return {
		"lex": at((front, 1560.0, float(A.wing_at(front, 1560.0, 1)) + 50)), "root": at(edge(1262.0, 1.0)), "flap": at(edge(2720.0, 1.0)), "tip": at(edge(4890.0, 1.0)),
		"canopy": [over(last - step * k) for k in range(10)],
		"axis": round(float(body[:, 2].max() + body[:, 2].min() - 2 * ORIGIN[1]) / 2000, 5),
		"wing": [span(1300.0 + 700.0 * k) for k in range(6)],
	}


def hardpoints(frame):
	# Each station that carries something: where it is on the jet, the parts that carry, and how a round or a store sits
	at = frame.engine
	heading = lambda v: [round(float(x), 5) + 0.0 for x in (-v[0], v[2], v[1])]
	seated = lambda q: {k: at(v) if k in ("mount", "top") else heading(v) for k, v in q.items() if k != "arms"}
	ahead = [1.0, 0.0, 0.0]
	foot = lambda s, y: at((s, y, float(A.wing_at(s, abs(y), -1))))
	out = {}
	for side, word in ((-1, "left"), (1, "right")):
		tip, middle, rear = stations.tip(side), stations.middle(side), stations.rear(side)
		y, m = side * carriage.INNER, side * carriage.MIDDLE
		out[f"tip_{word}"] = {"mount": at((11300, side * 5042, -150)), "forward": ahead, "parts": [], "rounds": {f"rail_{word}": {"kind": "mica", **seated(tip)}}}
		out[f"middle_{word}"] = {"mount": foot(10200, m), "forward": ahead, "parts": [f"launcher_middle_{word}", f"pylon_middle_{word}"], "rounds": {f"launcher_middle_{word}": {"kind": "mica", **seated(middle)}}, "store": seated(stations.rack(side))}     # a round on its launcher, or the rack under the bare pylon
		out[f"inner_{word}"] = {"mount": foot(9500, y), "forward": ahead, "parts": [f"pylon_inner_{word}", f"tank_inner_{word}"], "store": seated(stations.store(carriage.LUGS["inner"], y, carriage.floor("inner")))}
		out[f"rear_{word}"] = {"mount": at(rear["mount"]), "forward": ahead, "parts": [f"ejector_rear_{word}"], "rounds": {f"ejector_rear_{word}": {"kind": "meteor", **seated(rear)}}}
	out["centre"] = {"mount": at((8500, 0, -520)), "forward": ahead, "parts": ["pylon_centre", "tank_centre"], "store": seated(stations.store(carriage.LUGS["centre"], 0.0, carriage.floor("centre")))}
	return {str(i + 1): {"name": name, **out[name]} for i, name in enumerate(stations.ORDER) if name in out}


def main():
	import bpy
	import blend
	import mesh

	arguments, options = sys.argv[sys.argv.index("--") + 1 :], {}
	for option in ("--cache", "--images"):
		if option in arguments:
			i = arguments.index(option)
			options[option] = Path(arguments[i + 1])
			del arguments[i : i + 2]
	draft = "--draft" in arguments
	small = "--small" in arguments     # painted at a quarter of the size, for a look
	whole = "--whole" in arguments     # every triangle left in what shows, to hold the thinned one to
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
		part.flat = [(np.asarray(f, float) / 1000).tolist() for f in part.flat]
		mesh.tidy(part)
		parts[name] = part
	nodes = {name: (frame.blender(j["at"]), j["parent"]) for name, j in frame.joints.items()}
	bends = {name: f for name, f in bent(frame).items() if name in parts}
	dress = paint.dressed(frame, small)
	normals = {}
	if not draft:     # as few faces as look the same (thin.py), and none that nobody can see (unseen.py)
		if not whole:
			for name, (part, shading) in thin.thinned(parts, bends, options.get("--cache")).items():
				parts[name] = part
				if shading is not None:
					normals[name] = shading
		for name, keep in unseen.kept(parts, frame, set(thin.CLEAR), options.get("--cache")).items():
			parts[name], shading = unseen.left(parts[name], keep, normals.get(name))
			if shading is not None:
				normals[name] = shading
	blend.export(parts, nodes, model, dress, draft, options.get("--cache"), bends, options.get("--images"), normals)
	Path(document).write_text(json.dumps({
		"frame": {"origin": {"station": ORIGIN[0], "height": ORIGIN[1], "about": "millimetres aft of the radome's tip and above it: the empty jet's centre of gravity, guessed"}},
		"motion": {"seconds": {"canopy": 6.0, "hook": 2.0}, "gear": {"up": {"doors": [0.0, 1.0], "nose": [0.17, 0.78], "main": [0.17, 0.84]}, "down": {"doors": [0.0, 1.0], "nose": [0.17, 0.78], "main": [0.17, 0.84]}}},
		"preview": {"azimuth": 20, "elevation": -12},     # degrees: where the flight setup pages picture it from
		"joints": schedule(frame, bends), "points": read,
	}, indent="\t") + "\n")
	print(f"{sum(len(f) - 2 for p in parts.values() for f in p.faces)} triangles in {len(parts)} parts", flush=True)


if __name__ == "__main__":
	main()
