# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35B's powered lift (facts.json `lift`, `swivel`): the fan behind the cockpit with its door, its white lip, its blades and the box of
# vanes under it; the engine's extra intake and its two doors; the roll posts' doors under the wings; and the tail's lower half, which opens
# for the engine's pipe to turn down. In the measuring frame, doors shut and the pipe straight. numpy only.
import numpy as np

import airframe
import doors
import nozzle
import swivel
from solids import alike, beam, box, closed, mirrored, quads, real, rings, round_, triangles, tube, turning, unit

F, S = airframe.FACTS.get("lift"), airframe.FACTS.get("swivel")        # only the B has them
X, Y, Z = np.eye(3)
AXIS = airframe.FACTS["nozzle"]["axis"]
SIDES = (("left", 1), ("right", -1))
PAIRS = {"auxiliary": "auxiliary_door_", "exhaust": "fan_exhaust_door_", "tail": "nozzle_door_", "roll": "roll_door_"}


def outline(name):
	return np.array(F[name]["outline"], float)


def both(items):
	return [(np.concatenate([t, mirrored(t)]), f) for t, f in items]


def up(t):
	return np.where((np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2] < 0)[:, None, None], t[:, ::-1], t)


def down(t):
	return up(t)[:, ::-1]


def toward(t, place):
	# Faces turned to look at a place, or at each one's own
	return np.where((((place - t.mean(1)) * np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])).sum(1) < 0)[:, None, None], t[:, ::-1], t)


def facing(t, place):
	return alike(t, toward(t, place))


def eased(u):
	u = np.clip(u, 0, 1)
	return u * u * (3 - 2 * u)


class Lid:
	# The closed skin over an opening as heights over the plan, from the pieces cut out of it
	def __init__(self, piece, step=0.5):
		p = piece.reshape(-1, 3)
		self.low, self.step = p[:, :2].min(0) - step, step
		count = np.ceil((p[:, :2].max(0) - self.low) / step).astype(int) + 2
		total, weight = np.zeros(count), np.zeros(count)
		for a, b, c in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (0.5, 0.5, 0), (0, 0.5, 0.5), (0.5, 0, 0.5), (1 / 3, 1 / 3, 1 / 3)):
			q = piece[:, 0] * a + piece[:, 1] * b + piece[:, 2] * c
			i, j = np.round((q[:, :2] - self.low) / step).astype(int).T
			np.add.at(total, (i, j), q[:, 2])
			np.add.at(weight, (i, j), 1.0)
		while (weight == 0).any():        # carried outward, so that places just past the edge have a height too
			t, w = np.pad(total, 1), np.pad(weight, 1)
			near, count_ = sum(np.roll(t, d, (0, 1)) for d in ((1, 0), (-1, 0), (0, 1), (0, -1)))[1:-1, 1:-1], sum(np.roll(w, d, (0, 1)) for d in ((1, 0), (-1, 0), (0, 1), (0, -1)))[1:-1, 1:-1]
			empty = (weight == 0) & (count_ > 0)
			total[empty], weight[empty] = near[empty] / count_[empty], 1.0
		self.up = total / weight

	def __call__(self, s, y):
		u, v = (np.asarray(s, float) - self.low[0]) / self.step, (np.asarray(y, float) - self.low[1]) / self.step
		u, v = np.clip(u, 0, self.up.shape[0] - 1.001), np.clip(v, 0, self.up.shape[1] - 1.001)
		i, j = u.astype(int), v.astype(int)
		u, v = u - i, v - j
		return self.up[i, j] * (1 - u) * (1 - v) + self.up[i + 1, j] * u * (1 - v) + self.up[i, j + 1] * (1 - u) * v + self.up[i + 1, j + 1] * u * v


def edges(skins, line, held=False):
	# The edges an opening leaves in what is left of some skins, or those of what it held: their two ends, and the way out at each. The
	# middle line, which closes half an outline, is no edge
	out = []
	for t in skins:
		t = t[doors.beside(t, line, 4.0)]
		if not len(t):
			continue
		at, n = doors.rim(t, line), doors.normals(t)
		i, j, k = at[:, 0], at[:, 1], (at[:, 1] + 1) % 3
		if held:        # the piece's edges run the other way round
			j, k = k, j
		out_ = (np.abs(t[i, j, 1]) > 1e-6) | (np.abs(t[i, k, 1]) > 1e-6)
		i, j, k = i[out_], j[out_], k[out_]
		out.append((t[i, j], t[i, k], n[i, j], n[i, k]))
	return tuple(np.concatenate(v) for v in zip(*out))


def draped(p, q, rows):
	# Strips from a run of edges down through rows of places, each a function of the edge's ends
	a = [(row(p), row(q)) for row in rows]
	return [real(np.concatenate([doors.strip(b, a_, c, d)])) for (a_, b), (c, d) in zip(a, a[1:])]


def ribbon(points, wide, thick, side):
	# A flat arm bent along places in the plane square to `side`: `wide` in the plane, `thick` across it
	p, side = np.asarray(points, float), unit(side)
	way = np.gradient(p, axis=0)
	way /= np.linalg.norm(way, axis=1)[:, None]
	out = np.cross(way, side)
	w = np.broadcast_to(np.asarray(wide, float), len(p))[:, None] / 2
	ring = [p + out * w * a + side * thick / 2 * b for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
	return rings(np.stack(ring, 1))


def bowed(points, times=5):
	# A smooth curve through places
	p = np.asarray(points, float)
	q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
	t = np.linspace(0, 1, times, endpoint=False)[:, None]
	runs = [0.5 * (2 * q[i] + (q[i + 1] - q[i - 1]) * t + (2 * q[i - 1] - 5 * q[i] + 4 * q[i + 1] - q[i + 2]) * t**2 + (3 * q[i] - q[i - 1] - 3 * q[i + 1] + q[i + 2]) * t**3) for i in range(1, len(q) - 2)]
	return np.concatenate([*runs, p[-1:]])


def upright(profile, count=72, middle=None):
	# A surface about the fan's line, through [up, radius] places
	a = np.linspace(0, 2 * np.pi, count + 1)
	s = F["fan"]["at"] if middle is None else middle
	return triangles(np.stack([np.stack([s - r * np.cos(a), r * np.sin(a), np.full(len(a), float(z))], -1) for z, r in profile]))


def outward(t, middle=None):
	c = t.mean(1) - [F["fan"]["at"] if middle is None else middle, 0, 0]
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	flat = np.abs(n[:, 2]) > 0.999 * np.linalg.norm(n, axis=1)
	return np.where((((n * (c * [1, 1, 0])).sum(1) < 0) & ~flat)[:, None, None], t[:, ::-1], t)


def panned(piece, line, thick, pan):
	# A door of what was cut out, with a raised pan on its inside: {finish: triangles}
	made = doors.door(piece, line, thick)
	inner = np.array(pan["outline"], float)
	_, held = doors.cut(piece, inner, above=np.cross(piece[:, 1] - piece[:, 0], piece[:, 2] - piece[:, 0])[:, 2].sum() > 0)
	raised = doors.door(held, inner, thick + pan["high"], lip=thick * 0.8, draw=pan["draw"])
	return {"skin": made["skin"], "white": np.concatenate([made["white"], raised["white"]])}


# --- the fan ---

def lipped(rim, lid):
	# The white lip from the opening's edge in to the fan's throat
	f = F["fan"]
	middle, r, top, round__ = f["at"], f["throat"], f["top"], f["round"]
	p, q, n, m = rim
	normal = {tuple(np.round(a, 4)): b for a, b in zip(np.concatenate([p, q]), np.concatenate([n, m]))}
	out = lambda v: np.array([normal[tuple(np.round(a, 4))] for a in v])
	land = lambda v: v - out(v) * F["land"]

	def between(u):
		def row(v):
			a = land(v)
			way = a[:, :2] - [middle, 0]
			far = np.linalg.norm(way, axis=1)[:, None]
			end = way / far * (r + round__)
			plan = way * (1 - u) + end * u
			z = a[:, 2] + (top - a[:, 2]) * eased(u)
			s, y = plan[:, 0] + middle, plan[:, 1]
			return np.stack([s, y, np.minimum(z, np.where(u < 0.02, 99, lid(s, np.abs(y)) - F["land"] - 0.1))], 1)
		return row

	def rolled(turn, fall=0.0):
		def row(v):
			way = land(v)[:, :2] - [middle, 0]
			way /= np.linalg.norm(way, axis=1)[:, None]
			at = way * (r + round__ * (1 - np.sin(turn)))
			return np.stack([at[:, 0] + middle, at[:, 1], np.full(len(v), top - round__ * (1 - np.cos(turn)) - fall)], 1)
		return row
	skin = draped(p, q, [lambda v: v, lambda v: v - out(v) * 0.2])
	white = draped(p, q, [lambda v: v - out(v) * 0.2, land] + [between(u) for u in np.linspace(0, 1, 9)] + [rolled(t) for t in np.radians([22.5, 45, 67.5, 90])] + [rolled(np.pi / 2, 1.8)])
	heart = np.array([middle, 0, top + 14.0])
	return [(facing(np.concatenate(skin), heart), "skin"), (facing(np.concatenate(white), heart), "white")]


def bladed(count, z, inner, outer, chord, lean, thick, turn=0.0, camber=0.0):
	# A row of blades about the fan's line: chord and lean from upright (degrees) at the root and the tip
	made, middle = [], F["fan"]["at"]
	for k in range(count):
		a = np.radians(turn + k * 360.0 / count)
		out, round__ = np.array([-np.cos(a), np.sin(a), 0]), np.array([np.sin(a), np.cos(a), 0])
		rows = []
		for u in np.linspace(0, 1, 4):
			r, c, t = inner + (outer - inner) * u, chord[0] + (chord[1] - chord[0]) * u, np.radians(lean[0] + (lean[1] - lean[0]) * u)
			along, across = -Z * np.cos(t) + round__ * np.sin(t), Z * np.sin(t) + round__ * np.cos(t)
			b = thick * (1.2 - 0.5 * u)
			ring = [(-0.5, 0.0), (-0.35, 0.42), (0.0, 0.5), (0.5, 0.06), (0.5, -0.06), (0.0, -0.5), (-0.35, -0.42)]
			rows.append([[middle, 0, z] + out * r + along * c * x + across * (b * w + camber * c * (0.25 - x * x)) for x, w in ring])
		made.append(rings(rows))
	return np.concatenate(made)


def shaft():
	# What stands in the fan's throat: {node: items}
	f = F["fan"]
	r, middle = f["throat"], f["at"]
	wall = outward(upright([[f["top"] - 3.0, r + 0.12], [f["floor"], r + 0.12]]))[:, ::-1]
	nose = outward(upright(f["spinner"]))
	g = f["guides"]
	guides = bladed(g["count"], g["up"], f["spinner"][-1][1] - 0.3, r + 0.1, g["chord"], g["lean"], g["thick"], g["turn"])
	pivots = []
	for k in range(g["count"]):
		a = np.radians(g["turn"] + k * 360.0 / g["count"])
		out = np.array([-np.cos(a), np.sin(a), 0])
		pivots.append(tube(np.array([middle, 0, g["up"]]) + out * (r + 0.3), np.array([middle, 0, g["up"]]) + out * (r - 0.25), 1.05, n=12))
	b = F["stators"]
	still = bladed(b["count"], b["up"], b["inner"], r, b["chord"], b["lean"], b["thick"])
	case = outward(upright(b["case"]))
	fixed = [(wall, "steel"), (nose, "fan"), (guides, "fan"), (np.concatenate(pivots), "steel"), (still, "titanium"), (case, "dark")]
	out = {}
	for name in ("first", "second"):
		e = F["rotors"][name]
		hub = outward(upright([[e["up"] + 3.2, 0.1], [e["up"] + 3.2, e["inner"] - 0.4], [e["up"] + 2.6, e["inner"]], [e["up"] - 2.6, e["inner"]], [e["up"] - 3.0, e["inner"] - 0.4], [e["up"] - 3.0, 0.1]]))
		level = np.abs(hub[..., 2].max(1) - hub[..., 2].min(1)) < 1e-6
		hub[level] = np.where((hub[level][:, 0, 2] > e["up"])[:, None, None], up(hub[level]), down(hub[level]))
		out["fan_" + name] = [(bladed(e["count"], e["up"], e["inner"] - 0.3, r - 0.25, e["chord"], e["lean"], e["thick"], camber=e["camber"]), "titanium"), (hub, "steel")]
	return fixed, out


def boxed(rim, piece):
	# The box of vanes under the fan, the plate behind it and what closes the space round it: (items, {node: items})
	b, f = F["box"], F["fan"]
	fore, aft = b["span"]
	wide, top, foot = b["half"], b["top"], b["foot"]
	a = np.linspace(0, 2 * np.pi, 73)
	round__ = np.stack([f["at"] - (f["throat"] + 0.12) * np.cos(a), (f["throat"] + 0.12) * np.sin(a)], -1)
	c, h = (fore + aft) / 2, (aft - fore) / 2
	k = 1 / np.maximum(np.abs(np.cos(a)) / h, np.abs(np.sin(a)) / wide)
	square = np.stack([c - k * np.cos(a), k * np.sin(a)], -1)
	rows = [np.concatenate([round__ * (1 - e) + square * e, np.full((73, 1), f["floor"] + (top - f["floor"]) * u)], 1) for u, e in ((u, float(eased(u))) for u in np.linspace(0, 1, 7))]
	heart = np.array([c, 0, 0.0])
	inside = lambda t: toward(t, t.mean(1) * [0, 0, 1] + heart)
	duct = inside(triangles(np.stack(rows)))
	thick = b["wall"]
	walls = []        # each a slab from the space's roof to the box's foot
	for y in (wide + thick / 2, -wide - thick / 2):
		walls.append(box([c, y, (top + foot) / 2], X, Z, (2 * h + 2 * thick, top - foot, thick), 0.1))
	for s, low in ((fore - thick / 2, foot), (aft + thick / 2, foot + 0.6)):
		walls.append(box([s, 0, (top + low) / 2], Y, Z, (2 * wide, top - low, thick), 0.1))
	walls.append(box([c, 0, (top + foot) / 2], X, Z, (2 * h, top - foot, b["keel"]), 0.1))
	fixed = [(duct, "dark")]
	p, q, n, m = rim
	normal = {tuple(np.round(v, 4)): w for v, w in zip(np.concatenate([p, q]), np.concatenate([n, m]))}
	out = lambda v: np.array([normal[tuple(np.round(w, 4))] for w in v])
	behind = (p[:, 0] > b["aft"] - 0.1) & (q[:, 0] > b["aft"] - 0.1)        # the opening's rear edge, which the sloping plate comes down to
	lipped_ = lambda v: v - out(v) * 0.2
	skin = np.concatenate([draped(p, q, [lambda v: v, lipped_])[0]])
	roof = F["roof"]
	rise = lambda v: np.stack([v[:, 0], v[:, 1], np.full(len(v), roof)], 1)
	inner = b["outer"]
	meet = lambda v: np.stack([np.full(len(v), aft + thick), v[:, 1] * (wide + thick) / inner, np.full(len(v), foot + 0.6)], 1)
	plate = np.concatenate(draped(p[behind], q[behind], [lipped_, lambda v: v - out(v) * F["land"], meet]))
	plate = alike(plate, down(plate))
	low = np.array([c, 0, -40.0])
	white = facing(np.concatenate(draped(p[~behind], q[~behind], [lipped_, rise])), np.array([c, 0, roof - 8]))
	over = piece.copy()        # the ceiling round the box
	over[..., 2] = roof
	over, _ = doors.cut(down(over), [[fore - thick, -1.0], [aft + thick, -1.0], [aft + thick, wide + thick], [fore - thick, wide + thick]])
	fixed += both([(facing(skin, low), "skin"), (plate, "white"), (white, "white"), (over, "white")])
	fixed.append((np.concatenate(walls), "white"))
	holes = []
	for y0, y1 in b["holes"]["across"]:
		share = [(s - aft - thick) / (b["holes"]["end"] - aft - thick) for s in b["holes"]["along"]]
		z = [foot + 0.6 + (b["holes"]["low"] - foot - 0.6) * u - 0.06 for u in share]
		s0, s1 = b["holes"]["along"]
		q_ = np.array([[s0, y0, z[0]], [s1, y0, z[1]], [s1, y1, z[1]], [s0, y1, z[0]]])
		holes.append(np.stack([q_[[0, 1, 2]], q_[[0, 2, 3]]]))
	fixed.append((down(np.concatenate(holes)), "dark"))
	v, vanes, discs = F["vanes"], {}, []
	for k in range(v["count"]):
		s = fore + (aft - fore) * (k + 0.5) / v["count"] + v["shift"]
		halves = []
		for y0, y1 in ((b["keel"] / 2 + 0.1, wide - 0.1), (-wide + 0.1, -b["keel"] / 2 - 0.1)):
			rows = []
			for y in (y0, y1):
				rows.append([[s + v["camber"] * (0.25 - (x - 0.5) ** 2) * 4 + w, y, v["up"] + (v["ahead"] - x) * v["chord"]] for x, w in ((0, 0), (0.08, 0.42), (0.35, 0.5), (0.7, 0.3), (1, 0.05), (1, -0.05), (0.7, -0.25), (0.35, -0.4), (0.08, -0.36))])
			halves.append(rings(rows))
		vanes[f"fan_vane_{k + 1}"] = [(np.concatenate(halves), "fan")]
		for y, way in ((wide, -1), (b["keel"] / 2, 1)):
			for port in (1, -1):
				discs.append(tube([s, port * y, v["up"]], [s, port * (y + way * 0.12), v["up"]], 1.5, n=14))
	fixed.append((np.concatenate(discs), "dark"))
	return fixed, vanes


def pivots():
	# The rods that hold the fan's door open, port: the place the jack swings about, the rod's eye shut, and where both stand against the drive
	j, d = F["jack"], F["fan_door"]
	foot, eye, hinge = (np.array(v, float) for v in (j["foot"], j["eye"], [d["hinge"][0], j["eye"][1], d["hinge"][1]]))
	turn = lambda v: hinge + turning(opens(), np.radians(d["open"]) * v) @ (eye - hinge)
	return foot, eye, turn


def opens():
	# The way round the fan's door turns to open, about the line across its rear edge
	return Y if (turning(Y, 0.1) @ [-1.0, 0, 0])[2] > 0 else -Y


# --- the tail and the pipe ---

def lined(line, piece):
	# The tail door's inside: how deep it is over the skin at places, up to the round space the pipe lies in
	t, thick = F["tail"], F["tail"]["thick"]

	def deep(q):
		y = np.abs(q[..., 1])
		clear = AXIS - np.sqrt(np.maximum(t["round"] ** 2 - np.minimum(y, t["round"] - 0.01) ** 2, 0)) - q[..., 2]
		most = thick + (t["deep"] - thick) * eased((t["ends"][0] - y) / t["ends"][1]) * eased((q[..., 0] - t["fore"]) / 5.0)
		return np.clip(np.minimum(clear, most), thick, None)
	made = doors.door(piece, line, thick)
	inner = made["white"]
	n = np.cross(inner[:, 1] - inner[:, 0], inner[:, 2] - inner[:, 0])
	at = doors.off(inner[..., :2].reshape(-1, 2), line).reshape(-1, 3)
	lift = np.zeros(inner.shape)
	lift[..., 2] = np.maximum(deep(inner - [0, 0, thick]) - thick, 0) * eased(np.minimum(at - 0.45, 1.2) / 1.2)
	# its rear end, where the skin stops short of the outline: closed between the inside and the skin
	end, ends = inner[..., 0].max(), []
	for f in np.flatnonzero((n[:, 2] > 0.5 * np.linalg.norm(n, axis=1)) & ((inner[..., 0] > end - 0.01).sum(1) == 2)):
		k = next(k for k in range(3) if inner[f, k, 0] <= end - 0.01)
		a, b = (k + 1) % 3, (k + 2) % 3
		low = [inner[f, v] - [0, 0, thick] for v in (a, b)]
		ends.append(np.stack([[inner[f, a] + lift[f, a], low[0], low[1]], [inner[f, a] + lift[f, a], low[1], inner[f, b] + lift[f, b]]]))
	ends = np.concatenate(ends)
	rim = airframe.FACTS["nozzle"]["collar"]["radius"] - 0.1        # the cowl's own end closes it outside this circle
	out = (ends - [0, 0, AXIS]) * [0, 1, 1]
	ends = real(ends + out * (np.minimum(rim / np.linalg.norm(out, axis=-1), 1) - 1)[..., None])
	ends = np.where((np.cross(ends[:, 1] - ends[:, 0], ends[:, 2] - ends[:, 0])[:, 0] < 0)[:, None, None], ends[:, ::-1], ends)
	return {"skin": made["skin"], "lining": np.concatenate([inner + lift, ends])}


def hollow(rim, piece):
	# The space the pipe turns down out of: walls up from the opening's edge to a round roof
	t = F["tail"]
	p, q, n, m = rim
	normal = {tuple(np.round(v, 4)): w for v, w in zip(np.concatenate([p, q]), np.concatenate([n, m]))}
	drop = lambda v: v - np.array([normal[tuple(np.round(w, 4))] for w in v]) * 0.2
	r = t["round"]

	def roof(s, y):
		y = np.abs(y)
		return np.where(y < r - 0.4, AXIS + np.sqrt(np.maximum(r * r - np.minimum(y, r - 0.4) ** 2, 0)), AXIS + np.sqrt(r * r - (r - 0.4) ** 2) - (y - r + 0.4) * 0.9)
	rise = lambda v: np.stack([v[:, 0], v[:, 1], np.maximum(roof(v[:, 0], v[:, 1]), v[:, 2] + 0.5)], 1)
	skin, = draped(p, q, [lambda v: v, drop])
	# the pipe comes in through its fore end, which stops round it
	fore = np.maximum(p[:, 0], q[:, 0]) < t["fore"]
	beside = lambda way: lambda v: np.stack([v[:, 0], v[:, 1], AXIS + way * np.sqrt(np.maximum((S["radius"] - 0.2) ** 2 - v[:, 1] ** 2, 0))], 1)
	wall = np.concatenate([draped(p[~fore], q[~fore], [drop, rise])[0], draped(p[fore], q[fore], [drop, beside(-1)])[0], draped(p[fore], q[fore], [beside(1), rise])[0]])
	heart = np.array([(t["fore"] + 522) / 2, 0, -8.0])
	s, y = np.linspace(t["fore"] - 7, airframe.FACTS["nozzle"]["collar"]["valley"] - 1.6, 9), np.concatenate([r * np.sin(np.linspace(0, np.arccos(0.02), 12)), np.linspace(r + 0.4, t["wide"], 3)])
	grid = np.stack(np.meshgrid(s, y, indexing="ij"), -1)
	grid = np.concatenate([grid, roof(grid[..., 0], grid[..., 1])[..., None]], -1)
	c = airframe.FACTS["nozzle"]["collar"]
	lip = (grid[-1] - [0, 0, AXIS]) * [0, (c["radius"] - 0.2) / r, (c["radius"] - 0.2) / r] + [c["valley"], 0, AXIS]        # out to the collar's edge, or the skin's back shows past the roof's end
	grid = np.concatenate([grid, lip[None]])
	return [(facing(skin, heart), "skin"), (facing(wall, heart), "lining"), (down(triangles(grid)), "dark")]


def sloped(at, slope, r, count=60):
	# A ring round the pipe where a plane leaning by `slope` (its tangent) cuts it
	a = np.linspace(0, 2 * np.pi, count + 1)
	z = r * np.cos(a)
	return np.stack([at + slope * z, r * np.sin(a), AXIS + z], -1)


def piped():
	# The pipe's lengths, straight: {node: items}
	lean = np.tan(np.radians(S["slope"]))
	first, second, third = S["bearings"]
	r, bore = S["radius"], S["bore"]
	cuts = [(first, 0.0), (second, lean), (third, -lean)]
	facing = lambda t, out=True: nozzle.facing(t, out)

	def length(low, high, ends):
		outer = np.stack([sloped(low[0] + e, low[1], r) * (1 - u) + sloped(high[0] - e, high[1], r) * u for u, e in ((0, 0.0), (0.5, 0.0), (1, 0.0))])
		inner = np.stack([sloped(low[0] - 0.2, low[1], bore), sloped(high[0] + 0.2, high[1], bore)])
		items = [(facing(triangles(outer)), "pipe"), (facing(triangles(inner), False), "burner")]
		ring = []
		for (at, tan), side in ends:        # half of the bearing's ring on each side of the cut, with its bolts
			w = S["ring"]
			rows = [sloped(at + side * d, tan, q) for d, q in ((0.04, bore), (0.04, w["radius"]), (w["half"] - 0.2, w["radius"]), (w["half"], w["radius"] - 0.2), (w["half"], r - 0.3))]
			t = triangles(np.stack(rows))
			c = t.mean(1)
			n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
			along = np.abs(n[:, 0]) > 0.75 * np.linalg.norm(n, axis=1)
			inward = c[:, 0] - at - tan * (c[:, 2] - AXIS)
			back = np.where(along, n[:, 0] * np.sign(inward - side * w["half"] / 2) < 0, (n * (c - [0, 0, AXIS]) * [0, 1, 1]).sum(1) < 0)
			ring.append(np.where(back[:, None, None], t[:, ::-1], t))
			for k in range(w["bolts"]):
				a = 2 * np.pi * (k + 0.5) / w["bolts"]
				z = (w["radius"] - 0.75) * np.cos(a)
				ring.append(tube([at + side * (w["half"] - 0.05) + tan * z, (w["radius"] - 0.75) * np.sin(a), AXIS + z], [at + side * (w["half"] + 0.3) + tan * z, (w["radius"] - 0.75) * np.sin(a), AXIS + z], 0.32, n=6))
		items.append((np.concatenate(ring), "steel"))
		return items
	f = airframe.FACTS["nozzle"]
	ring = f["collar"]["ring"]
	end = ring["valley"]
	out = {
		"nozzle_fixed": length((S["from"], 0.0), cuts[0], [(cuts[0], -1)]),
		"nozzle_first": length(cuts[0], cuts[1], [(cuts[0], 1), (cuts[1], -1)]),
		"nozzle_second": length(cuts[1], cuts[2], [(cuts[1], 1), (cuts[2], -1)]),
	}
	flare = np.stack([sloped(third, -lean, r), sloped(S["flare"], -lean * 0.4, r), sloped(ring["valley"] - 6.0, 0.0, ring["radius"] - 1.0), sloped(end, 0.0, ring["radius"] - 0.3)])
	last = length(cuts[2], (S["flare"], -lean * 0.4), [(cuts[2], 1)])
	last[0] = facing(triangles(flare)), "pipe"
	last[1] = facing(triangles(np.stack([sloped(third - 0.2, -lean, bore), sloped(f["pipe"]["line"][1][0], 0.0, bore), sloped(f["pipe"]["line"][0][0], 0.0, f["pipe"]["line"][0][1])])), False), "burner"
	out["nozzle_third"] = last + nozzle.ring()
	g, hub = f["pipe"], f["pipe"]["hub"]
	s = S["from"] + 0.5
	shift = s - hub[0][0]
	flame = [(nozzle.aft(np.concatenate([nozzle.revolved([[s, bore], [s, hub[0][1]]]), nozzle.revolved([[a + shift, b] for a, b in hub])])), "burner")]
	fins = []
	for k in range(g["vanes"]):
		a = (k + 0.5) * 360.0 / g["vanes"]
		q = [nozzle.placed(z, x, np.array([hub[0][1] - 0.5, bore]), a) for z, x in ((s - 0.1, -0.5), (s + 3.0, -0.12), (s + 3.0, 0.12), (s - 0.1, 0.5))]
		fins.append(closed(triangles(np.stack(q), True)))
	out["nozzle"] = out.pop("nozzle_fixed") + flame + [(np.concatenate(fins), "burner")]
	return out


# --- all of it ---

def swollen(t, port):
	# The upper skin of one side, as if to port, raised over the low swelling behind the fan's door
	e = F["spine"]["swelling"]
	along, out = (t[..., 0] - e["from"]) / (e["to"] - e["from"]), (t[..., 1] * port - e["middle"]) / e["half"]
	share = eased(np.minimum(along / e["crest"], (1 - along) / (1 - e["crest"]))) * np.clip(1 - out * out, 0, 1) ** 2
	return t + np.where(t[..., 2] > e["above"], e["high"] * share, 0)[..., None] * Z


def scoop():
	# The small air scoop on the spine, starboard: a hood whose dark mouth looks out and up, its feet sunk in the skin
	e = {k: np.array(v, float) for k, v in F["spine"]["scoop"].items() if k != "about"}
	fore, side, aft, tip, shoulder = (e[k] for k in ("fore", "side", "aft", "tip", "shoulder"))
	near, far = e["back"]
	low = [p - 1.2 * Z for p in (aft, side, fore, near, far)]
	middle = np.mean([fore, side, aft, tip, shoulder, near, far], 0) - 0.6 * Z
	rim = [aft, side, fore, near, far]
	hood = [(shoulder, tip, fore), (shoulder, fore, side), (tip, shoulder, far), (tip, far, near), (tip, near, fore), (shoulder, aft, far)]
	hood += [f for i in range(5) for f in ((rim[i], rim[(i + 1) % 5], low[(i + 1) % 5]), (rim[i], low[(i + 1) % 5], low[i]))]
	mouth = np.array([[aft, side, shoulder]])
	inner = mouth.mean(1, keepdims=True) + (mouth - mouth.mean(1, keepdims=True)) * 0.86        # the lip round the mesh
	lip = np.concatenate([[[mouth[0, i], mouth[0, (i + 1) % 3], inner[0, (i + 1) % 3]], [mouth[0, i], inner[0, (i + 1) % 3], inner[0, i]]] for i in range(3)])
	away = lambda q: toward(np.array(q, float), middle)[:, ::-1]
	return [(away(np.concatenate([np.array(hood), lip])), "skin"), (away(inner), "dark")]


def pressed(t, floor):
	# The intake's upper corner, which would come up through the fan's lip, held down under it
	line = outline("fan_door")
	near = doors.beside(t, line, 2.0) & (t[..., 2].max(1) > 30)
	some = t[near]
	for _ in range(2):        # its long faces cut in four and again, to follow the lip
		a, b, c = some[:, 0], some[:, 1], some[:, 2]
		d, e, f = (a + b) / 2, (b + c) / 2, (c + a) / 2
		some = np.concatenate([np.stack(v, 1) for v in ((a, d, f), (d, b, e), (f, e, c), (d, e, f))])
	p = some.reshape(-1, 3)
	held = doors.within(p[:, :2], line)
	p[held, 2] = np.minimum(p[held, 2], floor(*p[held, :2].T) - 0.3)
	return np.concatenate([t[~near], real(p.reshape(-1, 3, 3))])


def opened(hull, cowl, other, stern, inside):
	# The openings cut in the skins, both sides as if to port, and the strip that closes the tail round the nozzle:
	# (hull, cowl, other, stern, the intake's inside, what is fixed as nodes' items, {node: items})
	fixed, made = [], {}
	cuts = {"fan_door": (True, np.inf), "auxiliary": (True, np.inf), "exhaust": (False, -12.0), "tail": (False, 2.0)}
	rims, held = {}, {}
	cowl, other = swollen(cowl, 1), swollen(other, -1)
	fixed += scoop()
	for name, (above, top) in cuts.items():
		line = outline(name)
		near, far = [], []
		for t in (hull, cowl, other):
			left, piece = doors.cut(t, line, above=above, top=top)
			near.append(left)
			far.append(piece)
		hull, cowl, other = near
		held[name] = np.concatenate(far[:2])
		rims[name] = edges(far[:2] if name == "exhaust" else near[:2], line, name == "exhaust")        # the weapon bay has cut away what lay beside the exhaust doors
	# the fan's door, whole across the body
	d, line = F["fan_door"], outline("fan_door")
	whole = np.concatenate([line, line[-2:0:-1] * [1, -1]]) if line[0, 1] == 0 and line[-1, 1] == 0 else None
	piece = np.concatenate([held["fan_door"], mirrored(held["fan_door"])])
	lid = Lid(held["fan_door"])
	door = doors.door(piece, whole, d["thick"])
	dish = d["dish"]
	a = np.linspace(0, 2 * np.pi, 41)
	under = lambda s, y: lid(s, np.abs(y)) - d["thick"]
	rows = []
	for r, high in ((dish["radius"] + 0.5, -0.02), (dish["radius"], -0.12), (dish["radius"] - 0.5, -0.02), (dish["radius"] * 0.75, 0.35), (dish["radius"] * 0.4, 0.62), (0.01, 0.7)):
		s, y = dish["at"] + r * np.cos(a), r * np.sin(a)
		rows.append(np.stack([s, y, under(s, y) - 0.05 + high * 0.1], -1))
	shell = down(triangles(np.stack(rows)))
	arms = []
	for port in (1, -1):
		arms.append(ribbon(bowed([[d["hinge"][0], port * d["arm"][0], d["hinge"][1]], *[[s, port * d["arm"][0], z] for s, z in d["arm"][1]]]), 2.6, 1.5, Y))
		eye = np.array(F["jack"]["eye"], float) * [1, port, 1]
		arms.append(box(eye + [0, 0, 0.6], X, Y, (3.4, 1.7, 2.4), 0.3))
	for s, y in d["latches"]:
		for port in (1, -1):
			lowest = min(float(under(s + a, y + b)) for a in (-1.6, 1.6) for b in (-0.7, 0.7))        # the skin falls away toward the door's edge
			arms.append(box([s, port * y, lowest - 0.7], X, Y, (3.2, 1.4, 1.6), 0.25))
	ribs = []
	for s in d["ribs"]:
		y = np.linspace(-1, 1, 21) * (np.interp(s, *np.array(d["reach"]).T) - 3.0)
		path = np.stack([np.full(21, float(s)), y, under(s, y) - 0.02], -1)
		ribs.append(rings([[c + [u, 0, v] for u, v in ((-0.7, 0), (-0.5, -0.22), (0.5, -0.22), (0.7, 0))] for c in path]))
	made["fan_door"] = [(door["skin"], "skin"), (np.concatenate([door["white"], *arms, *ribs]), "white"), (shell, "panel")]
	lip = lipped(rims["fan_door"], lid)
	fixed += both(lip)
	floor = Lid(lip[1][0])
	inside = [(pressed(t, floor), f) for t, f in inside]
	still, turning_ = shaft()
	fixed += still
	made.update(turning_)
	frame, vanes = boxed(rims["exhaust"], held["exhaust"])
	fixed += frame
	made.update(vanes)
	foot, eye, _ = pivots()
	j = F["jack"]
	way = unit(eye - foot)
	for side, port in SIDES:
		m = np.array([1, port, 1])
		made["fan_jack_" + side] = [(tube(foot * m, (foot + way * j["barrel"]) * m, 1.05, n=14, bevel=0.15), "white")]
		made["fan_rod_" + side] = [(tube((eye - way * j["rod"]) * m, eye * m, 0.5, n=12), "chrome"), (tube((eye - Y * 0.6) * m, (eye + Y * 0.6) * m, 0.75, n=14), "steel")]
	s0, s1 = j["slot"]["along"]
	y, z = j["slot"]["out"], lambda s: float(lid(s, j["slot"]["out"])) - F["land"] - 0.03
	slot = up(np.array([[[s0, y - 0.8, z(s0)], [s1, y - 0.8, z(s1)], [s1, y + 0.8, z(s1)]], [[s0, y - 0.8, z(s0)], [s1, y + 0.8, z(s1)], [s0, y + 0.8, z(s0)]]]))
	fixed += both([(slot, "dark")])
	# the engine's extra intake and its doors
	e = F["auxiliary"]
	door = panned(held["auxiliary"], outline("auxiliary"), e["thick"], e["pan"])
	pair(made, "auxiliary", [(door["skin"], "skin"), (door["white"], "white")])
	fixed += both(bowl(rims["auxiliary"]))
	# the doors under the fan
	e = F["exhaust"]
	door = panned(held["exhaust"], outline("exhaust"), e["thick"], e["pan"])
	place, axis, _ = line_of("exhaust")
	arms = []
	for s, path in e["arms"]:
		at = place + axis * (s - place[0]) / axis[0]
		arms.append(ribbon(bowed([at, *[[at[0], at[1] + a, at[2] + b] for a, b in path]]), [2.2] * 5 * len(path) + [2.6], 1.4, X))
	pair(made, "exhaust", [(door["skin"], "skin"), (np.concatenate([door["white"], *arms]), "white")])
	# the tail's lower half and the pipe
	e = F["tail"]
	door = lined(outline("tail"), held["tail"])
	c = airframe.FACTS["nozzle"]["collar"]
	teeth = nozzle.collar()
	riding = lambda t: (np.abs(np.degrees(np.arctan2(t[..., 1].mean(1), AXIS - t[..., 2].mean(1)))) < e["teeth"])
	port = lambda t: t[..., 1].mean(1) > 0
	aft = stern[(stern[..., 1].max(1) <= outline("tail")[:, 1].max() + 0.1) & (stern[..., 2].mean(1) < AXIS)]
	stern = stern[~((stern[..., 1].max(1) <= outline("tail")[:, 1].max() + 0.1) & (stern[..., 2].mean(1) < AXIS))]
	pair(made, "tail", [(door["skin"], "skin"), (door["lining"], "lining"), (aft, "skin")] + [(t[riding(t) & port(t)], f) for t, f in teeth])
	fixed += [(t[~riding(t)], f) for t, f in teeth]
	fixed += both(hollow(rims["tail"], held["tail"]))
	made.update(piped())
	return hull, cowl, other, stern, inside, fixed, made


def bowl(rim):
	# The white bowl under the two doors behind the fan, narrowing to the dark of the engine's intake
	e = F["auxiliary"]["bowl"]
	p, q, n, m = rim
	normal = {tuple(np.round(v, 4)): w for v, w in zip(np.concatenate([p, q]), np.concatenate([n, m]))}
	out = lambda v: np.array([normal[tuple(np.round(w, 4))] for w in v])
	land = lambda v: v - out(v) * F["land"]
	(cs, half), (long, wide), low = e["at"], e["half"], e["low"]

	def row(u):
		def places(v):
			a = land(v)
			way = (a[:, :2] - [cs, 0]) / [long, wide]
			end = way / np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None] * [long, wide] + [cs + half, 0]
			k = np.sin(u * np.pi / 2)
			z = a[:, 2] + (low - a[:, 2]) * (1 - np.cos(u * np.pi / 2))
			plan = a[:, :2] * (1 - k) + end * k
			return np.stack([plan[:, 0], plan[:, 1], z], 1)
		return places
	white = np.concatenate(draped(p, q, [lambda v: v - out(v) * 0.2, land] + [row(u) for u in np.linspace(0, 1, 8)]))
	skin = draped(p, q, [lambda v: v, lambda v: v - out(v) * 0.2])[0]
	heart = np.array([cs, 0, low + 40.0])
	a = np.linspace(0, np.pi, 25)
	ring = np.stack([cs + half - (long + 0.2) * np.cos(a), (wide + 0.2) * np.sin(a), np.full(25, low + 0.1)], -1)
	floor = up(np.stack([np.broadcast_to([cs + half, 0, low + 0.1], (24, 3)), ring[:-1], ring[1:]], 1))
	return [(facing(skin, heart), "skin"), (facing(white, heart), "white"), (floor, "dark")]


def pair(made, name, items):
	made[PAIRS[name] + "left"], made[PAIRS[name] + "right"] = items, [(mirrored(t), f) for t, f in items]


def sunk(piece, outline, deep):
	# A skin with the part inside an outline let in by so much, its walls straight
	left, held = doors.cut(piece, outline)
	p, q = edges([left], outline)[:2]
	up = np.array([0, 0, deep])
	wall, = draped(p, q, [lambda v: v, lambda v: v + up])
	return np.concatenate([left, toward(wall, np.append(outline.mean(0), held[..., 2].mean() + deep / 2)), held + up])


def rolled(wing):
	# The port wing's skin with the roll post's doorway cut in it: (skin, what lies in it, the door)
	e, line = F["roll"], outline("roll")
	left, piece = doors.cut(wing, line)
	p, q, n, m = edges([left], line)
	normal = {tuple(np.round(v, 4)): w for v, w in zip(np.concatenate([p, q]), np.concatenate([n, m]))}
	drop = lambda v: v - np.array([normal[tuple(np.round(w, 4))] for w in v]) * 0.15
	rise = lambda v: np.stack([v[:, 0], v[:, 1], np.full(len(v), e["roof"])], 1)
	skin, wall = draped(p, q, [lambda v: v, drop, rise])
	heart = np.append(line.mean(0), e["roof"] - 3)
	lid = piece.copy()
	lid[..., 2] = e["roof"]
	inside = [(facing(skin, heart), "skin"), (facing(wall, heart), "white"), (down(lid), "dark")]
	x0, x1, y0, y1 = e["post"]        # the nozzle itself: a frame with two flaps in it
	z = e["mouth"]
	c = [(x0 + x1) / 2, (y0 + y1) / 2]
	frame = [box([x, c[1], z + 1.6], Y, Z, (y1 - y0, 3.2, 0.5), 0.1) for x in (x0, x1)] + [box([c[0], y, z + 1.6], X, Z, (x1 - x0, 3.2, 0.5), 0.1) for y in (y0, y1)]
	flaps = [box([c[0], c[1] + k * (y1 - y0) / 4, z + 2.0], X, unit([0, 1.0, k * 0.45]), (x1 - x0 - 0.8, (y1 - y0) / 2 - 0.5, 0.35), 0.1) for k in (1, -1)]
	ribs = [box([x, c[1], z + 1.2], Y, Z, (y1 - y0 - 0.6, 1.8, 0.3), 0.05) for x in np.linspace(x0, x1, 5)[1:-1]]
	inside += [(np.concatenate(frame + ribs), "steel"), (np.concatenate(flaps), "nozzle")]
	door = doors.door(piece, line, e["thick"])
	skin = np.concatenate([sunk(piece, np.array(e["patch"], float), e["deep"]), door["skin"][len(piece) :]])
	return left, inside, [(skin, "skin"), (door["white"], "white")]


def line_of(name):
	# A place on the line a door turns about, the axis that opens it, and how far, radians
	e = F[name]
	a, b = (np.array(p, float) for p in e["hinge"])
	axis = unit(b - a)
	middle = np.append(outline(name).mean(0), a[2])
	away = middle - a
	lifts = (turning(axis, 0.05) @ away - away)[2] > 0
	return a, axis if lifts == (name == "auxiliary") else -axis, np.radians(e["open"])


def join(rig):
	d = F["fan_door"]
	rig.add("fan_door", [d["hinge"][0], 0, d["hinge"][1]], opens(), "lift.doors", lambda v: np.radians(d["open"]) * v)
	foot, eye, turn = pivots()
	begin = eye - foot
	steps = tuple(np.linspace(0, 1, 9))

	def swung(v):
		a = turn(v) - foot
		return float(np.arctan2(np.cross(begin, a) @ Y, begin @ a))
	long = np.linalg.norm(begin)
	for side, port in SIDES:
		m = np.array([1, port, 1])
		rig.add("fan_jack_" + side, foot * m, Y, "lift.doors", swung, steps=steps)
		rig.add("fan_rod_" + side, eye * m, begin * m, "lift.doors", lambda v: float(np.linalg.norm(turn(v) - foot) - long), parent="fan_jack_" + side, motion="slide", steps=steps)
	for name in ("auxiliary", "exhaust", "tail", "roll"):
		place, axis, angle = line_of(name)
		for side, port in SIDES:
			m = np.array([1, port, 1])
			rig.add(PAIRS[name] + side, place * m, axis if port > 0 else -axis * m, "lift.doors", lambda v, angle=angle: angle * v)
	fan = [F["fan"]["at"], 0, F["rotors"]["first"]["up"]]
	clockwise = Z if (turning(Z, 0.1) @ [-1.0, 0, 0])[1] < 0 else -Z        # seen from above, with the frame's left hand: the nose goes over to starboard
	turns = 200 * np.pi
	rig.add("fan_first", fan, clockwise, "lift.fan", lambda v: v, steps=(-turns, turns))
	rig.add("fan_second", [fan[0], 0, F["rotors"]["second"]["up"]], -clockwise, "lift.fan", lambda v: v, steps=(-turns, turns))
	v, b = F["vanes"], F["box"]
	forward = Y if (turning(Y, 0.1) @ [0, 0, -1.0])[0] < 0 else -Y        # a hanging vane's foot goes forward
	low, high = v["arc"]
	for k in range(v["count"]):
		s = b["span"][0] + (b["span"][1] - b["span"][0]) * (k + 0.5) / v["count"] + v["shift"]
		rig.add(f"fan_vane_{k + 1}", [s, 0, v["up"]], forward, "lift.vane", lambda a: float(np.radians(np.clip(a, low, high) - 90)), steps=(low, high))
	first, second, third = S["bearings"]
	level = Z if (turning(Z, 0.1) @ [1.0, 0, 0])[1] > 0 else -Z        # the pipe's end goes to port
	most = S["swing"]
	rig.add("nozzle_swing", [first, 0, AXIS], level, "lift.swing", lambda v: float(np.radians(np.clip(v, -most, most))), steps=(-most, most))
	above, keys = "nozzle_swing", swivel.keys(S["slope"], S["most"])
	for name, at, axis, key in zip(("first", "second", "third"), (first, second, third), swivel.bearings(S["slope"]), keys):
		key = np.array(key)
		rig.add("nozzle_" + name, [at, 0, AXIS], axis, "lift.nozzle", lambda v, key=key: float(np.interp(v, *key.T)), parent=above, steps=tuple(key[:, 0]))
		above = "nozzle_" + name
