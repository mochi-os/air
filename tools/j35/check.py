# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built J-35 against its facts: the exported triangles, posed by the joints its points file names and looked at
# from all round, never the numbers the build was given; or, with no model named, the parts as they are assembled, before
# Blender joins them. And holds every guess in the facts to the ledger here. Metres.
#
# usage: python3 -P check.py [MODEL.glb MODEL.json] [--only GROUP,...] [--views N]
import json, math, os, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(HERE, "..", "verify")]
import flex, look  # noqa: E402
from shipcheck import distance  # noqa: E402

FACTS = json.load(open(os.path.join(HERE, "facts.json")))
ORIGIN = 10.5      # the engine's origin aft of the nose

WICK = FACTS["fittings"]["wicks"]["wing"]      # its station, side and length

# What the facts guess, by entry: every one whose source is a guess or whose note or about says some of it is
GUESSES = {
	"bay": "what lies inside it: walls, frames, racks and lines, by the display models and the deck picture",
	"bay.missiles": "how high the rounds hang and how far ahead a PL-10 stands, by the room between the roof and the shut doors",
	"bay.room": "how deep and wide it is, between the passage above and the wheel wells beside it",
	"burner": "the flame holder's rings and struts, in the J-20's proportions",
	"cockpit": "what the canopy's photos leave out: side consoles, stick, throttle, the seat below its headrest",
	"cockpit.step": "the raised floor under the seat, over the stowed nose wheel",
	"duct": "the whole passage past its lip, and where the engine's face stands",
	"fittings.blister": "how deep it is",
	"fittings.crest": "how wide it is",
	"fittings.duct": "its run between its mouth and its outlet, its tail, and the hollow beside the fin that it empties into",
	"fittings.scoop": "how high its inboard ridge stands behind the mouth, and its last 0.25 m",
	"flex": "how far the wing bends under load",
	"fold": "the strip's rise, the hinge's height and all that the open ends hold",
	"gear.nose": "how much lower the leg hangs in flight, and its pivot",
	"gear.nose.bar": "how far the launch bar goes down, and how it stows",
	"hook.damper": "its size and where it is fixed",
	"hook.room": "how deep the hook's trough is",
	"interior": "the cockpit's panels, their controls and lettering, the stick, throttles, pedals, floor and harness, by the J-10C's and a J-15 trainer's",
	"motion": "how long each mechanism takes, and the gear's order",
	"nozzle": "the throat and the inner petals",
	"performance": "what no official figure gives: the naval jet's masses and the thrust without reheat", "performance.mass.maximum": "its launch mass", "performance.mass.empty": "its empty mass", "performance.radar.range": "how far its radar sees", "performance.radar.limit": "how far its radar turns", "performance.signature": "how large it stands to a radar", "performance.engine.dry": "the thrust without reheat",
	"probe.arm": "the arm's shape and how it swings out",
	"probe.jack": "what moves it",
	"probe.open": "how far it swings, and its doors",
	"probe.room": "its trough",
	"pylons": "their shapes and those of the launchers and racks, by the J-15T's",
	"shelf": "how the boom's crease ends behind the wing, and the small bulge beside it",
	"shoulder": "how the hump over the intake dies out behind 8.8 m, and its first 0.3 m behind the lip",
	"vitals": "where the fuel lies",
	"wing": "the aerofoil",
	"wing.blister": "how deep it is",
}

PAIRS = ("wing", "aileron", "flap_leading_inner", "flap_leading_outer", "flap_trailing", "stabilator", "rudder", "door_nose", "door_main_fore", "door_main_aft", "door_bay", "door_hook", "nozzle", "gear_*_wheel", "gear_*_strut")
GEAR = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0}
STANDING = GEAR | {f"oleo.{leg}": FACTS["gear"]["nose" if leg == "nose" else "main"]["standing"] for leg in ("nose", "left", "right")}
OPEN = GEAR | {"bay.left": 1.0, "bay.right": 1.0, "hook": 1.0, "probe": 1.0, "canopy": 1.0, "slat": 0.61, "trailing.left": 0.61, "trailing.right": 0.61, "aileron.left": 0.61, "aileron.right": 0.61}
POSES = {"at rest": {}, "standing": STANDING, "opened": OPEN, "folded": STANDING | {"fold": 1.0}}
INSIDE = ("gear_", "launch_bar", "hook", "probe", "rack_4", "rack_5", "rack_6", "rack_7", "rack_8", "rack_9")      # what its shut doors hide
PAINTED = ("skin",)      # a panel's outside, as the doors wear it
OUTSIDE = (*PAINTED, "paint", "team")      # the same on a painted build: `team` is the outer wings, the ailerons and the rudders
SKIN = ("skin", "paint")      # the skin, in its own finish or on its painted sheet: a painted build tells its sheets apart and no finer, so what rests on the finishes under the skin (`doors`, the intakes' passages) is measured on the parts as assembled
HUNG = ("pylon_", "launcher_", "rack_", "reflector")      # shown only when carried
CLEAR = ("glass", "combiner", "windscreen")
ROUND = [(azimuth, elevation) for elevation in (-28, 20, -65, 0, 65) for azimuth in range(25, 385, 45)]
TEXEL, FAR = 0.014, 400.0
SEAMS = [(0, -88), (0, 88), (0, -60), (90, -60), (180, -60), (270, -60), (0, 50), (90, 50), (180, 50), (270, 50), (45, -25), (135, -25), (225, -25), (315, -25), (60, 15), (300, 15)]
GAP, RIM, PALE = (0.0015, 0.018), (0.0002, 0.0008), ("well", "leg", "white", "chrome", "wheel")      # where a gap is looked into and where the skin takes up again; how near the skin's edge its own cut thickness shows, a bright line; finishes that shine out of one
ASIDE = np.array([[0.003, 0, 0.003], [0.08, 0, 0.05], [-0.08, 0, -0.05]])      # beside a place too: one alone can lie over a seam or a vent
SLIT = 0.010      # m: the nozzles' petals leave shorter ones between them, a dark wall behind each
PAST = 0.05      # m: how far before an edge what is met from behind may stand and still be seen through a gap beside it
BESIDE, CLOSE, CELL = (0.002, 0.005), 0.3, 0.02      # how far off the skin's free edges their gaps are looked through, how long a stretch of them counts as one place, and the finest grid the faces are sorted into


class Assembled:
	# The parts straight from the scripts
	def __init__(self):
		self.nodes, self.rig = look.built()
		self.joints = {name: joint.entry for name, joint in self.rig.items() if joint.entry}

	def split(self, drives):
		for name, part in self.nodes.items():
			if part.faces and not name.startswith(HUNG):
				corner, _ = look.soup({name: part}, self.rig, drives)
				yield corner, name, [finish for face, finish in zip(part.faces, part.finishes) for _ in range(len(face) - 2)]


class Exported:
	# What the build wrote
	def __init__(self, path, document):
		import model as verify
		self.verify, self.model, self.document = verify, verify.Model(path), json.load(open(document))
		self.joints, self.points = self.document["joints"], self.document["points"]
		self.names = sorted({m for mesh in self.model.meshes for _, m in mesh})

	def split(self, drives):
		posed = self.verify.pose(self.verify.joints(self.document), drives) if drives else None
		for finish in self.names:
			for name, corner in self.model.parts(posed, materials=[finish]).items():
				if len(corner) and not name.startswith(HUNG):
					yield np.stack([ORIGIN - corner[..., 0], corner[..., 1], corner[..., 2]], -1), name, [finish] * len(corner)


def painted(made):
	return isinstance(made, Exported) and "paint" in made.names


def belly(corner, node, finish):
	# The belly panel that hangs from the nose brace and shuts with it, part of the skin, which `shape` holds flush: which triangles are its face, joined to it corner by corner, or its vents' floors, level with it
	own = np.flatnonzero(node == "gear_nose_brace")
	_, at = np.unique(np.round(corner[own].reshape(-1, 3), 4), axis=0, return_inverse=True)
	at, mark = at.reshape(-1, 3), np.zeros(at.max() + 1, bool)
	mark[at[np.isin(finish[own], SKIN)]] = True
	while True:
		more = mark[at].any(1)
		if mark[at[more]].all():
			break
		mark[at[more]] = True
	face, apart = np.unique(corner[own[np.isin(finish[own], SKIN)]].reshape(-1, 3), axis=0), corner[own[~more]]
	near = np.linalg.norm(apart[:, :, None, ::2] - face[None, None, :, ::2], axis=-1)
	level = (np.abs(apart[..., 1] - face[near.argmin(-1), 1]) < 0.012) & (near.min(-1) < 0.06)
	out = np.zeros(len(corner), bool)
	out[own[more]], out[own[~more][level.all(1)]] = True, True
	return out


def together(made, drives, glass=True):
	# Every triangle, with its node's and its finish's name
	corner, node, finish = [], [], []
	for c, name, wears in made.split(drives):
		keep = np.array([glass or w not in CLEAR for w in wears])
		corner.append(c[keep])
		node += [name] * int(keep.sum())
		finish += [w for w, k in zip(wears, keep) if k]
	return np.concatenate(corner), np.array(node), np.array(finish)


def nodes(made, drives):
	out = {}
	for corner, name, _ in made.split(drives):
		out.setdefault(name, []).append(corner)
	return {name: np.concatenate(pieces) for name, pieces in out.items()}


def guessed(entry, path=""):
	if not isinstance(entry, dict):
		return set()
	own = {path} if entry.get("source") == "guess" or any("guess" in str(entry.get(k, "")).lower() for k in ("note", "about", "source")) else set()
	return own.union(*(guessed(v, f"{path}.{k}" if path else k) for k, v in entry.items() if k != "value"))


def ledger(_):
	found = guessed(FACTS) | guessed({"interior": json.load(open(os.path.join(HERE, "interior.json")))})
	for path in sorted(found ^ set(GUESSES)):
		print(f"  {path}: {'a guess not in the ledger' if path in found else 'in the ledger, no guess in the facts'}")
	return [("guesses and ledger apart", 0, len(found ^ set(GUESSES)), 0)]


def vitals(made):
	# What a round can hit inside (points.vitals): the engines and the fuel within the shut skin, clear of the bays, the ducts and the stowed wheels
	import points
	corner, node, finish = together(made, {})
	skin, rows = corner[np.isin(finish, OUTSIDE)], []
	flat, places = skin[:, :, ::2], corner.reshape(-1, 3)
	one, two = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
	size = one[:, 0] * two[:, 1] - two[:, 0] * one[:, 1]
	flat, skin, one, two, size = (v[np.abs(size) > 1e-10] for v in (flat, skin, one, two, size))

	def room(p):
		# How far inside the skin above and below a place is, or -9 with none over it or under it
		off = p[::2] - flat[:, 0]
		u, v = (off[:, 0] * two[:, 1] - two[:, 0] * off[:, 1]) / size, (one[:, 0] * off[:, 1] - off[:, 0] * one[:, 1]) / size
		over = (u >= 0) & (v >= 0) & (u + v <= 1)
		up = (skin[:, 0, 1] + u * (skin[:, 1, 1] - skin[:, 0, 1]) + v * (skin[:, 2, 1] - skin[:, 0, 1]))[over]
		return min(p[1] - up.min(), up.max() - p[1]) if len(up) > 1 else -9.0

	for kind, volumes in points.vitals().items():
		if kind == "legs":
			continue
		for v in volumes:
			a, b = (np.array([ORIGIN - v[k][0], *v[k][1:]]) for k in "ab")
			long = np.linalg.norm(b - a)
			along = (b - a) / long
			first = np.cross(along, [0, 1, 0])
			first /= np.linalg.norm(first)
			second = np.cross(along, first)
			round_ = [a + (b - a) * t + v["radius"] * (first * np.cos(k) + second * np.sin(k)) for t in np.linspace(0, 1, 9) for k in np.linspace(0, 2 * np.pi, 16, endpoint=False)]
			least = min(max(room(p + beside) for beside in ASIDE) for p in round_)
			rows.append((f"{kind} {v['index']}: how far it stands out of the skin", 0, max(-least, 0), 0.005))
			if kind == "tanks":
				t = np.clip((places - a) @ along, 0, long)
				near = np.linalg.norm(places - a - t[:, None] * along, axis=1) < v["radius"] - 0.02
				rows.append((f"{kind} {v['index']}: corners of other parts in it", 0, int(near.sum()), 0))
	return rows


def shape(made):
	# The outline's corners where the facts put them
	parts = nodes(made, {})
	low, high = (lambda n, k: float(parts[n][..., k].min())), (lambda n, k: float(parts[n][..., k].max()))
	fin, tail, wing, span = FACTS["fin"], FACTS["tailplane"], FACTS["wing"]["tip"], FACTS["overall"]["span"]["value"]
	rows = [("nose at station", 0, low("body", 0), 0.005), ("body's length", FACTS["overall"]["length"]["value"], high("body", 0) - low("body", 0), 0.02), ("fins' tops", fin["tip_front"][1], high("body", 1), 0.03),
		("span", span, high("wing_right", 2) - low("wing_left", 2), 0.05), ("fins across, at their tops", 2 * fin["tip_front"][2], 2 * float(parts["body"][parts["body"][..., 1].max(1) > 2.7][..., 2].max()), 0.06)]
	for side, sign in (("left", -1), ("right", 1)):
		out = (lambda n: high(n, 2)) if sign > 0 else (lambda n: -low(n, 2))
		rows += [(f"wing_{side}: its tip's tail and wick, station", WICK[0] + WICK[2], high(f"wing_{side}", 0), 0.05), (f"stabilator_{side}: reach", tail["tip_front"][2], out(f"stabilator_{side}"), 0.03), (f"stabilator_{side}: its aft end, station", tail["root_aft"][0], high(f"stabilator_{side}", 0), 0.05)]
	corner, node, finish = together(made, {})
	panel = corner[(node == "gear_nose_brace") & np.isin(finish, SKIN)]
	least, most = panel.min((0, 1)) - 0.1, panel.max((0, 1)) + 0.1
	round_ = corner[(node != "gear_nose_brace") & np.isin(finish, SKIN) & ((corner.max(1) > least) & (corner.min(1) < most)).all(1)]
	vents = [np.array(v) for v in FACTS["wells"]["strip"]["vent"]] if np.ndim(FACTS["wells"]["strip"]["vent"][0]) > 1 else [np.array(FACTS["wells"]["strip"]["vent"])]
	rim = rims(panel)
	inner = [(v.min(0) - 0.004, v.max(0) + 0.004) for v in vents]      # the vents' own edges, inside the panel
	rim = np.array([p for p in rim if not any(a[0] <= p[0] <= b[0] and a[1] <= abs(p[2]) <= b[1] for a, b in inner)])
	rows.append(("the nose brace's belly panel: its rim's worst step from the skin round it", 0, float(distance(rim, round_).max()), 0.015))
	for side, sign in (("left", -1), ("right", 1)) if not painted(made) else ():
		rows.append((f"the {side} intake's passage: the share of its wall that doubles back", 0, doubled(corner[(node == "body") & (finish == "duct")], sign), 0.002))
	return rows + slot(made) + crown(made) + ducts(made) + shelf(made) + shoulder(made) + buried(made)


def crown(made):
	# How far the wedge ahead of the canopy stands over the line of the crown either side of it (h66, h71, h1117)
	body = nodes(made, {})["body"]
	near = body[(body[..., 0].min(1) < 2.15) & (body[..., 0].max(1) > 1.97) & (body[..., 2].min(1) <= 0) & (body[..., 2].max(1) >= 0) & (body[..., 1].max(1) > 0.4)]

	def top(s):
		# The highest place of the skin on the middle plane at a station
		a, u, v = near[:, 0][:, ::2], near[:, 1][:, ::2] - near[:, 0][:, ::2], near[:, 2][:, ::2] - near[:, 0][:, ::2]
		size = u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]
		some = np.abs(size) > 1e-12
		off, size = [s, 1e-5] - a[some], size[some]
		one, two = (off[:, 0] * v[some, 1] - v[some, 0] * off[:, 1]) / size, (u[some, 0] * off[:, 1] - off[:, 0] * u[some, 1]) / size
		on = (one >= 0) & (two >= 0) & (one + two <= 1)
		h = near[some][on][:, :, 1]
		return float((h[:, 0] + one[on] * (h[:, 1] - h[:, 0]) + two[on] * (h[:, 2] - h[:, 0])).max())

	fore, aft = top(1.985), top(2.135)
	return [("the wedge ahead of the canopy, over the crown", 0.018, max(top(s) - fore - (aft - fore) * (s - 1.985) / 0.15 for s in np.arange(2.03, 2.11, 0.004)), 0.004)]


def met_first(faces, start, way):
	# How far along a line the first of some faces is, either side of it
	u, v, off = faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0], start - faces[:, 0]
	h = np.cross(way, v)
	d = (u * h).sum(1)
	some = np.abs(d) > 1e-14
	u, v, off, h, d = u[some], v[some], off[some], h[some], d[some]
	a, q = (off * h).sum(1) / d, np.cross(off, u)
	b, t = q @ way / d, (v * q).sum(1) / d
	t = t[(a >= 0) & (b >= 0) & (a + b <= 1) & (t > 0)]
	return float(t.min()) if len(t) else math.inf


def ducts(made):
	# The duct along each fin's foot: open at its two ends as deep as it is built, its wall as far inboard as its mouth and its
	# outlet are photographed, and the outlet's foot standing on the skin
	body, f, rows = nodes(made, {})["body"], FACTS["fittings"]["duct"], []
	at = f["outlet"]["at"]
	fore, aft = (np.array([np.array(f["mouth"][k]) for k in ("outer", "top", "low", "bottom")]), np.array([[at, *f["outlet"][k]] for k in ("outer", "top", "low", "bottom")]))
	for side, sign in (("left", -1), ("right", 1)):
		near = body[(body[..., 0].max(1) > 11.9) & (body[..., 0].min(1) < 14.9) & (body[..., 2].min(1) * sign < 2) & (body[..., 2].max(1) * sign > 1.3 if sign > 0 else body[..., 2].min(1) < -1.3)] * [1, 1, sign]
		run = (aft.mean(0) - fore.mean(0)) / np.linalg.norm(aft.mean(0) - fore.mean(0))
		for what, hole, way in (("mouth", fore, run), ("outlet", aft, -run)):
			rows.append((f"the fin's duct, {side}: how deep its {what} is", f["deep"], met_first(near, hole.mean(0) - way * 0.1, way) - 0.1, 0.012))
		for share in (0.1, 0.5, 0.9):
			wall = (fore[1] + fore[2]) / 2 * (1 - share) + (aft[1] + aft[2]) / 2 * share
			rows.append((f"the fin's duct, {side}: its inboard wall {share:.0%} along", float(wall[2]), wall[2] - 0.2 + met_first(near, wall - [0, 0, 0.2], np.array([0, 0, 1.0])), 0.015))
		foot = aft[3] + [0.03, 0, 0.004]
		rows.append((f"the fin's duct, {side}: the skin at its outlet's foot", float(foot[1]), foot[1] + 0.5 - met_first(near, foot + [0, 0.5, 0], np.array([0, -1.0, 0])), 0.02))
	return rows


def topmost(near, s, z, under=0.75):
	# The skin's height at a station and a place out: the highest face there, under a height that what leans in above stands over
	a, b, c = (near[:, i][:, [0, 2]] for i in range(3))
	area = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
	area = np.where(np.abs(area) < 1e-12, np.nan, area)
	one = ((b[:, 1] - c[:, 1]) * (s - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 1])) / area
	two = ((c[:, 1] - a[:, 1]) * (s - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 1])) / area
	on = (one >= -1e-6) & (two >= -1e-6) & (one + two <= 1 + 1e-6)
	high = one * near[:, 0, 1] + two * near[:, 1, 1] + (1 - one - two) * near[:, 2, 1]
	return float(high[on & (high < under)].max()) if (on & (high < under)).any() else math.nan


def buried(made):
	# What stands in the main bays, under the skin over them. Told by its finish, so measured on the parts as assembled
	if painted(made):
		return []
	skin, inner = [], []
	for corner, name, finish in made.split({}):
		if name == "body":
			worn = np.isin(finish, SKIN)
			skin.append(corner[worn]), inner.append(corner[~worn & np.isin(finish, ("well", "metal", "chrome", "yellow"))])
	skin, inner, rows = np.concatenate(skin), np.concatenate(inner).reshape(-1, 3), []
	for side, sign in (("left", -1), ("right", 1)):
		p = inner * [1, 1, sign]
		p = np.unique(p[(p[:, 0] > 8.7) & (p[:, 0] < 11.8) & (p[:, 1] > 0.1) & (p[:, 2] > 0.6) & (p[:, 2] < 1.95)].round(4), axis=0)
		near = skin[(skin[..., 0].max(1) > 8.6) & (skin[..., 0].min(1) < 11.9) & (skin[..., 1].max(1) > 0) & ((skin[..., 2] * sign).max(1) > 0.5)] * [1, 1, sign]
		over = np.array([topmost(near, s, z, 1.0) - y for s, y, z in p])
		rows.append((f"the main bay, {side}: how far what stands in it comes through the skin over it, at the worst", 0, max(0.0, -float(over.min())) if len(over) > 200 else math.nan, 0.0005))
	return rows


def shoulder(made):
	# The skin over each intake, against the photos: the frames' heights, no ripple across it, the intake's rim lying on the
	# skin's own edge along the top lip, and the port scoop's mouth where its corners were fixed
	import airframe, parts
	f, body, rows = FACTS["shoulder"], nodes(made, {})["body"], []
	rim, over = parts.mouth()
	bump, rim = rim[~over], rim[over][-40:]
	tip, notch = (np.array(FACTS["body"]["mouth"]["corners"][k]) for k in ("tip", "notch"))
	for side, sign in (("left", -1), ("right", 1)):
		near = body[(body[..., 0].max(1) > 4.9) & (body[..., 0].min(1) < 9.9) & ((body[..., 2] * sign).max(1) > 0.5) & (body[..., 1].max(1) > 0)] * [1, 1, sign]
		read = [r for r in f["read"] if side == "right" or not (6.0 < r[0] < 6.7 and 1.28 < r[2] < 1.5)]                # the scoop stands on the port side's
		off = np.array([topmost(near, s, z) - up for s, up, z in read])
		rows.append((f"the shoulder, {side}: its miss from the rivet rows' heights, mean of {len(off)}", 0, float(np.abs(off).mean()), 0.006))
		rows.append((f"the shoulder, {side}: that miss at the worst", 0, float(np.abs(off).max()), 0.02))
		turn = []
		for s in np.arange(6.75, 9.8, 0.13):
			h = np.array([topmost(near, s, q) for q in np.arange(0.95, 1.6, 0.04)])
			turn.append(np.diff(np.degrees(np.arctan(np.diff(h) / 0.04))).max())                                          # it falls away outboard throughout; a rise again is a ripple
		rows.append((f"the shoulder, {side}: the most it turns back up in 40 mm across, degrees", 0, float(max(turn)), 4))
		behind = near[..., 0] - airframe.lip(near[..., 2], near[..., 1])
		n = -np.cross(near[:, 1] - near[:, 0], near[:, 2] - near[:, 0]) * sign                                                 # the facts' frame is a mirror of the model's
		skin = (behind > -1e-5).all(1) & (n[:, 1] > 0.5 * np.linalg.norm(n, axis=1))                                        # the cowl's, looking up behind the lip
		at = near[skin][np.abs(behind[skin]) < 1e-5]
		at = at[(at[:, 2] > notch[1] + 0.03) & (at[:, 2] < tip[1] - 0.02) & (at[:, 1] > 0)]
		rows.append((f"the intake's top lip, {side}: how far the skin's edge stands off the passage's rim, at the worst", 0, max(parts.distance(p, rim) for p in at if parts.distance(p, bump) > 1e-4) if len(at) > 40 else math.nan, 0.0015))
	for name, p in FACTS["fittings"]["scoop"]["corners"].items():
		p = np.array(p) * [1, 1, -1]
		rows.append((f"the scoop's mouth: how far its {name} corner stands from its photographed place", 0, float(np.linalg.norm(body.reshape(-1, 3) - p, axis=1).min()), 0.012))
	return rows


def shelf(made):
	# The shelf the fins stand on, against the photos: where the skin meets each fin's outer face, the crease at the foot of
	# the boom's side, the hollow ahead of the fin, and no corner across it
	import surfaces
	f, body, rows = FACTS["shelf"], nodes(made, {})["body"], []
	for side, sign in (("left", -1), ("right", 1)):
		near = body[(body[..., 0].max(1) > 9.8) & (body[..., 0].min(1) < 15) & ((body[..., 2] * sign).max(1) > 1.1) & ((body[..., 2] * sign).min(1) < 2) & (body[..., 1].max(1) > 0)] * [1, 1, sign]

		top = lambda s, z, under=0.75: topmost(near, s, z, under)

		def outer(s, y):
			# how far out the outermost face at a station and a height stands, seen square from the side
			a, b, c = (near[:, i][:, :2] for i in range(3))
			area = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
			area = np.where(np.abs(area) < 1e-12, np.nan, area)
			one = ((b[:, 1] - c[:, 1]) * (s - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / area
			two = ((c[:, 1] - a[:, 1]) * (s - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / area
			on = (one >= -1e-6) & (two >= -1e-6) & (one + two <= 1 + 1e-6)
			return float((one * near[:, 0, 2] + two * near[:, 1, 2] + (1 - one - two) * near[:, 2, 2])[on].max())

		foot = []
		for s, up, _ in f["foot"][1:-2]:
			y = np.arange(up + 0.12, up - 0.12, -0.002)
			proud = np.array([outer(s, q) - float(surfaces.face(s, q, 1)) for q in y]) > 0.003       # below the foot the skin stands outside the fin's face
			foot.append(y[int(proud.argmax())] - up if proud.any() else math.nan)
		rows.append((f"the fin's foot, {side}: how far the skin stands off its photographed line, at the worst of {len(foot)} stations", 0, float(np.abs(foot).max()), 0.015))
		crease = []
		for s, up, out in f["crease"][1:-2]:
			z = np.arange(max(out - 0.05, float(surfaces.face(s, float(np.interp(s, *np.array(f["foot"])[:, :2].T)), 1)) + 0.004), out + 0.04, 0.003)
			h = np.array([top(s, q, up + 0.12) for q in z])
			bend = np.convolve(h, [1, 0, 0, -2, 0, 0, 1], "valid")
			k = int(bend.argmax()) + 3
			crease.append((h[k] - up, z[k] - out, math.degrees(math.atan2(h[k - 3] - h[k], 0.009) - math.atan2(h[k] - h[k + 3], 0.009))))
		crease = np.array(crease)
		rows.append((f"the boom's crease, {side}: how far off its photographed height at the worst", 0, float(np.abs(crease[:, 0]).max()), 0.012))
		rows.append((f"the boom's crease, {side}: how far off its photographed place out at the worst", 0, float(np.abs(crease[:, 1]).max()), 0.02))
		rows.append((f"the boom's crease, {side}: the least it turns, degrees", 40, float(crease[:, 2].min()), 25))
		off = np.array([top(s, z) - up for s, up, z in f["read"]])
		rows.append((f"the shelf ahead of the fin, {side}: its miss from the rivet rows' heights, mean of {len(off)}", 0, float(np.abs(off).mean()), 0.012))
		rows.append((f"the shelf ahead of the fin, {side}: that miss at the worst", 0, float(np.abs(off).max()), 0.035))
		turn = []
		for s in np.arange(10.05, 11.98, 0.13):
			h = np.array([top(s, q) for q in np.arange(1.35, 1.9, 0.02)])
			turn.append(np.abs(np.diff(np.degrees(np.arctan(np.diff(h) / 0.02)))).max())
		rows.append((f"the shelf ahead of the fin, {side}: the most it turns in 20 mm across, degrees", 0, float(max(turn)), 8))
	return rows


def slot(made):
	# The widest place under the sky between the inner wing and the outer one's tab, along the jet: a fine line in p23
	parts, rows, w = nodes(made, {}), [], FACTS["wing"]
	for side, sign in (("left", -1), ("right", 1)):
		plan = np.concatenate([parts[n] for n in ("body", f"wing_{side}", f"aileron_{side}")])[..., [0, 2]] * [1, sign]
		plan = plan[(plan[..., 0].max(1) > 12.4) & (plan[..., 0].min(1) < 12.95)]
		worst = 0
		for y in np.linspace(w["tab"] + 0.03, w["fold"] - 0.03, 5):
			t = plan[(plan[..., 1].min(1) < y) & (plan[..., 1].max(1) > y)]
			spans = []
			for i in range(3):
				a, b = t[:, i], t[:, (i + 1) % 3]
				share = (y - a[:, 1]) / np.where(a[:, 1] == b[:, 1], np.nan, b[:, 1] - a[:, 1])
				spans.append(np.where((share >= 0) & (share <= 1), a[:, 0] + share * (b[:, 0] - a[:, 0]), np.nan))
			spans = np.array(spans)
			order = np.argsort(np.nanmin(spans, 0))
			first, last = np.clip(np.nanmin(spans, 0)[order], 12.4, 12.95), np.clip(np.maximum.accumulate(np.nanmax(spans, 0)[order]), 12.4, 12.95)      # what ends ahead of that stretch is not looked at
			worst = max(worst, float((first[1:] - last[:-1]).max()))
		rows.append((f"the wing's tab, {side}: the widest slot ahead of it", 0.004, worst, 0.002))
	return rows


def doubled(faces, sign, start=6.95, step=0.25):
	# The share of a passage's wall, behind its mouth, that faces the other way from the rest about the passage's middle
	faces = faces[(faces[..., 2] * sign > 0).all(1) & (faces[..., 0].min(1) > start)]
	if not len(faces):
		return 1.0
	at, normal = faces.mean(1), np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
	ways = np.zeros(2)
	for s in np.arange(start, faces[..., 0].max(), step):
		here = (at[:, 0] >= s) & (at[:, 0] < s + step)
		if here.any():
			middle = (faces[here].min((0, 1)) + faces[here].max((0, 1))) / 2
			faced = (normal[here] * (at[here] - middle))[:, 1:].sum(1) > 0
			area = np.linalg.norm(normal[here], axis=1)
			ways += [area[faced].sum(), area[~faced].sum()]
	return float(ways.min() / ways.sum())


def rims(faces):
	# The corners on the free edges of an open sheet
	key = lambda p: tuple(np.round(p, 5))
	seen = {}
	for t in faces:
		for i in range(3):
			edge = tuple(sorted((key(t[i]), key(t[(i + 1) % 3]))))
			seen[edge] = seen.get(edge, 0) + 1
	return np.array(sorted({p for edge, count in seen.items() if count == 1 for p in edge}))


def pairs(made):
	# Each side's part the other's image, its corners on the other's faces: the two may be cut, or thinned, into other triangles.
	# The build leaves out the faces nobody sees, where a face of one side can reach past the other's last: there, how many corners
	parts, rows, built = nodes(made, {}), [], isinstance(made, Exported)
	for name in PAIRS:
		a, b = (parts[name.replace("*", s) if "*" in name else f"{name}_{s}"] for s in ("left", "right"))
		corners = lambda p: np.unique(np.round(p.reshape(-1, 3), 5), axis=0)
		gaps = np.concatenate([distance(c[:: max(len(c) // 700, 1)] * [1, 1, -1], q) for c, q in ((corners(a), b), (corners(b), a))])
		slack = 0.008 if name.startswith("door_") else 0.002      # a door is cut
		rows.append((f"{name}: corners its pair lacks, %", 0, 100 * float((gaps > slack).mean()), 1) if built else (f"{name}: its pair mirrored", 0, float(gaps.max()), slack))
	return rows


def legs(made):
	# The wheels where the photos have them, standing, and their tyres on the ground they stand on
	parts, gear, rows = nodes(made, STANDING), FACTS["gear"], []
	hub = lambda n: (parts[n].reshape(-1, 3).min(0) + parts[n].reshape(-1, 3).max(0)) / 2
	for node, key, ground in (("gear_nose_wheel", "nose", -2.03), ("gear_left_wheel", "main", -1.98), ("gear_right_wheel", "main", -1.98)):
		at, axle = hub(node), gear[key]["axle"]
		rows += [(f"{node}: station", axle[0], at[0], 0.03), (f"{node}: its tyre's foot", ground, float(parts[node][..., 1].min()), 0.03)]
	low = [float(parts[f"gear_{side}_wheel"][..., 1].min()) for side in ("left", "right")]
	return rows + [("main tyres level", 0, abs(low[0] - low[1]), 0.003)]


def rig(made):
	entries = made.joints.values()
	rows = [("axes not of unit length", 0, sum(abs(np.linalg.norm(j["axis"]) - 1) > 1e-3 for j in entries if "axis" in j), 0), ("keys out of order", 0, sum(any(a[0] >= b[0] for a, b in zip(j["keys"], j["keys"][1:])) for j in entries if "keys" in j), 0)]
	if isinstance(made, Exported):
		names, stations = {n["name"] for n in made.model.nodes}, made.points["hardpoints"].values()
		rows += [("nodes resting turned", 0, len(made.model.rotated()), 0), ("joints without a node", 0, len(set(made.joints) - names), 0)]
		rows += [("stations", 12, len(stations), 0), ("stations' parts and rounds' places without a node", 0, len({n for s in stations for n in (*s["parts"], *s["rounds"])} - names), 0)]
		shown = {name for name, j in made.joints.items() if j.get("drive") == "stores"}
		rows += [("parts a load shows that no joint hides, or the other way", 0, len(shown ^ set(made.points["stores"])), 0)]
		rows += [("rounds hidden with a part their station never shows", 0, len({n for s in stations for n in s["rounds"] if n in shown and n not in s["parts"]}), 0)]
	return rows


def views(corner, count):
	# From each way round, far off: (azimuth, elevation, the triangle each lit pixel shows, which triangles turn to it).
	middle = (corner.reshape(-1, 3).min(0) + corner.reshape(-1, 3).max(0)) / 2
	reach = np.linalg.norm(corner.reshape(-1, 3) - middle, axis=1).max()
	size = int(2 * reach / TEXEL)
	normal = -np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
	blank = np.zeros((len(corner), 3))
	for azimuth, elevation in ROUND[:count]:
		a, toward = math.radians(azimuth), facing(azimuth, elevation)
		right = np.array([math.sin(a), 0, math.cos(a)])
		up = np.cross(right, toward)
		up *= np.sign(up[1]) or 1
		eye = middle + toward * FAR

		def project(p):
			q = p - eye
			depth = -(q @ toward)
			return np.stack([size / 2 + q @ right / depth * FAR / TEXEL, size / 2 - q @ up / depth * FAR / TEXEL], -1), depth

		look.draw(corner, blank, project, eye, (size, size))
		shown = look.draw.map
		lean = (normal * (eye - corner.mean(1))).sum(1) / np.maximum(np.linalg.norm(normal, axis=1), 1e-12) / FAR
		yield azimuth, elevation, shown, lean


def patches(shown, wrong):
	# How many of the lit pixels showing a wrong face have three such neighbours or more: a sheet's edge is one pixel wide
	bad = np.zeros(shown.shape, bool)
	lit = shown >= 0
	bad[lit] = wrong[shown[lit]]
	near = sum(np.roll(bad, shift, axis) for axis in (0, 1) for shift in (1, -1))
	return shown[bad & (near >= 3)]


def doors(made):
	# What stands inside each door comes nowhere out through its own panel
	corner, node, finish = together(made, {})
	rows = []
	for name in sorted(n for n in set(node) if n.startswith("door_")):
		own = node == name
		panel, inside = corner[own & np.isin(finish, PAINTED)], corner[own & ~np.isin(finish, (*PAINTED, "edge", "seal", "metal", "chrome"))]      # but its hinges, which stand proud
		if len(panel) == 0:
			continue
		if len(inside) == 0:
			raise ValueError(f"{name} has nothing inside it")
		rows.append((f"{name}: what stands inside it, out through its panel", 0, max(0.0, through(inside, panel)), 0.0015))
	return rows


def through(inside, panel):
	# How far the corners and middles of some faces stand out through an open sheet, along the sheet's own normal
	n = np.cross(panel[:, 1] - panel[:, 0], panel[:, 2] - panel[:, 0]) * -1      # the facts' frame mirrors the engine's
	area = np.linalg.norm(n, axis=1)
	panel, n = panel[area > 1e-8], n[area > 1e-8] / area[area > 1e-8, None]
	places = np.unique(np.concatenate([inside.reshape(-1, 3), inside.mean(1), (inside + np.roll(inside, 1, 1)).reshape(-1, 3) / 2]).round(5), axis=0)
	places = places[np.argsort(places[:, 0])]
	worst = -1.0
	for a, n in zip(panel, n):
		low, high = a.min(0) - 0.08, a.max(0) + 0.08
		some = places[np.searchsorted(places[:, 0], low[0]) : np.searchsorted(places[:, 0], high[0])]
		d = some[((some > low) & (some < high)).all(1)] - a[0]
		off = d @ n
		d, off = d[np.abs(off) < 0.08], off[np.abs(off) < 0.08]
		u, v = a[1] - a[0], a[2] - a[0]
		uu, uv, vv, du, dv = u @ u, u @ v, v @ v, d @ u, d @ v
		s, t = (vv * du - uv * dv) / (uu * vv - uv * uv), (uu * dv - uv * du) / (uu * vv - uv * uv)
		over = (s >= 0) & (t >= 0) & (s + t <= 1)      # square over the face, and near it
		if over.any():
			worst = max(worst, float(off[over].max()))
	return worst


def free(faces):
	# The edges of an open sheet that only one of its faces has: the two ends of each
	key = np.round(faces, 5)
	ends = np.concatenate([np.stack([key[:, i], key[:, (i + 1) % 3]], 1) for i in range(3)])
	places, name = np.unique(ends.reshape(-1, 3), axis=0, return_inverse=True)
	name = np.sort(name.reshape(-1, 2), 1)
	pairs, count = np.unique(name[name[:, 0] != name[:, 1]], axis=0, return_counts=True)
	return places[pairs[count == 1]]


def met(corner, toward, across, at):
	# The first face each line of sight meets, looked at from far off along `toward`, or -1: lines at places `at` on the two axes `across`
	flat, depth = corner @ across.T, corner @ toward
	low, high = flat.min(1), flat.max(1)
	level = np.clip(np.ceil(np.log2(np.maximum((high - low).max(1), 1e-9) / CELL)), 0, None).astype(int)
	best, which = np.full(len(at), -np.inf), np.full(len(at), -1)
	for step in np.unique(level):      # each face lies in four cells at most of the grid its own size
		size, own = CELL * 2.0 ** step, np.flatnonzero(level == step)
		name = lambda q: (np.floor(q[:, 0] / size).astype(np.int64) << 32) + np.floor(q[:, 1] / size).astype(np.int64)
		corners = [name(np.stack([x[own, 0], y[own, 1]], 1)) for x in (low, high) for y in (low, high)]
		cells = np.unique(np.stack([np.concatenate(corners), np.tile(own, 4)], 1), axis=0)
		asked = name(at)
		start, stop = np.searchsorted(cells[:, 0], asked), np.searchsorted(cells[:, 0], asked, "right")
		many = np.cumsum(stop - start)
		for some in np.split(np.arange(len(at)), np.searchsorted(many, np.arange(2000000, many[-1] if len(many) else 0, 2000000))):
			count = (stop - start)[some]
			line = np.repeat(some, count)
			if not len(line):
				continue
			face = cells[np.repeat(start[some], count) + np.arange(len(line)) - np.repeat(np.cumsum(count) - count, count), 1]
			a, b, c = (flat[face, i] for i in range(3))
			u, v, q = b - a, c - a, at[line] - a
			whole = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
			with np.errstate(divide="ignore", invalid="ignore"):
				s, t = (q[:, 0] * v[:, 1] - q[:, 1] * v[:, 0]) / whole, (u[:, 0] * q[:, 1] - u[:, 1] * q[:, 0]) / whole
				far = depth[face, 0] + s * (depth[face, 1] - depth[face, 0]) + t * (depth[face, 2] - depth[face, 0])
				inside = (np.abs(whole) > 1e-14) & (s >= -1e-9) & (t >= -1e-9) & (s + t <= 1 + 1e-9)
			line, face, far = line[inside], face[inside], far[inside]
			order = np.lexsort((far, line))
			last = order[np.append(line[order][1:] != line[order][:-1], True)] if len(order) else order
			nearer = last[far[last] > best[line[last]]]
			best[line[nearer]], which[line[nearer]] = far[nearer], face[nearer]
	return which


def cracks(made):
	# Close along every free edge of the skin, where two pieces should meet: no hole that `closed`, from further off, is too
	# coarse to see. Lines of sight just beside the edges, either side, that meet a face from behind
	corner, node, finish = together(made, {})
	edges = free(corner[np.isin(finish, OUTSIDE)])
	normal = -np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
	normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
	count = np.ceil(np.linalg.norm(edges[:, 1] - edges[:, 0], axis=1) / BESIDE[0]).astype(int).clip(1)
	own = np.repeat(np.arange(len(edges)), count)
	share = (np.arange(len(own)) - np.repeat(np.cumsum(count) - count, count) + 0.5) / count[own]
	along = edges[own, 1] - edges[own, 0]
	places, most = edges[own, 0] + along * share[:, None], {}
	for azimuth, elevation in ROUND[:VIEWS]:
		toward = facing(azimuth, elevation)
		right = np.array([math.sin(math.radians(azimuth)), 0, math.cos(math.radians(azimuth))])
		across = np.stack([right, np.cross(right, toward)])
		run = along @ across.T
		square = np.stack([-run[:, 1], run[:, 0]], 1) / np.maximum(np.linalg.norm(run, axis=1), 1e-12)[:, None]
		for side in (BESIDE, [-out for out in BESIDE]):
			wrong, face = np.arange(len(places)), np.full(len(places), -1)
			for out in side:      # past the narrow slot left round a door, too
				line = places[wrong] + square[wrong] * out @ across
				face[wrong] = found = met(corner, toward, across, line @ across.T)
				against = normal[found] @ toward
				nearer = ((corner[found, 0] - line) * normal[found]).sum(1) / np.where(np.abs(against) < 1e-9, 1e-9, against)      # than the edge, to the eye: what stands before it is seen through some other gap
				wrong = wrong[(found >= 0) & (against < -0.02) & (nearer < PAST)]
			near, kinds = np.round(places[wrong] / CLOSE).astype(int), {}
			for k, by in zip(wrong, near.tolist()):
				kinds.setdefault((node[face[k]], *by), []).append(k)
			for key, seen in kinds.items():
				if len(seen) * BESIDE[0] > SLIT and len(seen) > most.get(key, (0,))[0]:
					most[key] = len(seen), azimuth, elevation, np.median(places[seen], 0).round(3).tolist()
	for (name, *_), (found, azimuth, elevation, at) in sorted(most.items(), key=lambda x: -x[1][0]):
		print(f"  {name}: seen through a gap along {found * BESIDE[0] * 1e3:.0f} mm of edge near {at}, from azimuth {azimuth}, elevation {elevation}", flush=True)
	return [(f"holes along the skin's {len(edges)} free edges", 0, len(most), 0)] if len(edges) else []


def seams(made):
	# Through every narrow gap in the shut skin, from all round: no sky beyond it, and nothing pale inside, which no shadow darkens in the game. Metres of gap
	corner, node, finish = together(made, {})
	outer = np.isin(finish, OUTSIDE)
	edges, step = free(corner[outer]), 0.004
	count = np.ceil(np.linalg.norm(edges[:, 1] - edges[:, 0], axis=1) / step).astype(int).clip(1)
	own = np.repeat(np.arange(len(edges)), count)
	share = (np.arange(len(own)) - np.repeat(np.cumsum(count) - count, count) + 0.5) / count[own]
	along = edges[own, 1] - edges[own, 0]
	places = edges[own, 0] + along * share[:, None]
	cell, most = np.round(places / 0.3).astype(int), {}
	for azimuth, elevation in SEAMS[:VIEWS]:
		toward = facing(azimuth, elevation)
		right = np.array([math.sin(math.radians(azimuth)), 0, math.cos(math.radians(azimuth))])
		across = np.stack([right, np.cross(right, toward)])
		run = along @ across.T
		square = np.stack([-run[:, 1], run[:, 0]], 1) / np.maximum(np.linalg.norm(run, axis=1), 1e-12)[:, None]
		for side in (1, -1):
			near, far = (met(corner, toward, across, places @ across.T + square * out * side) for out in GAP)
			rim, wide = (met(corner, toward, across, places @ across.T + square * out * side) for out in RIM)      # both: across a gap seen all but edge on, the second alone meets the far side's
			slot = (far >= 0) & outer[far]      # the skin again just past it
			kinds = {}
			for k in np.flatnonzero(slot & ((near < 0) | np.isin(finish[near], PALE))):
				kinds.setdefault(("sky" if near[k] < 0 else f"{node[near[k]]}:{finish[near[k]]}", *cell[k]), []).append(k)
			for k in np.flatnonzero(slot & (rim >= 0) & (wide >= 0) & (finish[rim] == "edge") & (finish[wide] == "edge")):
				kinds.setdefault(("cut edge", *cell[k]), []).append(k)
			for key, seen in kinds.items():
				if len(seen) * step > 0.05 and len(seen) > most.get(key, (0,))[0]:
					most[key] = len(seen), azimuth, elevation, np.median(places[seen], 0).round(2).tolist()
	total = {}
	for (name, *_), (found, azimuth, elevation, at) in sorted(most.items(), key=lambda x: -x[1][0]):
		if name not in total:
			print(f"  {name}: through a gap, the longest {found * step:.2f} m near {at}, from azimuth {azimuth}, elevation {elevation}", flush=True)
		total[name] = total.get(name, 0) + found * step
	rows = [("sky seen through its seams, m", 0, total.pop("sky", 0.0), 0.5)] if len(edges) else []
	cut = total.pop("cut edge", 0.0)
	return rows if painted(made) else rows + [("cut edges seen bright beside its seams, m", 0, cut, 3.0), ("pale things seen through its seams, m", 0, sum(total.values()), 3.0)]


def facing(azimuth, elevation):
	a, e = math.radians(azimuth), math.radians(elevation)
	return np.array([-math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])


def closed(made):
	# From all round: no face shown from behind, which an opening would show, and nothing that its shut doors should hide
	rows = []
	for pose, drives in POSES.items():
		corner, node, finish = together(made, drives)
		names = np.array([f"{n}:{f}" for n, f in zip(node, finish)])
		hidden = np.array([n.startswith(INSIDE) for n in node]) & ~belly(corner, node, finish)
		most, out = {}, {}
		for azimuth, elevation, shown, lean in views(corner, VIEWS):
			for wrong, found in ((lean < -0.02, most), (hidden if not drives else np.zeros(len(node), bool), out)):
				faces = patches(shown, wrong)
				for name in np.unique(names[faces]):
					own = faces[names[faces] == name]
					if len(own) > found.get(name, (0,))[0]:
						at = corner[own].mean(1)
						found[name] = len(own), azimuth, elevation, np.median(at, 0).round(2).tolist()
		for kind, found, allowed in (("from behind", most, 40), ("outside its doors", out, 5)):
			bad = {k: v for k, v in found.items() if v[0] > allowed}
			for name, (count, azimuth, elevation, at) in sorted(bad.items(), key=lambda x: -x[1][0]):
				print(f"  {pose}: {name}: {count * TEXEL ** 2 * 1e4:.0f} cm2 {kind} near {at}, from azimuth {azimuth}, elevation {elevation}", flush=True)
			if kind == "from behind" or not drives:
				rows.append((f"{pose}: parts seen {kind}", 0, len(bad), 0))
	return rows


def bends(made):
	# The wings under load, surfaces, folding panels and pylons and all, against where the bend alone would put every corner, metres
	if not isinstance(made, Exported):
		return []
	joints = made.verify.joints(made.document)
	at = lambda load: made.model.parts(made.verify.pose(joints, {"load": load, "stores": 1.0}))
	rest, rows = at(0.0), []
	hung = sorted(n for n in rest if n.startswith("pylon_"))
	for load, slack in ((1.0, 0.0005), (-3.0, 0.002), (9.0, 0.006)):      # a turn swings a little inboard of the straight rise as it grows
		now = at(load)
		for what, names, own in (("skins", flex.BENT, lambda p: p[..., 1] > -9), ("pylons' feet", hung, lambda p: p[..., 1] > p[..., 1].max() - 0.05)):
			miss = {n: float(np.linalg.norm(now[n] - flex.bent(rest[n], load), axis=-1)[own(rest[n])].max()) for n in names}
			worst = max(miss, key=miss.get)
			rows.append((f"{what} at {load:g} g, the worst ({worst})", 0, miss[worst], slack))
	lean = {}
	for n in hung:      # its feet stand too close to its hinge to tell which way it leans
		a, b = rest[n].reshape(-1, 3), now[n].reshape(-1, 3)
		u, _, v = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
		turn = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
		slope = 9 * flex.rise(np.array([a[:, 0].mean(), a[:, 1].max(), a[:, 2].mean()]))[1]
		lean[n] = math.degrees(math.acos(min(1.0, (turn @ [0, 1, 0]) @ np.array([0, 1, -slope]) / math.hypot(1, slope))))
	worst = max(lean, key=lean.get)
	rows.append((f"pylons square to the wing at 9 g, degrees, the worst ({worst})", 0, lean[worst], 0.05))
	lift = lambda name, own: float(np.abs((now[name] - rest[name])[own(rest[name])]).max())
	rows += [("the wing tips' rise at 9 g", flex.RISE * 9, min(lift(n, lambda p: np.abs(p[..., 2]) > flex.TIP - 0.08) for n in flex.PANELS), 0.01)]
	rows += [("what of the body moves that is no wing", 0, lift("body", lambda p: (p[..., 1] > flex.F["top"]) | (np.abs(p[..., 2]) < flex.ROOT)), 1e-5)]
	return rows


GROUPS = {"ledger": ledger, "shape": shape, "pairs": pairs, "legs": legs, "vitals": vitals, "doors": doors, "rig": rig, "flex": bends, "cracks": cracks, "seams": seams, "closed": closed}
VIEWS = len(ROUND)


def main():
	global VIEWS, POSES
	arguments, only = sys.argv[1:], list(GROUPS)
	for name in ("--only", "--views", "--pose"):
		if name in arguments:
			i = arguments.index(name)
			value = arguments[i + 1]
			del arguments[i : i + 2]
			if name == "--only":
				only = value.split(",")
			elif name == "--views":
				VIEWS = int(value)
			else:
				POSES = {value: POSES[value]}
	unknown = set(only) - set(GROUPS)
	if unknown:
		sys.exit(f"no such group: {', '.join(sorted(unknown))}")
	made = None if only == ["ledger"] else Exported(*arguments) if arguments else Assembled()
	apart = "flex" if isinstance(made, Assembled) else "doors" if painted(made) else ""      # the bend is in what the build writes alone; and SKIN, above
	if apart in only and len(only) > 1:
		only.remove(apart)
		print(f"     {apart}: not measured on {'the parts as assembled' if isinstance(made, Assembled) else 'a painted build'}")
	failed = 0
	for group in only:
		rows = GROUPS[group](made)
		if not rows:
			sys.exit(f"{group}: measured nothing")
		for what, expected, measured, slack in rows:
			good = abs(measured - expected) <= slack
			failed += not good
			print(f"{'ok' if good else 'FAIL':5}{group}: {what}: {measured:.4g} against {expected:.4g} (+/- {slack:g})", flush=True)
	sys.exit(1 if failed else 0)


if __name__ == "__main__":
	main()
