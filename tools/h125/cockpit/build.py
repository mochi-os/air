# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the H125's cockpit as the pilot sees it (h125-cockpit.glb) and its points file. The shape is made in numpy:
# front.py the instrument panel, console.py the pedestal, hands.py the sticks, collectives and pedals, cabin.py the floor,
# hood and lining, seats.py the seats, ceiling.py what hangs overhead; lining.py paints it. Blender joins, shades and
# writes one skinned mesh a sheet, every control a bone (the game's cockpit.ts reads the points file).
#
#   blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json [--quick] [--cache DIR] [--images DIR]
#
# --quick paints small sheets, for a look.
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]
sys.dont_write_bytecode = True
from cockpit import cabin  # noqa: E402
from cockpit import ceiling  # noqa: E402
from cockpit import console  # noqa: E402
from cockpit import front  # noqa: E402
from cockpit import hands  # noqa: E402
from cockpit import kit  # noqa: E402
from cockpit import lining  # noqa: E402
from cockpit import seats  # noqa: E402
from cockpit.place import EYE  # noqa: E402

ORIGIN = np.array([3320.0, 0.0, 1500.0])      # the exterior's (../build.py)
MODULES = (front, console, hands, cabin, seats, ceiling)
SHEETS = {"cockpit": 4096, "cockpit_shell": 4096, "cockpit_seat": 4096}
MESHES = {"cockpit": "panels", "cockpit_shell": "panels_shell", "cockpit_seat": "panels_seat", "display": "screens", "lights": "lenses", "glass": "panes"}
PLAIN = {"screen": "display", "lens": "lights", "glass": "glass"}
AROUND = ("stick", "collective", "twist", "seat_")      # the joints a hand reaches round
SHELL = {"floor": 0.8, "wall": 0.5, "roof": 0.5, "housing": 0.15, "hood": 1.0, "tray": 0.9, "sill": 0.8, "tub": 1.0, "socket": 1.0, "bar": 1.0}      # the words' shares of a texel
SEATS = {"cushion": 1.0, "belt": 1.0, "shell": 0.8, "leg": 0.7, "rail": 0.8}


def model():
	m = kit.Pit()
	for module in MODULES:
		module.build(m)
	return m


# --- the points file ---------------------------------------------------------------
def blender(p):
	# Working frame (aft, starboard, up, millimetres) to Blender's axes, metres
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
			on = self.m.mounts.get(name)
			out[name] = {"centre": self.place(middle, on or name), "radius": round(radius / 1000, 5)} | ({"on": on} if on else {})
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

	def document(self):
		m = self.m
		grips, sizes = self.grips()
		faces = lambda corners, joint=None: [self.place(p, joint) for p in corners]
		lamps = {n: {"at": self.place(l["at"], l["joint"]), "normal": heading(l["normal"]), "right": heading(l["right"]), "up": heading(l["up"]), "size": [round(v / 1000, 5) for v in l["size"]], "colour": l["colour"], "joint": l["joint"] or "fixed"} | ({"outline": [[round(float(v) / 1000, 5) for v in p] for p in l["outline"]]} if "outline" in l else {}) for n, l in sorted(m.lamps.items())}
		return {
			"frame": {"origin": {"station": float(ORIGIN[0]), "height": float(ORIGIN[2]), "lateral": 0.0, "about": "the exterior's own (../build.py): millimetres aft from the certificate's datum, up from the ground, to starboard"}},
			"joints": self.joints(),
			"cockpit": {
				"eye": self.place(EYE), "around": [n for n in sorted(m.joints) if n.startswith(AROUND)], "grips": grips, "sizes": sizes, "legends": self.legends(),
				"screens": {n: faces(c) for n, c in sorted(m.screens.items())}, "soft": {n: {"corners": faces(c, j), "joint": j} for n, (c, j) in sorted(m.soft.items())},
				"dials": {n: {"centre": self.place(d["centre"]), "normal": heading(d["normal"]), "up": heading(d["up"]), "radius": round(d["radius"] / 1000, 5)} for n, d in sorted(m.dials.items())}, "lamps": lamps,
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


# --- the build ----------------------------------------------------------------------
def sheet(node, island, finish):
	# The material a face wears
	if finish in PLAIN:
		return PLAIN[finish]
	word = island.split(".")[0]
	return "cockpit_seat" if word in SEATS else "cockpit_shell" if word in SHELL else "cockpit"


def share(island, finish):
	return (SHELL | SEATS).get(island.split(".")[0], 1.0) * (0.4 if finish == "dark" else 1.0) * (0.7 if ".bench." in island else 1.0)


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
	arguments = [a for a in arguments if a != "--quick"]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	m = model()
	unknown = {f for p in m.parts.values() for f in p.finishes} - set(lining.COLOURS)
	if unknown:
		raise ValueError(f"finishes without a colour: {sorted(unknown)}")
	document = Points(m).document()
	parts = {}
	for name, part in sorted(m.parts.items()):
		p = blender(part.vertices)
		if not np.isfinite(p).all():
			raise ValueError(f"{name}: places that are not numbers")
		part.vertices, part.flat = [tuple(v) for v in p], [np.asarray(q, float) / 1000 for q in part.flat]
		if part.faces:
			parts[name] = part
	placed = {n: (blender(j["at"]), j["parent"]) for n, j in m.joints.items()}
	sizes = {k: v // 4 if quick else v for k, v in SHEETS.items()}
	dress = blend.Dress("h125_cockpit", sizes, sheet, share, lining.COLOURS, lining.SURFACES, lining.Paint(ORIGIN), reach=1.6, shaded=512 if quick else 2048, facing=True)
	blend.export(parts, placed, arguments[0], dress, False, options.get("--cache"), (), options.get("--images"), MESHES)
	Path(arguments[1]).write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
