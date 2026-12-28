# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The engine's nozzle in the measuring frame (facts.json nozzle): the airframe's toothed edge round it, the ring behind that, the
# petals, each a moving part about its front edge, and the pipe up to the burner. Angles run from the keel toward port, which is
# clockwise seen from behind; each petal's bolted flange lies on its first edge that way round. numpy only.
import numpy as np

import airframe
from solids import triangles

F = airframe.FACTS["nozzle"]
PITCH = 360.0 / F["petals"]


def about(s, r, degrees):
	# Places by station, distance from the engine's line and angle
	a = np.radians(degrees)
	return np.stack(np.broadcast_arrays(s, r * np.sin(a), F["axis"] - r * np.cos(a)), -1).astype(float)


def closed(t):
	return t if (np.cross(t[:, 0] - t[0, 0], t[:, 1] - t[0, 0]) * (t[:, 2] - t[0, 0])).sum() > 0 else t[:, ::-1]


def facing(t, out=True):
	# Triangles turned away from the engine's line, or toward it
	c = t.mean(1) - [0, 0, F["axis"]]
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	back = ((n * (c * [0, 1, 1])).sum(1) < 0) == out
	return np.where(back[:, None, None], t[:, ::-1], t)


def aft(t):
	# Triangles turned to face aft
	return np.where((np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 0] < 0)[:, None, None], t[:, ::-1], t)


def teeth(base, tip, inner, count, out, finish, toward=1):
	# A ring's toothed edge: points `toward` aft (1) or forward (-1), a thin plate with its far side dark
	f = np.arange(count) * 360.0 / count + out[1]
	half = 180.0 / count
	r, thin = out[0], inner
	made = []
	for radius, face, paint in ((r, True, finish), (r - thin, False, "dark")):
		a, b, c = about(base, radius, f - half), about(base, radius, f + half), about(tip, radius - 0.1 * toward, f)
		made.append((facing(np.stack([a, b, c], 1), face), paint))
	edges = []
	for x in (-half, half):
		p, q = [about(base, r - d, f + x) for d in (0, thin)], [about(tip, r - d - 0.1 * toward, f) for d in (0, thin)]
		t = np.concatenate([np.stack([p[0], q[0], q[1]], 1), np.stack([p[0], q[1], p[1]], 1)])
		edges.append(aft(t) if toward > 0 else aft(t)[:, ::-1])
	made.append((np.concatenate(edges), finish))
	return made


def slab(top, thick):
	# A plate of rows and columns given by its outer face, `thick` deep toward the engine's line, as a solid
	c = (top - [0, 0, F["axis"]]) * [0, 1, 1]
	under = top - c / np.linalg.norm(c, axis=-1)[..., None] * thick
	ring = np.concatenate([top, under[:, ::-1]], 1)
	ends = np.concatenate([triangles(np.stack([under[0], top[0]])), triangles(np.stack([top[-1], under[-1]]))])
	return closed(np.concatenate([triangles(ring, True), ends]))


def placed(s, x, r, middle):
	# Places on a flat plate square to the radius at angle `middle`: x round from it, r out
	a = np.radians(middle)
	s, x, r = np.broadcast_arrays(s, x, r)
	return np.stack([s, r * np.sin(a) + x * np.cos(a), F["axis"] - r * np.cos(a) + x * np.sin(a)], -1).astype(float)


def petal(middle):
	# One petal at rest, as the parked photo has it: [(triangles, finish), ...]
	p = F["petal"]
	(s0, r0), (s1, r1) = p["line"]
	u = np.linspace(0, 1, 13)[:, None]
	s, r = s0 + (s1 - s0) * u, r0 + (r1 - r0) * u + p["bulge"] * 4 * u * (1 - u)
	edge = lambda name: p[name][0] + (p[name][1] - p[name][0]) * u          # places round from the middle, at the front and at the rear
	first, step, last, crest = (edge(n) for n in ("first", "step", "last", "crest"))
	x = np.concatenate([step + (crest - step) * np.linspace(0, 1, 5), (crest + (last - crest) * np.linspace(0, 1, 6))[:, 1:]], 1)
	curve = np.sqrt(r * r - x * x) - r
	fold = -p["lean"] * np.abs(x - crest)
	h = curve * (1 - u) + fold * u
	s_ = s + p["point"] * u * np.clip(1 - np.abs(x - crest) / np.where(x > crest, last - crest, crest - step), 0, 1)
	plate = slab(placed(s_, x, r + h, middle), 0.3)
	x = first + (step + 0.3 - first) * np.linspace(0, 1, 3)
	curve = np.sqrt(r * r - x * x) - r
	flange = slab(placed(s, x, r - p["drop"] + curve * (1 - u) + (-p["lean"] * np.abs(x - crest)) * u, middle), 0.15)
	made = [(np.concatenate([plate, flange]), "nozzle")]
	bolts = []
	for t in np.linspace(0.12, 0.93, p["bolts"]):
		m = [float(np.interp(t, u[:, 0], v)) for v in (s[:, 0], r[:, 0], (first * 0.45 + step * 0.55)[:, 0])]
		a = np.linspace(0, 2 * np.pi, 7)[:-1]
		low = placed(m[0] + 0.16 * np.cos(a), m[2] + 0.16 * np.sin(a), m[1] - p["drop"] - 0.35 * (1 - t) - p["lean"] * abs(m[2]) * t - 0.02, middle)
		top = placed(m[0] + 0.12 * np.cos(a), m[2] + 0.12 * np.sin(a), m[1] - p["drop"] - 0.35 * (1 - t) - p["lean"] * abs(m[2]) * t + 0.09, middle)
		bolts += [triangles(np.stack([low, top]), True), np.stack([np.broadcast_to(top.mean(0), top.shape), top, np.roll(top, -1, 0)], 1)]
	made.append((facing(np.concatenate(bolts)), "nozzle"))
	back = placed(s0 + 0.5 + (s1 - 1.0 - s0) * u, np.linspace(-1, 1, 5) * (5.6 + (4.9 - 5.6) * u), r - 1.3, middle)          # behind the plates, what shows between them
	made.append((facing(triangles(back)), "dark"))
	# the inner flap: its end showing past the plate, and its tile down the inside; and the seal's tile over the seam that follows
	d = F["tile"]
	(e0, q0), (e1, q1) = d["line"]          # the inside, throat to exit
	w = d["half"]
	x = np.array([-w, -w * 0.5, 0, w * 0.5, w])
	tip = d["point"] * (1 - np.abs(x) / w)
	(n0, m0), (n1, m1) = d["end"]
	outer = np.stack([placed(n0, x * 1.0, m0 - 0.05 * np.abs(x), middle), placed(n1 + tip, x, m1 - 0.05 * np.abs(x), middle)])
	lip = np.stack([outer[1], placed(e1 + tip, x * 0.98, q1 - 0.04 * np.abs(x), middle)])
	made.append((np.concatenate([facing(triangles(outer)), aft(triangles(lip))]), "steel"))
	v = np.linspace(0, 1, 7)[:, None]
	tile = lambda middle, x, raise_, tip: facing(triangles(placed(e0 + (e1 + tip - e0) * v, x, q0 + raise_ + (q1 - q0) * v + (np.sqrt(np.maximum(q0**2 - x * x, 0)) - q0) * (1 - v) - 0.04 * np.abs(x) * v, middle)), False)
	made.append((tile(middle, x, 0.0, tip), "ceramic"))
	x = np.array([-1, -0.5, 0, 0.5, 1]) * (w + 0.7)
	seal = d["point"] * (1 - np.abs(x) / (w + 0.7)) * 0.7 - 0.5
	made.append((tile(middle + PITCH / 2, x, 0.3, seal), "ceramic"))
	n = [placed(e1 + seal, x, q1 + h - 0.04 * np.abs(x), middle + PITCH / 2) for h in (0.3, 0.75)]
	m = placed(n0 + 1.0, x, q1 + 1.3 - 0.04 * np.abs(x), middle + PITCH / 2)
	made.append((np.concatenate([aft(triangles(np.stack(n))), facing(triangles(np.stack([n[1], m])))]), "steel"))
	return made


def revolved(profile, count=90):
	# A surface about the engine's line through [aft, radius] places
	a = np.linspace(0, 360, count + 1)
	return triangles(np.stack([about(s, r, a) for s, r in profile]))


def collar():
	# The airframe's toothed edge
	c = F["collar"]
	return teeth(c["valley"], c["tip"], 0.2, F["petals"] * c["teeth"], (c["radius"], PITCH / c["teeth"] / 2), "skin")


def ring():
	# The nozzle's own ring behind it
	c = F["collar"]
	r = c["ring"]
	made = teeth(r["valley"], r["tip"], 0.2, F["petals"] * c["teeth"], (r["radius"], 0.0), "nozzle", -1)
	return made + [(facing(revolved([[r["valley"], r["radius"]], [r["to"], r["radius"] - 0.15]])), "nozzle"), (aft(revolved([[r["to"], r["radius"] - 0.15], [r["to"], r["radius"] - 0.6]])), "nozzle")]


def petals():
	return {f"nozzle_petal_{k + 1:02d}": petal(k * PITCH) for k in range(F["petals"])}


def nodes():
	# {node: [(triangles, finish), ...]}
	c = F["collar"]
	r = c["ring"]
	fixed = collar() + ring()
	wall = [[c["valley"], c["radius"] - 0.2], [c["valley"] - 1.6, c["radius"] - 0.3], [c["valley"] - 1.8, r["radius"] - 0.7], [r["to"], r["radius"] - 1.0]]
	fixed.append((np.concatenate([facing(revolved(wall[:2]), False), aft(revolved(wall[1:3])), facing(revolved(wall[2:]))]), "dark"))
	pipe = F["pipe"]
	fixed.append((facing(revolved(pipe["line"]), False), "burner"))
	s, r_ = pipe["line"][-1]
	hub = pipe["hub"]
	fixed.append((aft(np.concatenate([revolved([[s, r_], [s, hub[0][1]]]), revolved(hub)])), "burner"))
	vanes = []
	for k in range(pipe["vanes"]):
		a = (k + 0.5) * 360.0 / pipe["vanes"]
		q = [placed(z, x, np.array([hub[0][1] - 0.5, r_]), a) for z, x in ((s - 0.1, -0.5), (s + 3.0, -0.12), (s + 3.0, 0.12), (s - 0.1, 0.5))]
		vanes.append(closed(np.concatenate([triangles(np.stack(q), True)])))
	fixed.append((np.concatenate(vanes), "burner"))
	return {"nozzle": fixed, **petals()}


def hinges():
	# {petal: (a place on its hinge, the unit vector it turns about)}, positive opening it
	(s, r), out = F["petal"]["hinge"], {}
	for k in range(F["petals"]):
		a = np.radians(k * PITCH)
		out[f"nozzle_petal_{k + 1:02d}"] = about(s, r, k * PITCH), np.array([0, np.cos(a), np.sin(a)])
	return out
