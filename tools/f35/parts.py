# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's nodes as triangles in the measuring frame (inches aft, to port, up), each with its finish: the shapes of
# airframe.py laid out on both sides, the cowl cut along the intakes' lips. For look.py, and for build.py's meshes. numpy only.
import numpy as np

import airframe
import bays
import cockpit
import doors
import dorsal
import fitout
import fold
import gear
import hook
import lift
import nozzle
import pod
import pylon
import refuelling
from solids import Rig, alike, mirrored, quads, real, triangles, turning


def split(grid, times):
	# A grid with each step between its columns cut in so many, on straight lines
	t = np.arange(times)[:, None] / times
	between = grid[:, :-1, None] * (1 - t) + grid[:, 1:, None] * t
	return np.concatenate([between.reshape(len(grid), -1, 3), grid[:, -1:]], 1)


def whole(g):
	# A grid's faces, those of no area too, so that two grids' match
	return quads(g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:])


def fan(ring):
	# A closed ring shut by triangles round its middle
	return np.stack([np.broadcast_to(ring.mean(0), ring.shape), ring, np.roll(ring, -1, 0)], 1)


def walled(grid, close=9):
	# Closed rings along a panel as a solid: its ends shut by strips from upper skin to lower, every face turned out
	shut = []
	for r in (grid[0], grid[-1]):
		r = np.roll(r, close // 2, 0)
		n = len(r) // 2
		shut.append(triangles(np.stack([r[:n], r[::-1][:n]])))
	t = np.concatenate([triangles(grid, True), shut[0][:, ::-1], shut[1]])
	return t if (np.cross(t[:, 0], t[:, 1]) * t[:, 2]).sum() > 0 else t[:, ::-1]


def clipped(t, field):
	# What of the triangles lies where field(points) is above zero, those across it cut along it
	f = field(t)
	inside = (f > 0).sum(1)
	out = [t[inside == 3]]
	for count in (1, 2):
		rows = np.nonzero(inside == count)[0]
		if not len(rows):
			continue
		odd = np.argmax((f[rows] > 0) == (count == 1), 1)      # the corner alone on its side
		turn = (odd[:, None] + np.arange(3)) % 3
		p, v = t[rows[:, None], turn], f[rows[:, None], turn]
		one = p[:, 0] + (p[:, 1] - p[:, 0]) * (v[:, 0] / (v[:, 0] - v[:, 1]))[:, None]
		two = p[:, 0] + (p[:, 2] - p[:, 0]) * (v[:, 0] / (v[:, 0] - v[:, 2]))[:, None]
		out += [np.stack([p[:, 0], one, two], 1)] if count == 1 else [np.stack([one, p[:, 1], p[:, 2]], 1), np.stack([one, p[:, 2], two], 1)]
	return np.concatenate(out)


def outward(t, middle):
	# Triangles of a skin turned to face away from a line or point: middle(centres) -> the place each looks away from
	n, c = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), t.mean(1)
	back = (n * (c - middle(c))).sum(1) < 0
	return np.where(back[:, None, None], t[:, ::-1], t)


def together(t, middle):
	# The same for the triangles of one grid, wound alike: all turned or none
	return alike(t, outward(t, middle))


def line(c):
	# The body's middle at each place's station
	up = np.interp(c[:, 0], [0, 50, 120, 200, 440, 523, 575], [0, 2, 10, 8, 2, 2.9, 2])
	return np.stack([c[:, 0], np.zeros(len(c)), up], 1)


CANOPY = {k: np.array(v, float) for k, v in airframe.FACTS["canopy"].items() if isinstance(v, list)}


def glazed(p):
	# How far places on the hull lie inside the canopy glass's edge: above its foot, and between its front and back edges
	s, y = p[..., 0], np.abs(p[..., 1])
	line = lambda name, v: np.interp(v, *CANOPY[name].T)
	return np.minimum(p[..., 2] - line("glass", s), np.minimum(s - line("front", y), line("back", y) - s))


def tipped(p):
	# How far places on the nose lie ahead of the radome's rear edge
	return np.interp(p[..., 2], CANOPY["radome"][:, 0], CANOPY["radome"][:, 1]) - p[..., 0]


def chin():
	# The sensor window under the nose: panes set in frames, port and starboard: (triangles of glass, triangles of frame)
	f = airframe.FACTS["chin"]
	glass, frame = [], []
	for names in f["panes"] + f["solid"]:
		p = np.array([f["corners"][n] for n in names], float)
		if names in f["solid"]:
			frame += [np.stack([p[0], p[i], p[i + 1]]) for i in range(1, len(p) - 1)]
			continue
		n = np.cross(p[1] - p[0], p[2] - p[0])
		n /= np.linalg.norm(n)
		side = np.roll(p, -1, 0) - p
		side /= np.linalg.norm(side, axis=1)[:, None]
		within = np.cross(n, side)
		within *= np.sign(((p.mean(0) - p) * within).sum(1))[:, None]
		inner = []
		for i in range(len(p)):        # where two edges, each moved in by the frame's width, meet
			a, b = i - 1, i
			m = np.stack([within[a], within[b], n])
			inner.append(np.linalg.solve(m, [within[a] @ p[i] + f["bar"], within[b] @ p[i] + f["bar"], n @ p[i]]))
		q = np.array(inner)
		glass += [np.stack([q[0], q[i], q[i + 1]]) for i in range(1, len(q) - 1)]
		for i in range(len(p)):
			j = (i + 1) % len(p)
			frame += [np.stack([p[i], p[j], q[j]]), np.stack([p[i], q[j], q[i]])]
	middle = lambda c: np.broadcast_to([66.0, 0, -18.0], c.shape)
	return outward(np.array(glass), middle), outward(np.array(frame), middle)


def collared(grid):
	# The body's rear end drawn onto the nozzle collar's circle, over its last foot and a half, where it runs beside it: under and over the engine
	f = airframe.FACTS["nozzle"]
	y, z = grid[..., 1], grid[..., 2] - f["axis"]
	r, a = np.hypot(y, z), np.degrees(np.arctan2(np.abs(y), -z))
	ease = lambda v: np.clip(v, 0, 1) ** 2 * (3 - 2 * np.clip(v, 0, 1))
	share = ease((grid[..., 0] - 505) / 16) * np.maximum(ease((66 - a) / 11), ease((a - 112) / 11))
	to = 1 + (f["collar"]["radius"] / np.maximum(r, 1) - 1) * share
	return np.stack([grid[..., 0], y * to, f["axis"] + z * to], -1)


def nodes(fine=1.0):
	# {node: [(triangles facing out, finish), ...]}
	out = {}
	step = 3.0 / fine
	hull = airframe.hull(np.unique(np.concatenate([[0.05, 0.6, 1.5, 3], np.arange(5, 224.1, step), [airframe.SEAM]])))
	at = airframe.slot(airframe.HULL)
	low, high = at["bilge"], at["chine"]
	before = lambda p: 1.0 - airframe.behind(p)          # outside, the hull stops where the cowl begins; between bilge and edge it runs on as the duct's wall
	hull = np.concatenate([clipped(triangles(hull[:, : low + 1]), before), triangles(hull[hull[:, 0, 0] <= airframe.SEAM + 0.01][:, low : high + 1]), clipped(triangles(hull[:, high:]), before)])
	hull = together(hull, line)
	past = np.clip(airframe.behind(hull), 0, 1)[..., None]        # it runs an inch on under the cowl, sinking a little, so that no gap opens between them
	hull = hull - np.concatenate([np.zeros_like(past), np.zeros_like(past), 0.12 * past * np.where(hull[..., 2:3] > 7.0, 1, -1)], -1)
	radome, rest = clipped(hull, tipped), clipped(hull, lambda p: -tipped(p))
	glass, hull = clipped(rest, glazed), clipped(rest, lambda p: -glazed(p))
	frame, hull = clipped(hull, cockpit.framed), clipped(hull, lambda p: -cockpit.framed(p))
	lid = cockpit.canopy(glass, frame)
	ends = [r[0] for f in airframe.FACTS["fairings"].values() if isinstance(f, dict) for r in f["stations"]] + [airframe.FACTS["trail"]["hinge"], airframe.FACTS["trail"]["hinge"] + 0.4]
	grid = airframe.Body("cowl").grid(np.unique(np.concatenate([np.arange(160, 523.1, step), np.arange(194, 341, step / 2), ends, [523.0], np.arange(*airframe.FACTS["shelf"]["rings"]) if airframe.FACTS.get("shelf") else []])))
	grid = collared(grid)
	above = airframe.slot(airframe.COWL)["edge"] + 1
	cowls = {}
	before = np.concatenate([grid[:, :above], split(grid[:, above:], 4)], 1)
	for side in (1, -1):        # the fairings differ from side to side
		g = np.concatenate([grid[:, :above], airframe.swollen(split(grid[:, above:], 4), side)], 1)
		flat, skin = whole(before), whole(g)        # turned out as the skin is without its fairings, whose inner sides look back across the body
		skin = skin if (together(flat, line) == flat).all() else skin[:, ::-1]
		skin, mouth = (real(skin), None) if side > 0 else dorsal.mouth(before, g, skin)
		cowls[side] = clipped(skin, airframe.behind)
	(hull, cowls[1], cowls[-1]), wells, made = bays.opened((hull, cowls[1], cowls[-1]))
	(cowls[1], cowls[-1]), upper, lids = dorsal.opened(cowls[1], cowls[-1])
	cover, skirts, hollow, outline = airframe.scoop()
	for side in (1, -1):
		cowls[side] = doors.cut(cowls[side], outline)[0]
	cowls[-1] = mirrored(cowls[-1])
	lip, inner, duct = airframe.duct()
	middle = lambda c: np.stack([c[:, 0], *(np.interp(c[:, 0], duct[:, 0, 0], duct[..., k].mean(1)) for k in (1, 2))], 1)
	forward = triangles(lip)
	forward = np.where((np.cross(forward[:, 1] - forward[:, 0], forward[:, 2] - forward[:, 0])[:, 0] > 0)[:, None, None], forward[:, ::-1], forward)
	inside = [(forward, "skin"), (together(triangles(inner), middle)[:, ::-1], "skin"), (together(triangles(duct, True), middle)[:, ::-1], "duct")]
	face = fan(duct[-1])
	inside.append((np.where((np.cross(face[:, 1] - face[:, 0], face[:, 2] - face[:, 0])[:, 0] > 0)[:, None, None], face[:, ::-1], face), "dark"))
	stern = grid[-1]
	f = airframe.FACTS["nozzle"]
	out_ = (stern - [0, 0, f["axis"]]) * [0, 1, 1]
	rim = [stern[0, 0], 0, f["axis"]] + out_ * ((f["collar"]["radius"] - 0.1) / np.maximum(np.linalg.norm(out_, axis=1), 1))[:, None]
	stern = triangles(np.stack([stern, rim]))
	stern = np.where((np.cross(stern[:, 1] - stern[:, 0], stern[:, 2] - stern[:, 0])[:, 0] < 0)[:, None, None], stern[:, ::-1], stern)
	moved, held = {}, []
	if lift.F:        # the B's fan, its engine's extra intake and its turning pipe
		hull, cowls[1], other, stern, inside, held, moved = lift.opened(hull, cowls[1], mirrored(cowls[-1]), stern, inside)
		cowls[-1] = mirrored(other)
	boom = airframe.boom()
	body = [(radome, "radome"), (hull, "skin"), (stern, "skin")] + inside + [(wells["skin"], "skin"), (wells["white"], "white")]
	def solid(g):
		# Closed rings as a solid. Its ends are turned out along the body: a line down its middle says nothing of them
		side = together(triangles(g, True), lambda c: np.stack([np.interp(c[:, 0], g.mean(1)[:, 0], g.mean(1)[:, j]) if j else c[:, 0] for j in range(3)], 1))
		ends = [np.where((np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])[:, 0] * way < 0)[:, None, None], f[:, ::-1], f) for f, way in ((fan(g[0]), -1), (fan(g[-1]), 1))]
		return np.concatenate([side, *ends])
	both = lambda items: [(np.concatenate([t, (t * [1, -1, 1])[:, ::-1]]), f) for t, f in items]
	apart = []        # what the starboard side alone has
	if refuelling.F:
		cut, walls, flap = refuelling.opened(hull)
		body[1] = (stern[:0], "skin")
		apart = [(hull, "skin")] + [(mirrored(t), f) for t, f in [(cut, "skin"), *((t, f) for f, t in walls.items()), *refuelling.fixed()]]
	glass, frame = chin()
	blister = airframe.lump("blister")
	round_ = lambda g: outward(np.concatenate([triangles(g), fan(g[0]), fan(g[-1])]), lambda c: np.stack([c[:, 0].clip(g[2, 0, 0], g[-3, 0, 0]), np.full(len(c), g[:, 1:-1, 1].mean()), np.full(len(c), g[..., 2].max())], 1))
	body += [(glass, "sensor"), (frame, "skin")]
	mounts, lone = fitout.nose(bays.nose_roof)
	below, under = lambda c: c + [0, -6.0, 20.0], lambda c: np.broadcast_to(cover.mean((0, 1)) + [0, 0, 1.0], c.shape)
	body += [(np.concatenate([together(triangles(cover), below), *(together(triangles(g), under) for g in skirts)]), "skin")]
	body += [(np.concatenate([together(triangles(g), lambda c, k=k: c + [0, 0, k]) for g, k in zip(hollow, (9.0, 9.0, -9.0))]), "dark")]
	out["airframe"] = [(round_(blister), "skin"), (np.concatenate([cowls[1], cowls[-1]]), "skin")] + both(body + [(solid(boom), "skin")] + fitout.bay(bays.bay_roof) + fitout.wheel(bays.well_roof, bays.under) + fitout.probe() + mounts) + hook.fixed() + lone + upper + [(mirrored(t), f) for t, f in mouth] + apart + held
	out.update(lids)
	out["reflectors"] = dorsal.reflectors()
	out.update(pylon.nodes())
	if pod.F:
		out.update(pod.nodes())
	out.update({**moved, **nozzle.petals()} if lift.F else nozzle.nodes())
	for name, piece in made.items():
		items = [(piece["skin"], "skin"), (piece["white"], "white")]
		if name == "nose_rear":
			import naval
			out[bays.NAME[name]] = items + naval.door(bays.F["thick"][name])
			continue
		if name in bays.WHOLE:        # the hook's
			out[bays.NAME[name]] = items + (hook.door() if name == "hook" else [])
			continue
		if "arms" in (bays.F["hinges"].get(name) or {}):
			import naval
			items = items + naval.arms()
		out[bays.NAME[name].format("left")], out[bays.NAME[name].format("right")] = items, [(mirrored(t), f) for t, f in items]
	held = fitout.launcher(lambda s, y: float(np.ravel(bays.under(np.array([s]), np.array([y])))[0]) + bays.F["thick"]["bay_inner"])
	for name, items in (("launcher_inner_", held), ("launcher_outer_", fitout.rail(bays.bay_roof))):
		out[name + "left"], out[name + "right"] = items, [(mirrored(t), f) for t, f in items]
	folded, joints = gear.nodes()
	for name, items in folded.items():
		out[name] = [(joints.moved(t, name, {}), f) for t, f in items]
	if refuelling.F:
		joints = Rig()
		refuelling.join(joints)
		out["probe_door"] = [(mirrored(t), f) for t, f in refuelling.lid(flap)]
		out.update({n: [(joints.moved(t, n, {}), f) for t, f in items] for n, items in refuelling.drawn().items()})
	out.update(hook.nodes())
	out["canopy"], out["cockpit"], out["pilot"] = lid, cockpit.fittings(), cockpit.pilot()
	surfaces = airframe.surfaces()
	foot = surfaces.pop("foot")
	if airframe.FOLDS:
		for name, items in fold.panels(surfaces.pop("wing_inner"), surfaces.pop("wing_outer")).items():
			out[name + "_left"], out[name + "_right"] = items, [(mirrored(t), f) for t, f in items]
	if lift.F:        # the roll posts' doorways, cut in the wing's fixed skin
		wing, inside, door = lift.rolled(walled(surfaces.pop("wing")))
		out["wing_left"], out["wing_right"] = [(wing, "skin")] + inside, [(mirrored(t), f) for t, f in [(wing, "skin")] + inside]
		lift.pair(out, "roll", door)
	for name, g in surfaces.items():
		t = walled(g)
		if name == "fin":
			t = np.concatenate([t, walled(foot, 0)])
		if name == "tailplane":
			t = np.concatenate([t, solid(airframe.boom(moving=True))])
		if name == airframe.TAIL:        # the wheel fairing's tail rides on it
			tail, over = airframe.trail()
			side = np.stack([tail[:, 0], over])
			t = np.concatenate([t, *(together(triangles(g), lambda c: np.broadcast_to([airframe.FACTS["trail"]["hinge"] + 17, 80.0, 6.0], c.shape)) for g in (tail, side))])
		out[name + "_left"], out[name + "_right"] = [(t, "skin")], [((t * [1, -1, 1])[:, ::-1], "skin")]
	return shed(out) if airframe.SHED else out


def shed(out):
	# The outer half of each wing as nodes of their own, so that it can be torn off, and the ends it leaves closed, dark
	wing, lead, tail = airframe.Panel("wing"), airframe.Cut("flap_leading"), airframe.Cut("flaperon")
	ends = {"wing": (("hollow", lead), ("hollow", tail)), "flap_leading": (None, ("round", lead)), "flaperon": (("round", tail), None)}
	for outer, whole in airframe.SHED.items():
		r = np.roll(wing.ring(airframe.BREAK, *ends[whole]), 4, 0)
		r, n = np.stack([r[:, 0], np.full(len(r), airframe.BREAK - 0.02), r[:, 1]], 1), len(r) // 2
		stub = fold.facing(real(triangles(np.stack([r[:n], r[::-1][:n]]))), lambda c: c + [0, 50, 0])
		for side, cap in (("_left", stub), ("_right", mirrored(stub))):
			cut = [(*doors.parted(t, np.abs(t[..., 1]) - airframe.BREAK), f) for t, f in out[whole + side]]
			out[outer + side] = [(far, f) for far, _, f in cut if len(far)]
			out[whole + side] = [(near, f) for _, near, f in cut if len(near)] + [(cap, "dark")]
	return out


def rig():
	# What moves the gear, the doors, the hook and the canopy: their nodes above stand as it leaves them with every drive at 0
	r = gear.rig()
	bays.join(r)
	dorsal.join(r)
	if refuelling.F:
		refuelling.join(r)
	if lift.F:
		lift.join(r)
	h = airframe.FACTS["canopy"]["hinge"]
	r.add("reflectors", [*airframe.FACTS["reflectors"]["above"][:1], 0, 0], [0, 0, 1], "reflectors", lambda v: v, motion="show")
	pylon.join(r)
	if pod.F:
		pod.join(r)
	fitout.join(r)
	r.add("canopy", [h["place"][0], 0, h["place"][1]], [0, 1, 0] if (turning([0, 1.0, 0], 0.1) @ [1.0, 0, 0])[2] > 0 else [0, -1, 0], "canopy", lambda v: np.radians(h["open"]) * v)
	return r
