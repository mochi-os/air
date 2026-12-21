# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The detailed cockpit's small fittings (layout.details), laid by cockpit.py's
# panel() once everything they stand on is built: placards (a plate lettered
# in the legends' face), stencils (lettering on a surface), rows of rivet
# heads, a coiled cord hanging from its connector, and a striped band on a
# seat handle. Each finds the surface it stands on by a ray from its given
# place (FS, WL, BL) against its facing (the surface's outward direction, FS,
# WL and BL components), so it sits on the panels as built. A part whose ray
# meets nothing, whose footing is not flat enough for it (a plate over a
# module's edge, a rivet over a seam), whose lettering holds a character the
# face lacks or overruns its column, or that comes within reach of a
# control's grip or over a legend laid before it, fails the build. The
# cockpit module itself comes in as `cockpit` (it runs as Blender's script,
# so importing it here would load it twice)

import json, math, types
from pathlib import Path

import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

FACE = Path(__file__).resolve().parent.parent.parent / "web/src/assets/ms33558.json"   # the face the engine letters legends in
REACH = 1.0   # inches a part's ray starts out from its place along its facing, and looks as far again past it
SINK = 0.01   # inches a plate's back stands into its surface, so no gap shows at its edge
MARGIN = 0.05   # inches a part keeps from a control's grip and a legend's box
GROUP = "placard"   # the lettering's lighting group: painted on, lit by no panel lamp


def laid(c, spec, cockpit):
	# every part of layout.details, then the check that none reaches a grip or
	# covers a legend laid before them
	before = list(c.legends)
	tree = ground(c)
	face = json.loads(FACE.read_text())
	parts = []
	for name, item in sorted(spec.get("placards", {}).items()):
		parts += placard(c, cockpit, tree, face, name, item)
	for name, item in sorted(spec.get("stencils", {}).items()):
		parts += stencil(c, cockpit, tree, face, name, item)
	for name, item in sorted(spec.get("rivets", {}).items()):
		parts += rivets(c, cockpit, tree, name, item)
	for name, item in sorted(spec.get("cords", {}).items()):
		parts += cord(c, cockpit, tree, name, item)
	for name, item in sorted(spec.get("bands", {}).items()):
		parts += band(c, cockpit, name, item)
	clear(c, face, parts, before)
	return parts


class Box:
	# a part's room: half extents along its right, up and normal about its
	# middle (metres), for the grips' and legends' check
	def __init__(self, name, middle, right, up, normal, half):
		self.name, self.middle, self.axes, self.half = name, middle.copy(), (right.normalized(), up.normalized(), normal.normalized()), half

	def gap(self, point):
		# how far point lies outside the box (0 inside)
		offset = point - self.middle
		outside = [max(abs(offset.dot(axis)) - half, 0.0) for axis, half in zip(self.axes, self.half)]
		return math.sqrt(sum(x * x for x in outside))


def ground(c):
	# the fixed panels' faces as built so far, for the parts' rays
	vertices, faces = [], []
	for points, polygons, bone, finish in c.pieces.get("cockpit", []):
		if bone != "fixed":
			continue
		base = len(vertices)
		vertices += [Vector(p) for p in points]
		faces += [tuple(base + i for i in polygon) for polygon in polygons]
	return BVHTree.FromPolygons(vertices, faces, epsilon=0.0)


def heading(cockpit, direction):
	# a direction given in (FS, WL, BL) components, in the cockpit's frame
	return (cockpit.at(*direction) - cockpit.at(0, 0, 0)).normalized()


def blender(e):
	# a vector from the engine's frame back to Blender's
	return Vector((e[0], -e[2], e[1]))


def found(cockpit, tree, point, facing, name):
	# where a ray in from REACH inches out along facing meets the panels, and
	# the surface's normal there turned toward facing
	inch = cockpit.INCH
	hit, normal, index, distance = tree.ray_cast(point + facing * (REACH * inch), -facing, 2 * REACH * inch)
	if hit is None:
		place = [round(v, 2) for v in (cockpit.ORIGIN["station"] - point.x / inch, point.z / inch + cockpit.ORIGIN["waterline"], -point.y / inch)]
		raise ValueError(f"layout.details {name}: no surface within {REACH} in of {place} along its facing")
	return hit, (normal if normal.dot(facing) > 0 else -normal).normalized()


def footing(cockpit, tree, middle, right, up, normal, width, height, limit, name):
	# the surface under a part width by height inches about middle (right and
	# up along it): the plane fitting where rays along normal meet it at the
	# part's corners, edges and middle (its middle, its normal turned toward
	# normal) and how far the surface stands out of that plane, lowest and
	# highest, the two no more than limit inches apart
	inch = cockpit.INCH
	hits = []
	for x in (-0.5, -0.25, 0.0, 0.25, 0.5):
		for y in (-0.5, -0.25, 0.0, 0.25, 0.5):
			hit, _ = found(cockpit, tree, middle + right * (x * width * inch) + up * (y * height * inch), normal, name)
			hits.append(hit)
	points = numpy.array([tuple(p) for p in hits])
	centre = points.mean(axis=0)
	fitted = Vector(numpy.linalg.svd(points - centre)[2][2])
	fitted = fitted if fitted.dot(normal) > 0 else -fitted
	centre = Vector(centre)
	heights = [(p - centre).dot(fitted) for p in hits]
	low, high = min(heights), max(heights)
	if high - low > limit * inch:
		raise ValueError(f"layout.details {name}: its surface stands {round((high - low) / inch, 3)} in out of flat under it, past its {limit} in")
	return centre, fitted.normalized(), low, high


def turned(cockpit, normal, turn):
	# a face's right and up (right x up = normal): level as cockpit.frame()
	# reads it, turned `turn` degrees from across toward up
	level, rise = cockpit.frame(normal)
	t = math.radians(turn)
	right = level * math.cos(t) + rise * math.sin(t)
	return right, normal.cross(right).normalized()


def span(face, text, name):
	# a line's ink width, capitals' heights: its glyphs' advances less the last
	# one's space (legends.ts span)
	glyphs = []
	for character in text:
		if character not in face["glyphs"]:
			raise ValueError(f"layout.details {name}: {character!r} is not in the legends' face")
		glyphs.append(face["glyphs"][character])
	return sum(g["advance"] for g in glyphs) - glyphs[-1]["advance"] + glyphs[-1]["width"] if glyphs else 0.0


def lines(face, item, name, width=None):
	# each line of the item's columns: (text, its middle (across, down) inches
	# from the top left, its capitals' height), each column's line pitch apart
	# from its first's left end, none past the column's width or the plate's
	out = []
	for column in item.get("columns", []):
		left, top = column["at"]
		room = column.get("width", (width - left - MARGIN) if width is not None else None)
		for k, text in enumerate(column["lines"]):
			if not text:
				continue
			ink = span(face, text, name) * column["height"]
			if room is not None and ink > room:
				raise ValueError(f"layout.details {name}: {text!r} runs {round(ink, 3)} in, past its column's {round(room, 3)} in")
			out.append((text, (left + ink / 2, top + k * column["pitch"]), column["height"]))
	return out


def placard(c, cockpit, tree, face, name, item):
	# a plate `size` (width, height) on its surface, its back down on it, its
	# lettering on its front, `depth` proud of the surface's highest point
	# under it
	inch = cockpit.INCH
	middle, normal = found(cockpit, tree, cockpit.at(*item["at"]), heading(cockpit, item["facing"]), name)
	width, height = item["size"]
	right, up = turned(cockpit, normal, item.get("turn", 0.0))
	middle, normal, low, high = footing(cockpit, tree, middle, right, up, normal, width, height, item.get("flat", 0.1), name)
	right, up = turned(cockpit, normal, item.get("turn", 0.0))
	back = middle + normal * (low - SINK * inch)
	depth = high - low + (SINK + item["depth"]) * inch
	c.piece("cockpit", cockpit.slab(back, right, up, normal, width * inch, height * inch, depth), "fixed", item.get("finish", "black"))
	front = back + normal * depth
	corner = front - right * (width / 2 * inch) + up * (height / 2 * inch)   # its top left as the pilot sees it
	for text, (across, down), size in lines(face, item, name, width):
		c.legend(text, corner + right * (across * inch) - up * (down * inch) + normal * (0.01 * inch), normal, size * inch, GROUP, right=right)
	return [Box(name, back + normal * (depth / 2), right, up, normal, (width / 2 * inch, height / 2 * inch, depth / 2))]


def stencil(c, cockpit, tree, face, name, item):
	# lettering painted on a surface: its columns laid from its place (the
	# first line's top left) along `right` (FS, WL, BL components, laid into
	# the surface), each line on the surface under it, which must be flat
	inch = cockpit.INCH
	origin, normal = found(cockpit, tree, cockpit.at(*item["at"]), heading(cockpit, item["facing"]), name)
	right = heading(cockpit, item["right"])
	right = (right - normal * right.dot(normal)).normalized()
	up = normal.cross(right).normalized()
	out = []
	for text, (across, down), size in lines(face, item, name):
		middle = origin + right * (across * inch) - up * (down * inch)
		hit, local = found(cockpit, tree, middle, normal, name)
		ink = span(face, text, name) * size
		hit, local, low, high = footing(cockpit, tree, hit, right, up, local, ink, size, item.get("flat", 0.02), name)
		hit = hit + local * high   # its plane through the surface's highest point under it
		c.legend(text, hit + local * (0.01 * inch), local, size * inch, GROUP, right=right)
		out.append(Box(name, hit, right, up, local, (ink / 2 * inch, size / 2 * inch, 0.01 * inch)))
	return out


def rivets(c, cockpit, tree, name, item):
	# domed heads `diameter` across standing `height` proud, `pitch` apart
	# along a line from one place to another, the row centred on it, each on
	# the surface its ray finds and square to it, which must be flat under it
	inch = cockpit.INCH
	facing = heading(cockpit, item["facing"])
	start, end = cockpit.at(*item["from"]), cockpit.at(*item["to"])
	length = (end - start).length / inch
	pitch, diameter, height = item["pitch"], item["diameter"], item["height"]
	count = int(length / pitch + 1e-6) + 1
	first = (length - (count - 1) * pitch) / 2
	out = []
	for k in range(count):
		hit, normal = found(cockpit, tree, start.lerp(end, (first + k * pitch) / length), facing, name)
		right, up = cockpit.frame(normal)
		footing(cockpit, tree, hit, right, up, normal, diameter, diameter, height / 2, name)   # flat under it: no head over a seam or an edge
		# half buried, its top ring (45 deg up, four levels) `height` proud
		c.piece("cockpit", cockpit.spheroid(hit, normal, diameter / 2 * inch, 2 * height * inch / math.cos(math.pi / 4), 10, 4), "fixed", item.get("finish", "black"))
		out.append(Box(name, hit + normal * (height / 2 * inch), right, up, normal, (diameter / 2 * inch, diameter / 2 * inch, height / 2 * inch)))
	return out


def cord(c, cockpit, tree, name, item):
	# a connector hanging plumb from its top on a bracket off the surface
	# behind it (facing: that surface's outward direction), a coupling ring
	# round its top; and a coiled cord from under it to the surface below its
	# end (`coil` to), its turns `radius` round its axis, `thickness` thick,
	# `pitch` apart, kept clear of the surface behind it all the way down
	inch = cockpit.INCH
	facing = heading(cockpit, item["facing"])
	finish = item.get("finish", "black")
	top = cockpit.at(*item["top"])
	connector, ring, bracket, coil = item["connector"], item["ring"], item["bracket"], item["coil"]
	down = -cockpit.UP
	length, radius = connector["length"] * inch, connector["radius"] * inch
	c.piece("cockpit", cockpit.cylinder(top, down, ring["radius"] * inch, ring["length"] * inch, 24), "fixed", finish)
	c.piece("cockpit", cockpit.cylinder(top + down * (ring["length"] * inch), down, radius, length - ring["length"] * inch, 24), "fixed", finish)
	out = [Box(name, top + down * (length / 2), cockpit.FORWARD, cockpit.UP, facing, (ring["radius"] * inch, length / 2, ring["radius"] * inch))]
	# the bracket: a block from the surface behind the ring out to the
	# connector's axis
	hit, normal = found(cockpit, tree, top + down * (ring["length"] / 2 * inch), facing, name)
	right, up = cockpit.frame(normal)
	reach = (top - hit).dot(normal)
	if reach < (ring["radius"] + SINK) * inch:
		raise ValueError(f"layout.details {name}: its connector stands {round(reach / inch, 3)} in off its surface, inside its own ring's {ring['radius']} in")
	width, height = bracket
	c.piece("cockpit", cockpit.slab(hit - normal * (SINK * inch), right, up, normal, width * inch, height * inch, reach + SINK * inch), "fixed", finish)
	out.append(Box(name, hit + normal * (reach / 2), right, up, normal, (width / 2 * inch, height / 2 * inch, reach / 2)))
	# the coil, from just inside the connector's foot to where its last turn,
	# leaning with the coil, rests SINK over the highest point of the surface
	# under it (which must be flat to the cord's thickness)
	foot = top + down * (length - 0.05 * inch)
	below, normal = found(cockpit, tree, cockpit.at(*coil["to"]), cockpit.UP, name)
	thickness = coil["thickness"] / 2 * inch
	turn = coil["radius"] * inch
	spread = 2 * (coil["radius"] + coil["thickness"])   # inches across the last turn's footprint
	under, normal, low, high = footing(cockpit, tree, below, *cockpit.frame(normal), normal, spread, spread, coil["thickness"], name)
	end = under + normal * (high + thickness + SINK * inch)
	for k in range(3):   # the lean the last turn dips by follows the end it sets
		axis = (end - foot).normalized()
		dip = turn * math.sqrt(max(0.0, 1 - axis.dot(normal) ** 2))
		end = under + normal * (high + thickness + dip + SINK * inch)
	axis = end - foot
	run = axis.length
	axis.normalize()
	across, beside = cockpit.frame(axis)
	for k in range(11):
		point = foot + axis * (run * k / 10)
		hit, _, _, distance = tree.ray_cast(point, -facing, turn + 2 * thickness)
		if hit is not None:
			raise ValueError(f"layout.details {name}: its coil comes within {round(distance / inch, 3)} in of the surface behind it, inside its own {coil['radius'] + coil['thickness']} in")
	steps = 16
	count = max(1, round(run / (coil["pitch"] * inch) * steps))
	# the helix turned so its last point lies where the last turn dips lowest
	low = -normal + axis * axis.dot(normal)
	phase = math.atan2(low.dot(beside), low.dot(across)) - 2 * math.pi * count / steps if low.length > 1e-9 else 0.0
	path = [foot + axis * (run * k / count) + across * (turn * math.cos(2 * math.pi * k / steps + phase)) + beside * (turn * math.sin(2 * math.pi * k / steps + phase)) for k in range(count + 1)]
	c.piece("cockpit", cockpit.swept(path, thickness, 6), "fixed", finish)
	out.append(Box(name, foot + axis * (run / 2), axis, across, beside, (run / 2 + thickness, turn + thickness, turn + thickness)))
	return out


def band(c, cockpit, name, item):
	# a plate along the top of one of the seat's handles (layout.panel seat,
	# `handle`), riding its joint, from one share of the way from its pivot to
	# its tip to another: `width` across, its top `proud` over the tube's, its
	# underside down inside the tube at its edges; black stripes across each
	# end, `stripes` length long
	inch = cockpit.INCH
	handle = cockpit.FACTS["layout"]["panel"]["seat"][item["handle"]]
	joint = item["joint"]
	if joint not in c.hinges:
		raise ValueError(f"layout.details {name}: no joint {joint} to ride")
	pivot, tip = cockpit.at(*handle["pivot"]), cockpit.at(*handle["tip"])
	axis = (tip - pivot).normalized()
	lift = (cockpit.UP - axis * cockpit.UP.dot(axis)).normalized()
	side = lift.cross(axis).normalized()   # axis x side = lift
	tube, width, proud = handle["tube"], item["width"], item["proud"]
	if width >= 2 * tube:
		raise ValueError(f"layout.details {name}: {width} in wide, past its handle's {2 * tube} in")
	floor = math.sqrt(tube * tube - width * width / 4) - SINK   # inside the tube at the plate's edges
	start, stop = item["from"], item["to"]
	length = (tip - pivot).length * (stop - start)
	base = pivot.lerp(tip, (start + stop) / 2) + lift * (floor * inch)
	depth = (tube + proud - floor) * inch
	c.piece("cockpit", cockpit.slab(base, axis, side, lift, length, width * inch, depth), joint, item.get("finish", "yellow"))
	stripes = item.get("stripes")
	if stripes:
		face = types.SimpleNamespace(across=axis, down=-side, normal=lift)
		zone = stripes["length"] * inch
		for end in (-1, 1):
			middle = base + lift * depth + axis * (end * (length - zone) / 2)
			cockpit.stripes(c, face, middle, stripes["length"], width, stripes, joint)
	return [Box(name, base + lift * (depth / 2), axis, side, lift, (length / 2, width / 2 * inch, depth / 2))]


def clear(c, face, parts, legends):
	# no part within MARGIN of a control's grip (the ball the engine's pointer
	# works it by) nor over a legend laid before the parts: its middle or a
	# corner of its box inside a part's
	inch = 0.0254
	for grip_name, grip in sorted(c.grips.items()):
		centre = c.hinges[grip.get("on", grip_name)] + blender(grip["centre"])
		for part in parts:
			if part.gap(centre) < grip["radius"] + MARGIN * inch:
				raise ValueError(f"layout.details {part.name}: within {MARGIN} in of {grip_name}'s grip")
	for legend in legends:
		centre = c.hinges[legend["joint"]] + blender(legend["at"])
		right, up = blender(legend["right"]), blender(legend["up"])
		if legend.get("strokes"):
			points = [p for line in legend["strokes"] for p in line]
			wide = max(abs(x) for x, y in points) * legend["height"]
			high = max(abs(y) for x, y in points) * legend["height"]
		else:
			wide, high = span(face, legend["text"], legend["text"]) * legend["height"] / 2, legend["height"] / 2
		corners = [centre] + [centre + right * (s * wide) + up * (t * high) for s in (-1, 1) for t in (-1, 1)]
		for part in parts:
			if any(part.gap(p) < MARGIN * inch for p in corners):
				raise ValueError(f"layout.details {part.name}: over the legend {legend['text'] or 'mark'!r}")
