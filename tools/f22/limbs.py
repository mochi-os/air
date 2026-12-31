# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the undercarriage and the bays are made of: struts, plates, links,
# jacks, wheels, doors taken out of the skin and the wells behind them. After
# the Rafale's gear.py; inches, in exterior.py's frame (aft, starboard, up).
import numpy as np

import mesh
import rig

SKIN = ("paint",)


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


class Skin:
	# A part's faces, asked where a line meets them
	def __init__(self, part, finishes=SKIN):
		t, f = mesh.triangles(part)
		self.t = t[np.array([finishes is None or k in finishes for k in f])]

	def meet(self, points, way):
		# Where lines from `points` along `way` first meet the skin (nan where they miss), and the skin's normal there, against the line
		p, way = np.asarray(points, float).reshape(-1, 3), unit(way)
		u = unit(np.cross(way, np.eye(3)[np.argmin(np.abs(way))]))
		v = np.cross(way, u)
		flat = np.stack([self.t @ u, self.t @ v], -1)
		a, b, c = flat[:, 0], flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
		area = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]
		area = np.where(np.abs(area) < 1e-9, np.nan, area)
		deep = self.t @ way
		out, normal = np.full((len(p), 3), np.nan), np.zeros((len(p), 3))
		for i, q in enumerate(np.stack([p @ u, p @ v], -1)):
			d = q - a
			x, y = (d[:, 0] * c[:, 1] - d[:, 1] * c[:, 0]) / area, (b[:, 0] * d[:, 1] - b[:, 1] * d[:, 0]) / area
			far = deep[:, 0] + (deep[:, 1] - deep[:, 0]) * x + (deep[:, 2] - deep[:, 0]) * y - p[i] @ way
			with np.errstate(invalid="ignore"):
				hit = np.flatnonzero((x >= -1e-6) & (y >= -1e-6) & (x + y <= 1 + 1e-6) & (far > -1e-6))
			if len(hit):
				k = hit[np.argmin(far[hit])]
				out[i] = p[i] + way * far[k]
				n = unit(np.cross(self.t[k, 1] - self.t[k, 0], self.t[k, 2] - self.t[k, 0]))
				normal[i] = n * (-1 if n @ way > 0 else 1)
		return out, normal


# --- plates and struts --------------------------------------------------------------------------
def web(m, node, name, line, normal, thick, finish="gear"):
	# A flat plate of any outline
	line, normal = np.asarray(line, float), unit(normal)
	m.loft(node, name, np.array([line - normal * thick / 2, line + normal * thick / 2]), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", line - normal * thick / 2, finish, line.mean(0))
	m.cap(node, f"{name}.b", line + normal * thick / 2, finish, line.mean(0))


def shackle(m, node, name, a, b, wide, thick, axis, finish="gear"):
	# A flat plate round two pins, half-round at each end, `wide` across (at each pin, if two) and `thick` along the pins' axis
	a, b, axis = np.asarray(a, float), np.asarray(b, float), unit(axis)
	first, last = wide if isinstance(wide, (tuple, list)) else (wide, wide)
	along = unit(b - a)
	up = np.cross(axis, along)
	t = np.linspace(-np.pi / 2, np.pi / 2, 9)
	line = np.vstack([b + last / 2 * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up), a - first / 2 * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up)])
	web(m, node, name, line, axis, thick, finish)


def beam(m, node, name, a, b, high, wide, axis, finish="gear", groove=0.26):
	# A strut with a groove down each face, from a to b: `high` across the plane its pins turn in, `wide` along their axis
	a, b, axis = np.asarray(a, float), np.asarray(b, float), unit(axis)
	along = unit(b - a)
	up = np.cross(axis, along)
	h, w, g, d = high / 2, wide / 2, 0.36, groove
	line = np.array([(-1, -1), (-1, -g), (d - 1, -g), (d - 1, g), (-1, g), (-1, 1), (-g, 1), (-g, 1 - d), (g, 1 - d), (g, 1), (1, 1), (1, g), (1 - d, g), (1 - d, -g), (1, -g), (1, -1), (g, -1), (g, d - 1), (-g, d - 1), (-g, -1)]) * [h, w]
	ring = lambda p: p + line[:, :1] * up + line[:, 1:] * axis
	m.loft(node, name, np.array([ring(a), ring(b)]), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", ring(a), finish, b)
	m.cap(node, f"{name}.b", ring(b), finish, a)


def bar(m, node, name, line, across, sizes, finish="gear", bevel=0.18, copy=0):
	# A bevelled bar along a line of points: `sizes` its (width along `across`, depth) at each
	line, across = np.asarray(line, float), unit(across)
	rows = []
	for i, (p, (w, d)) in enumerate(zip(line, sizes)):
		along = unit(line[min(i + 1, len(line) - 1)] - line[max(i - 1, 0)])
		side = unit(across - along * (across @ along))
		up = np.cross(along, side)
		b = min(bevel, w * 0.3, d * 0.3)
		rows.append([p + side * x + up * y for x, y in ((w / 2, d / 2 - b), (w / 2 - b, d / 2), (b - w / 2, d / 2), (-w / 2, d / 2 - b), (-w / 2, b - d / 2), (b - w / 2, -d / 2), (w / 2 - b, -d / 2), (w / 2, b - d / 2))])
	m.solid(node, name, np.array(rows), finish, copy=copy, smooth=False)


def curve(points, count=6):
	# A smooth line through points
	p = np.asarray(points, float)
	p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	t = np.linspace(0, 1, count, endpoint=False)[:, None]
	rows = [0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3) for a, b, c, d in zip(p, p[1:], p[2:], p[3:])]
	return np.vstack([*rows, p[-2:-1]])


# --- mechanisms ---------------------------------------------------------------------------------
def folding(joints, leg, ends, bend, axis, first, second):
	# Keys for a stay's two links: `ends` its pins on the airframe and on the leg with the leg down; the links stay in the plane square to `axis`
	a, b, axis = np.asarray(ends[0], float), np.asarray(ends[1], float), unit(axis)
	joint = joints[leg]
	keys, pin = joint["keys"], np.asarray(joint["at"], float)
	down = keys[-1][1]
	knee = rig.elbow(a, b, first, second, axis, bend)
	u, v = knee - a, b - knee
	turn = lambda p, q: float(np.arctan2(np.cross(p, q) @ axis, p @ q - (p @ axis) * (q @ axis)))
	rows, lower = [], []
	for t, out in keys:
		there = pin + rig.turning(joint["axis"], out - down) @ (b - pin)
		k = rig.elbow(a, there, first, second, axis, bend)
		rows.append([t, turn(u, k - a)])
		lower.append([t, turn(v, there - k)])
	for q in (rows, lower):
		angles = np.unwrap([x[1] for x in q])
		for x, value in zip(q, angles - angles[-1]):
			x[1] = round(float(value), 5)
	return knee, rows, [[t, round(l - w, 5)] for (t, l), (_, w) in zip(lower, rows)]


def jack(m, name, leg, foot, pin, axis, drive, body, thick, thin):
	# A jack from a foot on the airframe to a pin on a part drawn at 1: its body turns about the foot, its rod slides
	joint = m.joints[leg]
	foot, pin, axis = np.asarray(foot, float), np.asarray(pin, float), unit(axis)
	hinge, down = np.asarray(joint["at"], float), joint["keys"][-1][1]
	first = pin - foot
	keys, slid = [], []
	for t, out in joint["keys"]:
		v = hinge + rig.turning(joint["axis"], out - down) @ (pin - hinge) - foot
		keys.append([t, round(float(np.arctan2(np.cross(first, v) @ axis, first @ v)), 5)])
		slid.append([t, round(float(np.linalg.norm(v) - np.linalg.norm(first)), 4)])
	shortest = float(np.linalg.norm(first)) + min(v for _, v in slid)
	body = min(body, shortest - 1.0)
	one = m.joint(f"{name}_jack", foot, None, "rotate", axis, drive, keys, built=1.0)
	way = unit(first)
	two = m.joint(f"{name}_jack_rod", foot, one, "slide", way, drive, slid, built=1.0)
	m.tube(one, f"{name}.jack", [foot - way * 1.5, foot + way * 0.8, foot + way * (body - 0.9), foot + way * (body - 0.8), foot + way * body], [thick * 0.8, thick, thick, thick * 1.2, thick * 1.2], "gear", columns=18)
	m.tube(two, f"{name}.jack.rod", [pin - way * (shortest - 1.2), pin], thin, "oleo", columns=16)
	m.tube(two, f"{name}.jack.eye", [pin - axis * 1.6, pin + axis * 1.6], thin * 1.6, "gear", columns=14)


def links(m, name, above, slide, a, b, first, second, axis, bend, along, stroke, drive):
	# A pair of torque links between the fixed leg and what slides in it; the drive in metres of lift. Gives the joints and the knee as drawn
	axis = unit(axis)
	knee = rig.elbow(a, b, first, second, axis, bend)
	turn = lambda p, q: float(np.arctan2(np.cross(p, q) @ axis, p @ q))
	upper, lower = [], []
	for lift in np.linspace(0, stroke, 9):
		there = b - along * lift
		k = rig.elbow(a, there, first, second, axis, bend)
		upper.append([round(lift * 0.0254, 6), round(turn(knee - a, k - a), 5)])
		lower.append([round(lift * 0.0254, 6), round(turn(b - knee, there - k), 5)])
	one = m.joint(f"{name}_link_upper", a, above, "rotate", axis, drive, upper)
	two = m.joint(f"{name}_link_lower", b, slide, "rotate", axis, drive, lower)
	return one, two, knee


def shut(turn, by=0.16, count=13):
	# Keys for a door the gear passes through: open over the drive's first share, shut again over its last
	t = np.linspace(0, 1, count)
	ease = t * t * (3 - 2 * t)
	return [[round(float(a * by), 5), round(float(turn * e), 6)] for a, e in zip(t, ease)] + [[round(float(1 - by + a * by), 5), round(float(turn * (1 - e)), 6)] for a, e in zip(t, ease)]


# --- wheels -------------------------------------------------------------------------------------
def tyre(m, node, middle, radius, width, rim, name, grooves=(-0.42, -0.14, 0.14, 0.42), columns=48):
	# A tyre about a level axle: round shoulders, grooves round its tread at shares of its half width
	w, r = width / 2, radius
	tread = [(k + d, r - deep) for k in grooves for d, deep in ((-0.035, 0), (-0.025, 0.24), (0.025, 0.24), (0.035, 0))]
	profile = [(-0.62, rim), (-0.80, rim + 0.4), (-0.97, rim + (r - rim) * 0.36), (-1.0, rim + (r - rim) * 0.58), (-0.93, rim + (r - rim) * 0.80), (-0.76, r - 0.32), (-0.58, r - 0.04), *tread, (0.58, r - 0.04), (0.76, r - 0.32), (0.93, rim + (r - rim) * 0.80), (1.0, rim + (r - rim) * 0.58), (0.97, rim + (r - rim) * 0.36), (0.80, rim + 0.4), (0.62, rim)]
	m.loft(node, f"{name}.tyre", [ring(middle, y * w, q, columns) for y, q in profile], "tyre", closed=True)


def ring(middle, y, radius, columns=48):
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	return np.stack([middle[0] + radius * np.sin(a), np.full(columns, middle[1] + y), middle[2] + radius * np.cos(a)], -1)


def disc(m, node, name, middle, side, line, finish, columns=48):
	# A wheel's face turned about its axle: line of (out from the wheel's middle plane, radius), ending near the axle
	m.loft(node, name, [ring(middle, side * y, q, columns) for y, q in line], finish, closed=True, facing=(0, side, 0))


# --- openings -----------------------------------------------------------------------------------
def plan(v):
	return np.asarray(v)[:, :2]


def opened(m, node, outline, name, chosen, project=plan, depth=0.5, inside="bay", source="airframe"):
	# Takes an outline out of the skin as a door of its own. A hollow outline comes as several that bulge everywhere
	outlines = [outline] if np.ndim(outline[0][0]) == 0 else outline
	piece = None
	for q in outlines:
		cut = mesh.cut(m.part(source), np.asarray(q, float), project, chosen, spare=len(outlines) > 1)
		if piece is None:
			piece = cut
		else:
			mesh.merge(piece, cut)
	mesh.plate(piece, name, depth, inside, "paint" if inside == "bay" else inside)      # grey rims, the white inside them (dvids8333942)
	mesh.merge(m.part(node), piece)
	return piece


def outset(line, by=0.15):
	# A closed line in plan, moved outward: a bay's walls stand that far behind the edge of the hole, clear of the shut door
	p = np.asarray(line, float)[:, :2]
	along = np.roll(p, -1, 0) - p
	along /= np.linalg.norm(along, axis=1)[:, None]
	turn = np.sign((p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]).sum())
	out = np.stack([along[:, 1], -along[:, 0]], -1) * turn
	both = out + np.roll(out, 1, 0)
	return p + both * (by / np.maximum((both * out).sum(1), 0.5))[:, None]


def well(m, name, foot, top, finish="bay", inward=None, copy=0, lip=None):
	# A bay's walls from a line on the skin up to a line of as many points, and its roof. lip: where they start, if below that line
	foot, top = np.asarray(foot, float), np.asarray(top, float)
	middle = (foot.mean(0) + top.mean(0)) / 2
	if lip is not None:
		m.loft("airframe", f"{name}.rim", np.array([lip, foot]), "paint", closed=True, inside=middle, inward=True, smooth=False, copy=copy)      # white here would shine out of the shut door's seam
	m.loft("airframe", f"{name}.walls", np.array([foot, foot + (top - foot) * 0.5, top]), finish, closed=True, inside=middle, inward=True, smooth=False, copy=copy)
	m.cap("airframe", f"{name}.roof", top, finish, top.mean(0) + (top.mean(0) - foot.mean(0)), copy=copy)


def cavern(m, name, foot, roof, grown=None, finish="bay"):
	# A bay's walls up from a line on the skin to a roof that follows roof(s, y) -> z. grown: the same line as it runs inside, where the
	# room is wider than the hole it opens by
	foot = np.asarray(foot, float)
	wide = foot[:, :2] if grown is None else np.asarray(grown, float)
	ring = lambda q, z: np.column_stack([q, z])
	top = roof(wide[:, 0], np.abs(wide[:, 1]))
	# straight up off the skin first, past the shut door's edge: spread at once, its ledge shows its back to a low view
	step = ring(wide, np.minimum(foot[:, 2] + (1.1 if grown is not None else 0.9), top - 0.5))
	middle = np.array([*wide.mean(0), (foot[:, 2].mean() + top.mean()) / 2])
	rim = foot + [0, 0, 0.7]
	m.loft("airframe", f"{name}.rim", np.array([foot, rim]), "paint", closed=True, inside=middle, inward=True, smooth=False)      # white here would shine out of the shut door's seam
	m.loft("airframe", f"{name}.walls", np.array([rim, step, (step + ring(wide, top)) / 2, ring(wide, top)]), finish, closed=True, inside=middle, inward=True, smooth=False)
	core = np.column_stack([np.full(len(wide), wide[:, 0].mean()), wide[:, 1]])      # its roof, in strips to a line across its middle
	rows = [wide + (core - wide) * k for k in (0, 0.25, 0.5, 0.75, 1.0)]
	m.loft("airframe", f"{name}.roof", np.array([ring(q, roof(q[:, 0], np.abs(q[:, 1]))) for q in rows]), finish, closed=True, inside=np.array([*wide.mean(0), 1e4]), smooth=False)


def convex(outline):
	# An outline cut into pieces that bulge everywhere: ears clipped off, then joined again while they still do
	p = [tuple(map(float, q)) for q in outline]
	turn = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	if sum(turn((0, 0), a, b) for a, b in zip(p, p[1:] + p[:1])) < 0:
		p = p[::-1]
	left, pieces = list(p), []
	while len(left) > 3:
		for i in range(len(left)):
			a, b, c = left[i - 1], left[i], left[(i + 1) % len(left)]
			if turn(a, b, c) <= 1e-9:
				continue
			if any(q not in (a, b, c) and min(turn(a, b, q), turn(b, c, q), turn(c, a, q)) >= -1e-9 for q in left):
				continue
			pieces.append([a, b, c])
			left.pop(i)
			break
		else:
			raise ValueError("the outline crosses itself")
	pieces.append(left)
	joined = True
	while joined:
		joined = False
		for i in range(len(pieces)):
			for j in range(i + 1, len(pieces)):
				a, b = pieces[i], pieces[j]
				edge = next(((k, b.index(a[(k + 1) % len(a)])) for k in range(len(a)) if a[k] in b and a[(k + 1) % len(a)] in b and b[(b.index(a[(k + 1) % len(a)]) + 1) % len(b)] == a[k]), None)
				if edge is None:
					continue
				k, l = edge
				whole = a[k + 1:] + a[:k + 1] if k + 1 < len(a) else list(a)
				whole = whole + [b[(l + 2 + n) % len(b)] for n in range(len(b) - 2)]
				if all(turn(whole[n - 1], whole[n], whole[(n + 1) % len(whole)]) > -1e-9 for n in range(len(whole))):
					pieces[i] = whole
					pieces.pop(j)
					joined = True
					break
			if joined:
				break
	return pieces


def within(points, outline):
	# Which flat points lie inside an outline
	p, q = np.asarray(points, float), np.asarray(outline, float)
	inside = np.zeros(len(p), bool)
	for a, b in zip(q, np.roll(q, -1, 0)):
		over = (a[1] > p[:, 1]) != (b[1] > p[:, 1])
		with np.errstate(divide="ignore", invalid="ignore"):
			inside ^= over & (p[:, 0] < (b[0] - a[0]) * (p[:, 1] - a[1]) / (b[1] - a[1]) + a[0])
	return inside


def carved(part, outline, project, chosen):
	# mesh.cut() for an outline that need not bulge: in pieces, then the slivers left between them swept up
	out = mesh.Part()
	for q in convex(outline):
		mesh.merge(out, mesh.cut(part, np.array(q), project, chosen, spare=True))
	corners = np.asarray(outline, float)
	v = np.array(part.vertices)
	count = np.array([len(f) for f in part.faces])
	start = np.concatenate([[0], np.cumsum(count)[:-1]])
	middle = np.add.reduceat(v[np.concatenate(part.faces)], start) / count[:, None]
	flat = project(middle)
	near = np.flatnonzero(((flat > corners.min(0)) & (flat < corners.max(0))).all(1))
	near = near[within(flat[near], corners)]
	gone = []
	for k in near:
		p = v[part.faces[k]]
		turn = unit(np.cross(p[1] - p[0], p[2] - p[0]) + (np.cross(p[2] - p[0], p[3] - p[0]) if len(p) > 3 else 0) + 1e-15)
		thin = np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) < 0.5 and part.finishes[k] in SKIN      # a sliver's own facing says nothing
		if chosen(part.finishes[k], turn, middle[k]) or thin and any(chosen(part.finishes[k], np.array(way), middle[k]) for way in ((0, 0, -1.0), (0, 0, 1.0))):
			mesh._keep(out, p, np.asarray(part.flat[k], float), (part.finishes[k], part.islands[k], part.copies[k], part.smooth[k]))
			gone.append(k)
	gone = set(gone)
	stay = [k for k in range(len(part.faces)) if k not in gone]
	for name in ("faces", "finishes", "flat", "islands", "copies", "smooth"):
		have = getattr(part, name)
		setattr(part, name, [have[k] for k in stay])
	return out


def dense(outline, step=4.0, like=None):
	# A closed outline with more points along its sides: as many as those of 'like', another outline of as many corners, would have
	q, rule = np.asarray(outline, float), np.asarray(outline if like is None else like, float)
	return np.vstack([a + (b - a) * np.linspace(0, 1, max(2, int(np.ceil(np.linalg.norm(d - c) / step)) + 1))[:-1, None] for a, b, c, d in zip(q, np.roll(q, -1, 0), rule, np.roll(rule, -1, 0))])


def inset(outline, by):
	# A closed outline drawn in square to its sides, its corners no further than twice that
	q = np.asarray(outline, float)
	step = np.roll(q, -1, 0) - q
	step /= np.maximum(np.linalg.norm(step, axis=1), 1e-9)[:, None]
	area = (q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1]).sum()
	normal = np.stack([-step[:, 1], step[:, 0]], 1) * np.sign(area)
	both = normal + np.roll(normal, 1, 0)
	both /= np.maximum(np.linalg.norm(both, axis=1), 1e-9)[:, None]
	return q + both * (by / np.maximum((both * normal).sum(1), 0.5))[:, None]


def ribs(m, node, name, outline, count, finish="bay", along=0, lift=0.4, high=1.3, project=None):
	# A raised rim round a door's inside and stiffeners across it. outline: in the plane the door is looked up at; along: 0 ribs across the jet, 1 along it
	q = np.asarray(outline, float)
	face = Skin(m.part(node))
	way = np.array([0, 0, 1.0])
	middle = q.mean(0)
	seen = face.meet(np.column_stack([dense(q, 5.0) * 0.96 + middle * 0.04, np.full(len(dense(q, 5.0)), -120.0)]), way)[0]
	seen = seen[np.isfinite(seen).all(1)]
	inward = np.linalg.svd(seen - seen.mean(0))[2][2]                       # square to the door as a whole
	inward = inward * np.sign(inward[2])

	def lay(points, by):
		at, _ = face.meet(np.column_stack([points, np.full(len(points), -120.0)]), way)
		bad = ~np.isfinite(at[:, 2])
		if bad.all():
			raise ValueError(f"{name}: no door under its ribs")
		at[bad, 2] = np.interp(np.flatnonzero(bad), np.flatnonzero(~bad), at[~bad, 2])
		return np.column_stack([points, at[:, 2]]) + inward * by

	draw = lambda by: dense(inset(q, by), 5.0, q)     # its corners drawn in first: points along a side would pass a sharp one
	if ((np.roll(draw(2.6), -1, 0) - draw(2.6)) * (np.roll(dense(q, 5.0), -1, 0) - dense(q, 5.0))).sum(1).min() <= 0:
		raise ValueError(f"{name}: no room for its rim along one side")
	m.loft(node, f"{name}.rim", np.array([lay(draw(1.0), lift), lay(draw(1.2), high), lay(draw(2.4), high), lay(draw(2.6), lift)]), finish, closed=True, facing=inward, smooth=False)
	a, b = along, 1 - along
	for i in range(count):
		s = q[:, a].min() + (q[:, a].max() - q[:, a].min()) * (i + 1) / (count + 1)
		hit = [u[b] + (v[b] - u[b]) * (s - u[a]) / (v[a] - u[a]) for u, v in zip(q, np.roll(q, -1, 0)) if (u[a] - s) * (v[a] - s) <= 0 and u[a] != v[a]]
		y = np.linspace(min(hit) + 1.9, max(hit) - 1.9, 9)
		place = lambda d: np.column_stack([np.full(9, s + d), y]) if a == 0 else np.column_stack([y, np.full(9, s + d)])
		rows = [lay(place(d), h) for d, h in ((-0.7, lift), (-0.55, high), (0.55, high), (0.7, lift))]
		m.loft(node, f"{name}.rib", np.array(rows), finish, inside=(*place(0.0).mean(0), -400.0), copy=i, smooth=False)
