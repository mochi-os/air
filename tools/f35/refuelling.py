# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The refuelling probe of the F-35B and C (facts.json `refuelling`): its bay beside the cockpit, the door, the tube that swings and slides
# out, the brace and crank that hold it. Worked out to port and handed over in the mirror: the real one is to starboard. The arm is drawn
# as it stands out, where the photos measure it. In the measuring frame, inches. numpy only.
import numpy as np

import airframe
import doors
from solids import alike, angle, beam, box, eared, hose, mirrored, plate, rings, round_, tube, turning, unit

F = airframe.FACTS.get("refuelling")
if F:
	OUT = unit(F["facing"])        # the way the door faces
	FRAME = np.stack([[1.0, 0, 0], unit(np.cross(-OUT, [1.0, 0, 0])), -OUT])        # aft, up across the opening, in from the skin: the opening as doors.py sees one from below
	PIVOT, OPEN, ALONG = np.array(F["pivot"], float), unit(F["open"]), unit(np.array(F["shut"], float) - F["pivot"])
	AXIS = unit(np.cross(ALONG, OPEN))
	SWING = float(np.arccos(ALONG @ OPEN))
	DEEP = np.cross(OPEN, AXIS)        # from the tube toward the body, square to both
	DEEP = DEEP if (turning(AXIS, -SWING) @ DEEP) @ -OUT > 0 else -DEEP
	NOZZLE = unit(F["nozzle"]["way"])
STEPS = np.linspace(0, 1, 81)


def turned(p):
	return np.asarray(p, float) @ FRAME.T


def back(p):
	return np.asarray(p, float) @ FRAME


def on(along, deep=0.0, across=0.0):
	# A place by the tube as it stands out: along it from its pivot, toward the body from its middle, along the swing's axis
	return PIVOT + OPEN * along + DEEP * deep + AXIS * across


def lain(along, deep=0.0, across=0.0):
	# The same, by the tube as it lies shut
	return PIVOT + turning(AXIS, -SWING) @ (OPEN * along + DEEP * deep + AXIS * across)


ease = lambda v, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((v - a) / (b - a), 0, 1))
out_ = lambda v: ease(v, *F["motion"]["swing"])
slid = lambda v: ease(v, *F["motion"]["slide"])
ajar = lambda v: ease(v, *F["motion"]["door"])


def eye(p, v):
	# Where a place on the tube, given as it stands out, is at a drive
	return PIVOT + turning(AXIS, -SWING * (1 - out_(v))) @ (np.asarray(p, float) - PIVOT - OPEN * F["slide"] * (1 - slid(v)))


def outline():
	return turned(F["outline"])[:, :2]


def skin():
	# How far in the skin lies, by station and place across the opening: a function of both
	s = np.arange(70.0, 160.5, 0.5)
	h = airframe.hull(s)
	up = np.linspace(-1.4, 8.5, 60)
	rows = []
	for ring in h:
		q = turned(ring[(ring[:, 2] > 5) & (ring[:, 2] < 24.5) & (ring[:, 1] > 6)])
		some = np.argsort(q[:, 1])
		rows.append(np.interp(up, q[some, 1], q[some, 2]))
	rows = np.array(rows)
	def at(a, b):
		i = np.clip((np.asarray(a, float) - s[0]) * 2, 0, len(s) - 1.001)
		j = np.clip((np.asarray(b, float) - up[0]) / (up[1] - up[0]), 0, len(up) - 1.001)
		m, n = i.astype(int), j.astype(int)
		f, g = i - m, j - n
		return (rows[m, n] * (1 - f) + rows[m + 1, n] * f) * (1 - g) + (rows[m, n + 1] * (1 - f) + rows[m + 1, n + 1] * f) * g
	return at


def floor(s, up):
	# How far in the bay's floor lies, clear of the cockpit's side
	b = F["bay"]
	s, up = np.asarray(s, float), np.asarray(up, float)
	return np.minimum(skin()(s, np.full(s.shape, 3.0)) + np.interp(s, *np.array(b["floor"], float).T), (up * FRAME[1, 1] - np.interp(s, *np.array(b["inner"], float).T)) / -FRAME[2, 1])


def bay(left):
	# From the edge left in the skin: a lip, the white land the door's edge shuts on, a flange, walls out to the bay's own size and its floor. {finish: triangles}, in the opening's frame
	o, b = outline(), F["bay"]
	level, ledge = skin(), b["ledge"]
	left = left[doors.beside(left, o, 4.0)]
	at, n = doors.rim(left, o), doors.normals(left)
	i, j = at[:, 0], at[:, 1]
	k = (j + 1) % 3
	p, q = left[i, j], left[i, k]
	made = {"skin": [doors.strip(q, p, p - n[i, j] * ledge / 2, q - n[i, k] * ledge / 2)], "white": []}
	down = lambda v, by: np.stack([v[:, 0], v[:, 1], level(v[:, 0], v[:, 1]) + by], 1)
	made["white"].append(doors.strip(q - n[i, k] * ledge / 2, p - n[i, j] * ledge / 2, down(p, ledge), down(q, ledge)))
	draw = np.where(o[:, 0] > 134.5, b["close"], np.where(o[:, 1] > 4, b["upper"], b["land"]))        # narrower aft, where the tube comes out close over the edge
	small = o + (doors.shrunk(o, 1.0) - o) * draw[:, None]
	parted = lambda ring: np.concatenate([a + (c - a) * np.linspace(0, 1, max(2, int(np.hypot(*(d - e)) / 2)), endpoint=False)[:, None] for a, c, e, d in zip(ring, np.roll(ring, -1, 0), o, np.roll(o, -1, 0))])
	fine, share = parted(o), parted(small)
	quadded = lambda a, c: doors.strip(a, np.roll(a, -1, 0), np.roll(c, -1, 0), c)
	shelf = quadded(down(fine, ledge), down(share, ledge))
	made["white"].append(np.where((np.cross(shelf[:, 1] - shelf[:, 0], shelf[:, 2] - shelf[:, 0])[:, 2] > 0)[:, None, None], shelf[:, ::-1], shelf))
	flange = down(share, np.where(share[:, 1] > 4, 0.3, np.interp(share[:, 0], *np.array(b["flange"], float).T)))
	# the walls: aft they run on under the skin, and below they fall back under the ledge
	wide = fine.copy()
	aft = np.clip((fine[:, 0] - 122) / 8, 0, 1) * (fine[:, 0] > o[np.array(F["low"]), 0].max() - 2)
	wide[:, 0] = np.where(aft > 0.5, b["aft"], wide[:, 0])
	middle = o[:, 1].mean()
	wide[:, 1] = np.where(fine[:, 1] < middle, fine[:, 1] - b["under"], fine[:, 1])
	foot = np.c_[wide[:, 0], np.where(fine[:, 1] > middle, fine[:, 1] - b["over"], fine[:, 1])]        # drawn in again below, over the nose wheel's well
	roof = np.where(aft[:, None] > 0.5, down(wide, 0.6), flange)
	c, e = np.c_[wide, level(wide[:, 0], np.full(len(wide), 3.0)) + 4.0], np.c_[foot, floor(*foot.T)]
	lying = turned(np.array([lain((PIVOT[0] - v) / -ALONG[0]) for v in np.linspace(80, 150, 36)]))
	round_ = np.concatenate([quadded(down(share, ledge), flange), quadded(flange, roof), quadded(roof, c), quadded(c, e)])
	made["white"] += [alike(round_, facing(round_, lying)), facing(e[eared(e[:, :2])], lying)]
	kept = lambda t: t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-6]
	return {f: kept(np.concatenate(v)) for f, v in made.items()}


def facing(t, places):
	# Faces turned to look at the nearest of some places
	m, n = t.mean(1), np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	to = places[np.linalg.norm(m[:, None] - places, axis=2).argmin(1)] - m
	return np.where(((n * to).sum(1) < 0)[:, None, None], t[:, ::-1], t)


def opened(hull):
	# The port hull with the opening cut in it: (hull, the bay {finish: triangles}, the door's items)
	o = outline()
	left, piece = doors.cut(turned(hull), o)
	walls = {f: back(t) for f, t in bay(left).items()}
	d = F["door"]        # a plate that shuts on the land, a pan inside it that hangs in the opening
	plate_ = doors.door(piece, o, d["plate"], d["plate"] / 2, 0.05)
	pan = doors.door(doors.cut(turned(hull), doors.shrunk(o, d["pan"]))[1], doors.shrunk(o, d["pan"]), d["thick"], d["plate"] / 2)
	return back(left), walls, [(back(plate_["skin"]), "skin"), (back(np.concatenate([plate_["white"], pan["white"]])), "lining")]


def swept(middles, sizes, n=24):
	# A round member along places, its size changing
	p, d = np.asarray(middles, float), np.gradient(np.asarray(middles, float), axis=0)
	d /= np.linalg.norm(d, axis=1)[:, None]
	a, t, rows = AXIS, np.linspace(0, 2 * np.pi, n, endpoint=False), []
	for c, u, r in zip(p, d, sizes):
		a = unit(a - (a @ u) * u)
		rows.append(c + r * (np.cos(t)[:, None] * a + np.sin(t)[:, None] * np.cross(u, a)))
	return rings(rows)


def met(a, one, b, two, near):
	# Where two members meet, `one` long from a and `two` from b: of the two places square to the axis the nearer one
	d = (a - b) - ((a - b) @ AXIS) * AXIS
	far = np.linalg.norm(d)
	along = (two**2 + far**2 - one**2) / (2 * far)
	if abs(along) > two:
		raise ValueError(f"members of {one:.2f} and {two:.2f} cannot meet across {far:.2f}")
	side = np.cross(AXIS, d / far) * np.sqrt(two**2 - along**2)
	return min((b + d / far * along + side, b + d / far * along - side), key=lambda q: np.linalg.norm(q - near))


def pins():
	b = F["brace"]
	return on(*b["eye"]), on(*b["knee"]), lain(*b["pin"])


def cranked():
	# The horn's end, the crank's pin and what it turns on
	pin = np.array(F["crank"]["pin"], float)
	return on(*F["brace"]["horn"][-1]), on(*pin), lain(*F["crank"]["pivot"], pin[2])


def channel(a, b, gap, thick, line, web):
	# A member between two pins, open forward: two cheeks to an outline [(from a, half its depth), ...] and a web along their rear edges
	u = unit(b - a)
	w = unit(np.cross(AXIS, u))
	w = w if w @ OPEN > 0 else -w
	ring = line + [(x, -y) for x, y in line[::-1]]
	cheeks = [plate(a + AXIS * (gap + thick / 2) * s, u, w, ring, thick, bevel=0.07) for s in (-1, 1)]
	inside = []
	deep = 0.18 - float(min(np.interp(web, *np.array(line).T)))
	for x0, x1 in [web]:
		inside.append(box(a + u * (x0 + x1) / 2 + w * deep, u, AXIS, (x1 - x0, 2 * gap + 0.1, 0.36), 0.05))
	for x in web:        # the web turns up into an end wall
		inside.append(box(a + u * x - w * 0.15, w, AXIS, (-2 * deep * 0.72, 2 * gap + 0.1, 0.32), 0.05))
	return cheeks + inside, u, w


def nodes():
	# {node: [(triangles, finish), ...]}: the arm as it stands out, the door shut
	out = {}
	r, bend, elbow = F["radius"], F["nozzle"]["bend"], F["nozzle"]["elbow"]
	corner = on(elbow)
	t = np.linspace(0, 1, 9)[:, None]
	arc = (1 - t) ** 2 * (corner - OPEN * bend) + 2 * t * (1 - t) * corner + t**2 * (corner + NOZZLE * bend)
	fore = F["nozzle"]["tip"]
	rows = [(on(F["sleeve"]), r - 0.12), (on(F["sleeve"] + 0.12), r), *((c, r + (1.3 - r) * v) for c, v in zip(arc, t[:, 0]))]
	stem = swept([p for p, _ in rows], [v for _, v in rows], 32)
	tip = round_(corner + NOZZLE * bend, NOZZLE, [(-0.05, 1.3), (0, 1.55), (0.7, 1.55), (0.8, 1.32), (fore - bend - 4.4, 1.32), (fore - bend - 4.1, 1.12), (fore - bend - 3.5, 1.12), (fore - bend - 3.2, 1.36), (fore - bend - 1.5, 1.36), (fore - bend - 0.8, 1.15), (fore - bend - 0.25, 0.8), (fore - bend, 0.35), (fore - bend, 0)], 32)
	a, k, top = pins()
	at = F["brace"]["eye"][0]
	collar = round_(on(at - 3.0), OPEN, [(0, r - 0.05), (0, r + 0.2), (0.2, r + 0.3), (5.6, r + 0.3), (5.8, r + 0.2), (5.8, r - 0.05)], 32)
	lug = beam(on(at, 0.9), on(at, F["brace"]["eye"][1] + 1.0), AXIS, [(0, 1.9, 3.8), (0.4, 1.9, 2.3), (1, 1.9, 1.5)], 0.25)
	out["probe"] = [(np.concatenate([stem, collar, lug]), "coat"), (tip, "steel"), (np.concatenate([tube(a - AXIS * 1.95, a + AXIS * 1.95, 0.36, bevel=0.08), tube(a - AXIS * 2.15, a - AXIS * 1.9, 0.7, bevel=0.08)]), "steel")]

	root = tube(PIVOT - AXIS * 2.6, PIVOT + AXIS * 2.6, 1.25, bevel=0.15)
	out["probe_arm"] = [(np.concatenate([round_(on(-1.6), OPEN, [(0, 1.1), (0.3, 1.5), (1.2, 1.5), (1.5, r - 0.2), (F["sleeve"] + 3.6, r - 0.2)], 32), root]), "red")]

	# the brace: the lower member's fork on the tube's lug, the upper one's cheeks outside it at the knee
	long = np.linalg.norm(k - a)
	lower, _, _ = channel(a, k, 0.8, 0.4, [(-1.0, 0.45), (-0.6, 0.95), (1.0, 1.15), (long - 1.0, 1.15), (long + 0.6, 0.95), (long + 1.0, 0.45)], (1.6, long - 1.3))
	out["probe_brace"] = [(np.concatenate(lower), "red")]
	long = np.linalg.norm(k - top)
	upper, u, w = channel(top, k, 1.25, 0.48, [(-1.0, 0.45), (-0.6, 0.95), (3.0, 1.35), (8.0, 1.3), (9.3, 0.9), (12.0, 0.9), (13.3, 1.3), (long - 2.0, 1.25), (long + 0.7, 1.15), (long + 1.2, 0.5)], (2.2, long - 2.4))
	horn = [on(*p) for p in F["brace"]["horn"]]
	bow = swept(horn, [0.75, 0.7, 0.62, 0.6], 16)
	hubs = [tube(top - AXIS * 1.3, top + AXIS * 1.3, 0.95, bevel=0.1), tube(k - AXIS * 1.95, k + AXIS * 1.95, 0.85, bevel=0.1), tube(horn[-1] - AXIS * 0.55, horn[-1] + AXIS * 0.55, 0.62, bevel=0.08)]
	lamp, way = on(*F["lamp"]["place"]), unit(F["lamp"]["way"])
	across = unit(np.cross(way, AXIS))
	shell = [round_(lamp - way * 1.0, way, [(0, 0), (0, 0.8), (0.8, 0.82), (0.8, 0.88), (1.05, 0.88), (1.05, 0.66)], 28)]
	ears = [tube(lamp + c - way * 0.3, lamp + c + way * 0.08, 0.22, bevel=0.05, n=10) for t in np.radians([90, 210, 330]) for c in [1.0 * (np.cos(t) * across + np.sin(t) * np.cross(way, across))]]
	out["probe_brace_upper"] = [(np.concatenate([*upper, bow, *hubs, box(lamp - way * 1.0, u, AXIS, (2.4, 2.6, 0.5), 0.08)]), "red"), (np.concatenate([tube(p - AXIS * h, p + AXIS * h, g, bevel=0.08) for p, h, g in ((k, 2.2, 0.45), (top, 2.1, 0.7), (horn[-1], 0.75, 0.28))]), "steel"), (np.concatenate(shell + ears), "white"), (round_(lamp - way * 0.2, way, [(0, 0.68), (0.1, 0.45), (0.15, 0)], 24), "chrome")]

	# the short link from the horn and the crank it goes to
	end, pin, pivot = cranked()
	v = unit(end - pin)
	long = np.linalg.norm(end - pin)
	out["probe_link"] = [(np.concatenate([tube(pin + v * 1.2, end - v * 0.4, 0.33), tube(end - AXIS * 0.3, end + AXIS * 0.3, 0.55, bevel=0.06)]), "red"), (np.concatenate([tube(pin - AXIS * 0.35, pin + AXIS * 0.35, 0.55, bevel=0.06), tube(pin + v * 0.3, pin + v * 1.7, 0.42, bevel=0.06, n=6)]), "steel")]
	u, far = unit(pin - pivot), np.linalg.norm(pin - pivot)
	w = unit(np.cross(AXIS, u))
	arms = [plate(pivot + AXIS * 0.6 * s, u, w, [(-1.3, -0.6), (-0.8, -1.3), (0.8, -1.5), (far - 0.6, -0.75), (far + 0.35, -0.5), (far + 0.5, 0), (far + 0.35, 0.5), (far - 0.6, 0.75), (0.8, 1.5), (-0.8, 1.3), (-1.3, 0.6)], 0.34, bevel=0.06) for s in (-1, 1)]
	out["probe_crank"] = [(np.concatenate([*arms, box(pivot + u * far * 0.4, u, w, (far * 0.45, 1.6, 0.9), 0.05), tube(pivot - AXIS * 0.9, pivot + AXIS * 0.9, 0.9, bevel=0.08)]), "red"), (tube(pin - AXIS * 0.95, pin + AXIS * 0.8, 0.3, bevel=0.05), "steel")]
	return out


def fixed():
	# What stands still in the bay: the pivot's and the brace's bearings, the ram's cradle, frames across the floor and pipes
	low = lambda s, up, by: back([s, up, float(floor(s, up)) - by])
	white, dark = [], []
	_, _, top = pins()
	for p, gap, broad in ((PIVOT, 2.0, 3.2), (top, 1.75, 3.0)):
		s, up, depth = turned(p)
		for side in (-1, 1):
			a, c = p + AXIS * gap * side, low(s, up, 0.7) + AXIS * gap * side
			c = c - AXIS * ((c - p) @ AXIS - gap * side)
			white.append(beam(p + AXIS * gap * side - unit(c - a) * 1.3, c, OPEN, [(0, 1.6, 0.5), (0.25, 2.7, 0.55), (1, broad + 0.8, 0.55)], 0.12))
	_, pin, pivot = cranked()
	s, up, depth = turned(pivot)
	for side in (-1, 1):        # the crank's cradle
		white.append(beam(pivot + AXIS * 1.12 * side - DEEP * 1.0, pivot + AXIS * 1.12 * side + (low(s, up, 0.7) - pivot), OPEN, [(0, 1.5, 0.3), (0.4, 2.6, 0.32), (1, 3.6, 0.32)], 0.08))
	ring = np.array([on(*q) for q in F["crank"]["casting"]])        # the casting: a pocketed wedge, its plate toward the crank with a raised edge
	u = unit(ring[3] - ring[0])
	n = unit(np.cross(u, ring[1] - ring[0]))
	n = n if n @ AXIS < 0 else -n
	w = np.cross(n, u)
	flat = np.array([[(q - ring[0]) @ u, (q - ring[0]) @ w] for q in ring])
	small = flat.mean(0) + (flat - flat.mean(0)) * 0.72
	casting = [plate(ring[0] - n * 0.8, u, w, flat, 0.4, bevel=0.06)] + [beam(ring[i] - n * 0.3, ring[(i + 1) % 4] - n * 0.3, n, [(0, 0.4, 1.3), (1, 0.4, 1.3)], 0.06) for i in range(4)] + [plate(ring[0] - n * 1.4, u, w, small, 1.0, bevel=0.1)]
	for s in F["bay"]["frames"]:
		a, c = low(s, 0.6, 0.4), low(s, 4.4, 0.4)
		white.append(beam(a, c, [1.0, 0, 0], [(0, 0.35, 2.0), (1, 0.35, 1.2)], 0.05))
	for line, thick in F["bay"]["pipes"]:
		dark.append(hose([low(s, up, by) for s, up, by in line], thick))
	return [(np.concatenate(white), "white"), (np.concatenate(casting), "red"), (np.concatenate(dark), "hose")]


def lid(items):
	# The door's own: ribs across its inner face, the arms it hangs on and the link that swings it
	level, d = skin(), F["door"]
	inward = lambda s, up, deep: back([s, up, float(level(s, up)) + deep])
	thick, ribs = d["thick"], []
	o = outline()
	for s in d["ribs"]:
		up = [q for a, c in zip(o, np.roll(o, -1, 0)) if (a[0] > s) != (c[0] > s) for q in [a[1] + (c[1] - a[1]) * (s - a[0]) / (c[0] - a[0])]]
		a, c = inward(s, min(up) + 1.6, thick + 0.1), inward(s, max(up) - 0.7, thick + 0.1)
		ribs.append(beam(a, c, [1.0, 0, 0], [(0, 0.25, 0.7), (1, 0.25, 0.7)], 0.05))
	place, way = turned(d["hinge"]), turned(unit(d["axis"]))
	pinned = lambda up: place + way * (up - place[1]) / way[1]
	rear = lambda up: max(a[0] + (c[0] - a[0]) * (up - a[1]) / (c[1] - a[1]) for a, c in zip(o, np.roll(o, -1, 0)) if (a[1] > up) != (c[1] > up))
	arms = []
	for up in d["arms"]:        # each a goose neck: under the opening's rear edge with room for the edge's sweep as the door swings
		h, e = pinned(up), rear(up + 0.4)
		clear = np.hypot(h[0] - e, h[2] - float(level(e, up))) + 1.9
		arc = [back([h[0] - far * np.cos(t), up, h[2] + far * np.sin(t)]) for t, far in ((np.radians(a), clear) for a in (-12, 2, 14, 23))]
		arms.append(hose([inward(h[0] - clear - 2.4, up, thick), inward(h[0] - clear - 0.8, up, thick + 0.3), *arc, back(h)], 0.26, n=10))
	pin = back([pinned(d["arms"][0] - 0.5), pinned(d["arms"][-1] + 0.5)])
	a, c = inward(*d["link"]["foot"]), inward(*d["link"]["eye"])
	rod = [tube(a, a + (c - a) * 0.5, 0.3), box(a, unit(c - a), [1.0, 0, 0], (0.7, 1.6, 1.1), 0.1)]
	fork = beam(a + (c - a) * 0.45, c, [1.0, 0, 0], [(0, 0.7, 0.6), (0.2, 1.2, 0.8), (1, 1.3, 0.85)], 0.2)
	return items + [(np.concatenate([*ribs, *arms, tube(pin[0], pin[1], 0.35)]), "lining"), (np.concatenate(rod), "steel"), (fork, "white")]


def rig():
	# {joint: (place, axis, amount(drive) from the pose drawn, parent, motion)}, to port
	a, k, top = pins()
	end, pin, pivot = cranked()
	d = F["door"]
	wide = np.radians(d["open"])
	size = lambda p, q: float(np.linalg.norm(p - q))
	turns = {n: [] for n in ("upper", "lower", "crank", "link")}
	last, held = k, pin
	for v in STEPS[::-1]:        # from where the photos show it, back into the bay
		q = eye(a, v)
		last = met(q, size(a, k), top, size(k, top), last)
		turns["upper"].append(angle(k - top, last - top, AXIS))
		turns["lower"].append(angle(a - k, q - last, AXIS))
		e = top + turning(AXIS, turns["upper"][-1]) @ (end - top)
		held = met(e, size(end, pin), pivot, size(pin, pivot), held)
		turns["crank"].append(angle(pin - pivot, held - pivot, AXIS))
		turns["link"].append(angle(end - pin, e - held, AXIS))
	turns = {n: np.unwrap(t)[::-1] for n, t in turns.items()}
	kept = lambda values: lambda v, values=values: float(np.interp(v, STEPS, values))
	return {
		"probe_door": (np.array(d["hinge"], float), unit(d["axis"]), lambda v: wide * float(ajar(v)), None, "rotate"),
		"probe_arm": (PIVOT, AXIS, lambda v: -SWING * (1 - float(out_(v))), None, "rotate"),
		"probe": (corner_(), OPEN, lambda v: -F["slide"] * (1 - float(slid(v))), "probe_arm", "slide"),
		"probe_brace_upper": (top, AXIS, kept(turns["upper"]), None, "rotate"),
		"probe_brace": (k, AXIS, kept(turns["lower"] - turns["upper"]), "probe_brace_upper", "rotate"),
		"probe_crank": (pivot, AXIS, kept(turns["crank"]), None, "rotate"),
		"probe_link": (pin, AXIS, kept(turns["link"] - turns["crank"]), "probe_crank", "rotate"),
	}


def corner_():
	return on(F["nozzle"]["elbow"])


def tip():
	# The probe's end as it stands out, to starboard: what a drogue takes
	return (corner_() + NOZZLE * F["nozzle"]["tip"]) * [1, -1, 1]


def join(r):
	flip = np.array([1.0, -1, 1])
	for name, (place, axis, amount, parent, motion) in rig().items():
		r.add(name, place * flip, axis * flip if motion == "slide" else -axis * flip, "probe", amount, parent, motion, STEPS)


def drawn():
	# Everything that moves, handed over to starboard, the arm still standing out
	return {n: [(mirrored(t), f) for t, f in v] for n, v in nodes().items()}
