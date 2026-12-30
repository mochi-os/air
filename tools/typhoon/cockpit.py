# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Typhoon FGR4's cockpit as the pilot sees it (typhoon-cockpit.glb) and its points file. The shape is made in
# numpy: panels.py lays cockpit.json's panels, front.py the displays, head-up unit and shield, shell.py what closes it
# round, seat.py and hands.py the seat, stick, throttles and pedals; lining.py paints it. Blender joins, shades and writes
# one skinned mesh a sheet, every control a bone (the game's cockpit.ts reads the points file).
#
#   blender -b --factory-startup --python-exit-code 1 -P cockpit.py -- OUT.glb OUT.json [--quick] [--whole] [--cache DIR] [--images DIR]
#
# --quick paints small sheets, for a look. --whole leaves every face in, to hold the build to.
import importlib.util, itertools, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
sys.dont_write_bytecode = True
import front  # noqa: E402
import hands  # noqa: E402
import kit  # noqa: E402
import lean  # noqa: E402
import lining  # noqa: E402
import mesh  # noqa: E402
import panels  # noqa: E402
import seat  # noqa: E402
import shell  # noqa: E402
import unseen  # noqa: E402

ORIGIN = np.array([8960.0, 0, -200])      # build.py's
EYE = tuple(shell.EYE)      # the design eye
SEAT, TILT = (4074.0, 0.0, 201.0), 17.0      # the seat's reference point and its lean, off cRIAT2010 and cTribp
PEDALS, APART = (3195.0, 0.0, 180.0), 195.0      # guessed: no photo fixes them
REACH = 90.0      # how far aft the pedals adjust, guessed

SHEETS = {"cockpit": 4096, "cockpit_shell": 4096, "cockpit_seat": 4096}
MESHES = {"cockpit": "panels", "cockpit_shell": "panels_shell", "cockpit_seat": "panels_seat", "display": "screens", "lights": "lenses", "glass": "combiner"}
PLAIN = {"screen": "display", "lens": "lights", "glass": "glass"}
SHELL = {"wall": 0.6, "shelf": 0.45, "floor": 0.5, "console": 0.7, "bulkhead": 0.25, "pedestal": 0.8, "well": 0.5, "shield": 0.9, "sill": 1.0, "canopy": 0.9, "arch": 1.0, "rail": 1.0, "side": 0.8, "mirror": 0.8}
WORKED = ("seat", "stick", "throttle", "pedal")      # what the third sheet holds, by the names' first word
AROUND = ("stick_", "throttle_", "seat_")      # the joints a hand reaches round
OFF = 0.0001      # metres a surface may move in fewer faces: the eye comes within a hand of them


def assemble():
	m = kit.Pit()
	for name, spec in panels.FACTS.items():
		if isinstance(spec, dict):
			panels.lay(m, name, spec)
	front.build(m)
	deck = shell.build(m)
	seat.build(m, SEAT, TILT)
	hands.stick(m, (3584.0, 0.0, deck), 6.0)
	m.joint("pedal_adjust", PEDALS, None, "slide", (1, 0, 0), "cockpit.pedal_adjust", [[0, 0], [1, REACH]])
	m.controls["pedal_adjust"] = {"flown": True}
	for side in (1, -1):
		hands.pedal(m, (PEDALS[0], side * APART, PEDALS[2]), side)
	# the grips' outlines fitted to cRIAT2010, which stands at HP OFF against the stops, and to cTribp, at MAX DRY: each label is then
	# 27 mm behind the grips' middle, which sets IDLE; full reheat, past RHT, is guessed, short of the slot's end
	hands.throttles(m, tuple(panels.face(panels.FACTS["left_console"]).at(-66, -71, -14)), -7.0, stroke=(18, 140), slots=(-42, 42), lean=11.7)
	for part in m.parts.values():
		if part.faces:
			mesh.sew(part, 0.05)     # its parts stand within a millimetre of each other on purpose
	return m


# --- the points file ---------------------------------------------------------------
def blender(p):
	# Working frame to Blender's axes, metres
	p = np.asarray(p, float) - ORIGIN
	return np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) / 1000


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
		face = set(json.loads((HERE.parent.parent / "web/src/assets/ms33558.json").read_text())["glyphs"])
		out = []
		for row in self.m.legends:
			lost = set(row["text"].upper()) - face
			if lost:
				raise ValueError(f"legend {row['text']!r}: the face has no {sorted(lost)}")
			joint = row["joint"] or "fixed"
			joint = joint if joint in self.m.joints else "fixed"
			new = {"text": row["text"], "at": self.place(row["at"], joint), "right": heading(row["right"]), "up": heading(row["up"]), "height": round(row["height"] / 1000, 5), "group": row["group"], "joint": joint}
			new |= {k: row[k] for k in ("lamp", "colour") if row.get(k)}
			if "strokes" in row:
				new["strokes"] = [[rounded(p, 4) for p in line] for line in row["strokes"]]
			out.append(new)
		return out

	def document(self, window=(), sill=()):
		m = self.m
		grips, sizes = self.grips()
		faces = lambda corners, joint=None: [self.place(p, joint) for p in corners]
		lamps = {n: {"at": self.place(l["at"], l["joint"]), "normal": heading(l["normal"]), "right": heading(l["right"]), "up": heading(l["up"]), "size": [round(v / 1000, 5) for v in l["size"]], "colour": l["colour"], "joint": l["joint"] or "fixed"} for n, l in sorted(m.lamps.items())}
		mirrors = [{"at": self.place(r["at"], r["joint"]), "normal": heading(r["normal"]), "right": heading(r["right"]), "up": heading(r["up"]), "size": [round(v / 1000, 5) for v in r["size"]], "outline": [rounded(np.asarray(p) / 1000) for p in r["outline"]], "joint": r["joint"]} for r in m.mirrors]
		return {
			"frame": {"origin": {"station": float(ORIGIN[0]), "height": float(ORIGIN[2]), "lateral": 0.0, "about": "the airframe's own (build.py), millimetres aft of the radome's tip and up from it"}},
			"joints": self.joints(),
			"cockpit": {
				"eye": self.place(EYE), "around": [n for n in sorted(m.joints) if n.startswith(AROUND)], "leaned": panels.FACTS["leaned"], "grips": grips, "sizes": sizes, "legends": self.legends(),
				"screens": {n: faces(c) for n, c in sorted((m.screens | {n: c for n, (c, _) in m.soft.items()}).items())},
				"dials": dict(sorted(m.dials.items())), "lamps": lamps, "mirrors": mirrors, "combiner": [faces(p) for p in m.combiner], "camera": [], "window": list(window), "sill": list(sill),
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


def window(m, travel=60.0, count=9):
	# What an eye up and down the seat's travel sees clear through the head-up glass, in the engine's frame: how far down
	# its middle, and how far to either side at the eye's own height
	from mathutils import Vector
	from mathutils.bvhtree import BVHTree
	turn = lambda p: turned(np.asarray(p, float) - ORIGIN) / 1000
	vertices, faces = [], []
	for name, part in sorted(m.parts.items()):
		if name == "pane":
			continue
		base = len(vertices)
		vertices += [Vector(turn(v)) for v in part.vertices]
		faces += [tuple(base + i for i in f) for f in part.faces]
	tree = BVHTree.FromPolygons(vertices, faces)
	glass = np.array([turn(p) for plate in m.combiner for p in plate])
	low, high = glass.min(0), glass.max(0)
	middle, half, eye = (low + high) / 2, (high[2] - low[2]) / 2, turn(EYE)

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
		height = float(np.clip(at[1], floor, high[1] - 0.02))
		side = last(np.arange(0, half, 0.0005), lambda v: clear(at, height, v) and clear(at, height, -v))
		rows.append({"rise": round(float(rise), 5), "floor": round(float(floor), 5), "side": round(float(side or 0), 5)})
	return rows


# --- the build ----------------------------------------------------------------------
def sill(m):
	# How low the pilot sees out, all round, as the J-15T's (interior.py): by bearing from the nose, the height under which the
	# cockpit fills the view, both radians, the higher of the two sides. From the floor up it is the first place with 8 degrees
	# clear over it, and what stands higher at one bearing alone is left out. The helmet shows nothing below it.
	from mathutils import Vector
	from mathutils.bvhtree import BVHTree
	vertices, faces = [], []
	for name, part in sorted(m.parts.items()):
		if name == "pane":
			continue
		base = len(vertices)
		vertices += [Vector(turned(np.asarray(v, float) - ORIGIN) / 1000) for v in part.vertices]
		faces += [tuple(base + i for i in f) for f in part.faces]
	tree, eye = BVHTree.FromPolygons(vertices, faces), Vector(turned(np.asarray(EYE, float) - ORIGIN) / 1000)
	heights, bearings, rows = np.arange(-60, 42, 1.0), np.arange(0, 185, 5.0), []
	for bearing in bearings:
		stopped = np.zeros(len(heights), bool)
		for side in (1, -1):
			for i, height in enumerate(heights):
				a, b = np.radians(bearing), np.radians(height)
				way = Vector((np.cos(b) * np.cos(a), np.sin(b), np.cos(b) * np.sin(a) * side))
				stopped[i] |= tree.ray_cast(eye, way, 3)[0] is not None
		rows.append(heights[next(i for i in range(len(heights) - 8) if not stopped[i:i + 8].any())] - 0.5)
	low = [rows[0], *(sorted(rows[i - 1:i + 2])[1] for i in range(1, len(rows) - 1)), rows[-1]]
	return [[round(float(np.radians(b)), 4), round(float(np.radians(h)), 4)] for b, h in zip(bearings, low)]


def sheet(node, island, finish):
	# The material a face wears
	if finish in PLAIN:
		return PLAIN[finish]
	word = island.split(".")[0]
	if word in WORKED:
		return "cockpit_seat"
	return "cockpit_shell" if word in SHELL else "cockpit"


def share(island, finish):
	return SHELL.get(island.split(".")[0], 1.0) * (0.4 if finish == "dark" else 1.0)


def working(p):
	# Blender's axes back to the working frame
	p = np.asarray(p, float) * 1000
	return np.stack([-p[..., 0], -p[..., 1], p[..., 2]], -1) + ORIGIN


def leaner(parts, m, folder):
	# The parts in fewer faces and without those nobody sees, by the A-10's look from the seat, its mirrors and round it, and each
	# corner's shading: ({node: part}, {node: normals})
	spec = importlib.util.spec_from_file_location("seated", HERE.parent / "a10" / "cockpit" / "unseen.py")
	seated = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(seated)
	cut = lean.thinned(parts, (), folder, within=OFF)
	keep = seated.kept({name: part for name, (part, _) in cut.items()}, m, EYE, working)
	left = {name: unseen.left(part, keep[name], normals) for name, (part, normals) in cut.items()}
	gone = [name for name, (part, _) in left.items() if not part.faces]
	if gone:
		raise RuntimeError(f"nothing of {gone} is ever seen")
	return {name: part for name, (part, _) in left.items()}, {name: normals for name, (_, normals) in left.items()}


def main():
	import bpy
	import blend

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
	m = assemble()
	unknown = {f for p in m.parts.values() for f in p.finishes} - set(lining.COLOURS)
	if unknown:
		raise ValueError(f"finishes without a colour: {sorted(unknown)}")
	document = Points(m).document(window(m), sill(m))
	parts = {}
	for name, part in sorted(m.parts.items()):
		p = blender(part.vertices)
		if not np.isfinite(p).all():
			raise ValueError(f"{name}: places that are not numbers")
		part.vertices, part.flat = [tuple(v) for v in p], [np.asarray(q, float) / 1000 for q in part.flat]
		if part.faces:
			parts[name] = part
	normals = {}
	if not whole:
		parts, normals = leaner(parts, m, options.get("--cache"))
	placed = {n: (blender(j["at"]), j["parent"]) for n, j in m.joints.items()}
	sizes = {k: v // 4 if quick else v for k, v in SHEETS.items()}
	solid = lambda node: node != "pane"
	dress = blend.Dress("typhoon_cockpit", sizes, sheet, share, lining.COLOURS, lining.SURFACES, lining.Paint(), reach=1.6, shaded=512 if quick else 2048, poses={"rest": ({}, solid, solid)}, facing=True)
	blend.export(parts, placed, arguments[0], dress, False, options.get("--cache"), (), options.get("--images"), MESHES, normals)
	print(f"{sum(len(f) - 2 for p in parts.values() for f in p.faces)} triangles in {len(parts)} parts", flush=True)
	Path(arguments[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
