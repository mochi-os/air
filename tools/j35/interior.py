# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-35's cockpit as the pilot sees it (claude/plans/air-j35.md): panels.py lays interior.json's panels and the
# displays, hands.py the stick, throttles and pedals, and cockpit.py what every other view shares: the tub, the coaming,
# the head-up display and the seat. Its points file is what the game reads (web/src/game/cockpit.ts). numpy only;
# interior_build.py writes the model. Millimetres: aft of the nose, out to starboard, up.
import itertools, math

import numpy as np

import airframe as shape
import cockpit
import hands
import kit
import mesh
import panels

ORIGIN = 10500.0      # parts.py's, millimetres
EYE = np.array([3984.0, 0.0, 1045.0])      # points.py's
AROUND = ("stick_", "throttle_", "seat_")      # the joints a hand reaches round


def metres(p):
	# Blender's axes, x ahead, y port, z up, about the model's origin
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], -p[..., 1], p[..., 2]], -1) / 1000


def turned(v):
	# A way in the working frame, in the engine's: x ahead, y up, z to starboard
	v = np.asarray(v, float)
	return np.stack([-v[..., 0], v[..., 2], v[..., 1]], -1)


def handles(m):
	# The seat's own: the two pulls between the thighs worked as one, the arming lever by the right knee, the harness lock
	f = kit.Face((3925, 0, 335), (0, 1, 0), (-0.25, 0, 1))
	m.control("seat_ejection", f.at(0, -10, 0), "slide", f.up, [[0, 0], [1, 40]], positions=2, rest=0, grip=(f.at(0, 60, 0), 26))
	for x in (-34, 34):
		m.tube("seat_ejection", f"seat.pull.{x}", cockpit.smooth([f.at(x - 17, -14, 0), f.at(x - 18, 26, 2), f.at(x - 9, 62, 6), f.at(x + 9, 62, 6), f.at(x + 18, 26, 2), f.at(x + 17, -14, 0)], 26), 6.0, "red", 12)
	f = kit.Face((3985, 262, 392), (0, 1, 0), (-1, 0, 0.18))      # on a bracket off the seat's starboard side, where the hand falls
	m.solid("fixed", "seat.safety.plate", f, kit.rectangle(58, 74, 6), -26, 3, "black", 1.5, foot=True)
	m.control("seat_safety", f.at(0, -22, 4), "rotate", f.normal, [[0, 0.5], [1, -0.5]], positions=2, rest=0, grip=(f.at(0, 10, 9), 15))
	m.turned("fixed", "seat.safety.boss", f, 0, -22, [(9, 2.5), (9, 5), (7.5, 6)], "steel", 20)
	m.solid("seat_safety", "seat.safety", f, kit.rounded([(-6, -30), (6, -30), (9, 14), (0, 22), (-9, 14)], 4), 6, 13, "yellow", 1.4, foot=True)
	m.text("安全|SAFE", f, -17, 30, 3.0, out=3.1)
	m.text("待发|ARMED", f, 16, 30, 3.0, out=3.1)


def walls(m):
	# What stands on the tub's sides: a wire duct under each sill, clamps, a lamp on its stalk each side, the oxygen hose
	for side in (-1, 1):
		line = np.array([[a, side * out, high] for a, out, high in ((3300, 487, 372), (3450, 505, 376), (3660, 518 if side < 0 else 506, 392), (3950, 522 if side < 0 else 512, 418), (4250, 520 if side < 0 else 512, 448), (4440, 516, 470))], float)
		for k, (drop, r, finish) in enumerate(((0, 9, "black"), (-20, 6.5, "hose"), (-34, 5, "black"))):
			m.tube("fixed", f"wall.line.{side}.{k}", cockpit.smooth(line + [0, side * 5, drop], 30), r, finish, 10)
		for a in (3420, 3580, 3760, 3940, 4120, 4300):
			at = np.array([np.interp(a, line[:, 0], line[:, k]) for k in range(3)])
			m.box("fixed", f"wall.clamp.{side}.{a}", at + [0, side * 4, -14], (7, 12, 30), "black", bevel=2)      # not bare: a flat top mirrors the sky the wall hides, and reads as a hole
	foot = np.array([4210.0, 500, 470])
	m.box("fixed", "lamp.foot", foot, (16, 14, 10), "black", bevel=3)
	stalk = cockpit.smooth([foot + [0, 0, 8], foot + [-10, -4, 60], foot + [-60, -18, 100], foot + [-120, -36, 96]], 40)
	m.tube("fixed", "lamp.stalk", stalk, [4.2 + 0.5 * (i % 2) for i in range(40)], "black", 12)
	way = hands.unit(stalk[-1] - stalk[-3])
	head = kit.Face(stalk[-1], np.cross(way, (0, 0, 1)), np.cross(np.cross(way, (0, 0, 1)), way))
	if head.normal @ way < 0:
		head = kit.Face(head.middle, -head.across, head.up)
	m.turned("fixed", "lamp.head", head, 0, 0, [(6, -6), (12, 0), (12, 34), (10.5, 36), (10.0, 34)], "black", 24)
	m.flat("fixed", "lamp.lens", head, kit.circle(10.3, 24), 34.2, "lens")


def floor(m):
	# The floor ahead of the seat: a ribbed heel plate for each foot, and plates screwed down round the stick
	for side in (-1, 1):
		f = kit.Face((3395, side * 178, -17.8), (0, 1, 0), (-1, 0, 0))
		m.solid("fixed", f"floor.heel.{side}", f, kit.rectangle(130, 330, 10), -1, 2.5, "metal", 1.0, foot=False)
		for v in np.arange(-150, 151, 12.5):
			m.solid("fixed", f"floor.rib.{side}.{v:.0f}", f, kit.rectangle(112, 4, 1.8) + [0, v], 2.2, 4.6, "metal", 0.9)
		for v in (-158, 158):
			for u in (-57, 57):
				m.screw("fixed", f"floor.heel.{side}.{v}.{u}", f.moved(0, 0, 2.5), u, v, 4.0)
		f = kit.Face((3690, side * 178, -17.8), (0, 1, 0), (-1, 0, 0))
		m.solid("fixed", f"floor.plate.{side}", f, kit.rectangle(150, 200, 8), -1, 1.8, "panel", 0.8, foot=False)
		for v in (-90, 0, 90):
			for u in (-66, 66):
				m.screw("fixed", f"floor.plate.{side}.{v}.{u}", f.moved(0, 0, 1.8), u, v, 4.0)


def harness(m):
	# The lap straps lying over the cushion's sides to their buckle, and the leg restraint lines from the pan's foot
	for side in (-1, 1):
		line = cockpit.smooth([(4175, side * 214, 322), (4120, side * 176, 338), (4050, side * 112, 336), (3985, side * 52, 342)], 22)
		way = np.gradient(line, axis=0)
		way /= np.linalg.norm(way, axis=1)[:, None]
		wide = np.cross(way, (0, 0, 1.0))
		wide /= np.linalg.norm(wide, axis=1)[:, None]
		high = np.cross(wide, way)
		rows = np.array([[p + w * a + h * b for a, b in ((-22, 0), (-22, 2.4), (22, 2.4), (22, 0))] for p, w, h in zip(line, wide, high)])
		m.loft("fixed", f"seat.strap.{side}", rows, "webbing", closed=True, smooth=False)
		m.cap("fixed", f"seat.strap.{side}.end", rows[-1], "webbing", line[-2])
		f = kit.Face(line[-1] + [0, 0, 1.5], wide[-1] * (1 if np.cross(wide[-1], way[-1])[2] > 0 else -1), way[-1])
		m.solid("fixed", f"seat.strap.{side}.tongue", f, kit.rounded([(-24, -8), (24, -8), (24, 10), (9, 20), (9, 42), (-9, 42), (-9, 20), (-24, 10)], 3), -1, 3.5, "steel", 0.8, foot=True)
		m.tube("fixed", f"seat.restraint.{side}", cockpit.smooth([(3950, side * 120, 250), (3905, side * 124, 190), (3860, side * 130, 90), (3820, side * 134, 30)], 20), 5, "webbing", 10)


def assemble():
	m = kit.Pit()
	panels.build(m)
	hands.stick(m)
	hands.throttles(m, panels.face("left_console"))
	hands.pedals(m)
	handles(m)
	walls(m)
	floor(m)
	harness(m)
	return m


def given():
	# What cockpit.py makes, in Blender's axes and metres: the part that stands fixed and the head-up display's glass
	pit, glass = mesh.Part(), mesh.Part()
	cockpit.moved(None)
	cockpit.tub(pit)
	cockpit.fore(pit, keys=False)
	cockpit.moved("display")
	cockpit.coaming(pit)
	cockpit.display(pit, glass)
	cockpit.moved("seat")
	cockpit.seat(pit, pulls=False)
	cockpit.moved(None)
	return pit, glass


def whole(m, pit):
	# Every node's faces in Blender's axes, metres: {node: Part}
	out = {}
	for name, part in m.parts.items():
		one = out[name] = mesh.joining(part)
		one.vertices = [tuple(v) for v in metres(np.array(part.vertices))]
		one.flat = [np.asarray(q, float) / 1000 for q in one.flat]
	out["fixed"] = mesh.joining(pit, out["fixed"])
	return out


# --- the points file -------------------------------------------------------------
def rounded(v, digits=5):
	return [round(float(x), digits) + 0.0 for x in np.asarray(v, float).ravel()]


def heading(v):
	return rounded(turned(v) / np.linalg.norm(v))


def sized(radii):
	# The rings the pointer shows, in three sizes: each holds the largest grip of its group, the groups cut where the rings
	# sit closest round their grips
	steps = sorted(set(radii))
	cuts = [i for i in range(1, len(steps)) if steps[i] >= steps[i - 1] * 1.05]
	def spread(chosen):
		rings = [steps[i - 1] for i in (*chosen, len(steps))]
		return sum(math.log(next(r for r in rings if g <= r) / g) for g in sorted(radii))
	chosen = min(itertools.combinations(cuts, min(2, len(cuts))), key=spread)
	bounds = [round(math.sqrt(steps[i - 1] * steps[i]), 5) for i in chosen] + [None]
	return {name: {"radius": steps[i - 1], "bound": b} for name, i, b in zip(("small", "medium", "large")[-len(bounds):], (*chosen, len(steps)), bounds)}


def document(m, parts):
	def place(p, joint=None):
		return rounded(turned(np.asarray(p, float) - (np.array([ORIGIN, 0, 0]) if joint in (None, "fixed") else m.joints[joint]["at"])) / 1000)

	joints = {}
	for name, j in sorted(m.joints.items()):
		scale = 1 / 1000 if j["motion"] == "slide" else 1.0
		keys = [[round(float(a), 6), round(float(b) * scale, 6) + 0.0] for a, b in j["keys"]]
		how = {k: v for k, v in m.controls[name].items() if v is not None}
		if any(b <= a for (a, _), (b, _) in zip(keys, keys[1:])):
			raise ValueError(f"{name}: its keys do not climb: {keys}")
		if not min(b for _, b in keys) <= 0 <= max(b for _, b in keys):
			raise ValueError(f"{name}: it is never where it is drawn: {keys}")
		if "positions" in how and [a for a, _ in keys] != list(range(how["positions"])):
			raise ValueError(f"{name}: {how['positions']} positions, keys at {[a for a, _ in keys]}")
		if isinstance(how.get("springs"), dict):
			how["springs"] = sorted(int(k) for k in how["springs"])
		joints[name] = {"motion": j["motion"], "axis": heading(j["axis"]), "drive": j["drive"], "keys": keys, "parent": j["parent"] or "fixed"} | how
	drives = {j["drive"] for j in joints.values()}
	for name, j in joints.items():
		if "holds" in j and j["holds"]["drive"] not in drives:
			raise ValueError(f"{name} holds {j['holds']['drive']}, which nothing drives")
	grips = {name: {"centre": place(middle, name), "radius": round(radius / 1000, 5)} for name, (middle, radius) in sorted(m.grips.items())}
	sizes = sized([g["radius"] for g in grips.values()])
	for g in grips.values():
		g["size"] = next(k for k, v in sizes.items() if v["bound"] is None or g["radius"] <= v["bound"])
	legends = []
	for row in m.legends:
		joint = row["joint"] if row["joint"] in m.joints else "fixed"
		one = {"text": row["text"], "at": place(row["at"], joint), "right": heading(row["right"]), "up": heading(row["up"]), "height": round(row["height"] / 1000, 5), "group": row["group"], "joint": joint}
		one |= {k: row[k] for k in ("chinese", "lamp", "colour") if row.get(k)}
		if "strokes" in row:
			one["strokes"] = [[rounded(p, 4) for p in line] for line in row["strokes"]]
		legends.append(one)
	faces = lambda corners, joint=None: [place(p, joint) for p in corners]
	lamps = {n: {"at": place(l["at"], l["joint"]), "normal": heading(l["normal"]), "right": heading(l["right"]), "up": heading(l["up"]), "size": [round(v / 1000, 5) for v in l["size"]], "colour": l["colour"], "joint": l["joint"] or "fixed"} for n, l in sorted(m.lamps.items())}
	return {
		"frame": {"origin": {"station": ORIGIN / 1000, "side": 0, "height": 0}},
		"joints": joints,
		"cockpit": {
			"eye": place(EYE), "around": [n for n in sorted(m.joints) if n.startswith(AROUND)], "grips": grips, "sizes": sizes, "legends": legends,
			"screens": {n: faces(c) for n, c in sorted(m.screens.items())}, "lamps": lamps, "mirrors": [], "combiner": [combiner()], "window": window(parts),
		},
	}


def combiner():
	# The head-up display's glass, engine axes: its outline round
	q = shape.FACTS["cockpit"]["combiner"]["glass"]
	ring = cockpit.loop(q) + np.array(shape.FACTS["cockpit"]["shift"]["display"])
	return [rounded([ORIGIN / 1000 - a, h, z]) for a, h, z in ring[::4]]


def struck(eye, points, corner):
	# Whether any triangle stands between the eye and each point, 2 mm short of it (Moller and Trumbore)
	way = points - eye
	length = np.linalg.norm(way, axis=1)
	way /= length[:, None]
	a, b = corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]
	out = []
	for d, far in zip(way, length):
		p = np.cross(d, b)
		scale = (a * p).sum(1)
		flat = np.abs(scale) < 1e-14
		scale = np.where(flat, 1.0, scale)
		s = eye - corner[:, 0]
		u = (s * p).sum(1) / scale
		q = np.cross(s, a)
		v = (q @ d) / scale
		t = (b * q).sum(1) / scale
		out.append(bool((~flat & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4) & (t < far - 0.002)).any()))
	return np.array(out)


def corners(parts):
	# Every triangle but the head-up display's glass, engine axes
	out = []
	for part in parts.values():
		v = np.array(part.vertices) @ np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])
		for f, c in zip(part.faces, part.finishes):
			if c != "combiner":
				out += [(v[f[0]], v[f[i]], v[f[i + 1]]) for i in range(1, len(f) - 1)]
	return np.array(out)


def window(parts):
	# What an eye sees of the head-up display's glass, engine axes, at eyes up and down from the design eye: the lowest place
	# clear down its middle, where the box under it cuts the view, and how far out it is clear both ways where it is widest
	glass = np.array(combiner())
	low, high = glass.min(0), glass.max(0)
	x, level = (low[0] + high[0]) / 2, glass[np.abs(glass[:, 2]).argmax(), 1]
	eye = np.array([(ORIGIN - EYE[0]) / 1000, EYE[2] / 1000, 0.0])
	corner = corners(parts)
	near = (corner[:, :, 0].max(1) > eye[0]) & (corner[:, :, 0].min(1) < high[0]) & (np.abs(corner[:, :, 2]).min(1) < high[2] + 0.02) & (corner[:, :, 1].max(1) > low[1] - 0.1)
	corner, rows = corner[near], []
	for rise in np.arange(-3, 4) * 0.02:
		at = eye + [0, rise, 0]
		down = np.arange((low[1] + high[1]) / 2, low[1], -0.0005)
		stopped = struck(at, np.stack([np.full(len(down), x), down, np.zeros(len(down))], 1), corner)
		floor = down[max(0, int(stopped.argmax()) - 1)] if stopped.any() else low[1]
		out = np.arange(0, high[2], 0.0005)
		stopped = struck(at, np.stack([np.full(len(out), x), np.full(len(out), level), out], 1), corner) | struck(at, np.stack([np.full(len(out), x), np.full(len(out), level), -out], 1), corner)
		side = out[max(0, int(stopped.argmax()) - 1)] if stopped.any() else high[2]
		rows.append({"rise": round(float(rise), 5), "floor": round(float(floor), 5), "side": round(float(side), 5)})
	return rows
