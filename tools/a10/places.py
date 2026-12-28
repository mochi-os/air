# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The points file's places: every position the engine and the server need, read off the built model where it has them, in
# f16c52.json's shape but for two nozzles apart and no hook. The model comes at rest, in exterior.py's frame (FS, BL, WL,
# inches). numpy only.
import numpy as np

import airframe
import pylons
import rig

INCH = 0.0254
FACTS = airframe.FACTS
SIDES = ((1, "right"), (-1, "left"))
STATIC = {"nose": 0.193, "main": 0.2794}     # metres of oleo taken up as the jet stands, which the parked photos fix
DOWN = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
# The eye the cockpit is laid out for. Guessed: midway under the canopy's crown, where the line over the nose falls away 21
# degrees, the view the jet is known for
EYE = (249.0, 0.0, 140.5)


def lights(e, faces):
	"""Each lamp where its lens is, by the finish and island it was built with."""
	def lens(node, island):
		return e(faces(node, island).mean(0))

	out = {}
	for side, word in SIDES:
		out[f"position_tip_{word}"] = {"position": lens(f"wing_{word}", f"tip.light.{word}."), "colour": "green" if side > 0 else "red", "kind": "position", "node": f"wing_{word}"}
		out[f"formation_body_{word}"] = {"position": lens("airframe", f"strip.lamp.{word}."), "colour": "green", "kind": "formation"}
		out[f"formation_fin_{word}"] = {"position": lens(f"fin_{word}", f"fin.strip.{word}."), "colour": "green", "kind": "formation", "node": f"fin_{word}"}
	out["position_tail"] = {"position": lens("airframe", "tail.lamp.lens."), "colour": "white", "kind": "position"}
	out["strobe_spine"] = {"position": lens("airframe", "beacon.0."), "colour": "white", "kind": "strobe"}
	out["landing"] = {"position": lens("gear_nose_strut", "nose.lamp.upper.face"), "colour": "white", "kind": "landing", "node": "gear_nose_strut"}
	out["taxi"] = {"position": lens("gear_nose_steering", "nose.lamp.lower.face"), "colour": "white", "kind": "taxi", "node": "gear_nose_steering"}
	return out


def stations(e, h):
	"""Each pylon: where it meets the wing, and how a store hangs under it, by the middle of its two braces, square to its foot."""
	out = {}
	for number in range(1, 12):
		f, c = FACTS["pylons"][pylons.KIND[min(number, 12 - number)]], pylons.corner(number)
		s = c[0] + f["lug"] + float(np.mean(f["braces"]))
		a, b = (float(pylons.foot(number, v)) for v in (s - 10, s + 10))
		slope = (b - a) / 20
		at = np.array([s, c[1], float(pylons.foot(number, s))])
		top = pylons.under(number, pylons.middle(number), 0, -pylons.RACK["gap"])
		out[str(number)] = {"mount": e(at), "forward": [1.0, 0.0, 0.0], "parts": [f"pylon_{number}"], "store": {"top": e(top), "forward": h((-1, 0, -slope)), "up": h((-slope, 0, 1))}}
		# how its braces close on each store: how far the fore pair and the after one run down their screws, metres, and how their pads tilt, radians (loads.py --braces)
		held = pylons.RACK["stores"]["small" if len(f["hooks"]) == 1 else "large"]
		out[str(number)]["braces"] = {name: {pair: [round(reach * INCH, 5), round(float(np.radians(tilt)), 4)] for pair, (reach, tilt) in zip(pylons.PAIRS, both)} for name, both in sorted(held.items())}
	return out


def vapour(e, vertices):
	"""Where vortices leave the starboard side, the canopy the vapour keeps out from under, and the wing it lies on."""
	metre = lambda v: round(float(v) * INCH, 5)
	wing = np.concatenate([vertices[n] for n in ("wing_right", "aileron_right_upper", "flap_outer_right")])
	strake = vertices["airframe"][(vertices["airframe"][:, 0] > 336) & (vertices["airframe"][:, 0] < 400) & (vertices["airframe"][:, 1] > 26) & (vertices["airframe"][:, 1] < 30) & (vertices["airframe"][:, 2] < 60)]
	out = {"lex": e(strake[strake[:, 2].argmin()]), "tip": e(wing[wing[:, 1] > wing[:, 1].max() - 6][wing[wing[:, 1] > wing[:, 1].max() - 6][:, 0].argmax()])}
	flap = vertices["flap_outer_right"]
	inboard, outboard = (flap[np.abs(flap[:, 1] - b) < 4] for b in (flap[:, 1].min(), flap[:, 1].max()))
	out["root"], out["flap"] = (e(q[q[:, 0].argmax()]) for q in (inboard, outboard))
	hood, line = vertices["canopy"], []
	for s in np.linspace(hood[:, 0].max() - 4, hood[:, 0].min() + 3, 10):
		near = hood[np.abs(hood[:, 0] - s) <= 7]
		line.append([e((s, 0, 0))[0], e((s, 0, near[:, 2].max()))[1], metre(np.abs(near[:, 1]).max()), e((s, 0, near[:, 2].min()))[1]])
	out["canopy"] = line
	skin = vertices["airframe"]
	body = skin[(np.abs(skin[:, 0] - 440) < 10) & (np.abs(skin[:, 1]) < 28)]
	out["axis"] = e((0, 0, (np.percentile(body[:, 2], 2) + np.percentile(body[:, 2], 90)) / 2))[1]
	span = []
	for b in np.linspace(125, 335, 6):
		near = wing[np.abs(wing[:, 1] - b) < 5]
		span.append([metre(b), e((near[:, 0].min(), 0, 0))[0], e((near[:, 0].max(), 0, 0))[0], e((0, 0, near[:, 2].max()))[1]])
	out["wing"] = span
	return out


def receptacle(e, h, joints):
	"""The boom's way in, as the tankers' session agreed it: the door let down is the slipway's floor, the socket in the wall at its foot."""
	joint = joints["receptacle_door"]
	turn = np.interp(1.0, *np.array(joint["keys"], float).T)
	way = rig.turning(joint["axis"], turn) @ np.array([1.0, 0, 0])
	f = FACTS["fittings"]["receptacle"]
	at, depth = f["wall"][:2]
	crown = lambda s: float(airframe.Skin("body").half(np.array([s]))[0][-1][1])
	fore, aft = (s for s, _ in f["outline"][:2])
	level = crown(aft) + (crown(aft) - crown(fore)) * (at - aft) / (aft - fore)     # the wall hangs from the skin's line, as details.receptacle has it
	return {"slipway": e(joint["at"]), "seat": e((at, 0, level - depth)), "direction": h(way), "node": "airframe"}


def landmarks(vertices, e):
	"""The outline's corners, for the engine's own measures of the jet."""
	def far(name, *ways):
		p = vertices[name]
		for way in ways:
			q = p @ np.array(way, float)
			p = p[q > q.max() - 1.2]
		return e(p.mean(0))

	skin, out = vertices["airframe"], {}
	out["apex"] = e(skin[skin[:, 0].argmin()])
	for side, word in SIDES:
		out[f"fin_tip_leading_{word}"], out[f"fin_tip_trailing_{word}"] = far(f"fin_{word}", (0, 0, 1), (-1, 0, 0)), far(f"rudder_{word}", (0, 0, 1), (1, 0, 0))
		out[f"tailplane_tip_leading_{word}"], out[f"tailplane_tip_trailing_{word}"] = far(f"tailplane_{word}", (0, side, 0), (-1, 0, 0)), far(f"elevator_{word}", (0, side, 0), (1, 0, 0))
		out[f"wingtip_leading_{word}"], out[f"wingtip_trailing_{word}"] = far(f"wing_{word}", (0, side, 0), (-1, 0, 0)), far(f"wing_{word}", (0, side, 0), (1, 0, 0))
	return out


def points(vertices, joints, faces, origin):
	"""vertices: each node's at rest; faces(node, island prefix): the middles of the faces that island holds."""
	def e(p):
		x, y, z = (np.asarray(p, float) - origin) * INCH
		return [round(float(v), 5) + 0.0 for v in (-x, z, y)]

	def h(v):
		d = np.array([-v[0], v[2], v[1]], float)
		return [round(float(x), 5) + 0.0 for x in d / np.linalg.norm(d)]

	def stood(name):     # a joint's place with the legs down and the oleos out
		turn, shift = rig.chained(joints, joints[name]["parent"], lambda joint: DOWN.get(joint.get("drive"), 0.0), {})
		return turn @ np.asarray(joints[name]["at"], float) + shift

	muzzle = FACTS["gun"]
	out = {"eye": e(EYE), "gun": {"muzzle": e((muzzle["muzzle"], muzzle["offset"], muzzle["level"])), "direction": [1.0, 0.0, 0.0]}}
	out["nozzles"] = {}
	for side, word in SIDES[::-1]:
		rim = faces(f"nacelle_{word}", "pipe.")
		last = rim[rim[:, 0] > FACTS["nacelle"]["ends"]["pipe"] - 1.5]
		out["nozzles"][word] = {"exit": e((FACTS["nacelle"]["ends"]["pipe"], *(last[:, 1:].min(0) + last[:, 1:].max(0)) / 2)), "radius": round(FACTS["nacelle"]["pipe"]["at"][-1][1] * INCH, 4)}

	def leg(name, facts, kind):
		return {"axle": e(stood(name)), "radius": round(facts["wheel"]["radius"] * INCH, 4), "static": STATIC[kind], "full": round(facts["stroke"] * INCH, 4)}

	gear = FACTS["gear"]
	out["gear"] = {"nose": leg("gear_nose_wheel", gear["nose"], "nose"), "left": leg("gear_left_wheel", gear["main"], "main"), "right": leg("gear_right_wheel", gear["main"], "main")}
	out["ground"] = round(out["gear"]["right"]["axle"][1] + STATIC["main"] - out["gear"]["right"]["radius"], 5)
	out["receptacle"] = receptacle(e, h, joints)
	skin = vertices["airframe"]
	low = lambda s: float(np.percentile(skin[(np.abs(skin[:, 0] - s) < 6) & (np.abs(skin[:, 1]) < 20)][:, 2], 1))
	pods = [skin[(np.abs(skin[:, 1] - side * 101) < 12) & (skin[:, 2] < 60)] for side, _ in SIDES[::-1]]
	out["belly"] = [e((s, 0, low(s))) for s in (150, 270, 420, 600, 740)] + [e(p[p[:, 2].argmin()]) for p in pods]
	out["seat"] = e((257.2, 0.0, 109.2))      # where the cockpit's seat back meets its pan (cockpit/seat.py)
	out["vapour"] = vapour(e, vertices)
	out["wingtips"] = {word: e(vertices[f"wing_{word}"][(vertices[f"wing_{word}"][:, 1] * side).argmax()]) for side, word in SIDES[::-1]}
	brakes = [n for n in joints if n.startswith("aileron_") and n.endswith(("_upper", "_lower"))]
	area = sum(float(np.ptp(vertices[n][:, 0]) * np.ptp(vertices[n][:, 1])) for n in brakes)
	out["speedbrake"] = {"hinge": e(np.mean([joints[n]["at"] for n in brakes], 0)), "area": round(area * INCH * INCH, 3)}
	out["hardpoints"] = stations(e, h)
	out["sheds"] = {word: f"wing_{word}" for _, word in SIDES[::-1]}     # what comes away with a torn wing, and the flight core's strips of it: the first, and how many (a10c.go)
	out["strips"] = {"left": [4, 5], "right": [20, 5]}
	out["stores"] = sorted(n for n, j in joints.items() if j.get("drive") == "stores")
	out["lights"] = lights(e, faces)
	out["landmarks"] = landmarks(vertices, e)
	return out
