# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.

# The antenna house on the starboard deck edge aft of the island
# (layout.antenna_house), as parts for build.shape() in the ship's frame
# (x forward, y up, z starboard, metres): a tall plain house on the deck, a
# railed platform on its roof carried outboard over the ship's side on two
# pierced brackets, a drum, a radome on its plinth and a leaning whip on the
# platform, and under the house the wall that closes the gallery below the
# deck's edge, two slots through it. Plain Python, so it is tested without
# Blender.

import math

from mast import GREY, post, railing, rod, solid


def level(outline, y):
	return [[x, y, z] for x, z in outline]


def rounded(corners, radius, steps=4):
	# A polygon's corners, each a point [u, v], or [u, v, radius] for one of
	# its own, rounded off
	out = []
	n = len(corners)
	for i, corner in enumerate(corners):
		r = corner[2] if len(corner) > 2 else radius
		p, a, b = corner[:2], corners[i - 1][:2], corners[(i + 1) % n][:2]
		if r <= 0:
			out.append(list(p))
			continue
		u = [(a[k] - p[k]) / math.dist(a, p) for k in (0, 1)]
		w = [(b[k] - p[k]) / math.dist(b, p) for k in (0, 1)]
		half = math.acos(max(-1.0, min(1.0, u[0] * w[0] + u[1] * w[1]))) / 2
		along = r / math.tan(half)
		assert along < min(math.dist(a, p), math.dist(b, p)) / 1.999, f"corner {i} has no room for a radius of {r}"
		middle = [u[k] + w[k] for k in (0, 1)]
		size = math.hypot(*middle)
		centre = [p[k] + middle[k] / size * r / math.sin(half) for k in (0, 1)]
		start = math.atan2(p[1] + u[1] * along - centre[1], p[0] + u[0] * along - centre[0])
		end = math.atan2(p[1] + w[1] * along - centre[1], p[0] + w[0] * along - centre[0])
		turn = (end - start + math.pi) % (2 * math.pi) - math.pi
		out += [[centre[0] + r * math.cos(start + turn * k / steps), centre[1] + r * math.sin(start + turn * k / steps)] for k in range(steps + 1)]
	return out


def pierced(origin, across, points, holes, thickness, paint=GREY):
	# An upright plate, its outline [out, y] along `across` from `origin`
	# (plans [x, z]), centred on that plane, with holes through it
	return {"kind": "pierced", "origin": list(origin), "across": list(across), "points": points, "holes": holes, "thickness": thickness, "paint": paint}


def box(x, y, z, paint=GREY):
	# A box from its extents
	return solid([[[x[0], h, z[0]], [x[1], h, z[0]], [x[1], h, z[1]], [x[0], h, z[1]]] for h in y], paint)


def house(h, deck):
	# The house, its forward end leaning out toward its foot
	return [solid([level(h["foot"], deck), level(h["head"], h["top"])], GREY)]


def platform(p):
	# The platform: a deck with a coaming round it, railed all round
	outline, top, thick = p["outline"], p["top"], p["thickness"]
	parts = [solid([level(outline, top - thick), level(outline, top)], GREY)]
	inside = p["railing"]
	parts.append(railing([[x, top, z] for x, z in inside + inside[:1]], p["height"], p["posts"]))
	return parts


def brackets(b, wall, under):
	# Two pierced plates carrying the platform, each a post down the wall and a
	# diagonal, and the beam that joins their outer ends
	parts = []
	for x0, x1 in b["x"]:
		outline = [[z, min(y, under)] for z, y in b["outline"]]
		parts.append(pierced([(x0 + x1) / 2, 0.0], [0, 1], outline, [rounded(b["hole"], b["radius"])], x1 - x0))
	beam = b["beam"]
	parts.append(box([b["x"][0][1], b["x"][1][0]], [beam["bottom"], under], [beam["z"] - beam["thickness"], beam["z"]]))
	return parts


def drum(d, floor):
	# The flat-topped drum: straight sides, rounded corners, a lid and a foot
	(x, z), (a, b) = d["centre"], [s / 2 for s in d["size"]]
	plan = lambda grow: [[x + u, z + v] for u, v in rounded([[-a - grow, -b - grow], [a + grow, -b - grow], [a + grow, b + grow], [-a - grow, b + grow]], d["radius"] + grow, 5)]
	h = floor + d["height"]
	return [solid([level(plan(0.03), floor), level(plan(0.03), floor + 0.08), level(plan(0), floor + 0.08), level(plan(0), h - 0.1),
		level(plan(0.025), h - 0.1), level(plan(0.025), h - 0.02), level(plan(0.0), h)], GREY)]


def radome(d, floor):
	# A plinth, the ring its radome bolts to, and the radome, widest at its belt
	x, z = d["centre"]
	neck, belt, top = (floor + d[k] for k in ("neck", "belt", "top"))
	r, wide = d["plinth"], d["radius"]
	profile = [[floor, r + 0.04], [floor + 0.05, r + 0.04], [floor + 0.05, r], [neck - 0.06, r], [neck - 0.06, r + 0.035], [neck, r + 0.035], [neck, r - 0.02]]
	profile += [[neck + (belt - neck) * t, r - 0.02 + (wide - r + 0.02) * math.sin(math.pi / 2 * t) ** 1.1] for t in (0.2, 0.4, 0.6, 0.8, 1.0)]
	profile += [[belt + (top - belt) * math.sin(math.radians(a)), wide * math.cos(math.radians(a))] for a in (12, 24, 36, 48, 60, 72, 82)] + [[top, 0.0]]
	parts = [{"kind": "lathe", "centre": [x, z], "profile": [[round(y, 4), round(w, 4)] for y, w in profile], "radome": neck, "segments": 40, "paint": GREY}]
	if "ring" in d:
		# the life ring on the plinth's side
		a = math.radians(d["ring"]["bearing"])
		out = [math.cos(a), 0.0, math.sin(a)]
		parts.append({"kind": "ring", "centre": [x + out[0] * r, floor + d["ring"]["height"], z + out[2] * r], "facing": out, "outer": 0.38, "inner": 0.23,
			"thickness": 0.1, "segments": 20, "paint": d["ring"]["paint"]})
	return parts


def whip(w, floor):
	# A whip on a tilted foot, its lower half stouter
	foot, tip = w["foot"], w["tip"]
	at = lambda t: [a + (b - a) * t for a, b in zip(foot, tip)]
	x, y, z = foot
	return [box([x - 0.3, x + 0.3], [floor, floor + 0.12], [z - 0.75, z + 0.25]),
		solid([[[x - 0.16, floor + 0.12, z - 0.65], [x + 0.16, floor + 0.12, z - 0.65], [x + 0.16, floor + 0.12, z + 0.1], [x - 0.16, floor + 0.12, z + 0.1]],
			[[x - 0.1, y + 0.08, z - 0.12], [x + 0.1, y + 0.08, z - 0.12], [x + 0.1, y - 0.02, z + 0.06], [x - 0.1, y - 0.02, z + 0.06]]], GREY),
		rod(at(-0.02), at(0.08), 0.085, GREY, 10), rod(at(0.06), at(w["step"]), 0.05, "dark"), rod(at(w["step"] - 0.01), tip, 0.028, "dark", 6)]


def wall(w, deck):
	# The wall under the house, outboard of the gallery below the deck's edge,
	# two slots through it into the dark behind, and its two ends in to the ship
	(x0, x1), bottom, z, inboard, t = w["x"], w["bottom"], w["z"], w["inboard"], w["thickness"]
	parts = [pierced([0.0, z - t / 2], [1, 0], [[x0, bottom], [x1, bottom], [x1, deck], [x0, deck]],
		[rounded([[a, s[0]], [b, s[0]], [b, s[1]], [a, s[1]]], w["radius"]) for a, b in w["slots"] for s in [w["slot"]]], t)]
	# each end a little within the wall's own, and the dark between them into
	# both, so no two lie edge on edge
	parts += [box([a, a + t], [bottom + 0.01, deck - 0.01], [inboard, z - t / 2]) for a in (x0 + 0.01, x1 - t - 0.01)]
	parts.append(box([x0 + t / 2, x1 - t / 2], [bottom + 0.02, deck - 0.02], [inboard + 0.02, z - t - w["depth"]], "dark"))
	return parts


def fittings(h):
	# What stands on the house's walls: a conduit up its inboard face, a flood
	parts = []
	for f in h.get("fittings", []):
		if f["kind"] == "conduit":
			(x, z), (y0, y1) = f["at"], f["y"]
			parts.append(rod([x, y0, z], [x, y1, z], f["radius"], f.get("paint", GREY)))
		else:
			parts.append(f)
	return parts


def antenna_house(h, deck):
	top = h["platform"]["top"]
	under = top - h["platform"]["thickness"]
	return house(h["house"], deck) + platform(h["platform"]) + brackets(h["brackets"], h["wall"], under) + drum(h["drum"], top) + radome(h["dome"], top) \
		+ whip(h["whip"], top) + wall(h["wall"], deck) + fittings(h) + [post(*p, GREY) for p in h.get("posts", [])]
