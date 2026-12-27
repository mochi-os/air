# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Sweeps what moves through its travel and names every pair of pieces that pass through one another, without Blender.
#
# usage: python3 -B clear.py SWEEP...
#   a sweep of SWEEPS below, or together, everything moved at once, or seat, the detailed cockpit's down and up its tubes; prints each pair that meets, where along the drive, and how far one stands in the other
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import look, parts  # noqa: E402

# Each sweep: the drive, its values, what else is set, the nodes that move and those they may not meet
UP = {"gear.doors": 1.0}
HUNG = tuple(f"{part}_{n}" for part in ("pylon", "tank", "rack", "rail") for n in (9, 10))      # all that can hang under the starboard wing
TRAVEL = parts.FACTS["layout"]["travel"]
turned = lambda name, count: np.radians(np.linspace(*TRAVEL[name], count))
SWEEPS = {
	"canard": ("canard.right", turned("canard", 22), {}, ("canard_right",), ("body", "canopy")),
	"fin": ("rudder.right", turned("fin", 11), {}, ("fin_right",), ("body",)),
	"slat": ("slat", turned("slat", 7), {}, ("flap_leading_right", "flap_leading_outer_right"), ("body", "wing_outer_right", *HUNG)),
	"trailing": ("trailing.right", turned("trailing", 12), {}, ("flap_trailing_right",), ("body", "wing_outer_right", "aileron_right", *HUNG)),
	"aileron": ("aileron.right", turned("aileron", 11), {}, ("aileron_right",), ("body", "wing_outer_right", "flap_trailing_right", *HUNG)),
	"canopy": ("canopy", np.concatenate([[0, 0.01, 0.03, 0.06], np.linspace(0.125, 1, 8)]), {}, ("canopy", "cockpit_canopy"), ("body", "canard_right", "cockpit", "pilot")),
	"hung": ("stores", np.zeros(1), {}, HUNG, ("body", "wing_outer_right", "flap_leading_right", "flap_leading_outer_right", "flap_trailing_right", "aileron_right")),
	"main": ("bay.main", np.linspace(0, 1, 9), {}, ("bay_main_",), ("body", "bay_main_")),
	"door": ("bay.right.door", np.linspace(0, 1, 7), {}, ("bay_right_door",), ("body", "bay_right_arms", "bay_right_rail", "bay_right_plates", *HUNG)),
	"rail": ("bay.right.rail", np.linspace(0, 1, 25), {"bay.right.door": 1.0}, ("bay_right_arms", "bay_right_rail", "bay_right_plates"), ("body", "bay_right_door", "bay_right_arms", "bay_right_rail", "bay_right_plates", *HUNG)),
	"shut": ("bay.right.door", np.linspace(1, 0, 5), {"bay.right.rail": 1.0}, ("bay_right_door",), ("bay_right_arms", "bay_right_rail", "bay_right_plates")),
	"nose": ("gear.nose", np.linspace(0, 1, 13), UP, ("gear_nose",), ("body", "gear_nose_door")),
	"leg": ("gear.main", np.concatenate([np.linspace(0, 0.1, 9), np.linspace(0.14, 0.88, 17), np.linspace(0.92, 1, 5)]), UP, ("gear_right",), ("body", "gear_right", *HUNG)),
	"probe": ("probe", np.linspace(0, 1, 41), {}, ("probe",), ("body",)),
	"parachute": ("parachute", np.linspace(0, 1, 21), {}, ("parachute_door",), ("body",)),
	"doors": ("gear.doors", np.linspace(0, 1, 7), {}, ("gear_nose_door",), ("body", "gear_nose")),
}
# Pieces built to pass through one another: what turns on a shaft, or is held by a pin
DESIGNED = (("_arms/hub", "/shaft"), ("_arms/arm", "/shaft"), ("_arms/web", "/shaft"), ("_arms/pin", "_rail/"), ("_arms/arm", "_rail/rail"), ("_arms/web", "_rail/rail"), ("_arms/stay", "_rail/rail"), ("_arms/bridge", "_rail/rail"), ("_arms/stay", "_plates/"), ("_arms/barrel", "_plates/"), ("_arms/hub", "/bearing"), ("_rod_", "/lug"), ("_door/knuckle", ".lip."), ("_door/knuckle", ".brim."), ("/hook", "/catch"),
	("/hanger", "/hinge"), ("_door_jack/", "_door_rod/rod"), ("_door_jack/", "_leg_door/jack.lug"), ("_leg_door_rod/", "/rod.lug"), ("_crank/crank.knee", "_wheel_door_rod/rod.eye"), ("_wheel_door_rod/", "_wheel_door/rod.lug"), ("_crank/crank.hub", "/crank.drive"),
	# the main leg: its jack in its gland, the piston in its cylinder, the brace on its pins (its foot leans up to 28 degrees on the leg's pin as the leg swings), the scissors, the axle in the hub,
	# the wheel door's strip below its hinge, which the hinges' cheeks stand in by up to 38 mm: out of sight, and notched on a real door
	("_jack/jack.", "_jack_rod/jack.rod"), ("_strut/jack.", "_jack_rod/jack."), ("_jack/", "_jack_rod/rod"), ("_strut/cylinder", "_oleo/piston"), ("_strut/flange", "_oleo/piston"), ("_strut/link.lug", "_oleo/piston"), ("_strut/foot.", "_brace_foot/"), ("_strut/cheek", "_brace_foot/"), ("_brace_foot/sleeve", "_brace_lower/tube"), ("_brace_foot/tube", "_brace_lower/tube"),
	("/elbow.pin", "_brace_lower/"), ("_brace_upper/frame", "_brace_lower/fork"), ("_link_upper/", "_link_lower/arm"), ("_link_upper/", "_link_lower/eye"), ("_link_upper/knee", "_link_lower/"), ("/link.lug", "_link_"), ("_oleo/housing", "_link_lower/"), ("_strut/cylinder", "_link_upper/"), ("_strut/flange", "_link_upper/"), ("_oleo/hose.block", "_link_lower/brake.hose"), ("_oleo/axle", "_wheel/"), ("_brace/swivel", "/head"), ("_brace/swivel", "_brace_upper/frame"), ("_brace_upper/lock.", "_lock_upper/"), ("_lock_upper/lock.pin", "_lock_lower/strap"), ("_brace_lower/lock.lug", "_lock_lower/strap"), ("_strut/hinge", "/main.bay"), ("_crank/crank.knee", "_rod/rod."), ("_wheel_door/", "/hinge"),
	# the nose leg in its bay's walls, its door on its hinge and its jack
	("_strut/trunnion", "/nose.bay"), ("_brace/root.pin", "/nose.bay"), ("_door/knuckle", "/nose.bay"), ("_door/pin", "_door_rod/rod.eye"), ("_leg_door/hanger", "/main.bay"), ("_wheel_door/rod.lug", "_wheel_door_rod/rod"),
	# the probe's arm on its pin, and the parachute lid's goosenecks on theirs
	("probe/sleeve", "/pin"), ("probe/trunnion", "/pin"), ("parachute_door/knuckle", "/pin"), ("parachute_door/gooseneck", "/pin"),
	# a pylon let into the wing above and the tank or the rack below, the rack's yokes in its beam and the rails, the feet in the rail
	("pylon_", "body/"), ("pylon_", "tank_"), ("pylon_", "rack_"), ("rack_", "rail_"), ("rack_", "tank_"), ("rail_", "tank_"))
FAR = 0.0015        # pieces that stand less than this in one another only touch


class Piece:
	# One island of a node as it stands at rest: its triangles in the facts' frame
	def __init__(self, node, name, corner):
		self.node, self.name, self.corner = node, name, corner


def pieces(node, part):
	v = parts.back(np.array(part.vertices))
	names = {}
	for f, island in zip(part.faces, part.islands):
		if ".rubber" not in island:      # what fills a door's gap gives way
			names.setdefault(island, []).extend((f[0], f[i], f[i + 1]) for i in range(1, len(f) - 1))
	return [Piece(node, k, v[np.array(t)]) for k, t in names.items()]


def plain(name):
	# An island's part, without which of its faces it is
	return re.sub(r"(\.end\d|\.face\d|\.\d+\.\d+)$", "", name)


def through(a, b):
	# The places where the edges of triangles a pass through triangles b, pairs of rows already matched
	out = []
	for i in range(3):
		p, d = a[:, i], a[:, (i + 1) % 3] - a[:, i]
		u, v = b[:, 1] - b[:, 0], b[:, 2] - b[:, 0]
		n = np.cross(u, v)
		slope = (n * d).sum(1)
		ok = np.abs(slope) > 1e-14
		t = np.where(ok, (n * (b[:, 0] - p)).sum(1) / np.where(ok, slope, 1), -1)
		q = p + d * t[:, None] - b[:, 0]
		uu, uv, vv, qu, qv = (u * u).sum(1), (u * v).sum(1), (v * v).sum(1), (q * u).sum(1), (q * v).sum(1)
		bottom = uu * vv - uv * uv
		bottom = np.where(np.abs(bottom) < 1e-20, 1e-20, bottom)
		s, r = (vv * qu - uv * qv) / bottom, (uu * qv - uv * qu) / bottom
		hit = ok & (t > 1e-6) & (t < 1 - 1e-6) & (s > 1e-6) & (r > 1e-6) & (s + r < 1 - 1e-6)
		# how deep the nearer end of the edge stands past the triangle's plane
		size = np.linalg.norm(n, axis=1)
		deep = np.minimum(t, 1 - t) * np.abs(slope) / np.where(size > 0, size, 1)
		out.append((hit & (deep > FAR), p + d * t[:, None], deep))
	return out


def meeting(a, b):
	# (where, how deep) two sets of triangles pass through one another, or None
	low, high = np.maximum(a.min((0, 1)), b.min((0, 1))), np.minimum(a.max((0, 1)), b.max((0, 1)))
	if (low > high).any():
		return None
	near = lambda c: c[((c.max(1) >= low) & (c.min(1) <= high)).all(1)]
	a, b = near(a), near(b)
	if not len(a) or not len(b):
		return None
	places, deeps = [], []
	for k in range(0, len(a), 400):
		x = a[k : k + 400]
		pair = np.ones((len(x), len(b)), bool)
		for axis in range(3):
			pair &= (x[..., axis].min(1)[:, None] <= b[..., axis].max(1)) & (x[..., axis].max(1)[:, None] >= b[..., axis].min(1))
		i, j = np.nonzero(pair)
		if len(i):
			for hit, where, deep in through(x[i], b[j]) + through(b[j], x[i]):
				places.append(where[hit])
				deeps.append(deep[hit])
	if not places or not sum(map(len, places)):
		return None
	places, deeps = np.vstack(places), np.concatenate(deeps)
	return places[deeps.argmax()], float(deeps.max()), len(deeps)


def sweep(name, nodes, rig, extra=None):
	drive, values, held, movers, others = SWEEPS[name]
	own = lambda which: [n for n in nodes if any(n.startswith(w) for w in which)]
	moving = [p for n in own(movers) for p in pieces(n, nodes[n])]
	low = np.min([p.corner.min((0, 1)) for p in moving], 0) - 1.6
	high = np.max([p.corner.max((0, 1)) for p in moving], 0) + 1.6
	still = [p for n in own(others) if n not in own(movers) for p in pieces(n, nodes[n]) if (p.corner.max((0, 1)) > low).all() and (p.corner.min((0, 1)) < high).all()]
	moving += extra or []
	found = {}
	for value in values:
		of = look.places(rig, {**held, drive: float(value)})
		at = {p.node: of(p.node if p.node in rig else None) for p in moving + still}      # a node without a joint (the cockpit's tub, the pilot) stands still
		stood = [(p, p.corner @ at[p.node][0].T + at[p.node][1]) for p in moving + still]
		box = [(c.min((0, 1)), c.max((0, 1))) for _, c in stood]
		for i in range(len(moving)):
			for j in range(i + 1, len(stood)):
				a, b = stood[i][0], stood[j][0]
				if a.node == b.node or (box[i][0] > box[j][1]).any() or (box[i][1] < box[j][0]).any():
					continue
				if not any(b.node.startswith(w) for w in others) and not any(a.node.startswith(w) for w in others):
					continue
				met = meeting(stood[i][1], stood[j][1])
				if met:
					found.setdefault((f"{a.node}/{plain(a.name)}", f"{b.node}/{plain(b.name)}"), []).append((round(float(value), 3), met))
	pair = lambda a, b: any((x in a and y in b) or (x in b and y in a) for x, y in DESIGNED)
	found = {k: v for k, v in found.items() if not pair(*k)}
	print(f"{name}: {len(moving)} moving pieces against {len(still)}, {len(found)} pairs meet")
	for (a, b), hits in sorted(found.items(), key=lambda kv: -max(h[1][1] for h in kv[1]))[:60]:
		worst = max(hits, key=lambda h: h[1][1])
		print("  %-46s %-46s %5.1f mm at %.2f, from %.2f to %.2f, by %s" % (a[:46], b[:46], worst[1][1] * 1000, worst[0], min(h[0] for h in hits), max(h[0] for h in hits), np.round(worst[1][0], 2)))
	sys.stdout.flush()
	return found


# What moves by itself, by its drive's name: the parts each carries. A pair of these may meet at some pair of settings
# though neither meets anything at rest
APART = {
	"canard": ("canard_",), "slat": ("flap_leading_",), "trailing": ("flap_trailing_",), "aileron": ("aileron_",), "fin": ("fin_",), "canopy": ("canopy", "cockpit_canopy"),
	"main": ("bay_main_",), "side": ("bay_right_", "bay_left_"), "nose": ("gear_nose",), "gear": ("gear_right", "gear_left"), "probe": ("probe",), "parachute": ("parachute",),
}


def together(nodes, rig, count=48):
	# Everything set at once at settings that can come together in flight, drawn at random from a fixed seed
	chance = np.random.default_rng(20)
	one = lambda: float(chance.choice([0, 1, chance.random(), chance.random()]))
	of = {n: k for k, names in APART.items() for n in nodes if any(n.startswith(w) for w in names)}
	moving = [p for n in of for p in pieces(n, nodes[n])]
	found = {}
	for number in range(count):
		posed = {"bay.main": one(), "canopy": one(), "probe": one(), "parachute": one(), "slat": np.radians(TRAVEL["slat"][1]) * one()}
		for side in ("left", "right"):
			for name, drive in (("canard", "canard"), ("fin", "rudder"), ("trailing", "trailing"), ("aileron", "aileron")):
				low, high = np.radians(TRAVEL[name])
				posed[f"{drive}.{side}"] = low + (high - low) * one()
			door, rail = one(), one()
			posed[f"bay.{side}.door"], posed[f"bay.{side}.rail"] = (door, round(rail)) if door < 1 else (1.0, rail)      # a launcher moves only past a door that stands open
		doors = one()
		posed["gear.doors"] = doors
		posed["gear.nose"], posed["gear.main"] = (one(), one()) if doors == 1 else (0.0, 0.0)
		at = look.places(rig, posed)
		stood = [(p, p.corner @ at(p.node)[0].T + at(p.node)[1]) for p in moving]
		box = [(c.min((0, 1)), c.max((0, 1))) for _, c in stood]
		for i in range(len(stood)):
			for j in range(i + 1, len(stood)):
				a, b = stood[i][0], stood[j][0]
				if of[a.node] == of[b.node] or (box[i][0] > box[j][1]).any() or (box[i][1] < box[j][0]).any():
					continue
				met = meeting(stood[i][1], stood[j][1])
				if met:
					found.setdefault((f"{a.node}/{plain(a.name)}", f"{b.node}/{plain(b.name)}"), []).append((number, met))
	print(f"together: {len(moving)} moving pieces at {count} settings, {len(found)} pairs meet")
	for (a, b), hits in sorted(found.items(), key=lambda kv: -max(h[1][1] for h in kv[1]))[:60]:
		worst = max(hits, key=lambda h: h[1][1])
		print("  %-46s %-46s %5.1f mm at %d of the settings, by %s" % (a[:46], b[:46], worst[1][1] * 1000, len(hits), np.round(worst[1][0], 2)))
	sys.stdout.flush()
	return found


def seat(nodes, rig, steps=(0, *(k / 5 * way for k in range(1, 6) for way in (1, -1)))):
	# The detailed cockpit's seat down and up its tubes, against all it does not carry and the lid over it: every pair that
	# stands deeper in one another there than where the photos have the seat. Its tubes run through it
	import interior, sit
	m, (pit, _) = interior.assemble(), sit.shared()
	carried = [n for n in m.joints if n == "seat_bucket" or m.joints[n]["parent"] == "seat_bucket"]
	moving, still = [], []
	for name, part in interior.whole(m, pit).items():
		(moving if name in carried else still).extend(pieces(name, part))
	of = look.places(rig, {})
	turn, shift = of("canopy")
	for p in pieces("canopy", nodes["canopy"]):
		p.corner = p.corner @ turn.T + shift
		still.append(p)
	rest, found = {}, {}
	box = [(b.corner.min((0, 1)), b.corner.max((0, 1))) for b in still]
	for by in steps:
		up = interior.lifted(by)[[0, 2, 1]] / 1000
		for a in moving:
			corner = a.corner + up
			low, high = corner.min((0, 1)), corner.max((0, 1))
			for b, (least, most) in zip(still, box):
				if b.name.startswith("seat.tube") or (least > high).any() or (most < low).any():
					continue
				met = meeting(corner, b.corner)
				pair = (f"{a.node}/{a.name}", f"{b.node}/{b.name}")
				if met and by == 0:
					rest[pair] = met[1]
				elif met and met[1] > rest.get(pair, 0) + FAR:
					found.setdefault(pair, []).append((by, met))
	print(f"seat: {len(moving)} moving pieces against {len(still)}, {len(rest)} pairs meet at rest, {len(found)} meet or stand deeper as it moves")
	for (a, b), hits in sorted(found.items(), key=lambda kv: min(abs(h[0]) for h in kv[1]))[:60]:
		worst = max(hits, key=lambda h: h[1][1])
		print("  %-46s %-46s %5.1f mm at %.2f, from %.2f to %.2f, by %s" % (a[:46], b[:46], worst[1][1] * 1000, worst[0], min(h[0] for h in hits), max(h[0] for h in hits), np.round(worst[1][0], 2)))
	sys.stdout.flush()
	return found


def missile():
	# The missile the side rail carries, as it hangs: its body and four fins, in the rest pose
	from shapes import Maker, after, turning
	import math, mesh
	r = parts.FACTS["bays"]["rail"]
	made = mesh.Part()
	stow = after(turning([1, 0, 0], -math.radians(r["angle"]), [9.9, *r["pivot"]]), turning([1, 0, 0], -math.radians(r["rock"][-1][1]), [9.9, *r["pin"]]))
	make = Maker(made, 1, stow)
	a, b = np.array(r["nose"], float), np.array(r["tail"], float)
	make.turned("missile", a, b - a, [(0, 0.02), (0.12, r["radius"]), (np.linalg.norm(b - a), r["radius"])], "dark")
	along = (b - a) / np.linalg.norm(b - a)
	for outline, thick in ((r["round"]["strake"], 0.005), (r["round"]["fin"], 0.007)):      # its strakes and fins stand level and upright
		for w in ([0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]):
			ring = np.array([a + along * s + np.array(w) * far for s, far in outline])
			make.slab("fin", np.array([ring + np.cross(along, w) * k * thick / 2 for k in (-1, 1)]), "dark")
	return pieces("bay_right_rail", made)


def main():
	nodes, rig = look.built()
	for name in sys.argv[1:] or (*SWEEPS, "together", "seat"):
		{"together": together, "seat": seat}[name](nodes, rig) if name in ("together", "seat") else sweep(name, nodes, rig, missile() if name in ("rail", "shut") else None)


if __name__ == "__main__":
	main()
