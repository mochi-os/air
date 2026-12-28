# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The wing's bend under load (facts `flex`), in the engine's axes and metres: x forward, y up, z to starboard. The wing's skin takes it as
# a shape key, `flex`, which holds 1 g's worth. A hinged surface rides a joint of its own, `flex_<surface>`, that carries it as one stiff
# piece, and its key holds what that leaves, so its hinge line stays on the wing's.
import numpy as np

import airframe

F = airframe.FACTS["flex"]
INCH = 0.0254
ROOT, TIP, RISE = F["root"] * INCH, F["tip"] * INCH, F["rise"] * INCH / F["at"]
LOADS = F["loads"]
RIDES = tuple(n for n in airframe.SENSE if n in airframe.FACTS["joints"] and n != "rudder") + tuple(n for n in airframe.SHED if n != "wing_outer")
SKINS = ("wing_inner", "wing_outer") if airframe.FOLDS else ("wing", "wing_outer")
WINGS = [f"{part}_{side}" for part in (*SKINS, *RIDES) for side in ("left", "right")]
KEY = {"morphs": {"flex": {"drive": "load", "keys": [[v, v] for v in LOADS]}}}


def bent(p, load=1.0):
	p = np.array(p, float)
	p[..., 1] += RISE * load * (np.clip(np.abs(p[..., 2]) - ROOT, 0, None) / (TIP - ROOT)) ** 2
	return p


def riding(p, hinge):
	# The turn about the hinge's place and the slide that best carry a stiff piece along at 1 g: (matrix, axis, angle, slide)
	a, b = np.asarray(p, float), bent(p)
	u, _, v = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
	turn = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
	twist = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / 2
	angle = float(np.arcsin(np.linalg.norm(twist)))
	return turn, twist / np.linalg.norm(twist), angle, b.mean(0) + turn @ (hinge - a.mean(0)) - hinge


def standing(p, hinge):
	# The same for a piece that stands on the wing: it turns by the wing's slope where its top meets the skin, and goes up with it there
	p = np.asarray(p, float)
	top = p[p[:, 1] > p[:, 1].max() - 0.05].mean(0)
	slope = 2 * RISE * max(abs(top[2]) - ROOT, 0) / (TIP - ROOT) ** 2
	angle = float(np.arctan(slope))
	axis = np.array([-np.sign(top[2]), 0, 0])
	k = np.cross(np.eye(3), axis)
	turn = np.eye(3) + k * np.sin(angle) + k @ k * (1 - np.cos(angle))
	return turn, axis, angle, bent(top) + turn @ (hinge - top) - hinge


def join(made, moving, engine):
	# The bend's joints added to build.py's: {node: (its origin in the measuring frame, its entry, its parent)}
	def ridden(name, corners, carried=(np.eye(3), np.zeros(3), np.zeros(3)), fit=riding):
		# The bend joint over a node: what carries its corners along, less what the panel it hangs on is carried by. Returns the whole of it
		place, entry, parent = moving[name]
		turn, axis, angle, slide = fit(engine(corners.reshape(-1, 3)), engine(place))
		whole = turn, engine(place), slide
		over, at, moved = carried
		if parent:
			turn = over.T @ turn
			twist = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / 2
			angle, axis = float(np.arcsin(np.linalg.norm(twist))), twist / np.linalg.norm(twist)
			slide = over.T @ (engine(place) + slide - at - moved) - (engine(place) - at)
		far = float(np.linalg.norm(slide))
		way = lambda v: [round(float(c), 6) + 0.0 for c in v]
		moving[f"flex_{name}"] = place, {"motion": "bend", "axis": way(axis), "direction": way(slide / far), "drive": "load", "keys": [[v, round(v * angle, 7), round(v * far, 7)] for v in LOADS]}, parent
		moving[name] = place, entry, f"flex_{name}"
		return whole

	corners = lambda name: np.concatenate([t for t, _ in made[name]])
	carries = lambda side: [panels[side]] if airframe.FOLDS else []
	panels = {side: ridden("wing_" + side, corners("wing_outer_" + side)) for side in ("left", "right") if airframe.FOLDS}
	for name in WINGS:
		part, side = name.rsplit("_", 1)
		if name not in moving:        # the wing's own skin, which only bends
			folds = part in airframe.FOLDS
			moving[name] = moving["wing_" + side][0] if folds else np.array([airframe.FACTS["layout"]["origin"]["s"], 0, 0]), {"motion": "morph", **KEY}, "wing_" + side if folds else None
			continue
		ridden(name, corners(name), *(carries(side) if part in airframe.FOLDS else []))
		place, entry, parent = moving[name]
		moving[name] = place, entry | KEY, parent
	for side in ("left", "right"):        # the outer pylon, a stiff piece that no key bends
		ridden("pylon_" + side, corners("pylon_" + side), *carries(side), fit=standing)


def carried(name, joints, parent, places):
	# Where the bend's joints put a node at 1 g: how it is turned, and its origin
	turn, at = carried(parent[name], joints, parent, places) if name in parent else (np.eye(3), np.zeros(3))
	at = at + turn @ np.array(places[name], float)
	if joints.get(name, {}).get("motion") == "bend":
		(_, a, s), axis = joints[name]["keys"][-1], np.array(joints[name]["axis"]) / np.linalg.norm(joints[name]["axis"])
		k = np.cross(np.eye(3), axis)
		at = at + turn @ np.array(joints[name]["direction"]) * s / LOADS[-1]
		turn = turn @ (np.eye(3) + k * np.sin(a / LOADS[-1]) + k @ k * (1 - np.cos(a / LOADS[-1])))
	return turn, at


def target(turn, at, hinge, p, n):
	# What the shape key moves a node's corners and turns their normals by, in the node's own frame, at 1 g
	w = p + hinge
	out = np.abs(w[:, 2]) - ROOT
	slope = np.where(out > 0, 2 * RISE * out / (TIP - ROOT) ** 2, 0) * np.sign(w[:, 2])
	m = n - np.stack([np.zeros(len(n)), np.zeros(len(n)), slope * n[:, 1]], 1)        # a rise that grows along z leans a normal back along it
	m /= np.linalg.norm(m, axis=1)[:, None]
	return (bent(w) - at) @ turn - p, m @ turn - n


def write(document, data, joints):
	# The shape keys put into a written model: glTF's morph targets, by the name the engine asks for
	def read(i):
		a = document["accessors"][i]
		v = document["bufferViews"][a["bufferView"]]
		return np.frombuffer(data, "<f4", a["count"] * 3, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3).astype(float)

	def add(array):
		array = array.astype("<f4") + 0.0
		data.extend(b"\0" * (-len(data) % 4))
		document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": array.nbytes, "target": 34962})
		document["accessors"].append({"bufferView": len(document["bufferViews"]) - 1, "componentType": 5126, "count": len(array), "type": "VEC3", "min": array.min(0).tolist(), "max": array.max(0).tolist()})
		data.extend(array.tobytes())
		return len(document["accessors"]) - 1

	places = {n["name"]: n.get("translation", [0, 0, 0]) for n in document["nodes"]}
	parent = {document["nodes"][c]["name"]: n["name"] for n in document["nodes"] for c in n.get("children", [])}
	for n in document["nodes"]:
		if n["name"] in WINGS:
			place, above = np.array(places[n["name"]], float), n["name"]
			while above in parent:
				above = parent[above]
				place = place + places[above]
			turn, at = carried(n["name"], joints, parent, places)
			mesh = document["meshes"][n["mesh"]]
			for p in mesh["primitives"]:
				move, lean = target(turn, at, place, read(p["attributes"]["POSITION"]), read(p["attributes"]["NORMAL"]))
				p["targets"] = [{"POSITION": add(move), "NORMAL": add(lean)}]
			mesh["weights"], mesh["extras"] = [0], {"targetNames": ["flex"]}
