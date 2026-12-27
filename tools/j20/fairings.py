# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands proud of the skin: the blisters pressed out of it under the wing's roots, the lenses under the booms,
# the fairings over the flaps' actuators, and the two housings under the belly. Places are in the facts' frame. numpy only.
import math

import numpy as np

import airframe as shape
import mesh, surfaces

FACTS = shape.FACTS["fairings"]


def steps(knots):
	return shape.curved(knots)


def refined(part, pick, planes):
	# The faces pick(middles, normals) holds cut along planes, so that a shape can be pressed out of them.
	# planes: (function of points, values); everything in the measuring frame. A curved function can cross a face of four
	# corners more than twice and fold it, so they are cut as triangles
	from parts import back
	some, rest = mesh.chosen(part, lambda middle, normal: pick(back(middle), normal))
	for field, values in planes:
		some = triangled(some)
		done = []
		for value in values:
			low, some = mesh.clip(some, lambda v: field(back(v)) - value)
			done.append(low)
		some = mesh.joining(*done, some)
	return some, rest


def triangled(part):
	# A part with every face cut into triangles from its first corner, none without area
	out = mesh.Part()
	out.vertices = list(part.vertices)
	v = np.array(part.vertices)
	for k, f in enumerate(part.faces):
		# from the corner whose fan's smallest triangle is the largest
		def least(i):
			r = f[i:] + f[:i]
			return min(np.linalg.norm(np.cross(v[a] - v[r[0]], v[b] - v[r[0]])) for a, b in zip(r[1:], r[2:]))
		i = max(range(len(f)), key=least) if len(f) > 3 else 0
		r, flat = list(f[i:]) + list(f[:i]), list(part.flat[k][i:]) + list(part.flat[k][:i])
		for j in range(1, len(r) - 1):
			if np.linalg.norm(np.cross(v[r[j]] - v[r[0]], v[r[j + 1]] - v[r[0]])) < 1e-11:
				continue
			out.faces.append([r[0], r[j], r[j + 1]])
			out.flat.append([flat[0], flat[j], flat[j + 1]])
			for name in ("finishes", "islands", "copies", "smooth"):
				getattr(out, name).append(getattr(part, name)[k])
	return out


def pressed(part, pick, planes, move):
	# A part with the faces it picks refined and their corners moved: move(points) -> points. The cuts' corners are first
	# put into the faces beside them, and those in one place move together, so no crack opens at the region's edge
	from parts import back, metres
	some, rest = refined(part, pick, planes)
	whole = mesh.stitched(mesh.joining(rest, some))
	name = mesh.welded(whole)
	own = np.isin(name, np.unique(name[len(rest.vertices):]))
	v = np.array(whole.vertices)
	v[own] = metres(move(back(v[own])))
	whole.vertices = [tuple(map(float, q)) for q in v]
	part.__dict__.update(whole.__dict__)


def across(p):
	# How far out a place lies under the wing's root: 0 at the body's wall, 1 at the blister's outer edge
	f = FACTS["root"]
	s, z = np.clip(p[:, 0], f["outer"][0][0], f["outer"][-1][0]), np.abs(p[:, 2])
	return (z - 1.72) / (steps(f["outer"])(s) - 1.72)


def level(p):
	# The height of the blister under the wing's root: a level floor that turns up into the wing at its outer edge, and
	# behind the wheel at its inner one too
	f = FACTS["root"]
	s, z, t = p[:, 0], np.abs(p[:, 2]), across(p)
	floor = steps(f["low"])(np.clip(s, f["low"][0][0], f["low"][-1][0]))
	rise = np.clip((t - f["flat"]) / (1 - f["flat"]), 0, 1)
	high = f["base"] - (f["base"] - floor) * (1 - rise ** 2.2) ** 0.62
	inner = np.interp(s, [q[0] for q in f["inner"]], [q[1] for q in f["inner"]])
	return high + np.where(s > f["inner"][0][0], 0.9 * np.maximum(inner + 0.10 - z, 0) ** 1.6, 0)


SOFT = 0.030               # how gently the blister leaves the skin, metres either side of where they cross


def rooted(p):
	# The skin, or the blister under the wing's root where that is lower
	f = FACTS["root"]
	s, h, z, t, floor = p[:, 0], p[:, 1], np.abs(p[:, 2]), across(p), level(p)
	k = np.clip(0.5 + (h - floor) / SOFT / 2, 0, 1)
	mixed = h * (1 - k) + floor * k - SOFT * k * (1 - k)
	ends = np.clip(np.minimum(s - f["low"][0][0], f["low"][-1][0] - s) / 0.04, 0, 1) * np.clip((1.06 - t) / 0.06, 0, 1) * np.clip((z - 1.70) / 0.03, 0, 1)
	return np.stack([s, np.minimum(h, h + (mixed - h) * ends), p[:, 2]], -1)


def lens():
	# The lens under a boom, starboard, pointed ahead and behind: rings (outline to middle, round, 3) laid on the boom's
	# underside, its rim buried 3 mm in it
	f = FACTS["boom"]
	turn = np.linspace(0, 2 * math.pi, 64, endpoint=False)
	c, d = np.cos(turn), np.sin(turn)
	rings = []
	for g in (1.0, 0.985, 0.95, 0.89, 0.80, 0.69, 0.56, 0.42, 0.28, 0.14, 0.05):
		x, y = g * np.sign(c) * np.abs(c) ** (2 / 1.7), g * d           # |x|^1.7 + y^2 = 1 where g = 1
		s, z = f["middle"][0] + x * f["half"][0], f["middle"][1] + y * f["half"][1]
		skin = np.array([np.interp(q, r[:, 1], r[:, 0]) for q, r in zip(z, map(surfaces.underside, np.maximum(s, 18.43)))])
		rise = f["depth"] * np.maximum(1 - np.abs(x) ** 1.7 - y**2, 0) ** 1.35
		rings.append(np.stack([s, skin - rise + 0.003 * max(0.0, g - 0.985) / 0.015, z], -1))
	return np.array(rings)


def press(body):
	# The blisters pressed out of the body's skin under the wing's roots, both sides
	under = lambda n: n[:, 2] < 0.62
	for side in (-1, 1):
		out = lambda p, side=side: p[:, 2] * side
		pressed(body, lambda p, n: (p[:, 0] > 10.1) & (p[:, 0] < 12.7) & (out(p) > 1.60) & (out(p) < 2.62) & (p[:, 1] > -0.45) & (p[:, 1] < 0.32) & under(n),
			[(lambda p: p[:, 0], np.concatenate([np.arange(10.24, 10.6, 0.025), np.arange(10.6, 12.0, 0.05), np.arange(12.0, 12.62, 0.02)])), (across, np.concatenate([np.linspace(0, 0.6, 15), np.linspace(0.6, 1.08, 26)[1:]])), (lambda p: p[:, 1] - level(p), np.linspace(-1, 1, 7) * SOFT)], rooted)


# --- over the flaps' actuators ------------------------------------------------
def canoes():
	# {(which, "fore" or "aft"): rings}: each fairing's part under the fixed wing and the one that rides on the flap behind
	# its hinge, whose front is a drum about that hinge, held inside the first so that no gap opens as it turns
	out = {}
	for which in ("inner", "outer"):
		f = FACTS["flap"][which]
		front, aft = np.array(f["front"]), np.array(f["aft"])
		low, half = steps(f["low"]), steps(f["half"])
		y = float(front[1] + (aft[1] - front[1]) * 0.66)
		hinge = float(surfaces.along(surfaces.FLAP, y))
		high = float(surfaces.height(hinge, y)[0])
		cut = (hinge - front[0]) / (aft[0] - front[0])
		a = np.linspace(0, math.pi, 33)

		def ring(t):
			t = float(t)
			place = front + (aft - front) * t
			# its foot flares into the wing's skin, its ridge is narrow; past the foot it runs up into the wing
			w = max(float(half(t)), 0.0015)
			out = place[1] + w * np.cos(a)
			middle, thick = surfaces.height(np.full(len(a), place[0]), out)
			skin = middle - thick
			d = max(float(np.interp(place[1], out[::-1], skin[::-1])) - float(low(t)), 0.0)
			up = skin + 0.002 - (d + 0.002) * (1 - np.abs(np.cos(a)) ** 2.3) ** 2
			q = np.stack([np.full(len(a), place[0]), up, out], -1)
			return np.concatenate([[q[0] + [0, 0.035, 0]], q, [q[-1] + [0, 0.035, 0]]])

		fore = [ring(t) for t in np.concatenate([[0.0, 0.006, 0.015, 0.03, 0.05, 0.08], np.linspace(0.12, cut - 0.004, 17)])]
		out[which, "fore"] = np.array(fore)
		drum = []
		deep = high - float(low(cut))
		for turn in np.linspace(0.62, 0.0, 9):
			q = ring(cut)
			q[:, 1] = high + (q[:, 1] - high) * math.cos(turn) * 0.965
			q[:, 0] = hinge - deep * math.sin(turn) * 0.965 * np.clip((high - q[:, 1]) / (deep * math.cos(turn) * 0.965), 0, 1)
			q[:, 2] = y + (q[:, 2] - y) * 0.965
			drum.append(q)
		out[which, "aft"] = np.array(drum + [ring(t) for t in np.concatenate([[cut + 0.004], np.linspace(cut + 0.02, 0.93, 11), [0.955, 0.975, 0.99, 1.0]])])
	return out


# --- under the belly ----------------------------------------------------------
def pod(part):
	# The faceted housing to starboard: a window ahead and one behind, each set back in its facet, whose ends slope to the skin
	from parts import flat
	f = FACTS["pod"]
	z, tips, corners, foot, crest, (ridge, low), level = (f[k] for k in ("middle", "tips", "corners", "half", "crest", "ridge", "corner"))
	point, inside = np.array([ridge, low, z]), np.array([ridge, -0.9, z])
	corner = {(k, j): np.array([s + (ridge - s) * 0.08, level, z + j * crest]) for k, s in enumerate(corners) for j in (-1, 1)}
	sunk = {(k, j): np.array([s, -1.0, z + j * foot]) for k, s in enumerate(corners) for j in (-1, 1)}
	for k, finish in enumerate(("amber", "red")):
		ahead = np.sign(tips[k] - ridge)
		along = np.array([corners[k] - ridge, level - low, 0])
		along /= np.linalg.norm(along)
		neck = point + along * (abs(tips[k] - ridge) - f["end"])
		tip = np.array([tips[k], f["skin"][k] + 0.006, z])
		facet = [neck, corner[k, 1], point, corner[k, -1]]
		n = np.cross(along, [0, 0, 1.0])
		n *= np.sign(n @ (point - inside))
		middle, long, wide = f["windows"][k]
		c, across = point + along * middle, np.array([0, 0, 1.0])
		four = [c + along * long, c + across * wide, c - along * long, c - across * wide]
		ring = [p + (q - p) * t for h, p in enumerate(four) for q, t in ((four[h - 1], 0.16), (four[h - 1], 0.05), (four[(h + 1) % 4], 0.05), (four[(h + 1) % 4], 0.16))]
		back = [c + (q - c) * 0.93 - n * f["depth"] for q in ring]
		for h in range(16):
			m, one, two = (h + 1) % 16, facet[h // 4], facet[(h + 1) % 16 // 4]
			flat(part, f"pod_{k}.rim.{h}", [one, ring[m], ring[h]] if one is two else [one, two, ring[m], ring[h]], "skin", n)
			flat(part, f"pod_{k}.reveal.{h}", [ring[h], ring[m], back[m], back[h]], "skin", c - ring[h] + n * 0.01)
		flat(part, f"pod_{k}.glass", back, f"glass_{finish}", n)
		for j in (-1, 1):
			flat(part, f"pod_end_{j}_{k}", [corner[k, j], tip, neck], "skin", n + [ahead * 0.5, 0, j * 0.3])
			flat(part, f"pod_cheek_{j}_{k}", [corner[k, j], sunk[k, j], tip], "skin", [ahead * 0.8, 0, j * 1.0])
	for j in (-1, 1):
		a, b = corner[0, j], corner[1, j]
		flat(part, f"pod_side_{j}", [a, b, point], "skin", [0, -1, j * 0.3])
		flat(part, f"pod_wall_{j}", [sunk[0, j], sunk[1, j], b, a], "skin", [0, 0, j])


def post(part):
	# The six-sided box to port
	from parts import metres
	f = FACTS["post"]
	(s, z), (a, b), k = f["middle"], f["half"], f["shoulder"]
	line = [(s - a, 0), (s - k, b), (s + k, b), (s + a, 0), (s + k, -b), (s - k, -b)]
	rings = np.array([[[x, h, -(z + y * grow)] for x, y in line] for h, grow in ((-0.95, 1.0), (f["low"] + 0.006, 1.0), (f["low"], 0.94))])
	mesh.loft(part, "post", metres(rings), "skin", closed=True, smooth=False)
	mesh.cap(part, "post.foot", metres(rings[-1]), "skin", metres(rings[0].mean(0)))
	mesh.cap(part, "post.head", metres(rings[0]), "skin", metres(rings[-1].mean(0)))
