# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Typhoon FGR4's exterior as gathered faces (mesh.py), one part a joint,
# in the working frame of airframe.py: millimetres, s aft, y to starboard, z up.
# numpy only, so it can be looked at and measured without Blender; build.py
# makes the model of it.
import numpy as np

import airframe as A
import carriage
import fittings
import gear
import mesh
import rig

PORT = np.array([1, -1, 1])
SIDES = ((1, "right"), (-1, "left"))


class Model:
	# parts: {joint: Part}; joints: {name: its place, parent and motion (rig.py)}
	def __init__(self):
		self.parts, self.joints = {}, {}

	def part(self, node):
		return self.parts.setdefault(node, mesh.Part())

	def joint(self, name, at, parent=None, motion=None, axis=None, drive=None, keys=None, built=0.0):
		# A moving part's node: its hinge, the node it rides on and how it moves; `built` is the value of its drive it is drawn at
		self.joints[name] = {"at": np.asarray(at, float), "parent": parent}
		if motion:
			self.joints[name] |= {"motion": motion, "drive": drive, "keys": keys, "built": built} | ({"axis": np.asarray(axis, float) / np.linalg.norm(axis)} if axis is not None else {})
		return name

	def loft(self, node, name, rings, finish, **how):
		mesh.loft(self.part(node), name, rings, finish, **how)

	def cap(self, node, name, ring, finish, inside, **how):
		mesh.cap(self.part(node), name, ring, finish, inside, **how)

	def pair(self, node, name, rings, finish, inside=None, facing=None, **how):
		# A starboard sheet and its mirror image on one part
		for side, word in SIDES:
			p, own = np.asarray(rings, float) * [1, side, 1], lambda v: None if v is None else tuple(np.asarray(v, float) * [1, side, 1])
			self.loft(node, f"{name}.{word}", p, finish, inside=own(inside), facing=own(facing), **how)

	def tube(self, node, name, line, radius, finish, columns=12, ends=True, **how):
		# A round bar along a line of points; radius one or one a point
		p = np.asarray(line, float)
		r = np.broadcast_to(np.asarray(radius, float), len(p))
		leg = np.diff(p, axis=0)
		leg /= np.maximum(np.linalg.norm(leg, axis=1, keepdims=True), 1e-9)
		way = np.concatenate([leg[:1], leg[1:] + leg[:-1], leg[-1:]])     # half way round each bend, however long its legs
		whole = np.flatnonzero(np.linalg.norm(way, axis=1) > 1e-6)     # none where a lip turns straight back, or a line stands still: the nearest's
		way = way[whole[np.abs(np.arange(len(p))[:, None] - whole).argmin(1)]]
		way /= np.linalg.norm(way, axis=1, keepdims=True)
		start = np.eye(3)[np.argmin(np.abs(way[0]))]
		u = np.cross(way[0], start)
		u /= np.linalg.norm(u)
		v = np.cross(way[0], u)
		a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
		rings = []
		for i in range(len(p)):
			u = u - way[i] * (u @ way[i])
			u /= np.linalg.norm(u)
			v = np.cross(way[i], u) * (1 if np.cross(way[i], u) @ v >= 0 else -1)     # the same way round where the line turns back
			rings.append(p[i] + r[i] * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v))
		self.loft(node, name, rings, finish, closed=True, **how)
		if ends:
			for k, at, other in ((0, "a", 1), (-1, "b", -2)):
				self.cap(node, f"{name}.{at}", rings[k], finish, p[other], copy=how.get("copy", 0))

	def box(self, node, name, middle, half, finish, axes=None, bevel=0.0, **how):
		# A block about a place, its half sizes along axes (rows; the frame's by default), its long edges bevelled
		axes = np.eye(3) if axes is None else np.asarray(axes, float)
		a, b, c = half
		k = bevel
		out = [(b - k, -c), (b, -c + k), (b, c - k), (b - k, c), (-b + k, c), (-b, c - k), (-b, -c + k), (-b + k, -c)] if k else [(b, -c), (b, c), (-b, c), (-b, -c)]
		rings = [np.asarray(middle, float) + np.array([[s, y, z] for y, z in out]) @ axes for s in (-a, a)]
		self.loft(node, name, rings, finish, closed=True, smooth=False, **how)
		self.cap(node, f"{name}.a", rings[0], finish, middle)
		self.cap(node, f"{name}.b", rings[1], finish, middle)


def steps(a, b, step):
	return np.linspace(a, b, max(2, int(np.ceil(abs(b - a) / step)) + 1))


# --- body -----------------------------------------------------------------------
def turns(ring, s):
	# A ring's columns as turns from up toward starboard about the nose's middle at a station
	top, bottom, half = A.CROWN(s), A.KEEL(s), A.WIDE(s)
	across, up = ring[:, 1] / half, (ring[:, 2] - (top + bottom) / 2) / ((top - bottom) / 2)
	full = np.where(up < 0, A.FULL(s) / 2, 1.0)
	return np.arctan2(np.sign(across) * np.abs(across) ** full, np.sign(up) * np.abs(up) ** full)


def nose(m):
	# The radome, and the collar behind it easing from its round to the body's first ring
	first = A.fore(np.array([2226.0]))[0]
	turn = np.clip(turns(first, 2226.0), 0, np.pi)
	turn[0], turn[-1] = 0, np.pi
	ring = lambda s: np.stack([np.broadcast_to(s, turn.shape), *A.nose(np.broadcast_to(s, turn.shape), turn)], -1)
	tip = A.RADOME * (np.linspace(0, 1, 44) ** 1.7)
	tip[0] = 0.4
	miss = first - ring(2226.0)
	sheets = []
	for line in A.RADOME_EDGE:     # starboard, then port: the joint runs its own way on each
		edge = np.full(len(turn), A.RADOME)
		for _ in range(20):
			edge = line(ring(edge)[:, 2])
		aft = lambda s: ring(s) + miss * A.ease(s, A.RADOME, 2226.0)[:, None]
		radome = np.array([ring(s + (edge - A.RADOME) * A.ease(s, 1200, A.RADOME)) for s in tip])
		collar = np.array([aft(edge + 5 + (2221 - edge) * t) for t in np.linspace(0, 1, 9)])
		sunk = lambda p, on: (p - [0, 0, 98]) * [1, 0.988, 0.988] + [on, 0, 98]
		sheets.append((radome, collar, np.array([radome[-1], sunk(radome[-1], 3), sunk(collar[0], 0), collar[0]])))
	radome, collar, lip = (np.concatenate([a, (b[:, ::-1] * [1, -1, 1])[:, 1:-1]], 1) for a, b in zip(*sheets))
	m.loft("airframe", "radome", radome, "radome", closed=True, round_=2)
	m.cap("airframe", "radome.tip", radome[0], "tip", (100, 0, 0))
	m.loft("airframe", "collar", collar, "paint", closed=True, round_=2)
	m.loft("airframe", "radome.joint", lip, "gap", closed=True, round_=2)


def body(m):
	s = np.unique(np.concatenate([SILL, FOOT, steps(FOOT[-1] + 40, A.JOIN, 44)]))
	skin = A.fore(s)
	seam = A.aft(np.array([A.JOIN]))[0][30:A.FOLD + 1]     # its last ring lies on the first of the skin behind it
	for j in range(31, 42):
		skin[:, j, 1] += (np.interp(-skin[-1, j, 2], -seam[:, 2], seam[:, 1]) - skin[-1, j, 1]) * A.ease(s, A.JOIN - 160, A.JOIN)
	m.pair("airframe", "fore", skin, "paint", inside=(3600, 0, 80), along=2)
	def tuck(name, edge):     # a strip of a sheet run on inside the skin behind it, so that no light shows between their unlike facets
		inward = edge - [A.JOIN, 0, 60]
		inward /= np.linalg.norm(inward, axis=1, keepdims=True)
		m.pair("airframe", name, np.array([edge - [10, 0, 0] - 1.0 * inward, edge + [14, 0, 0] - 2.5 * inward]), "paint", inside=(A.JOIN, 0, 60))
	tuck("fore.tuck", skin[-1, :43])
	m.pair("airframe", "cowl", A.cowl(np.unique(np.concatenate([steps(A.MOUTH, A.JOIN, 40)]))), "paint", inside=(5100, 300, -700))
	s = np.unique(np.concatenate([steps(A.JOIN, 5530, 26), steps(5530, 5960, 13), steps(5960, 6440, 26), steps(6440, 8700, 60), [5550, 5553, 5560, 5571], steps(8700, 10350, 30), steps(10350, 12700, 60), steps(12700, A.END, 32)]))
	for a, b in zip((A.JOIN, 7400, 9300, 11200), (7400, 9300, 11200, A.END)):
		part = np.unique(np.concatenate([[a], s[(s > a) & (s < b)], [b]]))
		for side, word in SIDES:
			m.loft("airframe", f"aft.{a:.0f}.{word}", A.aft(part, side) * [1, side, 1], "paint", inside=((a + b) / 2, side * 250, -300), round_=2)
	edge = A.aft(np.append(np.arange(12640.0, A.END, 60), A.END), 1)[:, 0]     # its rings lean back there, which leaves a slit beside the spine's foot
	m.pair("airframe", "aft.foot", np.array([edge, edge + [0, -6, -1]]), "paint", facing=(0, 0, 1), smooth=False)
	m.pair("airframe", "flare", A.flare(24, 5), "paint", inside=(4500, 0, -430))
	m.pair("airframe", "ramp", A.ramp(16, 24), lambda i, j: "ramp", inside=(4300, 0, 2000))
	shelf = A.shelf(90, 9)
	flank = A.aft(np.array([A.JOIN]))[0][38:A.FOLD + 1]     # it ends on the skin behind it
	on = np.interp(-shelf[-1, :, 2], -flank[:, 2], flank[:, 1])
	shelf[..., 1] += (on - shelf[-1, :, 1]) * A.ease(shelf[..., 0], A.JOIN - 220, A.JOIN)
	under = lambda ring, y: np.interp(y, ring[ring[:, 1].argmax() :][::-1, 1], ring[ring[:, 1].argmax() :][::-1, 2])
	belly = np.array([np.interp(p[0], skin[:, 0, 0], [under(ring, p[1]) for ring in skin]) for p in shelf[:, -1]])
	shelf[..., 2] += np.maximum(belly + 3 - shelf[:, -1, 2], 0)[:, None] * np.linspace(0, 1, shelf.shape[1]) ** 2.6     # its inner edge ends inside the belly, not short of it
	m.pair("airframe", "shelf", shelf, "paint", inside=(4600, 0, -5000))
	tuck("shelf.tuck", flank)


# --- intake ---------------------------------------------------------------------
def intake(m):
	e = A.SHAPE["duct"]
	for side, word in SIDES:
		d = A.duct(side, columns=64)
		m.loft("airframe", f"duct.{word}", d, "duct", closed=True, inward=True)
		past = d[(d[:, 0, 0] > 8800) & (d[:, 0, 0] < 10150)]     # its outside, which the main bay sees
		centre = past.mean(1, keepdims=True)
		m.loft("airframe", f"duct.outside.{word}", past + (past - centre) / np.linalg.norm(past - centre, axis=2, keepdims=True) * 4, "bay", closed=True)
		face = d[-1]
		m.cap("airframe", f"fan.{word}", face * [1, 1, 1], "dark", face.mean(0) + [500, 0, 0])
		fan(m, side, word, face.mean(0), e["radius"])
		# the lips of the mouth: from the duct's first ring out to the skin's
		skin = A.cowl(np.array([A.MOUTH]))[0]
		front = lip(d[0] * [1, side, 1], skin)
		m.loft("airframe", f"mouth.{word}", front * [1, side, 1], "paint", inside=(6000, side * 400, -790))
		out = front[0, :, 1]     # and its back beside the splitter, seen past the chin from below, as far as the lip's own side
		last = int(np.flatnonzero(out > 57).max())
		beside = np.concatenate([(front[:, last] + (front[:, last + 1] - front[:, last]) * (57 - out[last]) / (out[last + 1] - out[last]))[:, None], front[:, last + 1 :]], 1)
		m.loft("airframe", f"mouth.back.{word}", beside * [1, side, 1] + [4, 0, 0], "dark", inside=(6000, side * 400, -790), inward=True)
		# the rounded corner between the ramp's rear edge and the duct's roof
		roof = d[0] * [1, side, 1]
		roof = roof[(roof[:, 2] > -600) & (roof[:, 1] > 300) & (roof[:, 1] <= front[2, 0, 1] + 0.01)]
		roof = roof[np.argsort(roof[:, 1])]
		share = np.linspace(0, 1, 12)
		out = roof[0, 1] + (A.EDGE[0] - roof[0, 1]) * share
		under = roof[0, 1] + (roof[-1, 1] - roof[0, 1]) * share
		rows = np.array([[[A.MOUTH, y, float(A.ROOF(y))], [A.MOUTH, u, float(np.interp(u, roof[:, 1], roof[:, 2]))]] for y, u in zip(out, under)])
		m.loft("airframe", f"mouth.corner.{word}", rows * [1, side, 1], "paint", facing=(-1, 0, 0), smooth=False)
		# and the smaller one beside the splitter
		near = d[0] * [1, side, 1]
		near = near[(near[:, 2] > -668) & (near[:, 1] < 150)]
		near = near[np.argsort(near[:, 1])]
		m.loft("airframe", f"mouth.corner.inner.{word}", np.array([[[A.MOUTH, y, float(A.ROOF(y))], [A.MOUTH, y, z]] for _, y, z in near]) * [1, side, 1], "paint", facing=(-1, 0, 0), smooth=False)
	splitter(m)


def lip(ring, skin):
	# The mouth's side and floor: the band between the duct's edge and the skin's, its outline taken along the skin from the ramp down to the middle
	ridge = skin[4 + 4:]   # from the ramp's side edge on
	near = [ring[np.argmin(np.linalg.norm((ring - p)[:, 1:], axis=1))] for p in ridge]
	mid = (np.array(near) + ridge) / 2 - [16, 0, 0]
	return np.array([ridge, mid, near])


def splitter(m):
	# The wall between the ducts: a wedge from its raked front edge to its full width at the mouth
	edge = A.curved([[-1083, 4731], [-1070, 4722], [-1022, 4668], [-921, 4571], [-718, 4483], [-549, 4418]])     # its front arris: up -> station
	wide = A.curved([[-1090, 48], [-1022, 41], [-954, 33], [-900, 32], [-540, 32]])
	back = A.MOUTH + 8
	duct = A.duct(1, columns=64)[0]     # the duct's inner wall, which it widens to meet round the corner into the floor
	duct = duct[duct[:, 1] < duct[:, 1].mean()]
	duct = duct[np.argsort(duct[:, 2])]
	beside = lambda z: min(max(float(np.interp(z, duct[:, 2], duct[:, 1])), float(A.INNER(z))) + 0.5, 57.0)
	rows = []
	for t in np.linspace(0, 1, 40):
		up = -549 + (-1083 + 549) * t
		s, w = float(edge(up)), float(wide(up))
		shoulder = min(s + 205, back - 12)
		roof = -549 - 0.227 * (shoulder - s)     # its top runs back under the ramp, which falls away aft
		z = up + (roof + 549) * (1 - A.ease(t, 0, 0.5))
		front, turn, last = np.array([s + 6, 2.5, up]), np.array([shoulder - 14, w - 2, z]), np.array([back, beside(z), z - (636 - 604) * (1 - A.ease(t, 0, 0.5)) * (back - shoulder) / max(back - 4625, 1)])
		rows.append(np.vstack([[s, 0, up], front + (turn - front) * np.linspace(0, 1, 11)[:, None], [shoulder, w, z] + (last - [shoulder, w, z]) * np.linspace(0, 1, 6)[:, None]]))
	rows = np.array(rows)
	m.pair("airframe", "splitter", rows, "paint", inside=(4900, 0, -800))
	# its chin turns back under onto the belly's skin, a little inside it (mod45164209)
	foot = rows[-1]
	chin = foot + np.column_stack([np.full(len(foot), 3.0), foot[:, 1] * 0, -5 - 9 * foot[:, 1] / foot[:, 1].max()])
	belly = A.cowl(np.array([4830.0]))[0]
	belly = belly[np.argsort(belly[:, 1])]
	m.pair("airframe", "splitter.foot", np.array([foot, chin, np.column_stack([np.full(len(foot), 4830.0), foot[:, 1], np.interp(foot[:, 1], belly[:, 1], belly[:, 2]) + 3])]), "paint", inside=(5600, 0, 1000), smooth=False)
	for side, word in SIDES:
		m.cap("airframe", f"splitter.side.{word}", np.array([foot[-1] + [0, 0, 24], foot[-1], chin[-1], [4830, foot[-1, 1], float(np.interp(foot[-1, 1], belly[:, 1], belly[:, 2])) + 3]]) * [1, side, 1], "paint", (4780, 0, -1080))


def fan(m, side, word, middle, radius):
	# The engine's front face down the duct: blades and spinner, guessed
	m.loft("airframe", f"spinner.{word}", [[middle + [-(1 - (r / 120) ** 2) * 190 - 40, r * np.sin(a), r * np.cos(a)] for a in np.linspace(0, 2 * np.pi, 20, endpoint=False)] for r in (2, 30, 60, 90, 112, 120)], "metal", closed=True, inward=False)
	for i in range(18):
		a = 2 * np.pi * i / 18
		u, v = np.array([0, np.sin(a), np.cos(a)]), np.array([0, np.cos(a), -np.sin(a)])
		rows = [[middle + u * r + v * (w * t) + [-60 + 45 * t, 0, 0] for t in (-1, 1)] for r, w in ((100, 26), (240, 44), (radius - 6, 58))]
		m.loft("airframe", f"blade.{word}", rows, "metal", facing=(-1, 0, 0), copy=i, smooth=False)


# --- canopy and spine -------------------------------------------------------------
GLAZED = np.concatenate([np.linspace(0, 0.88, 28), np.linspace(0.88, 1, 13)[1:]])     # closer together toward the glass's corners


def on_spine(s, share):
	# Points on the canopy and the spine at shares (0 the middle, 1 the foot) of the way down each section
	s, share = np.broadcast_arrays(np.asarray(s, float), np.asarray(share, float))
	flat = s.ravel()
	stations, back = np.unique(flat, return_inverse=True)
	dense = A.spine(stations)
	step = np.concatenate([np.zeros((len(stations), 1)), np.cumsum(np.linalg.norm(np.diff(dense[..., 1:], axis=1), axis=2), axis=1)], 1)
	step /= np.maximum(step[:, -1:], 1e-9)
	out = np.empty((len(flat), 3))
	out[:, 0] = flat
	want = share.ravel()
	for i in range(len(stations)):
		at = back.ravel() == i
		for k in (1, 2):
			out[at, k] = np.interp(want[at], step[i], dense[i, :, k])
	return out.reshape(*s.shape, 3)


def under(s, share, depth):
	# Places `depth` inside the canopy's outer skin, square to it
	s, share, depth = np.broadcast_arrays(np.asarray(s, float), np.asarray(share, float), np.asarray(depth, float))
	k = np.clip(share, 0.004, 0.996)
	p = on_spine(s, share)
	a = on_spine(s + 6, k) - on_spine(s - 6, k)
	b = on_spine(s, k + 0.004) - on_spine(s, k - 0.004)
	n = np.cross(a, b)
	n /= np.linalg.norm(n, axis=-1, keepdims=True)
	middle = np.stack([s, np.zeros_like(s), np.minimum(640.0, p[..., 2] - 60)], -1)
	n *= np.sign((n * (middle - p)).sum(-1))[..., None]
	q = p + n * depth[..., None]
	q[..., 1] = np.where(share <= 0, 0.0, np.maximum(q[..., 1], 0.0))
	return q


def share_at(s, z=None, out=None):
	# The share down the section at which the canopy's side is at a height, or that far out
	share = np.linspace(0, 1, 241)
	p = on_spine(np.full_like(share, float(s)), share)
	return float(np.interp(-z, -p[:, 2], share) if out is None else np.interp(out, p[:, 1], share))


GLASS = A.SHAPE["canopy"]


def shares(points):
	# (station, up) points as (share, station): no height at the first is the crown, at the last the foot
	return [[(0.0 if i == 0 else 1.0) if z is None else share_at(s, z), s] for i, (s, z) in enumerate(points)]


def edge(points):
	# An edge across the canopy, share -> station, square to the crown
	knots = shares(points)
	return A.curved([[-v, s] for v, s in knots[:0:-1]] + knots)


def corner(line, low, r, side):
	# The round corner from a frame's leaning edge (height -> station) to the glass's lower edge (station -> height),
	# with the glass behind the frame (side 1) or ahead of it (-1)
	z = 700.0
	for _ in range(12):
		lean = float(line(z + 2) - line(z - 2)) / 4
		n = side * np.array([1, -lean]) / np.hypot(1, lean)
		middle = np.array([float(line(z)), z]) + r * n
		slope = float(low(middle[0] + 2) - low(middle[0] - 2)) / 4
		z += float(low(middle[0])) + r * np.hypot(1, slope) - middle[1]
	a, b = np.arctan2(-n[1], -n[0]), np.arctan2(-1, slope)
	turn = a + ((b - a + np.pi) % (2 * np.pi) - np.pi) * np.linspace(0, 1, 17)
	return middle + r * np.stack([np.cos(turn), np.sin(turn)], -1)


def framed(offset, low, r, side):
	# The glass's edges beside the arch: along the frame (share -> station) as far as the middle of its round corner, and
	# the rest of that corner with the lower edge after it, as (station, share) knots
	line = lambda z: LEAN(z) + offset
	turn = corner(line, low, r, side)
	along = [[line(1190), None]] + [[float(line(z)), z] for z in np.arange(1140, turn[0, 1] + 20, -40)] + [list(p) for p in turn[:9]]
	return edge(along), [[s, share_at(s, z)] for s, z in turn[8:]]


ARCH = edge(GLASS["arch"])            # the joint between windscreen and canopy
LEAN = A.curved([[z, s] for s, z in [[*GLASS["arch"][0][:1], 1192]] + GLASS["arch"][1:-1] + [[GLASS["arch"][-1][0], 556]]])     # the same, by height
JOINT = edge(GLASS["joint"])          # the canopy's rear edge
BOUND = A.curved([[s, v] for v, s in shares(GLASS["joint"])])        # the same, station -> share
BEHIND, _turn = framed(-GLASS["frames"][0], A.curved(GLASS["screen"]["low"]), GLASS["corners"][0], -1)       # the windscreen glass's rear edge
SCREEN = A.curved([[s, share_at(s, out=y)] for s, y in GLASS["screen"]["front"]] + [[s, share_at(s, z)] for s, z in GLASS["screen"]["low"] if s < _turn[-1][0] - 60] + _turn)       # and its lower edge, station -> share
CLEAR, _turn = framed(GLASS["frames"][1], A.curved(GLASS["pane"]["low"]), GLASS["corners"][1], 1)            # the canopy glass's front edge
_low = A.curved(GLASS["pane"]["low"])
REAR = edge(GLASS["pane"]["rear"])    # its rear edge, from the corner over its hinge's works
HEEL = GLASS["pane"]["rear"][-1][0]   # that corner's station
PANE = A.curved(_turn + [[s, share_at(s, float(_low(s)))] for s in np.arange(3850.0, HEEL, 75)] + [[s, v] for v, s in shares(GLASS["pane"]["rear"])])        # and its lower edge, station -> share
SILL = np.array([2226.0, 2227, 2229, 2232, 2236, 2242, 2249, 2257, 2266])     # rings ahead of the windscreen glass
RUN = np.concatenate([0.95 * np.linspace(0, 1, 42) ** 2, np.linspace(0.95, 1, 13)[1:]])       # the windscreen's rows: closer over its front, and at its rear corners
FOOT = SILL[-1] + (float(BEHIND(1.0)) - SILL[-1]) * RUN      # those along its foot, shared with the body's skin
BACK = np.concatenate([np.linspace(0, 0.024, 9), 0.024 + 0.976 * np.linspace(0, 1, 62)[1:] ** 1.15])        # the canopy's rows back from the arch


def patch(first, last, low, high, along, columns=GLAZED):
	# A sheet on the canopy between two edges across it (share -> station) and shares from `low` to `high` (station -> share),
	# with so many rows, or rows at those parts of the way
	k = columns[None, :]
	t = (np.linspace(0, 1, along) if np.isscalar(along) else along)[:, None]
	share = np.broadcast_to(k, (len(t), len(columns))).copy()
	for _ in range(16):   # the edges depend on each other: settle both
		a, b = first(share), last(share)
		s = a + (b - a) * t
		share = low(s) + (high(s) - low(s)) * k
	return on_spine(s, share)


def ribbon(upper, lower, across):
	# A strip between two edges, each a run of (station, share): the second is met at the same parts of its length
	def gone(p):
		q = on_spine(p[:, 0], p[:, 1])
		d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
		return d / d[-1]
	upper, lower = np.asarray(upper, float), np.asarray(lower, float)
	want, have = gone(upper), gone(lower)
	other = np.stack([np.interp(want, have, lower[:, k]) for k in (0, 1)], -1)
	k = np.linspace(0, 1, across)[None, :, None]
	p = upper[:, None] * (1 - k) + other[:, None] * k
	return on_spine(p[..., 0], p[..., 1])


PIVOT, OPENED = (GLASS["swing"]["at"][0], 0, GLASS["swing"]["at"][1]), float(np.radians(GLASS["swing"]["degrees"]))      # what the canopy turns about, just under its rear end
GASKET_CORNER = 374.0, 561.5      # under the skin where the sills end and the canopy's rear edge turns up
GAP = 8.0      # between the arch and the canopy, and 6 along its rear edge, over a black gasket


def canopy(m):
	hinge = m.joint("canopy", PIVOT, None, "rotate", (0, 1, 0), "canopy", rig.eased(OPENED))
	flat = lambda v: (lambda x: np.full(np.shape(x), float(v)))
	inside = (4300, 0, 500)

	def framed_(node, name, rows, hemmed=False):      # a frame's skin, and its black inner side for whoever looks in through the glass across from it
		m.pair(node, name, rows, "paint", inside=inside)
		rows = np.asarray(rows, float)
		out = np.cross(np.gradient(rows, axis=0), np.gradient(rows, axis=1))
		out /= np.maximum(np.linalg.norm(out, axis=2, keepdims=True), 1e-9)
		out *= np.sign((out * (rows - np.array([4300, 0, 500]))).sum())
		m.pair(node, f"{name}.lining", rows - out * 0.8, "seal", inside=inside, inward=True)
		for edge, way in ((0, -1.0), (-1, 1.0)) if hemmed else ():      # the joint's edges closed between the two, or the slit shows the lining's back
			m.pair(node, f"{name}.hem.{'fore' if way < 0 else 'aft'}", np.array([rows[edge], rows[edge] - out[edge] * 0.8]), "seal", facing=(way, 0, 0), smooth=False)
	# windscreen: its glass, the frame along its foot and the arch
	start = lambda v: np.full(np.shape(v), SILL[-1])
	m.pair("airframe", "screen.sill", on_spine(SILL[:, None], GLAZED[None]), "paint", inside=inside)
	m.pair("airframe", "screen", patch(start, BEHIND, flat(0), SCREEN, RUN), "glass", inside=inside)
	framed_("airframe", "screen.frame", patch(start, BEHIND, SCREEN, flat(1), RUN, np.linspace(0, 1, 6)))
	meet = lambda v: np.concatenate([v * GLAZED, np.linspace(v, 1, 9)[1:]])     # columns that hold the glass's corner
	framed_("airframe", "screen.arch", patch(BEHIND, ARCH, flat(0), flat(1), 5, meet(float(SCREEN(BEHIND(1.0))))), True)
	# canopy: a narrow frame at the front, glass, and the frame below and behind it
	framed_(hinge, "canopy.front", patch(lambda v: ARCH(v) + GAP, CLEAR, flat(0), flat(1), 5, meet(float(PANE(CLEAR(1.0))))), True)
	m.pair(hinge, "canopy.glass", patch(CLEAR, flat(HEEL), flat(0), PANE, BACK), "glass", inside=inside)
	most = float(PANE(HEEL))
	m.pair(hinge, "canopy.glass.rear", patch(flat(HEEL), REAR, flat(0), flat(most), 16), "glass", inside=inside)
	end = GLASS["joint"][-1][0]
	framed_(hinge, "canopy.frame", patch(CLEAR, flat(end), PANE, flat(1), BACK, np.linspace(0, 1, 7)))
	over = [[s, float(PANE(s))] for s in np.linspace(end, HEEL, 9)] + [[float(REAR(v)), v] for v in np.linspace(most, 0, 34)[1:]]
	framed_(hinge, "canopy.heel", ribbon(over, [[float(JOINT(v)), v] for v in np.linspace(1, 0, 240)], 8))
	# the black gaskets under its joints
	share = np.linspace(0, 1, 65)
	for name, at in (("canopy.gasket.front", ARCH(share)), ("canopy.gasket.rear", JOINT(share))):
		lip = [(-8, 0.4), (-8, 5.0), (3, 5.0), (15, 5.0)] if name.endswith("front") else [(-8, 5.0), (3, 5.0), (15, 5.0), (15, 0.4)]      # turned up to the fixed skin, so that nothing shows between the two
		m.pair("airframe", name, np.array([under(at + a, share, deep) for a, deep in lip]), "seal", inside=inside)
		m.pair("airframe", name + ".lining", np.array([under(at + a, share, 5.8) for a in (-8, 3, 15)]), "seal", inside=inside, inward=True)
	# the dark well its tail tips into, behind the shelf's end wall: its rear wall, floor and front
	fore, floor = 6108.0, 620.0
	last = np.interp(-fore, -JOINT(share), share)
	round_ = np.linspace(0, last, 25)
	top = under(JOINT(round_) + 14, round_, 5.4)
	foot = np.stack([top[:, 0], top[:, 1], np.full(25, floor)], -1)
	m.pair("airframe", "canopy.well.wall", np.stack([top, foot]), "seal", facing=(-1, 0, 0))
	for side, word in SIDES:
		m.cap("airframe", f"canopy.well.floor.{word}", np.vstack([foot, [[fore, foot[-1, 1], floor], [fore, 0, floor]]]) * [1, side, 1], "seal", (6150, 0, 0))
	end_ = np.linspace(0, float(share_at(fore, floor)), 12)
	front = under(np.full(12, fore), end_, 20.0)
	m.cap("airframe", "canopy.well.front", np.vstack([front, front[:0:-1] * [1, -1, 1]]), "seal", (5000, 0, 700))
	y, z = GASKET_CORNER
	m.pair("airframe", "canopy.gasket.corner", np.array([[(s, y + a, z), (s, y + b, z)] for s, a, b in ((5600, -7, 4), (5652, -18, -1))], float), "seal", facing=(0, 0, 1), smooth=False)


# the airbrake's edges on the spine: share down the section -> station
# its rear joint stands upright (three photos of port, one of starboard and one from above, within 10 mm)
BRAKE_REAR = A.curved([[0, 8319], [0.12, 8315], [0.26, 8307], [0.4, 8302], [1, 8300]])
BRAKE_WELL = 8290.0        # the rear end of the well under it
BRAKE_TONGUE = 0.33   # the share its top's front corner stands at
# its front: a tongue of the spine runs back over its hinge as far as 6575, and either side of that it reaches forward
# in a round lobe (dvids8904926, flickr52055024731 and dvids9117878, laid flat, agree within 15 mm)
BRAKE_LOBE = A.curved([[0, 6303], [0.49, 6303], [0.535, 6274], [0.58, 6251], [0.68, 6227], [0.765, 6220], [0.86, 6231], [0.93, 6262], [0.972, 6303], [1, 6303]])     # share -> station
BRAKE_STEP = A.curved([[6303, 0.49], [6400, 0.493], [6500, 0.507], [6530, 0.492], [6556, 0.44], [6575, BRAKE_TONGUE]])     # station -> the tongue's edge


def brake_face(gap=4.0):
	# The airbrake's edge beside the tongue: its station -> share, the seam's width off the tongue's edge, square to it
	s = np.linspace(6303, 6575, 137)
	share = BRAKE_STEP(s)
	down = np.array([np.linalg.norm(b - a) / 0.02 for a, b in zip(on_spine(s, share - 0.01), on_spine(s, share + 0.01))])     # millimetres to a whole share
	way = np.stack([np.gradient(s), np.gradient(share) * down], -1)
	way /= np.linalg.norm(way, axis=1)[:, None]
	at, far = s - way[:, 1] * gap, share + way[:, 0] * gap / down
	keep = np.concatenate([[True], np.diff(np.maximum.accumulate(at)) > 0]) & (at < 6579)
	at, far = np.append(at[keep], 6579.0), np.append(far[keep], BRAKE_TONGUE)
	return lambda x: np.interp(x, at, far)


def spine(m):
	inside = (8000, 0, 200)
	flat = lambda v: (lambda x: np.full(np.shape(x), float(v)))
	at = lambda v: (lambda x: np.full(np.shape(x), float(v)))
	columns = np.linspace(0, 1, 13)
	# from the canopy's rear edge to the airbrake, down both shoulders
	m.pair("airframe", "spine.fore", patch(lambda v: JOINT(v) + 6, BRAKE_LOBE, flat(0), flat(1), 30, np.concatenate([0.49 * columns, 0.49 + 0.51 * np.linspace(0, 1, 33)[1:]])), "paint", inside=inside)
	tongue = mesh.Part()       # a plate over the airbrake's hinge, seen from below when it is open
	for side, word in SIDES:
		mesh.loft(tongue, f"spine.tongue.{word}", patch(at(6303), at(6575), flat(0), BRAKE_STEP, 41, columns) * [1, side, 1], "paint", inside=np.array(inside) * [1, side, 1])
	mesh.merge(m.part("airframe"), mesh.plate(mesh.whole(tongue, "spine.tongue"), "spine.tongue", 12.0, "bay", "seal"))
	brake = m.joint("airbrake", (6334, 0, 640), None, "rotate", (0, -1, 0), "speedbrake", rig.eased(0.87))
	m.pair(brake, "airbrake.top", patch(at(6579), lambda v: BRAKE_REAR(v) - 4, flat(0), flat(BRAKE_TONGUE), 44, columns), "paint", inside=inside)
	m.pair(brake, "airbrake.side", patch(at(6579), lambda v: BRAKE_REAR(v) - 4, flat(BRAKE_TONGUE), flat(0.992), 44, np.linspace(0, 1, 33)), "paint", inside=inside)     # corner for corner with its front
	m.pair(brake, "airbrake.front", patch(lambda v: BRAKE_LOBE(v) + 4, at(6579), brake_face(), flat(0.992), 41, np.linspace(0, 1, 33)), "paint", inside=inside)
	whole = np.concatenate([BRAKE_TONGUE * columns, BRAKE_TONGUE + (1 - BRAKE_TONGUE) * columns[1:]])
	m.pair("airframe", "spine.aft", patch(BRAKE_REAR, at(11300), flat(0), flat(1), 62, whole), "paint", inside=inside)
	m.pair("airframe", "spine.tail", patch(at(11300), at(14622), flat(0), flat(1), 76, whole), "paint", inside=(13000, 0, -100))


# --- fin -------------------------------------------------------------------------
HINGE = (np.array([13694.0, 168.0]), np.array([15291.0, 2400.0]))   # the rudder's hinge line: (station, up) at its foot and its top (the slot read in dvids7636971, dvids8904926 and flickr48390065017)
SLOT = 58.0    # from there forward to the fixed skin's end, all the way up


def hinge_share(z):
	a, b = A.FIN_LEADING(z), A.FIN_TRAILING(z)
	s = HINGE[0][0] + (np.asarray(z, float) - HINGE[0][1]) * (HINGE[1][0] - HINGE[0][0]) / (HINGE[1][1] - HINGE[0][1])
	return (s - a) / (b - a)


def blade(points, first, last, height, count, sharp=False):
	# One ring round part of a section between two shares of the chord, from the rear over side 1 to the rear of side -1
	k = np.linspace(0, 1, count)
	k = first + (last - first) * (k ** 1.6 if first == 0 else k)
	return np.concatenate([points(height, k[::-1], 1), points(height, k[1:] if first == 0 else k, -1)])


def nosed(points, at, start, columns=7, back=1.0, count=14):
	# A control surface's ring: its skin from the rear edge to its start, round its nose about the hinge, and back
	k = np.linspace(back, start, count)
	top, low = points(at, k, 1), points(at, k[::-1], -1)
	middle, half = (top[-1] + low[0]) / 2, (top[-1] - low[0]) / 2
	forward = np.cross(half, np.cross(half, top[-2] - top[-1]))
	forward = forward / np.linalg.norm(forward) * np.linalg.norm(half) * 0.92
	a = np.linspace(0, np.pi, columns + 2)[1:-1]
	return np.vstack([top, middle + half * np.cos(a)[:, None] + forward * np.sin(a)[:, None], low])


def cove(points, at, first, last, columns=7, count=20, front=True):
	# A fixed surface's ring ending in a hollow the control's nose turns in
	k = np.linspace(0, 1, count)
	k = first + (last - first) * (k ** 2.6 if front else k)
	top, low = points(at, k[::-1], 1), points(at, k[1:] if front else k, -1)
	middle, half = (top[0] + low[-1]) / 2, (top[0] - low[-1]) / 2
	forward = np.cross(half, np.cross(half, top[0] - top[1]))
	forward = forward / np.linalg.norm(forward) * np.linalg.norm(half)
	a = np.linspace(np.pi, 0, columns + 2)[1:-1]
	return np.vstack([top, low, middle + half * np.cos(a)[:, None] - forward * np.sin(a)[:, None]])


SHOULDER = 2760.0     # where the fin's crest begins to round over


def fin(m):
	def ring(z, last):
		return cove(A.fin, np.array(z), 0.0, last, count=22)
	z = np.unique(np.concatenate([steps(150, 2392, 90), [172]]))
	fixed = np.array([ring(v, float(np.clip(hinge_share(v) - SLOT / (A.FIN_TRAILING(v) - A.FIN_LEADING(v)), 0.05, 0.97))) for v in z])
	m.loft("airframe", "fin", fixed, lambda i, j: "cove" if j >= 43 else "paint", closed=True)
	# above the rudder the fin runs on to its rear edge, to a tip its outline rounds over (dvids8904926, dvids7636971)
	tip = np.array(A.SHAPE["fin"]["tip"], float)
	straight = [(float(A.FIN_LEADING(v)), v) for v in (2600, 2650, 2700, 2750)]     # the leading edge, which the tip carries on without a corner
	line = np.vstack([fittings.smooth(np.vstack([straight, tip[:-1]]), 2400, closed=False), tip[-1]])
	def halved(s, z):     # half the thickness at these places: the section's own, rounded over to the outline
		a, b = A.FIN_LEADING(z), A.FIN_TRAILING(z)
		half = np.maximum(A._fin_half(np.clip((s - a) / (b - a), 0, 1)), 0.05) * A._fin_width(np.minimum(z, 2760))
		away = np.sqrt((s[:, None] - line[None, :, 0]) ** 2 + (z[:, None] - line[None, :, 1]) ** 2).min(1)
		round_ = 9.0
		return np.minimum(half, np.where(away < round_, np.sqrt(np.maximum(2 * round_ * away - away ** 2, 0.04)), round_ + (away - round_) * 0.22))
	def top(z):
		first, last = float(A.FIN_LEADING(z)), float(A.FIN_TRAILING(z)) if z > 2391 else 15760.0
		s = first + (last - first) * np.linspace(0, 1, 26) ** 1.6
		half = halved(s, np.full(26, z))
		if z < 2532:   # as wide at its rear as at the hinge, up to the light
			full = 31.5 * (1 - A.ease(z, 2499, 2526))
			half = np.maximum(half, full * A.ease(s, 14900, 15150))
		return np.concatenate([np.column_stack([s, half, np.full(26, z)])[::-1], np.column_stack([s, -half, np.full(26, z)])[1:]])
	rows = [top(float(z)) for z in (2376, 2412, 2430, 2450, 2464, 2478, 2492, 2502, 2511, 2520, 2534, 2560, 2620, 2680, 2730, SHOULDER)]
	rows[0][:, 2] = np.interp(rows[0][:, 0], [15170, 15210, 15745], [2376, 2402, 2386])   # its foot over the rudder
	m.loft("airframe", "fin.tip", np.array(rows), "paint", closed=True)
	# its crest, a station at a time: up one side, over the outline and down the other
	over = []
	for s in rows[-1][25:, 0]:
		z = SHOULDER + max(float(np.interp(s, line[:, 0], line[:, 1])) - SHOULDER, 0) * (1 - np.linspace(1, 0, 16) ** 2)
		half = halved(np.full(16, s), z)
		half[-1] = 0
		over.append(np.concatenate([np.column_stack([np.full(16, s), half, z]), np.column_stack([np.full(16, s), -half, z])[-2::-1]]))
	m.loft("airframe", "fin.tip.crest", np.array(over), "paint", inside=(15400, 0, 2600))
	m.cap("airframe", "fin.tip.end", over[-1], "paint", (15400, 0, 2700))
	m.cap("airframe", "fin.tip.foot", rows[0], "paint", (15600, 0, 2600))
	rear_ = lambda z: float(np.interp(z, [r[0][2] for r in rows[:8]], [r[0][0] for r in rows[:8]]))
	m.loft("airframe", "vent.fin", np.array([[[rear_(z) + 1.2, y, z] for y in (-w, w)] for z, w in ((2390, 23), (2396, 27), (2410, 27), (2440, 27), (2456, 27), (2462, 23))]), "dark", facing=(1, 0, 0), smooth=False)
	loop = [(-15, 2458), (-15, 2412), (-11, 2402), (0, 2398), (11, 2402), (15, 2410), (15, 2420)]
	m.tube("airframe", "vent.fin.lip", [(rear_(z) + 1.6, y, z) for y, z in loop], 1.5, "steel", columns=6)
	# the tail light's housing along the band under the tip
	turn = np.linspace(0, 2 * np.pi, 20, endpoint=False)
	blunt = lambda v: np.sign(v) * np.abs(v) ** 0.62
	hoop = lambda s, y, z, up: np.column_stack([np.full(20, s), y * blunt(np.sin(turn)), z + up * blunt(np.cos(turn))])
	m.loft("airframe", "light.fin.housing", np.array([hoop(s, y, z, up) for s, y, z, up in ((15740, 24, 2488, 18), (15790, 30.5, 2487, 24), (15820, 30.5, 2486, 25), (15848, 28, 2484, 26))]), "paint", closed=True)
	m.tube("airframe", "light.fin.ring", [(15847, 0, 2483), (15850, 0, 2483), (15872, 0, 2483), (15874, 0, 2483), (15868, 0, 2483)], [28, 29.5, 29.5, 26, 21], "gap", columns=20)
	m.box("airframe", "light.fin.foot", (15860, 0, 2454), (8, 16, 4), "gap", bevel=4)
	m.tube("airframe", "light.fin", [(15867, 0, 2483), (15877, 0, 2483), (15882, 0, 2483), (15884, 0, 2483)], [21, 21, 17, 9], "tail", columns=20)
	joint = m.joint("rudder", (HINGE[0][0], 0, HINGE[0][1]), None, "rotate", (HINGE[0][0] - HINGE[1][0], 0, HINGE[0][1] - HINGE[1][1]), "rudder", WHOLE)
	low, high = 176.0, 2366.0
	rows = []
	for v in steps(low, high, 90):
		start = float(hinge_share(v) + 14.0 / (A.FIN_TRAILING(v) - A.FIN_LEADING(v)))
		p = nosed(A.fin, np.array(v), start)
		share = np.clip((p[:, 0] - p[:, 0].min()) / np.ptp(p[:, 0]), 0, 1)
		down = np.interp(p[:, 0], [HINGE[0][0], 14566], [0, -116]) * (1 - A.ease(v, low, 420))   # its foot follows the housing down
		up = np.interp(share, [0.0, 1.0], [26, 11]) * A.ease(v, 2200, high)
		p[:, 0] += share * (A.FIN_TRAILING(v + down + up) - A.FIN_TRAILING(v))
		p[:, 2] += down + up
		rows.append(p)
	rows = np.array(rows)
	m.loft(joint, "rudder", rows, lambda i, j: "cove" if 13 <= j < 21 else "paint", closed=True)
	m.cap(joint, "rudder.foot", rows[0], "gap", rows.mean((0, 1)))
	m.cap(joint, "rudder.top", rows[-1], "gap", rows.mean((0, 1)))


def scoop(m):
	# The round intake at the fin's foot, its fairing back to the slot, and the doubler behind the slot
	columns = 40
	a = np.linspace(-np.pi, np.pi, columns + 1)[:-1] + np.pi / columns
	def ring(s):
		t = A.ease(s, 11180, 11800)
		top = np.interp(s, [11108, 11180, 11309, 11699, 12270], [626, 626, 628, 602, 541])
		wide = 112 + 8 * t
		up, down = (512 + (top - 512) * np.cos(a)), 512 + 113 * np.cos(a)
		z = np.where(np.cos(a) > 0, up, down)
		y = wide * np.sin(a)
		foot = 236.0
		square = np.where(np.cos(a) > 0, y, np.sign(np.sin(a)) * np.maximum(np.abs(y), np.sign(-np.cos(a)) * wide * (1 + 0.25 * np.cos(a) ** 6)))
		y = y + (square - y) * t
		z = np.where(np.cos(a) < 0, z + (foot + (512 - foot) * (1 + np.cos(a)) - z) * t, z)
		return np.stack([np.full(columns, float(s)), y, z], -1)
	s = np.concatenate([[11122], np.linspace(11130, 12262, 34)])
	rows = [ring(v) for v in s]
	middle = rows[0].mean(0)
	lip = [middle + (rows[1] - rows[1].mean(0)) * [0, k, k] + [d, 0, 0] for k, d in ((0.80, 60), (0.82, 4), (0.86, -9), (0.92, -13), (0.97, -6))]
	m.loft("airframe", "scoop", np.array(lip + rows[1:]), "paint", closed=True)
	throat = [middle + (rows[1] - rows[1].mean(0)) * [0, k, k] + [d, 0, 0] for k, d in ((0.80, 60), (0.80, 420))]
	m.loft("airframe", "scoop.throat", np.array(throat), "dark", closed=True, inward=True)
	m.cap("airframe", "scoop.end", throat[-1], "dark", throat[-1].mean(0) + [100, 0, 0])
	m.cap("airframe", "scoop.rear", rows[-1], "dark", rows[-1].mean(0) - [100, 0, 0])
	# the pedestal it stands on
	keel = lambda v: A.CROWN(v)
	rows = [[[v, side * w, z] for side, w, z in ((1, w0 + flare, keel(v) - 60), (1, w0, 330), (1, w0 * 0.9, 420), (-1, w0 * 0.9, 420), (-1, w0, 330), (-1, w0 + flare, keel(v) - 60))] for v, w0, flare in ((11085, 0.3, 0.3), (11090, 5, 34), (11150, 42, 34), (11240, 78, 34), (11400, 100, 34), (11700, 112, 34))]
	m.loft("airframe", "scoop.foot", np.array(rows, float), "paint", inside=(11500, 0, 300))
	# behind the slot the fairing goes on, flush with the fin at its rear
	for side, word in SIDES:
		rows = []
		for k in np.linspace(0, 1, 12):
			front, rear, z = 12396.0, 12729 + (12936 - 12729) * k, 226 + (512 - 226) * k
			line = [[front - 14, side * 60, z], [front, side * (116 - 6 * k), z]]
			for t in np.linspace(0, 1, 9)[1:]:
				s0 = front + (rear - front) * t
				share = (s0 - A.FIN_LEADING(z)) / (A.FIN_TRAILING(z) - A.FIN_LEADING(z))
				skin = A.fin(np.array(z), np.array(share), 1)[1]
				line.append([s0, side * ((116 - 6 * k) * (1 - A.ease(t, 0, 1)) + (skin + 1.5) * A.ease(t, 0, 1)), z])
			rows.append(line)
		m.loft("airframe", f"doubler.{word}", np.array(rows), lambda i, j: "dark" if j == 0 else "paint", inside=(12600, -side * 500, 350))
		nose = np.array(rows)[:, :2]     # its front's other side, seen from astern past the fin
		m.loft("airframe", f"doubler.nose.back.{word}", np.stack([nose[:, 0], nose.mean(1) + [1.5, 0, 0], nose[:, 1]], 1), "dark", facing=(1, 0, 0), smooth=False)
		m.cap("airframe", f"doubler.top.{word}", np.array(rows[-1]), "paint", (12600, 0, 300))
		# the slot's inner wall, dark
		m.loft("airframe", f"slot.{word}", [[[12200, side * 66, 118], [12200, side * 66, 512]], [[12400, side * 66, 118], [12400, side * 66, 512]]], "dark", facing=(0, side, 0))


# --- wings --------------------------------------------------------------------------
WHOLE = [[-np.pi, -np.pi], [np.pi, np.pi]]   # a joint its drive turns as it reads
ROOT, END = 960.0, 5262.0
SLAT = A.SHAPE["slat"]
FIXED, SPLIT, TIP = (float(SLAT["cuts"][k]) for k in ("inner", "split", "outer"))
SLAT_REAR, SLAT_SLANT = A.curved(SLAT["rear"]), A.curved(SLAT["slant"])     # the wing's edge behind the slats, along the stream, and how far each cut across them runs in for each mm aft
FLAP = (1253.0, 3233.0, 5206.0)                # the flaperons' ends
HINGE_LINE = A.curved([[900, 12032], [1319, 12057], [3241, 12170], [5219, 12287], [5400, 12298]])


class Slide:
	# What the slats turn about, on the starboard side, and the rounded ramp on the wing their backs slide on: a surface of
	# revolution through the wing's edge behind them, down to where it leaves the wing below
	def __init__(self):
		self.at, far = (np.append(A.LEADING(y), 0.0)[[0, 2, 1]] + [aft, y, up] for y, aft, up in SLAT["axis"])
		self.way = (far - self.at) / np.linalg.norm(far - self.at)
		self.up = np.array([0, 0, 1.0]) - self.way[2] * self.way
		self.up /= np.linalg.norm(self.up)
		self.fore = np.cross(self.up, self.way)
		self.fore *= -np.sign(self.fore[0])
		edge = np.array([self.told(self.edge(y)) for y in np.linspace(FIXED, TIP, 60)])
		self.radius = lambda along: np.interp(along, edge[:, 0], edge[:, 1])

	def edge(self, y, more=0.0):
		e = float(SLAT_REAR(y))
		return across(y, float(SLAT_SLANT(y)), e)(e + more, 1)

	def told(self, p):     # a place as how far along the line it is, how far from it, and turned how far from up toward the nose
		v = np.asarray(p, float) - self.at
		up, fore = v @ self.up, v @ self.fore
		return np.array([v @ self.way, np.hypot(up, fore), np.arctan2(fore, up)])

	def place(self, along, radius, turn):
		along, radius, turn = np.broadcast_arrays(*(np.asarray(v, float)[..., None] for v in (along, radius, turn)))
		return self.at + self.way * along + radius * (np.cos(turn) * self.up + np.sin(turn) * self.fore)

	def out(self, along, radius, more=0.0):     # the turn at which it comes out of the wing's underside, or this much past it
		def left(turn):
			p = self.place(along, radius, turn)
			lead, tail = A.LEADING(p[1])[0], A.TRAILING(p[1])[0]
			return p[2] - A.wing(p[1], np.clip((p[0] - lead) / (tail - lead), 0, 1), -1)[2] + more
		b = next(t for t in np.linspace(-0.4, 1.6, 101) if left(t) < 0)
		a = b - 0.02
		for _ in range(30):
			c = (a + b) / 2
			a, b = (c, b) if left(c) > 0 else (a, c)
		return b


def across(y, slant, reach):
	# Points on the wing by their distance behind the leading edge, along a cut that starts at a place out on the edge and
	# runs in as it goes aft, as far as a reach, and on along the stream behind it
	def at(off, up):
		off = np.asarray(off, float)
		out = y - slant * np.minimum(off, reach)
		lead, tail = A.LEADING(out)[..., 0], A.TRAILING(out)[..., 0]
		return A.wing(out, off / (tail - lead), up)
	return at


def cornered(offs, reach):
	# Distances along a cut with the nearest moved onto the corner it turns at
	offs = np.array(offs, float)
	offs[np.abs(offs - reach).argmin()] = reach
	return offs


def chord_share(y, s):
	return (s - A.LEADING(y)[..., 0]) / (A.TRAILING(y)[..., 0] - A.LEADING(y)[..., 0])


def wing(m):
	slide = Slide()
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		home, far = m.joint(f"wing_{word}", (0, 0, 0), None, "morph"), m.joint(f"wing_outer_{word}", (0, 0, 0), None, "morph")     # and what breaks off it, with all that rides there
		for name, at in (("slat_inner", (8200, 2600, -720)), ("slat_outer", (10200, 4220, -800)), ("flaperon_inner", (12400, 2250, -900)), ("flaperon_outer", (12500, 4220, -860)), ("pod", (12000, 5370, -835))):
			m.joint(f"flex_{name}_{word}", np.array(at, float) * mirror, None if name.endswith("inner") else far, "bend")
		points = lambda y, share, up: A.sunk(A.wing(y, share, up)) if side > 0 and up > 0 else A.wing(y, share, up)
		def fixed(y, slant=0.0, reach=0.0):   # a section with its own leading edge, ending in the flaperon's cove
			if not slant:
				last = float(chord_share(np.array(y), HINGE_LINE(y)))
				return cove(points, np.array(y), 0.0, last - 0.004, count=30)
			end = np.array(y - slant * reach)
			chord, on = float(A.TRAILING(end)[0] - A.LEADING(end)[0]), across(y, slant, reach)
			return cove(lambda _, share, up: on(cornered(np.asarray(share) * chord, reach), up), np.array(y), 0.0, float(chord_share(end, HINGE_LINE(end))) - 0.004, count=30)
		def cut(y):     # one behind the slat: the skin starts at the slat's edges and the ramp its back slides on joins them
			slant, edge = float(SLAT_SLANT(y)), float(SLAT_REAR(y))
			end, on = np.array(y - slant * edge), across(y, slant, edge)
			chord = float(A.TRAILING(end)[0] - A.LEADING(end)[0])
			last = (float(chord_share(end, HINGE_LINE(end))) - 0.004) * chord
			t, b = slide.told(on(edge, 1)), low_edge(y)
			grid = np.linspace(0, 1, 24)
			top = on((edge + 2 + (last - edge - 2) * grid)[::-1], 1)
			low = on(cornered(b + 5 + (last - b - 5) * grid, edge), -1)
			k, foot = np.linspace(0, 1, 13)[1:-1], slide.told(on(b, -1))
			along = t[0] + (foot[0] - t[0]) * k
			front = slide.place(along, slide.radius(along) - 3, t[2] + (foot[2] - t[2]) * k)
			middle, half = (top[0] + low[-1]) / 2, (top[0] - low[-1]) / 2
			forward = np.array([-np.linalg.norm(half), 0, 0])
			t = np.linspace(np.pi, 0, 9)[1:-1]
			hollow = middle + half * np.cos(t)[:, None] + forward * np.sin(t)[:, None]
			return np.vstack([top, front, low, hollow])
		def low_edge(y):     # how far behind the leading edge the ramp meets the wing's underside
			on, (a, b) = across(y, float(SLAT_SLANT(y)), float(SLAT_REAR(y))), (20.0, 400.0)
			for _ in range(30):
				c = (a + b) / 2
				along, radius, _turn = slide.told(on(c, -1))
				a, b = (c, b) if radius > slide.radius(along) else (a, c)
			return a
		inner = np.array([fixed(y) for y in np.unique(np.concatenate([steps(ROOT, FIXED, 80), [985, 1002, 1012, 1025, 1036, 1047, 1058, 1070, 1083, 1098, 1116, 1140, 1165, 1193, 1258, 1300, 1340, 1392]]))])
		# its nose runs on into the body's side, on the same places along the chord as the first section
		share = (float(chord_share(np.array(ROOT), HINGE_LINE(ROOT))) - 0.004) * np.linspace(0, 1, 30) ** 2.6
		share = share[: np.searchsorted(A.LEADING(ROOT)[0] + share * (A.TRAILING(ROOT)[0] - A.LEADING(ROOT)[0]), 7340.0)]
		stub = np.array([np.vstack([points(np.array(y), share[::-1], 1), points(np.array(y), share[1:], -1)]) for y in (850, 872, 888, 902, 916, 930, 945, ROOT)])
		m.loft(home, f"wing.root.{word}", stub * mirror, "paint", inside=(6900, side * 900, -610))
		at = np.unique(np.concatenate([np.linspace(7460, 11700, 86), [11740, 11780, 11820, 11845, 11870, 11904]]))
		m.loft(home, f"wing.shelf.{word}", A.ledge(at) * mirror, "paint", inside=(9600, side * 1200, -900))
		paint = lambda first: (lambda i, j: "paint" if j < first else "gap")
		m.loft(home, f"wing.inner.{word}", inner * mirror, paint(58), closed=True)
		near, beyond = (np.array([cut(y) for y in steps(*ends, 105)]) for ends in ((FIXED, SPLIT), (SPLIT, TIP)))
		for node, name, rows, torn, whole in ((home, "middle", near, -1, near), (far, "far", beyond, 0, beyond)):     # a wing breaks between its slats, along the section there, which runs in to the flaperons' joint
			m.loft(node, f"wing.{name}.{word}", rows * mirror, lambda i, j: "ramp" if 23 <= j < 35 else "paint" if j < 58 else "gap", closed=True)
			m.cap(node, f"wing.break.{name}.{word}", rows[torn] * mirror, "gap", whole.mean((0, 1)) * mirror)
		outer = np.array([fixed(y, float(SLAT_SLANT(TIP)) * (5206 - y) / (5206 - TIP) if y < 5206 else 0.0, float(SLAT_REAR(TIP))) for y in (TIP, 5140, 5175, 5206, END)])
		m.loft(far, f"wing.outer.{word}", outer * mirror, paint(58), closed=True)
		for node, name, whole, notched, way in ((home, "inner", inner[-1], near[0], 1), (far, "outer", outer[0], beyond[-1], -1)):     # the walls at the slats' ends, no further: the wheel's bay runs through behind
			top, low = (part[part[:, 0] < notched[k, 0] - 1] for part, k in ((whole[:30], 23), (whole[30:59], 35)))
			wall = np.vstack([notched[23:24], top, low, notched[35:23:-1]]) * mirror     # the ramp and what of the whole section stands ahead of it
			m.cap(node, f"wing.step.{name}.{word}", wall, "gap", wall.mean(0) - [0, side * way * 40, 0], smooth=False)
		m.cap(far, f"wing.end.{word}", outer[-1] * mirror, "paint", outer[0].mean(0) * mirror)
		# slats
		for name, (y0, y1) in (("inner", (FIXED + 4, SPLIT - 4)), ("outer", (SPLIT + 4, TIP - 4))):
			def slat(y):     # its skin from the edge behind round the nose to the edge below, and its back along the ramp
				edge = float(SLAT_REAR(y))
				on, b = across(y, float(SLAT_SLANT(y)), edge), low_edge(y)
				t = np.linspace(0, 1, 16) ** 2.6
				top, low = on(((edge - 3) * t)[::-1], 1), on((b * t)[1:], -1)
				k, (foot, crest) = np.linspace(0, 1, 11)[1:-1], (slide.told(p) for p in (low[-1], top[0]))
				along = foot[0] + (crest[0] - foot[0]) * k
				return np.vstack([top, low, slide.place(along, slide.radius(along), foot[2] + (crest[2] - foot[2]) * k)])
			rows = np.array([slat(y) for y in steps(y0, y1, 105)]) * mirror
			middle = (slide.at + slide.way * (((y0 + y1) / 2 - slide.at[1]) / slide.way[1])) * mirror
			joint = m.joint(f"slat_{name}_{word}", middle, f"flex_slat_{name}_{word}", "rotate", -side * slide.way * mirror, "slat", WHOLE)
			m.loft(joint, f"slat.{name}.{word}", rows, lambda i, j: "paint" if j < 30 else "ramp", closed=True)
			for k, (s, y, length, width) in enumerate(SLAT["tracks"]):     # the curved tracks that carry it, out through the wing's underside
				if not y0 < y < y1:
					continue
				lead, tail = A.LEADING(y)[0], A.TRAILING(y)[0]
				along = slide.told(A.wing(y, (s - lead) / (tail - lead), -1))[0]
				back = np.array([s + 0.605 * length / 2, y - 0.796 * length / 2])
				lead, tail = A.LEADING(back[1])[0], A.TRAILING(back[1])[0]
				outer_, inner_ = slide.radius(along) + 4, slide.told(A.wing(back[1], (back[0] - lead) / (tail - lead), -1))[1]
				start = slide.told(slide.edge(y))[2] + 0.2
				ends = [slide.out(along, r, 3.0) for r in (outer_, inner_)]
				bars = [[slide.place(along + w * width / 2, r, start + (ends[n] - start) * t) for n, r, w in ((0, outer_, -1), (0, outer_, 1), (1, inner_, 1), (1, inner_, -1))] for t in np.linspace(0, 1, 9)]
				bars = np.array(bars) * mirror
				m.loft(joint, f"track.arm.{word}.{k}", bars, "bronze", closed=True, smooth=False)
				m.cap(joint, f"track.arm.{word}.{k}.foot", bars[-1], "bronze", bars[-2].mean(0), smooth=False)
				m.cap(joint, f"track.arm.{word}.{k}.head", bars[0], "bronze", bars[1].mean(0), smooth=False)
			m.cap(joint, f"slat.{name}.{word}.a", rows[0], "groove", rows[1].mean(0))
			m.cap(joint, f"slat.{name}.{word}.b", rows[-1], "groove", rows[-2].mean(0))
		# flaperons
		for name, y0, y1 in (("inner", FLAP[0], FLAP[1] - 4), ("outer", FLAP[1] + 4, FLAP[2])):
			rows = np.array([nosed(points, np.array(y), float(chord_share(np.array(y), HINGE_LINE(y))) + 0.0015, count=12) for y in steps(y0, y1, 120)]) * mirror
			axis = (points(np.array(y0), np.array(chord_share(np.array(y0), HINGE_LINE(y0))), 1) + points(np.array(y0), np.array(chord_share(np.array(y0), HINGE_LINE(y0))), -1)) / 2 * mirror
			far = np.array(y1)
			end = (points(far, np.array(chord_share(far, HINGE_LINE(y1))), 1) + points(far, np.array(chord_share(far, HINGE_LINE(y1))), -1)) / 2 * mirror
			joint = m.joint(f"flaperon_{name}_{word}", axis, f"flex_flaperon_{name}_{word}", "rotate", side * (end - axis), f"{'trailing' if name == 'inner' else 'aileron'}.{word}", WHOLE)
			m.loft(joint, f"flaperon.{name}.{word}", rows, "paint", closed=True)
			m.cap(joint, f"flaperon.{name}.{word}.a", rows[0], "paint", rows[1].mean(0))
			m.cap(joint, f"flaperon.{name}.{word}.b", rows[-1], "paint", rows[-2].mean(0))
		pod(m, side, word)


# The stations each pod's dark ends begin at (dvids8904926, flickr52055024731)
CONES = {"left": (11107, 12830), "right": (11085, 13104)}


def pod(m, side, word):
	p = A.pod(side, 48, 28)
	node = m.joint(f"pod_{word}", (0, 0, 0), f"flex_pod_{word}")
	fore, aft = CONES[word]
	at = p[:, 0, 0]
	cut = {s: p[k - 1] + (p[k] - p[k - 1]) * (s - at[k - 1]) / (at[k] - at[k - 1]) for s in (fore, aft) for k in [int(np.searchsorted(at, s))]}
	m.loft(node, f"pod.{word}.fore", np.concatenate([p[1:-1][at[1:-1] < fore - 2], cut[fore][None]]), "cone", closed=True)
	m.loft(node, f"pod.{word}", np.concatenate([cut[fore][None], p[(at > fore + 2) & (at < aft - 2)], cut[aft][None]]), "pod", closed=True)
	m.loft(node, f"pod.{word}.aft", np.concatenate([cut[aft][None], p[1:-1][at[1:-1] > aft + 2]]), "cone", closed=True)
	m.cap(node, f"pod.{word}.nose", p[1], "cone", p[4].mean(0))
	m.cap(node, f"pod.{word}.tail", p[-2], "cone", p[-5].mean(0))


def canards(m):
	at = np.array(A.LAYOUT["canard"]["axis"]["at"], float)
	sweep, dip = np.radians([A.LAYOUT["canard"]["axis"][k] for k in ("sweep", "dip")])
	spigot = np.array([np.tan(sweep), 1, -np.tan(dip)])
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		joint = m.joint(f"canard_{word}", at * mirror, None, "rotate", spigot * [side, 1, side], f"canard.{word}", WHOLE)
		rows = A.canards([*steps(690, 1880, 95), 1890], 44)
		tip = rows[-1].copy()
		tip[:, 1] += 6
		tip[:, 2] = tip[:, 2].mean() + (tip[:, 2] - tip[:, 2].mean()) * 0.5 + 0
		rows = np.concatenate([rows, [tip]]) * mirror
		m.loft(joint, f"canard.{word}", rows, "paint", closed=True)
		m.cap(joint, f"canard.{word}.tip", rows[-1], "paint", rows[0].mean(0))
		m.cap(joint, f"canard.{word}.root", rows[0], "paint", rows[-1].mean(0))
		along = lambda t: [(at + np.array([np.tan(sweep), 1, -np.tan(dip)]) * v) * mirror for v in t]
		m.tube(joint, f"canard.{word}.spigot", along((-110, -40)), 40, "metal", columns=24)
		hub = [p - np.array([0, 0, 0.11 * max(v, 0) * (v / 120 + 0.35)]) for p, v in zip(along((-60, -58, -50, -34, 0, 40, 80, 120)), (-60, -58, -50, -34, 0, 40, 80, 120))]
		m.tube(joint, f"canard.{word}.hub", hub, [22, 34, 43, 47, 46, 41, 32, 16], "paint", columns=24)     # its fairing, sinking into the surface


# --- engines' nozzles ------------------------------------------------------------------
PETALS = 12
RING = 14146.0      # where the petals hinge
EXIT = tuple(A.SHAPE["nozzle"]["exit"])     # the petals' end: its station, and the radius at their corners


def nozzles(m):
	# Each engine aft of the skin: overlapping plates to a bare band, the casing's upper and lower panels, the collar, and
	# the flaps and petals; within, the liner and the afterburner's holders
	turn = np.linspace(0, 2 * np.pi, 72, endpoint=False)
	last = A.aft(np.array([A.END]))[0]
	for side, word in SIDES:
		place = A.engine(side)
		mirror = np.array([1.0, side, 1.0])
		def tube(name, rows, finish, inward=False, columns=turn, **more):
			m.loft("airframe", f"{name}.{word}", np.array([place(s, r, columns) for s, r in rows]), finish, closed=True, inward=inward, **more)
		def arc(name, rows, clocks, finish, **more):
			# rows of (station, radius below the casing's own)
			a = np.radians(clocks)
			m.loft("airframe", f"{name}.{word}", np.array([place(s, A.casing(s, a) - deep, a) for s, deep in rows]), finish, inside=place(13800.0), **more)
		# the plates over the gap between the skin's end and the engine's casing, painted as the skin
		skin = last[:42]
		own = place(14100.0)[None] * mirror
		way = (A.engine(1)(14101.0) - A.engine(1)(14100.0))
		unit = way / np.linalg.norm(way)
		off = skin - own
		along = off @ unit
		across = off - along[:, None] * unit
		up = np.array([0.0, 0, 1]) - unit[2] * unit
		out = np.cross(up, unit)     # toward outboard
		clock = np.arctan2(across @ out / np.linalg.norm(out), across @ up / np.linalg.norm(up))
		s0, r0 = 14100 + along * unit[0], np.linalg.norm(across, axis=1)
		m.loft("airframe", f"shingle.{word}", np.array([place(s0 + (13573 - s0) * t, r0 + (500.0 - r0) * t, clock) for t in np.linspace(0, 1, 6)]), "paint", inside=place(13400.0))
		tube("joint.fore", [(13572, 499), (13572.5, 491), (13578, 491)], "gap")
		tube("joint.panel", [(13634, 489.5), (13642, 489)], "gap")
		tube("joint.collar", [(14083, 442.5), (14093, 441.5)], "gap")
		upper, lower = np.linspace(-91, 91, 61), np.concatenate([[91, 94.4], np.linspace(98, 262, 56), [265.6, 269]])
		arc("band", [(13576, 8), (13576, 0), (13606, 0), (13637, 0), (13637, 6)], np.linspace(-94.4, 94.4, 63), "metal")
		arc("casing.upper", [(13640, 6), (13640, 0)] + [(s, 0) for s in np.linspace(13715, 14012, 5)] + [(14087, 0), (14087, 6)], upper, "metal")
		arc("casing.lower", [(13640, 0)] + [(s, 0) for s in np.linspace(13715, 14012, 5)] + [(14087, 0), (14087, 6)], lower, "metal")
		arc("casing.fore", [(13570, 14), (13570, 0), (13606, 0), (13640, 0)], lower[1:-1], "metal")
		tube("collar", [(14091, 441), (14091, 447.5), (14097, 449), (14148, 445), (14168, 442), (14173, 438), (14173, 429)], "ring")
		tube("collar.inside", [(14173, 429), (14060, 424), (13930, 420)], "dark", inward=True)
		# the bolts round its joints and along its split, and the dark clips along its lower joints
		def bolt(name, s, a, r=7.5, high=5.0):
			a = np.radians(a)
			foot = float(A.casing(s, a))
			m.tube("airframe", f"casing.bolt.{name}.{word}", [place(s, foot - 1, a), place(s, foot + high - 1.5, a), place(s, foot + high, a)], [r, r, r * 0.7], "steel", columns=8)
		for a in (16.3, 31.2, 47.6, 64.0, 78.4):
			bolt(f"fore.{a:.0f}", 13652, a), bolt(f"fore.in.{a:.0f}", 13652, -a)
		for a in (11.4, 38.0, 67.8, 82.7, 97.9, -11.4, -38.0, -67.8, -82.7, -97.9):
			bolt(f"aft.{a:.0f}", 14074, a)
		for s in (13652, 13748, 13844, 13940, 14035):
			bolt(f"split.{s}", s, 93), bolt(f"split.in.{s}", s, -93)
		for name, s, clocks in (("fore", 13592, np.arange(152, 250, 10.7)), ("aft", 14078, np.arange(117, 250, 15.0))):
			for a in clocks:
				if name == "fore" and 214 < a < 218:      # under the corner of the riveted panel
					continue
				t, r = np.radians(a), float(A.casing(s, np.radians(a)))
				m.box("airframe", f"casing.clip.{name}.{a:.0f}.{word}", place(s, r + 2, t), (6, 15, 4), "dark", axes=np.array([place(s + 1, r, t) - place(s, r, t), (place(s, r, t + 1e-3) - place(s, r, t)) / (r * 1e-3), place(s, r + 1, t) - place(s, r, t)]), bevel=2)
		# the plates painted as the skin that close the belly's end down to the casing
		row = last[103:117]
		row = np.vstack([[[np.interp(v, row[::-1, 1], row[::-1, k]) for k in range(3)] for v in (EDGE,)], row[(row[:, 1] < EDGE - 1) & (row[:, 1] > 256)], [[np.interp(v, row[::-1, 1], row[::-1, k]) for k in range(3)] for v in (250.0,)]])     # from the shovel's edge to the panel between the engines
		belly = row * mirror
		off = belly * mirror - own
		along = off @ unit
		across = off - along[:, None] * unit
		clock = np.arctan2(across @ out / np.linalg.norm(out), across @ up / np.linalg.norm(up))
		s0, r0 = 14100 + along * unit[0], np.linalg.norm(across, axis=1)
		r1 = A.casing(13568, clock) - 5
		rows = np.array([place(s0 + (13568 - s0) * t, r0 + (r1 - r0) * t ** 0.8, clock) for t in np.linspace(0, 1, 6)])
		rows[:, 0] = belly_edge(np.linspace(0, 1, 6)) * mirror
		m.loft("airframe", f"shingle.belly.{word}", rows, "paint", inside=place(13500.0), smooth=False)
		seal(m, word, place)
		# within: a smooth liner, a band of fine short ribs, and a ring of clips before the holders
		tube("liner", [(14010, 394), (13992, 388), (13960, 385), (13700, 385), (13400, 385), (13000, 385), (12742, 385)], "liner", inward=True)
		tube("liner.back", [(13985, 389), (13700, 387), (13400, 387), (13000, 387), (12742, 387)], "dark")     # seen through the slit ahead of the casing
		tube("liner.end", [(13995, 402), (13995, 372)], "dark", facing=(1, 0, 0), smooth=False)
		tube("collar.end", [(13930, 421), (13930, 384)], "dark", facing=(1, 0, 0), smooth=False)     # no light past the liner
		ribs = 254
		wave = np.where(np.arange(4 * ribs) % 4 < 2, 0.0, 4.0)
		ribbed = np.linspace(0, 2 * np.pi, 4 * ribs, endpoint=False)
		m.loft("airframe", f"liner.rib.{word}", np.array([place(s, 385 + wave * k, ribbed) for s, k in ((12742, 0), (12738, 1), (12600, 1), (12594, 0), (12582, 0), (12576, 1), (12436, 1), (12430, 0))]), "liner", closed=True, inward=True, smooth=False)
		tube("liner.fore", [(12430, 385), (12426, 396), (12330, 396)], "dark", inward=True)
		for i in range(52):
			a = 2 * np.pi * i / 52
			w = 0.36 * 2 * np.pi / 52
			m.tube("airframe", f"liner.clip.{word}", [place(12395, 389, a - w), place(12395, 391, a), place(12395, 389, a + w)], [6, 7, 6], "holder", columns=6, copy=i)
		flames(m, word, side, place)
		for i in range(PETALS):
			a = 2 * np.pi * i / PETALS
			radial = place(RING, 1.0, a) - place(RING, 0.0, a)
			axis = -np.cross(place(RING + 1.0) - place(RING), radial)
			joint = m.joint(f"nozzle_{word}_petal_{i + 1}", place(RING, 424.0, a), None, "rotate", tuple(axis / np.linalg.norm(axis)), "nozzle", [[0, 0], [1, 0.115]])
			petal(m, joint, word, i, place, a)


def seal(m, word, place):
	# Seven or so curved, finely pierced plates in a row that lie on the casing and go under the shovel's edge
	e = A.SHAPE["nozzle"]["seal"]
	outer, inner = (fittings.smooth(np.array(e[k], float), 12 * (len(e[k]) - 1) + 1, closed=False) for k in ("outer", "inner"))
	knots = lambda line, given: [int(np.linalg.norm((line - p) * [1, 8], axis=1).argmin()) for p in np.array(given, float)]
	one, two = knots(outer, e["outer"]), knots(inner, e["inner"])
	for k in range(len(one) - 1):
		t = np.linspace(0, 1, 6)
		high = 3.2 + 2.2 * (k % 2)
		a = np.stack([np.interp(one[k] + (one[k + 1] - one[k]) * t, np.arange(len(outer)), outer[:, j]) for j in (0, 1)], -1)
		b = np.stack([np.interp(two[k] + (two[k + 1] - two[k]) * t, np.arange(len(inner)), inner[:, j]) for j in (0, 1)], -1)
		b = b + (b - a) * 0.3     # on under the shovel
		rows = [(0.0, 0.0)] + [(x, high) for x in np.linspace(0, 1, 7)]
		grid = []
		for x, lift in rows:
			line = a + (b - a) * x
			c = np.radians(line[:, 1])
			full = place(line[:, 0], A.casing(line[:, 0], c) + lift, c)
			foot = place(line[[0, -1], 0], A.casing(line[[0, -1], 0], c[[0, -1]]), c[[0, -1]])
			grid.append(np.concatenate([foot[:1], full, foot[1:]]))
		grid = np.array(grid)
		m.loft("airframe", f"seal.plate.{k}.{word}", grid, "perforated", inside=place(13500.0))
		held = np.zeros(grid.shape[:2])     # its other side, seen up the gap under the shovel's edge, one with it all round
		held[1:-1, 1:-1] = 1.5
		off = place(np.array([13500.0]))[0] - grid
		off[..., 0] = 0
		m.loft("airframe", f"seal.plate.back.{k}.{word}", grid + off / np.linalg.norm(off, axis=-1, keepdims=True) * held[..., None], "dark", inside=place(13500.0), inward=True)
	# the plate that holds their end at the skin's
	c = np.radians([89.6, 97.4])
	turn = np.linspace(c[0], c[1], 7)
	ends = [13347 + 0 * turn, 13347 + 0 * turn, np.where((turn == c[0]) | (turn == c[1]), 13367.0, 13373.0)]
	ends.append(ends[2])
	rows = np.array([[place(s, r, a) for s, a in zip(line, turn)] for line, r in zip(ends, (514.0, 520.5, 520.5, 514.0))])
	m.loft("airframe", f"seal.tab.{word}", rows, "paint", inside=place(13360.0, 500.0, turn[3]), smooth=False)
	# and what shows below it, between the first plate's end and the skin's: the casing itself, carried on forward
	low = np.radians(np.linspace(95.5, 101.5, 5))
	m.loft("airframe", f"seal.casing.{word}", np.array([place(s + 0 * low, A.casing(s, low) + 0.5, low) for s in (13346.0, 13372.0)]), "paint", inside=place(13500.0))
	m.tube("airframe", f"seal.bolt.{word}", [place(13360, 518, c[1] - 0.03), place(13360, 523, c[1] - 0.03)], [7, 6], "steel", columns=10)


def petal(m, joint, word, number, place_, a):
	# An outer flap with its sides folded in, the ribbed petal under it, and the plain one that laps the gap to the next
	place = lambda s, r, turn: place_(s, r, a + turn)
	half = np.pi / PETALS
	middle = place_(14400.0)
	deep_, rim = [], []
	for t in np.linspace(0, 1, 8):
		s, r = 14176 + (14683 - 14176) * t, 441 + (383 - 441) * t + 3 * np.sin(np.pi * t)
		w = np.radians(14.7 + (8.35 - 14.7) * t)
		deep = 5 + 27 * t ** 1.3
		line = [(r - deep, -w * 0.985)] + [(r - (0.8 if abs(k) == 1 else 0), k * w) for k in np.linspace(-1, 1, 7)] + [(r - deep, w * 0.985)]
		rim.append([place(s, q, k) for q, k in line])
		deep_.append([place(s, q - (4 if 0 < i < 8 else 0), k * (1 - 4 / (r * w))) for i, (q, k) in enumerate(line)])
	rim, deep_ = np.array(rim), np.array(deep_)
	m.loft(joint, f"flap.{word}", rim, "flap", inside=middle, copy=number)
	m.loft(joint, f"flap.inside.{word}", deep_, "flap", inside=middle, inward=True, copy=number)
	m.loft(joint, f"flap.end.{word}", np.array([rim[-1], deep_[-1]]), "flap", facing=(1, 0, 0), copy=number, smooth=False)
	for i in (0, -1):
		side = place(14400.0, 400.0, 0.3 * (1 if i else -1)) - place(14400.0, 400.0, 0.0)
		m.loft(joint, f"flap.edge.{word}.{i}", np.array([rim[:, i], deep_[:, i]]), "flap", facing=place(14400.0, 300.0, 0) - place(14400.0, 400.0, 0), copy=number, smooth=False)
	line = [(13940, 383), (13996, 379), (14086, 356), (14152, 328), (14185, 317), (14205, 313.6), (14230, 313), (14262, 315), (14390, 327), (14530, 341), EXIT]
	def plate(turn, w, lift, columns, shape, finish, name, thick):
		# columns: shares of its half width; shape(share, station): how far that column stands toward the axis. The radii are its corners'
		flat = lambda r, k: r * np.cos(w) / np.cos(k)
		face = np.array([[place(s, flat(r + lift, k * w) - shape(i, s), k * w + turn) for i, k in enumerate(columns)] for s, r in line])
		back = np.array([[place(s, flat(r + lift + thick, k * w), k * w + turn) for k in (columns[0], columns[-1])] for s, r in line])
		ring = np.concatenate([face, back[:, ::-1]], 1)
		m.loft(joint, f"{name}.{word}", ring, finish, closed=True, copy=number, smooth=False)
		m.loft(joint, f"{name}.end.{word}", np.array([face[-1], np.array([place(line[-1][0], flat(line[-1][1] + lift + thick, k * w), k * w + turn) for k in np.where(np.asarray(columns) < 0, columns[0], columns[-1])])]), finish, facing=(1, 0, 0), copy=number, smooth=False)     # from the back's own two corners
	grooves = np.unique(np.concatenate([[-1, 1], *[[g - 0.075, g - 0.04, g + 0.04, g + 0.075] for g in (-0.64, -0.32, 0, 0.32, 0.64)]]))
	cut = lambda i, s: -1.8 * float(A.ease(s, 14235.0, 14300.0)) if 0 < i < len(grooves) - 1 and (i - 1) % 4 in (1, 2) else 0.0
	plate(0.0, np.radians(8.3), 6.0, grooves, cut, "petal", "petal", 7.0)
	hems = [-1, -0.98, -0.9, -0.88, 0.88, 0.9, 0.98, 1]
	plate(half, np.radians(7.9), 0.0, hems, lambda i, s: 2.6 if i in (1, 2, 5, 6) else 0.0, "petal", "petal.plain", 5.0)
	# behind the ribbed one's end: a bar, two lugs, the frame between them and a sprung bolt through each
	s, r = EXIT
	deg = np.pi / 180
	arm = lambda points, radius, columns=6, finish="linkage", name="link": m.tube(joint, f"{name}.{word}", [place(x, q, k * deg) for x, q, k in points], radius, finish, columns=columns, copy=number)
	chord = lambda k, high: (r + 9) * np.cos(8.3 * deg) / np.cos(k * deg) + high
	arm([(s - 1, chord(-8.8, 0), -8.8), (s - 1, chord(8.8, 0), 8.8)], 4.5)
	for k in (-4.5, 4.5):
		m.box(joint, f"link.lug.{word}", place(s - 12, chord(k, 12), k * deg), (9, 2.6, 10), "linkage", axes=np.array([place(s + 1, r, k * deg) - place(s, r, k * deg), (place(s, r, k * deg + 1e-3) - place(s, r, k * deg)) / (r * 1e-3), place(s, r + 1, k * deg) - place(s, r, k * deg)]), bevel=1, copy=number)
		arm([(s - 10, chord(k, 9), k * 0.9), (s - 10, chord(k, 9), k * 1.18), (s - 10, chord(k, 9), k * 1.5)], [3.2, 4.8, 3.6], 8, name="link.bolt")
	arm([(s - 9, chord(-3.4, 3), -3.4), (s - 9, chord(-3.4, 15), -3.4), (s - 9, chord(3.4, 15), 3.4), (s - 9, chord(3.4, 3), 3.4)], 2.6, name="link.frame")
	# behind the plain one's end: a triangle of rods to a ball joint, and the strut that runs forward from it
	ball = (s - 14, r + 17, 15.0)
	for k in (10.6, 19.4):
		arm([(s - 6, r + 4, k), ball], 3.0, name="link.stay")
	arm([(s - 24, r + 17, 15.0), (s - 20, r + 17, 15.0), ball, (s - 8, r + 17, 15.0), (s - 4, r + 17, 15.0)], [3, 6.5, 8, 6.5, 3], 10, name="link.ball")
	arm([ball, (14430, 392, 15.0), (14200, 414, 15.0)], [4, 6, 6], name="link.strut")
	for k in (-10.5, 10.5):
		arm([(s - 30, chord(k * 0.6, 8), k * 0.72), (14420, 391, k), (14196, 416, k)], [4, 6, 6], name="link.rod")


def flames(m, word, side, place):
	# Far ahead of the throat the afterburner's holders: fifteen dished plates in a ring, a pierced boss in each, an arm
	# between every two running in to the exhaust cone, and the turbine's last vanes in the dark behind
	COUNT = 15
	turn = np.linspace(0, 2 * np.pi, 60, endpoint=False)
	wall = np.array([place(s, r, turn) for s, r in ((12430, 396), (12330, 396), (12000, 392))])
	# the casing round them and its end, sooted: what the engine lights with the reheat
	m.loft("airframe", f"casing.{word}", wall, "burner", closed=True, inward=True)
	m.cap("airframe", f"casing.end.{word}", wall[-1], "burner", place(11900.0))
	round_ = np.linspace(0, np.pi / 2, 10)
	rows = [(12000, 151), (12146, 149)] + [(12146 + 92 * np.sin(v), max(149 * np.cos(v) ** 0.8, 0.5)) for v in round_[1:]]
	m.loft("airframe", f"cone.{word}", np.array([place(s, r, turn) for s, r in rows]), "holder", closed=True)
	rim = np.array([place(s, r, turn) for s, r in ((12183, 372), (12206, 372), (12206, 366))])
	m.loft("airframe", f"gutter.rim.{word}", rim, "holder", inside=place(12100.0), closed=False)
	deg = np.pi / 180
	oval = np.linspace(0, 2 * np.pi, 20, endpoint=False)
	blunt = lambda x: np.sign(x) * np.abs(x) ** 0.55
	for i in range(COUNT):
		a, b = 2 * np.pi * i / COUNT, 2 * np.pi * (i + 0.5) / COUNT
		behind = place(12100.0, 340.0, b)
		# the dish: its rim's outline, its floor's, the dark hollow in it and the boss
		def outline(scale, s, bow=0.0):
			points = []
			for r, k in ((368, -11.2), (369, 0), (368, 11.2), (315, 8.4), (315, 0), (315, -8.4)):
				q, w = 341 + (r - 341) * scale[0], k * scale[1]
				points.append(place(s, q, b + w * deg))
			return np.array(points)
		levels = [outline((1.0, 1.0), 12196), outline((1.0, 1.0), 12208), outline((0.93, 0.965), 12208), outline((0.60, 0.80), 12184)]
		m.loft("airframe", f"gutter.{word}", np.array(levels), "holder", closed=True, inside=behind, copy=i, smooth=False)
		m.cap("airframe", f"gutter.floor.{word}", levels[-1], "holder", behind, copy=i)
		slot = lambda wide, high, s: np.array([place(s, 340 + high * blunt(np.cos(v)), b + wide * blunt(np.sin(v)) / 340) for v in oval])
		m.cap("airframe", f"slot.{word}", slot(33, 13.5, 12186), "dark", behind, copy=i)
		m.loft("airframe", f"slot.boss.{word}", np.array([slot(22, 8.5, 12186), slot(22, 8.5, 12194), slot(19, 6.5, 12199), slot(12, 3, 12201), slot(1, 0.3, 12201.5)]), "holder", closed=True, copy=i)
		# the arm, straight up for the first, small and dark at its foot, and the peak that joins it to the ring
		rows = [[place(12186 + deep, np.hypot(r, w * x), a + np.arctan2(w * x, r)) for x, deep in ((-1, -40), (-1, 0), (1, 0), (1, -40))] for r, w in ((172, 13.5), (398, 13.5))]     # and on past the ring to the casing, which holds it all
		m.loft("airframe", f"arm.{word}", np.array(rows), "holder", inside=place(12100.0, 240.0, a), copy=i, smooth=False)
		m.cap("airframe", f"arm.end.{word}", np.array(rows[0]), "dark", rows[-1][0], copy=i)
		rows = [[place(12178 + deep, np.hypot(r, 10 * x), a + np.arctan2(10 * x, r)) for x, deep in ((-1, -30), (-1, 0), (1, 0), (1, -30))] for r in (156, 172)]
		m.loft("airframe", f"arm.foot.{word}", np.array(rows), "dark", inside=place(12100.0, 164.0, a), copy=i, smooth=False)
		m.cap("airframe", f"arm.root.{word}", np.array([place(12192, 314, a - 0.075), place(12192, 371, a), place(12192, 314, a + 0.075)]), "holder", place(12100.0, 340.0, a), copy=i)
		for k in (-1, 0, 1):     # the vanes, three between every two arms
			w = b + k * 0.105
			rows = [[place(12120, r, w - 0.03), place(12085, r, w - 0.012), place(12030, r, w + 0.022)] for r in (215, 395)]
			m.loft("airframe", f"vane.{word}", np.array(rows), "vane", facing=place(12120, 270, w + 0.6) - place(12120, 270, w) + np.array([300.0, 0, 0]), copy=3 * i + k + 1, smooth=False)


# The deck either side of the housing: its edge (four photos from above, two from behind), its rear edge, how deep its
# side walls hang, and the straight flanks that run from them down to one line in the middle (the two from behind crossed)
PLATE = A.curved([[13340, 392, -122], [13446, 374, -127], [13668, 334, -154], [13881, 289, -184], [14034, 259, -207], [14354, 209, -254], [14609, 168, -292]])
SLANT = lambda y: 14650.0 - 0.25 * np.abs(y)
WALL = A.curved([[13340, 16], [14030, 40], [14230, 54], [14609, 70]])
APEX = -574.0
KEEL = A.curved([[13250, -385], [13700, -330], [14200, -305], [14622, -314]])     # the housing's floor between the engines


def housing(s):
	# The chute's housing below the spine's foot: half a ring from the foot down to the middle of its floor
	foot = A.spine(np.asarray(s, float))[:, -1]
	f = np.asarray(KEEL(s), float).reshape(len(foot))
	y, z = foot[:, 1], foot[:, 2]
	line = [(y, z)] + [(y - 14 + 14 * np.cos(a), f + 14 - 14 * np.sin(a)) for a in np.linspace(0, np.pi / 2, 5)] + [(y * 0, f)]
	return np.stack([np.stack([s, u, v], -1) for u, v in line], 1)


def tail(m):
	# The chute's housing between the engines, the plate it carries over them, its rear face, the chute's door and the round aerial above it
	# the deck leaves the skin's end with the skin's own section there and lies flat by its rear
	s = np.concatenate([steps(A.END - 6, 14480.0, 80), [14540.0, 14580.0, 14608.0]])
	edge = PLATE(s)
	skin = A.aft(np.array([A.END]))[0]
	skin = skin[(skin[:, 1] > 60) & (skin[:, 2] > -400)]
	skin = skin[np.argsort(skin[:, 1])]
	rows = []
	for k, (y, z) in zip(s, edge):
		across = np.concatenate([[0.0], np.linspace(70.0, y - 12, 12)])
		rise = (np.interp(across, skin[:, 1], skin[:, 2]) - np.interp(y, skin[:, 1], skin[:, 2])) * (1 - A.ease(k, A.END, 14250.0))
		line = np.vstack([np.column_stack([across, z + rise + 3 * A.ease(k, A.END, 13500.0)]), [y, z]])
		rows.append(np.column_stack([np.where(line[:, 0] < 96, 14620.0, SLANT(line[:, 0])) if k == s[-1] else np.full(len(line), k), line]))
	rows = np.array(rows)
	m.pair("airframe", "housing.deck", rows, "paint", facing=(0, 0, 1))
	under = rows[s >= 14380]
	drop = np.minimum(np.linspace(1, 0, len(under))[:, None], np.linspace(1, 0, rows.shape[1])[None]) ** 0.3 * 1.5
	m.pair("airframe", "housing.deck.under", under - drop[..., None] * [0, 0, 1], "paint", facing=(0, 0, -1))     # its other side, seen from below at its rear, one with it along its edges
	flanks(m, s, edge)
	half = np.vstack([A.spine(np.array([14622.0]))[0], housing(np.array([14622.0]))[0][1:]])
	ring = np.vstack([half, half[-2:0:-1] * PORT])
	lean = np.stack([np.interp(ring[:, 2], [-500, -290, -140, 8, 60], [-8, -4, 0, 16, 0]), ring[:, 1] * 0, ring[:, 2] * 0], -1)
	m.loft("airframe", "housing.rim", np.array([ring, ring + lean + [4, 0, 0]]), "paint", closed=True)
	at = half[np.argsort(half[:, 2], kind="stable")]
	lean_ = np.interp(at[:, 2], [-500, -290, -140, 8, 60], [-8, -4, 0, 16, 0])
	wide = np.maximum(np.abs(at[:, 1]), 0.3)
	crown = at[:, 2] > 10     # nearly level across its top, where the middle may lie under points further out
	wide[crown] = np.maximum.accumulate(wide[crown][::-1])[::-1]
	m.loft("airframe", "housing.rear", np.array([[[14626 + s, -y, z], [14626 + s, y, z]] for s, y, z in zip(lean_, wide, at[:, 2])]), "panel", facing=(1, 0, 0), smooth=False)
	# a folded rubber strap on each edge, hanging to the nozzle's ring (mod45166135's original, cast at the ring's station)
	loop = np.array([[246, -214], [264, -207], [288, -198], [287, -206], [281, -236], [282, -262], [276, -272], [252, -271], [249, -262], [256, -240]], float)
	m.pair("airframe", "housing.strap", np.array([np.column_stack([np.full(10, s), loop + (loop.mean(0) - loop) * k]) for s, k in ((14054, 0.12), (14057, 0), (14103, 0), (14106, 0.12))]), "rubber", closed=True, inside=(14080, 266, -238), smooth=False)
	for side, word in SIDES:
		for s in (14054, 14106):
			m.cap("airframe", f"housing.strap.end.{word}.{s}", np.column_stack([np.full(10, s), loop + (loop.mean(0) - loop) * 0.12]) * [1, side, 1], "rubber", (14080, side * 266, -238))
	# behind the skin's open end, the frame the engines pass through
	rings = A.aft(np.linspace(12950.0, A.END, 60))     # the skin's section where the frame stands: its columns lean aft
	last = A.both(np.array([[[13290.0] + [np.interp(13290.0, rings[:, k, 0], rings[:, k, j]) for j in (1, 2)] for k in range(rings.shape[1])]]))[0]
	outline = last[:, 1:]
	for side, word in SIDES:
		half = outline[outline[:, 0] * side >= -1e-6]
		half = half[np.argsort(np.arctan2(np.abs(half[:, 0]), half[:, 1] - A.engine(1)(13290.0)[2]))]     # without the sign: arctan2 of -0 turns the other way round
		centre = A.engine(side)(13290.0)[1:]
		shape = np.vstack([half, [[-side * 20, half[-1, 1]], [-side * 20, half[0, 1]]]])     # the two meet at the middle
		fine, reached = np.linspace(0, 2 * np.pi, 577), []
		for a in fine:
			way = np.array([np.cos(a), np.sin(a)])
			p, q = shape, np.roll(shape, -1, 0)
			e = q - p
			cross = way[0] * e[:, 1] - way[1] * e[:, 0]
			with np.errstate(divide="ignore", invalid="ignore"):
				t = ((p - centre)[:, 0] * e[:, 1] - (p - centre)[:, 1] * e[:, 0]) / cross
				u = ((p - centre)[:, 0] * way[1] - (p - centre)[:, 1] * way[0]) / cross
			reach = max(t[(t > 0) & (u >= -1e-6) & (u <= 1 + 1e-6)].min(initial=1e9), 0)
			reached.append(445.0 if reach > 1e8 else max(reach - 8, 445.0))     # just inside the skin
		wall = []
		for k in range(0, 577, 6):     # each as far as the least round it, so that no straight edge crosses a hollow in the skin
			way = np.array([np.cos(fine[k]), np.sin(fine[k])])
			wall.append([[13290, *(centre + way * 440)], [13290, *(centre + way * min(reached[i % 576] for i in range(k - 7, k + 8)))]])
		m.loft("airframe", f"bulkhead.{word}", np.array(wall), "dark", facing=(1, 0, 0), smooth=False)
		if side > 0:     # a strip behind the two where they would meet, as each stops short of the middle by more the further it is from its engine's level
			loop = np.vstack([outline, outline[:1]])
			lines = []
			for y in np.linspace(-44, 44, 9):
				a, b = loop[:-1], loop[1:]
				on = (a[:, 0] - y) * (b[:, 0] - y) <= 0
				share = np.divide(y - a[on, 0], b[on, 0] - a[on, 0], out=np.zeros(on.sum()), where=np.abs(b[on, 0] - a[on, 0]) > 1e-9)
				z = a[on, 1] + (b[on, 1] - a[on, 1]) * share
				lines.append([[13289, y, z.min() + 8], [13289, y, z.max() - 8]])
			m.loft("airframe", "bulkhead.middle", np.array(lines), "dark", facing=(1, 0, 0), smooth=False)
			lines = np.array(lines)
			m.loft("airframe", "bulkhead.middle.fore", lines - np.array([2, 0, 0]) * np.minimum(np.abs(lines[..., 2:] - lines[..., 2].min()) / 10, 1), "dark", facing=(-1, 0, 0), smooth=False)     # its other side, seen up the hook's groove
		# the skin's inside, from the frame aft
		skin = A.aft(np.linspace(12800.0, A.END, 20), side)     # its rings lean aft of the stations they are asked at
		turned = np.cross(np.gradient(skin, axis=0), np.gradient(skin, axis=1))
		turned /= np.maximum(np.linalg.norm(turned, axis=2, keepdims=True), 1e-9)
		turned *= np.sign(((A.engine(1)(13260.0) - skin) * turned).sum((1, 2))).reshape(-1, 1, 1)
		m.loft("airframe", f"lining.end.{word}", (skin + turned * 4) * [1, side, 1], "dark", inside=A.engine(side)(13260.0), inward=True)
		m.loft("airframe", f"lining.start.{word}", np.array([skin[0] + turned[0] * 3, skin[0] + turned[0] * 30]) * [1, side, 1], lambda i, j: "dark" if skin[0, j : j + 2, 1].min() > 40 else None, facing=(1, 0, 0), smooth=False)     # open where the hook's groove runs through
		m.loft("airframe", f"lining.edge.{word}", np.array([skin[-1], skin[-1] + turned[-1] * 4]) * [1, side, 1], "paint", facing=(1, 0, 0), smooth=False)
	beak(m)
	# the small outlet beside the spine's foot, a ramp that ends in a dark mouth: its section from mod45166135, its place along
	# the body from dvids7636971 and flickr40028715581, its height and profile from flickr48390065017
	stations = np.array([12840, 12880, 12915, 12950, 12990, 13037.0])
	under = A.aft(stations)[:, :A.FOLD]
	rows = []
	for ring, high in zip(under, (0.0, 11.0, 20.0, 26.5, 31.0, 34.0)):
		on = lambda y: float(np.interp(y, ring[:, 1], ring[:, 2]))
		lean = 13.0 * high / 34
		rows.append([(y, on(y) + up) for y, up in ((237.0, -5.0), (237 + lean * 0.75, high - 4 if high else 0.0), (237 + lean + 4 * high / 34, high), (377 - lean - 4 * high / 34, high), (377 - lean * 0.75, high - 4 if high else 0.0), (377.0, -5.0))])
	rows = np.array([[[s, y, z] for y, z in row] for s, row in zip(stations, rows)])
	m.pair("airframe", "outlet", rows, "paint", inside=(12990, 305, -90), smooth=False)
	inner = rows[-1] + np.array([[0, 4, 0], [0, 4, -1], [0, 2, -4], [0, -2, -4], [0, -4, -1], [0, -4, 0]])
	m.pair("airframe", "outlet.lip", np.array([rows[-1], inner]), "paint", facing=(1, 0, 0), smooth=False)
	back = inner - [80, 0, 0] - np.array([[0, 0, 0], [0, 0, 6], [0, 0, 6], [0, 0, 6], [0, 0, 6], [0, 0, 0]])
	m.pair("airframe", "outlet.inside", np.array([inner, back]), "dark", inside=(13000, 305, -60), inward=True, smooth=False)
	for side, word in SIDES:
		m.cap("airframe", f"outlet.back.{word}", back * [1, side, 1], "dark", (12900, side * 305, -60))
	a = np.linspace(0, 1, 9)
	dome = np.linspace(0, np.pi / 2 - 0.03, 8)
	m.tube("airframe", "aerial.tail", [[14600, 0, -40], [14700, 0, -37]] + [[14935 + 55 * np.sin(v), 0, -32] for v in dome], [55, 55] + [55 * np.cos(v) for v in dome], "aerial", columns=28, ends=False)
	# its rear face
	back = lambda z: 14622 + 5.0 + np.interp(z, [-500, -290, -140, 8, 60], [-8, -4, 0, 16, 0])
	for y in (-52, -34, 0, 34, 52):
		m.tube("airframe", f"housing.panel.rivet.{y}", [(back(-92) - 1, y, -92), (back(-92) + 2, y, -92)], [4, 3], "steel", columns=8)
	# the cap: a round dish, square shouldered above, and the long cone that covers the riser over it
	door = m.joint("parachute_door", (14606, 0, -522), None, "rotate", (0, 1, 0), "parachute", [[0, 0], [0.12, 1.69], [1, 1.69]])     # fastairZJ805: nearly level
	half = np.array([[0, -266], [60, -266], [76, -272], [84, -288], [98, -310], [116, -342], [126, -376], [127, -402], [122, -430], [108, -462], [86, -489], [58, -508], [28, -517], [0, -519]], float)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(half, axis=0), axis=1))])
	line = np.column_stack([np.interp(np.linspace(0, step[-1], 33), step, half[:, i]) for i in (0, 1)])
	dish = np.concatenate([line, line[-2:0:-1] * [-1, 1]])
	middle = np.array([0, -396.0])
	rings = []
	for k, deep in ((0.985, -22), (1.0, -12), (1.0, 14), (0.985, 26), (0.95, 37), (0.89, 45), (0.8, 50), (0.5, 55), (0.02, 57)):
		q = middle + (dish - middle) * k
		rings.append(np.column_stack([14622 + deep + np.interp(q[:, 1], [-519, -396, -266], [-8, 0, 4]), q]))
	m.loft(door, "parachute_door", np.array(rings), "door", closed=True)
	m.cap(door, "parachute_door.back", rings[0], "dark", (14640, 0, -396))
	face = lambda z: 14622 + 56 + np.interp(z, [-519, -396, -266], [-8, 0, 4])
	rows = []
	egg = lambda z: 63 * np.sqrt(max(1 - (abs(z + 266) / 163) ** 2.2, 0.002))
	for z, wide, deep in ((-103, egg(-103), 0), (-105, egg(-105), 9), (-110, egg(-110), 20), (-120, egg(-120), 34), (-140, egg(-140), 52), (-170, egg(-170), 68), (-205, egg(-205), 80), (-240, egg(-240), 86), (-266, 63, 88), (-300, 60.5, 82), (-325, 54, 72), (-345, 46, 65), (-360, 37, 60.5), (-372, 25, 57), (-379, 13, 55), (-382, 4, 54)):
		low = back(z) - 6 if z > -262 else face(z) - 10
		high = 14626 + deep
		v = np.linspace(0, np.pi, 17)
		rows.append([[low + (max(high, low + 1) - low) * np.sin(x) ** 0.8, wide * np.cos(x), z] for x in v])
	m.loft(door, "parachute_door.cone", np.array(rows), "door", inside=(14600, 0, -240))
	m.tube(door, "parachute_door.seam", [(14626 + 88 * np.sin(x) ** 0.8 + 1.0, 63.5 * np.cos(x), -266) for x in np.linspace(0.25, np.pi - 0.25, 17)], 1.6, "gap", columns=5)
	surface = lambda y, z: np.array([14626 + np.interp(z, [-170, -140], [68, 52]) * np.sin(np.arccos(np.clip(y / egg(z), -1, 1))) ** 0.8, y, z])
	for k, (y, z, r) in enumerate(((0, -148, 4.6), (-13.5, -166, 4.6), (13.5, -166, 4.6), (26, -132, 2.6))):
		p = surface(y, z)
		m.tube(door, f"parachute_door.hole.{k}", [p - [4, 0, 0], p + [1.4, 0, 0]], [r, r], "dark", columns=12)
	for k, (y, z) in enumerate(((56, -281), (67, -372), (73, -411), (57, -448))):
		for side in (1, -1):
			on = face(z) - (1.2 if y < 70 else 2.4)
			m.tube(door, f"parachute_door.washer.{k}.{side}", [(on - 7, side * y, z), (on + 0.6, side * y, z)], [6.6, 6.6], "gap", columns=12)
			m.tube(door, f"parachute_door.screw.{k}.{side}", [(on - 7, side * y, z), (on + 1.6, side * y, z), (on + 2.2, side * y, z)], [4.8, 4.8, 3.6], "steel", columns=8)
	# its latch in the pocket under it: three lugs on a bolt, the middle one's turnbuckle and the shackle at the flanks' foot
	pocket = np.array([(54, -498), (43, -513), (24, -538), (-24, -538), (-43, -513), (-54, -498)], float)
	m.cap("airframe", "chute.pocket", np.column_stack([np.full(6, 14626.0), pocket]), "paint", (14500, 0, -520))
	m.tube("airframe", "chute.latch.bolt", [(14641, y, -513) for y in (-38, -36, 36, 38)], [2.5, 4, 4, 2.5], "steel", columns=10)
	for y in (-23, 23):
		m.box("airframe", f"chute.latch.lug.{y}", (14637, y, -519), (12, 3.2, 15), "metal", bevel=1.5)
		m.tube("airframe", f"chute.latch.nut.{y}", [(14641, y + np.sign(y) * k, -513) for k in (4, 10)], [7, 7], "steel", columns=6)
	m.box("airframe", "chute.latch.bar", (14642, 0, -522), (8, 4, 20), "bare", bevel=1.5)
	m.tube("airframe", "chute.latch.pin", [(14645, 0, -538), (14645, 0, -560)], [6, 6], "steel", columns=8)
	ring = [(14646, 6.5 * np.cos(a), -585 + 8.5 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 13)]
	m.tube("airframe", "chute.shackle", [(14646, 0, -558), (14646, 0, -578)], [2, 2], "bare", columns=6)
	m.tube("airframe", "chute.shackle.ring", ring, 1.8, "bare", columns=5)
	valley(m)



# The free edge of the wing root fairing's end, from its top beside the skin's end round the tip to where it meets the
# belly (three photos, to 5 mm), and which columns of the skin's last ring run to which of its points
# They read a few millimetres inside the casing it lies on, and the build stands them clear of it
BEAK = np.array([[13357, 1008, -690], [13416, 1004, -712], [13488, 1000, -740], [13555, 994, -770], [13605, 979, -803], [13628, 966, -830], [13642, 956, -860], [13655, 943, -892], [13656, 928, -921], [13651, 912, -951], [13638, 895, -981], [13615, 883, -996], [13585, 865, -1019], [13556, 857, -1038], [13524, 845, -1062]], float)     # its last stretch where mod45166135 and dvids7636974 cross; it runs on forward along the belly to 13320, as a painted joint
BEAK_AT = [[41, 0], [42, 1], [43, 2], [44, 3], [47, 4.3], [51, 5.8], [55, 6.7], [80, 8], [85, 9], [101, 10.6], [102, 11.6], [103, 14]]
TROUGH_TAIL = [[13470, 1086, 0], [13498, 1064, 0], [13513, 1043, 0]]     # the outer lip of the missile trough past the skin's end, to where it meets the inner one (both sides of commons37c4f91293)
ABREAST = 0.37     # how far along the shovel's fold stands abreast of the trough's tip
EDGE = 841.0     # where the plates that close the belly down to the casing begin, beside it


def beak(m):
	# The wing root fairing's end, running on past the skin's as a shovel round the nozzle: hollow above, flat below and turned up at its lip.
	# Below its fold it narrows first between the fold and the missile trough's lip (`beak.funnel`), and spreads to its edge behind the trough's tip
	skin = A.aft(np.array([A.END]))[0]
	middle = A.engine(1)
	length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(BEAK, axis=0), axis=1))])
	off = BEAK - middle(BEAK[:, 0])
	clock, reach = np.arctan2(off[:, 1], off[:, 2]), np.linalg.norm(off[:, 1:], axis=1)
	free = BEAK.copy()
	free[:, 1:] = middle(BEAK[:, 0])[:, 1:] + off[:, 1:] / reach[:, None] * np.maximum(reach, A.casing(BEAK[:, 0], clock) + 9.0)[:, None]
	line = fittings.smooth(free, 600, closed=False)
	def edged(at):     # the free edge at these of its points
		return np.stack([np.interp(np.interp(at, np.arange(len(BEAK)), length), np.linspace(0, length[-1], 600), line[:, k]) for k in range(3)], -1)
	def along(points, count):     # so many places on a line, evenly spaced
		far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
		return np.stack([np.interp(np.linspace(0, far[-1], count), far, points[:, k]) for k in range(3)], -1)
	steps = np.concatenate([np.linspace(0, ABREAST, 17), [0.45, 0.54, 0.63, 0.71, 0.78, 0.84, 0.89, 0.93, 0.96, 0.985, 1]])
	turns = 1 - (1 - steps ** 3) ** (1 / 3)
	# its side, down to the fold
	columns = np.arange(41, 81)
	last, edge = skin[columns], edged(A.curved(BEAK_AT)(columns))
	away = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(last, axis=0), axis=1))])
	near = 1 - A.ease(away[-1] - away, 10.0, 210.0)     # how far a column follows the fold's own line
	last[0] += (last[1] - last[0]) * np.clip((edge[0, 2] - last[0, 2]) / (last[1, 2] - last[0, 2]), 0, 1)     # it leaves the skin's end where its free edge begins, not at the corner above
	side = []
	for t, turn in zip(steps, turns):
		q = last + (edge - last) * t
		q[:, 1] += near * float(A.curved([[0, 0], [0.33, -17], [0.62, -26], [0.83, -20], [0.95, -12], [1, 0]])(t)) * np.clip((last[:, 1] - edge[:, 1]) / 300, 0, 1)
		q[:, 2] += (turn - t) * near * (edge[-1, 2] - last[-1, 2])
		side.append(q)
	side = np.array(side)
	fold = side[:, -1]
	# the underside's height by where a place stands, the trough aside, carried on aft
	rings = A.aft(np.linspace(13180.0, A.END, 9))
	around = np.concatenate([rings[:, 81:86].reshape(-1, 3), rings[:, 101:104].reshape(-1, 3)])
	def powers(p):
		s, y = (p[..., 0] - 13450) / 100, (p[..., 1] - 1050) / 100
		return np.stack([np.ones_like(s), s, y, s * s, s * y, y * y], -1)
	fitted = np.linalg.lstsq(powers(around), around[:, 2], rcond=None)[0]
	level = lambda p: powers(p) @ fitted
	# the trough's lips past the skin's end, and its last stretch between them
	lip = along(fittings.smooth(np.array([skin[85], *TROUGH_TAIL, skin[101]]), 200, closed=False), 17)
	stood = [skin[k, 2] - level(skin[k]) for k in (85, 101)]
	lip[1:-1, 2] = (level(lip) + np.linspace(*stood, 17))[1:-1]
	tail = skin[85:102]
	hollow = np.array([tail + (lip - tail) * [u, u, u ** 1.6] for u in np.linspace(0, 1, 7)])
	# from the fold across to the lip
	share = np.linspace(0, 1, 11)
	drawn = lambda at: np.stack([np.interp(at, np.arange(len(skin)), skin[:, k]) for k in range(3)], -1)
	first = drawn(80 + 5 * share)
	rounded = first[:, 2] - level(first)
	rounded = rounded - (rounded[0] + (rounded[-1] - rounded[0]) * share)     # the fold's own rounding
	funnel = []
	for k in range(17):
		q = fold[k] + (lip[k] - fold[k]) * share[:, None]
		bend = first - (first[0] + (first[-1] - first[0]) * share[:, None])
		q[:, :2] += bend[:, :2] * (1 - k / 16)
		ends = [p[2] - level(p) for p in (fold[k], lip[k])]
		q[:, 2] = level(q) + ends[0] + (ends[1] - ends[0]) * share + rounded
		funnel.append(q)
	funnel[0] = first
	funnel = np.array(funnel)
	# and on from abreast of the trough's tip to the edge
	front = np.concatenate([funnel[-1], drawn(np.linspace(101, 103, 13)[1:])])
	rest = edged(A.curved([[0, 8], [10, 10.6], [16, 11.6], [22, 14]])(np.arange(23)))
	left, held = front[:, 2] - level(front), np.clip(1 - np.arange(23) / 12, 0, 1) ** 2
	spread = []
	for k in range(16, len(steps)):
		t, turn = (steps[k] - ABREAST) / (1 - ABREAST), (turns[k] - turns[16]) / (1 - turns[16])
		q = front + (rest - front) * t
		q[:, 2] = level(q) + left * (1 - turn) + (rest[:, 2] - level(rest)) * turn
		spread.append(q + held[:, None] * (fold[k] - q[0]))
	spread = np.array(spread)
	within = np.array([13480.0, 1010.0, -930.0])
	for name, rows in (("beak", side), ("beak.funnel", funnel), ("beak.spread", spread), ("beak.trough", hollow)):
		m.pair("airframe", name, rows, "paint", inside=within)
	def behind(rows, depth):     # the sheet's other side: along its own normals, and nearer where its rows close up on each other
		one, two = np.diff(rows, axis=0), np.diff(rows, axis=1)
		n = np.cross((one[:, 1:] + one[:, :-1]) / 2, (two[1:] + two[:-1]) / 2)
		n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
		way = np.zeros_like(rows)
		for i, j in ((0, 0), (0, 1), (1, 0), (1, 1)):
			way[i:len(rows) - 1 + i, j:rows.shape[1] - 1 + j] += n
		way *= np.sign((way * (within - rows)).sum())     # one side for the whole sheet
		way /= np.maximum(np.linalg.norm(way, axis=-1, keepdims=True), 1e-9)
		room = np.linalg.norm(one, axis=-1).sum(0) * 0.05
		return rows + way * (np.minimum(depth, room) * np.minimum((1 - np.linspace(0, 1, len(rows))) * 9, 1)[:, None])[..., None]
	for name, rows, open_ in (("side", side, lambda i, j: i < 16 and j > 33), ("spread", spread, lambda i, j: False)):     # seen past its end, one with it along its edge; none where the trough's own steps fold over it
		m.pair("airframe", f"beak.back.{name}", behind(rows, 1.5), lambda i, j: None if open_(i, j) else "dark", inside=within, inward=True)
	# its lip, turned in to the pierced plates it lies on
	edge = np.concatenate([edge, rest[1:]])
	off = edge - middle(edge[:, 0])
	turned = edge - off / np.linalg.norm(off, axis=1, keepdims=True) * 10 - [3, 0, 0]
	for side_, word in SIDES:
		m.loft("airframe", f"beak.lip.{word}", np.array([edge, turned]) * [1, side_, 1], "paint", facing=np.array([1.0, -side_ * 0.2, 0]))


def flanks(m, s, edge):
	# The housing's side walls under the deck's edge, the flanks below them, and what closes them behind
	deep = WALL(s)
	rows = np.array([[[SLANT(y) if k == s[-1] else k, y - 1.5 * v, z - h * v] for v in (0, 0.5, 1)] for k, (y, z), h in zip(s, edge, deep)])
	m.pair("airframe", "housing.wall", rows, "paint", inside=(14000, 0, -250), smooth=False)
	m.pair("airframe", "housing.wall.back", rows - np.array([[0, 0, 0], [0, 1.5, 0], [0, 0, 0]]), "dark", inside=(14000, 0, -250), inward=True, smooth=False)     # its other side, seen up past the flanks
	share = np.linspace(0, 1, 9)
	def flank(k, last=False, sunk=0.0):
		(y, z), h = PLATE(k), float(WALL(k))
		y, z = y - 1.5, z - h
		p = np.column_stack([y * (1 - share), z + (APEX - z) * share])
		n = np.array([z - APEX, -y]) / np.hypot(z - APEX, y)
		p = p - n * sunk
		p[:, 0] = np.maximum(p[:, 0], 0)
		return np.column_stack([SLANT(p[:, 0]) if last else np.full(9, k), p]), n
	aft = [14290.0, 14350.0, 14420.0, 14490.0, 14560.0]
	rows = np.array([flank(k)[0] for k in aft] + [flank(14608.0, True)[0]])
	m.pair("airframe", "housing.flank", rows, "burnt", inside=(14450, 0, -300))
	m.pair("airframe", "housing.flank.edge", np.array([rows[-1], flank(14608.0, True, 4.0)[0]]), "bare", facing=(1, 0, 0), smooth=False)
	m.pair("airframe", "housing.flank.back", np.array([flank(14608.0, True, 4.0)[0]] + [flank(k, sunk=4.0)[0] for k in aft[::-1]]), "burnt", inside=(14450, 0, -300), inward=True)     # its inside, seen over the V's edge below the chute's door
	m.pair("airframe", "housing.flank.fore", np.array([flank(k, sunk=12.0)[0] for k in (13940.0, 14040.0, 14140.0, 14240.0, 14330.0)]), "dark", inside=(14100, 0, -300))
	m.pair("airframe", "housing.flank.fore.back", np.array([flank(k, sunk=d)[0] for k, d in ((13940.0, 12.0), (14040.0, 13.5), (14140.0, 13.5), (14240.0, 13.5), (14330.0, 12.0))]), "dark", inside=(14100, 0, -300), inward=True)     # its inside, seen between the flaps
	for side, word in SIDES:
		def bolt(name, k, t, r=3.4, finish="steel", high=2.4):
			# one on the flank, t of the way down it
			p, n = flank(k)
			q = np.array([k, np.interp(t, share, p[:, 1]), np.interp(t, share, p[:, 2])])
			m.tube("airframe", f"housing.bolt.{name}.{word}", [(q + np.array([0, *n]) * v) * [1, side, 1] for v in (-1.0, high * 0.7, high)], [r, r, r * 0.65], finish, columns=6)
		for i, k in enumerate(np.linspace(14304, 14622, 13)):     # two rows close along the foot, one under the walls, and one along the front edge
			bolt(f"foot.{i}", min(float(k), 14600.0) if k < 14600 else 14600.0 + (i - 11) * 8, 0.915)
		for i, k in enumerate(np.arange(14312, 14600, 36.0)):
			bolt(f"wall.{i}", float(k), 0.05)
		for i, t in enumerate(np.linspace(0.16, 0.8, 7)):
			bolt(f"front.{i}", 14300.0, float(t))
		for i, (k, t) in enumerate(((14530.0, 0.2), (14470.0, 0.36), (14405.0, 0.52))):
			for j, (a, b) in enumerate(((-9, -0.034), (9, -0.034), (-9, 0.034), (9, 0.034))):
				bolt(f"patch.{i}.{j}", k + a, t + b, 4.2, "gap", 1.8)
		out = np.array([0.1, side * 1.0, 0])
		for i, k in enumerate(np.concatenate([np.arange(14070, 14590, 47.0), [14594.0]])):     # the walls'
			(y, z), h = PLATE(k), float(WALL(k))
			for j, down in enumerate((0.88,) if i % 4 else (0.88, 0.45)):
				p = np.array([k, side * (y - 1.5 * down), z - h * down])
				m.tube("airframe", f"housing.wall.bolt.{word}.{i}.{j}", [p - out, p + out * 1.6, p + out * 2.3], [3.6, 3.6, 2.4], "steel", columns=6)
		for i, y in enumerate((104, 118, 134, 150)):
			z = float(PLATE(14590.0)[1]) + 3
			m.tube("airframe", f"housing.deck.bolt.{word}.{i}", [(SLANT(y) - 14, side * y, z - 2), (SLANT(y) - 14, side * y, z + 2.2)], [4, 3], "steel", columns=6)
	# the end plate either side of the chute's door, its inner edge round the door's
	y, z, h = float(PLATE(14608.0)[0]) - 0.5, float(PLATE(14608.0)[1]), float(WALL(14608.0))
	outer = np.array([(y, z), (y, -304), (y - 0.5, -320), (y - 0.8, -342), (y - 1.5, z - h), (139, z - h - (y - 140) * (z - h - APEX) / y)])
	inner = np.array([(99, z), (103, -300), (113, -319), (125, -343), (133, -372), (137, -388)], float)
	on = lambda p, more=1.0: np.column_stack([SLANT(p[:, 0]) + more, p])
	m.pair("airframe", "housing.end", np.array([on(outer), on(inner)]), "cone", facing=(1, 0, 0), smooth=False)
	m.pair("airframe", "housing.end.edge", np.array([on(inner), on(inner, -14)]), "rubber", inside=(14600, 160, -330), smooth=False)
	for side, word in SIDES:
		for i, (a, b) in enumerate(((115, -299), (127, -315), (138, -341), (151, -357), (144, -374))):
			m.tube("airframe", f"housing.end.bolt.{word}.{i}", [(SLANT(a) + v, side * a, b) for v in (0, 3.2, 4.4)], [4.4, 4.4, 3], "steel", columns=8)
	# behind the door, the chute's round compartment in a dark wall
	centre, shape = np.array([0, -410.0]), np.array([(0, z - 1), (y, z - 1), (y - 1.5, z - h), (0, APEX + 5), (1.5 - y, z - h), (-y, z - 1), (0, z - 1)])
	hole, reach = [], []
	for a in np.linspace(0, 2 * np.pi, 49)[:-1]:
		way = np.array([np.sin(a), np.cos(a)])
		p, e = shape[:-1], np.diff(shape, axis=0)
		cross = way[0] * e[:, 1] - way[1] * e[:, 0]
		with np.errstate(divide="ignore", invalid="ignore"):
			t = ((p - centre)[:, 0] * e[:, 1] - (p - centre)[:, 1] * e[:, 0]) / cross
			u = ((p - centre)[:, 0] * way[1] - (p - centre)[:, 1] * way[0]) / cross
		hole.append(centre + way * 97)
		reach.append(centre + way * max(t[(t > 0) & (u >= -1e-6) & (u <= 1 + 1e-6)].min() - 3, 97.5))
	hole, reach = np.array(hole), np.array(reach)
	at = lambda k, p: np.column_stack([np.full(len(p), k), p])
	m.loft("airframe", "housing.back", np.array([at(14598.0, hole), at(14598.0, reach)]).transpose(1, 0, 2)[list(range(48)) + [0]], "dark", facing=(1, 0, 0), smooth=False)
	m.loft("airframe", "housing.canister", np.array([at(14598.0, hole), at(14300.0, hole)]), "dark", closed=True, inward=True)
	m.cap("airframe", "housing.canister.end", at(14300.0, hole), "dark", (14200, 0, -410))


# The metal panel that carries the belly on between the engines' casings, its underside across at each end, and half the
# width of the hook's slot through it and of the lining over the slot (ends and edges crossed from mod45166135's original
# and ppBertinelli38, the slot's outline from four photos from below)
PANEL = (13520.0, A.curved([[0, -1005], [60, -1007], [113, -1013], [151, -1023], [189, -1039], [227, -1058], [250, -1072]]), 14045.0, A.curved([[0, -947], [57, -948], [100, -955], [150, -973], [200, -1000], [250, -1027]]))
GAPE = A.curved([[13337, 60], [13360, 60], [13520, 53], [13772, 53], [13785, 57], [13838, 99], [13850, 107], [13868, 112], [13888, 112], [13930, 99], [13985, 73], [14015, 59], [14045, 56]])
PIPE = A.curved([[13340, 62], [13800, 62], [13870, 79], [13960, 79]])


def under_casing(s, y):
	# The lowest the engine's casing hangs at these places, a surface along it
	s, y = np.broadcast_arrays(np.asarray(s, float), np.asarray(y, float))
	middle, clock = A.engine(1)(s), np.full(s.shape, np.radians(212.0))
	for _ in range(8):
		z = middle[..., 2] - np.sqrt(np.maximum(A.casing(np.maximum(s, 13570.0), clock) ** 2 - (y - middle[..., 1]) ** 2, 0))
		clock = np.arctan2(y - middle[..., 1], z - middle[..., 2])
	return z


def keel(s, y):
	# The panel's underside, brought onto the casings it joins at 250 out
	a, front, b, rear = PANEL
	s, y = np.broadcast_arrays(np.asarray(s, float), np.asarray(y, float))
	at = lambda v: front(v) + (rear(v) - front(v)) * (s - a) / (b - a)
	return at(y) + (under_casing(s, 250.0) - 1.5 - at(np.full(y.shape, 250.0))) * np.clip((y - 150) / 100, 0, 1) ** 2


def roof(s, y):
	# The slot's lining over the hook: a rounded channel either side of it, rising aft from the slot's front edge and high over the claw
	s, y = np.broadcast_arrays(np.asarray(s, float), np.asarray(y, float))
	across = (np.abs(y) - 14) / (PIPE(s) - 14)
	return np.interp(s, [13340, 13850, 13872, 13960], [-1029, -944, -866, -856]) + 9 * np.minimum(((across - 0.42) / 0.42) ** 2, 1.6) * np.interp(s, [13340, 13400], [0.2, 1])


def valley(m):
	# What closes the space between the two engines aft of the skin: the panel under it with the hook's slot, a web from each casing, and the post
	s = np.array([13498, 13520, 13550, 13585, 13640, 13700, 13770, 13785, 13811, 13825, 13838, 13850, 13859, 13868, 13888, 13902, 13916, 13930, 13957, 13985, 14000, 14015, 14030, 14045.0])
	edge = GAPE(s)
	across = np.linspace(0, 1, 13)[None]
	y = edge[:, None] + (250 - edge[:, None]) * across
	rows = np.stack([np.broadcast_to(s[:, None], y.shape), y, keel(s[:, None], y)], -1)
	last = np.stack([s, s * 0 + 264, under_casing(s, 264.0) + 5], -1)
	m.pair("airframe", "keel", np.concatenate([rows, last[:, None]], 1), "metal", facing=(0, 0, -1))
	deep = np.maximum(roof(s, np.minimum(edge, 56)), rows[:, 0, 2] + 8) + 3     # its edge along the slot turned up to the lining
	on = s <= 13770
	m.pair("airframe", "keel.edge", np.array([rows[:, 0], np.where(on[:, None], np.stack([s, edge, deep], -1), rows[:, 0] + [0, 0, 12])]), "metal", inside=(13700, 400, -980), smooth=False)
	# the lining's two channels, the dark between them over the hook's bar, and over the slot's wide end
	along = np.concatenate([np.linspace(13341, 13850, 20), [13861, 13872, 13915, 13960]])
	y = 14 + (PIPE(along)[:, None] - 14) * np.linspace(0, 1, 13)[None]
	m.pair("airframe", "slot.lining", np.stack([np.broadcast_to(along[:, None], y.shape), y, roof(along[:, None], y)], -1), "shoe", facing=(0, 0, -1))
	at = lambda k, y: float(roof(k, y))
	m.loft("airframe", "slot.gap", np.array([[[k, -14, at(k, 14)], [k, -14, at(k, 14) + 30], [k, 14, at(k, 14) + 30], [k, 14, at(k, 14)]] for k in (13341, 13600, 13850, 13872, 13960)], float), "dark", inside=(13600, 0, -970), smooth=False, inward=True)
	m.loft("airframe", "slot.gap.back", np.array([[[k, y, at(k, 14) + z] for y, z in ((-14, 0), (-15.5, 2), (-15.5, 31.5), (15.5, 31.5), (15.5, 2), (14, 0))] for k in (13341, 13600, 13850, 13872, 13960)], float), "dark", inside=(13600, 0, -970), smooth=False)
	low = lambda k: -1029 + (k - 13340) / 6.0
	wide = s[(s >= 13770) & (s <= 14020)]
	reach = np.array([max(float(GAPE(v)) + 3, float(PIPE(v)) - 3) for v in wide])
	m.pair("airframe", "slot.wing", np.array([[[a, float(PIPE(a)) - 4 + (b - float(PIPE(a)) + 4) * k, min(low(a) + 8, -900) * (1 - k) + (float(keel(a, b)) + 11) * k] for k in (0, 0.5, 1)] for a, b in zip(wide, reach)]), "panel", facing=(0, 0, -1))
	m.pair("airframe", "slot.side", np.array([[[a, float(PIPE(a)) - 4, min(low(a) + 8, -900)], [a, float(PIPE(a)) - 4, -846]] for a in wide if a >= 13838]), "dark", facing=(0, -1, 0), smooth=False)
	m.pair("airframe", "slot.side.back", np.array([[[a, float(PIPE(a)) - 4 + out, z] for out, z in ((0, min(low(a) + 8, -900)), (1.5, min(low(a) + 8, -900) + 2), (1.5, -848), (0, -846))] for a in wide if a >= 13838]), "dark", facing=(0, 1, 0), smooth=False)
	for name, a, b in [("fore", 13534, v) for v in (78, 125, 172, 219)] + [("side", v, 72) for v in (13600, 13660, 13720)] + [("wide", v, float(GAPE(float(v))) + 16) for v in (13800, 13850, 13905)] + [("aft", 14028, v) for v in (78, 118, 160, 205)]:
		z = float(keel(float(a), float(b)))
		for side, word in SIDES:
			m.tube("airframe", f"keel.bolt.{name}.{a}.{b:.0f}.{word}", [(a, side * b, z + 1), (a, side * b, z - 1.6), (a, side * b, z - 2.4)], [5.5, 5.5, 3.5], "steel", columns=8)
	# each web: from the seam where it leaves the casing in to the slot between them, its inner edge turned forward
	place = A.engine(1)
	reach = np.array([[214, 238, 0], [220, 194, 0], [226, 146, 0], [232, 99, 0], [238, 57, 0], [243, 57, -900], [248, 57, -860], [254, 57, -810], [260, 57, -760], [266, 57, -700], [271, 58, -650], [276, 60, -620], [283, 64, -560], [290, 67, -505], [297, 69, -466]], float)
	corner, rows = 4, []
	for h in np.concatenate([np.linspace(0, corner, 17), np.linspace(corner, len(reach) - 1, 40)[1:]]):
		a, y, z = (float(np.interp(h, range(len(reach)), reach[:, k])) for k in range(3))
		if h <= corner:
			z = float(keel(14045.0, y)) + 0.5
		elif h < corner + 1:
			z = -948 + 48 * (h - corner)
		p = place(14042.0, float(A.casing(14042.0, np.radians(a))) + 0.8, np.radians(a))
		q, k = np.array([14046.0, y, z]), np.linspace(0, 1, 9)[:, None]
		rows.append(p + (q - p) * k - np.array([10.0, 0, 0]) * np.sin(np.pi * k) ** 2 * A.ease(np.linalg.norm(q - p), 20, 160))
	rows = np.array(rows)
	m.pair("airframe", "web", rows, "metal", facing=(1, 0, 0))
	m.pair("airframe", "web.back", rows - np.array([1.5, 0, 0]) * np.minimum(np.sin(np.pi * np.linspace(0, 1, rows.shape[1])) * 3, 1)[:, None], "metal", facing=(-1, 0, 0))     # one with it along both edges
	line = rows[16:, -1]     # turned forward from where the post's feet end, thin below them
	low, line = line[line[:, 2] < -872], line[line[:, 2] >= -872]
	turned = line - np.array([[70, 19, 0]]) * np.clip((-line[:, 2:] - 520) / 100, 0, 1)
	m.pair("airframe", "web.edge", np.array([line, turned]), "metal", inside=(14000, 400, -760), smooth=False)
	m.pair("airframe", "web.edge.back", np.array([line, (line + turned) / 2 + [0, 1.5, 0], turned]), "metal", inside=(14000, 400, -760), inward=True, smooth=False)
	low = np.vstack([low, line[:1]])
	m.pair("airframe", "web.edge.low", np.array([low, low - [12, 0, 0]]), "metal", inside=(14000, 400, -760), smooth=False)
	m.pair("airframe", "web.plate", np.array([[[14048.5, a, b] for a in (57, 83)] for b in (-882, -840)], float), "metal", facing=(1, 0, 0), smooth=False)
	for side, word in SIDES:
		for k, (y, z) in enumerate(((65, -779), (69, -803), (70, -825), (71, -857))):
			m.tube("airframe", f"web.rivet.{word}.{k}", [(14040, side * y, z), (14050, side * y, z), (14051.5, side * y, z)], [4, 4, 2.5], "steel", columns=8)
		for k, z in enumerate(np.arange(-862, -652, 14.0)):     # and those in its edge
			m.tube("airframe", f"web.edge.rivet.{word}.{k}", [(14010 - v * 0.26, side * (47.6 - v * 0.96), z) for v in (-1, 1.6, 2.4)], [2.8, 2.8, 1.8], "steel", columns=6)
	# a small gusset above each, splayed out against the flank
	corners = np.array([[[14030, 30, -600], [14030, 30, -506]], [[14030, 47, -531], [14030, 50, -486]], [[14030, 69, -466], [14030, 67, -462]]], float)
	m.pair("airframe", "gusset", corners, "metal", facing=(1, 0, 0), smooth=False)
	for side, word in SIDES:
		for k, (y, z) in enumerate(((36, -528), (45, -510), (54, -495), (62, -479))):
			m.tube("airframe", f"gusset.rivet.{word}.{k}", [(14029, side * y, z), (14032, side * y, z)], [3.4, 2.4], "steel", columns=6)
	m.loft("airframe", "valley.back", np.array([[[13958, -y, z], [13958, y, z]] for y, z in ((78, -872), (80, -846), (80, -700), (80, -555), (84, -500), (108, -438), (130, -396))], float), "dark", facing=(1, 0, 0), smooth=False)
	m.loft("airframe", "valley.fore", np.array([[[s, -y, z], [s, y, z]] for s, y, z in ((13958, 78, -872), (13956, 80, -846), (13956, 80, -700))], float), "dark", facing=(-1, 0, 0), smooth=False)     # its other side, seen over the lowered hook
	# the post, two channels side by side: its rear edge leaning forward to its feet, which are cut to a V, a thin side of each
	# running on down past the hook's end to where a pin holds it up (its feet and head crossed from the two photos from behind)
	aft = lambda z: 14112 + (z + 834) * 0.675
	for name, side in (("left", -1), ("right", 1)):
		near, far, rows = side * 2.5, side * 25.0, []
		for a, b in ((-556, -556), (-700, -700), (-809, -834)):
			rows.append([[aft(b) - 65, near, a], [aft(b), near, a], [aft(b), far, b], [aft(b) - 65, far, b]])
		rows = np.array(rows, float)
		m.loft("airframe", f"post.{name}", rows, "brace", closed=True, smooth=False)
		m.cap("airframe", f"post.foot.{name}", rows[-1], "brace", (14080, side * 14, -700))
		plate = np.array([(14114, -826), (14113, -850), (14066, -883), (14006, -886), (13991, -876), (13992, -862), (14050, -826)], float)
		sheet = lambda y: np.column_stack([plate[:, 0], np.full(7, side * y), plate[:, 1]])
		m.loft("airframe", f"post.side.{name}", np.array([sheet(24.0), sheet(26.6)]), "brace", closed=True, smooth=False)
		for y, back in ((24.0, 40), (26.6, 10)):
			m.cap("airframe", f"post.side.{name}.{y}", sheet(y), "brace", (14050, side * back, -855))
		for k, (a, z) in enumerate(((14100, -845), (14094, -857), (14012, -862))):
			m.tube("airframe", f"post.side.bolt.{name}.{k}", [(a, side * v, z) for v in (26, 31, 33)], [4.5, 4.5, 3], "steel", columns=8)
		# its head forks out along the flanks
		arm = np.array([[[14286, 2.5, -606], [14286, 25, -606]], [[14286, 2.5, -566], [14286, 27, -566]], [[14286, 22, -530], [14286, 38, -528]], [[14286, 34, -506], [14286, 45, -504]]]) * [1, side, 1]
		m.loft("airframe", f"post.arm.{name}", np.concatenate([arm, arm[:, ::-1] - [3, 0, 0]], 1), "brace", closed=True, smooth=False)
	m.loft("airframe", "post.web", np.array([[[aft(z) - 14, -3, z], [aft(z) - 14, 3, z]] for z in (-556, -700, -806)], float), "dark", facing=(1, 0, 0), smooth=False)
	m.tube("airframe", "post.pin", [(14012, -24.5, -862), (14012, 24.5, -862)], 5.5, "steel", columns=10)
	m.pair("airframe", "post.hollow", np.array([[[14072, 0, -806], [14072, 24, -830]], [[14058, 0, -828], [14058, 24, -852]]], float), "brace", facing=(1, 0, 0), smooth=False)
	m.box("airframe", "post.block.left", (13992, -40, -877), (10, 6, 11), "gap", bevel=3)
	m.box("airframe", "post.block.right", (13992, 40, -877), (10, 6, 11), "gap", bevel=3)


def belly_edge(t):
	# The outer edge of the plates that close the belly down to the casing, straight aft from the shovel's edge: t from the skin's end to theirs
	row = A.aft(np.array([A.END]))[0][103:117][::-1]
	s0, z0 = (float(np.interp(EDGE, row[:, 1], row[:, k])) for k in (0, 2))
	# to the casing's front, whose ring leans with the engine
	clocks = np.radians(np.linspace(100.0, 170.0, 141))
	ring = A.engine(1)(np.full(141, 13568.0), A.casing(13568.0, clocks) - 5, clocks)
	s1, z1 = (float(np.interp(-EDGE, -ring[:, 1], ring[:, k])) for k in (0, 2))
	t = np.asarray(t, float)
	return np.stack([s0 + (s1 - s0) * t, t * 0 + EDGE, z0 + (z1 - z0) * t ** 0.8], -1)


def strakes(m):
	# The vortex plates on the forward body's sides
	for side, word in SIDES:
		root = [[4445, 688, 122], [5424, 787, 83]]
		s = np.linspace(4445, 5424, 34)
		inner = np.stack([s, np.interp(s, [4445, 5424], [676, 772]), np.interp(s, [4445, 5424], [122, 83])], -1)
		outer_y = np.interp(s, [4445, 4470, 4530, 4640, 4760, 5373, 5424], [690, 735, 800, 868, 893, 923, 925])
		outer = np.stack([s - 0, outer_y, np.interp(s, [4445, 5424], [120, 90])], -1)
		rows = []
		for a, b in zip(inner, outer):
			rows.append([a + [0, 0, 11], a + (b - a) * 0.7 + [0, 0, 7], b + [0, 0, 1.5], b - [0, 0, 1.5], a + (b - a) * 0.7 - [0, 0, 7], a - [0, 0, 11]])
		rows = np.array(rows) * [1, side, 1]
		m.loft("airframe", f"strake.{word}", rows, "paint", closed=True)
		m.cap("airframe", f"strake.{word}.rear", rows[-1], "paint", rows[0].mean(0))


def strips(m):
	# A formation light over each strake: three pale lengths in a low frame laid on the skin (dvids4112016), its ends' places from two photos
	fore, aft, height = 4490.0, 5432.0, (348.0, 306.0)
	grid = np.linspace(fore, aft, 24)
	rings = A.fore(grid)

	def laid(s, across, proud):
		# Places on the skin, so far up from the strip's middle and so far off it
		s, across, proud = np.broadcast_arrays(np.asarray(s, float), np.asarray(across, float), np.asarray(proud, float))
		z = np.interp(s, [fore, aft], height) + across
		near = np.array([[np.interp(h, ring[np.argsort(ring[:, 2]), 2], np.abs(ring[np.argsort(ring[:, 2]), 1])) for ring in rings] for h in z.ravel()])
		y = np.array([np.interp(a, grid, row) for a, row in zip(s.ravel(), near)]).reshape(s.shape)
		return np.stack([s, y + proud, z + proud * 0.3], -1)
	ends = [(0, 0.80, 2), (3, 0.90, 5), (10, 0.98, 8), (18, 1.0, 8)]
	rows = [(fore + d, k, h) for d, k, h in ends] + [(s, 1.0, 8) for s in np.linspace(fore + 90, aft - 90, 11)] + [(aft - d, k, h) for d, k, h in ends[::-1]]
	section = ((-39, -4), (-38, 0.6), (-35, 1.0), (35, 1.0), (38, 0.6), (39, -4))
	frame = np.array([laid(s, [c * k for c, _ in section], [min(o, 1) * h if o > 0 else -4 for _, o in section]) for s, k, h in rows])
	m.pair("airframe", "strip", frame, "paint", inside=(4950, 300, 320), smooth=False)
	for side, word in SIDES:
		m.cap("airframe", f"strip.fore.{word}", frame[0] * [1, side, 1], "paint", (5000, 660 * side, 320))
		m.cap("airframe", f"strip.aft.{word}", frame[-1] * [1, side, 1], "paint", (4900, 680 * side, 320))
	for number, (a, b) in enumerate(((fore + 24, fore + 306), (fore + 320, fore + 607), (fore + 620, aft - 27))):
		pane = np.array([laid(s, [-21, 21], 8.6) for s in np.linspace(a, b, 5)])
		m.pair("airframe", f"strip.pane.{number}", pane, "lights", inside=(4950, 300, 320), smooth=False)


SEWN = 0.8     # how far apart two lofts of one part may meet and still be one surface


def assemble(*more):
	# The whole airframe, with whatever else is put into it
	m = Model()
	for part in (nose, body, intake, canopy, spine, fin, scoop, wing, canards, nozzles, tail, strakes, strips, *more):
		part(m)
	fittings.fit(m)
	gear.fit(m)
	carriage.fit(m)
	for node, part in m.parts.items():
		if part.faces:
			lost = ~np.isfinite(np.asarray(part.vertices, float)).all(1)
			if lost.any():
				raise ValueError(f"{node}: no place for {sorted({i for f, i in zip(part.faces, part.islands) if lost[list(f)].any()})}")
			mesh.tidy(part)
			mesh.sew(part, 0.05 if node in ("cockpit", "cockpit_canopy", "pilot") else SEWN, lambda island: ".lining" in island)     # the parts aboard stand within a millimetre of each other on purpose
	return m
