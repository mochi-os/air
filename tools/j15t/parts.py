# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-15T's nodes: airframe.py's shapes as faces, cut into the parts that
# move, with the joints they move on (claude/plans/air-j15t.md, Contract). A
# node's faces stand where they are on the jet at rest (gear stowed, wings
# spread, surfaces neutral), in Blender's axes; build.py sets each on its joint.
# numpy only.
import hashlib, inspect, json, math, os, pickle

import numpy as np

import airframe as shape
import canopy
import cockpit
import fins
import fittings
import folds
import gear
import mesh
import nozzle
import stores
import tail as tails
import wells
import wings
from mesh import Part, cap, ladder, loft

ORIGIN = 13.46      # the engine's origin, a station on the centreline at the reference line (Contract, Frame)
FACTS = shape.FACTS
SIDES = {"left": -1, "right": 1}
GAP = shape.GAP


def metres(p):
	# The measuring frame (station, height, side) in Blender's axes: x forward, y to port, z up
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], -p[..., 2], p[..., 1]], -1)


def back(p):
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], p[..., 2], -p[..., 1]], -1)


def turned(grid, side):
	# A starboard grid on its own side
	return np.asarray(grid, float) * [1, 1, SIDES[side]]


def take(part, *others):
	# Other parts' faces added to one
	part.__dict__.update(mesh.joining(part, *others).__dict__)


def solid(part, name, grid, finish, start, along=1, round_=1, ends=(True, True)):
	# A closed loft with both its ends shut by rungs either side of column `start`
	p = metres(grid)
	loft(part, name, p, finish, along, round_, closed=True)
	middle = p.mean((0, 1))
	for ring, wanted, end in ((p[0], ends[0], "fore"), (p[-1], ends[1], "aft")):
		if wanted:
			mesh.fill(part, f"{name}.{end}", ring, finish if not callable(finish) else finish(0, 0), middle)


def body():
	# Everything that never moves
	part = Part()
	skin = shape.body()
	first = skin["nose"][0]
	cap(part, "tip", metres(np.vstack([first, turned(first, "left")[-2:0:-1]])), "radome", metres([1, -0.535, 0]), smooth=True, middle=metres([0, (first[0][1] + first[-1][1]) / 2, 0]))
	for side in SIDES:
		for name, grid in skin.items():
			g = turned(grid, side)
			inside = metres([g[:, 0, 0].mean(), 0.0 if name != "aft" else -0.1, 0.0])
			along = {"nose": 2, "cockpit": 2, "shoulder": 2, "aft": 4}[name]
			s = g[:, 0, 0]
			finish = "skin"
			if name == "nose":
				finish = lambda i, j, s=s: "radome" if (s[i] + s[i + 1]) / 2 < RADOME else "skin"
			elif name == "aft":
				finish = lambda i, j, g=g: "metal" if hot(g[i : i + 2, j : j + 2].mean((0, 1))) else "skin"
			loft(part, f"{name}_{side}", metres(g), finish, along=along, round_=2, inside=inside)
		loft(part, f"sting_{side}", metres(turned(shape.sting(), side)), "skin", inside=metres([20.4, -0.15, 0.0]))
		tail(part, side)
		cowl(part, side)
	return part


RADOME = 2.33      # the radome's aft edge, where its lightning strips end


def hot(p):
	# Whether a place on the skin is the nacelle's bare metal: aft of its joint and round the engine
	s, h, z = p
	return s > 17.55 and math.hypot(abs(z) - 1.257, h + 0.44) < 0.76 and h < 0.12


def tail(part, side):
	# The engine's bare end from where the skin parts (tail.py builds the boom's end, nozzle.py carries on from this)
	loft(part, f"engine_{side}", metres(turned(shape.sleeved(shape.outer(shape.nacelle, np.concatenate([[shape.PART - 0.1, shape.PART - 0.004], np.linspace(shape.PART, 19.465, 7)]))), side)), "metal", closed=True)


def cowl(part, side):
	# The intake: its skin, its lip and the duct back to the engine's face
	dip = shape.curved([(10.4, 0.2), (11.2, -0.13), (12.6, -0.13), (14.6, 0.1)])      # the duct's roof, under the stowed main wheel, and
	aside = shape.curved([(10.1, 1.80), (11.1, 1.345), (11.6, 1.36), (12.2, 1.395), (13.3, 1.46), (14.0, 1.56), (14.7, 1.64), (15.3, 1.76)])      # its outboard side, clear of the leg and the covers: guessed
	lean = shape.curved([(10.0, 1.62), (11.2, 1.20), (12.5, 1.20), (13.0, 1.40), (13.8, 1.9)])
	f = FACTS["fittings"]["intake"]
	ramp = shape.curved([*f["ramp"], (12.6, -0.16), (14.6, 0.06), (15.6, 0.1)])      # the ramp's height at the inboard wall, then the roof behind it
	skin = turned(shape.intake(), side)
	edge, way = shape.mouth()
	first, last = (int(np.abs(edge - np.array(shape.MOUTH[k])).sum(1).argmin()) for k in (1, 4))
	strip = lambda j: first - 1 <= j <= last      # the lower lip's bright edge, along the floor and up both sides to just over its hinge
	loft(part, f"intake_{side}", metres(skin), lambda i, j: "bare" if i < 5 and strip(j) else "skin", closed=True)
	loft(part, f"diverter_{side}", metres(turned(shape.diverter(), side)), "skin", facing=metres([0, 0.0, 1.0]) - metres([1, 0, 1.0]))
	under_, over_, outline = shape.splitter()
	loft(part, f"splitter_{side}", metres(turned(np.stack([under_, over_]), side)), "skin", inside=metres(turned(np.vstack([under_, over_]).mean(0)[None], side))[0])
	lip = skin[0]
	centre = lip.mean(0)

	def drawn(ring, by, back_):   # a ring drawn in towards its own middle by a thickness, and back
		c = ring.mean(0)
		d = ring - c
		return c + d * (1 - by / np.maximum(np.linalg.norm(d[:, 1:], axis=1), 1e-9))[:, None] + [back_, 0, 0]

	def under(a, b, by=0.12):   # the lesser of two, rounded where they cross: never over either
		return np.minimum(a, b) - np.maximum(by - np.abs(a - b), 0) ** 2 / (4 * by)

	rings = [lip, drawn(lip, 0.0035, -0.004), drawn(lip, 0.007, 0.0), drawn(lip, 0.011, 0.03)]      # knife edged
	turn = np.arctan2(way[:, 0], way[:, 1])
	inside = lambda s, z: ramp(s) - 0.010 + f["tilt"] * (z - 0.6)      # the ramp's face, tilted with its edge
	low = lambda s, z: -1.205 + 0.123 * (z - 1.15) + 0.018 + 0.05 * shape.ease(s, 11.0, 12.6)      # the floor ahead of the round part
	share = np.clip((edge[:, 1] - low(edge[:, 0], edge[:, 2])) / (inside(edge[:, 0], edge[:, 2]) - low(edge[:, 0], edge[:, 2])), 0, 1)
	share = np.where(way[:, 1] >= 1, 1.0, share)
	for t in np.linspace(0, 1, 56)[1:] ** 1.25:   # from the edge to the engine's round face
		s = lip[:, 0] + 0.03 + (15.57 - lip[:, 0]) * t
		q = np.stack([edge[:, 2], edge[:, 1]], 1)
		for _ in range(3):
			inner, outer = (shape.cheek(np.minimum(s, 12.4), q[:, 1], x)[0] for x in (-1, 1))
			z = (inner + outer) / 2 + way[:, 0] * ((outer - inner) / 2 - 0.016 - 0.014 * shape.ease(s, 9.5, 11.0))
			q = np.stack([z, low(s, z) + (inside(s, z) - low(s, z)) * share], 1)
		round_ = np.stack([1.257 + 0.46 * np.sin(turn), -0.47 + 0.46 * np.cos(turn)], 1)
		q = q + (round_ - q) * shape.ease(s, 11.0, 15.4)[:, None]
		q = np.stack([under(q[:, 0], aside(s)), under(q[:, 1], dip(s))], 1)
		sum_ = q[:, 0] + 0.59 * q[:, 1]
		over = (sum_ - under(sum_, lean(s))) / (1 + 0.59**2)      # its corner under the wheel's pocket, whose wall leans in over it
		q = q - np.stack([over, 0.59 * over], 1)
		rings.append(np.stack([s, q[:, 1], q[:, 0] * SIDES[side]], 1))
	rings = np.array(rings)
	loft(part, f"duct_{side}", metres(rings), lambda i, j: ("bare" if strip(j) else "skin") if i < 3 else "ramp" if rings[i, 0, 0] < f["ramp"][2][0] else "duct", closed=True, inward=True)
	cap(part, f"face_{side}", metres(rings[-1]), "dark", metres(centre + [9, 0, 0]))


def shell():
	# {node: Part}: the closed skin and what moves of it, kept between runs by what makes it
	made = [open(os.path.join(shape.HERE, f), "rb").read() for f in ("mesh.py", "airframe.py")]
	made += [json.dumps({k: v for k, v in FACTS.items() if k not in ("fittings", "layout", "fold", "pylons", "cockpit", "vitals")} | {"intake": FACTS["fittings"]["intake"]}, sort_keys=True).encode()]
	made += [inspect.getsource(f).encode() for f in (metres, back, turned, take, solid, body, hot, tail, cowl, shell)]
	path = os.path.join(shape.HERE, "references", "shells", hashlib.sha1(b"".join(made)).hexdigest() + ".pickle")
	if os.path.exists(path):
		return pickle.load(open(path, "rb"))
	out = {"body": body()}
	panels = shape.wings()
	start = 13 + 5 + 13 + 2      # a strip's middle column behind (airframe.strip)
	names = {"flap leading inner": "flap_leading_inner", "flap leading outer": "flap_leading_outer", "wing outer": "wing", "aileron": "aileron"}
	for side in SIDES:
		solid(out["body"], f"wing_inner_{side}", turned(panels["wing inner"], side), "skin", start)
		# Its root is cut into fewer, longer edges than the body's skin beside it: a lip runs on under the skin, so that no light shows between them
		root = turned(panels["wing inner"], side)[0]
		under = root + (root.mean(0) - root) * [0.002, 0.03, 0] - [0, 0, 0.02 * SIDES[side]]
		loft(out["body"], f"wing_inner_{side}.lip", metres(np.array([under, root])), "skin", closed=True, smooth=False)
		for name, node in names.items():
			p = out[f"{node}_{side}"] = Part()
			solid(p, f"{node}_{side}", turned(panels[name], side), "skin", start)
		f = FACTS["canard"]
		p = out[f"canard_{side}"] = Part()
		solid(p, f"canard_{side}", turned(shape.panel(f["corners"], f["pivot"][1], 0.04, dihedral=f["dihedral"]), side), "skin", 0)
	os.makedirs(os.path.dirname(path), exist_ok=True)
	pickle.dump(out, open(path + ".new", "wb"))
	os.replace(path + ".new", path)
	return out


def assemble():
	# {node: Part}
	out = shell()
	canopy.add(out)
	cockpit.add(out)
	fins.add(out)
	wings.add(out)
	folds.add(out)
	undercarriage(out)
	stores.add(out)
	out["body"], FITTED[:] = fittings.fit(out["body"])
	for rig in FITTED:
		out.update(rig.parts)
	for side in SIDES:
		tails.boom(out["body"], SIDES[side])
		out[f"stabilator_{side}"] = tails.stabilator(SIDES[side])
		out[f"tailplane_{side}"] = tails.tailplane(SIDES[side])
		nozzle.fixed(out["body"], SIDES[side])
		out[f"nozzle_{side}"] = nozzle.nozzle(SIDES[side])
	return {name: p if hasattr(p, "shut") else mesh.simple(mesh.stitched(p, 3e-4 if name.startswith(("stabilator", "tailplane")) else 3e-5)) for name, p in out.items() if p.faces}      # the tail's ends are cut across its curve, up to 0.28 mm off its edges


def rigs():
	return [gear.nose(), gear.main("left"), gear.main("right")]


def over(s, z):
	# The skin's upper side at a place out from the body, over a main well
	half = shape.section(round(float(s), 2), True)
	return float(shape.at_side(half, min(z, float(half[:, 0].max()) - 0.002))[1][1])


def undercarriage(out):
	# The wells cut in the skin, their doors and the legs
	skin, doors, cover = wells.nose(out["body"])
	for side in SIDES.values():
		skin, more = wells.main(skin, side, over)
		doors.update(more)
	out["body"] = skin
	for name, door in doors.items():
		out[name] = door.part
	for rig in rigs():
		out.update(rig.parts)
	take(out["gear_nose_brace"], cover)
	HUNG.clear()
	HUNG.update(doors)


HUNG = {}      # the doors as assemble() left them, for joints()
FITTED = []    # and the rigs of what moves on the skin (fittings.py)


# --- joints -------------------------------------------------------------------
class Joint:
	# A node that moves: its entry in the points file (None for one that only
	# stands there), its place (measuring frame) and the node it rides on
	def __init__(self, entry, origin, parent=None):
		self.entry, self.origin, self.parent = entry, np.asarray(origin, float), parent


def engine(p, digits=5):
	# A place in the engine's axes: x forward, y up, z to starboard
	s, h, z = (float(v) for v in p)
	return [round(v, digits) + 0.0 for v in (ORIGIN - s, h, z)]


def heading(v):
	# A direction in the engine's axes, unit length
	d = np.array([-v[0], v[1], v[2]], float)
	return [round(float(x), 5) + 0.0 for x in d / np.linalg.norm(d)]


FULL = [[-math.pi, -math.pi], [math.pi, math.pi]]      # a surface turns by the angle the game gives it


def turn(axis, drive, keys=None):
	return {"motion": "rotate", "axis": heading(axis), "drive": drive, "keys": keys or FULL}


def hinge(line, sides, side, height):
	# A hinge along the wing: its middle, and its direction from port to starboard
	a, b = (np.array([float(line(z)), height(float(line(z)), z), z * SIDES[side]]) for z in sides)
	return (a + b) / 2, (b - a) * SIDES[side]


def folding(angle):
	# The panels turn once the flaps and ailerons are down
	return [[0, 0], [FACTS["layout"]["motion"]["fold"]["by"], 0], [1, angle]]


def joints():
	out, w = {}, FACTS["wing"]
	centre = lambda s, z: (float(shape.wing(s, z, 1)) + float(shape.wing(s, z, -1))) / 2
	under = lambda s, z: float(shape.wing(s, z, -1))
	below = lambda s, z: centre(s, z) - FACTS["layout"]["flap_aft"]["under"]
	fold, join = w["fold"], w["junction"]
	for side, sign in SIDES.items():
		out[f"wing_{side}"] = Joint(turn([sign, 0, 0], "fold", folding(FACTS["layout"]["fold"]["angle"])), [14.3, folds.AXIS, fold * sign])
		for name, line, sides, height, way, drive, parent, keys in (
			("flap_leading_inner", shape.SLAT, (2.045, fold), under, -1, "slat", None, None),
			("flap_leading_outer", shape.SLAT, (fold, w["notch"]), under, -1, "slat", f"wing_{side}", None),
			("flap_trailing_inner", shape.FLAP, (w["flap_root"], fold), centre, 1, f"trailing.{side}", None, None),
			("flap_trailing_outer", shape.FLAP, (fold, join), centre, 1, f"trailing.{side}", f"wing_{side}", None),
			("flap_aft_inner", shape.SPLIT, (w["flap_root"], fold), below, 1, f"trailing.{side}", f"flap_trailing_inner_{side}", FACTS["layout"]["flap_aft"]["keys"]),
			("flap_aft_outer", shape.SPLIT, (fold, join), below, 1, f"trailing.{side}", f"flap_trailing_outer_{side}", FACTS["layout"]["flap_aft"]["keys"]),
			("aileron", shape.FLAP, (join, w["tip"]), centre, 1, f"aileron.{side}", f"wing_{side}", None),
		):
			at, along = hinge(line, sides, side, height)
			out[f"{name}_{side}"] = Joint(turn(along * way, drive, keys), at, parent)
		(a, b), (c, d) = FACTS["fin"]["hinge"]
		(h0, z0), (h1, z1) = FACTS["fin"]["side"]
		at = lambda s, h: np.array([s, h, (z0 + (z1 - z0) * (h - h0) / (h1 - h0)) * sign])
		out[f"rudder_{side}"] = Joint(turn(at(a, b) - at(c, d), "rudder"), at(a, b))
		for node, f in (("canard", FACTS["canard"]), ("stabilator", FACTS["tailplane"])):
			root = f["corners"][0][1]
			lean = math.tan(math.radians(f["dihedral"]))
			out[f"{node}_{side}"] = Joint(turn([0, lean * sign, 1], f"{node}.{side}"), [f["pivot"][0], f["pivot"][1], root * sign])
		k = FACTS["tailplane"]["fold"]
		out[f"tailplane_{side}"] = Joint(turn([sign, 0, 0], "fold", folding(k["angle"])), [k["arms"][0], tails.rib(k["arms"][0], k["hinge"][0])[0] + k["hinge"][1], k["hinge"][0] * sign], f"stabilator_{side}")
	if not HUNG:
		raise RuntimeError("joints() reads the doors assemble() cuts: call it after")
	for name, door in HUNG.items():     # the frame is left handed beside the engine's, so a turn there runs the other way
		out[name] = Joint(turn(door.axis, "gear.doors", [[0, 0], [1, round(-door.angle, 5)]]), door.origin)
	for rig in rigs() + FITTED:
		for name, (motion, way, drive, keys, place, parent) in rig.joints.items():
			out[name] = Joint({"motion": motion, "axis": heading(way), "drive": drive, "keys": keys} if motion else None, place, parent)
	for side, sign in SIDES.items():
		out[f"nozzle_{side}"] = Joint({"motion": "morph", "morphs": {"closed": {"drive": "nozzle", "keys": [[0, 0], [1, 1]]}}}, [19.893, nozzle.axis(19.893), nozzle.SIDE * sign])
		out[f"rail_{12 if sign > 0 else 1}"] = Joint(None, wings.seat()[0] * [1, 1, sign], f"wing_{side}")
	for name, (at, parent) in stores.origins().items():
		out[name] = Joint(None, at, parent)
	out["canopy"] = Joint(turn([0, 0, 1], "canopy", [[0, 0], [1, FACTS["layout"]["canopy"]["angle"]]]), [*FACTS["layout"]["canopy"]["hinge"], 0])
	_, keys, at = canopy.strut()
	out["canopy_strut"] = Joint(turn([0, 0, 1], "canopy", keys), list(at))
	return out


def spread(nodes, rig, drives):
	# How far the posed parts reach: across, and up, by the frames the engine turns them in
	reach, high = 0.0, -9.0
	for name, part in nodes.items():
		if not part.faces or name.split("_")[0] in stores.KINDS:
			continue
		p, at = back(np.array(part.vertices)), name
		while at in rig:
			joint = rig[at]
			entry = joint.entry or {}
			if entry.get("motion") == "rotate" and entry["drive"] in drives:
				angle = float(np.interp(drives[entry["drive"]], *zip(*entry["keys"])))
				axis = np.array(entry["axis"]) * [-1, 1, 1]
				k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
				p = (p - joint.origin) @ (np.eye(3) + math.sin(-angle) * k + (1 - math.cos(angle)) * k @ k).T + joint.origin
			at = joint.parent
		reach, high = max(reach, float(np.abs(p[:, 2]).max())), max(high, float(p[:, 1].max()))
	return 2 * reach, high


def points(nodes, rig):
	# The places the engine needs, its axes, metres, as the F/A-18C's points file has them;
	# those that hang on the shape are measured from the built parts
	f, w = FACTS["fittings"], FACTS["wing"]
	metre = lambda v: round(float(v), 4)
	at = {name: back(np.array(part.vertices)) for name, part in nodes.items() if part.faces}
	skin = fittings.Skin(nodes["body"])
	out = {}
	h = cockpit.P["helmet"]
	out["eye"] = engine([h[0] - 0.075, h[1] - 0.03, 0])      # behind the visor
	out["seat"] = engine([5.208, 0.415, 0])
	# the gun's muzzle: the middle of its bore's mouth as drawn, since the skin is cut open for the trough there
	body = nodes["body"]
	bore = at["body"][sorted({i for face, island in zip(body.faces, body.islands) if str(island).startswith("gun.bore") for i in face})]
	out["gun"] = {"muzzle": engine(bore[bore[:, 0] < bore[:, 0].min() + 0.03].mean(0)), "direction": heading([-1, 0, 0])}
	out["nozzles"] = {side: {"exit": engine([nozzle.F["lip"][0][0], nozzle.axis(20.45), 1.257 * sign]), "radius": nozzle.F["lip"][0][1]} for side, sign in SIDES.items()}
	# each wheel as the jet stands: its axle there, its oleo's drive then (static) and fully in (full)
	n, m = gear.NOSE, gear.MAIN
	along = (n["foot"] - n["top"]) / np.linalg.norm(n["foot"] - n["top"])
	stands = {"nose": (n["axle"] - along * n["static"], n), **{side: ((m["axle"] + gear.UP * m["static"]) * [1, 1, sign], m) for side, sign in SIDES.items()}}
	out["gear"] = {leg: {"axle": engine(axle), "radius": metre(d["radius"]), "static": d["static"], "full": d["travel"]} for leg, (axle, d) in stands.items()}
	out["ground"] = metre(stands["right"][0][1] - m["radius"])
	hook = f["hook"]
	claw = at["hook"][at["hook"][:, 0] > at["hook"][:, 0].max() - 0.10]
	out["hook"] = {"pivot": engine([*hook["pivot"], 0]), "point": engine([claw[:, 0].mean(), claw[:, 1].min(), 0]), "length": metre(at["hook"][:, 0].max() - hook["pivot"][0])}
	# the launch bar's tip raised and in the shuttle, the holdback's ends, and the nose oleo's drive on the catapult
	knee = gear.linked(n["link"][0], n["link"][1] - along * n["static"], *n["link"][2:], np.array([1.0, 0, 0]))
	out["launch"] = {"bar": {"pivot": engine(n["bar"]), "raised": engine(n["tip"]), "seated": engine(gear.seated())}, "holdback": {"knee": engine(knee), "foot": engine(gear.held()[1])}, "loaded": n["loaded"]}
	out["probe"] = engine(at["probe"][at["probe"][:, 0].argmin()])
	# what the airframe rests on with its gear up: the lowest skin near four stations, then each wingtip rail's lowest point
	low = lambda s: float(at["body"][np.abs(at["body"][:, 0] - s) < 0.3][:, 1].min())
	tips = {side: at[f"wing_{side}"][np.abs(at[f"wing_{side}"][:, 2]) > 7.46] for side in SIDES}
	out["belly"] = [engine([s, low(s), 0]) for s in (4.0, 9.5, 14.0, 17.5)] + [engine(p[p[:, 1].argmin()]) for p in tips.values()]
	out["vapour"] = vapour(at, skin)
	rail = FACTS["rail"]
	out["wingtips"] = {side: engine([(rail["nose"][0] + rail["tail"][0]) / 2, (rail["nose"][1] + rail["tail"][1]) / 2, rail["middle"][1][1] * sign]) for side, sign in SIDES.items()}
	brake = np.array(f["speedbrake"]["outline"])
	out["speedbrake"] = {"hinge": engine([*f["speedbrake"]["hinge"], 0]), "area": round(float(2 * ((brake[1:, 1] + brake[:-1, 1]) / 2 * np.diff(brake[:, 0])).sum()), 3)}
	out["hardpoints"] = stores.points(engine, heading)
	out["stores"] = sorted(name for name in nodes if name.split("_")[0] in stores.KINDS)
	across, _ = spread(nodes, rig, {})
	folded, high = spread(nodes, rig, {"fold": 1.0})
	out["spans"] = {"spread": metre(across), "folded": metre(folded), "tailplane": metre(2 * np.abs(at["tailplane_right"][:, 2]).max()), "height": metre(high - out["ground"])}
	out["lights"] = lights(skin)
	out["vitals"] = vitals(stands)
	out["sheds"] = {side: f"wing_{side}" for side in SIDES}       # what comes away with a torn wing, and the flight core's strips of it: the first, and how many (j15t.go)
	out["strips"] = {"left": [8, 4], "right": [25, 4]}
	out["landmarks"] = {name: {**mark, "at": mark["at"]} for name, mark in landmarks().items()}
	return out


def vitals(stands):
	# What a round can hit inside, as the server takes it: capsules by the engine slot, tank or leg each belongs to
	v, m = FACTS["vitals"], gear.MAIN
	volume = lambda c, index=0, sign=1: {"a": engine(np.array(c[0]) * [1, 1, sign]), "b": engine(np.array(c[1]) * [1, 1, sign]), "radius": c[2], "index": index}
	both = lambda c: [-1, 1] if max(abs(c[0][2]), abs(c[1][2])) and c[0][2] * c[1][2] >= 0 else [1]      # one on the middle line or across it stands alone
	hinge, axle = gear.stowing()[0], stands["right"][0]
	legs = [[gear.NOSE["pivot"], stands["nose"][0], v["legs"]["nose"]], [hinge, [axle[0], axle[1], (hinge[2] + axle[2]) / 2], v["legs"]["main"]]]
	return {
		"engines": [volume(c, slot, sign) for c in v["engines"] for slot, sign in ((0, -1), (1, 1))],
		"tanks": [volume(c, tank, sign) for tank, c in v["tanks"] for sign in both(c)],
		"legs": [volume(legs[0]), volume(legs[1], 1, -1), volume(legs[1], 2)],
		"belts": [volume(c) for c in v["belts"]],
	}


def vapour(at, skin):
	# Where the vortices leave the starboard side, and what the vapour lies on: the canopy at ten stations from its tail
	# to the windscreen's foot ([x, top, half width, foot]), the body's middle height at the wing root, and the wing's
	# upper surface at six spans ([z, leading edge's x, trailing edge's, highest point])
	w = FACTS["wing"]
	edge = float(shape.STRAKE(9.6))
	fore = at["body"][(at["body"][:, 0] > 3.585) & (at["body"][:, 0] < 4.9)]
	glass = np.concatenate([at["canopy"], fore[fore[:, 1] > shape.TOP(fore[:, 0]) + 0.02]])
	front, tail = 3.62, 7.55
	step, rows = (tail - front) / 9, []
	for k in range(10):
		s = tail - step * k
		near = glass[np.abs(glass[:, 0] - s) <= step / 2]
		rows.append([round(ORIGIN - s, 5), *(round(float(v), 5) for v in (near[:, 1].max(), np.abs(near[:, 2]).max(), near[:, 1].min()))])
	root = float(shape.TRAILING(w["root"]))
	ring = at["body"][(np.abs(at["body"][:, 0] - root) < 0.3) & (np.abs(at["body"][:, 2]) < 1.9)]      # between the fins
	spans = []
	for z in np.linspace(w["root"], w["tip"] - 0.05, 6):
		lead, trail = float(shape.LEADING(z)), float(shape.TRAILING(z))
		spans.append([round(float(z), 5), round(ORIGIN - lead, 5), round(ORIGIN - trail, 5), round(float(shape.wing(np.linspace(lead, trail, 41), z, 1).max()), 5)])
	corner = lambda s, z: engine([s, float(shape.wing(s, z, 1)), z])
	return {"lex": engine([9.6, skin.down(9.6, edge - 0.05)[0][1] + 0.05, edge - 0.05]), "root": corner(root, w["root"]), "flap": corner(float(shape.TRAILING(w["junction"])), w["junction"]),
		"tip": corner(float(shape.TRAILING(w["tip"])), w["tip"]), "canopy": rows, "axis": round(float((ring[:, 1].max() + ring[:, 1].min()) / 2), 5), "wing": spans}


def lights(skin):
	# The lamps by day's fittings and as 1518-night-lights and video-night-lights show them lit: the tips', a strip each
	# side of the nose and on each fin's outer face, and the white one behind each fin
	f, rail, out = FACTS["fittings"], FACTS["rail"], {}
	lamp = lambda name, at, colour, kind, node=None: out.__setitem__(name, {"position": engine(at), "colour": colour, "kind": kind, **({"node": node} if node else {})})
	for side, sign in SIDES.items():
		lamp(f"position_fold_{side}", [*rail["lamp"], (rail["middle"][1][1] + rail["half"] + 0.03) * sign], "green" if sign > 0 else "red", "position", f"wing_{side}")
		s, h = (3.713, 0.262) if sign > 0 else (3.701, 0.204)      # marks.json's strips
		z = float(skin.inward(s, h)[0][2])
		lamp(f"formation_nose_{side}", [s, h, (z + 0.01) * sign], "green", "formation")
		(h0, z0), (h1, z1) = FACTS["fin"]["side"]
		lamp(f"formation_fin_{side}", [17.265, 1.6, (z0 + (z1 - z0) * (1.6 - h0) / (h1 - h0) + 0.07) * sign], "green", "formation")
		t = f["fin"]["lamp"]
		lamp(f"position_tail_{side}", [t["aft"] + 0.02, t["height"], (z0 + (z1 - z0) * (t["height"] - h0) / (h1 - h0) + 0.06) * sign], "white", "position")
	s, z = f["belly"]["lamp"]
	lamp("strobe_below", [s, float(skin.up(s, z)[0][1]) - 0.03, z], "white", "strobe")
	lamp("strobe_above", [f["spine"]["lamp"][0], float(skin.down(f["spine"]["lamp"][0], 0)[0][1]) + 0.05, 0], "white", "strobe")
	lamp("landing", [7.90, -0.90, 0], "white", "landing", "gear_nose_strut")
	lamp("approach", gear.NOSE["top"] + [-0.10, -1.17 - gear.NOSE["top"][1], -0.155], "amber", "approach", "gear_nose_strut")
	return out


def landmarks():
	# Corners of the built shape at rest, each with the node it rides on, for the photo match
	out = {}

	def mark(name, at, node="body"):
		out[name] = {"at": engine(at), "node": node}

	mark("radome_tip", [0, -0.535, 0])
	mark("sting_tip", [21.89, float(shape.MIDDLE(21.89)), 0])
	f = FACTS["fin"]
	for side, sign in SIDES.items():
		mark(f"fin_tip_leading_{side}", [*f["leading"][-1], f["side"][1][1] * sign])
		mark(f"fin_tip_trailing_{side}", [*f["trailing"][-1], f["side"][1][1] * sign])
		for node, name, g in (("canard", "canard", FACTS["canard"]), ("tailplane", "stabilator", FACTS["tailplane"])):
			root, tips = g["corners"][0][1], g["corners"][1:3]
			for (s, z), edge in zip(tips, ("leading", "trailing")):
				mark(f"{name}_tip_{edge}_{side}", [s, g["pivot"][1] + (z - root) * math.tan(math.radians(g["dihedral"])), z * sign], f"{node}_{side}")
	return out
