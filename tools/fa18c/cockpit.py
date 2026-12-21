# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the F/A-18C's detailed cockpit (claude/plans/air-fa18c.md, decision 6,
# the Contract's Joints and step 6) from nothing on each run: fa18c-cockpit.glb
# and its points file, in the exterior's frame and origin (true metres, x
# forward, y up, z starboard, origin at FS 456, WL 105, BL 0).
#
# Bones, not parts: every control is a bone of one armature, `cockpit`, its head
# on the control's hinge and its rest unrotated, so a bone is a joint as the
# exterior's nodes are (game/joints.ts poses it from its schedule). The cockpit
# is drawn as a few skinned meshes, one per material, each vertex following one
# bone wholly; what never moves follows the root bone, `fixed`. Each control's
# grip, the part the hand works, goes into the points file's `cockpit` table
# beside its joint: its centre and radius in the joint's frame, and the ring
# size the grips' radii put it in (decision 6, The ring). Legends are records
# for the engine to draw as vector text, never paint.
#
# The instrument panel (#305) is laid from facts.json's layout.panel: each
# module a flat face on its four corners, triangulated from the cockpit photos
# (cockpit-photos.json, cockpit-marking.md), and its parts placed and sized on
# that face from the square-on photo laid flat through them.
#
# --prototype builds the prototype (#302) instead: a guarded toggle, a smooth
# knob, a detented knob, a pushbutton and a handle on a plain plate, their
# shapes and places stand-ins, that proved the bones, the grips and rings, the
# legends and the shadow map in the engine. With it, --copies N lays N sets of
# them (the cost of a whole cockpit's worth of joints); --parts builds each
# control as a node of its own instead of a bone, for the comparison.
#
# The panels wear an atlas painted from Cycles' bakes (paint(), layout.panel
# paint); --draft keeps their flat swatches and skips the bakes, --cache DIR
# keeps the bakes between builds, --keys FILE writes the key they would be
# kept under, and stops.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P cockpit.py -- OUT.glb OUT.json [--draft] [--cache DIR] [--keys FILE] [--layout FILE] [--prototype [--copies N] [--parts]]

import collections, copy, itertools, json, math, sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # cache.py
sys.path.insert(0, str(HERE))   # finish.py
ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
INCH = 0.0254
ORIGIN = {"station": 456, "waterline": 105}
FORWARD, PORT, UP = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))

# the materials (the plan's Materials, fa18c-cockpit.glb): the panels and
# controls, the displays' faces, the HUD's combiner glass, and the warning and
# caution lenses
COLOURS = {"cockpit": (1, 1, 1, 1), "lights": (0.32, 0.2, 0.04, 1), "display": (0.01, 0.012, 0.012, 1), "glass": (1, 1, 1, 1)}
MESHES = {"cockpit": "panels", "lights": "lenses", "display": "screens", "glass": "combiner"}   # each material's skinned mesh, by name
# The cockpit material's finishes (layout.panel finishes, sRGB 0-255): one
# base colour texture, an atlas of flat swatches, each piece's faces mapped
# wholly into its finish's swatch. Set from the layout as the build starts
FINISHES = {}
SWATCH, GRID = 8, 16   # each swatch's side in texels, and swatches a side


def at(station, waterline, buttline):
	# A point given in the jet's stations, inches, buttline positive to starboard
	return Vector(((ORIGIN["station"] - station) * INCH, -buttline * INCH, (waterline - ORIGIN["waterline"]) * INCH))


class Frame:
	# The frame a layout's points are given in, against the jet's stations:
	# the cockpit photos' solve (layout.panel registration), each point and
	# direction it gives turned nose up by its pitch (degrees) about its pivot
	# (FS, WL, BL inches) into the jet's; with no registration, the jet's own
	def __init__(self, spec=None):
		self.pivot = at(*spec["pivot"]) if spec else Vector()
		self.turn = Matrix.Rotation(math.radians(spec["pitch"]) if spec else 0.0, 3, -PORT)   # positive carrying forward toward up
		self.forward, self.up = self.turn @ FORWARD, self.turn @ UP

	def at(self, station, waterline, buttline):
		return self.pivot + self.turn @ (at(station, waterline, buttline) - self.pivot)

	def direction(self, fore, up, starboard):
		return self.turn @ direction(fore, up, starboard)


def placed(module, solved):
	# a module's corners as built: in the solve's frame, or in the jet's where
	# the module says so (`frame`: "jet"), laid against the jet's own walls
	# and consoles rather than read off the photos
	return [(Frame() if module.get("frame") == "jet" else solved).at(*p) for p in module["corners"]]


def exported(vector):
	# A point or direction in the engine's frame
	return [round(vector.x, 5), round(vector.z, 5), round(-vector.y, 5)]


# ---- shapes: closed solids, faces wound outward ----

def frame(normal):
	# the right and up of a face looking along normal (right x up = normal),
	# right level: on a panel facing aft, right is starboard as the pilot sees it
	n = normal.normalized()
	right = UP.cross(n)
	if right.length < 1e-6:
		right = FORWARD.cross(n)   # a level face looking up: right is starboard, up is forward, as the pilot reads it
	right.normalize()
	return right, n.cross(right).normalized()


def prism(outline, base, axis, length):
	# a solid standing length along axis on a closed outline (points about
	# base, counter-clockwise seen from where axis points)
	n = len(outline)
	vertices = [base + p for p in outline] + [base + p + axis * length for p in outline]
	faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
	faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
	return vertices, faces


def cylinder(base, axis, radius, length, sides=16):
	right, up = frame(axis)
	ring = [right * (radius * math.cos(2 * math.pi * k / sides)) + up * (radius * math.sin(2 * math.pi * k / sides)) for k in range(sides)]
	return prism(ring, base, axis.normalized(), length)


def box(centre, normal, width, height, depth):
	# a block whose face square to normal is width by height, depth along normal
	# from centre's plane
	right, up = frame(normal)
	corners = [right * (s * width / 2) + up * (t * height / 2) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	return prism(corners, centre, normal.normalized(), depth)


def slab(centre, right, up, normal, width, height, depth):
	# a block width along right by height along up, standing depth along
	# normal from centre's plane: box() in a face's own axes, not the level
	# ones frame() picks, so a tilted panel's parts stay square to its edges
	corners = [right * (s * width / 2) + up * (t * height / 2) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	if right.cross(up).dot(normal) < 0:
		corners.reverse()
	return prism(corners, centre, normal.normalized(), depth)


def oval(right, up, width, height, corner, normal, steps=5):
	# a rectangle's outline width either side along right and height either
	# side along up, its corners rounded to corner, counter-clockwise seen
	# from where normal points (prism())
	outline = []
	for sx, sy, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
		centre = right * (sx * (width - corner)) + up * (sy * (height - corner))
		for k in range(steps + 1):
			angle = math.radians(start + 90 * k / steps)
			outline.append(centre + right * (corner * math.cos(angle)) + up * (corner * math.sin(angle)))
	if right.cross(up).dot(normal) < 0:
		outline.reverse()
	return outline


def disc(centre, right, up, normal, radius, depth, sides=20):
	# a cylinder standing depth along normal, its seam on right
	ring = [right * (radius * math.cos(2 * math.pi * k / sides)) + up * (radius * math.sin(2 * math.pi * k / sides)) for k in range(sides)]
	if right.cross(up).dot(normal) < 0:
		ring.reverse()
	return prism(ring, centre, normal.normalized(), depth)


def circle(radius, sides=48):
	# a closed polyline round a middle at radius, (across, up) pairs: a ring
	# painted round a control (Cockpit.legend strokes)
	return [(radius * math.cos(2 * math.pi * k / sides), radius * math.sin(2 * math.pi * k / sides)) for k in range(sides + 1)]


def stadium(length, radius, steps=8):
	# a closed polyline round a slot's middle: straight sides length either
	# side of it along up, radius out to either side, its ends half circles
	# (Cockpit.legend strokes)
	out = []
	for end in (1, -1):
		for k in range(steps + 1):
			a = math.pi * k / steps
			out.append((end * radius * math.cos(a), end * (length + radius * math.sin(a))))
	return out + [out[0]]


def tapered(right, up, normal, radius, steps=12):
	# a wedge knob's outline, a teardrop narrowing along up (its pointer): its
	# back a circle 0.8 of radius round a point 0.2 of it back, its nose a
	# circle 0.3 of it round a point 0.7 of it out, the two joined along their
	# outer tangents, so it reaches radius either way along up and 0.8 of it
	# across; counter-clockwise seen from where normal points
	back, nose = (-0.2 * radius, 0.8 * radius), (0.7 * radius, 0.3 * radius)
	# the tangents touch both circles where their outward normals turn this far
	# from up
	turn = math.acos((back[1] - nose[1]) / (nose[0] - back[0]))
	outline = []
	for (centre, r), start, sweep in ((nose, turn, -2 * turn), (back, -turn, -(2 * math.pi - 2 * turn))):
		for k in range(steps + 1):
			a = start + sweep * k / steps   # from up toward right
			outline.append(right * (r * math.sin(a)) + up * (centre + r * math.cos(a)))
	if right.cross(up).dot(normal) < 0:
		outline.reverse()
	return outline


def fluted(right, up, normal, radius, depth, count):
	# a fluted knob's outline: count lands at radius, each half its pitch,
	# between grooves depth deep, each three tenths of it with flanks a tenth
	# of it either side, counter-clockwise seen from where normal points
	outline = []
	for k in range(count):
		for share, r in ((0.0, radius), (0.5, radius), (0.6, radius - depth), (0.9, radius - depth)):
			a = 2 * math.pi * (k + share) / count
			outline.append(right * (r * math.cos(a)) + up * (r * math.sin(a)))
	if right.cross(up).dot(normal) < 0:
		outline.reverse()
	return outline


def facing(vertices, faces, outward):
	# each face turned so its normal points along outward(its centre)
	result = []
	for face in faces:
		points = [vertices[i] for i in face]
		middle = sum(points, Vector()) / len(points)
		if (points[1] - points[0]).cross(points[2] - points[0]).dot(outward(middle)) < 0:
			face = tuple(reversed(face))
		result.append(face)
	return result


def tube(centre, right, up, normal, radius, length, sides=24):
	# an open tube's wall of radius from centre along normal by length, facing
	# in toward its axis (a well's side)
	ring = [right * (radius * math.cos(2 * math.pi * k / sides)) + up * (radius * math.sin(2 * math.pi * k / sides)) for k in range(sides)]
	vertices = [centre + p for p in ring] + [centre + p + normal * length for p in ring]
	faces = [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]
	axis = normal.normalized()
	return vertices, facing(vertices, faces, lambda m: -((m - centre) - axis * (m - centre).dot(axis)))


def annulus(centre, right, up, normal, inner, outer, depth, sides=24):
	# a ring standing depth along normal from centre's plane, inner to outer
	# radius: its outer wall facing out, its inner wall facing the hole, its
	# top and bottom
	axis = normal.normalized()
	rings = []
	for radius, lift in ((outer, 0), (outer, depth), (inner, 0), (inner, depth)):
		rings.append([centre + axis * lift + right * (radius * math.cos(2 * math.pi * k / sides)) + up * (radius * math.sin(2 * math.pi * k / sides)) for k in range(sides)])
	vertices = [p for ring in rings for p in ring]
	ob, ot, ib, it = (k * sides for k in range(4))
	def radial(m):
		d = m - centre
		return d - axis * d.dot(axis)
	faces = []
	for k in range(sides):
		j = (k + 1) % sides
		for face, outward in (((ob + k, ob + j, ot + j, ot + k), radial), ((ib + k, ib + j, it + j, it + k), lambda m: -radial(m)),
				((ot + k, ot + j, it + j, it + k), lambda m: axis), ((ob + k, ob + j, ib + j, ib + k), lambda m: -axis)):
			faces += facing(vertices, [face], outward)
	return vertices, faces


class Face:
	# A flat module's face: its four outer corners in the cockpit's frame,
	# top left, top right, bottom right, bottom left as the pilot sees it. A
	# place on it is (across, down) inches from its top left corner, and its
	# normal points out of the panel toward the pilot. The corners come from
	# the cockpit photos' bundle and need not lie in one plane: the face is
	# the plane through their middle square to their mean diagonals' cross,
	# its axes the mean of its opposite edges, so one corner's error spreads
	# over the face rather than skewing it
	def __init__(self, corners):
		tl, tr, br, bl = corners
		self.centre = (tl + tr + br + bl) / 4
		across = (tr - tl) + (br - bl)
		down = (bl - tl) + (br - tr)
		self.normal = down.cross(across).normalized()
		self.across = (across - self.normal * across.dot(self.normal)).normalized()
		self.down = self.across.cross(self.normal)   # square to both, pointing down the face (normal = down x across)
		self.width = ((tr - tl).length + (br - bl).length) / 2 / INCH
		self.height = ((bl - tl).length + (br - tr).length) / 2 / INCH
		self.origin = self.centre - self.across * (self.width * INCH / 2) - self.down * (self.height * INCH / 2)

	def at(self, across, down, out=0.0):
		# the point (across, down) inches from the top left, out inches proud
		return self.origin + self.across * (across * INCH) + self.down * (down * INCH) + self.normal * (out * INCH)

	def sunk(self, depth):
		# the same face moved depth inches back into the panel: the floor of a
		# well a part stands in
		face = copy.copy(self)
		face.origin = self.origin - self.normal * (depth * INCH)
		face.centre = self.centre - self.normal * (depth * INCH)
		return face


# ---- the panel's parts, each on a face (inches in the face's frame) ----

def plate(c, face, depth, finish="black", outline=None):
	# the module's front plate, its face on the face's plane, depth behind it:
	# the face's rectangle, or where outline gives its corners in order round
	# it ([across, down] inches) a plate cut to them, a corner chamfered
	if outline:
		if sum(u0 * v1 - u1 * v0 for (u0, v0), (u1, v1) in zip(outline, outline[1:] + outline[:1])) > 0:
			outline = outline[::-1]   # counter-clockwise as the pilot sees it (the sum is positive for clockwise, down being down)
		points = [face.across * (u * INCH) + face.down * (v * INCH) for u, v in outline]
		c.piece("cockpit", prism(points, face.origin - face.normal * (depth * INCH), face.normal, depth * INCH), finish=finish)
		return
	c.piece("cockpit", slab(face.centre - face.normal * (depth * INCH), face.across, -face.down, face.normal, face.width * INCH, face.height * INCH, depth * INCH), finish=finish)


def key(c, name, face, at, width, height, proud, travel, drive, finish="black"):
	# a momentary square key or pushbutton cap: pressed in along the face's
	# normal by travel inches while held
	hinge = face.at(*at)
	c.joint(name, hinge, "slide", face.normal, drive, [[0, 0], [1, -travel * INCH]], momentary=True)
	c.piece("cockpit", slab(hinge, face.across, -face.down, face.normal, width * INCH, height * INCH, proud * INCH), name, finish)
	c.grip(name, face.at(*at, proud), math.hypot(width, height) / 2 * INCH)


def button(c, name, face, at, radius, proud, travel, drive, finish="black"):
	# a momentary round pushbutton
	hinge = face.at(*at)
	c.joint(name, hinge, "slide", face.normal, drive, [[0, 0], [1, -travel * INCH]], momentary=True)
	c.piece("cockpit", disc(hinge, face.across, -face.down, face.normal, radius * INCH, proud * INCH, 16), name, finish)
	c.grip(name, face.at(*at, proud), radius * INCH)


def knob(c, name, face, at, radius, proud, turn, drive, positions=None, sides=20, skirt=None, finish="knob", slide=None, centre=None, inner=None, crank=None, paddle=None, rim=None, detents=None, well=False, flutes=None, pointer_kind=None, group="panel", shape=None):
	# a knob turning about its shaft, square to the face: turn radians
	# clockwise as the pilot sees it over its drive's travel, smooth or in
	# positions detents (keys from 0 to positions - 1); a pointer ridge on
	# its cap marks where it points; skirt (radius, proud) a wider base.
	# slide (name, travel inches: out positive, a pull; in negative, a push;
	# momentary where it springs back) a joint along the shaft carrying the
	# knob, pulled or pushed with it; centre (name, radius, travel, finish) a
	# pushbutton in its cap, riding it; inner (name, radius, proud, turn) a
	# smaller knob on the same shaft standing out of it, turning on its own;
	# detents (degrees clockwise from up as the pilot sees it, one a position
	# in turning order) where each position points, read off the legends
	# round it: its pointer built at the first, each key the turn to its own.
	# flutes (count, depth inches) its side fluted, shape and pointer_kind
	# its body and the mark in place of the ridge (cap()); a skirt's third
	# item (count, depth inches) scallops its side
	hinge = face.at(*at)
	parent = "fixed"
	start = 0.0
	if detents:
		if positions not in (None, len(detents)):
			raise ValueError(f"knob {name}: {positions} positions against {len(detents)} detents")
		positions, start = len(detents), math.radians(detents[0])
	pointer = -face.down * math.cos(start) + face.across * math.sin(start)   # where the pointer ridge points at its drive's 0
	beside = face.across * math.cos(start) + face.down * math.sin(start)
	if slide and name:
		travel = slide["travel"] * INCH
		kind = {"momentary": True} if slide.get("momentary") else {"positions": 2}
		c.joint(slide["name"], hinge, "slide", face.normal, f"cockpit.{slide['name']}", [[0, 0], [1, travel]], **kind)
		c.grip(slide["name"], face.at(*at, proud), radius * INCH)
		parent = slide["name"]
	if positions:
		keys = [[k, -math.radians(d - detents[0])] for k, d in enumerate(detents)] if detents else [[0, 0], [positions - 1, -turn]]
		c.joint(name, hinge, "rotate", face.normal, drive, keys, parent=parent, positions=positions)
	else:
		c.joint(name, hinge, "rotate", face.normal, drive, [[0, 0], [1, -turn]], parent=parent, smooth=True)
	if skirt:
		if len(skirt) > 2:
			# a scalloped skirt: (count, depth inches) round its side
			count, depth = skirt[2]
			c.piece("cockpit", prism(fluted(face.across, -face.down, face.normal, skirt[0] * INCH, depth * INCH, count), hinge, face.normal.normalized(), skirt[1] * INCH), name, finish)
		else:
			c.piece("cockpit", disc(hinge, face.across, -face.down, face.normal, skirt[0] * INCH, skirt[1] * INCH, sides), name, finish)
	cap(c, name, hinge, face, pointer, beside, radius, proud, finish, sides, flutes, shape, pointer_kind, group,
		lift=rim["height"] if rim else 0.0, hole=rim["inner"] if rim else 0.0)
	hole = inner["radius"] if inner else rim["inner"] if rim else 0
	if hole:
		# the cap's middle is another part's (an inner knob, a button in the collar): the grip on the cap's ring
		# between them, on the side toward the eye, riding the knob's mount
		# (the far side for a knob down in a well, whose near side lies under the well's rim), on the collar's top
		top = proud + (rim["height"] if rim else 0)
		side = -1 if well else 1
		c.grip(name, face.at(*at, top) + toward(face, hinge) * (side * (hole + radius) / 2 * INCH), max(radius, skirt[0] if skirt else 0) * INCH, parent)
	else:
		c.grip(name, face.at(*at, proud), max(radius, skirt[0] if skirt else 0) * INCH)
	if rim:
		# a collar round its cap's edge, its top rim standing height above the
		# cap, inner the hole's radius (a button set down inside it)
		c.piece("cockpit", annulus(hinge + face.normal * (proud * INCH), face.across, -face.down, face.normal, rim["inner"] * INCH, radius * INCH, rim["height"] * INCH, sides), name, rim.get("finish", finish))
	if centre and name:
		top = hinge + face.normal * (proud * INCH)
		c.joint(centre["name"], top, "slide", face.normal, f"cockpit.{centre['name']}", [[0, 0], [1, -centre.get("travel", 0.05) * INCH]], parent=name, momentary=True)
		c.piece("cockpit", disc(top, face.across, -face.down, face.normal, centre["radius"] * INCH, centre.get("proud", 0.06) * INCH, 16), centre["name"], centre.get("finish", "black"))
		c.grip(centre["name"], top + face.normal * (centre.get("proud", 0.06) * INCH), centre["radius"] * INCH)
	if paddle and name:
		# a paddle grip on the knob (the wing fold handle): length inches from
		# the shaft, angle degrees from up toward across at rest, width
		# across, standing out inches from the face, turning with the knob
		turn_ = math.radians(paddle.get("angle", 0))
		along = -face.down * math.cos(turn_) + face.across * math.sin(turn_)
		side = face.normal.cross(along)
		middle = hinge + face.normal * (paddle["out"] * INCH) + along * (paddle["length"] / 2 * INCH)
		c.piece("cockpit", slab(middle - face.normal * (0.12 * INCH), along, side, face.normal, paddle["length"] * INCH, paddle["width"] * INCH, 0.25 * INCH), name, finish)
		c.grip(name, middle + along * (paddle["length"] / 4 * INCH), paddle["width"] * INCH)
	if crank and name:
		# a crank handle fitted in the knob's socket, turning with it: an arm
		# across the face to a grip standing out, shown only while fitted
		# (motion show: the skinned cockpit hides its vertices by the joint)
		top = hinge + face.normal * (proud * INCH)
		end = top - face.down * (crank["length"] * INCH)
		c.joint(crank["name"], top, "show", face.normal, f"cockpit.{crank['name']}", [[0, 0], [1, 1]], parent=name, positions=2)
		c.piece("cockpit", swept([top, end], crank.get("arm", 0.15) * INCH, 10), crank["name"], crank.get("finish", "grey"))
		c.piece("cockpit", cylinder(end, face.normal, crank["radius"] * INCH, crank["grip"] * INCH, 12), crank["name"], "black")
		c.grip(crank["name"], end + face.normal * (crank["grip"] / 2 * INCH), crank["radius"] * 2 * INCH)
	if inner:
		top = hinge + face.normal * (proud * INCH)
		c.joint(inner["name"], top, "rotate", face.normal, f"cockpit.{inner['name']}", [[0, 0], [1, -math.radians(inner.get("turn", 270))]], parent=parent, smooth=True)
		cap(c, inner["name"], top, face, -face.down, face.across, inner["radius"], inner["proud"], inner.get("finish", finish), sides,
			inner.get("flutes"), None, inner.get("pointer"), group)
		c.grip(inner["name"], top + face.normal * (inner["proud"] * INCH), inner["radius"] * INCH)


def ringed(c, face, part, group):
	# a ring painted on the face round a toggle's pivot or a knob's shaft,
	# lit with its module's legends: part's ring [radius, the capitals'
	# height whose stroke it is drawn in], inches
	if "ring" in part:
		radius, height = part["ring"]
		c.legend("", face.at(*part["at"], 0.01), face.normal, height * INCH, group, "fixed", face.across, strokes=[circle(radius * INCH)])


def cap(c, name, hinge, face, pointer, beside, radius, proud, finish, sides, flutes=None, shape=None, mark=None, group="panel", lift=0.0, hole=0.0):
	# A knob's body standing proud inches from hinge on the face, riding the
	# joint name, and the mark on it saying where it points (pointer and
	# beside the face's unit vectors along and across the mark at its drive's
	# 0). shape None a round cap (flutes (count, depth inches) its side in
	# lands and grooves, the cap's edge toothed), "wedge" a teardrop narrowing
	# to a nose along the pointer (tapered()), "bar" a raised bar across a low
	# round base. mark None a raised ridge; "slot" a black slot from near the
	# middle to the rim, its white outline painted in it; "arrow" a black notch
	# inside the rim holding a white arrow; "line" a white line painted out to
	# the rim; "dot" a white dot near the rim; "tab" a tab standing past the
	# rim, its outline painted along it; "none" nothing. Each painted mark is a
	# legend in group's ink riding the knob, in the 0.12 in legends' stroke,
	# lift inches over the cap (a collar's top, whose hole inches across the
	# middle a line starts outside)
	r = radius * INCH
	normal = face.normal.normalized()
	top = hinge + normal * (proud * INCH)
	surface = top + normal * (lift * INCH)   # where a line or a dot is painted
	joint = name if name in c.hinges else "fixed"
	# a legend's up (its normal across its right, beside) is the pointer, a
	# face's down being its across across its normal: the marks are drawn
	# with the pointer up
	def paint(at, lines):
		c.legend("", at + normal * (0.006 * INCH), face.normal, 0.12 * INCH, group, joint, beside, strokes=lines)
	inside = r   # how far out along the pointer the cap's top stays whole across a mark's width
	if shape == "wedge":
		c.piece("cockpit", prism(tapered(beside, pointer, normal, r), hinge, normal, proud * INCH), name, finish)
		width = 0.4
	elif shape == "bar":
		c.piece("cockpit", disc(hinge, face.across, -face.down, face.normal, r, proud * 0.35 * INCH, sides), name, finish)
		c.piece("cockpit", slab(hinge, beside, pointer, normal, r * 0.42, r * 2, proud * INCH), name, finish)
		width = 0.25
	elif shape is None:
		if flutes:
			count, depth = flutes
			c.piece("cockpit", prism(fluted(face.across, -face.down, face.normal, r, depth * INCH, count), hinge, normal, proud * INCH), name, finish)
			inside = r - depth * INCH
		else:
			c.piece("cockpit", disc(hinge, face.across, -face.down, face.normal, r, proud * INCH, sides), name, finish)
		width = 0.57
	else:
		raise ValueError(f"knob {name}: shape {shape} is none of wedge, bar")
	if mark == "slot":
		# from 0.05 to 0.85 of the radius out, its corners inside a fluted
		# cap's grooves, a wedge's nose and a bar's top
		middle = top + pointer * (r * 0.45)
		c.piece("cockpit", slab(middle, beside, pointer, normal, r * width, r * 0.8, 0.005 * INCH), name, "black")
		paint(middle, [stadium(r * 0.25, r * width * 0.184)])
	elif mark == "arrow":
		# the notch from 0.15 of the radius out to 0.85, as wide as stays
		# inside the grooves, up to 0.6 of the radius; the arrow pointing out
		half = min(r * 0.3, math.sqrt(max(inside ** 2 - (r * 0.85) ** 2, 0.0)))
		middle = top + pointer * (r * 0.5)
		c.piece("cockpit", slab(middle, beside, pointer, normal, half * 2, r * 0.7, 0.005 * INCH), name, "black")
		paint(middle, [[(0, -r * 0.22), (0, r * 0.26)], [(-half * 0.6, r * 0.06), (0, r * 0.26), (half * 0.6, r * 0.06)]])
	elif mark == "line":
		start = max(0.2, hole / radius + 0.05) * r
		paint(surface, [[(0, start), (0, r * 0.92)]])
	elif mark == "dot":
		paint(surface + pointer * (r * 0.7), [circle(0.012 * INCH, 12)])
	elif mark == "tab":
		# a fin as tall as the cap from its middle to 1.5 of its radius out
		c.piece("cockpit", slab(hinge + pointer * (r * 0.75), beside, pointer, normal, r * 0.35, r * 1.5, proud * INCH), name, finish)
		paint(top + pointer * (r * 0.8), [stadium(r * 0.55, r * 0.09)])
	elif mark is None:
		c.piece("cockpit", slab(top + pointer * (r * 0.45), beside, pointer, normal, r * 0.18, r * 0.9, 0.03 * INCH), name, finish)
	elif mark != "none":
		raise ValueError(f"knob {name}: pointer {mark} is none of slot, arrow, line, dot, tab, none")


def smoothed(o):
	# An object's faces shaded smooth but across edges turning more than 46
	# degrees (a box's corners, a cap's rim, a hexagon's), so the round parts
	# read round, an eight-sided tube's 45 degrees a face included, where flat
	# faces showed each facet; each corner's normal weighted by its faces'
	# areas, so a broad face beside a narrow one across a smooth edge stays
	# flat and the narrow one takes the turn
	mesh = o.data
	mesh.set_sharp_from_angle(angle=math.radians(46))   # in Blender 5 this shades every face smooth too
	weighted = o.modifiers.new("weighted", "WEIGHTED_NORMAL")
	weighted.mode = "FACE_AREA"
	weighted.keep_sharp = True
	with bpy.context.temp_override(object=o, active_object=o):
		bpy.ops.object.modifier_apply(modifier=weighted.name)
	if not mesh.has_custom_normals:
		raise RuntimeError(f"{o.name}: the area-weighted normals did not apply")


def toward(face, point):
	# the way across a face from point toward the design eye, square to the face's normal (down the face where the
	# eye stands square over it)
	eye = at(FACTS["layout"]["eye"]["station"], FACTS["layout"]["eye"]["waterline"], 0)
	way = eye - point
	way -= face.normal * way.dot(face.normal)
	return way.normalized() if way.length > 1e-6 else face.down.copy()


def toggle(c, name, face, at, positions, throw, drive, length=0.55, horizontal=False, rest=0, bezel=None, bushing="black"):
	# a toggle switch: its bat swings about a pivot on the face, up and down
	# (or across, horizontal) throw radians each side of the middle over its
	# positions, listed first-up (or first-left); a round boss at its foot in
	# bushing's finish (dark, or a coloured bushing), the bat and its tip bare
	# metal, and where bezel gives a radius, a bright ring round a well in it
	hinge = face.at(*at)
	if bezel:
		c.piece("cockpit", disc(hinge, face.across, -face.down, face.normal, bezel * INCH, 0.03 * INCH, 24), finish="grey")
		c.piece("cockpit", disc(hinge, face.across, -face.down, face.normal, (bezel - 0.03) * INCH, 0.035 * INCH, 24), finish=bushing)
	# a turn about across swings the bat's tip toward down (normal = down x
	# across), one about down toward the left: the first position up takes
	# the negative turn about across, the first left the positive about down
	axis = face.down if horizontal else face.across
	sense = 1 if horizontal else -1
	steps = [sense * (throw - 2 * throw * k / (positions - 1)) for k in range(positions)] if positions > 1 else [0]
	c.joint(name, hinge, "rotate", axis, drive, [[k, s] for k, s in enumerate(steps)], positions=positions)
	c.piece("cockpit", disc(hinge, face.across, -face.down, face.normal, 0.22 * INCH, 0.06 * INCH, 12), finish=bushing)
	c.piece("cockpit", cylinder(hinge, face.normal, 0.08 * INCH, length * INCH, 8), name, "metal")
	c.piece("cockpit", cylinder(hinge + face.normal * (length * INCH), face.normal, 0.12 * INCH, 0.1 * INCH, 10), name, "metal")
	c.grip(name, face.at(*at, length + 0.05), 0.16 * INCH)


def rocker(c, name, face, at, positions, throw, drive, width, length, proud, angle=0.0, finish="grey", group="panel", pivot=0.15):
	# a rocker switch: an oblong cap width inches across and length along, its
	# corners rounded, standing proud on the face (and sunk 0.1 in into it, so
	# tilted its raised end's foot stays under the face), rocking about the
	# line across its middle pivot inches under the face (its shaft inside the
	# panel) throw radians each way over its positions; its length runs angle
	# degrees from the face's up toward its across, and its first position
	# presses in the end it runs toward (the top, or the end turned from it);
	# a diamond painted on its top from end to end in group's ink, riding it
	t = math.radians(angle)
	along = -face.down * math.cos(t) + face.across * math.sin(t)   # toward its first end
	across = face.across * math.cos(t) + face.down * math.sin(t)
	hinge = face.at(*at, -pivot)
	# a turn about across swings along toward the normal (across x along =
	# normal): pressing the first end in is the negative turn
	steps = [-(throw - 2 * throw * k / (positions - 1)) for k in range(positions)]
	c.joint(name, hinge, "rotate", across, drive, [[k, s] for k, s in enumerate(steps)], positions=positions)
	w, l = width * INCH, length * INCH
	c.piece("cockpit", prism(oval(across, along, w / 2, l / 2, min(w, l) * 0.2, face.normal), face.at(*at, -0.1), face.normal.normalized(), (proud + 0.1) * INCH), name, finish)
	top = face.at(*at, proud)
	c.legend("", top + face.normal.normalized() * (0.006 * INCH), face.normal, 0.12 * INCH, group, name, across,
		strokes=[[(0, l * 0.4), (w * 0.32, 0), (0, -l * 0.4), (-w * 0.32, 0), (0, l * 0.4)]])
	c.grip(name, top, math.hypot(width, length) / 2 * INCH)


def stripes(c, face, centre, width, height, spec, bone=None):
	# black warning stripes on a part's top (centre on it): bands
	# spec["width"] inches wide every spec["spacing"], running spec["angle"]
	# degrees anticlockwise from across as the pilot sees it, cut to the
	# part's width x height rectangle, 0.01 in proud of its top
	turn = math.radians(spec["angle"])
	square = (-math.sin(turn), math.cos(turn))   # across the bands
	def cut(polygon, offset, keep):
		# the part of a convex polygon on one side of the line square . p = offset
		result = []
		for k, p in enumerate(polygon):
			q = polygon[(k + 1) % len(polygon)]
			a, b = keep * (square[0] * p[0] + square[1] * p[1] - offset), keep * (square[0] * q[0] + square[1] * q[1] - offset)
			if a >= 0:
				result.append(p)
			if a * b < 0:
				t = a / (a - b)
				result.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
		return result
	rectangle = [(-width / 2, -height / 2), (width / 2, -height / 2), (width / 2, height / 2), (-width / 2, height / 2)]
	reach = max(abs(square[0] * u + square[1] * v) for u, v in rectangle)
	count = math.ceil(reach / spec["spacing"])
	for k in range(-count, count + 1):
		band = cut(cut(rectangle, k * spec["spacing"] - spec["width"] / 2, 1), k * spec["spacing"] + spec["width"] / 2, -1)
		if len(band) >= 3:
			outline = [face.across * (u * INCH) - face.down * (v * INCH) for u, v in band]
			c.piece("cockpit", prism(outline, centre, face.normal, 0.01 * INCH), bone or "fixed", "black")


def guard(c, name, face, at, width, length, proud, opening, drive, hinge="top", finish="yellow", bands=None, bars=None):
	# a switch guard: a cover width inches across and length along the face
	# from its hinged edge (at: that edge's middle on the face), standing proud,
	# hinged along its top edge (the cover hanging down from it) or its
	# bottom edge, its free end lifting toward the pilot over opening radians
	# between its two positions (closed, open), a barrel along the hinged
	# edge; bands its stripes (stripes()); bars a width (inches) where the
	# cover is an open frame of four bars round what it guards, not a plate
	sense = 1 if hinge == "top" else -1
	c.joint(name, face.at(*at, proud / 2), "rotate", face.across * -sense, drive, [[0, 0], [1, opening]], positions=2)
	# the barrel along the hinged edge, fixed to the panel, its pin the hinge
	c.piece("cockpit", cylinder(face.at(at[0] - width / 2, at[1], proud / 2), face.across, proud / 2 * INCH, width * INCH, 12))
	if bars:
		middle = at[1] + sense * length / 2
		for u, v, w, h in ((at[0], at[1] + sense * bars / 2, width, bars), (at[0], at[1] + sense * (length - bars / 2), width, bars),
				(at[0] - (width - bars) / 2, middle, bars, length), (at[0] + (width - bars) / 2, middle, bars, length)):
			c.piece("cockpit", slab(face.at(u, v), face.across, -face.down, face.normal, w * INCH, h * INCH, proud * INCH), name, finish)
		c.grip(name, face.at(at[0] + (width - bars) / 2, at[1] + sense * (length - bars / 2), proud), min(width, length) / 2 * INCH)   # on its free end's corner over a side bar, as far as the frame goes from the switch's bat standing up through it
		return
	c.piece("cockpit", slab(face.at(at[0], at[1] + sense * length / 2), face.across, -face.down, face.normal, width * INCH, length * INCH, proud * INCH), name, finish)
	if bands:
		stripes(c, face, face.at(at[0], at[1] + sense * length / 2, proud), width, length, bands, name)
	c.grip(name, face.at(at[0], at[1] + sense * length * 0.75, proud), min(width, length) / 2 * INCH)


def lens(c, face, at, width, height, proud=0.04):
	# a lit legend's lens, flush with its frame
	c.piece("lights", slab(face.at(*at), face.across, -face.down, face.normal, width * INCH, height * INCH, proud * INCH))


LAMPS = ("red", "amber", "green", "white")   # the colours a warning light may light in


def lamp(c, name, face, at, width, height, proud, colour, finish="black", joint=None, out=0.0, draw=True):
	# a warning light's lens, dark until lit: drawn in the finish it reads
	# unlit, and, where it has a name, recorded for the engine to light in
	# its colour (its top's centre, normal, across and up on the face, its
	# size in metres); joint the control it rides and out how far that
	# control's top stands from the face, for a push light, whose key's own
	# top is its lens (draw False)
	if colour not in LAMPS:
		raise ValueError(f"lamp {name}: colour {colour} is none of {LAMPS}")
	bone = joint or "fixed"
	if draw:
		c.piece("cockpit", slab(face.at(*at, out), face.across, -face.down, face.normal, width * INCH, height * INCH, proud * INCH), bone, finish)
	if name:
		c.lamps[name] = {"at": exported(face.at(*at, out + proud) - c.hinges[bone]), "normal": exported(face.normal), "right": exported(face.across),
			"up": exported(-face.down), "size": [round(width * INCH, 5), round(height * INCH, 5)], "colour": colour, "joint": bone}


def spheroid(centre, axis, radius, length, sides=16, levels=8):
	# a closed round body about axis: radius across, length along it, its
	# middle at centre (a sphere where length is twice radius)
	right, up = frame(axis)
	a = axis.normalized()
	rings = []
	for k in range(1, levels):
		phi = math.pi * k / levels - math.pi / 2
		r, h = radius * math.cos(phi), length / 2 * math.sin(phi)
		rings.append([centre + a * h + right * (r * math.cos(2 * math.pi * j / sides)) + up * (r * math.sin(2 * math.pi * j / sides)) for j in range(sides)])
	return loft(rings)


def handle(c, name, centre, across, axis, grip, finish):
	# a lever's or a pull's grip about centre: a wheel (a disc turning on
	# across, size its diameter, thickness its width), a ball (size its
	# diameter) or a T (a bar size long along across, thickness its
	# diameter), axis the stem it ends
	shape, size, thickness = grip["shape"], grip["size"], grip.get("thickness", 0.3)
	if shape == "wheel":
		c.piece("cockpit", cylinder(centre - across * (thickness / 2 * INCH), across, size / 2 * INCH, thickness * INCH, 24), name, finish)
	elif shape == "ball":
		c.piece("cockpit", spheroid(centre, axis, size / 2 * INCH, size * INCH), name, finish)
	elif shape == "t":
		c.piece("cockpit", cylinder(centre - across * (size / 2 * INCH), across, thickness / 2 * INCH, size * INCH, 12), name, finish)
	elif shape == "ring":
		# a D-ring standing out along axis, the hand through it along across x axis
		r, path = (size - thickness) / 2 * INCH, []
		middle = centre + axis.normalized() * r
		for k in range(1, 24):
			t = 2 * math.pi * k / 24
			path.append(middle - axis.normalized() * (r * math.cos(t)) + across * (r * math.sin(t)))
		c.piece("cockpit", swept(path, thickness / 2 * INCH, 10), name, finish)
	else:
		raise ValueError(f"{name}: unknown grip shape {shape}")


def lever(c, name, face, at, length, rest, throw, drive, positions=2, grip=None, finish="grey", shaft=0.12, extra=None):
	# a lever pivoted at a point on the face, its shaft standing rest radians
	# from the face's up toward the pilot (0 lying up along the face, pi/2
	# straight out), length inches from its pivot to its grip's middle,
	# swinging throw radians about the face's across over its positions (a
	# positive throw carries it toward down: a turn about across swings out
	# toward down), drive 0 at rest; its grip (handle()) on its end
	# extra: bands (its shaft striped in its finish and black, each band
	# about that many inches long), momentary (it springs back to its first position), twist
	# (name, turns: degrees clockwise as seen down the shaft from its grip,
	# one a position from 0) a turn about its shaft, pull (name, travel
	# inches) a pull out along its shaft, each riding the last, and button
	# (name, radius, travel) a pushbutton on its grip's end, riding them; lamp
	# (name, colour) a light inside its grip, lit through the grip's rim toward
	# the pilot (the gear handle's)
	extra = extra or {}
	hinge = face.at(*at)
	along = -face.down * math.cos(rest) + face.normal * math.sin(rest)
	kind = {"momentary": True} if extra.get("momentary") else {"positions": positions}
	if positions:
		steps = [throw * k / (positions - 1) for k in range(positions)]
		c.joint(name, hinge, "rotate", face.across, drive, [[k, s] for k, s in enumerate(steps)], **kind)
	else:   # no detents: anywhere over its throw (a friction lever)
		c.joint(name, hinge, "rotate", face.across, drive, [[0, 0], [1, throw]], smooth=True)
	c.piece("cockpit", disc(hinge, face.across, -face.down, face.normal, shaft * 2.2 * INCH, 0.06 * INCH, 16))
	grip = grip or {"shape": "ball", "size": 0.6}
	end = hinge + along * (length * INCH)
	bone = name
	if name and "twist" in extra:
		twist = extra["twist"]
		c.joint(twist["name"], hinge, "rotate", -along, f"cockpit.{twist['name']}", [[k, math.radians(a)] for k, a in enumerate(twist["turns"])], parent=bone, positions=len(twist["turns"]))
		c.grip(twist["name"], end, grip["size"] / 2 * INCH)
		bone = twist["name"]
	if name and "pull" in extra:
		pulled = extra["pull"]
		c.joint(pulled["name"], hinge, "slide", along, f"cockpit.{pulled['name']}", [[0, 0], [1, pulled["travel"] * INCH]], parent=bone, positions=2)
		c.grip(pulled["name"], end, grip["size"] / 2 * INCH)
		bone = pulled["name"]
	bands = extra.get("bands")
	if bands:
		# its shaft striped: bands inches long in turn its finish and black, from its pivot
		count = max(1, round(length / bands))
		for k in range(count):
			c.piece("cockpit", cylinder(hinge + along * (length * k / count * INCH), along, shaft * INCH, length / count * INCH, 12), bone, finish if k % 2 == 0 else "black")
	else:
		c.piece("cockpit", cylinder(hinge, along, shaft * INCH, length * INCH, 12), bone, finish)
	handle(c, bone, end, face.across, along, grip, grip.get("finish", finish))
	c.grip(name, end, grip["size"] / 2 * INCH)
	if name and "lamp" in extra:
		light = extra["lamp"]
		if light["colour"] not in LAMPS:
			raise ValueError(f"lamp {light['name']}: colour {light['colour']} is none of {LAMPS}")
		c.lamps[light["name"]] = {"at": exported(end + face.normal * (grip["size"] / 2 * INCH) - c.hinges[bone]), "normal": exported(face.normal),
			"right": exported(face.across), "up": exported(along.normalized()),
			"size": [round(grip.get("thickness", 0.3) * INCH, 5), round(grip["size"] * INCH, 5)], "colour": light["colour"], "joint": bone}
	if name and "button" in extra:
		button_spec = extra["button"]
		tip = end + along * ((grip.get("thickness", 0.3) / 2 if grip["shape"] == "t" else grip["size"] / 2) * INCH)
		right, up = frame(along)[:2]
		c.joint(button_spec["name"], tip, "slide", along, f"cockpit.{button_spec['name']}", [[0, 0], [1, -button_spec.get("travel", 0.05) * INCH]], parent=bone, momentary=True)
		c.piece("cockpit", disc(tip, right, up, along, button_spec["radius"] * INCH, 0.08 * INCH, 12), button_spec["name"], button_spec.get("finish", "black"))
		c.grip(button_spec["name"], tip, button_spec["radius"] * INCH)


def pull(c, name, face, at, stem, travel, drive, grip, finish="black", radius=0.12, twist=None):
	# a handle pulled straight out of the face (a T-handle, a D-ring): its
	# stem stem inches out to its grip (handle()), travel inches out when
	# pulled, the drive's two positions in and out; twist (name, turns:
	# degrees anticlockwise as the pilot sees it, one a position from 0) a
	# joint turning the handle about its stem, riding the pull
	hinge = face.at(*at)
	c.joint(name, hinge, "slide", face.normal, drive, [[0, 0], [1, travel * INCH]], positions=2)
	bone = name
	if twist and name:
		turns = twist["turns"]
		c.joint(twist["name"], hinge, "rotate", face.normal, f"cockpit.{twist['name']}", [[k, math.radians(t)] for k, t in enumerate(turns)], parent=name, positions=len(turns))
		bone = twist["name"]
	c.piece("cockpit", cylinder(hinge, face.normal, radius * INCH, stem * INCH, 12), bone, finish)
	end = hinge + face.normal * (stem * INCH)
	handle(c, bone, end, face.across, face.normal, grip, grip.get("finish", finish))
	middle = end + face.normal * ((grip["size"] - grip.get("thickness", 0.3)) / 2 * INCH) if grip["shape"] == "ring" else end
	c.grip(name, middle, grip["size"] / 2 * INCH)
	if twist and name:
		c.grip(twist["name"], middle, grip["size"] / 2 * INCH)


def vent(c, face, at, radius, proud, finish="black"):
	# an eyeball air outlet: its bezel ring radius inches standing proud, the
	# ball domed in it and the nozzle's dark mouth in the ball, fixed
	centre = face.at(*at)
	c.piece("cockpit", disc(centre, face.across, -face.down, face.normal, radius * INCH, proud * INCH, 24), finish=finish)
	ball = radius * 0.72
	c.piece("cockpit", spheroid(face.at(*at, proud), face.normal, ball * INCH, ball * 0.9 * INCH, 20, 8), finish="grey")
	c.piece("cockpit", disc(face.at(*at, proud + ball * 0.4), face.across, -face.down, face.normal, ball * 0.3 * INCH, 0.02 * INCH, 16), finish="black")


def screen(c, name, face, corners, recess=0.2):
	# a display's glass, set back into its bezel: corners (across, down) of
	# its window, top left round to bottom left
	points = [face.at(u, v, -recess) for u, v in corners]
	c.screens[name] = [exported(p) for p in points]
	c.piece("display", (points if face.normal.dot((points[1] - points[0]).cross(points[3] - points[0])) > 0 else points[::-1], [tuple(range(4))]))


def dial(c, name, face, at, flange, radius, proud=0.3):
	# a round instrument in its case: the case's square flange standing proud
	# of the panel, a bezel ring round the dial and the dial's face just in
	# front of the flange; the dial recorded (centre, normal, radius) for the
	# engine's needles and markings
	centre = face.at(*at)
	c.piece("cockpit", slab(centre, face.across, -face.down, face.normal, flange * INCH, flange * INCH, proud * INCH))
	c.piece("cockpit", disc(centre + face.normal * (proud * INCH), face.across, -face.down, face.normal, (radius + 0.12) * INCH, 0.12 * INCH, 40))
	dial_face = centre + face.normal * ((proud + 0.13) * INCH)
	c.piece("display", disc(dial_face, face.across, -face.down, face.normal, radius * INCH, 0.01 * INCH, 40))
	c.dials[name] = {"centre": exported(dial_face + face.normal * (0.01 * INCH)), "normal": exported(face.normal), "up": exported(-face.down), "radius": round(radius * INCH, 5)}   # its centre on its top surface, where the needles lie


def strip(c, face, start, end, width, proud, finish, screws, head, swing=None):
	# a bar width inches across standing proud on the face from start to end
	# ((across, down) inches), its screw heads (head: radius, proud, finish)
	# standing on its top at their places on the face; swing (name, throw
	# degrees, knob: size and proud) makes it a lever lying on the face,
	# turning about the face's normal at start anywhere over its throw, a
	# knob standing on its end
	a, b = face.at(*start), face.at(*end)
	along = (b - a).normalized()
	across = face.normal.cross(along)
	bone = "fixed"
	if swing:
		bone = swing["name"]
		c.joint(bone, a, "rotate", face.normal, f"cockpit.{bone}", [[0, 0], [1, math.radians(swing["throw"])]], smooth=True)
		knob_spec = swing["knob"]
		c.piece("cockpit", slab(b, along, across, face.normal, knob_spec["size"][0] * INCH, knob_spec["size"][1] * INCH, knob_spec["proud"] * INCH), bone, knob_spec.get("finish", finish))
		c.grip(bone, b + face.normal * (knob_spec["proud"] * INCH), max(knob_spec["size"]) * INCH)
	c.piece("cockpit", slab((a + b) / 2, along, across, face.normal, (b - a).length, width * INCH, proud * INCH), bone, finish=finish)
	for u, v in screws:
		c.piece("cockpit", disc(face.at(u, v, proud), along, across, face.normal, head.get("radius", 0.08) * INCH, head.get("proud", 0.02) * INCH, 10),
			finish=head.get("finish", "screw"))


def brush(c, face, start, end, width, finish="brush", lip=0.03, crease=0.0, depth=0.1):
	# a slot's brushes from start to end ((across, down) inches, the slot's
	# middle), width inches across: the hair lip inches proud at the slot's
	# sides, falling to crease along its middle where the two brushes meet,
	# a solid depth inches deep behind the face
	a, b = face.at(*start), face.at(*end)
	along = (b - a).normalized()
	across = face.normal.cross(along)
	w, n = width * INCH / 2, face.normal * INCH
	section = [across * -w - n * depth, across * w - n * depth, across * w + n * lip, n * crease, across * -w + n * lip]
	area = sum(p.cross(q).dot(along) for p, q in zip(section, section[1:] + section[:1]))
	if area < 0:
		section.reverse()
	c.piece("cockpit", prism(section, a, along, (b - a).length), finish=finish)


# ---- the armature, its meshes and the points file ----

def swatch(finish):
	# the middle of a finish's swatch in the atlas (UV, Blender's: v up)
	k = sorted(FINISHES).index(finish)
	row, column = divmod(k, GRID)
	return (column + 0.5) / GRID, (row + 0.5) / GRID


def atlas():
	# the cockpit material's base colour: each finish's swatch flat, in the
	# texture's sRGB
	side = SWATCH * GRID
	pixels = [0.0] * (side * side * 4)
	for k, finish in enumerate(sorted(FINISHES)):
		row, column = divmod(k, GRID)
		rgb = [c / 255 for c in FINISHES[finish]]
		for y in range(row * SWATCH, (row + 1) * SWATCH):
			for x in range(column * SWATCH, (column + 1) * SWATCH):
				i = 4 * (y * side + x)
				pixels[i: i + 4] = [*rgb, 1.0]
	image = bpy.data.images.new("cockpit", side, side, alpha=False)
	image.colorspace_settings.name = "sRGB"
	image.pixels = pixels
	image.file_format = "PNG"
	image.pack()
	return image


class Cockpit:
	def __init__(self, parts):
		self.parts = parts
		self.pieces = {}   # material -> [(vertices, faces, bone, finish)]
		self.joints, self.grips, self.legends, self.hinges = {}, {}, [], {"fixed": Vector()}
		self.screens = {}   # each display's glass by name, its four corners in the engine's frame, for the engine to draw its pictures on
		self.dials = {}   # each round instrument's face by name: its centre, normal and radius, for the engine's needles
		self.lamps = {}   # each named warning light's lens: where it lies, its size and colour, for the engine to light
		self.mirrors = []   # each rear-view mirror's glass: its middle in its joint's frame, its face, across and up, and size, for the engine's live reflection
		self.combiner = []   # the HUD's combiner glass: each plate's four corners in the engine's frame, for the engine to fit the HUD's symbology to
		self.camera = []   # the HUD video camera's corners and rims in the engine's frame, standing between the eye and the glass: the engine hides the symbology behind it, and the window looks past it
		self.overlooked = set()   # the pieces the HUD's window looks past (the camera's), each (material, its place among the material's pieces)
		self.meshes = {}   # each material's skinned mesh once built (armature()), and its faces' finishes in order
		self.owners = {}   # each material's faces' pieces once built (armature()): each face's place among the material's pieces

	def joint(self, name, hinge, motion, axis, drive, keys, parent="fixed", **kind):
		# a control's joint: its bone's head on the hinge, its rest unrotated;
		# axis in the cockpit's frame (and its parent's: every rest is identity).
		# kind says how a hand works it: positions (its detents, the drive
		# stepping 0, 1, ... a click or a notch of the wheel), smooth (a knob
		# turned anywhere over its drive's 0 to 1), momentary (pressed while
		# held, springing back to 0) or flown (moved by the flight's own
		# controls, the throttles, its drive set by the engine each frame: it
		# takes no grip, no click or wheel working it). A control with no name (one the photos
		# show but no legend identifies) has no joint: it is drawn fixed, and
		# takes no grip
		if name is None:
			return
		self.hinges[name] = hinge
		self.joints[name] = {"motion": motion, "axis": exported(axis.normalized()), "drive": drive, "keys": keys, "parent": parent, **kind}

	def piece(self, material, shape, bone="fixed", finish="black"):
		# the piece laid, and which it is: (material, its place among the material's pieces)
		bone = bone or "fixed"
		if material == "cockpit" and finish not in FINISHES:
			raise ValueError(f"no finish {finish}")
		self.pieces.setdefault(material, []).append((*shape, bone, finish))
		return material, len(self.pieces[material]) - 1

	def grip(self, name, centre, radius, on=None):
		# the part of the control the hand works: a sphere about centre (the
		# cockpit's frame), kept in the joint's frame so it rides the control;
		# on another joint whose frame it rides instead (an outer knob's grip
		# off its shaft rides the knob's mount, so turning the knob does not
		# carry it round to the far side of the knob standing in its middle)
		if name is None:
			return
		self.grips[name] = {"centre": exported(centre - self.hinges[on or name]), "radius": round(radius, 5), **({"on": on} if on else {})}

	def legend(self, text, centre, normal, height, group, joint="fixed", right=None, light=None, strokes=None):
		# right, where given, is the face's own across (a console's or a
		# turned module's text runs along its rows, not level); light, where
		# given, a lamp (name, colour) the legend lights with: a push light's
		# legend, drawn in its group's ink and, lit, in the lamp's colour;
		# strokes, where given, a mark painted in place of text (a ring round
		# a control, a pointer's outline): polylines of points (across, up)
		# from centre, metres, written in capitals' heights and drawn in their
		# stroke
		if right is None:
			right, up = frame(normal)
		else:
			right = (right - normal * right.dot(normal)).normalized()
			up = normal.normalized().cross(right)
		height = round(height, 5)   # as written: a mark's strokes are in it
		self.legends.append({"text": text, "at": exported(centre - self.hinges[joint]), "right": exported(right), "up": exported(up),
			"height": height, "group": group, "joint": joint, **({"strokes": [[[round(x / height, 4), round(y / height, 4)] for x, y in line] for line in strokes]} if strokes else {})})
		if light:
			if light["colour"] not in LAMPS:
				raise ValueError(f"legend {text}: lamp {light['name']}'s colour {light['colour']} is none of {LAMPS}")
			self.legends[-1].update({"lamp": light["name"], "colour": light["colour"]})

	def build(self):
		if self.parts:
			self.nodes()
		else:
			self.armature()

	def armature(self):
		data = bpy.data.armatures.new("cockpit")
		rig = bpy.data.objects.new("cockpit", data)
		bpy.context.scene.collection.objects.link(rig)
		bpy.context.view_layer.objects.active = rig
		bpy.ops.object.mode_set(mode="EDIT")
		bones = {}
		for name in ["fixed", *self.joints]:
			b = data.edit_bones.new(name)
			b.head = self.hinges[name]
			b.tail = self.hinges[name] + UP * 0.02   # along +z (Blender), roll 0: its frame the exporter's axes, so its node rests unrotated
			b.roll = 0
			bones[name] = b
		for name, j in self.joints.items():
			bones[name].parent = bones[j["parent"]]
		bpy.ops.object.mode_set(mode="OBJECT")
		# every bone at rest without rotation in the engine's frame (x, z, -y
		# from Blender's): its local x along Blender's x, y up, z aft... checked
		# here, as the joints' axes assume it
		want = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))
		for b in data.bones:
			got = b.matrix_local.to_3x3()
			assert max(abs(got[i][j] - want[i][j]) for i in range(3) for j in range(3)) < 1e-6, (b.name, got)
		for material, entries in sorted(self.pieces.items()):
			vertices, faces, owners, finishes, pieces = [], [], [], [], []
			for k, (v, f, bone, finish) in enumerate(entries):
				base = len(vertices)
				vertices += v
				faces += [tuple(base + i for i in face) for face in f]
				owners += [bone] * len(v)
				finishes += [finish] * len(f)
				pieces += [k] * len(f)
			mesh = bpy.data.meshes.new(MESHES[material])
			mesh.from_pydata(vertices, [], faces)
			assert not mesh.validate(), material   # every piece's faces are sound: validating may not drop one, or the finishes' order breaks
			if material == "cockpit":
				# each face's corners on its finish's swatch's middle
				layer = mesh.uv_layers.new(name="finish")
				for polygon, finish in zip(mesh.polygons, finishes):
					u, v = swatch(finish)
					for loop in polygon.loop_indices:
						layer.data[loop].uv = (u, v)
			mesh.materials.append(self.material(material))
			obj = bpy.data.objects.new(MESHES[material], mesh)
			bpy.context.scene.collection.objects.link(obj)
			obj.parent = rig
			if material == "cockpit":
				smoothed(obj)   # the combiner's panes, the screens and the lenses flat, as built
			self.meshes[material] = (obj, finishes)
			self.owners[material] = pieces
			for bone in sorted(set(owners)):
				group = obj.vertex_groups.new(name=bone)
				group.add([i for i, o in enumerate(owners) if o == bone], 1.0, "REPLACE")
			obj.modifiers.new("cockpit", "ARMATURE").object = rig

	def nodes(self):
		# the comparison: each control's pieces a node of their own at its hinge
		root = bpy.data.objects.new("cockpit", None)
		bpy.context.scene.collection.objects.link(root)
		owners = {}
		for material, entries in self.pieces.items():
			for v, f, bone, _ in entries:
				owners.setdefault(bone, {}).setdefault(material, []).append((v, f))
		for bone, materials in sorted(owners.items()):
			hinge = self.hinges[bone]
			empty = bpy.data.objects.new(bone, None)
			bpy.context.scene.collection.objects.link(empty)
			empty.parent = root
			empty.location = hinge
			for material, shapes in sorted(materials.items()):
				vertices, faces = [], []
				for v, f in shapes:
					base = len(vertices)
					vertices += [p - hinge for p in v]
					faces += [tuple(base + i for i in face) for face in f]
				mesh = bpy.data.meshes.new(f"{bone}_{material}")
				mesh.from_pydata(vertices, [], faces)
				mesh.validate()
				mesh.materials.append(self.material(material))
				obj = bpy.data.objects.new(f"{bone}_{material}", mesh)
				bpy.context.scene.collection.objects.link(obj)
				obj.parent = empty

	def material(self, name):
		m = bpy.data.materials.get(name)
		if m is None:
			m = bpy.data.materials.new(name)
			m.use_nodes = True
			m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = COLOURS[name]
			m.diffuse_color = COLOURS[name]
			if name == "glass":
				# the combiner as the exterior's panes are drawn (build.py GLASS):
				# its face-on transmission per channel, its colour at the share
				# its two faces pass face on for the glass's index, the alpha the
				# share it stops, for viewers that draw glass as one opacity
				spec = FACTS["layout"]["panel"]["hud"]
				index = FACTS["layout"]["glass"]["index"]
				face = 2 * index / (index * index + 1)
				colour = [c * face for c in spec["colour"]]
				bsdf = m.node_tree.nodes["Principled BSDF"]
				bsdf.inputs["Base Color"].default_value = (*colour, 1)
				bsdf.inputs["Alpha"].default_value = round(1 - sum(colour) / 3, 3)
				bsdf.inputs["IOR"].default_value = index
				m.diffuse_color = (*colour, 1)
				m.surface_render_method = "BLENDED"
			if name == "cockpit":
				node = m.node_tree.nodes.new("ShaderNodeTexImage")
				node.image = atlas()
				m.node_tree.links.new(node.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
		return m

	def sizes(self):
		# The ring sizes (decision 6, The ring): the grips' radii grouped in
		# three, each ring's radius holding the largest grip of its group. A ring
		# reads by how much bigger it is than its grip, so the groups are cut
		# where the rings sit closest round their grips (the least mean of the
		# log of ring over grip, across every grip), and only in a gap between
		# radii of RATIO or more, each bound in the middle of its gap by ratio,
		# so no grip lies near one; with fewer than two such gaps, a group
		# either side of each there is (two sizes, or one). Cut at the widest
		# gaps in millimetres, the few largest grips took two sizes and every
		# other grip the smallest ring, four times a display button's radius.
		RATIO = 1.05
		radii = sorted({g["radius"] for g in self.grips.values()})
		every = sorted(g["radius"] for g in self.grips.values())
		if not radii:
			return {}
		cuts = [i for i in range(1, len(radii)) if radii[i] >= radii[i - 1] * RATIO]

		def spread(chosen):
			edges = [0, *chosen, len(radii)]
			rings = [radii[e - 1] for e in edges[1:]]
			return sum(math.log(next(r for r, e in zip(rings, edges[1:]) if g <= radii[e - 1]) / g) for g in every)

		chosen = min(itertools.combinations(cuts, min(2, len(cuts))), key=spread)
		bounds = [math.sqrt(radii[i - 1] * radii[i]) for i in chosen] + [math.inf]
		names = ("small", "medium", "large")[-len(bounds):]
		rings = {}
		for name, grip in self.grips.items():
			size = next(n for n, b in zip(names, bounds) if grip["radius"] <= b)
			grip["size"] = size
			rings[size] = max(rings.get(size, 0), grip["radius"])
		return {n: {"radius": round(rings[n], 5), "bound": None if math.isinf(b) else round(b, 5)} for n, b in zip(names, bounds) if n in rings}

	def around(self):
		# every joint riding a part the pointer reaches round (layout.around): what these draw never hides a
		# control from the pointer
		roots = [n for n in FACTS["layout"]["around"]["joints"] if n in self.joints]
		out = set(roots)
		while True:
			more = {n for n, j in self.joints.items() if j.get("parent") in out} - out
			if not more:
				return sorted(out)
			out |= more

	def window(self):
		# The window an eye sees the HUD's combiner through (the engine's pit_hud), at eyes up and down the seat's
		# travel, each row the eye's rise above the design eye's, metres, in the engine's frame: its floor, the lowest
		# point down the glass's middle the eye sees clear, where the HUD's housing cuts the view; and its side, the
		# half width it sees clear both ways across the glass, where the frame cuts it, at the eye's own height held
		# between the floor and the glass's top (from the top of the travel the eye stands above the glass, and a line
		# at its height meets the canopy's bow). A sight line is clear when no face of the cockpit but the combiner's
		# own and the HUD camera's lies on it within SLACK short of its point: the camera stands in the glass's lower
		# middle, hiding the symbology behind it and not beside it, and the engine cuts its outline out of the glass
		# (cockpit.camera) where the floor would cut the whole width. The cockpit stands at rest, as it does in the
		# line of sight to the glass whatever the controls do. Worked out here, where the faces stand in one tree, the
		# engine reads it in place of casting these lines itself, a few hundred of them against the skinned cockpit on
		# its first frame in the cockpit view (#22).
		if not self.combiner:
			return []
		STEP, SLACK, LIFTS = 0.00025, 0.002, 9
		vertices, polygons, past = [], [], set()   # past: the polygons of the pieces the window looks past
		for material, entries in sorted(self.pieces.items()):
			if material == "glass":
				continue
			for k, (v, f, _, _) in enumerate(entries):
				base = len(vertices)
				vertices += [Vector((p.x, p.z, -p.y)) for p in v]   # exported's frame, unrounded
				if (material, k) in self.overlooked:
					past.update(range(len(polygons), len(polygons) + len(f)))
				polygons += [tuple(base + i for i in face) for face in f]
		tree = BVHTree.FromPolygons(vertices, polygons)
		points = [Vector(p) for plate in self.combiner for p in plate]
		lo = Vector([min(p[k] for p in points) for k in range(3)])
		hi = Vector([max(p[k] for p in points) for k in range(3)])
		x, middle, half = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2, (hi.z - lo.z) / 2
		design = Vector(exported(at(FACTS["layout"]["eye"]["station"], FACTS["layout"]["eye"]["waterline"], 0)))
		seat = self.joints.get("seat_bucket")
		travel = seat["keys"][-1][1] if seat else 0   # the eye's rise at the top of the seat's travel

		def clear(eye, point):
			# past a face of a piece it looks past, the line goes on from there; any other face stops it, inside
			# the camera's box or out
			d = point - eye
			direction, start, reach = d.normalized(), eye, d.length - SLACK
			while True:
				hit, _, index, _ = tree.ray_cast(start, direction, reach)
				if hit is None:
					return True
				if index not in past:
					return False
				reach -= (hit - start).length + 1e-6
				start = hit + direction * 1e-6
				if reach <= 0:
					return True

		rows = []
		for k in range(LIFTS):
			rise = travel * (2 * k / (LIFTS - 1) - 1) if travel else 0
			eye = design + Vector((0, rise, 0))
			floor = lo.y
			for n in range(int((middle - lo.y) / STEP) + 1):
				if not clear(eye, Vector((x, middle - n * STEP, 0))):
					floor = middle - (n - 1) * STEP if n else middle
					break
			height = min(max(eye.y, floor), hi.y)
			side = half
			for n in range(int(half / STEP) + 1):
				if not clear(eye, Vector((x, height, n * STEP))) or not clear(eye, Vector((x, height, -n * STEP))):
					side = max(0, (n - 1) * STEP)
					break
			rows.append({"rise": round(rise, 5), "floor": round(floor, 5), "side": round(side, 5)})
			if not travel:
				break
		return rows

	def document(self):
		sizes = self.sizes()
		return {"frame": {"origin": {"station": ORIGIN["station"], "waterline": ORIGIN["waterline"], "buttline": 0}},
			"joints": {n: {k: v for k, v in j.items()} for n, j in sorted(self.joints.items())},
			"cockpit": {"eye": exported(at(FACTS["layout"]["eye"]["station"], FACTS["layout"]["eye"]["waterline"], 0)), "around": self.around(),
				"grips": dict(sorted(self.grips.items())), "sizes": sizes, "legends": self.legends, "screens": dict(sorted(self.screens.items())),
				"dials": dict(sorted(self.dials.items())), "lamps": dict(sorted(self.lamps.items())), "mirrors": self.mirrors, "combiner": self.combiner, "camera": [list(p) for p in self.camera], "window": self.window()}}


# ---- the prototype's controls (#302): stand-ins on a plate ----

PLATE = {"station": 228.0, "waterline": 136.0, "width": 9.0, "height": 6.0}   # in: a stand-in panel facing aft
CONSOLE = {"station": 262.0, "waterline": 128.0, "buttline": 14.0, "width": 5.0, "length": 8.0}   # in: a stand-in left console, level
AFT = -FORWARD


def controls(c, k, offset):
	# one set of the prototype's controls, suffix k, on the plate at offset
	# (in, across and up the plate)
	s = f"_{k}" if k else ""
	face = at(PLATE["station"], PLATE["waterline"], 0) + Vector((0, -offset[0] * INCH, offset[1] * INCH))

	def on(across, up, out=0.0):
		return face + Vector((0, -across * INCH, up * INCH)) + AFT * (out * INCH)

	# a guarded toggle (the spin recovery switch's kind): the bat swings up and
	# down about a level hinge, the guard lifts about one above it
	hinge = on(-3.0, 1.2)
	c.joint(f"switch_spin{s}", hinge, "rotate", PORT, f"cockpit.spin{s}", [[0, -0.35], [1, 0.35]], positions=2)
	c.piece("cockpit", cylinder(hinge, AFT, 0.11 * INCH, 0.55 * INCH, 8), f"switch_spin{s}")
	c.piece("cockpit", cylinder(hinge + AFT * (0.55 * INCH), AFT, 0.16 * INCH, 0.12 * INCH, 10), f"switch_spin{s}")
	c.grip(f"switch_spin{s}", hinge + AFT * (0.6 * INCH), 0.18 * INCH)
	pivot = on(-3.0, 1.95, 0.15)
	c.joint(f"guard_spin{s}", pivot, "rotate", PORT, f"cockpit.guard.spin{s}", [[0, 0], [1, 1.6]], positions=2)
	c.piece("cockpit", box(pivot - UP * (0.75 * INCH) + AFT * (0.75 * INCH), UP, 0.75 * INCH, 0.75 * INCH, 0.06 * INCH), f"guard_spin{s}")
	c.grip(f"guard_spin{s}", pivot - UP * (0.6 * INCH) + AFT * (1.0 * INCH), 0.35 * INCH)
	c.legend("SPIN", on(-3.0, 2.6, 0.02), AFT, 0.12 * INCH, "panel")
	c.legend("RCVY", on(-3.0, 1.9, 0.02), AFT, 0.1 * INCH, "panel")
	c.legend("NORM", on(-3.0, 0.5, 0.02), AFT, 0.1 * INCH, "panel")

	# a smooth knob (the HUD's SYM BRT kind): turns 270 degrees about its shaft
	hinge = on(0.0, 1.2)
	c.joint(f"knob_symbology{s}", hinge, "rotate", AFT, f"cockpit.symbology{s}", [[0, 0], [1, -4.712]], smooth=True)
	c.piece("cockpit", cylinder(hinge, AFT, 0.3 * INCH, 0.45 * INCH, 20), f"knob_symbology{s}")
	c.piece("cockpit", box(hinge + AFT * (0.45 * INCH) + UP * (0.18 * INCH), AFT, 0.05 * INCH, 0.22 * INCH, 0.02 * INCH), f"knob_symbology{s}")
	c.grip(f"knob_symbology{s}", hinge + AFT * (0.3 * INCH), 0.32 * INCH)
	c.legend("SYM BRT", on(0.0, 2.0, 0.02), AFT, 0.12 * INCH, "panel")
	c.legend("OFF", on(-0.75, 0.55, 0.02), AFT, 0.1 * INCH, "panel")
	c.legend("BRT", on(0.75, 0.55, 0.02), AFT, 0.1 * INCH, "panel")

	# a detented knob (the RADAR knob's kind): four detents 45 degrees apart
	hinge = on(3.0, 1.2)
	c.joint(f"knob_radar{s}", hinge, "rotate", AFT, f"cockpit.radar{s}", [[0, 0], [3, -2.356]], positions=4)
	c.piece("cockpit", cylinder(hinge, AFT, 0.42 * INCH, 0.5 * INCH, 6), f"knob_radar{s}")
	c.grip(f"knob_radar{s}", hinge + AFT * (0.35 * INCH), 0.45 * INCH)
	c.legend("RADAR", on(3.0, 2.1, 0.02), AFT, 0.12 * INCH, "panel")

	# a pushbutton (the MASTER CAUTION light's kind): presses in along its axis
	hinge = on(-3.0, -1.6)
	c.joint(f"button_caution{s}", hinge, "slide", AFT, f"cockpit.caution{s}", [[0, 0], [1, -0.003]], momentary=True)
	c.piece("lights", box(hinge, AFT, 0.9 * INCH, 0.55 * INCH, 0.3 * INCH), f"button_caution{s}")
	c.grip(f"button_caution{s}", hinge + AFT * (0.3 * INCH), 0.45 * INCH)
	c.legend("MASTER CAUTION", hinge + AFT * (0.31 * INCH), AFT, 0.09 * INCH, "caution", f"button_caution{s}")

	# a handle (the landing gear handle's kind): a lever about a level pivot
	# behind the panel, its wheel-shaped grip out in front
	hinge = on(2.5, -2.4, -0.5)
	c.joint(f"handle_gear{s}", hinge, "rotate", PORT, f"cockpit.gear{s}", [[0, 0], [1, 0.5]], positions=2)
	tip = hinge + AFT * (2.4 * INCH) + UP * (0.3 * INCH)
	c.piece("cockpit", cylinder(hinge, (tip - hinge), 0.15 * INCH, (tip - hinge).length, 10), f"handle_gear{s}")
	c.piece("cockpit", cylinder(tip - AFT * (0.25 * INCH), AFT, 0.8 * INCH, 0.5 * INCH, 24), f"handle_gear{s}")
	c.grip(f"handle_gear{s}", tip, 0.8 * INCH)
	c.legend("LDG GEAR", on(2.5, -0.9, 0.02), AFT, 0.12 * INCH, "panel")

	# the plate behind them, fixed
	c.piece("cockpit", box(face + FORWARD * (0.25 * INCH), AFT, PLATE["width"] * INCH, PLATE["height"] * INCH, 0.25 * INCH))

	# a level console beside the seat with a toggle on it (the exterior lights'
	# kind), which the sun lights from above: where the canopy frame's and the
	# controls' shadows show
	top = at(CONSOLE["station"], CONSOLE["waterline"], -CONSOLE["buttline"]) + Vector((0, -offset[0] * INCH, offset[1] * INCH))
	hinge = top + UP * (0.02 * INCH)
	c.joint(f"switch_lights{s}", hinge, "rotate", PORT, f"cockpit.lights{s}", [[0, -0.35], [1, 0.35]], positions=2)
	c.piece("cockpit", cylinder(hinge, UP, 0.11 * INCH, 0.6 * INCH, 8), f"switch_lights{s}")
	c.piece("cockpit", cylinder(hinge + UP * (0.6 * INCH), UP, 0.16 * INCH, 0.12 * INCH, 10), f"switch_lights{s}")
	c.grip(f"switch_lights{s}", hinge + UP * (0.65 * INCH), 0.18 * INCH)
	c.legend("LIGHTS", top + UP * (0.02 * INCH) + FORWARD * (1.0 * INCH), UP, 0.12 * INCH, "console")
	c.piece("cockpit", box(top - UP * (0.25 * INCH), UP, CONSOLE["width"] * INCH, CONSOLE["length"] * INCH, 0.25 * INCH))


# ---- the instrument panel, from facts.json's layout.panel ----

FACTS = json.loads((HERE / "facts.json").read_text())


def plates(c, face, panels, depth, finish, seam=0.05, studs=None, parts=(), legends=()):
	# a module made of separate panels, each its own plate flush with the
	# face over its box (across0, down0, across1, down1), the module's backing
	# seam inches behind showing in the gaps between them, each panel's
	# fastener heads standing on it, and where `studs` (layout.panel studs)
	# is given the quarter-turn studs at its corners (studded()) clear of the
	# module's parts and legends
	c.piece("cockpit", slab(face.centre - face.normal * (depth * INCH), face.across, -face.down, face.normal, face.width * INCH, face.height * INCH,
		(depth - seam) * INCH), finish=finish)
	for spec in panels:
		u0, v0, u1, v1 = spec["box"]
		c.piece("cockpit", slab(face.at((u0 + u1) / 2, (v0 + v1) / 2, -seam), face.across, -face.down, face.normal, (u1 - u0) * INCH, (v1 - v0) * INCH,
			seam * INCH), finish=spec.get("finish", finish))
		head = spec.get("head", {})
		for u, v in spec.get("fasteners", []):
			c.piece("cockpit", disc(face.at(u, v), face.across, -face.down, face.normal, head["radius"] * INCH, head.get("proud", 0.02) * INCH, 10),
				finish=head.get("finish", finish))
	if studs:
		for u, v in studded(panels, parts, legends, studs):
			c.piece("cockpit", stud(face.at(u, v), face.across, face.normal, studs), finish=studs.get("finish", finish))


def studded(panels, parts, legends, spec):
	# Where a console's quarter-turn studs stand (layout.panel studs), (across,
	# down) on its face: at each panel's corners, `edge` inches in from its
	# sides and `end` from its ends, or one pair across its middle where it
	# is too short for two; less a corner where a fastener the photos placed
	# stands within `near` inches (the photos' own stud), and one whose head
	# would meet a control (its footprint: radius, skirt, ring, size, a guard's
	# or a strip's) or a legend (its letters' box, MS33558's widths)
	r, margin = spec["radius"], spec.get("margin", 0.05)

	def blocked(u, v):
		for part in parts:
			if "from" in part:
				(a0, b0), (a1, b1) = part["from"], part["to"]
				du, dv = a1 - a0, b1 - b0
				t = max(0.0, min(1.0, ((u - a0) * du + (v - b0) * dv) / max(du * du + dv * dv, 1e-9)))
				if math.hypot(u - a0 - t * du, v - b0 - t * dv) < part.get("width", 0.3) / 2 + r + margin:
					return True
				continue
			if "at" not in part:
				continue
			reach = 0.25
			for key in ("radius", "flange"):
				if isinstance(part.get(key), (int, float)):
					reach = max(reach, part[key])
			if part.get("skirt"):
				reach = max(reach, part["skirt"][0])
			if part.get("ring"):
				reach = max(reach, part["ring"][0] + part["ring"][1] / 2)
			if part.get("size"):
				reach = max(reach, math.hypot(*part["size"][:2]) / 2)
			if math.hypot(u - part["at"][0], v - part["at"][1]) < reach + r + margin:
				return True
		for text, centre, height, *rest in legends:
			turn = math.radians((rest + [0.0, 0.0])[1])
			du, dv = u - centre[0], v - centre[1]
			along, across = du * math.cos(turn) - dv * math.sin(turn), du * math.sin(turn) + dv * math.cos(turn)
			if abs(along) < 0.45 * height * len(text) + r + margin and abs(across) < height / 2 + r + margin:
				return True
		return False

	out = []
	for panel in panels:
		u0, v0, u1, v1 = panel["box"]
		rows = [v0 + spec["end"], v1 - spec["end"]] if v1 - v0 >= 2 * spec["end"] + 2 * r else [(v0 + v1) / 2]
		for v in rows:
			for u in (u0 + spec["edge"], u1 - spec["edge"]):
				if any(math.hypot(u - a, v - b) < spec["near"] for a, b in panel.get("fasteners", [])) or blocked(u, v):
					continue
				out.append((round(u, 4), round(v, 4)))
	return out


def stud(centre, along, normal, spec, rows=6, columns=3):
	# A quarter-turn stud's head (layout.panel studs) standing on a face at
	# centre: a dome `radius` across its half, its rim `side` inches high and
	# its top `proud`, split along `along` by its slot, `slot` wide and
	# `depth` deep; its foot sunk `sink` into the face. Two lobes either side
	# of the slot, each a grid over its half of the head, rows along the slot
	# and columns from its edge out to the rim (the slot's ends drawn in a
	# little short of the rim, so no row closes to a point); (vertices, faces)
	radius, proud, side = spec["radius"] * INCH, spec["proud"] * INCH, spec["side"] * INCH
	half, depth, sink = spec["slot"]["width"] / 2 * INCH, spec["slot"]["depth"] * INCH, 0.005 * INCH
	along = (along - normal * along.dot(normal)).normalized()
	across = normal.cross(along)
	reach = math.sqrt(radius * radius - half * half) * 0.96   # how far along the slot each lobe runs

	def height(r):
		return side + (proud - side) * math.sqrt(max(0.0, 1.0 - (r / radius) ** 2))

	def point(a, b, z):
		return centre + along * a + across * b + normal * z

	vertices, faces = [], []

	def add(p):
		vertices.append(p)
		return len(vertices) - 1

	def oriented(face, outward):
		a, b, d = (vertices[i] for i in face[:3])
		faces.append(face if (b - a).cross(d - a).dot(outward) >= 0 else tuple(reversed(face)))

	steps = [-reach + 2 * reach * j / rows for j in range(rows + 1)]
	floors = [max(0.0, min(proud - depth, height(math.hypot(a, half)) - 0.4 * side)) for a in steps]
	edges = {}
	for sign in (1, -1):
		top, rim, wall = [], [], []
		for a in steps:
			chord = math.sqrt(radius * radius - a * a)
			row = []
			for k in range(columns + 1):
				b = half + (chord - half) * k / columns
				row.append(add(point(a, sign * b, height(math.hypot(a, b)))))
			top.append(row)
			rim.append(add(point(a, sign * chord, -sink)))
		for j, a in enumerate(steps):
			wall.append(add(point(a, sign * half, floors[j])))
		for j in range(rows):
			middle = (steps[j] + steps[j + 1]) / 2
			for k in range(columns):
				oriented((top[j][k], top[j + 1][k], top[j + 1][k + 1], top[j][k + 1]), normal)
			oriented((top[j][columns], top[j + 1][columns], rim[j + 1], rim[j]), along * middle + across * sign * radius)
			oriented((top[j][0], wall[j], wall[j + 1], top[j + 1][0]), -across * sign)
		for j, end in ((0, -1), (rows, 1)):
			foot = add(point(steps[j], sign * half, -sink))
			oriented(tuple([foot] + top[j] + [rim[j]]), along * end)   # the slot wall's foot on its edge, left out so no three points of it lie in line
			edges[(sign, j)] = (wall[j], foot)
		edges[sign] = wall
	for j in range(rows):
		oriented((edges[1][j], edges[1][j + 1], edges[-1][j + 1], edges[-1][j]), normal)
	for j, end in ((0, -1), (rows, 1)):
		(high, low), (other, under) = edges[(1, j)], edges[(-1, j)]
		oriented((high, low, under, other), along * end)
	return vertices, faces


def chamfered(width, height, leg, grow=0.0):
	# a face's outline, (across, down) inches from its top left, its two top
	# corners cut at 45 degrees `leg` inches along each edge, the whole grown
	# `grow` inches outward all round (each edge, the cuts' included, moved
	# out square to itself)
	k = leg + grow - grow * math.sqrt(2)
	g = grow
	return [(k, -g), (width - k, -g), (width + g, k), (width + g, height + g), (-g, height + g), (-g, k)]


def softened(box, radius, steps=6):
	# a box's outline (across0, down0, across1, down1), its corners rounded
	# to `radius` inches, steps segments each
	u0, v0, u1, v1 = box
	out = []
	for cu, cv, start in ((u1 - radius, v0 + radius, -90), (u1 - radius, v1 - radius, 0), (u0 + radius, v1 - radius, 90), (u0 + radius, v0 + radius, 180)):
		for k in range(steps + 1):
			t = math.radians(start + 90 * k / steps)
			out.append((cu + radius * math.cos(t), cv + radius * math.sin(t)))
	return out


def framed(c, face, window, depth, recess, bezel=None, cut=0.0):
	# a bezel round a display's window (across0, down0, across1, down1): the
	# face's plate round the hole, and a back plate behind the glass so the
	# hole shows the screen and nothing through it. Plain, four strips; with
	# `bezel` (a unit's bezel: its top corners cut `chamfer` inches along each
	# edge, the window's corners rounded to `corner`), one plate of that
	# outline with the window's hole through it, its screws' heads on it; with
	# `cut`, the window's top corners cut that many inches along each edge, a
	# triangle of the plate filling each (the AMPCD's, its top rockers on them)
	u0, v0, u1, v1 = window
	# the plate runs back to the back plate's back, so the window's walls close
	# its well: stopped at the plate's depth, a sight line into the window by
	# its edge left the well behind the bezel and saw past the panel
	back = depth + recess + 0.11
	if bezel:
		outline = [face.at(u, v) for u, v in chamfered(face.width, face.height, bezel["chamfer"])]
		hole = [face.at(u, v) for u, v in softened(window, bezel["corner"])]
		c.piece("cockpit", holed_plate(outline, [hole], back * INCH, face.normal))
		head = bezel.get("head", {})
		for u, v in bezel.get("screws", []):
			c.piece("cockpit", disc(face.at(u, v), face.across, -face.down, face.normal, head["radius"] * INCH, head.get("proud", 0.02) * INCH, 10))
	else:
		strips = [(0, 0, face.width, v0), (0, v1, face.width, face.height), (0, v0, u0, v1), (u1, v0, face.width, v1)]
		for a0, b0, a1, b1 in strips:
			if a1 - a0 > 1e-3 and b1 - b0 > 1e-3:
				middle = face.at((a0 + a1) / 2, (b0 + b1) / 2, -back)
				c.piece("cockpit", slab(middle, face.across, -face.down, face.normal, (a1 - a0) * INCH, (b1 - b0) * INCH, back * INCH))
	if cut:
		for u, side in ((u0, 1), (u1, -1)):
			outline = [(u, v0), (u + side * cut, v0), (u, v0 + cut)]
			if sum(a0 * b1 - a1 * b0 for (a0, b0), (a1, b1) in zip(outline, outline[1:] + outline[:1])) > 0:
				outline = outline[::-1]   # counter-clockwise as the pilot sees it, as plate()'s
			points = [face.across * (a * INCH) + face.down * (b * INCH) for a, b in outline]
			c.piece("cockpit", prism(points, face.origin - face.normal * (back * INCH), face.normal, back * INCH))
	# the back plate 0.05 in thick, its face 0.01 in behind the glass (screen()
	# sets the glass depth + recess behind the face)
	back = face.at((u0 + u1) / 2, (v0 + v1) / 2, -depth - recess - 0.06)
	c.piece("cockpit", slab(back, face.across, -face.down, face.normal, (u1 - u0) * INCH, (v1 - v0) * INCH, 0.05 * INCH))


def panel(c, layout):
	# Each module of layout.panel: its face from its four corners (FS, WL,
	# BL inches, triangulated from the cockpit photos), its plate (a frame
	# round its window where it has a display), and its parts, each placed
	# (across, down) inches on the face and sized from the square-on photo
	# laid flat through those corners. A module naming a unit (the two DDIs
	# are one) takes that unit's size, window and parts, each part's joint
	# named for the module (display_left + button_6). The modules, the
	# backings, the HUD, the stick, the compass, the throttles and the
	# glareshield's lips are where the cockpit photos' solve puts them, in its
	# frame (solved), but for the modules laid against the jet's own walls and
	# consoles (placed()); the rest is in the jet's own
	units = layout.get("units", {})
	solved = Frame(layout.get("registration"))
	for name, module in sorted(layout["modules"].items()):
		unit = units.get(module.get("unit"), {})
		spec = {**unit, **module}
		face = Face(placed(module, solved))
		if "window" in spec:
			framed(c, face, spec["window"], spec.get("depth", 0.25), spec.get("recess", 0.2), spec.get("bezel"), spec.get("cut", 0.0))
		elif "panels" in spec:
			studs = layout.get("studs")
			plates(c, face, spec["panels"], spec.get("depth", 0.25), spec.get("finish", "black"),
				studs=studs if studs and name in studs["modules"] else None, parts=spec.get("parts", []), legends=spec.get("legends", []))
		elif "wells" in spec:
			# a plate with wells sunk into it, each a part may stand in (its
			# sunk inches below the face): round (radius), or oblong (size
			# across and down, its ends rounded) no deeper than the plate; the
			# plate open over each, a round well's wall running on down past
			# the plate to its floor, and the screw heads standing on the floor
			depth = spec.get("depth", 0.25)
			corners = [face.at(0, 0), face.at(face.width, 0), face.at(face.width, face.height), face.at(0, face.height)]
			def oblong(w):
				return oval(face.across, -face.down, w["size"][0] / 2 * INCH, w["size"][1] / 2 * INCH, min(w["size"]) / 2 * INCH, face.normal)
			holes = [[face.at(*w["at"]) + p for p in oblong(w)] if "size" in w else
				[face.at(w["at"][0] + w["radius"] * math.cos(2 * math.pi * k / 24), w["at"][1] - w["radius"] * math.sin(2 * math.pi * k / 24)) for k in range(24)] for w in spec["wells"]]
			c.piece("cockpit", holed_plate(corners, holes, depth * INCH, face.normal), finish=spec.get("finish", "black"))
			for w in spec["wells"]:
				if "size" in w:
					if w["depth"] > depth:
						raise ValueError(f"layout.panel {name}: an oblong well deeper than its plate")
					c.piece("cockpit", prism(oblong(w), face.at(*w["at"], -w["depth"] - 0.02), face.normal, 0.02 * INCH), finish=w.get("finish", "black"))
				else:
					if w["depth"] > depth:
						c.piece("cockpit", tube(face.at(*w["at"], -w["depth"]), face.across, -face.down, face.normal, w["radius"] * INCH, (w["depth"] - depth) * INCH), finish=w.get("finish", "black"))
					c.piece("cockpit", disc(face.at(*w["at"], -w["depth"] - 0.02), face.across, -face.down, face.normal, w["radius"] * INCH, 0.02 * INCH, 24), finish=w.get("finish", "black"))
				head = w.get("head", {})
				for u, v in w.get("screws", []):
					c.piece("cockpit", disc(face.at(u, v, -w["depth"]), face.across, -face.down, face.normal, head["radius"] * INCH, head.get("proud", 0.02) * INCH, 10),
						finish=head.get("finish", w.get("finish", "black")))
		else:
			plate(c, face, spec.get("depth", 0.25), spec.get("finish", "black"), spec.get("outline"))
		prefix = name + "_" if "unit" in module else ""
		module_face = face
		flanges = [(p["at"], p["flange"] / 2, p.get("proud", 0.3)) for p in spec.get("parts", []) if p["kind"] == "dial"]
		for part in spec.get("parts", []):
			# a part wholly within a dial's flange stands on the instrument's case, the flange's face (a knob or
			# button at the case's corner), not on the panel under it; one wider than the case (a backing round it)
			# stays on the panel
			reach = [w / 2 for w in part["size"]] if "size" in part else [(part.get("skirt") or [part.get("radius", 0.0)])[0]] * 2
			case = max((h for (u, v), half, h in flanges if part["kind"] != "dial" and "at" in part
				and abs(part["at"][0] - u) + reach[0] <= half and abs(part["at"][1] - v) + reach[1] <= half), default=0.0)
			face = module_face.sunk(part.get("sunk", 0.0) - case) if part.get("sunk") or case else module_face
			kind, joint = part["kind"], (prefix + part["name"] if part.get("name") else None)
			drive = f"cockpit.{joint}" if joint else None
			if kind == "key":
				key(c, joint, face, part["at"], *part["size"], part.get("proud", 0.15), part.get("travel", 0.06), drive, part.get("finish", "black"))
				if "lamp" in part:
					# a push light: its lens the key's whole face, riding it
					lamp(c, joint, face, part["at"], *part["size"], 0.0, part["lamp"], part.get("finish", "black"), joint, part.get("proud", 0.15), draw=False)
			elif kind == "button":
				button(c, joint, face, part["at"], part["radius"], part.get("proud", 0.15), part.get("travel", 0.06), drive, part.get("finish", "black"))
			elif kind == "knob":
				knob(c, joint, face, part["at"], part["radius"], part.get("proud", 0.4), math.radians(part.get("turn", 270)), drive,
					positions=part.get("positions"), sides=part.get("sides", 20), skirt=part.get("skirt"), finish=part.get("finish", "knob"),
					slide=part.get("slide"), centre=part.get("centre"), inner=part.get("inner"), crank=part.get("crank"), paddle=part.get("paddle"), rim=part.get("rim"),
					detents=part.get("detents"), well=part.get("sunk", 0) > 0, flutes=part.get("flutes"), pointer_kind=part.get("pointer"), group=module.get("group", "panel"), shape=part.get("shape"))
				ringed(c, face, part, module.get("group", "panel"))
			elif kind == "toggle":
				toggle(c, joint, face, part["at"], part["positions"], math.radians(part.get("throw", 20)), drive,
					length=part.get("length", 0.55), horizontal=part.get("horizontal", False), bezel=part.get("bezel"), bushing=part.get("bushing", "black"))
				ringed(c, face, part, module.get("group", "panel"))
			elif kind == "rocker":
				rocker(c, joint, face, part["at"], part["positions"], math.radians(part.get("throw", 10)), drive, *part["size"], part.get("proud", 0.15),
					part.get("angle", 0.0), part.get("finish", "grey"), module.get("group", "panel"))
			elif kind == "guard":
				guard(c, joint, face, part["at"], *part["size"], part.get("proud", 0.3), math.radians(part.get("open", 90)), drive, part.get("hinge", "top"), part.get("finish", "yellow"), part.get("stripes"), part.get("bars"))
			elif kind == "lens":
				lens(c, face, part["at"], *part["size"], part.get("proud", 0.04))
			elif kind == "lamp":
				lamp(c, joint, face, part["at"], *part["size"], part.get("proud", 0.06), part["colour"], part.get("finish", "black"))
			elif kind == "lever":
				lever(c, joint, face, part["at"], part["length"], math.radians(part.get("rest", 90)), math.radians(part["throw"]), drive,
					part.get("positions", 2) if not part.get("smooth") else None, part.get("grip"), part.get("finish", "grey"), part.get("shaft", 0.12),
					{k: part[k] for k in ("momentary", "twist", "pull", "button", "bands", "lamp") if k in part})
			elif kind == "pull":
				pull(c, joint, face, part["at"], part["stem"], part.get("travel", 1.0), drive, part["grip"], part.get("finish", "black"), part.get("radius", 0.12), part.get("twist"))
			elif kind == "louver":
				# an air louver: its dark opening, and its slats (count, standing
				# out proud) across it, all turning together about the face's down
				# (upright slats, steering left and right) or across (level ones)
				# by turn degrees each way, anywhere between
				u, v = part["at"]
				w, h = part["size"]
				c.piece("cockpit", slab(face.at(u, v), face.across, -face.down, face.normal, w * INCH, h * INCH, 0.01 * INCH), finish="black")
				level = part.get("axis", "down") == "across"
				axis = face.across if level else face.down
				turn = math.radians(part.get("turn", 30))
				c.joint(joint, face.at(u, v, part.get("proud", 0.3) / 2), "rotate", axis, drive, [[-1, -turn], [1, turn]], smooth=True)
				n = part.get("slats", 3)
				for k_ in range(n):
					share = (k_ + 0.5) / n - 0.5
					if level:
						centre = face.at(u, v + share * h, part.get("proud", 0.3) / 2)
						c.piece("cockpit", slab(centre - face.normal * (part.get("proud", 0.3) / 2 * INCH), face.across, -face.down, face.normal, (w - 0.1) * INCH, 0.05 * INCH, part.get("proud", 0.3) * INCH), joint, "grey")
					else:
						centre = face.at(u + share * w, v, part.get("proud", 0.3) / 2)
						c.piece("cockpit", slab(centre - face.normal * (part.get("proud", 0.3) / 2 * INCH), face.across, -face.down, face.normal, 0.05 * INCH, (h - 0.1) * INCH, part.get("proud", 0.3) * INCH), joint, "grey")
				c.grip(joint, face.at(u, v, part.get("proud", 0.3)), min(w, h) / 2 * INCH)
			elif kind == "slider":
				# a handle sliding in a straight slot from one end to the other
				# ((across, down) inches), anywhere between, the drive's 0.5 its
				# place as built (the slot's middle)
				a, b = face.at(*part["from"]), face.at(*part["to"])
				middle = (a + b) / 2
				run = (b - a).length
				c.joint(joint, middle, "slide", (b - a).normalized(), drive, [[0, -run / 2], [1, run / 2]], smooth=True)
				c.piece("cockpit", slab(middle, face.across, -face.down, face.normal, part["size"][0] * INCH, part["size"][1] * INCH, part.get("proud", 0.4) * INCH), joint, part.get("finish", "black"))
				c.grip(joint, middle + face.normal * (part.get("proud", 0.4) * INCH), max(part["size"]) * INCH)
			elif kind == "vent":
				vent(c, face, part["at"], part["radius"], part.get("proud", 0.15), part.get("finish", "black"))
			elif kind == "screen":
				screen(c, (prefix + part["display"]) if part.get("display") else name, face, part["corners"], part.get("recess", spec.get("recess", 0.2)) + spec.get("depth", 0.25) * ("window" in spec))
			elif kind == "dial":
				dial(c, part["dial"], face, part["at"], part["flange"], part["radius"], part.get("proud", 0.3))
			elif kind == "block":
				# a raised fixed part: a bezel's frame, a guard's housing, a
				# striped warning placard; or, where it shows (name, shown: whether
				# drive 0 shows it, parent: the joint it rides, grip: whether a hand
				# works it), a stowed part or a flag a show joint hides
				bone = "fixed"
				if "show" in part:
					shown = part["show"]
					bone = shown["name"]
					c.joint(bone, face.at(*part["at"]), "show", face.normal, f"cockpit.{bone}", [[0, 1], [1, 0]] if shown.get("shown", True) else [[0, 0], [1, 1]],
						parent=shown.get("parent", "fixed"), positions=2)
					if shown.get("grip", True):
						c.grip(bone, face.at(*part["at"], part.get("proud", 0.2)), max(part["size"]) / 2 * INCH)
				c.piece("cockpit", slab(face.at(*part["at"]), face.across, -face.down, face.normal, part["size"][0] * INCH, part["size"][1] * INCH, part.get("proud", 0.2) * INCH),
					bone, finish=part.get("finish", "black"))
				if "stripes" in part:
					stripes(c, face, face.at(*part["at"], part.get("proud", 0.2)), *part["size"], part["stripes"], bone)
			elif kind == "strip":
				# a raised bar along the face from one point to another (a
				# throttle quadrant's legend strip, a lever's arm), its screw
				# heads standing on its top
				strip(c, face, part["from"], part["to"], part["width"], part.get("proud", 0.1), part.get("finish", "black"), part.get("screws", []), part.get("head", {}), part.get("swing"))
			elif kind == "brush":
				# a slot closed by brushes, from one end's middle to the other's:
				# the hair level with the face at the slot's sides, meeting a little
				# lower along its middle
				brush(c, face, part["from"], part["to"], part["width"], part.get("finish", "brush"))
			else:
				raise ValueError(f"layout.panel {name}: unknown part kind {kind}")
			# a guard closed holds the switch under it at a position (holds:
			# [switch, position]); a lamp lit by a switch of its own panel
			# alone is lit at its position (lit: [switch, position]): both
			# named in the module, resolved to drives once every joint is built
			if "holds" in part:
				c.joints[joint]["holds"] = {"joint": prefix + part["holds"][0], "value": part["holds"][1]}
			if "lit" in part:
				c.lamps[joint]["lit"] = {"joint": prefix + part["lit"][0], "value": part["lit"][1]}
			# a part's legends are printed on its cap, 0.01 in above its top,
			# riding its joint; offset (across, down) from its centre
			top = part.get("proud", {"key": 0.15, "button": 0.15, "knob": 0.4, "block": 0.2, "guard": 0.3, "lamp": 0.06}.get(kind, 0.0))
			for text, offset, height, *light in part.get("legends", []):
				c.legend(text, face.at(part["at"][0] + offset[0], part["at"][1] + offset[1], top + 0.01), face.normal, height * INCH,
					module.get("group", "panel"), joint if joint in c.hinges else "fixed", face.across, light[0] if light else None)
		# the module's own legends, printed on its face: [text, [across, down],
		# height] and, for one printed on a part standing on the face (a
		# strip), how far out its top stands and the text's turn from across
		# (degrees about the normal, positive from across toward up the face)
		face = module_face
		for text, centre, height, *rest in spec.get("legends", []):
			out, turn = (rest + [0.0, 0.0])[:2]
			t = math.radians(turn)
			right = face.across * math.cos(t) - face.down * math.sin(t)
			c.legend(text, face.at(*centre, out + 0.01), face.normal, height * INCH, module.get("group", "panel"), right=right)
	if "glareshield" in layout:
		meets = {side: Face(placed(layout["modules"][name], solved)) for side, name in layout["glareshield"]["meets"].items()}
		hood(c, layout["glareshield"], meets, solved)
	for name, spec in sorted(layout.get("faces", {}).items()):
		backing(c, spec, layout["modules"], layout.get("units", {}), solved)
	eye = at(FACTS["layout"]["eye"]["station"], FACTS["layout"]["eye"]["waterline"], 0)
	for name, spec in sorted(layout.get("surfaces", {}).items()):
		if name == "note":
			continue
		# a surface given as rows is ruled between each row and the next
		for a, b in zip(spec["rows"], spec["rows"][1:]) if "rows" in spec else [(spec["a"], spec["b"])]:
			ruled(c, {**spec, "a": a, "b": b}, eye, name)
	if "hud" in layout:
		hud(c, layout["hud"], solved)
	if "stick" in layout:
		stick(c, layout["stick"], solved)
	if "compass" in layout:
		compass(c, layout["compass"], solved)
	if "seat" in layout:
		seat(c, layout["seat"])
	if "pedals" in layout:
		pedals(c, layout["pedals"])
	if "canopy" in layout:
		canopy(c, layout["canopy"])
	if "arch" in layout:
		arch(c, layout["arch"])
		if "frame" in layout.get("canopy", {}):
			bow(c, layout["canopy"]["frame"], layout["arch"])   # on the canopy's joints, along the arch's bow
	if "sides" in layout.get("canopy", {}):
		sides(c, layout["canopy"]["sides"])   # on the canopy's joints, along its sills
	if "throttles" in layout:
		throttles(c, layout["throttles"], layout["modules"], solved)
	if "equipment" in layout:
		equipment(c, layout["equipment"])
	if layout is FACTS["layout"]["panel"] and "details" in FACTS["layout"]:
		import details   # the small fittings on what is built (details.py), on the jet's own layout alone
		details.laid(c, FACTS["layout"]["details"], sys.modules[__name__])
	governed(c, layout.get("rests", {}).get("joints", {}))


def governed(c, rests):
	# Each control's rest (its drive where the cockpit opens: a position, or
	# a smooth knob's 0 to 1) and springs (the positions it springs back to
	# rest from when let go), from layout.panel.rests; then each guard's
	# holds and each lamp's lit, from the switch's name to its drive. Every
	# name must be a joint and every value within its travel
	def travel(name, value, what):
		joint = c.joints.get(name)
		if joint is None:
			raise ValueError(f"{what}: no joint {name}")
		if joint.get("smooth"):
			if not 0 <= value <= 1:
				raise ValueError(f"{what}: {name} turns 0 to 1, not {value}")
		elif value not in range(joint.get("positions", 2)) or joint.get("momentary") or joint.get("flown"):
			raise ValueError(f"{what}: {name} has no position {value}")
		return joint
	for name, spec in sorted(rests.items()):
		joint = travel(name, spec["rest"], "layout.panel.rests")
		joint["rest"] = spec["rest"]
		if "springs" in spec:
			if joint.get("smooth") or spec["rest"] in spec["springs"]:
				raise ValueError(f"layout.panel.rests: {name} springs back from {spec['springs']} to {spec['rest']}")
			for k in spec["springs"]:
				travel(name, k, "layout.panel.rests springs")
			joint["springs"] = spec["springs"]
	for name, joint in sorted(c.joints.items()):
		if "holds" in joint:
			held = travel(joint["holds"]["joint"], joint["holds"]["value"], f"guard {name} holds")
			joint["holds"] = {"drive": held["drive"], "value": joint["holds"]["value"]}
	for name, lamp in sorted(c.lamps.items()):
		if "lit" in lamp:
			by = travel(lamp["lit"]["joint"], lamp["lit"]["value"], f"lamp {name} lit")
			lamp["lit"] = {"drive": by["drive"], "value": lamp["lit"]["value"]}


# ---- the glareshield, the panel's own face and the HUD (layout.panel) ----

def resample(points, n):
	# a polyline (Vectors) at n points evenly along its length
	lengths = [0.0]
	for a, b in zip(points, points[1:]):
		lengths.append(lengths[-1] + (b - a).length)
	out, j = [], 0
	for k in range(n):
		s = lengths[-1] * k / (n - 1)
		while j < len(points) - 2 and lengths[j + 1] < s:
			j += 1
		span = lengths[j + 1] - lengths[j]
		out.append(points[j].lerp(points[j + 1], (s - lengths[j]) / span if span > 0 else 0.0))
	return out


def grid(c, rows, finish, outward):
	# a surface through rows of points (each row the same length), each quad
	# wound so its normal leans toward outward(its middle)
	width = len(rows[0])
	vertices = [p for row in rows for p in row]
	faces = []
	for i in range(len(rows) - 1):
		for j in range(width - 1):
			a, b, d, e = i * width + j, i * width + j + 1, (i + 1) * width + j + 1, (i + 1) * width + j
			quad = (a, b, d, e)
			normal = (vertices[b] - vertices[a]).cross(vertices[e] - vertices[a])
			if normal.length > 1e-12 and normal.dot(outward((vertices[a] + vertices[d]) / 2)) < 0:
				quad = quad[::-1]
			faces.append(quad)
	c.piece("cockpit", (vertices, faces), finish=finish)


def hood(c, spec, meets, solved):
	# The glareshield: the padded hood over the upper panel (lusterless black,
	# MIL-C-8779E 3.5.1.6). Its aft edge is the lip traced in the cockpit
	# photos (in their solve's frame, solved), each side from its inboard end
	# beside the HUD to its foot on the sill; its top runs forward and down
	# from the lip to the windscreen's base (the exterior's glass edge, in the
	# jet's frame), column by column at the same share of each
	# line's length; the lip rolls under by its thickness, the traced edge its
	# middle, and its underside runs from the roll's foot square back to the
	# face of the module under that side's lip (meets: a Face for each side,
	# left and right), so the hood closes on the panel's face. Where `end`
	# is given (FS), the top stops on the base there each side: the columns
	# whose share of the base lies aft of it, on the base's runs back to the
	# arch's feet, gather at that point, so the hood's outboard edge runs from
	# the lip's tip to it and leaves the corner by the arch's foot open
	n = spec.get("samples", 64)
	aft = resample([solved.at(*p) for p in reversed(spec["lips"]["left"])] + [solved.at(*p) for p in spec["lips"]["right"]], n)
	base = resample([at(*p) for p in spec["base"]], n)
	end = spec.get("end")
	if end is not None:
		line = [at(*p) for p in spec["base"]]
		limit = at(end, 0, 0).x   # aft of the end lies at a smaller x
		for run, indices in ((line, range(n // 2)), (line[::-1], range(n - 1, n // 2 - 1, -1))):
			j = next(k for k in range(len(run) - 1) if run[k + 1].x >= limit)
			stop = run[j].lerp(run[j + 1], (limit - run[j].x) / (run[j + 1].x - run[j].x))
			for i in indices:
				if base[i].x < limit:
					base[i] = stop.copy()
	r = spec["thickness"] / 2 * INCH
	columns, axes = [], []
	for i in range(n):
		along = (aft[min(i + 1, n - 1)] - aft[max(i - 1, 0)]).normalized()
		forward = base[i] - aft[i]
		forward = (forward - along * forward.dot(along)).normalized()   # across the lip, from its edge toward the windscreen
		normal = along.cross(forward)
		if normal.dot(UP) < 0:
			normal = -normal   # the top's outward side
		centre = aft[i] + forward * r
		roll = [centre - forward * (r * math.cos(math.radians(a))) + normal * (r * math.sin(math.radians(a))) for a in (90, 60, 30, 0, -30, -60, -90)]
		# the top starts under the glass's edge: a skirt dropped from the base,
		# since the hood's chords between resampled base points and the glass's
		# own edge part along a bend, and a sight line over the hood slipped
		# through the sliver into the nose
		skirt = spec.get("skirt", 0) * INCH
		top = ([base[i] - UP * skirt] if skirt else []) + [base[i], base[i].lerp(roll[0], 0.5)]
		face = meets["left" if aft[i].y >= 0 else "right"]   # Blender's y is port
		foot = roll[-1] - face.normal * (roll[-1] - face.centre).dot(face.normal)
		columns.append(top + roll + [foot])
		axes.append((centre, normal))
	rows = [list(row) for row in zip(*columns)]

	def outward(p):
		# away from the nearest column's rolled edge's axis
		k = min(range(n), key=lambda i: (axes[i][0] - p).length)
		d = p - axes[k][0]
		return d if d.length > 1e-9 else axes[k][1]

	grid(c, rows, spec.get("finish", "black"), outward)


def earclip(polygon):
	# triangles (index triples, counter-clockwise) filling a simple polygon of
	# 2D points given counter-clockwise
	left = list(range(len(polygon)))
	triangles = []

	def cross(o, a, b):
		return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

	while len(left) > 3:
		for k in range(len(left)):
			i, j, m = left[k - 1], left[k], left[(k + 1) % len(left)]
			a, b, d = polygon[i], polygon[j], polygon[m]
			if cross(a, b, d) <= 1e-12:
				continue
			if any(cross(a, b, polygon[q]) >= 0 and cross(b, d, polygon[q]) >= 0 and cross(d, a, polygon[q]) >= 0 for q in left if q not in (i, j, m)):
				continue
			triangles.append((i, j, m))
			del left[k]
			break
		else:
			raise ValueError("earclip: the outline is not a simple polygon")
	triangles.append(tuple(left))
	return triangles


def flat_plate(points, depth, toward):
	# a plate whose front face fills the outline (points on one plane, either
	# winding), its normal leaning toward `toward`, depth behind it: (vertices,
	# faces)
	centre = sum(points, Vector()) / len(points)
	normal = Vector()
	for a, b in zip(points, points[1:] + points[:1]):
		normal += (a - centre).cross(b - centre)
	normal.normalize()
	if normal.dot(toward) < 0:
		normal = -normal
	right, up = frame(normal)
	flat = [((p - centre).dot(right), (p - centre).dot(up)) for p in points]
	if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(flat, flat[1:] + flat[:1])) < 0:
		points, flat = points[::-1], flat[::-1]
	count = len(points)
	vertices = [p - normal * (p - centre).dot(normal) for p in points]
	vertices += [p - normal * depth for p in vertices]
	front = earclip(flat)
	faces = list(front) + [(count + a, count + d, count + b) for a, b, d in front]
	faces += [(count + i, count + (i + 1) % count, (i + 1) % count, i) for i in range(count)]
	return vertices, faces


def holed_plate(points, holes, depth, toward):
	# flat_plate with holes: each hole an outline inside the plate (its points
	# laid onto the plate's plane), open through the plate's depth, its walls
	# facing into it
	centre = sum(points, Vector()) / len(points)
	normal = Vector()
	for a, b in zip(points, points[1:] + points[:1]):
		normal += (a - centre).cross(b - centre)
	normal.normalize()
	if normal.dot(toward) < 0:
		normal = -normal
	right, up = frame(normal)
	def flat(loop):
		return [((p - centre).dot(right), (p - centre).dot(up)) for p in loop]
	def area(loop):
		f = flat(loop)
		return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(f, f[1:] + f[:1]))
	loops = [points if area(points) > 0 else points[::-1]] + [hole if area(hole) < 0 else hole[::-1] for hole in holes]
	front = [p - normal * (p - centre).dot(normal) for loop in loops for p in loop]
	count = len(front)
	vertices = front + [p - normal * depth for p in front]
	faces = []
	for a, b, d in tessellate_polygon([[Vector((x, y, 0)) for x, y in flat(loop)] for loop in loops]):
		if (vertices[b] - vertices[a]).cross(vertices[d] - vertices[a]).dot(normal) < 0:
			b, d = d, b
		faces += [(a, b, d), (count + a, count + d, count + b)]
	start = 0
	for loop in loops:
		n = len(loop)
		faces += [(count + start + i, count + start + (i + 1) % n, start + (i + 1) % n, start + i) for i in range(n)]
		start += n
	return vertices, faces


def backing(c, spec, modules, units=None, solved=None):
	# A flat face of the panel behind and round its modules (layout.panel
	# faces): an outline of points (FS, WL, BL, in the cockpit photos' solve's
	# frame, solved, as its modules' corners are) on one plane, filled, depth
	# behind it, its front toward the pilot; open where the modules it names
	# (holes) stand in it, so their windows show their glass. A module with a
	# bezel (its unit's) stands in a hole of the bezel's outline grown by its
	# `gap`, a floor at the face's depth closing the gap round it
	solved = solved or Frame()
	depth = spec.get("depth", 0.25)
	outline = [solved.at(*p) for p in spec["outline"]]
	holes = []
	for name in spec.get("holes", []):
		module = modules[name]
		bezel = {**(units or {}).get(module.get("unit"), {}), **module}.get("bezel")
		if not bezel:
			holes.append(placed(module, solved))
			continue
		face = Face(placed(module, solved))
		grown = chamfered(face.width, face.height, bezel["chamfer"], bezel["gap"])
		holes.append([face.at(u, v) for u, v in grown])
		# the floor a ring under the gap alone: whole, it stood in the window's well in front of the screen
		floor = holed_plate([face.at(u, v, -depth) for u, v in grown], [[face.at(u, v, -depth) for u, v in chamfered(face.width, face.height, bezel["chamfer"])]], 0.05 * INCH, face.normal)
		c.piece("cockpit", floor, finish=spec.get("finish", "black"))
	shape = holed_plate(outline, holes, depth * INCH, -FORWARD) if holes else flat_plate(outline, depth * INCH, -FORWARD)
	c.piece("cockpit", shape, finish=spec.get("finish", "black"))


def resampled(points, n):
	# a polyline's points moved to n even steps along its length
	lengths = [0.0]
	for p, q in zip(points, points[1:]):
		lengths.append(lengths[-1] + (q - p).length)
	out, k = [], 0
	for i in range(n):
		s = lengths[-1] * i / (n - 1)
		while k < len(points) - 2 and lengths[k + 1] < s:
			k += 1
		span = lengths[k + 1] - lengths[k]
		out.append(points[k].lerp(points[k + 1], (s - lengths[k]) / span if span > 0 else 0.0))
	return out


def ruled(c, spec, eye, name=""):
	# A surface of the cockpit's shell (layout.panel surfaces: its walls, the
	# consoles' tops and faces, the floor) ruled between two measured lines
	# (a and b, points FS, WL BL in, each run the same way), samples steps
	# along each, turned to face the eye and given thickness away from it
	# so it closes. Without samples the two lines' points pair as given (as
	# many on each, at matching stations): resampled each along its own
	# length, a line with a kink the other lacks skews the rulings across it
	if "samples" in spec:
		n = spec["samples"]
		rows = [resampled([at(*p) for p in spec[side]], n) for side in ("a", "b")]
	else:
		rows = [[at(*p) for p in spec[side]] for side in ("a", "b")]
		n = len(rows[0])
		if len(rows[1]) != n:
			raise ValueError(f"layout.panel surfaces {name}: its lines pair point by point, but a has {n} points and b {len(rows[1])}")
	front = [p for i in range(n) for p in (rows[0][i], rows[1][i])]
	back = [p + (p - eye).normalized() * (spec.get("thickness", 0.1) * INCH) for p in front]
	quads = [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(n - 1)]
	middle = sum(front, Vector()) / len(front)
	a, b, d = (front[k] for k in quads[(n - 1) // 2][:3])
	if (b - a).cross(d - b).dot(eye - middle) < 0:
		quads = [tuple(reversed(q)) for q in quads]
	faces = list(quads) + [tuple(len(front) + k for k in reversed(q)) for q in quads]
	edges = collections.Counter((q[k], q[(k + 1) % 4]) for q in quads for k in range(4))
	for (u, v) in edges:
		if (v, u) not in edges:
			faces.append((v, u, len(front) + u, len(front) + v))
	c.piece("cockpit", (front + back, faces), finish=spec.get("finish", "black"))


def bar(a, b, width, depth, across):
	# a straight bar of rectangular section from a to b: width along across
	# (made square to the bar), depth square to both
	axis = (b - a).normalized()
	side = (across - axis * across.dot(axis)).normalized()
	other = axis.cross(side)
	corners = [side * (s * width / 2) + other * (t * depth / 2) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	if side.cross(other).dot(axis) < 0:
		corners.reverse()
	return prism(corners, a, axis, (b - a).length)


def hud(c, spec, solved=None):
	# The HUD's frame and combiner (layout.panel hud, in the cockpit photos'
	# solve's frame, solved): each post an open frame of bars (legs from the
	# HUD's body up to the top, and the top bar), a plate its width across the
	# jet, and the glass plates between the posts, each on its corners
	solved = solved or Frame()
	for side in ("left", "right"):
		post = spec["posts"][side]
		for a, b in post["legs"]:
			c.piece("cockpit", bar(solved.at(*a), solved.at(*b), post["width"] * INCH, post["depth"] * INCH, PORT), finish="black")
	for name, plate in sorted(spec["glass"].items()):
		c.piece("glass", flat_plate([solved.at(*p) for p in plate["corners"]], plate["thickness"] * INCH, -solved.forward))
		c.combiner.append([exported(solved.at(*p)) for p in plate["corners"]])
	if "camera" in spec:
		# the HUD video camera on the box above the UFC: its barrel lying
		# across the jet from one end's middle to the other's, the clamp
		# round its middle (its two corners, FS, WL and BL), and the
		# thumbscrew standing on the clamp's aft face, square to the solve's axes
		camera = spec["camera"]
		a, b = (solved.at(*p) for p in camera["barrel"])
		finish = camera.get("finish", "black")
		low, high = camera["clamp"]
		aft = solved.at(high[0], (low[1] + high[1]) / 2, (low[2] + high[2]) / 2)
		screw = camera["screw"]
		for shape, ink in ((cylinder(a, (b - a).normalized(), camera["radius"] * INCH, (b - a).length, 20), finish),
				(slab(aft, -PORT, solved.up, solved.forward, (high[2] - low[2]) * INCH, (high[1] - low[1]) * INCH, (high[0] - low[0]) * INCH), finish),
				(disc(solved.at(high[0], *screw["at"]), -PORT, solved.up, -solved.forward, screw["radius"] * INCH, screw["proud"] * INCH, 16), screw.get("finish", "screw"))):
			c.overlooked.add(c.piece("cockpit", shape, finish=ink))
			c.camera += [exported(v) for v in shape[0]]
		c.camera = sorted(set(map(tuple, c.camera)))


# ---- the stick (layout.panel stick) ----

def padded(points, base, up, thickness, rounds, steps=4):
	# A cushion on a flat outline: points (offsets from base, wound
	# counter-clockwise seen from up) filled and raised thickness inches along
	# up from base, each edge (from point k to k + 1) rolled over to the top
	# on a quarter round of rounds[k] inches (0 for a square edge), so the
	# top is the outline drawn in by each edge's rounding and the walls rise
	# straight to where the rounding begins; (vertices, faces)
	r = max(rounds)
	if r > thickness:
		raise ValueError(f"padded: its rounding ({r} in) is more than its thickness ({thickness} in)")
	n = len(points)
	edges = [(points[(k + 1) % n] - points[k]).normalized() for k in range(n)]
	inward = [up.cross(e).normalized() for e in edges]   # the left of each edge, wound counter-clockwise: into the outline

	def drawn(share):
		# the outline drawn in by each edge's rounding times share
		out = []
		for k in range(n):
			n1, n2 = inward[k - 1], inward[k]
			d1, d2 = rounds[k - 1] * share * INCH, rounds[k] * share * INCH
			cos = n1.dot(n2)
			if abs(1 - cos * cos) < 1e-9:
				move = n2 * d2
			else:
				move = n1 * ((d1 - cos * d2) / (1 - cos * cos)) + n2 * ((d2 - cos * d1) / (1 - cos * cos))
			out.append(base + points[k] + move)
		return out

	rings = [drawn(0.0)]
	if r <= 0:
		return loft(rings + [[q + up * (thickness * INCH) for q in rings[0]]])
	for j in range(steps + 1):
		a = math.pi / 2 * j / steps
		rings.append([q + up * ((thickness - r + r * math.sin(a)) * INCH) for q in drawn(1 - math.cos(a))])
	return loft(rings)


def loft(rings):
	# a closed solid through rings of points (each the same count, wound the
	# same way), capped at both ends
	n, m = len(rings[0]), len(rings)
	vertices = [p for ring in rings for p in ring]
	faces = [tuple(range(n - 1, -1, -1)), tuple((m - 1) * n + k for k in range(n))]
	for i in range(m - 1):
		faces += [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for k in range(n)]
	return vertices, faces


def ellipse(centre, axis, across, fore, sides=16):
	# a ring square to axis: across half-wide along the level side, fore
	# half-deep along the axis's forward side, wound counter-clockwise seen
	# from where axis points
	a = axis.normalized()
	side = a.cross(FORWARD)
	if side.length < 1e-6:
		side = PORT.copy()
	side.normalize()
	front = a.cross(side).normalized()   # side x front = axis: counter-clockwise seen from where axis points
	return [centre + side * (across * INCH * math.cos(2 * math.pi * k / sides)) + front * (fore * INCH * math.sin(2 * math.pi * k / sides)) for k in range(sides)]


def swept(path, radius, sides=8):
	# a round bar along a path of points, capped at both ends: each ring square
	# to the path, its frame carried along the path so the rings do not twist
	tangents = [(path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized() for i in range(len(path))]
	normal = tangents[0].orthogonal().normalized()
	rings = []
	for p, t in zip(path, tangents):
		normal = (normal - t * normal.dot(t)).normalized()
		binormal = t.cross(normal)   # normal x binormal = t: counter-clockwise seen from where the path runs
		rings.append([p + normal * (radius * math.cos(2 * math.pi * k / sides)) + binormal * (radius * math.sin(2 * math.pi * k / sides)) for k in range(sides)])
	return loft(rings)


def compass(c, spec, solved=None):
	# The standby magnetic compass (layout.panel.compass, in the cockpit
	# photos' solve's frame, solved): a square flange whose aft face, its
	# round window's centre at `window` (FS, WL, BL), is turned `turn` degrees
	# inboard of the solve's straight aft and tilted `tilt` degrees up from
	# it; the round bowl behind it; a plate over its top running on outboard
	# as the bracket to the windscreen arch, a web under that; inside, the
	# card, a drum turning about the jet's vertical, its headings printed
	# round its band and decreasing to the right, seen through the window
	# behind a lubber line. The card is flown: its drive is the heading the
	# compass reads (degrees), set by the engine, with no grip
	solved = solved or Frame()
	window = solved.at(*spec["window"])
	turn, tilt = math.radians(spec["turn"]), math.radians(spec["tilt"])
	inboard = PORT if spec["window"][2] > 0 else -PORT
	normal = solved.turn @ ((AFT * math.cos(turn) + inboard * math.sin(turn)) * math.cos(tilt) + UP * math.sin(tilt))
	right = solved.up.cross(normal).normalized()   # the pilot's right on the face
	up = normal.cross(right)
	width, height = spec["face"]
	flange, opening, finish = spec["flange"], spec["opening"], spec.get("finish", "black")
	corners = [window + right * (a * width / 2 * INCH) + up * (b * height / 2 * INCH) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	circle = lambda radius, out=0.0: [window + normal * (out * INCH) + (right * math.cos(2 * math.pi * k / 32) + up * math.sin(2 * math.pi * k / 32)) * (radius * INCH) for k in range(32)]
	c.piece("cockpit", holed_plate(corners, [circle(opening)], flange * INCH, normal), finish=finish)
	bezel = spec["bezel"]
	c.piece("cockpit", holed_plate(circle(opening + bezel["width"], bezel["proud"]), [circle(opening, bezel["proud"])], bezel["proud"] * INCH, normal), finish=bezel.get("finish", "grey"))
	bowl = spec["bowl"]
	c.piece("cockpit", cylinder(window - normal * ((flange + bowl["length"]) * INCH), normal, bowl["radius"] * INCH, bowl["length"] * INCH, 32), finish=finish)
	if bowl.get("dome"):   # its back rounded over, `dome` deep on its axis behind the bowl's end
		c.piece("cockpit", spheroid(window - normal * ((flange + bowl["length"]) * INCH), normal, bowl["radius"] * INCH, 2 * bowl["dome"] * INCH, 32, 12), finish=finish)
	# the plate over the top, from `reach` aft of the face to `length` forward of it (the bowl's back where not
	# given) and on outboard to the arch, and the web under it
	top, bracket = spec["top"], spec["bracket"]
	back = top.get("length", flange + bowl["length"])
	c.piece("cockpit", slab(window + up * (height / 2 * INCH) + normal * ((top["reach"] - back) / 2 * INCH) + right * (bracket["reach"] / 2 * INCH), right, normal, up,
		(width + bracket["reach"]) * INCH, (back + top["reach"]) * INCH, top["thickness"] * INCH), finish=finish)
	c.piece("cockpit", slab(window + right * ((width + bracket["reach"]) / 2 * INCH) + up * ((height - bracket["height"]) / 2 * INCH) - normal * (back / 2 * INCH), right, up, normal,
		bracket["reach"] * INCH, bracket["height"] * INCH, bracket["thickness"] * INCH), finish=finish)
	# the card, its aft-most face inset behind the window, and the lubber line in front of it
	card = spec["card"]
	radius, band, inset = card["radius"], card["height"], card["inset"]
	aft = (normal - UP * normal.dot(UP)).normalized()
	side = UP.cross(aft)
	centre = window - aft * ((inset + radius) * INCH)
	c.joint("compass_card", centre, "rotate", UP, "cockpit.compass", [[0, 0], [360, 2 * math.pi]], flown=True)
	c.piece("cockpit", cylinder(centre - UP * (band / 2 * INCH), UP, radius * INCH, band * INCH, 48), "compass_card", card.get("finish", "black"))
	names = {0: "N", 90: "E", 180: "S", 270: "W"}
	for heading in range(0, 360, 5):
		# a heading's place on the band: decreasing to the pilot's right, as the card reads through its window
		angle = -math.radians(heading)
		out = aft * math.cos(angle) + side * math.sin(angle)
		tangent = UP.cross(out)
		tick = card["ticks"][0] if heading % 10 == 0 else card["ticks"][1]
		c.piece("cockpit", slab(centre + out * (radius * INCH) + UP * ((card["tick"] + tick / 2) * INCH), tangent, UP, out, 0.025 * INCH, tick * INCH, 0.01 * INCH), "compass_card", "screw")
		if heading % 30 == 0:
			c.legend(names.get(heading, str(heading // 10)), centre + out * ((radius + 0.01) * INCH) + UP * (card["text"] * INCH), out, card["legend"] * INCH,
				"panel", "compass_card", tangent)
	lubber = spec["lubber"]
	c.piece("cockpit", slab(window - normal * (inset / 2 * INCH), right, up, normal, lubber[0] * INCH, lubber[1] * INCH, 0.01 * INCH), finish="screw")


def contour(frame, section, sides=24):
	# a grip's section (stick() "grip"): its middle [up, ahead, starboard] in
	# the grip's frame, its plane leaning (degrees) from square to the frame's
	# up toward its ahead, and four radii about the middle (ahead, aft, port,
	# starboard), each quarter of the ring a quarter-ellipse between two of
	# them, inches; wound counter-clockwise seen from where its normal points.
	# Returns the ring, its normal and its front (ahead, in its plane)
	foot, up, ahead, starboard = frame
	u, a, s, lean, forth, back, port, right = section
	l = math.radians(lean)
	normal, front = up * math.cos(l) + ahead * math.sin(l), ahead * math.cos(l) - up * math.sin(l)
	centre = foot + (up * u + ahead * a + starboard * s) * INCH
	ring = []
	for k in range(sides):
		t = 2 * math.pi * k / sides
		x, y = math.cos(t), math.sin(t)
		ring.append(centre + starboard * (x * (right if x >= 0 else port) * INCH) + front * (y * (forth if y >= 0 else back) * INCH))
	return ring, normal, front


def stick(c, spec, solved=None):
	# The control stick at rest (layout.panel stick, in the cockpit photos'
	# solve's frame, solved): the shaft from its floor fitting (base) up to
	# the collar (neck), the collar ring, and the grip standing on the
	# collar's top (spec "grip"): its frame's up leaning forward and to
	# starboard of the solve's vertical by "lean" (degrees) from its "foot", its
	# ahead level in the solve, then turned about its up by lean's optional third value
	# (degrees, its starboard side forward), and two solids lofted through sections (contour()): the
	# column, square to its spine, and the head, parallel to its face, the
	# top section the face's level, with a rim standing round the face,
	# highest round its front and sides and falling to its rear height at
	# the back, the face recessed inside it; its switches each where a line
	# from a point inside the grip ("at", the grip's frame) leaves it, facing
	# ahead, aft, port, starboard or out of the face
	solved = solved or Frame()
	base, neck, top = solved.at(*spec["base"]), solved.at(*spec["neck"]), solved.at(*spec["top"])
	shaft = neck - base
	# where it moves (spec "pivot": its depth below the floor fitting along the
	# shaft's line, and the grip's travel each way at the crown, inches): a
	# pitch joint about the jet's lateral axis, positive carrying the grip aft,
	# and under it a roll joint about the fore and aft axis, positive carrying
	# it to starboard, both flown (cockpit.pitch and cockpit.roll, -1 to 1)
	bone = None
	if "pivot" in spec:
		pivot = base - shaft.normalized() * (spec["pivot"]["depth"] * INCH)
		# each joint's angle carries the crown its travel along the chord, from the crown's own distance off
		# that joint's axis (the crown stands forward of the pivot, so it sits nearer the roll axis than the pitch's)
		arm = top - pivot
		def swing(travel, axis):
			reach = (arm - axis * arm.dot(axis)).length / INCH
			return 2 * math.asin(travel / (2 * reach))
		pitch, roll = swing(spec["pivot"]["travel"][0], PORT), swing(spec["pivot"]["travel"][1], FORWARD)
		c.joint("stick_pitch", pivot, "rotate", -PORT, "cockpit.pitch", [[-1, -pitch], [1, pitch]], flown=True)
		c.joint("stick_roll", pivot, "rotate", FORWARD, "cockpit.roll", [[-1, -roll], [1, roll]], parent="stick_pitch", flown=True)
		bone = "stick_roll"
	c.piece("cockpit", loft([ellipse(base, shaft, spec["shaft"], spec["shaft"]), ellipse(neck, shaft, spec["shaft"], spec["shaft"])]), bone, spec.get("finish", "black"))
	collar = spec["collar"]
	c.piece("cockpit", loft([ellipse(neck - shaft.normalized() * (collar["height"] * INCH / 2), shaft, collar["radius"], collar["radius"]),
		ellipse(neck + shaft.normalized() * (collar["height"] * INCH / 2), shaft, collar["radius"], collar["radius"])]), bone, collar.get("finish", "grey"))
	g = spec["grip"]
	if len(g["lean"]) not in (2, 3):
		raise ValueError(f"the stick's grip leans by forward, sideways and an optional turn, not {g['lean']}")
	forth, side, *turn = (math.radians(x) for x in g["lean"])
	up = (UP * (math.cos(forth) * math.cos(side)) + FORWARD * (math.sin(forth) * math.cos(side)) - PORT * math.sin(side)).normalized()
	ahead = (FORWARD - up * FORWARD.dot(up)).normalized()
	starboard = ahead.cross(up)   # Blender's y is port
	if turn:   # turned about its axis, positive bringing its starboard side forward
		ahead, starboard = ahead * math.cos(turn[0]) - starboard * math.sin(turn[0]), starboard * math.cos(turn[0]) + ahead * math.sin(turn[0])
	up, ahead, starboard = (solved.turn @ v for v in (up, ahead, starboard))
	axes = (solved.at(*g["foot"]), up, ahead, starboard)
	column = loft([contour(axes, row)[0] for row in g["column"]])
	rings = [contour(axes, row) for row in g["head"]]
	head = [ring for ring, _, _ in rings]
	face, normal, front = rings[-1]
	rim = g.get("rim")
	if rim:
		# the rim's top: its outline (its middle offset along the face toward
		# the hood and to starboard of the top section's, its four radii)
		# raised off the face, the full height round the front and sides,
		# falling to the rear height across the back quarter; its inner edge a
		# wall's thickness in, and the face recessed below the top section
		low, high = rim["height"][1], rim["height"][0]
		uppermost = g["head"][-1]
		offset = front * (rim["offset"][0] * INCH) + starboard * (rim["offset"][1] * INCH)
		def lifted(radii, lift):
			row = [*uppermost[:4], *radii]
			ring, _, _ = contour(axes, row)
			out = []
			for k, p in enumerate(ring):
				y = math.sin(2 * math.pi * k / len(ring))
				h = low + (high - low) * min(1.0, max(0.0, (y + 1) / 0.8)) if lift is None else lift
				out.append(p + offset + normal * (h * INCH))
			return out
		inner = [max(r - rim["wall"], 0.05) for r in rim["radii"]]
		head += [lifted(rim["radii"], None), lifted(inner, None), lifted(inner, -rim.get("recess", 0.0))]
	head = loft(head)
	finish = spec.get("finish", "black")
	c.piece("cockpit", column, bone, finish)
	c.piece("cockpit", head, bone, finish)
	# where a line from a point inside the grip leaves it: through every solid
	# the point lies in, to the last of their surfaces it crosses
	solids = []
	for vertices, faces in (column, head):
		solids.append(BVHTree.FromPolygons(vertices, faces))
	probe = Vector((0.2113, 0.4363, 0.8746))
	def inside(tree, p):
		crossings, q = 0, p
		while True:
			hit = tree.ray_cast(q, probe)
			if hit[0] is None:
				return crossings % 2 == 1
			crossings += 1
			q = hit[0] + probe * 1e-6
	def leaving(p, d):
		# None for a point inside none of them
		for k in range(8):
			exits = [hit[0] for tree in solids if inside(tree, p) for hit in [tree.ray_cast(p, d)] if hit[0] is not None]
			if not exits:
				return p if k else None
			p = max(exits, key=lambda q: (q - p).dot(d)) + d * 1e-6
		return p
	for k, sw in enumerate(spec.get("switches", [])):
		facing = sw["facing"]
		d = {"ahead": ahead, "aft": -ahead, "port": -starboard, "starboard": starboard, "face": normal}[facing]
		start = axes[0] + (up * sw["at"][0] + ahead * sw["at"][1] + starboard * sw["at"][2]) * INCH
		hinge = leaving(start, d)
		if hinge is None:
			# named by its joint, or its first axis's, or its place in the list
			label = sw.get("name") or next((a[0] if isinstance(a, list) else a for a in sw.get("axes", [])), f"{k + 1} (facing {facing})")
			raise ValueError(f"the stick's switch {label}: its point {sw['at']} lies inside none of the grip's solids, so its cap would stand off the grip")
		toward = front if facing == "face" else up
		right = toward.cross(d).normalized()
		depth = (sw.get("proud", 0.1) + 0.05) * INCH
		foot = hinge - d * (0.05 * INCH)   # the cap's foot, sunk a little into the grip (its own name: the boot below stands on the shaft's base)
		if "radius" in sw:
			shape = disc(foot, right, toward, d, sw["radius"] * INCH, depth)
		else:
			shape = slab(foot, right, toward, d, sw["size"][0] * INCH, sw["size"][1] * INCH, depth)
		switch(c, sw.get("name"), hinge, right, toward, d, sw, bone or "fixed")
		c.piece("cockpit", shape, (motion_names(sw) or [bone])[-1], sw.get("finish", "black"))
	if "boot" in spec:
		# the rubber boot round the shaft's foot, fixed to the floor fitting
		b = spec["boot"]
		c.piece("cockpit", loft([ellipse(base - shaft.normalized() * (b["height"] * INCH), shaft, b["radius"], b["radius"]),
			ellipse(base, shaft, b["top"], b["top"])]), finish=b.get("finish", "black"))


def seat(c, spec):
	# The ejection seat (layout.panel seat), its parts boxes and bars in the
	# jet's stations: the cushion's two thigh pads, sloping from their front
	# edge down to the seat's back, with the notch between them at the front;
	# the bucket under the cushion; the side plates beside it; the back pad
	# leaning aft from the cushion's back; the headbox above it with its
	# headrest pad; and the handles: the ejection handle's loop rising from the
	# notch, in yellow and black bands, pulled up; the emergency oxygen
	# handle's green ring on the left side; the SAFE/ARMED handle and the
	# manual override handle on the right
	k = spec["cushion"]
	front, back = k["front"], k["back"]   # [FS, WL] of the pads' front top edge and back top edge
	# the bucket rides up and down on the seat's rails (NATOPS 2.15.3.12): the
	# cushion, the bucket, its side plates, the back pad and every handle on
	# it, driven by the bucket position switch's motor (flown: the engine
	# sets it), -1 lowest to 1 highest, the built height the middle; the
	# headbox stays on the main beams
	rise = spec.get("travel", 0.0) * INCH
	bucket_bone = "fixed"
	if rise:
		c.joint("seat_bucket", at(spec["bucket"]["front"], spec["bucket"]["bottom"], 0), "slide", UP, "cockpit.seat_bucket", [[-1, -rise / 2], [1, rise / 2]], flown=True)
		bucket_bone = "seat_bucket"
	half, notch = k["half"], k["notch"]   # the pads' outer half width; the notch [width, depth]
	t = k["thickness"]
	depth = notch[1] / (back[0] - front[0])   # the notch's depth as a share of the pad's length
	nose = (front[0] + notch[1], front[1] + (back[1] - front[1]) * depth)
	a, b = at(front[0], front[1], 0), at(back[0], back[1], 0)
	slope = (b - a).normalized()
	up = -PORT.cross(slope).normalized()
	if up.z < 0:
		up = -up   # square to the slope, upward
	for side in (-1, 1):
		inner, outer = side * notch[0] / 2, side * half
		# a pad's top, from the front edge's outer corner round the notch's side and back to the seat's back,
		# the two pads meeting on the centreline behind the notch
		ring = [at(*front, outer), at(*front, inner), at(*nose, inner), at(*nose, 0), at(*back, 0), at(*back, outer)]
		# each edge's rounding: the front, the notch's sides and the outer side rolled `round` inches, the seam on
		# the centreline and the back, under the other pad and the back pad, square
		r = k.get("round", 0.0)
		rounds = [r, r, r, 0.0, 0.0, r]
		points = [p_ - a for p_ in ring]
		area = sum(p_.cross(q).dot(up) for p_, q in zip(points, points[1:] + points[:1]))
		if area < 0:
			points.reverse()
			rounds = rounds[-2::-1] + rounds[-1:]   # each edge's rounding follows it: edge k ran from point k to k + 1
		c.piece("cockpit", padded(points, a - up * (t * INCH), up, t, rounds), bucket_bone, finish=k.get("finish", "cushion"))
	# the bucket: from its bottom up to the cushion's underside, its top sloping with the cushion
	bucket = spec["bucket"]
	under = lambda f: front[1] + (back[1] - front[1]) * (f - front[0]) / (back[0] - front[0]) - t
	pts = [at(bucket["front"], bucket["bottom"], 0), at(bucket["back"], bucket["bottom"], 0), at(bucket["back"], under(bucket["back"]), 0), at(bucket["front"], under(bucket["front"]), 0)]
	if sum(p.cross(q).dot(-PORT) for p, q in zip(pts, pts[1:] + pts[:1])) < 0:
		pts.reverse()
	c.piece("cockpit", prism(pts, Vector((0, bucket["half"] * INCH, 0)), -PORT, 2 * bucket["half"] * INCH), bucket_bone, finish=bucket.get("finish", "grey"))
	plates = spec["plates"]
	for side in (-1, 1):
		f0, f1 = plates["front"], plates["back"]
		w0, (wa, wb) = plates["bottom"], plates["top"]
		y0, y1 = side * plates["half"], side * (plates["half"] + plates["thickness"])
		pts = [at(f0, w0, 0), at(f1, w0, 0), at(f1, wb, 0), at(f0, wa, 0)]
		axis = -PORT
		area = sum(p.cross(q).dot(axis) for p, q in zip(pts, pts[1:] + pts[:1]))
		if area < 0:
			pts.reverse()
		c.piece("cockpit", prism(pts, Vector((0, -min(y0, y1) * INCH, 0)), axis, abs(y1 - y0) * INCH), bucket_bone, finish=plates.get("finish", "grey"))
	pad = spec["back"]
	foot, head = at(pad["foot"][0], pad["foot"][1], 0), at(pad["head"][0], pad["head"][1], 0)
	up = (head - foot).normalized()
	face = up.cross(-PORT).normalized()
	if face.dot(FORWARD) < 0:
		face = -face   # the pad's front, toward the pilot
	# the backpad (SJU-17A, NATOPS 2.15.3.13) moving forward through three
	# detents with its adjustment handle (the same drive: UP, MIDDLE, DOWN
	# carry it from aft to full forward)
	backrest = spec.get("backrest")
	pad_bone = bucket_bone
	if backrest:
		steps = backrest["travel"] * INCH
		lever_spec = backrest["handle"]
		c.joint("seat_backrest", foot, "slide", face, "cockpit.seat_backrest_handle", [[0, 0], [1, steps / 2], [2, steps]], parent=bucket_bone, flown=True)   # follows its handle's drive
		pad_bone = "seat_backrest"
		pivot, tip = at(*lever_spec["pivot"]), at(*lever_spec["tip"])
		throw = math.radians(lever_spec["throw"])
		c.joint("seat_backrest_handle", pivot, "rotate", -PORT, "cockpit.seat_backrest_handle", [[0, 0], [1, throw / 2], [2, throw]], parent=bucket_bone, positions=3)
		c.piece("cockpit", swept([pivot, tip], lever_spec["tube"] * INCH, 10), "seat_backrest_handle", lever_spec.get("finish", "black"))
		c.piece("cockpit", spheroid(tip, tip - pivot, lever_spec["knob"] / 2 * INCH, lever_spec["knob"] * 1.4 * INCH, 12, 6), "seat_backrest_handle", lever_spec.get("finish", "black"))
		c.grip("seat_backrest_handle", tip, lever_spec["knob"] * INCH)
	c.piece("cockpit", slab(foot.lerp(head, 0.5) - face * (pad["thickness"] * INCH), -PORT, up, face, pad["half"] * 2 * INCH, (head - foot).length, pad["thickness"] * INCH),
		pad_bone, finish=pad.get("finish", "cushion"))
	c.piece("cockpit", slab(foot.lerp(head, 0.5) - face * ((pad["thickness"] + pad["frame"]) * INCH), -PORT, up, face, (pad["half"] + 1.0) * 2 * INCH,
		(head - foot).length + 1.0 * INCH, pad["frame"] * INCH), pad_bone, finish=plates.get("finish", "grey"))
	# the headbox: its front raked back from its foot to its top where
	# `front` gives the two ([at the bottom, at the top]), its headrest pad
	# on that face
	h = spec["headbox"]
	low, high = h["front"] if isinstance(h["front"], list) else (h["front"], h["front"])

	def face(wl):
		return low + (high - low) * (wl - h["bottom"]) / (h["top"] - h["bottom"])

	side = [(low, h["bottom"]), (h["back"], h["bottom"]), (h["back"], h["top"]), (high, h["top"])]
	points = [at(f, w, 0) - at(low, h["bottom"], 0) for f, w in side]
	if sum(a.cross(b).dot(-PORT) for a, b in zip(points, points[1:] + points[:1])) < 0:
		points.reverse()
	c.piece("cockpit", prism(points, at(low, h["bottom"], -h["half"]), -PORT, 2 * h["half"] * INCH), finish=h.get("finish", "black"))
	breakers = h.get("breakers")
	if breakers:
		for plate in breaker(breakers, h, face):
			c.piece("cockpit", plate, finish=breakers.get("finish", "black"))
	rest = h.get("headrest")
	if rest:
		c.piece("cockpit", headrest(rest, face), finish=rest.get("finish", "cushion"))
	structure(c, spec)
	handle = spec["handle"]
	top, width, height, tube = at(*handle["top"]), handle["width"], handle["height"], handle["tube"]
	c.joint("seat_ejection", top - UP * ((height - tube) * INCH), "slide", UP, "cockpit.seat_ejection", [[0, 0], [1, handle["travel"] * INCH]], parent=bucket_bone, positions=2)   # hinged between its legs' feet
	# the loop: its legs down from the bar's ends, the bar's corners rounded
	r = handle.get("corner", 0.6)
	half_w = width / 2 - tube
	points = [(-half_w, -height + tube)]
	for k_ in range(9):
		a_ = math.pi / 2 * k_ / 8
		points.append((-half_w + r - r * math.cos(a_), -r + r * math.sin(a_)))
	for k_ in range(9):
		a_ = math.pi / 2 * k_ / 8
		points.append((half_w - r + r * math.sin(a_), -r + r * math.cos(a_)))
	points.append((half_w, -height + tube))
	world = [top + (-PORT) * (u * INCH) + UP * (v * INCH) for u, v in points]
	# cut into bands along its length, alternating yellow and black
	lengths = [0.0]
	for p, q in zip(world, world[1:]):
		lengths.append(lengths[-1] + (q - p).length)
	band = handle["band"] * INCH
	marks = [i * band for i in range(int(lengths[-1] / band) + 1)] + [lengths[-1]]
	def along(d):
		for i in range(len(world) - 1):
			if lengths[i + 1] >= d:
				f = (d - lengths[i]) / max(lengths[i + 1] - lengths[i], 1e-12)
				return world[i].lerp(world[i + 1], f)
		return world[-1]
	for n, (d0, d1) in enumerate(zip(marks, marks[1:])):
		if d1 - d0 < 1e-6:
			continue
		inner_pts = [along(d0)] + [p for p, d in zip(world, lengths) if d0 < d < d1] + [along(d1)]
		c.piece("cockpit", swept(inner_pts, tube * INCH, 10), "seat_ejection", "yellow" if n % 2 == 0 else "black")
	c.grip("seat_ejection", top, width / 2 * INCH)
	ring = spec["oxygen"]
	centre = at(*ring["at"])
	c.joint("seat_oxygen", centre, "slide", UP, "cockpit.seat_oxygen", [[0, 0], [1, ring["travel"] * INCH]], parent=bucket_bone, positions=2)
	loop = [centre + FORWARD * (ring["radius"] * INCH * math.sin(2 * math.pi * k_ / 24)) + UP * (ring["radius"] * INCH * (1 - math.cos(2 * math.pi * k_ / 24))) for k_ in range(1, 24)]
	c.piece("cockpit", swept(loop, ring["tube"] * INCH, 8), "seat_oxygen", "green")
	c.grip("seat_oxygen", centre + UP * (ring["radius"] * INCH), ring["radius"] * INCH)
	reset = ring.get("reset")
	if reset:
		# the reset button on the handle's front end (NATOPS 2.15.3.10), pushed down
		where = centre + FORWARD * (ring["radius"] * INCH) + UP * (ring["radius"] * INCH)
		c.joint("seat_oxygen_reset", where, "slide", UP, "cockpit.seat_oxygen_reset", [[0, 0], [1, -reset["travel"] * INCH]], parent="seat_oxygen", momentary=True)
		c.piece("cockpit", disc(where, FORWARD, PORT, UP, reset["radius"] * INCH, 0.12 * INCH, 12), "seat_oxygen_reset", "black")
		c.grip("seat_oxygen_reset", where, reset["radius"] * INCH)
	for name, lever_spec in (("seat_safety", spec["safe"]), ("seat_override", spec["override"]), ("seat_harness", spec.get("harness"))):
		if not lever_spec:
			continue
		pivot = at(*lever_spec["pivot"])
		tip = at(*lever_spec["tip"])
		c.joint(name, pivot, "rotate", -PORT, f"cockpit.{name}", [[0, 0], [1, math.radians(lever_spec["throw"])]], parent=bucket_bone, positions=2)
		bone = name
		if "pull" in lever_spec:
			# lifted against its spring before it moves (the harness handle, 2.15.3.7)
			c.joint(f"{name}_pull", pivot, "slide", UP, f"cockpit.{name}_pull", [[0, 0], [1, lever_spec["pull"] * INCH]], parent=name, momentary=True)
			c.grip(f"{name}_pull", tip, lever_spec["knob"] * INCH)
			bone = f"{name}_pull"
		c.piece("cockpit", swept([pivot, tip], lever_spec["tube"] * INCH, 10), bone, lever_spec.get("finish", "yellow"))
		c.piece("cockpit", spheroid(tip, tip - pivot, lever_spec["knob"] / 2 * INCH, lever_spec["knob"] * 1.4 * INCH, 12, 6), bone, lever_spec.get("finish", "yellow"))
		c.grip(name, tip, lever_spec["knob"] * INCH)
		button = lever_spec.get("button")
		if button:
			# a small part riding the handle, a share of the way from its pivot
			# to its tip: the SAFE/ARMED handle's locking lever squeezed in its
			# cutout, the override handle's thumb button pressed (2.15.3.5, 2.15.3.11)
			where = pivot.lerp(tip, button["share"]) + UP * (lever_spec["tube"] * INCH)
			motion = button.get("motion", "press")
			if motion == "press":
				c.joint(button["name"], where, "slide", UP, f"cockpit.{button['name']}", [[0, 0], [1, -button["travel"] * INCH]], parent=name, momentary=True)
			else:
				c.joint(button["name"], where, "rotate", -PORT, f"cockpit.{button['name']}", [[0, 0], [1, math.radians(button["throw"])]], parent=name, momentary=True)
			c.piece("cockpit", slab(where, FORWARD, PORT, UP, button["size"][0] * INCH, button["size"][1] * INCH, 0.12 * INCH), button["name"], button.get("finish", "black"))
			c.grip(button["name"], where, max(button["size"]) / 2 * INCH)
	switch_spec = spec.get("switch")
	if switch_spec:
		# the bucket position switch on the bucket's left side (2.15.3.12):
		# forward lowers, aft raises, springing back to the middle; its lever
		# stands up off its plate, rocking fore and aft, as the gap between the
		# bucket and the console's wall leaves no room for one standing out
		where = at(*switch_spec["at"])
		c.piece("cockpit", slab(where, -FORWARD, UP, PORT, 0.9 * INCH, 0.7 * INCH, 0.1 * INCH), bucket_bone, "black")
		foot = where + PORT * (0.1 * INCH)
		c.joint("seat_height", foot, "rotate", -PORT, "cockpit.seat_height", [[-1, -0.35], [0, 0], [1, 0.35]], parent=bucket_bone, momentary=True)
		c.piece("cockpit", cylinder(foot, UP, 0.08 * INCH, 0.5 * INCH, 8), "seat_height", "grey")
		c.grip("seat_height", foot + UP * (0.5 * INCH), 0.16 * INCH)
	for side, tab in ((-1, spec.get("snubber")), (1, spec.get("snubber"))):
		if not tab:
			continue
		# the leg restraint snubber release tabs on the bucket's front, pulled
		# inboard (2.15.3.8.1)
		name = "seat_snubber_left" if side < 0 else "seat_snubber_right"
		where = at(tab["at"][0], tab["at"][1], side * tab["at"][2])
		c.joint(name, where, "slide", PORT * side, f"cockpit.{name}", [[0, 0], [1, tab["travel"] * INCH]], parent=bucket_bone, momentary=True)
		c.piece("cockpit", slab(where - FORWARD * (0.15 * INCH), PORT, UP, FORWARD, tab["size"][0] * INCH, tab["size"][1] * INCH, 0.15 * INCH), name, tab.get("finish", "red"))
		c.grip(name, where, max(tab["size"]) / 2 * INCH)


def sided(c, outline, starboard, width, finish):
	# a solid whose side view is outline ([FS, WL] points, either winding),
	# from buttline starboard - width to starboard (inches)
	points = [at(f, w, 0) - at(*outline[0], 0) for f, w in outline]
	if sum(a.cross(b).dot(-PORT) for a, b in zip(points, points[1:] + points[:1])) < 0:
		points.reverse()
	c.piece("cockpit", prism(points, at(*outline[0], starboard - width), -PORT, width * INCH), finish=finish)


def structure(c, spec):
	# What the headbox stands on (layout.panel seat beams, catapult,
	# mechanism), fixed with it: behind the back pad, each line `behind`
	# inches behind the pad's face and parallel to it, so leaning with the
	# pad (its face at a waterline: face(wl)). The main beams, two bars
	# `width` across and `depth` deep either side of the centreline at
	# `half`, and the catapult between them, a tube of `radius` on the
	# centreline, each from `bottom` up into the headbox (`sink` inches past
	# its bottom); the mechanisms under the headbox (the harness reel, the
	# cartridges and their hoses, as one block) from the headbox's bottom
	# down to `bottom`, from their line back to `back`, `half` either side.
	# The lines stand clear of the back pad's frame by more than the
	# bucket's travel shifts it across them
	pad, h = spec["back"], spec["headbox"]
	(f0, w0), (f1, w1) = pad["foot"], pad["head"]
	lean = (f1 - f0) / (w1 - w0)
	square = math.sqrt(1 + lean * lean)   # a line `behind` inches behind the face, square to it, lies this much further aft at a waterline

	def face(wl, behind=0.0):
		return f0 + lean * (wl - w0) + behind * square

	beams = spec.get("beams")
	if beams:
		top = h["bottom"] + beams.get("sink", 0.1)
		for side in (-1, 1):
			outline = [(face(beams["bottom"], beams["behind"]), beams["bottom"]), (face(beams["bottom"], beams["behind"] + beams["depth"]), beams["bottom"]),
				(face(top, beams["behind"] + beams["depth"]), top), (face(top, beams["behind"]), top)]
			sided(c, outline, side * beams["half"] + beams["width"] / 2, beams["width"], beams.get("finish", "black"))
	catapult = spec.get("catapult")
	if catapult:
		base = at(face(catapult["bottom"], catapult["behind"]), catapult["bottom"], 0)
		top = at(face(h["bottom"] + catapult.get("sink", 0.6), catapult["behind"]), h["bottom"] + catapult.get("sink", 0.6), 0)
		c.piece("cockpit", cylinder(base, top - base, catapult["radius"] * INCH, (top - base).length, 20), finish=catapult.get("finish", "grey"))
	mechanism = spec.get("mechanism")
	if mechanism:
		top = h["bottom"] + mechanism.get("sink", 0.1)
		low = mechanism["bottom"]
		outline = [(face(low, mechanism["behind"]), low), (mechanism["back"], low), (mechanism["back"], top), (face(top, mechanism["behind"]), top)]
		sided(c, outline, mechanism["half"], 2 * mechanism["half"], mechanism.get("finish", "black"))


def equipment(c, spec):
	# The boxes on the deck behind the seat (layout.panel equipment): each
	# [FS from, FS to, BL from, BL to, its foot's WL, its height, finish], a
	# block standing up from its foot
	for f0, f1, b0, b1, foot, height, finish in spec["boxes"]:
		points = [at(f, foot, b) - at(f0, foot, b0) for f, b in ((f0, b0), (f1, b0), (f1, b1), (f0, b1))]
		if sum(a.cross(b).dot(UP) for a, b in zip(points, points[1:] + points[:1])) < 0:
			points.reverse()
		c.piece("cockpit", prism(points, at(f0, foot, b0), UP, height * INCH), finish=finish)


def breaker(spec, h, face):
	# The canopy breakers at the headbox's top corners: on each side a plate
	# `thickness` thick, its outer face `inset` inside the side's plane, its
	# front edge on the headbox's raked face (as far behind it as the inset)
	# rising `rise` above the top, its top edge falling aft to the top over
	# `length`. Sunk a tenth of an inch into the top, so the plate and the
	# headbox share no face
	top, sink, inset = h["top"], 0.1, spec.get("inset", 0.03)

	def front(wl):
		return face(wl) + inset

	outline = [(front(top - sink), top - sink), (front(top) + spec["length"], top - sink), (front(top) + spec["length"], top), (front(top + spec["rise"]), top + spec["rise"])]
	points = [at(f, w, 0) - at(*outline[0], 0) for f, w in outline]
	if sum(a.cross(b).dot(-PORT) for a, b in zip(points, points[1:] + points[:1])) < 0:
		points.reverse()
	plates = []
	for side in (-1, 1):
		outer = side * (h["half"] - inset)
		inner = outer - side * spec["thickness"]
		plates.append(prism(points, at(*outline[0], min(outer, inner)), -PORT, spec["thickness"] * INCH))
	return plates


def headrest(rest, face):
	# The headrest pad on the headbox's raked face (face(wl), the face's
	# station at a waterline): thickness inches proud of it, half either side,
	# from bottom to top. A cushion: its front edges, its top's and its
	# bottom's, rounded round inches, so a section level across it near the
	# top or bottom is the pad's drawn in by the rounding. Its back stands a
	# tenth of an inch inside the headbox, so the two never share a face
	r, depth, half = rest.get("round", 0.0), rest["thickness"], rest["half"]
	bottom, top = rest["bottom"], rest["top"]
	if r <= 0:
		pad = [(face(bottom) - depth, bottom), (face(bottom), bottom), (face(top), top), (face(top) - depth, top)]
		points = [at(f, w, 0) - at(*pad[0], 0) for f, w in pad]
		if sum(a.cross(b).dot(-PORT) for a, b in zip(points, points[1:] + points[:1])) < 0:
			points.reverse()
		return prism(points, at(*pad[0], -half), -PORT, 2 * half * INCH)
	if r > min(depth, half, (top - bottom) / 2):
		raise ValueError(f"headrest: its rounding ({r} in) is more than its thickness, half width or half height allow")
	steps = [math.radians(a) for a in (80, 60, 40, 20, 0)]   # down from the cap's flat to the full section; the cap keeps a sixth of the radius, so no face collapses
	levels = [(bottom + r - r * math.sin(a), r * math.cos(a)) for a in steps] + [(top - r + r * math.sin(a), r * math.cos(a)) for a in reversed(steps)]
	rings = []
	for wl, bend in levels:
		d, w = depth - r + bend, half - r + bend   # the section's depth and half width, its front corners rounded bend inches
		section = [(-0.1, -w)]
		section += [(d - bend + bend * math.sin(a), -w + bend - bend * math.cos(a)) for a in (math.pi / 2 * j / 4 for j in range(5))]
		section += [(d - bend + bend * math.cos(a), w - bend + bend * math.sin(a)) for a in (math.pi / 2 * j / 4 for j in range(5))]
		section.append((-0.1, w))
		rings.append([at(face(wl) - fore, wl, across) for fore, across in section])
	ring = rings[0]
	if sum(a.cross(b).dot(UP) for a, b in zip(ring, ring[1:] + ring[:1])) < 0:   # counter-clockwise seen from above, as loft caps it
		rings = [list(reversed(r_)) for r_ in rings]
	return loft(rings)


def canopy(c, spec):
	# What the canopy carries inside its bow (layout.panel canopy): the three
	# rear-view mirrors, the chart light, the LOCK and SHOOT lights' box and
	# the two hand-holds, on joints that move as the
	# exterior's canopy does (layout.motion canopy: slid aft and up to unlatch,
	# then swung up about its hinge at its aft top), from the canopy's own drive
	# (cockpit.canopy, 0 shut to 1 open), and lifted out of sight once it is
	# jettisoned (cockpit.canopy_gone 1: a bone cannot hide the skinned mesh's
	# vertices, so it carries them away). Each mirror is set as a pilot sets
	# his (mirrors set): turned to send the design eye's sight line to its
	# middle on along its setting, the centre one dead aft over the headrest,
	# each side one level and out to its own side, as the engine sets its live
	# glass (mirror_setting), so that glass lies on this one; its glass in a
	# black frame on a stalk to the bow's frame
	motion = FACTS["layout"]["motion"]["canopy"]["value"]
	hinge = at(motion["hinge"][0], motion["hinge"][1], 0)
	slide = AFT * (motion["slide"] * INCH) + UP * (motion["rise"] * INCH)
	c.joint("canopy_slide", hinge, "slide", slide.normalized(), "cockpit.canopy", [[0, 0], [motion["unlatch"], round(slide.length, 5)], [1, round(slide.length, 5)]], flown=True)
	c.joint("canopy_frame", hinge, "rotate", -PORT, "cockpit.canopy", [[0, 0], [motion["unlatch"], 0], [1, math.radians(motion["open"])]], parent="canopy_slide", flown=True)
	c.joint("canopy_gone", hinge, "slide", UP, "cockpit.canopy_gone", [[0, 0], [1, spec["gone"]]], parent="canopy_frame", flown=True)
	eye = at(FACTS["layout"]["eye"]["station"], FACTS["layout"]["eye"]["waterline"], 0)
	m = spec["mirrors"]
	setting = m["set"]
	for k, centre in enumerate(m["centres"]):
		w, h = m["sizes"][k]
		middle = at(*centre)
		if abs(centre[2]) < setting["middle"]:
			toward = AFT * math.cos(math.radians(setting["above"])) + UP * math.sin(math.radians(setting["above"]))
		else:
			toward = AFT * math.cos(math.radians(setting["out"])) - PORT * math.copysign(math.sin(math.radians(setting["out"])), centre[2])
		face = ((eye - middle).normalized() + toward).normalized()
		right = UP.cross(face).normalized()
		up = face.cross(right)
		if m["rolls"][k] and centre[2]:
			# a side mirror lies along the arch: turned in its own plane, its
			# top toward the centreline, which leaves its setting as it was
			inboard = PORT * math.copysign(1.0, centre[2])
			turns = [Matrix.Rotation(s * math.radians(m["rolls"][k]), 3, face) @ up for s in (1, -1)]
			up = max(turns, key=lambda u: u.dot(inboard))
			right = up.cross(face)
		# its glass rounded at the corners (`corners`; a side one's ends
		# half round), in a black frame `frame` wider all round and as round;
		# the engine lays its live glass on the same outline
		def rounded(width, height, corner):
			outline = oval(right, up, width * INCH, height * INCH, min(corner, width, height) * INCH, face)
			return [p for i, p in enumerate(outline) if (p - outline[i - 1]).length > 1e-9]   # a half round end leaves no straight between its corners
		corner = m["corners"][k]
		glass = rounded(w / 2, h / 2, corner)
		c.piece("cockpit", prism(rounded(w / 2 + m["frame"], h / 2 + m["frame"], corner + m["frame"]), middle - face * (m["depth"] * INCH), face, m["depth"] * INCH), "canopy_gone", "black")
		c.piece("cockpit", prism(glass, middle, face, 0.02 * INCH), "canopy_gone", m.get("glass", "screw"))
		c.mirrors.append({"at": exported(middle + face * (0.02 * INCH) - c.hinges["canopy_gone"]), "normal": exported(face), "right": exported(right), "up": exported(up),
			"size": [round(w * INCH, 5), round(h * INCH, 5)], "outline": [[round(p.dot(right), 5), round(p.dot(up), 5)] for p in glass], "joint": "canopy_gone"})
		# its links (`links`: how far along its length from its middle, and
		# the link's own mount on the bow frame) from its back, and a block
		# (`blocks`: across and thick) from the middle of its back to its mount
		mount = m["mounts"][k]
		length, across = (right, up) if w > h else (up, right)
		toward = across * (math.copysign(min(w, h) / 4, (at(*mount) - middle).dot(across)) * INCH)   # its back, half way to the edge nearer the bow
		back = middle - face * (m["depth"] * INCH * 0.5) + toward
		for offset, end in m["links"][k]:
			c.piece("cockpit", swept([back + length * (offset * INCH), at(*end)], m["stalk"] * INCH, 8), "canopy_gone", "black")
		block = m["blocks"][k]
		if block:
			start, end = back, at(*mount)
			axis = (end - start).normalized()
			side = (length - axis * length.dot(axis)).normalized()
			normal = side.cross(axis)
			c.piece("cockpit", slab((start + end) / 2 - normal * (block[1] / 2 * INCH), side, axis, normal, block[0] * INCH, (end - start).length, block[1] * INCH), "canopy_gone", "black")
	holds = spec.get("handholds")
	if holds:
		# a hand-hold either side, a D-shaped loop of bar standing off the bow
		# frame between its two feet, its grip `reach` in from the line
		# between them toward the arch's middle (WL 145 on the centreline)
		for side in (1, -1):
			a, b = (at(e[0], e[1], side * e[2]) for e in holds["ends"])
			chord = (b - a).normalized()
			middle = (a + b) / 2
			inward = at(0, 145, 0) - middle
			inward.x = 0.0
			inward = (inward - chord * inward.dot(chord)).normalized()
			path = []
			for s in range(25):
				t = (1 - math.cos(math.pi * s / 24)) / 2   # closer together at the feet, where the bar turns
				lift = (1 - abs(2 * t - 1) ** 4) ** 0.25
				path.append(a + (b - a) * t + inward * (holds["reach"] * lift * INCH))
			c.piece("cockpit", swept(path, holds["radius"] * INCH, 10), "canopy_gone", "black")
	box = spec.get("lights")
	if box:
		# the LOCK and SHOOT lights' box: its cells stacked down its face, each a
		# lamp recorded for the engine, riding the canopy
		middle = at(*box["at"])
		face = (eye - middle).normalized()
		right = UP.cross(face).normalized()
		up = face.cross(right)
		w, h = box["size"]
		c.piece("cockpit", slab(middle - face * (0.5 * INCH), right, up, face, w * INCH, h * INCH, 0.5 * INCH), "canopy_gone", "black")
		if "mount" in box:   # its arm to the bow frame
			c.piece("cockpit", swept([middle - face * (0.25 * INCH), at(*box["mount"])], 0.15 * INCH, 8), "canopy_gone", "black")
		cell = h / len(box["cells"])
		for k, (name, text, colour) in enumerate(box["cells"]):
			centre = middle + up * ((h / 2 - cell * (k + 0.5)) * INCH)
			c.piece("cockpit", slab(centre, right, up, face, (w - 0.12) * INCH, (cell - 0.08) * INCH, 0.03 * INCH), "canopy_gone", "black")
			if name:
				c.lamps[name] = {"at": exported(centre + face * (0.03 * INCH) - c.hinges["canopy_gone"]), "normal": exported(face), "right": exported(right),
					"up": exported(up), "size": [round((w - 0.12) * INCH, 5), round((cell - 0.08) * INCH, 5)], "colour": colour, "joint": "canopy_gone"}
			if text:
				c.legend(text, centre + face * (0.04 * INCH), face, 0.09 * INCH, "panel", "canopy_gone", right)
	light = spec["chart"]
	base = at(*light["at"])
	# it swivels about the vertical on its arm (chart_light_pan) and tilts
	# about a level axis square to its beam (chart_light_tilt), both turned
	# by hand anywhere over their range
	c.joint("chart_light_pan", base, "rotate", UP, "cockpit.chart_light_pan", [[0, 0], [1, math.radians(light["turn"])]], parent="canopy_gone", smooth=True)
	if "mount" in light:   # its arm to the bow frame, fixed, the light swivelling on its end
		c.piece("cockpit", swept([base, at(*light["mount"])], light["radius"] * 0.4 * INCH, 8), "canopy_gone", "black")
	aim = (eye + (FORWARD * 0.3 - UP) * (12 * INCH) - base).normalized()   # toward the pilot's lap
	tilt = UP.cross(aim).normalized()
	c.joint("chart_light_tilt", base, "rotate", tilt, "cockpit.chart_light_tilt", [[0, -math.radians(light.get("tilt", 40))], [1, math.radians(light.get("tilt", 40))]], parent="chart_light_pan", smooth=True)
	c.piece("cockpit", spheroid(base, UP, light["radius"] * 0.7 * INCH, light["radius"] * 1.4 * INCH, 12, 6), "chart_light_pan", "black")
	c.piece("cockpit", cylinder(base, aim, light["radius"] * INCH, light["length"] * INCH, 24), "chart_light_tilt", "black")
	c.piece("cockpit", disc(base + aim * (light["length"] * INCH), *frame(aim)[:2], aim, light["radius"] * 0.8 * INCH, 0.02 * INCH, 24), "chart_light_tilt", "screw")
	c.grip("chart_light_pan", base, light["radius"] * 1.2 * INCH)
	c.grip("chart_light_tilt", base + aim * (light["length"] * INCH / 2), light["radius"] * 1.5 * INCH)


def through(points, steps):
	# a smooth line through points (Catmull-Rom), each span cut into steps
	ends = [points[0] * 2 - points[1]] + list(points) + [points[-1] * 2 - points[-2]]
	out = []
	for i in range(1, len(ends) - 2):
		p0, p1, p2, p3 = ends[i - 1:i + 3]
		for k in range(steps if i < len(ends) - 3 else steps + 1):
			t = k / steps
			out.append(0.5 * (p1 * 2 + (p2 - p0) * t + (p0 * 2 - p1 * 5 + p2 * 4 - p3) * t * t + (p1 * 3 - p0 - p2 * 3 + p3) * t ** 3))
	return out


STEPS = 4   # points a span of the windscreen's bow and the lines beside it (through())


def bowline(spec):
	# The windscreen's bow (layout.panel arch `bow`) and its glass line, each
	# carried straight down to WL `foot` in the rail and smoothed through
	# STEPS points a span; the bow's own feet among its points, above the
	# legs' runs into the rail; the normal of the plane the bow leans in,
	# aft; and at each bow point the direction square to the bow in that
	# plane, toward the arch's middle. Each glass point lies opposite the bow
	# point of its place in the list, so the two lines have as many points,
	# and no point of either line, its legs' feet included, stands on the one
	# before it
	foot = spec["foot"]
	if len(spec["bow"]) != len(spec["glass"]):
		raise ValueError(f"the arch's bow has {len(spec['bow'])} points and its glass line {len(spec['glass'])}: each glass point lies opposite a bow point")
	lines = []
	for name in ("bow", "glass"):
		given = [[spec[name][0][0], foot, spec[name][0][2]], *spec[name], [spec[name][-1][0], foot, spec[name][-1][2]]]
		for k, (a, b) in enumerate(zip(given, given[1:])):
			if math.dist(a, b) < 1e-4:
				raise ValueError(f"the arch's {name} line repeats its point {list(b)} (its points {k} and {k + 1}, counting its first leg's foot at WL {foot} as 0)")
		lines.append([at(*p) for p in given])
	bow, glass = (through(line, STEPS) for line in lines)
	ends = (STEPS, len(bow) - 1 - STEPS)
	left, right, top = lines[0][1], lines[0][-2], lines[0][len(lines[0]) // 2]
	middle = (left + right) / 2
	lean = (right - left).cross(top - middle).normalized()
	if lean.dot(AFT) < 0:
		lean = -lean
	inwards = []
	for i, p in enumerate(bow):
		along = (bow[min(i + 1, len(bow) - 1)] - bow[max(i - 1, 0)]).normalized()
		inward = lean.cross(along).normalized()
		if inward.dot(middle - p) < 0:
			inward = -inward
		inwards.append(inward)
	return bow, glass, ends, lean, inwards


def wound(rings, path):
	# each ring counter-clockwise seen along the path, as loft() wants
	out = []
	for k, ring in enumerate(rings):
		along = path[min(k + 1, len(path) - 1)] - path[max(k - 1, 0)]
		centre = sum(ring, Vector()) / len(ring)
		out.append(ring if (ring[0] - centre).cross(ring[1] - centre).dot(along) > 0 else list(reversed(ring)))
	return out


def arch(c, spec):
	# The windscreen's arch inside the bow (layout.panel arch): its aft face
	# (`finish`) hanging inward from the bow, square to the bow's line in the
	# plane the bow leans in, `depth` in where the arch's inward runs level
	# (the legs) and `crown` face depth in where it points straight down (the
	# crown), between the two over `crown` face blend (the inward's downward
	# share); its inner face (`flange`) running forward from the face's inner
	# edge along the glass, on the legs to the glass line (`glass`), at the
	# crown `crown` run inches forward of the bow along the glass, between
	# the two over `crown` blend, its forward corner as deep under the glass
	# as the face on the legs and `crown` depth under it at the crown, rising
	# toward it with the face's depth, and closing up to just inside the
	# glass there, each leg carried straight down to WL `foot` in the rail;
	# and a row of domed bolt heads on the inner face `along` its run from
	# the face, from foot to foot. The canopy's bow frame lies on its face
	# while the canopy is shut (bow())
	bow, glass, ends, lean, inwards = bowline(spec)
	depth, inset, sunk = spec["depth"] * INCH, spec["inset"] * INCH, 0.06 * INCH
	crown = spec["crown"]
	hang, under, reach, (level, down), (top, bottom) = crown["face"]["depth"] * INCH, crown["depth"] * INCH, crown["run"] * INCH, crown["blend"], crown["face"]["blend"]
	if not 2 * inset < hang:
		raise ValueError(f"the arch's face hangs {crown['face']['depth']} in from the bow at the crown: it must hang deeper than twice the inset")
	if not 2 * inset < under <= hang:
		raise ValueError(f"the arch's inner face reaches {crown['depth']} in under the glass at the crown: it must lie between twice the inset and the face's depth there")
	if not 0 < crown["run"]:
		raise ValueError(f"the arch's inner face runs {crown['run']} in forward of the bow at the crown: it must run forward")
	for name, (start, end) in (("", (level, down)), (" face", (top, bottom))):
		if not 0 <= start < end <= 1:
			raise ValueError(f"the arch's crown{name} blend runs from {start} to {end} of the inward's downward share: it must rise within 0 to 1")
	faces, flanges, row = [], [], []
	for i, p in enumerate(bow):
		inward = inwards[i]
		share = min(max((-inward.z - level) / (down - level), 0.0), 1.0)
		hung = min(max((-inward.z - top) / (bottom - top), 0.0), 1.0)
		deep = depth + (hang - depth) * hung
		outer, inner = p + inward * inset, p + inward * deep
		faces.append([outer, inner, inner - lean * sunk, outer - lean * sunk])
		# the inner face's solid starts just forward of the face's slab, so the
		# two never share a face the exporter would take for a duplicate; seen
		# from the seat its inner side, running forward, shows past the face's
		# inner edge
		back = lean * (sunk + 0.01 * INCH)
		# where the glass begins: the glass line on the legs, `crown` run
		# forward of the bow at the crown, along the line between them
		along = glass[i] - p
		front = p + along * (1.0 + (reach / along.length - 1.0) * share)
		ahead = front + inward * (deep - (hang - under) * hung)
		flanges.append([outer + inward * (2 * inset) - back, inner - back, ahead, front + inward * (2 * inset)])
		row.append((inner - back).lerp(ahead, spec["bolts"]["along"]))
	c.piece("cockpit", loft(wound(faces, bow)), finish=spec["finish"])
	c.piece("cockpit", loft(wound(flanges, bow)), finish=spec["flange"])
	# the bolts: domes on the inner face at even steps along it, facing into
	# the cockpit, the row centred between the bow's feet
	bolts = spec["bolts"]
	run = row[ends[0]:ends[1] + 1]
	lengths = [0.0]
	for a, b in zip(run, run[1:]):
		lengths.append(lengths[-1] + (b - a).length)
	pitch = bolts["pitch"] * INCH
	count = int(lengths[-1] / pitch) + 1
	start = (lengths[-1] - (count - 1) * pitch) / 2
	j = 0
	for k in range(count):
		s = start + k * pitch
		while j < len(run) - 2 and lengths[j + 1] < s:
			j += 1
		t = (s - lengths[j]) / (lengths[j + 1] - lengths[j])
		centre = run[j].lerp(run[j + 1], t)
		i = ends[0] + j
		along = (flanges[i][2] - flanges[i][1]).normalized()   # the inner face's run forward
		normal = (inwards[i] - along * inwards[i].dot(along)).normalized()   # square to the inner face, into the cockpit
		c.piece("cockpit", spheroid(centre, normal, bolts["diameter"] / 2 * INCH, 2 * bolts["height"] * INCH, 10, 4), finish=bolts["finish"])


def bow(c, spec, arch):
	# The canopy's bow frame (layout.panel canopy frame), riding the canopy
	# (canopy_gone) along the windscreen's bow (arch bow) between the bow's
	# feet, inside the canopy's painted band. The band's skin stands `skin`
	# in outside the bow line at the bow and runs straight to the band's aft
	# edge (`edge`, where the glass starts, opposite each bow point). The
	# frame: its forward wall (`wall`), `gap` in aft of the arch's face while
	# the canopy is shut, behind the seal (`seal`) along its forward face,
	# each `depth` in deep from the skin in the bow's plane and `thickness`
	# thick; at each foot a web (`gussets`) carrying the wall on to `depth`
	# in deep at the foot, its inner edge running straight up to the wall
	# `height` in up the leg, posts across between them leaving `holes`
	# lightening holes, each bar `bar` in wide; a lip (`lip`) standing in
	# square to the skin along the edge; and
	# a cable bundle (`cable`) from the foot on the side `from` points to,
	# `along` the band's width aft of the bow and standing `stand` in off the
	# skin, over the crown to BL `to`, held to the skin by P-clamps
	# (`clamps`) at `pitch` along it, a lead from it to each of `leads`. Its
	# feet stand on the sill: each foot's section moved up the bow to WL
	# `foot`, the edge's ends where the frame meets the sill aft
	line, _, (first, last), lean, inwards = bowline(arch)
	line, inwards = list(line), list(inwards)
	if "foot" in spec:
		for i, j in ((first, first + 1), (last, last - 1)):
			a, b = line[i], line[j]
			u = (spec["foot"] - (a.z / INCH + 105)) / ((b.z - a.z) / INCH)
			if not 0 <= u < 1:
				raise ValueError(f"the bow frame's foot WL {spec['foot']} is not between the bow's foot and the point above it")
			line[i], inwards[i] = a.lerp(b, u), inwards[i].lerp(inwards[j], u).normalized()
	edges = through([at(*p) for p in spec["edge"]], STEPS)
	if len(edges) != last - first + 1:
		raise ValueError(f"the bow frame's edge has {len(spec['edge'])} points, the arch's bow {len(arch['bow'])}")
	finish, skin, inside = spec.get("finish", "black"), spec["skin"] * INCH, 0.02 * INCH
	wall, seal, lip = spec["wall"], spec["seal"], spec["lip"]
	gap = wall["gap"] * INCH
	front = gap + seal["thickness"] * INCH   # the wall's forward face, aft of the bow's plane
	back = front + wall["thickness"] * INCH
	sections = []
	for k, i in enumerate(range(first, last + 1)):
		p, e, inward = line[i], edges[k], inwards[i]
		chord = (e - p).normalized()
		start = p - (inward - chord * inward.dot(chord)).normalized() * skin   # the skin at the bow
		run = (e - start).normalized()
		normal = (inward - run * inward.dot(run)).normalized()   # square to the skin, into the cockpit

		def onskin(offset, p=p, start=start, e=e, inward=inward):
			# the skin in the plane `offset` aft of the bow's, brought just inside it
			u = (offset - (start - p).dot(lean)) / (e - start).dot(lean)
			return start + (e - start) * u + inward * inside
		sections.append({"inward": inward, "start": start, "edge": e, "normal": normal, "run": run, "skin": onskin})
	path = line[first:last + 1]

	def band(offsets, depth):
		# rings in the bow's plane from the skin to depth in deep, between two offsets aft of it
		rings = []
		for s in sections:
			a, b = s["skin"](offsets[0]), s["skin"](offsets[1])
			reach = s["inward"] * (depth * INCH - inside)
			rings.append([a, a + reach, b + reach, b])
		return loft(wound(rings, path))
	c.piece("cockpit", band((gap, front), seal["depth"]), "canopy_gone", seal["finish"])
	c.piece("cockpit", band((front, back), wall["depth"]), "canopy_gone", finish)
	t, reach = lip["thickness"] * INCH, lip["depth"] * INCH
	lips = [[s["edge"] - s["run"] * t + s["normal"] * inside, s["edge"] - s["run"] * t + s["normal"] * reach, s["edge"] + s["normal"] * reach, s["edge"] + s["normal"] * inside] for s in sections]
	c.piece("cockpit", loft(wound(lips, path)), "canopy_gone", finish)
	gussets = spec.get("gussets")
	if gussets:
		width = gussets["bar"] * INCH

		def bar(a, b):
			along = (b - a).normalized()
			return slab((a + b) / 2, along, lean.cross(along).normalized(), lean, (b - a).length + width, width, back - front)
		for order in (sections, sections[::-1]):
			lengths = [0.0]
			for s, n in zip(order, order[1:]):
				lengths.append(lengths[-1] + (n["skin"](front) - s["skin"](front)).length)

			def point(length, depth, order=order, lengths=lengths):
				# up the leg `length` from the foot, `depth` in deep from the skin, on the wall's forward face
				j = min(max(n for n in range(len(lengths) - 1) if lengths[n] <= length), len(lengths) - 2)
				u = (length - lengths[j]) / (lengths[j + 1] - lengths[j])
				a, b = order[j], order[j + 1]
				return a["skin"](front).lerp(b["skin"](front), u) + a["inward"].lerp(b["inward"], u).normalized() * (depth * INCH - inside)
			height, base, deep = gussets["height"] * INCH, wall["depth"] - gussets["bar"] / 2, gussets["depth"] - gussets["bar"] / 2
			corner, top, holes = point(width / 2, deep), point(height, base), gussets["holes"]
			c.piece("cockpit", bar(point(width / 2, base), corner), "canopy_gone", finish)   # along the foot
			c.piece("cockpit", bar(corner, top), "canopy_gone", finish)   # the inner edge
			for k in range(1, holes):
				c.piece("cockpit", bar(point(width / 2 + (height - width / 2) * k / holes, base), corner.lerp(top, k / holes)), "canopy_gone", finish)
	cable = spec.get("cable")
	if cable:
		radius, along, stand = cable["radius"] * INCH, cable["along"], cable["stand"] * INCH
		order = sections[::-1] if cable["from"] > 0 else sections
		route = []
		for s in order:
			centre = s["start"].lerp(s["edge"], along) + s["normal"] * stand
			buttline = -centre.y / INCH
			if route and (buttline - cable["to"]) * cable["from"] < 0:
				# stopped at BL `to`, between this section and the last
				q, n = route[-1]
				u = (cable["to"] + q.y / INCH) / ((centre.y - q.y) / -INCH)
				route.append((q.lerp(centre, u), n.lerp(s["normal"], u).normalized()))
				break
			route.append((centre, s["normal"]))
		points = [q for q, _ in route]
		c.piece("cockpit", swept(points, radius, 10), "canopy_gone", cable["finish"])
		clamps = cable["clamps"]
		lengths = [0.0]
		for a, b in zip(points, points[1:]):
			lengths.append(lengths[-1] + (b - a).length)
		pitch, width, thick = clamps["pitch"] * INCH, clamps["width"] * INCH, clamps["thickness"] * INCH
		s, j = pitch / 2, 0
		while s < lengths[-1]:
			while lengths[j + 1] < s:
				j += 1
			u = (s - lengths[j]) / (lengths[j + 1] - lengths[j])
			centre = points[j].lerp(points[j + 1], u)
			tangent = (points[j + 1] - points[j]).normalized()
			normal = route[j][1].lerp(route[j + 1][1], u)
			normal = (normal - tangent * normal.dot(tangent)).normalized()
			# a collar round the bundle and its tab out to the skin, square to the bundle
			c.piece("cockpit", cylinder(centre - tangent * (width / 2), tangent, radius + thick, width, 12), "canopy_gone", clamps["finish"])
			foot = centre - normal * (stand - inside)
			side = tangent.cross(normal).normalized()
			c.piece("cockpit", slab((centre + foot) / 2 - side * (thick / 2), tangent, normal, side, width, (centre - foot).length, thick), "canopy_gone", clamps["finish"])
			s += pitch
		for target in cable.get("leads", []):
			end = at(*target)
			start = min(points, key=lambda q: (q - end).length)
			c.piece("cockpit", swept([start, end], radius * 0.5, 8), "canopy_gone", cable["finish"])


def sides(c, spec):
	# The canopy's side frames (layout.panel canopy sides), riding the canopy
	# (canopy_gone) along each sill from the bow frame's foot (FS `from`) to
	# its aft frame (`to`): a closed box inside the skin, its outer wall
	# through `outer` ([foot, top] at stations, [FS, WL, BL] on the right, the
	# left mirrored), its web `depth` in inboard of it, each wall `thickness`
	# thick; the web pierced by oval lightening holes (`holes`: `count` from FS
	# `first`, `pitch` apart, `size` along and high, their middles `below` the
	# web's top edge, a second row `lower` below the first between its
	# stations); a doubler along the web's foot under them (`doubler`) with
	# rows of domed rivets; the seal along the box's foot; and what it carries
	# (`camera` on its top, `box` on its web with lamps on the side `lamps`
	# names, the jettison `rocket` low on its web, the `cable` bundle along its
	# top in grommets aft of the box), all of them `finish` but where named
	outer, finish = spec["outer"], spec.get("finish", "black")
	depth, thick = spec["depth"] * INCH, spec["thickness"] * INCH
	holes, doubler, seal = spec["holes"], spec["doubler"], spec["seal"]
	start, end = spec["from"], spec["to"]
	if not outer[0][0][0] <= start < end <= outer[-1][0][0]:
		raise ValueError(f"the canopy's side frames run FS {start}-{end}, outside their outer wall's stations {outer[0][0][0]}-{outer[-1][0][0]}")
	pitch, first, count = holes["pitch"], holes["first"], holes["count"]
	edges = sorted({start, end} | {first + (k - 0.5) * pitch for k in range(count + 1) if start < first + (k - 0.5) * pitch < end})

	def lower(fs):
		# whether a hole's station has a second hole under it
		return "lower" in holes and holes["lower"]["from"] <= fs <= holes["lower"]["to"]
	for side in (1, -1):
		inward = PORT * side   # level, toward the centreline

		def wall(fs, k):
			# the outer wall's foot (k 0) or top (k 1) at a station, carried on past its ends
			j = max([i for i in range(len(outer) - 1) if outer[i][0][0] <= fs] or [0])
			a, b = outer[j][k], outer[j + 1][k]
			u = (fs - a[0]) / (b[0] - a[0])
			return at(fs, a[1] + (b[1] - a[1]) * u, side * (a[2] + (b[2] - a[2]) * u))

		def web(fs, rise):
			# the web's face `rise` in up it from its foot at a station, its up and its along there
			foot, top = wall(fs, 0) + inward * depth, wall(fs, 1) + inward * depth
			up = (top - foot).normalized()
			along = (wall(fs + 0.5, 0) - wall(fs - 0.5, 0)).normalized()
			return foot + up * (rise * INCH), up, along, (top - foot).length / INCH

		def face(up, along):
			# the web's normal, into the cockpit
			n = along.cross(up).normalized()
			return n if n.dot(inward) > 0 else -n
		# the outer wall, the top and the foot, each a strip lofted along the stations
		feet, tops = [wall(s, 0) for s in edges], [wall(s, 1) for s in edges]
		path = feet
		strips = (
			[[f, t, t + inward * thick, f + inward * thick] for f, t in zip(feet, tops)],
			[[t, t + inward * depth, t + inward * depth - UP * thick, t - UP * thick] for t in tops],
			[[f, f + inward * depth, f + inward * depth + UP * thick, f + UP * thick] for f in feet])
		for rings in strips:
			c.piece("cockpit", loft(wound(rings, path)), "canopy_gone", finish)
		# the seal under the foot, an oval tube `across` either side and `height` either side of its middle
		a, h, out = seal["across"] * INCH, seal["height"] * INCH, seal["in"] * INCH
		rings = [[f + inward * out - UP * h + inward * (a * math.cos(2 * math.pi * k / 12)) + UP * (h * math.sin(2 * math.pi * k / 12)) for k in range(12)] for f in feet]
		c.piece("cockpit", loft(wound(rings, path)), "canopy_gone", seal.get("finish", finish))
		# the web: a holed plate between each pair of stations
		hole = holes["size"]
		rivets = doubler["rivets"]
		for s0, s1 in zip(edges, edges[1:]):
			corners = [web(s0, 0)[0], web(s1, 0)[0], web(s1, web(s1, 0)[3])[0], web(s0, web(s0, 0)[3])[0]]
			middles = []
			for k in range(count):
				fs = first + k * pitch
				if s0 <= fs < s1:
					_, up, along, height = web(fs, 0)
					middles.append((fs, height - holes["below"]))
					if lower(fs):
						middles.append((fs, height - holes["lower"]["below"]))
			loops = []
			for fs, rise in middles:
				centre, up, along, _ = web(fs, rise)
				loops.append([centre + along * (hole[0] / 2 * INCH * math.cos(2 * math.pi * k / 16)) + up * (hole[1] / 2 * INCH * math.sin(2 * math.pi * k / 16)) for k in range(16)])
			_, up, along, _ = web((s0 + s1) / 2, 0)
			n = face(up, along)
			c.piece("cockpit", holed_plate(corners, loops, thick, n) if loops else flat_plate(corners, thick, n), "canopy_gone", finish)
			# the doubler along its foot, held under the panel's lowest hole
			high = min([doubler["height"]] + [rise - hole[1] / 2 - doubler["clear"] for _, rise in middles])
			proud = doubler["proud"] * INCH
			plate = [web(s, r)[0] + n * proud for s, r in ((s0, doubler["foot"]), (s1, doubler["foot"]), (s1, high), (s0, high))]
			c.piece("cockpit", flat_plate(plate, proud, n), "canopy_gone", finish)
			# its rivets, `rows` rows evenly up it, `pitch` apart along the frame from its start
			k = math.ceil((s0 - start - rivets["pitch"] / 2) / rivets["pitch"] - 1e-9)
			while start + rivets["pitch"] / 2 + k * rivets["pitch"] < s1:
				fs = start + rivets["pitch"] / 2 + k * rivets["pitch"]
				for row in range(rivets["rows"]):
					rise = doubler["foot"] + (high - doubler["foot"]) * (row + 1) / (rivets["rows"] + 1)
					centre, up, along, _ = web(fs, rise)
					c.piece("cockpit", spheroid(centre + n * proud, n, rivets["diameter"] / 2 * INCH, 2 * rivets["height"] * INCH / math.cos(math.pi / 4), 8, 4), "canopy_gone", finish)
				k += 1
		camera = spec.get("camera")
		if camera:
			# the video camera standing on the box's top, its lens looking forward
			length, width, height = camera["size"]
			top = wall(camera["at"], 1) + inward * (camera["in"] * INCH)
			c.piece("cockpit", slab(top, FORWARD, inward, UP, length * INCH, width * INCH, height * INCH), "canopy_gone", finish)
			lens = top + UP * (height / 2 * INCH) + FORWARD * (length / 2 * INCH)
			c.piece("cockpit", disc(lens, *frame(FORWARD)[:2], FORWARD, camera["lens"] * INCH, 0.1 * INCH, 16), "canopy_gone", camera.get("glass", "screen"))
		unit = spec.get("box")
		if unit:
			# the electronics box on the web's face, from the box's foot up
			middle = (unit["from"] + unit["to"]) / 2
			foot, up, along, _ = web(middle, unit["foot"])
			n = face(up, along)
			length = (web(unit["to"], 0)[0] - web(unit["from"], 0)[0]).length
			c.piece("cockpit", slab(foot + up * (unit["height"] / 2 * INCH), along, up, n, length, unit["height"] * INCH, unit["depth"] * INCH), "canopy_gone", finish)
			for offset, rise, colour in unit.get("lamps", {}).get("right" if side > 0 else "left", []):
				# each lamp `offset` in aft of the box's forward end and `rise` up from its foot, on its face
				centre = foot + along * ((offset - length / INCH / 2) * INCH) + up * (rise * INCH) + n * (unit["depth"] * INCH)
				c.piece("cockpit", disc(centre, along, up, n, unit["lamp"] * INCH, 0.06 * INCH, 12), "canopy_gone", colour)
		rocket = spec.get("rocket")
		if rocket:
			# the jettison rocket motor, its axis `up` the web from its foot and standing `stand` off its face
			radius = rocket["radius"] * INCH
			ends = []
			for fs in (rocket["from"], rocket["to"]):
				point, up, along, _ = web(fs, rocket["up"])
				ends.append(point + face(up, along) * (radius + rocket["stand"] * INCH))
			axis = ends[1] - ends[0]
			c.piece("cockpit", cylinder(ends[0], axis, radius, axis.length, 20), "canopy_gone", rocket["finish"])
			band = rocket.get("band")
			if band:
				u0 = (band["from"] - rocket["from"]) / (rocket["to"] - rocket["from"])
				u1 = (band["to"] - rocket["from"]) / (rocket["to"] - rocket["from"])
				c.piece("cockpit", cylinder(ends[0] + axis * u0, axis, radius + 0.02 * INCH, axis.length * (u1 - u0), 20), "canopy_gone", band.get("finish", finish))
		cable = spec.get("cable")
		if cable:
			# the bundle along the top from its start to the frame's end, in grommets `pitch` apart
			radius = cable["radius"] * INCH
			stations = [cable["from"] + (end - cable["from"]) * k / 16 for k in range(17)]
			route = [wall(s, 1) + inward * (depth / 2) + UP * (radius + 0.02 * INCH) for s in stations]
			c.piece("cockpit", swept(route, radius, 10), "canopy_gone", cable["finish"])
			grommet = cable["grommets"]
			s = cable["from"] + grommet["pitch"] / 2
			while s < end - grommet["length"]:
				centre = wall(s, 1) + inward * (depth / 2) + UP * (radius + 0.02 * INCH)
				along = (wall(s + 0.5, 1) - wall(s - 0.5, 1)).normalized()
				c.piece("cockpit", cylinder(centre - along * (grommet["length"] / 2 * INCH), along, grommet["radius"] * INCH, grommet["length"] * INCH, 12), "canopy_gone", finish)
				s += grommet["pitch"]


def box_between(a, b):
	# a block between two opposite corners (the jet's axes)
	lo = Vector((min(a.x, b.x), min(a.y, b.y), min(a.z, b.z)))
	hi = Vector((max(a.x, b.x), max(a.y, b.y), max(a.z, b.z)))
	size = hi - lo
	return slab((lo + hi) / 2 - UP * (size.z / 2), FORWARD, -PORT, UP, size.x, size.y, size.z)


def pedals(c, spec):
	# The rudder pedals (layout.panel pedals): each a plate leaning back on an
	# arm hung from a pivot under the panel, sliding fore and aft with the
	# rudder (cockpit.rudder, -1 full left to 1 full right: the left pedal
	# forward for left rudder), flown
	# Both ride the reach adjustment (pedal_adjust, NATOPS 2.8.2.2.4: the
	# adjust lever on the panel frees them, springs push them aft and the
	# feet push them forward to the place wanted, 0 the built place, 1 full
	# aft by reach inches); each pedal's plate tips forward about its bottom
	# edge for its toe brake (pedal_left_brake, flown, 0 off to 1 full)
	parent = "fixed"
	if "reach" in spec:
		c.joint("pedal_adjust", at(spec["pivot"][0], spec["pivot"][1], 0), "slide", FORWARD, "cockpit.pedal_adjust", [[0, 0], [1, -spec["reach"] * INCH]], flown=True)   # set by the engine: freed by the lever, pushed by the feet
		parent = "pedal_adjust"
	for side, name in ((-1, "pedal_left"), (1, "pedal_right")):
		centre = at(spec["plate"][0], spec["plate"][1], side * spec["plate"][2])
		travel = spec["travel"] * INCH
		c.joint(name, centre, "slide", FORWARD, "cockpit.rudder", [[-1, -side * travel], [1, side * travel]], parent=parent, flown=True)
		lean = math.radians(spec["lean"])
		up = UP * math.cos(lean) + FORWARD * math.sin(lean)   # the plate's top leaning forward
		face = (-FORWARD) * math.cos(lean) + UP * math.sin(lean)   # its tread facing the pilot's feet, aft and up
		w, h = spec["size"]
		plate_bone = name
		if "brake" in spec:
			# a turn about face x up carries the plate's top toward -face, forward and down
			plate_bone = f"{name}_brake"
			c.joint(plate_bone, centre - up * (h / 2 * INCH), "rotate", face.cross(up), f"cockpit.{plate_bone}", [[0, 0], [1, math.radians(spec["brake"])]], parent=name, flown=True)
		c.piece("cockpit", slab(centre - face * (spec["thickness"] * INCH), -PORT, up, face, w * INCH, h * INCH, spec["thickness"] * INCH), plate_bone, spec.get("finish", "grey"))
		for k_ in range(spec.get("ribs", 0)):
			v = -h / 2 + h * (k_ + 0.5) / spec["ribs"]
			c.piece("cockpit", slab(centre + up * (v * INCH), -PORT, up, face, (w - 0.4) * INCH, 0.12 * INCH, 0.06 * INCH), plate_bone, "black")
		pivot = at(spec["pivot"][0], spec["pivot"][1], side * spec["plate"][2])
		c.piece("cockpit", swept([centre - face * (spec["thickness"] * INCH) + up * (h / 2 * INCH * 0.6), pivot], spec["arm"] * INCH, 8), name, "black")


# ---- the throttles (layout.panel throttles) ----

def span(outline, z):
	# a closed outline's (u, z) extent along u at height z: its lowest and
	# highest crossings of the level line there, or None where it misses
	crossings = [u0 + (u1 - u0) * (z - z0) / (z1 - z0) for (u0, z0), (u1, z1) in zip(outline, outline[1:] + outline[:1])
		if z0 <= z < z1 or z1 <= z < z0]
	return (min(crossings), max(crossings)) if len(crossings) >= 2 else None


def reach(polygon, centre, direction):
	# how far from centre along direction a closed polygon's outline lies:
	# its nearest crossing ahead, or None
	best = None
	(cx, cy), (dx, dy) = centre, direction
	for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
		ex, ey = x1 - x0, y1 - y0
		det = ex * dy - dx * ey   # centre + t direction = (x0, y0) + s edge
		if abs(det) < 1e-12:
			continue
		rx, ry = x0 - cx, y0 - cy
		t, s = (ex * ry - rx * ey) / det, (dx * ry - dy * rx) / det
		if t > 0 and 0 <= s <= 1:
			best = t if best is None else min(best, t)
	return best


def hull(origin, axes, side, end, plan=None, levels=24, sides=32, exponent=2.5):
	# A cast body from its outlines in its own frame, inches: side (x along,
	# z up), end (y across, z up) and optionally plan (x, y, seen from above).
	# Each level is a rounded section, a superellipse of the exponent filling
	# the box the side and end give at its height, cut back to the plan; the
	# levels lofted from the base (the outlines' common bottom) to the top
	# (the lower of their tops), each capped flat: a section closes to a
	# point where both outlines round over, a ridge where one does. axes
	# are the frame's x, y and z in the cockpit's frame
	x, y, z = axes
	bottom = max(min(p[1] for p in side), min(p[1] for p in end))
	top = min(max(p[1] for p in side), max(p[1] for p in end))
	turn = 1 if x.cross(y).dot(z) > 0 else -1   # each section counter-clockwise seen from above, whichever hand the frame is
	rings = []
	for k in range(levels + 1):
		height = bottom + (top - bottom) * (1 - math.cos(math.pi * k / levels)) / 2   # closer at the base and the top, where the outlines turn
		height = min(max(height, bottom + 1e-4), top - 1e-4)   # inside, where each level line crosses both outlines
		(x0, x1), (y0, y1) = span(side, height), span(end, height)
		cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, max((x1 - x0) / 2, 1e-6), max((y1 - y0) / 2, 1e-6)
		ring = []
		for j in range(sides):
			angle = turn * 2 * math.pi * j / sides
			cosine, sine = math.cos(angle), math.sin(angle)
			r = (abs(cosine / a) ** exponent + abs(sine / b) ** exponent) ** (-1 / exponent)
			if plan:
				r = min(r, reach(plan, (cx, cy), (cosine, sine)) or r)
			ring.append(origin + x * ((cx + r * cosine) * INCH) + y * ((cy + r * sine) * INCH) + z * (height * INCH))
		rings.append(ring)
	return loft(rings)


def surface(side, end, exponent, u, height, face):
	# where a hull's section at height meets a line along one face's axis:
	# on the inboard (+y) and outboard (-y) faces u is the point's x and the
	# result its (x, y); on the forward (+x) and aft (-x) faces u is its y
	(x0, x1), (y0, y1) = span(side, height), span(end, height)
	cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
	if face in ("inboard", "outboard"):
		d = b * max(0.0, 1 - min(abs(u - cx) / a, 1.0) ** exponent) ** (1 / exponent)
		return u, cy + d if face == "inboard" else cy - d
	d = a * max(0.0, 1 - min(abs(u - cy) / b, 1.0) ** exponent) ** (1 / exponent)
	return (cx + d if face == "forward" else cx - d), u


def direction(fore, up, starboard):
	# a direction given in the jet's stations (FS, WL, BL increments) in the cockpit's frame
	return (at(fore, up, starboard) - at(0, 0, 0)).normalized()


def swing(pivot, lever, axis, face, slot, distance):
	# the turn about axis through pivot (radians) that carries the lever's
	# line (lever, from the pivot up) where it crosses the face distance
	# inches along slot from its crossing at rest
	def crossing(angle):
		d = Matrix.Rotation(angle, 3, axis) @ lever
		return pivot + d * ((face.centre - pivot).dot(face.normal) / d.dot(face.normal))
	rest, low, high = crossing(0), -0.8, 0.8
	for _ in range(60):
		middle = (low + high) / 2
		if (crossing(middle) - rest).dot(slot) / INCH < distance:
			low = middle
		else:
			high = middle
	return (low + high) / 2


def throttles(c, spec, modules, solved=None):
	# Each throttle grip at rest (in the cockpit photos' solve's frame, solved,
	# as the console faces their levers run in): a cast body from its outlines
	# (hull) in its own frame, its origin on its base (FS, WL, BL inches), x along its
	# length and z up it (each as FS, WL and BL increments), y across, to
	# starboard when x is forward; its stem a round post from the base down
	# to the lever (at [x, y], radius and length, inches); its parts
	# (switch pads, buttons, the TDC's cap) each standing proud of one face
	# (inboard, outboard, forward, aft) at [u, z] on it, u along the face
	# (x on a side, y on an end), round (radius) or a block (size across and
	# up), in its finish. Its lever, where given, swings it fore and aft as
	# joint throttle_<name> through its slot ([across, down] at each end on
	# the face, the slot's middle line); each stop [drive value, [across,
	# down]]: the drive's value there and its legend's place, the lever
	# crossing the slot level with the legend; off [drive value, share of the
	# way from the first stop to the last], level with nothing printed; rest,
	# the drive value the grip stands at (the first stop's where not given).
	# The lever runs up z from its pivot at waterline through the slot where
	# it crosses at rest, the grip square on it, turning in the plane of z and
	# the slot. Its bar, where given (thickness and chord, inches): up from
	# depth below the face through the slot to turn (z in the grip's frame),
	# across under the grip to the bracket's place ([x, y] in the grip's
	# frame), and up there into the grip to reach (z)
	solved = solved or Frame()
	for name, grip in sorted(spec.items()):
		if not isinstance(grip, dict):   # the entry's note and source
			continue
		origin = solved.at(*grip["origin"])
		x, z = solved.direction(*grip["x"]), solved.direction(*grip["z"])
		x = (x - z * x.dot(z)).normalized()
		y = x.cross(z)
		foot = origin + x * (grip["stem"]["at"][0] * INCH) + y * (grip["stem"]["at"][1] * INCH) if grip.get("stem") else origin
		bone = None
		lever = grip.get("lever")
		if lever:
			bone = f"throttle_{name}"
			face = Face(placed(modules[lever["face"]], solved))
			(a0, d0), (a1, d1) = lever["slot"]
			start = face.at(a0, d0)
			line = (face.at(a1, d1) - start).normalized()
			stops = sorted(lever["stops"], key=lambda s: s[0])
			places = {value: (face.at(*where) - start).dot(line) / INCH for value, where in stops}   # inches along the slot
			first, last = places[stops[0][0]], places[stops[-1][0]]
			if "off" in lever:
				places[lever["off"][0]] = first + lever["off"][1] * (last - first)
			rest = places[lever.get("rest", stops[0][0])]
			sense = 1 if last > first else -1
			forward = line * sense   # from the first stop toward the last
			crossing = start + line * (rest * INCH)
			pivot = crossing - z * ((crossing.z - (lever["waterline"] - ORIGIN["waterline"]) * INCH) / z.z)   # on the jet's waterline (the floor's)
			axis = z.cross(forward).normalized()
			keys = [[value, round(swing(pivot, z, axis, face, forward, (u - rest) * sense), 5) + 0.0] for value, u in sorted(places.items())]   # + 0.0: no -0.0 at rest
			c.joint(bone, pivot, "rotate", axis, f"cockpit.{bone}", keys, flown=True)
			arm = lever.get("bar")
			if arm:
				def frame_point(u, v, h):
					return origin + x * (u * INCH) + y * (v * INCH) + z * (h * INCH)
				local = crossing - origin
				cx, cy, cz = local.dot(x) / INCH, local.dot(y) / INCH, local.dot(z) / INCH
				thick, chord, turn = arm["thickness"], arm["chord"], arm["turn"]
				bx, by = arm["bracket"]
				finish = arm.get("finish", grip.get("finish", "black"))
				c.piece("cockpit", bar(frame_point(cx, cy, cz - arm["depth"]), frame_point(cx, cy, turn + thick / 2), thick * INCH, chord * INCH, y), bone, finish=finish)
				run = Vector((bx - cx, by - cy)).normalized() * (thick / 2)   # past each upright by half its thickness, so the corners close
				c.piece("cockpit", bar(frame_point(cx - run.x, cy - run.y, turn), frame_point(bx + run.x, by + run.y, turn), chord * INCH, thick * INCH, x), bone, finish=finish)
				c.piece("cockpit", bar(frame_point(bx, by, turn - thick / 2), frame_point(bx, by, arm["reach"]), thick * INCH, chord * INCH, y), bone, finish=finish)
		c.piece("cockpit", hull(origin, (x, y, z), grip["side"], grip["end"], grip.get("plan"), exponent=grip.get("exponent", 2.5)),
			bone, finish=grip.get("finish", "black"))
		stem = grip.get("stem")
		if stem:
			c.piece("cockpit", cylinder(foot, -z, stem["radius"] * INCH, stem["length"] * INCH), bone, finish=stem.get("finish", grip.get("finish", "black")))
		axes = {"inboard": (x, z, y), "outboard": (-x, z, -y), "forward": (-y, z, x), "aft": (y, z, -x)}
		for part in grip.get("parts", []):
			u, height = part["at"]
			gx, gy = surface(grip["side"], grip["end"], grip.get("exponent", 2.5), u, height, part["face"])
			right, up, normal = axes[part["face"]]
			base = origin + x * (gx * INCH) + y * (gy * INCH) + z * (height * INCH) - normal * (part.get("sunk", 0.05) * INCH)
			depth = (part.get("proud", 0.1) + part.get("sunk", 0.05)) * INCH
			if "radius" in part:
				shape = disc(base, right, up, normal, part["radius"] * INCH, depth)
			else:
				shape = slab(base, right, up, normal, part["size"][0] * INCH, part["size"][1] * INCH, depth)
			switch(c, part.get("name"), base + normal * (part.get("sunk", 0.05) * INCH), right, up, normal, part, bone)
			c.piece("cockpit", shape, (motion_names(part) or [bone])[-1], finish=part.get("finish", grip.get("finish", "black")))


def switch(c, name, hinge, right, up, normal, part, parent):
	# a switch on a grip, riding the grip's bone (parent): pressed in along its
	# face's normal while held (motion "press", travel inches), rocked or slid
	# about its face's right through its positions ("rock", throw degrees each
	# side of the middle, positions listed first-up), or turned as a wheel
	# about it, smooth ("wheel"); its grip its cap's top
	#
	# Compound switches, each joint riding the one before. A turn about
	# normal x d carries the cap (out along normal) toward d, whatever the
	# handedness of the face's right and up. "hat" rocks along each of axes
	# ([name, direction]: "up", "-up", "right" or "-right", the face's own,
	# where the cap goes at drive -1, the other way at 1), springing back to
	# the middle (0); "slew" (a thumb controller) turns smooth, its first axis's
	# 1 toward up and its second's toward right, by throw degrees, and presses
	# in, its axes and press each named; "squeeze" (a trigger, a paddle)
	# swings about a hinge across its top edge, its face going into the grip
	# through its positions by throw degrees, springing back where momentary;
	# "lift" (a finger lift) swings out of the grip about its top edge
	if not name and motion_names(part) == []:
		return
	motion = part.get("motion", "press")
	size = part["radius"] if "radius" in part else max(part["size"]) / 2
	top = hinge + normal * (part.get("proud", 0.1) * INCH)
	height = (part["radius"] * 2 if "radius" in part else part["size"][1]) * INCH
	toward = {"up": up, "-up": -up, "right": right, "-right": -right}
	if motion == "press":
		c.joint(name, hinge, "slide", normal, f"cockpit.{name}", [[0, 0], [1, -part.get("travel", 0.06) * INCH]], parent=parent, momentary=True)
	elif motion == "rock":
		n = part.get("positions", 3)
		throw = math.radians(part.get("throw", 15))
		c.joint(name, hinge, "rotate", right, f"cockpit.{name}", [[k, -throw + 2 * throw * k / (n - 1)] for k in range(n)], parent=parent, positions=n)
	elif motion == "wheel":
		c.joint(name, hinge, "rotate", right, f"cockpit.{name}", [[0, 0], [1, math.radians(part.get("turn", 90))]], parent=parent, smooth=True)
	elif motion == "hat":
		throw = math.radians(part.get("throw", 15))
		previous = parent
		for joint, direction in part["axes"]:
			c.joint(joint, hinge, "rotate", normal.cross(toward[direction]), f"cockpit.{joint}", [[-1, throw], [0, 0], [1, -throw]], parent=previous, momentary=True)
			c.grip(joint, top, size * INCH)
			previous = joint
		return
	elif motion == "slew":
		throw = math.radians(part.get("throw", 12))
		(along, across), press = part["axes"], part["press"]
		c.joint(along, hinge, "rotate", normal.cross(up), f"cockpit.{along}", [[-1, -throw], [1, throw]], parent=parent, smooth=True)
		c.joint(across, hinge, "rotate", normal.cross(right), f"cockpit.{across}", [[-1, -throw], [1, throw]], parent=along, smooth=True)
		c.joint(press, hinge, "slide", normal, f"cockpit.{press}", [[0, 0], [1, -part.get("travel", 0.05) * INCH]], parent=across, momentary=True)
		for joint in (along, across, press):
			c.grip(joint, top, size * INCH)
		return
	elif motion == "squeeze":
		n = part.get("positions", 2)
		throw = math.radians(part.get("throw", 10))
		kind = {"momentary": True} if part.get("momentary", True) else {"positions": n}
		# the face's middle lies down from the hinge: a turn about up x normal carries it toward -normal
		c.joint(name, hinge + up * (height / 2), "rotate", up.cross(normal), f"cockpit.{name}", [[k, throw * k / (n - 1)] for k in range(n)], parent=parent, **kind)
	elif motion == "lift":
		throw = math.radians(part.get("throw", 30))
		c.joint(name, hinge + up * (height / 2), "rotate", up.cross(normal), f"cockpit.{name}", [[0, 0], [1, -throw]], parent=parent, positions=2)
	else:
		raise ValueError(f"{name}: unknown switch motion {motion}")
	c.grip(name, top, size * INCH)


def motion_names(part):
	# the joints a compound grip switch makes (switch()), in the order each rides the last
	if part.get("motion") == "hat":
		return [joint for joint, _ in part["axes"]]
	if part.get("motion") == "slew":
		return [*part["axes"], part["press"]]
	return [part["name"]] if part.get("name") else []


# ---- the pilot (layout.pilot): the figure the exterior carries ----

def two_bone(root, target, upper, lower, pole):
	# where the joint between two bones (lengths upper and lower, metres)
	# reaching from root toward target bends to: on the side of pole, the
	# chain straightened toward target where it cannot reach
	d = target - root
	reach = d.length
	ahead = d.normalized()
	reach = min(reach, (upper + lower) * 0.999)
	along = (upper * upper - lower * lower + reach * reach) / (2 * reach)
	rise = math.sqrt(max(upper * upper - along * along, 0.0))
	side = (pole - ahead * pole.dot(ahead)).normalized()
	return root + ahead * along + side * rise


def rounded(path, radii, corner, steps=6):
	# a limb's path (limb()) with its point `corner` (a joint) replaced by a
	# curve round it: a quadratic from half again the joint's radius before
	# it to as far after it (at most 0.45 of either segment there), its rings
	# the joint's radius, so the tube bends round the joint instead of two
	# tubes crossing in it. Returns (path, radii)
	before, joint, after = path[corner - 1], path[corner], path[corner + 1]
	reach = min(1.5 * radii[corner] * INCH, 0.45 * (joint - before).length, 0.45 * (after - joint).length)
	a = joint + (before - joint).normalized() * reach
	b = joint + (after - joint).normalized() * reach
	curve = [a * (1 - t) ** 2 + joint * (2 * (1 - t) * t) + b * t ** 2 for t in (k / steps for k in range(steps + 1))]
	return path[:corner] + curve + path[corner + 1:], radii[:corner] + [radii[corner]] * (steps + 1) + radii[corner + 1:]


def limb(points, radii, sides=14):
	# a tapering round body through points, each ring square to the path
	# there, its radius (inches) at each point; capped with a ring shrunk to
	# a third at either end so the ends read rounded
	path = list(points)
	tangents = [(path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized() for i in range(len(path))]
	normal = tangents[0].orthogonal().normalized()
	rings = []
	ends = [(path[0] - tangents[0] * (radii[0] * 0.55 * INCH), radii[0] * 0.55), *zip(path, radii), (path[-1] + tangents[-1] * (radii[-1] * 0.55 * INCH), radii[-1] * 0.55)]
	frames = [tangents[0], *tangents, tangents[-1]]
	for (p, r), t in zip(ends, frames):
		normal = (normal - t * normal.dot(t)).normalized()
		binormal = t.cross(normal)
		rings.append([p + normal * (r * INCH * math.cos(2 * math.pi * k / sides)) + binormal * (r * INCH * math.sin(2 * math.pi * k / sides)) for k in range(sides)])
	return loft(rings)


def shell(centre, axes, top, bottom, sides=24, levels=10):
	# a closed ellipsoidal shell's cap: semi-axes (fore-aft, across, up) in
	# inches about centre, from its top down to the latitude `bottom(turn)`
	# gives at each turn about the vertical (radians from straight forward,
	# its sine to port), closed by a ring a quarter inch inside at its rim
	a, b, h = axes
	rings = []
	for level in range(levels + 1):
		f = level / levels
		ring = []
		for k in range(sides):
			turn = 2 * math.pi * k / sides
			low = bottom(turn)
			phi = top - (top - low) * f
			x, y, z = -a * math.cos(phi) * math.cos(turn), b * math.cos(phi) * math.sin(turn), h * math.sin(phi)
			ring.append(centre + Vector((x * -1, y, z)) * INCH)
		rings.append(ring)
	inner = [centre + (q - centre) * 0.94 for q in rings[-1]]
	outer = rings
	vertices = [p for ring in outer for p in ring] + inner
	n = sides
	faces = []
	for i in range(len(outer) - 1):
		faces += [(i * n + k, (i + 1) * n + k, (i + 1) * n + (k + 1) % n, i * n + (k + 1) % n) for k in range(n)]
	rim, inside = (len(outer) - 1) * n, len(outer) * n
	faces += [(rim + k, inside + k, inside + (k + 1) % n, rim + (k + 1) % n) for k in range(n)]
	faces.append(tuple(range(n - 1, -1, -1)))   # the top's pole closed (its ring at the top latitude)
	faces.append(tuple(inside + k for k in range(n)))
	return vertices, faces


def girth(rows, h):
	# the trunk's breadth and depth h inches up the back, between its rows
	# [(height, breadth, depth)] (figure())
	if h <= rows[0][0]:
		return rows[0][1], rows[0][2]
	for (h0, w0, d0), (h1, w1, d1) in zip(rows, rows[1:]):
		if h <= h1:
			f = (h - h0) / (h1 - h0)
			return w0 + (w1 - w0) * f, d0 + (d1 - d0) * f
	return rows[-1][1], rows[-1][2]


def figure(c, spec):
	# The pilot (layout.pilot; the plan's decision 9): a mannequin of ANSUR
	# II's median male, seated in the seat as the cockpit lays it out
	# (layout.panel seat) and posed on the stick, the throttles and the
	# pedals at rest, his head where the exterior's photos see the helmet, in flight suit,
	# torso harness, helmet with its visor down and oxygen mask and hose.
	# Returns [(vertices, faces, finish)] in the cockpit's frame
	body = {k: v / 25.4 for k, v in spec["body"].items()}   # mm to inches
	gear = spec["gear"]
	seat = FACTS["layout"]["panel"]["seat"]
	panel = FACTS["layout"]["panel"]
	pieces = []
	add = lambda shape, finish: pieces.append((*shape, finish))
	# the seat's back pad's face (its foot to its head) and the cushion's top
	(f0, w0), (f1, w1) = seat["back"]["foot"], seat["back"]["head"]
	(c0, v0), (c1, v1) = seat["cushion"]["front"], seat["cushion"]["back"]
	# where they meet, the seat reference point (FS, WL)
	slope = (v1 - v0) / (c1 - c0)
	lean = (f1 - f0) / (w1 - w0)
	wl = (v0 + slope * (f0 - lean * w0 - c0)) / (1 - slope * lean)
	srp = (f0 + lean * (wl - w0), wl)
	up = Vector((-(f1 - f0), 0, w1 - w0)).normalized()            # along the back pad, up (Blender: x forward, z up)
	forward = Vector((-up.z, 0, up.x))                             # square to it, toward the pilot's front
	if forward.x < 0:
		forward = -forward
	base = at(srp[0], srp[1], 0)

	def torso(height, ahead, side=0.0):
		# a point on the torso: height inches up the back pad from the seat
		# reference point, ahead of the pad's face, side to starboard
		return base + up * (height * INCH) + forward * (ahead * INCH) - PORT * (side * INCH)

	# heights up the back, as ANSUR II measures them sitting (or standing,
	# less the legs' share: stature less sitting height)
	legs = body["stature"] - body["sittingheight"]
	shoulder_h = body["acromialheight"] - legs - 1.0
	neck_h = body["cervicaleheight"] - legs
	chest_h = body["chestheight"] - legs
	waist_h = body["waistheightomphalion"] - legs
	vest = gear["vest"]
	suit = gear["suit"]
	# the trunk, ring by ring up the back, each its breadth and depth (plus
	# the suit, and over the chest the survival vest)
	rows = [(0.5, body["hipbreadthsitting"] - 1.0, body["buttockdepth"] - 1.0),
		(3.5, body["hipbreadthsitting"], body["buttockdepth"]),
		(waist_h, body["waistbreadth"] + 2 * suit, body["waistdepth"] + 2 * suit),
		(chest_h, body["chestbreadth"] + 2 * vest, body["chestdepth"] + 2 * vest)]
	# over the shoulders to the neck: the half breadth a cubic from the
	# widest row, rising straight up its side to just under the acromions
	# and rounding over them, to the neck's, which it meets along the
	# trapezius (the line from the neck to the acromion, the bone's half
	# breadth over the suit at the shoulders' height); a straight taper to
	# 0.72 of the breadth just under the acromions cut them off 2.7 in inside
	# the bone, in square pads. The depth as before: straight from the
	# widest row to 0.75 of the chest's just under the acromions and on to
	# the neck's
	low, high = shoulder_h - 1.5, neck_h
	neck = body["neckcircumferencebase"] / math.pi + 2 * suit
	acromion = (body["biacromialbreadth"] / 2 + suit, shoulder_h)
	edge = [((body["biacromialbreadth"] + 2 * vest) / 2, low), ((body["biacromialbreadth"] + 2 * vest) / 2, shoulder_h + 0.6),
		(neck / 2 + (acromion[0] - neck / 2) / 3, high + (acromion[1] - high) / 3), (neck / 2, high)]
	knots = [(low, body["chestdepth"] + vest), (shoulder_h + 0.6, body["chestdepth"] * 0.75), (high, neck)]
	def depth(h):
		for (h0, d0), (h1, d1) in zip(knots, knots[1:]):
			if h <= h1:
				return d0 + (d1 - d0) * (h - h0) / (h1 - h0)
		return knots[-1][1]
	for k in range(9):
		t = k / 8
		weights = ((1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3)
		half = sum(w * q[0] for w, q in zip(weights, edge))
		h = sum(w * q[1] for w, q in zip(weights, edge))
		rows.append((h, 2 * half, depth(h)))

	def draped(path, radius):
		# a path lifted off the trunk wherever it runs inside it or within
		# `radius` (inches) of its surface: each point to the nearest of the
		# trunk's surface and `radius` out along its normal there (out from
		# the trunk's middle on the level, the shoulders' top lay over a point
		# under it and the bar stayed sunk in them). The harness's and the
		# hose's routes are estimates, and the trunk's shape moves under them
		vs, fs, _ = pieces[parts["trunk"]]
		tree = BVHTree.FromPolygons(vs, fs)
		middle = torso(chest_h, (body["chestdepth"] + 2 * vest) / 2)
		q, n = tree.find_nearest(middle)[:2]
		outward = -1 if (middle - q).dot(n) > 0 else 1   # the loft's winding, from a point inside it
		out_ = []
		for p in path:
			for _ in range(4):
				q, n = tree.find_nearest(p)[:2]
				n = n * outward
				if (p - q).dot(n) >= radius * INCH * 0.999:
					break
				p = q + n * (radius * INCH)
			out_.append(p)
		return out_

	trunk = [ellipse(torso(h, d / 2), up, w / 2, d / 2, 24) for h, w, d in rows]
	parts = {"trunk": len(pieces)}   # the pieces the suit's seams lie on, by lines()'s names
	add(loft(trunk), "suit")
	# the head, upright, where the exterior's photos see the helmet
	# (layout.cockpit helmet): the shell's back on its back and its top on
	# its top, the skull's middle 0.2 in ahead of and 0.3 in under the
	# shell's (below); the eyes 3.2 in ahead of the skull's middle and 0.1 in
	# over it; the neck from the trunk's top to under the skull. Seated in
	# the built seat, his crown stands lower than ANSUR II's median sitting
	# height would put it: pilots sit lower than an upright subject, and the
	# photos' helmet sits on shoulders at the built height
	# (its height from the crown to the chin: the crown above the ear
	# canal, and the chin as far below it, less the mask's hidden share)
	half = Vector((body["headlength"] / 2, body["headbreadth"] / 2, (body["tragiontopofhead"] + gear["chin"]) / 2))
	h = gear["helmet"]
	seen = FACTS["layout"]["cockpit"]["helmet"]
	head_centre = at(seen["back"] - (half.x + h["shell"]) - 0.2, seen["top"] - (half.z + h["shell"]) - 0.3, 0)
	e = head_centre + Vector((3.2, 0, 0.1)) * INCH
	vs, fs = spheroid(head_centre, UP, 1.0 * INCH, 2.0 * INCH, 16, 10)
	vs = [head_centre + Vector(((q - head_centre).x * half.x, (q - head_centre).y * half.y, (q - head_centre).z * half.z)) for q in vs]
	add((vs, fs), "skin")
	neck_top = head_centre + Vector((-1.0, 0, -half.z * 0.75)) * INCH
	neck_base = torso(neck_h - 0.5, 2.6)
	radius = body["neckcircumference"] / (2 * math.pi) + suit
	add(limb([neck_base, neck_base.lerp(neck_top, 0.5), neck_top], [radius + 0.4, radius, radius]), "suit")
	# the helmet: a shell over the skull, its rim low at the back and over the
	# ears, up over the face's opening; the visor's housing across its brow
	axes = (half.x + h["shell"], half.y + h["shell"], half.z + h["shell"])
	centre = head_centre + Vector((-0.2, 0, 0.3)) * INCH

	def rim(turn):
		# the rim's latitude about the head, radians: from the brow (turn 0) to the nape (pi)
		front, back = math.radians(h["brow"]), math.radians(h["nape"])
		return front + (back - front) * (1 - math.cos(turn)) / 2

	add(shell(centre, axes, math.radians(89), rim), "helmet")
	# the visor, down: a band of the shell's shape just outside it over the face
	visor = gear["visor"]
	def visor_rim(turn):
		return math.radians(visor["bottom"])
	band = []
	sides, levels = 17, 6
	for level in range(levels + 1):
		phi = math.radians(visor["top"]) + (math.radians(visor["bottom"]) - math.radians(visor["top"])) * level / levels
		ring = []
		for k in range(sides):
			turn = math.radians(-visor["width"] + 2 * visor["width"] * k / (sides - 1))
			x = (axes[0] + visor["standoff"]) * math.cos(phi) * math.cos(turn)
			y = (axes[1] + visor["standoff"]) * math.cos(phi) * math.sin(turn)
			z = (axes[2] + visor["standoff"]) * math.sin(phi)
			ring.append(centre + Vector((x, y, z)) * INCH)
		band.append(ring)
	thickness = visor["thickness"] * INCH
	vertices = [p for ring in band for p in ring]
	vertices += [centre + (p - centre) * (1 - thickness / max((p - centre).length, 1e-6)) for p in vertices]
	m = len(vertices) // 2
	faces = []
	for i in range(levels):
		for k in range(sides - 1):
			a_, b_, c_, d_ = i * sides + k, i * sides + k + 1, (i + 1) * sides + k + 1, (i + 1) * sides + k
			faces.append((a_, b_, c_, d_))
			faces.append((m + d_, m + c_, m + b_, m + a_))
	for i in range(levels):   # the band's ends
		for k in (0, sides - 1):
			a_, d_ = i * sides + k, (i + 1) * sides + k
			faces.append((a_, d_, m + d_, m + a_) if k == 0 else (a_, m + a_, m + d_, d_))
	for k in range(sides - 1):   # its top and bottom edges
		a_, b_ = k, k + 1
		faces.append((a_, m + a_, m + b_, b_))
		a_, b_ = levels * sides + k, levels * sides + k + 1
		faces.append((a_, b_, m + b_, m + a_))
	add((vertices, faces), "visor")
	housing = centre + Vector((axes[0] * math.cos(math.radians(visor["top"] + 6)), 0, axes[2] * math.sin(math.radians(visor["top"] + 6)))) * INCH
	add(limb([housing - PORT * (h["housing"][0] / 2 * INCH), housing + PORT * (h["housing"][0] / 2 * INCH)], [h["housing"][1], h["housing"][1]], 10), "helmet")
	# the oxygen mask over the nose and mouth, its hose from its chin down
	# the chest to the connector on the left and on to the seat's left side
	mask = gear["mask"]
	front = e + Vector((mask["ahead"], 0, -mask["below"])) * INCH
	add(spheroid(front, FORWARD, mask["radius"] * INCH, mask["depth"] * INCH, 14, 7), "black")
	hose = gear["hose"]
	chin = front + Vector((0.2, 0, -mask["radius"] * 0.8)) * INCH
	route = [chin] + draped([torso(*p) for p in hose["path"]], hose["radius"])
	harness = [(route[1:], hose["radius"])]   # the routes draped on the trunk, each with its bar's radius (inches)
	add(swept(route, hose["radius"] * INCH, 10), "webbing")
	# the arms: shoulder to elbow to the grip, the elbows bent out and down
	shoulder_half = body["biacromialbreadth"] / 2 - 1.0
	stick_spec, solved = panel["stick"], Frame(panel.get("registration"))   # the stick in the cockpit photos' solve's frame
	stick_grip = solved.at(*stick_spec["neck"]).lerp(solved.at(*stick_spec["top"]), 0.42)
	throttle = rested(c, ("throttle_left", "throttle_right"))
	tops = sorted(throttle, key=lambda q: -q.z)[: max(1, len(throttle) // 8)]
	throttle_grip = sum(tops, Vector()) / len(tops)
	upper_arm, forearm = body["shoulderelbowlength"] * INCH, body["forearmcenterofgriplength"] * INCH
	arms = []   # each arm's shoulder, elbow and wrist with its radii there, and its bent line and radii (rounded())
	for side, grip in ((1, stick_grip), (-1, throttle_grip)):
		s = torso(shoulder_h, gear["shoulder"], side * shoulder_half)
		elbow = two_bone(s, grip, upper_arm, forearm, Vector((-0.2, 0, -1.0)) - PORT * (side * 0.35))   # the elbows low by the hips, a little out
		wrist = elbow + (grip - elbow) * (1 - 3.0 / (forearm / INCH))
		# the arm one tube from the shoulder to the wrist, bent round the
		# elbow (two tubes meeting there crossed in a jagged crease the
		# occlusion bake drew dark)
		parts[("arm", len(arms))] = len(pieces)
		bicep = body["bicepscircumferenceflexed"] / (2 * math.pi) + suit
		centre, radii = rounded([s, s.lerp(elbow, 0.5), elbow, elbow.lerp(wrist, 0.45), wrist], [bicep + 0.2, bicep, 1.8 + suit, body["forearmcircumferenceflexed"] / (2 * math.pi) + suit, body["wristcircumference"] / (2 * math.pi) + suit], 2)
		add(limb(centre, radii), "suit")
		arms.append((s, elbow, wrist, bicep, body["forearmcircumferenceflexed"] / (2 * math.pi) + suit, body["wristcircumference"] / (2 * math.pi) + suit, centre, radii))
		# the gloved hand closed round the grip: a rounded block along the
		# forearm's line, as long as the palm and fingers wrapped
		along = (grip - wrist).normalized()
		hand = [wrist, grip, grip + along * (1.6 * INCH)]
		add(limb(hand, [body["wristcircumference"] / (2 * math.pi) + 0.25, body["handbreadth"] / 2 + 0.1, body["handbreadth"] / 2 - 0.3], 12), "suit")
	# the legs: hips to knees to the ankles over the pedals' plates
	pedals = panel["pedals"]
	thigh = (body["buttockkneelength"] - body["buttockdepth"] * 0.55) * INCH
	shin = (body["tibialheight"] - body["lateralmalleolusheight"]) * INCH
	for side in (-1, 1):
		hip = torso(3.5, 5.2, side * gear["hips"])
		ball = at(pedals["plate"][0], pedals["plate"][1], side * pedals["plate"][2])
		ankle = ball + Vector((-gear["ankle"][0], 0, gear["ankle"][1])) * INCH
		knee = two_bone(hip, ankle, thigh, shin, Vector((0, 0, 1)) - PORT * (side * 0.15))
		# the leg likewise one tube from the hip to the ankle, bent round the knee
		add(limb(*rounded([hip, hip.lerp(knee, 0.5), knee, knee.lerp(ankle, 0.4), ankle], [body["thighcircumference"] / (2 * math.pi) + suit, (body["thighcircumference"] + body["lowerthighcircumference"]) / (4 * math.pi) + suit, body["lowerthighcircumference"] / (2 * math.pi) + suit, body["calfcircumference"] / (2 * math.pi) + suit, body["anklecircumference"] / (2 * math.pi) + suit], 2)), "suit")
		# the boot, heel to toe along the pedal's face
		heel = ankle + Vector((-1.9, 0, -gear["ankle"][1] * 0.8)) * INCH
		toe = ball + Vector((body["footlength"] - body["balloffootlength"] + 0.5, 0, 0.6)) * INCH
		add(limb([heel, ball, toe], [1.9, body["footbreadthhorizontal"] / 2 + 0.25, 1.3], 12), "black")
		add(limb([ankle + Vector((0, 0, 3.0)) * INCH, heel], [body["anklecircumference"] / (2 * math.pi) + 0.45, 1.9], 12), "black")
	# the torso harness: a strap over each shoulder down the chest to the
	# hips, standing on the vest
	strap = gear["strap"]
	for side in (-1, 1):
		path = draped([torso(*q[:2], side * q[2]) for q in strap["path"]], strap["width"] / 2)
		harness.append((path, strap["width"] / 2))
		add(swept(path, strap["width"] / 2 * INCH, 6), "webbing")
	seams = laid(lines(gear["seams"], rows, torso, (waist_h, neck_h, shoulder_h), arms), {name: pieces[k] for name, k in parts.items()})
	return pieces, {"seat reference": srp, "eye": e, "stick": stick_grip, "throttle": throttle_grip, "seams": seams,
		"trunk": parts["trunk"], "rows": rows, "acromion": acromion, "harness": harness, "hips": torso(3.5, 5.2)}


def laid(lines, parts):
	# lines() moved onto the surfaces of the pieces they name (`parts`, by
	# lines()'s names: the trunk and each arm), each
	# point to the nearest of its own piece: laid on the nearest of the whole
	# figure, a line hopped wherever another piece lay nearer, onto the hose
	# and the harness down the chest, onto the trunk where an arm meets it,
	# onto the forearm in the elbow's crook, and painted in dashes. Where its
	# piece is buried in another the line is buried with it, unseen.
	# [(kind, points)]
	trees = {name: BVHTree.FromPolygons(vs, fs) for name, (vs, fs, _) in parts.items()}
	return [(kind, [trees[part].find_nearest(p)[0] for p in points]) for kind, points, part in lines]


def lines(spec, rows, torso, heights, arms, step=0.25):
	# The flight suit's and survival vest's seams, zips, pouches and folds
	# (layout.pilot gear seams) as lines over the figure: [(kind, points,
	# part)], kind "seam", "zip" or "fold", part the piece it lies on ("trunk",
	# or ("arm", k) for arm k), each line's points about `step` inches
	# apart, on or near the trunk's and limbs' surfaces as figure() builds
	# them (laid() lays them on the suit before build.py paints them).
	# rows: the trunk's (height, breadth, depth) up the back; torso(height,
	# ahead, side) a point by the back pad; heights the waist's, the neck's
	# and the shoulders'
	waist, neck, shoulder = heights
	out = []

	def around(h, turn):
		# a point on the trunk h inches up the back, turn degrees round from
		# straight ahead (+ to starboard)
		w, d = girth(rows, h)
		t = math.radians(turn)
		return torso(h, d / 2 + d / 2 * math.cos(t), w / 2 * math.sin(t))

	def path(points):
		# the points with more between them, none further than step apart
		out_ = [points[0]]
		for a, b in zip(points, points[1:]):
			n = max(1, math.ceil((b - a).length / (step * INCH)))
			out_ += [a.lerp(b, k / n) for k in range(1, n + 1)]
		return out_

	def arc(h, a, b):
		# round the trunk at height h from turn a to turn b
		n = max(2, int(abs(b - a) / 4) + 1)
		return path([around(h, a + (b - a) * k / (n - 1)) for k in range(n)])

	def down(turn, top, bottom):
		# down the trunk at a turn from height top to bottom, on its surface
		# (a straight line between the ends cuts inside the chest's bulge,
		# up to 4 in under the vest's front)
		n = max(2, math.ceil(abs(top - bottom) / (step / 2)) + 1)
		return path([around(top + (bottom - top) * k / (n - 1), turn) for k in range(n)])

	def ring(centre, axis, radius):
		# round a limb: a ring square to its axis about centre, radius inches
		axis = axis.normalized()
		first = axis.orthogonal().normalized()
		second = axis.cross(first)
		turns = [math.radians(-180 + 10 * k) for k in range(37)]
		return path([centre + (first * math.cos(t) + second * math.sin(t)) * (radius * INCH) for t in turns])

	# the vest: its hem round the front, its zip up the middle, its pouches
	hem, sweep = spec["hem"]
	out.append(("seam", arc(waist + hem, -sweep, sweep), "trunk"))
	out.append(("zip", down(0, neck - spec["zip"], waist + hem), "trunk"))
	for above, turn, width, height in spec["pouches"]:
		h = waist + above
		w, d = girth(rows, h)
		spread = math.degrees(width / 2 / ((w + d) / 4))
		out.append(("seam", arc(h - height / 2, turn - spread, turn + spread), "trunk"))
		out.append(("seam", arc(h + height / 2, turn - spread, turn + spread), "trunk"))
		out.append(("seam", down(turn - spread, h + height / 2, h - height / 2), "trunk"))
		out.append(("seam", down(turn + spread, h + height / 2, h - height / 2), "trunk"))
	# the suit's collar, and the seams over the shoulders down to the arms
	out.append(("seam", arc(neck - spec["collar"], -180, 180), "trunk"))
	for side in (-1, 1):
		turn = side * spec["shoulder"]
		out.append(("seam", down(turn, neck - spec["collar"], shoulder - 1.5), "trunk"))
	# the sleeves: round each arm at its armhole and cuff, and a seam along
	# its underside between, each on its arm (no folds at the elbows or
	# knees: the crooks' occlusion shades them)
	for arm, (s, elbow, wrist, upper, fore, cuff, centre, radii) in enumerate(arms):
		start, end = s.lerp(elbow, spec["armhole"]), elbow.lerp(wrist, spec["cuff"])
		out.append(("seam", ring(start, elbow - s, upper), ("arm", arm)))
		out.append(("seam", ring(end, wrist - elbow, cuff), ("arm", arm)))
		# the underside seam from the armhole to the cuff along the arm's own
		# line, bent round the elbow as the tube is (rounded())
		reach = [0.0]
		for a, b in zip(centre, centre[1:]):
			reach.append(reach[-1] + (b - a).length)
		first, last = (start - s).length, reach[-1] - (wrist - end).length
		line = [(start, upper)] + [(c, r) for c, r, d in zip(centre, radii, reach) if first < d < last] + [(end, cuff)]
		points = []
		for k, (c, r) in enumerate(line):
			axis = (line[min(k + 1, len(line) - 1)][0] - line[max(k - 1, 0)][0]).normalized()
			under = -UP - axis * (-UP).dot(axis)
			points.append(c + under.normalized() * (r * INCH))
		out.append(("seam", path(points), ("arm", arm)))
	# folds across the waist's front
	count, spacing, sweep = spec["folds"]
	for k in range(count):
		out.append(("fold", arc(waist + (k - (count - 1) / 2) * spacing, -sweep, sweep), "trunk"))
	return out


def rested(c, bones):
	# every point of the pieces riding these bones, where their controls rest
	rests = {}
	for j in c.joints.values():
		if "rest" in j:
			rests.setdefault(j["drive"], j["rest"])
	points = []
	for entries in c.pieces.values():
		for vertices, faces, bone, finish in entries:
			if bone in bones:
				move = posed(c, bone, lambda d: rests.get(d, 0))
				points += [move @ Vector(v) for v in vertices]
	return points


def assembled(layout, parts=False, lay=True):
	# A cockpit of layout's panel (layout.panel when None), its pieces laid
	# but no Blender object made yet; lay False leaves it empty (the prototype)
	layout = FACTS["layout"]["panel"] if layout is None else layout
	FINISHES.update(FACTS["layout"]["panel"]["finishes"]["colours"])
	FINISHES.update((layout.get("finishes") or {}).get("colours", {}))
	c = Cockpit(parts)
	if lay:
		panel(c, layout)
	return c


def posed(c, joint, value):
	# Where a joint at its drive's value takes a point at rest: its parents'
	# moves after its own, each read off its keys as the engine reads them
	# (linear, held at the ends); a shown part hidden at the value takes None
	def read(keys, x):
		if x <= keys[0][0]:
			return keys[0][1]
		for (x0, y0), (x1, y1) in zip(keys, keys[1:]):
			if x <= x1:
				return y0 + (y1 - y0) * (x - x0) / ((x1 - x0) or 1)
		return keys[-1][1]
	matrix = Matrix.Identity(4)
	while joint != "fixed":
		j = c.joints[joint]
		e = j["axis"]
		axis = Vector((e[0], -e[2], e[1]))   # the engine's frame back to Blender's
		y = read(j["keys"], value(j["drive"]))
		hinge = c.hinges[joint]
		if j["motion"] == "rotate":
			own = Matrix.Translation(hinge) @ Matrix.Rotation(y, 4, axis) @ Matrix.Translation(-hinge)
		elif j["motion"] == "slide":
			own = Matrix.Translation(axis * y)
		elif j["motion"] == "show":
			if y < 0.5:
				return None
			own = Matrix.Identity(4)
		else:
			raise ValueError(f"{joint}: no motion {j['motion']}")
		matrix = own @ matrix
		joint = j["parent"]
	return matrix


def simple(c, smallest):
	# The simple cockpit the exterior carries (the plan's step 6): every
	# piece frozen where its controls rest (each drive at the rest its
	# joints carry, else 0), the pieces whose largest extent is under
	# smallest (inches) dropped, merged into one mesh per material, each face
	# with its finish. Pieces riding the canopy go apart (`canopy`), for the
	# exterior's canopy to carry. Returns {group: {material: (vertices,
	# faces, finishes)}}, group "fixed" or "canopy"
	rests = {}
	for j in c.joints.values():
		if "rest" in j:
			rests.setdefault(j["drive"], j["rest"])
	carried = set()
	for name in c.joints:
		n = name
		while n != "fixed":
			if n == "canopy_slide":
				carried.add(name)
			n = c.joints[n]["parent"]
	moves = {}
	out = {}
	for material, entries in sorted(c.pieces.items()):
		for vertices, faces, bone, finish in entries:
			if bone not in moves:
				moves[bone] = Matrix.Identity(4) if bone == "fixed" else posed(c, bone, lambda d: rests.get(d, 0))
			move = moves[bone]
			if move is None:
				continue
			lo = [min(v[i] for v in vertices) for i in range(3)]
			hi = [max(v[i] for v in vertices) for i in range(3)]
			if max(h - l for h, l in zip(hi, lo)) < smallest * INCH:
				continue
			group = out.setdefault("canopy" if bone in carried else "fixed", {})
			vs, fs, finishes = group.setdefault(material, ([], [], []))
			base = len(vs)
			vs += [move @ Vector(v) for v in vertices]
			fs += [tuple(base + i for i in f) for f in faces]
			finishes += [finish] * len(faces)
	return out


# ---- the panels' paint (#347): an atlas of their own ----
#
# Flat swatches read as plastic: the panels' mesh (material `cockpit`) wears
# an atlas painted from what Cycles bakes on it (layout.panel paint), as the
# exterior's skin and the pilot do. Each face gets a place of its own in the
# atlas, those the eye sees from the seat (eyes()) at full size and the rest
# at `hidden` of it across; the bakes give each texel its finish, place and
# facing, its ambient occlusion out to `reach`, its cavity (the occlusion out
# to `cavity`) and how near it lies to an edge (`bevel`); painted() lays each
# finish's colour over them in linear light: its grain and mottle, the
# cushions' weave, dust in the hollows and wear on the convex edges; the
# occlusion goes into the surface map, for the engine to shade the sky's light
# by (model.ts sky), never into the paint. --draft keeps the swatches.


def eyes():
	# Where the eye may stand: the design eye (layout.eye) raised and lowered
	# through the seat's travel, leaned to either side and forward (layout.panel
	# paint head, inches)
	head = FACTS["layout"]["panel"]["paint"]["head"]
	eye = FACTS["layout"]["eye"]
	out = []
	for up in (-head["travel"], 0.0, head["travel"]):
		for side in (-head["side"], 0.0, head["side"]):
			out.append(at(eye["station"], eye["waterline"] + up, side))
	out.append(at(eye["station"] - head["ahead"], eye["waterline"], 0.0))
	return out


def seen(o, points, others=()):
	# Which of a mesh's faces the eye sees from any of points: a sight line from
	# one to the face's middle, or to one of its corners drawn a tenth of the way
	# in, that meets its front and meets it first, the others' faces (meshes in
	# the same frame: the panels' other regions) standing in the way as its own
	mesh = o.data
	vertices = [v.co.copy() for v in mesh.vertices]
	faces = [tuple(p.vertices) for p in mesh.polygons]
	for x in others:
		base = len(vertices)
		vertices += [v.co.copy() for v in x.data.vertices]
		faces += [tuple(base + i for i in p.vertices) for p in x.data.polygons]
	tree = BVHTree.FromPolygons(vertices, faces, epsilon=0.0)
	out = []
	for p in mesh.polygons:
		middle, normal = p.center.copy(), p.normal.copy()
		samples = [middle] + [mesh.vertices[i].co.lerp(middle, 0.1) for i in p.vertices]
		found = False
		for e in points:
			for s in samples:
				d = s - e
				length = d.length
				if length < 1e-6 or d.dot(normal) >= 0:
					continue
				_, _, index, distance = tree.ray_cast(e, d / length, length + 1e-4)
				if index == p.index or index is None or distance >= length - 1e-4:
					found = True
					break
			if found:
				break
		out.append(found)
	return out


def islands(mesh, layer):
	# Each face's island on a UV layer: faces joined across an edge whose two
	# corners both lay at the same places in each
	import bmesh
	b = bmesh.new()
	b.from_mesh(mesh)
	uv = b.loops.layers.uv[layer]
	parent = list(range(len(b.faces)))

	def find(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i
	for edge in b.edges:
		if len(edge.link_loops) != 2:
			continue
		a, c = edge.link_loops
		pairs = {a.vert.index: a[uv].uv.copy(), a.link_loop_next.vert.index: a.link_loop_next[uv].uv.copy()}
		other = {c.vert.index: c[uv].uv.copy(), c.link_loop_next.vert.index: c.link_loop_next[uv].uv.copy()}
		if pairs.keys() == other.keys() and all((pairs[k] - other[k]).length < 1e-7 for k in pairs):
			parent[find(a.face.index)] = find(c.face.index)
	out = [find(i) for i in range(len(b.faces))]
	b.free()
	return out


def unwrapped(o, sees, spec):
	# The mesh's UVs: Blender's smart projection, its islands cut where faces
	# turn more than 60 degrees; each island scaled about its middle to
	# `hidden` of its size where the eye sees none of its faces, and to `near`
	# over its distance from the design eye (its faces' middle, by area; held
	# at `near` and `far`), so the screen gets about as many texels a pixel
	# near as far; packed into the square with `margin` texels between islands,
	# by their outlines (the small ones nesting inside the canopy bow's arcs,
	# whose boxes are mostly empty), each kept square to the texels
	bpy.ops.object.select_all(action="DESELECT")
	o.select_set(True)
	bpy.context.view_layer.objects.active = o
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, scale_to_bounds=False)
	bpy.ops.object.mode_set(mode="OBJECT")
	mesh = o.data
	layer = mesh.uv_layers.active
	owner = islands(mesh, layer.name)
	shown = {}
	for p, s in zip(mesh.polygons, sees):
		shown[owner[p.index]] = shown.get(owner[p.index], False) or s
	corners, middles = {}, {}
	for p in mesh.polygons:
		corners.setdefault(owner[p.index], []).extend(p.loop_indices)
		total, area = middles.get(owner[p.index], (Vector(), 0.0))
		middles[owner[p.index]] = (total + p.center * p.area, area + p.area)
	eye = at(FACTS["layout"]["eye"]["station"], FACTS["layout"]["eye"]["waterline"], 0.0)
	near, far = spec["distance"]["near"], spec["distance"]["far"]
	for island, loops in corners.items():
		total, area = middles[island]
		middle = total / area if area > 0 else mesh.polygons[owner.index(island)].center
		scale = near / min(max((middle - eye).length / INCH, near), far)
		if not shown[island]:
			scale *= spec["hidden"]
		points = [layer.data[i].uv.copy() for i in loops]
		middle = sum(points, Vector((0.0, 0.0))) / len(points)
		for i, q in zip(loops, points):
			layer.data[i].uv = middle + (q - middle) * scale
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", scale=True, margin_method="FRACTION", margin=spec["margin"] / spec["atlas"], shape_method="CONCAVE")
	bpy.ops.object.mode_set(mode="OBJECT")
	return sum(shown.values()), len(shown)


def texels(image):
	# An image's pixels as Blender keeps them (rows from its bottom, RGBA)
	import numpy as np
	out = np.empty(len(image.pixels), np.float32)
	image.pixels.foreach_get(out)
	return out.reshape(image.size[1], image.size[0], 4)


def banded(objects, targets, size, margin, run, rows=1024, data=True):
	# What `run()` bakes into `targets` (texture nodes) on the objects' UVs,
	# an image `size` texels a side, as texels() gives it, baked `rows` rows
	# at a time: Cycles holds about 190 bytes a texel while it bakes, whatever
	# its tiles, 3.2 GB for a 4096 atlas at once. Each band's image takes
	# `margin` rows more either side, the objects' UVs shifted onto it, so the
	# bake's EXTEND margin (`margin` texels, each pass reading only a texel's
	# neighbours) fills the band's own rows as the whole atlas's would. With
	# `data` the bands hold the values as baked (float, Non-Color); without,
	# 8 bits in a new image's own colour space, as Blender keeps a colour bake
	import numpy as np
	layers = [o.data.uv_layers.active.data for o in objects]
	kept = []
	for layer in layers:
		uv = np.empty(len(layer) * 2, np.float32)
		layer.foreach_get("uv", uv)
		kept.append(uv)
	out = np.empty((size, size, 4), np.float32)
	try:
		for start in range(0, size, rows):
			stop = min(start + rows, size)
			low, high = max(0, start - margin), min(size, stop + margin)
			for o, layer, uv in zip(objects, layers, kept):
				shifted = uv.copy()
				shifted[1::2] = (uv[1::2] * size - low) / (high - low)
				layer.foreach_set("uv", shifted)
				o.data.update()
			image = bpy.data.images.new("band", size, high - low, alpha=False, float_buffer=data)
			if data:
				image.colorspace_settings.name = "Non-Color"
			for target in targets:
				target.image = image
			try:
				run()
				out[start:stop] = texels(image)[start - low:stop - low]
			finally:
				for target in targets:
					target.image = None
				bpy.data.images.remove(image)
	finally:
		for o, layer, uv in zip(objects, layers, kept):
			layer.foreach_set("uv", uv)
			o.data.update()
	return out


def maps(material, spec, target, run, objects):
	# What Cycles bakes on a cockpit's UVs (the objects', a band of rows at a
	# time: banded()) into `target` (`material`'s texture node), `run(kind)`
	# baking the meshes it bakes (selected, active) as that kind: each
	# texel's finish (its index in the finishes' order, from 1: the
	# face attribute `finish`), place and facing, its occlusion out to `reach`
	# and out to `cavity`, and its bevel: the normal of the faces rounded
	# `bevel` over every edge, in the face's tangent space (Blender's
	# encoding, 0.5 + half each component), which the normal map carries and
	# whose turn from the face measures how near an edge a texel lies
	scene = bpy.context.scene
	size = spec["atlas"]
	nodes, links = material.node_tree.nodes, material.node_tree.links
	output = nodes["Material Output"]

	def bake(kind, emit=None, samples=1, normal=None):
		made = []
		if normal:
			source, made = normal(nodes, links)
			links.new(source, nodes["Principled BSDF"].inputs["Normal"])
		if emit:
			emission = nodes.new("ShaderNodeEmission")
			source, made = emit(nodes, links)
			links.new(source, emission.inputs["Color"])
			links.new(emission.outputs["Emission"], output.inputs["Surface"])
			made = made + [emission]
		scene.cycles.samples = samples
		out = banded(objects, [target], size, spec["margin"], lambda: run("EMIT" if emit else kind))
		for n in made:
			nodes.remove(n)
		if normal:
			for link in list(nodes["Principled BSDF"].inputs["Normal"].links):
				links.remove(link)
		links.new(nodes["Principled BSDF"].outputs["BSDF"], output.inputs["Surface"])
		return out

	def finished(n, l):
		node = n.new("ShaderNodeAttribute")
		node.attribute_type, node.attribute_name = "GEOMETRY", "finish"
		return node.outputs["Fac"], [node]

	def placed(n, l):
		node = n.new("ShaderNodeNewGeometry")
		return node.outputs["Position"], [node]

	def facing(n, l):
		node = n.new("ShaderNodeNewGeometry")
		return node.outputs["True Normal"], [node]

	def bevelled(n, l):
		bevel = n.new("ShaderNodeBevel")
		bevel.samples = 16
		bevel.inputs["Radius"].default_value = spec["bevel"] * INCH
		return bevel.outputs["Normal"], [bevel]
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	reach = scene.world.light_settings.distance
	# each bake's channels copied out, so its four-channel image goes as soon
	# as it is read
	try:
		surface = bake("finish", finished)[..., 0].copy()
		where = bake("where", placed)[..., :3].copy()
		normal = bake("normal", facing)[..., :3].copy()
		bevel = bake("NORMAL", samples=spec["samples"] // 4, normal=bevelled)[..., :3].copy()
		scene.world.light_settings.distance = spec["reach"] * INCH
		occlusion = bake("AO", samples=spec["samples"])[..., 0].copy()
		scene.world.light_settings.distance = spec["cavity"] * INCH
		cavity = bake("AO", samples=spec["samples"])[..., 0].copy()
	finally:
		scene.world.light_settings.distance = reach
	return {"finish": surface, "where": where, "normal": normal, "bevel": bevel, "occlusion": occlusion, "cavity": cavity}


def bakes(o, spec, target, others=()):
	# A region's UVs (unwrapped(), the faces the eye sees from the seat, past
	# the other regions' too, at full size) and their maps()
	sees = seen(o, eyes(), others)
	shown, count = unwrapped(o, sees, spec)
	print(f"paint: {sum(sees)} of {len(sees)} faces seen, {shown} of {count} islands full size", flush=True)

	def run(kind):
		bpy.ops.object.select_all(action="DESELECT")
		o.select_set(True)
		bpy.context.view_layer.objects.active = o
		bpy.ops.object.bake(type=kind, normal_space="TANGENT", use_clear=True, margin=spec["margin"], margin_type="EXTEND")
	return maps(o.material_slots[0].material, spec, target, run, [o])


def lattice(cells, seed):
	# A value in -1..1 for each lattice point (N, 3 integers), the same for the
	# same point and seed on every run
	import numpy as np
	h = (cells[:, 0] * 73856093) ^ (cells[:, 1] * 19349663) ^ (cells[:, 2] * 83492791) ^ (seed * 2654435761)
	h = h & 0xFFFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
	h = h ^ (h >> 16)
	return (h & 0xFFFF) / 32767.5 - 1.0


def noise(points, scale, seed, chunk=1 << 20):
	# Value noise at points (N, 3, metres), its lattice `scale` metres apart,
	# smoothly blended between lattice points: -1..1, its spread about 0.3
	# (spread() scales it to one). A `chunk` of points at a time, so its
	# working arrays stay small however many points an atlas holds
	import numpy as np
	out = np.zeros(len(points))
	for start in range(0, len(points), chunk):
		p = points[start:start + chunk] / scale
		base = np.floor(p).astype(np.int64)
		f = p - base
		f = f * f * (3.0 - 2.0 * f)
		part = out[start:start + chunk]
		for dx in (0, 1):
			for dy in (0, 1):
				for dz in (0, 1):
					w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
					part += w * lattice(base + np.array([dx, dy, dz]), seed)
	return out


def spread(values):
	# Values scaled to a spread of one about their mean: a share given as a
	# finish's spread is then the paint's own spread, not the noise's
	import numpy as np
	if len(values) < 2:
		return values
	return (values - values.mean()) / max(values.std(), 1e-9)


def linear(srgb):
	import numpy as np
	c = np.asarray(srgb, float) / 255.0
	return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def weave(points, normals, pitch, groove):
	# The cushions' waffle weave (layout.panel paint weave) as a height, 0 to
	# 1: square cells `pitch` metres apart on the plane the face most nearly
	# lies in, each a raised pad rounded from its middle, parted from the next
	# by a groove `groove` of the pitch wide
	import numpy as np
	axis = np.argmax(np.abs(normals), axis=1)
	u = np.where(axis == 0, points[:, 1], points[:, 0]) / pitch
	v = np.where(axis == 2, points[:, 1], points[:, 2]) / pitch
	fu, fv = u - np.floor(u), v - np.floor(v)
	edge = np.minimum(np.minimum(fu, 1 - fu), np.minimum(fv, 1 - fv))
	inside = np.clip(edge / (groove / 2), 0.0, 1.0)
	pad = np.sin(np.pi * fu) * np.sin(np.pi * fv)
	return inside * (0.75 + 0.25 * pad)


def painted(baked, names, spec):
	# The panels' paint over their bakes, in sRGB (rows from the atlas's
	# bottom, as Blender keeps them): each finish's measured colour (layout.panel
	# finishes) with its grain and mottle, the weave where it is woven, dust in
	# the hollows and on what faces up, the convex edges worn toward `wear`'s
	# colour where it wears. The occlusion shades none of it: the engine shades
	# the sky's light by the surface map's (model.ts sky) and the sun's by its
	# shadows, where paint carrying it as well would darken every face twice
	import numpy as np
	import finish
	surface = np.rint(baked["finish"])
	where = baked["where"]
	covered = (surface > 0) & (surface <= len(names))
	if covered.mean() < 0.05:
		raise ValueError(f"a finish covers {covered.mean():.1%} of the atlas: the face attribute `finish` did not reach the bake")
	# each step in place on the covered texels alone, the atlas-wide ones a
	# band of rows at a time from the bakes as they are (finish.bands()), so
	# a 4096 atlas paints in under 2 GB
	texel = finish.texel_size(where, covered)
	cavity = finish.soften(baked["cavity"], where, covered, texel, sigma=1.0, reach=2)[covered]
	points = where[covered].astype(np.float64)
	ids = surface[covered].astype(np.int64)
	del texel, where, surface
	# how near an edge: the bevel's turn from the face (one less the cosine,
	# 0.29 on a right-angled edge itself)
	edge = np.clip((1.0 - (2.0 * baked["bevel"][..., 2][covered].astype(np.float64) - 1.0)) / spec["wear"]["edge"], 0.0, 1.0)
	palette = np.array([[0, 0, 0]] + [linear(FINISHES[n]) for n in names])
	normals = baked["normal"][covered][:, :3].astype(np.float64)
	colour = palette[ids]
	grain = spec["grain"]
	spreads = np.array([0.0] + [grain["spread"].get(n, grain["spread"]["other"]) for n in names])[ids]
	shade = 1.0 + spreads * spread(noise(points, grain["scale"] * INCH, 1))
	shade *= 1.0 + spec["mottle"]["spread"] * spread(0.6 * noise(points, spec["mottle"]["scale"] * INCH, 2) + 0.4 * noise(points, spec["mottle"]["scale"] * INCH / 3, 3))
	colour *= shade[:, None]
	del spreads, shade
	woven = np.isin(ids, [names.index(n) + 1 for n in spec["weave"]["finishes"] if n in names])
	if woven.any():
		w = spec["weave"]
		colour[woven] *= ((1.0 - w["depth"]) + w["depth"] * weave(points[woven], normals[woven], w["pitch"] * INCH, w["groove"]))[:, None]
	amount, rub = weathered(points, normals, ids, cavity, edge, names, spec)
	colour *= 1 - amount[:, None]
	colour += linear(spec["dust"]["colour"])[None, :] * amount[:, None]
	colour *= 1 - rub[:, None]
	colour += linear(spec["wear"]["colour"])[None, :] * rub[:, None]
	del points, normals, ids, edge, cavity, amount, rub
	out = np.zeros(covered.shape + (3,))
	out[covered] = colour
	del colour
	out, have = finish.bleed(np.clip(out, 0.0, 1.0, out=out), covered)
	out[~have] = palette[names.index("black") + 1]
	del have
	for start, stop, low, high in finish.bands(len(out), 0):
		band = out[start:stop]
		out[start:stop] = np.where(band <= 0.0031308, band * 12.92, 1.055 * np.power(np.clip(band, 0, 1), 1 / 2.4) - 0.055)
	return out


def weathered(points, normals, ids, cavity, edge, names, spec):
	# Each covered texel's dust and wear, the shares painted() lays their
	# colours over its paint by and surfaced() their roughness: dust settled
	# on what faces up, as far as it faces up, the most in the hollows (the
	# cavity's shade) and elsewhere in patches, none on a wall (the photos
	# show the displays' bezels and the panel's faces clean black); wear on
	# the convex edges (an edge the cavity's rays leave open) of the finishes
	# that wear, broken up along the edge
	import numpy as np
	dust = spec["dust"]
	up = np.clip(normals[:, 2], 0.0, 1.0)
	patch = np.clip(0.5 + 0.5 * noise(points, dust["scale"] * INCH, 4), 0.0, 1.0)
	settled = np.clip((1.0 - cavity) / (1.0 - dust["cavity"]), 0.0, 1.0)
	amount = dust["amount"] * up * np.clip(settled + dust["up"] * patch, 0.0, 1.0)
	del up, patch, settled
	wear = spec["wear"]
	worn = np.isin(ids, [names.index(n) + 1 for n in wear["finishes"] if n in names])
	convex = edge * np.clip((cavity - wear["open"]) / (1.0 - wear["open"]), 0.0, 1.0)
	broken = np.clip(0.5 + noise(points, wear["scale"] * INCH, 5), 0.0, 1.0)
	rub = np.where(worn, wear["amount"] * convex * broken, 0.0)
	return amount, rub


def surfaced(baked, names, spec):
	# The panels' surface map as glTF reads it (occlusion in red, roughness
	# in green and metalness in blue, the three in one image; rows from the
	# atlas's bottom, as Blender keeps them): the occlusion bake softened,
	# which the engine shades the sky's light and its reflection by (the paint
	# carries none: painted()), each finish's
	# roughness and metalness (`surface`), the worn edges rubbed toward
	# `surface` worn and the dust toward `surface` dust by the shares
	# painted() lays their colours by
	import numpy as np
	import finish
	surface = spec["surface"]
	missing = sorted(set(names) - set(surface["roughness"]))
	if missing:
		raise ValueError(f"the panels' surface map gives no roughness for the finishes {missing}")
	codes = np.rint(baked["finish"])
	where = baked["where"]
	covered = (codes > 0) & (codes <= len(names))
	texel = finish.texel_size(where, covered)
	occlusion = finish.soften(baked["occlusion"], where, covered, texel, sigma=1.5, reach=3)[covered]
	cavity = finish.soften(baked["cavity"], where, covered, texel, sigma=1.0, reach=2)[covered]
	points = where[covered].astype(np.float64)
	ids = codes[covered].astype(np.int64)
	del texel, where, codes
	edge = np.clip((1.0 - (2.0 * baked["bevel"][..., 2][covered].astype(np.float64) - 1.0)) / spec["wear"]["edge"], 0.0, 1.0)
	normals = baked["normal"][covered][:, :3].astype(np.float64)
	amount, rub = weathered(points, normals, ids, cavity, edge, names, spec)
	del points, normals, cavity, edge
	rough = np.array([0.0] + [surface["roughness"][n] for n in names])[ids]
	metal = np.array([0.0] + [surface["metalness"].get(n, 0.0) for n in names])[ids]
	rough += (surface["worn"] - rough) * rub
	rough += (surface["dust"] - rough) * amount
	del ids, amount, rub
	out = np.zeros(covered.shape + (3,))
	out[covered] = np.stack([occlusion, rough, metal], axis=-1)
	del occlusion, rough, metal
	out, have = finish.bleed(np.clip(out, 0.0, 1.0, out=out), covered)
	out[~have] = (1.0, surface["roughness"]["black"], surface["metalness"].get("black", 0.0))
	return out


def normalled(baked, names, spec):
	# The panels' normal map in their faces' tangent space, as glTF reads it
	# (0.5 + half each component; rows from the atlas's bottom, as Blender
	# keeps them): the bevel's rounded edges as baked, with the weave's pads
	# and grooves raised `weave bump` inches on the woven finishes, each
	# texel's slope taken against its neighbours on its own island
	import numpy as np
	import finish
	surface = np.rint(baked["finish"])
	where = baked["where"]
	covered = (surface > 0) & (surface <= len(names))
	height = np.zeros(surface.shape)
	w = spec["weave"]
	woven = covered & np.isin(surface, [names.index(f) + 1 for f in w["finishes"] if f in names])
	del surface
	if woven.any():
		height[woven] = weave(where[woven].astype(np.float64), baked["normal"][woven][:, :3].astype(np.float64), w["pitch"] * INCH, w["groove"]) * w["bump"] * INCH
	del woven
	texel = finish.texel_size(where, covered)
	# a band of rows at a time (finish.bands()), each read with the row
	# beyond it each side, the atlas's first and last rows neighbours as
	# np.roll takes them
	out, rows = np.empty(covered.shape + (3,)), len(covered)
	for start, stop, low, high in finish.bands(rows, 0):
		around = np.arange(start - 1, stop + 1) % rows
		place, lies, rise, step = where[around].astype(np.float64), covered[around], height[around], texel[around]

		def slope(axis):
			# the height's slope along the atlas's columns (axis 1, the
			# tangent) or rows (axis 0, the bitangent), between neighbours on
			# the island
			steps = []
			for shift in (-1, 1):
				apart = np.linalg.norm(np.roll(place, shift, axis) - place, axis=-1)
				near = np.roll(lies, shift, axis) & lies & (apart < 1.5 * step)
				steps.append((np.where(near, np.roll(rise, shift, axis), rise), np.where(near, apart, 0.0)))
			(ahead, a), (behind, b) = steps
			return np.where(a + b > 0, (ahead - behind) / np.maximum(a + b, 1e-12), 0.0)[1:-1]
		n = 2.0 * baked["bevel"][start:stop, :, :3].astype(np.float64) - 1.0
		n[~covered[start:stop]] = (0.0, 0.0, 1.0)
		n[..., 0] -= slope(1)
		n[..., 1] -= slope(0)
		n /= np.linalg.norm(n, axis=-1, keepdims=True)
		out[start:stop] = 0.5 + 0.5 * n
	del where, height, texel
	out, have = finish.bleed(out, covered)
	out[~have] = (0.5, 0.5, 1.0)
	return out


def keyed(o, casters, spec):
	# A region's bakes' key: the faces of its mesh (o), of the other regions'
	# and of every other mesh the bakes' rays meet (`casters`: the lenses, the
	# screens and the combiner), what those others' materials do to a ray, the
	# region's finishes, every number the unwrap and bakes read, the eye's
	# places and the code that splits, unwraps and bakes, and that lays the
	# small fittings (details.py)
	import cache, details
	key = cache.Key(o.material_slots[0].material.name)
	key.meshes(casters)
	key.add(o.name)
	# each other mesh's surface as the occlusion's rays meet it: its colour,
	# the share it stops and its index (the combiner lets rays through)
	surfaces = []
	for x in casters:
		if x is not o:
			for m in x.data.materials:
				bsdf = m.node_tree.nodes["Principled BSDF"].inputs
				surfaces.append([x.name, m.name, list(bsdf["Base Color"].default_value), bsdf["Alpha"].default_value, bsdf["IOR"].default_value, bsdf["Transmission Weight"].default_value])
	key.add(sorted(surfaces))
	# each face's finish (the face attribute `finish` the bakes read, its index
	# in the finishes' order, from 1), and that order: a part given another
	# finish bakes again
	finishes = [0.0] * len(o.data.polygons)
	o.data.attributes["finish"].data.foreach_get("value", finishes)
	key.add(finishes, sorted(FINISHES))
	key.add({k: spec[k] for k in ("atlas", "margin", "hidden", "distance", "regions", "head", "reach", "cavity", "bevel", "samples")}, [list(e) for e in eyes()], [FACTS["layout"]["eye"][k] for k in ("station", "waterline")])
	key.code(bakes, maps, banded, unwrapped, islands, seen, eyes, texels, smoothed, regioned, region, divided, details)
	return key


def regioned(o, pieces, spec):
	# Each face's region (layout.panel paint regions): the name of the first
	# whose stations and buttlines hold the middle of its piece's corners (the
	# box round them; `pieces` each face's piece), so no piece is cut between
	# atlases; None for the panels' own
	import numpy as np
	co = np.empty(len(o.data.vertices) * 3, np.float64)
	o.data.vertices.foreach_get("co", co)
	co = co.reshape(-1, 3)
	low, high = {}, {}
	for p, k in zip(o.data.polygons, pieces):
		corners = co[list(p.vertices)]
		low[k] = np.minimum(low[k], corners.min(0)) if k in low else corners.min(0)
		high[k] = np.maximum(high[k], corners.max(0)) if k in high else corners.max(0)

	named = {}
	for k in low:
		middle = (low[k] + high[k]) / 2
		named[k] = region(spec["regions"], ORIGIN["station"] - middle[0] / INCH, -middle[1] / INCH)
	return [named[k] for k in pieces]


def region(regions, station, buttline):
	# The name of the first region (layout.panel paint regions) whose stations
	# and buttlines hold a point, inches; None for the panels' own
	for r in regions:
		if all((fore is None or value >= fore) and (aft is None or value < aft) for value, (fore, aft) in ((station, r.get("station", [None, None])), (buttline, r.get("buttline", [None, None])))):
			return r["name"]
	return None


def divided(o, regions, spec):
	# The panels' mesh split by region (regioned()), each region's faces a
	# mesh of their own (`panels_<name>`) wearing a copy of the panels'
	# material (`cockpit_<name>`), its bones, armature and face attributes
	# kept; the faces of no region stay in the panels' own. Returns [(the
	# material's name, the mesh)], the panels' own first, then the regions in
	# their order, those with no face left out
	material = o.material_slots[0].material
	names = [r["name"] for r in spec["regions"]]
	for name in names:
		copy = material.copy()
		copy.name = f"cockpit_{name}"
		o.data.materials.append(copy)
	o.data.polygons.foreach_set("material_index", [0 if r is None else 1 + names.index(r) for r in regions])
	bpy.ops.object.select_all(action="DESELECT")
	o.select_set(True)
	bpy.context.view_layer.objects.active = o
	bpy.ops.object.mode_set(mode="EDIT")
	bpy.ops.mesh.select_all(action="SELECT")
	bpy.ops.mesh.separate(type="MATERIAL")
	bpy.ops.object.mode_set(mode="OBJECT")
	made = {}
	for x in [o, *bpy.context.selected_objects]:
		if x.type != "MESH" or x.name in {y.name for y in made.values()}:
			continue
		# separating by material leaves each mesh its own material alone
		assert len(x.material_slots) == 1, (x.name, [s.material.name for s in x.material_slots])
		made[x.material_slots[0].material.name] = x
	for name in names:
		if f"cockpit_{name}" not in made:
			bpy.data.materials.remove(bpy.data.materials[f"cockpit_{name}"])
	order = ["cockpit"] + [f"cockpit_{n}" for n in names]
	for m, x in made.items():
		x.name = x.data.name = MESHES["cockpit"] if m == "cockpit" else MESHES["cockpit"] + m[len("cockpit"):]
	return [(m, made[m]) for m in order if m in made]


def paint(c, folder=None, keys=None):
	# The panels' atlases (layout.panel paint) in place of their swatches, one
	# a region (divided()): each one's bakes from the cache folder when it
	# holds them under its key, else baked (and kept there); painted(); laid on
	# its material as JPEG. With `keys` (a file) it writes the keys there and
	# stops short of the bakes
	import cache
	import tempfile
	spec = FACTS["layout"]["panel"]["paint"]
	names = sorted(FINISHES)
	o, finishes = c.meshes["cockpit"]
	# the swatches' UV layer goes first: it is named `finish` too, and
	# removed after the face attribute it takes that with it
	for old in list(o.data.uv_layers):
		o.data.uv_layers.remove(old)
	o.data.uv_layers.new(name="UVMap")
	attribute = o.data.attributes.new("finish", "FLOAT", "FACE")
	attribute.data.foreach_set("value", [float(names.index(f) + 1) for f in finishes])
	parts = divided(o, regioned(o, c.owners["cockpit"], spec), spec)
	sizes = {m: spec["rest"] if m == "cockpit" else spec["atlas"] for m, _ in parts}
	scene = bpy.context.scene
	scene.world = scene.world or bpy.data.worlds.new("world")
	# every mesh the bakes' rays meet: each the render shows (bakes() selects
	# one region alone, and the rest cast on it)
	casters = [x for x in scene.objects if x.type == "MESH" and not x.hide_render]
	# the armature's modifier set aside on each while the keys read the meshes
	# and the bakes see them: at rest it moves nothing, and the cache keys
	# meshes alone
	rig = o.modifiers["cockpit"].object
	for x in casters:
		x.modifiers.remove(x.modifiers["cockpit"])
	keyed_by = {m: keyed(x, casters, dict(spec, atlas=sizes[m])) for m, x in parts}
	if keys:
		Path(keys).write_text(json.dumps({m: k.hex() for m, k in keyed_by.items()}, sort_keys=True))
		return
	from PIL import Image
	import finish
	with tempfile.TemporaryDirectory() as made:
		made = Path(made)
		for m, x in parts:
			material = x.material_slots[0].material
			target = material.node_tree.nodes.new("ShaderNodeTexImage")
			material.node_tree.nodes.active = target
			others = [y for _, y in parts if y is not x]
			own = dict(spec, atlas=sizes[m])
			baked = cache.fetch(folder, m, keyed_by[m], [x], lambda: bakes(x, own, target, others))
			material.node_tree.nodes.remove(target)
			# each map saved as soon as it is made, so no two atlases are held
			# at once, and packed into the model before its folder goes
			# the surface map at `surface atlas` a side: its occlusion is soft,
			# and its roughness and metalness change only between finishes
			for name, make, size in ((m, painted, own["atlas"]), (f"{m}_normal", normalled, own["atlas"]), (f"{m}_surface", surfaced, min(own["atlas"], spec["surface"]["atlas"]))):
				image = Image.fromarray(finish.encoded(make(baked, names, own)))
				if image.size != (size, size):
					image = image.resize((size, size), Image.BOX)
				image.save(made / f"{name}.jpg", "JPEG", quality=spec["quality"], subsampling=0)
				del image
			del baked
		for x in casters:
			x.modifiers.new("cockpit", "ARMATURE").object = rig
		for m, x in parts:
			x.data.attributes.remove(x.data.attributes["finish"])
			images = []
			for name in (m, f"{m}_normal", f"{m}_surface"):
				image = bpy.data.images.load(str(made / f"{name}.jpg"))
				image.pack()
				image.name = name
				images.append(image)
			dressed(x.material_slots[0].material, *images)


def dressed(material, image, normal, sheen):
	# A region's material in its atlas's maps: the colour, the normal map and
	# the surface map in place of the swatches
	nodes, links = material.node_tree.nodes, material.node_tree.links
	swatches = next(n for n in nodes if n.type == "TEX_IMAGE")
	target = nodes.new("ShaderNodeTexImage")
	target.image = image
	links.new(target.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
	nodes.remove(swatches)
	# the normal map: data, read in the faces' tangent space (the export
	# writes the mesh's tangents, so the engine reads it as baked)
	normal.colorspace_settings.name = "Non-Color"
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = normal
	mapped = nodes.new("ShaderNodeNormalMap")
	mapped.space = "TANGENT"
	mapped.uv_map = "UVMap"
	links.new(texture.outputs["Color"], mapped.inputs["Color"])
	links.new(mapped.outputs["Normal"], nodes["Principled BSDF"].inputs["Normal"])
	# the surface map: data, its red the occlusion, its green the roughness
	# and its blue the metalness, which the exporter writes as the material's
	# occlusion and metallicRoughness, one image, the file as it is (its
	# occlusion read from the glTF output group's Occlusion input, the one
	# place the exporter looks for it)
	sheen.colorspace_settings.name = "Non-Color"
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = sheen
	split = nodes.new("ShaderNodeSeparateColor")
	links.new(texture.outputs["Color"], split.inputs["Color"])
	links.new(split.outputs["Green"], nodes["Principled BSDF"].inputs["Roughness"])
	links.new(split.outputs["Blue"], nodes["Principled BSDF"].inputs["Metallic"])
	group = bpy.data.node_groups.get("glTF Material Output") or bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
	if "Occlusion" not in group.interface.items_tree:
		group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	output = nodes.new("ShaderNodeGroup")
	output.node_tree = group
	links.new(split.outputs["Red"], output.inputs["Occlusion"])


def main():
	out = [a for a in ARGS if not a.startswith("--")]
	copies = int(ARGS[ARGS.index("--copies") + 1]) if "--copies" in ARGS else 1
	if "--copies" in ARGS:
		out.remove(str(copies))
	folder = None
	if "--cache" in ARGS:   # the bakes kept between builds (tools/cache.py)
		folder = ARGS[ARGS.index("--cache") + 1]
		out.remove(folder)
		folder = Path(folder)
	layout = FACTS["layout"].get("panel")
	if "--layout" in ARGS:   # a draft's layout from a file in place of the facts' (tests, trials)
		path = ARGS[ARGS.index("--layout") + 1]
		out.remove(path)
		layout = json.loads(Path(path).read_text())
	keys = None
	if "--keys" in ARGS:   # the key the panels' bakes would be kept under, written there, and nothing more (tests)
		keys = ARGS[ARGS.index("--keys") + 1]
		out.remove(keys)
	bpy.ops.wm.read_factory_settings(use_empty=True)
	if "--prototype" in ARGS:
		c = assembled(layout, "--parts" in ARGS, False)
		columns = max(1, math.ceil(math.sqrt(copies)))
		for k in range(copies):
			row, col = divmod(k, columns)
			controls(c, k, ((col - (columns - 1) / 2) * PLATE["width"], -row * PLATE["height"]))
	else:
		c = assembled(layout, "--parts" in ARGS)
	c.build()
	painting = "--prototype" not in ARGS and "--parts" not in ARGS and "--draft" not in ARGS
	if keys and "--prototype" not in ARGS and "--parts" not in ARGS:   # the key a painted build would bake under, from a draft as from a painted build
		paint(c, folder, keys)
		return
	if painting:
		import cache
		cache.temporary(Path(out[0]).resolve().parent)
		paint(c, folder)
	bpy.ops.export_scene.gltf(filepath=out[0], export_format="GLB", export_yup=True, use_selection=False,
		export_apply=False, export_animations=False, export_extras=False, export_skins=True, export_tangents=painting)
	Path(out[1]).write_text(json.dumps(c.document(), indent=1) + "\n")


if __name__ == "__main__":   # build.py imports it for the exterior's simple cockpit (simple())
	main()
