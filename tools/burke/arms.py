# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Arleigh Burke's weapons and what serves them: the gun, the close-in gun, the
# machine guns, the illuminators, the launchers' cells, the torpedo tubes, the
# decoy launchers and the jammers. Each mount is shaped facing +x about its own
# train axis, its foot at y = 0, then stood at its place in facts.json's
# layout.mounts and turned to the way it rests. Sizes are read from the photos
# named beside them. Heights are above the band, as ship.py's.
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))
from sheets import cut  # noqa: E402
from shape import Face, Mesh, UP, between, box, dome, inset, lathe, loft, pierced, plate, prism, rectangle, rounded, split, sweep, tube, turn, unit
import ship
from ship import FACTS, L

MOUNTS = {m["name"]: m for m in L["mounts"]["list"]}
CELLS = L["cells"]
SIDE = np.array([0, 0, 1.0])   # a mount's trunnions run across it; about this, positive is muzzle up


def fan(mesh, points, faces, paint="grey"):
	# Faces by their corners' names, on a mesh of flat plates
	names = list(points)
	return mesh.add([points[n] for n in names], [tuple(names.index(n) for n in f) for f in faces], paint)


def facing(points, toward, paint="grey"):
	# One flat face, wound to look the way given
	points = [np.asarray(p, float) for p in points]
	if np.cross(points[1] - points[0], points[2] - points[0]) @ np.asarray(toward, float) < 0:
		points.reverse()
	return Mesh().add(points, [tuple(range(len(points)))], paint)


def bored(axis_x, y, z, stations, bore, paint="steel", segments=20):
	# A barrel along x: [(along, radius)] outside, then its bore, black inside
	last = stations[-1][0]
	profile = stations + [(last, bore), (last - bore * 6, bore), (last - bore * 6, 0)]
	return lathe((axis_x, y, z), (1, 0, 0), [(stations[0][0], 0)] + profile, segments, [paint] * (len(stations) + 1) + ["dark"] * 2)


# --- the 5-inch gun ---------------------------------------------------------

def gun():
	# hii-6bac3543df in profile, hii-04e58458fc from ahead, beacon-DSC00967 behind, dvids9855414 its front
	low, top = 0.77, 3.42
	corner = {"front": (2.09, low, 0.61), "fore": (1.18, low, 1.70), "head": (0.86, top, 0.95), "aft": (-1.48, low, 1.70), "back": (-1.20, 3.42, 0.92),
		"ridge": (-0.30, 3.57, 0.51), "crown": (-1.70, 3.52, 0.50), "brow": (-1.81, 3.47, 0.56), "knee": (-2.00, 2.46, 0.70), "heel": (-1.58, low, 1.55)}
	points = {}
	for n, p in corner.items():
		points[n] = np.array(p)
		points[n + "_"] = np.array(p) * (1, 1, -1)
	half = [("front", "head", "fore"), ("fore", "head", "back", "aft"), ("aft", "knee", "heel"), ("aft", "back", "knee"), ("back", "brow", "knee"), ("head", "ridge", "back"), ("back", "ridge", "crown"), ("back", "crown", "brow")]
	faces = half + [tuple(n + "_" for n in f[::-1]) for f in half]
	faces += [("ridge", "ridge_", "crown_", "crown"), ("crown", "crown_", "brow_", "brow"), ("brow", "brow_", "knee_", "knee"), ("knee", "knee_", "heel_", "heel"),
		("front", "fore", "aft", "heel", "heel_", "aft_", "fore_", "front_")]
	house = fan(Mesh(), points, faces)
	# its sloping front, with the slot the barrel moves in: open at the top and on back into the roof, as hii-04e58458fc shows from ahead, for the
	# barrel to stand up through
	run = np.array(corner["head"]) - corner["front"]
	run[2] = 0
	length = float(np.linalg.norm(run))
	front = Face((corner["front"][0], low, 0), np.cross(run, (0, 0, 1)) if np.cross(run, (0, 0, 1))[0] > 0 else -np.cross(run, (0, 0, 1)), run)
	wide, foot, deep = 0.36, 1.31, 0.56
	fall = (corner["ridge"][1] - top) / (corner["head"][0] - corner["ridge"][0])   # the roof's, from its ridge to its front edge
	rise = (length * front.up[1] + low + fall * (corner["head"][0] - front.at(0, 0, -deep)[0]) - front.at(0, 0, -deep)[1]) / (front.up[1] + fall * front.up[0])   # how far up its back the roof is
	sill = [front.at(u, foot) for u in (-wide, wide)]
	lip = [front.at(u, length) for u in (-wide, wide)]
	floor = [front.at(u, foot, -deep) for u in (-wide, wide)]
	brink = [front.at(u, rise, -deep) for u in (-wide, wide)]
	ends = [front.at(u, v) for u, v in ((-0.61, 0), (0.61, 0), (-0.95, length), (0.95, length))]
	ridge = [points[n] for n in (("ridge", "ridge_") if front.right[2] < 0 else ("ridge_", "ridge"))]
	house += facing([ends[0], ends[1], sill[1], sill[0]], front.normal)
	house += facing([sill[0], sill[1], floor[1], floor[0]], front.up)
	house += facing([floor[0], floor[1], brink[1], brink[0]], front.normal)
	house += facing([brink[0], brink[1], ridge[1], ridge[0]], UP)
	for k, way in ((0, 1), (1, -1)):
		house += facing([ends[k], sill[k], lip[k], ends[k + 2]], front.normal)
		house += facing([sill[k], lip[k], brink[k], floor[k]], front.right * way)
		house += facing([ends[k + 2], lip[k], brink[k], ridge[k]], UP)
	arch = [(-0.25, rise - 0.07), (-0.25, 1.68)] + [(-0.25 * math.cos(t), 1.68 - 0.25 * math.sin(t)) for t in np.linspace(0, math.pi, 9)[1:-1]] + [(0.25, 1.68), (0.25, rise - 0.07)]
	back = Face(front.at(0, 0, -deep), front.normal, run)
	house += back.slab(inset(arch, -0.05), 0.05, 0.02, "steel")
	house += back.slab(arch, 0.06, 0.02, "dark")
	# the cover under the slot, with its two louvres, and the door to starboard
	house += front.slab(rectangle(-0.37, 0.14, 0.37, 0.98, 0.05), 0.012, 0.02)
	for v in (0.42, 0.62):
		house += front.slab(rectangle(-0.31, v, 0.31, v + 0.045), 0.016, 0.02, "dark")
	side_ = np.cross(np.subtract(corner["aft"], corner["fore"]), np.subtract(corner["head"], corner["fore"]))
	side_ = Face(corner["fore"], side_ if side_[2] > 0 else -side_)
	house += side_.slab([side_.flat(p) for p in ((0.85, 0.95, 0), (-0.10, 0.95, 0), (-0.10, 2.5, 0), (0.62, 2.5, 0))], 0.018, 0.02)
	for y in (1.2, 1.7, 2.2):
		u, v = side_.flat((-0.13, y, 0))
		house += side_.slab(rectangle(u - 0.03, v - 0.07, u + 0.03, v + 0.07), 0.035, 0.02)
	# what it turns on
	house += lathe((0, 0.44, 0), UP, [(0, 1.30), (0.12, 1.36), (0.20, 1.36), (0.34, 1.20)], 40, "steel")
	fixed = Mesh()
	octagon = lambda r, y: [(r * math.cos(a), y, r * math.sin(a)) for a in (math.radians(22.5 + 45 * k) for k in range(8))]
	fixed += loft([octagon(2.12, -0.25), octagon(1.70, 0.47)], "grey", ends=("grey", "steel"))
	fixed += between((-1.98, -0.2, -1.15), (-1.40, 0.62, -0.25))
	fixed += tube((-1.62, 0.1, 0.05), (-1.62, 0.52, 0.05), 0.07)
	# the barrel, level: a jacket to a step, then the tube
	t = (0.15, 2.55, 0.0)
	barrel = bored(*t, [(0.0, 0.24), (0.98, 0.24), (1.02, 0.28), (1.10, 0.28), (1.14, 0.20), (1.55, 0.175), (2.82, 0.165), (2.84, 0.135), (5.2, 0.115), (7.70, 0.098), (7.71, 0.106), (7.79, 0.106)], 0.0635)
	barrel += tube((t[0] + 1.38, t[1], 0.12), (t[0] + 1.38, t[1] + 0.10, 0.38), 0.045)   # its camera, clear of the front as it lays down
	barrel += box((t[0] + 1.44, t[1] + 0.20, 0.40), (0.30, 0.22, 0.20))
	barrel += box((t[0] + 1.594, t[1] + 0.20, 0.40), (0.012, 0.13, 0.13), paint="glass")
	return {"fixed": fixed, "train": house, "elevation": barrel, "trunnion": t, "muzzles": [(t[0] + 7.79, t[1], 0)]}


# --- the close-in gun --------------------------------------------------------

def drawn(piece, paint):
	# One of the Ford's pieces (../ford/build.py shape()) as a mesh
	kind = piece["kind"]
	if kind == "solid":
		rings = piece["rings"]
		return loft(rings + rings[:1], paint, piece["smooth"], (False, False)).outward() if piece["closed"] else loft(rings, paint, piece["smooth"])
	if kind == "turned":
		if not piece.get("closed"):
			return lathe(piece["centre"], piece["axis"], piece["profile"], piece["segments"], paint)
		mesh = lathe(piece["centre"], piece["axis"], piece["profile"] + piece["profile"][:1], piece["segments"], paint)
		for each in (mesh.faces, mesh.paints, mesh.smooth):
			del each[-2:]   # a band has no ends to close
		return mesh
	if kind == "sweep":
		return sweep(piece["path"], piece["radius"], piece["segments"], paint)
	if kind == "cylinder":
		return tube(piece["base"], piece["end"], piece["radius"], segments=piece["segments"], paint=paint)
	if kind != "pierced":
		raise ValueError(f"no such piece: {kind}")
	# a flat plate cut through, centred on its plane: a hole is its corners, or [x, y, radius]
	o, u, v = (np.array(w, float) for w in piece["face"])
	outline, half = piece["points"], np.cross(u, v) * piece["thickness"] / 2
	loops = [[(h[0] + h[2] * math.cos(k * math.pi / 6), h[1] + h[2] * math.sin(k * math.pi / 6)) for k in range(12)] if isinstance(h[0], (int, float)) else h for h in piece["holes"]]
	flat, triangles = pierced(outline, loops)
	n, walls, first = len(flat), [], 0
	for m in map(len, [outline, *loops]):
		walls += [(first + i, first + (i + 1) % m, n + first + (i + 1) % m, n + first + i) for i in range(m)]
		first += m
	return Mesh().add([o + u * x + v * y + side for side in (-half, half) for x, y in flat], [q[::-1] for q in triangles] + [tuple(n + i for i in q) for q in triangles] + walls, paint).outward()


def cannon():
	# The Mk 15 1B as measured for the Ford's in a close view (../ford/arms.py phalanx()), whose foot, arms, barrels and top all stand where
	# hii-6bac3543df, hii-62d82fd1b5 and dvids9982203 show hers. In her paints: the drum with its radome paler than the mount
	folder, held = Path(__file__).resolve().parent.parent / "ford", sys.modules.pop("mast", None)
	sys.path.insert(0, str(folder))
	try:
		spec = importlib.util.spec_from_file_location("ford_arms", folder / "arms.py")
		module = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(module)
	finally:
		sys.path.remove(str(folder))
		sys.modules.pop("mast", None)
		if held:
			sys.modules["mast"] = held
	size = json.loads((folder / "facts.json").read_text())["layout"]["weapons"]["kinds"]["phalanx"]
	made, out = module.phalanx(size), {}
	for part in ("fixed", "train", "elevation"):
		out[part] = Mesh()
		for piece in made[part]:
			if piece["paint"] == "brown":
				continue   # the Ford's worn corners
			mesh = drawn(piece, "grey")
			low, high = np.min(mesh.points, axis=0), np.max(mesh.points, axis=0)
			paint = {"chock": "grey", "room": "dark", "blue": "panel"}.get(piece["paint"], piece["paint"])
			if part == "elevation" and paint == "grey" and low[1] > size["flanges"][0] - 0.03 and low[2] > -0.6:
				paint = "radome"   # the drum and what is on it
			if paint == "dark" and low[0] > 0.9 and max(abs(low[2]), high[2]) < 0.12:
				paint = "steel"   # the barrels and their sleeve
			mesh.paints = [paint] * len(mesh.paints)
			out[part] += mesh
	return {**out, "trunnion": made["trunnion"], "muzzles": made["muzzles"]}


# --- the 25 mm machine guns ---------------------------------------------------

def machine_gun():
	# Lucas's: dvids8057787 from behind and above, dvids8057786 from its side
	t = (0.0, 1.32, 0.0)
	fixed = lathe((0, -0.05, 0), UP, [(0, 0.66), (0.40, 0.66), (0.40, 0.72), (0.47, 0.72)], 32)
	for k in range(8):
		a = math.radians(45 * k)
		fixed += box((0.70 * math.cos(a), 0.14, 0.70 * math.sin(a)), (0.10, 0.30, 0.05), [(math.cos(a), 0, math.sin(a)), UP, (-math.sin(a), 0, math.cos(a))])
	train = lathe((0, 0.43, 0), UP, [(0, 0.74), (0.05, 0.78), (0.11, 0.78)], 32)
	cheek = [(-0.62, 0.53), (0.50, 0.53), (0.24, 1.42), (-0.16, 1.42)]
	half = loft([[(x, y, 0.40) for x, y in cheek], [(x, y, 0.47) for x, y in cheek]])
	half += loft([[(x, y, 0.40) for x, y in ((-0.62, 0.53), (-0.52, 0.53), (-0.12, 1.36), (-0.20, 1.36))], [(x, y, 0.56) for x, y in ((-0.62, 0.53), (-0.52, 0.53), (-0.12, 1.36), (-0.20, 1.36))]])
	half += tube((t[0], t[1], 0.46), (t[0], t[1], 0.66), 0.13)
	train += half.both()
	# the sight on its right, on a stalk of its own, and the ready box on its left
	s = (-0.32, 0.88)
	train += between((s[0] - 0.16, 0.70, 0.45), (s[0] + 0.16, 0.86, s[1] + 0.18))
	train += lathe((s[0], 0, s[1]), UP, [(0.80, 0.20), (0.86, 0.23), (1.12, 0.23), (1.12, 0.26), (1.20, 0.26), (1.20, 0.17), (1.34, 0.17)], 24)
	train += lathe((s[0], 0, s[1]), UP, [(1.34, 0.19), (1.40, 0.245), (1.78, 0.245), (1.90, 0.225), (2.00, 0.165), (2.05, 0.09), (2.065, 0)], 24, "radome")
	train += Face((s[0] + 0.235, 1.62, s[1]), (1, 0, 0)).slab(rectangle(-0.10, -0.13, 0.10, 0.12, 0.04), 0.025, 0.04, "glass", "grey")
	train += loft([[(x, y, -1.06) for x, y in ((-0.42, 1.04), (0.14, 1.04), (0.14, 1.50), (0.02, 1.62), (-0.42, 1.62))], [(x, y, -0.74) for x, y in ((-0.42, 1.04), (0.14, 1.04), (0.14, 1.50), (0.02, 1.62), (-0.42, 1.62))]])
	train += between((-0.30, 0.56, -0.89), (-0.06, 1.06, -0.52), "steel")   # it swings past the rail behind
	# the gun in its cover, the recoil sleeve, the barrel and a second, smaller gun beside it
	cover = lambda x, w, y0, y1: [(x, y, z) for z, y in ((-w, y0), (w, y0), (w, y1 - 0.09), (w - 0.09, y1), (-w + 0.09, y1), (-w, y1 - 0.09))]
	e = loft([cover(-0.70, 0.25, 1.10, 1.46), cover(0.36, 0.27, 1.06, 1.52)])
	e += plate([(-0.71, 1.02, -0.27), (-0.71, 1.02, 0.27), (-0.71, 1.40, 0.27), (-0.71, 1.40, -0.27)], (-1, 0, 0), 0.02, 0.02)
	e += loft([[(x, y, z * w) for y, z in ((1.08, -1), (1.08, 1), (1.46, 1), (1.46, -1))] for x, w in ((0.34, 0.24), (0.62, 0.15))])
	e += lathe((0, t[1] - 0.03, 0), (1, 0, 0), [(0.40, 0.19), (0.95, 0.14), (1.02, 0.14), (1.04, 0.10), (1.05, 0.03)], 20)
	e += tube((0.55, t[1] + 0.14, 0), (1.28, t[1] + 0.12, 0), 0.05, segments=12)
	e += lathe((1.24, t[1] + 0.12, 0), (1, 0, 0), [(0, 0.062), (0.09, 0.062)], 12)
	e += bored(0, t[1] - 0.03, 0, [(0.95, 0.055), (2.28, 0.036), (2.30, 0.052), (2.50, 0.052)], 0.0125, segments=12)
	for z in (-0.34,):
		e += between((-0.10, 1.02, z - 0.06), (0.50, 1.20, z + 0.06), "steel")
		e += tube((0.50, 1.12, z), (0.98, 1.12, z), 0.026, segments=8, paint="steel")
		e += tube((0.98, 1.12, z), (1.16, 1.12, z), 0.036, segments=8, paint="steel")
	# all of it stands on a drum, as her port one shows over the deck's edge in hii-62d82fd1b5
	up = 0.38
	fixed, train, e = (part.moved(np.eye(3), (0, up, 0)) for part in (fixed, train, e))
	fixed += lathe((0, -0.05, 0), UP, [(0, 0.70), (up + 0.06, 0.70)], 32)
	return {"fixed": fixed, "train": train, "elevation": e, "trunnion": (0, t[1] + up, 0), "muzzles": [(2.50, t[1] - 0.03 + up, 0)]}


# --- the illuminators ---------------------------------------------------------

def director():
	# hii-6bac3543df in profile, hii-04e58458fc and dvids10128910 square on, hii-62d82fd1b5 between
	radius = FACTS["illuminator"]["dish"]["value"] * 0.3048 / 2
	t = np.array([0.06, 1.74, 0.0])
	fixed = lathe((0.05, -0.04, 0), UP, [(0, 0.74), (0.05, 0.74), (0.09, 0.66)], 32)
	trunk = lambda y, x0, x1, w: [(x0, y, -w), (x1, y, -w), (x1, y, w), (x0, y, w)]
	train = loft([trunk(0.04, -0.46, 0.62, 0.62), trunk(0.10, -0.46, 0.60, 0.62), trunk(0.34, -0.42, 0.34, 0.58), trunk(0.84, -0.395, 0.31, 0.55)])
	arm = lambda y, x0, x1, w: [(x0, y, 0.34), (x1, y, 0.34), (x1, y, w), (x0, y, w)]   # between them the dish's back and its weight swing down as it lays level
	train += loft([arm(0.82, -0.396, 0.29, 0.551), arm(1.34, -0.37, 0.26, 0.52)]).both()
	train += between((-0.38, 0.82, -0.36), (-0.24, 1.34, 0.36))
	cheek = [(-0.37, 1.32), (0.28, 1.32), (0.27, 1.86), (0.12, 1.98), (-0.16, 1.98), (-0.37, 1.70)]
	half = loft([[(x, y, 0.34) for x, y in cheek], [(x, y, 0.52) for x, y in cheek]])
	half += tube((t[0], t[1], 0.50), (t[0], t[1], 0.60), 0.16)
	half += between((-0.46, 1.42, 0.10), (-0.34, 1.72, 0.48), "steel")
	half += between((-0.40, 0.46, 0.55), (0.14, 1.10, 0.60))
	train += half.both()
	train += sweep([(-0.44, 0.5, 0.2), (-0.52, 1.0, 0.24), (-0.50, 1.5, 0.22), (-0.30, 1.92, 0.12)], 0.022, 6, "dark")
	# the dish, level: its middle 0.61 ahead of the trunnions and 0.20 below; hollow in front, its back a cone to the gimbal
	c = np.array([t[0] + 0.62, t[1] - 0.18, 0.0])
	deep = 0.36
	bowl = [(-deep * (1 - (r / radius) ** 2), r) for r in np.linspace(0, radius, 9)]
	rear = [(-deep * (1 - (r / radius) ** 2) - 0.05, r) for r in np.linspace(radius, 0.34, 7)]
	e = lathe(c, (1, 0, 0), bowl + [(-0.02, radius + 0.02), (-0.06, radius + 0.02)] + rear + [(-0.52, 0.30), (-0.52, 0)], 48, "grey")
	e += between((c[0] - 0.80, t[1] - 0.22, -0.30), (c[0] - 0.42, t[1] + 0.20, 0.30))
	e += between((t[0] - 0.12, t[1] - 0.14, -0.35), (t[0] + 0.12, t[1] + 0.14, 0.35), "steel")
	e += between((c[0] - 0.62, c[1] - 0.62, -0.20), (c[0] - 0.36, c[1] - 0.18, 0.20), "steel")
	e += tube(c + (-deep, 0, 0), c + (-deep + 0.16, 0, 0), 0.045, 0.02, 8, "steel")
	# the feed on its boom from the dish's head, and two stays
	feed = c + np.array([1.36, 0.52, 0])
	e += sweep([c + (-0.24, radius - 0.10, 0), c + (0.02, radius + 0.07, 0), c + (0.36, radius + 0.03, 0), feed + (-0.10, 0.20, 0), feed + (0.06, 0.13, 0)], 0.045, 8, "steel")
	e += lathe(feed + (0.12, 0.05, 0), unit((-1, -0.30, 0)), [(0, 0.09), (0.16, 0.10), (0.22, 0.05)], 14, "steel")
	for s in (1, -1):
		e += tube(feed + (-0.02, 0.10, 0.03 * s), c + (-0.03, 0.10, 0.98 * s), 0.016, segments=6, paint="steel")
	return {"fixed": fixed, "train": train, "elevation": e, "trunnion": tuple(t), "muzzles": [tuple(feed + (0.15, 0.05, 0))]}


# --- the torpedo tubes ----------------------------------------------------------

def torpedo():
	# hii-6bac3543df and hii-da231667a8 with their covers off, dvids9984297 from below. They do not turn: the deck-edge rail runs just outboard of
	# them in every photo, and would have to come down first
	fixed = lathe((0, -0.05, 0), UP, [(-0.33, 0.36), (0, 0.36), (0, 0.46), (0.09, 0.46), (0.09, 0.36), (0.14, 0.36)], 28)   # on a pedestal: the deck dips there
	fixed += between((-0.42, 0.11, -0.40), (0.62, 0.20, 0.40))
	fixed += lathe((0, 0.06, 0), UP, [(0, 0.40), (0.08, 0.40)], 28, "steel")
	r = 0.19
	for y, z in ((0.40, -0.23), (0.40, 0.23), (0.78, 0.0)):
		fixed += lathe((0, y, z), (1, 0, 0), [(-1.62, 0), (-1.62, r * 0.80), (-1.55, r + 0.045), (-0.98, r + 0.045), (-0.96, r), (0.05, r), (0.05, r + 0.022), (0.11, r + 0.022), (0.11, r), (1.88, r), (1.88, r + 0.022), (1.94, r + 0.022), (1.94, r * 0.9), (1.90, r * 0.86), (1.90, 0)],
			24, ["steel", "steel", "steel", "steel"] + ["grey"] * 8 + ["dark", "dark"])
	for x in (-0.34, 0.52):
		fixed += loft([[(x - 0.05, y, z) for y, z in ((0.18, -0.46), (0.18, 0.46), (0.48, 0.46), (0.86, 0.17), (0.86, -0.17), (0.48, -0.46))], [(x + 0.05, y, z) for y, z in ((0.18, -0.46), (0.18, 0.46), (0.48, 0.46), (0.86, 0.17), (0.86, -0.17), (0.48, -0.46))]])
	return {"fixed": fixed, "muzzles": [(1.94, 0.40, -0.23), (1.94, 0.40, 0.23), (1.94, 0.78, 0.0)]}


KINDS = {"gun": gun, "cannon": cannon, "machine_gun": machine_gun, "director": director, "torpedo": torpedo}


def mounts():
	# Each mount at its place: its meshes, its hinges, its muzzles, all in the ship's axes at rest
	made, out = {}, []
	for name, m in MOUNTS.items():
		kind = made.setdefault(m["kind"], KINDS[m["kind"]]()) if m["kind"] not in made else made[m["kind"]]
		place, way, laid = np.array(m["place"], float), turn(UP, m["heading"]), m.get("laid", 0)
		flip = m.get("mirrored", False)
		stand = lambda mesh: (mesh.mirrored() if flip else mesh).moved(way, place)
		put = lambda p: way @ (np.asarray(p, float) * ((1, 1, -1) if flip else 1)) + place
		entry = {**m, "pivot": place, "fixed": stand(kind["fixed"]), "travel": {}}
		if "elevation" in kind:
			t, tilt = np.array(kind["trunnion"], float), turn(SIDE, laid)
			entry["elevation"] = stand(kind["elevation"].moved(tilt, about=t))
			entry["trunnion"] = put(t)
			entry["muzzles"] = [put(tilt @ (np.array(p, float) - t) + t) for p in kind["muzzles"]]
			entry["axis"] = way @ SIDE
			entry["train"] = stand(kind["train"])
			turned, tilted = L["travel"][m["kind"]]
			entry["travel"] = {"train": [-turned, turned], "elevation": [v - laid for v in tilted]}   # from the rest
		else:
			entry["muzzles"] = [put(p) for p in kind["muzzles"]]
		out.append(entry)
	return out


# --- the launchers' cells --------------------------------------------------------

def lid(length, width, height):
	# One hatch, its hinge line at the origin and the hatch lying toward -x: a tray of steel, its gritted top
	outline = lambda d, r: rounded([(-length + d, -width / 2 + d), (-d - 0.05, -width / 2 + d), (-d - 0.05, width / 2 - d), (-length + d, width / 2 - d)], r, 3)
	loop = lambda d, r, y: [(x, y, z) for x, z in outline(d, r)]
	mesh = loft([loop(0, 0.05, -height), loop(0, 0.05, -0.035), loop(0.035, 0.04, 0.0)], "grey", ends=("grey", "lid"))
	for z in (-width * 0.32, width * 0.32):
		mesh += tube((-0.01, -0.035, z - 0.09), (-0.01, -0.035, z + 0.09), 0.035, segments=10)
		mesh += between((-0.12, -0.05, z - 0.06), (-0.01, -0.004, z + 0.06))
	return mesh


def cells():
	# Every cell and uptake hatch: (group, number, pattern, middle of its closed top, bearing to its hinge). A module
	# is two rows of four across the ship with the uptake between, the forward row hinged forward, the after row aft
	hatch, vent = [], []
	for group, g in CELLS["groups"].items():
		x0, x1, half, top = L["launchers"][g["block"]]
		deep, wide = (x1 - x0) / g["long"], 2 * half / g["wide"]
		number = 0
		for i in range(g["long"]):
			for j in range(g["wide"]):
				cx, cz = x1 - deep * (i + 0.5), -half + wide * (j + 0.5)
				for row, way in ((1, 0), (-1, 180)):
					for k in range(4):
						number += 1
						z = cz + (k - 1.5) * CELLS["pitch"]
						hatch.append({"group": group, "number": number, "pattern": "cell", "position": np.array([cx + row * CELLS["offset"], top, z]), "hinge": way})
				vent.append({"group": group, "number": len([v for v in vent if v["group"] == group]) + 1, "pattern": "vent", "position": np.array([cx, top - 0.02, cz]), "hinge": 0})
	return hatch, vent


def hatches():
	# The two patterns' own lids, about their hinges
	return {"cell": lid(CELLS["lid"][0], CELLS["lid"][1], CELLS["lid"][2]), "vent": lid(CELLS["vent"][0], CELLS["vent"][1], CELLS["vent"][2])}


def hinge(cell):
	# Where a cell's hinge line stands, from the middle of its closed top
	size = CELLS["lid"][0] if cell["pattern"] == "cell" else CELLS["vent"][0]
	a = math.radians(cell["hinge"])
	return cell["position"] + np.array([math.cos(a), 0, -math.sin(a)]) * (size / 2)


def uncapped(mesh, *heights):
	# A loft without its level ends at these heights
	keep = [i for i, f in enumerate(mesh.faces) if not any(all(abs(mesh.points[k][1] - y) < 1e-6 for k in f) for y in heights)]
	mesh.faces, mesh.paints, mesh.smooth = ([listed[i] for i in keep] for listed in (mesh.faces, mesh.paints, mesh.smooth))
	return mesh


def launchers():
	# The decks the cells open through: a raised frame and the coamings, and every lid shut
	frame, shut = Mesh(), Mesh()
	lids, (hatch, vent) = hatches(), cells()
	for g in CELLS["groups"].values():
		x0, x1, half, top = L["launchers"][g["block"]]
		y = top - CELLS["lid"][2]
		if g["block"] in L["launchers"]["apron"]:
			# the forward one stands in a platform, level over the rising deck: a lip round it, its walls set back
			# under, and a plate either side running forward down to nothing
			a, b, wide, lip, thick, nose = L["launchers"]["apron"][g["block"]]
			ring = lambda d, h: [(a - d, h, -wide - d), (b + d, h, -wide - d), (b + d, h, wide + d), (a - d, h, wide + d)]
			frame += uncapped(loft([ring(-0.04, lip - 1.1), ring(-0.04, lip - thick)], "grey"), lip - 1.1, lip - thick)
			frame += uncapped(loft([ring(0, lip - thick), ring(0, lip - 0.02), ring(-0.02, lip)], "grey"), lip - thick, lip)
			under = Face((0, lip - thick, 0), -UP)
			frame += under.sheet([under.flat(q) for q in ring(0, lip - thick)], [[under.flat(q) for q in ring(-0.04, lip - thick)]])
			y, over = lip, Face((0, lip, 0), UP)
			frame += over.sheet([over.flat(q) for q in ring(-0.02, lip)], [[over.flat((x, lip, z)) for x, z in ((x0 - 0.03, -half - 0.03), (x1 + 0.03, -half - 0.03), (x1 + 0.03, half + 0.03), (x0 - 0.03, half + 0.03))]])
			# (to port alone, where a ramp fills in ahead of it as far as the loading hatch's side)
			plate = [(a, lip - 1.1), (nose, lip + 0.19), (b, lip - 0.02), (a, lip - thick)]
			frame += loft([[(x, h, z) for x, h in plate] for z in (wide - 0.03, wide + 0.05)], "grey").mirrored()
			inner = L["launchers"]["ramp"]
			ramp = lambda z: [(b - 0.1, lip - 1.1, z), (nose, lip + 0.1, z), (nose, lip + 0.17, z), (b - 0.1, lip - 0.16, z)]
			frame += loft([ramp(-wide + 0.02), ramp(inner)], ["grey", "deck", "deck", "grey"], ends=("grey", "dark"))
		rim = lambda d, h: [(x0 - d, h, -half - d), (x1 + d, h, -half - d), (x1 + d, h, half + d), (x0 - d, h, half + d)]
		frame += uncapped(loft([rim(0.10, y - 0.55), rim(0.10, y - 0.05), rim(0.03, y)], "grey"), y - 0.55, y)
		# its top, open under every lid: a dark well as deep as is ever seen into
		face = Face((0, y, 0), UP)
		mouth = {"cell": (0.29, 0.28), "vent": (0.13, 1.24)}   # half the opening's length and breadth, guessed inside the lids' own
		holes = [[face.flat((c["position"][0] + i * mouth[c["pattern"]][0], y, c["position"][2] + k * mouth[c["pattern"]][1])) for i, k in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
			for c in hatch + vent if L["cells"]["groups"][c["group"]] is g]
		frame += face.sheet([face.flat(q) for q in rim(0.03, y)], holes)
		for h in holes:
			frame += face.recess(h, 1.6, "dark", "dark")
	for c in hatch + vent:
		shut += lids[c["pattern"]].moved(turn(UP, c["hinge"]), hinge(c))
	return frame, shut


def opened(mesh):
	# The decks without what lies inside the launchers, where their cells go down through
	out = Mesh()
	for f, paint, smooth in zip(mesh.faces, mesh.paints, mesh.smooth):
		corners = np.array([mesh.points[i] for i in f])
		pieces = [corners]
		for g in CELLS["groups"].values() if paint == "deck" else ():
			x0, x1, half, top = L["launchers"][g["block"]]
			if corners[:, 0].max() < x0 or corners[:, 0].min() > x1 or abs(corners[:, 1].mean() - top) > 0.8:
				continue
			left = pieces if len(pieces) > 1 else [corners[list(t)] for t in split(corners)]
			pieces = []
			for axis, station, way in ((0, x0, -1), (0, x1, 1), (2, -half, -1), (2, half, 1)):
				within = []
				for piece in left:
					for q in cut(piece, axis, station):
						(pieces if way * (q[:, axis].mean() - station) > 0 else within).append(q)
				left = within
		for q in pieces:
			out.add(q, [tuple(range(len(q)))], paint, smooth)
	return out


# --- the decoys and the jammers ----------------------------------------------------

def decoys():
	# Three launchers a side beside the fore stack, under their canvas in every photo of her
	mesh, d = Mesh(), L["decoys"]
	y0, y1 = d["heights"]
	for x, z in d["places"]:
		loop = lambda y, a, b: [(x + u, y, z + d["lean"] * (y - y0) / (y1 - y0) + v) for u, v in rounded([(-a, -b), (a, -b), (a, b), (-a, b)], 0.09, 2)]
		mesh += loft([loop(y0, 0.40, 0.50), loop(y0 + 0.5, 0.37, 0.42), loop(y0 + 1.4, 0.34, 0.33), loop(y1 - 0.12, 0.33, 0.27), loop(y1, 0.27, 0.20)], "canvas")
	return mesh.both()


def jammers():
	# Two flat faces at 45 degrees to her length each side, one looking forward and one aft, on a pedestal
	mesh, j = Mesh(), L["jammers"]
	middle, (y0, y1, y2), p = j["middle"], j["heights"], j["pedestal"]
	out = lambda y: j["face"][0] - (y - j["face"][1]) * j["face"][2]

	def loop(y, low):
		front, side = (j["front"][0], j["side"][0]) if low else (j["front"][1], j["side"][1])
		half = [(side, j["back"]), (side, out(max(y, y1)) - side), (out(max(y, y1)) - front, front)]
		return [(middle + x, y, z) for x, z in half] + [(middle - x, y, z) for x, z in half[::-1]]
	mesh += loft([loop(y0, True), loop(y1, True), loop(y2, False)], "grey")
	sponson = ship.HOUSE["sponson"]
	front = lambda y: sponson["foot"][2][1] - sponson["lean"][1] * (y - sponson["foot"][0])
	deck = sponson["top"]
	low, high, behind = p["half"]
	mesh += loft([[(middle + behind, y, p["back"]), (middle + x, y, front(y)), (middle - x, y, front(y)), (middle - behind, y, p["back"])] for y, x in ((deck - 0.02, low), (y0 + 0.02, high))])
	mesh += between((middle - behind, y0, p["back"]), (middle + behind, p["head"], j["back"] + 0.05))
	for s in (1, -1):
		corners = [np.array((middle + s * x, y, out(y) - x)) for a, b, y in j["panel"] for x in (a, b)]
		q = [corners[k] for k in (0, 1, 3, 2)]
		n = np.cross(q[1] - q[0], q[3] - q[0])
		f = Face(sum(q) / 4, n if n[2] > 0 else -n)
		flat = [np.array(f.flat(c)) for c in q]
		mesh += f.slab([c * (1 + 0.03 / abs(c)) for c in flat], 0.025, 0.02, "steel")
		mesh += f.slab(flat, 0.045, 0.02, "radome", "steel")
		for c in flat:
			mesh += lathe(f.at(*(c * (1 + 0.035 / abs(c))), 0.0), f.normal, [(0, 0.045), (0.06, 0.045), (0.06, 0)], 8, "steel")
	return mesh.both()
