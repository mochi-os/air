# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The checks on the built model and its points file: the contract's names and
# hinges, the sizes in facts.json measured back off the exported triangles, and
# what the points file tells the engine and the server (claude/plans/
# air-defences.md, "Checks, each with a negative control"). Each check gives rows
# of (what, held, what was measured). test_check.py breaks each in turn.
#
# usage: python3 -I check.py MODEL.glb POINTS.json
import importlib.util
import io
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "verify"))   # run with -I, which leaves the script's own folder off the path
sys.path.insert(0, str(HERE))
import camera  # noqa: E402
import model as verify  # noqa: E402
import atlas  # noqa: E402
import paint  # noqa: E402
import points  # noqa: E402
import seams  # noqa: E402
import ship  # noqa: E402
import tuck  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
L = FACTS["layout"]
AIR = 1.4   # metres a region's face may stand from the nearest of her: a block's upright side at its middle's breadth, where she leans in
WORDS = {"bridge", "communications", "hangar", "machinery", "operations", "steering"}   # what a region may hold beside named things
SHEETS = {"hull", "deck", "house", "fittings", "mounts"}
FLUSH = 5e-4   # metres apart within which two faces lie in one plane
SEAMS = 30   # sides another's corner may lie along with nothing closing the two: slivers a quarter of a millimetre high, and corners within millimetres of a side's end, which no cut can close
ENDS = 12.0   # metres of plates' sides that may end on another's face: those with both corners on the skin, which cannot be drawn in without opening it
SPECK = 8e-4   # square metres of overlap too small to see
LOOSE = 4.5   # degrees a line of fire may stand over metal: points.py's margin, its straight runs' stray and lift, and its rounding
PLAIN = {"glass", "lights", "net", "rail"}
SIDES = ("port", "starboard")
MOUNTS = ["gun", *(f"{m}_{side}" for m in ("cannon", "machine_gun") for side in SIDES)]
DIRECTORS = [f"director_{side}" for side in SIDES]
LEAVES = [f"hangar_leaf_{k}" for k in range(1, 5)]
PATTERNS = ("cell_lid_", "vent_leaf_")   # the nodes the engine copies, which lie out of sight at the ship's origin
# Every moving part and the node it rides on
JOINTS = {**{f"{m}_train": "hull" for m in MOUNTS + DIRECTORS}, **{f"{m}_elevation": f"{m}_train" for m in MOUNTS + DIRECTORS},
	**{f"radar_{r}_turn": "hull" for r in ("sampson", "search", "navigation_upper", "navigation_lower", "navigation_aft")}, "hangar_door": "hull", **dict(zip(LEAVES, ["hangar_door", *LEAVES])),
	**{f"{part}_{side}{end}": "hull" for part, end in (("propeller", "_turn"), ("rudder", ""), ("stabiliser_middle", "")) for side in SIDES}}

# What was guessed, by its text in facts.json: (how many times it says so, what and why)
GUESSES = {
	"layout.houses.note": (1, "the starboard half of the wall behind the funnel's base: the one photo that sees that wall shows port"),
	"about": (1, "says what the notes mean by a guess; none of its own"),
	"layout.hull.note": (1, "how far the wedge under her stern reaches aft and forward: seen from astern only"),
	"layout.below.note": (7, "her propellers' blades, their pitch and which way round they go, and her shafts' bossings: no photo shows a propeller, nor where a shaft leaves her; the inner arm of each shaft's forward bracket, in the dark of the one photo that sees it; where the rudders and fins are hinged, how far they turn and how fast; her form under water between the keel and the waterline aft of her bow: one photo shows her out of it, from ahead; held to a displacement of 7,350 to 8,500 t; how the sonar dome narrows aft of its fullest, which no photo shows; and how softly it runs into her side"),
	"layout.hangar.note": (2, "how deep her hangar goes, and how its door stows: photos look in from astern only, and none shows it folded"),
	"layout.gun.note": (1, "the 4.5 inch gun's trunnion, behind its shield"),
	"layout.cannon.note": (1, "the size and place of the locker behind each Phalanx: by eye, clear of the mount as it turns"),
	"layout.silo.note": (2, "how far a Sylver lid and an exhaust leaf swing open, and how wide the uptake under the leaves is"),
	"layout.ceptor.note": (3, "how the 24 Sea Ceptor cells lie in the new silo, what closes its ends, and how wide and deep an empty tube is: no photo of it is from above, or shows one open"),
	"layout.director.note": (1, "how far the gun directors train and elevate: from what stands round them"),
	"layout.aftroof.note": (1, "the heights of the hangar roof's low fittings: seen from above only"),
	"layout.marks.note": (1, "the weld round the panel in the middle house's port side, taken as starboard's"),
	"layout.units.note": (1, "the height and depth of the louvred boxes behind the middle house, as those behind the bridge house"),
	"layout.bow.note": (1, "how deep the anchors, their pocket and the hawse go"),
	"layout.colours.note": (5, "the red under her waterline, which no photo of her shows, the port sidelight's red, and the finishes with no known paint beside them"),
	"layout.plating.note": (1, "how far apart the plates' butts are"),
	"layout.stains.note": (1, "the rust runs to port, taken as those to starboard"),
	"layout.regions.note": (4, "her arrangement below decks, the navigation radars' rates, and where her lights stand"),
}


# --- measuring ----------------------------------------------------------------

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


def crossings(triangles, starts, ends):
	# Which triangles each step from a start to its end passes through, and how far along it
	a, u, v = triangles[:, 0], triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
	n = np.cross(u, v)
	size = np.maximum((n * n).sum(1), 1e-18)
	d0, d1 = (np.einsum("pti,ti->pt", np.asarray(p)[:, None] - a[None], n) for p in (starts, ends))
	t = np.where(d0 * d1 < 0, d0 / np.where(d0 == d1, 1, d0 - d1), 0)
	w = np.asarray(starts)[:, None] + (np.asarray(ends) - starts)[:, None] * t[..., None] - a[None]
	x, y = np.einsum("pti,ti->pt", np.cross(w, v[None]), n) / size, np.einsum("pti,ti->pt", np.cross(u[None], w), n) / size
	return (d0 * d1 < 0) & (x >= 0) & (y >= 0) & (x + y <= 1), t


def crossed(triangles, starts, ends):
	# Whether each step passes through any
	return crossings(triangles, starts, ends)[0].any(1)


def along(triangles, point, bearing, wide):
	# The triangles an upright strip along a bearing takes in, `wide` metres each side of a point
	across = (triangles - point) @ np.array([math.sin(math.radians(bearing)), 0, math.cos(math.radians(bearing))])
	return triangles[(across.min(1) < wide) & (across.max(1) > -wide)]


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


def largest(triangles):
	# The piece with the most area among those a set of triangles falls into, joined where they share a corner
	_, corner = np.unique(np.round(triangles.reshape(-1, 3), 4), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	piece = np.arange(corner.max() + 1)
	while True:
		low = piece[corner].min(1)
		after = piece.copy()
		np.minimum.at(after, corner, low[:, None])
		if (after == piece).all():
			break
		piece = after
	area = np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]), axis=1)
	mine = piece[corner[:, 0]]
	return triangles[mine == np.bincount(mine, area).argmax()]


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


def outside(regions, spacing=0.7):
	# Places on the regions' faces that no other region lies against, with the region each is on
	places, normals, names = [], [], []
	for r in regions:
		for p in r["prisms"]:
			o = np.array(p["outline"], float)
			b = np.roll(o, -1, 0)
			way = np.sign((o[:, 0] * b[:, 1] - b[:, 0] * o[:, 1]).sum())
			for a, step in zip(o, b - o):
				length = np.hypot(*step)
				if length < 1e-6:
					continue
				u, v = ((np.arange(max(1, round(n / spacing))) + 0.5) / max(1, round(n / spacing)) for n in (length, p["top"] - p["bottom"]))
				u, v = (g.ravel() for g in np.meshgrid(u, v))
				places.append(np.stack([a[0] + step[0] * u, p["bottom"] + (p["top"] - p["bottom"]) * v, a[1] + step[1] * u], 1))
				normals.append(np.tile([step[1] / length * way, 0, -step[0] / length * way], (len(u), 1)))
			q = np.stack([g.ravel() for g in np.meshgrid(*(np.arange(low + spacing / 2, high, spacing) for low, high in zip(o.min(0), o.max(0))))], 1)
			q = q[within(o, q)]
			for y, up in ((p["bottom"], -1), (p["top"], 1)):
				places.append(np.insert(q, 1, y, 1))
				normals.append(np.tile([0, up, 0], (len(q), 1)))
			names += [r["name"]] * (sum(map(len, places)) - len(names))
	places, names = np.concatenate(places), np.array(names)
	free = ~np.any(list(held(regions, places + np.concatenate(normals) * 0.06).values()), 0)
	return places[free], names[free]


def far(points, triangles, reach):
	# Which points lie further than `reach` from every triangle: those near places strewn over them are not, the rest are measured
	size = np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]), axis=1) / 2
	rng = np.random.default_rng(6)
	of = np.repeat(np.arange(len(triangles)), 1 + (size * 6).astype(int))
	r = rng.random((len(of), 2))
	r[r.sum(1) > 1] = 1 - r[r.sum(1) > 1]
	strewn = triangles[of, 0] + (triangles[of, 1] - triangles[of, 0]) * r[:, :1] + (triangles[of, 2] - triangles[of, 0]) * r[:, 1:]
	key = lambda p: (np.floor(p / reach).astype(int) + 500) @ (1000000, 1000, 1)
	order = np.argsort(key(strewn), kind="stable")
	strewn, keys = strewn[order], key(strewn)[order]
	near = np.zeros(len(points), bool)
	for step in np.ndindex(3, 3, 3):
		k = key(points + (np.array(step) - 1) * reach)
		first, last = np.searchsorted(keys, k), np.searchsorted(keys, k, "right")
		for i in np.flatnonzero(~near & (last > first)):
			near[i] = (((strewn[first[i] : last[i]] - points[i]) ** 2).sum(1) < reach * reach).any()
	out = ~near
	out[out] = distance(points[out], triangles) > reach
	return out


def surfaces(path):
	# Each sheet's surface map in a painted model's file: occlusion, roughness, metalness
	data = Path(path).read_bytes()
	length = int.from_bytes(data[12:16], "little")
	document, binary = json.loads(data[20 : 20 + length]), data[28 + length :]
	out = {}
	for image in document.get("images", []):
		if image["name"].endswith("_surface"):
			view = document["bufferViews"][image["bufferView"]]
			start = view.get("byteOffset", 0)
			out[image["name"]] = np.asarray(Image.open(io.BytesIO(binary[start : start + view["byteLength"]])).convert("RGB"))
	return out


def worn(model, sheet, size):
	# The texels of a sheet some face shows, at this size: the rest is the gaps, filled from the paint beside them
	soup = atlas.Soup()
	soup.uv = np.concatenate([uv for parts, uvs in zip(model.meshes, model.uvs) for (_, material), uv in zip(parts, uvs) if material == sheet])
	soup.wears, soup.island = [sheet] * len(soup.uv), np.zeros(len(soup.uv), int)
	return atlas.raster(soup, sheet, size)[0] >= 0


class Ship:
	def __init__(self, model, points, surfaces=None):
		self.model, self.points, self.surfaces = model, points, surfaces or {}
		self.parts = {n: t for n, t in model.parts().items() if not n.startswith(PATTERNS)}
		self.whole = np.concatenate(list(self.parts.values()))
		self.place = {n["name"]: model.rest[i][:3, 3] for i, n in enumerate(model.nodes)}

	def pattern(self, node):
		# The triangles of one the engine copies, about its own hinge
		i = self.model.index[node]
		return np.concatenate([t for t, _ in self.model.meshes[self.model.nodes[i]["mesh"]]])

	def without(self, *names):
		return np.concatenate([t for n, t in self.parts.items() if n not in names])

	def posed(self, mount, train, elevation):
		# Where a mount's muzzles go, trained and laid by its joints: degrees from rest
		w = self.model.worlds({mount["train"]: ("rotate", np.array([0, 1.0, 0]), math.radians(train)),
			mount["elevation"]: ("rotate", np.array(self.points["joints"][mount["elevation"]]["axis"], float), math.radians(elevation))})
		i = self.model.index[mount["elevation"]]
		return (np.array(mount["muzzles"]) - self.model.rest[i][:3, 3]) @ w[i][:3, :3].T + w[i][:3, 3]


# --- the checks ---------------------------------------------------------------

def check_nodes(s):
	rows, model, joints = [], s.model, s.points["joints"]
	rows.append(("joints named", set(joints) == set(JOINTS), f"{sorted(set(joints) ^ set(JOINTS))}"))
	up = {n["name"]: model.nodes[n["parent"]]["name"] if n["parent"] is not None else None for n in model.nodes}
	wrong = [n for n, parent in JOINTS.items() if up.get(n, "missing") != parent]
	rows.append(("joints are nodes, each on its own part", not wrong, f"{wrong}"))
	rows.append(("every node at rest", not model.rotated(), f"{model.rotated()}"))
	hidden = s.points.get("hidden", [])
	lost = [n for n in hidden if n not in s.parts or n in joints or n in up.values()]
	rows.append(("what the game hides: nodes, still, with nothing on them", set(hidden) == {"lids", "caps"} and not lost, f"{hidden}, of them wrong {lost}"))
	shifted = [n for n, j in joints.items() if any(abs(k[1] - (1 if j["motion"] == "scale" else 0)) > 1e-9 for k in j["keys"] if k[0] == 0) or not min(k[0] for k in j["keys"]) <= 0 <= max(k[0] for k in j["keys"])]
	rows.append(("every joint's keys rest at rest", not shifted, f"{shifted}"))
	for m in s.points["mounts"] + s.points["directors"]:
		off = max(np.linalg.norm(s.place[m["elevation"]] - m["trunnion"]), np.linalg.norm((s.place[m["train"]] - m["pivot"])[[0, 2]]))
		rows.append((f"{m['name']}: hinges where the points file has them", off < 0.002, f"{off * 1000:.1f} mm"))
	for r in s.points["radars"]:
		off = np.linalg.norm((s.place[r["turn"]] - r["centre"])[[0, 2]])
		rows.append((f"{r['name']}: turns about its own middle", off < 0.06, f"{off * 1000:.0f} mm"))
	return rows


def shading(model):
	# Her bows' plating shades as it curves: at every corner of it the normal the
	# model has against the hull's own lines there, whatever was cut through it
	i, reach, known, off = model.index["hull"], 0.1, {}, []
	for (t, material), n in zip(model.meshes[i], model.normals[i]):
		middle, flat = t.mean(1), np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		flat = flat / np.maximum(np.linalg.norm(flat, axis=1), 1e-14)[:, None]
		for k in np.flatnonzero((middle[:, 0] > 60) & (middle[:, 1] > 0.5)):
			for (x, y, z), normal in zip(t[k], n[k]):
				at = tuple(round(float(v), 4) for v in (x, y, z))
				if at not in known:
					known[at] = None
					# clear of the deck's edge, the waterline and the stem, where it turns a corner
					if 0.2 < y < ship.edge(x)[0] - 0.02 and ship.STEM(y) - x > 0.25 and abs(abs(z) - ship.side(x, y)) < 0.02:
						slope = [(ship.side(x + a, y + b) - ship.side(x - a, y - b)) / (2 * reach) for a, b in ((reach, 0), (0, reach))]
						known[at] = np.array([-slope[0], -slope[1], math.copysign(1, z)]) / math.hypot(*slope, 1)
				way = known[at]
				if way is not None and flat[k] @ way > 0.9:   # the plating, and not an opening's wall that meets it here
					off.append((math.degrees(math.acos(min(1.0, normal @ way))), at))
	worst = max(off, default=(math.nan, None))
	return "bows shade as they curve", len(off) > 5000 and worst[0] < 9, f"worst {worst[0]:.1f} degrees at {worst[1]}, of {len(off)} corners"


def check_mesh(s):
	rows, model = [], s.model
	names = {m for mesh in model.meshes for _, m in mesh}
	rows.append(("materials", names == SHEETS | PLAIN, f"{sorted(names ^ (SHEETS | PLAIN))}"))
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
			if material in SHEETS and uv is not None:
				out = [min(out[0], uv.min()), max(out[1], uv.max())]
			rows += [(f"{material} has a place on its sheet", False, "no UV")] if material in SHEETS and uv is None else []
	rows.append(("no triangle without area", thin == 0, f"{thin} of {count}"))
	rows.append(("normals of length one", bad == 0, f"{bad}"))
	rows.append(("normals on their faces' own side", turned < count * 1e-4, f"{turned} of {count}"))
	rows.append(shading(model))
	rows.append(("sheets' places within them", out[0] >= 0 and 0 < out[1] <= 1, f"{out[0]:.3f} to {out[1]:.3f}"))
	return rows


def doubled(faces, points, normal):
	# Which places two faces or more pass through, both facing `normal`: stacks.py measures a face from the middle of the
	# one behind, and her side curves away from a plate's plane by more than the plate stands over it
	near = faces[((faces.min(1) < points.max(0) + 0.01) & (faces.max(1) > points.min(0) - 0.01)).all(1)]
	a, ways = near[:, 0], np.cross(near[:, 1] - near[:, 0], near[:, 2] - near[:, 0])
	along = ways @ normal
	near, a, ways, along = (q[along > 0.9 * np.linalg.norm(ways, axis=1)] for q in (near, a, ways, along))
	out = []
	for p in points:
		off = ((a - p) * ways).sum(1) / along
		on = p + normal * off[:, None]
		inside = np.all([(np.cross(near[:, (k + 1) % 3] - near[:, k], on - near[:, k]) * ways).sum(1) >= -1e-9 for k in range(3)], axis=0)
		out.append((inside & (np.abs(off) < FLUSH)).sum() > 1)
	return np.array(out, bool)


def check_flush(s):
	# Two faces over each other in one plane, facing the same way: each shuts the other from the sky, so the paint
	# bakes one of them black, and either may be the one drawn (the Ford's ../ford/stacks.py finds them)
	held = list(sys.path)
	spec = importlib.util.spec_from_file_location("ford_stacks", HERE.parent / "ford" / "stacks.py")
	stacks = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(stacks)
	sys.path[:] = held
	faces, nodes, names = stacks.triangles(s.model, stacks.poses({"joints": {}})["rest"])
	own = np.array([not n.startswith(PATTERNS) for n in nodes])
	faces, nodes, names = faces[own], nodes[own], names[own]
	found = {}
	for place in stacks.stacks(faces, nodes, names, dict.fromkeys(set(names), (False, False)), gap=FLUSH):
		at = place["points"][np.linspace(0, len(place["points"]) - 1, min(9, len(place["points"]))).astype(int)]
		if place["area"] <= SPECK:
			continue
		at = at[doubled(faces, at, place["normal"])]
		if len(at) and stacks.escapes(faces, at + place["normal"] * 0.002, place["normal"]):
			found.setdefault(place["front"][0], []).append((place["area"], at.mean(0)))
	told = [f"{n}: {len(p)}, {sum(a for a, _ in p) * 1e4:.0f} cm2, most at {max(p, key=lambda q: q[0])[1].round(2).tolist()}" for n, p in sorted(found.items())]
	return [("no face in another's plane over it", not found, "; ".join(told) or f"none of {len(faces)}"), twice(faces, names)]


def twice(faces, names):
	# The same face laid twice, on the same corners and facing the same way. The places above are asked at a few points, and
	# may be shut in at every one of them where a strip at the edge shows
	corners = np.round(faces * 1e4).astype(np.int64)
	first = np.lexsort((corners[:, :, 2], corners[:, :, 1], corners[:, :, 0]), axis=1)[:, 0]
	turned = np.stack([corners[np.arange(len(corners)), (first + k) % 3] for k in range(3)], 1).reshape(-1, 9)   # from its least corner, the way it winds
	_, one = np.unique(turned, axis=0, return_index=True)
	again = np.setdiff1d(np.arange(len(faces)), one)
	size = np.linalg.norm(np.cross(faces[again, 1] - faces[again, 0], faces[again, 2] - faces[again, 0]), axis=1) / 2
	again, size = again[size > SPECK], size[size > SPECK]
	return "no face laid twice", not len(again), f"none of {len(faces)}" if not len(again) else f"{len(again)}, {size.sum():.2f} m2, the largest on {names[again[size.argmax()]]} at {faces[again[size.argmax()]].mean(0).round(2).tolist()}"


def check_seams(s):
	# No plate's corner lies part way along another's edge: what is behind shows there as single dark points, however flush the two lie
	names = list(s.parts)
	still = lambda n: n not in JOINTS and n not in ("lids", "caps")   # what never moves is one body
	places = np.concatenate([s.parts[n] for n in names]).astype(float)
	left = seams.gaps(places, np.repeat([-1 if still(n) else i for i, n in enumerate(names)], [len(s.parts[n]) for n in names]))
	return [("plates meet corner to corner", len(places) > 1000 and len(left) <= SEAMS, f"{len(left)} sides of {len(places)} triangles left open by another's corner, {SEAMS} let through: {[places[t, k].round(2).tolist() for t, k in left][:6]}")]



def check_ends(s):
	# No plate ends exactly on another's face: along its edge the two are as near as each other, and it shows through the face as a dotted line
	names = list(s.parts)
	places = np.concatenate([s.parts[n] for n in names]).astype(float)
	of = np.repeat(np.arange(len(names)), [len(s.parts[n]) for n in names])
	found = {(t, k): f for f, t, k in tuck.ends(places).tolist()}
	long = {(t, k): float(np.linalg.norm(places[t, k] - places[t, (k + 1) % 3])) for t, k in found}
	worst = [(names[of[t]], names[of[found[t, k]]], places[t, k].round(2).tolist(), round(long[t, k], 2)) for t, k in sorted(long, key=lambda s: -long[s])[:6]]
	return [("plates end behind the faces they meet", len(places) > 1000 and sum(long.values()) <= ENDS, f"{len(long)} sides, {sum(long.values()):.2f} m, end on another plate's face, {ENDS} m let through: {worst}")]


def check_sizes(s):
	# facts.json's sizes, measured back off the model
	rows, part = [], s.parts

	def size(what, measured, fact, slack):
		rows.append((what, abs(measured - fact) <= slack, f"{measured:.3f} m, {fact:.3f} in the facts, within {slack}"))
	reach = lambda names, axis, side: float(max((side * part[n][..., axis]).max() for n in names) * side)
	cited = {k: FACTS["overall"][k]["value"] for k in ("length", "beam", "draught")}
	size("length overall", reach(["hull", "house", "decks"], 0, 1) - reach(["hull", "house", "decks"], 0, -1), cited["length"], 0.6)   # (the wedge and the stern's arm reach a little past the ends the length counts)
	size("beam", 2 * reach(["hull", "house"], 2, 1), cited["beam"], 0.3)
	# the lowest her propellers' tips come to as they go round
	name = "propeller_starboard_turn"
	hinge, axis = s.place[name], np.array(s.points["joints"][name]["axis"])
	size("draught, to the screws' tips", _off(part[name], hinge, axis).max() * math.sqrt(1 - axis[1] ** 2) - hinge[1], cited["draught"], 0.2)
	deck = lambda x: float(np.interp(x, *np.transpose(sorted((k[0], k[1]) for k in L["hull"]["knuckle"]))))
	aft = np.concatenate([part["decks"], part["house"]])
	for name, at, height in (("flight deck", -60.3, deck(-60.3)), ("foredeck", 65.7, deck(65.7))):
		here = aft[(aft[..., 0].min(1) < at) & (aft[..., 0].max(1) > at) & (np.abs(aft[..., 1] - height).max(1) < 0.5)]
		normal = np.cross(here[:, 1] - here[:, 0], here[:, 2] - here[:, 0])
		here = here[np.abs(normal[:, 1]) > 0.95 * np.linalg.norm(normal, axis=1)]
		size(name, float(np.median(here[..., 1])) if len(here) else math.nan, height, 0.1)
	m = L["mast"]
	corners = [[x, y, z * side] for y, *four in m["levels"] for x, z in four for side in (1, -1)]
	# to her nearest corner, not her nearest face: moved along its own edges a mast stays on them
	held = np.unique(part["house"].reshape(-1, 3).round(3), axis=0)
	off = np.array([np.linalg.norm(held - p, axis=1).min() for p in corners])
	rows.append(("mast's corners", off.max() < 0.05, f"worst {off.max() * 1000:.0f} mm"))
	d = m["dome"]
	ball = largest(part["radar_sampson_turn"])   # her rods left out
	size("Sampson's ball, top", float(ball[..., 1].max()), d["top"], 0.05)
	size("Sampson's ball, breadth", float(np.ptp(ball[..., 2])), 2 * d["wide"][1], 0.1)
	size("Sampson's ball, foot", float(ball[..., 1].min()), d["collar"][1], 0.03)
	g = L["gun"]
	size("gun's muzzle", reach(["gun_elevation"], 0, 1), g["barrel"][-1][0], 0.03)
	for name in ("cannon", "machine_gun"):
		for side, way in (("port", -1), ("starboard", 1)):
			pivot = next(q["pivot"] for q in s.points["mounts"] if q["name"] == f"{name}_{side}")
			x, _, z = L[name]["at"]
			rows.append((f"{name} {side}: where the photos put it", math.hypot(pivot[0] - x, pivot[2] - way * abs(z)) < 0.01, f"{pivot}"))
	size("search radar's top", reach(["radar_search_turn"], 1, 1), L["radars"]["search"]["face"][3][1], 0.15)
	for name, group in (("after", "cells_aft"), ("forward", "cells_forward")):
		found, count = sum(c["group"] == group for c in s.points["cells"]), FACTS["overall"]["cells"][name]["value"]
		rows.append((f"{name} cells", found == count, f"{found} of {count}"))
	h = s.points["hull"]
	half = np.array(h["waterline"]["half"])
	line, skin = np.array(h["tight"]), part["hull"]
	stations = np.linspace(skin[..., 0].min() + 0.6, skin[..., 0].max() - 0.6, 60)
	top = []
	for x in stations:
		a, b = (np.concatenate([skin[:, k] for k in order]) for order in ((0, 1, 2), (1, 2, 0)))
		a, b = (v[(a[:, 0] - x) * (b[:, 0] - x) <= 0] for v in (a, b))
		run = b[:, 0] - a[:, 0]
		top.append(np.where(np.abs(run) > 1e-9, a[:, 1] + (b[:, 1] - a[:, 1]) * (x - a[:, 0]) / np.where(np.abs(run) > 1e-9, run, 1), np.maximum(a[:, 1], b[:, 1])).max())
	off = np.abs(np.interp(stations, *line.T) - top).max()
	rows.append(("her hull's top as high as she keeps water out", bool((np.diff(line[:, 0]) > 0).all() and off < 0.03 and line[0, 0] < stations[0] and line[-1, 0] > stations[-1]), f"worst {off * 1000:.0f} mm, {len(line)} places from {line[0, 0]:.1f} to {line[-1, 0]:.1f}"))
	rows.append(("waterline read off the hull", h["waterline"]["stern"] < half[0][0] < half[-1][0] < h["waterline"]["stem"] and distance([[x, 0, z] for x, z in half], part["hull"]).max() < 0.02,
		f"{h['waterline']['stern']} to {h['waterline']['stem']}, half-breadth {half[:, 1].max():.2f}"))
	return rows


def check_muzzles(s):
	# Each muzzle at the end of its own barrel, at rest and at both ends of the mount's travel
	rows = []
	for m in s.points["mounts"]:
		own = s.parts[m["elevation"]]
		way = compass(m["heading"], m.get("laid", 0))
		p = np.array(m["muzzles"])
		off = distance(p, own)
		over = struck(own, p + way * 0.01, np.repeat(way[None], len(p), 0), 0.0)
		# how far the barrel's metal runs on past it
		corners = own.reshape(-1, 3)
		past = max(float(((corners - q) @ way)[np.linalg.norm(np.cross(corners - q, way), axis=1) < 0.16].max(initial=-9)) for q in p)
		rows.append((f"{m['name']}: muzzles at the barrels' ends", off.max() < 0.16 and not over.any() and abs(past) < 0.1, f"{len(p)}, the furthest {off.max() * 1000:.0f} mm off the metal, {int(over.sum())} behind some of it, which runs on {past * 1000:.0f} mm"))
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


def barred(triangles, m, muzzles, bearing, elevation):
	# Whether the barrels themselves, from a little ahead of the trunnion to the muzzle, run into something: their undersides, as points.py holds them clear
	root, under = points.BARREL
	long = (np.array(m["muzzles"]) - m["trunnion"]) @ compass(m["heading"], m["laid"])
	way = compass(bearing, elevation)
	low = np.asarray(muzzles, float) - under * compass(bearing, elevation + 90)
	return bool(len(triangles) and (long > root).any() and crossed(triangles, (low - way * (long - root)[:, None])[long > root], low[long > root]).any())


def check_clear(s):
	# Along each bearing the points file gives, every muzzle has a free line at the
	# elevation it gives and at each above it, and its barrel room; a little lower, something is near one of the two
	rows = []
	for m in s.points["mounts"] + s.points["directors"]:
		others = s.without(m["train"], m["elevation"], "caps")
		others = others[others[..., 1].max(1) > 3]
		m = {"laid": 0, "muzzles": [m["trunnion"]], **m}   # (a director looks from its trunnion)
		low, high = (v + m["laid"] for v in m["travel"]["elevation"])
		seen = {b for b, _ in m["clear"]}
		blocked, free, tried = [], 0, 0
		wide = max(abs(np.cross(np.array(q) - m["pivot"], compass(m["heading"]))[1]) for q in m["muzzles"]) + 0.6
		for bearing, least in m["clear"]:
			train = (bearing - m["heading"] - m["travel"]["train"][0]) % 360 + m["travel"]["train"][0]
			if train > m["travel"]["train"][1] + 1e-6 or not low - 1e-6 <= least <= high:
				blocked.append((bearing, "beyond its travel"))
				continue
			near = along(others, np.array(m["pivot"]), bearing, wide)
			for e in [least, *np.arange(least + 4, high, 9)]:
				ends = s.posed(m, train, e - m["laid"])
				if shot(near, ends, bearing, e) or barred(near, m, ends, bearing, e):
					blocked.append((bearing, round(float(e), 1)))
					break
			if least > low + 0.6:
				tried += 1
				lower = np.arange(least - 0.5, max(low, least - LOOSE) - 0.01, -0.5)
				close = any(any(shot(strip, ends, bearing + turned, e) or barred(strip, m, ends, bearing + turned, e) for e in lower for ends in [s.posed(m, train + turned, e - m["laid"])])
					for turned in (0, -1, 1, -2, 2) for strip in [near if not turned else along(others, np.array(m["pivot"]), bearing + turned, wide)])
				free += not close
		rows.append((f"{m['name']}: free along every line given", not blocked, f"{len(m['clear'])} bearings {min(seen)} to {max(seen)}; blocked {blocked[:6]}"))
		rows.append((f"{m['name']}: no line held higher than it must be", free <= 0.12 * max(tried, 1), f"{free} of {tried} have nothing within {LOOSE:.1f} degrees below"))
	return rows


def rims(triangles):
	# Each edge of a part once, as its two ends
	e = np.concatenate([triangles[:, (0, 1)], triangles[:, (1, 2)], triangles[:, (2, 0)]]).round(4)
	turned = (e[:, 0] - e[:, 1]) @ (1, 1.618, 2.718) > 0
	e[turned] = e[turned][:, ::-1]
	return np.unique(e.reshape(-1, 6), axis=0).reshape(-1, 2, 3)


def meeting(edges, triangles):
	# Where edges pass through triangles, tried a few neighbours at a time
	found, low, high = [np.zeros((0, 3))], triangles.min(1), triangles.max(1)
	for i in range(0, len(edges), 64):
		e = edges[i:i + 64]
		near = triangles[(low < e.max((0, 1))).all(1) & (high > e.min((0, 1))).all(1)]
		for k in range(0, len(near), 4000):
			through, t = crossings(near[k:k + 4000], e[:, 0], e[:, 1])
			of, at = np.nonzero(through)
			found.append(e[of, 0] + (e[of, 1] - e[of, 0]) * t[of, at, None])
	return np.concatenate(found)


def check_turns(s):
	# Each mount, director and radar turned through its whole travel, no lower than its clear lines let it: its own metal meets nothing of the ship but
	# what it stands on, which it meets at rest. A line of fire begins at the muzzle, and says nothing of the barrel behind it
	rows, model, joints = [], s.model, s.points["joints"]
	for m in s.points["mounts"] + s.points["directors"] + s.points["radars"]:
		names = [m["turn"]] if "turn" in m else [m["train"], m["elevation"]]
		pivot = model.rest[model.index[names[0]]][:3, 3]
		own, still = {n: s.parts[n] for n in names}, s.without(*names, "caps")
		reach = max(np.linalg.norm(t.reshape(-1, 3) - pivot, axis=1).max() for t in own.values()) + 0.05
		still = still[np.linalg.norm(np.maximum(np.maximum(still.min(1) - pivot, pivot - still.max(1)), 0), axis=1) < reach]
		edges, around = {n: rims(t) for n, t in own.items()}, rims(still)

		def met(*angles):
			w, found = model.worlds({n: ("rotate", np.array(joints[n]["axis"], float), math.radians(a)) for n, a in zip(names, angles)}), []
			for n in names:
				i = model.index[n]
				placed = lambda t: (t - model.rest[i][:3, 3]) @ w[i][:3, :3].T + w[i][:3, 3]
				body = placed(own[n])
				found += [meeting(placed(edges[n]), still), meeting(around[(around.min(1) < body.max((0, 1))).all(1) & (around.max(1) > body.min((0, 1))).all(1)], body)]
			return np.concatenate(found) - pivot
		foot = met(*[0] * len(names))
		top, wide = (foot[:, 1].max() + 0.05, np.hypot(foot[:, 0], foot[:, 2]).max() + 0.05) if len(foot) else (-9, 0)
		if "turn" in m:
			poses = [(a,) for a in range(0, 360, 6)]
		else:
			clear, (left, right), (_, high) = np.array(m["clear"], float), m["travel"]["train"], m["travel"]["elevation"]
			clear = np.concatenate([clear - (360, 0), clear, clear + (360, 0)])
			poses = []
			for train in np.arange(left, right + 1, 5):
				least = float(np.interp(m["heading"] + train, *clear.T)) - m.get("laid", 0)
				poses += [(train, e) for e in (least, (least + high) / 2, high)]
		foul = []
		for pose in poses:
			at = met(*pose)
			at = at[~((at[:, 1] < top) & (np.hypot(at[:, 0], at[:, 2]) < wide))]
			if len(at):
				foul.append((*(round(float(a)) for a in pose), "at", *(at[0] + pivot).round(1).tolist()))
		rows.append((f"{m['name']}: turns clear of the ship", not foul, f"{len(poses)} poses, {len(foul)} foul: {foul[::max(1, len(foul) // 4)][:4]}"))
	for m in s.points["mounts"] + s.points["directors"]:
		# what tilts, against what turns under it: they meet where it is hung, and no farther from its hinge than at rest
		name, body = m["elevation"], s.parts[m["train"]]
		hinge, axis = model.rest[model.index[name]][:3, 3], np.array(joints[name]["axis"], float)
		mine, edges, around = s.parts[name], rims(s.parts[name]), rims(body)

		def reached(angle):
			w = model.worlds({name: ("rotate", axis, math.radians(angle))})[model.index[name]]
			placed = lambda t: (t - hinge) @ w[:3, :3].T + w[:3, 3]
			at = np.concatenate([meeting(placed(edges), body), meeting(around, placed(mine))]) - hinge
			return np.linalg.norm(at - (at @ axis)[:, None] * axis, axis=1), at + hinge
		rest = max(reached(0)[0], default=0.0)
		low, high = m["travel"]["elevation"]
		foul = [(round(float(e)), "at", *at[off.argmax()].round(2).tolist()) for e in np.linspace(low, high, 23) for off, at in [reached(e)] if len(off) and off.max() > rest + 0.05]
		rows.append((f"{m['name']}: tilts clear of its own turntable", not foul, f"{low} to {high} degrees, {len(foul)} of 23 foul: {foul[:4]}; {rest:.2f} m from its hinge at rest"))
	return rows


def opened(s, fixed):
	# What is left when a lid goes: a hole down to its cell's foot, walled all round, with nothing across it
	rows, silo, ceptor = [], FACTS["layout"]["silo"]["module"], FACTS["layout"]["ceptor"]
	about = {"sylver": (silo["deep"], 0.26, 0.26, 0.39), "sylver_vent": (silo["deep"], 1.0, 0.04, 1.25), "ceptor": (ceptor["tube"][1], 0.24, 0.24, 0.3)}   # its depth, how far off its middle to look down along the ship and across, and to its walls
	low, high = fixed.min(1), fixed.max(1)
	for pattern, (deep, along_, across, wide) in about.items():
		mine, shut, bare = [c for c in s.points["cells"] + s.points["vents"] if c["pattern"] == pattern], [], []
		for c in mine:
			p, way = np.array(c["position"], float), np.array(c.get("direction", (0, 1, 0)), float)
			side = np.cross(way, (1.0, 0, 0))
			side /= np.linalg.norm(side)
			fore = np.cross(side, way)
			near = fixed[(low < p + (1.5, 0.5, 1.5)).all(1) & (high > p - (1.5, deep + 1, 1.5)).all(1)]
			facing = np.cross(near[:, 1] - near[:, 0], near[:, 2] - near[:, 0])
			ways = [(math.cos(t + 0.2), math.sin(t + 0.2)) for t in np.linspace(0, 2 * math.pi, 8, endpoint=False)]   # none down a corner
			starts = np.array([p] + [p + fore * a * along_ + side * b * across for a, b in ways])
			hit, at = crossings(near, starts, starts - way * (deep + 0.5))
			first = np.where(hit, at, np.inf).argmin(1)
			reach = np.where(hit.any(1), at[np.arange(len(starts)), first] * (deep + 0.5), 0)
			if reach.min() < deep or (facing[first] @ way <= 0).any():
				shut.append((c["number"], round(float(reach.min()), 2)))
			for down in (0.3, deep / 2, deep - 0.1):
				ends = np.array([fore * a + side * b for a, b in ways]) * wide * 1.1
				middle = np.repeat((p - way * down)[None], len(ends), 0)
				hit, at = crossings(near, middle, middle + ends)
				first = np.where(hit, at, np.inf).argmin(1)
				if not (hit.any(1) & (np.einsum("ij,ij->i", facing[first], ends) < 0)).all():
					bare.append((c["number"], round(down, 1)))
		rows.append((f"{pattern}: open to its foot under its lid", len(mine) > 0 and not shut, f"{len(mine)}, {len(shut)} shut: {shut[:4]}"))
		rows.append((f"{pattern}: walled all the way down", len(mine) > 0 and not bare, f"{len(bare)} places without: {bare[:4]}"))
	return rows


def check_cells(s):
	rows, cells, vents, lids = [], s.points["cells"], s.points["vents"], s.points["lids"]
	for pattern in lids:
		mine = [c for c in cells + vents if c["pattern"] == pattern]
		off = distance([c["position"] for c in mine], s.parts["lids"])
		rows.append((f"{pattern}: each on its lid", len(mine) > 0 and off.max() < 0.02, f"{len(mine)}, the worst {off.max() * 1000:.0f} mm"))
		p, lid = np.array([c["position"] for c in mine]), s.pattern(lids[pattern]["node"])
		size = np.ptp(lid.reshape(-1, 3), axis=0)
		apart = np.abs(p[:, None] - p[None]) + np.eye(len(p))[..., None] * 9
		least = min(size[0], size[2]) - 0.03
		over = ((np.hypot(apart[..., 0], apart[..., 2]) < least) & (apart[..., 1] < 1)).any(1)
		rows.append((f"{pattern}: no two together", not over.any(), f"{int(over.sum())}"))
		# the copied one laid on each cell is the one drawn there
		middle, laid = np.array(lids[pattern]["middle"]), 0.0
		for c in mine[:: max(1, len(mine) // 6)]:
			turn = verify.rotation([0, 1, 0], math.radians(c["hinge"] or 0))
			if "direction" in c:   # a tube that leans carries its lid over with it
				d = np.array(c["direction"], float)
				turn = verify.rotation([d[2], 0, -d[0]], math.acos(min(d[1], 1.0))) if d[1] < 1 - 1e-9 else np.eye(3)
			corners = lid.reshape(-1, 3)[::7]
			laid = max(laid, distance(corners @ turn.T + np.array(c["position"]) - turn @ middle, s.parts["lids"]).max())
		rows.append((f"{pattern}: the copy lies as the one drawn", laid < 0.01, f"worst {laid * 1000:.1f} mm"))
	fixed = s.without("lids", "caps")
	rows += opened(s, fixed)
	# each swings clear of all but its neighbours, which share its row
	fixed = fixed[(fixed[..., 1].max(1) > 7) & (np.abs(fixed[..., 2]).min(1) < 7) & (fixed[..., 0].max(1) > 30) & (fixed[..., 0].min(1) < 50)]
	foul = []
	for c in cells + vents:
		if c["hinge"] is None:
			continue
		lid, turn = s.pattern(lids[c["pattern"]]["node"]), verify.rotation([0, 1, 0], math.radians(c["hinge"]))
		hinge = np.array(c["position"]) - turn @ np.array(lids[c["pattern"]]["middle"])
		far = np.unique(lid.reshape(-1, 3), axis=0)   # its corners in the half away from its hinge, where the frame it lies in is
		out = np.hypot(far[:, 0], far[:, 1])
		far = far[out > out.max() / 2]
		swept = [far @ (turn @ verify.rotation([0, 0, 1], -math.radians(swing))).T + hinge for swing in np.linspace(5, c["open"], 9)]
		low, high = np.min(swept, axis=(0, 1)), np.max(swept, axis=(0, 1))
		box = fixed[(fixed.min(1) < high + 0.05).all(1) & (fixed.max(1) > low - 0.05).all(1)]
		if len(box) and (any(crossed(box, a, b).any() for a, b in zip(swept, swept[1:])) or distance(swept[-1], box).min() < 0.01):
			foul.append((c["group"], c["pattern"], c["number"]))
	rows.append(("lids swing clear", not foul, f"{len(foul)}: {foul[:5]}"))
	for t in s.points["launchers"]:
		p, d = (np.array([q[k] for q in t["tubes"]]) for k in ("position", "direction"))
		off = distance(p, s.parts["fittings"])
		rows.append((f"{t['name']}: tubes at the launcher's mouths, and free", len(p) == {"decoy": 6, "float": 2}[t["weapon"]] and off.max() < 0.12 and not struck(s.whole, p + d * 0.05, d).any(), f"{len(p)}, the furthest {off.max() * 1000:.0f} mm off its metal"))
	return rows


def _off(places, hinge, axis):
	# How far places lie from the line a part turns about
	d = np.asarray(places, float).reshape(-1, 3) - hinge
	return np.linalg.norm(d - np.outer(d @ axis, axis), axis=1)


def check_below(s):
	# What moves under water: her propellers drive her ahead, on shafts that run true in their brackets, where the points
	# file has them; her rudders and fins turn the way their drives say; and each hangs close under what carries it
	rows, joints, screws, b = [], s.points["joints"], s.points["hull"]["screws"], L["below"]
	fixed = np.concatenate([s.parts["hull"], s.parts["appendages"]])
	for side, hand in (("port", -1), ("starboard", 1)):
		name = f"propeller_{side}_turn"
		j, hinge, t = joints[name], s.place[name], s.parts[name]
		axis = np.array(j["axis"], float)
		going = axis * np.sign(j["keys"][-1][1])
		face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
		size = np.maximum(np.linalg.norm(face, axis=1), 1e-12)
		blades = (_off(t.mean(1), hinge, axis) > b["screws"]["hub"] * 1.2) & (np.abs((t.mean(1) - hinge) @ axis) < 1.5)
		# each face pushes the water it moves into along itself, and draws after it what it leaves
		push = (face * np.cross(going, t.mean(1) - hinge)).sum(1) * -face[:, 0] / size
		share = push[blades].sum() / max(np.abs(push[blades]).sum(), 1e-9)
		rows.append((f"{name}: going ahead, its blades drive the water aft", blades.sum() > 100 and share > 0.8, f"{share:.2f} of it, over {int(blades.sum())} faces"))
		rows.append((f"{name}: its blades go outward over the top", going[0] * hand > 0.99, f"{going.round(3).tolist()}"))
		rows.append((f"{name}: a rate, whose sign says nothing", j.get("rate", 0) > 0, f"{j.get('rate')} turns a minute"))
		gap = max(abs(2 * _off(t, hinge, axis).max() - screws["diameter"]), abs(abs(hinge[2]) - max(screws["lateral"])))
		rows.append((f"{name}: as wide and as far out as the points file's screws", gap < 0.02, f"{gap * 1000:.0f} mm off"))
		ahead = t.reshape(-1, 3)
		ahead = ahead[ahead[:, 0] > ahead[:, 0].max() - 0.5]
		gap = np.abs(_off(ahead, hinge, axis) - b["shafts"]["radius"]).max()
		rows.append((f"{name}: its shaft lies on its axis to its forward end", gap < 0.005, f"{gap * 1000:.1f} mm off, {ahead[:, 0].max() - hinge[0]:.1f} m ahead of its blades"))
		stands = s.parts["appendages"].reshape(-1, 3)
		stands, worst = stands[stands[:, 2] * hand > 0], []
		for bracket in b["shafts"]["brackets"]:
			fore, back = bracket["barrel"]
			off = _off(stands[(stands[:, 0] < fore + 0.05) & (stands[:, 0] > back - 0.05)], hinge, axis)
			worst.append(abs(off[off < 0.7].max(initial=0) - b["shafts"]["barrel"]))
		rows.append((f"{name}: its shaft in the middle of its brackets", max(worst) < 0.03, f"{[round(float(w) * 1000) for w in worst]} mm off"))
	for name, axis, way, what in [(f"rudder_{side}", 2, -1, "its tail goes to port") for side in SIDES] + [(f"stabiliser_middle_{side}", 1, -1 if side == "port" else 1, f"its tail goes {'down' if side == 'port' else 'up'}") for side in SIDES]:
		j, p = joints[name], s.parts[name].reshape(-1, 3)
		tail = p[p[:, 0] < p[:, 0].min() + 0.5] - s.place[name]
		went = float((tail @ verify.rotation(j["axis"], j["keys"][-1][1]).T - tail)[:, axis].mean() * way)
		rows.append((f"{name}: turned the way its drive says, {what}", went > 0.3, f"{went:.2f} m"))
		root = p[_off(p, s.place[name], np.array(j["axis"], float)) > 0.3]   # clear of its stock, which goes up into her
		gap = float(distance(root, fixed).min())
		rows.append((f"{name}: hangs close under what carries it", gap < 0.12, f"{gap * 1000:.0f} mm"))
		rows.append((f"{name}: a pace", j.get("pace", 0) > 0, f"{j.get('pace')} degrees a second"))
	return rows


def check_hangar(s):
	# Her door folds up clear of the hangar's sides and of what stands under its roof, and leaves its opening free
	rows, joints = [], s.points["joints"]
	still = s.without("hangar_door", *LEAVES)
	still = still[(still[..., 0].min(1) < -40) & (still[..., 0].max(1) > -52) & (still[..., 1].max(1) > 7.2)]
	corner, pinch = {}, []
	for share in (0.0, 0.25, 0.5, 0.75, 1.0):
		w = s.model.worlds({n: (joints[n]["motion"], np.array(joints[n]["axis"], float), float(np.interp(share, *np.transpose(joints[n]["keys"])))) for n in ("hangar_door", *LEAVES)})
		places = []
		for n in LEAVES:
			i = s.model.index[n]
			own = (s.parts[n] - s.model.rest[i][:3, 3]) @ w[i][:3, :3].T + w[i][:3, 3]
			places.append(own)
			# its edges, but for the ends that run in the jambs' tracks
			inner = own.copy()
			inner[..., 2] = inner[..., 2].clip(own[..., 2].min() + 0.2, own[..., 2].max() - 0.2)
			near = still[(still.min(1) < inner.max((0, 1))).all(1) & (still.max(1) > inner.min((0, 1))).all(1)]
			if len(near) and crossed(near, inner.reshape(-1, 3), np.roll(inner, -1, 1).reshape(-1, 3)).any():
				pinch.append((n, share))
		corner[share] = np.concatenate(places)
	shut, up = corner[0.0], corner[1.0]
	rows.append(("hangar door: shut at rest", abs(shut[..., 1].min() - L["aftface"]["leaves"]["joints"][-1]) < 0.12, f"foot at {shut[..., 1].min():.2f} m"))
	rows.append(("hangar door: up, its opening free", up[..., 1].min() > L["aftface"]["leaves"]["joints"][0] - 0.02, f"lowest at {up[..., 1].min():.2f} m, the lintel at {L['aftface']['leaves']['joints'][0]}"))
	rows.append(("hangar door: folds clear", not pinch, f"{pinch}"))
	return rows


def check_regions(s):
	rows, regions, rng = [], s.points["regions"], np.random.default_rng(36)
	names = [r["name"] for r in regions]
	rows.append(("regions named once", len(set(names)) == len(names), f"{len(names)}"))
	upside = [(r["name"], p["bottom"], p["top"]) for r in regions for p in r["prisms"] if p["top"] <= p["bottom"]]
	rows.append(("each prism's top over its bottom", not upside, f"{upside}"))
	if upside:
		return rows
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
						twice[f"{r['name']}, {name}"] = int(mine.sum())
	rows.append(("regions apart", not twice, f"{twice}"))
	# and together they fill her: her plating lies on or in one
	shell = np.concatenate([s.parts["hull"], s.parts["house"]])
	size = np.linalg.norm(np.cross(shell[:, 1] - shell[:, 0], shell[:, 2] - shell[:, 0]), axis=1)
	middle = shell.mean(1)
	low = np.any(list(held(regions, middle, 0.45).values()), 0)
	share = size[~low].sum() / size.sum()
	worst = middle[~low][np.argsort(-size[~low])[:4]].round(1).tolist()
	rows.append(("her plating within them", share < 0.03, f"{share * 100:.1f}% outside, at {worst}"))
	# nor does any reach out into the open air, where a round would burst on nothing
	places, names = outside(regions)
	alone = far(places, s.whole, AIR)
	rows.append((f"no region over {AIR} m from her", len(places) > 5000 and not alone.any(), f"{alone.sum()} of {len(places)} places, {sorted({str(n) for n in names[alone]})} at {places[alone][:3].round(1).tolist()}"))
	# every named thing stands in the one region that holds it
	things = {**{m["name"]: [m["pivot"]] for m in s.points["mounts"]}, **{m["name"]: [m["pivot"]] for m in s.points["directors"]}, **{r["name"]: [r["centre"]] for r in s.points["radars"]}}
	for c in s.points["cells"]:
		things.setdefault(c["group"], []).append(np.array(c["position"]) - (0, 0.05, 0))
	for t in s.points["launchers"]:
		things[t["name"]] = [np.array(q["position"]) - np.array(q["direction"]) * 0.3 for q in t["tubes"]]
	holders = {}
	for r in regions:
		for h in r["holds"]:
			holders.setdefault(h, []).append(r["name"])
	wrong = sorted(set(things) - set(holders)) + sorted(set(holders) - set(things) - WORDS) + [n for n in things if len(holders.get(n, [])) > 1] + sorted(WORDS - set(holders))
	rows.append(("everything held, and once", not wrong, f"{wrong}"))
	away = {}
	for name, points in things.items():
		inside = held([r for r in regions if name in r["holds"]], np.array(points, float), 0.12)
		if not inside or not np.any(list(inside.values()), 0).all():
			away[name] = holders.get(name)
	rows.append(("each thing inside the region that holds it", not away, f"{away}"))
	crowded = [r["name"] for r in regions if any(h.startswith(("director_", "radar_")) for h in r["holds"]) and len(r["holds"]) != 1]
	rows.append(("each radar and director alone in its region", not crowded, f"{crowded}"))
	return rows


def check_bow(s):
	# Her bow under the water, on her sisters out of it: how far her outline reaches at each height marked in
	# each photo, through that photo's camera
	rows, nodes = [], [n for n in s.parts if n in ("hull", "appendages")]
	fore = np.concatenate([s.parts[n] for n in nodes])
	fore = fore[fore[..., 0].min(1) > 40]
	for photo, seen in L["below"]["seen"].items():
		mesh, cut, lens = fore, seen.get("cut"), np.array(seen["camera"])
		if cut is not None:
			# the hull as the yard launched her, without what hangs under it
			across = (mesh[..., 1].min(1) < cut) & (mesh[..., 1].max(1) > cut)
			mesh = np.concatenate([mesh[mesh[..., 1].min(1) >= cut], *[[p for p in atlas.cut(t, 1, cut) if p[:, 1].mean() > cut] for t in mesh[across]]])
		flat = camera.project(lens, mesh.reshape(-1, 3), np.array(seen["middle"]))[0].reshape(-1, 3, 2)
		starts, ends = flat.reshape(-1, 2), np.roll(flat, -1, 1).reshape(-1, 2)
		metre = lens[0] / camera.project(lens, [(67, -4, 0)], np.array(seen["middle"]))[1][0]
		off = []
		for side, way in (("left", -1), ("right", 1)):
			for u, v in seen.get(side, ()):
				on = (starts[:, 1] - v) * (ends[:, 1] - v) < 0
				a, b = starts[on], ends[on]
				reach = a[:, 0] + (v - a[:, 1]) / (b[:, 1] - a[:, 1]) * (b[:, 0] - a[:, 0])
				off.append(((reach * way).max() - u * way) / metre if on.any() else math.inf)
		rows.append((f"outline in {photo}", max(map(abs, off)) < 0.2, f"{len(off)} heights, {min(off):+.2f} to {max(off):+.2f} m"))
	under = {n: float(t[..., 0].max()) for n, t in s.parts.items() if n != "hull" for t in [t[(t[..., 0].min(1) > 45) & (t[..., 1].max(1) < -1)]] if len(t)}
	i, corners = s.model.index["hull"], {}
	for (t, _), n in zip(s.model.meshes[i], s.model.normals[i]):
		here = (t[..., 0].min(1) > 55.8) & (t[..., 0].max(1) < 66.9) & (t[..., 1].max(1) < -1.6) & (np.abs(t[..., 2]).min(1) > 0.06)
		for p, q in zip(np.round(t[here].reshape(-1, 3), 4).tolist(), n[here].reshape(-1, 3)):
			corners.setdefault(tuple(p), []).append(q)
	split = max(((math.degrees(math.acos(max(-1.0, min(1.0, float((np.array(q) @ np.array(q).T).min()))))), p) for p, q in corners.items()), default=(math.nan, None))
	rows.append(("her dome shades as it curves", len(corners) > 500 and split[0] < 3, f"at most {split[0]:.1f} degrees between two normals at one corner, {split[1]}, of {len(corners)}"))
	rows.append(("her dome one skin with her", not under, f"{under} under her bow beside her own skin"))
	return rows


def check_paint(s):
	# The bronze's and the brass's metalness, painted as one value, still is one in the file: what light a
	# metal scatters goes by how far it falls short of 1, so a few levels' stray shows as blotches
	if not s.surfaces:
		return []   # a draft
	value, off = round(paint.METAL["bronze"] * 255), []
	for name, picture in s.surfaces.items():
		metal = picture[..., 2].astype(int)
		inside = np.abs(metal - value) < 26
		for step, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
			inside = inside & np.roll(inside, step, axis)
		inside = inside & worn(s.model, name.split("_")[-2], len(picture)) if inside.any() else inside
		off.extend(np.abs(metal[inside] - value))
	return [("bronze and brass one metalness", len(off) > 1000 and max(off) <= 1, f"{len(off)} texels, the furthest {max(off, default=-1)} levels from {value}")]


CHECKS = {"nodes": check_nodes, "mesh": check_mesh, "flush": check_flush, "seams": check_seams, "ends": check_ends, "sizes": check_sizes, "bow": check_bow, "muzzles": check_muzzles, "clear": check_clear, "turns": check_turns, "cells": check_cells, "below": check_below, "hangar": check_hangar, "regions": check_regions, "paint": check_paint}


def main():
	s = Ship(verify.Model(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), surfaces(sys.argv[1]))
	failed = 0
	for name in sys.argv[3:] or CHECKS:
		for what, good, told in CHECKS[name](s):
			failed += not good
			print(f"{'ok  ' if good else 'FAIL'} {name}: {what}: {told}", flush=True)
	print(f"{failed} failed")
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
