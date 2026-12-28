# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35C's wing fold: the two open ends of the wing where it parts, and the row of drums between them that turns the outer panel, with
# the lugs, the locking pins and the gearbox (facts.json `joints.fold`). Port side, in the measuring frame. numpy only.
import numpy as np

import airframe
from solids import across, alike, beam, box, closed, eared, hose, plate, quads, real, round_, triangles, tube, unit

X, Y, Z = np.eye(3)


def pocket(grid, last, deep, thick):
	# A panel's open end: (its lip, its walls and back), looking out of the opening. `last` says which of the grid's ends; `deep` goes into the panel
	rows = np.roll(grid[::-1] if last else grid, 4, 1)        # inward from the opening, so that a point and its mirror in the list stand over one another
	n = rows.shape[1] // 2
	r = rows[0]

	def drawn(ring):        # a ring of the panel's, held inside its skin
		top, low = ring[:n], ring[::-1][:n]
		middle = (ring[:, 0].min() + ring[:, 0].max()) / 2
		inset = np.minimum(thick, np.abs(top[:, 2] - low[:, 2]) * 0.3)[:, None] * Z
		up = np.where((top[:, 2] > low[:, 2])[:, None], 1, -1)
		p = np.concatenate([top - inset * up, (low + inset * up)[::-1]])
		p[:, 0] = middle + (p[:, 0] - middle) * (1 - 0.5 / (ring[:, 0].max() - middle))
		return p

	into = np.abs(rows[..., 1] - r[:, 1])        # each line of the panel followed in as far as the pocket is deep, for its edges sweep
	inner, back = drawn(r), drawn(np.array([[np.interp(deep, into[:, k], rows[:, k, a]) for a in range(3)] for k in range(2 * n)]))
	heart = lambda c: np.stack([c[:, 0].clip(inner[:, 0].min() + 3, inner[:, 0].max() - 3), np.full(len(c), (inner[:, 1].mean() + back[:, 1].mean()) / 2), np.interp(c[:, 0], np.sort(inner[:, 0]), inner[np.argsort(inner[:, 0]), 2])], 1)
	ring = lambda p, q: real(quads(p, np.roll(p, -1, 0), np.roll(q, -1, 0), q))
	lip, wall = ring(r, inner), ring(inner, back)
	end = capped(back)
	way = 1.0 if last else -1.0        # the opening looks outboard, or inboard
	lip = alike(lip, facing(lip, lambda c: c + Y * way * 50))
	return lip, np.concatenate([alike(wall, facing(wall, heart)), facing(end, lambda c: c + Y * way * 50)])


def facing(t, toward):
	n, c = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), t.mean(1)
	return np.where(((n * (toward(c) - c)).sum(1) < 0)[:, None, None], t[:, ::-1], t)


def capped(ring):
	# A panel's section filled in, hollow where the flap's nose lies in it
	return real(ring[eared(ring[:, [0, 2]])])


def skins(grid, last):
	# A panel's skin with its other end shut and this one left open
	sides, end = triangles(grid, True), capped(grid[0 if last else -1])
	sides = sides if (np.cross(sides[:, 0], sides[:, 1]) * sides[:, 2]).sum() > 0 else sides[:, ::-1]
	return np.concatenate([sides, facing(end, lambda c: c + Y * (-50 if last else 50))])


def drums(f):
	# What stands between the panels: ({finish: solids} fixed to the wing that stays, the same on the panel that folds)
	m, (o, along, _) = f["drums"], airframe.creased()
	d = along if along[0] > 0 else -along
	on = lambda s, y=0.0, z=0.0: o + d * ((s - o[0]) / d[0]) + Y * y + Z * z
	r, fixed, moving = m["radius"], {"white": [], "steel": [], "hose": [], "dark": []}, {"white": [], "steel": []}
	floor = np.linspace(*f["span"], 40)
	pin = float((airframe.Panel("wing").skins(floor, np.full(40, 179.0))[1] - on(floor[:, None])[:, 2]).max()) + m["clear"]        # how far under the drums the pins run, clear of the skin
	for low, high in m["banks"]:
		count = m["count"]
		pitch = (high - low) / count
		fixed["white"].append(round_(on(low), d, [(0, r * 0.8), (0.15, r), (high - low - 0.15, r), (high - low, r * 0.8)], 32))
		for k in range(count):
			s = low + pitch * (k + 0.5)
			fixed["white"].append(round_(on(s - pitch * 0.18), d, [(0, r), (0.06, r + 0.09), (pitch * 0.36 - 0.06, r + 0.09), (pitch * 0.36, r)], 32))
			for side in (-1, 1):        # a pair of lugs to each drum, down to the pin
				at = on(s + side * pitch * 0.2)
				arm = [(0.95, -0.3), (0.9, -1.0), (0.4, pin + 0.6), (0.05, pin - 0.36), (-0.4, pin - 0.46), (-0.92, pin - 0.1), (-0.98, pin + 0.4), (-0.98, -0.9), (-0.8, -0.3)]
				fixed["white"].append(plate(at, Y, Z, arm, 0.3, bevel=0.05))
			fixed["steel"].append(round_(on(s - pitch * 0.5 + 0.15, -0.45, pin), d, [(0, 0.2), (0, 0.45), (0.25, 0.45), (0.25, 0.2)], 16))
			reach = f["deep"] - 0.4
			moving["white"].append(plate(on(s + pitch * 0.5) if k < count - 1 else on(high - 0.35), Y, Z, [(1.22, -0.8), (reach, -1.1), (reach, 0.8), (1.22, 0.8)], 0.45, bevel=0.06))
		fixed["steel"].append(tube(on(low + 0.2, -0.45, pin), on(high - 0.2, -0.45, pin), 0.25, bevel=0.05))
	(a, b), (c, e) = m["banks"]
	body, half = m["gearbox"], m["gearbox"][1] - m["gearbox"][0]
	fixed["white"] += [tube(on(b - 0.1), on(c + 0.1), r * 0.8, n=28), box(on(sum(body) / 2, -0.1, -0.2), d, Y, (half, 2.1, 2.2), 0.15)]
	for s in (b + 0.9, c - 0.9):        # the couplings' clamps
		fixed["steel"] += [round_(on(s - w), d, [(0, r * 0.8), (0, r * 0.8 + 0.22), (0.22, r * 0.8 + 0.22), (0.22, r * 0.8)], 28) for w in (0.35, -0.13)]
	fixed["steel"] += [tube(on(s, 0.5, -1.25), on(s, 0.5, -1.55), 0.26, n=10) for s in (body[0] + 0.8, body[1] - 0.8)]
	for y, z in ((0.15, -1.75), (-0.45, -1.95)):        # the wiring that crosses under the gearbox and runs out along it
		fixed["white"].append(hose([on(b + 0.3, y, z - 0.35), on(b + 1.8, y, z - 0.3), on(body[0] + half * 0.3, y, z), on(body[1] - half * 0.2, y, z), on(c - 1.6, y, z - 0.35), on(c - 0.2, y, z - 0.4)], 0.26))
	fixed["steel"] += [tube(on(s, -0.15, -2.0), on(s + 0.4, -0.15, -2.0), 0.62, n=16) for s in (body[0] - 0.9, body[1] + 0.6)]
	for y, z in ((-0.2, -0.9), (0.4, -1.8)):        # pipes in the rear end's gap
		fixed["steel"].append(tube(on(e + 0.1, y, z), on(f["span"][1] + 1.2, y - 1.4, z + 1.0), 0.22, n=10))
	return fixed, moving


def panels(inner, outer):
	# The two parts of the wing as the build's items, opened where they meet
	f = airframe.FACTS["joints"]["fold"]
	fixed, moving = drums(f)
	out = {}
	for name, grid, last, more in (("wing_inner", inner, True, fixed), ("wing_outer", outer, False, moving)):
		lip, walls = pocket(grid, last, f["deep"], f["skin"])
		out[name] = [(skins(grid, last), "skin"), (np.concatenate([lip, walls, *more["white"]]), "white")] + [(np.concatenate(v), k) for k, v in more.items() if k != "white" and v]
	return out
