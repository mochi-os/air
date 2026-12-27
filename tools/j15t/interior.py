# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-15T's cockpit as the pilot sees it (claude/plans/air-j15t.md): panels.py lays interior.json's panels and the
# displays, hands.py the stick, throttles and pedals, and cockpit.py and seat.py what every other view shares: the tub, the
# coaming, the head-up display and the seat. Its points file is what the game reads (web/src/game/cockpit.ts). After the
# J-20's. numpy only; interior_build.py writes the model. Millimetres: aft of the radome's tip, out to starboard, up.
import itertools, math

import numpy as np

import airframe as shape
import canopy
import cockpit
import hands
import kit
import mesh
import panels
import seat

ORIGIN = 13460.0      # parts.py's, millimetres
EYE = np.array([shape.FACTS["cockpit"]["eye"][0], 0, shape.FACTS["cockpit"]["eye"][1]]) * 1000.0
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
	# The seat's own: the slide its motor runs it on; the two firing loops on their yoke between the thighs, pulled together, and the arming lever by the right knee
	at = lambda p: np.array([p[0], p[2], p[1]]) * 1000
	run = seat.TRAVEL * 1000
	m.joint("seat_bucket", at(seat.HOME), None, "slide", at(seat.BACK), "cockpit.seat_bucket", [[-1, -run], [0, 0], [1, run]])
	m.controls["seat_bucket"] = {"flown": True}
	up = at(seat.PULL)
	m.control("seat_ejection", at(seat.YOKE), "slide", up, [[0, 0], [1, 45]], parent="seat_bucket", positions=2, rest=0, grip=(at(seat.YOKE + seat.PULL * 0.045), 40))
	for z in (-1, 1):
		m.tube("seat_ejection", f"seat.handle.{z}", at_line(seat.smooth(seat.loops(z), 41)), 7.5, "red", 18)
		m.tube("seat_ejection", f"seat.handle.ferrule.{z}", at_line(seat.loops(z)[:2] - seat.PULL * 0.004), 9.0, "metal", 16)
	f = kit.Face((5036, 239, 476), (0, 1, 0), (-1, 0, 0.2))      # on a bracket off the seat's starboard side, where the hand falls
	m.solid("seat_bucket", "seat.safety.plate", f, kit.rectangle(34, 72, 5), -16, 3, "black", 1.2, foot=True)
	m.control("seat_safety", f.at(0, -20, 4), "rotate", f.normal, [[0, 0.45], [1, -0.45]], parent="seat_bucket", positions=2, rest=0, grip=(f.at(0, 8, 9), 14))
	m.turned("seat_bucket", "seat.safety.boss", f, 0, -20, [(8, 2.5), (8, 5), (6.5, 6)], "steel", 20)
	m.solid("seat_safety", "seat.safety", f, kit.rounded([(-5, -27), (5, -27), (7.5, 12), (0, 19), (-7.5, 12)], 3), 6, 12, "yellow", 1.2, foot=True)
	m.text("安全|SAFE", f, -10, 29, 2.4, node="seat_bucket", out=3.1)
	m.text("待发|ARMED", f, 9, 29, 2.4, node="seat_bucket", out=3.1)


def at_line(line):
	# Places in metres, aft, up, out, in the working frame
	return np.asarray(line, float)[:, [0, 2, 1]] * 1000


def wall(side, aft, high, off=0.0):
	# A place on the tub's side, as cockpit.tub leans it (from under its ledge out to the console's height), off it inboard
	z, h = cockpit.edge(aft / 1000)
	top, brow, out = (z - 0.07) * 1000, (h - 0.030) * 1000, 440.0
	k = np.clip((high - 600) / (brow - 600), 0, 1)
	return np.array([aft, side * (out + (min(top, 440.0) - out) * k - off), high])


def walls(m):
	# What lines the tub's sides over the consoles: riveted plates under the sill, a grab rail to starboard, to port the hose of
	# the lamp that hangs there, guessed from the Su-27's (su27-whole, su27-right)
	for side in (-1, 1):
		for i, (a, b) in enumerate(((4972, 5168), (5174, 5368), (5374, 5548))):
			mid = (a + b) / 2
			f = kit.Face(wall(side, mid, 655), (side, 0, 0), wall(side, mid, 670) - wall(side, mid, 640))
			low, high = -36, float(cockpit.edge(mid / 1000)[1]) * 1000 - 655 - 44
			long = (b - a) / 2
			m.solid("fixed", f"wall.plate.{side}.{i}", f, kit.rectangle(2 * long, high - low, 3) + [0, (high + low) / 2], -4, 2.0, "satin", 0.6)
			for u in np.arange(-long + 10, long - 6, 35.0):
				for v in (low + 7, high - 6):
					m.turned("fixed", f"wall.rivet.{side}.{i}.{v:.0f}.{u:.0f}", f, u, v, [(3.0, 1.8), (2.7, 2.8), (1.4, 3.4)], "satin", 8)
	hold = lambda a, h, off: wall(1, a, h, off)
	line = seat.smooth([hold(5200, 668, 3), hold(5200, 667, 20), hold(5212, 662, 27), hold(5270, 662, 27), hold(5328, 662, 27), hold(5340, 667, 20), hold(5340, 668, 3)], 40)
	m.tube("fixed", "wall.handle", line, 6.5, "steel", 16)
	for a in (5200, 5340):
		f = kit.Face(hold(a, 668, 2), (1, 0, 0), (0, 0, 1))
		m.solid("fixed", f"wall.handle.foot.{a}", f, kit.rectangle(26, 26, 5), -3, 4, "satin", 1.0)
	hold = lambda a, h, off: wall(-1, a, h, off)
	m.tube("fixed", "wall.lamp.hose", seat.smooth([hold(5300, 618, 10), hold(5262, 640, 13), hold(5225, 655, 15), hold(5180, 655, 16), hold(5130, 650, 18), hold(5088, 645, 22)], 60), [6.5 - 0.8 * (i % 2) for i in range(60)], "rubber", 12)
	end, way = hold(5088, 645, 22), np.array([-0.96, 0.16, 0.12])
	f = kit.Face(end, np.cross((0, 0, 1.0), way), np.cross(way, np.cross((0, 0, 1.0), way)))
	if f.normal @ way < 0:
		f = kit.Face(end, -f.across, f.up)
	m.turned("fixed", "wall.lamp", f, 0, 0, [(6, -4), (9, 2), (9, 16), (12, 20), (12, 40), (10.5, 42), (9.5, 38.5)], "black", 22, top="lens", smooth=False)
	m.box("fixed", "wall.lamp.clip", end + np.array([-14, -8, 0]), (5, 14, 12), "steel", bevel=2)


def closing(m):
	# Plain dark walls where no picture sees and a line of sight would reach the skin: beside the panel, under it and behind
	# the pedestal, and the footwell's fore end
	for side in (-1, 1):
		f = kit.Face((4742, side * 385, 640), (0, 1, 0), (-24, 0, 100))
		q = np.array([(-54, -60), (60, -60), (56, 0), (14, 62), (-54, 62)], float) * [side, 1]
		m.solid("fixed", f"fill.panel.{side}", f, q if side > 0 else q[::-1], -10, 0, "pit", 0.8, foot=True)
	m.box("fixed", "fill.pedestal", (4768, 0, 264), (16, 70, 160), "pit", bevel=4)      # its top inside the pedestal's leaning body, clear of its face
	# across the skin's edge at the windscreen's foot, over the bulkhead cockpit.tub ends the nose at
	aft, outs = cockpit.C["front"] * 1000 - 5, np.linspace(-240, 240, 17)
	under = shape.section(aft / 1000, False)
	top = [float(shape.at_side(under, abs(y) / 1000)[1][1]) * 1000 - 2 for y in outs]
	m.solid("fixed", "fill.windscreen", kit.Face((aft, 0, 0), (0, 1, 0), (0, 0, 1)), np.array([(-240, 540), (240, 540), *zip(outs[::-1], top[::-1])]), -5, 0, "black", 0, foot=True)


def floor(m):
	# The floor ahead of the seat: a ribbed heel plate for each foot, and plates screwed down between
	ground = cockpit.FLOOR * 1000 + 2.4
	for side in (-1, 1):
		f = kit.Face((4470, side * 150, ground), (0, 1, 0), (-1, 0, 0))
		m.solid("fixed", f"floor.heel.{side}", f, kit.rectangle(130, 300, 10), -1, 2.5, "steel", 1.0, foot=False)
		for v in np.arange(-137, 138, 12.5):
			m.solid("fixed", f"floor.rib.{side}.{v:.0f}", f, kit.rectangle(112, 4, 1.8) + [0, v], 2.2, 4.6, "steel", 0.9)
		for v in (-144, 144):
			for u in (-57, 57):
				m.screw("fixed", f"floor.heel.{side}.{v}.{u}", f.moved(0, 0, 2.5), u, v, 4.0)
		f = kit.Face((4756, side * 205, ground), (0, 1, 0), (-1, 0, 0))
		m.solid("fixed", f"floor.plate.{side}", f, kit.rectangle(210, 230, 8), -1, 1.8, "satin", 0.8, foot=False)
		for v in (-105, 0, 105):
			for u in (-96, 96):
				m.screw("fixed", f"floor.plate.{side}.{v}.{u}", f.moved(0, 0, 1.8), u, v, 4.0)


def assemble():
	m = kit.Pit()
	panels.build(m)
	hands.stick(m)
	hands.throttles(m, panels.face("left_console"))
	hands.pedals(m)
	handles(m)
	glasses(m)
	walls(m)
	closing(m)
	floor(m)
	return m


def outside():
	# What the other views see of it through the glass, the pilot in the seat
	m = kit.Pit()
	panels.build(m)
	hands.stick(m)
	hands.throttles(m, panels.face("left_console"))
	walls(m)
	closing(m)
	return m


def glasses(m):
	# The lid swings about its hinge as the exterior's does (parts.py); the mirrors the exterior carries on its bow ride it
	k = shape.FACTS["layout"]["canopy"]
	m.joint("canopy", np.array([k["hinge"][0], 0, k["hinge"][1]]) * 1000, None, "rotate", (0, 1, 0), "cockpit.canopy", [[0, 0], [1, k["angle"]]])
	m.controls["canopy"] = {"flown": True}


def given():
	# What cockpit.py and seat.py make, in Blender's axes and metres: {node: Part}, what stands fixed and what the seat's motor moves, and the head-up display's glass
	pit, bucket, glass = mesh.Part(), mesh.Part(), mesh.Part()
	cockpit.tub(pit)
	cockpit.coaming(pit)
	cockpit.display(pit, glass)
	cockpit.units(pit)
	seat.build(pit, handle=False, bucket=bucket)
	return {"fixed": pit, "seat_bucket": bucket}, glass


def whole(m, pit):
	# Every node's faces in Blender's axes, metres: {node: Part}
	out = {}
	for name, part in m.parts.items():
		one = out[name] = mesh.joining(part)
		one.vertices = [tuple(v) for v in metres(np.array(part.vertices))]
		one.flat = [np.asarray(q, float) / 1000 for q in one.flat]
	for name, part in pit.items():
		out[name] = mesh.joining(part, out[name]) if name in out else part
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
			"screens": {n: faces(c) for n, c in sorted(m.screens.items())}, "lamps": lamps, "mirrors": mirrors(place), "combiner": [combiner()], "window": window(parts), "sill": sill(parts),
			"dials": {n: {"centre": place(d["centre"]), "normal": heading(d["normal"]), "up": heading(d["up"]), "radius": round(d["radius"] / 1000, 5)} for n, d in sorted(m.dials.items())},
		},
	}


def mirrors(place):
	# The three mirrors on the canopy's bow, as canopy.mirrors stands them: each one's glass and its outline about its middle
	out = []
	for p, face, along, rise, wide, tall, outline in canopy.faces():
		at = np.array([p[0], p[2], p[1]]) * 1000 + np.array([face[0], face[2], face[1]]) * 1.2
		way = lambda v: heading(np.array([v[0], v[2], v[1]]))
		out.append({"at": place(at, "canopy"), "normal": way(face), "right": way(along), "up": way(rise), "size": [round(wide, 5), round(tall, 5)], "outline": [rounded(q) for q in outline(0.93)], "joint": "canopy"})
	return out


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
	# How low the pilot sees out, all round: by bearing from the nose, the height under which the cockpit fills the view, both
	# radians, and the higher of the two sides. A post or a handle across the view above that is no sill: from the floor up, it
	# is the first place with 8 degrees clear over it, and what stands higher at one bearing alone is left out, by the middle of
	# each three. The helmet's sight goes dark below it.
	corner, eye = corners(parts), np.array([(ORIGIN - EYE[0]) / 1000, EYE[2] / 1000, 0.0])
	heights, bearings = np.arange(-60, 42, 1.0), np.arange(0, 185, 5.0)
	rows = []
	for bearing in bearings:
		stopped = np.zeros(len(heights), bool)
		for side in (1, -1):
			a, b = np.radians(bearing), np.radians(heights)
			way = np.stack([np.cos(b) * np.cos(a), np.sin(b), np.cos(b) * np.sin(a) * side], 1)
			stopped |= struck(eye, eye + way * 3, corner)
		clear = next(i for i in range(len(heights) - 8) if not stopped[i:i + 8].any())
		rows.append(heights[clear] - 0.5)
	low = [rows[0], *(sorted(rows[i - 1:i + 2])[1] for i in range(1, len(rows) - 1)), rows[-1]]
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
