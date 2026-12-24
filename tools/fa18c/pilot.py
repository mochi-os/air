# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The pilot the exterior carries (layout.pilot), built for cockpit.py's
# figure(): ANSUR II's median male in the seat as the cockpit lays it out, in
# flight suit, survival vest, flotation collar, torso harness, helmet with its
# sight and visor down, oxygen mask and hose, gloves and boots.
#
# What is soft or cast (the suit, the vest, the head, the mask, the sight's
# housing, the gloves, the boots) is a field: a function giving each point's
# signed distance (inches, about) from the shape's surface, negative inside,
# joined from simple bodies with smooth unions and meshed where it is zero
# (meshed()). What is flat, round or straight (straps, hoses, knobs, pouches,
# the visor) is laid ring by ring on those fields.
#
# Points are arrays (N, 3) in inches in Blender's frame: x forward, y to port,
# z up, from the model's origin (cockpit.py ORIGIN). The cockpit module itself
# comes in as `cockpit` (it runs as Blender's script, so importing it here
# would load it twice)

import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

NUDGE = 0.02   # inches either side a field's slope is read over


# ---- fields ----

def capsule(p, a, b, first, last):
	# a round body from a to b, its radius running from first to last
	run = b - a
	t = np.clip((p - a) @ run / (run @ run), 0.0, 1.0)
	return np.linalg.norm(p - a - t[:, None] * run, axis=1) - (first + (last - first) * t)


def joined(a, b, reach):
	# two bodies in one, the crease between them filled over `reach` inches
	h = np.clip(0.5 + 0.5 * (b - a) / reach, 0.0, 1.0)
	return b + (a - b) * h - reach * h * (1.0 - h)


def common(a, b, reach):
	# what lies in both bodies, the edge between them rounded over `reach` inches
	return -joined(-a, -b, reach)


def ellipsoid(p, centre, axes, power=2.0):
	# a body of half lengths `axes` about centre, squarer as `power` rises
	# over 2: how far past the surface along the line from its middle
	q = p - centre
	size = np.sum(np.abs(q / axes) ** power, axis=1) ** (1.0 / power)
	reach = np.linalg.norm(q, axis=1)
	return reach - reach / np.maximum(size, 1e-9)


def polygon(u, v, outline):
	# each point's (u, v) signed distance from a closed outline, negative inside
	best = np.full(len(u), np.inf)
	inside = np.zeros(len(u), bool)
	for (a, b), (c, d) in zip(outline, outline[1:] + outline[:1]):
		eu, ev = c - a, d - b
		t = np.clip(((u - a) * eu + (v - b) * ev) / (eu * eu + ev * ev), 0.0, 1.0)
		best = np.minimum(best, np.hypot(u - a - t * eu, v - b - t * ev))
		if d != b:
			inside ^= ((b > v) != (d > v)) & (u < (c - a) * (v - b) / (d - b) + a)
	return np.where(inside, -best, best)


def sloped(field, p):
	# a field's slope at each point
	out = np.empty_like(p)
	for axis in range(3):
		step = np.zeros(3)
		step[axis] = NUDGE
		out[:, axis] = (field(p + step) - field(p - step)) / (2 * NUDGE)
	return out


def draped(field, p, lift, pull=True, rounds=10):
	# points moved to stand `lift` inches (one, or one each) off a field's
	# surface, down its slope; pull False only pushes out those nearer than
	# that. Returns them and the surface's outward directions there
	p = np.array(p, float)
	for _ in range(rounds):
		slope = sloped(field, p)
		miss = field(p) - lift
		if not pull:
			miss = np.minimum(miss, 0.0)
		step = miss / np.maximum(np.sum(slope * slope, axis=1), 0.05)
		p -= np.clip(step, -1.0, 1.0)[:, None] * slope
	slope = sloped(field, p)
	return p, slope / np.maximum(np.linalg.norm(slope, axis=1), 1e-9)[:, None]


# ---- meshes ----

def meshed(field, low, high, cell, count=None):
	# a field's surface inside the box from low to high as a closed mesh: one
	# corner in each cell of a grid the surface crosses, at the middle of its
	# crossings of the cell's edges and then moved down the field's slope onto
	# the surface, joined into quads across the edges it crosses (surface
	# nets), thinned to `count` triangles. The field is read in full only
	# near the surface, found on blocks of four cells. Returns (vertices, faces)
	low = np.asarray(low, float)
	block = 4
	shape = (np.ceil((np.asarray(high, float) - low) / (cell * block)).astype(int) + 1) * block
	middles = np.stack(np.meshgrid(*[low[k] + (np.arange(shape[k] // block) * block + (block - 1) / 2) * cell for k in range(3)], indexing="ij"), -1).reshape(-1, 3)
	coarse = field(middles).reshape(shape // block)
	values = np.repeat(np.repeat(np.repeat(coarse, block, 0), block, 1), block, 2)
	near = np.argwhere(np.abs(values) < block * cell * 1.8)
	for start in range(0, len(near), 200000):
		pick = near[start: start + 200000]
		values[tuple(pick.T)] = field(low + pick * cell)
	inside = values < 0.0
	if inside[[0, -1]].any() or inside[:, [0, -1]].any() or inside[:, :, [0, -1]].any():
		raise ValueError("a shape reaches its box's edge")
	# the cells the surface crosses, and each one's corner
	total = np.zeros(shape - 1)
	place = np.zeros((*(shape - 1), 3))
	spans = [slice(None, -1), slice(1, None)]
	for axis in range(3):
		others = [k for k in range(3) if k != axis]
		first = [slice(None)] * 3
		second = [slice(None)] * 3
		first[axis], second[axis] = spans
		a, b = values[tuple(first)], values[tuple(second)]
		crossed = (a < 0.0) != (b < 0.0)
		share = np.where(crossed, a / np.where(crossed, a - b, 1.0), 0.0)
		for m in (0, 1):
			for n in (0, 1):
				cut = [slice(None)] * 3
				cut[others[0]], cut[others[1]] = spans[m], spans[n]
				hit, at_ = crossed[tuple(cut)], share[tuple(cut)]
				total += hit
				place[..., axis] += at_ * hit
				place[..., others[0]] += m * hit
				place[..., others[1]] += n * hit
	cells = np.argwhere(total > 0)
	number = np.full(shape - 1, -1)
	number[tuple(cells.T)] = np.arange(len(cells))
	points = low + (cells + place[tuple(cells.T)] / total[tuple(cells.T)][:, None]) * cell
	for _ in range(3):
		slope = sloped(field, points)
		step = field(points) / np.maximum(np.sum(slope * slope, axis=1), 0.05)
		points -= np.clip(step, -0.5 * cell, 0.5 * cell)[:, None] * slope
	quads = []
	for axis in range(3):
		one, two = (axis + 1) % 3, (axis + 2) % 3
		first = [slice(1, -1)] * 3
		second = [slice(1, -1)] * 3
		first[axis], second[axis] = spans
		a, b = inside[tuple(first)], inside[tuple(second)]
		where = np.argwhere(a != b)
		if not len(where):
			continue
		out = a[tuple(where.T)]
		where = where + 1
		where[:, axis] -= 1
		corners = []
		for m, n in ((0, 0), (1, 0), (1, 1), (0, 1)):
			q = where.copy()
			q[:, one] -= 1 - m
			q[:, two] -= 1 - n
			corners.append(number[tuple(q.T)])
		corners = np.stack(corners, 1)
		quads.append(np.where(out[:, None], corners, corners[:, ::-1]))
	vertices, faces = [Vector(p) for p in points], [tuple(int(i) for i in q) for q in np.concatenate(quads)]
	return thinned(vertices, faces, count) if count else (vertices, faces)


def thinned(vertices, faces, count):
	# a mesh thinned to about `count` triangles, those that change its shape
	# least going first (Blender's collapse)
	mesh = bpy.data.meshes.new("thinned")
	mesh.from_pydata(vertices, [], faces)
	o = bpy.data.objects.new("thinned", mesh)
	bpy.context.scene.collection.objects.link(o)
	modifier = o.modifiers.new("thin", "DECIMATE")
	modifier.ratio = min(1.0, count / sum(len(f) - 2 for f in faces))
	bpy.context.view_layer.update()
	seen = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
	thin = seen.to_mesh()
	out = [v.co.copy() for v in thin.vertices], [tuple(f.vertices) for f in thin.polygons]
	seen.to_mesh_clear()
	bpy.data.objects.remove(o)
	bpy.data.meshes.remove(mesh)
	return out


# ---- paths and what is laid along them ----

def spline(points, step):
	# a smooth line through points (Catmull and Rom's, its ends doubled), a
	# point about every `step` inches along it
	p = np.asarray(points, float)
	if len(p) == 2:
		dense = p[0] + np.linspace(0.0, 1.0, 50)[:, None] * (p[1] - p[0])
	else:
		q = np.concatenate([2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]])
		dense = []
		for k in range(1, len(q) - 2):
			t = np.linspace(0.0, 1.0, 40, endpoint=False)[:, None]
			a, b, c, d = q[k - 1: k + 3]
			dense.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
		dense = np.concatenate([*dense, p[-1:]])
	return spaced(dense, step)


def spaced(points, step):
	# a line's points laid evenly along it, about `step` inches apart
	reach = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
	n = max(2, int(math.ceil(reach[-1] / step)) + 1)
	want = np.linspace(0.0, reach[-1], n)
	return np.stack([np.interp(want, reach, points[:, k]) for k in range(3)], 1)


def runs(points, gap=0.6, least=4):
	# a line cut where it jumps further than `gap` inches from one point to
	# the next (over an armhole's edge, or from one leg to the other), the
	# pieces of `least` points and more
	cuts = np.flatnonzero(np.linalg.norm(np.diff(points, axis=0), axis=1) > gap) + 1
	return [piece for piece in np.split(points, cuts) if len(piece) >= least]


def along(points):
	# the direction a line runs in at each of its points
	run = np.gradient(points, axis=0)
	return run / np.maximum(np.linalg.norm(run, axis=1), 1e-9)[:, None]


def settled(directions, rounds):
	# directions along a path, each evened with its neighbours `rounds` times,
	# so what is laid along the path turns gently
	for _ in range(rounds):
		inner = directions[:-2] + 2 * directions[1:-1] + directions[2:]
		directions = np.concatenate([directions[:1], inner / np.linalg.norm(inner, axis=1)[:, None], directions[-1:]])
	return directions


def ribbon(path, normals, sections):
	# a solid along a path: at each point a closed section (points [across,
	# out], inches, counter-clockwise with across to the right of out), across
	# square to the path in the surface, out along the surface's direction
	# there. Returns its rings
	run = along(path)
	across = np.cross(normals, run)
	across /= np.maximum(np.linalg.norm(across, axis=1), 1e-9)[:, None]
	out = np.cross(run, across)
	return [[p + a * u + n * v for u, v in section] for p, a, n, section in zip(path, across, out, sections)]


def strap(width, thick):
	# a strap's section: flat on what it lies on, its edges bevelled
	w, b = width / 2, min(thick, width / 2) * 0.35
	return [(w - b, 0.0), (w, b), (w, thick - b), (w - b, thick), (b - w, thick), (-w, thick - b), (-w, b), (b - w, 0.0)]


def pillow(width, thick, sides=14, power=2.6):
	# an inflated lobe's section, its middle on the path
	out = []
	for k in range(sides):
		c, s = math.cos(2 * math.pi * k / sides), math.sin(2 * math.pi * k / sides)
		out.append((width / 2 * math.copysign(abs(c) ** (2 / power), c), thick / 2 * math.copysign(abs(s) ** (2 / power), s)))
	return out


def tube(path, radii, sides=10):
	# a round body along a path, its radius given at each point
	run = along(path)
	normal = np.cross(run[0], [0.0, 1.0, 0.0] if abs(run[0][1]) < 0.9 else [1.0, 0.0, 0.0])
	rings = []
	for p, t, r in zip(path, run, radii):
		normal = normal - t * (normal @ t)
		normal /= np.linalg.norm(normal)
		other = np.cross(t, normal)
		rings.append([p + (normal * math.cos(2 * math.pi * k / sides) + other * math.sin(2 * math.pi * k / sides)) * r for k in range(sides)])
	return rings


def ringed(path, radius, depth, pitch, sides=10):
	# a corrugated hose along a path: a rib every `pitch` inches, `depth` deep
	path = spaced(path, pitch / 2)
	return tube(path, [radius - depth * (k % 2) for k in range(len(path))], sides)


def lofted(rings):
	# rings of points (the same count each, counter-clockwise seen from where
	# they run) as a closed solid, capped at both ends: (vertices, faces)
	n, m = len(rings[0]), len(rings)
	faces = [tuple(range(n - 1, -1, -1)), tuple((m - 1) * n + k for k in range(n))]
	for i in range(m - 1):
		faces += [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for k in range(n)]
	return [p for ring in rings for p in ring], faces


def block(centre, right, up, out, size, corner, rise=0.35):
	# a pouch, a buckle or a clip: size (across, up, out) inches on a surface at
	# centre, facing out, its corners rounded by `corner` and its front edge
	# rolled in by `rise` of its depth
	w, h, d = size
	corner = min(corner, 0.49 * w, 0.49 * h)

	def outline(shrink):
		points = []
		for (sx, sy), start in (((1, 1), 0), ((-1, 1), 90), ((-1, -1), 180), ((1, -1), 270)):
			for turn in (0, 45, 90):
				a = math.radians(start + turn)
				points.append(((w / 2 - corner) * sx + (corner - shrink) * math.cos(a), (h / 2 - corner) * sy + (corner - shrink) * math.sin(a)))
		return points
	roll = min(d * rise, corner * 0.8)
	levels = [(0.0, 0.0), (d - roll, 0.0), (d - 0.3 * roll, 0.3 * roll), (d, roll)]
	return [[centre + right * u + up * v + out * z for u, v in outline(shrink)] for z, shrink in levels]


def button(centre, axis, radius, depth, sides=16, lobes=None):
	# a round knob standing `depth` along axis from centre; lobes: (count,
	# depth) cut into its rim
	axis = axis / np.linalg.norm(axis)
	first = np.cross(axis, [0.0, 0.0, 1.0] if abs(axis[2]) < 0.9 else [1.0, 0.0, 0.0])
	first /= np.linalg.norm(first)
	second = np.cross(axis, first)
	turns = [2 * math.pi * k / sides for k in range(sides)]
	rim = [radius - (lobes[1] * (0.5 + 0.5 * math.cos(lobes[0] * t)) if lobes else 0.0) for t in turns]
	return [[centre + axis * (depth * z) + (first * math.cos(t) + second * math.sin(t)) * (r * f) for t, r in zip(turns, rim)] for z, f in ((0.0, 1.0), (0.75, 1.0), (1.0, 0.85))]


# ---- the pilot ----

def figure(c, spec, cockpit):
	# The pilot of layout.pilot in the cockpit c: his pieces and what stands
	# on them (cockpit.py figure() describes what it returns)
	facts = cockpit.FACTS["layout"]
	panel, seat = facts["panel"], facts["panel"]["seat"]
	body = {k: v / 25.4 for k, v in spec["body"].items()}   # mm to inches
	gear, fields = spec["gear"], spec["fields"]
	pieces, index = [], {}
	INCH = cockpit.INCH

	def add(name, shape, finish):
		vertices, faces = shape
		index.setdefault(name, len(pieces))
		pieces.append(([Vector(p) * INCH for p in vertices], faces, finish))

	def model(station, waterline, buttline=0.0):
		return np.array(cockpit.at(station, waterline, buttline)) / INCH

	# the seat reference point, where the back pad's face meets the cushion's
	# top (FS, WL), and the back pad's own axes: up it, and out from it
	(f0, w0), (f1, w1) = seat["back"]["foot"], seat["back"]["head"]
	(c0, v0), (c1, v1) = seat["cushion"]["front"], seat["cushion"]["back"]
	slope, lean = (v1 - v0) / (c1 - c0), (f1 - f0) / (w1 - w0)
	waterline = (v0 + slope * (f0 - lean * w0 - c0)) / (1 - slope * lean)
	reference = (f0 + lean * (waterline - w0), waterline)
	base = model(*reference)
	up = np.array([f0 - f1, 0.0, w1 - w0])
	up /= np.linalg.norm(up)
	ahead, port = np.array([up[2], 0.0, -up[0]]), np.array([0.0, 1.0, 0.0])

	def torso(height, out, side=0.0):
		# height inches up the back pad from the seat reference point, out
		# from its face, side to starboard
		return base + up * height + ahead * out - port * side

	# ---- the body and the suit over it ----
	# heights up the back, as ANSUR II measures them sitting (or standing,
	# less the legs' share: stature less sitting height)
	legs = body["stature"] - body["sittingheight"]
	chest, waist = body["chestheight"] - legs, body["waistheightomphalion"] - legs
	suit, form = gear["suit"], fields["trunk"]
	acromion = body["acromialheight"] - legs - form["slump"]   # slumped in the seat, off the standing height
	across = body["biacromialbreadth"] / 2
	neck = body["neckcircumferencebase"] / (2 * math.pi) + suit
	# the trunk's sections up the back: (height, half breadth, half depth),
	# the back's face `behind` off the pad under the vest
	rows = [(-1.5, 0.66 * body["hipbreadthsitting"] / 2, 0.6 * body["buttockdepth"] / 2),
		(0.4, 0.92 * body["hipbreadthsitting"] / 2, 0.88 * body["buttockdepth"] / 2),
		(3.5, body["hipbreadthsitting"] / 2, body["buttockdepth"] / 2 + suit / 2),
		(waist, body["waistbreadth"] / 2 + suit, body["waistdepth"] / 2 + suit),
		((waist + chest) / 2, (body["waistbreadth"] + body["chestbreadth"]) / 4 + suit, (body["waistdepth"] + body["chestdepth"]) / 4 + suit),
		(chest, body["chestbreadth"] / 2 + suit + form["lats"], body["chestdepth"] / 2 + suit),
		*[(acromion + rise, half * across, depth * body["chestdepth"] / 2) for rise, half, depth in form["shoulders"]],
		(acromion + form["neck"], neck, neck)]
	table = np.array(rows, float)
	fine = np.linspace(table[0, 0], table[-1, 0], 200)
	slopes = np.gradient(table[:, 1:], table[:, 0], axis=0)
	k = np.clip(np.searchsorted(table[:, 0], fine, "right") - 1, 0, len(table) - 2)
	gap = (table[k + 1, 0] - table[k, 0])[:, None]
	t = ((fine - table[k, 0]) / gap[:, 0])[:, None]
	profile = (2 * t ** 3 - 3 * t ** 2 + 1) * table[k, 1:] + (t ** 3 - 2 * t ** 2 + t) * gap * slopes[k] + (3 * t ** 2 - 2 * t ** 3) * table[k + 1, 1:] + (t ** 3 - t ** 2) * gap * slopes[k + 1]

	def girth(h):
		# the trunk's half breadth and half depth h inches up the back
		return np.interp(h, fine, profile[:, 0]), np.interp(h, fine, profile[:, 1])

	def trunk(p):
		rel = p - base
		h, out, side = rel @ up, rel @ ahead, rel @ port
		half, depth = girth(h)
		u, v = side / half, (out - form["behind"] - depth) / depth
		size = (np.abs(u) ** form["power"] + np.abs(v) ** form["power"]) ** (1.0 / form["power"])
		reach = np.hypot(side, out - form["behind"] - depth)
		flat = reach - reach / np.maximum(size, 1e-9)
		return np.maximum(flat, np.maximum(rows[0][0] - h, h - rows[-1][0]))

	# the grips his hands hold: the stick's (in the cockpit photos' solve's
	# frame) and the throttles', where they rest
	solved = cockpit.Frame(panel.get("registration"))
	low, high = solved.at(*panel["stick"]["neck"]), solved.at(*panel["stick"]["top"])
	stick = np.array(low.lerp(high, gear["glove"]["stick"])) / INCH
	post = np.array((high - low).normalized())
	throttle = cockpit.rested(c, ("throttle_left", "throttle_right"))
	tops = sorted(throttle, key=lambda q: -q.z)[: max(1, len(throttle) // 8)]
	lever = np.array(sum(tops, Vector()) / len(tops)) / INCH
	arm = fields["arm"]
	upper, fore = body["shoulderelbowlength"], body["forearmcenterofgriplength"]
	arms = []   # each arm's shoulder, elbow and wrist
	for side, grip in ((1, stick), (-1, lever)):
		shoulder = torso(acromion - arm["drop"], arm["ahead"], side * (across - arm["inboard"]))
		bend = np.array(cockpit.two_bone(Vector(shoulder), Vector(grip), upper, fore, Vector((-0.2, -side * arm["splay"], -1.0))))
		wrist = bend + (grip - bend) * (1 - arm["wrist"] / np.linalg.norm(grip - bend))
		arms.append((shoulder, bend, wrist, grip))
	leg = fields["leg"]
	pedals = panel["pedals"]["plate"]
	thigh, shin = body["buttockkneelength"] - body["buttockdepth"] * 0.55, body["tibialheight"] - body["lateralmalleolusheight"]
	limbs = []   # each leg's hip, knee, ankle and the ball of its foot
	for side in (-1, 1):
		hip = torso(*leg["hip"], side * gear["hips"])
		ball = model(pedals[0], pedals[1], side * pedals[2])
		ankle = ball + np.array([-gear["ankle"][0], 0.0, gear["ankle"][1]])
		knee = np.array(cockpit.two_bone(Vector(hip), Vector(ankle), thigh, shin, Vector((0, -side * leg["splay"], 1))))
		limbs.append((hip, knee, ankle, ball))

	def creased(q):
		# folds in cloth: soft ridges, 0 to 1, along the noise's zero lines
		return (1.0 - np.minimum(np.abs(cockpit.noise(q, 1.0, 7)) * 1.6, 1.0)) ** 2

	def folded(p, joints, lengths, fold):
		# how far the cloth over a limb stands out in folds: ridges across
		# it, running a little round it, deepest where it bends and at its end
		(a, b, c_), (one, two) = joints, lengths
		first, second = b - a, c_ - b
		s = np.clip((p - a) @ first / one ** 2, 0.0, 1.0)
		t = np.clip((p - b) @ second / two ** 2, 0.0, 1.0)
		near, far = p - a - s[:, None] * first, p - b - t[:, None] * second
		lower = np.linalg.norm(far, axis=1) < np.linalg.norm(near, axis=1)
		radial = np.where(lower[:, None], far, near)
		radial /= np.maximum(np.linalg.norm(radial, axis=1), 1e-9)[:, None]
		reach = np.where(lower, one + t * two, s * one)
		amount = np.interp(reach, [0.0, one * 0.55, one, one + two * 0.45, one + two * 0.8, one + two], fold["share"])
		q = np.stack([reach / fold["pitch"] + fold["skew"] * radial[:, 1], radial[:, 1] * fold["round"] + 7.3, radial[:, 2] * fold["round"] + a[1]], 1)
		return fold["depth"] * amount * (creased(q) + 0.5 * creased(q * 1.9 + 11.0) - 0.45)

	def limb(p, joints, radii, fold):
		# a sleeve or a trouser leg: two tapering bodies joined at the bend
		a, b, c_ = joints
		middle = (a + b) / 2
		out = joined(capsule(p, a, middle, radii[0], radii[1]), capsule(p, middle, b, radii[1], radii[2]), 0.3)
		low_ = (b + c_) / 2
		out = joined(out, joined(capsule(p, b, low_, radii[2], radii[3]), capsule(p, low_, c_, radii[3], radii[4]), 0.3), 0.6)
		return out - folded(p, joints, (np.linalg.norm(b - a), np.linalg.norm(c_ - b)), fold)

	ring = lambda name: body[name] / (2 * math.pi) + suit
	sleeve = [ring("bicepscircumferenceflexed") + arm["deltoid"], ring("bicepscircumferenceflexed"), arm["elbow"] + suit, ring("forearmcircumferenceflexed"), ring("wristcircumference") + arm["cuff"]]
	trouser = [ring("thighcircumference"), (ring("thighcircumference") + ring("lowerthighcircumference")) / 2, ring("lowerthighcircumference"), ring("calfcircumference"), ring("anklecircumference") + leg["cuff"]]

	def sleeves(p):
		return np.minimum(*[limb(p, joints[:3], sleeve, arm["fold"]) for joints in arms])

	def trousers(p):
		return np.minimum(*[limb(p, joints[:3], trouser, leg["fold"]) for joints in limbs])

	def clothed(p):
		# the flight suit: the trunk, the sleeves and the trouser legs
		return joined(joined(trunk(p), sleeves(p), arm["blend"]), trousers(p), leg["blend"])

	corners = np.array([q for joints in [*arms, *limbs] for q in joints[:3]] + [torso(rows[0][0], 0.0), torso(rows[-1][0], 11.0)])
	low, high = corners.min(0) - 4.5, corners.max(0) + 4.5
	mesh = fields["mesh"]
	add("suit", meshed(clothed, low, high, *mesh["suit"]), "suit")

	# ---- the survival vest over the chest ----
	vest = gear["vest"]
	yoke = torso(acromion + form["neck"], vest["neck"][1])

	def vested(p):
		rel = p - base
		h = rel @ up
		out = trunk(p) - vest["thick"]
		out = common(out, vest["hem"] - h, vest["round"])
		holes = np.minimum(*[capsule(p, joints[0], joints[1], vest["hole"], vest["hole"]) for joints in arms])
		out = common(out, -holes, vest["round"])
		opening = capsule(p, torso(acromion - vest["neck"][2], vest["neck"][1] + vest["neck"][3]), yoke, vest["neck"][0], vest["neck"][0])
		return common(out, -opening, vest["round"])
	add("vest", meshed(vested, torso(0.0, -3.0) - [8.0, 12.0, 0.0], torso(acromion + 4.0, 13.0) + [8.0, 12.0, 0.0], *mesh["vest"]), "vest")

	def worn(p):
		return np.minimum(clothed(p), vested(p))

	def on_vest(h, turn, field=worn, lift=0.0):
		# a point on the vest's front h inches up the back, turn degrees round
		# from straight ahead (+ to starboard), with the surface's outward
		# direction there, and its right (as one facing it sees) and up
		half, depth = girth(h)
		t = math.radians(turn)
		start = torso(h, form["behind"] + float(depth) + (float(depth) + 1.0) * math.cos(t), (float(half) + 1.0) * math.sin(t))
		p, n = draped(field, start[None], lift)
		rise = up - n[0] * (up @ n[0])
		rise /= np.linalg.norm(rise)
		return p[0], n[0], np.cross(rise, n[0]), rise

	flaps = []   # each flapped pouch's seam under its flap, across its front
	for h, turn, size, corner, finish, flap in vest["pouches"]:
		p, n, right, rise = on_vest(h, turn)
		add("pouch", lofted(block(p - n * 0.3, right, rise, n, (size[0], size[1], size[2] + 0.3), corner)), finish)
		if flap:
			out, top = size[2] + 0.02, size[1] / 2 - flap
			flaps.append(np.array([p + right * (size[0] / 2 * u) + rise * top + n * out for u in (-0.98, -0.5, 0.0, 0.5, 0.98)]))

	# ---- the flotation collar: round behind the neck, over the shoulders
	# and down the chest in two flat lobes ----
	collar = gear["collar"]
	half_path = [torso(*q) for q in collar["path"]]
	whole = [2 * torso(q[0], q[1]) - torso(*q) for q in reversed(collar["path"][1:])] + half_path   # the left mirrored from the right
	path = spline(whole, collar["step"])
	path, _ = draped(worn, path, collar["thick"] / 2)
	for _ in range(collar["smooth"]):
		path[1:-1] = (path[:-2] + 2 * path[1:-1] + path[2:]) / 4
	path, normals = draped(worn, path, collar["thick"] / 2, pull=False)
	normals = settled(normals, collar["smooth"])
	share = np.abs(np.linspace(-1.0, 1.0, len(path)))
	widths = np.interp(share, *zip(*collar["width"]))
	thick = np.interp(share, *zip(*collar["puff"])) * collar["thick"]
	add("collar", lofted(ribbon(path, normals, [pillow(w, d, collar["sides"]) for w, d in zip(widths, thick)])), "collar")
	run = np.cross(normals, along(path))
	run /= np.linalg.norm(run, axis=1)[:, None]
	inner = share < collar["zip"][1]
	edges = [np.array([p + r * (s * w * 0.47) + n * (d * 0.28) for p, r, n, w, d in zip(path[inner], run[inner], normals[inner], widths[inner], thick[inner])]) for s in (-1, 1)]

	lobes = {"path": path, "axes": (run, normals, np.cross(run, normals)), "half": (widths / 2, thick / 2)}

	def gowned(p):
		# the suit, the vest and the collar over them, for what lies on them:
		# the collar's section at the place on its path nearest the point
		at = np.argmin(np.sum((p[:, None] - lobes["path"]) ** 2, axis=2), axis=1)
		across, out, past = (np.sum((p - lobes["path"][at]) * axis[at], axis=1) for axis in lobes["axes"])
		wide, deep = (half[at] for half in lobes["half"])
		size = np.maximum((np.abs(across / wide) ** 2.6 + np.abs(out / deep) ** 2.6) ** (1 / 2.6), 1e-6)
		reach = np.hypot(across, out)
		return np.minimum(worn(p), np.maximum(reach - reach / size, np.abs(past) - collar["step"]))

	# ---- the torso harness, its risers and the lap belt ----
	webbing = gear["harness"]
	routes = []   # each strap's draped line and how far its underside stands off what it lies on
	box, pad = seat["headbox"], seat["headbox"]["headrest"]
	lower, higher = box["front"] if isinstance(box["front"], list) else (box["front"], box["front"])
	face = [(lower - pad["thickness"], box["bottom"]), (higher - pad["thickness"], box["top"]), (box["back"], box["top"]), (box["back"], box["bottom"])]

	def seated(p):
		# what the risers lie on: him, and the headbox with its headrest
		origin = cockpit.ORIGIN
		return np.minimum(gowned(p), polygon(origin["station"] - p[:, 0], p[:, 2] + origin["waterline"], face))

	def placed(q, side):
		return torso(q[0], q[1], side * q[2]) if len(q) == 3 else model(q[1], q[2], side * q[3])   # a point off the back pad, or ["jet", FS, WL, BL]
	for name, item in sorted(webbing["straps"].items()):
		for side in ((-1, 1) if item.get("pair", True) else (1,)):
			line = spline([placed(q, side) for q in item["path"]], webbing["step"])
			under = seated if item.get("seat") else gowned
			line, n = draped(under, line, webbing["off"], pull=item.get("pull", False))
			line = spaced(line, webbing["step"])
			line, n = draped(under, line, webbing["off"], pull=False, rounds=4)
			n = settled(n, item.get("smooth", 2))
			routes.append((line, item["thick"]))
			add("strap", lofted(ribbon(line, n, [strap(item["width"], item["thick"])] * len(line))), item["finish"])
	for q, turn, size, corner, finish in webbing["fittings"]:
		for side in (-1, 1):
			p, n = draped(gowned, torso(q[0], q[1], side * q[2])[None], webbing["lift"])
			n = n[0]
			rise = up - n * (up @ n)
			rise /= np.linalg.norm(rise)
			right = np.cross(rise, n)
			a = math.radians(turn * side)
			add("fitting", lofted(block(p[0], right * math.cos(a) + rise * math.sin(a), rise * math.cos(a) - right * math.sin(a), n, size, corner)), finish)

	# ---- the head, the helmet and what it carries ----
	seen = facts["cockpit"]["helmet"]

	def head(q, side=0.0):
		# a point of the helmet's side view: inches ahead of its back and
		# under its top, and to starboard
		return model(seen["back"] - q[0], seen["top"] - q[1], side)
	helmet = gear["helmet"]
	centre = head(helmet["centre"])
	front, back, half, top = helmet["axes"]

	def dome(q, scale=1.0):
		# the shell's plan at a height: how far its section is drawn in, the
		# sides under its middle falling in more slowly than its crown
		rise = q - centre[2]
		return np.sqrt(np.maximum(1.0 - (np.where(rise > 0, rise, rise * helmet["drop"]) / top) ** 2, 0.0)) * scale

	def shell(p):
		q = p - centre
		q[:, 0] *= np.where(q[:, 0] > 0, back / front, 1.0)
		q[:, 2] *= np.where(q[:, 2] > 0, 1.0, helmet["drop"])
		return ellipsoid(q, np.zeros(3), np.array([back, half, top]))

	# the shell's edge: from the middle of the brow down before the ears,
	# round under them and up to the middle of the nape
	edge = spline([[*q, 0.0] for q in helmet["edge"]], 0.12)[:, :2]
	rim = []
	for k, q in enumerate(edge):
		x, z = head(q)[0], head(q)[2]
		drawn = float(dome(np.array(z)))
		reach = (front if x > centre[0] else back) * drawn
		rim.append([z, math.acos(min(1.0, max(-1.0, (x - centre[0]) / reach)))])
	rim = np.array(rim)
	rim[0, 1], rim[-1, 1] = 0.0, math.pi

	def skin(z, turn, out=0.0):
		# a point on the shell at a height and a turn from straight ahead to port
		drawn = float(dome(np.array(z)))
		x = (front if turn < math.pi / 2 else back) * drawn * math.cos(turn)
		p = np.array([centre[0] + x, centre[1] + half * drawn * math.sin(turn), z])
		return p if not out else p + sloped(shell, p[None])[0] * out
	line = spaced(np.array([skin(z, turn) for z, turn in rim]), helmet["step"])
	loop = np.concatenate([line, (line * [1.0, -1.0, 1.0])[-2:0:-1]])   # round the port side to the nape and back to starboard
	columns = []
	for q in loop:
		z = min(max((q[2] - centre[2]) / top * (1.0 if q[2] > centre[2] else helmet["drop"]), -1.0), 1.0)
		low_ = math.asin(z)
		x = (q[0] - centre[0]) / (front if q[0] > centre[0] else back)
		columns.append((low_, math.atan2((q[1] - centre[1]) / half, x)))
	levels, n = helmet["levels"], len(columns)
	vertices = []
	for i in range(levels):
		for low_, turn in columns:
			phi = low_ + (math.pi / 2 - low_) * i / levels
			rise = top * math.sin(phi)
			x = math.cos(phi) * math.cos(turn)
			vertices.append(centre + np.array([x * (front if x > 0 else back), math.cos(phi) * math.sin(turn) * half, rise if rise > 0 else rise / helmet["drop"]]))
	vertices += [centre + [0.0, 0.0, top], centre + [0.0, 0.0, 0.0]]
	faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(levels - 1) for k in range(n)]
	faces += [((levels - 1) * n + k, (levels - 1) * n + (k + 1) % n, levels * n) for k in range(n)] + [((k + 1) % n, k, levels * n + 1) for k in range(n)]
	add("helmet", (vertices, faces), "helmet")
	roll = np.concatenate([loop, loop[:2]])
	add("roll", lofted(tube(roll, [helmet["roll"]] * len(roll), 8)), "roll")
	# the head in it, and the pads that hold it either side of the face
	skull = fields["head"]

	def bare(p):
		out = np.full(len(p), np.inf)
		for (q, side), axes in skull["bodies"]:
			for s in ((1, -1) if side else (1,)):
				out = joined(out, ellipsoid(p, head(q, side * s), np.array(axes)), skull["blend"]) if np.isfinite(out).all() else ellipsoid(p, head(q, side * s), np.array(axes))
		lower, higher = torso(*skull["neck"][0]), head(skull["neck"][1])
		return joined(out, capsule(p, lower, higher, skull["neck"][2], skull["neck"][3]), skull["blend"])
	add("head", meshed(bare, centre - [7.0, 6.0, 12.0], centre + [9.0, 6.0, 7.0], *mesh["head"]), "skin")

	def padded(p):
		out = np.full(len(p), np.inf)
		for s in (-1, 1):
			out = np.minimum(out, ellipsoid(p, head(helmet["pads"]["at"], s * helmet["pads"]["side"]), np.array(helmet["pads"]["axes"]), 2.6))
		return out
	add("pads", meshed(padded, centre - [7.0, 6.0, 8.0], centre + [7.0, 6.0, 5.0], *mesh["pads"]), "roll")

	# the sight: its housing round the shell's top and sides to the knobs, its
	# side view an outline, and its display unit on out over the brow, whose
	# plan at each height is the visor's own drawn wider, down to its lip
	sight, visor = gear["sight"], gear["visor"]
	outline = [tuple(q) for q in sight["outline"]]
	hinge = head([visor["hinge"], 0.0])[0]
	unit = sight["unit"]
	lip = np.array(unit["lip"])          # [ahead of the helmet's back, under its top], the side view of its lower edge
	face = [(lip[0, 0], 0.0), (lip[-1, 0], 0.0), *[tuple(q) for q in lip[::-1]]]

	def plan(under, given):
		# how far ahead of the hinge and to a side a part of the sight reaches
		# at a height (inches under the helmet's top)
		front, wide = np.array(given["front"]), np.array(given["half"])
		return np.interp(under, front[:, 1], front[:, 0]) - visor["hinge"], np.interp(under, wide[:, 0], wide[:, 1])

	def brow(p):
		under = seen["top"] - (p[:, 2] + cockpit.ORIGIN["waterline"])
		reach, side = (np.maximum(q, 0.05) for q in plan(under, unit))
		out = (np.maximum(p[:, 0] - hinge, 0.0) / reach) ** visor["power"] + (np.abs(p[:, 1]) / side) ** visor["power"]
		out = (out ** (1 / visor["power"]) - 1.0) * np.minimum(reach, side)
		return common(out, polygon(p[:, 0] - hinge + visor["hinge"], under, face), unit["round"])

	def housing(p):
		out = ellipsoid(p, head(sight["centre"]), np.array(sight["axes"]), sight["power"])
		side = polygon(seen["back"] - (cockpit.ORIGIN["station"] - p[:, 0]), seen["top"] - (p[:, 2] + cockpit.ORIGIN["waterline"]), outline)
		return joined(common(out, side, sight["round"]), brow(p), unit["blend"])
	add("sight", meshed(housing, centre - [6.0, 7.0, 4.0], centre + [9.0, 7.0, 8.0], *mesh["sight"]), "sight")
	saddle, n = draped(housing, spline([head(q) for q in sight["cover"]["path"]], 0.35), -0.05)
	n = np.stack([n[:, 0], np.zeros(len(n)), n[:, 2]], 1)
	saddle[:, 1] = 0.0
	widths = np.interp(np.linspace(0, 1, len(saddle)), np.linspace(0, 1, len(sight["cover"]["width"])), sight["cover"]["width"])
	add("cover", lofted(ribbon(saddle, n / np.linalg.norm(n, axis=1)[:, None], [strap(w, sight["cover"]["thick"]) for w in widths])), "rubber")

	latch = unit["latch"]
	tilt = math.radians(latch["tilt"])
	out, rise = np.array([math.cos(tilt), 0.0, math.sin(tilt)]), np.array([-math.sin(tilt), 0.0, math.cos(tilt)])
	add("latch", lofted(block(head(latch["at"]), np.array([0.0, 1.0, 0.0]), rise, out, latch["size"], latch["corner"])), "rubber")

	# the visor, down: a bowl round the face from its hem, notched over the
	# nose, up inside the display unit's lip, its plan at each height its
	# own; and the foam that seals it to the lip, a dark band under the lip
	hem = np.array(visor["bottom"])      # [turn from straight ahead (degrees), under the helmet's top]

	def glass(under, turn, lift):
		reach, side = plan(under, visor)
		angle = math.radians(abs(turn) * 90.0)
		x, y = (reach + lift) * max(math.cos(angle), 0.0) ** (2 / visor["power"]), (side + lift) * math.sin(angle) ** (2 / visor["power"])
		return np.array([hinge + x, math.copysign(y, turn), head([0.0, under])[2]])

	def rim(turn):
		# the lip's height over the visor at a turn
		ahead = glass(lip[-1, 1], turn, 0.0)[0] - hinge + visor["hinge"]
		return float(np.interp(ahead, lip[:, 0], lip[:, 1]))

	def bowl(low, high, outer, inner, levels):
		# a shell round the face between two heights at each turn, its outer
		# and inner faces off the visor's surface
		rings = []
		for k in range(visor["turns"] + 1):
			turn = -1.0 + 2.0 * k / visor["turns"]
			heights = [low(turn) + (high(turn) - low(turn)) * i / levels for i in range(levels + 1)]
			rings.append([glass(h, turn, outer) for h in heights] + [glass(h, turn, inner) for h in heights[::-1]])
		return lofted(rings[::-1])
	add("visor", bowl(lambda t: float(np.interp(abs(t) * 90.0, hem[:, 0], hem[:, 1])), lambda t: rim(t) - visor["tuck"], 0.0, -visor["thick"], visor["levels"]), "visor")
	deep, thick = unit["foam"]
	add("foam", bowl(lambda t: rim(t) + deep, lambda t: rim(t) - visor["tuck"], thick, -visor["thick"] / 2, 1), "rubber")

	# the visor's knobs, the mask's receivers and the strap's clips on the shell
	for s in (-1, 1):
		away = np.array([0.0, -s, 0.0])
		knob = sight["knob"]
		add("knob", lofted(button(head(knob["at"], s * knob["from"]), away, knob["radius"], knob["to"] - knob["from"], 20, (10, knob["cut"]))), "rubber")
		add("knob", lofted(button(head(knob["at"], s * knob["to"]), away, knob["radius"] * 0.35, 0.08, 10)), "sight")
		for q, size, corner, finish in helmet["fittings"]:
			spot = head(q, s * half)
			p, n = draped(shell, spot[None], 0.0)
			n = n[0]
			rise = np.array([0.0, 0.0, 1.0]) - n * n[2]
			rise /= np.linalg.norm(rise)
			add("fitting", lofted(block(p[0] - n * 0.1, np.cross(rise, n), rise, n, (size[0], size[1], size[2] + 0.1), corner)), finish)

	# ---- the oxygen mask, its straps and its hose, and the helmet's cord ----
	mask = gear["mask"]

	def muzzle(p):
		out = ellipsoid(p, head(mask["cup"]["at"]), np.array(mask["cup"]["axes"]), 2.3)
		a, b, first, last = mask["nose"]
		out = joined(out, capsule(p, head(a), head(b), first, last), 0.6)
		a, b = mask["valve"]
		return joined(out, capsule(p, head(a), head(b), mask["radius"], mask["radius"]), 0.25)
	room = (centre - [2.0, 4.0, 9.0], centre + [10.0, 4.0, 3.0])
	add("mask", meshed(muzzle, *room, *mesh["mask"]), "mask")

	def bridge(p):
		# the hard shell over the mask's nose, standing on it
		side = polygon(seen["back"] - (cockpit.ORIGIN["station"] - p[:, 0]), seen["top"] - (p[:, 2] + cockpit.ORIGIN["waterline"]), [tuple(q) for q in mask["shell"]["outline"]])
		out = common(muzzle(p) - mask["shell"]["thick"], side, 0.12)
		return common(out, np.abs(p[:, 1]) - mask["shell"]["half"], 0.25)
	add("bridge", meshed(bridge, *room, *mesh["bridge"]), "muzzle")
	for s in (-1, 1):
		q, radius, depth = mask["port"]
		p, n = draped(muzzle, head(q, s * 1.6)[None], 0.0)
		add("port", lofted(button(p[0] - n[0] * 0.15, n[0], radius, depth + 0.15, 12)), "rubber")
		line = spline([head(a, s * b) for a, b in mask["strap"]["path"]], 0.5)
		line, n = draped(lambda p: np.minimum(np.minimum(shell(p), muzzle(p)), bare(p)), line, 0.03, pull=False)
		add("strap", lofted(ribbon(line, n, [strap(mask["strap"]["width"], 0.1)] * len(line))), "rubber")
	chin = spline([head(q, b) for q, b in helmet["chin"]] , 0.5)
	chin = np.concatenate([chin, (chin * [1.0, -1.0, 1.0])[-2::-1]])
	chin, n = draped(lambda p: np.minimum(bare(p), muzzle(p)), chin, 0.03, pull=False)
	add("strap", lofted(ribbon(chin, n, [strap(helmet["strap"], 0.12)] * len(chin))), "rubber")
	hose = gear["hose"]
	mouth = head(hose["mouth"])
	line = spline([mouth, *[torso(*q) for q in hose["path"]]], 0.25)
	line, _ = draped(gowned, line, hose["radius"] + 0.05, pull=False)
	add("hose", lofted(ringed(line, hose["radius"], hose["rib"], hose["pitch"])), "hose")
	routes.append((line[int(len(line) * 0.2):], hose["radius"]))
	end, run = line[-1], along(line)[-1]
	add("regulator", lofted(tube(np.array([end - run * 0.4, end - run * 0.38, end + run * hose["end"][1]]), [hose["end"][0] * 0.8, hose["end"][0], hose["end"][0]], 12)), "rubber")
	supply = hose["supply"]
	line = spline([end + run * hose["end"][1], *[torso(*q) for q in supply["path"]]], 0.6)
	line, _ = draped(gowned, line, supply["radius"], pull=False)
	add("supply", lofted(tube(line, [supply["radius"]] * len(line), 8)), "webbing")
	cord = gear["cord"]
	line = spline([head(cord["from"][0], -cord["from"][1]), *[torso(*q) for q in cord["path"]]], 0.25)
	line, _ = draped(lambda p: np.minimum(gowned(p), shell(p) - 0.2), line, cord["radius"], pull=False)
	add("cord", lofted(ringed(line, cord["radius"], cord["rib"], cord["pitch"], 6)), "rubber")

	# ---- the gloves and the boots ----
	glove = gear["glove"]
	sticks = ((arms[0], post, 1), (arms[1], np.array([0.0, 1.0, 0.0]), -1))
	for (shoulder, bend, wrist, grip), axis, side in sticks:
		fist = gripped(glove, bend, wrist, grip, axis, side, body)
		add("glove", meshed(fist, np.minimum(wrist, grip) - 4.5, np.maximum(wrist, grip) + 4.5, *mesh["glove"]), "glove")
	boot = gear["boot"]
	foot_, ball_ = body["footlength"], body["balloffootlength"]
	for hip, knee, ankle, ball in limbs:
		heel = ankle + np.array([-boot["heel"][0], 0.0, -gear["ankle"][1] * boot["heel"][1]])
		toe = ball + np.array([foot_ - ball_ + 0.4, 0.0, boot["toe"]])
		shaft = ankle + (knee - ankle) / np.linalg.norm(knee - ankle) * boot["shaft"]

		def shod(p):
			wide = body["footbreadthhorizontal"] / 2
			out = joined(capsule(p, heel, ball, 1.5, wide - 0.1), capsule(p, ball, toe, wide - 0.1, 1.15), 0.5)
			return joined(out, capsule(p, shaft, ankle, ring("anklecircumference") + 0.25, 1.9), 1.2)
		add("boot", meshed(shod, np.minimum(np.minimum(heel, toe), shaft) - 4.0, np.maximum(np.maximum(heel, toe), shaft) + 4.0, *mesh["boot"]), "boot")

	# ---- the seams, zips and webbing rows the paint draws ----
	lines = stitching(gear["seams"], {"torso": torso, "girth": girth, "vested": vested, "clothed": clothed, "arms": arms, "limbs": limbs,
		"sleeve": sleeve, "trouser": trouser, "form": form, "acromion": acromion, "waist": waist}, edges, flaps)
	trees = {}
	for name in {part for _, _, part in lines}:
		first = index[name]
		same = [p for p in pieces[first:] if p[2] == pieces[first][2]] if name == "pouch" else [pieces[first]]
		vs, fs = [], []
		for v, f, _ in same:
			fs += [tuple(i + len(vs) for i in q) for q in f]
			vs += v
		trees[name] = BVHTree.FromPolygons(vs, fs)
	laid = [(kind, [Vector(p) * INCH for p in unbroken]) for kind, points, part in lines
		for unbroken in runs(np.array([trees[part].find_nearest(Vector(p) * INCH)[0] for p in points]) / INCH)]
	eye = head(skull["eye"])
	return pieces, {"seat reference": reference, "eye": Vector(eye) * INCH, "stick": Vector(stick) * INCH, "throttle": Vector(lever) * INCH, "seams": laid,
		"parts": index, "harness": [([Vector(p) * INCH for p in line], lift) for line, lift in routes],
		"acromion": (across, acromion), "arms": [[Vector(p) * INCH for p in joints] for joints in arms], "hips": Vector(torso(*leg["hip"])) * INCH}


def gripped(glove, bend, wrist, grip, axis, side, body):
	# a gloved hand closed round a grip: the palm behind and outboard of it,
	# four fingers curled round its front, the thumb round the other way.
	# axis: the grip's, the forefinger's end of the hand along it
	axis = axis / np.linalg.norm(axis)
	if side < 0:
		axis = -axis   # the left hand lies over the throttles, its forefinger inboard
	arm = (wrist - grip) / np.linalg.norm(wrist - grip)
	behind = arm - axis * (arm @ axis)
	behind /= np.linalg.norm(behind)
	outward = np.cross(axis, behind) * (1 if side > 0 else -1)
	if side > 0 and outward[1] > 0 or side < 0 and outward[2] < 0:
		outward = -outward
	span, radius = body["handbreadth"], glove["radius"]
	reach = glove["reach"]

	def spot(turn, high, out):
		# round the grip: turn degrees from behind it through its outward side
		t = math.radians(turn)
		return grip + (behind * math.cos(t) + outward * math.sin(t)) * out + axis * high
	fingers = []
	for k in range(4):
		high = span * (0.375 - 0.25 * k)
		curl = [spot(turn, high, reach + (0.12 if turn < 60 else 0.0)) for turn in glove["fingers"][k]]
		fingers.append(curl)
	thumb = [spot(turn, high, reach + 0.05) for turn, high in glove["thumb"]]
	palm = [spot(glove["palm"][0], span * h, reach + 0.1) for h in (0.3, -0.3)]

	def fist(p):
		out = capsule(p, palm[0], palm[1], glove["palm"][1], glove["palm"][1] * 0.95)
		out = joined(out, capsule(p, (palm[0] + palm[1]) / 2, wrist, glove["palm"][1], glove["cuff"][0]), 0.7)
		out = joined(out, capsule(p, wrist, wrist + (bend - wrist) / np.linalg.norm(bend - wrist) * glove["cuff"][2], glove["cuff"][0], glove["cuff"][1]), 0.3)
		for curl in [*fingers, thumb]:
			one = np.full(len(p), np.inf)
			size = radius * (1.1 if curl is thumb else 1.0)
			for a, b in zip(curl, curl[1:]):
				one = np.minimum(one, capsule(p, a, b, size, size * 0.96))
			out = joined(out, one, 0.18)
		return out
	return fist


def stitching(spec, given, edges, flaps, step=0.25):
	# The seams, zips and webbing rows build.py paints on his clothes
	# (layout.pilot gear seams), [(kind, points (inches), part)], each on or by
	# the surface of its part: the vest's hem, zip and rows of webbing, the
	# flaps of its pouches, the flotation collar's zip, the sleeves' and
	# trouser legs' seams, cuffs and pockets
	torso, girth, form = given["torso"], given["girth"], given["form"]
	out = []

	def round_(h, turn):
		half, depth = girth(h)
		t = math.radians(turn)
		return torso(h, form["behind"] + float(depth) * (1 + 1.1 * math.cos(t)), float(half) * 1.1 * math.sin(t))

	def lay(kind, points, field, part):
		points, _ = draped(field, spaced(np.array(points), step), 0.0)
		for unbroken in runs(points):
			out.append((kind, spaced(unbroken, step), part))
	vested, clothed = given["vested"], given["clothed"]
	low, high = spec["rows"]["from"], spec["rows"]["to"]
	for h in np.arange(low, high + 1e-6, spec["rows"]["pitch"]):
		for a, b in spec["rows"]["sweeps"]:
			lay("row", [round_(h, a + (b - a) * k / 24) for k in range(25)], vested, "vest")
	lay("zip", [round_(h, 0.0) for h in np.linspace(*spec["zip"], 30)], vested, "vest")
	for points in edges:
		out.append(("zip", spaced(points, step), "collar"))
	for points in flaps:
		out.append(("seam", spaced(points, step), "pouch"))

	def seams(joints, radii, item, inward):
		# along and round one limb: its cuff, the seams down its length, and
		# its pocket
		a, b, c = joints[:3]
		knots = np.array([a, (a + b) / 2, b, (b + c) / 2, c])

		def spot(share, turn):
			# share of the limb's length from its root (1 at the bend, 2 at
			# its end), turn degrees round it from its outboard side to its top
			first, second = (a, b) if share <= 1 else (b, c)
			axis = (second - first) / np.linalg.norm(second - first)
			t = share if share <= 1 else share - 1
			side = np.array([0.0, inward, 0.0])
			side = side - axis * (side @ axis)
			side /= np.linalg.norm(side)
			over = np.cross(axis, side)
			if over[2] < 0:
				over = -over
			radius = np.interp(share * 2, range(5), radii)
			return first + (second - first) * t + (side * math.cos(math.radians(turn)) + over * math.sin(math.radians(turn))) * radius
		for share in item["round"]:
			lay("seam", [spot(share, turn) for turn in range(0, 361, 15)], clothed, "suit")
		for turn, start, end in item["along"]:
			lay("seam", [spot(share, turn) for share in np.linspace(start, end, 40)], clothed, "suit")
		for start, end, first, last, zip_ in item["pockets"]:
			lay("seam", [spot(start, first), spot(end, first), spot(end, last), spot(start, last), spot(start, first)], clothed, "suit")
			if zip_:
				lay("zip", [spot(start + (end - start) * zip_, first + (last - first) * t) for t in (0.08, 0.5, 0.92)], clothed, "suit")
	for joints, inward in zip(given["arms"], (-1, 1)):
		seams(joints, given["sleeve"], spec["sleeve"], inward)
	for joints, inward in zip(given["limbs"], (1, -1)):
		seams(joints, given["trouser"], spec["trouser"], inward)
	return out
