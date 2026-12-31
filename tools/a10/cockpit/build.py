# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the A-10C's cockpit as the pilot sees it (a10c-cockpit.glb) and its points file, after the F-16's build. The shape is made in numpy:
# panels.py lays panels.json, front.py the shield, displays and head-up display, shell.py what closes it round, seat.py and
# hands.py the seat, stick, throttles, pedals, pull handles and air ducts; lining.py paints it. Blender joins, shades and writes one skinned mesh
# a sheet, every control a bone (the game's cockpit.ts reads the points file).
#
#   blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json [--quick] [--whole] [--cache DIR] [--images DIR]
#
# --quick paints small sheets, for a look. The model goes in fewer triangles (../thin.py) and without the faces the pilot can
# never see (unseen.py); --whole keeps them all, to compare with.
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]
sys.dont_write_bytecode = True
from cockpit import front  # noqa: E402
from cockpit import hands  # noqa: E402
from cockpit import kit  # noqa: E402
from cockpit import lining  # noqa: E402
from cockpit import panels  # noqa: E402
from cockpit import seat  # noqa: E402
from cockpit import shell  # noqa: E402
from cockpit import unseen as hidden  # noqa: E402
import thin  # noqa: E402
import unseen  # noqa: E402

ORIGIN = np.array([432.3, 0.0, 100.0]) * kit.I      # the exterior's, its axes here
SHEETS = {"cockpit": 4096, "cockpit_shell": 4096, "cockpit_seat": 4096}
MESHES = {"cockpit": "panels", "cockpit_shell": "panels_shell", "cockpit_seat": "panels_seat", "display": "screens", "lights": "lenses", "glass": "combiner"}
PLAIN = {"screen": "display", "lens": "lights", "glass": "glass"}
SHELL = {"wall": 0.5, "floor": 1.0, "footwell": 0.4, "tray": 0.8, "bulkhead": 0.3, "deck": 0.35, "ledge": 0.8, "hood": 0.9, "shield": 0.9, "sill": 0.8, "quilt": 0.7, "rail": 0.5, "arch": 1.0, "arch.canopy.edge": 0.62, "arch.windscreen.edge": 0.85, "shield.block": 2.0, "pedestal": 0.8, "lattice": 0.7, "projector": 0.7, "sensor": 0.7}      # the words' shares of a texel; two long thin edges take less, or their length sets how fine the whole sheet can be
NEAR = {"seat.pad": 1.5, "seat.lap": 1.3, "seat.shoulder": 1.2, "stick.grip": 1.3, "seat.box": 0.5, "seat.rail": 0.5, "seat.back": 0.6, "seat.tub": 0.6, "main.0": 0.7}      # and those of what lies under the pilot's eye on the third sheet, or behind it, by their first two
WORKED = ("seat", "stick", "throttle", "pedal", "hat", "strap", "brake", "jettison", "disengage", "receiver", "duct")      # what the third sheet holds, by the names' first word
OFF = 0.0001     # metres a surface may move in fewer faces: a fifth of a pixel at the closest zoom
AROUND = ("stick_", "throttle", "seat_bucket", "eject")      # the joints a hand reaches round


def model():
	m = kit.Pit()
	for name, spec in panels.FACTS.items():
		if isinstance(spec, dict) and "middle" in spec:
			panels.lay(m, name, spec)
	front.build(m)
	shell.build(m)
	seat.build(m)
	hands.build(m)
	return m


# --- the points file ---------------------------------------------------------------
def blender(p):
	# Working frame (aft, starboard, up, millimetres) to Blender's axes, metres
	p = np.asarray(p, float) - ORIGIN
	return np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) / 1000


def working(p):
	# And back
	p = np.asarray(p, float) * 1000
	return np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) + ORIGIN


def rounded(v, digits=5):
	return [round(float(x), digits) + 0.0 for x in v]


def turned(v):
	# A way in the working frame, in the engine's
	return np.array([-v[0], v[2], v[1]], float)


def heading(v):
	return rounded(turned(v) / np.linalg.norm(v))


class Points:
	# What the game reads of a cockpit, each place in its joint's frame or, on none, the engine's own
	def __init__(self, m):
		self.m = m

	def place(self, p, joint=None):
		return rounded(turned(np.asarray(p, float) - (ORIGIN if joint in (None, "fixed") else self.m.joints[joint]["at"])) / 1000)

	def joints(self):
		out = {}
		for name, j in sorted(self.m.joints.items()):
			kind, scale = j["motion"], 1 / 1000 if j["motion"] == "slide" else 1.0
			keys = [[round(float(a), 6), round(float(b) * scale, 6) + 0.0] for a, b in j["keys"]]
			if any(b <= a for (a, _), (b, _) in zip(keys, keys[1:])):
				raise ValueError(f"{name}: its keys do not climb: {keys}")
			if not min(b for _, b in keys) <= 0 <= max(b for _, b in keys):
				raise ValueError(f"{name}: it is never where it is drawn: {keys}")
			how = {k: v for k, v in self.m.controls[name].items() if v is not None}
			if isinstance(how.get("springs"), dict):
				how["springs"] = sorted(int(k) for k in how["springs"])
			if "positions" in how and [a for a, _ in keys] != list(range(how["positions"])):
				raise ValueError(f"{name}: {how['positions']} positions, keys at {[a for a, _ in keys]}")
			out[name] = {"motion": kind, "axis": heading(j["axis"]), "drive": j["drive"], "keys": keys, "parent": j["parent"] or "fixed"} | how
		for name, j in out.items():
			if "holds" in j and j["holds"]["drive"] not in {o["drive"] for o in out.values()}:
				raise ValueError(f"{name} holds {j['holds']['drive']}, which nothing drives")
		return out

	def grips(self):
		out = {}
		for name, (middle, radius) in sorted(self.m.grips.items()):
			out[name] = {"centre": self.place(middle, name), "radius": round(radius / 1000, 5)}
		sizes = sized([g["radius"] for g in out.values()])
		for g in out.values():
			g["size"] = next(k for k, v in sizes.items() if v["bound"] is None or g["radius"] <= v["bound"])
		return out, sizes

	def legends(self):
		out = []
		for row in self.m.legends:
			joint = row["joint"] if row["joint"] in self.m.joints else "fixed"
			new = {"text": row["text"], "at": self.place(row["at"], joint), "right": heading(row["right"]), "up": heading(row["up"]), "height": round(row["height"] / 1000, 5), "group": row["group"], "joint": joint}
			new |= {k: row[k] for k in ("lamp", "colour") if row.get(k)}
			if row.get("strokes"):
				new["strokes"] = [[rounded(p, 4) for p in line] for line in row["strokes"]]
			out.append(new)
		return out

	def document(self, window=()):
		m = self.m
		grips, sizes = self.grips()
		faces = lambda corners, joint=None: [self.place(p, joint) for p in corners]
		lamps = {n: {"at": self.place(l["at"], l["joint"]), "normal": heading(l["normal"]), "right": heading(l["right"]), "up": heading(l["up"]), "size": [round(v / 1000, 5) for v in l["size"]], "colour": l["colour"], "joint": l["joint"] or "fixed"} for n, l in sorted(m.lamps.items())}
		mirrors = [{"at": self.place(r["at"], r["joint"]), "normal": heading(r["normal"]), "right": heading(r["right"]), "up": heading(r["up"]), "size": [round(v / 1000, 5) for v in r["size"]], "outline": [rounded(np.asarray(p) / 1000) for p in r["outline"]], "joint": r["joint"]} for r in m.mirrors]
		return {
			"frame": {"origin": {"station": float(ORIGIN[0]), "height": float(ORIGIN[2]), "lateral": 0.0, "about": "the exterior's own: fuselage station, waterline and buttline, millimetres"}},
			"joints": self.joints(),
			"cockpit": {
				"eye": self.place(shell.EYE), "around": [n for n in sorted(m.joints) if n.startswith(AROUND)], "grips": grips, "sizes": sizes, "legends": self.legends(),
				"screens": {n: faces(c) for n, c in sorted(m.screens.items())}, "soft": {n: {"corners": faces(c, j), "joint": j} for n, (c, j) in sorted(m.soft.items())},
				"dials": {n: {"centre": self.place(d["centre"]), "normal": heading(d["normal"]), "up": heading(d["up"]), "radius": round(d["radius"] / 1000, 5)} for n, d in sorted(m.dials.items())}, "lamps": lamps, "mirrors": mirrors, "combiner": [faces(p) for p in m.combiner], "camera": ahead(m), "window": list(window),
			},
		}


def sized(radii):
	# The rings the pointer shows, in three sizes: each holds the largest grip of its group, the groups cut where the rings
	# sit closest round their grips, and only where one grip is a twentieth larger than the next
	steps = sorted(set(radii))
	cuts = [i for i in range(1, len(steps)) if steps[i] >= steps[i - 1] * 1.05]

	def spread(chosen):
		rings = [steps[i - 1] for i in (*chosen, len(steps))]
		return sum(math.log(next(r for r in rings if g <= r) / g) for g in sorted(radii))

	chosen = min(itertools.combinations(cuts, min(2, len(cuts))), key=spread)
	bounds = [round(math.sqrt(steps[i - 1] * steps[i]), 5) for i in chosen] + [None]
	return {name: {"radius": steps[i - 1], "bound": b} for name, i, b in zip(("small", "medium", "large")[-len(bounds):], (*chosen, len(steps)), bounds)}


LEAD = "arch.box.lead.left"      # crosses the head-up glass's upper corner, seen from the seat


def ahead(m):
	# The stretch of that lead which stands before the glass at any height of the seat: the game leaves the symbols behind
	# it undrawn, as it draws them over the finished picture
	part = m.parts["fixed"]
	spots = {i for f, island in zip(part.faces, part.islands) if island.startswith(LEAD) for i in f}
	foot = min(p[2] for plate in m.combiner for p in plate)
	top = max(p[2] for plate in m.combiner for p in plate) + 10
	out = [np.asarray(part.vertices[i], float) for i in sorted(spots) if foot <= part.vertices[i][2] <= top]
	if not out:
		raise ValueError(f"no {LEAD} before the glass")
	return [rounded(turned(p - ORIGIN) / 1000) for p in out]


def window(m, travel=60.0, count=9):
	# What an eye up and down the seat's travel sees clear through the head-up glass, in the engine's frame: how far down
	# its middle, and how far to either side all the way from there to its top. The lead across its corner is left out
	# (ahead), or its one corner would narrow the whole glass.
	from mathutils import Vector
	from mathutils.bvhtree import BVHTree
	turn = lambda p: turned(np.asarray(p, float) - ORIGIN) / 1000
	vertices, faces = [], []
	for name, part in sorted(m.parts.items()):
		if name == "pane":
			continue
		base = len(vertices)
		vertices += [Vector(turn(v)) for v in part.vertices]
		faces += [tuple(base + i for i in f) for f, island in zip(part.faces, part.islands) if not island.startswith(LEAD)]
	tree = BVHTree.FromPolygons(vertices, faces)
	glass = np.array([turn(p) for plate in m.combiner for p in plate])
	low, high = glass.min(0), glass.max(0)
	middle, half, eye = (low + high) / 2, (high[2] - low[2]) / 2, turn(shell.EYE)

	def clear(at, height, side):
		# the glass leans and bows: the line is followed to it at that height and side
		z, y = height * 1000 + ORIGIN[2], side * 1000
		way = Vector(turn((front.bow(y, z), y, z)) - at)
		return tree.ray_cast(Vector(at), way.normalized(), way.length - 0.002)[0] is None

	def last(steps, good):
		# the furthest of steps whose every one before it is clear
		found = None
		for v in steps:
			if not good(v):
				break
			found = v
		return found
	rows = []
	for rise in np.linspace(-travel, travel, count) / 1000:
		at = eye + [0, rise, 0]
		floor = last(np.arange(middle[1], low[1], -0.0005), lambda v: clear(at, v, 0.0))
		floor = middle[1] if floor is None else floor
		# as high as the board across its top lets this eye see
		top = last(np.arange(middle[1], high[1], 0.0005), lambda v: clear(at, v, 0.0))
		top = middle[1] if top is None else top
		side = last(np.arange(0, half, 0.0005), lambda v: all(clear(at, h, v) and clear(at, h, -v) for h in np.linspace(floor, top, 7)))
		rows.append({"rise": round(float(rise), 5), "floor": round(float(floor), 5), "side": round(float(side or 0), 5)})
	return rows


# --- the build ----------------------------------------------------------------------
def sheet(node, island, finish):
	# The material a face wears
	if finish in PLAIN:
		return PLAIN[finish]
	word = island.split(".")[0]
	if word in WORKED:
		return "cockpit_seat"
	return "cockpit_shell" if word in SHELL else "cockpit"


def share(island, finish):
	words = island.split(".")
	known = SHELL | NEAR
	own = next((known[k] for k in (".".join(words[:n]) for n in (3, 2, 1)) if k in known), 1.0)      # the longest of its names that has one
	return own * (0.4 if finish == "dark" else 1.0)


def lean(parts, m, folder):
	# The parts in fewer faces and without those the pilot never sees, and the shading each corner had
	fewer = thin.thinned(parts, (), folder, within=OFF)
	keep = hidden.kept({name: part for name, (part, _) in fewer.items()}, m, shell.EYE, working)
	left = {name: unseen.left(part, keep[name], normals) for name, (part, normals) in fewer.items()}
	gone = [name for name, (part, _) in left.items() if not part.faces]
	if gone:
		raise RuntimeError(f"nothing of {gone} is ever seen")
	return {name: part for name, (part, _) in left.items()}, {name: normals for name, (_, normals) in left.items()}


def main():
	import bpy
	from cockpit import blend

	arguments, options = sys.argv[sys.argv.index("--") + 1 :], {}
	for option in ("--cache", "--images"):
		if option in arguments:
			i = arguments.index(option)
			options[option] = Path(arguments[i + 1])
			del arguments[i : i + 2]
	quick = "--quick" in arguments
	whole = "--whole" in arguments
	arguments = [a for a in arguments if a not in ("--quick", "--whole")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	m = model()
	unknown = {f for p in m.parts.values() for f in p.finishes} - set(lining.COLOURS)
	if unknown:
		raise ValueError(f"finishes without a colour: {sorted(unknown)}")
	document = Points(m).document(window(m))
	parts = {}
	for name, part in sorted(m.parts.items()):
		p = blender(part.vertices)
		if not np.isfinite(p).all():
			raise ValueError(f"{name}: places that are not numbers")
		part.vertices, part.flat = [tuple(v) for v in p], [np.asarray(q, float) / 1000 for q in part.flat]
		if part.faces:
			parts[name] = part
	normals = {}
	if whole:
		blend.TURNED = 5.0
	else:
		parts, normals = lean(parts, m, options.get("--cache"))
	placed = {n: (blender(j["at"]), j["parent"]) for n, j in m.joints.items()}
	sizes = {k: v // 4 if quick else v for k, v in SHEETS.items()}
	solid = lambda node: node != "pane"
	dress = blend.Dress("a10_cockpit", sizes, sheet, share, lining.COLOURS, lining.SURFACES, lining.Paint(), reach=1.6, shaded=512 if quick else 2048, poses={"rest": ({}, solid, solid)}, facing=True, corner=0.012)
	blend.export(parts, placed, arguments[0], dress, False, options.get("--cache"), (), options.get("--images"), MESHES, normals)
	Path(arguments[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
