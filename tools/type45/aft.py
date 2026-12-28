# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Defender's after end: the hangar's face and door, its roof, the boat bays'
# doors, the quarterdeck's nets, rails and gear, and the flat stern.
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

import houses
import ship as S
import walls
from foredeck import shell
from foredeck import speaker as hailer
from houses import canister, net, patch, spot
from masts import horn
from kit import Side, across, along, band, bent, camera_ball, door, locker, louvre, mushroom, put, ribs, torus, whip, _studs
from shape import Face, Mesh, UP, area, box, ellipse, inset, lathe, loft, plate, prism, rail, rectangle, rounded, sweep, tube, unit

L = S.L
FACE = S.hangar_face()
ROOF = L["after"]["roof"]


# --- on the hangar's face -----------------------------------------------------

def opening(name, face, a0, y0, a1, y1):
	# A lookout's slot, dark inside its rim
	outline = patch(name, face, a0, y0, a1, y1, 0.06)
	return face.ring(inset(outline, -0.04), outline, 0.025, 0.01) + face.slab(outline, 0.008, 0.0, "dark")


def ribbed(name, face, a0, y0, a1, y1, low=0.0, wide=0.1):
	# A long lamp under a guard of short bars
	a, b = np.array(spot(name, face, a0, y0)), np.array(spot(name, face, a1, y1))
	way = (b - a) / np.linalg.norm(b - a)
	side, long_ = np.array([-way[1], way[0]]), float(np.linalg.norm(b - a))
	strip = lambda s0, s1, h: [a + way * s + side * t for s, t in ((s0, -h), (s1, -h), (s1, h), (s0, h))]
	mesh = face.slab(strip(0, long_, wide / 2), low + 0.045, 0.01 - low)
	mesh += face.slab(strip(0.03, long_ - 0.03, wide / 2 - 0.022), low + 0.055, -low, "lights")
	count = max(2, int(round(long_ / 0.28)))
	for k in range(count + 1):
		s = 0.02 + (long_ - 0.04) * k / count
		mesh += face.slab(strip(s - 0.012, s + 0.012, wide / 2 + 0.004), low + 0.066, -low)
	return mesh


def horizon(name, face, a0, y0, a1, y1):
	# The horizon bar over the door, level whatever she does, on its plate
	middle = (a0 + a1) / 2
	plate_ = patch(name, face, middle - 0.4, y0 - 0.26, middle + 0.4, y0 + 0.26)
	mesh = face.slab(plate_, 0.03, 0.01) + _studs(face, inset(plate_, 0.05), 0.2, 0.012, 0.03)
	return mesh + lathe(face.at(*spot(name, face, middle, y0), 0.02), face.normal, [(0, 0.09), (0.12, 0.09)], 16) + ribbed(name, face, a0, y0, a1, y1, 0.12, 0.12)


def monitor(name, face, a, y, hose):
	# A foam monitor on its tapered bracket, the hose looped from it to the wall
	u, v = spot(name, face, a, y)
	at = lambda x, h, d: face.at(u + x, v + h, d)
	ring = lambda h, w, d: [at(-w, h, -0.02), at(w, h, -0.02), at(w, h, d), at(-w, h, d)]
	mesh = loft([ring(-0.8, 0.085, 0.09), ring(0.0, 0.21, 0.42)]).outward()
	c = at(0, 0.0, 0.26)
	mesh += lathe(c, UP, [(-0.02, 0.11), (0.02, 0.11), (0.03, 0.06), (0.06, 0.06)], 14, "red")
	mesh += box(c + UP * 0.11, (0.2, 0.13, 0.3), [face.normal, UP, face.right], paint="red")
	for s in (-1, 1):
		way = unit(face.normal + face.right * s * 0.75 - UP * 0.15)
		foot = c + UP * 0.12 + face.right * s * 0.11
		mesh += lathe(foot, way, [(0, 0.06), (0.14, 0.06), (0.15, 0.045), (0.2, 0.045), (0.21, 0.072), (0.26, 0.072), (0.26, 0.05), (0.21, 0.0)], 14, ["red"] * 3 + ["dark"] * 4)
	line = [c + UP * 0.1] + [face.at(*spot(name, face, z, h), 0.16) for z, h in hose]
	line.append(face.at(*spot(name, face, *hose[-1]), 0.0))
	return mesh + sweep(bent(line, 2), 0.018, 7, "rubber")


def pair(name, face, a0, y0, a1, y1):
	# Two round lamps in one bolted plate
	outline = patch(name, face, a0, y0, a1, y1)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	mesh = face.slab(outline, 0.03, 0.01) + _studs(face, inset(outline, 0.035), 0.13, 0.011, 0.03)
	for t in (0.26, 0.74):
		mesh += lathe(face.at(u0 + (u1 - u0) * t, (v0 + v1) / 2, 0.02), face.normal, [(0, 0.1), (0.05, 0.1), (0.05, 0.082), (0.03, 0.075), (0.03, 0.0)], 20, ["grey", "grey", "grey", "lights"])
	return mesh


def grated(face, outline, rim=0.05, frame="grey"):
	# An opening closed by fine upright bars in a rounded rim
	return face.ring(inset(outline, -rim), outline, 0.03, 0.01, frame) + ribs(face, outline, 0.055, False, 0.3, 0.004, 0.022, ("pot", "grey"))


def speaker(name, face, a, y):
	return horn(face, *spot(name, face, a, y), 0.115, 0.24)


def port_(name, face, a0, y0, a1, y1):
	# A small window with round corners
	outline = patch(name, face, a0, y0, a1, y1, 0.09)
	return face.ring(inset(outline, -0.05), outline, 0.035, 0.01) + face.slab(outline, 0.01, 0.0, "glass")


def sash(name, face, a0, y0, a1, y1, panes):
	# A bolted frame round one pane of mesh or two, one above the other
	outline = patch(name, face, a0, y0, a1, y1)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	side = 0.11 if u1 - u0 > 0.45 else 0.09
	inner = rectangle(u0 + side, v0 + 0.13, u1 - side, v1 - 0.09)
	mesh = face.ring(outline, inner, 0.035, 0.01) + ribs(face, inner, 0.05, False, 0.35, 0.004, 0.018, ("dark", "pot"))
	mesh += _studs(face, rectangle(u0 + 0.035, v0 + 0.035, u1 - 0.035, v1 - 0.035), 0.16, 0.011, 0.035)
	if panes > 1:
		v = (inner[0][1] + inner[2][1]) / 2
		mesh += face.slab(rectangle(u0 + side, v - 0.018, u1 - side, v + 0.018), 0.036, 0.0)
	return mesh + face.slab(rectangle(u0 - 0.02, v0 - 0.03, u1 + 0.02, v0), 0.075, 0.0)


def display(name, face, a0, y0, a1, y1):
	# The deck's information board: a deep box, its dark screen in a frame, its cable
	outline = patch(name, face, a0, y0, a1, y1)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	mesh = face.slab(outline, 0.36, 0.01) + face.ring(inset(outline, -0.02), inset(outline, 0.07), 0.41, -0.33) + face.slab(inset(outline, 0.1), 0.366, -0.34, "glass")
	for u in (u0 + 0.05, u1 - 0.05):
		mesh += face.slab(rectangle(u - 0.03, v1, u + 0.03, v1 + 0.05), 0.12, 0.0)
	c = (u0 + u1) / 2
	return mesh + sweep(bent([face.at(c - 0.2, v0 + 0.02, 0.1), face.at(c - 0.2, v0 - 0.25, 0.08), face.at(c + 0.05, v0 - 0.42, 0.05), face.at(c + 0.2, v0 - 0.2, 0.08), face.at(c + 0.2, v0 + 0.02, 0.1)]), 0.014, 5, "dark")


def scuttle(name, face, a, y, radius):
	c = spot(name, face, a, y)
	return face.ring(ellipse(radius + 0.05, radius + 0.05, 20, c), ellipse(radius, radius, 20, c), 0.04, 0.01) + face.slab(ellipse(radius, radius, 20, c), 0.012, 0.0, "glass")


def aerial(name, face, a, y0, y1):
	# A white stick on an arm from the wall
	u, v = spot(name, face, a, y0)
	c = face.at(u, v, 0.18)
	mesh = face.slab(rectangle(u - 0.06, v - 0.06, u + 0.06, v + 0.06), 0.02, 0.01) + tube(face.at(u, v, 0), c, 0.022, segments=8)
	return mesh + lathe(c, UP, [(-0.08, 0.05), (0.06, 0.05), (0.07, 0.035), (0.28, 0.035), (0.3, 0.022), (y1 - y0, 0.018)], 10, ["grey", "grey", "bronze", "bronze", "white", "white"])


def leaf(name, face, a0, y0, a1, y1):
	# A watertight door shut in its coaming, its wheel, clips and red plate
	outline = patch(name, face, a0, y0, a1, y1)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	c = ((u0 + u1) / 2, v0 + (v1 - v0) * 0.45)
	mesh = door(face, outline, handle=False)
	mesh += face.ring(rectangle(u0 - 0.05, v0 - 0.05, u1 + 0.05, v1 + 0.05, 0.16), rectangle(u0, v0, u1, v1, 0.12), 0.07, 0.01) + face.slab(rectangle(u0 - 0.08, v1 + 0.07, u1 + 0.08, v1 + 0.1), 0.14, 0.01)
	mesh += lathe(face.at(*c, 0.02), face.normal, [(0, 0.03), (0.13, 0.03)], 10) + torus(face.at(*c, 0.13), face.normal, 0.16, 0.014, "white", segments=20, sides=6)
	for t in (0, math.pi / 3, 2 * math.pi / 3):
		d = np.array([math.cos(t), math.sin(t)]) * 0.16
		mesh += tube(face.at(c[0] - d[0], c[1] - d[1], 0.13), face.at(c[0] + d[0], c[1] + d[1], 0.13), 0.009, segments=5, paint="white")
	mesh += face.slab(rectangle(u1 - 0.13, v1 - 0.3, u1 - 0.04, v1 - 0.12), 0.034, 0.0, "red")
	for t in (0.2, 0.5, 0.8):
		v = v0 + (v1 - v0) * t
		mesh += face.slab(rectangle(u0 - 0.02, v - 0.03, u0 + 0.12, v + 0.03), 0.09, 0.005)
	return mesh


def standpipe(name, face, a, y):
	# A hydrant on its pipe up from the deck, clear of the wall: a flange, then its red cap and wheel
	u, v = spot(name, face, a, y)
	head = face.at(u, v, 0.18)
	foot = np.array([head[0], S.KNUCKLE(head[0])[0] - 0.05, head[2]])
	return lathe(foot, (0, 1, 0), [(0, 0.045), (y - 0.2 - foot[1], 0.045), (y - 0.2 - foot[1], 0.1), (y - 0.16 - foot[1], 0.1), (y - 0.16 - foot[1], 0.055), (y - 0.1 - foot[1], 0.055)], 14) + lathe(foot, (0, 1, 0), [(y - 0.1 - foot[1], 0.085), (y + 0.06 - foot[1], 0.085), (y + 0.1 - foot[1], 0.04)], 14, "red") + tube(head - (0, 0.03, 0), face.at(u, v, -0.02) - (0, 0.03, 0), 0.02, segments=8)


KINDS = {**houses.KINDS, "opening": opening, "ribbed": ribbed, "horizon": horizon, "monitor": monitor, "pair": pair, "sash": sash, "display": display, "scuttle": scuttle, "aerial": aerial, "leaf": leaf, "speaker": speaker, "port_": port_, "standpipe": standpipe}


def fitted():
	mesh = Mesh()
	for kind, name, _side, *where in L["aftface"]["list"]:
		mesh += KINDS[kind](name, walls.wall(name), *where)
	return mesh


def toward(face, way):
	# The same face, looking the way given
	return face if face.normal @ np.asarray(way, float) > 0 else Face(face.origin, -face.normal)


def office():
	# The flight control office's bay window, thrown out from the wall so that it
	# looks along the deck
	q = L["aftface"]["office"]
	x, y0, y1, z0, z1 = q["front"]
	w0, w1, a, b = q["wall"]
	front = [np.array(p, float) for p in ((x, y0, z0), (x, y0, z1), (x, y1, z1), (x, y1, z0))]
	back = [put(FACE, y=y, z=z) - FACE.normal * 0.03 for y, z in ((w0, a), (w0, b), (w1, b), (w1, a))]
	mesh = loft([front, back]).outward()
	face = Face((x, (y0 + y1) / 2, (z0 + z1) / 2), (-1, 0, 0))
	g0, g1, u0, u1 = q["glass"]
	pane = across(face, u0, g0, u1, g1, 0.07)
	mesh += face.ring(inset(pane, -0.05), pane, 0.035, 0.01) + face.slab(pane, 0.012, 0.0, "glass")
	# its wiper hung from over the glass, and the visor along its top
	u, v = face.flat((x, g1, u0 + 0.16))
	mesh += box(face.at(u, v + 0.03, 0.05), (0.09, 0.08, 0.12), [face.normal, UP, face.right]) + tube(face.at(u, v, 0.05), face.at(u + 0.03, v - 0.75, 0.035), 0.012, segments=6, paint="dark")
	mesh += loft([[(x - 0.12, y1 + 0.02, z), (x - 0.12, y1 + 0.045, z), (x + 0.5, y1 + 0.075, z), (x + 0.5, y1 + 0.04, z)] for z in (z0 - 0.03, z1 + 0.05)]).outward()
	low, high = q["side"]
	for i, way in ((0, (0, 0, -1)), (1, (0, 0, 1))):
		k = [front[i], back[i], back[3 - i], front[3 - i]]
		side = toward(band(*k), way)
		t = lambda y, s: k[0] + (k[1] - k[0]) * s + (k[3] - k[0]) * (y - y0) / (y1 - y0)
		c = side.flat((t(low, 0.6) + t(high, 0.6)) / 2)
		slot = rectangle(c[0] - 0.09, c[1] - (high - low) / 2, c[0] + 0.09, c[1] + (high - low) / 2, 0.085)
		mesh += side.ring(inset(slot, -0.035), slot, 0.025, 0.01) + side.slab(slot, 0.01, 0.0, "glass")
	return mesh


def store():
	# The locker beside the door, its sides aslant, two doors with gratings in their feet
	q = L["aftface"]["locker"]
	at = lambda y, z, h: put(FACE, y=y, z=z) + FACE.normal * h
	loop = lambda rows, h: [at(rows[1][0], rows[1][1], h), at(rows[1][0], rows[1][2], h), at(rows[0][0], rows[0][2], h), at(rows[0][0], rows[0][1], h)]
	front, back = loop(q["front"], q["off"]), loop(q["wall"], -0.02)
	mesh = loft([front, back]).outward()
	face = Face(FACE.origin + FACE.normal * q["off"], FACE.normal)
	c = [np.array(face.flat(p)) for p in front]
	frame = inset(c, 0.06)
	head, foot = (frame[2] + frame[3]) / 2, (frame[0] + frame[1]) / 2
	for half in ([frame[0], foot - (0.012, 0), head - (0.012, 0), frame[3]], [foot + (0.012, 0), frame[1], frame[2], head + (0.012, 0)]):
		mesh += face.slab(half, 0.025, 0.0)
	*doors, high, low = q["grilles"]
	for a, b in doors:
		(u0, v0), (u1, v1) = face.flat(put(face, y=low, z=a)), face.flat(put(face, y=high, z=b))
		for s0, s1 in ((0.0, 0.48), (0.52, 1.0)):
			mesh += houses.grille(face, u0 + (u1 - u0) * s0, v0, u0 + (u1 - u0) * s1, v1, 0.026, 0.06)
	for s in (-0.07, 0.07):
		u, v = foot + (head - foot) * 0.55 + (s, 0)
		mesh += box(face.at(u, v, 0.045), (0.06, 0.16, 0.025), [face.normal, face.up, face.right], paint="dark")
	return mesh


# --- the hangar's door --------------------------------------------------------

def leaves():
	# {node: (mesh, parent, hinge)}: four level leaves, each hung from the one above, the first from a rail that
	# runs up into the ridge as they fold
	q, (z0, z1, _low, _high) = L["aftface"]["leaves"], L["hangar"]["door"]
	parent, sunk, head = "hangar_door", 0.05, L["hangar"]["head"]
	out = {parent: (FACE.slab(across(FACE, z0 + 0.025, head + 0.006, z1 - 0.025, head + 0.1), -sunk, sunk + q["thick"], "dark"), "hull", tuple(put(FACE, y=head, z=0.0)))}
	for k, (top, foot) in enumerate(zip([head] + q["joints"][1:], q["joints"][1:])):
		outline = across(FACE, z0 + 0.025, foot + 0.006, z1 - 0.025, top - 0.006)
		mesh = FACE.slab(outline, -sunk, sunk + q["thick"])
		(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
		# the hinges on the two joints that fold outward
		if k in (1, 3):
			for z in q["hinges"]:
				mesh += FACE.slab(rectangle(z - 0.15, v1 - 0.045, z + 0.15, v1 + 0.0), 0.012 - sunk, sunk) + tube(FACE.at(z - 0.145, v1 + 0.004, 0.012 - sunk), FACE.at(z + 0.145, v1 + 0.004, 0.012 - sunk), 0.022, segments=8)
		if k == 3:
			mesh += FACE.slab(rectangle(u0, v0 - 0.0, u1, v0 + 0.07), 0.02 - sunk, sunk, "rubber")
		name = f"hangar_leaf_{k + 1}"
		# the pins on whichever faces fold together: joints 1 and 3 show theirs outside
		out[name] = (mesh, parent, tuple(put(FACE, y=top, z=0.0) - FACE.normal * (sunk + (0 if k in (1, 3) else q["thick"]))))
		parent = name
	return out


def folding(steps=12, far=89.0):
	# {leaf: [[drive, radians]]}: the door folds inward in pairs, its middle joint and its foot held in their track,
	# until the leaves lie flat together behind the lintel, where its rail has carried them
	names = [n for n in leaves() if n != "hangar_door"]
	hinges = [np.array(leaves()[n][2]) for n in names]
	down = lambda p: np.array([-(p - hinges[0]) @ FACE.normal, -(p - hinges[0]) @ FACE.up])   # inward and down the door
	pins = [down(h) for h in hinges]
	pins.append(np.array([0.0, down(np.array(put(FACE, y=L["aftface"]["leaves"]["joints"][-1], z=0.0)))[1]]))
	arms_ = [b - a for a, b in zip(pins, pins[1:])]
	for a, b in zip(arms_[::2], arms_[1::2]):
		a[1] = b[1] = (a[1] + b[1]) / 2   # a pair's leaves, read to 3 cm, taken alike: they could not fold flat else
	turned = lambda v, a: v[0] * math.cos(a) + v[1] * math.sin(a)   # how far inward an arm reaches, its foot swung in by an angle
	keys = {name: [] for name in names}
	for i in range(steps + 1):
		first = math.radians(far) * i / steps
		whole = []
		for k in (0, 2):
			# the pair's second leaf leans back as far as brings its foot to the track again
			low, high = -math.pi / 2, 0.0
			for _ in range(60):
				middle = (low + high) / 2
				if turned(arms_[k], first) + turned(arms_[k + 1], middle) > 0:
					high = middle
				else:
					low = middle
			whole += [first, (low + high) / 2 if i else 0.0]
		for (name, out), a, b in zip(keys.items(), whole, [0.0] + whole):
			out.append([round(i / steps, 4), round(a - b, 5) + 0.0])
	return keys


def jambs():
	# The doorway's lining, its rubber lip, and the sill's plate
	z0, z1, low, high = L["hangar"]["door"]
	u = lambda y, z, h: put(FACE, y=y, z=z) + FACE.normal * h
	corners = [(low, z0), (high, z0), (high, z1), (low, z1)]
	middle, mesh = u((low + high) / 2, (z0 + z1) / 2, -0.15), Mesh()
	for i, deep in enumerate((0.3, 0.045, 0.3)):   # the door passes up close behind the lintel
		(a, b), (c, d) = corners[i:i + 2]
		mesh += S.facing(Mesh().add([u(a, b, 0.0), u(c, d, 0.0), u(c, d, -deep), u(a, b, -deep)], [(0, 1, 2, 3)], "grey"), lambda p: middle - p)
	outer = [(low, z0 - 0.05), (high + 0.05, z0 - 0.05), (high + 0.05, z1 + 0.05), (low, z1 + 0.05)]
	for a, b, c, d in zip(corners, corners[1:], outer, outer[1:]):
		mesh += loft([[u(*a, 0.0), u(*b, 0.0), u(*d, 0.0), u(*c, 0.0)], [u(*a, 0.035), u(*b, 0.035), u(*d, 0.035), u(*c, 0.035)]], "dark").outward()
	return mesh


# --- on the hangar's roof -------------------------------------------------------

def roof():
	q, mesh = L["aftroof"], Mesh()
	ridge = L["after"]["ridge"]["top"]
	x, z, low, high, r = q["dome"]
	mesh += lathe((x, ridge, z), UP, [(-0.05, 0.06), (low - ridge, 0.06), (low - ridge, r + 0.015), (low - ridge + 0.05, r + 0.015), (low - ridge + 0.06, r), (high - ridge - r, r)] + [(high - ridge - r + r * math.sin(t), r * math.cos(t)) for t in np.linspace(0.3, math.pi / 2, 5)], 20)
	x, z, low, high, r0, r1 = q["cone"]
	mesh += lathe((x, ridge, z), UP, [(-0.05, 0.1), (low - ridge, 0.1), (low - ridge, r0 - 0.03), (low - ridge + 0.04, r0), (high - ridge - 0.04, r1), (high - ridge, r1 - 0.05), (high - ridge, 0)], 24)
	x, z, foot, shoulder, tip, r = q["spire"]
	mesh += lathe((x, ridge, z), UP, [(-0.05, 0.12), (0.03, 0.12), (foot - ridge, 0.09), (foot - ridge, r), (shoulder - ridge, r * 0.98), (shoulder - ridge + 0.04, r * 0.93), (tip - ridge - 0.03, 0.025), (tip - ridge, 0.0)], 24, ["grey", "grey", "grey", "radome", "radome", "radome", "radome"])
	# the cabinet and the flood light on the ridge's fore side
	(top_, low_), fall = L["after"]["ridge"]["fore"], ridge - ROOF
	at = lambda y: Face((low_ + (top_ - low_) * (y - ROOF) / fall, y, 0), (fall, low_ - top_, 0))
	z, y, wide, tall = q["cabinet"]
	mesh += locker(at(y), rectangle(-z - wide / 2, -tall / 2, -z + wide / 2, tall / 2, 0.08), 0.12)
	coil = lambda points, r: sweep(bent([at(y).at(-z + a * wide, b * tall, h) for a, b, h in points], 2), r, 7)
	mesh += coil([(0.12, 0.42, 0.1), (0.12, 0.42, 0.18), (0.2, 0.1, 0.19), (-0.05, -0.05, 0.19), (0.05, -0.36, 0.19), (0.3, -0.3, 0.19), (0.34, 0.05, 0.19), (0.34, 0.05, 0.1)], 0.022)
	mesh += coil([(-0.38, 0.35, 0.1), (-0.38, 0.35, 0.17), (-0.38, -0.3, 0.17), (-0.38, -0.3, 0.1)], 0.045)
	for z, y in q["horns"]:
		mesh += hailer(at(y), -z, 0.0, 0.65)
	# three ribs down the fore face of the starboard fin, under its top
	fin = S.ramp(L["after"]["stub"]["curve"])
	for d in q["ribs"][2]:
		mesh += tube(*((fin(y) - 0.02, y, S.wall(fin(y), y) - d) for y in q["ribs"][:2]), 0.055, segments=10)
	# to port a pipe up the ridge, and a thin bar from its head across the fin with a hook at its end
	z, high, end = q["pipe"]
	x = fin(ROOF) + 0.11
	mesh += sweep(bent([(x, ROOF - 0.02, z), (x, high, z), (x, high, z - 0.16)], 2), 0.045, 10) + lathe((x, (ROOF + high) / 2 + 0.1, z), UP, [(0, 0.065), (0.06, 0.065)], 12)
	mesh += sweep(bent([(x, high, z - 0.1), (x, high, end), (x, high - 0.17, end), (fin(high - 0.2) - 0.02, high - 0.2, end)], 1), 0.018, 6)
	mesh += tube((x, high - 0.45, z), (fin(high - 0.45) - 0.02, high - 0.45, z), 0.018, segments=6)
	# the big whip, leaning aft from its plate
	foot, tip = np.array(q["whip"])
	mesh += lathe(foot, UP, [(-0.03, 0.22), (0.05, 0.22)], 16)
	mesh += lathe(foot, unit(tip - foot), [(0, 0.1), (0.5, 0.1), (0.52, 0.112)] + [(h + d, r) for h in (0.54, 0.63, 0.72) for d, r in ((0, 0.112), (0.005, 0.122), (0.03, 0.122), (0.035, 0.112))] + [(4.2, 0.07), (np.linalg.norm(tip - foot), 0.02)], 16, ["grey"] * 3 + (["black"] * 3 + ["grey"]) * 3 + ["grey"])
	x, z, foot, tip = q["finwhip"]
	mesh += lathe((x, foot, z), UP, [(-0.05, 0.16), (0.09, 0.13), (0.09, 0.22), (0.12, 0.22), (0.125, 0.075), (0.45, 0.036), (tip - foot, 0.012)], 16)
	# the loop of pipe on the roof, on low feet
	a, b, w = q["loop"]
	line = [(a, ROOF + 0.12, -w + 0.4), (a, ROOF + 0.12, w - 0.4), (a - 0.4, ROOF + 0.12, w), (b + 0.4, ROOF + 0.12, w), (b, ROOF + 0.12, w - 0.4), (b, ROOF + 0.12, -w + 0.4)]
	mesh += sweep(bent(line, 1), 0.035, 8)
	for x, z in ((a, -1.5), (a, 1.5), (b, -1.5), (b, 1.5), (a - 1.6, w), (a - 3.4, w), (a - 5.2, w)):
		mesh += box((x, ROOF + 0.05, z), (0.12, 0.12, 0.12))
	for x, z in q["mushrooms"]:
		mesh += mushroom(x, ROOF, z, 0.2, 0.4)
	x, z = q["box"]
	mesh += box((x, ROOF + 0.17, z), (0.55, 0.36, 0.5)) + whip((x + 0.15, ROOF + 0.33, z), (x + 0.15, ROOF + 1.6, z), 0.02, 0.008)
	x, z, r = q["round"][0]
	mesh += lathe((x, ROOF, z), UP, [(-0.02, r + 0.06), (0.14, r + 0.06), (0.14, r - 0.03), (0.08, r - 0.05), (0.08, 0.0)], 24, ["grey", "grey", "grey", "grey"])
	top, (x, z, long_, broad) = L["after"]["block"]["roof"], q["hatch"]
	mesh += box((x, top + 0.08, z), (long_, 0.2, broad)) + box((x, top + 0.2, z), (long_ + 0.06, 0.05, broad + 0.06))
	for x, z in q["covers"]:
		mesh += lathe((x, top, z), UP, [(-0.02, 0.27), (0.07, 0.27), (0.09, 0.22), (0.12, 0.0)], 18)
	x, z = q["slot"]
	mesh += box((x, top + 0.03, z), (0.7, 0.09, 0.22))
	return mesh


# --- the boat bays' doors, shut ----------------------------------------------

def bays():
	q = L["quarter"]
	x, y = -38.0, 9.2
	face, half = Side(x, y), Mesh()
	for x0, x1 in q["windows"]["x"]:
		for v in q["windows"]["y"]:
			h = q["windows"]["high"] / 2
			half += grated(face, rectangle(x0 - x, v - h - y, x1 - x, v + h - y, 0.21, 5), 0.05)
	# the small cover abaft it, and the lipped outlet ahead
	x0, y0, x1, y1 = q["cover"]
	outline = rectangle(x0 - x, y0 - y, x1 - x, y1 - y, 0.04, 2)
	half += face.ring(outline, inset(outline, 0.03), 0.02, 0.01) + face.slab(inset(outline, 0.045), 0.012, 0.0)
	x0, y0, x1 = q["hood"]
	face = Side(x0, y0)
	half += face.slab(rectangle(0, 0, x1 - x0, 0.09), 0.16, 0.01) + face.slab(rectangle(-0.02, -0.12, x1 - x0 + 0.02, 0.0), 0.02, 0.0, "dark")
	half += sweep([face.at(-0.35, -0.02, 0.03), face.at(-0.35, -0.2, 0.09), face.at(-0.28, -0.27, 0.08), face.at(-0.25, -0.2, 0.05)], 0.018, 6)
	# the hooded slot abaft each Phalanx, what works it at its fore end, and what hangs under it
	x0, y0, x1, out = q["slot"]
	face, long_ = Side(x0, y0), x1 - x0
	half += face.slab(rectangle(0, 0, long_, 0.05), out, 0.01) + face.slab(rectangle(0.02, -0.13, long_ - 0.02, 0.0), 0.012, 0.0, "dark")
	for u in (0.0, long_ - 0.03):
		half += face.slab(rectangle(u, -0.14, u + 0.03, 0.0), out * 0.45, 0.01)
	half += face.slab(rectangle(long_ - 0.12, 0.05, long_ - 0.02, 0.13), 0.12, 0.01) + face.slab(rectangle(long_ * 0.52, 0.2, long_ * 0.52 + 0.07, 0.23), 0.03, 0.01)
	u = long_ * 0.45
	half += face.slab(rectangle(u - 0.025, -0.23, u + 0.025, -0.13), 0.05, 0.01) + face.slab(rectangle(u - 0.055, -0.4, u + 0.055, -0.23), 0.1, 0.01)
	# an opening behind slats abaft it, to port alone
	corners = q["opening"]
	x, y = np.mean(corners, axis=0)
	return half.both() + louvre(Side(x, y), rounded([(a - x, b - y) for a, b in corners], 0.05, 3)).mirrored()


# --- the quarterdeck's edge ------------------------------------------------------

def foot(x, inward=0.05, up=0.0):
	y, z = S.edge(x)
	return np.array([x, y + up, z - inward])


def nets():
	q, half = L["quarter"], Mesh()
	up = np.array([0, q["high"], -q["lean"]])
	for a, b in zip(q["nets"], q["nets"][1:]):
		half += net(foot(a, up=0.05), foot(b, up=0.05), up)
	a, b, count = q["rail"]
	half += rail([foot(x) for x in np.linspace(a, b, count + 1)], q["high"], q["bars"], 9.0, 0.023, (0, 0, -q["lean"]), post=0.03)
	mesh = half.both()
	y = S.edge(-75.9)[0]
	x = S.transom_x(y) + 0.08
	for a, b in zip(q["stern"], q["stern"][1:]):
		mesh += net((x, y + 0.05, a), (x, y + 0.05, b), np.array([q["lean"], q["high"], 0]))
	return mesh


def bell(centre, axis, radius, deep, paint="flare"):
	# A fairlead's polished mouth: a lip rolled out from its throat to each side
	lip, throat = radius * 0.24, radius * 0.6
	arc = [(deep / 2 - lip + lip * math.sin(t), radius - lip + lip * math.cos(t)) for t in np.linspace(math.pi * 0.95, -math.pi * 0.35, 9)]
	profile = [(a, r) for a, r in arc] + [(-a, r) for a, r in arc[::-1]]
	mesh = shell(centre, axis, [(a, max(r, throat)) for a, r in profile], 36)
	mesh.paints = [paint] * len(mesh.paints)
	return mesh


def mouth(face, u, v, radius, plug=False):
	# A round lead through the plating, flared like a trumpet to its throat, which is open or has a plug set in it
	profile = [(-0.01, 1.0), (0.03, 1.0), (0.062, 0.97), (0.075, 0.92), (0.072, 0.86), (0.058, 0.78), (0.036, 0.69), (0.014, 0.61), (0.006, 0.57), (0.006, 0)]
	mesh = lathe(face.at(u, v, 0), face.normal, [(h, r * radius) for h, r in profile], 40, ["flare"] * (len(profile) - 2) + ["black"])
	if plug:
		mesh += lathe(face.at(u, v, 0), face.normal, [(0, radius * 0.56), (0.03, radius * 0.56), (0.045, radius * 0.5), (0.045, 0)], 28)
	return mesh


def slatted(face, outline, count):
	# An opening closed by broad slats, dark between them, the topmost gap the widest
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	step = (v1 - v0) / (count + 0.4)
	mesh = face.slab(rectangle(u0, v0, u1, v1, min(0.1, (u1 - u0) / 4), 4), 0.011, 0.0, "dark")
	for k in range(count):
		low, high = v0 + step * k + 0.3 * step, v0 + step * k + 0.95 * step
		blade = [face.at(u, v, h) for v, h in ((low, 0.037), (high, 0.013), (low, 0.01)) for u in (u0 + 0.012, u1 - 0.012)]
		mesh += Mesh().add(blade, [(0, 1, 3, 2), (4, 5, 1, 0), (0, 2, 4), (1, 5, 3), (2, 3, 5, 4)]).outward()
	return mesh


def parted(line, x, y, radius):
	# A convex-footed outline, whole where a round hole at (x, y) misses it, else its two halves beside the hole
	left, right = min(p for p, _ in line), max(p for p, _ in line)
	if not left < x < right:
		return [line]
	hits = sorted(h0 + (h1 - h0) * (x - p0) / (p1 - p0) for (p0, h0), (p1, h1) in zip(line, line[1:] + line[:1]) if (p0 - x) * (p1 - x) < 0)
	out = []
	for s in (-1, 1):
		side = [p for p in line if (p[0] - x) * s > 0]
		first = next(i for i, p in enumerate(line) if (p[0] - x) * s > 0 >= (line[i - 1][0] - x) * s)
		side = [line[(first + i) % len(line)] for i in range(len(side))]
		ends = (hits[-1], hits[0]) if side[0][1] > side[-1][1] else (hits[0], hits[-1])
		arc = [(x + s * radius * math.sin(t), y - radius * math.cos(t)) for t in np.linspace(0, math.pi, 13)]
		out.append([(x, ends[0])] + side + [(x, ends[1])] + (arc if ends[1] == hits[0] else arc[::-1]))
	return out


def gear():
	q, half = L["quarter"], Mesh()
	lean = lambda x, h, w=0.0: foot(x, 0.03 + q["lean"] * h / q["high"] + w, h)
	# the bell fairlead on its foot, between two plates that carry on the rails' slope
	x, h, r = q["bell"]
	y, z = S.edge(x)
	half += bell((x, y + h + 0.05, z - 0.16), (0, 0, 1), r + 0.06, 0.34)
	skirt = [(x + 0.47, 0.02), (x + 0.33, 0.3), (x + 0.3, 0.02 + h * 0.6), (x - 0.3, 0.02 + h * 0.6), (x - 0.33, 0.3), (x - 0.47, 0.02)]
	for s0, s1 in (((x + 0.47), (x + 0.2)), ((x - 0.47), (x - 0.2))):
		half += loft([[(s0, y, w), (s1, y, w), (s1, y + 0.18, w), (s0 + (s1 - s0) * 0.5, y + h, w)] for w in (z - 0.28, z - 0.04)], "flare").outward()
	a, b = q["flange"]
	half += loft([[(p, y - 0.07, S.edge(p)[1] + 0.07), (p, y + 0.03, S.edge(p)[1] + 0.07), (p, y + 0.03, S.edge(p)[1] - 0.45), (p, y - 0.07, S.edge(p)[1] - 0.45)] for p in (a, b)], "dark").outward()
	n = unit((0, q["lean"], q["high"]))
	for line in q["plates"]:
		for outline in parted(line, q["bell"][0], q["bell"][1], q["bell"][2] - 0.04):
			c = [np.array(lean(p, h)) for p, h in outline]
			turned = sum(np.cross(a, b) for a, b in zip(c, c[1:] + c[:1])) @ n
			half += plate(c if turned > 0 else c[::-1], n, 0.0, 0.03)
		c = [np.array(lean(p, h)) for p, h in line]
		square = unit(sum(np.cross(a, b) for a, b in zip(c, c[1:] + c[:1])))
		face = Face(sum(c) / len(c), square if square @ n > 0 else -square)
		half += _studs(face, inset([face.flat(lean(p, h)) for p, h in line], 0.06), 0.24, 0.012, 0.0)
		p = min(line, key=lambda k: abs(k[1] - 1.2))[0]
		half += tube(lean(p, 1.0, 0.03), foot(p, 0.75, 0.02), 0.03, segments=8)
	# the dark treads let into the edge, and what hangs on the plating below
	for a, b in q["pads"]:
		half += loft([[(p, y_ - 0.07, z_ + 0.05), (p, y_ + 0.03, z_ + 0.05), (p, y_ + 0.03, z_ - 0.12), (p, y_ - 0.07, z_ - 0.12)] for p in (a, b) for y_, z_ in [S.edge(p)]], "dark").outward()
	x, y = q["fairlead"][:2]
	half += mouth(Side(x, y), 0, 0, q["fairlead"][2])
	x0, y0, x1, y1 = q["lightbox"]
	face = Side(x0, y0)
	half += face.slab(rectangle(0, 0, x1 - x0, y1 - y0), 0.17, 0.02) + face.slab(rectangle(-0.05, y1 - y0 - 0.16, x1 - x0 + 0.05, y1 - y0), 0.012, 0.0, "dark")
	half += sweep([face.at(-0.3, y1 - y0, 0.02), face.at(-0.3, y1 - y0 - 0.3, 0.12), face.at(-0.24, y1 - y0 - 0.38, 0.1)], 0.018, 6)
	x, y = q["bracket"]
	face = Side(x, y)
	half += face.slab(rectangle(-0.07, -0.12, 0.07, 0.12), 0.14, 0.02) + face.slab(rectangle(-0.03, -0.2, 0.03, 0.1), 0.2, 0.0)
	# the rafts on their sloped rack
	deck = S.edge(-48.7)[0]
	for x, z, y in q["rafts"]:
		half += canister((x, y, z))
	x = q["rafts"][0][0]
	for s in (-0.42, 0.42):
		(z0, y0), (z1, y1) = q["skids"]
		half += loft([[(x + s + e, y, z) for z, y in ((z0, y0 - 0.12), (z1, y1 - 0.12), (z1, y1), (z0, y0))] for e in (-0.045, 0.045)], "wood").outward()
		half += tube((x + s, 7.08, 9.62), (x + s, 7.36, 8.13), 0.03, segments=8)
		half += tube((x + s, deck, 9.62), (x + s, 7.62, 9.62), 0.025, segments=8) + tube((x + s, deck, 8.13), (x + s, 8.0, 8.13), 0.025, segments=8)
	half += tube((x - 0.75, 7.62, 9.62), (x + 0.75, 7.62, 9.62), 0.022, segments=8) + tube((x - 0.6, 7.6, 8.13), (x + 0.6, 7.6, 8.13), 0.022, segments=8)
	# the wooden ladder against her side, its lifebuoy and light
	a, b, high = q["ladder"]
	line = [foot(a, 0.09, 0.0), foot(a, 0.09 + 0.42 * high, high), foot(b, 0.09 + 0.42 * high, high), foot(b, 0.09, 0.0)]
	for p, r in zip(line, line[1:]):
		half += tube(p, r, 0.03, segments=8, paint="wood")
	half += torus((a - 0.12, 7.86, 9.18), (1, 0, 0), 0.31, 0.06, "orange", 4)
	half += tube((a - 0.12, 7.5, 9.18), (a - 0.12, 8.32, 9.18), 0.025, segments=6, paint="wood") + tube((a - 0.12, 8.25, 9.45), (a - 0.12, 8.25, 8.75), 0.025, segments=6, paint="wood")
	half += tube((a - 0.12, 8.25, 8.75), (a - 0.12, deck, 8.75), 0.025, segments=6, paint="wood")
	half += lathe(foot(b, 0.32, 0.42), unit((0, 1, -0.42)), [(-0.2, 0.0), (-0.2, 0.05), (-0.02, 0.06), (0.0, 0.085), (0.16, 0.085), (0.2, 0.05), (0.3, 0.04), (0.3, 0)], 14, "yellow")
	# the bollards on their plate
	k = q["bollards"]
	x0, x1, z0, z1 = k["base"]
	half += prism([(x0, z1), (x0, z0), (x1, z0), (x1, z1)], deck - 0.12, deck + 0.05, [(x0 - 0.1, z1 - 0.08), (x0 - 0.1, z0 + 0.08), (x1 + 0.1, z0 + 0.08), (x1 + 0.1, z1 - 0.08)])
	for x in k["x"]:
		r, h = k["radius"], k["high"]
		half += lathe((x, deck, k["z"]), UP, [(0.0, r + 0.05), (0.07, r + 0.03), (0.09, r), (h - 0.1, r), (h - 0.08, r + 0.045), (h - 0.01, r + 0.045), (h, r + 0.02), (h, 0)], 28, "steel")
	mesh = half.both()
	# something hooded in canvas on a post beside the bell, to port only
	x, z, h = q["hooded"]
	z = -z
	mesh += lathe((x, deck, z), UP, [(-0.03, 0.12), (0.04, 0.12), (0.05, 0.05), (h - 0.55, 0.05)], 12)
	mesh += lathe((x, deck, z), UP, [(h - 0.62, 0.0), (h - 0.62, 0.17), (h - 0.42, 0.29), (h - 0.18, 0.31), (h - 0.04, 0.2), (h, 0.0)], 9, "canvas")
	return mesh


# --- the flat stern ----------------------------------------------------------------

def stern():
	q, face, mesh = L["stern"], walls.wall("stern"), Mesh()
	for a, count in zip(q["louvres"], q["slats"]):
		mesh += slatted(face, patch("stern", face, *a), count)
	for z, y, r in q["bells"]:
		mesh += mouth(face, *spot("stern", face, z, y), r)
	for a in q["panels"]:
		outline = patch("stern", face, *a, 0.1)
		mesh += face.ring(outline, inset(outline, 0.014), 0.004, 0.0, "black") + face.slab(inset(outline, 0.014), 0.014, 0.0)
	plate_ = Face(face.origin + face.normal * 0.014, face.normal)
	wide, high, radius, rim = q["window"]
	for z, y in sum(q["windows"], []):
		u, v = spot("stern", face, z, y)
		outer = rectangle(u - wide / 2, v - high / 2, u + wide / 2, v + high / 2, radius, 6)
		inner = inset(outer, rim)
		mesh += plate_.ring(outer, inner, 0.012, 0.0, "gasket") + ribs(plate_, inner, 0.055, False, 0.3, 0.002, 0.008, ("pot", "mesh"))
	for z, y in q["drains"]:
		mesh += plate_.slab(ellipse(0.035, 0.035, 12, spot("stern", face, z, y)), 0.004, 0.0, "dark")
	hole = patch("stern", face, *q["hole"])
	mesh += face.ring(inset(hole, -0.05), inset(hole, 0.004), 0.02, 0.01)
	outline = patch("stern", face, q["hole"][0] - 0.16, q["hole"][1] + 0.16, q["hole"][2] + 0.16, q["hole"][3] - 0.16, 0.06)
	mesh += face.ring(outline, inset(outline, 0.02), 0.01, 0.005)
	# the towing and stern lights, one over the other on an arm
	z, y, reach, tall = q["lights"]
	foot = np.array([S.transom_x(y), y, z])
	mesh += box(foot - (reach / 2, 0, 0), (reach + 0.1, 0.11, 0.13)) + face.slab(rectangle(*(np.asarray(face.flat(foot)) - (0.12, 0.12)), *(np.asarray(face.flat(foot)) + (0.12, 0.12))), 0.02, 0.01)
	for s in (1, -1):
		c = foot + (-reach + 0.09, s * 0.055, 0)
		mesh += lathe(c, UP * s, [(0, 0.09), (0.03, 0.09), (0.03, 0.075), (tall - 0.05, 0.075), (tall - 0.05, 0.095), (tall, 0.08)], 16, ["grey", "grey", "glass", "grey", "grey"])
		# the screens that keep each lamp to its own arc
		mesh += box(c + (0.09, s * tall / 2, 0), (0.02, tall, 0.2))
	for a in q["strips"]:
		mesh += ribbed("stern", face, *a)
	return mesh


MAKES = (fitted, office, store, jambs, roof, bays, nets, gear, stern)


def fixed():
	mesh = Mesh()
	for make in MAKES:
		mesh += make()
	return mesh


if __name__ == "__main__":
	for make in MAKES:
		print(make.__name__, len(make().faces))
	for name, (mesh, parent, hinge) in leaves().items():
		print(name, parent, [round(float(q), 2) for q in hinge], len(mesh.faces))
