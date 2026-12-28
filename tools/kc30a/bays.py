# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The KC-30A's gear bays: their doors cut out of the built skin (cuts.py), what
# lines them, and the gear itself (gear.py) turned to its stowed place, with
# its joints. The port side's drawn and its lining, fittings and gear mirrored
# for the starboard; each side's doors keep their own skin and paint.
import math

import numpy as np

import airframe as shape
import cuts
import gear
from gear import FLIP, LATERAL, MAIN, NOSE, bar, hose, link, moved, plate, turning, unit
from mesh import Part, cap, loft

metres = shape.metres
DOORS = gear.SPEC["doors"]
ROUND = 3250.0    # the radius the belly is laid flat at, millimetres
SKIN = 0.045      # metres from the skin to a bay's lining behind it
FINISHES = ("leg", "chrome", "tyre", "rim", "cap", "brake", "hose", "link", "door", "well", "primer", "seal_black")


def working(v):
	# Blender's metres back to the working frame's millimetres
	v = np.asarray(v, float)
	return np.stack([shape.ORIGIN - v[..., 0] * 1000, v[..., 1] * 1000, v[..., 2] * 1000], -1)


_turns = np.linspace(math.pi, math.pi * 0.42, 2400)


def round_(s, y=None, z=None):
	# The belly laid flat, port side: how far round from the keel it stands so far out, or so high
	q = shape.fuselage(np.full(_turns.shape, float(s)), _turns)
	at = np.degrees(np.arctan2(q[:, 1], -q[:, 2]))
	k = int(np.argmax(q[:, 1] >= y)) if z is None else int(np.argmax(q[:, 2] >= z))
	if k == 0:
		return 0.0
	a, b = (q[k - 1, 1], q[k, 1]) if z is None else (q[k - 1, 2], q[k, 2])
	t = ((y if z is None else z) - a) / (b - a)
	return math.radians(at[k - 1] + (at[k] - at[k - 1]) * t) * ROUND


def skin(s, u):
	# The skin's own point there
	q = shape.fuselage(np.full(_turns.shape, float(s)), _turns)
	at = np.arctan2(q[:, 1], -q[:, 2]) * ROUND
	return np.array([float(s), np.interp(abs(u), at, q[:, 1]) * (1 if u >= 0 else -1), np.interp(abs(u), at, q[:, 2])])


def upper(y, s):
	# The wing's upper skin
	fore, aft = float(shape.WING_FORE(y)), float(shape.WING_AFT(y))
	return float(shape.wing(y, min((s - fore) / (aft - fore), 1.0), 1)[2])


def joined(s, side):
	# How far round the wing's skin meets the fairing's: its underside (-1) or its top (1)
	q = shape.fuselage(np.full(_turns.shape, float(s)), _turns)
	q = q[q[:, 1] > 2700][::12]
	off = np.array([z - (float(shape.under(y, s)) if side < 0 else upper(y, s)) for _, y, z in q])
	k = max(int(np.argmax(off >= 0)), 1)
	y, z = (q[k - 1] + (q[k] - q[k - 1]) * min(max(off[k - 1] / (off[k - 1] - off[k]), 0.0), 1.0))[1:]   # between the two samples, or the edge steps from station to station
	return math.atan2(y, -z) * ROUND


def beside(s, z):
	# How far out the lining behind the fairing's side stands, a little further in
	return skin(s, round_(s, z=z))[1] - SKIN * 1000 - 8


def outlines():
	# The openings, port side: the belly's as (station, round), the wing's as (station, out)
	spec = DOORS["main"]
	top = np.linspace(spec["fore"][-1][0], spec["aft"][0][0], 12)
	hinge = np.linspace(spec["aft"][-1][0], spec["fore"][0][0], 12)
	door = [(s, round_(s, z=z)) for s, z in spec["fore"][1:-1]] + [(s, joined(s, -1) + 8) for s in top] + [(s, round_(s, z=z)) for s, z in spec["aft"][:-1]] + [(s, round_(s, y=spec["hinge"])) for s in hinge]
	bay = room(-1)
	fore, aft = min(s for s, _ in bay), max(s for s, _ in bay)
	low, high = sorted((*np.linspace(fore, aft, 16), *(end + step for end in (top[0], top[-1]) for step in (-1, 1)))), np.linspace(aft, fore, 16)   # down past the door's top at its very ends: sooner, and the skin beside it is lost
	passage = [(s, joined(s, -1) - (25 if top[0] < s < top[-1] else -14)) for s in low] + [(s, _height(s, upper(beside(s, -1100), s) - MAIN["bay"]["roof"] + 24)) for s in high]
	ends = MAIN["bay"]["ends"]
	along = np.linspace(*ends, 14)
	lining = [(s, round_(s, y=MAIN["bay"]["keel"])) for s in along] + [(s, _height(s, MAIN["bay"]["roof_belly"])) for s in along[::-1]]
	nose, half = DOORS["nose"], DOORS["nose"]["half"]
	strip = lambda a, b, k: [(s, 0.0) for s in (a, b)] + [(s, k * round_(s, y=half)) for s in np.linspace(b, a, max(int((b - a) / 220), 2))]
	front = {}
	cut, wide = nose["notch"]
	for name, k in (("left", 1), ("right", -1)):   # the fore pair, notched behind for the drag stay, and a flap in the notch either side
		(a, b), slot = nose["fore"], [(s, k * round_(s, y=wide)) for s in np.linspace(cut, nose["fore"][1], 4)]
		front[f"gear_nose_door_fore_{name}"] = [(a, 0.0), (cut, 0.0)] + slot + strip(a, b, k)[2:]
		front[f"gear_nose_door_flap_{name}"] = [(cut, 0.0)] + slot + [(b, 0.0)]
		(a, b), r = nose["aft"], nose["corner"]   # the aft pair's corner by the hinge and the rear panel is rounded
		turn = [(b - r + r * math.cos(t), k * (round_(b - r + r * math.cos(t), y=half) - r + r * math.sin(t))) for t in np.linspace(0, math.pi / 2, 9)]
		front[f"gear_nose_door_{name}"] = [(a, 0.0), (b, 0.0)] + turn + [(s, k * round_(s, y=half)) for s in np.linspace(b - r, a, 4)[1:]]
	rear = np.linspace(*nose["rear"], 4)
	front["gear_nose_door_rear"] = [(s, -round_(s, y=half)) for s in rear] + [(s, round_(s, y=half)) for s in rear[::-1]]
	edge = np.linspace(nose["fore"][0] - 28, nose["rear"][1] + 28, 20)
	front["lining"] = [(s, -round_(s, y=half + 28)) for s in edge] + [(s, round_(s, y=half + 28)) for s in edge[::-1]]
	return {"door": door, "passage": passage, "lining": lining}, {"leg": DOORS["leg"], "upper": DOORS["upper"]["outline"], "lining": bay}, front


def seams():
	# The closed doors' edges on the skin, for the paint: the belly's as (N, 3), the wing's as (station, out)
	round_belly, wing, front = outlines()
	closed = lambda line: dense(list(line) + [line[0]], 60)
	out = [np.array([skin(s, k * u) for s, u in closed(round_belly["door"])]) for k in (1, -1)]
	out += [np.array([skin(s, u) for s, u in closed(line)]) for name, line in front.items() if name != "lining"]
	return {"belly": out, "wing": [np.array(closed(wing[k])) for k in ("leg", "upper")]}


def _height(s, z):
	return round_(s, z=z)


def room(side=-1):
	# The wing's bay from above: from the rear spar to behind the opening, open to
	# the belly's at its inner side, which follows the fairing where the wing's
	# underside (-1) or its top (1) meets it; the roof runs a little past the walls
	spec, past = MAIN["bay"], 16 if side > 0 else 0
	inner = lambda s: skin(s, joined(s, side))[1] - SKIN * 1000 - 8 - 2 * past
	fore = DOORS["leg"][6][0] - spec["fore"] - past
	aft = max(s for s, _ in DOORS["leg"]) + spec["aft"] + past
	out = max(y for _, y in DOORS["upper"]["outline"]) + spec["out"] + past
	return [(fore, inner(fore)), (fore, 3850.0), (fore + 200, 5180.0), (fore + 560, out - 120), (fore + 660, out), (aft - 80, out), (aft, out - 290)] + [(s, inner(s)) for s in np.linspace(aft, fore, 10)[:-1]]


def dense(line, step=350.0):
	line = [np.asarray(p, float) for p in line]
	out = []
	for a, b in zip(line, line[1:]):
		n = max(1, int(math.ceil(np.linalg.norm(b - a) / step)))
		out += [a + (b - a) * k / n for k in range(n)]
	return out + [line[-1]]


def wall(part, name, line, low, high, finish, inside, copy=0, open_=None):
	# An upright wall along a line seen from above, facing away from `inside`
	# (working frame); open_: which of its points ends on the fairing's side
	p = dense(line)
	rows = []
	for t in np.linspace(0, 1, 6):
		row = [[s, y, low(s, y) + (high(s, y) - low(s, y)) * t] for s, y in p]
		if open_ is not None:
			row[open_][1] = beside(row[open_][0], row[open_][2])
		rows.append(row)
	rings = metres(np.array(rows))
	loft(part, name, rings, finish, inside=metres(inside), copy=copy, smooth=False)


def mirrored(part, onto):
	# A part's faces across the middle, copies of its own
	v = np.array(part.vertices) * [1, -1, 1]
	base = len(onto.vertices)
	onto.vertices += [tuple(p) for p in v]
	for face, finish, flat, island, smooth in zip(part.faces, part.finishes, part.flat, part.islands, part.smooth):
		onto.faces.append([base + i for i in face[::-1]])
		onto.finishes.append(finish)
		onto.flat.append(flat[::-1])
		onto.islands.append(island)
		onto.copies.append(1)
		onto.smooth.append(smooth)


def belly(part, m):
	# The faces of the body's own skin the belly's openings may cross, and their plan
	v = working(np.array(part.vertices))
	low = np.array([v[f].mean(0) for f in part.faces])
	chosen = [k for k, name in enumerate(part.islands) if name.split(".")[0] in ("body", "nose") and low[k, 2] < 200]

	def plan(points):
		q = working(points)
		return np.stack([q[:, 0], np.arctan2(q[:, 1] * m, -q[:, 2]) * ROUND], -1)
	return chosen, plan


def under_wing(part, m, top=False):
	# The faces of a wing's own underside, or its top, and their plan
	v = working(np.array(part.vertices)) * [1, m, 1]
	chosen = []
	for k, name in enumerate(part.islands):
		if name.split(".")[0] in ("wing_left", "wing_right") and part.finishes[k] == "skin":
			q = v[part.faces[k]].mean(0)
			if q[1] < 7000 and q[0] > 25500 and (q[2] > (float(shape.under(q[1], min(q[0], float(shape.WING_AFT(q[1])) - 1))) + upper(q[1], q[0])) / 2) == top:
				chosen.append(k)
	return chosen, lambda points: working(points)[:, :2] * [1, m]


def openings(parts):
	# Every door's skin off the airframe's onto its own node, and the bays lined
	round_belly, wing, front = outlines()
	mine = {}   # what the starboard side copies: {node: Part}
	for side, m in (("left", 1), ("right", -1)):
		body, wing_ = parts["body"], parts[f"wing_{side}"]
		copy = int(m < 0)
		chosen, plan = belly(body, m)
		lining = cuts.carve(body, chosen, plan, round_belly, keep=True)["lining"]
		cut = cuts.carve(body, chosen, plan, {k: round_belly[k] for k in ("door", "passage")})
		laid = lambda v, m=m: np.stack([(working(v)[:, 0] - 26000) / 1000, np.arctan2(working(v)[:, 1] * m, -working(v)[:, 2]) * ROUND / 1000], -1)
		edges = np.array(dense(round_belly["door"] + round_belly["door"][:1], 40))
		near = lambda q, plan=plan: np.array([np.linalg.norm(edges - p, axis=1).min() < 30 for p in plan(q)])
		cuts.behind(body, "well_belly", lining, SKIN, "well", laid, "well", copy=copy, along=near)
		door = parts[f"gear_{side}_door"] = Part()
		cuts.lay(door, cut["door"])
		cuts.behind(door, "door_belly", cut["door"], DOORS["main"]["thick"] / 1000, "door", laid, "seal_black", 0.03, copy)
		chosen, plan = under_wing(wing_, m)
		hidden = lambda way: [(26300.0, 2300.0), (30200.0, 2300.0)] + [(s, skin(s, joined(s, way))[1] - (30 if way > 0 else SKIN * 1000 + 8)) for s in np.linspace(30200, 26300, 12)]   # beneath, as far in as its lining
		lining = cuts.carve(wing_, chosen, plan, wing, keep=True)["lining"]
		cut = cuts.carve(wing_, chosen, plan, {"leg": wing["leg"], "upper": wing["upper"], "hidden": hidden(-1)})
		over, plan_over = under_wing(wing_, m, True)
		roof = cuts.carve(wing_, over, plan_over, {"roof": room(1)}, keep=True)["roof"]
		cuts.carve(wing_, over, plan_over, {"hidden": hidden(1)})
		laid = lambda v, m=m: (working(v)[:, :2] * [1, m] - [26000, 0]) / 1000
		edges_wing = np.array(dense(wing["leg"] + wing["leg"][:1], 40) + dense(wing["upper"] + wing["upper"][:1], 40) + dense(wing["lining"][7:], 40))
		near = lambda q, plan=plan: np.array([np.linalg.norm(edges_wing - p, axis=1).min() < 30 for p in plan(q)])
		cuts.behind(wing_, "well_wing_floor", lining, SKIN - 0.005, "well", laid, "well", copy=copy, along=near)
		cuts.behind(wing_, "well_wing_roof", roof, SKIN + 0.01, "well", laid, copy=copy)   # under the roof of the flaps' cove
		for name, piece, thick in ((f"gear_{side}_door_leg", "leg", 0.04), (f"gear_{side}_door_upper", "upper", 0.018)):
			door = parts[name] = Part()
			cuts.lay(door, cut[piece])
			cuts.behind(door, f"door_{piece}", cut[piece], thick, "door", laid, "seal_black", 0.012, copy)
	chosen, plan = belly(parts["body"], 1)
	lining = cuts.carve(parts["body"], chosen, plan, front, keep=True)["lining"]
	cut = cuts.carve(parts["body"], chosen, plan, {k: v for k, v in front.items() if k != "lining"})
	laid = lambda v: np.stack([working(v)[:, 0] / 1000, plan(v)[:, 1] / 1000], -1)
	edges_front = np.array([p for k, v in front.items() if k != "lining" for p in dense(v + v[:1], 16)])
	cuts.behind(parts["body"], "well_nose", lining, 0.04, "well", laid, "well", along=lambda q: np.array([np.linalg.norm(edges_front - p, axis=1).min() < 14 for p in plan(q)]))
	for name, sheet in cut.items():
		parts[name] = Part()
		cuts.lay(parts[name], sheet)
		cuts.behind(parts[name], "door_" + name.removeprefix("gear_"), sheet, DOORS["nose"]["thick"] / 1000, "door", laid, "seal_black", 0.02)
	for node, fill in (("body", main_bay), ("wing_left", wing_bay)):
		mine[node] = Part()
		fill(mine[node])
	for node, part in mine.items():
		append(parts[node], part)
		mirrored(part, parts[node.replace("left", "right")])
	nose_bay(parts["body"])


def append(onto, part):
	base = len(onto.vertices)
	onto.vertices += part.vertices
	onto.faces += [[base + i for i in f] for f in part.faces]
	for field in ("finishes", "flat", "islands", "copies", "smooth"):
		getattr(onto, field).extend(getattr(part, field))


def main_bay(part):
	# The belly bay's roof, its wall by the keel and its ends, with the frames that cross them
	spec = MAIN["bay"]
	(fore, aft), roof, keel = spec["ends"], spec["roof_belly"], spec["keel"]
	out = lambda s: skin(s, round_(s, z=roof))[1] - 20
	s = np.linspace(fore, aft, 9)
	loft(part, "well_belly_roof", metres(np.array([[(x, y, roof) for y in np.linspace(keel, out(x), 5)] for x in s])), "well", inside=metres([28500, 2000, roof + 1000]), smooth=False)
	foot = lambda x: skin(x, round_(x, y=keel))[2] + SKIN * 1000 - 12
	loft(part, "well_belly_keel", metres(np.array([[(x, keel, foot(x) + (roof - foot(x)) * t) for t in (0, 0.33, 0.67, 1)] for x in s])), "well", inside=metres([28500, 0, -1800]), smooth=False)
	for name, x, back in (("fore", fore, -500), ("aft", aft, 500)):
		low, high = round_(x, y=keel), round_(x, z=roof)
		ring = [skin(x, u) for u in np.linspace(low, high, 24)]
		ring = [(x, p[1] - 30 * (k > 3), p[2] + 30) for k, p in enumerate(ring)] + [(x, keel, roof)]
		cap(part, f"well_belly_{name}", metres(np.array(ring)), "primer" if name == "fore" else "well", metres([x + back, 2000, -1800]))
	for k, x in enumerate(np.linspace(fore + 260, aft - 260, 8)):   # frames under the roof and down the keel's wall
		bar(part, "well_belly.beam", (x, keel + 10, roof - 26), (x, out(x) - 60, roof - 26), 30, "well", 6, copy=int(k > 0))
		bar(part, "well_belly.post", (x, keel + 24, foot(x) + 90), (x, keel + 24, roof - 30), 26, "well", 6, copy=int(k > 0))
	for k, (y, r) in enumerate(((1130, 24), (1190, 14), (2840, 30), (2915, 14))):
		hose(part, f"well_belly.pipe.{k}", [(fore + 40, y, roof - 70), (fore + 900, y, roof - 70), (aft - 900, y + 40, roof - 70), (aft - 40, y + 40, roof - 70)], r, "hose" if k == 1 else "leg")


def wing_bay(part):
	# The wing bay's walls, the leg's bearings in it, and what hangs on the rear spar
	line = room()
	low, high = lambda s, y: float(shape.under(y, s)) + 14, lambda s, y: upper(y, s) - 54   # just past the roof, and short of the flaps' cove over it
	middle = np.array([28000.0, 4500.0, -1300.0])
	back = lambda a, b: np.array([*((np.array(a) + b) / 2 + ((np.array(a) + b) / 2 - middle[:2]) * 3), -1300.0])
	for k, name, open_ in ((slice(0, 5), "spar", 0), (slice(4, 6), "out", None), (slice(5, 8), "aft", -1)):
		points = line[k]
		wall(part, f"well_wing_{name}", points, low, high, "well", back(points[0], points[-1]), open_=open_)
	# the primed inner end of the spar's face, and its stiffeners
	fore = line[0][0]
	for k, y in enumerate(np.arange(3420, 5700, 230.0)):
		s = float(np.interp(y, [p[1] for p in line[:5]], [p[0] for p in line[:5]]))
		bar(part, "well_wing.stiffener", (s + 8, y, low(s, y) + 40), (s + 8, y, high(s, y) - 30), 14, "well", 6, copy=int(k > 0))
	# the bearings the leg's trunnions turn in, on the spar's face and on the beam behind
	at, axis = np.array(MAIN["swing"]["at"], float), unit(MAIN["swing"]["axis"])
	for name, off, r in (("fore", -880, 116), ("aft", 440, 84)):
		p = at + axis * off
		for k in (1, -1):
			link(part, f"well_wing.bearing.{name}", p + axis * k * 34, p + axis * k * 34 + [0, 0, 330 if off < 0 else 260], r, r * 1.35, axis, 16, "well", copy=int(k < 0))
	aft = max(s for s, _ in line)
	bar(part, "well_wing.beam", (aft - 60, 4300, -1080), (aft - 60, 5650, -860), 70, "well", 8)
	# the side stay's fitting on the spar, the lock's and the actuator's
	top, way = np.array(MAIN["stay"]["top"], float), unit(MAIN["stay"]["fold"])
	for k in (1, -1):
		p = top + way * k * 146
		link(part, "well_wing.stay", p, p + [-185, 0, 200], 88, 150, way, 24, "well", copy=int(k < 0))
	top = np.array(MAIN["lock"]["top"], float)
	link(part, "well_wing.lock", top + [0, 0, 60], [top[0] - 420, top[1] + 40, top[2] + 320], 60, 90, LATERAL, 26, "well")
	top = np.array(MAIN["actuator"]["top"], float)
	for k in (1, -1):
		link(part, "well_wing.actuator", top + [k * 76, 0, 0], top + [k * 76, 40, 230], 64, 110, [1, 0, 0], 18, "well", copy=int(k < 0))
	# grey boxes, cable bundles and pipes along the spar
	for k, (y, z, wide, tall, deep) in enumerate(((4060, -985, 190, 110, 60), (4420, -960, 240, 90, 50), (4900, -930, 170, 130, 60))):
		s = float(np.interp(y, [p[1] for p in line[:5]], [p[0] for p in line[:5]]))
		plate(part, f"well_wing.box.{k}", [(-wide / 2, -tall / 2), (wide / 2, -tall / 2), (wide / 2, tall / 2), (-wide / 2, tall / 2)], (s + 10 + deep / 2, y, z), LATERAL, [0, 0, 1], deep / 2, "door", 6)
	for k in range(5):
		z, r = -1090 - 62 * k, (9, 7, 10, 7, 9)[k]   # close along the spar, behind where the stay folds
		hose(part, f"well_wing.pipe.{k}", [(float(np.interp(y, [p[1] for p in line[:5]], [p[0] for p in line[:5]])) + 26 + r, y, z + up) for y, up in ((3320, -260), (3840, -120), (4500, 20), (5170, 130))], r, ("leg", "hose", "link", "hose", "leg")[k])
	for k, (y, s, long) in enumerate(((3700, 27500, 1100), (4500, 27150, 950), (5000, 27250, 880))):   # clear of the actuator
		hose(part, f"well_wing.loop.{k}", [(s + long * t, y + out, upper(y, s + long * t) - down) for t, out, down in ((0, 0, 70), (0.3, 60, 130), (0.65, 40, 140), (1, -30, 75))], 12, "hose")


def nose_bay(part):
	# The nose bay's walls and roof, one trough along the middle, its ends, and the leg's bearings
	roof, half = np.array(NOSE["bay"]["roof"], float), DOORS["nose"]["half"] + 28
	fore, aft = DOORS["nose"]["fore"][0] - 28, DOORS["nose"]["rear"][1] + 28
	high = lambda s: float(np.interp(s, roof[:, 0], roof[:, 1]))
	foot = lambda s: skin(s, round_(s, y=half))[2] + 30
	rings = []
	for s in np.unique(np.concatenate([np.linspace(fore, aft, 13), [4660.0]])):
		a, b = foot(s), max(high(s), foot(s) + 20)
		rings.append([(s, -half, a), (s, -half, (a + b) / 2), (s, -half, b), (s, 0, b), (s, half, b), (s, half, (a + b) / 2), (s, half, a)])
	p = metres(np.array(rings))
	loft(part, "well_nose.trough", p, "well", inside=metres([5200, 0, 40000]), smooth=False, round_=3)
	for name, s, back in (("fore", fore, -500), ("aft", aft, 500)):
		low = [skin(s, u) + [0, 0, 30] for u in np.linspace(-round_(s, y=half), round_(s, y=half), 9)]
		top = max(high(s), foot(s) + 20)
		cap(part, f"well_nose.{name}", metres(np.array(low + [np.array([s, half, top]), np.array([s, -half, top])])), "well", metres([s + back, 0, -2000]))
	at = np.array([NOSE["swing"]["at"][0], 0, NOSE["swing"]["at"][1]], float)
	for k in (1, -1):
		copy = int(k < 0)
		link(part, "well_nose.bearing", at + LATERAL * k * 640, at + LATERAL * k * 640 + [60, 0, 260], 110, 150, LATERAL, 30, "well", copy=copy)
		top = np.array([NOSE["stay"]["top"][0], 0, NOSE["stay"]["top"][1]], float)
		link(part, "well_nose.stay", top + LATERAL * k * 650, top + LATERAL * k * 650 + [-40, 0, 240], 80, 130, LATERAL, 26, "well", copy=copy)
		for n, s in enumerate(np.arange(3950, 7100, 420.0)):
			if high(s) - foot(s) > 260:
				bar(part, "well_nose.frame", (s, k * (half - 16), foot(s) + 60), (s, k * (half - 16), high(s) - 20), 18, "well", 6, copy=int(k < 0 or n > 0))
		for n, (z, r) in enumerate(((-1560, 16), (-1640, 10), (-1720, 13))):
			hose(part, f"well_nose.pipe.{n}", [(4300, k * (half - 48), z + 300), (4900, k * (half - 48), z + 120), (5900, k * (half - 48), z), (6900, k * (half - 48), z - 180)], r, "hose" if n == 1 else "leg", copy=copy)


def hinged(points, stations):
	# A hinge line along the skin: a point on it and its way, from the skin's own points at two stations
	a, b = (np.asarray(points(s), float) for s in stations)
	return (a + b) / 2, unit(b - a)


def assemble(parts):
	# The gear's members and doors' fittings, port side, turned from hanging to stowed, and the starboard's mirrored
	rig = gear.assembled()
	rest = rig.stowed()
	made = {name: Part() for name in rig.joints}
	gear.main_members(made)
	gear.nose_members(made)
	struts = made["gear_left_door_leg"] = Part()
	door_fittings(struts, rest)
	rest["gear_left_door_leg"] = rest["gear_left"]
	for name, part in made.items():
		if not part.faces:
			continue
		v = working(np.array(part.vertices)) * FLIP
		part.vertices = [tuple(p) for p in metres(moved(rest[name], v) * FLIP)]
		append(parts.setdefault(name, Part()), part)
		if name.startswith("gear_left"):
			mirrored(part, parts.setdefault(name.replace("left", "right"), Part()))
	extra = Part()
	belly_fittings(extra)
	append(parts["gear_left_door"], extra)
	mirrored(extra, parts["gear_right_door"])


def door_fittings(part, rest):
	# What holds the leg's door off the leg, gear down
	back = np.linalg.inv(rest["gear_left"])
	for k, (s, y, z, up) in enumerate(((27900, 4450, -2450, 0), (28500, 4350, -2600, 0), (28150, 3700, -3260, 0), (28560, 3640, -3300, 0))):
		foot = np.array([s, y, float(shape.under(y, s)) + 46])
		at = moved(back, foot * FLIP) * FLIP
		leg = np.array([MAIN["pivot"]["hanging"][0] - MAIN["pivot"]["rake"] * (z - MAIN["pivot"]["hanging"][2]) + (at[0] - 28500) * 0.12, gear.SIDE + 160, z])
		bar(part, "door.strut", leg, at, 22, "leg", 10, copy=int(k > 0))
		gear.turned(part, "door.pad", at, leg - at, [(0, 52), (12, 48), (20, 26)], "door", 12, copy=int(k > 0))


def belly_fittings(part):
	# The belly door's frames, its hinge arms and the strut that works it, shut
	spec = DOORS["main"]
	inner = lambda s, y, off: skin(s, round_(s, y=y)) + np.array([0, -0.45, 0.89]) * off * (1 if y < 2300 else 0) + np.array([0, -0.8, 0.6]) * off * (1 if y >= 2300 else 0)
	for k, s in enumerate(np.linspace(27050, 29700, 7)):
		hose(part, "door_belly.rib", [inner(s, y, spec["thick"] + 6) for y in (1290, 1600, 1950, 2280, 2560, 2760)], 16, "door", 6, copy=int(k > 0))
	for k, y in enumerate((1560, 2200)):
		hose(part, "door_belly.rail", [inner(s, y, spec["thick"] + 6) for s in (26900, 27600, 28400, 29200, 29800)], 12, "door", 6, copy=int(k > 0))
	for k, s in enumerate((26900, 28350, 29750)):
		link(part, "door_belly.hinge", skin(s, round_(s, y=spec["hinge"])) + [0, 6, 100], inner(s, 1620, spec["thick"] + 24), 46, 40, [1, 0, 0], 22, "door", 1.1, copy=int(k > 0))


def joints():
	# {joint: (its rig entry, its node's origin in the working frame, its parent)}, both sides
	number = lambda v: [round(float(x), 5) + 0.0 for x in v]
	rig = gear.assembled()
	rest, out = rig.stowed(), {}

	def pruned(keys):
		# only the keys a straight line between the rest does not already pass through
		keep = [0]
		for k in range(1, len(keys) - 1):
			(a, x), (b, y), (c, z) = keys[keep[-1]], keys[k], keys[k + 1]
			if abs(x + (z - x) * (b - a) / (c - a) - y) > 1e-7:
				keep.append(k)
		return [[round(float(a), 5), round(float(b), 6) + 0.0] for a, b in (keys[k] for k in keep + [len(keys) - 1])]

	def add(name, motion, axis, origin, parent, drive, keys):
		# axis and origin as the port side stands at rest, s forward; the starboard's mirrored
		axis, origin = np.asarray(axis, float), np.asarray(origin, float) * FLIP
		for side, m in (("left", 1), ("right", -1)):
			if m < 0 and "left" not in name:
				continue
			turn = axis * ([m, 1, m] if motion == "rotate" else [1, m, 1])
			swap = lambda text: text.replace("left", side) if text else text
			entry = {"motion": motion, "axis": number((turn[0], turn[2], -turn[1])), "drive": swap(drive), "keys": keys} if motion else None
			out[swap(name)] = (entry, tuple(origin * [1, m, 1]), swap(parent))

	for name, (motion, axis, origin, parent, drive, inputs, outputs) in rig.joints.items():
		held = rest.get(parent, np.eye(4))
		still = float(np.interp(0.0, inputs, outputs))
		values = (outputs - still) / (1000 if motion == "slide" else 1)
		add(name, motion, held[:3, :3] @ axis, moved(held, origin), parent or (None if name.startswith("gear_nose") else "flex_gear_left"), drive, pruned(list(zip(inputs, values))))
	add("gear_left_door_leg", None, [1, 0, 0], moved(rest["gear_left"], np.array(MAIN["swing"]["at"], float) * FLIP), "gear_left", None, None)
	(at, way), turn = DOORS["upper"]["hinge"], math.radians(DOORS["upper"]["swing"])
	add("gear_left_door_upper", "rotate", unit(np.array(way) * FLIP) * -1, np.array(at) * FLIP, "flex_gear_left", "gear.main", [[0.0, 0.0], [1.0, round(turn * falling(at, way, (28000, 5000, -1500)), 6)]])
	# the big doors stand open while the legs pass and shut again behind them
	start, end = gear.SPEC["motion"]["stroke"]["legs"]
	opened = lambda v: [[0.0, 0.0], [start, round(v, 6)], [end, round(v, 6)], [1.0, 0.0]]
	spec = DOORS["main"]
	at, way = hinged(lambda s: skin(s, round_(s, y=spec["hinge"])), (26700, 29900))
	add("gear_left_door", "rotate", unit(way * FLIP) * -1, at * FLIP, None, "gear.doors", opened(math.radians(spec["swing"]) * falling(at, way, (28300, 2600, -2900))))
	spec = DOORS["nose"]
	for name, stations, angle in (("gear_nose_door_fore_left", (3700, 5900), spec["open"]), ("gear_nose_door_left", (6150, 6700), spec["lean"])):
		at, way = hinged(lambda s: skin(s, round_(s, y=spec["half"])), stations)
		turn = math.radians(angle) * falling(at, way, (at[0], 0, at[2] - 80))
		add(name, "rotate", unit(way * FLIP) * -1, at * FLIP, None, "gear.doors" if "fore" in name else "gear.nose", opened(turn) if "fore" in name else [[0.0, 0.0], [1.0, round(turn, 6)]])
	for side, k in (("left", 1), ("right", -1)):   # the notch's flaps, on the doors they shut, turned up beside the stay before those come to
		at, way = hinged(lambda s: skin(s, k * round_(s, y=spec["notch"][1])), (spec["notch"][0], spec["fore"][1]))
		turn = -math.radians(spec["flap"]) * falling(at, way, (at[0], 0, at[2] - 40))
		out[f"gear_nose_door_flap_{side}"] = ({"motion": "rotate", "axis": number((lambda t: (t[0], t[2], -t[1]))(unit(way * FLIP) * -1)), "drive": "gear.nose", "keys": [[0.0, 0.0], [0.6, 0.0], [1.0, round(turn, 6)]]}, tuple(at), f"gear_nose_door_fore_{side}")
	# the rear panel turns about the one centre that takes its shut ends to its hanging ones
	(aft, held_, foot) = (np.array([-s, 0, z], float) for s, z in spec["panel"])
	fore = np.array([-spec["rear"][0], 0, skin(spec["rear"][0], 0)[2]])
	turn = gear.angle(fore - aft, foot - held_, LATERAL)
	if turn > 0 and (foot - fore)[2] < 0:   # down and aft, its foot leading
		turn = turn
	half, middle = (held_ - aft) / 2, (held_ + aft) / 2
	centre = middle + np.cross(LATERAL, half) / math.tan(turn / 2)
	add("gear_nose_door_rear", "rotate", LATERAL, centre, None, "gear.nose", [[0.0, 0.0], [1.0, round(float(turn), 6)]])
	return out


def falling(at, way, point):
	# Which way about (minus) a hinge's line lowers a point: 1 or -1
	at, point = np.array(at, float) * FLIP, np.array(point, float) * FLIP
	return 1 if moved(turning(unit(np.array(way, float) * FLIP) * -1, 0.01, at), point)[2] < point[2] else -1
