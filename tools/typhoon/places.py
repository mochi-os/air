# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The points file's places: every position the engine and the server need, read
# off the built model where it has them, in fa18c.json's shape. The model comes
# at rest, in the working frame of airframe.py. numpy only.
import numpy as np

import airframe as A
import carriage
import exterior
import gear
import rig

SIDES = ((1, "right"), (-1, "left"))
LUG = 1712.0        # an AIM-120's or a Meteor's forward lug behind its nose
HALF = 89.0         # and its radius: where its lugs' feet stand
SHORT = {"ahead": 304.0, "below": 100.0, "hanger": 577.0, "half": 83.0}     # an ASRAAM on its launcher (dvids8904926): its nose ahead of the launcher's, its axis below the guide, its forward hanger
STATIC = {"nose": 0.2, "main": 0.3}     # metres of oleo taken up as the jet stands, from the parked photos
EYE, HIPS = (tuple(float(v) for v in A.LAYOUT["pilot"][k]) for k in ("eye", "hips"))
MUZZLE = (5679.0, 1031.0, -626.0)     # on the bore's line through the middle of the plate over it on the gun's fairing (markings.json), as far forward as its inner ring: a round hole cut along that line shows as such an oval


def lights(e):
	out = {}
	for side, word in SIDES:
		colour = "green" if side > 0 else "red"
		pod = A.POINT[f"pod_light_{word}"]
		out[f"position_{word}"] = {"position": e(pod), "colour": colour, "kind": "position", "node": f"pod_{word}"}
		strip = (np.array([5447, side * 679, 343.0]) + [4465, side * 669, 308.0] + [5442, side * 707, 286.0] + [4467, side * 643, 383.0]) / 4
		out[f"formation_body_{word}"] = {"position": e(strip), "colour": "green", "kind": "formation"}
		out[f"landing_{word}"] = {"position": e(np.array(gear.LAMP) * [1, side, 1]), "colour": "white", "kind": "landing", "node": f"gear_{word}_door_leg"}
	out["position_tail"] = {"position": e((15884, 0, 2483)), "colour": "white", "kind": "position"}
	out["strobe_spine"] = {"position": e((9264, 0, 560)), "colour": "red", "kind": "strobe"}
	out["strobe_belly"] = {"position": e((5425, 605, -1185)), "colour": "red", "kind": "strobe"}
	return out


def stations(e, h):
	# Each hardpoint: where a store's lug sits, the parts that carry it, and how a round sits on each
	out = {}
	wings = {side: exterior.fittings.Wing(side) for side, _ in SIDES}
	for side, _ in SIDES:
		def short(number, first, floor, tilt, y):     # an ASRAAM under a launcher
			low = lambda s: floor + tilt * (s - first)
			s = first - SHORT["ahead"] + SHORT["hanger"]
			return {"kind": "asraam", "mount": e((s, side * y, low(s) - SHORT["below"] + SHORT["half"])), "forward": h((-1, 0, -tilt)), "up": h((-tilt, 0, 1))}
		foot = lambda s, y: e((s, side * y, wings[side].under(s, side * y)))
		one, three, five = (1, 3, 5) if side > 0 else (2, 4, 6)
		y = carriage.RAIL["y"]
		out[one] = {"mount": foot(11300, y), "forward": [1.0, 0.0, 0.0], "parts": [f"rail_{one}"], "rounds": {f"rail_{one}": short(one, 9612.0, -1260.0, carriage.RAIL["tilt"], y)}}
		first = 9080.0
		out[three] = {"mount": foot(10700, 3900), "forward": [1.0, 0.0, 0.0], "parts": [f"pylon_{three}", f"rail_{three}"],
			"rounds": {f"rail_{three}": short(three, first, -1165 + 0.01 * (first - 9300) - 131, 0.018, 3900.0)},
			"store": {"top": e((10010, side * 3900, -1165 + 0.01 * (10010 - 9300) - carriage.GAP)), "forward": h((-1, 0, -0.01)), "up": h((-0.01, 0, 1))}}
		out[five] = {"mount": foot(9450, carriage.TANK["y"]), "forward": [1.0, 0.0, 0.0], "parts": [f"pylon_{five}", f"tank_{five}"]}
		seven, inner = five + 2, carriage.INNER
		s, (first, z, drop) = sum(inner["feet"]) / 2 + 25, inner["floor"]     # a store's crown, midway between the feet that steady it
		out[seven] = {"mount": foot(8000, inner["y"]), "forward": [1.0, 0.0, 0.0], "parts": [f"pylon_{seven}"],
			"store": {"top": e((s, side * inner["y"], z - drop * (s - first) - carriage.GAP)), "forward": h((-1, 0, drop)), "up": h((drop, 0, 1))}}
		for k, (name, (nose, slope)) in enumerate(exterior.fittings.RECESSED.items()):
			number = 9 + 2 * k + (side < 0)
			way = np.array([1, side * slope[0], slope[1]])
			way /= np.linalg.norm(way)
			held = exterior.fittings.LAUNCHER[name]     # its hangers toward its launcher
			up = np.array([0, -side * held["wall"] * np.tan(np.radians(held["roll"])), 1.0])
			up -= way * (up @ way)
			up /= np.linalg.norm(up)
			at = np.array(nose) * [1, side, 1] + way * LUG + up * HALF
			out[number] = {"mount": e(at), "forward": h(-way), "parts": [], "rounds": {"airframe": {"kind": "meteor", "mount": e(at), "forward": h(-way), "up": h(up)}}}
	middle = carriage.CENTRE     # the targeting pod's, its crown midway between its lugs
	s = sum(middle["lugs"]) / 2
	out[13] = {"mount": e((s, 0, -1210)), "forward": [1.0, 0.0, 0.0], "parts": ["pylon_13"], "store": {"kind": "litening", "top": e((s, 0, middle["crown"])), "forward": h((-1, 0, 0)), "up": h((0, 0, 1))}}
	return {str(n): out[n] for n in sorted(out)}


def vapour(e, vertices):
	# Where vortices leave the starboard side, the canopy the vapour keeps out from under, and the wing it lies on
	canard = vertices["canard_right"]
	out = {"lex": e(canard[canard[:, 1].argmax()] + [120, -20, 30])}
	root, flap = np.array([12860.0, 1253, -880]), np.array([12790.0, 5206, -830])
	out["root"], out["flap"] = e(root), e(flap)
	out["tip"] = e(vertices["pod_right"][vertices["pod_right"][:, 0].argmax()])
	glass = np.concatenate([vertices["canopy"], vertices["airframe"][(vertices["airframe"][:, 0] > 2266) & (vertices["airframe"][:, 0] < 3560) & (vertices["airframe"][:, 2] > 560)]])
	line = []
	for s in np.linspace(6200, 2270, 10):
		near = glass[np.abs(glass[:, 0] - s) <= 230]
		line.append([e((s, 0, 0))[0], e((s, 0, near[:, 2].max()))[1], round(float(np.abs(near[:, 1]).max()) / 1000, 5), e((s, 0, near[:, 2].min()))[1]])
	out["canopy"] = line
	body = vertices["airframe"][np.abs(vertices["airframe"][:, 0] - 12860) < 300]
	out["axis"] = e((0, 0, (np.percentile(body[:, 2], 2) + np.percentile(body[:, 2], 90)) / 2))[1]
	wing, span = np.concatenate([vertices[n] for n in ("wing_right", "wing_outer_right", "slat_inner_right", "slat_outer_right", "flaperon_inner_right", "flaperon_outer_right")]), []
	for y in np.linspace(1500, 5150, 6):
		near = wing[np.abs(wing[:, 1] - y) < 130]
		span.append([round(y / 1000, 5), e((near[:, 0].min(), 0, 0))[0], e((near[:, 0].max(), 0, 0))[0], e((0, 0, near[:, 2].max()))[1]])
	out["wing"] = span
	return out


def vitals(e):
	# What a round can hit inside (facts.json layout.vitals), as the server takes it: capsules by the engine, tank or leg each belongs to, port before starboard
	f = A.LAYOUT["vitals"]
	volume = lambda v, index=0, side=1: {"a": e(np.multiply(v[0], [1, side, 1])), "b": e(np.multiply(v[1], [1, side, 1])), "radius": v[2] / 1000, "index": index}
	leg = lambda spec, radius: [spec["pivot"], spec["wheel"], radius]
	body, main = f["body"], leg(gear.MAIN, f["legs"][1])
	return {
		"engines": [volume(f["engine"], 0, -1), volume(f["engine"], 1)],
		"tanks": [volume(v, k) for k, v in enumerate(body)] + [volume(v, len(body) + 2 * k + (side > 0), side) for k, v in enumerate(f["wing"]) for side in (-1, 1)],
		"legs": [volume(leg(gear.NOSE, f["legs"][0])), volume(main, 1, -1), volume(main, 2)],
		"belts": [volume(f["drum"])],
	}


def points(vertices, joints, origin):
	e = lambda p: [round(float(v), 5) + 0.0 for v in np.array([origin[0] - p[0], p[2] - origin[2], p[1]]) / 1000]
	def h(v):
		d = np.array([-v[0], v[2], v[1]], float)
		return [round(float(x), 5) + 0.0 for x in d / np.linalg.norm(d)]
	drive = lambda name, value: rig.posed({name[0]: vertices[name[0]]}, joints, {name[1]: value})[name[0]]
	out = {"eye": e(EYE), "gun": {"muzzle": e(MUZZLE), "direction": [1.0, 0.0, 0.0]}}
	leaves, wide = A.SHAPE["nozzle"]["exit"]
	out["nozzles"] = {word: {"exit": e(A.engine(side)(leaves)), "radius": wide / 1000} for side, word in SIDES[::-1]}
	leg = lambda name, spec, side=1: {"axle": e(np.array(spec["wheel"]) * [1, side, 1]), "radius": spec["radius"] / 1000, "static": STATIC[name], "full": gear.STROKE[name] / 1000}
	out["gear"] = {"nose": leg("nose", gear.NOSE), "left": leg("main", gear.MAIN, -1), "right": leg("main", gear.MAIN)}
	out["ground"] = e((0, 0, gear.MAIN["wheel"][2] - gear.MAIN["radius"] + STATIC["main"] * 1000))[1]
	hook = vertices["hook"]
	out["hook"] = {"pivot": e(joints["hook"]["at"]), "point": e(hook[hook[:, 0].argmax()])}
	tip = drive(("probe_arm", "probe"), 1.0)
	out["probe"] = e(tip[tip[:, 0].argmin()])
	skin = vertices["airframe"]
	low = lambda s: float(np.percentile(skin[(np.abs(skin[:, 0] - s) < 200) & (np.abs(skin[:, 1]) < 700)][:, 2], 1))
	pods = [vertices[f"pod_{w}"][vertices[f"pod_{w}"][:, 2].argmin()] for w in ("left", "right")]
	out["belly"] = [e((s, 0, low(s))) for s in (2500, 5400, 9500, 13200)] + [e(p) for p in pods]
	out["seat"] = e(HIPS)
	out["vapour"] = vapour(e, vertices)
	out["wingtips"] = {w: e((12100, side * 5500, -830)) for side, w in SIDES[::-1]}
	brake = vertices["airbrake"]
	out["speedbrake"] = {"hinge": e(joints["airbrake"]["at"]), "area": round(float(np.ptp(brake[:, 0]) * np.ptp(brake[:, 1])) * 0.85 / 1e6, 3)}
	out["hardpoints"] = stations(e, h)
	out["vitals"] = vitals(e)
	out["sheds"] = {w: f"wing_outer_{w}" for _, w in SIDES[::-1]}     # what comes away with a torn wing, and the server's strips it stands for: the first, how many
	out["strips"] = {"left": [4, 4], "right": [12, 4]}
	out["stores"] = sorted(n for n, j in joints.items() if j.get("drive") == "stores")
	out["lights"] = lights(e)
	out["parachute"] = e(A.FACTS["parachute"]["fixed"])
	out["infrared"] = {"window": e((2217, -354, 598)), "direction": [1.0, 0.0, 0.0]}
	return out
