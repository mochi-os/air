# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the A-10C (a10c.glb) and its points file from the numbers in facts.json. The shape is made in numpy (exterior.py
# and what it gathers, on airframe.py's sections); Blender joins, paints and writes it.
#
#   blender -b --factory-startup --python-exit-code 1 -P build.py -- \
#       OUT.glb OUT.json [--draft [--thin] | --whole] [--size N] [--cache DIR] [--images DIR]
#
# --draft skips the paint, flat colours by finish, and leaves every face in unless --thin is given too; --whole paints them all,
# to hold the thinned build to. --size: texels a side of each painted sheet, 4096 unless given.
import json, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
sys.dont_write_bytecode = True
import cabin  # noqa: E402
import crew  # noqa: E402
import exterior  # noqa: E402
import flex  # noqa: E402
import paint  # noqa: E402
import places  # noqa: E402
import pylons  # noqa: E402
import rig  # noqa: E402

INCH = 0.0254
ORIGIN = np.array([exterior.FACTS["datum"]["origin"]["value"][0], 0.0, exterior.FACTS["datum"]["origin"]["value"][1]])     # FS, BL, WL of the model's origin
FINISHES = paint.FINISHES | cabin.FINISHES | crew.FINISHES
COLOURS = {k: v[0] for k, v in FINISHES.items()}
SURFACES = {k: v[1:] for k, v in FINISHES.items()}

# The sheets the paint lies on: the body to the wing's leading edge, the body behind it with the gear pods, the wings
# inside the crank and the outer ones, the fins with the tailplane, the nacelles, all that is not skin, and the cockpit with its pilot
SHEETS = ("nose", "body", "wings", "fins", "nacelles", "fittings", "cockpit")
ABOARD = ("cockpit", "cockpit_canopy", "pilot")      # those the engine hides from the pilot's own seat
NOSE = 340.0      # behind the canopy's fairing
APART = {"glass", "combiner", "windscreen", "lens", "port", "starboard", "tail", "flash", "lights", "amber"}      # see-through or lit: a material each, a lamp's by the name the game lights it by (engine.ts LENSES), which no sheet may bear
HEADS = {
	"wings": {"middle", "outer", "tip", "aileron", "flap", "slat", "fence", "cove"},
	"fins": {"fin", "rudder", "tailplane", "elevator", "tab"},
	"nacelles": {"cowl", "exhaust", "pylon_nacelle", "saddle"},
}
WINGS = tuple(f"wing_{word}" for _, word in exterior.SIDES)      # what bends under load by a shape key
OPEN = {"bay", "gear", "tyre", "wheel", "brake", "steel", "chrome", "bare", "copper", "brown", "olive", "hose", "white"}      # what is seen with the gear down and the doors open
DOWN = {"gear.doors": 1.0, "gear.nose": 1.0, "gear.main": 1.0, "speedbrake": 1.0, "receptacle": 1.0}
SHARES = {"paint": 1.0, "radome": 1.0, "duct": 0.5, "bay": 0.6, "dark": 0.2, "gap": 0.25, "seal": 0.5, "tyre": 0.9, "wheel": 1.0, "gear": 0.9, "fan": 0.5, "spinner": 1.0, "hose": 0.5, "burnt": 0.7, "slipway": 1.0, "frame": 0.9}


def blender(p):
	# exterior.py's frame to Blender's axes, metres
	p = np.asarray(p, float) - ORIGIN
	return np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) * INCH


def heading(v):
	d = np.array([-v[0], v[2], v[1]], float)
	return [round(float(x), 5) + 0.0 for x in d / np.linalg.norm(d)]


def sorter(parts):
	# sheet(node, island, finish) -> the material a face wears
	reach = {}
	for part in parts.values():
		stations = ORIGIN[0] - np.array(part.vertices)[:, 0] / INCH
		for face, island in zip(part.faces, part.islands):
			reach[island] = max(reach.get(island, -1e9), stations[face].max())
	of = {head: sheet for sheet, heads in HEADS.items() for head in heads}

	def sheet(node, island, finish):
		if finish in APART:
			return finish
		if node in ABOARD:
			return "cockpit"
		if finish not in paint.MARKED or node.startswith("pylon_"):
			return "fittings"
		return of.get(island.split(".")[0]) or ("nose" if reach[island] <= NOSE else "body")
	return sheet


def opened(joints, drives):
	# Each node's move from rest with its drives at some values, in Blender's axes: (turn, shift)
	mirror, found, out = np.diag([-1.0, -1.0, 1.0]), {}, {}
	for name in joints:
		turn, shift = rig.chained(joints, name, lambda joint: drives.get(joint.get("drive"), 0.0), found)
		out[name] = mirror @ turn @ mirror, mirror @ (turn @ ORIGIN + shift - ORIGIN) * INCH
	return out


def dressed(name, parts, joints, size):
	# How the painted model is dressed (blend.Dress)
	import blend

	carried = lambda node: node.startswith("pylon_")
	body = lambda node: not carried(node)
	poses = {"rest": ({}, body, body), "down": (opened(joints, DOWN), body, body), "stores": ({}, lambda node: True, carried)}

	def pose(island, finish):
		head = island.split(".")[0]
		if head == "pylon":
			return "stores"
		return "down" if finish in OPEN else "rest"

	dense = lambda island, finish: SHARES.get(finish, 0.6) * (2 if island.startswith("gun.housing") else 1)      # a tooth's tip lies across its slant
	return blend.Dress(name, {k: size // 2 if k == "cockpit" else size for k in SHEETS}, sorter(parts), dense, COLOURS, SURFACES, paint.Paint(ORIGIN, FINISHES), reach=0.9, poses=poses, pose=pose, facing=True)


def scheduled(joint):
	# A joint as the points file has it. Both frames are right-handed, so a turn keeps its sign
	kind = joint["motion"]
	number = lambda v: round(float(v), 6) + 0.0
	if kind == "morph":
		return {"motion": "morph", "morphs": joint.get("morphs") or {"flex": {"drive": "load", "keys": [[v, v] for v in flex.LOADS]}}}
	if kind == "bend":
		return {"motion": "bend", "axis": heading(joint["axis"]), "direction": heading(joint["direction"]), "drive": "load", "keys": [[number(a), number(b), number(c * INCH)] for a, b, c in joint["keys"]]}
	entry = {"motion": kind, "drive": joint["drive"], "keys": [[number(a), number(b * (INCH if kind == "slide" else 1))] for a, b in joint["keys"]]}
	if kind != "show":
		entry["axis"] = heading(joint["axis"])
	return entry


def parted(part):
	"""Takes out each pair of faces lying back to back on the same corners: the ends of two lengths of one part that meet
	there, which nothing sees, or the two sides of an edge drawn out to no thickness."""
	corner = np.unique(np.floor(np.array(part.vertices, float) / 2e-5 + 0.123).astype(np.int64), axis=0, return_inverse=True)[1].ravel()
	waiting, gone = {}, set()
	for k, f in enumerate(part.faces):
		ring = [int(corner[i]) for i in f]
		first = ring.index(min(ring))
		ring = tuple(ring[first:] + ring[:first])
		behind = waiting.pop((ring[0],) + ring[:0:-1], None)   # the same corners the other way round
		if behind is None:
			waiting[ring] = k
		else:
			gone |= {k, behind}
	if gone:
		for field in ("faces", "finishes", "flat", "islands", "copies", "smooth"):
			setattr(part, field, [v for k, v in enumerate(getattr(part, field)) if k not in gone])


def owned(parts):
	"""A door's skin takes a patch of the sheet for itself, apart from the skin it was cut from: slimmed each by itself
	(thin.py), the two draw the line between them their own way, and would lie over one another on one patch."""
	skin = set(parts["airframe"].islands)
	for name, part in parts.items():
		if name != "airframe":
			part.islands = [f"{island}.{name}" if island in skin else island for island in part.islands]


def model():
	# The model at rest: (parts in Blender's axes, joints, how far anything is left behind by the bending wing)
	m = exterior.assemble()
	vertices, joints = rig.rest(m.parts, m.joints)
	left = flex.fill(vertices, joints)
	for name, part in m.parts.items():
		p = blender(vertices[name])
		if not np.isfinite(p).all():
			raise ValueError(f"{name}: places that are not numbers")
		part.vertices = [tuple(v) for v in p]
		part.flat = [np.asarray(q, float) * INCH for q in part.flat]
		parted(part)
	parts = {n: p for n, p in sorted(m.parts.items()) if p.faces}
	owned(parts)
	return parts, joints, left


def placed(parts, joints):
	# The points file's places, off the model as model() gives it
	vertices = {n: np.asarray(p.vertices, float) * [-1, -1, 1] / INCH + ORIGIN for n, p in parts.items()}

	def faces(node, island):
		part = parts[node]
		found = [vertices[node][list(f)].mean(0) for f, i in zip(part.faces, part.islands) if i.startswith(island)]
		if not found:
			raise ValueError(f"{node} has no island {island}")
		return np.array(found)
	return places.points(vertices, joints, faces, ORIGIN)


# How long each mechanism takes, seconds, and the shares of the gear's stroke each part of it moves in, for the viewer and
# the engine: all guessed but the gear's stroke, which is the flight core's own guess (a10c.go Gear.Travel). The nose
# leg swings only past its fore door's open place, as sweep.py holds it
MOTION = {
	"gear": {"down": {"doors": [0.0, 0.2], "nose": [0.2, 1.0], "main": [0.0, 1.0]}, "up": {"nose": [0.0, 0.8], "main": [0.0, 1.0], "doors": [0.8, 1.0]}},
	"seconds": {"gear": 6.0, "canopy": 8.0, "receptacle": 2.0},
}

PREVIEW = {"azimuth": 20, "elevation": -12}      # degrees: the side the flight setup's pages picture it from, every station's stores in sight


def main():
	import bpy
	import blend
	import thin
	import unseen

	arguments, options = sys.argv[sys.argv.index("--") + 1 :], {}
	for option in ("--cache", "--images", "--size"):
		if option in arguments:
			i = arguments.index(option)
			options[option] = arguments[i + 1]
			del arguments[i : i + 2]
	draft = "--draft" in arguments
	lean = "--whole" not in arguments and (not draft or "--thin" in arguments)      # as few faces as look the same (thin.py), and none that nobody can see (unseen.py)
	arguments = [a for a in arguments if not a.startswith("--")]
	folder = lambda option: Path(options[option]) if option in options else None
	bpy.ops.wm.read_factory_settings(use_empty=True)
	parts, joints, left = model()
	print("left behind by the wing at its limit, in:", {k: round(v, 2) for k, v in left.items()})
	unknown = {f for p in parts.values() for f in p.finishes} - set(COLOURS)
	if unknown:
		raise ValueError(f"finishes without a colour: {sorted(unknown)}")
	points = placed(parts, joints)
	nodes = {n: (blender(j["at"]), j["parent"]) for n, j in joints.items()}
	shaped = lambda f: lambda p: blender(f(np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) / INCH + ORIGIN))      # a move in exterior.py's frame, made in Blender's
	bends = {name: {"flex": shaped(flex.bent)} for name in WINGS}
	bends |= {f"pylon_{number}": {key: shaped(f) for key, f in pylons.shapes(number).items()} for number in range(1, 12)}
	normals = {}
	if lean:
		for name, (part, shading) in thin.thinned(parts, set(WINGS), folder("--cache")).items():
			parts[name], normals[name] = part, shading
		for name, keep in unseen.kept(parts, joints, opened, set(thin.CLEAR), folder("--cache")).items():
			parts[name], normals[name] = unseen.left(parts[name], keep, normals[name])
	dress = blend.Dress("a10c", {}, None, None, COLOURS, SURFACES, None) if draft else dressed("a10c", parts, joints, int(options.get("--size", 4096)))
	blend.export(parts, nodes, arguments[0], dress, draft, folder("--cache"), bends, folder("--images"), normals)
	document = {
		"frame": {"origin": {"station": float(ORIGIN[0]), "waterline": float(ORIGIN[2]), "buttline": 0.0}, "unit": "in"},
		"joints": {n: scheduled(j) for n, j in sorted(joints.items()) if j.get("motion")},
		"motion": MOTION,
		"preview": PREVIEW,
		"points": points,
	}
	Path(arguments[1]).write_text(json.dumps(document, indent="\t") + "\n")
	print(f"{sum(len(f) - 2 for p in parts.values() for f in p.faces)} triangles in {len(parts)} parts")


if __name__ == "__main__":
	main()
