# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's eleven pylons (exterior.py's Model), 1 the port wing's outermost, 6 under the body's middle: each a thin body from
# its lower edge up into the skin it hangs from, with the rack let into its underside and the braces that steady a store. In
# exterior.py's order: FS, BL, WL. The numbers are facts.json's `pylons`.
import numpy as np

import airframe
import rig
import surfaces

FACTS = surfaces.FACTS["pylons"]
wing = surfaces.Wing()
hull = airframe.Skin("body")
RACK, BULGE = FACTS["rack"], FACTS["bulge"]
KIND = {1: "tip", 2: "second", 3: "outer", 4: "inner", 5: "body", 6: "body"}


def corner(number):
	"""A pylon's lower front corner: FS, BL (to starboard), WL."""
	s, b, w = FACTS["corners"]["value"][str(min(number, 12 - number))]
	return np.array([s, b * (1 if number > 6 else -1), w])


def foot(number, s):
	"""The waterline of a pylon's underside at a station."""
	c = corner(number)
	return c[2] + (np.asarray(s, float) - c[0]) * np.tan(np.radians(FACTS["bottom"]["value"]))


def roof(b, s):
	"""The waterline of the skin a pylon meets, a little inside it."""
	b = abs(b)
	if b > 40:          # no further in than there is wing: behind it lie the flap's nose, or under an aileron nothing
		w = surfaces.FACTS["wing"]
		if b > w["stub"]["span"][1]:
			end = w["aileron"]["lip"]["value"]
			return float(wing.skin(s, b, -1)) + float(np.interp(s, [end - 2, end - 0.1, end + 0.2, end + 4, end + 6], [1.5, 0.1, -0.5, -1.6, -3.2]))
		end = w["flap"]["lower"]["value"]
		return float(wing.skin(s, b, -1)) + float(np.interp(s, [end - 6, end - 4.5, end - 1.5, end - 0.8], [1.5, 0.1, 0.1, -0.5]))
	half = hull.half(float(s))
	k = int(np.argmax(half[:, 0])) + 1
	return float(np.interp(b, half[:k, 0], half[:k, 1])) + 1.5


def plan(kind, count=22):
	"""A pylon's outline seen from below, as shares of its length and half widths, from the front point back."""
	f = FACTS[kind]
	x, y = np.array(f["plan"], float).T
	line = airframe.curved(np.column_stack([x, y]))
	ends = [f["lug"] + v for slot in f["slots"] for v in slot[:2]] + [f["lug"] + v for notch in notches(f) for v in notch[0]]
	more = f["lug"] + np.linspace(BULGE["along"][0] - 1, BULGE["along"][-1] + 1, 22) if kind in BULGE["kinds"] else []
	t = np.unique(np.round(np.concatenate([ends, x[-1] * np.linspace(0, 1, count), x[0] + f["point"] * np.linspace(0, 1, 9) ** 1.7, x, more]), 6))
	t = t[np.concatenate([[True], np.diff(t) > 0.02])]
	return t, np.array([float(line(v)) for v in t])


def bulge(kind, v):
	"""The blister over the wing's fitting, high on both sides of some pylons, at v inches aft of the lug: how far under the skin
	its lower edge runs, up toward the skin at both ends as a spoon's does, and how far out it stands."""
	a, b, c, d = BULGE["along"]
	ease = lambda t: (lambda t: t * t * (3 - 2 * t))(np.clip(t, 0, 1))
	full = ease((v - a) / (b - a)) * ease((d - v) / (d - c)) * (kind in BULGE["kinds"])
	return BULGE["over"] + (BULGE["under"] - BULGE["over"]) * full, BULGE["out"] * full


def notches(f, side=-1):
	"""The openings in a side of a pylon's foot (1 its starboard side), for the two braces' arms and between them, to port only,
	for the rack's housing: each its outline as offsets from the lug and heights over the foot, up one steep side, over the top and
	down the other."""
	out = []
	for middle, spec in ((f["braces"][0], RACK["notch"]), (np.mean(f["braces"]) + RACK["housing"]["off"], RACK["housing"]), (f["braces"][1], RACK["notch"])):
		r = RACK["notch"]["corner"]
		turn = np.radians([0, 22.5, 45, 67.5, 90])
		x = np.concatenate([[spec["half"]], spec["half"] - 0.12 - r * (1 - np.cos(turn))])
		z = np.concatenate([[0.0], spec["high"] - r * (1 - np.sin(turn))])
		out.append((middle + np.concatenate([-x, x[::-1]]), np.concatenate([z, z[::-1]])))
	return out if side < 0 else out[::2]


def opened(f, v, side=-1):
	"""How high the notches cut a side of a pylon over its foot, at offsets from the lug."""
	return np.max([np.interp(v, x, z, 0, 0) for x, z in notches(f, side)], 0)


def runs(f, v, first, last, side=-1):
	"""The columns between two, cut into what stands between a side's notches."""
	out, at = [], first
	for x, _ in notches(f, side):
		a, b = (int(np.argmin(np.abs(v - e))) for e in (x[0], x[-1]))
		if a > at:
			out.append((at, min(a, last)))
		at = max(at, b)
	return out + ([(at, last)] if last > at else [])


def fit(m):
	for number in range(1, 12):
		one(m, number)


def one(m, number):
	kind = KIND[min(number, 12 - number)]
	f, c = FACTS[kind], corner(number)
	node = m.joint(f"pylon_{number}", c, f"flex_station_{number}" if kind in ("tip", "second", "outer") else None)
	if kind in ("tip", "second", "outer"):
		m.joint(f"flex_station_{number}", [c[0], c[1], roof(c[1], c[0] + 15)], "wing_right" if c[1] > 0 else "wing_left", "bend")
	m.joints[node] |= {"motion": "morph", "morphs": schedules(number)}
	along, half = plan(kind)
	cut = {side: opened(f, along - f["lug"], side) for side in (1, -1)}
	# the sides stand square to the foot beside the notches, so that those come out upright, and lean back over them
	square = np.max([np.clip((x[-1] + 3.0 - np.abs(along - f["lug"] - (x[0] + x[-1]) / 2) - (x[0] + x[-1]) / 2) / 3.0, 0, 1) for x, _ in notches(f)], 0)
	rake, back = np.tan(np.radians(f["rake"])), np.tan(np.radians(f["back"]))
	last = along[-1]
	shear = rake * (1 - along / last) + back * (along / last)
	s = c[0] + along
	z0 = foot(number, s)
	z1 = z0 + 10
	for _ in range(6):          # where each column, leaning back, comes to the skin
		z1 = np.array([max(roof(c[1], min(max(v, 396.0), 505.0)), a + 1.0) for v, a in zip(s + (z1 - z0) * shear, z0)])
	rows = []
	level = np.minimum(2.4, (z1 - z0) / 2)          # over the notches, where the sides begin to lean
	under, out = bulge(kind, along - f["lug"] + (z1 - z0 - 3) * shear)
	swollen = kind in BULGE["kinds"]
	for h in [None, *(np.concatenate([np.linspace(0, 1, 7), np.linspace(1, 2, 9)[1:]]) if swollen else np.linspace(0, 1, 8))]:
		# each level: the front edge runs back as it rises; the height is each column's own, foot to skin, by way of the blister's edge
		row = []
		for side in (1, -1):
			if h is None:
				lift = cut[side]
			elif swollen:
				lift = min(h, 1) * (z1 - z0 - level - under) + level + max(h - 1, 0) * under
			else:
				lift = level + (z1 - z0 - level) * h
			x = np.minimum(s + (lift - square * np.minimum(lift, 2.4)) * shear, 509.0)
			up = max((h or 0) - 1, 0)
			row.append(np.column_stack([x, c[1] + side * (half + out * up * (2 - up)), z0 + lift]))
		rows.append(np.stack(row))
	rows = np.array(rows)
	ring = np.concatenate([rows[:, 0], rows[:, 1, ::-1]], 1)
	# each side lies on the sheet as it stands on the pylon, along its plan and up, or the rows its notches, its blister and its
	# lean set apart would shear the paint between them
	length = np.concatenate([[0], np.cumsum(np.hypot(np.diff(along), np.diff(half)))])
	count = len(s)

	def laid(r, u, b):
		k = min(u, count - 1) if b == 0 else max(2 * count - 1 - u, 0)
		x, _, z = rows[r, b, k]
		over = 2 * half[k] if u == (count if b == 0 else 2 * count) else 0.0          # the face that closes the end
		return (length[k] + x - s[k] + over if b == 0 else over - length[k] - x + s[k]), z - z0.min()
	m.loft(node, f"pylon.{number}", ring, "paint", round_=2, closed=True, smooth=True, laid=laid)
	m.loft(node, f"pylon.{number}.top", np.stack([rows[-1, 0], rows[-1, 1]], 1), "paint", facing=(0, 0, 1), smooth=False)
	underside(m, node, number, f, s, half)
	rack(m, node, number, f)


def underside(m, node, number, f, s, half):
	"""The pylon's foot, in three strips along it, the middle one let in where the ejector rack stands and where the bay behind it opens."""
	c = corner(number)
	lug = c[0] + f["lug"]
	z = foot(number, s)
	w = np.clip(half - 0.35, half * 0.4, f["slot"])
	level = lambda y, up=0.0: np.column_stack([s, c[1] + y, z + up])
	out, near, far, other = level(half), level(w), level(-w), level(-half)
	v = s - lug
	for name, a, b, side in (("a", out, near, 1), ("b", far, other, -1)):
		for k, (p, q) in enumerate(runs(f, v, 0, len(s) - 1, side)):
			m.loft(node, f"pylon.{number}.foot.{name}.{k}", np.stack([a, b], 1)[p:q + 1], "paint", facing=(0, 0, -1), smooth=False)
	for k, (x, _) in enumerate(notches(f)):
		p, q = (int(np.argmin(np.abs(v - e))) for e in (x[0], x[-1]))
		over = opened(f, v)
		through = [near] if k == 1 else []      # the housing's opening ends at the starboard skin, behind a wall
		ceiling = [*through, level(w if through else half, over), level(-half, over)]
		m.loft(node, f"pylon.{number}.notch.{k}", np.stack(ceiling, 1)[p:q + 1], "gap", inside=level(half * 0)[(p + q) // 2] - [0, 0, 1], inward=True, smooth=not through)
	first = 0
	for i, (a, b, deep) in enumerate(f["slots"]):
		p, q = (int(np.argmin(np.abs(s - lug - v))) for v in (a, b))
		if p > first:
			m.loft(node, f"pylon.{number}.foot.{i}", np.stack([near, far], 1)[first:p + 1], "paint", facing=(0, 0, -1), smooth=False)
		first = q
		up = level(w, deep), level(-w, deep)
		finish = "gap" if i == 0 else "dark"
		for j, (p, q) in enumerate(runs(f, v, p, q)):
			bay = np.stack([near, *up, far], 1)[p:q + 1]
			m.loft(node, f"pylon.{number}.slot.{i}.{j}", bay, finish, inside=bay.mean((0, 1)) - [0, 0, 1], inward=True, smooth=False)
			for k, way in ((0, 1.0), (-1, -1.0)):
				m.loft(node, f"pylon.{number}.slot.{i}.{j}.{k}", np.array([[bay[k][0], bay[k][3]], [bay[k][1], bay[k][2]]]), finish, facing=(way, 0, 0), smooth=False)
	m.loft(node, f"pylon.{number}.foot.end", np.stack([near, far], 1)[first:], "paint", facing=(0, 0, -1), smooth=False)
	# flat round marks: the hole behind the bay, and the ring at the front
	for name, spec in (("hole", f["hole"]), ("ring", f.get("ring"))):
		if spec:
			at, long, wide = (*spec, spec[-1])[:3]
			t = np.linspace(0, 2 * np.pi, 20, endpoint=False)
			disc = lambda k: np.array([(lug + at + long * k * np.cos(v), c[1] + wide * k * np.sin(v), float(foot(number, lug + at + long * k * np.cos(v))) - 0.03) for v in t])
			m.loft(node, f"pylon.{number}.{name}", np.array([disc(1), disc(0.55)]), "dark" if name == "hole" else "gap", closed=True, facing=(0, 0, -1), smooth=False)
			m.cap(node, f"pylon.{number}.{name}.middle", disc(0.55), "dark" if name == "hole" else "bare", (*disc(1).mean(0)[:2], c[2] + 60))


SLOPE = np.radians(FACTS["bottom"]["value"])
AXES = np.array([[np.cos(SLOPE), 0, np.sin(SLOPE)], [0, 1.0, 0], [-np.sin(SLOPE), 0, np.cos(SLOPE)]])      # aft along the foot, to starboard, and square to it up


def under(number, v, y, z):
	"""A place by a pylon's foot: inches aft of the lug by station, out from the foot's middle, and up square to it."""
	c = corner(number)
	s = c[0] + FACTS[KIND[min(number, 12 - number)]]["lug"] + v
	return np.array([s, c[1], float(foot(number, s))]) + np.array([0, y, z], float) @ AXES


def middle(number):
	"""Where a store hangs, aft of the lug: midway between the braces."""
	return float(np.mean(FACTS[KIND[min(number, 12 - number)]]["braces"]))


def screw(number, pair, side):
	"""A brace's screw: the middle of the eye it runs through, and its way down toward the store. pair: 0 the fore braces, 1 the after."""
	f, lean = FACTS[KIND[min(number, 12 - number)]], np.radians(RACK["lean"])
	return under(number, f["braces"][pair], side * RACK["eye"]["out"], RACK["eye"]["up"]), np.array([0, -side * np.sin(lean), -np.cos(lean)]) @ AXES


PAIRS = ("fore", "after")
REACH, TILT = 4.0, 25.0      # what the shape keys are drawn at: inches down the screw, and degrees its pad leans from square to it


def pressed(points, number, pair, reach=0.0, tilt=0.0):
	"""A pylon's points with a pair of its screws run down, inches, and the pads on them tilted, degrees: more, the steeper what
	they bear on, so that each pad's face turns in toward the store's middle. The screws and pads are all that stands this near the screws' own lines."""
	p, pad = np.array(points, float), RACK["pad"]
	for side in (1, -1):
		at, way = screw(number, pair, side)
		off = np.asarray(points, float) - at
		down = off @ way
		wide = np.linalg.norm(off - down[..., None] * way, axis=-1)
		held = (down > RACK["eye"]["half"] + 0.05) & (down < pad["face"] + 0.05) & (wide < pad["radius"] + 0.05)
		thin = (wide < RACK["screw"]["radius"] + 0.02) & (down > -RACK["screw"]["over"] - 2.0) & (down < pad["face"] - pad["ball"] + 0.02)
		disc = held & ~thin
		ball = at + way * (pad["face"] - pad["ball"])
		turn = rig.turning(AXES[0], -np.radians(tilt) * side)
		p[disc] = (p[disc] - ball) @ turn.T + ball
		p[disc | thin] += way * reach
	return p


def schedules(number):
	"""The shape keys that close a pylon's braces: each pair's reach down its screws, metres, and its pads' tilt, radians."""
	out = {}
	for pair in PAIRS:
		out[f"{pair}_reach"] = {"drive": f"braces.{number}.{pair}", "keys": [[0.0, 0.0], [round(REACH * 0.0254, 6), 1.0]]}
		most = round(float(np.radians(TILT)), 6)
		out[f"{pair}_tilt"] = {"drive": f"braces.{number}.{pair}.tilt", "keys": [[-most, -1.0], [most, 1.0]]}
	return out


def shapes(number):
	"""Those keys' shapes: {key: points at rest -> points}."""
	out = {}
	for i, pair in enumerate(PAIRS):
		out[f"{pair}_reach"] = lambda p, i=i: pressed(p, number, i, reach=REACH)
		out[f"{pair}_tilt"] = lambda p, i=i: pressed(p, number, i, tilt=TILT)
	return out


def rack(m, node, number, f):
	"""The ejector rack in its slot: the hooks for a store's lugs, the two pistons that push it off, the housing between them, and
	the two yokes whose arms carry the screws that steady the store."""
	w, deep = f["slot"], f["slots"][0][2]
	half = lambda *v: tuple(v)
	place = lambda v, y, z: under(number, v, y, z)
	centre, (fore, after) = middle(number), f["braces"]
	house = RACK["housing"]
	# its body, in two lengths between the yokes and the housing
	for i, (a, b) in enumerate(((fore + 1.95, centre + house["off"] - house["half"] - 0.1), (centre + house["off"] + house["half"] + 0.1, after - 1.95))):
		m.box(node, f"pylon.body.{i}", place((a + b) / 2, 0, 0.84), half((b - a) / 2, w - 0.42, 0.24), "steel", axes=AXES, bevel=0.1, copy=number)
	for i, v in enumerate(u for u in (-15, -7, 7, 15) if abs(u) in f["hooks"]):
		# a hook: a shank down beside the lug and a tongue through its eye
		m.box(node, "pylon.hook", place(centre + v + 0.85, 0, 0.05), half(0.3, 0.36, 0.62), "gap", axes=AXES, bevel=0.1, copy=4 * number + i)
		m.box(node, "pylon.tongue", place(centre + v + 0.05, 0, -0.36), half(0.6, 0.28, 0.17), "gap", axes=AXES, bevel=0.1, copy=4 * number + i)
	for i, v in enumerate(f["pistons"]):
		m.tube(node, "pylon.piston", [place(v, 0, z) for z in (deep, -0.38, -0.46, -RACK["piston"])], [0.45, 0.45, 0.58, 0.58], "steel", columns=16, copy=2 * number + i, smooth=False)
	# the housing, with a pair of bolts through it to either side
	v = centre + house["off"]
	m.box(node, "pylon.housing", place(v, 0, 1.12), half(house["half"] - 0.2, 1.62, 0.86), "gap", axes=AXES, bevel=0.25, copy=number)
	for i, (off, side) in enumerate((b, -1) for b in house["bolts"]):
		at = lambda y: place(v + off, side * y, house["up"])
		m.tube(node, "pylon.washer", [at(1.55), at(1.72)], house["across"] * 0.58, "bare", columns=14, copy=4 * number + i, smooth=False)
		m.tube(node, "pylon.bolt", [at(1.7), at(2.0), at(2.06)], np.array([1, 1, 0.86]) * house["across"] * 0.5, "bare", columns=6, copy=4 * number + i, smooth=False)
	eye, pad, nut, thread = RACK["eye"], RACK["pad"], RACK["nut"], RACK["screw"]
	line = np.array(RACK["yoke"], float)
	line = np.concatenate([line[:0:-1] * [-1, 1, 1, 1], line])
	a = np.linspace(0, 2 * np.pi, 12, endpoint=False)
	oval = np.stack([np.sign(np.cos(a)) * np.abs(np.cos(a)) ** 0.75, np.sign(np.sin(a)) * np.abs(np.sin(a)) ** 0.75], 1)
	for i, v in enumerate(f["braces"]):
		n = 2 * number + i
		rings = np.array([[place(v, y, z) + (q * [wide, 1])[0] * AXES[0] + q[1] * high * AXES[2] for q in oval] for y, z, high, wide in line])
		m.loft(node, "pylon.yoke", rings, "gap", closed=True, copy=n)
		for k, inner in ((0, 1), (-1, -2)):
			m.cap(node, f"pylon.yoke.end.{'ab'[k]}", rings[k], "gap", rings[inner].mean(0), copy=n)
		low = float(line[len(line) // 2][1] - line[len(line) // 2][2])
		m.tube(node, "pylon.bushing", [place(v, 0, low + 0.2), place(v, 0, low - 0.06), place(v, 0, low - 0.1)], np.array([1, 1, 0.92]) * RACK["bushing"], "bare", columns=20, copy=n, smooth=False)
		m.tube(node, "pylon.bushing.pin", [place(v, 0, low), place(v, 0, low - 0.17)], 0.42, "gap", columns=6, copy=n, smooth=False)
		m.box(node, "pylon.strap", place(v + (1.98 if i == 0 else -1.98), 0, -0.02), half(0.3, 2.12, 0.05), "paint", axes=AXES, bevel=0.02, copy=n)
		for j, side in enumerate((1, -1)):
			k = 2 * n + j
			at, way = screw(number, i, side)
			run = lambda *t: [at + way * u for u in t]
			h = eye["half"]
			# the eye and the nut are open round the screw, which slides through them: no corner of theirs lies on its line
			bore = thread["radius"] + 0.04
			m.tube(node, "pylon.eye", run(-h - 0.002, -h, -h + 0.12, h - 0.12, h, h + 0.002), [bore, *(np.array([0.86, 1, 1, 0.86]) * eye["radius"]), bore], "gap", columns=16, ends=False, copy=k)
			m.tube(node, "pylon.nut", run(-h - nut["high"] - 0.002, -h - nut["high"], -h - nut["high"] + 0.06, -h + 0.04), [bore, *(np.array([0.88, 1, 1]) * nut["across"] / 2 / np.cos(np.pi / 6))], "steel", columns=6, ends=False, copy=k, smooth=False)
			m.tube(node, "pylon.nut.bore", run(-h - nut["high"] - 0.002, -h), bore, "gap", columns=6, ends=False, copy=k, smooth=False, inward=True)
			top = -h - nut["high"] - thread["over"]
			m.tube(node, "pylon.screw", run(top, top + 0.55, top + 0.56, pad["face"] - pad["ball"]), np.array([0.74, 0.74, 1, 1]) * thread["radius"], "steel", columns=10, copy=k)
			m.tube(node, "pylon.pad", run(pad["face"] - pad["thick"], pad["face"]), pad["radius"], "bare", columns=18, copy=k, smooth=False)
			m.tube(node, "pylon.seat", run(pad["face"] - pad["ball"] - 0.06, pad["face"] - pad["thick"] + 0.01), [0.42, 0.56], "steel", columns=12, copy=k, smooth=False)
