# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built Litening pod back against its facts (facts.json), by its
# shape alone, since a painted build keeps only one material: its length and
# width, its lugs' spacing and form, which side its cooling duct is on and how
# far out it stands; the turret's two panes, where each looks with the turret
# ahead and that nothing of the nose section stands before it; that the turret
# and the nose section turn right round and touch nothing; where the points
# file puts everything it names; and on a painted build that every face finds
# its own paint in the atlas. The pylon that holds it off the F/A-18C's cheek
# (`litening-pylon`) is measured in the pod's frame: its ends, its face over the pod,
# the room it leaves the lugs, that its feet, braces and plugs meet the pod and
# nothing else of it does, that its foot runs into the nacelle, and where its
# points file hangs the pod. Every cited size is measured or listed in EXEMPT
# with the reason, so a new fact cannot go unchecked. Exits non-zero on a miss
# past its tolerance.
#
# usage: python3 -I check.py KIND MODEL.glb POINTS.json   (KIND: litening-left, litening-right or litening-pylon)
import io, json, math, struct, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "verify"), str(HERE.parent)]
import model as verify  # noqa: E402
from islands import doubled  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
LAYOUT = FACTS["layout"]
INCH = 0.0254
HANDS = {"litening-left": -1, "litening-right": 1, "litening-british": -1, "litening-pylon": -1}   # the duct's side: -1 the pod's left, 1 its right
# Where every source and photo has been tried and none shows a value, it is
# guessed (user, 2026-12-07): every facts.json text saying so (verify's GUESS
# words) is listed here with how many guesses it holds, what was guessed and
# why no source served, or test_check fails; a text that gains a guess fails
# again until its entry says what the new one is
GUESSES = {
	"layout.lugsink.where": (1, "how far the lugs' legs run under the skin: hidden inside the pod, so no photo can show it"),
	"layout.gravity.where": (1, "the centre of gravity: no source found gives it"),
	"layout.ball.where": (1, "which way round the turret stows: no footage of one turning was found"),
	"layout.cap.where": (1, "the screws on the caps' far halves: turned away from every camera"),
	"layout.infrared.where": (1, "how deep the sight stands behind the infrared pane, which lets no visible light through"),
	"layout.optics.where": (1, "the lens behind the infrared pane, which lets no visible light through"),
	"layout.joint.where": (1, "how deep the ring joint's gap is: black in every photo"),
	"layout.bolts.where": (1, "how deep the bolts' pockets are: black in every photo"),
	"layout.latches.where": (1, "how far the latches stand proud and how deep their slots are: too little to triangulate"),
	"layout.duct.where": (1, "the duct's walls, how far in its passage is seen and where the gap under it ends: in shadow in every photo"),
	"layout.end.where": (1, "how deep the end's two openings are: the one photo from astern is taken from far off"),
	"layout.scoops.where": (1, "how deep the hollows are: in shadow in every photo"),
	"layout.belly.where": (1, "how far the plates under the pod stand proud: too little to triangulate"),
	"layout.top.where": (1, "how deep the pads lie and how tall the connectors stand: one view of each"),
	"layout.finishes.where": (1, "the insides' colours: seen only through the blue pane and in shadow"),
	"layout.surfaces.where": (1, "how each finish shines, as numbers: the photos show which is the sharper light, and nothing gives its level"),
	"layout.glass.where": (1, "how much light each pane lets through: no photo shows the same thing through a pane and beside it"),
	"layout.seams.where": (1, "where the panels' edges past the top run: no photo looks down on a bare pod"),
	"layout.screws.where": (1, "the screws no photo sees, on the nose section's far edges and the tail's"),
	"layout.stencils.where": (1, "the warnings' small lines: too fine to read in any photo"),
	"layout.stations.4.where": (2, "that the pod hangs level on the cheek, and how far its top leans: the one figure of it is a few hundred pixels across"),
	"layout.pylon.where": (1, "all of the cheek's pylon but its fore end: the pod hides it in the one figure of it"),
	"layout.rack.where": (1, "how the cheek's pylon holds the pod, and its joints, panels and screws: no photo or drawing of it was found"),
	"layout.wear.where": (1, "the coat's mottle and grain and the lettering's fading, as the rocket pods'"),
	"layout.coats.litening-british.finishes.where": (1, "how dark the latches are: in shade in every photo of their side"),
	"layout.coats.litening-british.labels.where": (1, "the labels' small lines, too fine to read in any photo, and all of the plate by the door, turned from every camera"),
}

EXEMPT = {
	"litening.weight": "a weight, not a shape: the jet's store catalogue takes it",
	"litening.lug.corner": "the lug's corner radius: part of the outline ../bombs/test_build.py holds to the same drawing",
	"litening.lug.draft": "the lug's draft angle: part of the outline ../bombs/test_build.py holds to the same drawing",
	"litening.lug.flare": "the lug's flare angle: part of the outline ../bombs/test_build.py holds to the same drawing",
}


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def leaves(table, path):
	# the cited sizes under a table, by their paths
	out = {}
	for key, entry in table.items():
		if isinstance(entry, dict):
			out.update({f"{path}.{key}": entry["value"]} if "value" in entry else leaves(entry, f"{path}.{key}"))
	return out


def picture(glb):
	# The side of the model's atlas in texels; None for a draft, which has none
	raw = Path(glb).read_bytes()
	length = struct.unpack("<I", raw[12:16])[0]
	document, binary = json.loads(raw[20 : 20 + length]), raw[28 + length :]
	if not document.get("images"):
		return None
	from PIL import Image
	view = document["bufferViews"][document["images"][0]["bufferView"]]
	start = view.get("byteOffset", 0)
	return Image.open(io.BytesIO(binary[start : start + view["byteLength"]])).size[0]


# how far past its islands the atlas spreads their edges, texels (build.py
# spread())
MARGIN = 16


def islands(corners):
	# Which island each triangle (its corners' place and UV, (n, 3, 5)) lies
	# in: those sharing a corner on the model whose UVs lie within a tenth of
	# a texel or so, as Blender's packing joins them
	flat = corners.reshape(-1, 5)
	_, place = np.unique(np.round(flat[:, :3], 7), axis=0, return_inverse=True)
	owner = list(range(len(flat)))

	def root(i):
		while owner[i] != i:
			owner[i] = owner[owner[i]]
			i = owner[i]
		return i

	for a in range(0, len(flat), 3):
		owner[a + 1] = owner[a + 2] = a
	order = np.argsort(place.reshape(-1), kind="stable")
	for shared in np.split(order, np.flatnonzero(np.diff(place.reshape(-1)[order])) + 1):
		spots, index = flat[shared, 3:], shared.tolist()
		near = np.abs(spots[:, None] - spots[None]).max(-1) < 1e-4
		for i, j in zip(*np.nonzero(np.triu(near, 1))):
			owner[root(index[j])] = root(index[i])
	return np.unique([root(a) for a in range(0, len(flat), 3)], return_inverse=True)[1]


def reached(uvs, island, size):
	# Whose paint each texel of the atlas holds, and how many texels two
	# islands lie over: the island whose face its middle is on, then the bake's
	# margin, each empty texel taking what lies round it, step by step (-1:
	# nothing, -2: more than one's). uvs: texels
	held, crossed = np.full((size, size), -1), 0
	for t, i in zip(uvs, island):
		(x0, y0), (x1, y1) = np.maximum(np.ceil(t.min(0) - 0.5), 0).astype(int), np.minimum(np.floor(t.max(0) - 0.5), size - 1).astype(int)
		if x1 < x0 or y1 < y0:
			continue
		x, y = np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1)[:, None] + 0.5
		p, q, r = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])))
		inside = ((p >= 0) & (q >= 0) & (r >= 0)) | ((p <= 0) & (q <= 0) & (r <= 0))
		box = held[y0 : y1 + 1, x0 : x1 + 1]
		crossed += int((inside & (box >= 0) & (box != i)).sum())
		box[inside] = i
	# a border of nothing round the atlas, so every texel has eight neighbours
	wide = np.pad(held, 1, constant_values=-1)
	empty = np.flatnonzero(np.pad(held == -1, 1))
	texels = wide.reshape(-1)
	round_ = np.array([dy * (size + 2) + dx for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy])
	for _ in range(MARGIN):
		near = texels[empty[:, None] + round_]
		most, least = near.max(1), np.where(near == -1, size * size, near).min(1)
		found = least < size * size
		texels[empty[found]] = np.where((least == -2) | (least != most), -2, most)[found]
		empty = empty[~found]
	return wide[1:-1, 1:-1], crossed


def atlas(sheet, size):
	# Every face finds its own island's paint wherever it looks in the atlas:
	# along its edges, where the four texels read between may be a
	# neighbour's, and in islands too thin to hold a texel's middle
	corners = np.concatenate([np.concatenate([t, uv], -1) for parts, uvs in zip(sheet.model.meshes, sheet.model.uvs) for (t, material), uv in zip(parts, uvs) if material == "paint"])
	island = islands(corners)
	uvs = corners[..., 3:] * size
	held, crossed = reached(uvs, island, size)
	a, b = uvs.reshape(-1, 2), np.roll(uvs, -1, axis=1).reshape(-1, 2)
	steps = np.maximum(1, np.ceil(np.linalg.norm(b - a, axis=1) / 0.5)).astype(int)
	edge = np.repeat(np.arange(len(a)), steps)
	along = (np.arange(len(edge)) - np.repeat(np.cumsum(steps) - steps, steps)) / steps[edge]
	place = a[edge] + (b - a)[edge] * along[:, None] - 0.5
	low = np.floor(place).astype(int)
	part, own = place - low, island[edge // 3]
	strange = np.zeros(len(edge))
	for dx in (0, 1):
		for dy in (0, 1):
			share = np.abs(1 - dx - part[:, 0]) * np.abs(1 - dy - part[:, 1])
			strange += share * (held[np.clip(low[:, 1] + dy, 0, size - 1), np.clip(low[:, 0] + dx, 0, size - 1)] != own)
	faces = np.unique(edge[strange > 0.05] // 3)
	sheet.result("atlas", f"the faces that read another island's paint, of {len(uvs)} in {island.max() + 1} islands", 0, len(faces), 0, "faces")
	sheet.result("atlas", "the texels two islands lie over", 0, crossed, 0, "texels")
	sheet.result("atlas", "the area wearing paint another place wears too", 0, doubled(corners[..., :3], corners[..., 3:], size) * 1e4, 0.5, "cm2")
	return corners[faces]


class Sheet:
	# The measurements of one model, as they are taken
	def __init__(self, kind, glb, points):
		self.kind, self.hand, self.rows = kind, HANDS[kind], []
		self.model, self.document = verify.Model(glb), json.loads(Path(points).read_text())
		self.points, self.facts = self.document["points"], leaves(FACTS["litening"], "litening")
		self.name = "pylon" if kind == "litening-pylon" else "litening"

	def parts(self, **drives):
		return self.model.parts(verify.pose(self.document.get("joints", {}), drives))

	def result(self, fact, what, expected, measured, tolerance, unit="in"):
		self.rows.append({"fact": f"{self.name}.{fact}", "what": what, "expected": round(float(expected), 3), "measured": round(float(measured), 3), "tolerance": tolerance, "unit": unit})

	def cited(self, fact, what, measured, tolerance, unit="in"):
		self.result(fact, what, self.facts[f"litening.{fact}"], measured, tolerance, unit)

	def placed(self, name, what, place):
		# a point of the points file where the model has it
		self.result("points", f"the points file's {name} {what}", 0.0, float(np.linalg.norm(np.subtract(self.points[name], place))) / INCH, 0.03)

	def origin(self, station):
		self.result("points", "the points file's origin aft of the nose's tip", station, self.document["frame"]["origin"]["station"], 0.1)


radial = lambda p: np.hypot(p[..., 1], p[..., 2])


def shot(origins, ways, tris):
	# How far along its line each ray first meets a triangle, seen from either
	# side (inf: none)
	a, e, f = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	out = np.full(len(origins), np.inf)
	for i, (o, d) in enumerate(zip(origins, ways)):
		p = np.cross(d, f)
		det = np.einsum("ij,ij->i", e, p)
		with np.errstate(all="ignore"):
			s = o - a
			u = np.einsum("ij,ij->i", s, p) / det
			q = np.cross(s, e)
			v, t = q @ d / det, np.einsum("ij,ij->i", f, q) / det
			hit = (np.abs(det) > 1e-15) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6)
		out[i] = t[hit].min() if hit.any() else np.inf
	return out


def lugs(sheet, tris, whole, skin):
	# all that stands an inch clear of the skin along the top, but the
	# connectors behind them
	standing = whole[(whole[:, 1] > (skin + 1.0) * INCH) & (np.abs(whole[:, 0]) < 12 * INCH)]
	order = np.sort(standing[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	pair = [standing[standing[:, 0] > split], standing[standing[:, 0] <= split]]   # forward first
	centres = [(p[:, 0].min() + p[:, 0].max()) / 2 if len(p) else math.nan for p in pair]
	sheet.cited("lugs.spacing", "the lugs' centres apart", (centres[0] - centres[1]) / INCH, 0.05)
	sheet.result("lugs", "the forward lug aft of the nose's tip", LAYOUT["lug"]["value"], (whole[:, 0].max() - centres[0]) / INCH, 0.05)
	for i, name in enumerate(("forward", "aft")):
		sheet.cited("lug.height", f"the {name} lug's top over the skin", pair[i][:, 1].max() / INCH - skin if len(pair[i]) else math.nan, 0.03)
		near = tris[(np.abs(tris[:, :, 0] - centres[i]) < 1.0 * INCH).all(1) & (tris[:, :, 1] > (skin + 0.3) * INCH).any(1)]
		head = verify.cut(near, (0, (skin + 0.7) * INCH, 0), (0, 1, 0)).reshape(-1, 3)
		sheet.cited("lug.width", f"the {name} lug across", np.ptp(head[:, 2]) / INCH if len(head) else math.nan, 0.03)
		sheet.cited("lug.eye", f"the {name} lug's eye across", 2 * np.abs(head[:, 2]).min() / INCH if len(head) else math.nan, 0.03)
		bar = verify.cut(near, (0, 0, 0), (0, 0, 1)).reshape(-1, 3)
		sheet.cited("lug.crossbar", f"the {name} lug's crossbar over the skin", bar[:, 1].min() / INCH - skin if len(bar) else math.nan, 0.03)
		# its bail is drafted, wider lower down: its cited width is its crown's
		crown = bar[bar[:, 1] > bar[:, 1].max() - 0.22 * INCH] if len(bar) else bar
		sheet.cited("lug.blade", f"the {name} lug's bail across its crown", np.ptp(crown[:, 0]) / INCH if len(crown) else math.nan, 0.03)
	sheet.placed("mount", "on the skin between the lugs", (sum(centres) / 2, skin * INCH, 0))
	for i, name in enumerate(("forward", "aft")):
		sheet.result("points", f"the points file's {name} lug off its lug", 0.0, float(np.linalg.norm(np.subtract(sheet.points["lugs"][i], (centres[i], skin * INCH, 0)))) / INCH, 0.03)


def looks(spec):
	# the way a window faces, the turret looking ahead (forward, up, right)
	across, up = math.radians(spec["across"]), math.radians(spec["up"])
	return np.array([math.cos(up) * math.cos(across), math.sin(up), math.cos(up) * math.sin(across)])


def windows(sheet):
	ahead, middle = sheet.points["turret"]["ahead"], np.array(sheet.points["turret"]["centre"])
	parts = sheet.parts(pitch=ahead)
	fixed = np.concatenate([parts["body"], parts["nose"]])
	for name in ("laser", "infrared"):
		spec, pane = LAYOUT[name], parts[f"pane_{name}"]
		normals = np.cross(pane[:, 1] - pane[:, 0], pane[:, 2] - pane[:, 0])
		area = np.linalg.norm(normals, axis=1)
		way = normals.sum(0) / np.linalg.norm(normals.sum(0))
		wanted = looks(spec)
		off = math.degrees(math.acos(np.clip(way @ wanted, -1, 1)))
		sheet.result("turret", f"the {name} pane's way off its own, looking ahead", 0.0, off, 0.5, "deg")
		spots = pane.reshape(-1, 3)
		centre = middle + wanted * ((spots - middle) @ wanted).mean()
		reach = np.linalg.norm(spots - centre, axis=1) / INCH
		sheet.result("turret", f"the {name} pane's reach from its middle", spec["radius"], reach.max(), 0.03)
		a, u = math.radians(spec["across"]), math.radians(spec["up"])
		right, high = np.array([-math.sin(a), 0, math.cos(a)]), np.array([-math.sin(u) * math.cos(a), math.cos(u), -math.sin(u) * math.sin(a)])
		for bearing, flat in spec.get("flats", []):
			out = right * math.cos(math.radians(bearing)) + high * math.sin(math.radians(bearing))
			sheet.result("turret", f"the {name} pane's flat at {bearing:g} degrees from its middle", flat, ((spots - centre) @ out).max() / INCH, 0.03)
		sheet.result("turret", f"the {name} pane under the ball's own round there", math.sqrt(LAYOUT["ball"]["radius"] ** 2 - spec["radius"] ** 2), ((spots - middle) @ wanted).mean() / INCH, 0.06)
		# nothing of the pod before it, all over it and 20 degrees round
		origins, ways = [], []
		side = np.cross(wanted, (0, 1, 0))
		side /= np.linalg.norm(side)
		other = np.cross(side, wanted)
		for t in range(0, 360, 45):
			for share in (0.0, 0.9):
				at = centre + (side * math.cos(math.radians(t)) + other * math.sin(math.radians(t))) * share * 2.5 * INCH
				for lean in (0.0, 0.35):
					way = wanted + (side * math.cos(math.radians(t)) + other * math.sin(math.radians(t))) * lean
					origins.append(at)
					ways.append(way / np.linalg.norm(way))
		sheet.result("turret", f"the lines out of the {name} pane something fixed blocks", 0, int(np.isfinite(shot(np.array(origins), np.array(ways), fixed)).sum()), 0, "lines")
		# and stowed, it looks into the pod
		inside = sheet.parts()
		sheet.result("turret", f"the {name} pane's middle, stowed, seen from ahead", 0, int(np.isinf(shot([inside[f"pane_{name}"].reshape(-1, 3).mean(0)], [np.array([1.0, 0, 0])], np.concatenate([inside["ball"], inside["nose"]])))[0]), 0, "lines")


def turning(sheet):
	# The ball's room in the nose section at every pitch, and the nose
	# section's at the ring joint at every roll: both are round about what they
	# turn on, so their reaches there tell
	middle = np.array(sheet.points["turret"]["centre"])
	parts = sheet.parts()
	ball, nose = parts["ball"].reshape(-1, 3) - middle, parts["nose"]
	reach = np.linalg.norm(ball, axis=1).max() / INCH
	sheet.result("turret", "the ball across, over two", LAYOUT["ball"]["radius"], reach, 0.02)
	a, b, c = (nose[:, i] - middle for i in range(3))
	normal = np.cross(b - a, c - a)
	size = np.linalg.norm(normal, axis=1)
	flat = np.abs(normal[:, 2]) > 0.999 * size   # the cheeks
	for name, way in (("right", 1), ("left", -1)):
		room = (np.einsum("ij,ij->i", a, normal) / np.where(size > 0, size, 1))[flat & (a[:, 2] * way > 3 * INCH)]
		inner = np.abs(a[flat & (normal[:, 2] * way < 0) & (a[:, 2] * way > 3 * INCH)][:, 2]).min() / INCH
		sheet.result("turret", f"the {name} cheek clear of the ball", LAYOUT["cheeks"][name] - LAYOUT["ball"][name], inner - np.abs(ball[ball[:, 2] * way > 0][:, 2]).max() / INCH, 0.02)
	# what of the nose section stands nearest the ball's round between them,
	# looked for all over each face
	steps = [(i / 8, j / 8) for i in range(9) for j in range(9 - i)]
	spots = np.concatenate([a + (b - a) * u + (c - a) * v for u, v in steps]) / INCH
	between = spots[(spots[:, 2] < LAYOUT["ball"]["right"]) & (spots[:, 2] > -LAYOUT["ball"]["left"])]
	sheet.result("turret", "the hollow's room round the ball, the least", LAYOUT["cheeks"]["clear"] - LAYOUT["ball"]["radius"], np.linalg.norm(between, axis=1).min() - reach if len(between) else math.nan, 0.02)
	# where the skins either side of the ring joint end, and the nose section's
	# over the top
	body, skin = parts["body"].reshape(-1, 3), sheet.facts["litening.diameter"] / 2 * INCH
	front = max(p[:, :, 0].max() for p in parts.values()) + (LAYOUT["ball"]["centre"] - LAYOUT["ball"]["radius"]) * INCH   # the ball's own stands a hair behind the pod's
	edge = nose.reshape(-1, 3)
	over = edge[(np.abs(edge[:, 2]) < 0.5 * INCH) & (edge[:, 1] > 0)]

	def ends(corners, end):
		# half way round or more: a bolt's pocket opens at the joint, and stands where it is told to
		rim = corners[radial(corners) > skin - 0.2 * INCH]
		tenth = np.degrees(np.arctan2(rim[:, 1], rim[:, 2])) // 10
		return np.median([end(rim[tenth == k][:, 0]) for k in np.unique(tenth)]) if len(rim) else math.nan
	for what, fact, place in (("the nose section's fore edge over the top", LAYOUT["cheeks"]["front"], over[:, 0].max() if len(over) else math.nan),
		("the ring joint's fore side", LAYOUT["joint"]["nose"], ends(edge, np.min)), ("the ring joint's aft side", LAYOUT["joint"]["body"], ends(body, np.max))):
		sheet.result("turret", f"{what}, its station", fact, (front - place) / INCH, 0.05)


def between_ways(one, other):
	# degrees between two directions
	return math.degrees(math.atan2(np.linalg.norm(np.cross(one, other)), np.dot(one, other)))


def pylon(sheet):
	# The cheek's pylon against the pod it holds: inches up from the pod's axis
	# and to its right, stations of the jet's
	spec, rack, top, skin = LAYOUT["pylon"], LAYOUT["rack"], LAYOUT["top"], value(FACTS["litening"]["diameter"]) / 2
	middle = value(LAYOUT["gravity"])
	stand = LAYOUT["stations"]["4"]
	lean = math.radians(stand["roll"])
	tris = sheet.parts()["pylon"] / INCH
	whole = tris.reshape(-1, 3)

	def first(origins, ways):
		return shot(np.array(origins, float), np.array(ways, float), tris)

	def jet(places):
		# the jet's buttlines and waterlines of places in the pod's frame
		up, right = places[..., 1], places[..., 2]
		return stand["buttline"] - up * math.sin(lean) - right * math.cos(lean), stand["waterline"] + up * math.cos(lean) - right * math.sin(lean)
	for name, end, reach in (("fore", 0, whole[:, 0].max()), ("aft", 1, whole[:, 0].min())):
		sheet.result("ends", f"the pylon's {name} end's station", spec["ends"][end], stand["station"] - reach, 0.05)
	# its face, from the pod's side of it, clear of all it carries there
	(b0, w0), (b1, w1) = spec["face"][:2]
	corners = [((w - stand["waterline"]) * math.cos(lean) - (b - stand["buttline"]) * math.sin(lean), -(b - stand["buttline"]) * math.cos(lean) - (w - stand["waterline"]) * math.sin(lean)) for b, w in ((b0, w0), (b1, w1))]
	for right in (-1.8, 0.0, 1.8):
		share = (right - corners[0][1]) / (corners[1][1] - corners[0][1])
		sheet.result("face", f"its face over the pod's axis, {right:+.1f} in to the right", corners[0][0] + (corners[1][0] - corners[0][0]) * share, first([(0, 0, right)], [(0, 1, 0)])[0], 0.03)
	first_lug = value(LAYOUT["lug"])
	spacing, width, height = (value(e) for e in (FACTS["litening"]["lugs"]["spacing"], FACTS["litening"]["lug"]["width"], FACTS["litening"]["lug"]["height"]))
	for name, at in (("forward", middle - first_lug), ("aft", middle - first_lug - spacing)):
		sheet.result("pocket", f"the room over the {name} lug", rack["pocket"][3] - height, first([(at, skin + height, 0)], [(0, 1, 0)])[0], 0.03)
		sheet.result("pocket", f"the least room beside the {name} lug", rack["pocket"][1] / 2 - width / 2, first([(at, skin + height - 0.1, way * width / 2) for way in (-1, 1)], [(0, 0, way) for way in (-1, 1)]).min(), 0.03)
	for name, at in zip(("forward", "aft"), top["pads"]):
		sheet.result("foot", f"the {name} foot on the pod's pad", skin - top["pad"][2], first([(middle - at, 0, 0)], [(0, 1, 0)])[0], 0.01)
	reach, spread = rack["brace"][:2]
	between = middle - first_lug - spacing / 2
	for name, at in (("forward", between + reach), ("aft", between - reach)):
		for side, way in (("left", -1), ("right", 1)):
			a = math.radians(spread) * way
			sheet.result("brace", f"the {name} {side} brace on the pod's skin", skin, first([(at, 0, 0)], [(0, math.cos(a), math.sin(a))])[0], 0.03)
	for name, (at, roll) in zip(("forward", "aft"), top["connectors"]):
		a = math.radians(roll)
		sheet.result("plug", f"the {name} plug in the pod's connector", skin + top["connector"][2], first([(middle - at, 0, 0)], [(0, math.sin(a), -math.cos(a))])[0], 0.06)
	clear = np.min([np.abs(whole[:, 0] - (middle - at)) for at in top["pads"]], axis=0) > 1.0
	sheet.result("face", "all but its feet clear of the pod's skin, the least", 0.0, min(0.0, radial(whole[clear]).min() - skin), 0.03)
	# its foot, just under the nacelle's skin all the way along: no gap over it,
	# and nothing standing in the wheel well behind it
	table = np.array(spec["skin"]["buttlines"], float)
	depth = []
	for fuselage in np.linspace(spec["ends"][0] + 0.5, spec["ends"][1] - 0.5, 41):
		out, up = jet(verify.cut(tris, (stand["station"] - fuselage, 0, 0), (1, 0, 0)).reshape(-1, 3))
		skin_ = np.array([np.interp(fuselage, table[:, 0], column) for column in table.T[1:]])
		under = np.interp(up, spec["skin"]["waterlines"], skin_) - out
		depth.append([under[ends].max() for ends in (up < up.min() + 0.5, up > up.max() - 0.5)] + [under.max()])
	depth = np.array(depth)
	sheet.result("sunk", "how far its foot's lower edge is under the nacelle's skin, the least", spec["sunk"], depth[:, 0].min(), 0.05)
	sheet.result("sunk", "and its upper edge", spec["sunk"], depth[:, 1].min(), 0.05)
	sheet.result("sunk", "and any of it, the most", spec["sunk"], depth[:, 2].max(), 0.1)
	for number, spec_ in LAYOUT["stations"].items():
		lean_ = math.radians(spec_["roll"])
		up = np.array([0, math.cos(lean_), math.sin(lean_)])   # both to port or on the middle
		wanted = np.array([456 - spec_["station"], spec_["waterline"] - 105, -spec_["buttline"]]) + skin * up
		held = sheet.points["stations"][number]
		sheet.result("stations", f"the points file's top of the pod on station {number}", 0.0, float(np.linalg.norm(np.array(held["top"]) / INCH - wanted)), 0.01)
		sheet.result("stations", f"the way its lugs point on station {number}", 0.0, between_ways(held["up"], up), 0.05, "deg")
		sheet.result("stations", f"the way its nose points on station {number}", 0.0, between_ways(held["forward"], (1, 0, 0)), 0.05, "deg")
	sheet.placed("mount", "on the pod's skin between its lugs", (between * INCH, skin * INCH, 0))
	sheet.placed("middle", "midway between its ends, sides, top and foot", (whole.min(axis=0) + whole.max(axis=0)) / 2 * INCH)
	sheet.result("points", "the points file's length", spec["ends"][1] - spec["ends"][0], sheet.points["length"] / INCH, 0.05)
	sheet.origin(LAYOUT["gravity"]["value"])


def measure(kind, glb, points):
	sheet = Sheet(kind, glb, points)
	size = picture(glb)
	if kind == "litening-pylon":
		pylon(sheet)
		if size:
			atlas(sheet, size)
		return sheet.rows
	parts = sheet.parts()
	tris = np.concatenate(list(parts.values()))
	whole = tris.reshape(-1, 3)
	front, back = whole[:, 0].max(), whole[:, 0].min()
	at = lambda station: front - station * INCH
	bare = verify.cut(parts["body"], (at(54.0 - 4.0), 0, 0), (1, 0, 0)).reshape(-1, 3)
	skin = radial(bare).max() / INCH if len(bare) else math.nan
	sheet.cited("length", "the nose's tip to the flat end", (front - back) / INCH, 0.1)
	sheet.cited("diameter", "the pod across its bare skin", 2 * skin, 0.05)
	lugs(sheet, tris, whole, skin)
	# the duct: how far it stands out, and on which side
	tail = whole[whole[:, 0] < at(75)]
	side = tail[:, 2] * sheet.hand / INCH
	sheet.result("duct", "the duct's reach on its own side", LAYOUT["duct"]["outer"], side.max(), 0.03)
	sheet.result("duct", "the bare side's reach there", 8.0, -side.min(), 0.1)
	sheet.result("points", "the points file's length", (front - back) / INCH, sheet.points["length"] / INCH, 0.1)
	sheet.result("points", "the points file's diameter", 2 * skin, sheet.points["diameter"] / INCH, 0.05)
	sheet.result("points", "the points file's hand", sheet.hand, {"left": -1, "right": 1}[sheet.points["hand"]], 0, "")
	windows(sheet)
	turning(sheet)
	# the ball's own front stands a hair behind the pod's length
	sheet.placed("nose", "on the nose's tip", (front + (LAYOUT["ball"]["centre"] - LAYOUT["ball"]["radius"]) * INCH, 0, 0))
	sheet.placed("tail", "on the flat end", (back, 0, 0))
	sheet.placed("gravity", "on the origin", (0, 0, 0))
	sheet.result("points", "the origin aft of the nose's tip", LAYOUT["gravity"]["value"], front / INCH, 0.1)
	sheet.origin(front / INCH)
	# the drives are degrees about the pod's length and across it
	for name, way in (("nose", (1, 0, 0)), ("ball", (0, 0, 1))):
		joint = sheet.document["joints"][name]
		sheet.result("points", f"the {name}'s axis off its own", 0.0, between_ways(joint["axis"], way), 0.05, "deg")
		sheet.result("points", f"the {name}'s keys off their drive's degrees, the most", 0.0, max(abs(math.degrees(turned) - drive) for drive, turned in joint["keys"]), 0.01, "deg")
	if size:
		atlas(sheet, size)
	return sheet.rows


def failed(r):
	# past its tolerance, or nothing measured (NaN compares false against any tolerance, and would pass)
	return not math.isfinite(r["measured"]) or abs(r["measured"] - r["expected"]) > r["tolerance"]


def unaccounted(results):
	measured = {r["fact"] for r in results}
	return [k for k in leaves(FACTS["litening"], "litening") if k not in measured and k not in EXEMPT]


def main():
	kind, glb, points = sys.argv[1:4]
	results = measure(kind, glb, points)
	failures = [r for r in results if failed(r)]
	for r in results:
		miss = r["measured"] - r["expected"]
		off = f"{miss:+.3f} in ({miss * 25.4:+.1f} mm; +-{r['tolerance']})" if r["unit"] == "in" else f"{miss:+.2f}"
		print(f"{'FAIL' if r in failures else 'ok':5s} {r['fact']:20s} {r['what']:62s} {r['expected']:9.3f} {r['measured']:9.3f} {r['unit']}, off {off}")
	missing = [] if kind == "litening-pylon" else unaccounted(results)   # the pylon has no cited size of its own
	for name in missing:
		print(f"FAIL  {name}: neither measured nor exempt")
	print(f"{len(results)} measurements, {len(failures)} outside tolerance, {len(missing)} unaccounted")
	sys.exit(1 if failures or missing else 0)


if __name__ == "__main__":
	main()
