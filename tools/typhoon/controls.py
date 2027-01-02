# Typhoon: does every check fail on what it is for? Each fault is put into a copy of the built model as it is read, one at a time
#
# controls.py typhoon.glb typhoon.json [--only GROUP,GROUP]     (or a missile's)
#
# Each case names the row it must turn to FAIL; the model without a fault must pass that row first. The all-round looks are cut
# down to the ways a fault shows from, which is all a fault needs.
import copy
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parent)]
import numpy as np

import check

NONE = lambda name, p: p
ROUND = ("closed", "behind")     # the groups that look from all round


class Broken(check.Built):
	# The built model with its parts moved by bend(node, triangles) -> triangles, and its points file edited
	def __init__(self, whole, bend=NONE, edit=None, only=None):
		self.model, self.origin = whole.model, whole.origin
		self.document = copy.deepcopy(whole.document)
		if edit:
			edit(self)
		self.joints, self.bend, self.only = check.verify.joints(self.document), bend, only
		self.moved = 0

	def parts(self, drives=None, glass=True, only=None):
		out = super().parts(drives, glass, only)
		if self.only and only != self.only:
			return out
		new = {k: self.bend(k, v) for k, v in out.items()}
		self.moved += sum(new[k] is not out[k] and not np.array_equal(new[k], out[k]) for k in out)
		return new


def shift(nodes, by, where=None):
	nodes = (nodes,) if isinstance(nodes, str) else nodes

	def bend(name, p):
		if not any(name.startswith(n) for n in nodes):
			return p
		if where is None:
			return p + np.array(by, float)
		return np.where(where(p)[..., None], p + np.array(by, float), p)
	return bend


def fairing(side, by):
	# The root's fairing alone moved, out or down: what of the wing lies inside its photographed edge
	line = np.array([k for k in check.FACTS["shape"]["root"]["shelf"]["line"]], float)

	def bend(name, p):
		if name != ("wing_right" if side > 0 else "wing_left"):
			return p
		edge = np.interp(p[..., 0], line[:, 0], line[:, -1])
		return np.where((p[..., 1] * side < edge + 8)[..., None], p + np.array(by, float) * [1, side, 1], p)
	return bend


def flipped(node, where):
	def bend(name, p):
		if name != node:
			return p
		return np.where(where(p.mean(1))[:, None, None], p[:, ::-1], p)
	return bend


def torn(node, where, by):
	# every other face there pushed off its neighbours' shared corners along the seam
	def bend(name, p):
		if name != node:
			return p
		k = where(p.mean(1)) & (np.arange(len(p)) % 2 == 0)
		return np.where(k[:, None, None], p + (p.mean(1)[:, None] - p) * by, p)
	return bend


def stretched(nodes, axis, by):
	def bend(name, p):
		if name not in nodes:
			return p
		p, middle = p.copy(), (p[..., axis].min() + p[..., axis].max()) / 2
		p[..., axis] = middle + (p[..., axis] - middle) * by
		return p
	return bend


def spoiled(change):
	return lambda built: change(built.document)


def named(old, new):
	def edit(built):
		built.model = copy.copy(built.model)
		built.model.meshes = [[(tris, new if m == old else m) for tris, m in mesh] for mesh in built.model.meshes]
	return edit


def key(document):
	joint = next(j for j in document["joints"].values() if len(j.get("keys", ())) > 1)
	joint["keys"] = joint["keys"][::-1]


def axis(document):
	joint = next(j for j in document["joints"].values() if "axis" in j)
	joint["axis"] = [2 * a for a in joint["axis"]]


def turned(built):
	built.model = copy.copy(built.model)
	built.model.rotated = lambda: ["canard_left"]


def moved(kind, by):
	# The points file's volumes of one kind elsewhere, metres forward, up and out
	def change(document):
		for volume in document["points"]["vitals"][kind]:
			for end in ("a", "b"):
				volume[end] = [p + d for p, d in zip(volume[end], by)]
	return spoiled(change)


def hung(node, home):
	# A joint riding on another, or on nothing
	def edit(built):
		built.model = copy.copy(built.model)
		built.model.nodes = nodes = copy.deepcopy(built.model.nodes)
		at = {n["name"]: i for i, n in enumerate(nodes)}
		for n in nodes:
			n["children"] = [k for k in n.get("children", ()) if k != at[node]]
		if home:
			nodes[at[home]]["children"].append(at[node])
	return edit


broken = lambda m: (np.abs(m[:, 1]) > 3255) & (np.abs(m[:, 1]) < 3465)
low = lambda p: p[..., 2] < 200
CASES = {
	"shape": [
		("length", shift("airframe", (120, 0, 0), lambda p: p[..., 0] > 15000), None),
		("span over the pods", shift(("pod_left", "pod_right"), (0, 0, 0)), "wide"),
		("fin tip over the ground", shift(("airframe", "rudder"), (0, 0, 150), lambda p: p[..., 2] > 2500), None),
		("places the photos fix, off the skin", shift("airframe", (0, 0, 90), lambda p: p[..., 0] < 5000), None),
		("median miss", shift("", (0, 0, 45)), None)],
	"pairs": [(f"{n}: its pair mirrored", shift(f"{n}_left", (0, 0, 4)), None) for n in check.PAIRS],
	"roots": [
		("right: the root fairing's edge", fairing(1, (0, 30, 0)), None),
		("left: the root fairing's edge", fairing(-1, (0, 30, 0)), None),
		("right: the least the fairing's crest", fairing(1, (0, 0, -25)), None),
		("left: the least the fairing's crest", fairing(-1, (0, 0, -25)), None),
		("starboard: the gun fairing's crest", shift("airframe", (0, 25, 0), lambda p: (p[..., 1] > 0) & (p[..., 0] < 6500)), None),
		("port: the wall ahead of the wing", shift("airframe", (0, -25, 0), lambda p: (p[..., 1] < 0) & (p[..., 0] < 6500)), None)],
	"legs": [(f"{n}: {what}", shift(n, np.eye(3)[i] * 40), None) for n in ("gear_nose_wheel", "gear_left_wheel", "gear_right_wheel") for i, what in enumerate(("station", "side", "height"))]
		+ [(f"{n}: across", stretched((n,), 0, 1.04), None) for n in ("gear_nose_wheel", "gear_left_wheel", "gear_right_wheel")]
		+ [("main tyres level", shift("gear_left_wheel", (0, 0, 3)), None)],
	"rigged": [
		("nodes resting turned", NONE, turned),
		("joints without a node", NONE, spoiled(lambda d: d["joints"].update(nothing=dict(next(iter(d["joints"].values())))))),
		("axes not of unit length", NONE, spoiled(axis)),
		("keys out of order", NONE, spoiled(key)),
		("joints on one side alone", NONE, spoiled(lambda d: d["joints"].pop("canard_left")))],
	"closed": [
		("at rest: parts seen from behind", flipped("airframe", lambda m: (m[:, 0] > 9000) & (m[:, 0] < 9400) & (m[:, 2] > 300)), (90, 25)),
		("at rest: parts seen outside the doors", shift("gear_nose_wheel", (0, 0, -900)), (90, 0)),
		("at rest: parts seen through the skin", shift("cockpit", (0, 160, 0), low), (90, 0)),
		("at rest: parts seen past the skin", shift("pilot", (0, 0, 700)), (90, 0)),
		("gear down: parts seen from behind", flipped("gear_right_wheel", lambda m: m[:, 0] > 0), (90, 0)),
		("opened: parts seen from behind", flipped("airbrake", lambda m: m[:, 0] > 0), (90, 25))],
	"behind": [
		("at rest: mm² of one part seen from behind", flipped("body", lambda m: m[:, 0] > m[:, 0].max() - 0.5), (180, 25)),
		("fins turned: mm² of one part seen from behind", flipped("fin_upper_right", lambda m: m[:, 0] > 0), (90, 25))],
	"lined": [(f"at rest: the {w} main doors' insides", shift((f"gear_{w}_door",), (0, 0, -60)), "lined") for w in ("left", "right")],
	"sewn": [("corners where a part's surfaces meet", torn("airframe", lambda m: (m[:, 0] > 7000) & (m[:, 0] < 11000), 0.004), None)],
	"held": [("groups of pieces that nothing holds up", shift("tank_5", (0, 0, -40)), None)],
	"places": [
		("eye: station", NONE, spoiled(lambda d: d["points"]["eye"].__setitem__(0, d["points"]["eye"][0] + 0.005))),
		("eye: side", NONE, spoiled(lambda d: d["points"]["eye"].__setitem__(2, d["points"]["eye"][2] + 0.005))),
		("eye: height", NONE, spoiled(lambda d: d["points"]["eye"].__setitem__(1, d["points"]["eye"][1] + 0.005)))]
		+ [(f"{leg} axle's place", shift(f"gear_{leg}_wheel", (20, 0, 0)), None) for leg in ("nose", "left", "right")]
		+ [("gun: lines ahead from its bore", NONE, spoiled(lambda d: d["points"]["gun"].__setitem__("muzzle", [3.415, -0.44, 0.872])))]
		+ [(f"{name}: off", NONE, named(finish, "lamp")) for name, finish in (("position_left", "port"), ("position_right", "starboard"), ("position_tail", "tail"), ("strobe_spine", "strobe"), ("strobe_belly", "strobe"))],     # the fairing's tip, where the skin beside it stood in the way
	"slung": [(f"{n}: {what}", shift(f"pylon_{n}", by, where), None) for n in ("7", "8") for what, by, where in (
			("its front edge at", (20, 0, 0), lambda p: p[..., 0] < 6800),
			("thickness", (0, 12, 0), lambda p: p[..., 1] > (1670 if p[..., 1].mean() > 0 else -1670)),
			("its floor at 7000", (0, 0, 12), lambda p: p[..., 2] < -1160),
			("its floor at 8400", (0, 0, 12), lambda p: p[..., 2] < -1160))]
		+ [(f"13: {what}", shift("pylon_13", by, where), None) for what, by, where in (
			("its front edge at", (20, 0, 0), lambda p: p[..., 0] < 8850),
			("thickness", (0, 12, 0), lambda p: p[..., 1] > 50),
			*((f"its floor at {s}", (0, 0, 12), lambda p: p[..., 2] < -1395) for s in (8900, 9200, 9700, 10400, 10600)),
			*((f"its rear edge at {z}", (20, 0, 0), lambda p: p[..., 0] > 10750) for z in (-1400, -1300)))]
		+ [(f"{n}: from a store's crown", shift(f"pylon_{n}", (0, 0, 6)), None) for n in ("3", "4", "7", "8", "13")]
		+ [(f"{n}: its {end} foot to {word}", shift(f"pylon_{n}", (0, 0, 9)), None) for n in ("3", "4", "7", "8", "13") for end in ("forward", "aft") for word in ("starboard", "port")],
	"vitals": [row for kind in ("engines", "tanks", "belts") for row in (
		(f"{kind}: how many", NONE, spoiled(lambda d, kind=kind: d["points"]["vitals"][kind].pop())),
		(f"{kind}: lines that meet something", NONE, moved(kind, (0, 0.3, 0))),
		(f"{kind}: lines that do not leave", NONE, moved(kind, (0, -3, 0))))]
		+ [(f"{leg} leg's foot", shift(f"gear_{leg}_wheel", (40, 0, 0)), None) for leg in ("nose", "left", "right")],
	"torn": [row for word in ("right", "left") for row in (
		(f"{word}: parts a torn wing takes", NONE, hung(f"flex_pod_{word}", None)),
		(f"{word}: parts it takes from inboard", NONE, hung(f"flex_station_{5 if word == 'right' else 6}", f"wing_outer_{word}")),
		(f"{word}: the two broken edges", shift(f"wing_outer_{word}", (0, 0, 0.1)), None),
		(f"{word}: what is left", flipped(f"wing_{word}", broken), None),
		(f"{word}: what is torn off", flipped(f"wing_outer_{word}", broken), None))],
	"dressed": [("materials the engine does not know", NONE, named("wings", "wing")), ("sheets no part wears", NONE, named("aft", "wings"))],
}


def wide(name, p):
	return p + [0, 60 * np.sign(p[..., 1].mean()), 0] if name.startswith("pod_") else p


def rows(group, built, view):
	# The group's rows, an all-round look cut down to one way
	if group not in ROUND:
		return check.GROUPS[group](built)
	keep = check.ROUND, check.POSES
	pose = view[2]
	check.ROUND, check.POSES = [view[:2]], {k: v for k, v in keep[1].items() if k == pose}
	try:
		return (check.GROUPS | check.MISSILE)[group](built)
	finally:
		check.ROUND, check.POSES = keep


def main():
	arguments, groups = sys.argv[1:], None
	if "--only" in arguments:
		i = arguments.index("--only")
		groups = arguments[i + 1].split(",")
		del arguments[i : i + 2]
	whole = check.Built(arguments[0], json.loads(Path(arguments[1]).read_text()))
	wrong = 0
	for group in groups or [g for g in CASES if g in check.suited(whole.document)]:
		good = None
		for row, bend, how in CASES[group]:
			view = (*how, row.split(":")[0]) if group in ROUND else None
			edit = how if callable(how) else None
			only = ("fittings",) if how == "lined" else None
			if how == "wide":
				bend = wide
			if good is None or group in ROUND:
				good = rows(group, Broken(whole), view)
			built = Broken(whole, bend, edit, only)
			after = rows(group, built, view)
			state = {}
			for word, found in (("before", good), ("after", after)):
				of = [r for r in found if re.search(rf"(?<!\d){re.escape(row)}", r[0])]     # 3's row is not 13's
				state[word] = [abs(m - e) <= s for _, e, m, s in of], [round(float(m), 2) for _, _, m, _ in of]
			applied = edit is not None or built.moved > 0
			fine = applied and state["before"][0] and all(state["before"][0]) and not all(state["after"][0])
			wrong += not fine
			print(f"{'ok' if fine else 'WRONG':6}{group}: {row}: {state['before'][1]} then {state['after'][1]}{'' if applied else ', nothing moved'}", flush=True)
	sys.exit(1 if wrong else 0)


if __name__ == "__main__":
	main()
