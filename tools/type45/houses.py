# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands on HMS Defender's houses from the bridge house aft: the fittings on
# their walls, the 30 mm guns' platforms, the funnel's top, the after mast, the
# after uptakes, and the gear in the waist.
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

import ship as S
import walls
from kit import _slab, _studs, across, along, bent, brow, door, framed, ladder, lamp, locker, louvre, mushroom, pan_camera, put, torus, whip
from masts import horn
from shape import Face, Mesh, UP, area, basis, box, ellipse, inset, lathe, loft, plate, prism, rail, rectangle, sweep, tube, turn, unit

L = S.L
DECK = S.S["deck"]


# --- on the walls -----------------------------------------------------------

def spot(name, face, a, y):
	return face.flat(put(face, x=a, y=y) if walls.lengthwise(name) else put(face, z=a, y=y))


def patch(name, face, a0, y0, a1, y1, radius=0.0):
	return (along if walls.lengthwise(name) else across)(face, a0, y0, a1, y1, radius)


def louvre_(name, face, a0, y0, a1, y1, bars=0, proud=0.05):
	# A plate of fine mesh in a bolted frame
	return framed(face, patch(name, face, a0, y0, a1, y1), proud, bars)


def flood(name, face, a, y):
	return flood_light(face, *spot(name, face, a, y))


def flood_light(face, u, v):
	# A flood light on its bracket, its glass looking down and out
	c = face.at(u, v, 0.3)
	out = unit(face.normal * 0.75 - UP * 0.65)
	mesh = tube(face.at(u, v, -0.01), face.at(u, v, 0.24), 0.035, segments=8)
	mesh += face.slab(rectangle(u - 0.09, v - 0.09, u + 0.09, v + 0.09), 0.025, 0.01)
	a_, b_, n = basis(out)
	ring = lambda w, h, d: [c + a_ * x * w + b_ * z * h + n * d for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	mesh += loft([ring(0.16, 0.08, -0.13), ring(0.27, 0.14, 0.04), ring(0.27, 0.14, 0.1)], "white")
	mesh.add(ring(0.24, 0.115, 0.104), [(0, 1, 2, 3)], "glass")
	return mesh


def camera(name, face, a, y):
	u, v = spot(name, face, a, y)
	return pan_camera(face, u, v)


def pan(name, face, a, y):
	# One of the spot lamps on the funnel's side: a small drum over its box, black
	# round the lens, turned aft and outboard, its cable looped to the wall
	u, v = spot(name, face, a, y)
	c = face.at(u, v + 0.13, 0.24)
	way = unit(face.normal * 0.7 + np.array([-0.7, -0.12, 0]))
	mesh = face.slab(rectangle(u - 0.13, v - 0.05, u + 0.13, v - 0.02), 0.34, 0.01) + box(face.at(u, v + 0.02, 0.22), (0.15, 0.1, 0.12), [face.right, face.up, face.normal], paint="pot")
	mesh += sweep([c - way * 0.16, c - way * 0.22 + UP * 0.12, face.at(u, v, 0.02) - way * 0.12 + UP * 0.3], 0.01, 5, "black")
	return mesh + lathe(c, way, [(-0.18, 0.03), (-0.17, 0.05), (0.0, 0.05), (0.01, 0.072), (0.07, 0.078), (0.068, 0.062), (0.03, 0.04), (0.03, 0.0)], 16, ["pot", "pot", "pot", "black", "black", "black", "white"])


def channel(name, face, a0, y0, a1, y1):
	# The guide let into the wall for the fuelling hose's fitting: two rails and a dark track
	outline = patch(name, face, a0, y0, a1, y1)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	mesh = face.slab(rectangle(u0 + 0.01, v0 + 0.01, u1 - 0.01, v1 - 0.01), 0.02, 0.0, "dark", "grey")
	for a, b in ((u0, u0 + 0.12), (u1 - 0.12, u1)):
		mesh += face.slab(rectangle(a, v0, b, v1), 0.2, 0.0)
	mesh += face.slab(rectangle(u0 - 0.01, v1 - 0.1, u1 + 0.01, v1 + 0.06), 0.26, 0.0)
	for v in np.arange(v0 + 0.6, v1 - 0.4, 0.95):
		mesh += face.slab(rectangle(u0 + 0.1, v - 0.03, u1 - 0.1, v + 0.03), 0.06, 0.0)
	c = (u0 + u1) / 2
	return mesh + face.slab(rectangle(c - 0.16, v0 + 1.6, c + 0.16, v0 + 2.1), 0.3, 0.0) + lathe(face.at(c, v0 + 1.85, 0.28), face.normal, [(0, 0.13), (0.1, 0.13), (0.1, 0.08), (0.06, 0)], 16, ["grey", "grey", "dark"])


def trunk(name, face, a0, y0, a1, y1, deep):
	return face.slab(patch(name, face, a0, y0, a1, y1), deep, 0.01)


def pipe(name, face, a0, y0, a1, y1):
	(u0, v0), (u1, v1) = spot(name, face, a0, y0), spot(name, face, a1, y1)
	mesh = sweep([face.at(u0, v0, -0.01), face.at(u0, v0, 0.09), face.at(u1, v1, 0.09)], 0.03, 8)
	for t in np.arange(0.12, 0.99, 0.22):
		u, v = u0 + (u1 - u0) * t, v0 + (v1 - v0) * t
		mesh += face.slab(rectangle(u - 0.06, v - 0.02, u + 0.06, v + 0.02), 0.13, 0.0)
	return mesh


def door_(name, face, a0, y0, a1, y1):
	outline = patch(name, face, a0, y0, a1, y1)
	return door(face, outline) + brow(face, outline)


def slats(name, face, a0, y0, a1, y1):
	outline = patch(name, face, a0, y0, a1, y1)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	mesh = door(face, outline, handle=True) + brow(face, outline)
	return mesh + grille(face, u0 + 0.14, v0 + 0.55, u1 - 0.22, v1 - 0.25, 0.03)


def grille(face, u0, v0, u1, v1, low=0.0, pitch=0.07):
	mesh = face.slab(rectangle(u0, v0, u1, v1), low + 0.004, -low + 0.001, "pot")
	for v in np.arange(v0 + 0.04, v1 - 0.03, pitch):
		mesh += loft([[face.at(u, v + d, low + h) for d, h in ((-0.018, 0.034), (0.018, 0.002), (0.026, 0.002), (-0.01, 0.038))] for u in (u0, u1)])
	return mesh


def box_(name, face, a0, y0, a1, y1, deep=0.25, paint="grey"):
	made = locker(face, patch(name, face, a0, y0, a1, y1), deep, abs(a1 - a0) > 0.3)
	made.paints = [paint] * len(made.paints)
	return made


def ladder_(name, face, a0, y0, a1, y1):
	outline = patch(name, face, a0, y0, a1, y1)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	return ladder(face, u0, u1, v0, v1)


def lamp_(name, face, a, y):
	return lamp(face, *spot(name, face, a, y), 0.26, 0.18)


def horn_(name, face, a, y):
	u, v = spot(name, face, a, y)
	return horn(face, u, v, 0.17, 0.3)


def gooseneck(name, face, a, y):
	# A vent's pipe out of the wall, up and over, its mouth looking down (baltops-middle)
	u, v = spot(name, face, a, y)
	line = [(0.0, -0.02), (0.0, 0.09), (0.05, 0.16), (0.22, 0.19), (0.3, 0.25), (0.3, 0.36), (0.22, 0.42), (0.02, 0.44)]
	mesh = lathe(face.at(u, v, 0), face.normal, [(-0.01, 0.085), (0.02, 0.085)], 14) + sweep(bent([face.at(u, v + d, h) for d, h in line], 1), 0.045, 10)
	return mesh + lathe(face.at(u, v + 0.03, 0.441), -face.up, [(-0.02, 0.056), (0.012, 0.056), (0.012, 0.04), (0.002, 0.0)], 12, ["grey", "grey", "black"])


def hook(name, face, a, y):
	# A stay's arm: a short bar out from its pad, its end turned up
	u, v = spot(name, face, a, y)
	mesh = face.slab(rectangle(u - 0.05, v - 0.07, u + 0.05, v + 0.07), 0.02, 0.01)
	return mesh + sweep([face.at(u, v, 0), face.at(u, v + 0.02, 0.36), face.at(u, v + 0.09, 0.38)], 0.018, 6)


def eye(name, face, a, y):
	# A short stub from its pad, turned up at its end
	u, v = spot(name, face, a, y)
	mesh = face.slab(rectangle(u - 0.035, v - 0.05, u + 0.035, v + 0.05), 0.012, 0.01, "black", "black")
	return mesh + sweep([face.at(u, v, 0), face.at(u, v + 0.02, 0.17), face.at(u, v + 0.06, 0.19)], 0.014, 6, "black")


def strap(name, face, a, y0, y1):
	# A strip up the wall over a joint, clipped to it on its after side
	(u, high), (_, low) = spot(name, face, a, y0), spot(name, face, a, y1)
	aft = -0.05 if spot(name, face, a - 1, y0)[0] < u else 0.05
	mesh = face.slab(rectangle(u - 0.03, low, u + 0.03, high), 0.05, 0.0)
	for v in np.arange(high - 0.43, low + 0.1, -0.8):
		mesh += face.slab(rectangle(u + aft - 0.06, v - 0.02, u + aft + 0.06, v + 0.02), 0.07, 0.0)
	return mesh


def hydrant(name, face, a, y):
	u, v = spot(name, face, a, y)
	mesh = sweep([face.at(u, v - 1.1, 0.1), face.at(u, v + 0.1, 0.1), face.at(u + 0.12, v + 0.2, 0.1), face.at(u + 0.12, v + 0.2, -0.01)], 0.035, 8)
	mesh += lathe(face.at(u, v, 0.08), face.normal, [(0, 0.05), (0.14, 0.05), (0.15, 0.03), (0.2, 0.03)], 12) + lathe(face.at(u, v, 0.27), face.normal, [(0, 0.09), (0.02, 0.09)], 14, "red")
	mesh += lathe(face.at(u, v - 0.22, 0.1), unit(face.normal - UP * 0.6), [(0, 0.045), (0.16, 0.045), (0.17, 0.06), (0.22, 0.06)], 12, "red")
	return mesh + face.slab(rectangle(u - 0.55, v - 0.25, u - 0.18, v + 0.12), 0.2, 0.01)


def valve(name, face, a, y):
	u, v = spot(name, face, a, y)
	return lathe(face.at(u, v, 0), face.normal, [(-0.01, 0.03), (0.14, 0.03)], 8) + lathe(face.at(u, v, 0.14), face.normal, [(0, 0.09), (0.025, 0.09)], 14, "red")


def sign(name, face, a0, y0, a1, y1, paint):
	return face.slab(patch(name, face, a0, y0, a1, y1), 0.012, 0.0, paint)


def port(name, face, a0, y0, a1, y1):
	# A dark window with round ends, in a rim
	outline = patch(name, face, a0, y0, a1, y1, abs(a1 - a0) / 2 - 0.01)
	return face.ring(inset(outline, -0.05), outline, 0.03, 0.01) + face.slab(outline, 0.008, 0.0, "dark")


def cowl(name, face, a0, y0, a1, y1):
	# A small hood over an outlet, open below
	outline = patch(name, face, a0, y0, a1, y1)
	(u0, v0), (u1, v1) = np.min(outline, 0), np.max(outline, 0)
	ring = lambda u: [face.at(u, v, h) for v, h in ((v1, -0.01), (v1 - 0.08, 0.14), (v0 + 0.12, 0.3), (v0, 0.28), (v0 + 0.06, -0.01))]
	mesh = loft([ring(u0), ring(u1)]).outward()
	return mesh + face.slab(rectangle(u0 + 0.04, v0 - 0.1, u1 - 0.04, v0 + 0.05), 0.05, 0.0, "dark")


def badge(name, face, a, y):
	# The crest's pale disc on its stand-offs; the crest itself is painted
	q = L["badge"]
	u, v = spot(name, face, a, y)
	c, r, h = face.at(u, v, 0), q["radius"], q["proud"]
	mesh = lathe(c, face.normal, [(h - 0.03, r), (h, r)], 48, "badge")
	for k in range(6):
		t = 2 * math.pi * k / 6
		p = face.at(u + 0.8 * r * math.cos(t), v + 0.8 * r * math.sin(t), 0)
		mesh += tube(p - face.normal * 0.01, p + face.normal * (h - 0.02), 0.03, segments=8)
	return mesh


def hatch(name, face, a0, y0, a1, y1):
	outline = patch(name, face, a0, y0, a1, y1)
	return face.ring(outline, inset(outline, 0.05), 0.04, 0.01) + face.slab(inset(outline, 0.07), 0.025, 0.0)


def bottles(name, face, a0, y0, a1, y1, count):
	# Gas bottles in a row, strapped to the wall
	(u0, v0), (u1, v1) = spot(name, face, a0, y0), spot(name, face, a1, y1)
	low, high = min(v0, v1), max(v0, v1)
	r = min(0.13, abs(u1 - u0) / count * 0.42)
	up = unit(UP - face.normal * (UP @ face.normal))
	mesh = Mesh()
	for u in np.linspace(min(u0, u1) + r, max(u0, u1) - r, count):
		long_ = high - low
		mesh += lathe(face.at(u, low, r + 0.05), up, [(0, r), (long_ - r * 1.3, r), (long_ - r * 0.6, r * 0.75), (long_ - r * 0.3, r * 0.3), (long_, r * 0.3)], 14)
	for v in (low + (high - low) * 0.25, low + (high - low) * 0.65):
		mesh += face.slab(rectangle(min(u0, u1) - 0.04, v - 0.02, max(u0, u1) + 0.04, v + 0.02), 2 * r + 0.07, 0.0) if count < 4 else face.slab(rectangle(min(u0, u1), v - 0.02, max(u0, u1), v + 0.02), 0.08, 0.0)
	return mesh


def cluster(name, face, a, y0, y1, r):
	# Four white bottles in two rows, their necks up in the box over them (baltops-aft)
	(u, low), (_, high) = spot(name, face, a, y0), spot(name, face, a, y1)
	along_ = 1 if spot(name, face, a + 1, y0)[0] > u else -1
	mesh = Mesh()
	for x, h in ((0, 0.4), (0.35, 0.4), (-0.27, 0.18), (0.08, 0.18)):
		mesh += lathe(face.at(u + along_ * x, low, h), face.up, [(0, 0.0), (0, r * 0.5), (r * 0.18, r * 0.85), (r * 0.5, r), (high - low, r)], 16, "white")
	return mesh


def cables(name, face, a0, y0, a1, y1, count):
	# Cables down the wall from a gland to a box
	(u0, v0), (u1, v1) = spot(name, face, a0, y0), spot(name, face, a1, y1)
	mesh = face.slab(rectangle(u0 - 0.38, v0 - 0.12, u0 + 0.38, v0 + 0.16), 0.03, 0.01, "dark", "grey") + face.ring(rectangle(u0 - 0.43, v0 - 0.17, u0 + 0.43, v0 + 0.21), rectangle(u0 - 0.38, v0 - 0.12, u0 + 0.38, v0 + 0.16), 0.12, 0.01)
	for k in np.linspace(-1, 1, count):
		mesh += sweep([face.at(u0 + 0.3 * k, v0, 0.02), face.at(u0 + 0.3 * k, v0 - 0.12, 0.05), face.at(u1 + 0.3 * k, v1, 0.05)], 0.018, 5)
	for t in np.linspace(0.15, 0.9, 5):
		u, v = u0 + (u1 - u0) * t, v0 + (v1 - v0) * t
		mesh += face.slab(rectangle(u - 0.36, v - 0.02, u + 0.36, v + 0.02), 0.055, 0.0)   # over the wall, which stands up to 35 mm out of the face
	return mesh


def slants(name, face, a0, y0, a1, y1, pitch):
	# Broad blades across a framed opening, as dark between them as they are wide (baltops-middle)
	outline = patch(name, face, a0, y0, a1, y1)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	mesh = face.ring(outline, inset(outline, 0.06), 0.06, 0.01) + face.slab(inset(outline, 0.06), 0.011, 0.0, "dark")
	for v in np.arange(v0 + 0.1, v1 - 0.08, pitch):
		mesh += loft([[face.at(u, v + d, h) for d, h in ((-0.023, 0.052), (0.014, 0.014), (0.024, 0.016), (-0.011, 0.058))] for u in (u0 + 0.05, u1 - 0.05)])
	for u in np.linspace(u0, u1, 6)[1:-1]:
		mesh += face.slab(rectangle(u - 0.02, v0 + 0.05, u + 0.02, v1 - 0.05), 0.064, 0.0)
	return mesh


def intake(name, face, a0, y0, a1, y1, a2, pitch=0.083):
	# The block's great air intake: blades as deep as the gaps between them, stiffened every 0.39 m, between
	# posts at its ends and one at a2, over a sill
	(u0, v1), (u1, v0), (u2, _) = spot(name, face, a0, y0), spot(name, face, a1, y1), spot(name, face, a2, y1)
	u0, u1 = min(u0, u1), max(u0, u1)
	mesh = face.slab(rectangle(u0, v0, u1, v1), 0.011, 0.0, "dark")
	for u in (u0, u1, u2):
		mesh += face.slab(rectangle(u - 0.04, v0 - 0.02, u + 0.04, v1), 0.11, 0.0)
	mesh += face.slab(rectangle(u0 - 0.05, v0 - 0.05, u1 + 0.05, v0 + 0.01), 0.13, 0.0) + face.slab(rectangle(u0 - 0.05, v1 - 0.03, u1 + 0.05, v1 + 0.02), 0.07, 0.0)
	low, middle, high = u0, u2, u1
	for a, b in ((low, middle), (middle, high)):
		for v in np.arange(v1 - 0.09, v0 + 0.03, -pitch):
			mesh += loft([[face.at(u, v + d, h) for d, h in ((-0.024, 0.055), (0.016, 0.012), (0.026, 0.014), (-0.012, 0.061))] for u in (a + 0.03, b - 0.03)])
		count = int(round((b - a) / 0.39))
		for u in np.linspace(a, b, count + 1)[1:-1]:
			mesh += face.slab(rectangle(u - 0.012, v0, u + 0.012, v1 - 0.02), 0.066, 0.0)
	return mesh


def wheel(name, face, a, y, r):
	# A watertight door's handwheel
	u, v = spot(name, face, a, y)
	mesh = lathe(face.at(u, v, 0), face.normal, [(0, 0.03), (0.13, 0.03), (0.14, 0.0)], 10) + torus(face.at(u, v, 0.12), face.normal, r - 0.014, 0.014, "grey", None, 24, 6)
	for t in (90, 210, 330):
		mesh += tube(face.at(u, v, 0.12), face.at(u + (r - 0.014) * math.cos(math.radians(t)), v + (r - 0.014) * math.sin(math.radians(t)), 0.12), 0.01, segments=5)
	return mesh


KINDS = {"wheel": wheel, "louvre": louvre_, "flood": flood, "camera": camera, "pan": pan, "channel": channel, "trunk": trunk, "pipe": pipe, "door": door_, "slats": slats, "box": box_, "ladder": ladder_, "lamp": lamp_, "horn": horn_, "gooseneck": gooseneck, "hook": hook,
	"hydrant": hydrant, "valve": valve, "sign": sign, "port": port, "badge": badge, "cowl": cowl, "hatch": hatch, "bottles": bottles, "cluster": cluster, "cables": cables, "slants": slants, "intake": intake, "eye": eye, "strap": strap}


def fitted():
	mesh = Mesh()
	for kind, name, side, *where in L["houses"]["list"]:
		made = KINDS[kind](name, walls.wall(name), *where)
		if side != "port":
			mesh += made
		if side != "starboard":
			mesh += made.mirrored()
	return mesh


# --- the 30 mm guns' platforms ----------------------------------------------

def net(a, b, up, posts=True):
	# A frame of pipe with cord across it, hinged along its foot from a to b
	a, b, up = np.asarray(a, float), np.asarray(b, float), np.asarray(up, float)
	way, high = unit(b - a), float(np.linalg.norm(up))
	a, b, up = a + way * 0.05, b - way * 0.05, unit(up)
	long_ = float(np.linalg.norm(b - a))
	at = lambda s, t: a + way * s + up * t
	mesh = sweep([at(0, 0), at(0, high), at(long_, high), at(long_, 0)], 0.026, 8, "rail") + tube(at(0, 0.08), at(long_, 0.08), 0.022, segments=8, paint="rail")
	for k in range(1, int(round((high - 0.08) / 0.13))):
		t = 0.08 + (high - 0.08) * k / round((high - 0.08) / 0.13)
		mesh += tube(at(0, t), at(long_, t), 0.006, segments=3, paint="net", smooth=False)
	count = int(round(long_ / 0.13))
	for k in range(1, count):
		mesh += tube(at(long_ * k / count, 0.08), at(long_ * k / count, high), 0.006, segments=3, paint="net", smooth=False)
	for s in ((0.12, long_ - 0.12) if posts else ()):
		mesh += box(at(s, -0.01), (0.12, 0.16, 0.112), [way, UP, unit(np.cross(way, UP))], paint="grey")
	return mesh


def platforms():
	q, half = L["platform"], Mesh()
	plan, top, low = [np.array(p, float) for p in q["plan"]], q["top"], q["low"]
	# the slab, its inner edge run in to the wall
	inner = [(plan[-1][0], 4.4), (plan[0][0], 4.4)]
	outline = [tuple(p) for p in plan] + inner
	loops = [[(x, y, z) for x, z in outline] for y in (low, top)]
	half += loft(loops, ends=("grey", "deck")).outward()
	for x, z in q["posts"]:
		half += loft([[(x + a * 0.09, y, z + b * 0.09) for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for y in (DECK - 0.02, low + 0.02)])
		half += box((x, low - 0.04, z), (0.4, 0.1, 0.4))
	# beams under it
	for x in (3.0, 5.5):
		half += box((x, low - 0.08, 6.9), (0.12, 0.2, 4.4))
	# the nets round its three open edges
	middle = np.mean(plan, axis=0)
	for (a, b), count in zip(zip(plan, plan[1:]), q["panels"]):
		out = unit([(b - a)[1], -(b - a)[0]])
		out = out if out @ (np.mean([a, b], axis=0) - middle) > 0 else -out
		for k in range(count):
			p, r = a + (b - a) * k / count, a + (b - a) * (k + 1) / count
			lift = lambda c: (c[0] + out[0] * 0.03, top + 0.06, c[1] + out[1] * 0.03)
			half += net(lift(p), lift(r), UP * q["net"] + np.array([out[0], 0, out[1]]) * 0.06)
	# a flood light under its fore edge
	fore = Face(((plan[0][0] + plan[1][0]) / 2, (top + low) / 2, (plan[0][1] + plan[1][1]) / 2), (unit(plan[0] - plan[1])[1], 0, -unit(plan[0] - plan[1])[0]))
	fore = fore if fore.normal[0] > 0 else Face(fore.origin, -fore.normal)
	half += flood_at(fore, 0.0, -0.05)
	# the little shelf on the house's side ahead of it, railed
	mesh = half.both()
	x0, x1, y, wide = q["shelf"]
	face = walls.wall("house side")
	z = lambda x: float(put(face, x=x, y=y)[2])
	mesh += loft([[(x, h, z(x) + w) for h, w in ((y - 0.1, -0.05), (y - 0.1, wide), (y, wide), (y, -0.05))] for x in (x0, x1)]).outward()
	for x in (x0 + 0.25, (x0 + x1) / 2, x1 - 0.25):
		mesh += loft([[(x + s, h, z(x) + w) for h, w in ((y - 0.75, -0.05), (y - 0.62, 0.05), (y - 0.08, wide - 0.1), (y - 0.08, -0.05))] for s in (-0.02, 0.02)]).outward()
	mesh += rail([(x1 - 0.03, y, z(x1) + 0.05), (x1 - 0.03, y, z(x1) + wide - 0.04), (x0 + 0.03, y, z(x0) + wide - 0.04), (x0 + 0.03, y, z(x0) + 0.05)], 1.0, (0.36, 0.68, 1.0), 1.0)
	return mesh


def flood_at(face, u, v):
	return flood("fore", _Shifted(face, u, v), 0, 0)


class _Shifted:
	# A face told by its own coordinates, for a fitting that asks for a wall's
	def __init__(self, face, u, v):
		self.face, self.u, self.v = face, u, v
		self.normal, self.origin = face.normal, face.at(u, v)

	def at(self, u, v, height=0.0):
		return self.face.at(u + self.u, v + self.v, height)

	def flat(self, point):
		return 0.0, 0.0

	def slab(self, outline, *more, **named):
		return self.face.slab([(x + self.u, y + self.v) for x, y in outline], *more, **named)


# --- the funnel's top ---------------------------------------------------------

def bore(x, y, z, radius, deep, rim, lip=0.06):
	# A pipe's end standing out of a roof: its flange, and dark down inside
	profile = [(-0.05, radius + lip), (rim, radius + lip), (rim + 0.015, radius + lip - 0.015), (rim + 0.015, radius), (-deep, radius * 0.97)]
	n, mesh = 40, Mesh()
	ring = lambda h, r: [(x + r * math.cos(2 * math.pi * k / n), y + h, z - r * math.sin(2 * math.pi * k / n)) for k in range(n)]
	points = [p for h, r in profile for p in ring(h, r)]
	faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(4) for i in range(n)]
	mesh.add(points, faces, ["grey"] * n * 3 + ["black"] * n, True)
	return mesh.add(ring(-deep, radius * 0.97), [tuple(range(n))], "black")


def roof_at(q, x):
	# The height of a roof between two (x, y) ends
	return float(np.interp(x, [q[1][0], q[0][0]], [q[1][1], q[0][1]]))


def funnel_top():
	q, f = L["exhausts"], L["funnel"]
	level = lambda x: roof_at(f["top"], x)
	mesh = Mesh()
	x, z, r = q["large"]
	mesh += bore(x, level(x), z, r, 2.0, 0.09)
	for x, z, r in q["small"]:
		mesh += bore(x, level(x), z, r - 0.1, 1.2, 0.1, 0.12)
	x, z, long_, broad, high = q["box"]
	y = level(x)
	mesh += box((x, y + high / 2 - 0.02, z), (long_, high + 0.04, broad)) + box((x - long_ * 0.24, y + high + 0.03, z), (long_ * 0.42, 0.06, broad * 0.86)) + box((x + long_ * 0.24, y + high + 0.03, z), (long_ * 0.42, 0.06, broad * 0.86))
	mesh += mushroom(x + long_ * 0.24, y + high + 0.06, z, 0.16, 0.14)
	# an aerial's cap on its stalk
	x, z, r, high = q["cap"]
	mesh += lathe((x, level(x), z), UP, [(-0.02, 0.14), (0.04, 0.14), (0.06, 0.06), (high - r - 0.1, 0.05), (high - r - 0.08, r * 0.72), (high - r - 0.02, r)] + [(high - r + r * math.sin(a), r * math.cos(a)) for a in np.linspace(0, 1.4, 6)] + [(high, 0)], 20, ["grey"] * 4 + ["white"] * 9)
	x, z, r, high = q["stub"]
	mesh += lathe((x, level(x), z), UP, [(-0.02, r * 0.7), (0.06, r * 0.7), (0.07, r), (high, r), (high, 0)], 16, "black")
	# a black pipe, bent aft at its head
	(x0, z0), (x1, y1, z1), r = q["pipe"]
	mesh += sweep([(x0, level(x0) - 0.03, z0), (x1, y1 - 0.06, z1), (x1 - 0.05, y1, z1), (x1 - 0.17, y1 + 0.01, z1)], r, paint="black")
	# the bracket out from its after face that the satellite dome stands on
	b = q["bracket"]
	(half, low), (reach, end, deep), top = b["wall"], b["end"], b["top"]
	at = lambda y: float(f["top"][1][0] + (f["foot"][1][0] - f["top"][1][0]) * (f["top"][1][1] - y) / (f["top"][1][1] - f["foot"][1][1]))
	ring = lambda s: [(at(top) + 0.03, top, s * half), (at(low) + 0.03, low, s * half), (reach, top - deep, s * end), (reach, top, s * end)]
	mesh += loft([ring(-1), ring(1)]).outward()
	# the arm out from its after corner with a whip at the end
	a = q["arm"]
	(x0, z0, w0), (x1, z1, w1), (y0, y1) = a["foot"], a["tip"], a["y"]
	mesh += loft([[(x, h, z + w) for h, w in ((y0, -b_), (y0, b_), (y1, b_), (y1, -b_))] for x, z, b_ in ((x0 + 0.1, z0, w0), (x1, z1, w1))]).outward()
	mesh += whip((x1 + 0.25, y1, z1), (x1 + 0.23, a["whip"], z1), 0.034, 0.018)
	# the thin whip behind it to port, on the wall's foot
	return mesh + whip(*q["whip"], 0.02, 0.009, "white")


def cooler(x, z, way):
	# A cooling unit on the bridge house's roof: its casing in two halves on a frame,
	# the pipework at its inner end, a hoop of rail over each long side
	long_, broad, step, top, rail, reach = L["units"]["casing"]
	y = L["mast"]["house"]["top"][0]
	h, w, a = step - y, broad / 2, 0.2   # its casing's middle stands this far outboard of the whole's
	mesh = Mesh()
	for s in (-1, 1):
		mesh += box((s * (w - 0.05), 0.09, 0), (0.09, 0.09, reach))
		for k in (-0.62, 0.0, 0.62):
			mesh += box((s * (w - 0.05), 0.02, k), (0.14, 0.08, 0.14), paint="dark")
	low, high = 0.13, top - y
	mesh += box((0, (low + h) / 2, a), (broad - 0.06, h - low, long_ - 0.04))
	mesh += box((0, h, a), (broad + 0.02, 0.035, long_ + 0.02), paint="dark")
	mesh += prism(rectangle(-w, a - long_ / 2, w, a + long_ / 2, 0.06, 3), h + 0.01, high - 0.05, paint="cream") + prism(rectangle(-w, a - long_ / 2, w, a + long_ / 2, 0.06, 3), high - 0.05, high, rectangle(-w + 0.05, a - long_ / 2 + 0.05, w - 0.05, a + long_ / 2 - 0.05, 0.04, 3), paint="cream")
	for s in (-1, 1):
		side = Face((s * w, 0, a), (s, 0, 0))
		mesh += _slab(side, 0.0, h + 0.44, 0.09, 0.1, 0.008, "white") + _slab(side, 0.0, h + 0.25, 0.09, 0.13, 0.008, "white")
		mesh += louvre(Face((s * (w - 0.03), 0, a), (s, 0, 0)), rectangle(-long_ / 2 + 0.1, low + 0.06, long_ / 2 - 0.1, h - 0.06), 0.045)
		mesh += _slab(Face((0, 0, a + long_ / 2), (0, 0, 1)), 0.0, h + (0.44 if s > 0 else 0.25), 0.09, 0.115, 0.008, "white")
		b, r = reach / 2, 0.13
		hoop = [(s * (w + 0.05), 0.1, -b)] + [(s * (w + 0.05), rail - y - r + r * math.sin(t), -b + r - r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 5)]
		hoop += [(p[0], p[1], -p[2]) for p in hoop[::-1]]
		mesh += sweep(hoop, 0.022, 7) + tube((s * (w + 0.05), h, -b), (s * (w + 0.05), h, b), 0.016, segments=6)
	# the pipework
	end = a - long_ / 2
	for dx, r, top_, paint in ((-0.2, 0.075, high - 0.12, "satellite"), (0.02, 0.055, high - 0.02, "cream"), (0.2, 0.09, h + 0.12, "dark")):
		mesh += tube((dx, 0.1, end - 0.16), (dx, top_, end - 0.16), r, segments=12, paint=paint)
		mesh += tube((dx, top_ - 0.12, end - 0.16), (dx, top_ - 0.12, end + 0.02), r * 0.6, segments=8, paint=paint)
	mesh += box((0, 0.2, end - 0.17), (broad - 0.1, 0.12, 0.3), paint="dark") + tube((-0.28, h + 0.1, end - 0.3), (0.28, h + 0.1, end - 0.3), 0.03, segments=8)
	mesh = mesh.moved(turn(UP, way)).moved(by=(x, y, abs(z)))
	return mesh if z > 0 else mesh.mirrored()


def louvred(wall_, z0, z1, top, foot):
	# A box on a house's after wall, under the roof's edge: louvres in its leaning after face
	face = walls.wall(f"{wall_} aft", 0, (top + foot) / 2)
	at = lambda y: put(face, y=y, z=0)[0]
	high, low = L["units"]["deep"]
	outer = 1 if abs(z0) > abs(z1) else -1   # its end away from the middle draws in as it stands out
	ends = lambda deep: (z0 - (0.3 if outer > 0 else 0) * deep, z1 + (0.3 if outer < 0 else 0) * deep)
	(a0, a1), (b0, b1) = ends(high / low), ends(1.0)
	loops = [[(at(foot) + 0.04, foot, z0), (at(foot) + 0.04, foot, z1), (at(foot) - low, foot, b1), (at(foot) - low, foot, b0)], [(at(top) + 0.04, top, z0), (at(top) + 0.04, top, z1), (at(top) - high, top, a1), (at(top) - high, top, a0)]]
	mesh = loft(loops).outward()
	c = [np.array(p) for p in (loops[0][3], loops[0][2], loops[1][2], loops[1][3])]
	lean = np.cross(c[1] - c[0], c[3] - c[0])
	aft = Face((c[0] + c[2]) / 2, unit(lean if lean[0] < 0 else -lean))
	q = np.array([aft.flat(p) for p in c])
	u0, u1, v0, v1 = np.sort(q[:, 0])[1] + 0.07, np.sort(q[:, 0])[2] - 0.07, q[:, 1].min() + 0.14, q[:, 1].max() - 0.16
	middle = (u0 + u1) / 2
	for a, b in ((u0, middle - 0.02), (middle + 0.02, u1)):
		mesh += louvre(aft, rectangle(a, v0, b, v1), 0.05)
	# and slats along its top
	roof = Face((at(top) - high / 2, top, (z0 + z1) / 2), UP, (1, 0, 0))
	wide = (abs(a0 - a1) - 0.2) / 2
	return mesh + louvre(roof, rectangle(-wide, -high / 2 + 0.06, wide, high / 2 - 0.05), 0.05)


def units():
	mesh = Mesh()
	for one in L["units"]["roof"]:
		mesh += cooler(*one)
	for box__ in L["units"]["boxes"]:
		mesh += louvred(*box__)
	return mesh


# --- the after mast ------------------------------------------------------------

def loop_aerial(at, out, high, wide):
	# A folded dipole: a thick bar, a thin one bent round it, on its arm
	side = np.cross(out, UP)
	h = high / 2
	mesh = lathe(at, UP, [(-h, 0.0), (-h, 0.028), (-0.09, 0.04), (0.09, 0.04), (h, 0.028), (h, 0.0)], 10, "white")
	r = min(wide, 0.14)
	bend = [(wide - r + r * math.sin(t), h - 0.02 - r + r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 5)]
	line = [(0.0, h - 0.02)] + bend + [(a, -b) for a, b in bend[::-1]] + [(0.0, -h + 0.02)]
	mesh += sweep([at + out * a + UP * b for a, b in line], 0.013, 6, "white")
	return mesh + box(at + out * wide * 0.4, (wide * 1.1, 0.09, 0.07), [out, UP, side], paint="white")


def pole():
	q, mesh, x = L["pole"], Mesh(), L["middle"]["pole"]["tip"][0]
	square = lambda y, h: [(x + a * h, y, b * h) for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
	mesh += loft([square(y, h) for y, h in q["shaft"]], "black") + loft([square(y, h) for y, h in q["neck"]], "black")
	mesh += lathe((x, 0, 0), UP, q["drum"], 40, "black")
	a, b, h = q["collar"]
	mesh += loft([square(a, h), square(b, h), square(b + 0.001, 0.2), square(q["cone"], 0.12)], "black")
	r0, r1, top = q["tube"]
	mesh += lathe((x, 0, 0), UP, [(q["cone"] - 0.03, r0), (top - 0.06, r1), (top - 0.06, r1 + 0.035), (top, r1 + 0.035)], 20, "black")
	mesh += plate([(x - 0.12, top - 0.05, 0), (x - 0.42, top - 0.3, 0), (x - 0.12, top - 0.5, 0)], (0, 0, 1), 0.012, 0.012, "black")
	size = lambda y: float(np.interp(y, [k[0] for k in q["shaft"]], [k[1] for k in q["shaft"]]))
	for y, r in q["discs"]:
		mesh += lathe((x, y, 0), UP, [(-0.02, r - 0.02), (-0.012, r), (0.012, r), (0.02, r - 0.02)], 56, "black")
		# the angle bolted round the shaft under it
		h = size(y) + 0.05
		mesh += loft([square(y - 0.07, h - 0.045), square(y - 0.021, h)], "black")
	reach, wide = q["reach"]
	for y, high in q["loops"]:
		for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
			out = unit((a, 0, b))
			at = np.array([x, y, 0]) + out * reach
			mesh += tube(np.array([x, y, 0]) + out * size(y), at - out * 0.02, 0.028, segments=8, paint="black") + loop_aerial(at, out, high, wide)
	return mesh


def arm(x, end, top, tip, root):
	# A box arm out from the starboard face of the after mast's block, deep at the wall, its covers bolted on
	face = walls.wall("black side")
	z = lambda y: float(put(face, x=x, y=y)[2]) - 0.05
	(d1, h1), (d0, h0) = tip, root
	inner = [(x + h0, top, z(top)), (x - h0, top, z(top)), (x - h0, top - d0, z(top - d0)), (x + h0, top - d0, z(top - d0))]
	outer = [(x + h1, top, end), (x - h1, top, end), (x - h1, top - d1, end), (x + h1, top - d1, end)]
	mesh = loft([inner, outer], "black").outward()
	for ring_, about in ((outer, (0, 0, 1)), ([inner[2], inner[3], outer[3], outer[2]], (0, -1, 0))):
		p = np.array(ring_, float)
		n = np.cross(p[1] - p[0], p[2] - p[0])
		cover = Face(p.mean(axis=0), n if n @ np.array(about) > 0 else -n)
		q = [cover.flat(k) for k in p]
		q = q if area(q) > 0 else q[::-1]
		bolts = _studs(cover, inset(q, 0.035), 0.09, 0.009, 0.004)
		bolts.paints = ["black"] * len(bolts.faces)
		mesh += bolts
	return mesh


def aerials():
	# The after mast's block: an arm high on each side with the cones on it and one low down with a tall post
	q, half = L["pole"], Mesh()
	for name in ("upper", "lower"):
		half += arm(*q["arms"][name])
	x, z = q["cones"]
	half += lathe((x, q["arms"]["upper"][2], z), UP, [(-0.01, 0.075), (0.035, 0.075), (0.04, 0.052), (0.2, 0.052), (0.205, 0.155), (0.285, 0.18), (0.31, 0.185), (0.415, 0.045), (0.42, 0.052), (0.45, 0.052), (0.455, 0.035), (0.47, 0.05), (0.525, 0.125), (0.54, 0.125), (0.78, 0.0)], 24, "white")
	x, z, head = q["posts"]
	foot = q["arms"]["lower"][2]
	ring_ = foot + (head - foot) * 0.49
	half += lathe((x, 0, z), UP, [(foot - 0.01, 0.1), (foot + 0.035, 0.1), (foot + 0.04, 0.075), (foot + 0.6, 0.068), (ring_, 0.056), (ring_, 0.062), (ring_ + 0.16, 0.062), (ring_ + 0.16, 0.054), (head - 0.02, 0.05), (head, 0.03)], 14, "white")
	mesh = half.both()
	# the platform across its after face, the chest under it and the trunk that carries the dome
	back = walls.wall("black aft")
	face_x = lambda y: float(put(back, y=y, z=0)[0]) + 0.05
	p = q["platform"]
	side = walls.wall("black side")
	wide = float(put(side, x=-16.4, y=p["top"])[2]) - 0.02
	plan = [(face_x(p["top"]), wide), (face_x(p["top"]), -wide), tuple(p["port"]), tuple(p["starboard"])]
	low = [p["root"], p["root"], p["edge"], p["edge"]]
	mesh += loft([[(a, p["top"] - d, b) for (a, b), d in zip(plan, low)], [(a, p["top"], b) for a, b in plan]], "black").outward()
	c = q["chest"]
	top = p["top"] - p["edge"] + 0.01
	mesh += loft([[(face_x(c["foot"][1]), c["foot"][1], c["z"][0]), (c["aft"], c["foot"][0], c["z"][0]), (c["aft"], c["foot"][0], c["z"][1]), (face_x(c["foot"][1]), c["foot"][1], c["z"][1])], [(face_x(top), top, c["z"][0]), (c["aft"], top, c["z"][0]), (c["aft"], top, c["z"][1]), (face_x(top), top, c["z"][1])]], "black").outward()
	d = q["dome"]
	x, z = d["at"]
	mesh += box((x, (p["top"] + d["flange"]) / 2, z), (d["trunk"], d["flange"] - p["top"] + 0.02, d["trunk"]), paint="black")
	r, crown = d["radius"], d["crown"]
	level = Face((x, d["flange"], z), UP)
	mesh += lathe((x, d["flange"], z), UP, [(-0.025, d["rim"]), (0.03, d["rim"]), (0.035, r + 0.012), (0.06, r)] + [(crown - r - d["flange"] + r * math.sin(t), r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 9)], 36, "white")
	mesh += _studs(level, [((r + d["rim"]) / 2 * math.cos(t), (r + d["rim"]) / 2 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 16, endpoint=False)], 0.2, 0.012, 0.03)
	for a in d["windows"]:
		out = np.array([math.cos(math.radians(a)), 0, math.sin(math.radians(a))])
		mesh += lathe(np.array([x, d["flange"] + d["sight"][0], z]) + out * r, out, [(-0.06, d["sight"][1] + 0.012), (0.006, d["sight"][1] + 0.012), (0.008, d["sight"][1]), (-0.004, d["sight"][1] - 0.01), (-0.004, 0)], 20, ["white", "white", "dark", "dark"])
	# the halyards from the platform's corner to the lower arm
	a = np.array([p["starboard"][0] + 0.06, p["top"] - p["edge"], p["starboard"][1] - 0.08])
	b = q["arms"]["lower"]
	for k in (0.0, 0.1):
		foot = np.array([b[0] - b[3][1] + 0.03, b[2] + 0.02, b[1] - 0.1 - k])
		head = a - (0, 0.18, k)
		mesh += tube(a - (0, 0, k), head + UP * 0.1, 0.008, segments=5, paint="black") + lathe(head, UP, [(-0.06, 0.0), (-0.05, 0.022), (0.08, 0.03), (0.1, 0.012)], 8, "black") + tube(head, foot, 0.004, segments=4, paint="rail")
	# the bracket over its fore face, its aerial stayed by a cable, and the whip on the head
	b = q["prow"]
	front = walls.wall("black fore")
	fore_x = lambda y: float(put(front, y=y, z=0)[0]) - 0.05
	y = L["middle"]["pole"]["top"][0] - 0.02
	mesh += loft([[(fore_x(y), y, b["root"][1]), (fore_x(y), y, -b["root"][1]), (fore_x(y - b["root"][0]), y - b["root"][0], -b["root"][1]), (fore_x(y - b["root"][0]), y - b["root"][0], b["root"][1])], [(b["end"], y, b["tip"][1]), (b["end"], y, -b["tip"][1]), (b["end"], y - b["tip"][0], -b["tip"][1]), (b["end"], y - b["tip"][0], b["tip"][1])]], "black").outward()
	x, z, bell, head = b["aerial"]
	mesh += lathe((x, 0, z), UP, [(y - 0.01, 0.06), (y + 0.02, 0.06), (y + 0.025, 0.026), (bell - 0.14, 0.026), (bell - 0.13, 0.04), (bell - 0.05, 0.04), (bell, 0.075), (bell + 0.03, 0.075), (bell + 0.035, 0.028), (head, 0.026)], 12, ["black"] * 6 + ["white"] * 3)
	mesh += box((x - 0.24, y + 0.06, z), (0.1, 0.12, 0.1), paint="black") + sweep(bent([(x - 0.22, y + 0.12, z), (x - 0.1, y + 0.2, z), (x - 0.02, bell - 0.1, z)]), 0.007, 5, "black")
	x, z, head = q["whip"]
	return mesh + lathe((x, y, z), UP, [(0, 0.045), (0.05, 0.045), (0.06, 0.03), (head - y - 0.02, 0.018), (head - y, 0.01)], 10, "white")


def panels():
	# The flat aerials either side of the block, each on its box on the roof, with its cables
	q, half = L["panels"], Mesh()
	x, zs = q["at"]
	mid = lambda z: z - q["thick"] / 2
	rows = [[(x + s * w, y, mid(z) + k * q["thick"] / 2) for s, k in ((1, 1), (-1, 1), (-1, -1), (1, -1))] for (y, w), z in zip(q["rows"], zs)]
	half += loft(rows).outward()
	a, b, c, d, top = q["box"]
	roof = L["middle"]["house"]["high"]
	half += box(((a + b) / 2, (roof + top) / 2 - 0.01, (c + d) / 2), (b - a, top - roof + 0.02, d - c)) + box(((a + b) / 2, top + 0.005, (c + d) / 2), (b - a + 0.03, 0.02, d - c + 0.03))
	foot = q["rows"][0][0]
	half += box((x, (top + foot) / 2, mid(zs[0])), (0.12, foot - top + 0.04, 0.09), paint="black") + box((x, top + 0.02, mid(zs[0])), (0.24, 0.02, 0.16), paint="black")
	at = (b, top - 0.12)
	z = (c + d) / 2
	for g in q["glands"]:
		half += lathe((g, roof, z), UP, [(-0.01, 0.045), (0.02, 0.045), (0.03, 0.03), (0.13, 0.03), (0.14, 0.012)], 8)
		half += sweep(bent([(at[0], at[1], z), (at[0] + (g - at[0]) * 0.25, roof + 0.27, z), (at[0] + (g - at[0]) * 0.75, roof + 0.27, z), (g, roof + 0.12, z)], 3), 0.008, 5, "black")
		at = (g, roof + 0.12)
	# the two pipes abaft it, capped black, strapped to a plate at their foot
	for x, z in q["pipes"]:
		half += lathe((x, roof, z), UP, [(-0.01, 0.05), (0.02, 0.05), (0.03, 0.028), (q["head"] - roof - 0.02, 0.028), (q["head"] - roof - 0.02, 0.034), (q["head"] - roof, 0.034)], 10, ["grey", "grey", "white", "black", "black"])
	(x0, z0), (x1, z1) = q["pipes"]
	half += box(((x0 + x1) / 2, roof + 0.12, (z0 + z1) / 2), (0.05, 0.05, abs(z1 - z0)))
	return half.both()


def middle_roof():
	# The two big whips, each on its louvred pedestal
	q, mesh = L["middlewhips"], Mesh()
	x, z, y = q["foot"]
	a, b, c, d, top = q["size"]
	(ahead, up_), tip, toe = q["set"], q["tip"], L["middle"]["house"]["toe"][1]
	for s in (1, -1):
		# it stands square to the house's side, its top square to the whip
		root = np.array([x + ahead, y + top, s * (z + up_)])
		lean = unit(np.array([tip[0], tip[2], s * tip[1]]) - root)
		foot = [(x + u * a / 2, y - 0.03, s * (z + w * b / 2 - toe * u * a / 2)) for u, w in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
		head = [root + (dx, -(lean[0] * dx + lean[2] * dz) / lean[1], dz) for dx, dz in ((u * c / 2, s * (w * d / 2 - toe * u * c / 2)) for u, w in ((1, 1), (1, -1), (-1, -1), (-1, 1)))]
		mesh += loft([foot, head]).outward()
		k = (foot[0], foot[3], head[3], head[0]) if s > 0 else (foot[3], foot[0], head[0], head[3])
		face = Face(np.mean(k, axis=0), np.cross(np.subtract(k[1], k[0]), np.subtract(k[3], k[0])))
		if face.normal[2] * s < 0:
			face = Face(face.origin, -face.normal)
		mesh += grille(face, -0.2, -0.38, 0.2, 0.3)
		mesh += lathe(root, lean, [(-0.1, 0.17), (0.12, 0.17), (0.14, 0.12), (0.3, 0.12), (0.32, 0.135), (0.44, 0.135), (0.46, 0.12), (0.62, 0.12), (0.64, 0.135), (0.76, 0.135), (0.78, 0.1), (1.1, 0.085), (6, 0.055), (float(np.linalg.norm(np.array([tip[0], tip[2], s * tip[1]]) - root)), 0.02)], 16, ["grey"] * 4 + ["black"] + ["grey"] * 3 + ["black"] + ["grey"] * 10)
	return mesh


# --- the after uptakes ------------------------------------------------------------

def uptake_top():
	q, u, mesh = L["afteruptake"], L["after"]["uptake"], Mesh()
	y, f, a, z0, z1 = u["top"]
	# a rim round the opening, and the pipe's mouth in it
	outer = [(f, z0), (a, z1), (a, -z1), (f, -z0)]
	flat = Face((0, y, 0), UP, (1, 0, 0))
	line = [np.array(flat.flat((x, y, z))) for x, z in outer]
	line = line if area(line) > 0 else line[::-1]
	mesh += flat.ring(line, inset(line, 0.16), 0.07, 0.02)
	x, z, r = q["pipe"]
	mesh += lathe((x, y, z), UP, [(-0.4, r + 0.03), (0.03, r + 0.03), (0.03, r), (-0.4, r)], 40, "pot")
	for k in range(5):
		s = a + 0.45 + k * 0.42
		mesh += box((s, y + 0.02, 0), (0.05, 0.09, 2 * z1 - 0.2), paint="pot")
	# the caged ladder on each side
	face = walls.wall("uptake side")
	x0, x1, low, high = q["ladder"]
	outline = along(face, x0, low, x1, high)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	cage = ladder(face, u0, u1, v0 + 0.02, v1 + 0.12)
	c = (u0 + u1) / 2
	hoop = lambda v: [face.at(c + 0.36 * math.cos(t), v, 0.17 + 0.7 * math.sin(t) ** 0.8 if math.sin(t) > 1e-9 else 0.17) for t in np.linspace(math.pi, 0, 11)]
	levels = np.arange(v1, v0 + 2.2, -0.72)[::-1]
	for v in levels:
		cage += sweep(hoop(v), 0.026, 5)
	for k in (1, 3, 5, 7, 9):
		cage += tube(hoop(levels[0])[k], hoop(levels[-1])[k], 0.026, segments=5)
	cage.paints = ["canvas"] * len(cage.paints)   # (its glass fibre bare, the tan measured in baltops-middle)
	return mesh + cage.both()


# --- gear in the waist ---------------------------------------------------------------

def decoy_mouths():
	# The starboard launcher's six barrels: (the middle of each mouth, the way it points)
	q = L["decoys"]
	(x, z), rise, (a, b) = q["at"], math.radians(q["rise"]), q["spread"]
	out, up = np.array([0, math.sin(rise), math.cos(rise)]), np.array([0, math.cos(rise), -math.sin(rise)])
	return [(np.array([x + i * a, DECK + 0.75, z]) + up * j * b + out * q["long"] / 2, out) for i in (-1, 0, 1) for j in (-0.5, 0.5)]


def decoys():
	q, half = L["decoys"], Mesh()
	x, z = q["at"]
	rise, long_, r = math.radians(q["rise"]), q["long"], q["bore"]
	out = np.array([0, math.sin(rise), math.cos(rise)])
	up = np.array([0, math.cos(rise), -math.sin(rise)])
	a, b = q["spread"]
	middle = np.array([x, DECK + 0.75, z])
	for i in (-1, 0, 1):
		for j in (-0.5, 0.5):
			foot = middle + np.array([i * a, 0, 0]) + up * j * b - out * long_ / 2
			half += lathe(foot, out, [(0, r + 0.03), (0.1, r + 0.03), (0.11, r + 0.015), (long_ - 0.05, r + 0.015), (long_ - 0.05, r + 0.05), (long_, r + 0.05), (long_, r), (long_ - 0.2, r), (long_ - 0.2, 0)], 20, ["grey"] * 6 + ["white", "dark"])
			for k in range(4):
				t = math.pi / 4 + k * math.pi / 2
				half += box(foot + out * (long_ - 0.03) + np.array([1, 0, 0]) * math.cos(t) * (r + 0.065) + up * math.sin(t) * (r + 0.065), (0.05, 0.05, 0.05), [(1, 0, 0), up, np.cross((1, 0, 0), up)])
	for t in (-0.3, 0.12):
		half += box(middle + out * t, (3 * a + 0.1, b * 2 + 0.08, 0.05), [(1, 0, 0), up, out])
	# the frame it stands in, and the junction box behind
	for i in (-1, 1):
		half += loft([[(x + i * 0.52 + s, y, z + w) for y, w in ((DECK + 0.1, 0.55), (DECK + 0.75, 0.35), (DECK + 0.75, -0.3), (DECK + 0.1, -0.5))] for s in (-0.025, 0.025)]).outward()
	half += box((x, DECK + 0.06, z), (1.25, 0.12, 1.25)) + box((x, DECK + 0.42, z - 0.62), (0.8, 0.5, 0.2))
	return half.both()


def cover(x, z, long_, broad, way):
	# Gear under a lashed canvas
	t, high = turn(UP, way), 0.85
	loops = []
	for h, k in ((0.0, 1.0), (0.18, 1.03), (0.5, 0.96), (0.76, 0.8), (high, 0.45)):
		loops.append([t @ np.array([a * long_ / 2 * k * (1 + 0.05 * math.sin(3 * a + 5 * b)), h + (0.05 * math.sin(4 * a) if h > 0.6 else 0), b * broad / 2 * k]) + np.array([x, DECK - 0.01, z]) for a, b in ((math.cos(q), math.sin(q)) for q in np.linspace(0, 2 * math.pi, 21)[:-1])])
	mesh = loft(loops, "canvas", True).outward()
	line = [t @ np.array([math.cos(q) * long_ / 2 * 1.04, 0.24, math.sin(q) * broad / 2 * 1.04]) + np.array([x, DECK, z]) for q in np.linspace(0, 2 * math.pi, 21)]
	return mesh + sweep(line, 0.014, 5, "net")


def canister(centre):
	# A raft in its white canister, lying along her
	long_, r = 1.42, 0.32
	c = np.asarray(centre, float)
	profile = [(-long_ / 2, 0), (-long_ / 2, r * 0.8), (-long_ / 2 + 0.07, r * 0.95)]
	for i in range(4):
		a, b = (-long_ / 2 + 0.1 + (long_ - 0.2) * (i + e) / 4 for e in (0, 1))
		profile += [(a + 0.02, r), (b - 0.05, r), (b - 0.03, r * 0.95), (b, r * 0.95)]
	profile += [(long_ / 2 - 0.07, r * 0.95), (long_ / 2, r * 0.8), (long_ / 2, 0)]
	mesh = lathe(c, (1, 0, 0), profile, 20, "raft")
	for s in (-0.4, 0.4):
		mesh += lathe((c[0] + s - 0.02, c[1], c[2]), (1, 0, 0), [(0, r + 0.012), (0.04, r + 0.012)], 20)
	return mesh


def raft_pair(x, z, count=2):
	# Two of them side by side on a sloped rack at the ship's side
	mesh = Mesh()
	for k in range(count):
		c = np.array([x, DECK + 0.62 - 0.06 * k, z - 0.36 + 0.72 * k])
		mesh += canister(c)
		for s in (-0.4, 0.4):
			mesh += box((x + s, DECK + 0.16, c[2]), (0.08, 0.36, 0.62))
	return mesh


def waist():
	q, half = L["deckgear"], Mesh()
	for x, z, long_, broad, way in q["covers"]:
		half += cover(x, z, long_, broad, way)
	for x, z in q["vents"]:
		half += lathe((x, DECK, z), UP, [(-0.02, 0.24), (0.03, 0.24), (0.04, 0.17), (0.75, 0.17), (0.78, 0.29), (0.95, 0.3), (1.05, 0.2), (1.07, 0)], 22)
	for x, z, _ in q["rafts"]:
		half += raft_pair(x, z)
	return half.both()


def rails():
	# Round the top of the base under the funnel, two lengths a side
	half, face = Mesh(), walls.wall("base side")
	y = L["funnel"]["base"]["top"][0]
	z = lambda x: float(put(face, x=x, y=y)[2]) - 0.07
	for a, b, count in L["rails"]["base"]:
		half += rail([(a, y, z(a)), (b, y, z(b))], 1.1, (0.33, 0.67, 1.0), abs(b - a) / count)
	return half.both()


def fixed():
	mesh = Mesh()
	for make in (fitted, platforms, funnel_top, units, pole, aerials, panels, middle_roof, uptake_top, decoys, waist, rails):
		mesh += make()
	return mesh


if __name__ == "__main__":
	for make in (fitted, platforms, funnel_top, units, pole, aerials, panels, middle_roof, uptake_top, decoys, waist, rails):
		print(make.__name__, len(make().faces))
