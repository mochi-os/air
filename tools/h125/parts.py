# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The H125's parts outside its skin (build.py): tail, exhaust, landing gear,
# cutters, aerials, hook and mirror, each made from layout.json's measured
# numbers in the aircraft's own millimetres (X aft, Y starboard, Z up).
import math

import numpy as np

from mesh import box, curve, loft, merge, painted, prism, rod, tube, turned, unit


def aerofoil(thickness, camber=0.0, crest=0.4, count=14, blunt=0.0):
	# A closed four-digit section, leading edge at 0 and trailing at 1: from the
	# trailing edge over the top to the nose and back beneath
	x = (1 - np.cos(np.linspace(0, np.pi, count + 1))) / 2
	t = 5 * thickness * (0.2969 * np.sqrt(x) - 0.126 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4) + blunt * x / 2
	line = np.where(x < crest, camber / crest ** 2 * (2 * crest * x - x * x), camber / (1 - crest) ** 2 * (1 - 2 * crest + 2 * crest * x - x * x)) if camber else 0 * x
	upper, lower = np.stack([x, line + t], 1), np.stack([x, line - t], 1)
	return np.vstack([upper[::-1], lower[1:]])


def surface(root, tip, normal, thickness, camber=0.0, blunt=0.006, steps=2):
	# A flat-sided lifting surface between two chords, each (leading, trailing)
	# point; `normal` the way its upper side faces
	section = aerofoil(thickness, camber, blunt=blunt)
	n = unit(normal)
	rings = []
	for f in np.linspace(0, 1, steps):
		a, b = (np.asarray(root[k], float) * (1 - f) + np.asarray(tip[k], float) * f for k in (0, 1))
		chord = np.linalg.norm(b - a)
		rings.append([a + (b - a) * x + n * chord * y for x, y in section])
	return loft(rings)


def on_surface(root, tip, normal, thickness, camber, f, x, side):
	# The point on such a surface at a share of the span and of the chord
	a, b = (np.asarray(root[k], float) * (1 - f) + np.asarray(tip[k], float) * f for k in (0, 1))
	section = aerofoil(thickness, camber, count=60)
	half = len(section) // 2
	part = section[:half + 1][::-1] if side > 0 else section[half:]
	return a + (b - a) * x + unit(normal) * np.linalg.norm(b - a) * np.interp(x, part[:, 0], part[:, 1])


def bead(a, b, out, width, height, segments=5):
	# A pressed rib from a to b: a low round ridge with drawn-in ends
	a, b, o = np.asarray(a, float), np.asarray(b, float), unit(out)
	d = b - a
	s = unit(np.cross(o, d))
	rings = []
	for f, w in ((0, 0.15), (0.03, 0.75), (0.08, 1), (0.92, 1), (0.97, 0.75), (1, 0.15)):
		m = a + d * f
		rings.append([m + s * width / 2 * w * math.cos(t) + o * (height * w * math.sin(t) - 0.6) for t in np.linspace(0, math.pi, segments + 1)] + [m - o * 2])
	return loft(rings)


def fins(l):
	# The upper and lower fins: a smooth nose back to the spar and a ribbed
	# skin behind it (layout fins)
	out = []
	for name in ("upper", "lower"):
		f = l[name]
		root, tip = np.array(f["root"], float), np.array(f["tip"], float)
		# square to the fin's own plane, which stands turned a few degrees
		n = unit(np.cross((root[1] + tip[1]) - (root[0] + tip[0]), tip.sum(0) - root.sum(0)))
		n = n if n[1] > 0 else -n
		out.append(surface(root, tip, n, f["thickness"], f.get("camber", 0), blunt=0.012, steps=3))
		if "end" in f:
			out.append(surface(tip, f["end"], n, f["thickness"], blunt=0.012))
		low, high = f["ribs"]["from"], f["ribs"]["to"]
		for z in np.arange(low, high + 1, f["ribs"]["spacing"] * (1 if high > low else -1)):
			ends = []
			for x, rise in ((f["ribs"]["front"], 0), (f["ribs"]["back"], f["ribs"].get("rise", 0))):
				def height(s):
					a, b = (np.asarray(root[k], float) * (1 - s) + np.asarray(tip[k], float) * s for k in (0, 1))
					return (a + (b - a) * x)[2]
				lo, hi = 0.0, 1.0
				rising = height(1) > height(0)
				for _ in range(40):
					m = (lo + hi) / 2
					lo, hi = (m, hi) if (height(m) < z + rise) == rising else (lo, m)
				ends.append((lo, x))
			if max(e[0] for e in ends) > 0.985 or min(e[0] for e in ends) < 0.004:
				continue
			for side in (1, -1):
				a, b = (on_surface(root, tip, n, f["thickness"], f.get("camber", 0), s, x, side) for s, x in ends)
				out.append(bead(a, b, n * side, f["ribs"]["width"], f["ribs"]["height"]))
		# the edge of the doubler along the spar at the root
		for side in (1, -1) if "doubler" in f else ():
			a, b = (on_surface(root, tip, n, f["thickness"], f.get("camber", 0), s, x, side) for s, x in f["doubler"])
			out.append(bead(a, b, n * side, 9, 1.6))
	# the strip along the upper fin's trailing edge, over its lower half
	t = l["tab"]
	out.append(strip(t["foot"], t["head"], (1, 0, 0), t["width"], t["thick"]))
	return merge(*out)


def strip(a, b, wide, width, thick):
	# A flat bar from a to b, `width` along `wide` from its line
	a, b = np.asarray(a, float), np.asarray(b, float)
	d = unit(b - a)
	w = unit(np.asarray(wide, float) - d * (np.asarray(wide, float) @ d))
	n = np.cross(d, w)
	return loft([[p, p + w * width, p + w * width + n * thick, p + n * thick] for p in (a - n * thick / 2, b - n * thick / 2)])


def tail_skid(l):
	path = curve(l["path"], 14)
	shoe = l["shoe"]
	return merge(tube(path, l["radius"], 8), tube(curve(shoe["path"], 6), [shoe["width"] / 2 * k for k in (0.6, 1, 1, 1, 0.9, 0.5)], 10, flat=shoe["flat"], up=(0, 0, 1)))


def set_down(l, y):
	# The stabiliser's chord at a place along its span, its nose set down
	# about its middle: its leading and trailing points
	drop = math.tan(math.radians(l["setting"])) * (l["trailing"] - l["leading"]) / 2
	return (l["leading"], y, l["height"] - drop), (l["trailing"], y, l["height"] + drop)


def stabiliser(l):
	# Both halves with their ribs, and the end plates that carry the lights
	out = []
	for s in (1, -1):
		root, tip = set_down(l, s * l["root"]), set_down(l, s * l["half"])
		out.append(surface(root, tip, (0, 0, 1), l["thickness"], -l["camber"], blunt=0.01))
		for f in np.linspace(l["ribs"]["first"], l["ribs"]["last"], l["ribs"]["count"]):
			for side in (1, -1):
				a, b = (on_surface(root, tip, (0, 0, 1), l["thickness"], -l["camber"], f, x, side) for x in (l["ribs"]["front"], l["ribs"]["back"]))
				out.append(bead(a, b, (0, 0, side), l["ribs"]["width"], l["ribs"]["height"]))
		for side in (1, -1):
			a, b = (on_surface(root, tip, (0, 0, 1), l["thickness"], -l["camber"], f, x, side) for f, x in l["doubler"])
			out.append(bead(a, b, (0, 0, side), 9, 1.6))
		out.append(tube([(x, s * y, z) for x, y, z in l["fairing"]], [14, 46, 12], 12, up=(0, 0, 1)))
	return merge(*out)


def root_section(l, count):
	# The stabiliser's outline at its root, to starboard: points round it
	root, tip = set_down(l, l["root"]), set_down(l, l["half"])
	runs = 0.5 - 0.5 * np.cos(np.linspace(0, math.pi, count // 2 + 1))
	points = [on_surface(root, tip, (0, 0, 1), l["thickness"], -l["camber"], 0.0, x, side) for side, line in ((1, runs), (-1, runs[::-1][1:-1])) for x in line]
	return np.array([p for k, p in enumerate(points) if np.linalg.norm(p - points[k - 1]) > 0.5])


def lens(point, out, radius, length):
	# A lamp's glass: a short dome on its base
	o = unit(out)
	p = np.asarray(point, float)
	return turned([(radius, 0), (radius, length * 0.45), (radius * 0.86, length * 0.75), (radius * 0.5, length * 0.95), (0, length)], p, o, 14)


def base(point, out, radius, length):
	return turned([(radius * 1.35, -2), (radius * 1.35, length * 0.3), (radius * 1.05, length * 0.5), (radius * 1.05, length), (0, length)], point, out, 14)


def shaft_cowling(l, skin_top):
	# The cover over the tail rotor's drive shaft: an arch on a flange along
	# the boom's top, its steel panel beside the exhaust, its joints strapped
	def arch(x, grow=0.0):
		top = np.interp(x, *np.transpose(l["top"])) + grow
		half = np.interp(x, *np.transpose(l["half"])) + grow
		foot = skin_top(x, half) - 12
		points = []
		n = l["square"]
		for t in np.linspace(0, math.pi, 25):
			c, s = math.cos(t), math.sin(t)
			points.append((x, half * math.copysign(abs(c) ** (2 / n), c), foot + (top - foot) * abs(s) ** (2 / n)))
		return points

	first, last = l["top"][0][0], l["top"][-1][0]
	low, high = l["shield"]
	out = []
	for a, b, paint in ((first, low, None), (low, high, "steel"), (high, last, None)):
		xs = np.linspace(a, b, max(int((b - a) / 160), 2))
		out.append(painted(loft([arch(x, 1.5 if paint else 0) for x in xs]), paint))
	for x in l["joints"]:
		out.append(painted(loft([arch(x + d, 0.8) for d in (-1.5, 1.5)]), "seam"))
	# the flange each side
	for s in (1, -1):
		edge = []
		for x in np.linspace(first, last, 24):
			half = np.interp(x, *np.transpose(l["half"]))
			edge.append([(x, s * (half - 4), skin_top(x, half - 4) + 3.5), (x, s * (half + l["flange"]), skin_top(x, half + l["flange"]) + 3), (x, s * (half + l["flange"]), skin_top(x, half + l["flange"]) - 3), (x, s * (half - 4), skin_top(x, half - 4) - 3)])
		out.append(loft(edge))
	return merge(*out)


def gearbox_cover(l, skin_top):
	# The hump over the tail gearbox, running into the fin's foot
	rings = []
	n = 2.3
	for x in np.linspace(l["top"][0][0], l["top"][-1][0], 18):
		top, half = np.interp(x, *np.transpose(l["top"])), np.interp(x, *np.transpose(l["half"]))
		foot = skin_top(x, min(half, 40)) - 60
		rings.append([(x, half * math.copysign(abs(math.cos(t)) ** (2 / n), math.cos(t)), foot + (top - foot) * abs(math.sin(t)) ** (2 / n)) for t in np.linspace(0, math.pi, 25)])
	x, top = l["top"][0]
	hole = turned([(l["hole"], -1), (l["hole"], 1.5), (0, 1.5)], (x + 34, 0, top - 9), (-0.55, 0, 1), 18)
	# the dark joint where it meets the shaft's cover
	first = [np.array(p) for p in rings[0]]
	lip = loft([[p + (d, 0, 0) for p in first] for d in (-9, 1)])
	return merge(loft(rings), painted(hole, "gap"), painted(lip, "gap"))


def exhaust(l):
	# The pipe: an oval swelling aft, its floor pressed up into a tunnel over
	# the drive shaft, open at the end with a sooty inside
	def ring(section, inset):
		(x, z), half, tall, notch = section["centre"], section["half"] - inset, section["tall"] - inset, section["notch"]
		lean = math.radians(section["lean"])
		points = []
		for t in np.linspace(0, 2 * math.pi, 64, endpoint=False):
			y, h = half * math.sin(t), tall * math.cos(t)
			if h < 0:
				floor = -tall + (notch + (0 if not notch else inset)) * math.exp(-(y / l["tunnel"]) ** 4) if notch else -1e9
				h = max(h, floor) if notch else h
			points.append((x + h * math.sin(lean), y, z + h * math.cos(lean)))
		return points

	sections = l["sections"]
	fine = []
	for a, b in zip(sections, sections[1:]):
		for f in np.linspace(0, 1, 7, endpoint=False):
			g = f * f * (3 - 2 * f)
			fine.append({k: (np.asarray(a[k], float) * (1 - (f if k == "centre" else g)) + np.asarray(b[k], float) * (f if k == "centre" else g)).tolist() for k in a})
	fine.append(sections[-1])
	outer, inner = [ring(s, 0) for s in fine], [ring(s, l["wall"]) for s in fine]
	v, f = loft(outer + inner[::-1], caps=(False, False))
	paints = ["exhaust"] * ((len(outer) - 1) * 64) + ["exhaust"] * 64 + ["soot"] * ((len(inner) - 1) * 64)
	plug = loft([inner[0], inner[1]], caps=(True, True))
	weld = []
	for k in l["welds"]:
		s = fine[k]
		weld.append(painted(tube(np.array(ring(s, -1) + ring(s, -1)[:1]), 2.2, 5, caps=(False, False)), "exhaust"))
	return merge((v, f, paints), painted(plug, "soot"), *weld)


def shaft_end(l):
	# What shows under the pipe: the engine's rear flange and the shaft's joint
	x, z = l["centre"]
	return merge(
		painted(turned([(l["plate"], 0), (l["plate"], 14), (l["plate"] - 8, 18), (0, 18)], (x, 0, z), (1, 0, -0.06), 28), "steel"),
		*[painted(turned([(5, 0), (5, 7), (0, 7)], (x + 18, (l["plate"] - 14) * math.cos(a), z + (l["plate"] - 14) * math.sin(a)), (1, 0, 0), 6), "metal") for a in np.arange(8) * math.pi / 4],
		painted(rod((x + 10, 0, z), (l["reach"], 0, z - l["drop"]), l["shaft"], sides=16), "metal"),
		painted(prism([(-l["plate"] * 1.5, -l["plate"]), (l["plate"] * 1.5, -l["plate"]), (l["plate"] * 0.7, l["plate"] * 1.6), (-l["plate"] * 0.7, l["plate"] * 1.6)], 10, (x - 8, 0, z), ((0, 1, 0), (0, 0, 1), (1, 0, 0))), "gap"))


def skid(l, side):
	# One skid: tube, its socket feet, spring, handling lugs and the long step
	s = side
	path = curve([(p[0], s * p[1], p[2]) for p in l["tube"]], 44)
	out = [tube(path, l["radius"], 16)]
	# the end cap and the spring blade behind
	spring = [(p[0], s * p[1], p[2]) for p in l["spring"]["path"]]
	out.append(painted(tube(curve(spring, 10), l["spring"]["width"] / 2, 10, flat=l["spring"]["thick"] / l["spring"]["width"], up=(0, 0, 1)), "skid"))
	x, y, z = l["tube"][0]
	out.append(painted(box((x - 60, s * y, z + 14), (110, l["radius"] * 1.7, l["radius"] * 1.3), bevel=7), "metal"))
	for x in l["lugs"]:
		y, z = (np.interp(-x, *zip(*sorted((-p[0], p[k]) for p in l["tube"]))) for k in (1, 2))
		for d in (-16, 16):
			out.append(painted(prism([(-34, -10), (34, -10), (26, 40), (8, 52), (-14, 46), (-30, 18)], 6, (x, s * y + d, z + l["radius"] - 4), ((1, 0, 0), (0, 0, 1), (0, -1, 0))), "metal"))
		out.append(painted(rod((x + 4, s * y - 24, z + l["radius"] + 26), (x + 4, s * y + 24, z + l["radius"] + 26), 8, sides=8), "metal"))
	# the step: a channel, narrowing to its ends, its tread black
	t = l["step"]
	front, back = np.array(t["front"], float), np.array(t["back"], float)
	rings = {"body": [], "tread": []}
	for f in np.linspace(0, 1, 9):
		x = front[0] * (1 - f) + back[0] * f
		inner, outer, top = (front[k] * (1 - f) + back[k] * f for k in (1, 2, 3))
		deep = t["deep"]
		rings["body"].append([(x, s * inner, top), (x, s * outer, top), (x, s * (outer + 3), top - 8), (x, s * (outer - 4), top - deep), (x, s * (outer - 26), top - deep - 4), (x, s * (inner + 26), top - deep - 4), (x, s * (inner + 4), top - deep), (x, s * (inner - 3), top - 8)])
		rings["tread"].append([(x, s * (inner + 2), top + 3), (x, s * (outer - 2), top + 3), (x, s * (outer - 1), top - 2), (x, s * (inner + 1), top - 2)])
	out += [loft(rings["body"]), painted(loft(rings["tread"]), "tread")]
	# the bracket that carries its front end from the skid's upturned end
	b = l["bracket"]
	for y in b["at"]:
		out.append(plate(b["outline"], b["holes"], s * y, b["thick"]))
	# clamps where the step meets the tubes
	for x, y, z, r in l["clamps"]:
		out.append(tube([(x, s * y, z - 26), (x, s * y, z - 22), (x, s * y, z + 6), (x, s * y, z + 10)], [r + 2, r + 8, r + 8, r + 2], 16))
		for d in (-1, 1):
			out.append(painted(rod((x + d * (r + 10), s * y - 22, z - 8), (x + d * (r + 10), s * y + 22, z - 8), 6, sides=8), "metal"))
	return merge(*out)


def plate(outline, holes, y, thick):
	# A flat upright plate (x, z outline) with holes through it: its two faces
	# in triangles, a wall round the outline and one round each hole
	loops = [[tuple(q) for q in outline]] + [[tuple(q) for q in hole] for hole in holes]
	loops = [q if (signed(q) > 0) == (k == 0) else q[::-1] for k, q in enumerate(loops)]      # the holes run the other way
	p = [q for loop in loops for q in loop]
	starts = np.cumsum([0] + [len(q) for q in loops])
	# each hole joined to what is round it by a cut there and back, for the triangles only
	path = list(range(starts[1]))
	for a, b in zip(starts[1:-1], starts[2:]):
		i, j = min(((i, j) for i in range(len(path)) for j in range(a, b)), key=lambda c: (p[path[c[0]]][0] - p[c[1]][0]) ** 2 + (p[path[c[0]]][1] - p[c[1]][1]) ** 2)
		path = path[:i + 1] + list(range(j, b)) + list(range(a, j + 1)) + path[i:]
	n, faces = len(p), []
	for a, b, c in triangles(p, path):
		faces += [(a, b, c), (n + c, n + b, n + a)]
	for a, b in zip(starts, starts[1:]):
		for k in range(a, b):
			m = a + (k + 1 - a) % (b - a)
			faces.append((k, n + k, n + m, m))
	return [(x, y + d, z) for d in (-thick / 2, thick / 2) for x, z in p], faces


def triangles(p, path):
	# A flat outline, run round to the left, cut into triangles ear by ear
	path, out = list(path), []
	turn = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	while len(path) > 3:
		best = None
		for k in range(len(path)):
			i, j, m = path[k - 1], path[k], path[(k + 1) % len(path)]
			a, b, c = p[i], p[j], p[m]
			if turn(a, b, c) <= 1e-9 or any(turn(a, b, p[q]) >= 0 and turn(b, c, p[q]) >= 0 and turn(c, a, p[q]) >= 0 for q in path if p[q] not in (a, b, c)):
				continue
			long = math.dist(a, c)
			if best is None or long < best[0]:
				best = long, k, (i, j, m)
		assert best, "an outline that crosses itself"
		out.append(best[2])
		path.pop(best[1])
	return [*out, tuple(path)]


def signed(p):
	return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2


def cross_tubes(l):
	# The two bowed tubes through the belly, each foot spreading into its socket on the skid
	out = []
	for t in l["tubes"]:
		half = [tuple(p) for p in t["path"]]
		path = [(p[0], p[1], p[2]) for p in half] + [(half[-1][0], 0, half[-1][2])] + [(p[0], -p[1], p[2]) for p in half[::-1]]
		out.append(tube(curve(path, 64), t["radius"], 16))
		for s in (1, -1):
			(x, y, z), (x2, y2, z2) = half[0], half[1]
			up = unit((x2 - x, s * (y2 - y), z2 - z))
			foot = np.array((x, s * y, z), float)
			rings = []
			for h, along, side in l["socket"]:
				c = foot + up * h
				rings.append([c + (along * math.cos(a), 0, 0) + np.array((0, 1, 0)) * side * math.sin(a) for a in np.linspace(0, 2 * math.pi, 20, endpoint=False)])
			out.append(loft(rings))
			if "grip" in t:
				low, high = t["grip"]
				full = curve([(p[0], s * p[1], p[2]) for p in half], 60)
				held = full[(full[:, 2] > low) & (full[:, 2] < high)]
				if len(held) > 2:
					out.append(painted(tube(held, t["radius"] + 2, 16), "rubber"))
	return merge(*out)


def whip(l):
	foot, tip = np.array(l["foot"], float), np.array(l["tip"], float)
	d = unit(tip - foot)
	out = np.asarray(l["out"], float)
	# a tapered base leaning with the whip: half length, half width and height
	long, wide, high = l["base"]
	fore = unit(np.array((1.0, 0, 0)) - out * out[0])
	side = np.cross(out, fore)
	rings = []
	for f, w in ((-0.05, 1), (0.05, 1), (0.1, 0.93), (0.3, 0.72), (0.55, 0.44), (0.8, 0.22), (0.97, 0.13), (1, 0.08)):
		middle = foot + d * high * f
		rings.append([middle + (fore * long * math.cos(a) + side * wide * math.sin(a)) * w for a in np.linspace(0, 2 * math.pi, 28, endpoint=False)])
	return merge(loft(rings), painted(rod(foot + d * high * 0.9, tip, l["radius"], l["radius"] * 0.5, sides=8), "rubber"))


def rail(l):
	# A towel-rail aerial: a bar off the boom's side on two or more posts
	a, b = np.array(l["fore"], float), np.array(l["aft"], float)
	out = [tube(curve([a + (18, -20, 0), a, a * 0.5 + b * 0.5, b, b - (18, 20, 0)], 24), l["radius"], 8)]
	for f in l["posts"]:
		p = a * (1 - f) + b * f
		out.append(rod(p, p - (0, l["reach"], 0), l["radius"] * 0.8, l["radius"] * 1.8, sides=8))
	return merge(*out)


def mirror(l):
	# The hook's mirror: a V of two struts from the chin, the head hung at their
	# meeting; returns the struts, the head's back and its glass
	foot = np.array(l["foot"], float)
	struts = merge(*[tube(curve(p, 12), l["radius"], 8) for p in l["struts"]], *[turned([(20, 0), (20, 4), (0, 4)], p[0], unit(np.array(p[0]) - (1500, 0, 1300)), 12) for p in l["struts"]])
	n = unit(l["facing"])
	centre = np.array(l["centre"], float)
	r = l["glass"]
	arm = rod(foot, centre - n * r * 0.35, l["radius"] * 0.9, sides=8)
	back = turned([(0, -r * 0.42), (r * 0.45, -r * 0.38), (r * 0.8, -r * 0.24), (r * 1.02, -r * 0.05), (r * 1.05, 4), (r * 0.98, 6), (r * 0.98, 1)], centre, n, 28, caps=(True, False))      # down past the glass's edge
	glass = turned([(r * 0.98, 1.5), (r * 0.7, 4), (r * 0.35, 6), (0, 6.5)], centre, n, 28, caps=(False, True))
	return struts, merge(arm, painted(back, "rubber")), glass


def hook(l):
	# The cargo hook's swing: a square of padded tubes hung from the belly by
	# cables at its corners, four bowed tubes up to a plate, the hook under it
	corners = [np.array(c, float) for c in l["corners"]]
	crown = np.array(l["crown"], float)
	out = []
	for a, b in zip(corners, corners[1:] + corners[:1]):
		d = unit(b - a)
		out.append(painted(rod(a + d * 18, b - d * 18, l["pad"], sides=12), "rubber"))
	for c in corners:
		out.append(painted(box(c, (34, 34, 34), bevel=8), "metal"))
		lift = (c + crown) / 2 + (0, 0, l["bow"])
		out.append(painted(tube(curve([c, lift, crown + unit(c - crown) * 30], 12), l["tube"], 8), "metal"))
	out.append(painted(turned([(l["plate"], -5), (l["plate"], 5), (0, 5)], crown, (0, 0, 1), 20), "metal"))
	for a, b in l["cables"]:
		out.append(painted(rod(a, b, l["cable"], sides=6), "metal"))
	return merge(*out)


def hook_body(l):
	# The hook itself: joint, body, gate housing; and its beam apart
	c = np.array(l["crown"], float)
	h = l["body"]
	body = merge(
		painted(rod(c, c - (0, 0, h["drop"]), 11, sides=10), "metal"),
		painted(box(c - (0, 0, h["drop"] * 0.45), (46, 30, 36), bevel=6), "metal"),
		painted(prism([(-60, 40), (52, 46), (66, 10), (50, -46), (22, -58), (26, -30), (2, -12), (-30, -20), (-64, -8)], h["thick"], c - (0, 0, h["drop"] + 34), ((1, 0, 0), (0, 0, 1), (0, -1, 0))), "metal"),
		painted(box(c - (0, 0, h["drop"] + 14) + (-6, 0, 0), (92, h["thick"] + 26, 44), bevel=8), "lamp_body"))
	pivot = c - (0, 0, h["drop"] + 44) + (-46, 0, 0)
	beam = painted(tube(curve([pivot, pivot + (6, 0, -34), pivot + (40, 0, -50), pivot + (84, 0, -40)], 10), np.linspace(13, 7, 10), 10), "metal")
	return body, beam, pivot
