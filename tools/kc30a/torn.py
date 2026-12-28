# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Where the aircraft breaks when it is shot apart: each wing at half its span,
# the fin over its root's fairing, each tailplane outside the plate at its root,
# each engine's pylon under the wing, and the boom's mast behind its pivot. The
# built parts are split there along a ragged line, what comes away goes to nodes
# of its own under one that holds it all (`SHEDS`), and both sides are closed.
# Whole, the two sides share every corner of the line and the break is not to be
# seen. Runs inside Blender (mathutils).
import math

import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

import airframe as shape
import boom
import cuts
import surfaces
from mesh import Part, ears

SPEC = shape.LAYOUT["breaks"]["value"]
SIDES = (("left", 1), ("right", -1))
HALVES = {"wing": "wing_outer", "slat_outer": "slat_tip", "flap_outer": "flap_tip", "spoiler_outer": "spoiler_tip"}   # what the wing's break splits, and the outer half's node
RIDING = ("flex_aileron_inner", "flex_aileron_outer", "flex_flap_track_4", "flex_pod")   # what hangs on the outer half whole
# What the game takes away by, each with all that goes with it beneath
SHEDS = {
	"left": "wing_outer_left", "right": "wing_outer_right", "fin": "fin", "tailplane_left": "tailplane_left", "tailplane_right": "tailplane_right",
	"engine_left": "engine_left", "engine_right": "engine_right", "boom": "boom_mast",
}
working = surfaces.working


class Line:
	# A break's line: how far (`value`) it stands at each place along, straight between its corners
	def __init__(self, points):
		self.at, self.value = np.array(sorted(points), float).T

	def __call__(self, at):
		return np.interp(at, self.at, self.value)


def ragged(first, last, spec, key):
	# The corners of a torn edge between two places, to either side of a line in turn: [(along, off it)]
	out, at, k = [], float(first), 0
	share = lambda n: abs(math.sin(12.9898 * n + 4.1 * key)) * 437.585 % 1.0
	while at < last:
		out.append((round(at, 1), round((-1) ** k * spec["deep"] * (0.25 + 0.75 * share(2 * k)), 1)))
		at += spec["tooth"][0] + (spec["tooth"][1] - spec["tooth"][0]) * share(2 * k + 1)
		k += 1
	return [*out, (float(last), 0.0)]


# --- one face --------------------------------------------------------------
# A corner is a row: its place (metres), its place on the atlas, then where the
# break reads it (along, value, across), all straight along the face's edges

def _parted(rows, off):
	# A flat outline's corners to either side of nothing (off, one a corner): (below, above), sharing those between
	low, high = [], []
	for k in range(len(rows)):
		a, b, x, y = rows[k], rows[(k + 1) % len(rows)], off[k], off[(k + 1) % len(rows)]
		if x <= 0:
			low.append(a)
		if x >= 0:
			high.append(a)
		if x * y < 0:
			if tuple(b[:3]) < tuple(a[:3]):   # the same sum from either face
				a, b, x, y = b, a, y, x
			p = a + (b - a) * (x / (x - y))
			low.append(p)
			high.append(p)
	return [np.array(q) if len(q) > 2 else None for q in (low, high)]


def _joined(pieces, line, own):
	# Pieces of one face put together again: its loops, without the corners the strips left along its own edges
	points, edges = [], set()

	def index(row):
		for i, p in enumerate(points):
			if np.abs(p[:3] - row[:3]).max() < 1e-7:
				return i
		points.append(row)
		return len(points) - 1

	for piece in pieces:
		ring = [index(r) for r in piece]
		ring = [i for k, i in enumerate(ring) if i != ring[k - 1]]
		if len(ring) > 2:
			for a, b in zip(ring, ring[1:] + ring[:1]):
				edges.remove((b, a)) if (b, a) in edges else edges.add((a, b))
	after = {}
	for a, b in sorted(edges):
		after.setdefault(a, []).append(b)
	loops = []
	while after:
		start = at = min(after)
		ring = []
		while True:
			ring.append(at)
			nexts = after[at]
			to = nexts.pop(0)
			if not nexts:
				del after[at]
			at = to
			if at == start or at not in after:
				break
		rows = [points[i] for i in ring]
		kept = []
		for k, row in enumerate(rows):
			if abs(row[6] - line(row[5])) > 1e-6 and not (np.abs(own - row[:3]).max(1) < 1e-7).any():
				continue
			kept.append(row)
		if len(kept) > 2:
			loops.append(np.array(kept))
	return loops


def _split(rows, line):
	# A face's loops short of the line and past it
	strips, rest = [], rows
	for at in line.at[(line.at > rows[:, 5].min() + 1e-6) & (line.at < rows[:, 5].max() - 1e-6)]:
		off = rest[:, 5] - at
		low, rest = _parted(rest, np.where(np.abs(off) < 1e-6, 0, off))
		if low is not None:
			strips.append(low)
		if rest is None:
			break
	if rest is not None:
		strips.append(rest)
	sides = [], []
	for strip in strips:
		off = strip[:, 6] - line(strip[:, 5])
		for side, piece in zip(sides, _parted(strip, np.where(np.abs(off) < 1e-6, 0, off))):
			if piece is not None:
				side.append(piece)
	return [_joined(side, line, rows[:, :3]) for side in sides]


def _faces(loop):
	# A loop's triangles, as its corners' numbers, wound as it is
	if len(loop) == 3:
		return [[0, 1, 2]]
	p = (loop[:, :3] - loop[:, :3].mean(0)) * 1000
	normal = np.cross(p, np.roll(p, -1, 0)).sum(0)
	normal /= np.linalg.norm(normal)
	u = p[np.linalg.norm(p, axis=1).argmax()]
	u = u - normal * (u @ normal)
	u /= np.linalg.norm(u)
	v = np.cross(normal, u)
	return ears("a torn face", [(float(q @ u), float(q @ v)) for q in p])


# --- one part --------------------------------------------------------------
def tear(part, chosen, frame, line, name, copy=0):
	# The chosen faces of a part split along the line: what lies past it goes to
	# a part of its own, returned, and both are closed. frame(vertices) -> where
	# the break reads each: how far along the line, how far past it, across
	v = np.array(part.vertices)
	read = frame(v)
	other, taken, fresh, runs = Part(), set(), [], []
	for k in chosen:
		face = part.faces[k]
		low, high = read[face].min(0), read[face].max(0)
		levels = line(np.concatenate([[low[0], high[0]], line.at[(line.at > low[0]) & (line.at < high[0])]]))
		if high[1] <= levels.min():
			continue
		taken.add(k)
		wears = part.finishes[k], part.islands[k], part.copies[k], part.smooth[k]
		if low[1] >= levels.max():
			other.add(v[face], [list(range(len(face)))], wears[0], [part.flat[k]], *wears[1:])
			continue
		rows = np.hstack([v[face], np.array(part.flat[k], float), read[face]])
		for side, loops in enumerate(_split(rows, line)):
			for loop in loops:
				faces, flat = _faces(loop), [tuple(map(float, r)) for r in loop[:, 3:5]]
				fresh.append((side, loop[:, :3], faces, [[flat[i] for i in f] for f in faces], wears))
				if side == 0:
					for a, b in zip(loop, np.roll(loop, -1, 0)):
						middle = (a + b) / 2
						if all(abs(r[6] - line(r[5])) < 1e-5 for r in (a, b, middle)):
							runs.append((a, b))
	for field in ("faces", "finishes", "flat", "islands", "copies", "smooth"):
		setattr(part, field, [x for k, x in enumerate(getattr(part, field)) if k not in taken])
	for side, points, faces, flat, wears in fresh:
		(other if side else part).add(points, faces, wears[0], flat, *wears[1:])
	if not other.faces:
		raise ValueError(f"{name}: nothing lies past the break")
	rings = sorted(_rings(name, runs), key=lambda r: (-round(_spread(r), 3), round(float(r[:, 5].min()), 1)))
	ahead = np.linalg.lstsq(np.hstack([v, np.ones((len(v), 1))]), read, rcond=None)[0][:3, 1]   # the way past it lies
	for n, ring in enumerate(rings):
		_shut(part, other, f"torn_{name}.{n}", ring, line, ahead, copy)
	print(f"torn {name}: {len(fresh)} faces cut, {len(rings)} rings, {sum(map(_spread, rings)) / 1e6:.3f} m2")
	return other


def _spread(ring):
	# A ring's area as the break sees it, square millimetres
	x, y = ring[:, 5], ring[:, 7]
	return abs(float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))) / 2


def _rings(name, runs):
	# The runs of edges along the break as closed rings, across the hair's breadth some of the skin's own edges leave
	points = np.array([p for run in runs for p in run])
	index, places = np.full(len(points), -1), []
	for i, p in enumerate(points):
		if index[i] < 0:
			same = (index < 0) & (np.abs(points[:, :3] - p[:3]).max(1) < 1.5e-5)
			index[same] = len(places)
			places.append(p)
	edges = []
	for a, b in index.reshape(-1, 2):
		if a != b:
			edges.remove((b, a)) if (b, a) in edges else edges.append((a, b))
	after = {}
	for a, b in edges:
		after.setdefault(a, []).append(b)
	paths = []
	starts = sorted(set(after) - {b for _, b in edges}) + sorted(after)   # those with nothing before them first
	for start in starts:
		while start in after:
			path, at = [start], start
			while at in after:
				to = after[at].pop(0)
				if not after[at]:
					del after[at]
				at = to
				if at == start:
					break
				path.append(at)
			paths.append((path, at == start))
	out, open_ = [np.array([places[i] for i in p]) for p, closed in paths if closed], [np.array([places[i] for i in p]) for p, closed in paths if not closed]
	while open_:
		path = open_.pop(0)
		while True:
			gaps = [np.linalg.norm(q[0, :3] - path[-1, :3]) for q in (path, *open_)]
			k = int(np.argmin(gaps))
			if gaps[k] > 0.003:
				raise ValueError(f"{name}: its section is open at {np.round(path[-1, 5:], 1)}, {gaps[k] * 1000:.1f} mm from the next edge")
			if k == 0:
				break
			path = np.vstack([path, open_.pop(k - 1)])
		out.append(path)
	return [r for r in out if len(r) > 2 and _spread(r) > 1]


def _shut(part, other, name, ring, line, ahead, copy):
	# Both sides of a break closed across one ring of it, folded at the line's own corners
	flat = ring[:, [5, 7]]
	middle = flat.mean(0)
	n = len(flat)
	edges = [(i, (i + 1) % n) for i in range(n)]
	for at in line.at:
		on = np.flatnonzero(np.abs(flat[:, 0] - at) < 1e-5)
		on = on[np.argsort(flat[on, 1])]
		for a, b in zip(on, on[1:]):
			if flat[b, 1] - flat[a, 1] > 0.5 and cuts.within((flat[a] + flat[b]) / 2, flat)[0]:
				edges.append((int(a), int(b)))
	at, _, faces, origin, _, _ = delaunay_2d_cdt([Vector(p - middle) for p in flat], edges, [], 0, 1e-4)
	at = np.array([tuple(p) for p in at]) + middle
	places = []
	for p, came in zip(at, origin):
		if came:
			places.append(ring[came[0], :3])
			continue
		k = int(np.argmin(np.linalg.norm(flat - p, axis=1)))   # where the ring crosses itself, a hair from its own corners
		if np.linalg.norm(flat[k] - p) > 5:
			raise ValueError(f"{name}: its ring crosses itself at {np.round(p, 1)}")
		places.append(ring[k, :3])
	places, kept = np.array(places), []
	for f in faces:
		q = at[list(f)]
		if len(f) == 3 and abs((q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[1, 1] - q[0, 1]) * (q[2, 0] - q[0, 0])) > 1e-2 and cuts.within(q.mean(0), flat)[0]:
			a, b, c = places[list(f)]
			kept.append(list(f) if np.cross(b - a, c - a) @ ahead > 0 else list(f)[::-1])
	for side, to in enumerate((part, other)):
		faces = [f[::-1] if side else f for f in kept]
		to.add(places, faces, "torn", [[tuple(at[i] / 1000) for i in f] for f in faces], name, copy or side, False)


# --- the aircraft ----------------------------------------------------------
def _within(part, some):
	return [k for k, name in enumerate(part.islands) if some(name)]


def assemble(parts):
	# Every break, once all that crosses it is built
	for side, m in SIDES:
		span = lambda v, m=m: working(v) * [1, m, 1]
		spec = SPEC["wing"]
		line = Line([(s, spec["at"] + off) for s, off in ragged(26000, 37000, spec, 1)])
		for whole, outer in HALVES.items():
			part = parts[f"{whole}_{side}"]
			parts[f"{outer}_{side}"] = tear(part, range(len(part.faces)), span, line, whole, int(m < 0))
		spec, part = SPEC["tailplane"], parts["tailplane"]
		own = np.array([np.mean([part.vertices[i][1] for i in f]) for f in part.faces]) * m > 0
		line = Line([(s, spec["at"] + off) for s, off in ragged(49000, 59000, spec, 2)])
		parts[f"tailplane_{side}"] = tear(part, np.flatnonzero(own), span, line, "tailplane", int(m < 0))
		spec, part = SPEC["pylon"], parts[f"engine_{side}"]
		under = lambda s: float(shape.under(shape.PYLON, s)) - spec["at"][1]
		line = Line([(18000, 500), (spec["at"][0] - 110, 500), *((s, under(s) + off) for s, off in ragged(spec["at"][0], 29400, spec, 3)), (30000, -5000)])
		upright = lambda v, m=m: working(v)[:, [0, 2, 1]] * [1, 1, m]
		# what the wing keeps lies over the line, all but the pylon's own skin going with the engine
		parts[f"engine_mount_{side}"] = tear(part, _within(part, lambda n: n.startswith(f"pylon_{side}.") and ".fairing" not in n), upright, line, "pylon", int(m < 0))
	spec, part = SPEC["fin"], parts["body"]
	line = Line([(s, spec["at"] + off) for s, off in ragged(44000, 57000, spec, 4)])
	parts["fin"] = tear(part, _within(part, lambda n: n.startswith(("fin.", "well_fin", "wick_"))), lambda v: working(v)[:, [0, 2, 1]], line, "fin")
	spec, part = SPEC["boom"], parts["boom_pitch"]
	line = Line([(b, spec["at"] + off) for b, off in ragged(-900, 100, spec, 5)])
	parts["boom_mast"] = tear(part, range(len(part.faces)), lambda v: boom.own(working(v))[:, [2, 0, 1]], line, "mast")


def joints(rig):
	# The rig with what comes away under the nodes that take it: {joint: (its entry, its node's origin, its parent)}
	still, under = (shape.ORIGIN, 0, 0), lambda name, parent: rig.update({name: (*rig[name][:2], parent)})
	for side, _ in SIDES:
		outer = f"wing_outer_{side}"
		rig[outer] = rig[f"wing_{side}"]
		for name in RIDING:
			under(f"{name}_{side}", outer)
		for whole, tip in HALVES.items():
			if whole != "wing":
				rig[f"flex_{tip}_{side}"] = (*rig[f"flex_{whole}_{side}"][:2], outer)
				rig[f"{tip}_{side}"] = (*rig[f"{whole}_{side}"][:2], f"flex_{tip}_{side}")
		rig[f"tailplane_{side}"] = (None, rig["tailplane"][1], "tailplane")
		under(f"elevator_{side}", f"tailplane_{side}")
		rig[f"engine_mount_{side}"] = (None, still, f"flex_engine_{side}")
		for name in ("fan", "reverser"):
			under(f"{name}_{side}", f"engine_{side}")
		under(f"boom_rudder_{side}", "boom_mast")
	rig["fin"] = (None, still, None)
	under("rudder", "fin")
	rig["boom_mast"] = (None, rig["boom_pitch"][1], "boom_pitch")
	under("boom_tube", "boom_mast")
	return rig
