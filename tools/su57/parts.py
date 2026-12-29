# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Su-57's nodes: the faces each wears and the hinge it turns on, laid out
# from airframe.py's shape in the working frame. numpy only, so the whole
# aircraft can be drawn and measured without Blender; build.py exports it.
import math, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import airframe as shape  # noqa: E402
import bays  # noqa: E402
import details  # noqa: E402
import gear  # noqa: E402
import nozzles  # noqa: E402
from mesh import Part, beyond, cut, fan, fill, flat, grid, mirror, pierced, strip, threaded, turn, unit  # noqa: E402
from solids import box, edges, inward, lathe, plate, rim, rod  # noqa: E402

GAP = 0.006      # between a moving surface's skin and the skin beside it
UP, DOWN = np.array([0, 0, 1.0]), np.array([0, 0, -1.0])


class Node:
	# A part of the model: its faces, the point it turns about and the axis it turns
	# about or slides along, both in the working frame, positive as the contract has
	# it. drive and keys: what moves it, and how far at each input
	def __init__(self, pivot=(0, 0, 0), axis=None, parent=None, motion="rotate", drive=None, keys=None):
		self.part, self.pivot, self.axis, self.parent = Part(), np.array(pivot, float), None if axis is None else unit(axis), parent
		self.motion, self.drive, self.keys = motion, drive, keys

	def moved(self, points, value):
		# Points carried by this joint alone, at an angle or a distance
		return points + self.axis * value if self.motion == "slide" else turn(points, self.pivot, self.axis, value)

	def value(self, given):
		# How far this joint stands, for {drive: input}
		if self.drive not in given:
			return 0.0
		return given[self.drive] if self.keys is None else float(np.interp(given[self.drive], *np.array(self.keys).T))


def spaced(*runs):
	# Stations: (start, end, step) runs joined
	out = [np.linspace(a, b, max(2, int(math.ceil((b - a) / step - 1e-9)) + 1)) for a, b, step in runs]
	return np.unique(np.round(np.concatenate(out), 6))


def pair(nodes, name, node, same=False):
	# A node on the starboard side and its mirror image to port. name: with "right" in
	# it, or it goes last. same: positive turns both the same way, not mirrored
	port = lambda n: None if n is None else n.replace("right", "left")
	flip = np.array([1, -1, 1]) if node.motion == "slide" else np.array([-1, 1, -1])
	other = Node(node.pivot * [1, -1, 1], None if node.axis is None else node.axis * flip * (-1 if same else 1), port(node.parent), node.motion, port(node.drive), node.keys)
	for label, faces, finish in node.part.patches:
		other.part.add(label, mirror(faces), finish)
	name = name if "right" in name else name + "_right"
	nodes[name], nodes[port(name)] = node, other


# --- flying surfaces ----------------------------------------------------------------
CHORDS = np.unique(np.concatenate([0.3 * (1 - np.cos(np.linspace(0, math.pi / 2, 15))), np.linspace(0.3, 1, 15)]))   # shares of the chord, closest at the leading edge


def skin(leading, trailing, offsets, height, least=0.002):
	# A surface's whole skin, wrapped from its trailing edge over the top to the
	# leading one and back below. height(station, offset): its middle and half its thickness
	y = np.asarray(offsets, float)[:, None]
	x = np.concatenate([CHORDS[::-1], CHORDS[1:]])[None]
	side = np.concatenate([np.ones(len(CHORDS)), -np.ones(len(CHORDS) - 1)])[None]
	s = leading(y) + (trailing(y) - leading(y)) * x
	middle, half = height(s, np.broadcast_to(y, s.shape))
	p = np.stack(np.broadcast_arrays(s, y, middle + side * np.maximum(half, least * (x > 0.02))), -1)
	inside = p.mean((0, 1))
	faces = grid(p[:, : len(CHORDS)], out=UP) + grid(p[:, len(CHORDS) - 1:], out=DOWN) + strip(p[:, 0], p[:, -1], out=[1, 0, 0])
	return faces, inside


def wall(points, height, out, bulge=0.0, grow=0.0, steps=6):
	# The wall closing a surface along a line seen from above, from its top skin to
	# the bottom one: bowed toward `out` by a share of half its thickness, 1 a half round
	p = np.asarray(points, float)
	middle, half = height(p[:, 0], p[:, 1])
	half = np.maximum(half, 0.002) + grow
	out = unit(np.asarray(out, float))
	a = np.linspace(math.pi / 2, -math.pi / 2, (steps if bulge else 1) + 1)
	rows = [np.concatenate([p + out * (half * math.cos(q) * abs(bulge))[:, None] * np.sign(bulge or 1), (middle + half * math.sin(q))[:, None]], 1) for q in a]
	return grid(np.stack(rows, 1), out=np.append(out, 0))


def line(a, b, count):
	a, b = np.asarray(a, float), np.asarray(b, float)
	return a + (b - a) * np.linspace(0, 1, count)[:, None]


def across(a, b, toward):
	# The direction square to a line seen from above, on the side `toward` lies
	d = np.asarray(b, float) - np.asarray(a, float)
	n = unit(np.array([-d[1], d[0]]))
	return n if n @ (np.asarray(toward, float) - np.asarray(a, float)) > 0 else -n


def drawn(outline, inset):
	# A convex outline drawn in by a distance
	p = np.asarray(outline, float)
	middle = p.mean(0)
	lines = []
	for a, b in zip(p, np.roll(p, -1, 0)):
		n = across(a, b, middle)
		lines.append((n, n @ a + inset))
	return np.array([np.linalg.solve(np.stack([lines[i - 1][0], lines[i][0]]), [lines[i - 1][1], lines[i][1]]) for i in range(len(p))])


def past(outline, corners, distance):
	# An outline with two corners moved fore or aft along the sides they end: the side between
	# them is the surface's own edge, so that nothing is taken off it
	p, q = np.array(outline, float), np.array(outline, float)
	first, last = corners
	for k, other in ((first, first - 1), (last, (last + 1) % len(p))):
		way = q[k] - q[other]
		p[k] += way * abs(distance / way[0])
	return p


def moving(faces, outline, hinge, height, name, sides, ends=(), finish="skin"):
	# A piece cut from a surface's skin: (its faces, the skin left, the walls left in
	# it). outline: its corners from above; hinge: which side it turns on, as the pair
	# of corners; sides: the sides that end against the skin, each a pair of corners;
	# ends: those with no skin beside them, closed on the piece alone
	p = np.asarray(outline, float)
	inside, rest = cut(faces, p, "plan")
	piece, _ = cut(inside, drawn(p, GAP), "plan")
	q, middle = drawn(p, GAP), p.mean(0)
	part, left = Part(), []
	part.add(name, piece, finish)
	for a, b in sides + [hinge] + list(ends):
		turn = (a, b) == hinge
		out = -across(p[a], p[b], middle)
		part.add(f"{name}.wall.{a}", wall(line(q[a], q[b], 24), height, out, 1.0 if turn else 0.0), finish)
		if turn:   # the round edge's own ends
			for k, other in ((a, b), (b, a)):
				arc = lambda c, grow, way: np.concatenate([f for f in wall(line(c[k], c[other], 24)[:2], height, way, 1.0 if grow else -1.0)])
				for corners, grow, way, into in ((q, True, out, part), (p, False, -out, left)):
					near = corners[k]
					rows = arc(corners, grow, way)
					ring = np.unique(np.round(rows[np.linalg.norm((rows[:, :2] - near) @ np.array([[unit(corners[other] - near)[0]], [unit(corners[other] - near)[1]]]), axis=1) < 1e-6][:, :3], 6), axis=0)
					ring = ring[np.argsort(ring[:, 2])]
					face = fill(ring, np.append(unit(near - corners[other]), 0))
					if into is part:
						part.add(f"{name}.end.{k}", face, finish)
					elif any(k in e for e in ends):
						left += face
		if (a, b) not in ends:
			left += wall(line(p[a], p[b], 24), height, -out, -1.0 if turn else 0.0, 0.0)
	return part, rest, left


def wings(nodes):
	height = shape.wing
	c = shape.CORNER
	plan = shape.outlines()
	faces, _ = skin(shape.WING_LEADING, shape.WING_TRAILING, np.linspace(2.85, 7.02, 22), height)
	# the tip's rake, the inner trailing edge and the body's side
	keep = [(c["tip_front"], c["tip_back"], (12, 5)), (c["tip_back"], c["tip_trailing"], (12, 5)), (c["wing_root_trailing"], c["flaperon_inner"], (12, 5))]
	for a, b, toward in keep:
		n = -across(a, b, toward)
		faces, _ = beyond(faces, np.append(n, 0), float(n @ a))
	root = (c["wing_root_leading"], c["wing_root_trailing"])
	n = -across(*root, (12, 5))
	faces, _ = beyond(faces, np.append(n, 0), float(n @ root[0]) + 0.01)
	left = []   # the flap's front corners are taken on the leading edge itself: every photo of them has it drooped
	for name, outline, hinge, sides, ends in (("flap_leading", past(np.array([[float(shape.WING_LEADING(q[1])), q[1]] for q in plan["flap_leading"][:2]] + list(plan["flap_leading"][2:])), (0, 1), -0.05), (2, 3), [(1, 2), (3, 0)], []), ("aileron", past(plan["aileron"], (2, 3), 0.05), (0, 1), [(1, 2)], [(3, 0)]), ("flaperon", past(plan["flaperon"], (1, 2), 0.05), (3, 0), [], [(0, 1), (2, 3)])):
		a, b = outline[hinge[0]], outline[hinge[1]]
		(za,), (zb,) = height(a[:1], a[1:])[0], height(b[:1], b[1:])[0]
		part, faces, walls = moving(faces, outline, hinge, height, name, sides, ends)
		left += walls
		inner, outer = (np.append(a, za), np.append(b, zb)) if a[1] < b[1] else (np.append(b, zb), np.append(a, za))
		node = Node(inner, (outer - inner) * (-1 if name == "flap_leading" else 1), "wing_right", "rotate", {"flap_leading": "slat", "aileron": "aileron.right", "flaperon": "trailing.right"}[name])
		node.part = part
		pair(nodes, name, node)
	body, notch = nodes["body"].part, shape.notch()
	body.add("wing", faces, both=True)
	body.add("wing.recess", left, "dark", both=True)
	for a, b in ((c["tip_front"], c["tip_back"]), (c["tip_back"], c["tip_trailing"]), (c["wing_root_trailing"], notch)):
		out = -across(a, b, (12, 5))
		body.add("wing.edge", wall(line(a, b, 24), height, out, 0.7), both=True)
		if a is c["tip_back"]:   # rounded on round the corner from the edge before it
			(middle,), (half,) = height(a[:1], a[1:])
			ways, up = [unit(before + (out - before) * t) for t in np.linspace(0, 1, 4)], np.linspace(math.pi / 2, -math.pi / 2, 7)
			body.add("wing.edge.corner", grid([[np.append(a + way * half * math.cos(q) * 0.7, middle + half * math.sin(q)) for q in up] for way in ways], out=np.append(before + out, 0)), both=True)
		before = out
		if b is notch:   # its rounded end, beside the flaperon's hinge
			(middle,), (half,) = height(b[:1], b[1:])
			body.add("wing.edge.end", fill([np.append(b + out * half * math.cos(q) * 0.7, middle + half * math.sin(q)) for q in np.linspace(math.pi / 2, -math.pi / 2, 7)], np.append(unit(b - a), 0)), both=True)


def extensions(nodes):
	q, c = np.linspace(0, 1, 26), np.linspace(0, 1, 9)
	q = np.unique(np.append(q, 0.8))
	middle, half = shape.extension(q[:, None], c[None])
	top, low = middle + half[..., None] * UP, middle - half[..., None] * UP
	inner, outer = middle[0, 0], middle[-1, 0]
	node = Node(inner, inner - outer, "body", "rotate", "extension")   # its leading edge down
	part = node.part
	part.add("extension", grid(top, out=UP) + grid(low, out=DOWN))
	aft = np.append(across(inner[:2], outer[:2], (12, 2)), 0)
	a = np.linspace(math.pi / 2, -math.pi / 2, 9)
	barrel = np.stack([middle[:, 0] + half[:, :1] * (math.cos(v) * aft + math.sin(v) * UP) for v in a], 1)
	part.add("extension.barrel", grid(barrel, out=aft))
	part.add("extension.end", strip(top[0], low[0], out=[0, -1, 0], smooth=False))
	pair(nodes, "extension", node)


def tailplanes(nodes):
	front, tip, back, apex = (shape.point(f"tailplane_{n}_right", "flying") for n in ("root_front", "tip_front", "tip_back", "root_aft"))
	joint = shape.AFT["fairing"]["joint"]
	spec = shape.FACTS["body"]["tailplane"]
	thick, crest = spec["thickness"], spec["crest"]
	plane = np.linalg.solve(np.array([[front[0], front[1], 1], [tip[0], tip[1], 1], [apex[0], apex[1], 1]]), [front[2], tip[2], apex[2]])

	def height(s, y):
		lead, trail = shape.TAILPLANE_LEADING(y), shape.TAILPLANE_TRAILING(y)
		return plane[0] * s + plane[1] * y + plane[2], shape.thin((s - lead) / (trail - lead), crest) * thick * (trail - lead) / 2

	faces, _ = skin(shape.TAILPLANE_LEADING, shape.TAILPLANE_TRAILING, np.linspace(2.2, 4.98, 17), height)
	side = np.array([joint, shape.AFT["fairing"]["lines"]["outer_low"][-1][1]])   # the beam's outer corner at the joint
	n = -across(tip[:2], back[:2], (17, 3))
	faces, _ = beyond(faces, np.append(n, 0), float(n @ tip[:2]))
	n = np.array([-(apex - np.append(side, 0))[1], (apex - np.append(side, 0))[0]])
	n = -unit(n) if n[1] > 0 else unit(n)
	kept, _ = beyond(faces, [0, -1, 0], -(front[1] + GAP))   # beside the beam, clear of it
	near, _ = beyond(faces, [0, 1, 0], front[1] + GAP)
	_, near = beyond(near, [1, 0, 0], joint + GAP)
	near, _ = beyond(near, np.append(n, 0), float(n @ side) + 0.12)   # ending under the pointed fairing
	# the root's own walls aft of the beam, under the fairing and past its end
	start = np.array([joint + GAP, (float(n @ side) + 0.12 - n[0] * (joint + GAP)) / n[1]])
	run = np.array([-n[1], n[0]]) * np.sign(-n[1] or 1)
	reach = np.linspace(0, 2.0, 2001)[:, None]
	trail = start + run * reach
	end = trail[np.argmax(trail[:, 0] >= shape.TAILPLANE_TRAILING(trail[:, 1]))]
	spindle = shape.FACTS["body"]["tailplane"]["spindle"]["value"]
	pivot = np.array([spindle, front[1], float(height(np.array(spindle), np.array(front[1]))[0])])
	node = Node(pivot, [0, 1, 0], "body", "rotate", "stabilator.right")   # its trailing edge down
	node.part.add("tailplane", kept + near)
	node.part.add("tailplane.tip", wall(line(tip[:2], back[:2], 20), height, -across(tip[:2], back[:2], (17, 3)), 0.7))
	node.part.add("tailplane.side", wall(line([front[0], front[1] + GAP], [joint + GAP, front[1] + GAP], 24), height, [0, -1]))
	node.part.add("tailplane.root", wall(line([joint + GAP, front[1] + GAP], start, 4), height, [-1, 0]) + wall(line(start, end, 30), height, across(start, end, (17, 0))))
	p = shape.point_fairing(np.linspace(0, 1, 14) * 0.995 + 0.004)
	node.part.add("tailplane.fairing", grid(p, inside=p.mean((0, 1)), closed=True))
	node.part.add("tailplane.fairing.end", fan(p[0], [-1, 0, 0]), "dark")
	pair(nodes, "tailplane", node)


def fins(nodes):
	spec = shape.FACTS["body"]["fin"]
	front, aft, tip, end = (shape.point(f"fin_{n}_right") for n in ("root_front", "root_aft", "tip_front", "tip_aft"))
	rows = np.linspace(0, 1, 14)[:, None]
	lead, trail = front + (tip - front) * rows, aft + (end - aft) * rows
	normal = unit(np.cross(tip - front, aft - front))
	normal = normal if normal[1] > 0 else -normal
	x = np.concatenate([CHORDS[::-1], CHORDS[1:]])[None, :, None]
	side = np.concatenate([np.ones(len(CHORDS)), -np.ones(len(CHORDS) - 1)])[None, :, None]
	chord = np.linalg.norm(trail - lead, axis=1)[:, None, None]
	thick = np.linspace(*spec["thickness"], 14)[:, None, None]
	half = np.maximum(shape.thin(x, spec["crest"]) * thick * chord / 2, 0.002 * (x > 0.02))
	p = lead[:, None] + (trail - lead)[:, None] * x + side * half * normal
	n = len(CHORDS)
	node = Node(front + (aft - front) * spec["spindle"]["value"], tip - front, "body", "rotate", "rudder.right")
	node.part.add("fin", grid(p[:, :n], out=normal) + grid(p[:, n - 1:], out=-normal))
	node.part.add("fin.trailing", strip(p[:, 0], p[:, -1], out=aft - front))
	for i, out, name in ((-1, UP, "tip"), (0, DOWN, "root")):
		node.part.add(f"fin.{name}", strip(p[i, :n][::-1], p[i, n - 1:], out=out, smooth=False))
	spindle = -np.cross(unit(aft - front), normal)
	node.axis = -unit(spindle if spindle[2] > 0 else -spindle)   # its trailing edge to port, on both fins
	pair(nodes, "fin", node, same=True)


# --- gear, its doors and wells ----------------------------------------------------------
PANEL = 0.028    # a gear door's thickness
STEPS = np.linspace(0, 1, 25)


def eased(first=0.0, last=1.0):
	# A stroke's share at each of STEPS, starting and stopping gently between two of its inputs
	return shape.ease(STEPS, first, last)


def panel(node, name, faces, lined="primer"):
	# A door made of the skin it was cut from
	node.part.add(name, faces)
	node.part.add(name + ".inside", inward(faces, PANEL), lined)
	node.part.add(name + ".edge", edges(faces, PANEL), lined)


def oblique(faces, back=False):
	# Faces turned so that the corner under the wing's root, seen square from below and outboard, lies in plan
	return gear.laid(faces, np.zeros(3), np.array([1.0, 0, 0]), math.radians(45 if back else -45))


def split(faces, box):
	# (near, rest): the faces with a corner inside a box of the working frame, as (low, high) corners
	near, rest = [], []
	for f in faces:
		p = f[:, :3]
		((near if (p.max(0) >= box[0]).all() and (p.min(0) <= box[1]).all() else rest)).append(f)
	return near, rest


def nose_doors(nodes, hull):
	# The nose gear's doors and the strip that rides under its jack, cut from the belly; the belly left
	spec = gear.SPEC["nose"]
	door, side = spec["door"], spec["door"]["hinge"]
	near, rest = split(hull, ((4.3, -1, -1), (7.6, 0.5, 0)))
	pieces = {}
	for name, outline in (("long", door["long"]), ("leg", door["leg"]), ("strip", spec["jack"]["strip"])):
		pieces[name], near = cut(near, outline, "plan")
	body = nodes["body"].part
	for name, joint, drive, last in (("long", "gear_nose_door_right", "gear.nose.doors", 1.0), ("leg", "gear_nose_leg_door_right", "gear.nose", 0.45)):
		faces = pieces[name]
		p = np.concatenate([f[:, :3] for f in faces])
		at = p[p[:, 1] > side - 0.004]
		a, b = at[at[:, 0].argmin()], at[at[:, 0].argmax()]
		node = Node(a, a - b, "body", "rotate", drive, np.stack([STEPS, eased(0, last) * math.radians(door["open"][name])], 1).tolist())
		if node.moved(np.array([[a[0], 0, a[2]]]), 0.5)[0, 2] > a[2]:
			node.axis = -node.axis
		panel(node, "door", faces, "door")
		pair(nodes, joint, node)
	nodes["strip"] = pieces["strip"]
	walls, slot = [], []
	for a, b in rim(pieces["long"] + pieces["leg"]):
		if max(abs(a[1]), abs(b[1])) > 1e-4:
			walls += flat([a[:3], b[:3], [b[0], b[1], spec["well"]["roof"]], [a[0], a[1], spec["well"]["roof"]]], [5.45 - a[0] if abs(a[1] - side) > 1e-3 or abs(b[1] - side) > 1e-3 else 0, -a[1], 0])
	for a, b in rim(pieces["strip"]):
		if max(abs(a[1]), abs(b[1])) > 1e-4:
			slot += flat([a[:3], b[:3], [b[0], b[1], spec["well"]["slot"]], [a[0], a[1], spec["well"]["slot"]]], [0, -1, 0])
	body.add("well.nose", walls, "primer", both=True)
	body.add("well.nose.slot", slot, "primer", both=True)
	roof = [q for q in door["long"][:3]] + door["leg"][3:]
	body.add("well.nose.roof", flat([[x, y, spec["well"]["roof"]] for x, y in roof], DOWN), "primer", both=True)
	body.add("well.nose.slot.roof", flat([[x, y, spec["well"]["slot"]] for x, y in spec["jack"]["strip"]], DOWN), "primer", both=True)
	return rest + near


def main_doors(nodes, cowl):
	# The main gear's door, cut round the corner under the wing's root, and its well; the skin left
	spec = gear.SPEC["main"]
	door, well = spec["door"], spec["well"]
	near, rest = split(cowl, ((10.1, 1.5, -1), (13.1, 2.7, 0.2)))
	laid = turn(np.array(door["outline"], float), np.zeros(3), np.array([1.0, 0, 0]), math.radians(-45))
	faces, near = cut(oblique(near), laid[:, :2], "plan")
	faces, near = oblique(faces, True), oblique(near, True)
	a, b = np.array(door["hinge"], float)
	node = Node(a, a - b, "body", "rotate", "gear.doors", np.stack([STEPS, eased() * math.radians(door["open"])], 1).tolist())
	if node.moved(np.array([[a[0], 1.8, -0.6]]), 0.5)[0, 1] < 1.8:
		node.axis = -node.axis
	panel(node, "door", faces, "door")
	pair(nodes, "gear_right_door", node)
	# the well: walls from the opening's edge out to a box over it, its roof under the wing's skin and its inner wall beside the duct
	tunnel, over = shape.duct(np.linspace(0, 1, 12), np.linspace(0, 1, 24)), np.linspace(0.95, 2.46, 26)
	rings = tunnel[:, 0, 0]
	waist = shape.FACTS["body"]["intake"]["waist"]["stations"][1]   # it swings inboard as far as here: closer steps
	spans = np.unique(np.round([*np.linspace(well["front"], waist, 13), *rings[(rings > waist + 0.02) & (rings < well["aft"] - 0.02)], well["aft"]], 6))
	sections = shape.Sheet("upper").section(spans)
	heights = np.array([np.interp(over, u[::-1, 0], u[::-1, 1]) for u in sections]) - well["roof"]
	def beside(s, z):   # how far out the duct reaches at a station and height
		k = int(np.clip(np.searchsorted(rings, s) - 1, 0, len(rings) - 2))
		t = np.clip((s - rings[k]) / (rings[k + 1] - rings[k]), 0, 1)
		a = tunnel[k] * (1 - t) + tunnel[k + 1] * t
		b = np.roll(a, -1, 0)
		on = ((a[:, 2] - z) * (b[:, 2] - z) <= 0) & (a[:, 2] != b[:, 2])
		return float((a[on, 1] + (b[on, 1] - a[on, 1]) * (z - a[on, 2]) / (b[on, 2] - a[on, 2])).max()) if on.any() else 0.0
	inner = lambda s: float(np.interp(s, rings, tunnel[..., 1].max(1))) + well["clear"]   # just outboard of the duct
	belly = shape.Sheet("cowl").section(np.maximum(spans, shape.LAND))[:, :shape.column("cowl", "outer_low") + 1]
	low = np.array([np.interp(inner(s), h[:, 0], h[:, 1]) for s, h in zip(spans, belly)]) + 0.05
	def profile(s):   # the lining at a station, from its outer edge in under the skin and down
		here = np.array([np.interp(s, spans, heights[:, k]) for k in range(len(over))])
		side = inner(s)
		up = np.linspace(0.5, well["shoulder"], 21)   # the inner wall leans in over the duct's shoulder, clear of it all the way down
		wall = np.array([max(side - well["lean"] * min((z - well["shoulder"]) / 0.12, 1), max(beside(s, z + d) for d in (-0.0125, 0, 0.0125)) + well["clear"]) for z in up])   # the most it reaches as far as half way to the next
		y = np.linspace(2.46, wall[0], 22)
		roof = np.minimum(np.interp(y, over, here), well["top"])
		line_ = np.concatenate([np.stack([y, roof], -1), np.stack([wall, np.minimum(up, roof[-1])], -1), [(side, max(well["floor"], np.interp(s, spans, low)))]])
		return np.concatenate([np.full((len(line_), 1), s), line_], 1)
	def lining(s, t):
		line_ = profile(np.clip(s, well["front"], well["aft"]))
		far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line_[:, 1:], axis=0), axis=1))])
		return np.array([s if well["front"] <= s <= well["aft"] else line_[0, 0], *(np.interp(t * far[-1], far, line_[:, k]) for k in (1, 2))])
	edge = rim(faces)
	width = lambda p: p[1] + p[2]
	ends = np.array([p[:3] for e in edge for p in e])
	def span(a, b):   # a wall's foot along the opening and its head on the lining, in short runs
		return np.array([a + (b - a) * q for q in np.linspace(0, 1, 2 + int(np.linalg.norm(b - a) / 0.15))])
	def share(p):
		here = ends[np.abs(ends[:, 0] - p[0]) < 0.12]
		w = here[:, 1] + here[:, 2]
		return float(np.clip((w.max() - width(p)) / max(w.max() - w.min(), 0.05), 0, 1))
	body = nodes["body"].part
	walls = []
	for a, b in edge:
		run = span(a[:3], b[:3])
		middle = np.array([11.6, 1.9, 0.0])
		for one, two in zip(run, run[1:]):
			c, d = lining(two[0], share(two)), lining(one[0], share(one))
			walls += flat([one, two, c], middle - two) + (flat([one, c, d], middle - one) if np.linalg.norm(c - d) > 1e-6 else [])
	body.add("well.main", walls, "primer", both=True)
	body.add("well.main.roof", grid(np.array([profile(s) for s in spans]), inside=np.array([11.6, 0.5, 1.5])), "primer", both=True)
	for x in np.arange(10.35, 12.9, 0.17):   # the duct's ribs
		foot, head = max(well["floor"], np.interp(x, spans, low)) + 0.02, well["shoulder"] - 0.02
		body.add("well.main.rib", plate([(0, foot), (0.03, foot), (0.03, head), (0, head)], [x, inner(x), 0], [0, 1, 0], [0, 0, 1], 0.012), "primer", both=True)
	return rest + near


def undercarriage(nodes):
	for leg, prefix, drive in (("main", "gear_right_", "gear.main"), ("nose", "gear_nose_", "gear.nose")):
		spec, frame = gear.SPEC[leg], gear.Leg(leg)
		pivot, axis, angle = gear.swing(leg)
		at = lambda p: turn(np.asarray(p, float), pivot, axis, angle)
		way = lambda v: turn(np.asarray(v, float), np.zeros(3), axis, angle)
		faces = gear.main() if leg == "main" else gear.nose()
		wheel = np.array(spec["wheel"]["middle"], float)
		side = "right" if leg == "main" else "nose"
		share = eased()
		made = {"strut": Node(pivot, -axis, "body", "rotate", drive, np.stack([STEPS, share * angle], 1).tolist())}
		above = prefix + "strut"
		if leg == "nose":
			made["steering"] = Node(at(frame.at(0.95)), way(frame.down), above, "rotate", "steering")
			above = prefix + "steering"
		made["oleo"] = Node(at(spec["foot"]), way(-frame.down), above, "slide", "oleo." + side)
		made["wheel"] = Node(at(wheel), way(gear.PORTWARD), prefix + ("oleo" if leg == "main" else "arm"), "rotate", "wheel." + side)
		squeeze = np.linspace(0, spec["travel"], 13)
		if leg == "main":
			a, size = spec["links"]["top"], spec["links"]["length"]
			b = np.array([frame.length - spec["links"]["foot"][0], spec["links"]["foot"][1]])
			knees = [gear.links(a, b - [x, 0], size, True) for x in squeeze]
			lean = lambda p, q: math.atan2(q[1] - p[1], q[0] - p[0])
			up = np.unwrap([lean(a, k) for k in knees])
			low = np.unwrap([lean(b - [x, 0], k) for x, k in zip(squeeze, knees)])
			# in (down, aft), a turn from down toward aft is one about the leg's own line to port
			sense = np.sign(np.cross(frame.down, frame.aft) @ frame.out)
			made["link_upper"] = Node(at(frame.at(*a)), way(frame.out * sense), prefix + "strut", "rotate", "oleo." + side, np.stack([squeeze, up - up[0]], 1).tolist())
			made["link_lower"] = Node(at(frame.at(*b)), way(frame.out * sense), prefix + "oleo", "rotate", "oleo." + side, np.stack([squeeze, low - low[0]], 1).tolist())
		else:
			lever = gear.LEVER
			rise, slid, linked, swung = lever.keys()
			sense = np.sign(np.cross(frame.down, frame.aft) @ frame.out)
			made["oleo"].keys = np.stack([rise, slid], 1).tolist()
			made["link"] = Node(at(frame.at(*lever.collar)), way(frame.out * sense), prefix + "steering", "rotate", "oleo.nose", np.stack([rise, linked], 1).tolist())
			made["arm"] = Node(at(frame.at(lever.hang)), way(frame.out * sense), prefix + "oleo", "rotate", "oleo.nose", np.stack([rise, swung], 1).tolist())
		for name, node in made.items():
			for label, f, finish in faces[name]:
				node.part.add(label, gear.laid(f, pivot, axis, angle), finish)
			if leg == "main":
				pair(nodes, prefix + name, node)
			else:
				nodes[prefix + name] = node
	brace(nodes)
	cylinder(nodes)
	jack(nodes)


def brace(nodes):
	# The main leg's drag brace: two links that fold as the leg swings, all square to the swing
	spec, frame = gear.SPEC["main"], gear.Leg("main")
	pivot, axis, angle = gear.swing("main")
	down = frame.at(*spec["brace"]["lug"])
	x, z = spec["brace"]["top"]
	top = np.array([x, (axis @ down - axis[0] * x - axis[2] * z) / axis[1], z])
	size = float(np.linalg.norm(down - top)) / 2 * 1.0004
	share = eased()
	lugs = np.array([turn(down, pivot, axis, angle * (1 - q)) for q in share])
	knees = []
	for p in lugs:
		half = np.linalg.norm(p - top) / 2
		n = np.cross(axis, unit(p - top))
		knees.append((p + top) / 2 + n * spec["brace"].get("side", 1) * math.sqrt(max(size**2 - half**2, 0)))
	knees = np.array(knees)
	def turned(v):
		u = unit(v[0] - axis * (axis @ v[0]))
		w = np.cross(axis, u)
		return np.unwrap([math.atan2(q @ w, q @ u) for q in v])
	one, two = turned(knees - top), turned(lugs - knees)
	upper = Node(top, axis, "body", "rotate", "gear.main", np.stack([STEPS, one], 1).tolist())
	lower = Node(knees[0], axis, "gear_right_brace", "rotate", "gear.main", np.stack([STEPS, two - one], 1).tolist())
	d = unit(knees[0] - top)
	w = np.cross(axis, d)
	wide = spec["brace"]["width"] / 2
	upper.part.add("brace", plate([(0.02, -wide * 0.8), (size - 0.05, -wide * 0.72), (size - 0.05, wide * 0.72), (0.02, wide * 0.8)], top, d, axis, 0.05, 0.010), "strut_dark")
	for side in (1, -1):
		upper.part.add("brace.flange", plate([(-0.045, -0.04), (size * 0.5, -0.06), (size + 0.04, -0.04), (size + 0.04, 0.04), (size * 0.5, 0.06), (-0.045, 0.04)], top + axis * side * wide * 0.72, d, w, 0.022, 0.005), "strut_dark")
	upper.part.add("brace.pin", rod(top - axis * wide, top + axis * wide, 0.032, columns=14, bevel=0.005), "strut_dark")
	d = unit(lugs[0] - knees[0])
	w = np.cross(axis, d)
	lower.part.add("brace", plate([(0.05, -wide), (size * 0.90, -wide), (size - 0.045, -wide * 0.75), (size - 0.045, wide * 0.75), (size * 0.90, wide), (0.05, wide)], knees[0], d, axis, 0.055, 0.010), "strut_dark")
	for side in (1, -1):
		lower.part.add("brace.flange", plate([(-0.04, -0.04), (size * 0.4, -0.065), (size * 0.88, -0.060), (size * 0.88, 0.060), (size * 0.4, 0.065), (-0.04, 0.04)], knees[0] + axis * side * (wide - 0.004), d, w, 0.024, 0.005), "strut_dark")
		lower.part.add("brace.lug", plate([(size * 0.66, -0.045), (size + 0.035, -0.038), (size + 0.035, 0.038), (size * 0.66, 0.045)], knees[0] + axis * side * wide * 0.60, d, w, 0.024, 0.005), "strut_dark")
	for q in (0.3, 0.52):
		lower.part.add("brace.rib", plate([(q * size - 0.008, -wide * 0.95), (q * size + 0.008, -wide * 0.95), (q * size + 0.008, wide * 0.95), (q * size - 0.008, wide * 0.95)], knees[0], d, axis, 0.095), "strut_dark")
	lower.part.add("brace.pin", rod(knees[0] - axis * (wide + 0.02), knees[0] + axis * (wide + 0.02), 0.028, columns=14, bevel=0.005), "strut_dark")
	lower.part.add("brace.pin", rod(lugs[0] - axis * wide * 0.8, lugs[0] + axis * wide * 0.8, 0.028, columns=14, bevel=0.005), "strut_dark")
	pair(nodes, "gear_right_brace", upper)
	pair(nodes, "gear_right_brace_lower", lower)


def ram(leg, back, lug):
	# A telescope between a point of the body and one on a leg, both square to its
	# swing: its body's node and its rod's, the way it points at rest, and its
	# length at rest and at its shortest
	pivot, axis, angle = gear.swing(leg)
	share = eased()
	lugs = np.array([turn(lug, pivot, axis, angle * (1 - q)) for q in share])
	reach = np.linalg.norm(lugs - back, axis=1)
	u = unit(lugs[0] - back)
	w = np.cross(axis, u)
	lean = np.unwrap([math.atan2((p - back) @ w, (p - back) @ u) for p in lugs])
	drive = "gear." + leg
	return (Node(back, axis, "body", "rotate", drive, np.stack([STEPS, lean], 1).tolist()),
		Node(lugs[0], u, None, "slide", drive, np.stack([STEPS, reach - reach[0]], 1).tolist()), u, float(reach[0]), float(reach.min()))


def cylinder(nodes):
	# The one that swings each main leg
	spec, frame = gear.SPEC["main"]["ram"], gear.Leg("main")
	_, axis, _ = gear.swing("main")
	lug = frame.at(*spec["lug"])
	x, z = spec["back"]
	back = np.array([x, (axis @ lug - axis[0] * x - axis[2] * z) / axis[1], z])
	node, piston, d, long, least = ram("main", back, lug)
	node.part.add("ram", lathe(back - d * 0.04, d, [(0, 0), (0, 0.035), (0.06, 0.052), (least * 0.72, 0.052), (least * 0.72, 0.060), (least * 0.80, 0.060), (least * 0.80, 0.045), (least - 0.10, 0.045), (least - 0.10, 0)], 20), "strut_dark")
	node.part.add("ram.pin", rod(back - axis * 0.07, back + axis * 0.07, 0.024, columns=12, bevel=0.004), "strut_dark")
	eye = piston.pivot
	piston.part.add("ram.rod", rod(eye - d * (long - least * 0.5), eye, 0.028, columns=16), "chrome")
	piston.part.add("ram.eye", rod(eye - axis * 0.055, eye + axis * 0.055, 0.036, columns=16, bevel=0.005), "strut_dark")
	piston.parent = "gear_right_ram"
	pair(nodes, "gear_right_ram", node)
	pair(nodes, "gear_right_ram_rod", piston)


def jack(nodes):
	# The nose leg's jack: its body hinged in the belly behind, its rod to the leg's back, the strip of skin under it
	spec, frame = gear.SPEC["nose"], gear.Leg("nose")
	pivot, axis, angle = gear.swing("nose")
	back, lug = np.array(spec["jack"]["pivot"], float), frame.at(*spec["jack"]["lug"])
	share = eased()
	lugs = np.array([turn(lug, pivot, axis, angle * (1 - q)) for q in share])
	reach = np.linalg.norm(lugs - back, axis=1)
	least = float(reach.min())
	lean = np.array([math.atan2(p[2] - back[2], back[0] - p[0]) for p in lugs])   # above level, looking forward
	node = Node(back, [0, 1, 0], "body", "rotate", "gear.nose", np.stack([STEPS, lean - lean[0]], 1).tolist())
	if abs(node.moved(lugs[:1], lean[-1] - lean[0])[0, 2] - (back[2] + math.sin(lean[-1]) * reach[0])) > 1e-6:
		node.axis = -node.axis
	d = unit(lugs[0] - back)
	node.part.add("jack", lathe(back - d * 0.03, d, [(0, 0), (0, 0.045), (0.08, 0.062), (least * 0.55, 0.062), (least * 0.55, 0.070), (least * 0.60, 0.070), (least * 0.60, 0.056), (least - 0.12, 0.056), (least - 0.11, 0.045), (least - 0.11, 0)], 22), "strut_dark")
	n = np.array([0, 0, 1.0])
	node.part.add("jack.pipe", rod(back + d * 0.25 + n * 0.075, back + d * (least - 0.22) + n * 0.068, 0.009, columns=8), "strut")
	strip_ = nodes.pop("strip")
	for one in (strip_, mirror(strip_)):
		node.part.add("jack.strip", one)
		node.part.add("jack.strip.inside", inward(one, 0.012), "primer")
	whole = edges(strip_, 0.012)
	whole = [f for f in whole if np.abs(f[:, 1]).max() > 1e-4]
	node.part.add("jack.strip.edge", whole + mirror(whole), "primer")
	for q in (0.35, 0.75):
		p = back + d * least * q
		node.part.add("jack.clip", rod(p - n * 0.03, [p[0], 0, float(shape.below(p[0], 0.0)[0]) + 0.012], 0.012, columns=8), "strut")
	rod_ = Node(lugs[0], d, "gear_nose_jack", "slide", "gear.nose", np.stack([STEPS, reach - reach[0]], 1).tolist())
	rod_.part.add("jack.rod", rod(lugs[0] - d * (reach[0] - least * 0.55), lugs[0] - d * 0.03, 0.036, columns=18), "chrome")
	rod_.part.add("jack.eye", lathe(lugs[0] - [0, 0.028, 0], [0, 1, 0], [(0, 0), (0, 0.045), (0.056, 0.045), (0.056, 0)], 18), "strut")
	nodes["gear_nose_jack"], nodes["gear_nose_jack_rod"] = node, rod_


def shares():
	# How much of the nose gear's whole stroke its doors take to open, and by when its leg has
	# gone from end to end; they take the rest to shut
	spec = shape.FACTS["layout"]["motion"]
	door, leg = spec["gear_doors"]["value"], spec["gear_nose"]["value"]
	return door / (leg + 2 * door), (door + leg) / (leg + 2 * door)


def sequence(nodes):
	# The nose gear runs on one drive, whichever way it goes: its long doors open, the leg and
	# what moves with it pass, and the doors shut again
	first, last = shares()
	for node in nodes.values():
		if node.drive == "gear.nose.doors":
			steps, turns = np.array(node.keys).T
			opened = np.stack([steps * first, turns], 1)
			node.drive, node.keys = "gear.nose", np.concatenate([opened, (opened * [-1, 1] + [1, 0])[::-1]]).tolist()
		elif node.drive == "gear.nose":
			steps, turns = np.array(node.keys).T
			moving = np.stack([first + steps * (last - first), turns], 1)
			node.keys = [[0.0, moving[0, 1]], *moving.tolist(), [1.0, moving[-1, 1]]]


def drives(pose):
	# What each drive reads in a pose the photos show
	main_, nose_ = gear.SPEC["main"]["parked"], gear.SPEC["nose"]["parked"]
	down = {"gear.main": 1, "gear.nose": 1, "gear.doors": 1}
	parked = {**down, "oleo.right": main_, "oleo.left": main_, "oleo.nose": nose_}
	return {"parked": parked, "boarding": {**parked, "canopy": 1}, "hanging": down, "flying": {}}[pose]


def placed(nodes, name, points, values):
	# Points of a node where its joints carry them, for {joint: angle or distance}
	while name is not None and name != "body":
		node = nodes[name]
		if values.get(name):
			points = node.moved(points, values[name])
		name = node.parent
	return points


# --- body ----------------------------------------------------------------------------
def body(nodes):
	part = nodes["body"].part
	end, land = shape.END, shape.LAND
	s = spaced((0.004, 0.1, 0.016), (0.1, 0.6, 0.05), (0.6, 7.0, 0.08), (7.0, 7.18, 0.06), (7.18, 7.6, 0.014), (7.6, 10.2, 0.06), (10.2, end, 0.1))
	hinge = [shape.CORNER[k][0] for k in ("extension_root", "extension_hinge_inner", "extension_hinge_outer", "wing_root_leading", "wing_root_trailing")]
	s = np.unique(np.concatenate([s[np.abs(s - land) > 0.02], hinge, [land]]))
	seam, _ = shape.landing()
	upper = shape.Sheet("upper").grid(s)
	# the spine arriving on the tail boom's crown, which the side views fix, between the gutters
	high = shape.boom([end])[0][:, 1:]
	high = high[:high[:, 0].argmax() + 1]
	rise = np.interp(upper[-1, :, 1], high[:, 0], high[:, 1]) - upper[-1, :, 2]
	reach = np.cumprod((rise > 0)[::-1])[::-1].astype(bool)   # as far out as the boom stands over the skin
	upper[..., 2] += shape.ease(s, 14.6, end)[:, None] * np.where(reach, rise, 0)
	faces = grid(upper, out=UP)
	lines = shape.FACTS["body"]["canopy"]
	hood, faces = cut(faces, lines["seam"], "side")
	glass, faces = cut(faces, lines["windscreen"], "side")
	part.add("upper", faces, both=True)
	part.add("windscreen", glass, "windscreen", both=True)
	heat = np.array(lines["heater"]["line"])   # the strip down each side, just inside the glass
	at = np.linspace(heat[0, 0], heat[-1, 0], 24)
	over = [shape.Sheet("upper").section(np.array([x]))[0][::-1] for x in at]      # from the crown out
	edges = [np.array([(x, y, np.interp(y, u[:, 0], u[:, 1]) - 0.003) for x, u, y in zip(at, over, np.interp(at, *heat.T) + m * lines["heater"]["width"] / 2)]) for m in (-1, 1)]
	part.add("windscreen.heater", strip(*edges, out=UP) + strip(*(e - [0, 0, 0.001] for e in edges), out=DOWN), "chrome", both=True)
	pane, hood = cut(hood, lines["glass"], "side")
	path = np.array(lines["motion"]["path"], float)   # share open, aft, up
	nodes["canopy_slide"] = Node([5.95, 0, 1.28], [1, 0, 0], "body", "slide", "canopy", path[:, [0, 1]].tolist())
	canopy = nodes["canopy"] = Node([5.95, 0, 1.28], [0, 0, 1], "canopy_slide", "slide", "canopy", path[:, [0, 2]].tolist())
	canopy.part.add("canopy", hood, both=True)
	canopy.part.add("canopy.glass", pane, "glass", both=True)
	fore, aft = s[s <= land + 1e-9], s[s >= land - 1e-9]
	hull, cowl = shape.under(fore), shape.Sheet("cowl").grid(aft)
	cowl[..., 2] -= shape.bulge(cowl)
	# the belly arriving on the tail boom's own section
	k = shape.column("cowl", "flank") + 1
	low = shape.boom([end])[0][::-1, 1:]
	low = low[:low[:, 0].argmax() + 1]   # its underside alone, keel outward
	share = shape.ease(aft, 15.6, end)[:, None]
	cowl[:, :k, 2] += share * (np.interp(cowl[-1, :k, 1], low[:, 0], low[:, 1]) - cowl[-1, :k, 2])
	holes = bays.Holes()
	part.add("hull", holes.cut(nose_doors(nodes, threaded(grid(hull, out=DOWN), seam))), both=True)
	part.add("cowl", holes.cut(main_doors(nodes, threaded(grid(cowl, out=DOWN), seam))), both=True)
	# the blunt edge the extension hinges on, dark inside it
	i = (s >= hinge[0] - 1e-9) & (s <= 8.6)
	top, bottom = upper[i][:, 0], hull[(fore >= hinge[0] - 1e-9) & (fore <= 8.6)][:, -1]
	at = s[i]
	hollow = (at >= hinge[1] - 1e-9) & (at <= hinge[2] + 1e-9)
	part.add("edge.fore", strip(top[at <= hinge[1] + 1e-9], bottom[at <= hinge[1] + 1e-9], out=[-1, 1, 0]), both=True)
	back = np.array([0.05, -0.03, 0])
	roof, floor = top[hollow] + back, bottom[hollow] + back   # just inside the skins over and under it
	crown = [shape.Sheet("upper").section(np.array([p[0]]))[0][::-1] for p in roof]
	roof[:, 2] = [np.interp(p[1], u[:, 0], u[:, 1]) - 0.003 for p, u in zip(roof, crown)]
	low = lambda a, b, t: float(shape.below(*(a + (b - a) * t)[:2])[0])
	floor[:, 2] = [max((low(a, b, t) - (1 - t) * a[2]) / t for t in (0.25, 0.5, 0.75, 1)) + 0.003 for a, b in zip(bottom[hollow], floor)]
	part.add("edge.hinge", strip(roof, floor, out=[-1, 1, 0]), "dark", both=True)
	part.add("edge.lip", strip(top[hollow], roof, out=DOWN) + strip(bottom[hollow], floor, out=UP), "dark", both=True)
	for k in (0, -1):
		t, b = top[hollow][k], bottom[hollow][k]
		part.add("edge.end", flat([t, roof[k], floor[k], b], [1, 1, 0] if k == 0 else [-1, -1, 0]), "dark", both=True)
	part.add("edge.aft", strip(top[at >= hinge[2] - 1e-9], bottom[at >= hinge[2] - 1e-9], out=[-1, 1, 0]), both=True)
	part.add("edge.tail", strip(upper[s >= hinge[-1] - 1e-9][:, 0], cowl[aft >= hinge[-1] - 1e-9][:, -1], out=[0, 1, 0]), both=True)   # aft of the wing
	# the bulkhead the nozzles, the boom and the beams stand out of
	belly, main = cowl[-1], bays.SPEC["main"]
	wide = main["hinge"] + 0.004   # open round the aft weapons bay, which runs on through it into the boom
	ring = np.concatenate([[[end, wide, np.interp(wide, belly[:, 1], belly[:, 2])]], belly[belly[:, 1] > wide], upper[-1][1:], [[end, 0, main["aft"]["roof"] + 0.004], [end, main["side"] + 0.004, main["aft"]["roof"] + 0.004]]])
	part.add("bulkhead", pierced(ring, nozzles.ring(end, 0.47, np.linspace(0, 2 * math.pi, 49)[:-1]), [1, 0, 0]), both=True)
	x = np.append(spaced((end, 19.6, 0.1), (19.6, 20.02, 0.05), (20.02, 20.09, 0.014)), 20.0995)
	part.add("boom", holes.cut(grid(shape.boom(x), inside=[18, 0, 0.2])), both=True)
	bays.main(nodes, holes, Node, pair, eased(), STEPS)
	joint = shape.AFT["fairing"]["joint"]
	for side, end_, turn in (("starboard", "", list), ("port", ".port", mirror)):   # two different ducts
		front, throat, vane, lip = details.mouth(side)
		f = np.concatenate([front[:-1], shape.fairing(spaced((shape.AFT["fairing"]["mouth"][side]["to"], joint, 0.12)), side)])
		part.add("fairing" + end_, turn(grid(f, inside=f.mean((0, 1)), closed=True)))
		part.add("fairing.lip" + end_, turn(grid(lip, out=[-1, 0, 0], closed=True)))
		part.add("fairing.throat" + end_, turn(throat), "dark")
		part.add("fairing.vane" + end_, turn(vane), "metal")
		part.add("fairing.end" + end_, turn(fill(f[-1], [1, 0, 0])), "dark")


def shutter(faces, normal, at):
	# The end closing a patch cut by an upright plane, facing off it: n . place = at, seen from above
	n = np.append(normal, 0)
	on = [(a[:3], b[:3]) for a, b in rim(faces) if abs(a[:3] @ n - at) < 1e-5 and abs(b[:3] @ n - at) < 1e-5]
	if not on:
		raise ValueError("no edge on the plane")
	points = np.concatenate(on)
	middle = (points[np.lexsort(np.round(points, 5).T)[[0, -1]]]).mean(0)
	side = faces[0][:, :3].mean(0) @ n - at
	return [f for a, b in on if np.linalg.norm(np.cross(a - middle, b - middle)) > 1e-9 for f in flat([middle, a, b], -n * np.sign(side))]


def fittings(nodes):
	part = nodes["body"].part
	spec = shape.FACTS["body"]["side_bay"]
	b = shape.side_bay(spaced((spec["ridge"][0][0], spec["ridge"][-1][0], 0.12)))
	part.add("side_bay", bays.side(nodes, grid(b, out=DOWN), Node, pair, eased(), STEPS), both=True)
	for which, moves in (("inner", "flaperon"), ("outer", "aileron")):
		p = shape.pod(which, np.linspace(0, 1, 40))
		faces = grid(p, out=DOWN)
		c = shape.CORNER["aileron_flaperon"], shape.notch() if which == "inner" else shape.CORNER["aileron_hinge_outer"]
		n = across(c[0], c[1], (12, c[1][1]))
		aft, fore = beyond(faces, np.append(n, 0), float(n @ c[0]))
		part.add("pod." + which, fore + shutter(fore, n, float(n @ c[0])), both=True)
		aft, _ = beyond(aft, np.append(n, 0), float(n @ c[0]) - 2 * GAP)
		aft = aft + shutter(aft, -n, 2 * GAP - float(n @ c[0]))
		nodes[moves + "_right"].part.add("pod." + which, aft)
		nodes[moves + "_left"].part.add("pod." + which, mirror(aft))
	ball(part)


def sphere(middle, radius, rows=14, columns=28, axis=(0, 0, 1), start=0.0, end=math.pi):
	# Rings of a sphere about an axis, from an angle off it to another
	a = unit(axis)
	u = unit(np.cross(a, [0, 1, 0] if abs(a[1]) < 0.9 else [1, 0, 0]))
	v = np.cross(a, u)
	turn = np.linspace(0, 2 * math.pi, columns + 1)[:-1]
	return np.array([np.asarray(middle) + radius * (math.cos(q) * a + math.sin(q) * (np.cos(turn)[:, None] * u + np.sin(turn)[:, None] * v)) for q in np.linspace(max(start, 1e-4), min(end, math.pi - 1e-4), rows)])


def ball(part):
	spec = shape.FACTS["body"]["ball"]
	middle, end = np.array(spec["middle"]), np.array(spec["end"])
	axis = unit(middle - end)
	head = sphere(middle, spec["radius"], axis=axis, end=math.radians(105))
	part.add("ball", grid(head, inside=middle, closed=True), "ball")
	# its neck, sinking into the skin ahead of the windscreen
	turn = np.linspace(0, 2 * math.pi, 29)[:-1]
	u = unit(np.cross(axis, UP))
	v = np.cross(u, axis)
	rings = [middle + (end - middle) * t + r * (np.cos(turn)[:, None] * u + np.sin(turn)[:, None] * v) for t, r in ((0.05, spec["radius"] * 0.965), (0.06, spec["neck"]), (0.35, spec["neck"]), (0.6, spec["neck"] * 0.9), (0.85, spec["neck"] * 0.62), (1.0, spec["neck"] * 0.3))]
	part.add("ball.neck", grid(np.array(rings), inside=(middle + end) / 2, closed=True))
	spec = shape.FACTS["body"]["turret"]
	part.add("turret", grid(sphere(spec["middle"], spec["radius"], end=math.pi / 2), inside=spec["middle"], closed=True), "ball")
	spec = shape.FACTS["body"]["turret_belly"]
	part.add("turret.belly", grid(sphere(spec["middle"], spec["radius"], axis=(0, 0, -1), end=math.pi / 2), inside=spec["middle"], closed=True), "ball")


def intakes(nodes):
	part = nodes["body"].part
	b = shape.box(np.linspace(0, 1, 12))
	middle = b.mean((0, 1))
	part.add("intake", threaded(grid(b, inside=middle, closed=True), shape.landing()[1]), both=True)
	d = shape.duct(np.linspace(0, 1, 12), np.linspace(0, 1, 24))
	spec = shape.FACTS["body"]["intake"]
	rim = np.stack([b[0], shape.lip(spec["lip"] * 0.25, -0.004), shape.lip(spec["lip"] * 0.7, 0.004), d[0]])
	part.add("intake.lip", grid(rim, out=[-1, 0, 0], closed=True), both=True)
	part.add("duct", grid(d, out=[0, 0, 1], closed=True), "duct", both=True)
	name, faces, finish = part.patches[-2]
	c = d.mean(1)
	vote = 0.0
	for f in faces:   # it is seen from inside; every face winds alike, so they turn together
		at = f[:, :3].mean(0)
		centre = np.array([np.interp(at[0], c[:, 0], c[:, k]) for k in range(3)])
		vote += float(np.cross(f[1:-1, :3] - f[0, :3], f[2:, :3] - f[0, :3]).sum(0) @ unit(centre - at))
	turned = faces if vote > 0 else [f[::-1] * [1, 1, 1, -1, -1, -1, 1, 1] for f in faces]
	part.patches[-2] = (name, turned, finish)
	part.patches[-1] = (name + ".port", mirror(turned), finish)
	part.add("engine.face", fill(d[-1], [-1, 0, 0]), "dark", both=True)


OUTBOARD = ("wing", "pod.", "light.tip")   # the body's patches that bend with the wing


def outboard(nodes):
	# Each wing outboard of the body in a node of its own, with what stands on it
	root, foot = shape.CORNER["wing_root_leading"], shape.CORNER["wing_root_trailing"]
	pivot = np.array([(root[0] + foot[0]) / 2, shape.FACTS["body"]["wing"]["flex"]["root"], 0.25])
	body = nodes["body"].part
	for side in (1, -1):
		node = nodes["wing_right" if side > 0 else "wing_left"] = Node(pivot * [1, side, 1], None, "body")
		node.part.patches = [q for q in body.patches if q[0].startswith(OUTBOARD) and q[0].endswith(".port") == (side < 0)]
	body.patches = [q for q in body.patches if not q[0].startswith(OUTBOARD)]


TEAR = float(shape.CORNER["aileron_flaperon"][1])   # how far out a wing that is shot through parts: at the join between the flaperon and the aileron
SHED = shape.FACTS["body"]["wing"]["torn"]           # what the break shows


def ring(faces):
	# The closed line a plane across the span leaves round some faces cut by it at TEAR. Patches that meet there do so
	# within a fraction of a millimetre, which welding closes: so do their ends here
	sides = [(a, b) for f in faces for a, b in zip(f[:, :3], np.roll(f[:, :3], -1, 0)) if abs(abs(a[1]) - TEAR) < 1e-7 and abs(abs(b[1]) - TEAR) < 1e-7]
	place, ends = [], {}

	def spot(p):
		for k, q in enumerate(place):
			if np.linalg.norm(p - q) < 3e-4:
				return k
		place.append(p)
		return len(place) - 1

	for a, b in sorted(((tuple(a), tuple(b)) for a, b in sides)):
		i, j = spot(np.array(a)), spot(np.array(b))
		if i != j:
			ends.setdefault(i, set()).add(j)
			ends.setdefault(j, set()).add(i)
	line_ = [0, min(ends[0])]
	while len(line_) <= len(ends) and all(len(v) == 2 for v in ends.values()):
		on = (ends[line_[-1]] - {line_[-2]}).pop()
		if on == 0:
			break
		line_.append(on)
	if len(line_) != len(ends):
		raise ValueError("the wing's cut edge is not one closed line")
	return np.array([place[k] for k in line_])


def across_span(line_, s):
	# The heights at which a closed line across the span crosses a station, lowest first
	return sorted(a[2] + (b[2] - a[2]) * (s - a[0]) / (b[0] - a[0]) for a, b in zip(line_, np.roll(line_, -1, 0)) if (a[0] <= s) != (b[0] <= s))


def eased_in(line_, by):
	# A closed line across the span drawn in by a hair, each corner along the mean of its two sides' normals, less where the
	# line comes near itself: the lips beside a hinge taper to nothing
	p, q = line_[:, [0, 2]], np.roll(line_[:, [0, 2]], -1, 0)
	side, n = q - p, len(p)
	turned = np.sign((p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]).sum())
	normal = np.stack([-side[:, 1], side[:, 0]], 1) * turned / np.linalg.norm(side, axis=1)[:, None]
	mean, out = unit(normal + np.roll(normal, 1, 0) + 1e-12), line_.copy()
	for k in range(n):
		t = np.clip(((p[k] - p) * side).sum(1) / (side ** 2).sum(1), 0, 1)
		far = np.linalg.norm(p + side * t[:, None] - p[k], axis=1)
		far[[k, k - 1]] = np.inf
		out[k, [0, 2]] += mean[k] * min(by, 0.3 * far.min())
	return out


def hollow(line_, skin_, aft):
	# The room between a section's two skins, as a closed line across the span: where one skin lies over the other and they stand
	# well apart, ahead of a station
	s = np.linspace(line_[:, 0].min(), line_[:, 0].max(), 400)[1:-1]
	z = [across_span(line_, v) for v in s]
	good = np.array([len(v) == 2 and v[1] - v[0] > 5 * skin_ for v in z])
	first = np.flatnonzero(good & ~np.roll(good, 1))
	runs_ = [(k, k + int(np.argmin(np.append(good[k:], False))) - 1) for k in first]
	a, b = max(runs_, key=lambda r: r[1] - r[0])
	at = np.linspace(s[a] + 2 * skin_, min(s[b], aft) - 2 * skin_, 14)
	z = [across_span(line_, v) for v in at]
	return np.array([[v, line_[0, 1], h[1] - skin_] for v, h in zip(at, z)] + [[v, line_[0, 1], h[0] + skin_] for v, h in zip(at[::-1], z[::-1])])


def along_wing(p, ends, edges):
	# Points beside the tear carried from there to where they stand along the wing, which sweeps and tapers: aft and in height
	# with the wing's skins. ends: the stations it runs between at the tear; edges: the lines those two follow
	p = np.array(p, float)
	tear, out = np.full(len(p), TEAR), np.abs(p[:, 1])
	front, back = (np.array([float(e(y)) for y in out]) - float(e(TEAR)) for e in edges)
	s = p[:, 0] + front + (back - front) * np.clip((p[:, 0] - ends[0]) / (ends[1] - ends[0]), 0, 1)
	(m0, h0), (m1, h1) = shape.wing(p[:, 0], tear), shape.wing(s, out)
	up = (p[:, 2] - m0) / np.maximum(h0, 1e-6)
	return np.stack([s, p[:, 1], p[:, 2] + (m1 - m0) + (h1 - h0) * up], 1)


def broken(part, way, deep, edges, spars=()):
	# What a break shows, on the piece that lies along -way from it: the skins' edges, the hollow behind them, the rib that
	# closes it and the spars' ends, broken off a little short. edges: the lines the piece runs between, fore and aft; spars:
	# each one's station and how far short. All of it stands a hair inside the skin, or it would show along the join while the
	# wing is whole
	back = lambda line_, by: line_ - np.array([0, way * by, 0])
	whole = back(ring([f for _, faces, _ in part.patches for f in faces]), 0.0005)
	cove = [p[0] for label, faces, _ in part.patches if label.startswith("wing.recess") for f in faces for p in f if abs(abs(p[1]) - TEAR) < 0.012 and p[0] > whole[:, 0].mean()]
	inner = hollow(whole, SHED["skin"], min(cove, default=math.inf))      # ahead of the trough the hinged surface behind turns in
	ends = inner[:, 0].min(), inner[:, 0].max()
	rib, centre = along_wing(back(inner, deep), ends, edges), inner.mean(0)
	part.add("break.edge", pierced(eased_in(whole, 0.0004), inner, [0, way, 0]), "metal")
	part.add("break.wall", [f for a, b, c, d in zip(inner, np.roll(inner, -1, 0), np.roll(rib, -1, 0), rib) for f in flat([a, b, c, d], (centre - (a + b) / 2) * ([1, 0, 0] if abs(a[0] - b[0]) < 1e-9 else [0, 0, 1]))], "primer")
	part.add("break.rib", fill(rib, [0, way, 0]), "primer")
	for s, short in spars:
		low, high = across_span(inner, s)
		low, high = low - 0.002, high + 0.002      # let into the skins
		long, y = deep + 0.004 - short, inner[0, 1] - way * (deep + 0.004 + short) / 2
		pieces = [box([s, y, (low + high) / 2], (0.007, long, high - low)), *(box([s, y, z], (0.056, long - 0.008, 0.006)) for z in (low + 0.006, high - 0.006))]
		for piece in pieces:
			part.add("break.spar", [g for f in piece for g in flat(along_wing(f[:, :3], ends, edges), f[0, 3:6])], "metal")


def torn(nodes):
	# Each wing's outer half, which comes away when the wing is shot through, in nodes of its own with all that hangs on it
	for word, m in (("right", 1), ("left", -1)):
		for name, outside, deep, front, aft, spars in ((f"wing_{word}", f"wing_outer_{word}", SHED["deep"], shape.FLAP_HINGE, (shape.FLAPERON_HINGE, shape.AILERON_HINGE), True), (f"flap_leading_{word}", f"flap_leading_outer_{word}", SHED["deep"] / 2, shape.WING_LEADING, (shape.FLAP_HINGE,) * 2, False)):
			near = nodes[name]
			far = nodes[outside] = Node(near.pivot, near.axis, near.parent, near.motion, near.drive, near.keys)
			kept, gone = [], []
			for label, faces, finish in near.part.patches:
				a, b = beyond(faces, [0, m, 0], TEAR)
				kept += [(label, a, finish)] if a else []
				gone += [(label, b, finish)] if b else []
			near.part.patches, far.part.patches = kept, gone
			for node, way, own, back in ((near, m, "inner", aft[0]), (far, -m, "outer", aft[1])):
				broken(node.part, way, deep, (front, back), SHED["spars"][own] if spars else ())
			if name.startswith("wing"):
				far.pivot = np.array(SHED["middle"], float) * [1, m, 1]
			else:      # its hinge and its bend stay the inner half's, so the two stay together
				far.parent = f"wing_outer_{word}"
		nodes[f"aileron_{word}"].parent = f"wing_outer_{word}"


def build():
	nodes = {"body": Node()}
	body(nodes)
	intakes(nodes)
	wings(nodes)
	extensions(nodes)
	tailplanes(nodes)
	fins(nodes)
	nozzles.build(nodes, Node, pair)
	fittings(nodes)
	undercarriage(nodes)
	details.build(nodes, Node, eased(), STEPS, panel)
	outboard(nodes)
	torn(nodes)
	sequence(nodes)
	return nodes


if __name__ == "__main__":
	total = 0
	for name, node in build().items():
		print(name, node.part.count(), node.pivot.round(3), None if node.axis is None else node.axis.round(3))
		total += node.part.count()
	print(total, "triangles")
