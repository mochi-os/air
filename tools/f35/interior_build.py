# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the F-35's detailed cockpit (interior.py) as the game reads one (web/src/game/cockpit.ts): a skinned mesh for each material, every
# control a bone at its hinge, laid on sheets, shaded (occlude.py, which runs Blender) and painted, with its points file beside it.
#
# usage: python3 -B interior_build.py OUT.glb OUT.json [--draft] [--cache DIR] [--scratch DIR]
#   --draft: sheets a quarter of their size and no occlusion, for a look
import itertools, json, math, os, struct, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
sys.dont_write_bytecode = True
import numpy as np

import build
import flat
import interior
import interior_check
import paint
import seat
import shade
import sheets
from interior_look import depths

F = interior.F
FINISHES = {name: row for name, row in F["finishes"].items() if name != "about"}
SIZES = {"cockpit": (4096, 4096), "cockpit_shell": (4096, 4096), "cockpit_seat": (4096, 4096)}
MESHES = {"cockpit": "panels", "cockpit_shell": "panels_shell", "cockpit_seat": "panels_seat", "display": "screens", "lights": "lenses"}        # each material's mesh, as the game knows it
PLAIN = {"screen": "display", "lens": "lights"}
FLAT = {"display": ([0.004, 0.005, 0.007], 0.08, 0.0), "lights": ([0.1, 0.1, 0.095], 0.25, 0.0)}
SHEET = {"display": "cockpit", "sides": "cockpit", "middle": "cockpit", "consoles": "cockpit", "boxes": "cockpit", "stick": "cockpit", "throttle": "cockpit", "hood": "cockpit_shell", "canopy": "cockpit_shell", "shell": "cockpit_shell",
	"pedals": "cockpit_shell", "stowage": "cockpit_shell"}        # by region; the rest is the seat's
WEIGHT = {"dark": 0.5, "glassy": 0.7}        # a finish's share of its sheet's density
HEAD = ((0, 0, 0), (-6.0, 5.0, 0.5), (-6.0, -5.0, 0.5), (0.5, 5.0, -2.5), (0.5, -5.0, -2.5))        # where the head looks from, inches aft, to port and up of the design eye: what none of these sees gets few texels
THIN = 0.003        # metres across: a narrower island that is seen gets up to three times its sheet's density
LOPSIDED = 0.33        # the least sky a knob's darkest side sees against its lightest, of those that turn most of the way round
SLIVERS = {"cockpit": 0.004, "cockpit_shell": 0.03, "cockpit_seat": 0.01}        # the most of what is seen that may lie on islands under three texels of the shading across, whose neighbours show through as smudges
NEAR, UNSEEN = 22.0, 0.12        # a face this many inches from the eye has its sheet's full density; what a face no eye sees at rest gets of it
VARIANTS = {"hook_button": ["a", "c"], "conversion_button": ["b"]}        # what only some of the three have: the game slides the others' away by their `gone` joints
AROUND = ("stick_", "throttle_", "seat_")        # what a hand reaches round
REACH, SAMPLES = 1.6, 64
METRE = 1 / build.INCH


# --- paint ------------------------------------------------------------------------------------
WORN = {"black": 0.45, "grey": 0.4, "knob": 0.7, "key": 0.5, "grip": 0.45, "red": 0.6, "yellow": 0.5, "steel": 0.4, "hood": 0.2, "screw": 0.8, "white": 0.3, "pale": 0.4, "satin": 0.45, "fitting": 0.5, "tread": 0.9, "rubber": 0.15, "hose": 0.15}        # how far a finish's edges are rubbed
BARE = {"black": [0.11, 0.11, 0.109], "grey": [0.27, 0.275, 0.27], "knob": [0.12, 0.12, 0.122], "key": [0.1, 0.1, 0.1], "grip": [0.05, 0.05, 0.052], "red": [0.46, 0.13, 0.1], "yellow": [0.66, 0.5, 0.16],
	"steel": [0.42, 0.42, 0.41], "hood": [0.055, 0.055, 0.055], "screw": [0.3, 0.3, 0.29], "white": [0.45, 0.45, 0.43], "pale": [0.4, 0.4, 0.39], "satin": [0.13, 0.13, 0.13], "fitting": [0.27, 0.27, 0.265], "tread": [0.3, 0.3, 0.295], "rubber": [0.04, 0.04, 0.04], "hose": [0.12, 0.12, 0.12]}
# a finish's own grain: how wide its bumps are, in inches, how steep, and how far they lighten and darken it
GRAIN = {"black": (0.032, 0.035, 0.03), "grey": (0.032, 0.035, 0.02), "satin": (0.036, 0.025, 0.03), "hood": (0.045, 0.09, 0.06), "leather": (0.06, 0.16, 0.08), "rubber": (0.04, 0.07, 0.05), "grip": (0.034, 0.12, 0.05),
	"foam": (0.05, 0.14, 0.12), "hose": (0.05, 0.03, 0.03), "tread": (0.05, 0.12, 0.12), "fitting": (0.03, 0.03, 0.03), "red": (0.035, 0.03, 0.02), "yellow": (0.035, 0.03, 0.02), "knob": (0.03, 0.02, 0.02), "pale": (0.03, 0.02, 0.02), "key": (0.03, 0.03, 0.03)}
# cloth: the size of its cell across and along, in inches, how steep its threads stand, how dark it is between them
WOVEN = {"waffle": (0.19, 0.15, 0.55, 0.5), "webbing": (0.055, 0.075, 0.3, 0.35), "cloth": (0.05, 0.05, 0.3, 0.3), "mesh": (0.09, 0.09, 0.4, 0.45), "cord": (0.06, 0.06, 0.3, 0.3), "lilac": (0.05, 0.05, 0.25, 0.25)}
DUST = np.array([0.17, 0.16, 0.14], np.float32)


def creases(soup):
	# By triangle, which of its edges are sharp and stand out: where a hand or a boot rubs
	t = soup.places
	points, index = np.unique(np.round(t.reshape(-1, 3), 5), axis=0, return_inverse=True)
	index = index.reshape(-1, 3)
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
	middle, out = t.mean(1), np.zeros((len(t), 3), bool)
	a, b = index.reshape(-1), np.roll(index, -1, 1).reshape(-1)
	key = np.minimum(a, b).astype(np.int64) * len(points) + np.maximum(a, b)
	order = np.argsort(key, kind="stable")
	same = np.flatnonzero(key[order[1:]] == key[order[:-1]])
	i, j = order[same], order[same + 1]
	f, g = i // 3, j // 3
	sharp = ((n[f] * n[g]).sum(1) < math.cos(math.radians(32))) & (((middle[g] - middle[f]) * n[f]).sum(1) < 0)
	out.reshape(-1)[i[sharp]] = True
	out.reshape(-1)[j[sharp]] = True
	return out


def brushes(soup, sizes):
	names = sorted(set(soup.paint))
	number = np.array([names.index(f) for f in soup.paint])
	rows = {f: FINISHES.get(f, [[0.01, 0.01, 0.012], 0.12, 0.0]) for f in names}
	base = np.array([rows[f][0] for f in names], np.float32)
	rough_, metal_ = np.array([rows[f][1] for f in names], np.float32), np.array([rows[f][2] for f in names], np.float32)
	worn = np.array([WORN.get(f, 0.0) for f in names], np.float32)
	bare = np.array([BARE.get(f, rows[f][0]) for f in names], np.float32)
	edge = creases(soup)

	aims = np.array([seat.FORE, seat.PORT, seat.UP], float)        # cloth lies square to the seat

	def brush(y, x, t, where, normal, sky, texel):
		p, n = paint.inches(where), np.stack([-normal[:, 0], -normal[:, 2], normal[:, 1]], 1)
		k = number[t]
		colour, rough, metal, relief = base[k].copy(), rough_[k].copy(), metal_[k].copy(), np.zeros(len(t), np.float32)
		thread = np.clip(texel * METRE, 1e-4, None)        # inches a texel
		fine = paint.noise(p / 0.35, 22)
		colour *= (1 + 0.012 * paint.noise(p / 3.1, 21))[:, None]
		for name, (wide, steep, deep) in GRAIN.items():
			own = np.flatnonzero(k == names.index(name)) if name in names else []
			if len(own):
				show = np.clip(wide * 1.6 / thread[own] - 1, 0, 1)
				grain = 0.65 * paint.noise(p[own] / wide, 23) + 0.35 * paint.noise(p[own] / wide * 2.13, 26)
				relief[own] += show * grain * steep * wide / METRE / 2
				colour[own] *= (1 + show * deep * grain)[:, None]
				rough[own] += 0.03 * grain * show
		# cloth and netting: threads both ways, square to the seat, on whichever plane the face lies nearest; carbon fibre: its twill
		q, facing = p @ aims.T, np.abs(n @ aims.T).argmax(1)
		a, b = np.where(facing == 1, q[:, 0], q[:, 1]), np.where(facing == 2, q[:, 0], q[:, 2])
		for name, (across, along, steep, deep) in WOVEN.items():
			own = np.flatnonzero(k == names.index(name)) if name in names else []
			if len(own):
				show = np.clip(across / thread[own] / 2 - 1, 0, 1)
				u, v = a[own] / across, b[own] / along
				if name == "waffle":        # square hollows between raised ribs
					lay = np.maximum(np.abs(np.cos(np.pi * u)), np.abs(np.cos(np.pi * v))) ** 3
				else:        # over and under
					over = (np.floor(u) + np.floor(v)) % 2 == 0
					lay = np.where(over, np.abs(np.sin(np.pi * u)), np.abs(np.sin(np.pi * v))) ** 0.7
				colour[own] *= (1 + show * deep * (1.5 * lay - 1))[:, None]
				relief[own] += show * lay * steep * across / METRE / 4
		if "carbon" in names:
			own = np.flatnonzero(k == names.index("carbon"))
			i, j = np.floor(a[own] / 0.08), np.floor(b[own] / 0.08)
			show = np.clip(0.08 / thread[own] / 2 - 0.6, 0, 1)
			colour[own] *= (1 + show * np.where((i + j) % 4 < 2, 0.3, -0.25))[:, None]
			rough[own] += show * np.where((i + j) % 4 < 2, -0.04, 0.04)
		# rubbed edges
		corners = soup.places[t]
		off = np.full(len(t), 1.0, np.float32)
		for e in range(3):
			has = np.flatnonzero(edge[t, e])
			if len(has):
				q, way = corners[has, e], corners[has, (e + 1) % 3] - corners[has, e]
				d = where[has] - q
				s = np.clip((d * way).sum(1) / np.maximum((way * way).sum(1), 1e-14), 0, 1)
				off[has] = np.minimum(off[has], np.linalg.norm(d - way * s[:, None], axis=1))
		width = np.maximum(0.012 + 0.014 * paint.noise(p / 0.5, 24), 0.002)
		rub = np.clip((width - off * METRE) / np.maximum(thread, 0.004) + 0.5, 0, 1) * np.clip(0.45 + 0.9 * paint.noise(p / 0.8, 25) + 0.4 * fine, 0, 1) * worn[k]
		colour += (bare[k] - colour) * rub[:, None]
		rough -= 0.12 * rub
		# dust, a little, where it lies: most in the corners the sky hardly reaches
		dust = np.clip(n[:, 2], 0, 1) ** 3 * (0.008 + 0.022 * (1 - sky) ** 2) * (1 + 0.2 * fine) * np.where(metal > 0.3, 0.4, 1)
		colour += (DUST - colour) * dust[:, None]
		rough += 0.3 * dust
		return np.clip(colour, 0, 1), np.clip(rough, 0.05, 1), np.clip(metal, 0, 1), relief
	return {name: lambda: brush for name in sizes}


# --- the mesh ---------------------------------------------------------------------------------
def gather(m):
	# Every triangle at rest, turned over into the engine's axes, under its bone
	soup = sheets.Soup()
	soup.nodes["fixed"] = None, (0.0, 0.0, 0.0)

	def enter(name):
		if name not in soup.nodes:
			parent = m.joints[name]["parent"] or "fixed"
			enter(parent)
			soup.nodes[name] = parent, tuple(build.engine(m.joints[name]["place"]).tolist())
	for name in sorted(m.joints):
		enter(name)
	placed, soup.region = [], []
	for node, items in m.nodes.items():
		if node not in soup.nodes:
			raise ValueError(f"{node}: shapes on no joint")
		for (t, finish), region in zip(items, m.regions[node]):
			q = np.round(build.engine(t)[:, ::-1], 6)
			if not np.isfinite(q).all():
				raise ValueError(f"{node}, {region}, {finish}: places that are not numbers")
			q = q[np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) > 1e-10]
			placed.append(q)
			soup.node += [node] * len(q)
			soup.paint += [finish] * len(q)
			soup.region += [region] * len(q)
			soup.wears += [PLAIN.get(finish) or SHEET.get(region, "cockpit_seat")] * len(q)
	soup.places = np.concatenate(placed)
	soup.smooth = [float(np.cos(np.radians(32)))] * len(soup.node)
	soup.normals = sheets.normals(soup)
	return soup


def turning(document):
	# The knobs a hand turns either way, through more than a quarter turn: {name: (axis, from, to)}. A guard and a crank, which stand
	# at one end of their travel, are not
	found = {}
	for name, joint in document["joints"].items():
		if joint["motion"] == "rotate" and not joint.get("flown"):
			angles = [a for _, a in joint["keys"]]
			if min(angles) < -0.5 and max(angles) > 0.5 and np.ptp(angles) > np.radians(95):
				found[name] = joint["axis"], min(angles), max(angles)
	return found


def lopsided(soup, sky, turns):
	# How much less sky the darkest eighth of each turning knob's side is painted to see than its lightest: {name: share}. Shaded as it
	# stands at rest, a knob's underside is black, and turns up to the light with it
	found, node = {}, np.array(soup.node)
	for name, (axis, _, _) in turns.items():
		axis, mine = np.array(axis) / np.linalg.norm(axis), np.flatnonzero((node == name) & np.isin(soup.wears, list(sky)))
		t = soup.places[mine]
		normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		size = np.linalg.norm(normal, axis=1)
		side = np.abs(normal @ axis) < 0.5 * size
		mine, size, out = mine[side], size[side], t[side].mean(1) - np.array(soup.nodes[name][1])
		across = np.cross(axis, [0, 0, 1.0])
		sector = (np.arctan2(out @ np.cross(axis, across), out @ across) / (2 * np.pi) * 8 % 8).astype(int)
		seen = np.empty(len(mine))
		for sheet in sky:
			some = np.array([soup.wears[i] == sheet for i in mine])
			high, wide = sky[sheet].shape[:2]
			at = np.clip(soup.uv[mine[some]].mean(1) * [wide, high], 0, [wide - 1, high - 1]).astype(int)
			seen[some] = sky[sheet][at[:, 1], at[:, 0]]
		total = np.bincount(sector, seen * size, 8) / np.maximum(np.bincount(sector, size, 8), 1e-12)
		found[name] = float(total.min() / total.max())
	return found


def regard(soup, size=420, workers=4):
	# How near each triangle comes to an eye that sees it at rest, inches: infinite where none does. A face shows only from its front
	t = np.stack([paint.inches(soup.places[:, k]) for k in range(3)], 1)[:, ::-1]
	mix = np.array([[1, 1, 1], [8, 1, 1], [1, 8, 1], [1, 1, 8], [5, 5, 1], [1, 5, 5], [5, 1, 5]], float)
	mix /= mix.sum(1)[:, None]
	normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	views = [(np.array(F["eye"]["at"], float) + h, side) for h in HEAD for side in interior_check.FACES.values()]

	def look(some):
		best = np.full(len(t), np.inf)
		for eye, (yaw, pitch) in some:
			project, way = interior_check.around(eye, yaw, pitch, size)
			mine = np.flatnonzero((normal * (eye - t[:, 0])).sum(1) > 0)
			near = depths(interior_check.halved(interior_check.cut(t[mine], eye, way(size / 2 - 0.5, size / 2 - 0.5)), project, size), project, (size, size))
			points = np.einsum("wk,tkc->twc", mix, t[mine])
			uv, deep = project(points.reshape(-1, 3))
			x, y = np.nan_to_num(np.floor(uv), nan=-1, posinf=-1, neginf=-1).clip(-1, size).astype(int).T
			on = (deep > 0.5) & (x >= 0) & (y >= 0) & (x < size) & (y < size)
			on[on] = near[y[on], x[on]] > deep[on] - np.maximum(0.12, 0.02 * deep[on])
			far = np.where(on, np.linalg.norm(points.reshape(-1, 3) - eye, axis=1), np.inf).reshape(-1, len(mix)).min(1)
			best[mine] = np.minimum(best[mine], far)
		return best
	with tempfile.TemporaryDirectory() as folder:
		kids = []
		for k in range(workers):
			kid = os.fork()
			if kid == 0:
				try:
					np.save(os.path.join(folder, f"{k}.npy"), look(views[k::workers]))
					os._exit(0)
				finally:
					os._exit(1)
			kids.append(kid)
		if any([os.waitpid(kid, 0)[1] for kid in kids]):
			raise RuntimeError("a look round the cockpit failed")
		return np.min([np.load(os.path.join(folder, f"{k}.npy")) for k in range(workers)], 0)


def meet(a, b, slack=2e-5):
	# Whether any triangle (n, 3, 2) of one lot covers any of another by more than a sliver
	low, high = b.min(1), b.max(1)
	for t in a:
		near = b[((low < t.max(0) - slack) & (high > t.min(0) + slack)).all(1)]
		if not len(near):
			continue
		apart = np.zeros(len(near), bool)
		for some, other in ((np.broadcast_to(t, near.shape), near), (near, np.broadcast_to(t, near.shape))):
			edge = np.roll(some, -1, 1) - some
			out = np.stack([edge[..., 1], -edge[..., 0]], -1)
			out /= np.maximum(np.linalg.norm(out, axis=2), 1e-12)[..., None]
			own, far = np.einsum("nkc,nvc->nkv", out, some), np.einsum("nkc,nvc->nkv", out, other)
			apart |= ((own.max(2) <= far.min(2) + slack) | (far.max(2) <= own.min(2) + slack)).any(1)
		if not apart.all():
			return True
	return False


def unrolled(soup, index, corners, boxes, piece, texel=4e-4, slack=3e-4):
	# Islands that share an edge laid edge to edge, as a skin unrolls: a knob's side, cut wherever it turns 50 degrees, would lie on dozens of
	# slivers two or three texels wide, whose neighbours on the sheet show through them. The longest edges first; a piece is only moved and
	# turned, never bent, so it joins where the edges fall together within `slack` (metres), it covers nothing, and the sheet loses no room. (The painter counts the texels along such a joint
	# as claimed twice: by the same place on either side of it)
	corner = sheets.welded(soup)
	along, back = {}, np.linalg.norm(np.roll(soup.places, -1, 1) - soup.places, axis=2)
	for f, k in zip(*np.nonzero(np.repeat((index >= 0)[:, None], 3, 1))):
		along.setdefault((int(corner[f, k]), int(corner[f, (k + 1) % 3])), []).append((int(f), int(k)))
	seams = {}
	for (a, b), here in along.items():
		there = along.get((b, a), ())
		if len(here) == 1 and len(there) == 1:
			(f, k), (g, l) = here[0], there[0]
			i, j = int(index[f]), int(index[g])
			if i < j and (soup.node[f], soup.paint[f], soup.wears[f], piece[f]) == (soup.node[g], soup.paint[g], soup.wears[g], piece[g]):
				seams.setdefault((i, j), []).append((f, k, g, l))
	order = np.argsort(index, kind="stable")
	order = order[np.searchsorted(index[order], 0):]
	bounds = np.searchsorted(index[order], np.arange(len(boxes) + 1))
	lot, owner = {i: order[bounds[i]:bounds[i + 1]] for i in range(len(boxes))}, np.arange(len(boxes))
	corners, boxes = corners.copy(), {i: b for i, b in enumerate(boxes)}
	room = lambda box: (box[0] + 4 * texel) * (box[1] + 4 * texel)

	def squared(q):        # turned to its smallest box
		flat = q.reshape(-1, 2)
		best = None
		for angle in np.radians(np.arange(0, 90, 3)):
			c, s = np.cos(angle), np.sin(angle)
			p = flat @ np.array([[c, -s], [s, c]])
			size = p.max(0) - p.min(0)
			if best is None or size.prod() < best[0] * 0.999:
				best = size.prod(), p - p.min(0), size
		return best[1].reshape(q.shape), best[2]
	waiting = sorted(seams.items(), key=lambda s: (-round(sum(back[f, k] for f, k, _, _ in s[1]), 6), s[0]))
	while waiting:        # again while any joined, since two short seams may have become one long one
		joined, later = 0, []
		for (i, j), seam in waiting:
			one, two = owner[i], owner[j]
			if one == two:
				continue
			if len(lot[one]) < len(lot[two]):
				one, two, seam = two, one, [(g, l, f, k) for f, k, g, l in seam]
			at = np.array([p for f, k, _, _ in seam for p in (corners[f, k], corners[f, (k + 1) % 3])])
			of = np.array([p for _, _, g, l in seam for p in (corners[g, (l + 1) % 3], corners[g, l])])
			a, b = at - at.mean(0), of - of.mean(0)
			turn = np.arctan2((b[:, 0] * a[:, 1] - b[:, 1] * a[:, 0]).sum(), (a * b).sum())
			c, s = np.cos(turn), np.sin(turn)
			spin = np.array([[c, s], [-s, c]])
			if np.abs(b @ spin - a).max() > slack:
				continue
			moved = (corners[lot[two]] - of.mean(0)) @ spin + at.mean(0)
			whole, size = squared(np.concatenate([corners[lot[one]], moved]))
			if room(size) > 1.1 * (room(boxes[one]) + room(boxes[two])):
				later.append(((i, j), seam if owner[i] == one else [(g, l, f, k) for f, k, g, l in seam]))
				continue
			if meet(moved, corners[lot[one]], slack / 3):
				continue
			lot[one] = np.concatenate([lot[one], lot[two]])
			corners[lot[one]], boxes[one] = whole, size
			owner[owner == two] = one
			del lot[two], boxes[two]
			joined += 1
		waiting = later if joined else []
	number = np.full(len(owner), -1)
	number[sorted(lot)] = np.arange(len(lot))
	out = index.copy()
	out[index >= 0] = number[owner[index[index >= 0]]]
	return out, corners, np.array([boxes[i] for i in sorted(lot)]), len(lot)


def lay(soup, sizes):
	near_, wears = regard(soup), np.array(soup.wears)
	size_ = np.linalg.norm(np.cross(soup.places[:, 1] - soup.places[:, 0], soup.places[:, 2] - soup.places[:, 0]), axis=1) / 2 * METRE**2
	hidden = np.isinf(near_) & (size_ > 0.05)        # what is large and never seen parts from what is, so as not to share its texels
	piece = [2 * hash_(r) + int(h) for r, h in zip(soup.region, hidden)]
	soup.island, count = sheets.islands(soup, sizes, piece)
	corners, boxes = sheets.spread(soup, soup.island, count)
	soup.island, corners, boxes, count = unrolled(soup, soup.island, corners, boxes, piece)
	soup.uv = np.zeros((len(soup.node), 3, 2))
	weight, near = np.ones(count), np.full(count, np.inf)
	on = soup.island >= 0
	np.minimum.at(near, soup.island[on], near_[on])
	for island, face in zip(*np.unique(soup.island, return_index=True)):
		if island >= 0:
			weight[island] = WEIGHT.get(soup.paint[face], 1.0) * (np.clip(NEAR / near[island], 0.45, 1.5) if np.isfinite(near[island]) else UNSEEN)
			if np.isfinite(near[island]):        # a strip narrower than a few texels of the shading would take on its neighbours'
				weight[island] *= np.clip(THIN / max(boxes[island].min(), 1e-6), 1, 3)
	print(f"{np.isfinite(near).sum()} of {count} islands seen from the head's travel", flush=True)
	texel = np.ones(len(soup.node), np.float32)
	for name, size in sizes.items():
		faces = np.flatnonzero(wears == name)
		mine = np.unique(soup.island[faces])
		soup.uv[faces], scale, cover = sheets.laid(corners, boxes, soup.island, mine, faces, weight, size[0])
		texel[faces] = 1 / (scale * weight[soup.island[faces]])
		seen = np.isfinite(near_[faces])
		across = (boxes.min(1) * weight * scale / 2)[soup.island[faces][seen]]        # texels of the shading, which is half the paint's size
		slivers = size_[faces][seen][across < 3].sum() / size_[faces][seen].sum()
		print(f"{name}: {len(faces)} triangles in {len(mine)} islands, {1000 / scale:.2f} mm a texel, {cover:.0%} covered; {slivers:.2%} of what is seen lies on islands under 3 texels of shading across", flush=True)
		if size == SIZES[name] and slivers > SLIVERS[name]:        # (a draft's sheets are a quarter of the size)
			raise SystemExit(f"{name}: too much of it on slivers, {slivers:.2%} against {SLIVERS[name]:.2%}")
	return texel


def hash_(region):
	return sorted({*SHEET, "seat", "trim"}).index(region)


def write(soup, pictures, path):
	# glTF binary: a mesh a material, all on one skin, the bones unturned at rest
	document = {"asset": {"version": "2.0", "generator": "apps/air/tools/f35/interior_build.py"}, "scene": 0, "scenes": [{"name": "f35-cockpit", "nodes": [0]}], "nodes": [{"name": "cockpit", "children": []}], "meshes": [], "materials": [],
		"accessors": [], "bufferViews": [], "buffers": [{}], "images": [], "textures": [], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]}
	data = bytearray()

	def view(raw, target=None):
		data.extend(b"\0" * (-len(data) % 4))
		document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), **({"target": target} if target else {})})
		data.extend(raw)
		return len(document["bufferViews"]) - 1

	def accessor(array, kind, target=None, bounds=False):
		component = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123, np.dtype(np.uint8): 5121}[array.dtype]
		entry = {"bufferView": view(array.tobytes(), target), "componentType": component, "count": len(array), "type": kind}
		if bounds:
			entry.update(min=array.min(0).tolist(), max=array.max(0).tolist())
		document["accessors"].append(entry)
		return len(document["accessors"]) - 1

	bones = list(soup.nodes)
	if len(bones) > 255:
		raise ValueError(f"{len(bones)} bones: more than a byte numbers")
	for name in bones:
		parent, hinge = soup.nodes[name]
		above = soup.nodes[parent][1] if parent else (0, 0, 0)
		document["nodes"].append({"name": name, "translation": [round(a - b, 6) + 0.0 for a, b in zip(hinge, above)]})
	for i, name in enumerate(bones):
		parent = soup.nodes[name][0]
		document["nodes"][bones.index(parent) + 1 if parent else 0].setdefault("children", []).append(i + 1)
	bind = np.tile(np.eye(4, dtype=np.float32).reshape(-1), (len(bones), 1))
	bind[:, 12:15] = -np.array([soup.nodes[name][1] for name in bones], np.float32)
	document["skins"] = [{"name": "cockpit", "inverseBindMatrices": accessor(bind, "MAT4"), "joints": [i + 1 for i in range(len(bones))], "skeleton": 1}]
	bone, wears = np.array([bones.index(n) for n in soup.node]), np.array(soup.wears)
	for sheet, mesh in MESHES.items():
		mine = np.flatnonzero(wears == sheet)
		if not len(mine):
			raise ValueError(f"nothing wears {sheet}")
		if sheet in pictures:
			textures = []
			for kind, file in zip(("", "_surface", "_normal"), pictures[sheet]):
				document["images"].append({"name": f"{sheet}{kind}", "mimeType": "image/jpeg", "bufferView": view(open(file, "rb").read())})
				document["textures"].append({"sampler": 0, "source": len(document["images"]) - 1})
				textures.append(len(document["textures"]) - 1)
			look = {"name": sheet, "pbrMetallicRoughness": {"baseColorTexture": {"index": textures[0]}, "metallicRoughnessTexture": {"index": textures[1]}}, "occlusionTexture": {"index": textures[1]}, "normalTexture": {"index": textures[2]}}
		else:
			tone, rough, metal = FLAT[sheet]
			look = {"name": sheet, "pbrMetallicRoughness": {"baseColorFactor": [*tone, 1.0], "metallicFactor": metal, "roughnessFactor": rough}}
		document["materials"].append(look)
		corners = np.concatenate([soup.places[mine].reshape(-1, 3), np.round(soup.normals[mine].reshape(-1, 3), 4), soup.uv[mine].reshape(-1, 2), np.repeat(bone[mine], 3)[:, None]], 1).astype(np.float32) + 0.0
		points, index = np.unique(corners, axis=0, return_inverse=True)
		n = points[:, 3:6] / np.maximum(np.linalg.norm(points[:, 3:6], axis=1), 1e-9)[:, None]
		joints, weights = np.zeros((len(points), 4), np.uint8), np.zeros((len(points), 4), np.float32)
		joints[:, 0], weights[:, 0] = points[:, 8], 1
		attributes = {"POSITION": accessor(points[:, :3].copy(), "VEC3", 34962, True), "NORMAL": accessor(n.astype(np.float32), "VEC3", 34962), "TEXCOORD_0": accessor(points[:, 6:8].copy(), "VEC2", 34962),
			"JOINTS_0": accessor(joints, "VEC4", 34962), "WEIGHTS_0": accessor(weights, "VEC4", 34962)}
		kind = np.uint16 if len(points) < 65536 else np.uint32
		document["meshes"].append({"name": mesh, "primitives": [{"attributes": attributes, "indices": accessor(index.reshape(-1).astype(kind), "SCALAR", 34963), "material": len(document["materials"]) - 1}]})
		document["nodes"][0]["children"].append(len(document["nodes"]))
		document["nodes"].append({"name": mesh, "mesh": len(document["meshes"]) - 1, "skin": 0})
	data.extend(b"\0" * (-len(data) % 4))
	document["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	with open(path, "wb") as f:
		f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x004E4942) + data)
	print(f"{path}: {len(soup.places)} triangles, {len(bones)} bones, {len(document['meshes'])} meshes, {os.path.getsize(path) / 1e6:.1f} MB", flush=True)


# --- the points file --------------------------------------------------------------------------
class Points:
	# What the game reads of the cockpit, each place in its joint's frame or, on none, the engine's own
	def __init__(self, m):
		self.m = m

	def place(self, p, joint=None):
		p = build.engine(p) - (build.engine(self.m.joints[joint]["place"]) if joint in self.m.joints else 0)
		return [round(float(v), 5) + 0.0 for v in p]

	@staticmethod
	def heading(v):
		return [round(float(x), 5) + 0.0 for x in (-v[0], v[2], -v[1])]

	def joints(self):
		out = {}
		for name, j in sorted(self.m.joints.items()):
			slide, a = j["motion"] == "slide", j["axis"]
			keys = [[round(float(v), 5) + 0.0, round(float(k) * (build.INCH if slide else 1), 6) + 0.0] for v, k in j["keys"]]
			if any(b <= a_ for (a_, _), (b, _) in zip(keys, keys[1:])):
				raise ValueError(f"{name}: its keys do not climb: {keys}")
			if not min(k for _, k in keys) <= 0 <= max(k for _, k in keys):
				raise ValueError(f"{name}: it is never where it is drawn: {keys}")
			how = {k: v for k, v in j["how"].items() if v is not None}
			if "positions" in how and [a_ for a_, _ in keys] != list(range(how["positions"])):
				raise ValueError(f"{name}: {how['positions']} positions, keys at {[a_ for a_, _ in keys]}")
			# the measuring frame is left-handed and the engine's right-handed, so an axis turned about goes over reversed
			axis = self.heading(a) if slide else [-v + 0.0 for v in self.heading(a)]
			out[name] = {"motion": j["motion"], "axis": axis, "drive": j["drive"], "keys": keys, "parent": j["parent"] or "fixed"} | how
		drives = {j["drive"] for j in out.values()}
		for name, j in out.items():
			if "holds" in j and j["holds"]["drive"] not in drives:
				raise ValueError(f"{name} holds {j['holds']['drive']}, which nothing drives")
		return out

	def grips(self):
		out = {name: {"centre": self.place(middle, name), "radius": round(radius * build.INCH, 5)} for name, (middle, radius) in sorted(self.m.grips.items())}
		sizes = sized([g["radius"] for g in out.values()])
		for g in out.values():
			g["size"] = next(k for k, v in sizes.items() if v["bound"] is None or g["radius"] <= v["bound"])
		return out, sizes

	def legends(self):
		with open(os.path.join(HERE, "..", "..", "web", "src", "assets", "ms33558.json")) as f:
			face = set(json.load(f)["glyphs"])
		out = []
		for row in self.m.legends:
			lost = set(row["text"].upper()) - face
			if lost:
				raise ValueError(f"legend {row['text']!r}: the face has no {sorted(lost)}")
			joint = row["joint"] if row["joint"] in self.m.joints else None
			new = {"text": row["text"], "at": self.place(row["at"], joint), "right": self.heading(row["right"]), "up": self.heading(row["up"]), "height": round(row["height"] * build.INCH, 5), "group": row["group"], "joint": joint or "fixed"}
			new |= {k: row[k] for k in ("lamp", "colour") if row.get(k)}
			if "strokes" in row:
				new["strokes"] = [[[round(float(v), 4) for v in p] for p in line] for line in row["strokes"]]
			out.append(new)
		return out

	def document(self):
		m = self.m
		grips, sizes = self.grips()
		lamps = {n: {"at": self.place(l["at"], l["joint"]), "normal": self.heading(l["normal"]), "right": self.heading(l["right"]), "up": self.heading(l["up"]), "size": [round(v * build.INCH, 5) for v in l["size"]], "colour": l["colour"], "joint": l["joint"] if l["joint"] in m.joints else "fixed",
			**({"outline": [[round(float(v) * build.INCH, 5) for v in p] for p in l["outline"]]} if "outline" in l else {})} for n, l in sorted(m.lamps.items())}
		return {
			"frame": {"origin": {"station": build.ORIGIN, "height": 0.0, "lateral": 0.0, "about": "the F-35A's own (build.py), inches aft of the radome's tip and up from it; the cockpit stands as far aft of the tip in all three"}},
			"joints": self.joints(),
			"cockpit": {
				"eye": self.place(F["eye"]["at"]), "around": [n for n in sorted(m.joints) if n.startswith(AROUND)], "grips": grips, "sizes": sizes, "legends": self.legends(),
				"screens": {n: [self.place(p) for p in c] for n, c in sorted(m.screens.items())}, "soft": {}, "dials": {}, "lamps": lamps, "mirrors": [], "combiner": [], "camera": [], "window": [], "variants": VARIANTS,
			},
		}


def sized(radii):
	# The rings the pointer shows, in three sizes: each holds the largest grip of its group, the groups cut where the rings sit closest round
	# their grips, and only where one grip is a twentieth larger than the next (as the other cockpits' are)
	steps = sorted(set(radii))
	cuts = [i for i in range(1, len(steps)) if steps[i] >= steps[i - 1] * 1.05]

	def spread(chosen):
		rings = [steps[i - 1] for i in (*chosen, len(steps))]
		return sum(math.log(next(r for r in rings if g <= r) / g) for g in sorted(radii))
	chosen = min(itertools.combinations(cuts, min(2, len(cuts))), key=spread)
	bounds = [round(math.sqrt(steps[i - 1] * steps[i]), 5) for i in chosen] + [None]
	return {name: {"radius": steps[i - 1], "bound": b} for name, i, b in zip(("small", "medium", "large")[-len(bounds):], (*chosen, len(steps)), bounds)}


def main():
	args, options = list(sys.argv[1:]), {}
	for name in ("--cache", "--scratch"):
		if name in args:
			options[name] = args.pop(args.index(name) + 1)
			args.remove(name)
			os.makedirs(options[name], exist_ok=True)
	draft = "--draft" in args
	args = [a for a in args if a != "--draft"]
	began = time.time()
	tell = lambda what: print(f"{time.time() - began:.0f} s: {what}", flush=True)
	for path in args:
		if os.path.exists(path):
			os.remove(path)
	m = interior.assemble()
	unknown = {f for some in m.nodes.values() for _, f in some} - {*FINISHES, *PLAIN, "glassy"}
	if unknown:
		raise SystemExit(f"finishes without a colour: {sorted(unknown)}")
	for name in VARIANTS:
		if f"{name}_gone" not in m.joints:
			raise SystemExit(f"{name} is not on every F-35 and nothing takes it away")
	document = Points(m).document()
	soup = gather(m)
	tell(f"{len(soup.node)} triangles on {len(soup.nodes)} bones")
	sizes = {n: (w // 4, h // 4) if draft else (w, h) for n, (w, h) in SIZES.items()}
	texel = lay(soup, sizes)
	tell("laid on their sheets")
	sky = None
	if not draft:
		turns = turning(document)
		key, bake = shade.occlusion(soup, sizes, np.array(soup.node) != "fixed", REACH, SAMPLES, options.get("--scratch"), {n: (soup.nodes[n][1], *turn) for n, turn in turns.items()})
		sky = sheets.kept(options.get("--cache"), "interior-occlusion", key, bake)
		dark = {n: s for n, s in lopsided(soup, sky, turns).items() if turns[n][2] - turns[n][1] > np.radians(240)}
		tell("shaded; the knobs' darkest sides to their lightest: " + ", ".join(f"{n} {s:.2f}" for n, s in dark.items()))
		if not dark or min(dark.values()) < LOPSIDED:
			raise SystemExit("a knob is shaded as it stands at rest: its dark side turns up to the light")
	with tempfile.TemporaryDirectory(dir=options.get("--scratch")) as folder:
		pictures = sheets.pictures(soup, sizes, texel, sky, brushes(soup, sizes), FINISHES["black"][0], folder, quality=(93, 100, 94), fill=True)
		tell("painted")
		write(soup, pictures, args[0])
	if (dropped := flat.without(args[0])):
		tell(f"without {', '.join(dropped)}, too flat to see")
	with open(args[1], "w") as f:
		json.dump(document, f, indent=1)
		f.write("\n")
	tell("written")


if __name__ == "__main__":
	main()
