# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Su-57's joints and its points file (claude/plans/air-su57.md, Contract),
# from the nodes parts.py lays out: engine axes and metres. numpy alone, so it
# can be read and tested without Blender.
import math

import numpy as np

import airframe as shape
import arms
import bays
import gear
import parts
from cockpit import crew
from mesh import turn, unit

LOADS = (-3.0, 9.0)   # the load factors the wing's bend is drawn over, straight in the load
FULL = [[-round(math.pi, 5), -round(math.pi, 5)], [round(math.pi, 5), round(math.pi, 5)]]   # a joint its drive turns by the angle itself
RIDING = ("flap_leading", "flap_leading_outer", "aileron", "flaperon")   # hinged to the wing: each on a bend of its own


def number(v, digits=5):
	return [round(float(x), digits) + 0.0 for x in v]


def exported(p):
	# A working-frame point in the engine's axes about the origin: ahead, up, starboard
	s, y, z = np.asarray(p, float) - shape.ORIGIN
	return number((-s, z, y))


def heading(v):
	# A working-frame direction, or an axis, in the engine's axes, unit length
	s, y, z = unit(np.asarray(v, float))
	return number((-s, z, y))


def followed(line, origin):
	# How a line across a wing moves from unloaded to 1 g, as a turn about the way the jet
	# flies and a slide at an origin on it: (axis, angle, direction, distance). The wing bends
	# without twisting, so a straight fit to how far each point rises is the whole of it
	line = np.asarray(line, float)
	slope, rise = np.polyfit(line[:, 1] - origin[1], shape.flexed(line)[:, 2] - line[:, 2], 1)
	return np.array([1.0, 0, 0]), math.atan(slope), np.array([0, 0, 1.0]), float(rise)


class Rig:
	# nodes: parts.build()'s. entries: {joint: its table entry}; origins and parents of every node,
	# the bends the wing's hinged parts ride on among them; residual(name, points): where a
	# riding part's points stand at 1 g beyond what its bend carries
	def __init__(self, nodes):
		self.entries, self.origin, self.parent, self.rides = {}, {}, {}, {}
		morph = {"flex": {"drive": "load", "keys": [[v, v] for v in LOADS]}}
		for name, node in nodes.items():
			self.origin[name] = np.asarray(node.pivot, float)
			parent = node.parent if node.parent != "body" else None
			entry = None
			if node.axis is not None:
				if node.drive is None:
					raise ValueError(f"{name} has nothing to drive it")
				if node.motion == "slide" and node.keys is None and not node.drive.startswith("oleo."):
					raise ValueError(f"{name} slides without a schedule")
				own = [[0.0, 0.0], [gear.SPEC["main"]["travel"]] * 2] if node.motion == "slide" else FULL   # a leg's slide by its own metres, a surface's turn by its own angle
				keys = own if node.keys is None else [number(k) for k in node.keys]
				entry = {"motion": node.motion, "axis": heading(node.axis), "drive": node.drive, "keys": keys}
			elif node.motion == "show":
				entry = {"motion": "show", "drive": node.drive, "keys": node.keys}
			part, _, side = name.rpartition("_")
			if part in RIDING:
				bend = f"flex_{name}"
				first, last = (nodes[f"{p}_{side}"] for p in ("flap_leading", "flap_leading_outer")) if part.startswith("flap_leading") else (node, node)      # a flap's two halves bend as one, or its droop would part them
				hinge = first.pivot + np.linspace(0, 1, 9)[:, None] * (last.pivot + self.hinge(last) - first.pivot)
				axis, angle, direction, distance = followed(hinge, node.pivot)
				self.entries[bend] = {"motion": "bend", "axis": heading(axis), "direction": heading(direction), "drive": "load", "keys": [number((v, v * angle, v * distance), 7) for v in LOADS]}
				self.origin[bend], self.parent[bend] = self.origin[name], parent
				self.rides[name] = (axis, angle, direction * distance)
				parent = bend
				entry["morphs"] = morph
			elif part in ("wing", "wing_outer"):
				entry = {"motion": "morph", "morphs": morph}
				self.rides[name] = (np.array([1.0, 0, 0]), 0.0, np.zeros(3))
			self.parent[name] = parent
			if entry:
				self.entries[name] = entry

	@staticmethod
	def hinge(node):
		# From a hinged part's origin along its hinge to its far end
		along = unit(node.axis)
		p = np.concatenate([f[:, :3] for _, faces, _ in node.part.patches for f in faces]) - node.pivot
		reach = p @ along
		return along * (reach.max() if reach.max() > -reach.min() else reach.min())

	def bent(self, name, points):
		# Where a wing's or a riding part's points go at 1 g, before its own bend joint carries them
		axis, angle, slide = self.rides[name]
		return turn(shape.flexed(points) - slide, self.origin[name], axis, -angle)


def middle(patches):
	# The middle of some patches' surface and the way it faces
	faces = [f for _, faces, _ in patches for f in faces]
	n = np.array([np.cross(f[1:-1, :3] - f[0, :3], f[2:, :3] - f[0, :3]).sum(0) for f in faces])
	return np.average([f[:, :3].mean(0) for f in faces], axis=0, weights=np.linalg.norm(n, axis=1)), unit(n.sum(0))


def lights(nodes):
	# Every lamp's place at rest, the way it looks, its colour, its kind and the node it rides on
	out = {}

	def lamp(name, node, patches, colour, kind, look=None):
		at, faces = middle(patches)
		out[name] = {"position": exported(at), "direction": heading(faces if look is None else look), "colour": colour, "kind": kind, "node": node}

	named = lambda node, patch: [q for q in nodes[node].part.patches if q[0] == patch]
	lamp("position_right", "wing_outer_right", named("wing_outer_right", "light.tip"), "green", "position", (-1, 1, 0))
	lamp("position_left", "wing_outer_left", named("wing_outer_left", "light.tip.port"), "red", "position", (-1, -1, 0))
	lamp("position_tail", "fin_left", named("fin_left", "light.tail"), "white", "position", (1, 0, 0))
	lamp("beacon_upper", "body", named("body", "light.spine"), "white", "beacon", (0, 0, 1))
	lenses, leg = named("gear_nose_strut", "lamp.lens"), nodes["gear_nose_strut"]   # two lamps side by side, each a panel of lenses
	ahead = turn(np.array([-1.0, 0, 0]), np.zeros(3), leg.axis, -leg.keys[-1][1])   # ahead with the leg down
	for name, m in (("landing", 1), ("taxi", -1)):   # which is which is a guess: the larger lands
		lamp(name, "gear_nose_strut", [q for q in lenses if middle([q])[0][1] * m > 0], "white", name, ahead)
	return out


def points(nodes):
	# The places the engine needs, unloaded and at rest unless said
	out = {"nozzles": {}, "gear": {}, "wingtips": {}}
	body = corners(nodes, "body")
	for side, m in (("left", -1), ("right", 1)):
		turned = np.array([1, m, 1])
		vector = nodes[f"vector_{side}"]      # what it turns on, for the flame that turns with it
		out["nozzles"][side] = {"exit": exported(shape.point("nozzle_middle_right") * turned), "radius": shape.FACTS["nozzles"]["throat"]["petal"][-1][1],
			"hinge": exported(vector.pivot), "axis": heading(vector.axis)}
		out["wingtips"][side] = exported(np.array([(shape.CORNER["tip_front"][0] + shape.CORNER["tip_back"][0]) / 2, shape.TIP, 0.2]) * turned)
	for name, which, m in (("nose", "nose", 1), ("left", "main", -1), ("right", "main", 1)):
		spec = gear.SPEC[which]
		hang, stand = np.array(spec["wheel"]["middle"], float), gear.stood(which)
		out["gear"][name] = {"axle": exported(hang * [1, m, 1]), "standing": exported(stand * [1, m, 1]), "radius": spec["wheel"]["radius"], "static": round(float(spec["parked"]), 4), "full": round(float(spec["travel"]), 4)}
	out["ground"] = round(out["gear"]["right"]["standing"][1] - out["gear"]["right"]["radius"], 5)   # what its tyres stand on
	out["lights"] = lights(nodes)
	out["eye"] = exported(np.asarray(crew.EYE) / 1000)   # the pilot's, the cockpit's own (cockpit/shell.py)
	out["seat"] = exported(np.asarray(crew.seated(-122, 0, 92)) / 1000)   # his hips
	out["gun"] = {"muzzle": exported(muzzle(nodes)), "direction": [1.0, 0.0, 0.0]}
	arm = parts.placed(nodes, "probe_leg", corners(nodes, "probe_leg"), {"probe_leg": nodes["probe_leg"].value({"probe": 1.0})})
	out["probe"] = exported(arm[arm[:, 0].argmin()])   # its tip, fully out
	door = corners(nodes, "parachute_door")
	lip = door[door[:, 0].argmax()]
	out["parachute"] = exported([lip[0], 0, lip[2] + 0.015])   # where the parachutes' rope leaves the jet: over its door's after edge
	out["sensor"] = exported(shape.FACTS["body"]["ball"]["middle"])   # the infrared sensor's ball
	tip = corners(nodes, "wing_outer_right")
	tip = tip[tip[:, 1] > shape.TIP - 0.05]
	tip = tip[tip[:, 2].argmin()]
	under = np.concatenate([body] + [corners(nodes, n) for n in nodes if "door" in n and "probe" not in n])
	out["belly"] = []   # what it slides on, gear up: the forebody, the nacelles' bottoms, the wing's tips
	for s in (2.5, 5.5, 10.4, 16.0):
		near = under[np.abs(under[:, 0] - s) <= 0.3]
		low = near[near[:, 2].argmin()]
		out["belly"] += [exported((s, m * abs(low[1]), low[2])) for m in ((-1, 1) if abs(low[1]) > 0.3 else (0,))]
	out["belly"] += [exported(tip * [1, m, 1]) for m in (-1, 1)]
	out["hardpoints"] = hardpoints(nodes)
	out["stores"] = [name for name, node in nodes.items() if node.drive == "stores"]   # shown with what they carry; the stores are files of their own
	out["bays"] = hidden(out["hardpoints"], nodes)
	out["vapour"] = vapour(nodes, body)
	out["landmarks"] = landmarks()
	out["sheds"] = {side: f"wing_outer_{side}" for side in ("left", "right")}   # what comes away with a torn wing
	out["strips"] = shape.FACTS["body"]["wing"]["torn"]["strips"]
	out["vitals"] = vitals()
	return out


def vitals():
	# What a round can hit inside, for the server's damage model: capsules, each its axis's ends and its radius, port before
	# starboard. The engines run from their faces to the flame holders, the legs from where each turns to its axle
	spec, inside = shape.FACTS["vitals"], shape.FACTS["nozzles"]["inside"]
	face, line = shape.FACTS["body"]["intake"]["face"], np.array(shape.FACTS["body"]["aft"]["nozzle"]["at"], float)
	volume = lambda a, b, radius, m=1: {"ends": [exported(np.array(p, float) * [1, m, 1]) for p in (a, b)], "radius": radius}
	rear = [inside["holder"], *(float(np.interp(inside["holder"], line[:, 0], line[:, k])) for k in (1, 2))]
	leg = lambda which, m: volume(gear.SPEC[which]["pivot"], gear.SPEC[which]["wheel"]["middle"], spec["legs"][which], m)
	return {
		"engines": [volume(face["at"], rear, face["radius"], m) for m in (-1, 1)],
		"tanks": [volume(*one) for one in spec["body"]] + [volume(*one, m) for one in spec["sides"] for m in (-1, 1)],
		"legs": [leg("nose", 1), leg("main", -1), leg("main", 1)],
		"drum": [volume(*spec["drum"])],
		"panel": spec["panel"],
	}


def muzzle(nodes):
	# Where a round leaves the jet: the barrel's line, inside the gun's cap where that stands out furthest, run forward until the
	# whole bore is out of it
	gun = shape.FACTS["gun"]
	faces = [np.asarray(f, float)[:, :3] for patch, some, _ in nodes["body"].part.patches if patch == "gun" for f in some]
	cap = np.concatenate(faces)
	crest = cap[cap[:, 1].argmax()]
	line = crest[1:] - [shape.FACTS["details"]["gun"]["height"] * (1 - gun["line"]["value"]), 0]
	bore = line + gun["calibre"]["value"] / 2000 * np.array([(0, 0), *((math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, 13)[:-1])])
	met = []
	for a, b, c in ((f[0], f[k], f[k + 1]) for f in faces for k in range(1, len(f) - 1)):
		u, v, w = b[1:] - a[1:], c[1:] - a[1:], bore - a[1:]
		size = u[0] * v[1] - u[1] * v[0]
		if abs(size) > 1e-12:
			p, q = (w[:, 0] * v[1] - w[:, 1] * v[0]) / size, (u[0] * w[:, 1] - u[1] * w[:, 0]) / size
			met += [a[0] + x * (b[0] - a[0]) + y * (c[0] - a[0]) for x, y in zip(p, q) if x >= 0 and y >= 0 and x + y <= 1]
	return min(met), *line


def corners(nodes, name, *patches):
	# Every corner of a node's faces at rest, or of the named patches alone, each with its mirrored copy
	own = {q for k in patches for q in (k, k + ".port")}
	return np.concatenate([np.asarray(f, float)[:, :3] for patch, faces, _ in nodes[name].part.patches if not own or patch in own for f in faces])


def hardpoints(nodes):
	# Each launcher, port to starboard, as the flight model numbers them: 1 and 6 the side bays, 2 and 5 the forward main bay,
	# 3 and 4 the aft one. Where a store's mount sits at rest, the bay that opens for it and what it carries unasked. A
	# store's own file says where on it the mount is
	main, side, out = bays.SPEC["main"], bays.SPEC["side"], {}

	def add(node, bay, kind, mount, forward, up):
		seat = {"mount": exported(mount), "forward": heading(forward), "up": heading(up)}
		out[str(len(out) + 1)] = {"mount": seat["mount"], "forward": seat["forward"], "bay": bay, "parts": [node], "rounds": {node: {"kind": kind, **seat}}}
		return out[str(len(out))]

	def rail(m, word):
		nose, way, up = bays.carried()
		hanger = arms.SPEC["r74m2"]["hooks"]["value"][0][0]   # the mount its own points file gives
		own = np.array([1, m, 1])
		add(f"bay_{word}_rail", word, "r74m2", (nose + way * hanger + up * arms.Missile("r74m2").radius(hanger)) * own, -way * own, up * own)

	rail(-1, "left")
	for which, m, word in (("forward", -1, "left"), ("aft", -1, "left"), ("aft", 1, "right"), ("forward", 1, "right")):
		node = f"launcher_main_{which}_{word}"
		one, y = arms.Missile("r77m"), m * main["launcher"]["offset"]
		hook = sum(main[which]["inside"]) / 2 - one.length / 2 + one.v("hooks")[0][0]   # its mount, the missile's middle at the bay's
		point = add(node, f"main.{which}", "r77m", (hook, y, main[which]["store"] + 0.11), (-1, 0, 0), (0, 0, 1))
		if which == "forward":      # its adapter shows with it; a heavy missile hangs from the hooks themselves
			point["rounds"][node]["parts"] = [f"adapter_{word}"]
			point["rounds"][f"hooks_{word}"] = {"kind": "kh58", "kinds": ["kh58", "kh69"], "mount": exported(nodes[f"hooks_{word}"].pivot), "forward": [1.0, 0.0, 0.0], "up": [0.0, 1.0, 0.0]}
	rail(1, "right")
	return out


def hidden(points, nodes):
	# What the engine leaves undrawn while a bay's doors are shut (game/joints.ts): its launchers with what hangs on them. By
	# the drive that opens the doors, the drives of the launchers' joints; the doors and the bays' walls, the skin's own, stay.
	# The gear goes the same way, but for what closes a well and is not called a door: the nose jack, with the strip under it
	carries = lambda node: any(finish == "skin" for _, _, finish in node.part.patches)
	closing = [name for name, node in nodes.items() if (node.drive or "").startswith("gear.") and "door" not in name.split("_") and carries(node)]
	out = {"gear.doors": {"drives": ["gear.nose", "gear.main"], "doors": closing, "parts": []}}
	for point in points.values():
		drives = [nodes[part].drive for part in point["parts"]]
		opens = f"bay.{point['bay']}" + (".door" if drives[0].endswith(".rail") else "")
		out.setdefault(opens, {"drives": [], "doors": [], "parts": []})["drives"] += drives
	return out


def vapour(nodes, body):
	# Where vortices leave the starboard side: the root extension's shoulder, the wing root's trailing edge, the flaperon's
	# outer corner, the tip. And what the vapour lies on: the glass at ten stations from its tail forward ([ahead, top, half
	# width, foot]) and the wing at six spans ([out, leading edge, trailing edge, highest])
	place = lambda k: np.array([*shape.CORNER[k], float(shape.wing(*shape.CORNER[k])[0])])
	near = body[(np.abs(body[:, 0] - 7.65) < 0.25) & (body[:, 1] > 1.9) & (body[:, 1] < 2.4)]
	glass = np.concatenate([corners(nodes, "canopy", "canopy.glass"), corners(nodes, "body", "windscreen")])
	first, last = glass[:, 0].min(), glass[:, 0].max()
	step, rows, spans = (last - first) / 9, [], []
	for k in range(10):
		s = last - step * k
		q = glass[np.abs(glass[:, 0] - s) <= step / 2 + 1e-6]
		rows.append(number((exported((s, 0, 0))[0], exported((s, 0, q[:, 2].max()))[1], np.abs(q[:, 1]).max(), exported((s, 0, q[:, 2].min()))[1])))
	for y in np.linspace(3.3, 6.2, 6):
		front, back = float(shape.WING_LEADING(y)), float(shape.WING_TRAILING(y))
		middle, half = shape.wing(np.linspace(front, back, 41), y)
		spans.append(number((y, exported((front, 0, 0))[0], exported((back, 0, 0))[0], exported((0, 0, (middle + half).max()))[1])))
	trunk = body[np.abs(body[:, 0] - shape.CORNER["wing_root_trailing"][0]) < 0.15]
	return {
		"lex": exported((7.65, 2.3, near[:, 2].max() + 0.03)), "root": exported(place("wing_root_trailing")), "flap": exported(place("aileron_inner")), "tip": exported(place("tip_trailing")),
		"canopy": rows, "axis": exported((0, 0, (trunk[:, 2].max() + trunk[:, 2].min()) / 2))[1], "wing": spans,
	}


def landmarks():
	# Fixed places the game measures from
	out = {"nose": exported((0, 0, 0))}
	for m, word in ((-1, "left"), (1, "right")):
		tip = float(shape.FIN["tip"])
		out[f"fin_tip_leading_{word}"], out[f"fin_tip_trailing_{word}"] = (exported(shape.fin(tip, k) * [1, m, 1]) for k in (0, 1))
	return out


def document(nodes, rig):
	origin = shape.ORIGIN
	return {
		"frame": {"origin": {"station": float(origin[0]), "offset": float(origin[1]), "height": float(origin[2])}},
		"preview": {"azimuth": 20, "elevation": -12},   # degrees: where the flight setup pages picture it from
		"motion": motion(),
		"joints": {name: rig.entries[name] for name in sorted(rig.entries)},
		"points": points(nodes),
	}


def motion():
	# How long each thing takes, seconds, and the gear's sequence each way
	spec = shape.FACTS["layout"]["motion"]
	seconds = {k: v["value"] for k, v in spec.items() if isinstance(v, dict) and "value" in v}
	whole = seconds["gear_nose"] + 2 * seconds["gear_doors"]
	door, main = seconds["gear_doors"] / whole, seconds["gear_main"] / whole
	# Each part of the gear's share of the whole stroke: the main doors open before their legs
	# come down and shut after they are up; the nose gear's doors are in its own schedule
	gear = {
		"up": {"nose": [0.0, 1.0], "main": [0.0, main], "doors": [main, main + door]},
		"down": {"nose": [0.0, 1.0], "doors": [0.0, door], "main": [door, door + main]},
	}
	bay = {"side": {k: v["value"] for k, v in spec["bay_side"].items()}, "main": {k: v["value"] for k, v in spec["bay_main"].items()}}
	return {"seconds": seconds, "gear": {way: {k: number(v, 4) for k, v in parts.items()} for way, parts in gear.items()}, "bay": bay}
