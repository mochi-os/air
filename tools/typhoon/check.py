# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built Typhoon against its facts: the exported triangles, posed by
# the joints its points file names and looked at from all round, never the
# numbers the build was given. And holds every guess in the facts, the panels,
# the paint and the build's own notes to the ledger here. Working frame,
# millimetres: aft of the nose tip, out to starboard, up from the nose tip.
#
# usage: python3 -B check.py MODEL.glb MODEL.json [--only GROUP,...] [--fewer]
#        python3 -B check.py --only ledger
# --fewer: a build without the faces nobody sees, which leaves out the groups that look for them (EVERY): a --whole build passes
# those, and same.py holds this one to it
import ast, json, re, sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import model as verify  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
SIDES = ((1, "right"), (-1, "left"))

# Every guess, by where its note stands (a facts entry, a panel, the paint's marks, a script), with how many times the
# word stands there: standing permission to guess what no source or photo shows (the user, 2026-12-07 and 2026-12-21)
GUESSES = {
	"facts.meteor.gravity": (2, "the balance, as far aft of the forward lug as the AIM-120's"),
	"facts.meteor.nozzle": (2, "the nozzle: no photo shows the tail end on"),
	"facts.asraam.gravity": (2, "the balance, between the warhead and the motor"),
	"facts.asraam.fuze": (1, "how deep the fuze windows' glass lies"),
	"facts.asraam.scuffs": (1, "the scuffs on its right side, the lower round's"),
	"facts.parachute.layout": (1, "the strap's and the lines' thickness, the cloth's swell and the loose parts behind"),
	"parachute.py": (2, "how it fills and how it lies once let go"),
	"facts.layout.pilot": (1, "the hips, a median man's below the photographed eye"),
	"facts.layout.vitals": (2, "where the fuel, the ammunition and the legs a round can hit lie, and how big they are"),
	"facts.shape.duct": (2, "the intake ducts behind their mouths"),
	"facts.shape.root": (1, "how high the crest of the fairing on the wing's root stands: its edge, its seams and the crest's place are off the photos"),
	"cockpit.left_console": (1, "the words on it: none is legible"),
	"cockpit.left_quarter": (1, "the words no photo shows legibly"),
	"cockpit.right_console": (1, "the aft panel, which no photo shows"),
	"cockpit.pedestal": (1, "the words of its left column of keys"),
	"markings": (24, "the wording of small stencils read only as smudges, those on the bombs' pylons among them, the fuel mark and the inner triangle; and what the middle of the targeting pod's pylon carries, in shade or behind a door in every photo"),
	"build.py": (2, "the empty jet's balance point, and every mechanism's time and order"),
	"carriage.py": (1, "the rear of the next pylon and where its launcher sits, and the release unit, hooks and rams of the targeting pod's, in its shade"),
	"cockpit.py": (3, "the pedals' place, how far they adjust, and where the throttles stand at full reheat"),
	"crew.py": (1, "how the pilot is folded into his clothes"),
	"exterior.py": (1, "the engine's front face, deep in the duct"),
	"far.py": (1, "the colour of the exhausts' mouths, in their shade, on the distant models"),
	"fittings.py": (4, "the insides of the wells, a fitting's inner side, how far out the probe stands and how far the hook drops"),
	"flex.py": (1, "the wing's rise, 110 mm at the tip at 9 g"),
	"front.py": (2, "the head-up unit's cheeks and what its two small knobs do"),
	"gear.py": (4, "how the main legs shorten to stow, the oleos' travel, the bays' roofs and what fills them"),
	"hands.py": (1, "the stick's and throttles' unseen sides and what each switch does"),
	"lining.py": (1, "the finishes' sheens"),
	"seat.py": (1, "what stands behind the seat"),
	"shell.py": (3, "the walls below the panels, the floor's height, and what lies under the canopy's shelf"),
}
WORD = re.compile(r"guess|by eye|estimat", re.I)

PAIRS = ("canard", "slat_inner", "slat_outer", "flaperon_inner", "flaperon_outer", "wing", "wing_outer")
DOWN = {"gear.doors": 0.5, "gear.nose": 1.0, "gear.main": 1.0}
POSES = {"at rest": {}, "gear down": DOWN, "opened": {**DOWN, "speedbrake": 1.0, "probe": 1.0, "hook": 1.0}}
ROUND = [(azimuth, elevation) for elevation in (-60, -20, 0, 10, 25, 65) for azimuth in range(0, 360, 45)]
TEXEL = 10.0      # how finely it is looked at from all round
FINER = 3.0       # and where that finds too much: a slit a grid line runs along counts for ten times its width
MOST = {"from behind": 12, "outside the doors": 0, "through the skin": 2, "past the skin": 30}     # cm² that may show of one part
GLASS = ("glass",)
CARRIED = ("rail", "pylon", "tank", "chaff")
ABOARD = ("cockpit", "cockpit_canopy", "canopy_jack", "canopy_jack_rod", "pilot")


# --- the ledger ----------------------------------------------------------------------
def counted():
	# {where: how many guesses its notes tell of}
	out = Counter()

	def walk(entry, path, depth):
		if isinstance(entry, dict):
			for k, v in entry.items():
				walk(v, path if len(path) == depth else [*path, k], depth)
		elif isinstance(entry, list):
			for v in entry:
				walk(v, path, depth)
		elif isinstance(entry, str):
			out[".".join(path)] += len(WORD.findall(entry))
	for k, v in FACTS.items():
		if k != "about":
			walk(v, ["facts", k], 3)
	for k, v in json.loads((HERE / "cockpit.json").read_text()).items():
		if k != "note":      # the file's own, on how it was measured
			walk(v, ["cockpit", k], 2)
	flags = lambda entry: sum(flags(v) for v in (entry.values() if isinstance(entry, dict) else entry)) + (isinstance(entry, dict) and entry.get("guess") is True) if isinstance(entry, (dict, list)) else 0
	out["markings"] = flags(json.loads((HERE / "markings.json").read_text()))
	for path in sorted(HERE.glob("*.py")):
		if path.name != "check.py":
			notes = (line[line.index("#") :] for line in path.read_text().splitlines() if "#" in line)
			out[path.name] = sum(len(WORD.findall(note)) for note in notes)
	return {k: n for k, n in out.items() if n}


def twice():
	# Names a script gives two meanings at its top level: the later silently takes the place of the earlier, for all that uses it
	out = []
	for path in sorted(HERE.glob("*.py")):
		names = Counter()
		for line in ast.parse(path.read_text()).body:
			if isinstance(line, (ast.FunctionDef, ast.ClassDef)):
				names[line.name] += 1
			elif isinstance(line, ast.Assign):
				names.update(n.id for target in line.targets for n in ast.walk(target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
		out += [f"{path.name}: {name}" for name, count in names.items() if count > 1 and not name.startswith("_")]
	return out


def ledger(*_):
	found, entered = counted(), {k: n for k, (n, _) in GUESSES.items()}
	wrong = sorted(k for k in found.keys() | entered.keys() if found.get(k, 0) != entered.get(k, 0))
	for k in wrong:
		print(f"  {k}: {found.get(k, 0)} in the notes, {entered.get(k, 0)} in the ledger")
	double = twice()
	for name in double:
		print(f"  given twice: {name}")
	return [("names a script gives two meanings", 0, len(double), 0), ("guesses the ledger and the notes tell of differently", 0, len(wrong), 0), ("places that tell of a guess", 25, len(found), 25)]


# --- geometry ------------------------------------------------------------------------
class Built:
	# The model and its points file, in the working frame
	def __init__(self, path, document):
		self.path, self.model, self.document = path, verify.Model(path), document
		at = document["frame"]["origin"]
		self.origin = np.array([at["station"], at.get("lateral", 0), at.get("height", 0)])
		self.joints = verify.joints(document)

	def place(self, p):
		p = np.asarray(p, float) * 1000
		return np.stack([-p[..., 0], p[..., 2], p[..., 1]], -1) + self.origin

	def parts(self, drives=None, glass=True, only=None):
		# {node: triangles}, wound so that their outside is where the normal points
		posed = verify.pose(self.joints, drives) if drives else None
		materials = only if only or glass else [m for m in {m for mesh in self.model.meshes for _, m in mesh} if m not in GLASS]
		return {k: self.place(v) for k, v in self.model.parts(posed, materials).items()}


def whole(parts):
	return np.concatenate(list(parts.values())), np.repeat(list(parts), [len(v) for v in parts.values()])


def off(points, tris):
	# How far each place stands from the nearest of the faces
	low, high = tris.min(1), tris.max(1)
	out = []
	for p in np.asarray(points, float):
		reach = 60.0
		while True:
			near = tris[((low < p + reach) & (high > p - reach)).all(1)]
			if len(near) or reach > 4000:
				break
			reach *= 2
		if not len(near):
			out.append(np.inf)
			continue
		a, b, c = near[:, 0], near[:, 1], near[:, 2]
		n = np.cross(b - a, c - a)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
		inside = np.ones(len(near), bool)
		best = np.full(len(near), np.inf)
		for u, v in ((a, b), (b, c), (c, a)):
			e = v - u
			t = np.clip(((p - u) * e).sum(1) / np.maximum((e * e).sum(1), 1e-9), 0, 1)
			best = np.minimum(best, np.linalg.norm(p - u - t[:, None] * e, axis=1))
			inside &= (np.cross(e, p - u) * n).sum(1) >= 0
		best[inside] = np.abs(((p - a) * n).sum(1))[inside]
		out.append(best.min())
	return np.array(out)


def looked(tris, azimuth, elevation, texel=TEXEL):
	# From far off one way: which face each lit pixel shows, and which faces turn to it
	shown, _, facing, _ = pictured(tris, azimuth, elevation, texel)
	return shown[shown >= 0], facing


def pictured(tris, azimuth, elevation, texel=TEXEL, kept=None):
	# The picture from far off one way: the face at each pixel, -1 for none, and how near it is; which faces turn to it; and
	# spot(pixels) -> the places they show.
	# kept(facing): the faces drawn, all without it. Faces are drawn in batches by their width and height on the picture
	a, toward = np.radians(azimuth), way(azimuth, elevation)
	right = np.array([np.sin(a), np.cos(a), 0.0])
	up = np.cross(toward, right)
	up *= np.sign(up[2]) or 1.0
	x, y, z = tris @ right / texel, tris @ up / texel, tris @ toward
	corner = x.min() - 1, y.min() - 1
	x, y = x - corner[0], y - corner[1]
	wide, tall = int(x.max()) + 3, int(y.max()) + 3
	area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
	facing = (np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]) @ toward) > 0
	left, foot = np.floor(x.min(1)).astype(int), np.floor(y.min(1)).astype(int)
	size = np.stack([np.ceil(x.max(1)).astype(int) - left, np.ceil(y.max(1)).astype(int) - foot], 1) + 1
	near, shown = np.full(wide * tall, -np.inf), np.full(wide * tall, -1)
	level = np.ceil(np.log2(np.maximum(size, 1))).astype(int)
	drawn = np.abs(area) > 1e-6
	if kept is not None:
		drawn &= kept(facing)
	for k in np.unique(level[drawn], axis=0):
		across, high = 2 ** k
		grid = np.stack(np.meshgrid(np.arange(across), np.arange(high)), -1).reshape(-1, 2)
		all_ = np.flatnonzero((level == k).all(1) & drawn)
		step = max(int(3e6 // (across * high)), 1)
		for i in (all_[j : j + step] for j in range(0, len(all_), step)):
			px, py = left[i][:, None] + grid[:, 0], foot[i][:, None] + grid[:, 1]
			dx, dy = px + 0.5 - x[i, 0][:, None], py + 0.5 - y[i, 0][:, None]
			v = (dx * (y[i, 2] - y[i, 0])[:, None] - (x[i, 2] - x[i, 0])[:, None] * dy) / area[i][:, None]
			u = ((x[i, 1] - x[i, 0])[:, None] * dy - dx * (y[i, 1] - y[i, 0])[:, None]) / area[i][:, None]
			hit = (v >= -1e-9) & (u >= -1e-9) & (u + v <= 1 + 1e-9)
			row, column = np.nonzero(hit)
			if not len(row):
				continue
			face = i[row]
			depth = z[face, 0] + v[hit] * (z[face, 1] - z[face, 0]) + u[hit] * (z[face, 2] - z[face, 0])
			cell = py[hit] * wide + px[hit]
			order = np.lexsort((depth, cell))
			cell, depth, face = cell[order], depth[order], face[order]
			last = np.append(cell[1:] != cell[:-1], True)
			cell, depth, face = cell[last], depth[last], face[last]
			better = depth > near[cell]
			near[cell[better]], shown[cell[better]] = depth[better], face[better]
	return shown, near, facing, lambda k: np.outer(k % wide + 0.5 + corner[0], right) * texel + np.outer(k // wide + 0.5 + corner[1], up) * texel + np.outer(near[k], toward)


# --- the groups ------------------------------------------------------------------------
def shape(built):
	# The outline's cited sizes, and the skin at every place the photos fix
	parts = built.parts({"load": 1.0})
	tris, _ = whole({k: v for k, v in parts.items() if k not in ABOARD})
	size = {k: FACTS["overall"][k]["value"] for k in ("length", "span", "height")}
	low = built.parts({**DOWN, "load": 1.0, **{f"oleo.{leg}": built.document["points"]["gear"][leg]["static"] for leg in ("nose", "left", "right")}})
	ground = min(low[f"gear_{leg}_wheel"][..., 2].min() for leg in ("left", "right"))
	pods = []
	for _, word in SIDES:     # on the plain lengths between their blisters, which stand out further
		p = parts[f"pod_{word}"]
		s = p[..., 0]
		pods.append(np.abs(p[((s > 11350) & (s < 11750) | (s > 12320) & (s < 12700)).all(1)][..., 1]).max())
	rows = [("length, the air data probe left out", size["length"], np.ptp(tris[..., 0]) - max(0.0, -tris[..., 0].min()), 40), ("span over the pods", size["span"], sum(pods), 40),
		("fin tip over the ground", size["height"], tris[..., 2].max() - ground, 90)]
	points = {k: v for k, v in FACTS["layout"]["points"].items() if k not in UNBUILT}
	miss = off([v["at"] for v in points.values()], tris)
	miss = np.abs(miss - [MIDDLES.get(k, (0,))[0] for k in points])
	slack = np.array([20 + 2 * np.linalg.norm(v["uncertainty"]) for v in points.values()])
	for k, d, s in sorted(zip(points, miss, slack), key=lambda r: r[2] - r[1]):
		if d > s:
			print(f"  {k}: {d:.0f} off the skin, {s:.0f} allowed")
	return rows + [(f"of {len(points)} places the photos fix, off the skin", 0, int((miss > slack).sum()), 0), ("median miss of those places", 0, float(np.median(miss)), 12)]


# Places the photos fix that no face stands at, and why; and those in the middle of something, how far from its faces
UNBUILT = {}
MIDDLES = {"infrared_ball_left": (80, "the round ball's middle"), "slot_top_right": (60, "midway across the slot behind the fin's scoop")}


def pairs(built):
	parts, rows = built.parts(), []
	for name in PAIRS:
		a, b = (np.unique(np.round(parts[f"{name}_{word}"].reshape(-1, 3), 2), axis=0) for word in ("left", "right"))
		if name == "wing":     # further in, the starboard one runs into the gun's fairing
			a, b = (p[np.abs(p[:, 1]) > 1135] for p in (a, b))
		miss = max(verify.nearest(p[:: max(len(p) // 700, 1)] * [1, -1, 1], q)[0].max() for p, q in ((a, b), (b, a)))
		rows.append((f"{name}: its pair mirrored", 0, float(miss), 2))
	return rows


def reach(tris, places, side):
	# How far out the skin stands to one side, square across from places (station, height)
	out, tris = [], tris[(tris[..., 1] * side > 0).all(1)]
	for s, z in places:
		near = tris[((tris[..., 0].min(1) <= s) & (tris[..., 0].max(1) >= s) & (tris[..., 2].min(1) <= z) & (tris[..., 2].max(1) >= z))]
		(ax, ay, az), (bx, by, bz), (cx, cy, cz) = (near[:, k].T for k in range(3))
		area = (bx - ax) * (cz - az) - (cx - ax) * (bz - az)
		good = np.abs(area) > 1e-6
		v = ((s - ax) * (cz - az) - (cx - ax) * (z - az))[good] / area[good]
		u = ((bx - ax) * (z - az) - (s - ax) * (bz - az))[good] / area[good]
		hit = (v >= -1e-6) & (u >= -1e-6) & (u + v <= 1 + 1e-6)
		y = np.abs(ay[good] + v * (by - ay)[good] + u * (cy - ay)[good])[hit]
		out.append(y.max() if len(y) else 0.0)
	return np.array(out)


def height(tris, places):
	# The highest the skin stands at places (station, out)
	turned = tris[..., [0, 2, 1]]
	low = turned[..., 1].min() - 1.0
	return reach(turned - [0, low, 0], [(s, y) for s, y in places], 1) + low


def roots(built):
	# Each wing's root by its own photos: the gun's fairing to starboard, and to port the plain wall as far as the wing's own nose
	facts, skin = FACTS["shape"]["root"], built.parts()["airframe"]
	bulb = np.array([k for k in facts["starboard"]["line"] if 5553 <= k[0] <= 5919])
	wall = np.array(facts["wall"]["line"], float)
	stations = np.arange(5480.0, 5760, 40)
	plain = np.interp(stations, wall[:, 0], wall[:, 2])
	right = reach(skin, bulb[:, [0, 3]], 1) - bulb[:, 2]
	port = np.concatenate([reach(skin, [(s, z) for s in stations], -1) - plain for z in (-560, -604, -640)])
	rows = []
	for word, side in (("right", 1), ("left", -1)):
		wing, off, rise = built.parts()[f"wing_{word}"], [], []
		for s, *_, edge in (k for k in facts["shelf"]["line"] if 8500 <= k[0] <= 11700):
			y = np.arange(edge - 60, edge + 121, 3.0)
			top = height(wing, [(s, a * side) for a in y])
			plain = np.polyval(np.polyfit(y[y > edge + 30], top[y > edge + 30], 1), y)
			proud = top - plain
			off.append(y[proud > 4].max() - edge if (proud > 4).any() else -60)
			rise.append(proud.max())
		off = np.array(off)
		rows += [(f"{word}: the root fairing's edge on the wing off its photos, at the worst", 0, float(off[np.abs(off).argmax()]), 15),
			(f"{word}: the least the fairing's crest stands over the wing", 45, float(min(rise)), 15)]
	return rows + [("starboard: the gun fairing's crest off its photos, at the worst", 0, float(right[np.abs(right).argmax()]), 15),
		("port: the wall ahead of the wing off its photos, at the worst", 0, float(port[np.abs(port).argmax()]), 15)]


def legs(built):
	# The wheels where the photos have them, the tyres as wide as the photos', and the main ones level
	import gear
	parts, rows = built.parts(DOWN), []
	for node, spec, side in (("gear_nose_wheel", gear.NOSE, 1), ("gear_right_wheel", gear.MAIN, 1), ("gear_left_wheel", gear.MAIN, -1)):
		p = parts[node].reshape(-1, 3)
		at, want = (p.min(0) + p.max(0)) / 2, np.array(spec["wheel"]) * [1, side, 1]
		rows += [(f"{node}: {what}", want[i], at[i], 25) for i, what in ((0, "station"), (1, "side"), (2, "height"))]
		rows.append((f"{node}: across", 2 * spec["radius"], np.ptp(p[:, 0]), 12))
	return rows + [("main tyres level", 0, abs(parts["gear_left_wheel"][..., 2].min() - parts["gear_right_wheel"][..., 2].min()), 1)]


def rigged(built):
	joints, model = built.document["joints"], built.model
	return [("nodes resting turned", 0, len(model.rotated()), 0), ("joints without a node", 0, len(set(joints) - {n["name"] for n in model.nodes}), 0),
		("axes not of unit length", 0, sum(abs(np.linalg.norm(j["axis"]) - 1) > 1e-3 for j in joints.values() if "axis" in j), 0),
		("keys out of order", 0, sum(any(a[0] >= b[0] for a, b in zip(j["keys"], j["keys"][1:])) for j in joints.values() if "keys" in j), 0),
		("joints on one side alone", 0, sum(k.replace("left", "?").replace("right", "left").replace("?", "right") not in joints for k in joints), 0)]


def closed(built):
	# From all round: no face shown from behind, as an opening would show it, but where the right one lies just behind it;
	# nothing of the stowed gear outside its shut doors, but through the slot the skin leaves behind the nose door; and nothing
	# aboard through the skin or the glass, nor more of it past them than a seam shows
	rows = []
	for pose, drives in POSES.items():
		tris, names = whole(built.parts(drives))
		inside, own = np.isin(names, ABOARD), np.array([n.startswith("gear_") and "_door" not in n for n in names])
		most = {kind: {} for kind in MOST}

		def showing(azimuth, elevation, texel):
			# {(kind, part): cm²} of what should not show, one way
			shown, near, facing, spot = pictured(tris, azimuth, elevation, texel)
			lit = np.flatnonzero(shown >= 0)
			face = shown[lit]
			found = {}
			back = ~facing[face] & (sloping(tris[face], azimuth, elevation) > 0.02)     # one seen edge on shows nothing
			if back.any():
				behind = pictured(tris, azimuth, elevation, texel, kept=lambda facing: facing)[1]
				found["from behind"] = back & (near[lit] - behind[lit] > 5)
			if inside[face].any():
				behind = pictured(tris, azimuth, elevation, texel, kept=lambda facing: facing & ~inside)[1]
				gap = near[lit] - behind[lit]
				found["through the skin"], found["past the skin"] = inside[face] & (gap < 100), inside[face] & (gap >= 100)
			if not drives and own[face].any():
				found["outside the doors"] = own[face] & ~slotted(spot(lit), azimuth, elevation)
			return {(kind, name): count * texel ** 2 / 100 for kind, seen in found.items() for name, count in zip(*np.unique(names[face[seen]], return_counts=True))}
		for azimuth, elevation in ROUND:
			found = showing(azimuth, elevation, TEXEL)
			if any(size > MOST[kind] for (kind, _), size in found.items()):
				found = showing(azimuth, elevation, FINER)
			for (kind, name), size in found.items():
				if size > most[kind].get(name, (0,))[0]:
					most[kind][name] = size, azimuth, elevation
		for words, allowed in MOST.items():
			bad = {k: v for k, v in most[words].items() if v[0] > allowed}
			for name, (size, azimuth, elevation) in sorted(most[words].items(), key=lambda r: -r[1][0])[:4]:
				print(f"  {pose}: {name}: {size:.0f} cm2 {words}, from azimuth {azimuth}, elevation {elevation}")
			if words != "outside the doors" or not drives:
				rows.append((f"{pose}: parts seen {words}", 0, len(bad), 0))
	return rows


def behind(built):
	# A missile from all round, its fins straight and turned: no face shown from behind. The game draws none of those, and same.py
	# misses them too, so a rim wound the wrong way is a hole in both of what it compares
	rows, texel = [], 2.0
	for pose, drives in (("at rest", {}), ("fins turned", {"control": 0.5})):
		tris, names = whole(built.parts(drives))
		most = {}
		for azimuth, elevation in ROUND:
			shown, near, facing, spot = pictured(tris, azimuth, elevation, texel)
			lit = np.flatnonzero(shown >= 0)
			face = shown[lit]
			back = ~facing[face] & (sloping(tris[face], azimuth, elevation) > 0.02)
			if not back.any():
				continue
			hidden = pictured(tris, azimuth, elevation, texel, kept=lambda facing: facing)[1]
			back &= near[lit] - hidden[lit] > 2
			at = spot(lit)
			for name, count in zip(*np.unique(names[face[back]], return_counts=True)):
				if count > most.get(name, (0,))[0]:
					most[name] = count, azimuth, elevation, at[back & (names[face] == name)].mean(0).round(0).tolist()
		for name, (count, azimuth, elevation, at) in sorted(most.items(), key=lambda r: -r[1][0]):
			print(f"  {pose}: {name}: {count * texel ** 2:.0f} mm2 from behind, from azimuth {azimuth}, elevation {elevation}, about {at}")
		rows.append((f"{pose}: mm² of one part seen from behind", 0, float(max([v[0] for v in most.values()], default=0)) * texel ** 2, 40))
	return rows


def way(azimuth, elevation):
	a, e = np.radians(azimuth), np.radians(elevation)
	return np.array([-np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])


def sloping(tris, azimuth, elevation):
	# How far each face turns to or from the way it is seen, 0 edge on
	n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	return np.abs(n @ way(azimuth, elevation)) / np.maximum(np.linalg.norm(n, axis=1), 1e-9)


def slotted(at, azimuth, elevation):
	# Whether a place is seen one way through the slot in the skin behind the shut nose door
	toward = way(azimuth, elevation)
	if toward[2] > -0.1:
		return np.zeros(len(at), bool)
	s, y = (at + toward * ((-1155 - at[:, 2]) / toward[2])[:, None])[:, :2].T
	return (s > 6925) & (s < 7100) & (np.abs(y) < 215)


def sewn(built):
	# Two lofts of one part that meet share every corner: one standing on the other's edge leaves a crack that shows as dots.
	# The parts aboard stand within a millimetre of each other on purpose, and are left out
	import mesh
	most, count = {}, 0
	for name, tris in built.parts().items():
		if name in ABOARD:
			continue
		area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
		part = mesh.Part()
		tris = tris[area > 1e-3]
		part.vertices, part.faces = tris.reshape(-1, 3), np.arange(3 * len(tris)).reshape(-1, 3).tolist()
		_, _, rows = mesh.hairlines(part, 0.5, 0.02)     # a frame's lining lies 0.7 behind it
		if rows:
			count, most[name] = count + len(rows), (len(rows), max(r[-1] for r in rows))
	for name, (n, d) in sorted(most.items(), key=lambda r: -r[1][0])[:12]:
		print(f"  {name}: {n} corners on another surface's edge and not its own, up to {d:.2f} mm off it")
	return [("corners where a part's surfaces meet that only one of them has", 0, count, 350)]     # 248 at the sharp ends of slots and lips; 9,151 unsewn


def held(built):
	# Every separate piece touches another, and so on back to the airframe. Flat marks, panes and dark patches lie up to
	# 2.5 mm off what carries them, to be seen clear of it
	import touching
	tris, own, nodes = [], [], []
	for node, t in built.parts().items():
		t = t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-3]
		if len(t):
			piece = touching.pieces(t)
			tris.append(t)
			own.append(piece + len(nodes))
			nodes += [node] * (piece.max() + 1)
	if len(nodes) < 1000:
		sys.exit(f"held: only {len(nodes)} pieces")
	found, each = touching.loose(np.concatenate(tris), np.concatenate(own), 3.0)
	for off_, group in found[:12]:
		p = np.concatenate([each[k] for k in group]).reshape(-1, 3)
		most = nodes[max(group, key=lambda k: len(each[k]))]
		print(f"  {most}: {len(group)} pieces about {((p.min(0) + p.max(0)) / 2).round().astype(int).tolist()}, {np.ptp(p, axis=0).round().astype(int).tolist()} in size, {off_:.1f} mm from anything")
	return [("groups of pieces that nothing holds up", 0, len(found), 0)]


def lined(built):
	# What a shut main door carries on its inside (its box, its ribs, the latches that hold it) stays inside its skin
	inner, every = built.parts(only=("fittings",)), built.parts()
	least, most, rows = (8600, 0, -1500), (10000, 2300, -600), []
	for word, side in (("right", 1), ("left", -1)):
		doors = [f"gear_{word}_door_body", f"gear_{word}_door_leg"]
		outer = built.parts(only=("nose", "aft", "wings", "lamp"))
		tris = np.concatenate([outer[n] for n in doors] + [t for n, t in every.items() if n not in doors])
		own = np.concatenate([inner[n] for n in doors])
		both = np.concatenate([own, tris]) * [1, side, 1]
		near = ((both.max(1) > least) & (both.min(1) < most)).all(1)
		count = int(near[: len(own)].sum())
		seen = max((looked(both[near], a, e, 4.0)[0] < count).sum() for a, e in ((90, -85), (90, -45), (270, -45), (0, -35), (180, -35)))
		rows.append((f"at rest: the {word} main doors' insides seen outside them, cm2", 0, float(seen * 16 / 100), 2.5))
	return rows


def places(built):
	# The points file's places against the shape they name
	p, rows = built.document["points"], []
	eye = built.place(p["eye"])
	rows += [(f"eye: {what}", want, at, 1) for what, want, at in zip(("station", "side", "height"), FACTS["layout"]["pilot"]["eye"], eye)]
	posed = built.parts(DOWN)
	for leg, node in (("nose", "gear_nose_wheel"), ("left", "gear_left_wheel"), ("right", "gear_right_wheel")):
		q = posed[node].reshape(-1, 3)
		rows.append((f"{leg} axle's place off its wheel's middle", 0, float(np.linalg.norm(((q.min(0) + q.max(0)) / 2 - built.place(p["gear"][leg]["axle"]))[[0, 2]])), 15))
	return rows + [("gun: lines ahead from its bore that meet the jet", 0, bore(built, built.place(p["gun"]["muzzle"])), 0)] + lamps(built)


def met(tris, start, way):
	# What a line from a place meets: how far off, and whether each face is seen from behind
	a, e, f = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	h = np.cross(way, f)
	size = (e * h).sum(1)
	good = np.abs(size) > 1e-6
	a, e, f, h, size = (v[good] for v in (a, e, f, h, size))
	q = np.cross(start - a, e)
	u, v, r = ((start - a) * h).sum(1) / size, q @ way / size, (f * q).sum(1) / size
	hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (r > 1e-6)
	return r[hit], size[hit] < 0


def slung(built):
	# The pylons a bomb or the targeting pod hangs from: the bombs' own and the pod's against the photos, and a store's seat under each against its floor and its feet
	rows, parts, points = [], built.parts(), built.document["points"]["hardpoints"]
	bombs, pod = FACTS["shape"]["bombs"], FACTS["shape"]["centre"]

	def cut(tris, axis, at):
		# Where a part's faces cross a plane
		side = tris[..., axis] - at
		out = []
		for i, j in ((0, 1), (1, 2), (2, 0)):
			k = np.flatnonzero(side[:, i] * side[:, j] < 0)
			share = (side[k, i] / (side[k, i] - side[k, j]))[:, None]
			out.append(tris[k, i] + share * (tris[k, j] - tris[k, i]))
		return np.concatenate(out)
	for number, own, middle in (("7", bombs, (8000, -950)), ("8", bombs, (8000, -950)), ("13", pod, (9600, -1300))):
		tris = parts[f"pylon_{number}"]
		readings = np.mean([v for v in own["edge"]["photos"].values()], 0)
		miss = [cut(tris, 2, z)[:, 0].min() - s for z, s in zip(own["edge"]["heights"], readings)]
		rows.append((f"{number}: its front edge at {len(miss)} heights off the photos' at the worst", 0, max(miss, key=abs), 15))
		rows.append((f"{number}: thickness", own["thick"], np.ptp((lambda p: p[np.abs(p[:, 2] - middle[1]) < 60])(cut(tris[(np.abs(tris[..., 2] - middle[1]) < 250).any(1)], 0, middle[0]))[:, 1]), 8))
		for s, z in own["floor"]:
			rows.append((f"{number}: its floor at {s:g}", z, (lambda p: p[(own is bombs) | (np.abs(p[:, 1]) > 50), 2].min())(cut(tris, 0, s)), 8))     # the pod's by its sides, clear of the release unit between them
		for z, s in own.get("rear", ()):
			rows.append((f"{number}: its rear edge at {z:g}", s, cut(tris, 2, z)[:, 0].max(), 15))
	for number, own in (("3", bombs), ("4", bombs), ("7", bombs), ("8", bombs), ("13", pod)):
		tris, seat, half = parts[f"pylon_{number}"], points[number]["store"], own["store"] / 2
		at, along, up = built.place(seat["top"]), *(built.place(seat[k]) - built.origin for k in ("forward", "up"))
		along, up = along / np.linalg.norm(along), up / np.linalg.norm(up)
		gaps = [min(met(tris, at + along * d + up, up)[0], default=999) + 1 for d in ((-250, 0, 120, 250) if own is pod else (-200, -100, 100, 200))]     # the pod's between its hooks, its rams and its feet
		rows.append((f"{number}: from a store's crown to the floor over it, the least and the most of four places", own["gap"], max(gaps, key=lambda g: abs(g - own["gap"])), 3))
		below = tris[((tris - at) @ up > -60).all(1) & ((tris - at) @ up < 15).all(1)]     # its feet and their like, by the store's shoulders
		share = np.stack([np.repeat(np.arange(9), 9), np.tile(np.arange(9), 9)], 1) / 8
		share = share[share.sum(1) <= 1]
		p = (below[:, :1] + share[:, :1] * (below[:, 1:2] - below[:, :1]) + share[:, 1:] * (below[:, 2:] - below[:, :1])).reshape(-1, 3) - at + up * half
		away = np.linalg.norm(p - (p @ along)[:, None] * along, axis=1)
		for flank, word in ((1, "starboard"), (-1, "port")):
			for end, name in ((1, "forward"), (-1, "aft")):
				k = (p[:, 1] * flank > 50) & (p @ along * end > 0) & (np.abs(p @ along) < 400) & (p @ up < half - 12)
				rows.append((f"{number}: its {name} foot to {word} from a store's skin", 0, away[k].min(initial=999) - half, 4))
	return rows


def vitals(built):
	# What a round can hit inside lies in the shape: lines out all round from each volume's middle pass nothing within its radius,
	# and the last thing each meets is a skin it leaves by. The legs' ends are the drawn wheels' middles
	tris, rows, p = whole({k: v for k, v in built.parts().items() if not k.startswith(CARRIED)})[0], [], built.document["points"]["vitals"]
	for kind, count in (("engines", 2), ("tanks", 6), ("belts", 1)):
		rows.append((f"{kind}: how many", count, len(p[kind]), 0))
		close = outside = 0
		for volume in p[kind]:
			a, b, r = built.place(volume["a"]), built.place(volume["b"]), volume["radius"] * 1000
			along = (b - a) / np.linalg.norm(b - a)
			one = np.cross(along, [0, 0, 1.0])
			one /= np.linalg.norm(one)
			two = np.cross(one, along)
			crossing = lambda way, at: tris[((tris @ way).min(1) <= at @ way) & ((tris @ way).max(1) >= at @ way)]     # the faces a flat cut there goes through
			cuts = [(start, crossing(along, start), [one * np.cos(k) + two * np.sin(k) for k in np.linspace(0.1, 0.1 + 2 * np.pi, 16, endpoint=False)]) for start in np.linspace(a, b, 7)]
			ends = [(a, crossing(one, a), [-along]), (b, crossing(one, b), [along])][: 1 if kind == "engines" else 2]     # an engine's own pipe is open behind
			for start, near, ways in cuts + ends:
				for way_ in ways:
					far, behind = met(near, start, way_)
					close += bool(len(far) and far.min() < r)
					outside += not (len(far) and behind[far.argmax()])
		rows += [(f"{kind}: lines that meet something inside them", 0, close, 0), (f"{kind}: lines that do not leave through a skin", 0, outside, 0)]
	posed = built.parts(DOWN)
	for volume, leg in zip(p["legs"], ("nose", "left", "right"), strict=True):
		q = posed[f"gear_{leg}_wheel"].reshape(-1, 3)
		rows.append((f"{leg} leg's foot off its wheel's middle", 0, float(np.linalg.norm((q.min(0) + q.max(0)) / 2 - built.place(volume["b"]))), 25))
	return rows


def torn(built):
	# A wing's outer half and what is left of the wing, apart: each closed where it broke, everything outboard gone with it and nothing
	# else, and no crack between them while they are whole
	nodes, parts, rows, taken = built.model.nodes, built.parts(), [], {}
	index = {n["name"]: i for i, n in enumerate(nodes)}

	def below(i):
		return {nodes[i]["name"]}.union(*(below(k) for k in nodes[i].get("children", ())))
	for _, word in SIDES:
		taken[word] = below(index[built.document["points"]["sheds"][word]]) & parts.keys()
		side = 1 if word == "right" else -1
		outboard = {n for n, t in parts.items() if (t[..., 1] * side).min() > 3200}
		for name in sorted(taken[word] ^ outboard):
			print(f"  {word}: {name} {'goes with the wing from inboard of the break' if name in taken[word] else 'stays in the air where the wing was'}")
		rows += [(f"{word}: parts a torn wing takes", 7, len(taken[word]), 0), (f"{word}: parts it takes from inboard, or leaves in the air", 0, len(taken[word] ^ outboard), 0)]
		edges = []
		for node in (f"wing_{word}", f"wing_outer_{word}"):     # the corners of the wall that closes each there: what faces along the span between the slats' joint and the flaperons'
			tris = parts[node][((np.abs(parts[node][..., 1]) > 3255) & (np.abs(parts[node][..., 1]) < 3465)).all(1)]
			n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
			edges.append(np.unique(np.round(tris[np.abs(n[:, 1]) > 0.8 * np.linalg.norm(n, axis=1)].reshape(-1, 3), 3), axis=0))
		apart = max(verify.nearest(a, b)[0].max() for a, b in (edges, edges[::-1])) if min(map(len, edges)) > 40 else np.inf
		rows.append((f"{word}: the two broken edges apart, mm", 0, float(apart), 0.02))
		for what, some, outward in (("what is left", (f"wing_{word}", f"slat_inner_{word}", f"flaperon_inner_{word}"), 1), ("what is torn off", taken[word], -1)):     # each from the side it broke on
			tris, _ = whole({n: parts[n] for n in some})
			most = 0
			for azimuth, elevation in ((a, e) for e in (-45, 0, 35) for a in (0, 45, 90, 135, 180)):
				azimuth *= side * outward
				shown, near, facing, spot = pictured(tris, azimuth, elevation)
				lit = np.flatnonzero(shown >= 0)
				face, at = shown[lit], np.abs(spot(lit)[:, 1])
				back = ~facing[face] & (sloping(tris[face], azimuth, elevation) > 0.02) & (at > 2700) & (at < 4000)
				if back.any():
					behind = pictured(tris, azimuth, elevation, kept=lambda facing: facing)[1]
					most = max(most, int((back & (near[lit] - behind[lit] > 5)).sum()))
			rows.append((f"{word}: {what}, seen from behind at the break, cm2", 0, most * TEXEL ** 2 / 100, 12 * TEXEL ** 2 / 100))
	return rows


LAMPS = {("position", "red"): "port", ("position", "green"): "starboard", ("position", "white"): "tail", ("strobe", "red"): "strobe"}     # the finishes the engine lights (engine.ts LENSES)


def lamps(built):
	# How far each position light and beacon of the points file stands from glass the engine lights in its colour
	rows = []
	for name, light in built.document["points"]["lights"].items():
		if light["kind"] in ("position", "strobe"):
			glass = built.parts(only=(LAMPS[light["kind"], light["colour"]],))
			far = float(off(built.place(light["position"])[None], np.concatenate([t.reshape(-1, 3, 3) for t in glass.values()]))[0]) if any(len(t) for t in glass.values()) else 1e4
			rows.append((f"{name}: off the glass that lights with it", 0, far, 60))
	return rows


BORE = 13.5     # half the BK-27's calibre


def bore(built, at):
	# How many lines straight ahead from the rim and the middle of the gun's bore pass through the jet, its gear up
	t = np.concatenate([q.reshape(-1, 3, 3) for q in built.parts().values()])
	t = t[(t[..., 0].min(1) < at[0] - 1) & (np.abs(t - at)[..., 1:].min(1) < 2000).all(1)]
	a, b, c = t[:, 0], t[:, 1], t[:, 2]
	cross = lambda p, q: p[:, 1] * q[:, 2] - p[:, 2] * q[:, 1]
	flat = cross(b - a, c - a)
	a, b, c, flat = (v[np.abs(flat) > 1e-6] for v in (a, b, c, flat))
	met = 0
	for r, turn in [(0.0, 0.0)] + [(BORE, q) for q in np.radians(np.arange(0, 360, 15))]:
		o = at + np.array([0, r * np.cos(turn), r * np.sin(turn)])
		u, v = cross(o - a, c - a) / flat, cross(b - a, o - a) / flat
		s = a[:, 0] + u * (b - a)[:, 0] + v * (c - a)[:, 0]
		met += bool(((u >= 0) & (v >= 0) & (u + v <= 1) & (s < at[0] - 1)).any())
	return met


def dressed(built):
	# Every sheet's picture there, nothing see-through but the glass
	import build
	names = {m for mesh in built.model.meshes for _, m in mesh}
	return [("materials the engine does not know", 0, len(names - set(build.SHEETS) - build.APART), 0), ("sheets no part wears", 0, len(set(build.SHEETS) - names), 0)]


def shaded(built):
	# Each corner's shading in the file against its own face: a bake taken from the cache once left whole parts with another's
	import sighted
	return sighted.shaded(built.path) + bent(built.path)


def bent(path):
	# Each corner's shading at full load against its shading at rest, turned as its own face turns with the bending wing. A long
	# narrow face tips on its own as its long edge sags: that counts only where it stands a corner off by more than lean.py may
	import flex
	import lean
	document, _, read = flex.opened(path)
	unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)

	def framed(t):
		along, out = unit(t[:, 1] - t[:, 0]), unit(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]))
		return np.stack([along, np.cross(out, along), out], 1)
	most, count, load = 0.0, 0, max(flex.LOADS)
	for mesh in document["meshes"]:
		for piece in (p for p in mesh["primitives"] if p.get("targets")):
			at, by, f = piece["attributes"], piece["targets"][0], read(piece["indices"], 1)[:, 0].astype(int).reshape(-1, 3)
			p, n, move = (read(i, 3).astype(float) for i in (at["POSITION"], at["NORMAL"], by["POSITION"]))
			turn = read(by["NORMAL"], 3).astype(float) if "NORMAL" in by else np.zeros_like(n)
			before, after = p[f], (p + load * move)[f]
			long = np.linalg.norm(before - np.roll(before, -1, 1), axis=2).max(1)
			wide = np.linalg.norm(np.cross(before[:, 1] - before[:, 0], before[:, 2] - before[:, 0]), axis=1) / np.maximum(long, 1e-12)
			turned = np.einsum("nki,nkj->nij", framed(after), framed(before))
			off = np.arccos(np.clip((np.einsum("nij,ncj->nci", turned, unit(n)[f]) * unit(n + load * turn)[f]).sum(2), -1, 1)).max(1)
			most, count = max(most, float(np.degrees(off[wide * np.sin(off) > lean.OFF].max(initial=0)))), count + int((wide > 0.001).sum())
	if count < 1000:
		sys.exit(f"shaded: only {count} faces bend")
	return [(f"at {load:g} g: corners of the bent wings shaded off as their skin turns, degrees at the worst", 0, most, 2)]


GROUPS = {"ledger": ledger, "shape": shape, "pairs": pairs, "roots": roots, "legs": legs, "rigged": rigged, "closed": closed, "lined": lined, "sewn": sewn, "held": held, "places": places, "slung": slung, "vitals": vitals, "torn": torn, "dressed": dressed, "shaded": shaded}
MISSILE = {"behind": behind}
EVERY = ("pairs", "lined", "sewn", "held", "torn")      # what touches, meets or mirrors behind what covers it


def suited(document):
	# The groups for what the points file describes: a missile sheds nothing
	return MISSILE if document and "sheds" not in document.get("points", {"sheds": 0}) else GROUPS


def main():
	arguments, only = sys.argv[1:], None
	if "--only" in arguments:
		i = arguments.index("--only")
		only = arguments[i + 1].split(",")
		del arguments[i : i + 2]
	fewer = "--fewer" in arguments
	arguments = [a for a in arguments if a != "--fewer"]
	document = json.loads(Path(arguments[1]).read_text()) if len(arguments) > 1 else None
	groups = suited(document)
	only = [g for g in only or groups if not fewer or g not in EVERY]
	unknown = set(only) - set(groups)
	if unknown:
		sys.exit(f"no such group: {', '.join(sorted(unknown))}")
	built = None
	if arguments:
		built = Built(arguments[0], document)
	elif only != ["ledger"]:
		sys.exit("a model and its points file are needed")
	failed = 0
	for group in only:
		rows = groups[group](built)
		if not rows:
			sys.exit(f"{group}: measured nothing")
		for what, expected, measured, slack in rows:
			good = abs(measured - expected) <= slack
			failed += not good
			print(f"{'ok' if good else 'FAIL':5}{group}: {what}: {measured:.5g} against {expected:.5g} (+/- {slack:g})", flush=True)
	sys.exit(1 if failed else 0)


if __name__ == "__main__":
	main()
