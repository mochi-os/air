# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-20's cockpit as the pilot sees it (claude/plans/air-j20.md): panels.py lays interior.json's panels and the
# displays, hands.py the stick, throttles and pedals, and cockpit.py and seat.py what every other view shares: the tub, the
# hood, the head-up display and the seat. Its points file is what the game reads (web/src/game/cockpit.ts). numpy only;
# interior_build.py writes the model. Millimetres: aft of the nose, out to starboard, up.
import itertools, math

import numpy as np

import airframe as shape
import cockpit
import hands
import kit
import lid
import mesh
import panels
import seat
import unseen

ORIGIN = 12400.0      # parts.py's, millimetres
EYE = np.array([shape.FACTS["layout"]["crew"]["eye"][0], 0, shape.FACTS["layout"]["crew"]["eye"][1]]) * 1000.0
AROUND = ("stick_", "throttle_", "seat_")      # the joints a hand reaches round


def metres(p):
	# Blender's axes, x ahead, y port, z up, about the model's origin
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], -p[..., 1], p[..., 2]], -1) / 1000


def turned(v):
	# A way in the working frame, in the engine's: x ahead, y up, z to starboard
	v = np.asarray(v, float)
	return np.stack([-v[..., 0], v[..., 2], v[..., 1]], -1)


def rides(island):
	# Whether the seat's motor lifts a piece: all of the seat but the tubes it slides on and the blades beside them, whose pivots
	# would rise through the consoles
	return island.startswith("seat.") and not island.startswith(("seat.tube", "seat.blade"))


def lifted(by):
	# How far the seat stands from its middle, `by` of its travel up (1) or down (-1)
	return seat.LEAN[[0, 2, 1]] * seat.S["travel"] * 1000 * by


def handles(m):
	# The seat's own: its slide, the loop between the thighs, the arming lever by the right knee
	m.control("seat_bucket", seat.HOME[[0, 2, 1]] * 1000, "slide", lifted(1), [[-1, -seat.S["travel"] * 1000], [1, seat.S["travel"] * 1000]], flown=True)
	a, h = seat.HOME[0] + seat.S["handle"], seat.HOME[1]
	at = lambda t, z, by=0.0: np.array([a + (0.36 * t - 0.93 * by) / 0.997, z, h + (0.93 * t + 0.36 * by) / 0.997]) * 1000
	up = at(1, 0) - at(0, 0)
	m.box("seat_bucket", "seat.handle.block", np.array([a, 0, h + 0.024]) * 1000, (14, 26, 20), "red", bevel=4)
	m.control("seat_ejection", at(0.03, 0), "slide", up, [[0, 0], [1, 45]], "seat_bucket", positions=2, rest=0, grip=(at(0.13, 0), 30))
	half = [(0.035, 0.014), (0.065, 0.017), (0.105, 0.026), (0.145, 0.034), (0.180, 0.030), (0.200, 0.014)]
	line = seat.smooth([at(t, z) for t, z in [*half, *[(t, -z) for t, z in half[::-1]]]], 61)
	for i in range(0, 60, 3):
		m.tube("seat_ejection", f"seat.handle.{i}", line[i : i + 4], 8.5, "yellow" if i // 3 % 2 else "black", 16, i in (0, 57))
	for z in (-0.013, 0.013):
		m.tube("seat_ejection", f"seat.handle.ferrule.{z}", [at(-0.01, z), at(0.045, z * 1.08)], 9.6, "metal", 16)
	f = kit.Face((4030, 240, 400), (0, 1, 0), (-1, 0, 0.25))      # on a bracket off the seat's starboard side, where the hand falls: 36 mm lie between it and the console
	m.solid("seat_bucket", "seat.safety.plate", f, kit.rectangle(34, 74, 6), -20, 3, "black", 1.5, foot=True)
	m.control("seat_safety", f.at(0, -22, 4), "rotate", f.normal, [[0, 0.22], [1, -0.22]], "seat_bucket", positions=2, rest=0, grip=(f.at(0, 10, 9), 15))
	m.turned("seat_bucket", "seat.safety.boss", f, 0, -22, [(9, 2.5), (9, 5), (7.5, 6)], "steel", 20)
	m.solid("seat_safety", "seat.safety", f, kit.rounded([(-6, -30), (6, -30), (9, 14), (0, 22), (-9, 14)], 4), 6, 13, "yellow", 1.4, foot=True)
	m.text("安全|SAFE", f, -9, 31, 2.4, "seat_bucket", out=3.1)
	m.text("待发|ARMED", f, 9, 31, 2.4, "seat_bucket", out=3.1)


def wall(side, aft, high, off=0.0):
	# A place on the tub's side, as cockpit.tub leans it (its ledge's inner edge down to the console), off it inboard
	half, sill, _ = cockpit.ledge()
	top = float(np.interp(aft / 1000, sill[:, 0], sill[:, 2])) * 1000
	brow = float(np.interp(aft / 1000, half[:, 0], half[:, 1])) * 1000 - 75
	out = top * (0.985 + 0.015 * min((high - 440) / (brow - 440), 1.0))
	return np.array([aft, side * (out - off), high])


def walls(m):
	# What the photos show on the tub's sides (pit-cctv-rightwall-2020, pit-cctv-leftside-2020): riveted plates under the sill,
	# to starboard a grab handle and the hose behind it, to port three loops of hose and a lettered cylinder; both a step along
	# the console's top
	for side in (-1, 1):
		for i, (a, b) in enumerate(((3700, 3930), (3936, 4200), (4206, 4470), (4476, 4740))):
			middle = wall(side, (a + b) / 2, 590)
			f = kit.Face(middle, (side, 0, 0), wall(side, (a + b) / 2, 640) - wall(side, (a + b) / 2, 540))
			low, high = -70, float(np.interp((a + b) / 2, (3800, 4200, 4600), (632, 676, 698))) - 590
			long = (b - a) / 2
			m.solid("fixed", f"wall.plate.{side}.{i}", f, kit.rectangle(2 * long, high - low, 4) + [0, (high + low) / 2], -6, 3.0, "satin", 0.8)
			for v in (low + 9, high - 9):
				for u in np.arange(-long + 12, long - 8, 41.0):
					m.turned("fixed", f"wall.rivet.{side}.{i}.{v:.0f}.{u:.0f}", f, u, v, [(3.4, 2.8), (3.0, 4.0), (1.6, 4.7)], "satin", 8)
		rail = np.array([wall(side, a, 507, 4) for a in (3885, 4100, 4400, 4660)])      # the step
		m.tube("fixed", f"wall.step.{side}", seat.smooth(rail, 12), 3.5, "metal", 10)
	hold = lambda a, h, off: wall(1, a, h, off)
	line = seat.smooth([hold(3952, 640, 4), hold(3950, 638, 30), hold(3962, 622, 44), hold(4000, 602, 48), hold(4060, 592, 48), hold(4110, 596, 46), hold(4126, 612, 40), hold(4128, 630, 26), hold(4128, 632, 4)], 44)
	m.tube("fixed", "wall.handle", line, 8.0, "steel", 18)
	for a, h in ((3952, 640), (4128, 632)):
		f = kit.Face(hold(a, h, 3), (1, 0, 0), (0, 0, 1))
		m.solid("fixed", f"wall.handle.foot.{a}", f, kit.rectangle(34, 34, 6), -1, 6, "satin", 1.2)
		for x in (-1, 1):
			m.screw("fixed", f"wall.handle.screw.{a}.{x}", f.moved(0, 0, 6), x * 11, -11, 2.8)
	m.tube("fixed", "wall.hose.starboard", seat.smooth([hold(3930, 668, 12), hold(3925, 610, 18), hold(3945, 545, 22), hold(4010, 525, 24), hold(4080, 530, 22), hold(4150, 590, 16), hold(4165, 660, 12)], 46), 9.0, "rubber", 14)
	hold = lambda a, h, off: wall(-1, a, h, off)
	for k, a in enumerate((3990, 4120, 4250)):
		m.tube("fixed", f"wall.hose.port.{k}", seat.smooth([hold(a - 48, 508, 14), hold(a - 46, 570, 16), hold(a - 30, 622, 18), hold(a, 636, 18), hold(a + 30, 622, 18), hold(a + 46, 570, 16), hold(a + 48, 508, 14)], 36), 7.5, "rubber", 14)
	a, b = hold(4060, 548, 34), hold(4215, 560, 34)      # the lettered cylinder on its rod, in two clips
	m.tube("fixed", "wall.rod", [hold(3945, 540, 32), hold(4290, 566, 32)], 3.2, "black", 10)
	m.tube("fixed", "wall.cylinder", [a, a + (b - a) * 0.04, a + (b - a) * 0.05, a + (b - a) * 0.95, a + (b - a) * 0.96, b], [6, 6, 12, 12, 6, 6], "cover", 20)
	for t, finish in ((0.12, "red"), (0.86, "blue")):
		m.tube("fixed", f"wall.cylinder.band.{t}", [a + (b - a) * t, a + (b - a) * (t + 0.05)], 12.5, finish, 20)
	for t in (0.25, 0.75):
		p = a + (b - a) * t
		m.box("fixed", f"wall.cylinder.clip.{t}", p + [0, -14, 0], (5, 22, 15), "metal", bevel=2)


def closing(m):
	# Plain dark walls where no picture sees and a line of sight would reach the skin: beside the panel, under it and behind
	# the pedestal, and round the footwell
	for side in (-1, 1):
		f = kit.Face((3722, side * 429, 575), (0, 1, 0), (0, 0, 1))
		m.solid("fixed", f"fill.panel.{side}", f, kit.rectangle(146, 96), -8, 0, "pit", 0.8, foot=True)
	m.box("fixed", "fill.pedestal", (3700, 0, 215), (28, 70, 185), "pit", bevel=4)
	f = kit.Face((3150, 0, 300), (0, 1, 0), (0, 0, 1))
	m.solid("fixed", "fill.bulkhead", f, kit.rectangle(660, 560), -8, 0, "pit", 0.8)


def floor(m):
	# The floor ahead of the seat: a ribbed heel plate for each foot, and plates screwed down between
	ground = shape.FACTS["cockpit"]["floor"] * 1000 + 2.4
	for side in (-1, 1):
		f = kit.Face((3560, side * 155, ground), (0, 1, 0), (-1, 0, 0))
		m.solid("fixed", f"floor.heel.{side}", f, kit.rectangle(130, 300, 10), -1, 2.5, "steel", 1.0, foot=False)
		for v in np.arange(-137, 138, 12.5):
			m.solid("fixed", f"floor.rib.{side}.{v:.0f}", f, kit.rectangle(112, 4, 1.8) + [0, v], 2.2, 4.6, "steel", 0.9)
		for v in (-144, 144):
			for u in (-57, 57):
				m.screw("fixed", f"floor.heel.{side}.{v}.{u}", f.moved(0, 0, 2.5), u, v, 4.0)
		f = kit.Face((3840, side * 130, ground), (0, 1, 0), (-1, 0, 0))
		m.solid("fixed", f"floor.plate.{side}", f, kit.rectangle(210, 210, 8), -1, 1.8, "satin", 0.8, foot=False)
		for v in (-95, 0, 95):
			for u in (-96, 96):
				m.screw("fixed", f"floor.plate.{side}.{v}.{u}", f.moved(0, 0, 1.8), u, v, 4.0)


def harness(m):
	# The lap straps lying over the cushion's sides to their buckle, and the leg restraint lines from the pan's foot
	for side in (-1, 1):
		line = seat.smooth([(4370, side * 205, 446), (4320, side * 176, 432), (4240, side * 112, 420), (4170, side * 52, 424)], 22)
		way = np.gradient(line, axis=0)
		way /= np.linalg.norm(way, axis=1)[:, None]
		across = np.cross(way, (0, 0, 1.0))
		across /= np.linalg.norm(across, axis=1)[:, None]
		high = np.cross(across, way)
		rows = np.array([[p + w * a + h * b for a, b in ((-22, 0), (-22, 2.4), (22, 2.4), (22, 0))] for p, w, h in zip(line, across, high)])
		m.loft("seat_bucket", f"seat.strap.{side}", rows, "webbing", closed=True, smooth=False)
		m.cap("seat_bucket", f"seat.strap.{side}.end", rows[-1], "webbing", line[-2])
		f = kit.Face(line[-1] + [0, 0, 1.5], across[-1] * (1 if np.cross(across[-1], way[-1])[2] > 0 else -1), way[-1])
		m.solid("seat_bucket", f"seat.strap.{side}.tongue", f, kit.rounded([(-24, -8), (24, -8), (24, 10), (9, 20), (9, 42), (-9, 42), (-9, 20), (-24, 10)], 3), -1, 3.5, "steel", 0.8, foot=True)


def canopy(m):
	# The lid's inside, on the lid as it opens and as it goes
	c = shape.FACTS["canopy"]["open"]
	at = np.array([c["hinge"][0], 0, c["hinge"][1]]) * 1000
	m.joint("canopy", at, None, "rotate", (0, 1, 0), "cockpit.canopy", [[0, 0], [1, math.radians(c["angle"])]])
	m.joint("canopy_gone", at, "canopy", "slide", (0, 0, 1), "cockpit.canopy_gone", [[0, 0], [1, 50000]])
	m.controls["canopy"], m.controls["canopy_gone"] = {"flown": True}, {"flown": True}
	made = lid.build()
	made.vertices = [tuple(v) for v in np.array(made.vertices) * [-1000, -1000, 1000] + [ORIGIN, 0, 0]]
	made.flat = [np.asarray(q, float) * 1000 for q in made.flat]
	made.finishes = [{"label": "pale"}.get(f, f) for f in made.finishes]
	m.parts["canopy_gone"] = made


def assemble():
	m = kit.Pit()
	panels.build(m)
	hands.stick(m, panels.face("right_console"))
	hands.throttles(m, panels.face("left_console"))
	hands.pedals(m)
	handles(m)
	walls(m)
	closing(m)
	floor(m)
	harness(m)
	canopy(m)
	return m


def outside():
	# What the other views see of it through the glass, the pilot in the seat
	m = kit.Pit()
	panels.build(m)
	hands.stick(m, panels.face("right_console"))
	hands.throttles(m, panels.face("left_console"))
	walls(m)
	closing(m)
	return m


def given():
	# What cockpit.py and seat.py make, in Blender's axes and metres: the part that stands fixed and the head-up display's glass
	pit, glass = mesh.Part(), mesh.Part()
	cockpit.tub(pit)
	cockpit.hood(pit)
	cockpit.display(pit, glass)
	seat.build(pit, handle=False)
	return pit, glass


def whole(m, pit):
	# Every node's faces in Blender's axes, metres: {node: Part}
	out = {}
	for name, part in m.parts.items():
		one = out[name] = mesh.joining(part)
		one.vertices = [tuple(v) for v in metres(np.array(part.vertices))]
		one.flat = [np.asarray(q, float) / 1000 for q in one.flat]
	lift = np.array([rides(i) for i in pit.islands])
	for name, mine in (("fixed", ~lift), ("seat_bucket", lift)):
		out[name] = mesh.joining(unseen.left(pit, None, mine)[0], out[name])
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
			"screens": {n: faces(c) for n, c in sorted(m.screens.items())}, "lamps": lamps, "mirrors": [], "combiner": [combiner()], "window": window(parts), "sill": sill(parts),
		},
	}


def combiner():
	# The head-up display's glass, engine axes: its outline round
	q = shape.FACTS["cockpit"]["combiner"]["glass"]
	ring = cockpit.loop(q)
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


def sill(parts):
	# How low the pilot sees out, all round, as the J-15T's (its interior.py): by bearing from the nose, the height under which
	# the cockpit fills the view, both radians, and the higher of the two sides. From the floor up it is the first place with 8
	# degrees clear over it, and what stands higher at one bearing alone is left out, by the middle of each three. The helmet
	# shows nothing below it.
	corner, eye = corners(parts), np.array([(ORIGIN - EYE[0]) / 1000, EYE[2] / 1000, 0.0])
	heights, bearings, rows = np.arange(-60, 42, 1.0), np.arange(0, 185, 5.0), []
	for bearing in bearings:
		stopped = np.zeros(len(heights), bool)
		for side in (1, -1):
			a, b = np.radians(bearing) * side, np.radians(heights)
			off = (corner - eye) @ [-np.sin(a), 0, np.cos(a)]      # only what crosses the upright plane these lines lie in can stop one
			stopped |= struck(eye, eye + np.stack([np.cos(b) * np.cos(a), np.sin(b), np.cos(b) * np.sin(a)], 1) * 3, corner[(off.min(1) <= 1e-9) & (off.max(1) >= -1e-9)])
		rows.append(heights[next(i for i in range(len(heights) - 8) if not stopped[i : i + 8].any())] - 0.5)
	low = [rows[0], *(sorted(rows[i - 1 : i + 2])[1] for i in range(1, len(rows) - 1)), rows[-1]]
	return [[round(float(np.radians(b)), 4), round(float(np.radians(h)), 4)] for b, h in zip(bearings, low)]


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
