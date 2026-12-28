# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's outer pylon and the Sidewinder rail under it (facts.json `pylon`): a part of their own the engine draws with a missile's
# place, riding on the wing. The rail is one slab, hung canted: `down` runs from its top edge toward the missile, `out` across it.
import numpy as np

import airframe
from solids import closed, mirrored, quads, real, unit

F = airframe.FACTS["pylon"]
L = F["rail"]
CANT, PITCH = np.radians(L["cant"]), np.radians(L["pitch"])
AFT = np.array([np.cos(PITCH), 0.0, np.sin(PITCH)])
DOWN = unit(np.array([0.0, np.sin(CANT), -np.cos(CANT)]) - AFT * (AFT @ [0.0, np.sin(CANT), -np.cos(CANT)]))
OUT = np.cross(AFT, DOWN) * np.sign(np.cross(AFT, DOWN)[1])
TOP = np.array(L["tip"]) - DOWN * L["point"][0] - OUT * L["point"][1]        # the slab's top inboard edge, abreast of its tip


def at(aft, down, out):
	# A place on the port rail: aft of its tip, down the slab from its top edge, and out from its inboard face
	aft, down, out = np.broadcast_arrays(*(np.asarray(v, float) for v in (aft, down, out)))
	return TOP + aft[..., None] * AFT + down[..., None] * DOWN + out[..., None] * OUT


def rail():
	# The slab from tip to tip, each end drawn in to its point: [(triangles, finish)]
	long, thick, (body, deep), (near, far), (slot, a, b) = L["length"], L["thick"], L["depth"], L["foot"], L["slot"]
	edge = lambda name, u: np.interp(u, *np.array(L["wedge"][name], float).T)
	ends = sorted({u for name in L["wedge"] for u, _ in L["wedge"][name]} | {0.6, 1.6, 12.0})
	places = ends + [30.0, 57.5, 85.0] + [long - u for u in ends[::-1]]
	rows = []
	for u in places:
		e = min(u, long - u)
		sunk = slot if e > 11 else 0.0
		d = np.array([0, 0, body, body, deep, deep, deep - sunk, deep - sunk, deep, deep, body])
		w = np.array([0, thick, thick, far, far, b, b, a, a, near, near])
		rows.append(at(u, np.clip(d, edge("top", e), edge("low", e)), np.clip(w, edge("inner", e), edge("outer", e))))
	r = np.array(rows)
	n = np.roll(r, -1, 1)
	whole = np.concatenate([quads(r[:-1], r[1:], n[1:], n[:-1])])
	turn = 1 if (np.einsum("tk,tk->t", whole[:, 0] - whole.mean((0, 1)), np.cross(whole[:, 1] - whole[:, 0], whole[:, 2] - whole[:, 0]))).sum() > 0 else -1
	faces = lambda columns: real(np.concatenate([quads(r[:-1, k], r[1:, k], n[1:, k], n[:-1, k]) for k in columns]))[:, ::turn]
	return [(faces([k for k in range(11) if k not in (5, 6, 7)]), "store"), (faces([5, 6, 7]), "dark")]


def pylon():
	# The blade between the wing and the rail, port: rings from its foot, sunk in the slab, to its head, sunk in the wing
	line = lambda name, z: np.interp(z, *np.array(F[name], float).T)
	wing = airframe.Panel("wing")
	step = np.linspace(0, 1, 13)
	wide = np.concatenate([airframe.curved(F["width"]["inner"])(step), airframe.curved(F["width"]["outer"])(step)[::-1]])
	along, inner = np.concatenate([step, step[::-1]]), np.arange(26) < 13

	def ring(z):        # z: a height for each point
		front, back = np.where(inner, line("front", z), line("shoulder", z)), np.where(inner, line("rear", z), line("heel", z))
		return front + along * (back - front), wide

	def settled(height, first):        # the ring where it meets a surface: height(s, y)
		z = np.full(26, float(first))
		for _ in range(12):
			s, y = ring(z)
			z = height(s, y)
		return np.stack([s, y, z], 1)

	def foot(s, y):        # on the slab's inboard face carried up, and inside the slab where it stands over it
		sunk = np.where(y > TOP[1] - 0.1, 0.4, 0.0)
		return TOP[2] + (s - TOP[0]) / AFT[0] * AFT[2] + (y - TOP[1] - sunk * OUT[1]) / DOWN[1] * DOWN[2] + sunk * OUT[2]

	def head(s, y):
		up, under = wing.skins(s, y)
		return under + np.minimum(0.5, (up - under) / 2)
	low, high = settled(foot, F["front"][0][0]), settled(head, F["front"][-1][0])
	rows = [low]
	for k in (0.25, 0.5, 0.75):
		z = low[:, 2] + k * (high[:, 2] - low[:, 2])
		rows.append(np.column_stack([*ring(z), z]))
	r = np.array(rows + [high])
	n = np.roll(r, -1, 1)
	caps = [np.stack([np.broadcast_to(q.mean(0), q.shape), *pair], 1) for q, pair in ((low, (low, n[0])), (high, (n[-1], high)))]
	return [(closed(real(np.concatenate([quads(r[:-1], r[1:], n[1:], n[:-1]), *caps]))), "store")]


def nodes():
	port = rail() + pylon()
	return {"pylon_left": port, "pylon_right": [(mirrored(t), f) for t, f in port]}


def join(r):
	for name, side in (("pylon_left", 1), ("pylon_right", -1)):
		p = at(L["length"] / 2, 0, 0)
		r.add(name, [p[0], side * p[1], p[2]], [0, 0, 1], "stores", lambda v: v, motion="show")


def seat():
	# Where the port missile's hanger lies on the rail, the way its nose points and the way from it to the rail
	return at(F["missile"], L["depth"][1] + F["gap"], (L["slot"][1] + L["slot"][2]) / 2), -AFT, -DOWN


def lines(p):
	# How much of a joint, a fastener or a dark fitting covers a place of either pylon, 0 to 1
	q = np.array(p, float)
	q[:, 1] = np.abs(q[:, 1])
	d = q - TOP
	aft, down, out = d @ AFT, d @ DOWN, d @ OUT
	on = (down > -0.05) & (out > -0.15) & (out < L["thick"] + 0.15)
	outer, inner = on & (out > L["thick"] - 0.3), on & (out < 0.3)
	dark = np.zeros(len(q))

	def stroke(u, v, where, path, wide):
		path = np.array(path, float)
		far = np.full(len(u), 9.0)
		for a, b in zip(path, path[1:]):
			e = b - a
			t = np.clip(((u - a[0]) * e[0] + (v - a[1]) * e[1]) / max(e @ e, 1e-9), 0, 1)
			far = np.minimum(far, np.hypot(u - a[0] - t * e[0], v - a[1] - t * e[1]))
		dark[where] = np.maximum(dark[where], np.clip((wide / 2 + 0.05 - far[where]) / 0.1, 0, 1))
	for path in F["marks"]["outer"]:
		stroke(aft, down, outer, path, 0.09)
	for path in F["marks"]["inner"]:
		stroke(aft, down, inner, path, 0.09)
	for u, v in F["marks"]["screws"]:
		stroke(aft, down, outer | inner, [[u, v], [u, v]], 0.42)
	for u in F["marks"]["joints"]:
		stroke(aft, np.zeros(len(q)), on, [[u, 0], [u, 0]], 0.09)
	for path in F["marks"]["blade"]:
		stroke(q[:, 0], q[:, 2], ~on, path, 0.09)
	return dark
