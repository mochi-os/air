# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built F-16 against its facts: the exported triangles, posed by the
# joints its points file names and looked at from all round, never the numbers
# the build was given. And holds every guess in the facts, the markings and the
# build's own notes to the ledger here. Inches: FS (aft), BL (to starboard), WL.
#
# usage: python3 -B check.py MODEL.glb MODEL.json [--plus] [--only GROUP,...]
#        python3 -B check.py --only ledger
import json, os, re, sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import aft  # noqa: E402
import flex  # noqa: E402
import model as verify  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
SIDES = ((1, "right"), (-1, "left"))
INCH = 0.0254

# Every guess, by where its note stands (a facts entry, the markings, a script), with how many times the word stands
# there: standing permission to guess what no source or photo shows (the user, 2026-12-07 and 2026-12-21)
GUESSES = {
	"agm88.fin": (1, "how thick the HARM's fins are"),
	"agm88.gravity": (1, "where the HARM balances"),
	"agm88.hangers": (1, "the forward hanger's width, both hangers' heights, the aft one's inner side, and how wide the post its launcher's cable plugs into is"),
	"agm88.tail": (1, "how deep the cover stands in the HARM's nozzle"),
	"agm88.wing": (1, "how thick the HARM's wings are"),
	"facts.body.lines": (3, "the strake's underside ahead of FS 252 and the foot of the body's wall ahead of FS 215, which no photo reads"),
	"facts.aft.tailpipe": (1, "how wide the turbine is, how far ahead of the flameholder it stands, and the cone on its hub"),
	"facts.duct": (2, "where the engine's face stands, how the duct runs back to it and how thick the lip is"),
	"facts.fittings": (1, "a fitting's thickness and its edges' rounding, where only its place could be read"),
	"facts.fittings.belly_vents": (1, "how deep the belly's vents are"),
	"facts.fittings.fin_bulge": (1, "the bulge's height at the fin's foot, and its twin to starboard"),
	"facts.fittings.gun": (2, "how far the fairing over the gun's muzzle stands out"),
	"facts.fittings.hook": (1, "how far the hook swings, the depth of its recess and what stands ahead of its pivot"),
	"facts.fittings.outlet_belly": (1, "the belly outlet's height and inner corner"),
	"facts.fittings.receptacle": (1, "the receptacle's depth and its door's angle"),
	"facts.fittings.shelf_light": (1, "the shelf light's height and length"),
	"facts.fittings.vent_shoulder": (1, "how deep the shoulder's vent is"),
	"facts.fittings.vents": (1, "how deep the vents are"),
	"facts.fittings.wing_swelling": (1, "how high the swelling under the wing stands"),
	"facts.pit": (1, "the cockpit's floor, bulkhead and deck"),
	"facts.pit.layout": (1, "the same, and where the stick and the throttle stand"),
	"facts.stores": (1, "what stands behind each pylon's visible face"),
	"facts.stores.inner": (1, "the tank pylon's thickness"),
	"facts.stores.line": (2, "the middle pylon's thickness, and that it is open behind the braces; the tank's flat tail, after the wing tanks'"),
	"facts.stores.launcher": (1, "the launcher's rail: its depth and its lips"),
	"facts.stores.middle": (1, "the bomb rack's works and the bulge round it"),
	"facts.stores.outer": (1, "where the outer pylon's box starts to widen"),
	"facts.stores.harm": (1, "the HARM launcher's shoe and track where the hangers hide them, and what stands in its two ends"),
	"facts.stores.seats": (1, "how close a missile's back lies under its rail"),
	"facts.stores.sniper": (2, "the tracker under the Sniper; the point its head turns about and its two fields of view"),
	"facts.stores.tip": (1, "how thick the wingtip light's bulb is"),
	"facts.undercarriage.doors": (1, "the main doors' openings, 0.4 to 0.5 in wider than read so that the wheels pass"),
	"facts.undercarriage.main": (2, "what the main well hides: the strut's and brace's tops, the swing, the wheel's turn, the jack"),
	"facts.undercarriage.nose": (1, "how high the nosewheel lies stowed and where its brace stands"),
	"facts.undercarriage.stroke": (1, "the legs' travel past where the photos have them"),
	"facts.vitals": (1, "where the fuel and the ammunition's drum lie inside, and how thick the legs are to a round"),
	"crew.py": (1, "how the pilot is folded into the clothes"),
	"exterior.py": (1, "how many vanes and blades the engine's front shows"),
	"flex.py": (1, "the wing's rise, 6 in at the tip at 9 g"),
	"gear.py": (1, "none of its own: it points to the undercarriage's notes"),
	"markings": (10, "the foot of Korea's darker grey under the nose, the middle line of its lead-in marks, the ventral fins', pylons' and launchers' stencils, some panels below, the tanks' bands"),
	"paint.py": (1, "which greys Pakistan's jets wear, from their tones side by side"),
	"pit.py": (1, "the canopy's strut"),
	"places.py": (2, "the eye the cockpit is laid out for, and which nose lamp lands and which taxis"),
}
WORD = re.compile(r"guess|by eye|estimat", re.I)

PARKED = {"gear.doors": 1.0, "gear.nose": 1.0, "gear.main": 1.0, "oleo.left": 0.1905, "oleo.right": 0.1905, "oleo.nose": 0.17526}
LADEN = {"stores": 1.0}
POSES = {"at rest": {}, "laden": LADEN, "gear down": PARKED | LADEN, "opened": PARKED | {"speedbrake": 1.0, "receptacle": 1.0, "hook": 1.0, "canopy": 1.0}}
ROUND = [(azimuth, elevation) for elevation in (-60, -20, 0, 25, 65) for azimuth in range(0, 360, 45)]
TEXEL = 0.4      # how finely it is looked at from all round
PATCH = 6        # the most pixels of it that may hang together before it is an opening: 1 sq in
GLASS = ("glass", "hud")
ABOARD = ("cockpit", "cockpit_canopy", "pilot")
PAIRS = ("wing", "wing_outer", "flap_leading", "flap_leading_outer", "flaperon", "flaperon_outer", "stabilator", "speedbrake_{}_upper", "speedbrake_{}_lower", "gear_{}_door", "gear_{}_wheel")
STATIONS = ((1, 9, "rail"), (2, 8, "pylon"), (2, 8, "rail"), (3, 7, "pylon"), (4, 6, "pylon"), (4, 6, "tank"))


# --- the ledger ----------------------------------------------------------------------
def counted():
	# {where: how many guesses its notes tell of}
	out = Counter()

	def walk(entry, path):
		if isinstance(entry, dict):
			for k, v in entry.items():
				walk(v, path if len(path) == 3 or not isinstance(v, (dict, list)) else [*path, k])
				if k == "guess":
					out[".".join(path)] += 1
		elif isinstance(entry, list):
			for v in entry:
				walk(v, path)
		elif isinstance(entry, str):
			out[".".join(path)] += len(WORD.findall(entry))
	for k, v in FACTS.items():
		if k != "about":
			walk(v, ["facts", k])
	walk(json.loads((HERE / "agm88.json").read_text()), ["agm88"])
	marks = json.loads((HERE / "markings.json").read_text())["groups"]
	out["markings"] = sum(bool(WORD.search(json.dumps({k: v for k, v in g.items() if k != "marks"}))) for g in (marks.values() if isinstance(marks, dict) else marks))
	for path in sorted(HERE.glob("*.py")):
		if path.name not in ("check.py", "test_check.py"):
			notes = [line[line.index("#") :] if "#" in line else line for line in path.read_text().splitlines() if "#" in line or '"""' in line]
			out[path.name] = sum(len(WORD.findall(note)) for note in notes)
	return {k: n for k, n in out.items() if n}


def ledger(*_):
	found, entered = counted(), {k: n for k, (n, _) in GUESSES.items()}
	wrong = sorted(k for k in found.keys() | entered.keys() if found.get(k, 0) != entered.get(k, 0))
	for k in wrong:
		print(f"  {k}: {found.get(k, 0)} in the notes, {entered.get(k, 0)} in the ledger")
	return [("guesses the ledger and the notes tell of differently", 0, len(wrong), 0)]


# --- geometry ------------------------------------------------------------------------
class Built:
	# The model and its points file, in the working frame
	def __init__(self, path, document, plus):
		self.model, self.document, self.plus = verify.Model(path), document, plus
		at = document["frame"]["origin"]
		self.origin = np.array([at["station"], at["buttline"], at["waterline"]])
		self.joints = verify.joints(document)
		self.path, self.lit = path, None

	def place(self, p):
		p = np.asarray(p, float) / INCH
		return np.stack([-p[..., 0], p[..., 2], p[..., 1]], -1) + self.origin

	def parts(self, drives=None, only=None):
		# {node: triangles}, wound so that their outside is where the normal points; only: of these materials
		posed = verify.pose(self.joints, drives) if drives else None
		names = {m for mesh in self.model.meshes for _, m in mesh}
		return {k: self.place(v) for k, v in self.model.parts(posed, sorted(names & set(only)) if only else None).items() if len(v)}

	def finishes(self, node):
		# The material of each of a node's triangles, in the order parts() has them
		mesh = self.model.meshes[next(n["mesh"] for n in self.model.nodes if n["name"] == node)]
		return np.repeat([m for _, m in mesh], [len(t) for t, _ in mesh])


def struck(p, tris):
	# Whether a line straight ahead from a place meets any of the faces
	a, b, c = (tris[tris[..., 0].min(1) < p[0] - 0.05][:, k] for k in range(3))
	cross = lambda q, r, s: (q[..., 1] - s[..., 1]) * (r[..., 2] - s[..., 2]) - (r[..., 1] - s[..., 1]) * (q[..., 2] - s[..., 2])
	flat = cross(a, b, c)
	a, b, c, flat = (v[np.abs(flat) > 1e-9] for v in (a, b, c, flat))
	u, v = cross(p, b, c) / flat, cross(a, p, c) / flat
	x = u * a[:, 0] + v * b[:, 0] + (1 - u - v) * c[:, 0]
	return bool(((u >= 0) & (v >= 0) & (u + v <= 1) & (x < p[0] - 0.05)).any())


def whole(parts):
	return np.concatenate(list(parts.values())), np.repeat(list(parts), [len(v) for v in parts.values()])


def off(points, tris):
	# How far each place stands from the nearest of the faces
	low, high = tris.min(1), tris.max(1)
	out = []
	for p in np.asarray(points, float).reshape(-1, 3):
		reach = 3.0
		while True:
			near = tris[((low < p + reach) & (high > p - reach)).all(1)]
			if len(near) or reach > 200:
				break
			reach *= 2
		if not len(near):
			out.append(np.inf)
			continue
		a, b, c = near[:, 0], near[:, 1], near[:, 2]
		n = np.cross(b - a, c - a)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
		inside, best = np.ones(len(near), bool), np.full(len(near), np.inf)
		for u, v in ((a, b), (b, c), (c, a)):
			e = v - u
			t = np.clip(((p - u) * e).sum(1) / np.maximum((e * e).sum(1), 1e-12), 0, 1)
			best = np.minimum(best, np.linalg.norm(p - u - t[:, None] * e, axis=1))
			inside &= (np.cross(e, p - u) * n).sum(1) >= 0
		best[inside] = np.abs(((p - a) * n).sum(1))[inside]
		out.append(best.min())
	return np.array(out)


def looked(tris, azimuth, elevation, texel=TEXEL):
	# From far off one way: which face each lit pixel shows, and which faces turn to it. Faces are drawn in batches by
	# their size on the picture
	a, e = np.radians(azimuth), np.radians(elevation)
	toward = np.array([-np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])
	right = np.array([np.sin(a), np.cos(a), 0.0])
	up = np.cross(toward, right)
	up *= np.sign(up[2]) or 1.0
	x, y, z = tris @ right / texel, tris @ up / texel, tris @ toward
	x, y = x - x.min() + 1, y - y.min() + 1
	wide, tall = int(x.max()) + 3, int(y.max()) + 3
	area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
	facing = (np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]) @ toward) > 0
	left, foot = np.floor(x.min(1)).astype(int), np.floor(y.min(1)).astype(int)
	size = np.maximum(np.ceil(x.max(1)).astype(int) - left, np.ceil(y.max(1)).astype(int) - foot) + 1
	near, shown = np.full(wide * tall, -np.inf), np.full(wide * tall, -1)
	level = np.ceil(np.log2(np.maximum(size, 1))).astype(int)
	for k in np.unique(level[np.abs(area) > 1e-6]):
		n = 2 ** int(k)
		grid = np.stack(np.meshgrid(np.arange(n), np.arange(n)), -1).reshape(-1, 2)
		all_ = np.flatnonzero((level == k) & (np.abs(area) > 1e-6))
		step = max(int(3e6 // n**2), 1)
		for i in (all_[j : j + step] for j in range(0, len(all_), step)):
			px, py = left[i][:, None] + grid[:, 0], foot[i][:, None] + grid[:, 1]
			dx, dy = px + 0.5 - x[i, 0][:, None], py + 0.5 - y[i, 0][:, None]
			v = (dx * (y[i, 2] - y[i, 0])[:, None] - (x[i, 2] - x[i, 0])[:, None] * dy) / area[i][:, None]
			u = ((x[i, 1] - x[i, 0])[:, None] * dy - dx * (y[i, 1] - y[i, 0])[:, None]) / area[i][:, None]
			hit = (v >= -1e-9) & (u >= -1e-9) & (u + v <= 1 + 1e-9)
			row, _ = np.nonzero(hit)
			if not len(row):
				continue
			face = i[row]
			depth = z[face, 0] + v[hit] * (z[face, 1] - z[face, 0]) + u[hit] * (z[face, 2] - z[face, 0]) + facing[face] * 1e-6      # on the very edge two faces share, the one turned to the eye
			cell = py[hit] * wide + px[hit]
			order = np.lexsort((depth, cell))
			cell, depth, face = cell[order], depth[order], face[order]
			last = np.append(cell[1:] != cell[:-1], True)
			cell, depth, face = cell[last], depth[last], face[last]
			better = depth > near[cell]
			near[cell[better]], shown[cell[better]] = depth[better], face[better]
	return shown.reshape(tall, wide), facing


def largest(rows, columns):
	# The most of these pixels that hang together: an opening is a patch, where an outline's sampling leaves lone ones
	left, most = set(zip(rows.tolist(), columns.tolist())), 0
	while left:
		stack, n = [left.pop()], 0
		while stack:
			i, j = stack.pop()
			n += 1
			for c in ((i + u, j + v) for u in (-1, 0, 1) for v in (-1, 0, 1)):
				if c in left:
					left.remove(c)
					stack.append(c)
		most = max(most, n)
	return most


# --- the groups ------------------------------------------------------------------------
def shape(built):
	# The outline's cited sizes, and its edges where the photo solve has them
	parts = built.parts()
	skin, big = parts["airframe"], FACTS["overall"]
	tris, _ = whole({k: v for k, v in parts.items() if k not in ABOARD})
	low = built.parts(PARKED)
	ground = min(low[f"gear_{leg}_wheel"][..., 2].min() for leg in ("left", "right"))
	fin = np.concatenate([skin[(skin[..., 0] > 400).all(1)], parts["rudder"]])
	rows = [("nose probe's tip, FS", FACTS["datum"]["probe"]["value"], tris[..., 0].min(), 0.5), ("length, probe to fin tip", big["length"]["value"], fin[..., 0].max() - tris[..., 0].min(), 2.5),
		("span over the launchers", big["span"]["launchers"]["value"] / INCH, np.ptp(tris[..., 1]), 1.5), ("fin tip over the ground", big["height"]["value"] / INCH, fin[..., 2].max() - ground, 6.0)]
	surfaces = FACTS["surfaces"]
	for name, node, plan in (("wing", ("flap_leading_{}", "flap_leading_outer_{}", "wing_outer_{}"), "leading"), ("wing", ("wing_outer_{}", "flaperon_{}", "flaperon_outer_{}"), "trailing"), ("tailplane", ("stabilator_{}",), "leading"), ("tailplane", ("stabilator_{}",), "trailing")):
		line, miss = np.array(surfaces[name][plan], float), []
		reach = np.linspace(62, 172, 12) if name == "wing" else np.linspace(48, 98, 9)
		along = lambda q, side: np.hypot(q[..., 1] - side * surfaces[name]["place"]["from"][1], q[..., 2] - surfaces[name]["place"]["from"][0]) + surfaces[name]["place"]["at"] if name == "tailplane" else np.abs(q[..., 1])
		for side, word in SIDES:
			q = np.concatenate([parts[n.format(word)] for n in node])
			b = along(q, side)
			for at in reach:
				near = (b.min(1) <= at) & (b.max(1) >= at)
				cut = []
				for i, j in ((0, 1), (1, 2), (2, 0)):
					run = b[near, j] - b[near, i]
					t = (at - b[near, i]) / np.where(run == 0, 1, run)
					s = q[near, i, 0] + t * (q[near, j, 0] - q[near, i, 0])
					cut.append(s[(t >= 0) & (t <= 1) & (run != 0)])
				cut = np.concatenate(cut)
				miss.append((cut.min() if plan == "leading" else cut.max()) - np.interp(at, line[:, 0], line[:, 1]))
		miss = np.array(miss)
		rows.append((f"{name}'s {plan} edge off its line, at the worst", 0, float(miss[np.abs(miss).argmax()]), 1.0))
	return rows


def pairs(built):
	parts, rows = built.parts(LADEN), []
	twins = [((n if "{}" in n else n + "_{}").format("left"), (n if "{}" in n else n + "_{}").format("right")) for n in PAIRS] + [(f"{kind}_{a}", f"{kind}_{b}") for a, b, kind in STATIONS]
	for left, right in twins:
		a, b = (np.unique(np.round(parts[n].reshape(-1, 3), 3), axis=0) * [1, -1, 1] for n in (left, right))
		miss = max(off(p[:: max(len(p) // 700, 1)], parts[n]).max() for p, n in ((a, right), (b, left)))     # to its faces: each side is thinned by itself, so their corners differ
		rows.append((f"{right}: mirrors its twin", 0, float(miss), 0.1))
	return rows


def legs(built):
	# The wheels parked where the photos have them, and folded inside the skin's outline
	parts, rows, u = built.parts(PARKED), [], FACTS["undercarriage"]
	for node, axle, across, side in (("gear_nose_wheel", u["nose"]["axle"], 18.0, 1), ("gear_right_wheel", u["main"]["axle"], 27.75, 1), ("gear_left_wheel", u["main"]["axle"], 27.75, -1)):
		p = parts[node].reshape(-1, 3)
		at, want = (p.min(0) + p.max(0)) / 2, np.array(axle) * [1, side, 1]
		rows += [(f"{node}: {what}", want[i], at[i], 1.0) for i, what in ((0, "station"), (1, "buttline"), (2, "waterline"))]
		rows.append((f"{node}: across", across, np.ptp(p[:, 0]), 0.5))
	return rows + [("main tyres level", 0, abs(parts["gear_left_wheel"][..., 2].min() - parts["gear_right_wheel"][..., 2].min()), 0.05)]


def rigged(built):
	joints, model = built.document["joints"], built.model
	twin = lambda k: re.sub(r"_(\d)$", lambda m: f"_{10 - int(m[1])}", k.replace("left", "?").replace("right", "left").replace("?", "right")) if not k.startswith("nozzle_petal") else k
	alone = [k for k in joints if twin(k) not in joints]
	return [("nodes resting turned", 0, len(model.rotated()), 0), ("joints without a node", 0, len(set(joints) - {n["name"] for n in model.nodes}), 0),
		("axes not of unit length", 0, sum(abs(np.linalg.norm(j["axis"]) - 1) > 1e-3 for j in joints.values() if "axis" in j), 0),
		("keys out of order", 0, sum(any(a[0] >= b[0] for a, b in zip(j["keys"], j["keys"][1:])) for j in joints.values() if "keys" in j), 0),
		("joints on one side alone", 0, len(alone), 0), ("conformal tanks", 2 if built.plus else 0, sum(k.startswith("conformal_") for k in joints), 0)]


def closed(built):
	# From all round: no face shown from behind, as an opening would show it (the engine draws glass from both sides); nothing of the stowed gear outside its shut
	# doors; and nothing aboard outside the skin and the glass
	rows = []
	for pose, drives in POSES.items():
		parts = built.parts(drives)
		if pose == "at rest":     # what the loadout hides
			parts = {k: v for k, v in parts.items() if built.document["joints"].get(k, {}).get("motion") != "show"}
		tris, names = whole(parts)
		clear = np.concatenate([np.isin(built.finishes(k), GLASS) for k in parts])
		most = {"backs": {}, "gear": {}, "aboard": {}}
		aboard = np.isin(names, ABOARD)
		stowed = np.char.startswith(names, "gear_") & (np.char.find(names, "_door") < 0) & (pose in ("at rest", "laden"))
		for azimuth, elevation in ROUND:
			shown, facing = looked(tris, azimuth, elevation)
			lit = shown >= 0
			at = np.argwhere(lit)
			face = shown[lit]
			for where, picked in (("backs", ~facing[face] & ~clear[face]), ("aboard", aboard[face]), ("gear", stowed[face])):
				part = names[face[picked]]
				for name in np.unique(part):
					count = largest(*at[picked][part == name].T)
					if count > most[where].get(name, (0,))[0]:
						most[where][name] = count, azimuth, elevation
		for kind, words, allowed in (("backs", "from behind", PATCH), ("gear", "outside the doors", PATCH), ("aboard", "outside the skin", PATCH)):
			if kind == "gear" and pose not in ("at rest", "laden") or kind == "aboard" and pose == "opened":
				continue
			bad = {k: v for k, v in most[kind].items() if v[0] > allowed}
			for name, (count, azimuth, elevation) in sorted(bad.items(), key=lambda r: -r[1][0]):
				print(f"  {pose}: {name}: {count * TEXEL ** 2:.1f} sq in {words}, from azimuth {azimuth}, elevation {elevation}")
			rows.append((f"{pose}: parts seen {words}", 0, len(bad), 0))
	return rows


def torn(built):
	# A wing broken off: what falls is there, all of the wing outboard of the break is of it, and what is left of the
	# wing and what falls are each closed from all round
	nodes, laden, sheds, rows = built.model.nodes, built.parts(LADEN), built.document["points"]["sheds"], []
	bl = FACTS["surfaces"]["wing"]["break"]["bl"]
	for side, word in SIDES:
		below = [sheds[word]]
		for k in below:
			below += [nodes[c]["name"] for n in nodes if n["name"] == k for c in n["children"]]
		falls = {k: v for k, v in laden.items() if k in below}
		stays = {k: v for k, v in laden.items() if k not in below}
		wing, skins = ("wing_", "flap_leading_", "flaperon_", "rail_"), ("wing_", "flap_leading_", "flaperon_")
		rows.append((f"{word}: parts of the wing that fall", 6, sum(k.startswith(wing) for k in falls), 0))
		rows.append((f"{word}: what is left of the wing reaches", bl, max(float((v[..., 1] * side).max()) for k, v in stays.items() if k.startswith(wing)), 0.05))
		rows.append((f"{word}: what falls starts at", bl, min(float((v[..., 1] * side).min()) for k, v in falls.items()), 0.05))
		for what, parts in (("the jet", stays), ("the piece", falls)):
			parts = {k: v for k, v in parts.items() if k.startswith(skins) and k.endswith(word)}
			if not parts:
				rows.append((f"{word}: parts of {what} seen from behind", 0, 1, 0))     # nothing there to look at
				continue
			root = laden["airframe"]     # the body beside the wing's root, which hides the open ends there
			tris, names = whole(parts | ({"": root[(np.abs(root[..., 0] - 330) < 110).all(1) & (np.abs(root[..., 1] * side - 38) < 22).all(1)]} if what == "the jet" else {}))
			bad = {}
			for azimuth, elevation in ROUND:
				if what == "the jet" and np.sin(np.radians(azimuth)) * side < -0.01:     # from beyond the body
					continue
				shown, facing = looked(tris, azimuth, elevation)
				at = np.argwhere(shown >= 0)
				face = shown[shown >= 0]
				picked = ~facing[face] & (names[face] != "")
				for name in np.unique(names[face[picked]]):
					count = largest(*at[picked][names[face[picked]] == name].T)
					if count > bad.get(name, (PATCH,))[0]:
						bad[name] = count, azimuth, elevation
			for name, (count, azimuth, elevation) in bad.items():
				print(f"  torn {word}: {name}: {count * TEXEL ** 2:.1f} sq in from behind, from azimuth {azimuth}, elevation {elevation}")
			rows.append((f"{word}: parts of {what} seen from behind", 0, len(bad), 0))
	return rows


def met(tris, start, r, a):
	# The FS of the first thing met by a line that goes forward along the nozzle's axis from FS start, at a radius and angle: -inf for nothing
	y, z = np.broadcast_arrays(r * np.cos(a), r * np.sin(a))
	low, high, reach = tris.min(1), tris.max(1), np.hypot(tris[..., 1], tris[..., 2])      # only the faces near a line
	tris = tris[(low[:, 0] < start) & (low[:, 1] <= y.max()) & (high[:, 1] >= y.min()) & (low[:, 2] <= z.max()) & (high[:, 2] >= z.min()) & (reach.min(1) <= np.max(r) + 1) & (reach.max(1) >= np.min(r) - 0.01)]
	out = np.full(len(y), -np.inf)
	for lot in np.array_split(tris, max(1, len(tris) * len(y) // 4_000_000)) if len(tris) else ():
		p, q, s = lot[:, 0], lot[:, 1] - lot[:, 0], lot[:, 2] - lot[:, 0]
		area = q[:, 1] * s[:, 2] - q[:, 2] * s[:, 1]
		with np.errstate(divide="ignore", invalid="ignore"):
			u = ((y[:, None] - p[:, 1]) * s[:, 2] - (z[:, None] - p[:, 2]) * s[:, 1]) / area
			v = (q[:, 1] * (z[:, None] - p[:, 2]) - q[:, 2] * (y[:, None] - p[:, 1])) / area
			at = p[:, 0] + u * q[:, 0] + v * s[:, 0]
			out = np.maximum(out, np.where((u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (at < start), at, -np.inf).max(1))
	return out


def tailpipe(built):
	# What stands inside the nozzle, by lines run forward along its axis: the blades, the flameholder and its arms, and
	# their breadths as the camera of dvids7405930 sees them
	t, skin = FACTS["aft"]["tailpipe"], built.parts()["airframe"]
	near = skin - np.stack([0 * skin[..., 0], 0 * skin[..., 0], aft.middle(skin[..., 0])], -1)      # heights from the nozzle's own axis
	near = near[(near[..., 0] > 440).all(1) & (np.hypot(near[..., 1], near[..., 2]) < 20).any(1)]
	around = np.linspace(0, 2 * np.pi, 2880, endpoint=False) + 1e-4
	runs = lambda there: int((there & ~np.roll(there, 1)).sum())
	hub, tip, at = t["turbine"]["hub"], t["turbine"]["tip"], t["turbine"]["at"]
	disc = met(near, at + 0.2, hub + 0.3 * (tip - hub), around)
	held = lambda r: met(near, 540, r, around) > t["holder"]["at"] - 3
	rows = [("the turbine's blades", 60, runs(disc > at - 2.2), 0), ("the flameholder's arms outside its ring", 12, runs(held(14.0)), 0), ("its arms inside", 12, runs(held(9.6)), 0), ("the longer of them", 6, runs(held(7.4)), 0)]
	clear = np.radians(15.0 + 1e-3)      # between two arms
	r = np.arange(3, 18.9, 0.01)
	line = met(near, 540, r, clear)
	gone = lambda pick: (float(r[pick].min()), float(r[pick].max())) if pick.any() else (0.0, 0.0)
	inner, outer = gone((line > t["holder"]["at"] - 2.6) & (line < t["holder"]["at"] + 1) & (r > 10.4) & (r < 14))
	seen = lambda breadth, station: breadth / (t["camera"] - station)
	rows.append(("its ring's outer edge from the photo's camera", 0.1655, seen(outer, t["holder"]["at"]), 0.003))
	rows.append(("its ring's inner edge over the outer", 0.863, inner / outer if outer else 0, 0.01))
	rim = gone(met(near, t["liner"]["rim"] + 0.8, r, clear) > t["liner"]["rim"] - 0.5)[0]
	rows.append(("the liner's rim from the photo's camera", 0.5835, seen(rim, t["liner"]["rim"]), 0.012))
	rows.append(("the turbine's hub over its blades' reach", 0.525, hub_over(near, at, around), 0.012))
	rows.append(("how far ahead of the nozzle's lip the turbine stands", FACTS["aft"]["nozzle"]["exit"] - at, FACTS["aft"]["nozzle"]["exit"] - float(np.median(met(near, 540, 9.0, np.radians(15 + 30 * np.arange(12)) + 0.02))), 2.5))
	last = t["liner"]["lips"][-1]      # from just aft of a step, inside the ring that starts there
	rows.append(("the liner's step nearest its rim faces aft at", last, float(met(near, last + 0.75, np.array([t["liner"]["radius"] - t["liner"]["step"] / 2]), clear)[0]), 0.1))
	return rows


def hub_over(near, at, around):
	# The blades' inner reach over their outer, by where the blades start and stop round the turbine
	r = np.arange(5.5, 14.5, 0.02)
	near = near[(near[..., 0] > at - 2.5).any(1) & (near[..., 0] < at + 0.2).all(1)]
	blades = np.array([(met(near, at + 0.2, v, around[::12]) > at - 2.2).mean() for v in r])
	some = r[(blades > 0.2) & (blades < 0.8)]
	return float(some.min() / some.max()) if len(some) else 0.0


def within(p, tris):
	# Whether each place lies inside the skin: a face above it, one below and one to either side
	out, low, high = np.ones(len(p), bool), tris.min(1), tris.max(1)
	for axis in (1, 2):
		u, v = [i for i in range(3) if i != axis]
		some = np.flatnonzero((low[:, u] <= p[:, u].max()) & (high[:, u] >= p[:, u].min()) & (low[:, v] <= p[:, v].max()) & (high[:, v] >= p[:, v].min()))
		for k, q in enumerate(p):
			a, b, c = tris[some[(low[some, u] <= q[u]) & (high[some, u] >= q[u]) & (low[some, v] <= q[v]) & (high[some, v] >= q[v])]].transpose(1, 0, 2)
			area = (b[:, u] - a[:, u]) * (c[:, v] - a[:, v]) - (c[:, u] - a[:, u]) * (b[:, v] - a[:, v])
			area[area == 0] = np.inf
			s = ((q[u] - a[:, u]) * (c[:, v] - a[:, v]) - (c[:, u] - a[:, u]) * (q[v] - a[:, v])) / area
			t = ((b[:, u] - a[:, u]) * (q[v] - a[:, v]) - (q[u] - a[:, u]) * (b[:, v] - a[:, v])) / area
			met = (a[:, axis] + s * (b[:, axis] - a[:, axis]) + t * (c[:, axis] - a[:, axis]))[(s >= -1e-9) & (t >= -1e-9) & (s + t <= 1 + 1e-9) & np.isfinite(area)]
			out[k] &= bool((met > q[axis]).any() and (met < q[axis]).any())
	return out


def vitals(built):
	# What a round finds inside: within the skin, clear of the duct and of each other; and the legs on their struts
	v, rows = built.document["points"]["vitals"], []
	skin = np.concatenate([t for k, t in built.parts().items() if k in ("airframe", "canopy") or k.startswith(("gear_nose_door", "gear_left_door", "gear_right_door", "wing_", "speedbrake_"))])
	duct = np.array(FACTS["duct"]["path"], float)
	held = {f"{kind} {c['index']}": (built.place(c["a"]), built.place(c["b"]), c["radius"] / INCH) for kind in ("engines", "tanks", "belts") for c in v[kind]}
	for kind, count in (("engines", 1), ("tanks", 7), ("belts", 1), ("legs", 3)):
		rows.append((f"{kind} there", count, len(v[kind]), 0))
	turn = np.linspace(0, 2 * np.pi, 12, endpoint=False)
	for name, (a, b, r) in held.items():
		along = (b - a) / np.linalg.norm(b - a)
		one = np.cross(along, np.eye(3)[np.abs(along).argmin()])
		one /= np.linalg.norm(one)
		ring = np.cos(turn)[:, None] * one + np.sin(turn)[:, None] * np.cross(along, one)
		p = np.concatenate([a + (b - a) * t + r * ring for t in np.linspace(0, 1, 5)] + [end + way * r * (np.sin(k) * along + np.cos(k) * way * ring) for end, way in ((a, -1), (b, 1)) for k in (np.pi / 4, np.pi / 2)])
		rows.append((f"{name}: places outside the skin", 0, int((~within(p, skin)).sum()), 0))
		if not name.startswith("engines"):
			middle, wide, high = (np.interp(p[:, 0], duct[:, 0], duct[:, i], left=1e9 if i == 1 else None) for i in (1, 2, 3))
			ahead = p[:, 0] < duct[-1, 0]
			rows.append((f"{name}: places in the duct", 0, int((ahead & ((p[:, 1] / wide) ** 2 + ((p[:, 2] - middle) / high) ** 2 < 1)).sum()), 0))
	names, t = list(held), np.linspace(0, 1, 60)[:, None]
	gap = min(np.linalg.norm((held[m][0] + (held[m][1] - held[m][0]) * t)[:, None] - (held[n][0] + (held[n][1] - held[n][0]) * t)[None], axis=2).min() - held[m][2] - held[n][2] for i, m in enumerate(names) for n in names[i + 1 :])
	rows.append(("one in another, at the worst", 0, max(0.0, -float(gap)), 0.05))
	parked = built.parts(PARKED)
	for leg, word in zip(v["legs"], ("nose", "left", "right")):
		wheel = parked[f"gear_{word}_wheel"].reshape(-1, 3)
		rows.append((f"{word} leg's foot off its wheel's middle", 0, float(np.linalg.norm((wheel.min(0) + wheel.max(0)) / 2 - built.place(leg["b"]))), 1.0))
		strut = np.concatenate([t.reshape(-1, 3) for k, t in parked.items() if k.startswith(f"gear_{word}_") and "door" not in k])
		rows.append((f"{word} leg's head off its strut", 0, float(np.linalg.norm(strut - built.place(leg["a"]), axis=1).min()), 4.0))
	return rows


def lit(path):
	# {node that bends: its corners' places, their moves at 1 g, their normals and those' turns at 1 g, (n, 3, 3) each}
	document, _, read = flex.opened(path)
	out = {}
	for name, _, p in flex.pieces(document):
		face, to = read(p["indices"], 1)[:, 0].astype(int).reshape(-1, 3), p["targets"][0]
		every = [read(i, 3).astype(float)[face] if i is not None else np.zeros((len(face), 3, 3)) for i in (p["attributes"]["POSITION"], to["POSITION"], p["attributes"]["NORMAL"], to.get("NORMAL"))]
		out[name] = [np.concatenate(v) for v in zip(out[name], every)] if name in out else every
	return out


def loaded(built):
	# At 9 g each corner of the wing is shaded as its own face has turned with the bend
	unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
	rows = []
	for name, (rest, move, normal, turn) in sorted((built.lit or lit(built.path)).items()):
		load, normal = np.interp(9.0, *np.array(built.joints[name]["morphs"]["flex"]["keys"], float).T), unit(normal)
		before, after = (np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) for p in (rest, rest + load * move))
		edge = np.linalg.norm(rest - np.roll(rest, 1, 1), axis=2).max(1)
		broad = np.linalg.norm(before, axis=1) / np.maximum(edge, 1e-9) > np.maximum(0.003, 0.6 * edge**2)     # metres: a sliver's turn is noise, and a long narrow face's the bend along it
		before, after = unit(before)[:, None], unit(after)[:, None]
		axis = np.cross(before, after)
		carried = normal + np.cross(axis, normal) + np.cross(axis, np.cross(axis, normal)) / (1 + (before * after).sum(-1, keepdims=True))
		flat = broad[:, None] & ((normal * before).sum(-1) > np.cos(np.radians(5)))
		if flat.any():
			rows.append((f"{name}: its shading off its bent skin at 9 g, degrees", 0, float(np.degrees(np.arccos(np.clip((carried * unit(normal + load * turn)).sum(-1)[flat], -1, 1))).max()), 0.5))
	return rows


def places(built):
	# The points file's places against the shape they name
	p, rows = built.document["points"], []
	parked, laden, lit = built.parts(PARKED), built.parts(LADEN), built.parts(LADEN, ("port", "starboard", "port_clear", "starboard_clear", "tail_clear", "flash", "formation", "lamp"))
	for leg in ("nose", "left", "right"):
		q = parked[f"gear_{leg}_wheel"].reshape(-1, 3)
		rows.append((f"{leg} axle's place off its wheel's middle", 0, float(np.linalg.norm((q.min(0) + q.max(0)) / 2 - built.place(p["gear"][leg]["axle"]))), 1.0))
	rows.append(("ground under the main tyres", min(parked[f"gear_{w}_wheel"][..., 2].min() for w in ("left", "right")), built.place([0, p["ground"], 0])[2], 0.3))
	for name, light in p["lights"].items():
		rows.append((f"{name} off its lens", 0, float(off(built.place(light["position"]), lit[light.get("node", "airframe")])[0]), 1.2))
	muzzle = built.place(p["gun"]["muzzle"])
	rows.append(("the gun's muzzle off the port strake", 0, float(off(muzzle, laden["airframe"])[0]), 2.5))      # it stands over the middle of the port's hollow, which is wider than that
	turns = np.radians(np.arange(0, 360, 45))
	lines = [muzzle + [0, 0.45 * np.cos(t), 0.45 * np.sin(t)] for t in turns]      # a round 20 mm across, and a little over
	rows.append(("lines ahead of the gun that meet the jet", 0, sum(struck(q, np.concatenate([t for n, t in laden.items() if len(t)])) for q in lines), 0))
	pit = built.place(p["eye"])
	hood = laden["canopy"].reshape(-1, 3)
	over = hood[np.linalg.norm(hood[:, :2] - pit[:2], axis=1) < 4]
	rows.append(("glass over the eye", 9.0, float(over[:, 2].max() - pit[2]), 4.0))
	for station, hardpoint in p["hardpoints"].items():
		for part in hardpoint["parts"]:
			rows.append((f"station {station}: {part} is there", 1, int(part in laden), 0))
		for name, seat in hardpoint.get("rounds", {}).items():
			rows.append((f"{name}: its round's back under the rail", 0.4, float(off(built.place(seat["mount"]), laden[seat["part"]])[0]), 0.4))
	return rows


def barred(eye, turn, rises, tris):
	# Which of the ways out from a place, all at one bearing off the nose to the right, meet any of the faces: angles in radians
	level, a = np.array([-np.cos(turn), np.sin(turn), 0]), tris - eye
	beside = a @ [np.sin(turn), np.cos(turn), 0]
	a = a[(beside.min(1) <= 0) & (beside.max(1) >= 0) & ((a @ level).max(1) > 0)]      # only the faces that bearing runs through
	a, u, v = a[:, 0], a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]
	ways = np.cos(rises)[:, None] * level + np.sin(rises)[:, None] * [0, 0, 1]
	normal = np.cross(u, v)
	with np.errstate(divide="ignore", invalid="ignore"):
		flat = ways @ normal.T
		far, p, q = (a * normal).sum(1) / flat, ways @ np.cross(v, a).T / flat, ways @ np.cross(a, u).T / flat
		return ((p >= 0) & (q >= 0) & (p + q <= 1) & (far > 0)).any(1)


def sight(built):
	# What the targeting pod's picture is drawn from: its windows against the drawn ones, and what the jet hides from it, by lines cast at the faces
	s, rows = built.document["points"]["hardpoints"]["5r"]["sight"], []
	heading = lambda v: np.array([-v[0], v[2], v[1]], float)
	forward, up = heading(s["forward"]), heading(s["up"])
	axes, middle = np.array([forward, up, np.cross(up, forward) * -1]), built.place(s["middle"])
	own = lambda p: middle + np.asarray(p, float) / INCH @ axes
	laden = built.parts(LADEN)
	pod = laden["pod_5r"].reshape(-1, 3)
	along, across = (pod - middle) @ forward, axes[2] @ [0, 1, 0]
	rows.append(("the pod's middle off the middle of its length", 0, float(along.max() + along.min()) / 2, 0.3))
	rows.append(("its right side to the jet's right", 1, float(across), 0.01))
	panes = built.parts(LADEN, ("window",))["pod_5r"]
	size = np.linalg.norm(np.cross(panes[:, 1] - panes[:, 0], panes[:, 2] - panes[:, 0]), axis=1)
	over = (panes.mean(1) - middle) @ up
	for word, mine, place in zip(("upper", "lower"), (over > 0, over < 0), s["windows"]):
		rows.append((f"the {word} window's middle off the drawn one's", 0, float(np.linalg.norm(np.average(panes[mine].mean(1), axis=0, weights=size[mine]) - own(place))), 0.3))
	eye, step, count = own(s["pivot"]), s["hidden"]["step"], len(s["hidden"]["clean"])
	rows.append(("lines of its table all the way round", 360, step * count, 0))
	for state in ("clean", "laden"):
		table = s["hidden"][state]
		tris = np.concatenate([t for n, t in laden.items() if n != "pod_5r" and (state == "laden" or n not in built.document["points"]["stores"])])
		tried, wrong = 0, []
		for line in range(0, count, 3):
			beside, rises = [table[(line + k) % count] for k in (-1, 0, 1)], range(-87, 88, 3)
			for rise, hidden in zip(rises, barred(eye, np.radians(line * step), np.radians(rises), tris)):
				says = {any(a <= rise + k <= b for a, b in spans) for spans in beside for k in (-2.5, 0, 2.5)}
				if len(says) == 1:      # not by an edge, where a degree decides it
					tried += 1
					if hidden not in says:
						wrong.append(f"{line * step} right {rise} up {'hidden' if hidden else 'clear'}")
		rows.append((f"{state}: ways it looks tried, of 1,416", 1416, tried, 700))
		rows.append((f"{state}: ways told wrongly as hidden or clear", 0, len(wrong), 2))
		if wrong:
			print(f"  {state}: the faces say {', '.join(wrong)}")
	return rows


def dressed(built):
	# Every sheet's picture there, and no material the build does not name
	import build
	names = {m for mesh in built.model.meshes for _, m in mesh}
	return [("materials the engine does not know", 0, len(names - set(build.SHEETS) - build.APART), 0), ("sheets no part wears", 0, len(set(build.SHEETS) - names), 0)]


GROUPS = {"ledger": ledger, "shape": shape, "pairs": pairs, "legs": legs, "rigged": rigged, "closed": closed, "places": places, "sight": sight, "loaded": loaded, "torn": torn, "vitals": vitals, "tailpipe": tailpipe, "dressed": dressed}


def main():
	arguments, only, plus = [a for a in sys.argv[1:] if a != "--plus"], list(GROUPS), "--plus" in sys.argv
	if "--only" in arguments:
		i = arguments.index("--only")
		only = arguments[i + 1].split(",")
		del arguments[i : i + 2]
	unknown = set(only) - set(GROUPS)
	if unknown:
		sys.exit(f"no such group: {', '.join(sorted(unknown))}")
	built = None
	if arguments:
		built = Built(arguments[0], json.loads(Path(arguments[1]).read_text()), plus)
	elif only != ["ledger"]:
		sys.exit("a model and its points file are needed")
	failed = 0
	for group in only:
		rows = GROUPS[group](built)
		if not rows:
			sys.exit(f"{group}: measured nothing")
		for what, expected, measured, slack in rows:
			good = abs(measured - expected) <= slack
			failed += not good
			print(f"{'ok' if good else 'FAIL':5}{group}: {what}: {measured:.5g} against {expected:.5g} (+/- {slack:g})", flush=True)
	print(f"{failed} failed")
	sys.exit(1 if failed else 0)


if __name__ == "__main__":
	main()
