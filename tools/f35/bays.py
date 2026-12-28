# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35A's openings: the weapon bays, wheel wells, nose gear's bay and hook's, cut in the port skin, with what lies behind them,
# their doors, and the joints that open them and lower the hook (facts.json `doors`, `wells`, `hook`). In the measuring frame. numpy only.
import numpy as np

import airframe
import doors
from solids import alike, eared, mirrored, quads, real, turning, unit

F, W, H = airframe.FACTS["doors"], airframe.FACTS["wells"], airframe.FACTS.get("hook")        # the B has no hook
OUTLINE = {n: np.array(F[n], float) for n in ("bay_inner", "bay_outer", "wheel_fore", "wheel_aft", "nose", "hook", "hook_rear", "trough", "nose_rear") if F.get(n)}
WHOLE = [n for n in ("hook", "hook_rear", "nose_rear") if n in OUTLINE]        # one door across the body, not a pair: the hook's, and the C's third in its nose bay
AFT = [n for n in ("hook", "hook_rear", "trough") if n in OUTLINE]        # over the hook: the A's two doors, or the C's one and the trough its shank shows in
NAME = {"bay_inner": "bay_{}_door_inner", "bay_outer": "bay_{}_door_outer", "wheel_fore": "gear_{}_door_front", "wheel_aft": "gear_{}_door_rear", "nose": "gear_nose_door_{}", "hook": "hook_door", "hook_rear": "hook_door_rear", "nose_rear": "gear_nose_door_rear"}
DRIVE = {"bay_inner": "bay.{}", "bay_outer": "bay.{}", "wheel_fore": "gear.main", "wheel_aft": "gear.main", "nose": "gear.doors", "hook": "hook", "hook_rear": "hook", "nose_rear": "gear.nose"}


BELOW = 10.0        # the doors' skin lies under this height; the chine's underside, which overhangs the bays, over it


class Skins:
	# The cowl's lower and upper skins as heights over the plan
	def __init__(self):
		self.s = np.arange(208.0, 512, 2.0)
		self.y = np.arange(0.0, 106, 1.0)
		self.low, self.high = np.zeros((len(self.s), len(self.y))), np.zeros((len(self.s), len(self.y)))
		for i, h in enumerate(airframe.Body("cowl").half(self.s)):
			e = h[:, 0].argmax()
			self.low[i] = np.interp(self.y, np.maximum.accumulate(h[: e + 1, 0]), h[: e + 1, 1])
			up = h[e:][::-1]
			self.high[i] = np.interp(self.y, np.maximum.accumulate(up[:, 0]), up[:, 1])

	def at(self, table, s, y):
		i, j = np.clip((np.asarray(s, float) - self.s[0]) / 2, 0, len(self.s) - 1.001), np.clip(np.asarray(y, float), 0, len(self.y) - 1.001)
		a, b = i.astype(int), j.astype(int)
		u, v = i - a, j - b
		return table[a, b] * (1 - u) * (1 - v) + table[a + 1, b] * u * (1 - v) + table[a, b + 1] * (1 - u) * v + table[a + 1, b + 1] * u * v


SKINS = Skins()
_duct = airframe.duct()[2]


def under(s, y):
	return SKINS.at(SKINS.low, s, y)


def over(s, y):
	return SKINS.at(SKINS.high, s, y)


def bay_roof(s, y):
	# The weapon bay's: below the wheel well, the engine and the duct
	s, y = np.asarray(s, float), np.asarray(y, float)
	z = np.full(s.shape, float(W["roof"]))
	z = np.minimum(z, np.where(y < W["engine"], airframe.FACTS["nozzle"]["axis"] - np.sqrt(np.maximum(W["engine"] ** 2 - y**2, 0)), 99))
	low = np.interp(s, _duct[:, 0, 0], _duct[..., 2].min(1) - 1.2)
	return np.minimum(z, np.where(s < _duct[-1, 0, 0], low, 99))


def well_roof(s, y):
	return over(s, y) - 0.25


def nose_roof(s, y):
	return np.interp(s, *np.array(W["nose"]).T)


def hook_roof(s, y):
	return np.interp(s, *np.array(W["hook"]).T)


def lidded(piece, roof):
	# The roof over an opening, seen from below: the skin it was cut from, lifted
	t = piece.copy()
	t[..., 2] = roof(piece[..., 0], piece[..., 1])
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2]
	return np.where((n > 0)[:, None, None], t[:, ::-1], t)


def wheel_well(left):
	# Walls and roof of the port wheel well. Inboard of its doorway it runs on over the weapon bay, where the leg lies stowed
	fore, aft = OUTLINE["wheel_fore"], OUTLINE["wheel_aft"]
	shared = [p for p in fore.tolist() if p in aft.tolist()]        # the doorway's inner edge: each door's innermost corner and the one they share
	inmost = lambda o: min((p for p in o.tolist() if p not in shared), key=lambda p: p[1])
	ends = np.array([inmost(fore), min(shared, key=lambda p: p[1]), inmost(aft)])
	left = left[doors.beside(left, np.concatenate([fore, aft]), 4.0)]
	n = doors.normals(left)
	out = {"skin": [], "white": []}
	rows = []
	for o in (fore, aft):
		at = doors.rim(left, o)
		a, b = left[at[:, 0], at[:, 1]], left[at[:, 0], (at[:, 1] + 1) % 3]
		mid = (a + b)[:, :2] / 2
		line = np.interp(mid[:, 0], ends[:, 0], ends[:, 1])
		inner = (np.abs(mid[:, 1] - line) < 0.02) & (mid[:, 0] > ends[0, 0]) & (mid[:, 0] < ends[-1, 0])
		k = (at[:, 1] + 1) % 3
		pm, qm = a - n[at[:, 0], at[:, 1]] * 0.2, b - n[at[:, 0], k] * 0.2
		out["skin"].append(doors.strip(b, a, pm, qm))
		lift = lambda v: np.stack([v[:, 0], v[:, 1], np.maximum(well_roof(v[:, 0], v[:, 1]), v[:, 2])], 1)
		out["white"].append(doors.strip(qm[~inner], pm[~inner], lift(pm[~inner]), lift(qm[~inner])))
		rows += [p for p in np.concatenate([pm[inner], qm[inner]])]
	rows = np.array(rows)
	rows = rows[np.unique(np.round(rows[:, 0], 2), return_index=True)[1]]
	span = np.linspace(0, 1, 9)
	rings = []
	for s, y, z in rows:
		low = min(z + 1.0, -13.4)
		over_ = [[s, W["inner"] + (y - W["inner"]) * t, 0] for t in span]
		rings.append([[s, y, z], [s, y, z + 0.9], [s, W["divide"], max(low, z + 0.9)], [s, W["divide"], W["floor"]], [s, W["inner"], W["floor"]]] + [[a, b, float(well_roof(a, b))] for a, b, _ in over_])
	r = np.array(rings, float)
	side = real(quads(r[:-1, :-1], r[1:, :-1], r[1:, 1:], r[:-1, 1:]))
	core = np.array([0, 50.0, 2.0])
	face = np.cross(side[:, 1] - side[:, 0], side[:, 2] - side[:, 0])
	middle = side.mean(1)
	toward = np.stack([np.zeros(len(side)), core[1] - middle[:, 1], core[2] - middle[:, 2]], 1)
	low = middle[:, 1] > W["divide"] - 0.05        # the lip's faces look up and out, and the wall from it to the shelf looks out
	toward[low & (middle[:, 2] < -8)] = [0, 1.0, 1.0]
	side = np.where(((face * toward).sum(1) < 0)[:, None, None], side[:, ::-1], side)
	out["white"].append(side)
	# Its lower corner stands in the weapon bay, which reaches as far out: cased on that side too, a skin's thickness off
	case, thick = r[:, 1:4] - [0, 0, 0.15], 0.15
	case[:, 1:, 1] -= thick
	case[:, 2, 2] = W["roof"]
	boxed = real(quads(case[:-1, :-1], case[1:, :-1], case[1:, 1:], case[:-1, 1:]))
	out["white"].append(alike(boxed, facing(boxed, [0, -1, -1])))
	for ring, look in ((case[0], -1.0), (case[-1], 1.0)):
		cap = np.concatenate([ring, [[ring[0, 0], ring[0, 1], W["roof"]]]]) + [look * thick, 0, 0]
		out["white"].append(facing(cap[eared(cap[:, 1:])], [look, 0, 0]))
	for ring, look in ((r[0], 1.0), (r[-1], -1.0)):
		cap = ring[eared(ring[:, 1:])]
		n = np.cross(cap[:, 1] - cap[:, 0], cap[:, 2] - cap[:, 0])[:, 0]
		out["white"].append(np.where((n * look < 0)[:, None, None], cap[:, ::-1], cap))
	return {k: np.concatenate(v) for k, v in out.items()}


def pocket(skins):
	# The third nose door's bay: up to the roof along the outline, but for its aft edge, over which it runs on above the skin to
	# W["pocket"], [aft, out], round the ram's foot and what the door hangs on
	(back, side), o = W["pocket"], OUTLINE["nose_rear"]
	walls = doors.well(skins, o, nose_roof)
	at = doors.rim(skins, o)
	edge = skins[at[:, 0], at[:, 1]]
	edge = edge[edge[:, 0] > o[-2, 0] - 1e-3]
	edge = edge[np.unique(edge[:, 1].round(3), return_index=True)[1]]
	y, s, z = edge[:, 1], edge[:, 0], edge[:, 2]
	rows = np.stack([np.stack([s + (back - s) * t, y, z + (under(np.full(len(y), float(back)), y) - z) * t], -1) for t in np.linspace(0, 1, 5)])
	floor, roof = rows + [0, 0, 0.9], rows.copy()
	roof[..., 2] = nose_roof(rows[..., 0], y)
	grid = lambda a, way: facing(quads(a[:-1, :-1], a[1:, :-1], a[1:, 1:], a[:-1, 1:]), way)
	white = [grid(np.stack([rows[0] + [0, 0, 0.2], floor[0]]), [-1, 0, 0]), grid(np.stack([floor[-1], roof[-1]]), [-1, 0, 0]), grid(np.stack([floor[:, -1], roof[:, -1]]), [0, -1, 0]), grid(floor, [0, 0, 1]), grid(roof, [0, 0, -1])]
	return {"skin": walls["skin"], "white": real(np.concatenate([walls["white"][walls["white"][..., 0].mean(1) < o[-2, 0]], *white]))}


def facing(t, way):
	# Triangles wound to face one way
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	return np.where(((n @ np.asarray(way, float)) < 0)[:, None, None], t[:, ::-1], t)


def lines():
	# {door: (a place on the line it turns about, unit axis, radians open)}: positive opens, the free edge going down
	out = {}
	for n, h in F["hinges"].items():
		if not isinstance(h, dict) or "pivot" in h:
			continue
		p = [np.array([*q, float(under(*q)) + (0 if "off" in h else 0.9)]) if len(q) == 2 else np.array(q, float) for q in h["line"]]
		axis = unit(p[1] - p[0])
		if "off" in h:        # to where the turn centres, across the line
			across = unit(np.cross(axis, [0, 0, 1.0])) * -np.sign(axis[0])
			p[0] = p[0] + across * h["off"][0] + np.cross(across, axis) * np.sign(np.cross(across, axis)[2]) * h["off"][1]
		middle = np.append(OUTLINE[n].mean(0), 0.0)
		away = middle - p[0]
		if (turning(axis, 0.05) @ away - away)[2] > 0:
			axis = -axis
		out[n] = p[0], axis, np.radians(abs(h["open"]))
	return out


OPENING = {   # how far open against its drive
	"wheel_fore": lambda v: np.interp(v, [0, 0.13, 0.88, 1], [0, 1, 1, 0]), "wheel_aft": lambda v: np.interp(v, [0, 0.13], [0, 1]),
}


def opened(skins):
	# The port skins {hull, cowl left, cowl right as if to port} with the openings cut: (skins, port wells {finish: triangles}, port doors {name: {finish: triangles}})
	from parts import clipped
	hull, cowl, other = skins
	made, held = {}, {}
	ahead = lambda t: clipped(t, lambda p: -airframe.behind(p))
	hull, held["nose"] = doors.cut(hull, OUTLINE["nose"])
	rear = None
	if "nose_rear" in OUTLINE:        # it runs on past the hull's end, onto the cowl
		hull, rear = doors.cut(hull, OUTLINE["nose_rear"])
		cowl, last = doors.cut(cowl, OUTLINE["nose_rear"], top=BELOW)
		other, _ = doors.cut(other, OUTLINE["nose_rear"], top=BELOW)
		rear = np.concatenate([ahead(rear), last])
	for n in ("bay_inner", "bay_outer", "wheel_fore", "wheel_aft", *AFT):
		cowl, held[n] = doors.cut(cowl, OUTLINE[n], top=BELOW)
		other, _ = doors.cut(other, OUTLINE[n], top=BELOW)
	wells = [doors.well(hull, OUTLINE["nose"], nose_roof), *(doors.well(cowl, OUTLINE[n], hook_roof) for n in AFT), doors.well(cowl, OUTLINE["bay_inner"], bay_roof), doors.well(cowl, OUTLINE["bay_outer"], bay_roof), wheel_well(cowl)]
	wells.append({"skin": np.zeros((0, 3, 3)), "white": np.concatenate([lidded(held[n], r) for n, r in (("nose", nose_roof), *((n, hook_roof) for n in AFT), ("bay_inner", bay_roof), ("bay_outer", bay_roof), ("wheel_fore", well_roof), ("wheel_aft", well_roof))])})
	if rear is not None:
		wells += [pocket(np.concatenate([ahead(hull), cowl])), {"skin": np.zeros((0, 3, 3)), "white": lidded(rear, nose_roof)}]
		held["nose_rear"] = rear
	wells = {k: np.concatenate([w[k] for w in wells]) for k in ("skin", "white")}
	for n, piece in held.items():
		o = OUTLINE[n]
		if n in WHOLE:        # both halves as one
			made[n] = doors.door(np.concatenate([piece, mirrored(piece)]), np.concatenate([o, o[-2:0:-1] * [1, -1]]), F["thick"][n])
		elif n != "trough":
			made[n] = doors.door(piece, o, F["thick"][n])
	return (hull, cowl, other), wells, made


def join(rig):
	# The doors' and the hook's joints, both sides
	for n, (place, axis, angle) in lines().items():
		plan = F["hinges"][n].get("schedule")        # [[drive, share of the way open], ...]
		how = OPENING.get(n, lambda v: v) if not plan else lambda v, plan=np.array(plan, float): np.interp(v, *plan.T)
		amount = lambda v, how=how, angle=angle: angle * float(how(v))
		steps = {"wheel_fore": (0, 0.13, 0.88, 1), "wheel_aft": (0, 0.13, 1)}.get(n, (0, 1)) if not plan else [v for v, _ in plan]
		for side, m in (("left", np.array([1, 1, 1])), ("right", np.array([1, -1, 1])))[: 1 if n in WHOLE else 2]:
			rig.add(NAME[n].format(side), place * m, axis if side == "left" else -axis * m, DRIVE[n].format(side), amount, steps=steps)
	if "nose_rear" in OUTLINE:        # it goes with the ram it lies under
		import naval
		h = F["hinges"]["nose_rear"]
		rig.add(NAME["nose_rear"], [h["pivot"][0], 0, h["pivot"][1]], [0, 1.0, 0] if (turning([0, 1.0, 0], 0.1) @ [-1.0, 0, 0])[2] < 0 else [0, -1.0, 0], DRIVE["nose_rear"], lambda v: np.radians(h["open"]) * naval.share(v), steps=naval.STEPS)
	h = F["hinges"].get("hook", {})
	if "pivot" in h:        # the C's droops from its front, ahead of the hook
		rig.add(NAME["hook"], [h["pivot"][0], 0, h["pivot"][1]], [0, 1.0, 0] if (turning([0, 1.0, 0], 0.1) @ [1.0, 0, 0])[2] < 0 else [0, -1.0, 0], "hook", lambda v, plan=np.array(h["schedule"], float): np.radians(h["open"]) * np.interp(v, *plan.T), steps=[v for v, _ in h["schedule"]])
	if not H:
		return
	begin, end = H["swing"]
	rig.add("hook", [H["pivot"][0], 0, H["pivot"][1]], [0, 1.0, 0] if (turning([0, 1.0, 0], 0.1) @ [1.0, 0, 0])[2] < 0 else [0, -1.0, 0], "hook", lambda v: np.radians(H["down"]) * np.interp(v, [begin, end], [0, 1]), steps=(0, begin, end, 1))
	if "knee" in H:        # the C's lower arm hangs a little aft of the line it stows on
		k = H["knee"]
		rig.add("hook_lower", [k["pivot"][0], 0, k["pivot"][1]], [0, 1.0, 0] if (turning([0, 1.0, 0], 0.1) @ [1.0, 0, 0])[2] > 0 else [0, -1.0, 0], "hook", lambda v: np.radians(k["turn"]) * np.interp(v, [begin, end], [0, 1]), parent="hook", steps=(0, begin, end, 1))
