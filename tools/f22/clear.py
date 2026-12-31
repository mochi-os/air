# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Sweeps what moves through its travel and names every pair of pieces that pass through one another, without Blender. Inches,
# in exterior.py's frame. The starboard side stands for both. After the J-20's.
#
# usage: python3 -B clear.py [SWEEP ...]
#   prints each pair that meets, where in the sweep, and how far one stands in the other
import json
import os
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
ASSETS = Path(os.environ.get("ASSETS") or HERE.parents[1] / "web" / "src" / "assets")      # a build machine is sent the rounds apart
import look  # noqa: E402
import mesh  # noqa: E402
import model as verify  # noqa: E402
import rig  # noqa: E402

DOWN = {"gear.doors": 1.0, "gear.nose": 1.0, "gear.main": 1.0}
MAIN = {"bay.main.right": 1.0, "bay.main.left": 1.0}
over = lambda drive, a, b, count, **held: [held | {drive: float(v)} for v in np.linspace(a, b, count)]
deg = np.radians
# What each sweep poses, the nodes that move and those they may not meet; `rounds` hangs missiles on the launchers
SWEEPS = {
	"main bay": (over("bay.main.right", 0, 1, 9), ("bay_main_right",), ("airframe", "launcher_", "bay_side_right"), False),
	"side bay": (over("bay.side.right", 0, 1, 7), ("bay_side_right",), ("airframe", "launcher_side", "bay_main_right"), False),
	"main rounds": ([{}, *over("launcher.4", 0, 1, 5, **MAIN), *over("launcher.5", 0, 1, 5, **MAIN), *over("launcher.6", 0, 1, 5, **MAIN)], ("launcher_main_4", "launcher_main_5", "launcher_main_6"), ("airframe", "bay_", "launcher_main"), True),
	"side round": ([{}, *over("launcher.side.right", 0, 1, 7, **{"bay.side.right": 1.0})], ("launcher_side_right",), ("airframe", "bay_"), True),
	"nose gear": ([{"gear.doors": v} for v in (0.0, 0.5)] + over("gear.nose", 0, 1, 13, **{"gear.doors": 1.0}), ("gear_nose", "nose_"), ("airframe", "gear_nose", "nose_"), False),
	"nose stroke": (over("oleo.nose", 0, 0.20, 5, **DOWN) + over("steering", -1.2, 1.2, 7, **DOWN), ("gear_nose", "nose_"), ("airframe", "gear_nose", "nose_"), False),
	"main gear": (over("gear.main", 0, 1, 21), ("gear_right", "gear_main_right", "right_"), ("airframe", "wing_right", "gear_right", "gear_main_right", "right_"), False),
	"main stroke": (over("oleo.right", 0, 0.17, 5, **DOWN), ("gear_right", "right_"), ("airframe", "gear_right", "gear_main_right", "right_"), False),
	"slat": (over("slat", 0, deg(40), 6), ("flap_leading_right", "flap_leading_outer_right"), ("airframe", "wing_right", "wing_outer_right"), False),
	"trailing": ([{"trailing.right": deg(a), "aileron.right": deg(b), "stabilator.right": deg(c)} for a in (-20, 0, 35) for b in (-25, 0, 25) for c in (-30, 0, 20)], ("flaperon_right", "flaperon_outer_right", "aileron_right", "tailplane_right"), ("airframe", "wing_right", "wing_outer_right", "flaperon_right", "flaperon_outer_right", "aileron_right", "tailplane_right"), False),
	"stores": ([{}, *({"gear.main": v} for v in (0.25, 0.5, 0.75, 1.0)), {"slat": deg(40)}, {"trailing.right": deg(35)}, {"trailing.right": deg(-20)}, {"bay.side.right": 1.0, "bay.main.right": 1.0}], ("pylon_right", "tank_right"), ("airframe", "wing_right", "wing_outer_right", "gear_main_right", "gear_right", "right_", "flap_leading_", "flaperon_right", "flaperon_outer_right", "bay_", "launcher_side_right", "pylon_right"), False),
	"rudder": (over("rudder.right", deg(-30), deg(30), 7), ("rudder_right",), ("airframe",), False),
	"nozzle": ([{"vector.right": deg(a), "nozzle": b} for a in (-20, 0, 20) for b in (0, 0.5, 1)], ("nozzle_right", "vector_right"), ("airframe", "nozzle_right"), False),
	"canopy": (over("canopy", 0, 1, 13), ("canopy",), ("airframe", "cockpit", "pilot"), False),
	"doors": ([{"receptacle": v, "gun": v, "intake.bleed": v, "intake.bypass": v} for v in (0, 0.25, 0.5, 0.75, 1)], ("receptacle_door", "gun_door", "intake_"), ("airframe", "receptacle_door"), False),
}
FAR = 0.3          # pieces that a shift of this much parts only touch
# Pieces built to pass through one another: (part of one's name, part of the other's, why)
DESIGNED = (
	("launcher.rod", "launcher.stage", "the launcher's rods run in their stages"), ("launcher.rod", "launcher.sleeve", "and sleeves"), ("launcher.stage", "launcher.sleeve", "and these in theirs"),
	("launcher.body", "launcher.sleeve", "the sleeves stand inside the launcher"), ("launcher.body", "launcher.stage", "with the stages"), ("launcher.rod", "launcher.housing", "through the housing"), ("launcher.stage", "launcher.housing", "through the housing"),
	("launcher.rod", "bay.main.roof", "and the bay's roof"), ("launcher.stage", "bay.main.roof", "and the bay's roof"),
	("nose.case", "nose.piston", "the leg slides in its case"), ("nose.collar", "nose.piston", "and through the steering collar"), ("nose.arm", "nose.piston", "the arms' foot on the case"),
	("nose.trunnion", "nose.bay", "its pins stand in the bay's sides"), ("nose.arm", "nose.bay.walls", "with the arms' heads"), ("nose.strut", "nose.bay.walls", "and the struts'"),
	("nose.jack", "nose.jack", "the jack's rod, eye and lug"), ("nose.case", "nose.jack.eye", "on the case"), ("nose.link", "nose.link", "the links' pins"), ("nose.link", "nose.cuff", "and the lower one's foot"), ("nose.link.arm", "nose.motor", "the collar's arms round the motor"),
	("main.case", "main.piston", "the leg slides in its case"), ("main.brace", "main.piston", "its braces' feet on the case"), ("main.jack", ".jack", "the jacks' rods, eyes and pins"), ("_outer.jack", "_outer.jack", "the same"), ("main.outer.foot", "_outer.jack", "the strut's foot on the door"), ("right.jack", "right.jack", "the same"),
	("main.link", "main.link", "the links' pins and lugs"), ("main.foot", "main.link", "on the foot"), ("main.case", "main.link", "and the case"), ("nose.strut", "nose.piston", "the struts' feet on the case"), ("nose.case", "nose.link.arm", "the collar's arms round the case"),
	("pylon_right/", "/wing.", "the pylon's head stands in the wing"), ("pylon_right/", "tank_right.post", "its hook holds the tank's post"), ("pylon_right/", "tank_right.skin", "its pads and bows bear on the tank"),
	("canopy.jack", "frame.cross", "the canopy's jack turns on it"), ("canopy.jack.screw", "canopy.jack.sleeve", "its screw runs in its sleeve"), ("canopy.jack.screw", "canopy.jack.body", "and its body"), ("canopy.jack.sleeve", "canopy.jack.body", "as the sleeve does"), ("canopy.jack.pin", "canopy.jack.lug", "and the pin through its lug"),
	("rail.", "rail.root", "the side rail turns in its root"), ("rail.", "rail.jack", "and its jack holds it"),
	("bay.arm", "bay.tube", "the arms ride the tube that turns the leaf"), ("bay.knuckle", "bay.", "the leaves' joint"), ("bay.knuckle", "cowl", "its lugs let into the leaves"), ("bay.bearing", "bay.bracket", "one piece"),
)
# Contacts too slight to show, each held to its most: (part of one's name, part of the other's, inches, why)
BRUSHES = (
	("nose.lamp", "nose.jack", 2.0, "the stowed lamps' bar, behind shut doors"), ("nose.link", "nose.door", 2.0, "at full steering lock"), ("nose.link", "front.", 2.0, "the same"), ("nose.case", "nose.jack", 0.6, "stowed"), ("nose.door", "front.", 1.5, "the doors' edges tuck in past the skin's, as dvids6158900 shows"), ("front.", "front.", 1.5, "the same"), ("front.", "cowl", 0.6, "their aft corners"), ("nose.door", "cowl", 0.6, "the same"), ("front.", "diverter", 0.6, "the same"), ("nose.door", "diverter", 0.6, "the same"),
	("main.outer", "_outer.jack", 1.0, "the strut's foot as the door swings widest"), ("main.outer", "wing.heel", 0.6, "its hinge corner"), ("main.gusset", "main.bay", 1.0, "its arms past the opening's edge"), ("main.gusset", "wing.heel", 0.6, "the same"), ("main.gusset", "tyre", 0.6, "over the stowed tyre's shoulder"), ("main.leg", "main.foot", 0.6, "its door past the leg's foot, unloaded"), ("main.leg", "main.piston", 0.6, "the same"), ("cowl", "main.foot", 0.6, "the same"), ("main.leg", "main.hose", 0.6, "the same"), ("wing.heel", "wing.inner", 0.6, "the hanging door's edge"),
	("main.outer", "wing.inner", 1.0, "its edge against the wing as it hangs"), ("_outer.jack", "wing.heel", 0.6, "beside the opening's corner"), ("main.outer", "main.bay", 0.6, "its corners in the well's"), ("_outer.jack", "main.bay", 0.6, "its strut past the well's edge"), ("main.brace", "main.bay", 0.6, "beside the opening's aft corner"),
	("canopy.", "top.", 0.6, "the frame's aft edge against its seal as it slides back"), ("canopy.", "sill.", 1.0, "the frame's aft edge as it starts to turn, inside the seal"), ("canopy.", "deck.", 1.0, "the same"), ("rudder.", "fin.stub", 1.0, "its swept hinge carries its foot down at full travel"),
	("leading.", "wing.", 1.0, "the slat's inner end past 30 degrees"), ("nozzle.flap", "nozzle.plate", 0.6, "the flap's sides on the walls"), ("bulge.", "wing.", 1.5, "behind the actuators' fairings at full travel"),
	("flaperon.", "bulge.", 1.5, "the same"), ("aileron.", "bulge.", 1.5, "the same"), ("bypass.", "top.", 0.6, "the louvres' corners"), ("bypass.", ".wall", 0.6, "the foremost louvre's hinge edge, turning in under the skin ahead of it"), ("top.", "top.", 0.6, "the same"),
	("side.upper", "cowl", 0.85, "the door's aft corner, turning on a hinge that slants to its edge"), ("side.lower", "cowl", 0.65, "the same"), ("side.lower", "side.bay", 0.4, "the same"),
)


class Piece:
	# One island of a node as it stands at rest: its triangles
	def __init__(self, node, name, corner):
		self.node, self.name, self.corner = node, name, corner


def plain(name):
	# An island's part, without which of its faces it is
	return re.sub(r"(\.end\d|\.face\d|\.\d+\.\d+|\.[ab])$", "", name)


def pieces(node, part, vertices):
	names = {}
	for f, island in zip(part.faces, part.islands):
		names.setdefault(plain(island), []).extend((f[0], f[i], f[i + 1]) for i in range(1, len(f) - 1))
	return [Piece(node, k, vertices[np.array(t)]) for k, t in names.items()]


def through(a, b):
	# The places where the edges of triangles a pass through triangles b, pairs of rows already matched
	out = []
	for i in range(3):
		p, d = a[:, i], a[:, (i + 1) % 3] - a[:, i]
		u, v = b[:, 1] - b[:, 0], b[:, 2] - b[:, 0]
		n = np.cross(u, v)
		slope = (n * d).sum(1)
		ok = np.abs(slope) > 1e-9
		t = np.where(ok, (n * (b[:, 0] - p)).sum(1) / np.where(ok, slope, 1), -1)
		q = p + d * t[:, None] - b[:, 0]
		uu, uv, vv, qu, qv = (u * u).sum(1), (u * v).sum(1), (v * v).sum(1), (q * u).sum(1), (q * v).sum(1)
		bottom = uu * vv - uv * uv
		bottom = np.where(np.abs(bottom) < 1e-12, 1e-12, bottom)
		s, r = (vv * qu - uv * qv) / bottom, (uu * qv - uv * qu) / bottom
		hit = ok & (t > 1e-6) & (t < 1 - 1e-6) & (s > 1e-6) & (r > 1e-6) & (s + r < 1 - 1e-6)
		size = np.linalg.norm(n, axis=1)          # how deep the nearer end of the edge stands past the triangle's plane
		deep = np.minimum(t, 1 - t) * np.abs(slope) / np.where(size > 0, size, 1)
		out.append((hit & (deep > 0.1), p + d * t[:, None], deep))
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
	if not sum(map(len, places)):
		return None
	places, deeps = np.vstack(places), np.concatenate(deeps)
	return places[deeps.argmax()], float(deeps.max())


WAYS = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if x or y or z], float)
WAYS = WAYS[np.argsort(np.abs(WAYS).sum(1))] / np.linalg.norm(WAYS[np.argsort(np.abs(WAYS).sum(1))], axis=1)[:, None]


def parted(a, b):
	# How far one must move, whichever way is shortest, for the two to part: their depth in one another. Inches, up to 4
	for r in (0.3, 0.6, 1.0, 1.5, 2.0, 3.0):
		if any(meeting(a + way * r, b) is None for way in WAYS):
			return r
	return 4.0


def outline(kind):
	# A round as the game's own model draws it: its length and radius, how far aft of the nose it hangs, and each wing's and tail
	# fin's root and tip ends with their distances from the axis, in inches. Its hangers lie in the launcher and are left out
	document = json.loads((ASSETS / f"{kind}.json").read_text())
	points = document["points"]
	model = verify.Model(str(ASSETS / f"{kind}.glb"))
	posed = verify.pose(verify.joints(document), {})
	parts = {}
	for material in {name for one in model.meshes for _, name in one}:
		for node, tris in model.parts(posed, materials=[material]).items():
			parts.setdefault(node, []).append(np.asarray(tris).reshape(-1, 3))
	fins = []
	for word in ("wing_upper_right", "fin_upper_right"):
		v = np.concatenate(parts[word])
		at, out = (points["nose"][0] - v[:, 0]) / 0.0254, np.hypot(v[:, 1], v[:, 2]) / 0.0254
		root, tip = out < out.min() + 0.4, out > out.max() - 0.4
		fins.append(((at[root].min(), out.min()), (at[root].max(), out.min()), (at[tip].max(), out.max()), (at[tip].min(), out.max())))
	return points["length"] / 0.0254, points["diameter"] / 0.0508, (points["nose"][0] - points["mount"][0]) / 0.0254, fins


def rounds(model):
	# A missile on each launcher, drawn in place at rest: a body and its two sets of fins at 45 degrees
	kinds = {kind: outline(kind) for kind in sorted({seat["kind"] for seat in model.points["seats"].values()})}
	made = {}
	for node, seat in model.points["seats"].items():
		long, radius, lug, fins = kinds[seat["kind"]]
		part = mesh.Part()
		forward, up = seat["forward"] / np.linalg.norm(seat["forward"]), seat["up"] / np.linalg.norm(seat["up"])
		out = np.cross(forward, up)
		nose = seat["mount"] + forward * lug - up * radius
		a = np.linspace(0, 2 * np.pi, 16, endpoint=False)
		ring = lambda d, r: nose - forward * d + r * (np.cos(a)[:, None] * up + np.sin(a)[:, None] * out)
		mesh.loft(part, "round.body", np.array([ring(d, r) for d, r in ((0.0, 0.05), (4.0, radius * 0.5), (14.0, radius), (long, radius))]), "dark", closed=True)
		for k, corners in enumerate(fins):
			for q in range(4):
				t = np.pi / 4 + q * np.pi / 2
				w = np.cos(t) * up + np.sin(t) * out
				card = [nose - forward * d + w * r for d, r in corners]
				part.add(card, [[0, 1, 2, 3]], "dark", [[(0, 0)] * 4], f"round.fin.{k}", q)
		made[node] = pieces(node, part, np.array(part.vertices))
	return made


def sweep(name, model, vertices, joints, hung):
	poses, movers, others, loaded = SWEEPS[name]
	own = lambda which: [n for n in vertices if model.parts[n].faces and any(n.startswith(w) for w in which)]
	moving = [p for n in own(movers) for p in pieces(n, model.parts[n], vertices[n])] + ([p for n in own(movers) for p in hung.get(n, [])] if loaded else [])
	still = [p for n in own(others) if n not in own(movers) for p in pieces(n, model.parts[n], vertices[n])] + ([p for n in own(others) if n not in own(movers) for p in hung.get(n, [])] if loaded else [])
	found, rested = {}, {}
	for k, pose in enumerate(poses):
		motions = {}
		stand = lambda p: rig.chained(joints, p.node, lambda j: pose.get(j.get("drive"), 0.0), motions)
		stood = []
		for p in moving + still:
			turn, shift = stand(p)
			stood.append((p, p.corner @ turn.T + shift))
		box = [(c.min((0, 1)), c.max((0, 1))) for _, c in stood]
		for i in range(len(moving)):
			for j in range(i + 1, len(stood)):
				a, b = stood[i][0], stood[j][0]
				if a.node == b.node or (box[i][0] > box[j][1]).any() or (box[i][1] < box[j][0]).any():
					continue
				ta, tb = stand(a), stand(b)          # two that ride together are judged once
				if k and np.allclose(ta[0].T @ tb[0], rested.get((i, j), (9,))[0], atol=1e-6) and np.allclose(ta[0].T @ (tb[1] - ta[1]), rested[i, j][1], atol=1e-5):
					continue
				rested[i, j] = ta[0].T @ tb[0], ta[0].T @ (tb[1] - ta[1])
				met = meeting(stood[i][1], stood[j][1])
				if met:
					was = found.setdefault((f"{a.node}/{a.name}", f"{b.node}/{b.name}"), {"poses": [], "deep": 0.0})
					was["poses"].append(k)
					if met[1] > was["deep"]:
						was.update(deep=met[1], at=met[0], pose=k, stood=(stood[i][1], stood[j][1]))
	made = lambda a, b: any((x in a and y in b) or (x in b and y in a) for x, y, _ in DESIGNED)
	slight = lambda a, b, deep: any(deep <= most and ((x in a and y in b) or (x in b and y in a)) for x, y, most, _ in BRUSHES)
	found = {k: v | {"deep": parted(*v["stood"])} for k, v in found.items() if not made(*k)}
	found = {k: v for k, v in found.items() if v["deep"] > FAR and not slight(*k, v["deep"])}
	print(f"{name}: {len(moving)} moving pieces against {len(still)}, {len(found)} pairs meet")
	for (a, b), v in sorted(found.items(), key=lambda kv: -kv[1]["deep"])[:40]:
		print("  %-54s %-54s %4.1f in at pose %d of %d (%d to %d), by %s" % (a[:54], b[:54], v["deep"], v["pose"], len(poses), v["poses"][0], v["poses"][-1], np.round(v["at"], 1)))
	sys.stdout.flush()
	return found


def main():
	model = look.assembled()
	vertices, joints = rig.rest(model.parts, model.joints)
	hung = rounds(model)
	bad = sum(bool(sweep(name, model, vertices, joints, hung)) for name in sys.argv[1:] or SWEEPS)
	sys.exit(1 if bad else 0)


if __name__ == "__main__":
	main()
