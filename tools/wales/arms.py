# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Prince of Wales's guns: the Phalanx itself is the one her escort HMS Defender carries, read from there (../type45/arms.py); what each stands on, its
# table, trunk and locker, is her own, from layout.stand, on this ship's platforms by layout.mounts. mounts() gives each with its pivot, trunnion and
# muzzles for the points file.
import importlib.util
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "type45"
NAMES = ("arms", "ship", "kit", "shape", "foredeck", "parts", "walls", "fore", "aft", "houses", "masts")
FINISHES = {"satellite": "shell", "cap": "mount"}   # the Defender's names for finishes that go by another here
ARMS = {**FINISHES, "warning": "white"}   # the notices on the gun's arms are all white (port-2026-07-fore-part-original)
_made = {}


def _cannon():
	# the Defender's modules under their own names, without leaving them in the way of this ship's shape.py. The gun lies as she has it; its foot's ring
	# about the upright through 0, facing ahead
	if not _made:
		mine = {name: sys.modules.pop(name) for name in NAMES if name in sys.modules}
		sys.path.insert(0, str(SHARED))
		try:
			spec = importlib.util.spec_from_file_location("defender_arms", SHARED / "arms.py")
			module = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(module)
			gun = module.cannon(1)
			_made["cannon"] = {**gun, "fixed": module.phalanx()[0]["fixed"], "elevation": _drum(gun)}
		finally:
			sys.path.remove(str(SHARED))
			for name in NAMES:
				sys.modules.pop(name, None)
			sys.modules.update(mine)
	return _made["cannon"]


def _drum(gun):
	# the drum and its radome are pale grey here, the camera beside them white and the neck that carries it a pinkish tan (port-2026-07-fore-part-original,
	# gun-port-forward-2026-06-07)
	mesh, (x, y, z) = gun["elevation"], gun["pivot"]
	for i, (face, paint) in enumerate(zip(mesh.faces, mesh.paints)):
		out = [math.dist((mesh.points[c][0], mesh.points[c][2]), (x, z)) for c in face]
		if paint == "white" and max(out) < 0.6:
			mesh.paints[i] = "pale"
		elif paint == "cap" and min(out) > 0.4 and all(2.17 < mesh.points[c][1] - y < 2.41 for c in face):
			mesh.paints[i] = "tan"
	return mesh


class Stand:
	# what a gun stands on: solids in its own frame, ahead, up from the platform, to its left
	def __init__(self):
		self.points, self.faces, self.paints = [], [], []

	def prism(self, outline, low, high, paint, top=None):
		# upright on an outline of (ahead, left), taken left about seen from above
		n, start = len(outline), len(self.points)
		if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1])) < 0:
			outline = outline[::-1]
		self.points += [(u, h, v) for h in (low, high) for u, v in outline]
		self.faces += [[start + i, start + (i + 1) % n, start + n + (i + 1) % n, start + n + i] for i in range(n)]
		self.faces += [[start + i for i in reversed(range(n))], [start + n + i for i in range(n)]]
		self.paints += [paint] * (n + 1) + [top or paint]

	def block(self, ahead, left, low, high, paint, cut=0.0, top=None):
		(a, b), (c, d) = ahead, left
		if cut:
			self.prism([(b, c + cut), (b, d - cut), (b - cut, d), (a + cut, d), (a, d - cut), (a, c + cut), (a + cut, c), (b - cut, c)], low, high, paint, top)
		else:
			self.prism([(b, c), (b, d), (a, d), (a, c)], low, high, paint, top)


def _stand(sizes, entry):
	out = Stand()
	(long, wide, low, high, cut), trunk, locker, step = (sizes[k] for k in ("table", "trunk", "locker", "step"))
	half = lambda size, less=0.0: (less - size / 2, size / 2 - less)
	out.block(half(long), half(wide), low, high, "mount", cut)
	out.block(half(trunk[0]), half(trunk[1]), trunk[2], trunk[3], "mount", trunk[4])
	out.block(half(trunk[0], 0.12), half(trunk[1], 0.12), -0.02, trunk[2] + 0.01, "dark")
	for u in (1, -1):
		for v in (1, -1):
			x, z, r = u * (long / 2 - 0.16), v * (wide / 2 - 0.16), sizes["pot"]
			out.prism([(x + r * math.cos(k * math.pi / 6), z + r * math.sin(k * math.pi / 6)) for k in range(12)], trunk[3] - 0.01, low + 0.01, "dark")
	# the locker behind it, its lid paler, and the narrower piece on its left end
	for (near, far, right, left, foot, top) in (locker, step):
		out.block((-far, -near), (right, left), foot, top - 0.03, "mount")
		out.block((-far - 0.02, -near + 0.02), (right - 0.02, left + 0.02), top - 0.03, top, "mount", top="pale")
	out.block((-locker[1] + 0.08, -locker[0] - 0.08), (locker[2] + 0.08, locker[3] - 0.08), -0.02, locker[4] + 0.01, "dark")
	for near, far, right, left, high_ in entry["boxes"]:
		out.block((-far, -near), (right, left), -0.02, high_, "mount")
	# the notice on the trunk's two sides, the label on the table's edge
	w, h0, h1 = sizes["notice"]
	for side in (1, -1):
		face = side * trunk[1] / 2
		out.block((-w / 2, w / 2), sorted((face - side * 0.01, face + side * 0.012)), h0, h1, entry["notice"])
	u, w, h0, h1 = sizes["label"]
	out.block((u - w / 2, u + w / 2), (wide / 2 - 0.01, wide / 2 + 0.01), h0, h1, "warning")
	return out


def mounts(layout):
	# each mount at its place, a point of its platform's floor: `heading` is where the gun rests, degrees from ahead toward port, as the train joint's
	# positive; `base` is the way what it stands on faces, with its locker behind
	model, out, sizes = _cannon(), [], layout["stand"]
	pivot = [float(v) for v in model["pivot"]]
	for entry in layout["mounts"]:
		x, y, z = entry["place"][0], entry["place"][1] + sizes["height"], entry["place"][2]

		def toward(heading, middle, x=x, y=y, z=z):
			# puts a point there, turned about the upright through the middle, positive toward port (z falls as x is turned to port)
			turn = math.radians(heading)
			c, s = math.cos(turn), math.sin(turn)
			return lambda p: (x + (float(p[0]) - middle[0]) * c + (float(p[2]) - middle[2]) * s, y + float(p[1]) - middle[1], z - (float(p[0]) - middle[0]) * s + (float(p[2]) - middle[2]) * c)

		put, foot = toward(entry["heading"] - model["heading"], pivot), toward(entry["base"], (0, 0, 0))
		stand, ring = _stand(sizes, entry), model["fixed"]
		under = [foot((u, h - sizes["height"], -v)) for u, h, v in stand.points]
		pieces = {part: ([put(p) for p in model[part].points], model[part].faces, [(ARMS if part == "train" else FINISHES).get(p, p) for p in model[part].paints], model[part].smooth) for part in ("train", "elevation")}
		pieces["fixed"] = ([foot(p) for p in ring.points] + under, [list(f) for f in ring.faces] + [[len(ring.points) + c for c in f] for f in stand.faces],
			[FINISHES.get(p, p) for p in ring.paints] + stand.paints, list(ring.smooth) + [False] * len(stand.faces))
		turn = math.radians(entry["heading"] - model["heading"])
		c, s = math.cos(turn), math.sin(turn)
		out.append({"name": entry["name"], "kind": entry["kind"], "heading": entry["heading"], "pivot": put(pivot), "trunnion": put(model["trunnion"]),
			"muzzles": [put(q) for q in model["muzzles"]], "travel": model["travel"], "parts": {k: pieces[k] for k in ("fixed", "train", "elevation")}, "weapon": model["weapon"],
			"axis": (model["axis"][0] * c + model["axis"][2] * s, model["axis"][1], model["axis"][2] * c - model["axis"][0] * s)})
	return out
