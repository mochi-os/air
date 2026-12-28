# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10C's skin round the cockpit, one outline round hull and glass together with the hollow between them filled, so that
# no two skins cross where the glass stands on the hull; and what is cut from it: the flat front pane and the two side
# windows in their fixed frame, whose posts run straight and flat beside it, and the canopy, which is all that lies over its
# seam: the glass and the painted fairing it stands in, hinged at its tail. FS, BL, WL in inches, as exterior.py. Outlines are facts.json's `canopy`: the seam, the glass and the
# side windows seen from the side (FS, WL), the front pane from above (FS, BL).
import numpy as np

import airframe
import mesh
import rig

FACTS = airframe.FACTS["canopy"]
hull, glass = airframe.Skin("body"), airframe.Skin("glass")
FIRST, LAST = airframe.BODY["glass"]
FOOT = 206.0  # as far aft as the windscreen's posts die away into the nose, where the rings are close
GRAIN = 0.8   # inches between the skin's columns, from the hull's shoulder up
PROUD = 0.3   # inches off the hull at which the windscreen's frame begins
FINE = 3      # points more a cut takes across each face, so that the frames' edges curve


def cornered(points, cut):
	"""An outline with its corners rounded, each over `cut` inches of its sides or as much as they have; one cut or one a corner."""
	p = np.asarray(points, float)
	cut = np.broadcast_to(np.asarray(cut, float), len(p))
	out = []
	for i, at in enumerate(p):
		a, b = p[i - 1] - at, p[(i + 1) % len(p)] - at
		la, lb = np.hypot(*a), np.hypot(*b)
		k = min(cut[i], la * 0.48, lb * 0.48)
		one, two = at + a / la * k, at + b / lb * k
		for t in np.linspace(0, 1, 7):
			out.append((1 - t) ** 2 * one + 2 * t * (1 - t) * at + t * t * two)
	return np.array(out)


SEAM, PANE, SIDE, FRONT = (cornered(FACTS[n]["at"], FACTS[n]["round"]) for n in ("seam", "glass", "side", "front"))
aside = lambda outline: lambda p: mesh.distance(p[:, [0, 2]], outline)
above = lambda outline: lambda p: mesh.distance(p[:, [0, 1]], outline)
post = airframe.curved(np.array(FACTS["post"]["at"], float))


def crest(s, w):
	"""What a ring of the glass is raised by, so that the windscreen's crown runs straight; its sides stay."""
	f = FACTS["front"]["crest"]
	(s0, w0), (s1, w1) = f["line"]
	if not f["over"][0][0] < s < f["over"][-1][0]:
		return np.zeros(len(w))
	top = w.max()
	on = w0 + (s - s0) * (w1 - w0) / (s1 - s0) - top if s < s1 else float(RISE(s))
	k = np.clip((top - w) / 9, 0, 1)
	return on * float(np.interp(s, *np.array(f["over"][:2]).T)) * (1 - k * k * (3 - 2 * k))


def flattened(g):
	"""The windscreen's sections (rings of FS, BL, WL from the crown down) made flat across the front pane and its posts, and
	eased into the glass beside them and the arch behind."""
	f, out = FACTS["post"], np.array(g, float)
	ease = lambda k: (lambda u: u * u * (3 - 2 * u))(np.clip(k, 0, 1))
	for i, ring in enumerate(out):
		s, b, w = ring[0, 0], np.abs(ring[:, 1]), ring[:, 2] + crest(ring[0, 0], ring[:, 2])
		out[i, :, 2] = w
		if s > f["arch"][1]:
			continue
		top, edge = w.max(), float(post(s))
		flat = top - np.interp(b, [0, f["flat"], edge, edge + 6], [0, f["drop"][0], f["drop"][1], f["drop"][1] + 6 * (f["drop"][1] - f["drop"][0]) / (edge - f["flat"])])
		k = (1 - ease((b - edge) / 4)) * (1 - ease((s - f["arch"][0]) / (f["arch"][1] - f["arch"][0])))
		k = k * (1 - ease((top - w - 3.2) / 2.3)) * ease((s - FIRST) / 2.5)        # only the section's top: its sides stand upright
		out[i, :, 2] = w + (np.maximum(flat, w) - w) * k
	return out


def within(skin, p, first=-1e9, last=1e9):
	"""How far each point lies from a skin's section at its own station, below zero inside it. For points lying in rings."""
	out, s = np.full(len(p), 9.0), np.round(p[:, 0], 6)
	for u in np.unique(s[(s >= first) & (s <= last)]):
		out[s == u] = mesh.distance(p[s == u][:, 1:], whole(skin.half(float(u), 12, 8)))
	return out


whole = lambda half: np.concatenate([half, half[::-1] * [-1, 1]])     # a half section with its mirror image
RAYS = 241      # places round each section's upper half, from which its columns are taken


def struck(outline, way):
	"""How far along each way from the origin a closed outline round it, or partly round it, is last crossed; 0 where it is not."""
	q = np.roll(outline, -1, 0)
	d = q - outline
	cross = lambda a, b: a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
	w = way[:, None]
	slant = cross(w, d[None])
	slant = np.where(np.abs(slant) < 1e-12, 1e-12, slant)
	r, t = cross(outline[None], d[None]) / slant, cross(outline[None], w) / slant
	return np.where((r > 0) & (t >= 0) & (t <= 1), r, 0).max(1)


def eased(p, reach):
	"""A half section with its corners rounded, each place by a mean of what lies within about its own reach; the crown's far side is the mirror."""
	q = np.concatenate([p, p[-2::-1] * [-1, 1]])
	d = np.hypot(*np.diff(q, axis=0).T)
	at, wide = np.concatenate([[0], np.cumsum(d)]), (np.append(d, 0) + np.insert(d, 0, 0)) / 2
	reach = np.minimum(reach, at[:len(p)] / 3)      # none at the shoulder, where the hull's own columns take over
	w = np.exp(-((at[:len(p), None] - at[None]) / np.maximum(reach, 1e-3)[:, None]) ** 2 / 2) * wide
	out = np.where(reach[:, None] > 0.02, w @ q / np.maximum(w.sum(1), 1e-12)[:, None], p)
	out[-1, 0] = 0
	return out


def section(s, count):
	"""The upper half of the skin at a station, from the hull's shoulder over to the crown: `count` columns of BL, WL, closest
	together where the glass stands on the hull. A hollow between the two is filled in a curve that meets both."""
	h = hull.half(s, 12, 8)
	shoulder, side = (airframe.column("body", n, 12, 8) for n in ("shoulder", "side"))
	p, dense = h[shoulder:], np.ones(len(h) - shoulder)
	if FIRST <= s <= FACTS["fill"][-1][0]:
		last, hollow = min(s, LAST - 0.5), float(FILL(s))
		g = flattened(np.insert(glass.half(last, 24, 24), 0, last, axis=1)[None])[0][:, 1:]
		g = g - [0, (float(CROWN(LAST - 3.5)) - float(CROWN(LAST - 0.5))) / 3 * (s - last)]       # past its end the hump goes on down
		middle, turn = np.array([0, h[shoulder, 1]]), np.linspace(np.pi / 2, 0, RAYS)
		way = np.column_stack([np.sin(turn), np.cos(turn)])
		skins = whole(np.concatenate([[middle - [0, 30]], h[side:]])), whole(g)

		r = np.max([struck(x - middle, way) for x in skins], axis=0)      # to the outer of the two, then on by what fills the hollow
		p = np.insert(middle + way * r[:, None], 0, s, axis=1)
		fill = np.clip(0.8 * np.minimum.reduce([aside(PANE)(p), aside(SIDE)(p), above(FRONT)(p)]), 0.01, hollow)

		def off(r):
			a, b = (mesh.distance(middle + way * r[:, None], x) for x in skins)
			return np.minimum(a, b) - np.maximum(fill - np.abs(a - b), 0) ** 2 / fill / 4, a - b

		one, now = r, off(r)[0]
		two = r - now
		for _ in range(5):
			then, now = now, off(two)[0]
			step = np.where(np.abs(now - then) > 1e-9, (two - one) / np.where(np.abs(now - then) > 1e-9, now - then, 1), 1)
			one, two = two, two - now * np.clip(step, 0.5, 4)
		p = middle + way * two[:, None]
		clear = np.minimum.reduce([aside(PANE)(np.insert(p, 0, s, axis=1)), aside(SIDE)(np.insert(p, 0, s, axis=1)), above(FRONT)(np.insert(p, 0, s, axis=1))])
		p = eased(p, np.clip(0.2 + 0.45 * clear, 0, 0.42 * hollow))
		dense = 1 + 2.4 * np.exp(-(off(two)[1] / 1.8) ** 2)
	run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T) * (dense[1:] + dense[:-1]) / 2)])
	even = np.linspace(0, run[-1], count)
	return np.column_stack([np.interp(even, run, p[:, k]) for k in (0, 1)])


RISE = airframe.curved(np.array(FACTS["front"]["crest"]["rise"], float))
FILL = airframe.curved(np.array(FACTS["fill"], float))      # how deep the hollow is filled along the body
CROWN = lambda s: glass.half(float(s), 12, 8)[-1, 1]


def grid(stations):
	"""The starboard half of the skin between the nose's and the middle's: (stations, columns, 3) as FS, BL, WL."""
	s = np.asarray(stations, float)
	low = hull.even(s, 1.3)[..., [0, 2, 1]]
	shoulder = int(np.argmin(np.abs(low[len(s) // 2] - np.insert(hull.half(s[len(s) // 2], 12, 8)[airframe.column("body", "shoulder", 12, 8)], 0, s[len(s) // 2])).sum(1)))
	count = int(np.ceil(FACTS["girth"] / GRAIN))
	return np.concatenate([low[:, :shoulder], np.array([np.insert(section(float(x), count), 0, x, axis=1) for x in s])], 1)


def stations(first, last):
	"""Rings from the nose's skin to the middle's, close where the glass comes out of the hull and goes back in."""
	even = lambda a, b, step: np.linspace(a, b, int(np.ceil((b - a) / step)) + 1)
	ends = FIRST + 8 * np.linspace(0, 1, 20) ** 1.5, LAST - 10 * np.linspace(1, 0, 14) ** 2
	return np.concatenate([even(first, FIRST, 1.8)[:-1], ends[0][:-1], even(FIRST + 8, FOOT, 0.6)[:-1], even(FOOT, LAST - 10, 1.3)[:-1], ends[1][:-1], even(LAST, last, 1.8)])


def fit(m, skin):
	"""The canopy, the windscreen and their windows cut from the skin; what is left of it, with a wall down round the opening's edge."""
	lid, fore = mesh.clip(skin, aside(SEAM), FINE)
	# the canopy
	pane, frame = mesh.clip(lid, aside(PANE), FINE)
	pane.finishes = ["glass"] * len(pane.faces)
	pane.islands = ["canopy." + i for i in pane.islands]
	h, w = FACTS["hinge"]
	m.joint("canopy", (h, 0, w), None, "rotate", (0, 1, 0), "canopy", rig.eased(np.radians(FACTS["opens"])))
	m.add("canopy", pane)
	m.add("canopy", mesh.thick(frame, "canopy.frame", FACTS["deep"], "frame", "seal"))
	# the windscreen: what stands proud of the hull ahead of the seam
	ahead, rest = mesh.chosen(fore, lambda c, n: (c[:, 0] > FIRST) & (c[:, 0] < 250) & (c[:, 2] > 112))
	screen, low = mesh.clip(ahead, lambda p: np.minimum(PROUD - within(hull, p, FIRST, 250), aside(SIDE)(p) - 0.4))
	fore, screen = mesh.joining(rest, low), mesh.clip(screen, above(FRONT), FINE)[1]
	some, rest = mesh.clip(screen, lambda p: post(p[:, 0]) - np.abs(p[:, 1]))       # what lies outboard of the posts
	side, some = mesh.clip(some, aside(SIDE), FINE)
	screen = mesh.stitched(mesh.joining(some, rest))      # a window's corner on the posts' line, in both sides of it
	side.finishes = ["windscreen"] * len(side.faces)
	side.islands = ["window." + i for i in side.islands]
	screen.islands = ["windscreen." + i for i in screen.islands]
	m.add("airframe", side)
	m.add("airframe", mesh.thick(screen, "windscreen.frame", 1.6, "frame", "seal"))
	# the front pane lies flat under its hole's edge, and the hull runs down to its foot
	(s0, w0), (s1, w1) = FACTS["front"]["plane"]
	on = lambda p: w0 + (p[:, 0] - s0) * (w1 - w0) / (s1 - s0)
	mid = FRONT.mean(0)
	flat = mid + (FRONT - mid) * 1.015
	m.cap("airframe", "windscreen.pane", np.column_stack([flat, on(flat)]), "windscreen", (mid[0], 0, 100))
	near, far = FACTS["front"]["strip"]
	for word, side in (("left", -1), ("right", 1)):      # the pale strip down each side of the pane
		edge = np.array([q for q in FRONT if q[1] * side > 3 and q[0] > FRONT[:, 0].min() + 0.3])
		edge = edge[np.argsort(edge[:, 0])]
		run = np.gradient(edge, axis=0)
		way = np.column_stack([run[:, 1], -run[:, 0]]) * side
		way /= np.linalg.norm(way, axis=1)[:, None]
		q = [edge + way * r for r in (near, far)]
		for name, high, finish, up in (("", 0.03, "white", 1), (".back", 0.015, "seal", -1)):      # its back shows through the glass across from it, dark as the frame's
			m.loft("airframe", "windscreen.strip." + word + name, np.array([np.column_stack([a, on(a) + high]) for a in q]), finish, facing=(0, 0, up), smooth=False)
	foot = np.array([[FRONT[:, 0].min(), y] for y in np.linspace(-5.45, 5.45, 25)])
	over = hull.half(float(foot[0, 0]), 12, 8)
	over = over[over[:, 0].argmax():][::-1]      # the hull's top alone: read over the whole section, the wall ran down to the belly and out through it
	crown = np.interp(np.abs(foot[:, 1]), over[:, 0], over[:, 1])
	m.loft("airframe", "windscreen.foot", np.array([np.column_stack([foot, crown]), np.column_stack([foot, on(foot) - 0.3])]), "paint", facing=(1, 0, 0), smooth=False)
	# a wall down round what is left of the opening
	v = np.array(fore.vertices)
	at = np.abs(aside(SEAM)(v)) < 1e-4
	for i, (chain, closed) in enumerate(mesh.rims(fore)):
		run = []
		for k in [*chain, None]:
			if k is not None and at[k]:
				run.append(k)
				continue
			if len(run) > 3:
				top = v[run]
				m.loft("airframe", f"sill.{i}.{run[0]}", np.array([top, top * [1, 0.93, 1] - [0, 0, 2.4]]), "frame", inside=(280, 0, 122), inward=True, smooth=False)
			run = []
	return fore
