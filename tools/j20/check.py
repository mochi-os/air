# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built J-20 against its facts: the exported triangles, posed by the joints its points file names and looked at
# from all round, never the numbers the build was given; or, with no model named, the parts as they are assembled, before
# Blender joins them. And holds every guess in the facts to the ledger here. Metres.
#
# usage: python3 check.py [MODEL.glb MODEL.json] [--only GROUP,...] [--views N] [--pose NAME]
import json
import math
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
import look  # noqa: E402
import points  # noqa: E402
import stores  # noqa: E402

FACTS = json.load(open(os.path.join(HERE, "facts.json")))
ORIGIN = 12.4      # the engine's origin aft of the nose

# What the facts guess, by entry: every one whose source is a guess or whose note says some of it is
GUESSES = {
	"bays.pocket": "the side bay's inside, by what the missile, its rail and its arms need",
	"bays.rail": "how the missile is held, the arms' and ribs' form, and how the rail and the plates turn on the way out",
	"bays.room": "the main bay's roof, walls and lines, over the missiles the photo shows",
	"bays.side": "how the door is ribbed inside",
	"body": "how round the intake lips' lower corner is",
	"body.reach": "how the rounding of the cowl's lower corner is measured where the hull's lower corner runs in",
	"burner": "the flame holder's sizes",
	"canopy.bow": "its depth, and its lip's",
	"canopy.lining": "the channel's depth, where its ribs stand, the band's shelf, the aft seal's height, and what the photo hides of its fittings",
	"cockpit": "the tub under its ledge and the gutter in it, the deck behind the seat, how far the seat rides, and where the hands lie",
	"cockpit.hood": "its front and the flank's fore half below what the skin hides, and how far the front bows",
	"duct": "the passage past the covers, and where the engine's face stands",
	"fairings.pod": "how deep its two windows are set",
	"fittings": "the small fittings' depths, and the probe's three stages",
	"gear.main": "the oleo's travel, and what the leg hides of its links",
	"gear.main.brace": "its lock",
	"gear.main.jack": "where its root is",
	"gear.main.stow": "its turn's share",
	"gear.nose": "its pivot's height and its stow",
	"interior": "the cockpit's panels, their controls and lettering, the stick, throttles, pedals, floor and harness, by the J-35's and a makers' simulator",
	"layout.crew": "the pilot's hip",
	"layout.motion": "how long each mechanism takes",
	"layout.strobes": "where the collision lights are",
	"layout.travel": "how far the surfaces turn",
	"nacelle.tooth": "how thick the underside's pointed end is",
	"nozzle": "the inner petals and the throat",
	"parachute": "how the cloth curves, where the rope and straps end, how thick they are, the bags behind and how it fills",
	"paint.sheen": "how much of the skin's paint is metal",
	"stores": "the racks and rails, the pylons' fore edges and thickness, and the inner ones' edges",
	"wells.leg": "how thick the door is, and its ribs",
	"wells.nose": "the bay's depth",
	"wells.slot": "its aft end",
	"wells.tray": "the main wells' insides",
	"wells.wheel": "the crank that works it",
	"vitals": "where the fuel lies: in the room the built jet has free; and what a torn wing weighs",
	"wells.wheel.lining": "the bowl's depth",
	"wing": "the aerofoil",
	"wing.bend": "how far it bends",
	"wing.break": "where a wing that is shot through parts",
}
# Measured points the skin leaves by more than SLACK, each with the reason it is left so
SLACK = 0.05
KNOWN = {
	"nozzle_middle": "the middle of the nozzle's exit, in the air",
	"wing_tip_aft": "the tip's rear corner, which every photo's outline puts lower (wing.note)",
}
PAIRS = ("canard", "wing_outer", "flap_leading_outer", "flap_leading", "flap_trailing", "aileron", "fin", "nozzle", "gear_*_wheel", "gear_*_strut", "bay_main_door", "bay_main_leaf", "bay_*_door", "bay_*_rail")
UNLIKE = {"bay_main_leaf": (0.045, "one leaf's hooks reach over to the other's catches")}      # pairs that differ by design, and how far
RIPPLES = (("the back", True, 6.75, 17.2, (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.75, 0.9, 1.05)), ("the belly's middle", False, 3.0, 17.0, (0.05, 0.2, 0.35)), ("the belly's sides", False, 7.0, 11.8, (0.5, 0.65, 0.8, 0.95, 1.1, 1.3)), ("the engines' underside", False, 14.4, 17.0, (0.5, 0.65, 0.8, 0.95, 1.1, 1.3)))      # what, its top, from and to, how far out
GEAR = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
STANDING = GEAR | {f"oleo.{leg}": FACTS["gear"]["nose" if leg == "nose" else "main"]["static"] for leg in ("nose", "left", "right")}
BAYS = {"bay.main": 1.0, "bay.left.door": 1.0, "bay.right.door": 1.0, "bay.left.rail": 1.0, "bay.right.rail": 1.0}
SURFACES = {"canard.left": 0.4, "canard.right": -1.2, "slat": 0.52, "trailing.left": 0.6, "trailing.right": -0.3, "aileron.left": -0.4, "aileron.right": 0.4, "rudder.left": 0.4, "rudder.right": -0.4}
POSES = {"at rest": {}, "standing": STANDING, "gear half way": {"gear.nose": 0.5, "gear.main": 0.5, "gear.doors": 1.0}, "open": GEAR | BAYS | {"canopy": 1.0, "probe": 1.0, "parachute": 1.0}, "surfaces": SURFACES}
INSIDE = ("gear_", "bay_left_arms", "bay_right_arms", "bay_left_rail", "bay_right_rail", "bay_main_rod")      # what the shut doors hide
OUTSIDE = ("skin", "edge", "seal")      # the finishes a door wears outside
HUNG = ("pylon_", "tank_", "rack_", "rail_")      # shown only when carried
CLEAR = ("glass",)
ROUND = [(azimuth, elevation) for elevation in (-28, 20, -65, 0, 65) for azimuth in range(25, 385, 45)]
TEXEL, PROCESSES, SCENES = 0.014, 3, {}
# How deep pieces may stand in one another as each mechanism runs, metres (clear.py names every pair): what is hidden, judged by eye and recorded
DEEP = {"main": 0.004, "door": 0.004, "rail": 0.004, "shut": 0.004, "nose": 0.008, "doors": 0.008, "leg": 0.020, "probe": 0.004, "parachute": 0.004, "canopy": 0.002, "hung": 0.002,
	"canard": 0.004, "fin": 0.004, "slat": 0.004, "trailing": 0.004, "aileron": 0.004}
# What brushes past in passing and no swing tried avoids (plan, Known misses): a tail fin's tip past the side door's edge, and past a cover plate at its hinge
BRUSH = {"rail": (("_rail/fin.", "_door/", 0.032), ("_rail/fin.", "_plates/", 0.025)),
	# as each begins to open: a corner of the probe's door past its well's rim, the canopy's frame past the sill at either apex
	"probe": (("probe_door/", "body/probe.lip", 0.012),),
	# the brace's lock folds through its own frame's bar as the leg swings; the leg door's latch leaves the wheel door in the first
	# hundredth; the tyre's shoulder passes the well's aft edge a quarter of the way up
	"leg": (("_brace_upper/frame", "_lock_upper/", 0.036), ("_leg_door/latch.", "_wheel_door/", 0.036), ("_wheel/tyre", "body/cowl_right", 0.025)),
	# a surface's nose and ends turn inside the cove and the fairing's fixed half that hide them
	"canard": (("canard_right/", "body/cowl_right", 0.185),),
	# the fin's foot rests in the boom's fairing: by height it sinks 16 mm at most, and 30 mm at its rear corner hard over
	"fin": (("fin_right/", "body/boom_right", 0.065),),
	"slat": (("flap_leading_right/", "body/wing_right", 0.048), ("flap_leading_outer_right/", "wing_outer_right/wing_right", 0.048), ("flap_leading_outer_right/", "/break_right", 0.019), ("flap_leading_outer_right/", "body/wing_right", 0.018)),
	"aileron": (("aileron_right/", "wing_outer_right/canoe_outer", 0.080), ("aileron_right/canoe_outer_aft_right", "wing_outer_right/wing_right", 0.082), ("aileron_right/aileron_right", "wing_outer_right/wing_right", 0.013)),
	"trailing": (("flap_trailing_right/", "body/canoe_inner", 0.121), ("flap_trailing_right/", "body/cove_right", 0.084), ("flap_trailing_right/", "body/cowl_right", 0.058), ("flap_trailing_right/canoe_inner_aft_right", "body/wing_right", 0.074), ("flap_trailing_right/", "wing_outer_right/wing_right", 0.013))}


# --- the model, assembled or exported ------------------------------------------------------------
class Assembled:
	# The parts straight from the scripts
	def __init__(self):
		self.nodes, self.rig = look.built()
		self.joints = {name: joint.entry for name, joint in self.rig.items() if joint.entry}

	def split(self, drives, hung=False):
		for name, part in self.nodes.items():
			if part.faces and name.startswith(HUNG) == hung:
				corner, _ = look.soup({name: part}, self.rig, drives | {"pylon": 1, "tank": 1, "rack": 1, "rail": 1})
				yield corner, name, [finish for face, finish in zip(part.faces, part.finishes) for _ in range(len(face) - 2)]

	def carrier(self, name):
		return self.rig[name].parent if name in self.rig else None


class Exported:
	# What the build wrote
	def __init__(self, path, document):
		import model as verify
		self.path, self.verify, self.model, self.document = path, verify, verify.Model(path), json.load(open(document))
		self.joints = self.document["joints"]
		self.names = sorted({m for mesh in self.model.meshes for _, m in mesh})

	def split(self, drives, hung=False):
		posed = self.verify.pose(self.verify.joints(self.document), drives | {"stores": float(hung)})
		for finish in self.names:
			for name, corner in self.model.parts(posed, materials=[finish]).items():
				if len(corner) and name.startswith(HUNG) == hung:
					yield np.stack([ORIGIN - corner[..., 0], corner[..., 1], corner[..., 2]], -1), name, [finish] * len(corner)

	def carrier(self, name):
		above = next((n["parent"] for n in self.model.nodes if n["name"] == name), None)
		return None if above is None else self.model.nodes[above]["name"]


def together(made, drives, glass=True):
	# Every triangle, with its node's and its finish's name
	corner, node, finish = [], [], []
	for c, name, wears in made.split(drives):
		keep = np.array([glass or not w.startswith(CLEAR) for w in wears])
		corner.append(c[keep])
		node += [name] * int(keep.sum())
		finish += [w for w, k in zip(wears, keep) if k]
	return np.concatenate(corner), np.array(node), np.array(finish)


def nodes(made, drives, hung=False):
	out = {}
	for corner, name, _ in made.split(drives, hung):
		out.setdefault(name, []).append(corner)
	return {name: np.concatenate(pieces) for name, pieces in out.items()}


# --- the facts -----------------------------------------------------------------------------------
def guessed(entry, path=""):
	if not isinstance(entry, dict):
		return set()
	own = {path} if path and any("guess" in str(entry.get(k, "")).lower() for k in ("note", "about", "source")) else set()
	return own.union(*(guessed(v, f"{path}.{k}" if path else k) for k, v in entry.items() if k != "value"))


def ledger(_):
	found, twice = guessed(FACTS) | guessed({"interior": json.load(open(os.path.join(HERE, "interior.json")))}), []

	def once(pairs):
		names = [k for k, _ in pairs]
		twice.extend(k for k in set(names) if names.count(k) > 1)
		return dict(pairs)
	for name in ("facts.json", "interior.json", "points.json", "references.json"):
		json.load(open(os.path.join(HERE, name)), object_pairs_hook=once)
	for path in sorted(found ^ set(GUESSES)):
		print(f"  {path}: {'a guess not in the ledger' if path in found else 'in the ledger, no guess in the facts'}")
	return [("guesses and ledger apart", 0, len(found ^ set(GUESSES)), 0), (f"keys given twice {sorted(set(twice))}", 0, len(twice), 0)]


# --- sizes and places ----------------------------------------------------------------------------
def off(points, tris):
	# How far each point lies from the nearest of the triangles
	low, high, out = tris.min(1), tris.max(1), []
	for p in points:
		gap = np.linalg.norm(np.maximum(np.maximum(low - p, p - high), 0), axis=1)
		some = tris[np.argpartition(gap, min(4000, len(gap) - 1))[:4000]]
		a, ab, ac = some[:, 0], some[:, 1] - some[:, 0], some[:, 2] - some[:, 0]
		ap = p - a
		d1, d2, bb, cc, bc = (ab * ap).sum(1), (ac * ap).sum(1), (ab * ab).sum(1), (ac * ac).sum(1), (ab * ac).sum(1)
		double = np.maximum(bb * cc - bc * bc, 1e-18)
		v, w = (cc * d1 - bc * d2) / double, (bb * d2 - bc * d1) / double
		best = np.where((v >= 0) & (w >= 0) & (v + w <= 1), np.linalg.norm(ap - ab * v[:, None] - ac * w[:, None], axis=1), np.inf)
		for q, r in ((some[:, 0], some[:, 1]), (some[:, 1], some[:, 2]), (some[:, 2], some[:, 0])):
			t = np.clip(((p - q) * (r - q)).sum(1) / np.maximum(((r - q) ** 2).sum(1), 1e-18), 0, 1)
			best = np.minimum(best, np.linalg.norm(p - q - (r - q) * t[:, None], axis=1))
		out.append(best.min())
	return np.array(out)


def shape(made):
	# The cited sizes, and the points the photos fix against the built surfaces, whichever part each is on
	parts, stand = nodes(made, {}), nodes(made, STANDING)
	every, standing = np.concatenate(list(parts.values())), np.concatenate(list(stand.values()))
	overall = FACTS["overall"]
	ground = min(float(p[..., 1].min()) for n, p in stand.items() if n.endswith("_wheel") and "nose" not in n)
	rows = [("length", overall["length"]["value"], float(np.ptp(every[..., 0])), 0.05), ("span", overall["span"]["value"], float(np.ptp(every[..., 2])), 0.03), ("height, standing", overall["height"]["value"], float(standing[..., 1].max()) - ground, 0.12)]
	points = json.load(open(os.path.join(HERE, "points.json")))["fixed"]
	miss = dict(zip(points, off(np.abs(np.array(list(points.values()), float)) * [1, 0, 1] + np.array(list(points.values()), float) * [0, 1, 0], every)))
	far = {n: float(m) for n, m in miss.items() if m > SLACK}
	for n, m in sorted(far.items(), key=lambda kv: -kv[1]):
		print(f"  {n} {points[n]}: {m * 1000:.0f} mm off the skin{': ' + KNOWN[n] if n in KNOWN else ''}")
	return rows + [("photos' points off the skin, median", 0, float(np.median(list(miss.values()))), 0.015), ("photos' points off the skin, unexplained", 0, len(set(far) - set(KNOWN)), 0), ("known misses that are none", 0, len(set(KNOWN) - set(far)), 0)]


def slope(corner, out, top, low, high):
	# The skin's height every centimetre along a line fore and aft at a distance out: its top or its underside, a gap where it has none
	corner = corner[(corner[..., 2].min(1) < out) & (corner[..., 2].max(1) > out)]
	turned = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
	corner = corner[turned[:, 1] * (-1 if top else 1) > 0.3 * np.linalg.norm(turned, axis=1)]      # the frame mirrors the build's: a face's own side is behind its corners' turn
	apart = corner[..., 2] - out
	ends = np.full((len(corner), 3, 2), np.nan)
	for i in range(3):
		j = (i + 1) % 3
		crossed = apart[:, i] * apart[:, j] < 0
		share = apart[crossed, i] / (apart[crossed, i] - apart[crossed, j])
		ends[crossed, i] = corner[crossed, i, :2] + (corner[crossed, j, :2] - corner[crossed, i, :2]) * share[:, None]
	count, sign = round((high - low) * 100) + 1, 1 if top else -1
	height = np.full(count, -np.inf)
	for three in ends:
		(p, q) = sorted(three[~np.isnan(three[:, 0])].tolist())[:2] if (~np.isnan(three[:, 0])).sum() == 2 else ((0, 0), (0, 0))
		first, last = max(math.ceil((p[0] - low) * 100), 0), min(math.floor((q[0] - low) * 100), count - 1)
		if last >= first and q[0] > p[0]:
			at = low + np.arange(first, last + 1) / 100
			height[first : last + 1] = np.maximum(height[first : last + 1], sign * (p[1] + (q[1] - p[1]) * (at - p[0]) / (q[0] - p[0])))
	return np.where(np.isinf(height), np.nan, sign * height)


def ripples(made):
	# How far the skin leaves a smooth curve through the 0.4 m round each place, along lines fore and aft: a wave too low for a
	# photo to show or a crease to turn, but not for the light on it. Between the features that turn it by design: the back beside
	# its doors, the belly with them shut
	corner, node, finish = together(made, {})
	outer = np.isin(finish, ("skin", "edge"))
	own = {True: corner[outer & (node == "body")], False: corner[outer & np.array([n == "body" or "_door" in n or "_leaf" in n for n in node])]}
	x = np.arange(-20, 21) / 20
	middle = np.linalg.pinv(np.stack([x**k for k in range(4)], 1))[0]
	edge = np.array([p[:2] for p in FACTS["body"]["shared"]["bilge"]["at"] if 6.4 < p[0] < 7.73])      # the hull's lower corner, which runs in to the middle as its tail ends: a crease the photos show, held by `shape`
	rows = []      # the belly's middle a little further: that corner's tail turns half a millimetre in a centimetre where it runs out at the bay doors' seam
	for what, top, low, high, outs in RIPPLES:
		worst, seen = 0.0, 0
		for out in outs:
			for side in (-1, 1):
				height = slope(own[top], out * side, top, low, high)
				left = np.abs(height[20:-20] - np.lib.stride_tricks.sliding_window_view(height, 41) @ middle)
				if not top and out <= edge[:, 1].max():
					left[np.abs(low + 0.01 * (np.arange(len(left)) + 20) - np.interp(-out, -edge[:, 1], edge[:, 0])) < 0.21] = np.nan
				seen += int(np.isfinite(left).sum())
				worst = max(worst, float(np.nanmax(left)) if np.isfinite(left).any() else 0.0)
		rows += [(f"{what}: how far it ripples", 0, worst, 0.001 if what == "the belly's middle" else 0.0008), (f"{what}: the share of it measured", 1, seen / (len(outs) * 2 * ((high - low) * 100 - 39)), 0.45)]
	return rows


def mouth(made):
	# The intakes' side lips: one straight line from the upper edge to the lower corner in every photo that sees one, which
	# no outline against the sky shows. Read as the foremost of the skin that faces out, height by height
	corner, node, finish = together(made, {})
	own = corner[(node == "body") & np.isin(finish, ("skin", "edge", "paint"))]
	normal = np.cross(own[:, 1] - own[:, 0], own[:, 2] - own[:, 0])
	own = own[(normal[:, 2] * own[:, :, 2].mean(1) > 0.3 * np.linalg.norm(normal, axis=1) * np.abs(own[:, :, 2].mean(1))) & (own[..., 0].min(1) < 6.6) & (own[..., 0].max(1) > 5.5)]
	rows, heights = [], np.linspace(-0.55, 0.15, 57)
	for word, side in (("left", -1), ("right", 1)):
		half, lip = own[own[:, :, 2].mean(1) * side > 1.0], []
		for up in heights:
			d = half[..., 1] - up
			ends = [(half[:, i], half[:, j], d[:, i], d[:, j]) for i, j in ((0, 1), (1, 2), (2, 0))]
			on = np.concatenate([(a + (b - a) * (p / np.where(p == q, 1, p - q))[:, None])[p * q < 0] for a, b, p, q in ends])
			if len(on):
				lip.append(on[on[:, 0].argmin()])
		lip = np.array(lip).reshape(-1, 3)
		if len(lip) < 3:
			return []
		off = lip - lip.mean(0)
		off -= np.outer(off @ np.linalg.svd(off)[2][0], np.linalg.svd(off)[2][0])
		rows += [(f"the {word} intake's side lip off a straight line", 0, float(np.linalg.norm(off, axis=1).max()), 0.008), (f"the {word} lip's heights measured", len(heights), len(lip), 0)]
	return rows


def pairs(made):
	# Each side's part the other's image, its corners on the other's faces: cut from the skin, a pair can be split differently
	parts, rows = nodes(made, {}), []
	for name in PAIRS:
		a, b = (parts[name.replace("*", s) if "*" in name else f"{name}_{s}"] for s in ("left", "right"))
		corners = lambda p: np.unique(np.round(p.reshape(-1, 3), 5), axis=0)
		gaps = np.concatenate([off(c[:: max(len(c) // 500, 1)] * [1, 1, -1], q) for c, q in ((corners(a), b), (corners(b), a))])
		rows += [(f"{name}: its pair mirrored, median", 0, float(np.median(gaps)), 0.0005), (f"{name}: its pair mirrored", 0, float(gaps.max()), UNLIKE.get(name, (0.002,))[0])]
	return rows


def legs(made):
	# The wheels where the photos have them, standing, each within its own point's spread, and the ground under them: the
	# tyres stand flattened, by no more of their section than a loaded one gives
	points, rows = json.load(open(os.path.join(HERE, "points.json")))["moving"]["static"], []
	parts, gear = nodes(made, STANDING), FACTS["gear"]
	middle = lambda n: (parts[n].reshape(-1, 3).min(0) + parts[n].reshape(-1, 3).max(0)) / 2
	for node, key in (("gear_nose_wheel", "nose"), ("gear_left_wheel", "main"), ("gear_right_wheel", "main")):
		f, at, axle, ground = gear[key], middle(node), points[f"axle_{key}"], points[f"ground_{key}"]
		rows += [(f"{node}: {name}", axle["at"][k], at[k], max(0.03, axle["spread"][k])) for k, name in ((0, "station"), (1, "height"))]
		rows.append((f"{node}: out", f["track"], abs(at[2]), 0.02))
		rows += [(f"{node}: the ground under it", ground["at"][1], float(at[1] - f["loaded"]), max(0.015, ground["spread"][1])), (f"{node}: how much of its tyre's section is pressed in", 0.2, (f["radius"] - f["loaded"]) / (f["radius"] - f["rim"]), 0.16)]
	return rows


def hung(made):
	# What hangs under the wing: where the photos have it, and how much a tank holds
	parts, s, rows = nodes(made, {}, True), FACTS["stores"], []
	for number, side, which in stores.stations():
		tank, f = parts[f"tank_{number}"], s[which]
		body = tank[(np.abs(tank[..., 2] - f["out"] * side) < 0.42).all(1)]
		rows += [(f"tank_{number}: its nose", f["nose"], float(tank[..., 0].min()), 0.01), (f"tank_{number}: its middle, out", f["out"] * side, float((body[..., 2].min() + body[..., 2].max()) / 2), 0.01)]
		rows.append((f"pylon_{number}: how far its head stands short of the wing", 0.0, max(stores.under(sum(f["head"]) / 2, f["out"]) - float(parts[f"pylon_{number}"][..., 1].max()), 0.0), 0.001))
	clean = nodes(made, {})
	wing = np.concatenate([clean[f"{name}_right"] for name in ("wing_outer", "flap_trailing", "aileron")] + [clean["body"]])
	for which in ("inner", "outer"):
		front, aft = (np.array(FACTS["fairings"]["flap"][which][k]) for k in ("front", "aft"))
		for end, t, way in (("front", 0, -1), ("aft end", 1, 1)):
			low = [min(h for h in heights(np.array([front[0] + (aft[0] - front[0]) * u, 0, front[1] + (aft[1] - front[1]) * u]), wing) if abs(h) < 0.25) for u in (t + way * 0.012, t - way * 0.012)]
			rows.append((f"the {which} fairing over a flap's actuator: how far its {end} hangs under the skin", 0, max(low[0] - low[1], 0.0), 0.02))
	a = parts["tank_10"]
	rows.append(("a tank's volume, cubic metres", 2.265, abs(float(np.einsum("ij,ij->i", a[:, 0], np.cross(a[:, 1], a[:, 2])).sum() / 6)), 0.02))
	return rows


def damage(made):
	# What a round can hit inside (points.vitals): an engine within the skin, a tank clear of all that is drawn there but
	# itself; and what a torn wing takes with it: all that stands past where it parts, and nothing else
	parts, told, rows = nodes(made, {}), points.vitals(), []
	corner, _, finish = together(made, {}, False)
	skin = corner[np.isin(finish, ("skin", "edge", "radome", "frame", "aerial"))]
	for kind, slack in (("engines", 0.05), ("tanks", 0.001)):
		for k, one in enumerate(told[kind]):
			a, b = (np.array([ORIGIN - p[0], p[1], p[2]]) for p in one["ends"])
			line = a + (b - a) * np.linspace(0, 1, 13)[:, None]
			gap = off(line, skin if kind == "engines" else corner).min()
			rows.append((f"{kind} {k}: how far it stands out of its room", 0, max(one["radius"] - float(gap), 0.0), slack))
			rows.append((f"{kind} {k}: its places with skin over and under them", len(line), sum(over(p + [0, 0, 0.03], skin) for p in line), 0))      # beside the middle, where two doors meet
	at = FACTS["wing"]["break"]["at"]
	for side in ("left", "right"):
		for name, corner in parts.items():
			out, above = corner[..., 2] * (-1 if side == "left" else 1), name
			while made.carrier(above) and above != f"wing_outer_{side}":
				above = made.carrier(above)
			if above == f"wing_outer_{side}":
				rows.append((f"torn: how far {name} reaches inboard of the tear", 0, max(at - float(out.min()), 0.0), 0.001))
			else:
				rows.append((f"torn: how far {name} reaches past the {side} tear", 0, max(float(out.max()) - at, 0.0), 0.02))
	return [r for r in rows if r[2] or not r[0].startswith("torn")] + [("torn: nodes that go", 6, sum(r[0].endswith("inboard of the tear") for r in rows), 0)]


def heights(p, tris):
	# How high each face stands that lies over or under a place
	a, b, c = (tris[:, k][:, [0, 2]] for k in range(3))
	q, turn = p[[0, 2]], lambda u, v: (v[:, 0] - u[:, 0]) * (q[1] - u[:, 1]) - (v[:, 1] - u[:, 1]) * (q[0] - u[:, 0])
	one, two, three = turn(a, b), turn(b, c), turn(c, a)
	hit = tris[((one >= 0) & (two >= 0) & (three >= 0) | (one <= 0) & (two <= 0) & (three <= 0)) & (np.abs(one + two + three) > 1e-12)]
	n = np.cross(hit[:, 1] - hit[:, 0], hit[:, 2] - hit[:, 0])
	return hit[:, 0, 1] - (n[:, 0] * (p[0] - hit[:, 0, 0]) + n[:, 2] * (p[2] - hit[:, 0, 2])) / n[:, 1]


def over(p, tris):
	# Whether a level face stands somewhere over a place and another under it
	level = heights(p, tris)
	return bool((level > p[1]).any() and (level < p[1]).any())


def seal(made):
	# The shut lid's seal all along the ledge it lies on: just over it, never in it
	import lid
	parts, line = nodes(made, {}), lid.lines()["seal"][1:-1:3]
	above, below = (parts[n][np.abs(parts[n][..., 2]).min(1) < 0.8] for n in ("cockpit_canopy", "cockpit"))
	gaps = []
	for p in np.concatenate([line, line * [1, 1, -1]]):
		up, low = heights(p, above), heights(p, below)
		up, low = up[np.abs(up - p[1]) < 0.02], low[np.abs(low - p[1]) < 0.06]
		gaps.append(up.min() - low.max() if len(up) and len(low) else 1.0)
	return [("the seal over its ledge, the widest", 0.0035, float(max(gaps)), 0.0035), ("the seal over its ledge, the closest", 0.0035, float(min(gaps)), 0.0035)]


# --- joints --------------------------------------------------------------------------------------
def rig(made):
	entries = made.joints.values()
	schedules = [j["keys"] for j in entries if "keys" in j] + [m["keys"] for j in entries for m in j.get("morphs", {}).values()]
	rows = [("axes not of unit length", 0, sum(abs(np.linalg.norm(j["axis"]) - 1) > 1e-3 for j in entries if "axis" in j), 0), ("keys out of order", 0, sum(any(a[0] >= b[0] for a, b in zip(k, k[1:])) for k in schedules), 0)]
	if isinstance(made, Exported):
		rows += [("nodes resting turned", 0, len(made.model.rotated()), 0), ("joints without a node", 0, len(set(made.joints) - {n["name"] for n in made.model.nodes}), 0)]
		rows += posed(made)
		rows += lit(made.path)
		rows.append(("places shaded as another part of the skin is", 0, foreign(made.model), 0))
	return rows


def foreign(model):
	# The places with a corner shaded off its own face, whose other two are shaded with it, by a value that more than five such
	# places of one node wear up to 0.25 m apart and further: one face's shading handed to corners it has nothing to do with
	total = 0
	for k, (mesh, normals) in enumerate(zip(model.meshes, model.normals)):
		at, way = [], []
		for (corner, _), normal in zip(mesh, normals):
			face = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
			size = np.linalg.norm(face, axis=1)
			true = ((normal * (face / np.maximum(size, 1e-15)[:, None])[:, None]).sum(2) > math.cos(math.radians(3)))
			lone = (size > 4e-7)[:, None] & (true.sum(1) == 2)[:, None] & ((normal * (face / np.maximum(size, 1e-15)[:, None])[:, None]).sum(2) < math.cos(math.radians(8)))
			at.append(corner[lone])
			way.append(normal[lone].round(3))
		at, way = np.concatenate(at), np.concatenate(way)
		if not len(at):
			continue
		_, same = np.unique(way, axis=0, return_inverse=True)
		for value in np.flatnonzero(np.bincount(same.reshape(-1)) > 5):
			places = np.unique(at[same.reshape(-1) == value].round(4), axis=0)
			if len(places) > 5 and np.linalg.norm(np.ptp(places, 0)) > 0.25:
				total += len(places)
				print(f"  {next(n['name'] for n in model.nodes if n.get('mesh') == k)}: {len(places)} places shaded {way[same.reshape(-1) == value][0].tolist()}")
	return total


def strayed(corner, own, slack=0.002):
	# How far a part stands from where the scripts put it: by the box round it or, where the clean-up took an end nobody sees and
	# the box with it, by how far the outermost corners left lie from the scripts' own surface
	a, b = corner.reshape(-1, 3), own.reshape(-1, 3)
	miss = float(max(np.abs(a.min(0) - b.min(0)).max(), np.abs(a.max(0) - b.max(0)).max()))
	if miss <= slack:
		return miss
	way = np.random.default_rng(1).normal(size=(200, 3))
	return min(miss, float(off(a[np.unique((a @ way.T).argmax(0))], own).max()))


def posed(made):
	# Every pose as the points file turns the exported model, against the scripts' own
	own, rows = Assembled(), []
	for pose, drives in POSES.items():
		ours, theirs, worst = nodes(own, drives), nodes(made, drives), (0.0, "")
		for name, corner in theirs.items():
			worst = max(worst, (strayed(corner, ours[name]), name))
		rows.append((f"{pose}: the worst part's pose, {worst[1]}", 0, worst[0], 0.002))
	level, bent = nodes(made, {}), nodes(made, {"load": 9.0})
	import parts as built
	ride, worst = 0, (0.0, "")
	for name, corner in level.items():
		lift = (bent[name] - corner)[..., 1]
		if np.abs(lift).max() > 1e-4:
			ride += 1
			worst = max(worst, (float(np.abs(lift - built.rise(corner[..., 2])[0] * 9).max()), name))
	return rows + [(f"9 g: off the wing's bend, {worst[1]}", 0, worst[0], 0.004), ("9 g: parts that ride the wing", 11, ride, 0)]


# --- from all round ------------------------------------------------------------------------------
def lit(path):
	# How far a corner's shading at 9 g is from its rest's, turned as its own face turns. Read from the file itself, since the bend's
	# shading is written into it after the export (flex.py)
	raw = open(path, "rb").read()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data, worst, seen = json.loads(raw[20 : 20 + size]), raw[28 + size :], (0.0, ""), 0
	kinds = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}

	def read(i):
		a = document["accessors"][i]
		wide = {"SCALAR": 1, "VEC3": 3}[a["type"]]

		def taken(place, kind, count, wide):
			return np.frombuffer(data, kinds[kind], count * wide, document["bufferViews"][place["bufferView"]].get("byteOffset", 0) + place.get("byteOffset", 0)).reshape(count, wide)

		out = taken(a, a["componentType"], a["count"], wide).copy() if "bufferView" in a else np.zeros((a["count"], wide), kinds[a["componentType"]])
		if "sparse" in a:
			few = a["sparse"]
			out[taken(few["indices"], few["indices"]["componentType"], few["count"], 1)[:, 0]] = taken(few["values"], a["componentType"], few["count"], wide)
		return out

	unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
	for node in document["nodes"]:
		mesh = document["meshes"][node["mesh"]] if "mesh" in node else {}
		names = mesh.get("extras", {}).get("targetNames", [])
		for p in mesh.get("primitives", []) if "flex" in names else []:
			index, target = read(p["indices"])[:, 0].astype(int).reshape(-1, 3), p["targets"][names.index("flex")]
			rest, normal, move = read(p["attributes"]["POSITION"]).astype(float), read(p["attributes"]["NORMAL"]).astype(float), read(target["POSITION"]).astype(float)
			drawn = unit(normal + 9 * read(target["NORMAL"])) if "NORMAL" in target else normal
			before, after = (np.cross(q[index[:, 1]] - q[index[:, 0]], q[index[:, 2]] - q[index[:, 0]]) for q in (rest, rest + 9 * move))
			edge = np.linalg.norm(rest[index] - rest[np.roll(index, 1, 1)], axis=2).max(1)
			broad = np.linalg.norm(before, axis=1) / np.maximum(edge, 1e-9) > np.maximum(0.003, 0.6 * edge**2)      # metres: a sliver's own turn is noise, a long narrow one's the bend's curve along it
			before, after, own = unit(before)[:, None], unit(after)[:, None], unit(normal[index])
			axis = np.cross(before, after)
			held = own + np.cross(axis, own) + np.cross(axis, np.cross(axis, own)) / (1 + (before * after).sum(-1, keepdims=True))
			flat = broad[:, None] & ((own * before).sum(-1) > math.cos(math.radians(5)))
			seen += int(flat.sum())
			if flat.any():
				worst = max(worst, (float(np.degrees(np.arccos(np.clip((held * drawn[index]).sum(-1)[flat], -1, 1))).max()), node["name"]))
	return [(f"9 g: shading off the bent skin, degrees, {worst[1]}", 0, worst[0] if seen else 180, 0.4)]


def runs(count):
	# Every whole number under each count: (which count, the number)
	which = np.repeat(np.arange(len(count)), count)
	return which, np.arange(len(which)) - np.repeat(np.cumsum(count) - count, count)


def nearest(flat, near, size):
	# The triangle each pixel of a view shows, -1 for none: flat (n, 3, 2) in pixels, near (n, 3) larger nearer; what lies past the picture is cut off
	a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
	double = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
	low = np.clip(np.ceil(flat.min(1) - 0.5), 0, size).astype(np.int32)
	wide = np.maximum(np.clip(np.floor(flat.max(1) - 0.5), -1, size - 1).astype(np.int32) - low + 1, 0)
	kept = np.flatnonzero((np.abs(double) > 1e-9) & (wide.prod(1) > 0))
	best, which, total, at = np.full(size * size, -np.inf), np.full(size * size, -1), np.cumsum(wide[kept].prod(1)), 0
	while at < len(kept):                              # two million pixels at a time
		to = max(int(np.searchsorted(total, (total[at - 1] if at else 0) + 2_000_000, "right")), at + 1)
		some = kept[at:to]
		j, k = runs(wide[some].prod(1))
		t = some[j]
		x, y = low[t, 0] + k % wide[t, 0], low[t, 1] + k // wide[t, 0]
		p = np.stack([x + 0.5, y + 0.5], -1) - flat[t, 0]
		v, w = (p[:, 0] * b[t, 1] - p[:, 1] * b[t, 0]) / double[t], (a[t, 0] * p[:, 1] - a[t, 1] * p[:, 0]) / double[t]
		on = (v >= 0) & (w >= 0) & (v + w <= 1)
		t, v, w, place = t[on], v[on], w[on], (y * size + x)[on]
		z = (1 - v - w) * near[t, 0] + v * near[t, 1] + w * near[t, 2]
		order = np.lexsort((z, place))
		t, z, place = t[order], z[order], place[order]
		last = np.r_[place[1:] != place[:-1], True] if len(place) else np.zeros(0, bool)
		t, z, place = t[last], z[last], place[last]
		better = z > best[place]
		best[place[better]], which[place[better]] = z[better], t[better]
		at = to
	return which.reshape(size, size)


def ways(azimuth, elevation):
	# Looking from one way, far off: (the way toward the eye, to the right, up)
	a, e = math.radians(azimuth), math.radians(elevation)
	toward, right = np.array([-math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)]), np.array([math.sin(a), 0, math.cos(a)])
	up = np.cross(right, toward)
	return toward, right, up * (np.sign(up[1]) or 1)


def view(corner, azimuth, elevation):
	# From one way, far off: (the triangle each pixel shows, how far each triangle turns to it)
	toward, right, up = ways(azimuth, elevation)
	flat = np.stack([corner @ right, corner @ up], -1) / TEXEL
	flat -= flat.min((0, 1))
	normal = -np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])      # the facts' frame mirrors the engine's
	return nearest(flat, corner @ toward, int(np.ceil(flat.max())) + 1), normal @ toward / np.maximum(np.linalg.norm(normal, axis=1), 1e-12)


def patches(shown, wrong):
	# The lit pixels showing a wrong face that have three such neighbours or more: a sheet's edge is one pixel wide
	bad, lit = np.zeros(shown.shape, bool), shown >= 0
	bad[lit] = wrong[shown[lit]]
	return shown[bad & (sum(np.roll(bad, shift, axis) for axis in (0, 1) for shift in (1, -1)) >= 3)]


def wrongs(job):
	# What one view of one pose shows that it should not: (kind, part and finish, pixels, the view, about where)
	pose, azimuth, elevation = job
	corner, names, clear, pit, hidden = SCENES[pose]
	shown, lean = view(corner, azimuth, elevation)
	out = []
	for kind, wrong in (("from behind", (lean < -0.02) & ~clear & ~pit), ("outside its doors", hidden)):
		faces = patches(shown, wrong)
		for name in np.unique(names[faces]):
			own = faces[names[faces] == name]
			out.append((pose, kind, name, len(own), azimuth, elevation, np.median(corner[own].mean(1), 0).round(2).tolist()))
	return out


def torn(nodes):
	# The pieces laid by shapes.Maker with an edge that two of their faces run the same way: one of the two faces in, and the
	# game leaves it out
	out = set()
	for name, part in nodes.items():
		places, edges = {}, {}
		for face, island in zip(part.faces, part.islands):
			words = str(island).split(".")
			k = next((k for k, w in enumerate(words) if w in ("l", "r") and k and words[k - 1].isdigit()), None)
			if k is None:
				continue
			ring = [places.setdefault(tuple(np.round(part.vertices[i], 6)), len(places)) for i in face]
			ring = [a for i, a in enumerate(ring) if a != ring[i - 1]]
			for a, b in zip(ring, ring[1:] + ring[:1]):
				edges.setdefault((".".join(words[: k + 1]), min(a, b), max(a, b)), []).append(a < b)
		out |= {(name, key[0]) for key, ways in edges.items() if len(ways) == 2 and ways[0] == ways[1]}
	return sorted(out)


def closed(made):
	# From all round: no face shown from behind, which an opening would show, and nothing that its shut doors should hide.
	# The cockpit is a file of its own, so what the open lid shows of the empty tub is left to that
	import multiprocessing
	for pose, drives in POSES.items():
		corner, node, finish = together(made, drives)
		middle = corner.mean(1)
		pit = (node == "body") & (np.abs(middle[:, 2]) < 0.75) & (middle[:, 0] > 2.6) & (middle[:, 0] < 6.1) & ("canopy" in drives)
		hidden = np.array([not drives and (n.startswith(INSIDE) and "door" not in n and f not in OUTSIDE or n == "body" and f == "well") for n, f in zip(node, finish)])      # the hull's own bay walls too
		SCENES[pose] = corner, np.array([f"{n}:{f}" for n, f in zip(node, finish)]), np.char.startswith(finish, CLEAR[0]), pit, hidden
	with multiprocessing.get_context("fork").Pool(PROCESSES) as pool:
		found = [w for some in pool.imap_unordered(wrongs, [(pose, *way) for pose in POSES for way in ROUND[:VIEWS]]) for w in some]
	bad = torn(made.nodes)
	for name, piece in bad:
		print(f"  {name}: {piece} has faces turned inward", flush=True)
	rows = [("pieces with faces turned inward", 0, len(bad), 0)]
	for pose, drives in POSES.items():
		for kind, allowed in (("from behind", 40), ("outside its doors", 5)):
			most = {}
			for _, _, name, count, *where in (w for w in found if w[:2] == (pose, kind)):
				most[name] = max(most.get(name, (0,)), (count, *where))
			bad = {k: v for k, v in most.items() if v[0] > allowed}
			for name, (count, azimuth, elevation, at) in sorted(bad.items(), key=lambda x: -x[1][0]):
				print(f"  {pose}: {name}: {count * TEXEL ** 2 * 1e4:.0f} cm2 {kind} near {at}, from azimuth {azimuth}, elevation {elevation}", flush=True)
			if kind == "from behind" or not drives:
				rows.append((f"{pose}: parts seen {kind}", 0, len(bad), 0))
	return rows


def inside(made):
	# With all shut, squarely from each side and round the canopy, close enough to see a bolt: nothing of the cockpit, the bays
	# or the wells stands out past the skin, the glass, the ducts and the nozzles counted as skin. A crack's own width is bridged
	corner, node, finish = together(made, {})
	pit = np.char.startswith(node, "cockpit") | (node == "pilot")
	within = pit | (node == "body") & (finish == "well") | np.isin(node, [n for n in np.unique(node) if n.startswith(INSIDE) and "door" not in n]) & ~np.isin(finish, OUTSIDE)
	low, high = corner[pit].min((0, 1)), corner[pit].max((0, 1))
	box, rows, fine = np.array([[(low, high)[k >> i & 1][i] for i in range(3)] for k in range(8)]), [], 0.004
	for what, frame, looks in (("the jet", corner.reshape(-1, 3), ((90, 0), (270, 0), (0, 90), (0, -90))), ("the cockpit", box, [(azimuth, elevation) for elevation in (0, 30, 60) for azimuth in range(0, 360, 45)])):
		most = {}
		for azimuth, elevation in looks:
			toward, right, up = ways(azimuth, elevation)
			span = np.stack([frame @ right, frame @ up], -1) / fine
			flat = np.stack([corner @ right, corner @ up], -1) / fine
			seen = ((flat.max(1) > span.min(0)) & (flat.min(1) < span.max(0))).all(1)
			start = span.min(0)
			size, layers = int(np.ceil(np.ptp(span, 0).max())) + 1, []
			for some in (~within, within):
				own = np.flatnonzero(some & seen)
				shown, level = nearest(flat[own] - start, corner[own] @ toward, size), np.full(size * size, -np.inf, np.float32)
				lit = np.flatnonzero(shown.ravel() >= 0)
				k = own[shown.ravel()[lit]]
				a, b = flat[k, 1] - flat[k, 0], flat[k, 2] - flat[k, 0]
				q = np.stack([lit % size, lit // size], -1) + 0.5 + start - flat[k, 0]
				double = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
				v, w = (q[:, 0] * b[:, 1] - q[:, 1] * b[:, 0]) / double, (a[:, 0] * q[:, 1] - a[:, 1] * q[:, 0]) / double
				near = corner[k] @ toward
				level[lit] = near[:, 0] * (1 - v - w) + near[:, 1] * v + near[:, 2] * w
				layers.append((level.reshape(size, size), np.where(shown >= 0, own[shown], -1)))
			skin = layers[0][0]
			for axis in (0, 1):                             # the nearest skin within 12 mm
				skin = np.max([np.roll(skin, k, axis) for k in range(-3, 4)], 0)
			over = np.mgrid[:size, :size][::-1] + 0.5 + start[:, None, None]
			lit = np.isfinite(skin) & np.isfinite(layers[1][0]) & ((over > span.min(0)[:, None, None]) & (over < span.max(0)[:, None, None])).all(0)
			out = np.zeros((size, size))
			out[lit] = layers[1][0][lit] - skin[lit]
			for name in np.unique(node[layers[1][1][out > 0.001]]):
				far = out * np.isin(layers[1][1], np.flatnonzero(node == name))
				if far.max() > most.get(name, (0,))[0]:
					at = far.argmax()
					x, y = np.array([at % size, at // size]) + 0.5 + start
					most[name] = float(far.max()), int((far > 0.001).sum()), azimuth, elevation, (right * x * fine + up * y * fine + toward * layers[1][0].flat[at]).round(2).tolist()
		for name, (far, count, azimuth, elevation, at) in sorted(most.items(), key=lambda x: -x[1][0]):
			print(f"  {name}: {far * 1000:.1f} mm out, {count * fine ** 2 * 1e4:.0f} cm2, near {at}, from azimuth {azimuth}, elevation {elevation}", flush=True)
		rows.append((f"{what}: how far its inside stands out past the skin", 0, max((m[0] for m in most.values()), default=0.0), 0.002))
	return rows


def clearance(made):
	# Every mechanism through its travel, on the assembled parts: nothing that moves passes through what stands still
	import clear
	parts, joints = (made.nodes, made.rig) if isinstance(made, Assembled) else look.built()
	rows = []
	for name, slack in DEEP.items():
		found = clear.sweep(name, parts, joints, clear.missile() if name in ("rail", "shut") else None)
		for a, b, most in BRUSH.get(name, ()):
			own = [k for k in found if (a in k[0] and b in k[1]) or (a in k[1] and b in k[0])]
			rows.append((f"{name}: how deep {a} brushes {b}", 0, max((h[1][1] for k in own for h in found.pop(k)), default=0.0), most))
		rows.append((f"{name}: how deep pieces pass through one another", 0, max((h[1][1] for hits in found.values() for h in hits), default=0.0), slack))
	return rows


def charts(made):
	# Where faces side by side on the smooth skin read two painted charts, the paints must agree: a face that reads the wrong one wears a patch of another place's paint
	import look, paint, parts
	nodes = made.nodes if isinstance(made, Assembled) else look.built()[0]
	part = nodes["body"]
	at = parts.back(np.array(part.vertices))
	faces = np.array([(f[0], f[i], f[i + 1]) for f, finish in zip(part.faces, part.finishes) if finish == "skin" for i in range(1, len(f) - 1)])
	p = at[faces]
	normal = -np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
	size = np.linalg.norm(normal, axis=1)
	faces, p, normal = faces[size > 1e-9], p[size > 1e-9], normal[size > 1e-9] / size[size > 1e-9, None]
	middle = p.mean(1)
	which = paint.facing(middle, normal, "body")[0]
	_, own = np.unique(np.round(at, 4), axis=0, return_inverse=True)
	edges = np.sort(np.concatenate([own.ravel()[faces][:, [a, b]] for a, b in ((0, 1), (1, 2), (2, 0))]), 1)
	ends = np.concatenate([p[:, [a, b]] for a, b in ((0, 1), (1, 2), (2, 0))])
	order = np.lexsort(edges.T)
	same = np.flatnonzero((edges[order][1:] == edges[order][:-1]).all(1))
	one, two = order[same] % len(faces), order[same + 1] % len(faces)
	keep = (which[one] != which[two]) & ((normal[one] * normal[two]).sum(1) > 0.8)
	one, two, ends = one[keep], two[keep], ends[order[same]][keep]
	place, table, coat = ends.mean(1), np.stack([paint.COLOUR[name] for name in paint.PAINTS]), paint.Paint()

	def wears(face):
		name, out = which[face], np.zeros((len(face), 3))
		for chart in np.unique(name):
			k = name == chart
			own_ = place[k] * np.stack([np.ones(k.sum()), np.ones(k.sum()), np.where(place[k, 2] >= 0, 1, -1)], 1)
			up = place[k, 2] if chart in ("above", "below") else (own_ - paint.FOOT) @ paint.PLANE.across if chart.startswith("fin") else place[k, 1]
			out[k] = coat.chart(str(chart)).read(place[k, 0], up, 0.004)[0] @ table
		return out
	differ = np.abs(wears(one) - wears(two)).max(1) > 0.02
	names = np.stack([which[one], which[two]], 1)
	fin = np.char.startswith(names, "fin").any(1)      # its foot is where its paint ends
	lips = (place[:, 0] > 5.4) & (place[:, 0] < 6.7)      # the intakes' pale band is the cowl's alone
	slat = (place[:, 0] > 12.4) & (place[:, 0] < 15.6) & (names != "starboard").all(1) & (names != "port").all(1)      # the wing's lip, which the slat hides
	wall = (np.abs(normal[one, 0]) > 0.9) & (np.abs(normal[two, 0]) > 0.9)      # one across the stream, behind a surface's nose or a door
	long = np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1)
	level = np.char.startswith(which, "fin") & (normal[:, 1] > 0.9) & (((middle * [1, 1, 0] + np.abs(middle) * [0, 0, 1] - paint.FOOT) @ paint.PLANE.across) < 0.08)
	return [("where two charts meet, how far their paints differ, metres", 0, float(long[differ & ~fin & ~lips & ~slat & ~wall].sum()), 1.0),
		("edges where two charts meet", 2000, len(one), 1500),
		("level faces that wear a fin's paint", 0, int(level.sum()), 0)]


GROUPS = {"ledger": ledger, "charts": charts, "shape": shape, "ripples": ripples, "mouth": mouth, "pairs": pairs, "legs": legs, "hung": hung, "damage": damage, "rig": rig, "closed": closed, "inside": inside, "seal": seal, "clearance": clearance}
VIEWS = len(ROUND)


def main():
	global VIEWS, POSES
	arguments, only = sys.argv[1:], list(GROUPS)
	for name in ("--only", "--views", "--pose"):
		if name in arguments:
			i = arguments.index(name)
			value = arguments[i + 1]
			del arguments[i : i + 2]
			if name == "--only":
				only = value.split(",")
			elif name == "--views":
				VIEWS = int(value)
			else:
				POSES = {value: POSES[value]}
	unknown = set(only) - set(GROUPS)
	if unknown:
		sys.exit(f"no such group: {', '.join(sorted(unknown))}")
	made = None if only == ["ledger"] else Exported(*arguments) if arguments else Assembled()
	failed = 0
	for group in only:
		rows = GROUPS[group](made)
		if not rows:
			sys.exit(f"{group}: measured nothing")
		for what, expected, measured, slack in rows:
			good = abs(measured - expected) <= slack
			failed += not good
			print(f"{'ok' if good else 'FAIL':5}{group}: {what}: {measured:.4g} against {expected:.4g} (+/- {slack:g})", flush=True)
	sys.exit(1 if failed else 0)


if __name__ == "__main__":
	main()
