# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What an armed ship's points file reads off her built triangles (claude/plans/air-defences.md, Points file): each mount's and radar face's
# clear lines, and outlines cut level through her for the regions damage is counted in. First written for the Type 055 (type055/points.py).
# x forward, y up, z to starboard, metres; bearings in degrees from the bow, positive to port. numpy only.
import math
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

MARGIN = 1.0   # degrees kept clear each side of a line of fire, for a round's spread
STEP = 0.5   # degrees between the elevations tried


def compass(bearing):
	# The level way along a bearing, and the way to its right
	t = math.radians(bearing)
	return np.array([math.cos(t), 0, -math.sin(t)]), np.array([math.sin(t), 0, math.cos(t)])


class Ship:
	# Her triangles laid out for cutting upright, many times over; what lies wholly under `floor` her own sides hide
	def __init__(self, places, floor):
		self.places = places[places[:, :, 1].max(1) > floor]
		self.x, self.z = (self.places[:, :, k].T.astype(np.float32).copy() for k in (0, 2))

	def cuts(self, point, bearing, offs):
		# Her cut by upright planes along a bearing, each `off` metres to the right of a point: segments as (distance out from the point, height)
		out, right = compass(bearing)
		across = self.x * np.float32(right[0]) + self.z * np.float32(right[2]) - np.float32(point @ right)
		low, high = np.minimum(np.minimum(across[0], across[1]), across[2]), np.maximum(np.maximum(across[0], across[1]), across[2])
		for off in offs:
			q = self.places[np.flatnonzero((low < off + 1e-4) & (high >= off - 1e-4))]
			d = (q - point) @ right - off
			q, d = (v[(d.min(1) < 0) & (d.max(1) >= 0)] for v in (q, d))
			yield off, crossing(d, np.stack([(q - point) @ out, q[:, :, 1]], 2))


def crossing(d, flat):
	# Where a plane crosses triangles, from their corners' distances off it: on two of the sides of each
	hits, ends = [], []
	for i, j in ((0, 1), (1, 2), (2, 0)):
		a, b = d[:, i], d[:, j]
		hit = (a < 0) != (b < 0)
		hits.append(hit[:, None])
		ends.append(flat[:, i] + (flat[:, j] - flat[:, i]) * np.where(hit, a / np.where(hit, a - b, 1), 0)[:, None])
	return np.stack([np.where(hits[0], ends[0], ends[1]), np.where(hits[2], ends[2], ends[1])], 1)


def meets(cut, starts, elevations):
	# Which of the rays in the cut's plane run into it
	e = np.radians(elevations).astype(np.float32)
	c, s = np.cos(e), np.sin(e)
	p = cut.astype(np.float32)
	away, up = p[:, :, :1] - starts[:, 0].astype(np.float32), p[:, :, 1:] - starts[:, 1].astype(np.float32)
	h, r = up * c - away * s, away * c + up * s
	cross = (h[:, 0] < 0) != (h[:, 1] < 0)
	run = np.where(cross, h[:, 1] - h[:, 0], 1)
	return (cross & (r[:, 0] - h[:, 0] * (r[:, 1] - r[:, 0]) / run > 0.02)).any(0)


def lowest(ship, pivot, muzzles, bearing, low, high):
	# The lowest elevation from which every higher one is clear, or None. muzzles: (metres to the right, ahead of the trunnion and above it,
	# laid level, then how far out from the pivot the trunnion lies, and its height)
	found, spread = low, round(MARGIN / STEP)
	tried = np.arange(high, low - 1e-6, -STEP)
	c, s = np.cos(np.radians(tried)), np.sin(np.radians(tried))
	for off, cut in ship.cuts(pivot, bearing, sorted({m[0] for m in muzzles})):
		for _, ahead, over, back, height in (m for m in muzzles if m[0] == off):
			hit = meets(cut, np.stack([back + ahead * c - over * s, height + ahead * s + over * c], 1), tried)
			if hit.any():
				first = max(0, int(np.argmax(hit)) - spread)
				if not first:
					return None
				found = max(found, float(tried[first - 1]))
	return found


def eased(raw, high=90.0, step=5):
	# The lines of fire at each degree brought down to a few bearings, read straight between: every fifth, and more where the line joining
	# them would stray. Never under what was found within a degree, nor much over it, and never over the mount's highest
	bearings = sorted(raw)
	safe = {}
	for b in bearings:
		near = [raw[n] for n in (b - 1, b, b + 1) if n in raw]
		safe[b] = None if any(v is None for v in near) else max(near)
	out, run = [], []
	for b in bearings + [None]:
		if b is not None and safe[b] is not None:
			run.append(b)
			continue
		if run:
			keep = {b for b in run if b % step == 0} | {run[0], run[-1]}
			while True:
				kept = sorted(keep)
				line = np.interp(run, kept, [safe[b] for b in kept])
				stray = {b: abs(safe[b] - v) for b, v in zip(run, line) if b not in keep}
				worst = max(stray, key=stray.get, default=None)
				if worst is not None and stray[worst] > 1:
					keep.add(worst)
					continue
				lift = {b: 0.0 for b in kept}
				for b, v in zip(run, line):
					i = np.searchsorted(kept, b)
					for k in {kept[max(i - 1, 0)], kept[min(i, len(kept) - 1)]}:
						lift[k] = max(lift[k], safe[b] - v)
				# a bearing lifted past the highest keeps its neighbours' own values instead
				over = {n for b in kept if lift[b] > 0 and safe[b] + lift[b] > high for n in (b - 1, b + 1) if n in safe and n in run} - keep
				if not over:
					break
				keep |= over
			out += [[b, min(high, float(math.ceil((safe[b] + lift[b]) * 2 - 1e-9) / 2))] for b in kept]
		run = []
	return out


def mount_clear(m, ship):
	# One mount's clear lines, [[bearing, lowest elevation]], the ship given without the mount's own moving parts
	pivot, trunnion = np.array(m["pivot"], float), np.array(m["trunnion"], float)
	out, right = compass(m["heading"])
	tilt = m.get("tilt", 0)
	spread = []
	for p in np.array(m["muzzles"], float):
		d = p - trunnion
		c, s = math.cos(math.radians(-tilt)), math.sin(math.radians(-tilt))
		ahead, over = d @ out, d[1]
		spread.append((float((p - pivot) @ right), ahead * c - over * s, ahead * s + over * c, float((trunnion - pivot) @ out), float(trunnion[1])))
	tubes = sorted({tuple(float(v) for v in np.round(q, 4)) for q in spread})
	low, high = (v + tilt for v in m["travel"]["elevation"])
	a, b = m["travel"]["train"]
	raw = {}
	for turned in range(math.ceil(a), math.floor(b) + 1):
		bearing = m["heading"] + turned
		raw[bearing] = lowest(ship, pivot, tubes, bearing, low, high)
	return wrapped(eased(raw, high))


def held(lines, cutouts):
	# A mount's clear lines, none lower than `least` from one bearing to another where something the ship as built does not have stands in its way:
	# an aircraft parked on her deck. A line stands at each end, so that the lines beside stay as they were
	out = {bearing: rest for bearing, *rest in lines}
	for c in cutouts:
		inside = sorted(b for b in out if c["from"] <= b <= c["to"])
		for end, beside in ((c["from"], inside[:1]), (c["to"], inside[-1:])):
			if beside:
				out.setdefault(end, list(out[beside[0]]))
		for b in out:
			if c["from"] <= b <= c["to"]:
				out[b][0] = max(out[b][0], float(c["least"]))
	return [[b, *out[b]] for b in sorted(out)]


def bodies(m, train, lifted, others, lines, fine=2.5):
	# Where a mount's body and barrels clear the ship as well, not only its rounds. m as mount_clear() takes it, with its `axis`; train, the triangles that
	# turn with it (what tilts on them given level); lifted, the triangles that tilt; others, the ship's about it; lines, what mount_clear() found.
	# Gives the lines again, [bearing, lowest] or [bearing, lowest, highest] where something stops it short of its travel's end, and how far it can train.
	# The ring it stands on is left out: what of the ship is no higher than what it touches as it rests, as far out as its own foot reaches. Needs Blender's own Python:
	# cleared() runs it there from any other
	from mathutils.bvhtree import BVHTree
	pivot, trunnion, axis = (np.array(m[k], float) for k in ("pivot", "trunnion", "axis"))
	tilt, (low, high), (first, last) = m.get("tilt", 0), m["travel"]["elevation"], m["travel"]["train"]
	solid = lambda t: BVHTree.FromPolygons(t.reshape(-1, 3).tolist(), [(i, i + 1, i + 2) for i in range(0, 3 * len(t), 3)])
	train, lifted = train - pivot, lifted - trunnion
	arm = trunnion - pivot
	span = max(np.linalg.norm(train.reshape(-1, 3), axis=1).max(), np.linalg.norm(lifted.reshape(-1, 3), axis=1).max() + np.linalg.norm(arm)) + 0.1
	near = others[np.maximum(others.min(1) - pivot, pivot - others.max(1)).max(1) < span] - pivot
	own = [(solid(t), t.min((0, 1)), t.max((0, 1))) for t in (train, lifted)]

	def about(way, degrees):
		# the turn about an axis by the right hand, as a matrix
		a, (x, y, z) = math.radians(degrees), way / np.linalg.norm(way)
		k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
		return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k

	def struck(part, t, e=None):
		# Which of the ship's triangles near a part meet it: the ship brought the other way about the part, which stays
		tree, floor, top = own[part]
		ship = near @ about(np.array([0, 1.0, 0]), t)
		if e is not None:
			ship = (ship - arm) @ about(axis, e)
		close = np.flatnonzero(((ship.min(1) <= top) & (ship.max(1) >= floor)).all(1))
		return close[sorted({j for _, j in tree.overlap(solid(ship[close]))})] if len(close) else close
	ring = near[struck(0, 0)]
	if len(ring):
		out, top = lambda t: np.hypot(t[..., 0], t[..., 2]), ring[..., 1].max()
		foot = np.append(out(ring), out(train)[np.abs(train[..., 1] - top) < 0.05]).max()   # a ring's bevelled rim lies past what a square foot touches until it turns
		near = near[(out(near).min(1) > foot + 0.02) | (near[..., 1].max(1) > top + 0.02)]
	free = lambda t, e: not len(struck(1, t, e))
	fire = [[(b - m["heading"] + 180) % 360 - 180, e - tilt] for b, e in lines]

	def span_at(t):
		# The longest run of elevations free at one bearing, of those it may stand at, in degrees from rest: endless where nothing of the ship ends it
		if len(struck(0, t)):
			return None
		least = max([low] + [e - max(0, abs((t - b + 180) % 360 - 180) - 5) for b, e in fire])
		tried = sorted({least, high, *(e for e in np.arange(math.ceil(least / 5) * 5, high, 5.0))})
		clear, runs = [free(t, e) for e in tried], []
		for i, ok in enumerate(clear):
			if ok and (not i or not clear[i - 1]):
				runs.append([i, i])
			elif ok:
				runs[-1][1] = i
		if not runs:
			return None
		a, b = max(runs, key=lambda r: tried[r[1]] - tried[r[0]])
		ends = [-math.inf, math.inf]
		for k, (i, j) in enumerate(((a, a - 1), (b, b + 1))):
			if 0 <= j < len(tried):
				good, bad = tried[i], tried[j]
				while abs(good - bad) > 0.25:
					middle = (good + bad) / 2
					good, bad = (middle, bad) if free(t, middle) else (good, middle)
				ends[k] = good + (MARGIN if k == 0 else -MARGIN)
		return ends if min(ends[1], high) - max(ends[0], least) > 5 else None
	turns = np.append(np.arange(first, last, fine), last)
	found = [span_at(t) for t in turns]
	middle = int(np.abs(turns).argmin())
	a = b = middle
	while a and found[a - 1]:
		a -= 1
	while b < len(turns) - 1 and found[b + 1]:
		b += 1
	reach = [float(turns[a]) + (fine if a else 0), float(turns[b]) - (fine if b < len(turns) - 1 else 0)]
	out = []
	for (t, _), (bearing, least) in zip(fire, lines):
		if not reach[0] <= t <= reach[1]:
			continue
		by = [found[i] for i in range(a, b + 1) if abs(turns[i] - t) <= 5]
		floor, top = max(f[0] for f in by), min(f[1] for f in by)
		floor = max(least, math.ceil((floor + tilt) * 2) / 2) if floor > -math.inf else least
		out.append([bearing, floor] + ([math.floor((top + tilt) * 2) / 2] if top < high else []))
	return out, reach


def cleared(jobs, places, folder=None):
	# bodies() for many mounts at once, in a Blender of its own: jobs are (m, which triangles are its train's, which tilt, lines), each a mask over places
	with tempfile.TemporaryDirectory(dir=folder) as scratch:
		given, made = Path(scratch, "given.pickle"), Path(scratch, "made.pickle")
		given.write_bytes(pickle.dumps((jobs, places)))
		subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", __file__, "--", str(given), str(made)], check=True, stdout=subprocess.DEVNULL)
		return pickle.loads(made.read_bytes())


def face_clear(centre, normal, ship, wide=0.0, high=89.0):
	# A fixed radar face's clear lines, over the bearings it looks along. wide: how many degrees to either side of each bearing to look as
	# well, so that a pole narrower than a degree is not passed between two. high: degrees up, above which nothing counts against it
	start = np.array(centre) + np.array(normal) * 0.05
	middle = math.degrees(math.atan2(-normal[2], normal[0]))
	raw = {}
	for turned in range(-85, 86):
		bearing = round(middle) + turned
		out, _ = compass(bearing)
		# the lowest direction that still leaves the face's front, by a few degrees
		level_, up = float(out @ normal), float(normal[1])
		reach = [e for e in np.arange(-30, 90.1, STEP) if level_ * math.cos(math.radians(e)) + up * math.sin(math.radians(e)) > 0.07]
		if reach and reach[0] <= high + 1:
			found = [lowest(ship, start, [(0.0, 0.0, 0.0, 0.0, start[1])], bearing + aside, float(reach[0]), high) for aside in sorted({-wide, 0.0, wide})]
			raw[bearing] = None if None in found else max(found)
	return wrapped(eased(raw))


def wrapped(clear):
	# By the ship's own bearings, -180 to 180, both ends given where a mount fires dead astern
	out = {}
	for b, e in clear:
		b = (b + 180) % 360 - 180
		out[b] = max(e, out.get(b, -90))
	if -180 in out:
		out[180] = out[-180]
	return [[b, out[b]] for b in sorted(out)]


# --- outlines -------------------------------------------------------------------

def level(places, y):
	# Triangles cut level: segments as (x, z)
	d = places[:, :, 1] - y
	cross = np.flatnonzero((d.min(1) < 0) & (d.max(1) >= 0))
	return crossing(d[cross], places[cross][:, :, (0, 2)])


def reach(cut, xs):
	# How far to port and to starboard a level cut reaches at each station, nan where there is none
	port, starboard = np.full(len(xs), np.nan), np.full(len(xs), np.nan)
	low, high = cut[:, :, 0].min(1), cut[:, :, 0].max(1)
	for i, x in enumerate(xs):
		s = cut[(low <= x + 1e-9) & (high >= x - 1e-9)]
		if not len(s):
			continue
		run = s[:, 1, 0] - s[:, 0, 0]
		upright = np.abs(run) <= 1e-9
		t = np.clip(np.where(upright, 0, (x - s[:, 0, 0]) / np.where(upright, 1, run)), 0, 1)
		at = np.concatenate([s[:, 0, 1] + (s[:, 1, 1] - s[:, 0, 1]) * t, s[upright][:, :, 1].ravel()])
		port[i], starboard[i] = at.min(), at.max()
	return port, starboard


def thinned(points, slack):
	# A line with the points that lie within `slack` of it left out
	if len(points) < 3:
		return list(points)
	a, b = np.array(points[0]), np.array(points[-1])
	way = (b - a) / max(np.linalg.norm(b - a), 1e-9)
	off = [abs((np.array(p) - a) @ (-way[1], way[0])) for p in points]
	k = int(np.argmax(off))
	if off[k] <= slack:
		return [points[0], points[-1]]
	return thinned(points[: k + 1], slack)[:-1] + thinned(points[k:], slack)


def outlines(cut, x0, x1, slack=0.12, station=0.25):
	# The outline of a level cut between two stations, one for each stretch where there is any of it, the starboard side first
	if not len(cut):
		return []
	x0, x1 = max(x0, float(cut[:, :, 0].min())), min(x1, float(cut[:, :, 0].max()))
	if x1 - x0 < 0.2:
		return []
	xs = np.unique(np.concatenate([np.arange(x0, x1, station), [x0 + 1e-3, x1 - 1e-3]]))
	port, starboard = reach(cut, xs)
	out, run = [], []
	for x, p, s in [*zip(xs, port, starboard), (None, np.nan, np.nan)]:
		if np.isfinite(p) and s - p > 0.1:
			run.append((float(min(max(x, x0), x1)), float(p), float(s)))
			continue
		if len(run) > 1 and run[-1][0] - run[0][0] > 0.2:
			ends = [(x0 if run[0][0] - x0 < 0.01 else run[0][0]), (x1 if x1 - run[-1][0] < 0.01 else run[-1][0])]
			sides = []
			for k in (2, 1):
				line = [list(q) for q in thinned([(q[0], q[k]) for q in run], slack)]
				line[0][0], line[-1][0] = ends
				sides.append(line)
			out.append(sides[0] + sides[1][::-1])
		run = []
	return out


def notched(outline, a, b, depth, ahead=0.3):
	# An outline with the shallow box behind a radar face, from a to b along one of its edges, cut out of it; and the box, from the panel's front
	a, b = np.array(a), np.array(b)
	best = None
	for i, (p, q) in enumerate(zip(outline, outline[1:] + outline[:1])):
		p, q = np.array(p), np.array(q)
		way, long_ = (q - p) / max(np.linalg.norm(q - p), 1e-9), np.linalg.norm(q - p)
		side = np.array([-way[1], way[0]])
		far = max(abs((a - p) @ side), abs((b - p) @ side))
		ta, tb = (a - p) @ way, (b - p) @ way
		if min(ta, tb) > -0.6 and max(ta, tb) < long_ + 0.6 and (best is None or far < best[0]):
			best = (far, i, p, way, side, sorted((float(np.clip(ta, 0.01, long_ - 0.01)), float(np.clip(tb, 0.01, long_ - 0.01)))))
	if best is None or best[0] > 0.5:
		return outline, None
	_, i, p, way, side, (t0, t1) = best
	inward = side if (np.mean(outline, axis=0) - p) @ side > 0 else -side
	c = [p + way * t0, p + way * t0 + inward * depth, p + way * t1 + inward * depth, p + way * t1]
	box = [p + way * t0 - inward * ahead, c[1], c[2], p + way * t1 - inward * ahead]
	return outline[: i + 1] + [list(map(float, q)) for q in c] + outline[i + 1:], [list(map(float, q)) for q in box]


def ring(x, z, radius, sides=8):
	return [[x + radius * math.cos(2 * math.pi * (i + 0.5) / sides), z + radius * math.sin(2 * math.pi * (i + 0.5) / sides)] for i in range(sides)]


def inside(outline, x, z):
	# Whether a place lies in an outline
	hit = False
	for (a, b), (c, d) in zip(outline, outline[1:] + outline[:1]):
		if (b > z) != (d > z) and x < a + (c - a) * (z - b) / (d - b):
			hit = not hit
	return hit


def shared(jobs, work, folder=None, workers=4):
	# work(job) for each, shared among forked workers
	place, kids = tempfile.mkdtemp(dir=folder), []
	try:
		for k in range(workers):
			sys.stdout.flush()
			kid = os.fork()
			if kid == 0:
				status = 1
				try:
					Path(place, str(k)).write_bytes(pickle.dumps({i: work(j) for i, j in enumerate(jobs) if i % workers == k}))
					status = 0
				except BaseException:
					import traceback
					traceback.print_exc()
					sys.stderr.flush()
				os._exit(status)
			kids.append(kid)
		if any([os.waitpid(kid, 0)[1] for kid in kids]):
			raise RuntimeError("a worker failed")
		found = {}
		for k in range(workers):
			found.update(pickle.loads(Path(place, str(k)).read_bytes()))
	finally:
		shutil.rmtree(place, ignore_errors=True)
	return [found[i] for i in range(len(jobs))]


if __name__ == "__main__":
	source, target = sys.argv[sys.argv.index("--") + 1:]
	jobs, places = pickle.loads(Path(source).read_bytes())
	Path(target).write_bytes(pickle.dumps(shared(jobs, lambda j: bodies(j[0], places[j[1]], places[j[2]], places[~(j[1] | j[2])], j[3]), str(Path(target).parent))))
