# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the F-16C Block 52 (f16c52.glb), or with --plus the Block 52+
# (f16c52plus.glb), and its points file from the numbers in facts.json. The shape
# is made in numpy (exterior.py, details.py, gear.py on airframe.py's sections);
# Blender joins, paints and writes it.
#
#   blender -b --factory-startup --python-exit-code 1 -P build.py -- \
#       OUT.glb OUT.json [--plus] [--draft] [--size N] [--cache DIR] [--images DIR]
#
# --draft skips the paint: flat colours by finish. --size: texels a side of each
# painted sheet, 4096 unless given.
import json, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
sys.dont_write_bytecode = True
import crew  # noqa: E402
import exterior  # noqa: E402
import flex  # noqa: E402
import paint  # noqa: E402
import parachute  # noqa: E402
import pit  # noqa: E402
import places  # noqa: E402
import rig  # noqa: E402
import surfaces  # noqa: E402
import thin  # noqa: E402
import unseen  # noqa: E402

INCH = 0.0254
ORIGIN = np.array([320.655, 0.0, 99.105])     # FS, BL, WL of the model's origin (facts.json `frame`)
SKIN = (0.262, 0.279, 0.289)     # until the paint: near FS 36270, linear

# The lamps' clear glasses, named for what the engine lights them as (engine.ts LENSES): the tips' over red and green, the
# tail's, the fin's strobe and the formation lamps. The coloured ones are "port" and "starboard"
CLEAR = ("port_clear", "starboard_clear", "tail_clear", "flash", "formation")

# Every finish: its linear colour (a fourth number is how solid it is), roughness and metalness
FINISHES = {
	"paint": (SKIN, 0.62, 0), "radome": ((0.215, 0.226, 0.232), 0.6, 0), "glass": ((0.42, 0.36, 0.22, 0.24), 0.05, 0), "seal": ((0.03, 0.03, 0.031), 0.8, 0), "black": ((0.022, 0.022, 0.023), 0.65, 0),
	"bay": ((0.68, 0.68, 0.63), 0.55, 0), "duct": ((0.70, 0.70, 0.66), 0.45, 0), "gear": ((0.72, 0.73, 0.71), 0.42, 0), "steel": ((0.42, 0.42, 0.42), 0.35, 1), "oleo": ((0.62, 0.62, 0.63), 0.12, 1), "bare": ((0.27, 0.265, 0.255), 0.42, 0.6),
	"tyre": ((0.018, 0.018, 0.019), 0.88, 0), "wheel": ((0.70, 0.71, 0.70), 0.45, 0), "brake": ((0.10, 0.10, 0.10), 0.6, 0.5), "plate": ((0.02, 0.02, 0.022), 0.6, 0), "cable": ((0.025, 0.025, 0.026), 0.6, 0), "pipe": ((0.42, 0.42, 0.40), 0.4, 1), "bronze": ((0.36, 0.24, 0.11), 0.45, 1),
	"dark": ((0.015, 0.015, 0.016), 0.85, 0), "gap": ((0.03, 0.03, 0.032), 0.8, 0), "burnt": ((0.17, 0.155, 0.14), 0.5, 1), "nozzle": ((0.10, 0.093, 0.085), 0.55, 1), "liner": ((0.15, 0.085, 0.045), 0.8, 0), "burner": ((0.045, 0.040, 0.034), 0.7, 0),
	"launcher": ((0.30, 0.315, 0.32), 0.6, 0), "rail": ((0.10, 0.10, 0.105), 0.5, 0.3), "tank": ((0.262, 0.279, 0.289), 0.6, 0), "pod": ((0.27, 0.285, 0.295), 0.55, 0), "window": ((0.012, 0.02, 0.05), 0.06, 0),
	**{k: ((0.80, 0.80, 0.76), 0.1, 0) for k in CLEAR}, "starboard": ((0.01, 0.26, 0.09), 0.12, 0), "port": ((0.46, 0.02, 0.015), 0.12, 0), "lamp": ((0.80, 0.80, 0.76), 0.12, 0),
} | pit.FINISHES | crew.FINISHES | parachute.FINISHES
COLOURS = {k: v[0] for k, v in FINISHES.items()}
SURFACES = {k: v[1:] for k, v in FINISHES.items()}

# The sheets the paint lies on: the nose back to the intake's joint, the body behind it, the tail with its fins, the
# wings with the conformal tanks, all that is not skin, and what is seen through the glass
SHEETS = ("nose", "body", "tail", "wings", "fittings", "cockpit")
NOSE = 229.0      # the pane's aft end; the forward body's own ends at 215
APART = {"glass", "hud", "window", *CLEAR, "port", "starboard", "lamp", "burner"}      # see-through or lit, the flameholder by the engine with the reheat: a material each
STORES = ("tank_", "pylon_", "rail_", "pod_")      # the nodes that come off with the stores
ABOARD = ("cockpit", "cockpit_canopy", "pilot")      # and those the engine hides from the pilot's own seat
WINGS = {"box", "tip", "slat", "flaperon", "horn", "conformal"}
TAIL = {"fin", "rudder", "fairing", "chute", "housing", "shelf", "brake", "ventral", "stabilator"}
OPEN = {"bay", "gear", "tyre", "wheel", "brake", "steel", "oleo", "pipe", "cable", "bronze", "plate"}      # what is seen with the gear down and the doors open
DOWN = {"gear.doors": 1.0, "gear.nose": 1.0, "gear.main": 1.0, "speedbrake": 1.0, "receptacle": 1.0}
SHARES = {"duct": 0.35, "bay": 0.45, "dark": 0.2, "gap": 0.2, "pipe": 0.5, "cable": 0.4, "seal": 0.4, "paint": 1.0, "radome": 0.8, "tyre": 0.9, "wheel": 1.0, "gear": 0.9, "tank": 0.7, "nozzle": 0.7, "liner": 0.5, "burnt": 1.0, "pit_wall": 0.4, "pit_dark": 0.25}


def blender(p):
	# exterior.py's frame to Blender's axes, metres
	p = np.asarray(p, float) - ORIGIN
	return np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) * INCH


def engine(p, digits=5):
	x, y, z = (np.asarray(p, float) - ORIGIN) * INCH
	return [round(float(v), digits) + 0.0 for v in (-x, z, y)]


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

	def sheet(node, island, finish):
		if finish in APART:
			return finish
		if node in ABOARD:
			return "cockpit"
		head = island.split(".")[0]
		if finish not in paint.MARKED and head not in ("housing", "petal", "lip") or node.startswith(STORES):
			return "fittings"
		if head in WINGS:
			return "wings"
		if head in TAIL or head in ("petal", "lip"):
			return "tail"
		return "nose" if reach[island] <= NOSE else "body"
	return sheet


def opened(joints, drives):
	# Each node's move from rest with its drives at some values, in Blender's axes: (turn, shift)
	mirror, found, out = np.diag([-1.0, -1.0, 1.0]), {}, {}
	for name in joints:
		turn, shift = rig.chained(joints, name, lambda joint: drives.get(joint.get("drive"), 0.0), found)
		out[name] = mirror @ turn @ mirror, mirror @ (turn @ ORIGIN + shift - ORIGIN) * INCH
	return out


def dressed(name, parts, joints, plus, size):
	# How the painted model is dressed (blend.Dress)
	import blend

	carried = lambda node: node.startswith((*STORES, "conformal_"))
	body = lambda node: not carried(node)
	poses = {"rest": ({}, body, body), "down": (opened(joints, DOWN), body, body), "stores": ({}, lambda node: True, carried)}

	def pose(island, finish):
		head = island.split(".")[0]
		if head.startswith(STORES) or head == "conformal":
			return "stores"
		return "down" if finish in OPEN or head == "brake" else "rest"

	dense = lambda island, finish: SHARES.get(finish, 0.8 if finish.startswith("crew_") else 0.6)
	return blend.Dress(name, {k: size // 2 if k == "cockpit" else size for k in SHEETS}, sorter(parts), dense, COLOURS, SURFACES, paint.Paint(ORIGIN, FINISHES, plus), reach=0.6, poses=poses, pose=pose, facing=True)


def scheduled(joint):
	# A joint as the points file has it. Both frames are right-handed, so a turn keeps its sign
	kind = joint["motion"]
	number = lambda v: round(float(v), 6) + 0.0
	if kind == "morph":
		return {"motion": "morph", "morphs": {"flex": {"drive": "load", "keys": [[v, v] for v in flex.LOADS]}}}
	if kind == "bend":
		return {"motion": "bend", "axis": heading(joint["axis"]), "direction": heading(joint["direction"]), "drive": "load", "keys": [[number(a), number(b), number(c * INCH)] for a, b, c in joint["keys"]]}
	entry = {"motion": kind, "drive": joint["drive"], "keys": [[number(a), number(b * (INCH if kind == "slide" else 1))] for a, b in joint["keys"]]}
	if kind != "show":
		entry["axis"] = heading(joint["axis"])
	return entry


def model(plus=False):
	# The model at rest: (parts in Blender's axes, joints, how far anything is left behind by the bending wing)
	m = exterior.assemble(plus)
	vertices, joints = rig.rest(m.parts, m.joints)
	left = flex.fill(vertices, joints)
	for name, part in m.parts.items():
		p = blender(vertices[name])
		if not np.isfinite(p).all():
			raise ValueError(f"{name}: places that are not numbers")
		part.vertices = [tuple(v) for v in p]
		part.flat = [np.asarray(q, float) * INCH for q in part.flat]
	return {n: p for n, p in sorted(m.parts.items()) if p.faces}, joints, left


def placed(parts, joints, plus):
	# The points file's places, off the model as model() gives it
	back = lambda p: np.asarray(p, float) * [-1, -1, 1] / INCH + ORIGIN
	vertices, wing = {n: back(p.vertices) for n, p in parts.items()}, surfaces.Wing()

	def faces(node, island):
		part = parts[node]
		found = [vertices[node][list(f)].mean(0) for f, i in zip(part.faces, part.islands) if i.startswith(island)]
		if not found:
			raise ValueError(f"{node} has no island {island}")
		return np.array(found)

	under = lambda s, b: wing.point((np.asarray(s, float) - surfaces.line(wing.leading, b)) / wing.chord(b), b, -1)[..., 1]

	solid = {n: vertices[n][np.array([(f[0], f[k], f[k + 1]) for f in map(list, p.faces) for k in range(1, len(f) - 1)])] for n, p in parts.items()}
	return places.points(vertices, joints, faces, under, ORIGIN, solid, plus)


def measured(name):
	# The sizes each distant stage stands in below, which claude/scripts/air/stagemeasure.py measures in the game into the
	# installed points file: carried over until it measures again. A build on another machine finds none, so check for
	# them when its points file is copied in.
	assets = HERE.parent.parent / "web/src/assets"
	path = next((p for p in (assets / f"{name}.json", assets / f"{name}-new.json") if p.exists()), None)
	stages = json.loads(path.read_text()).get("stages") if path else None
	return {"stages": stages} if stages else {}


def main():
	import bpy
	import blend

	arguments, options = sys.argv[sys.argv.index("--") + 1 :], {}
	for option in ("--cache", "--images", "--size"):
		if option in arguments:
			i = arguments.index(option)
			options[option] = arguments[i + 1]
			del arguments[i : i + 2]
	draft, plus = "--draft" in arguments, "--plus" in arguments
	whole = "--whole" in arguments     # every triangle left in what shows, to hold the thinned one to (same.py)
	arguments = [a for a in arguments if not a.startswith("--")]
	folder = lambda option: Path(options[option]) if option in options else None
	bpy.ops.wm.read_factory_settings(use_empty=True)
	parts, joints, left = model(plus)
	print("left behind by the wing at 9 g, in:", {k: round(v, 2) for k, v in left.items()})
	unknown = {f for p in parts.values() for f in p.finishes} - set(COLOURS)
	if unknown:
		raise ValueError(f"finishes without a colour: {sorted(unknown)}")
	points = placed(parts, joints, plus)
	nodes = {n: (blender(j["at"]), j["parent"]) for n, j in joints.items()}
	bends = {f"{name}_{word}": lambda p: blender(flex.bent(np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) / INCH + ORIGIN)) for _, word in exterior.SIDES for name in ("wing", "wing_outer")}
	name = "f16c52plus" if plus else "f16c52"
	dress = blend.Dress(name, {}, None, None, COLOURS, SURFACES, None) if draft else dressed(name, parts, joints, plus, int(options.get("--size", 4096)))
	normals = {}
	if not draft or "--thin" in sys.argv:     # as few faces as look the same (thin.py), and none that nobody can see (unseen.py)
		if not whole:
			for node, (part, shading) in thin.thinned(parts, bends, folder("--cache")).items():
				parts[node] = part
				if shading is not None:
					normals[node] = shading
		for node, keep in unseen.kept(parts, joints, opened, points["sheds"].values(), set(thin.CLEAR), folder("--cache")).items():
			parts[node], shading = unseen.left(parts[node], keep, normals.get(node))
			if shading is not None:
				normals[node] = shading
	blend.export(parts, nodes, arguments[0], dress, draft, folder("--cache"), bends, folder("--images"), normals=normals)
	flex.shade(arguments[0], ORIGIN)
	print(f"{sum(len(f) - 2 for p in parts.values() for f in p.faces)} triangles in {len(parts)} parts", flush=True)
	document = {
		"frame": {"origin": {"station": float(ORIGIN[0]), "waterline": float(ORIGIN[2]), "buttline": 0.0}, "unit": "in"},
		"preview": {"azimuth": 25, "elevation": -14},     # where the flight setup pages picture it from: at least 30% of every station's store shows past the intake and tanks
		"joints": {n: scheduled(j) for n, j in sorted(joints.items()) if j.get("motion")},
		"points": points,
		**measured(name),
	}
	Path(arguments[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
