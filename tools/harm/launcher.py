# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the HARM's single-rail launcher as the Navy and Marine Corps carry it, the LAU-118 (claude/plans/air-ground.md),
# from nothing on each run: every number comes from launcher.json, the cited sizes and the layout the solved photos
# measure. Writes the model as glTF binary and its points file: true metres in the engine's axes (x forward, y up, z to
# the right), origin at the centre of gravity. One node, `body`: nothing on it moves.
#
# The frame, the helpers its pieces are made with, the atlas and the export are the Maverick launcher's
# (../maverick/launcher.py), read with this one's facts; its bolts, seams and holes are paint (paint.py), since on the
# real one they lie flush.
#
# --draft skips the paint and keeps a material to each finish. --cache DIR keeps the atlas's UVs and bakes there between
# builds (../cache.py). --facts FILE builds from another facts file; --whole keeps the hidden faces, every part a closed
# solid; --bakes FILE keeps the bakes for a look at the paint without Blender.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P launcher.py -- lau118 OUT.glb OUT.json [--draft] [--cache DIR] [--facts FILE] [--whole] [--bakes FILE]
import importlib.util, json, math, sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent


def module(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	made = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(made)
	return made


if "--facts" not in sys.argv:
	sys.argv += ["--facts", str(HERE / "launcher.json")]      # what the Maverick launcher's module reads as it loads
shared = module("launcher_shared", HERE.parent / "maverick/launcher.py")
shared.painting = module("harm_paint", HERE / "paint.py")
LAYOUT, SPEC, INCH = shared.LAYOUT, shared.SPEC, shared.INCH
place, turned, prism, sideways, level, spaced = shared.place, shared.turned, shared.prism, shared.sideways, shared.level, shared.spaced


def straight(knots):
	# A line through (station, value) knots, straight between them and held level past its ends: flat plate
	def at(s):
		if s <= knots[0][0]:
			return knots[0][1]
		for (a, u), (b, v) in zip(knots, knots[1:]):
			if s <= b:
				return u + (v - u) * (s - a) / (b - a)
		return knots[-1][1]
	return at


def corner(x, z, r, start, steps=4):
	# a section's rounded corner, a quarter turn from `start` degrees down to it less 90, about the corner's own middle
	return [(x + r * math.cos(math.radians(start - 90 * i / steps)), z + r * math.sin(math.radians(start - 90 * i / steps))) for i in range(steps + 1)]


def box():
	# The housing and its two fairings, one skin: a wedge with a blunt nose, flat sides, and an end rounded over from top
	# and foot
	b = LAYOUT["box"]
	wide, top, foot, edge = (straight(b[k]) for k in ("wide", "top", "foot", "edges"))
	end, turn = b["wide"][-1][0], b["turn"]
	stations = spaced(b["wide"][0][0], end - turn, 8.0, *[k[0] for line in ("wide", "top", "foot", "edges") for k in b[line]])
	stations += [end - turn + turn * math.sin(math.radians(a)) for a in (15, 30, 45, 60, 72, 82, 90)]
	rings = []
	for s in sorted(stations):
		over = max(0.0, s - (end - turn))
		drop = turn - math.sqrt(max(0.0, turn ** 2 - over ** 2))
		w, z, f, r = wide(s), top(s) - drop, foot(s) + drop, edge(s)
		r = min(r, 0.6 * w)
		low = min(0.1, r)
		half = corner(w - r, z - r, r, 90) + [(w, f + low), (w - low, f)]
		rings.append((s, shared.whole([(max(x, 0.01), y) for x, y in half])))
	return [shared.lofted(rings) + ("paint",)]


def skirt():
	# The arched shelf the lugs stand on and the pylon's sway braces bear on: thin at its edges, faired into the box's sides
	k = LAYOUT["skirt"]
	(a, b), ring = k["stations"], shared.whole([tuple(p) for p in k["half"]])
	return [shared.lofted([(s, ring) for s in (a, (a + b) / 2, b)]) + ("paint",)]


def tracks():
	# The two launching tracks the missile's hangers run in, drawn in at their forward ends; the aft one's end leans
	out = []
	for t in LAYOUT["tracks"].values():
		section, share = shared.whole([tuple(p) for p in t["section"]]), straight(t["wide"])
		high = max(z for _, z in section)
		vertices, faces = shared.lofted([(s, [(y * (share(s) if abs(y) > 0.8 else 1), z) for y, z in section]) for s, _ in t["wide"]])
		last = len(section)
		for i, (y, z) in enumerate(section):
			vertices[len(vertices) - last + i] = place(t["wide"][-1][0] + t["lean"] * (high - z), y * t["wide"][-1][1], z)
		out.append((vertices, faces, "track"))
	return out


def wire(path, right, radius, sides=8):
	# A bent wire standing `right` of the middle, through places of (station, up)
	rings = []
	for i, (s, z) in enumerate(path):
		(a, b), (c, d) = path[max(0, i - 1)], path[min(len(path) - 1, i + 1)]
		along = math.hypot(c - a, d - b)
		up = ((b - d) / along, (c - a) / along)
		rings += [place(s + up[0] * radius * math.cos(t), right + radius * math.sin(t), z + up[1] * radius * math.cos(t)) for t in (2 * math.pi * k / sides for k in range(sides))]
	n, m = sides, len(path)
	return rings, [tuple(range(n)), tuple(range((m - 1) * n, m * n))] + [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)]


def eased(points, steps=4):
	# a run of places on a smooth curve through them (Catmull-Rom)
	out = []
	for i in range(len(points) - 1):
		p = [Vector(points[min(max(j, 0), len(points) - 1)]) for j in (i - 1, i, i + 1, i + 2)]
		for k in range(steps):
			t = k / steps
			out.append(tuple(0.5 * (2 * p[1] + (p[2] - p[0]) * t + (2 * p[0] - 5 * p[1] + 4 * p[2] - p[3]) * t ** 2 + (3 * p[1] - p[0] - 3 * p[2] + p[3]) * t ** 3)))
	return out + [tuple(points[-1])]


def lug(station):
	# A suspension lug, one bar bent over from foot to foot: rings between its eye's outline and its own, rounded, as deep
	# fore and aft as the bar is at that height
	k, foot = LAYOUT["lug"], LAYOUT["mount"][1]
	deep = straight(k["deep"])
	spring = 1.0      # below here a ring lies level; above, the rings turn round the bend

	def run(line, n):
		# from the foot up the left side to the middle of the top: level places up to the spring, then even steps
		at = straight([(z, w / 2) for z, w in line])
		low = [(at(z), z) for z in (-0.3, 0.0, 0.12, 0.3, 0.55, 0.8, spring)]
		bend = eased([(w / 2, z) for z, w in line if z > spring] + [(0.0, line[-1][0])], 6)
		bend = [low[-1]] + bend
		far = [0.0]
		for p, q in zip(bend, bend[1:]):
			far.append(far[-1] + math.dist(p, q))
		out = list(low)
		for i in range(1, n + 1):
			d = far[-1] * i / n
			j = next(j for j in range(1, len(far)) if far[j] >= d - 1e-9)
			t = (d - far[j - 1]) / (far[j] - far[j - 1])
			out.append(tuple(a + (b - a) * t for a, b in zip(bend[j - 1], bend[j])))
		return out
	half = list(zip(run(k["eye"], 9), run(k["wide"], 9)))
	pairs = [((-a[0], a[1]), (-b[0], b[1])) for a, b in half] + [(a, b) for a, b in half[-2::-1]]
	vertices, n = [], 0
	for (y0, z0), (y1, z1) in pairs:
		thick, d = math.hypot(y1 - y0, z1 - z0), deep(max(z1, z0)) / 2
		r = min(0.42 * thick, 0.16 + 0.12 * max(0.0, min(1.0, z1 - 1.0)))
		ring = shared.arc((thick - r, d - r), r, 0, 90, 3) + shared.arc((r * 0.6, d - r * 0.6), r * 0.6, 90, 180, 3)
		ring += [(u, -s) for u, s in reversed(ring)]
		vertices += [place(station + s, y0 + (y1 - y0) * u / thick, foot + z0 + (z1 - z0) * u / thick) for u, s in ring]
		n = len(ring)
	m = len(pairs)
	faces = [tuple(range(n)), tuple(range((m - 1) * n, m * n))] + [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m - 1) for i in range(n)]
	return vertices, faces, "lug"


def umbilical():
	# Under the forward fairing: the bumper that stands against the missile's post, the plug in the post's top, the conduit
	# and block behind them, and to port a pin with its lanyard
	u, up = LAYOUT["umbilical"], Vector((0, 0, 1))
	half = u["bumper"]["half"]
	out = [prism([tuple(p) for p in u["bumper"]["outline"]], sideways(1), -half, half, 0.0) + ("rubber",)]
	path = u["plug"]["path"]
	out.append(turned(place(u["plug"]["station"], 0, path[0][0]), up, [(z - path[0][0], r) for z, r in path], 16) + ("black",))
	for k in ("conduit", "block"):
		(a, b), w, (z0, z1) = u[k]["stations"], u[k]["half"], u[k]["up"]
		out.append(prism([(a, -w), (b, -w), (b, w), (a, w)], level, z1, z0, 0.06) + ("black",))
	p, port = u["pin"], Vector((0, 1, 0))
	out.append(turned(place(p["station"], -1.6, p["up"]), port, [(0, p["housing"]), (0.18, p["housing"]), (0.24, p["housing"] - 0.06)], 20) + ("black",))
	out.append(turned(place(p["station"], -1.7, p["up"]), port, [(0, p["end"]), (0.26, p["end"]), (0.3, p["end"] - 0.05)], 16) + ("metal",))
	out.append(wire(eased([tuple(q) for q in u["lanyard"]]), -1.78, 0.035) + ("metal",))
	return out


def fittings():
	# What stands proud of the skin: the detent's handle on each side, the connectors on the tail and the screws' heads ahead
	out, h, up = [], LAYOUT["handle"], Vector((0, 0, 1))
	for side, name in ((-1, "port"), (1, "starboard")):
		(s, z), r, proud = h[name]["disc"], h[name]["radius"], h[name]["proud"]
		out.append(turned(place(s, side * 1.6, z), Vector((0, -side, 0)), [(0, r), (0.1 + proud - 0.04, r), (0.1 + proud, r - 0.05)], 24) + ("metal",))
	s, z, r = h["bolt"]
	out.append(turned(place(s, 1.6, z), Vector((0, -1, 0)), [(0, r), (0.13, r), (0.17, r - 0.06)], 16) + ("bronze",))
	for c in LAYOUT["connectors"]:
		(a, b), w, (z0, z1), (r, high) = c["stations"], c["half"], c["up"], c["neck"]
		out.append(prism(shared.rounded([(a, -w), (b, -w), (b, w), (a, w)], 0.2), level, z0, z1, 0.05) + ("track",))
		out.append(turned(place((a + b) / 2, 0, z1 - 0.05), up, [(0, r), (high - z1, r), (high - z1 + 0.05, r - 0.06)], 20) + ("metal",))
	top = LAYOUT["box"]["top"][2][1]
	for s, y in LAYOUT["heads"]:
		out.append(turned(place(s, y, top - 0.03), up, [(0, 0.17), (0.07, 0.17), (0.12, 0.1)], 12) + ("bronze",))
	return out


def points():
	# The points file: the frame and the places the engine and the server need. The seat is the hung missile's: where its
	# own `mount` goes, the way it faces and the way its top points. `shelves` and `arch` are the skirt's, for the pylon's
	# sway braces: its two ends along x, and its face as distance out from the middle and height from the crown
	station, top = LAYOUT["mount"]
	exported, half = shared.exported, SPEC["spacing"] / 2
	b, k, seat = LAYOUT["box"], LAYOUT["skirt"], LAYOUT["seat"]
	nose, tail = b["wide"][0][0], b["wide"][-1][0]
	face = [p for p in k["half"] if p[1] >= 11.5][:7]
	out = {
		"length": round((tail - nose) * INCH, 5), "width": round(2 * max(p[0] for p in k["half"]) * INCH, 5),
		"nose": exported(place(nose, 0, b["top"][0][1])), "tail": exported(place(tail, 0, b["top"][-1][1])), "gravity": exported(place(*shared.CG)),
		"mount": exported(place(station, 0, top)), "shelves": {"skirt": [exported(place(s, 0, top))[0] for s in k["stations"]]}, "arch": [[round(y * INCH, 5), round((z - top) * INCH, 5) + 0.0] for y, z in face],
		"lugs": [exported(place(s, 0, top)) for s in (station - half, station + half)],
		"seats": {"centre": {"top": exported(place(seat[0], 0, seat[1])), "forward": [1.0, 0.0, 0.0], "up": [0.0, 1.0, 0.0]}},
	}
	return {"frame": {"origin": {"station": round(shared.CG[0], 4), "height": round(shared.CG[2], 4), "about": "at the centre of gravity; stations are inches aft of the hung missile's nose, heights inches above its axis"}}, "joints": {}, "points": out}


def main():
	folder, keep = shared.option("--cache"), shared.option("--bakes")
	out = [a for a in shared.ARGS[1:] if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	station, half = LAYOUT["mount"][0], SPEC["spacing"] / 2
	shared.node("body", box() + skirt() + tracks() + umbilical() + fittings() + [lug(station - half), lug(station + half)], crease=32)
	if "--whole" not in sys.argv:
		shared.hidden.remove([o for o in bpy.data.objects if o.type == "MESH"], lambda o: None)
	if "--draft" not in sys.argv:
		shared.atlas(folder, keep)
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False)
	Path(out[1]).write_text(json.dumps(points(), indent="\t") + "\n")


if __name__ == "__main__":
	main()
