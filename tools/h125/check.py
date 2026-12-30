# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Checks a built H125 (build.py, or paint.py's painted one) as the engine reads
# it: its joints and rest, the printed sizes, both sides alike, no part seen
# from its inside, no way past an open hold's lining, no fitting hung through the skin, the sling hook there only when fitted, no face on another, doors, skids and rotors clear of what they pass, and every
# guess in layout.json's, interior.json's and cockpit/fittings.json's notes entered in GUESSES. Each row
# prints what it measured and what it allows. The shape against the photos is
# ../verify/photos.py's. numpy only.
#
# usage: python3 -I check.py MODEL.glb MODEL.json [--only GROUP,...]
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np  # noqa: E402

import form  # noqa: E402
from glb import Model  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
LAYOUT = json.loads((HERE / "layout.json").read_text())
INTERIOR = json.loads((HERE / "interior.json").read_text())
FITTINGS = json.loads((HERE / "cockpit" / "fittings.json").read_text())
THROUGH = ("glass", "tinted")   # seen through: what lies behind is looked at instead
SHEETS = ("lining",)            # drawn from both sides
# what a millimetre row allows
SIZE, ALIKE = 25.0, 1.0
DOUBLED = 250.0         # mm2: under this, the slivers where two seals meet
PANE, PANES = 5000.0, 14   # mm2: a smaller piece of glass is a scrap; and how many panes there are
THROUGH_SKIN = 14.0     # half of what lies between the skin and its lining
# The regions guessed, each by the layout entry whose note says from what
GUESSES = {
	"doors": "the panels' thickness and gap", "trim": "how far the door seal clears the shut door", "openings": "the oval hatch's aft end, behind the mast in every picture", "fins": "the fins' sections, never seen end on",
	"cover": "the tail gearbox cover's width", "rivets": "how far apart the boom's bottom rows lie", "sheets": "how finely each finish is painted",
	"finishes": "colours read by eye", "rear": "thicknesses of the latches, hinges and gutter", "hardware": "thicknesses of the levers and hinges",
	"hook": "its width, from another aircraft's", "lettering": "the type on the fin, its size and place chosen", "mirror": "how far out it stands, and its angle",
	"rotor": "the head's neck, step and bolts", "tail_rotor": "the hub's fittings",
	"cabin console": "how the wider box ahead of it closes, behind the panel",
	"cabin wall": "the rear wall, which the seats hide", "cabin roof": "the plate where 8954 has a switch this panel does without",
	"cockpit eye": "a median pilot on the measured seat; no photo looks out from it", "cockpit motion": "how far the levers and pedals go",
	"cockpit head": "which way the stick heads face, read by eye",
	"cockpit seats": "how the unworn belts lie",
	"cockpit outlets": "the starboard air outlet on the hood, its port one's twin",
	"cockpit post": "the correction card's headings and the maker's name on the compass, too small to read",
	"cockpit starter": "where the engine's switch stands on the narrow panel",
	"holds": "the side holds' walls, from their printed length and volume", "sliders": "the sliding panes' sections",
}
ROWS = []


def row(group, what, measured, allowed, unit="mm"):
	ROWS.append((group, what, measured, allowed, measured <= allowed))
	print(f"{'ok  ' if measured <= allowed else 'FAIL'} {group:9} {what:64} {measured:9.2f} of {allowed:g} {unit}", flush=True)


def turning(axis, angle):
	x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k


class Craft:
	def __init__(self, glb, points):
		self.model, self.data = Model(glb), json.loads(Path(points).read_text())
		self.names = {i: n["name"] for i, n in enumerate(self.model.document["nodes"])}
		self.number = {n: i for i, n in self.names.items()}

	def value(self, joint, drives):
		keys = np.array(joint["keys"], float)
		return float(np.interp(drives.get(joint["drive"], 0.0), keys[:, 0], keys[:, 1]))

	def hidden(self, i, drives):
		# Whether a node, or one it hangs on, is not there
		while i is not None:
			joint = self.data["joints"].get(self.names[i])
			if joint and joint["motion"] == "show" and self.value(joint, drives) <= 0.5:
				return True
			i = self.model.parent[i]
		return False

	def stands(self, i, drives):
		# Where a node stands: its turn and its place
		joint, parent = self.data["joints"].get(self.names[i]), self.model.parent[i]
		turn, place = np.eye(3), self.model.place[i] - (self.model.place[parent] if parent is not None else 0)
		if joint and joint["motion"] == "rotate":
			turn = turning(joint["axis"], self.value(joint, drives))
		elif joint and joint["motion"] == "slide":
			place = place + np.array(joint["axis"]) * self.value(joint, drives)
		if parent is not None:
			t, p = self.stands(parent, drives)
			turn, place = t @ turn, p + t @ place
		return turn, place

	def posed(self, drives=None, only=None):
		# Every face in the engine's axes, metres: its corners, and by face its node and finish
		drives, places, node, finish = drives or {}, [], [], []
		for i, paint, corners, _, targets in self.model.pieces:
			if (only and self.names[i] not in only) or self.hidden(i, drives):
				continue
			p = corners.astype(float)
			for k, (move, _) in enumerate(targets):
				key = self.model.document["meshes"][self.model.document["nodes"][i]["mesh"]].get("extras", {}).get("targetNames", [])
				bend = self.data["joints"].get(self.names[i], {}).get("morphs", {}).get(key[k]) if k < len(key) else None
				if bend:
					p = p + move * self.value(bend, drives)
			turn, place = self.stands(i, drives)
			places.append((p @ turn.T + place).reshape(-1, 3, 3))
			node += [self.names[i]] * (len(p) // 3)
			finish += [paint] * (len(p) // 3)
		return np.concatenate(places), np.array(node), np.array(finish)


def millimetres(p):
	# The aircraft's own frame: X aft, Y to starboard, Z up
	return np.stack([3320 - p[..., 0] * 1000, p[..., 2] * 1000, p[..., 1] * 1000 + 1500], -1)


def nearest(q, depth, wide, high, most=4_000_000):
	# The triangle each pixel of a level view meets first, -1 for none
	low = np.maximum(np.ceil(q.min(1)), 0).astype(int)
	size = np.minimum(np.floor(q.max(1)), [wide - 1, high - 1]).astype(int) - low + 1
	a, b, c = q[:, 0], q[:, 1], q[:, 2]
	area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
	kept = np.flatnonzero((size > 0).all(1) & (np.abs(area) > 1e-9))
	best, which = np.full(wide * high, np.inf), np.full(wide * high, -1, np.int64)
	count = size[kept].prod(1)
	for group in np.split(kept, np.flatnonzero(np.diff(np.cumsum(count) // most)) + 1):
		n = size[group].prod(1)
		t = np.repeat(group, n)
		step = np.arange(len(t)) - np.repeat(np.cumsum(n) - n, n)
		x, y = low[t, 0] + step % size[t, 0], low[t, 1] + step // size[t, 0]
		u = ((x - a[t, 0]) * (c[t, 1] - a[t, 1]) - (y - a[t, 1]) * (c[t, 0] - a[t, 0])) / area[t]
		v = ((b[t, 0] - a[t, 0]) * (y - a[t, 1]) - (b[t, 1] - a[t, 1]) * (x - a[t, 0])) / area[t]
		inside = (u >= 0) & (v >= 0) & (u + v <= 1)
		t, u, v, at = t[inside], u[inside], v[inside], (y * wide + x)[inside]
		d = depth[t, 0] * (1 - u - v) + depth[t, 1] * u + depth[t, 2] * v
		order = np.lexsort((d, at))
		at, d, t = at[order], d[order], t[order]
		first = np.r_[True, at[1:] != at[:-1]] if len(at) else np.zeros(0, bool)
		at, d, t = at[first], d[first], t[first]
		nearer = d < best[at]
		best[at[nearer]], which[at[nearer]] = d[nearer], t[nearer]
	return which.reshape(high, wide)


def rest(craft):
	joints = craft.data["joints"]
	lost = [n for n in joints if n not in craft.number]
	row("rest", f"joints without a node {lost[:4]}", len(lost), 0, "")
	row("rest", "joints' axes off unit length", max(abs(np.linalg.norm(j["axis"]) - 1) for j in joints.values() if "axis" in j), 1e-3, "")
	off = [n for n, j in joints.items() if j["motion"] not in ("morph", "show") and abs(np.interp(0, *np.array(j["keys"], float)[:, :2].T)) > 1e-9]
	row("rest", f"joints not at rest at nought {off[:4]}", len(off), 0, "")
	strange = [n for n, j in joints.items() if j["motion"] not in ("rotate", "slide", "show", "morph")]
	row("rest", f"joints of a motion the engine has not {strange[:4]}", len(strange), 0, "")
	moves = {**{n: j for n, j in joints.items() if j["motion"] != "morph"}, **{f"{n} {k}": m for n, j in joints.items() for k, m in j.get("morphs", {}).items()}}
	back = [n for n, j in moves.items() if (np.diff(np.array(j["keys"], float)[:, 0]) <= 0).any()]
	row("rest", f"schedules running backward {back[:4]}", len(back), 0, "")
	unkeyed = [f"{n} {k}" for n, j in joints.items() for k in j.get("morphs", {}) if n in craft.number and not n.endswith("_disc")
		and k not in craft.model.document["meshes"][craft.model.document["nodes"][craft.number[n]].get("mesh", 0)].get("extras", {}).get("targetNames", [])]
	row("rest", f"shape keys driven but not there {unkeyed[:4]}", len(unkeyed), 0, "")
	turning_, still = {"rotor.main.speed": 40.4, "rotor.tail.speed": 211.7}, {}
	for name in ("main", "tail"):
		both = [d for d, drives in (("stopped", still), ("turning", turning_)) if craft.hidden(craft.number[f"rotor_{name}_blades"], drives) == craft.hidden(craft.number[f"rotor_{name}_disc"], drives) or craft.hidden(craft.number[f"rotor_{name}_blades"], drives) == (d == "stopped")]
		row("rest", f"the {name} rotor's blades and disc both there, or neither, or the wrong one {both}", len(both), 0, "")
	places, node, _ = craft.posed(only=["lamps", "fittings"])
	for name, light in craft.data["points"]["lights"].items():
		near = np.linalg.norm(places[node == light["node"]].reshape(-1, 3) - light["position"], axis=1).min(initial=9) * 1000
		row("rest", f"{name} off the lamp it lights", near, 30)


def sizes(craft):
	places, node, finish = craft.posed()
	p, g = millimetres(places), {k: v["value"] if isinstance(v, dict) else v for k, v in FACTS["geometry"].items()}
	of = lambda *names: p[np.isin(node, names)].reshape(-1, 3)
	row("sizes", "fuselage length against 10.93 m printed", abs(np.ptp(of("airframe", "tail")[:, 0]) - g["fuselage_length"] * 1000), SIZE)
	# the print does not say whether its width takes in the doors' rail and handles
	hull = of("airframe", *(n for n in craft.number if n.startswith("door_")))
	row("sizes", "fuselage width against 1.87 m printed", abs(np.ptp(hull[np.abs(hull[:, 0] - 2200) < 900][:, 1]) - g["fuselage_width"] * 1000), 100)
	row("sizes", "stabiliser span against 2.53 m printed", abs(np.ptp(of("tail")[np.abs(of("tail")[:, 0] - 8300) < 330][:, 1]) - g["horizontal_stabiliser_span"] * 1000), SIZE)
	ground = min(of("skid_left", "skid_right")[:, 2])
	# heights count from the print's ground, Z 0; the photos put the skids' tubes 35 mm over it, within what the cameras know
	row("sizes", "skids' underside off the print's ground", abs(ground), 40)
	row("sizes", "rotor head's top against 3.34 m printed", abs(of("rotor_main")[:, 2].max() - g["height_over_the_rotor_head_high_landing_gear"] * 1000), SIZE)
	row("sizes", "top of the strobe on the fin against 3.24 m printed", abs(of("lamps")[:, 2].max() - g["height_of_the_beacon_on_the_fin_high_landing_gear"] * 1000), SIZE)
	row("sizes", "tail guard's foot against 0.75 m printed", abs(of("fittings", "tail")[of("fittings", "tail")[:, 0] > 10000][:, 2].min() - g["tail_skid_height_high_landing_gear"] * 1000), 40)
	belly = of("airframe")
	row("sizes", "belly against 0.59 m printed", abs(belly[:, 2].min() - g["belly_height_high_landing_gear"] * 1000), 40)
	row("sizes", "skids' width against 2.28 m printed", abs(np.ptp(of("skid_left", "skid_right")[:, 1][np.abs(of("skid_left", "skid_right")[:, 2]) < 110]) - g["skid_width_high_landing_gear"] * 1000), 60)
	hub = np.array(craft.data["points"]["rotors"]["main"]["hub"])
	turned, _, _ = craft.posed({"rotor.main.speed": 31.0}, [f"rotor_main_blade_{k}_pitch" for k in (1, 2, 3)])
	axis = np.array(craft.data["points"]["rotors"]["main"]["axis"])
	r = turned.reshape(-1, 3) - hub
	row("sizes", "main rotor's radius against 5.345 m printed", abs(np.linalg.norm(r - (r @ axis)[:, None] * axis, axis=1).max() * 1000 - 5345), 8)


def alike(craft):
	# Both sides of the skin, where neither doors nor one side's fittings differ
	places, node, finish = craft.posed(only=["airframe"])
	p = millimetres(places)[finish == "paint"] if "paint" in finish else millimetres(places)[finish == "skin"]
	middle = p.mean(1)
	for name, low, high in (("nose", 128, 1000), ("cowling and hold", 3000, 4900), ("boom", 4900, 9600)):
		m = (middle[:, 0] > low) & (middle[:, 0] < high)
		points = p[m].reshape(-1, 3)
		skin = SKIN.distance(*np.abs(points * (0, 1, 0)).T.reshape(3, -1) + (points * (1, 0, 1)).T) if len(points) else np.zeros(1)
		right, left = skin[points[:, 1] > 1], skin[points[:, 1] < -1]
		row("alike", f"{name}: faces' share on one side beyond the other's", abs(len(right) - len(left)) / max(len(right) + len(left), 1) * 100, 12, "%")
		row("alike", f"{name}: the skin off the fitted shape, the worse side's 99th in 100", max(np.percentile(np.abs(s), 99) for s in (right, left)), 6)


def inside(craft):
	# From all round, no face seen from behind but those drawn from both sides
	for pose, drives in (("at rest", {}), ("with the sling hook", {"stores": 1.0}), ("doors open", {k: 1.0 for k in ("door.front.left", "door.front.right", "door.rear.left", "door.rear.right", "door.hold.left", "door.hold.right", "door.hold.rear")})):
		places, node, finish = craft.posed(drives)
		clear = np.isin(finish, THROUGH)
		places, node, finish = places[~clear], node[~clear], finish[~clear]
		normal = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
		both = np.isin(finish, SHEETS)
		found = {}
		for up in (-70, -25, 10, 40, 80):
			for round_ in range(20, 380, 60):
				a, e = math.radians(round_), math.radians(up)
				look = np.array((math.cos(e) * math.cos(a), math.sin(e), math.cos(e) * math.sin(a)))   # toward the eye
				right = np.cross((0, 1, 0), look)
				right /= np.linalg.norm(right)
				over = np.cross(look, right)
				q = np.stack([places @ right, places @ -over], -1) / 0.008
				q -= q.reshape(-1, 2).min(0) - 2
				wide, high = (np.ceil(q.reshape(-1, 2).max(0)) + 3).astype(int)
				which = nearest(q, -(places @ look), wide, high)
				behind = np.append((normal @ look < 0) & ~both, False)[which]
				# a line one pixel wide is an edge's own rounding
				block = behind[1:, 1:] & behind[1:, :-1] & behind[:-1, 1:] & behind[:-1, :-1]
				t = which[1:, 1:][block]
				for name in sorted(set(node[t])):
					n = int((node[t] == name).sum())
					if n > found.get(name, (0,))[0]:
						found[name] = (n, round_, up, millimetres(places[t[node[t] == name]].mean((0, 1))).round().tolist(), finish[t[node[t] == name]][0])
		worst = max(found.items(), key=lambda f: f[1][0], default=("none", (0,)))
		for name, f in sorted(found.items(), key=lambda f: -f[1][0])[:8]:
			if f[0] > 4:
				print(f"       {pose}: {name} {f}")
		row("inside", f"{pose}: most pixels of one part seen from behind ({worst[0]})", worst[1][0], 4, "")


def holds(craft):
	# Each hold behind its open door shows its lining and nothing else: where a view sees the shut door, what it sees with
	# the door away is the lining, the doorway's own edge or a hinge, not a way round the lining's rim or out through its
	# end into the bare fuselage
	places, node, finish = craft.posed()
	solid = ~np.isin(finish, THROUGH)
	places, node = places[solid], node[solid]
	for name, door in (("hold_right", "door_hold_right"), ("hold_left", "door_hold_left"), ("hold_rear_left", "door_hold_rear")):
		outline = np.array(LAYOUT["outlines"][name], float)
		side, edge = np.sign(outline[:, 1].mean()), outline[:, [0, 2]]
		ends = np.roll(edge, -1, 0) - edge
		p = millimetres(places)
		near = ((p.min(1) < outline.max(0) + 500) & (p.max(1) > outline.min(0) - 500))[:, [0, 2]].all(1)
		p, own = places[near], node[near]
		shown = missed = 0
		for tilt in (0, 25, 50, 70):
			for round_ in range(0, 360, 360 if tilt == 0 else 45):
				t, r = math.radians(tilt), math.radians(round_)
				look = np.array((math.sin(t) * math.cos(r), math.sin(t) * math.sin(r), side * math.cos(t)))   # toward the eye
				right = np.cross((0, 1, 0), look)
				right /= np.linalg.norm(right)
				over = np.cross(look, right)
				q = np.stack([p @ right, p @ -over], -1) / 0.006
				corner = q[own == door].reshape(-1, 2).min(0) - 2
				wide, high = (np.ceil(q[own == door].reshape(-1, 2).max(0) - corner) + 3).astype(int)
				q, depth = q - corner, -(p @ look)
				shut = nearest(q, depth, wide, high)
				through_ = np.append(own == door, False)[shut]
				rest_ = own != door
				at = nearest(q[rest_], depth[rest_], wide, high)[through_]
				line = np.argwhere(through_)[:, ::-1] + corner      # each pixel's place across the view
				line = (line[:, :1] * right - line[:, 1:] * over) * 0.006

				def met(faces):   # where the lines meet the planes of some faces
					a, b, c = (faces[:, k] for k in range(3))
					n = np.cross(b - a, c - a)
					return millimetres(line + look * (((a - line) * n).sum(1) / np.where(np.abs(n @ look) > 1e-12, n @ look, 1e-12))[:, None])
				# a line that grazes the bulge of the door leaves the aircraft again
				past = met(p[shut[through_]]) - 100 * np.array((-look[0], look[2], look[1]))
				enters = SKIN.distance(past[:, 0], np.abs(past[:, 1]), past[:, 2]) < -30
				place, part = met(p[rest_][at])[:, [0, 2]], own[rest_][at]
				step = np.clip(((place[:, None] - edge) * ends).sum(2) / np.maximum((ends ** 2).sum(1), 1e-9), 0, 1)
				off = np.linalg.norm(place[:, None] - edge - step[..., None] * ends, axis=2).min(1)
				# the doorway's edge slopes in with the skin; the starboard rear door's lies along it; the hinges
				good = (at >= 0) & ((part == "holds") | (off < 12) | ((part == "airframe") & (off < 25)) | (part == "fittings"))
				shown, missed = shown + int(enters.sum()), missed + int((enters & ~good).sum())
		row("holds", f"{door}: seen past its lining, of 1000 lines in", 1000 * missed / shown if shown else np.inf, 0.2, "")


def through(craft):
	# What stands on the skin over the cabin does not hang through it, where the crew would see its foot
	places, _, _ = craft.posed(only=["fittings"])
	p = millimetres(places).reshape(-1, 3)
	p = p[(p[:, 0] > 600) & (p[:, 0] < 2040)]      # as far aft as the landing lamps, sunk in the belly under the floor
	for name, side in (("roof", p[:, 2] > 1500), ("belly", p[:, 2] <= 1500)):
		row("through", f"{name}: how deep a fitting reaches inside the skin", -SKIN.distance(*p[side].T).min() if side.any() else np.inf, THROUGH_SKIN)


def sling(craft):
	# The hook and its mirror are there only when fitted, and nothing else comes or goes with them; fitted, they clear the ground
	(bare, without, _), (fitted, node, _) = craft.posed(), craft.posed({"stores": 1.0})
	own = lambda names: np.char.startswith(names.astype(str), "hook_") | np.char.startswith(names.astype(str), "mirror_")
	row("sling", "faces of the hook or its mirror on an aircraft without them", own(without).sum(), 0, "")
	row("sling", "parts of the hook or its mirror missing when fitted", sum(n not in node for n in ("hook_side", "hook_body", "hook_beam", "mirror_mount", "mirror_tilt")), 0, "")
	row("sling", "faces of anything else that come or go with them", abs(int((~own(node)).sum()) - len(without)), 0, "")
	ground = millimetres(craft.posed(only=["skid_left", "skid_right"])[0])[..., 2].min()
	low = millimetres(fitted[own(node)])[..., 2].min() if own(node).any() else -np.inf
	row("sling", "fitted: short of 100 mm over the ground", max(100 - (low - ground), 0), 0)


def doubled(craft):
	# No face of a part lies on another of it that faces the same way: which of the two is drawn is chance, texel by texel
	places, node, finish = craft.posed({"stores": 1.0})
	worst, where = 0.0, "none"
	for name in sorted(set(node)):
		p = millimetres(places[node == name])
		n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
		area = np.linalg.norm(n, axis=1) / 2
		p, n, area = p[area > DOUBLED], n[area > DOUBLED] / (2 * area[area > DOUBLED, None]), area[area > DOUBLED]
		if not len(p):
			continue
		_, plane = np.unique(np.c_[np.round(n * 200), np.round((n * p.mean(1)).sum(1) * 4)].astype(int), axis=0, return_inverse=True)
		order = np.argsort(plane.ravel(), kind="stable")
		for group in np.split(order, np.flatnonzero(np.diff(plane.ravel()[order])) + 1):
			flat = p[group][:, :, [k for k in range(3) if k != np.abs(n[group[0]]).argmax()]]
			a, b, c = flat[:, 0], flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
			d = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]
			for w in ((1 / 3, 1 / 3), (0.7, 0.15), (0.15, 0.7), (0.15, 0.15)):
				q = (a + b * w[0] + c * w[1])[:, None] - a
				u, v = (q[..., 0] * c[:, 1] - q[..., 1] * c[:, 0]) / d, (b[:, 0] * q[..., 1] - b[:, 1] * q[..., 0]) / d
				over = (u > 1e-3) & (v > 1e-3) & (u + v < 0.999)
				np.fill_diagonal(over, False)
				for k in np.flatnonzero(over.any(1)):
					if area[group[k]] > worst:
						worst, where = area[group[k]], f"{name} {p[group[k]].mean(0).round().astype(int).tolist()}"
	row("doubled", f"widest face lying on another ({where})", worst / 100, DOUBLED / 100, "cm2")


def panes(craft):
	# Every pane is one piece: a scrap of glass beside one lies in its border, where an outline crossed itself
	places, node, finish = craft.posed(only=[n for n in craft.number if n == "airframe" or n.startswith(("door_", "window_"))])
	scraps, where, found = 0.0, "none", 0
	for name in sorted(set(node)):
		p = millimetres(places[(node == name) & np.isin(finish, THROUGH)])
		if not len(p):
			continue
		_, corner = np.unique(np.round(p.reshape(-1, 3) * 20).astype(int), axis=0, return_inverse=True)
		corner = corner.reshape(-1, 3)
		edges = np.sort(np.concatenate([corner[:, [0, 1]], corner[:, [1, 2]], corner[:, [2, 0]]]), axis=1)
		_, edge = np.unique(edges, axis=0, return_inverse=True)
		edge, piece = edge.ravel().reshape(3, -1), np.arange(len(p))
		while True:      # each face takes the least number of those it shares an edge with, until none changes
			least = np.full(edge.max() + 1, len(p))
			for e in edge:
				np.minimum.at(least, e, piece)
			new = np.min([least[e] for e in edge], axis=0)
			if (new == piece).all():
				break
			piece = new
		area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2
		for k in np.unique(piece):
			size = area[piece == k].sum()
			if size > PANE:
				found += 1
			else:
				scraps += size
				where = f"{name} {p[piece == k].mean((0, 1)).round().astype(int).tolist()}"
				print(f"       {size:.1f} mm2 of {where}")
	row("panes", f"glass in scraps apart from its pane ({where})", scraps, 1, "mm2")
	row("panes", "panes missing", max(PANES - found, 0), 0, "")


def sweeps(craft):
	# Each door through its travel against the skin round it: how deep any corner of it goes in
	def deepest(name, drives, own):
		p, _, finish = craft.posed(drives, [name])
		q = millimetres(p).reshape(-1, 3)
		return -SKIN.distance(q[:, 0], np.abs(q[:, 1]), q[:, 2]), q
	for name, drive in (("door_front_left", "door.front.left"), ("door_front_right", "door.front.right"), ("door_rear_left", "door.rear.left"), ("door_rear_right", "door.rear.right"), ("door_hold_left", "door.hold.left"), ("door_hold_right", "door.hold.right"), ("door_hold_rear", "door.hold.rear")):
		if name not in craft.number:
			row("sweeps", f"{name} is missing", 1, 0, "")
			continue
		shut = deepest(name, {}, name)[0].max()
		worst, at = 0.0, 0
		for f in np.linspace(0.05, 1, 20):
			d, q = deepest(name, {drive: f, **({"door.front.right": 1.0} if name == "door_rear_right" else {})}, name)
			if d.max() - shut > worst:
				worst, at = d.max() - shut, f
		row("sweeps", f"{name}: deeper into the body than shut, worst at {at:.2f} open", worst, 25)


	for name in ("left", "right"):
		off, deep = 0.0, 0.0
		for f in np.linspace(0, 1, 11):
			d, _ = deepest(f"window_front_{name}", {f"window.front.{name}": f}, None)
			off, deep = max(off, -d.min()), max(deep, d.max())
		row("sweeps", f"window_front_{name}: off the door's own surface as it slides", off, 12)
		row("sweeps", f"window_front_{name}: into the cabin as it slides", deep, 30)


def rotors(craft):
	# What the blades pass: stopped and sagging over the boom, and at speed with the controls over
	blades = [f"rotor_main_blade_{k}_pitch" for k in (1, 2, 3)]
	still, node, _ = craft.posed({})
	still = still[~np.char.startswith(node.astype(str), "rotor") & ~np.char.startswith(node.astype(str), "swash") & ~np.char.startswith(node.astype(str), "pitch_") & ~np.char.startswith(node.astype(str), "sciss")]
	body = still.reshape(-1, 3)
	hub, axis = (np.array(craft.data["points"]["rotors"]["main"][k]) for k in ("hub", "axis"))
	r = body - hub
	far = np.linalg.norm(r - (r @ axis)[:, None] * axis, axis=1)
	high = np.array([(r @ axis)[(far > a) & (far <= a + 0.25)].max(initial=-9) for a in np.arange(0.5, 5.5, 0.25)])
	for what, drives in (("stopped and sagging", {}), ("at speed, tip down 6 degrees", {"rotor.main.speed": 31.0, **{f"rotor.flap.{k}": -0.105 for k in (1, 2, 3)}})):
		p = craft.posed(drives, blades)[0].reshape(-1, 3) - hub
		out = np.linalg.norm(p - (p @ axis)[:, None] * axis, axis=1)
		low = np.array([(p @ axis)[(out > a) & (out <= a + 0.25)].min(initial=9) for a in np.arange(0.5, 5.5, 0.25)])
		row("rotors", f"main blades {what}: least room over the airframe, short of 50 mm", max(50 - (low - high).min() * 1000, 0), 0)
	tail = craft.posed({}, [n for n in craft.number if n.startswith("rotor_tail")])[0].reshape(-1, 3)
	hub, axis = (np.array(craft.data["points"]["rotors"]["tail"][k]) for k in ("hub", "axis"))
	r = tail - hub
	reach = np.linalg.norm(r - (r @ axis)[:, None] * axis, axis=1)
	row("rotors", "tail rotor's radius off the points file's", abs(reach.max() - craft.data["points"]["rotors"]["tail"]["radius"]) * 1000, 8)
	row("rotors", "tail rotor's lowest over the ground, against 0.92 m printed", abs((hub[1] - reach.max() + 1.5) * 1000 - FACTS["geometry"]["tail_rotor_clearance_above_the_ground_high_landing_gear"]["value"] * 1000), 40)


def guesses(craft):
	entries = {**LAYOUT, **{"cabin " + k: v for k, v in INTERIOR.items()}, **{"cockpit " + k: v for k, v in FITTINGS.items()}}
	told = {k for k, v in entries.items() if isinstance(v, dict) and ("guess" in v.get("note", "").lower() or "by eye" in (v.get("note", "") + v.get("about", "")).lower() or v.get("source") == "guess")}
	row("guesses", f"notes that guess, not in the ledger {sorted(told - set(GUESSES))}", len(told - set(GUESSES)), 0, "")
	row("guesses", f"ledger entries no note tells of {sorted(set(GUESSES) - told)}", len(set(GUESSES) - told), 0, "")


def painted(craft):
	# The scheme and the registration's faces, on the model paint.py made
	import io
	from PIL import Image
	import livery
	d, model, scheme = craft.model.document, craft.model, LAYOUT["livery"]
	split = livery.monotone(scheme["split"])
	letters, places, colours, slots = scheme["registration"], [], [], [p for n in d["nodes"] if "mesh" in n for p in d["meshes"][n["mesh"]]["primitives"]]
	marks, crossed, pale, lean, area = {}, [], [], [], []

	def picture(slot, kind):
		m = d["materials"][slot["material"]]
		v = d["bufferViews"][d["images"][d["textures"][(m.get(kind) or m["pbrMetallicRoughness"][kind])["index"]]["source"]]["bufferView"]]
		return np.asarray(Image.open(io.BytesIO(bytes(model.data[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]))).convert("RGB"), np.int16)
	for (i, finish, corners, _, _), slot in zip(model.pieces, slots):
		if finish not in ("skin", "registration"):
			continue
		uv = model.read(slot["attributes"]["TEXCOORD_0"])[model.read(slot["indices"]).astype(int).ravel()].reshape(-1, 3, 2)
		q = millimetres(corners + model.place[i]).reshape(-1, 3, 3)
		if finish == "registration":
			marks = {side: (q[m], uv[m]) for side in (-1, 1) for m in [q[:, :, 1].mean(1) * side > 0]}
			continue
		# how much further a texel reaches over each face one way than the other
		one, two, u, v = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0], uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
		turn = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
		whole = np.abs(turn) > 1e-12
		x, y = ((one * v[:, k, None] - two * u[:, k, None])[whole] / turn[whole, None] for k in (1, 0))
		half, apart = ((x**2).sum(1) + (y**2).sum(1)) / 2, np.hypot(((x**2).sum(1) - (y**2).sum(1)) / 2, (x * y).sum(1))
		lean.append(np.sqrt((half + apart) / np.maximum(half - apart, 1e-9)))
		area.append(np.linalg.norm(np.cross(one, two)[whole], axis=1))
		sheet = picture(slot, "baseColorTexture")
		x, y = (np.clip((uv.mean(1)[:, k] * sheet.shape[1 - k]).astype(int), 0, sheet.shape[1 - k] - 1) for k in (0, 1))
		# where faces cross the split, how much white the sheet holds, looked up between its texels as the engine does
		over = q[:, :, 2] - split(q[:, :, 0].ravel())[0].reshape(-1, 3)
		cut = np.flatnonzero((over.max(1) > 0) & (over.min(1) < 0)) if craft.names[i] not in scheme["plain"] else ()
		if len(cut):
			o, w = over[cut], uv[cut]
			lone = np.argmax(np.sign(o) != np.sign(np.median(o, 1))[:, None], 1)
			n = np.arange(len(cut))
			ends = [(w[n, lone] + (w[n, k] - w[n, lone]) * (o[n, lone] / (o[n, lone] - o[n, k]))[:, None], q[cut][n, lone] + (q[cut][n, k] - q[cut][n, lone]) * (o[n, lone] / (o[n, lone] - o[n, k]))[:, None]) for k in ((lone + 1) % 3, (lone + 2) % 3)]
			at = (ends[0][0] + ends[1][0]) / 2 * (sheet.shape[1], sheet.shape[0]) - 0.5
			j = np.clip(np.floor(at).astype(int), 0, np.array((sheet.shape[1], sheet.shape[0])) - 2)
			f = at - j
			green = np.where(sheet[:, :, 1] <= 10, sheet[:, :, 1] / 3294.6, ((sheet[:, :, 1] / 255 + 0.055) / 1.055) ** 2.4)
			pale.append(sum(green[j[:, 1] + v, j[:, 0] + h] * np.abs(1 - h - f[:, 0]) * np.abs(1 - v - f[:, 1]) for h in (0, 1) for v in (0, 1)))
			crossed.append(np.linalg.norm(ends[0][1] - ends[1][1], axis=1))
		places.append(q.mean(1))
		colours.append(sheet[y, x])
	p, c = np.concatenate(places), np.concatenate(colours)
	below, red, white = split(p[:, 0])[0] - p[:, 2], c[:, 0] - c[:, 1] > 60, (np.ptp(c, axis=1) < 25) & (c[:, 1] > 170)
	for what, chosen, good in (("40 mm and more above the split not red", below < -40, red), ("120 mm and more below it not white", below > 120, white)):
		row("painted", f"faces {what}", 100 * (~good[chosen]).mean() if chosen.any() else 100, 0.5, "%")
	pale, crossed = (np.concatenate(v) if v else np.zeros(0) for v in (pale, crossed))
	row("painted", "the split's length with white between the red and the band", 100 * crossed[pale > 0.08].sum() / crossed.sum() if crossed.sum() else 100, 3, "%")
	lean, area = np.concatenate(lean), np.concatenate(area)
	row("painted", "skin a texel covers 1.4 times as far one way as the other", 100 * area[lean > 1.4].sum() / area.sum(), 0.1, "%")
	# the insides of the holds' doors, seen only when they stand open: lit as they are then
	for door in ("door_hold_right", "door_hold_left", "door_hold_rear"):
		size, dark = 0, 0
		for (i, finish, corners, _, _), slot in zip(model.pieces, slots):
			if craft.names[i] == door and finish == "trim":
				uv = model.read(slot["attributes"]["TEXCOORD_0"])[model.read(slot["indices"]).astype(int).ravel()].reshape(-1, 3, 2).mean(1)
				t = corners.reshape(-1, 3, 3).astype(float)
				out = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
				wide = np.linalg.norm(out, axis=1)
				places_ = t.mean(1) + model.place[i]
				deep = [SKIN.distance(q[:, 0], np.abs(q[:, 1]), q[:, 2]) for q in (millimetres(places_), millimetres(places_ + 0.01 * out / np.maximum(wide, 1e-12)[:, None]))]
				within = deep[1] - deep[0] < -5
				sheet = picture(slot, "occlusionTexture")
				x, y = (np.clip((uv[:, k] * sheet.shape[1 - k]).astype(int), 0, sheet.shape[1 - k] - 1) for k in (0, 1))
				size, dark = size + wide[within].sum(), dark + wide[within & (sheet[y, x, 0] < 26)].sum()
		row("painted", f"{door}: its inside in a tenth of the light or less", 100 * dark / size if size else 100, 10, "%")
	# the discs the rotors are seen as: as wide as the blades, and covering as much as they do
	turning_ = {"rotor.main.speed": 40.4, "rotor.tail.speed": 211.7}
	covers = {craft.names[i]: model.read(slot["attributes"]["COLOR_0"])[model.read(slot["indices"]).astype(int).ravel()][:, 3].reshape(-1, 3).mean(1) for (i, _, _, _, _), slot in zip(model.pieces, slots) if "COLOR_0" in slot["attributes"]}
	for name, clear, count in (("main", 1.1, 3), ("tail", 0.3, 2)):
		hub, axis = (np.array(craft.data["points"]["rotors"][name][k]) for k in ("hub", "axis"))
		round_ = craft.posed(turning_, [f"rotor_{name}_disc"])[0] - hub if f"rotor_{name}_disc" in covers else np.zeros((0, 3, 3))
		if not len(round_):
			row("painted", f"{name} rotor's disc missing", 1, 0, "")
			continue
		row("painted", f"{name} rotor's disc: its rim off the blades' reach", abs(np.linalg.norm(round_.reshape(-1, 3), axis=1).max() - craft.data["points"]["rotors"][name]["radius"]) * 1000, 10)
		def seen(q):   # what faces one way shows along the shaft, by face, m2, and which lie outside the hub's own parts
			return np.maximum(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) @ axis / 2, 0), np.linalg.norm(q.mean(1) - (q.mean(1) @ axis)[:, None] * axis, axis=1) > clear
		area, out = seen(round_)
		disc = (area * covers[f"rotor_{name}_disc"])[out].sum()
		blades = craft.posed({"rotor.main.speed": 31.0}, [f"rotor_{name}_blade_{k}" + ("_pitch" if name == "main" else "") for k in range(1, count + 1)])[0] - hub
		area, out = seen(blades)
		row("painted", f"{name} rotor's disc: its cover off the blades' own", 100 * abs(disc / area[out].sum() - 1), 6, "%")
	(x, z), tall = letters["at"], letters["height"]
	for side, name in ((-1, "port"), (1, "starboard")):
		q, uv = marks.get(side, (np.zeros((0, 3, 3)),) * 2)
		if not len(q):
			row("painted", f"registration missing to {name}", 1, 0, "")
			continue
		a, b = (q[:, k] - q[:, 0] for k in (1, 2))
		covered = np.abs(a[:, 0] * b[:, 2] - a[:, 2] * b[:, 0]).sum() / 2 / tall**2
		row("painted", f"registration to {name}: its patch not covered, or twice", 100 * abs(covered / (letters["long"] * letters["high"]) - 1), 1, "%")
		run = side * -1 * (q[:, :, 0] - x) / tall
		row("painted", f"registration to {name}: its places off the way it is read", max(np.abs(uv[:, :, 0] - run).max(), np.abs(uv[:, :, 1] - (q[:, :, 2] - z) / tall).max()), 0.01, "heights")
		row("painted", f"registration to {name}: off the skin by other than it should be", np.abs(SKIN.distance(*(np.abs(q.reshape(-1, 3)[:, k]) if k == 1 else q.reshape(-1, 3)[:, k] for k in range(3))) - letters["off"]).max(), 2)
		under = (np.abs(p[:, 0] - x) < letters["long"] * tall / 2) & (np.abs(p[:, 2] - z) < tall / 2) & (p[:, 1] * side > 0)
		row("painted", f"registration to {name}: skin behind the letters not white", 100 * (~white[under]).mean() if under.any() else 100, 0, "%")


GROUPS = {"rest": rest, "sizes": sizes, "alike": alike, "inside": inside, "holds": holds, "through": through, "sling": sling, "doubled": doubled, "panes": panes, "sweeps": sweeps, "rotors": rotors, "guesses": guesses}
PAINTED = {"painted": painted}   # of paint.py's model alone
SKIN = form.Skin()


def main():
	words = sys.argv[1:]
	only = words.pop(words.index("--only") + 1).split(",") if "--only" in words else list(GROUPS)
	craft = Craft(*[w for w in words if w != "--only"])
	for name in only:
		{**GROUPS, **PAINTED}[name](craft)
	failed = [r for r in ROWS if not r[-1]]
	print(f"{len(ROWS)} rows, {len(failed)} failed")
	return 1 if failed or not ROWS else 0


if __name__ == "__main__":
	sys.exit(main())
