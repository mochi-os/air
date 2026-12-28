# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built drogue, or the aircraft, against facts.json: its exported
# triangles, cut, posed and counted, never the numbers the build was given.
# Millimetres.
#
# usage: python3 -I check.py drogue|aircraft OUT.glb OUT.json [WHOLE.glb]
# WHOLE.glb: the aircraft built with every face (build.py --whole or --draft), for what runs into what out of sight
import io, json, math, multiprocessing, os, struct, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
sys.path.insert(0, str(HERE))
import boom as boomed  # noqa: E402
import model as verify  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
INCH = 25.4
RAISED = math.radians(FACTS["layout"]["surfaces"]["spoilers"]["value"]["turn"][1])   # the outer spoilers' whole travel

# Every entry of the facts that holds a guess, and what in it is one: no source or photo found shows it
GUESSES = {
	"layout.breaks": "where each part breaks off and how ragged",
	"layout.boom.rim": "how deep the hollow behind the housing's lip is",
	"layout.fillet": "the breadth of the strip that carries on along the root",
	"layout.engine.reverser": "the depth of the cascades, their lining and the halves' inner walls",
	"layout.gear.main.closure": "how far the leg is drawn up as it stows, when, and its full travel",
	"layout.gear.main.stay": "the way the side stay folds",
	"layout.gear.main.lock": "the top of the lock links, which the leg hides",
	"layout.gear.main.actuator": "where both its ends stand",
	"layout.gear.main.bay": "the belly bay's walls",
	"layout.gear.nose.swing": "how far forward the leg turns",
	"layout.gear.nose.closure": "the full travel",
	"layout.gear.nose.torque": "the lower link's pin on the fork",
	"layout.gear.nose.stay": "its top, hidden in the bay, and how far apart its sides stand there",
	"layout.gear.doors.main": "the after edge's last stretch, where the leg passes",
	"layout.gear.doors.nose": "how far the fore pair open, which end of the rear panel is its foot, and the flaps that shut the notch",
	"layout.gear.motion.stroke": "the seconds each way and the doors' shares of them",
	"layout.surfaces.slats": "their turn, their thickness and the room behind them",
	"layout.surfaces.flaps": "the nose's depth, how the slide goes with the turn, and how near the gear bay the inner one comes",
	"layout.surfaces.spoilers": "their thickness",
	"layout.surfaces.ailerons": "the hinge's height and the gaps at their ends",
	"layout.surfaces.tracks": "the fourth's joint, which the pod hides",
	"layout.surfaces.motion": "the seconds of every surface, for the model viewer alone",
	"layout.tail.plate": "its after end",
	"layout.tail.recess": "its depth, its ends, how the plate lies in it and the bead's height",
	"layout.tail.elevator": "how far up it turns",
	"layout.tail.rudder": "how far it turns",
}


def guessed(entry, path=""):
	# The paths of the facts' entries whose own words say they hold a guess
	if not isinstance(entry, dict):
		return set()
	own = {path} if any("guess" in str(entry.get(k, "")).lower() for k in ("source", "where", "slack", "note")) else set()
	return own.union(*(guessed(v, f"{path}.{k}" if path else k) for k, v in entry.items() if k != "value"))


def ledger(facts=FACTS):
	# The guesses the facts tell of against those entered here
	apart = guessed(facts) ^ set(GUESSES)
	return {"what": f"guesses and ledger apart {sorted(apart)}" if apart else "guesses and ledger apart", "expected": 0.0, "measured": float(len(apart)), "tolerance": 0}


def islands(tris):
	# Triangles grouped by the corners they share: a label for each
	_, corner = np.unique(np.round(tris.reshape(-1, 3), 6), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	parent = np.arange(corner.max() + 1)
	while True:
		low = parent[corner].min(1)
		new = parent.copy()
		for k in range(3):
			np.minimum.at(new, corner[:, k], low)
		new = new[new]
		if (new == parent).all():
			return np.unique(parent[corner[:, 0]], return_inverse=True)[1]
		parent = new


HELD = [None, None]


def _held(k):
	return HELD[0](HELD[1][k])


def split(work, items):
	# [work(item) for each], several at once: in processes that share all there is here as they start, on their own processors. One at a time
	# from within one of them
	items = list(items)
	many = min(6, len(os.sched_getaffinity(0)), len(items))
	if many < 2 or multiprocessing.current_process().daemon:
		return [work(item) for item in items]
	HELD[:] = work, items
	with multiprocessing.get_context("fork").Pool(many) as pool:
		return pool.map(_held, range(len(items)), 1)


def inverted(tris):
	# The closed islands whose faces point inward: how many, and how many are closed. One open by no more than a hundredth of its skin, as a
	# plate is at an end nobody sees, counts as closed
	label = islands(tris)
	wrong = closed = 0
	for k in range(label.max() + 1):
		t = tris[label == k]
		area = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
		if np.linalg.norm(area.sum(0)) > 0.01 * np.linalg.norm(area, axis=1).sum():
			continue
		closed += 1
		middle = t.reshape(-1, 3).mean(0)
		wrong += float(((t.mean(1) - middle) * area).sum()) < 0
	return wrong, closed


def runs(angles, gap):
	# How many separate groups round the circle the angles (degrees) fall in
	a = np.sort(np.asarray(angles) % 360)
	return int((np.diff(np.r_[a, a[0] + 360]) > gap).sum()) if len(a) else 0


def drogue(glb, points, rows):
	facts = FACTS["layout"]["drogue"]
	spec = {k: v["value"] for k, v in facts.items() if isinstance(v, dict)}
	limits = {k: v["value"] * INCH for k, v in FACTS["drogue"]["envelope"].items()}
	model = verify.Model(glb)
	document = json.loads(Path(points).read_text())
	start = spec["guard"]["start"]

	def row(name, expected, measured, tolerance):
		rows.append({"what": name, "expected": float(expected), "measured": float(measured), "tolerance": tolerance})

	def local(tris):
		# stations and radii of triangles in the model's frame
		return start - tris[..., 0] * 1000, np.hypot(tris[..., 1], tris[..., 2]) * 1000

	parts = {m: model.triangles(include=["drogue"], materials=[m]) for m in ("drogue", "canopy", "net")}
	body, canopy, net = parts["drogue"], parts["canopy"], parts["net"]
	everything = np.concatenate(list(parts.values()))

	def slice_(tris, station):
		return verify.cut(tris, [(start - station) / 1000, 0, 0], [1, 0, 0]).reshape(-1, 3) * 1000

	def reach(tris, station, side=max):
		r = np.hypot(*slice_(tris, station)[:, 1:].T)
		return side(r) if len(r) else math.nan

	rings = spec["rings"]
	for name in ("body_fore", "body_aft", "collar_aft"):
		at, radius = rings[name]
		row(f"{name} radius", radius, max(reach(body, at - 0.7), reach(body, at + 0.7)), 5)
	s, r = local(everything)
	row("widest radius", spec["greatest_radius"], r.max(), 5)
	row("rim station", rings["rim_aft"][0], s.max(), 5)
	row("rim radius", rings["rim_aft"][1], reach(canopy, rings["rim_aft"][0] - 6), 8)
	row("tip to aft end", limits["length"], s.max() - spec["seat"], 25)
	row("inside the greatest diameter allowed", 0, max(0, 2 * r.max() - limits["outer"]), 0.01)
	row("clear opening aft", limits["opening"], 2 * reach(np.concatenate([body, net]), spec["rib_inner"][-1][0] - 4, min), 40)
	at = 230   # through the ribs, clear of the collar and the canopy
	p = slice_(body, at)
	turn = np.degrees(np.arctan2(p[:, 2], p[:, 1]))
	row("ribs", spec["ribs"], runs(turn, 3), 0)
	row("rib outer edge", np.interp(at, *np.transpose(spec["rib_outer"])), reach(body, at), 8)
	row("rib inner edge", np.interp(at, *np.transpose(spec["rib_inner"])), reach(body, at, min), 8)
	s, r = local(net)
	row("net's front", spec["net"]["front"], s.min() if len(s) else math.nan, 6)
	row("net on the ribs' outer side", 0, max(0, *(reach(net, x) - reach(body, x) for x in (160, 200, 240, 280))), 3)
	# the holes down the tabs: the rays from the axis through each that meet nothing
	free = [clear(canopy, (start - x) / 1000, spec["ribs"]) for x in spec["canopy"]["holes"]]
	for x, n in zip(spec["canopy"]["holes"], free):
		row(f"open holes at {x}", spec["ribs"], n, 0)
	row("canopy closed between holes", 0, clear(canopy, (start - 355) / 1000, spec["ribs"]), 0)
	stem = model.triangles(include=["stem"])
	swivel = spec["stem"]["swivel"]
	for d, radius in spec["stem"]["profile"][3:-1]:
		row(f"stem radius {d} ahead of the swivel", radius, max(reach(stem, swivel - d - 0.6), reach(stem, swivel - d + 0.6)), 4)
	boot = model.triangles(include=["boot"])
	guard = spec["guard"]
	row("guard's length", guard["length"], boot[..., 0].max() * 1000 - guard["collar_length"], 8)
	pieces = verify.cut(boot, [0, 0, 0.0007], [0, 0, 1]) * 1000   # off the wires' own corners, which lie on the middle plane
	side = pieces.reshape(-1, 3)
	# along the underside: each turn is a piece of its own, joined at the top
	below = pieces[(-pieces[..., 1] > guard["radius"] - 2 * guard["wire"] - 1).all(1) & (-pieces[..., 1] < guard["radius"] + 3).all(1) & (pieces[..., 0] < guard["length"] + 1).all(1)]
	row("guard's turns", guard["turns"], wires(below), 1.01)
	row("hose radius", spec["hose"]["radius"], min(np.abs(side[:, 1])), 1)
	wrong, closed = inverted(np.concatenate([everything, stem, boot]))
	row("closed pieces turned inside out", 0, wrong if closed else math.nan, 0)
	# the canopy is cloth, drawn from both sides: it only stands in the way
	row("the inside of a rib or the coupling seen from outside", 0, insides(everything, 0.002, 0.0022, [(b, h) for h in (-60, 5, 60) for b in range(8, 360, 72)], np.arange(len(everything)) < len(body)), 10)
	at = document["points"]
	row("points: rim", rings["rim_aft"][0], start - at["basket"]["rim"][0] * 1000, 1)
	row("points: widest", local(everything)[1].max(), at["basket"]["widest"] * 1000, 5)
	row("points: guard's end", boot[..., 0].max(), document["boot"]["length"], 0.003)
	row("points: swivel is the drogue's origin", model.rest[model.index["drogue"]][0, 3], at["swivel"][0], 0.0005)
	names = {m for mesh in model.meshes for _, m in mesh}
	row("materials", 0, len(names ^ {"drogue", "canopy", "net"}), 0)
	if names == {"drogue", "canopy", "net"}:
		shone(glb, row)


def wires(pieces):
	# How many wires a cut along the guard passes through: its segments
	# joined where they share an end
	if not len(pieces):
		return math.nan
	_, end = np.unique(np.round(pieces.reshape(-1, 3), 3), axis=0, return_inverse=True)
	group = np.arange(end.max() + 1)
	for a, b in end.reshape(-1, 2).tolist() * 2:
		while group[a] != a:
			a = group[a]
		while group[b] != b:
			b = group[b]
		group[max(a, b)] = min(a, b)
	return int((group == np.arange(len(group))).sum())


def clear(tris, x, count):
	# Of the rays out from the axis at x, one through each tab's middle, how
	# many meet none of the triangles
	n = 0
	turned = (np.arange(count) + 0.5) * 2 * math.pi / count
	for a in turned:
		d = np.array([0, math.cos(a), math.sin(a)])
		o = np.array([x, 0, 0])
		e1, e2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
		h = np.cross(d, e2)
		det = (e1 * h).sum(1)
		ok = np.abs(det) > 1e-14
		f = 1 / np.where(ok, det, 1)
		s = o - tris[:, 0]
		u = f * (s * h).sum(1)
		q = np.cross(s, e1)
		v = f * (q @ d)
		t = f * (e2 * q).sum(1)
		n += not (ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)).any()
	return n


# The aircraft's joints: each node's drive, and the finishes of a painted build
SIDES = ("left", "right")
DRIVES = {
	"boom_roll": "boom.roll", "boom_pitch": "boom.pitch", "boom_tube": "boom.extend", "boom_nozzle_yaw": "boom.nozzle.yaw", "boom_nozzle": "boom.nozzle.pitch",
	**{f"boom_rudder_{s}": f"boom.rudder.{s}" for s in SIDES}, **{f"fan_{s}": "fan" for s in SIDES}, **{f"pod_{s}_turbine": "turbine" for s in SIDES},
	**{f"pod_{s}_stowed": f"stowed.{s}" for s in SIDES}, **{f"flex_{k}_{s}": "load" for k in ("engine", "pod", "gear") for s in SIDES}, **{f"wing_{s}": "load" for s in SIDES},
}
# The wing's moving surfaces, the tail's and the engines', each with its own drive ({} the side), all but the last three on a bend joint of their own
SURFACES = {
	"slat_inner": "slat", "slat_outer": "slat", "flap_inner": "flap", "flap_outer": "flap", **{f"flap_track_{k}": "flap" for k in (1, 2, 3, 4)},
	"spoiler_inner": "spoiler.{}", "spoiler_outer": "spoiler.{}", "aileron_inner": "aileron.{}", "aileron_outer": "aileron.{}",
}
DRIVES.update({f"{n}_{s}": d.format(s) for n, d in SURFACES.items() for s in SIDES})
DRIVES.update({f"flex_{n}_{s}": "load" for n in SURFACES for s in SIDES})
# What each break parts (torn.py): the outer half of the wing and of each surface the break crosses, moving as the inner does; and the rest's pieces, which move with what they break from
HALVES = {"wing": "wing_outer", "slat_outer": "slat_tip", "flap_outer": "flap_tip", "spoiler_outer": "spoiler_tip"}
DRIVES.update({f"{at}{outer}_{s}": DRIVES[f"{at}{n}_{s}"] for n, outer in HALVES.items() for at in ("", "flex_") if at + n + "_left" in DRIVES for s in SIDES})
TORN = {**{f"{n}_{s}": (f"{outer}_{s}",) for n, outer in {**HALVES, "engine": "engine_mount"}.items() for s in SIDES}, "body": ("fin",), "tailplane": ("tailplane_left", "tailplane_right"), "boom_pitch": ("boom_mast",)}
DRIVES.update({"tailplane": "trim", "rudder": "rudder", **{f"elevator_{s}": "elevator" for s in SIDES}, **{f"apron_{s}": "trim" for s in SIDES}, **{f"reverser_{s}": f"reverser.{s}" for s in SIDES}})
# The gear's: what each drive moves on a main leg, and on the nose's
LEGS = {
	"gear.main": ("", "_actuator", "_actuator_rod", "_bogie_stow", "_door_upper", "_lock_lower", "_lock_turn", "_lock_upper", "_shrink", "_stay_lower", "_stay_turn", "_stay_upper", "_torque_lower_stow", "_torque_upper_stow", "_trimmer_stow"),
	"gear.doors": ("_door",), "oleo.{}": ("_bogie", "_oleo", "_torque_lower", "_torque_upper", "_trimmer"), "wheel.{}": ("_wheels_aft", "_wheels_fore"),
}
NOSE = {
	"gear.nose": ("", "_door_flap_left", "_door_flap_right", "_door_left", "_door_rear", "_door_right", "_stay_lower", "_stay_upper"), "gear.doors": ("_door_fore_left", "_door_fore_right"),
	"steering": ("_collar", "_jack_left", "_jack_right", "_jack_rod_left", "_jack_rod_right"), "oleo.nose": ("_oleo", "_torque_lower", "_torque_upper"), "wheel.nose": ("_wheels",),
}
DRIVES.update({f"gear_{s}{n}": d.format(s) for d, names in LEGS.items() for n in names for s in SIDES})
DRIVES.update({f"gear_nose{n}": d for d, names in NOSE.items() for n in names})
BAREST = {"paint": 0.04, "wings": 0.55, "pods": 0.6, "gear": 0.92, "drogue": 0.55, "canopy": 0.55}   # the most metallic finish each sheet holds: none, bare aluminium, the pods' and boom's steel, the oleos' chrome, the drogue's bright steel, whose one sheet its canopy wears too
MATERIALS = {"paint", "wings", "pods", "gear", "window_glass", "glass"}
TAIL = ("body", "tailplane", "elevator_left", "elevator_right", "apron_left", "apron_right", "rudder")
BOOM = ("boom_pitch", "boom_tube", "boom_nozzle", "boom_rudder_left", "boom_rudder_right")


class Whole(verify.Model):
	# The aircraft with nothing shot away: parts() gives each torn part (TORN)
	# as one again under the name of what stays, without the faces that close its
	# break, which lie against each other; pieces() gives them as they are
	def __init__(self, path):
		super().__init__(path)
		self.shut, rest = {}, self.pieces()
		for stays, gone in TORN.items():
			for name in gone:
				self.shut[stays, name] = np.flatnonzero(closing(rest[stays], rest[name])), np.flatnonzero(closing(rest[name], rest[stays]))

	def pieces(self, posed=None):
		return super().parts(posed)

	def parts(self, posed=None, materials=None):
		out = super().parts(posed, materials)
		if materials is not None:
			return out
		for stays, gone in TORN.items():
			own = [np.delete(out[stays], np.concatenate([self.shut[stays, n][0] for n in gone]), 0)]
			out[stays] = np.concatenate(own + [np.delete(out.pop(n), self.shut[stays, n][1], 0) for n in gone])
		return out

	def under(self, name):
		# a node's name and those of all it carries
		i = self.index[name]
		return [name, *(n for c in self.nodes[i]["children"] for n in self.under(self.nodes[c]["name"]))]


def crossings(a, b):
	# Where two sets of triangles pass through each other: the points at which
	# an edge of either meets a face of the other (K, 3)
	out = []
	low, high = np.maximum(a.min((0, 1)), b.min((0, 1))), np.minimum(a.max((0, 1)), b.max((0, 1)))
	near = lambda t: t[((t.min(1) <= high) & (t.max(1) >= low)).all(1)]
	a, b = near(a), near(b)
	for edges, faces in ((a, b), (b, a)):
		if not len(edges) or not len(faces):
			continue
		p = edges.reshape(-1, 3)
		d = edges[:, [1, 2, 0]].reshape(-1, 3) - p
		least, most = np.minimum(p, p + d), np.maximum(p, p + d)
		for t in faces:
			m = np.flatnonzero(((least <= t.max(0)) & (most >= t.min(0))).all(1))
			if not len(m):
				continue
			u, v, s = t[1] - t[0], t[2] - t[0], p[m] - t[0]
			q = np.cross(d[m], v)
			det = q @ u
			f = np.where(np.abs(det) > 1e-14, 1 / np.where(np.abs(det) > 1e-14, det, 1), np.nan)
			r = np.cross(s, u)
			i, j, k = (s * q).sum(1) * f, (d[m] * r).sum(1) * f, (r @ v) * f
			hit = (i >= 0) & (j >= 0) & (i + j <= 1) & (k >= 0) & (k <= 1)
			out.append(p[m][hit] + d[m][hit] * k[hit][:, None])
	return np.concatenate(out) if out else np.zeros((0, 3))


def sampled(tris, gap):
	# Points over triangles, no further apart than gap along each one's longest
	# side and up its height, from that side itself: begun half a step in, a fan
	# of slivers has none near its middle, which then reads as a hole. And which
	# triangle each is of
	sides = np.linalg.norm(np.roll(tris, -1, 1) - tris, axis=2)
	k, r = sides.argmax(1), np.arange(len(tris))
	a, b, c = tris[r, k], tris[r, (k + 1) % 3], tris[r, (k + 2) % 3]
	high = np.linalg.norm(np.cross(b - a, c - a), axis=1) / np.maximum(sides.max(1), 1e-9)
	n, m = (np.maximum(np.ceil(v / gap), 1).astype(int) for v in (sides.max(1), high))
	own = np.repeat(r, n * m)
	i = np.arange(len(own)) - np.repeat(np.cumsum(n * m) - n * m, n * m)
	u, v = ((i // m[own] + 0.5) / n[own])[:, None], (i % m[own] / m[own])[:, None]
	base = a[own] + (b - a)[own] * u
	return (base + (c[own] - base) * v).astype(np.float32), own


def insides(tris, pixel, tolerance, views, mine=None):
	# How many places show the inside of a surface first to an eye far off: at
	# each view's bearing and height, squares two pixels across whose nearest
	# face is a back, by more than tolerance. A hole in a closed skin is one.
	# mine: the triangles whose backs count, all unless given; the rest only
	# stand in the way
	normal, (p, own) = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), sampled(tris, pixel * 0.7)
	asked = np.ones(len(own), bool) if mine is None else mine[own]

	def seen(view):
		bearing, height = view
		eye = np.array([math.cos(height) * math.cos(bearing), math.sin(height), math.cos(height) * math.sin(bearing)])
		right = np.cross(eye, [0, 1, 0]) / math.cos(height)
		u, v = (np.floor(q - q.min()).astype(np.int64) for q in (p @ right / pixel, p @ np.cross(right, eye) / pixel))
		wide, tall, far, front = u.max() + 1, v.max() + 1, -(p @ eye), (normal @ eye > 0)[own] | ~asked
		faces, backs = (np.full(wide * tall, np.inf) for _ in range(2))
		np.minimum.at(faces, (v * wide + u)[front], far[front])
		np.minimum.at(backs, (v * wide + u)[~front], far[~front])
		shown = (backs < faces - tolerance).reshape(tall, wide)
		return int((shown[:-1, :-1] & shown[1:, :-1] & shown[:-1, 1:] & shown[1:, 1:]).sum())
	return sum(split(seen, np.radians(views)))


def buried(points, tris, reach=0.12):
	# How deep, at most, any of the points lies straight behind the triangle
	# nearest it, and where: past an edge, or further than reach, is not in it
	cell, best = 2 * reach, (0.0, None)
	points = points[((points > tris.min((0, 1)) - reach) & (points < tris.max((0, 1)) + reach)).all(1)]
	tris = tris[((tris.max(1) > points.min(0) - reach) & (tris.min(1) < points.max(0) + reach)).all(1)] if len(points) else tris[:0]
	if not len(tris):
		return best
	low, high = (np.floor(v / cell).astype(int) for v in (tris.min(1) - reach, tris.max(1) + reach))
	held = {}
	for k, (a, b) in enumerate(zip(low, high)):
		for x in range(a[0], b[0] + 1):
			for y in range(a[1], b[1] + 1):
				for z in range(a[2], b[2] + 1):
					held.setdefault((x, y, z), []).append(k)
	order = np.floor(points / cell).astype(int)
	spots, which = np.unique(order, axis=0, return_inverse=True)
	which = which.reshape(-1)
	for i, spot in enumerate(spots):
		near = held.get(tuple(spot))
		if not near:
			continue
		p, t = points[which == i], tris[near]
		a, e, f = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
		n = np.cross(e, f)
		size = np.linalg.norm(n, axis=1)
		ok = size > 1e-10
		a, e, f, n, t = a[ok], e[ok], f[ok], n[ok] / size[ok][:, None], t[ok]
		if not len(a):
			continue
		w = p[:, None] - a
		up = (w * n).sum(2)
		ee, ff, ef = (e * e).sum(1), (f * f).sum(1), (e * f).sum(1)
		we, wf, over = (w * e).sum(2), (w * f).sum(2), ee * ff - ef * ef
		u, v = (ff * we - ef * wf) / over, (ee * wf - ef * we) / over
		far = np.where((u >= 0) & (v >= 0) & (u + v <= 1), np.abs(up), np.inf)
		for k in range(3):
			q, d = t[:, k], t[:, (k + 1) % 3] - t[:, k]
			c = np.clip(((p[:, None] - q) * d).sum(2) / np.maximum((d * d).sum(1), 1e-20), 0, 1)
			far = np.minimum(far, np.linalg.norm(p[:, None] - q - d * c[..., None], axis=2))
		least = far.min(1)
		up = np.where(far < least[:, None] + 1e-6, up, 0)   # of the faces as near as each other, the one it stands most square to
		deep = -up[np.arange(len(p)), np.abs(up).argmax(1)]
		deep = np.where((least < reach) & (deep > 0.85 * least), deep, 0)
		if deep.max() > best[0]:
			best = float(deep.max()), p[deep.argmax()]
	return best


def spread(tris, gap=0.09):
	# Points over the triangles and along their edges, no further apart than that
	n = np.clip(np.ceil(np.linalg.norm(tris - np.roll(tris, 1, 1), axis=2).max(1) / gap), 1, 30).astype(int)
	out = []
	for k in np.unique(n):
		t, at = tris[n == k], np.array([(i / k, j / k) for i in range(k + 1) for j in range(k + 1 - i)])
		out.append((t[:, None, 0] * (1 - at.sum(1))[None, :, None] + t[:, None, 1] * at[None, :, :1] + t[:, None, 2] * at[None, :, 1:]).reshape(-1, 3))
	return np.unique(np.round(np.concatenate(out), 4), axis=0)


def dipped(tris, spots):
	# How far, at most, the inside of a face lies under everything else at any
	# of these places in plan (x, z), seen from straight below
	a, e, f = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	down, most = e[:, 2] * f[:, 0] - e[:, 0] * f[:, 2], 0.0   # the normal's upright part
	for x, z in spots:
		s, t = x - a[:, 0], z - a[:, 2]
		with np.errstate(divide="ignore", invalid="ignore"):
			i, j = (f[:, 0] * t - f[:, 2] * s) / down, (e[:, 2] * s - e[:, 0] * t) / down
			hit = np.flatnonzero((i >= 0) & (j >= 0) & (i + j <= 1) & (np.abs(down) > 1e-12))
		high, back = a[hit, 1] + i[hit] * e[hit, 1] + j[hit] * f[hit, 1], down[hit] > 0
		if back.any() and not back.all():
			most = max(most, high[~back].min() - high[back].min())
	return most


def gaps(tris, own, least=0.006, beyond=0.002):
	# Whose places an eye outside sees through, how many of each: past an edge
	# only one face has, `beyond` its middle or either end, with nothing between
	# it and the eye, what the eye meets behind is the inside of a face. own: each
	# triangle's owner, a number; edges under `least` are left out
	corners = np.round(tris.reshape(-1, 3) / 2e-4).astype(np.int64)
	_, first, weld = np.unique(corners, axis=0, return_index=True, return_inverse=True)
	at, weld = tris.reshape(-1, 3)[first], weld.reshape(-1, 3)
	ends = np.concatenate([weld[:, [k, (k + 1) % 3]] for k in range(3)])
	face, across = np.tile(np.arange(len(tris)), 3), np.concatenate([weld[:, (k + 2) % 3] for k in range(3)])
	whole = np.tile((weld != np.roll(weld, 1, 1)).all(1), 3)
	ends, face, across = ends[whole], face[whole], across[whole]
	_, which, shared = np.unique(np.sort(ends, 1), axis=0, return_inverse=True, return_counts=True)
	size = np.linalg.norm(at[ends[:, 1]] - at[ends[:, 0]], axis=1)
	a, e, f = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	normal = np.cross(e, f)
	normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-20)[:, None]
	# the faces by the half metre cells they come within `spare` of: a line
	# read every quarter metre along meets none it does not find there
	cell, step, spare = 0.5, 0.25, 0.13
	base = tris.min((0, 1)) - 1
	low, high = (np.floor((v - base) / cell).astype(np.int64) for v in (tris.min(1) - spare, tris.max(1) + spare))
	shape_, wide = high.max(0) + 2, high - low + 1
	total = wide.prod(1)
	owner = np.repeat(np.arange(len(tris)), total)
	turn_ = np.arange(total.sum()) - np.repeat(np.cumsum(total) - total, total)
	across_, up_ = wide[owner, 2], wide[owner, 1]
	where = np.stack([turn_ // (across_ * up_), turn_ // across_ % up_, turn_ % across_], -1) + low[owner]
	where = np.ravel_multi_index(where.T, shape_)
	order = np.argsort(where, kind="stable")
	held, first_ = owner[order], np.searchsorted(where[order], np.arange(shape_.prod() + 1))
	long = np.linalg.norm(tris.max((0, 1)) - tris.min((0, 1))) + 1

	def met(p, d, reach):
		# the first face a line meets: how far, and whether from behind
		spots = np.floor((p + np.arange(0, reach + step, step)[:, None] * d - base) / cell).astype(np.int64)
		spots = np.unique(np.ravel_multi_index(spots[((spots >= 0) & (spots < shape_)).all(1)].T, shape_))
		among = np.unique(np.concatenate([held[first_[c] : first_[c + 1]] for c in spots] or [held[:0]]))
		v, w, s = e[among], f[among], p - a[among]
		h = np.cross(d, w)
		det = (v * h).sum(1)
		ok = np.abs(det) > 1e-14
		over = np.where(ok, 1 / np.where(ok, det, 1), 0)
		q, i = np.cross(s, v), (s * h).sum(1) * over
		j, far = q @ d * over, (w * q).sum(1) * over
		ok &= (i >= 0) & (i <= 1) & (j >= 0) & (i + j <= 1) & (far > 1e-6) & (far < reach)
		if not ok.any():
			return None
		k = np.where(ok, far, np.inf).argmin()
		return float(far[k]), bool(normal[among[k]] @ d > 0)

	def open_(spot, n, out, along):
		# whether any eye sees an inside through one place, wider than the hair
		# a line finds where one face's corner lies on another's edge: a line
		# beside it, across an edge whichever way that runs, meets an inside too
		slants = [(along * x + out * y) / math.sqrt(2) for x in (1, -1) for y in (1, -1)]
		for tilt, turn in [(x, y) for x in (0, 0.3, 0.7, -0.7) for y in (0, 0.7, -0.7)] + [(12, 0)]:   # the last all but edge on, in under it
			eye = n + out * tilt + along * turn
			eye /= np.linalg.norm(eye)
			start = spot + eye * 2e-4
			if met(start, eye, 0.4):   # most are shut in close by
				continue
			hit = met(start, -eye, 0.4)
			if hit and not (hit[1] and hit[0] > 0.004) or met(start, eye, long):
				continue
			hit = hit or met(start, -eye, long)
			if hit and hit[1] and any((b := met(start + w * 2e-4, -eye, long)) and b[1] and b[0] > 0.004 for w in slants):
				return True
		return False

	def through(k):
		p, q = at[ends[k]]
		n, along = normal[face[k]], (q - p) / size[k]
		out = np.cross(along, n)
		out *= np.sign(out @ ((p + q) / 2 - at[across[k]])) or 1
		return any(open_(p + (q - p) * share + out * beyond, n, out, along) for share in ((0.5, 0.12, 0.88) if size[k] > 0.05 else (0.5,)))

	edges = np.where((shared[which.reshape(-1)] == 1) & (size >= least))[0]
	lots = np.array_split(edges, max(len(edges) // 200, 1))
	open__ = np.concatenate(split(lambda lot: [through(k) for k in lot], lots)).astype(bool)
	return np.bincount(own[face[edges[open__]]], minlength=own.max() + 1)


def dressed(glb):
	# What each painted material wears: {name: (its colour, its surface map,
	# whether the map's red is named as its shading)}, the images as arrays
	from PIL import Image
	data = Path(glb).read_bytes()
	size = struct.unpack_from("<I", data, 12)[0]
	document, start, images = json.loads(data[20 : 20 + size]), 28 + size, {}

	def image(texture):
		if texture is None:
			return None
		k = document["textures"][texture["index"]]["source"]
		if k not in images:
			view = document["bufferViews"][document["images"][k]["bufferView"]]
			at = start + view.get("byteOffset", 0)
			images[k] = np.asarray(Image.open(io.BytesIO(data[at : at + view["byteLength"]])).convert("RGB"))
		return images[k]

	out = {}
	for m in document["materials"]:
		worn = m.get("pbrMetallicRoughness", {})
		if "baseColorTexture" in worn:
			surface = image(worn.get("metallicRoughnessTexture"))
			out[m["name"]] = image(worn["baseColorTexture"]), surface, surface is not None and image(m.get("occlusionTexture")) is surface
	return out


def follows(light, sky, shine, size=8):
	# How far a sheet's paint darkens with its own shading, 1 where one is laid
	# on the other in full: the slope of the first on the second within small
	# squares the shading changes across, those of one finish alone, which its
	# even shine tells
	high, wide = (n // size * size for n in light.shape)
	squares = lambda v: v[:high, :wide].reshape(high // size, size, wide // size, size).swapaxes(1, 2).reshape(-1, size * size)
	shade, paint = (np.log(np.maximum(squares(v), 0.004)) for v in (0.4 + 0.6 * sky, light))
	shade, paint = (v - v.mean(1)[:, None] for v in (shade, paint))
	varied = (shade.std(1) > 0.05) & (np.max([np.ptp(squares(v), 1) for v in shine], 0) < 0.06)
	return float(np.median((shade * paint).sum(1)[varied] / (shade**2).sum(1)[varied])) if varied.sum() > 20 else math.nan


def shone(glb, row):
	# Rows on a painted build's maps: every painted material takes its shading,
	# roughness and metalness from one image, each of the three drawn, and no
	# colour carries the shading as well, or the engine would lay it on twice
	worn = dressed(glb)
	row("materials: painted ones without a map of shading and shine", 0, sum(not named for _, _, named in worn.values()), 0)
	seen = set()
	for name, (colour, surface, named) in sorted(worn.items()):
		if not named or id(surface) in seen:
			continue
		seen.add(id(surface))
		step = colour.shape[0] // surface.shape[0]
		light = (colour[::step, ::step].max(2) / 255.0) ** 2.2
		sky, rough, metal = np.moveaxis(surface / 255.0, 2, 0)
		row(f"materials: {name}'s shading and roughness left flat", 0, sum(np.ptp(np.percentile(v, (0.5, 99.5))) < 0.1 for v in (sky, rough)), 0)
		row(f"materials: {name}'s barest metal", BAREST[name], np.percentile(metal, 99.9), 0.1)
		row(f"materials: {name}'s paint darkened with its shading", 0, follows(light, sky, (rough, metal)), 0.25)


def loose(tris, near):
	# How far along, mm, the edges only one face has stand open: those whose
	# corners all pass near(corners), and whose middles lie on no other face
	ends = tris[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2, 3)
	own = np.repeat(np.arange(len(tris)), 3)
	_, welded = np.unique(np.round(ends.reshape(-1, 3) / 2e-4).astype(np.int64), axis=0, return_inverse=True)
	pairs = np.sort(welded.reshape(-1, 2), 1)
	_, which, shared = np.unique(pairs, axis=0, return_inverse=True, return_counts=True)
	open_ = (shared[which.reshape(-1)] == 1) & (pairs[:, 0] != pairs[:, 1]) & near(ends.reshape(-1, 3)).reshape(-1, 2).all(1)
	return 1000 * sum(np.linalg.norm(b - a) for (a, b), i in zip(ends[open_], own[open_]) if distance((a + b) / 2, np.delete(tris, i, 0)) > 0.001)


def distances(point, tris):
	# From a point to each of the triangles
	a, e, f = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	n = np.cross(e, f)
	size = np.maximum((n * n).sum(1), 1e-20)
	w = point - a
	u, v = (np.cross(w, f) * n).sum(1) / size, (np.cross(e, w) * n).sum(1) / size
	inside = (u >= 0) & (v >= 0) & (u + v <= 1) & (size > 1e-20)
	best = np.where(inside, np.abs((w * n).sum(1)) / np.sqrt(size), np.inf)
	for i in range(3):
		p, d = tris[:, i], tris[:, (i + 1) % 3] - tris[:, i]
		k = np.clip(((point - p) * d).sum(1) / np.maximum((d * d).sum(1), 1e-20), 0, 1)
		best = np.minimum(best, np.linalg.norm(point - p - d * k[:, None], axis=1))
	return best


def distance(point, tris):
	# From a point to the nearest of the triangles
	return float(distances(point, tris).min())


MIRRORED = 2   # mm between a part and its twin on the other side: the clean-up may move each skin 1


def strayed(points, tris):
	# From each point to the nearest of the triangles, and which that is
	middle = tris.mean(1)
	reach, out, which = np.linalg.norm(tris - middle[:, None], axis=2).max(1), np.empty(len(points)), np.empty(len(points), int)
	for i, point in enumerate(points):
		away = np.linalg.norm(middle - point, axis=1)
		near = np.flatnonzero(away - reach <= (away + reach).min())
		far = distances(point, tris[near])
		out[i], which[i] = far.min(), near[far.argmin()]
	return out, which


def closing(ours, theirs):
	# Which of these triangles lie against the others back to back, every corner and the middle, as the two sides of a break do: the clean-up may cut
	# each side into other faces, and move it 1 mm
	normal = lambda t: np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / np.maximum(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1), 1e-12)[:, None]
	slack, out = MIRRORED / 1000 + 1e-4, np.zeros(len(ours), bool)
	within = lambda a, b: np.flatnonzero(((a.max(1) > b.min((0, 1)) - slack) & (a.min(1) < b.max((0, 1)) + slack)).all(1))
	k, them = within(ours, theirs), theirs[within(theirs, ours)]
	if not len(k) or not len(them):
		return out
	off, to = strayed(ours[k].mean(1), them)
	k, to = k[off < slack], to[off < slack]
	k = k[(normal(ours[k]) * normal(them[to])).sum(1) < -0.9]
	if len(k):
		corners, at = np.unique(np.round(ours[k].reshape(-1, 3), 6), axis=0, return_inverse=True)
		out[k[(strayed(corners, them)[0][at.reshape(-1, 3)] < slack).all(1)]] = True
	return out


def twins(ours, theirs):
	# How far, at most, either of two mirrored parts has a corner off the other's skin, metres: some 900 of each one's looked at
	far = 0.0
	for a, b in ((ours, theirs), (theirs, ours)):
		corners = np.unique(np.round(a.reshape(-1, 3), 5), axis=0) * [1, 1, -1]
		far = max(far, strayed(corners[:: max(len(corners) // 900, 1)], b)[0].max())
	return far


def bunches(tris):
	# How many pieces these triangles make, by the corners they share, that have four or more over 100 mm long
	_, corner = np.unique(np.round(tris.reshape(-1, 3), 4), axis=0, return_inverse=True)
	corner, long = corner.reshape(-1, 3), np.linalg.norm(np.ptp(tris, axis=1), axis=1) > 0.1
	mark = np.arange(corner.max() + 1 if len(corner) else 0)
	while True:
		least = mark[corner].min(1)
		new = mark.copy()
		np.minimum.at(new, corner.reshape(-1), np.repeat(least, 3))
		if (new == mark).all():
			return int((np.unique(mark[corner[long, 0]], return_counts=True)[1] >= 4).sum())
		mark = new


def wick(tris):
	# Which triangles are a static wick's: its long thin faces, and its end's
	edges = np.roll(tris, -1, 1) - tris
	size = np.linalg.norm(edges, axis=2) * 1000
	most = np.take_along_axis(edges, size.argmax(1)[:, None, None], 1)[:, 0]
	long, slant = size.max(1), np.abs(most[:, 0]) * 1000
	return ((np.abs(long - 190) < 1) & (size.min(1) < 6) & (slant > 0.8 * long)) | (long < 3.2)


def aircraft(glb, points, rows, whole=None):
	model = Whole(glb)
	solid = Whole(whole) if whole else model   # with every face it was built with: what runs into what is measured where nobody sees
	document = json.loads(Path(points).read_text())
	joints, at = verify.joints(document), document["points"]
	rows.append(ledger())

	def row(name, expected, measured, tolerance):
		rows.append({"what": name, "expected": float(expected), "measured": float(measured), "tolerance": tolerance})

	def cited(*path):
		entry = FACTS
		for key in path:
			entry = entry[key]
		return entry["value"] * 1000   # the manufacturer's drawings are in metres

	def posed(**drives):
		return verify.pose(joints, {k.replace("_", "."): v for k, v in drives.items()})

	def carried(point, node, pose):
		# a point given at rest, where the pose takes it
		i = model.index[node]
		return (model.worlds(pose)[i] @ np.linalg.inv(model.rest[i]) @ np.append(point, 1))[:3]

	rest = model.parts()
	station = lambda t: 26600 - t[..., 0] * 1000
	port = lambda t: -t[..., 2] * 1000
	up = lambda t: t[..., 1] * 1000
	wicks = {n: wick(t) for n, t in rest.items()}
	row("static wicks", 2 * (13 + 4 + 1) + 8, sum(bunches(rest[n][w]) for n, w in wicks.items()), 0)
	bare = {n: t[~wicks[n]] for n, t in rest.items()}   # the aircraft's own sizes are cited without them
	whole = np.concatenate([t for n, t in bare.items() if not n.startswith("gear_")])
	# the airframe as it stands with everything shut: the fuselage with its tail, a wing with its surfaces, an engine with its reverser
	body = np.concatenate([bare[n] for n in TAIL])
	wings = {s: np.concatenate([bare[f"wing_{s}"], *(bare[f"{n}_{s}"] for n in SURFACES)]) for s in SIDES}
	motors = {s: np.concatenate([rest[f"engine_{s}"], rest[f"reverser_{s}"]]) for s in SIDES}

	# the manufacturer's own sizes
	row("overall length", cited("overall", "length"), station(body).max() - station(body).min(), 50)
	row("wing span", cited("overall", "span"), port(whole).max() - port(whole).min(), 50)
	ring = port(verify.cut(body, ((26600 - 14000) / 1000, 0, 0), (1, 0, 0)))
	row("fuselage's width at 14,000", cited("overall", "fuselage"), ring.max() - ring.min(), 20)
	tail = body[(station(body).min(1) > 50000) & (up(body).max(1) < 4500)]
	row("tailplane's span", cited("tailplane", "span"), port(tail).max() - port(tail).min(), 50)
	tip = tail[np.abs(port(tail)).max(1) > 9000]
	# (its trailing corner is where the photos and the CAD both have it, 58,190: acA330's 58.37 m stands 180 mm aft of both)
	row("tailplane tip's trailing edge", 58190, station(tip).max(), 50)
	for out, bowed in ((5000, 83), (8200, 51)):   # its section bows downward, as its top and bottom from ahead (dvids8500955) and its edges in 16 photos stand
		for side, m in (("left", 1), ("right", -1)):
			blade = verify.cut(np.concatenate([tail] + [rest[f"elevator_{s}"] for s in SIDES]), (0, 0, -m * out / 1000), (0, 0, 1)).reshape(-1, 3)
			s, z = station(blade), up(blade)
			row(f"{side} tailplane's edges over the middle of its section, {out} out", bowed, (z[s.argmin()] + z[s.argmax()]) / 2 - (z.max() + z.min()) / 2, 20)
	engines = [motors[s] for s in SIDES]
	row("engine inlet's station", 18018, min(station(e).min() for e in engines), 40)   # as five photos and the CAD have it; acA330 says 17.94 m
	middle = [(port(rest[f"fan_{s}"]).max() + port(rest[f"fan_{s}"]).min()) / 2 for s in SIDES]
	row("engines' spacing", cited("engine", "spacing"), middle[0] - middle[1], 50)
	cone = [station(e)[np.hypot(np.abs(port(e)) - 9370, up(e) + 2605) < 100].max() for e in engines]   # the plug's tip, on the engine's axis: its pylon ends further aft
	row("engine's length, inlet to plug", cited("engine", "length"), max(cone) - min(station(e).min() for e in engines), 80)
	front, sections = min(station(e).min() for e in engines), FACTS["engine"]["sections"]["value"]
	for name, along in (("a", 1536), ("b", 3069), ("c", 4430)):   # aft of the lip, on the drawing
		ring = verify.cut(engines[0], ((26600 - front - along) / 1000, 0, 0), (1, 0, 0)) * 1000
		row(f"cowl's width at section {name}", sections[name][2] * 1000, np.ptp(ring[..., 2]), 40)
		row(f"cowl's depth under its axis at section {name}", sections[name][1] * 1000, -2600 - ring[..., 1].min(), 40)
	# the inlet and the fan in it, as the photos have them, about the core's axis
	for side in SIDES:
		out = np.stack([np.abs(port(rest[f"fan_{side}"])) - 9370, up(rest[f"fan_{side}"]) + 2605], -1)
		along, reach_ = station(rest[f"fan_{side}"]), np.linalg.norm(out, axis=-1)
		row(f"{side} fan's middle over the core's axis", 0, (out[..., 1].max() + out[..., 1].min()) / 2, 10)
		row(f"{side} fan's blades: their tips' leading edges", 19900, along[reach_ > 1205].min(), 40)
		row(f"{side} fan's radius", 1219.2, reach_.max(), 10)
		row(f"{side} spinner's tip", 19380, along.min(), 40)
		for at_, wide in ((18310, 1137), (19495, 1214), (19770, 1228)):
			ring = verify.cut(rest[f"engine_{side}"], ((26600 - at_) / 1000, 0, 0), (1, 0, 0)).reshape(-1, 3) * 1000
			across = np.abs(np.abs(ring[:, 2]) - 9370)
			row(f"{side} inlet's half width at {at_}", wide, across[np.hypot(across, ring[:, 1] + 2620) < 1260].max(), 25)
	# the pylon's bare nose over the cowl: where it starts, and its crest where three side views have it
	hump = engines[0][(np.abs(port(engines[0]).mean(1) - 9390) < 60)]
	for at_, high in ((20000, -1018), (20500, -924), (21600, -837), (23100, -735)):
		line = verify.cut(hump, ((26600 - at_) / 1000, 0, 0), (1, 0, 0)) * 1000
		row(f"pylon's crest at {at_}", high, line[..., 1].max(), 40)
	# the tail, where the photos have it: the fin's top, the crown's end and the fairing over the fin's root
	def ring_at(s):
		return verify.cut(body, ((26600 - s) / 1000, 0, 0), (1, 0, 0)) * 1000

	def breadth(s, z):
		# half the outline's breadth at a station and height
		line = ring_at(s)
		a, b = line[:, 0], line[:, 1]
		over = (a[:, 1] - z) * (b[:, 1] - z) < 0
		k = ((z - a[over, 1]) / (b[over, 1] - a[over, 1]))[:, None]
		return np.abs((a[over] + (b[over] - a[over]) * k)[:, 2]).max()

	row("fin's top", 11540, up(body).max(), 40)
	def spine(s):
		# the heights the fuselage reaches at a station: the fin leans back over it, and the tailplane's tips stand either side
		line = ring_at(s)
		return line[..., 1][(line[..., 1] < 4000) & (np.abs(line[..., 2]) < 1500)]

	for at_, high, low_ in ((56800, 2497, None), (57300, 2400, 1692)):
		line = spine(at_)
		row(f"tail's crown at {at_}", high, line.max(), 40)
		if low_:
			row(f"tail's belly at {at_}", low_, line[line > 1500].min(), 40)
	row("air outlet's peak at 56,400", 2755, spine(56400).max(), 40)
	for what, s, z, half in (("fin's nose", 46900, 2830, 200), ("fin's fairing, near its foot", 49000, 2830, 555), ("fin's fairing, near its foot", 50500, 2830, 618), ("fin's fairing, under its top", 50500, 3050, 528), ("fin, clear of its fairing's end", 52700, 3050, 332)):
		row(f"{what}: half its breadth at {s}, {z} up", half, breadth(s, z), 30)
	row("winglet's trailing edge", cited("wing", "winglet"), max(station(t[np.abs(port(t)).max(1) > 29500]).max() for t in wings.values()), 60)

	# the wing's edges in plan, its nose as two photos from below and behind see it (the lowest line falling 0.245
	# aft that it touches, read where the CAD's leading edge stands), its trailing edge as the photos triangulate it,
	# and its underside where the CAD's side view draws the flap track fairings' joints with it
	# (references/research/wing-2026-12-24)
	for side, m in (("left", 1), ("right", -1)):
		wing = wings[side]
		for y, s, z in ((5200, 30543, -1201), (8600, 30883, -520), (11500, 31911, -170), (14800, 33017, 120), (17000, 33824, 274), (23500, 36174, 861)):
			ring = verify.cut(wing, (0, 0, -m * y / 1000), (0, 0, 1)).reshape(-1, 3) * 1000
			last = ring[np.argmin(ring[:, 0])]
			row(f"{side} trailing edge at {y}, its station", s, 26600 - last[0], 60)
			row(f"{side} trailing edge at {y}, its height", z, last[1], 40)
		for y, s, z in ((5500, 21282, -865), (8300, 23021, -483), (11800, 25204, -198), (15000, 27202, 62)):
			ring = verify.cut(wing, (0, 0, -m * y / 1000), (0, 0, 1)).reshape(-1, 3) * 1000
			row(f"{side} wing's nose from below at {y}", z, (ring[:, 1] + 0.245 * (26600 - ring[:, 0] - s)).min(), 100)
			row(f"{side} leading edge at {y}, its station", s, 26600 - ring[:, 0].max(), 60)
		for y, s, z in ((7690, 28470, -1026), (11110, 29454, -564), (14440, 29956, -259), (17880, 31669, 164), (17880, 32863, 318)):
			ring = verify.cut(wing, ((26600 - s) / 1000, 0, 0), (1, 0, 0)) * 1000
			out, high_ = m * -ring[..., 2] - y, ring[..., 1]
			over = out[:, 0] * out[:, 1] < 0
			under = high_[over, 0] - out[over, 0] * (high_[over, 1] - high_[over, 0]) / (out[over, 1] - out[over, 0])
			row(f"{side} wing's underside at {y}, station {s}", z, under.min() if len(under) else 0, 40)

	# the fairings over the ailerons' actuators: how far each hangs under the wing beside it, just ahead of the
	# hinge, and its width there
	for side, m in (("left", 1), ("right", -1)):
		for y, s, deep in ((20920, 34050, 35), (24120, 35547, 50), (24530, 35740, 50)):
			ring = verify.cut(wings[side], ((26600 - s) / 1000, 0, 0), (1, 0, 0)) * 1000
			out, high_ = m * -ring[..., 2] - y, ring[..., 1]

			def lowest(at):
				over = (out[:, 0] - at) * (out[:, 1] - at) < 0
				return (high_[over, 0] + (at - out[over, 0]) * (high_[over, 1] - high_[over, 0]) / (out[over, 1] - out[over, 0])).min()

			row(f"{side} aileron fairing at {y} hangs", deep, (lowest(-150.3) + lowest(150.3)) / 2 - lowest(0.3), 20)

	face = body[(np.abs(station(body) - 55640) < 1).all(1) & (np.abs(port(body)) < 60).all(1) & (np.abs(up(body) - 2634) < 60).all(1)]
	turn = np.cross(face[:, 1] - face[:, 0], face[:, 2] - face[:, 0])[:, 0] / 2 * -1e4
	row("the fin fairing's end, closed facing aft, square centimetres", 51, turn[turn > 0].sum(), 5)   # too narrow for the search above to see past
	for side in ("left", "right"):   # from below, where nothing but its own skin closes a pod
		whole_ = np.concatenate([rest[n] for n in rest if n.startswith(f"pod_{side}")])
		row(f"{side} pod's inside seen through its skin", 0, insides(whole_, 0.012, 0.03, [(b, h) for h in (-60, -25) for b in range(0, 360, 45)]), 0)
		row(f"{side} pod's skin and its tunnel's wall apart, along their edges", 0, loose(rest[f"pod_{side}"], lambda p: (p[:, 0] < -6.3) & (p[:, 0] > -7.9) & (p[:, 1] < -0.7)), 0)

	for side, m in (("left", 1), ("right", -1)):   # its wall and the skin all but coincide at the mouth's after end
		lip_ = rest[f"pod_{side}"]
		lip_ = lip_[(lip_[..., 0].min(1) < -6.45) & (lip_[..., 0].max(1) > -6.8) & (lip_[..., 1].min(1) < -1.0)]
		row(f"{side} pod's tunnel wall below its skin, at the mouth's lip", 0, 1000 * dipped(lip_, [((26600 - s) / 1000, -m * y / 1000) for s in np.arange(33100, 33212, 1.7) for y in np.arange(19540, 19780, 6.3)]), 0.5)

	for side in ("left", "right"):   # from astern, up the passage between the core's nozzle and its plug
		aft = motors[side]
		aft = aft[aft[..., 0].max(1) < 6.6]
		middle = -9.43 if side == "left" else 9.43
		by = np.concatenate([t for n, t in rest.items() if len(t) and not n.startswith(("engine", "reverser"))])
		by = by[(by[..., 2].min(1) < middle + 4) & (by[..., 2].max(1) > middle - 4) & (by[..., 0].max(1) > -9)]   # the wing's faces are long
		row(f"{side} engine's inside seen up its nozzles", 0, insides(np.concatenate([aft, by]), 0.03, 0.03, [(b, h) for h in (-25, -10, 0, 10) for b in (157, 180, 202)], np.arange(len(aft) + len(by)) < len(aft)), 0)

	for pose, how in ((None, ""), (posed(boom_pitch=0.75, boom_roll=0.2, boom_extend=4), ", the boom lowered")):   # through any gap over 2 mm, from any side
		parts = {n: t for n, t in model.parts(pose).items() if len(t)}
		owner = np.repeat(np.arange(len(parts)), [len(t) for t in parts.values()])
		for name, count in zip(parts, gaps(np.concatenate(list(parts.values())), owner)):
			row(f"{name}: gaps into its inside{how}", 0, count, 0)

	# the pods and the flap tracks' fairings, as the photos have them (references/research/pods-2026-12-24)
	for side, m in (("left", 1), ("right", -1)):
		hung, spin = bare[f"pod_{side}"], rest[f"pod_{side}_turbine"]
		tip_ = spin[station(spin).min(1) < 28650]
		row(f"{side} pod's nose, its station", 28577, station(spin).min(), 30)
		row(f"{side} pod's nose, its height", -722, (up(tip_).max() + up(tip_).min()) / 2, 30)
		row(f"{side} pod's skin, where it begins behind the turbine's hub", 28716, station(hung).min(), 15)
		deep = []   # its pylon runs on up into the wing: how far, over its front, whose slit an eye ahead would see
		for at_ in np.arange(30480, 30561, 16):
			top = verify.cut(hung, ((26600 - at_) / 1000, 0, 0), (1, 0, 0)).reshape(-1, 3) * 1000
			top = top[(top[:, 1] > 300) & (top[:, 1] < 480)]
			lid = verify.cut(wings[side], ((26600 - at_) / 1000, 0, 0), (1, 0, 0)) * 1000
			if not len(top):
				deep.append(math.nan)
				continue
			peak = top[top[:, 1].argmax()]
			over = (lid[:, 0, 2] - peak[2]) * (lid[:, 1, 2] - peak[2]) < 0
			k = (peak[2] - lid[over, 0, 2]) / (lid[over, 1, 2] - lid[over, 0, 2])
			deep.append(peak[1] - (lid[over, 0, 1] + (lid[over, 1, 1] - lid[over, 0, 1]) * k).min() if len(k) else math.nan)
		row(f"{side} pod's pylon, how far its front runs up into the wing", 55, min(deep), 30)
		dome = hung[(station(hung).min(1) > 34740) & (up(hung).max(1) < -200)]
		row(f"{side} pod's dome, its station", 34784, station(dome).max(), 40)
		row(f"{side} pod's dome, the height of its middle", -508, (up(dome).max() + up(dome).min()) / 2, 30)
		for at_, low, high in ((33720, -668, -450), (33960, -607, -463)):   # the signal recess in the flank facing the fuselage: what stands well inside the skin there
			ring = verify.cut(hung, ((26600 - at_) / 1000, 0, 0), (1, 0, 0)) * 1000
			across, high_ = 19550 - m * -ring[..., 2], ring[..., 1]
			levels, reach = np.arange(-775.0, -370, 3), []
			for level in levels:   # how far the flank stands out at each height, then the circle the skin above and below makes
				over = (high_[:, 0] - level) * (high_[:, 1] - level) < 0
				k = (level - high_[over, 0]) / (high_[over, 1] - high_[over, 0])
				reach.append((across[over, 0] + (across[over, 1] - across[over, 0]) * k).max() if len(k) else math.nan)
			reach = np.array(reach)
			if np.isnan(reach).any():   # the pod is not where the recess should be
				row(f"{side} pod's signal recess at {at_}, its lower edge", low, math.nan, 30)
				continue
			clear = (levels < -700) | (levels > -425)
			x, y, c = np.linalg.lstsq(np.stack([2 * reach[clear], 2 * levels[clear], np.ones(clear.sum())], -1), reach[clear] ** 2 + levels[clear] ** 2, rcond=None)[0]
			skin = x + np.sqrt(np.maximum(c + x * x + y * y - (levels - y) ** 2, 0))
			sunk = levels[reach < skin - 6]
			row(f"{side} pod's signal recess at {at_}, its lower edge", low, sunk.min() if len(sunk) else 0, 30)
			row(f"{side} pod's signal recess at {at_}, its upper edge", high, sunk.max() if len(sunk) else 0, 30)
		fairing = hung[station(hung).max(1) > 35080]
		row(f"{side} pod fairing's end", 35129, station(fairing).max() if len(fairing) else math.nan, 40)
		row(f"{side} pod fairing's end, its height", 200, (up(fairing).max() + up(fairing).min()) / 2 if len(fairing) else math.nan, 50)
		for number, y, s, middle, tall in ((1, 7460, 32121, -1127, 274), (2, 10880, 33002, -591, 206), (3, 14210, 34127, -321, 280), (4, 17650, 35109, -124, 334)):
			wing = wings[side]
			near = wing[(np.abs(m * port(wing) - y) < 320).all(1)]
			face = near[(station(near) > s - 40).all(1) & (station(near) < s + 60).all(1) & (np.abs(up(near) - middle) < 330).all(1) & (np.abs(m * port(near) - y) > -1).all(1)]
			face = face[np.ptp(station(face), axis=1) < 1]   # its blunt end
			row(f"{side} flap track {number}'s end", s, station(face).mean() if len(face) else 0, 30)
			row(f"{side} flap track {number}'s end, its middle's height", middle, (up(face).max() + up(face).min()) / 2 if len(face) else 0, 30)
			row(f"{side} flap track {number}'s end, how tall", tall, np.ptp(up(face)) if len(face) else 0, 40)
			row(f"{side} flap track {number}'s end, how wide", 45, np.ptp(port(face)) if len(face) else 0, 25)
		wing = wings[side]
		ring = verify.cut(wing, ((26600 - 34565) / 1000, 0, 0), (1, 0, 0)).reshape(-1, 3) * 1000
		ring = ring[np.abs(m * -ring[:, 2] - 17650) < 320]
		row(f"{side} flap track 4's top at 34565, inner side", 172, ring[m * -ring[:, 2] < 17650, 1].max(), 30)
		row(f"{side} flap track 4's keel at 34565", -347, ring[:, 1].min(), 30)
		behind = wing[(station(wing).min(1) > 34160) & (np.abs(m * port(wing) - 14210) < 200).all(1)]
		row(f"{side} pipe behind flap track 3, its end", 34427, station(behind).max() if len(behind) else 0, 30)
		row(f"{side} pipe behind flap track 3, its height", -436, up(behind).mean() if len(behind) else 0, 30)

	# the whole shape
	pieces = model.pieces()
	wrong, closed = zip(*(inverted(t) for t in pieces.values()))
	row("closed islands facing inward", 0, sum(wrong), 0)
	row("closed islands found", 1, min(sum(closed), 1), 0)
	pairs = [(name.format("*"), "its pair mirrored", *(rest[name.format(s) if "{}" in name else f"{name}_{s}"] for s in SIDES)) for name in ("wing", "engine", "pod", "boom_rudder", *SURFACES, "elevator", "apron", "reverser", *(f"gear_{{}}{n}" for names in LEGS.values() for n in names if not n.endswith(("_stow", "_shrink"))))]   # those two carry others and have no shape
	pairs += [(name, "broken off alike on either side", *(pieces[f"{name}_{s}"] for s in SIDES)) for name in (*HALVES.values(), "tailplane", "engine_mount")]
	for (name, what, *_), far in zip(pairs, split(lambda pair: twins(*pair[2:]), pairs)):
		row(f"{name}: {what}", 0, far * 1000, 10 if name.endswith("_door") else 6 if "door" in name else MIRRORED)   # the doors are cut from the skin, which is not quite the same on both sides

	# the rig
	row("nodes resting turned", 0, len(model.rotated()), 0)
	row("joints", 0, len(set(DRIVES) ^ set(joints)), 0)
	drive = lambda j: j["drive"] if "drive" in j else next(iter(j["morphs"].values()))["drive"]
	row("joints' drives", 0, sum(DRIVES.get(n) != drive(j) for n, j in joints.items()), 0)
	row("joints without a node", 0, len(set(joints) - set(model.index)), 0)
	draft = bool({m for mesh in model.meshes for _, m in mesh} & {"skin", "boom"})
	if not draft:
		row("materials", 0, len({m for mesh in model.meshes for _, m in mesh} ^ MATERIALS), 0)
		shone(glb, row)
	far = {n: distance(np.array(lamp["position"]), pieces[lamp["node"]]) * 1000 for n, lamp in at["lights"].items()}
	row("lights off what carries them", 0, max(far.values()), 40)

	# the wing's bend, and what rides it
	foot = np.abs(np.abs(port(rest["wing_left"])) - 29000) < 120
	lifted = model.parts(posed(load=1.0))
	row("winglet foot's rise at 1 g", FACTS["layout"]["flex"]["rise"]["value"], np.median((up(lifted["wing_left"]) - up(rest["wing_left"]))[foot]), FACTS["layout"]["flex"]["rise"]["slack"])
	top = up(rest["wing_left"]) > 2700
	row("winglet tip's lean forward at 1 g", 125, np.median((station(rest["wing_left"]) - station(lifted["wing_left"]))[top]), 20)   # half of it the twist's
	for load, slack in ((1.0, 30), (2.5, 120)):
		moved = model.parts(posed(load=load))
		for name in ("engine", "pod"):
			wing, hung = rest["wing_left"], rest[f"{name}_left"].reshape(-1, 3)
			gap, index = verify.nearest(hung[::7], wing.mean(1))
			seat = np.argsort(gap)[:60]
			before = hung[::7][seat] - wing.mean(1)[index[seat]]
			after = moved[f"{name}_left"].reshape(-1, 3)[::7][seat] - moved["wing_left"].mean(1)[index[seat]]
			row(f"{name} parted from the wing at {load} g", 0, np.linalg.norm(after - before, axis=1).max() * 1000, slack)

	stance(row, model, posed, at["gear"], station, port, up)
	travel(row, model, solid, joints, posed, at, station, port, up)
	broken(row, model, joints, at, station, port, up)

	# the boom's travel, each joint the documented way
	boom = at["boom"]
	pivot, ball, nozzle = (np.array(boom[k]) for k in ("pivot", "ball", "nozzle"))
	row("boom: its pivot is its joints' origin", 0, max(np.linalg.norm(model.rest[model.index[n]][:3, 3] - pivot) for n in ("boom_roll", "boom_pitch")) * 1000, 0.5)
	row("boom: the ball is the nozzle's origin", 0, np.linalg.norm(model.rest[model.index["boom_nozzle"]][:3, 3] - ball) * 1000, 0.5)
	below = lambda p: math.atan2(pivot[1] - p[1], pivot[0] - p[0])
	tip = lambda **drives: carried(nozzle, "boom_nozzle", posed(**drives))
	row("boom.pitch lowers it (rad)", 0.5, below(tip(boom_pitch=0.5)) - below(nozzle), 1e-4)
	swung = tip(boom_pitch=0.7, boom_roll=0.3) - pivot
	row("boom.roll swings it to starboard (rad)", 0.3, math.atan2(swung[2], -swung[1]), 1e-4)
	row("boom.extend runs it out", 6400, (tip(boom_extend=6.4) - nozzle) @ np.array(boom["direction"]) * 1000, 1)
	reach = np.linalg.norm(nozzle - ball)
	side, down = (carried(nozzle, "boom_nozzle", verify.pose(joints, {f"boom.nozzle.{k}": 0.2})) - nozzle for k in ("yaw", "pitch"))
	row("boom.nozzle.yaw turns it to starboard (rad)", 0.2, math.asin(side[2] / reach), 0.002)
	row("boom.nozzle.pitch turns it down (rad)", 0.2, math.acos(np.clip((nozzle + down - ball) @ (nozzle - ball) / reach**2, -1, 1)) * (1 if down[1] < 0 else -1), 0.002)
	for s in SIDES:
		blade = rest[f"boom_rudder_{s}"].reshape(-1, 3)
		aft = blade[:, 0] < np.quantile(blade[:, 0], 0.05)
		turned = model.parts(verify.pose(joints, {f"boom.rudder.{s}": 0.2}))[f"boom_rudder_{s}"].reshape(-1, 3)
		row(f"boom.rudder.{s} turns its trailing edge down", 1, (turned[aft, 1] < blade[aft, 1]).all(), 0)
	limits = boom["limits"]
	row("limits are the joints' own", 0, sum([joints[n]["keys"][0][0], joints[n]["keys"][-1][0]] != [float(v) for v in limits[k]] for n, k in (("boom_pitch", "pitch"), ("boom_roll", "roll"), ("boom_tube", "extend"), ("boom_nozzle", "nozzle"), ("boom_rudder_left", "rudder"), ("boom_rudder_right", "rudder"))), 0)
	lowered = np.array(boom["direction"])   # NATO's standard has every boom work as far as 40 degrees down and 15 rolled (atp33345, annex F)
	lowered = carried(pivot + lowered, "boom_pitch", posed(boom_pitch=limits["pitch"][1])) - pivot
	row("boom's lowest, past 40 degrees below level", 1, math.degrees(math.asin(-lowered[1])) > 40, 0)
	row("boom's roll, past 15 degrees", 1, math.degrees(min(-limits["roll"][0], limits["roll"][1])) > 15, 0)
	cable = boom["cable"]
	anchor, fitting = np.array(cable["anchor"]), np.array(cable["fitting"])
	row("cable's anchor on the belly", 0, distance(anchor, body) * 1000, 15)
	row("cable's fitting on the mast", 0, distance(fitting, rest["boom_pitch"]) * 1000, 15)
	most = max(np.linalg.norm(carried(fitting, "boom_pitch", posed(boom_pitch=p)) - anchor) for p in np.linspace(*limits["pitch"], 9))
	row("cable short of the boom's lowest", 0, max(most - cable["length"], 0) * 1000, 0)

	# what it passes on its way
	stern = body[station(body).max(1) > 42500]
	pockets = json.loads((HERE / "markings.json").read_text())["aft"]["value"]
	holes = [*pockets["pockets"], [pockets["cable"][0] - 90, pockets["cable"][0] + 90, 60]]

	def struck(parts, against=stern):
		return np.concatenate([crossings(parts[n], against) for n in BOOM if n in parts])

	for pitch in (0.0, 0.05, 0.1, 0.2, 0.3):
		p = struck(model.parts(posed(boom_pitch=pitch)))
		free = np.ones(len(p), bool)
		for s0, s1, half in holes:   # what its back carries closes into the belly there
			free &= ~((station(p) > s0 - 40) & (station(p) < s1 + 40) & (np.abs(port(p)) < half + 40))
		row(f"boom through the belly, lowered {pitch}", 0, free.sum(), 0)
	for pitch in (0.35, 0.6, limits["pitch"][1]):
		for roll in (limits["roll"][0], 0.2, limits["roll"][1]):
			row(f"boom through its housing, lowered {pitch}, rolled {roll}", 0, len(struck(model.parts(posed(boom_pitch=pitch, boom_roll=roll)))), 0)
	depth = -boomed.SPEC["mouth"]["depth"] - boomed.HEART[0]   # from the pivot along the boom
	for out in (0.0, 3.2, 6.4):
		slid = model.parts(posed(boom_extend=out))
		p = crossings(slid["boom_tube"], slid["boom_pitch"])
		wall = (np.array(boom["pivot"]) - p) @ -np.array(boom["direction"]) * 1000 - depth   # it slides through the wall that closes the mouth's back
		row(f"tube through the mast, {out} m out", 0, (np.abs(wall) > 60).sum(), 0)
	mast = rest["boom_pitch"]
	along = np.array(boom["direction"])
	held = (mast.reshape(-1, 3) @ along).max() - (model.parts(posed(boom_extend=6.4))["boom_tube"].reshape(-1, 3) @ along).min()
	row("tube still in the mast, all out", 1, held > 0.5, 0)
	label = islands(rest["boom_rudder_left"])
	blade = label == max(range(label.max() + 1), key=lambda k: verify.area(rest["boom_rudder_left"][label == k]))
	for angle in limits["rudder"]:
		turned = model.parts(verify.pose(joints, {"boom.rudder.left": angle}))["boom_rudder_left"]
		row(f"ruddevator's blade through the mast at {angle}", 0, len(crossings(turned[blade], mast)), 0)


def stance(row, model, posed, gear, station, port, up):
	# The aircraft parked: its wheels where the manufacturer has them, all of
	# them on one level ground, and what stands how high over it
	cited = lambda *path: next(FACTS[a][b][c]["value"] if c else FACTS[a][b]["value"] for a, b, c in [(*path, None)[:3]]) * 1000
	still = {"gear_main": 1, "gear_nose": 1, "gear_doors": 1, "oleo_left": gear["left"]["static"], "oleo_right": gear["right"]["static"], "oleo_nose": gear["nose"]["static"]}
	parked, wheels, spots = model.parts(posed(**still)), {}, []
	for name in ("gear_left_wheels_fore", "gear_left_wheels_aft", "gear_right_wheels_fore", "gear_right_wheels_aft", "gear_nose_wheels"):
		t = parked[name]
		s, y, z = ((f(t).max() + f(t).min()) / 2 for f in (station, port, up))
		wheels[name] = s, y, z
		leg = gear["nose" if "nose" in name else "left"]
		size = FACTS["gear"]["nose" if "nose" in name else "main"]["tyre"]["value"]   # the maker's: its diameter, width and rim
		row(f"{name}: tyres' radius", int(size.split("x")[0]) / 2, np.ptp(station(t)) / 2, 6)
		spots.append((s, y, z - leg["loaded"] * 1000))
	main = {s: np.mean([wheels[f"gear_{s}_wheels_{end}"] for end in ("fore", "aft")], 0) for s in SIDES}
	middle = (main["left"][0] + main["right"][0]) / 2
	row("wheelbase", cited("gear", "main", "station") - cited("gear", "nose", "station"), middle - wheels["gear_nose_wheels"][0], 60)
	row("nose wheels' station", cited("gear", "nose", "station"), wheels["gear_nose_wheels"][0], 40)
	row("main legs' track", cited("gear", "main", "track"), main["left"][1] - main["right"][1], 40)
	row("a bogie's axles apart", 1981, np.hypot(*(np.array(wheels["gear_left_wheels_aft"]) - wheels["gear_left_wheels_fore"])[[0, 2]]), 5)
	for name, twin in (("gear_left_wheels_fore", 1397), ("gear_nose_wheels", 710)):   # between the middles of a pair's tyres
		y = port(parked[name]).mean(1)
		mid = (y.max() + y.min()) / 2
		a, b = (port(parked[name])[k] for k in (y > mid, y < mid))
		row(f"{name}: the pair's spacing", twin, (a.max() + a.min()) / 2 - (b.max() + b.min()) / 2, 15)
		s, _, z = wheels[name]
		face = port(parked[name])[np.hypot(station(parked[name]) - s, up(parked[name]) - z).max(1) < 90]
		row(f"{name}: how far a hub cap's face stands out", FACTS["layout"]["gear"]["nose" if "nose" in name else "main"]["wheels"]["value"]["cap"], face.max() - (a.max() + a.min()) / 2, 5)
	spots = np.array(spots)   # the ground through the feet of every tyre, each as far under its axle as it flattens to
	lean = np.linalg.lstsq(np.stack([np.ones(5), spots[:, 0] - 28850], -1), spots[:, 2], rcond=None)[0]
	ground = lambda s: lean[0] + lean[1] * (np.asarray(s) - 28850)
	row("tyres off one level ground", 0, np.abs(spots[:, 2] - ground(spots[:, 0])).max(), 15)
	# the same ground by the manual alone, empty for maintenance and at its greatest weight: a point's height standing, less what it is over the datum with the aircraft jacked level
	level = FACTS["clearances"]["level"]["value"]
	s, jacked, *standing = np.array(list(level["points"].values())).T
	theirs = [np.polyfit(s, (jacked - level["datum"] - h) * 1000, 1) for h in standing]
	row("the manual's heights off one ground, rms", 0, max(np.sqrt(np.mean(((jacked - level["datum"] - h) * 1000 - np.polyval(line, s)) ** 2)) for line, h in zip(theirs, standing)), 130)
	for name, s in (("nose", wheels["gear_nose_wheels"][0]), ("main", middle)):   # a tanker at work stands between the two
		span = [np.polyval(line, s) for line in theirs]
		row(f"parked: the ground under the {name} wheels, by the manual's heights", (max(span) + min(span)) / 2, ground(s), (max(span) - min(span)) / 2 + 30)
	row("nose down, parked (degrees)", 1.03, -math.degrees(math.atan(lean[1])), 0.15)   # from the photos; the manual's three: 1.19, 1.14, 0.67
	low = np.concatenate([parked["engine_left"], parked["reverser_left"]])
	row("parked: the nacelle over the ground", cited("clearances", "nacelle"), (up(low) - ground(station(low))).min(), 120)

	# the surfaces out, against the heights the manual gives over the ground (F_AC_020300) at its maintenance weight, on its ground then.
	# Its wing hangs lower than ours all along by about as much: the flaps and their tracks give how much, and each part is held to that
	out = model.parts(posed(**still, slat=0.4014, flap=0.5585, aileron_left=0.2094))
	over = lambda t: up(t) - np.polyval(theirs[0], station(t))
	slab = lambda t, y: verify.cut(t, (0, 0, -y / 1000), (0, 0, 1))
	reach = lambda t, end: getattr(over(t), end)() if len(t) else np.nan   # a part that is not where it is cut fails its row
	flaps = [("the inner flap's inner end", slab(out["flap_inner_left"], 3407), 2710), ("the inner flap's outer end", slab(out["flap_inner_left"], 9060), 4000), ("the outer flap's inner end", slab(out["flap_outer_left"], 9300), 4000), ("the outer flap's outer end", slab(out["flap_outer_left"], 19300), 5210)]
	flaps += [(f"track {k}'s fairing", out[f"flap_track_{k}_left"], h) for k, h in ((1, 2950), (2, 3480), (3, 3730), (4, 4080))]
	higher = np.mean([reach(t, "min") - h for _, t, h in flaps])
	row("flaps out: how much higher they stand than the manual's, all together", 0, higher, 130)
	for what, t, h in flaps:
		row(f"flaps out: {what} over the ground", h, reach(t, "min") - higher, 120)
	up_ = model.parts(posed(**still, spoiler_left=RAISED))
	for y, h, name in ((5440, 4760, "inner"), (7830, 5310, "inner"), (9450, 5720, "outer"), (13250, 6120, "outer"), (19250, 6600, "outer")):
		row(f"spoilers up: at {y} over the ground", h, reach(slab(up_[f"spoiler_{name}_left"], y), "max") - higher, 100)


def travel(row, model, solid, joints, posed, at, station, port, up):
	# What moves: each the documented way, as far as it should, and through nothing on its way
	rest = model.parts()
	middle = lambda t, f: (f(t).max() + f(t).min()) / 2
	tip = lambda parts, name, k=60: parts[name][station(rest[name]).max(1) > station(rest[name]).max() - k]   # its trailing edge
	for drive, name, way, what in ((("flap", 0.5585), "flap_inner_left", -1, "flap lowers"), (("aileron_left", 0.3), "aileron_outer_left", -1, "aileron.left, positive, lowers"), (("aileron_right", 0.3), "aileron_outer_right", -1, "aileron.right, positive, lowers"), (("spoiler_left", 0.9), "spoiler_outer_left", 1, "spoiler.left raises"), (("elevator", 0.2), "elevator_left", -1, "elevator, positive, lowers"), (("trim", -0.2), "elevator_left", 1, "trim, negative, raises the elevators,")):
		moved = model.parts(posed(**{drive[0]: drive[1]}))
		row(f"{what} its trailing edge", way, np.sign((up(tip(moved, name)) - up(tip(rest, name))).mean()), 0)
	moved = model.parts(posed(rudder=0.3))
	row("rudder, positive, turns its trailing edge to port", 1, np.sign((port(tip(moved, "rudder", 200)) - port(tip(rest, "rudder", 200))).mean()), 0)
	moved = model.parts(posed(slat=0.4014))
	row("slats go forward, out (mm)", 410, np.median(station(rest["slat_inner_left"]) - station(moved["slat_inner_left"])), 60)
	moved = model.parts(posed(reverser_left=1))
	row("a reverser's sleeve slides aft (mm)", 590, np.median(station(moved["reverser_left"]) - station(rest["reverser_left"])), 1)
	row("the other engine's stays", 0, np.abs(moved["reverser_right"] - rest["reverser_right"]).max(), 1e-5)
	moved = model.parts(posed(gear_main=1, gear_nose=1, gear_doors=1))
	for name, stands in (("gear_left_bogie", "left"), ("gear_nose_wheels", "nose")):
		node = model.index[name]
		pose = posed(gear_main=1, gear_nose=1, gear_doors=1)
		row(f"{name}: hangs where the points file has its axle (mm)", 0, np.linalg.norm(model.worlds(pose)[node][:3, 3] - at["gear"][stands]["axle"]) * 1000, 3)

	# through what each passes, and how deep: a slat's end, a flap's nose and the
	# like run against or just inside their neighbours out of sight, which is what each limit allows
	def runs(what, limit, movers, against, poses):
		def deep(asked):
			drives, name = asked
			parts = solid.parts(verify.pose(joints, drives))
			points = spread(parts[name])
			return max(buried(points, parts[other])[0] * 1000 for other in against)
		row(f"{what}, how deep (mm)", 0, max(split(deep, [(drives, name) for drives in poses for name in movers])), limit)

	# what hangs on the wing goes with it as its load bends it: how far each corner that rests by the wing's skin comes to stand from the corner of it nearest there
	wing, by = np.unique(np.round(rest["wing_left"].reshape(-1, 3), 5), axis=0, return_index=True)
	bent = [model.parts(posed(load=v)) for v in (-0.5, 1.0, 1.5)]
	for name in ("slat_inner_left", "slat_outer_left", "flap_inner_left", "flap_outer_left", "aileron_inner_left", "aileron_outer_left", "spoiler_inner_left", "spoiler_outer_left", *(f"flap_track_{k}_left" for k in range(1, 5))):
		corners = np.unique(np.round(rest[name].reshape(-1, 3), 5), axis=0, return_index=True)[1]
		off, to = verify.nearest(rest[name].reshape(-1, 3)[corners], wing)
		near = off < 0.08
		apart = [np.linalg.norm(p[name].reshape(-1, 3)[corners[near]] - p["wing_left"].reshape(-1, 3)[by[to[near]]], axis=1) - off[near] for p in bent]
		row(f"{name} stays on the wing as its load bends it (mm)", 0, np.abs(apart).max() * 1000 if near.sum() > 10 else np.nan, 35)

	line = lambda a, b, n: [a + (b - a) * k / (n - 1) for k in range(n)]
	runs("inner slat through the wing", 70, ["slat_inner_left"], ["wing_left"], [{"slat": v} for v in (0.0, 0.05, 0.1, 0.2, 0.3, 0.4014)])
	runs("outer slats through the wing", 25, ["slat_outer_left"], ["wing_left"], [{"slat": v} for v in (0.0, 0.05, 0.1, 0.2, 0.3, 0.4014)])
	runs("outer flap through the wing", 10, ["flap_outer_left"], ["wing_left"], [{"slat": 0.4014, "flap": v, "aileron.left": 0.375 * v} for v in line(0, 0.5585, 5)])
	runs("outer flap through the pylon", 10, ["flap_outer_left"], ["engine_left"], [{"slat": 0.4014, "flap": v} for v in (0, 0.04, 0.08, 0.16)])
	runs("spoilers through the wing's skin", 60, ["spoiler_inner_left", "spoiler_outer_left"], ["wing_left"], [{"spoiler.left": v} for v in line(0, RAISED, 4)])
	runs("ailerons through the wing", 16, ["aileron_inner_left", "aileron_outer_left"], ["wing_left", "flap_outer_left"], [{"flap": f, "aileron.left": v} for f in (0, 0.5585) for v in line(-0.436, 0.436, 5)])
	runs("elevator through the tail", 12, ["elevator_left"], ["body", "tailplane"], [{"trim": a, "elevator": v} for a in (-0.2, 0, 0.035) for v in line(-0.524, 0.349, 4)])
	runs("rudder through the fairing under it, turned a little", 25, ["rudder"], ["body"], [{"rudder": v} for v in line(0, 0.175, 3)])
	runs("rudder through the fairing under it, turned far", 60, ["rudder"], ["body"], [{"rudder": v} for v in (0.35, 0.524)])   # its foot, where the fairing rises before it
	runs("slat, flap and aileron through the wing as its load bends it", 25, ["slat_inner_left", "flap_inner_left", "aileron_outer_left"], ["wing_left"], [{"load": v} for v in (-0.5, 1.0, 1.5)])


def broken(row, model, joints, at, station, port, up):
	# What comes away when it is shot apart: each piece all that lies past its
	# break and nothing else, with no hole left on it or on what it leaves, and no
	# break opening before then
	breaks, sheds = FACTS["layout"]["breaks"]["value"], at["sheds"]
	pieces = model.pieces()
	row("pieces that come away", 0, len(set(sheds) ^ {*SIDES, "fin", "boom", *(f"{n}_{s}" for n in ("tailplane", "engine") for s in SIDES)}), 0)
	along = lambda t: boomed.own(np.stack([station(t), port(t), up(t)], -1))[..., 0]
	# how far past its break each corner lies, in the parts that could reach there, and which those are
	past = {"fin": (lambda t: np.where(station(t) > 44000, up(t), 0) - breaks["fin"]["at"], ("body", "rudder"))}
	for s, m in (("left", 1), ("right", -1)):
		past[s] = lambda t, m=m: m * port(t) - breaks["wing"]["at"], [n for n in pieces if n.endswith("_" + s) or n.startswith(f"pod_{s}")]
		past[f"tailplane_{s}"] = lambda t, m=m: m * port(t) - breaks["tailplane"]["at"], ("tailplane", f"elevator_{s}", f"apron_{s}")
		past[f"engine_{s}"] = lambda t: breaks["pylon"]["at"][0] - station(t), (f"engine_mount_{s}", f"fan_{s}")   # ahead of where the mount begins, all of it is the engine's
	past["boom"] = lambda t: along(t) - breaks["boom"]["at"], BOOM
	stays = dict(pieces)
	for piece, (beyond, among) in past.items():
		if sheds.get(piece) not in model.index:
			row(f"{piece} shot away: its node", 1, 0, 0)
			continue
		gone = model.under(sheds[piece])
		slack = 160 if piece == "boom" or piece.startswith("engine") else breaks[piece if piece == "fin" else "tailplane" if "tail" in piece else "wing"]["deep"] + 10
		left = [beyond(t).max() for n, t in pieces.items() if n in among and n not in gone]
		row(f"{piece} shot away: how far past its break anything stays (mm)", 0, max(0, *left), slack)
		if not piece.startswith("engine"):   # whose pylon leans back over the mount; and the surfaces go whole, past the break's own line
			row(f"{piece} shot away: how far short of its break it reaches (mm)", 0, max(0, *(-beyond(pieces[n]).min() for n in gone if n in pieces and not n.startswith(("flap_track", "boom_rudder", "rudder", "elevator")))), slack)
		for n in gone:
			stays.pop(n, None)
	for what, parts in (("left standing", stays), ("shot away", {n: t for n, t in pieces.items() if n not in stays})):
		parts = {n: t for n, t in parts.items() if len(t)}
		owner = np.repeat(np.arange(len(parts)), [len(t) for t in parts.values()])
		for name, count in zip(parts, gaps(np.concatenate(list(parts.values())), owner)):
			row(f"{name}: gaps into its inside, {what}", 0, count, 0)
	for (whole, name), (a, b) in model.shut.items():
		row(f"{name}: faces that close its break", 1, len(a) > 3, 0)
	poses = [{}, *({"load": v} for v in (-0.5, 1.0, 2.5)), {"slat": 0.4014, "flap": 0.5585, "load": 1.0}, {"slat": 0.2, "flap": 0.25, "spoiler.left": RAISED, "spoiler.right": RAISED, "load": 1.5}, {"trim": -0.2, "boom.pitch": 0.96, "boom.roll": 0.3}]
	apart, rests = dict.fromkeys(model.shut, 0.0), {}   # over what they stand off each other at rest
	for drives in poses:
		parts = model.pieces(verify.pose(joints, drives))
		for (whole, name), (a, b) in model.shut.items():
			if len(a):
				far = strayed(parts[name][b].mean(1), parts[whole][a])[0].max() * 1000
				rests.setdefault((whole, name), far)
				apart[whole, name] = max(apart[whole, name], abs(far - rests[whole, name]))
	for (whole, name), off in apart.items():
		row(f"{name} parted from {whole} as the aircraft flies (mm)", 0, off, 0.1)


def failed(r):
	return not math.isfinite(r["measured"]) or abs(r["measured"] - r["expected"]) > r["tolerance"]


def main():
	if sys.argv[1] not in ("drogue", "aircraft"):
		raise SystemExit("usage: check.py drogue|aircraft OUT.glb OUT.json [WHOLE.glb]")
	rows = []
	try:
		(drogue if sys.argv[1] == "drogue" else aircraft)(*sys.argv[2:4], rows, *sys.argv[4:5])
	finally:   # one that stops part way still shows what it measured
		for r in rows:
			print(f"{'FAIL' if failed(r) else 'ok':5s} {r['what']:60s} {r['expected']:9.2f} {r['measured']:9.2f} (+-{r['tolerance']})")
	bad = sum(map(failed, rows))
	print(f"{len(rows)} measurements, {bad} outside tolerance")
	sys.exit(1 if bad else 0)


if __name__ == "__main__":
	main()
