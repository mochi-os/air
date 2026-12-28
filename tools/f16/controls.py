# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Whether check.py would notice: each fault here is made alone in a copy of a
# built model as the check reads it, and the row it belongs to has to fail. The
# unbroken model goes first: a row that fails already proves nothing.
#
# usage: python3 -B controls.py MODEL.glb MODEL.json [--plus] [--only GROUP,...]     exits 1 if a fault passes
import copy, json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aft  # noqa: E402
import check  # noqa: E402


def moved(node, by, where=None):
	# A node's faces moved by inches FS, BL, WL; where: only those whose every corner it holds for
	def fault(parts, _):
		if node in parts:
			pick = where(parts[node]).all(1) if where else np.ones(len(parts[node]), bool)
			assert pick.any(), f"{node}: nothing to move"
			parts[node] = np.where(pick[:, None, None], parts[node] + np.array(by, float), parts[node])
	return fault, None


def holed(node, where):
	def fault(parts, _):
		if node in parts:
			gone = where(parts[node]).all(1)
			assert gone.any(), f"{node}: nothing to cut"
			parts[node] = parts[node][~gone]
	return fault, None


def written(change):
	return None, change


def place(*path, by):
	# A place in the points file moved by metres
	def change(document):
		entry = document["points"]
		for k in path[:-1]:
			entry = entry[k]
		assert path[-1] in entry, path
		entry[path[-1]] = (np.array(entry[path[-1]], float) + by).tolist()
	return written(change)


def lowered(station, name):
	# A round let down off its rail, along its own up
	def change(document):
		seat = document["points"]["hardpoints"][station]["rounds"][name]
		seat["mount"] = (np.array(seat["mount"]) - 0.05 * np.array(seat["up"])).tolist()
	return written(change)


def joint(change):
	return written(lambda d: change(d["joints"]))


def unkeyed(joints):
	name = next(k for k, j in sorted(joints.items()) if len(j.get("keys", ())) > 1)
	joints[name]["keys"] = joints[name]["keys"][::-1]


box = lambda s, b, w: lambda t: (t[..., 0] > s[0]) & (t[..., 0] < s[1]) & (t[..., 1] > b[0]) & (t[..., 1] < b[1]) & (t[..., 2] > w[0]) & (t[..., 2] < w[1])

# (group, the row's beginning, what is done)
def ring(t, fore, rear, inner, outer):
	# The corners between two stations and two radii of the nozzle's axis
	r = np.hypot(t[..., 1], t[..., 2] - aft.middle(t[..., 0]))
	return (t[..., 0] > fore) & (t[..., 0] < rear) & (r > inner) & (r < outer)


def scaled(node, by, where):
	# Faces drawn in toward the nozzle's axis, or let out from it
	def fault(parts, _):
		if node in parts:
			pick = where(parts[node]).all(1)
			assert pick.any(), f"{node}: nothing to draw in"
			middle = np.array([0, 0, 99.0])
			scale = np.array([1, by, by])
			parts[node] = np.where(pick[:, None, None], (parts[node] - middle) * scale + middle, parts[node])
	return fault, None


def shut(parts, _):
	# The tailpipe closed by a flat disc ahead of the liner's rim, as it first was
	if "airframe" in parts:
		a = np.linspace(0, 2 * np.pi, 25)
		rim = np.stack([np.full(25, 505.0), 18.2 * np.cos(a), 99.2 + 18.2 * np.sin(a)], -1)
		disc = np.stack([rim[:-1], rim[1:], np.broadcast_to([500.0, 0, 99.2], (24, 3))], 1)
		parts["airframe"] = np.concatenate([parts["airframe"], disc])


def relit(node, by):
	# A wing's piece whose shading turns by so much of what it should as it bends
	def fault(rest, move, normal, turn):
		return rest, move, normal, turn * by
	fault.node = node
	return None, None, fault


capped = shut, None
FAULTS = [
	("shape", "nose probe's tip", moved("airframe", (-1.5, 0, 0), lambda t: t[..., 0] < 0)),
	("shape", "length", moved("airframe", (6, 0, 0), lambda t: (t[..., 0] > 400) & (t[..., 2] > 215))),
	("shape", "span", moved("rail_9", (0, 3, 0))),
	("shape", "fin tip over", moved("airframe", (0, 0, 14), lambda t: (t[..., 0] > 400) & (t[..., 2] > 215))),
	("shape", "wing's leading", moved("flap_leading_outer_left", (-1.5, 0, 0))),
	("shape", "wing's trailing", moved("flaperon_right", (1.5, 0, 0))),
	("shape", "tailplane's leading", moved("stabilator_right", (-2, 0, 0))),
	("shape", "tailplane's trailing", moved("stabilator_left", (1.5, 0, 0))),
	*(("pairs", f"{k}:", moved(k, (0, 0, 0.3))) for k in ("wing_right", "wing_outer_right", "flap_leading_outer_right", "flaperon_right", "flaperon_outer_right", "gear_right_door", "pylon_7", "tank_6")),
	("legs", "gear_nose_wheel: waterline", moved("gear_nose_wheel", (0, 0, 1.5))),
	("legs", "gear_left_wheel: station", moved("gear_left_wheel", (1.5, 0, 0))),
	("legs", "main tyres level", moved("gear_left_wheel", (0, 0, 0.2))),
	("rigged", "joints without a node", joint(lambda j: j.update(ghost=dict(next(iter(j.values())))))),
	("rigged", "axes", joint(lambda j: next(v for v in j.values() if "axis" in v).update(axis=[0, 0, 2]))),
	("rigged", "keys", joint(unkeyed)),
	("rigged", "joints on one side", joint(lambda j: j.pop("gear_right_door"))),
	("rigged", "conformal tanks", joint(lambda j: j.pop("conformal_left") if "conformal_left" in j else j.update(conformal_left=dict(j["gear_left_door"])))),
	("closed", "at rest: parts seen from behind", holed("airframe", box((300, 330), (-60, 60), (108, 200)))),
	("closed", "laden: parts seen from behind", holed("wing_outer_left", box((300, 390), (-170, -60), (99.6, 120)))),
	("closed", "at rest: parts seen outside the doors", moved("gear_right_wheel", (0, 0, -25))),
	("closed", "at rest: parts seen outside the skin", moved("pilot", (0, 0, 25))),
	("closed", "gear down: parts seen from behind", holed("gear_nose_wheel", lambda t: t[..., 1] > 0)),
	("places", "right axle's", place("gear", "right", "axle", by=(0.04, 0, 0))),
	("places", "ground", written(lambda d: d["points"].update(ground=d["points"]["ground"] - 0.02))),
	("places", "the gun's muzzle", place("gun", "muzzle", by=(0, 0.05, -0.05))),
	("places", "lines ahead of the gun", place("gun", "muzzle", by=(0, -0.0235, 0.0267))),      # back in the hollow of its port
	("places", "glass over the eye", place("eye", by=(0, 0.2, 0))),
	*(("loaded", f"{k}_{w}:", relit(f"{k}_{w}", by)) for k, by in (("wing", 0), ("wing_outer", 0.7)) for w in ("left", "right")),
	("torn", "left: parts of the wing", written(lambda d: d["points"]["sheds"].update(left="rail_1"))),
	("torn", "right: what is left", moved("flaperon_right", (0, 0.2, 0))),
	("torn", "right: what falls", moved("flap_leading_outer_right", (0, -0.2, 0))),
	*(("torn", f"{word}: parts of {what} seen", holed(node, lambda t: (np.abs(np.abs(t[..., 1]) - 81.564) < 0.02).all(1, keepdims=True).repeat(3, 1))) for word, what, node in (("left", "the jet", "wing_left"), ("right", "the piece", "wing_outer_right"), ("right", "the jet", "flaperon_right"), ("left", "the piece", "flap_leading_outer_left"))),
	("vitals", "engines there", written(lambda d: d["points"]["vitals"]["engines"].clear())),
	*(("vitals", f"{kind} {k}: places outside", place("vitals", kind, i, "b", by=by)) for kind, k, i, by in (("engines", 0, 0, (0, 0.2, 0)), ("tanks", 0, 0, (0, 0.2, 0)), ("tanks", 2, 2, (0, 0.15, 0)), ("tanks", 5, 5, (0, 0.03, 0)), ("belts", 0, 0, (0, 0, 0.5)))),
	*(("vitals", f"tanks {k}: places in the duct", place("vitals", "tanks", k, "b", by=by)) for k, by in ((0, (0, -0.15, 0)), (1, (0, 0, 0.25)))),
	("vitals", "one in another", place("vitals", "belts", 0, "b", by=(-0.6, 0, 0))),
	("vitals", "left leg's foot", place("vitals", "legs", 1, "b", by=(0, 0.1, 0))),
	("vitals", "nose leg's head", place("vitals", "legs", 0, "a", by=(0.3, 0, 0))),
	("tailpipe", "the turbine's blades", holed("airframe", lambda t: ring(t, 461, 463.5, 6.5, 13.1) & (t[..., 1:2].mean(1, keepdims=True)[..., 0] > 0))),
	("tailpipe", "the flameholder's arms outside", holed("airframe", lambda t: ring(t, 474, 476.5, 12.5, 15.3) & (t[..., 1].mean(1, keepdims=True) > 11))),
	("tailpipe", "its arms inside", holed("airframe", lambda t: ring(t, 474, 476.5, 5.9, 11.1) & (t[..., 1].mean(1, keepdims=True) > 6))),
	("tailpipe", "the longer of them", holed("airframe", lambda t: ring(t, 474, 476.5, 5.9, 11.1) & (np.hypot(t[..., 1], t[..., 2] - 98.6).min(1, keepdims=True) < 6.2) & (t[..., 1].mean(1, keepdims=True) > 0))),
	("tailpipe", "its ring's outer edge", moved("airframe", (-3, 0, 0), lambda t: ring(t, 473, 476.5, 10.8, 12.8))),
	("tailpipe", "its ring's inner edge", scaled("airframe", 0.97, lambda t: ring(t, 473, 476.5, 10.8, 11.9))),
	("tailpipe", "the liner's rim", scaled("airframe", 0.95, lambda t: ring(t, 519, 521.5, 18, 19.2))),
	("tailpipe", "the turbine's hub", holed("airframe", lambda t: ring(t, 459, 465, 6.7, 9.95) & (np.hypot(t[..., 1], t[..., 2] - 98.4).max(1, keepdims=True) > 9))),
	("tailpipe", "how far ahead", capped),
	("tailpipe", "the liner's step", scaled("airframe", 1.03, lambda t: ring(t, 515, 521.0, 18, 18.7))),
	("ledger", "guesses", None),
]


def broken(built, fault, change, relit=None):
	other = copy.copy(built)
	if relit:
		other.lit = {k: relit(*v) if k == relit.node else v for k, v in check.lit(built.path).items()}
	if change:
		other.document = copy.deepcopy(built.document)
		change(other.document)
	if fault:
		def parts(drives=None, only=None):
			out = dict(built.parts(drives, only))
			fault(out, only)
			return out
		other.parts = parts
	return other


def main():
	arguments, plus = [a for a in sys.argv[1:] if a != "--plus"], "--plus" in sys.argv
	only = None
	if "--only" in arguments:
		i = arguments.index("--only")
		only = arguments[i + 1].split(",")
		del arguments[i : i + 2]
	built = check.Built(arguments[0], json.loads(Path(arguments[1]).read_text()), plus)
	lights = [("places", f"{k} off", place("lights", k, "position", by=(0, 0.1, 0))) for k in built.document["points"]["lights"]]
	rounds = [("places", f"{r}: its round", lowered(s, r)) for s, h in built.document["points"]["hardpoints"].items() for r in h.get("rounds", {})]
	faults, missed, whole = [f for f in FAULTS + lights + rounds if not only or f[0] in only], 0, {}
	if not faults:
		sys.exit("no such group")
	good = lambda rows, name: [abs(m - e) <= slack for what, e, m, slack in rows if what.startswith(name)]
	for group, row, fault in faults:
		if group not in whole:
			whole[group] = check.GROUPS[group](built)
		before = good(whole[group], row)
		if fault is None:
			kept = check.GUESSES.pop("flex.py")
			after = good(check.GROUPS[group](), row)
			check.GUESSES["flex.py"] = kept
		else:
			after = good(check.GROUPS[group](broken(built, *fault)), row)
		word = "NO SUCH ROW" if len(before) != 1 or len(after) != 1 else "FAILS UNBROKEN" if not before[0] else "PASSED BROKEN" if after[0] else "ok"
		missed += word != "ok"
		print(f"{word:15}{group}: {row}", flush=True)
	print(f"{len(faults)} faults, {missed} not caught")
	sys.exit(bool(missed))


if __name__ == "__main__":
	main()
