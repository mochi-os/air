# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Reads a built F-35 and its points file back and poses it as the engine does, against the parts and rig it was built from: every
# moving node in place at rest, half way and at each drive's end, both sides alike, the tyres on one ground; the skin's sections sound
# across the middle, and nothing that belongs inside standing through it; the wings and what hinges on them bent alike; the engine's
# pipe open from its mouth to what burns in it.
#
# usage: python3 check.py MODEL.glb MODEL.json
import json, os, struct, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import airframe  # noqa: E402
import bays  # noqa: E402
import doors  # noqa: E402
import dorsal  # noqa: E402
import flex  # noqa: E402
import lift  # noqa: E402
import paint  # noqa: E402
import parts  # noqa: E402
import pod  # noqa: E402

INCH, ORIGIN = 0.0254, airframe.FACTS["layout"]["origin"]["s"]
TOLERANCE = 0.0015        # metres


def engine(p):
	return np.stack([(ORIGIN - p[..., 0]) * INCH, p[..., 2] * INCH, -p[..., 1] * INCH], -1)


def turning(axis, angle):
	x, y, z = axis
	c, s = np.cos(angle), np.sin(angle)
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	return np.eye(3) * c + s * k + (1 - c) * np.outer(axis, axis)


class Model:
	def __init__(self, path):
		b = open(path, "rb").read()
		size = struct.unpack("<I", b[12:16])[0]
		self.g, self.bin = json.loads(b[20 : 20 + size]), b[28 + size :]
		self.nodes = {n["name"]: n for n in self.g["nodes"]}
		self.parent = {self.g["nodes"][c]["name"]: n["name"] for n in self.g["nodes"] for c in n.get("children", [])}

	def read(self, i):
		a = self.g["accessors"][i]
		v = self.g["bufferViews"][a["bufferView"]]
		kind = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
		wide = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
		return np.frombuffer(self.bin, kind, a["count"] * wide, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)

	def corners(self, name, key=None):        # each triangle's; with a key, what it moves them by at full weight
		n = self.nodes[name]
		if "mesh" not in n:
			return np.zeros((0, 3))
		mesh = self.g["meshes"][n["mesh"]]
		place = lambda p: p["targets"][mesh["extras"]["targetNames"].index(key)] if key else p["attributes"]
		return np.concatenate([self.read(place(p)["POSITION"])[self.read(p["indices"])[:, 0]] for p in mesh["primitives"]]).astype(float)


def sections():
	# Every section stays on its own side of the centreline, crosses it level on top, and has no trough there: no photo sees into one
	bad = []
	for which, stations in (("hull", np.arange(2.0, 206, 2)), ("cowl", np.arange(206.0, 520, 2))):
		for s, h in zip(stations, airframe.Body(which).half(stations)):
			top = h[h[:, 0].argmax() :]
			near = top[top[:, 0] < 0.12 * h[:, 0].max()]
			step = np.diff(near, axis=0)
			step = step[np.hypot(*step.T) > 0.02]
			lean = abs(np.degrees(np.arctan2(step[-1][1], -step[-1][0]))) if len(step) else 0
			for miss, limit, what in ((-h[:, 0].min(), 0.02, "in over the centreline"), (near[:, 1].max() - near[-1, 1], 0.05, "in of trough on top"), (lean, 12, "degrees at the crown")):
				if miss > limit:
					bad.append((which, what, round(float(miss), 2), s))
	return [f"{w} sections: {max(m for a, b, m, _ in bad if (a, b) == (w, x))} {x}, stations {min(s for a, b, _, s in bad if (a, b) == (w, x)):.0f} to {max(s for a, b, _, s in bad if (a, b) == (w, x)):.0f}" for w, x in sorted({b[:2] for b in bad})]


def enclosed(made):
	# What stands inside, at rest: no point of it over the skin seen from above, or under it seen from below
	bad, fine = [], 6
	skin = np.concatenate([t for n, items in made.items() for t, f in items if f in paint.CAST and not n.startswith(paint.FINS)])
	for name in ("above", "below"):
		across, up, out, (left, right, low, high), _ = paint.CHARTS[name]
		flat = lambda p: np.stack([(p @ across - left) * fine, (high - p @ up) * fine], -1)
		deep = paint.buffer(flat(skin), skin @ out, (round((right - left) * fine), round((high - low) * fine)))
		share = np.random.default_rng(1).dirichlet([1, 1, 1], 12)
		for node, items in made.items():
			for t, finish in items:
				if finish in paint.CAST or node.startswith(("nozzle", "hook", "reflectors", "pylon", "pod", *paint.FINS)):
					continue
				p = np.einsum("kc,tcd->tkd", share, t).reshape(-1, 3)
				p = p[~((p[:, 0] < 70) & (finish == "steel")) & ~((finish == "dark") & (np.abs(p[:, 1]) > 84))]        # the probes and the scoops' lips stand outside
				if airframe.FACTS.get("lift") and finish == "dark":        # and so does the mouth of the B's scoop on the spine, which looks up
					mouth = airframe.FACTS["lift"]["spine"]["scoop"]
					p = p[~((np.abs(p[:, 0] - mouth["side"][0]) < 8) & (np.abs(p[:, 1] - mouth["side"][1]) < 8) & (p[:, 2] > mouth["fore"][2] - 3))]
				j, i = np.floor(flat(p)).astype(int).T
				ok = (i > 0) & (j > 0) & (i < deep.shape[0] - 1) & (j < deep.shape[1] - 1)
				p, i, j = p[ok], i[ok], j[ok]
				if not len(p):
					continue
				over = p @ out - np.max([deep[i + a, j + b] for a in (-1, 0, 1) for b in (-1, 0, 1)], 0)
				over = np.where(np.isfinite(over), over, 0)
				if airframe.FOLDS and node.startswith(("wing_inner", "wing_outer")):        # the fold's slit shows its inside: held by the whole wing's skins instead
					ceiling, floor = airframe.Panel("wing").skins(p[:, 0], np.abs(p[:, 1]))
					over = np.minimum(over, p[:, 2] - ceiling if out[2] > 0 else floor - p[:, 2])
				if name == "below" and "trough" in bays.OUTLINE:        # the C's hook lies in an open trough: what stands in it is held by the belly's own line
					plan = np.stack([p[:, 0], np.abs(p[:, 1])], 1)
					held = doors.within(plan, bays.OUTLINE["trough"])
					over[held] = bays.under(*plan[held].T) - p[held, 2]
				if over.max() > 0.1:
					bad.append(f"{node} ({finish}) stands {over.max():.2f} in through the skin seen from {name}, at {p[over.argmax()].round(1).tolist()}")
	return bad


def covered(made):
	# Nothing of the body is missing: seen from above, below and port, at rest, something stands wherever the lofted sections do; and the canopy is glazed
	bad, fine = [] if sum(len(t) for t, f in made["canopy"] if f == "canopy") > 1000 else ["the canopy has no glass"], 4
	every = np.concatenate([t for n, items in made.items() if n != "pod" for t, _ in items])
	p = np.concatenate([np.concatenate([np.full((len(h), 1), s), h], 1) for which, stations in (("hull", np.arange(4.0, 158, 1)), ("cowl", np.arange(232.0, 506, 1))) for s, h in zip(stations, airframe.Body(which).half(stations))])        # the rear is drawn in to the nozzle's collar
	for name in ("above", "below", "port"):
		across, up, out, (left, right, low, high), _ = paint.CHARTS[name]
		flat = lambda q: np.stack([(q @ across - left) * fine, (high - q @ up) * fine], -1)
		deep = paint.buffer(flat(every), every @ out, (round((right - left) * fine), round((high - low) * fine)))
		j, i = np.floor(flat(p)).astype(int).T
		under = p @ out - np.max([deep[i + a, j + b] for a in (-1, 0, 1) for b in (-1, 0, 1)], 0)
		deepest = np.where((name == "below") & (p[:, 0] > 468) & (p[:, 0] < 514) & (np.abs(p[:, 1]) < 9), 15, 3)        # a door's or a window's step is less; the hook lies in a trough, roofed
		gone = p[~(under < deepest)]
		if len(gone) > 4:
			bad.append(f"nothing stands where the body should, seen from {name}: {len(gone)} places, stations {gone[:, 0].min():.0f} to {gone[:, 0].max():.0f}")
	return bad


CHARTS = {name: paint.CHARTS[name][:4] for name in ("above", "below", "port", "starboard")}
ENDS = {name: (np.array([0, way, 0.0]), np.array([0, 0, 1.0]), np.array([aft, 0, 0.0]), (-270, 270, -60, 110)) for name, way, aft in (("ahead", 1, -1), ("astern", -1, 1))}        # square to the body


def reversed_(made):
	# Faces turned inside out, which the engine leaves undrawn: nothing seen square from outside, at rest, may show its back
	surfaces = ("aileron", "flap", "rudder", "tailplane", "canopy")        # they turn away from what stands behind them
	return backs(made, [n for n in made if n != "canopy"]) + [f"with the surfaces taken off, {b}" for b in backs(made, [n for n in made if not n.startswith(surfaces)], {**CHARTS, **ENDS})]


def wound(made):
	# Neighbours wound against each other: two faces that share an edge run along it in opposite directions, or one of them is inside
	# out, wherever it lies. Faces lying on each other (a cap folded over itself) and slivers are left out
	bad = []
	for node, items in made.items():
		for t, finish in items:
			if len(t) < 2:
				continue
			n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
			area = np.linalg.norm(n, axis=1)
			corner = np.unique(np.round(t.reshape(-1, 3) * 1000).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3)
			a, b, face = corner.T.ravel(), np.roll(corner, -1, 1).T.ravel(), np.tile(np.arange(len(t)), 3)
			low, high = np.minimum(a, b), np.maximum(a, b)
			order = np.lexsort((high, low))
			order = order[(low != high)[order]]
			first = np.flatnonzero(np.r_[True, (np.diff(low[order]) != 0) | (np.diff(high[order]) != 0)])
			two = first[np.diff(np.r_[first, len(order)]) == 2]
			one, other = order[two], order[two + 1]
			same = (a[one] < b[one]) == (a[other] < b[other])
			i, j = face[one[same]], face[other[same]]
			small = np.minimum(area[i], area[j])
			flat = (n[i] * n[j]).sum(1) > 0.5 * area[i] * area[j]
			keep = (small > 0.05) & ~flat
			if small[keep].sum() > 2:
				at = np.average(t[i[keep]].mean(1), axis=0, weights=small[keep]) if node.endswith(("left", "right")) else t[i[keep]].mean(1)[small[keep].argmax()]
				bad.append(f"{node} {finish}: {keep.sum()} pairs of neighbours wound against each other, {small[keep].sum():.1f} sq in, about {at.round(0).tolist()}")
	return bad


def backs(made, names, charts=None):
	bad, fine, charts = [], 4, charts or CHARTS
	t = np.concatenate([q for n in names for q, f in made[n]])
	t = t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-6]
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	n /= np.linalg.norm(n, axis=1)[:, None]
	for name, (across, up, out, (left, right, low, high)) in charts.items():
		flat, size = np.stack([(t @ across - left) * fine, (high - t @ up) * fine], -1), (round((right - left) * fine), round((high - low) * fine))
		back, front = (paint.buffer(flat[some], t[some] @ out, size) for some in (n @ out < -0.1, n @ out > 0))        # backs on edge are left to the other views
		front = np.pad(np.nan_to_num(front, neginf=-1e8), 1, constant_values=-1e8)
		front = np.max([np.roll(front, (i, j), (0, 1)) for i in (-1, 0, 1) for j in (-1, 0, 1)], 0)[1:-1, 1:-1]        # a steep face's depth varies within a pixel
		wrong = np.nan_to_num(back, neginf=-1e9) - front > 0.25
		for _ in range(3):        # a sliver seen through a joint's gap is no face
			wrong = wrong[1:-1, 1:-1] & wrong[:-2, 1:-1] & wrong[2:, 1:-1] & wrong[1:-1, :-2] & wrong[1:-1, 2:]
		cells, count = np.unique(np.argwhere(wrong) // (10 * fine), axis=0, return_counts=True)
		for (i, j), many in zip(cells, count):
			if many > fine:
				at = across * (left + j * 10 + 5) + up * (high - i * 10 - 5)
				bad.append(f"faces show their backs from {name}, about {at.round(0).tolist()}, {many} pixels")
	return bad


def hit(told):
	# What the server takes to lie inside stands inside: every capsule but the legs' within the skin of the body or of a wing, all round
	bad, wing = [], airframe.Panel("wing")
	back = lambda p: np.array([ORIGIN - p[0] / INCH, abs(p[2]) / INCH, p[1] / INCH])

	def room(s, y, z, hung):        # how far under the skin a place lies, less than nothing outside it; the skin of the gun pod for the drum it carries
		y = max(abs(y), 1e-6)
		h = pod.section(s) if hung else airframe.Body("hull" if s < airframe.SEAM else "cowl").half(np.array([s]))[0]
		a, b = h[:-1], h[1:]
		over = ((a[:, 0] - y) * (b[:, 0] - y) <= 0) & (a[:, 0] != b[:, 0])
		deep = -99.0
		if over.any():
			up = a[over, 1] + (b[over, 1] - a[over, 1]) * (y - a[over, 0]) / (b[over, 0] - a[over, 0])
			deep = min(z - up.min(), up.max() - z)
		if not hung and wing.first <= y <= wing.last and wing.line[0](y) < s < wing.line[1](y):
			top, low = (float(v[0]) for v in wing.skins(np.array([s]), np.array([y])))
			deep = max(deep, min(z - low, top - z))
		return deep

	for kind, volumes in told["points"]["vitals"].items():
		if kind == "legs":
			continue
		for v in volumes:
			a, b, r = back(v["a"]), back(v["b"]), v["radius"] / INCH
			along = (b - a) / np.linalg.norm(b - a)
			first = np.cross(along, [1, 0, 0] if abs(along[0]) < 0.9 else [0, 1, 0])
			first /= np.linalg.norm(first)
			second = np.cross(along, first)
			least = min(room(*(a + (b - a) * t + r * (first * np.cos(k) + second * np.sin(k))), kind == "belts" and pod.F) for t in np.linspace(0, 1, 9) for k in np.linspace(0, 2 * np.pi, 16, endpoint=False))
			if least < -0.3:
				bad.append(f"vitals: {kind} {v['index']} stands {-least:.1f} in out of the skin")
	return bad


def bores(model, matrix, told):
	# What the gun fires leaves the jet without passing through it: a line ahead from the rim and the middle of each barrel's bore, its door open
	g = dorsal.G["barrels"] if dorsal.G else pod.F["barrels"] if pod.F else None
	if not g:
		return []
	at = np.array(told["points"]["gun"]["muzzle"])
	bore = g.get("bore", g["radius"] * 0.7) * INCH
	mouths = [(at[1] + g["circle"] * INCH * np.sin(a) + bore * r * np.sin(q), at[2] + g["circle"] * INCH * np.cos(a) + bore * r * np.cos(q)) for a in np.radians(45 + 360 * np.arange(g["count"]) / g["count"]) for r, q in [(0, 0), *((1, q) for q in np.linspace(0, 2 * np.pi, 12, endpoint=False))]]
	bad = set()
	for name in model.nodes:
		if "mesh" not in model.nodes[name] or name == "reflectors":
			continue
		m = matrix(name, {"gun": 1, "stores": 1})
		t = (model.corners(name) @ m[:3, :3].T + m[:3, 3]).reshape(-1, 3, 3)
		t = t[t[..., 0].max(1) > at[0] + 0.01]
		a, b, c = t[:, 0], t[:, 1], t[:, 2]
		flat = (b[:, 1] - a[:, 1]) * (c[:, 2] - a[:, 2]) - (c[:, 1] - a[:, 1]) * (b[:, 2] - a[:, 2])
		t, a, b, c, flat = (v[np.abs(flat) > 1e-12] for v in (t, a, b, c, flat))
		for y, z in mouths:
			u = ((y - a[:, 1]) * (c[:, 2] - a[:, 2]) - (c[:, 1] - a[:, 1]) * (z - a[:, 2])) / flat
			v = ((b[:, 1] - a[:, 1]) * (z - a[:, 2]) - (y - a[:, 1]) * (b[:, 2] - a[:, 2])) / flat
			x = a[:, 0] + u * (b[:, 0] - a[:, 0]) + v * (c[:, 0] - a[:, 0])
			if ((u >= 0) & (v >= 0) & (u + v <= 1) & (x > at[0] + 0.01)).any():
				bad.add(f"gun: it fires through {name}")
	return sorted(bad)


def nearest(points, among, cell=0.004):
	# For each point, which of the others lies nearest: looked for in the cells round it, and among them all where those are empty
	keys = lambda c: c[:, 0] * 73856093 ^ c[:, 1] * 19349663 ^ c[:, 2] * 83492791
	order = np.argsort(held := keys(np.floor(among / cell).astype(np.int64)), kind="stable")
	held, at = held[order], np.floor(points / cell).astype(np.int64)
	best, far = np.full(len(points), -1), np.full(len(points), np.inf)
	for step in np.stack(np.meshgrid(*[[-1, 0, 1]] * 3, indexing="ij"), -1).reshape(-1, 3):
		first = np.searchsorted(held, wanted := keys(at + step))
		last = np.searchsorted(held, wanted, "right")
		for k in range(int((last - first).max(initial=0))):
			s = np.where(first + k < last)[0]
			d = np.linalg.norm(points[s] - among[order[first[s] + k]], axis=1)
			s, d = s[closer := d < far[s]], d[closer]
			best[s], far[s] = order[first[s] + k], d
	for n in np.where(best < 0)[0]:
		best[n] = np.argmin(np.linalg.norm(among - points[n], axis=1))
	return best


def along(model, matrix, told):
	# Up the pipe from behind, across its mouth, the first thing met is the nozzle, its pipe or what burns in it
	bad, at = [], np.array(told["points"]["nozzles"]["left"]["exit"], float)
	reach, faces, names = 0.8 * told["points"]["nozzles"]["left"]["radius"], [], []
	for name in model.nodes:
		c = model.corners(name)
		if len(c):
			m = matrix(name, {})
			t = (c @ m[:3, :3].T + m[:3, 3]).reshape(-1, 3, 3)
			t = t[(t[..., 0].max(1) < at[0] + 4) & (np.abs(t[..., 1:].mean(1) - at[1:]).max(1) < 1.5)]
			faces.append(t)
			names += [name] * len(t)
	t = np.concatenate(faces)
	a, e, f = t[:, 0, 1:], (t[:, 1] - t[:, 0])[:, 1:], (t[:, 2] - t[:, 0])[:, 1:]
	area = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
	t, a, e, f, area, names = t[flat := np.abs(area) > 1e-12], a[flat], e[flat], f[flat], area[flat], np.array(names)[flat]
	for y, z in np.stack(np.meshgrid(*[np.linspace(-reach, reach, 21)] * 2), -1).reshape(-1, 2):
		if np.hypot(y, z) > reach:
			continue
		d = at[1:] + [y + 0.0013, z + 0.0007] - a        # off the middle, where faces meet edge to edge
		u, v = (d[:, 0] * f[:, 1] - d[:, 1] * f[:, 0]) / area, (e[:, 0] * d[:, 1] - e[:, 1] * d[:, 0]) / area
		on = (u >= 0) & (v >= 0) & (u + v <= 1)
		x = t[on, 0, 0] + u[on] * (t[on, 1, 0] - t[on, 0, 0]) + v[on] * (t[on, 2, 0] - t[on, 0, 0])
		met = names[on][np.argmin(x)] if len(x) else "nothing"
		if not met.startswith("nozzle"):
			bad.append(met)
	return [f"up the pipe: {name} stands across it, {bad.count(name)} lines of sight" for name in sorted(set(bad))]


def main():
	model, told = Model(sys.argv[1]), json.load(open(sys.argv[2]))
	joints, bad = told["joints"], []
	made, rig = parts.nodes(fine=1.5), parts.rig()
	bad += sections() + enclosed(made) + covered(made) + reversed_(made) + wound(made)

	def matrix(name, drives):
		n, m = model.nodes[name], np.eye(4)
		m[:3, 3] = n.get("translation", [0, 0, 0])
		if np.abs(np.array(n.get("rotation", [0, 0, 0, 1])) - [0, 0, 0, 1]).max() > 1e-6 or "scale" in n:
			bad.append(f"{name}: rest is not identity")
		j = joints.get(name)
		if j and "keys" in j and j["motion"] != "show":
			keys = np.array(j["keys"], float)
			amount, axis = np.interp(drives.get(j["drive"], 0.0), keys[:, 0], keys[:, 1]), np.array(j["axis"], float)
			if j["motion"] == "slide":
				m[:3, 3] += axis * amount
			elif j["motion"] == "bend":
				m[:3, 3] += np.array(j["direction"]) * np.interp(drives.get(j["drive"], 0.0), keys[:, 0], keys[:, 2])
				m[:3, :3] = turning(axis / np.linalg.norm(axis), amount)
			else:
				m[:3, :3] = turning(axis / np.linalg.norm(axis), amount)
		return matrix(model.parent[name], drives) @ m if name in model.parent else m

	for name in joints:
		if name not in model.nodes:
			bad.append(f"{name}: in the points file, not in the model")
	stand = {f"oleo.{k}": v["static"] for k, v in told["points"]["gear"].items()}
	down = {"gear.main": 1, "gear.nose": 1, "gear.doors": 1}
	poses = {"rest": {}, "swinging": {"gear.main": 0.5, "gear.nose": 0.45, "gear.doors": 1}, "hanging": down, "standing": {**down, **stand, "steering": 0.4, "wheel.left": 0.7, "wheel.right": 0.7, "wheel.nose": 0.7}, "open": {"bay.left": 1, "bay.right": 0.5, "hook": 1, "probe": 1, "fold": 1, "bar": 1}, "half open": {**down, "hook": 0.5, "probe": 0.5, "fold": 0.5, "bar": 0.5}}
	if lift.F:
		poses.update({"lifting": {"lift.doors": 1, "lift.fan": 3.0, "lift.vane": 60, "lift.nozzle": 95, "lift.swing": 8}, "turning down": {"lift.doors": 0.5, "lift.fan": -1.0, "lift.vane": 90, "lift.nozzle": 40}})
	twins = {}
	for pose, drives in poses.items():
		worst = (0, "")
		for name in rig.joints:
			if name not in made:
				continue
			c = model.corners(name)
			m = matrix(name, drives)
			got = c @ m[:3, :3].T + m[:3, 3]
			want = np.concatenate([t for t, _ in made[name]])
			if name.startswith("pylon") and airframe.FOLDS and drives.get("fold"):        # it goes up with the wing
				want = airframe.turned(want, "wing_" + name.rsplit("_", 1)[1], airframe.creased()[2] * drives["fold"])
			want = engine(rig.moved(want.reshape(-1, 3), name, drives, rest=True))
			# the exporter orders corners its own way, and the build leaves out faces nobody can see: each corner is followed from its place at rest
			if pose == "rest":
				twins[name] = nearest(got, want)
			miss = float(np.linalg.norm(got - want[twins[name]], axis=1).max())
			if miss > TOLERANCE:
				bad.append(f"{pose}: {name} off by {miss * 1000:.1f} mm")
			worst = max(worst, (miss, name))
		print(f"{pose}: {len(rig.joints)} joints, the worst {worst[0] * 1000:.2f} mm ({worst[1]})")
	for load in (0.0, 1.0, *flex.LOADS):        # the wings bent, surfaces and all, as the bend alone would put every corner
		worst = (0, "")
		for name in flex.WINGS:
			rest, m = matrix(name, {}), matrix(name, {"load": load})
			got = (model.corners(name) + load * model.corners(name, "flex")) @ m[:3, :3].T + m[:3, 3]
			worst = max(worst, (float(np.linalg.norm(got - flex.bent(model.corners(name) @ rest[:3, :3].T + rest[:3, 3], load), axis=1).max()), name))
		print(f"bent at {load:.0f} g: the worst {worst[0] * 1000:.2f} mm ({worst[1]})")
		if worst[0] > (TOLERANCE if abs(load) < 2 else 0.3 * INCH):        # a turn swings a little inboard of the straight rise as it grows
			bad.append(f"bent at {load:.0f} g: {worst[1]} off by {worst[0] * 1000:.1f} mm")
	for load in (1.0, *flex.LOADS):        # the outer pylons stand on the bent wing as they do on the straight one: their tops on it, square to it
		worst = 0
		for name in ("pylon_left", "pylon_right"):
			rest, m = (matrix(name, {"stores": 1, **more}) for more in ({}, {"load": load}))
			was, now = (model.corners(name) @ k[:3, :3].T + k[:3, 3] for k in (rest, m))
			top, foot = was[:, 1] > was[:, 1].max() - 0.05, was[:, 1] < was[:, 1].min() + 0.05
			lean = [np.subtract(p[top].mean(0), p[foot].mean(0)) for p in (was, now)]
			turned = np.arctan2(*lean[1][[2, 1]]) - np.arctan2(*lean[0][[2, 1]])
			out = float(np.abs(was[top][:, 2]).mean())
			slope = 2 * flex.RISE * load * (out - flex.ROOT) / (flex.TIP - flex.ROOT) ** 2
			worst = max(worst, float(np.abs((now - flex.bent(was, load))[top][:, 1]).max()))
			if abs(abs(turned) - abs(np.arctan(slope))) > 0.01:
				bad.append(f"bent at {load:.0f} g: {name} leans {np.degrees(abs(turned)):.1f} degrees where the wing slopes {np.degrees(abs(slope)):.1f}")
		print(f"pylons at {load:.0f} g: their tops {worst * 1000:.2f} mm off the wing")
		if worst > 0.1 * INCH:
			bad.append(f"bent at {load:.0f} g: a pylon's top {worst * 1000:.1f} mm off the wing")
	bad += hit(told) + along(model, matrix, told) + bores(model, matrix, told)
	seam = [airframe.BREAK] if airframe.BREAK else np.array(airframe.FACTS["joints"]["fold"]["lower"] + airframe.FACTS["joints"]["fold"]["upper"])[:, 1]
	near, far = min(seam) * INCH - 0.08, max(seam) * INCH + 0.08        # a torn wing takes with it all that lies beyond the tear, and nothing else
	for side, torn in told["points"]["sheds"].items():
		for name in model.nodes:
			if "mesh" not in model.nodes[name] or name.endswith("_right" if side == "left" else "_left"):
				continue
			above = name
			while above != torn and above in model.parent:
				above = model.parent[above]
			gone = above == torn
			m = matrix(name, {"stores": 1})
			out = np.abs((model.corners(name) @ m[:3, :3].T + m[:3, 3])[:, 2])
			if gone and out.min() < near or not gone and out.max() > far:
				bad.append(f"torn: {name} {'goes with' if gone else 'stays behind'} the {side} wing's outer half, at {out.min() / INCH:.0f} to {out.max() / INCH:.0f} in out")
	low = {}
	for leg in ("left", "right", "nose"):
		name = f"gear_{leg}_wheel"
		m = matrix(name, {**down, **stand})
		low[leg] = float((model.corners(name) @ m[:3, :3].T + m[:3, 3])[:, 1].min())
		p = told["points"]["gear"][leg]
		if abs(m[:3, 3] - np.array(p["axle"])).max() > TOLERANCE:
			bad.append(f"{leg}: the wheel stands at {m[:3, 3].round(3)}, the points file says {p['axle']}")
	print("tyres' lowest points standing:", {k: round(v, 3) for k, v in low.items()}, "ground", told["points"]["ground"])
	if abs(low["left"] - low["right"]) > TOLERANCE or abs(low["left"] - told["points"]["ground"]) > 0.02:
		bad.append("the main tyres do not stand on the points file's ground")
	low = []
	for name in ("hook", "hook_lower"):
		if name in model.nodes:
			m = matrix(name, {"hook": 1})
			low.append(float((model.corners(name) @ m[:3, :3].T + m[:3, 3])[:, 1].min()))
	if airframe.FACTS.get("hook"):
		print("hook's lowest point down:", round(min(low), 3))
		if min(low) > told["points"]["ground"] - 0.02:
			bad.append("the hook does not reach the runway")
	elif low:
		bad.append("a hook on a jet that has none")
	print(*sorted(set(bad)), sep="\n")
	print(f"{len(set(bad))} faults")
	sys.exit(bool(bad))


if __name__ == "__main__":
	main()
