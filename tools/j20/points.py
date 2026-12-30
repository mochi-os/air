# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the engine and the server read of the J-20 beside its faces (claude/plans/air-j20.md, Points file): places in the
# engine's axes, metres, measured from the built parts as their joints pose them; the lamps; and the named corners the
# photo match compares. numpy only.
import json
import math
import os

import numpy as np

import airframe as shape
import look
import stores
import surfaces
from parts import ORIGIN, SIDES, back, engine, heading
from shapes import after, turning

FACTS = shape.FACTS
DOWN = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}


def metre(v):
	return round(float(v), 4)


class Posed:
	# The parts with their joints driven: a node's points, or one place that rides on it
	def __init__(self, nodes, rig, pose):
		self.nodes, self.rig, self.of = nodes, rig, look.places(rig, pose)

	def carry(self, name, p):
		turn, shift = self.of(name if name in self.rig else None)
		return np.asarray(p, float) @ turn.T + shift

	def points(self, name, island=None):
		part = self.nodes[name]
		v = back(np.array(part.vertices))
		if island:
			own = sorted({i for f, n in zip(part.faces, part.islands) if n.startswith(island) for i in f})
			if not own:
				raise ValueError(f"{name} has no {island}")
			v = v[own]
		return self.carry(name, v)

	def origin(self, name):
		return self.carry(name, self.rig[name].origin)


def middle(p):
	return (p.min(0) + p.max(0)) / 2


def points(nodes, rig):
	rest, down = Posed(nodes, rig, {}), Posed(nodes, rig, DOWN)
	crew, gear, z = FACTS["layout"]["crew"], FACTS["gear"], FACTS["nozzle"]
	out = {"eye": engine([*crew["eye"], 0]), "seat": engine([*crew["seat"], 0])}
	out["nozzles"] = {side: {"exit": engine([z["tip"], z["lean"][0], z["lean"][1] * sign]), "radius": z["open"], "shut": z["shut"]} for side, sign in SIDES.items()}
	# each wheel hanging, with its oleo's drive as the jet stands (static) and fully in (full), and where it stands then
	legs, ground = {}, []
	for leg, key in (("nose", "nose"), ("left", "main"), ("right", "main")):
		f = gear[key]
		stood = Posed(nodes, rig, DOWN | {f"oleo.{leg}": f["static"]}).origin(f"gear_{leg}_wheel")
		legs[leg] = {"axle": engine(stood), "hanging": engine(down.origin(f"gear_{leg}_wheel")), "radius": f["radius"], "loaded": f["loaded"], "static": f["static"], "full": f["travel"]}
		ground.append(stood[1] - f["loaded"])
	out["gear"], out["ground"] = legs, {"nose": metre(ground[0]), "main": metre(ground[1])}
	# the refuelling probe's nozzle, out
	tip = Posed(nodes, rig, {"probe": 1.0}).points("probe_tube")
	out["probe"] = engine(tip[np.argsort(tip[:, 0])[:16]].mean(0))
	# what the airframe rests on with its gear up: its lowest skin at four stations, the ventral fins and the wing tips
	body = rest.points("body")
	low = lambda s: float(body[(np.abs(body[:, 0] - s) < 0.3) & (np.abs(body[:, 2]) < 1.5)][:, 1].min())
	out["belly"] = [engine([s, low(s), 0]) for s in (2.4, 6.6, 11.0, 15.5)]
	w, f = FACTS["wing"], FACTS["ventral"]
	for sign in SIDES.values():
		out["belly"].append(engine(np.array(f["tip_front"]) * [1, 1, sign]))
	s = float(surfaces.leading(w["tip"])) + 0.6
	out["wingtips"] = {side: engine([s, float(surfaces.height(s, w["tip"])[0]), w["tip"] * sign]) for side, sign in SIDES.items()}
	out["belly"] += list(out["wingtips"].values())
	out["parachute"] = engine(FACTS["fittings"]["parachute"]["canister"])
	out["hardpoints"] = hardpoints()
	# every store part's node (a "show" joint on the stores drive): the engine gathers these into the distant stages' loadout (stages_stores), shown as the jet carries them
	out["stores"] = sorted(name for name, joint in rig.items() if joint.entry and joint.entry.get("motion") == "show" and joint.entry.get("drive") == "stores")
	out["doorways"] = {"main": {"fore": metre(ORIGIN - FACTS["bays"]["main"]["front"][0][0]), "aft": metre(ORIGIN - FACTS["bays"]["main"]["aft"][0][0]), "half": FACTS["bays"]["main"]["hinge"]}}
	every = [rest.points(n) for n, p in nodes.items() if p.faces]
	main = out["ground"]["main"]
	out["spans"] = {"spread": metre(2 * max(np.abs(p[:, 2]).max() for p in every)), "height": metre(max(p[:, 1].max() for p in every) - main)}
	out["vapour"] = vapour(rest)
	out["lights"] = lights(rest, down)
	out["sheds"] = {side: f"wing_outer_{side}" for side in SIDES}      # what comes away with a torn wing
	out["strips"] = {side: list(first) for side, first in zip(SIDES, ((6, 3), (25, 3)))}      # and the flight model's strips it stands for: the first and how many
	out["vitals"] = vitals()
	out["landmarks"] = landmarks()
	return out


def vitals():
	# What a round can hit inside: capsules, each its axis's ends and its radius
	f, gear, face, out = FACTS["vitals"], FACTS["gear"], FACTS["duct"]["face"], {}
	volume = lambda a, b, radius, sign=1: {"ends": [engine(np.array(a) * [1, 1, sign]), engine(np.array(b) * [1, 1, sign])], "radius": radius}
	rear = [FACTS["burner"]["at"], *FACTS["nozzle"]["middle"]]
	out["engines"] = [volume(face["at"], rear, face["radius"], sign) for sign in SIDES.values()]
	out["tanks"] = [volume(*one) for one in f["body"]] + [volume(*one, sign) for one in f["sides"] for sign in SIDES.values()]
	out["legs"] = [volume(gear["nose"]["pivot"], gear["nose"]["axle"], f["legs"]["nose"])] + [volume(gear["main"]["stow"]["hinge"], gear["main"]["axle"], f["legs"]["main"], sign) for sign in SIDES.values()]
	out["panel"] = f["panel"]
	return out


def hardpoints():
	# Each station that carries something, port to starboard: the bay it is in, the node that carries it, and how a round
	# sits on that at rest. The missiles' own files say where on them the mount is
	out, b = {}, FACTS["bays"]
	m, r = b["room"]["missiles"], b["rail"]
	mount = lambda place, along, up, kind, bay, node, name: {"name": name, "mount": engine(place), "forward": [1.0, 0.0, 0.0], "bay": bay, "parts": [node] if node else [], "rounds": {node or "body": {"kind": kind, "mount": engine(place), "forward": heading(along), "up": heading(up)}}}
	stow = after(turning([1, 0, 0], -math.radians(r["angle"]), [9.9, *r["pivot"]]), turning([1, 0, 0], -math.radians(r["rock"][-1][1]), [9.9, *r["pin"]]))
	nose, tail = np.array(r["nose"], float), np.array(r["tail"], float)
	hanger = nose + (tail - nose) / np.linalg.norm(tail - nose) * r["round"]["shoes"][1] + np.array([0, 1, -1]) / math.sqrt(2) * r["radius"]
	for number, side in ((3, "left"), (8, "right")):
		own = np.array([1, 1, SIDES[side]])
		turned = lambda v: (stow[0] @ np.asarray(v, float)) * own
		out[str(number)] = mount((stow[0] @ hanger + stow[1]) * own, turned(nose - tail), turned(np.array([0, 1, -1]) / math.sqrt(2)), "pl10", side, f"bay_{side}_rail", f"side_{side}")
	for number, y in zip((4, 5, 6, 7), (-m["out"][1], -m["out"][0], m["out"][0], m["out"][1])):
		out[str(number)] = mount([(m["from"] + m["to"]) / 2, m["up"] + 0.1015, y], [-1, 0, 0], [0, 1, 0], "pl15", "main", None, f"main_{number - 3}")
	for number, side, which in stores.stations():      # the wing's pylons, their parts shown by what they carry
		at, rails = stores.mounts(number, side, which)
		out[str(number)] = {"name": f"wing_{which}_{'right' if side > 0 else 'left'}", "mount": engine(at), "forward": [1.0, 0.0, 0.0], "bay": None, "parts": sorted([f"pylon_{number}", f"rack_{number}", f"tank_{number}", *rails]),
			"rounds": {name: {"kind": "pl15", "mount": engine(place), "forward": [1.0, 0.0, 0.0], "up": [0.0, 1.0, 0.0]} for name, place in rails.items()}}
	return dict(sorted(out.items(), key=lambda kv: int(kv[0])))


def vapour(rest):
	# Where the vortices leave the starboard side, and what the vapour lies on: the canopy at ten stations from its tail to its
	# front ([x, top, half width, foot]), and the wing's upper surface at six spans ([z, leading edge's x, trailing edge's, highest point])
	w, rows = FACTS["wing"], []
	lid = rest.points("canopy", "canopy_")
	front, tail = 2.75, 5.90
	step = (tail - front) / 9
	for k in range(10):
		s = tail - step * k
		near = lid[np.abs(lid[:, 0] - s) <= step / 2]
		rows.append([round(ORIGIN - s, 5), *(round(float(v), 5) for v in (near[:, 1].max(), np.abs(near[:, 2]).max(), near[:, 1].min()))])
	top = lambda s, z: float(np.add(*surfaces.height(s, z)))
	root, tip, spans = 2.8, w["tip"], []
	for z in np.linspace(root, tip - 0.75, 6):
		lead, trail = float(surfaces.leading(z)), float(surfaces.trailing(z))
		spans.append([round(float(z), 5), round(ORIGIN - lead, 5), round(ORIGIN - trail, 5), round(max(top(s, z) for s in np.linspace(lead + 0.01, trail - 0.01, 31)), 5)])
	corner = lambda s, z: engine([s, top(s, z), z])
	c = FACTS["canard"]
	return {"canard": engine(np.add(c["cut_tip"], c["tip_front"]) / 2), "lex": engine([9.30, 0.35, 2.0]), "root": corner(float(surfaces.trailing(root)) - 0.02, root), "flap": corner(float(surfaces.trailing(w["split"])) - 0.02, w["split"]),
		"tip": corner(float(surfaces.trailing(tip)) - 0.02, tip - 0.02), "canopy": rows, "axis": 0.08, "wing": spans}


def lights(rest, down):
	# The lamps, each at its built fitting: the wing's teardrops, the strips on the nose, the fins and the wing tips, the
	# nose leg's landing lamps. The strobes are guessed, on the spine and the belly
	out, strips = {}, FACTS["fittings"]["painted"]
	lamp = lambda name, at, colour, kind, node=None: out.__setitem__(name, {"position": engine(at), "colour": colour, "kind": kind, **({"node": node} if node else {})})
	for side, sign in SIDES.items():
		for name, island in (("wing", "lamp."), ("wing_lower", "lamp_lower.")):
			lamp(f"position_{name}_{side}", middle(rest.points(f"wing_outer_{side}", island)), "green" if sign > 0 else "red", "position", f"wing_outer_{side}")
		for k, f in enumerate(FACTS["fittings"]["strips"]):
			lamp(f"formation_nose_{('front', 'aft')[k]}_{side}", np.mean(f["line"], 0) * [1, 1, sign], "green", "formation")
		for name, f in ((k, v) for k, v in strips.items() if k != "note"):
			lamp(f"formation_{name}_{side}", np.mean(f["line"], 0) * [1, 1, sign], "green", "formation", f"fin_{side}" if f["node"] == "fin" else None)
		tail = np.add(FACTS["fin"]["cut_upper"], FACTS["fin"]["cut_lower"]) / 2
		lamp(f"position_tail_{side}", tail * [1, 1, sign], "white", "position", f"fin_{side}")
	for name, place in FACTS["layout"]["strobes"]["at"].items():
		lamp(f"strobe_{name}", place, "red", "strobe")
	f = FACTS["gear"]["nose"]["lamps"]
	lamp("landing", [f["station"], f["height"], 0], "white", "landing", "gear_nose_strut")
	return out


def landmarks():
	# Corners of the built shape at rest, each with the node it rides on, for the photo match
	out = {}
	mark = lambda name, at, node="body": out.__setitem__(name, {"at": engine(at), "node": node})
	mark("apex", [0, 0, 0])
	for name, at in json.load(open(os.path.join(shape.HERE, "points.json")))["fixed"].items():
		if name.startswith(("sensor", "bay_front", "bay_aft", "ventral", "wing_", "side_bay", "boom_", "canopy_", "intake_")):
			for side, sign in SIDES.items() if abs(at[2]) > 0.02 else (("", 1),):
				mark(f"{name}_{side}".rstrip("_"), np.array(at) * [1, 1, sign], "canopy" if name.startswith("canopy") else f"wing_outer_{side}" if name.startswith("wing_") and abs(at[2]) > surfaces.BREAK else "body")
	for side, sign in SIDES.items():
		own = np.array([1, 1, sign])
		for name in ("tip_front", "cut_upper", "cut_lower"):
			mark(f"fin_{name}_{side}", np.array(FACTS["fin"][name]) * own, f"fin_{side}")
		for name in ("tip_front", "cut_tip", "cut_rear"):
			mark(f"canard_{name}_{side}", np.array(FACTS["canard"][name]) * own, f"canard_{side}")
	return out
