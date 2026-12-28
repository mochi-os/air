# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the engine and the server read of the J-35 beside its faces (claude/plans/air-j35.md, Points file): places in the
# engine's axes, metres, measured from the built parts as their joints pose them; the lamps; and the named corners the
# photo match compares. numpy only.
import math

import numpy as np

import airframe as shape
import look
import stores
import surfaces
from fittings import Skin
from parts import ORIGIN, SIDES, back, engine, heading

FACTS = shape.FACTS
DOWN = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
HUNG = ("pylon_", "launcher_", "rack_", "reflector")


def metre(v):
	return round(float(v), 4)


class Posed:
	# The parts with their joints driven: a node's points, or one place that rides on it
	def __init__(self, nodes, rig, pose):
		self.nodes, self.rig, self.of = nodes, rig, look.places(rig, pose)

	def carry(self, name, p):
		turn, shift = self.of(name if name in self.rig else None)
		return np.asarray(p, float) @ turn.T + shift

	def points(self, name):
		return self.carry(name, back(np.array(self.nodes[name].vertices)))

	def rest(self, name, p):
		# Where a point of the posed part lies at rest
		turn, shift = self.of(name)
		return (np.asarray(p, float) - shift) @ turn

	def origin(self, name):
		return self.carry(name, self.rig[name].origin)


def spread(nodes, rig, pose):
	# How far the posed parts reach: across, and up
	stand = Posed(nodes, rig, pose)
	every = [stand.points(n) for n, p in nodes.items() if p.faces and not n.startswith(HUNG)]
	return 2 * max(float(np.abs(p[:, 2]).max()) for p in every), max(float(p[:, 1].max()) for p in every)


def points(nodes, rig):
	out, at = {}, {name: back(np.array(part.vertices)) for name, part in nodes.items() if part.faces}
	skin = Skin(nodes["body"])
	c, gear = FACTS["cockpit"], FACTS["gear"]
	seat = np.array(c["shift"]["seat"])
	h = np.array([*c["helmet"], 0]) + seat
	out["eye"] = engine([h[0] - 0.075, h[1] - 0.03, 0])      # behind the visor
	out["seat"] = engine(np.array([5.208, 0.415, 0]) + seat)
	z = FACTS["nozzle"]["middle"]
	tip = FACTS["nozzle"]["tip"]
	out["nozzles"] = {side: {"exit": engine([tip[1], z[0], z[1] * sign]), "radius": FACTS["nozzle"]["open"], "shut": FACTS["nozzle"]["shut"]} for side, sign in SIDES.items()}
	# each wheel hanging, with its oleo's drive as the jet stands (static) and fully in (full), and where it stands then
	hanging, legs, ground = Posed(nodes, rig, DOWN), {}, []
	for leg, key in (("nose", "nose"), ("left", "main"), ("right", "main")):
		f = gear[key]
		stood = Posed(nodes, rig, DOWN | {f"oleo.{leg}": f["standing"]}).origin(f"gear_{leg}_wheel")
		legs[leg] = {"axle": engine(stood), "hanging": engine(hanging.origin(f"gear_{leg}_wheel")), "radius": f["radius"], "static": f["standing"], "full": f["travel"]}
		ground.append(stood[1] - f["radius"])
	out["gear"], out["ground"] = legs, metre(ground[1])      # under the main wheels
	# the hook's point, which let right down is its lowest, as it lies stowed, and where it hinges
	lowered = Posed(nodes, rig, {"hook": 1.0})
	low = lowered.points("hook")
	claw = low[low[:, 1] < low[:, 1].min() + 0.02]
	pivot = FACTS["hook"]["pivot"]
	out["hook"] = {"pivot": engine([*pivot, 0]), "point": engine(lowered.rest("hook", [claw[:, 0].mean(), claw[:, 1].min(), 0])), "length": metre(math.hypot(claw[:, 0].mean() - pivot[0], claw[:, 1].min() - pivot[1]))}
	# the launch bar's tip raised and lowered to the shuttle, the jet standing
	stand = {"oleo.nose": gear["nose"]["standing"]}
	bar = gear["nose"]["bar"]
	place = {}
	for name, u in (("raised", 0.0), ("seated", 1.0)):
		posed = Posed(nodes, rig, DOWN | stand | {"bar": u})
		p = posed.points("launch_bar")
		place[name] = engine([*p[np.argsort(p[:, 0])[:12]][:, :2].mean(0), 0])
		place["pivot"] = engine(posed.origin("launch_bar"))
	posed = Posed(nodes, rig, DOWN | stand)
	held = {n: posed.points(n) for n in nodes if n.startswith("gear_nose_release")}
	out["launch"] = {"bar": place, "down": math.radians(bar["down"]), **({"holdback": engine([*(lambda q: q[q[:, 0].argmax()][:2])(next(iter(held.values()))), 0])} if held else {})}
	posed = Posed(nodes, rig, {"probe": 1.0})
	tip = posed.points("probe")
	out["probe"] = engine(tip[np.argsort(tip[:, 0])[:16]].mean(0))
	# what the airframe rests on with its gear up: its lowest skin at four stations and each wing tip
	low = lambda s: float(at["body"][np.abs(at["body"][:, 0] - s) < 0.3][:, 1].min())
	out["belly"] = [engine([s, low(s), 0]) for s in (2.2, 6.0, 10.5, 15.0)]
	for side in SIDES:
		p = at[f"wing_{side}"]
		out["belly"].append(engine(p[np.abs(p[:, 2]).argmax()]))
	s, y = FACTS["fittings"]["lamps"]["at"]
	out["wingtips"] = {side: engine([s, float(surfaces.height(s, y)[0]), y * sign]) for side, sign in SIDES.items()}
	out["vapour"] = vapour(nodes, at, skin)
	out["bay"] = bay()
	f = FACTS["sensor"]
	out["sensor"] = {"at": engine([2.06, -0.60, 0]), "ahead": heading([f["low"][0] - f["front"][0], -(f["low"][1] - f["front"][1]) * 3, 0])}
	out["hardpoints"] = stores.points(engine, heading)
	out["stores"] = sorted(name for name in nodes if name.startswith(HUNG))
	across, high = spread(nodes, rig, {})
	folded, up = spread(nodes, rig, {"fold": 1.0})
	main = out["ground"]
	out["spans"] = {"spread": metre(across), "folded": metre(folded), "tailplane": metre(2 * np.abs(at["stabilator_right"][:, 2]).max()), "height": metre(high - main), "tall": metre(up - main)}
	out["lights"] = lights(skin)
	out["vitals"] = vitals()
	out["sheds"] = {side: f"wing_{side}" for side in SIDES}      # what comes away with a torn wing
	out["landmarks"] = landmarks()
	return out


def vitals():
	# What a round can hit inside (facts.json `vitals`), as the server takes it: capsules by the engine slot, tank or leg each belongs to
	f, nose, main = FACTS["vitals"], FACTS["gear"]["nose"], FACTS["gear"]["main"]
	volume = lambda v, index, sign=1: {"a": engine(np.multiply(v[0], [1, 1, sign])), "b": engine(np.multiply(v[1], [1, 1, sign])), "radius": v[2], "index": index}
	first = len(f["middle"])
	shank = [main["stow"]["hinge"], main["axle"], f["legs"]["main"]]
	return {
		"engines": [volume(f["engine"], k, sign) for k, sign in enumerate((-1, 1))],
		"tanks": [volume(v, k) for k, v in enumerate(f["middle"])] + [volume(v, first + 2 * k + (sign > 0), sign) for k, v in enumerate(f["sides"]) for sign in (-1, 1)],
		"legs": [volume([[*nose["pivot"], 0], [*nose["axle"], 0], f["legs"]["nose"]], 0), volume(shank, 1, -1), volume(shank, 2)],
		"belts": [],
		"fans": [],
	}


def bay():
	# The weapon bay's mouth: its ends, and its half width
	f = FACTS["bay"]
	fore, aft = min(p[0] for p in f["front"]), max(p[0] for p in f["aft"])
	return {"fore": metre(ORIGIN - fore), "aft": metre(ORIGIN - aft), "half": 1.145}


def vapour(nodes, at, skin):
	# Where the vortices leave the starboard side, and what the vapour lies on: the canopy at ten stations from its tail
	# to its front ([x, top, half width, foot]), the body's middle height at the wing root, and the wing's upper surface at
	# six spans ([z, leading edge's x, trailing edge's, highest point])
	w = FACTS["wing"]
	lid = nodes["canopy"]
	glass, rows = at["canopy"][sorted({i for face, finish in zip(lid.faces, lid.finishes) if finish in ("glass", "frame") for i in face})], []
	front, tail = 2.20, 5.30
	step = (tail - front) / 9
	for k in range(10):
		s = tail - step * k
		near = glass[np.abs(glass[:, 0] - s) <= step / 2]
		rows.append([round(ORIGIN - s, 5), *(round(float(v), 5) for v in (near[:, 1].max(), np.abs(near[:, 2]).max(), near[:, 1].min()))])
	root, tip = w["root"] if isinstance(w["root"], (int, float)) else 1.95, w["tip"]["outer"][1]
	top = lambda s, z: float(np.add(*surfaces.height(s, z)))
	spans = []
	for z in np.linspace(root, tip - 0.75, 6):
		lead, trail = float(shape.leading(z)), float(shape.trailing(z))
		spans.append([round(float(z), 5), round(ORIGIN - lead, 5), round(ORIGIN - trail, 5), round(max(top(s, z) for s in np.linspace(lead + 0.01, trail - 0.01, 31)), 5)])
	corner = lambda s, z: engine([s, top(s, z), z])
	end = w["flap_ends"][1]
	return {"lex": engine([6.4, float(skin.inward(6.4, 0.0)[0][1]), float(skin.inward(6.4, 0.0)[0][2])]), "root": corner(float(shape.trailing(root)) - 0.02, root), "flap": corner(float(shape.trailing(end)) - 0.02, end),
		"tip": corner(w["tip"]["aft"][0] - 0.02, w["tip"]["aft"][1] - 0.02), "canopy": rows, "axis": 0.08, "wing": spans}


def lights(skin):
	# The lamps by day's fittings: the wing tips' above and below, the yellow strips on the nose, the intakes and the fins,
	# the nose leg's landing lamps. The white tail lamp and the strobes are guessed, at the fins' caps and on the spine's dome
	out = {}
	lamp = lambda name, at, colour, kind, node=None: out.__setitem__(name, {"position": engine(at), "colour": colour, "kind": kind, **({"node": node} if node else {})})
	f, tip = FACTS["fittings"]["lamps"], FACTS["fin"]["tip_aft"]
	for side, sign in SIDES.items():
		s, y = f["at"]
		h = float(surfaces.height(s, y)[0])
		for name, up in (("above", f["up"]), ("below", -f["down"])):
			lamp(f"position_{name}_{side}", [s, h + up, y * sign], "green" if sign > 0 else "red", "position", f"wing_{side}")
		for name, (s, h) in (("nose", (1.98, -0.039)), ("intake", (6.70, -0.04))):
			lamp(f"formation_{name}_{side}", [s, h, (float(skin.inward(s, h)[0][2]) + 0.01) * sign], "green", "formation")
		lamp(f"formation_fin_{side}", [14.02, 1.71, 2.37 * sign], "green", "formation")
		lamp(f"position_tail_{side}", [tip[0] + 0.02, tip[1] - 0.10, (tip[2] - 0.03) * sign], "white", "position")
	line = FACTS["fittings"]["dome"]["line"]
	lamp("strobe_above", [6.12, float(skin.down(6.12, 0)[0][1]) + max(h for _, h in line) + 0.01, 0], "white", "strobe")
	lamp("strobe_below", [12.44, float(skin.up(12.44, 0.35)[0][1]) - 0.02, 0.35], "white", "strobe")
	s, h, z = FACTS["gear"]["nose"]["lamps"]["panel"]
	lamp("landing", [s, h, z], "white", "landing", "gear_nose_strut")
	return out


def landmarks():
	# Corners of the built shape at rest, each with the node it rides on, for the photo match
	out = {}
	mark = lambda name, at, node="body": out.__setitem__(name, {"at": engine(at), "node": node})
	mark("radome_tip", [0, 0, 0])
	fin, tail, wing, sensor = (FACTS[k] for k in ("fin", "tailplane", "wing", "sensor"))
	mark("sensor_front", [sensor["front"][0], sensor["front"][1], 0])
	mark("sensor_bottom", [*sensor["bottom"]])
	for side, sign in SIDES.items():
		own = np.array([1, 1, sign])
		for name in ("tip_front", "tip_aft", "tip_low"):
			mark(f"fin_{name}_{side}", np.array(fin[name]) * own)
		for name in ("tip_front", "tip_outer", "tip_aft"):
			mark(f"stabilator_{name}_{side}", np.array(tail[name]) * own, f"stabilator_{side}")
		for name in ("front", "outer", "aft"):
			s, y = wing["tip"][name]
			mark(f"wing_tip_{name}_{side}", [s, float(surfaces.height(s, y)[0]), y * sign], f"wing_{side}")
	return out
