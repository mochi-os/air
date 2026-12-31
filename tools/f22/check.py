# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built F-22A against its facts: the exported triangles, posed by the points file and looked at, never the numbers
# the build was given. And holds every guess in the facts to the ledger here. The report is in inches unless it says otherwise.
#
# usage: python3 check.py guesses | OUT.glb OUT.json
import importlib
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import build  # noqa: E402
import canopy  # noqa: E402
import exterior  # noqa: E402
import fittings  # noqa: E402
import model as verify  # noqa: E402
import rig  # noqa: E402

FACTS, INCH, ORIGIN = build.FACTS, build.INCH, build.ORIGIN
# Every entry whose source is "guess" (the user's rule of 2026-12-21: guess where the sources and photos end, and keep the guesses counted)
GUESSES = {"layout.origin"} | {f"layout.guessed.{name}" for name in (
	"flex", "slot", "nozzle_inside", "engine_face", "ducts", "launcher_travel", "launcher_form", "rail_swing", "rounds", "bay_depth", "bay_fittings", "spoiler",
	"canopy_jack", "canopy_slide", "seconds", "receptacle", "gun_door", "intake_doors", "gear_pivots", "gear_wells", "gear_jacks", "sensor_hollow", "strut_travel", "beacons", "bulges", "stores", "pilot", "pit_place", "pit_shell", "pit_legends", "pit_aft", "pit_bottles", "pit_hands", "pit_seat", "pit_travel", "paint_level", "coat_level", "wing_break", "vitals", "finishes", "wear",
)}
GEAR = {"gear.nose": 1, "gear.main": 1, "gear.doors": 1}
STANDING = GEAR | {"oleo.nose": "static", "oleo.left": "static", "oleo.right": "static"}
BAYS = {f"bay.{b}.{s}": 1 for b in ("main", "side") for s in ("left", "right")}
POSES = {
	"at rest": {}, "standing": STANDING, "gear half way": {"gear.nose": 0.5, "gear.main": 0.5, "gear.doors": 1},
	"surfaces": {"trailing.left": 0.5, "trailing.right": -0.2, "aileron.left": -0.4, "aileron.right": 0.3, "slat": 0.5, "stabilator.left": 0.3, "stabilator.right": -0.4, "rudder.left": 0.4, "rudder.right": -0.4},
	"open": BAYS | {f"launcher.{i}": 1 for i in range(1, 7)} | {"launcher.side.left": 1, "launcher.side.right": 1, "canopy": 1, "receptacle": 1, "gun": 1, "intake.bleed": 1, "intake.bypass": 1},
	"stores": {"stores": 1},
	"nozzles": {"nozzle": 1, "vector.left": 0.35, "vector.right": -0.35},
}
ROUND = [(azimuth, elevation) for elevation in (-65, -20, 0, 20, 65) for azimuth in range(0, 360, 45)]
INSIDE = {"bay", "pipe", "cable", "gear", "oleo", "tyre", "wheel", "fitting", "lining"}     # finishes only an open bay or well shows; the painted copy wears them all as fitting, the canopy's as lining
TEXEL, HOLE = 0.012, 0.004     # metres a pixel of those views, and the most square metres of a face's back one may show


# --- guesses ------------------------------------------------------------------------------------
def guessed(entry, path=""):
	# The paths of the entries the facts mark as guesses
	if not isinstance(entry, dict):
		return set()
	own = {path} if entry.get("source") == "guess" else set()
	return own.union(*(guessed(v, f"{path}.{k}" if path else k) for k, v in entry.items() if k != "value"))


def ledger():
	found = guessed(FACTS)
	for path in sorted(found ^ GUESSES):
		print(f"  {path}: {'a guess not in the ledger' if path in found else 'in the ledger, no guess in the facts'}")
	lost = []
	for name, entry in ((k, v) for k, v in FACTS["layout"]["guessed"].items() if k != "about"):
		for place in entry["where"].split(", "):      # the script and the name in it that holds the guess
			module, _, attribute = place.partition(".")
			if not (HERE / f"{module}.py").exists() or attribute and attribute.split("[")[0] not in (HERE / f"{module}.py").read_text():
				lost.append(f"{name}: {place}")
	for line in lost:
		print(f"  {line} is not in the scripts")
	return [("guesses and ledger apart", 0, len(found ^ GUESSES), 0), ("guesses whose place in the scripts is gone", 0, len(lost), 0)]


# --- looking ------------------------------------------------------------------------------------
def runs(first, last):
	# Every whole number from each first to its last: (which run, the number)
	count = np.maximum(last - first + 1, 0)
	which = np.repeat(np.arange(len(count)), count)
	return which, first[which] + np.arange(len(which)) - np.repeat(np.cumsum(count) - count, count)


def shown(flat, near, wide, high):
	# The triangle each pixel of a view shows, -1 for none: flat (n, 3, 2) in pixels, all in view, near (n, 3) larger nearer
	a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
	double = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
	kept = np.flatnonzero(np.abs(double) > 1e-9)
	low = np.ceil(flat[kept].min(1) - 0.5).astype(int)
	size = np.maximum(np.floor(flat[kept].max(1) - 0.5).astype(int) - low + 1, 0)
	best, which = np.full(wide * high, -np.inf), np.full(wide * high, -1)
	total, at = np.cumsum(size.prod(1)), 0
	while at < len(kept):                              # a few million pixels at a time
		to = max(int(np.searchsorted(total, (total[at - 1] if at else 0) + 4_000_000, "right")), at + 1)
		some = np.arange(at, to)
		j, k = runs(np.zeros(to - at, int), size[some].prod(1) - 1)
		t, wide_ = kept[some[j]], size[some[j], 0]
		x, y = low[some[j], 0] + k % np.maximum(wide_, 1), low[some[j], 1] + k // np.maximum(wide_, 1)
		p, q, r = (flat[t, i] for i in range(3))
		u = ((q[:, 0] - x - 0.5) * (r[:, 1] - y - 0.5) - (q[:, 1] - y - 0.5) * (r[:, 0] - x - 0.5)) / double[t]
		v = ((r[:, 0] - x - 0.5) * (p[:, 1] - y - 0.5) - (r[:, 1] - y - 0.5) * (p[:, 0] - x - 0.5)) / double[t]
		on = (u >= 0) & (v >= 0) & (u + v <= 1)
		t, u, v, place = t[on], u[on], v[on], (y * wide + x)[on]
		z = u * near[t, 0] + v * near[t, 1] + (1 - u - v) * near[t, 2]
		order = np.lexsort((z, place))
		t, z, place = t[order], z[order], place[order]
		last = np.r_[place[1:] != place[:-1], True] if len(place) else np.zeros(0, bool)
		t, z, place = t[last], z[last], place[last]
		better = z > best[place]
		best[place[better]], which[place[better]] = z[better], t[better]
		at = to
	return which


CLEAR = {"glass", "hud"}      # the panes, which the engine draws from both sides (blend.py)


def panes(path):
	# The painted file must say so of them and of nothing else
	with open(path, "rb") as file:
		file.seek(12)
		materials = json.loads(file.read(int.from_bytes(file.read(4), "little") + 4)[4:]).get("materials", [])
	if not any("doubleSided" in m or "pbrMetallicRoughness" in m for m in materials):      # plain.py's holds names alone
		return []
	return [("finishes whose two sides are not drawn as they should be", 0, sum((m["name"] in CLEAR) != m.get("doubleSided", False) for m in materials), 0)]


def behind(model, posed):
	# Where the outside shows a face's back, from all round: {node, material and place: the most square metres any one view shows}.
	# The engine draws no face from behind, so there the model has a hole
	tris, names = [], []
	for material in sorted({m for mesh in model.meshes for _, m in mesh}):
		if material not in CLEAR:
			for node, t in model.parts(posed, materials=[material]).items():
				tris.append(t)
				names += [f"{node}: {material}"] * len(t)
	tris, names = np.concatenate(tris), np.array(names)
	normal, middle, out = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), tris.mean(1), {}
	normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-15)
	for azimuth, elevation in ROUND:
		a, e = math.radians(azimuth), math.radians(elevation)
		toward, right = np.array([math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)]), np.array([math.sin(a), 0, -math.cos(a)])
		flat = np.stack([tris @ right, tris @ np.cross(right, toward)], -1) / TEXEL
		flat -= flat.min((0, 1))
		wide, high = np.ceil(flat.max((0, 1))).astype(int) + 1
		seen, count = np.unique(shown(flat, tris @ toward, wide, high), return_counts=True)
		view = {}
		for t, n in zip(seen, count):
			if t >= 0 and normal[t] @ toward < -0.02:
				key = (names[t], *np.round(middle[t] / 0.4).astype(int))
				view[key] = view.get(key, 0) + n * TEXEL ** 2
		for key, area in view.items():
			if area > out.get(key, (0,))[0]:
				out[key] = area, azimuth, elevation
	return out


def proud(model, joints):
	# What stands inside must not come out through the shut skin: the bays' and wells' finishes seen from straight above and below,
	# between the canopy's sill and the fins' feet, with everything shut
	posed, tris, inside = verify.pose(joints, {}), [], []
	for material in sorted({m for mesh in model.meshes for _, m in mesh}):
		for node, t in model.parts(posed, materials=[material]).items():
			tris.append(t)
			inside += [material in INSIDE and not node.startswith(("nozzle", "flap", "aileron", "wing", "rudder", "stabilator"))] * len(t)
	tris, inside, rows = np.concatenate(tris), np.array(inside), []
	middle, texel = tris.mean(1), 0.005
	for way, sign in (("above", 1), ("below", -1)):
		along = np.abs(middle[:, 0] - (ORIGIN[0] - 372) * INCH) / INCH
		near = (along < 220) & (np.abs(middle[:, 2]) < 200 * INCH)      # drawn past the stretch it judges, whose ends would else show the inside
		part, kind = tris[near], inside[near] & (along[near] < 132)
		flat = part[..., [0, 2]] / texel
		flat -= flat.min((0, 1))
		seen = shown(flat, part[..., 1] * sign, *(np.ceil(flat.max((0, 1))).astype(int) + 1))
		out = [t for t in seen.ravel() if t >= 0 and kind[t]]
		if out:
			at = part[out].mean(1) / INCH
			for cell in np.unique(np.round(at / 8), axis=0)[:12]:
				m = np.all(np.round(at / 8) == cell, 1)
				print(f"  from {way}: {m.sum() * (texel / INCH) ** 2:.1f} sq in of an inside part near station {ORIGIN[0] - at[m, 0].mean():.0f}, {at[m, 2].mean():.0f} out")
		rows.append((f"inside parts seen through the shut skin from {way}, sq in", 0, len(out) * (texel / INCH) ** 2, 0.5 if sign > 0 else 3.0))
	return rows


def within(model):
	# The cockpit seen through the glass has to lie inside the skin round it, wherever one looks from
	from cockpit import place
	worst = (-1e9, "none found")
	for name, tris in model.parts().items():
		if name.startswith(("cockpit", "pilot")) and "canopy" not in name:
			p = tris.reshape(-1, 3) / INCH
			over = np.abs(p[:, 2]) - place.wide(ORIGIN[0] - p[:, 0], p[:, 1] + ORIGIN[2])
			k = int(over.argmax())
			worst = max(worst, (float(over[k]), f"{name} at station {ORIGIN[0] - p[k, 0]:.0f}, {p[k, 1] + ORIGIN[2]:.0f} up"))
	return [(f"the cockpit outside the skin, {worst[1]}, in", 0, max(worst[0], 0.0) if worst[0] > -1e8 else 99.0, 0.05)]


def holes(model, joints):
	rows = []
	for pose in ("at rest", "standing", "open"):
		found = {k: v for k, v in behind(model, verify.pose(joints, POSES[pose])).items() if v[0] > HOLE}
		for (name, *cell), (area, azimuth, elevation) in sorted(found.items(), key=lambda x: -x[1][0])[:12]:
			print(f"  {pose}: {area / INCH ** 2:.0f} sq in of {name} seen from behind by {tuple(round(v * 0.4 / INCH) for v in cell)} (forward, up, starboard), from azimuth {azimuth}, elevation {elevation}")
		rows.append((f"{pose}: places seen from behind", 0, len(found), 0))
	return rows


# --- measuring ----------------------------------------------------------------------------------
def inward(tris):
	# The closed islands whose faces point in, and how many are closed
	key = np.unique(np.round(tris.reshape(-1, 3), 6), axis=0, return_inverse=True)[1].reshape(-1, 3)
	parent = np.arange(key.max() + 1)
	while True:
		low, new = parent[key].min(1), parent.copy()
		for k in range(3):
			np.minimum.at(new, key[:, k], low)
		new = new[new]
		if (new == parent).all():
			break
		parent = new
	label = np.unique(parent[key[:, 0]], return_inverse=True)[1]
	area = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]) / 2
	total = np.stack([np.bincount(label, area[:, k]) for k in range(3)], -1)
	closed = np.linalg.norm(total, axis=1) < 1e-6 * np.bincount(label, np.linalg.norm(area, axis=1))
	volume = np.bincount(label, ((tris.mean(1) - tris.mean((0, 1))) * area).sum(1))
	return int((closed & (volume < -1e-12)).sum()), int(closed.sum())


def off(points, tris):
	# How far each point lies from the nearest of the triangles
	a, ab, ac = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	out = []
	for p in points:
		ap = p - a
		d1, d2, bb, cc, bc = (ab * ap).sum(1), (ac * ap).sum(1), (ab * ab).sum(1), (ac * ac).sum(1), (ab * ac).sum(1)
		double = np.maximum(bb * cc - bc * bc, 1e-18)
		v, w = (cc * d1 - bc * d2) / double, (bb * d2 - bc * d1) / double
		best = np.where((v >= 0) & (w >= 0) & (v + w <= 1), np.linalg.norm(ap - ab * v[:, None] - ac * w[:, None], axis=1), np.inf)
		for q, r in ((tris[:, 0], tris[:, 1]), (tris[:, 1], tris[:, 2]), (tris[:, 2], tris[:, 0])):
			t = np.clip(((p - q) * (r - q)).sum(1) / np.maximum(((r - q) ** 2).sum(1), 1e-18), 0, 1)
			best = np.minimum(best, np.linalg.norm(p - q - (r - q) * t[:, None], axis=1))
		out.append(best.min())
	return np.array(out)


def fore(tris, out):
	# How far forward the triangles reach on the plane that far out from the centreline
	p, q = np.concatenate([tris, tris]).reshape(-1, 3), np.concatenate([np.roll(tris, -1, 1), np.roll(tris, 1, 1)]).reshape(-1, 3)
	over = (p[:, 2] - out) * (q[:, 2] - out) < 0
	p, q = p[over], q[over]
	return (p + (q - p) * ((out - p[:, 2]) / (q[:, 2] - p[:, 2]))[:, None])[:, 0].max()


def sizes(model, joints, document, plain):
	# The lengths the sources cite, inches. The engine's frame: x forward, y up, z starboard
	def posed(pose, **chosen):
		return {k: v / INCH for k, v in model.parts(verify.pose(joints, POSES[pose]), **chosen).items()}

	def cited(*path):
		entry = FACTS
		for key in path:
			entry = entry[key]
		return entry["value"]

	reach = lambda parts, names, axis: np.ptp(np.concatenate([parts[n] for n in names])[..., axis])
	rest, stand, opened = posed("at rest"), posed("standing"), posed("open")
	tyres = {k: v / INCH for k, v in plain.parts(verify.pose(joints, POSES["standing"]), materials=["tyre"]).items()}
	wheel = {n: (tyres[f"gear_{n}_wheel"].min((0, 1)) + tyres[f"gear_{n}_wheel"].max((0, 1))) / 2 for n in ("nose", "left", "right")}
	leading = np.concatenate([rest["flap_leading_right"], rest["flap_leading_outer_right"]])
	rows = [
		("overall length", cited("overall", "length"), reach(rest, rest, 0), 2.0),
		("span", cited("overall", "span"), reach(rest, rest, 2), 2.0),
		("height, standing", cited("overall", "height"), np.concatenate(list(stand.values()))[..., 1].max() - document["points"]["ground"] / INCH, 4.0),
		("tailplanes, tip to tip", cited("tailplane", "span"), reach(rest, ("tailplane_left", "tailplane_right"), 2), 3.0),
		("the wing's sweep, degrees", cited("wing", "sweep", "leading"), math.degrees(math.atan((fore(leading, 120.0) - fore(leading, 230.0)) / 110.0)), 0.5),
		("wheelbase", cited("gear", "base"), wheel["nose"][0] - (wheel["left"] + wheel["right"])[0] / 2, 3.5),
		("track", cited("gear", "track"), wheel["right"][2] - wheel["left"][2], 3.5),
		("the main launcher's stroke", cited("bay", "stroke"), rest["launcher_main_1"][..., 1].min() - opened["launcher_main_1"][..., 1].min(), 0.1),
	]
	side = rest["canopy"].reshape(-1, 3)[:, :2]                              # it slopes up aft: its length and height are along itself, as it would lie on a bench
	boxes = [np.ptp(side @ [[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]], axis=0) for a in np.radians(np.arange(-25, 25.1, 0.5))]
	long, tall = min(boxes, key=lambda box: box[1])
	rows += [(f"canopy, {what}", size, got, 4.0) for what, size, got in zip(("long", "wide", "tall"), cited("canopy", "size"), (long, reach(rest, ["canopy"], 2), tall))]
	for name, key in (("nose", "nose"), ("right", "main")):
		across, wide, _ = cited("gear", "tyre", key)
		rows += [(f"{key} tyre, across", across, reach(tyres, [f"gear_{name}_wheel"], 0), 0.6), (f"{key} tyre, wide", wide, reach(tyres, [f"gear_{name}_wheel"], 2), 1.0)]
	return rows


def places(model):
	# The points the photos fix, whichever part each is on, against the built surfaces
	solved = FACTS["layout"]["solved"]["value"]
	tris = np.concatenate(list(model.parts().values()))
	frame = lambda s, w, b: (np.array([-(s - build.ORIGIN[0]), w - build.ORIGIN[2], b]) * INCH)
	miss = off(np.array([frame(*v[:3]) for v in solved.values()]), tris) / INCH
	# known: a point the skin misses by more than its slack, how far, and why it is left (facts.json layout.solved)
	known = {"side_hole_port": 1.9}     # the wall over the side bay about 1 in too full; under the 2 in the user asked for, and it doesn't show
	slack = np.array([max(1.0, 2.5 * v[3], known.get(n, 0)) for n, v in solved.items()])
	far = sorted(((m, n) for (n, m, s) in zip(solved, miss, slack) if m > s), reverse=True)
	for m, n in far:
		print(f"  {n}: {m:.2f} in off the skin, {solved[n][4]} photos, spread {solved[n][3]}")
	return [("photos' points off the skin, median", 0, float(np.median(miss)), 0.35), ("photos' points off the skin by more than their slack", 0, len(far), 0)]


def strayed(tris, own, slack=0.03):
	# How far a part stands from where the scripts put it, in: by the box round it or, where the clean-up took an end nobody sees and
	# the box with it, by how far the outermost corners left lie from the scripts' own surface. After the J-20's
	a, b = tris.reshape(-1, 3), own.reshape(-1, 3)
	miss = float(max(np.abs(a.min(0) - b.min(0)).max(), np.abs(a.max(0) - b.max(0)).max())) / INCH
	if miss <= slack:
		return miss
	way = np.random.default_rng(1).normal(size=(200, 3))
	return min(miss, float(off(a[np.unique((a @ way.T).argmax(0))], own).max()) / INCH)


def poses(model, joints, frame):
	# Every pose as the points file turns the exported model, against the build's own; and the wing's bend at 9 g
	rows = []
	corners = {name: np.array([(f[0], f[k], f[k + 1]) for f in part.faces for k in range(1, len(f) - 1)]) for name, part in frame.model.parts.items() if part.faces}
	for pose, drives in POSES.items():
		want = rig.posed(frame.vertices, frame.joints, verify.driven(joints, drives))
		worst = (0.0, "")
		for name, tris in model.parts(verify.pose(joints, drives)).items():
			worst = max(worst, (strayed(tris, np.array([frame.engine(p) for p in want[name]])[corners[name]]), name))
		rows.append((f"{pose}: the worst part's pose, {worst[1]}", 0, worst[0], 0.03))
	level, bent = (model.parts(verify.pose(joints, {"stores": 1.0, "load": g})) for g in (0.0, 9.0))          # the pylons and tanks shown
	moving, worst = 0, (0.0, "")
	for name, tris in level.items():
		lift = (bent[name] - tris)[..., 1] / INCH
		if np.abs(lift).max() > 1e-4:
			moving += 1
			worst = max(worst, (float(np.abs(lift - build.rise(tris[..., 2] / INCH)[0] * 9).max()), name))
	return rows + [(f"9 g: off the wing's bend, {worst[1]}", 0, worst[0], 0.2), ("9 g: parts that ride the wing", 18, moving, 2)]


def shaded(path, joints):
	# How far a corner's shading at 9 g is from its rest's turned as its own face has turned
	import same
	glb, worst = same.Glb(path), (0.0, "")
	unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
	for name, joint in joints.items():
		if not joint.get("morphs") or "mesh" not in glb.nodes.get(name, {}):
			continue
		load = np.interp(9.0, *np.array(joint["morphs"]["flex"]["keys"], float).T)
		for piece in glb.document["meshes"][glb.nodes[name]["mesh"]]["primitives"]:
			index, target = glb.array(piece["indices"])[:, 0].astype(int).reshape(-1, 3), piece["targets"][0]
			rest, normal = (glb.array(piece["attributes"][k]).astype(float) for k in ("POSITION", "NORMAL"))
			drawn = unit(normal + load * glb.array(target["NORMAL"])) if "NORMAL" in target else normal
			before, after = (np.cross(p[index[:, 1]] - p[index[:, 0]], p[index[:, 2]] - p[index[:, 0]]) for p in (rest, rest + load * glb.array(target["POSITION"])))
			edge = np.linalg.norm(rest[index] - rest[np.roll(index, 1, 1)], axis=2).max(1)
			broad = np.linalg.norm(before, axis=1) / edge > np.maximum(0.003, 0.6 * edge ** 2)     # metres; a sliver's own turn is noise, a long narrow one's the bend's curve along it
			before, after = unit(before)[:, None], unit(after)[:, None]
			axis, own = np.cross(before, after), unit(normal[index])
			held = own + np.cross(axis, own) + np.cross(axis, np.cross(axis, own)) / (1 + (before * after).sum(-1, keepdims=True))
			flat = broad[:, None] & ((own * before).sum(-1) > np.cos(np.radians(5)))
			if flat.any():
				worst = max(worst, (float(np.degrees(np.arccos(np.clip((held * drawn[index]).sum(-1)[flat], -1, 1))).max()), name))
	return [(f"9 g: shading off the bent skin, degrees, {worst[1]}", 0, worst[0], 0.4)]


def mirrored(model):
	rows, parts = [], model.parts()
	for name in sorted(n for n in parts if "right" in n):
		a, b = parts[name].reshape(-1, 3), parts[name.replace("right", "left")].reshape(-1, 3) * [1, 1, -1]
		rows.append((max(np.abs(a.min(0) - b.min(0)).max(), np.abs(a.max(0) - b.max(0)).max(), abs(len(a) - len(b)) * 1e-6) / INCH, name))
	worst = max(rows)
	return [(f"the worst pair's mirror, {worst[1]}", 0, worst[0], 0.05)]


def inside(vitals):
	# What a round finds inside, the legs apart, which hang below it, has to lie within the skin: places on each capsule that don't
	def held(s, y, z):
		y = np.abs(y)
		body = (np.where(s < 230, exterior.height("front", s, y), exterior.height("cowl", s, y)) < z) & (z < exterior.height("top", s, y))
		out = np.clip(y, 62.0, 260.0)
		wing = [exterior.WING.at(a, b, face)[2] for face in (-1, 1) for a, b in zip(out, s)]
		wing = (np.array(wing[: len(s)]) < z) & (z < np.array(wing[len(s) :]))
		return body | wing & (y > 62) & (s > exterior.WING.front(out)) & (s < exterior.WING.back(out))

	rows = []
	for kind in ("engines", "tanks", "belts"):
		outside = 0
		for v in vitals[kind]:
			a, b = (np.array([-q[0], q[2], q[1]]) / INCH + ORIGIN for q in (v["a"], v["b"]))
			along = (b - a) / np.linalg.norm(b - a)
			one = np.cross(along, [0, 0, 1.0])
			one /= np.linalg.norm(one)
			ring = [a + (b - a) * t + v["radius"] / INCH * (one * np.cos(k) + np.cross(along, one) * np.sin(k)) for t in np.linspace(0, 1, 9) for k in np.linspace(0, 2 * np.pi, 16, endpoint=False)]
			n = int((~held(*np.array(ring).T)).sum())
			if n:
				print(f"  {kind} {v['index']} stands out of the skin at {n} of 144 places")
			outside += n
		rows += [(f"{kind} a round can hit", {"engines": 2, "tanks": 13, "belts": 1}[kind], len(vitals[kind]), 0), (f"{kind}, places outside the skin", 0, outside, 0)]
	return rows


def torn(model, joints, document):
	# A wing that parts takes with it all that hangs outboard of the break, and nothing else, and each end shows closed: seen along the
	# wing from the other half's side, no face's back
	rows, parts = [], model.parts(verify.pose(joints, {"stores": 1.0}))
	below, above = {}, {model.nodes[c]["name"]: n["name"] for n in model.nodes for c in n["children"]}
	for name in parts:
		at = name
		while at and at not in document["points"]["sheds"].values():
			at = above.get(at)
		below[name] = at
	for word, side in (("left", -1), ("right", 1)):
		node = document["points"]["sheds"][word]
		reach = {n: t[..., 2] * side / INCH for n, t in parts.items()}
		mine = {n for n in parts if below[n] == node}
		rows.append((f"parts that go with the {word} wing", 6, len(mine), 0))
		rows.append((f"the {word} wing's piece, inboard of the break, in", 0, max(exterior.BREAK - min(reach[n].min() for n in mine if not n.startswith(("tank", "pylon"))), 0), 0.02))
		rows.append((f"what stays, outboard of the {word} break, in", 0, max(max(reach[n].max() for n in parts if below[n] != node and not n.startswith("tailplane")) - exterior.BREAK, 0), 0.02))
		for what, chosen, way in (("the stump", [n for n in parts if n not in mine and n.startswith(("wing", "flap", "airframe"))], side), ("the piece", sorted(mine - {f"tank_{word}", f"pylon_{word}"}), -side)):
			tris = np.concatenate([parts[n] for n in chosen])                       # all of them hide, the fins too; those by the break are judged
			tris = tris[(tris[..., 2] * side > 0).all(1)]
			near = np.abs(tris[..., 2] * side / INCH - exterior.BREAK).min(1) < 12
			normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
			flat = tris[..., [0, 1]] / 0.003
			flat -= flat.min((0, 1))
			seen = shown(flat, tris[..., 2] * way, *(np.ceil(flat.max((0, 1))).astype(int) + 1))
			rows.append((f"{what} left by the {word} wing, its faces' backs seen, sq in", 0, float((near & (normal[:, 2] * way < 0))[seen[seen >= 0]].sum()) * (0.003 / INCH) ** 2, 1.0))
	return rows


def whole(model, plain):
	# Nothing is drawn that the scripts don't make: the most any part's surface grows by, as a share of it. What the clean-up takes
	# away, same.py holds to the build with every triangle that shows
	size = lambda t: np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum()
	a, b = model.parts(), plain.parts()
	worst = max((max(size(a[n]) / size(b[n]) - 1, 0) if n in a and n in b else 1.0, n) for n in sorted(set(a) | set(b)))
	return [(f"surface added to {worst[1]} since the scripts' copy, share", 0, worst[0], 0.001)]


def doubled(parts):
	# Each place on a sheet shows one paint: where two finishes of one island lie over each other, copies apart, the last laid shows on both.
	# (island, sq in), the most first
	laid = {}
	for part in parts.values():
		for f, flat, finish, island, copy in zip(part.faces, part.flat, part.finishes, part.islands, part.copies):
			if not copy:
				flat = np.asarray(flat, float)
				laid.setdefault(str(island), {}).setdefault(finish, []).extend(flat[[0, k, k + 1]] for k in range(1, len(f) - 1))
	out = []
	for island, finishes in laid.items():
		if len(finishes) < 2:
			continue
		every = np.concatenate([np.array(v) for v in finishes.values()])
		low, cell = every.min((0, 1)), max(np.ptp(every, axis=(0, 1)).max() / 1000, 0.02)
		size, count = np.ceil(np.ptp(every, axis=(0, 1)) / cell).astype(int) + 1, 0
		for tris in finishes.values():
			flat = (np.array(tris) - low) / cell
			count = count + (shown(flat, np.zeros(flat.shape[:2]), *size) >= 0)
		out.append((float((count > 1).sum()) * cell ** 2, island))
	return sorted(out, reverse=True)


def under(model, joints):
	# What an open door on the top skin shows is its own hollow: lines down through each opening that meet another part first
	skin = canopy.Round(222.0, 440.0)
	parts = {k: v / INCH for k, v in model.parts(verify.pose(joints, POSES["open"])).items()}
	rows = []
	for name, outline, side, own in (("the gun's door", fittings.GUN, 1, "gun_door"), ("the receptacle's doors", fittings.RECEPTACLE + tuple((s, -v) for s, v in fittings.RECEPTACLE[1:3]), 1, "receptacle"),
			("the left inlet's flap", fittings.FLAP, -1, "intake_bleed_left"), ("the right inlet's flap", fittings.FLAP, 1, "intake_bleed_right")):
		edge = np.array(outline, float)
		inner = np.concatenate([edge.mean(0) + (np.concatenate([edge + (np.roll(edge, -1, 0) - edge) * k / 6 for k in range(6)]) - edge.mean(0)) * t for t in (0.25, 0.5, 0.75, 0.94)])
		high, low = (np.array([ORIGIN[0] - q[:, 0], q[:, 2] - ORIGIN[2], q[:, 1]]).T for q in (skin.at(inner[:, 0], side * inner[:, 1], d) for d in (0.45, 12.0)))
		first, whose = np.full(len(inner), np.inf), np.full(len(inner), "", object)
		for node, tris in parts.items():
			if node.startswith(own):
				continue
			near = (tris.max(1) > np.minimum(high, low).min(0)).all(1) & (tris.min(1) < np.maximum(high, low).max(0)).all(1)
			for k, (o, way) in enumerate(zip(high, low - high)):
				a, one, two = tris[near, 0], tris[near, 1] - tris[near, 0], tris[near, 2] - tris[near, 0]
				p = np.cross(way, two)
				det = np.einsum("ij,ij->i", one, p)
				det = np.where(np.abs(det) > 1e-12, det, np.nan)
				q = np.cross(o - a, one)
				u, v, t = np.einsum("ij,ij->i", o - a, p) / det, q @ way / det, np.einsum("ij,ij->i", two, q) / det
				t = t[(u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < 1)]
				if len(t) and t.min() < first[k]:
					first[k], whose[k] = t.min(), node
		other = sorted(set(whose[np.isfinite(first)]) - {"airframe"})
		if other:
			print(f"  under {name}: {', '.join(other)}")
		rows.append((f"places under {name} where another part shows, or none", 0, int((whose != "airframe").sum()), 0))
	return rows


def fired(model, joints, document):
	# What the gun fires leaves the jet without passing through it, its door open: lines ahead from the firing barrel's mouth, its
	# middle and round its bore. And the mouth is where the points file has it: lines aft onto the barrel's own end, just outside the bore
	gun = document["points"]["gun"]
	way = np.array(gun["direction"], float)
	up = np.cross(np.cross(way, [0, 1.0, 0]), way)
	side, tris = np.cross(way, up), np.concatenate(list(model.parts(verify.pose(joints, POSES["open"])).values()))
	a, one, two = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]

	def met(at, way):
		p = np.cross(way, two)
		det = np.einsum("ij,ij->i", one, p)
		det = np.where(np.abs(det) > 1e-15, det, np.nan)
		s = at - a
		q = np.cross(s, one)
		u, v, t = np.einsum("ij,ij->i", s, p) / det, q @ way / det, np.einsum("ij,ij->i", two, q) / det
		t = t[(u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)]
		return float(t.min()) if len(t) else np.inf

	round_ = lambda radius: [np.array(gun["muzzle"]) + radius * (up * np.cos(w) + side * np.sin(w)) for w in np.linspace(0, 2 * np.pi, 12, endpoint=False)]
	ahead = [met(p + way * 0.001, way) for p in [np.array(gun["muzzle"]), *round_(gun["bore"])]]
	for t in sorted(t for t in ahead if t < np.inf)[:1]:
		print(f"  a shot meets the jet {t / INCH:.1f} in ahead of the muzzle")
	ends = [met(p + way * 0.05, -way) - 0.05 for p in round_(gun["bore"] + 0.1 * INCH)]
	return [("lines of fire that meet the jet", 0, sum(t < np.inf for t in ahead), 0), ("the barrel's end from the points file's muzzle, in", 0, max(map(abs, ends)) / INCH, 0.05)]


def aircraft(glb, points, unpainted=None):
	# unpainted: for a painted build, whose finishes are merged into its sheets, the same scripts' plain copy (plain.py), which still
	# names the tyres and what lies inside
	model, document = verify.Model(glb), json.loads(Path(points).read_text())
	plain = verify.Model(unpainted) if unpainted else model
	if not any(m == "tyre" for mesh in plain.meshes for _, m in mesh):
		sys.exit(f"{glb} is painted: name its plain copy too (plain.py makes one)")
	joints, frame = verify.joints(document), build.Frame(exterior.assemble())
	print(f"{sum(len(t) for t in model.parts().values())} triangles in {len(model.parts())} parts")
	wrong, closed = zip(*(inward(t) for t in [*model.parts().values(), *plain.parts().values()]))     # the plain copy's too, which nothing opened
	closed = closed[len(closed) // 2 :]
	rows = [
		("nodes resting turned", 0, len(model.rotated()), 0), ("joints without a node", 0, len(set(joints) - set(model.index)), 0),
		("axes not of unit length", 0, sum(abs(np.linalg.norm(j["axis"]) - 1) > 1e-3 for j in joints.values() if "axis" in j), 0),
		("closed islands facing inward", 0, sum(wrong), 0), ("closed islands found", 1300, sum(closed), 700),
	]
	twice = [v for v in doubled(frame.model.parts) if v[0] > 0.2]
	for area, island in twice[:12]:
		print(f"  {island}: {area:.1f} sq in of its sheet under two finishes")
	rows.append(("islands of the sheets where two finishes lie on one place", 0, len(twice), 0))
	same = json.loads(json.dumps(build.points(frame))) == document["points"]
	rows.append(("points file as the scripts work it out", 1, int(same), 0))
	return rows + (whole(model, plain) if unpainted else []) + sizes(model, joints, document, plain) + places(model) + mirrored(plain) + poses(model, joints, frame) + (shaded(glb, joints) if unpainted else []) + fired(model, joints, document) + under(model, joints) + inside(document["points"]["vitals"]) + torn(model, joints, document) + proud(plain, joints) + within(model) + panes(glb) + holes(model, joints)


def main():
	rows = ledger() if sys.argv[1] == "guesses" else ledger() + aircraft(*sys.argv[1:])
	bad = 0
	for what, expected, measured, slack in rows:
		wrong = not abs(measured - expected) <= slack
		bad += wrong
		print(f"{'FAIL' if wrong else 'ok':5}{what}: {measured:.4g} against {expected:.4g} (+/- {slack:g})")
	sys.exit(1 if bad else 0)


if __name__ == "__main__":
	main()
