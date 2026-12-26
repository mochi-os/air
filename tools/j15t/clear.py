# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Sweeps what moves through its travel and names every pair of pieces that pass through one another, without Blender. Metres,
# in the measuring frame. The starboard side stands for both. After the F-22's and J-20's.
#
# usage: python3 -B clear.py [SWEEP ...]
#   prints each pair that meets, where in the sweep, and how far one stands in the other
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import look  # noqa: E402

DOWN = {"gear.doors": 1.0, "gear.nose": 1.0, "gear.main": 1.0}
deg = np.radians
over = lambda drive, a, b, count, **held: [held | {drive: float(v)} for v in np.linspace(a, b, count)]
WING = ("wing_right", "flap_", "aileron_right", "pylon_", "launcher_", "rack_", "rail_12")
# What each sweep poses, the nodes that move, and those they may not meet
SWEEPS = {
	"tailplane": (over("stabilator.right", deg(-20), deg(15), 8), ("stabilator_right", "tailplane_right"), ("body", "aft_new", "nozzle_right", "rudder_right")),
	"canard": (over("canard.right", deg(-50), deg(15), 8), ("canard_right",), ("body", "flap_leading_inner_right")),
	"slat": (over("slat", 0, deg(30), 6), ("flap_leading_inner_right", "flap_leading_outer_right"), ("body", *WING)),
	"trailing": ([{"trailing.right": deg(a), "aileron.right": deg(b)} for a in (0, 10, 20, 35) for b in (-25, 0, 25)], ("flap_trailing_", "flap_aft_", "aileron_right"), ("body", "aft_new", *WING)),
	"rudder": (over("rudder", deg(-25), deg(25), 5), ("rudder_right",), ("body", "aft_new")),
	"speedbrake": (over("speedbrake", 0, 1, 7) + over("speedbrake", 0.004, 0.1, 6), ("speedbrake",), ("body", "canopy", "speedbrake")),
	"hook": (over("hook", 0, 1, 6), ("hook",), ("body", "aft_new", "nozzle_", "ejector_")),
	"probe": (over("probe", 0, 1, 5), ("probe",), ("body", "canopy", "sensor")),
	"canopy": (over("canopy", 0, 1, 9), ("canopy",), ("body", "cockpit", "pilot", "canopy", "speedbrake")),
	"sensor": (over("sensor", -3, 3, 5), ("sensor",), ("body",)),
	"doors": (over("gear.doors", 0, 1, 9), ("gear_nose_door", "gear_wheel_door_right", "gear_leg_door_right", "gear_rim_door_right", "gear_trough_door_right"), ("body", "gear_", "pylon_9", "launcher_9", "rack_9", "ejector_", "flap_leading_inner_right")),
	"nose gear": (over("gear.nose", 0, 1, 13, **{"gear.doors": 1.0}), ("gear_nose_strut", "gear_nose_steering", "gear_nose_oleo", "gear_nose_wheel", "gear_nose_link", "gear_nose_brace", "launch_bar", "holdback", "lamp_"), ("body", "gear_nose", "launch_bar", "lamp_", "ejector_")),
	"nose stroke": (over("oleo.nose", 0, 0.45, 5, **DOWN) + over("steering", -1.2, 1.2, 5, **DOWN) + over("bar", 0, 1, 4, **DOWN), ("gear_nose_strut", "gear_nose_steering", "gear_nose_oleo", "gear_nose_wheel", "gear_nose_link", "launch_bar", "holdback"), ("body", "gear_nose", "launch_bar", "lamp_")),
	"main gear": (over("gear.main", 0, 1, 17, **{"gear.doors": 1.0}), ("gear_right_",), ("body", "gear_right_", "gear_wheel_door_right", "gear_leg_door_right", "gear_rim_door_right", "gear_trough_door_right", "pylon_9", "launcher_9", "rack_9", "ejector_", "flap_leading_inner_right")),
	"main stroke": (over("oleo.right", 0, 0.45, 5, **DOWN), ("gear_right_oleo", "gear_right_wheel", "gear_right_link"), ("body", "gear_right_", "gear_wheel_door_right", "gear_leg_door_right", "gear_rim_door_right", "gear_trough_door_right")),
	"fold": (over("fold", 0, 1, 11, **{"trailing.right": 0.61, "aileron.right": 0.61}), ("wing_right", "flap_leading_outer_right", "flap_trailing_outer_right", "flap_aft_outer_right", "aileron_right", "pylon_10", "launcher_10", "rack_10", "pylon_11", "launcher_11", "rail_12", "tailplane_right"), ("body", "aft_new", "rudder_right", "flap_leading_inner_right", "flap_trailing_inner_right", "flap_aft_inner_right", "pylon_9", "launcher_9", "rack_9", "stabilator_right")),
}
FAR = 0.008          # pieces that a shift of this much parts only touch
# Pieces built to pass through one another: (part of one's name, part of the other's, the share of the sweep it holds for, why, and how deep at most where that is not any)
ALL, SHUT = (0, 1), (0, 0)
DESIGNED = (
	("stabilator_right/", "body/boom_1", ALL, "the tailplane's shaft and root turn inside the boom's recess"),
	("stabilator_right/hub_1", "body/aft_right", ALL, "the same, past the recess's edge"),
	("stabilator_right/blade_1", "body/aft_right", ALL, "the same"),
	("tailplane_right/arm_right", "stabilator_right/slot.pin", ALL, "the fold's lock pin in the tailplane's arms"),
	("flap_leading_outer_right/", "wing_right/wing_right", ALL, "the slat's heel turns in under the wing's skin, out of sight"),
	("flap_trailing_inner_right/flap_trailing_inner", "body/aft_right", ALL, "the flap's inner end slides inside the boom's shoulder"),
	("flap_trailing_", "flap_aft_", ALL, "the aft element rides on arms and links in slots in it"),
	("rudder_right/", "body/joint", ALL, "the middle hinge's fitting"),
	("rudder_right/rudder_right.hinge", "body/fin_right.hinge", ALL, "the hinge gap's two faces, 15 mm at full rudder, out of sight"),
	("speedbrake_actuator/jack", "speedbrake_rod/jack", ALL, "a jack's rod in its body"),
	("hook/pivot", "body/keel.cheek", ALL, "the hook's pivot in its cheeks"),
	("hook/", "body/uplock", SHUT, "the hook in its lock"),
	("probe/probe.strut", "body/probe.floor", ALL, "the probe's strut slides through the bay's floor"),
	("canopy/canopy.deck", "canopy_strut/canopy.strut", ALL, "the strut slides through its slot in the dome"),
	("canopy/", "body/canopy.seal", ALL, "the lid lies on its seal, and its tail draws past it under the skin"),
	("canopy/canopy", "body/cockpit_", ALL, "the lid's tail turns down past the seal, within 10 mm of the skin's edge", 0.04),
	("canopy/canopy", "cockpit/tub.after", ALL, "the same at the opening's rim, never its walls", 0.015),
	("canopy/canopy.pipe.collar", "cockpit/tub.pipe", SHUT, "the air pipe's two halves meet in the collar"),
	("canopy/canopy.deck.lip", "cockpit/tub.pipe", (0, 0.13), "the same, as they part"),
	("speedbrake/speedbrake.pin", "body/speedbrake.bay.wall", ALL, "the hinge's pins in the sides of the arms' slots"),
	("sensor/ball", "body/nose_right", ALL, "the ball stands in its well"),
	("gear_rim_door_right/", "body/main.well.right.wall", (0, 0.8), "the strip's cover turns in behind the nacelle's side, out of sight once open: guessed"),
	("gear_trough_door_right/", "body/main.well.right.wall", (0, 0.9), "the same"),
	("gear_wheel_door_right/", "body/main.well.right.wall", (0, 0.13), "the door's tab and back edge, inside the shut well"),
	("gear_leg_door_right/", "body/main.well.right.wall", ALL, "the door's hinge edge beside the wall, 25 mm"),
	("gear_leg_door_right/", "body/main.well.right.roof", ALL, "the door's hinge edge turns in the roof's corner"),
	("gear_leg_door_right/", "body/aft_right", ALL, "the door's hinge edge along the skin's, once open", 0.015),
	("gear_nose_door_right/neck", "body/nose.bay.wall", ALL, "the necks' hinges stand in the bay's wall"),
	("gear_nose_door_right/", "body/cockpit_right", ALL, "the door's hinge edge beside the skin's, 25 mm"),
	("gear_nose_door_right/edge", "body/nose.bay.wall", ALL, "the same at the bay's edge"),
	("gear_nose_strut/knuckle", "gear_nose_brace_rod/rod.eye", ALL, "the brace's foot on its pin"),
	("gear_nose_strut/web", "gear_nose_brace_rod/rod", ALL, "the same, between the knuckle's webs"),
	("gear_nose_strut/", "gear_nose_brace_rod/rod.1", SHUT, "the brace folded along the leg, in the shut bay"),
	("gear_nose_strut/cross.1", "body/nose.bay.wall", ALL, "the leg's trunnion in the bay's walls"),
	("gear_nose_brace/jack", "gear_nose_brace_rod/rod", ALL, "a jack's rod in its body"),
	("gear_nose_brace/jack", "body/nose.slot.wall", ALL, "the brace's root in the slot's end"),
	("gear_nose_brace/cover.side", "body/shoulder", ALL, "the cover's hinge end turns up inside the skin"),
	("gear_nose_brace/cover.side", "body/nose.slot.wall", ALL, "the same"),
	("gear_nose_steering/", "gear_nose_oleo/piston", ALL, "a piston in its cylinder"),
	("gear_nose_strut/", "gear_nose_oleo/piston", ALL, "the same"),
	("gear_nose_steering/trunnion", "launch_bar/bar", ALL, "the launch bar on its trunnion"),
	("gear_nose_oleo/axle", "gear_nose_wheel/hub", ALL, "an axle in its hubs"),
	("gear_nose_oleo/lug", "gear_nose_link_lower/link", ALL, "a torque link's fork on its lug"),
	("gear_nose_link_upper/knee", "gear_nose_link_lower/link", ALL, "the torque links' knee"),
	("gear_right_strut/", "gear_right_oleo/piston", ALL, "a piston in its cylinder"),
	("gear_right_strut/", "gear_right_link_upper/link", ALL, "the upper torque link and its hoses on the leg"),
	("gear_right_oleo/", "gear_right_link_lower/link", ALL, "the lower one on the axle's lug"),
	("gear_right_link_upper/", "gear_right_link_lower/link", ALL, "the torque links' knee and the hoses across it"),
	("gear_right_oleo/hose", "gear_right_strut/link.lug", ALL, "a slack hose beside the upper lug at full compression, 15 mm"),
	("gear_right_strut/hinge", "body/bearing", ALL, "the leg's hinge in its bearings"),
	("gear_right_wheel/", "body/main.well.right", SHUT, "the stowed wheel stands in the well's plain walls, behind shut doors"),
	("gear_right_oleo/axle", "body/main.well.right", SHUT, "the same for its axle"),
	("gear_right_strut/lug", "body/side.", SHUT, "the stowed leg's lug beside the box on the well's side, behind shut doors"),
	("wing_right/fold.knuckle", "body/fold.pin", ALL, "the fold's hinge"),
	("wing_right/wing_right", "pylon_10/", ALL, "the pylon's head in the wing"),
	("wing_right/wing_right", "pylon_11/", ALL, "the same"),
	("pylon_10/", "rack_10/", ALL, "the rack on the pylon"),
	("launcher_10/", "rack_10/", ALL, "the launcher or the rack is there, never both"),
)


def plain(name):
	# An island's part, without which of its faces it is
	return re.sub(r"(\.end\d|\.face\d|\.\d+\.\d+|\.[abrl])+$", "", str(name))


def pieces(node, part):
	# Its islands as they stand at rest: (node, name, triangles)
	names, corner = {}, look.parts.back(np.array(part.vertices))
	for f, island in zip(part.faces, part.islands):
		names.setdefault(plain(island), []).extend((f[0], f[i], f[i + 1]) for i in range(1, len(f) - 1))
	return [(node, k, corner[np.array(t)]) for k, t in names.items()]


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
		bottom = np.where(np.abs(bottom) < 1e-18, 1e-18, bottom)
		s, r = (vv * qu - uv * qv) / bottom, (uu * qv - uv * qu) / bottom
		hit = ok & (t > 1e-6) & (t < 1 - 1e-6) & (s > 1e-6) & (r > 1e-6) & (s + r < 1 - 1e-6)
		size = np.linalg.norm(n, axis=1)          # how deep the nearer end of the edge stands past the triangle's plane
		deep = np.minimum(t, 1 - t) * np.abs(slope) / np.where(size > 0, size, 1)
		out.append((hit & (deep > 0.003), p + d * t[:, None], deep))
	return out


def meeting(a, b):
	# (where, how deep) two sets of triangles pass through one another, or None
	low, high = np.maximum(a.min((0, 1)), b.min((0, 1))), np.minimum(a.max((0, 1)), b.max((0, 1)))
	if (low > high).any():
		return None
	near = lambda c: c[((c.max(1) >= low) & (c.min(1) <= high)).all(1)]
	a, b = near(a), near(b)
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
	if not sum(map(len, places)):
		return None
	places, deeps = np.vstack(places), np.concatenate(deeps)
	return places[deeps.argmax()], float(deeps.max())


WAYS = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if x or y or z], float)
WAYS = (WAYS / np.linalg.norm(WAYS, axis=1)[:, None])[np.argsort(np.abs(WAYS).sum(1), kind="stable")]


def parted(a, b):
	# How far one must move, whichever way is shortest, for the two to part: their depth in one another, up to 0.1
	for r in (0.008, 0.015, 0.025, 0.04, 0.06):
		if any(meeting(a + way * r, b) is None for way in WAYS):
			return r
	return 0.1


def sweep(name, nodes, joints):
	poses, movers, others = SWEEPS[name]
	own = lambda which: [n for n in nodes if nodes[n].faces and any(n.startswith(w) for w in which) and not n.endswith("_left") and not n.startswith("gear_left")]
	moving = [p for n in own(movers) for p in pieces(n, nodes[n])]
	still = [p for n in own(others) if n not in own(movers) for p in pieces(n, nodes[n])]
	if not moving or not still and len(moving) < 2:
		raise ValueError(f"{name}: nothing to sweep")
	found, rested = {}, {}
	for k, pose in enumerate(poses):
		of = look.places(joints, pose)
		stand = lambda p: of(p[0] if p[0] in joints else None)
		stood = [p[2] @ stand(p)[0].T + stand(p)[1] for p in moving + still]
		low, high = np.array([c.min((0, 1)) for c in stood]), np.array([c.max((0, 1)) for c in stood])
		for i in range(len(moving)):
			for j in np.flatnonzero(((low <= high[i]) & (high >= low[i])).all(1)):
				if j <= i:
					continue
				a, b = moving[i], (moving + still)[j]
				if a[0] == b[0]:
					continue
				ta, tb = stand(a), stand(b)          # two that ride together are judged once
				now = ta[0].T @ tb[0], ta[0].T @ (tb[1] - ta[1])
				if (i, j) in rested and np.allclose(now[0], rested[i, j][0], atol=1e-6) and np.allclose(now[1], rested[i, j][1], atol=1e-6):
					continue
				rested[i, j] = now
				names = f"{a[0]}/{a[1]}", f"{b[0]}/{b[1]}"
				share = k / max(len(poses) - 1, 1)
				if any(p - 1e-6 <= share <= q + 1e-6 and any(x in names[m] and y in names[1 - m] for m in (0, 1)) for x, y, (p, q), _, *most in DESIGNED if not most):
					continue
				met = meeting(stood[i], stood[j])
				if met:
					was = found.setdefault(names, {"poses": [], "deep": 0.0})
					was["poses"].append(k)
					if met[1] > was["deep"]:
						was.update(deep=met[1], at=met[0], pose=k, stood=(stood[i], stood[j]))
	found = {k: v | {"deep": parted(*v["stood"])} for k, v in found.items()}
	least = lambda a, b: max([FAR] + [most[0] for x, y, _, _, *most in DESIGNED if most and any(x in p and y in q for p, q in ((a, b), (b, a)))])
	found = {k: v for k, v in found.items() if v["deep"] > least(*k)}
	print(f"{name}: {len(moving)} moving pieces against {len(still)}, {len(found)} pairs meet")
	for (a, b), v in sorted(found.items(), key=lambda kv: -kv[1]["deep"]):
		print("  %-46s %-46s %3.0f mm at pose %d of %d (%d to %d), by %s" % (a[:46], b[:46], v["deep"] * 1000, v["pose"], len(poses), v["poses"][0], v["poses"][-1], np.round(v["at"], 3).tolist()))
	sys.stdout.flush()
	return found


def main():
	nodes, joints = look.built()
	sys.exit(sum(len(sweep(name, nodes, joints)) for name in sys.argv[1:] or SWEEPS) > 0)


if __name__ == "__main__":
	main()
