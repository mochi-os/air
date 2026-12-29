# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds Air's H125 (claude/plans/air-h125.md, Contract) from nothing on each
# run: the skin from shape.json's fitted numbers (form.py), its windows, doors
# and seams cut along layout.json's outlines (cut.py), and every other part
# from facts.json and layout.json. Writes the model as glTF binary, its points
# file and the features file the photo match measures it by: true metres in the
# engine's axes (x forward, y up, z starboard), each moving part a node on its
# hinge, at rest with no rotation.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P build.py -- OUT.glb OUT.json FEATURES.json [--draft] [--shape FILE] [--layout FILE]
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cut  # noqa: E402
import form  # noqa: E402
import interior  # noqa: E402
import parts  # noqa: E402
import rotor  # noqa: E402
from mesh import ORIGIN, along, at, box, curve, exported, loft, merge, outward, mirrored, painted, prism, rod, tidy, tube, turned, unit  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:]


def option(name):
	# An option's value (--name VALUE), taken out of ARGS; None if not given
	if name not in ARGS:
		return None
	i = ARGS.index(name)
	found = ARGS[i + 1]
	del ARGS[i:i + 2]
	return found


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


SHAPE = json.loads(Path(option("--shape") or HERE / "shape.json").read_text())
LAYOUT = json.loads(Path(option("--layout") or HERE / "layout.json").read_text())
FACTS = json.loads((HERE / "facts.json").read_text())
OUTLINES = {name: np.array(points, float) for name, points in LAYOUT["outlines"].items()}
SKIN = form.Skin(SHAPE)
SIDES = {"right": 1, "left": -1}

NODES, HINGES, JOINTS, MATERIALS = {}, {}, {}, {}
LANDMARKS, MARKS, CURVES = {}, {}, {}
LIGHTS = {}   # each lamp the engine lights: its place, the node it rides, its colour


def linear(srgb):
	return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in srgb)) + (1,)


# Base colours as the screen shows them (layout.json finishes), the share of
# metal and the roughness of each finish
FINISHES = {name: entry for name, entry in LAYOUT["finishes"].items() if isinstance(entry, dict)}


def material(name):
	if name not in MATERIALS:
		f = FINISHES[name]
		m = bpy.data.materials.new(name)
		m.use_nodes = True
		shader = m.node_tree.nodes["Principled BSDF"].inputs
		shader["Base Color"].default_value = linear(f["colour"])
		shader["Metallic"].default_value = f.get("metal", 0.0)
		shader["Roughness"].default_value = f.get("rough", 0.5)
		if "alpha" in f:
			shader["Alpha"].default_value = f["alpha"]
			m.surface_render_method = "BLENDED"
		m.use_backface_culling = not f.get("sheet", False)
		m.diffuse_color = linear(f["colour"])
		MATERIALS[name] = m
	return MATERIALS[name]


def node(name, mesh=None, paint="paint", parent=None, hinge=None, sharp=35, recalculate=True):
	# An object at `hinge` (the aircraft's millimetres). A mesh's points are
	# given in the aircraft's frame and stored from the hinge; every ancestor
	# rests unrotated, so a child's place is its hinge less its parent's
	hinge = at(hinge) if hinge is not None else HINGES[parent].copy() if parent else Vector()
	data = None
	if mesh:
		vertices, faces = mesh[0], mesh[1]
		paints = [p or paint for p in mesh[2]] if len(mesh) > 2 else [paint] * len(faces)
		data = bpy.data.meshes.new(name)
		# the aircraft's frame is right-handed (X aft, Y starboard, Z up) and so
		# is Blender's (x forward, y port, z up): the same turn, no face reversed
		data.from_pydata([at(v) - hinge for v in vertices], [], [tuple(f) for f in faces])
		names = sorted(set(paints))
		for n in names:
			data.materials.append(material(n))
		for polygon, n in zip(data.polygons, paints):
			polygon.material_index = names.index(n)
		tidy(data, recalculate, sharp)
	made = bpy.data.objects.new(name, data)
	bpy.context.scene.collection.objects.link(made)
	if parent:
		made.parent = NODES[parent]
	made.location = hinge - (HINGES[parent] if parent else Vector())
	NODES[name], HINGES[name] = made, hinge.copy()
	return made


def joint(name, axis, arm, want, drive, keys, motion="rotate"):
	# Records a joint: its axis (the aircraft's frame) turned so that a
	# positive angle moves `arm`, from the hinge toward the part, toward
	# `want`, or a positive slide moves along `want`
	axis, want = along(axis), along(want)
	if (axis.cross(along(arm)).dot(want) if motion == "rotate" else axis.dot(want)) < 0:
		axis = -axis
	JOINTS[name] = {"motion": motion, "axis": exported(axis), "drive": drive, "keys": keys}


def shown(name, drive, keys):
	# Records a node that is there or not
	JOINTS[name] = {"motion": "show", "drive": drive, "keys": keys}


def bends(name, key, drive, keys):
	# Records a shape key's drive, beside its node's own joint if it has one
	JOINTS.setdefault(name, {"motion": "morph"}).setdefault("morphs", {})[key] = {"drive": drive, "keys": keys}


def on_skin(station, angle=None, y=None, z=None):
	# A point on the skin at a station: by its angle from the station's
	# centre, or the topmost at a given y, or the outermost to starboard at a given z
	if angle is not None:
		return SKIN.ring(station, np.array([angle]))[0]
	if y is not None:
		low, high = SKIN.centre(station), 3200.0
		for _ in range(50):
			m = (low + high) / 2
			low, high = (m, high) if SKIN.distance(np.array([float(station)]), np.array([float(y)]), np.array([m]))[0] < 0 else (low, m)
		return np.array([station, y, low])
	low, high = 0.0, 1200.0
	for _ in range(50):
		m = (low + high) / 2
		low, high = (m, high) if SKIN.distance(np.array([float(station)]), np.array([m]), np.array([float(z)]))[0] < 0 else (low, m)
	return np.array([station, low, z])


def normal_at(point):
	# The way the skin faces at a point
	p = np.asarray(point, float)
	d = [SKIN.distance(*(np.array([v]) for v in p + s))[0] - SKIN.distance(*(np.array([v]) for v in p - s))[0] for s in np.eye(3) * 4]
	return unit(d)


def normals_at(points):
	# The same at many points at once
	p = np.asarray(points, float)
	d = np.stack([SKIN.distance(*(p + s).T) - SKIN.distance(*(p - s).T) for s in np.eye(3) * 4], 1)
	return d / np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]


# --- the skin ---------------------------------------------------------------


def stations():
	# Rings along the body: close over the nose and the cowling's two ends, where
	# the section changes fastest, and wide down the boom
	runs = [(SKIN.body.start + 1.5, 160, 4), (160, 260, 8), (260, 700, 20), (700, 2250, 30), (2250, 2900, 12), (2900, 4650, 30), (4650, 5060, 8), (5060, 5600, 30), (5600, SKIN.end, 85)]
	out = []
	for low, high, step in runs:
		out += list(np.linspace(low, high, max(int(math.ceil((high - low) / step)), 1), endpoint=False))
	return np.array(out + [SKIN.end])


def turns():
	# The columns' angles round a ring, closer where the cowling's side stands
	# along the line of sight from the ring's centre
	quarter = np.concatenate([np.arange(-90, 54, 2.5), np.arange(54, 80, 0.6), np.arange(80, 90, 1.5)])
	half = np.radians(quarter)
	return np.concatenate([half, np.pi - half[::-1]])[:-1]


def body_rings():
	angles = np.unique(np.round(np.concatenate([turns(), [np.pi / 2]]), 6))
	return angles, [SKIN.ring(x, angles) for x in stations()]


def skin():
	# The closed skin's grid, as a Cutter
	angles, rings = body_rings()
	n = len(angles)
	last = np.array(rings[-1])
	middle = last.mean(0)
	for d in (0.35, 0.65, 0.86, 0.97):
		rings.append(middle + (last - middle) * math.sqrt(1 - d * d) + (LAYOUT["cap"]["length"] * d, 0, 0))
	vertices = [tuple(p) for ring in rings for p in ring]
	faces = []
	for i in range(len(rings) - 1):
		for j in range(n):
			k = (j + 1) % n
			# outward: aft, then round
			faces.append((i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j))
	tip = rings[0].mean(0) + (-1.5, 0, 0)
	vertices.append(tuple(tip))
	faces += [(len(vertices) - 1, (j + 1) % n, j) for j in range(n)]
	vertices.append(tuple(middle + (LAYOUT["cap"]["length"], 0, 0)))
	base = (len(rings) - 1) * n
	faces += [(len(vertices) - 1, base + j, base + (j + 1) % n) for j in range(n)]
	c = cut.Cutter(vertices, faces)
	f = next(iter(c.bm.faces))
	middle = f.calc_center_median()
	if f.normal.dot(Vector((middle.x - 1500, middle.y, middle.z - 1300))) < 0:
		import bmesh
		bmesh.ops.reverse_faces(c.bm, faces=c.bm.faces)
		c.bm.normal_update()
	return c


def windscreen_outline(side, post=None):
	# One pane's outline, from the middle post round (layout.json outlines), the post its own half width or `post`
	s = SIDES[side]
	post = LAYOUT["windscreen"]["post"] / 2 if post is None else post
	half = np.array([1, s, 1.0])
	foot, edge, top = (OUTLINES["windscreen_" + k] for k in ("foot", "side", "top"))
	foot, top = foot[foot[:, 1] > post], top[top[:, 1] > post]

	def ended(line, y):
		whole = OUTLINES["windscreen_foot"] if line == "foot" else OUTLINES["windscreen_top"]
		order = np.argsort(whole[:, 1])
		return np.array([np.interp(y, whole[order, 1], whole[order, k]) for k in range(3)])

	chain = np.vstack([[ended("foot", post)], foot[:-1], edge, top[1:], [ended("top", post)]])
	return softened(chain, LAYOUT["windscreen"]["corner"]) * half


def softened(chain, radius):
	# A closed outline's sharp corners turned to `radius`
	p = np.asarray(chain, float)
	out = []
	for a, b, c in zip(np.roll(p, 1, 0), p, np.roll(p, -1, 0)):
		u, v = a - b, c - b
		lu, lv = np.linalg.norm(u), np.linalg.norm(v)
		bend = math.pi - math.acos(np.clip(u @ v / max(lu * lv, 1e-9), -1, 1))
		if bend < math.radians(25):
			out.append(b)
			continue
		d = min(radius * math.tan(bend / 2), 0.45 * lu, 0.45 * lv)
		for t in np.linspace(0, 1, 7):
			out.append((1 - t) ** 2 * (b + u / lu * d) + 2 * t * (1 - t) * b + t * t * (b + v / lv * d))
	return np.array(out)


def windows(c):
	# Every pane with its dark seal round it. The seals' and gaps' widths are
	# layout.json's
	seal = LAYOUT["windows"]["seal"]
	w = LAYOUT["windscreen"]
	for side in SIDES:
		outline = windscreen_outline(side)
		clear = windscreen_outline(side, w["inside"]["seal"][0][0] - w["border"])      # its border is narrower along the post
		c.band(outline, inner=w["border"], outer=0, paint="rubber", clear=clear)
		c.mark(c.band(outline, inner=w["border"], outer=0, paint="rubber", clear=clear)[1], paint="glass")
	for name, points in OUTLINES.items():
		if name.startswith(("window_", "chin_", "roof_window_")):
			strip, core = c.band(points, inner=seal, outer=0, paint="rubber")
			c.mark(core, paint="tinted" if name.startswith("roof") else "glass")


# --- openings, seams and lettering ------------------------------------------

DOORS = ("door_front_right", "door_rear_right", "door_front_left", "door_slide_left", "hold_right", "hold_left", "hold_rear_left")


def top_line(points):
	# Points given in plan, laid on the skin's top
	return np.array([on_skin(x, y=y) for x, y in points])


def intake_outline():
	# The air intake's edge in the cowling's front face, even about the middle,
	# and the way that face looks
	h = LAYOUT["openings"]["intake"]["half"]
	points = sorted((p[2], p[0]) for p in OUTLINES["intake"])
	low, high = points[0][0], points[-1][0]
	face = [(np.interp(z, *zip(*points)), y, z) for z, y in ((low, -h), (low, h), (high, h), (high, -h))]
	lean = math.radians(53)
	return softened(face, 34), np.array((-math.sin(lean), 0, math.cos(lean)))


def settled(points, way, reach=140.0):
	# Points moved along `way` onto the skin
	p = np.asarray(points, float)
	low, high = np.full(len(p), -reach), np.full(len(p), reach)
	for _ in range(40):
		m = (low + high) / 2
		q = p + way * m[:, None]
		inside = SKIN.distance(q[:, 0], q[:, 1], q[:, 2]) < 0
		low, high = np.where(inside, m, low), np.where(inside, high, m)
	return p + way * high[:, None]


def openings(c):
	o = LAYOUT["openings"]
	# the cowling's back, round the exhaust: seen from dead astern
	half = np.array(o["back"], float)
	outline = np.vstack([half, (half * (-1, 1))[::-1][1:]])
	c.region(np.column_stack([np.full(len(outline), 4860.0), outline]), (1, 0, 0), part="gone", reach=260)
	# the air intake in its front face
	edge, facing = intake_outline()
	c.region(edge, facing, part="gone", reach=120)
	# round the rotor's mast, and the screen behind it
	oval = np.array(o["oval"], float)
	whole = np.vstack([oval, (oval * (1, -1))[::-1][:-1]])
	c.region(softened(top_line(whole), 30), (0, 0, 1), part="gone", reach=120)
	s = o["screen"]
	frame = top_line([(s["fore"], -s["half"]), (s["aft"], -s["half"]), (s["aft"], s["half"]), (s["fore"], s["half"])])
	strip, core = c.band(softened(frame, 20), (0, 0, 1), inner=9, outer=0, paint="seam", reach=120)
	c.mark(core, paint="screen")
	v = o["vent"]
	nose = [on_skin(x, y=y) for x, y in ((v["aft"], v["half"]), (v["aft"], -v["half"]), (v["fore"], -v["half"] * 0.94), (v["fore"], v["half"] * 0.94))]
	c.region(softened(nose, 16), normal_at(on_skin((v["fore"] + v["aft"]) / 2, y=0)), part="gone", reach=80)
	for name in ("vent_right", "vent_left"):
		c.region(OUTLINES[name], paint="gap")
	rear = LAYOUT["rear"]
	slit = np.array(rear["slit"], float)
	bulge = np.cross(unit(slit[2] - slit[0]), (0, 1, 0)) * 11
	lens = np.vstack([slit[:1], (slit[0] + slit[1]) / 2 + bulge, slit[1:2] + bulge * 1.2, (slit[1] + slit[2]) / 2 + bulge, slit[2:], (slit[1] + slit[2]) / 2 - bulge, slit[1:2] - bulge * 1.2, (slit[0] + slit[1]) / 2 - bulge])
	for side in SIDES.values():
		c.region(softened(np.array(rear["scoop"], float) * (1, side, 1), 8), paint="gap")
		c.region(lens * (1, side, 1), (0, side, 0), paint="gap", reach=120)


def doors(c):
	# Each door's skin becomes a part of its own, a dark gap round it
	gap = LAYOUT["doors"]["gap"] / 2
	for name in DOORS:
		strip, core = c.band(OUTLINES[name], inner=gap, outer=gap, part="gone")
		c.mark(core, part=name)


def cowling_foot(count):
	# The edge of the front cowling's foot flange on the roof, even about the middle
	line = np.array(LAYOUT["rear"]["foot"], float)
	half = line[line[:, 1] > 60]
	front = np.array([[line[np.abs(line[:, 1]) < 60][:, 0].min(), 0, line[:, 2].max()]])
	return curve(np.vstack([half, front, half[::-1] * (1, -1, 1)]), count)


def panes(c):
	# The part of each front door's window that slides, cut from the rest along
	# its frame and the bar it is pushed by
	l = LAYOUT["sliders"]["front"]
	(_, a, b, _) = l["frame"]
	for name, side in SIDES.items():
		top, foot = l["grips"][name]
		c.region(np.array([on_skin(x, z=z) * (1, side, 1) for x, z in (a, top, foot, b)]), (0, side, 0), part=f"window_front_{name}", reach=150)


def sliding(c, name, side):
	# That pane as a part of its own on its door. Its rails bow with the skin, so
	# it goes aft on an arc about an upright axis far inboard, fitted to end just
	# inside the pane behind it
	l = LAYOUT["sliders"]["front"]
	(_, a, b, _) = l["frame"]
	top, foot = l["grips"][name]
	travel = (top[0] - a[0] + foot[0] - b[0]) / 2 * l["travel"]
	z = (top[1] + foot[1]) / 2
	x = np.linspace((a[0] + b[0]) / 2, (top[0] + foot[0]) / 2, 9)
	at_rest = np.array([on_skin(q, z=z)[1] for q in x])
	wanted = np.array([on_skin(q + travel, z=z)[1] for q in x]) - l["inside"]
	turn, out = np.polyfit(x - x.mean(), wanted - at_rest, 1)
	middle, move = np.array((x.mean(), at_rest.mean())), np.array((travel, out))
	spin = np.array([[math.cos(turn), -math.sin(turn)], [math.sin(turn), math.cos(turn)]])
	centre = middle + np.linalg.solve(np.eye(2) - spin, move)
	hinge = np.array((centre[0], side * centre[1], z))
	node(f"window_front_{name}", merge(c.taken(f"window_front_{name}"), painted(bar(rounded_path([top, foot], 1), side, l["grip"], 8, 4), "black")), "glass", parent=f"door_front_{name}", hinge=hinge, recalculate=False)
	joint(f"window_front_{name}", (0, 0, 1), np.array((middle[0], side * middle[1], z)) - hinge, (1, 0, 0), f"window.front.{name}", [[0, 0], [1, round(abs(float(turn)), 5)]])


def seams(c):
	s = LAYOUT["seams"]
	for station, low, high in s["rings"]:
		c.ring_seam(station, low, high)
	h = s["hinge"]
	for side in SIDES.values():
		line = np.array([on_skin(x, z=h["height"]) for x in np.linspace(h["fore"], h["aft"], 12)]) * (1, side, 1)
		c.seam(line)
		for name, half, paint in (("ring_front", 1.5, "seam"), ("cowl_edge", 3.5, "gap"), ("cowl_diagonal", 1.5, "seam"), ("fairing_edge", 1.5, "seam"), ("panel_line", 1.8, "gap"), ("boom_ring", 2.0, "seam")):
			c.seam(curve(LAYOUT["rear"][name], 40) * (1, side, 1), half=half, paint=paint)
		c.seam(curve(LAYOUT["rear"]["plate"], 40) * (1, side, 1), half=1.2)
	# the cowling's foot, taken as even about the middle
	c.seam(cowling_foot(90), (-0.1, 0, 1))
	# the cowling's top panels part along the middle
	c.seam(curve(np.array(LAYOUT["rear"]["top_seam"], float) * (1, 0, 1), 12), (0, 0, 1))
	slots = LAYOUT["slots"]
	for x, z in slots["at"]:
		p = on_skin(x, z=z)
		down = unit(np.cross(normal_at(p), (1, 0, 0)))
		down = down if down[2] < 0 else -down
		for side in SIDES.values():
			a, b = (p + down * d * slots["length"] / 2 for d in (-1, 1))
			w = np.array((slots["width"] / 2, 0, 0))
			c.region(np.array([a - w, a + w, b + w - (14, 0, 0), b - w - (14, 0, 0)]) * (1, side, 1), paint="rubber")


def glyphs(text, bold=0.0):
	# A line of text's outlines, each a closed flat loop, one unit the height of a capital
	curve_data = bpy.data.curves.new("text", "FONT")
	curve_data.body = text
	curve_data.fill_mode = "NONE"
	curve_data.offset = bold
	curve_data.resolution_u = 6
	made = bpy.data.objects.new("text", curve_data)
	bpy.context.scene.collection.objects.link(made)
	bpy.context.view_layer.update()
	mesh = made.to_mesh()
	near = {}
	for e in mesh.edges:
		a, b = e.vertices
		near.setdefault(a, []).append(b)
		near.setdefault(b, []).append(a)
	points = np.array([v.co[:2] for v in mesh.vertices])
	loops, seen = [], set()
	for start in range(len(points)):
		if start in seen or start not in near:
			continue
		loop, before, now = [start], None, start
		while True:
			seen.add(now)
			after = [k for k in near[now] if k != before]
			if not after or after[0] == start or after[0] in seen:
				break
			before, now = now, after[0]
			loop.append(now)
		loops.append(points[loop])
	made.to_mesh_clear()
	bpy.data.objects.remove(made)
	low, high = points.min(0), points.max(0)
	return [(p - low) / (high[1] - low[1]) for p in loops], (high[0] - low[0]) / (high[1] - low[1])


def write(c, text, middle, height, along_to, facing, paint, bold=0.0, reach=200, span=None):
	# Cuts lettering into the skin: `middle` its centre, reading toward `along_to`,
	# drawn in or out to `span` where it is given
	loops, wide = glyphs(text, bold)
	if span:
		loops, wide = [p * (span / height / wide, 1) for p in loops], span / height
	flat = cut.Flat([middle, np.asarray(middle, float) + (1, 0, 0), np.asarray(middle, float) + (0, 0, 1)], facing)
	run = unit(flat.lay(np.asarray(middle, float) + along_to) - flat.lay(middle))
	up = np.array([-run[1], run[0]])
	# text reads left to right with its up on the left hand of its run, seen from outside
	base_point = flat.lay(middle)
	faces = None
	laid = [base_point + ((p[:, :1] - wide / 2) * run + (p[:, 1:] - 0.5) * up) * height for p in loops]
	box_ = np.vstack(laid)
	faces = c.near(flat, box_, reach)
	for p in laid:
		faces = c.cut(flat, p, reach, faces)
	held = np.zeros(len(faces), bool)
	middles = flat.lay([f.calc_center_median() for f in faces])
	for p in laid:
		held ^= cut.inside(p, middles)
	c.mark([f for f, h in zip(faces, held) if h], paint=paint)


def lettering(c):
	l = LAYOUT["lettering"]
	for side in SIDES.values():
		# to starboard the nose is on the right
		along_to = (-1, 0, 0) if side > 0 else (1, 0, 0)
		p = on_skin(4135, z=2495) * (1, side, 1)
		write(c, l["badge"], p, 48, along_to, (0, side, 0), "silver", 0.03)
		# the arrow that warns of the tail rotor
		d = l["danger"]
		z = d["height"]
		arrow = [(d["fore"], -d["half"]), (d["neck"], -d["half"]), (d["neck"], -d["head"]), (d["aft"], 0), (d["neck"], d["head"]), (d["neck"], d["half"]), (d["fore"], d["half"])]
		c.region(np.array([on_skin(x, z=z + h) * (1, side, 1) for x, h in arrow]), (0, side, 0), paint="danger", reach=120)
		p = on_skin(d["middle"], z=z) * (1, side, 1)
		write(c, d["text"], p, d["letters"], along_to, (0, side, 0), "white", 0.02, reach=120, span=d["span"])


# --- the airframe -----------------------------------------------------------


# how far aft the skin has an inner side: past all an open hold lets one see
LINED = 6000


def bar(path, side, wide, out, deep):
	# A flat bar along a path of (x, z) on the skin, `out` proud of it and
	# `deep` into it
	points = np.array([on_skin(x, z=z) * (1, side, 1) for x, z in path])
	way = np.gradient(points, axis=0)
	rings = []
	for p, d in zip(points, way):
		n = normal_at(p)
		w = unit(np.cross(n, d)) * wide / 2
		b = min(wide / 5, 4)
		rings.append([p + w - n * deep, p + w + n * (out - b), p + w * (1 - 2 * b / wide) + n * out, p - w * (1 - 2 * b / wide) + n * out, p - w + n * (out - b), p - w - n * deep])
	return outward(loft(rings))


def rounded_path(corners, radius, step=60.0):
	# A line of (x, z) with its corners rounded, no point further than `step`
	# from the next
	corners = [np.array(p, float) for p in corners]
	points = [corners[0]]
	for a, b, c in zip(corners, corners[1:], corners[2:]):
		u, v = unit(a - b), unit(c - b)
		reach = radius / math.tan(math.acos(np.clip(u @ v, -1, 1)) / 2)
		points += [(1 - t) ** 2 * (b + u * reach) + 2 * t * (1 - t) * b + t * t * (b + v * reach) for t in np.linspace(0, 1, 7)]
	points.append(corners[-1])
	out = [points[0]]
	for a, b in zip(points, points[1:]):
		n = max(1, math.ceil(np.linalg.norm(b - a) / step))
		out += [a + (b - a) * k / n for k in range(1, n + 1)]
	return np.array(out)


def slider(side, l, window):
	# A pane that slides within a window: its frame, open at the back where it
	# runs to the window's edge, the bar it is pushed by, its screws
	edge = np.asarray(OUTLINES[window])[:, [0, 2]]
	path = rounded_path(l["frame"], l["radius"])
	path = path[cut.inside(cut.grown(edge, 4), path)]
	out = [painted(bar(path, side, l["wide"], 7, 9), "black")]
	if "bar" in l:
		out.append(painted(bar(rounded_path(l["bar"], 1), side, l["grip"], 9, 5), "black"))
	for x, z in l["screws"]:
		p = on_skin(x, z=z) * (1, side, 1)
		out.append(painted(outward(turned([(4, -2), (4, 1), (2.6, 2.2), (0, 2.4)], p + normal_at(p) * l["proud"], normal_at(p), 8)), "metal"))
	return merge(*out)


def carried(name, side):
	# What a door carries besides its own skin: levers, locks, sliding panes
	out = []
	edge = np.asarray(OUTLINES[name])[:, [0, 2]]
	for h in LAYOUT["hardware"]["levers"]:
		if SIDES[h["side"]] == side and cut.inside(edge, np.array([h["tip"]], float))[0]:
			out.append(lever(h, side))
	if name.startswith("door_front"):
		out.append(slider(side, LAYOUT["sliders"]["front"], name.replace("door", "window")))
	if name == "door_slide_left":
		out.append(slider(side, LAYOUT["sliders"]["rear"], "window_slide_left"))
	return out


def hinge_line(p, side):
	# A top-hinged door's axis: the straight line that follows its top edge and
	# that no part of the edge stands above or outside of. The edge bows, and
	# about a chord of it the middle would swing into the body.
	edge = []
	for x in np.arange(p[:, 0].min() + 15, p[:, 0].max(), 20):
		band = p[np.abs(p[:, 0] - x) < 12]
		if len(band):
			edge.append(band[band[:, 2].argmax()])
	edge = np.array(edge)
	edge = edge[edge[:, 2] > edge[:, 2].max() - 60]
	ends = np.array([edge[:, 0].min(), edge[:, 0].max()])
	line = [ends]
	for k, out in ((1, side), (2, 1)):
		slope = np.polyfit(edge[:, 0], edge[:, k], 1)
		line.append(np.polyval(slope, ends) + out * (out * (edge[:, k] - np.polyval(slope, edge[:, 0]))).max())
	return np.stack(line, 1)


def edged(outline, by, spacing=14.0):
	# An outline on the skin moved out by `by` along it (in if negative), evenly spaced: its places, the way the skin faces
	# there, and the way out from what it holds
	flat = cut.Flat(outline)
	q = cut.grown(flat.lay(outline), by)
	q = np.vstack([q, q[:1]])
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
	at_ = np.linspace(0, run[-1], max(int(run[-1] / spacing), 24), endpoint=False)
	p = settled(flat.lift(np.stack([np.interp(at_, run, q[:, k]) for k in range(2)], 1)), flat.n, 500.0)
	n = normals_at(p)
	way = np.roll(p, -1, 0) - np.roll(p, 1, 0)
	out = np.cross(way, n)
	out /= np.linalg.norm(out, axis=1)[:, None]
	middle = p.mean(0)
	return p, n, out if ((p - middle) * out).sum() > 0 else -out


def beading(outline, by, depth, section):
	# A rubber strip round an opening on its inner side: `section` its outline, out from the edge and deeper in
	p, n, out = edged(outline, by)
	rings = [[q + o * u - m * (depth + v) for u, v in section] for q, m, o in zip(p, n, out)]
	return painted(outward(loft([np.array(r) for r in (*rings, rings[0])], caps=(False, False))), "rubber")


def bead(outline, depth):
	# The black beading over the trim's edge round a window
	s = LAYOUT["trim"]
	return beading(outline, -LAYOUT["windows"]["seal"], depth, [(-s["lip"], -3), (-s["lip"], 1), (0, s["proud"]), (s["bead"] * 0.6, s["proud"]), (s["bead"], 1), (s["bead"], -3)])


def seal(name):
	# The door frame's rubber seal, which the shut door rests on: it closes the gap round it
	s, d = LAYOUT["trim"], LAYOUT["doors"]
	low = d["thick"] + s["clear"] - d["flange"]
	return beading(OUTLINES[name], d["gap"] / 2, d["flange"], [(-s["seal"], low), (-s["seal"] - 3, low + 3), (-s["seal"], low + 8), (-4, 5), (8, 5), (10, 2), (10, -3), (0, -3), (0, low)])


PANES = {"door_front_right": ("window_front_right", "window_lower_right"), "door_rear_right": ("window_rear_right",), "door_front_left": ("window_front_left", "window_lower_left"), "door_slide_left": ("window_slide_left",)}


def beneath(p):
	# What the airframe's inner side wears: its lining, but black beside the windscreen's post, as the panes' borders are
	post = LAYOUT["windscreen"]["inside"]
	return "rubber" if p[2] > 1500 and post["ends"][0] < p[0] < post["ends"][1] and abs(p[1]) < post["beside"] else "lining"


def flange(points):
	# How deep the airframe's lining lies under its skin at places on it: but for the windscreen's post, whose inner side is
	# a shape of its own, and the panes' borders beside it
	w, deep = LAYOUT["windscreen"]["inside"], LAYOUT["doors"]["flange"]
	p = np.asarray(points, float)
	a, b = w["ends"]
	along = np.clip(np.minimum(p[:, 0] - a, b - p[:, 0]) / 30, 0, 1)
	on = (np.abs(p[:, 1]) < w["beside"]) & (p[:, 2] > 1500)
	return np.where(on, deep + (w["shell"] - deep) * along, deep)


def post_inside():
	# The windscreen post's inner side: the panes' black seals against it, its two walls standing in from them, a bevel up
	# each, and the dark face between that the cards lie on
	w = LAYOUT["windscreen"]["inside"]
	a, b = w["ends"]
	top, foot = w["face"]
	out = []
	xs = np.r_[np.linspace(a, b - 34, 26), b]
	places = [on_skin(x, y=0) for x in xs]
	ways = [normal_at(p) for p in places]
	def swept(section, finishes):
		rings = []
		for x, p, n in zip(xs, places, ways):
			half = foot + (top - foot) * np.clip((x - w["cards"][0]) / (w["cards"][1] - w["cards"][0]), 0, 1)
			sink = w["sink"] * (x == xs[-1])      # its upper end goes in behind the roof's lining
			rings.append([p + np.array((0, y + s * (half - top if in_ else 0), 0)) - n * max(d - sink, min(d, w["shell"])) for y, d, s, in_ in section])
		v, f, _ = (*loft(rings), None)[:3]
		count = len(section)
		inside_out = outward((v, f))
		names = [finishes[i % count] if i < count * (len(xs) - 1) else finishes[0] for i in range(len(f))]
		return inside_out[0], inside_out[1], names
	half = [(y, d, 1, y <= top + 0.1) for y, d in w["section"]]
	ring = [(-y, d, -1, in_) for y, d, _, in_ in half] + half[::-1]
	k = len(half)
	out.append(swept(ring, ["post"] * (k - 1) + ["spine"] + ["post"] * k))
	for s in (-1, 1):
		out.append(swept([(s * y, d, s, False) for y, d in w["seal"]], ["rubber"] * len(w["seal"])))
	return merge(*out)


def airframe(c):
	inside = "lining"
	shell = cut.thickened(c.taken(), flange, beneath, chosen=lambda p: p[0] < LINED, facing=normals_at)
	node("airframe", merge(shell, post_inside(), *(seal(name) for name in PANES), *(bead(OUTLINES[f"chin_{side}"], LAYOUT["doors"]["flange"]) for side in SIDES)), recalculate=False)
	add_joint = {
		"door_front_right": ("door.front.right", 1, "front"), "door_front_left": ("door.front.left", -1, "front"),
		"door_rear_right": ("door.rear.right", 1, "back"), "door_slide_left": ("door.rear.left", -1, "slide"),
		"hold_right": ("door.hold.right", 1, "top"), "hold_left": ("door.hold.left", -1, "top"), "hold_rear_left": ("door.hold.rear", -1, "top")}
	names = {"door_slide_left": "door_rear_left", "hold_right": "door_hold_right", "hold_left": "door_hold_left", "hold_rear_left": "door_hold_rear"}
	for name in DOORS:
		drive, side, how = add_joint[name]
		mesh = cut.thickened(c.taken(name), LAYOUT["doors"]["thick"], inside, facing=normals_at)
		p = np.array(mesh[0])
		mesh = merge(mesh, *carried(name, side), *(bead(OUTLINES[pane], LAYOUT["doors"]["thick"]) for pane in PANES.get(name, ())))
		final = names.get(name, name)
		if how in ("front", "back"):
			# hinged along its front (or back) edge between a quarter and three
			# quarters of its height
			z = np.linspace(p[:, 2].min(), p[:, 2].max(), 41)
			edge = []
			for a, b in ((z[8], z[12]), (z[26], z[30])):
				band = p[(p[:, 2] > a) & (p[:, 2] < b)]
				edge.append(band[band[:, 0].argmin() if how == "front" else band[:, 0].argmax()])
			low, high = edge
			if how == "front":
				high, low = (on_skin(x, z=z) * (1, side, 1) for x, z in LAYOUT["hardware"]["hinges"]["at"])
			hinge = (low + high) / 2
			node(final, mesh, hinge=hinge, recalculate=False)
			if how == "front":
				sliding(c, "right" if side > 0 else "left", side)
			joint(final, high - low, (1 if how == "front" else -1, 0, 0), (0, side, 0), drive, [[0, 0], [1, round(math.radians(82), 4)]])
		elif how == "top":
			fore, aft = hinge_line(p, side)
			node(final, mesh, hinge=(fore + aft) / 2, recalculate=False)
			joint(final, aft - fore, (0, 0, -1), (0, side, 0), drive, [[0, 0], [1, round(math.radians(100), 4)]])
		else:
			out = final + "_out"
			node(out, hinge=p.mean(0))
			node(final, mesh, parent=out, hinge=p.mean(0), recalculate=False)
			joint(out, (0, side, 0), None, (0, side, 0), drive, [[0, 0], [0.15, 0.085], [1, 0.085]], "slide")
			joint(final, (1, 0, 0), None, (1, 0, 0), drive, [[0, 0], [0.15, 0], [1, 0.98]], "slide")


def roomed():
	# What shows through the openings: dark walls behind the intake, the
	# rotor's opening and the exhaust, so that no sight line meets the inside
	# of the skin
	o = LAYOUT["openings"]
	edge, facing = intake_outline()
	edge = settled(edge, facing)
	middle = edge.mean(0)
	duct = []
	for deep, aft, size in ((20, 0, 1.0), (45, 30, 0.99), (60, 120, 0.95), (60, 260, 0.9)):
		duct.append(middle + (edge - middle) * size - facing * deep + (aft, 0, 0))
	# light walls, dark at the end, where it turns down to the engine, and dark outside, where the rotor's opening looks
	# down on it: one closed shell, 3 mm thick, its end 25, since the engine's end is not flat and its two sides would cross
	round_ = [(ring - ring.mean(0)) / np.linalg.norm(ring - ring.mean(0), axis=1)[:, None] * 3 for ring in duct]
	outside = [ring + by + (25 * (k == 3), 0, 0) for k, (ring, by) in enumerate(zip(duct, round_))]
	v, f = outward(loft([*outside[::-1], *duct]))
	out = [(v, f, ["gap"] * (4 * len(edge)) + ["paint"] * (3 * len(edge)) + ["gap"] * 2)]
	# the slots in its floor, by the wall on the far side of the photo and the near
	floor = [ring[np.abs(ring[:, 2] - ring[:, 2].min()) < 25] for ring in duct]
	for k in range(4):
		for s in (1, -1):
			x = duct[1][:, 0][np.argmin(duct[1][:, 2])] + 40 + k * 52
			z = np.interp(x, [r[:, 0].mean() for r in floor], [r[:, 2].min() for r in floor])
			out.append(painted(box((x, s * LAYOUT["openings"]["intake"]["half"] * 0.68, z + 2), (30, 10, 3)), "gap"))
	low, high = duct[2][:, 2].min(), duct[2][:, 2].max()
	reach = duct[2][:, 1].max()
	for k in range(-3, 4):
		out.append(painted(box((duct[2][:, 0].mean() + 60, k * reach * 0.27, (low + high) / 2), (90, 4, (high - low) * 0.96)), "metal"))
	# the gearbox deck beneath the mast
	out.append(painted(box((3340, 0, 2235), (900, 560, 8)), "gap"))
	for y in (-270, 270):
		out.append(painted(box((3340, y, 2390), (900, 6, 320)), "gap"))
	for x in (2895, 3790):
		out.append(painted(box((x, 0, 2390), (6, 560, 320)), "gap"))
	out.append(painted(turned([(150, 0), (150, 60), (110, 120), (92, 240), (64, 330), (0, 330)], (3400, 0, 2240), (0, 0, 1), 28), "metal"))
	# the wall ahead of the exhaust and the deck under it, both out to the cowling: past a narrower one the holds show
	def slab(ways, middle, thick):
		rings = []
		for x, z in middle:
			wide = max(skin_width(x, z) - 12, 20)
			rings.append([np.array((x, s * wide, z)) + np.array(ways) * thick * t for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
		return painted(outward(loft([np.array(r) for r in rings])), "gap")
	out.append(slab((1, 0, 0), [(4690, z) for z in np.linspace(1850, min(skin_top(4690, 0) - 20, 2490), 12)], 4))
	out.append(slab((0, 0, 1), [(x, 1901 - 0.13 * (x - 4672)) for x in np.linspace(4672, 5080, 12)], 3))
	# behind the nose vent, its bars
	v = o["vent"]
	middle = on_skin((v["fore"] + v["aft"]) / 2, y=0)
	n = normal_at(middle)
	along_y = np.array((0, 1.0, 0))
	down = np.cross(along_y, n)
	out.append(painted(box(middle - n * 46, (2 * v["half"] + 30, 150, 4), (along_y, down, n)), "gap"))
	for k in range(-6, 7):
		out.append(painted(box(middle - n * 12 + along_y * k * 12, (3, 78, 16), (along_y, down, n)), "rubber"))
	return merge(*out)


def post_rib():
	# The deflector strip up the windscreen's middle post, over its rib
	r = LAYOUT["cutters"]["rib"]
	foot, top = OUTLINES["windscreen_foot"], OUTLINES["windscreen_top"]
	xs = np.linspace(foot[:, 0].min() + 4, LAYOUT["cutters"]["upper"]["foot"]["fore"] + 20, 22)      # to the wire cutter's foot
	rings = []
	for x in xs:
		p = on_skin(x, y=0)
		n = normal_at(p)
		w, h = r["width"] / 2, r["height"]
		rings.append([p + np.array((0, y, 0)) + n * z for y, z in ((-w, -3), (-w * 0.8, h * 0.55), (-w * 0.35, h), (w * 0.35, h), (w * 0.8, h * 0.55), (w, -3))])
	return loft(rings)


def cutters():
	# The wire strike kit's two: a blade bolted between the two plates of a bracket, whose slot, open forward, ends in a
	# hole; the bracket's foot on the skin; and the upper one's two stays, down to the roof
	out = []
	for name, sign in (("upper", 1), ("lower", -1)):
		c = LAYOUT["cutters"][name]
		crown = lambda x: SKIN.ring(x, np.array([sign * np.pi / 2]))[0]
		flat = ((1, 0, 0), (0, 0, 1), (0, -1, 0))
		solid = lambda outline, thick: outward(prism(outline, thick, frame=flat))
		out.append(solid(c["blade"], c["thick"]))
		(x0, z0), (x1, z1) = c["edge"][0], c["edge"][1]
		ahead = unit((z0 - z1, 0, x1 - x0)) * np.sign(z1 - z0)      # the ground edge stands a millimetre ahead of the blade
		out.append(painted(solid([(x + ahead[0], z + ahead[2]) for x, z in c["edge"]], c["thick"] * 0.5), "metal"))
		b, f = c["bracket"], c["foot"]
		slot = b["slot"]
		ends = [(x, crown(x)[2] + sign * z) for x, z in (slot[0], slot[-1])]      # its outline runs back inside the foot, a millimetre over the skin
		under = [(x, crown(x)[2] + sign) for x in np.linspace(slot[-1][0], slot[0][0], 9)[1:-1]]
		out.append(solid([ends[0], *slot[1:-1], ends[1], *under], b["wide"]))
		rings = []
		for x in np.linspace(f["fore"], f["aft"], 24):
			p, w = crown(x), f["half"] * min(1, 0.3 + 0.7 * (x - f["fore"]) / f["point"])
			n, k = normal_at(p), b["wide"] / 2
			section = [(-w, -3), (-w, 3.4), (-min(w, k + 9), 5), (-min(w, k) * 0.99, 13 if w > k + 9 else 5.4)]
			rings.append([p + np.array((0, y, 0)) + n * h for y, h in section + [(-y, h) for y, h in section[::-1]]])
		out.append(outward(loft(rings)))
		for s in (-1, 1):
			for x, z in c["bolts"]:
				out.append(turned([(6, -1), (6, 3.6), (4.4, 5), (0, 5)], (x, s * b["wide"] / 2, z), (0, s, 0), 8))
			for x in c["screws"]:
				p = crown(x) + np.array((0, s * (f["half"] - 7), 0))
				n = normal_at(crown(x))
				out.append(turned([(5.4, 1), (5.4, 4.6), (3.8, 5.8), (0, 5.8)], p, n, 8))
			if "stays" in c:
				y = c["stays"]
				head, foot = np.array((y["head"][0], s * (b["wide"] / 2 + 13), y["head"][1])), on_skin(y["foot"][0], y=s * y["foot"][1])
				n = normal_at(foot)
				tip = foot + n * 17
				way = unit(tip - head)
				out.append(rod(head + way * 14, tip - way * 10, y["radius"], sides=12))
				out.append(rod(head - way * 9, head + way * 22, 5, sides=8))      # its flattened ends
				out.append(rod(tip - way * 20, tip + way * 9, 5, sides=8))
				out.append(rod((head[0], s * b["wide"] / 2 - s, head[2]), head + np.array((0, s * 9, 0)), 6.5, sides=10))
				out.append(box(foot + n * 1.5, (62, 34, 5), (unit(np.cross((0, 1.0, 0), n)), unit(np.cross(n, np.cross((0, 1.0, 0), n))), n)))
				out.append(outward(prism([(-13, 0), (13, 0), (8, 24), (-8, 24)], 9, foot, (unit(way - n * (way @ n)), n, np.cross(unit(way - n * (way @ n)), n)))))
	return merge(*out)


def deflectors():
	# The three small fins at the windscreen's foot, each on its plate
	c = LAYOUT["cutters"]
	out = []
	for (a, b) in c["deflectors"]:
		p, q = on_skin(a[0], y=a[1]), on_skin(b[0], y=b[1])
		n = normal_at((p + q) / 2)
		side = unit(np.cross(q - p, n))
		tip = p + (q - p) * 0.12 + n * c["deflector_height"]
		out.append(loft([[v + side * d for v in (p - n * 4, q - n * 4, q + n * 3, tip)] for d in (-2.5, 2.5)]))
		out.append(loft([[v + n * d for v in (p + side * 34, p - side * 34, q - side * 12, q + side * 12)] for d in (-3, 2.5)]))
	return merge(*out)


def rear(s, hinge):
	# The rear body's fittings on one side: the cowlings' latches, the scoop's
	# lip, the cup, the holds' hinges, the gutter over the doors, the rail
	r = LAYOUT["rear"]
	out = []

	def put(point):
		p = settled([np.array(point, float)], normal_at(np.array(point, float)), 60)[0] * (1, s, 1)
		return p, normal_at(p)

	for k, (top, foot) in enumerate(r["latches"]):
		(a, n), (b, _) = put(top), put(foot)
		d = b - a
		strap = [a - d * 0.04 + n, a + d * 0.12 + n * 13, a + d * 0.5 + n * 15, a + d * 0.85 + n * 9, b + n]
		out.append(painted(tube(curve(strap, 14), [10, 14, 16, 17, 17, 17, 17, 17, 17, 16, 16, 15, 14, 12], 12, flat=0.42, up=n), "black"))
		if k in (0, 2):
			out.append(painted(turned([(8, 0), (8, 3), (0, 4)], a + d * 0.1 + n * 17, n, 10), "danger"))
	(a, n), (b, _) = put(r["lip"][0]), put(r["lip"][1])
	d = unit(b - a)
	out.append(box((a + b) / 2 + n * 9, (np.linalg.norm(b - a), 6, 26), (d, np.cross(n, d), n), bevel=2))
	p, n = put(r["cup"])
	way = unit(np.array((0.1, s, 0.0)))
	out.append(turned([(37, -30), (37, 48), (34, 48), (34, 4)], p, way, 28, caps=(False, False)))
	out.append(painted(turned([(34.5, 6), (0, 6)], p, way, 28, caps=(False, False)), "screen"))
	p, n = put(r["hole"])
	out.append(painted(turned([(14, -1), (14, 1.2), (0, 1.2)], p, n, 18), "gap"))
	p, n = put(r["port"])
	out.append(painted(box(p + n, (20, 15, 3), (unit(np.cross((0, 0, 1), n)), unit(np.cross(n, np.cross((0, 0, 1), n))), n)), "gap"))
	(a, _), (b, _) = put(r["hinges"][0]), put(r["hinges"][1])
	way = unit(b - a)
	for point in r["hinges"]:
		p, n = put(point)
		d = unit(way - n * (way @ n))
		out.append(painted(rod(p + n * 4 - d * 24, p + n * 4 + d * 24, 6, sides=12), "metal"))
		out.append(box(p + n * 1.5 - np.array((0, 0, 32)), (24, 4, 58), (d, n, unit(np.cross(d, n))), bevel=1))
	# the stabiliser's root: the blister at its front, and the dark joint round
	# its section where it leaves the boom
	a, middle, b = (put(q) for q in r["blister"])
	out.append(tube(curve([a[0], middle[0], b[0]], 9), [2, 9, 15, 18, 19, 18, 15, 9, 2], 14, flat=0.55, up=middle[1]))
	joint_line = []
	for q in parts.root_section(LAYOUT["stabiliser"], 26):
		p = on_skin(q[0], z=q[2])
		joint_line.append((p + normal_at(p) * 3) * (1, s, 1))
	out.append(painted(tube(joint_line + joint_line[:1], 5, 8), "rubber"))
	line = settled(curve(r["gutter"], 40), np.array((0, 0.7, 0.7)), 60) * (1, s, 1)
	rings = []
	for q, e in zip(line, np.gradient(line, axis=0)):
		n = normal_at(q)
		up = unit(np.cross(n, e))
		up = up if up[2] > 0 else -up
		rings.append([q - n * 3 + up * 7, q + n * 5 + up * 6, q + n * 9 + up * 1, q + n * 9 - up * 5, q + n * 6 - up * 7, q - n * 3 - up * 7])
	out.append(loft(rings))
	if s > 0:
		(a, m), (b, n) = put(r["rail_feet"][0]), put(r["rail_feet"][1])
		c, d = np.array(r["rail_aft"], float), np.array(r["rail_fore"], float)
		out.append(tube(curve([a, a * 0.45 + c * 0.55, c * 0.93 + d * 0.07 + (0, 6, 0), (c + d) / 2 + (0, 10, 0), d * 0.93 + c * 0.07 + (0, 6, 0), b * 0.45 + d * 0.55, b], 34), 8, 10))
		out += [turned([(26, -3), (26, 3), (15, 8), (12, 24), (8, 26)], a, unit(c - a), 16), turned([(26, -3), (26, 3), (15, 8), (12, 24), (8, 26)], b, unit(d - b), 16)]
	return merge(*out)


def lever(h, side):
	# A door's handle and its lock
	pivot, elbow, tip, p = (on_skin(h[k][0], z=h[k][1]) * (1, side, 1) for k in ("pivot", "elbow", "tip", "lock"))
	n = normal_at(pivot)
	return merge(
		painted(outward(turned([(13, -2), (13, 12), (10, 16), (0, 16)], pivot, n, 14)), "black"),
		painted(outward(tube(curve([pivot + n * 13, elbow + n * 17, elbow * 0.6 + tip * 0.4 + n * 18, tip + n * 15], 14), [8, 9, 10, 10, 10, 10, 10, 10, 10, 10, 10, 9, 8, 6], 10, flat=0.55, up=n)), "black"),
		painted(outward(turned([(8, -1), (8, 1.5), (0, 1.5)], p, normal_at(p), 12)), "gap"))


def hardware():
	# What the doors and panes are held by: hinges, screws
	l = LAYOUT["hardware"]
	out = []

	def placed(x, z, side):
		p = on_skin(x, z=z) * (1, side, 1)
		return p, normal_at(p)

	for s in SIDES.values():
		points = [placed(x, z, s) for x, z in l["hinges"]["at"]]
		way = unit(points[-1][0] - points[0][0])
		half = l["hinges"]["length"] / 2
		for p, n in points:
			d = unit(way - n * (way @ n))
			across_ = np.cross(n, d)
			out.append(painted(box(p + n * 1.5, (2 * half, 2 * l["hinges"]["leaf"], 4), (d, across_, n)), "paint"))
			for a, b in ((-half, -half * 0.36), (-half * 0.3, half * 0.3), (half * 0.36, half)):
				out.append(painted(rod(p + n * 5 + d * a, p + n * 5 + d * b, l["hinges"]["radius"], sides=12), "paint"))
		# the screws round the windscreen's edge, all but its middle post
		pane = windscreen_outline("right" if s > 0 else "left")
		closed = np.vstack([pane, pane[:1]])
		run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))]
		count = round(run[-1] / l["screws"]["pitch"])
		middle = pane.mean(0)
		for t in (np.arange(count) + 0.5) * run[-1] / count:
			p, q = (np.array([np.interp(t + d, run, closed[:, k]) for k in range(3)]) for d in (0, 4))
			if abs(p[1]) < LAYOUT["windscreen"]["post"] / 2 + 6:
				continue
			n = normal_at(p)
			inward = unit(np.cross(n, q - p))
			inward = inward if inward @ (middle - p) > 0 else -inward
			p = p + inward * LAYOUT["windscreen"]["border"] / 2
			p = settled([p], n, 20)[0]
			out.append(painted(turned([(5.2, -1), (5.2, 1.2), (3.6, 2.6), (0, 3)], p, n, 8), "metal"))
		# and those down the post's strip, in its paint
		foot, top = OUTLINES["windscreen_foot"][:, 0].min(), OUTLINES["windscreen_top"][:, 0].min()
		pitch = LAYOUT["windscreen"]["screws"]
		for x in np.arange(foot + 60, top - 20, pitch["pitch"] * 0.88):
			p = on_skin(x, y=s * pitch["across"])
			out.append(painted(turned([(5.2, -1), (5.2, 1.2), (3.6, 2.6), (0, 3)], p, normal_at(p), 8), "paint"))
		for x, z in l["heads"]["at"]:
			p, n = placed(x, z, s)
			out.append(painted(turned([(6.5, -1), (6.5, 1.2), (4.5, 2.6), (0, 3)], p, n, 10), "paint"))
		out.append(rear(s, l["hinges"]))
		for x, z in l["bolts"]["at"]:
			p, n = placed(x, z, s)
			out.append(painted(turned([(6.5, -1), (6.5, 1.5), (0, 1.5)], p, n, 10), "gap"))
	return merge(*out)


def roof():
	# What stands on the roof and the front cowling: its foot flange's lip and
	# screws, the fasteners along its joints, the roof panel's raised ribs, the
	# slots in the intake's floor
	r = LAYOUT["rear"]
	up = np.array((0, 0, 1.0))
	line = settled(cowling_foot(80), up, 60)
	out = [outward(tube([p + normal_at(p) * 0.5 for p in line], 3.5, 8))]
	for x, y, z in r["foot_screws"]:
		if y > 60 or abs(y) < 20:
			for s in ((1, -1) if y > 60 else (0,)):
				p = settled([(x, s * y, z)], up, 60)[0]
				out.append(outward(turned([(7, -1), (7, 1.5), (4.5, 3), (0, 3.4)], p, normal_at(p), 10)))

	def slot(p, n, way, length, wide):
		way = unit(way - n * (way @ n))
		return painted(outward(box(p + n * 0.8, (length, wide, 2.4), (way, np.cross(n, way), n), bevel=0.8)), "gap")

	aft = np.array((LAYOUT["seams"]["rings"][1][0] + 13.0, 0, 0))
	for y in (38, 162):
		for s in (1, -1):
			p = settled([(aft[0], s * y, 2570)], up, 80)[0]
			out.append(slot(p, normal_at(p), np.array((0, 1.0, 0)), 34, 12))
	for x, y, z in r["side_slots"]:
		for s in (1, -1):
			p = settled([(aft[0], s * y, z)], np.array((0, s * 1.0, 0)), 80)[0]
			out.append(slot(p, normal_at(p), up, 26, 14))
	for name, wide, high in (("roof_ribs", 26, 5), ("roof_ribs_b", 30, 5), ("roof_ribs_c", 34, 4)):
		a, b = np.array(r[name], float)
		b[1] = a[1] = (a[1] + b[1]) / 2
		for s in (1, -1):
			ridge = settled(np.linspace(a, b, 13) * (1, s, 1), up, 60)
			swell = np.sin(np.linspace(0.12, math.pi - 0.12, 13)) ** 0.5
			rings = []
			for p, f in zip(ridge, swell):
				n = normal_at(p)
				w = unit(np.cross(n, (1.0, 0, 0)))
				rings.append([p + w * wide / 2 * f * math.cos(q) + n * (high * f * math.sin(q) - 0.6) for q in np.linspace(0, math.pi, 9)] + [p - n * 3])
			out.append(outward(loft(rings)))
	return merge(*out)


def fittings():
	# Everything small that stands on the skin
	out = [post_rib(), deflectors(), cutters()]
	w = dict(LAYOUT["whip_roof"])
	w["foot"] = on_skin(*w["foot"][:1], y=w["foot"][1])
	out.append(parts.whip({**w, "out": normal_at(w["foot"])}))
	w = dict(LAYOUT["whip_boom"])
	under = SKIN.ring(w["foot"][0], np.array([-math.pi / 2]))[0]
	out.append(parts.whip({**w, "foot": under, "out": (0, 0, -1)}))
	out += [hardware(), roof()]
	for x, y in LAYOUT["lights"]["landing"]:
		p = SKIN.ring(x, np.array([-math.pi / 2]))[0]
		out.append(painted(turned([(74, -30), (74, 10), (66, 14)], p, (0, 0, -1), 28), "lamp_body"))
		out.append(painted(turned([(66, 11), (40, 15), (0, 17)], p, (0, 0, -1), 28), "lamp"))
		LIGHTS["landing"] = {"position": exported(at(p - (0, 0, 20))), "node": "fittings", "colour": "white"}
	return merge(*out)


def holds():
	# What shows behind each hold's open door: a tray as deep as the hold, its
	# rim within the thickness of the doorway's edge and a little wider than the
	# door, its wall straight in from there all round. The side doors reach
	# forward past the cabin's rear wall, where only a pan as deep as the
	# cabin's trim lies behind them
	h, lip = LAYOUT["holds"], LAYOUT["doors"]["flange"] - 4
	wall = interior.MEASURED["wall"]["station"]
	folds = (wall + 15, wall + 60)      # where the pan ends and the hold's front wall has reached its depth
	out = []

	def under(q, deep):
		# How far out the shape `deep` inside the skin stands at places (x, z)
		low, high = np.zeros(len(q)), np.full(len(q), 1200.0)
		for _ in range(50):
			m = (low + high) / 2
			within = SKIN.distance(q[:, 0], m, q[:, 1]) < -deep
			low, high = np.where(within, m, low), np.where(within, high, m)
		return low

	for name, side, deep in (("hold_right", 1, h["deep"]), ("hold_left", -1, h["deep"]), ("hold_rear_left", -1, h["rear"])):
		edge, near = (cut.grown(np.asarray(OUTLINES[name])[:, [0, 2]], by) for by in (12, 3))
		edge = np.where(near[:, :1] < wall, near, edge)      # beside the rear door no wider, or it shows round that door's edge
		edge = edge if cut.signed_area(edge) > 0 else edge[::-1]
		loop = []
		for a, b in zip(edge, np.roll(edge, -1, 0)):
			stops = [0, *sorted((x - a[0]) / (b[0] - a[0]) for x in folds if (a[0] - x) * (b[0] - x) < 0), 1]
			for s, t in zip(stops, stops[1:]):
				count = max(1, math.ceil(np.linalg.norm(b - a) * (t - s) / 40))
				loop += [a + (b - a) * (s + (t - s) * k / count) for k in range(count)]
		loop = np.array(loop)
		n = len(loop)
		# its back: the loop, places within it a hand apart, and a line up each fold
		x, z = np.meshgrid([*folds, *np.arange(wall + 160, loop[:, 0].max(), 100), *np.arange(loop[:, 0].min(), wall - 80, 100)], np.arange(loop[:, 1].min(), loop[:, 1].max(), 90))
		inner = np.c_[x.ravel(), z.ravel()]
		inner = inner[cut.inside(cut.grown(edge, -25), inner)]
		places = np.concatenate([loop, inner])
		lines = [(k, (k + 1) % n) for k in range(n)]
		for fold in folds:
			up = [k for k in np.lexsort((places[:, 1], places[:, 0])) if abs(places[k, 0] - fold) < 1e-6]
			lines += list(zip(up, up[1:]))
		laid, _, faces, *_ = delaunay_2d_cdt([Vector(q) for q in places], lines, [], 1, 1e-4)
		if len(laid) != len(places):
			raise ValueError(f"{name}: its back was cut at {len(laid)} places, not {len(places)}")
		back = np.maximum(under(places, 0) - np.interp(places[:, 0], folds, [30, deep]), 60)
		rim = np.maximum(under(loop, lip), back[:n] + 2)
		# with a side to the inside of the fuselage too, 8 mm out, which shows through the exhaust
		wide = np.concatenate([cut.grown(loop, 8), inner])
		sheet = lambda q, y: np.c_[q[:, 0], side * y, q[:, 1]]
		points = np.concatenate([sheet(loop, rim), sheet(places, back), sheet(wide[:n], rim), sheet(wide, back - 8)])
		one, two, three = n, n + len(places), 2 * n + len(places)
		quads = []
		for i, j in lines[:n]:
			quads += [(one + j, one + i, i, j), (j, i, two + i, two + j), (two + j, two + i, three + i, three + j)]
		out.append(painted(outward((points, [*(tuple(one + k for k in f) for f in faces), *quads, *(tuple(three + k for k in f[::-1]) for f in faces)])), "lining"))
		# a low cover over the skids' tube where it crosses under the hold's floor and stands above it
		for t in LAYOUT["cross_tubes"]["tubes"]:
			x, _, z = t["path"][-1]
			low, high, top = x - t["radius"] - 16, loop[:, 0].max(), z + t["radius"] + 6
			beside = loop[(loop[:, 0] > low) & (loop[:, 1] < loop[:, 1].mean())]
			if x > folds[1] and x < high and len(beside) and beside[:, 1].min() < top:
				ends = np.array([(low - 8, top - 40), (low, top), (high, top), (high, top - 40)], float)
				outer = under(ends, lip)
				out.append(painted(outward(loft([sheet(ends, outer), sheet(ends, np.full(4, (under(ends, 0) - deep).min() - 4))])), "lining"))
	return merge(*out)


def skin_width(x, z):
	return on_skin(x, z=z)[1]


def skin_top(x, y):
	return on_skin(x, y=y)[2]


def cabin():
	# What shows of the cabin through the windows (interior.py); the pilot's
	# own seat hides it for the detailed one
	w = interior.MEASURED["wall"]
	out = [interior.floor(skin_width), interior.wall(SKIN.ring(w["station"], np.radians(np.arange(0, 360, 6)), cowling=False), SKIN.centre(w["station"]))]
	roof = []
	for x in np.linspace(1840, w["station"], 8):   # a panel with two sides: Blender turns an open sheet the way it guesses, and turned this one's back to the cabin
		ring = SKIN.ring(x, np.radians(np.arange(40, 141, 5)), cowling=False)
		roof.append(np.concatenate([interior.headlining(ring, LAYOUT["doors"]["flange"] + 1.5), np.asarray(interior.headlining(ring, LAYOUT["doors"]["flange"] + 0.3))[::-1]]))
	out.append(painted(loft(roof), "lining"))
	out += [interior.panel_sheet(), interior.hood(SKIN), interior.housing(), interior.bar(skin_width), interior.console(), interior.screens(), interior.boxes(), interior.roof_panel(), interior.bench()]
	for side in (-1, 1):
		out += [interior.seat(side), interior.stick(side), interior.pedals(side)]
	out += [interior.collective(0), interior.collective(1)]
	return merge(*out)


# --- the rotors -------------------------------------------------------------


def shape_keys(name, keys):
	# Shape keys on a node: name to (a function moving a point in the
	# aircraft's millimetres, its weight at rest)
	made = NODES[name]
	made.shape_key_add(name="Basis", from_mix=False)
	basis = [v.co.copy() for v in made.data.vertices]
	hinge = HINGES[name]
	for key, (move, rest) in keys.items():
		block = made.shape_key_add(name=key, from_mix=False)
		for v, p in zip(block.data, basis):
			q = p + hinge
			point = np.array((ORIGIN[0] - q.x * 1000, ORIGIN[1] - q.y * 1000, ORIGIN[2] + q.z * 1000))
			v.co = at(move(point)) - hinge
		block.value = rest


def main_rotor():
	r = LAYOUT["rotor"]
	lean = math.radians(r["tilt"])
	frame = rotor.Frame(r["hub"], (-math.sin(lean), 0, math.cos(lean)), (1, 0, 0))
	hub, axis = frame.hub, frame.axis
	spin = [[-math.pi, -math.pi], [math.pi, math.pi]]
	node("rotor_main", frame.place(rotor.head(r["head"])), "rotor", hinge=hub)
	JOINTS["rotor_main"] = {"motion": "rotate", "axis": exported(along(-axis)), "drive": "rotor.main", "keys": spin}
	offset = 1000 * 0.205
	colours = ("clip_yellow", "clip_red", "clip_blue")
	bend = np.array(r["droop"], float).T
	# turning faster than the eye follows, the blades give way to the disc they are seen as (paint.py)
	fast = r["fast"]
	node("rotor_main_blades", parent="rotor_main", hinge=hub)
	shown("rotor_main_blades", "rotor.main.speed", [[0, 1], [fast - 0.1, 1], [fast, 0]])
	# how much of its sag a blade keeps: the arm's spring against that and the pull of its turning
	sag = [[v, round(r["hang"]["spring"] / (r["hang"]["spring"] + r["hang"]["inertia"] * v * v), 4)] for v in (0, 1, 2, 3, 4, 5, 6, 8, 10, 13, 17, 24, 42)]
	for k in range(3):
		turn = 2 * math.pi * k / 3
		n = k + 1
		out, back, up = frame.directions(turn)
		pivot = frame.at((offset, 0, 0), turn)
		flap, lag, pitch = (f"rotor_main_blade_{n}_{what}" for what in ("flap", "lag", "pitch"))
		node(flap, parent="rotor_main_blades", hinge=pivot)
		joint(flap, back, out, up, f"rotor.flap.{n}", [[-0.5, -0.5], [0.5, 0.5]])
		node(lag, parent=flap, hinge=pivot)
		joint(lag, up, out, -back, f"rotor.lag.{n}", [[-0.5, -0.5], [0.5, 0.5]])
		clips = [painted(box((x, 0, -65), (9, 2 * np.interp(x, [175, 260, 400, 480], [60, 58, 47, 50]) + 5, 29)), colours[k]) for x in r["clips"]]
		whole = merge(rotor.blade(r["blade"]), rotor.bands(r["blade"], colours[k]), painted(rotor.sleeve(r["sleeve"]), "rotor"), painted(rotor.elastomer(r["elastomer"]), "damper"), painted(rotor.horn(r["horn"]), "rotor"), *clips)
		node(pitch, frame.place(whole, turn), "rotor", parent=lag, hinge=pivot)
		joint(pitch, out, -back, up, f"rotor.pitch.{n}", [[-0.6, -0.6], [0.6, 0.6]])

		def drooped(p, out=out, up=up):
			return p - up * np.interp((p - hub) @ out, bend[0], bend[1])

		shape_keys(pitch, {"droop": (drooped, 1.0)})
		bends(pitch, "droop", "rotor.main.speed", sag)
		arm = f"rotor_main_arm_{n}"
		node(arm, frame.place(rotor.star(r["star"]), turn), "rotor", parent="rotor_main", hinge=hub)

		def flapped(p, out=out, up=up):
			# a tenth of a radian of flap about the bearing, eased in from the hub
			x = max((p - hub) @ out - 120, 0)
			return p + up * 0.1 * x * x / (2 * 170) * (1 if x < 170 else (2 * x - 170) * 170 / (x * x))

		shape_keys(arm, {"flap": (flapped, 0.0)})
		bends(arm, "flap", f"rotor.flap.{n}", [[-0.2, -2], [0.2, 2]])   # shaped at 0.1 rad, and as far again for a hard pull
		# the pitch rod down to the turning plate
		eye, foot = frame.at(r["horn"]["path"][-1], turn), frame.at(r["rod"]["foot"], turn)
		d = unit(eye - foot)
		clip = painted(rod(foot + d * 150, foot + d * 172, r["rod"]["radius"] + 2.5, sides=12), colours[k])
		node(f"pitch_rod_{n}", merge(rotor.link(foot, eye, r["rod"]["radius"]), clip), "metal", parent="rotor_main", hinge=foot)
		joint(f"pitch_rod_{n}", up, None, up, f"rotor.pitch.{n}", [[-0.6, round(-0.6 * abs(r["horn"]["path"][-1][1]) / 1000, 5)], [0.6, round(0.6 * abs(r["horn"]["path"][-1][1]) / 1000, 5)]], "slide")
		LANDMARKS[f"blade_{n}_tip"] = at(frame.at((r["blade"]["radius"], 0, 0), turn))
	# the plates, from the collective up through the two tilts
	low = frame.at((0, 0, r["plate"]["turning"]["low"]))
	node("swashplate_height", hinge=low)
	joint("swashplate_height", axis, None, axis, "rotor.collective", [[-0.6, -0.069], [0.6, 0.069]], "slide")
	node("swashplate_fore", parent="swashplate_height", hinge=low)
	joint("swashplate_fore", (0, 1, 0), (-1, 0, 0), (0, 0, -1), "rotor.cyclic.fore", [[-0.4, -0.4], [0.4, 0.4]])
	node("swashplate_side", frame.place(rotor.swashplate(r["plate"], False)), "metal", parent="swashplate_fore", hinge=low)
	joint("swashplate_side", (1, 0, 0), (0, 1, 0), (0, 0, -1), "rotor.cyclic.side", [[-0.4, -0.4], [0.4, 0.4]])
	bearings = [math.degrees(math.atan2(r["rod"]["foot"][1], r["rod"]["foot"][0])) - 120 * k for k in range(3)]
	plate = {**r["plate"], "turning": {**r["plate"]["turning"], "lugs": bearings}}
	node("swashplate_rotating", frame.place(rotor.swashplate(plate, True)), "metal", parent="swashplate_side", hinge=low)
	JOINTS["swashplate_rotating"] = {"motion": "rotate", "axis": exported(along(-axis)), "drive": "rotor.main", "keys": spin}
	# the scissors that turn the plate, folding as it rises
	s = r["scissors"]
	turn = math.radians(s["turn"])
	mast, knee, foot = (frame.at((p[0], 0, p[1]), turn) for p in (s["mast"], s["knee"], s["plate"]))
	out, back, up = frame.directions(turn)
	upper = merge(*[strip_link(mast + back * d, knee + back * d, 13) for d in (-24, 24)], rod(mast - back * 34, mast + back * 34, 11, sides=10), rod(knee - back * 34, knee + back * 34, 10, sides=10))
	lower = merge(strip_link(foot, knee, 17), rod(foot - back * 26, foot + back * 26, 11, sides=10))
	node("scissors_upper", upper, "metal", parent="rotor_main", hinge=mast)
	node("scissors_lower", lower, "metal", parent="scissors_upper", hinge=knee)
	folding = folded(s)
	joint("scissors_upper", back, knee - mast, up, "rotor.scissors", folding[0])
	joint("scissors_lower", back, foot - knee, up, "rotor.scissors", folding[1])
	node("rotor_boot", frame.place(rotor.boot(r["boot"])), "rubber")
	# the servos' rods, from the fixed plate down past the cowling
	rods = []
	p = r["plate"]["fixed"]
	for a in p["lugs"]:
		a = math.radians(a)
		top = frame.at((math.cos(a) * (p["radius"] + p["reach"]), math.sin(a) * (p["radius"] + p["reach"]), p["low"] + 10))
		rods += [rod(top, top - (0, 0, 60), 9, sides=10), rod(top - (0, 0, 60), top + (0, 0, r["servos"]["foot"] - p["low"]), 22, sides=14)]
	node("servos", merge(*rods), "metal")
	# the disc drawn in the blades' place at speed, on two tilts; paint.py gives it its faces and its shape key
	node("rotor_main_disc_fore", hinge=hub)
	joint("rotor_main_disc_fore", (0, 1, 0), (-1, 0, 0), (0, 0, -1), "rotor.tilt.fore", [[-0.5, -0.5], [0.5, 0.5]])
	node("rotor_main_disc_side", parent="rotor_main_disc_fore", hinge=hub)
	joint("rotor_main_disc_side", (1, 0, 0), (0, 1, 0), (0, 0, -1), "rotor.tilt.side", [[-0.5, -0.5], [0.5, 0.5]])
	node("rotor_main_disc", parent="rotor_main_disc_side", hinge=hub)
	shown("rotor_main_disc", "rotor.main.speed", [[0, 0], [fast - 0.1, 0], [fast, 1]])
	bends("rotor_main_disc", "cone", "rotor.cone", [[-0.1, -1], [0.3, 3]])
	return frame


def folded(s):
	# The scissors' two turns as the plate rises and falls: solved from the
	# links' own lengths, radians against metres of the plate's height
	m, k, f = (np.array(s[n], float) for n in ("mast", "knee", "plate"))
	a, b = np.linalg.norm(k - m), np.linalg.norm(f - k)

	def solve(rise):
		t = f + (0, rise)
		d = t - m
		n = np.linalg.norm(d)
		along_ = (a * a - b * b + n * n) / (2 * n)
		h = math.sqrt(max(a * a - along_ ** 2, 0))
		u = d / n
		side = np.array((-u[1], u[0]))
		knee = m + u * along_ + side * h * (1 if side[0] > 0 else -1)
		return math.atan2(*(knee - m)[::-1]), math.atan2(*(t - knee)[::-1])

	a0, b0 = solve(0)
	upper, lower = [], []
	for rise in np.linspace(-50, 50, 11):
		a1, b1 = solve(rise)
		upper.append([round(rise / 1000, 4), round(a1 - a0, 5)])
		lower.append([round(rise / 1000, 4), round((b1 - b0) - (a1 - a0), 5)])
	return upper, lower


def strip_link(a, b, radius):
	return tube([a, a * 0.5 + b * 0.5, b], [radius * 1.2, radius * 0.8, radius * 1.2], 10, flat=0.6)


def tail_rotor():
	r = LAYOUT["tail_rotor"]
	frame = rotor.Frame(r["hub"], (0, 1, 0), r["first"], sense=-1)
	hub, axis = frame.hub, frame.axis
	spin = [[-math.pi, -math.pi], [math.pi, math.pi]]
	node("tail_rotor_housing", rotor.tail_mount(r, r["gearbox"]), "metal")
	node("rotor_tail", painted(frame.place(rod((0, 0, -r["reach"]), (0, 0, 30), r["shaft"], sides=20)), "metal"), "metal", hinge=hub)
	# seen from the right its top goes aft
	joint("rotor_tail", (0, 1, 0), (0, 0, 1), (1, 0, 0), "rotor.tail", spin)
	out, back, _ = frame.directions(0)
	node("rotor_tail_seesaw", frame.place(rotor.tail_hub(r)), "metal", parent="rotor_tail", hinge=hub)
	joint("rotor_tail_seesaw", back, out, axis, "rotor.tail.seesaw", [[-0.3, -0.3], [0.3, 0.3]])
	node("rotor_tail_slider", frame.place(rotor.tail_slider(r)), "metal", parent="rotor_tail", hinge=hub)
	joint("rotor_tail_slider", (0, 1, 0), None, (0, 1, 0), "rotor.tail.pitch", [[-0.4, -0.036], [0.4, 0.036]], "slide")
	node("rotor_tail_blades", parent="rotor_tail_seesaw", hinge=hub)
	shown("rotor_tail_blades", "rotor.tail.speed", [[0, 1], [r["fast"] - 0.1, 1], [r["fast"], 0]])
	node("rotor_tail_disc", hinge=hub)
	shown("rotor_tail_disc", "rotor.tail.speed", [[0, 0], [r["fast"] - 0.1, 0], [r["fast"], 1]])
	for n in (1, 2):
		turn = math.pi * (n - 1)
		out, back, _ = frame.directions(turn)
		name = f"rotor_tail_blade_{n}"
		node(name, frame.place(merge(rotor.tail_blade(r), rotor.tail_grip(r)), turn), "composite", parent="rotor_tail_blades", hinge=hub)
		# the main rotor, clockwise from above, turns the nose left, so the tail is
		# pushed left: the leading edge goes inboard
		joint(name, out, -back, (0, -1, 0), "rotor.tail.pitch", [[-0.4, -0.4], [0.4, 0.4]])
	return frame


# --- gear, hook, mirror and lights ------------------------------------------


def gear():
	l = LAYOUT["skid"]
	for side, s in SIDES.items():
		x, y, z = 3400, s * 1080, 60
		node(f"skid_{side}", parts.skid(l, s), "skid", hinge=(x, y, z))
		joint(f"skid_{side}", (0, s * 0.35, 1), None, (0, s * 0.35, 1), f"skid.{side}", [[-0.1, -0.1], [0.3, 0.3]], "slide")
	node("cross_tubes", parts.cross_tubes(LAYOUT["cross_tubes"]), "skid")

	def bent(side):
		def move(p):
			w = np.clip((p[1] * side - 500) / 580, 0, 1)
			w = w * w * (3 - 2 * w)
			return p + unit((0, side * 0.35, 1)) * 100 * w
		return move

	shape_keys("cross_tubes", {"left": (bent(-1), 0.0), "right": (bent(1), 0.0)})
	for side in SIDES:
		bends("cross_tubes", side, f"skid.{side}", [[-0.1, -1], [0.3, 3]])   # under nought it hangs in flight, below where it stands


def equipment():
	# The sling hook and its mirror are optional: all of them hang on one node, there only where the loadout has them
	shown("sling", "stores", [[0, 0], [1, 1]])
	node("sling")
	h = LAYOUT["hook"]
	crown = np.array(h["crown"], float)
	hung = np.array((crown[0], 0, 700.0))
	node("hook_fore", parent="sling", hinge=hung)
	joint("hook_fore", (0, 1, 0), (0, 0, -1), (1, 0, 0), "hook.fore", [[-0.8, -0.8], [0.8, 0.8]])
	node("hook_side", parts.hook(h), "metal", parent="hook_fore", hinge=hung)
	joint("hook_side", (1, 0, 0), (0, 0, -1), (0, 1, 0), "hook.side", [[-0.6, -0.6], [0.6, 0.6]])
	body, beam, pivot = parts.hook_body(h)
	node("hook_body", body, "metal", parent="hook_side", hinge=crown)
	node("hook_beam", beam, "metal", parent="hook_body", hinge=pivot)
	joint("hook_beam", (0, 1, 0), (1, 0, 0), (0, 0, -1), "hook.open", [[0, 0], [1, round(math.radians(80), 4)]])
	m = LAYOUT["mirror"]
	struts, head, glass = parts.mirror(m)
	node("mirror_mount", struts, "metal", parent="sling", hinge=m["foot"])
	node("mirror_pan", parent="sling", hinge=m["foot"])
	joint("mirror_pan", (0, 0, 1), (1, 0, 0), (0, 1, 0), "mirror.pan", [[-0.8, -0.8], [0.8, 0.8]])
	node("mirror_tilt", merge(head, painted(glass, "mirror")), "metal", parent="mirror_pan", hinge=m["foot"])
	joint("mirror_tilt", (0, 1, 0), (1, 0, 0), (0, 0, 1), "mirror.tilt", [[-0.6, -0.6], [0.6, 0.6]])
	foot = on_skin(700, y=0)
	n = normal_at(foot)
	string = foot + n * (LAYOUT["cutters"]["rib"]["height"] + 3)
	up = unit(np.cross(n, (0, 1, 0)))
	up = up if up[2] > 0 else -up
	node("slip_string", tube([string, string + up * 90, string + up * 190], [2.4, 2, 1.2], 6), "danger", hinge=string)
	joint("slip_string", n, up, (0, 1, 0), "slip", [[-1.2, -1.2], [1.2, 1.2]])


def lights():
	l = LAYOUT["lights"]
	x, y, z = l["stabiliser"]
	out = []
	for side, s in SIDES.items():
		p = np.array((x, s * (y - 2), z), float)
		out += [painted(turned([(24, -2), (24, 3), (19, 4), (0, 4)], p, (0, s, 0), 18), "seam"), painted(parts.lens(p + (0, s * 4, 0), (0, s, 0), 17, 11), "starboard" if s > 0 else "port")]
		LANDMARKS["light_" + side] = at(p + (0, s * 30, 0))
		LIGHTS["position_" + side] = {"position": exported(at(p + (0, s * 17, 0))), "node": "lamps", "colour": "green" if s > 0 else "red"}
	b = np.array(l["beacon"], float)
	out += [painted(turned([(26, -14), (26, 4), (19, 6), (0, 6)], b, (0, 0, 1), 20), "metal"), painted(turned([(16, 5), (17, 44), (21, 52)], b, (0, 0, 1), 20, caps=(False, False)), "strobe"), painted(turned([(21, 51), (22, 53), (22, 66), (15, 72), (0, 73)], b, (0, 0, 1), 20), "metal")]
	# the satellite aerial's white dome behind it
	dome = np.array(l["dome"], float)
	out.append(painted(loft([[dome + (52 * k * math.cos(a), 27 * k * math.sin(a), h) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)] for k, h in ((1, -14), (1, 6), (0.9, 14), (0.65, 20), (0.3, 23))]), "paint"))
	# the white lamp in the boom's end, and the rod each side of it
	t = np.array(l["tail"], float)
	out += [painted(turned([(27, -14), (27, 3), (22, 5), (22, 0)], t, (1, 0, 0), 20), "metal"), painted(parts.lens(t, (1, 0, 0), 20, 24), "tail")]
	r = l["rods"]
	for s in SIDES.values():
		foot, tip = np.array(r["foot"], float) * (1, s, 1), np.array(r["tip"], float) * (1, s, 1)
		out += [painted(rod(foot, tip, r["radius"], sides=12), "paint"), painted(rod(tip, tip + unit(tip - foot) * 5, r["radius"], r["radius"] * 0.8, sides=12), "black")]
	LANDMARKS["beacon"], LANDMARKS["light_tail"] = at(b + (0, 0, 40)), at(t + (24, 0, 0))
	LIGHTS["strobe"] = {"position": exported(at(b + (0, 0, 28))), "node": "lamps", "colour": "red"}
	LIGHTS["position_tail"] = {"position": exported(at(t + (26, 0, 0))), "node": "lamps", "colour": "white"}
	return merge(*out)


def body_top(x, y):
	return on_skin(x, y=y)[2]


def tail():
	shaft = parts.shaft_cowling(LAYOUT["shaft"], body_top)
	cover = parts.gearbox_cover(LAYOUT["cover"], body_top)
	# the type's name on both sides of the fin's head
	fins = cut.Cutter(*parts.fins(LAYOUT["fins"])[:2])
	name = LAYOUT["lettering"]["type"]
	for side in SIDES.values():
		x, z = name["at"]
		write(fins, name["text"], (x, side * 60, z), name["height"], (-side, 0, 0), (0, side, 0), "silver", 0.03, reach=150)
	node("tail", merge(fins.taken(), parts.tail_skid(LAYOUT["tail_skid"]), parts.stabiliser(LAYOUT["stabiliser"]), shaft, cover))
	e = LAYOUT["exhaust"]
	node("exhaust", merge(parts.exhaust(e), parts.shaft_end(e["end"])), "exhaust")
	# the quarter-turn fasteners along the covers' foot, set on whatever they
	# stand on: the outermost built surface from abeam
	studs = []
	for x, z in LAYOUT["shaft"]["studs"] + LAYOUT["cover"]["studs"]:
		for side in SIDES.values():
			hits = [h for h in (abeam(name, x, z, side) for name in ("tail", "airframe")) if h]
			p, n = max(hits, key=lambda h: side * h[0][1])
			studs.append(painted(turned([(8, -2), (8, 1.5), (5.5, 2.5), (0, 2.5)], p, n, 10), "gap"))
	node("fasteners", merge(*studs), "gap")


def abeam(name, x, z, side):
	# Where a level line from abeam meets a built node, and the way it faces
	made, hinge = NODES[name], HINGES[name]
	hit, place, normal, _ = made.ray_cast(at((x, side * 3000, z)) - hinge, along((0, -side, 0)))
	if not hit:
		return None
	p = place + hinge
	return np.array((ORIGIN[0] - p.x * 1000, ORIGIN[1] - p.y * 1000, ORIGIN[2] + p.z * 1000)), np.array((-normal.x, -normal.y, normal.z))


# --- landmarks, for the photo match --------------------------------------------


def placed_points(name):
	# A node's built vertices in the aircraft's millimetres
	made = NODES[name]
	local = np.array([v.co[:] for v in made.data.vertices]) + np.array(HINGES[name][:])
	return np.column_stack([ORIGIN[0] - local[:, 0] * 1000, ORIGIN[1] - local[:, 1] * 1000, ORIGIN[2] + local[:, 2] * 1000])


def landmarks():
	# The places the photos mark, read off the built meshes: in each node, the
	# vertex furthest one way of those inside a box
	def most(name, node_name, way, x=(-1e9, 1e9), y=(-1e9, 1e9), z=(-1e9, 1e9)):
		p = placed_points(node_name)
		held = np.all([(p[:, k] >= low) & (p[:, k] <= high) for k, (low, high) in enumerate((x, y, z))], axis=0)
		if not held.any():
			raise ValueError(f"landmark {name}: nothing of {node_name} in its box")
		p = p[held]
		reach = p @ np.array(way, float)
		# corners that reach equally far (the two sides of an edge) settle between them
		MARKS[name] = (at(np.unique(np.round(p[reach > reach.max() - 0.01], 3), axis=0).mean(0)), node_name)

	def struck(name, node_name, x, z, side):
		hit = abeam(node_name, x, z, side)
		if not hit:
			raise ValueError(f"landmark {name}: the line misses {node_name}")
		MARKS[name] = (at(hit[0]), node_name)

	most("nose_tip", "airframe", (-1, 0, 0))
	struck("filler_left", "airframe", 4037, 1612, -1)
	most("fin_top_trailing", "tail", (1, 0, 0.3), z=(3050, 9999))
	most("fin_top_leading", "tail", (-1, 0, 1), z=(3050, 9999))
	most("beacon_top", "lamps", (0, 0, 1))
	most("rod_tip_right", "lamps", (0, 1, 0), x=(10560, 10700), y=(100, 400))
	most("rod_tip_left", "lamps", (0, -1, 0), x=(10560, 10700), y=(-400, -100))
	most("fin_lower_trailing", "tail", (1, 0, -0.4), x=(10150, 10600), z=(925, 1500))
	most("tail_skid_tip", "tail", (1, 0, 0), z=(0, 850))
	most("cutter_upper_tip", "fittings", (-1, 0, 1), x=(700, 1300), z=(2250, 9999))
	most("cutter_lower_tip", "fittings", (-1, 0, -1), z=(0, 560))
	most("whip_tip", "fittings", (0, 0, 1))
	most("boom_whip_tip", "fittings", (0, 0, -1), x=(6000, 7500))
	for side, s in SIDES.items():
		outer = (0, 9999) if s > 0 else (-9999, 0)
		most(f"stabiliser_tip_trailing_{side}", "tail", (1, s, 0), y=(1200, 9999) if s > 0 else (-9999, -1200))
		most(f"stabiliser_tip_leading_{side}", "tail", (-1, 0, 0), x=(7900, 8300), y=(1240, 9999) if s > 0 else (-9999, -1240))
		most(f"stabiliser_light_{side}", "lamps", (0, s, 0))
		tip = LAYOUT["skid"]["spring"]["path"][-1]
		MARKS[f"spring_{side}"] = (at((tip[0], s * tip[1], tip[2])), f"skid_{side}")   # its tip's middle: either corner of it lies as far aft
		most(f"step_front_outer_{side}", f"skid_{side}", (-1, s, 0), x=(1200, 1420), z=(440, 520))
		most(f"step_front_inner_{side}", f"skid_{side}", (-1, -s, 0), x=(1200, 1420), z=(440, 520))
		most(f"step_aft_outer_{side}", f"skid_{side}", (1, s, 0), x=(4000, 4500), z=(440, 520))
		pane = windscreen_outline(side)
		MARKS[f"windscreen_lower_{side}"] = (at(pane[(pane @ (0.2, s, -1)).argmax()]), "airframe")
		MARKS[f"windscreen_upper_{side}"] = (at(pane[(pane @ (0.6, s * 0.6, 1)).argmax()]), "airframe")
		most(f"grille_aft_{side}", "airframe", (1, s, 0), x=(300, 410), y=(0, 100) if s > 0 else (-100, 0), z=(1380, 1520))
		struck(f"cowl_middle_{side}", "airframe", 3850, 2490, s)
		struck(f"cowl_front_upper_{side}", "airframe", 2857, 2537, s)


# --- the whole ---------------------------------------------------------------


def measured(name):
	# The sizes each distant stage stands in below, which claude/scripts/air/stagemeasure.py measures in the game into the
	# installed points file: carried over until it measures again. A build on another machine finds none, so check for
	# them when its points file is copied in.
	path = Path(__file__).resolve().parents[2] / "web/src/assets" / name
	stages = json.loads(path.read_text()).get("stages") if path.exists() else None
	return {"stages": stages} if stages else {}


def document(main_frame, tail_frame):
	# The points file (the plan's Contract)
	s = LAYOUT["skid"]
	contact = lambda x, y, z: exported(at((x, y, z)))
	r, t = LAYOUT["rotor"], LAYOUT["tail_rotor"]
	low = s["tube"][0][2] - s["radius"]
	return {
		"frame": {"origin": {"station": ORIGIN[0], "side": ORIGIN[1], "height": ORIGIN[2]}, "unit": "m"},
		"preview": {k: LAYOUT["preview"][k] for k in ("azimuth", "elevation")},      # where the flight setup pages picture it from
		"joints": dict(sorted(JOINTS.items())),
		"points": {
			"skids": {side: {"fore": contact(2200, k * 1078, low), "aft": contact(4315, k * 1080, low)} for side, k in SIDES.items()},
			"tail_skid": contact(*LAYOUT["tail_skid"]["shoe"]["path"][1]),
			"ground": contact(3400, 0, low),
			"rotors": {
				"main": {"hub": exported(at(main_frame.hub)), "axis": exported(along(main_frame.axis)), "radius": r["blade"]["radius"] / 1000, "hinge": 0.205, "blades": 3, "sense": "clockwise from above"},
				"tail": {"hub": exported(at(tail_frame.hub)), "axis": exported(along(tail_frame.axis)), "radius": t["planform"][-1][0] / 1000, "blades": 2, "sense": "top going aft"}},
			"hook": {"hung": exported(at((LAYOUT["hook"]["crown"][0], 0, 700))), "load": exported(at(np.array(LAYOUT["hook"]["crown"]) - (0, 0, LAYOUT["hook"]["body"]["drop"] + 90)))},
			"mirror": {"centre": exported(at(LAYOUT["mirror"]["centre"])), "facing": exported(along(LAYOUT["mirror"]["facing"])), "radius": LAYOUT["mirror"]["glass"] / 1000},
			"exhaust": {"end": exported(at((LAYOUT["exhaust"]["sections"][-1]["centre"][0], 0, LAYOUT["exhaust"]["sections"][-1]["centre"][1]))), "direction": exported(along((1, 0, 0.12)))},
			"stores": ["sling"],      # the parts a loadout shows, and by its entry in one
			"carriage": {"sling1": {"parts": ["sling"]}},
			"lights": dict(sorted(LIGHTS.items())),
			"landmarks": {name: exported(p) for name, p in sorted(LANDMARKS.items())}},
		**measured("h125.json")}


def save(out, frames):
	# Writes the model, its points file and its features file
	landmarks()
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=True, export_morph=True)
	Path(out[1]).write_text(json.dumps(document(*frames), indent="\t") + "\n")
	features = {"about": "The model's named points and curves at rest in the model frame, each with the node it rides on (build.py).",
		"landmarks": {name: {"at": exported(p), "node": n} for name, (p, n) in sorted(MARKS.items())},
		"curves": {name: {"points": [exported(p) for p in points], "node": n} for name, (points, n) in sorted(CURVES.items())}}
	Path(out[2]).write_text(json.dumps(features, indent="\t") + "\n")


def main():
	draft = "--draft" in ARGS
	out = [a for a in ARGS if not a.startswith("--")]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	c = skin()
	windows(c)
	doors(c)
	panes(c)
	openings(c)
	seams(c)
	lettering(c)
	airframe(c)
	node("fittings", fittings())
	node("rooms", roomed(), "lining", recalculate=False)
	node("holds", holds(), "lining", recalculate=False)
	node("cockpit", cabin(), "cabin")   # the name the game hides from the pilot's seat
	tail()
	gear()
	equipment()
	node("lamps", lights())
	frames = main_rotor(), tail_rotor()
	save(out, frames)
	for made in sorted(NODES.values(), key=lambda o: o.name):
		if made.data:
			print(f"{made.name:28s} {sum(len(p.vertices) - 2 for p in made.data.polygons):7d} triangles")
	print("triangles", sum(len(p.vertices) - 2 for o in bpy.data.objects if o.type == "MESH" for p in o.data.polygons), "draft" if draft else "")


main()
