# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built J-15T against its facts: the exported triangles, posed by the
# joints its points file names and looked at from all round, never the numbers
# the build was given. And holds every guess in the facts to the ledger here.
# Metres.
#
# usage: python3 -B check.py MODEL.glb MODEL.json [--only GROUP,...] [--parts FILE]
#        python3 -B check.py COCKPIT.glb COCKPIT.json --only shading
#        python3 -B check.py --only ledger
#   --parts: the assembly build.py kept in that file. A painted build needs it: it lacks the faces nobody sees, and one side's part may
#   lack one its image has
import json, math, os, pickle, struct, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
import look  # noqa: E402
import model as verify  # noqa: E402

FACTS = json.load(open(os.path.join(HERE, "facts.json")))
INTERIOR = json.load(open(os.path.join(HERE, "interior.json")))
ORIGIN = 13.46      # the engine's origin aft of the nose

# What the facts guess, by entry: every one whose source is a guess or whose note says some of it is
GUESSES = {
	"lines.middle": "the body's widest height aft of the canopy, easing to the sting",
	"tailplane.fold": "the arms' thickness and their slots' depth",
	"ventral": "how thick the plate is",
	"rail": "how the tip rail rounds off and its lower corners' cut",
	"cockpit": "of what shows through the glass, the stick, throttles, seat below its headrest and hoses",
	"interior": "the detailed cockpit: every size not in the proportions of the J-15's and J-11B's panels, what each control does and its lettering, by the J-20's here and what a carrier jet needs",
	"fold": "the panel's thickness and what stands behind the pipes in the open boxes",
	"shelf": "the lip's thickness, how its upper side fills the corner, and how the corner rounds off aft of its tip",
	"pylons.outer": "the outer rail's section and pylon, and that it carries a PL-10", "pylons.ejector": "the belly's ejectors, and that they carry PL-15s",
	"pylons": "the launcher's width and nose, and the anti-ship missile's beam by the launcher's form",
	"fittings.fin": "the drive in the rudder's opening and the wick's holder", "fittings.intake": "the louvre box's depth and the louvres' turn, how far aft the wedge over the ramp stands",
	"fittings.latch": "the bulge's inboard side", "fittings.notch": "its depth", "fittings.nozzle": "the inner flaps' hinge, liner and flame holder, by the AL-31F's throat",
	"fittings.tail": "the spindle recess's walls and depth, and the front of the hump that passes under the band", "fittings.wing": "how far the flap brackets reach, their thickness and the cove",
	"layout.gear": "how the wheels lie stowed, the lock arm's length, springs and small fittings",
	"layout.wells": "the bays' depth, the covers inboard of the doors, what lies inside", "layout.section": "the radii filling the hollows between the body's parts, the tip of the gear housing's nose",
	"layout.duct": "the whole duct past the ramp", "layout.fittings": "the probe's way out, the depth of the speedbrake's bay and the ledge under its panel's edge, the gun's trough and the latch's pocket, the hook ahead of its pivot",
	"layout.flap_aft": "the aft flap's further turn and its hinge", "layout.canopy": "the glass's corner radius, the pipe's ends, rivets, mirrors, grips",
	"layout.motion": "when each part of the gear moves within its stroke",
	"paint": "the skin's level of grey and the wear",
	"vitals": "each tank's, engine's and the gun box's exact place and size inside, and what a torn wing weighs",
}
PAIRS = ("wing", "aileron", "flap_leading_inner", "flap_leading_outer", "flap_trailing_inner", "flap_trailing_outer", "flap_aft_inner", "flap_aft_outer", "canard", "stabilator", "tailplane", "rudder", "gear_nose_door", "gear_wheel_door", "gear_leg_door", "gear_rim_door", "gear_trough_door")
DOWN = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
BORE = 0.0165      # the gun's bore as fittings.gun draws it
POSES = {"at rest": {}, "gear down": DOWN, "opened": {**DOWN, "speedbrake": 1.0, "probe": 1.0, "hook": 1.0}}
ROUND = [(azimuth, elevation) for elevation in (-70, -30, 0, 25, 65) for azimuth in range(0, 360, 45)]
TEXEL, FAR = 0.014, 400.0
COVERS = ("gear_nose_brace:skin", "gear_nose_brace:paint")      # the skin that moves with the nose leg's brace, closing its slot


def guessed(entry, path=""):
	if not isinstance(entry, dict):
		return set()
	own = {path} if entry.get("source") == "guess" or "guess" in str(entry.get("note", "")).lower() else set()
	return own.union(*(guessed(v, f"{path}.{k}" if path else k) for k, v in entry.items() if k != "value"))


def ledger(*_):
	found = guessed(FACTS) | guessed({"interior": INTERIOR})
	for path in sorted(found ^ set(GUESSES)):
		print(f"  {path}: {'a guess not in the ledger' if path in found else 'in the ledger, no guess in the facts'}")
	return [("guesses and ledger apart", 0, len(found ^ set(GUESSES)), 0)]


def back(p):
	# Engine axes to the measuring frame: station, height, side
	return np.stack([ORIGIN - p[..., 0], p[..., 1], p[..., 2]], -1)


def views(tris, wanted=ROUND):
	# From each way round, far off: (azimuth, elevation, the triangle each pixel shows, -1 for none, which faces turn to it)
	middle = (tris.reshape(-1, 3).min(0) + tris.reshape(-1, 3).max(0)) / 2
	reach = np.linalg.norm(tris.reshape(-1, 3) - middle, axis=1).max()
	size = int(2 * reach / TEXEL)
	for azimuth, elevation in wanted:
		a, e = math.radians(azimuth), math.radians(elevation)
		toward = np.array([-math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
		right = np.array([math.sin(a), 0, math.cos(a)])
		up = np.cross(right, toward)
		up *= np.sign(up[1]) or 1
		eye = middle + toward * FAR

		def project(p):
			q = p - eye
			depth = -(q @ toward)
			return np.stack([size / 2 + q @ right / depth * FAR / TEXEL, size / 2 - q @ up / depth * FAR / TEXEL], -1), depth

		look.draw(tris, np.zeros((len(tris), 3)), project, eye, (size, size))
		yield azimuth, elevation, look.draw.map.copy(), look.draw.last[1]


def patches(mask):
	# The pixels of a mask that lie in a lit square of four: what shows through a gap narrower than a pixel does not
	square = mask[:-1, :-1] & mask[1:, :-1] & mask[:-1, 1:] & mask[1:, 1:]
	out = np.zeros_like(mask)
	for y in (slice(None, -1), slice(1, None)):
		for x in (slice(None, -1), slice(1, None)):
			out[y, x] |= square
	return out


def split(model, posed, glass=True):
	# Every triangle in the measuring frame, with its node's and its material's name
	materials = sorted({m for mesh in model.meshes for _, m in mesh})
	pieces = [(back(t), f"{node}:{m}") for m in materials if glass or m not in ("glass", "windscreen", "combiner") for node, t in model.parts(posed, materials=[m]).items() if len(t)]
	return np.concatenate([t for t, _ in pieces]), np.repeat([n for _, n in pieces], [len(t) for t, _ in pieces])


def posed(document, drives):
	return verify.pose(verify.joints(document), drives) if drives else None


def large(tris, least=0.25):
	# The triangles of the pieces at least so long, by the corners they share: small fittings left out
	corner = np.unique(np.round(tris.reshape(-1, 3), 4), axis=0, return_inverse=True)[1].reshape(-1, 3)
	label = np.arange(corner.max() + 1)
	while True:
		lowest = label[corner].min(1)
		new = label.copy()
		np.minimum.at(new, corner.reshape(-1), np.repeat(lowest, 3))
		new = new[new]
		if (new == label).all():
			break
		label = new
	piece = label[corner[:, 0]]
	low, high = np.full((len(label), 3), np.inf), np.full((len(label), 3), -np.inf)
	np.minimum.at(low, piece, tris.min(1))
	np.maximum.at(high, piece, tris.max(1))
	return tris[(high - low).max(1)[piece] >= least]


def shape(model, document):
	# The outline's corners where the facts put them
	parts = {k: large(back(v)) for k, v in model.parts(materials=["skin", "radome", "paint", "team"]).items()}      # the skin alone: lamps and dischargers stand past it
	low, high = (lambda n, k: parts[n][..., k].min()), (lambda n, k: parts[n][..., k].max())
	f, w, t, c = (FACTS[k] for k in ("fin", "rail", "tailplane", "canard"))
	rows = [("body's length", FACTS["scale"]["length"], high("body", 0) - low("body", 0), 0.02), ("nose at station", 0, low("body", 0), 0.005)]
	for side, sign in (("left", -1), ("right", 1)):
		out = (lambda n: high(n, 2)) if sign > 0 else (lambda n: -low(n, 2))
		rows += [(f"wing_{side}: its rail's nose, station", w["nose"][0], low(f"wing_{side}", 0), 0.02) if low(f"wing_{side}", 0) > 13 else (f"wing_{side}: reach", w["middle"][0][1] + w["half"], out(f"wing_{side}"), 0.03),
			(f"wing_{side}: tip's tail, station", w["tail"][0], high(f"wing_{side}", 0), 0.03),
			(f"canard_{side}: reach", max(z for _, z in c["corners"]), out(f"canard_{side}"), 0.03), (f"canard_{side}: aft, station", max(s for s, _ in c["corners"]), high(f"canard_{side}", 0), 0.05),
			(f"tailplane_{side}: reach", max(z for _, z in t["corners"]), out(f"tailplane_{side}"), 0.05), (f"tailplane_{side}: aft, station", max(s for s, _ in t["corners"]), high(f"tailplane_{side}", 0), 0.05)]
	rows += [("fins' tops", f["leading"][-1][1], high("body", 1), 0.03), ("ventral fins' feet", FACTS["ventral"]["leading"][1][1], parts["body"][parts["body"][..., 0].min(1) > 16.2][..., 1].min(), 0.04)]
	return rows


def distance(points, tris):
	# How far each point lies from the nearest place on some triangles
	a, u, v = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	uu, uv, vv = (u * u).sum(1), (u * v).sum(1), (v * v).sum(1)
	size = uu * vv - uv**2
	good = size > 1e-20
	a, u, v, uu, uv, vv, size = (x[good] for x in (a, u, v, uu, uv, vv, size))
	out = []
	for some in np.array_split(points, len(points) * len(a) // 2000000 + 1):
		w = some[:, None] - a
		wu, wv = np.einsum("ijk,jk->ij", w, u), np.einsum("ijk,jk->ij", w, v)
		s, t = (vv * wu - uv * wv) / size, (uu * wv - uv * wu) / size
		inside = (s >= 0) & (t >= 0) & (s + t <= 1)
		best = np.where(inside, ((w - s[..., None] * u - t[..., None] * v) ** 2).sum(2), np.inf)
		for start, way, along, whole in ((w, u, wu, uu), (w, v, wv, vv), (w - u, v - u, wv - wu - uv + uu, uu + vv - 2 * uv)):      # to each of its edges
			best = np.minimum(best, ((start - np.clip(along / np.maximum(whole, 1e-20), 0, 1)[..., None] * way) ** 2).sum(2))
		out.append(best.min(1))
	return np.sqrt(np.concatenate(out))


def pairs(model, document):
	# Each side's part the other's image: a sample of its corners on the other's surface, since thin.py keeps other corners on each side,
	# and on that surface whole where the assembly is given
	parts, rows, whole = model.parts(), [], {}
	if model.assembly:
		nodes = pickle.load(open(model.assembly, "rb"))[0]
		for name in (f"{n}_{s}" for n in PAIRS for s in ("left", "right")):
			v = np.array(nodes[name].vertices)[:, [0, 2, 1]] * [1, 1, -1]      # from Blender's axes
			whole[name] = v[np.array([(f[0], f[j], f[j + 1]) for f in nodes[name].faces for j in range(1, len(f) - 1)])]
	corners = lambda t: np.unique(np.round(t.reshape(-1, 3), 5), axis=0)
	for name in PAIRS:
		worst = 0
		for one, other in (("left", "right"), ("right", "left")):
			p, q = corners(parts[f"{name}_{one}"]), whole.get(f"{name}_{other}", parts[f"{name}_{other}"])
			worst = max(worst, distance(p[:: max(len(p) // 300, 1)] * [1, 1, -1], q).max())
		rows.append((f"{name}: its pair mirrored", 0, worst, 0.002))
	return rows


def shading(model, document):
	# Every corner's normal a number and near its own face's, by the node or, in a skinned mesh, the joint it rides on: a part joined to
	# others and parted again has come out shaded as another
	data = open(model.path, "rb").read()
	length = struct.unpack_from("<I", data, 12)[0]
	gltf, binary, found, lost = json.loads(data[20 : 20 + length]), data[28 + length :], {}, 0

	def read(i):
		a = gltf["accessors"][i]
		v = gltf["bufferViews"][a["bufferView"]]
		width, kind = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]], {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
		return np.frombuffer(binary, kind, a["count"] * width, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(a["count"], width)

	for node in gltf["nodes"]:
		for piece in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
			held, corner = piece["attributes"], read(piece["indices"]).reshape(-1, 3)
			p, n, of = read(held["POSITION"])[corner], read(held["NORMAL"])[corner], np.array([node["name"]] * len(corner))
			if "skin" in node:
				joint = read(held["JOINTS_0"])[np.arange(len(read(held["JOINTS_0"]))), read(held["WEIGHTS_0"]).argmax(1)][corner[:, 0]]
				of = np.array([gltf["nodes"][j]["name"] for j in gltf["skins"][node["skin"]]["joints"]])[joint]
			lost += int((~np.isfinite(n).all(2)).sum())
			way = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
			size = np.linalg.norm(way, axis=1)
			along = np.einsum("ijk,ik->ij", n, way / np.maximum(size, 1e-30)[:, None]).min(1)
			off = ~(along > 0.5) & (size > 1e-9)      # over 60 degrees, which nothing is on purpose, or no number
			for name in np.unique(of):
				bad, all_ = found.get(name, (0, 0))
				found[name] = bad + size[off & (of == name)].sum(), all_ + size[of == name].sum()
	share = {name: bad / max(whole, 1e-30) for name, (bad, whole) in found.items()}
	wrong = sorted((name for name in share if share[name] > 0.02), key=lambda n: -share[n])
	for name in wrong[:12]:
		print(f"  {name}: {share[name]:.0%} of its faces shaded over 60 degrees off")
	return [("corners whose normal is no number", 0, lost, 0), (f"parts of {len(found)} shaded as something else", 0, len(wrong), 0)]


def legs(model, document):
	# The wheels where the photos have them with the gear down, and all three tyres on one level line across
	import gear
	parts = {k: back(v) for k, v in model.parts(posed(document, DOWN)).items()}
	middle = lambda n: (parts[n].reshape(-1, 3).min(0) + parts[n].reshape(-1, 3).max(0)) / 2
	rows = []
	for node, want in (("gear_nose_wheel", gear.NOSE["axle"]), ("gear_right_wheel", gear.MAIN["axle"]), ("gear_left_wheel", gear.MAIN["axle"])):
		at = middle(node)
		rows += [(f"{node}: station", want[0], at[0], 0.03), (f"{node}: height", want[1], at[1], 0.03)]
	low = [parts[f"gear_{s}_wheel"][..., 1].min() for s in ("left", "right")]
	return rows + [("main tyres level", 0, abs(low[0] - low[1]), 0.003)]


def rig(model, document):
	joints = document["joints"]
	return [("nodes resting turned", 0, len(model.rotated()), 0), ("joints without a node", 0, len(set(joints) - {n["name"] for n in model.nodes}), 0),
		("axes not of unit length", 0, sum(abs(np.linalg.norm(j["axis"]) - 1) > 1e-3 for j in joints.values() if "axis" in j), 0),
		("keys out of order", 0, sum(any(a[0] >= b[0] for a, b in zip(j["keys"], j["keys"][1:])) for j in joints.values() if "keys" in j), 0)]


def closed(model, document):
	# From all round: no face shown from behind, which an opening would show, and nothing of the gear outside its shut doors, but through gaps thinner than a pixel
	rows = []
	for pose, drives in POSES.items():
		tris, names = split(model, posed(document, drives))
		most, gear = {}, {}
		within = np.array([n.startswith(("gear_", "launch_bar")) and "_door_" not in n and n not in COVERS for n in names] + [False])
		for azimuth, elevation, shown, facing in views(tris):
			for mask, out in ((~np.append(facing, True)[shown], most), (within[shown], gear)):
				if out is gear and drives:
					continue
				found = shown[patches(mask)]
				for name, count in zip(*np.unique(names[found], return_counts=True)):
					if count > out.get(name, (0,))[0]:
						out[name] = count, azimuth, elevation, np.median(tris[found[names[found] == name]].mean(1), 0)
		for kind, out, allowed in (("backs", most, 8), ("gear", gear, 0)):
			bad = {k: v for k, v in out.items() if v[0] > allowed}
			for name, (count, azimuth, elevation, at) in sorted(bad.items(), key=lambda x: -x[1][0]):
				print(f"  {pose}: {name}: {count * TEXEL ** 2 * 1e4:.0f} cm2 {'from behind' if kind == 'backs' else 'outside the doors'}, from azimuth {azimuth}, elevation {elevation}, about {np.round(at, 2).tolist()}")
			if kind == "backs" or not drives:
				rows.append((f"{pose}: {'parts whose faces show from behind' if kind == 'backs' else 'parts of the gear showing'}", 0, len(bad), 0))
	return rows


BESIDE = (      # the stations each moving panel's inner end runs over, the sides to look between, and the widest sky there may be
	("canard's root", "canard_{}", (8.35, 9.9), (1.0, 2.6), 0.035),
	("leading flap's root", "flap_leading_inner_{}", (10.76, 11.34), (1.0, 2.4), 0.014),
	("outer panels at the fold", "wing_{}", (13.0, 16.8), (3.4, 3.95), 0.02),
	("trailing flap's root", "flap_trailing_inner_{}", (15.5, 16.0), (2.0, 2.8), 0.08),      # the photos show a dark line that wide beside the boom
	("tailplane's root", "stabilator_{}", (18.0, 19.8), (1.8, 2.7), 0.09))      # and there the boom draws in beside it


def gaps(model, document):
	# Seen square from above with everything at rest, how much sky shows between a moving panel's inner end and what it stands beside
	parts, rows = {k: back(v) for k, v in model.parts().items()}, []
	for side, sign in (("left", -1), ("right", 1)):
		for what, node, stations, (inner, outer), slack in BESIDE:
			if not len(parts.get(node.format(side), ())):
				sys.exit(f"no node {node.format(side)} to measure")
			most = 0.0
			for s in np.arange(stations[0], stations[1] + 1e-6, 0.03):
				edges = []
				for name, t in parts.items():
					if name.startswith(("gear_", "pylon_", "launcher_", "ejector_")):      # what hangs below
						continue
					t = t[(t[..., 0].min(1) < s) & (t[..., 0].max(1) > s)]
					a, b = t, np.roll(t, -1, 1)
					share = (s - a[..., 0]) / np.where(a[..., 0] == b[..., 0], 1, b[..., 0] - a[..., 0])
					z = np.where((a[..., 0] - s) * (b[..., 0] - s) < 0, sign * (a[..., 2] + (b[..., 2] - a[..., 2]) * share), np.nan)
					edges.append(np.stack([np.nanmin(z, 1), np.nanmax(z, 1)], 1) if len(z) else np.zeros((0, 2)))
				reach = inner
				for low, high in sorted(np.concatenate(edges).tolist()):
					if low > outer:
						break
					if high > inner:
						most, reach = max(most, low - reach), max(reach, high)
			rows.append((f"{what}, {side}: sky beside it", 0, most, slack))
	return rows


def damage(model, document):
	# What a round can hit inside lies inside the skin, clear of what is drawn in there; and a torn wing takes with it all that lies outside the fold, but the tailplanes, and nothing that lies inside
	v, fold, rows = document["points"]["vitals"], FACTS["wing"]["fold"], []
	skin = np.concatenate([back(t) for t in model.parts(materials=["skin", "radome", "paint", "team", "metal"]).values() if len(t)])
	inner = np.concatenate([back(t) for name, t in model.parts().items() if len(t) and not name.startswith("nozzle")])
	inner = np.concatenate([inner.reshape(-1, 3), inner.mean(1)])

	low, high = skin.min(1), skin.max(1)

	def covered(p, skin):      # skin over it and under it
		a, b, c = (skin[:, k][:, [0, 2]] for k in range(3))
		side = lambda p, q, x: (q[:, 0] - p[:, 0]) * (x[1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (x[0] - p[:, 0])
		x = p[[0, 2]]
		one, two, three = side(a, b, x), side(b, c, x), side(c, a, x)
		at = np.flatnonzero(((one >= 0) & (two >= 0) & (three >= 0) | (one <= 0) & (two <= 0) & (three <= 0)) & (np.abs(one + two + three) > 1e-12))
		whole = one[at] + two[at] + three[at]
		over = (two[at] * skin[at, 0, 1] + three[at] * skin[at, 1, 1] + one[at] * skin[at, 2, 1]) / whole
		return len(over) and over.min() < p[1] < over.max()

	for kind, volumes in v.items():
		if kind == "legs":
			continue
		for i, capsule in enumerate(volumes):
			a, b, r = back(np.array(capsule["a"])), back(np.array(capsule["b"])), capsule["radius"]
			along = (b - a) / np.linalg.norm(b - a)
			first = np.cross(along, [1.0, 0, 0] if abs(along[0]) < 0.9 else [0, 1.0, 0])
			first /= np.linalg.norm(first)
			second = np.cross(along, first)
			places = [a + (b - a) * t + r * (first * math.cos(k) + second * math.sin(k)) for t in np.linspace(0, 1, 9) for k in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
			least, most = np.minimum(a, b) - r, np.maximum(a, b) + r
			near = skin[(low[:, [0, 2]] <= most[[0, 2]]).all(1) & (high[:, [0, 2]] >= least[[0, 2]]).all(1)]
			rows.append((f"{kind} {i}: places on it outside the skin", 0, sum(not covered(p, near) for p in places), 0))
			if kind != "engines":
				close = inner[((inner > least) & (inner < most)).all(1)]
				t = np.clip((close - a) @ along, 0, np.linalg.norm(b - a))
				rows.append((f"{kind} {i}: corners of the model inside it", 0, int((np.linalg.norm(close - a - t[:, None] * along, axis=1) < r - 0.005).sum()), 0))
	parents = {child: n["name"] for n in model.nodes for child in (model.nodes[k]["name"] for k in n.get("children", ()))}
	parts, wrong = {k: back(t) for k, t in model.parts().items() if len(t)}, {}
	for side, torn in document["points"]["sheds"].items():
		if torn not in {n["name"] for n in model.nodes}:
			return [*rows, (f"{torn}: in the model", 1, 0, 0)]
		for name, t in parts.items():
			above = name
			while above != torn and above in parents:
				above = parents[above]
			out = t[..., 2] * (1 if side == "right" else -1)
			if above == torn and out.min() < fold - 0.1 or above != torn and out.max() > fold + 0.1 and not name.startswith("tailplane_"):
				wrong[name, side] = above == torn, out.min(), out.max()
	for (name, side), (gone, near, far) in wrong.items():
		print(f"  torn: {name} {'goes with' if gone else 'stays behind'} the {side} wing, {near:.2f} to {far:.2f} out")
	return [*rows, ("parts on the wrong side of a torn wing", 0, len(wrong), 0)]


def gun(model, document):
	# What the gun fires starts in the drawn barrel's mouth, and leaves without passing through the jet, however its parts stand
	g, rows = document["points"]["gun"], []
	at, way = np.array(g["muzzle"], float), np.array(g["direction"], float)
	side = np.cross(way, [0, 1.0, 0])
	side /= np.linalg.norm(side)
	up = np.cross(side, way)
	rim = np.array([at] + [at + BORE * (side * math.cos(k) + up * math.sin(k)) for k in np.linspace(0, 2 * math.pi, 12, endpoint=False)])

	def first(tris, p, d):      # how far along a line the first face lies
		a, u, v = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
		h = np.cross(d, v)
		det = (u * h).sum(1)
		flat = np.abs(det) < 1e-14
		k, s = 1 / np.where(flat, 1, det), p - a
		q = np.cross(s, u)
		x, y, t = k * (s * h).sum(1), k * (q @ d), k * (v * q).sum(1)
		t = t[~flat & (x >= 0) & (y >= 0) & (x + y <= 1) & (t > 0)]
		return float(t.min()) if len(t) else math.inf

	travel = {}
	for joint in document["joints"].values():
		if "keys" not in joint:
			continue
		keys = [k for k, _ in joint["keys"]]
		low, high = travel.get(joint["drive"], (math.inf, -math.inf))
		travel[joint["drive"]] = min(low, *keys), max(high, *keys)
	for pose, drives in {"at rest": {}, "every part at the start of its travel": {k: v[0] for k, v in travel.items()}, "every part at the end of its travel": {k: v[1] for k, v in travel.items()}}.items():
		tris = np.concatenate([t for t in model.parts(posed(document, drives)).values() if len(t)])
		if pose == "at rest":
			rows.append(("behind its muzzle, how deep the bore is", 0.06, first(tris, at + way * 0.005, -way) - 0.005, 0.01))
		rows.append((f"{pose}: lines of fire that meet the jet", 0, sum(first(tris, p + way * 0.005, way) < math.inf for p in rim), 0))
	return rows


GROUPS = {"ledger": ledger, "shape": shape, "pairs": pairs, "shading": shading, "legs": legs, "rig": rig, "closed": closed, "gaps": gaps, "damage": damage, "gun": gun}


def main():
	arguments, only, assembly = sys.argv[1:], list(GROUPS), None
	if "--only" in arguments:
		i = arguments.index("--only")
		only = arguments[i + 1].split(",")
		del arguments[i : i + 2]
	if "--parts" in arguments:
		i = arguments.index("--parts")
		assembly = arguments[i + 1]
		del arguments[i : i + 2]
	unknown = set(only) - set(GROUPS)
	if unknown:
		sys.exit(f"no such group: {', '.join(sorted(unknown))}")
	model = document = None
	if arguments:
		model, document = verify.Model(arguments[0]), json.load(open(arguments[1]))
		model.path, model.assembly = arguments[0], assembly
	elif only != ["ledger"]:
		sys.exit("a model and its points file are needed")
	failed = 0
	for group in only:
		rows = GROUPS[group](model, document)
		if not rows:
			sys.exit(f"{group}: measured nothing")
		for what, expected, measured, slack in rows:
			good = abs(measured - expected) <= slack
			failed += not good
			print(f"{'ok' if good else 'FAIL':5}{group}: {what}: {measured:.4g} against {expected:.4g} (+/- {slack:g})")
	sys.exit(1 if failed else 0)


if __name__ == "__main__":
	main()
