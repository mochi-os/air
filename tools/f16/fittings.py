# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Pieces the F-16's fittings and gear are made of: plates, links, beams, coils,
# eyes. Inches, in exterior.py's frame (FS, BL, WL). The members' shapes follow
# the Rafale's gear.py.
import numpy as np

import mesh
import rig


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


def around(way, near=(0, 0, 1.0)):
	# Two directions square to a way and to each other, the first leaning toward `near`
	way = unit(way)
	near = np.asarray(near, float)
	if abs(way @ unit(near)) > 0.98:
		near = np.array([1.0, 0, 0])
	u = unit(near - way * (near @ way))
	return u, np.cross(way, u)


def web(m, node, name, line, normal, thick, finish="gear", copy=0):
	# A flat plate of any simple outline
	line, normal = np.asarray(line, float), unit(normal)
	u, v = around(normal)
	flat = np.stack([line @ u, line @ v], -1)
	faces = mesh.ears(flat)
	a, b = line - normal * thick / 2, line + normal * thick / 2
	m.loft(node, name, np.array([a, b]), finish, closed=True, smooth=False, copy=copy)
	x, y = flat[:, 0], flat[:, 1]
	turn = np.sign((x * np.roll(y, -1) - y * np.roll(x, -1)).sum() * (np.cross(u, v) @ normal))
	for face, points, side in ((".a", a, -1), (".b", b, 1)):
		some = [f if turn * side > 0 else f[::-1] for f in faces]
		m.part(node).add(points, some, finish, [[tuple(map(float, flat[i])) for i in f] for f in some], name + face, copy, False)


def shackle(m, node, name, a, b, wide, thick, axis, finish="gear", **how):
	# A flat plate round two pins, half round at each end; `wide` one width or one an end
	a, b, axis = np.asarray(a, float), np.asarray(b, float), unit(axis)
	along = unit(b - a)
	up = np.cross(axis, along)
	w = np.broadcast_to(np.asarray(wide, float), 2) / 2
	t = np.linspace(-np.pi / 2, np.pi / 2, 9)
	line = np.vstack([b + w[1] * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up), a - w[0] * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up)])
	web(m, node, name, line, axis, thick, finish, **how)


def beam(m, node, name, a, b, high, wide, axis, finish="gear", taper=1.0):
	# A member from a to b with a groove down each face: `high` across, `wide` along the pins' axis, its far end's height times `taper`
	a, b, axis = np.asarray(a, float), np.asarray(b, float), unit(axis)
	up = np.cross(axis, unit(b - a))
	w, g, d = wide / 2, 0.42, 0.30
	line = np.array([(-1, -1), (-1, -g), (d - 1, -g), (d - 1, g), (-1, g), (-1, 1), (-g, 1), (-g, 1 - d), (g, 1 - d), (g, 1), (1, 1), (1, g), (1 - d, g), (1 - d, -g), (1, -g), (1, -1), (g, -1), (g, d - 1), (-g, d - 1), (-g, -1)])
	ring = lambda p, h: p + line[:, :1] * h / 2 * up + line[:, 1:] * w * axis
	m.loft(node, name, np.array([ring(a, high), ring(b, high * taper)]), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", ring(a, high), finish, b)
	m.cap(node, f"{name}.b", ring(b, high * taper), finish, a)


def pierced(m, node, name, a, b, wide, thick, axis, holes, finish="gear"):
	# A flat bar from a to b lightened by long round-ended holes right through it. wide: its width at each end; holes: how many
	a, b, axis = np.asarray(a, float), np.asarray(b, float), unit(axis)
	long = float(np.linalg.norm(b - a))
	along, up = unit(b - a), np.cross(axis, unit(b - a))
	half = lambda x: (wide[0] + (wide[1] - wide[0]) * x / long) / 2
	cell = long / holes
	t = np.linspace(0, 2 * np.pi, 24, endpoint=False)
	for k in range(holes):
		x0, x1 = k * cell, (k + 1) * cell
		mid = (x0 + x1) / 2
		r = half(mid) * 0.56
		reach = max(cell / 2 - r - 0.22 * half(mid), 0.05)
		inner = np.column_stack([mid + np.sign(np.cos(t)) * reach * (np.abs(np.cos(t)) > 1e-9) + r * np.cos(t), r * np.sin(t)])
		c, s = np.cos(t), np.sin(t)
		k_ = np.minimum((cell / 2) / np.maximum(np.abs(c), 1e-9), half(mid) / np.maximum(np.abs(s), 1e-9))
		x = np.clip(mid + c * k_, x0, x1)
		outer = np.column_stack([x, np.where(np.abs(s) * k_ >= half(mid) - 1e-6, np.sign(s) * half(x), s * k_)])
		place = lambda q, h: a + q[:, :1] * along + q[:, 1:] * up + axis * h
		h = thick / 2
		shared = lambda i, j, x=outer[:, 0]: i == 3 and any(on and abs(x[j] - end) < 1e-6 and abs(x[(j + 1) % 24] - end) < 1e-6 for on, end in ((k > 0, x0), (k < holes - 1, x1)))     # no wall between one hole's length of the bar and the next
		m.loft(node, f"{name}.{k}", np.array([place(outer, h), place(inner, h), place(inner, -h), place(outer, -h), place(outer, h)]), lambda i, j: None if shared(i, j) else finish, closed=True, smooth=False)


def coil(m, node, name, a, b, radius, turns, wire=0.09, finish="steel"):
	a, b = np.asarray(a, float), np.asarray(b, float)
	u, v = around(b - a)
	t = np.linspace(0, 1, turns * 10 + 1)
	q = 2 * np.pi * turns * t
	m.tube(node, name, a + (b - a) * t[:, None] + radius * (np.cos(q)[:, None] * u + np.sin(q)[:, None] * v), wire, finish, columns=5)


def pin(m, node, name, at, axis, half, radius, finish="steel", copy=0, columns=12):
	# A bolt through a joint, a head at each end
	at, axis = np.asarray(at, float), unit(axis)
	m.tube(node, name, [at + axis * half * q for q in (-1, -0.93, -0.86, -0.85, 0.85, 0.86, 0.93, 1)], radius * np.array([0.95, 1.25, 1.25, 0.9, 0.9, 1.25, 1.25, 0.95]), finish, columns=columns, copy=copy)


def hose(m, node, name, line, radius, finish="cable", count=22, copy=0, columns=7):
	# A hose hung smoothly through places
	p = np.asarray(line, float)
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	t = np.linspace(0, run[-1], count)
	q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	out = []
	for s in t:
		i = int(np.clip(np.searchsorted(run, s, side="right") - 1, 0, len(p) - 2))
		k = (s - run[i]) / (run[i + 1] - run[i])
		a, b, c, d = q[i], q[i + 1], q[i + 2], q[i + 3]
		out.append(0.5 * (2 * b + (c - a) * k + (2 * a - 5 * b + 4 * c - d) * k * k + (3 * b - a - 3 * c + d) * k ** 3))
	m.tube(node, name, out, radius, finish, columns=columns, copy=copy)


def between(first, then, axis):
	# The turn about an axis that takes one way to another
	axis = unit(axis)
	p, q = np.asarray(first, float), np.asarray(then, float)
	return float(np.arctan2(np.cross(p, q) @ axis, p @ q - (p @ axis) * (q @ axis)))


def unwrapped(keys):
	out = np.unwrap([k[1] for k in keys])
	return [[round(float(t), 5), round(float(v), 6)] for (t, _), v in zip(keys, out)]


def jack(m, name, foot, pin_, way, places, drive, body, thick, thin, built, parent=None, lug=None):
	# A jack from a foot to a pin on a part that moves: its body turns about the foot along `way`, its rod slides. places: the
	# drive's values and where the pin stands at each, as [(value, place)], the last as it is drawn
	foot, pin_, way = np.asarray(foot, float), np.asarray(pin_, float), unit(way)
	first = pin_ - foot
	turn = [[t, between(first, np.asarray(p) - foot, way)] for t, p in places]
	slid = [[t, float(np.linalg.norm(np.asarray(p) - foot) - np.linalg.norm(first))] for t, p in places]
	one = m.joint(f"{name}_jack", foot, parent, "rotate", way, drive, unwrapped(turn), built=built)
	along, long = unit(first), float(np.linalg.norm(first))
	two = m.joint(f"{name}_jack_rod", foot, one, "slide", along, drive, [[round(float(t), 5), round(k, 4)] for t, k in slid], built=built)
	m.tube(one, f"{name}.jack", [foot + along * d for d in (-thick * 1.1, thick * 0.6, thick * 0.7, body * 0.62, body * 0.63, body * 0.74, body * 0.75, body - 0.5, body - 0.4, body)], np.array([0.7, 0.8, 1, 1, 1.22, 1.22, 1, 1, 0.8, 0.7]) * thick, "gear", columns=18)
	m.tube(two, f"{name}.jack.rod", [foot + along * body * 0.7, pin_ - along * thin * 1.6], thin, "oleo", columns=14)
	m.tube(two, f"{name}.jack.eye", [pin_ - way * thin * 1.7, pin_ + way * thin * 1.7], thin * 1.6, "gear", columns=14)
	pin(m, two, f"{name}.jack.bolt", pin_, way, thin * 2.4, thin * 0.7)
	pin(m, one, f"{name}.jack.foot", foot, way, thick * 1.6, thick * 0.55)
	return one, two


def mirrored(part, name=lambda s: s):
	# A part's twin on the other side
	out = mesh.Part()
	out.vertices = [(x, -y, z) for x, y, z in part.vertices]
	out.faces = [f[::-1] for f in part.faces]
	out.flat = [list(f)[::-1] for f in part.flat]
	out.finishes, out.copies, out.smooth = list(part.finishes), list(part.copies), list(part.smooth)
	out.islands = [name(i) for i in part.islands]
	return out
