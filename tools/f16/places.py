# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The points file's places: every position the engine and the server need, read
# off the built model where it has them, in fa18c.json's shape but for a single
# nozzle, a receptacle in place of a probe, and a launcher that seats more than
# one kind of round. The model comes at rest, in exterior.py's frame (FS, BL,
# WL, inches). numpy only.
import numpy as np

import airframe
import gear
import hides
import rig
import stores

INCH = 0.0254
FACTS = airframe.FACTS
SIDES = ((1, "right"), (-1, "left"))
STATIC = {"nose": 0.17526, "main": 0.1905}     # metres of oleo taken up as the jet stands, which the parked photos fix (undercarriage.stroke)
# The eye the cockpit is laid out for. Guessed: where the level horizon falls just under the head-up display's top
# edge and the glare shield cuts the view 15 to 16 degrees down over the nose. Crews' helmets stand 2 in higher.
EYE = (135.6, 0.0, 131.0)


def lights(e, faces):
	# Each lamp where its lens is, by the finish and island it was built with
	def lens(node, island):
		return e(faces(node, island).mean(0))

	out = {}
	for side, word in SIDES:
		colour, tip = "green" if side > 0 else "red", f"rail_{stores.STATION[side, 'tip']}"
		out[f"position_intake_{word}"] = {"position": lens("airframe", f"light.intake.{side}."), "colour": colour, "kind": "position"}
		out[f"position_tip_{word}"] = {"position": lens(tip, f"{tip}.light."), "colour": colour, "kind": "position", "node": tip}
		out[f"formation_tip_{word}"] = {"position": lens(tip, f"{tip}.lamp."), "colour": "white", "kind": "formation", "node": tip}
		out[f"formation_shelf_{word}"] = {"position": lens("airframe", f"light.shelf.{side}."), "colour": "white", "kind": "formation"}
	out["position_tail"] = {"position": lens("airframe", "light.tail."), "colour": "white", "kind": "position"}
	out["strobe_fin"] = {"position": lens("airframe", "fin.light.lens."), "colour": "white", "kind": "strobe"}
	out["formation_belly"] = {"position": lens("airframe", "light.belly."), "colour": "white", "kind": "formation"}
	lamps = faces("gear_nose_door", "nose.lamp.glass.")
	for name, side in (("landing", 1), ("taxi", -1)):     # which case is which is guessed
		out[name] = {"position": e(lamps[lamps[:, 1] * side > 0].mean(0)), "colour": "white", "kind": name, "node": "gear_nose_door"}
	return out


def stations(e, h, under):
	# Each hardpoint: where it meets the wing, the parts that carry it, and how a round or a store sits on each
	f, out = FACTS["stores"], {}
	seats = f["seats"]

	def seated(axis, part):
		# the AIM-9X hangs on the AIM-9M's seat (facts.json)
		return {(part if kind == "aim9m" else f"{part}_{kind}"): {"kind": kind, "part": part, "mount": e(axis.at(seats[own]["along"], 0, -seats[own]["gap"])), "forward": h(-axis.s), "up": h(axis.h)} for kind, own in (("aim9m", "aim9m"), ("aim9x", "aim9m"), ("aim120c", "aim120c"))}

	for side, _ in SIDES:
		mirror = np.array([1, side, 1])
		number = lambda where: stores.STATION[side, where]
		tip, outer, middle, inner = (number(w) for w in ("tip", "outer", "middle", "inner"))
		nose, tail = (np.array(f["tip"][k]) * mirror for k in ("nose", "tail"))
		out[tip] = {"mount": e((365.0, side * 180.0, 101.0)), "forward": [1.0, 0.0, 0.0], "parts": [f"rail_{tip}"], "rounds": seated(stores.Axis(nose, tail, (0, -side, 0)), f"rail_{tip}")}
		foot = lambda s, b: e((s, side * b, float(under(s, b))))
		nose, tail = (np.array([p[0], side * f["outer"]["bl"], p[1]]) for p in f["outer"]["rail"])
		out[outer] = {"mount": foot(387.0, f["outer"]["bl"]), "forward": [1.0, 0.0, 0.0], "parts": [f"pylon_{outer}", f"rail_{outer}"], "rounds": seated(stores.Axis(nose, tail), f"rail_{outer}")}
		(s0, z0), (s1, z1) = f["middle"]["foot"]     # a store hangs from hooks 14 in apart, at the middle of the rack's bay, its top a little below them
		at, slope = (f["middle"]["bay"]["fs"][0] + f["middle"]["bay"]["fs"][-1]) / 2, (z1 - z0) / (s1 - s0)
		out[middle] = {"mount": foot(at, f["middle"]["bl"]), "forward": [1.0, 0.0, 0.0], "parts": [f"pylon_{middle}"], "store": {"top": e(np.array([at, side * f["middle"]["bl"], z0 + (at - s0) * slope]) - np.array([-slope, 0, 1]) / np.hypot(slope, 1) * f["middle"]["gap"]), "forward": h((-1, 0, -slope)), "up": h((-slope, 0, 1))}}
		axis = stores.seat(side)     # a HARM on its launcher
		out[middle] |= {"parts": [f"pylon_{middle}", f"rail_{middle}"], "rounds": {f"rail_{middle}": {"kind": "agm88", "part": f"rail_{middle}", "mount": e(axis.at(f["harm"]["hanger"], 0, f["harm"]["radius"])), "forward": h(-axis.s), "up": h(axis.h)}}}
		out[inner] = {"mount": foot(330.0, f["inner"]["bl"]), "forward": [1.0, 0.0, 0.0], "parts": [f"pylon_{inner}", f"tank_{inner}"]}
	line = f["line"]["pylon"]
	at = float(np.mean(line["braces"]))
	out[5] = {"mount": e((at, 0.0, float(stores.chin([at], 0.3)[0]))), "forward": [1.0, 0.0, 0.0], "parts": ["pylon_5", "tank_5"]}
	return {str(n): out[n] for n in sorted(out)} | {"5r": {"parts": ["pod_5r"]}}


def sight(e, h, solid, joints):
	# What the targeting pod's picture is drawn from. Its own places are from the middle of its length, metres forward, up
	# toward the jet and to its right; its middle and the ways it points are the jet's. What the jet hides is by bearing
	# off the nose, to the right, in the jet's own level: without anything that hangs from it, and with its tanks,
	# launchers and pylons. Bombs and missiles are models of their own, and are not in it.
	f = FACTS["stores"]["sniper"]
	axis, s = stores.Axis(f["nose"], f["tail"]), f["sight"]
	length = float(np.linalg.norm(np.subtract(f["tail"], f["nose"])))
	own = lambda along, up: [round((length / 2 - along) * INCH, 5), round(up * INCH, 5) + 0.0, 0.0]
	pane = sum(stores.PANE) / 2
	pivot = axis.at(s["pivot"], 0, 0)
	hung = {n for n, j in joints.items() if j.get("drive") == "stores"}
	jet = {n: t for n, t in solid.items() if n != "pod_5r"}     # the airframe too, which no joint names
	table = lambda names: hides.table(np.concatenate([jet[n] for n in names])[..., [0, 2, 1]] * [-1, 1, 1], pivot[[0, 2, 1]] * [-1, 1, 1])
	return {
		"middle": e(axis.at(length / 2, 0, 0)), "forward": h(-axis.s), "up": h(axis.h),
		"windows": [own(f["wedge"] * pane / f["radius"], side * pane) for side in (1, -1)], "pivot": own(s["pivot"], 0),
		"pitch": s["pitch"], "fields": s["fields"],
		"hidden": {"step": hides.STEP, "clean": table(sorted(jet.keys() - hung)), "laden": table(sorted(jet))},
	}


def vapour(e, vertices):
	# Where vortices leave the starboard side, the canopy the vapour keeps out from under, and the wing it lies on
	skin = vertices["airframe"]
	metre = lambda v: round(float(v) * INCH, 5)
	strake = skin[(np.abs(skin[:, 0] - 215) < 12) & (skin[:, 1] > 0) & (np.abs(skin[:, 2] - 100) < 8)]
	out = {"lex": e(strake[strake[:, 1].argmax()])}
	wing = np.concatenate([vertices[n] for n in ("wing_right", "wing_outer_right", "flap_leading_right", "flap_leading_outer_right", "flaperon_right", "flaperon_outer_right")])
	flap, tail = np.concatenate([vertices["flaperon_right"], vertices["flaperon_outer_right"]]), vertices["rail_9"]
	inboard, outboard = (flap[np.abs(flap[:, 1] - b) < 4] for b in (flap[:, 1].min(), flap[:, 1].max()))
	out["root"], out["flap"] = (e(q[q[:, 0].argmax()]) for q in (inboard, outboard))
	out["tip"] = e(tail[tail[:, 0].argmax()])
	hood = vertices["canopy"]
	line = []
	for s in np.linspace(hood[:, 0].max() - 4, hood[:, 0].min() + 3, 10):
		near = hood[np.abs(hood[:, 0] - s) <= 7]
		line.append([e((s, 0, 0))[0], e((s, 0, near[:, 2].max()))[1], metre(np.abs(near[:, 1]).max()), e((s, 0, near[:, 2].min()))[1]])
	out["canopy"] = line
	body = skin[(np.abs(skin[:, 0] - 409) < 10) & (np.abs(skin[:, 1]) < 40)]
	out["axis"] = e((0, 0, (np.percentile(body[:, 2], 2) + np.percentile(body[:, 2], 90)) / 2))[1]
	span = []
	for b in np.linspace(58, 176, 6):
		near = wing[np.abs(wing[:, 1] - b) < 5]
		span.append([metre(b), e((near[:, 0].min(), 0, 0))[0], e((near[:, 0].max(), 0, 0))[0], e((0, 0, near[:, 2].max()))[1]])
	out["wing"] = span
	return out


def receptacle(e, h, joints):
	# The boom's way in, as the tankers' session agreed it: the door let down is the slipway's floor
	c, joint = FACTS["fittings"]["receptacle"], joints["receptacle_door"]
	fore, aft = c["mouth"]
	turn = np.radians(c["opens"])
	way = np.array([np.cos(turn), 0, -np.sin(turn)])
	top = np.asarray(joint["at"], float)
	throat = top + way * (aft - fore) / np.cos(turn)
	return {"slipway": e(top), "seat": e(throat + [0, 0, 1.6]), "direction": h(way), "node": "airframe"}


def vitals(e):
	# What a round can hit inside (facts.json vitals), as the server takes it: capsules by the engine, tank or leg each belongs to
	f, legs = FACTS["vitals"], FACTS["undercarriage"]
	volume = lambda v, index=0, side=1: {"a": e(np.multiply(v[0], [1, side, 1])), "b": e(np.multiply(v[1], [1, side, 1])), "radius": round(v[2] * INCH, 5), "index": index}
	nose, main = [legs["nose"]["pivot"], legs["nose"]["axle"], f["legs"][0]], [legs["main"]["pivot"]["strut"], legs["main"]["axle"], f["legs"][1]]
	return {
		"engines": [volume(f["engine"])],
		"tanks": [volume(v, k) for k, v in enumerate(f["body"])] + [volume(v, len(f["body"]) + 2 * k + (side > 0), side) for k, v in enumerate(f["sides"]) for side in (-1, 1)],
		"legs": [volume(nose), volume(main, 1, -1), volume(main, 2)],
		"belts": [volume(f["drum"])],
	}


def landmarks(vertices, e):
	# The outline's corners, for the engine's own measures of the jet
	def far(name, *ways):
		p = vertices[name]
		for way in ways:
			q = p @ np.array(way, float)
			p = p[q > q.max() - 1.2]
		return e(p.mean(0))

	skin, out = vertices["airframe"], {}
	out["apex"] = e(skin[skin[:, 0].argmin()])
	fin = skin[(skin[:, 0] > 440) & (np.abs(skin[:, 1]) < 3) & (skin[:, 2] > 216) & (skin[:, 2] < 224)]
	out["fin_tip_leading"], out["fin_tip_trailing"] = e(fin[fin[:, 0].argmin()]), e(vertices["rudder"][vertices["rudder"][:, 0].argmax()])
	for side, word in SIDES:
		out[f"stabilator_tip_leading_{word}"], out[f"stabilator_tip_trailing_{word}"] = far(f"stabilator_{word}", (0, side, 0), (-1, 0, 0)), far(f"stabilator_{word}", (0, side, 0), (1, 0, 0))
		out[f"wingtip_leading_{word}"], out[f"wingtip_trailing_{word}"] = far(f"flap_leading_outer_{word}", (0, side, 0), (-1, 0, 0)), far(f"wing_outer_{word}", (0, side, 0), (1, 0, 0))
	return out


def points(vertices, joints, faces, under, origin, solid, plus=False):
	"""vertices: each node's at rest; faces(node, island prefix): the middles of the faces that island holds; under(FS, BL): the wing's underside; solid: each node's triangles at rest."""
	def e(p):
		x, y, z = (np.asarray(p, float) - origin) * INCH
		return [round(float(v), 5) + 0.0 for v in (-x, z, y)]

	def h(v):
		d = np.array([-v[0], v[2], v[1]], float)
		return [round(float(x), 5) + 0.0 for x in d / np.linalg.norm(d)]

	aft, legs = FACTS["aft"]["nozzle"], FACTS["undercarriage"]
	out = np.array([0, -0.75, 0.66])      # square out of the port, as details.sides seats it
	gun = faces("airframe", "gun.port").mean(0) + out / np.linalg.norm(out) * FACTS["fittings"]["gun"]["clear"]      # out of the hollow, so that a round leaves the jet without passing through its forward end
	out = {"eye": e(EYE), "gun": {"muzzle": e(gun), "direction": [1.0, 0.0, 0.0]}}
	nozzle = {"exit": e((aft["exit"], 0, aft["axis"][1][1])), "radius": round(aft["lip"][-1][1] * INCH, 4)}
	out["nozzles"] = {"left": nozzle, "right": dict(nozzle)}     # the engine knows one engine by its exit named twice

	def leg(name, axle, side=1):
		return {"axle": e(np.array(axle, float) * [1, side, 1]), "radius": round(gear.TYRES[name][0] * INCH, 4), "static": STATIC[name], "full": round(sum(legs["stroke"][name]) * INCH, 4)}

	main = legs["main"]["axle"]
	out["gear"] = {"nose": leg("nose", legs["nose"]["axle"]), "left": leg("main", main, -1), "right": leg("main", main)}
	out["ground"] = e((0, 0, main[2] - gear.TYRES["main"][0]))[1]
	hook = vertices["hook"]
	out["hook"] = {"pivot": e(joints["hook"]["at"]), "point": e(hook[hook[:, 0] > hook[:, 0].max() - 1.0].mean(0) * [1, 0, 1])}
	out["receptacle"] = receptacle(e, h, joints)
	skin = vertices["airframe"]
	low = lambda s: float(np.percentile(skin[(np.abs(skin[:, 0] - s) < 6) & (np.abs(skin[:, 1]) < 20)][:, 2], 1))
	fins = [skin[(skin[:, 0] > 430) & (skin[:, 0] < 520) & (skin[:, 1] * side > 8)] for side, _ in SIDES[::-1]]
	out["belly"] = [e((s, 0, low(s))) for s in (90, 190, 330, 440)] + [e(p[p[:, 2].argmin()]) for p in fins]
	out["seat"] = e(FACTS["pit"]["seat"]["at"])
	out["vapour"] = vapour(e, vertices)
	out["wingtips"] = {word: e((365.0, side * 185.9, 101.0)) for side, word in SIDES[::-1]}
	brakes = [n for n in joints if n.startswith("speedbrake_")]
	area = sum(float(np.ptp(vertices[n][:, 0]) * np.ptp(vertices[n][:, 1])) for n in brakes)
	out["speedbrake"] = {"hinge": e(np.mean([joints[n]["at"] for n in brakes], 0)), "area": round(area * INCH * INCH, 3)}
	out["hardpoints"] = stations(e, h, under)
	out["hardpoints"]["5r"]["sight"] = sight(e, h, solid, joints)
	out["stores"] = sorted(n for n, j in joints.items() if j.get("drive") == "stores")
	out["lights"] = lights(e, faces)
	out["landmarks"] = landmarks(vertices, e)
	out["vitals"] = vitals(e)
	out["sheds"] = {word: f"wing_outer_{word}" for _, word in SIDES[::-1]}     # what comes away with a torn wing,
	out["strips"] = {"left": [4, 5], "right": [19, 5]}     # and the server's strips it stands for: the first, how many (vitals_test.go)
	if plus:
		out["conformal"] = sorted(n for n in joints if n.startswith("conformal_"))
		pack = FACTS["parachute"]
		out["parachute"] = e((pack["top"][-1][0], 0, (pack["top"][-1][1] + pack["bottom"][-1][1]) / 2))
	return out
