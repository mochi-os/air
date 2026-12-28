# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds one store and its points file. The shape is made in numpy (cluster.py, dispenser.py, jammer.py, launcher.py, probe.py, rack.py, tank.py and triple.py on forms.py) and painted by paint.py; Blender
# joins and shades it through the A-10C cockpit's blend.py.
#
#   blender -b --factory-startup --python-exit-code 1 -P build.py -- KIND OUT.glb OUT.json [--draft] [--whole] [--size N] [--cache DIR] [--images DIR]
#
# --draft wears flat colours, for a look. The store goes in fewer triangles, without those nobody can see (lean.py); --whole keeps them all, to
# compare with.
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
sys.dont_write_bytecode = True
import cluster  # noqa: E402
import dispenser  # noqa: E402
import finishes  # noqa: E402
import forms  # noqa: E402
import jammer  # noqa: E402
import launcher  # noqa: E402
import lean  # noqa: E402
import probe  # noqa: E402
import rack  # noqa: E402
import tank  # noqa: E402
import triple  # noqa: E402

SIZE = 2048
MATERIAL = "paint"
SHARE = {"dark": 0.35, "bore": 0.3, "nylon": 0.03, "black": 0.7, "steel": 0.8, "screw": 0.8}


MODULES = (cluster, dispenser, jammer, launcher, probe, rack, tank, triple)


def maker(kind):
	# The module that builds a store
	return next(m for m in MODULES if kind in m.KINDS)


def rounded(v, digits=5):
	return [round(float(x), digits) + 0.0 for x in v]


def document(kind, m):
	# What the game reads of it, in its own axes and metres about its centre of gravity
	made = maker(kind)
	origin = made.gravity(kind)
	place = lambda p: rounded(forms.engine(np.asarray(p, float) - [origin, 0, 0]))
	turned = lambda v: rounded(np.array([-v[0], v[2], v[1]], float) / np.linalg.norm(v))
	joints = {}
	for name, j in sorted(m.joints.items()):
		row = {"motion": j["motion"], "drive": j["drive"], "keys": [[round(float(a), 5) + 0.0, round(float(b), 6) + 0.0] for a, b in j["keys"]]}
		if j.get("axis") is not None:
			row["axis"] = turned(j["axis"])
		joints[name] = row
	return {"frame": {"origin": {"station": round(origin, 3), "about": made.ABOUT}}, "joints": joints, "points": made.points(kind, place, turned)}


def main():
	import bpy
	import paint
	from cockpit import blend

	arguments, options = sys.argv[sys.argv.index("--") + 1 :], {}
	for option in ("--cache", "--images", "--size"):
		if option in arguments:
			i = arguments.index(option)
			options[option] = arguments[i + 1]
			del arguments[i : i + 2]
	draft = "--draft" in arguments
	whole = "--whole" in arguments
	kind, model, points = [a for a in arguments if a not in ("--draft", "--whole")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	m, origin = maker(kind).build(kind), maker(kind).gravity(kind)
	parts = {}
	for name, part in sorted(m.parts.items()):
		p = forms.blender(np.asarray(part.vertices, float) - [origin, 0, 0])
		if not np.isfinite(p).all():
			raise ValueError(f"{name}: places that are not numbers")
		part.vertices, part.flat = [tuple(v) for v in p], [np.asarray(q, float) * forms.INCH for q in part.flat]
		parts[name] = part
	rig = {n: (forms.blender(np.asarray(j["at"], float) - [origin, 0, 0]), j["parent"]) for n, j in m.joints.items()}
	parts, normals = (parts, {}) if whole else lean.slimmed(parts, options.get("--cache"))
	size = int(options.get("--size", SIZE))
	dress = blend.Dress(f"stores_{kind}", {MATERIAL: size}, lambda node, island, finish: MATERIAL, lambda island, finish: SHARE.get(finish, 1.0), finishes.COLOURS, finishes.SURFACES, paint.painter(kind)(kind, origin), reach=0.25, shaded=min(size, 2048), facing=True)
	blend.export(parts, rig, model, dress, draft, options.get("--cache"), (), options.get("--images"), normals=normals)
	Path(points).write_text(json.dumps(document(kind, m), indent="\t") + "\n")
	print(f"{sum(len(f) - 2 for p in parts.values() for f in p.faces)} triangles in {len(parts)} parts")


if __name__ == "__main__":
	main()
