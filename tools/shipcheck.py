# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The checks any ship's built model and points file take (claude/plans/air-defences.md, "Checks, each with a negative control"): names and
# hinges, the mesh, mounts and their lines of fire, radar faces, damage regions. Each gives rows of (what, held, what was measured). A ship's
# own check.py adds her sizes and says what she has (Ship). First written for the Type 055 (type055/check.py).
import io
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent / "verify"))
import model as verify  # noqa: E402

LOOSE = 4.5   # degrees a line of fire may stand over metal: firing.py's margin, its straight runs' stray and lift, and its rounding


def compass(bearing, elevation=0.0):
	# The way along a bearing (degrees from the bow, positive to port) and an elevation
	b, e = math.radians(bearing), math.radians(elevation)
	return np.array([math.cos(b) * math.cos(e), math.sin(e), -math.sin(b) * math.cos(e)])


def struck(triangles, starts, ways, near=0.03):
	# Whether each ray meets a triangle further off than `near`
	a, u, v = triangles[:, 0], triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
	out = np.zeros(len(starts), bool)
	for i, (p, d) in enumerate(zip(np.asarray(starts, float), np.asarray(ways, float))):
		h = np.cross(d, v)
		det = np.einsum("ij,ij->i", u, h)
		flat = np.abs(det) < 1e-12
		f = 1 / np.where(flat, 1, det)
		s = p - a
		x = np.einsum("ij,ij->i", s, h) * f
		q = np.cross(s, u)
		y, t = (q @ d) * f, np.einsum("ij,ij->i", v, q) * f
		out[i] = (~flat & (x >= 0) & (y >= 0) & (x + y <= 1) & (t > near)).any()
	return out


class Strips:
	# Triangles laid out for taking upright strips of them, many times over
	def __init__(self, triangles):
		self.triangles = triangles
		self.x, self.z = (triangles[:, :, k].T.astype(np.float32).copy() for k in (0, 2))

	def along(self, point, bearing, wide):
		# The triangles a strip along a bearing takes in, `wide` metres each side of a point
		s, c = math.sin(math.radians(bearing)), math.cos(math.radians(bearing))
		across = self.x * np.float32(s) + self.z * np.float32(c) - np.float32(point[0] * s + point[2] * c)
		low, high = np.minimum(np.minimum(across[0], across[1]), across[2]), np.maximum(np.maximum(across[0], across[1]), across[2])
		return self.triangles[np.flatnonzero((low < wide + 1e-3) & (high > -wide - 1e-3))]


def ahead(triangles, points, bearing, elevation, wide=0.05):
	# The triangles that rays from these points along one way could meet
	points = np.asarray(points, float)
	out, right = compass(bearing), np.array([math.sin(math.radians(bearing)), 0, math.cos(math.radians(bearing))])
	d, across, slope = triangles @ out, triangles @ right, math.tan(math.radians(min(max(elevation, -89), 89)))
	mine, rise = points @ right, points[:, 1] - (points @ out) * slope   # each ray's height over the triangles' own reach
	over = triangles[..., 1] - d * slope
	return triangles[(d.max(1) > (points @ out).min()) & (across.min(1) < mine.max() + wide) & (across.max(1) > mine.min() - wide) & (over.max(1) > rise.min() - wide) & (over.min(1) < rise.max() + wide)]


def shot(triangles, points, bearing, elevation):
	# Whether any ray from these points along a bearing and an elevation meets something
	near = ahead(triangles, points, bearing, elevation)
	return len(near) > 0 and bool(struck(near, points, np.repeat(compass(bearing, elevation)[None], len(points), 0)).any())


def touching(one, other, block=400):
	# Whether any triangle of one goes through any of the other
	return any(len(p) for p in crossings(one, other, block))


def crossings(one, other, block=400):
	# Where the edges of either go through the faces of the other, a block of faces at a time
	one = one[((one.min(1) <= other.max((0, 1))) & (one.max(1) >= other.min((0, 1)))).all(1)]
	if not len(one):
		return
	other = other[((other.min(1) <= one.max((0, 1))) & (other.max(1) >= one.min((0, 1)))).all(1)]
	floor, top = other.min(1), other.max(1)
	for k in range(0, len(one), block):
		mine = one[k:k + block]
		i, j = np.nonzero(((mine.min(1)[:, None] <= top) & (mine.max(1)[:, None] >= floor)).all(2))
		for edges, faces in ((mine[i], other[j]), (other[j], mine[i])):
			u, v = faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]
			for c in range(3):
				start, way = edges[:, c], edges[:, (c + 1) % 3] - edges[:, c]
				h = np.cross(way, v)
				det = (u * h).sum(1)
				f = np.where(np.abs(det) > 1e-14, 1 / np.where(np.abs(det) > 1e-14, det, 1), 0)
				q = np.cross(start - faces[:, 0], u)
				x, y, t = f * ((start - faces[:, 0]) * h).sum(1), f * (way * q).sum(1), f * (v * q).sum(1)
				met = (f != 0) & (x >= 0) & (y >= 0) & (x + y <= 1) & (t >= 0) & (t <= 1)
				yield start[met] + way[met] * t[met][:, None]


def distance(points, triangles):
	# How far each point lies from the nearest triangle
	out = np.empty(len(points))
	low, high = triangles.min(1), triangles.max(1)
	for i, p in enumerate(np.asarray(points, float)):
		gap = np.linalg.norm(np.maximum(np.maximum(low - p, p - high), 0), axis=1)
		reach = 0.25
		while not (gap < reach).any():
			reach *= 3
		while True:
			t = triangles[gap < reach]
			best = _apart(p, t).min()
			if best <= reach:
				out[i] = best
				break
			reach = best + 1e-6
	return out


def _apart(p, t):
	a, b, c = t[:, 0], t[:, 1], t[:, 2]
	n = np.cross(b - a, c - a)
	size = np.linalg.norm(n, axis=1)
	n = n / np.maximum(size, 1e-14)[:, None]
	off = np.einsum("ij,ij->i", p - a, n)
	foot = p - n * off[:, None]
	inside = size > 1e-12
	best = np.full(len(t), np.inf)
	for q, r in ((a, b), (b, c), (c, a)):
		inside &= np.einsum("ij,ij->i", np.cross(r - q, foot - q), n) >= -1e-12
		way = r - q
		s = np.clip(np.einsum("ij,ij->i", p - q, way) / np.maximum((way**2).sum(1), 1e-14), 0, 1)
		best = np.minimum(best, np.linalg.norm(p - q - way * s[:, None], axis=1))
	return np.where(inside, np.abs(off), best)


def within(outline, points):
	# Which points (x, z) lie inside an outline
	a = np.asarray(outline, float)
	b = np.roll(a, -1, 0)
	x, z = np.asarray(points, float).T[:, :, None]
	cross = (a[:, 1] > z) != (b[:, 1] > z)
	at = a[:, 0] + (z - a[:, 1]) * (b[:, 0] - a[:, 0]) / np.where(cross, b[:, 1] - a[:, 1], 1)
	return (cross & (x < at)).sum(1) % 2 == 1


def held(regions, points, slack=0.0):
	# For each region, which of the points it takes in, `slack` metres over its ends
	out = {}
	for r in regions:
		mine = np.zeros(len(points), bool)
		for p in r["prisms"]:
			level = (points[:, 1] >= p["bottom"] - slack) & (points[:, 1] <= p["top"] + slack)
			if level.any():
				near = np.zeros(len(points), bool)
				for step in ((0, 0),) if not slack else ((0, 0), (slack, 0), (-slack, 0), (0, slack), (0, -slack)):
					near[level] |= within(p["outline"], points[level][:, (0, 2)] + step)
				mine |= near
		out[r["name"]] = mine
	return out


class Ship:
	# The built model beside its points file. joints: every moving part and the node it rides on; sheets and plain: the materials; words: what a
	# region may hold beside named things; floor: metres up, under which nothing stands in a line of fire; shell: the nodes the regions fill
	def __init__(self, model, points, joints, sheets, plain, words, floor, shell):
		self.model, self.points, self.joints, self.sheets, self.plain, self.words, self.floor, self.shell = model, points, joints, set(sheets), set(plain), set(words), floor, shell
		self.parts = {n: t for n, t in model.parts().items() if not n.startswith("cell_lid_")}
		self.whole = np.concatenate(list(self.parts.values()))
		self.place = {n["name"]: model.rest[i][:3, 3] for i, n in enumerate(model.nodes)}
		self.held = {}   # by mount, the cutouts its lines are held up on for what stands on her and is not built here (firing.held)

	def without(self, *names):
		return np.concatenate([t for n, t in self.parts.items() if n not in names])

	def posed(self, mount, train, elevation, places=None):
		# Where a mount's muzzles go, or any places on its tilting part, trained and laid by its joints: degrees from rest
		w = self.model.worlds({mount["train"]: ("rotate", np.array([0, 1.0, 0]), math.radians(train)),
			mount["elevation"]: ("rotate", np.array(self.points["joints"][mount["elevation"]]["axis"], float), math.radians(elevation))})
		i = self.model.index[mount["elevation"]]
		return (np.array(mount["muzzles"] if places is None else places) - self.model.rest[i][:3, 3]) @ w[i][:3, :3].T + w[i][:3, 3]


def check_nodes(s):
	rows, model, joints = [], s.model, s.points["joints"]
	rows.append(("joints named", set(joints) == set(s.joints), f"{sorted(set(joints) ^ set(s.joints))}"))
	up = {n["name"]: model.nodes[n["parent"]]["name"] if n["parent"] is not None else None for n in model.nodes}
	wrong = [n for n, parent in s.joints.items() if up.get(n, "missing") != parent]
	rows.append(("joints are nodes, each on its own part", not wrong, f"{wrong}"))
	rows.append(("every node at rest", not model.rotated(), f"{model.rotated()}"))
	shifted = [n for n, j in joints.items() if any(abs(k[1] - (1 if j["motion"] == "scale" else 0)) > 1e-9 for k in j["keys"] if k[0] == 0) or not min(k[0] for k in j["keys"]) <= 0 <= max(k[0] for k in j["keys"])]
	rows.append(("every joint's keys rest at rest", not shifted, f"{shifted}"))
	for m in s.points["mounts"]:
		off = max(np.linalg.norm(s.place[m["elevation"]] - m["trunnion"]), np.linalg.norm((s.place[m["train"]] - m["pivot"])[[0, 2]]))
		rows.append((f"{m['name']}: hinges where the points file has them", off < 0.002, f"{off * 1000:.1f} mm"))
	for r in s.points["radars"]:
		off = np.linalg.norm((s.place[r["turn"]] - r["centre"])[[0, 2]])
		rows.append((f"{r['name']}: turns about its own middle", off < 0.06, f"{off * 1000:.0f} mm"))
	return rows


def check_mesh(s):
	rows, model = [], s.model
	names = {m for mesh in model.meshes for _, m in mesh}
	rows.append(("materials", names == s.sheets | s.plain, f"{sorted(names ^ (s.sheets | s.plain))}"))
	thin = bad = turned = count = 0
	out = [0.0, 0.0]
	for mesh, uvs, normals in zip(model.meshes, model.uvs, model.normals):
		for (t, material), uv, n in zip(mesh, uvs, normals):
			face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
			size = np.linalg.norm(face, axis=1)
			count += len(t)
			thin += int((size < 1e-9).sum())
			bad += int((np.abs(np.linalg.norm(n, axis=2) - 1) > 0.01).any(1).sum())
			turned += int(((n * face[:, None]).sum(2) < 0)[size > 1e-6].any(1).sum())
			if material in s.sheets and uv is not None:
				out = [min(out[0], uv.min()), max(out[1], uv.max())]
			rows += [(f"{material} has a place on its sheet", False, "no UV")] if material in s.sheets and uv is None else []
	rows.append(("no triangle without area", thin == 0, f"{thin} of {count}"))
	rows.append(("normals of length one", bad == 0, f"{bad}"))
	rows.append(("normals on their faces' own side", turned < count * 1e-4, f"{turned} of {count}"))
	rows.append(("sheets' places within them", out[0] >= 0 and 0 < out[1] <= 1, f"{out[0]:.3f} to {out[1]:.3f}"))
	return rows


def check_muzzles(s):
	# Each muzzle at the end of its own barrel, at rest and at both ends of the mount's travel
	rows = []
	for m in s.points["mounts"]:
		parts = s.model.parts()   # with a launcher's covers: down an open tube only its own cover stops a line
		own = np.concatenate([parts[n] for n in (m["elevation"], m.get("covers")) if n])
		way = compass(m["heading"], m["laid"])
		p = np.array(m["muzzles"])
		off = distance(p, own)
		# nothing of the barrel lies ahead, along the bore or along its wall 80 mm round it: a muzzle inside a thin tube has clear air down its middle
		u = np.cross(way, (0.0, 1.0, 0.0))
		u /= np.linalg.norm(u)
		ring = [np.zeros(3)] + [0.08 * (u * math.cos(t) + np.cross(u, way) * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 8, endpoint=False)]
		over = struck(own, np.concatenate([p + way * 0.03 + r for r in ring]), np.repeat(way[None], len(p) * len(ring), 0), 0.0).reshape(len(ring), -1).any(0)
		rows.append((f"{m['name']}: muzzles at the barrels' ends", off.max() < 0.16 and not over.any(), f"{len(p)}, the furthest {off.max() * 1000:.0f} mm off the metal, {int(over.sum())} behind some of it"))
		(a, b), (low, high) = m["travel"]["train"], m["travel"]["elevation"]
		worst = 0.0
		for train, laid in ((a, low), (a, high), (b, low), (b, high)):
			got = s.posed(m, train, laid)
			# where the points file puts them by itself: turned about the pivot, then laid
			bearing = m["heading"] + train
			out, right = compass(bearing), np.array([math.sin(math.radians(bearing)), 0, math.cos(math.radians(bearing))])
			rest, side = compass(m["heading"]), np.array([math.sin(math.radians(m["heading"])), 0, math.cos(math.radians(m["heading"]))])
			arm, d = np.array(m["trunnion"]) - m["pivot"], p - m["trunnion"]
			c, q = math.cos(math.radians(laid)), math.sin(math.radians(laid))
			ahead, high_ = d @ rest, d[:, 1]
			want = np.array(m["pivot"]) + out * (arm @ rest) + right * (arm @ side) + [0, arm[1], 0] + np.outer(ahead * c - high_ * q, out) + np.outer(d @ side, right) + np.outer(ahead * q + high_ * c, [0, 1, 0])
			worst = max(worst, float(np.linalg.norm(got - want, axis=1).max()))
		rows.append((f"{m['name']}: muzzles follow the joints", worst < 0.01, f"worst {worst * 1000:.1f} mm"))
	return rows


def check_clear(s):
	# Along each bearing the points file gives, every muzzle has a free line at the
	# elevation it gives and at each above it, as far as the highest where it gives one
	# (what her own body or tail would strike beyond it is sweep.py's to find); a little
	# lower, something is near it, or the mount's own barrels or body run into something
	rows = []
	for m in s.points["mounts"]:
		others = s.without(m["train"], m["elevation"], m.get("covers"), *(n for n in s.joints if n.startswith(m["name"] + "_") and "elevation" in n))
		others = Strips(others[others[..., 1].max(1) > s.floor])
		low, high = (v + m["laid"] for v in m["travel"]["elevation"])
		seen = {b for b, *_ in m["clear"]}
		blocked, free, tried = [], 0, 0
		wide = max(abs(np.cross(np.array(q) - m["pivot"], compass(m["heading"]))[1]) for q in m["muzzles"]) + 0.6
		for bearing, least, *most in m["clear"]:
			top = most[0] if most else high
			train = (bearing - m["heading"] - m["travel"]["train"][0]) % 360 + m["travel"]["train"][0]
			if train > m["travel"]["train"][1] + 1e-6 or not low - 1e-6 <= least <= top <= high + 1e-6:
				blocked.append((bearing, "beyond its travel"))
				continue
			near = others.along(m["pivot"], bearing, wide)
			for e in [least, *np.arange(least + 4, top, 9), *most]:
				if shot(near, s.posed(m, train, e - m["laid"]), bearing, e):
					blocked.append((bearing, round(float(e), 1)))
					break
			if least > low + 0.6 and not any(c["from"] <= bearing <= c["to"] for c in s.held.get(m["name"], [])):
				tried += 1
				close = any(shot(strip, s.posed(m, train + turned, e - m["laid"]), bearing + turned, e)
					for turned in (0, -1, 1, -2, 2) for strip in [others.along(m["pivot"], bearing + turned, wide)]
					for e in np.arange(least - 0.5, least - LOOSE - 0.01, -0.5))
				if not close:
					tilts = s.parts[m["elevation"]]
					reach = np.linalg.norm(tilts - m["pivot"], axis=2).max()
					about = others.triangles[(np.maximum(others.triangles.min(1) - m["pivot"], m["pivot"] - others.triangles.max(1)).max(1) < reach)]
					lower = max(low, least - LOOSE) - m["laid"]
					close = any(touching(s.posed(m, train + turned, lower, tilts), about) for turned in (0, -5, 5))
				free += not close
		rows.append((f"{m['name']}: free along every line given", not blocked, f"{len(m['clear'])} bearings {min(seen)} to {max(seen)}; blocked {blocked[:6]}"))
		rows.append((f"{m['name']}: no line held higher than it must be", free <= 0.12 * max(tried, 1), f"{free} of {tried} have nothing within {LOOSE:.1f} degrees below"))
	return rows


def check_arrays(s):
	rows, fixed = [], s.whole
	normals = np.cross(fixed[:, 1] - fixed[:, 0], fixed[:, 2] - fixed[:, 0])
	normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-14)[:, None]
	middle = fixed.mean(1)
	for a in s.points["arrays"]:
		c, n = np.array(a["centre"]), np.array(a["normal"])
		off = distance([c], fixed[normals @ n > 0.99])[0]
		right = np.cross([0, 1.0, 0], n)
		right /= np.linalg.norm(right)
		up = np.cross(n, right)
		here = fixed[(np.abs((middle - c) @ n) < 0.02) & (normals @ n > 0.999) & (np.linalg.norm(middle - c, axis=1) < 4) & (np.abs((fixed - c) @ up).max(1) < a["height"] / 2 + 0.1)]
		q = here.reshape(-1, 3) - c
		wide, high = (np.ptp(q @ way) if len(q) else 0.0 for way in (right, up))
		# the flat of a big face lies inside its rounded edge, and its sides lean
		rows.append((f"{a['name']}: on its face", off < 0.02 and abs(np.linalg.norm(n) - 1) < 1e-3, f"{off * 1000:.0f} mm off it"))
		rows.append((f"{a['name']}: as large as its face", abs(high - a["height"]) < 0.45 and -0.45 < wide - a["width"] < 2.6, f"{a['width']} by {a['height']} m, the face {wide:.2f} by {high:.2f}"))
		# a rope or a rod across its middle leaves the most of it seeing past
		spots = [c + n * 0.06 + right * (i * a["width"] / 3) + up * (k * a["height"] / 3) for i in (-1, 0, 1) for k in (-1, 0, 1)]
		wrong = [b for b, e in a["clear"] if shot(fixed, [c + n * 0.06], b, e) and sum(shot(fixed, [p], b, e) for p in spots) > len(spots) / 2]
		rows.append((f"{a['name']}: sees along every line given", bool(a["clear"]) and not wrong, f"{len(a['clear'])} bearings; blocked {wrong[:6]}"))
		front = math.degrees(math.atan2(-n[2], n[0]))
		least = min((e for b, e in a["clear"] if abs((b - front + 180) % 360 - 180) <= 5), default=90.0)
		rows.append((f"{a['name']}: sees level ahead of itself", least <= 5, f"from {least} degrees up on the way it faces"))
	return rows


def check_regions(s):
	rows, regions, rng = [], s.points["regions"], np.random.default_rng(183)
	names = [r["name"] for r in regions]
	rows.append(("regions named once", len(set(names)) == len(names), f"{len(names)}"))
	# no two overlap: points strewn through each prism lie in no other
	twice = {}
	for r in regions:
		for p in r["prisms"]:
			o = np.array(p["outline"])
			q = rng.uniform(o.min(0), o.max(0), (160, 2))
			q = q[within(o, q)]
			points = np.stack([q[:, 0], rng.uniform(p["bottom"] + 1e-3, p["top"] - 1e-3, len(q)), q[:, 1]], 1)
			if len(points):
				count = np.zeros(len(points), int)
				for name, mine in held(regions, points).items():
					count += mine
					if name != r["name"] and mine.any():
						twice[tuple(sorted((r["name"], name)))] = int(mine.sum())
	rows.append(("regions apart", not twice, f"{twice}"))
	# and together they fill her: her plating lies on or in one
	shell = np.concatenate([s.parts[n] for n in s.shell])
	size = np.linalg.norm(np.cross(shell[:, 1] - shell[:, 0], shell[:, 2] - shell[:, 0]), axis=1)
	middle = shell.mean(1)
	low = np.any(list(held(regions, middle, 0.45).values()), 0)
	share = size[~low].sum() / size.sum()
	worst = middle[~low][np.argsort(-size[~low])[:4]].round(1).tolist()
	rows.append(("her plating within them", share < 0.03, f"{share * 100:.1f}% outside, at {worst}"))
	# every named thing stands in the one region that holds it
	things = {**{m["name"]: [m["pivot"]] for m in s.points["mounts"]}, **{a["name"]: [np.array(a["centre"]) - np.array(a["normal"]) * 0.3] for a in s.points["arrays"]}, **{r["name"]: [r["centre"]] for r in s.points["radars"]}}
	for c in s.points["cells"]:
		things.setdefault(c["group"], []).append(np.array(c["position"]) - (0, 0.05, 0))
	for t in s.points["launchers"]:
		things[t["name"]] = [np.array(q["position"]) - np.array(q["direction"]) * 0.3 for q in t["tubes"]]
	holders = {}
	for r in regions:
		for h in r["holds"]:
			holders.setdefault(h, []).append(r["name"])
	wrong = sorted(set(things) - set(holders)) + sorted(set(holders) - set(things) - s.words) + [n for n in things if len(holders.get(n, [])) > 1] + sorted(s.words - set(holders))
	rows.append(("everything held, and once", not wrong, f"{wrong}"))
	away = {}
	for name, points in things.items():
		inside = held([r for r in regions if name in r["holds"]], np.array(points, float), 0.12)
		if not inside or not np.any(list(inside.values()), 0).all():
			away[name] = holders.get(name)
	rows.append(("each thing inside the region that holds it", not away, f"{away}"))
	crowded = [r["name"] for r in regions if any(h.startswith(("array_", "radar_")) for h in r["holds"]) and len(r["holds"]) != 1]
	rows.append(("each radar alone in its region", not crowded, f"{crowded}"))
	return rows


CHECKS = {"nodes": check_nodes, "mesh": check_mesh, "muzzles": check_muzzles, "clear": check_clear, "arrays": check_arrays, "regions": check_regions}


def seams(triangles, after, level):
	# Her skin ahead of `after` and lower than `level`: the edges no two of its faces share, the pieces it falls into, and each shared edge's
	# turn in degrees beside its middle
	t = triangles[(triangles[:, :, 0].max(1) > after) & (triangles[:, :, 1].min(1) < level)].astype(float)
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	size = np.linalg.norm(n, axis=1)
	corner = np.unique(t.reshape(-1, 3).round(3), axis=0, return_inverse=True)[1].reshape(-1, 3)
	real = (corner[:, 0] != corner[:, 1]) & (corner[:, 1] != corner[:, 2]) & (corner[:, 2] != corner[:, 0]) & (size > 0)
	t, n, corner = t[real], n[real] / size[real, None], corner[real]
	ends = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
	edges, face = np.sort(np.concatenate([corner[:, [0, 1]], corner[:, [1, 2]], corner[:, [2, 0]]]), 1), np.tile(np.arange(len(t)), 3)
	order = np.lexsort(edges.T)
	ends, edges, face = ends[order], edges[order], face[order]
	inside = (ends[:, :, 0] > after).all(1) & (ends[:, :, 1] < level).all(1)
	same = (edges[1:] == edges[:-1]).all(1)
	alone = np.r_[True, ~same] & np.r_[~same, True] & inside
	pair = np.flatnonzero(same & inside[1:])
	turn = np.degrees(np.arccos(np.clip((n[face[pair]] * n[face[pair + 1]]).sum(1), -1, 1)))
	mine = np.unique(face[inside])
	piece = np.arange(len(t))
	while True:   # each face takes the lowest number among those it shares an edge with
		low = np.minimum(piece[face[pair]], piece[face[pair + 1]])
		new = piece.copy()
		np.minimum.at(new, face[pair], low)
		np.minimum.at(new, face[pair + 1], low)
		new = new[new]
		if (new == piece).all():
			break
		piece = new
	return ends[alone].mean(1), len(np.unique(piece[mine])), turn, ends[pair].mean(1)


def displaced(triangles, step=2.0, deep=0.2):
	# The water she displaces with the sea at 0, cubic metres: her sections every `step`, each as wide at a depth as her own skin stands off her
	# middle line there, so that what hangs outside it (shafts, rudders, keels) counts for nothing
	wet = triangles[triangles[:, :, 1].min(1) < 0].astype(float)
	low, high = wet[:, :, 0].min(1), wet[:, :, 0].max(1)
	depths, areas = np.arange(-deep / 2, wet[:, :, 1].min(), -deep), []
	stations = np.arange(low.min() + step / 2, high.max(), step)
	for x in stations + 0.0037:
		t = wet[(low < x) & (high > x)]
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		d = t[:, :, 0] - x
		ends, count = np.zeros((len(t), 2, 2)), np.zeros(len(t), int)
		for i, j in ((0, 1), (1, 2), (2, 0)):
			over = np.flatnonzero(d[:, i] * d[:, j] < 0)
			share = (d[over, i] / (d[over, i] - d[over, j]))[:, None]
			ends[over, count[over]] = t[over, i, 1:] + (t[over, j, 1:] - t[over, i, 1:]) * share
			count[over] += 1
		area = 0.0
		for y in depths + 0.0013:
			for side in (1, -1):
				p, q = ends[:, 0] * (1, side), ends[:, 1] * (1, side)
				over = np.flatnonzero((count == 2) & ((p[:, 0] - y) * (q[:, 0] - y) < 0))
				off = p[over, 1] + (q[over, 1] - p[over, 1]) * (y - p[over, 0]) / (q[over, 0] - p[over, 0])
				out = n[over, 2] * side
				off, out = off[off > 0], out[off > 0]
				if len(off) and out[off.argmin()] > 0:
					area += off.min() * deep
		areas.append(area)
	return sum(areas) * step


def check_bow(s, after, level, bulb, tonnes):
	# Under the water ahead of `after`: her hull and her bulb are one skin, closed, that turns smoothly; the bulb itself, ahead of `bulb`, is round;
	# and she displaces what is published of her. A bulb made as a body of its own and pushed into the hull passes every other check here
	hull, rows = s.parts["hull"], []
	alone, pieces, turn, at = seams(hull, after, level)
	rows.append(("her bow and bulb are one closed skin", len(turn) > 1000 and pieces == 1 and not len(alone), f"{len(turn)} edges, {pieces} pieces, {len(alone)} edges open: {alone[:3].round(1).tolist()}"))
	worst = turn.argmax() if len(turn) else None
	rows.append(("no crease in it", len(turn) > 1000 and turn.max() < 45, "nothing there" if worst is None else f"the sharpest turns {turn[worst]:.0f} degrees at {at[worst].round(1).tolist()}"))
	nose = turn[at[:, 0] > bulb]
	rows.append(("her bulb round", len(nose) > 400 and nose.max() < 15, f"{len(nose)} edges, the sharpest turns {nose.max() if len(nose) else 180:.0f} degrees"))
	weight = displaced(hull) * 1.025
	rows.append(("she displaces what is published", tonnes[0] <= weight <= tonnes[1], f"{weight:.0f} t, {tonnes[0]} to {tonnes[1]}"))
	return rows


def broken(model, sheet, level):
	# Lower than `level`, the edges two faces of a sheet share where the shading breaks, their corners' normals more than 3 degrees apart: each one's
	# middle, length and the faces' own turn in degrees; and how many edges were looked at
	faces = [(t, n) for mesh, normals in zip(model.meshes, model.normals) for (t, material), n in zip(mesh, normals) if material == sheet]
	t, n = (np.concatenate(p) for p in zip(*faces))
	low = t[:, :, 1].max(1) < level
	t, n = t[low], n[low]
	flat = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	flat /= np.maximum(np.linalg.norm(flat, axis=1), 1e-12)[:, None]
	corner = np.unique(t.reshape(-1, 3).round(3), axis=0, return_inverse=True)[1].reshape(-1, 3)
	ends = np.concatenate([np.stack([np.full(len(t), a), np.full(len(t), b)], 1) for a, b in ((0, 1), (1, 2), (2, 0))])
	face = np.tile(np.arange(len(t)), 3)
	over = corner[face, ends[:, 0]] > corner[face, ends[:, 1]]
	ends[over] = ends[over][:, ::-1]
	edge = np.stack([corner[face, ends[:, 0]], corner[face, ends[:, 1]]], 1)
	order = np.lexsort(edge.T)
	same = np.flatnonzero((edge[order][1:] == edge[order][:-1]).all(1))
	i, j = order[same], order[same + 1]
	between = lambda a, b: np.degrees(np.arccos(np.clip((a * b).sum(-1), -1, 1)))
	split = np.maximum(*(between(n[face[i], ends[i, k]], n[face[j], ends[j, k]]) for k in (0, 1))) > 3
	a, b = (t[face[i], ends[i, k]] for k in (0, 1))
	return ((a + b) / 2)[split], np.linalg.norm(a - b, axis=1)[split], between(flat[face[i]], flat[face[j]])[split], len(i)


def pictures(path):
	# Each sheet's colour picture as the built model holds it, by its material
	data = Path(path).read_bytes()
	length = struct.unpack_from("<I", data, 12)[0]
	document, out = json.loads(data[20:20 + length]), {}
	for material in document["materials"]:
		texture = material.get("pbrMetallicRoughness", {}).get("baseColorTexture")
		if texture:
			view = document["bufferViews"][document["images"][document["textures"][texture["index"]]["source"]]["bufferView"]]
			start = 28 + length + view.get("byteOffset", 0)
			out[material["name"]] = np.asarray(Image.open(io.BytesIO(data[start:start + view["byteLength"]])).convert("RGB"))
	return out


def patches(model, sheet, size):
	# The island each texel of a sheet belongs to, -1 for none, and by island the node it is on. Triangles are of one island if they share a corner both
	# on the sheet and on the ship
	import sheets
	names = {n["mesh"]: n["name"] for n in model.nodes}
	mine = [(t, uv, [names.get(i)] * len(t)) for i, (mesh, uvs) in enumerate(zip(model.meshes, model.uvs)) for (t, material), uv in zip(mesh, uvs) if material == sheet]
	soup = sheets.Soup()
	soup.places, soup.uv, node = (np.concatenate(p) for p in zip(*mine))
	soup.wears = [sheet] * len(soup.uv)
	corner = np.unique(np.round(np.concatenate([soup.places * 1e3, soup.uv * 1e6], 2).reshape(-1, 5)).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1, 3)
	label = np.arange(corner.max() + 1)
	while True:
		new = label.copy()
		np.minimum.at(new, corner.reshape(-1), np.repeat(label[corner].min(1), 3))
		new = new[new]
		if (new == label).all():
			break
		label = new
	_, first, soup.island = np.unique(label[corner[:, 0]], return_index=True, return_inverse=True)
	face = sheets.raster(soup, sheet, size)[1]
	return np.where(face >= 0, soup.island[face], -1), node[first]


def bled(island, picture, by=8):
	# A sheet drawn `by` times smaller, each texel the mean of those it covers: for every island in every such texel, how far that mean lies from the
	# island's own paint there (levels of 255), how many of its texels it takes in, and which island it is
	high, wide = (n // by for n in island.shape)
	light = (picture[:high * by, :wide * by] / 255).astype(np.float32) ** 2.2
	whole = light.reshape(high, by, wide, by, 3).mean((1, 3)).reshape(-1, 3)
	y, x = np.nonzero(island[:high * by, :wide * by] >= 0)
	box = (y // by) * wide + x // by
	_, first, k, size = np.unique(box.astype(np.int64) * (int(island.max()) + 1) + island[y, x], return_index=True, return_inverse=True, return_counts=True)
	own = np.stack([np.bincount(k, light[y, x, i], len(size)) for i in range(3)], 1) / size[:, None]
	return np.abs(whole[box[first]] ** (1 / 2.2) - own ** (1 / 2.2)).max(1) * 255, size, island[y[first], x[first]]


def check_bleed(s, pictures, most, striped=()):
	# No paint runs into another as a sheet is drawn small, from far off: a red island packed beside a grey one showed a pale line down every join of
	# the red. most: by sheet the share of it that may be more than 40 levels off its own paint at an eighth of its size. striped: the nodes left out,
	# whose own stripes are fine enough to run together
	rows = []
	for sheet, share in most.items():
		island, node = patches(s.model, sheet, pictures[sheet].shape[1::-1])
		off, size, mine = bled(island, pictures[sheet])
		plain = ~np.isin(node[mine], striped)
		found = size[plain & (off > 40)].sum() / size[plain].sum()
		rows.append((f"{sheet}: its paints keep apart drawn small", found <= share, f"{found:.2%} of it more than 40 levels off, {share:.2%} allowed"))
	return rows


def run(ship, checks, names):
	# The rows printed, and whether any failed
	failed = 0
	for name in names or checks:
		for what, good, told in checks[name](ship):
			failed += not good
			print(f"{'ok  ' if good else 'FAIL'} {name}: {what}: {told}", flush=True)
	print(f"{failed} failed")
	return 1 if failed else 0
