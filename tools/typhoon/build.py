# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Typhoon FGR4 (typhoon.glb) and its points file from the numbers in
# facts.json. The shape is made in numpy (exterior.py, fittings.py, gear.py,
# carriage.py on airframe.py's sections); Blender joins, paints and writes it.
#
#   blender -b --factory-startup --python-exit-code 1 -P build.py -- \
#       OUT.glb OUT.json [--draft [--thin] | --whole] [--cache DIR] [--images DIR]
#
# --draft skips the paint, flat colours by finish, and leaves every face in unless --thin is given too. --whole paints
# them all: to hold the build to (same.py), and for the distant stages, whose flood runs in where a wall is missing (far.py).
import json, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
sys.dont_write_bytecode = True
import airframe as A  # noqa: E402
import crew  # noqa: E402
import exterior  # noqa: E402
import flex  # noqa: E402
import lean  # noqa: E402
import paint  # noqa: E402
import places  # noqa: E402
import rig  # noqa: E402
import stores  # noqa: E402
import unseen  # noqa: E402

# Where the model's origin stands: the empty jet's centre of gravity. Guessed:
# 31% of the mean chord, some 8% behind where a delta with this canard balances,
# half a metre ahead of the main wheels, a little over the engines' axes
ORIGIN = np.array([8960.0, 0, -200])
FULL = np.pi

# Every finish: its linear colour (a fourth number is how solid it is), roughness and metalness
FINISHES = {
	"paint": (paint.SKIN, 0.62, 0), "radome": ((0.275, 0.283, 0.262), 0.60, 0), "pod": (paint.SKIN, 0.62, 0), "cone": ((0.168, 0.173, 0.161), 0.5, 0), "door": (paint.SKIN, 0.62, 0),
	"glass": ((0.35, 0.37, 0.36, 0.22), 0.05, 0), "sensor": ((0.012, 0.010, 0.012), 0.06, 0), "frame": ((0.05, 0.05, 0.05), 0.6, 0), "seal": ((0.025, 0.025, 0.026), 0.8, 0),
	"bay": ((0.62, 0.62, 0.58), 0.6, 0), "duct": ((0.55, 0.57, 0.57), 0.45, 0), "gear": ((0.62, 0.63, 0.62), 0.42, 0), "steel": ((0.40, 0.40, 0.40), 0.35, 1), "oleo": ((0.60, 0.60, 0.61), 0.12, 1),
	"tyre": ((0.018, 0.018, 0.019), 0.85, 0), "wheel": ((0.55, 0.56, 0.56), 0.45, 0), "hub": ((0.55, 0.56, 0.56), 0.45, 0), "rubber": ((0.03, 0.03, 0.03), 0.8, 0),
	"dark": ((0.02, 0.02, 0.021), 0.8, 0), "gap": ((0.03, 0.03, 0.032), 0.8, 0), "groove": ((0.23, 0.24, 0.22), 0.7, 0), "cove": ((0.25, 0.26, 0.24), 0.7, 0), "soot": ((0.06, 0.055, 0.05), 0.85, 0),
	"cable": ((0.03, 0.03, 0.03), 0.6, 0), "pipe": ((0.42, 0.42, 0.40), 0.4, 1), "hose": ((0.03, 0.12, 0.42), 0.5, 0), "linkage": ((0.30, 0.29, 0.27), 0.45, 1), "holder": ((0.17, 0.15, 0.13), 0.5, 1),
	"metal": ((0.27, 0.24, 0.21), 0.42, 1), "burnt": ((0.16, 0.13, 0.11), 0.5, 1), "bare": ((0.45, 0.45, 0.45), 0.35, 1), "bronze": ((0.33, 0.22, 0.11), 0.45, 1), "ring": ((0.20, 0.18, 0.16), 0.5, 1), "perforated": ((0.40, 0.39, 0.37), 0.5, 1),
	"flap": ((0.15, 0.13, 0.12), 0.55, 1), "petal": ((0.10, 0.09, 0.085), 0.6, 1), "liner": ((0.36, 0.34, 0.29), 0.75, 0), "ramp": (paint.SKIN, 0.62, 0), "hook": ((0.31, 0.31, 0.27), 0.55, 0.2), "shoe": ((0.17, 0.18, 0.18), 0.45, 0.4), "brace": ((0.36, 0.325, 0.245), 0.5, 0.3),
	"tan": ((0.38, 0.29, 0.18), 0.7, 0), "aerial": ((0.025, 0.026, 0.028), 0.6, 0), "vane": ((0.35, 0.33, 0.30), 0.4, 1), "tip": ((0.40, 0.40, 0.40), 0.3, 1), "panel": ((0.55, 0.48, 0.28), 0.6, 0), "lights": ((0.31, 0.32, 0.15), 0.4, 0), "burner": ((0.05, 0.046, 0.042), 0.85, 0),
	"port": ((0.45, 0.02, 0.015), 0.15, 0), "strobe": ((0.45, 0.02, 0.015), 0.15, 0), "starboard": ((0.01, 0.25, 0.08), 0.15, 0), "tail": ((0.70, 0.70, 0.66), 0.1, 0), "red": ((0.50, 0.015, 0.012), 0.4, 0), "green": ((0.01, 0.25, 0.08), 0.15, 0), "yellow": ((0.70, 0.48, 0.02), 0.5, 0), "amber": ((0.42, 0.22, 0.05), 0.5, 0), "lens": ((0.70, 0.70, 0.66), 0.1, 0), "lamp": ((0.78, 0.78, 0.74), 0.12, 0),
} | crew.FINISHES
COLOURS = {k: v[0] for k, v in FINISHES.items()}
SURFACES = {k: v[1:] for k, v in FINISHES.items()}


# The sheets the paint lies on: the nose as far back as NOSE, the rest of the body and the fin, the wings with the
# canards and pods, all that is not skin, and what is seen through the glass. What is see-through or lit keeps a material of its own
SHEETS = {"nose": 4096, "aft": 4096, "wings": 4096, "fittings": 4096, "cockpit": 4096}
NOSE = 7450.0
APART = {"glass", "sensor", "lens", "lamp", "port", "starboard", "tail", "strobe", "lights", "burner"}      # the engine lights the last six by these names: the position lights, the beacons, the strips and the reheat
SKINS = paint.MARKED | {"groove", "cove", "panel"}
STORES = ("tank", "pylon", "rail")     # the nodes that come off with the stores
BAYS = ("main.", "nose.")     # the islands of the undercarriage's bays: what shows of them only with the doors open is a node of its own, `wells`, which the game draws only then (joints.ts)
ABOARD = ("cockpit", "cockpit_canopy", "canopy_jack", "canopy_jack_rod", "pilot")      # and those the engine hides from the pilot's own seat
OPEN = {"bay", "gear", "tyre", "wheel", "hub", "steel", "oleo", "pipe", "cable", "hose", "linkage", "rubber", "bronze", "holder"}    # what is seen with the gear down and the doors open
DOWN = {"gear.doors": 0.5, "gear.nose": 1.0, "gear.main": 1.0, "speedbrake": 1.0, "probe": 1.0, "parachute": 0.0, "slat": 0.34}
SHARES = {"duct": 0.4, "liner": 0.5, "bay": 0.45, "dark": 0.2, "gap": 0.2, "groove": 0.3, "cove": 0.35, "soot": 0.35, "pipe": 0.5, "holder": 0.5, "metal": 0.8, "perforated": 2.0, "tyre": 0.9, "door": 2.5, "gear": 1.0, "paint": 1.0, "seal": 0.4, "cable": 0.4}


# How long each mechanism takes, and the gear's order as shares of its stroke either way: all guessed, from how other
# fighters' look on film. The body doors' drive runs the whole stroke, in which they open and shut again (rig.passing)
GEAR = {"doors": [0.0, 1.0], "nose": [0.18, 0.78], "main": [0.18, 0.82]}
MOTION = {"seconds": {"canopy": 8.0, "probe": 5.0, "hook": 1.5, "parachute": 0.3, "intake": 1.0}, "gear": {"up": GEAR, "down": GEAR}}


def sorter(parts):
	# sheet(node, island, finish) -> the material a face wears
	reach = {}
	for part in parts.values():
		vertices = ORIGIN[0] - np.array(part.vertices)[:, 0] * 1000
		for face, island in zip(part.faces, part.islands):
			reach[island] = max(reach.get(island, -1e9), vertices[face].max())

	def sheet(node, island, finish):
		if finish in APART:
			return finish
		if node in ABOARD:
			return "cockpit"
		head = island.split(".")[0]
		if head in ("wing", "slat", "flaperon", "jack", "track", "pod") or island.startswith(("canard.left", "canard.right")):
			return "wings"
		if finish not in SKINS or node.startswith(STORES):
			return "fittings"
		return "nose" if reach[island] <= NOSE else "aft"
	return sheet


def apart(parts):
	# The painter dresses a sheet as the cockpit's or as the skin's, never both: said here, not an hour into the bakes
	sheet, kinds = sorter(parts), {}
	for node, part in parts.items():
		for island, finish in zip(part.islands, part.finishes):
			kinds.setdefault(sheet(node, island, finish), {}).setdefault(finish.startswith(("pit_", "crew_")), f"{node} {island} {finish}")
	mixed = {k: sorted(v.values()) for k, v in kinds.items() if len(v) > 1}
	if mixed:
		raise ValueError(f"sheets shared by the cockpit and the skin: {mixed}")


def opened(joints, drives):
	# Each node's move from rest with its drives at some values, in Blender's axes: (turn, shift)
	mirror, found, out = np.diag([-1.0, -1.0, 1.0]), {}, {}
	for name in joints:
		turn, shift = rig.chained(joints, name, lambda joint: drives.get(joint.get("drive"), 0.0), found)
		out[name] = mirror @ turn @ mirror, mirror @ (turn @ ORIGIN + shift - ORIGIN) / 1000
	return out


def blender(p):
	# Working frame to Blender's axes, metres
	p = np.asarray(p, float) - ORIGIN
	return np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) / 1000


def engine(p, digits=5):
	x, y, z = (np.asarray(p, float) - ORIGIN) / 1000
	return [round(float(v), digits) + 0.0 for v in (-x, z, y)]


def heading(v):
	d = np.array([-v[0], v[2], v[1]], float)
	return [round(float(x), 5) + 0.0 for x in d / np.linalg.norm(d)]


def scheduled(joint):
	# A joint as the points file has it
	kind, k = joint["motion"], 1 / 1000 if joint["motion"] == "slide" else 1.0
	number = lambda v: round(float(v), 6) + 0.0
	if kind == "morph":
		return {"motion": "morph", "morphs": {"flex": {"drive": "load", "keys": [[v, v] for v in flex.LOADS]}}}
	if kind == "bend":
		return {"motion": "bend", "axis": heading(joint["axis"]), "direction": heading(joint["direction"]), "drive": "load", "keys": [[number(a), number(b), number(c / 1000)] for a, b, c in joint["keys"]]}
	keys = [[number(a), number(b * k)] for a, b in joint["keys"]]
	if kind == "slide" and joint["drive"].startswith("oleo."):
		keys = [[0.0, 0.0], [1.0, 1.0]]
	entry = {"motion": kind, "drive": joint["drive"], "keys": keys}
	if kind != "show":
		entry["axis"] = heading(joint["axis"])
	return entry


def model():
	# The model at rest: (parts in Blender's axes, joints, how far anything is left behind by the bending wing, the points file's places)
	m = exterior.assemble(crew.aboard)
	vertices, joints = rig.rest(m.parts, m.joints)
	left = flex.fill(vertices, joints)
	points = places.points({n: np.asarray(v, float) for n, v in vertices.items()}, joints, ORIGIN)
	for name, part in m.parts.items():
		p = blender(vertices[name])
		if not np.isfinite(p).all():
			raise ValueError(f"{name}: places that are not numbers")
		part.vertices = [tuple(v) for v in p]
		part.flat = [np.asarray(q, float) / 1000 for q in part.flat]
	return {n: p for n, p in sorted(m.parts.items()) if p.faces}, joints, left, points


def main():
	import bpy
	import blend

	arguments, options = sys.argv[sys.argv.index("--") + 1 :], {}
	for option in ("--cache", "--images"):
		if option in arguments:
			i = arguments.index(option)
			options[option] = Path(arguments[i + 1])
			del arguments[i : i + 2]
	draft = "--draft" in arguments
	fewer = "--whole" not in arguments and (not draft or "--thin" in arguments)
	arguments = [a for a in arguments if a not in ("--draft", "--thin", "--whole")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	parts, joints, left, points = model()
	print("left behind by the wing at 9 g, mm:", {k: round(v, 1) for k, v in left.items()})
	unknown = {f for p in parts.values() for f in p.finishes} - set(COLOURS)
	if unknown:
		raise ValueError(f"finishes without a colour: {sorted(unknown)}")
	apart(parts)
	placed = {n: (blender(j["at"]), j["parent"]) for n, j in joints.items()}
	bends = {f"{part}_{word}": lambda p: blender(flex.bent(np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) * 1000 + ORIGIN)) for part in ("wing", "wing_outer") for _, word in exterior.SIDES}
	carried = lambda node: node.startswith(STORES)
	poses = {"rest": ({}, lambda n: not carried(n), lambda n: not carried(n)), "down": (opened(joints, DOWN), lambda n: not carried(n), lambda n: not carried(n)), "stores": ({}, lambda n: True, carried)}

	def pose(island, finish):
		if paint.region(island) in (None, "pylon", "pylon_inner", "pylon_centre") and island.split(".")[0].startswith(("tank", "rail", "pylon", "chaff")):
			return "stores"
		return "down" if finish in OPEN or finish == "ramp" and island.startswith(("wing", "slat")) else "rest"
	def dense(island, finish):
		if island.startswith("pit."):
			return crew.dense(island)
		return SHARES.get(finish, 1.0 if finish.startswith("crew_") else 0.7)
	dress = blend.Dress("typhoon", SHEETS, sorter(parts), dense, COLOURS, SURFACES, crew.Paint(paint.Paint(ORIGIN, FINISHES), ORIGIN), reach=0.6, poses=poses, pose=pose, facing=True)
	normals = {}
	if fewer:     # as few faces as look the same, and none that nobody can see
		for name, (part, shading) in lean.thinned(parts, bends, options.get("--cache")).items():
			parts[name], normals[name] = part, shading
		for name, keep in unseen.kept(parts, joints, opened, set(lean.CLEAR), options.get("--cache")).items():
			if not keep.any():
				raise ValueError(f"{name}: none of it shows in any pose, so unseen.py's POSES lack one that shows it")
			parts[name], normals[name] = unseen.left(parts[name], keep, normals[name])
		shut = unseen.kept(parts, joints, opened, set(lean.CLEAR), options.get("--cache"), poses=unseen.SHUT)["airframe"]      # what shows round the shut doors stays with the skin
		inside = np.array([island.startswith(BAYS) for island in parts["airframe"].islands]) & ~shut
		for name, own in (("wells", inside), ("airframe", ~inside)):
			parts[name], normals[name] = unseen.left(parts["airframe"], own, normals["airframe"])
		parts = dict(sorted(parts.items()))
	blend.export(parts, placed, arguments[0], dress, draft, options.get("--cache"), bends, options.get("--images"), normals=normals)
	if normals:
		flex.shade(arguments[0], ORIGIN)
	print(f"{sum(len(f) - 2 for p in parts.values() for f in p.faces)} triangles in {len(parts)} parts", flush=True)
	document = {
		"frame": {"origin": {"station": float(ORIGIN[0]), "height": float(ORIGIN[2]), "lateral": 0.0, "about": "the empty centre of gravity, guessed; millimetres aft of the radome's tip and up from it"}},
		"joints": {n: scheduled(j) for n, j in sorted(joints.items()) if j.get("motion")},
		"motion": MOTION,
		"preview": {"azimuth": 20, "elevation": -12},
		"points": points,
		**stores.measured("typhoon"),
	}
	Path(arguments[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
