# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the hull carries under water (layout.hull.underwater): four screws, each
# turning with its shaft, the brackets and bossings that hold those, two
# rudders that turn on their stocks and the bilge keels. Plain geometry in the
# ship frame (x forward, y up, z starboard, metres), without Blender, so that it
# can be tried and tested by itself: fittings() gives each node's hinge and
# (points, faces, paints, smooth), each face wound outward, and joints() how
# each that moves goes (claude/plans/air-defences.md, Joints).
#
# layout.hull.underwater: {"screws": {"diameter", "blades", "hub": radius, "cap": length, "pitch": metres a turn,
#   "outline": [[share of the radius, degrees from the blade's own line to its middle, degrees across], ...],
#   "thickness": [root, tip], "rate": turns a minute at her best speed, "places": [{"x", "y", "z"}, ...] (starboard's, the inner first; port's mirror them)},
#   "shafts": {"radius", "rise": a metre forward, "brackets": [metres ahead of the screw, ...] for each place,
#   "barrel": {"radius", "length"}, "arms": {"lean": [degrees above level, inboard's then outboard's], "chord", "thickness"},
#   "boss": {"radius", "length"}},
#   "rudders": {"x": the stock's, "z", "height", "chord", "ahead": of the stock, "thickness", "foot": share of the chord there, "gap": under the hull,
#   "travel": degrees either way, "pace": degrees a second},
#   "keels": {"x": [aft, forward], "y", "depth", "thickness", "fade": metres at each end}}
import math

import numpy as np

RED, METAL = "antifouling", "bronze"
SHAFTS = ("inner", "outer")   # the screws' places, in their order
SLIT = 0.06   # metres kept between a rudder's top and the hull it turns under


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


class Mesh:
	def __init__(self):
		self.points, self.faces, self.paints, self.smooth = [], [], [], []

	def add(self, points, faces, paint, smooth):
		base = len(self.points)
		self.points += [tuple(float(c) for c in p) for p in points]
		self.faces += [tuple(base + i for i in f) for f in faces]
		self.paints += [paint] * len(faces)
		self.smooth += list(smooth) if isinstance(smooth, (list, tuple)) else [smooth] * len(faces)

	def solid(self, rings, paint, smooth=True):
		# Rings of as many points each, joined, closed at both ends, and turned
		# outward by the volume they hold; the ends flat
		n = len(rings[0])
		points = np.array([p for ring in rings for p in ring], float)
		faces = [(n * i + j, n * i + (j + 1) % n, n * (i + 1) + (j + 1) % n, n * (i + 1) + j) for i in range(len(rings) - 1) for j in range(n)]
		sides = len(faces)
		faces += [tuple(range(n))[::-1], tuple(n * (len(rings) - 1) + j for j in range(n))]
		if volume(points, faces) < 0:
			faces = [f[::-1] for f in faces]
		self.add(points, faces, paint, [smooth] * sides + [False, False])

	def mirrored(self):
		# The same on the other side of the centreline
		m = Mesh()
		m.add([(x, y, -z) for x, y, z in self.points], [f[::-1] for f in self.faces], RED, self.smooth)
		m.paints = list(self.paints)
		return m

	def join(self, other):
		base = len(self.points)
		self.points += other.points
		self.faces += [tuple(base + i for i in f) for f in other.faces]
		self.paints += other.paints
		self.smooth += other.smooth


def volume(points, faces):
	# Six times the volume within closed faces, positive where they face out
	total = 0.0
	for f in faces:
		for k in range(1, len(f) - 1):
			total += np.dot(points[f[0]], np.cross(points[f[k]], points[f[k + 1]]))
	return total


def frame(along):
	# Two directions square to `along` and to each other: up and to the side
	# (aft and to the side for an upright axis)
	along = unit(along)
	side = unit(np.cross(along, (0, 1, 0) if abs(along[1]) < 0.9 else (-1, 0, 0)))
	return np.cross(side, along), side


def turned(mesh, start, along, profile, paint, segments=24):
	# A round body: profile [(metres along, radius), ...]
	along = unit(along)
	up, side = frame(along)
	angles = 2 * math.pi * np.arange(segments) / segments
	mesh.solid([[np.asarray(start) + along * s + (up * math.cos(a) + side * math.sin(a)) * max(r, 0.004) for a in angles] for s, r in profile], paint)


# An aerofoil's half-thickness along its chord, as a share of its greatest: a
# rounded nose, thickest at 0.3, a thin tail
FOIL = [(0.0, 0.0), (0.02, 0.38), (0.08, 0.68), (0.18, 0.92), (0.3, 1.0), (0.5, 0.88), (0.72, 0.56), (0.9, 0.24), (1.0, 0.05)]


def foil(nose, tail, across, thickness):
	# The ring of an aerofoil from `nose` to `tail`, `thickness` through at its
	# thickest along `across`
	nose, tail, across = (np.asarray(v, float) for v in (nose, tail, across))
	half = across * thickness / 2
	one = [nose + (tail - nose) * s + half * t for s, t in FOIL]
	other = [nose + (tail - nose) * s - half * t for s, t in FOIL[1:]]
	return one + other[::-1]


def screw(mesh, place, along, s, turn=0.0):
	# A screw at `place`, its shaft running forward along `along`: a starboard
	# one, turning clockwise seen from astern. Each blade is laid on the helix of its
	# pitch: a point r from the axis and an angle round it lies pitch x angle /
	# 360 along it, so the outline seen from astern is the photo's
	radius, hub = s["diameter"] / 2, s["hub"]
	along = unit(along)
	up, side = frame(along)      # side is to starboard for a shaft running forward
	place = np.asarray(place, float)
	shares = [row[0] for row in s["outline"]]
	middles = [row[1] for row in s["outline"]]
	widths = [row[2] for row in s["outline"]]
	turned(mesh, place + along * 1.0, -along, [(0, hub * 0.8), (0.12, hub * 0.94), (0.5, hub), (1.1, hub), (1.75, hub * 0.9), (1.95, hub * 0.84)]
		+ [(1.95 + s["cap"] * t, hub * 0.84 * (1 - t ** 2.2) ** 0.8) for t in (0.15, 0.3, 0.45, 0.6, 0.75, 0.87, 0.95, 1.0)], METAL, 32)
	spans = np.concatenate([np.linspace(hub * 0.8 / radius, 0.9, 13), [0.94, 0.97, 0.99, 1.0]])
	for k in range(s["blades"]):
		line, rings = turn + 2 * math.pi * k / s["blades"], []
		for share in spans:
			r = share * radius
			# clockwise from astern positive; the blade's middle lags the turn
			middle = line - math.radians(float(np.interp(share, shares, middles)))
			width = math.radians(float(np.interp(share, shares, widths)))
			thick = s["thickness"][0] + (s["thickness"][1] - s["thickness"][0]) * min(1.0, share) ** 0.7
			ring = []
			lead = s["pitch"] / (2 * math.pi)
			normal = lambda a: unit(along * r - (side * math.cos(a) - up * math.sin(a)) * lead)
			spot = lambda a: place + (up * math.cos(a) + side * math.sin(a)) * r + along * lead * (a - line)
			edge = [(middle + width * (0.5 - q), t) for q, t in FOIL]   # from the leading edge aft
			ring = [spot(a) + normal(a) * thick * t / 2 for a, t in edge] + [spot(a) - normal(a) * thick * t / 2 for a, t in edge[1:]][::-1]
			rings.append(ring)
		mesh.solid(rings, METAL)


def arm(mesh, foot, way, along, a, reach):
	# A bracket's arm from `foot` along `way` up into the hull, an aerofoil
	# with its nose forward, widening a little to its root
	across = unit(np.cross(way, along))
	rings = []
	for t, grow in ((0.0, 1.0), (0.5, 1.05), (1.0, 1.25)):
		p = foot + way * reach * t
		chord = a["chord"] * grow
		rings.append(foil(p + along * chord * 0.45, p - along * chord * 0.55, across, a["thickness"] * grow))
	mesh.solid(rings, RED)


def shaft(u):
	# The way a starboard screw's shaft runs forward from it
	return unit((1.0, u["shafts"]["rise"], 0.0))


def joints(u):
	# How each part that moves goes: the screws outward over the top, the
	# rudders' tails to port as she turns to port. Six decimals: a shaft is long,
	# and an axis a thousandth out would swing its end about
	out = {}
	along = [round(float(c), 6) + 0.0 for c in shaft(u)]
	s, r = u["screws"], u["rudders"]
	for side, hand in (("port", -1), ("starboard", 1)):
		for place, _ in zip(SHAFTS, s["places"]):
			out[f"propeller_{side}_{place}_turn"] = {"motion": "rotate", "axis": along, "drive": "turns made, without end",
				"keys": [[0, 0], [1, hand * round(2 * math.pi, 6)]], "rate": s["rate"]}
		out[f"rudder_{side}"] = {"motion": "rotate", "axis": [0.0, -1.0, 0.0], "drive": "degrees from midships, positive turns her to port",
			"keys": [[k, round(math.radians(k), 6)] for k in (-r["travel"], r["travel"])], "pace": r["pace"]}
	return out


def fittings(u, bottom, half):
	# Everything of layout.hull.underwater, {node: (hinge or None, (points,
	# faces, paints, smooth))}: bottom(x, z) the height of the hull's underside
	# there, half(x, y) its half-breadth
	starboard, moving = Mesh(), {}
	s, h = u["screws"], u["shafts"]
	for index, (p, ahead) in enumerate(zip(s["places"], h["brackets"])):
		place, turning = np.array([p["x"], p["y"], p["z"]], float), Mesh()
		moving[f"propeller_{{}}_{SHAFTS[index]}_turn"] = (place, turning)
		along = shaft(u)
		screw(turning, place, along, s, turn=math.radians(9 + 31 * index))
		# where the shaft meets the hull
		out = 0.0
		while (place + along * out)[1] < bottom(*(place + along * out)[[0, 2]]) and out < 60:
			out += 0.1
		turned(turning, place, along, [(0.9, h["radius"]), (out + 2.0, h["radius"])], RED)
		b = h["boss"]
		turned(starboard, place + along * (out - b["length"] * 0.7), along,
			[(0, h["radius"] * 1.02), (0.1, b["radius"] * 0.86), (0.4, b["radius"]), (b["length"] + 2.0, b["radius"] * 1.15)], RED)
		barrel, arms = h["barrel"], h["arms"]
		for distance in ahead:
			middle = place + along * distance
			length, r = barrel["length"], barrel["radius"]
			turned(starboard, middle - along * length / 2, along, [(0, h["radius"] * 1.02), (0.04, r * 0.8), (0.25, r * 0.94), (length * 0.35, r), (length * 0.65, r),
				(length - 0.25, r * 0.94), (length - 0.04, r * 0.8), (length, h["radius"] * 1.02)], RED)
			for lean, way in zip(arms["lean"], (-1, 1)):
				t = math.radians(lean)
				way = unit((0.0, math.sin(t), way * math.cos(t)))
				reach = 0.0
				while (middle + way * reach)[1] < bottom(*(middle + way * reach)[[0, 2]]) and reach < 15:
					reach += 0.05
				arm(starboard, middle, way, np.array([1.0, 0.0, 0.0]), arms, reach + 0.6)
	r = u["rudders"]
	# its top runs along under the hull, `gap` off it and clear of it however far
	# it turns, so its height is at the stock
	turns = [math.radians(r["travel"] * k / 6) for k in range(-6, 7)]
	over = lambda x: bottom(x, r["z"]) - r["gap"]

	def clear(x, z):
		ahead, out = x - r["x"], z - r["z"]
		swept = min(bottom(r["x"] + ahead * math.cos(t) - out * math.sin(t), r["z"] + ahead * math.sin(t) + out * math.cos(t)) for t in turns)
		return min(over(x), swept - SLIT)
	top, foot = over(r["x"]), over(r["x"]) - r["height"]
	rudder, rings = Mesh(), []
	for y, share in ((foot, r["foot"] * 0.96), (foot + 0.12, r["foot"]), ((top + foot) / 2, (1 + r["foot"]) / 2), (top, 1.0)):
		chord = r["chord"] * share
		nose = r["x"] + r["ahead"] * share
		ring = foil((nose, y, r["z"]), (nose - chord, y, r["z"]), (0, 0, 1), r["thickness"] * (0.55 if y == foot else share))
		rings.append([(p[0], clear(p[0], p[2]), p[2]) for p in ring] if y == top else ring)
	rudder.solid(rings, RED)
	turned(rudder, (r["x"], top - 0.3, r["z"]), (0, 1, 0), [(0, 0.55), (bottom(r["x"], r["z"]) - top + 1.0, 0.55)], RED)
	moving["rudder_{}"] = (np.array([r["x"], top, r["z"]]), rudder)
	k = u["keels"]
	rings = []
	(aft, fore), count = k["x"], 40
	for i in range(count + 1):
		x = aft + (fore - aft) * i / count
		z = half(x, k["y"])
		away = unit((0.0, -(half(x, k["y"] + 0.15) - half(x, k["y"] - 0.15)) / 0.3, 1.0))
		away = unit(away + np.array([0.0, -0.35, 0.35]))
		t = min(1.0, min(x - aft, fore - x) / k["fade"] + 0.08)
		root, tip = np.array([x, k["y"], z]) - away * 0.3, np.array([x, k["y"], z]) + away * k["depth"] * t
		across = np.array([0.0, away[2], -away[1]])
		rings.append([root + across * k["thickness"] / 2, tip + across * 0.03, tip - across * 0.03, root - across * k["thickness"] / 2])
	starboard.solid(rings, RED, smooth=False)
	whole = Mesh()
	whole.join(starboard)
	whole.join(starboard.mirrored())
	given = lambda m: (m.points, m.faces, m.paints, m.smooth)
	out = {"hull_underwater": (None, given(whole))}
	for name, (hinge, mesh) in moving.items():
		x, y, z = (float(c) for c in hinge)
		out[name.format("starboard")] = ((x, y, z), given(mesh))
		out[name.format("port")] = ((x, y, -z), given(mesh.mirrored()))
	return out
